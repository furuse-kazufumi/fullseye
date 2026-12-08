"""Verified speed ledger gates / 検証済み速度台帳の門。"""

import json
import os


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as stream:
        return json.load(stream)


def test_speed_ledger_matches_vspd1_classifications_and_ratios():
    """All 32 rows reproduce VSPD1 / 32 行全てが VSPD1 を再現する。"""
    ledger = _read("fullseye/data/SPEED_RULES.json")
    verification = _read("docs/perf/VERIFY_VSPD1.json")
    rules = {row["id"]: row for row in ledger["rules"]}
    verified = {row["id"]: row for row in verification["rows"]}
    assert set(rules) == set(verified)
    assert ledger["n_rules"] == len(ledger["rules"]) == 32
    assert ledger["counts"] == verification["corrected_counts"] == {
        "default_auto": 2,
        "explicit": 18,
        "not_adopted": 12,
    }
    for row_id, source in verified.items():
        rule = rules[row_id]
        assert rule["classification"] == source["classification"]
        assert rule["ratios"]["orientation"] == "candidate/reference; lower is faster"
        assert rule["ratios"]["by_bucket"] == {
            name: values["median"] for name, values in source["ratio_buckets"].items()
        }
        assert rule["source_commit"] == (
            source["source_revisions"][-1] if source["source_revisions"] else "not recorded"
        )


def test_native_rules_match_the_runtime_gate_and_public_tophat_key():
    """Generated native conditions equal runtime decisions / native 条件が実行時と一致する。"""
    ledger = _read("fullseye/data/SPEED_RULES.json")
    gate = _read("rust/fullseye_native/auto_gate.json")
    rules = {row["id"]: row for row in ledger["rules"]}
    assert "tophat" in gate["operators"]
    assert "gray_tophat" not in gate["operators"]
    assert gate["default_auto_operators"] == ["median"]
    for name, buckets in gate["operators"].items():
        row = rules["native-" + name]
        assert row["conditions"]["native_package"] == "fullseye[native]"
        assert set(row["conditions"]["size"]["native_buckets"]) == {
            bucket for bucket, value in buckets.items() if value["decision"] == "native"
        }
    assert rules["native-median"]["classification"] == "default_auto"
    assert all(
        rules["native-" + name]["classification"] != "default_auto"
        for name in gate["operators"]
        if name != "median"
    )


def test_corrected_ratio_direction_and_missing_evidence_are_visible():
    """Reversed and missing evidence stays explicit / 逆向き比と欠落を明示する。"""
    ledger = _read("fullseye/data/SPEED_RULES.json")
    rows = {row["id"]: row for row in ledger["rules"]}

    assert rows["coarse-to-fine-ncc"]["ratios"]["by_bucket"]["threads1/robust_sweep"] == 0.9106993414507849
    assert rows["opencv-median"]["ratios"]["by_bucket"]["threads1/256x256/float64"] == 0.005643771113194293
    assert rows["rle-union2"]["classification"] == "not_adopted"
    assert rows["rle-union2"]["ratios"]["by_bucket"]["threads1/256x256"] == 8.487385567703154

    lazy = rows["lazy-import-fullseye"]
    assert lazy["classification"] == "default_auto"
    assert lazy["ratios"]["worst"] is None
    assert lazy["ratios"]["worst_status"] == "測れず"
    assert lazy["provenance"]["external_source"]["status"] == "測れず"
    assert rows["opencv-bilateral"]["provenance"]["external_source"]["status"] == "repo 外・未追跡の出典"
    assert "測れず" in rows["rle-area-center"]["provenance"]["external_source"]["status"]


def test_native_verified_source_commit_is_the_final_producer_commit():
    """VSPD1 corrected the stale native revision / 古い native revision を訂正する。"""
    ledger = _read("fullseye/data/SPEED_RULES.json")
    native = [row for row in ledger["rules"] if row["id"].startswith("native-")]
    assert native
    assert {row["source_commit"] for row in native} == {
        "b34ba827570e4ff9a228a46bd484326ef893508c"
    }
