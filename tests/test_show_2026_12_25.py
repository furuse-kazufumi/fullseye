# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""``fullseye.show`` and the windows of an agent: the scene that counts, with the real viewer process on Qt's platform "offscreen".

* The picture *inside* the window is compared with the file. A window that opened with a dark pane was found by hand on 2026-12-25;
  no earlier test had looked into it.
* One window without a word about it, more by name and place, closed by name, all gone when their owner has ended.
* The call returns at once, also when the shell tool captures the output of the command that has started the viewer.
* The search finds it in seven languages and stays as it was for every other question.
* No window without a screen, in CI and while tests run.

Every viewer here has a temporary folder of its own, so it never meets the viewer of the person at this PC.
"""
from __future__ import annotations

import base64
import configparser
import gc
import io
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import fullseye_view as view
import fullseye_view_owner as owners
import fullseye_view_place as places
import fullseye_view_service as service
import fullseye_view_source as source
import fullseye_view_words as words

ROOT = Path(__file__).resolve().parents[1]
ON = {"QT_QPA_PLATFORM": "offscreen", "FULLSEYE_VIEW_OFFSCREEN": "1", "FULLSEYE_LANG": "en"}
OFF = ("FULLSEYE_SHOW", "FULLSEYE_VIEW_OWNER", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH")
_FLAGS = {"creationflags": 0x08000000} if os.name == "nt" else {}
_KEPT = []
#: How a process ends that did not end but crashed: signals on Linux and macOS, NTSTATUS codes on Windows.
CRASHES = {-4, -6, -7, -8, -10, -11, 0xC0000005, 0xC0000374, 0xC0000409, 0xC000001D, 0xC00000FD}


class Desk:
    """A viewer of its own: own temporary folder, own owner (a process that waits until it is told to end)."""

    def __init__(self):
        self.folder = tempfile.mkdtemp(prefix="fsv")
        self.owners, self.watchers, self.codes = [], [], []
        self.patch = pytest.MonkeyPatch()
        start = view._start
        self.patch.setattr(view, "_start", lambda name: self.watched(start(name)))
        for name in OFF:
            self.patch.delenv(name, raising=False)
        for name, value in dict(ON, TEMP=self.folder, TMP=self.folder, TMPDIR=self.folder).items():
            self.patch.setenv(name, value)
        self.patch.setenv("PYTHONPATH", os.pathsep.join([str(ROOT), os.environ.get("PYTHONPATH", "")]).rstrip(os.pathsep))
        self.patch.setattr(tempfile, "tempdir", self.folder)
        self.use(self.client())

    def client(self):
        """Something that stands for an AI client: the windows live as long as it does."""
        self.owners.append(subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE, **_FLAGS))
        return self.owners[-1]

    def watched(self, viewer):
        """The process of a viewer: ``close`` looks how it has ended. A thread waits for it and then lets go of it: as long as somebody holds
        an ended process, the system still knows its number, and tests ask for that."""
        if viewer is not None:
            self.watchers.append(threading.Thread(target=lambda wait: self.codes.append(wait()), args=(viewer.wait,), daemon=True))
            self.watchers[-1].start()
        return viewer

    def use(self, client):
        self.patch.setenv("FULLSEYE_VIEW_OWNER", str(client.pid))

    @staticmethod
    def end(client):
        client.stdin.close()
        client.wait(20)

    def look(self, window="main"):
        """What the window shows, as an array, and what it says about itself."""
        from PIL import Image
        answer = view.request({"do": "grab", "owner": view._owner(), "window": window}, start=False)
        return np.asarray(Image.open(io.BytesIO(base64.b64decode(answer["png"]))).convert("RGB")), answer

    def runs(self):
        return view.request({"do": "windows", "owner": view._owner(), "action": "list"}, start=False) is not None

    def close(self):
        if view._connect(False) is None:                         # it has ended before its owner: the numbers of the windows are noted for him
            name = view.state_file(view.endpoint())
            if os.path.exists(name):
                os.unlink(name)
                if os.path.dirname(name) != self.folder:         # Linux: the private folder of the socket
                    os.rmdir(os.path.dirname(name))
        for client in self.owners:
            if not client.stdin.closed:
                self.end(client)
        gone = wait_until(lambda: view._connect(False) is None)
        self.patch.undo()
        gc.collect()                                             # a store of handles deletes its folder when it is collected, not before
        wait_until(lambda: not os.listdir(self.folder), 5)       # the pipe closes a moment before the notes are deleted
        left = os.listdir(self.folder)
        if gone and not left:
            os.rmdir(self.folder)
        if gone:                                                 # nobody else looks: the windows are gone and the files are written, also after a crash
            for watcher in self.watchers:
                watcher.join(60)
            assert not CRASHES.intersection(self.codes), "a viewer process has crashed at its end: exit codes %s" % self.codes
        return gone, left


def wait_until(condition, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


@pytest.fixture(scope="module")
def desk():
    pytest.importorskip("PySide6.QtWidgets")
    one = Desk()
    yield one
    gone, left = one.close()
    assert gone, "the viewer process still runs after its owner has ended"
    assert left == [], left


def picture(seed=0):
    """48 x 64 RGB, every pixel another colour: a wrong place, a mirrored or a grey picture cannot pass."""
    y, x = np.mgrid[:48, :64]
    return np.dstack([x * 4, y * 5, (x * 3 + y * 7 + 60 * seed) % 256]).astype(np.uint8)


def assert_shows(shot, wanted, zoom):
    """The middle of the drawing area is *wanted*, *zoom* times enlarged (checked in the middle of every enlarged pixel)."""
    height, width = wanted.shape[:2]
    top, left = (shot.shape[0] - height * zoom) // 2, (shot.shape[1] - width * zoom) // 2
    assert top >= 0 and left >= 0, shot.shape
    seen = shot[top + zoom // 2:top + height * zoom:zoom, left + zoom // 2:left + width * zoom:zoom]
    assert np.abs(seen.astype(int) - wanted.astype(int)).max() <= 1


# --------------------------------------------------------------------------- #
# the scene
# --------------------------------------------------------------------------- #
def test_the_window_shows_the_picture_and_the_next_one_replaces_it(desk, tmp_path):
    from PIL import Image
    path = tmp_path / "絵 1.png"
    Image.fromarray(picture()).save(path)
    first = view.show(path, zoom=4, place=(0, 0, 600, 600))
    assert first["shown"] is True and first["window"] == "W1", first
    assert str(first).startswith("shown in window W1: main - 絵 1.png (64 x 48, uint8).")
    shot, _ = desk.look()
    assert_shows(shot, picture(), 4)

    second = view.show(picture(1), "noise removed")
    assert second and [w["window"] for w in second["windows"]] == ["W1"]
    shot, facts = desk.look()
    assert_shows(shot, picture(1), 4)                            # another picture of the same size: the zoom stays
    assert facts["strip"] == ["絵 1.png", "noise removed"]
    assert facts["facts"]["place"][:2] == [0, 0]
    view.show(picture(1), "noise removed")
    assert desk.look()[1]["strip"] == ["絵 1.png", "noise removed"]      # the same once more is still one

    course = view.Steps("steps")
    course.add(picture(), "input")
    course.add(picture(2), "median a=0.2")
    course.add(3.0, "blob_count")
    text = str(course.done())
    assert "W1: main - step 1: median a=0.2" in text and "W2: number - step 2: blob_count (3)" in text      # the number has a window of its own
    assert view.windows("close", "all") and view.windows()["windows"] == []


def test_two_windows_side_by_side_and_one_of_them_closed(desk):
    view.show(picture(), "scene.png", window="before", place="left")
    answer = view.show(picture(1), "median", window="after", place="right")
    one, two = answer["windows"]
    free = view.windows()["screens"][0]["free"]
    half = free[2] // 2
    assert (one["name"], one["place"]) == ("before", [free[0], free[1], half, free[3]])
    assert (two["name"], two["place"]) == ("after", [free[0] + half, free[1], half, free[3]])
    left, right = desk.look("before")[0], desk.look("after")[0]
    assert left.shape == right.shape and not np.array_equal(left, right)
    assert np.array_equal(view.windows("before"), picture())     # a window is a source again

    view.show(picture(2), "sobel", window="W%d:" % int(one["window"][1:]))       # typed as the screen says it
    assert np.array_equal(view.windows("before"), picture(2))
    done = view.windows("close", "left")
    assert done["done"] == "closed %s: before" % one["window"] and [w["name"] for w in done["windows"]] == ["after"]
    third = view.show(picture(), window="before")                # a number is never used again in a conversation
    assert int(third["window"][1:]) > int(two["window"][1:])
    with pytest.raises(ValueError, match="left, right, top, bottom"):
        view.show(picture(), window="before", place="somewhere")
    with pytest.raises(ValueError, match="after"):
        view.windows("close", "nothing like this")
    view.windows("close", "all")


def test_the_list_is_an_ini_text(desk):
    title = 'x = 5 % ; [é] "窓" #'
    view.show(picture(), title, window="結果", place="top-left")
    ini = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    ini.optionxform = str
    ini.read_string(str(view.windows()))
    client = ini.sections()[0]
    number = next(k for k in ini[client] if "." not in k)
    assert ini[client][number] == "結果 - " + title
    assert len(ini[client][number + ".place"].split(",")) == 4 and "screen1" in ini["screens"]
    view.windows("close", "all")


def test_two_clients_do_not_see_each_other(desk):
    mine, other = desk.owners[0], desk.client()
    name = view.show(picture(), window="before")["client"]
    desk.use(other)
    try:
        theirs = view.show(picture(1), window="before")
        assert theirs["window"] == "W1" and theirs["client"] == name + "2"
        view.windows("close", "all")
        assert view.show(picture(1), window="before")["window"] == "W2"
    finally:
        desk.use(mine)
    assert [w["name"] for w in view.windows()["windows"]] == ["before"]
    desk.end(other)
    assert wait_until(lambda: len(view.windows(everyone=True)["clients"]) == 1)
    left = view.windows()
    assert left["client"] == name and [w["name"] for w in left["windows"]] == ["before"]
    view.windows("close", "all")


def test_a_command_with_captured_output_returns_and_its_window_goes_with_the_client(tmp_path):
    """The first call starts the viewer. If the viewer kept a handle of the command, ``run`` would wait for ever (time limit)."""
    pytest.importorskip("PySide6.QtWidgets")
    one = Desk()
    try:
        from PIL import Image
        Image.fromarray(picture()).save(tmp_path / "out.png")
        done = subprocess.run([sys.executable, "-m", "fullseye_view", "show", "out.png"], cwd=tmp_path, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120, **_FLAGS)
        assert done.returncode == 0 and b"shown in window W1: main - out.png" in done.stdout, done.stdout
        (tmp_path / "out.png").unlink()                          # the viewer does not hold the file
        assert np.array_equal(view.windows("main"), picture())   # the command has ended, the window is there
    finally:
        gone, left = one.close()
    assert gone and left == []


def test_a_slow_first_window_is_opening_and_never_not_shown():
    """An artificial delay before the first painting: the answer says that the picture comes, and it comes."""
    pytest.importorskip("PySide6.QtWidgets")
    code = """if 1:
        import sys
        import fullseye_view_service as service, fullseye_view_widget as widget
        service.FIRST_SECONDS, real = 0.2, widget.pane_class
        def slow(QtWidgets, QtGui, QtCore):
            Pane = real(QtWidgets, QtGui, QtCore)
            class Slow(Pane):
                def __init__(self, *args):
                    super().__init__(*args)
                    self.setUpdatesEnabled(False)
                    QtCore.QTimer.singleShot(2500, lambda: self.setUpdatesEnabled(True))
            return Slow
        widget.pane_class = slow
        sys.exit(service.main())"""
    one = Desk()
    process = None
    try:
        process = subprocess.Popen([sys.executable, "-c", code, view.endpoint()], env=view._environment(), **_FLAGS)
        assert wait_until(one.runs, 60)
        answer = view.show(picture(), "scene.png", zoom=4)
        assert answer and answer["shown"] == "opening", answer
        assert "is opening, the picture comes in a moment" in str(answer) and "not shown" not in str(answer)
        assert wait_until(lambda: view.show(picture(), "scene.png")["shown"] is True)
        assert_shows(one.look()[0], picture(), 4)
    finally:
        gone, left = one.close()
        if process is not None and not gone:
            process.kill()
    assert gone and left == []
    assert process.wait(60) == 0


def test_the_viewer_process_ends_cleanly_after_a_copy():
    """The picture on the clipboard was made in Python; Qt deleted it after the end of Python (signal 11, on Windows 0xC0000005)."""
    pytest.importorskip("PySide6.QtWidgets")
    one = Desk()
    process = None
    try:
        process = subprocess.Popen([sys.executable, "-P", "-m", "fullseye_view_service", view.endpoint()], env=view._environment(),
                                   stderr=subprocess.DEVNULL, **_FLAGS)
        assert wait_until(one.runs, 60)
        assert view.show(picture(), "scene.png", zoom=4)
        view.windows("copy", "main", what="picture")
    finally:
        gone, left = one.close()
        if process is not None and not gone:
            process.kill()
    assert gone and left == []
    assert process.wait(60) == 0


def test_a_window_that_is_not_drawn_repairs_itself_and_a_refused_picture_stays_out(monkeypatch):
    """Seen on a busy PC: Qt's message "exposed" never came, the window stayed dark, and only a new viewer helped."""
    pytest.importorskip("PySide6.QtWidgets")
    code = """if 1:
        import math, sys, types
        import fullseye_view, fullseye_view_service as service, fullseye_view_widget as widget
        from PySide6 import QtCore, QtWidgets
        service.MEND_SECONDS, service.HIDDEN_SECONDS, fullseye_view.MESSAGE_BYTES = 0.1, 1.5, 1 << 20
        class Eat(QtCore.QObject):
            def eventFilter(self, thing, event):
                return event.type() == QtCore.QEvent.Type.Expose
        class Dark(QtWidgets.QMainWindow):
            eat, count = None, 0
            def showEvent(self, event):
                super().showEvent(event)
                if self.eat is None:
                    Dark.count += 1
                    self.eat = Eat(self)
                    self.windowHandle().installEventFilter(self.eat)
            def hideEvent(self, event):
                super().hideEvent(event)
                self.windowHandle().removeEventFilter(self.eat)
        def floor(number):
            if Dark.count > 1:
                raise MemoryError("Unable to allocate 91.6 MiB")
            return math.floor(number)
        QtWidgets.QMainWindow = Dark
        widget.math = types.SimpleNamespace(**{**vars(math), "floor": floor})
        sys.exit(service.main())"""
    one = Desk()
    process = None
    try:
        process = subprocess.Popen([sys.executable, "-c", code, view.endpoint()], env=view._environment(), stderr=subprocess.DEVNULL, **_FLAGS)
        assert wait_until(one.runs, 60)
        answer = view.show(picture(), "scene.png", zoom=4)
        assert answer and answer["shown"] is True, answer
        assert_shows(one.look()[0], picture(), 4)
        large = np.zeros((1100, 1000), np.uint8)                 # too large: refused, and really not shown
        with pytest.raises(ValueError, match="too large"):
            view.show(large)
        monkeypatch.setattr(view, "MESSAGE_BYTES", 1 << 20)
        with pytest.raises(ValueError, match="a window takes"):
            view.show(large)
        assert_shows(one.look()[0], picture(), 4)
        failed = view.show(picture(), window="second")           # an error while drawing is told, not only its absence
        assert not failed and "MemoryError: Unable to allocate" in failed["reason"], failed
    finally:
        gone, left = one.close()
        if process is not None and not gone:
            process.kill()
    assert gone and left == []
    assert process.wait(60) == 0                                 # the error while drawing did not damage the process


