# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""応答停止と安全な終了の回帰試験。 / Regression tests for stalls and verified viewer termination."""
import json
import os
import struct
import subprocess
import tempfile
import time
import uuid

import numpy as np
import pytest

import fullseye_view as view
import fullseye_view_owner as owners


@pytest.fixture
def isolated(monkeypatch, tmp_path):
    """実際のデスクトップや他のビューアーと分離する。 / Isolate the desktop endpoint and settings."""
    monkeypatch.setenv("FULLSEYE_VIEW_OFFSCREEN", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setenv("TMP", str(tmp_path))
    monkeypatch.setenv("TEMP", str(tmp_path))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(view, "UNRESPONSIVE_SECONDS", 1)
    monkeypatch.setattr(view, "_owner", lambda: {"key": "first", "client": "Inspection", "watch": [owners.myself()]})
    return tmp_path


def _wait_for(read, seconds=20):
    """子プロセスの状態が見えるまで待つ。 / Wait for the child to publish its state."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = read()
        if value:
            return value
        time.sleep(0.03)
    pytest.fail("the child did not publish its state")


@pytest.mark.skipif(os.name != "nt", reason="the named memory mapping belongs to Windows")
def test_a_delayed_file_write_is_not_a_stalled_gui(monkeypatch):
    instance = uuid.uuid4().hex
    monkeypatch.setattr(view.time, "monotonic", lambda: 30.0)
    snapshot = {"instance": instance, "heartbeat": 10.0}
    with view._heartbeat_map(instance, write=True) as clock:
        struct.pack_into("<d", clock, 0, 27.0)
        assert view._stalled(snapshot) is None
        struct.pack_into("<d", clock, 0, 19.0)
        assert view._stalled(snapshot) == 11
    assert view._stalled(snapshot) is None


@pytest.mark.skipif(os.name != "nt", reason="exercise the Windows process handle and interpreter")
def test_same_executable_and_current_creation_time_do_not_make_a_viewer(isolated, monkeypatch):
    mark, stop = isolated / "foreign.json", isolated / "stop-foreign"
    code = f"""import json, os, time
from pathlib import Path
import fullseye_view_owner as o
ready = Path({str(mark)!r})
ready.with_suffix(".new").write_text(json.dumps(dict(o._viewer_identity('a'*32), pid=os.getpid())))
ready.with_suffix(".new").replace(ready)
end = time.monotonic() + 30
while time.monotonic() < end and not Path({str(stop)!r}).exists():
    time.sleep(0.02)
"""
    process = subprocess.Popen([view._python(), "-P", "-c", code], env=view._environment(), creationflags=0x08000000)
    try:
        _wait_for(mark.is_file)
        state = json.loads(mark.read_text())
        state["heartbeat"] = time.monotonic() - 2
        monkeypatch.setattr(view, "read_state", lambda _: state)
        with pytest.raises(view.ViewError, match="no verified unresponsive viewer"):
            view.windows("force-close", pid=state["pid"])
        assert process.poll() is None
    finally:
        # venv の起動用プロセスではなく、自分が作った子へ終了を伝える。 / Let the exact child exit, including the venv launcher.
        stop.touch()
        process.wait(timeout=40)


@pytest.mark.skipif(os.name != "nt", reason="exercise Windows recovery with a live viewer")
def test_busy_gui_is_listed_and_only_explicit_confirmation_closes_it(isolated, monkeypatch, capsys):
    pytest.importorskip("PySide6")
    flag, active = isolated / "spin", isolated / "active"
    # Qt タイマーで GUI を止める。終了命令のために IPC の空きは不要。 / Stall the GUI in a Qt callback, leaving recovery independent of IPC.
    (isolated / "sitecustomize.py").write_text(f"""
from pathlib import Path
from PySide6 import QtCore, QtWidgets
App = QtWidgets.QApplication
class StallingApp(App):
    def __init__(self, *args):
        super().__init__(*args)
        self.trigger = QtCore.QTimer(self, interval=20)
        self.trigger.timeout.connect(self.spin)
        self.trigger.start()
    def spin(self):
        flag = Path({str(flag)!r})
        if flag.exists():
            Path({str(active)!r}).touch()
            while flag.exists():
                for i in range(100000):
                    pass
QtWidgets.QApplication = StallingApp
""", encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([view._ROOT, str(isolated)]))
    started = []
    start = view._start
    monkeypatch.setattr(view, "_start", lambda name: started.append(start(name)) or started[-1])
    image = np.arange(20, dtype=np.uint8).reshape(4, 5)
    try:
        assert view.show(image, window="before")["shown"] is True
        with monkeypatch.context() as other:
            other.setattr(view, "_owner", lambda: {"key": "second", "client": "Review", "watch": [owners.myself()]})
            assert view.show(image, window="after")["shown"] is True
        endpoint = view.endpoint()

        def recorded():
            state = view.read_state(endpoint)
            epoch = state.get("window_epoch")
            if epoch and sum(bool(t["open"]) for t in state["talks"]) == 2 and view._window_clock(state)[1] == epoch:
                return state
            return None

        state = _wait_for(recorded)
        pid = state["pid"]
        flag.touch()
        _wait_for(active.is_file)
        cpu = owners.processor_seconds(pid)
        _wait_for(lambda: view._stalled(view.read_state(endpoint)))
        assert owners.processor_seconds(pid) > cpu
        with monkeypatch.context() as refused:
            refused.setattr(view, "read_state", lambda _: dict(state, start=state["start"] - 1, heartbeat=time.monotonic() - 2))
            with pytest.raises(view.ViewError, match="no verified unresponsive viewer"):
                view.windows("force-close", pid=pid, confirm="a" * 64)
        assert started[0].poll() is None
        listing = view.windows()
        assert listing["unresponsive"][0]["pid"] == pid
        assert "does not answer since" in str(listing) and "W1: before" in str(listing)

        def no_connection(*args, **kwargs):
            pytest.fail("force-close tried to connect to the stalled viewer")

        with monkeypatch.context() as offline:
            offline.setattr(view, "_connect", no_connection)
            assert view.cli_windows(["force-close", str(pid), "--json"]) == 0
            preview = json.loads(capsys.readouterr().out)["force_close"]
            assert [(c["client"], c["windows"][0]["name"]) for c in preview["clients"]] == [("Inspection", "before"), ("Review", "after")]
            with pytest.raises(view.ViewError, match="Preview force-close again"):
                view.windows("force-close", pid=pid, confirm="a" * 64)
            from fullseye.mcp import server
            from fullseye.mcp.handles import HandleStore

            store = HandleStore(roots=[isolated])
            result = server.call_tool("fullseye_windows", {"action": "force-close", "pid": pid, "confirm": preview["confirm"]}, None, store)
            assert result["structuredContent"]["force_close"]["closed"] is True
            assert started[0].wait(timeout=15) != 0
    finally:
        flag.unlink(missing_ok=True)
        if started and started[0].poll() is None:
            with monkeypatch.context() as other:
                other.setattr(view, "_owner", lambda: {"key": "second", "client": "Review", "watch": [owners.myself()]})
                view.windows("close", "all")
            view.windows("close", "all")
            started[0].wait(timeout=45)
