"""The shape of a sessile drop (Young-Laplace with gravity) and the inverse: contact angle and surface tension from its outline.

A drop resting on a flat surface is axially symmetric. Along its outline, measured by the arc length ``s`` from the apex, with
``x`` the distance from the axis, ``z`` the depth below the apex and ``phi`` the angle of the tangent, the Young-Laplace
equation with hydrostatic pressure reads (Bashforth and Adams 1883; Rotenberg, Boruvka and Neumann 1983)::

    dx/ds = cos(phi),   dz/ds = sin(phi),   dphi/ds = 2/b + z/l_c**2 - sin(phi)/x

where ``b`` is the radius of curvature at the apex and ``l_c = sqrt(gamma / (delta_rho g))`` the capillary length. The outline
ends where ``phi`` reaches the contact angle. Two limits are closed forms and are the truth for the tests: a small drop
(Bond number ``(b / l_c)**2`` -> 0) is a spherical cap of height ``b (1 - cos theta)``; a wide puddle tends to the height
``2 l_c sin(theta / 2)``, but only like ``l_c / R`` with the radius ``R`` of the drop, so it is no test of a grid.

``drop_profile`` integrates the equation with the classical Runge-Kutta rule and ends the last step exactly at the contact
angle (the step length is solved so that the error stays of 4th order). ``drop_shape_fit`` takes points of the outline in
pixels, (row, col) with the centre of a pixel at integer coordinates, fits the apex, ``b`` and ``l_c`` by Gauss-Newton on
the distances of the points to the computed outline, and reads the contact angle where the outline meets the baseline.
The surface tension follows from ``l_c`` only when gravity bends the drop: for a small drop ``l_c`` is not determined,
and the fit says so (``surface_tension_determined`` False and ``surface_tension_mn_m`` NaN) instead of returning a number.

For the industrial measurements (wettability, the preparation before bonding or coating): ``drop_contact_angles`` gives
the left and the right static angle each from its own side (tangent method), which shows a drop that is not symmetric;
``drop_baseline_detect`` finds the surface from the corners between the drop and its reflection; and every function
takes a tilted baseline (two points on it) as well as a level one.

Units: lengths in millimetres (``_mm``) or pixels (``_px``), surface tension in mN/m, density in kg/m^3, angles in
degrees (``_deg``). The contact angle is a physical angle, measured inside the liquid. ``baseline_angle_deg`` is an angle
in the image plane (counterclockwise on the screen) and is in degrees too, unlike the radians used elsewhere for the image
plane, because contact angles are read and specified in degrees in this field and the tilt of the stage is compared with
them. numpy only.
"""
from __future__ import annotations

import math
import warnings

import numpy as np

__all__ = ["drop_profile", "drop_shape_fit", "drop_contact_angles", "drop_baseline_detect"]

_G = 9.80665


def _finite(v, name, op, lo=None, hi=None, lo_open=False, hi_open=False):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number (got %r)" % (op, name, v)) from None
    if not math.isfinite(x):
        raise ValueError("%s: %s must be finite (got %r)" % (op, name, v))
    if lo is not None and (x < lo or (lo_open and x == lo)):
        raise ValueError("%s: %s must be %s %g (got %g)" % (op, name, ">" if lo_open else ">=", lo, x))
    if hi is not None and (x > hi or (hi_open and x == hi)):
        raise ValueError("%s: %s must be %s %g (got %g)" % (op, name, "<" if hi_open else "<=", hi, x))
    return x


def _rhs(x, z, phi, b, inv_lc2):
    sp = math.sin(phi)
    curv = 2.0 / b + z * inv_lc2 - (sp / x if x > 0.0 else 1.0 / b)   # on the axis sin(phi)/x -> 1/b
    return math.cos(phi), sp, curv, math.pi * x * x * sp  # the 4th is the volume above the depth z


def _rk4(y, h, b, inv_lc2):
    """One Runge-Kutta step of (x, z, phi, volume); plain floats, about ten times faster here than arrays of four."""
    x, z, phi, v = y
    q = 0.5 * h
    a1, b1, c1, d1 = _rhs(x, z, phi, b, inv_lc2)
    a2, b2, c2, d2 = _rhs(x + q * a1, z + q * b1, phi + q * c1, b, inv_lc2)
    a3, b3, c3, d3 = _rhs(x + q * a2, z + q * b2, phi + q * c2, b, inv_lc2)
    a4, b4, c4, d4 = _rhs(x + h * a3, z + h * b3, phi + h * c3, b, inv_lc2)
    w = h / 6.0
    return (x + w * (a1 + 2.0 * a2 + 2.0 * a3 + a4), z + w * (b1 + 2.0 * b2 + 2.0 * b3 + b4),
            phi + w * (c1 + 2.0 * c2 + 2.0 * c3 + c4), v + w * (d1 + 2.0 * d2 + 2.0 * d3 + d4))


