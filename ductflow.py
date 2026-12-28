"""Slow (laminar, fully developed) flow along a straight duct or channel of any cross-section.

``duct_flow(section, pixel_size_m, *, viscosity_pa_s, pressure_gradient_pa_m=None, flow_rate_m3_s=None,
outline=None, density_kg_m3=None)`` solves the Poisson equation ``mu (u_rr + u_cc) = -G`` on the cross-section with
the fluid at rest on the walls, and returns the velocity along the duct at each pixel, the flow rate, the mean and
largest velocity (the largest at a pixel centre), the wall shear stress (the mean; with an outline also the largest and the value at each pixel next to the
wall), the hydraulic diameter, the
Poiseuille number ``f Re`` and the hydraulic resistance per length.

The cross-section is given as a picture (``section``, True = fluid) or as its outline (``outline``: one or more
closed polygons in (row, col) pixel coordinates, holes included; the pixel centres inside are the fluid). With a
picture the walls run along the outer edges of the fluid pixels (a staircase): the flow is then that of the
staircase, which differs from the smooth duct's by an amount that shrinks only in proportion to the pixel size;
the result says how much the flow rate changes when the walls move by half a pixel. With an outline the true wall
position between the pixel centres is used (Shortley-Weller), and the error shrinks with the pixel size squared.

Give either the pressure gradient (Pa/m, the pressure drop per length; positive pushes the flow along +z) or the
flow rate; the other comes out. Without ``density_kg_m3`` the flow is assumed to be slow enough to be laminar and
the result says so; with it, the Reynolds number and the entrance length are returned and a note says when the flow
is unlikely to be laminar.

numpy only (conjugate gradients, or BiCGSTAB with an outline, on the pixel grid).
"""
from __future__ import annotations

import math

import numpy as np

_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))          # north, south, west, east as (row, col) steps


def _shift(a, dr, dc):
    """b[r, c] = a[r + dr, c + dc], 0 outside."""
    H, W = a.shape
    b = np.zeros_like(a)
    rs = slice(max(dr, 0), H + min(dr, 0))
    rd = slice(max(-dr, 0), H + min(-dr, 0))
    cs = slice(max(dc, 0), W + min(dc, 0))
    cd = slice(max(-dc, 0), W + min(-dc, 0))
    b[rd, cd] = a[rs, cs]
    return b


def _crossings(loops, coords, axis):
    """For each grid line (row r when axis=0, column c when axis=1) the sorted positions along it where the outline
    crosses it."""
    out = [[] for _ in coords]
    lines = np.asarray(coords, dtype=np.float64)
    for P in loops:
        a = P[:, axis]
        b = P[:, 1 - axis]
        a2 = np.roll(a, -1)
        b2 = np.roll(b, -1)
        for k in range(len(P)):
            lo, hi = (a[k], a2[k]) if a[k] < a2[k] else (a2[k], a[k])
            if lo == hi:
                continue
            sel = np.nonzero((lines >= lo) & (lines < hi))[0]      # half-open: a vertex on a line counts once
            if len(sel) == 0:
                continue
            t = (lines[sel] - a[k]) / (a2[k] - a[k])
            pos = b[k] + t * (b2[k] - b[k])
            for i, p in zip(sel, pos):
                out[i].append(p)
    return [np.sort(np.asarray(x)) for x in out]


