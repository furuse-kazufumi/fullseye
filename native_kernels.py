"""Rust versions of single functions, called from inside the Python functions / 関数の単位の Rust 経路。

Each ``try_*`` returns ``None``/``False`` when the caller must run its own Python code: no core, a core
without this kernel, ``FULLSEYE_KERNELS_BACKEND=python``, work that is too small to gain, or an input that
the kernel does not take (another type, not contiguous). The Python code stays the reference and keeps the
checks and the wording of the errors. Every decision is recorded in :func:`native_filters.native_routes`
under ``kernel:<name>``, also when another operator called the function.

``FULLSEYE_KERNELS_BACKEND``: ``auto`` (default), ``python``, or ``native`` (raise instead of falling back).
"""
from __future__ import annotations

import math
import os

import numpy as np

import native_filters
import native_gate

#: Least amount of work (the unit is in the comment) from which ``auto`` uses the kernel.
MIN_WORK = {
    "raster_mesh": 1,          # triangles
    "ball_flight": 2,          # steps
}


def _kernel(name: str, work: int):
    """``(function, mode)``; the function is None when Python must run / 使う関数。無ければ Python。"""
    mode = os.environ.get("FULLSEYE_KERNELS_BACKEND", "auto").strip().lower()
    if mode not in {"auto", "python", "native"}:
        raise native_gate._configuration_error(
            ValueError("FULLSEYE_KERNELS_BACKEND must be 'auto', 'python', or 'native'"))
    label = "kernel:" + name
    if mode == "python":
        native_filters._record(label, "python", "explicit Python backend")
        return None, mode
    if mode == "auto" and work < MIN_WORK[name]:
        native_filters._record(label, "python", "too small to gain")
        return None, mode
    module, reason = (native_gate._load_native() if native_gate._native_candidate()
                      else (None, native_gate._unavailable_reason()))
    function = getattr(module, name, None)
    if function is None:
        if module is not None:
            reason = "this native core has no kernel %r" % name
        native_filters._record(label, "python", reason)
        if mode == "native":
            raise native_gate._configuration_error(
                RuntimeError("native kernel %s requested but %s" % (name, reason)))
    return function, mode


def _run(name: str, function, mode: str, *args):
    """``(used, result)``. A refusal of the kernel leads back to Python / 断られたら Python へ戻す。"""
    label = "kernel:" + name
    try:
        result = function(*args)
    except Exception as error:  # noqa: BLE001 - the reason is recorded / 理由は記録に残す
        native_filters._record(label, "python", "kernel refused; %s: %s" % (type(error).__name__, error))
        if mode == "native":
            raise RuntimeError("native kernel %s failed: %s" % (name, error)) from error
        return False, None
    native_filters._record(label, "native", "same bits as the Python loop")
    return True, result


def try_raster_mesh(faces, u, v, depth, face_normals, zbuf, silhouette, normals, face, bary) -> bool:
    """Draw the triangles into the given pictures; False = nothing usable was done / 描けたら True。

    The kernel writes only what the Python loop writes, so a run that ended half way does no harm to a
    following Python run.
    """
    function, mode = _kernel("raster_mesh", int(np.shape(faces)[0]))
    if function is None:
        return False
    return _run("raster_mesh", function, mode, np.ascontiguousarray(faces), np.ascontiguousarray(u),
                np.ascontiguousarray(v), np.ascontiguousarray(depth), np.ascontiguousarray(face_normals),
                zbuf, silhouette, normals, face, bary)[0]


def try_ball_flight(p, v, w, bp, h, steps, *, thrust=None, path=True):
    """Runge-Kutta steps of ``ballistics``: ``(P, V, W)`` of every step, with ``path=False`` the last state.

    None = run the Python loop: also for a division by zero or a result that is not finite, where Python
    raises or returns what it always did. ``w`` is None for a flight without spin (``thrust_ode``).
    """
    function, mode = _kernel("ball_flight", steps)
    if function is None:
        return None
    try:
        decay = float(bp["spin_decay"]) if w is not None else 0.0
        drag = bp["cd"]
        ball = (float(bp["radius"]) if w is not None or isinstance(drag, str) else 0.0, float(bp["mass"]),
                float(bp["area"]), float(bp["rho"]), float(bp["g"]),
                None if isinstance(drag, str) else float(drag),
                None if w is None or bp["cl"] is None else float(bp["cl"]),
                float(bp["cl_scale"]) if w is not None and "cl_scale" in bp else None,
                math.exp(-decay * h) if decay > 0.0 else None,
                None if thrust is None else [float(x) for x in thrust])
        state = [float(x) for x in (*p, *v, *(w if w is not None else (0.0, 0.0, 0.0)))]
        h = float(h)
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        native_filters._record("kernel:ball_flight", "python", "unusual input: %r" % (error,))
        return None
    out = None
    if path:
        out = (np.empty((steps + 1, 3)), np.empty((steps + 1, 3)), None if w is None else np.empty((steps + 1, 3)))
    used, end = _run("ball_flight", function, mode, ball, state, h, steps, out)
    if not used:
        return None
    return out if path else (np.asarray(end[:3]), np.asarray(end[3:6]), np.asarray(end[6:]))


__all__ = ["MIN_WORK", "try_ball_flight", "try_raster_mesh"]
