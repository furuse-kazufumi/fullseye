"""Shallow water over a bed: spills, spreading, dam breaks, sloshing in a bowl, on a 2-D grid of cells.

    dh/dt + div(h u) = 0
    d(h u)/dt + div(h u u) + grad(g h^2 / 2) = -g h grad(b)

``h`` is the depth of the water, ``u`` its velocity (the same over the depth), ``b`` the height of the bed and ``g``
the gravity. The water surface is ``b + h``. Finite volumes: what leaves one cell enters its neighbour, so through
closed walls the water volume stays the same to rounding.

The flux through a face is the HLL flux between the two states reconstructed on its sides with the hydrostatic
reconstruction (the bed on both sides lifted to the higher one and the depths cut to match, with the correction of
the pressure): water at rest over any bed stays at rest to rounding, depths never go negative under the step limit,
and dry cells (``h = 0``) take part without special cases. Order 1 uses the cell values; order 2 reconstructs the
depth, the surface and the velocities linearly with the minmod limiter and adds the centred bed term of the
reconstruction. Time steps are Heun's (two stages, strong-stability preserving).

Step limit: ``dt (max(|u_row| + c) + max(|u_col| + c)) / dx`` at most 0.5, ``c = sqrt(g h)``. Without ``dt_s`` each
step is chosen inside it; a given ``dt_s`` that goes beyond it at any step stops the run with the time, the value
and the largest step that would have been allowed (no pretty picture from an unstable run). A depth that rounding
takes below zero is set to zero and the amount is returned.

Where the equations stop being true (each is measured on the run and warned about):

- Waves short against the depth. Real waves of wave number ``k`` run at ``sqrt(g tanh(k h) / k)``, here all run at
  ``sqrt(g h)``: 5 % too fast at a wavelength of 11 depths, 20 % at 5 depths. ``short_wave_error`` is that part for the
  wave number below which half of the surface's variance lies.
- Steep beds. The pressure is taken as that of water at rest under a level surface; on a slope ``s`` the push along the
  bed is ``1 + s^2`` times too large (10 % at 1 : 3). ``steep_share`` is the part of the moving water on such a slope.
- An open border sends back a part of a wave that meets it at an angle ``a`` from square, for small waves up to
  ``(1 - cos a) / (1 + cos a)`` of the height. Measured with a wave 0.5 m wide (5 depths) against a grid that goes on past the
  border: 6 % at 0 degrees (only while it passes), 7 % at 15, 9 % at 30, 16 % at 45, 19 % at 60, 12 % at 75.
  ``open_border_echo`` is that formula, at most 1/3, on the waves that reached the border.

Not in the equations, and not warned about: friction on the bed, viscosity and surface tension. Thin films and long
runs over rough ground come out too fast and too far.

Truth for the tests: water at rest over a bumpy, partly dry bed stays at rest; Ritter's dam break on a dry bed (along
rows or along columns); Thacker's planar surface swinging in a paraboloid bowl (a closed form with a moving
shoreline, ``thacker_bowl``); the volume through closed walls.
"""
from __future__ import annotations

import math
import warnings

import numpy as np

from scalartransport import _BYTES_MAX, _WORK_MAX, _array as _numbers, _pos, _whole

__all__ = ["shallow_water_2d", "thacker_bowl"]

_STEP_MAX = 0.5
_STEP_PICK = 0.45          # the step chosen when dt_s is not given
_SLOW_WARN = 0.05          # real waves slower than the equations say by this part: a warning
_SLOPE_WARN = 1.0 / 3.0    # bed slope at which the push along it is 10 % too large
_ECHO_WARN = 0.10          # part of a wave that an open border sends back


def _array(v, name, op):
    if np.ma.isMaskedArray(v) and np.ma.getmaskarray(v).any():
        raise ValueError("%s: %s has masked cells; fill them first" % (op, name))
    return _numbers(v, name, op)


def _minmod(a, b):
    return np.where(a * b > 0, np.sign(a) * np.minimum(np.abs(a), np.abs(b)), 0.0)


