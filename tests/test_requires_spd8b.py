"""Pin the complete operator dependency contract after SPD8.

SPD8 の遅延 import 後も、全 operator の必要依存契約を固定する。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import imgevolve

from conftest import _have_backend


ROOT = Path(__file__).resolve().parents[1]
_FULL_CONTRACT_PATH = ROOT / "docs" / "OP_INDEX.json"

# The generated full-install contract contains optional families that legitimately
# disappear on smaller installs. 生成済みの完全環境契約から消えてよい族と、その理由。
_OPTIONAL_FAMILY_REQUIREMENTS = {
    "dl_": ("torch",),
    "xkor_": ("torch", "kornia"),
    "xmh_": ("mahotas",),
    "xwt_": ("pywt",),
    "xsitk_": ("SimpleITK",),
    "xcv3_": ("cv2.xfeatures2d",),
}


def _requires_fingerprint(rows):
    payload = "\n".join(
        "%s\t%s" % (row["name"], json.dumps(row.get("requires", []), separators=(",", ":")))
        for row in sorted(rows, key=lambda row: row["name"])
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _assert_missing_ops_need_an_unavailable_backend(names):
    """Every filtered op needs an unavailable backend / 除外 op の依存欠けを確かめる。"""
    unexplained = {}
    for name in sorted(names):
        requirements = next(
            (deps for prefix, deps in _OPTIONAL_FAMILY_REQUIREMENTS.items()
             if name.startswith(prefix)),
            (),
        )
        unavailable = [dep for dep in requirements if not _have_backend(dep)]
        if not unavailable:
            unexplained[name] = requirements
    assert not unexplained, (
        "full-contract operators disappeared without an unavailable backend: %r"
        % unexplained
    )


def test_lazy_import_preserves_all_operator_requires():
    """Lazy requirements equal the pre-SPD8 contract for this install."""
    rows = imgevolve._build_op_index()["ops"]
    full_rows = json.loads(_FULL_CONTRACT_PATH.read_text(encoding="utf-8"))["ops"]
    by_name = {row["name"]: row for row in full_rows}
    live_names = {row["name"] for row in rows}

    assert len(by_name) == len(full_rows), "the full operator contract has duplicate names"
    assert not live_names - set(by_name), (
        "the live index contains operators absent from the pre-SPD8 contract: %r"
        % sorted(live_names - set(by_name))
    )

    # Compare the same installed vocabulary on both paths. 同じ環境で生きる行だけを比較する。
    expected = [by_name[name] for name in live_names]
    assert len(rows) == len(expected)
    assert sum(bool(row.get("requires")) for row in rows) == sum(
        bool(row.get("requires")) for row in expected
    )
    assert _requires_fingerprint(rows) == _requires_fingerprint(expected)

    missing = set(by_name) - live_names
    _assert_missing_ops_need_an_unavailable_backend(missing)
    if not missing:
        # Retain the measured full-install pins. 完全環境では従来の固定値も守る。
        assert len(rows) == 3853
        assert sum(bool(row.get("requires")) for row in rows) == 469
        assert _requires_fingerprint(rows) == (
            "ed30e54bb4757a98e9c96e0726abca7bfc6049f179e803dc7c63325997493aea"
        )
