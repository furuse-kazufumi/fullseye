# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""jsonio — typed results <-> JSON, one bridge per sort, bit-exact round trips.

Every op returns a *sort* (``image`` / ``region`` / ``points`` / ``contour`` /
``feature`` / ``matrix`` / ``signal`` / ...). Those values are NumPy arrays and
small dicts, which is right for the next op and wrong for a file, a log line, an
LLM or another process. This module gives each sort **one** JSON form and one
way back, with three rules:

1. **Self-describing.** The envelope names the sort, so ``from_json`` needs no
   hint: ``{"fullseye_sort": "points", "version": 1, ...}``.
2. **Bit-exact.** Float arrays travel as base64 of little-endian float64
   (``"encoding": "b64f64"``); booleans and integers likewise (``b64u8`` /
   ``b64i64``). ``to_json`` → ``from_json`` reproduces the array to the last
   bit, and the tests demand it for every sort with the same probes the op
   gates use. A human-readable ``"encoding": "list"`` is available for small
   values (``readable=True``); it is also exact because Python's ``repr`` of
   a float is the shortest round-tripping decimal. A float array holding
   NaN / inf travels as bytes even then (JSON has no such tokens), and complex
   arrays are refused rather than silently reduced to their real part.
3. **Fail-closed.** An unknown sort, a value that does not fit the sort's
   shape, or an envelope with the wrong version raises ``ValueError`` — nothing
   is guessed from the array's shape alone (a ``(4,)`` is a Stokes vector or a
   bbox depending on who made it).

