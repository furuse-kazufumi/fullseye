# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Files that MCP opens: what is refused and what stays usable / MCP が開くファイルの断りと、今までどおり使える物。"""

import builtins
import json
import os
import stat
import struct
import sys
import threading
import time

import numpy as np
import pytest

import meshio_opt
from fullseye.mcp import Catalog, files, server, tables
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
    for module, name in ((os.path, "isfile"), (os, "stat"), (os, "lstat"), (os, "open"), (os, "scandir"), (os, "readlink"),
                         (os.path, "realpath"), (builtins, "open")):
        def guard(path, *args, _real=getattr(module, name), **kwargs):
            if "stand-in" in str(path) and (os.name == "nt" or "\\" not in str(path)):   # elsewhere a backslash is a letter
                asked.append(str(path))
                raise FileNotFoundError("a stand-in network name was asked for")
            return _real(path, *args, **kwargs)
        monkeypatch.setattr(module, name, guard)
    for name in ("folder", "under"):                                   # the Windows calls that do not go through os
        def call(self, *args, _real=getattr(files._Handles, name), **kwargs):
            if "stand-in" in str(args):
                asked.append(str(args))
                raise files.Refused("missing")
            return _real(self, *args, **kwargs)
        monkeypatch.setattr(files._Handles, name, call)
    return asked


def _link(target, link):
    """A folder link that needs no rights / 権限の要らないフォルダのリンク。"""
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link)


def _unlink(link):
    (os.rmdir if os.name == "nt" else os.unlink)(link)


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
@pytest.mark.parametrize("name", ["part.glb", "part.gltf"])
def test_showing_a_gltf_never_reads_a_buffer_outside_the_roots(store, places, no_network, name, uri):
    pytest.importorskip("pygltflib")
    far = places[1] / "far.bin"
    far.write_bytes(TRIANGLE.tobytes())
    uri = far.as_posix() if uri == "ABSOLUTE" else uri
    document = _document(uri)
    (places[0] / name).write_bytes(_glb(document) if name.endswith("glb") else json.dumps(document).encode())
    with store.holding(), pytest.raises(HandleError, match="outside the open folders"):
        server._load_3d(name, store, {})
    assert not no_network


def test_a_self_contained_glb_still_loads(cat, store, places):
    pytest.importorskip("pygltflib")
    (places[0] / "one.glb").write_bytes(_glb(_document(), blob=TRIANGLE.tobytes()))
    ok, answer = _ask(cat, store, "load_image", path="one.glb")
    assert ok, answer
    np.testing.assert_array_equal(store.get(answer["vertices"]["handle"])[1], TRIANGLE)


# ---- 2. the file between the check and the reader ------------------------- #
KIND = {"t.npy": {"kind": "table"}, "p.npy": {"vision": "none"}, "t.obj": {}}


def _twins(places):
    """The same names inside and outside the root / 根の中と外の、同じ名前のファイル。"""
    for folder, value in zip(places, (1.0, 7.0)):
        (folder / "d").mkdir()
        for name in ("t.npy", "p.npy"):
            np.save(folder / "d" / name, np.full((3, 3), value))
        (folder / "d" / "t.obj").write_text("v 0 0 0\nv %g 0 0\nv 0 1 0\nf 1 2 3\n" % value)


@pytest.mark.parametrize("name", sorted(KIND))
def test_a_folder_that_becomes_a_link_after_the_check_is_not_followed(cat, store, places, monkeypatch, name):
    root, outside = places
    _twins(places)
    check = files._under_root

    def swap(*args):
        found = check(*args)
        if not (root / "before").exists():
            (root / "d").rename(root / "before")
            _link(outside / "d", root / "d")
        return found

    monkeypatch.setattr(files, "_under_root", swap)
    try:
        ok, text = _ask(cat, store, "load_image", path="d/" + name, **KIND[name])
    finally:
        _unlink(root / "d")
    assert not ok and ("link points outside" in text or "根の外" in text), text


@pytest.mark.skipif(os.name == "nt", reason="Windows opens the file and refuses links in one call")
@pytest.mark.parametrize("name", sorted(KIND))
def test_a_file_that_moves_outside_after_the_look_for_links_is_not_read(cat, store, places, monkeypatch, name):
    root, outside = places
    _twins(places)
    look = files._first_link

    def swap(*args):
        found = look(*args)
        (root / "d").rename(root / "before")
        _link(outside / "d", root / "d")
        return found

    monkeypatch.setattr(files, "_first_link", swap)
    ok, text = _ask(cat, store, "load_image", path="d/" + name, **KIND[name])
    assert not ok and ("moved outside the open roots" in text or "changed while it was being opened" in text), text


