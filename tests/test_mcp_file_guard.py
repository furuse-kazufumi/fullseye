# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Files that MCP opens: what is refused and what stays usable / MCP が開くファイルの断りと、今までどおり使える物。"""

import json
import os
import stat
import struct
import sys

import numpy as np
import pytest

import meshio_opt
from fullseye.mcp import Catalog, server, tables
from fullseye.mcp.handles import HandleError, HandleStore


@pytest.fixture(scope="module")
def cat():
    from fullseye.mcp.opworker import close_worker

    yield Catalog.load()
    close_worker()


@pytest.fixture
def places(tmp_path):
    root, outside = tmp_path / "open", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    return root, outside


@pytest.fixture
def store(places, tmp_path):
    return HandleStore(roots=[str(places[0])], thumb_dir=str(tmp_path / "thumbs"))


def _ask(cat, store, tool, **arguments):
    """(ok, structured answer or refusal text); an internal error fails the test / 内部エラーは不合格。"""
    reply = server.dispatch({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                             "params": {"name": "fullseye_" + tool, "arguments": arguments}}, cat, store)
    if "error" in reply:
        assert reply["error"]["code"] == -32602, reply
        return False, reply["error"]["message"]
    result = reply["result"]
    return (not result["isError"]), (result["content"][0]["text"] if result["isError"] else result["structuredContent"])


def _document(uri=None):
    buffer = {"byteLength": 36} if uri is None else {"byteLength": 36, "uri": uri}
    return {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}], "buffers": [buffer],
            "bufferViews": [{"buffer": 0, "byteLength": 36}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}]}


def _glb(*documents, blob=b""):
    body = b""
    for document in documents:
        text = json.dumps(document).encode()
        text += b" " * (-len(text) % 4)
        body += struct.pack("<I4s", len(text), b"JSON") + text
    if blob:
        body += struct.pack("<I4s", len(blob), b"BIN\0") + blob
    return struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body


TRIANGLE = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], "<f4")


@pytest.fixture
def no_network(monkeypatch):
    """Never let a stand-in network name reach the system, even if a guard breaks / 守りが壊れても OS に渡さない。"""
    asked = []
    for module, name in ((os.path, "isfile"), (os, "stat"), (os, "lstat"), (os, "open"), (os.path, "realpath")):
        def guard(path, *args, _real=getattr(module, name), **kwargs):
            if "stand-in" in str(path):
                asked.append(str(path))
                raise FileNotFoundError("a stand-in network name was asked for")
            return _real(path, *args, **kwargs)
        monkeypatch.setattr(module, name, guard)
    return asked


# ---- 1. glTF buffers ------------------------------------------------------ #
def test_a_network_name_in_a_second_json_chunk_is_not_asked_for(tmp_path, no_network):
    pytest.importorskip("pygltflib")
    raw = _glb({"asset": {"version": "2.0"}}, _document("//stand-in/share/far.bin"))
    with pytest.raises(ValueError, match="exactly one JSON chunk"):
        tables.decode_geometry(".glb", np.frombuffer(raw, np.uint8), str(tmp_path))
    assert not no_network


@pytest.mark.parametrize("uri", ["near.bin", "../outside/far.bin"])
def test_a_glb_with_two_json_chunks_is_refused_before_any_buffer(cat, store, places, uri):
    (places[0] / "near.bin").write_bytes(TRIANGLE.tobytes())
    (places[0] / "two.glb").write_bytes(_glb({"asset": {"version": "2.0"}}, _document(uri)))
    ok, text = _ask(cat, store, "load_image", path="two.glb")
    assert not ok and "exactly one JSON chunk" in text, text


@pytest.mark.parametrize("uri", ["far.bin", "//stand-in/share/far.bin"])
def test_reader_can_refuse_buffers_in_other_files_without_looking(monkeypatch, uri):
    pytest.importorskip("pygltflib")
    from types import SimpleNamespace

    monkeypatch.setattr(os.path, "isfile", lambda p: pytest.fail("The buffer path must not be looked at"))
    gltf = SimpleNamespace(buffers=[SimpleNamespace(uri=uri, byteLength=36)])
    with pytest.raises(ValueError, match="self-contained"):
        meshio_opt._gltf_buffers(gltf, ".", "part", external=False)


@pytest.mark.parametrize("name", ["part.glb", "part.gltf"])
def test_a_bin_beside_the_file_still_works(store, places, name):
    pytest.importorskip("pygltflib")
    (places[0] / "part 部品.bin").write_bytes(TRIANGLE.tobytes())
    document = _document("part%20部品.bin")
    path = places[0] / name
    path.write_bytes(_glb(document) if name.endswith("glb") else json.dumps(document).encode())
    np.testing.assert_array_equal(meshio_opt.read_gltf_merged(str(path))[0], TRIANGLE)
    _item, meta, _note = server._load_3d(name, store, {})
    np.testing.assert_array_equal(store.get(meta["handle"])[1][0], TRIANGLE)


