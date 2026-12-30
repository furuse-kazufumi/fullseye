# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""平面と立体の変換および断面寸法の型つき台帳。 / Solid conversions and section measurements.

**名前はまだ仮** (:data:`PROVISIONAL`)。変える時は :data:`NAMES` だけを書き換える(台帳と ``fullseye.<名前>`` の両方がここを読む)。
ほかに名前が書いてあるのは、対訳の鍵(docs/i18n の ``solidconv/<名前>``)と、作り直せる生成物。新しい型は無い。
"""
from __future__ import annotations

import sectiondims
import solidconv

#: True の間、この台帳の名前は仮。``info(name)["provisional"]`` でも分かる。
PROVISIONAL = True

#: 実装の名前から公開名へ / Implementation names to public names.
_FUNCTIONS = {name: getattr(module, name) for module in (solidconv, sectiondims) for name in module.__all__}
NAMES = {name: name for name in _FUNCTIONS}

_CATALOG = {
    "solid": [
        ("mesh_extrude_polygon", ["table", "scalar"], "mesh"),
        ("mesh_revolve_polygon", ["table"], "mesh"),
        ("mesh_from_shape", ["table"], "mesh"),
    ],
    "section": [
        ("mesh_cut_by_plane", ["mesh", "table"], "table"),
        ("mesh_shadow_region", ["mesh", "table", "scalar"], "table"),
        ("section_wall_thickness", ["table"], "table"),
        ("section_holes", ["table"], "table"),
        ("bent_sheet", ["table"], "table"),
    ],
}


def public() -> dict:
    """公開する名前 -> 実体(``fullseye`` がそのまま載せる)。"""
    return {new: _FUNCTIONS[old] for old, new in NAMES.items()}


def _build():
    out = {}
    for category, rows in _CATALOG.items():
        for old, ins, kind in rows:
            fn = _FUNCTIONS[old]
            out[NAMES[old]] = {"category": category, "module": fn.__module__, "in": list(ins), "out": kind, "func": fn,
                               "doc": fn.__doc__.strip().splitlines()[0], "provisional": PROVISIONAL}
    return out


OPSSOLIDCONV = _build()

#: 空(意図的): どの op も宣言した型を素で返す。
RESULT_ADAPTERS = {}

#: 空(意図的): どの op も有限の数だけを返す。
NONFINITE_BY_CONTRACT = frozenset()


def list_ops(category=None):
    """op 名の一覧(category で絞れる)。"""
    return [n for n, m in OPSSOLIDCONV.items() if category is None or m["category"] == category]


def categories():
    """カテゴリの一覧。"""
    return list(_CATALOG)


def get(name):
    """op 名 -> 実体。"""
    return OPSSOLIDCONV[name]["func"]


def call(name, *args, **kwargs):
    """op を実行する。"""
    return OPSSOLIDCONV[name]["func"](*args, **kwargs)


def info(name):
    """op の台帳の行。"""
    return OPSSOLIDCONV[name]


def missing():
    """台帳にあって実体の無い op。"""
    return [n for n, m in OPSSOLIDCONV.items() if m["func"] is None]