def _outline(b, lc, theta, ds, max_steps=2_000_000):
    """Points (s, x, z, phi, volume) from the apex to the contact angle ``theta`` (radians), lengths in the units of ``b``."""
    inv = 0.0 if not math.isfinite(lc) else 1.0 / (lc * lc)
    y = (0.0, 0.0, 0.0, 0.0)
    out = [(0.0, 0.0, 0.0, 0.0, 0.0)]
    s = 0.0
    for _ in range(max_steps):
        nxt = _rk4(y, ds, b, inv)
        if nxt[2] >= theta:
            lo, hi = 0.0, ds                             # solve the last step length so that phi ends at theta
            for _ in range(60):
                mid = 0.5 * (lo + hi)
                if _rk4(y, mid, b, inv)[2] < theta:
                    lo = mid
                else:
                    hi = mid
            h = 0.5 * (lo + hi)
            y = _rk4(y, h, b, inv)
            s += h
            out.append((s, y[0], y[1], theta, y[3]))
            return np.array(out)
        if nxt[0] <= 0.0 and s > 0.0:
            raise ValueError("the outline turns back to the axis before reaching the contact angle")
        y = nxt
        s += ds
        out.append((s, y[0], y[1], y[2], y[3]))
    raise ValueError("the outline did not reach the contact angle in %d steps" % max_steps)


def _volume_height_base(prof):
    """Volume (integrated with the outline), height and base radius of an outline (s, x, z, phi, volume)."""
    return float(prof[-1, 4]), float(prof[-1, 2]), float(prof[-1, 1])


def drop_profile(volume_ul, contact_angle_deg, surface_tension_mn_m=72.8, delta_rho_kg_m3=997.0, g_m_s2=_G,
                 n_steps=2000):
    """体積と接触角を決めた、台の上の滴の輪郭(重力つきの Young–Laplace の式)。

    Outline of a sessile drop of a given volume and contact angle -> dict.

    The apex radius ``b`` is found by bisection so that the outline holds ``volume_ul`` (1 uL = 1 mm^3), then the outline
    is integrated from the apex to the contact angle with about ``n_steps`` Runge-Kutta steps (4th order; the last step
    ends exactly at the angle). Defaults are water on a surface in air at 20 degC (72.8 mN/m, 997 kg/m^3 less the air).

    Returns ``x_mm`` (distance from the axis), ``z_mm`` (height above the surface, 0 at the contact line), ``phi_deg``
    (tangent angle along the outline), ``apex_radius_mm``, ``capillary_length_mm``, ``bond_number`` ((b / l_c)^2),
    ``height_mm``, ``base_radius_mm``, ``volume_ul`` (of the computed outline), ``contact_angle_deg``.

    Raises ValueError for a volume, a surface tension, a density difference or a gravity that is not positive and finite,
    a contact angle outside (0, 180) degrees, or fewer than 50 steps.

    Example::

        import dropshape

        r = dropshape.drop_profile(5.0, 90.0)                    # 5 uL of water at 90 degrees
        print(round(r["height_mm"], 3), round(r["base_radius_mm"], 3))
        assert abs(r["volume_ul"] - 5.0) < 1e-9
    """
    op = "drop_profile"
    vol = _finite(volume_ul, "volume_ul", op, lo=0.0, lo_open=True)
    th = math.radians(_finite(contact_angle_deg, "contact_angle_deg", op, lo=0.0, hi=180.0, lo_open=True, hi_open=True))
    gam = _finite(surface_tension_mn_m, "surface_tension_mn_m", op, lo=0.0, lo_open=True)
    drho = _finite(delta_rho_kg_m3, "delta_rho_kg_m3", op, lo=0.0, lo_open=True)
    g = _finite(g_m_s2, "g_m_s2", op, lo=0.0, lo_open=True)
    n = int(_finite(n_steps, "n_steps", op, lo=50))
    lc = math.sqrt(gam * 1e-3 / (drho * g)) * 1e3        # mm

    def vol_of(b):
        # a wide puddle is far shorter than the arc of its apex circle: there the capillary length sizes the step
        prof = _outline(b, lc, th, min(_arc_guess(b, th), 10.0 * lc) / n)
        return _volume_height_base(prof)[0], prof

    # the volume grows with b; bracket it from the cap of the same contact angle, then a safeguarded secant in log-log
    b_cap = (3.0 * vol / (math.pi * (1 - math.cos(th)) ** 2 * (2 + math.cos(th)))) ** (1.0 / 3.0)
    lo, hi = b_cap * 0.5, b_cap
    flo, fhi = math.log(vol_of(lo)[0] / vol), math.log(vol_of(hi)[0] / vol)
    while fhi < 0.0:
        lo, flo, hi = hi, fhi, hi * 2.0
        fhi = math.log(vol_of(hi)[0] / vol)
        if hi > 1e100 * b_cap:
            raise ValueError("%s: no outline holds %g uL" % (op, vol))
    while flo > 0.0:
        hi, fhi, lo = lo, flo, lo * 0.5
        flo = math.log(vol_of(lo)[0] / vol)
    for _ in range(100):
        x0, x1 = math.log(lo), math.log(hi)
        xm = x0 - flo * (x1 - x0) / (fhi - flo)
        if not x0 < xm < x1:
            xm = 0.5 * (x0 + x1)
        fm = math.log(vol_of(math.exp(xm))[0] / vol)
        if fm < 0.0:
            lo, flo = math.exp(xm), fm
        else:
            hi, fhi = math.exp(xm), fm
        if abs(fm) < 1e-13 or hi / lo - 1.0 < 1e-13:
            break
    lo = hi = math.exp(xm)
    b = math.sqrt(lo * hi)
    v, prof = vol_of(b)
    v, h, base = _volume_height_base(prof)
    return {"x_mm": prof[:, 1].copy(), "z_mm": h - prof[:, 2], "phi_deg": np.degrees(prof[:, 3]),
            "apex_radius_mm": b, "capillary_length_mm": lc, "bond_number": (b / lc) ** 2, "height_mm": h,
            "base_radius_mm": base, "volume_ul": v, "contact_angle_deg": math.degrees(th)}