def _ghost(h, qn, qt, b, closed, ng):
    """Pad along axis 1 with *ng* ghost cells: walls mirror the cells and flip the normal momentum."""
    mode = "symmetric" if closed else "edge"
    pad = ((0, 0), (ng, ng))
    hp, qnp, qtp, bp = (np.pad(x, pad, mode=mode) for x in (h, qn, qt, b))
    if closed:
        qnp[:, :ng] *= -1.0
        qnp[:, -ng:] *= -1.0
    return hp, qnp, qtp, bp


def _velocity(h, q, dry):
    return np.where(h > dry, q / np.where(h > dry, h, 1.0), 0.0)


def _axis_rate(h, qn, qt, b, g, dx, order, closed, dry):
    """Rates of (h, qn, qt) from the fluxes along axis 1 (normal momentum qn) and (net outflow, inflow) through the border."""
    ng = 2 if order == 2 else 1
    H, Wd = h.shape
    hp, qnp, qtp, bp = _ghost(h, qn, qt, b, closed, ng)
    un = _velocity(hp, qnp, dry)
    ut = _velocity(hp, qtp, dry)
    eta = hp + bp
    if order == 2:
        def sl(x):
            d = np.diff(x, axis=1)
            s = np.zeros_like(x)
            s[:, 1:-1] = _minmod(d[:, :-1], d[:, 1:])
            return s
        sh, se, su, sv = sl(hp), sl(eta), sl(un), sl(ut)
    else:
        sh = se = su = sv = 0.0
    # right edge (+) and left edge (-) of each padded cell
    h_p, h_m = hp + 0.5 * sh, hp - 0.5 * sh
    e_p, e_m = eta + 0.5 * se, eta - 0.5 * se
    u_p, u_m = un + 0.5 * su, un - 0.5 * su
    v_p, v_m = ut + 0.5 * sv, ut - 0.5 * sv
    z_p, z_m = e_p - h_p, e_m - h_m
    # faces between padded cells j and j+1 that bound the real cells: j = ng-1 .. ng+W-1
    j = slice(ng - 1, ng + Wd)
    k = slice(ng, ng + Wd + 1)
    hL, zL, uL, vL = h_p[:, j], z_p[:, j], u_p[:, j], v_p[:, j]
    hR, zR, uR, vR = h_m[:, k], z_m[:, k], u_m[:, k], v_m[:, k]
    zs = np.maximum(zL, zR)
    hLs = np.maximum(0.0, hL + zL - zs)
    hRs = np.maximum(0.0, hR + zR - zs)
    cL, cR = np.sqrt(g * hLs), np.sqrt(g * hRs)
    sLw = np.minimum(uL - cL, uR - cR)
    sRw = np.maximum(uL + cL, uR + cR)
    UL = (hLs, hLs * uL, hLs * vL)
    UR = (hRs, hRs * uR, hRs * vR)
    FL = (hLs * uL, hLs * uL * uL + 0.5 * g * hLs * hLs, hLs * uL * vL)
    FR = (hRs * uR, hRs * uR * uR + 0.5 * g * hRs * hRs, hRs * uR * vR)
    den = sRw - sLw
    safe = np.where(den > 0, den, 1.0)
    F = []
    for a in range(3):
        mid = (sRw * FL[a] - sLw * FR[a] + sLw * sRw * (UR[a] - UL[a])) / safe
        f = np.where(sLw >= 0, FL[a], np.where(sRw <= 0, FR[a], mid))
        F.append(np.where(den > 0, f, 0.0))
    if closed:                     # exactly nothing through a wall
        F[0][:, 0] = 0.0
        F[0][:, -1] = 0.0
    # hydrostatic corrections: the face flux seen from the left cell and from the right cell
    pl = 0.5 * g * (hL * hL - hLs * hLs)
    pr = 0.5 * g * (hR * hR - hRs * hRs)
    Fl_n = F[1] + pl                # into the cell on the left of the face
    Fr_n = F[1] + pr                # into the cell on the right of the face
    dh = -(F[0][:, 1:] - F[0][:, :-1]) / dx
    dqn = -(Fl_n[:, 1:] - Fr_n[:, :-1]) / dx
    dqt = -(F[2][:, 1:] - F[2][:, :-1]) / dx
    if order == 2:                  # centred bed term inside each real cell
        c = slice(ng, ng + Wd)
        dqn += g * 0.5 * (h_m[:, c] + h_p[:, c]) * (z_m[:, c] - z_p[:, c]) / dx
    out = np.zeros(2)
    if not closed:                              # net outflow and inflow, volume per (s * dx)
        first, last = F[0][:, 0], F[0][:, -1]
        out[:] = np.sum(last - first), np.sum(np.maximum(first, 0.0) + np.maximum(-last, 0.0))
    return dh, dqn, dqt, out


