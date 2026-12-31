"""Checks of arguments that several modules share: one body for one behaviour.

複数のモジュールが使う引数の検査。中身が同じだった内部の関数を 1 か所に集めた物(2026-12-27)。
似た名前の物は、断る時の文か受ける範囲が違う。エラー文は利用者に見えるので、片方に寄せない。
Internal: not part of the public interface.
"""
from __future__ import annotations

import math
import os
import re

import numpy as np


def describe_argument(value):
    """Summarize an invalid argument without dumping its contents / 不正な引数の中身を表示せず要約する。"""
    name = type(value).__name__
    if isinstance(value, np.ndarray):
        return f"{name} (shape {value.shape}, dtype {value.dtype})"
    if isinstance(value, (list, tuple, dict, set, frozenset)):
        return f"{name} (length {len(value)})"
    return name


def argument_repr(value):
    """Show scalar values or container metadata in an error / エラーにはスカラー値か容器の情報だけを表示する。"""
    if isinstance(value, (str, bytes, int, float, complex, np.generic)) or value is None:
        return repr(value)
    return describe_argument(value)


def check_path(path, function):
    """Require a nonempty text path / 空でないテキストのパスを要求する。"""
    value = os.fspath(path) if isinstance(path, (str, os.PathLike)) else None
    if not isinstance(value, str) or not value:
        raise TypeError(f"{function}: path must be a non-empty str or os.PathLike, got {describe_argument(path)}")
    return value


def check_path_order(function, path, data, field, *, path_first=True, more="", between="", error=TypeError):
    """Explain a swapped path and data argument / パスとデータが逆順の場合に正しい呼び出しを示す。"""
    if isinstance(data, (str, os.PathLike)) and isinstance(path, (np.ndarray, list, tuple, dict)):
        name = os.fspath(data)
        args = f"{name!r}, <{field}>" if path_first else f"<{field}>{between}, {name!r}"
        raise error(f"{function}: arguments look swapped (got {describe_argument(path)} as the path). "
                    f"Here the order is {function}({args}{more}).")


def result_dict_error(value, message, *, unpack=None, system=False, keys=()):
    """Explain how to pass a producer result. / 生成結果の渡し方を案内する。"""
    if system and isinstance(value, dict) and "system" in value:
        return message + ". Pass result['system']"
    if unpack:
        message += f". Use value, record = fullseye.op_run({unpack}) and pass value"
    if (isinstance(value, tuple) and len(value) == 2 and isinstance(value[0], dict)
            and isinstance(value[1], list) and all(isinstance(note, str) for note in value[1])):
        message += ". You passed the (value, record) pair from fullseye.op_run. Pass only its first element (value)"
    if isinstance(value, dict):
        required = ("surfaces", "stop") if system else keys
        missing = ", ".join(repr(key) for key in required if key not in value)
        if missing:
            message += f". The dict is missing {missing}"
    return message


def seed_int(v, name: str = "seed") -> int:
    """A non-negative integer seed. There is no ``None`` — determinism is a
    contract here (the chain fuzzer rejects non-deterministic ops)."""
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)):
        raise ValueError("%s must be a non-negative int (determinism is a "
                         "contract in this module — there is no seed=None), "
                         "got %r" % (name, type(v).__name__))
    n = int(v)
    if n < 0:
        raise ValueError("%s must be >= 0, got %d" % (name, n))
    return n


def number_in(x, op: str, name: str, lo=None, hi=None) -> float:
    if isinstance(x, (bool, np.bool_, str)) or x is None:
        raise ValueError(f"{op}: {name} must be a number, got {argument_repr(x)}")
    v = float(x)
    if not np.isfinite(v):
        raise ValueError(f"{op}: {name} must be finite, got {v}")
    if lo is not None and v < lo:
        raise ValueError(f"{op}: {name} must be >= {lo}, got {v}")
    if hi is not None and v > hi:
        raise ValueError(f"{op}: {name} must be <= {hi}, got {v}")
    return v


def real_number(v, name, op, positive=False, nonneg=False, lo=None, hi=None):
    if isinstance(v, (bool, np.bool_)) or isinstance(v, (str, bytes)) or v is None:
        raise ValueError("%s: %s must be a real number, got %s" % (op, name, argument_repr(v)))
    if isinstance(v, (complex, np.complexfloating)):
        raise ValueError("%s: %s is complex — a real quantity was expected" % (op, name))
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a real number, got %r" % (op, name, type(v).__name__)) from None
    if not math.isfinite(f):
        raise ValueError("%s: %s must be finite, got %s" % (op, name, argument_repr(v)))
    if positive and f <= 0.0:
        raise ValueError("%s: %s must be > 0, got %s" % (op, name, argument_repr(v)))
    if nonneg and f < 0.0:
        raise ValueError("%s: %s must be >= 0, got %s" % (op, name, argument_repr(v)))
    if lo is not None and f < lo:
        raise ValueError("%s: %s must be >= %g, got %s" % (op, name, lo, argument_repr(v)))
    if hi is not None and f > hi:
        raise ValueError("%s: %s must be <= %g, got %s" % (op, name, hi, argument_repr(v)))
    return f


