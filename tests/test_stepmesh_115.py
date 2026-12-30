"""stepmesh: a small STEP reader, checked with solids written here whose volume and area have closed forms.

Gates: every solid gives a closed mesh (each edge in exactly two triangles); volume and area converge to the closed
form as the chord tolerance shrinks (error under area x tolerance); every vertex lies on its surface and triangle
centres are within the chord tolerance of it; units (mm, m, inch; radian, degree) are read; untrusted input
(missing references, cycles, deep nesting, too many entities or bytes) and unsupported faces are refused by name.
"""
from contextlib import contextmanager
from copy import deepcopy
import math
from pathlib import Path
import re

import numpy as np
import pytest

import fsi18n
import stepmesh as S
from mesh import read_mesh
from mesh_props import mesh_area, mesh_volume


FIXTURES = Path(__file__).with_name("fixtures") / "stepmesh"


def _read(text, **kwargs):
    return S.read_step_mesh(text, return_info=True, **kwargs)


@contextmanager
def _refuses(pattern):
    with pytest.raises(S.StepError) as raised:
        yield raised
    assert re.search(pattern, raised.value.detail), raised.value.detail


class W:
    def __init__(self, unit="mm"):
        self.lines = []
        self.n = 0
        self.unit = unit
        self.solids = []

    def add(self, s):
        self.n += 1
        self.lines.append("#%d=%s;" % (self.n, s))
        return self.n

    def pt(self, p):
        return self.add("CARTESIAN_POINT('',(%s))" % ",".join(repr(float(x)) for x in p))

    def dir(self, d):
        d = np.asarray(d, float)
        d = d / np.linalg.norm(d)
        return self.add("DIRECTION('',(%s))" % ",".join(repr(float(x)) for x in d))

    def ax(self, o, z=(0, 0, 1), x=(1, 0, 0)):
        return self.add("AXIS2_PLACEMENT_3D('',#%d,#%d,#%d)" % (self.pt(o), self.dir(z), self.dir(x)))

    def vtx(self, p):
        return self.add("VERTEX_POINT('',#%d)" % self.pt(p))

    def line(self, p, d):
        v = self.add("VECTOR('',#%d,1.)" % self.dir(d))
        return self.add("LINE('',#%d,#%d)" % (self.pt(p), v))

    def circle(self, o, z, x, r):
        return self.add("CIRCLE('',#%d,%r)" % (self.ax(o, z, x), float(r)))

    def ellipse(self, o, z, x, a, b):
        return self.add("ELLIPSE('',#%d,%r,%r)" % (self.ax(o, z, x), float(a), float(b)))

    def bspline(self, ctrl, degree, mults, knots, weights=None):
        pts = ",".join("#%d" % self.pt(p) for p in ctrl)
        if weights is None:
            return self.add("B_SPLINE_CURVE_WITH_KNOTS('',%d,(%s),.UNSPECIFIED.,.F.,.F.,(%s),(%s),.UNSPECIFIED.)"
                            % (degree, pts, ",".join(str(m) for m in mults), ",".join(repr(float(k)) for k in knots)))
        return self.add("(BOUNDED_CURVE() B_SPLINE_CURVE(%d,(%s),.UNSPECIFIED.,.F.,.F.) "
                        "B_SPLINE_CURVE_WITH_KNOTS((%s),(%s),.UNSPECIFIED.) CURVE() GEOMETRIC_REPRESENTATION_ITEM() "
                        "RATIONAL_B_SPLINE_CURVE((%s)) REPRESENTATION_ITEM(''))"
                        % (degree, pts, ",".join(str(m) for m in mults), ",".join(repr(float(k)) for k in knots),
                           ",".join(repr(float(w)) for w in weights)))

    def edge(self, v1, v2, curve, same=True):
        return self.add("EDGE_CURVE('',#%d,#%d,#%d,%s)" % (v1, v2, curve, ".T." if same else ".F."))

    def oe(self, e, fwd=True):
        return self.add("ORIENTED_EDGE('',*,*,#%d,%s)" % (e, ".T." if fwd else ".F."))

    def loop(self, oes):
        return self.add("EDGE_LOOP('',(%s))" % ",".join("#%d" % o for o in oes))

    def bound(self, loop, outer=True, orient=True):
        kind = "FACE_OUTER_BOUND" if outer else "FACE_BOUND"
        return self.add("%s('',#%d,%s)" % (kind, loop, ".T." if orient else ".F."))

    def vloop_bound(self, v):
        return self.add("FACE_OUTER_BOUND('',#%d,.T.)" % self.add("VERTEX_LOOP('',#%d)" % v))

    def plane(self, o, z, x):
        return self.add("PLANE('',#%d)" % self.ax(o, z, x))

    def cyl(self, o, z, x, r):
        return self.add("CYLINDRICAL_SURFACE('',#%d,%r)" % (self.ax(o, z, x), float(r)))

    def cone(self, o, z, x, r, semi):
        return self.add("CONICAL_SURFACE('',#%d,%r,%r)" % (self.ax(o, z, x), float(r), float(semi)))

    def sphere(self, o, r):
        return self.add("SPHERICAL_SURFACE('',#%d,%r)" % (self.ax(o), float(r)))

    def torus(self, o, R, r):
        return self.add("TOROIDAL_SURFACE('',#%d,%r,%r)" % (self.ax(o), float(R), float(r)))

    def face(self, bounds, surf, same=True):
        return self.add("ADVANCED_FACE('',(%s),#%d,%s)" % (",".join("#%d" % b for b in bounds), surf,
                                                         ".T." if same else ".F."))

    def shell(self, faces):
        return self.add("CLOSED_SHELL('',(%s))" % ",".join("#%d" % f for f in faces))

    def solid(self, faces, void=None):
        sh = self.shell(faces)
        if void is None:
            solid = self.add("MANIFOLD_SOLID_BREP('',#%d)" % sh)
        else:
            oriented = self.add("ORIENTED_CLOSED_SHELL('',*,#%d,.F.)" % void)
            solid = self.add("BREP_WITH_VOIDS('',#%d,(#%d))" % (sh, oriented))
        self.solids.append(solid)
        return solid

    def context(self, angle="radian", uncertainty=None):
        if self.unit == "mm":
            lu = self.add("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))")
        elif self.unit == "m":
            lu = self.add("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT($,.METRE.))")
        else:                                        # Inch / インチ
            mm = self.add("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))")
            dim = self.add("DIMENSIONAL_EXPONENTS(1.,0.,0.,0.,0.,0.,0.)")
            mw = self.add("LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(25.4),#%d)" % mm)
            lu = self.add("(CONVERSION_BASED_UNIT('INCH',#%d) LENGTH_UNIT() NAMED_UNIT(#%d))" % (mw, dim))
        if angle == "radian":
            au = self.add("(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))")
        else:
            rad = self.add("(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))")
            dim = self.add("DIMENSIONAL_EXPONENTS(0.,0.,0.,0.,0.,0.,0.)")
            mw = self.add("PLANE_ANGLE_MEASURE_WITH_UNIT(PLANE_ANGLE_MEASURE(0.017453292519943295),#%d)" % rad)
            au = self.add("(CONVERSION_BASED_UNIT('DEGREE',#%d) NAMED_UNIT(#%d) PLANE_ANGLE_UNIT())" % (mw, dim))
        bound = ""
        if uncertainty is not None:
            u = self.add("UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(%r),#%d,'','')" % (uncertainty, lu))
            bound = "GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#%d)) " % u
        return self.add("(GEOMETRIC_REPRESENTATION_CONTEXT(3) %sGLOBAL_UNIT_ASSIGNED_CONTEXT((#%d,#%d)) "
                        "REPRESENTATION_CONTEXT('',''))" % (bound, lu, au))

    def text(self, angle="radian", uncertainty=None, *, represent=True):
        if represent:
            self.add("ADVANCED_BREP_SHAPE_REPRESENTATION('',(%s),#%d)"
                     % (",".join("#%d" % s for s in self.solids), self.context(angle, uncertainty)))
        return ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('test solid'),'2;1');\nFILE_NAME('t.stp','2026-12-29',(''),"
                "(''),'','','');\nFILE_SCHEMA(('AUTOMOTIVE_DESIGN'));\nENDSEC;\nDATA;\n" + "\n".join(self.lines)
                + "\nENDSEC;\nEND-ISO-10303-21;\n")