@pytest.mark.parametrize("uri", ["../outside/far.bin", "%2e%2e/outside/far.bin", "//stand-in/share/far.bin", "ABSOLUTE"])
def test_showing_a_gltf_never_reads_a_buffer_outside_the_roots(store, places, no_network, uri):
    pytest.importorskip("pygltflib")
    far = places[1] / "far.bin"
    far.write_bytes(TRIANGLE.tobytes())
    uri = far.as_posix() if uri == "ABSOLUTE" else uri
    (places[0] / "part.glb").write_bytes(_glb(_document(uri)))
    with pytest.raises(HandleError, match="outside the open roots|UNC paths are refused"):
        server._load_3d("part.glb", store, {})
    assert not no_network


def test_a_self_contained_glb_still_loads(cat, store, places):
    pytest.importorskip("pygltflib")
    (places[0] / "one.glb").write_bytes(_glb(_document(), blob=TRIANGLE.tobytes()))
    ok, answer = _ask(cat, store, "load_image", path="one.glb")
    assert ok, answer
    np.testing.assert_array_equal(store.get(answer["vertices"]["handle"])[1], TRIANGLE)


# ---- 2. the opened file --------------------------------------------------- #
@pytest.mark.parametrize("name", ["t.npy", "t.obj"])
def test_a_file_that_moves_outside_after_the_check_is_not_read(cat, store, places, monkeypatch, name):
    root, outside = places
    for folder in places:
        (folder / "d").mkdir()
        np.save(folder / "d" / "t.npy", np.eye(3))
        (folder / "d" / "t.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    check = tables._data_path

    def swap(path, roots):
        found = check(path, roots)
        (root / "d").rename(root / "before")
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(outside / "d"), str(root / "d"))
        else:
            os.symlink(outside / "d", root / "d")
        return found

    monkeypatch.setattr(tables, "_data_path", swap)
    try:
        ok, text = _ask(cat, store, "load_image", path="d/" + name, **({"kind": "table"} if name == "t.npy" else {}))
    finally:
        (os.rmdir if os.name == "nt" else os.unlink)(root / "d")
    assert not ok and "moved outside the open roots" in text, text


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs a POSIX pipe")
def test_a_pipe_in_place_of_the_file_is_refused_without_waiting(places):
    pipe = places[0] / "pipe.npy"
    os.mkfifo(pipe)
    with pytest.raises(HandleError, match="not a regular file"), tables.open_inside(str(pipe), [str(places[0])]):
        pass


# ---- 3. windows ----------------------------------------------------------- #
@pytest.mark.parametrize("name", ["part", "part.stl", "part.ply", "scan.xyz"])
def test_a_window_named_like_a_mesh_file_is_loaded(cat, store, monkeypatch, name):
    import fullseye_view

    picture = np.arange(64.0).reshape(8, 8)
    monkeypatch.setattr(fullseye_view, "window_data", lambda n, *a, **k: (
        picture, {"window": "W1", "name": n, "kind": "image", "source": None}))
    monkeypatch.setattr(fullseye_view, "window_image", lambda n, *a, **k: (
        picture, {"window": "W1", "name": n, "grey_from_colour": False}))
    ok, answer = _ask(cat, store, "load_image", path="window:" + name, vision="none")
    assert ok, answer
    np.testing.assert_array_equal(store.get(answer["handle"])[1], picture)


# ---- 4 and 6. damaged headers and long texts ------------------------------- #
def _npy(descr="'<f8'", shape="(3, 3)", body=b""):
    header = ("{'descr': %s, 'fortran_order': False, 'shape': %s, }\n" % (descr, shape)).encode()
    return b"\x93NUMPY\x02\x00" + struct.pack("<I", len(header)) + header + body


@pytest.mark.parametrize("raw", [_npy("()"), _npy("('<f8',)"), _npy(shape="(True, 3)", body=bytes(24)),
                                 _npy(shape="(" + "-" * 9000 + "1,)")], ids=["empty", "single", "bool", "nested"])
def test_a_damaged_npy_header_is_refused_with_a_sentence(cat, store, places, raw):
    (places[0] / "bad.npy").write_bytes(raw)
    ok, text = _ask(cat, store, "load_image", path="bad.npy", kind="table")
    assert not ok and "invalid" in text, text


@pytest.mark.parametrize("raw", [_npy("[('%s', '<f8')]" % ("A" * 8000), "(1,)", bytes(8)), _npy(shape="(" + "0," * 3000 + ")")],
                         ids=["dtype", "shape"])