def test_only_a_viewer_that_does_nothing_is_ended(monkeypatch):
    """A slow viewer holds the windows of other conversations, too: 45 seconds without an answer are not enough to end it."""
    ended, seconds = [], iter([1.0, 3.0] + [3.0] * 4)
    state = {"pid": 4711}
    monkeypatch.setattr(view, "_connect", lambda *a, **k: SimpleNamespace(name="viewer", server=lambda: 4711,
                                                                         send=lambda *a: None, close=lambda: None, receive=late))
    monkeypatch.setattr(view, "read_state", lambda _: state)
    monkeypatch.setattr(view, "_end_hung", lambda name, saved, header: ended.append((name, saved)))
    assert owners.processor_seconds(os.getpid()) is None or owners.processor_seconds(os.getpid()) > 0
    monkeypatch.setattr(owners, "processor_seconds", lambda pid: next(seconds))

    def late(seconds):
        raise TimeoutError
    with pytest.raises(view.ViewError, match="busy"):
        view.request({"do": "show"})
    assert ended == []
    with pytest.raises(view.ViewError, match="does not answer"):
        view.request({"do": "windows"})
    assert ended == []
    with pytest.raises(view.ViewError, match="does not answer"):
        view.request({"do": "show"})
    assert ended == [("viewer", state)]


