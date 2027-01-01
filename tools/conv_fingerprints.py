"""1.4 系の互換性を軽い固定入力で確認する。Fingerprint a small, fixed v1 compatibility corpus."""

from collections import Counter, defaultdict
import dataclasses
import hashlib
import inspect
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


def _default(value):
    """アドレスを含めず既定値の型と値を保つ。Encode defaults without process addresses."""
    if value is inspect.Parameter.empty:
        return ["required"]
    if inspect.isroutine(value) or inspect.isclass(value):
        target = inspect.unwrap(value)
        parts = ["callable", target.__module__, target.__qualname__]
        if inspect.isfunction(target) and target.__name__ == "<lambda>":
            code = target.__code__
            parts.extend([code.co_code.hex(), code.co_consts, code.co_names, code.co_freevars])
        return parts
    kind = type(value)
    if (kind.__module__, kind.__name__) in {
        ("dataclasses", "_HAS_DEFAULT_FACTORY_CLASS"), ("imagedraw", "_Keep"),
    }:
        return [kind.__module__, kind.__name__]
    if kind is complex:
        return ["complex", value.real, value.imag]
    if kind is tuple:
        return ["tuple", [_default(item) for item in value]]
    return ["value", value]


def _signature(fn, *, follow_wrapped=True):
    """注釈、引数種別、既定値を記録する。Record annotations, parameter kinds and defaults."""
    try:
        sig = inspect.signature(fn, follow_wrapped=follow_wrapped)
    except ValueError:
        kind = type(fn)
        if not follow_wrapped and (kind.__module__, kind.__name__) == ("functools", "_lru_cache_wrapper"):
            return ["functools._lru_cache_wrapper"]
        owner = getattr(getattr(fn, "__init__", None), "__objclass__", None)
        if not (inspect.isclass(fn) and issubclass(fn, BaseException) and getattr(owner, "__module__", None) == "builtins"):
            raise
        return ["inherited exception constructor", fn.__init__.__qualname__, fn.__new__.__qualname__]
    signature = [
        [[p.name, p.kind.name, _default(p.default), inspect.formatannotation(p.annotation)]
         for p in sig.parameters.values()],
        inspect.formatannotation(sig.return_annotation),
    ]
    if inspect.isclass(fn) and dataclasses.is_dataclass(fn):
        signature.append([[f.name, _default(f.default_factory)] for f in dataclasses.fields(fn)
                          if f.init and f.default_factory is not dataclasses.MISSING])
    return signature


def _signature_rows(rows):
    """公開関数・演算子・ディスパッチ先を列挙する。Enumerate public functions, operators and dispatch targets."""
    import filters_arith
    import fslib
    import fullseye
    import opnames
    import scale
    import unified

    for name, fn in vars(fullseye).items():
        if not name.startswith("_") and callable(fn):
            yield f"public:{name}", fn
            if inspect.isclass(fn):
                for attr, descriptor in vars(fn).items():
                    if not attr.startswith("_") and isinstance(descriptor, (staticmethod, classmethod)):
                        yield f"public:{name}:{attr}", getattr(fn, attr)
                    elif not attr.startswith("_") and inspect.isfunction(descriptor):
                        yield f"public:{name}:{attr}", descriptor
    for module in (filters_arith, scale):
        for name, fn in vars(module).items():
            if not name.startswith("_") and inspect.isfunction(fn) and fn.__module__ == module.__name__:
                yield f"public:{module.__name__}:{name}", fn
    # 統一名前空間では同名の別実装も残る。The unified namespaces also keep distinct same-name entries.
    for namespace, entries in unified._ensure()._ns.items():
        for name, op in entries.items():
            yield f"public:unified:{namespace}:{name}", op.func
    for row in rows:
        yield row.op_id, row.function
    for name, implementations in fslib._REGISTRY.items():
        for backend, fn in implementations.items():
            yield f"fslib:{name}:{backend}", fn
    # 公開ラッパーの既定値と台帳の表示用署名も固定する。Pin wrapper defaults and displayed ledger signatures too.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        # 統合した op の旧名は dir() に出ないが呼べるので、登録の名前も足す。 / Merged names are callable but not in dir().
        registered = opnames.REGISTRY_ALIASES.keys() | {row.op_id.split(":", 1)[1] for row in rows if row.tier == "registry"}
        for namespace, aliases, path in ((fullseye.op, registered, "op"),
                                         (fullseye.ledger, opnames.LEDGER_ALIASES.keys(), "ledger")):
            for name in sorted(set(dir(namespace)) | aliases):
                yield f"public:{path}:{name}", getattr(namespace, name)