# ---------------------------------------------------------------- solids
def cylinder(r=10.0, h=30.0, unit="mm", seam=False, rational=False, s=1.0, support="cylinder"):
    """Cylinder of radius r, height h, axis z from 0 to h (values in file units)."""
    w = W(unit)
    va, vb = w.vtx((r, 0, 0)), w.vtx((r, 0, h))
    if rational:
        ca, cb = rational_circle(w, (0, 0, 0), r), rational_circle(w, (0, 0, h), r)
    else:
        ca = w.circle((0, 0, 0), (0, 0, 1), (1, 0, 0), r)
        cb = w.circle((0, 0, h), (0, 0, 1), (1, 0, 0), r)
    ea, eb = w.edge(va, va, ca), w.edge(vb, vb, cb)
    bottom = w.face([w.bound(w.loop([w.oe(ea, True)]))], w.plane((0, 0, 0), (0, 0, 1), (1, 0, 0)), False)
    top = w.face([w.bound(w.loop([w.oe(eb, True)]))], w.plane((0, 0, h), (0, 0, 1), (1, 0, 0)), True)
    if support == "revolution":
        profile = w.line((r, 0, 0), (0, 0, 1))
        axis = w.add(f"AXIS1_PLACEMENT('',#{w.pt((0, 0, 0))},#{w.dir((0, 0, 1))})")
        cs = w.add(f"SURFACE_OF_REVOLUTION('',#{profile},#{axis})")
    elif support in ("extrusion", "spline extrusion"):
        axis = w.add(f"VECTOR('',#{w.dir((0, 0, 1))},3.)")
        profile = (rational_circle(w, (0, 0, 0), r) if support == "spline extrusion"
                   else w.circle((0, 0, 0), (0, 0, 1), (1, 0, 0), r))
        cs = w.add(f"SURFACE_OF_LINEAR_EXTRUSION('',#{profile},#{axis})")
    else:
        base_radius = r - 1 if support == "offset" else r
        cs = w.cyl((0, 0, 0), (0, 0, 1), (1, 0, 0), base_radius)
        if support == "offset":
            cs = w.add(f"OFFSET_SURFACE('',#{cs},1.,.F.)")
    if seam:
        es = w.edge(va, vb, w.line((r, 0, 0), (0, 0, 1)))
        side = w.face([w.bound(w.loop([w.oe(ea, True), w.oe(es, True), w.oe(eb, False), w.oe(es, False)]))], cs, True)
    else:
        side = w.face([w.bound(w.loop([w.oe(ea, True)])), w.bound(w.loop([w.oe(eb, False)]), outer=False)], cs, True)
    w.solid([bottom, top, side])
    return w.text()


def rational_circle(w, o, r):
    """A full circle in the z plane as a rational quadratic B-spline (9 control points)."""
    s = math.sqrt(0.5)
    cx, cy, cz = o
    P = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1), (1, 0)]
    ctrl = [(cx + r * a, cy + r * b, cz) for a, b in P]
    wts = [1, s, 1, s, 1, s, 1, s, 1]
    return w.bspline(ctrl, 2, [3, 2, 2, 2, 3], [0, 0.25, 0.5, 0.75, 1.0], wts)


def box_with_hole(a=40.0, b=30.0, c=20.0, r=6.0, cx=15.0, cy=12.0):
    """Box [0,a]x[0,b]x[0,c] with a vertical hole of radius r at (cx, cy)."""
    w = W()
    P = [(0, 0, 0), (a, 0, 0), (a, b, 0), (0, b, 0), (0, 0, c), (a, 0, c), (a, b, c), (0, b, c)]
    V = [w.vtx(p) for p in P]
    E = {}

    def edge(i, j):
        if (i, j) in E:
            return E[(i, j)], True
        if (j, i) in E:
            return E[(j, i)], False
        d = np.subtract(P[j], P[i])
        E[(i, j)] = w.edge(V[i], V[j], w.line(P[i], d))
        return E[(i, j)], True

    def quad(idx, o, z, x, extra_bounds=()):
        oes = []
        for k in range(4):
            e, f = edge(idx[k], idx[(k + 1) % 4])
            oes.append(w.oe(e, f))
        return w.face([w.bound(w.loop(oes))] + list(extra_bounds), w.plane(o, z, x), True)

    hv0, hv1 = w.vtx((cx + r, cy, 0)), w.vtx((cx + r, cy, c))
    hc0 = w.edge(hv0, hv0, w.circle((cx, cy, 0), (0, 0, 1), (1, 0, 0), r))
    hc1 = w.edge(hv1, hv1, w.circle((cx, cy, c), (0, 0, 1), (1, 0, 0), r))
    F = [quad([0, 3, 2, 1], (0, 0, 0), (0, 0, -1), (1, 0, 0), [w.bound(w.loop([w.oe(hc0, True)]), outer=False)]),
         quad([4, 5, 6, 7], (0, 0, c), (0, 0, 1), (1, 0, 0), [w.bound(w.loop([w.oe(hc1, False)]), outer=False)]),
         quad([0, 1, 5, 4], (0, 0, 0), (0, -1, 0), (1, 0, 0)), quad([1, 2, 6, 5], (a, 0, 0), (1, 0, 0), (0, 1, 0)),
         quad([2, 3, 7, 6], (0, b, 0), (0, 1, 0), (1, 0, 0)), quad([3, 0, 4, 7], (0, 0, 0), (-1, 0, 0), (0, 1, 0))]
    hs = w.cyl((cx, cy, 0), (0, 0, 1), (1, 0, 0), r)
    F.append(w.face([w.bound(w.loop([w.oe(hc0, False)])), w.bound(w.loop([w.oe(hc1, True)]), outer=False)], hs, False))
    w.solid(F)
    return w.text()


def frustum(r0=12.0, r1=5.0, h=20.0, angle="radian"):
    w = W()
    semi = math.atan((r0 - r1) / h)
    va, vb = w.vtx((r0, 0, 0)), w.vtx((r1, 0, h))
    ea = w.edge(va, va, w.circle((0, 0, 0), (0, 0, 1), (1, 0, 0), r0))
    eb = w.edge(vb, vb, w.circle((0, 0, h), (0, 0, 1), (1, 0, 0), r1))
    bottom = w.face([w.bound(w.loop([w.oe(ea)]))], w.plane((0, 0, 0), (0, 0, 1), (1, 0, 0)), False)
    top = w.face([w.bound(w.loop([w.oe(eb)]))], w.plane((0, 0, h), (0, 0, 1), (1, 0, 0)), True)
    # STEP takes a positive semi-angle: place the cone at the top, axis down, radius r1 there
    sv = semi if angle == "radian" else math.degrees(semi)
    cs = w.cone((0, 0, h), (0, 0, -1), (1, 0, 0), r1, sv)
    side = w.face([w.bound(w.loop([w.oe(ea)])), w.bound(w.loop([w.oe(eb, False)]), outer=False)], cs, True)
    w.solid([bottom, top, side])
    return w.text(angle)


def sphere(r=15.0):
    w = W()
    v = w.vtx((0, 0, r))
    w.solid([w.face([w.vloop_bound(v)], w.sphere((1.0, 2.0, 3.0), r), True)])
    t = w.text()
    return t.replace("CARTESIAN_POINT('',(0.0,0.0,15.0))", "CARTESIAN_POINT('',(1.0,2.0,18.0))")


def torus(R=20.0, r=5.0):
    w = W()
    v = w.vtx((R + r, 0, 0))
    w.solid([w.face([w.vloop_bound(v)], w.torus((0, 0, 0), R, r), True)])
    return w.text()


def slanted_cylinder(r=8.0, h0=10.0, slope=0.5):
    """Cylinder from z = 0 to the plane z = h0 + slope * x: the top edge is an ellipse."""
    w = W()
    va, vb = w.vtx((r, 0, 0)), w.vtx((r, 0, h0 + slope * r))
    ea = w.edge(va, va, w.circle((0, 0, 0), (0, 0, 1), (1, 0, 0), r))
    n = np.array([-slope, 0, 1.0]) / math.hypot(slope, 1)
    xe = np.array([1.0, 0, slope]) / math.hypot(slope, 1)
    eb = w.edge(vb, vb, w.ellipse((0, 0, h0), n, xe, r * math.hypot(slope, 1), r))
    bottom = w.face([w.bound(w.loop([w.oe(ea)]))], w.plane((0, 0, 0), (0, 0, 1), (1, 0, 0)), False)
    top = w.face([w.bound(w.loop([w.oe(eb)]))], w.plane((0, 0, h0), n, xe), True)
    side = w.face([w.bound(w.loop([w.oe(ea)])), w.bound(w.loop([w.oe(eb, False)]), outer=False)],
                  w.cyl((0, 0, 0), (0, 0, 1), (1, 0, 0), r), True)
    w.solid([bottom, top, side])
    return w.text()


def spline_plate(a=30.0, b=20.0, c=4.0):
    """A plate whose vertical edges are straight lines written as cubic B-splines."""
    w = W()
    P = [(0, 0, 0), (a, 0, 0), (a, b, 0), (0, b, 0), (0, 0, c), (a, 0, c), (a, b, c), (0, b, c)]
    V = [w.vtx(p) for p in P]
    E = {}

    def edge(i, j):
        if (i, j) in E:
            return E[(i, j)], True
        if (j, i) in E:
            return E[(j, i)], False
        p0, p1 = np.array(P[i], float), np.array(P[j], float)
        ctrl = [p0 + (p1 - p0) * t for t in (0, 0.2, 0.55, 1.0)]
        E[(i, j)] = w.edge(V[i], V[j], w.bspline(ctrl, 3, [4, 4], [0.0, 1.0]))
        return E[(i, j)], True

    def quad(idx, o, z, x):
        oes = []
        for k in range(4):
            e, f = edge(idx[k], idx[(k + 1) % 4])
            oes.append(w.oe(e, f))
        return w.face([w.bound(w.loop(oes))], w.plane(o, z, x), True)

    F = [quad([0, 3, 2, 1], (0, 0, 0), (0, 0, -1), (1, 0, 0)), quad([4, 5, 6, 7], (0, 0, c), (0, 0, 1), (1, 0, 0)),
         quad([0, 1, 5, 4], (0, 0, 0), (0, -1, 0), (1, 0, 0)), quad([1, 2, 6, 5], (a, 0, 0), (1, 0, 0), (0, 1, 0)),
         quad([2, 3, 7, 6], (0, b, 0), (0, 1, 0), (1, 0, 0)), quad([3, 0, 4, 7], (0, 0, 0), (-1, 0, 0), (0, 1, 0))]
    w.solid(F)
    return w.text()


