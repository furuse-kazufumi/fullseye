"""Liquid in a vessel: draining through a hole in the bottom (Torricelli), and the sloshing of the free surface
(linear potential theory), with the inverse that reads the period from a measured surface height.

Draining. A hole of area ``a`` in the bottom of a vessel whose cross-section at the height ``h`` above the hole is
``A(h)`` lets out ``Q = C_d a sqrt(2 g h)``, so ``A(h) dh/dt = -C_d a sqrt(2 g h)``. With ``u = sqrt(h)`` the time to
fall from ``h_0`` to ``h`` is a smooth integral, ``t(u) = 2 / (C_d a sqrt(2 g)) * int_u^{u_0} A(s^2) ds``, which is
computed with 5-point Gauss-Legendre quadrature between nodes that include the rows of a table (exact there: ``A(s^2)``
is a parabola between two rows) and are halved where a function bends or steps, and inverted between two nodes by
bracketed Newton steps, so the level can only fall. For a prism (constant ``A``) the closed form
``h(t) = (sqrt(h_0) - C_d a / A sqrt(g/2) t)^2`` and the drain time ``A / (C_d a) sqrt(2 h_0 / g)`` are exact; for a cone
the integral is a polynomial in ``u`` and is the truth of the tests. The level stops at the hole: after the drain time
the height is 0 and the outflow 0.

Pouring. A rectangular box (floor ``L`` long, ``B`` wide, front wall ``W`` high) is tilted about the foot of its front
wall, front down, by ``theta(t)``. Liquid that rises above the lip leaves over it as over a sharp-crested weir,
``Q = C_d (2/3) sqrt(2 g) B H^(3/2)`` with the head ``H`` of the free surface above the lip; the volume held at a given
surface height is a closed form of the tilt, so the volume obeys one equation in time, solved with the classical
Runge-Kutta rule. Truth for the tests: at a fixed tilt with the floor covered, the held volume is ``S H`` plus a
constant (``S = B L / cos theta``), so ``H(t) = (H_0^(-1/2) + C_w B t / (2 S))^(-2)`` exactly; and a slow tilt pours at
the rate at which the brim volume shrinks (the quasi-static limit).

Sloshing. In a rectangular tank of length ``L`` (along the motion) and still depth ``h`` the natural frequencies are
``omega_n^2 = g k_n tanh(k_n h)`` with ``k_n = n pi / L``; in an upright circular cylinder of radius ``R``,
``k_mn = xi_mn / R`` with ``xi_mn`` the n-th zero of ``J_m'`` (``xi_11`` = 1.8412 is the first sideways mode). The
Bessel function is evaluated from its integral ``J_m(x) = 1/pi int_0^pi cos(m t - x sin t) dt`` with the trapezoid
rule (exponentially accurate for this periodic integrand), so no special-function library is needed. Linear theory
holds for small waves; ``slosh_period_fit`` reports the amplitude against the depth and says when it is no longer small.

Units are in the names (``_m``, ``_m2``, ``_s``). numpy only.
"""
from __future__ import annotations

import math

import numpy as np

__all__ = ["tank_drain", "pour_from_tilt", "slosh_modes", "slosh_period_fit"]

_G = 9.80665


def _pos(v, name, op):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number (got %r)" % (op, name, v)) from None
    if not math.isfinite(x) or x <= 0.0:
        raise ValueError("%s: %s must be finite and > 0 (got %r)" % (op, name, v))
    return x


