"""Regression tests for the 2026-12-04 signal/file-I/O bug-hunt fixes."""

import io
import os
import zipfile

import numpy as np
import pytest

import events
import video
import videostream
import dsp
import signal1d
import defs_io
import lensfile
import volio
import imgio
import motionio
import fileio


def _write_declared_event_array(handle, count):
    np.lib.format.write_array_header_1_0(
        handle,
        {"descr": "<f8", "fortran_order": False, "shape": (count,)},
    )


def test_event_apis_reject_empty_images_before_reduction():
    for fn in (events.event_rate, events.event_image):
        with pytest.raises(ValueError, match="positive height and width"):
            fn([], [])


def test_video_writer_rejects_nonfinite_float_pixels(tmp_path):
    bad = np.array([[0.0, np.nan], [np.inf, -np.inf]], dtype=np.float64)
    with pytest.raises(ValueError, match="finite"):
        video._to_uint8_frame(bad)
    path = tmp_path / "nonfinite.gif"
    with pytest.raises(ValueError, match="finite"):
        video.write_video(path, [bad], fps=5.0)
    assert not path.exists()


def test_videostream_rejects_signed_integer_frames():
    clip = np.array([[[-128]], [[127]]], dtype=np.int8)
    with pytest.raises(ValueError, match="signed integers"):
        videostream.frame_difference_causal(clip)


def test_signal_apis_reject_complex_samples_before_float_cast():
    signal = np.array([1.0 + 2.0j, 2.0 + 3.0j, 3.0 + 4.0j])
    with pytest.raises(ValueError, match="real-valued"):
        dsp.spectrum(signal, rate=1.0)
    with pytest.raises(ValueError, match="real-valued"):
        signal1d.fft_spectrum(signal)


def test_dsp_window_one_uses_a_nonzero_default_hop():
    framed = dsp.rms([1.0], frame=1)
    assert framed.shape == (1,) and framed[0] == pytest.approx(1.0)
    freqs, times, values = dsp.spectrogram([1.0], win=1)
    assert freqs.shape == (1,) and times.shape == (1,) and values.shape == (1, 1)
    for fn, kwargs in ((dsp.rms, {"frame": 2, "hop": 0}),
                       (dsp.spectrogram, {"win": 2, "hop": -1})):
        with pytest.raises(ValueError, match="hop"):
            fn([1.0, 2.0], **kwargs)


