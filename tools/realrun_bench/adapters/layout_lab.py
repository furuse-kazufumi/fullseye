# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Adapter: the layout comparison kernels of fullseye (``realrun/_layouts.py``).

Options (``--impl layout_lab:layout=csr32,root=DIR``): ``layout`` -- one of
``realrun._layouts.LAYOUTS`` (default ``csr32``); ``root`` -- checkout (default:
``$RRBENCH_FULLSEYE_ROOT``, else the checkout this bench folder sits in).  The library is
``build/realrun_native/librr_layouts.so`` (``.dll`` on Windows) of that checkout (``$REALRUN_LAYOUTS_LIB``
overrides).  Covers binary morphology (run engine only, the older ``background`` rule at
the array edge), set operations and conversions.
"""
import os
import sys

import numpy as np

name = "lab_csr32"
threaded = True
border = "background"    # its kernels remove a point whose window leaves the array
_CFG = {"layout": "csr32", "root": None}
_M = {}


def configure(layout="csr32", root=None):
    global name
    if root is None:
        root = os.environ.get("RRBENCH_FULLSEYE_ROOT")
    if root is None:
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))))
    _CFG.update(layout=layout, root=os.path.abspath(root))
    name = "lab_" + layout


def _mods():
    if not _M:
        if _CFG["root"] is None:
            configure()
        if _CFG["root"] not in sys.path:
            sys.path.insert(0, _CFG["root"])
        from realrun import _layouts, se
        _M.update(L=_layouts, se=se)
    return _M["L"], _M["se"]


def available():
    try:
        L, _ = _mods()
        L.lib()
    except Exception as exc:  # noqa: BLE001
        return False, repr(exc)
    if _CFG["layout"] not in L.LAYOUTS:
        return False, "unknown layout %r" % _CFG["layout"]
    return True, ""


def describe():
    L, _ = _mods()
    dt, kind, unit = L.LAYOUTS[_CFG["layout"]]
    return "layout %s (%s, %s endpoints, %s units), run engine" % (
        _CFG["layout"], kind, np.dtype(dt).name, unit)


def set_threads(n):
    L, _ = _mods()
    L.set_threads(n)


def supports(case):
    if case.family == "grey":
        return False
    return True          # every bench row is shorter than 32768 pixels (int16 layouts)


def prepare(case, inputs):
    L, se = _mods()
    lay = _CFG["layout"]
    if case.family == "convert" and case.op == "dense_to_runs":
        return inputs.a
    A = L.from_dense(inputs.a, lay)
    if case.family == "setop":
        return (A, L.from_dense(inputs.b, lay))
    if case.family == "convert":
        return A
    nd, kind, r = case.ndim, case.params["se"], case.params["r"]
    if kind == "box":
        el = se.box((r,) * nd)
    else:
        el = se.sphere(nd, r, exact=(kind == "exact"))
    prog, pad = L.program(el, A.upp, nd - 1)
    return (A, prog, pad)


def run(p, case):
    L, _ = _mods()
    if case.family == "binary":
        A, prog, pad = p
        if case.op == "dilate":
            return L.morph(A, prog, pad, False)
        if case.op == "erode":
            return L.morph(A, prog, pad, True)
        if case.op == "open":
            return L.morph(L.morph(A, prog, pad, True), prog, pad, False)
        return L.morph(L.morph(A, prog, pad, False), prog, pad, True)
    if case.family == "setop":
        op = {"union": 0, "intersection": 1, "difference": 2}[case.op]
        return L.setop(p[0], p[1], op)
    if case.op == "dense_to_runs":
        return L.from_dense(p, _CFG["layout"])
    return L.to_dense(p)


def to_dense(result, case):
    L, _ = _mods()
    if isinstance(result, np.ndarray):
        return result
    return L.to_dense(result)
