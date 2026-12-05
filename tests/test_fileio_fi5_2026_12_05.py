"""FI5 file-I/O regressions: exact volume products, bounded PCD, and strict readers.

FI5 の回帰試験。巨大な実確保はせず、見出し検査の前で番人を置いて確認する。
"""

import base64
import hashlib
import io
import json
import struct
import zipfile

import numpy as np
import pytest

import defs_io
import meshio_opt
import motionio
import volio


def _npz_with_header(tmp_path, shape, dtype, name="volume.npz"):
    header = io.BytesIO()
    np.lib.format.write_array_header_2_0(
        header,
        {"descr": np.lib.format.dtype_to_descr(np.dtype(dtype)),
         "fortran_order": False, "shape": tuple(shape)},
    )
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("volume.npy", header.getvalue())
    return path


@pytest.mark.parametrize("shape", [
    (2**62, 2, 2),
    (6148914691236517206, 3, 1),
    (2**62, 3, 1),
    (2**64 + 2, 1, 1),
    (-1, 2, 2),
])
def test_npz_shape_product_is_exact_and_checked_before_read_array(tmp_path, monkeypatch, shape):
    """NPZ headers cannot wrap the voxel product into a small int64 value."""
    path = _npz_with_header(tmp_path, shape, np.float32)
    called = []

    def guard(*args, **kwargs):
        called.append(True)
        raise AssertionError("read_array must not be reached")

    monkeypatch.setattr(np.lib.format, "read_array", guard)
    with pytest.raises(ValueError, match="shape dimension|MAX_VOLUME_BYTES"):
        volio._read_npz(str(path), None)
    assert not called


def test_npz_non_numeric_dtype_is_rejected_before_read_array(tmp_path, monkeypatch):
    path = _npz_with_header(tmp_path, (8, 1, 1), np.dtype("|V1048576"))
    called = []
    monkeypatch.setattr(np.lib.format, "read_array", lambda *a, **k: called.append(True))
    with pytest.raises(ValueError, match="non-numeric dtype"):
        volio._read_npz(str(path), None)
    assert not called


def _pcd_header(*, points, fields="x y z", sizes="4 4 4", types="F F F",
                counts="1 1 1", data="binary", extra=""):
    return ("# .PCD v0.7 - Point Cloud Data file format\n"
            "VERSION .7\n"
            f"FIELDS {fields}\nSIZE {sizes}\nTYPE {types}\nCOUNT {counts}\n"
            f"WIDTH {points}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\n"
            f"POINTS {points}\nDATA {data}\n{extra}").encode("ascii")


def test_pcd_checks_point_cap_before_backend(tmp_path, monkeypatch):
    path = tmp_path / "too-many.pcd"
    path.write_bytes(_pcd_header(points=meshio_opt.MAX_POINTS + 1, data="binary_compressed")
                     + struct.pack("<II", 0, 0))
    from pypcd4 import PointCloud
    called = []
    monkeypatch.setattr(PointCloud, "from_fileobj", lambda *args: called.append(True))
    with pytest.raises(ValueError, match="MAX_POINTS"):
        meshio_opt.read_pcd(str(path))
    assert not called


@pytest.mark.parametrize("payload", [
    _pcd_header(points=5_000_000, data="binary") ,
    _pcd_header(points=5_000_000, data="binary_compressed") + struct.pack("<II", 0, 4),
])
def test_pcd_binary_payload_budget_is_checked_before_backend(tmp_path, monkeypatch, payload):
    path = tmp_path / "short.pcd"
    path.write_bytes(payload)
    from pypcd4 import PointCloud
    called = []
    monkeypatch.setattr(PointCloud, "from_fileobj", lambda *args: called.append(True))
    with pytest.raises(ValueError, match="size mismatch|uncompressed size"):
        meshio_opt.read_pcd(str(path))
    assert not called


def test_pcd_count_cap_and_duplicate_points_use_parsed_metadata(tmp_path):
    path = tmp_path / "bad-count.pcd"
    raw = _pcd_header(points=1, data="ascii").replace(
        b"DATA ascii", b"POINTS 1000000000\nDATA ascii")
    path.write_bytes(raw)
    with pytest.raises(ValueError, match="MAX_POINTS"):
        meshio_opt.read_pcd(str(path))


def test_pcd_count_352_feature_cloud_is_accepted(tmp_path):
    path = tmp_path / "shot.pcd"
    points = 1
    header = _pcd_header(points=points, fields="x y z shot", sizes="4 4 4 4",
                          types="F F F F", counts="1 1 1 352", data="binary")
    path.write_bytes(header + b"\0" * ((3 + 352) * 4))
    P, attrs = meshio_opt.read_pcd(str(path))
    assert P.shape == (1, 3) and np.array_equal(P, np.zeros((1, 3)))
    assert attrs == {}


def _gltf_with_uri(tmp_path, uri, name="buffer.gltf"):
    path = tmp_path / name
    path.write_text(json.dumps({"asset": {"version": "2.0"},
                                "buffers": [{"uri": uri, "byteLength": 3}]}),
                    encoding="utf-8")
    return path


