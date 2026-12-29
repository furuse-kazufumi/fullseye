"""stepmesh: a small STEP reader, checked with solids written here whose volume and area have closed forms.

Gates: every solid gives a closed mesh (each edge in exactly two triangles); volume and area converge to the closed
form as the chord tolerance shrinks (error under area x tolerance); every vertex lies on its surface and triangle
centres are within the chord tolerance of it; units (mm, m, inch; radian, degree) are read; untrusted input
(missing references, cycles, deep nesting, too many entities or bytes) and unsupported faces are refused by name.
"""
import math

import numpy as np
import pytest

import stepmesh as S

class W:
    def __init__(self, unit="mm"):
        self.lines = []
        self.n = 0
        self.unit = unit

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

    def solid(self, faces):
        sh = self.add("CLOSED_SHELL('',(%s))" % ",".join("#%d" % f for f in faces))
        return self.add("MANIFOLD_SOLID_BREP('',#%d)" % sh)

    def text(self, angle="radian"):
        if self.unit == "mm":
            lu = "(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))"
            self.add(lu)
        elif self.unit == "m":
            self.add("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT($,.METRE.))")
        else:                                        # inch
            mm = self.add("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))")
            dim = self.add("DIMENSIONAL_EXPONENTS(1.,0.,0.,0.,0.,0.,0.)")
            mw = self.add("LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(25.4),#%d)" % mm)
            self.add("(CONVERSION_BASED_UNIT('INCH',#%d) LENGTH_UNIT() NAMED_UNIT(#%d))" % (mw, dim))
            # only one length unit may be "the" unit: drop the mm one by marking it a plain entity
            self.lines = [l.replace("#%d=(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.));" % mm,
                                    "#%d=(NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.));" % mm) for l in self.lines]
        if angle == "radian":
            self.add("(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))")
        else:
            rad = self.add("(NAMED_UNIT(*) SI_UNIT($,.RADIAN.))")
            dim = self.add("DIMENSIONAL_EXPONENTS(0.,0.,0.,0.,0.,0.,0.)")
            mw = self.add("PLANE_ANGLE_MEASURE_WITH_UNIT(PLANE_ANGLE_MEASURE(0.017453292519943295),#%d)" % rad)
            self.add("(CONVERSION_BASED_UNIT('DEGREE',#%d) NAMED_UNIT(#%d) PLANE_ANGLE_UNIT())" % (mw, dim))
        return ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('test solid'),'2;1');\nFILE_NAME('t.stp','2026-12-29',(''),"
                "(''),'','','');\nFILE_SCHEMA(('AUTOMOTIVE_DESIGN'));\nENDSEC;\nDATA;\n" + "\n".join(self.lines)
                + "\nENDSEC;\nEND-ISO-10303-21;\n")


# ---------------------------------------------------------------- solids
def cylinder(r=10.0, h=30.0, unit="mm", seam=False, rational=False, s=1.0):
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
    cs = w.cyl((0, 0, 0), (0, 0, 1), (1, 0, 0), r)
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


def _va(r):
    return S.mesh_volume_area(r["vertices_mm"], r["faces"])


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
        r = S.read_step_mesh(txt, chord_tol_mm=tol)
        assert r["closed"] and r["open_edges"] == 0 and r["unsupported"] == {}
        v, a = _va(r)
        assert v > 0                                        # triangles face outwards
        assert abs(v - V0) <= 1.5 * A0 * tol                # inscribed: the deficit is at most area x tolerance
        errs.append(abs(v - V0))
        assert abs(a - A0) <= max(2 * A0 * tol / rmin, 1e-9 * A0)   # chords of curvature radius rmin: O(tol / rmin)
    assert errs[1] <= errs[0] or errs[0] <= 1e-9 * V0       # a finer tolerance does not get worse


