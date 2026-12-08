# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Build the verified speed-condition ledger used by RAG and MCP.

The generator never benchmarks. VSPD1 supplies classifications and non-native
ratios; the corrected SPD6i gate supplies native Rayon=1 and all-default ratios
plus the buckets that runtime can select. Missing raw evidence remains ``null``
or ``測れず`` and external evidence is published by name and verification hash.
この生成器は測定しない。分類と non-native 比は VSPD1、native の Rayon=1 と全既定の比、
実行時に選べる bucket は SPD6i の訂正実測から読む。無い生データは ``null`` / ``測れず``
のままにし、repo 外の根拠は名前と検証時の hash だけを provenance に残す。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import statistics
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parent.parent
AUTO_GATE = ROOT / "rust" / "fullseye_native" / "auto_gate.json"
ALL_DEFAULT = ROOT / "docs" / "perf" / "native_all_default.json"
EVIDENCE = ROOT / "docs" / "perf" / "speed_rules_evidence.json"
VERIFICATION = ROOT / "docs" / "perf" / "VERIFY_VSPD1.json"
GPU_ACCEL = ROOT / "fullseye" / "data" / "GPU_ACCEL_USE.json"
GPU_AUTO = ROOT / "fullseye" / "data" / "gpu_auto_allow.json"
OUTPUT = ROOT / "fullseye" / "data" / "SPEED_RULES.json"


def _read(path: Path) -> dict:
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def _sha256_lf(path: Path) -> str:
    """Hash canonical LF blob bytes / LF 正規化した blob bytes を hash する。"""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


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


def _published_artifacts(artifacts: list[dict]) -> list[dict]:
    """Publish repo paths or external hashes, never local paths / local path を除く。"""
    published = []
    seen = set()
    for artifact in artifacts:
        source_path = str(artifact.get("path") or "")
        role = artifact.get("role")
        if not source_path or not role:
            raise RuntimeError("source artifact lacks a path or role")
        normalized = source_path.replace("\\", "/")
        marker = "/tree_fs130/"
        if not Path(source_path).is_absolute() and (ROOT / source_path).is_file():
            relative = Path(source_path).as_posix()
            target = ROOT / relative
        elif marker in normalized:
            relative = normalized.split(marker, 1)[1]
            target = ROOT / relative
        else:
            target = None
        if target is not None:
            if not target.is_file():
                raise RuntimeError(f"repository source artifact is missing: {relative}")
            row = {
                "scope": "repository",
                "path": relative,
                "role": role,
                "sha256": _sha256_lf(target),
                "sha256_kind": "git-blob-lf",
            }
        else:
            name = PureWindowsPath(source_path).name
            sha256 = artifact.get("sha256")
            if not name or not isinstance(sha256, str) or len(sha256) != 64:
                raise RuntimeError("external source artifact lacks a name or SHA-256")
            row = {
                "scope": "external",
                "artifact": name,
                "role": role,
                "sha256": sha256,
                "status": "repo 外・VSPD1 検証時の hash",
            }
        key = tuple(sorted(row.items()))
        if key not in seen:
            seen.add(key)
            published.append(row)
    return published


def _external_source(row_id: str, external_sources: dict) -> dict | None:
    """Keep external status without publishing machine paths / local path を除く。"""
    if row_id.startswith("opencv-"):
        source = external_sources.get("SPD4") or {}
        return {
            "status": source.get("status"),
            "source_revision": source.get("source_revision"),
        }
    elif row_id == "lazy-import-fullseye":
        source = external_sources.get("SPD8") or {}
        return {"status": source.get("status"), "reason": source.get("reason")}
    elif row_id.startswith("rle-"):
        source = external_sources.get("SPD9") or {}
        return {"status": source.get("status")}
    return None


def _provenance(verified: dict, external_sources: dict, *,
                artifacts: list[dict] | None = None,
                verification: str = "VSPD1",
                source_revisions: list[str] | None = None,
                issues: list[str] | None = None) -> dict:
    """Preserve external and missing evidence / repo 外と欠落した根拠を残す。"""
    row_id = verified["id"]
    return {
        "verification": verification,
        "verified_id": verified.get("verified_id", row_id),
        "source_artifacts": _published_artifacts(
            artifacts if artifacts is not None else verified.get("source_artifacts") or []
        ),
        "source_revisions": (
            source_revisions
            if source_revisions is not None
            else verified.get("source_revisions") or []
        ),
        "issues": issues if issues is not None else verified.get("provenance_issues") or [],
        "external_source": _external_source(row_id, external_sources),
    }


def _native_artifacts() -> list[dict]:
    """Point native provenance at the corrected producer / 訂正版 producer を指す。"""
    return [
        {
            "path": "rust/fullseye_native/bench_auto_gate.py",
            "role": "source benchmark script",
        },
        {
            "path": "rust/fullseye_native/auto_gate.json",
            "role": "Rayon=1 raw result and runtime gate",
        },
        {
            "path": "docs/perf/native_all_default.json",
            "role": "all-default representative raw result",
        },
    ]


