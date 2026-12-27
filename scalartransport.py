"""Smoke, smell or steam carried by a given flow and spread by diffusion: the advection-diffusion of a concentration
on a 2-D or 3-D grid of cells.

    dc/dt + div(u c) = div(D grad c) + s

``c`` is the concentration in each cell, ``u`` the given velocity (cell centres, any field; incompressible or not),
``D`` the diffusivity and ``s`` a source rate per cell. The grid is a finite-volume grid: what leaves one cell enters
its neighbour, so without sources and through closed walls the total amount stays the same to rounding. The flux
through a face uses the face velocity (the mean of the two cells) and the concentration reconstructed linearly on the
upwind side with the van Leer limiter (2nd order where the concentration is smooth, no new maxima or minima at
steps); diffusion uses the centred difference; time steps are Heun's (two stages, strong-stability preserving). With
the step limits below a concentration that starts at or above zero stays at or above zero.

Step limit (the time step is chosen inside it, or a given ``dt_s`` beyond it is refused with the reason): the
Courant number ``sum_i max|u_i| dt / dx`` plus the diffusion number ``ndim D dt / dx^2`` at most 0.5, where each
forward-Euler stage keeps the concentration non-negative and bounded.

Truth for the tests: a Gaussian puff of variance ``s0^2`` spreads as ``s0^2 + 2 D t`` per axis and moves with a uniform
flow by ``u t``; its peak and shape are closed forms, the grid converges to them at 2nd order, and the total stays
the same to rounding.

Coordinates (row, col) for 2-D and (plane, row, col) for 3-D; velocities are given per axis in that order, in m/s,
with a positive row velocity pointing down the image. Units are in the names. numpy only.
"""
from __future__ import annotations

import math

import numpy as np

__all__ = ["scalar_transport_2d", "scalar_transport_3d", "gaussian_puff"]

_STEP_MAX = 0.5       # Courant number + diffusion number of one step (forward Euler stays positive below it)


def _pos(v, name, op, zero_ok=False):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number (got %r)" % (op, name, v)) from None
    if not math.isfinite(x) or x < 0.0 or (x == 0.0 and not zero_ok):
        raise ValueError("%s: %s must be finite and %s 0 (got %r)" % (op, name, ">=" if zero_ok else ">", v))
    return x


def _limited_slope(c, axis):
    """van Leer limited slope of c along axis (0 at the ends)."""
    d = np.diff(c, axis=axis)
    lo = [slice(None)] * c.ndim
    hi = [slice(None)] * c.ndim
    lo[axis] = slice(0, -1)
    hi[axis] = slice(1, None)
    a, b = d[tuple(lo)], d[tuple(hi)]
    prod = a * b
    s = np.where(prod > 0.0, 2.0 * prod / np.where(prod > 0.0, a + b, 1.0), 0.0)
    pad = [(0, 0)] * c.ndim
    pad[axis] = (1, 1)
    return np.pad(s, pad)


def _sl(ndim, ax, sl):
    out = [slice(None)] * ndim
    out[ax] = sl
    return tuple(out)


def _rate(c, cell_u, face_u, D, h, src, closed):
    """dc/dt from the fluxes through every face (advection: limited upwind; diffusion: centred) and the source."""
    nd = c.ndim
    out = np.zeros_like(c) if src is None else src.copy()
    for ax in range(nd):
        n = c.shape[ax]
        shape = list(c.shape)
        shape[ax] = n + 1
        F = np.zeros(shape)
        if n >= 2:
            s = _limited_slope(c, ax)
            uf = face_u[ax]
            left = c[_sl(nd, ax, slice(0, n - 1))] + 0.5 * s[_sl(nd, ax, slice(0, n - 1))]
            right = c[_sl(nd, ax, slice(1, n))] - 0.5 * s[_sl(nd, ax, slice(1, n))]
            inner = np.where(uf > 0.0, uf * left, uf * right)
            inner -= D * (c[_sl(nd, ax, slice(1, n))] - c[_sl(nd, ax, slice(0, n - 1))]) / h
            F[_sl(nd, ax, slice(1, n))] = inner
        if not closed:                                 # open border: what flows out leaves, nothing flows in
            u0 = cell_u[ax][_sl(nd, ax, slice(0, 1))]
            u1 = cell_u[ax][_sl(nd, ax, slice(n - 1, n))]
            F[_sl(nd, ax, slice(0, 1))] = np.minimum(u0, 0.0) * c[_sl(nd, ax, slice(0, 1))]
            F[_sl(nd, ax, slice(n, n + 1))] = np.maximum(u1, 0.0) * c[_sl(nd, ax, slice(n - 1, n))]
        out -= (F[_sl(nd, ax, slice(1, n + 1))] - F[_sl(nd, ax, slice(0, n))]) / h
    return out