def test_points_on_surface_and_chord_error():
    tol = 0.05
    r = S.read_step_mesh(sphere(), chord_tol_mm=tol)
    V, F = r["vertices_mm"], r["faces"]
    c = np.array([1.0, 2.0, 3.0])
    assert np.abs(np.linalg.norm(V - c, axis=1) - 15).max() <= 1e-9
    cen = V[F].mean(1)
    assert (15 - np.linalg.norm(cen - c, axis=1)).max() <= tol * 1.0001
    r = S.read_step_mesh(torus(), chord_tol_mm=tol)
    V, F = r["vertices_mm"], r["faces"]
    d = np.hypot(np.hypot(V[:, 0], V[:, 1]) - 20, V[:, 2])
    assert np.abs(d - 5).max() <= 1e-9
    cen = V[F].mean(1)
    dc = np.hypot(np.hypot(cen[:, 0], cen[:, 1]) - 20, cen[:, 2])
    assert (5 - dc).max() <= tol * 1.0001


def test_units():
    mm = S.read_step_mesh(cylinder(r=1.0, h=2.0, unit="inch"), chord_tol_mm=0.05)
    assert mm["length_unit_mm"] == pytest.approx(25.4, rel=1e-12)
    v, _ = _va(mm)
    assert abs(v - math.pi * 25.4 ** 3 * 2) <= 1.5 * (2 * math.pi * 25.4 ** 2 * 3) * 0.05
    m = S.read_step_mesh(cylinder(r=0.01, h=0.03, unit="m"), chord_tol_mm=0.05)
    assert m["length_unit_mm"] == pytest.approx(1000.0)
    assert np.ptp(m["vertices_mm"][:, 2]) == pytest.approx(30.0, rel=1e-12)
    d = S.read_step_mesh(frustum(angle="degree"), chord_tol_mm=0.05)
    rr = S.read_step_mesh(frustum(angle="radian"), chord_tol_mm=0.05)
    assert d["angle_unit_rad"] == pytest.approx(math.pi / 180)
    assert _va(d)[0] == pytest.approx(_va(rr)[0], rel=1e-12)


def test_refuses_untrusted_and_unsupported():
    good = cylinder()
    with pytest.raises(S.StepError, match="points to no entity"):
        S.read_step_mesh(good.replace("MANIFOLD_SOLID_BREP('',#", "MANIFOLD_SOLID_BREP('',#9999"))
    with pytest.raises(S.StepError, match="nested deeper"):
        S.read_step_mesh(good, max_depth=1)
    with pytest.raises(S.StepError, match="more than 5 entities"):
        S.read_step_mesh(good, max_entities=5)
    with pytest.raises(S.StepError, match="max_bytes"):
        S.read_step_mesh(good, max_bytes=100)
    with pytest.raises(S.StepError, match="not an ISO-10303-21"):
        S.read_step_mesh("ISO-10303-21;\nHEADER;ENDSEC;\n")
    with pytest.raises(S.StepError, match="no length unit"):
        S.read_step_mesh(good.replace("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))",
                                      "(NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))"))
    # a reference cycle inside a unit definition
    cyc = ("ISO-10303-21;\nHEADER;ENDSEC;\nDATA;\n#1=(CONVERSION_BASED_UNIT('X',#2) LENGTH_UNIT() NAMED_UNIT(*));\n"
           "#2=LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(2.),#1);\nENDSEC;\nEND-ISO-10303-21;\n")
    with pytest.raises(S.StepError, match="cycle"):
        S.read_step_mesh(cyc)
    # two faces on a surface this reader does not take: refused by name and count
    bad = good.replace("CYLINDRICAL_SURFACE(", "SURFACE_OF_REVOLUTION(")
    bad = bad.replace("PLANE('',#", "B_SPLINE_SURFACE('',#", 1)
    with pytest.raises(S.StepError, match=r"B_SPLINE_SURFACE x 1, SURFACE_OF_REVOLUTION x 1"):
        S.read_step_mesh(bad)
    r = S.read_step_mesh(bad, skip_unsupported=True)
    assert r["unsupported"] == {"B_SPLINE_SURFACE": 1, "SURFACE_OF_REVOLUTION": 1} and not r["closed"]
    with pytest.raises(ValueError):
        S.read_step_mesh(good, chord_tol_mm=0.0)
    asm = good.replace("ENDSEC;\nEND-ISO", "#9000=ITEM_DEFINED_TRANSFORMATION('','',$,$);\nENDSEC;\nEND-ISO")
    with pytest.raises(S.StepError, match="does not apply placements"):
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
    assert _va(a)[0] == pytest.approx(_va(b)[0], rel=1e-12)
