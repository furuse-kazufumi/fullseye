# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""No reader of the windows opens a file by its name unchecked inside of the MCP server / 窓の読み手は、サーバーの中では検査なしで名前から読まない。"""

import inspect
import json
import os
import re
import threading

import pytest

import fullseye_view
import fullseye_view3d
import fullseye_view_formula_model
import fullseye_view_kinds as kinds
import fullseye_view_text as content
from fullseye.mcp import server
from fullseye.mcp.handles import drive_hint
from test_mcp_network_names import WINDOWS, _ask, asked, cat, root, store, window  # noqa: F401 - fixtures

#: What a JSON file can hold that names another file / ファイルの中に書ける、別のファイルの名前。
INSIDE = {"word": lambda n: n, "y": lambda n: {"y": n}, "rows": lambda n: {"rows": n}, "values": lambda n: {"values": n},
          "quoted": lambda n: {"y": '"%s"' % n}, "list": lambda n: [n], "series": lambda n: {"series": n, "x": "a"}}
WAYS = {"path, graph": {"path": "a.json", "kind": "graph"}, "path, table": {"path": "a.json", "kind": "table"}, "path, text": {"path": "a.json", "kind": "text"},
        "path, number": {"path": "a.json", "kind": "number"}, "path": {"path": "a.json"}, "graph": {"graph": "a.json"}, "table": {"table": "a.json"}}


@pytest.fixture
def looks(monkeypatch):
    """Every look at a file in the folder ``outside`` / 根の外のファイルを見に行った記録。"""
    import builtins
    seen = []
    for module, name in ((os.path, "isfile"), (os.path, "isdir"), (os.path, "getsize"), (os, "stat"), (builtins, "open")):
        def spy(path, *args, _real=getattr(module, name), **kwargs):
            if "outside" in str(path):
                seen.append(str(path))
            return _real(path, *args, **kwargs)
        monkeypatch.setattr(module, name, spy)
    return seen


@pytest.mark.parametrize("form", sorted(INSIDE))
@pytest.mark.parametrize("way", sorted(WAYS))
def test_a_name_inside_of_a_json_file_is_checked(cat, store, root, window, asked, looks, way, form):  # noqa: F811
    said = []
    for name in ("//stand-in/share/p.csv", (root.parent / "outside" / "p.csv").as_posix(), (root.parent / "outside" / "none.csv").as_posix()):
        (root / "a.json").write_text(json.dumps(INSIDE[form](name)), "utf-8")
        looks.clear()
        ok, answer = _ask(cat, store, "show", WAYS[way])
        assert asked == [] and looks == []
        assert not ok or window, answer
        said.append(str(answer))
    assert str(root.parent) not in said[1] or window
    if not window:                                                       # the words do not tell whether the file is there
        assert said[1].replace("p.csv", "none.csv") == said[2]


@pytest.mark.parametrize("way", ["path, graph", "path, table"])
def test_a_name_inside_of_a_json_file_in_the_folder_is_read(cat, store, root, window, way):  # noqa: F811
    (root / "a.json").write_text(json.dumps({"rows": "p.csv"} if "table" in way else {"y": "p.csv"}), "utf-8")
    _ok, answer = _ask(cat, store, "show", WAYS[way])
    assert window, answer


NAMES = {"text": lambda n: content.pack(n + ".md", "text"), "table": lambda n: content.pack(n + ".csv", "table"),
         "graph": lambda n: content.pack({"y": n + ".csv"}, "graph"), "json": lambda n: content.pack(n + ".json", "graph"),
         "picture": lambda n: fullseye_view.pack(n + ".png"), "formula": lambda n: fullseye_view_formula_model._file(n + ".tex"),
         "mesh": lambda n: fullseye_view3d.pack(n + ".ply", kind="mesh"), "lens": lambda n: kinds.pack(n + ".zmx", "lens"),
         "timing": lambda n: kinds.pack(n + ".timing.json", "timing"), "video": lambda n: kinds.pack(n + ".gif", "video"), "pictures": lambda n: kinds.pack([n + ".png", n + ".png"], "video"),
         "small windows": lambda n: __import__("fullseye_view_insets_files").read_file(n + ".insets.json"),
         "plot": lambda n: __import__("fullseye_plot").plot(n + ".csv", value="b")}


@pytest.mark.parametrize("way", sorted(NAMES))
def test_without_a_check_the_server_reads_nothing_by_name(root, looks, way):  # noqa: F811
    """Fail closed: in another thread, where the check of the call does not reach, too / 検査の届かない別スレッドでも断る。"""
    name, said = str(root.parent / "outside" / "p"), []

    def call():
        try:
            said.append(NAMES[way](name))
        except Exception as exc:  # noqa: BLE001 - the sentence is looked at below
            said.append(str(exc))
    with kinds._serving():
        for run in (call, lambda: [t.start() or t.join() for t in [threading.Thread(target=call)]]):
            looks.clear()
            run()
            assert looks == [] and "no file is read by its name here" in str(said[-1]), said[-1]
    assert not kinds._guarded()


