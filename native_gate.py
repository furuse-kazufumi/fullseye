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
    if not isinstance(value, dict) or not isinstance(value.get("n"), int) or value["n"] < 7:
        return False
    keys = ("median_s", "min_s", "q1_s", "q3_s")
    if not all(isinstance(value.get(key), (int, float)) and math.isfinite(float(value[key]))
               for key in keys):
        return False
    return value["min_s"] <= value["q1_s"] <= value["median_s"] <= value["q3_s"]


def validate_ledger(ledger: Any) -> tuple[bool, str]:
    """Validate the measured ledger shape / 測定台帳の形式を検査する。"""
    if not isinstance(ledger, dict) or ledger.get("schema_version") != SCHEMA_VERSION:
        return False, "unsupported ledger schema"
    operators = ledger.get("operators")
    if not isinstance(operators, dict) or not operators:
        return False, "ledger has no operators"
    bucket_ids = {spec[0] for spec in BUCKET_SPECS}
    for op, rows in operators.items():
        if not isinstance(op, str) or not isinstance(rows, dict):
            return False, "operator rows are malformed"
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
            if not isinstance(parity, dict) or not isinstance(parity.get("ok"), bool):
                return False, "operator parity result is malformed"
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
    ratio = float(row["ratio"])
    if row["decision"] == "native" and row["parity"]["ok"] and ratio < NATIVE_RATIO_LIMIT:
        return True, f"ledger {op}/{bucket}: native ratio={ratio:.6f} < {NATIVE_RATIO_LIMIT}"
    return False, f"ledger {op}/{bucket}: Python ratio={ratio:.6f} or parity gate failed"


def ledger_native_operators(path: Path | str | None = None) -> list[str]:
    """List operators native in every measured bucket / 全区分で native の op を返す。"""
    ledger, _ = load_ledger(path)
    if ledger is None:
        return []
    result = []
    for op, rows in ledger["operators"].items():
        if all(row["decision"] == "native" and row["parity"]["ok"] and row["ratio"] < NATIVE_RATIO_LIMIT
               for row in rows.values()):
            result.append(op)
    return sorted(result)


__all__ = [
    "BUCKET_SPECS", "LEDGER_PATH", "NATIVE_RATIO_LIMIT", "bucket_for_shape",
    "ledger_native_operators", "load_ledger", "native_allowed", "validate_ledger",
]