def test_text_from_a_file_is_short_in_a_refusal(cat, store, places, raw):
    (places[0] / "long.npy").write_bytes(raw)
    ok, text = _ask(cat, store, "load_image", path="long.npy", kind="table")
    assert not ok and len(text) < 200, len(text)


def _marked(monkeypatch, name, tag):
    """Report *name* as a reparse point with *tag* / *name* を札つきのファイルに見せる。"""
    real = os.lstat

    class Info:
        def __init__(self, info):
            self.st_mode, self.st_file_attributes, self.st_reparse_tag = info.st_mode, stat.FILE_ATTRIBUTE_REPARSE_POINT, tag

    monkeypatch.setattr(os, "lstat", lambda p, *a, **k: Info(real(p)) if str(p).endswith(name) else real(p, *a, **k))


def test_a_file_kept_by_a_cloud_drive_is_read(cat, store, places, monkeypatch):
    np.save(places[0] / "cloud.npy", np.eye(3))
    _marked(monkeypatch, "cloud.npy", 0x9000001A)
    ok, answer = _ask(cat, store, "load_image", path="cloud.npy", kind="table")
    assert ok, answer


def test_an_unknown_kind_of_link_is_refused_with_a_sentence(cat, store, places, monkeypatch):
    np.save(places[0] / "odd.npy", np.eye(3))
    _marked(monkeypatch, "odd.npy", 0xA000001D)

    def readlink(path):
        raise ValueError("not a symbolic link")

    monkeypatch.setattr(os, "readlink", readlink)
    ok, text = _ask(cat, store, "load_image", path="odd.npy", kind="table")
    assert not ok and "unsupported kind of link" in text, text


# ---- 5. the root as the user wrote it ------------------------------------- #
@pytest.mark.parametrize("name", ["t.npy", "part.obj"])
def test_the_configured_spelling_of_a_root_is_accepted(cat, places, tmp_path, monkeypatch, name):
    root, _outside = places
    np.save(root / "t.npy", np.eye(3))
    (root / "part.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    np.save(tmp_path / "private.npy", np.eye(3))
    link = tmp_path / "my link"
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(root), str(link))
    else:
        os.symlink(root, link)
    try:
        monkeypatch.setenv("FULLSEYE_MCP_ROOT", str(link))
        store = HandleStore(thumb_dir=str(tmp_path / "thumbs"))
        kind = {"kind": "table"} if name == "t.npy" else {}
        ok, answer = _ask(cat, store, "load_image", path=str(link / name), **kind)
        assert ok, answer
        ok, text = _ask(cat, store, "load_image", path=str(link / ".." / "private.npy"), kind="table")
        assert not ok and "outside the open roots" in text, text
    finally:
        (os.rmdir if os.name == "nt" else os.unlink)(link)


# ---- what worked keeps working -------------------------------------------- #
@pytest.mark.parametrize("name", ["p.png", "./p.png", "sub/../p.png", "sub dir/写真 1.png", "a.npy", "v.npy", "ABS/p.png",
                                  "ABS/sub dir/写真 1.png"])
def test_picture_paths_are_read_as_before(cat, store, places, name):
    Image = pytest.importorskip("PIL.Image")
    root = places[0]
    (root / "sub").mkdir()
    (root / "sub dir").mkdir()
    picture = np.arange(4096, dtype=np.uint8).reshape(64, 64)
    for target in ("p.png", "sub dir/写真 1.png"):
        Image.fromarray(picture).save(root / target)
    np.save(root / "a.npy", np.eye(3))
    np.save(root / "v.npy", np.zeros((2, 3, 4, 5)))
    ok, answer = _ask(cat, store, "load_image", path=name.replace("ABS", str(root)), vision="none")
    assert ok, answer
    assert answer["provenance"][0]["load"].startswith("<root>/")


@pytest.mark.parametrize("name", ["", "NUL", "nothere.png", "../outside/q.png"])
def test_picture_refusals_stay_refusals(cat, store, name):
    assert not _ask(cat, store, "load_image", path=name)[0]


@pytest.mark.parametrize("name", ["表 1.npy", "sub dir/表 1.npy", "./sub dir/../表 1.npy", "ABS/sub dir/表 1.npy", "link/表 1.npy"])
def test_table_paths_with_spaces_japanese_and_inner_links(cat, store, places, name):
    root = places[0]
    (root / "sub dir").mkdir()
    for folder in (root, root / "sub dir"):
        np.save(folder / "表 1.npy", np.eye(3))
    if name.startswith("link"):
        if sys.platform == "win32":
            import _winapi

            _winapi.CreateJunction(str(root / "sub dir"), str(root / "link"))
        else:
            os.symlink(root / "sub dir", root / "link")
    ok, answer = _ask(cat, store, "load_image", path=name.replace("ABS", str(root)), kind="table")
    assert ok, answer
