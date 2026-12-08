"""Pin the complete operator dependency contract after SPD8.

SPD8 の遅延 import 後も、全 operator の必要依存契約を固定する。
"""
from __future__ import annotations

import hashlib
import json

import imgevolve


def _requires_fingerprint(rows):
    payload = "\n".join(
        "%s\t%s" % (row["name"], json.dumps(row.get("requires", []), separators=(",", ":")))
        for row in sorted(rows, key=lambda row: row["name"])
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def test_lazy_import_preserves_all_operator_requires():
    """The generated requirements equal the pre-SPD8 3,853-op contract."""
    rows = imgevolve._build_op_index()["ops"]
    assert len(rows) == 3853
    assert sum(bool(row.get("requires")) for row in rows) == 469
    assert _requires_fingerprint(rows) == (
        "ed30e54bb4757a98e9c96e0726abca7bfc6049f179e803dc7c63325997493aea"
    )
