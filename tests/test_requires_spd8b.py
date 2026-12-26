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


_NEW_IN_1_3_5 = frozenset((
    "angle_wrap", "annotate_shapes", "annotate_shapes_layout", "blob_select_at", "blob_select_in", "detect_shapes",
    "points_in_polygon", "polygon_select_at", "polygon_select_in", "region_select_at", "region_select_in",
    "shapes_drawing", "shapes_image", "shapes_relations", "shapes_text",
))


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
        assert len(rows) == 3871
        assert sum(bool(row.get("requires")) for row in rows) == 469
        assert _requires_fingerprint(rows) == (
            "8c6ce7739c050f86365b034309174680ae5925b6559dcecb1bf891db1bdac791"
        )
        # The operators of 1.3.4 without the 15 of 1.3.5: still what was measured then. 1.3.4 までの分は前の値のまま。
        before = [row for row in rows if row["name"] not in _NEW_IN_1_3_5]
        assert len(before) == 3856
        assert _requires_fingerprint(before) == (
            "a0789b57734e9ec20d7cdca2f71f07bff1c16efe4abf0b3b3eb3b717f68d3f92"
        )