def _from_outline(outline, shape):
    if isinstance(outline, np.ndarray) and outline.ndim == 2:
        loops = [outline]
    else:
        loops = list(outline)
    L = []
    for P in loops:
        P = np.asarray(P, dtype=np.float64)
        if P.ndim != 2 or P.shape[1] != 2 or len(P) < 3 or not np.all(np.isfinite(P)):
            raise ValueError("duct_flow: each outline must be a finite (k, 2) polygon of (row, col) points, k >= 3")
        if np.allclose(P[0], P[-1]):
            P = P[:-1]
        L.append(P)
    if shape is None:
        hi = np.max([P.max(0) for P in L], axis=0)
        lo = np.min([P.min(0) for P in L], axis=0)
        if np.any(lo < 0):
            raise ValueError("duct_flow: outline points must have row and col >= 0 (pass section= for the size)")
        shape = (int(math.floor(hi[0])) + 2, int(math.floor(hi[1])) + 2)
    H, W = shape
    rows = _crossings(L, np.arange(H), 0)        # crossings along each row: column positions
    cols = _crossings(L, np.arange(W), 1)        # along each column: row positions
    fluid = np.zeros((H, W), bool)
    th = np.ones((4, H, W))                      # distance to the wall in each direction, in pixels (1 = none)
    cc = np.arange(W, dtype=np.float64)
    for r in range(H):
        x = rows[r]
        if len(x) == 0:
            continue
        k = np.searchsorted(x, cc, side="right")
        inside = (k % 2) == 1
        dw = cc - np.where(k > 0, x[np.maximum(k - 1, 0)], -np.inf)
        de = np.where(k < len(x), x[np.minimum(k, len(x) - 1)], np.inf) - cc
        fluid[r] = inside & (dw > 1e-9) & (de > 1e-9)
        th[2, r] = np.minimum(dw, 1.0)
        th[3, r] = np.minimum(de, 1.0)
    rr = np.arange(H, dtype=np.float64)
    for c in range(W):
        x = cols[c]
        if len(x) == 0:
            fluid[:, c] = False
            continue
        k = np.searchsorted(x, rr, side="right")
        dn = rr - np.where(k > 0, x[np.maximum(k - 1, 0)], -np.inf)
        ds = np.where(k < len(x), x[np.minimum(k, len(x) - 1)], np.inf) - rr
        fluid[:, c] &= (dn > 1e-9) & (ds > 1e-9)
        th[0, :, c] = np.minimum(dn, 1.0)
        th[1, :, c] = np.minimum(ds, 1.0)
    return fluid, np.maximum(th, 1e-3), L


def _labels(m):
    """4-connected components of m -> labels (0 outside, 1..n)."""
    lab = np.where(m, np.arange(1, m.size + 1).reshape(m.shape), 0)
    while True:
        new = lab.copy()
        for dr, dc in _DIRS:
            nb = _shift(lab, dr, dc)
            new = np.where(m, np.maximum(new, nb * m), 0)
        if np.array_equal(new, lab):
            break
        lab = new
    u, inv = np.unique(lab, return_inverse=True)
    out = inv.reshape(m.shape)
    if u[0] != 0:
        out = out + 1
    return out, len(u) - (1 if u[0] == 0 else 0)


def _solve(fluid, th, tol=1e-11, maxit=20000):
    """Solve -lap u = 1 on the fluid pixels (unit pixel, wall value 0) -> u, the coefficients used."""
    nb = [(_shift(fluid.astype(np.int8), dr, dc) > 0) for dr, dc in _DIRS]
    if th is None:
        # walls on the pixel faces: a wall face counts twice (the wall half a pixel away)
        coef = [np.where(nb[k], 1.0, 0.0) * fluid for k in range(4)]
        diag = sum(np.where(nb[k], 1.0, 2.0) for k in range(4)) * fluid
        sym = True
    else:
        # Shortley-Weller: along each axis, 2 / (t1 t2) on the centre and 2 / (t (t1 + t2)) on each neighbour
        tn, ts, tw, te = th
        # a neighbour behind a wall crossing (t < 1) is not used; one outside the picture is a wall 1 pixel away
        use = [nb[0] & (tn >= 1.0), nb[1] & (ts >= 1.0), nb[2] & (tw >= 1.0), nb[3] & (te >= 1.0)]
        coef = [np.where(use[0], 2.0 / (tn * (tn + ts)), 0.0) * fluid,
                np.where(use[1], 2.0 / (ts * (tn + ts)), 0.0) * fluid,
                np.where(use[2], 2.0 / (tw * (tw + te)), 0.0) * fluid,
                np.where(use[3], 2.0 / (te * (tw + te)), 0.0) * fluid]
        diag = (2.0 / (tn * ts) + 2.0 / (tw * te)) * fluid
        sym = bool(np.all(th[:, fluid] >= 1.0))
    dinv = np.where(fluid, 1.0 / np.where(diag > 0, diag, 1.0), 0.0)

    def A(x):
        y = diag * x
        for k, (dr, dc) in enumerate(_DIRS):
            y -= coef[k] * _shift(x, dr, dc)
        return y

    b = fluid.astype(np.float64)
    x = np.zeros_like(b)
    r = b.copy()
    bn = float(np.linalg.norm(b))
    it = 0
    if sym:
        z = dinv * r
        p = z.copy()
        rz = float(np.sum(r * z))
        for it in range(1, maxit + 1):
            Ap = A(p)
            al = rz / float(np.sum(p * Ap))
            x += al * p
            r -= al * Ap
            if np.linalg.norm(r) < tol * bn:
                break
            z = dinv * r
            rz2 = float(np.sum(r * z))
            p = z + (rz2 / rz) * p
            rz = rz2
    else:
        r0 = r.copy()
        rho = al = om = 1.0
        v = np.zeros_like(b)
        p = np.zeros_like(b)
        for it in range(1, maxit + 1):
            rho2 = float(np.sum(r0 * r))
            if rho2 == 0:
                break
            beta = (rho2 / rho) * (al / om)
            p = r + beta * (p - om * v)
            ph = dinv * p
            v = A(ph)
            al = rho2 / float(np.sum(r0 * v))
            s = r - al * v
            if np.linalg.norm(s) < tol * bn:
                x += al * ph
                r = s
                break
            sh = dinv * s
            t = A(sh)
            om = float(np.sum(t * s)) / float(np.sum(t * t))
            x += al * ph + om * sh
            r = s - om * t
            rho = rho2
            if np.linalg.norm(r) < tol * bn:
                break
    res = float(np.linalg.norm(b - A(x)) / bn)
    return np.where(fluid, x, 0.0), it, res