def _area_function(tank_area_m2, h0, op):
    """(A(h) as a vectorised function, is it constant, the heights where it bends): a constant, a function, or a table
    (heights_m, areas_m2) read linearly."""
    if callable(tank_area_m2):
        def A(h):
            v = np.asarray(tank_area_m2(np.asarray(h, dtype=np.float64)), dtype=np.float64)
            if v.shape != np.shape(h) or not np.all(np.isfinite(v)) or np.any(v <= 0):
                raise ValueError("%s: tank_area_m2(h) must return finite areas > 0 of the shape of h" % op)
            return v
        return A, False, np.zeros(0)
    if np.ndim(tank_area_m2) == 0:
        A = _pos(tank_area_m2, "tank_area_m2", op)
        return (lambda h: np.full(np.shape(h), A)), True, np.zeros(0)
    try:
        hh, aa = tank_area_m2
    except (TypeError, ValueError):
        raise ValueError("%s: tank_area_m2 must be a number or a pair (heights_m, areas_m2)" % op) from None
    hh = np.asarray(hh, dtype=np.float64)
    aa = np.asarray(aa, dtype=np.float64)
    if hh.ndim != 1 or hh.shape != aa.shape or hh.size < 2:
        raise ValueError("%s: the table of tank_area_m2 needs two 1-D arrays of the same length >= 2" % op)
    if not (np.all(np.isfinite(hh)) and np.all(np.isfinite(aa))) or np.any(np.diff(hh) <= 0) or np.any(aa <= 0):
        raise ValueError("%s: the table of tank_area_m2 needs finite, strictly increasing heights and areas > 0" % op)
    if hh[0] > 0.0 or hh[-1] < h0:
        raise ValueError("%s: the table of tank_area_m2 covers %g-%g m but the liquid spans 0-%g m" % (op, hh[0], hh[-1], h0))
    return (lambda h: np.interp(h, hh, aa)), False, hh[(hh > 0.0) & (hh < h0)]


_GL_X, _GL_W = np.polynomial.legendre.leggauss(5)
_GL_X, _GL_W = 0.5 * (_GL_X + 1.0), 0.5 * _GL_W                   # on 0..1


def _panel(A, lo, hi):
    """Integrals of ``A(s^2)`` and of ``2 s A(s^2)`` (the volume) over each [lo, hi]."""
    s = lo[:, None] + (hi - lo)[:, None] * _GL_X
    a = A((s * s).ravel()).reshape(s.shape)
    return (hi - lo) * (a @ _GL_W), (hi - lo) * ((2.0 * s * a) @ _GL_W)


def _drain_nodes(A, u):
    """The nodes *u* with more of them where a panel and its two halves differ (a bend or a step of the area)."""
    lo, hi = u[:-1], u[1:]
    whole = _panel(A, lo, hi)[0]
    limit = 1e-14 * float(np.sum(whole))
    done = [u]
    for _ in range(48):
        mid = 0.5 * (lo + hi)
        near, far = lo + 0.025 * (hi - lo), hi - 0.025 * (hi - lo)      # a bend close to a node hides from the points
        a = _panel(A, lo, near)[0] + _panel(A, near, mid)[0]
        b = _panel(A, mid, far)[0] + _panel(A, far, hi)[0]
        bad = (np.abs(a + b - whole) > limit) & (mid > lo) & (mid < hi)
        if not bad.any() or 2 * int(bad.sum()) > 200000:
            break
        done.append(mid[bad])
        lo, hi, whole = (np.concatenate([x[bad], y[bad]]) for x, y in ((lo, mid), (mid, hi), (a, b)))
    return np.unique(np.concatenate(done))


