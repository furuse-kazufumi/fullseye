"""Damaged files are refused by name, and unusual files are still read (fault search h03 on 1.3.2)."""
import gzip
import io
import struct
import tracemalloc
import wave
import zipfile

import numpy as np
import pytest

import bop
import dsp
import fileio
import materials
import mesh
import motionio
import raster
import volio


def _write(path, data):
    path.write_bytes(data if isinstance(data, bytes) else data.encode())
    return str(path)


def _refused(call, *words):
    with pytest.raises(ValueError) as err:
        call()
    for word in words:
        assert word in str(err.value), str(err.value)


# ---- LAS --------------------------------------------------------------------------------------------------------- #
def _las(path, version="1.2", point_format=3):
    laspy = pytest.importorskip("laspy")
    las = laspy.LasData(laspy.LasHeader(point_format=point_format, version=version))
    las.x, las.y, las.z = np.random.default_rng(0).random((3, 50))
    las.write(str(path))
    return bytearray(path.read_bytes())


@pytest.mark.parametrize("version, offset, fmt, values, word", [
    ("1.2", 100, "<I", (2 ** 31 - 1,), "variable length records"),
    ("1.4", 235, "<QI", (1875, 2 ** 31 - 1), "extended variable length records"),
    ("1.2", 107, "<I", (100_000_000,), "points"),
    ("1.4", 247, "<Q", (2 ** 60,), "points"),
])
def test_las_header_that_declares_more_than_the_file_holds(tmp_path, version, offset, fmt, values, word):
    import meshio_opt
    blob = _las(tmp_path / "a.las", version, 6 if version == "1.4" else 3)
    struct.pack_into(fmt, blob, offset, *values)
    path = _write(tmp_path / "b.las", bytes(blob))
    _refused(lambda: meshio_opt.read_las(path), "b.las", word)


@pytest.mark.parametrize("version, point_format", [("1.2", 3), ("1.4", 6)])
def test_las_cut_after_whole_points_is_refused_and_extra_bytes_are_not(tmp_path, version, point_format):
    import meshio_opt
    blob = bytes(_las(tmp_path / "a.las", version, point_format))
    record = struct.unpack_from("<H", blob, 105)[0]
    assert len(meshio_opt.read_las(str(tmp_path / "a.las"))[0]) == 50
    assert len(meshio_opt.read_las(_write(tmp_path / "more.las", blob + bytes(77)))[0]) == 50
    _refused(lambda: meshio_opt.read_las(_write(tmp_path / "cut.las", blob[:-2 * record])), "cut.las", "48 points")


# ---- gzip volumes ------------------------------------------------------------------------------------------------ #
NRRD = b"NRRD0004\ntype: uchar\ndimension: 3\nsizes: 2 2 2\nencoding: gzip\n\n"


def _nifti(shape=(2, 2, 2)):
    head = bytearray(352)
    struct.pack_into("<i", head, 0, 348)
    head[344:348] = b"n+1\0"
    struct.pack_into("<8h", head, 40, 3, *shape, 1, 1, 1, 1)
    struct.pack_into("<2h", head, 70, 2, 8)
    struct.pack_into("<8f", head, 76, 1, 1, 1, 1, 1, 1, 1, 1)
    struct.pack_into("<3f", head, 108, 352.0, 1.0, 0.0)
    head[123] = 2
    return bytes(head)


@pytest.mark.parametrize("read, front, head", [(fileio.nrrd_read, NRRD, b""), (fileio.nifti_read, b"", _nifti())])
def test_gzip_payload_is_not_unpacked_beyond_the_declared_size(read, front, head):
    body = bytes(range(8))
    whole = front + gzip.compress(head + body)
    want = np.arange(8, dtype=np.uint8).reshape((2, 2, 2), order="F")
    assert np.array_equal(read(whole)[0], want)
    two = front + gzip.compress((head + body)[:5]) + gzip.compress((head + body)[5:]) + bytes(16)     # members, zero padding: valid gzip
    assert np.array_equal(read(two)[0], want)
    bomb = front + gzip.compress(head + bytes(60_000_000))
    tracemalloc.start()
    try:
        _refused(lambda: read(bomb), "holds more")
        assert tracemalloc.get_traced_memory()[1] < 10e6
    finally:
        tracemalloc.stop()
    broken = bytearray(whole)
    broken[len(front) + 10] ^= 255
    _refused(lambda: read(bytes(broken)), read.__name__, "gz")
    for cut in range(len(front) + 1, len(whole)):                                                     # no cut is accepted
        _refused(lambda: read(whole[:cut]), read.__name__)
    checksum = bytearray(whole)
    checksum[-6] ^= 1
    _refused(lambda: read(bytes(checksum)), read.__name__)


