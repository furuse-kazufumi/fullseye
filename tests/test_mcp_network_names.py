# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A network or device name outside the open folders never reaches the system / 開けたフォルダの外のネットワーク名は OS に渡さない。

``stand-in`` is no host: the recorders stop every call that would carry it. 実在しない名前で、記録係が全部の呼び出しを止める。"""

import builtins
import genericpath
import io
import json
import ntpath
import os
import re

import numpy as np
import pytest

from fullseye.mcp import Catalog, files, handles, opworker, server
from fullseye.mcp.handles import HandleError, HandleStore

WINDOWS = os.name == "nt"
#: Spellings of a file on another machine or of a device / 別の機械のファイルや装置の書き方。%s = file name
SPELLINGS = ["//stand-in/share/%s", r"\\stand-in\share\%s", r"/\stand-in/share\%s", r"\/stand-in\share/%s", "//stand-in/share/a/../%s",
             r"\\?\UNC\stand-in\share\%s", "//?/UNC/stand-in/share/%s", r"\\.\UNC\stand-in\share\%s", r"\??\UNC\stand-in\share\%s",
             r"\\?\GLOBALROOT\Device\Mup\stand-in\share\%s", r"\\.\pipe\stand-in\%s", "file://stand-in/share/%s", "file:////stand-in/share/%s",
             r"file:\\stand-in\share\%s"]
REFUSED = re.compile("根の外|読めないパス|ファイルが無い|outside the open roots|UNC paths are refused|The file (path|link|was not)|saving is possible only|no file name for saving|読めない画像")
TOOLS = {
    "picture": ("load_image", "p.png", lambda n: {"path": n}),
    "colour picture": ("load_image", "p.png", lambda n: {"path": n, "color": True}),
    "mesh": ("load_image", "p.obj", lambda n: {"path": n}),
    "stack": ("load_stack", "p.png", lambda n: {"paths": ["p.png", n], "sort": "images"}),
    "template": ("load_template", "p.png", lambda n: {"path": n}),
    "photo": ("measure_size", "p.png", lambda n: {"path": n, "items": [{"name": "w", "across": [1, 1, 8, 8]}]}),
    "show picture": ("show", "p.png", lambda n: {"path": n}),
    "show csv": ("show", "p.csv", lambda n: {"path": n}),
    "show mesh": ("show", "p.obj", lambda n: {"path": n}),
    "table": ("show", "p.csv", lambda n: {"table": n}),
    "table, quoted": ("show", "p.csv", lambda n: {"table": '"%s"' % n}),
    "graph": ("show", "p.csv", lambda n: {"graph": n}),
    "graph, nested": ("show", "p.csv", lambda n: {"graph": {"values": n}}),
    "graph, nested and quoted": ("show", "p.csv", lambda n: {"graph": {"y": '"%s"' % n}}),
    "text": ("show", "p.md", lambda n: {"text": n}),
    "text, with a space": ("show", "my words.md", lambda n: {"text": n}),
    "numeric table": ("load_image", "p.npy", lambda n: {"path": n, "kind": "table"}),
    "small windows": ("show", "p.insets.json", lambda n: {"path": "p.png", "insets": n}),
    "chart in a small window": ("show", "p.csv", lambda n: {"path": "p.png", "insets": [
        {"target": [1, 1, 4, 4], "title": "t", "blocks": [{"scene": {"plot": n, "value": "b"}}]}]}),
    "option": ("show", "p.png", lambda n: {"path": "p.png", "options": {"compare": n}}),
    "option in a list": ("show", "p.png", lambda n: {"path": "p.png", "options": {"image": [n]}}),
    "save": ("windows", "new.png", lambda n: {"action": "save", "path": n}),
    "tiled, read": ("run_tiled", "p.npy", lambda n: {"path": n, "out": "new.npy", "stages": [{"op": "gaussian"}]}),
    "tiled, write": ("run_tiled", "new.npy", lambda n: {"path": "p.npy", "out": n, "stages": [{"op": "gaussian"}]}),
}


@pytest.fixture(scope="module")
def cat():
    yield Catalog.load()
    opworker.close_worker()


@pytest.fixture
def root(tmp_path):
    from PIL import Image
    folder = tmp_path / "open"
    for place in (folder, folder / "sub dir", tmp_path / "outside"):
        place.mkdir()
        Image.fromarray(np.eye(16, dtype=np.uint8) * 200).save(place / "p.png")
        Image.fromarray(np.eye(16, dtype=np.uint8) * 200).save(place / "写真 1.png")
        np.save(place / "p.npy", np.eye(16))
        (place / "p.csv").write_text("a,b\n1,2\n3,4\n", "utf-8")
        (place / "p.md").write_text("# words", "utf-8")
    return folder


@pytest.fixture
def store(root, tmp_path):
    return HandleStore(roots=[str(root)], thumb_dir=str(tmp_path / "thumbs"))


def _far(name):
    """Whether the system would read *name* as one on another machine / OS から見て別の機械の名前か。"""
    if isinstance(name, bytes):
        name = os.fsdecode(name)
    if not isinstance(name, (str, os.PathLike)):
        return False
    name = os.fspath(name)
    name = name.replace("\\", "/") if WINDOWS else name
    return "stand-in" in name and name.startswith(("//", "/??/"))


@pytest.fixture
def asked(monkeypatch):
    """Every call that would hand a far name to the system; it is stopped there / OS に渡る直前で止めて控える。"""
    calls = []

    def watch(module, name):
        def stop(*args, _real=getattr(module, name), **kwargs):
            if any(_far(a) for a in args[:2]):
                calls.append((name, args[:2]))
                raise FileNotFoundError("a stand-in name was handed to the system")
            return _real(*args, **kwargs)
        monkeypatch.setattr(module, name, stop)
    for name in ("stat", "lstat", "open", "scandir", "listdir", "readlink", "access", "mkdir", "remove", "replace", "rename"):
        watch(os, name)
    for name in ("realpath", "isfile", "isdir", "exists", "lexists", "islink", "getsize", "samefile"):
        watch(os.path, name)
    watch(genericpath, "isfile")
    watch(builtins, "open")
    watch(io, "open")
    watch(handles, "_path_forms")                                   # GetLongPathNameW
    if WINDOWS:
        for name in ("_getfinalpathname", "_getvolumepathname", "_nt_readlink", "_findfirstfile"):
            if hasattr(ntpath, name):
                watch(ntpath, name)
        folder = files._Handles.folder

        def strict(self, path):
            if _far(path) or files.is_network(path):
                calls.append(("CreateFileW", path))
                raise files.Refused("missing")
            return folder(self, path)
        monkeypatch.setattr(files._Handles, "folder", strict)
    return calls


@pytest.fixture
def window(monkeypatch):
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


def _ask(cat, store, tool, arguments):
    reply = server.dispatch({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                             "params": {"name": "fullseye_" + tool, "arguments": arguments}}, cat, store)
    if "error" in reply:
        assert reply["error"]["code"] == -32602, reply
        return False, reply["error"]["message"]
    result = reply["result"]
    return not result["isError"], result["content"][0]["text"] if result["isError"] else result["structuredContent"]


def test_the_recorders_see_a_far_name(asked):
    for call in (os.stat, os.path.realpath, os.path.isfile, builtins.open):
        with pytest.raises(OSError):
            call("//stand-in/share/p.png")
    assert len(asked) == 4


@pytest.mark.parametrize("spelling", SPELLINGS)
@pytest.mark.parametrize("way", sorted(TOOLS))
def test_a_far_name_is_refused_without_a_call(cat, store, window, asked, way, spelling):
    tool, name, arguments = TOOLS[way]
    ok, answer = _ask(cat, store, tool, arguments(spelling % name))
    assert asked == []
    if not WINDOWS and not spelling.startswith("//"):
        # Elsewhere a backslash and "file:" are letters of a name in the open folder: nothing to read there, and a new file may get it
        # よそでは \\ も file: も名前の字で、開けたフォルダの中の名前になる
        assert not ok or way == "tiled, write" and answer["out"].startswith("<root>/"), answer
        return
    assert not ok and not window, answer
    assert REFUSED.search(answer), answer


@pytest.mark.parametrize("way", sorted(TOOLS))
def test_a_link_to_a_far_name_is_read_but_not_followed(cat, store, root, window, asked, monkeypatch, way):
    tool, name, arguments = TOOLS[way]
    link, outside = root / "link", root.parent / "outside"          # a local link that only claims to lead to a server
    if WINDOWS:
        import _winapi
        _winapi.CreateJunction(str(outside), str(link))
        monkeypatch.setattr(files._Handles, "target", lambda self, handle: "\\\\stand-in\\share")
    else:
        os.symlink(outside, link)
        read = os.readlink
        monkeypatch.setattr(os, "readlink", lambda path, *a, **k: "//stand-in/share" if str(path) == str(link) else read(path, *a, **k))
    try:
        ok, answer = _ask(cat, store, tool, arguments("link/" + name))
        names = store.root_files()
    finally:
        monkeypatch.undo()
        (os.rmdir if WINDOWS else os.unlink)(link)
    assert asked == []
    assert not ok and not window, answer
    assert REFUSED.search(answer), answer
    assert "p.png" in names and not any("link" in n for n in names)


@pytest.mark.skipif(not WINDOWS, reason="elsewhere a link leads to a local path")
def test_a_link_outside_that_leads_to_a_far_name_is_not_followed(cat, store, root, asked, monkeypatch):
    import _winapi
    link = root.parent / "elsewhere"
    _winapi.CreateJunction(str(root.parent / "outside"), str(link))
    monkeypatch.setattr(files._Handles, "target", lambda self, handle: "\\\\stand-in\\share")
    followed, real = [], os.path.realpath
    monkeypatch.setattr(os.path, "realpath", lambda p, *a, **k: followed.append(str(p)) or real(p, *a, **k))
    try:
        for tool, arguments in (("load_image", {}), ("show", {}), ("windows", {"action": "save"})):
            ok, answer = _ask(cat, store, tool, dict(arguments, path=str(link / "p.png")))
            assert not ok and REFUSED.search(answer), answer
        assert store.display_path(str(link / "p.png")) == "<outside>/p.png"
    finally:
        monkeypatch.undo()
        os.rmdir(link)
    assert not [p for p in followed if "elsewhere" in p] and asked == []


@pytest.mark.parametrize("spelling", SPELLINGS)
def test_the_helpers_ask_nothing(store, asked, spelling):
    name = spelling % "p.png"
    assert store._inside_roots(name) is False or not WINDOWS         # elsewhere a backslash is a letter of a name in the root
    assert "stand-in" not in store.display_path(name)
    with pytest.raises(HandleError):
        store._check_path(name)
    assert asked == []


@pytest.mark.skipif(not WINDOWS, reason="elsewhere // is an ordinary path")
@pytest.mark.parametrize("spelling", [s for s in SPELLINGS if not s.startswith("file")])
def test_the_worker_of_the_operators_asks_nothing(tmp_path, asked, spelling):
    box = opworker._Sandbox(str(tmp_path))
    asked.clear()
    assert box._inside(spelling % "p.png", box.read_roots) is False
    assert opworker._inside(spelling % "p.png", box.read_roots) is False
    assert asked == []


def test_a_buffer_of_a_gltf_on_another_machine_is_not_asked_for(store, root, asked):
    document = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": 4, "uri": "//stand-in/share/far.bin"}]}
    (root / "part.gltf").write_text(json.dumps(document), "utf-8")
    with store.holding(), pytest.raises(HandleError):
        store.check_gltf_buffers(store._check_path("part.gltf", (".gltf",)))
    assert asked == []


GOOD = ["p.png", "./p.png", "sub dir/p.png", "sub dir/../p.png", "写真 1.png", "sub dir/写真 1.png", "ABS/p.png", "ABS/sub dir/写真 1.png"]
if WINDOWS:
    GOOD += ["sub dir\\写真 1.png", "\\\\?\\BACK\\sub dir\\写真 1.png", "LOW/sub dir/p.png"]
else:
    GOOD += ["/ABS/p.png"]                                           # //tmp/... is the ordinary path /tmp/...


@pytest.mark.parametrize("name", GOOD)
def test_names_in_the_open_folder_are_read(cat, store, root, asked, name):
    whole = str(root)
    name = name.replace("ABS", whole.replace(os.sep, "/")).replace("BACK", whole).replace("LOW", whole.lower())
    ok, answer = _ask(cat, store, "load_image", {"path": name})
    assert ok, answer
    assert answer["provenance"][0]["load"].startswith("<root>/") and asked == []


@pytest.mark.parametrize("name", ["new.png", "sub dir/新しい 1.png", "ABS/sub dir/new.png"])
def test_names_to_save_stay_usable(store, root, asked, name):
    path = name.replace("ABS", str(root))
    assert server._save_path(path, store) == os.path.realpath(root / name.replace("ABS/", ""))


@pytest.mark.skipif(not WINDOWS, reason="shares and drive letters are a Windows feature")
@pytest.mark.parametrize("name", ["写真 1.png", "sub dir/p.png", "Z:/pics/写真 1.png", "z:\\pics\\sub dir\\..\\写真 1.png",
                                  r"\\stand-in\share\data\写真 1.png", "//stand-in/share/data/sub dir/p.png"])
def test_an_open_folder_on_a_share_is_usable(cat, store, root, monkeypatch, name):
    """The share is a stand-in: every call is led to a local folder / 共有は身代わりで、全部の呼び出しを手元に向ける。"""
    here, there = store.roots[0], r"\\stand-in\share\data"
    store.roots, store._spelled = [there], [("Z:\\pics", there)]
    astray = []
    for module, call in ((os, "stat"), (os, "lstat"), (os, "open"), (os, "scandir"), (builtins, "open"), (os.path, "realpath"),
                         (os.path, "isfile"), (os.path, "isdir")):
        def led(path, *args, _real=getattr(module, call), **kwargs):
            if isinstance(path, (str, os.PathLike)):
                path = os.fspath(path)
                if path.lower().startswith(there):
                    path = here + path[len(there):]
                elif "stand-in" in path or path[:2].lower() == "z:":
                    astray.append(path)
                    raise FileNotFoundError(path)
            return _real(path, *args, **kwargs)
        monkeypatch.setattr(module, call, led)
    where = files.opened_path
    monkeypatch.setattr(files, "opened_path", lambda stream: where(stream).replace(here, there))
    monkeypatch.setattr(handles, "_path_forms", lambda path: {str(path)})
    ok, answer = _ask(cat, store, "load_image", {"path": name, "vision": "none"})
    assert ok, answer
    assert answer["provenance"][0]["load"].startswith("<root>/") and not astray
    for other in (r"\\stand-in\share\other\p.png", r"\\stand-in\share\data2\p.png", r"\\stand-in\share\data\..\p.png"):
        ok, answer = _ask(cat, store, "load_image", {"path": other, "vision": "none"})
        assert not ok and not astray, answer