def tank_drain(time_s, initial_height_m, orifice_area_m2, tank_area_m2, discharge_coefficient=0.61, g_m_s2=_G,
               n_steps=200):
    """底の穴から抜ける容器の、液面の高さと流れ出る量の時間変化(Torricelli の式)。

    Level and outflow of a vessel draining through a hole in its bottom (Torricelli) -> dict.

    ``time_s``: the times to report (s, >= 0, any order). ``initial_height_m``: the level above the hole at t = 0.
    ``orifice_area_m2``: the hole. ``tank_area_m2``: the cross-section, a number (a prism), a table
    ``(heights_m, areas_m2)`` read linearly (exact between its rows), or a function of the height that takes
    and returns arrays (a cone: ``lambda h: np.pi * (r0 + h * np.tan(alpha)) ** 2``).
    ``discharge_coefficient``: 0.61 is a sharp-edged hole. ``n_steps``: the intervals in ``sqrt(h)`` to start
    from; more are added where a function bends or steps (its times are then good to about 1e-9).

    Returns ``time_s``, ``height_m`` (0 after the vessel is empty), ``outflow_m3_s``, ``volume_out_m3`` (let out
    since t = 0) and ``drain_time_s``. Raises ValueError for an empty ``time_s``, values that are not finite or not above 0, a hole larger
    than the cross-section at the bottom, a negative time, or a table that does not cover the liquid.

    Example::

        import liquidvessel

        r = liquidvessel.tank_drain([0.0, 10.0, 60.0], 0.3, 1e-4, 0.01)   # 30 cm of water, 1 cm2 hole, 100 cm2 tank
        assert abs(r["height_m"][0] - 0.3) < 1e-12 and r["height_m"][2] == 0.0 and 40.0 < r["drain_time_s"] < 41.0
    """
    op = "tank_drain"
    h0 = _pos(initial_height_m, "initial_height_m", op)
    a = _pos(orifice_area_m2, "orifice_area_m2", op)
    cd = _pos(discharge_coefficient, "discharge_coefficient", op)
    if cd > 1.0:
        raise ValueError("%s: discharge_coefficient must be <= 1 (got %r)" % (op, discharge_coefficient))
    g = _pos(g_m_s2, "g_m_s2", op)
    n = int(n_steps)
    if n < 2:
        raise ValueError("%s: n_steps must be >= 2 (got %r)" % (op, n_steps))
    A, prism, bends = _area_function(tank_area_m2, h0, op)
    if float(A(np.array([0.0]))[0]) <= a:
        raise ValueError("%s: the hole (%g m^2) must be smaller than the cross-section at the bottom" % (op, a))
    t = np.asarray(time_s, dtype=np.float64)
    if t.size == 0:
        raise ValueError("%s: time_s is empty; give at least one time (the drain time alone needs time_s=[0])" % op)
    if not np.all(np.isfinite(t)) or np.any(t < 0):
        raise ValueError("%s: time_s must be finite and >= 0" % op)
    c = cd * a * math.sqrt(2.0 * g)
    u0 = math.sqrt(h0)
    if prism:
        A0 = float(A(np.array([0.0]))[0])
        T = 2.0 * A0 * u0 / c
        uu = np.maximum(u0 - t * c / (2.0 * A0), 0.0)        # exact: u falls linearly
        vol_out = A0 * (h0 - uu * uu)
    else:
        u = _drain_nodes(A, np.unique(np.concatenate([np.linspace(0.0, u0, n + 1), np.sqrt(bends)])))
        need, vol = _panel(A, u[:-1], u[1:])
        # from the top: what the hole has to work off (time * c / 2) and the volume out when the level passes u[i]
        need = np.concatenate([np.cumsum(need[::-1])[::-1], [0.0]])
        vol = np.concatenate([np.cumsum(vol[::-1])[::-1], [0.0]])
        T = float(2.0 * need[0] / c)
        uu, vol_out = np.zeros(t.shape), np.full(t.shape, vol[0])
        live = t < T
        want = 0.5 * c * t[live]
        j = np.clip(np.searchsorted(-need, -want, side="right") - 1, 0, len(u) - 2)     # need[j] >= want > need[j + 1]
        lo, hi, top = u[j].copy(), u[j + 1].copy(), u[j + 1]
        x = hi - (hi - lo) * (want - need[j + 1]) / (need[j] - need[j + 1])
        for _ in range(60):                                  # the integral grows as x falls: Newton, kept in the bracket
            miss = need[j + 1] + _panel(A, x, top)[0] - want
            lo, hi = np.where(miss > 0.0, x, lo), np.where(miss > 0.0, hi, x)
            new = x + miss / A(x * x)
            new = np.where((new >= lo) & (new <= hi), new, 0.5 * (lo + hi))
            still = np.abs(new - x) > 4e-16 * u0
            x = new
            if not still.any():
                break
        uu[live] = x
        vol_out[live] = vol[j + 1] + _panel(A, x, top)[1]
    h = uu * uu
    q = c * uu
    return {"time_s": t, "height_m": h, "outflow_m3_s": q, "volume_out_m3": vol_out, "drain_time_s": T}


def _held_area(eta, s, c, L):
    """Cross-section of liquid below the world height eta in the box tilted by (sin, cos) = (s, c), back wall tall enough."""
    eta = np.maximum(eta, 0.0)
    if s <= 0.0:
        return eta * L / c
    xs = eta / s
    return np.where(xs >= L, (eta * L - 0.5 * s * L * L) / c, eta * eta / (2.0 * s * c))


def _eta_of_area(area, s, c, L):
    """Inverse of :func:`_held_area` in eta (closed form on each branch)."""
    if s <= 0.0:
        return area * c / L
    full = 0.5 * L * L * s / c                      # area when the surface just reaches the back corner of the floor
    if area >= full:
        return (area * c + 0.5 * s * L * L) / L
    return math.sqrt(2.0 * s * c * max(area, 0.0))