def count_in_powers(v, name: str, lo: int, hi: int) -> int:
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)):
        raise ValueError("%s must be an int, got %r" % (name, type(v).__name__))
    n = int(v)
    if n < lo or n > hi:
        raise ValueError("%s must be in [%d, %d], got %d (the cap is there so a "
                         "mistyped exponent fails instead of allocating "
                         "gigabytes)" % (name, lo, hi, n))
    return n


def count_in(v, name: str, lo: int, hi: int) -> int:
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)):
        raise ValueError("%s must be an int, got %r" % (name, type(v).__name__))
    n = int(v)
    if n < lo or n > hi:
        raise ValueError("%s must be in [%d, %d], got %d (the cap is there so a "
                         "mistyped argument fails instead of allocating "
                         "gigabytes)" % (name, lo, hi, n))
    return n


def integer_in(v, name, op, lo, hi):
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)):
        raise ValueError("%s: %s must be an integer, got %s" % (op, name, argument_repr(v)))
    v = int(v)
    if not lo <= v <= hi:
        raise ValueError("%s: %s must lie in [%d, %d], got %d" % (op, name, lo, hi, v))
    return v


def integer_in_open(x, op: str, name: str, lo: int, hi: int | None = None) -> int:
    if isinstance(x, (bool, np.bool_)) or not isinstance(x, (int, np.integer)):
        raise ValueError(f"{op}: {name} must be an integer, got {argument_repr(x)}")
    v = int(x)
    if v < lo or (hi is not None and v > hi):
        raise ValueError(f"{op}: {name} must be in [{lo}, {hi if hi is not None else 'inf'}], got {v}")
    return v


def finite_must_be(v, name: str, op: str) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number (got %s)" % (op, name, argument_repr(v))) from None
    if not math.isfinite(x):
        raise ValueError("%s: %s must be finite (got %s)" % (op, name, argument_repr(v)))
    return x


def finite_number_loose(v, name: str, op: str) -> float:
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a finite number, got %s" % (op, name, argument_repr(v)))
    if not math.isfinite(v):
        raise ValueError("%s: %s must be a finite number, got %s" % (op, name, argument_repr(v)))
    return v


