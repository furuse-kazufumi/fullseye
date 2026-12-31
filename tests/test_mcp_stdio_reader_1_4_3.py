"""The MCP server hears a cancellation while a tool runs, and otherwise behaves as with one thread.

実行中の中止、ライブラリの読み込み、終わり方、同じプロセスの中での呼び出しを、実プロセスで見る。
"""
import importlib.util
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# "test/import" imports a library on the operator thread while the reader waits for the next request.
CHILD = """
import importlib, subprocess, sys
import fullseye.mcp.server as s
real = s.dispatch
def dispatch(msg, cat, store):
    if msg.get("params", {}).get("name") == "test":
        import time; time.sleep(0.3)                        # the helper thread waits in its read by now
        msg = dict(msg, method=msg["params"]["do"], params=msg["params"]["arguments"])
    if msg.get("method") == "test/import":
        importlib.import_module(msg["params"]["name"])
        return {"jsonrpc": "2.0", "id": msg["id"], "result": msg["params"]}
    if msg.get("method") == "test/child":
        out = subprocess.run([sys.executable, "-c", "import sys; print(len(sys.stdin.buffer.read()))"],
                             stdout=subprocess.PIPE, timeout=30).stdout
        return {"jsonrpc": "2.0", "id": msg["id"], "result": int(out)}
    return real(msg, cat, store)
s.dispatch = dispatch
import fullseye, time
apply = fullseye.apply
def held(image, op, *args, **kwargs):
    end = time.monotonic() + 30
    while op == "invert" and not s._CANCELLATION.get().is_set() and time.monotonic() < end:
        time.sleep(0.01)                                    # the operator runs until the notice of the client arrives
    if op == "gaussian":
        raise RuntimeError("the stage after the cancelled one ran")
    return apply(image, op, *args, **kwargs)
fullseye.apply = held
sys.exit(s.command())
"""


class Server:
    def __init__(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONUTF8="1", QT_QPA_PLATFORM="offscreen",
                   FULLSEYE_MCP_ROOT=str(ROOT))
        self.p = subprocess.Popen([sys.executable, "-W", "ignore", "-c", CHILD], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=ROOT, env=env)
        self.guard = threading.Timer(90, self.p.kill)      # a server that stops answering fails the test, not the run
        self.guard.start()
        self.n = 0

    def send(self, method, **params):
        from fullseye.mcp.server import write_message
        self.n += 1
        write_message(self.p.stdin, {"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})
        return self.n

    def read(self):
        from fullseye.mcp.server import read_message
        reply = read_message(self.p.stdout)
        assert reply is not None, "the server stopped answering"
        return reply

    def call(self, method, **params):
        n = self.send(method, **params)
        reply = self.read()
        assert reply["id"] == n and "result" in reply, reply
        return reply["result"]


@pytest.fixture
def server():
    s = Server()
    try:
        yield s
    finally:
        s.guard.cancel()
        if s.p.poll() is None:
            s.p.kill()
        s.p.wait(20)
        s.p.stdin.close()
        s.p.stdout.close()


@pytest.mark.parametrize("name", ["scipy.ndimage", "scipy.special", "cv2", "PySide6.QtWidgets", "mujoco", "skimage.measure"])
def test_a_library_loads_while_the_reader_waits(server, name):
    if importlib.util.find_spec(name.split(".")[0]) is None:
        pytest.skip(name + " is not installed")
    assert server.call("tools/call", name="test", do="test/import", arguments={"name": name}) == {"name": name}
    server.call("ping")


def test_the_server_ends_when_its_input_closes(server):
    server.call("ping")
    server.p.stdin.close()
    assert server.p.wait(30) == 0


@pytest.mark.skipif(os.name != "nt", reason="the input is moved on Windows only")
def test_a_child_process_does_not_take_the_requests(server):
    n = server.send("tools/call", name="test", do="test/child", arguments={})
    m = server.send("ping")
    first, second = server.read(), server.read()
    assert (first["id"], second["id"]) == (n, m)
    assert first["result"] == 0                             # the child sees an empty input


def test_a_cancelled_request_stops_and_the_next_one_is_answered(server):
    from fullseye.mcp.server import write_message
    loaded = server.call("tools/call", name="fullseye_load_image", arguments={"path": str(ROOT / "assets/fullseye_256.png"), "vision": "none"})
    handle = loaded["structuredContent"]["handle"]

    def pipeline(*names):
        return server.send("tools/call", name="fullseye_pipeline",
                           arguments={"handle": handle, "stages": [{"op": n} for n in names], "vision": "none"})
    stopped = pipeline("invert", "gaussian")
    write_message(server.p.stdin, {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": stopped}})
    after = pipeline("identity")
    first, second = server.read(), server.read()
    assert first["id"] == stopped and first["error"]["code"] == -32800
    assert second["id"] == after and not second["result"]["isError"]


def test_large_japanese_and_consecutive_requests(server):
    text = "画像を二値化して数える。" * 40000                    # about 1.4 MB in UTF-8
    ids = [server.send("tools/call", name="test", do="test/import", arguments={"name": "json", "note": text})] + [server.send("ping") for _ in range(20)]
    replies = [server.read() for _ in ids]
    assert [r["id"] for r in replies] == ids
    assert replies[0]["result"]["note"] == text


PING = b'{"jsonrpc":"2.0","id":%d,"method":"ping"}\n'


def _run(code, data, executable=sys.executable, **options):
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONUTF8="1", QT_QPA_PLATFORM="offscreen")
    return subprocess.run([executable, "-W", "ignore", "-c", code], input=data, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, cwd=ROOT, env=env, timeout=90, **options)


@pytest.mark.parametrize("busy", [False, True], ids=["idle", "after a tool"])
@pytest.mark.parametrize("how", ["interrupt", "reader gone"])
@pytest.mark.skipif(os.name == "nt", reason="signals of POSIX")
def test_the_end_by_a_signal_or_a_closed_reader_is_no_crash(how, busy):
    server = Server()
    try:
        if busy:
            server.call("tools/call", name="test", do="test/import", arguments={"name": "json"})
        server.call("ping")
        time.sleep(0.3)
        if how == "interrupt":
            server.p.send_signal(signal.SIGINT)
        else:
            server.p.stdout.close()
            server.send("ping")
        assert server.p.wait(30) == (-signal.SIGINT if how == "interrupt" else 120)
    finally:
        server.guard.cancel()
        server.p.kill()
        server.p.wait(20)
        server.p.stdin.close()


def test_main_inside_a_program_leaves_the_input_alone():
    """A line read ahead by the program does not take the requests with it, and the descriptor stays the one it was."""
    code = ("import os, sys; from fullseye.mcp.server import main; before = os.fstat(0); sys.stdin.buffer.readline(); "
            "rc = main([]); after = os.fstat(0); "
            "sys.stderr.write('same %s rc %s' % ((before.st_mode, before.st_ino) == (after.st_mode, after.st_ino), rc))")
    done = _run(code, b"config\n" + PING % 1 + PING % 2)
    assert done.stdout.count(b'"result"') == 2 and done.stderr.endswith(b"same True rc 0"), done


@pytest.mark.parametrize("call", ["main([])", "run_stdio_server(sys.stdin.buffer, sys.stdout.buffer)"])
def test_an_embedded_server_starts_no_thread_and_loads_libraries(call):
    code = CHILD.replace("sys.exit(s.command())", "import threading; r = s.%s; "
                         "sys.stderr.write('threads %%s' %% [t.name for t in threading.enumerate() if 'mcp' in t.name])" % call)
    request = b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"test","do":"test/import","arguments":{"name":"scipy.ndimage"}}}\n'
    done = _run(code, request + PING % 2)
    assert done.stdout.count(b'"result"') == 2 and done.stderr.endswith(b"threads []"), done


@pytest.mark.skipif(os.name != "nt", reason="pythonw and handles of Windows")
def test_a_child_starts_from_a_server_without_a_console():
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        pytest.skip("this Python has no pythonw")
    code = CHILD.replace("[sys.executable,", "[sys.executable.replace('pythonw', 'python'),").replace(
        "timeout=30)", "stderr=subprocess.DEVNULL, timeout=30, creationflags=0x08000000)")
    request = b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"test","do":"test/child","arguments":{}}}\n'
    done = _run(code, request, executable=str(pythonw))
    assert b'"result": 0' in done.stdout or b'"result":0' in done.stdout, done


