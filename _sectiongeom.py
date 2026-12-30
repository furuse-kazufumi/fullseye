"""Planar section geometry and work limits. / 平面断面の幾何と処理時間の上限。"""
from __future__ import annotations

import math
from contextvars import ContextVar
from functools import wraps
from time import monotonic

import numpy as np

_EPS = 64 * np.finfo(float).eps
_DEADLINE = ContextVar("section_deadline", default=math.inf)


class _WorkLimit(TimeoutError):
    """Internal deadline signal. / 内部の時間切れ通知。"""


def _check_budget(reason=None):
    if reason is not None or monotonic() >= _DEADLINE.get():
        raise _WorkLimit(reason or "geometry search ran out of time")


def _bounded_section(measure):
    """Keep one deadline through all stages of a call. / 一回の呼び出しの全工程で期限を共有する。"""
    @wraps(measure)
    def run(*args, **kwargs):
        # 数値処理の一区間を終える余裕を残す / Leave time to finish the current numerical batch.
        token = _DEADLINE.set(monotonic()+4.5)
        try:
            result = measure(*args, **kwargs)
            _check_budget()
            return result
        except _WorkLimit as exc:
            raise ValueError(f"{measure.__name__}: {exc}. The work limit is 5 s per section. "
                             "Reduce outline samples or split the section") from None
        finally:
            _DEADLINE.reset(token)

    return run


def _norm(v):
    return np.hypot(v[..., 0], v[..., 1])


def _left(v):
    return np.stack([-v[..., 1], v[..., 0]], axis=-1)


def _cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