@pytest.mark.skipif(os.name != "nt", reason="the strict open of Windows")
@pytest.mark.parametrize("at", ["folder", "deeper folder"])
def test_the_strict_open_fails_at_a_link_instead_of_following_it(places, at):
    root, outside = places
    _twins(places)
    link = root / "link" if at == "folder" else root / "d" / "link"
    _link(outside / "d", link)
    parts = [*link.relative_to(root).parts, "t.npy"]
    try:
        with files._Handles() as handles, pytest.raises(files._Reparse):
            handles.under(handles.folder(str(root)), parts, files._FILE)
        with files._Handles() as handles:                              # the same names without the flag do lead outside
            seen = handles.location(handles.under(handles.folder(str(root)), parts, files._THROUGH))
        assert os.path.normcase(seen) == os.path.normcase(os.path.realpath(outside / "d" / "t.npy"))
    finally:
        _unlink(link)


def test_swapping_a_folder_all_the_time_never_gives_the_outside_file(store, places):
    root, outside = places
    _twins(places)
    stop, swaps = threading.Event(), [0]

    def swapper():
        while not stop.is_set():
            try:
                os.rename(root / "d", root / "real")
                _link(outside / "d", root / "d")
                swaps[0] += 1
                time.sleep(0)
                _unlink(root / "d")
                os.rename(root / "real", root / "d")
            except OSError:                                            # a reader holds the folder: try to put it back
                for undo in (lambda: _unlink(root / "d"), lambda: os.rename(root / "real", root / "d")):
                    if (root / "real").exists():
                        try:
                            undo()
                        except OSError:
                            pass

    thread = threading.Thread(target=swapper)
    thread.start()
    read, refused, until = 0, 0, time.monotonic() + 2
    try:
        while time.monotonic() < until:
            try:
                value = store.load("d/p.npy", _register=False)["_value"]
            except HandleError:
                refused += 1
            else:
                assert value[0, 0] == 1.0
                read += 1
    finally:
        stop.set()
        thread.join()
        if (root / "real").exists() and os.path.lexists(root / "d"):
            _unlink(root / "d")
    assert swaps[0] and read + refused, (swaps, read, refused)


def test_a_picture_that_moves_after_the_open_never_gives_other_content(cat, store, places, monkeypatch):
    root, outside = places
    _twins(places)
    check = HandleStore._check_path

    def late(self, *args, **kwargs):
        real = check(self, *args, **kwargs)
        try:
            (root / "d").rename(root / "before")
            _link(outside / "d", root / "d")
        except PermissionError:                                        # Windows: the open file keeps its folder in place
            pass
        return real

    monkeypatch.setattr(HandleStore, "_check_path", late)
    ok, answer = _ask(cat, store, "load_image", path="d/p.npy", vision="none")
    if os.path.lexists(root / "before"):
        _unlink(root / "d")
    assert not ok or store.get(answer["handle"])[1][0, 0] == 1.0


@pytest.mark.parametrize("tool, arguments", [
    ("load_image", {"kind": "table"}), ("load_image", {}), ("show", {}), ("list_samples", {}), ("windows", {"action": "save"})])
def test_a_link_to_a_network_name_is_read_but_never_followed(cat, store, places, monkeypatch, no_network, tool, arguments):
    root, outside = places
    _link(outside, root / "link")                                      # a local link that only claims to lead to a server
    if os.name == "nt":
        monkeypatch.setattr(files._Handles, "target", lambda self, handle: "\\\\stand-in\\share")
    else:
        monkeypatch.setattr(os, "readlink", lambda path, *a, **k: "//stand-in/share")
    if tool != "list_samples":
        arguments = dict(arguments, path="link/a.npy")
    try:
        ok, answer = _ask(cat, store, tool, **arguments)
    finally:
        monkeypatch.undo()
        _unlink(root / "link")
    assert ok == (tool == "list_samples"), answer
    assert not no_network


@pytest.mark.parametrize("name", ["//stand-in/share/a.npy", r"\\stand-in\share\a.npy", r"\\?\UNC\stand-in\share\a.npy"])
@pytest.mark.parametrize("tool, arguments", [
    ("load_image", {"kind": "table"}), ("load_image", {}), ("show", {}), ("windows", {"action": "save"})])
def test_a_network_name_is_refused_without_a_look(cat, store, no_network, tool, arguments, name):
    ok, text = _ask(cat, store, tool, path=name, **arguments)
    assert not ok and "no window is open" not in text, text            # refused for the name, whether a window is open or not
    assert not no_network