def pointed_cone(r=10.0, h=24.0):
    """Cone with its base on z = 0 and its apex at (0, 0, h); the apex is a vertex loop of the side face."""
    w = W()
    semi = math.atan(r / h)
    va = w.vtx((r, 0, 0))
    apex = w.vtx((0, 0, h))
    ea = w.edge(va, va, w.circle((0, 0, 0), (0, 0, 1), (1, 0, 0), r))
    bottom = w.face([w.bound(w.loop([w.oe(ea)]))], w.plane((0, 0, 0), (0, 0, 1), (1, 0, 0)), False)
    cs = w.cone((0, 0, h), (0, 0, -1), (1, 0, 0), 0.0, semi)
    side = w.face([w.bound(w.loop([w.oe(ea)])), w.add("FACE_BOUND('',#%d,.T.)" % w.add("VERTEX_LOOP('',#%d)" % apex))],
                  cs, True)
    w.solid([bottom, side])
    return w.text()


def _assert_wound(faces):
    directed = faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    _, inverse, counts = np.unique(np.sort(directed, axis=1), axis=0, return_inverse=True, return_counts=True)
    assert np.all(counts == 2)
    assert np.all(np.bincount(inverse.ravel(), weights=np.where(directed[:, 0] < directed[:, 1], 1, -1)) == 0)


CASES = {
    "cylinder band": (lambda: cylinder(), math.pi * 100 * 30, 2 * math.pi * 100 + 2 * math.pi * 10 * 30, 10.0),
    "cylinder seam": (lambda: cylinder(seam=True), math.pi * 100 * 30, 2 * math.pi * 100 + 2 * math.pi * 300, 10.0),
    "cylinder rational": (lambda: cylinder(rational=True), math.pi * 100 * 30, 2 * math.pi * 100 + 2 * math.pi * 300,
                          10.0),
    "box with hole": (lambda: box_with_hole(), 40 * 30 * 20 - math.pi * 36 * 20,
                      2 * (1200 + 800 + 600) - 2 * math.pi * 36 + 2 * math.pi * 6 * 20, 6.0),
    "frustum degrees": (lambda: frustum(angle="degree"), math.pi * 20 / 3 * (144 + 60 + 25),
                        math.pi * (144 + 25) + math.pi * 17 * math.hypot(7, 20), 5.0),
    "pointed cone": (lambda: pointed_cone(), math.pi * 100 * 24 / 3, math.pi * 100 + math.pi * 10 * 26, 10.0),
    "sphere": (lambda: sphere(), 4 / 3 * math.pi * 15 ** 3, 4 * math.pi * 225, 15.0),
    "torus": (lambda: torus(), 2 * math.pi ** 2 * 20 * 25, 4 * math.pi ** 2 * 100, 5.0),
    "slanted (ellipse edge)": (lambda: slanted_cylinder(), math.pi * 64 * 10,
                               math.pi * 64 + math.pi * 8 * 8 * math.hypot(0.5, 1) + 2 * math.pi * 8 * 10, 8.0),
    "spline plate": (lambda: spline_plate(), 30 * 20 * 4, 2 * (600 + 120 + 80), 1e9),
}


@pytest.mark.parametrize("name", list(CASES))
def test_closed_and_converges(name):
    make, V0, A0, rmin = CASES[name]
    txt = make()
    errs = []
    for tol in (0.2, 0.05):
        (vertices, faces), info = _read(txt, chord_tol_mm=tol)
        assert info["closed"] and info["open_edges"] == 0 and info["unsupported"] == {}
        _assert_wound(faces)
        v, a = S.mesh_volume_area(vertices, faces)
        assert v == pytest.approx(info["volume_mm3"])
        assert a == pytest.approx(info["area_mm2"])
        assert v > 0                                        # triangles face outwards
        assert abs(v - V0) <= 1.5 * A0 * tol                # inscribed: the deficit is at most area x tolerance
        errs.append(abs(v - V0))
        assert abs(a - A0) <= max(2 * A0 * tol / rmin, 1e-9 * A0)   # chords of curvature radius rmin: O(tol / rmin)
    assert errs[1] <= errs[0] or errs[0] <= 1e-9 * V0       # a finer tolerance does not get worse


def test_points_on_surface_and_chord_error():
    tol = 0.05
    V, F = S.read_step_mesh(sphere(), chord_tol_mm=tol)
    c = np.array([1.0, 2.0, 3.0])
    assert np.abs(np.linalg.norm(V - c, axis=1) - 15).max() <= 1e-9
    cen = V[F].mean(1)
    assert (15 - np.linalg.norm(cen - c, axis=1)).max() <= tol * 1.0001
    V, F = S.read_step_mesh(torus(), chord_tol_mm=tol)
    d = np.hypot(np.hypot(V[:, 0], V[:, 1]) - 20, V[:, 2])
    assert np.abs(d - 5).max() <= 1e-9
    cen = V[F].mean(1)
    dc = np.hypot(np.hypot(cen[:, 0], cen[:, 1]) - 20, cen[:, 2])
    assert (5 - dc).max() <= tol * 1.0001


def test_units():
    mesh, mm = _read(cylinder(r=1.0, h=2.0, unit="inch"), chord_tol_mm=0.05)
    assert mm["length_unit_mm"] == pytest.approx(25.4, rel=1e-12)
    v = mesh_volume(mesh)
    assert abs(v - math.pi * 25.4 ** 3 * 2) <= 1.5 * (2 * math.pi * 25.4 ** 2 * 3) * 0.05
    (vertices, _), m = _read(cylinder(r=0.01, h=0.03, unit="m"), chord_tol_mm=0.05)
    assert m["length_unit_mm"] == pytest.approx(1000.0)
    assert np.ptp(vertices[:, 2]) == pytest.approx(30.0, rel=1e-12)
    dv, d = _read(frustum(angle="degree"), chord_tol_mm=0.05)
    rr = S.read_step_mesh(frustum(angle="radian"), chord_tol_mm=0.05)
    assert d["angle_unit_rad"] == pytest.approx(math.pi / 180)
    assert mesh_volume(dv) == pytest.approx(mesh_volume(rr), rel=1e-12)


def test_refuses_untrusted_and_unsupported():
    good = cylinder()
    with _refuses("points to no entity"):
        S.read_step_mesh(good.replace("MANIFOLD_SOLID_BREP('',#", "MANIFOLD_SOLID_BREP('',#9999"))
    with _refuses("nested deeper"):
        S.read_step_mesh(good, max_depth=1)
    with _refuses("more than 5 entities"):
        S.read_step_mesh(good, max_entities=5)
    with _refuses("max_bytes"):
        S.read_step_mesh(good, max_bytes=100)
    with _refuses("not an ISO-10303-21"):
        S.read_step_mesh("ISO-10303-21;\nHEADER;ENDSEC;\n")
    with _refuses("no length unit"):
        S.read_step_mesh(good.replace("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))",
                                      "(NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))"))
    # A cycle in an active conversion chain. / 使用中の換算単位が循環参照する。
    cyc = re.sub(r"#(\d+)=\(LENGTH_UNIT\(\) NAMED_UNIT\(\*\) SI_UNIT\(\.MILLI\.,\.METRE\.\)\);",
                 r"#\1=(CONVERSION_BASED_UNIT('X',#9900) LENGTH_UNIT() NAMED_UNIT(*));\n"
                 r"#9900=LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(2.),#\1);", good)
    with _refuses("cycle"):
        S.read_step_mesh(cyc)
    # Two unsupported faces, identified by name, count and ID. / 非対応の二面を名前・件数・ID で通知する。
    bad = good.replace("CYLINDRICAL_SURFACE(", "RECTANGULAR_TRIMMED_SURFACE(")
    bad = bad.replace("PLANE('',#", "B_SPLINE_SURFACE('',#", 1)
    with _refuses(r"B_SPLINE_SURFACE x 1, RECTANGULAR_TRIMMED_SURFACE x 1") as refused:
        S.read_step_mesh(bad)
    assert refused.value.reason == "unsupported" and str(refused.value).startswith(
        "This reader could not handle some of the shapes in this STEP file")
    with _refuses("requires return_info"):
        S.read_step_mesh(bad, skip_unsupported=True)
    _, r = _read(bad, skip_unsupported=True)
    assert r["unsupported"] == {"B_SPLINE_SURFACE": 1, "RECTANGULAR_TRIMMED_SURFACE": 1}
    assert not r["closed"] and r["volume_mm3"] is None
    assert (r["solids"], r["solids_in_file"], r["faces_meshed"], r["faces_in_file"]) == (0, 1, 1, 3)
    assert len(r["omitted_solids"]) == 1 and len(r["omitted_faces"]) == 2 and r["open_edges"] > 0
    with pytest.raises(ValueError):
        S.read_step_mesh(good, chord_tol_mm=0.0)
    asm = good.replace("ENDSEC;\nEND-ISO", "#9000=ITEM_DEFINED_TRANSFORMATION('','',$,$);\nENDSEC;\nEND-ISO")
    with _refuses("does not apply placements"):
        S.read_step_mesh(asm)


