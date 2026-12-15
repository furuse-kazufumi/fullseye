# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Regression gate for host-tuned layout DLL process stability.

host-tuned layout DLL の process 安定性に対する回帰 gate。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


def build_compiler() -> str | None:
    """Choose a compiler in the same order as the native build tool.

    native build tool と同じ順で compiler を選ぶ。
    """
    if os.environ.get("CC"):
        return os.environ["CC"]
    for name in ("gcc", "cc", "clang", "cl"):
        compiler = shutil.which(name)
        if compiler:
            return compiler
    return None


COMPILER = build_compiler()
pytestmark = pytest.mark.skipif(
    os.name != "nt" or COMPILER is None,
    reason="requires Windows and the compiler selected by $CC or the native-build search")


def run(command: list[str], *, timeout: float = 180.0) -> subprocess.CompletedProcess[str]:
    """Run one command against this checkout with the required native-test environment.

    必須の native-test 環境で、この checkout に対して一つの command を実行する。
    """
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    env["FULLSEYE_NO_SHORTCUTS"] = "1"
    return subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True,
                          timeout=timeout, check=False)


def test_host_tuned_layout_dll_survives_fresh_processes_and_matches_numpy(tmp_path: Path) -> None:
    """Keep the native AVX ABI regression red on old source and green after the struct fix.

    古い source では native AVX ABI 回帰を赤にし、構造体修正後は緑に保つ。
    """
    suffix = ".dll" if os.name == "nt" else ".so"
    native_main = tmp_path / "native" / f"librealrun_fast{suffix}"
    portable_main = tmp_path / "portable" / f"librealrun_fast{suffix}"
    build = ROOT / "tools" / "build_realrun_native.py"
    for extra, output in ((["--native"], native_main), ([], portable_main)):
        completed = run([PYTHON, "-P", "-B", str(build), "--cc", COMPILER, *extra,
                         "--layouts", "--out", str(output)])
        assert completed.returncode == 0, completed.stdout + completed.stderr
    stress = ROOT / "tools" / "layout_native_fault.py"
    native = run([PYTHON, "-P", "-B", str(stress), "--library",
                  str(native_main.with_name(f"librr_layouts{suffix}")), "--trials", "3",
                  "--threads", "1"])
    assert native.returncode == 0, native.stdout + native.stderr
    native_record = json.loads(native.stdout)
    assert native_record["successes"] == 3
    assert native_record["kinds"] == {"access_violation": 0, "ok": 3,
                                      "other_failure": 0, "timeout": 0,
                                      "wrong_result": 0}
    records = native_record["records"]
    assert len(records) == 3
    for record in records:
        child = json.loads(record["output"])
        assert child["checks"] == {operation: 10 for operation in
                                    ("union", "difference", "dilate", "erode", "opening", "closing")}

    portable = run([PYTHON, "-P", "-B", str(stress), "--library",
                    str(portable_main.with_name(f"librr_layouts{suffix}")), "--trials", "1",
                    "--threads", "1"])
    assert portable.returncode == 0, portable.stdout + portable.stderr
    assert json.loads(portable.stdout)["successes"] == 1
