"""The MCP server reads requests on one thread and runs operators on another: neither may stop the other.

受信と実行を別のスレッドで行うサーバが、ライブラリの読み込み中に止まらず、入力が閉じたら終わることを実プロセスで見る。
"""
import importlib.util
import os
import subprocess
import sys
import threading
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# "test/import" imports a library on the operator thread while the reader waits for the next request.
CHILD = """
import importlib, subprocess, sys
import fullseye.mcp.server as s
real = s.dispatch
def dispatch(msg, cat, store):
    if msg.get("method") == "test/import":
        importlib.import_module(msg["params"]["name"])
        return {"jsonrpc": "2.0", "id": msg["id"], "result": msg["params"]}
    if msg.get("method") == "test/child":
        out = subprocess.run([sys.executable, "-c", "import sys; print(len(sys.stdin.buffer.read()))"],
                             stdout=subprocess.PIPE, timeout=30).stdout
        return {"jsonrpc": "2.0", "id": msg["id"], "result": int(out)}
    return real(msg, cat, store)
s.dispatch = dispatch
sys.exit(s.run_stdio_server())
"""


class Server:
    def __init__(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONUTF8="1", QT_QPA_PLATFORM="offscreen")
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
    assert server.call("test/import", name=name) == {"name": name}
    server.call("ping")


def test_the_server_ends_when_its_input_closes(server):
    server.call("ping")
    server.p.stdin.close()
    assert server.p.wait(30) == 0


@pytest.mark.skipif(os.name != "nt", reason="the input is moved on Windows only")
def test_a_child_process_does_not_take_the_requests(server):
    n = server.send("test/child")
    m = server.send("ping")
    first, second = server.read(), server.read()
    assert (first["id"], second["id"]) == (n, m)
    assert first["result"] == 0                             # the child sees an empty input


def test_large_japanese_and_consecutive_requests(server):
    text = "画像を二値化して数える。" * 40000                    # about 1.4 MB in UTF-8
    ids = [server.send("test/import", name="json", note=text)] + [server.send("ping") for _ in range(20)]
    replies = [server.read() for _ in ids]
    assert [r["id"] for r in replies] == ids
    assert replies[0]["result"]["note"] == text


def test_only_windows_moves_the_input(monkeypatch):
    import fullseye.mcp.server as s
    monkeypatch.setattr(s, "os", types.SimpleNamespace(name="posix"))       # any other use of os would fail here
    assert s._private_stdin() is sys.stdin.buffer