def _rate(h, qr, qc, b, g, dx, order, closed, dry):
    """d(h, qr, qc)/dt and the volumes per second through the border: (net outflow, inflow)."""
    dh1, dqc1, dqr1, o1 = _axis_rate(h, qc, qr, b, g, dx, order, closed, dry)           # along columns
    dh0, dqr0, dqc0, o0 = _axis_rate(h.T, qr.T, qc.T, b.T, g, dx, order, closed, dry)   # along rows
    out = (o1 + o0) * dx
    return dh1 + dh0.T, dqr1 + dqr0.T, dqc1 + dqc0.T, out


def _speed(h, qr, qc, g, dx, dry):
    c = np.sqrt(g * h)
    return (float(np.max(np.abs(_velocity(h, qr, dry)) + c)) + float(np.max(np.abs(_velocity(h, qc, dry)) + c))) / dx


def _clip(h, qr, qc, dry):
    neg = h < 0.0
    lost = -float(np.sum(h[neg]))
    h = np.where(neg, 0.0, h)
    d = h <= dry
    return h, np.where(d, 0.0, qr), np.where(d, 0.0, qc), lost


def _short_wave_error(h, b, g, dx, dry):
    """By which part the real waves of this surface are slower than sqrt(g h) (0 = long waves)."""
    wet = h > dry
    if not wet.any():
        return 0.0
    level = float((h + b)[wet].mean())
    eta = np.where(wet, h + b, np.minimum(b, level)) - level
    eta = eta - eta.mean()
    if float(np.sqrt(np.mean(eta ** 2))) < 1e-6 * float(h[wet].mean()):
        return 0.0
    eta = np.concatenate([eta, eta[::-1]], axis=0)                 # mirrored: no false edge at the border
    eta = np.concatenate([eta, eta[:, ::-1]], axis=1)
    power = np.abs(np.fft.fft2(eta)) ** 2
    kr, kc = (2 * np.pi * np.fft.fftfreq(n, dx) for n in eta.shape)
    k = np.sqrt(kr[:, None] ** 2 + kc[None, :] ** 2).ravel()
    by = np.argsort(k)
    part = np.cumsum(power.ravel()[by])
    kh = float(k[by][np.searchsorted(part, 0.5 * part[-1])]) * float(h[wet].mean())
    return 1.0 - math.sqrt(math.tanh(kh) / kh) if kh > 0 else 0.0


def _steep_share(h, qr, qc, steep, dry):
    """Part of the moving water (by momentum) that is on a steep bed."""
    q = np.hypot(qr, qc) * (h > dry)
    whole = float(q.sum())
    return float(q[steep].sum()) / whole if whole > 1e-9 * float(h.sum()) else 0.0


def _slope(b, dx):
    d = [np.zeros_like(b), np.zeros_like(b)]
    for ax in (0, 1):                           # the gentler of the two sides: one step of the bed is not a slope
        e = np.abs(np.diff(b, axis=ax)) / dx
        lo, hi = np.pad(e, [(1, 0) if a == ax else (0, 0) for a in (0, 1)], mode="edge" if b.shape[ax] > 1 else "constant"), \
            np.pad(e, [(0, 1) if a == ax else (0, 0) for a in (0, 1)], mode="edge" if b.shape[ax] > 1 else "constant")
        d[ax] = np.minimum(lo, hi)
    return np.hypot(*d)