def test_what_the_person_has_closed_is_said_with_the_whole_processing(monkeypatch):
    answers = iter([view.Answer(shown=True, closed_by_person=["W1: before"]), view.Answer(shown=True)])
    monkeypatch.setattr(view, "show", lambda value, **options: next(answers))
    monkeypatch.setattr(view.Steps, "PAUSE", 0)
    steps = view.Steps("steps")
    steps.add(picture(), "input")
    steps.add(picture(), "median")
    assert steps.done()["closed_by_person"] == ["W1: before"]


def test_copy_takes_the_marked_value_and_save_the_numbers(monkeypatch, tmp_path):
    """A value is copied from where the person has pointed, never from anywhere else; "copied" is said when it is there."""
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtCore, QtGui

    import fullseye_view_widget as widget
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    _KEPT.append(app)                                            # Qt ends badly when the application goes before its widgets
    if app.platformName() != "offscreen":
        pytest.skip("the clipboard of the person is not for tests")
    deep = np.arange(48 * 64, dtype=np.uint16).reshape(48, 64) * 20
    pane = widget.pane_class(QtWidgets, QtGui, QtCore)(None)
    pane.set_content(source.pack(deep), 1)
    with pytest.raises(ValueError, match="which value"):
        pane.copy("value")
    pane.canvas.mark = (7, 5)
    assert pane.copy("value").endswith("x=7 y=5 value=%d" % deep[5, 7])
    assert app.clipboard().text() == "x=7 y=5 value=%d" % deep[5, 7]
    pane.canvas.mark = (8, 4, 3, 2)
    assert "mean=%.6g min=%d max=%d" % (deep[4:6, 8:11].mean(), deep[4, 8], deep[5, 10]) in pane.copy("value")
    pane.copy()
    assert app.clipboard().image().size().toTuple() == (64, 48)
    held = SimpleNamespace(setMimeData=lambda data: None, ownsClipboard=lambda: False)            # by another program
    qt = SimpleNamespace(QGuiApplication=SimpleNamespace(clipboard=lambda: held, platformName=lambda: "windows"))
    with pytest.raises(OSError, match="nothing was copied"):
        widget.to_clipboard(qt, lambda: None, (0, 0))
    for name in ("out.tif", "out.png", "out.npy"):
        pane.save(str(tmp_path / name))
        assert np.array_equal(source.pack(str(tmp_path / name))["arrays"][0], deep), name
    pane.release()
    app.clipboard().clear()
    pane.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