def test_lens_writer_keeps_existing_file_when_replace_fails(tmp_path, monkeypatch):
    target = tmp_path / "existing.zmx"
    before = b"KEEP_THIS_FILE\n" * 8
    target.write_bytes(before)
    prescription = lensfile.lens_file_read(None)

    def fail_replace(source, destination):
        raise OSError("simulated disk full")

    monkeypatch.setattr(defs_io.os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated disk full"):
        lensfile.lens_file_write(prescription, path=str(target))
    assert target.read_bytes() == before


def test_atomic_writer_keeps_existing_file_when_staging_fails(tmp_path):
    target = tmp_path / "existing.bin"
    before = b"KEEP_THIS_FILE"
    target.write_bytes(before)

    def fail_writer(path):
        with open(path, "wb") as fh:
            fh.write(b"PARTIAL_NEW_DATA")
        raise OSError("simulated disk full")

    with pytest.raises(OSError, match="simulated disk full"):
        defs_io.atomic_write(target, fail_writer)
    assert target.read_bytes() == before


def test_volume_writer_keeps_existing_npy_when_numpy_write_fails(tmp_path, monkeypatch):
    target = tmp_path / "existing.npy"
    before = b"KEEP_THIS_FILE\n" * 8
    target.write_bytes(before)

    def fail_save(path, array, *args, **kwargs):
        with open(path, "wb") as fh:
            fh.write(b"PARTIAL_NEW_DATA")
        raise OSError("simulated disk full")

    monkeypatch.setattr(volio.np, "save", fail_save)
    with pytest.raises(OSError, match="simulated disk full"):
        volio.write_volume(str(target), np.zeros((2, 2, 2), dtype=np.float32))
    assert target.read_bytes() == before


@pytest.mark.parametrize("extension, side_extension", [
    (".mhd", ".raw"), (".nhdr", ".raw"), (".hdr", ".img")])
def test_volume_writer_rolls_back_both_sidecar_files_on_second_replace_failure(
        tmp_path, monkeypatch, extension, side_extension):
    """A failed second commit leaves the old header/data pair byte-for-byte intact."""
    pytest.importorskip("SimpleITK")
    target = tmp_path / ("existing" + extension)
    side = tmp_path / ("existing" + side_extension)
    old = np.ones((2, 3, 4), dtype=np.float32)
    new = np.zeros_like(old)
    volio.write_volume(str(target), old)
    before = {p: p.read_bytes() for p in (target, side)}
    real_replace = defs_io.os.replace
    commit_targets = {os.path.realpath(str(target)), os.path.realpath(str(side))}
    calls = []

    def fail_second(source, destination):
        if (os.path.realpath(str(destination)) in commit_targets
                and os.path.basename(str(source)).startswith(".fullseye-write-")):
            calls.append((source, destination))
            if len(calls) == 2:
                raise OSError("simulated second replace failure")
        return real_replace(source, destination)

    monkeypatch.setattr(defs_io.os, "replace", fail_second)
    with pytest.raises(ValueError, match="could not write volume"):
        volio.write_volume(str(target), new)

    assert len(calls) == 2
    assert {p: p.read_bytes() for p in (target, side)} == before
    assert not [p for p in tmp_path.iterdir()
                if p.name.startswith((".fullseye-write-", ".fullseye-backup-"))]


def test_ply_writer_rejects_invalid_or_mismatched_colors(tmp_path):
    points = np.zeros((2, 3))
    with pytest.raises(ValueError, match=r"finite values in \[0, 1\]"):
        imgio.save_ply(tmp_path / "nan.ply", points, [[np.nan, 0.0, 0.0], [0.0, 0.0, 0.0]])
    with pytest.raises(ValueError, match=r"shape \(N, 3\)"):
        imgio.save_ply(tmp_path / "mismatch.ply", points, [[0.0, 0.0, 0.0]])


def test_named_event_coordinates_reject_fractional_pixels(tmp_path):
    path = tmp_path / "fractional.npz"
    np.savez(path, x=np.array([1.9]), y=np.array([2.9]),
             t=np.array([3.0]), p=np.array([1.0]))
    with pytest.raises(ValueError, match="coordinates must be finite integers"):
        motionio.read_events(path)


def test_event_times_reject_nonfinite_values_at_read_and_bin_boundaries(tmp_path):
    path = tmp_path / "nan-time.npz"
    np.savez(path, x=np.array([1]), y=np.array([2]),
             t=np.array([np.nan]), p=np.array([1.0]))
    with pytest.raises(ValueError, match="event times must be finite"):
        motionio.read_events(path)
    events = {"x": np.array([1]), "y": np.array([2]), "t": np.array([np.nan]),
              "p": np.array([1]), "shape": (3, 3)}
    with pytest.raises(ValueError, match="event times must be finite"):
        motionio.events_to_frames(events)


@pytest.mark.parametrize("extension", [".npy", ".npz"])
def test_read_events_rejects_huge_declared_payload_before_allocation(
        tmp_path, monkeypatch, extension):
    count = 1 << 31
    path = tmp_path / ("declared-huge" + extension)
    if extension == ".npy":
        with path.open("wb") as handle:
            _write_declared_event_array(handle, count)
        reached = []

        def allocation_reached(*args, **kwargs):
            reached.append(kwargs.get("count"))
            raise AssertionError("numpy.fromfile allocation path reached")

        monkeypatch.setattr(motionio.np, "fromfile", allocation_reached)
    else:
        header = io.BytesIO()
        _write_declared_event_array(header, count)
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("arr_0.npy", header.getvalue())
        reached = []

        def allocation_reached(shape, *args, **kwargs):
            reached.append(shape)
            raise AssertionError("numpy.ndarray allocation path reached")

        monkeypatch.setattr(motionio.np, "ndarray", allocation_reached)

    with pytest.raises(ValueError, match=r"read_events: .*17179869184.*536870912"):
        motionio.read_events(path)
    assert reached == []


def test_read_events_numpy_formats_keep_valid_results(tmp_path):
    expected = {
        "x": np.array([0, 1], dtype=np.int64),
        "y": np.array([5, 6], dtype=np.int64),
        "t": np.array([0.0, 0.1], dtype=np.float64),
        "p": np.array([-1, 1], dtype=np.int8),
    }
    matrix = np.column_stack(tuple(expected.values()))
    paths = [tmp_path / "events.npy", tmp_path / "events.npz"]
    np.save(paths[0], matrix)
    np.savez(paths[1], **expected)

    for path in paths:
        actual = motionio.read_events(path)
        for key, value in expected.items():
            np.testing.assert_array_equal(actual[key], value)


def test_bvh_reader_rejects_nonfinite_motion_and_offsets(tmp_path):
    template = """HIERARCHY
ROOT root
{{
  OFFSET {offset}
  CHANNELS 3 Xposition Yposition Zposition
}}
MOTION
Frames: 1
Frame Time: 0.01
{motion}
"""
    for name, text in (
        ("motion", template.format(offset="0 0 0", motion="nan 0 0")),
        ("offset", template.format(offset="nan 0 0", motion="0 0 0")),
    ):
        path = tmp_path / (name + ".bvh")
        path.write_text(text, encoding="ascii")
        with pytest.raises(ValueError, match="must be finite"):
            motionio.read_bvh(path)


def test_nifti_writer_rejects_dimensions_above_nifti1_limit():
    volume = np.zeros((32768, 1, 1), dtype=np.uint8)
    with pytest.raises(ValueError, match="NIfTI-1 signed 16-bit limit"):
        fileio.nifti_write(volume, meta={"affine": np.eye(4), "spatial_unit": "mm"},
                           compressed=False)
