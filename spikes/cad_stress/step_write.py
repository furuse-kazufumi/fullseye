"""Write a small STEP file (AP214) of a plate with a hole in mm, inch or m, without any CAD package."""
import numpy as np

UNITS = {"mm": 1.0, "inch": 25.4, "m": 1000.0}


def plate_step(path, size=(100.0, 40.0, 4.0), radius=5.0, unit="mm", scale=None):
    """``scale``: mm per written number (default: the right one for ``unit``; another value makes a file that lies about its unit)."""
    k = 1.0 / (scale or UNITS[unit])
    lx, ly, lz = (v * k for v in size)
    r = radius * k
    out = []

    def add(t):
        out.append(t)
        return "#%d" % len(out)
    f = lambda v: "%.12g" % v + ("" if any(c in "%.12g" % v for c in ".e") else ".")      # noqa: E731
    pt = lambda p: add("CARTESIAN_POINT('',(%s))" % ",".join(map(f, p)))                   # noqa: E731
    dr = lambda d: add("DIRECTION('',(%s))" % ",".join(map(f, d)))                         # noqa: E731
    ax = lambda p, z, x: add("AXIS2_PLACEMENT_3D('',%s,%s,%s)" % (pt(p), dr(z), dr(x)))    # noqa: E731
    P = np.array([[x, y, z] for z in (0, lz) for x, y in ((-lx / 2, -ly / 2), (lx / 2, -ly / 2), (lx / 2, ly / 2), (-lx / 2, ly / 2))])
    v = [add("VERTEX_POINT('',%s)" % pt(p)) for p in P]
    edge = {}

    def line(i, j):
        if (j, i) in edge:
            return edge[j, i], ".F."
        if (i, j) not in edge:
            d = P[j] - P[i]
            n = np.linalg.norm(d)
            ln = add("LINE('',%s,%s)" % (pt(P[i]), add("VECTOR('',%s,1.)" % dr(d / n))))
            edge[i, j] = add("EDGE_CURVE('',%s,%s,%s,.T.)" % (v[i], v[j], ln))
        return edge[i, j], ".T."
    loop = lambda es: add("EDGE_LOOP('',(%s))" % ",".join(add("ORIENTED_EDGE('',*,*,%s,%s)" % e) for e in es))     # noqa: E731
    h = [add("VERTEX_POINT('',%s)" % pt((r, 0, z))) for z in (0, lz)]
    ring = [add("EDGE_CURVE('',%s,%s,%s,.T.)" % (h[i], h[i], add("CIRCLE('',%s,%s)" % (ax((0, 0, z), (0, 0, 1), (1, 0, 0)), f(r))))) for i, z in enumerate((0, lz))]
    seam = add("EDGE_CURVE('',%s,%s,%s,.T.)" % (h[0], h[1], add("LINE('',%s,%s)" % (pt((r, 0, 0)), add("VECTOR('',%s,1.)" % dr((0, 0, 1)))))))
    faces = []
    for idx, nrm, x, hole in (((0, 3, 2, 1), (0, 0, -1), (1, 0, 0), (ring[0], ".T.")), ((4, 5, 6, 7), (0, 0, 1), (1, 0, 0), (ring[1], ".F.")),
                              ((0, 1, 5, 4), (0, -1, 0), (1, 0, 0), None), ((1, 2, 6, 5), (1, 0, 0), (0, 1, 0), None),
                              ((2, 3, 7, 6), (0, 1, 0), (1, 0, 0), None), ((3, 0, 4, 7), (-1, 0, 0), (0, 1, 0), None)):
        b = [add("FACE_OUTER_BOUND('',%s,.T.)" % loop([line(idx[i], idx[(i + 1) % 4]) for i in range(4)]))]
        if hole:
            b.append(add("FACE_BOUND('',%s,.T.)" % loop([hole])))
        faces.append(add("ADVANCED_FACE('',(%s),%s,.T.)" % (",".join(b), add("PLANE('',%s)" % ax(P[idx[0]], nrm, x)))))
    lp = loop([(ring[1], ".T."), (seam, ".F."), (ring[0], ".F."), (seam, ".T.")])
    faces.append(add("ADVANCED_FACE('',(%s),%s,.F.)" % (add("FACE_OUTER_BOUND('',%s,.T.)" % lp), add("CYLINDRICAL_SURFACE('',%s,%s)" % (ax((0, 0, 0), (0, 0, 1), (1, 0, 0)), f(r))))))
    solid = add("MANIFOLD_SOLID_BREP('plate',%s)" % add("CLOSED_SHELL('',(%s))" % ",".join(faces)))
    if unit == "inch":
        mm = add("(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))")
        dim = add("DIMENSIONAL_EXPONENTS(1.,0.,0.,0.,0.,0.,0.)")
        lu = add("(CONVERSION_BASED_UNIT('INCH',%s)LENGTH_UNIT()NAMED_UNIT(%s))" % (add("LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(25.4),%s)" % mm), dim))
    else:
        lu = add("(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(%s,.METRE.))" % (".MILLI." if unit == "mm" else "$"))
    au = add("(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.))")
    su = add("(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT())")
    un = add("UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(%.3g),%s,'distance_accuracy_value','')" % (1e-5 * k, lu))
    ctx = add("(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((%s))GLOBAL_UNIT_ASSIGNED_CONTEXT((%s,%s,%s))REPRESENTATION_CONTEXT('','3D'))" % (un, lu, au, su))
    rep = add("ADVANCED_BREP_SHAPE_REPRESENTATION('',(%s,%s),%s)" % (ax((0, 0, 0), (0, 0, 1), (1, 0, 0)), solid, ctx))
    app = add("APPLICATION_CONTEXT('automotive design')")
    add("APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,%s)" % app)
    prod = add("PRODUCT('plate','plate','',(%s))" % add("PRODUCT_CONTEXT('',%s,'mechanical')" % app))
    pd = add("PRODUCT_DEFINITION('design','',%s,%s)" % (add("PRODUCT_DEFINITION_FORMATION('','',%s)" % prod), add("PRODUCT_DEFINITION_CONTEXT('part definition',%s,'design')" % app)))
    add("SHAPE_DEFINITION_REPRESENTATION(%s,%s)" % (add("PRODUCT_DEFINITION_SHAPE('','',%s)" % pd), rep))
    body = "\n".join("#%d=%s;" % (i + 1, t) for i, t in enumerate(out))
    with open(path, "w", encoding="ascii", newline="\n") as g:
        g.write("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('plate','2026-12-27T00:00:00',(''),(''),'','','');\n"
                "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n" + body + "\nENDSEC;\nEND-ISO-10303-21;\n")


def unit_in_file(path):
    """The length unit a STEP file declares (enough for simple files)."""
    t = open(path, encoding="latin1").read().upper().replace(" ", "")
    if "CONVERSION_BASED_UNIT('INCH'" in t:
        return "inch"
    return "mm" if "SI_UNIT(.MILLI.,.METRE.)" in t else "m" if "SI_UNIT($,.METRE.)" in t else "?"