def _arc_guess(b, theta):
    """An arc length a little longer than the outline (the arc of the cap of radius b), to size the step."""
    return max(b * theta, 1e-12)


def _outline_to_depth(b, q, zmax, n_per_b=400, max_len=None):
    """Dense outline (x, z, phi) from the apex down to the depth ``zmax`` (or until phi reaches 179.9 deg), in pixels.

    ``q = 1 / l_c**2`` (0 for no gravity). The step is ``b / n_per_b``."""
    ds = b / n_per_b
    y = (0.0, 0.0, 0.0, 0.0)
    pts = [(0.0, 0.0, 0.0)]
    limit = max_len if max_len is not None else 50.0 * max(b, zmax) + 10.0
    s = 0.0
    steps = 0
    # an outline has up to about 1300 steps; a trial of the fit with a tiny b or a q far below 0 would go on for hours
    while y[1] < zmax and y[2] < math.radians(179.9) and s < limit and steps < 4000:
        steps += 1
        y = _rk4(y, ds, b, q)
        if y[0] <= 0.0:
            break
        s += ds
        pts.append((y[0], y[1], y[2]))
    return np.array(pts)


def _residuals(params, X, Z, zmax):
    """Signed distances (outward positive) of the points (|col - c0|, row - r0) to the outline of (r0, c0, b, q)."""
    r0, c0, b, q = params
    if not b > 0.0:
        return None
    prof = _outline_to_depth(b, q, zmax - r0 + 2.0)
    px = np.abs(X - c0)
    pz = Z - r0
    d2 = (px[:, None] - prof[None, :, 0]) ** 2 + (pz[:, None] - prof[None, :, 1]) ** 2
    j = np.argmin(d2, axis=1)
    fx, fz, ph = prof[j, 0], prof[j, 1], prof[j, 2]
    return (px - fx) * np.sin(ph) - (pz - fz) * np.cos(ph)