def finite_or_not_number(v, name: str, op: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a finite number, got %s" % (op, name, argument_repr(v)))
    if not math.isfinite(f):
        raise ValueError("%s: %s must be finite, got %s" % (op, name, argument_repr(v)))
    return f


def positive_finite(v, name: str, op: str) -> float:
    f = float(v)
    if not np.isfinite(f) or f <= 0.0:
        raise ValueError("%s: %s must be a positive finite number, got %s" % (op, name, argument_repr(v)))
    return f


def nonneg_finite(v, name: str, op: str) -> float:
    f = float(v)
    if not np.isfinite(f) or f < 0.0:
        raise ValueError("%s: %s must be a non-negative finite number, got %s" % (op, name, argument_repr(v)))
    return f


def number_in_interval(v, name: str, op: str, lo: float = -math.inf, hi: float = math.inf,
         lo_open: bool = False) -> float:
    if isinstance(v, bool):
        raise ValueError("%s: %s must be a number (got bool)" % (op, name))
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number (got %s)" % (op, name, argument_repr(v))) from None
    if not math.isfinite(f) or f < lo or f > hi or (lo_open and f == lo):
        raise ValueError("%s: %s must be finite and in %s%g, %g] (got %s)"
                         % (op, name, "(" if lo_open else "[", lo, hi, argument_repr(v)))
    return f


def positive_loose(v, name: str, op: str) -> float:
    v = finite_number_loose(v, name, op)
    if not v > 0:
        raise ValueError("%s: %s must be a positive finite number, got %s" % (op, name, argument_repr(v)))
    return v


def nonneg_loose(v, name: str, op: str) -> float:
    v = finite_number_loose(v, name, op)
    if not v >= 0:
        raise ValueError("%s: %s must be a non-negative finite number, got %s" % (op, name, argument_repr(v)))
    return v


def positive_must_be(v, name: str, op: str) -> float:
    x = finite_must_be(v, name, op)
    if x <= 0:
        raise ValueError("%s: %s must be > 0 (got %s)" % (op, name, argument_repr(v)))
    return x


def nonneg_must_be(v, name: str, op: str) -> float:
    x = finite_must_be(v, name, op)
    if x < 0:
        raise ValueError("%s: %s must be >= 0 (got %s)" % (op, name, argument_repr(v)))
    return x


def positive_or_zero(x, name: str, op: str, allow_zero: bool = False) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number, got %r" % (op, name, x)) from None
    if not math.isfinite(v) or v < 0.0 or (v == 0.0 and not allow_zero):
        raise ValueError("%s: %s must be finite and %s 0, got %r" % (op, name, ">=" if allow_zero else ">", x))
    return v


def positive_named(v, name):
    x = float(v)
    if not np.isfinite(x) or x <= 0:
        raise ValueError(f"{name} must be a finite positive number, got {v}")
    return x


def mode_in(mode, allowed, name: str, op: str) -> str:
    if not isinstance(mode, str):
        raise ValueError("%s: %s must be one of %r, got %r"
                         % (op, name, list(allowed), type(mode).__name__))
    m = mode.strip().lower()
    if m not in allowed:
        raise ValueError("%s: %s must be one of %r, got %r"
                         % (op, name, list(allowed), mode))
    return m


def choice_in(v, name, allowed):
    if v not in allowed:
        raise ValueError(f"{name} must be one of {allowed}, got {argument_repr(v)}")
    return v


def choice_text(v, name, allowed):
    if not isinstance(v, str) or v not in allowed:
        raise ValueError("%s must be one of %r, got %s" % (name, tuple(allowed), argument_repr(v)))
    return v


def bool_flag(v, name: str) -> bool:
    if not isinstance(v, (bool, np.bool_)):
        raise ValueError("%s must be a bool, got %r (a truthy string or a 0/1 "
                         "int would hide a mis-wired flag)"
                         % (name, type(v).__name__))
    return bool(v)


def positive_as_float(v, name: str, op: str) -> float:
    v = float(v)
    if not (np.isfinite(v) and v > 0):
        raise ValueError("%s: %s must be a positive finite number, got %s" % (op, name, argument_repr(v)))
    return v


def finite_numbers(value, count, right):
    """``count`` finite numbers from a sequence or a text such as ``"10, 20"`` or ``"4x3"``; else ``ValueError(right)``."""
    if isinstance(value, str):
        value = [p for p in re.split(r"[\s,;xX()\[\]]+", value) if p]
    try:
        numbers = [float(v) for v in value]
    except (TypeError, ValueError):
        numbers = []
    if len(numbers) != count or not all(map(math.isfinite, numbers)):
        raise ValueError(right)
    return numbers


def real_in_range(v, name, op, lo=None, hi=None, lo_open=True, hi_open=False):
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, float, np.integer, np.floating)):
        raise ValueError("%s: %s must be a real number, got %r" % (op, name, v))
    v = float(v)
    if not math.isfinite(v):
        raise ValueError("%s: %s must be finite, got %r" % (op, name, v))
    if lo is not None and (v < lo or (lo_open and v == lo)):
        raise ValueError("%s: %s must be %s %g, got %g" % (op, name, ">" if lo_open else ">=", lo, v))
    if hi is not None and (v > hi or (hi_open and v == hi)):
        raise ValueError("%s: %s must be %s %g, got %g" % (op, name, "<" if hi_open else "<=", hi, v))
    return v


def real_number_checked(v, name, op, positive=False, nonneg=False):
    if isinstance(v, (bool, np.bool_, str, bytes)) or v is None:
        raise ValueError("%s: %s must be a real number, got %r" % (op, name, v))
    try:
        x = float(v)
    except (TypeError, ValueError) as exc:
        raise ValueError("%s: %s must be a real number, got %r" % (op, name, v)) from exc
    if not math.isfinite(x):
        raise ValueError("%s: %s must be finite, got %r" % (op, name, v))
    if positive and x <= 0.0:
        raise ValueError("%s: %s must be > 0, got %r" % (op, name, v))
    if nonneg and x < 0.0:
        raise ValueError("%s: %s must be >= 0, got %r" % (op, name, v))
    return x


def nonnegative_limit(value, name, op):
    if value is None:
        return None
    try:
        n = int(value)
        negative = value < 0
    except (TypeError, ValueError, OverflowError):
        raise ValueError("%s: %s must be non-negative (int() conversion is used), got %r" %
                         (op, name, value)) from None
    if negative or n < 0:
        raise ValueError("%s: %s must be non-negative (int() conversion is used), got %r" %
                         (op, name, value)) from None
    return n


