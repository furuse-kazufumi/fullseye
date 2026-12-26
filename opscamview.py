# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""opscamview — カメラの目で見た 2-D と 3-D の往復(camview)の型つき台帳。

**名前はまだ仮** (:data:`PROVISIONAL`)。作者が一覧で見て決める。変える時はこのファイルだけを書き換える:

* :data:`NAMES` — camview の関数 -> 公開する名前(台帳・``fullseye.<名前>`` の両方がここを読む)
* :data:`CAMERA_KIND` — カメラ 1 個を表す型の名前(連鎖ファザーの種と述語もここを読む)

ほかに名前が書いてあるのは、対訳の鍵(docs/i18n/op_summary.json と op_rest.json の ``camview/<名前>``)と、作り直せる生成物。
"""
from __future__ import annotations

import camview

#: True の間、この台帳の名前(op と型)は仮。``info(name)["provisional"]`` でも分かる。
PROVISIONAL = True

#: カメラ 1 個(K・ゆがみ・画像の大きさ・姿勢)を表す型の名前。値は :class:`camview.CameraModel`。
CAMERA_KIND = "camera"

#: camview の中の名前 -> 公開する名前。
NAMES = {
    "CameraModel": "CameraModel",
    "camera_model": "camera_model",
    "camera_pose_convert": "camera_pose_convert",
    "camera_convention_find": "camera_convention_find",
    "camera_conventions": "camera_conventions",
    "view_points_to_pixels": "view_points_to_pixels",
    "view_render": "view_render",
    "view_visible_points": "view_visible_points",
    "view_visible_share": "view_visible_share",
    "view_pixels_to_rays": "view_pixels_to_rays",
    "view_pixels_to_points": "view_pixels_to_points",
    "view_ray_hits": "view_ray_hits",
    "view_region_to_points": "view_region_to_points",
    "view_box_to_floor": "view_box_to_floor",
    "view_point_uncertainty": "view_point_uncertainty",
    "view_carry_to_points": "view_carry_to_points",
    "view_carry_to_faces": "view_carry_to_faces",
    "view_carry_to_image": "view_carry_to_image",
}

_C = CAMERA_KIND
_CATALOG = {
    "camera": [
        ("camera_model", ["matrix"], _C),
        ("camera_pose_convert", ["matrix"], "matrix"),
        ("camera_convention_find", ["matrix", "matrix", "points", "keypoints"], "table"),
        ("camera_conventions", [], "table"),
    ],
    "to_picture": [
        ("view_points_to_pixels", [_C, "points"], "table"),
        ("view_render", [_C, "mesh"], "table"),
        ("view_visible_points", [_C, "points", "depth"], "table"),
        ("view_visible_share", [_C, "mesh"], "table"),
    ],
    "to_space": [
        ("view_pixels_to_rays", [_C, "keypoints"], "table"),
        ("view_pixels_to_points", [_C, "keypoints", "depth"], "table"),
        ("view_ray_hits", [_C, "keypoints", "mesh"], "table"),
        ("view_region_to_points", [_C, "depth"], "table"),
        ("view_box_to_floor", [_C, "matrix"], "table"),
        ("view_point_uncertainty", [_C, "keypoints"], "table"),
    ],
    "carry": [
        ("view_carry_to_points", ["table", "points"], "table"),
        ("view_carry_to_faces", ["table", "mesh"], "table"),
        ("view_carry_to_image", [_C, "depth", "table"], "table"),
    ],
}


def public() -> dict:
    """公開する名前 -> 実体(``fullseye`` がそのまま載せる)。"""
    return {new: getattr(camview, old) for old, new in NAMES.items()}


def _build():
    out = {}
    for category, rows in _CATALOG.items():
        for old, ins, kind in rows:
            fn = getattr(camview, old)
            out[NAMES[old]] = {"category": category, "module": "camview", "in": list(ins), "out": kind, "func": fn,
                               "doc": fn.__doc__.strip().splitlines()[0], "provisional": PROVISIONAL}
    return out


OPSCAMVIEW = _build()

#: 答えの無い所を NaN(深さは inf)で返すと説明に書いてある op。連鎖ファザーが読む。
NONFINITE_BY_CONTRACT = frozenset(NAMES[k] for k in (
    "camera_convention_find", "view_points_to_pixels", "view_render", "view_visible_points", "view_visible_share",
    "view_pixels_to_rays", "view_pixels_to_points", "view_ray_hits", "view_region_to_points", "view_box_to_floor",
    "view_point_uncertainty", "view_carry_to_points", "view_carry_to_faces", "view_carry_to_image"))

#: 空(意図的): どの op も宣言した型を素で返す。
RESULT_ADAPTERS = {}


def list_ops(category=None):
    """op 名の一覧(category で絞れる)。"""
    return [n for n, m in OPSCAMVIEW.items() if category is None or m["category"] == category]


def categories():
    """カテゴリの一覧。"""
    return list(_CATALOG)


def get(name):
    """op 名 -> 実体。"""
    return OPSCAMVIEW[name]["func"]


def call(name, *args, **kwargs):
    """op を実行する。"""
    return OPSCAMVIEW[name]["func"](*args, **kwargs)


def info(name):
    """op の台帳の行。名前が仮かどうかは ``provisional``。"""
    return OPSCAMVIEW[name]


def missing():
    """台帳にあって実体の無い op。"""
    return [n for n, m in OPSCAMVIEW.items() if m["func"] is None]