Sorts covered (2-D registry + typed ledgers' common vocabulary):

===============  ===========================================  ===================
sort             Python value                                 JSON payload
===============  ===========================================  ===================
image, image2d   (H, W) float                                 array
region, mask     (H, W) 0/1 float or bool                     row-major run-length (``runs``)
color, rgb,      (H, W, 3) float                              array
rgbimage
volume           (D, H, W) float                              array
rgbvolume        (D, H, W, 3) float                           array
polsweep         (4, H, W) float                              array
points,          (N, k) float, k >= 2                         array
keypoints
pairs            (N, 2) real coordinate pairs                array
signal, counts,  (N,) float                                   array
vector
matrix           (R, C) float                                 array
stokes           (4,) float                                   array
feature, scalar  float                                        number
contour          ``{"shape": (H, W), "cs": [(N_i, 2) ...]}``  shape + list of arrays
table            JSON-native list / dict (arrays inside are   as is, arrays converted
                 converted to lists; NaN / inf as
                 ``{"$nonfinite": "nan"}``, version 2)
===============  ===========================================  ===================

Not covered on purpose: ``match`` (the registry carries 3- and 4-element
conventions side by side; a JSON form would freeze one of them — the
convention has to be unified first), and opaque handles.
"""
from __future__ import annotations

import base64
import json
import math

import numpy as np

from _data_kind import (MISSING as _MISSING, _kind_keywords,
                        _resolve_alias as _resolve_alias, _warn_legacy as _warn_legacy)
from arrayform import FPFH_CONVENTION_KEY
from json_safety import reject_duplicate_keys

__all__ = ["JSON_DATA_KINDS", "to_jsonable", "to_json", "from_jsonable", "from_json",
           "save_json", "load_json", "to_json_lines", "from_json_lines",
           "is_envelope", "as_value", "apply_json"]
__all__.append("JSON_SORTS")  # Provided by __getattr__ / 旧定数は属性フックから返す。

VERSION = 1
#: a table holding NaN / inf only: a reader that does not know the tag refuses the envelope instead of
#: handing the tag on as data. Every other envelope stays version 1, byte for byte.
VERSION_NONFINITE_TABLE = 2
#: ユーザーのタグをエスケープする表 / Tables that escape a user's tag key.
VERSION_ESCAPED_TABLE = 3
_NONFINITE_KEY = "$nonfinite"
_NONFINITE = {"nan": math.nan, "inf": math.inf, "-inf": -math.inf}

#: sort -> (canonical family, expected ndim or None, trailing shape constraint)
_ARRAY_SORTS = {
    "image": ("array", 2, None), "image2d": ("array", 2, None),
    "color": ("array", 3, 3), "rgb": ("array", 3, 3), "rgbimage": ("array", 3, 3),
    "volume": ("array", 3, None), "rgbvolume": ("array", 4, 3), "polsweep": ("array", 3, None),
    "points": ("array", 2, None), "keypoints": ("array", 2, None), "pairs": ("array", 2, 2),
    "signal": ("array", 1, None), "counts": ("array", 1, None), "vector": ("array", 1, None),
    "matrix": ("array", 2, None), "stokes": ("array", 1, 4),
}
_SPECIAL_SORTS = ("region", "mask", "feature", "scalar", "contour", "table")
JSON_DATA_KINDS = tuple(sorted(list(_ARRAY_SORTS) + list(_SPECIAL_SORTS)))

_LEGACY_TAG = "fullseye_sort"
_DATA_KIND_TAG = "fullseye_data_kind"


def __dir__():
    return sorted(set(globals()) | {"JSON_SORTS"})


def __getattr__(name):
    if name == "JSON_SORTS":
        _warn_legacy(name, "JSON_DATA_KINDS")
        return JSON_DATA_KINDS
    raise AttributeError(name)


# --------------------------------------------------------------------------- #
# array <-> payload                                                            #
# --------------------------------------------------------------------------- #
def _encode_array(a, readable):
    a = np.ascontiguousarray(a)
    if a.dtype.kind not in "biuf":
        # complex used to lose its imaginary part silently (astype "<f8"); strings /
        # objects have no array form here either. Refuse rather than guess.
        raise ValueError("to_jsonable: cannot encode a %s array (bool / int / float only)"
                         % a.dtype)
    if a.dtype == np.bool_:
        enc, arr = "b64u8", a.astype(np.uint8)
    elif np.issubdtype(a.dtype, np.integer):
        enc, arr = "b64i64", a.astype("<i8")
    else:
        enc, arr = "b64f64", a.astype("<f8")
    # JSON has no NaN / inf token (to_json uses allow_nan=False), so a non-finite
    # float array travels as bytes even when readable=True was asked for.
    if readable and not (enc == "b64f64" and not np.isfinite(arr).all()):
        # a.tolist(), not arr.tolist(): a uint64 above 2**63 must not wrap negative
        return {"encoding": "list", "dtype": str(a.dtype), "shape": list(a.shape),
                "data": a.tolist()}
    return {"encoding": enc, "dtype": str(a.dtype), "shape": list(a.shape),
            "data": base64.b64encode(arr.tobytes()).decode("ascii")}


#: which dtype kinds each encoding may declare (anything else is a forged envelope)
_ENC_KINDS = {"list": "biuf", "b64f64": "f", "b64i64": "iu", "b64u8": "bu"}


def _envelope_dtype(p, enc, name, default):
    d = p.get("dtype", default)
    if d is None:
        return None
    try:
        dt = np.dtype(d)
    except (TypeError, ValueError):
        raise ValueError("%s: envelope dtype %r is not a dtype" % (name, d)) from None
    if dt.kind not in _ENC_KINDS[enc]:
        raise ValueError("%s: envelope dtype %r is not allowed for encoding %r"
                         % (name, d, enc))
    return dt


def _payload_shape(p, name):
    shp = p["shape"]
    if not isinstance(shp, (list, tuple)) or not all(
            isinstance(s, int) and not isinstance(s, bool) and s >= 0 for s in shp):
        raise ValueError("%s: shape must be a list of non-negative ints, got %r" % (name, shp))
    return tuple(shp)


def _contour_shape(p, name):
    """Validate an image-backed contour shape; 輪郭の正の画像寸法を検証する。"""
    shape = _payload_shape(p, name)
    if len(shape) != 2 or any(size <= 0 for size in shape):
        raise ValueError("%s: contour shape must contain two positive ints, got %r"
                         % (name, shape))
    return shape


def _cast_exact(arr, dt, name):
    """Cast *arr* to *dt* only if every value survives (range / precision check)."""
    with np.errstate(all="ignore"):
        try:
            out = arr.astype(dt)
        except (OverflowError, ValueError):
            raise ValueError("%s: values do not fit dtype %s" % (name, dt)) from None
        back = out.astype(arr.dtype)
    if not np.array_equal(back, arr, equal_nan=arr.dtype.kind == "f"):
        raise ValueError("%s: values do not fit dtype %s exactly" % (name, dt))
    return out


#: a float in an integer list is accepted only if it is integral and no larger than this: below it
#: every integer has exactly one float64, above it a JSON float may already have been rounded
_EXACT_FLOAT_INT = 2 ** 53


def _exact_int_list(data, dt, shape, n, name):
    """Decode a readable integer list with Python ints (no float64 on the way).

    ★2026-11-04 external audit I1: ``np.asarray([0, 2**63 + 1])`` infers float64 (the two ints do
    not share an int64 / uint64 type), so ``2**63 + 1`` became ``2**63`` *before* the exactness
    check, which then compared two already-rounded arrays and passed. Every element is now checked
    as a Python int against the dtype's range; a float is accepted only when it is integral and
    ``|x| <= 2**53`` (a hand-written ``3.0``), never a large or fractional one."""
    try:
        obj = np.asarray(data, dtype=object)
    except (TypeError, ValueError):
        raise ValueError("%s: list data is not a numeric array" % name) from None
    if obj.size != n:
        raise ValueError("%s: list data has %d values, envelope shape %r wants %d"
                         % (name, obj.size, shape, n))
    info = np.iinfo(dt)
    vals = []
    for x in obj.reshape(-1).tolist():
        if isinstance(x, bool):
            x = int(x)
        elif isinstance(x, int):
            pass
        elif isinstance(x, float):
            if not (np.isfinite(x) and x.is_integer() and abs(x) <= _EXACT_FLOAT_INT):
                raise ValueError("%s: %r is not an exact integer for dtype %s" % (name, x, dt))
            x = int(x)
        else:
            raise ValueError("%s: list data must hold numbers, got %s" % (name, type(x).__name__))
        if not info.min <= x <= info.max:
            raise ValueError("%s: values do not fit dtype %s" % (name, dt))
        vals.append(x)
    return np.array(vals, dtype=dt).reshape(shape)


def _decode_array(p, name="value"):
    if not isinstance(p, dict) or "encoding" not in p or "shape" not in p or "data" not in p:
        raise ValueError("%s: array payload needs encoding / shape / data" % name)
    shape = _payload_shape(p, name)
    enc = p["encoding"]
    if enc not in _ENC_KINDS:
        raise ValueError("%s: unknown encoding %r" % (name, enc))
    if enc == "list":
        dt = _envelope_dtype(p, enc, name, "float64")
        if dt.kind in "iu":
            n = math.prod(shape)
            return _exact_int_list(p["data"], dt, shape, n, name)
        try:
            raw = np.asarray(p["data"])
        except (TypeError, ValueError):
            raise ValueError("%s: list data is not a numeric array" % name) from None
        n = math.prod(shape)
        if raw.size != n:
            raise ValueError("%s: list data has %d values, envelope shape %r wants %d"
                             % (name, raw.size, shape, n))
        if raw.size and raw.dtype.kind not in "biuf":
            # strings ("1.5", "nan") / objects used to be coerced by the envelope dtype
            raise ValueError("%s: list data must hold numbers, got %s" % (name, raw.dtype))
        if raw.size == 0:
            return np.zeros(shape, dtype=dt)            # an empty (0, 2) lists as [] — shape restores it
        return _cast_exact(raw, dt, name).reshape(shape)
    dt = {"b64f64": "<f8", "b64i64": "<i8", "b64u8": "u1"}[enc]
    want = _envelope_dtype(p, enc, name, None)
    try:
        raw = base64.b64decode(p["data"], validate=True)
    except (TypeError, ValueError):
        raise ValueError("%s: data is not base64" % name) from None
    n = math.prod(shape)
    if len(raw) % np.dtype(dt).itemsize:
        raise ValueError("%s: %d bytes is not a whole number of %s values" % (name, len(raw), dt))
    arr = np.frombuffer(raw, dtype=dt)
    if arr.size != n:
        raise ValueError("%s: %d values in data, shape %r wants %d" % (name, arr.size, shape, n))
    arr = arr.reshape(shape).copy()
    if enc == "b64u8" and want is not None and want.kind == "b":
        if arr.size and arr.max() > 1:
            raise ValueError("%s: bool data holds values other than 0 / 1" % name)
        arr = arr.astype(bool)
    elif enc == "b64i64" and want is not None:
        if want == np.dtype(np.uint64):
            arr = arr.astype(np.uint64)                # the writer wrapped uint64 into int64; undo it
        else:
            arr = _cast_exact(arr, want, name)
    elif enc == "b64f64" and want is not None and want != arr.dtype:
        # ★2026-11-05 redteam I17: a float32 / float16 array travels as float64 bytes (exact), but
        # came back float64 while the readable "list" form restored float32 -- the same value
        # had two dtypes depending on readable=. Restore the declared dtype, only when every
        # value survives the cast (a forged float32 over float64-only values is refused).
        arr = _cast_exact(arr, want, name)
    return arr


def _rle_encode(mask):
    """Row-major run lengths of a 0/1 mask: ``[len0, len1, len0, ...]`` starting with a
    run of zeros (possibly empty). Total = H*W."""
    flat = np.asarray(mask).reshape(-1) > 0.5
    if flat.size == 0:
        return []
    change = np.flatnonzero(np.diff(flat.astype(np.int8))) + 1
    bounds = np.concatenate(([0], change, [flat.size]))
    runs = np.diff(bounds).tolist()
    if flat[0]:
        runs = [0] + runs
    return [int(r) for r in runs]


def _check_declared(shape, itemsize, name, max_bytes=None, max_pixels=None):
    """Refuse a declared *shape* that exceeds the caller's limits -- BEFORE anything is allocated.

    ★2026-11-05(敵対的検証 C10): a region envelope is run-length encoded, so a ~100-byte request
    ``{"shape": [6000, 6000], "runs": [36000000]}`` made the decoder allocate 288 MB of float64 and
    only then did the MCP handle store compare it with ``mcp_handle_max_bytes``. ``None`` = no
    limit (the library default); the MCP server passes its own limits."""
    n = math.prod(int(s) for s in shape)
    if max_pixels is not None and n > max_pixels:
        raise ValueError("%s: declared shape %r is %d values, above the limit %d"
                         % (name, tuple(shape), n, max_pixels))
    if max_bytes is not None and n * itemsize > max_bytes:
        raise ValueError("%s: declared shape %r needs %d bytes, above the limit %d"
                         % (name, tuple(shape), n * itemsize, max_bytes))
    return n


def _rle_decode(runs, shape):
    h, w = (int(shape[0]), int(shape[1]))
    total = h * w
    # checked on the run list first (O(len(runs))): a mismatched envelope allocates nothing
    covered = sum(int(r) for r in runs)
    if covered > total or any(int(r) < 0 for r in runs):
        raise ValueError("region: run lengths do not fit %dx%d" % (h, w))
    if covered != total:
        raise ValueError("region: runs cover %d of %d pixels" % (covered, total))
    out = np.zeros(total, dtype=np.float64)
    pos, val = 0, 0.0
    for r in runs:
        r = int(r)
        if r < 0 or pos + r > total:
            raise ValueError("region: run lengths do not fit %dx%d" % (h, w))
        if val:
            out[pos:pos + r] = 1.0
        pos += r
        val = 1.0 - val
    if pos != total:
        raise ValueError("region: runs cover %d of %d pixels" % (pos, total))
    return out.reshape(h, w)


def _jsonable_scalar_tree(v, found, *, escape=False):
    """表の値を変換し、タグの衝突を記録する / Encode table values and record tag collisions."""
    if isinstance(v, dict):
        obj = {str(k): _jsonable_scalar_tree(x, found, escape=escape) for k, x in v.items()}
        if _NONFINITE_KEY in obj:
            found.add("key")
            if escape:
                return {_NONFINITE_KEY: obj}
        return obj
    if isinstance(v, (list, tuple)):
        return [_jsonable_scalar_tree(x, found, escape=escape) for x in v]
    if isinstance(v, np.ndarray):
        return _jsonable_scalar_tree(v.tolist(), found, escape=escape)
    if isinstance(v, np.dtype) and v == np.dtype(v.str) and v.metadata is None:
        return v.str
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return _jsonable_scalar_tree(float(v), found, escape=escape)
    if isinstance(v, float) and not math.isfinite(v):
        found.add("value")
        return {_NONFINITE_KEY: "nan" if math.isnan(v) else ("inf" if v > 0 else "-inf")}
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    # PPF の圧縮表を通常の配列の表に変換する。 / Encode the compact PPF index as a table of arrays.
    from ppf import _PPFTable
    if isinstance(v, _PPFTable):
        return _jsonable_scalar_tree({"keys": v.keys, "offsets": v.offsets,
                                      "model_indices": v.model_indices, "alphas": v.alphas}, found)
    raise ValueError("table: cannot serialise a %s" % type(v).__name__)


def _restore_nonfinite(v, *, escape=False):
    """数値タグを復元し、不正なタグは拒否する / Decode number tags and refuse malformed entries."""
    if isinstance(v, dict):
        if _NONFINITE_KEY in v:
            tag = v[_NONFINITE_KEY]
            if len(v) == 1:
                if isinstance(tag, str) and tag in _NONFINITE:
                    return _NONFINITE[tag]
                if escape and isinstance(tag, dict) and _NONFINITE_KEY in tag:
                    return {k: _restore_nonfinite(x, escape=True) for k, x in tag.items()}
            raise ValueError("from_jsonable: table has a malformed %s entry" % _NONFINITE_KEY)
        return {k: _restore_nonfinite(x, escape=escape) for k, x in v.items()}
    if isinstance(v, list):
        return [_restore_nonfinite(x, escape=escape) for x in v]
    return v


# --------------------------------------------------------------------------- #
# public                                                                       #
# --------------------------------------------------------------------------- #
@_kind_keywords(sort="data_kind")
def to_jsonable(value, data_kind, readable=False):
    """Build a JSON envelope for *value* of *data_kind* / データ種を指定して JSON の封筒を作る。"""
    if data_kind not in JSON_DATA_KINDS:
        raise ValueError("to_jsonable: data kind %r has no JSON bridge (have %s)" % (data_kind, JSON_DATA_KINDS))
    if not isinstance(value, np.ndarray) and type(value).__name__ == "Image" and hasattr(value, "array"):
        value = value.array          # fullseye.Image は配列の器(2026-09-20、GenSpark 第 49 報 N171)
    # Continue writing the established file tag / 保存には従来の鍵を使い続ける。
    env = {_LEGACY_TAG: data_kind, "version": VERSION}
    if data_kind in _ARRAY_SORTS:
        _, ndim, last = _ARRAY_SORTS[data_kind]
        a = np.asarray(value)
        if a.ndim != ndim:
            raise ValueError("to_jsonable: %s must be %d-D, got shape %r" % (data_kind, ndim, a.shape))
        if last is not None and a.shape[-1] != last:
            raise ValueError("to_jsonable: %s must have a last axis of %d, got shape %r"
                             % (data_kind, last, a.shape))
        if a.dtype == object:
            raise ValueError("to_jsonable: %s is an object array" % data_kind)
        if np.issubdtype(a.dtype, np.floating) and not np.isfinite(a).all():
            env["nonfinite"] = True                 # said, not hidden: JSON has no NaN/inf
        env["payload"] = _encode_array(a, readable)
        if (convention := (a.dtype.metadata or {}).get(FPFH_CONVENTION_KEY)) is not None:
            env[FPFH_CONVENTION_KEY] = convention
        return env
    if data_kind in ("region", "mask"):
        a = np.asarray(value)
        if a.ndim != 2:
            raise ValueError("to_jsonable: %s must be 2-D, got shape %r" % (data_kind, a.shape))
        env["payload"] = {"encoding": "rle", "shape": list(a.shape), "runs": _rle_encode(a)}
        return env
    if data_kind in ("feature", "scalar"):
        try:
            f = float(value)
        except (TypeError, ValueError):
            raise ValueError("to_jsonable: %s must be a number, got %r" % (data_kind, type(value).__name__)) from None
        env["payload"] = {"value": f if np.isfinite(f) else repr(f)}
        return env
    if data_kind == "contour":
        if not isinstance(value, dict) or "cs" not in value or "shape" not in value:
            raise ValueError("to_jsonable: contour must be {'shape': (H, W), 'cs': [arrays]}")
        cs = []
        for c in value["cs"]:
            a = np.asarray(c)
            if a.dtype.kind not in "biuf":
                raise ValueError("to_jsonable: contour points must be real numbers, got %s" % a.dtype)
            a = a.astype(np.float64)
            if a.ndim != 2 or a.shape[1] != 2:
                raise ValueError("to_jsonable: each contour must be (N, 2), got %r" % (a.shape,))
            cs.append(_encode_array(a, readable))
        shape = _contour_shape(value, "to_jsonable: contour")
        env["payload"] = {"shape": list(shape), "cs": cs}
        return env
    if data_kind == "table":
        found = set()
        env["payload"] = _jsonable_scalar_tree(value, found)
        if "value" in found:
            env["version"] = VERSION_NONFINITE_TABLE
            if "key" in found:
                env["payload"] = _jsonable_scalar_tree(value, found, escape=True)
                env["version"] = VERSION_ESCAPED_TABLE
            env["nonfinite"] = True
        return env
    raise ValueError("to_jsonable: unhandled sort %r" % data_kind)       # pragma: no cover


@_kind_keywords(sort="data_kind")
def to_json(value, data_kind, readable=False, indent=None):
    """``json.dumps`` of :func:`to_jsonable`. ``allow_nan=False``: a non-finite
    array is flagged in the envelope and travels as bytes, never as a bare NaN token.

    データ種を指定して JSON 文字列にする。非有限な配列はバイト表現になる。
    """
    return json.dumps(to_jsonable(value, data_kind, readable=readable), ensure_ascii=False,
                      allow_nan=False, indent=indent)


def from_jsonable(env, *, max_bytes=None, max_pixels=None):
    """Inverse of :func:`to_jsonable`: ``(value, sort)``. Fail-closed on a bad envelope.

    ``max_bytes`` / ``max_pixels`` (default ``None`` = no limit): refuse an array / region whose
    **declared** shape exceeds them, before it is decoded -- a run-length region is otherwise a
    tiny request for an H*W float64 allocation. A server reading untrusted envelopes passes its
    limits (the MCP server passes ``mcp_handle_max_bytes`` / ``mcp_stack_max_pixels``)."""
    if not isinstance(env, dict) or not (_LEGACY_TAG in env or _DATA_KIND_TAG in env):
        raise ValueError("from_jsonable: not a fullseye envelope (no data kind tag)")
    data_kind = _resolve_alias(_LEGACY_TAG, _DATA_KIND_TAG, env.get(_LEGACY_TAG, _MISSING),
                               env.get(_DATA_KIND_TAG, _MISSING))
    version = env.get("version")
    tagged = (type(version) is int and version in (VERSION_NONFINITE_TABLE, VERSION_ESCAPED_TABLE)
              and data_kind == "table")
    if not tagged and (type(env.get("version")) is not int or env.get("version") != VERSION):
        raise ValueError("from_jsonable: envelope version %r, this reader knows %d"
                         % (env.get("version"), VERSION))
    sort = data_kind
    if sort not in JSON_DATA_KINDS:
        raise ValueError("from_jsonable: unknown sort %r" % (sort,))
    p = env.get("payload")
    if sort in _ARRAY_SORTS:
        if (max_bytes is not None or max_pixels is not None) and isinstance(p, dict) and "shape" in p:
            _check_declared(_payload_shape(p, sort), 8, sort, max_bytes, max_pixels)
        a = _decode_array(p, sort)
        _, ndim, last = _ARRAY_SORTS[sort]
        if a.ndim != ndim or (last is not None and a.shape[-1] != last):
            raise ValueError("from_jsonable: %s payload has shape %r" % (sort, a.shape))
        if FPFH_CONVENTION_KEY in env:
            convention = env[FPFH_CONVENTION_KEY]
            if not isinstance(convention, str) or a.dtype.kind != "f":
                raise ValueError("from_jsonable: invalid FPFH convention. Recompute the descriptors.")
            a = a.view(np.dtype(a.dtype, metadata={FPFH_CONVENTION_KEY: convention}))
        return a, sort
    if sort in ("region", "mask"):
        if not isinstance(p, dict) or p.get("encoding") != "rle":
            raise ValueError("from_jsonable: %s payload must be rle" % sort)
        if "runs" not in p or "shape" not in p:
            raise ValueError("from_jsonable: %s payload needs shape and runs" % sort)
        shp = _payload_shape(p, sort)
        if len(shp) != 2:
            raise ValueError("from_jsonable: %s shape must be (H, W), got %r" % (sort, shp))
        runs = p["runs"]
        if not isinstance(runs, list) or not all(
                isinstance(r, int) and not isinstance(r, bool) for r in runs):
            raise ValueError("from_jsonable: %s runs must be a list of ints" % sort)
        _check_declared(shp, 8, "from_jsonable: %s" % sort, max_bytes, max_pixels)
        return _rle_decode(runs, shp), sort
    if sort in ("feature", "scalar"):
        if not isinstance(p, dict) or "value" not in p:
            raise ValueError("from_jsonable: %s payload needs a value" % sort)
        v = p["value"]
        if isinstance(v, str):
            try:
                v = float(v)                               # "nan" / "inf" written by repr
            except ValueError:
                raise ValueError("from_jsonable: %s value %r is not a number" % (sort, v)) from None
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError("from_jsonable: %s payload must be a number" % sort)
        if isinstance(v, int) and (v.bit_length() > 1023 or int(float(v)) != v):
            raise ValueError("from_jsonable: %s value has %d bits and does not fit a decimal number exactly (whole numbers are exact up "
                             "to 2**53)" % (sort, v.bit_length()))
        return float(v), sort
    if sort == "contour":
        if not isinstance(p, dict) or "cs" not in p or "shape" not in p:
            raise ValueError("from_jsonable: contour payload needs shape and cs")
        if not isinstance(p["cs"], list):
            raise ValueError("from_jsonable: contour cs must be a list")
        shape = _contour_shape(p, "from_jsonable: contour")
        declared = _check_declared(shape, 8, "from_jsonable: contour", max_bytes, max_pixels)
        for index, payload in enumerate(p["cs"]):
            point_shape = _payload_shape(payload, "from_jsonable: contour cs[%d]" % index)
            if len(point_shape) != 2 or point_shape[1] != 2:
                raise ValueError("from_jsonable: each contour must be (N, 2), got %r" % (point_shape,))
            declared += _check_declared(
                point_shape, 8, "from_jsonable: contour cs[%d]" % index, max_bytes, max_pixels)
            if max_pixels is not None and declared > max_pixels:
                raise ValueError("from_jsonable: contour needs %d values, above the limit %d"
                                 % (declared, max_pixels))
            if max_bytes is not None and declared * 8 > max_bytes:
                raise ValueError("from_jsonable: contour needs %d bytes, above the limit %d"
                                 % (declared * 8, max_bytes))
        cs = [_decode_array(c, "contour") for c in p["cs"]]
        for c in cs:
            if c.ndim != 2 or c.shape[1] != 2:
                raise ValueError("from_jsonable: each contour must be (N, 2), got %r" % (c.shape,))
        return {"shape": shape, "cs": cs}, sort
    if sort == "table":
        return (_restore_nonfinite(p, escape=version == VERSION_ESCAPED_TABLE) if tagged else p), sort
    raise ValueError("from_jsonable: unhandled sort %r" % sort)     # pragma: no cover


def from_json(text, *, max_bytes=None, max_pixels=None, strict=False):
    """``(value, sort)`` from a JSON string written by :func:`to_json` (limits as in
    :func:`from_jsonable`).  With ``strict=True``, duplicate object keys are
    rejected at the JSON boundary; the default preserves the public API's
    historical last-key-wins behaviour."""
    try:
        kwargs = {"object_pairs_hook": reject_duplicate_keys} if strict else {}
        env = json.loads(text, **kwargs)
    except (TypeError, ValueError) as exc:
        raise ValueError("from_json: not JSON (%s)" % exc) from None
    return from_jsonable(env, max_bytes=max_bytes, max_pixels=max_pixels)


# --------------------------------------------------------------------------- #
# convenience: files and lists (JSON is used in many places)                   #
# --------------------------------------------------------------------------- #
@_kind_keywords(sort="data_kind")
def save_json(value, data_kind, path, *, readable=False, indent=None):
    """Write ``to_json(value, data_kind)`` to *path* / データ種と値を JSON ファイルに保存する。"""
    from argcheck import check_path_order
    from defs_io import write_output

    check_path_order("save_json", path, value, "value", path_first=False, between=", data_kind")
    text = to_json(value, data_kind, readable=readable, indent=indent)

    def writer(destination):
        with open(destination, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)

    return write_output(path, writer)


def load_json(path):
    """Read a file written by :func:`save_json` / :func:`to_json` and return ``(value, sort)``."""
    with open(path, encoding="utf-8") as fh:
        return from_json(fh.read())


def to_json_lines(items, *, readable=False):
    """A JSON Lines string for an iterable of ``(value, sort)`` pairs: one compact
    envelope per line. Good for a ledger of per-object results (bboxes, features,
    contours) that grows a row at a time and appends to a log."""
    out = []
    for pair in items:
        try:
            value, sort = pair
        except (TypeError, ValueError):
            raise ValueError("to_json_lines: each item must be a (value, sort) pair") from None
        out.append(to_json(value, sort, readable=readable, indent=None))
    return "\n".join(out)


def from_json_lines(text):
    """Inverse of :func:`to_json_lines`: a list of ``(value, sort)``. Blank lines are
    skipped; a non-blank line that is not a valid envelope fails closed."""
    items = []
    for i, line in enumerate(text.splitlines()):
        if not line.strip():
            continue
        try:
            items.append(from_json(line))
        except ValueError as exc:
            raise ValueError("from_json_lines: line %d is not a valid envelope (%s)" % (i + 1, exc)) from None
    return items


def is_envelope(x):
    """True if *x* is (or parses to) a fullseye JSON envelope — a dict with a
    data-kind tag, or its JSON string. / データ種の鍵がある辞書か、その JSON 文字列を見つける。"""
    if isinstance(x, dict):
        return _LEGACY_TAG in x or _DATA_KIND_TAG in x
    if isinstance(x, (bytes, str)):
        s = x.decode("utf-8", "ignore") if isinstance(x, bytes) else x
        head = s.lstrip()[:200]
        if not head.startswith("{") or not (_LEGACY_TAG in head or _DATA_KIND_TAG in head):
            return False                                # cheap reject before json.loads
        try:
            obj = json.loads(s)
        except ValueError:
            return False
        return isinstance(obj, dict) and is_envelope(obj)
    return False


def as_value(x):
    """Coerce an argument that may be a typed value **or its JSON envelope** into the
    value. Pass anything through :func:`as_value` at a function boundary to let it
    accept both: a fullseye envelope (a JSON string or a jsonable dict) is decoded to
    its value (the sort is dropped); everything else — a NumPy array, a plain string,
    a number — is returned unchanged. A string or dict that *looks* like a fullseye
    envelope but is malformed fails closed (so a typo is an error, not a silent pass)."""
    if is_envelope(x):
        return (from_json(x) if isinstance(x, (bytes, str)) else from_jsonable(x))[0]
    return x


def apply_json(image, name, a=0.5, b=0.5, *, readable=False, indent=None, **kw):
    """Run any op with JSON on both ends — the "JSON version" of :func:`fullseye.apply`.

    *image* may be a typed value **or** a fullseye JSON envelope (a JSON string or a
    jsonable dict, decoded via :func:`as_value`), so the whole call can be driven from
    JSON. The op runs through :func:`fullseye.apply`, and the result is returned as a
    JSON envelope string, its sort taken from the registry (``find_op(name).out_sort``).
    Extra keyword args (``device``, ``on_error``, ``fast`` …) pass straight through.

    Fail-closed: an unknown op is refused, and an out sort with no JSON bridge (e.g.
    ``match``, or an opaque handle sort) raises — the result is not guessed into JSON.
    Round-trips with :func:`from_json`."""
    import api                                                   # lazy: avoid import cycle at package init

    op = api.find_op(name)
    if op is None:
        hint = ""
        try:
            hint = api._did_you_mean(name)
        except Exception:  # noqa: BLE001 - preserve the original fail-closed error
            pass
        raise ValueError("apply_json: unknown op %r%s" % (name, hint))
    out = api.apply(as_value(image), name, a, b, **kw)
    return to_json(out, op.out_kind, readable=readable, indent=indent)