def integer_in_span(v, name, op, lo, hi):
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)):
        raise ValueError("%s: %s must be an integer, got %r" % (op, name, v))
    v = int(v)
    if not lo <= v <= hi:
        raise ValueError("%s: %s must be in [%d, %d], got %d" % (op, name, lo, hi, v))
    return v


def finite_number_named(v, name: str, op: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number, got %r" % (op, name, v)) from None
    if not math.isfinite(f):
        raise ValueError("%s: %s must be finite, got %r" % (op, name, v))
    return f


def number_in_range_got(v, name, fn, lo=None, hi=None, lo_open=False):
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, float, np.integer, np.floating)):
        raise ValueError("%s: %s must be a number (got %r)" % (fn, name, v))
    x = float(v)
    if not math.isfinite(x):
        raise ValueError("%s: %s must be finite (got %r)" % (fn, name, v))
    if lo is not None and (x <= lo if lo_open else x < lo):
        raise ValueError("%s: %s must be %s %g (got %r)" % (fn, name, ">" if lo_open else ">=", lo, v))
    if hi is not None and x > hi:
        raise ValueError("%s: %s must be <= %g (got %r)" % (fn, name, hi, v))
    return x


def integer_or_whole_in(value, name, op, lo, hi):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        if isinstance(value, (float, np.floating)) and float(value).is_integer():
            value = int(value)
        else:
            raise ValueError("%s: %s must be an integer, got %r" % (op, name, value))
    value = int(value)
    if value < lo or value > hi:
        raise ValueError("%s: %s must be in [%d, %d], got %d" % (op, name, lo, hi, value))
    return value


def positive_number_got(v, name, op):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number (got %r)" % (op, name, v)) from None
    if not math.isfinite(x) or x <= 0.0:
        raise ValueError("%s: %s must be finite and > 0 (got %r)" % (op, name, v))
    return x


def integer_lie_in(v, name, op, lo, hi):
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)):
        raise ValueError("%s: %s must be an integer, got %r" % (op, name, v))
    i = int(v)
    if not lo <= i <= hi:
        raise ValueError("%s: %s must lie in [%d, %d], got %d" % (op, name, lo, hi, i))
    return i


def unit_direction(v, name, op) -> np.ndarray:
    a = np.asarray(v, np.float64).ravel()
    n = float(np.linalg.norm(a)) if a.size == 3 else 0.0
    if not (np.isfinite(n) and n > 0):
        raise ValueError("%s: %s must be 3 finite numbers, not all zero" % (op, name))
    return a / n


def positive_number_strict(v, name, op):
    x = float(v)
    if not (math.isfinite(x) and x > 0.0):
        raise ValueError("%s: %s must be finite and > 0, got %r" % (op, name, v))
    return x


def not_text_or_flag(v, name, op):
    """optics 族の契約: 文字列と bool は数として通さない。"""
    if isinstance(v, (str, bytes, bool, np.bool_)):
        raise ValueError("%s: %s must be a number, not %s %r" % (op, name, type(v).__name__, v))


def integer_in_got(v, name, fn, lo, hi):
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) or not (lo <= int(v) <= hi):
        raise ValueError("%s: %s must be an integer in [%d, %d] (got %r)" % (fn, name, lo, hi, v))
    return int(v)


def choice_of(value, name, op, allowed):
    if not isinstance(value, str) or value not in allowed:
        raise ValueError("%s: %s must be one of %s, got %r" % (op, name, list(allowed), value))
    return value


def _divisors(lengths):
    """*lengths* to divide a list of vectors by. Below 1e-150 the squares underflow and the length is wrong, so such a vector becomes 0."""
    return np.where(lengths > 1e-150, lengths, np.inf)


def _unit_vectors(v, axis=-1):
    """*v* divided by its length along *axis*; a vector of length 0 stays 0.

    Adding 1e-12 to the length instead makes a short vector shorter than 1: one of length 1e-9 loses 0.1 %.
    One vector may have any length. In a list of vectors one shorter than 1e-150 counts as 0. ``axis=None`` takes all numbers of *v* as one vector.
    """
    if v.ndim == 1:
        length = math.sqrt(v.dot(v))
        if not 1e-150 < length < 1e150:
            largest = float(np.abs(v).max(initial=0.0))
            if largest == 0.0 or not math.isfinite(largest):
                return v / (length or 1.0)
            v = v / largest
            length = math.sqrt(v.dot(v))
        return v / length
    return v / _divisors(np.sqrt(np.add.reduce(v * v, axis=axis, keepdims=True)))
