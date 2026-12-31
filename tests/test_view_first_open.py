# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""ビューアー初回表示の回帰試験。 / Viewer first-open regression tests."""
import os
import subprocess
import threading
import time
from contextlib import nullcontext

import numpy as np
import pytest

import fullseye_view as view
import fullseye_view_owner as owners
from test_view_force_close import _wait_for, isolated  # noqa: F401 - isolated is a fixture


POINTS = np.array([[-1.0, 2.0, 0.0], [2.0, 0.0, -3.0]])
IMAGE = np.arange(20, dtype=np.uint8).reshape(4, 5)


@pytest.fixture
def viewer(isolated, monkeypatch):  # noqa: F811
    """個別の一時フォルダで子を起動する。 / Start only children on the isolated endpoint."""
    pytest.importorskip("PySide6")
    started = []
    start = view._start
    owner = dict(view._owner(), watch=[])
    monkeypatch.setattr(view, "_owner", lambda: owner)
    monkeypatch.setattr(view, "_held", lambda: False)
    monkeypatch.setattr(view, "_start", lambda name: started.append(start(name)) or started[-1])
    monkeypatch.setenv("FULLSEYE_LANG", "en")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([view._ROOT, str(isolated)]))

    def hook(code):
        (isolated / "sitecustomize.py").write_text(code, encoding="utf-8")
        return isolated

    try:
        yield hook, started
    finally:
        (isolated / "release").touch()
        try:
            if any(p.poll() is None for p in started):
                view.windows("close", "all")
                view.bye(owners.myself())
        finally:
            for process in started:
                try:
                    process.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


@pytest.mark.parametrize("error", ["ImportError", "MemoryError"])
def test_a_failed_pane_import_is_retried(viewer, error):
    hook, started = viewer
    hook(f"""
from importlib.machinery import SourceFileLoader
run = SourceFileLoader.exec_module
tried = False
def load(self, module):
    global tried
    if module.__name__ == "fullseye_view3d" and not tried:
        tried = True
        raise {error}("injected preparation failure")
    return run(self, module)
SourceFileLoader.exec_module = load
""")
    with pytest.raises(ValueError, match="injected preparation failure"):
        view.show(POINTS, kind="points")
    answer = view.show(POINTS, kind="points")
    assert answer["shown"] is True and answer["window"] == "W1"
    assert len(started) == 1


def test_state_writer_recovers_from_memory_error(viewer, monkeypatch):
    hook, started = viewer
    folder = hook("""
import os
from pathlib import Path
saved = os.replace
failed = False
def replace(src, dst, *args, **kwargs):
    global failed
    if str(dst).endswith(".state") and not failed:
        failed = True
        (Path(os.environ["TEMP"]) / "failed").touch()
        raise MemoryError("injected state write failure")
    return saved(src, dst, *args, **kwargs)
os.replace = replace
""")
    owner = view._owner()
    monkeypatch.setattr(view, "ANSWER_SECONDS", 5)
    assert view.request({"do": "ready", "owner": owner, "server": owners.myself()}, seconds=5)["ok"]
    _wait_for((folder / "failed").exists)
    result = view.show(IMAGE)
    assert result["shown"] is True and "MemoryError" in result["state_warning"]
    assert view.show(IMAGE + 1)["shown"] is True
    _wait_for(lambda: any(talk["open"] and talk["open"][0][:2] == [1, "main"]
                          for talk in view.read_state(view.endpoint()).get("talks", ())))
    assert len(started) == 1


def test_show_replies_while_state_write_is_blocked(viewer, monkeypatch):
    hook, _ = viewer
    folder = hook("""
import os, time
from pathlib import Path
saved = os.replace
base = Path(os.environ["TEMP"])
def replace(src, dst):
    if str(dst).endswith(".state") and (base / "delay").exists():
        (base / "writing").touch()
        until = time.monotonic() + 12
        while not (base / "release").exists() and time.monotonic() < until:
            time.sleep(0.01)
    return saved(src, dst)
os.replace = replace
""")
    assert view.show(IMAGE)["shown"] is True
    (folder / "delay").touch()
    _wait_for((folder / "writing").exists, seconds=5)
    monkeypatch.setattr(view, "ANSWER_SECONDS", 5)
    assert view.show(IMAGE + 1)["shown"] is True
    assert view.show(IMAGE, window="second")["shown"] is True
    (folder / "release").touch()
    _wait_for(lambda: any(any(row[1] == "second" for row in talk["open"])
                          for talk in view.read_state(view.endpoint()).get("talks", ())))


