# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What the independent review of the image windows has found (2026-12-25), one test for each behaviour that was changed.

An answer about a window is about **that** window: a number or a name that is gone never leads to another window, a wrong target is
refused before anything is computed, and the end of the viewer is said. The scene with the real viewer is in test_show_2026_12_25.py;
the viewers here have a temporary folder of their own, too.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import fullseye_view as view
import fullseye_view_owner as owners
import fullseye_view_service as service
import fullseye_view_source as source
from test_show_2026_12_25 import _FLAGS, _KEPT, ROOT, Desk, desk, mcp, picture, wait_until  # noqa: F401 - fixtures


def save(array, path):
    from PIL import Image
    Image.fromarray(array).save(path)
    return path


@pytest.fixture
def clean(desk):  # noqa: F811
    if view.windows()["windows"]:
        view.windows("close", "all")
    yield desk
    if view.windows()["windows"]:
        view.windows("close", "all")
    if "fullseye.mcp.server" in sys.modules:                     # this process has been a server: it says that it ends
        view.bye(sys.modules["fullseye.mcp.server"]._myself())


# --------------------------------------------------------------------------- #
# a name that is gone is an error (H1)
# --------------------------------------------------------------------------- #
def test_a_number_or_name_that_is_gone_is_an_error_and_changes_nothing(clean):
    first = view.show(picture(), "scene.png", window="before")["window"]
    view.show(picture(1), "median", window="after")
    view.windows("close", first)
    for action, more in (("close", {}), ("front", {}), ("zoom", {"zoom": 2}), ("place", {"place": "left"}), ("rename", {"name": "x"}),
                         ("copy", {}), ("save", {"path": "never.png"})):
        for gone in (first, "before", "W999", "window:before", "nothing"):
            with pytest.raises(ValueError, match="after") as error:          # the open windows are named
                view.windows(action, gone, **more)
            assert "no window" in str(error.value) or "closed" in str(error.value), error.value
    assert [w["name"] for w in view.windows()["windows"]] == ["after"]
    assert not Path("never.png").exists()
    for gone in (first, "before"):
        with pytest.raises(ValueError, match="after"):
            view.windows(gone)                                   # as a source: never the picture of another window
        with pytest.raises(ValueError, match="after"):
            view.windows("close", "window:" + gone)
    with pytest.raises(ValueError, match="after"):
        view.show(picture(), window=first)
    assert np.array_equal(view.windows("window:after"), picture(1))
    assert view.windows("close", "window:after")["windows"] == []


def test_unknown_actions_are_refused_and_never_close_a_window(clean, mcp):  # noqa: F811
    view.show(picture(), "scene.png")
    for action in ("hide", "clear", "minimise", "shut it"):
        with pytest.raises(ValueError):
            view.windows(action, "main")
        with pytest.raises((ValueError, mcp.server.ArgError)):
            mcp.call("fullseye_windows", action=action, window="main")
    with pytest.raises((ValueError, mcp.server.ArgError)):
        mcp.call("fullseye_windows", action="close", window="main", colour="red")
    assert len(view.windows()["windows"]) == 1


def test_a_wrong_target_is_refused_before_anything_is_computed(clean, mcp, monkeypatch, tmp_path):  # noqa: F811
    save(picture()[..., 0], mcp.root / "scene.png")
    handle = mcp.call("fullseye_load_image", path="scene.png")[0]["structuredContent"]["handle"]
    view.show(picture(), "scene.png")
    monkeypatch.setattr(mcp.server, "_apply", lambda *a, **k: pytest.fail("computed"))
    monkeypatch.setattr(mcp.server, "_pipeline", lambda *a, **k: pytest.fail("computed"))
    for window, words in ((9, "W9"), ("9", "W9"), ("9 px", "size"), ("3x3", "size"), ("5%", "size"), ("W99", "W99"), ("window:W99", "W99")):
        for tool, more in (("fullseye_apply", {"op": "median"}), ("fullseye_pipeline", {"stages": [{"op": "median"}]})):
            with pytest.raises(mcp.server.ArgError, match=words):
                mcp.call(tool, handle=handle, window=window, **more)
    out = tmp_path / "out.png"
    for window, words in (("9", b"W9"), ("9 px", b"size"), ("W99", b"W99")):
        done = subprocess.run([sys.executable, str(ROOT / "imgevolve.py"), "apply", "median", str(mcp.root / "scene.png"), str(out), "--window",
                               window], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120, **_FLAGS)
        assert done.returncode == 2 and words in done.stdout and not out.exists(), done.stdout
    assert [w["shows"] for w in view.windows()["windows"]] == ["scene.png"]


