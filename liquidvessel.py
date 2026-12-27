"""Liquid in a vessel: draining through a hole in the bottom (Torricelli), and the sloshing of the free surface
(linear potential theory), with the inverse that reads the period from a measured surface height.

Draining. A hole of area ``a`` in the bottom of a vessel whose cross-section at the height ``h`` above the hole is
``A(h)`` lets out ``Q = C_d a sqrt(2 g h)``, so ``A(h) dh/dt = -C_d a sqrt(2 g h)``. With ``u = sqrt(h)`` the time to
fall from ``h_0`` to ``h`` is a smooth integral, ``t(u) = 2 / (C_d a sqrt(2 g)) * int_u^{u_0} A(s^2) ds``, which is
computed with Simpson's rule (4th order for a smooth ``A``) and inverted with cubic Hermite interpolation (the slope
``dt/du`` is known at every node), so ``h(t)`` is 4th order too. For a prism (constant ``A``) the closed form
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
    """A(h) as a vectorised function: a constant, or a table (heights_m, areas_m2) read linearly."""
    if callable(tank_area_m2):
        def A(h):
            v = np.asarray(tank_area_m2(np.asarray(h, dtype=np.float64)), dtype=np.float64)
            if v.shape != np.shape(h) or not np.all(np.isfinite(v)) or np.any(v <= 0):
                raise ValueError("%s: tank_area_m2(h) must return finite areas > 0 of the shape of h" % op)
            return v
        return A, False
    if np.ndim(tank_area_m2) == 0:
        A = _pos(tank_area_m2, "tank_area_m2", op)
        return (lambda h: np.full(np.shape(h), A)), True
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
    return (lambda h: np.interp(h, hh, aa)), False


def tank_drain(time_s, initial_height_m, orifice_area_m2, tank_area_m2, discharge_coefficient=0.61, g_m_s2=_G,
               n_steps=200):
    """底の穴から抜ける容器の、液面の高さと流れ出る量の時間変化(Torricelli の式)。

    Level and outflow of a vessel draining through a hole in its bottom (Torricelli) -> dict.

    ``time_s``: the times to report (s, >= 0, any order). ``initial_height_m``: the level above the hole at t = 0.
    ``orifice_area_m2``: the hole. ``tank_area_m2``: the cross-section, a number (a prism), a table
    ``(heights_m, areas_m2)`` read linearly (then only 2nd order between rows), or a function of the height that takes
    and returns arrays (a cone: ``lambda h: np.pi * (r0 + h * np.tan(alpha)) ** 2``).
    ``discharge_coefficient``: 0.61 is a sharp-edged hole. ``n_steps``: Simpson intervals in ``sqrt(h)``.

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
    n += n % 2
    A, prism = _area_function(tank_area_m2, h0, op)
    if float(A(np.array([0.0]))[0]) <= a:
        raise ValueError("%s: the hole (%g m^2) must be smaller than the cross-section at the bottom" % (op, a))
    t = np.asarray(time_s, dtype=np.float64)
    if t.size == 0:
        raise ValueError("%s: time_s is empty; give at least one time (the drain time alone needs time_s=[0])" % op)
    if not np.all(np.isfinite(t)) or np.any(t < 0):
        raise ValueError("%s: time_s must be finite and >= 0" % op)
    c = cd * a * math.sqrt(2.0 * g)
    u0 = math.sqrt(h0)
    # nodes from the bottom (u = 0) to the start (u = u0); f = dt/du (negative of the integrand's sign handled below)
    u = np.linspace(0.0, u0, n + 1)
    f = 2.0 * A(u * u) / c                                   # -dt/du
    w = np.ones(n + 1)
    w[1:-1:2], w[2:-1:2] = 4.0, 2.0
    du = u0 / n
    # cumulative Simpson from the top: tau[i] = time to fall from u0 to u[i]
    seg = np.zeros(n + 1)
    # pairs of intervals are exact Simpson panels; the odd nodes use the cubic through the panel (still 4th order)
    for k in range(0, n, 2):
        f0, f1, f2 = f[k], f[k + 1], f[k + 2]
        seg[k + 1] = du * (5.0 * f0 + 8.0 * f1 - f2) / 12.0     # int over the first half of the panel
        seg[k + 2] = du * (f0 + 4.0 * f1 + f2) / 3.0            # the whole panel
    from_bottom = np.zeros(n + 1)
    for k in range(0, n, 2):
        from_bottom[k + 1] = from_bottom[k] + seg[k + 1]
        from_bottom[k + 2] = from_bottom[k] + seg[k + 2]
    T = float(from_bottom[-1])                               # the drain time
    tau = T - from_bottom                                    # time at which the level passes u[i]
    if prism:
        uu = np.maximum(u0 - t / f[0], 0.0)                  # exact: u falls linearly
    else:
        uu = np.zeros_like(t)
        live = t < T
        # tau decreases with u; Hermite interpolation of u(t) with du/dt = -1/f at the nodes
        tq = t[live]
        j = np.clip(np.searchsorted(-tau, -tq, side="right") - 1, 0, n - 1)   # tau[j] >= tq > tau[j+1]
        t0, t1 = tau[j], tau[j + 1]
        hstep = t1 - t0
        s = (tq - t0) / hstep
        m0, m1 = -1.0 / f[j], -1.0 / f[j + 1]
        h00 = (1 + 2 * s) * (1 - s) ** 2
        h10 = s * (1 - s) ** 2
        h01 = s * s * (3 - 2 * s)
        h11 = s * s * (s - 1)
        uu[live] = np.maximum(h00 * u[j] + h10 * hstep * m0 + h01 * u[j + 1] + h11 * hstep * m1, 0.0)
    h = uu * uu
    q = c * uu
    if prism:
        vol_out = float(A(np.array([0.0]))[0]) * (h0 - h)
    else:
        # volume above the level: integrate A over [h, h0] on a fine grid of the table
        hs = np.linspace(0.0, h0, 4 * n + 1)
        cum = np.concatenate([[0.0], np.cumsum(0.5 * (A(hs[1:]) + A(hs[:-1])) * np.diff(hs))])
        vol_out = cum[-1] - np.interp(h, hs, cum)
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
                if math.isnan(first) and max(k1, k2, k3, k4) < 0.0:
                    first = tc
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
    started from the peak of the spectrum and refined by Gauss-Newton on all places together (one frequency and one
    damping, an amplitude and a phase per place). Returns ``period_s`` with ``period_std_s`` (from the residual and the
    covariance), ``damping_ratio``, ``amplitude`` (per place, same unit as ``height``), ``rms_residual``, ``cycles``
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
    if f0 * N * dt < 1.0:
        raise ValueError("%s: the record covers less than one period (%.3g s of a period near %.3g s)"
                         % (op, N * dt, 1.0 / max(f0, 1e-300)))
    # parameters: w (rad/s), zeta, then per place c, A cos p, A sin p (linear in those three given w, zeta)
    w, z = 2.0 * math.pi * f0, 0.0

    def basis(w, z):
        e = np.exp(-z * w * t)
        wd = w * math.sqrt(max(1.0 - z * z, 1e-12))
        return e * np.cos(wd * t), e * np.sin(wd * t)

    def linear_part(w, z):
        cb, sb = basis(w, z)
        M = np.column_stack([np.ones(N), cb, sb])
        coef, *_ = np.linalg.lstsq(M, Y, rcond=None)
        return coef, Y - M @ coef

    coef, res = linear_part(w, z)
    for _ in range(60):
        # Gauss-Newton on (w, z) with the linear coefficients eliminated (variable projection, numerical derivatives)
        hw, hz = 1e-6 * w, 1e-6
        J = []
        for dw, dz in ((hw, 0.0), (0.0, hz)):
            _, rp = linear_part(w + dw, z + dz)
            _, rm = linear_part(w - dw, z - dz)
            J.append(((rp - rm) / (2.0 * (dw + dz))).ravel())
        J = np.column_stack(J)
        step, *_ = np.linalg.lstsq(J, -res.ravel(), rcond=None)
        w_new, z_new = w + step[0], min(max(z + step[1], 0.0), 0.99)
        coef_new, res_new = linear_part(w_new, z_new)
        if np.sum(res_new ** 2) <= np.sum(res ** 2):
            w, z, coef, res = w_new, z_new, coef_new, res_new
        if abs(step[0]) < 1e-12 * w and abs(step[1]) < 1e-12:
            break
    dof = max(N * P - (2 + 3 * P), 1)
    s2 = float(np.sum(res ** 2)) / dof
    try:
        cov = np.linalg.inv(J.T @ J) * s2
        w_std = math.sqrt(max(cov[0, 0], 0.0))
    except np.linalg.LinAlgError:
        w_std = float("nan")
    wd = w * math.sqrt(max(1.0 - z * z, 1e-12))
    period = 2.0 * math.pi / wd
    amp = np.hypot(coef[1], coef[2])
    out = {"period_s": float(period), "period_std_s": float(period * w_std / w), "damping_ratio": float(z),
           "amplitude": amp if P > 1 else float(amp[0]), "rms_residual": math.sqrt(float(np.mean(res ** 2))),
           "cycles": float(N * dt / period)}
    if depth_m is not None:
        d = _pos(depth_m, "depth_m", op)
        out["amplitude_to_depth"] = float(np.max(amp)) / d
        out["linear"] = out["amplitude_to_depth"] <= 0.1
    return out