def test_comments_strings_and_order():
    txt = cylinder()
    head, data = txt.split("DATA;\n")
    lines = data.split("\n")
    body = [l for l in lines if l.startswith("#")]
    rest = [l for l in lines if not l.startswith("#")]
    shuffled = body[::-1]                                     # entity order does not matter
    alt = head + "DATA;\n/* a comment with ' and ; */\n" + "\n".join(shuffled) + "\n" + "\n".join(rest)
    alt = alt.replace("FILE_DESCRIPTION(('test solid')", "FILE_DESCRIPTION(('it''s a solid')")
    a = S.read_step_mesh(txt, chord_tol_mm=0.1)
    b = S.read_step_mesh(alt, chord_tol_mm=0.1)
    assert mesh_volume(a) == pytest.approx(mesh_volume(b), rel=1e-12)


@pytest.mark.parametrize(("old", "new"), [
    ("'t.stp'", "'DATA;'"),
    ("MANIFOLD_SOLID_BREP(''", "MANIFOLD_SOLID_BREP('ENDSEC;'"),
    ("\nDATA;", "\nDATA \n ;"),
])
def test_section_delimiters_outside_quoted_strings(old, new):
    original = cylinder()
    assert old in original
    mesh = S.read_step_mesh(original.replace(old, new))
    assert mesh_volume(mesh) == pytest.approx(mesh_volume(S.read_step_mesh(original)))


def test_only_assigned_units_count():
    good = cylinder()
    stray = good.replace("\nENDSEC;\nEND-ISO", "\n#9999=(LENGTH_UNIT()SI_UNIT($,.METRE.));\nENDSEC;\nEND-ISO")
    assert _read(stray)[1]["length_unit_mm"] == 1.0
    missing = re.sub(r"(GLOBAL_UNIT_ASSIGNED_CONTEXT\(\()#\d+,", r"\1", stray)
    with _refuses("no length unit for solid"):
        S.read_step_mesh(missing)


def _cube_faces(w, size, lower):
    bits = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
                     [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]])
    xyz = size * bits + lower
    vertices = [w.vtx(p) for p in xyz]
    edges, faces = {}, []
    for loop in ([3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]):
        uses = []
        for i, j in zip(loop, loop[1:] + loop[:1]):
            a, b = sorted((i, j))
            if (a, b) not in edges:
                edges[a, b] = w.edge(vertices[a], vertices[b], w.line(xyz[a], xyz[b] - xyz[a]))
            uses.append(w.oe(edges[a, b], i == a))
        p, q, r = xyz[loop[:3]]
        surf = w.plane(p, np.cross(q - p, r - p), q - p)
        faces.append(w.face([w.bound(w.loop(uses))], surf))
    return faces


@pytest.mark.parametrize("shift_plane", [False, True])
def test_context_uncertainty_keeps_shared_edges_and_counts_gap(shift_plane):
    w = W("inch")
    w.solid(_cube_faces(w, 1, (0, 0, 0)))
    # Move one support object; keep the topological vertices fixed. / 頂点を残し、支持幾何だけを移動する。
    records = S.parse_step_text(deepcopy(w).text())
    if shift_plane:
        placement = next(a[1] for k, a in records.values() if k == "PLANE")
        point = records[placement][1][1]
    else:
        point = next(a[1] for k, a in records.values() if k == "LINE")
    x, y, z = records[point][1][1]
    w.lines[point - 1] = f"#{point}=CARTESIAN_POINT('',({x!r},{y!r},{z + .0002!r}));"
    text = w.text(uncertainty=.001)
    mesh, info = _read(text)
    assert info["closed"] and info["volume_mm3"] == pytest.approx(25.4 ** 3)
    assert info["source_gap_mm"] == pytest.approx(.0002 * 25.4)
    assert info["sampled_chord_error_mm"] >= info["source_gap_mm"]
    _assert_wound(mesh[1])
    mesh, info = _read(text, chord_tol_mm=.002)
    assert info["closed"] and info["source_gap_mm"] == pytest.approx(.0002 * 25.4)
    assert info["sampled_chord_error_mm"] >= info["source_gap_mm"] > info["chord_tol_mm"]
    _assert_wound(mesh[1])
    assert np.any(np.isclose(np.abs(mesh[0][:, 2]), .0001 * 25.4, atol=1e-10))
    assert mesh_volume(mesh) == pytest.approx(25.4 ** 3, rel=.001)
    with _refuses("one sixth") as refused:
        _read(text.replace(f"{z + .0002!r}));", f"{z + .2!r}));"), chord_tol_mm=.2)
    assert refused.value.reason == "source_gap"


def test_periodic_cut_preserves_vertical_segments_and_both_rims():
    w = W()
    r, low, high = 2., 2., 3.
    far = (r, 0., low)
    near = (-r, 0., low)
    far_upper = (r, 0., high)
    near_upper = (-r, 0., high)
    v0 = w.vtx((r, 0., 0.))
    ha, hb, la, lb = [w.vtx(p) for p in (far_upper, near_upper, near, far)]
    direction = (0, 0, 1)
    x = (1, 0, 0)
    rim0 = w.edge(v0, v0, w.circle((0, 0, 0), direction, x, r))
    top = w.edge(ha, hb, w.circle((0, 0, high), direction, x, r))
    step_down = w.edge(hb, la, w.line(near_upper, (0, 0, -1)))
    bottom = w.edge(la, lb, w.circle((0, 0, low), direction, x, r))
    step_up = w.edge(lb, ha, w.line(far, direction))
    diameter_top = w.edge(hb, ha, w.line(near_upper, x))
    diameter_bottom = w.edge(lb, la, w.line(far, (-1, 0, 0)))

    def boundary(*uses, orient=True):
        return w.bound(w.loop([w.oe(abs(e), e > 0) for e in uses]), orient=orient)

    faces = [
        w.face([boundary(-rim0)], w.plane((0, 0, 0), (0, 0, -1), x)),
        w.face([boundary(rim0), boundary(top, step_down, bottom, step_up, orient=False)],
               w.cyl((0, 0, 0), direction, x, r)),
        w.face([boundary(top, diameter_top)], w.plane((0, 0, high), direction, x)),
        w.face([boundary(bottom, diameter_bottom)], w.plane((0, 0, low), direction, x)),
        w.face([boundary(-diameter_bottom, step_up, -diameter_top, step_down)], w.plane(near, (0, -1, 0), x)),
    ]
    w.solid(faces)
    tolerance = .025
    (vertices, triangles), info = _read(w.text(), chord_tol_mm=tolerance)
    assert info["closed"] and info["solids"] == 1
    _assert_wound(triangles)
    assert info["volume_mm3"] == pytest.approx(math.pi * r ** 2 * (low + high) / 2, rel=.01)
    assert info["area_mm2"] == pytest.approx(math.pi * r * (low + high + 2 * r) + 2 * r * (high - low), rel=.01)
    assert np.max(vertices[:, 2]) == high


@pytest.mark.parametrize("kind", ["cone", "sphere"])
def test_meridian_trims_share_the_apex_or_poles(kind):
    w = W()
    r, h = 8., 12.
    if kind == "cone":
        p, q, tip = (r, 0, 0), (-r, 0, 0), (0, 0, h)
        a, b, c = (w.vtx(point) for point in (p, q, tip))
        arc = w.edge(a, b, w.circle((0, 0, 0), (0, 0, 1), (1, 0, 0), r))
        chord = w.edge(b, a, w.line(q, (1, 0, 0)))
        up = w.edge(b, c, w.line(q, (r, 0, h)))
        down = w.edge(c, a, w.line(tip, (r, 0, -h)))
        cone = w.cone(tip, (0, 0, -1), (1, 0, 0), 0, math.atan(r / h))
        cut = w.plane(p, (0, -1, 0), (1, 0, 0))
        floor = w.plane(p, (0, 0, -1), (1, 0, 0))
        w.solid([w.face([w.bound(w.loop([w.oe(arc), w.oe(up), w.oe(down)]))], cone),
                 w.face([w.bound(w.loop([w.oe(chord), w.oe(down, False), w.oe(up, False)]))], cut),
                 w.face([w.bound(w.loop([w.oe(chord, False), w.oe(arc, False)]))], floor)])
        volume = math.pi * r**2 * h / 6
        area = math.pi * r * (r + math.hypot(r, h)) / 2 + r * h
    else:
        a, b = w.vtx((0, 0, r)), w.vtx((0, 0, -r))
        circle = w.circle((0, 0, 0), (0, 1, 0), (0, 0, 1), r)
        e, f = w.edge(a, b, circle), w.edge(b, a, circle)
        w.solid([w.face([w.bound(w.loop([w.oe(e), w.oe(f)]))], w.sphere((0, 0, 0), r)),
                 w.face([w.bound(w.loop([w.oe(f, False), w.oe(e, False)]))],
                        w.plane((0, 0, 0), (0, -1, 0), (0, 0, 1)))])
        volume, area = 2 * math.pi * r**3 / 3, 3 * math.pi * r**2
    mesh, info = _read(w.text())
    assert info["closed"] and info["source_gap_mm"] < 1e-9
    _assert_wound(mesh[1])
    assert mesh_volume(mesh) == pytest.approx(volume, rel=.01)
    assert mesh_area(mesh) == pytest.approx(area, rel=.01)
    assert mesh[0][:, 1].min() == pytest.approx(0., abs=1e-12)