@pytest.mark.parametrize("name", ["//stand-in/share/a.npy", r"\\stand-in\share\a.npy", r"\\?\UNC\stand-in\share\a.npy"])
def test_no_result_is_saved_under_a_network_name(store, places, no_network, name):
    before = sorted(os.listdir(places[0]))
    with pytest.raises(server.ArgError, match="only inside the folders"):
        server._save_path(name, store)
    assert sorted(os.listdir(places[0])) == before and not no_network


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs a POSIX pipe")
def test_a_pipe_in_place_of_the_file_is_refused_without_waiting(cat, store, places):
    os.mkfifo(places[0] / "pipe.npy")
    ok, text = _ask(cat, store, "load_image", path="pipe.npy", kind="table")
    assert not ok and "not a regular file" in text, text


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


@pytest.mark.skipif(os.name != "nt", reason="reparse tags are a Windows feature")
def test_a_file_kept_by_a_cloud_drive_is_read(cat, store, places, monkeypatch):
    np.save(places[0] / "cloud.npy", np.eye(3))
    under = files._Handles.under

    def tagged(self, folder, parts, how):
        if parts[-1] == "cloud.npy" and how == files._FILE:
            raise files._Reparse
        return under(self, folder, parts, how)

    monkeypatch.setattr(files._Handles, "under", tagged)
    monkeypatch.setattr(files._Handles, "tag", lambda self, handle: 0x9000001A)
    ok, answer = _ask(cat, store, "load_image", path="cloud.npy", kind="table")
    assert ok, answer
    np.testing.assert_array_equal(store.get(answer["handle"])[1], np.eye(3))


@pytest.mark.skipif(os.name != "nt", reason="reparse tags are a Windows feature")
def test_an_unknown_kind_of_link_is_refused_with_a_sentence(cat, store, places):
    """A file with the tag of a WSL link / WSL のリンクの札を付けたファイル。"""
    import ctypes
    from ctypes import wintypes

    path = places[0] / "odd.npy"
    path.write_bytes(b"")
    data = struct.pack("<I", 2) + b"else.npy"
    raw = struct.pack("<IHH", 0xA000001D, len(data), 0) + data
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, *[wintypes.DWORD] * 2, wintypes.LPVOID, *[wintypes.DWORD] * 2, wintypes.HANDLE]
    kernel.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                       wintypes.LPVOID, wintypes.LPVOID]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateFileW(str(path), 0x40000000, 0, None, 3, 0x02200000, None)
    done = kernel.DeviceIoControl(handle, 0x900A4, raw, len(raw), None, 0, ctypes.byref(wintypes.DWORD()), None)
    kernel.CloseHandle(handle)
    if not done:
        pytest.skip("this disk takes no such tag")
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


def test_files_are_closed_after_the_call_and_can_be_replaced(cat, store, places):
    path = places[0] / "a.npy"
    for value in (1.0, 2.0):
        np.save(places[0] / "new.npy", np.full((3, 3), value))
        os.replace(places[0] / "new.npy", path)                        # how careful programs save over a file
        ok, answer = _ask(cat, store, "load_image", path="a.npy", vision="none")
        assert ok, answer
        assert store.get(answer["handle"])[1][0, 0] == value
    assert not store._holds


@pytest.mark.parametrize("name", sorted(KIND))
def test_a_read_only_file_is_read(cat, store, places, name):
    _twins(places)
    path = places[0] / "d" / name
    path.chmod(stat.S_IREAD)
    try:
        ok, answer = _ask(cat, store, "load_image", path="d/" + name, **KIND[name])
        assert ok, answer
    finally:
        path.chmod(stat.S_IREAD | stat.S_IWRITE)


@pytest.mark.parametrize("name", ["t.npy", "p.npy"])
def test_a_file_that_another_program_has_open_for_writing_is_read(cat, store, places, name):
    _twins(places)
    with open(places[0] / "d" / name, "r+b"):
        ok, answer = _ask(cat, store, "load_image", path="d/" + name, **KIND[name])
    assert ok, answer


@pytest.mark.parametrize("name", sorted(KIND))
def test_a_path_through_a_link_that_leads_into_the_root_is_read(cat, store, places, tmp_path, name):
    _twins(places)
    link = tmp_path / "short cut"
    _link(places[0], link)
    try:
        ok, answer = _ask(cat, store, "load_image", path=str(link / "d" / name), **KIND[name])
    finally:
        _unlink(link)
    assert ok, answer