class _Echo:
    """What an open border sends back of waves that meet it at an angle, as a part of the largest change of the depth."""

    def __init__(self, h, qr, qc, dry):
        self.h0, self.dry = h, dry
        self.u0 = _velocity(h, qr, dry), _velocity(h, qc, dry)
        self.back = 0.0
        self.top = float(h.max() - h.min())

    def look(self, h, qr, qc):
        self.top = max(self.top, float(np.abs(h - self.h0).max()))
        for sl, normal in (((0, slice(None)), 0), ((-1, slice(None)), 0), ((slice(None), 0), 1), ((slice(None), -1), 1)):
            wet = (h[sl] > self.dry) & (self.h0[sl] > self.dry)
            du = [_velocity(h[sl], q[sl], self.dry) - u[sl] for q, u in ((qr, self.u0[0]), (qc, self.u0[1]))]
            size = np.hypot(*du)
            cos = np.where(size > 0, np.abs(du[normal]) / np.where(size > 0, size, 1.0), 1.0)
            # a wave that runs along the border (cos about 0) does not meet it: copying the edge is right there
            false = np.where(cos > 0.1, np.minimum((1 - cos) / (1 + cos), 1.0 / 3.0), 0.0) * np.abs(h[sl] - self.h0[sl]) * wet
            self.back = max(self.back, float(false.max()))

    def part(self):
        return self.back / self.top if self.top > 0 else 0.0


def _run(op, h0, b, qr, qc, g, dx, T, closed, order, dt_s, nf, dry):
    times = np.linspace(0.0, T, nf) if nf > 1 else np.array([T])
    H, W = h0.shape
    depth = np.empty((nf, H, W))
    vel = np.empty((nf, 2, H, W))
    vol = np.empty(nf)
    h, qr, qc = h0.copy(), qr.copy(), qc.copy()
    t, steps, out_total, clipped, cmax = 0.0, 0, 0.0, 0.0, 0.0
    area = dx * dx
    in_total = 0.0
    steep = _slope(b, dx) > _SLOPE_WARN
    echo = None if closed else _Echo(h, qr, qc, dry)
    # the start is judged too, also when no frame is asked for at t = 0
    start = float(h.sum()) * area
    slow = _short_wave_error(h, b, g, dx, dry)
    on_steep = _steep_share(h, qr, qc, steep, dry)
    for i, tn in enumerate(times):
        while t < tn * (1 - 1e-14) and tn - t > 1e-15 * max(T, 1.0):
            rate = _speed(h, qr, qc, g, dx, dry)
            if dt_s is None:
                dt = _STEP_PICK / rate if rate > 0 else tn - t
                dt = min(dt, tn - t)
            else:
                dt = min(dt_s, tn - t)
                if rate * dt > _STEP_MAX * (1 + 1e-12):
                    raise ValueError("%s: at t = %.6g s the step dt_s %g gives a Courant number of %.4g, above %g "
                                     "(the fastest waves along rows and columns add to %.4g m/s); the largest "
                                     "stable step there is %.4g s"
                                     % (op, t, dt_s, rate * dt, _STEP_MAX, rate * dx, _STEP_MAX / rate))
            if (T - t) / dt * max(h.size, 1000) > _WORK_MAX:
                raise ValueError("%s: at t = %.3g s the steps are %.3g s (the fastest waves need it), so %.3g more steps on %d "
                                 "cells: too many; check the units (m, s), or use a shorter duration_s, a coarser grid or a "
                                 "larger dry_m" % (op, t, dt, (T - t) / dt, h.size))
            cmax = max(cmax, rate * dt)
            r1 = _rate(h, qr, qc, b, g, dx, order, closed, dry)
            h1, qr1, qc1, l1 = _clip(h + dt * r1[0], qr + dt * r1[1], qc + dt * r1[2], dry)
            r2 = _rate(h1, qr1, qc1, b, g, dx, order, closed, dry)
            h, qr, qc, l2 = _clip(0.5 * (h + h1 + dt * r2[0]), 0.5 * (qr + qr1 + dt * r2[1]),
                                  0.5 * (qc + qc1 + dt * r2[2]), dry)
            out_total += 0.5 * dt * float(r1[3][0] + r2[3][0])
            in_total += 0.5 * dt * float(r1[3][1] + r2[3][1])
            if echo is not None:
                echo.look(h, qr, qc)
            clipped += (0.5 * l1 + l2) * area
            t += dt
            steps += 1
            if not (np.all(np.isfinite(h)) and np.all(np.isfinite(qr)) and np.all(np.isfinite(qc))):
                raise ValueError("%s: the state stopped being finite at t = %.6g s" % (op, t))
        t = max(t, tn)
        depth[i] = h
        vel[i, 0] = _velocity(h, qr, dry)
        vel[i, 1] = _velocity(h, qc, dry)
        vol[i] = float(h.sum()) * area
        slow = max(slow, _short_wave_error(h, b, g, dx, dry))
        on_steep = max(on_steep, _steep_share(h, qr, qc, steep, dry))
    return {"depth_m": depth, "velocity_m_s": vel, "times_s": times, "volume_m3": vol, "start_m3": start, "out_m3": out_total,
            "clipped_m3": clipped, "n_steps": steps, "courant_max": cmax, "in_m3": in_total, "short_wave_error": slow,
            "steep_share": on_steep, "open_border_echo": 0.0 if echo is None else echo.part()}