def test_ready_imports_every_pane_without_opening_windows(viewer):
    hook, _ = viewer
    folder = hook("""
import os, time
from pathlib import Path
from importlib.machinery import SourceFileLoader
run = SourceFileLoader.exec_module
base = Path(os.environ["TEMP"])
def load(self, module):
    if module.__name__ == "fullseye_view3d":
        (base / "loading").touch()
        until = time.monotonic() + 10
        while not (base / "release").exists() and time.monotonic() < until:
            time.sleep(0.01)
    run(self, module)
    (base / ("imported-" + module.__name__)).touch()
SourceFileLoader.exec_module = load
""")
    assert view.request({"do": "ready", "owner": view._owner(), "server": owners.myself()})["ok"]
    _wait_for((folder / "loading").exists, seconds=5)
    assert view.request({"do": "windows", "action": "list", "owner": view._owner()}, seconds=1)["windows"] == []
    (folder / "release").touch()
    names = {kind.pane for kind in view.KINDS.values()}
    _wait_for(lambda: all((folder / ("imported-" + name)).exists() for name in names))
    assert view.show(POINTS, kind="points")["shown"] is True


@pytest.mark.skipif(os.name != "nt", reason="the older viewer identity and pipe recovery are exercised on Windows")
@pytest.mark.parametrize("mode", ["first-draw", "established", "shared", "stale", "legacy-record"])
def test_show_recovery_checks_the_grace_period_and_window_ownership(viewer, monkeypatch, mode):
    hook, started = viewer
    legacy = mode == "legacy-record"
    folder = hook("""
import json, os, sys, time
from pathlib import Path
from PySide6 import QtCore, QtWidgets
base = Path(os.environ["TEMP"])
flag, active = base / "stall", base / "active"
def wait():
    if flag.exists():
        flag.unlink()
        active.touch()
        until = time.monotonic() + 25
        while not (base / "release").exists() and time.monotonic() < until:
            time.sleep(0.02)
legacy = os.environ.get("FULLSEYE_TEST_LEGACY")
if legacy or os.environ.get("FULLSEYE_TEST_IDLE_GUI"):
    app = QtWidgets.QApplication
    class StalledApp(app):
        def __init__(self, *args):
            super().__init__(*args)
            self.timer = QtCore.QTimer(self, interval=15)
            self.timer.timeout.connect(wait)
            self.timer.start()
    QtWidgets.QApplication = StalledApp
else:
    shown = QtWidgets.QWidget.show
    def show(window):
        if type(window).__name__ == "Window":
            wait()
        return shown(window)
    QtWidgets.QWidget.show = show

if legacy:
    replace = os.replace
    def old_record(src, dst):
        if str(dst).endswith(".state"):
            path = Path(src)
            data = json.loads(path.read_text(encoding="utf-8"))
            for name in ("instance", "image", "heartbeat", "window_epoch"):
                data.pop(name, None)
            path.write_text(json.dumps(data), encoding="utf-8")
        return replace(src, dst)
    os.replace = old_record

if os.environ.get("FULLSEYE_TEST_STALE"):
    replace = os.replace
    def held_record(src, dst):
        if str(dst).endswith(".state") and (base / "delay").exists():
            (base / "writing").touch()
            until = time.monotonic() + 25
            while not (base / "release").exists() and time.monotonic() < until:
                time.sleep(0.02)
        return replace(src, dst)
    os.replace = held_record
""")
    monkeypatch.setattr(view, "UNRESPONSIVE_SECONDS", 1.5)
    # "first-draw" must not wait for the whole answer time: a longer one keeps that visible while two viewers start on a busy PC
    monkeypatch.setattr(view, "ANSWER_SECONDS", 20 if mode == "first-draw" else 5)
    monkeypatch.setenv("FULLSEYE_TEST_STALE", "1" if mode == "stale" else "")
    monkeypatch.setenv("FULLSEYE_TEST_IDLE_GUI", "1" if mode == "established" else "")
    if legacy:
        command = [view._python(), "-P", "-m", "fullseye_view_service", view.endpoint()]
        launched = subprocess.Popen(command, env=dict(view._environment(), FULLSEYE_TEST_LEGACY="1"), creationflags=0x08000000)
        started.append(launched)
        _wait_for(lambda: _listening(view.endpoint()))
    if mode != "first-draw":
        assert view.show(IMAGE, window="old")["shown"] is True
        _wait_for(lambda: any(t["open"] for t in view.read_state(view.endpoint()).get("talks", ())))
    if mode == "established":
        _wait_for(lambda: (state := view.read_state(view.endpoint())).get("window_epoch") == view._window_clock(state)[1])
    owner = view._owner()
    other = dict(owner, key="other", client="Other")
    if mode in ("shared", "stale"):
        if mode == "stale":
            (folder / "delay").touch()
        monkeypatch.setattr(view, "_owner", lambda: other)
        assert view.show(IMAGE, window="foreign")["shown"] is True
        if mode == "shared":
            _wait_for(lambda: any(t["key"] == other["key"] and t["open"]
                                  for t in view.read_state(view.endpoint()).get("talks", ())))
        else:
            _wait_for((folder / "writing").exists)
            assert not any(t["key"] == other["key"] for t in view.read_state(view.endpoint())["talks"])
        monkeypatch.setattr(view, "_owner", lambda: owner)
    try:
        original = started[0] if started else None
        original_pid = view.read_state(view.endpoint()).get("pid")
        (folder / "stall").touch()
        if legacy or mode == "established":
            _wait_for((folder / "active").exists)
        sent = time.monotonic()
        result = view.show(IMAGE, window="replacement")
        if mode in ("shared", "stale", "legacy-record"):
            expected = "does not answer" if legacy else "fullseye windows force-close %d" % original_pid
            assert result["shown"] is False and expected in result["reason"]
            assert time.monotonic() - sent >= view.ANSWER_SECONDS
            assert len(started) == 1 and original.poll() is None
            if mode == "stale":
                with pytest.raises(view.ViewError, match="no verified unresponsive viewer"):
                    view.windows("force-close", pid=original_pid)
        else:
            elapsed = time.monotonic() - sent
            assert result["shown"] is True and len(started) == 2, result
            assert (elapsed < view.ANSWER_SECONDS if mode == "first-draw" else elapsed >= view.ANSWER_SECONDS)
            assert (folder / "active").exists() and started[0].wait(timeout=5) != 0
            assert [w["name"] for w in view.windows()["windows"]] == ["replacement"]
    finally:
        (folder / "release").touch()
    if mode in ("shared", "stale"):
        monkeypatch.setattr(view, "_owner", lambda: other)
        remaining = _wait_for(lambda: view.windows()["windows"])
        assert [w["name"] for w in remaining] == ["foreign"]
        view.windows("close", "all")
        monkeypatch.setattr(view, "_owner", lambda: owner)


