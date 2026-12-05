"""FI5 file-I/O regressions: exact volume products, bounded PCD, and strict readers.

FI5 の回帰試験。巨大な実確保はせず、見出し検査の前で番人を置いて確認する。
"""

import base64
import hashlib
import io
import json
import struct
import tracemalloc
import zipfile

import numpy as np
import pytest

import defs_io
import meshio_opt
import motionio
import volio
from fullseye.mcp import opworker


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


def test_npz_complex128_raw_size_is_checked_before_read_array(tmp_path, monkeypatch):
    nvox = volio.MAX_VOLUME_BYTES // 16 + 1
    path = _npz_with_header(tmp_path, (nvox, 1, 1), np.complex128, "complex.npz")
    called = []
    monkeypatch.setattr(np.lib.format, "read_array", lambda *a, **k: called.append(True))
    with pytest.raises(ValueError, match="raw bytes"):
        volio._read_npz(str(path), None)
    assert not called


def test_opworker_rejects_negative_shape_dimension():
    with pytest.raises(ValueError, match="dimension 1 is negative"):
        opworker._checked_shape_product((2, -1, 3))


def test_pcd_read_does_not_preallocate_the_file_cap(tmp_path, monkeypatch):
    from pypcd4 import PointCloud

    path = tmp_path / "small.pcd"
    path.write_bytes(_pcd_header(points=10, data="binary") + b"\0" * (10 * 3 * 4))
    monkeypatch.setattr(meshio_opt, "MAX_FILE_BYTES", 4 * 1024 * 1024)
    # Import/backend setup is outside the measurement; この回帰の対象は
    # MAX_FILE_BYTES 分を無条件に確保する BufferedReader の割当てである。
    assert PointCloud is not None
    tracemalloc.start()
    try:
        points, attrs = meshio_opt.read_pcd(str(path))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert points.shape == (10, 3) and attrs == {}
    assert peak < 3 * 1024 * 1024


@pytest.mark.parametrize("broken", [b"POINTS  !", b"DATA  !"])
def test_pcd_backend_header_errors_are_named_value_errors(tmp_path, broken):
    path = tmp_path / "broken-header.pcd"
    raw = _pcd_header(points=1, data="binary")
    if broken.startswith(b"POINTS"):
        raw = raw.replace(b"POINTS 1\n", broken + b"\n")
    else:
        raw = raw.replace(b"DATA binary\n", broken + b"\n")
    path.write_bytes(raw)
    with pytest.raises(ValueError, match="not a valid PCD file") as excinfo:
        meshio_opt.read_pcd(str(path))
    assert str(path) in str(excinfo.value)


def test_pcd_count_total_is_checked_before_backend(tmp_path, monkeypatch):
    path = tmp_path / "too-many-fields.pcd"
    path.write_bytes(_pcd_header(points=1, fields="x y z", sizes="4 4 4",
                                 types="F F F", counts="1 1 1000000", data="binary"))
    from pypcd4 import PointCloud
    called = []
    monkeypatch.setattr(PointCloud, "from_fileobj", lambda *args: called.append(True))
    with pytest.raises(ValueError, match="MAX_PCD_COUNT"):
        meshio_opt.read_pcd(str(path))
    assert not called


def test_small_real_lzf_pcd_roundtrip(tmp_path):
    from pypcd4 import Encoding, PointCloud

    values = np.arange(30, dtype=np.float32).reshape(10, 3)
    path = tmp_path / "real-lzf.pcd"
    PointCloud.from_xyz_points(values).save(str(path), encoding=Encoding.BINARY_COMPRESSED)
    assert b"DATA binary_compressed" in path.read_bytes()
    points, _ = meshio_opt.read_pcd(str(path))
    assert points.shape == (10, 3) and np.allclose(points, values)