def _border_outflow(c, cell_u, h, closed):
    """Amount per second leaving through the open border (0 when closed)."""
    if closed:
        return 0.0
    nd = c.ndim
    tot = 0.0
    for ax in range(nd):
        n = c.shape[ax]
        u0 = cell_u[ax][_sl(nd, ax, slice(0, 1))]
        u1 = cell_u[ax][_sl(nd, ax, slice(n - 1, n))]
        tot += float(np.sum(-np.minimum(u0, 0.0) * c[_sl(nd, ax, slice(0, 1))]))
        tot += float(np.sum(np.maximum(u1, 0.0) * c[_sl(nd, ax, slice(n - 1, n))]))
    return tot * h ** (nd - 1)


def _transport(op, nd, concentration, velocity_m_s, diffusivity_m2_s, cell_size_m, duration_s, source=None,
               boundary="closed", dt_s=None, n_frames=11):
    c0 = np.asarray(concentration, dtype=np.float64)
    if c0.ndim != nd or min(c0.shape) < 1 or not np.all(np.isfinite(c0)):
        raise ValueError("%s: concentration must be a finite %d-D array" % (op, nd))
    h = _pos(cell_size_m, "cell_size_m", op)
    D = _pos(diffusivity_m2_s, "diffusivity_m2_s", op, zero_ok=True)
    T = _pos(duration_s, "duration_s", op, zero_ok=True)
    if boundary not in ("closed", "open"):
        raise ValueError("%s: boundary must be 'closed' or 'open' (got %r)" % (op, boundary))
    closed = boundary == "closed"
    V = np.asarray(velocity_m_s, dtype=np.float64)
    if V.shape == (nd,):
        V = np.broadcast_to(V.reshape((nd,) + (1,) * nd), (nd,) + c0.shape)
    if V.shape != (nd,) + c0.shape or not np.all(np.isfinite(V)):
        raise ValueError("%s: velocity_m_s must be %d numbers (a uniform flow) or a finite field of shape %s"
                         % (op, nd, (nd,) + c0.shape))
    cell_u = [np.ascontiguousarray(V[a]) for a in range(nd)]
    face_u = []
    for a in range(nd):
        n = c0.shape[a]
        face_u.append(0.5 * (cell_u[a][_sl(nd, a, slice(0, n - 1))] + cell_u[a][_sl(nd, a, slice(1, n))]))
    src = None
    if source is not None:
        src = np.asarray(source, dtype=np.float64)
        if src.shape != c0.shape or not np.all(np.isfinite(src)):
            raise ValueError("%s: source must be a finite array of the shape of concentration" % op)
    nf = int(n_frames)
    if nf < 1:
        raise ValueError("%s: n_frames must be >= 1 (got %r)" % (op, n_frames))
    umax = sum(float(np.max(np.abs(u))) for u in cell_u)
    per_s = umax / h + nd * D / (h * h)            # Courant number + diffusion number per second of step
    dt_max = _STEP_MAX / per_s if per_s > 0.0 else float("inf")
    if dt_s is None:
        dt = dt_max
    else:
        dt = _pos(dt_s, "dt_s", op)
        cour, dif = umax * dt / h, nd * D * dt / (h * h)
        if cour + dif > _STEP_MAX * (1 + 1e-12):
            raise ValueError("%s: dt_s %g is too long for this grid: the Courant number %.3g plus the diffusion number "
                             "%.3g is %.3g, at most %g keeps the concentration from going negative or growing; the "
                             "largest stable step is %.4g s" % (op, dt, cour, dif, cour + dif, _STEP_MAX, dt_max))
    times = np.linspace(0.0, T, nf) if nf > 1 else np.array([T])
    frames = np.empty((nf,) + c0.shape)
    mass = np.empty(nf)
    vol = h ** nd
    c = c0.copy()
    t = 0.0
    added = 0.0 if src is None else 0.0
    out_total = 0.0
    steps = 0
    rate_src = 0.0 if src is None else float(src.sum()) * vol
    for i, tn in enumerate(times):
        span = tn - t
        if span > 0.0:
            k = max(1, int(math.ceil(span / dt * (1 - 1e-12)))) if math.isfinite(dt) else 1
            step = span / k
            for _ in range(k):
                r1 = _rate(c, cell_u, face_u, D, h, src, closed)
                o1 = _border_outflow(c, cell_u, h, closed)
                c1 = c + step * r1
                r2 = _rate(c1, cell_u, face_u, D, h, src, closed)
                o2 = _border_outflow(c1, cell_u, h, closed)
                c = 0.5 * (c + c1 + step * r2)
                out_total += 0.5 * step * (o1 + o2)
                added += rate_src * step
                steps += 1
            t = tn
        frames[i] = c
        mass[i] = float(c.sum()) * vol
    return {"frames": frames, "times_s": times, "mass": mass, "mass_from_sources": added,
            "mass_out_through_border": out_total, "dt_s": (T / steps if steps else (dt if math.isfinite(dt) else 0.0)),
            "n_steps": steps, "courant": umax * (T / steps if steps else 0.0) / h,
            "diffusion_number": nd * D * (T / steps if steps else 0.0) / (h * h)}


