"""A small STEP (ISO 10303-21; AP203, AP214, AP242 geometry) reader: closed B-rep solids to a closed triangle mesh.

numpy and the standard library only, written from the exchange-file syntax and the geometry definitions.

What it reads:
  * Surfaces: PLANE, CYLINDRICAL_SURFACE, CONICAL_SURFACE, SPHERICAL_SURFACE, TOROIDAL_SURFACE.
  * Edge curves: LINE, CIRCLE, ELLIPSE, B_SPLINE_CURVE_WITH_KNOTS (also rational, as the complex entity with
    RATIONAL_B_SPLINE_CURVE).
  * Topology: MANIFOLD_SOLID_BREP / CLOSED_SHELL / ADVANCED_FACE / FACE_(OUTER_)BOUND / EDGE_LOOP / VERTEX_LOOP /
    ORIENTED_EDGE / EDGE_CURVE / VERTEX_POINT.
  * Units: the length unit (SI with a prefix, or a conversion-based unit such as the inch) and the plane angle unit
    (radian or degree) of the representation context; output is in millimetres.

A file that places parts (MAPPED_ITEM, CONTEXT_DEPENDENT_SHAPE_REPRESENTATION, ITEM_DEFINED_TRANSFORMATION) is
refused, since placements are not applied. A face of any other surface type (for example B_SPLINE_SURFACE or
SURFACE_OF_REVOLUTION) is refused: the error
names each type and how many faces have it (``skip_unsupported=True`` meshes the rest and lists what was left out;
the mesh is then open).

How a face is meshed: every edge curve is cut into pieces whose chord error is at most ``chord_tol_mm`` (each edge
once, so the two faces that share it share its points). The face's loops are mapped into the surface's own
parameters (u along the turn, v along the axis or latitude; turns unwrapped, seams and poles closed), the polygon is
triangulated by ear clipping, and inner edges are split (the new point placed on the surface) until no inner edge
midpoint and no triangle centre is farther than ``chord_tol_mm`` from the surface. Points that coincide (seams,
poles, shared vertices) are welded and zero-area triangles dropped; triangles face outwards.

The file is read as untrusted: ``max_bytes``, ``max_entities`` and ``max_depth`` (nesting of lists) bound the work,
references must exist, and a reference cycle is refused.
"""
from __future__ import annotations

import math
import os
import re

import numpy as np

MAX_BYTES = 256 * 1024 * 1024
MAX_ENTITIES = 5_000_000
MAX_DEPTH = 64
SUPPORTED_SURFACES = ("PLANE", "CYLINDRICAL_SURFACE", "CONICAL_SURFACE", "SPHERICAL_SURFACE", "TOROIDAL_SURFACE")
SUPPORTED_CURVES = ("LINE", "CIRCLE", "ELLIPSE", "B_SPLINE_CURVE_WITH_KNOTS")
ASSEMBLY_TYPES = ("MAPPED_ITEM", "CONTEXT_DEPENDENT_SHAPE_REPRESENTATION", "ITEM_DEFINED_TRANSFORMATION")


class StepError(ValueError):
    pass


# ---------------------------------------------------------------- Part 21 syntax
class Ref(int):
    pass


class Enum(str):
    pass


class Typed:
    __slots__ = ("name", "args")

    def __init__(self, name, args):
        self.name, self.args = name, args


_TOKEN = re.compile(r"""\s*(?:
    (?P<str>'(?:[^']|'')*')
  | (?P<ref>\#\d+)
  | (?P<enum>\.[A-Z_][A-Z0-9_]*\.)
  | (?P<num>[+-]?(?:\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?))
  | (?P<kw>[A-Z_][A-Z0-9_\-]*)
  | (?P<hex>"[0-9A-F]*")
  | (?P<p>[(),=;$*])
)""", re.X)


def _strip_comments(text):
    out, i, n = [], 0, len(text)
    while i < n:
        j = text.find("/*", i)
        q = text.find("'", i)
        if j < 0:
            out.append(text[i:])
            break
        if 0 <= q < j:                                 # a string comes first: copy it whole
            k = q + 1
            while True:
                k = text.find("'", k)
                if k < 0:
                    raise StepError("STEP: a string is not closed")
                if k + 1 < n and text[k + 1] == "'":
                    k += 2
                    continue
                break
            out.append(text[i:k + 1])
            i = k + 1
            continue
        out.append(text[i:j])
        k = text.find("*/", j + 2)
        if k < 0:
            raise StepError("STEP: a comment is not closed")
        i = k + 2
    return "".join(out)


def _parse_params(s, pos, max_depth):
    """Parse '(' ... ')' starting at s[pos] == '('. Returns (list, new_pos)."""
    stack = [[]]
    depth = 0
    i = pos
    n = len(s)
    pending_kw = None
    while i < n:
        m = _TOKEN.match(s, i)
        if not m:
            raise StepError("STEP: cannot read near %r" % s[i:i + 40])
        i = m.end()
        kind = m.lastgroup
        tok = m.group(kind)
        if kind == "p":
            if tok == "(":
                depth += 1
                if depth > max_depth:
                    raise StepError("STEP: lists nested deeper than %d" % max_depth)
                stack.append([])
                if pending_kw is not None:
                    stack[-1] = Typed(pending_kw, [])
                    pending_kw = None
            elif tok == ")":
                if pending_kw is not None:
                    raise StepError("STEP: a keyword without arguments inside a list")
                top = stack.pop()
                depth -= 1
                if isinstance(top, Typed):
                    val = top
                else:
                    val = top
                if depth == 0:
                    return val, i
                parent = stack[-1]
                (parent.args if isinstance(parent, Typed) else parent).append(val)
            elif tok == ",":
                continue
            elif tok == "$":
                (stack[-1].args if isinstance(stack[-1], Typed) else stack[-1]).append(None)
            elif tok == "*":
                (stack[-1].args if isinstance(stack[-1], Typed) else stack[-1]).append("*")
            else:
                raise StepError("STEP: unexpected %r inside parameters" % tok)
            continue
        if kind == "kw":
            pending_kw = tok
            continue
        if kind == "str":
            val = tok[1:-1].replace("''", "'")
        elif kind == "ref":
            val = Ref(int(tok[1:]))
        elif kind == "enum":
            val = Enum(tok[1:-1])
        elif kind == "num":
            val = float(tok) if any(c in tok for c in ".eE") else int(tok)
        else:
            val = tok
        (stack[-1].args if isinstance(stack[-1], Typed) else stack[-1]).append(val)
    raise StepError("STEP: parameters are not closed")