def _pcd_header(*, points, fields="x y z", sizes="4 4 4", types="F F F",
                counts="1 1 1", data="binary", extra=""):
    return ("# .PCD v0.7 - Point Cloud Data file format\n"
            "VERSION .7\n"
            f"FIELDS {fields}\nSIZE {sizes}\nTYPE {types}\nCOUNT {counts}\n"
            f"WIDTH {points}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\n"
            f"POINTS {points}\nDATA {data}\n{extra}").encode("ascii")


def _lzf_zero_payload(size):
    """Build a valid LZF stream whose decoded bytes are all zero."""
    assert size >= 2
    payload = bytearray(b"\x01\0\0")
    blocks, remainder = divmod(size - 2, 264)
    payload.extend(b"\xe0\xff\0" * blocks)
    if remainder == 1:
        payload.extend(b"\0\0")
    elif 2 <= remainder <= 8:
        payload.extend(bytes([remainder - 1]) + b"\0" * remainder)
    elif remainder:
        payload.extend(bytes([0xe0, remainder - 9, 0]))
    return bytes(payload)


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


def test_pcd_decoded_size_cap_is_checked_before_lzf(tmp_path, monkeypatch):
    path = tmp_path / "over-cap.pcd"
    expected = 10 * 3 * 4
    path.write_bytes(_pcd_header(points=10, data="binary_compressed")
                     + struct.pack("<II", 1, expected) + b"x")
    monkeypatch.setattr(meshio_opt, "MAX_DECODED_BYTES", expected - 1)
    import pypcd4.pypcd4 as pypcd_module

    called = []
    monkeypatch.setattr(pypcd_module.lzf, "decompress",
                        lambda *args: called.append(args))
    with pytest.raises(ValueError, match="MAX_DECODED_BYTES"):
        meshio_opt.read_pcd(str(path))
    assert not called


def test_pcd_default_decoded_size_cap_is_real_and_before_lzf(tmp_path, monkeypatch):
    """出荷時の展開後上限を試験時の差し替えなしで実効確認する。

    Verify that the shipped decoded-size cap is effective without test-time
    replacement.
    """
    assert 2_400_000_000 <= meshio_opt.MAX_DECODED_BYTES < 2**32
    itemsize = 20
    points = meshio_opt.MAX_DECODED_BYTES // itemsize + 1
    expected = points * itemsize
    compressed = _lzf_zero_payload(expected)
    path = tmp_path / "over-default-cap.pcd"
    path.write_bytes(
        _pcd_header(points=points, fields="x y z rgb intensity",
                    sizes="4 4 4 4 4", types="F F F F F",
                    counts="1 1 1 1 1", data="binary_compressed")
        + struct.pack("<II", len(compressed), expected)
        + compressed
    )
    import pypcd4.pypcd4 as pypcd_module

    called = []
    monkeypatch.setattr(pypcd_module.lzf, "decompress",
                        lambda *args: called.append(args))
    with pytest.raises(ValueError, match="MAX_DECODED_BYTES"):
        meshio_opt.read_pcd(str(path))
    assert not called


def test_pcd_hostile_uint32_payload_does_not_reach_lzf(tmp_path, monkeypatch):
    # Keep this small on disk while matching the declared 2.4 GB xyz payload.
    # 小さなファイルで宣言上の 2.4 GB xyz payload を再現する。
    header = (b"# " + b"x" * 53 + b"\n"
              b"FIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\n"
              b"WIDTH 200000000\nPOINTS 200000000\nDATA binary_compressed\n")
    raw = header + struct.pack("<II", 1, 2_400_000_000) + b"x"
    assert len(raw) == 168
    path = tmp_path / "hostile.pcd"
    path.write_bytes(raw)
    import pypcd4.pypcd4 as pypcd_module

    called = []
    monkeypatch.setattr(pypcd_module.lzf, "decompress",
                        lambda *args: called.append(args))
    with pytest.raises(ValueError, match="LZF expansion bound"):
        meshio_opt.read_pcd(str(path))
    assert not called


