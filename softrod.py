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

__all__ = ["cable_properties", "cable_shape", "cable_stiffness_from_shape"]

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
    """電線・ホース・ひもの曲げ・ねじり・伸びの固さと重さを、太さと材料の値か測った値から表にまとめる。

    The numbers of a cable, hose or rod, with where they come from.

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

    呼び出し例 / call example::

        import softrod
        hose = softrod.cable_properties(source="example value", diameter_mm=4, inner_diameter_mm=2, young_mpa=350, mass_g_per_m=11, min_bend_radius_mm=30)
        assert abs(hose["bend_nmm2"] - 350 * 3.141592653589793 / 64 * (4**4 - 2**4)) < 1e-6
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
    m = _number(mass_g_per_m, "mass_g_per_m", strict=False)
    if 0 < m / area * 1000 < 10:
        raise ValueError(f"mass_g_per_m={m:g} makes this cable {m / area * 1000:.2g} kg/m3, lighter than any foam; was it given in kg/m? 1 kg/m = 1000 g/m")
    if B / second < 1e-3:
        raise ValueError(f"a bending stiffness of {B:g} N mm2 is that of a material of {B / second:.2g} MPa, softer than any cable; was it given in N m2? 1 N m2 = 1e6 N mm2")
    return {"diameter_mm": d, "inner_diameter_mm": di, "bend_nmm2": B, "twist_nmm2": C, "axial_n": A, "shear_n": A / (2 * (1 + nu)) * 0.9,
            "mass_g_per_m": m,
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


def _self_link(x, lead0, lead1, n):
    """Writhe (turns) of the cable closed by long straight leads at both ends and a far arc on the side of ``n``."""
    far = 1e3 * np.linalg.norm(np.diff(x, axis=0), axis=1).sum()
    skew = np.cross(n, lead1) + 0.31 * lead1               # far corners off any common plane: four points in a plane have no sign
    p = np.concatenate([x, x[-1:] + far * lead1, [x[-1] + far * (2 * n + 0.23 * skew)], [x[0] + far * (1.7 * n - 0.17 * skew)], x[:1] - far * lead0])
    a, b = p, np.roll(p, -1, axis=0)
    i, j = np.triu_indices(len(p), 2)
    apart = (i > 0) | (j < len(p) - 1)                     # the last piece touches the first
    i, j = i[apart], j[apart]
    r = [a[j] - a[i], b[j] - a[i], b[j] - b[i], a[j] - b[i]]
    m = [np.cross(r[k], r[(k + 1) % 4]) for k in range(4)]
    m = [v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-300) for v in m]
    area = sum(np.arcsin(np.clip((m[k] * m[(k + 1) % 4]).sum(axis=1), -1, 1)) for k in range(4))
    return float((area * np.sign((np.cross(b[j] - a[j], b[i] - a[i]) * (a[j] - a[i])).sum(axis=1))).sum() / (2 * np.pi))


def _nearest_itself(x, s, d):
    """Smallest distance between two places of the middle line that are more than 3 thicknesses apart along the cable."""
    from scipy.spatial import cKDTree
    k = int(np.clip(np.ceil(np.diff(s).max() / (0.1 * d)), 1, 40))
    u = np.linspace(0, len(s) - 1, (len(s) - 1) * k + 1)
    S = np.interp(u, np.arange(len(s)), s)
    X = np.stack([np.interp(S, s, x[:, i]) for i in range(3)], 1)
    tree, gap = cKDTree(X), 3 * d
    for reach in (d, 3 * d, 10 * d, 30 * d):
        pair = tree.query_pairs(reach, output_type="ndarray") if reach <= 3 * d or len(X) < 1500 else np.zeros((0, 2), int)
        along, near = np.abs(S[pair[:, 0]] - S[pair[:, 1]]), np.linalg.norm(X[pair[:, 0]] - X[pair[:, 1]], axis=1)
        near = near[(along > gap) & (near < 0.5 * along)]  # neighbours along a gentle bend do not count
        if len(near):
            return float(near.min())
    return None


def _read_surfaces(surfaces):
    """Checked surfaces: every one is a convex body the cable must stay outside of."""
    keys = {"plane": {"point_mm", "normal"}, "desk": {"point_mm", "up", "out", "edge_radius_mm"}, "drum": {"point_mm", "axis", "radius_mm"}}
    out = []
    for k, f in enumerate(surfaces):
        what = f"surfaces[{k}]"
        if not isinstance(f, dict) or f.get("shape") not in keys:
            raise ValueError(f"{what} must be a table with shape 'plane', 'desk' or 'drum'")
        need = keys[f["shape"]]
        if set(f) - need - {"shape"} or need - {"edge_radius_mm"} - set(f):
            raise ValueError(f"{what}: a {f['shape']} takes {', '.join(sorted(need))}")
        c = {"shape": f["shape"], "p": _triple(f["point_mm"], f"{what}: point_mm"), "round": np.inf}
        for name in ("normal", "up", "out", "axis"):
            if name in f:
                v = _triple(f[name], f"{what}: {name}")
                if np.linalg.norm(v) == 0:
                    raise ValueError(f"{what}: {name} must not be zero")
                c[name] = v / np.linalg.norm(v)
        if c["shape"] == "desk":
            if abs(c["up"] @ c["out"]) > 1e-6:
                raise ValueError(f"{what}: up and out must be at right angles")
            c["round"] = _number(f.get("edge_radius_mm", 0.0), f"{what}: edge_radius_mm", strict=False)
        if c["shape"] == "drum":
            c["round"] = _number(f["radius_mm"], f"{what}: radius_mm")
        out.append(c)
    return out


def _distance(c, x):
    """Signed distance of points to a surface, the way out, and the second derivative."""
    y = x - c["p"]
    H = np.zeros((len(x), 3, 3))
    if c["shape"] == "plane":
        return y @ c["normal"], np.tile(c["normal"], (len(x), 1)), H
    if c["shape"] == "drum":
        a = c["axis"]
        y = y - (y @ a)[:, None] * a
        r = np.maximum(np.linalg.norm(y, axis=1), 1e-300)
        n = y / r[:, None]
        return r - c["round"], n, (np.eye(3) - np.outer(a, a) - n[:, :, None] * n[:, None, :]) / r[:, None, None]
    e = c["round"]
    u, v = y @ c["up"] + e, y @ c["out"] + e
    top = u >= v
    d, n = np.where(top, u, v) - e, np.where(top[:, None], c["up"], c["out"])
    k = (u > 0) & (v > 0)                                  # round the edge
    if k.any():
        r = np.hypot(u[k], v[k])
        d[k] = r - e
        n[k] = (u[k, None] * c["up"] + v[k, None] * c["out"]) / r[:, None]
        t = (u[k, None] * c["out"] - v[k, None] * c["up"]) / r[:, None]
        H[k] = t[:, :, None] * t[:, None, :] / r[:, None, None]
    return d, n, H


class _Touch:
    """Frictionless contact at places along the cable: penalty plus multipliers, so that the overlap goes to zero."""

    def __init__(self, surfaces, cable, h):
        self.s, self.rad, n = surfaces, cable["diameter_mm"] / 2, len(h)
        rho = min(c["round"] for c in surfaces) + self.rad
        m = 1 if not np.isfinite(rho) else int(np.clip(np.ceil(2 * h.max() / rho), 1, 8))
        if h.max() / m > rho:
            raise ValueError(f"pieces of {h.max():.3g} mm are too long for an edge of radius {rho:.3g} mm (edge plus half the cable): "
                             f"use at least {int(np.ceil(h.sum() / (8 * rho)))} elements")
        self.e = np.r_[np.repeat(np.arange(n), m), n - 1]
        self.t = np.r_[np.tile(np.arange(m) / m, n), 1.0]
        self.k = 300 * cable["bend_nmm2"] / np.median(h) ** 3
        self.lam = np.zeros((len(surfaces), len(self.e)))

    def at(self, x):
        return (1 - self.t)[:, None] * x[self.e] + self.t[:, None] * x[self.e + 1]

    def energy(self, x, g=None, ab=None):
        y, W = self.at(x), 0.0
        for c, lam in zip(self.s, self.lam):
            d, n, H = _distance(c, y)
            f = np.maximum(lam - self.k * (d - self.rad), 0.0)
            W += (f * f - lam * lam).sum() / (2 * self.k)
            j = np.flatnonzero(f > 0)
            if g is None or not len(j):
                continue
            t, e = self.t[j], self.e[j]
            w = np.stack([1 - t, t], 1)
            F = -f[j, None] * n[j]
            K = self.k * n[j][:, :, None] * n[j][:, None, :] - f[j, None, None] * H[j]
            for a in range(2):
                np.add.at(g, (e + a, slice(0, 3)), w[:, a, None] * F)
                for b in range(a, 2):
                    for i in range(3):
                        for l in range(i if a == b else 0, 3):
                            r, q = 6 * a + i, 6 * b + l
                            np.add.at(ab, (11 + r - q, 6 * e + q), w[:, a] * w[:, b] * K[:, i, l])
        return W

    def push(self, x):
        """Take the forces of now as multipliers; returns the largest overlap and change of force."""
        y, over, change = self.at(x), 0.0, 0.0
        for i, c in enumerate(self.s):
            d = _distance(c, y)[0] - self.rad
            f = np.maximum(self.lam[i] - self.k * d, 0.0)
            over, change = max(over, -d.min()), max(change, np.abs(np.where(f > 0, d, 0)).max())
            self.lam[i] = f
        return over, change


class _Rod:
    """Energy of the rod and its minimum for given holds."""

    touch = None
    turns = wanted = ends = None                        # full turns between two grips (twist plus coiling)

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
            W = 0.5 * (self.h[:, None] * (A * e * e + B * (k - self.k0) ** 2)).sum() - (self.load * x).sum()
            return W if self.touch is None else W + self.touch.energy(x)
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
        if self.touch is not None:
            W += self.touch.energy(x, g, ab)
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
        if self.touch is not None:
            floor += 100 * np.finfo(float).eps * self.touch.k * max(np.abs(x).max(), self.L) / (self.c["bend_nmm2"] / self.L ** 2)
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

    def settle(self, x, q, held, soft=1.0):
        """The minimum with contact: repeat until nothing overlaps."""
        if self.touch is None:
            return self.minimum(x, q, held, soft)
        for _ in range(60):
            x, q, it = self.minimum(x, q, held, soft)
            over, change = self.touch.push(x)
            # overlap below 1e-4 of the half thickness, and no force changes by more than 1e-4 of the largest
            if max(over, change) < 1e-4 * self.touch.rad and self.touch.k * change <= 1e-4 * self.touch.lam.max():
                return x, q, it
        raise ValueError(f"the contact did not settle: {over:.3g} mm of overlap is left")

    def twist_link(self, path, x, q):
        """Turns of the finer pass, taken at the places of the coarse one."""
        i, j, lead = path.ends
        i, j = 2 * i, 2 * j
        tw = (self.plain(x, q)[1][i:j, 2] * self.h[i:j]).sum() / (2 * np.pi)
        return tw + _self_link(x[i:j + 1:2], _rot(q[i])[:, 2], _rot(q[j])[:, 2], lead)

    def moved(self, x, q, d):
        D = d.reshape(-1, 6)
        Q = _qm(q, _qexp(D[:, 3:]))
        return x + D[:, :3], Q / np.linalg.norm(Q, axis=1, keepdims=True)


def cable_shape(cable, length_mm, holds, *, gravity=(0.0, 0.0, -1.0), forces=(), natural_radius_mm=None, natural_axis=(1.0, 0.0, 0.0),
                guess_mm=None, surfaces=(), elements=80, steps=20, other_starts=6) -> dict:
    """電線・ホース・ひもを何か所かで持った時の止まった形を求め、曲げ半径・たるみ・張力・持つ力を返す。

    The resting shape of a cable, hose or rod that is held at some places.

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
        surfaces: things the cable cannot enter, without friction: ``{"shape": "plane", "point_mm", "normal"}`` (floor, wall),
            ``{"shape": "desk", "point_mm", "up", "out", "edge_radius_mm"}`` (a table top that ends at an edge; the point is on the edge, ``out`` points away
            from the table), ``{"shape": "drum", "point_mm", "axis", "radius_mm"}`` (pipe, reel, bending jig).  Points and holds are the middle line of
            the cable: a cable lying on a floor has its line half a diameter above it.
        elements: pieces of the first pass; the second pass has twice as many, and the difference gives the error estimate.
        steps: steps in which the holds go to their places.
        other_starts: from how many changed shapes (0 to 6: turned about the line between the ends, pushed sideways, with a loop) the search is
            repeated to see whether the cable can rest in another shape too.

    Returns:
        ``points_mm (N,3)``, ``along_mm`` (distance from the start), ``directions (N,3)``, ``curvature_per_mm`` (N, 1 / bend radius, 0 where straight),
        ``min_bend_radius_mm`` (``None`` for a straight cable) with ``min_bend_radius_at_mm`` and ``radius_kept`` (``None`` without a limit in ``cable``), ``max_bend_moment_nmm``,
        ``tension_n`` (one per piece, negative = pushed), ``twist_deg`` (total turn about itself), ``sag_mm`` (largest distance below the line from first to last point, along
        gravity), ``slack_mm`` (length minus the distance between the ends), ``hold_force_n`` and ``hold_moment_nmm`` (what every hold does to the cable, in the order the
        holds were given, at ``hold_at_mm``), ``closest_mm`` (how near the cable comes to itself, ``None`` = never near) and ``touches_itself``, ``not_modelled``,
        ``force_imbalance_n``, ``shape_error_mm`` and ``min_radius_error_mm`` (estimates from the two passes), ``energy_nmm``, ``stable`` (always true: shapes that
        would jump away are left on the way).
        ``contacts``: one table per surface with ``force_n`` (on the cable), ``from_mm`` and ``to_mm`` (first and last place that touches), ``places_mm``,
        ``place_force_n`` and ``overlap_mm``.
        ``other_shapes``: ``found`` (how many different resting shapes the changed starts fell into), ``tried``, ``points_mm`` and ``extra_energy_nmm`` of each (energy
        above this shape; 0 = just as good, for example a column that buckles to the other side; negative = the other one is lower),
        ``not_settled`` (starts without a result),
        ``out_of_reach`` (shapes with other full turns between two grips), ``this_is_lowest`` (``None`` = not looked for) and ``note`` in words.
        Not finding another shape is no proof that there is none.

    Raises:
        ValueError: the cable loses full turns between two grips (it coils up and would pass through itself), nothing holds the cable, a hold outside it, the holds are further apart than the cable is long, or no resting shape is found.

    Not in the model: friction on the surfaces, contact of the cable with itself, and the strands of a real cable, which slide on each other (a stranded
    cable is softer when bent far, and does not spring back fully).  The point of a contact is known to about half a cable or one piece length, whichever is
    larger.  Checked against closed formulas; a thin steel strip measured by others (Belendez et al.) is met within 1.6 %.  Not compared with a real cable.

    A cable that only lies on a desk and hangs over the edge lifts off behind the edge over about 1.4 times the overhang and drops nearly twice as far as one
    that is clamped at the edge.

    呼び出し例 / call example::

        import softrod
        wire = softrod.cable_properties(source="example value", diameter_mm=2, bend_nmm2=5000, mass_g_per_m=10)
        r = softrod.cable_shape(wire, 200, [{"at_mm": 0, "point_mm": (0, 0, 0), "direction": (1, 0, 0)}], elements=20, other_starts=2)
        assert 0 < -r["points_mm"][-1, 2] < 200 and r["other_shapes"]["found"] == 0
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
        if np.linalg.norm(a) == 0:
            raise ValueError("natural_axis must not be zero")
        curve = a / np.linalg.norm(a) / _number(natural_radius_mm, "natural_radius_mm")

    if isinstance(other_starts, bool) or int(other_starts) != other_starts or not 0 <= other_starts <= 6:
        raise ValueError("other_starts must be a whole number from 0 to 6")
    S = _read_surfaces(surfaces)
    for k, c in enumerate(S):
        for h in H:
            if h["p"] is not None:
                d = cable["diameter_mm"] / 2 - _distance(c, h["p"][None])[0][0]
                if d > 1e-6 * cable["diameter_mm"]:
                    raise ValueError(f"the hold at {h['s']:g} mm presses the cable {d:.3g} mm into surfaces[{k}]: its middle line must be half a diameter outside")

    marks = sorted({0.0, L} | {h["s"] for h in H} | {s for s, _ in F})
    marks = [m for i, m in enumerate(marks) if i == 0 or m - marks[i - 1] > 1e-9 * L]
    grid = np.concatenate([np.linspace(a, b, max(int(round(elements * (b - a) / L)), 2) + 1)[:-1] for a, b in zip(marks[:-1], marks[1:])] + [[L]])
    first = _solve(cable, grid, H, F, g, curve, line, steps, None, S)
    path = first[2]
    if line is not None and sum(h["d"] is not None and (i == 0 or h["twist"] is not None) for i, h in enumerate(sorted((h for h in H if h["d"] is not None), key=lambda h: h["s"]))) > 1:
        path = _solve(cable, grid, H, F, g, curve, None, steps, None, S)[2]     # the way there tells how many turns the grips put in

    def kept(x, q):
        return path.wanted is None or abs(path.turns(x, q) - path.wanted) < 0.5
    def lost():
        text = ("the cable would have to pass through itself or slip over its grip: twisted by this much it falls into a loop and loses full turns. "
                "Twist it less, hold it straighter, or leave out twist_deg if it may spin")
        last = [i for i, h in enumerate(H) if h["twist"] is not None]
        for turn in sorted((2 * np.pi, -2 * np.pi), key=lambda a: abs(H[last[-1]]["twist"] + a)) if last else ():
            other = [dict(h, twist=h["twist"] + turn) if i == last[-1] else h for i, h in enumerate(H)]
            try:
                x, q, rod, _ = _solve(cable, grid, other, F, g, curve, None, steps, None, S)
            except ValueError:
                continue
            if rod.wanted is not None and abs(rod.turns(x, q) - rod.wanted) < 0.5:
                return ValueError(text + f". The grip points the same way with twist_deg={np.degrees(other[last[-1]]['twist']):.6g} (one full turn apart), and with that the cable does rest")
        return ValueError(text)
    if not kept(first[0], first[1]):
        raise lost()
    fine = np.sort(np.r_[grid, 0.5 * (grid[1:] + grid[:-1])])
    second = _solve(cable, fine, H, F, g, curve, line, steps, first, S)
    if path.wanted is not None and abs(second[2].twist_link(path, *second[:2]) - path.wanted) >= 0.5:
        raise lost()
    out, coarse = _report(cable, fine, H, F, g, *second), _report(cable, grid, H, F, g, *first)
    out["shape_error_mm"] = float(np.linalg.norm(out["points_mm"][::2] - coarse["points_mm"], axis=1).max() / 3)
    a, b = out["min_bend_radius_mm"], coarse["min_bend_radius_mm"]
    out["min_radius_error_mm"] = abs(a - b) / 3 if a is not None and b is not None else 0.0
    out["elements"], out["source"] = len(fine) - 1, cable["source"]
    out["closest_mm"] = _nearest_itself(out["points_mm"], fine, cable["diameter_mm"])
    out["touches_itself"] = out["closest_mm"] is not None and out["closest_mm"] < cable["diameter_mm"]
    out["not_modelled"] = ["friction on surfaces", "contact of the cable with itself", "strands that slide on each other"]
    out["other_shapes"] = _others(cable, grid, H, F, g, curve, S, first, int(other_starts), coarse, max(1e-3 * L, 20 * out["shape_error_mm"]), kept)
    return out