def test_planar_hole_with_reversed_bound_labels():
    text = box_with_hole()
    a, b = next(re.finditer(r"ADVANCED_FACE\('',\(#(\d+),#(\d+)\)", text)).groups()
    text = text.replace(f"#{a}=FACE_OUTER_BOUND", f"#{a}=FACE_BOUND")
    text = text.replace(f"#{b}=FACE_BOUND", f"#{b}=FACE_OUTER_BOUND")
    mesh, info = _read(text)
    assert info["closed"] and info["faces_meshed"] == 7
    assert mesh_volume(mesh) == pytest.approx((40 * 30 - math.pi * 6**2) * 20, rel=.002)
    _assert_wound(mesh[1])


def test_bounds_tree_keeps_all_overlaps_and_exact_contacts():
    rng = np.random.default_rng(9)
    lo = rng.uniform(-1, 1, (256, 3))
    hi = lo + rng.uniform(0, .5, lo.shape)
    lo[1, 0], lo[1, 1:] = hi[0, 0], lo[0, 1:]
    hi[1] = lo[1] + .3
    eps = 1e-8
    a, b = np.triu_indices(len(lo), 1)
    touches = np.all((lo[a] <= hi[b] + eps) & (lo[b] <= hi[a] + eps), axis=1)
    expected = set(zip(a[touches], b[touches]))
    observed = [(min(i, j), max(i, j)) for x, y in S._tree_box_pairs(lo, hi, eps, 2048) for i, j in zip(x, y)]
    assert (0, 1) in expected
    assert len(observed) == len(expected) and set(observed) == expected


def test_wrapped_cylinder_with_a_shared_insert():
    w = W()
    r, h = 4., 9.
    va, vb = w.vtx((r, 0, 0)), w.vtx((r, 0, h))
    a = w.edge(va, va, w.circle((0, 0, 0), (0, 0, 1), (1, 0, 0), r))
    b = w.edge(vb, vb, w.circle((0, 0, h), (0, 0, 1), (1, 0, 0), r))
    p = [(r * math.cos(t), r * math.sin(t), z) for t, z in ((.5, 2), (1.4, 2), (1.4, 5), (.5, 5))]
    v = [w.vtx(q) for q in p]
    bottom = w.edge(v[0], v[1], w.circle((0, 0, 2), (0, 0, 1), (1, 0, 0), r))
    right = w.edge(v[1], v[2], w.line(p[1], (0, 0, 1)))
    top = w.edge(v[3], v[2], w.circle((0, 0, 5), (0, 0, 1), (1, 0, 0), r))
    left = w.edge(v[0], v[3], w.line(p[0], (0, 0, 1)))
    wall = w.cyl((0, 0, 0), (0, 0, 1), (1, 0, 0), r)
    insert = w.bound(w.loop([w.oe(bottom), w.oe(right), w.oe(top, False), w.oe(left, False)]))
    hole = w.bound(w.loop([w.oe(left), w.oe(top), w.oe(right, False), w.oe(bottom, False)]), outer=False)
    low = w.face([w.bound(w.loop([w.oe(a, False)]))], w.plane((0, 0, 0), (0, 0, -1), (1, 0, 0)))
    high = w.face([w.bound(w.loop([w.oe(b)]))], w.plane((0, 0, h), (0, 0, 1), (1, 0, 0)))
    band = w.face([w.bound(w.loop([w.oe(a)])), w.bound(w.loop([w.oe(b, False)]), outer=False), hole], wall)
    w.solid([low, high, band, w.face([insert], wall)])
    mesh, info = _read(w.text())
    assert info["closed"] and info["faces_meshed"] == 4
    assert mesh_volume(mesh) == pytest.approx(math.pi * r**2 * h, rel=.01)
    _assert_wound(mesh[1])


def test_hyperbola_trim_between_vertices_and_wrong_branch():
    w = W()
    a, b, t = 2., 3., .6
    endpoints = np.array([[a * math.cosh(t), b * math.sinh(u), 0.] for u in (-t, t)])
    curve = w.add(f"HYPERBOLA('',#{w.ax((0, 0, 0))},{a},{b})")
    edge = w.edge(*(w.vtx(p) for p in endpoints), curve)
    model = S._Model(S.parse_step_text(w.text()))
    tol = .01
    trim = S._read_edge(model, edge, {}, tol, 1., 200, 0.)
    xyz = trim.points()
    np.testing.assert_array_equal(xyz[[0, -1]], endpoints)
    assert xyz[:, 0].min() == pytest.approx(a, abs=tol)
    assert np.max(S._curve_errors(S._curve_probes(trim.curve, trim.ts), xyz)) <= tol
    ref = model.ent[edge][1][1]
    point = model.ent[ref][1][1]
    model.ent[point][1][1][0] *= -1
    with _refuses("endpoints"):
        S._read_edge(model, edge, {}, tol, 1., 200, 0.)


@pytest.mark.parametrize("operator", [False, True])
def test_single_mapped_solid_is_rigidly_placed(operator):
    w = W()
    w.solid(_cube_faces(w, 2, (1, 2, 3)))
    text = w.text()
    source = w.n
    context = source - 1
    origin = w.ax((1, 0, 0))
    if operator:
        x, y = w.dir((0, 1, 0)), w.dir((-1, 0, 0))
        point = w.pt((8, -4, 7))
        target = w.add(f"CARTESIAN_TRANSFORMATION_OPERATOR_3D('',#{x},#{y},#{point},1.,$)")
    else:
        target = w.ax((8, -4, 7), x=(0, 1, 0))
    mapping = w.add(f"REPRESENTATION_MAP(#{origin},#{source})")
    use = w.add(f"MAPPED_ITEM('',#{mapping},#{target})")
    target_rep = w.add(f"SHAPE_REPRESENTATION('',(#{use}),#{context})")

    def placed():
        return text.replace("\nENDSEC;\nEND-ISO", "\n" + "\n".join(w.lines[source:]) + "\nENDSEC;\nEND-ISO")

    (vertices, faces), info = _read(placed())
    assert info["closed"] and info["solids"] == info["solids_in_file"] == 1
    _assert_wound(faces)
    np.testing.assert_allclose(vertices.min(0), [4, -4, 10])
    np.testing.assert_allclose(vertices.max(0), [6, -2, 12])
    assert info["volume_mm3"] == pytest.approx(8)
    w.lines[-1] = f"#{target_rep}=SHAPE_REPRESENTATION('',(#{use},#{use}),#{context});"
    with _refuses("multiple mapped parts") as refused:
        _read(placed())
    assert "Export STL or 3MF from the CAD program." in str(refused.value) and "#" not in str(refused.value)
    assert f"#{use}" in refused.value.detail and refused.value.reason == "assembly"
    w.lines[-1] = f"#{target_rep}=DRAUGHTING_MODEL('',(#{use}),#{context});"
    (vertices, _), _ = _read(placed())
    np.testing.assert_allclose(vertices.min(0), [1, 2, 3])


