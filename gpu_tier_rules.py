"""Packaged GPU tier rules used by the ``fullseye index`` command.

The checkout keeps the generator in ``tools/gpu_tier_rules.py``.  This small
runtime copy is dependency-free so a wheel can classify its own operator index
without a checkout's ``tools`` directory.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TIER_RANK = {"none": 0, "partial": 1, "suitable": 2, "required": 3}
TIERS = ("required", "suitable", "partial", "none")

SORT_TIER = {
    "image": "suitable", "image2d": "suitable", "cimage": "suitable", "qimage": "suitable",
    "images": "suitable", "rgb": "suitable", "rgba": "suitable", "rgba_premul": "suitable",
    "rgbimage": "suitable", "rgbvideo": "suitable", "rgbvolume": "suitable", "video": "suitable",
    "volseq": "suitable", "volume": "suitable", "voxel": "suitable", "depth": "suitable",
    "sdf": "suitable", "zscan": "suitable", "sinogram": "suitable", "sinostack": "suitable",
    "projstack": "suitable", "lightfield": "suitable", "pointmap": "suitable",
    "normalmap": "suitable", "histcube": "suitable", "mask": "suitable", "signal": "suitable",
    "matrix": "suitable", "coordgrid": "suitable", "flow2d": "suitable", "flow_dense": "suitable",
    "gradient": "suitable", "hessian": "suitable", "curvature": "suitable", "lab": "suitable",
    "stokes": "suitable", "jones": "suitable", "polsweep": "suitable", "deformation": "suitable",
    "beatcube": "suitable", "attnmap": "suitable", "transport_plan": "suitable",
    "sprites": "suitable", "frame": "suitable", "color": "suitable", "gaussians": "suitable",
    "sweep": "suitable",
    "region": "partial", "rle_region": "partial", "labels": "partial", "labels2d": "partial",
    "contour": "partial", "keypoints": "partial", "points": "partial", "positions": "partial",
    "position": "partial", "pairs": "partial", "cpoints": "partial", "descriptor": "partial",
    "normals": "partial", "mesh": "partial", "poly_surface": "partial", "bspline_curve": "partial",
    "bspline_surface": "partial", "primitive": "partial", "pose": "partial", "flow_scattered": "partial",
    "graph": "partial", "conn_graph": "partial", "shapeset": "partial", "shapemodel": "partial",
    "feature": "partial", "measurement": "partial", "rot_scale": "partial", "shift": "partial",
    "vector": "partial", "indices": "partial", "roots": "partial", "axes": "partial",
    "match": "partial", "synapse_table": "partial",
    "table": "none", "any": "none", "scalar": "none", "cscalar": "none", "counts": "none",
    "countrate": "none", "score": "none", "metrics": "none", "text": "none", "tokens": "none",
    "angle": "none", "design": "none", "file": "none", "lut": "none", "calresult": "none",
    "measurehandle": "none", "metrologymodel": "none", "simmodel": "none", "efdmodel": "none", "shapetable": "none", "cloud": "none",
    "enum": "none", "phash": "none", "fingerprint": "none", "ctgeometry": "none", "camera": "none",
}


def load_required() -> set:
    """Read the packaged required-op roster / wheel 内の required 台帳を読む。"""
    data = json.loads((ROOT / "fullseye" / "data" / "gpu_required.json").read_text(encoding="utf-8"))
    names = set()
    for group in data["required"].values():
        names.update(group)
    return names


def _sort_tier(sort) -> str:
    return SORT_TIER.get(sort, "none") if sort else "none"


def tier_for(op: dict, required: set) -> str:
    """Classify one operator from its name and sorts / op 名と sort から分類する。"""
    if op.get("name") in required:
        return "required"
    return max((_sort_tier(op.get("in_sort")), _sort_tier(op.get("out_sort"))),
               key=lambda tier: TIER_RANK[tier])


def assign(rows, required=None) -> None:
    """Assign ``gpu_tier`` in place / 各 index 行へ gpu tier を付ける。"""
    if required is None:
        required = load_required()
    for row in rows:
        row["gpu_tier"] = tier_for(row, required)


def check_roster(op_names: set) -> list:
    """Return required names absent from an index / required 台帳の欠落を返す。"""
    return sorted(load_required() - set(op_names))


def unknown_sorts(ops) -> list:
    """Return sorts absent from the rule table / 未登録 sort を返す。"""
    seen = set()
    for op in ops:
        for key in ("in_sort", "out_sort"):
            sort = op.get(key)
            if sort and sort not in SORT_TIER:
                seen.add(sort)
    return sorted(seen)