# ---- TIFF -------------------------------------------------------------------------------------------------------- #
def _tiff(array, **options):
    tifffile = pytest.importorskip("tifffile")
    stream = io.BytesIO()
    tifffile.imwrite(stream, array, **options)
    return stream.getvalue()


KINDS = {"strips": {}, "tiles": {"tile": (16, 16)}, "zlib": {"compression": "zlib"}, "zlib tiles": {"compression": "zlib", "tile": (16, 16)},
         "rows": {"rowsperstrip": 7}, "big": {"bigtiff": True}, "big-endian": {"byteorder": ">"}}


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("dtype", ["u1", "u2", "f4"])
def test_a_tiff_that_was_cut_off_is_refused(tmp_path, kind, dtype):
    a = np.random.default_rng(0).integers(1, 255, (60, 80)).astype(dtype)
    if KINDS[kind].get("byteorder") == ">" and dtype == "u1":
        pytest.skip("one byte has no order")
    data = _tiff(a, **KINDS[kind])
    assert np.array_equal(raster.read_raster(_write(tmp_path / "a.tif", data))[0], a)
    for part in (0.0, 0.3, 0.6, 0.95):
        path = _write(tmp_path / "cut.tif", data[:max(8, int(len(data) * part))])
        _refused(lambda: raster.read_raster(path), "cut.tif")


@pytest.mark.parametrize("options", [{}, {"imagej": True}, {"compression": "zlib"}, {"tile": (16, 16)}, {"rowsperstrip": 3}])
def test_a_tiff_volume_that_was_cut_off_is_refused(tmp_path, options):
    a = np.random.default_rng(0).random((5, 40, 50)).astype("f4")
    data = _tiff(a, photometric="minisblack", **options)
    assert np.array_equal(volio.read_volume(_write(tmp_path / "v.tif", data))[0], a)
    for part in (0.3, 0.6, 0.95):
        path = _write(tmp_path / "cut.tif", data[:int(len(data) * part)])
        _refused(lambda: volio.read_volume(path), "cut.tif")


def test_a_tiff_with_too_little_data_for_its_size_is_refused(tmp_path):
    tifffile = pytest.importorskip("tifffile")
    data = bytearray(_tiff(np.arange(120, dtype=np.float32).reshape(4, 5, 6)))
    with tifffile.TiffFile(io.BytesIO(bytes(data))) as tif:
        at = tif.pages[0].tags["ImageWidth"].valueoffset
    data[at:at + 4] = (200_000).to_bytes(4, "little")
    path = _write(tmp_path / "wide.tif", bytes(data))
    _refused(lambda: volio.read_volume(path), "wide.tif", "damaged")


def test_unusual_tiffs_are_still_read(tmp_path):
    a = np.random.default_rng(0).integers(1, 255, (60, 80), np.uint8)
    colour = np.random.default_rng(1).integers(1, 255, (3, 60, 80), np.uint8)
    bits = a > 128
    for name, array, options in [("bits", bits, {"photometric": "minisblack"}), ("planes", colour, {"photometric": "rgb", "planarconfig": "separate"}),
                                 ("contig", np.moveaxis(colour, 0, -1), {"photometric": "rgb"}), ("tail", a, {})]:
        data = _tiff(array, **options) + (bytes(100) if name == "tail" else b"")
        got = raster.read_raster(_write(tmp_path / (name + ".tif"), data))[0]
        assert np.array_equal(got, array), name


