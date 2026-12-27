# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""電線・ホース・ひも・細い棒の形 / Shapes of cables, hoses, strings and thin rods.

A rod is a line of points that each carry a position and a direction (Simo-Reissner rod): it can bend, twist, stretch and
shear, with rotations of any size.  Two-point elements, one integration point: no locking, second order in the element length.
The turn between neighbours is measured along the shortest rotation, so a rigid motion gives no strain
(Crisfield and Jelenic, Proc. R. Soc. A 455, 1999).

The answer is a minimum of the energy, found by Newton's method with a banded Cholesky factorization: a shape that would jump
away (a buckled column, a cable that snaps into a loop) is left on the way and never returned as the answer.

Units: mm, N, MPa, grams per metre.
"""
from __future__ import annotations

import numpy as np

__all__ = ["cable_properties", "cable_shape"]

_G = 9806.65                    # mm/s2


def _number(value, name, low=0.0, strict=True):
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not np.isfinite(v) or v < low or (strict and v == low):
        raise ValueError(f"{name} must be {'above' if strict else 'at least'} {low:g}, got {v:g}")
    return v


def _triple(value, name):
    v = np.asarray(value, float)
    if v.shape != (3,) or not np.isfinite(v).all():
        raise ValueError(f"{name} must be 3 finite numbers")
    return v


def cable_properties(*, source, diameter_mm, inner_diameter_mm=0.0, young_mpa=None, poisson=0.4, bend_nmm2=None, twist_nmm2=None,
                     axial_n=None, mass_g_per_m, min_bend_radius_mm=None) -> dict:
    """The numbers of a cable, hose or rod, with where they come from.

    Args:
        source: where the numbers come from (data sheet, own test).  Required.
        diameter_mm: outer diameter; ``inner_diameter_mm`` above 0 for a hose.
        young_mpa: Young's modulus of a solid rod or a hose of one material; bending, twist and axial stiffness follow from it.
        poisson: only for the twist and shear stiffness from ``young_mpa``.
        bend_nmm2: measured bending stiffness E I in N mm2.  Use it for stranded cables: their wires slide, and E times I of the
            full section is far too stiff.  ``twist_nmm2`` (default: the same as ``bend_nmm2``) and ``axial_n`` (default: that of a solid rod with
            this bending stiffness and diameter) go with it.
        mass_g_per_m: mass per length.  0 leaves the weight out.
        min_bend_radius_mm: the smallest radius that the maker allows; ``cable_shape`` then says whether it is kept.
    """
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source is required: say where the numbers come from")
    d, di = _number(diameter_mm, "diameter_mm"), _number(inner_diameter_mm, "inner_diameter_mm", strict=False)
    if di >= d:
        raise ValueError("inner_diameter_mm must be less than diameter_mm")
    if (young_mpa is None) == (bend_nmm2 is None):
        raise ValueError("give either young_mpa (one material) or bend_nmm2 (measured, for stranded cables)")
    nu = _number(poisson, "poisson", strict=False)
    if nu > 0.5:
        raise ValueError("poisson must be 0 to 0.5")
    area, second = np.pi / 4 * (d ** 2 - di ** 2), np.pi / 64 * (d ** 4 - di ** 4)
    if young_mpa is not None:
        if twist_nmm2 is not None or axial_n is not None:
            raise ValueError("twist_nmm2 and axial_n go with bend_nmm2, not with young_mpa")
        E = _number(young_mpa, "young_mpa")
        if E > 1.5e6:
            raise ValueError(f"young_mpa={E:g} is stiffer than diamond; was it given in Pa? 1 MPa = 1e6 Pa")
        B, C, A = E * second, E / (1 + nu) * second, E * area
    else:
        B = _number(bend_nmm2, "bend_nmm2")
        C = B if twist_nmm2 is None else _number(twist_nmm2, "twist_nmm2")
        A = B * area / second if axial_n is None else _number(axial_n, "axial_n")
    return {"diameter_mm": d, "inner_diameter_mm": di, "bend_nmm2": B, "twist_nmm2": C, "axial_n": A, "shear_n": A / (2 * (1 + nu)) * 0.9,
            "mass_g_per_m": _number(mass_g_per_m, "mass_g_per_m", strict=False),
            "min_bend_radius_mm": None if min_bend_radius_mm is None else _number(min_bend_radius_mm, "min_bend_radius_mm"), "source": source.strip()}


# --- second-order forward derivatives, one row per element, 12 unknowns (position and turn of both ends) -------------------
class _D:
    __slots__ = ("v", "g", "h")

    def __init__(self, v, g, h):
        self.v, self.g, self.h = v, g, h

    def __add__(self, o):
        return _D(self.v + o.v, self.g + o.g, self.h + o.h) if isinstance(o, _D) else _D(self.v + o, self.g, self.h)

    def __sub__(self, o):
        return _D(self.v - o.v, self.g - o.g, self.h - o.h) if isinstance(o, _D) else _D(self.v - o, self.g, self.h)

    def __mul__(self, o):
        if not isinstance(o, _D):
            o = np.asarray(o, float)
            return _D(self.v * o, self.g * o[..., None], self.h * o[..., None, None])
        x = self.g[:, :, None] * o.g[:, None, :]
        return _D(self.v * o.v, self.v[:, None] * o.g + o.v[:, None] * self.g,
                  self.v[:, None, None] * o.h + o.v[:, None, None] * self.h + x + x.transpose(0, 2, 1))

    def of(self, f, f1, f2):
        return _D(f, f1[:, None] * self.g, f1[:, None, None] * self.h + f2[:, None, None] * self.g[:, :, None] * self.g[:, None, :])


def _qmul(a, b):
    return [a[0] * b[0] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3],
            a[0] * b[1] + a[1] * b[0] + a[2] * b[3] - a[3] * b[2],
            a[0] * b[2] - a[1] * b[3] + a[2] * b[0] + a[3] * b[1],
            a[0] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[0]]


def _angle_factor(w):
    """f(w) = 2 acos(w) / sqrt(1 - w^2) and two derivatives: rotation vector = f(w) * vector part."""
    u = 1.0 - w
    c, n = [1.0], 1
    while n < 16:
        c.append(c[-1] * n / (2 * n + 1))
        n += 1
    c = 2 * np.array(c)
    p = np.polynomial.polynomial
    near = u < 0.05
    f, f1, f2 = p.polyval(u, c), -p.polyval(u, p.polyder(c)), p.polyval(u, p.polyder(c, 2))
    if not near.all():
        x = np.clip(w, -0.999999, 0.96)
        s2 = 1 - x * x
        g = 2 * np.arccos(x) / np.sqrt(s2)
        g1 = (x * g - 2) / s2
        f, f1, f2 = np.where(near, f, g), np.where(near, f1, g1), np.where(near, f2, (g + 3 * x * g1) / s2)
    return f, f1, f2


def _strains(x, q, h):
    """Stretch/shear (3) and curvature/twist (3) of every element as second-order numbers."""
    E = len(h)
    zero = np.zeros((E, 12, 12))

    def unknown(k):
        g = np.zeros((E, 12))
        g[:, k] = 1.0
        return _D(np.zeros(E), g, zero)

    def turned(Q, k):                                      # Q exp(theta), exact to second order at theta = 0
        th = [unknown(k + i) for i in range(3)]
        w = (th[0] * th[0] + th[1] * th[1] + th[2] * th[2]) * (-0.125) + 1.0
        r = [w] + [t * 0.5 for t in th]
        c = [Q[:, i] for i in range(4)]
        m = [[c[0], -c[1], -c[2], -c[3]], [c[1], c[0], -c[3], c[2]], [c[2], c[3], c[0], -c[1]], [c[3], -c[2], c[1], c[0]]]
        return [r[0] * a[0] + r[1] * a[1] + r[2] * a[2] + r[3] * a[3] for a in m]

    q1 = turned(q[:-1], 3)
    s = np.sign((q[:-1] * q[1:]).sum(axis=1))
    q2 = turned(q[1:] * np.where(s == 0, 1, s)[:, None], 9)
    rel = _qmul([q1[0], q1[1] * -1.0, q1[2] * -1.0, q1[3] * -1.0], q2)
    fac = rel[0].of(*_angle_factor(rel[0].v))
    bend = [fac * rel[i] * (1 / h) for i in (1, 2, 3)]
    mid = [a + b for a, b in zip(q1, q2)]
    n2 = rel[0] * 2.0 + 2.0
    inv = n2.of(1 / n2.v, -1 / n2.v ** 2, 2 / n2.v ** 3)
    e = [(unknown(6 + i) - unknown(i) + (x[1:, i] - x[:-1, i])) * (1 / h) for i in range(3)]
    a, b, c, d = mid
    two = 2.0
    aa, bb, cc, dd = a * a, b * b, c * c, d * d
    R1 = [aa + bb - cc - dd, (b * c + a * d) * two, (b * d - a * c) * two]            # first director in space
    R2 = [(b * c - a * d) * two, aa - bb + cc - dd, (c * d + a * b) * two]
    R3 = [(b * d + a * c) * two, (c * d - a * b) * two, aa - bb - cc + dd]
    st = [(r[0] * e[0] + r[1] * e[1] + r[2] * e[2]) * inv for r in (R1, R2, R3)]
    return [st[0], st[1], st[2] - 1.0], bend


def _rot(q):
    a, b, c, d = np.moveaxis(np.asarray(q, float), -1, 0)
    return np.stack([np.stack([a * a + b * b - c * c - d * d, 2 * (b * c - a * d), 2 * (b * d + a * c)], -1),
                     np.stack([2 * (b * c + a * d), a * a - b * b + c * c - d * d, 2 * (c * d - a * b)], -1),
                     np.stack([2 * (b * d - a * c), 2 * (c * d + a * b), a * a - b * b - c * c + d * d], -1)], -2)


def _qexp(v):
    v = np.asarray(v, float)
    t = np.linalg.norm(v, axis=-1, keepdims=True)
    return np.concatenate([np.cos(t / 2), 0.5 * np.sinc(t / (2 * np.pi)) * v], axis=-1)


def _qlog(q):
    q = np.where(q[..., :1] < 0, -q, q)
    s = np.linalg.norm(q[..., 1:], axis=-1, keepdims=True)
    f = np.where(s > 1e-12, 2 * np.arctan2(s, q[..., :1]) / np.maximum(s, 1e-300), 2.0)
    return f * q[..., 1:]


def _qm(a, b):
    a, b = np.broadcast_arrays(a, b)
    return np.stack(_qmul(list(np.moveaxis(a, -1, 0)), list(np.moveaxis(b, -1, 0))), -1)


def _conj(q):
    return q * np.array([1.0, -1, -1, -1])


def _shortest(a, b, hint):
    """The shortest rotation from direction a to b as a quaternion; for opposite directions it turns in the plane of ``hint``."""
    w = 1.0 + a @ b
    if w > 1e-9:
        q = np.r_[w, np.cross(a, b)]
        return q / np.linalg.norm(q)
    n = np.cross(a, hint)
    if np.linalg.norm(n) < 1e-9 * max(np.linalg.norm(hint), 1e-300):
        n = np.cross(a, np.eye(3)[np.argmin(np.abs(a))])
    return np.r_[0.0, n / np.linalg.norm(n)]


class _Rod:
    """Energy of the rod and its minimum for given holds."""

    def __init__(self, cable, h, load, natural=None):
        self.c, self.h, self.load = cable, h, load          # load (n, 3): dead forces on the points
        self.n, self.L = len(h) + 1, h.sum()
        self.k0 = np.zeros((len(h), 3)) if natural is None else natural
        self.unit = np.tile(np.r_[np.full(3, cable["bend_nmm2"] / self.L ** 3), np.full(3, cable["bend_nmm2"] / self.L)], self.n)

    def stiff(self, soft=1.0):
        c = self.c
        return np.array([c["shear_n"] * soft, c["shear_n"] * soft, c["axial_n"] * soft]), np.array([c["bend_nmm2"], c["bend_nmm2"], c["twist_nmm2"]])

    def energy(self, x, q, soft, matrix=True):
        A, B = self.stiff(soft)
        if not matrix:
            e, k = self.plain(x, q)
            return 0.5 * (self.h[:, None] * (A * e * e + B * (k - self.k0) ** 2)).sum() - (self.load * x).sum()
        st, be = _strains(x, q, self.h)
        G, H, W = np.zeros((self.n - 1, 12)), np.zeros((self.n - 1, 12, 12)), 0.0
        for s, k, z in [(s, A[i], 0.0) for i, s in enumerate(st)] + [(s, B[i], self.k0[:, i]) for i, s in enumerate(be)]:
            v, w = s.v - z, self.h * k
            W += 0.5 * (w * v * v).sum()
            G += (w * v)[:, None] * s.g
            H += w[:, None, None] * (s.g[:, :, None] * s.g[:, None, :]) + (w * v)[:, None, None] * s.h
        g = np.zeros((self.n, 6))
        g[:-1] += G[:, :6]
        g[1:] += G[:, 6:]
        self.inner = g.copy()
        g[:, :3] -= self.load
        ab = np.zeros((12, 6 * self.n))
        at = 6 * np.arange(self.n - 1)
        for a in range(12):
            for b in range(a, 12):
                ab[11 + a - b, at + b] += H[:, a, b]
        return W - (self.load * x).sum(), g.ravel(), ab

    def plain(self, x, q):
        s = np.sign((q[:-1] * q[1:]).sum(axis=1))
        q2 = q[1:] * np.where(s == 0, 1, s)[:, None]
        k = _qlog(_qm(_conj(q[:-1]), q2)) / self.h[:, None]
        m = q[:-1] + q2
        m /= np.linalg.norm(m, axis=1, keepdims=True)
        e = np.einsum("nji,nj->ni", _rot(m), np.diff(x, axis=0) / self.h[:, None])
        return e - np.array([0, 0, 1.0]), k

    def factor(self, ab, held, shift):
        from scipy.linalg import LinAlgError, cholesky_banded
        m = ab.copy()
        m[11] += shift * self.unit
        k = np.flatnonzero(held)
        for d in range(1, 12):                             # held unknowns: unit row and column
            c = k[k >= d]
            m[11 - d, c] = 0
            c = k[k + d < m.shape[1]]
            m[11 - d, c + d] = 0
        m[11, k] = self.unit[k]
        s = 1 / np.sqrt(np.maximum(np.abs(m[11]), 1e-300))
        for d in range(12):
            m[11 - d, d:] *= s[d:] * s[: m.shape[1] - d]
        try:
            return cholesky_banded(m, check_finite=False), s, m
        except LinAlgError:
            return None, s, m

    def minimum(self, x, q, held, soft=1.0, tol=1e-10, max_iter=200):
        """Go down to a minimum of the energy with the held unknowns fixed."""
        from scipy.linalg import cho_solve_banded, eig_banded
        shift = 0.0
        # rounding of the positions times the stiffness along the cable: no residual can be smaller
        floor = 100 * np.finfo(float).eps * self.c["axial_n"] * soft * self.L ** 2 / self.c["bend_nmm2"] * max(np.abs(x).max(), self.L) / self.h.min()
        for it in range(max_iter):
            W, g, ab = self.energy(x, q, soft)
            g = np.where(held, 0.0, g)
            # forces are compared with the largest inner force or with bending force B/L^2, whichever is larger
            res = np.abs(g / (self.unit * np.tile(np.r_[np.full(3, self.L), np.ones(3)], self.n))).max()
            big = max(1.0, np.abs(self.inner[:, :3]).max() / (self.c["bend_nmm2"] / self.L ** 2))
            done = res <= tol * big + floor
            c, s, m = self.factor(ab, held, 0.0 if done else shift)
            if done:
                w, v = (np.ones(1), None) if c is not None else eig_banded(m, select="i", select_range=(0, 0), check_finite=False)
                if w[0] > -1e-9:                           # a minimum, or neutral: a ring held at one place swings without force
                    if c is not None:                      # one more step costs little and takes the rest of the error
                        d = -s * cho_solve_banded((c, False), s * g, check_finite=False)
                        X, Q = self.moved(x, q, d)
                        if np.abs(d.reshape(-1, 6)[:, 3:]).max() < 1e-3:
                            return X, Q, it
                    return x, q, it
                # a saddle: leave it along the softest way
                d = s * v[:, 0]
                d *= np.sign(d[np.argmax(np.abs(d))]) * 0.02 / max(np.abs(d.reshape(-1, 6)[:, 3:]).max(), np.abs(d.reshape(-1, 6)[:, :3]).max() / self.L)
                x, q = self.moved(x, q, d)
                shift = 1.0
                continue
            while c is None:
                shift = max(4 * shift, 1.0)
                c, s, m = self.factor(ab, held, shift)
            d = -s * cho_solve_banded((c, False), s * g, check_finite=False)
            D = d.reshape(-1, 6)
            size = max(np.abs(D[:, 3:]).max() / 0.5, np.abs(D[:, :3]).max() / (0.2 * self.L), 1.0)
            t, slope, ok = 1.0 / size, g @ d, False
            for _ in range(12):
                X, Q = self.moved(x, q, t * d)
                new = self.energy(X, Q, soft, False)
                if new <= W + 1e-4 * t * slope + 1e-12 * abs(W) or (abs(t * slope) < 1e-9 * max(abs(W), self.c["bend_nmm2"] / self.L)):
                    ok = True
                    break
                t *= 0.5
            if not ok:
                shift = max(10 * shift, 1.0)
                continue
            x, q = X, Q
            shift = shift / 8 if t == 1.0 else shift
            shift = 0.0 if shift < 1e-3 else shift
        raise ValueError("no equilibrium found: the search for the resting shape did not settle")

    def moved(self, x, q, d):
        D = d.reshape(-1, 6)
        Q = _qm(q, _qexp(D[:, 3:]))
        return x + D[:, :3], Q / np.linalg.norm(Q, axis=1, keepdims=True)


def cable_shape(cable, length_mm, holds, *, gravity=(0.0, 0.0, -1.0), forces=(), natural_radius_mm=None, natural_axis=(1.0, 0.0, 0.0),
                guess_mm=None, elements=80, steps=20) -> dict:
    """The resting shape of a cable, hose or rod that is held at some places.

    Args:
        cable: result of :func:`cable_properties`.
        length_mm: length between the first and the last point, without load.
        holds: a list of ``{"at_mm": s, "point_mm": (x, y, z), "direction": (x, y, z), "twist_deg": a}``; ``s`` is the distance along the cable from its
            start.  Without ``direction`` the cable can turn there like in an eye; without ``point_mm`` only the direction is held.
            With ``direction`` the cable is gripped.  ``twist_deg`` turns the grip about the cable, measured from the first grip carried over
            the shortest way; without it the cable may spin in that grip (the first grip always holds the spin).
        gravity: direction of gravity, ``None`` for none.
        forces: a list of ``{"at_mm": s, "force_n": (x, y, z)}``, for example a weight or a connector.
        natural_radius_mm: the cable is curved with this radius when nothing holds it (from the drum); ``natural_axis`` is the axis of that curve in the
            first grip's own frame (third axis = along the cable).
        guess_mm: points of a rough shape (M, 3) from start to end.  A long loose cable can rest in several shapes; this picks the one nearby.
        elements: pieces of the first pass; the second pass has twice as many, and the difference gives the error estimate.
        steps: steps in which the holds go to their places.

    Returns:
        ``points_mm (N,3)``, ``along_mm`` (distance from the start), ``directions (N,3)``, ``bend_radius_mm`` (N, infinite where straight),
        ``min_bend_radius_mm`` with ``min_bend_radius_at_mm`` and ``radius_kept`` (``None`` without a limit in ``cable``), ``max_bend_moment_nmm``,
        ``tension_n`` (one per piece, negative = pushed), ``twist_deg`` (total turn about itself), ``sag_mm`` (largest distance below the line from first to last point, along
        gravity), ``slack_mm`` (length minus the distance between the ends), ``hold_force_n`` and ``hold_moment_nmm`` (what every hold does to the cable),
        ``force_imbalance_n``, ``shape_error_mm`` and ``min_radius_error_mm`` (estimates from the two passes), ``energy_nmm``, ``stable`` (always true: other
        shapes are left on the way).

    Raises:
        ValueError: nothing holds the cable, a hold outside it, the holds are further apart than the cable is long, or no resting shape is found.
    """
    if not isinstance(cable, dict) or "bend_nmm2" not in cable or "axial_n" not in cable:
        raise ValueError("cable must be the result of cable_properties")
    L = _number(length_mm, "length_mm")
    if isinstance(elements, bool) or int(elements) != elements or not 4 <= elements <= 2000:
        raise ValueError("elements must be a whole number from 4 to 2000")
    steps = max(int(steps), 1)
    H = _read_holds(holds, L)
    F = []
    for k, f in enumerate(forces):
        if not isinstance(f, dict) or set(f) != {"at_mm", "force_n"}:
            raise ValueError(f"forces[{k}] must be a table with at_mm and force_n")
        F.append((_place(f["at_mm"], L, f"forces[{k}]"), _triple(f["force_n"], f"forces[{k}]: force_n")))
    g = np.zeros(3)
    if gravity is not None:
        g = _triple(gravity, "gravity")
        if np.linalg.norm(g) == 0:
            raise ValueError("gravity must be a direction, or None for no gravity")
        g = g / np.linalg.norm(g)
    line = None
    if guess_mm is not None:
        line = np.asarray(guess_mm, float)
        if line.ndim != 2 or line.shape[1] != 3 or len(line) < 2 or not np.isfinite(line).all():
            raise ValueError("guess_mm must be at least 2 points (M, 3)")
    curve = np.zeros(3)
    if natural_radius_mm is not None:
        a = _triple(natural_axis, "natural_axis")
        curve = a / max(np.linalg.norm(a), 1e-300) / _number(natural_radius_mm, "natural_radius_mm")

    marks = sorted({0.0, L} | {h["s"] for h in H} | {s for s, _ in F})
    marks = [m for i, m in enumerate(marks) if i == 0 or m - marks[i - 1] > 1e-9 * L]
    grid = np.concatenate([np.linspace(a, b, max(int(round(elements * (b - a) / L)), 2) + 1)[:-1] for a, b in zip(marks[:-1], marks[1:])] + [[L]])
    first = _solve(cable, grid, H, F, g, curve, line, steps, None)
    fine = np.sort(np.r_[grid, 0.5 * (grid[1:] + grid[:-1])])
    second = _solve(cable, fine, H, F, g, curve, line, steps, first)
    out, coarse = _report(cable, fine, H, F, g, *second), _report(cable, grid, H, F, g, *first)
    out["shape_error_mm"] = float(np.linalg.norm(out["points_mm"][::2] - coarse["points_mm"], axis=1).max() / 3)
    a, b = out["min_bend_radius_mm"], coarse["min_bend_radius_mm"]
    out["min_radius_error_mm"] = float(abs(a - b) / 3) if np.isfinite(a) and np.isfinite(b) else 0.0
    out["elements"], out["source"] = len(fine) - 1, cable["source"]
    return out


def _place(s, L, what):
    v = _number(s, f"{what}: at_mm", strict=False)
    if v > L * (1 + 1e-9):
        raise ValueError(f"{what}: at_mm={v:g} lies beyond the end of the cable ({L:g} mm)")
    return min(v, L)


def _read_holds(holds, L):
    H = []
    for k, h in enumerate(holds):
        if not isinstance(h, dict) or "at_mm" not in h or set(h) - {"at_mm", "point_mm", "direction", "twist_deg"}:
            raise ValueError(f"holds[{k}] must be a table with at_mm and point_mm, direction, twist_deg")
        p, d = h.get("point_mm"), h.get("direction")
        if p is None and d is None:
            raise ValueError(f"holds[{k}] holds nothing: give point_mm, direction or both")
        if d is not None:
            d = _triple(d, f"holds[{k}]: direction")
            if np.linalg.norm(d) == 0:
                raise ValueError(f"holds[{k}]: direction must not be zero")
            d = d / np.linalg.norm(d)
        if h.get("twist_deg") is not None and d is None:
            raise ValueError(f"holds[{k}]: twist_deg needs a direction")
        H.append({"s": _place(h["at_mm"], L, f"holds[{k}]"), "p": None if p is None else _triple(p, f"holds[{k}]: point_mm"), "d": d,
                  "twist": None if h.get("twist_deg") is None else np.radians(float(h["twist_deg"]))})
    if not any(h["p"] is not None for h in H):
        raise ValueError("nothing holds the cable: at least one hold needs point_mm")
    H.sort(key=lambda h: h["s"])
    P = [h for h in H if h["p"] is not None]
    for a, b in zip(P[:-1], P[1:]):
        gap, own = np.linalg.norm(b["p"] - a["p"]), b["s"] - a["s"]
        if own <= 1e-9 * L:
            raise ValueError("two holds sit at the same place of the cable")
        if gap > own * 1.02:
            raise ValueError(f"the holds at {a['s']:g} and {b['s']:g} mm are {gap:.4g} mm apart, but the cable between them is only {own:.4g} mm long")
    if len(P) == 1 and all(h["d"] is None for h in H):
        H[H.index(P[0])]["swing"] = True                   # hangs from one eye: gravity decides
    return H


def _solve(cable, grid, H, F, g, curve, line, steps, before):
    h, n = np.diff(grid), len(grid)
    load = np.zeros((n, 3))
    w = cable["mass_g_per_m"] * 1e-6 * _G * 1e-3           # g/m -> kg/mm; kg mm/s2 -> N : N per mm
    load[:-1] += 0.5 * w * h[:, None] * g
    load[1:] += 0.5 * w * h[:, None] * g
    for s, f in F:
        load[np.argmin(np.abs(grid - s))] += f
    rod = _Rod(cable, h, load, np.tile(curve, (n - 1, 1)))
    idx = [int(np.argmin(np.abs(grid - k["s"]))) for k in H]
    grips = [k for k in H if k["d"] is not None]
    anchor = next(k for k in H if k["p"] is not None)
    last = [k for k in H if k["p"] is not None][-1]
    if grips:
        d0 = grips[0]["d"]
    else:
        d0 = last["p"] - anchor["p"] if last is not anchor else g
        d0 = d0 / np.linalg.norm(d0) if np.linalg.norm(d0) > 0 else np.array([1.0, 0, 0])
    q0 = _shortest(np.array([0, 0, 1.0]), d0, np.array([1.0, 0, 0]))
    held = np.zeros((n, 6), bool)
    goal = []
    for k, i in zip(H, idx):
        if k["p"] is not None:
            held[i, :3] = True
        if k["d"] is not None:
            held[i, 3:5] = True
            hint = k["p"] - grips[0]["p"] if k["p"] is not None and grips[0]["p"] is not None else np.array([0, 0, 1.0])
            q = _qm(_shortest(d0, k["d"], hint), q0)
            if k is grips[0] or k["twist"] is not None:
                held[i, 5] = True
            goal.append((i, k["p"], _qm(q, _qexp(np.array([0, 0, k["twist"] or 0.0]))), k["twist"] or 0.0))
        else:
            goal.append((i, k["p"], None, 0.0))
    if not grips:
        held[idx[H.index(anchor)], 5] = True               # the spin of a cable in eyes only is of no interest
    held = held.ravel()

    if before is not None:                                 # finer pass: start from the coarse answer
        x, q = np.zeros((n, 3)), np.zeros((n, 4))
        x[::2], q[::2] = before[0], before[1]
        a, b = before[1][:-1], before[1][1:]
        b = b * np.where((a * b).sum(axis=1) < 0, -1, 1)[:, None]
        m = a + b
        q[1::2] = m / np.linalg.norm(m, axis=1, keepdims=True)
        x[1::2] = 0.5 * (before[0][:-1] + before[0][1:])
        x, q, _ = rod.minimum(x, q, held)
        return x, q, rod, idx
    softs = _softening(cable, rod.L, np.linalg.norm(load, axis=1).sum())
    if line is not None:
        x, q = _along(line, grid, q0)
        for i, p, Q, _ in goal:
            if p is not None:
                x[i] = p
            if Q is not None:
                q[i] = Q
        for soft in softs:
            x, q, _ = rod.minimum(x, q, held, soft)
        return x, q, rod, idx
    # start straight through the anchor, then carry the holds to their places
    x = anchor["p"] + (grid - anchor["s"])[:, None] * d0
    q = np.tile(q0, (n, 1))
    begin = [(x[i].copy(), q[i].copy()) for i, *_ in goal]
    x, q, _ = rod.minimum(x, q, held, softs[0])
    begin = [(x[i].copy(), q[i].copy()) for i, *_ in goal]
    turn = []
    for (i, p, Q, tw), (_, qb) in zip(goal, begin):
        if Q is None:
            turn.append(None)
        else:
            plain = _qm(Q, _qexp(np.array([0, 0, -tw])))
            turn.append((_qlog(_qm(plain, _conj(qb))), tw))
    move = any((p is not None and np.linalg.norm(p - b[0]) > 1e-12 * rod.L) or (t is not None and (np.linalg.norm(t[0]) > 1e-12 or t[1])) for (i, p, Q, _), b, t in zip(goal, begin, turn))
    for k in range(1, steps + 1) if move else []:
        t = k / steps
        dx, dr, at = [], [], []
        for (i, p, Q, tw), (xb, qb), r in zip(goal, begin, turn):
            at.append(grid[i])
            dx.append(xb + t * (p - xb) - x[i] if p is not None else np.full(3, np.nan))
            if r is None:
                dr.append(np.full(3, np.nan))
            else:
                want = _qm(_qm(_qexp(t * r[0]), qb), _qexp(np.array([0, 0, t * r[1]])))
                dr.append(_qlog(_qm(want, _conj(q[i]))))
        x, q = x + _spread(grid, at, dx), _qm(_qexp(_spread(grid, at, dr)), q)
        x, q, _ = rod.minimum(x, q, held, softs[0], tol=1e-7 if k < steps else 1e-9)
    for soft in softs[1:]:
        x, q, _ = rod.minimum(x, q, held, soft)
    return x, q, rod, idx


def _softening(cable, L, load):
    """A thin cable is millions of times stiffer along itself than in bending: begin softer, end with the true value."""
    ratio = cable["axial_n"] * L ** 2 / cable["bend_nmm2"]
    out, r = [], max(1e4, 100 * load * L ** 2 / cable["bend_nmm2"])      # never so soft that the load stretches it much
    while r < ratio:
        out.append(r / ratio)
        r *= 100
    return out + [1.0]


def _spread(grid, at, d):
    """Values given at some places, linear between them, constant outside; nan = not given."""
    ok = [i for i, v in enumerate(d) if np.isfinite(v).all()]
    if not ok:
        return np.zeros((len(grid), 3))
    a, v = np.array([at[i] for i in ok]), np.array([d[i] for i in ok])
    return np.stack([np.interp(grid, a, v[:, k]) for k in range(3)], axis=1)


def _along(line, grid, q0):
    """Points and frames along a rough line, stretched to the length of the cable."""
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    if s[-1] <= 0:
        raise ValueError("guess_mm has no length")
    u = grid / grid[-1] * s[-1]
    x = np.stack([np.interp(u, s, line[:, k]) for k in range(3)], axis=1)
    t = np.gradient(x, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-300)
    q = [q0]
    d = _rot(q0)[:, 2]
    for a in t:
        q.append(_qm(_shortest(d, a, np.array([0, 0, 1.0])), q[-1]))
        d = a
    return x, np.array(q[1:])


def _report(cable, grid, H, F, g, x, q, rod, idx):
    from numpy.linalg import norm
    W, grad, _ = rod.energy(x, q, 1.0)
    grad = grad.reshape(-1, 6)
    e, k = rod.plain(x, q)
    kn = np.concatenate([[1.5 * k[0] - 0.5 * k[1]], 0.5 * (k[1:] + k[:-1]), [1.5 * k[-1] - 0.5 * k[-2]]])
    ends = np.zeros(len(grid), bool)
    ends[[0, -1]] = True
    for i in (0, len(grid) - 1):
        if i not in idx or not _gripped(H, idx, i):
            kn[i] = rod.k0[0] if len(rod.k0) else 0        # a free or turning end carries no moment
    bend = norm(kn[:, :2], axis=1)
    j = int(bend.argmax())
    with np.errstate(divide="ignore"):
        radius = np.where(bend > 1e-12 / rod.L, 1 / np.maximum(bend, 1e-300), np.inf)
    R = _rot(q)
    push = grad[idx, :3]
    turn = np.einsum("nij,nj->ni", R[idx], grad[idx, 3:])
    pinned = [i for i, h in zip(idx, H) if h["p"] is not None]
    chord = x[-1] - x[0]
    t = np.clip(((x - x[0]) @ chord) / max(chord @ chord, 1e-300), 0, 1)
    below = ((x - x[0]) - t[:, None] * chord) @ g
    low = cable["min_bend_radius_mm"]
    total = rod.load.sum(axis=0) + grad[pinned, :3].sum(axis=0)
    return {"points_mm": x, "along_mm": grid, "directions": R[:, :, 2], "bend_radius_mm": radius, "min_bend_radius_mm": float(radius[j]),
            "min_bend_radius_at_mm": float(grid[j]), "radius_kept": None if low is None else bool(radius[j] >= low),
            "max_bend_moment_nmm": float(norm((k - rod.k0)[:, :2], axis=1).max() * cable["bend_nmm2"]), "tension_n": e[:, 2] * cable["axial_n"],
            "twist_deg": float(np.degrees((k[:, 2] * rod.h).sum())), "sag_mm": float(max(below.max(), 0.0)), "slack_mm": float(grid[-1] - norm(chord)),
            "hold_force_n": push, "hold_moment_nmm": turn, "force_imbalance_n": float(norm(total)), "energy_nmm": float(W), "stable": True}


def _gripped(H, idx, i):
    return any(j == i and h["d"] is not None for j, h in zip(idx, H))