def pour_from_tilt(time_s, length_m, width_m, lip_height_m, initial_depth_m, omega_deg_s, start_deg=0.0,
                   max_deg=None, discharge_coefficient=0.62, g_m_s2=_G, max_step_s=None):
    """四角い容器を傾けて縁から注ぐ時の、流れ出る量の時間変化(堰の式)。

    Liquid poured over the front lip of a rectangular box tilted front down -> dict.

    The box: floor ``length_m`` long (front to back) and ``width_m`` wide, front wall ``lip_height_m`` high, back wall
    taken high enough. It holds liquid ``initial_depth_m`` deep when level and is tilted about the foot of the front
    wall from ``start_deg`` at ``omega_deg_s`` (0 keeps the tilt) up to ``max_deg`` (kept from then on; at most 89 deg).
    Flow over the lip is a sharp-crested weir with ``discharge_coefficient`` (about 0.62 for a thin lip).

    Returns ``time_s``, ``tilt_deg``, ``head_m`` (surface above the lip, 0 or less when nothing flows),
    ``outflow_m3_s``, ``volume_m3`` (still held), ``poured_m3`` and ``first_pour_s`` (NaN if it never pours).
    ``max_step_s``: the Runge-Kutta step (default a 2000th of the last time). Raises ValueError for values not finite or
    not above 0, a depth above the lip, a negative or unsorted time, or a tilt past 89 deg.

    Example::

        import numpy as np
        import liquidvessel

        r = liquidvessel.pour_from_tilt(np.linspace(0.0, 14.0, 29), 0.3, 0.1, 0.1, 0.06, 5.0)   # 5 degrees per second
        assert r["poured_m3"][0] == 0.0 and np.allclose(r["poured_m3"] + r["volume_m3"], 0.3 * 0.1 * 0.06)
    """
    op = "pour_from_tilt"
    L = _pos(length_m, "length_m", op)
    B = _pos(width_m, "width_m", op)
    W = _pos(lip_height_m, "lip_height_m", op)
    h0 = _pos(initial_depth_m, "initial_depth_m", op)
    if h0 > W:
        raise ValueError("%s: initial_depth_m (%g) is above the lip (%g)" % (op, h0, W))
    om = float(omega_deg_s)
    th0 = float(start_deg)
    thmax = 89.0 if max_deg is None else float(max_deg)
    if not (math.isfinite(om) and om >= 0.0 and math.isfinite(th0) and math.isfinite(thmax)):
        raise ValueError("%s: omega_deg_s must be >= 0 and the angles finite" % op)
    if not (0.0 <= th0 <= thmax <= 89.0):
        raise ValueError("%s: need 0 <= start_deg <= max_deg <= 89 (got %g, %g)" % (op, th0, thmax))
    cd = _pos(discharge_coefficient, "discharge_coefficient", op)
    g = _pos(g_m_s2, "g_m_s2", op)
    t = np.asarray(time_s, dtype=np.float64)
    if t.ndim != 1 or t.size == 0 or not np.all(np.isfinite(t)) or np.any(t < 0) or np.any(np.diff(t) < 0):
        raise ValueError("%s: time_s must be a finite, sorted 1-D array of times >= 0" % op)
    cw = cd * (2.0 / 3.0) * math.sqrt(2.0 * g) * B
    hmax = float(t[-1]) / 2000.0 if max_step_s is None else _pos(max_step_s, "max_step_s", op)
    hmax = max(hmax, 1e-12)

    def theta(tt):
        return math.radians(min(th0 + om * tt, thmax))

    def head(area, tt):
        th = theta(tt)
        s, c = math.sin(th), math.cos(th)
        return _eta_of_area(area, s, c, L) - W * c

    def rate(area, tt):                           # d(area)/dt
        H = head(area, tt)
        return -(cw / B) * H ** 1.5 if H > 0.0 else 0.0

    area = h0 * L
    out_area = np.empty(t.size)
    first = float("nan")
    tc = 0.0
    for i, tt in enumerate(t):
        span = tt - tc
        if span > 0.0:
            n = max(1, int(math.ceil(span / hmax)))
            dt = span / n
            for _ in range(n):
                k1 = rate(area, tc)
                k2 = rate(area + 0.5 * dt * k1, tc + 0.5 * dt)
                k3 = rate(area + 0.5 * dt * k2, tc + 0.5 * dt)
                k4 = rate(area + dt * k3, tc + dt)
                if math.isnan(first) and min(k1, k2, k3, k4) < 0.0:
                    first, late = tc, tc + dt             # nothing has left yet: the tilt at which this area meets the lip
                    if head(area, tc) <= 0.0:
                        for _ in range(60):
                            mid = 0.5 * (first + late)
                            first, late = (first, mid) if head(area, mid) > 0.0 else (mid, late)
                area += dt * (k1 + 2.0 * k2 + 2.0 * k3 + k4) / 6.0
                tc += dt
        out_area[i] = area
    H = np.array([head(a_, tt) for a_, tt in zip(out_area, t)])
    q = np.where(H > 0.0, cw * np.maximum(H, 0.0) ** 1.5, 0.0)
    if math.isnan(first) and np.any(H > 0.0):
        first = float(t[np.argmax(H > 0.0)])
    return {"time_s": t, "tilt_deg": np.array([math.degrees(theta(tt)) for tt in t]), "head_m": H,
            "outflow_m3_s": q, "volume_m3": out_area * B, "poured_m3": (h0 * L - out_area) * B,
            "first_pour_s": first}