def _misfit(params, X, Z, res):
    """The largest mean residual over a twelfth of the points that follow each other round the drop."""
    order = np.argsort(np.arctan2(X - params[1], -Z))
    k = max(4, len(res) // 12)
    c = np.concatenate([[0.0], np.cumsum(res[order])])
    return float(np.max(np.abs(c[k:] - c[:-k])) / k)


def drop_shape_fit(points_rc_px, baseline, pixel_size_mm, delta_rho_kg_m3=997.0, g_m_s2=_G,
                   max_iterations=50):
    """滴の輪郭の点から、接触角と表面張力を求める(左右対称な滴の形の当てはめ)。

    Contact angle, apex radius and surface tension of a sessile drop from points of its outline in an image -> dict.

    ``points_rc_px`` (N, 2): points of the outline (row, col; the centre of a pixel at integer coordinates), from both sides
    of the drop and above the surface; the drop sits on the surface below the apex (rows grow downwards).
    ``baseline``: the row of the surface (the contact line), or two points ((row, col), (row, col)) on it for a tilted
    stage (as :func:`drop_baseline_detect` returns them); the outline is then fitted in the frame of that line, which
    assumes that gravity acts across the surface (a stage tilted with the camera). ``pixel_size_mm``: the size of a pixel
    on the drop.
    The fit (Gauss-Newton with Levenberg damping on signed point-to-outline distances) finds the apex (row, col), the apex
    radius ``b`` and ``q = 1 / l_c**2``; the contact angle is the tangent angle where the fitted outline meets the baseline.

    Returns ``contact_angle_deg`` and ``contact_angle_std_deg``, ``apex_rc_px``, ``apex_radius_mm``, ``bond_number``,
    ``capillary_length_mm`` (None when gravity does not bend the drop measurably), ``surface_tension_mn_m`` with
    ``surface_tension_interval_mn_m`` (about 95 %, from the covariance of the fit; the upper end is None when the points set
    no upper limit) and ``surface_tension_determined`` (the half-width of the interval below 25 % of the value; when False the
    value is None and ``surface_tension_why`` says why, else that is None: a small drop is a spherical cap whatever its
    surface tension), ``rms_residual_px``, ``n_points``, ``iterations``.
    ``misfit_px`` is the largest mean distance to the fitted outline over a twelfth of the points next to each other: near
    0 when only noise is left, larger when the drop has another shape.
    The uncertainties assume independent errors of the points and an exact baseline; a baseline off by a pixel is not in them.
    Warns when the points do not follow the outline of an axisymmetric drop: ``misfit_px`` above 0.1 px and 0.8 of the RMS, an
    RMS above 1 px and 2 % of the drop's height, or a Bond number clearly below 0. The angle can then be wrong by tens of
    degrees (a pinned, tilted or dirty drop): use :func:`drop_contact_angles`.

    Raises ValueError for fewer than 8 points, points that are not finite, a baseline above the apex, a pixel size or a
    density difference that is not positive, or an outline that does not reach the baseline.

    Example::

        import numpy as np
        import dropshape

        r = dropshape.drop_profile(5.0, 75.0)                    # a drop whose answer is known, 0.01 mm per pixel
        x, up = r["x_mm"] / 0.01, r["z_mm"] / 0.01
        pts = np.vstack([np.column_stack([400.0 - up, 300.0 + s * x]) for s in (1, -1)])[::20]
        f = dropshape.drop_shape_fit(pts, 400.0, 0.01)
        assert abs(f["contact_angle_deg"] - 75.0) < 0.1 and abs(f["surface_tension_mn_m"] - 72.8) < 1.0
    """
    op = "drop_shape_fit"
    P = np.asarray(points_rc_px, dtype=np.float64)
    if P.ndim != 2 or P.shape[1] != 2 or len(P) < 8:
        raise ValueError("%s: points_rc_px must be (N, 2) with N >= 8 (got shape %s)" % (op, P.shape))
    if not np.all(np.isfinite(P)):
        raise ValueError("%s: points_rc_px must be finite" % op)
    origin, u, tilt = _baseline_frame(baseline, op)
    pix = _finite(pixel_size_mm, "pixel_size_mm", op, lo=0.0, lo_open=True)
    drho = _finite(delta_rho_kg_m3, "delta_rho_kg_m3", op, lo=0.0, lo_open=True)
    g = _finite(g_m_s2, "g_m_s2", op, lo=0.0, lo_open=True)
    hgt, along = _to_baseline(P, origin, u)
    Z, X = -hgt, along                                   # rows (down) and columns in the frame of the baseline
    zb = 0.0
    keep = Z <= zb
    Z, X = Z[keep], X[keep]
    if len(Z) < 8:
        raise ValueError("%s: fewer than 8 points lie above the baseline" % op)
    r0 = float(Z.min())
    if not zb > r0:
        raise ValueError("%s: the baseline must lie below the apex" % op)
    c0 = 0.5 * float(X.min() + X.max())
    # start from the circle through the top of the drop (x^2 + (z - b)^2 = b^2 near the apex)
    top = (Z - r0) < 0.5 * (zb - r0) + 1e-9
    xs, zs = np.abs(X[top] - c0), Z[top] - r0
    b0 = float(np.sum(xs ** 2 + zs ** 2) / max(2.0 * np.sum(zs), 1e-9))
    p = np.array([r0, c0, max(b0, 1.0), 0.0])
    lam = 1e-3
    res = _residuals(p, X, Z, zb)
    cost = float(res @ res)
    steps = np.array([1e-3, 1e-3, 1e-3, 1e-7])
    it = 0
    for it in range(1, int(max_iterations) + 1):
        J = np.empty((len(res), 4))
        for k in range(4):
            h = steps[k] * (max(abs(p[k]), 1.0) if k < 3 else 1.0)
            pp, pm = p.copy(), p.copy()
            pp[k] += h
            pm[k] -= h
            rp, rm = _residuals(pp, X, Z, zb), _residuals(pm, X, Z, zb)
            J[:, k] = (rp - rm) / (2.0 * h)
        A, gvec = J.T @ J, J.T @ res
        improved = False
        for _ in range(20):
            try:
                dp = -np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), gvec)
            except np.linalg.LinAlgError:
                lam *= 10.0
                continue
            pn = p + dp
            rn = _residuals(pn, X, Z, zb)
            if rn is not None and float(rn @ rn) < cost:
                p, res, cost = pn, rn, float(rn @ rn)
                lam = max(lam / 10.0, 1e-12)
                improved = True
                break
            lam *= 10.0
        if not improved or np.all(np.abs(dp) <= 1e-10 * (np.abs(p) + 1e-6)):
            break
    n = len(res)
    dof = max(n - 4, 1)
    s2 = cost / dof
    try:
        cov = s2 * np.linalg.inv(J.T @ J)
    except np.linalg.LinAlgError:
        cov = np.full((4, 4), np.inf)
    r0, c0, b, q = (float(v) for v in p)

    def angle(params):
        prof = _outline_to_depth(params[2], params[3], zb - params[0] + 1.0)
        z = prof[:, 1]
        k = int(np.searchsorted(z, zb - params[0]))
        if k == 0 or k >= len(z):
            return float("nan")
        t = (zb - params[0] - z[k - 1]) / (z[k] - z[k - 1])
        return math.degrees(prof[k - 1, 2] + t * (prof[k, 2] - prof[k - 1, 2]))
    theta = angle(p)
    if not math.isfinite(theta):
        raise ValueError("%s: the fitted outline does not reach the baseline; is the baseline right, and are points inside "
                         "the drop (the edge of a highlight) or on the stage among the points?" % op)
    grad = np.zeros(4)
    for k in range(4):
        h = steps[k] * (max(abs(p[k]), 1.0) if k < 3 else 1.0)
        pp, pm = p.copy(), p.copy()
        pp[k] += h
        pm[k] -= h
        grad[k] = (angle(pp) - angle(pm)) / (2.0 * h)
    theta_std = float(math.sqrt(max(grad @ cov @ grad, 0.0)))
    sq = float(math.sqrt(max(cov[3, 3], 0.0)))
    # gamma = delta_rho g l_c^2 = delta_rho g pix^2 / q (q in 1/px^2); about 95 % from q +- 1.96 sigma
    rms = math.sqrt(cost / n)
    misfit = _misfit(p, X, Z, res)
    if misfit > max(0.1, 0.8 * rms) or rms > max(1.0, 0.02 * (zb - r0)) or b * b * (q + 1.96 * sq) < -0.05:
        warnings.warn("%s: the points do not follow the outline of an axisymmetric drop (off by %.2f px along a twelfth of it, "
                      "%.2f px RMS, Bond number %.3g), so the angle and the surface tension are not to be trusted. Is the "
                      "baseline right, are all points on the drop, is the stage level? drop_contact_angles needs no such "
                      "shape" % (op, misfit, rms, b * b * q), stacklevel=2)
    scale = drho * g * (pix * 1e-3) ** 2 * 1e3              # mN/m per (1/q in px^2)
    lo_q, hi_q = q - 1.96 * sq, q + 1.96 * sq
    interval = (scale / hi_q if hi_q > 0 else float("inf"), scale / lo_q if lo_q > 0 else float("inf"))
    # the promise is about the interval returned, in mN/m: it is wider than the one of q, and not symmetric
    determined = q > 0.0 and lo_q > 0.0 and 0.5 * (interval[1] - interval[0]) < 0.25 * scale / q
    gamma = scale / q if determined else None
    lc = pix / math.sqrt(q) if determined else None
    low, high = (v if math.isfinite(v) else None for v in (min(interval), max(interval)))
    why = None
    if not determined:
        limits = "nothing" if low is None else ("%.3g mN/m or more" % low if high is None else "%.3g to %.3g mN/m" % (low, high))
        why = ("gravity bends this drop too little for a surface tension (Bond number %.3g; the points say only %s). Take a larger "
               "drop, or a sharper picture" % (b * b * q, limits))
    apex = origin + c0 * u + r0 * np.array([u[1], -u[0]])   # back from the frame of the baseline to (row, col)
    return {"contact_angle_deg": theta, "contact_angle_std_deg": theta_std if math.isfinite(theta_std) else None, "apex_rc_px": (float(apex[0]), float(apex[1])),
            "baseline_angle_deg": tilt,
            "apex_radius_mm": b * pix, "bond_number": b * b * q, "capillary_length_mm": lc,
            "surface_tension_mn_m": gamma, "surface_tension_interval_mn_m": (low, high),
            "surface_tension_determined": bool(determined), "surface_tension_why": why, "rms_residual_px": float(rms), "misfit_px": misfit,
            "n_points": int(n), "iterations": int(it)}