@pytest.mark.parametrize("points, itemsize", [(40_000_000, 16), (200_000_000, 12)])
def test_pcd_large_valid_compressed_payload_passes_preflight(tmp_path, monkeypatch,
                                                             points, itemsize):
    """Large valid clouds are not rejected by the hostile-input ratio guard."""
    expected = points * itemsize
    compressed = _lzf_zero_payload(expected)
    compressed_size = len(compressed)
    fields = "x y z intensity" if itemsize == 16 else "x y z"
    sizes = "4 4 4 4" if itemsize == 16 else "4 4 4"
    path = tmp_path / ("large-%d.pcd" % points)
    path.write_bytes(
        _pcd_header(points=points, fields=fields, sizes=sizes,
                    types="F F F F" if itemsize == 16 else "F F F",
                    counts="1 1 1 1" if itemsize == 16 else "1 1 1",
                    data="binary_compressed")
        + struct.pack("<II", compressed_size, expected)
        + compressed
    )
    from pypcd4 import PointCloud

    called = []

    class BackendReached(Exception):
        pass

    def backend_guard(*args, **kwargs):
        called.append(True)
        raise BackendReached

    monkeypatch.setattr(PointCloud, "from_fileobj", backend_guard)
    with pytest.raises(ValueError, match="not a valid PCD file"):
        meshio_opt.read_pcd(str(path))
    assert called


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


@pytest.mark.parametrize("body", ["QUJéD", "Ｑ", "QUJD\u00a0"])
def test_gltf_data_uri_rejects_non_ascii_base64_with_context(tmp_path, body):
    path = _gltf_with_uri(tmp_path, "data:application/octet-stream;base64," + body,
                          "non-ascii.gltf")
    with pytest.raises(ValueError, match="buffer 0.*base64") as excinfo:
        meshio_opt.read_gltf(str(path))
    assert str(path) in str(excinfo.value)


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


def test_bvh_uppercase_xrotation_is_applied(tmp_path):
    text = """HIERARCHY
ROOT root
{
OFFSET 0 0 0
CHANNELS 1 XROTATION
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
    result = motionio.read_bvh(_bvh(text, tmp_path, "uppercase-xrotation.bvh"))
    assert np.allclose(result["positions"][0, 1], [0.0, 0.0, 1.0])
    assert result["channels"][0] == ["XROTATION"]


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


@pytest.mark.parametrize("channels", ["-1", "1.5", "2 Xrotation JOINT child"])
def test_bvh_channel_count_errors_do_not_consume_joint_tokens(tmp_path, channels):
    text = f"""HIERARCHY
ROOT root
{{
OFFSET 0 0 0
CHANNELS {channels}
}}
MOTION
Frames: 1
Frame Time: 0.01
0
"""
    with pytest.raises(ValueError, match="CHANNELS"):
        motionio.read_bvh(_bvh(text, tmp_path, "bad-channels.bvh"))


def test_mha_huge_declared_shape_is_rejected_before_execute(tmp_path):
    pytest.importorskip("SimpleITK")
    path = tmp_path / "huge.mha"
    path.write_text("""ObjectType = Image
NDims = 3
DimSize = 4194304 2097152 2097152
ElementType = MET_UCHAR
ElementDataFile = LOCAL
""", encoding="ascii")
    with pytest.raises(ValueError, match="MAX_VOLUME_BYTES"):
        volio.read_volume(str(path))


def test_studio_input_preserves_missing_npy_oserror(tmp_path):
    import studio_program

    with pytest.raises(FileNotFoundError):
        studio_program._studio_input(str(tmp_path / "missing.npy"))


@pytest.mark.parametrize("kind", ["empty", "zip"])
def test_studio_input_rejects_unreadable_npy_as_value_error(tmp_path, kind):
    import studio_program

    path = tmp_path / "bad.npy"
    if kind == "empty":
        path.write_bytes(b"")
    else:
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("values.npy", b"not an array")
    with pytest.raises(ValueError, match="expected an NPY ndarray|expected a readable NPY ndarray"):
        studio_program._studio_input(str(path))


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