def test_nested_repeated_assembly_with_per_part_units():
    w = W("inch")
    bolt = w.solid(_cube_faces(w, .25, (0, 0, 0)))
    inch = w.context()
    w.unit = "m"
    metres = w.context()
    w.unit = "mm"
    mm = w.context()
    plate = w.solid(_cube_faces(w, 2, (0, 0, 0)))
    origin = w.ax((0, 0, 0))
    bolt_origin = w.ax((.125, 0, 0))
    middle_origin, bolt_target = w.ax((.01, 0, 0)), w.ax((.02, 0, 0))
    left = w.ax((100, 0, 0), x=(0, 1, 0))
    right, plate_target = w.ax((0, 100, 0)), w.ax((0, 0, 40))

    def product(name, context, *items):
        p = w.add(f"PRODUCT('{name}','{name}','',())")
        formation = w.add(f"PRODUCT_DEFINITION_FORMATION('','',#{p})")
        definition = w.add(f"PRODUCT_DEFINITION('','',#{formation},$)")
        shape = w.add(f"PRODUCT_DEFINITION_SHAPE('','',#{definition})")
        refs = ",".join(f"#{i}" for i in items)
        rep = w.add(f"SHAPE_REPRESENTATION('',({refs}),#{context})")
        w.add(f"SHAPE_DEFINITION_REPRESENTATION(#{shape},#{rep})")
        return definition, rep

    def occurrence(parent, child, a, b, reverse=False):
        pd, pr = parent
        cd, cr = child
        first, second, source, dest = (pr, cr, b, a) if reverse else (cr, pr, a, b)
        transform = w.add(f"ITEM_DEFINED_TRANSFORMATION('','',#{source},#{dest})")
        rel = w.add(f"(REPRESENTATION_RELATIONSHIP('','',#{first},#{second}) "
                    f"REPRESENTATION_RELATIONSHIP_WITH_TRANSFORMATION(#{transform}) SHAPE_REPRESENTATION_RELATIONSHIP())")
        use = w.add(f"NEXT_ASSEMBLY_USAGE_OCCURRENCE('','', '',#{pd},#{cd},$)")
        placement = w.add(f"PRODUCT_DEFINITION_SHAPE('','',#{use})")
        link = w.add(f"CONTEXT_DEPENDENT_SHAPE_REPRESENTATION(#{rel},#{placement})")
        return use, link

    root = product("Root", mm, left, right, plate_target)
    middle = product("Clamp", metres, middle_origin, bolt_target)
    pin = product("Pin", inch, bolt_origin, bolt)
    base = product("Plate", mm, origin, plate)
    nested, _ = occurrence(middle, pin, bolt_origin, bolt_target, reverse=True)
    first, _ = occurrence(root, middle, middle_origin, left)
    second, _ = occurrence(root, middle, middle_origin, right)
    separate, link = occurrence(root, base, origin, plate_target)

    text = w.text(represent=False)
    v_f, info = _read(text)
    vertices, faces = v_f
    assert info["closed"] and info["solids"] == 3 and info["faces_meshed"] == 18
    assert S._construction_inventory(text) == (True, [], 3)
    assert info["length_unit_mm"] is None
    assert info["volume_mm3"] == pytest.approx(2 * 6.35**3 + 8)
    assert mesh_volume(v_f) == pytest.approx(info["volume_mm3"])
    _assert_wound(faces)
    expected = [
        ("Pin", (first, nested), 25.4, (93.65, 6.825, 0), (100, 13.175, 6.35), (100, 6.825, 0)),
        ("Pin", (second, nested), 25.4, (6.825, 100, 0), (13.175, 106.35, 6.35), (6.825, 100, 0)),
        ("Plate", (separate,), 1, (0, 0, 40), (2, 2, 42), (0, 0, 40)),
    ]
    for part, (name, path, scale, lo, hi, translation) in zip(info["parts"], expected, strict=True):
        assert (part["name"], part["occurrence_path"], part["length_unit_mm"]) == (name, path, scale)
        a, b = part["vertices"]
        i, j = part["triangles"]
        np.testing.assert_allclose(vertices[a:b].min(0), lo, atol=1e-12)
        np.testing.assert_allclose(vertices[a:b].max(0), hi, atol=1e-12)
        matrix = np.array(part["transform"])
        np.testing.assert_allclose(matrix[:3, 3], translation, atol=1e-12)
        assert mesh_volume((vertices[a:b], faces[i:j] - a)) == pytest.approx(6.35**3 if name == "Pin" else 8)
    np.testing.assert_allclose(np.array(info["parts"][0]["transform"])[:3, :3], [[0, -1, 0], [1, 0, 0], [0, 0, 1]])

    w.lines[link - 1] = ""
    with _refuses("no product occurrence") as refused:
        _read(w.text(represent=False))
    assert refused.value.reason == "assembly"
    assert S._construction_inventory(w.text(represent=False)) == (True, [], None)


def test_solid_and_named_standalone_surface_have_separate_inventory():
    w = W()
    w.solid(_cube_faces(w, 2, (0, 0, 0)))
    sheet = _cube_faces(w, 2, (4, 0, 0))[0]
    shell = w.add(f"OPEN_SHELL('',(#{sheet}))")
    model = w.add(f"SHELL_BASED_SURFACE_MODEL('construction sheet',(#{shell}))")
    text = w.text()
    representation = w.add(f"MANIFOLD_SURFACE_SHAPE_REPRESENTATION('',(#{model}),#{w.n - 1})")
    w.add(f"SHAPE_REPRESENTATION_RELATIONSHIP('','',#{representation - 1},#{representation})")
    text = text.replace("\nENDSEC;\nEND-ISO", "\n" + "\n".join(w.lines[-2:]) + "\nENDSEC;\nEND-ISO")
    _, info = _read(text)
    assert info["solids"] == info["solids_in_file"] == 1 and info["closed"]
    assert info["volume_mm3"] == pytest.approx(8)
    assert info["area_mm2"] == pytest.approx(24)
    assert info["omitted_surface_models"] == [
        {"id": model, "type": "SHELL_BASED_SURFACE_MODEL", "name": "construction sheet"},
    ]
    with pytest.warns(UserWarning, match="construction sheet"):
        mesh = S.read_step_mesh(text)
    assert mesh_volume(mesh) == pytest.approx(8)


def test_touching_solids_stay_separate_in_read_mesh(tmp_path, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "cascadio", None)
    w = W()
    for lower in ((0, 0, 0), (2, 0, 0)):
        w.solid(_cube_faces(w, 2, lower))
    path = tmp_path / "touching.step"
    path.write_text(w.text(), encoding="ascii")
    (V, F), info = _read(path)
    assert info["closed"] and info["solids"] == info["solids_in_file"] == 2
    assert V.dtype == np.float64 and F.dtype == np.int64 and len(V) == 16
    assert len(np.unique(V, axis=0)) == 12
    _assert_wound(F)
    with pytest.warns(UserWarning, match="read by stepmesh"):
        from_file = read_mesh(path)
    np.testing.assert_array_equal(from_file[1], F)
    assert mesh_volume(from_file) == pytest.approx(2 * 2 ** 3)
    bad_faces = F - int(F.min()) - 1
    with pytest.raises(ValueError, match="out-of-range vertex indices"):
        S.mesh_volume_area(V, bad_faces)


def test_cavity_is_inward_and_subtracts_volume():
    w = W()
    inner = w.shell(_cube_faces(w, 2, (1, 1, 1)))
    w.solid(_cube_faces(w, 4, (0, 0, 0)), void=inner)
    (V, F), info = _read(w.text())
    _assert_wound(F)
    inner_faces = F[np.all((V[F] >= 1) & (V[F] <= 3), axis=(1, 2))]
    assert mesh_volume((V, inner_faces)) == pytest.approx(-(2 ** 3))
    assert info["volume_mm3"] == pytest.approx(4 ** 3 - 2 ** 3)
    assert info["area_mm2"] == pytest.approx(6 * (4 ** 2 + 2 ** 2))
    assert info["faces_meshed"] == info["faces_in_file"] == 12


@pytest.mark.parametrize(("x", "message"), [(3, "crossing or overlap"), (5, "outside the outer shell")])
def test_refuse_invalid_cavity_placement(x, message):
    w = W()
    inner = w.shell(_cube_faces(w, 2, (x, 1, 1)))
    w.solid(_cube_faces(w, 4, (0, 0, 0)), void=inner)
    with _refuses(message):
        S.read_step_mesh(w.text())


def test_unsupported_solid_cannot_disappear_from_a_mixed_file():
    w = W()
    w.solid(_cube_faces(w, 2, (0, 0, 0)))
    missed = w.solid(_cube_faces(w, 2, (3, 0, 0)))
    text = w.text().replace(f"#{missed}=MANIFOLD_SOLID_BREP", f"#{missed}=FACETED_BREP")
    with _refuses(rf"FACETED_BREP x 1; incomplete solids 1/2: #{missed}"):
        S.read_step_mesh(text)
    (V, F), info = _read(text, skip_unsupported=True)
    assert info["omitted_solids"] == [missed] and info["solids"] == 1 and info["solids_in_file"] == 2
    assert not info["closed"] and info["volume_mm3"] is None
    assert mesh_volume((V, F)) == pytest.approx(8)


def test_identify_missing_face_and_seam_vertex():
    text = cylinder().replace("CLOSED_SHELL('',(#", "CLOSED_SHELL('',(#999")
    with _refuses(r"solid #\d+.*reference #999\d+ points to no entity"):
        S.read_step_mesh(text)
    text = cylinder().replace("ADVANCED_BREP_SHAPE_REPRESENTATION('',(#",
                              "ADVANCED_BREP_SHAPE_REPRESENTATION('',(#99999,#")
    with _refuses(r"shape representation #\d+ has missing or invalid item #99999"):
        S.read_step_mesh(text)
    with _refuses(r"solid #\d+.*face #\d+.*edge #\d+ is missing a vertex endpoint"):
        S.read_step_mesh(FIXTURES / "topology-vertexless-seam.step")


def _distance_to_mesh(point, triangles):
    a, b, c = triangles.transpose(1, 0, 2)
    ab, ac, ap = b - a, c - a, point - a
    n = np.cross(ab, ac)
    n2 = np.einsum("ij,ij->i", n, n)
    u = np.einsum("ij,ij->i", np.cross(ap, ac), n) / n2
    v = np.einsum("ij,ij->i", np.cross(ab, ap), n) / n2
    normal_distance = np.abs(np.einsum("ij,ij->i", ap, n)) / np.sqrt(n2)
    distance = np.where((u >= 0) & (v >= 0) & (u + v <= 1), normal_distance, np.inf)
    for start, stop in ((a, b), (b, c), (c, a)):
        edge = stop - start
        t = np.einsum("ij,ij->i", point - start, edge) / np.einsum("ij,ij->i", edge, edge)
        distance = np.minimum(distance, np.linalg.norm(point - start - t.clip(0, 1)[:, None] * edge, axis=1))
    return distance.min()


