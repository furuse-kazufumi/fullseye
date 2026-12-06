# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""CLI ``run --describe`` must fail when pipeline validation reports errors."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def _run_describe(pipeline: str) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory(prefix="fullseye-cli-test-") as home:
        env = os.environ.copy()
        env.update(
            {
                "USERPROFILE": home,
                "HOME": home,
                "APPDATA": str(Path(home) / "appdata"),
                "LOCALAPPDATA": str(Path(home) / "localappdata"),
                "FULLSEYE_NO_SHORTCUTS": "1",
                "OMP_NUM_THREADS": "1",
                "MKL_NUM_THREADS": "1",
                "NUMBA_NUM_THREADS": "1",
                "PYTHONUTF8": "1",
            }
        )
        return subprocess.run(
            [sys.executable, str(ROOT / "imgevolve.py"), "run", pipeline, "--describe"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
        )


@pytest.mark.parametrize(
    "pipeline, message",
    [
        ("no_such_op", "unknown operator 'no_such_op'"),
        ("gaussian,count_obj", "outputs 'image' but count_obj expects 'region'"),
    ],
)
def test_describe_validation_errors_have_failure_exit(pipeline: str, message: str) -> None:
    result = _run_describe(pipeline)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "! error" in result.stdout
    assert message in result.stdout


def test_describe_valid_pipeline_remains_successful() -> None:
    result = _run_describe("gaussian")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "pipeline" in result.stdout
    assert "! error" not in result.stdout