def _others(cable, grid, H, F, g, curve, surfaces, answer, tries, own, apart, reachable):
    """Start again from changed shapes and collect the different shapes the cable comes to rest in."""
    x, q, L = answer[0], answer[1], grid[-1]
    P = [k for k in H if k["p"] is not None]
    a = P[-1]["p"] - P[0]["p"]
    if np.linalg.norm(a) < 1e-6 * L:
        a = next((k["d"] for k in H if k["d"] is not None), g if g.any() else np.array([0, 0, 1.0]))
    a = a / np.linalg.norm(a)
    y = x - P[0]["p"]
    side = np.cross(a, g if np.linalg.norm(np.cross(a, g)) > 1e-3 else np.eye(3)[np.argmin(np.abs(a))])
    side /= np.linalg.norm(side)
    up = np.cross(side, a)
    size = 0.05 * L + 0.3 * np.sqrt(max(L - np.linalg.norm(x[-1] - x[0]), 0) * L)
    t = grid / L

    def turned(deg):
        r = np.radians(deg)
        return P[0]["p"] + np.cos(r) * y + np.sin(r) * np.cross(a, y) + (1 - np.cos(r)) * (y @ a)[:, None] * a

    loop = 0.12 * L
    b = 2 * np.pi * np.clip((t - 0.3) / 0.4, 0, 1)
    starts = [turned(180) + 1e-3 * L * np.sin(np.pi * t)[:, None] * side, turned(90), turned(270),
              x + size * np.sin(np.pi * t)[:, None] * (0.8 * side + 0.6 * up), x - size * np.sin(2 * np.pi * t)[:, None] * (0.6 * side - 0.8 * up),
              x + loop * (np.sin(b)[:, None] * a + (1 - np.cos(b))[:, None] * up) + 0.02 * L * np.sin(b / 2)[:, None] * side][:tries]
    kept, energy, failed = [], [], 0
    tangent = _rot(q)[:, 2]
    away = 0
    if tries and np.abs(y @ side).max() > apart and np.abs(y @ up).max() > 0:
        from scipy.spatial.transform import Rotation
        flip = np.eye(3) - 2 * np.outer(side, side)          # the mirror image, frames included, spun back into the first grip
        F1 = flip @ _rot(q) * np.array([1.0, -1.0, 1.0])
        k = next((int(np.argmin(np.abs(grid - k["s"]))) for k in H if k["d"] is not None), 0)
        spin = (_rot(q[k]).T @ F1[k])
        c, z = spin[0, 0], spin[1, 0]
        F1 = F1 @ np.array([[c, z, 0], [-z, c, 0], [0, 0, 1.0]])
        starts.append((x - 2 * (y @ side)[:, None] * side, Rotation.from_matrix(F1).as_quat()[:, [3, 0, 1, 2]], "as it is"))
        tries += 1

    for s in starts:
        if not isinstance(s, tuple):                       # the frames of the answer go along: the twist put in by the grips stays
            d = np.gradient(s, axis=0)
            d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-300)
            s = (s, np.array([_qm(_shortest(a, b, up), k) for a, b, k in zip(tangent, d, q)]))
        try:
            X, Q, rod, _ = _solve(cable, grid, H, F, g, curve, s, 1, None, surfaces)
        except ValueError:
            failed += 1
            continue
        if not reachable(X, Q):                            # full turns more or less between two grips: out of reach while they hold
            away += 1
            continue
        if min(np.linalg.norm(X - k, axis=1).max() for k in [x] + kept) > apart:
            kept.append(X)
            energy.append(float(rod.energy(X, Q, 1.0, False)))
    little = 1e-6 * abs(own["energy_nmm"])
    energy = [0.0 if abs(e - own["energy_nmm"]) <= little else e - own["energy_nmm"] for e in energy]
    if not tries:
        note = "ほかの形は調べていない / other shapes were not looked for"
    elif kept:
        note = f"ほかの形もありうる: {tries} 通りの始まりから、別の形が {len(kept)} 個 / other shapes are possible: {len(kept)} found from {tries} changed starts"
    elif failed + away == tries:
        note = "ほかの形があるか分からない: 変えた始まりがどれも解けないか、つかんだままでは行けない形だった / unknown: no changed start came to rest in a shape within reach"
    else:
        note = f"{tries - failed - away} 通りの始まりがどれもこの形に落ち着いた(ほかに無い証明ではない) / every start came back to this shape (no proof that it is the only one)"
    return {"found": len(kept), "tried": tries, "not_settled": failed, "points_mm": kept, "extra_energy_nmm": energy,
            "this_is_lowest": all(e >= 0 for e in energy) if tries > failed + away else None,
            "out_of_reach": away, "note": note}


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
        if h.get("twist_deg") is not None and not np.isfinite(float(h["twist_deg"])):
            raise ValueError(f"holds[{k}]: twist_deg must be a finite number")
        H.append({"k": k, "s": _place(h["at_mm"], L, f"holds[{k}]"), "p": None if p is None else _triple(p, f"holds[{k}]: point_mm"), "d": d,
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


def _solve(cable, grid, H, F, g, curve, line, steps, before, surfaces=()):
    h, n = np.diff(grid), len(grid)
    load = np.zeros((n, 3))
    w = cable["mass_g_per_m"] * 1e-6 * _G * 1e-3           # g/m -> kg/mm; kg mm/s2 -> N : N per mm
    load[:-1] += 0.5 * w * h[:, None] * g
    load[1:] += 0.5 * w * h[:, None] * g
    for s, f in F:
        load[np.argmin(np.abs(grid - s))] += f
    rod = _Rod(cable, h, load, np.tile(curve, (n - 1, 1)))
    if surfaces:
        rod.touch = _Touch(surfaces, cable, h)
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
        x, q, _ = rod.settle(x, q, held)
        return x, q, rod, idx
    softs = _softening(cable, rod.L, np.linalg.norm(load, axis=1).sum())
    if line is not None:
        x, q = (line[0].copy(), line[1].copy()) if isinstance(line, tuple) else _along(line, grid, q0)
        for i, p, Q, _ in goal:
            if p is not None:
                x[i] = p
            if Q is not None:
                q[i] = Q
        if len(line) == 3 and isinstance(line, tuple):
            softs = [1.0]
        elif rod.touch is not None:                        # the rough shape may lie deep inside a surface: press it out gently first
            hard = rod.touch.k
            for part in (1e-4, 1e-2):
                rod.touch.k = part * hard
                x, q, _ = rod.minimum(x, q, held, softs[0], tol=1e-6)
            rod.touch.k = hard
        for soft in softs:
            x, q, _ = rod.settle(x, q, held, soft)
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
    full = [m for m, (i, _, Q, _) in enumerate(goal) if Q is not None and held.reshape(-1, 6)[i, 5]]
    count = len(full) > 1
    if count:
        e0, e1 = goal[full[0]], goal[full[-1]]
        side = np.cross(_rot(e0[2])[:, 2], _rot(e1[2])[:, 2])
        if np.linalg.norm(side) < 1e-6:
            side = np.cross(_rot(e0[2])[:, 2], np.eye(3)[np.argmin(np.abs(_rot(e0[2])[:, 2]))])
        side /= np.linalg.norm(side)

        def turns(x, q):
            i, j = e0[0], e1[0]
            tw = (rod.plain(x, q)[1][i:j, 2] * h[i:j]).sum() / (2 * np.pi)
            return tw + _self_link(x[i:j + 1], _rot(q[i])[:, 2], _rot(q[j])[:, 2], side)
        now, slipped = turns(x, q), 0.0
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
        if count:
            new = turns(x, q)
            slipped += 2 * round((new - now - (e1[3] - e0[3]) / (2 * np.pi * steps)) / 2)
            now = new
    for soft in softs[1:] if not surfaces else softs:
        x, q, _ = rod.settle(x, q, held, soft)
    if count:
        slipped += 2 * round((turns(x, q) - now) / 2)
        rod.ends = e0[0], e1[0], side
        rod.turns, rod.wanted = turns, turns(x, q) - slipped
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
    given = np.argsort([h["k"] for h in H])
    for i in idx:                                          # a grip in the middle: both sides have their own bend, the sharper one counts
        if 1 < i < len(grid) - 2:
            bend[i] = max(norm((1.5 * k[i] - 0.5 * k[i + 1])[:2]), norm((1.5 * k[i - 1] - 0.5 * k[i - 2])[:2]), bend[i])
    j = int(bend.argmax())
    tight = 1 / float(bend[j]) if bend[j] > 1e-12 / rod.L else None  # None: straight
    R = _rot(q)
    push = grad[idx, :3]
    turn = np.einsum("nij,nj->ni", R[idx], grad[idx, 3:])
    for j, (i, h) in enumerate(zip(idx, H)):               # two holds at one place: each answers only for what it holds
        if h["p"] is None:
            push[j] = 0.0
        mates = [m for n, m in zip(idx, H) if n == i and m["d"] is not None]
        if h["d"] is None:
            turn[j] = 0.0
        elif len(mates) > 1:                               # the same direction held twice: nothing tells the shares, so equal ones
            turn[j] /= len(mates)
    pinned = [i for i, h in zip(idx, H) if h["p"] is not None]
    chord = x[-1] - x[0]
    t = np.clip(((x - x[0]) @ chord) / max(chord @ chord, 1e-300), 0, 1)
    below = ((x - x[0]) - t[:, None] * chord) @ g
    low = cable["min_bend_radius_mm"]
    total = rod.load.sum(axis=0) + grad[pinned, :3].sum(axis=0)
    touching = []
    for c, lam in zip(rod.touch.s, rod.touch.lam) if rod.touch is not None else ():
        y, s = rod.touch.at(x), grid[rod.touch.e] + rod.touch.t * rod.h[rod.touch.e]
        d, n, _ = _distance(c, y)
        f = (lam[:, None] * n).sum(axis=0)
        total = total + f
        on = np.flatnonzero(lam > 1e-9 * max(lam.max(), 1e-300))
        dense = np.concatenate([x[:-1] + t * np.diff(x, axis=0) for t in np.linspace(0, 1, 17)])
        touching.append({"shape": c["shape"], "force_n": f, "touches": bool(len(on)), "from_mm": float(s[on[0]]) if len(on) else None,
                         "to_mm": float(s[on[-1]]) if len(on) else None, "places_mm": s[on], "place_force_n": lam[on],
                         "overlap_mm": float(max(rod.touch.rad - _distance(c, dense)[0].min(), 0.0))})
    return {"points_mm": x, "along_mm": grid, "directions": R[:, :, 2], "curvature_per_mm": bend, "min_bend_radius_mm": tight,
            "min_bend_radius_at_mm": float(grid[j]), "radius_kept": None if low is None else tight is None or tight >= low,
            "max_bend_moment_nmm": float(norm((k - rod.k0)[:, :2], axis=1).max() * cable["bend_nmm2"]), "tension_n": e[:, 2] * cable["axial_n"],
            "twist_deg": float(np.degrees((k[:, 2] * rod.h).sum())), "sag_mm": float(max(below.max(), 0.0)), "slack_mm": float(grid[-1] - norm(chord)),
            "hold_force_n": push[given], "hold_moment_nmm": turn[given], "hold_at_mm": np.array([h["s"] for h in H])[given], "force_imbalance_n": float(norm(total)), "energy_nmm": float(W), "stable": True, "contacts": touching}


def _gripped(H, idx, i):
    return any(j == i and h["d"] is not None for j, h in zip(idx, H))


# --- the way back: from the seen line to stiffness and tension -------------------------------------------------------------
def _seen_line(points_mm, gravity):
    """Points in the vertical plane of the cable: x along, y up."""
    P = np.asarray(points_mm, float)
    if P.ndim != 2 or P.shape[1] not in (2, 3) or len(P) < 12 or not np.isfinite(P).all():
        raise ValueError("points_mm must be at least 12 points in order along the cable, (N, 2) or (N, 3), in mm")
    dim, away = P.shape[1], 0.0
    if gravity is None:
        up = None
    else:
        up = np.asarray((0.0, -1.0) if dim == 2 and gravity == "down" else (0.0, 0.0, -1.0) if gravity == "down" else gravity, float)
        if up.shape != (dim,) or not np.isfinite(up).all() or np.linalg.norm(up) == 0:
            raise ValueError(f"gravity must be a direction with {dim} numbers, or None if the weight does not matter")
        up = -up / np.linalg.norm(up)
    if dim == 3:
        y = P - P.mean(axis=0)
        flat = y if up is None else y - (y @ up)[:, None] * up
        v = np.linalg.svd(flat, full_matrices=False)[2]
        side = v[0]
        if up is None:
            up = v[1]
        n = np.cross(side, up)
        away = float(np.sqrt(np.mean((y @ n) ** 2)))
        P = np.c_[P @ side, P @ up]
    elif up is not None:
        P = np.c_[P @ np.array([up[1], -up[0]]), P @ up]
    step = np.linalg.norm(np.diff(P, axis=0), axis=1)
    if step.min() <= 0:
        raise ValueError("points_mm holds the same point twice in a row")
    return P, away


class _Seen:
    """Plane rod between two seen ends: b t'' = h sin t - (v + s) cos t, with b = B/w, h = H/w (w = weight per mm), or w = 0 and b = 1.

    Works for b going to 0 (hanging chain) as well, because the slope is solved for as a whole and not marched along."""

    def __init__(self, P, weight, free, n=300):
        self.P, self.weight, self.free = P, weight, free
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        k = min(max(len(P) // 6, 6), 14)                   # smooth line first: noise makes the sum of small steps too long
        u = 2 * s / s[-1] - 1
        T = np.polynomial.chebyshev
        fit = [T.chebfit(u, P[:, i], k) for i in (0, 1)]
        uu = np.linspace(-1, 1, 4 * n + 1)
        Q = np.stack([T.chebval(uu, f) for f in fit], 1)
        ss = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]
        self.L, self.n = ss[-1], n
        self.s = np.linspace(0, self.L, n + 1)
        self.h = self.s[1]
        self.steps = np.stack([np.clip((self.s / self.L - at) * 50 + 0.5, 0, 1) for at in (0.25, 0.5, 0.75)], 1)   # hidden weights
        th = np.unwrap(np.arctan2(*np.gradient(Q, axis=0).T[::-1]))
        self.t0, self.start = np.interp(self.s, ss, th), Q[0]

    def slope(self, p, t):
        """Solve for the angle with its derivatives by the parameters (t0, t1 or end bend, b, h, v)."""
        from scipy.linalg import solve_banded
        n, h2 = self.n, self.h ** 2
        a, e, b, H, V = p[:5]
        lumps = self.steps @ p[5:]
        w = self.weight
        f = np.zeros(n + 1)
        ab = np.zeros((3, n + 1))
        t = t.copy()
        for it in range(60):
            S, C, load = np.sin(t), np.cos(t), V + w * self.s + lumps
            f[1:-1] = b * (t[2:] - 2 * t[1:-1] + t[:-2]) / h2 - H * S[1:-1] + load[1:-1] * C[1:-1]
            ab[1] = -2 * b / h2 - H * C - load * S
            ab[0], ab[2] = b / h2, b / h2
            f[0], ab[1, 0], ab[0, 1] = t[0] - a, 1, 0
            if self.free:                                  # no bend at the free end: mirror point
                f[-1] = b * 2 * (t[-2] - t[-1] + self.h * e) / h2 - H * S[-1] + load[-1] * C[-1]
                ab[2, -2] = 2 * b / h2
            else:
                f[-1], ab[1, -1], ab[2, -2] = t[-1] - e, 1, 0
            if not (np.isfinite(ab).all() and np.isfinite(f).all()):
                return None
            d = solve_banded((1, 1), ab, -f)
            big = np.abs(d).max()
            if not np.isfinite(big) or big > 1e3:
                return None
            t = t + d * min(1.0, 0.5 / max(big, 1e-300))
            if big < 1e-10:
                break
        else:
            return None
        S, C = np.sin(t), np.cos(t)
        r = np.zeros((n + 1, 8))
        r[0, 0] = 1
        r[1:, 5:] = -C[1:, None] * self.steps[1:]
        r[1:-1, 2] = -(t[2:] - 2 * t[1:-1] + t[:-2]) / h2
        r[1:-1, 3], r[1:-1, 4] = S[1:-1], -C[1:-1]
        if self.free:
            r[-1, :5] = [0, -2 * b / self.h, -2 * (t[-2] - t[-1] + self.h * e) / h2, S[-1], -C[-1]]
        else:
            r[-1] = 0
            r[-1, 1] = 1
        r = solve_banded((1, 1), ab, r) if np.isfinite(ab).all() and np.isfinite(r).all() else np.array([np.nan])
        return (t, r) if np.isfinite(r).all() else None

    def residual(self, p, t):
        """Distance of every seen point from the line, and its derivatives (first parameter = shift of the start)."""
        got = self.slope(p[1:], t)
        if got is None:
            return None
        t, D = got
        c, z = np.cos(t), np.sin(t)
        add = lambda y: np.concatenate([np.zeros((1,) + y.shape[1:]), np.cumsum(0.5 * self.h * (y[1:] + y[:-1]), axis=0)])  # noqa: E731
        n0 = np.array([-np.sin(self.t0[0]), np.cos(self.t0[0])])
        X = self.start + p[0] * n0 + np.stack([add(c), add(z)], 1)
        dX, dZ = add(-z[:, None] * D), add(c[:, None] * D)
        out, J = np.zeros(len(self.P)), np.zeros((len(self.P), 9))
        a, seg = X[:-1], np.diff(X, axis=0)
        ll = (seg ** 2).sum(axis=1)
        if not (np.isfinite(ll).all() and ll.min() > 0 and np.isfinite(dX).all() and np.isfinite(dZ).all()):
            return None                                    # a step far too large
        for i, q in enumerate(self.P):
            u = ((q - a) * seg).sum(axis=1) / ll
            low, high = np.zeros(len(u)), np.ones(len(u))
            low[0], high[-1] = -np.inf, np.inf             # beyond the ends the line goes on straight
            u = np.clip(u, low, high)
            j = int((((q - a - u[:, None] * seg)) ** 2).sum(axis=1).argmin())
            m = np.array([-seg[j, 1], seg[j, 0]]) / np.sqrt(ll[j])
            out[i] = (q - a[j] - u[j] * seg[j]) @ m
            J[i, 0] = -(n0 @ m)
            J[i, 1:] = -((1 - u[j]) * dX[j] + u[j] * dX[j + 1]) * m[0] - ((1 - u[j]) * dZ[j] + u[j] * dZ[j + 1]) * m[1]
        return out, J, t


def cable_stiffness_from_shape(points_mm, *, mass_g_per_m=None, bend_nmm2=None, gravity="down", free_end=False, end_load_n=0.0, noise_mm=None,
                               scale_error=0.0, end_error_mm=None, checked_plain=False, max_error=0.25) -> dict:
    """カメラに写った電線の線の形から、曲げの固さか張力を測り返す(形だけで決まらない時は値を出さない)。

    Bending stiffness or tension of a cable, measured back from the line a camera sees.

    The piece of line must hang free: nothing touches it between its first and last point.  How it is held outside the seen piece does not matter.

    What a shape can tell.  With t the angle of the line, s the length along it, w the weight per length, H and V the pull at the first point::

        B t'' = H sin t - (V + w s) cos t

    Every term has one unknown in front, so B, H, V and w times any number give the same shape.  A shape alone therefore gives ratios only:

    * ``B/w`` and ``H/w`` when weight bends the cable: with the mass known these are stiffness and tension; with B known they are mass and tension;
    * ``H/B`` when weight does not matter (``gravity=None``): tension only with B known.  Between fixed ends the shape says nothing about B itself;
    * a hanging chain (B t'' much smaller than the rest): ``tan t = (V + w s)/H``.  B is not in it: only an upper limit;
    * a straight piece, or one hanging straight down: nothing at all;
    * a circular arc without weight (t'' = 0): bent by end moments, no pull, nothing about B;
    * a natural curve of constant radius drops out (t'' does not change), but not at a free end: with ``free_end`` the cable must be straight by itself.

    Lengths enter with the third power: a scale wrong by 1 % makes B/w wrong by 3 %.

    Args:
        points_mm: points in order along the middle line, (N, 2) with the second axis up, or (N, 3), in mm (not pixels).
        mass_g_per_m: mass per length, if known (weigh a metre).
        bend_nmm2: bending stiffness, if known.
        gravity: ``"down"`` = minus the last axis, a direction, or ``None`` when weight does not matter (short stiff piece).
        free_end: the last point is the free end of the cable; ``end_load_n`` is a weight hanging there.  Far more exact than a piece with unknown ends.
        noise_mm: known error of one point, waves included; without it, it is taken from the misfit.  A misfit above 3 times this is refused.  Needed when the
            errors of the points go together over many neighbours: such a wave looks like a hidden weight.
        scale_error: relative error of the mm scale (0.01 = 1 %), counted into the errors.
        end_error_mm: with ``free_end``: how exactly the last point is the true end of the cable; without it one step between the points is taken.
            A line cut short by 1 mm of 300 makes the stiffness 1.1 % too small, so do not trim the free end.
        checked_plain: needed for a value of the stiffness, otherwise only a range is given.  ``True`` says that you have checked that nothing hangs on the seen piece (but ``end_load_n`` at a free end) and, for a free end, that the
            cable is straight by itself.  Without it, weights at the quarter points and at the free end (each about 0.3 of the cable's weight) and a natural
            curve (about 0.3 / length) are unknowns too, and the range gets wider.  A 300 mm piece bent by itself with a radius of 3 m looks 23 % softer.
        max_error: a value whose relative error (half of the 95 % range, halved again) is larger is not given (``None``).

    Returns:
        ``bend_nmm2``, ``tension_n`` (level part of the pull; along the cable it is larger where the cable is steep), ``mass_g_per_m``: ``None`` where the
        shape does not tell, each with ``..._error`` (1 sigma); ``bend_range_nmm2`` (95 % range, ``None`` = open upwards),
        ``bend_at_most_nmm2`` (its upper end), ``bend_over_weight_mm3``, ``tension_over_weight_mm``,
        ``tension_over_bend_per_mm2`` (ratios, ``None`` where not told), ``why`` (reasons for every ``None``), ``fit_rms_mm``, ``out_of_plane_mm``, ``line_mm (M,2)`` (fitted
        line in the plane of the cable), ``misfit_is_smooth`` (a plain cable leaves a wave, not
        noise: a hidden weight, a natural curve or a wave in the points; then no value is given).  Errors of the points that go together over a few neighbours are
        allowed for: they make the range wider.

    Raises:
        ValueError: too few points, a straight line, a line that is not in one vertical plane, or a line no free cable makes.

    Checked on computed lines with noise (see the changelog), on pictures made from them, and on none of a real cable.

    呼び出し例 / call example::

        import softrod
        wire = softrod.cable_properties(source="example value", diameter_mm=2, bend_nmm2=5000, mass_g_per_m=10)
        seen = softrod.cable_shape(wire, 300, [{"at_mm": 0, "point_mm": (0, 0, 0), "direction": (1, 0, 0)}], elements=20, other_starts=0)["points_mm"]
        r = softrod.cable_stiffness_from_shape(seen, mass_g_per_m=10, free_end=True, checked_plain=True)
        assert abs(r["bend_nmm2"] / 5000 - 1) < 0.01
    """
    m = None if mass_g_per_m is None else _number(mass_g_per_m, "mass_g_per_m")
    B = None if bend_nmm2 is None else _number(bend_nmm2, "bend_nmm2")
    noise = None if noise_mm is None else _number(noise_mm, "noise_mm")
    scale, limit = _number(scale_error, "scale_error", strict=False), _number(max_error, "max_error")
    load = _number(end_load_n, "end_load_n", strict=False)
    tail = None if end_error_mm is None else _number(end_error_mm, "end_error_mm", strict=False)
    if load and not free_end:
        raise ValueError("end_load_n needs free_end=True")
    if load and m is None:
        raise ValueError("end_load_n needs mass_g_per_m: the weight of the cable and the load act together")
    if free_end and gravity is None:
        raise ValueError("a free end without weight is straight and tells nothing")
    P, away = _seen_line(points_mm, gravity)
    heavy = 0.0 if gravity is None else 1.0
    fit = _Seen(P, heavy, free_end)
    L = fit.L
    if away > 0.01 * L:
        raise ValueError(f"the line leaves its vertical plane by {away:.3g} mm: this measurement is for a cable that bends in one plane")
    bent = np.ptp(fit.t0)
    chord = P[-1] - P[0]
    off = np.abs(chord[0] * (P[:, 1] - P[0, 1]) - chord[1] * (P[:, 0] - P[0, 0])).max() / max(np.linalg.norm(chord), 1e-300)
    rough = noise if noise is not None else 1e-3 * L
    if off < 3 * rough or bent < 0.02:
        raise ValueError(f"the line is straight within {off:.3g} mm: a straight cable tells neither stiffness nor tension")
    w = None if m is None else m * 1e-6 * _G * 1e-3
    pull = 0.0 if not load else load / w                   # in lengths of cable

    def full(z):                                           # free unknowns -> (shift, t0, t1 or end bend, b, h, v)
        if free_end:
            return np.array([z[0], z[1], z[3] / L, z[2], 0.0, -L * (1 + z[4] + z[5:].sum()) - pull, *(L * z[5:])])
        return np.array([*z[:6], *(L * z[6:])]) if heavy else np.array([z[0], z[1], z[2], 1.0, z[3], z[4], 0.0, 0.0, 0.0])

    use = np.zeros((9, 8 if free_end else 9 if heavy else 5))  # how the unknowns move (shift, t0, t1, b, h, v, three weights)
    if free_end:
        use[[0, 1, 3], [0, 1, 2]], use[2, 3], use[5, 4:] = 1.0, 1 / L, -L
        use[[6, 7, 8], [5, 6, 7]] = L
    elif heavy:
        use[range(9), range(9)] = [1.0] * 6 + [L] * 3
    else:
        use[[0, 1, 2, 4, 5], range(5)] = 1.0
    loose = 1e-6 if checked_plain else 0.3
    unknown = np.array([0, 0, 0, 1.0, 1, 1, 1, 1]) if free_end else np.array([0] * 6 + [1.0] * 3) if heavy else np.zeros(5)
    sigma0 = noise if noise is not None else 1e-4 * L
    prior = unknown * sigma0 / loose
    ib = {True: 2, False: 3}[free_end] if heavy else None
    # first guesses: for some b, the pull that fits the slope of the smoothed line best
    s, t = fit.s[::10], fit.t0[::10]
    best = None
    bends = np.array([1e-6, 1e-4, 1e-2, 0.1, 1.0]) * L ** 3 if heavy else [1.0]
    cheb = np.polynomial.chebyshev
    for order in ((8,) if free_end else (4, 6, 9)):        # noise ruins the second derivative: several smoothings of the slope
        c = cheb.chebfit(2 * s / L - 1, t, order)
        curl = cheb.chebval(2 * s / L - 1, cheb.chebder(c, 2)) * 4 / L ** 2
        for b in bends:
            z = [0.0, t[0], b, 0, 0, 0, 0, 0]
            if not free_end:
                hv = np.linalg.lstsq(np.c_[np.sin(t), -np.cos(t)], b * curl + heavy * s * np.cos(t), rcond=None)[0]
                z = [0.0, t[0], t[-1], b, *hv, 0, 0, 0] if heavy else [0.0, t[0], t[-1], *hv]
            got = _least(fit, np.array(z, float), full, use, ib, prior)
            if got is not None and (best is None or got[1] < best[1]):
                best = got
    if best is None:
        raise ValueError("no resting cable fits this line: is something touching it, or are the points out of order?")
    if noise is None and heavy:                         # the weight of the loose knowledge follows the scatter of the points
        sigma0 = max(float(np.sqrt(best[1] / len(best[2]))), 1e-6 * L)
        prior = unknown * sigma0 / loose
        best = _least(fit, best[0], full, use, ib, prior) or best
    z, cost, r, J, line = best
    N, k = len(r), len(z)
    rms = float(np.sqrt(cost / N))
    if noise is not None and rms > 3 * noise:
        raise ValueError(f"the line of a free cable misses the points by {rms:.3g} mm, {rms / noise:.1f} times the stated error: something touches or loads the cable "
                         "between the points, or it is bent for good")
    if rms > 0.02 * L:
        raise ValueError(f"no resting cable fits this line (misfit {rms:.3g} mm)")
    # Two explanations of the same points: a plain cable, and one with hidden weights and a natural curve of any size
    if heavy:
        from scipy.stats import f as f_dist
        sig = noise if noise is not None else max(rms, 1e-6 * L)
        only = [f for f in (_least(fit, z0, full, use, ib, unknown * sig / 1e-6) for z0 in (z * (unknown == 0), z)) if f is not None]
        any_load = [f for f in (_least(fit, z0, full, use, ib, unknown * sig / 3) for z0 in [z] + [f[0] for f in only]) if f is not None]
        plain, loaded = min(only, key=lambda f: f[1], default=None), min(any_load + [best], key=lambda f: f[1])
        spread = _runs(loaded[2])
        noise2 = max(loaded[1] / max(N - k, 1), 0.0 if noise is None else noise ** 2, (1e-5 * L) ** 2)     # per point; computed lines have hardly any
        gain = np.inf if plain is None else (plain[1] - loaded[1]) / (noise2 * spread)
        extra, left = int((unknown > 0).sum()), max((N - k) / spread, 1.0)
        odd = gain > extra * f_dist.ppf(0.998, extra, left if noise is None else 1e6)        # more than the extra unknowns gain from the scatter of the points
        if noise is not None and plain is not None and np.sqrt(plain[1] / N) <= 1.3 * noise:
            odd = False                                    # the plain cable is within the error the user has stated
        rest = loaded[2]
        if not odd:
            spread = max(spread, _runs(plain[2]))
    else:
        spread, odd, gain, rest = _runs(r), False, 0.0, r
        noise2 = max(cost / (N - k), 0.0 if noise is None else noise ** 2)
    wave = float(np.sqrt(np.mean(rest ** 2)))
    smooth = bool(odd or (N / spread < 6 and wave > max(2e-4 * L, 0.0 if noise is None else 1.3 * noise)))
    var = max(noise2, cost / (N - k)) * spread
    J = J if prior is None else np.r_[J, np.diag(prior)]
    sc = 1 / np.maximum(np.linalg.norm(J, axis=0), 1e-300)
    u, sv, vt = np.linalg.svd(J * sc, full_matrices=False)
    cov = (vt.T / np.maximum(sv, 1e-15 * sv[0]) ** 2) @ vt * var * sc[:, None] * sc[None, :]
    why, out = [], {"bend_nmm2": None, "bend_error": None, "bend_at_most_nmm2": None, "bend_range_nmm2": None, "tension_n": None, "tension_error": None, "mass_g_per_m": None, "mass_error": None,
                    "bend_over_weight_mm3": None, "tension_over_weight_mm": None, "tension_over_bend_per_mm2": None}
    condition = ("the range holds only if no hidden weight is above about a third of the cable's own weight: a heavier one looks like a softer cable. "
                 "Take off everything that hangs on the piece (connectors, clips, tape)"
                 + (", and lay the cable loose on a desk to see whether it is straight by itself." if free_end else ".")
                 + " Once this is done, checked_plain tells the calculation so and the range gets narrower")
    if odd:
        why.append("no stiffness or tension: a plain cable does not fit this line, one with a hidden weight or a natural curve does. Take off everything that hangs on the "
    "piece, see that nothing touches it, lay it loose on a desk to see whether it is straight by itself, and take the line again"
                   + (f". Points whose errors go together over many neighbours (a smoothed line, a lens that bends lines) look the same: the plain cable misses them by "
                      f"{np.sqrt(plain[1] / N):.2g} mm; if they can be that wrong, give noise_mm and get a wider range" if plain is not None and noise is None else ""))
    elif smooth:
        why.append(f"no stiffness or tension: the line misses the points by a long wave of {wave:.3g} mm. Either something acts on the cable (a weight, a touch, a natural curve, a "
                   "stiffness that changes), or the points themselves are off by a wave: check that the camera is square to the cable and its lens is corrected")
    elif heavy:
        # 95 % range of B/w: how far it can go while all other unknowns follow (the slope at the best point alone is far too narrow here)
        up = 4 * var * (1 if free_end else 1.5)

        def worse(value, start):
            y = start.copy()
            y[ib] = value
            got = _least(fit, y, full, use, ib, prior, fixed=True)
            if got is not None and got[1] < base:
                seen.append(got)
            return got if got is not None else (start, np.inf)
        base = cost + (((prior * z) ** 2).sum() if prior is not None else 0.0)

        def edge(way):
            good, y, k = max(z[ib], 1e-9 * L ** 3), z, 1.25 ** way
            slope = -np.linalg.lstsq(np.delete(J, ib, axis=1), J[:, ib], rcond=None)[0]    # stiffness and pull move together: follow the valley
            slope = np.insert(slope, ib, 1.0)
            for _ in range(60):
                got = worse(good * k, y + slope * good * (k - 1))
                if got[1] - base > up:                     # the look ahead may have been too bold
                    other = worse(good * k, y)
                    got = other if other[1] < got[1] else got
                if got[1] - base > up:
                    lo, hi = np.log(good), np.log(good * k)
                    for _ in range(5):
                        mid = 0.5 * (lo + hi)
                        got = min((worse(np.exp(mid), y + slope * (np.exp(mid) - good)), worse(np.exp(mid), y)), key=lambda g: g[1])
                        lo, hi = (lo, mid) if got[1] - base > up else (mid, hi)
                    return float(np.exp(hi))
                slope = (got[0] - y) / (good * (k - 1))
                good, y = good * k, got[0]
                if good > 3 * L ** 3 or good < 1e-9 * L ** 3:
                    return None
            return None
        seen = []
        top, bottom = edge(1), edge(-1) or 0.0
        if seen and min(seen, key=lambda g: g[1])[1] < base - 0.25 * up:      # a deeper valley on the way: the first answer was not the best fit
            top, bottom = None, 0.0
        if free_end and tail is None:
            tail = float(np.median(np.linalg.norm(np.diff(P, axis=0), axis=1)))
        b = z[ib]
        extra = 2 * np.hypot(3 * scale, 3.4 * tail / L if free_end else 0.0)
        if top is not None:
            top = b + np.hypot(top - b, extra * b)
        bottom = max(b - np.hypot(b - bottom, extra * b), 0.0)
        eb = np.inf if top is None else (top - bottom) / 4
        h, eh = (0.0, 0.0) if free_end else (z[4], np.hypot(np.sqrt(cov[4, 4]), scale * z[4]))
        sharp = eb <= limit * abs(b)
        told = sharp and checked_plain
        hold = free_end or eh <= limit * abs(h) or (told and eh <= limit * b / L ** 2 * 10)
        if told:
            out["bend_over_weight_mm3"] = float(b)
        elif not checked_plain:
            why.append("bending stiffness: only a range is given; " + condition)
        if not sharp:
            why.append(f"bending stiffness: the weight hardly shapes this line (B/w = {b:.3g} mm3, length {L:.4g} mm); see a longer piece" if b > L ** 3 else
                       f"bending stiffness: too uncertain for one value (B/w between {bottom:.3g} and {'any value' if top is None else format(top, '.3g')} mm3): the piece hangs nearly "
                       "like a chain, or too little of it is seen. See the piece up to a free end, or a shorter one")
        if hold:
            out["tension_over_weight_mm"] = float(h)
        else:
            why.append(f"tension: H/w = {h:.3g} +- {eh:.2g} mm is too uncertain; look at a longer piece or a free end")
        if told and hold:
            out["tension_over_bend_per_mm2"] = float(h / b)
        if m is not None:
            out["mass_g_per_m"], out["mass_error"] = m, 0.0
            out["bend_at_most_nmm2"] = None if top is None else float(top * w)
            out["bend_range_nmm2"] = [float(bottom * w), out["bend_at_most_nmm2"]]
            if told:
                out["bend_nmm2"], out["bend_error"] = float(b * w), float(eb * w)
            if hold:
                out["tension_n"], out["tension_error"] = float(h * w), float(eh * w)
        elif B is not None:
            if told:
                ww = B / b
                out["mass_g_per_m"], out["mass_error"] = float(ww / (_G * 1e-9)), float(ww / (_G * 1e-9) * eb / b)
                if hold:
                    x = np.zeros(k)
                    x[ib] = -h / b ** 2
                    if not free_end:
                        x[4] = 1 / b
                    out["tension_n"], out["tension_error"] = float(h * ww), float(B * np.hypot(np.sqrt(x @ cov @ x), 2 * scale * abs(h) / b))
        else:
            why.append("newtons: a shape alone gives ratios only; give mass_g_per_m or bend_nmm2")
        if m is not None and m < 0.5:
            why.append(f"note: {m:g} g/m is as light as sewing thread; if it was meant in kg/m, multiply by 1000")
        if m is not None and B is not None:
            out["bend_given_nmm2"] = B
    else:
        h, eh = z[3], np.hypot(np.sqrt(cov[3, 3]), 2 * scale * z[3])
        v, ev = z[4], np.sqrt(cov[4, 4])
        f = np.hypot(h, v)
        ef = np.hypot(np.hypot(h * eh, v * ev) / max(f, 1e-300), 2 * scale * f)
        why.append("bending stiffness: without weight every stiffness gives the same shape")
        if ef <= limit * f:
            out["tension_over_bend_per_mm2"] = float(np.copysign(f, h * chord[0] + v * chord[1]))
            if B is not None:
                out["tension_n"], out["tension_error"] = float(out["tension_over_bend_per_mm2"] * B), float(ef * B)
            else:
                why.append("newtons: a shape alone gives ratios only; give bend_nmm2")
        else:
            why.append(f"pull: P/B = {f:.3g} +- {ef:.2g} per mm2 is too uncertain (an arc bent by its ends only has none)")
    out.update(why=why, fit_rms_mm=rms, out_of_plane_mm=away, line_mm=line, misfit_is_smooth=smooth)
    return out


def _runs(r):
    """How many neighbouring misfits go together (1 = independent): the correlation summed up to where it dies out."""
    r = r - r.mean()
    n, power = len(r), max(float(r @ r), 1e-300)
    total = 1.0
    for k in range(1, n // 2):
        c = float(r[k:] @ r[:-k]) / power * n / (n - k)
        if c < 0.05:
            break
        total += 2 * c
    return total * (1 + total / n * 2)                     # the fit has eaten a part of the long waves


def _least(fit, z, full, use, ib, prior=None, fixed=False):
    """Levenberg-Marquardt; the stiffness stays positive.  ``prior``: weights that pull unknowns to 0; ``fixed``: the stiffness is given."""
    prior = np.zeros(len(z)) if prior is None else prior
    t, lam = fit.t0, 1e-10 if fixed else 1e-3
    got = fit.residual(full(z), t)
    if got is None:
        return None
    r, J, t = got
    J = J @ use
    cost = r @ r + ((prior * z) ** 2).sum()
    for _ in range(80):
        A, g = J.T @ J + np.diag(prior ** 2), J.T @ r + prior ** 2 * z
        if fixed:
            A[ib], A[:, ib], A[ib, ib], g[ib] = 0, 0, 1, 0
        if not np.isfinite(A).all():
            return None
        D = np.maximum(np.diag(A), 1e-200)
        e = np.sqrt(D)
        d = -np.linalg.solve(A / e[:, None] / e + lam * np.eye(len(z)), g / e) / e
        y = z + d
        if ib is not None and y[ib] <= 0:
            y[ib] = 0.1 * z[ib]
        got = fit.residual(full(y), t)
        new = np.inf if got is None else got[0] @ got[0] + ((prior * y) ** 2).sum()
        if new < cost:
            small = cost - new < 1e-10 * cost and lam < 1e-2
            z, r, J, t, cost, lam = y, got[0], got[1] @ use, got[2], new, max(lam / 6, 1e-14)
            if small:
                break
        else:
            lam *= 5
            if lam > 1e8:
                break
    c, q = np.cos(t), np.sin(t)
    n0 = np.array([-np.sin(fit.t0[0]), np.cos(fit.t0[0])])
    X = fit.start + z[0] * n0 + np.stack([np.r_[0, np.cumsum(0.5 * fit.h * (y[1:] + y[:-1]))] for y in (c, q)], 1)
    return z, cost if fixed else r @ r, r, J, X