_CROFTON = ((0, 1), (1, 2), (1, 1), (2, 1), (1, 0), (2, -1), (1, -1), (1, -2))


def _perimeter_crofton(m):
    """Length of the outline of a binary picture by Cauchy-Crofton with 8 directions (pixels): along each direction
    (a, b) count the neighbouring pairs p, p + (a, b) that differ; the lines are 1 / |(a, b)| apart, and each
    direction stands for the angles half-way to its neighbours."""
    m = np.pad(m.astype(np.int8), 2)
    ang = np.array([math.atan2(a, b) % math.pi for a, b in _CROFTON])
    order = np.argsort(ang)
    a_s = ang[order]
    gaps = np.diff(np.concatenate([a_s[-1:] - math.pi, a_s, a_s[:1] + math.pi]))
    w = np.empty(len(ang))
    w[order] = (gaps[:-1] + gaps[1:]) / 2
    total = 0.0
    H, W = m.shape
    for (a, b), wk in zip(_CROFTON, w):
        r0, r1 = 0, H - a
        c0, c1 = max(0, -b), W - max(0, b)
        n = np.count_nonzero(m[r0:r1, c0:c1] != m[r0 + a:r1 + a, c0 + b:c1 + b])
        total += wk * n / math.hypot(a, b)
    return 0.5 * total


def _outline_length(loops):
    return float(sum(np.sum(np.linalg.norm(np.roll(P, -1, axis=0) - P, axis=1)) for P in loops))


