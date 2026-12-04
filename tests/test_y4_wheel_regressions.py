"""回帰テスト for wheel-only CLI paths / wheel 専用 CLI 経路の回帰テスト。"""

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _load_packaged_rules():
    spec = importlib.util.spec_from_file_location("_packaged_gpu_tier_rules", ROOT / "gpu_tier_rules.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_packaged_gpu_tier_rules_assigns_from_packaged_roster():
    rules = _load_packaged_rules()
    rows = [{"name": "gaussian", "in_sort": "image", "out_sort": "image"},
            {"name": "scalar_op", "in_sort": "scalar", "out_sort": "feature"}]
    rules.assign(rows)
    assert rows[0]["gpu_tier"] == "suitable"
    assert rows[1]["gpu_tier"] == "partial"
    assert rules.check_roster({row["name"] for row in rows})


def test_parity_writes_to_current_directory_when_checkout_docs_are_absent(tmp_path, monkeypatch):
    import parity

    package_root = tmp_path / "site-packages"
    run_root = tmp_path / "run"
    run_root.mkdir()
    monkeypatch.setattr(parity, "HERE", str(package_root))
    monkeypatch.setattr(parity, "analyze", lambda: [])
    monkeypatch.chdir(run_root)
    monkeypatch.setattr(sys, "argv", ["parity.py"])

    assert parity.main() == 0
    assert (run_root / "PARITY_CROSSBACKEND.md").is_file()
    assert (run_root / "parity_crossbackend.json").is_file()
    assert not (package_root / "docs").exists()
    assert not (package_root / "data").exists()
