# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Build the verified speed-condition ledger used by RAG and MCP.

The generator never benchmarks. VSPD1 supplies every classification and
candidate/reference ratio; the local auto gate supplies only the buckets that
the runtime can actually select. Missing raw evidence remains ``null`` or
``測れず`` and its external location stays in provenance.
この生成器は測定しない。分類と候補/基準比は全て VSPD1 から読み、実行時に選べる
bucket だけを local auto gate から読む。無い生データは ``null`` / ``測れず`` のまま
出典の場所を provenance に残す。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTO_GATE = ROOT / "rust" / "fullseye_native" / "auto_gate.json"
EVIDENCE = ROOT / "docs" / "perf" / "speed_rules_evidence.json"
VERIFICATION = ROOT / "docs" / "perf" / "VERIFY_VSPD1.json"
GPU_ACCEL = ROOT / "fullseye" / "data" / "GPU_ACCEL_USE.json"
GPU_AUTO = ROOT / "fullseye" / "data" / "gpu_auto_allow.json"
OUTPUT = ROOT / "fullseye" / "data" / "SPEED_RULES.json"


def _read(path: Path) -> dict:
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def _gpu_for(name: str, accel: dict, auto: dict) -> dict:
    """Return recorded GPU metadata / 記録済みの GPU metadata を返す。"""
    row = (accel.get("ops") or {}).get(name)
    if row:
        return {
            "available": True,
            "mode": row.get("use"),
            "ratio_single": row.get("ratio_single"),
            "ratio_resident": row.get("ratio_resident"),
            "source": "GPU_ACCEL_USE.json",
        }
    row = (auto.get("ops") or {}).get(name)
    if row:
        return {
            "available": True,
            "mode": "auto_allow",
            "family": row.get("family"),
            "ratio": row.get("ratio"),
            "source": "gpu_auto_allow.json",
        }
    return {"available": False}


def _decisive_ratios(verified: dict) -> dict:
    """Normalize verified buckets without changing values / 検証値を変えずに整形する。"""
    buckets = verified["ratio_buckets"]
    decisive_names = [name for name in buckets if name.startswith("threads1/")]
    if not decisive_names:
        decisive_names = list(buckets)
    medians = [float(buckets[name]["median"]) for name in decisive_names]
    worst_values = [
        float(buckets[name]["worst"])
        for name in decisive_names
        if buckets[name].get("worst") is not None
    ]
    missing_worst = [name for name in decisive_names if buckets[name].get("worst") is None]
    return {
        "orientation": "candidate/reference; lower is faster",
        "median": float(statistics.median(medians)),
        "worst": max(worst_values) if worst_values else None,
        "worst_status": "測れず" if missing_worst else None,
        "by_bucket": {name: float(value["median"]) for name, value in buckets.items()},
        "bucket_details": buckets,
        "decisive_buckets": decisive_names,
    }


def _source_commit(verified: dict) -> str:
    """Keep the verified producer revision / 検証済み producer revision を残す。"""
    revisions = verified.get("source_revisions") or []
    return str(revisions[-1]) if revisions else "not recorded"


