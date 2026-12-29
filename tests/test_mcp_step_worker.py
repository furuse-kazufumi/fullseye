"""STEP worker limits across launchers / ランチャー経由で動く STEP ワーカーの上限。"""

import json
import os
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from fullseye.mcp import opworker


_READER = """
import ctypes
import os
import sys
import types

if os.name == 'nt':
    def hold_lock():
        ctypes.PyDLL('kernel32').Sleep(10000)
else:
    def hold_lock():
        ctypes.PyDLL(None).sleep(10)

def decode_geometry(ext, mode, scratch):
    if mode == 'pid':
        return os.getpid()
    sys.setswitchinterval(60)
    buf = bytearray(b'x') * (224 << 20) if mode == 'allocate' else b'x'
    hold_lock()
    return buf[-1]

tables = types.ModuleType('fullseye.mcp.tables')
tables.decode_geometry = decode_geometry
sys.modules[tables.__name__] = tables
"""


@unittest.skipUnless(sys.platform in ("win32", "linux"), "requires an out-of-process STEP memory monitor")
class TestStepWorker(unittest.TestCase):
    def setUp(self):
        hook = f"exec({_READER!r}); sys.exit(_child_main"
        patched = patch.object(opworker, "_BOOT", opworker._BOOT.replace("sys.exit(_child_main", hook))
        patched.start()
        self.addCleanup(patched.stop)
        self.worker = opworker.OpWorker()
        self.addCleanup(self.worker.close)

    def run_reader(self, mode, timeout=8):
        return self.worker.run({"geometry_reader": ".step"}, [mode], {}, time_limit_s=timeout, max_rss=200 << 20)[0]

    def watch_exit(self, pid):
        if sys.platform == "win32":
            import _winapi

            handle = _winapi.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE / 終了待ち。
            self.addCleanup(_winapi.CloseHandle, handle)
            return lambda: _winapi.WaitForSingleObject(handle, 0) == _winapi.WAIT_OBJECT_0
        return lambda: not os.path.exists(f"/proc/{pid}")

    def test_gil_held_memory_limit_stops_actual_worker_and_launcher(self):
        pid = self.run_reader("pid")
        launcher = self.worker._proc
        is_venv = sys.prefix != sys.base_prefix
        if sys.platform == "win32" and is_venv:
            self.assertNotEqual(pid, launcher.pid)
        exited = self.watch_exit(pid)
        started = time.monotonic()
        with self.assertRaisesRegex(opworker.OpWorkerError, "STEP reader grew the worker") as failure:
            self.run_reader("allocate")
        elapsed = time.monotonic() - started
        self.assertEqual(failure.exception.reason, "memory_limit")
        self.assertLess(elapsed, 1.5)
        self.assertTrue(exited())
        self.assertIsNotNone(launcher.poll())
        print(f"{sys.platform} venv={is_venv} launcher={launcher.pid} worker={pid} "
              f"200 MiB memory limit after {elapsed:.3f} s, worker and launcher exited")
        self.assertGreater(self.run_reader("pid"), 0)

    def test_close_and_timeout_reap_the_actual_worker(self):
        for mode in ("close", "timeout"):
            with self.subTest(mode=mode):
                pid = self.run_reader("pid")
                launcher = self.worker._proc
                exited = self.watch_exit(pid)
                if mode == "close":
                    self.worker.close()
                else:
                    with self.assertRaises(opworker.OpWorkerError) as failure:
                        self.run_reader("hold", timeout=0.1)
                    self.assertEqual(failure.exception.reason, "time_limit")
                self.assertTrue(exited())
                self.assertIsNotNone(launcher.poll())

    def test_rejects_a_reported_pid_from_an_unrelated_process(self):
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        with subprocess.Popen([sys._base_executable, "-I", "-c", "import sys; sys.stdin.read()"],
                              stdin=subprocess.PIPE, creationflags=flags) as unrelated:
            try:
                hello = {"phase": "hello", "pid": unrelated.pid}
                boot = f"import sys; sys.stdin.readline(); print({json.dumps(hello)!r}, flush=True); sys.stdin.read()"
                with patch.object(opworker, "_BOOT", boot), self.assertRaises(opworker.OpWorkerError) as failure:
                    self.run_reader("pid")
                self.assertEqual(failure.exception.reason, "startup")
                self.assertIsNone(unrelated.poll())
            finally:
                unrelated.stdin.close()


if __name__ == "__main__":
    unittest.main()