def _inside(pt, P):
    y, x = pt
    yy, xx = P[:, 0], P[:, 1]
    y2, x2 = np.roll(yy, -1), np.roll(xx, -1)
    cond = (yy > y) != (y2 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xc = xx + (y - yy) * (x2 - xx) / (y2 - yy)
    return bool(np.count_nonzero(cond & (x < xc)) % 2)


def _outline_area(loops):
    """Area inside the outlines, a loop inside an odd number of others counting as a hole."""
    tot = 0.0
    for i, P in enumerate(loops):
        a = 0.5 * abs(float(np.sum(P[:, 1] * np.roll(P[:, 0], -1) - np.roll(P[:, 1], -1) * P[:, 0])))
        depth = sum(_inside(P[0], Q) for j, Q in enumerate(loops) if j != i)
        tot += a if depth % 2 == 0 else -a
    return tot


def duct_flow(section=None, pixel_size_m=None, *, viscosity_pa_s, pressure_gradient_pa_m=None, flow_rate_m3_s=None,
              outline=None, density_kg_m3=None):
    """Laminar flow along a straight duct of the given cross-section -> dict (see the module)."""
    op = "duct_flow"
    h = float(pixel_size_m) if pixel_size_m is not None else float("nan")
    if not (h > 0 and math.isfinite(h)):
        raise ValueError("%s: pixel_size_m must be above 0" % op)
    mu = float(viscosity_pa_s)
    if not (mu > 0 and math.isfinite(mu)):
        raise ValueError("%s: viscosity_pa_s must be above 0" % op)
    if (pressure_gradient_pa_m is None) == (flow_rate_m3_s is None):
        raise ValueError("%s: give exactly one of pressure_gradient_pa_m and flow_rate_m3_s" % op)
    for name, v in (("pressure_gradient_pa_m", pressure_gradient_pa_m), ("flow_rate_m3_s", flow_rate_m3_s),
                    ("density_kg_m3", density_kg_m3)):
        if v is not None and not math.isfinite(float(v)):
            raise ValueError("%s: %s must be finite" % (op, name))
    if density_kg_m3 is not None and not float(density_kg_m3) > 0:
        raise ValueError("%s: density_kg_m3 must be above 0" % op)
    notes = []
    loops = None
    if outline is not None:
        shape = None
        if section is not None:
            shape = np.asarray(section).shape
            if len(shape) != 2:
                raise ValueError("%s: section must be a 2-D picture" % op)
        fluid, th, loops = _from_outline(outline, shape)
        method = "outline (walls between the pixel centres, Shortley-Weller)"
    else:
        if section is None:
            raise ValueError("%s: give section (a picture, True = fluid) or outline" % op)
        s = np.asarray(section)
        if s.ndim != 2:
            raise ValueError("%s: section must be a 2-D picture (got %d dimensions)" % (op, s.ndim))
        if s.dtype != bool:
            if not np.all(np.isin(s, (0, 1))):
                raise ValueError("%s: section must be boolean or 0/1" % op)
            s = s.astype(bool)
        fluid = s.copy()
        th = None
        method = "picture (walls on the outer edges of the fluid pixels)"
        if fluid.any() and (fluid[0].any() or fluid[-1].any() or fluid[:, 0].any() or fluid[:, -1].any()):
            notes.append("the section touches the picture's edge: a wall is assumed along it")
    if not fluid.any():
        raise ValueError("%s: the section has no fluid pixels" % op)
    lab, ncomp = _labels(fluid)
    u1, iters, res = _solve(fluid, th)                         # -lap u = 1, unit pixel
    # scale: -mu lap u = G with lap in 1/m^2 -> u = G h^2 / mu * u1
    area = float(fluid.sum()) * h * h if loops is None else _outline_area(loops) * h * h
    q1 = float(u1.sum()) * h * h * h * h / mu                  # flow per unit G
    if pressure_gradient_pa_m is not None:
        G = float(pressure_gradient_pa_m)
    else:
        G = float(flow_rate_m3_s) / q1
    u = np.where(fluid, u1 * G * h * h / mu, np.nan)
    Q = q1 * G
    U = Q / area
    # wall shear at each wall-facing side of the pixels next to the wall
    tau = np.zeros(fluid.shape)
    for k, (dr, dc) in enumerate(_DIRS):
        nbf = _shift(fluid.astype(np.int8), dr, dc) > 0
        opp = _shift(fluid.astype(np.int8), -dr, -dc) > 0
        uo = _shift(np.nan_to_num(u), -dr, -dc)
        uc = np.nan_to_num(u)
        if th is None:
            d1 = np.full(fluid.shape, 0.5)
            wall = fluid & ~nbf
        else:
            d1 = th[k]
            wall = fluid & (d1 < 1.0)
        d2 = d1 + 1.0
        # second order from the wall (u = 0), the pixel and the one behind it; first order without the one behind
        g2 = (uc * d2 * d2 - uo * d1 * d1) / (d1 * d2 * (d2 - d1)) / h
        g1 = uc / (d1 * h)
        g = np.where(opp, g2, g1)
        tau = np.where(wall, np.maximum(tau, np.abs(mu * g)), tau)
    tau = np.where(fluid & (tau > 0), tau, np.nan)
    if th is None:
        # on a staircase the steps' corners carry the shear, not the smooth wall's: the local values are off by
        # some 50 % however fine the picture, so they are not returned
        tau = None
        notes.append("from a picture only the mean wall shear is given (the steps of a pixel wall put the local "
                     "shear off by about 50 %): pass outline= for the shear along the wall")
    if loops is not None:
        P = _outline_length(loops) * h
        perim_method = "outline length"
    else:
        P = _perimeter_crofton(fluid) * h
        perim_method = "Cauchy-Crofton, 8 directions, of the fluid pixels"
    Dh = 4 * area / P
    fRe = 2 * abs(G) * Dh * Dh / (mu * abs(U)) if U != 0 else float("nan")
    out = {"velocity_m_s": u, "flow_rate_m3_s": Q, "pressure_gradient_pa_m": G, "mean_velocity_m_s": U,
           "max_velocity_m_s": float(np.nanmax(u)) if G >= 0 else float(np.nanmin(u)),
           "area_m2": area, "wetted_perimeter_m": P, "hydraulic_diameter_m": Dh, "poiseuille_number": fRe,
           "wall_shear_mean_pa": abs(G) * area / P,
           "wall_shear_max_pa": None if tau is None else float(np.nanmax(tau)),
           "wall_shear_pa": tau, "hydraulic_resistance_pa_s_m4": G / Q if Q != 0 else float("nan"),
           "n_regions": int(ncomp), "region_flow_m3_s": [float(np.nansum(np.where(lab == i, u, 0.0))) * h * h
                                                          for i in range(1, ncomp + 1)],
           "method": method, "perimeter_method": perim_method, "solver": {"iterations": int(iters),
                                                                          "residual": res}}
    # how wide is each region, in pixels: erosions until it vanishes
    depth = np.zeros(ncomp + 1, int)
    m = fluid.copy()
    k = 0
    while m.any():
        k += 1
        present = np.unique(lab[m])
        depth[present] = k
        e = m.copy()
        for dr, dc in _DIRS:
            e &= _shift(m.astype(np.int8), dr, dc) > 0
        m = e
    thin = [i for i in range(1, ncomp + 1) if depth[i] < 3]
    if thin:
        notes.append("%d of %d regions are fewer than 6 pixels across: their flow is off by tens of %% "
                     "(use a finer picture)" % (len(thin), ncomp))
    if th is None:
        # how much the answer depends on where in the edge pixels the wall lies
        inner = fluid.copy()
        for dr, dc in _DIRS:
            inner &= _shift(fluid.astype(np.int8), dr, dc) > 0
        if inner.any():
            ui, _, _ = _solve(inner, None)
            q_in = float(ui.sum())
            sens = (float(u1.sum()) - q_in) / (2 * float(u1.sum()))
        else:
            sens = 1.0
        out["wall_half_pixel_sensitivity"] = sens
        if sens > 0.01:
            notes.append("the walls lie somewhere within their edge pixels: moving them by half a pixel changes the "
                         "flow by about %.1f %%; a curved wall drawn as pixels is a staircase (pass outline= for the "
                         "true wall, or a finer picture)" % (100 * sens))
        notes.append("the wetted perimeter, and the hydraulic diameter, f Re and mean wall shear that use it, are "
                     "estimated from the pixels to within about 3 %% (straight walls along the pixel rows read 3 %% "
                     "short)" % ())
    else:
        out["wall_half_pixel_sensitivity"] = None
    if density_kg_m3 is not None:
        Re = float(density_kg_m3) * abs(U) * Dh / mu
        out["reynolds_number"] = Re
        out["entrance_length_m"] = 0.05 * Re * Dh
        if Re > 2000:
            notes.append("Reynolds number %.0f: above about 2000 the flow is likely not laminar, and this result "
                         "does not hold" % Re)
        elif Re > 1000:
            notes.append("Reynolds number %.0f: laminar only in smooth ducts with quiet inflow" % Re)
        notes.append("fully developed after about %.3g m from the inlet (0.05 Re D_h); before that the pressure "
                     "drop is larger" % out["entrance_length_m"])
    else:
        out["reynolds_number"] = None
        out["entrance_length_m"] = None
        notes.append("laminar, fully developed flow is assumed: pass density_kg_m3 to check the Reynolds number")
    if res > 1e-6:
        notes.append("the solver stopped at a residual of %.1g" % res)
    out["notes"] = notes
    return out