def test_a_person_reads_names_as_before(root):  # noqa: F811
    assert content.pack(str(root / "p.csv"), "table") and fullseye_view.pack(str(root / "p.png"))


def test_the_server_runs_behind_the_guard():
    source = inspect.getsource(server)
    assert "@fullseye_view_kinds._serving()\ndef run_stdio_server(" in source.replace("\r\n", "\n")
    assert len(re.findall(r"\b_call_tool\(", source)) == 2               # its definition and the one call inside of the check


#: Calls that carry no name of a file and run beside the tools: start, end and state of the viewer
BESIDE = {"why_not", "prepare", "bye", "version", "source_window", "window_word", "action_word"}


def test_every_call_into_the_windows_runs_with_the_check(cat, store, root, window, monkeypatch):  # noqa: F811
    """Each function of the window modules that the server names is watched while all the ways to a window are used."""
    source = inspect.getsource(server)
    called = {(m, f) for m, f in re.findall(r"\b(fullseye_view\w*)\.([a-zA-Z]\w*)\(", source)}
    called |= {("fullseye_view_text", f) for f in re.findall(r"\bcontent\.([a-z]\w*)\(", source) if hasattr(content, f)}
    seen, unchecked = set(), []
    for module, name in sorted(called):
        owner = __import__(module)
        real = getattr(owner, name)
        if not inspect.isfunction(real) or name in BESIDE:
            continue

        def watched(*args, _real=real, _name=(module, name), **kwargs):
            seen.add(_name)
            if kinds._CHECK.get() is None:
                unchecked.append(_name)
            return _real(*args, **kwargs)
        monkeypatch.setattr(owner, name, watched)
    (root / "a.json").write_text("[1, 2, 3]", "utf-8")
    (root / "p.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", "utf-8")
    for tool, arguments in (("show", {"path": "p.png"}), ("show", {"path": "p.png", "kind": "picture"}), ("show", {"path": "p.csv"}), ("show", {"path": "a.json", "kind": "graph"}),
                            ("show", {"path": "p.obj"}), ("show", {"text": "words"}), ("show", {"table": "p.csv"}),
                            ("show", {"text": "a^2", "kind": "formula"}), ("load_image", {"path": "p.obj"}),
                            ("windows", {"action": "list"}), ("windows", {"action": "save", "path": "new.png"})):
        _ask(cat, store, tool, arguments)
    assert unchecked == []
    assert {("fullseye_view", "show"), ("fullseye_view", "pack"), ("fullseye_view", "windows"), ("fullseye_view_text", "from_call"),
            ("fullseye_view_formula_model", "read_tex")} <= seen


def test_a_new_call_site_cannot_forget_the_check(cat, store, root, looks, monkeypatch):  # noqa: F811
    """A tool that gives a name straight to a window / 名前をそのまま窓に渡す道具を足しても、検査を通る。"""
    far = str(root.parent / "outside" / "p.csv")

    def careless(a, *rest, **more):
        return server.tool_result(str(content.pack(far, "table")), {})
    monkeypatch.setattr(server, "_show", careless)
    ok, answer = _ask(cat, store, "show", {"text": "x"})
    assert not ok and looks == [], answer


@pytest.mark.parametrize("words", ["see https://a.b/c.md", "https://a.b/c.md has the notes.md", "the log is at http://a.b/x/y.txt"])
def test_words_with_a_web_address_are_words(cat, store, window, asked, words):  # noqa: F811
    _ok, answer = _ask(cat, store, "show", {"text": words})
    assert window and asked == [], answer


@pytest.mark.parametrize("words", ["see //stand-in/share/c.md", "//stand-in/share/a b.md", r"see https://a.b\..\c.md"])
def test_words_with_another_name_stay_refused(cat, store, window, asked, words):  # noqa: F811
    ok, answer = _ask(cat, store, "show", {"text": words})
    assert asked == []
    assert not ok and not window or not WINDOWS, answer


@pytest.mark.skipif(not WINDOWS, reason="drive letters are a Windows feature")
@pytest.mark.parametrize("tool, arguments", [("load_image", {}), ("show", {}), ("windows", {"action": "save"})])
def test_a_name_that_hangs_on_a_drive_says_what_to_write(cat, store, tool, arguments):  # noqa: F811
    drive = "Q" if tool == "windows" else "C"                           # saving takes the drive of the open folder as that folder, as before
    ok, answer = _ask(cat, store, tool, dict(arguments, path=drive + ":p.png"))
    assert not ok and "write p.png for a file in the open folder" in answer, answer
    assert drive_hint("p.png") == drive_hint("C:/p.png") == drive_hint("file:p.png") == ""