def _spline_sector(r, h, rational):
    w = W()
    z = (0, 0, 1)
    x = (1, 0, 0)
    profile = [(r, 0), (r, r), (0, r)]
    weights = [1., math.sqrt(.5), 1.] if rational else None
    corners = np.array([[[0., 0., level], [r, 0., level], [0., r, level]] for level in (0, h)])
    verts = [[w.vtx(p) for p in layer] for layer in corners]
    ring_edges = []
    for level, (o, a, b), (vo, va, vb) in zip((0, h), corners, verts):
        arc = w.bspline([(i, j, level) for i, j in profile], 2, [3, 3], [0, 1], weights)
        ring_edges.append([w.edge(vo, va, w.line(o, a - o)), w.edge(va, vb, arc), w.edge(vb, vo, w.line(b, o - b))])
    vertical = [w.edge(a, b, w.line(p, z)) for a, b, p in zip(*verts, corners[0])]
    net = ",".join(f"(#{w.pt((i, j, -.7))},#{w.pt((i, j, h + .3))})" for i, j in profile)
    if rational:
        rows = ",".join(f"({q},{q})" for q in weights)
        curved = w.add(f"(BOUNDED_SURFACE() B_SPLINE_SURFACE(2,1,({net}),.UNSPECIFIED.,.F.,.F.,.F.) "
                       "B_SPLINE_SURFACE_WITH_KNOTS((3,3),(2,2),(0.,1.),(0.,1.),.UNSPECIFIED.) "
                       f"GEOMETRIC_REPRESENTATION_ITEM() RATIONAL_B_SPLINE_SURFACE(({rows})) "
                       "REPRESENTATION_ITEM('') SURFACE())")
    else:
        curved = w.add(f"B_SPLINE_SURFACE_WITH_KNOTS('',2,1,({net}),.UNSPECIFIED.,.F.,.F.,.F.,"
                       "(3,3),(2,2),(0.,1.),(0.,1.),.UNSPECIFIED.)")

    def face(uses, support):
        return w.face([w.bound(w.loop([w.oe(abs(i), i > 0) for i in uses]))], support)

    bottom, top = ring_edges
    walls = (w.plane((0, 0, 0), (0, -1, 0), x), curved, w.plane((0, 0, 0), (-1, 0, 0), z))
    sides = [face((bottom[i], vertical[(i + 1) % 3], -top[i], -vertical[i]), wall) for i, wall in enumerate(walls)]
    w.solid([face([-i for i in bottom[::-1]], w.plane((0, 0, 0), (0, 0, -1), x)),
             face(top, w.plane((0, 0, h), z, x)), *sides])
    return w.text()


def test_spline_patch_with_one_collapsed_side():
    w = W()
    p = np.array([[0., 0., 0.], [3., 0., 0.], [0., 4., 0.], [0., 0., 5.]])
    v = [w.vtx(q) for q in p]
    edges = {(i, j): w.edge(v[i], v[j], w.line(p[i], p[j] - p[i])) for i in range(4) for j in range(i + 1, 4)}
    tip, left, right = (w.pt(p[i]) for i in (0, 2, 1))
    spline = w.add(f"B_SPLINE_SURFACE_WITH_KNOTS('',1,1,((#{tip},#{tip}),(#{left},#{right})),.UNSPECIFIED.,"
                   ".F.,.F.,.F.,(2,2),(2,2),(0.,1.),(0.,1.),.UNSPECIFIED.)")
    faces = []
    for i, j, k in [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]:
        ordered = [(i, j), (j, k), (k, i)]
        loop = w.loop([w.oe(edges[min(a, b), max(a, b)], a < b) for a, b in ordered])
        x, y = p[j] - p[i], p[k] - p[i]
        surface = spline if k == 1 else w.plane(p[i], np.cross(x, y), x)
        faces.append(w.face([w.bound(loop)], surface))
    w.solid(faces)
    mesh, info = _read(w.text())
    assert info["closed"]
    assert mesh_volume(mesh) == pytest.approx(3 * 4 * 5 / 6)
    _assert_wound(mesh[1])


def _closed_spline_tube(radius, top, *, seam=False, swapped=False, pole=False, mismatch=False):
    w = W()
    rim = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1), (1, 0)]
    low_radius = 0. if pole else radius
    control = np.asarray([[(low_radius*x, low_radius*y, 0.), (radius*x, radius*y, top)] for x, y in rim])
    weights = np.tile(np.where(np.arange(9) % 2, math.sqrt(.5), 1.)[:, None], (1, 2))
    if mismatch:
        control[-1, 1, 0] += radius / 4
    knots = [("(3,2,2,2,3)", "(0.,.25,.5,.75,1.)"), ("(2,2)", "(0.,1.)")]
    degrees = (2, 1)
    if swapped:
        control, weights = control.transpose(1, 0, 2), weights.T
        knots, degrees = knots[::-1], degrees[::-1]
    grid = ",".join("(" + ",".join(f"#{w.pt(p)}" for p in row) + ")" for row in control)
    weight_rows = ",".join("(" + ",".join(str(v) for v in row) + ")" for row in weights)
    flags = ".F.,.T." if swapped else ".T.,.F."
    k0, k1 = knots
    surf = w.add(f"(BOUNDED_SURFACE() B_SPLINE_SURFACE({degrees[0]},{degrees[1]},({grid}),.UNSPECIFIED.,{flags},.F.) "
                 f"B_SPLINE_SURFACE_WITH_KNOTS({k0[0]},{k1[0]},{k0[1]},{k1[1]},.UNSPECIFIED.) "
                 f"GEOMETRIC_REPRESENTATION_ITEM() RATIONAL_B_SPLINE_SURFACE(({weight_rows})) "
                 "REPRESENTATION_ITEM('') SURFACE())")
    origin = (0, 0, 0)
    upper = (0, 0, top)
    va, vb = w.vtx((low_radius, 0, 0)), w.vtx((radius, 0, top))
    eb = w.edge(vb, vb, rational_circle(w, upper, radius))
    cap = w.face([w.bound(w.loop([w.oe(eb)]))], w.plane(upper, (0, 0, 1), (1, 0, 0)))
    upper_bound = w.bound(w.loop([w.oe(eb, False)]), outer=False)
    faces = [cap]
    if pole:
        bounds = [upper_bound, w.vloop_bound(va)]
    else:
        ea = w.edge(va, va, rational_circle(w, origin, radius))
        faces.append(w.face([w.bound(w.loop([w.oe(ea, False)]))], w.plane(origin, (0, 0, -1), (1, 0, 0))))
        if seam:
            line = w.edge(va, vb, w.line((radius, 0, 0), (0, 0, 1)))
            bounds = [w.bound(w.loop([w.oe(ea), w.oe(line), w.oe(eb, False), w.oe(line, False)]))]
        else:
            bounds = [w.bound(w.loop([w.oe(ea)])), upper_bound]
    w.solid([*faces, w.face(bounds, surf, not swapped)])
    return w.text()


@pytest.mark.parametrize("seam,swapped,pole", [(True, False, False), (False, True, False), (False, False, True)])
def test_closed_spline_seams_and_pole(seam, swapped, pole):
    r, h = 3., 4.
    mesh, info = _read(_closed_spline_tube(r, h, seam=seam, swapped=swapped, pole=pole))
    _assert_wound(mesh[1])
    assert info["closed"] and info["solids"] == 1
    assert mesh_volume(mesh) == pytest.approx(math.pi * r * r * h / (3 if pole else 1), rel=.01)
    area = math.pi * r * (r + math.hypot(r, h) if pole else 2 * (r + h))
    assert info["area_mm2"] == pytest.approx(area, rel=.01)


def test_closed_spline_requires_matching_sides():
    with _refuses("closed B-spline sides do not meet"):
        _read(_closed_spline_tube(3., 4., mismatch=True))


