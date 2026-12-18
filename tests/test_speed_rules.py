"""Verified speed ledger gates / 検証済み速度台帳の門。"""

import hashlib
import json
import os
from pathlib import Path


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_PATH = Path(ROOT)


def _sha256_lf(data):
    """Hash canonical LF bytes / LF 正規化した bytes を hash する。"""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as stream:
        return json.load(stream)


def test_speed_ledger_matches_vspd1_classifications_and_ratios():
    """All 32 classifications and non-native ratios reproduce VSPD1 / 分類を再現する。"""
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
        if row_id.startswith("native-"):
            continue
        expected_ratios = {
            name: values["median"] for name, values in source["ratio_buckets"].items()
        }
        assert rule["ratios"]["by_bucket"] == expected_ratios
        expected_commit = (
            source["source_revisions"][-1] if source["source_revisions"] else "not recorded"
        )
        assert rule["source_commit"] == expected_commit


def test_native_rules_match_the_runtime_gate_and_public_tophat_key():
    """Generated native conditions equal runtime decisions / native 条件が実行時と一致する。"""
    ledger = _read("fullseye/data/SPEED_RULES.json")
    gate = _read("rust/fullseye_native/auto_gate.json")
    all_default = _read("docs/perf/native_all_default.json")
    rules = {row["id"]: row for row in ledger["rules"]}
    assert "tophat" in gate["operators"]
    assert "gray_tophat" not in gate["operators"]
    assert gate["default_auto_operators"] == ["median"]
    assert gate["profile_id"] == "numerical_1_rayon_1"
    assert set(gate["policy"]["thread_profile"].values()) == {1}
    assert all_default["profile_id"] == "all_default"
    assert set(all_default["policy"]["thread_profile"].values()) == {"default"}
    assert ledger["policy"]["decisive_thread_profile"] == (
        "OMP/MKL/NUMBA/OPENBLAS/Rayon=1"
    )
    assert ledger["policy"]["also_measured"] == (
        "OMP/MKL/NUMBA/OPENBLAS/Rayon unset/default"
    )
    assert ledger["native_measurement"]["sha256_kind"] == "git-blob-lf"
    assert ledger["native_measurement"]["rayon1_sha256"] == _sha256_lf(
        (ROOT_PATH / ledger["native_measurement"]["rayon1_source"]).read_bytes()
    )
    assert ledger["native_measurement"]["all_default_sha256"] == _sha256_lf(
        (ROOT_PATH / ledger["native_measurement"]["all_default_source"]).read_bytes()
    )
    for name, buckets in gate["operators"].items():
        row = rules["native-" + name]
        assert row["available_in_release"] is False
        assert "Fullseye 1.3.0 ships without the Rust/C core" in row["summary"]["en"]
        assert row["conditions"]["threads"] == {
            "decisive": {"numerical_libraries": 1, "rayon": 1},
            "comparison": {"numerical_libraries": "default", "rayon": "default"},
        }
        assert set(row["conditions"]["size"]["native_buckets"]) == {
            bucket for bucket, value in buckets.items() if value["decision"] == "native"
        }
        for profile, source in (
            ("numerical1_rayon1", gate),
            ("all_default", all_default),
        ):
            for bucket in ("256x256", "1024x1024"):
                measured = source["operators"][name][bucket]
                key = f"{profile}/{bucket}"
                assert row["ratios"]["by_bucket"][key] == measured["ratio"]
                assert row["ratios"]["bucket_details"][key]["best"] == (
                    measured["ratio_range"]["min"]
                )
                assert row["ratios"]["bucket_details"][key]["worst"] == (
                    measured["ratio_range"]["max"]
                )
    assert rules["native-median"]["classification"] == "default_auto"
    operator_names = list(gate["operators"])
    assert operator_names
    assert all(
        rules["native-" + name]["classification"] != "default_auto"
        for name in operator_names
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


def test_native_source_commit_is_the_corrected_producer_commit():
    """Native rows cite the corrected producer / 訂正 producer の revision を指す。"""
    ledger = _read("fullseye/data/SPEED_RULES.json")
    gate = _read("rust/fullseye_native/auto_gate.json")
    native = [row for row in ledger["rules"] if row["id"].startswith("native-")]
    assert native
    assert {row["source_commit"] for row in native} == {gate["source_commit"]}


def test_every_speed_source_artifact_has_verifiable_provenance():
    """Repo artifacts exist and external ones retain hashes / 出典を fail-closed で調べる。"""
    ledger = _read("fullseye/data/SPEED_RULES.json")
    serialized = json.dumps(ledger, ensure_ascii=False)
    assert "…14322 tokens truncated…" not in serialized
    assert "C:\\" not in serialized
    assert "C:/" not in serialized

    ledger_rules = ledger["rules"]
    assert ledger_rules
    for rule in ledger_rules:
        artifacts = rule["provenance"]["source_artifacts"]
        assert artifacts, rule["id"]
        for artifact in artifacts:
            assert len(artifact["sha256"]) == 64
            if artifact["scope"] == "repository":
                path = ROOT_PATH / artifact["path"]
                assert path.is_file(), (rule["id"], artifact["path"])
                assert artifact["sha256_kind"] == "git-blob-lf"
                data_lf = path.read_bytes().replace(b"\r\n", b"\n")
                assert _sha256_lf(data_lf) == artifact["sha256"]
                assert _sha256_lf(data_lf.replace(b"\n", b"\r\n")) == artifact["sha256"]
            else:
                assert artifact["scope"] == "external"
                assert "sha256_kind" not in artifact
                assert "path" not in artifact
                assert artifact["artifact"]
                assert artifact["status"] == "repo 外・VSPD1 検証時の hash"

    rules = {row["id"]: row for row in ledger["rules"]}
    fusion_names = {
        artifact.get("artifact", artifact.get("path"))
        for artifact in rules["fusion-scale-gamma-invert"]["provenance"]["source_artifacts"]
    }
    assert "bench_fused.py" in fusion_names
    assert "benchmarks.json" in fusion_names
    assert "rle_bench.py" not in fusion_names
    assert "SPD9" not in json.dumps(
        rules["fusion-scale-gamma-invert"]["provenance"], ensure_ascii=False
    )
