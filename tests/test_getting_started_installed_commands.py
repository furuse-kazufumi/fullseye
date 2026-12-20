# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""PyPI-facing GETTING_STARTED command gates / 任意の作業フォルダで動く入門コマンド。"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
GUIDES = sorted((ROOT / "docs").glob("GETTING_STARTED*.md"))


def _env(tmp_path: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": str(ROOT),
        "USERPROFILE": str(tmp_path / "profile"),
        "HOME": str(tmp_path / "profile"),
        "APPDATA": str(tmp_path / "appdata"),
        "LOCALAPPDATA": str(tmp_path / "localappdata"),
        "FULLSEYE_NO_SHORTCUTS": "1",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMBA_NUM_THREADS": "1",
    })
    return env


def test_all_getting_started_translations_use_installed_module_entrypoints():
    assert len(GUIDES) == 7
    for path in [ROOT / "README.md", *GUIDES]:
        text = path.read_text(encoding="utf-8")
        assert "py -3.11 imgevolve.py" not in text, path
        assert "py -3.11 studio.py" not in text, path
        assert "python -m fullseye" in text, path
        assert "python -m studio" in text, path
    for path in GUIDES:
        text = path.read_text(encoding="utf-8")
        assert "python -m fullseye run edge.json --describe" in text, path


@pytest.mark.parametrize("args, expected", [
    (("--version",), "."),
    (("run", "gaussian,sobel_amp,otsu", "--describe"), "image -> region"),
    (("ops", "--search", "edge"), "ops match"),
    (("has", "gauss_filter"), "gauss_filter"),
    (("help", "gaussian"), "summary:"),                    # FIND1: documented next to ops --search
])
def test_documented_cli_entrypoints_run_from_an_empty_working_directory(tmp_path, args, expected):
    done = subprocess.run([sys.executable, "-m", "fullseye", *args], cwd=tmp_path,
                          env=_env(tmp_path), capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, (done.stdout, done.stderr)
    assert expected.lower() in done.stdout.lower()


def test_documented_studio_module_runs_from_an_empty_working_directory(tmp_path):
    done = subprocess.run([sys.executable, "-m", "studio", "--help"], cwd=tmp_path,
                          env=_env(tmp_path), capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, (done.stdout, done.stderr)
    assert "fullseye-studio" in done.stdout
