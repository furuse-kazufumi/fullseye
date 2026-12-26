# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""opsplaneconv — 平面の上の行き来(planeconv)の型つき台帳。

**名前はまだ仮** (:data:`PROVISIONAL`)。変える時は :data:`NAMES` だけを書き換える(台帳と ``fullseye.<名前>`` の両方がここを読む)。
ほかに名前が書いてあるのは、対訳の鍵(docs/i18n の ``planeconv/<名前>``)と、作り直せる生成物。新しい型は無い。
"""
from __future__ import annotations

import planeconv

#: True の間、この台帳の名前は仮。``info(name)["provisional"]`` でも分かる。
PROVISIONAL = True

#: planeconv の中の名前 -> 公開する名前。
NAMES = {n: n for n in ("plane_frame", "plane_points_to_xy", "plane_xy_to_points", "plane_points_to_polygon",
                        "plane_polygon_to_region", "plane_region_to_polygon", "plane_polygon_to_points")}

_CATALOG = {
    "frame": [
        ("plane_frame", ["points"], "table"),
        ("plane_points_to_xy", ["table", "points"], "table"),
        ("plane_xy_to_points", ["table", "matrix"], "points"),
    ],
    "outline": [
        ("plane_points_to_polygon", ["matrix"], "table"),
        ("plane_polygon_to_region", ["table"], "table"),
        ("plane_region_to_polygon", ["mask"], "table"),
        ("plane_polygon_to_points", ["table", "table"], "table"),
    ],
}


def public() -> dict:
    """公開する名前 -> 実体(``fullseye`` がそのまま載せる)。"""
    return {new: getattr(planeconv, old) for old, new in NAMES.items()}


def _build():
    out = {}
    for category, rows in _CATALOG.items():
        for old, ins, kind in rows:
            fn = getattr(planeconv, old)
            out[NAMES[old]] = {"category": category, "module": "planeconv", "in": list(ins), "out": kind, "func": fn,
                               "doc": fn.__doc__.strip().splitlines()[0], "provisional": PROVISIONAL}
    return out


OPSPLANECONV = _build()

#: 空(意図的): どの op も宣言した型を素で返す。
RESULT_ADAPTERS = {}

#: 空(意図的): NaN は、NaN の点を渡した時だけ返る。
NONFINITE_BY_CONTRACT = frozenset()


def list_ops(category=None):
    """op 名の一覧(category で絞れる)。"""
    return [n for n, m in OPSPLANECONV.items() if category is None or m["category"] == category]


def categories():
    """カテゴリの一覧。"""
    return list(_CATALOG)


def get(name):
    """op 名 -> 実体。"""
    return OPSPLANECONV[name]["func"]


def call(name, *args, **kwargs):
    """op を実行する。"""
    return OPSPLANECONV[name]["func"](*args, **kwargs)


def info(name):
    """op の台帳の行。"""
    return OPSPLANECONV[name]


def missing():
    """台帳にあって実体の無い op。"""
    return [n for n, m in OPSPLANECONV.items() if m["func"] is None]