# --------------------------------------------------------------------------- #
# through MCP
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def mcp():
    from fullseye.mcp import server
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    catalog = Catalog.load()
    server._CLIENT_INFO.clear()                                  # a test of another file has said the name of its client
    root = tempfile.mkdtemp(prefix="fsr")
    store = HandleStore(roots=[root])

    def call(tool, **args):
        result = server.call_tool(tool, args, catalog, store)
        return result, result["content"][0]["text"]
    yield SimpleNamespace(server=server, call=call, root=Path(root))
    for path in Path(root).iterdir():
        path.unlink()
    os.rmdir(root)


def test_both_profiles_offer_to_show(mcp):
    for profile in ("full", "minimal"):
        tools = {t["name"]: t for t in mcp.server.handle_tools_list({"profile": profile})["tools"]}
        assert {"fullseye_show", "fullseye_windows"} <= set(tools), profile
        for name in {"fullseye_load_image", "fullseye_pipeline", "fullseye_apply"} & set(tools):
            assert "show" in tools[name]["inputSchema"]["properties"], (profile, name)
    assert "fullseye show out.png" in mcp.server.INSTRUCTIONS and "show=true" in mcp.server.INSTRUCTIONS


def test_mcp_shows_and_show_image_hands_its_picture_on(desk, mcp):
    try:
        _the_scene_through_mcp(mcp)
    finally:
        view.bye(mcp.server._myself())                           # as at the end of the server
    assert len(view.windows()["windows"]) == 1                   # the program above it goes on: the windows wait for the next server
    view.windows("close", window="all")


