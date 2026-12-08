"""Measured native speed gates / 実測した native 速度ゲート。

The JSON ledger is the only source of truth for automatic backend selection.
Missing or malformed data deliberately means Python, so an incomplete release
cannot silently select a measured-unknown native path.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any


LEDGER_PATH = Path(__file__).resolve().parent / "rust" / "fullseye_native" / "auto_gate.json"
SCHEMA_VERSION = 1
NATIVE_RATIO_LIMIT = 0.9
REPRESENTATIVE_BUCKETS = ("256x256", "1024x1024")
BUCKET_SPECS = (
    ("64x64", 64, 64),
    ("128x128", 128, 128),
    ("256x256", 256, 256),
    ("512x512", 512, 512),
    ("1024x1024", 1024, 1024),
    ("2048x2048", 2048, 2048),
    ("64x4096", 64, 4096),
    ("4096x64", 4096, 64),
    ("4096x4096", 4096, 4096),
)
_SQUARE_SIDES = tuple(spec[1] for spec in BUCKET_SPECS[:6])


def bucket_for_shape(shape: tuple[int, int] | list[int]) -> str:
    """Map a 2-D image shape to the measured bucket / 2-D 画像を測定区分へ写す。

    Square buckets use geometric midpoints of pixel area.  Aspect ratios of
    eight or more use the orientation-specific elongated bucket.  The same
    function is used by benchmark code and runtime routing.
    """
    if len(shape) != 2:
        raise ValueError("image shape must have exactly two dimensions")
    height, width = (int(shape[0]), int(shape[1]))
    if height <= 0 or width <= 0 or height != shape[0] or width != shape[1]:
        raise ValueError("image shape must contain positive integer dimensions")
    short, long = sorted((height, width))
    if long / short >= 8.0:
        return "64x4096" if height <= width else "4096x64"
    side = math.sqrt(height * width)
    nearest = min(_SQUARE_SIDES, key=lambda candidate: abs(math.log(side / candidate)))
    return f"{nearest}x{nearest}"


def _valid_stats(value: Any) -> bool:
    if not isinstance(value, dict) or not isinstance(value.get("n"), int) or value["n"] < 9:
        return False
    keys = ("median_s", "min_s", "q1_s", "q3_s")
    if not all(isinstance(value.get(key), (int, float)) and math.isfinite(float(value[key]))
               for key in keys):
        return False
    return value["min_s"] <= value["q1_s"] <= value["median_s"] <= value["q3_s"]


def _strict_row(row: Any) -> bool:
    """Return whether one row is exact and fast / 1 行が厳密かつ速いか返す。"""
    if not isinstance(row, dict):
        return False
    parity = row.get("parity")
    ratio = row.get("ratio")
    return bool(
        isinstance(parity, dict)
        and parity.get("strict_exact") is True
        and parity.get("ok") is True
        and isinstance(ratio, (int, float))
        and not isinstance(ratio, bool)
        and math.isfinite(float(ratio))
        and float(ratio) < NATIVE_RATIO_LIMIT
    )


def operator_passes_default_gate(rows: Any) -> bool:
    """Apply the fixed two-size gate / 固定した 2 size の既定 gate を適用する。

    Automatic routing requires bit equality and a native/Python median ratio
    below 0.9 at both 256² and 1024². Tolerated-but-nonexact routes remain
    available only through an explicit backend request.
    自動経路は 256² と 1024² の両方で bit 一致かつ中央値比 0.9 未満を要する。
    許容差内でも bit 不一致なら、明示 backend の経路だけに残す。
    """
    return bool(
        isinstance(rows, dict)
        and all(_strict_row(rows.get(bucket)) for bucket in REPRESENTATIVE_BUCKETS)
    )


def validate_ledger(ledger: Any) -> tuple[bool, str]:
    """Validate the measured ledger shape / 測定台帳の形式を検査する。"""
    if not isinstance(ledger, dict) or ledger.get("schema_version") != SCHEMA_VERSION:
        return False, "unsupported ledger schema"
    operators = ledger.get("operators")
    if not isinstance(operators, dict) or not operators:
        return False, "ledger has no operators"
    policy = ledger.get("policy")
    if not isinstance(policy, dict):
        return False, "ledger policy is missing"
    if policy.get("ratio_orientation") != "candidate/reference (native/Python)":
        return False, "ledger ratio orientation is not candidate/reference"
    if policy.get("native_ratio_lt") != NATIVE_RATIO_LIMIT:
        return False, "ledger ratio limit is not 0.9"
    if tuple(policy.get("representative_buckets") or ()) != REPRESENTATIVE_BUCKETS:
        return False, "ledger representative buckets are not 256x256 and 1024x1024"
    if not isinstance(policy.get("minimum_rounds"), int) or policy["minimum_rounds"] < 9:
        return False, "ledger minimum rounds is below 9"
    expected_threads = {
        "OMP_NUM_THREADS": 1,
        "MKL_NUM_THREADS": 1,
        "NUMBA_NUM_THREADS": 1,
        "OPENBLAS_NUM_THREADS": 1,
        "RAYON_NUM_THREADS": 1,
    }
    if policy.get("thread_profile") != expected_threads:
        return False, "ledger thread profile is not numerical-library=1 and Rayon=1"
    bucket_ids = {spec[0] for spec in BUCKET_SPECS}
    for op, rows in operators.items():
        if not isinstance(op, str) or not isinstance(rows, dict):
            return False, "operator rows are malformed"
        if not all(bucket in rows for bucket in REPRESENTATIVE_BUCKETS):
            return False, "operator lacks a representative bucket"
        eligible = operator_passes_default_gate(rows)
        for bucket, row in rows.items():
            if bucket not in bucket_ids or not isinstance(row, dict):
                return False, "operator bucket row is malformed"
            if not _valid_stats(row.get("python")) or not _valid_stats(row.get("native")):
                return False, "operator timing statistics are malformed"
            ratio = row.get("ratio")
            if not isinstance(ratio, (int, float)) or not math.isfinite(float(ratio)) or ratio < 0:
                return False, "operator ratio is malformed"
            if row.get("decision") not in {"native", "python"}:
                return False, "operator decision is malformed"
            parity = row.get("parity")
            if not isinstance(parity, dict) or not isinstance(parity.get("ok"), bool) or not isinstance(
                parity.get("strict_exact"), bool
            ):
                return False, "operator parity result is malformed"
            expected_decision = "native" if eligible and _strict_row(row) else "python"
            if row.get("decision") != expected_decision:
                return False, "operator decision does not follow the fixed two-size gate"
    recorded = ledger.get("default_auto_operators")
    expected_operators = sorted(
        op for op, rows in operators.items() if operator_passes_default_gate(rows)
    )
    if recorded != expected_operators:
        return False, "default_auto_operators does not match the fixed two-size gate"
    return True, "valid"


def load_ledger(path: Path | str | None = None) -> tuple[dict[str, Any] | None, str]:
    """Read and validate the ledger, returning a fail-closed reason / 台帳を読む。"""
    target = LEDGER_PATH if path is None else Path(path)
    try:
        ledger = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        return None, f"auto gate ledger unavailable: {type(error).__name__}: {error}"
    valid, reason = validate_ledger(ledger)
    if not valid:
        return None, f"auto gate ledger invalid: {reason}"
    return ledger, "measured auto gate ledger"


def native_allowed(op: str, shape: tuple[int, int] | list[int],
                   path: Path | str | None = None) -> tuple[bool, str]:
    """Return the ledger decision for one operator and shape / 区分ごとの判定を返す。"""
    bucket = bucket_for_shape(shape)
    ledger, reason = load_ledger(path)
    if ledger is None:
        return False, f"{reason}; bucket={bucket}"
    row = ledger.get("operators", {}).get(op, {}).get(bucket)
    if not isinstance(row, dict):
        return False, f"auto gate has no {op}/{bucket} measurement; fail-closed"
    rows = ledger["operators"][op]
    if not operator_passes_default_gate(rows):
        return False, f"ledger {op}: representative 256x256/1024x1024 exact-speed gate failed"
    ratio = float(row["ratio"])
    if row["decision"] == "native" and _strict_row(row):
        return True, f"ledger {op}/{bucket}: native ratio={ratio:.6f} < {NATIVE_RATIO_LIMIT}"
    return False, f"ledger {op}/{bucket}: Python ratio={ratio:.6f} or parity gate failed"


def ledger_native_operators(path: Path | str | None = None) -> list[str]:
    """List operators passing the fixed default gate / 固定既定 gate を通る op を返す。"""
    ledger, _ = load_ledger(path)
    if ledger is None:
        return []
    return sorted(
        op for op, rows in ledger["operators"].items()
        if operator_passes_default_gate(rows)
    )


__all__ = [
    "BUCKET_SPECS", "LEDGER_PATH", "NATIVE_RATIO_LIMIT", "REPRESENTATIVE_BUCKETS",
    "bucket_for_shape", "ledger_native_operators", "load_ledger", "native_allowed",
    "operator_passes_default_gate", "validate_ledger",
]