def shallow_water_2d(depth_m, cell_size_m, duration_s, bed_m=None, velocity_m_s=None, *, boundary="closed",
                     order=2, gravity_m_s2=9.81, dt_s=None, n_frames=11, dry_m=1e-6, refinement=False):
    """Run the shallow-water equations on a 2-D grid for ``duration_s`` -> dict.

    ``depth_m``: water depth per cell (H, W), 0 where dry. ``cell_size_m``: the edge of a cell, which must be square. ``bed_m``: bed
    height per cell (default flat 0). ``velocity_m_s``: start velocity, 2 numbers or a field (2, H, W) in the order
    (row, col), a positive row velocity points down; default at rest. ``boundary``: ``"closed"`` (walls) or
    ``"open"`` (the cells beyond the border repeat the edge cells: waves pass out, and a flow
    towards the inside at the border brings water in). ``order``: 1 or 2. ``gravity_m_s2``: g.
    ``dt_s``: None picks each step inside the limit; a given step that goes beyond it stops the run with the reason.
    ``n_frames``: frames at equally spaced times from 0 to ``duration_s``. ``dry_m``: below this depth the velocity
    is 0 and the momentum is dropped. ``refinement``: also run on the grid with cells of half the size (the same
    start, each cell split into 4) and return the difference.

    Returns ``depth_m`` (n_frames, H, W), ``velocity_m_s`` (n_frames, 2, H, W), ``surface_m`` (bed + depth, so the
    bed itself where dry), ``times_s``, ``conserved`` (``volume_m3`` per frame; ``out_m3`` the net volume out through an open
    border, of which ``in_m3`` came in; ``clipped_m3`` added when rounding set negative depths to 0; ``balance_m3`` = end - start + out -
    clipped, which is rounding; the start is the depth given, whatever frames are asked for),
    ``n_steps``, ``courant_max``, ``units`` and, with ``refinement``, ``refinement`` (``l1_depth_m`` per frame between
    this grid and the fine grid averaged back, and the fine grid's ``n_steps``). ``short_wave_error``, ``steep_share`` and ``open_border_echo`` (each 0 to 1) tell how far
    the run is from what these equations describe, taken at the start and at the frames (the last one at every step).

    Shallow water means waves much longer than the depth, a gentle bed and no friction, viscosity or surface tension.
    Warns (RuntimeWarning) when real waves would be more than 5 % slower than here because they are short against the depth,
    when more than a tenth of the moving water is on a bed steeper than 1 : 3, and when more than a tenth of a wave comes
    back from an open border because it meets it at an angle. Raises ValueError for values that
    are not finite, shapes that do not match, negative depths, sizes not above 0, a ``dry_m`` above a tenth of the
    largest depth, a run too large, or a step beyond the limit.
    """
    op = "shallow_water_2d"
    h0 = _array(depth_m, "depth_m", op)
    if h0.ndim != 2 or min(h0.shape) < 2 or np.any(h0 < 0):
        raise ValueError("%s: depth_m must be a finite 2-D array (at least 2 x 2) of depths >= 0" % op)
    H, W = h0.shape
    if np.ndim(cell_size_m) != 0:
        raise ValueError("%s: cell_size_m must be one number, the cells are square (got %r)" % (op, cell_size_m))
    dx = _pos(cell_size_m, "cell_size_m", op)
    T = _pos(duration_s, "duration_s", op, zero_ok=True)
    g = _pos(gravity_m_s2, "gravity_m_s2", op)
    dry = _pos(dry_m, "dry_m", op, zero_ok=True)
    if h0.max() > 0 and dry > 0.1 * h0.max():
        raise ValueError("%s: dry_m %g m is more than a tenth of the largest depth %.3g m, so the water could hardly move; make "
                         "dry_m smaller" % (op, dry, h0.max()))
    if not isinstance(boundary, str) or boundary not in ("closed", "open"):
        raise ValueError("%s: boundary must be 'closed' or 'open' (got %r)" % (op, boundary))
    if order not in (1, 2):
        raise ValueError("%s: order must be 1 or 2 (got %r)" % (op, order))
    b = np.zeros_like(h0) if bed_m is None else _array(bed_m, "bed_m", op)
    if b.shape != h0.shape:
        raise ValueError("%s: bed_m must be a finite array of the shape of depth_m %s" % (op, h0.shape))
    if velocity_m_s is None:
        V = np.zeros((2, H, W))
    else:
        V = _array(velocity_m_s, "velocity_m_s", op)
        if V.shape == (2,):
            V = np.broadcast_to(V.reshape(2, 1, 1), (2, H, W))
        if V.shape != (2, H, W):
            raise ValueError("%s: velocity_m_s must be 2 numbers or a finite field of shape %s" % (op, (2, H, W)))
    nf = _whole(n_frames, "n_frames", op)
    size = 32 * nf * h0.size * (4 if refinement else 1)
    if size > _BYTES_MAX:
        raise ValueError("%s: %d frames of %d cells take %.1f GB; ask for fewer frames or a smaller grid" % (op, nf, h0.size, size / 1e9))
    dt = None if dt_s is None else _pos(dt_s, "dt_s", op)
    closed = boundary == "closed"
    qr, qc = h0 * V[0], h0 * V[1]
    res = _run(op, h0, b, qr, qc, g, dx, T, closed, order, dt, nf, dry)
    vol = res["volume_m3"]
    out = {"depth_m": res["depth_m"], "velocity_m_s": res["velocity_m_s"],
           "surface_m": res["depth_m"] + b, "times_s": res["times_s"],
           "conserved": {"volume_m3": vol, "out_m3": res["out_m3"], "in_m3": res["in_m3"],
                         "clipped_m3": res["clipped_m3"],
                         "balance_m3": float(vol[-1] - res["start_m3"] + res["out_m3"] - res["clipped_m3"])},
           "n_steps": res["n_steps"], "courant_max": res["courant_max"], "short_wave_error": res["short_wave_error"],
           "steep_share": res["steep_share"], "open_border_echo": res["open_border_echo"],
           "units": {"depth_m": "m", "velocity_m_s": "m/s", "surface_m": "m", "times_s": "s", "volume_m3": "m^3"}}
    if res["short_wave_error"] > _SLOW_WARN:
        warnings.warn("%s: the waves are short against the depth: real ones run about %.0f %% slower than here and spread out. "
                      "Shallow water needs waves longer than about 11 depths" % (op, 100 * res["short_wave_error"]), RuntimeWarning, stacklevel=2)
    if res["steep_share"] > 0.1:
        warnings.warn("%s: up to %.0f %% of the moving water is on a bed steeper than 1 : 3, where these equations push it more than "
                      "10 %% too hard" % (op, 100 * res["steep_share"]), RuntimeWarning, stacklevel=2)
    if res["open_border_echo"] > _ECHO_WARN:
        warnings.warn("%s: water meets the open border at an angle: false waves of up to about %.0f %% of the largest change of the "
                      "depth come back from it. Use a grid that reaches further" % (op, 100 * res["open_border_echo"]), RuntimeWarning, stacklevel=2)
    if refinement:
        up = lambda a: np.repeat(np.repeat(a, 2, axis=-2), 2, axis=-1)
        fine = _run(op, up(h0), up(b), up(qr), up(qc), g, 0.5 * dx, T, closed, order,
                    None if dt is None else 0.5 * dt, nf, dry)
        back = fine["depth_m"].reshape(nf, H, 2, W, 2).mean(axis=(2, 4))
        out["refinement"] = {"l1_depth_m": np.abs(back - res["depth_m"]).mean(axis=(1, 2)),
                             "n_steps_fine": fine["n_steps"]}
    return out


