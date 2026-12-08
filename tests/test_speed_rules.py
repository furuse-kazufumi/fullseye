"""Generated speed ledger gates / 生成速度台帳の門。"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return json.load(f)


def test_speed_ledger_matches_native_gate():
    ledger = _read("fullseye/data/SPEED_RULES.json")
    gate = _read("rust/fullseye_native/auto_gate.json")
    rules = {row["id"]: row for row in ledger["rules"]}
    assert ledger["n_rules"] == len(ledger["rules"])
    assert sum(ledger["counts"].values()) == ledger["n_rules"]
    for name, buckets in gate["operators"].items():
        row = rules["native-" + name]
        assert row["conditions"]["native_package"] == "fullseye[native]"
        by_bucket = row["ratios"]["by_bucket"]
        assert set(by_bucket) == set(buckets)
        assert set(row["conditions"]["size"]["native_buckets"]) == {
            bucket for bucket, value in buckets.items() if value["decision"] == "native"
        }
        assert row["parity"]["ok"] == all(value["parity"]["ok"] for value in buckets.values())
        for bucket, value in buckets.items():
            assert by_bucket[bucket] == value["ratio"]


def test_speed_evidence_keeps_report_values_and_rejections():
    ledger = _read("fullseye/data/SPEED_RULES.json")
    rows = {row["id"]: row for row in ledger["rules"]}
    assert rows["fusion-otsu-count-obj"]["ratios"]["by_measurement"] == {
        "256x256": 0.766, "1024x1024": 0.718
    }
    assert rows["fusion-gaussian-sobel-amp"]["classification"] == "not_adopted"
    assert rows["coarse-to-fine-ncc"]["parity"]["kind"] == "silent_wrong"
    assert rows["lazy-import-fullseye"]["ratios"]["by_measurement"]["baseline_to_optimized"] == 774299 / 1498212