@pytest.mark.parametrize("body", ["AAAA!!!!", "QU!JD", "QUJD\x00\x00", "-_", "%3D"])
def test_gltf_data_uri_rejects_invalid_base64(tmp_path, body):
    path = _gltf_with_uri(tmp_path, "data:application/octet-stream;base64," + body)
    with pytest.raises(ValueError, match="base64"):
        meshio_opt.read_gltf(str(path))


def test_gltf_data_uri_requires_base64_and_accepts_ascii_whitespace(tmp_path):
    encoded = base64.b64encode(b"ABC").decode("ascii")
    valid = _gltf_with_uri(tmp_path, "data:application/octet-stream;BaSe64," +
                           encoded[:2] + " \n" + encoded[2:])
    assert meshio_opt.read_gltf(str(valid)) == []
    missing = _gltf_with_uri(tmp_path, "data:application/octet-stream," + encoded,
                             "missing-marker.gltf")
    with pytest.raises(ValueError, match=";base64"):
        meshio_opt.read_gltf(str(missing))


def _bvh(text, tmp_path, name="case.bvh"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_bvh_channel_names_are_case_insensitive_but_exact(tmp_path):
    text = """HIERARCHY
ROOT root
{
OFFSET 0 0 0
CHANNELS 1 xrotation
JOINT child
{
OFFSET 0 1 0
CHANNELS 0
}
}
MOTION
Frames: 1
Frame Time: 0.01
90
"""
    result = motionio.read_bvh(_bvh(text, tmp_path))
    assert np.allclose(result["positions"][0, 1], [0.0, 0.0, 1.0])
    assert result["channels"][0] == ["xrotation"]


@pytest.mark.parametrize("channel", ["Xbogus", "Qrotation", "Xfooposition", "Wposition"])
def test_bvh_unknown_channel_names_are_named_errors(tmp_path, channel):
    text = f"""HIERARCHY
ROOT root
{{
OFFSET 0 0 0
CHANNELS 1 {channel}
}}
MOTION
Frames: 1
Frame Time: 0.01
0
"""
    with pytest.raises(ValueError, match=channel):
        motionio.read_bvh(_bvh(text, tmp_path, channel + ".bvh"))


@pytest.mark.parametrize("text", [
    """HIERARCHY
ROOT root
{
OFFSET 1e308 0 0
CHANNELS 1 Xposition
}
MOTION
Frames: 1
Frame Time: 0.01
1e308
""",
    """HIERARCHY
ROOT root
{
OFFSET 1e308 0 0
CHANNELS 1 Xrotation
JOINT child
{
OFFSET 1e308 0 0
CHANNELS 0
}
}
MOTION
Frames: 1
Frame Time: 0.01
0
""",
    """HIERARCHY
ROOT root
{
OFFSET 1e308 0 0
CHANNELS 1 Xposition
JOINT child
{
OFFSET -1.7e308 0 0
CHANNELS 1 Xposition
}
}
MOTION
Frames: 1
Frame Time: 0.01
1e308 -1.7e308
""",
])
def test_bvh_rejects_nonfinite_forward_kinematics(tmp_path, text):
    with pytest.raises(ValueError, match="must be finite"):
        motionio.read_bvh(_bvh(text, tmp_path))


def test_bvh_accepts_large_finite_offsets_and_rotations(tmp_path):
    text = """HIERARCHY
ROOT root
{
OFFSET 1e9 0 0
CHANNELS 2 Xposition Zrotation
}
MOTION
Frames: 1
Frame Time: 0.01
1e9 7200
"""
    result = motionio.read_bvh(_bvh(text, tmp_path))
    assert np.isfinite(result["positions"]).all()


def _sidecar_ref(path, name):
    data = path.read_bytes()
    return {"$array": name, "sha256": hashlib.sha256(data).hexdigest()}


@pytest.mark.parametrize("kind", ["npz", "zip-npy", "object", "truncated", "text"])
def test_sidecar_rejects_non_npy_and_closes_files(tmp_path, kind):
    if kind == "npz":
        path = tmp_path / "array.npz"
        np.savez(path, first=np.array([1]), second=np.array([2]))
    elif kind == "zip-npy":
        path = tmp_path / "array.npy"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("values.npy", b"not an array")
    elif kind == "object":
        path = tmp_path / "array.npy"
        np.save(path, np.array(["x"], dtype=object), allow_pickle=True)
    elif kind == "truncated":
        path = tmp_path / "array.npy"
        np.save(path, np.arange(4))
        path.write_bytes(path.read_bytes()[:-3])
    else:
        path = tmp_path / "array.npy"
        path.write_text("not numpy", encoding="ascii")
    with pytest.raises(defs_io.DefinitionError):
        defs_io.resolve_sidecar(_sidecar_ref(path, path.name), str(tmp_path), where="$.value")
    path.unlink()


@pytest.mark.parametrize("array", [np.array(3), np.empty((0,)), np.zeros(0, dtype=[("x", "f8")])])
def test_sidecar_accepts_scalar_empty_and_structured_npy(tmp_path, array):
    path = tmp_path / "array.npy"
    np.save(path, array, allow_pickle=False)
    loaded = defs_io.resolve_sidecar(_sidecar_ref(path, path.name), str(tmp_path))
    try:
        assert isinstance(loaded, np.ndarray)
        assert loaded.dtype == array.dtype and loaded.shape == array.shape
    finally:
        del loaded