@pytest.mark.skipif(os.name != "nt", reason="drive letters are a Windows feature")
@pytest.mark.parametrize("name", ["写真 1.npy", "Z:/pics/写真 1.npy", "z:\\pics\\sub\\..\\写真 1.npy", r"\\stand-in\share\data\写真 1.npy"])
@pytest.mark.parametrize("arguments", [{"kind": "table"}, {"vision": "none"}])
def test_a_root_on_a_mapped_drive_is_usable(cat, store, places, monkeypatch, name, arguments):
    """The drive is a stand-in: every call is led to a local folder / ドライブは身代わりで、全部の呼び出しを手元に向ける。"""
    np.save(places[0] / "写真 1.npy", np.eye(3))
    here, there = store.roots[0], r"\\stand-in\share\data"
    store.roots, store._spelled = [there], [("Z:\\pics", there)]
    asked = []
    for module, call in ((os, "stat"), (os, "lstat"), (os, "open"), (builtins, "open"), (os.path, "realpath")):
        def led(path, *args, _real=getattr(module, call), **kwargs):
            if isinstance(path, (str, os.PathLike)):
                path = os.fspath(path)
                if path.lower().startswith(there):
                    path = here + path[len(there):]
                elif "stand-in" in path or path[:2].lower() == "z:":
                    asked.append(path)
                    raise FileNotFoundError(path)
            return _real(path, *args, **kwargs)
        monkeypatch.setattr(module, call, led)
    where = files.opened_path
    monkeypatch.setattr(files, "opened_path", lambda stream: where(stream).replace(here, there))
    ok, answer = _ask(cat, store, "load_image", path=name, **arguments)
    assert ok, answer
    assert answer["provenance"][0]["load"] == "<root>/写真 1.npy" and not asked


# -- names that reach a window: tables, graphs, texts, small windows, options of the kinds -------------- #
@pytest.fixture
def window(monkeypatch):
    """The viewer without a window: what it would get / 窓を出さず、窓に届く物だけを控える。"""
    import fullseye_view
    sent = []

    def request(message, *args, **options):
        if message.get("do") != "ready":                             # the viewer is only told to start early; no content
            sent.append(message)
        raise fullseye_view.ViewError("no window in this test")
    monkeypatch.setattr(fullseye_view, "request", request)
    monkeypatch.setattr(fullseye_view, "why_not", lambda: "")
    monkeypatch.setattr(fullseye_view, "_owner", lambda: {})
    monkeypatch.setattr(server, "_myself", lambda: {})
    return sent


@pytest.fixture
def seen(monkeypatch):
    """Every look at a file outside of the root / 根の外のファイルを見に行った記録。"""
    looks = []
    for module, name in ((os.path, "isfile"), (os.path, "isdir"), (os.path, "getsize"), (os, "stat"), (builtins, "open")):
        def spy(path, *args, _real=getattr(module, name), **kwargs):
            if "outside" in str(path):
                looks.append(str(path))
            return _real(path, *args, **kwargs)
        monkeypatch.setattr(module, name, spy)
    return looks


def _inset(block):
    return [{"target": [2, 2, 4, 4], "title": "t", "blocks": [block]}]


def _saved(root, block, name="part.insets.json", picture=None):
    import fullseye_view_insets_files as inset_files
    mark = "another" if picture is None else inset_files.fingerprint(picture)
    (root / name).write_text(json.dumps({"format": inset_files.FORMAT, "version": inset_files.VERSION, "insets": _inset(block),
                                         "picture": {"width": 16, "height": 16, "fingerprint": mark}}), "utf-8")
    return {"file": name, "anyway": True}