# --------------------------------------------------------------------------- #
# photographs through MCP (H3, M5)
# --------------------------------------------------------------------------- #
def test_a_photograph_of_twelve_megapixels_is_shown_and_grey_is_said(clean, mcp):  # noqa: F811
    y, x = np.mgrid[:3000, :4000]
    photo = np.dstack([x % 256, y % 256, (x + y) % 256]).astype(np.uint8)
    path = save(photo, mcp.root / "photo.png")
    answer, text = mcp.call("fullseye_show", path="photo.png")
    part = answer["structuredContent"]
    assert not answer.get("isError") and part["shown"]["shown"] is True, text
    assert np.array_equal(view.windows("main"), photo)           # in colour and in full
    assert part["sort"] == "image" and "grey version" in text and "color=true" in part["note"]
    with pytest.raises((ValueError, mcp.server.ArgError), match="fullseye_show"):       # the limit for computing stays, with the way on
        mcp.call("fullseye_load_image", path="photo.png", color=True)
    path.unlink()


def test_a_file_above_the_limit_for_computing_is_shown_without_a_handle(clean, mcp, monkeypatch):  # noqa: F811
    from fullseye.mcp.handles import HandleStore
    save(picture(), mcp.root / "scene.png")
    store = HandleStore(roots=[mcp.root], max_bytes=1000)
    result = mcp.server.call_tool("fullseye_show", {"path": "scene.png"}, None, store)
    text = result["content"][0]["text"]
    assert not result.get("isError") and "shown in window" in text and "no handle for computing" in text
    assert "handle" not in result["structuredContent"]
    assert np.array_equal(view.windows("main"), picture())


