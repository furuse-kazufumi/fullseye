# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Files that MCP opens: what is refused and what stays usable / MCP が開くファイルの断りと、今までどおり使える物。"""

import builtins
import json
import os
import struct

import numpy as np
import pytest

import meshio_opt
from fullseye.mcp import Catalog, server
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
    for module, name in ((os.path, "isfile"), (os, "stat"), (os, "lstat"), (os, "open"), (os.path, "realpath"), (builtins, "open")):
        def guard(path, *args, _real=getattr(module, name), **kwargs):
            if "stand-in" in str(path):
                asked.append(str(path))
                raise FileNotFoundError("a stand-in network name was asked for")
            return _real(path, *args, **kwargs)
        monkeypatch.setattr(module, name, guard)
    return asked


# ---- glTF buffers --------------------------------------------------------- #
@pytest.mark.parametrize("uri", ["../outside/far.bin", "%2e%2e/outside/far.bin", "//stand-in/share/far.bin", "ABSOLUTE"])
@pytest.mark.parametrize("name", ["part.glb", "part.gltf"])
def test_showing_a_gltf_never_reads_a_buffer_outside_the_roots(store, places, no_network, name, uri):
    pytest.importorskip("pygltflib")
    far = places[1] / "far.bin"
    far.write_bytes(TRIANGLE.tobytes())
    document = _document(far.as_posix() if uri == "ABSOLUTE" else uri)
    (places[0] / name).write_bytes(_glb(document) if name.endswith("glb") else json.dumps(document).encode())
    with store.holding(), pytest.raises(HandleError, match="outside the open folders"):
        server._load_3d(name, store, {})
    assert not no_network


def test_a_glb_with_two_json_chunks_is_refused(store, places, no_network):
    pytest.importorskip("pygltflib")
    path = places[0] / "two.glb"
    path.write_bytes(_glb({"asset": {"version": "2.0"}}, _document("//stand-in/share/far.bin")))
    with pytest.raises(HandleError):
        server._load_3d("two.glb", store, {})
    with pytest.raises(ValueError, match="exactly one JSON chunk"):
        meshio_opt.read_gltf(str(path))
    assert not no_network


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


# ---- the file between the check and the reader ---------------------------- #
def _swap_after_check(monkeypatch, places):
    root, outside = places
    for folder, value in ((root, 1.0), (outside, 7.0)):
        (folder / "d").mkdir()
        np.save(folder / "d" / "t.npy", np.full((3, 3), value))
    check = HandleStore._check_path

    def swap():
        (root / "d").rename(root / "before")
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(outside / "d"), str(root / "d"))
        else:
            os.symlink(outside / "d", root / "d")
    return check, swap


def test_a_picture_that_moves_outside_before_the_open_is_refused(cat, store, places, monkeypatch):
    _check, swap = _swap_after_check(monkeypatch, places)
    hold = getattr(HandleStore, "_hold", None)

    def late(self, real):
        swap()
        return hold(self, real)

    monkeypatch.setattr(HandleStore, "_hold", late, raising=False)
    ok, text = _ask(cat, store, "load_image", path="d/t.npy", vision="none")
    (os.rmdir if os.name == "nt" else os.unlink)(places[0] / "d")
    assert not ok and "changed while it was being opened" in text, text


def test_a_picture_that_moves_after_the_open_never_gives_other_content(cat, store, places, monkeypatch):
    check, swap = _swap_after_check(monkeypatch, places)

    def late(self, *args, **kwargs):
        real = check(self, *args, **kwargs)
        try:
            swap()
        except PermissionError:                                        # Windows: the open file keeps its folder in place
            pass
        return real

    monkeypatch.setattr(HandleStore, "_check_path", late)
    ok, answer = _ask(cat, store, "load_image", path="d/t.npy", vision="none")
    if os.path.lexists(places[0] / "before"):
        (os.rmdir if os.name == "nt" else os.unlink)(places[0] / "d")
    assert not ok or store.get(answer["handle"])[1][0, 0] == 1.0


def test_files_are_closed_after_the_call(cat, store, places):
    np.save(places[0] / "a.npy", np.eye(3))
    assert _ask(cat, store, "load_image", path="a.npy", vision="none")[0]
    os.replace(places[0] / "a.npy", places[0] / "b.npy")
    assert not store._holds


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


# -- names that reach a window: tables, graphs, texts, options of the kinds -------------- #
@pytest.fixture
def window(monkeypatch):
    """The viewer without a window: what it would get / 窓を出さず、窓に届く物だけを控える。"""
    import fullseye_view
    sent = []

    def request(message, *args, **options):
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


