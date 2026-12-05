"""Regression checks for the X4 first-run paths / X4 初回導線の回帰試験。"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


def _env() -> dict[str, str]:
    env = dict(os.environ, PYTHONUTF8="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               NUMBA_NUM_THREADS="1")
    env["PYTHONPATH"] = str(ROOT)
    return env


def test_wheel_coverage_path_is_successful_and_actionable(tmp_path):
    """The no-reference-data wheel path is a successful, useful CLI invocation."""
    run = subprocess.run(
        [sys.executable, str(ROOT / "imgevolve.py"), "coverage"],
        cwd=tmp_path, env=_env(), capture_output=True, text=True, check=False,
    )
    assert run.returncode == 0, run.stderr
    assert "not shipped in the wheel" in run.stdout
    assert "fullseye ops" in run.stdout and "fullseye doctor" in run.stdout


def test_quickstart_copied_outside_checkout_skips_checkout_only_stages(tmp_path):
    """A wheel-style copy of quickstart must finish without root companion scripts."""
    script = tmp_path / "quickstart.py"
    shutil.copy2(ROOT / "examples" / "quickstart.py", script)
    run = subprocess.run(
        [sys.executable, str(script)], cwd=tmp_path, env=_env(),
        capture_output=True, text=True, check=False, timeout=120,
    )
    assert run.returncode == 0, run.stderr
    assert "checkout-only stages skipped" in run.stdout
    assert "PASS: registry/API stages completed" in run.stdout


def test_examples_have_one_file_relative_companion_runner():
    """Count the only sibling-script runner and pin its file-relative lookup."""
    source_hits = []
    for path in (ROOT / "examples").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "subprocess.run" in text and any(name in text for name in ("baseline.py", "evolve.py", "codegen.py", "difftest.py")):
            source_hits.append(path)
    assert source_hits == [ROOT / "examples" / "quickstart.py"]
    quickstart = source_hits[0].read_text(encoding="utf-8")
    assert "Path(__file__).resolve().parent" in quickstart
    assert "str(ROOT / argv[0])" not in quickstart


def test_cli_distinguishes_missing_and_undecodable_inputs(tmp_path):
    missing = tmp_path / "missing.png"
    bad = tmp_path / "not-an-image.txt"
    bad.write_text("not an image", encoding="ascii")
    args = [sys.executable, str(ROOT / "imgevolve.py"), "apply", "gaussian"]
    for path, expected in ((missing, "does not exist"), (bad, "not a supported or decodable image")):
        run = subprocess.run(args + [str(path), str(tmp_path / "out.png")], cwd=tmp_path,
                             env=_env(), capture_output=True, text=True, check=False)
        assert run.returncode == 1
        assert expected in (run.stdout + run.stderr)
        assert "fullseye doctor" in (run.stdout + run.stderr)


def test_api_load_distinguishes_missing_format_and_permission(tmp_path, monkeypatch):
    import imgio

    with pytest.raises(FileNotFoundError, match="does not exist|no such image file") as missing:
        imgio.load(tmp_path / "missing.png")
    assert "fullseye doctor" in str(missing.value)

    bad = tmp_path / "not-an-image.txt"
    bad.write_text("not an image", encoding="ascii")
    with pytest.raises(ValueError, match="unsupported or corrupt image format") as invalid:
        imgio.load(bad)
    assert "fullseye doctor" in str(invalid.value)

    real = tmp_path / "read-protected.bin"
    real.write_bytes(b"x")
    original_open = open

    def deny(path, *args, **kwargs):
        if os.fspath(path) == os.fspath(real):
            raise PermissionError("denied by regression test")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", deny)
    with pytest.raises(PermissionError, match="permission denied") as denied:
        imgio.load(real)
    assert "fullseye doctor" in str(denied.value)


def test_uint8_warning_includes_strict_call_example():
    import fullseye

    # 警告は op 名ごとに 1 回だけ。先に gaussian の変換を起こした試験があると黙るので、
    # 1 回の警告の記録を消してから確かめる(2026-12-05: CI の shard 2 で試験の順に依存して赤)。
    fullseye.clear_fallbacks(reset_warnings=True)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fullseye.apply(np.full((8, 8), 128, dtype=np.uint8), "gaussian", on_error="warn")
    messages = [str(item.message) for item in caught]
    assert any("fullseye.apply(img, 'gaussian', on_error='raise')" in message for message in messages)


def test_studio_rewrites_only_the_missing_font_warning(monkeypatch, capsys):
    import studio

    installed = {}

    class FakeQtCore:
        @staticmethod
        def qInstallMessageHandler(handler):
            installed["handler"] = handler

    studio._install_qt_message_handler(FakeQtCore)
    handler = installed["handler"]
    handler(None, None, "QFontDatabase: Cannot find font directory C:/fonts")
    handler(None, None, "Note that Qt no longer ships fonts.")
    handler(None, None, "a different Qt warning")
    captured = capsys.readouterr()
    assert captured.err.count("using system fonts and continuing") == 1
    assert "Note that Qt no longer ships fonts" not in captured.err
    assert "a different Qt warning" in captured.err