def _native_ratios(name: str, gate: dict, all_default: dict) -> dict:
    """Build explicitly profiled native ratios / thread 条件つきの比を作る。"""
    profiles = (
        ("numerical1_rayon1", gate),
        ("all_default", all_default),
    )
    details = {}
    for profile_name, source in profiles:
        for bucket in ("256x256", "1024x1024"):
            row = source["operators"][name][bucket]
            ratio_range = row["ratio_range"]
            details[f"{profile_name}/{bucket}"] = {
                "median": float(row["ratio"]),
                "worst": float(ratio_range["max"]),
                "best": float(ratio_range["min"]),
                "rounds": int(row["python"]["n"]),
                "thread_profile": source["policy"]["thread_profile"],
            }
    decisive = ["numerical1_rayon1/256x256", "numerical1_rayon1/1024x1024"]
    decisive_rows = [details[key] for key in decisive]
    return {
        "orientation": "candidate/reference; lower is faster",
        "median": float(statistics.median(row["median"] for row in decisive_rows)),
        "worst": max(row["worst"] for row in decisive_rows),
        "worst_status": None,
        "by_bucket": {key: row["median"] for key, row in details.items()},
        "bucket_details": details,
        "decisive_buckets": decisive,
    }


def _native_rule(name: str, rows: dict, verified: dict, gate: dict,
                  all_default: dict,
                  accel: dict, auto: dict, external_sources: dict) -> dict:
    """Build one native rule from corrected measurements / 訂正実測から作る。"""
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
        "classification_reason": (
            "classification retained after SPD6i remeasurement under numerical-library=1 "
            "and Rayon=1; automatic selection still requires bit equality and ratio < 0.9 "
            "at both representative sizes"
        ),
        "conditions": {
            "size": {"native_buckets": native_buckets, "python_buckets": python_buckets},
            "dtype": dtypes,
            "shape": "2-D",
            "fill": "SPD6i deterministic input; fill sweep not measured",
            "channels": 1,
            "threads": {
                "decisive": {"numerical_libraries": 1, "rayon": 1},
                "comparison": {"numerical_libraries": "default", "rayon": "default"},
            },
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
        "ratios": _native_ratios(name, gate, all_default),
        "parity": {
            "ok": all(
                rows[bucket]["parity"]["ok"] for bucket in ("256x256", "1024x1024")
            ),
            "strict_exact": all(
                rows[bucket]["parity"]["strict_exact"]
                for bucket in ("256x256", "1024x1024")
            ),
            "within_tolerance": all(
                rows[bucket]["parity"]["within_tolerance"]
                for bucket in ("256x256", "1024x1024")
            ),
            "representative_buckets": {
                bucket: rows[bucket]["parity"] for bucket in ("256x256", "1024x1024")
            },
        },
        "source_report": "rust/fullseye_native/auto_gate.json",
        "source_commit": gate["source_commit"],
        "measured_at": gate["generated_at"],
        "runtime_gate_measured_at": gate["generated_at"],
        "provenance": _provenance(
            verified,
            external_sources,
            artifacts=_native_artifacts(),
            verification="SPD6i correction after VSPD2",
            source_revisions=[gate["source_commit"]],
            issues=[
                "VSPD2 found that the earlier producer left Rayon at its default worker count; "
                "SPD6i pins Rayon and every numerical library to one thread for the decisive gate"
            ],
        ),
    }
    rule["summary"] = _summary(rule)
    return rule


def _evidence_rule(entry: dict, verified: dict, accel: dict, auto: dict,
                   external_sources: dict, measured_at: str,
                   artifact_source: dict | None = None) -> dict:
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
        "provenance": _provenance(
            verified,
            external_sources,
            artifacts=(artifact_source or verified).get("source_artifacts") or [],
            issues=[] if artifact_source is not None else None,
        ),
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
    all_default = _read(ALL_DEFAULT)
    evidence = _read(EVIDENCE)
    verification = _read(VERIFICATION)
    accel = _read(GPU_ACCEL)
    auto = _read(GPU_AUTO)
    verified_by_id = {row["id"]: row for row in verification["rows"]}
    evidence_by_id = {row["id"]: row for row in evidence.get("entries") or []}
    expected_single = {
        "OMP_NUM_THREADS": 1,
        "MKL_NUM_THREADS": 1,
        "NUMBA_NUM_THREADS": 1,
        "OPENBLAS_NUM_THREADS": 1,
        "RAYON_NUM_THREADS": 1,
    }
    expected_default = {name: "default" for name in expected_single}
    if gate.get("profile_id") != "numerical_1_rayon_1" or (
        gate.get("policy") or {}
    ).get("thread_profile") != expected_single:
        raise RuntimeError("auto_gate.json is not the numerical-library=1/Rayon=1 profile")
    if all_default.get("profile_id") != "all_default" or (
        all_default.get("policy") or {}
    ).get("thread_profile") != expected_default:
        raise RuntimeError("native_all_default.json is not the all-default profile")
    if gate.get("source_commit") != all_default.get("source_commit"):
        raise RuntimeError("native measurement profiles use different producer revisions")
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
            all_default,
            accel,
            auto,
            external_sources,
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
            artifact_source=(
                verified_by_id["fusion-gaussian-otsu"]
                if row_id == "fusion-scale-gamma-invert"
                else None
            ),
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
        "native_measurement": {
            "producer_commit": gate["source_commit"],
            "decisive_profile": "numerical1_rayon1",
            "comparison_profile": "all_default",
            "sha256_kind": "git-blob-lf",
            "rayon1_source": "rust/fullseye_native/auto_gate.json",
            "rayon1_sha256": _sha256_lf(AUTO_GATE),
            "all_default_source": "docs/perf/native_all_default.json",
            "all_default_sha256": _sha256_lf(ALL_DEFAULT),
        },
        "policy": {
            **verification["policy"],
            "decisive_thread_profile": "OMP/MKL/NUMBA/OPENBLAS/Rayon=1",
            "also_measured": "OMP/MKL/NUMBA/OPENBLAS/Rayon unset/default",
        },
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