def _summary(rule: dict) -> dict:
    """Build bilingual summaries from verified values / 検証値から日英要約を作る。"""
    conditions = rule.get("conditions") or {}
    ratios = rule["ratios"]
    if ratios.get("worst") is None:
        ratio_en = "median %.3fx, worst not measured" % ratios["median"]
        ratio_ja = "中央値 %.3fx、最悪値は測れず" % ratios["median"]
    else:
        ratio_en = "median %.3fx, worst %.3fx" % (ratios["median"], ratios["worst"])
        ratio_ja = "中央値 %.3fx、最悪 %.3fx" % (ratios["median"], ratios["worst"])
    if isinstance(conditions.get("size"), dict):
        native = ", ".join(conditions["size"].get("native_buckets") or []) or "none"
        fallback = ", ".join(conditions["size"].get("python_buckets") or []) or "none"
        condition_en = f"automatic native buckets: {native}; Python/explicit buckets: {fallback}"
        condition_ja = f"自動 native bucket: {native}、Python/明示 bucket: {fallback}"
    else:
        condition_en = "size=%s, dtype=%s, threads=%s" % (
            conditions.get("size"), conditions.get("dtype"), conditions.get("threads")
        )
        condition_ja = "size=%s、dtype=%s、threads=%s" % (
            conditions.get("size"), conditions.get("dtype"), conditions.get("threads")
        )
    classification = rule["classification"]
    reason = rule.get("classification_reason") or "verified by VSPD1"
    return {
        "en": f"{classification}: {condition_en}; {ratio_en}; {reason}.",
        "ja": f"{classification}: {condition_ja}。{ratio_ja}。{reason}。",
    }


def _provenance(verified: dict, external_sources: dict) -> dict:
    """Preserve external and missing evidence / repo 外と欠落した根拠を残す。"""
    row_id = verified["id"]
    external = None
    if row_id.startswith("opencv-"):
        external = external_sources.get("SPD4")
    elif row_id == "lazy-import-fullseye":
        external = external_sources.get("SPD8")
    elif row_id.startswith("rle-"):
        external = external_sources.get("SPD9")
    return {
        "verification": "VSPD1",
        "verified_id": verified.get("verified_id", row_id),
        "source_artifacts": verified.get("source_artifacts") or [],
        "source_revisions": verified.get("source_revisions") or [],
        "issues": verified.get("provenance_issues") or [],
        "external_source": external,
    }


def _native_rule(name: str, rows: dict, verified: dict, gate: dict,
                 accel: dict, auto: dict, external_sources: dict,
                 verified_at: str) -> dict:
    """Build one native rule from VSPD1 / VSPD1 から native rule を作る。"""
    measurements = [{"bucket": bucket, **value} for bucket, value in sorted(rows.items())]
    native_buckets = [row["bucket"] for row in measurements if row.get("decision") == "native"]
    python_buckets = [row["bucket"] for row in measurements if row.get("decision") != "native"]
    if name.startswith("features_"):
        dtypes = ["float64", "synthetic scene dtype as measured"]
    else:
        dtypes = ["float64"]
    classification = verified["classification"]
    rule = {
        "id": "native-" + name,
        "operators": [name],
        "path": "fullseye[native] Rust core",
        "classification": classification,
        "classification_reason": verified.get("classification_reason"),
        "conditions": {
            "size": {"native_buckets": native_buckets, "python_buckets": python_buckets},
            "dtype": dtypes,
            "shape": "2-D",
            "fill": "VSPD1 deterministic input; fill sweep not measured",
            "channels": 1,
            "threads": {"numerical": 1, "rayon": "default"},
            "native_package": "fullseye[native]",
        },
        "usable_when": (
            "automatic only in native_buckets"
            if classification == "default_auto"
            else "explicit FULLSEYE_*_BACKEND=native or *_fast request only"
        ),
        "unusable_when": "automatic selection is not verified, or fullseye[native] is unavailable",
        "fullseye[native]": True,
        "gpu": _gpu_for(name, accel, auto),
        "ratios": _decisive_ratios(verified),
        "parity": verified["parity"],
        "source_report": verified.get("source_report"),
        "source_commit": _source_commit(verified),
        "measured_at": verified_at,
        "runtime_gate_measured_at": gate["generated_at"],
        "provenance": _provenance(verified, external_sources),
    }
    rule["summary"] = _summary(rule)
    return rule


