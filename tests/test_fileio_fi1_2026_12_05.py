"""FI1 file-I/O regressions: event columns and glTF interleaved accessors.

FI1 の回帰試験。各 event 入力経路が共通の fail-closed 検査へ届くことと、
glTF の stride 境界が同じ結果になることを確認する。
"""

from types import SimpleNamespace as NS

import numpy as np
import pytest

import meshio_opt
import motionio


def _event_path(tmp_path, route, *, mismatch=False, bad_p=False, huge_x=False):
    x = np.array([2**62 if huge_x else 1, 2], dtype=np.float64)
    y = np.array([2, 3], dtype=np.float64)
    t = np.array([0.1, 0.2], dtype=np.float64)
    p = np.array([1.0, 0.0], dtype=np.float64)
    if mismatch:
        t = t[:1]
    if bad_p:
        p = np.array([np.nan, 1.0])
    if route == "npz":
        path = tmp_path / "events.npz"
        np.savez(path, x=x, y=y, t=t, p=p)
    elif route == "structured-npy":
        path = tmp_path / "events.npy"
        dtype = [(name, "f8") for name in ("x", "y", "t", "p")]
        if mismatch:
            dtype = [(name, "f8", (1,)) if name == "t" else (name, "f8")
                     for name in ("x", "y", "t", "p")]
        data = np.zeros(x.size, dtype=dtype)
        for name, values in (("x", x), ("y", y), ("t", t), ("p", p)):
            data[name][..., :values.size] = values if data[name].ndim == 1 else values[:, None]
        np.save(path, data)
    elif route == "header-text":
        path = tmp_path / "events.txt"
        rows = np.column_stack((x, y, np.resize(t, x.size), p))
        np.savetxt(path, rows, header="x y t p", comments="")
    elif route == "guessed":
        path = tmp_path / "events.npy"
        rows = np.column_stack((x, y, np.resize(t, x.size), p))
        np.save(path, rows)
    else:
        raise AssertionError(route)
    return path


@pytest.mark.parametrize("route", ["npz", "structured-npy"])
def test_named_event_columns_reject_length_mismatch(tmp_path, route):
    with pytest.raises(ValueError, match="1-D arrays of equal length"):
        motionio.read_events(_event_path(tmp_path, route, mismatch=True))


@pytest.mark.parametrize("route", ["npz", "structured-npy", "header-text", "guessed"])
def test_event_polarity_rejects_nan_on_every_input_route(tmp_path, route):
    expected = None if route == "guessed" else "polarity.*finite"
    with pytest.raises(ValueError, match=expected):
        motionio.read_events(_event_path(tmp_path, route, bad_p=True))


@pytest.mark.parametrize("route", ["npz", "structured-npy", "header-text", "guessed"])
def test_event_coordinates_reject_huge_values_on_every_input_route(tmp_path, route):
    with pytest.raises(ValueError, match="coordinates must be in"):
        motionio.read_events(_event_path(tmp_path, route, huge_x=True))


def test_events_to_frames_rejects_oversized_allocation_before_numpy():
    events = {"x": np.array([0]), "y": np.array([0]), "t": np.array([0.0]),
              "p": np.array([1]), "shape": (1, 1)}
    with pytest.raises(ValueError, match="exceeds"):
        motionio.events_to_frames(events, n_frames=motionio.MAX_EVENT_FRAME_BYTES,
                                  shape=(1, 1))


def _accessor_for_stride(stride, *, count=3, byte_length=None):
    values = np.array([[1.0, 2.0, 3.0], [10.0, 20.0, 30.0], [100.0, 200.0, 300.0]],
                      dtype="<f4")
    raw = values.tobytes()
    view_length = stride * (count - 1) + 12 if byte_length is None else byte_length
    bv = NS(buffer=0, byteOffset=0, byteStride=stride, byteLength=view_length)
    acc = NS(bufferView=0, byteOffset=0, componentType=5126, count=count, type="VEC3",
             sparse=None)
    gltf = NS(accessors=[acc], bufferViews=[bv])
    return gltf, [raw], values


@pytest.mark.parametrize("stride", [12, 16, 252])
def test_gltf_accepts_valid_byte_stride_boundaries(stride):
    gltf, buffers, values = _accessor_for_stride(stride)
    # For the padded cases, build an actually interleaved buffer with zero padding.
    if stride != 12:
        padded = bytearray()
        for row in values:
            padded.extend(row.tobytes())
            padded.extend(b"\0" * (stride - 12))
        buffers = [bytes(padded)]
    got = meshio_opt._read_accessor(gltf, buffers, 0, "stride-test")
    assert np.array_equal(got, values)


@pytest.mark.parametrize("stride", [8, 13, 256])
def test_gltf_rejects_invalid_byte_stride_values(stride):
    gltf, buffers, _ = _accessor_for_stride(stride, byte_length=36)
    with pytest.raises(ValueError, match="byteStride"):
        meshio_opt._read_accessor(gltf, buffers, 0, "stride-test")


def test_gltf_rejects_accessor_past_buffer_and_buffer_view():
    gltf, buffers, _ = _accessor_for_stride(16, count=3, byte_length=40)
    with pytest.raises(ValueError, match="needs bytes|bufferView"):
        meshio_opt._read_accessor(gltf, buffers, 0, "stride-test")
