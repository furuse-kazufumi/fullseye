"""Contact between two rough surfaces: real contact area, pressure, gap, and whether a leak path runs through.

``rough_contact(height1_mm, pixel_mm, *, height2_mm=None, E1_MPa, nu1, E2_MPa=None, nu2=None, force_N=None,
approach_mm=None, periodic=False, hardness_MPa=None, leak_from="left")``: the two surfaces face each other; their
heights (each measured towards the other surface, from its own mean plane) add into one composite surface pressed
against a flat elastic half-space with the combined modulus ``1 / E* = (1 - nu1^2) / E1 + (1 - nu2^2) / E2``
(``height2_mm`` None: the second surface is a plane; ``E2_MPa`` None: it is rigid). The elastic displacement is
the convolution of the pressure with the surface response of a half-space to a uniform pressure on one pixel
(Love's formula), done with the FFT: with ``periodic=True`` the surface repeats at its edges (the response of a
periodic half-space, ``2 / (E* |q|)`` in Fourier space); otherwise the grid is padded to twice its size in each
direction so that nothing wraps (the surface ends at its edges and nothing presses outside). The pressure is found
with the conjugate gradient method of Polonsky and Keer, keeping it 0 or more and the gap 0 or more, with either the
total force fixed (``force_N``) or the approach fixed (``approach_mm``: how far the two mean planes have moved
together after first touch; only without ``periodic``, since a periodic half-space has no fixed far field).

Returns maps ``pressure_MPa``, ``gap_mm`` and ``contact`` (numpy arrays), and ``area_fraction``, ``area_mm2``,
``area_uncertainty_mm2`` (half the pixels on the contact's edge), ``force_N``, ``approach_mm``,
``mean_pressure_MPa``, ``max_pressure_MPa``, ``fixed`` (force or approach),
``edges`` (periodic or padded twice), ``leak`` (whether the open gap, 4-connected, joins the inlet edge to the
opposite edge, and the largest gap a path can keep all the way, ``throat_mm``), ``plastic`` (the share of the
contact where the pressure is above ``hardness_MPa``: marked only, the elastic answer is not corrected there) and
``notes``.
"""
from __future__ import annotations

import heapq
import math

import numpy as np


def _heights(h, op, name):
    a = np.asarray(h, dtype=np.float64)
    if a.ndim != 2 or min(a.shape) < 4:
        raise ValueError("%s: %s must be a 2-D height map of at least 4 x 4 (got shape %s)" % (op, name, a.shape))
    if not np.all(np.isfinite(a)):
        raise ValueError("%s: %s must be finite (fill missing heights first)" % (op, name))
    return a


def _pos(v, name, op):
    x = float(v)
    if not (x > 0 and math.isfinite(x)):
        raise ValueError("%s: %s must be above 0" % (op, name))
    return x


def _love(x, y):
    """The integral of 1 / r over the rectangle from (0, 0) to (x, y), odd in x and in y:
    sign(x) sign(y) (|x| asinh(|y| / |x|) + |y| asinh(|x| / |y|))."""
    ax, ay = np.abs(x), np.abs(y)
    with np.errstate(divide="ignore", invalid="ignore"):
        a = np.where(ax == 0, 0.0, ax * np.arcsinh(ay / np.where(ax == 0, 1.0, ax)))
        b = np.where(ay == 0, 0.0, ay * np.arcsinh(ax / np.where(ay == 0, 1.0, ay)))
    return np.sign(x) * np.sign(y) * (a + b)


def love_kernel(nr, nc, pixel_mm, E_star_MPa):
    """Surface displacement (mm) at pixel offsets (-nr..nr-1, -nc..nc-1), wrapped for the FFT, under 1 MPa on one
    pixel of side pixel_mm on a half-space of modulus E* (Love's formula)."""
    a = float(pixel_mm)
    i = np.fft.fftfreq(2 * nr, 1.0 / (2 * nr))
    j = np.fft.fftfreq(2 * nc, 1.0 / (2 * nc))
    Y, X = np.meshgrid(i * a, j * a, indexing="ij")
    h = a / 2
    K = (_love(X + h, Y + h) - _love(X + h, Y - h) - _love(X - h, Y + h) + _love(X - h, Y - h))   # integral of 1/r
    return K / (math.pi * E_star_MPa)


class _Response:
    def __init__(self, shape, pixel, Es, periodic):
        self.shape = shape
        self.periodic = periodic
        nr, nc = shape
        if periodic:
            qr = 2 * np.pi * np.fft.fftfreq(nr, pixel)
            qc = 2 * np.pi * np.fft.rfftfreq(nc, pixel)
            Q = np.hypot(qr[:, None], qc[None, :])
            with np.errstate(divide="ignore"):
                G = np.where(Q > 0, 2.0 / (Es * Q), 0.0)
            # the sum over pixels of p times the response: the transform of the point response, 2 / (E* q)
            self.G = G
        else:
            self.G = np.fft.rfft2(love_kernel(nr, nc, pixel, Es))

    def __call__(self, p):
        nr, nc = self.shape
        if self.periodic:
            return np.fft.irfft2(np.fft.rfft2(p) * self.G, s=(nr, nc))
        P = np.zeros((2 * nr, 2 * nc))
        P[:nr, :nc] = p
        return np.fft.irfft2(np.fft.rfft2(P) * self.G, s=(2 * nr, 2 * nc))[:nr, :nc]


