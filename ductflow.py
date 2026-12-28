# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Slow (laminar, fully developed) flow of a liquid or a gas along a straight duct or groove of any cross-section.

``duct_flow`` solves ``mu (u_rr + u_cc) = -G`` on the cross-section with the fluid at rest on the walls: how much flows through for
a pressure drop, or which pressure drop a flow needs, and what wear, a deposit or a dent in the wall changes.

The cross-section is a picture (``section``, True = fluid) or its outline (``outline``, closed curves of (row, col) points). With a
picture the walls run along the outer edges of the pixels, a staircase, and the result says how much the flow changes when the walls
move by half a pixel. With an outline the wall lies where the curve is, between the pixel centres (Shortley and Weller 1938), and the error
falls with the pixel size squared. A grey picture gives a better answer through its outline (``threshold_sub_pix``, at the grey value half-way
between fluid and wall) than through a mask.

What is assumed: a straight duct that keeps its cross-section, a fluid whose viscosity does not depend on the flow (water, oil, air; not
paint, grease or blood in thin tubes), a flow that has settled behind the inlet, and no turbulence. The last one is checked: with
``density_kg_m3`` by the Reynolds number, without it by the density above which the flow would no longer be laminar.
"""
from __future__ import annotations

import math
import warnings

import numpy as np

from lazy_optional import lazy_attribute
from lazy_scipy import ndimage, sparse

splu = lazy_attribute("scipy.sparse.linalg", "splu")

__all__ = ["duct_flow"]

_RE_MAX = 2000.0
_MAX_FLUID = 2_000_000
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
    if isinstance(outline, dict) and "cs" in outline:                # the contours of threshold_sub_pix, edges_sub_pix, ...
        outline = outline["cs"]
    try:
        one = np.ndim(outline[0][0]) == 0
    except (TypeError, IndexError, KeyError):
        raise ValueError("duct_flow: outline must be a closed curve of (row, col) points, a list of them, or the contours of "
                         "threshold_sub_pix") from None
    loops = [outline] if one else list(outline)
    L = []
    for P in loops:
        P = np.asarray(P, dtype=np.float64)
        if P.ndim != 2 or P.shape[1] != 2 or len(P) < 3 or not np.all(np.isfinite(P)):
            raise ValueError("duct_flow: each outline must be a finite (k, 2) polygon of (row, col) points, k >= 3")
        if np.allclose(P[0], P[-1]):
            P = P[:-1]
        if len(P) < 3:
            raise ValueError("duct_flow: each outline must be a finite (k, 2) polygon of (row, col) points, k >= 3")
        step = np.linalg.norm(np.diff(P, axis=0), axis=1)
        gap = float(np.linalg.norm(P[0] - P[-1]))
        if len(P) > 20 and gap > 10 * np.median(step) and gap > 0.02 * step.sum():
            raise ValueError("duct_flow: an outline is open: its ends are %.3g pixels apart (points about %.2g apart). It may leave the picture "
                             "or have a gap; close it, or add points along the missing side" % (gap, float(np.median(step))))
        L.append(P)
    if _cross(L):
        raise ValueError("duct_flow: the outline crosses itself or another one, so inside and outside are not clear (walls that touch? keep the "
                         "outer line only)")
    if shape is None:
        hi = np.max([P.max(0) for P in L], axis=0)
        lo = np.min([P.min(0) for P in L], axis=0)
        if np.any(lo < 0):
            raise ValueError("duct_flow: outline points must have row and col of 0 or more")
        if np.max(hi) > 20000:
            raise ValueError("duct_flow: the outline reaches row, col %.0f, %.0f; its points are in pixels, pixel_size_m apart" % tuple(hi))
        shape = (int(math.floor(hi[0])) + 2, int(math.floor(hi[1])) + 2)
    else:
        lo, hi = np.min([P.min(0) for P in L], axis=0), np.max([P.max(0) for P in L], axis=0)
        if np.any(lo < -1) or hi[0] > shape[0] or hi[1] > shape[1]:
            raise ValueError("duct_flow: the outline (rows %.1f to %.1f, cols %.1f to %.1f) reaches past the %d x %d picture given as section; leave "
                             "section out or make it larger" % (lo[0], hi[0], lo[1], hi[1], shape[0], shape[1]))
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


def _cross(loops):
    """Do two sides of the outlines cross?"""
    A = np.concatenate(loops)
    B = np.concatenate([np.roll(P, -1, axis=0) for P in loops])
    lo, hi = np.minimum(A, B), np.maximum(A, B)

    def side(a, b, c):
        return (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])

    for s in range(0, len(A), 512):
        i, j = np.nonzero(np.all((lo[s:s + 512, None] < hi[None]) & (hi[s:s + 512, None] > lo[None]), axis=2))
        i = i + s
        i, j = i[i < j], j[i < j]
        if np.any((side(A[i], B[i], A[j]) * side(A[i], B[i], B[j]) < 0) & (side(A[j], B[j], A[i]) * side(A[j], B[j], B[i]) < 0)):
            return True
    return False


def _solve(fluid, th):
    """Solve -lap u = 1 on the fluid pixels (unit pixel, 0 on the wall) -> u."""
    nb = [_shift(fluid, dr, dc) for dr, dc in _DIRS]
    if th is None:                                                  # walls on the pixel edges, half a pixel away: a wall counts twice
        coef = [np.where(k, 1.0, 0.0) for k in nb]
        diag = sum(np.where(k, 1.0, 2.0) for k in nb)
    else:                                                           # Shortley-Weller: 2 / (t1 t2) in the middle, 2 / (t (t1 + t2)) beside
        tn, ts, tw, te = th
        coef = [np.where(nb[0] & (tn >= 1.0), 2.0 / (tn * (tn + ts)), 0.0), np.where(nb[1] & (ts >= 1.0), 2.0 / (ts * (tn + ts)), 0.0),
                np.where(nb[2] & (tw >= 1.0), 2.0 / (tw * (tw + te)), 0.0), np.where(nb[3] & (te >= 1.0), 2.0 / (te * (tw + te)), 0.0)]
        diag = 2.0 / (tn * ts) + 2.0 / (tw * te)
    n = int(fluid.sum())
    at = np.full(fluid.shape, -1, np.int64)
    at[fluid] = np.arange(n)
    I, J, X = [np.arange(n)], [np.arange(n)], [diag[fluid]]
    for c, (dr, dc) in zip(coef, _DIRS):
        k = fluid & (c > 0)
        I.append(at[k])
        J.append((_shift(at + 1, dr, dc) - 1)[k])
        X.append(-c[k])
    A = sparse.csc_matrix((np.concatenate(X), (np.concatenate(I), np.concatenate(J))), (n, n))
    lu = splu(A, permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options={"SymmetricMode": True})
    u = np.zeros(fluid.shape)
    u[fluid] = lu.solve(np.ones(n))
    return u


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


def _number(x, name, op, zero=False, sign=False):
    if isinstance(x, (bool, np.bool_)) or np.ndim(x) != 0:
        raise ValueError("%s: %s must be one number (got %r)" % (op, name, x))
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be one number (got %r)" % (op, name, x)) from None
    if not math.isfinite(v) or not (sign or v > 0 or zero and v == 0):
        raise ValueError("%s: %s must be %s (got %r)" % (op, name, "finite" if sign else "above 0", x))
    return v


def duct_flow(section=None, pixel_size_m=None, *, viscosity_pa_s, pressure_gradient_pa_m=None, flow_rate_m3_s=None, outline=None,
              density_kg_m3=None) -> dict:
    """断面の写真か輪郭から、管や溝をゆっくり流れる液体・気体の流量と圧力の落ちを求める(層流)。

    Slow flow along a straight duct or groove of any cross-section: the flow rate for a pressure drop, or the other way round -> dict.

    ``section`` (H, W): the cross-section as a picture, True (1, 255) = fluid. ``outline``: instead of it, or with it for the size of the
    picture, the walls as closed curves of (row, col) points in pixels, holes included, or what ``threshold_sub_pix`` returns; more exact.
    ``pixel_size_m``: the size of a pixel in metres (0.02 mm = 2e-5). ``viscosity_pa_s``: the dynamic viscosity (water 1.0e-3, air 1.8e-5,
    oil 0.01 to 1). Give either ``pressure_gradient_pa_m`` (pressure drop per metre of duct, 1 bar over 2 m = 5e4) or ``flow_rate_m3_s``
    (1 l/min = 1.667e-5); the other one comes out. ``density_kg_m3``: water 1000, air 1.2, oil 900; needed for the Reynolds number.

    Returns ``flow_rate_m3_s``, ``pressure_gradient_pa_m``, ``axial_velocity_m_s`` (H, W) (the velocity along the duct, out of the picture; NaN in the
    wall), ``mean_velocity_m_s``, ``max_velocity_m_s`` (at a pixel centre), ``area_m2``, ``wetted_perimeter_m``, ``hydraulic_diameter_m``,
    ``poiseuille_number`` (friction factor times Reynolds number, 64 for a round pipe), ``wall_shear_mean_pa``,
    ``hydraulic_resistance_pa_s_m4`` (per metre of duct: ducts in a row add), ``n_regions`` and ``region_flow_m3_s`` (separate channels under
    the same pressure drop, numbered as ``regions`` (H, W)). With an outline also ``wall_shear_max_pa`` and ``wall_shear_pa`` (H, W) at the pixels beside
    the wall; a picture's steps would put those off by half, so they are None. ``wall_half_pixel_sensitivity``: the part by which the flow
    changes when all walls move by half a pixel: about the most a picture can hide; for an outline that is right to 0.1 pixel take a fifth of it.

    ``laminar``: True, False, or None when ``density_kg_m3`` was not given; then ``density_limit_kg_m3`` is the density above which the Reynolds
    number passes 2000. With the density, ``reynolds_number`` and ``entrance_length_m`` (the first part of the duct, where the
    pressure drop is larger). A flow that would not be laminar gives a RuntimeWarning: its real pressure drop is higher. ``notes`` says what else to
    mind.

    From a picture the wetted perimeter, and what is made with it (hydraulic diameter, ``poiseuille_number``, ``wall_shear_mean_pa``), is right to
    about 3 %.
    """
    op = "duct_flow"
    if pixel_size_m is None:
        raise ValueError("%s: pixel_size_m is needed (metres per pixel)" % op)
    h = _number(pixel_size_m, "pixel_size_m", op)
    mu = _number(viscosity_pa_s, "viscosity_pa_s", op)
    if (pressure_gradient_pa_m is None) == (flow_rate_m3_s is None):
        raise ValueError("%s: give exactly one of pressure_gradient_pa_m and flow_rate_m3_s" % op)
    rho = None if density_kg_m3 is None else _number(density_kg_m3, "density_kg_m3", op)
    given = (_number(flow_rate_m3_s, "flow_rate_m3_s", op, sign=True) if pressure_gradient_pa_m is None else
             _number(pressure_gradient_pa_m, "pressure_gradient_pa_m", op, sign=True))
    notes, loops, th = [], None, None
    if section is not None:
        s = np.asarray(section)
        if s.ndim != 2 or s.size == 0:
            raise ValueError("%s: section must be a 2-D picture (got shape %s)" % (op, s.shape))
    if outline is not None:
        fluid, th, loops = _from_outline(outline, None if section is None else s.shape)
    else:
        if section is None:
            raise ValueError("%s: give section (a picture, True = fluid) or outline" % op)
        if s.dtype != bool and not (s.dtype.kind in "iuf" and (np.isin(s, (0, 1)).all() or np.isin(s, (0, 255)).all())):
            raise ValueError("%s: section must be a mask (True, 1 or 255 = fluid); for a grey picture pass outline=threshold_sub_pix(...)" % op)
        fluid = s.astype(bool)
        if fluid[0].any() or fluid[-1].any() or fluid[:, 0].any() or fluid[:, -1].any():
            notes.append("the fluid touches the edge of the picture: a wall is assumed there (cut off, or fluid and wall swapped?)")
    n = int(fluid.sum())
    if n == 0:
        raise ValueError("%s: the section has no fluid pixels" % op)
    if n > _MAX_FLUID:
        raise ValueError("%s: %d fluid pixels, more than %d; use a coarser picture" % (op, n, _MAX_FLUID))
    if loops is not None and abs(_outline_area(loops) - n) > _outline_length(loops) + 4:
        raise ValueError("%s: the outlines touch or repeat each other, so inside and outside are not clear (area %.4g by the curves, %d by the "
                         "pixels inside)" % (op, _outline_area(loops), n))
    lab, ncomp = ndimage.label(fluid)
    u1 = _solve(fluid, th)
    area = (n if loops is None else _outline_area(loops)) * h * h
    q1 = float(u1.sum()) * h ** 4 / mu                               # flow for 1 Pa/m
    G = given if flow_rate_m3_s is None else given / q1
    Q = q1 * G
    U = Q / area
    u = np.where(fluid, u1 * (G * h * h / mu), np.nan)
    P = (_perimeter_crofton(fluid) if loops is None else _outline_length(loops)) * h
    Dh = 4 * area / P
    tau = None if th is None else _wall_shear(fluid, th, u1) * (abs(G) * h)
    out = {"flow_rate_m3_s": Q, "pressure_gradient_pa_m": G, "axial_velocity_m_s": u, "mean_velocity_m_s": U,
           "max_velocity_m_s": float(np.nanmax(u) if G >= 0 else np.nanmin(u)), "area_m2": area, "wetted_perimeter_m": P,
           "hydraulic_diameter_m": Dh, "poiseuille_number": 2 * Dh * Dh * area / (mu * q1), "wall_shear_mean_pa": abs(G) * area / P,
           "wall_shear_max_pa": None if tau is None else float(np.nanmax(tau)), "wall_shear_pa": tau, "hydraulic_resistance_pa_s_m4": 1 / q1,
           "n_regions": int(ncomp), "regions": lab,
           "region_flow_m3_s": np.bincount(lab.ravel(), u1.ravel(), ncomp + 1)[1:] * (h ** 4 / mu * G)}
    deep = np.asarray(ndimage.maximum(ndimage.distance_transform_edt(np.pad(fluid, 1))[1:-1, 1:-1], lab, np.arange(1, ncomp + 1)))
    thin = int(np.count_nonzero(2 * deep - 1 < 6))
    if thin:
        notes.append("%d of %d channels are 6 or fewer pixels wide: their flow is off by %s; use a finer picture"
                     % (thin, ncomp, "tens of percent" if th is None else "several percent"))
    # the walls moved in and out by a pixel; half of the larger change
    whole = np.pad(fluid, 1)
    base = float(u1.sum()) if th is None else float(_solve(fluid, None).sum())
    less, more = ndimage.binary_erosion(whole), ndimage.binary_dilation(whole)
    sens = 0.5 * max(1 - (float(_solve(less, None).sum()) / base if less.any() else 0.0), float(_solve(np.pad(more, 1), None).sum()) / base - 1)
    if th is None and sens > 0.01:
        notes.append("where the wall lies within its pixels is not known: half a pixel changes the flow by up to %.2g %%. A finer picture, or the outline "
                     "of a grey picture, is more exact" % (100 * sens))
    out["wall_half_pixel_sensitivity"] = sens
    if Dh > 2:
        notes.append("the duct is %.3g m wide: pixel_size_m is in metres" % Dh)
    if mu < 5e-6:
        notes.append("the viscosity is below that of any gas: viscosity_pa_s is the dynamic one (Pa s; water 1e-3), not the kinematic one (m2/s)")
    per_rho = abs(U) * Dh / mu                                       # Reynolds number per density
    limit = _RE_MAX / per_rho if per_rho > 0 else math.inf
    Re = None if rho is None else rho * per_rho
    out.update(laminar=None if rho is None else bool(Re <= _RE_MAX), reynolds_number=Re, density_limit_kg_m3=limit,
               entrance_length_m=None if rho is None else 0.05 * Re * Dh)
    if rho is None:
        kind = ("even a gas" if limit < 1.2 else "a liquid" if limit < 700 else None)
        notes.append("not checked for turbulence: laminar for a density up to %.3g kg/m3%s; pass density_kg_m3" %
                     (limit, "" if kind is None else ", so with %s this result does not hold" % kind))
        if limit < 1.2:
            warnings.warn("%s: this flow is too fast to be laminar for any usual fluid; the real pressure drop is higher" % op, RuntimeWarning,
                          stacklevel=2)
    elif Re > _RE_MAX:
        text = "Reynolds number %.0f, above %.0f: the flow is not laminar and this result does not hold; the real pressure drop is higher" % (Re, _RE_MAX)
        notes.append(text)
        warnings.warn("%s: %s" % (op, text), RuntimeWarning, stacklevel=2)
    else:
        if Re > 1000:
            notes.append("Reynolds number %.0f: laminar only in a smooth duct with a quiet inflow" % Re)
        if out["entrance_length_m"] > 10 * Dh:
            notes.append("the flow settles only %.2g m behind the inlet; up to there the pressure drop is larger" % out["entrance_length_m"])
    out["notes"] = notes
    return out


def _wall_shear(fluid, th, u):
    """The slope of u at the wall beside each pixel, the largest of the four directions (NaN away from the wall)."""
    tau = np.zeros(fluid.shape)
    for d1, (dr, dc) in zip(th, _DIRS):
        behind, ub = _shift(fluid, -dr, -dc), _shift(u, -dr, -dc)
        d2 = d1 + 1.0                                                # second order through the wall, the pixel and the one behind it
        g = np.where(behind, (u * d2 * d2 - ub * d1 * d1) / (d1 * d2), u / d1)
        tau = np.where(fluid & (d1 < 1.0), np.maximum(tau, np.abs(g)), tau)
    return np.where(tau > 0, tau, np.nan)