def parse_step_text(text, *, max_entities=MAX_ENTITIES, max_depth=MAX_DEPTH):
    """{id: (type_name, args)} for simple entities and {id: [(type_name, args), ...]} parts for complex ones."""
    text = _strip_comments(text)
    a = text.find("DATA;")
    if not text.lstrip().startswith("ISO-10303-21;") or a < 0:
        raise StepError("STEP: not an ISO-10303-21 exchange file (no ISO-10303-21; header or no DATA; section)")
    body_end = text.find("ENDSEC;", a)
    if body_end < 0:
        raise StepError("STEP: the DATA section has no ENDSEC;")
    s = text[a + 5:body_end]
    ent = {}
    i, n = 0, len(s)
    head = re.compile(r"\s*#(\d+)\s*=\s*")
    while True:
        while i < n and s[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        m = head.match(s, i)
        if not m:
            raise StepError("STEP: expected '#n =' near %r" % s[i:i + 40])
        eid = int(m.group(1))
        if eid in ent:
            raise StepError("STEP: entity #%d is defined twice" % eid)
        i = m.end()
        if len(ent) >= max_entities:
            raise StepError("STEP: more than %d entities" % max_entities)
        if s[i] == "(":                                     # complex entity: (A(...) B(...))
            i += 1
            parts = []
            while True:
                while i < n and s[i] in " \t\r\n":
                    i += 1
                if s[i] == ")":
                    i += 1
                    break
                km = re.compile(r"([A-Z_][A-Z0-9_]*)\s*").match(s, i)
                if not km:
                    raise StepError("STEP: bad complex entity #%d" % eid)
                i = km.end()
                args, i = _parse_params(s, i, max_depth)
                parts.append((km.group(1), args))
            ent[eid] = parts
        else:
            km = re.compile(r"([A-Z_][A-Z0-9_]*)\s*").match(s, i)
            if not km:
                raise StepError("STEP: bad entity #%d" % eid)
            i = km.end()
            args, i = _parse_params(s, i, max_depth)
            ent[eid] = (km.group(1), args)
        while i < n and s[i] in " \t\r\n":
            i += 1
        if i >= n or s[i] != ";":
            raise StepError("STEP: entity #%d does not end with ';'" % eid)
        i += 1
    return ent


# ---------------------------------------------------------------- the model
class _Model:
    def __init__(self, ent):
        self.ent = ent
        self._busy = set()

    def get(self, ref, want=None):
        r = int(ref)
        if r not in self.ent:
            raise StepError("STEP: reference #%d points to no entity" % r)
        e = self.ent[r]
        if isinstance(e, list):
            if want is None:
                return "COMPLEX", e
            for name, args in e:
                if name == want:
                    return name, args
            raise StepError("STEP: #%d has no %s part" % (r, want))
        if want is not None and e[0] != want:
            raise StepError("STEP: #%d is %s, expected %s" % (r, e[0], want))
        return e

    def type_of(self, ref):
        e = self.ent.get(int(ref))
        if e is None:
            raise StepError("STEP: reference #%d points to no entity" % int(ref))
        return "COMPLEX" if isinstance(e, list) else e[0]

    def parts(self, ref):
        e = self.ent[int(ref)]
        return {n: a for n, a in e} if isinstance(e, list) else {e[0]: e[1]}

    def enter(self, ref):
        r = int(ref)
        if r in self._busy:
            raise StepError("STEP: reference cycle through #%d" % r)
        self._busy.add(r)

    def leave(self, ref):
        self._busy.discard(int(ref))


def _units(model):
    """(mm per file length unit, radians per file angle unit) from the representation contexts."""
    length, angle = [], []

    def si_scale(parts, kind):
        si = parts.get("SI_UNIT")
        if si is None:
            return None
        prefix, name = si[-2], si[-1]
        pre = {None: 1.0, "EXA": 1e18, "PETA": 1e15, "TERA": 1e12, "GIGA": 1e9, "MEGA": 1e6, "KILO": 1e3,
               "HECTO": 1e2, "DECA": 1e1, "DECI": 1e-1, "CENTI": 1e-2, "MILLI": 1e-3, "MICRO": 1e-6, "NANO": 1e-9,
               "PICO": 1e-12, "FEMTO": 1e-15, "ATTO": 1e-18}
        p = None if prefix in (None, "*") else str(prefix)
        if p not in pre:
            raise StepError("STEP: unknown SI prefix %r" % (prefix,))
        if kind == "len" and str(name) == "METRE":
            return pre[p] * 1000.0
        if kind == "ang" and str(name) == "RADIAN":
            return pre[p]
        return None

    def unit_scale(ref, kind, depth=0):
        if depth > 8:
            raise StepError("STEP: unit definitions nested too deep")
        model.enter(ref)
        try:
            parts = model.parts(ref)
            s = si_scale(parts, kind)
            if s is not None:
                return s
            cb = parts.get("CONVERSION_BASED_UNIT")
            if cb is not None:
                mw = model.parts(cb[1])
                key = "LENGTH_MEASURE_WITH_UNIT" if kind == "len" else "PLANE_ANGLE_MEASURE_WITH_UNIT"
                args = mw.get(key) or mw.get("MEASURE_WITH_UNIT")
                if args is None:
                    raise StepError("STEP: conversion-based unit #%d has no measure" % int(ref))
                val = args[0]
                v = float(val.args[0]) if isinstance(val, Typed) else float(val)
                return v * unit_scale(args[1], kind, depth + 1)
            raise StepError("STEP: unit #%d is neither SI nor conversion-based" % int(ref))
        finally:
            model.leave(ref)

    for eid, e in model.ent.items():
        if not isinstance(e, list):
            continue
        names = {n for n, _ in e}
        if "LENGTH_UNIT" in names:
            length.append(unit_scale(eid, "len"))
        if "PLANE_ANGLE_UNIT" in names:
            angle.append(unit_scale(eid, "ang"))
    L = sorted(set(round(x, 12) for x in length))
    A = sorted(set(round(x, 15) for x in angle))
    if len(L) > 1:
        raise StepError("STEP: more than one length unit (%s mm); this reader takes one"
                        % ", ".join("%g" % x for x in L))
    if len(A) > 1:
        raise StepError("STEP: more than one plane angle unit; this reader takes one")
    return (L[0] if L else None), (A[0] if A else 1.0)


# ---------------------------------------------------------------- geometry
def _point(model, ref):
    _, a = model.get(ref, "CARTESIAN_POINT")
    c = [float(x) for x in a[1]]
    if len(c) != 3:
        raise StepError("STEP: #%d is not a 3D point" % int(ref))
    return np.array(c)


def _direction(model, ref):
    _, a = model.get(ref, "DIRECTION")
    d = np.array([float(x) for x in a[1]])
    if d.shape != (3,) or not np.linalg.norm(d) > 0:
        raise StepError("STEP: #%d is not a 3D direction" % int(ref))
    return d / np.linalg.norm(d)


def _placement(model, ref):
    _, a = model.get(ref, "AXIS2_PLACEMENT_3D")
    o = _point(model, a[1])
    z = _direction(model, a[2]) if a[2] is not None else np.array([0.0, 0, 1])
    x0 = _direction(model, a[3]) if a[3] is not None else (np.array([1.0, 0, 0]) if abs(z[0]) < 0.9
                                                           else np.array([0.0, 1, 0]))
    x = x0 - (x0 @ z) * z
    if np.linalg.norm(x) < 1e-12:
        raise StepError("STEP: placement #%d has its reference direction along its axis" % int(ref))
    x /= np.linalg.norm(x)
    return o, x, np.cross(z, x), z


class _Surface:
    def __init__(self, kind, o, x, y, z, a=0.0, b=0.0):
        self.kind, self.o, self.x, self.y, self.z, self.a, self.b = kind, o, x, y, z, a, b
        self.periodic_u = kind != "PLANE"
        self.periodic_v = kind == "TOROIDAL_SURFACE"

    def eval(self, u, v):
        u = np.asarray(u, float)
        v = np.asarray(v, float)
        k = self.kind
        if k == "PLANE":
            r = u[..., None] * self.x + v[..., None] * self.y
        elif k == "CYLINDRICAL_SURFACE":
            r = self.a * (np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y) + v[..., None] * self.z
        elif k == "CONICAL_SURFACE":
            rad = self.a + v * math.tan(self.b)
            r = rad[..., None] * (np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y) + v[..., None] * self.z
        elif k == "SPHERICAL_SURFACE":
            r = self.a * (np.cos(v)[..., None] * (np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y)
                          + np.sin(v)[..., None] * self.z)
        else:
            rad = self.a + self.b * np.cos(v)
            r = rad[..., None] * (np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y) + \
                (self.b * np.sin(v))[..., None] * self.z
        return self.o + r

    def normal(self, u, v):
        """Outward (the surface's own) normal."""
        p = self.eval(u, v)
        k = self.kind
        if k == "PLANE":
            return np.broadcast_to(self.z, p.shape).copy()
        if k == "CYLINDRICAL_SURFACE":
            return np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y
        if k == "SPHERICAL_SURFACE":
            return (p - self.o) / self.a
        if k == "CONICAL_SURFACE":
            radial = np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y
            n = radial * math.cos(self.b) - self.z * math.sin(self.b)
            return n
        c = self.o + self.a * (np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y)
        return (p - c) / self.b

    def params(self, p):
        d = np.asarray(p) - self.o
        lx, ly, lz = d @ self.x, d @ self.y, d @ self.z
        k = self.kind
        if k == "PLANE":
            return np.stack([lx, ly], -1), np.zeros(lx.shape, bool)
        th = np.arctan2(ly, lx)
        rho = np.hypot(lx, ly)
        if k == "CYLINDRICAL_SURFACE":
            return np.stack([th, lz], -1), rho < 1e-9 * max(1.0, self.a)
        if k == "CONICAL_SURFACE":
            return np.stack([th, lz], -1), rho < 1e-9 * max(1.0, abs(self.a) + 1)
        if k == "SPHERICAL_SURFACE":
            return np.stack([th, np.arctan2(lz, rho)], -1), rho < 1e-9 * self.a
        return np.stack([th, np.arctan2(lz, rho - self.a)], -1), np.zeros(lx.shape, bool)


def _surface(model, ref, mm, rad):
    name, a = model.get(ref)
    if name not in SUPPORTED_SURFACES:
        return name
    o, x, y, z = _placement(model, a[1])
    o = o * mm
    if name == "PLANE":
        return _Surface(name, o, x, y, z)
    if name == "CYLINDRICAL_SURFACE":
        return _Surface(name, o, x, y, z, float(a[2]) * mm)
    if name == "CONICAL_SURFACE":
        return _Surface(name, o, x, y, z, float(a[2]) * mm, float(a[3]) * rad)
    if name == "SPHERICAL_SURFACE":
        return _Surface(name, o, x, y, z, float(a[2]) * mm)
    return _Surface(name, o, x, y, z, float(a[2]) * mm, float(a[3]) * mm)


class _Curve:
    def __init__(self, kind, **kw):
        self.kind = kind
        self.__dict__.update(kw)
        self.closed = kind in ("CIRCLE", "ELLIPSE")

    def eval(self, t):
        t = np.asarray(t, float)
        if self.kind == "LINE":
            return self.p + t[..., None] * self.d
        if self.kind in ("CIRCLE", "ELLIPSE"):
            return self.o + self.a * np.cos(t)[..., None] * self.x + self.b * np.sin(t)[..., None] * self.y
        return _bspline_eval(self, t)

    def param(self, p):
        p = np.asarray(p, float)
        if self.kind == "LINE":
            return float((p - self.p) @ self.d)
        if self.kind in ("CIRCLE", "ELLIPSE"):
            d = p - self.o
            return math.atan2((d @ self.y) / self.b, (d @ self.x) / self.a)
        ts = np.linspace(self.t0, self.t1, 4001)
        P = self.eval(ts)
        i = int(np.argmin(np.linalg.norm(P - p, axis=1)))
        lo, hi = ts[max(i - 1, 0)], ts[min(i + 1, len(ts) - 1)]
        for _ in range(60):                                 # golden section on the distance
            m1, m2 = lo + 0.382 * (hi - lo), lo + 0.618 * (hi - lo)
            if np.linalg.norm(self.eval(m1) - p) < np.linalg.norm(self.eval(m2) - p):
                hi = m2
            else:
                lo = m1
        return 0.5 * (lo + hi)


def _bspline_eval(c, t):
    t = np.clip(np.atleast_1d(np.asarray(t, float)), c.t0, c.t1)
    U, P, w, k = c.knots, c.ctrl, c.w, c.degree
    n = len(P)
    s = np.clip(np.searchsorted(U, t, side="right") - 1, k, n - 1)
    Pw = np.concatenate([P * w[:, None], w[:, None]], 1)
    d = np.stack([Pw[s - k + i] for i in range(k + 1)], 1)          # (T, k+1, 4)
    for r in range(1, k + 1):
        for i in range(k, r - 1, -1):
            ii = s - k + i
            den = U[ii + k - r + 1] - U[ii]
            al = np.where(den == 0, 0.0, (t - U[ii]) / np.where(den == 0, 1.0, den))
            d[:, i] = (1 - al)[:, None] * d[:, i - 1] + al[:, None] * d[:, i]
    return d[:, k, :3] / d[:, k, 3:4]


def _curve(model, ref, mm):
    name, a = model.get(ref)
    if name == "COMPLEX":
        parts = model.parts(ref)
        if "B_SPLINE_CURVE_WITH_KNOTS" in parts and "B_SPLINE_CURVE" in parts:
            bc = parts["B_SPLINE_CURVE"]
            kn = parts["B_SPLINE_CURVE_WITH_KNOTS"]
            wts = parts.get("RATIONAL_B_SPLINE_CURVE", [None])[0]
            return _bspline(model, int(bc[0]), [_point(model, r) * mm for r in bc[1]], kn[0], kn[1],
                            None if wts is None else [float(x) for x in wts])
        return "+".join(n for n, _ in model.ent[int(ref)])
    if name == "LINE":
        p = _point(model, a[1]) * mm
        _, va = model.get(a[2], "VECTOR")
        return _Curve("LINE", p=p, d=_direction(model, va[1]))
    if name == "CIRCLE":
        o, x, y, z = _placement(model, a[1])
        r = float(a[2]) * mm
        return _Curve("CIRCLE", o=o * mm, x=x, y=y, a=r, b=r)
    if name == "ELLIPSE":
        o, x, y, z = _placement(model, a[1])
        return _Curve("ELLIPSE", o=o * mm, x=x, y=y, a=float(a[2]) * mm, b=float(a[3]) * mm)
    if name == "B_SPLINE_CURVE_WITH_KNOTS":
        return _bspline(model, int(a[1]), [_point(model, r) * mm for r in a[2]], a[6], a[7], None)
    return name


def _bspline(model, degree, ctrl, mults, knots, weights):
    U = []
    for m, k in zip(mults, knots):
        U += [float(k)] * int(m)
    U = np.array(U)
    P = np.array(ctrl)
    n = len(P)
    if degree < 1 or len(U) != n + degree + 1 or np.any(np.diff(U) < 0):
        raise StepError("STEP: a B-spline curve has inconsistent degree, control points and knots")
    w = np.ones(n) if weights is None else np.array(weights)
    if len(w) != n or np.any(w <= 0):
        raise StepError("STEP: a rational B-spline curve has bad weights")
    return _Curve("B_SPLINE_CURVE_WITH_KNOTS", ctrl=P, knots=U, degree=degree, w=w, t0=U[degree], t1=U[n])


# ---------------------------------------------------------------- edges
def _sample_curve(c, ta, tb, tol):
    """Points from t = ta to t = tb (inclusive) whose chord error is at most tol."""
    if c.kind == "LINE":
        return np.array([ta, tb])
    if c.kind in ("CIRCLE", "ELLIPSE"):
        r = max(c.a, c.b)
        r_min = min(c.a, c.b)
        curv = r / (r_min * r_min) if c.kind == "ELLIPSE" else 1 / r       # largest curvature
        rr = 1 / curv
        dth = 2 * math.acos(max(-1.0, 1 - tol / rr)) if tol < rr else math.pi / 2
        n = max(2, int(math.ceil(abs(tb - ta) * (rr / max(r_min, 1e-300)) / max(dth, 1e-6))) + 1) \
            if c.kind == "ELLIPSE" else max(2, int(math.ceil(abs(tb - ta) / max(dth, 1e-6))) + 1)
        return np.linspace(ta, tb, max(n, 3))
    # B-spline: subdivide until every chord is within tol of the curve
    ts = list(np.linspace(ta, tb, max(4, len(c.ctrl) * 2)))
    for _ in range(30):
        new = [ts[0]]
        changed = False
        for t0, t1 in zip(ts[:-1], ts[1:]):
            p0, p1 = c.eval(t0)[0], c.eval(t1)[0]
            ok = True
            for f in (0.25, 0.5, 0.75):
                tm = t0 + f * (t1 - t0)
                pm = c.eval(tm)[0]
                q = p0 + f * (p1 - p0)
                if np.linalg.norm(pm - q) > tol:
                    ok = False
                    break
            if not ok:
                new.append(0.5 * (t0 + t1))
                changed = True
            new.append(t1)
        ts = new
        if not changed:
            break
    return np.array(ts)


# ---------------------------------------------------------------- polygon tools
def _area2(P):
    x, y = P[:, 0], P[:, 1]
    return float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def _point_in_poly(pt, P):
    x, y = pt
    inside = False
    n = len(P)
    j = n - 1
    for i in range(n):
        xi, yi = P[i]
        xj, yj = P[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _bridge_holes(outer, holes):
    """One simple polygon (index list into a joined point array) from a CCW outer ring and CW holes."""
    pts = [p for p in outer]
    ring = list(range(len(outer)))
    order = sorted(range(len(holes)), key=lambda h: -holes[h][:, 0].max())
    for h in order:
        H = holes[h]
        base = len(pts)
        pts += [p for p in H]
        hi = int(np.argmax(H[:, 0]))
        M = H[hi]
        # nearest ring vertex to the right that is visible (no ring edge crosses the bridge)
        P = np.array([pts[i] for i in ring])
        cand = sorted(range(len(ring)), key=lambda k: (P[k, 0] < M[0] - 1e-12, np.hypot(*(P[k] - M))))
        chosen = None
        for k in cand:
            A = P[k]
            ok = True
            for e in range(len(ring)):
                B0, B1 = P[e], P[(e + 1) % len(ring)]
                if e == k or (e + 1) % len(ring) == k:
                    continue
                if _seg_cross(M, A, B0, B1):
                    ok = False
                    break
            if ok:
                chosen = k
                break
        if chosen is None:
            raise StepError("STEP: could not join a hole of a face to its outer loop")
        hring = [base + (hi + j) % len(H) for j in range(len(H))]
        ring = ring[:chosen + 1] + hring + [hring[0], ring[chosen]] + ring[chosen + 1:]
    return np.array(pts), ring


def _seg_cross(p1, p2, q1, q2):
    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2 = orient(q1, q2, p1), orient(q1, q2, p2)
    d3, d4 = orient(p1, p2, q1), orient(p1, p2, q2)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def _ear_clip(P, ring, metric=(1.0, 1.0)):
    """Triangles (index triples) of the simple polygon P[ring] (counter-clockwise). Each step cuts the best-shaped
    valid ear (area over longest side squared, with the parameters scaled by *metric*); the inside test is done
    for all remaining vertices at once."""
    idx = np.array(ring)
    tris = []
    M = P * np.asarray(metric, float)
    scale = max(np.ptp(P[:, 0]), np.ptp(P[:, 1]), 1e-300)
    eps = 1e-14 * scale * scale
    while len(idx) > 3:
        n = len(idx)
        A, B, C = np.roll(idx, 1), idx, np.roll(idx, -1)
        pa, pb, pc = P[A], P[B], P[C]
        cr = (pb[:, 0] - pa[:, 0]) * (pc[:, 1] - pa[:, 1]) - (pb[:, 1] - pa[:, 1]) * (pc[:, 0] - pa[:, 0])
        ma, mb, mc = M[A], M[B], M[C]
        crm = (mb[:, 0] - ma[:, 0]) * (mc[:, 1] - ma[:, 1]) - (mb[:, 1] - ma[:, 1]) * (mc[:, 0] - ma[:, 0])
        l2 = np.maximum.reduce([((mb - ma) ** 2).sum(1), ((mc - mb) ** 2).sum(1), ((ma - mc) ** 2).sum(1)])
        q = np.where(cr > eps, crm / np.maximum(l2, 1e-300), -np.inf)
        Q = P[idx]
        chosen = None
        for i in np.argsort(-q, kind="stable"):
            if not np.isfinite(q[i]):
                break
            a, b, c = pa[i], pb[i], pc[i]

            def side(p0, p1):
                return (p1[0] - p0[0]) * (Q[:, 1] - p0[1]) - (p1[1] - p0[1]) * (Q[:, 0] - p0[0])
            inside = (side(a, b) >= -eps) & (side(b, c) >= -eps) & (side(c, a) >= -eps)
            same = (np.abs(Q - a).max(1) == 0) | (np.abs(Q - b).max(1) == 0) | (np.abs(Q - c).max(1) == 0)
            if not np.any(inside & ~same):
                chosen = int(i)
                break
        if chosen is None:                                  # nothing clean is left: cut the flattest corner
            chosen = int(np.argmin(np.abs(cr)))
        tris.append((int(A[chosen]), int(B[chosen]), int(C[chosen])))
        idx = np.delete(idx, chosen)
    tris.append(tuple(int(x) for x in idx))
    return tris


def _metric(surf, P):
    k = surf.kind
    if k == "PLANE":
        return (1.0, 1.0)
    if k == "CYLINDRICAL_SURFACE":
        return (surf.a, 1.0)
    if k == "CONICAL_SURFACE":
        return (max(abs(surf.a + float(np.mean(P[:, 1])) * math.tan(surf.b)), 1e-9), 1.0)
    if k == "SPHERICAL_SURFACE":
        return (surf.a * max(math.cos(float(np.mean(P[:, 1]))), 0.1), surf.a)
    return (surf.a + surf.b, surf.b)


# ---------------------------------------------------------------- refinement on the surface
def _refine(surf, UV, tris, boundary_edges, tol, max_points):
    """Split inner edges (new points on the surface) until inner edge midpoints and triangle centres are within
    tol of the surface."""
    UV = [tuple(p) for p in UV]
    X = [surf.eval(p[0], p[1]) for p in UV]
    tris = [list(t) for t in tris]
    edge_tris = {}

    def key(a, b):
        return (a, b) if a < b else (b, a)

    for ti, t in enumerate(tris):
        for k in range(3):
            edge_tris.setdefault(key(t[k], t[(k + 1) % 3]), []).append(ti)
    bset = {key(a, b) for a, b in boundary_edges}
    if surf.kind == "PLANE":
        return np.array(UV), np.array(X), np.array(tris)

    def mid_err(a, b):
        m = surf.eval(0.5 * (UV[a][0] + UV[b][0]), 0.5 * (UV[a][1] + UV[b][1]))
        return float(np.linalg.norm(m - 0.5 * (X[a] + X[b])))

    def centre_err(t):
        a, b, c = t
        m = surf.eval((UV[a][0] + UV[b][0] + UV[c][0]) / 3, (UV[a][1] + UV[b][1] + UV[c][1]) / 3)
        return float(np.linalg.norm(m - (X[a] + X[b] + X[c]) / 3))

    def split_edge(a, b):
        e = key(a, b)
        um = (0.5 * (UV[a][0] + UV[b][0]), 0.5 * (UV[a][1] + UV[b][1]))
        m = len(UV)
        UV.append(um)
        X.append(surf.eval(um[0], um[1]))
        for ti in list(edge_tris.pop(e)):
            t = tris[ti]
            c = [v for v in t if v not in e][0]
            # keep orientation: t is (x, y, z) cyclic; replace the edge (a, b) by (a, m), (m, b)
            i = t.index(a)
            j = t.index(b)
            if (i + 1) % 3 == j:
                t1, t2 = [a, m, c], [m, b, c]
            else:
                t1, t2 = [b, m, c], [m, a, c]
            tris[ti] = t1
            tris.append(t2)
            nt = len(tris) - 1
            for k in range(3):
                ee = key(t[k], t[(k + 1) % 3])
                if ee != e and ti in edge_tris.get(ee, []):
                    edge_tris[ee].remove(ti)
            for idx_t, tt in ((ti, t1), (nt, t2)):
                for k in range(3):
                    edge_tris.setdefault(key(tt[k], tt[(k + 1) % 3]), []).append(idx_t)

    for _ in range(64):
        todo = set()
        for e, ts in edge_tris.items():
            if e in bset:
                continue
            if mid_err(*e) > tol:
                todo.add(e)
        for t in tris:
            if centre_err(t) > tol:
                inner = [key(t[k], t[(k + 1) % 3]) for k in range(3)
                         if key(t[k], t[(k + 1) % 3]) not in bset]
                if inner:
                    todo.add(max(inner, key=lambda e: (UV[e[0]][0] - UV[e[1]][0]) ** 2
                                 + (UV[e[0]][1] - UV[e[1]][1]) ** 2))
        if not todo:
            break
        if len(UV) + len(todo) > max_points:
            raise StepError("STEP: a face needs more than %d points at this chord tolerance" % max_points)
        for e in sorted(todo, key=lambda e: -((UV[e[0]][0] - UV[e[1]][0]) ** 2 + (UV[e[0]][1] - UV[e[1]][1]) ** 2)):
            if e in edge_tris:
                split_edge(*e)
    return np.array(UV), np.array(X), np.array(tris)


# ---------------------------------------------------------------- reading a solid
def _edge_points(model, cache, curves, eref, tol, mm):
    """Points along edge #eref from its first vertex to its second (cached)."""
    e = int(eref)
    if e in cache:
        return cache[e]
    model.enter(e)
    try:
        _, a = model.get(e, "EDGE_CURVE")
        v1 = _point(model, model.get(a[1], "VERTEX_POINT")[1][1]) * mm
        v2 = _point(model, model.get(a[2], "VERTEX_POINT")[1][1]) * mm
        cref = int(a[3])
        if cref not in curves:
            name = model.type_of(cref)
            if name in ("SURFACE_CURVE", "SEAM_CURVE"):
                cref2 = int(model.get(cref)[1][1])
            else:
                cref2 = cref
            curves[cref] = _curve(model, cref2, mm)
        c = curves[cref]
        if isinstance(c, str):
            raise StepError("STEP: edge #%d lies on a %s curve, which this reader does not take" % (e, c))
        same = a[4] in (Enum("T"), "T", True)
        ta, tb = c.param(v1), c.param(v2)
        if c.closed:
            period = 2 * math.pi
            if same:
                while tb <= ta + 1e-12:
                    tb += period
            else:
                while tb >= ta - 1e-12:
                    tb -= period
        elif c.kind == "B_SPLINE_CURVE_WITH_KNOTS" and np.linalg.norm(v1 - v2) < 1e-9 * max(1.0, np.abs(v1).max()):
            ta, tb = (c.t0, c.t1) if same else (c.t1, c.t0)
        ts = _sample_curve(c, ta, tb, tol)
        P = c.eval(ts)
        P[0], P[-1] = v1, v2
        cache[e] = P
        return P
    finally:
        model.leave(e)


def _loop_points(model, cache, curves, loop_ref, tol, mm):
    name, a = model.get(loop_ref)
    if name == "VERTEX_LOOP":
        return np.array([_point(model, model.get(a[1], "VERTEX_POINT")[1][1]) * mm]), []
    if name != "EDGE_LOOP":
        raise StepError("STEP: loop #%d is %s" % (int(loop_ref), name))
    pts, edges = [], []
    for oref in a[1]:
        _, oa = model.get(oref, "ORIENTED_EDGE")
        P = _edge_points(model, cache, curves, oa[3], tol, mm)
        fwd = oa[4] in (Enum("T"), "T", True)
        Q = P if fwd else P[::-1]
        pts.append(Q[:-1])
        edges.append((int(oa[3]), fwd, len(Q) - 1))
    return np.vstack(pts), edges


def _unwrap(vals, period):
    out = np.array(vals, float)
    for i in range(1, len(out)):
        d = out[i] - out[i - 1]
        out[i] -= period * round(d / period)
    return out


def _face_mesh(model, surf, same_sense, loops3d, orients, tol, max_points):
    """Triangles in 3D (points list, triangles list, face sign) for one face."""
    two_pi = 2 * math.pi
    rings2d = []
    for L, ori in zip(loops3d, orients):
        if len(L) < 3:
            continue
        uv, pole = surf.params(L)
        u = uv[:, 0].copy()
        v = uv[:, 1].copy()
        n = len(L)
        if surf.periodic_u and pole.all():
            continue
        newu, newv = [], []
        for k in range(n):
            if pole[k]:                                     # on the axis: two points at the neighbours' turn
                ip, inx = (k - 1) % n, (k + 1) % n
                while pole[ip]:
                    ip = (ip - 1) % n
                while pole[inx]:
                    inx = (inx + 1) % n
                newu += [u[ip], u[inx]]
                newv += [v[k], v[k]]
            else:
                newu.append(u[k])
                newv.append(v[k])
        u, v = np.array(newu), np.array(newv)
        wu = wv = 0
        if surf.periodic_u:
            u = _unwrap(u, two_pi)
            gap = u[0] - u[-1]
            wu = int(round((u[-1] - u[0] + (gap - two_pi * round(gap / two_pi))) / two_pi))
        if surf.periodic_v:
            v = _unwrap(v, two_pi)
            gap = v[0] - v[-1]
            wv = int(round((v[-1] - v[0] + (gap - two_pi * round(gap / two_pi))) / two_pi))
        rings2d.append({"u": u, "v": v, "wu": wu, "wv": wv, "orient": 1 if ori else -1})
    sign = 1.0 if same_sense else -1.0
    polys = _close_param_polygon(surf, rings2d, sign, tol)
    pts_all, tris_all = [], []
    for outer, holes in polys:
        P, ring = _bridge_holes(outer, holes) if holes else (outer, list(range(len(outer))))
        tris = _ear_clip(P, ring, _metric(surf, P))
        bnd = [(ring[k], ring[(k + 1) % len(ring)]) for k in range(len(ring))]
        UV, X, T = _refine(surf, P, tris, bnd, tol, max_points)
        pts_all.append(X)
        tris_all.append(T)
    return pts_all, tris_all, sign


def _param_segment(surf, p0, p1, tol):
    """Interior points of the straight parameter segment p0 -> p1 so that its 3D image has chord error <= tol."""
    if surf.kind == "PLANE":
        return np.zeros((0, 2))
    ts = [0.0, 1.0]
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    for _ in range(40):
        out = [ts[0]]
        changed = False
        for a, b in zip(ts[:-1], ts[1:]):
            A = surf.eval(*(p0 + a * (p1 - p0)))
            B = surf.eval(*(p0 + b * (p1 - p0)))
            M = surf.eval(*(p0 + 0.5 * (a + b) * (p1 - p0)))
            if np.linalg.norm(M - 0.5 * (A + B)) > tol and (b - a) > 1e-6:
                out.append(0.5 * (a + b))
                changed = True
            out.append(b)
        ts = out
        if not changed:
            break
    t = np.array(ts[1:-1])
    return p0 + t[:, None] * (p1 - p0)


def _close_param_polygon(surf, rings, sign, tol):
    """[(outer CCW (k,2), [holes CW])] in the surface parameters, seams and poles closed."""
    two_pi = 2 * math.pi
    closed = [r for r in rings if r["wu"] == 0 and r["wv"] == 0]
    wrapping = [r for r in rings if r["wu"] != 0 or r["wv"] != 0]
    polys = []
    if wrapping:
        if any(r["wu"] and r["wv"] for r in wrapping):
            raise StepError("STEP: a torus face bounded by a loop that winds both ways is not taken")
        axis = 0 if wrapping[0]["wu"] != 0 else 1
        if any((r["wu"] != 0) != (axis == 0) for r in wrapping):
            raise StepError("STEP: a face whose loops wind round different directions is not taken")
        # each wrapping loop as a curve running once round in +a (a = the winding parameter, b = the other)
        curves = []
        for r in wrapping:
            a = (r["u"] if axis == 0 else r["v"]).copy()
            b = (r["v"] if axis == 0 else r["u"]).copy()
            w = r["wu"] if axis == 0 else r["wv"]
            if abs(w) != 1:
                raise StepError("STEP: a loop that winds round a face more than once is not taken")
            weff = w * r["orient"]
            if w < 0:
                a, b = a[::-1], b[::-1]
            k = int(np.argmin(a))
            a = np.roll(a, -k)
            b = np.roll(b, -k)
            a = _unwrap(a, two_pi)
            a = a - two_pi * math.floor(a[0] / two_pi)          # start in [0, 2 pi)
            a = np.append(a, a[0] + two_pi)
            b = np.append(b, b[0])
            curves.append({"a": a, "b": b, "weff": weff})
        curves.sort(key=lambda cv: float(np.mean(cv["b"])))
        # with the face normal along d/du x d/dv the region is on the left of a loop: left of +u is +v, left of +v
        # is -u; the face sign flips it
        bands = []
        if len(curves) == 2:
            bands.append((curves[0], curves[1]))
        elif len(curves) == 1 and surf.kind == "SPHERICAL_SURFACE" and axis == 0:
            cv = curves[0]
            north = (cv["weff"] * sign) > 0
            pole_b = math.pi / 2 if north else -math.pi / 2
            bands.append((cv, {"a": cv["a"].copy(), "b": np.full_like(cv["a"], pole_b), "pole": True}) if north
                         else ({"a": cv["a"].copy(), "b": np.full_like(cv["a"], pole_b), "pole": True}, cv))
        elif len(curves) == 1 and surf.kind == "CONICAL_SURFACE" and axis == 0 and abs(math.tan(surf.b)) > 0:
            cv = curves[0]
            v_apex = -surf.a / math.tan(surf.b)
            plus = (cv["weff"] * sign) > 0
            if plus != (v_apex > float(np.mean(cv["b"]))):
                raise StepError("STEP: a cone face bounded by one loop has its apex on the wrong side")
            cap = {"a": cv["a"].copy(), "b": np.full_like(cv["a"], v_apex), "pole": True}
            bands.append((cv, cap) if plus else (cap, cv))
        else:
            raise StepError("STEP: a face with %d loops round its %s is not taken" % (len(curves), surf.kind))
        for lo, hi in bands:
            # align hi to start near lo's start
            if not hi.get("pole"):
                shift = two_pi * round((lo["a"][0] - hi["a"][0]) / two_pi)
                ha, hb = hi["a"] + shift, hi["b"]
            else:
                ha, hb = lo["a"].copy(), hi["b"]
            la, lb = lo["a"], lo["b"]
            p_lo0 = np.array([la[0], lb[0]])
            p_hi0 = np.array([ha[0], hb[0]])
            seam = _param_segment(surf, p_lo0, p_hi0, tol) if not hi.get("pole") and not lo.get("pole") else \
                _param_segment(surf, p_lo0, np.array([la[0], hb[0]]), tol)
            if hi.get("pole"):
                p_hi0 = np.array([la[0], hb[0]])
            if lo.get("pole"):
                p_lo0 = np.array([ha[0], lb[0]])
                seam = _param_segment(surf, p_lo0, p_hi0, tol)
            seam2 = seam + np.array([two_pi, 0.0])
            low = np.stack([la, lb], 1)                    # from (a0, .) to (a0 + 2 pi, .)
            high = np.stack([ha, hb], 1)
            if lo.get("pole"):
                low = np.stack([ha, lb], 1)
                low[0], low[-1] = p_lo0, p_lo0 + [two_pi, 0]
            if hi.get("pole"):
                high = np.stack([la, hb], 1)
                high[0], high[-1] = p_hi0, p_hi0 + [two_pi, 0]
            ring = np.vstack([low[:-1], low[-1:], seam2, high[::-1][:-1], high[:1], seam[::-1]])
            if axis == 1:
                ring = ring[:, ::-1]
            ring = _dedupe(ring)
            if _area2(ring) < 0:
                ring = ring[::-1]
            polys.append((ring, []))
        for r in closed:                                    # holes in a band
            Q = _dedupe(np.stack([r["u"], r["v"]], 1))
            placed = False
            for Pb, H in polys:
                for sh in (0.0, two_pi, -two_pi, 2 * two_pi):
                    Qs = Q + (np.array([sh, 0.0]) if axis == 0 else np.array([0.0, sh]))
                    if _point_in_poly(Qs[len(Qs) // 2], Pb):
                        H.append(Qs[::-1] if _area2(Qs) > 0 else Qs)
                        placed = True
                        break
                if placed:
                    break
            if not placed:
                raise StepError("STEP: a hole of a face is outside its band")
        return polys
    if not closed:
        if surf.kind == "SPHERICAL_SURFACE":
            return [(_full_rect(surf, 0.0, two_pi, -math.pi / 2, math.pi / 2, tol), [])]
        if surf.kind == "TOROIDAL_SURFACE":
            return [(_full_rect(surf, 0.0, two_pi, -math.pi, math.pi, tol), [])]
        raise StepError("STEP: a face with no bounds on a %s is not closed" % surf.kind)
    Qs = [_dedupe(np.stack([r["u"], r["v"]], 1)) for r in closed]
    areas = [abs(_area2(Q)) for Q in Qs]
    oi = int(np.argmax(areas))
    outer = Qs[oi] if _area2(Qs[oi]) > 0 else Qs[oi][::-1]
    holes = []
    for k, Q in enumerate(Qs):
        if k == oi:
            continue
        Qh = Q
        for sh in ((0, 0), (two_pi, 0), (-two_pi, 0), (0, two_pi), (0, -two_pi)):
            Qh = Q + np.array(sh, float)
            if _point_in_poly(Qh[len(Qh) // 2], outer):
                break
        holes.append(Qh[::-1] if _area2(Qh) > 0 else Qh)
    return [(outer, holes)]


def _full_rect(surf, u0, u1, v0, v1, tol):
    r = surf.a + (surf.b if surf.kind == "TOROIDAL_SURFACE" else 0)
    dth = 2 * math.acos(max(-1.0, 1 - tol / r)) if tol < r else math.pi / 2
    nu = max(3, int(math.ceil((u1 - u0) / dth)))
    rv = surf.a if surf.kind == "SPHERICAL_SURFACE" else surf.b
    dv = 2 * math.acos(max(-1.0, 1 - tol / rv)) if tol < rv else math.pi / 2
    nv = max(2, int(math.ceil((v1 - v0) / dv)))
    us = np.linspace(u0, u1, nu + 1)
    vs = np.linspace(v0, v1, nv + 1)
    ring = [(u, v0) for u in us[:-1]] + [(u1, v) for v in vs[:-1]] + [(u, v1) for u in us[::-1][:-1]] + \
           [(u0, v) for v in vs[::-1][:-1]]
    return np.array(ring)


def _dedupe(P):
    keep = [0]
    for i in range(1, len(P)):
        if np.abs(P[i] - P[keep[-1]]).max() > 1e-12:
            keep.append(i)
    if len(keep) > 1 and np.abs(P[keep[-1]] - P[keep[0]]).max() <= 1e-12:
        keep.pop()
    return P[keep]


# ---------------------------------------------------------------- the op
def read_step_mesh(path_or_text, *, chord_tol_mm=0.05, skip_unsupported=False, max_bytes=MAX_BYTES,
                   max_entities=MAX_ENTITIES, max_depth=MAX_DEPTH, max_points_per_face=2_000_000):
    """Read the closed solids of a STEP file as one triangle mesh in millimetres.

    Returns {vertices_mm (N, 3), faces (M, 3) outward, solids, faces_meshed, length_unit_mm, angle_unit_rad,
    unsupported {type: count}, closed (every edge shared by exactly two triangles), open_edges, chord_tol_mm}."""
    op = "read_step_mesh"
    tol = float(chord_tol_mm)
    if not (math.isfinite(tol) and tol > 0):
        raise ValueError("%s: chord_tol_mm must be > 0" % op)
    if isinstance(path_or_text, (str, os.PathLike)) and not str(path_or_text).lstrip().startswith("ISO-10303-21;"):
        size = os.path.getsize(path_or_text)
        if size > max_bytes:
            raise StepError("%s: the file has %d bytes, more than max_bytes %d" % (op, size, max_bytes))
        with open(path_or_text, "rb") as f:
            raw = f.read(max_bytes + 1)
        text = raw.decode("latin-1")
    else:
        text = str(path_or_text)
        if len(text) > max_bytes:
            raise StepError("%s: the text is longer than max_bytes %d" % (op, max_bytes))
    ent = parse_step_text(text, max_entities=max_entities, max_depth=max_depth)
    model = _Model(ent)
    mm, rad = _units(model)
    if mm is None:
        raise StepError("%s: the file names no length unit; this reader does not guess one" % op)
    placed = sorted({e[0] for e in ent.values() if not isinstance(e, list) and e[0] in ASSEMBLY_TYPES} |
                    {n for e in ent.values() if isinstance(e, list) for n, _ in e if n in ASSEMBLY_TYPES})
    if placed:
        raise StepError("%s: the file places parts with %s; this reader does not apply placements, so it refuses "
                        "rather than put parts in the wrong place" % (op, ", ".join(placed)))
    breps = [eid for eid, e in ent.items() if not isinstance(e, list) and e[0] == "MANIFOLD_SOLID_BREP"]
    if not breps:
        raise StepError("%s: no MANIFOLD_SOLID_BREP in the file" % op)
    unsupported = {}
    faces = []
    for b in breps:
        model.enter(b)
        _, ba = model.get(b)
        shell_name, sa = model.get(ba[1])
        if shell_name != "CLOSED_SHELL":
            raise StepError("%s: solid #%d has a %s, not a CLOSED_SHELL" % (op, b, shell_name))
        for fref in sa[1]:
            fname, fa = model.get(fref)
            if fname != "ADVANCED_FACE":
                unsupported[fname] = unsupported.get(fname, 0) + 1
                continue
            sname = model.type_of(fa[2])
            if sname not in SUPPORTED_SURFACES:
                unsupported[sname] = unsupported.get(sname, 0) + 1
                continue
            faces.append((int(fref), fa))
        model.leave(b)
    if unsupported and not skip_unsupported:
        raise StepError("%s: faces this reader does not take: %s" % (
            op, ", ".join("%s x %d" % (k, v) for k, v in sorted(unsupported.items()))))
    cache, curves = {}, {}
    V, T = [], []
    nv = 0
    for fref, fa in faces:
        surf = _surface(model, fa[2], mm, rad)
        same = fa[3] in (Enum("T"), "T", True)
        loops3d, orients = [], []
        for bref in fa[1]:
            bname, bb = model.get(bref)
            if bname not in ("FACE_OUTER_BOUND", "FACE_BOUND"):
                raise StepError("%s: face #%d has a bound #%d that is %s" % (op, fref, int(bref), bname))
            L, _ = _loop_points(model, cache, curves, bb[1], tol, mm)
            loops3d.append(L)
            orients.append(bb[2] in (Enum("T"), "T", True))
        pts_list, tri_list, sign = _face_mesh(model, surf, same, loops3d, orients, tol, max_points_per_face)
        for X, tri in zip(pts_list, tri_list):
            if len(tri) == 0:
                continue
            # outward: compare each triangle's normal with the face normal at its centre
            c = (X[tri[:, 0]] + X[tri[:, 1]] + X[tri[:, 2]]) / 3
            uvc, _ = surf.params(c)
            nrm = surf.normal(uvc[:, 0], uvc[:, 1]) * sign
            tn = np.cross(X[tri[:, 1]] - X[tri[:, 0]], X[tri[:, 2]] - X[tri[:, 0]])
            flip = np.einsum("ij,ij->i", tn, nrm) < 0
            tri = tri.copy()
            tri[flip] = tri[flip][:, [0, 2, 1]]
            V.append(X)
            T.append(tri + nv)
            nv += len(X)
    if not V:
        raise StepError("%s: nothing to mesh" % op)
    V = np.vstack(V)
    T = np.vstack(T)
    V, T = _weld(V, T, max(1e-9, 1e-6 * tol))
    closed, open_edges = _closed(T)
    return {"vertices_mm": V, "faces": T, "solids": len(breps), "faces_meshed": len(faces), "length_unit_mm": mm,
            "angle_unit_rad": rad, "unsupported": unsupported, "closed": closed, "open_edges": open_edges,
            "chord_tol_mm": tol}


def _weld(V, T, eps):
    q = np.round(V / eps).astype(np.int64)
    _, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    # neighbours across a rounding boundary: merge points within eps by a second pass on shifted grid
    inv = inv.reshape(-1)
    V2 = V[first]
    q2 = np.round(V2 / eps + 0.5).astype(np.int64)
    _, first2, inv2 = np.unique(q2, axis=0, return_index=True, return_inverse=True)
    inv2 = inv2.reshape(-1)
    V3 = V2[first2]
    T = inv2[inv[T]]
    ok = (T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])
    T = T[ok]
    return V3, T


def _closed(T):
    e = np.sort(np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
    _, cnt = np.unique(e, axis=0, return_counts=True)
    bad = int(np.sum(cnt != 2))
    return bad == 0, bad


def mesh_volume_area(vertices, faces):
    """Signed volume (positive for outward triangles) and area of a triangle mesh."""
    V = np.asarray(vertices, float)
    F = np.asarray(faces)
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    vol = float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)
    area = float(np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2)
    return vol, area