def _the_scene_through_mcp(mcp):
    from PIL import Image
    Image.fromarray(picture()[..., 0]).save(mcp.root / "scene.png")
    loaded, text = mcp.call("fullseye_load_image", path="scene.png")
    handle = loaded["structuredContent"]["handle"]
    assert "show=true" in text and "fullseye_show" in text       # nothing is shown unasked, and the model is told
    assert view.windows()["windows"] == []

    plain, _ = mcp.call("fullseye_pipeline", handle=handle, stages=[{"op": "median"}])
    shown, text = mcp.call("fullseye_pipeline", handle=handle, stages=[{"op": "median"}], show=True)
    assert "shown in window W" in text and ": main - median" in text
    assert shown["structuredContent"]["handle"] == plain["structuredContent"]["handle"]
    step, _ = mcp.call("fullseye_pipeline", handle=handle, stages=[{"op": "median"}, {"op": "show_image"}])
    assert step["structuredContent"]["handle"] == plain["structuredContent"]["handle"]
    op, text = mcp.call("fullseye_apply", op="show_image", handle=handle)
    assert not op.get("isError") and "shown in window" in text and handle in str(op["structuredContent"])

    before, text = mcp.call("fullseye_show", path="scene.png", window="before", place="left")
    assert not before.get("isError") and "before - scene.png" in text
    for tool in ("fullseye_load_image", "fullseye_show"):        # the same files, no more: this one lies outside the folders
        with pytest.raises(ValueError, match="FULLSEYE_MCP_ROOT"):
            mcp.call(tool, path=str(ROOT / "studio_assets" / "fullseye.png"))
    closed, text = mcp.call("fullseye_windows", action="close", window="all")
    assert "closed" in text and closed["structuredContent"]["windows"] == []
    mcp.call("fullseye_show", handle=handle)                     # one is left for the end of the server


# --------------------------------------------------------------------------- #
# found by the search
# --------------------------------------------------------------------------- #
SHOW = ("PNGを表示する", "画像を表示", "結果を見せて", "画像を見る", "show a PNG", "display the image", "view the result", "显示图像",
        "顯示結果", "이미지 표시", "Bild anzeigen", "छवि दिखाएँ")