def _baseline_frame(baseline, op):
    """(origin (row, col), unit vector along the baseline (drow, dcol), its angle in degrees) of a baseline given as a row
    or as two points ((row, col), (row, col)) on the surface."""
    if np.ndim(baseline) == 0:
        r = _finite(baseline, "baseline", op)
        return np.array([r, 0.0]), np.array([0.0, 1.0]), 0.0
    B = np.asarray(baseline, dtype=np.float64)
    if B.shape != (2, 2) or not np.all(np.isfinite(B)):
        raise ValueError("%s: baseline must be a row or two finite points ((row, col), (row, col))" % op)
    d = B[1] - B[0]
    n = math.hypot(d[0], d[1])
    if n == 0.0:
        raise ValueError("%s: the two points of the baseline are the same" % op)
    if d[1] < 0:
        d = -d
    u = d / n
    return B[0], u, math.degrees(math.atan2(-u[0], u[1]))   # counterclockwise on the screen is positive (R-C)


def _to_baseline(P, origin, u):
    """Points (row, col) -> (height above the baseline, position along it), both in pixels; up on the screen is positive."""
    d = P - origin
    along = d[:, 0] * u[0] + d[:, 1] * u[1]
    height = -(d[:, 0] * u[1] - d[:, 1] * u[0])   # the normal (-u_col, u_row) points down; height counts up
    return height, along