def test_an_imagej_composite_lists_one_strip_for_all_its_channels(tmp_path):
    """As in the sample Composite.tif of ImageJ: three planes, but one entry in StripOffsets."""
    tifffile = pytest.importorskip("tifffile")
    a = np.random.default_rng(0).integers(0, 60_000, (3, 20, 30)).astype(np.uint16)
    data = bytearray(_tiff(a, photometric="rgb", planarconfig="separate", metadata=None))
    with tifffile.TiffFile(io.BytesIO(bytes(data))) as tif:
        tags, order = tif.pages[0].tags, tif.byteorder
        first = tif.pages[0].dataoffsets[0]
        for name, value in (("StripOffsets", first), ("StripByteCounts", a.nbytes)):
            tag = tags[name]
            struct.pack_into(order + "HHII", data, tag.offset, tag.code, 4, 1, value)
    path = _write(tmp_path / "composite.tif", bytes(data))
    assert np.array_equal(raster.read_raster(path)[0], a)
    assert np.array_equal(volio.read_volume(path)[0], a)
    _refused(lambda: raster.read_raster(_write(tmp_path / "cut.tif", bytes(data[:-100]))), "cut.tif")


def test_a_sparse_tiff_keeps_its_missing_tiles(tmp_path):
    """GDAL leaves out empty tiles: offset 0 and length 0 are no damage."""
    tifffile = pytest.importorskip("tifffile")
    a = np.full((32, 32), 7, np.uint8)
    data = bytearray(_tiff(a, tile=(16, 16)))
    with tifffile.TiffFile(io.BytesIO(bytes(data))) as tif:
        page = tif.pages[0]
        for tag in ("TileOffsets", "TileByteCounts"):
            tag = page.tags[tag]
            size = tag.valuebytecount // tag.count
            data[tag.valueoffset:tag.valueoffset + size] = bytes(size)
    a[:16, :16] = 0
    assert np.array_equal(raster.read_raster(_write(tmp_path / "sparse.tif", bytes(data)))[0], a)