_DOC = """Advect and diffuse a concentration on a {nd}-D grid for ``duration_s`` -> dict.

    ``concentration``: the start, shape {shape} (amount per cell volume, any unit). ``velocity_m_s``: {nd} numbers (a
    uniform flow) or a field of shape ({nd},) + the grid, components in the order of the axes {axes} (a positive row
    velocity points down). ``diffusivity_m2_s``: 0 for pure advection. ``cell_size_m``: the edge of a cell.
    ``source``: amount per cell volume per second, the shape of the grid (a chimney, a leak). ``boundary``:
    ``"closed"`` (walls: nothing passes, the total stays the same) or ``"open"`` (what flows out leaves, nothing flows
    in, no diffusion through the border). ``dt_s``: None picks the longest stable step; a longer one is refused with
    the reason. ``n_frames``: frames at equally spaced times from 0 to ``duration_s``.

    Returns ``frames`` (n_frames, ...), ``times_s``, ``mass`` (total amount at each frame, concentration x cell
    volume), ``mass_from_sources`` and ``mass_out_through_border`` (over the run; the total at the end equals the start
    plus the first minus the second to rounding), ``dt_s``, ``n_steps``, ``courant`` and ``diffusion_number`` (of the
    steps taken). Raises ValueError for values that are not finite, shapes that do not match, a negative
    diffusivity, a size not above 0, or a step beyond the limits.
    """


def scalar_transport_2d(concentration, velocity_m_s, diffusivity_m2_s, cell_size_m, duration_s, source=None,
                        boundary="closed", dt_s=None, n_frames=11):
    return _transport("scalar_transport_2d", 2, concentration, velocity_m_s, diffusivity_m2_s, cell_size_m,
                      duration_s, source, boundary, dt_s, n_frames)


def scalar_transport_3d(concentration, velocity_m_s, diffusivity_m2_s, cell_size_m, duration_s, source=None,
                        boundary="closed", dt_s=None, n_frames=11):
    return _transport("scalar_transport_3d", 3, concentration, velocity_m_s, diffusivity_m2_s, cell_size_m,
                      duration_s, source, boundary, dt_s, n_frames)


scalar_transport_2d.__doc__ = _DOC.format(nd=2, shape="(H, W)", axes="(row, col)")
scalar_transport_3d.__doc__ = _DOC.format(nd=3, shape="(D, H, W)", axes="(plane, row, col)")


def gaussian_puff(shape, cell_size_m, centre_m, sigma_m, total=1.0):
    """A Gaussian puff on a grid of cells (the closed form of a point release after spreading) -> array.

    ``shape``: the grid (2 or 3 axes). ``centre_m``: the centre per axis, measured from the centre of cell 0 (cell
    centres at integer multiples of ``cell_size_m``). ``sigma_m``: the standard deviation per axis (one number for
    all). ``total``: the amount, so the values are ``total`` times the normal density (per cell volume). A puff of
    ``sigma_0`` released at ``x_0`` in a uniform flow ``u`` with diffusivity ``D`` is, at time ``t``, the puff at
    ``x_0 + u t`` with ``sigma^2 = sigma_0^2 + 2 D t`` (unbounded space).
    """
    op = "gaussian_puff"
    shp = tuple(int(n) for n in shape)
    nd = len(shp)
    if nd not in (2, 3) or min(shp) < 1:
        raise ValueError("%s: shape must have 2 or 3 positive sizes (got %r)" % (op, shape))
    h = _pos(cell_size_m, "cell_size_m", op)
    ctr = np.asarray(centre_m, dtype=np.float64).reshape(-1)
    sg = np.broadcast_to(np.asarray(sigma_m, dtype=np.float64).reshape(-1), (nd,))
    if ctr.size != nd or not np.all(np.isfinite(ctr)) or not np.all(np.isfinite(sg)) or np.any(sg <= 0):
        raise ValueError("%s: centre_m needs %d finite numbers and sigma_m positive values" % (op, nd))
    out = np.ones(shp) * float(total)
    for a in range(nd):
        x = np.arange(shp[a]) * h - ctr[a]
        g = np.exp(-0.5 * (x / sg[a]) ** 2) / (math.sqrt(2.0 * math.pi) * sg[a])
        sh = [1] * nd
        sh[a] = shp[a]
        out = out * g.reshape(sh)
    return out
