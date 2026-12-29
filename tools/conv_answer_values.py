"""値・型・形状・フィールドを保存して比較する。Snapshot and compare values, types, shapes and fields."""

from collections import deque
from collections.abc import Iterator
from dataclasses import fields, is_dataclass
from datetime import date, datetime, time, timedelta
from enum import Enum
import inspect
from pathlib import PurePath
import re

import numpy as np


RELATIVE_TOLERANCE = 2.3e-10
_ADDRESS = re.compile(r"(?<= at )0x[0-9A-Fa-f]+(?=>)")
_LABEL_FIELDS = frozenset({"label", "labels", "labelimage", "labelvolume", "labels1d", "classes", "indices"})


def type_name(value):
    cls = type(value)
    return f"{cls.__module__}.{cls.__qualname__}"


def empty_answer(value):
    """空の応答を分類する。Classify empty answer values before type and shape comparison."""
    if value is None:
        return "None"
    if isinstance(value, np.ndarray) and value.size == 0:
        return "empty array"
    return None


def has_input(args, kw):
    """空配列に付く設定値を入力と数えない。An empty array stays empty when it has scalar settings."""
    def sizes(value):
        if isinstance(value, np.ndarray):
            yield value.size
        elif isinstance(value, (tuple, list, dict)):
            items = value.values() if isinstance(value, dict) else value
            if not items:
                yield 0
            for item in items:
                yield from sizes(item)

    inputs = (*args, *kw.values())
    if counts := list(sizes(inputs)):
        return any(counts)
    return any(value is not None and (not isinstance(value, (str, bytes)) or len(value)) for value in inputs)


def snapshot(value, text=str, *, _active=None):
    """1.4.0 比較器に沿って配列と構造を保持する。Keep arrays and structure as in the 1.4.0 comparison."""
    if value is None or type(value) in (bool, int, float, complex, bytes):
        return value
    if isinstance(value, np.dtype):
        return ("dtype", value.str, value.descr)
    if isinstance(value, str):
        return text(value)
    if isinstance(value, (PurePath, date, datetime, time, timedelta, range, slice, Enum)):
        return (type_name(value), text(str(value)))
    if isinstance(value, (bytearray, memoryview)):
        return (type_name(value), bytes(value))
    if inspect.isroutine(value) or inspect.isclass(value):
        return ("callable", value.__module__, value.__qualname__)

    active = set() if _active is None else _active
    key = id(value)
    kind = type_name(value)
    if key in active:
        return ("cycle", kind)
    active.add(key)

    def rec(item):
        return snapshot(item, text, _active=active)

    try:
        if isinstance(value, (np.ndarray, np.generic)):
            array = np.asarray(value)
            meta = (kind, array.shape, array.dtype.str, array.dtype.descr)
            if array.dtype.names:
                data = {name: rec(array[name]) for name in array.dtype.names}
            elif array.dtype.hasobject:
                data = tuple(rec(item) for item in array.flat)
            else:
                data = array.copy(order="C")
            if np.ma.isMaskedArray(value):
                return (meta, data, rec(value.mask), rec(value.fill_value))
            return (meta, data, rec(vars(value))) if getattr(value, "__dict__", None) else (meta, data)
        if isinstance(value, dict):
            # フィールド名と順番も観測値。Field names and their order are observable.
            return (kind, {rec(k): rec(v) for k, v in value.items()})
        if isinstance(value, (list, tuple, deque)):
            return (kind, tuple(rec(item) for item in value))
        if isinstance(value, (set, frozenset)):
            return (kind, tuple(sorted((rec(item) for item in value), key=repr)))
        if isinstance(value, np.random.Generator):
            return (kind, rec(value.bit_generator.state))
        if kind.startswith("scipy.sparse.") and hasattr(value, "tocoo"):
            sparse = value.tocoo()
            return (kind, value.shape, rec(sparse.data), rec(sparse.row), rec(sparse.col))
        if kind.startswith("PIL.") and hasattr(value, "tobytes"):
            return (kind, value.mode, value.size, value.tobytes(), rec(value.info))
        if kind == "builtins.Font" and hasattr(value, "getsize"):
            return (kind, value.family, value.style, value.ascent, value.descent, rec(value.getsize("Fullseye")))
        if kind.startswith("torch.") and hasattr(value, "detach"):
            return (kind, rec(value.detach().cpu().numpy()))
        if kind.startswith("pandas.") and hasattr(value, "to_dict"):
            return (kind, rec(list(value.columns)), rec(list(value.index)), tuple(map(str, value.dtypes)),
                    rec(value.to_numpy()))
        if kind.startswith("scipy.spatial.") and hasattr(value, "data"):
            return (kind, rec(value.data), rec(value.indices), rec(value.boxsize))
        if kind == "selectcond.Selection":
            # 評価キャッシュは object id を鍵にする。Compare the public record and explanations, not cache keys.
            return (kind, rec(value.to_dict()), rec(value.reasons()))
        if isinstance(value, Iterator):
            raise TypeError(f"Unbounded iterator result {kind}")
        if is_dataclass(value):
            return (kind, {field.name: rec(getattr(value, field.name)) for field in fields(value)})
        if hasattr(value, "__dict__"):
            return (kind, rec(vars(value)))
        slots = [slot for cls in type(value).__mro__ for slot in _slots(cls)
                 if slot not in {"__dict__", "__weakref__"}]
        if slots:
            return (kind, {slot: rec(getattr(value, slot)) for slot in slots if hasattr(value, slot)})
        raise TypeError(f"No value snapshot for {kind}")
    finally:
        active.remove(key)


