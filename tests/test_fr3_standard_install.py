"""FR3 regression gates for a standard install without OpenCV / OpenCV 無しの標準導入門。"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _env(*, block_cv2: Path | None = None, ci: bool = False) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items()
           if k not in {"PYTHONPATH", "PYTHONHOME", "FULLSEYE_CACHE_DIR"}}
    paths = [str(ROOT)]
    if block_cv2 is not None:
        paths.insert(0, str(block_cv2))
    env.update({
        "PYTHONPATH": os.pathsep.join(paths),
        "PYTHONUTF8": "1",
        "FULLSEYE_NO_SHORTCUTS": "1",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMBA_NUM_THREADS": "1",
    })
    if ci:
        env["CI"] = "1"
    return env


def _write_backend_blocker(path: Path, names=("cv2", "torch", "kornia")) -> None:
    """Make imports fail normally without poisoning ``sys.modules`` / module import を塞ぐ。"""
    path.joinpath("sitecustomize.py").write_text(
        "import importlib.abc\n"
        "import importlib.machinery\n"
        "import sys\n"
        "\n"
        "_NAMES = " + repr(tuple(names)) + "\n"
        "\n"
        "class _BlockedLoader(importlib.abc.Loader):\n"
        "    def create_module(self, spec):\n"
        "        raise ImportError('optional backend blocked: ' + spec.name)\n"
        "    def exec_module(self, module):\n"
        "        raise ImportError('optional backend blocked: ' + module.__name__)\n"
        "\n"
        "class _BlockedBackends(importlib.abc.MetaPathFinder):\n"
        "    def find_spec(self, fullname, path=None, target=None):\n"
        "        if fullname.split('.', 1)[0] in _NAMES:\n"
        "            return importlib.machinery.ModuleSpec(fullname, _BlockedLoader())\n"
        "        return None\n"
        "\n"
        "sys.meta_path.insert(0, _BlockedBackends())\n",
        encoding="utf-8",
    )


def test_missing_cv2_keeps_registry_but_filters_evolution_candidates(tmp_path):
    """An unavailable backend remains name-addressable but cannot enter decoding."""
    code = """
import sys
sys.modules["cv2"] = None
import ops
assert any(op.name == "projective_trans_image" for op in ops.REGISTRY)
assert not any(op.name == "projective_trans_image" for op in ops._candidates("image"))
assert ops.op_available("projective_trans_image") is False
assert any(op.name == "median" for op in ops._candidates("image"))
"""
    run = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=_env(),
                         capture_output=True, text=True, check=False, timeout=120)
    assert run.returncode == 0, run.stderr


def test_public_examples_finish_without_cv2(tmp_path):
    """The two documented runnable examples finish in the no-OpenCV child."""
    _write_backend_blocker(tmp_path, ("cv2",))
    for script in ("find_ops_by_meaning.py", "quickstart.py"):
        run = subprocess.run(
            [sys.executable, str(ROOT / "examples" / script)],
            cwd=ROOT, env=_env(block_cv2=tmp_path, ci=True),
            capture_output=True, text=True, check=False, timeout=300,
        )
        assert run.returncode == 0, "%s\n%s" % (script, run.stdout + run.stderr)
        assert "traceback" not in (run.stdout + run.stderr).lower()


def test_quickstart_three_seeds_without_optional_backends(tmp_path):
    """CI quickstart survives optional-backend misses for three seeds."""
    _write_backend_blocker(tmp_path)
    for seed in (0, 1, 2):
        env = _env(block_cv2=tmp_path, ci=True)
        env["FULLSEYE_QUICKSTART_SEED"] = str(seed)
        run = subprocess.run(
            [sys.executable, str(ROOT / "examples" / "quickstart.py")],
            cwd=ROOT, env=env, capture_output=True, text=True, check=False, timeout=300,
        )
        output = run.stdout + run.stderr
        assert run.returncode == 0, "seed %d\n%s" % (seed, output)
        assert "traceback" not in output.lower()


def test_real_input_optional_backend_probe_hits_evolution_fail_soft_path(tmp_path):
    """A real contour reaches convexity_xld and proves the individual floor is active."""
    _write_backend_blocker(tmp_path)
    code = """
import numpy as np
import ops
import problems

prob = problems.PROBLEMS["count"]
genome = ops.genome_for_names([
    {"op": "edges_sub_pix", "a": 0.2, "b": 0.0},
    {"op": "convexity_xld", "a": 0.0, "b": 0.0},
], prob.in_sort)
assert genome is not None
score = prob.score(genome, prob.make(1, 64, 0))
assert score == -np.inf, score
notice = ops.runtime_unavailable_summary()
assert notice is not None
assert "unavailable at runtime" in notice
assert "skipped" not in notice
print(notice)
"""
    run = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                         env=_env(block_cv2=tmp_path), capture_output=True,
                         text=True, check=False, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr


def test_rag_cli_rejects_nonpositive_k_without_traceback():
    """CLI validation turns API range errors into argparse exit 2 messages."""
    for value in ("0", "-1"):
        run = subprocess.run(
            [sys.executable, "-m", "fullseye.rag_setup", "search", "edge", "-k", value],
            cwd=ROOT, env=_env(), capture_output=True, text=True, check=False, timeout=120,
        )
        output = run.stdout + run.stderr
        assert run.returncode == 2
        assert "-k must be greater than or equal to 1" in output
        assert "traceback" not in output.lower()


def test_setup_dry_run_does_not_write_backend_probe_cache(tmp_path):
    """Dry-run may inspect dependencies, but creates no files in its isolated home."""
    env = _env()
    env.update({
        "USERPROFILE": str(tmp_path),
        "HOME": str(tmp_path),
        "APPDATA": str(tmp_path / "AppData"),
        "LOCALAPPDATA": str(tmp_path / "LocalAppData"),
        "FULLSEYE_CACHE_DIR": str(tmp_path / "cache"),
        "FULLSEYE_LEDGER": str(tmp_path / "ledger.json"),
        "FULLSEYE_TEST_ISOLATION": "1",
    })
    run = subprocess.run(
        [sys.executable, "-m", "fullseye", "setup", "--dry-run", "--lang", "en"],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False, timeout=120,
    )
    assert run.returncode == 0, run.stderr
    assert "nothing was changed" in run.stdout
    assert not list(tmp_path.rglob("*")), run.stdout


def test_install_guides_use_live_version_and_operator_commands():
    """All seven INSTALL translations avoid release-stale version/count literals."""
    paths = sorted(path for path in ROOT.glob("docs/INSTALL*.md")
                   if path.name != "INSTALLATION.md")
    assert len(paths) == 7
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert "0.1.0" not in text
        assert "860" not in text
        assert "fullseye.version()" in text and "op_names()" in text