def _evidence_rule(entry: dict, verified: dict, accel: dict, auto: dict,
                   external_sources: dict, measured_at: str) -> dict:
    """Correct a report-derived rule with VSPD1 / report 由来 rule を VSPD1 で直す。"""
    rule = dict(entry)
    rule.update({
        "id": verified["id"],
        "operators": verified["operators"],
        "classification": verified["classification"],
        "classification_reason": verified.get("classification_reason"),
        "ratios": _decisive_ratios(verified),
        "parity": verified["parity"],
        "source_report": verified.get("source_report"),
        "source_commit": _source_commit(verified),
        "measured_at": measured_at,
        "provenance": _provenance(verified, external_sources),
    })
    rule["fullseye[native]"] = "fullseye[native]" in str(
        rule.get("conditions", {}).get("native_package", "")
    )
    rule["gpu"] = _gpu_for(rule["operators"][0], accel, auto)
    rule["summary"] = _summary(rule)
    return rule


def build() -> dict:
    """Read verified inputs and build the deterministic ledger / 検証入力から台帳を作る。"""
    gate = _read(AUTO_GATE)
    evidence = _read(EVIDENCE)
    verification = _read(VERIFICATION)
    accel = _read(GPU_ACCEL)
    auto = _read(GPU_AUTO)
    verified_by_id = {row["id"]: row for row in verification["rows"]}
    evidence_by_id = {row["id"]: row for row in evidence.get("entries") or []}
    native_ids = {"native-" + name for name in (gate.get("operators") or {})}
    expected_ids = native_ids | set(evidence_by_id)
    if set(verified_by_id) != expected_ids:
        missing = sorted(expected_ids - set(verified_by_id))
        extra = sorted(set(verified_by_id) - expected_ids)
        raise RuntimeError(f"VSPD1 rows do not match generator inputs; missing={missing}, extra={extra}")

    external_sources = verification.get("external_sources") or {}
    rules = [
        _native_rule(
            name,
            rows,
            verified_by_id["native-" + name],
            gate,
            accel,
            auto,
            external_sources,
            verification["generated_at_utc"],
        )
        for name, rows in sorted((gate.get("operators") or {}).items())
    ]
    rules.extend(
        _evidence_rule(
            entry,
            verified_by_id[row_id],
            accel,
            auto,
            external_sources,
            verification["generated_at_utc"],
        )
        for row_id, entry in evidence_by_id.items()
    )
    rules.sort(key=lambda rule: rule["id"])
    by_operator: dict[str, list[str]] = {}
    for rule in rules:
        for name in rule.get("operators") or ():
            by_operator.setdefault(name, []).append(rule["id"])
    for ids in by_operator.values():
        ids.sort()
    counts = {
        key: sum(rule.get("classification") == key for rule in rules)
        for key in ("default_auto", "explicit", "not_adopted")
    }
    if counts != verification["corrected_counts"]:
        raise RuntimeError(f"VSPD1 classification counts differ: {counts}")
    if not all(
        value["orientation"] == "candidate/reference; lower is faster"
        and math.isfinite(float(value["median"]))
        for value in (rule["ratios"] for rule in rules)
    ):
        raise RuntimeError("a verified ratio is missing or has the wrong orientation")
    return {
        "generated_by": "tools/gen_speed_rules.py",
        "schema_version": 2,
        "measured_date": evidence["measured_date"],
        "verification": {
            "id": verification["verification"],
            "source": "docs/perf/VERIFY_VSPD1.json",
            "source_sha256": verification["source_sha256"],
        },
        "policy": verification["policy"],
        "auto_gate_policy": gate["policy"],
        "counts": counts,
        "n_rules": len(rules),
        "rules": rules,
        "by_operator": by_operator,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check the committed ledger without writing it")
    args = parser.parse_args(argv)
    text = json.dumps(build(), ensure_ascii=False, indent=1, allow_nan=False) + "\n"
    current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else None
    if args.check:
        if current != text:
            print("fullseye/data/SPEED_RULES.json is out of date")
            return 1
        return 0
    OUTPUT.write_text(text, encoding="utf-8")
    print(json.dumps({"output": str(OUTPUT), "rules": json.loads(text)["n_rules"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