def _listening(endpoint):
    try:
        connection = view._open(endpoint, 0)
    except OSError:
        return False
    connection.close()
    return True


@pytest.mark.parametrize("menu", [False, True], ids=["command", "menu"])
def test_close_all_cancels_preparation_and_lists_the_frame(viewer, menu):
    hook, _ = viewer
    folder = hook("""
import os, time
from pathlib import Path
from importlib.machinery import SourceFileLoader
from PySide6 import QtCore, QtWidgets
base = Path(os.environ["TEMP"])
run = SourceFileLoader.exec_module
def load(self, module):
    if module.__name__ == "fullseye_view3d":
        until = time.monotonic() + 10
        while not (base / "release").exists() and time.monotonic() < until:
            time.sleep(0.01)
    run(self, module)
SourceFileLoader.exec_module = load
App = QtWidgets.QApplication
class Probe(App):
    def __init__(self, *args):
        super().__init__(*args)
        self.timer = QtCore.QTimer(self, interval=20)
        self.timer.timeout.connect(self.close_from_menu)
        self.timer.start()
    def close_from_menu(self):
        if not (base / "close-from-menu").exists():
            return
        (base / "close-from-menu").unlink()
        for window in self.topLevelWidgets():
            if type(window).__name__ == "Window" and window.name == "old":
                menu = QtWidgets.QMenu(window)
                window.window_menu(menu)
                for action in menu.actions():
                    if action.text() == "Close all windows":
                        action.trigger()
                        return
QtWidgets.QApplication = Probe
""")
    assert view.show(IMAGE, window="old")["shown"] is True
    result = []
    caller = threading.Thread(target=lambda: result.append(view.show(POINTS, kind="points", window="solid")))
    caller.start()
    def preparing():
        answer = view.windows()
        return answer if any(w.get("preparing") for w in answer["windows"]) else None

    listing = _wait_for(preparing, seconds=5)
    assert "W2.state=preparing" in str(listing)
    for name in ("solid", "W2"):
        with pytest.raises(ValueError, match="is being prepared"):
            view.windows("place", name, "right")
    if menu:
        (folder / "close-from-menu").touch()
    else:
        assert view.windows("close", "all")["windows"] == []
    caller.join(5)
    assert len(result) == 1 and result[0]["shown"] is False and "cancelled" in result[0]["reason"]
    (folder / "release").touch()
    assert view.windows()["windows"] == []


