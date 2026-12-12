# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Adapter: fullseye's ``realrun`` package (any version that has the RunSet API).

Options (``--impl fullseye:root=DIR,native=auto,label=NAME,lib=PATH,border=auto``):

* ``root``   -- checkout that contains ``realrun/`` (default: ``$RRBENCH_FULLSEYE_ROOT``, else
  the checkout this bench folder sits in);
* ``native`` -- ``auto`` (default: use the compiled layer when it loads), ``off``;
* ``lib``    -- path of the compiled layer to load instead of the package default;
* ``label``  -- name in the results (default ``fullseye`` + ``_np`` when native=off);
* ``border`` -- erosion at the array edge: ``auto`` (default: ``ignore`` when the package's
  ``erode`` takes a ``border`` argument, else ``background``, the rule of older versions),
  ``ignore`` or ``background``.  The bench checks against the reference of that rule.

The package is imported under a private module name, so two checkouts can be benchmarked
in one run.  Run sets come from ``RunSet.from_dense`` (untimed); binary operations use
``path="auto"``.
"""
import hashlib
import importlib.util
import inspect
import os
import sys

import numpy as np

name = "fullseye"
threaded = True
_CFG = {"root": None, "native": "auto", "lib": None, "border": "auto"}
_PKG = {}


def configure(root=None, native="auto", lib=None, label=None, border="auto"):
    global name, threaded
    if root is None:
        root = os.environ.get("RRBENCH_FULLSEYE_ROOT")
    if root is None:
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))))
    if border not in ("auto", "ignore", "background"):
        raise ValueError("border must be auto, ignore or background")
    _CFG.update(root=os.path.abspath(root), native=native, lib=lib, border=border)
    if label:
        name = label
    elif native == "off":
        name = "fullseye_np"
    if native == "off":
        threaded = False


def _pkg():
    if "mod" in _PKG:
        return _PKG["mod"]
    if _CFG["root"] is None:
        configure()
    pkgdir = os.path.join(_CFG["root"], "realrun")
    # one private package per adapter instance: two instances never share submodules
    key = "%s|%s|%s|%s" % (pkgdir, name, _CFG["native"], _CFG["lib"])
    modname = "realrun_rrb_%s" % hashlib.sha1(key.encode()).hexdigest()[:10]
    spec = importlib.util.spec_from_file_location(
        modname, os.path.join(pkgdir, "__init__.py"), submodule_search_locations=[pkgdir])
    mod = importlib.util.module_from_spec(spec)
    sys.modules[modname] = mod
    spec.loader.exec_module(mod)
    mod.se = importlib.import_module(modname + ".se")
    nat = sys.modules.get(modname + "._native")
    if nat is not None and _CFG["lib"]:
        nat.reset(_CFG["lib"])
    if nat is not None and _CFG["native"] == "off" and hasattr(nat, "disable"):
        nat.disable("disabled by the bench adapter")
    _PKG.update(mod=mod, nat=nat)
    global threaded
    threaded = bool(nat is not None and hasattr(nat, "set_threads") and _CFG["native"] != "off")
    return mod


def _has_border():
    if "border" not in _PKG:
        _PKG["border"] = "border" in inspect.signature(_pkg().erode).parameters
    return _PKG["border"]


def border_rule():
    """Erosion rule at the array edge: ``ignore`` or ``background``."""
    if _CFG["border"] != "auto":
        return _CFG["border"]
    return "ignore" if _has_border() else "background"


def available():
    pkgdir = os.path.join(_CFG["root"] or "", "realrun")
    if _CFG["root"] is None or not os.path.isdir(pkgdir):
        return False, "no realrun/ under %r" % (_CFG["root"],)
    try:
        _pkg()
    except Exception as exc:  # noqa: BLE001
        return False, "import failed: %r" % (exc,)
    if _CFG["border"] == "ignore" and not _has_border():
        return False, "this version has no border argument (its rule is background)"
    return True, ""


def describe():
    _pkg()
    nat = _PKG["nat"]
    st = "no native layer"
    if nat is not None and _CFG["native"] != "off":
        s = nat.status()
        st = "native: %s" % s.get("reason")
    return "realrun from %s; %s" % (os.path.basename(_CFG["root"]), st)


def set_threads(n):
    nat = _PKG.get("nat")
    if nat is not None and hasattr(nat, "set_threads"):
        nat.set_threads(n)


def _se(mod, case):
    nd, kind, r = case.ndim, case.params["se"], case.params["r"]
    if kind == "box":
        el = mod.se.box((r,) * nd)
    else:
        el = mod.se.sphere(nd, r, exact=(kind == "exact"))
    fp, c = el.footprint()
    big = np.zeros((2 * r + 1,) * nd, bool)
    big[tuple(slice(r - ci, r + ci + 1) for ci in c)] = fp
    if not np.array_equal(big, case.footprint()):
        raise ValueError("element footprint differs from the bench element")
    return el


def supports(case):
    return True


def _kw(fn):
    if _CFG["native"] == "off":
        return {"native": "off"}
    return {}


def prepare(case, inputs):
    mod = _pkg()
    RS = mod.RunSet
    if case.family == "binary":
        return (RS.from_dense(inputs.a), _se(mod, case))
    if case.family == "setop":
        return (RS.from_dense(inputs.a), RS.from_dense(inputs.b))
    if case.family == "grey":
        return (mod.DomainImage(inputs.values, RS.from_dense(inputs.domain)),
                (case.params["r"],) * case.ndim)
    if case.op == "dense_to_runs":
        return inputs.a
    ra = inputs.runs_a
    coords = ra.coords()
    if case.ndim == 2:
        coords = coords[:, 0]
    return RS.from_rows(coords, ra.start, ra.end,
                        ndim=case.ndim, extent=tuple((0, n) for n in ra.shape), quantum=None)


def run(p, case):
    mod = _pkg()
    off = _CFG["native"] == "off"
    if case.family == "binary":
        A, el = p
        kw = {}
        if off:
            kw["native"] = "off"
        if case.op == "dilate":
            return mod.dilate(A, el, **kw)
        if _CFG["border"] != "auto" and _has_border():
            kw["border"] = _CFG["border"]
        if case.op == "erode":
            return mod.erode(A, el, **kw)
        if case.op == "open":
            return mod.opening(A, el, **kw)
        return mod.closing(A, el, **kw)
    if case.family == "setop":
        fn = {"union": mod.union, "intersection": mod.intersection,
              "difference": mod.difference}[case.op]
        if off:
            try:
                return fn(p[0], p[1], native="off")
            except TypeError:
                return fn(p[0], p[1])
        return fn(p[0], p[1])
    if case.family == "grey":
        img, radii = p
        fn = mod.grey_dilate
        if case.op == "erode":
            fn = mod.grey_erode
        if off:
            return fn(img, radii, native="off")
        return fn(img, radii)
    if case.op == "dense_to_runs":
        if off:
            try:
                return mod.RunSet.from_dense(p, native="off")
            except TypeError:
                return mod.RunSet.from_dense(p)
        return mod.RunSet.from_dense(p)
    if off:
        try:
            return p.to_dense(native="off")
        except TypeError:
            return p.to_dense()
    return p.to_dense()


def to_dense(result, case):
    if isinstance(result, np.ndarray):
        return result
    if hasattr(result, "values") and hasattr(result, "domain"):
        return result.values
    return result.to_dense()