def _solve(z, resp, area_px, force=None, sep=None, tol=1e-10, max_iter=2000):
    """Polonsky-Keer conjugate gradient. Gap g = sep - z + u (sep: separation of the half-space's surface from the
    composite surface's mean plane; None with force control, where it is found from the contact points)."""
    n = z.size
    if force is not None:
        p = np.full(z.shape, force / (n * area_px))
    else:
        p = np.where(z > sep, 1e-6, 0.0)
        if not np.any(p):
            return np.zeros(z.shape), sep - z, 0, True, sep
    t = np.zeros(z.shape)
    delta = 0.0
    G_old = 1.0
    it = 0
    for it in range(1, max_iter + 1):
        u = resp(p)
        g = u - z
        Ic = p > 0
        if not np.any(Ic):
            break
        if force is not None:
            g = g - np.mean(g[Ic])
        else:
            g = g + sep
        G = float(np.sum(g[Ic] ** 2))
        t = np.where(Ic, g + delta * (G / G_old) * t, 0.0)
        G_old = G
        r = resp(t)
        if force is not None:
            r = r - np.mean(r[Ic])
        den = float(np.sum(r[Ic] * t[Ic]))
        tau = float(np.sum(g[Ic] * t[Ic])) / den if den != 0 else 0.0
        p_old = p
        p = np.where(Ic, p - tau * t, 0.0)
        p = np.maximum(p, 0.0)
        Iol = (p == 0) & (g < 0)
        if np.any(Iol):
            delta = 0.0
            p = np.where(Iol, p - tau * g, p)
        else:
            delta = 1.0
        if force is not None:
            s = float(np.sum(p))
            if s <= 0:
                p = np.full(z.shape, force / (n * area_px))
            else:
                p = p * (force / (area_px * s))
            err = float(np.sum(np.abs(p - p_old))) * area_px / force
        else:
            tot = max(float(np.sum(p)), 1e-300)
            err = float(np.sum(np.abs(p - p_old))) / tot
        if err < tol:
            break
    u = resp(p)
    if force is not None:
        Ic = p > 0
        sep = float(np.mean((z - u)[Ic])) if np.any(Ic) else float(np.max(z))
    g = sep - z + u
    return p, g, it, it < max_iter, sep


def _throat(open_gap, inlet):
    """The largest gap level that an open path (4-connected) can keep from the inlet edge to the opposite edge, by
    a widest-path search; -inf when no path is open at all."""
    H, W = open_gap.shape
    best = np.full((H, W), -np.inf)
    heap = []
    if inlet in ("left", "right"):
        cols = [0] if inlet == "left" else [W - 1]
        starts = [(r, c) for r in range(H) for c in cols]
        goal = (lambda r, c: c == W - 1) if inlet == "left" else (lambda r, c: c == 0)
    else:
        rows = [0] if inlet == "top" else [H - 1]
        starts = [(r, c) for r in rows for c in range(W)]
        goal = (lambda r, c: r == H - 1) if inlet == "top" else (lambda r, c: r == 0)
    for r, c in starts:
        v = open_gap[r, c]
        best[r, c] = v
        heapq.heappush(heap, (-v, r, c))
    while heap:
        nv, r, c = heapq.heappop(heap)
        v = -nv
        if v < best[r, c]:
            continue
        if goal(r, c):
            return v
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            rr, cc = r + dr, c + dc
            if 0 <= rr < H and 0 <= cc < W:
                w = min(v, open_gap[rr, cc])
                if w > best[rr, cc]:
                    best[rr, cc] = w
                    heapq.heappush(heap, (-w, rr, cc))
    return -np.inf