def test_grazing_faces_distinguish_separation_from_intersection():
    a = np.array([[-1., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
    b = np.array([[0., -.25, 1e-12], [0., .5, 1e-12], [.3, .5, 1e-12]])
    f = np.arange(6).reshape(2, 3)
    owners = np.array([5, 6])
    S._check_crossings(np.vstack((a, b)), f, owners)
    b[0, 2] = -b[0, 2]
    with _refuses("crossing or overlap between faces #5 and #6"):
        S._check_crossings(np.vstack((a, b)), f, owners)


def test_derivative_jump_bound_for_a_trim_ending_near_a_knot():
    p = np.array([[[0., 0., 0.], [0., 1., 0.]], [[.5, 0., 0.], [.5, 1., 0.]],
                  [[1., 0., 1.], [1., 1., 1.]]])
    knots = np.array([0., 0., .5, 1., 1.]), np.array([0., 0., 1., 1.])
    surface = S.SplineSurface(p, (1, 1), knots, None, S._spend)
    start, stop = np.array([.4, 0.]), np.array([.5 + 1e-10, .9])
    fraction = (.5 - start[0]) / (stop[0] - start[0])
    at_knot = start + fraction * (stop - start)
    chord = surface.eval(*start) + fraction * (surface.eval(*stop) - surface.eval(*start))
    actual = np.linalg.norm(surface.eval(*at_knot) - chord)
    assert 0 < actual <= surface.linear_error(np.array([[start, stop]]))[0] < 1e-8


def test_step_memory_budget_refuses_before_parsed_entities_grow(monkeypatch):
    text = cylinder()
    with monkeypatch.context() as m:
        m.setattr(S, "_MAX_ALLOC_BYTES", 4 * len(text))
        with _refuses("storing entit") as exc:
            _read(text)
        assert exc.value.reason == "memory_limit"
    assert _read(text)[1]["closed"]


@pytest.mark.parametrize("lang, advice", [
    ("en", "that does not mean the file is wrong. Export STL or 3MF from the CAD program."),
    ("ja", "この表示だけでファイルが間違っているとは限りません。CAD ソフトから STL または 3MF をエクスポートしてください。"),
])
def test_step_refusal_is_localized_and_keeps_technical_details(monkeypatch, lang, advice):
    monkeypatch.setattr(fsi18n, "_lang", lang)
    text = cylinder().replace("MANIFOLD_SOLID_BREP(", "TESSELLATED_SOLID(")
    with _refuses("TESSELLATED_SOLID") as exc:
        _read(text)
    assert exc.value.reason == "unsupported" and advice in str(exc.value)
    assert not any(word in str(exc.value).lower() for word in ("repair", "heal", "trim layout", "tessellate"))


@pytest.mark.parametrize("support", ["extrusion", "spline extrusion"])
def test_linear_extrusion_signed_cylinder(support):
    r, h = 4., 5.
    text = cylinder(r, h, seam=True, support=support)
    (v, f), info = _read(text)
    _assert_wound(f)
    assert info["closed"] and info["solids"] == 1
    assert mesh_volume((v, f)) == pytest.approx(math.pi * r * r * h, rel=.01)
    assert info["area_mm2"] == pytest.approx(2 * math.pi * r * (r + h), rel=.01)
    np.testing.assert_allclose(v.max(axis=0), [r, r, h], atol=.05)
    with _refuses("positive finite magnitude"):
        _read(text.replace(",3.);", ",0.);"))


@pytest.mark.parametrize("rational", [False, True])
def test_trimmed_spline_sector_has_correct_signed_properties(rational):
    r, h, tol = 3., 2., .025
    text = _spline_sector(r, h, rational)
    (vertices, faces), info = _read(text, chord_tol_mm=tol)
    assert info["closed"] and info["solids"] == 1
    _assert_wound(faces)
    base = math.pi * r ** 2 / 4 if rational else 5 * r ** 2 / 6
    arc = math.pi * r / 2 if rational else r * (1 + math.asinh(1) / math.sqrt(2))
    assert info["volume_mm3"] == pytest.approx(base * h, rel=.01)
    assert info["area_mm2"] == pytest.approx(2 * base + (2 * r + arc) * h, rel=.01)
    np.testing.assert_allclose(vertices.min(axis=0), [0, 0, 0], atol=1e-10)
    np.testing.assert_allclose(vertices.max(axis=0), [r, r, h], atol=1e-10)
    t = np.linspace(0, 1, 33)
    x, y = (r * np.cos(t * math.pi / 2), r * np.sin(t * math.pi / 2)) if rational else (
        r * (1 - t * t), r * (2 * t - t * t))
    for level in (0., h / 2, h):
        points = np.column_stack((x, y, np.full_like(t, level)))
        assert len(points) == 33
        for p in points:
            assert _distance_to_mesh(p, vertices[faces]) <= tol
    curve = np.column_stack((x, y))
    q = vertices[faces].mean(axis=1)
    # Distance to the sampled curve's line segments in the XY plane. / XY 平面の曲線標本を結ぶ線分への距離。
    start, side = curve[:-1], np.diff(curve, axis=0)
    delta = q[:, None, :2] - start
    ratio = np.clip(np.sum(delta * side, axis=2) / np.sum(side * side, axis=1), 0., 1.)
    curved_distance = np.min(np.linalg.norm(delta - ratio[..., None] * side, axis=2), axis=1)
    assert np.minimum.reduce([q[:, 0], q[:, 1], q[:, 2], h - q[:, 2], curved_distance]).max() <= tol
    with _refuses("point limit"):
        _read(text, chord_tol_mm=tol, max_points_per_face=4)


def test_rational_trim_inserts_knots_inside_two_spans():
    w = W()
    r = 3.
    c = rational_circle(w, (0, 0, 0), r)
    d = r / math.sqrt(2)
    ref = w.edge(w.vtx((d, d, 0)), w.vtx((-d, d, 0)), c)
    model = S._Model(S.parse_step_text(w.text()))
    tol = .003
    trim = S._read_edge(model, ref, {}, tol, 1., 128, 0.)
    assert trim.ts[0] == pytest.approx(.125) and trim.ts[-1] == pytest.approx(.375)
    vertices = trim.points()
    assert np.allclose(np.linalg.norm(vertices, axis=1), r)
    angle = np.arctan2(vertices[:, 1], vertices[:, 0])
    assert np.all(np.diff(angle) > 0)
    # Exact sagitta of each circular arc. / 各円弧の厳密な矢高。
    assert np.max(r * (1 - np.cos(np.diff(angle) / 2))) <= tol


@pytest.mark.parametrize("support", ["revolution", "offset"])
def test_analytic_revolution_and_signed_offset(support):
    r, h = 4., 5.
    text = cylinder(r, h, support=support)
    mesh, info = _read(text, chord_tol_mm=.025)
    assert info["closed"] and info["solids"] == 1
    assert mesh_volume(mesh) == pytest.approx(math.pi * r * r * h, rel=.01)
    assert mesh_area(mesh) == pytest.approx(2 * math.pi * r * (r + h), rel=.01)
    if support == "offset":
        with _refuses("collapses or reverses"):
            _read(text.replace(",1.,.F.);", ",-4.,.F.);"))


def test_split_torus_winding_and_two_directions():
    tol = 0.08
    (V, F), info = _read(FIXTURES / "torus_split.step", chord_tol_mm=tol)
    assert info["closed"] and info["faces_meshed"] == 2
    _assert_wound(F)
    triangles = V[F]
    x, y, z = triangles.mean(axis=1).T
    assert np.max(np.abs(np.hypot(np.hypot(x, y) - 3, z) - 1)) <= tol
    u, v = np.meshgrid(np.linspace(0, 2 * math.pi, 17), np.linspace(0, 2 * math.pi, 13))
    r = 3 + np.cos(v)
    exact = np.column_stack((r.ravel() * np.cos(u).ravel(), r.ravel() * np.sin(u).ravel(), np.sin(v).ravel()))
    assert max(_distance_to_mesh(p, triangles) for p in exact) <= tol
    assert 0 < 6 * math.pi ** 2 - mesh_volume((V, F)) <= 12 * math.pi ** 2 * tol


@pytest.mark.parametrize("shift_start", [False, True])
def test_oblique_cylinder_default_ellipse(shift_start):
    text = (FIXTURES / "repro-ellipse-omitted.step").read_text(encoding="ascii")
    if shift_start:
        text = text.replace("#18=CARTESIAN_POINT('',(2.,0.,0.))", "#18=CARTESIAN_POINT('',(1.2,1.6,0.))")
    tol = 0.04
    (V, F), info = _read(text, chord_tol_mm=tol)
    _assert_wound(F)
    assert info["closed"] and info["faces_meshed"] == 3
    theta = np.linspace(0, 2 * math.pi, 47)
    x, y = 2 * np.cos(theta), 2 * np.sin(theta)
    for fraction in (0., 0.5, 1.):
        probes = np.column_stack((x, y, fraction * (6 + 2.5 * x)))
        assert max(_distance_to_mesh(p, V[F]) for p in probes) <= tol
    x, y, z = V[F].mean(axis=1).T
    to_face = np.minimum.reduce((np.abs(np.hypot(x, y) - 2), np.abs(z),
                                 np.abs(z - 6 - 2.5 * x) / math.hypot(1, 2.5)))
    assert to_face.max() <= tol
    assert 0 < 24 * math.pi - mesh_volume((V, F)) < mesh_area((V, F)) * tol


@pytest.mark.parametrize(("filename", "volume"), [
    ("repro-cone-fold.step", 9 * math.pi),
    ("repro-sphere-poles.step", 36 * math.pi),
])
def test_singular_faces_keep_consistent_winding(filename, volume):
    (V, F), info = _read(FIXTURES / filename, chord_tol_mm=0.08)
    assert info["closed"]
    _assert_wound(F)
    assert 0 < volume - mesh_volume((V, F)) < mesh_area((V, F)) * 0.08


def test_report_sampled_deviation_when_point_budget_binds():
    with _refuses(r"cannot meet 0.01 mm .*sampled patch deviation ([0-9.e+-]+) mm") as exc:
        _read(FIXTURES / "repro-sphere-poles.step", chord_tol_mm=.01, max_points_per_face=100)
    quoted = re.search(r"sampled patch deviation ([0-9.e+-]+) mm", exc.value.detail)[1]
    assert float(quoted) > .01


@pytest.mark.parametrize("skip", [False, True])
def test_work_budget_covers_geometry_and_refuses_even_when_skipping(skip):
    text = cylinder(r=3., h=6.)
    _, initial = _read(text, skip_unsupported=skip)
    budget = initial["work_units"] // 2
    with _refuses("work limit of %d units exceeded" % budget) as refused:
        _read(text, max_work=budget, skip_unsupported=skip)
    assert refused.value.reason == "work_limit"
    assert "within its processing limit" in str(refused.value)
    mesh, info = _read(text, max_work=initial["work_units"], skip_unsupported=skip)
    assert info["closed"] and info["work_units"] == initial["work_units"]
    assert mesh_volume(mesh) == pytest.approx(math.pi * 3 ** 2 * 6, rel=.01)