def test_a_large_photograph_stays_usable_after_its_results(clean, mcp):  # noqa: F811
    """The result of 12 megapixels pushes the original out of the 128 MiB for computing; it comes back from its file."""
    from fullseye.mcp.handles import HandleError, HandleStore
    path = save(picture(), mcp.root / "large.png")
    size = 48 * 64 * 8
    store = HandleStore(roots=[mcp.root], max_bytes=size * 3 // 2)
    handle = store.load("large.png")["handle"]
    before = store.get(handle)[1].copy()
    for value in (1.0, 2.0):                                     # "stronger", from the original each time
        last = store.put(np.full((48, 64), value), sort="image", provenance=[])["handle"]
        assert np.array_equal(store.get(handle)[1], before) and store._held <= store.max_bytes
    with pytest.raises(HandleError, match="mcp_handle_max_bytes") as error:
        store.get(last)                                          # not from a file: the right limit, and what helps
    assert "256" not in str(error.value) and "window:NAME" in str(error.value) and "fullseye_pipeline" in str(error.value)
    store.put(np.zeros((48, 64)), sort="image", provenance=[])
    save(picture(1), path)                                       # another picture under the same name is not the same handle
    with pytest.raises(HandleError, match="mcp_handle_max_bytes"):
        store.get(handle)
    path.unlink()


def test_a_window_is_the_same_input_as_its_file(clean, mcp, tmp_path):  # noqa: F811
    import fullseye
    wide = (picture().astype(np.uint16) * 257) + 3
    cases = {"colour.png": picture(), "grey.png": picture()[..., 0], "deep.png": wide[..., 0], "photo.jpg": picture()}
    for name, array in cases.items():
        path = save(array, mcp.root / name)
        view.show(path)
        for sort in ("image", "color"):
            of_file, of_window = fullseye.read_image(str(path), sort), fullseye.read_image("window:main", sort)
            assert of_window.dtype == of_file.dtype and np.array_equal(of_window, of_file), (name, sort)
        a = mcp.call("fullseye_load_image", path=name)[0]["structuredContent"]["handle"]
        one = mcp.call("fullseye_apply", op="median", handle=a)[0]["structuredContent"]["handle"]
        two, text = mcp.call("fullseye_apply", op="median", handle="window:main")
        assert two["structuredContent"]["handle"] == one, name   # the handle is the hash of the numbers
        assert ("grey version" in text) == (array.ndim == 3), (name, text)
    for name in cases:
        (mcp.root / name).unlink()
    view.show(picture()[..., 0].astype(np.float64) / 255, "an array")          # no file behind it
    assert np.array_equal(fullseye.read_image("window:main"), picture()[..., 0] / 255.0)
    with pytest.raises(ValueError, match="main"):
        fullseye.read_image("window:gone")


def test_a_changed_file_is_not_read_in_place_of_the_window(clean, tmp_path):
    import fullseye
    path = save(picture()[..., 0], tmp_path / "a.png")
    view.show(path)
    time.sleep(0.02)
    save(picture(1)[..., 2], path)
    assert np.array_equal(fullseye.read_image("window:main"), picture()[..., 0] / 255.0)


# --------------------------------------------------------------------------- #
# where the result of a window goes (M6), the shape of the answer (L3, L4)
# --------------------------------------------------------------------------- #
def test_the_result_of_one_window_goes_back_into_it(clean, mcp, tmp_path):  # noqa: F811
    path = save(picture()[..., 0], tmp_path / "in.png")
    view.show(path, window="main")
    view.show(path, window="part")
    result, _ = mcp.call("fullseye_apply", op="median", handle="window:part", show=True)
    assert result["structuredContent"]["shown"]["name"] == "part"
    result, _ = mcp.call("fullseye_pipeline", handle="window:part", stages=[{"op": "median"}], show=True, place="left")
    assert result["structuredContent"]["shown"]["name"] == "main"            # a place is a wish for another window than this one
    done = subprocess.run([sys.executable, str(ROOT / "imgevolve.py"), "apply", "gaussian", "window:part", "--show"], stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120, **_FLAGS)
    assert done.returncode == 0 and b": part - gaussian" in done.stdout, done.stdout
    assert [w["name"] for w in view.windows()["windows"]] == ["main", "part"]


def test_shown_has_one_shape_in_every_tool_and_names_the_viewer(clean, mcp):  # noqa: F811
    save(picture()[..., 0], mcp.root / "scene.png")
    handle = None
    for tool, args in (("fullseye_load_image", {"path": "scene.png", "show": True}), ("fullseye_apply", {"op": "median", "show": True}),
                       ("fullseye_pipeline", {"stages": [{"op": "median"}], "show": True}), ("fullseye_show", {}),
                       ("fullseye_show", {"path": "scene.png"})):
        if "path" not in args:
            args["handle"] = handle
        answer, text = mcp.call(tool, **args)
        shown = answer["structuredContent"]["shown"]
        assert isinstance(shown, dict) and shown["shown"] is True and shown["window"].startswith("W"), (tool, shown)
        assert shown["viewer"]["version"] == view.version() and "picture" in shown["viewer"]["kinds"], (tool, shown)
        handle = handle or answer["structuredContent"]["handle"]
    assert ": main - scene.png" in text


def test_swapped_arguments_get_the_way_on():
    import fullseye
    from fullseye.mcp import server
    image = np.zeros((8, 8))
    for args in (("median", image), ("median", "window:main")):
        with pytest.raises(TypeError, match="swapped"):
            fullseye.apply(*args)
    with pytest.raises(TypeError, match=r"read_image\('window:main'\)"):
        fullseye.apply("window:main", "median")
    for args in (("median", "fullseye://img/0123456789abcdef"), ("fullseye://img/0123456789abcdef", "median")):
        with pytest.raises(TypeError, match="fullseye_apply"):
            fullseye.apply(*args)
    assert fullseye.apply(image, "show_image") is not None
    for op in ("window:main", "fullseye://img/0123456789abcdef"):
        with pytest.raises(server.ArgError, match='look swapped: fullseye_apply\\(op="median"'):
            server.call_tool("fullseye_apply", {"op": op, "handle": "median"}, None, None)


# --------------------------------------------------------------------------- #
# whose windows these are (M1, one-shot agents)
# --------------------------------------------------------------------------- #
def _chain(first, *rows):
    return [{"pid": first + i, "start": i, "name": name, "command": command} for i, (name, command) in enumerate(rows)]


def test_a_parent_that_has_ended_does_not_part_the_calls_of_one_conversation(monkeypatch):
    monkeypatch.delenv("FULLSEYE_VIEW_OWNER", raising=False)
    broken = _chain(10, ("python", "python a.py"))               # Git Bash: the parent has already ended
    agent = {"pid": 50, "start": 5, "name": "claude", "command": "claude"}
    others = [_chain(20, ("bash", "bash -c x")) + [agent], _chain(30, ("timeout", "timeout 9 python")) + _chain(40, ("bash", "bash")) + [agent]]
    whole = owners.bridge(broken, others)
    assert owners.owner(whole)["client"] == "Claude" and owners.owner(whole)["watch"][0]["pid"] == 50
    stranger = {"pid": 60, "start": 6, "name": "claude", "command": "claude"}
    assert owners.bridge(broken, [others[0], [stranger]]) == broken          # two answers are no answer
    for name in ("WT_SESSION", "TERM_SESSION_ID", "WINDOWID", "ConEmuPID", "WEZTERM_PANE", "TMUX_PANE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("WT_SESSION", "one")
    keys = [owners.owner(_chain(pid, ("python", "python a.py"), ("bash", "bash x.sh")))["key"] for pid in (100, 200)]
    assert keys[0] == keys[1]                                    # nobody found: the terminal, not a new group for each call
    monkeypatch.setenv("WT_SESSION", "two")
    assert owners.owner(_chain(300, ("python", "python a.py")))["key"] != keys[0]


_LOGIN = r'"C:\Program Files\Git\usr\bin\bash.exe" --login -i'
_MINTTY = [("mintty", "mintty.exe -"), ("git-bash", "git-bash.exe"), ("explorer", "explorer.exe")]


def test_the_copy_that_git_bash_makes_of_itself_is_not_the_terminal(monkeypatch):
    """Recorded in git-bash.exe, mintty with and without ConPTY and a console: a second bash with the same command line that ends with the
    command. The windows were closed one second after they had opened."""
    monkeypatch.delenv("FULLSEYE_VIEW_OWNER", raising=False)
    monkeypatch.delenv("WINDOWID", raising=False)

    def of(*rows, first=100):
        rows = [dict(e) for e in _chain(first, ("python", "python -m fullseye show a.png"), *rows)]
        rows[-1]["pid"] = 9000
        return rows
    for above in (_MINTTY, [("explorer", "explorer.exe")]):
        calls = []
        for first in (100, 200):                                 # two commands: another copy, the same shell
            entries = of(("bash", _LOGIN), ("bash", _LOGIN), *above, first=first)
            entries[2].update(pid=50, start=1)
            calls.append(owners.owner(entries))
            assert owners.inside(entries)[1] == {"pid": 50, "window": True}
        assert calls[0]["key"] == calls[1]["key"] == "50-1" and [e["pid"] for e in calls[0]["watch"]] == [50], above
    nested = of(("bash", "bash"), ("bash", "bash"), ("bash", _LOGIN), ("bash", _LOGIN), *_MINTTY)
    assert owners.owner(nested)["watch"][0]["pid"] == 102        # bash typed inside bash: its windows go with it
    linux = of(("bash", "-bash"), ("bash", "-bash"), ("sshd", "sshd: me"), ("systemd", "init"))
    assert owners.owner(linux)["watch"][0]["pid"] == 102         # ( python a.py ): a subshell without exec
    apart = of(("pwsh", "pwsh"), ("pwsh", "pwsh"), ("windowsterminal", "wt"), ("explorer", "x"))
    assert owners.owner(apart)["watch"][0]["pid"] == 101         # PowerShell makes no copies: the inner one was started by hand
    agent = of(("bash", "bash -c x"), ("bash", "bash -c x"), ("claude", "claude"), ("explorer", "x"))
    assert owners.owner(agent)["watch"][0]["name"] == "claude"


def test_a_pipe_does_not_hide_the_agent(monkeypatch):
    """Recorded in Claude Code: ``bash w.sh | tail -2``. The chain of tail is broken, too; it says nothing about the owner."""
    monkeypatch.delenv("FULLSEYE_VIEW_OWNER", raising=False)
    broken = _chain(10, ("python", "python w.py"), ("python", "python w.py"), ("bash", "bash w.sh"))
    agent = {"pid": 50, "start": 5, "name": "claude", "command": "claude"}
    tail, shell = _chain(20, ("tail", "tail -2")), _chain(30, ("bash", "bash -c x"), ("bash", "bash -c x")) + [agent]
    for others in ([tail, shell], [shell, tail], [tail, shell, _chain(40, ("grep", "grep x"))]):
        assert owners.owner(owners.bridge(broken, others))["watch"][0]["pid"] == 50
    assert owners.bridge(broken, [tail]) == broken
    stranger = {"pid": 60, "start": 6, "name": "qwen", "command": "qwen"}
    assert owners.bridge(broken, [tail, shell, _chain(70, ("bash", "bash -c y")) + [stranger]]) == broken


def test_what_claude_code_says_of_itself_counts_only_when_it_is_true(monkeypatch):
    table = {50: {"pid": 50, "start": 5, "name": "claude", "command": "claude"}, 60: {"pid": 60, "start": 99, "name": "claude", "command": "claude"},
             70: {"pid": 70, "start": 5, "name": "notepad", "command": "notepad"}, os.getpid(): {"pid": os.getpid(), "start": 9, "name": "python"}}
    for name in owners._OTHER_AGENTS:
        monkeypatch.delenv(name, raising=False)
    for value, wanted in (("50", 50), ("60", None), ("70", None), ("80", None), ("secret", None), ("", None)):
        monkeypatch.setenv("CLAUDE_PID", value)                  # 60: the number belongs to a newer program, 70: to another one
        assert (owners._told(table.get) or {}).get("pid") == wanted, value
    monkeypatch.setenv("CLAUDE_PID", "50")
    monkeypatch.setenv("QWEN_CODE", "1")                         # another agent, started from Claude Code: two conversations
    assert owners._told(table.get) is None


@pytest.mark.skipif(os.name != "nt", reason="the chain breaks with Git Bash on Windows")
def test_calls_through_git_bash_find_the_same_owner(tmp_path):
    bash = next((p for p in (r"C:\Program Files\Git\bin\bash.exe",) if os.path.isfile(p)), None)
    if bash is None:
        pytest.skip("Git Bash is not installed")
    code = "import fullseye_view_owner as o; print('key', o.owner()['key'])"
    script = tmp_path / "call.sh"
    script.write_text('"%s" -c "%s"\n' % (Path(sys.executable).as_posix(), code), encoding="utf-8", newline="\n")
    ways = "sh='%s'; . \"$sh\"; bash \"$sh\"; timeout 60 bash \"$sh\"; echo \"$sh\" | xargs bash" % script.as_posix()
    env = {k: v for k, v in os.environ.items() if k != "FULLSEYE_VIEW_OWNER"}
    done = subprocess.run([bash, "-c", ways], env=dict(env, PYTHONPATH=str(ROOT)), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=120, **_FLAGS)
    keys = [line for line in done.stdout.decode("utf-8", "replace").splitlines() if line.startswith("key")]
    assert len(keys) == 4 and len(set(keys)) == 1, done.stdout


def test_an_agent_for_one_question_leaves_its_windows_to_the_terminal(monkeypatch):
    monkeypatch.delenv("FULLSEYE_VIEW_OWNER", raising=False)
    terminal = [("pwsh", "pwsh"), ("windowsterminal", "WindowsTerminal.exe"), ("explorer", "explorer.exe")]
    for name, once, talk in (("claude", "claude -p question", "claude"), ("codex", "codex exec question", "codex"),
                             ("node", r"node C:\npm\qwen-code\cli.js -p question", r"node C:\npm\qwen-code\cli.js")):
        found = owners.owner(_chain(100, ("python", "python a.py"), (name, once), *terminal))
        assert found["stay"] and found["watch"][0]["name"] == "pwsh", name
        found = owners.owner(_chain(100, ("python", "python a.py"), (name, talk), *terminal))
        assert "stay" not in found and found["watch"][0]["name"] == name


# --------------------------------------------------------------------------- #
# the viewer ends or hangs (M2, M3, M4)
# --------------------------------------------------------------------------- #
def _end(pid):
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_FLAGS)
    else:
        os.kill(pid, 9)
    assert wait_until(lambda: owners.process(pid) is None)


def _halt(pid, stop):
    if os.name != "nt":
        os.kill(pid, 19 if stop else 18)
        return
    import ctypes
    from ctypes import wintypes as w
    kernel, low = ctypes.WinDLL("kernel32"), ctypes.WinDLL("ntdll")
    kernel.OpenProcess.restype = w.HANDLE
    kernel.CloseHandle.argtypes = low.NtSuspendProcess.argtypes = low.NtResumeProcess.argtypes = (w.HANDLE,)
    handle = kernel.OpenProcess(0x0800, False, pid)
    assert handle and (low.NtSuspendProcess if stop else low.NtResumeProcess)(handle) == 0
    kernel.CloseHandle(handle)


def _viewer():
    return view.read_state(view.endpoint())["pid"]


@pytest.fixture
def alone():
    pytest.importorskip("PySide6.QtWidgets")
    one = Desk()
    yield one
    gone, left = one.close()
    assert gone and left == [], left


def test_the_end_of_the_viewer_is_said_and_no_number_comes_back(alone):
    view.show(picture(), "scene.png", window="before")
    view.show(picture(1), "median", window="after")
    assert wait_until(lambda: len(view.read_state(view.endpoint()).get("talks", [{}])[0].get("open", ())) == 2)
    _end(_viewer())
    answer = view.windows()                                      # a list says it, and shows no window that is not there
    assert answer["windows"] == [] and len(answer["lost"]) == 2
    assert "ended unexpectedly" in str(answer) and "W1" in str(answer) and "before" in str(answer)
    assert "ended unexpectedly" not in str(view.windows())       # once
    with pytest.raises(ValueError, match="W1"):
        view.windows("close", "W1")
    assert view.show(picture(2), window="before")["window"] == "W3"


def test_a_viewer_that_hangs_answers_a_list_with_an_error_soon_and_keeps_its_windows(alone):
    view.show(picture(), "scene.png")
    pid = _viewer()
    _halt(pid, True)
    try:
        start = time.monotonic()
        text = str(view.windows())
        assert "does not answer" in text and "left as they are" in text and "no window" not in text, text
        with pytest.raises(view.ViewError, match="does not answer"):
            view.windows("main")
        assert time.monotonic() - start < 8 + view.CHANGE_SECONDS
    finally:
        _halt(pid, False)
    assert wait_until(lambda: [w["window"] for w in view.windows()["windows"]] == ["W1"])


@pytest.mark.skipif(os.name != "nt", reason="jobs belong to Windows")
def test_a_job_that_ends_takes_only_its_own_windows(alone):
    """Some AI clients keep their programs in a job that ends all of them. A viewer started there must not hold the windows of others."""
    code = """if 1:
        import ctypes, sys
        from ctypes import wintypes as w
        import numpy
        import fullseye_view as view
        kernel = ctypes.WinDLL("kernel32")
        kernel.CreateJobObjectW.restype = kernel.GetCurrentProcess.restype = w.HANDLE
        kernel.SetInformationJobObject.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD)
        kernel.AssignProcessToJobObject.argtypes = (w.HANDLE, w.HANDLE)
        limits = ctypes.create_string_buffer(144)
        limits[16:20] = (0x2000).to_bytes(4, "little")           # KILL_ON_JOB_CLOSE, and no way out of it
        job = kernel.CreateJobObjectW(None, None)
        assert kernel.SetInformationJobObject(job, 9, limits, 144) and kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())
        assert view._held()
        print(view.show(numpy.zeros((9, 9)), "in the job")["window"], flush=True)
        sys.stdin.read()"""
    assert not view._held() or pytest.skip("these tests run in such a job themselves")
    other = alone.client()
    held = subprocess.Popen([sys.executable, "-c", code], env=dict(os.environ, FULLSEYE_VIEW_OWNER=str(other.pid)), stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, **_FLAGS)
    try:
        assert held.stdout.readline().strip() == b"W1"
        view.show(picture(), "mine")                             # the other conversation opens its window later
        assert len([p for p in os.listdir(alone.folder) if p.endswith(".state")]) == 2
    finally:
        held.stdin.close()                                       # its end closes the job, and with it everything in the job
        held.wait(20)
        held.stdout.close()
    time.sleep(0.5)
    assert [w["shows"] for w in view.windows()["windows"]] == ["mine"]
    alone.end(other)
    for path in Path(alone.folder).glob("*.state"):              # the notes of a viewer that was ended from outside stay for its conversation
        path.unlink()


# --------------------------------------------------------------------------- #
# whom the pictures are sent to (M9, L7)
# --------------------------------------------------------------------------- #
def test_a_stranger_at_the_other_end_gets_nothing(monkeypatch):
    sent = []

    class Fake:
        def __init__(self, name, wait=5.0):
            pass

        def foreign(self):
            return "another user"

        def send(self, data, seconds):
            sent.append(data)

        def close(self):
            sent.append("closed")
    monkeypatch.setattr(view, "_Pipe" if os.name == "nt" else "_Socket", Fake)
    monkeypatch.setattr(view, "private_folder", lambda *a, **k: True)
    with pytest.raises(view.ViewError):
        view._open("fullseye-view-test")
    assert sent == ["closed"]


@pytest.mark.skipif(os.name != "nt", reason="named pipes")
def test_the_owner_of_the_pipe_is_compared_with_this_user(alone, monkeypatch):
    view.show(picture(), "scene.png")
    connection = view._connect(False)
    assert not connection.foreign()
    connection.close()
    monkeypatch.setattr(view, "_own_sid", lambda: "S-1-5-21-1-2-3-4")
    answer = view.show(picture(1), "secret")
    assert not answer and "does not belong to you" in answer["reason"], answer
    monkeypatch.undo()
    alone.patch.setenv("FULLSEYE_VIEW_OWNER", str(alone.owners[0].pid))
    assert [w["shows"] for w in view.windows()["windows"]] == ["scene.png"]


@pytest.mark.skipif(os.name == "nt", reason="the folder of the socket")
def test_the_folder_of_the_socket_must_be_private(tmp_path):
    folder = tmp_path / "fullseye-0"
    folder.mkdir(mode=0o755)
    folder.chmod(0o755)
    with pytest.raises(view.ViewError, match="not private"):
        view.private_folder(str(folder / "socket"))
    folder.chmod(0o700)
    assert view.private_folder(str(folder / "socket"))


# --------------------------------------------------------------------------- #
# the picture (M8, L8, L9) and the mouse (L1)
# --------------------------------------------------------------------------- #
def test_alpha_is_never_scaled_with_the_colours():
    import fullseye_view_widget as widget
    colours = np.zeros((2, 3, 4), np.float64)
    colours[..., :3], colours[..., 3] = np.linspace(0, 0.2, 3)[None, :, None], [[0, 0.5, 1]] * 2
    for array, alpha in ((colours, [0, 128, 255]), ((colours * 65535).astype(np.uint16), [0, 127, 255]), ((colours * 255).astype(np.uint8), [0, 127, 255])):
        item = source.pack(array)
        shown = widget.eight_bit(item["arrays"][0], item["meta"])
        assert np.abs(shown[0, :, 3].astype(int) - alpha).max() <= 1, (array.dtype, shown[0, :, 3])
    assert source.full_alpha(np.zeros((2, 2, 4), np.uint16)) == 65535


def test_extreme_numbers_are_still_shown_in_order():
    import fullseye_view_widget as widget
    for top in (1e300, 1.7e308):
        item = source.pack(np.array([[-top, 0.0, top]] * 3))
        assert list(widget.eight_bit(item["arrays"][0], item["meta"])[0]) == [0, 128, 255], top


@pytest.fixture
def pane(monkeypatch):
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtCore, QtGui

    import fullseye_view_widget as widget
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    _KEPT.append(app)
    if app.platformName() != "offscreen":
        pytest.skip("this test must not meet the screen of the person")
    one = widget.pane_class(QtWidgets, QtGui, QtCore)(None)
    one.resize(400, 300)
    one.set_content(source.pack(picture()), 1)
    one.show()
    app.processEvents()
    yield SimpleNamespace(pane=one, canvas=one.canvas, app=app, QtCore=QtCore, QtGui=QtGui)
    one.release()
    one.hide()
    one.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def _mouse(p, kind, x, y, button="LeftButton", buttons=None, shift=False):
    Qt, port = p.QtCore.Qt, p.canvas.viewport()
    at = p.QtCore.QPointF(x, y)
    p.app.sendEvent(port, p.QtGui.QMouseEvent(
        getattr(p.QtCore.QEvent.Type, kind), at, port.mapToGlobal(at), getattr(Qt.MouseButton, button), getattr(Qt.MouseButton, buttons or button),
        Qt.KeyboardModifier.ShiftModifier if shift else Qt.KeyboardModifier.NoModifier))


def test_the_mouse_is_a_cross_and_its_value_follows_the_picture(pane):
    canvas, port = pane.canvas, pane.canvas.viewport()
    pane.pane.set_view(zoom=4)
    middle = port.width() // 2, port.height() // 2
    _mouse(pane, "MouseMove", *middle, button="NoButton")
    shape = port.cursor()
    assert shape.shape() == pane.QtCore.Qt.CursorShape.BitmapCursor and not shape.pixmap().isNull()
    x, y = canvas.cursor[:2]
    assert canvas.picture.value(x, y) == "(%d, %d, %d)" % tuple(picture()[y, x])
    pane.pane.set_content(source.pack(picture(1)), 2)            # another picture under a mouse that does not move
    assert canvas.cursor[:2] == (x, y) and canvas.picture.value(x, y) == "(%d, %d, %d)" % tuple(picture(1)[y, x])
    said = []
    pane.pane.status.connect(said.append)
    _mouse(pane, "MouseMove", *middle, button="NoButton")
    assert said[-1].startswith("x=%d, y=%d: (%d, %d, %d)" % (x, y, *picture(1)[y, x]))      # first in the line
    pane.app.sendEvent(canvas, pane.QtCore.QEvent(pane.QtCore.QEvent.Type.Leave))
    assert canvas.cursor is None


def test_an_error_in_the_first_painting_takes_no_reference_from_a_method(pane, monkeypatch):
    """Qt asked for ``drawForeground`` for the first time while the error of ``drawBackground`` was pending. PySide then never called it again
    in this window and gave back a reference too many: the method was freed, and the process crashed some time later."""
    import fullseye_view_widget as widget
    from PySide6 import QtWidgets
    fresh = widget.pane_class(QtWidgets, pane.QtGui, pane.QtCore)(None)
    method, told, drawn = vars(type(fresh.canvas))["drawForeground"], [], []
    before = sys.getrefcount(method)
    try:
        fresh.resize(400, 300)
        fresh.set_content(source.pack(picture()), 1)
        with monkeypatch.context() as patch:
            patch.setattr(sys, "excepthook", lambda kind, value, where: told.append(str(value)))
            patch.setattr(widget, "math", SimpleNamespace(**{**vars(math), "floor": lambda _: [].pop()}))
            fresh.show()
            pane.QtCore.QTimer.singleShot(200, pane.app.quit)    # painted by the event loop, as in the viewer
            pane.app.exec()
        assert told and "pop from empty list" in told[0]
        assert sys.getrefcount(method) >= before                 # more is fine: somebody may still hold the error with its frames
        monkeypatch.setattr(fresh.canvas, "_marks", lambda *_: drawn.append(1))
        assert not fresh.canvas.viewport().grab().isNull() and drawn     # the next painting is whole again
    finally:
        fresh.release()
        fresh.hide()
        fresh.deleteLater()


def test_a_drag_is_no_click_and_a_double_click_leaves_the_mark(pane):
    canvas = pane.canvas
    pane.pane.set_view(zoom=20)
    x, y = canvas.viewport().width() // 2, canvas.viewport().height() // 2
    _mouse(pane, "MouseButtonPress", x, y)
    _mouse(pane, "MouseButtonRelease", x, y, buttons="NoButton")
    mark = canvas.mark
    assert len(mark) == 2
    _mouse(pane, "MouseButtonPress", x, y)
    _mouse(pane, "MouseMove", x + 40, y + 30, button="NoButton", buttons="LeftButton")
    _mouse(pane, "MouseButtonRelease", x + 40, y + 30, buttons="NoButton")
    assert canvas.mark == mark
    for kind in ("MouseButtonPress", "MouseButtonRelease", "MouseButtonDblClick", "MouseButtonRelease"):
        _mouse(pane, kind, x - 60, y - 60, buttons="NoButton" if kind.endswith("Release") else None)
    assert canvas.mark == mark
    pane.pane.set_view(zoom=4)
    _mouse(pane, "MouseButtonPress", x, y, shift=True)
    _mouse(pane, "MouseMove", x + 40, y + 20, button="NoButton", buttons="LeftButton", shift=True)
    _mouse(pane, "MouseButtonRelease", x + 40, y + 20, buttons="NoButton", shift=True)
    assert len(canvas.mark) == 4 and 10 <= canvas.mark[2] <= 12 and 5 <= canvas.mark[3] <= 7


def test_the_icon_comes_from_its_file_and_is_drawn_without_one(pane, tmp_path):
    def pixels(icon):
        image = icon.pixmap(64, 64).toImage().convertToFormat(pane.QtGui.QImage.Format.Format_RGBA8888)
        return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4).copy()
    of_file, drawn = (pixels(service.program_icon(pane.QtGui, pane.QtCore, folder)) for folder in (None, str(tmp_path)))
    for one in (of_file, drawn):
        assert one.shape[:2] == (64, 64) and (one[..., 3] > 0).mean() > 0.5 and len(np.unique(one.reshape(-1, 4), axis=0)) > 8
    assert not np.array_equal(of_file, drawn)
    for name in ("fullseye.ico", "fullseye_256.png"):
        assert (ROOT / "studio_assets" / name).is_file()