@pytest.mark.parametrize("samples, status", [
    ([5.0, 5.5], "busy"), ([5.0, 5.0], "no answer (stopped or waiting)"), ([None], "no answer (stopped or waiting)"),
])
def test_stall_list_describes_measured_processor_activity(monkeypatch, samples, status):
    state = {"pid": 321, "talks": [{"key": "one", "name": "One", "open": [[1, "image", "image", []]]}]}
    samples = iter(samples)
    monkeypatch.setattr(view, "_viewer_endpoints", lambda *_: ("viewer",))
    monkeypatch.setattr(view, "read_state", lambda _: state)
    since = time.monotonic() - 20
    monkeypatch.setattr(view, "_missed_since", lambda _: since)
    monkeypatch.setattr(view.time, "sleep", lambda _: None)
    monkeypatch.setattr(owners, "_viewer_target", lambda *_: nullcontext(object()))
    monkeypatch.setattr(owners, "processor_seconds", lambda _: next(samples))
    listing, = view._unresponsive("one")
    assert listing["status"] == status
    assert status in view._unresponsive_lines({"unresponsive": [listing]})[0]


def test_first_3d_picture_does_not_load_studio_or_the_operator_registry(viewer):
    hook, _ = viewer
    folder = hook("""
import os, sys
from pathlib import Path
from PySide6 import QtCore, QtWidgets
class NoStudio:
    def find_spec(self, fullname, *args):
        if fullname in {"studio", "api", "ops"}:
            raise ImportError("first picture does not need " + fullname)
sys.meta_path.insert(0, NoStudio())

App = QtWidgets.QApplication
class Probe(App):
    def __init__(self, *args):
        super().__init__(*args)
        self.timer = QtCore.QTimer(self, interval=25)
        self.timer.timeout.connect(self.check_button)
        self.timer.start()
    def check_button(self):
        for w in self.topLevelWidgets():
            if type(w).__name__ == "Window" and w.serial_shown:
                button, = w.keeper.findChildren(QtWidgets.QToolButton)
                works = not button.icon().isNull() and bool(button.text() and button.toolTip() and button.accessibleName())
                (Path(os.environ["TEMP"]) / "toolbar").write_text(str(works))
                self.timer.stop()
QtWidgets.QApplication = Probe
""")
    result = view.show(POINTS, kind="points", window="signed points")
    assert result["shown"] is True
    assert np.array_equal(view.window_data("signed points")[0], POINTS)
    button = folder / "toolbar"
    assert _wait_for(lambda: button.read_text() if button.exists() else "") == "True"