#: What a person or a model can write, with the file at the place of ``name`` / 名前を書ける所の一覧。
NAMED = {
    "table": (".csv", lambda n, root: {"table": n}),
    "table with reading options": (".csv", lambda n, root: {"table": {"rows": n, "encoding": "cp1252", "delimiter": ",", "header": 1}}),
    "table deeper": (".csv", lambda n, root: {"table": {"rows": {"data": n}}}),
    "graph": (".csv", lambda n, root: {"graph": n}),
    "graph from json": (".json", lambda n, root: {"graph": n}),
    "graph y": (".csv", lambda n, root: {"graph": {"y": n, "decimal": "."}}),
    "graph values": (".csv", lambda n, root: {"graph": {"values": n}}),
    "graph counts": (".csv", lambda n, root: {"graph": {"counts": n}}),
    "text": (".md", lambda n, root: {"text": n}),
    "chart of a table": (".csv", lambda n, root: {"path": n, "kind": "plot", "options": {"value": "b", "encoding": "cp1252"}}),
    "small windows": (".insets.json", lambda n, root: {"path": "p.png", "insets": n}),
    "small windows, file": (".insets.json", lambda n, root: {"path": "p.png", "insets": {"file": n, "anyway": True}}),
    "small windows in options": (".insets.json", lambda n, root: {"path": "p.png", "options": {"insets": n}}),
    "chart in a small window": (".csv", lambda n, root: {"path": "p.png", "insets": _inset({"scene": {"plot": n, "value": "b"}})}),
    "regions in a small window": (".png", lambda n, root: {"path": "p.png", "insets": _inset({"scene": {"plot": [1, 2, 3], "regions": n}})}),
    "chart in saved small windows": (".csv", lambda n, root: {"path": "p.png", "insets": _saved(root, {"scene": {"plot": n, "value": "b"}})}),
    "regions in saved small windows": (".png", lambda n, root: {"path": "p.png", "insets": _saved(root, {"scene": {"plot": [1, 2, 3], "regions": n}})}),
}
OPTIONS = ("image", "images", "colors", "compare", "source_image", "glass", "regions")
NAMED.update({"option " + key: (".png", lambda n, root, key=key: {"path": "p.png", "options": {key: n}}) for key in OPTIONS})
NAMED.update({"option %s in a list" % key: (".png", lambda n, root, key=key: {"path": "p.png", "options": {key: [n]}}) for key in OPTIONS})


def _fill(folder):
    from PIL import Image
    labels = np.zeros((16, 16), np.uint8)
    labels[1:4, 1:4], labels[6:9, 6:9], labels[11:14, 11:14] = 1, 2, 3
    Image.fromarray(labels).save(folder / "p.png")
    (folder / "p.csv").write_text("a,b\n1,2\n3,4\n5,7\n", "utf-8")
    (folder / "p.json").write_text("[1, 2, 3]", "utf-8")
    (folder / "p.md").write_text("# words", "utf-8")
    import imgio
    _saved(folder, {"text": "words"}, "p.insets.json", imgio.load(str(folder / "p.png")))


def test_the_list_of_file_options_is_complete():
    import fullseye_view_kinds
    assert set(OPTIONS) == fullseye_view_kinds.FILE_OPTIONS


@pytest.mark.parametrize("spelling", ["%s", '"%s"', '%s"', "%s.", " %s "])
@pytest.mark.parametrize("place", ["outside", "network"])
@pytest.mark.parametrize("way", sorted(NAMED))
def test_no_way_to_a_window_looks_at_a_file_outside(cat, store, places, window, seen, no_network, way, place, spelling):
    root, outside = places
    for folder in places:
        _fill(folder)
    ending, arguments = NAMED[way]
    folder = str(outside).replace(os.sep, "/") if place == "outside" else "//stand-in/share"
    asked = arguments(spelling % (folder + "/p" + ending), root)
    seen.clear()
    ok, answer = _ask(cat, store, "show", **asked)

    def beyond(looks):
        """Without the names that lie under the root: a space or a quote before a full name makes it a name in the root."""
        return [p for p in looks if not p.startswith(str(root)) and "[' '" not in p and "['\"'" not in p]
    assert beyond(seen) == [] and beyond(no_network) == []
    if way in ("table with reading options", "table deeper") and window:       # {"rows": a word}: a table of that word, no file
        assert "name, value" in str(answer)
    elif way == "text" and spelling == "%s." and os.name != "nt":         # only Windows drops a dot at the end: here these are words
        assert window
    else:
        assert not ok and not window, answer


@pytest.mark.parametrize("way", sorted(w for w in NAMED if not w.startswith("option ")))
def test_every_way_to_a_window_reads_a_file_in_the_root(cat, store, places, window, monkeypatch, way):
    _fill(places[0])
    opened = []
    real = HandleStore.open_file
    monkeypatch.setattr(HandleStore, "open_file", lambda self, path: opened.append(path) or real(self, path))
    ending, arguments = NAMED[way]
    if way in ("graph values", "graph counts", "table deeper"):          # these take columns; the file has to be found, no more
        _ask(cat, store, "show", **arguments("p" + ending, places[0]))
    else:
        _ok, answer = _ask(cat, store, "show", **arguments("p" + ending, places[0]))
        assert window, answer
    assert "p" + ending in opened


def test_a_sentence_that_ends_with_a_file_name_stays_a_sentence(cat, store, places, window):
    _ok, answer = _ask(cat, store, "show", text="the numbers are in report.md")
    assert window, answer