def drop_contact_angles(points_rc_px, baseline, fit_height_px=None, method="circle", order=2):
    """滴の左右の接触角を、それぞれの側の輪郭だけから求める(接線法)。

    Left and right contact angles from the outline near each contact point (tangent method) -> dict.

    For a drop that is not axially symmetric (a tilted stage, an uneven or contaminated surface) the two sides differ, and
    an axisymmetric fit cannot show it. Here each side is fitted on its own, on its points within ``fit_height_px`` above
    the baseline (default: a fifth of the drop's height, at least 15 px). ``method="circle"`` (default) fits a circle to
    them (it follows a side that bulges out above 90 deg) and takes its tangent where it meets the baseline;
    ``method="polynomial"`` writes the position along the baseline as a polynomial of the height (``order`` 1 to 3; above
    90 deg the band stops at 0.6 of the height of the widest point) and takes the slope at height 0. The angle is
    measured inside the liquid. Gravity bends the side away from a circle: on an exact 5 uL water drop the circle's own
    error is below 0.1 deg up to 110 deg and about 0.3 deg at 140 deg; the polynomial's is up to about 3 deg. Where the
    drop is symmetric, :func:`drop_shape_fit` is the more accurate of the two (it uses the whole outline). ``baseline`` is a row (a level surface) or two points ((row, col), (row, col)) on the surface
    (a tilted stage); the angles are then measured against that line.

    Returns ``left_deg`` and ``right_deg`` (the left side is the one with the smaller column after the baseline is turned
    level), ``mean_deg``, ``difference_deg`` (right minus left), ``left_contact_rc_px`` / ``right_contact_rc_px``, ``baseline_angle_deg``
    (counterclockwise on the screen), ``n_points_left`` / ``n_points_right`` and ``rms_residual_px``.

    Raises ValueError when a side has fewer than ``order + 3`` points in the fitted band, when the points are not finite,
    or for an order outside 1 to 3.

    Example::

        import numpy as np
        import dropshape

        t = np.radians(np.linspace(-110.0, 110.0, 400))           # a circle that meets the surface at 110 degrees
        pts = np.column_stack([300.0 - 100.0 * (np.cos(t) - np.cos(t[0])), 200.0 + 100.0 * np.sin(t)])
        c = dropshape.drop_contact_angles(pts, 300.0)
        assert abs(c["left_deg"] - 110.0) < 0.1 and abs(c["right_deg"] - 110.0) < 0.1
    """
    op = "drop_contact_angles"
    P = np.asarray(points_rc_px, dtype=np.float64)
    if P.ndim != 2 or P.shape[1] != 2 or len(P) < 8 or not np.all(np.isfinite(P)):
        raise ValueError("%s: points_rc_px must be finite (N, 2) with N >= 8" % op)
    k = int(order)
    if k not in (1, 2, 3):
        raise ValueError("%s: order must be 1, 2 or 3 (got %r)" % (op, order))
    if method not in ("circle", "polynomial"):
        raise ValueError("%s: method must be 'circle' or 'polynomial' (got %r)" % (op, method))
    origin, u, tilt = _baseline_frame(baseline, op)
    h, a = _to_baseline(P, origin, u)
    keep = h >= -1e-9
    h, a = h[keep], a[keep]
    if len(h) < 8:
        raise ValueError("%s: fewer than 8 points lie above the baseline" % op)
    top = float(h.max())
    band = _finite(fit_height_px, "fit_height_px", op, lo=0.0, lo_open=True) if fit_height_px is not None else max(0.2 * top, 15.0)
    # the middle of the drop splits the sides; the highest point would not do with a needle in the drop, on one side of it,
    # or when only the lower part of the outline is given
    axis = 0.5 * float(a.min() + a.max())
    out = {"baseline_angle_deg": tilt}
    res_all = []
    for side, sel in (("left", a < axis), ("right", a > axis)):
        # above 90 deg the side bulges out; a polynomial in the height cannot follow it past its widest point
        out_dist = np.where(sel, np.abs(a - axis), -np.inf)
        h_wide = float(h[int(np.argmax(out_dist))])
        if method == "polynomial":
            band_side = min(band, 0.6 * h_wide) if h_wide > 3.0 else band
        else:
            band_side = band
        m = sel & (h <= band_side)
        hs, as_ = h[m], a[m]
        need = k + 3 if method == "polynomial" else 6
        if len(hs) < need:
            raise ValueError("%s: the %s side has %d points within %g px of the baseline; at least %d are needed"
                             % (op, side, len(hs), band_side, need))
        if method == "polynomial":
            V = np.vander(hs, k + 1, increasing=True)
            coef, *_ = np.linalg.lstsq(V, as_, rcond=None)
            res_all.append(as_ - V @ coef)
            slope = coef[1]                             # d(along)/d(height) at the baseline
            a0 = coef[0]
        else:
            hc, ac, rad = _fit_circle(hs, as_)
            res_all.append(np.hypot(hs - hc, as_ - ac) - rad)
            if rad * rad <= hc * hc:
                raise ValueError("%s: the circle fitted to the %s side does not reach the baseline" % (op, side))
            w = math.sqrt(rad * rad - hc * hc)
            low = float(as_[int(np.argmin(hs))])         # the crossing next to the lowest points of the side
            a0 = ac + w if abs(ac + w - low) <= abs(ac - w - low) else ac - w
            slope = hc / (a0 - ac)                      # d(along)/d(height) of the circle at height 0
        outward = slope if side == "right" else -slope
        ang = math.degrees(math.atan2(1.0, -outward))
        rc = origin + a0 * u
        out[side + "_deg"] = ang
        out[side + "_contact_rc_px"] = (float(rc[0]), float(rc[1]))
        out["n_points_" + side] = int(len(hs))
    out["mean_deg"] = 0.5 * (out["left_deg"] + out["right_deg"])
    out["difference_deg"] = out["right_deg"] - out["left_deg"]
    r = np.concatenate(res_all)
    out["rms_residual_px"] = float(math.sqrt(np.mean(r * r)))
    return out