OTHERS = ("edge detection", "ノイズ除去", "window function", "display panel inspection", "show the edges", "移動平均", "threshold",
          "remove noise", "count bright blobs", "円の直径を測る", "read a barcode", "stereo depth", "保存則", "Rauschen entfernen",
          "resize an image", "画像の明るさを揃える")


def test_the_search_puts_show_first(mcp):
    import fullseye
    for query in SHOW:
        rows = fullseye.search_ops(query)["ops"]
        assert rows[0]["name"] == "show_image" and "fullseye.show(" in rows[0]["next_call"], (query, rows[0])
    for tool in ("fullseye_find_ops", "fullseye_search_ops"):
        for query in ("PNGを表示する", "display the image"):
            found, _ = mcp.call(tool, query=query)
            rows = found["structuredContent"].get("ops") or found["structuredContent"]["results"]
            assert rows[0]["name"] == "show_image" and "fullseye_show(" in rows[0]["next_call"], (tool, query, rows[0])
    for query, name in (("load png file", "read_image"), ("画像を読む", "read_image"), ("画像を保存する", "write_image"),
                        ("save the image", "write_image"), ("窓を閉じる", "windows"), ("窓を並べる", "windows"), ("close the window", "windows")):
        assert fullseye.search_ops(query)["ops"][0]["name"] == name, query
    assert words.doors("2 枚を並べて表示")[0] == "show_image" and "windows" in words.doors("2 枚を並べて表示")


def test_other_questions_are_answered_as_before(mcp):
    import fullseye
    for query in OTHERS:
        assert words.doors(query) == [], query
        assert not {r["name"] for r in fullseye.search_ops(query)["ops"]} & words.NAMES, query


def test_names_from_elsewhere_lead_to_show(capsys):
    import api
    import imgevolve
    for name in ("imshow", "display", "view", "plot", "show"):
        assert "show_image" in api.near_op_names(name), name
    assert imgevolve.cmd_has(SimpleNamespace(op="imshow")) == 1
    assert "fullseye show out.png" in capsys.readouterr().out


# --------------------------------------------------------------------------- #
# no surprise
# --------------------------------------------------------------------------- #
def test_show_image_refuses_an_empty_picture_with_and_without_a_screen():
    with pytest.raises(ValueError, match="empty"):
        view.show_image(np.zeros((0, 5)))


def test_no_window_without_a_screen(monkeypatch, tmp_path, capsys):
    import fullseye
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))      # no viewer belongs to this folder
    monkeypatch.setattr(view, "_start", lambda name: pytest.fail("a viewer was started"))
    monkeypatch.delenv("FULLSEYE_VIEW_OFFSCREEN", raising=False)
    monkeypatch.delenv("FULLSEYE_SHOW", raising=False)
    img = picture()
    assert fullseye.show_image(img) is img                       # handed on, unchanged
    assert "not shown: a test is running" in capsys.readouterr().err
    answer = fullseye.show(img)
    assert not answer and answer["shown"] is False and "write_image" in str(answer)
    assert fullseye.windows()["windows"] == []

    real = os.environ.get("PYTEST_CURRENT_TEST")
    for name, value, reason in (("CI", "1", "automatic run"), ("QT_QPA_PLATFORM", "offscreen", "no screen"),
                                ("FULLSEYE_SHOW", "off", "switched off")):
        with monkeypatch.context() as inner:
            inner.delenv("PYTEST_CURRENT_TEST", raising=False)
            for other in ("CI", "QT_QPA_PLATFORM"):
                inner.delenv(other, raising=False)
            inner.setenv(name, value)
            assert reason in view.why_not(), name
            assert not view.show(img)
    assert os.environ.get("PYTEST_CURRENT_TEST") == real


def test_the_viewer_ignores_the_variables_of_other_qt_programs(monkeypatch):
    monkeypatch.setenv("QT_PLUGIN_PATH", "C:/foreign/qt")
    monkeypatch.setenv("QT_QPA_PLATFORM_PLUGIN_PATH", "C:/foreign/platforms")
    env = view._environment()
    assert "QT_PLUGIN_PATH" not in env and "QT_QPA_PLATFORM_PLUGIN_PATH" not in env
    code = "import sys, fullseye_view, fullseye_view_service, fullseye_view_widget, fullseye_view_source; print('cv2' in sys.modules)"
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120, **_FLAGS)
    assert done.stdout.strip() == "False", done.stderr


# --------------------------------------------------------------------------- #
# the small rules
# --------------------------------------------------------------------------- #
def test_what_the_screen_says_can_be_typed_and_no_name_looks_like_a_number():
    for text in ("W1", "w1:", "Ｗ１：", "窓1:", "W1=", "#1", "1", "window 1", "W1: before", "W1=before - scene.png"):
        assert view.window_number(text) == 1, text
    for text in ("before", "step 1: median", "before 2", "warp 3", "win"):
        assert view.window_number(text) is None, text
    assert view.good_name("before:") == "before"
    for text in ("W1: x", "W3", "2", "step 2", "ステップ 2", "all", ""):
        with pytest.raises(ValueError):
            view.good_name(text)