def _bessel_j(m, x):
    """J_m(x) from its integral with the trapezoid rule; the points grow with x and m, so the error stays at rounding."""
    n = 128 + int(np.max(np.abs(x))) + int(m)
    t = (np.arange(n) + 0.5) * (math.pi / n)
    x = np.asarray(x, dtype=np.float64)
    return np.mean(np.cos(m * t - x[..., None] * np.sin(t)), axis=-1)


def _bessel_jp(m, x):
    if m == 0:
        return -_bessel_j(1, x)
    return 0.5 * (_bessel_j(m - 1, x) - _bessel_j(m + 1, x))


def _jp_zeros(m, count):
    """The first ``count`` positive zeros of J_m' (bracketed on a grid, then bisected to the last bit)."""
    zeros = []
    step = 0.05
    # J_0'(0) = 0 is not a sloshing mode; for m > 0 the first zero lies above m, and nearer 0 J_m' is only rounding
    x0 = float(m) if m > 0 else 0.5
    f0 = float(_bessel_jp(m, np.array(x0)))
    while len(zeros) < count:
        x1 = x0 + step
        f1 = float(_bessel_jp(m, np.array(x1)))
        if f0 == 0.0 or f0 * f1 < 0.0:
            lo, hi, flo = x0, x1, f0
            for _ in range(80):
                mid = 0.5 * (lo + hi)
                fm = float(_bessel_jp(m, np.array(mid)))
                if (fm < 0) == (flo < 0):
                    lo, flo = mid, fm
                else:
                    hi = mid
            zeros.append(0.5 * (lo + hi))
        x0, f0 = x1, f1
    return np.array(zeros)


def slosh_modes(depth_m, length_m=None, radius_m=None, n_modes=3, m=1, g_m_s2=_G):
    """四角い槽か円筒の中の液の、揺れの固有周期(線形の理論)。

    Natural sloshing periods of the liquid in a rectangular tank or an upright circular cylinder (linear) -> dict.

    Give ``length_m`` (a rectangular tank, the length along the motion) or ``radius_m`` (a cylinder), not both, and the
    still ``depth_m``. For a cylinder ``m`` is the number of waves round the wall (1: the sideways modes that a sideways
    shake excites, 0: the axisymmetric ones). Returns ``period_s``, ``frequency_hz``, ``wavenumber_rad_m`` (n_modes
    each, mode 1 first), ``shallow_water_period_s`` (the limit ``k sqrt(g h)``) and ``kind``. Raises ValueError for both
    or neither size, values not above 0, or ``n_modes`` < 1.

    Example::

        import liquidvessel

        r = liquidvessel.slosh_modes(0.1, length_m=0.5)
        assert abs(r["period_s"][0] - 1.075) < 0.01               # the first mode of a 50 cm tank with 10 cm of water
    """
    op = "slosh_modes"
    h = _pos(depth_m, "depth_m", op)
    g = _pos(g_m_s2, "g_m_s2", op)
    nm = int(n_modes)
    if nm < 1:
        raise ValueError("%s: n_modes must be >= 1 (got %r)" % (op, n_modes))
    if (length_m is None) == (radius_m is None):
        raise ValueError("%s: give length_m (rectangular tank) or radius_m (cylinder), one of them" % op)
    if length_m is not None:
        L = _pos(length_m, "length_m", op)
        k = np.arange(1, nm + 1) * math.pi / L
        kind = "rectangular"
    else:
        R = _pos(radius_m, "radius_m", op)
        mm = int(m)
        if mm < 0:
            raise ValueError("%s: m must be >= 0 (got %r)" % (op, m))
        k = _jp_zeros(mm, nm) / R
        kind = "cylinder"
    omega = np.sqrt(g * k * np.tanh(k * h))
    return {"period_s": 2.0 * math.pi / omega, "frequency_hz": omega / (2.0 * math.pi), "wavenumber_rad_m": k,
            "shallow_water_period_s": 2.0 * math.pi / (k * math.sqrt(g * h)), "kind": kind}