def thacker_bowl(shape, cell_size_m, t_s, h0_m, a_m, eta_m, gravity_m_s2=9.81):
    """Thacker's planar surface in a paraboloid bowl (closed form with a moving shoreline) -> dict.

    The bowl ``b = -h0 (1 - r^2 / a^2)`` is centred on the grid (``r`` from the centre of the grid, cell centres at
    integer multiples of ``cell_size_m``). The water surface is a plane that swings round the bowl with
    ``omega = sqrt(2 g h0) / a``: ``surface = eta h0 / a^2 (2 x cos(omega t) + 2 y sin(omega t) - eta)``, ``x`` along
    columns and ``y`` along rows from the centre; the depth is ``max(0, surface - b)`` and the velocity, where wet,
    ``(v_row, v_col) = eta omega (cos(omega t), -sin(omega t))``. Returns ``bed_m``, ``depth_m``, ``velocity_m_s``
    (2, H, W), ``period_s`` and ``omega_rad_s``.
    """
    op = "thacker_bowl"
    if np.ndim(shape) != 1 or len(shape) != 2:
        raise ValueError("%s: shape must be 2 sizes of at least 2 (got %r)" % (op, shape))
    shp = tuple(_whole(n, "shape", op) for n in shape)
    if min(shp) < 2 or shp[0] * shp[1] * 40 > _BYTES_MAX:
        raise ValueError("%s: shape must be 2 sizes of at least 2 and fit in memory (got %r)" % (op, shape))
    dx = _pos(cell_size_m, "cell_size_m", op)
    t = _pos(t_s, "t_s", op, zero_ok=True)
    h0 = _pos(h0_m, "h0_m", op)
    a = _pos(a_m, "a_m", op)
    eta = _pos(eta_m, "eta_m", op, zero_ok=True)
    g = _pos(gravity_m_s2, "gravity_m_s2", op)
    y = (np.arange(shp[0]) - 0.5 * (shp[0] - 1)) * dx
    x = (np.arange(shp[1]) - 0.5 * (shp[1] - 1)) * dx
    Y, X = np.meshgrid(y, x, indexing="ij")
    w = math.sqrt(2.0 * g * h0) / a
    bed = -h0 * (1.0 - (X * X + Y * Y) / (a * a))
    surf = eta * h0 / (a * a) * (2 * X * math.cos(w * t) + 2 * Y * math.sin(w * t) - eta)
    depth = np.maximum(0.0, surf - bed)
    wet = depth > 0
    vel = np.zeros((2,) + shp)
    vel[0][wet] = eta * w * math.cos(w * t)
    vel[1][wet] = -eta * w * math.sin(w * t)
    return {"bed_m": bed, "depth_m": depth, "velocity_m_s": vel, "period_s": 2 * math.pi / w, "omega_rad_s": w}
