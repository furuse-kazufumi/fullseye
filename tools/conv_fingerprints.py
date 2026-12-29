"""1.4 系の互換性を軽い固定入力で確認する。Fingerprint a small, fixed v1 compatibility corpus."""

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import struct
from unittest.mock import patch
import warnings

import numpy as np

from tools.conv_gate import ROOT, shipped_rows


def _encoded(value):
    """型・形・符号付きゼロを保つ。Encode types, shapes and signed zeros."""
    if isinstance(value, (np.ndarray, np.generic)):
        array = np.asarray(value)
        if array.dtype.kind not in "biufc":
            raise TypeError(f"Unsupported fingerprint dtype: {array.dtype}")
        dtype = array.dtype.newbyteorder("<")
        return [type(value).__name__, dtype.str, array.shape, array.astype(dtype, copy=False).tobytes().hex()]
    if isinstance(value, float):
        return ["float", struct.pack("<d", value).hex()]
    if value is None or type(value) in (str, bool, int):
        return value
    if isinstance(value, (tuple, list)):
        return [type(value).__name__, [_encoded(item) for item in value]]
    if isinstance(value, dict):
        return ["dict", [[_encoded(key), _encoded(item)] for key, item in value.items()]]
    raise TypeError(f"Unsupported fingerprint value: {type(value).__name__}")


def _digest(value) -> str:
    return hashlib.sha256(json.dumps(_encoded(value), separators=(",", ":")).encode("utf-8")).hexdigest()


def _call(fn, source, /, *args, error=(), **kwargs) -> dict:
    original = _digest(source)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value = fn(source, *args, **kwargs)
        except error as exc:
            outcome = {"status": "exception", "exc_type": type(exc).__name__, "exc_msg": str(exc)}
        else:
            if error:
                raise ValueError(f"Expected an exception from {fn.__name__}")
            outcome = {"status": "ok", "digest": _digest(value)}
    outcome["input_mutated"] = _digest(source) != original
    outcome["warnings"] = [[item.category.__name__, str(item.message)] for item in caught]
    return outcome


def _calls() -> dict:
    import _data_kind
    import backends_imgtools
    import filters_arith
    import fullseye as fs
    import ops
    import realrun as rr

    signed = (np.arange(24, dtype=np.float64).reshape(4, 6) - 8) / 8
    bounded = np.clip(signed, 0, 1)
    uint8 = np.array([[0, 64, 127], [128, 192, 255]], dtype=np.uint8)
    rgb = np.stack((bounded, bounded[::-1], bounded[:, ::-1]), axis=-1)
    nonfinite = bounded.copy()
    nonfinite[0, 0] = np.nan
    mask = bounded > 0.5
    frame = rr.Frame.make(2, pitch=(0.5, 2), origin=(1, -2))

    def framed(mask):
        return rr.RunSet.from_dense(mask, frame=frame, native="off")

    def run_stages(image, data_kind):
        return ops.run_stages([ops.Stage("identity", 0.5, 0.5, data_kind=data_kind)], image)

    # 旧名の一度きりの通知も毎回測る。Measure existing once-only notices on each capture.
    with patch.object(_data_kind, "_seen", set()):
        return {
            "call:threshold": _call(fs.apply, bounded, "threshold", fast=False),
            "call:threshold_uint8": _call(fs.apply, uint8, "threshold", fast=False),
            "call:threshold_knob_clamp": _call(fs.apply, bounded, "threshold", a=-0.25, fast=False),
            "call:threshold_nan_refusal": _call(fs.apply, nonfinite, "threshold", fast=False, error=ValueError),
            "call:identity_rgb_split": _call(fs.apply, rgb, "identity", fast=False, channel_mode="split"),
            "call:pipeline": _call(fs.run_pipeline, bounded, ["invert", "threshold"], fast=False),
            "call:genome_image_stage": _call(run_stages, signed, "image"),
            "call:genome_points_stage": _call(run_stages, signed[:, :3], "points"),
            "call:quantization": _call(backends_imgtools.it_convert_image_type, bounded, 0.25, 0.5),
            "call:signed_arithmetic": _call(filters_arith.scale_image, signed, mult=2, add=-0.25),
            "call:empty_region": _call(fs.apply, np.zeros_like(mask), "area_center", fast=False),
            "call:scalar_data_kind": _call(fs.to_jsonable, -3.5, data_kind="feature"),
            "call:scalar_legacy_keyword": _call(fs.to_jsonable, -3.5, sort="feature"),
            "call:scalar_legacy_tag": _call(fs.from_jsonable, {
                "fullseye_sort": "feature", "version": 1, "payload": {"value": -3.5},
            }),
            "call:frame_centroid": _call(lambda arr: rr.centroid(framed(arr), native="off"), mask),
            "call:frame_bbox": _call(lambda arr: rr.bbox(framed(arr)), mask),
            "call:frame_contains": _call(lambda arr: rr.contains(framed(arr), (2.5, 3.5)), mask),
            "call:empty_centroid": _call(lambda arr: rr.centroid(framed(arr), native="off"), np.zeros_like(mask)),
        }


def capture() -> dict:
    """出荷名・候補順・実行結果を採る。Capture shipped names, v1 candidate order and call results."""
    import fullseye
    import ops

    if Path(fullseye.__file__).resolve().parent.parent != ROOT:
        raise ValueError(f"Expected Fullseye from {ROOT}, imported {fullseye.__file__}")
    tiers = defaultdict(list)
    for row in shipped_rows():
        if not callable(row.function):
            raise ValueError(f"Shipped operator is not callable: {row.op_id}")
        tiers[row.tier].append(row.op_id)
    snapshot = {f"population:{tier}": {"count": len(ids), "digest": _digest(ids)} for tier, ids in tiers.items()}
    names = sorted(set(fullseye.__all__))
    snapshot["population:public_names"] = {"count": len(names), "digest": _digest(names)}

    # 選択可能性を固定し、ゲノム候補の順だけを調べる。
    # Fix dependency availability to inspect v1 candidate order without probing operators.
    kinds = sorted({op.in_kind for op in ops.REGISTRY} | {op.out_kind for op in ops.REGISTRY})
    with patch.object(ops, "op_available", return_value=True):
        for kind in kinds:
            names = [(op.name, op.out_kind) for op in ops._candidates(kind)]
            snapshot[f"genome:{kind}"] = {"count": len(names), "digest": _digest(names)}
    snapshot.update(_calls())
    return snapshot


def compare(before, after) -> dict:
    """脱落や付加を含め、各セルを比較する。Compare every case, including missing and added cases."""
    if not isinstance(before, dict) or not before or not isinstance(after, dict) or not after:
        raise ValueError("Expected two nonempty quick fingerprint snapshots")
    differences = before.keys() ^ after.keys()
    differences.update(key for key in before.keys() & after.keys() if before[key] != after[key])
    return {"cases": len(after), "differences": sorted(differences)}