def _call(fn, source, /, *args, error=(), **kwargs) -> dict:
    import backend_safe

    original = _digest(source)
    mark = backend_safe.mark()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value = fn(source, *args, **kwargs)
        except error as exc:
            outcome = {"status": "exception", "exc_type": type(exc).__name__, "exc_msg": str(exc)}
        else:
            if error:
                raise ValueError(f"Expected {error.__name__} from {fn.__name__}, but the call returned a value")
            outcome = {"status": "ok", "digest": _digest(value)}
    outcome["input_mutated"] = _digest(source) != original
    outcome["warnings"] = [[item.category.__name__, str(item.message)] for item in caught]
    outcome["fallbacks"] = [
        {key: event[key] for key in ("name", "source", "out_sort", "error")}
        for event in backend_safe.events_since(mark)
    ]
    return outcome


def _calls() -> dict:
    import _data_kind
    import algo
    import backends_imgtools
    import filters_arith
    import fslib
    import fullseye as fs
    import ops
    import realrun as rr
    import scale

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

    def fslib_threshold(image, lo, hi):
        return fslib.threshold(fslib.FImage(image), lo, hi).runs()

    def winding(image):
        region = framed(image)
        return [rr.polygon_area(rr.convex_hull(region)), rr.polygon_area(rr.contours(region)[0])]

    def angular_orders(signal):
        result = fs.order_spectrum(signal, 128, 60)
        # FFT 実装の最下位ビットに依存させない。Keep the peak independent of FFT roundoff.
        return result["peak_order"], round(result["peak_amplitude"], 12), result["whole_revolutions"]

    patch_mask = np.ones((2, 3), dtype=bool)
    # 角度ナイキストを越える成分が折り返す旧契約。Legacy folding above the angular Nyquist.
    tone = np.tile([1., 0., -1., 0., 0., -1., 0., 1.], 33)[:257]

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
            "call:scale_default": _call(filters_arith.scale_image, signed),
            "call:scale_refusal": _call(filters_arith.scale_image, bounded, mult="bad", error=TypeError),
            "call:registry_empty_fallback": _call(fs.apply, bounded[:0], "gaussian", fast=False),
            "call:implicit_clamp_order": _call(fs.apply, bounded, "threshold", a=-0.25, b=1.25, fast=False),
            "call:explicit_strict_refusal": _call(fs.apply, bounded, "threshold", a=-0.25, fast=False,
                                                 on_error="raise", error=ValueError),
            "call:namespace_defaults": _call(fs.op.threshold, bounded, fast=False),
            "call:nary_default": _call(fs.apply, [bounded, bounded[::-1].copy()], "add_image", fast=False),
            "call:nary_refusal": _call(fs.apply, [bounded], "add_image", fast=False, error=TypeError),
            "call:algorithm_refusal": _call(lambda x: algo.run_algo("quicksort", x), [1 << 54], error=ValueError),
            "call:algorithm_signed": _call(lambda x: algo.run_algo("quicksort", x), [2, -3, 0, -3]),
            "call:ledger_refusal": _call(fs.angular_resample, tone, 128, 0, error=ValueError),
            "call:angular_resample_default": _call(fs.angular_resample, tone, 128, 60),
            "call:order_spectrum_default": _call(angular_orders, tone),
            "call:order_spectrum_nyquist": _call(angular_orders, np.tile([1., 0., -1., 0.], 65)[:257]),
            "call:fslib_equal_bounds": _call(fslib_threshold, bounded, 0.25, 0.25),
            "call:fslib_refusal": _call(fslib_threshold, bounded, 0.75, 0.25, error=fslib.FsValueError),
            "call:realrun_winding": _call(winding, patch_mask),
            "call:realrun_signed_zero": _call(lambda arr: rr.pattern_spectrum(framed(arr), [0, 1], native="off"),
                                             np.ones((5, 7), dtype=bool)),
            "call:realrun_refusal": _call(lambda arr: rr.contains(framed(arr), (0.5,)), patch_mask, error=ValueError),
            "call:realrun_default": _call(lambda arr: rr.centroid(rr.RunSet.from_dense(arr)), patch_mask),
            "call:tiling_refusal": _call(lambda arr: scale.process_tiled(ops.RT["identity"], arr, tile=0), bounded,
                                        error=ValueError),
            "call:tiling_whole_image": _call(lambda arr: scale.process_tiled(ops.RT["sobel_amp"], arr), bounded),
            "call:pipeline_refusal": _call(fs.run_pipeline, bounded, ["threshold", "gaussian"], fast=False,
                                           error=ValueError),
            "call:json_refusal": _call(fs.from_jsonable, {"fullseye_data_kind": "image", "version": -1},
                                      error=ValueError),
        }