def test_places_stay_on_the_screen():
    screens = [{"number": 1, "main": True, "x": 0, "y": 0, "width": 3840, "height": 2160, "free": [0, 0, 3840, 2064], "scaling": 2.0},
               {"number": 2, "main": False, "x": -1920, "y": 300, "width": 1920, "height": 1080, "free": [-1920, 300, 1920, 1040],
                "scaling": 1.0}]
    asked = [(word, number) for word in places.WORDS for number in (1, 2)]
    asked += [((-500, -500, 9000, 9000), None), ((0.5, 0.25, 0.5, 0.5), 2), ((3800, 2100, 800, 600), None), ("10,20,300,200", 2)]
    for place, number in asked:
        x, y, width, height = places.resolve(places.parse(place), screens, number)
        fits = [s for s in screens if number in (None, s["number"]) and s["free"][0] <= x and s["free"][1] <= y
                and x + width <= s["free"][0] + s["free"][2] and y + height <= s["free"][1] + s["free"][3]]
        assert fits and width > 0 and height > 0, (place, number, (x, y, width, height))
    assert places.resolve(places.parse("right"), screens, 2) == (-960, 300, 960, 1040)


def test_a_new_picture_leaves_the_terminal_readable():
    """Another screen, else the side of the terminal on which this picture is seen largest, else (maximized) the right part of the
    screen without its last lines, where the person types. Only what is asked for by "full", "center" or pixels goes over them."""
    wide = {"number": 1, "main": True, "x": 0, "y": 0, "width": 3840, "height": 2160, "free": [0, 0, 3840, 2064], "scaling": 2.0}
    left = {"number": 2, "main": False, "x": -1920, "y": 300, "width": 1920, "height": 1080, "free": [-1920, 300, 1920, 1040], "scaling": 1.0}

    def around(terminal, content=(640, 480), screens=(wide,)):
        found = places.with_terminal(screens, terminal, content)
        return found, next(s for s in found if "terminal" in s)
    found, one = around((-13, -13, 3866, 2090))
    assert one["alone"] == [2074, 0, 1766, 1651]
    for asked, rect in (("left", (0, 0, 1920, 1651)), ("top-right", (1920, 0, 1920, 826)), ((0.5, 0, 0.5, 1), (1920, 0, 1920, 1651)),
                        ("full", (0, 0, 3840, 2064)), ((10, 1500, 900, 500), (10, 1500, 900, 500))):
        assert places.resolve(places.parse(asked), found) == rect, asked
    assert places.tiles(2, one) == [(0, 0, 1920, 1651), (1920, 0, 1920, 1651)]
    assert places.shares(2, one["alone"], one["side"], 2.0) == [(2074, 0, 1766, 825), (2074, 825, 1766, 826)]

    corner = (0, 1200, 2400, 864)
    for terminal, content, side, area in (((0, 0, 1920, 2064), (640, 480), "right", [1920, 0, 1920, 2064]),
                                          ((0, 0, 3840, 1000), (640, 480), "below", [0, 1000, 3840, 1064]),
                                          (corner, (2000, 300), "above", [0, 0, 3840, 1200]), (corner, (300, 2000), "right", [2400, 0, 1440, 2064])):
        one = around(terminal, content)[1]
        assert (one["side"], one["alone"]) == (side, area), terminal
    assert places.shares(2, [0, 1000, 3840, 1064], "below", 2.0) == [(0, 1000, 1920, 1064), (1920, 1000, 1920, 1064)]
    found, _ = around((-13, -13, 3866, 2090), screens=(wide, left))
    assert places.resolve(places.parse("left"), found) == (-1920, 300, 960, 1040)      # the other screen, whole height


def test_windows_share_the_room_beside_the_terminal_and_an_update_moves_nothing(desk, monkeypatch):
    owner = dict(view._owner(), inside=[{"rect": [0, 0, 800, 800]}])                   # a terminal as large as the screen
    monkeypatch.setattr(view, "_owner", lambda: owner)

    def rects(answer):
        return {w["name"]: w["place"] for w in answer["windows"]}
    try:
        assert rects(view.show(picture())) == {"main": [432, 0, 368, 640]}
        both = view.show(picture(1), window="after")
        assert rects(both) == {"main": [432, 0, 368, 320], "after": [432, 320, 368, 320]} and all(w["changed"] for w in both["windows"])
        again = view.show(picture(2))
        assert rects(again) == rects(both) and not any(w.get("changed") for w in again["windows"])
        assert rects(view.windows("place", "after", "left"))["after"] == [0, 0, 400, 640]
        view.windows("place", "after", (440, 10, 350, 300))      # by pixels: it stays when the next one comes
        assert rects(view.show(picture(3), window="third"))["after"] == [440, 10, 350, 300]
    finally:
        view.windows("close", "all")


