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
        if any(p.poll() is None for p in started):
            view.windows("close", "all")
            view.bye(owners.myself())
        for process in started:
            process.wait(timeout=30)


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
    hook("""
import os
saved = os.replace
failed = False
def replace(src, dst, *args, **kwargs):
    global failed
    if str(dst).endswith(".state") and not failed:
        failed = True
        raise MemoryError("injected state write failure")
    return saved(src, dst, *args, **kwargs)
os.replace = replace
""")
    owner = view._owner()
    monkeypatch.setattr(view, "ANSWER_SECONDS", 5)
    assert view.request({"do": "ready", "owner": owner, "server": owners.myself()}, seconds=5)["ok"]
    result = view.show(IMAGE)
    assert result["shown"] is True and "MemoryError" in result["state_warning"]
    assert view.show(IMAGE + 1)["shown"] is True
    assert view.read_state(view.endpoint())["talks"][0]["open"][0][:2] == [1, "main"]
    assert len(started) == 1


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
@pytest.mark.parametrize("legacy", ["", "old-client", "new-client"], ids=["first-draw", "legacy-record", "legacy-record-with-instance-argument"])
def test_show_recovers_the_stalled_viewer_within_one_timeout(viewer, monkeypatch, legacy):
    hook, started = viewer
    folder = hook("""
import json, os, sys, time
from pathlib import Path
from PySide6 import QtWidgets
base = Path(os.environ["TEMP"])
flag, active = base / "stall", base / "active"
def wait():
    if flag.exists():
        flag.unlink()
        active.touch()
        until = time.monotonic() + 25
        while not (base / "release").exists() and time.monotonic() < until:
            time.sleep(0.02)
if os.environ.get("FULLSEYE_TEST_LEGACY"):
    from PySide6 import QtCore
    app = QtWidgets.QApplication
    class LegacyApp(app):
        def __init__(self, *args):
            super().__init__(*args)
            self.timer = QtCore.QTimer(self, interval=15)
            self.timer.timeout.connect(wait)
            self.timer.start()
    QtWidgets.QApplication = LegacyApp
    replace = os.replace
    def old_record(src, dst):
        if str(dst).endswith(".state"):
            path = Path(src)
            data = json.loads(path.read_text(encoding="utf-8"))
            for name in ("instance", "image", "heartbeat"):
                data.pop(name, None)
            path.write_text(json.dumps(data), encoding="utf-8")
        return replace(src, dst)
    os.replace = old_record
else:
    shown = QtWidgets.QWidget.show
    def show(window):
        if type(window).__name__ == "Window":
            wait()
        return shown(window)
    QtWidgets.QWidget.show = show
""")
    monkeypatch.setattr(view, "UNRESPONSIVE_SECONDS", 1.5)
    monkeypatch.setattr(view, "ANSWER_SECONDS", 8)
    if legacy:
        command = [view._python(), "-P", "-m", "fullseye_view_service", view.endpoint()]
        if legacy == "new-client":
            command += ["--instance", "a" * 32]
        launched = subprocess.Popen(command, env=dict(view._environment(), FULLSEYE_TEST_LEGACY="1"), creationflags=0x08000000)
        started.append(launched)
        _wait_for(lambda: _listening(view.endpoint()))
        assert view.show(IMAGE, window="old")["shown"] is True
        assert "instance" not in view.read_state(view.endpoint())
    (folder / "stall").touch()
    if legacy:
        _wait_for((folder / "active").exists)
    sent = time.monotonic()
    result = view.show(IMAGE, window="replacement")
    assert result["shown"] is True and len(started) == 2
    assert time.monotonic() - sent < view.ANSWER_SECONDS
    assert (folder / "active").exists() and started[0].wait(timeout=5) != 0
    assert [w["name"] for w in view.windows()["windows"]] == ["replacement"]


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
    if menu:
        (folder / "close-from-menu").touch()
    else:
        assert view.windows("close", "all")["windows"] == []
    caller.join(5)
    assert len(result) == 1 and result[0]["shown"] is False and "cancelled" in result[0]["reason"]
    (folder / "release").touch()
    assert view.windows()["windows"] == []


@pytest.mark.parametrize("samples, status", [([5.0, 5.5], "busy"), ([5.0, 5.0], "stopped"), ([None], "busy or stopped")])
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
    assert "(%s)" % status in view._unresponsive_lines({"unresponsive": [listing]})[0]


def test_first_3d_picture_does_not_load_studio_or_the_operator_registry(viewer):
    hook, _ = viewer
    hook("""
import sys
class NoStudio:
    def find_spec(self, fullname, *args):
        if fullname in {"studio", "api", "ops"}:
            raise ImportError("first picture does not need " + fullname)
sys.meta_path.insert(0, NoStudio())
""")
    result = view.show(POINTS, kind="points", window="signed points")
    assert result["shown"] is True
    assert np.array_equal(view.window_data("signed points")[0], POINTS)