def rough_contact(height1_mm, pixel_mm, *, height2_mm=None, E1_MPa, nu1, E2_MPa=None, nu2=None, force_N=None,
                  approach_mm=None, periodic=False, hardness_MPa=None, leak_from="left", tol=1e-10, max_iter=2000):
    """Elastic contact of two rough surfaces (see the module) -> dict of maps and numbers."""
    op = "rough_contact"
    h1 = _heights(height1_mm, op, "height1_mm")
    p = _pos(pixel_mm, "pixel_mm", op)
    if height2_mm is None:
        h2 = np.zeros_like(h1)
    else:
        h2 = _heights(height2_mm, op, "height2_mm")
        if h2.shape != h1.shape:
            raise ValueError("%s: the two height maps must have the same shape" % op)
    E1 = _pos(E1_MPa, "E1_MPa", op)
    n1 = float(nu1)
    if not -1 < n1 < 0.5 + 1e-12:
        raise ValueError("%s: nu1 must be between -1 and 0.5" % op)
    inv = (1 - n1 * n1) / E1
    if E2_MPa is not None:
        E2 = _pos(E2_MPa, "E2_MPa", op)
        n2 = float(nu2 if nu2 is not None else float("nan"))
        if not -1 < n2 < 0.5 + 1e-12:
            raise ValueError("%s: nu2 must be between -1 and 0.5 when E2_MPa is given" % op)
        inv += (1 - n2 * n2) / E2
    Es = 1.0 / inv
    if (force_N is None) == (approach_mm is None):
        raise ValueError("%s: give exactly one of force_N and approach_mm" % op)
    if approach_mm is not None and periodic:
        raise ValueError("%s: approach_mm needs periodic=False (a periodic half-space has no fixed far field to "
                         "move by)" % op)
    if leak_from not in ("left", "right", "top", "bottom"):
        raise ValueError("%s: leak_from must be left, right, top or bottom" % op)
    z = h1 - np.mean(h1) + h2 - np.mean(h2)          # the composite surface, from its mean plane
    resp = _Response(z.shape, p, Es, bool(periodic))
    area_px = p * p
    if force_N is not None:
        F = _pos(force_N, "force_N", op)
        pr, g, it, ok, sep = _solve(z, resp, area_px, force=F, tol=tol, max_iter=max_iter)
    else:
        d = float(approach_mm)
        if not (d >= 0 and math.isfinite(d)):
            raise ValueError("%s: approach_mm must be 0 or more" % op)
        sep = float(np.max(z)) - d
        pr, g, it, ok, sep = _solve(z, resp, area_px, sep=sep, tol=tol, max_iter=max_iter)
    g = np.maximum(g, 0.0)
    contact = pr > 0
    Ftot = float(np.sum(pr)) * area_px
    approach = float(np.max(z)) - sep
    frac = float(np.mean(contact))
    open_gap = np.where(contact, -np.inf, g)
    th = _throat(open_gap, leak_from) if np.any(~contact) else -np.inf
    notes = ["elastic half-space (small slopes, frictionless); %s" % (
        "the surface repeats at its edges (periodic)" if periodic else
        "the grid was padded to twice its size in each direction so that nothing wraps; nothing presses outside "
        "the map")]
    notes.append("%s was fixed" % ("the force" if force_N is not None else "the approach"))
    plastic = None
    if hardness_MPa is not None:
        Hd = _pos(hardness_MPa, "hardness_MPa", op)
        pl = pr > Hd
        plastic = float(pl.sum() / max(contact.sum(), 1))
        if plastic > 0:
            notes.append("the pressure is above the hardness on %.1f %% of the contact: there the material yields, "
                         "which this elastic answer does not follow (marked only)" % (100 * plastic))
    if not ok:
        notes.append("the solver stopped after %d steps without meeting its tolerance" % it)
    # pixels on the edge of the contact (a 4-neighbour out of contact) may be in or out: half of them is the area's
    # uncertainty from the grid
    pad = np.pad(contact, 1, mode="wrap" if periodic else "constant")
    inner = pad[1:-1, 1:-1] & pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:]
    edge_px = int((contact & ~inner).sum())
    area_unc = 0.5 * edge_px * area_px
    if contact.any() and area_unc > 0.05 * float(contact.sum()) * area_px:
        notes.append("the contact is resolved coarsely: %d pixels, %d of them on its edge, so its area is known to "
                     "about +-%.0f %%; use finer pixels" % (int(contact.sum()), edge_px,
                                                          100 * area_unc / (float(contact.sum()) * area_px)))
    if not periodic:
        edge = np.concatenate([contact[0], contact[-1], contact[:, 0], contact[:, -1]])
        if np.any(edge):
            notes.append("the contact reaches the map's edge: without periodic edges nothing outside the map "
                         "carries load, so pressures near the edge are too high")
    return {"pressure_MPa": pr, "gap_mm": np.where(contact, 0.0, g), "contact": contact,
            "area_fraction": frac, "area_mm2": float(contact.sum()) * area_px,
            "area_uncertainty_mm2": area_unc, "force_N": Ftot,
            "approach_mm": approach, "mean_pressure_MPa": Ftot / (z.size * area_px),
            "max_pressure_MPa": float(np.max(pr)), "E_star_MPa": Es,
            "fixed": "force" if force_N is not None else "approach",
            "edges": "periodic" if periodic else "padded twice, not periodic",
            "leak": {"from": leak_from, "connected": bool(th > 0), "throat_mm": float(max(th, 0.0))},
            "plastic_share": plastic, "iterations": it, "notes": notes}