def test_who_the_windows_belong_to(monkeypatch):
    monkeypatch.delenv("FULLSEYE_VIEW_OWNER", raising=False)

    def chain(*rows):
        return [{"pid": 100 + i, "start": i, "name": name, "command": command} for i, (name, command) in enumerate(rows)]
    python, wrapper = ("python", "python a.py"), ("cmd", 'cmd.exe /d /s /c "python a.py"')
    qwen = ("node", r"node C:\npm\node_modules\@qwen-code\qwen-code\cli.js")
    terminal = [("pwsh", "pwsh"), ("windowsterminal", "WindowsTerminal.exe"), ("explorer", "explorer.exe")]
    found = owners.owner(chain(python, wrapper, qwen, *terminal))
    assert found["client"] == "Qwen" and [e["pid"] for e in found["watch"]] == [102]
    found = owners.owner(chain(python, *terminal))               # typed by a person: until the shell or the terminal is closed
    assert found["client"] == "PowerShell" and found["watch"][0]["pid"] == 101
    assert owners.owner(chain(python))["watch"] == []            # nobody known: the time limit
    monkeypatch.delenv("WINDOWID", raising=False)
    assert owners.inside(chain(python, wrapper, qwen, *terminal)) == [
        {"pid": 100, "window": False}, {"pid": 101, "window": False}, *({"pid": 102 + i, "window": True} for i in range(3))]


def test_nobody_known_closes_after_an_hour_and_a_wrapper_is_no_owner(monkeypatch):
    now, living = [1000.0], {1, 2}
    monkeypatch.setattr(service, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(owners, "alive", lambda entry: entry["pid"] in living)

    def call(*watch, server=None):
        keepers = service.Keepers()
        keepers.add({"owner": {"watch": [dict(e) for e in watch]}, "server": server})
        return keepers
    alone = call()
    now[0] += service.IDLE_SECONDS - 1
    assert alone.left()
    now[0] += 2
    assert not alone.left()

    wrapper, terminal = {"pid": 1, "start": 1, "kind": "unknown"}, {"pid": 2, "start": 2, "kind": "terminal"}
    keepers = call(wrapper, terminal)
    living.discard(1)                                            # a script that ends right after the call: the terminal counts
    now[0] += 5
    assert keepers.left()
    living.discard(2)
    assert not keepers.left()
    living.update((1, 2))
    keepers = call(wrapper, terminal)
    now[0] += service.WRAPPER_SECONDS + 1
    living.discard(1)                                            # it has worked for a while: it was the client itself
    assert not keepers.left()
    living.add(3)
    mcp_server = {"pid": 3, "start": 3}
    keepers = call(terminal, server=mcp_server)
    now[0] += 10 * service.IDLE_SECONDS
    assert keepers.left()                                        # a long talk through MCP
    living.discard(3)
    assert not keepers.left()


def test_every_kind_of_picture_arrives_as_it_is(tmp_path):
    from PIL import Image
    grey = picture()[..., 0]
    deep = grey.astype(np.uint16) * 257
    rotated, turn = Image.fromarray(picture()), Image.Exif()
    turn[274] = 6                                                # "turn by 90 degrees": as a telephone writes it
    files = {"grey 灰.png": (Image.fromarray(grey), grey), "rgb.bmp": (Image.fromarray(picture()), picture()),
             "deep.png": (Image.fromarray(deep), deep), "bool.png": (Image.fromarray(grey > 100), grey > 100),
             "colour.tif": (Image.fromarray(picture()), picture())}
    for name, (image, wanted) in files.items():
        image.save(tmp_path / name)
        got = source.pack(str(tmp_path / name))["arrays"][0]
        assert got.shape == wanted.shape and np.array_equal(got, wanted.astype(got.dtype)), name
    rotated.save(tmp_path / "turned.png", exif=turn)
    assert np.array_equal(source.pack(str(tmp_path / "turned.png"))["arrays"][0], np.rot90(picture(), -1))
    assert "note" not in {k for k, v in source.pack(grey / 255.0)["meta"].items() if v}          # 0..1 is shown as 0..1
    stretched = source.pack(grey * 10.0)["meta"]
    assert stretched["note"] and stretched["high"] == 2520.0     # the window says that it stretches
    with pytest.raises((TypeError, ValueError)):
        view.pack(7)
    (tmp_path / "text.png").write_text("hello")
    with pytest.raises(ValueError, match="text.png"):
        view.pack(str(tmp_path / "text.png"))