@pytest.mark.skipif(os.name != "nt", reason="a synchronous pipe of Windows")
def test_one_pipe_for_both_directions_gets_its_answer():
    import _winapi
    import ctypes
    import msvcrt
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32,
                                   ctypes.c_uint32, ctypes.c_void_p]
    name = r"\\.\pipe\fullseye-test-%d" % os.getpid()
    ours = _winapi.CreateNamedPipe(name, 3 | 0x40000000, 0, 1, 65536, 65536, 0, 0)
    theirs = msvcrt.open_osfhandle(kernel.CreateFileW(name, 0xC0000000, 0, None, 3, 0, None), 0)
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONUTF8="1", QT_QPA_PLATFORM="offscreen")
    p = subprocess.Popen([sys.executable, "-W", "ignore", "-c", "import fullseye.mcp.server as s; s.command()"], stdin=theirs,
                         stdout=theirs, stderr=subprocess.DEVNULL, cwd=ROOT, env=env)
    os.close(theirs)
    try:
        sent, _ = _winapi.WriteFile(ours, PING % 1, overlapped=True)
        sent.GetOverlappedResult(True)
        got, _ = _winapi.ReadFile(ours, 4096, overlapped=True)
        if _winapi.WaitForMultipleObjects([got.event], False, 60000) != 0:
            got.cancel()
            pytest.fail("no answer")
        got.GetOverlappedResult(True)
        assert b'"result"' in bytes(got.getbuffer())
    finally:
        p.kill()
        p.wait(20)
        _winapi.CloseHandle(ours)


def test_a_replaced_input_is_read_as_it_is(monkeypatch):
    import io

    import fullseye.mcp.server as s
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(PING % 7)))
    out = io.TextIOWrapper(io.BytesIO())
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "argv", ["fullseye-mcp"])
    assert s._private_stdin() is None and s.command() == 0
    assert b'"id": 7' in out.buffer.getvalue() or b'"id":7' in out.buffer.getvalue()
