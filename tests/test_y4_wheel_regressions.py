"""回帰テスト for wheel-only CLI paths / wheel 専用 CLI 経路の回帰テスト。"""

import importlib.util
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
