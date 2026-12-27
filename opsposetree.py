# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""opsposetree — 名前のある座標の間の姿勢をつなぐ(posetree)・測った物から出す(posefit)の型つき台帳。

**名前はまだ仮** (:data:`PROVISIONAL`)。作者が一覧で見て決める。変える時は :data:`NAMES` だけを書き換える
(台帳と ``fullseye.<名前>`` の両方がここを読む)。ほかに名前があるのは、対訳の鍵(docs/i18n/op_summary.json の
``posetree/<名前>``)と、作り直せる生成物。
"""
from __future__ import annotations

import posefit
import posetree

#: True の間、この台帳の名前は仮。``info(name)["provisional"]`` でも分かる。
PROVISIONAL = True

#: posetree・posefit の中の名前 -> 公開する名前。
NAMES = {
    "frame_pose": "frame_pose",
    "frame_pose_as": "frame_pose_as",
    "frame_tree": "frame_tree",
    "frame_lookup": "frame_lookup",
    "frame_from_marks": "frame_from_marks",
    "frame_hand_eye": "frame_hand_eye",
}

_CATALOG = {
    "pose": [
        ("frame_pose", ["matrix"], "table"),
        ("frame_pose_as", ["table"], "matrix"),
    ],
    "tree": [
        ("frame_tree", ["table"], "table"),
        ("frame_lookup", ["table"], "table"),
    ],
    "measure": [
        ("frame_from_marks", ["points", "keypoints", "matrix"], "table"),
        ("frame_hand_eye", ["table", "table"], "table"),
    ],
}


def _find(old):
    return getattr(posetree if hasattr(posetree, old) else posefit, old)


def public() -> dict:
    """公開する名前 -> 実体(``fullseye`` がそのまま載せる)。"""
    return {new: _find(old) for old, new in NAMES.items()}


def _build():
    out = {}
    for category, rows in _CATALOG.items():
        for old, ins, kind in rows:
            fn = _find(old)
            out[NAMES[old]] = {"category": category, "module": fn.__module__, "in": list(ins), "out": kind, "func": fn,
                               "doc": fn.__doc__.strip().splitlines()[0], "provisional": PROVISIONAL}
    return out


OPSPOSETREE = _build()

#: 空(意図的): どの op も宣言した型を素で返す。
RESULT_ADAPTERS = {}

#: 空(意図的): 有限でない姿勢は入口で断る。
NONFINITE_BY_CONTRACT = frozenset()


def list_ops(category=None):
    """op 名の一覧(category で絞れる)。"""
    return [n for n, m in OPSPOSETREE.items() if category is None or m["category"] == category]


def categories():
    """カテゴリの一覧。"""
    return list(_CATALOG)


def get(name):
    """op 名 -> 実体。"""
    return OPSPOSETREE[name]["func"]


def call(name, *args, **kwargs):
    """op を実行する。"""
    return OPSPOSETREE[name]["func"](*args, **kwargs)


def info(name):
    """op の台帳の行。"""
    return OPSPOSETREE[name]


def missing():
    """台帳にあって実体の無い op。"""
    return [n for n, m in OPSPOSETREE.items() if m["func"] is None]