def test_a_tiff_that_declares_billions_of_strips_is_refused_at_once(tmp_path):
    tifffile = pytest.importorskip("tifffile")
    data = bytearray(_tiff(np.ones((8, 8), np.uint8), rowsperstrip=1))
    with tifffile.TiffFile(io.BytesIO(bytes(data))) as tif:
        tag = tif.pages[0].tags["ImageLength"]
        data[tag.valueoffset:tag.valueoffset + tag.valuebytecount] = (2 ** 31 - 1).to_bytes(tag.valuebytecount, "little")
    path = _write(tmp_path / "long.tif", bytes(data))
    tracemalloc.start()
    try:
        _refused(lambda: raster.read_raster(path), "long.tif")
        assert tracemalloc.get_traced_memory()[1] < 50e6
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize("dtype", ["u2", "f4", "f8"])
@pytest.mark.parametrize("options", [{}, {"compression": "zlib"}, {"byteorder": ">"}, {"bigtiff": True}])
def test_a_colour_tiff_with_separate_channels_is_the_same_at_every_entrance(tmp_path, dtype, options):
    """OpenCV 5.1 gave unwritten memory: another picture with every read."""
    tifffile = pytest.importorskip("tifffile")
    import imgevolve
    import imgio
    one = np.random.default_rng(0).random((40, 50, 3))
    a = np.round(one * 65535).astype("u2") if dtype == "u2" else one.astype(dtype)
    want = a / 65535.0 if dtype == "u2" else a.astype(np.float64)
    path = str(tmp_path / "planar.tif")
    tifffile.imwrite(path, np.moveaxis(a, -1, 0), photometric="rgb", planarconfig="separate", **options)
    raw = (tmp_path / "planar.tif").read_bytes()
    for read in (lambda c: imgio.load(path, color=c), lambda c: imgio._load_bytes(raw, color=c), lambda c: imgevolve._imread(path, "color" if c else "image")):
        assert np.allclose(read(True), want, atol=1e-7)
        assert np.allclose(read(False), want @ [0.299, 0.587, 0.114], atol=1e-6)
    import acquire
    with acquire.Camera(str(tmp_path), gray=False) as camera:
        assert np.allclose(np.asarray(camera.grab()), want, atol=1e-7)
    (tmp_path / "planar.tif").write_bytes(raw[:len(raw) // 2])
    _refused(lambda: imgio.load(path), "planar.tif")


# ---- WAV --------------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("read", [dsp.read_wav, dsp.read_audio])
def test_a_wav_that_was_cut_off_is_refused(tmp_path, read):
    path = tmp_path / "a.wav"
    dsp.write_wav(str(path), np.sin(np.arange(1000) * 0.1), 8000)
    raw = path.read_bytes()
    assert len(read(str(path))[0]) == 1000
    assert len(read(_write(tmp_path / "tail.wav", raw + b"LIST\x04\0\0\0abcd"))[0]) == 1000
    for n in (0, 1, 11, 12, 20, 36, 43, 44, 45, len(raw) // 2, len(raw) // 2 + 1, len(raw) - 1):
        cut = _write(tmp_path / "cut.wav", raw[:n])
        _refused(lambda: read(cut), "cut.wav")
    noise = _write(tmp_path / "noise.wav", b"this is no sound file at all, only some text")
    _refused(lambda: dsp.read_wav(noise), "noise.wav")


@pytest.mark.parametrize("unknown", [0xFFFFFFFF, 0x7FFFFFFF, 0x7FFFF000])
def test_a_wav_from_a_pipe_has_no_length_and_is_read_to_its_end(tmp_path, unknown):
    path = tmp_path / "a.wav"
    with wave.open(str(path), "wb") as w:
        w.setparams((2, 2, 8000, 0, "NONE", ""))
        w.writeframes(np.arange(200, dtype="<i2").tobytes())
    raw = bytearray(path.read_bytes())
    struct.pack_into("<I", raw, 4, unknown)
    struct.pack_into("<I", raw, 40, unknown)
    for extra in (b"", b"\1", b"\1\2\3"):
        x, rate = dsp.read_wav(_write(tmp_path / "pipe.wav", bytes(raw) + extra))
        assert rate == 8000 and len(x) == 100


@pytest.mark.parametrize("ext", [".aiff", ".au", ".w64"])
def test_other_sound_files_that_were_cut_off_are_refused(tmp_path, ext):
    soundfile = pytest.importorskip("soundfile")
    path = tmp_path / ("a" + ext)
    soundfile.write(str(path), np.sin(np.arange(4000) * 0.1), 8000)
    raw = path.read_bytes()
    assert len(dsp.read_audio(str(path))[0]) == 4000
    for part in (0.3, 0.9):
        cut = _write(tmp_path / ("cut" + ext), raw[:int(len(raw) * part)])
        _refused(lambda: dsp.read_audio(cut), "cut" + ext, "cut off")


@pytest.mark.parametrize("ext", [".nii", ".nii.gz"])
def test_a_nifti_volume_that_was_cut_off_is_refused(tmp_path, ext):
    """SimpleITK filled the missing part with zeros."""
    pytest.importorskip("SimpleITK")
    a = np.random.default_rng(0).random((5, 6, 7)).astype(np.float32)
    path = str(tmp_path / ("v" + ext))
    volio.write_volume(path, a)
    raw = (tmp_path / ("v" + ext)).read_bytes()
    whole = raw + b"more" if ext == ".nii" else gzip.compress(gzip.decompress(raw) + b"more")
    for data in (raw, whole):
        assert np.array_equal(volio.read_volume(_write(tmp_path / ("w" + ext), data))[0], a)
    for part in (0.4, 0.65, 0.95):
        cut = _write(tmp_path / ("cut" + ext), raw[:int(len(raw) * part)])
        _refused(lambda: volio.read_volume(cut), "cut" + ext, "cut off")


# ---- meshes ------------------------------------------------------------------------------------------------------ #
def test_an_ascii_stl_that_was_cut_off_is_refused(tmp_path):
    v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1.0]])
    f = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
    text = fileio.mesh_write_stl((v, f), binary=False)
    end = text.index("endsolid")
    for whole in (text, text[:end + 8], text + text, text.replace("endsolid", "ENDSOLID"), text.replace("\n", "\r\n")):
        assert len(fileio.mesh_read_stl(whole)[1]) in (4, 8)
    for cut in (text[:text.index("endfacet", len(text) // 2) + 8], text[:end], text + text[:end], text[:end + 4]):
        _refused(lambda: fileio.mesh_read_stl(cut), "mesh_read_stl", "endsolid")
        path = _write(tmp_path / "cut.stl", cut)
        _refused(lambda: mesh.read_mesh(path), "cut.stl", "endsolid")


# ---- messages ---------------------------------------------------------------------------------------------------- #
def _npz(corrupt=False):
    stream = io.BytesIO()
    np.savez_compressed(stream, a=np.random.default_rng(0).random((4, 4, 4)))
    data = bytearray(stream.getvalue())
    if corrupt:
        data[300] ^= 255
    return bytes(data)


AGF = materials.AGF_EXAMPLE
LD = AGF.index("\nLD ")
PLY = ("ply\nformat ascii 1.0\nelement vertex 1\nproperty float x\nproperty float y\nproperty float z\nelement face 1\nend_header\n"
       "0 0 0\n3 0 0 0\n")
BVH = ("HIERARCHY\nROOT hip\n{\n  OFFSET 0 0 0\n  CHANNELS 3 Zrotation Xrotation Yrotation\n  End Site\n  {\n    OFFSET 0 1 0\n  }\n}\n"
       "MOTION\nFrames: 1\nFrame Time: 0.1\n0 0 0\n")


@pytest.mark.parametrize("read, name, data, words", [
    (raster.read_raster, "t.tif", b"II*\0\0\0\0\0", ["t.tif"]),
    (volio.read_volume, "v.npy", _npz(), ["v.npy", ".npz"]),
    (volio.read_volume, "v.npz", _npz(True), ["v.npz"]),
    (volio.read_volume, "v.npz", _npz()[:200], ["v.npz"]),
    (materials.read_glass_catalog_agf, "g.agf", AGF[:LD] + "\nLD 0.3" + AGF[AGF.index("\n", LD + 1):], ["read_glass_catalog_agf", "g.agf", "LD"]),
    (materials.read_glass_catalog_agf, "g.agf", AGF[:LD] + "\nLD 0.3 2.x" + AGF[AGF.index("\n", LD + 1):], ["g.agf", "line", "2.x"]),
    (motionio.read_bvh, "a.bvh", BVH.replace("ROOT hip\n", ""), ["read_bvh", "ROOT"]),
    (motionio.read_bvh, "a.bvh", BVH.replace("OFFSET 0 1 0", "OFFSET 0 1"), ["read_bvh"]),
    (motionio.read_bvh, "a.bvh", BVH.replace("0 0 0\n  CHANNELS", "0 zero 0\n  CHANNELS"), ["read_bvh", "a.bvh", "zero"]),
    (motionio.read_events, "e.csv", "x,y,t,p\n1\n", ["read_events", "e.csv", "4 columns"]),
    (motionio.read_events, "e.csv", "x,y,t,p\n1,2,0.1,1\n3,4\n", ["read_events", "e.csv"]),
    (bop.read_bop_results_csv, "b.csv", "scene_id,im_id,obj_id,score,R,t,time\n1,2,3,0.5,1 0 0 0 1 0 0 0 1\n", ["b.csv", "line 2", "t, time"]),
])
def test_a_damaged_file_is_named(tmp_path, read, name, data, words):
    path = _write(tmp_path / name, data)
    _refused(lambda: read(path), *words)


def test_a_ply_without_a_list_of_vertices_is_named():
    _refused(lambda: fileio.mesh_read_ply(PLY), "mesh_read_ply", "vertex_indices")


def test_the_undamaged_forms_of_these_files_are_read(tmp_path):
    assert motionio.read_bvh(_write(tmp_path / "a.bvh", BVH))["names"] == ["hip", "hip_end"]
    assert materials.read_glass_catalog_agf(_write(tmp_path / "g.agf", AGF))
    assert volio.read_volume(_write(tmp_path / "v.npz", _npz()))[0].shape == (4, 4, 4)
    assert zipfile.is_zipfile(tmp_path / "v.npz")
    assert len(motionio.read_events(_write(tmp_path / "e.csv", "x,y,t,p\n1,2,0.1,1\n3,4,0.2,0\n"))["x"]) == 2
