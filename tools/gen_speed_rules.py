# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Build the measured speed-condition ledger used by RAG and MCP.

実測済みの native gate と speed report の数値だけを読み、速度条件の台帳を決定的に作る。
The generator never benchmarks and never invents a missing worst-case value; an absent value stays
``null`` and the source report remains visible.  This is the contract and the limit of this file.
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
GPU_ACCEL = ROOT / "fullseye" / "data" / "GPU_ACCEL_USE.json"
GPU_AUTO = ROOT / "fullseye" / "data" / "gpu_auto_allow.json"
OUTPUT = ROOT / "fullseye" / "data" / "SPEED_RULES.json"


def _read(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def _numbers(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        yield float(value)
    elif isinstance(value, dict):
        for child in value.values():
            yield from _numbers(child)
    elif isinstance(value, list):
        for child in value:
            yield from _numbers(child)


def _parity_summary(rows: list[dict]) -> dict:
    ok = all(bool((row.get("parity") or {}).get("ok")) for row in rows)
    max_abs = max((x for row in rows for x in _numbers((row.get("parity") or {}).get("fields"))), default=0.0)
    if ok and max_abs == 0.0:
        kind = "exact"
    elif ok:
        kind = "signed tolerance"
    else:
        kind = "failed"
    return {"ok": ok, "kind": kind, "max_abs": max_abs, "failed_buckets": [
        bucket for bucket, row in ((r["bucket"], r) for r in rows)
        if not (row.get("parity") or {}).get("ok")
    ]}


def _gpu_for(name: str, accel: dict, auto: dict) -> dict:
    row = (accel.get("ops") or {}).get(name)
    if row:
        return {"available": True, "mode": row.get("use"), "ratio_single": row.get("ratio_single"),
                "ratio_resident": row.get("ratio_resident"), "source": "GPU_ACCEL_USE.json"}
    row = (auto.get("ops") or {}).get(name)
    if row:
        return {"available": True, "mode": "auto_allow", "family": row.get("family"),
                "ratio": row.get("ratio"), "source": "gpu_auto_allow.json"}
    return {"available": False}


def _native_rule(name: str, rows: dict, gate: dict, accel: dict, auto: dict) -> dict:
    measurements = [{"bucket": bucket, **value} for bucket, value in sorted(rows.items())]
    native = [r["bucket"] for r in measurements if r.get("decision") == "native"]
    python = [r["bucket"] for r in measurements if r.get("decision") != "native"]
    parity = _parity_summary(measurements)
    ratios = [float(r["ratio"]) for r in measurements]
    classification = "not_adopted" if not parity["ok"] else ("default_auto" if native else "explicit")
    if name.startswith("features_"):
        dtypes = ["float64", "synthetic scene dtype as measured"]
    else:
        dtypes = ["float64"]
    rule = {
        "id": "native-" + name,
        "operators": [name],
        "path": "fullseye[native] Rust core",
        "classification": classification,
        "conditions": {
            "size": {"native_buckets": native, "python_buckets": python},
            "dtype": dtypes,
            "shape": "2-D",
            "fill": "random float64 image; fill sweep not measured",
            "channels": 1,
            "threads": {"numerical": 1, "rayon": "default"},
            "native_package": "fullseye[native]",
        },
        "usable_when": "parity is true and the shape bucket is in native_buckets",
        "unusable_when": "the shape bucket is in python_buckets, parity is false, or fullseye[native] is unavailable",
        "fullseye[native]": True,
        "gpu": _gpu_for(name, accel, auto),
        "ratios": {"median": statistics.median(ratios), "worst": max(ratios),
                    "by_bucket": {r["bucket"]: r["ratio"] for r in measurements}},
        "parity": parity,
        "source_report": "REPORT_SPD6.md",
        "source_commit": "e387023e6c",
        "measured_at": gate["generated_at"],
    }
    rule["summary"] = _summary(rule)
    return rule


def _evidence_rule(entry: dict, accel: dict, auto: dict) -> dict:
    rule = dict(entry)
    rule["fullseye[native]"] = "fullseye[native]" in str(entry.get("conditions", {}).get("native_package", ""))
    if "baseline_us" in entry:
        rule["ratios"] = {"median": entry["optimized_us"] / entry["baseline_us"],
                          "worst": entry["optimized_us"] / entry["baseline_us"],
                          "by_measurement": {"baseline_to_optimized": entry["optimized_us"] / entry["baseline_us"]}}
    else:
        samples = [float(x) for x in entry.get("ratios", [])]
        rule["ratios"] = {"median": statistics.median(samples), "worst": max(samples),
                          "by_measurement": dict(zip(entry.get("conditions", {}).get("size", []), samples))}
    rule["gpu"] = _gpu_for(entry["operators"][0], accel, auto)
    rule["summary"] = _summary(rule)
    return rule


def _summary(rule: dict) -> dict:
    c = rule.get("conditions") or {}
    ratios = rule.get("ratios") or {}
    ratio_text = "median %.3fx, worst %.3fx" % (ratios.get("median", 0.0), ratios.get("worst", 0.0))
    if isinstance(c.get("size"), dict):
        sizes = ", ".join(c["size"].get("native_buckets") or []) or "no native bucket"
        fallback = ", ".join(c["size"].get("python_buckets") or []) or "none"
        condition_en = "%s native; Python fallback: %s" % (sizes, fallback)
        condition_ja = "%s は native、Python fallback: %s" % (sizes, fallback)
    else:
        condition_en = "size=%s, dtype=%s, shape=%s, fill=%s, channels=%s, threads=%s" % (
            c.get("size"), c.get("dtype"), c.get("shape"), c.get("fill"), c.get("channels"), c.get("threads"))
        condition_ja = "size=%s、dtype=%s、shape=%s、fill=%s、channels=%s、threads=%s" % (
            c.get("size"), c.get("dtype"), c.get("shape"), c.get("fill"), c.get("channels"), c.get("threads"))
    classification = rule.get("classification")
    native_text = "fullseye[native] " if rule.get("fullseye[native]") else ""
    native_text_ja = "fullseye[native] " if rule.get("fullseye[native]") else ""
    en = "%s: %s%s; %s; %s." % (classification, native_text, condition_en, ratio_text,
                               rule.get("rejection") or "parity=" + str((rule.get("parity") or {}).get("kind", "unknown")))
    ja = "%s: %s%s。%s。%s。" % (classification, native_text_ja, condition_ja, ratio_text,
                              rule.get("rejection") or "parity=" + str((rule.get("parity") or {}).get("kind", "unknown")))
    return {"en": en, "ja": ja}


def build() -> dict:
    """Read measured inputs and return the deterministic ledger / 実測入力から台帳を作る。"""
    gate = _read(AUTO_GATE)
    evidence = _read(EVIDENCE)
    accel = _read(GPU_ACCEL)
    auto = _read(GPU_AUTO)
    rules = [_native_rule(name, rows, gate, accel, auto)
             for name, rows in sorted((gate.get("operators") or {}).items())]
    rules.extend(_evidence_rule(entry, accel, auto) for entry in evidence.get("entries") or [])
    rules.sort(key=lambda rule: rule["id"])
    by_operator: dict[str, list[str]] = {}
    for rule in rules:
        for name in rule.get("operators") or ():
            by_operator.setdefault(name, []).append(rule["id"])
    for ids in by_operator.values():
        ids.sort()
    counts = {key: sum(rule.get("classification") == key for rule in rules)
              for key in ("default_auto", "explicit", "not_adopted")}
    return {"generated_by": "tools/gen_speed_rules.py", "schema_version": 1,
            "measured_date": evidence["measured_date"], "policy": gate["policy"],
            "counts": counts, "n_rules": len(rules), "rules": rules, "by_operator": by_operator}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check the committed ledger without writing it")
    args = parser.parse_args(argv)
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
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