def _measured_calls(rows, execution):
    """同じ実体を共有する ID も数える。Count IDs whose Python bodies execute, including aliases."""
    import algo
    import sys

    by_code = defaultdict(list)
    for row in rows:
        if row.tier == "algo":
            continue
        fn = row.function
        if inspect.isclass(fn):
            fn = fn.__init__
        while fn is not None:
            if code := getattr(fn, "__code__", None):
                cells = tuple(id(cell.cell_contents) for cell in (fn.__closure__ or ()))
                by_code[code].append((row.op_id, cells))
            fn = getattr(fn, "__wrapped__", None)

    ids = {row.op_id for row in rows}
    seen = set()

    def trace(frame, event, _arg):
        if event != "call":
            return
        code = frame.f_code
        if code is algo.run_algo.__code__:
            name = frame.f_locals.get("name")
            if isinstance(name, str):
                op_id = "algo:" + algo._DEPRECATED_ALGO_NAMES.get(name, name)
                if op_id in ids:
                    seen.add(op_id)
        if matches := by_code.get(code):
            cells = tuple(id(frame.f_locals[name]) for name in code.co_freevars)
            seen.update(op_id for op_id, bound in matches if bound == cells)

    previous = sys.getprofile()
    sys.setprofile(trace)
    try:
        return _calls()
    finally:
        sys.setprofile(previous)
        execution.update(shipped_ids=len(ids), executed_ids=len(seen),
                         executed_share=f"{len(seen) / len(ids):.2%}",
                         by_tier=dict(sorted(Counter(name.split(":", 1)[0] for name in seen).items())))


def capture(*, execution=None) -> dict:
    """出荷名・候補順・シグネチャ・実行結果。Capture shipped names, candidate order, signatures and call results."""
    import fullseye
    import ops

    if Path(fullseye.__file__).resolve().parent.parent != ROOT:
        raise ValueError(f"Expected Fullseye from {ROOT}, imported {fullseye.__file__}")
    tiers = defaultdict(list)
    rows = shipped_rows()
    for row in rows:
        if not callable(row.function):
            raise ValueError(f"Shipped operator is not callable: {row.op_id}")
        tiers[row.tier].append(row.op_id)
    snapshot = {f"population:{tier}": {"count": len(ids), "digest": _digest(ids)} for tier, ids in tiers.items()}
    names = sorted(set(fullseye.__all__))
    snapshot["population:public_names"] = {"count": len(names), "digest": _digest(names)}
    for name, fn in _signature_rows(rows):
        try:
            declared = _signature(fn)
            actual = _signature(fn, follow_wrapped=False)
            snapshot[f"signature:{name}"] = _digest([declared, actual])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Could not fingerprint the signature of {name}: {exc}") from exc

    # 選択可能性を固定し、ゲノム候補の順だけを調べる。
    # Fix dependency availability to inspect v1 candidate order without probing operators.
    kinds = sorted({op.in_kind for op in ops.REGISTRY} | {op.out_kind for op in ops.REGISTRY})
    with patch.object(ops, "op_available", return_value=True):
        for kind in kinds:
            names = [(op.name, op.out_kind) for op in ops._candidates(kind)]
            snapshot[f"genome:{kind}"] = {"count": len(names), "digest": _digest(names)}
    snapshot.update(_calls() if execution is None else _measured_calls(rows, execution))
    return snapshot


def compare(before, after) -> dict:
    """脱落や付加を含め、各セルを比較する。Compare every case, including missing and added cases."""
    if not isinstance(before, dict) or not before or not isinstance(after, dict) or not after:
        raise ValueError("Expected two nonempty quick fingerprint snapshots")
    differences = before.keys() ^ after.keys()
    differences.update(key for key in before.keys() & after.keys() if before[key] != after[key])
    return {"cases": len(after), "differences": sorted(differences)}
