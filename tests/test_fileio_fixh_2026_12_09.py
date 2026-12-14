"""Regression tests for FIXH event-array header validation."""

import io
import zipfile

import numpy as np
import pytest

import motionio


def _write_header(stream, shape, dtype="<f8"):
    np.lib.format.write_array_header_1_0(
        stream, {"descr": dtype, "fortran_order": False, "shape": shape})


@pytest.mark.parametrize("extension", [".npy", ".npz"])
def test_read_events_rejects_oversized_declaration_before_materializing(tmp_path, monkeypatch, extension):
    path = tmp_path / ("oversized" + extension)
    count = 1 << 31
    if extension == ".npy":
        with path.open("wb") as stream:
            _write_header(stream, (count,))
        monkeypatch.setattr(motionio.np, "fromfile",
                            lambda *args, **kwargs: pytest.fail("array allocation was reached"))
    else:
        header = io.BytesIO()
        _write_header(header, (count,))
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("arr_0.npy", header.getvalue())
        monkeypatch.setattr(motionio.np, "ndarray",
                            lambda *args, **kwargs: pytest.fail("array allocation was reached"))

    with pytest.raises(ValueError, match=r"17179869184 raw bytes.*536870912-byte limit"):
        motionio.read_events(path)


@pytest.mark.parametrize("extension", [".npy", ".npz"])
def test_read_events_rejects_truncated_declared_npy_before_materializing(tmp_path, extension):
    path = tmp_path / ("truncated" + extension)
    if extension == ".npy":
        with path.open("wb") as stream:
            _write_header(stream, (2,))
    else:
        header = io.BytesIO()
        _write_header(header, (2,))
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("arr_0.npy", header.getvalue())

    with pytest.raises(ValueError, match=r"declares 16 raw bytes.*contains 0 bytes"):
        motionio.read_events(path)


def test_read_events_npy_and_named_npz_keep_valid_columns(tmp_path):
    expected = {
        "x": np.array([0, 1], dtype=np.int64),
        "y": np.array([5, 6], dtype=np.int64),
        "t": np.array([0.0, 0.1], dtype=np.float64),
        "p": np.array([-1, 1], dtype=np.int8),
    }
    structured = np.empty(2, dtype=[("x", "<i8"), ("y", "<i8"), ("t", "<f8"), ("p", "i1")])
    for key, values in expected.items():
        structured[key] = values
    npy_path = tmp_path / "events.npy"
    npz_path = tmp_path / "events.npz"
    np.save(npy_path, structured)
    np.savez(npz_path, **expected)

    for path in (npy_path, npz_path):
        actual = motionio.read_events(path)
        for key, values in expected.items():
            np.testing.assert_array_equal(actual[key], values)