#: Where a name can stand, with its file at the place of ``name`` / 名前を書ける所の一覧。
NAMED = {
    "table": (".csv", lambda n: {"table": n}),
    "table rows": (".csv", lambda n: {"table": {"rows": n}}),
    "table deeper": (".csv", lambda n: {"table": {"rows": {"data": n}}}),
    "graph": (".csv", lambda n: {"graph": n}),
    "graph from json": (".json", lambda n: {"graph": n}),
    "graph y": (".csv", lambda n: {"graph": {"y": n}}),
    "graph series": (".csv", lambda n: {"graph": {"series": n, "x": "a"}}),
    "graph values": (".csv", lambda n: {"graph": {"values": n}}),
    "graph counts": (".csv", lambda n: {"graph": {"counts": n}}),
    "text": (".md", lambda n: {"text": n}),
}
OPTIONS = ("image", "images", "colors", "compare", "source_image", "glass", "regions")
NAMED.update({"option " + key: (".png", lambda n, key=key: {"path": "p.png", "options": {key: n}}) for key in OPTIONS})
NAMED.update({"option %s in a list" % key: (".png", lambda n, key=key: {"path": "p.png", "options": {key: [n]}}) for key in OPTIONS})


def _fill(folder, name="p"):
    from PIL import Image
    folder.mkdir(exist_ok=True)
    Image.fromarray(np.eye(16, dtype=np.uint8) * 200).save(folder / "p.png")
    (folder / (name + ".csv")).write_text("a,b\n1,2\n3,4\n5,7\n", "utf-8")
    (folder / (name + ".json")).write_text("[1, 2, 3]", "utf-8")
    (folder / (name + ".md")).write_text("# words", "utf-8")


def test_the_list_of_file_options_is_complete():
    import fullseye_view_kinds
    assert set(OPTIONS) == fullseye_view_kinds.FILE_OPTIONS


@pytest.mark.parametrize("spelling", ["%s", '"%s"', '%s"', "%s.", " %s "])
@pytest.mark.parametrize("folder", ["", "with space"])
@pytest.mark.parametrize("way", sorted(NAMED))
def test_no_way_to_a_window_looks_at_a_file_outside(cat, store, places, window, seen, way, folder, spelling):
    root, outside = places
    _fill(root)
    _fill(outside / folder)
    ending, arguments = NAMED[way]
    asked = arguments(spelling % (str(outside / folder).replace(os.sep, "/") + "/p" + ending))
    seen.clear()
    ok, answer = _ask(cat, store, "show", **asked)
    # a space or a quote before a full name makes it a name under the root / 前に字があれば根の中の名前になる
    assert [p for p in seen if not p.startswith(str(root))] == []
    if way in ("table rows", "table deeper") and window:                  # {"rows": a word}: a table of that word, no file
        assert "name, value" in str(answer)
    elif way == "text" and spelling == "%s." and os.name != "nt":         # only Windows drops a dot at the end: here these are words
        assert window
    else:
        assert not ok and not window, answer


@pytest.mark.parametrize("spelling", ["%s", '"%s"', " %s "])
@pytest.mark.parametrize("name", ["p", "sub dir/two words", "ABS/sub dir/two words"])
@pytest.mark.parametrize("way", sorted(w for w in NAMED if not w.startswith("option ")))
def test_a_name_in_the_root_is_read_in_every_way(cat, store, places, window, monkeypatch, way, name, spelling):
    root = places[0]
    _fill(root)
    _fill(root / "sub dir", "two words")
    ending, arguments = NAMED[way]
    if way in ("table rows", "table deeper") and '"' in spelling:
        pytest.skip("a quoted word there is a word of the table")
    accepted = []
    real = HandleStore._check_path
    monkeypatch.setattr(HandleStore, "_check_path", lambda self, *a: accepted.append(real(self, *a)) or accepted[-1])
    _ok, answer = _ask(cat, store, "show", **arguments(spelling % (name.replace("ABS", str(root).replace(os.sep, "/")) + ending)))
    assert window, answer
    assert os.path.realpath(root / (name.replace("ABS/", "") + ending)) in accepted


@pytest.mark.parametrize("words", ["the numbers are in report.md", "see report.md", "report md", "two lines\nreport.md", "**p.csv** is a table"])
def test_words_that_look_like_a_file_name_stay_words(cat, store, places, window, words):
    _fill(places[0])
    _ok, answer = _ask(cat, store, "show", text=words)
    assert window, answer
