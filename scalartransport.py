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
Courant number ``sum_i max|u_i| dt / dx_i`` plus the diffusion number ``sum_i D dt / dx_i^2`` at most 0.5, where each
forward-Euler stage keeps the concentration non-negative: the limited value on a face is at most twice the value of
the cell it leaves, so a cell gives away at most ``2 (Courant + diffusion number)`` of itself.

What the grid itself gets wrong is reported, not hidden. A plume only a few cells wide is smeared by the limiter; the
part ``q`` of ``sum c^2`` lost that way is followed along the run. The limiter cuts peaks more than the rest: ``q ** 0.62``
follows the missing peak of puffs 1 to 8 cells wide (2-D and 3-D, checked against closed forms) and a warning is given
when it is above 10 %. The two cells
around a source are left out: the edge of a source is sharp by itself and diffusion rounds it anyway. Warnings are also given when a flow that goes through a closed wall piles the smoke up
there, when an open border holds back smoke that would diffuse out, and when the given flow is not free of divergence.

Truth for the tests: a Gaussian puff of variance ``s0^2`` spreads as ``s0^2 + 2 D t`` per axis and moves with a uniform
flow by ``u t``; its peak and shape are closed forms, the grid converges to them at 2nd order, and the total stays
the same to rounding.

Coordinates (row, col) for 2-D and (plane, row, col) for 3-D; velocities are given per axis in that order, in m/s,
with a positive row velocity pointing down the image. Units are in the names. numpy only.
"""
from __future__ import annotations

import math
import warnings

import numpy as np

__all__ = ["scalar_transport_2d", "scalar_transport_3d", "gaussian_puff"]

_STEP_MAX = 0.5       # Courant number + diffusion number of one step (forward Euler stays positive below it)
_BYTES_MAX = 4 * 1024 ** 3       # frames kept in memory
_WORK_MAX = 2e10                 # cells x steps, about an hour
_PEAK_WARN = 0.10                # peak too low by this much: a warning


def _pos(v, name, op, zero_ok=False):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number (got %r)" % (op, name, v)) from None
    if not math.isfinite(x) or x < 0.0 or (x == 0.0 and not zero_ok):
        raise ValueError("%s: %s must be finite and %s 0 (got %r)" % (op, name, ">=" if zero_ok else ">", v))
    return x


def _array(v, name, op):
    """A plain real float64 array, or a reason."""
    if np.ma.isMaskedArray(v) and np.ma.getmaskarray(v).any():
        raise ValueError("%s: %s has masked cells; fill them first (0 for no smoke)" % (op, name))
    try:
        a = np.asarray(v)
        if a.dtype.kind == "c":
            raise ValueError("%s: %s must be real, not complex" % (op, name))
        a = a.astype(np.float64)
    except (TypeError, ValueError) as e:
        raise e if str(e).startswith(op) else ValueError("%s: %s must be an array of numbers" % (op, name)) from None
    if not np.all(np.isfinite(a)):
        raise ValueError("%s: %s must be finite (it has NaN or infinite values)" % (op, name))
    return a


def _sizes(v, nd, op):
    """Cell size per axis from one number or one per axis."""
    if np.ndim(v) == 0:
        return (_pos(v, "cell_size_m", op),) * nd
    if np.shape(v) != (nd,):
        raise ValueError("%s: cell_size_m must be one number or %d (one per axis), got %r" % (op, nd, v))
    return tuple(_pos(x, "cell_size_m", op) for x in v)


def _whole(v, name, op):
    try:
        n = int(v)
        ok = n == v and n >= 1
    except (TypeError, ValueError, OverflowError):
        ok = False
    if not ok:
        raise ValueError("%s: %s must be a whole number >= 1 (got %r)" % (op, name, v))
    return n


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


def _rate(c, cell_u, face_u, D, hs, src, closed, budget=None, count=None):
    """dc/dt from the fluxes through every face (advection: limited upwind; diffusion: centred) and the source.

    ``budget`` (a list of two numbers) gets the rate of ``sum c^2 / 2`` by the smearing of the scheme and by the physics;
    ``count`` (0 or 1 per cell) leaves cells out of the first."""
    nd = c.ndim
    out = np.zeros_like(c) if src is None else src.copy()
    for ax in range(nd):
        n, h = c.shape[ax], hs[ax]
        shape = list(c.shape)
        shape[ax] = n + 1
        F = np.zeros(shape)
        if n >= 2:
            s = _limited_slope(c, ax)
            uf = face_u[ax]
            left = c[_sl(nd, ax, slice(0, n - 1))] + 0.5 * s[_sl(nd, ax, slice(0, n - 1))]
            right = c[_sl(nd, ax, slice(1, n))] - 0.5 * s[_sl(nd, ax, slice(1, n))]
            c_lo, c_hi = c[_sl(nd, ax, slice(0, n - 1))], c[_sl(nd, ax, slice(1, n))]
            inner = np.where(uf > 0.0, uf * left, uf * right)
            dc = c_hi - c_lo
            if budget is not None:
                mid = uf * 0.5 * (c_lo + c_hi)
                smear = (inner - mid) * dc
                if count is not None:
                    smear = smear * count[_sl(nd, ax, slice(0, n - 1))] * count[_sl(nd, ax, slice(1, n))]
                budget[0] += float(np.sum(smear)) / h
                budget[1] += float(np.sum((mid - D * dc / h) * dc)) / h
            inner -= D * dc / h
            F[_sl(nd, ax, slice(1, n))] = inner
        if not closed:                                 # open border: what flows out leaves, nothing flows in
            u0 = cell_u[ax][_sl(nd, ax, slice(0, 1))]
            u1 = cell_u[ax][_sl(nd, ax, slice(n - 1, n))]
            F[_sl(nd, ax, slice(0, 1))] = np.minimum(u0, 0.0) * c[_sl(nd, ax, slice(0, 1))]
            F[_sl(nd, ax, slice(n, n + 1))] = np.maximum(u1, 0.0) * c[_sl(nd, ax, slice(n - 1, n))]
            if budget is not None:
                budget[1] += float(np.sum(F[_sl(nd, ax, slice(0, 1))] * c[_sl(nd, ax, slice(0, 1))])
                                   - np.sum(F[_sl(nd, ax, slice(n, n + 1))] * c[_sl(nd, ax, slice(n - 1, n))])) / h
        out -= (F[_sl(nd, ax, slice(1, n + 1))] - F[_sl(nd, ax, slice(0, n))]) / h
    return out


def _border(c, border_u, hs, weight):
    """Sum over the border faces of concentration x weight(outward speed) x face area: an amount per second."""
    nd, vol, tot = c.ndim, math.prod(hs), 0.0
    for ax in range(nd):
        n = c.shape[ax]
        for sl, out_u in ((slice(0, 1), -border_u[ax][0]), (slice(n - 1, n), border_u[ax][1])):
            tot += float(np.sum(weight(out_u) * c[_sl(nd, ax, sl)])) * vol / hs[ax]
    return tot


def _away_from(there, cells=2):
    """1 for the cells more than ``cells`` away from the marked ones, else 0; None when the marked ones fill much of the grid."""
    if not there.any():
        return None
    near = there.copy()
    for ax in range(there.ndim):
        for _ in range(cells):
            wide = near.copy()
            wide[_sl(there.ndim, ax, slice(1, None))] |= near[_sl(there.ndim, ax, slice(0, -1))]
            wide[_sl(there.ndim, ax, slice(0, -1))] |= near[_sl(there.ndim, ax, slice(1, None))]
            near = wide
    return None if near.mean() > 0.25 else 1.0 - near


def _divergence(c, face_u, hs):
    """Largest |div u| over the cells with smoke (above 1 % of the peak) that have a neighbour on both sides of every axis."""
    nd = c.ndim
    inside = tuple(slice(1, -1) if n > 2 else slice(None) for n in c.shape)
    div = 0.0
    for ax in range(nd):
        if c.shape[ax] > 2:
            keep = tuple(slice(None) if a == ax else inside[a] for a in range(nd))
            div = div + np.diff(face_u[ax][keep], axis=ax) / hs[ax]
    there = c[inside] > 0.01 * c.max()
    return float(np.max(np.abs(div * there))) if there.any() else 0.0


def _largest_near(a):
    """The largest value within two cells along every axis (the reach of one step of the scheme)."""
    for ax in range(a.ndim):
        for _ in range(2):
            b = a.copy()
            lo, hi = _sl(a.ndim, ax, slice(0, -1)), _sl(a.ndim, ax, slice(1, None))
            np.maximum(b[lo], a[hi], out=b[lo])
            np.maximum(b[hi], a[lo], out=b[hi])
            a = b
    return a


def _transport(op, nd, concentration, velocity_m_s, diffusivity_m2_s, cell_size_m, duration_s, source=None,
               boundary="closed", dt_s=None, n_frames=11):
    c0 = _array(concentration, "concentration", op)
    if c0.ndim != nd or min(c0.shape) < 1:
        raise ValueError("%s: concentration must be a finite %d-D array (got shape %s)" % (op, nd, c0.shape))
    if c0.min() < 0.0:
        raise ValueError("%s: concentration must be >= 0 (its smallest value is %.3g); take the background away or cut the "
                         "noise below 0 first" % (op, c0.min()))
    hs = _sizes(cell_size_m, nd, op)
    D = _pos(diffusivity_m2_s, "diffusivity_m2_s", op, zero_ok=True)
    T = _pos(duration_s, "duration_s", op, zero_ok=True)
    if not isinstance(boundary, str) or boundary not in ("closed", "open"):
        raise ValueError("%s: boundary must be 'closed' or 'open' (got %r)" % (op, boundary))
    closed = boundary == "closed"
    V = _array(velocity_m_s, "velocity_m_s", op)
    if V.shape == (nd,):
        V = np.broadcast_to(V.reshape((nd,) + (1,) * nd), (nd,) + c0.shape)
    if V.shape != (nd,) + c0.shape:
        raise ValueError("%s: velocity_m_s must be %d numbers (a uniform flow) or a finite field of shape %s, the component "
                         "first (got %s)" % (op, nd, (nd,) + c0.shape, V.shape))
    src = None
    if source is not None:
        src = _array(source, "source", op)
        if src.shape != c0.shape:
            raise ValueError("%s: source must be a finite array of the shape of concentration (got %s)" % (op, src.shape))
    nf = _whole(n_frames, "n_frames", op)
    if nf * c0.size * 8 > _BYTES_MAX:
        raise ValueError("%s: %d frames of %d cells take %.1f GB; ask for fewer frames or a smaller grid"
                         % (op, nf, c0.size, nf * c0.size * 8 / 1e9))
    # inside, the largest value is about 1: the limiter multiplies two differences
    scale = max(float(c0.max()), 0.0 if src is None else float(np.abs(src).max()) * T)
    scale = scale if scale > 0.0 else 1.0
    c = c0 / scale
    src = None if src is None else src / scale
    cell_u = [np.ascontiguousarray(V[a]) for a in range(nd)]
    face_u, border_u, wall_u = [], [], []
    for a in range(nd):
        n, u = c0.shape[a], cell_u[a]
        face_u.append(0.5 * u[_sl(nd, a, slice(0, n - 1))] + 0.5 * u[_sl(nd, a, slice(1, n))])
        ends = u[_sl(nd, a, slice(0, 1))], u[_sl(nd, a, slice(n - 1, n))]
        border_u.append(ends)                          # speed taken at the open border
        wall_u.append(ends if n < 2 else (1.5 * ends[0] - 0.5 * u[_sl(nd, a, slice(1, 2))],
                                          1.5 * ends[1] - 0.5 * u[_sl(nd, a, slice(n - 2, n - 1))]))       # carried on to the wall itself
    cour_s = sum(float(np.max(np.abs(u))) / h for u, h in zip(cell_u, hs))
    dif_s = sum(D / h / h for h in hs)
    per_s = cour_s + dif_s                             # Courant number + diffusion number per second of step
    dt_max = _STEP_MAX / per_s if per_s > 0.0 else float("inf")
    if dt_s is None:
        dt = dt_max
    else:
        dt = _pos(dt_s, "dt_s", op)
        if per_s * dt > _STEP_MAX * (1 + 1e-12):
            raise ValueError("%s: dt_s %g is too long for this grid: the Courant number %.3g plus the diffusion number "
                             "%.3g is %.3g, at most %g keeps the concentration from going negative or growing; the "
                             "largest stable step is %.4g s" % (op, dt, cour_s * dt, dif_s * dt, per_s * dt, _STEP_MAX, dt_max))
    n_steps = T / dt if dt > 0.0 else (float("inf") if T > 0.0 else 0.0)
    if n_steps * max(c0.size, 1000) > _WORK_MAX:
        raise ValueError("%s: %.3g steps of %.3g s on %d cells are too many; check the units (m/s, m, s), or use a shorter "
                         "duration_s, a coarser grid%s" % (op, n_steps, dt, c0.size, "" if dt_s is None else " or a longer dt_s"))
    times = np.linspace(0.0, T, nf) if nf > 1 else np.array([T])
    frames = np.empty((nf,) + c0.shape)
    mass = np.empty(nf)
    vol = math.prod(hs)
    t, steps = 0.0, 0
    added = out_total = piled = held = 0.0
    lost = 0.0                                         # sum c^2 the scheme has smeared away and the physics has not taken since
    start = float(c.sum()) * vol
    rate_src = 0.0 if src is None else float(src.sum()) * vol
    sink = src is not None and src.min() < 0.0
    creep = math.sqrt(D / T) if T > 0.0 else 0.0       # about how fast smoke diffuses out through a side without wall
    count = None if src is None else _away_from(src != 0.0)
    most = c.copy() if sink else None                  # the largest value each cell has held
    div = _divergence(c, face_u, hs)
    for i, tn in enumerate(times):
        span = tn - t
        if span > 0.0:
            k = max(1, int(math.ceil(span / dt * (1 - 1e-12)))) if math.isfinite(dt) else 1
            step = span / k
            for j in range(k):
                budget = [0.0, 0.0]
                power = float(np.sum(c * c))
                r1 = _rate(c, cell_u, face_u, D, hs, src, closed, budget, count)
                c1 = c + step * r1
                r2 = _rate(c1, cell_u, face_u, D, hs, src, closed)
                if closed:
                    piled += step * _border(c, wall_u, hs, lambda u: np.maximum(u, 0.0))
                else:
                    out_total += 0.5 * step * (_border(c, border_u, hs, lambda u: np.maximum(u, 0.0))
                                               + _border(c1, border_u, hs, lambda u: np.maximum(u, 0.0)))
                    if D > 0.0:
                        held += step * _border(c, border_u, hs, lambda u: np.maximum(creep - np.abs(u), 0.0))
                decay = -2.0 * budget[1] / power * step if power > 0.0 else 0.0
                gain = -2.0 * budget[0] * step
                lost = max((lost + gain) / (1.0 + max(decay, 0.0)), 0.0)
                c = 0.5 * (c + c1 + step * r2)
                added += rate_src * step
                steps += 1
                if sink:
                    np.maximum(most, c, out=most)
                    if c.min() < 0.0:
                        # a cell is judged by what it has held itself; from its neighbours it gets rounding only
                        near = _largest_near(most)
                        if np.any(c < -(1e-9 * most + 4.0 * np.finfo(float).eps * (steps + 8) * near)):
                            raise ValueError("%s: the source takes away more than there is: the concentration goes below 0 after "
                                             "about %.3g s; make the negative source weaker or shorter" % (op, t + (j + 1) * step))
            t = tn
        frames[i] = c * scale
        mass[i] = float(c.sum()) * vol * scale
        div = max(div, _divergence(c, face_u, hs))
    power = float(np.sum(c * c))
    smeared = lost / (lost + power) if lost > 0.0 else 0.0
    whole = start + max(added, 0.0)
    low = float(smeared) ** 0.62
    if low > _PEAK_WARN:
        warnings.warn("%s: the smoke is too thin for these cells: the grid itself smears it, and its peak comes out "
                      "too low (and too wide), by an estimate %.0f %%. Use smaller cells (a tenth of the width of the smoke or less)"
                      % (op, 100 * low), RuntimeWarning, stacklevel=3)
    if whole > 0.0 and piled > 0.01 * whole:
        warnings.warn("%s: the given flow goes through a closed wall and piles the smoke up there (%.0f %% of it). Use "
                      "boundary='open', or a flow that turns along the wall" % (op, min(100 * piled / whole, 100)), RuntimeWarning, stacklevel=3)
    if whole > 0.0 and held > 0.02 * whole:
        warnings.warn("%s: smoke has reached the open border, where only the flow takes it out: about %.0f %% would also have left "
                      "by diffusion and is kept inside. Use a grid that reaches further"
                      % (op, min(100 * held / whole, 100)), RuntimeWarning, stacklevel=3)
    if div * T > 0.1:
        warnings.warn("%s: the given flow is not free of divergence where the smoke is (up to %.3g per s): it squeezes or thins the "
                      "smoke by itself. Right for a gas that is compressed or a flow that leaves the plane, wrong for a measured "
                      "flow of air or water: smooth it or make it divergence-free first" % (op, div), RuntimeWarning, stacklevel=3)
    used = T / steps if steps else (dt if math.isfinite(dt) else 0.0)
    return {"frames": frames, "times_s": times, "mass": mass, "mass_from_sources": added * scale,
            "mass_out_through_border": out_total * scale, "dt_s": used, "n_steps": steps,
            "courant": cour_s * T / steps if steps else 0.0, "diffusion_number": dif_s * T / steps if steps else 0.0,
            "peak_loss_estimate": low, "divergence_per_s": div}


_DOC = """Advect and diffuse a concentration on a {nd}-D grid for ``duration_s`` -> dict.

    ``concentration``: the start, shape {shape}, 0 or more, in any amount per {volume} (g/{volume}, particles/{volume}). ``velocity_m_s``: {nd} numbers (a
    uniform flow) or a field of shape ({nd},) + the grid, components in the order of the axes {axes} (a positive row
    velocity points down), steady over the run. ``diffusivity_m2_s``: 0 for pure advection. ``cell_size_m``: the edge of a cell, one number or one per axis.
    ``source``: amount per {volume} per second, the shape of the grid (a chimney, a leak: rate / {cell}). ``boundary``:
    ``"closed"`` (walls: nothing passes, the total stays the same) or ``"open"`` (what flows out leaves, nothing flows
    in, no diffusion through the border). ``dt_s``: None picks the longest stable step; a longer one is refused with
    the reason. ``n_frames``: frames at equally spaced times from 0 to ``duration_s``.

    Returns ``frames`` (n_frames, ...), ``times_s``, ``mass`` (total amount at each frame, concentration x cell
    volume), ``mass_from_sources`` and ``mass_out_through_border`` (over the run; the total at the end equals the start
    plus the first minus the second to rounding), ``dt_s``, ``n_steps``, ``courant`` and ``diffusion_number`` (of the
    steps taken), ``peak_loss_estimate`` (about how much too low the peak is because the cells are coarse, 0 to 1) and
    ``divergence_per_s`` (the largest where the smoke is). Warns (RuntimeWarning) when the smoke is too thin for the
    cells, when the flow drives it into a closed wall, when an open border holds back what would diffuse out, and when
    the flow is not free of divergence. Raises ValueError for values that are not finite, shapes that do not match, a negative
    concentration or diffusivity, a sink that takes more than there is, a run too large, a size not above 0, or a step beyond the limits.
    """


def scalar_transport_2d(concentration, velocity_m_s, diffusivity_m2_s, cell_size_m, duration_s, source=None,
                        boundary="closed", dt_s=None, n_frames=11):
    return _transport("scalar_transport_2d", 2, concentration, velocity_m_s, diffusivity_m2_s, cell_size_m,
                      duration_s, source, boundary, dt_s, n_frames)


def scalar_transport_3d(concentration, velocity_m_s, diffusivity_m2_s, cell_size_m, duration_s, source=None,
                        boundary="closed", dt_s=None, n_frames=11):
    return _transport("scalar_transport_3d", 3, concentration, velocity_m_s, diffusivity_m2_s, cell_size_m,
                      duration_s, source, boundary, dt_s, n_frames)


scalar_transport_2d.__doc__ = _DOC.format(nd=2, shape="(H, W)", axes="(row, col)", volume="m^2", cell="cell area")
scalar_transport_3d.__doc__ = _DOC.format(nd=3, shape="(D, H, W)", axes="(plane, row, col)", volume="m^3", cell="cell volume")


def gaussian_puff(shape, cell_size_m, centre_m, sigma_m, total=1.0):
    """A Gaussian puff on a grid of cells (the closed form of a point release after spreading) -> array.

    ``shape``: the grid (2 or 3 axes). ``centre_m``: the centre per axis, measured from the centre of cell 0 (cell
    centres at integer multiples of ``cell_size_m``). ``sigma_m``: the standard deviation per axis (one number for
    all). ``total``: the amount. Each value is the mean over its cell (amount per m^2 or m^3), so ``values.sum() * cell
    volume`` is the part of ``total`` that lies on the grid, also for a puff thinner than a cell. ``cell_size_m``: one
    number or one per axis. A puff of
    ``sigma_0`` released at ``x_0`` in a uniform flow ``u`` with diffusivity ``D`` is, at time ``t``, the puff at
    ``x_0 + u t`` with ``sigma^2 = sigma_0^2 + 2 D t`` (unbounded space).
    """
    op = "gaussian_puff"
    if np.ndim(shape) != 1 or len(shape) not in (2, 3):
        raise ValueError("%s: shape must have 2 or 3 positive sizes (got %r)" % (op, shape))
    shp = tuple(_whole(n, "shape", op) for n in shape)
    nd = len(shp)
    if math.prod(shp) * 8 > _BYTES_MAX:
        raise ValueError("%s: a grid of %s cells is too large" % (op, shp))
    hs = _sizes(cell_size_m, nd, op)
    total = _pos(total, "total", op, zero_ok=True)
    ctr = _array(centre_m, "centre_m", op).reshape(-1)
    sg = _array(sigma_m, "sigma_m", op).reshape(-1)
    if ctr.size != nd or sg.size not in (1, nd) or np.any(sg <= 0):
        raise ValueError("%s: centre_m needs %d finite numbers and sigma_m one positive value or %d" % (op, nd, nd))
    sg = np.broadcast_to(sg, (nd,))
    out = np.full(shp, total)
    for a in range(nd):
        edge = ((np.arange(shp[a] + 1) - 0.5) * hs[a] - ctr[a]) / (math.sqrt(2.0) * sg[a])
        lo, hi = edge[:-1], edge[1:]
        # erfc on the far side keeps the tails exact
        near, wide = np.where(lo > 0.0, lo, -hi), np.where(lo > 0.0, hi, -lo)
        g = np.array([0.5 * (math.erfc(p) - math.erfc(q)) for p, q in zip(near, wide)]) / hs[a]
        sh = [1] * nd
        sh[a] = shp[a]
        out = out * g.reshape(sh)
    return out
