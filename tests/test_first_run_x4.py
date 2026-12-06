"""Regression checks for the X4 first-run paths / X4 初回導線の回帰試験。"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


def _documented_first_example_modules() -> list[str]:
    """Read the first runnable module from every public getting-started guide.

    文書のコードを試験へ写し取らず、公開導線そのものから最初の module 名を読む。
    """
    guide_paths = [ROOT / "README.md", *sorted((ROOT / "docs").glob("GETTING_STARTED*.md"))]
    modules = []
    for path in guide_paths:
        matches = re.findall(r"`(python -m examples\.[A-Za-z0-9_]+)`", path.read_text(encoding="utf-8"))
        assert matches, "文書に PyPI 用の examples module コマンドが無い: %s" % path
        modules.append(matches[0].split(maxsplit=2)[-1])
    return modules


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


def test_first_documented_example_runs_from_wheel_layout_and_writes_to_cwd(tmp_path):
    """Execute the first guide command from a wheel-like staging directory.

    The staged packages deliberately have no checkout marker and the child has
    no checkout on ``PYTHONPATH``. / wheel 風の配置には clone の目印を置かず、
    子プロセスの ``PYTHONPATH`` にも clone を入れない。図は site-packages
    ではなく、利用者の作業フォルダへ出ることまで確認する。
    """
    modules = _documented_first_example_modules()
    assert len(set(modules)) == 1, modules
    module = modules[0]

    stage = tmp_path / "wheel"
    stage.mkdir()
    for source in ROOT.glob("*.py"):
        shutil.copy2(source, stage / source.name)
    for package in ("examples", "fullseye", "studio_assets"):
        shutil.copytree(ROOT / package, stage / package)

    work = tmp_path / "empty-workdir"
    work.mkdir()
    env = {key: value for key, value in os.environ.items()
           if key not in {"PYTHONPATH", "PYTHONHOME", "FULLSEYE_FIGURE_DIR", "FULLSEYE_FIGURES"}}
    env.update({
        "PYTHONPATH": str(stage),
        "PYTHONUTF8": "1",
        "CI": "1",
        "FULLSEYE_NO_SHORTCUTS": "1",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMBA_NUM_THREADS": "1",
    })
    run = subprocess.run(
        [sys.executable, "-m", module], cwd=work, env=env,
        capture_output=True, text=True, check=False, timeout=300,
    )
    assert run.returncode == 0, run.stderr[-4000:]
    output = work / "out" / "figures" / module.rsplit(".", 1)[-1]
    assert output.is_dir(), run.stdout
    assert (output / "figures.json").is_file(), run.stdout
    assert not (stage / "out").exists(), "wheel staging に図を書いた: %s" % (stage / "out")


def test_first_documented_example_runs_from_checkout_layout_and_writes_to_checkout(tmp_path):
    """Run the first guide command from a checkout-like staging directory.

    A checkout marker keeps default figures beside ``examples`` even when the
    caller changes directory. / clone の目印があれば、作業フォルダではなく
    checkout 側へ既定の図を書く。
    """
    modules = _documented_first_example_modules()
    assert len(set(modules)) == 1, modules
    module = modules[0]

    checkout = tmp_path / "checkout"
    checkout.mkdir()
    for source in ROOT.glob("*.py"):
        shutil.copy2(source, checkout / source.name)
    for package in ("examples", "fullseye", "studio_assets"):
        shutil.copytree(ROOT / package, checkout / package)
    shutil.copy2(ROOT / "pyproject.toml", checkout / "pyproject.toml")

    work = tmp_path / "empty-workdir"
    work.mkdir()
    env = {key: value for key, value in os.environ.items()
           if key not in {"PYTHONPATH", "PYTHONHOME", "FULLSEYE_FIGURE_DIR", "FULLSEYE_FIGURES"}}
    env.update({
        "PYTHONPATH": str(checkout),
        "PYTHONUTF8": "1",
        "CI": "1",
        "FULLSEYE_NO_SHORTCUTS": "1",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMBA_NUM_THREADS": "1",
    })
    script = checkout / "examples" / (module.rsplit(".", 1)[-1] + ".py")
    run = subprocess.run(
        [sys.executable, str(script)], cwd=work, env=env,
        capture_output=True, text=True, check=False, timeout=300,
    )
    assert run.returncode == 0, run.stderr[-4000:]
    output = checkout / "out" / "figures" / module.rsplit(".", 1)[-1]
    assert output.is_dir(), run.stdout
    assert (output / "figures.json").is_file(), run.stdout
    assert not (work / "out").exists(), "checkout の例が作業フォルダへ図を書いた: %s" % (work / "out")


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