def drop_baseline_detect(outline_rc_px, min_turn_deg=20.0):
    """滴と台への映り込みを合わせた輪郭の 2 つの角から、台の線(基準線)を見つける。

    The baseline of a sessile drop from the closed outline of the drop and its mirror image in the surface -> dict.

    On a shiny or flat surface the camera sees the drop and its reflection, and their joint outline has a sharp corner
    at each contact point. ``outline_rc_px`` is that outline as an ordered closed curve (row, col), as a contour
    tracer returns it. The two corners with the largest turn (each above ``min_turn_deg``, one on each side of the
    outline's centre column; outwards below 90 deg, inwards above) are the contact points. Near 90 deg the outline turns
    by 2 |90 - theta| there and the corner fades: then pass the baseline yourself; the line through them is the baseline, level or tilted. The corner
    is refined to the crossing of straight lines fitted to the outline just above and just below it.

    Returns ``baseline_rc_px`` (the two contact points, left first, usable as ``baseline`` in :func:`drop_contact_angles`
    and :func:`drop_shape_fit`), ``baseline_angle_deg`` (counterclockwise on the screen), ``turn_deg`` (the two
    corners) and ``margin_deg`` (by how much the weaker corner turns more than ``min_turn_deg``). Raises ValueError for fewer than 20 points, points that are not finite, an open curve
    (an outline that runs on along a dark stage), or when a side has no corner that
    turns by ``min_turn_deg``.

    Example::

        import numpy as np
        import dropshape

        t = np.radians(np.linspace(-60.0, 60.0, 200))              # a cap at 60 degrees and its mirror image in row 300
        up = 100.0 * (np.cos(t) - 0.5)
        col = 200.0 + 100.0 * np.sin(t)
        ring = np.vstack([np.column_stack([300.0 - up, col]), np.column_stack([300.0 + up, col])[::-1]])
        b = dropshape.drop_baseline_detect(ring)
        assert abs(b["baseline_rc_px"][0][0] - 300.0) < 0.5 and abs(b["baseline_angle_deg"]) < 0.1
    """
    op = "drop_baseline_detect"
    P = np.asarray(outline_rc_px, dtype=np.float64)
    if P.ndim != 2 or P.shape[1] != 2 or len(P) < 20 or not np.all(np.isfinite(P)):
        raise ValueError("%s: outline_rc_px must be a finite ordered closed curve (N, 2) with N >= 20" % op)
    n = len(P)
    seg = np.hypot(*np.diff(np.vstack([P, P[:1]]), axis=0).T)
    if seg[-1] > max(5.0 * float(np.median(seg)), 0.02 * float(seg.sum())):
        raise ValueError("%s: the outline is open (its ends are %.1f px apart); a stage as dark as the drop joins it, and the "
                         "outline runs on along the stage. Take a level between the drop and the stage, or pass the baseline "
                         "yourself" % (op, float(seg[-1])))
    reach = max(4.0, 0.015 * float(seg.sum()))         # look 1.5 % of the outline (at least 4 px) back and forth
    step = max(3, int(round(reach / max(float(np.median(seg)), 1e-9))))
    step = min(step, n // 6)
    prev = P - np.roll(P, step, axis=0)
    nxt = np.roll(P, -step, axis=0) - P
    ang_prev = np.arctan2(prev[:, 0], prev[:, 1])
    ang_next = np.arctan2(nxt[:, 0], nxt[:, 1])
    turn = np.degrees((ang_next - ang_prev + np.pi) % (2.0 * np.pi) - np.pi)
    # below 90 deg the corner points outwards (a lens edge), above 90 deg inwards: take the size of the turn
    inward = np.abs(turn)
    cx = float(np.mean(P[:, 1]))
    picks = []
    for side in (P[:, 1] < cx, P[:, 1] >= cx):
        idx = np.nonzero(side)[0]
        if len(idx) == 0:
            raise ValueError("%s: the outline has no points on one side of its centre" % op)
        j = int(idx[np.argmax(inward[idx])])
        if inward[j] < min_turn_deg:
            raise ValueError("%s: no corner on one side turns by %g deg or more (largest %.1f deg); is the reflection in "
                             "the outline?" % (op, min_turn_deg, float(inward[j])))
        # refine: cross the lines fitted to the 2..step+2 points before and after the corner
        before = P[[(j - t) % n for t in range(2, step + 3)]]
        after = P[[(j + t) % n for t in range(2, step + 3)]]
        c = _cross_lines(before, after)
        picks.append((c if c is not None else P[j], float(inward[j])))
    picks.sort(key=lambda t: t[0][1])
    (pl, tl), (pr, tr) = picks
    d = pr - pl
    return {"baseline_rc_px": ((float(pl[0]), float(pl[1])), (float(pr[0]), float(pr[1]))),
            "baseline_angle_deg": math.degrees(math.atan2(-d[0], d[1])), "turn_deg": (tl, tr),
            "margin_deg": min(tl, tr) - float(min_turn_deg)}


def _fit_circle(h, a):
    """Circle (centre h, centre a, radius) through the points by least squares on the distances, started from Kasa's fit."""
    A = np.column_stack([h, a, np.ones_like(h)])
    sol, *_ = np.linalg.lstsq(A, h * h + a * a, rcond=None)
    hc, ac = 0.5 * sol[0], 0.5 * sol[1]
    r = math.sqrt(max(sol[2] + hc * hc + ac * ac, 1e-12))
    p = np.array([hc, ac, r])
    for _ in range(50):
        dh, da = h - p[0], a - p[1]
        d = np.hypot(dh, da)
        d = np.where(d > 0, d, 1e-12)
        res = d - p[2]
        J = np.column_stack([-dh / d, -da / d, -np.ones_like(d)])
        step, *_ = np.linalg.lstsq(J, -res, rcond=None)
        p = p + step
        if np.all(np.abs(step) < 1e-12 * (1.0 + np.abs(p))):
            break
    return float(p[0]), float(p[1]), float(abs(p[2]))


def _cross_lines(A, B):
    """Crossing of the total-least-squares lines through the points A and B, or None when they are parallel."""
    def line(Q):
        c = Q.mean(axis=0)
        _, _, vt = np.linalg.svd(Q - c, full_matrices=False)
        return c, vt[0]
    ca, da = line(A)
    cb, db = line(B)
    M = np.column_stack([da, -db])
    if abs(np.linalg.det(M)) < 1e-9:
        return None
    t = np.linalg.solve(M, cb - ca)
    return ca + t[0] * da