def slosh_period_fit(height, dt_s, depth_m=None):
    """液面の高さの時系列から、揺れの周期・減衰・振幅を求める。

    The period, amplitude and damping of a sloshing surface from its height sampled in time -> dict.

    ``height``: the surface height at one place (N,) or at several (N, P), every ``dt_s`` seconds, as read from a video
    (any length unit). The fit is a damped sine plus a constant, ``c + A exp(-zeta w t) cos(w sqrt(1 - zeta^2) t + p)``,
    started from the peak of the spectrum and from a row of other frequencies and dampings, refined by Gauss-Newton on all places together (one frequency and one
    damping, an amplitude and a phase per place). Returns ``period_s`` with ``period_std_s`` (from the residual and the
    covariance of frequency and damping), ``damping_ratio``, ``amplitude`` (per place, same unit as ``height``), ``rms_residual``, ``cycles``
    (periods covered), and, with ``depth_m`` (in the unit of ``height``), ``amplitude_to_depth`` and ``linear`` (False
    when the largest amplitude is above a tenth of the depth, where the linear periods of :func:`slosh_modes` start to
    shift). Raises ValueError for fewer than 16 samples, values that are not finite, a constant signal, or less than
    one period in the record.

    Example::

        import numpy as np
        import liquidvessel

        t = np.arange(600) * 0.01
        y = 0.003 * np.exp(-0.1 * t) * np.cos(2 * np.pi * t / 0.9)
        f = liquidvessel.slosh_period_fit(y, 0.01, depth_m=0.1)
        assert abs(f["period_s"] - 0.9) < 1e-6 and f["linear"]
    """
    op = "slosh_period_fit"
    Y = np.asarray(height, dtype=np.float64)
    if Y.ndim == 1:
        Y = Y[:, None]
    if Y.ndim != 2 or Y.shape[0] < 16 or not np.all(np.isfinite(Y)):
        raise ValueError("%s: height must be finite, (N,) or (N, P) with N >= 16" % op)
    dt = _pos(dt_s, "dt_s", op)
    N, P = Y.shape
    t = np.arange(N) * dt
    Z = Y - Y.mean(axis=0)
    if not np.any(np.abs(Z) > 0):
        raise ValueError("%s: the height does not change" % op)
    # start: the peak of the summed power spectrum, refined by a parabola on the log power
    nfft = 1 << int(math.ceil(math.log2(8 * N)))
    win = np.hanning(N)[:, None]
    S = np.sum(np.abs(np.fft.rfft(Z * win, n=nfft, axis=0)) ** 2, axis=1)
    S[0] = 0.0
    k = int(np.argmax(S))
    if 0 < k < len(S) - 1:
        a, b, c = np.log(S[k - 1] + 1e-300), np.log(S[k] + 1e-300), np.log(S[k + 1] + 1e-300)
        den = a - 2 * b + c
        k = k + (0.5 * (a - c) / den if den != 0 else 0.0)
    f0 = k / (nfft * dt)
    # parameters: w (rad/s), zeta, then per place c, A cos p, A sin p (linear in those three given w, zeta)

    def basis(w, z):
        e = np.exp(-z * w * t)
        wd = w * math.sqrt(max(1.0 - z * z, 1e-12))
        return e * np.cos(wd * t), e * np.sin(wd * t)

    def linear_part(w, z):
        cb, sb = basis(w, z)
        M = np.column_stack([np.ones(N), cb, sb])
        coef, *_ = np.linalg.lstsq(M, Y, rcond=None)
        return coef, Y - M @ coef

    def slopes(w, z):                             # of the residual by (w, z), the linear coefficients eliminated
        J = []
        for dw, dz in ((1e-6 * w, 0.0), (0.0, 1e-6)):
            _, rp = linear_part(w + dw, z + dz)
            _, rm = linear_part(w - dw, z - dz)
            J.append(((rp - rm) / (2.0 * (dw + dz))).ravel())
        return np.column_stack(J)

    def refine(w, z, rounds):
        """Gauss-Newton with step halving (variable projection) -> (sum of squares, w, z)."""
        cost = float(np.sum(linear_part(w, z)[1] ** 2))
        for _ in range(rounds):
            step, *_ = np.linalg.lstsq(slopes(w, z), -linear_part(w, z)[1].ravel(), rcond=None)
            moved = False
            for _ in range(12):
                w_new, z_new = w + step[0], min(max(z + step[1], 0.0), 0.99)
                if w_new > 0.0:
                    c_new = float(np.sum(linear_part(w_new, z_new)[1] ** 2))
                    if c_new <= cost:
                        w, z, cost, moved = w_new, z_new, c_new, True
                        break
                step = 0.5 * step
            if not moved or (abs(step[0]) < 1e-12 * w and abs(step[1]) < 1e-12):
                break
        return cost, w, z

    # a strongly damped or short record has no peak in its spectrum: other starts are tried, from half a period in the
    # record up, and the best of them go on. The spectrum's own start always does
    span = N * dt
    top = min(max(8.0, 3.0 * f0 * span), 0.45 * N)
    tries = [(float(np.sum(linear_part(2.0 * math.pi * m / span, zz)[1] ** 2)), 2.0 * math.pi * m / span, zz)
             for m in np.geomspace(0.5, top, 24) for zz in (0.0, 0.1, 0.3, 0.6)]
    tries.sort()
    found = [refine(w0, z0, 60) for w0, z0 in [(2.0 * math.pi * max(f0, 0.5 / span), 0.0)] + [q[1:] for q in tries[:4]]]

    def covered(w, z):
        return span * w * math.sqrt(max(1.0 - z * z, 1e-12)) / (2.0 * math.pi)

    _, w, z = min(found)
    if covered(w, z) < 1.0 <= min(f0 * span, covered(*found[0][1:])):
        _, w, z = found[0]                        # a slow drift takes the best fit; the peak of the spectrum is the slosh
    cycles = covered(w, z)
    if cycles < 1.0:
        raise ValueError("%s: the record covers less than one period (%.3g s of a period near %.3g s)" % (op, span, span / cycles))
    coef, res = linear_part(w, z)
    J = slopes(w, z)
    dof = max(N * P - (2 + 3 * P), 1)
    s2 = float(np.sum(res ** 2)) / dof
    try:
        # the damped period 2 pi / (w sqrt(1 - z^2)) moves with both: its relative slope by (w, z)
        by = np.array([-1.0 / w, z / max(1.0 - z * z, 1e-12)])
        rel_std = math.sqrt(max(float(by @ np.linalg.inv(J.T @ J) @ by) * s2, 0.0))
    except np.linalg.LinAlgError:
        rel_std = float("nan")
    wd = w * math.sqrt(max(1.0 - z * z, 1e-12))
    period = 2.0 * math.pi / wd
    amp = np.hypot(coef[1], coef[2])
    out = {"period_s": float(period), "period_std_s": float(period * rel_std), "damping_ratio": float(z),
           "amplitude": amp if P > 1 else float(amp[0]), "rms_residual": math.sqrt(float(np.mean(res ** 2))),
           "cycles": float(N * dt / period)}
    if depth_m is not None:
        d = _pos(depth_m, "depth_m", op)
        out["amplitude_to_depth"] = float(np.max(amp)) / d
        out["linear"] = out["amplitude_to_depth"] <= 0.1
    return out
