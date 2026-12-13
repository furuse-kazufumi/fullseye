"""FIXBH40: 合成 EM の面積交絡を所見にする。/ Report the synthetic EM size confound."""

import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_full_synthetic_surrogate_reports_the_size_confound_and_passes():
    """8 枚の経路を固定する。/ Pin the eight-slice path that CI's reduced run did not exercise."""
    env = dict(os.environ)
    env.pop("CI", None)
    env.update({
        "FULLSEYE_CREMI": str(ROOT / "tests" / "data" / "missing-cremi.hdf"),
        "FULLSEYE_FIGURES": "off",
        "FULLSEYE_NO_SHORTCUTS": "1",
        "FULLSEYE_POC_BUDGET": "full",
        "OMP_NUM_THREADS": "1",
        "PYTHONPATH": str(ROOT),
    })
    run = subprocess.run(
        [sys.executable, "-P", "-B", str(ROOT / "examples" / "poc_em_second_opinion.py")],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=120, check=False)

    assert run.returncode == 0, run.stderr + "\n" + run.stdout
    assert "synthetic surrogate (8 slices" in run.stdout
    assert "merge (membrane chord)" in run.stdout and "test AUC 0.83" in run.stdout
    assert "size-only AUC 1.00" in run.stdout
    assert "LIMITATION: synthetic merges are size-confounded" in run.stdout
    assert "this surrogate does not support a chord-over-size claim" in run.stdout
    assert run.stdout.rstrip().endswith("PASS")