def _slots(cls):
    slots = vars(cls).get("__slots__", ())
    return (slots,) if isinstance(slots, str) else slots


def normalizer(root, scratch):
    """実行ごとのルートパスだけを揃える。Normalize the two per-run root paths."""
    replacements = [(str(scratch), "<scratch>"), (str(root), "<tree>")]

    def normalize(value):
        for path, marker in replacements:
            for spelling in (path, path.replace("\\", "/"), path.replace("\\", "\\\\")):
                value = value.replace(spelling, marker)
        return value

    return normalize


def exception(exc, text):
    return (type_name(exc), text(_ADDRESS.sub("<address>", str(exc))))


def _same_float(a, b, exact):
    # 相対誤差は要素ごと。NaN 位置、無限大と符号付きゼロは保存する。
    # Compare elementwise relative error. Preserve NaN positions, infinities and signed zero.
    with np.errstate(all="ignore"):
        equal = (a == b) | (np.isnan(a) & np.isnan(b))
        zeros = (a == 0) & (b == 0)
        signed_equal = equal & (~zeros | (np.signbit(a) == np.signbit(b)))
        if exact:
            return bool(np.all(signed_equal))
        relative = np.abs(a - b) / np.maximum(np.abs(a), np.abs(b))
        close = np.isfinite(a) & np.isfinite(b) & (relative < RELATIVE_TOLERANCE)
        return bool(np.all(signed_equal | close))


def difference(a, b, path="$", *, exact=False):
    """最初に違うフィールドを返す。Return the path of the first mismatch, or None."""
    if type(a) is not type(b):
        return path + " (type)"
    if isinstance(a, np.ndarray):
        if a.shape != b.shape:
            return path + " (shape)"
        if a.dtype != b.dtype:
            return path + " (dtype)"
        if a.dtype.kind == "c":
            same = _same_float(a.real, b.real, exact) and _same_float(a.imag, b.imag, exact)
        elif a.dtype.kind == "f":
            same = _same_float(a, b, exact)
        else:
            same = a.tobytes() == b.tobytes()
        return None if same else path
    if type(a) in (float, complex):
        return None if _same_float(a.real, b.real, exact) and _same_float(a.imag, b.imag, exact) else path
    if isinstance(a, dict):
        left, right = list(a), list(b)
        if len(left) != len(right) or any(difference(x, y, exact=True) for x, y in zip(left, right)):
            return path + " (fields)"
        for x, y in zip(left, right):
            if diff := difference(a[x], b[y], f"{path}.{x}", exact=exact or x in _LABEL_FIELDS):
                return diff
    elif isinstance(a, (tuple, list)):
        if len(a) != len(b):
            return path + " (length)"
        for i, (x, y) in enumerate(zip(a, b)):
            if diff := difference(x, y, f"{path}[{i}]", exact=exact):
                return diff
    elif a != b:
        return path
    return None