# --------------------------------------------------------------------------- #
# small things
# --------------------------------------------------------------------------- #
def test_the_list_says_the_version_and_the_kinds(clean, tmp_path):
    import configparser
    path = save(picture(), tmp_path / "scene.png")
    view.show(path)
    ini = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    ini.optionxform = str
    ini.read_string(str(view.windows()))
    assert ini["fullseye"]["version"] == view.version() and "picture" in ini["fullseye"]["kinds"]
    rows = dict(ini[next(s for s in ini.sections() if s not in ("fullseye", "screens"))])
    number = next(k for k in rows if "." not in k)
    assert rows[number + ".name"] == "main" and rows[number + ".kind"] == "picture" and rows[number + ".file"].endswith("scene.png")


def test_the_step_says_the_real_value():
    import api
    assert api._stage_label("median", 0.8, 0.5) == "median 9 px (a=0.8)"


def test_windows_wait_for_the_next_server_of_the_same_program(monkeypatch):
    now, living = [1000.0], {1, 2}
    monkeypatch.setattr(service, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(owners, "alive", lambda entry: entry["pid"] in living)
    keepers = service.Keepers()
    server = {"pid": 2, "start": 2}
    keepers.add({"owner": {"key": "1-1", "watch": [{"pid": 1, "start": 1, "kind": "agent"}]}, "server": server})
    living.discard(2)
    keepers.drop(server)
    assert keepers.left()
    living.discard(1)
    assert not keepers.left()


def test_pictures_left_out_are_said():
    class Slow(view.Steps):
        PAUSE = 0
    answers = iter([view.Answer(shown=True, dropped=2, dropped_why="memory"), view.Answer(shown=True, dropped=1, dropped_why="memory")])
    original, view.show = view.show, lambda value, **options: next(answers)
    try:
        steps = Slow("steps")
        steps.add(picture(), "input")
        steps.add(picture(), "median")
        assert steps.done()["dropped"] == 3
    finally:
        view.show = original


def test_a_viewer_without_windows_ends_and_the_numbers_go_on(monkeypatch, alone):
    now = [1000.0]
    with monkeypatch.context() as patch:
        patch.setattr(service, "time", SimpleNamespace(monotonic=lambda: now[0]))
        patch.setattr(owners, "alive", lambda entry: True)
        keepers = service.Keepers()
        keepers.add({"owner": {"watch": [{"pid": 1, "start": 1, "kind": "agent"}]}})
        assert keepers.left(known=True)
        now[0] += service.EMPTY_SECONDS + 1
        assert keepers.left() and not keepers.left(known=True)   # with a window it stays, without one the program ends
    view.show(picture(), "scene.png")
    pid = _viewer()
    view.windows("close", "all")
    assert wait_until(lambda: owners.process(pid) is None, service.EMPTY_SECONDS + 15)
    answer = view.show(picture(), "scene.png")
    assert answer["window"] == "W2" and not answer.get("lost")


def test_two_threads_open_one_viewer(alone):
    answers = []
    threads = [threading.Thread(target=lambda n=n: answers.append(view.show(picture(n), window="w" + "abc"[n]))) for n in range(3)]
    for one in threads:
        one.start()
    for one in threads:
        one.join(60)
    assert len(answers) == 3 and all(answers) and len(view.windows()["windows"]) == 3


def test_the_path_of_the_socket_fits_with_a_long_temporary_folder():
    """107 bytes on Linux, 103 on macOS: with a longer path the viewer was started and never answered."""
    import fullseye_view
    name = "fullseye-view-" + "a" * 20
    near = fullseye_view._socket_path("/tmp", 1001, name)
    assert near == "/tmp/fullseye-1001/" + name
    long = "/tmp/pytest-of-runner/pytest-0/test_3d_content_in_the_windows0"
    assert len(long + "/fullseye-1001/" + name) > 107
    for folder in (long, "/home/" + "\u3042" * 30, "/var/folders/zz/zyxvpxvq6csfxvn_n0000000000000/T"):
        assert len(os.fsencode(fullseye_view._socket_path(folder, 1001, name))) <= 103
