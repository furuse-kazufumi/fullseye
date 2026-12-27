"""Rust versions of single functions, called from inside the Python functions / 関数の単位の Rust 経路。

Each ``try_*`` returns ``None``/``False`` when the caller must run its own Python code: no core, a core
without this kernel, ``FULLSEYE_KERNELS_BACKEND=python``, work that is too small to gain, or an input that
the kernel does not take (another type, not contiguous). The Python code stays the reference and keeps the
checks and the wording of the errors. Every decision is recorded in :func:`native_filters.native_routes`
under ``kernel:<name>``, also when another operator called the function.

``FULLSEYE_KERNELS_BACKEND``: ``auto`` (default), ``python``, or ``native`` (raise instead of falling back).
"""
from __future__ import annotations

import os

import numpy as np

import native_filters
import native_gate

#: Least amount of work (the unit is in the comment) from which ``auto`` uses the kernel.
MIN_WORK = {
    "raster_mesh": 1,          # triangles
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


__all__ = ["MIN_WORK", "try_raster_mesh"]
