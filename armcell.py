# -*- coding: utf-8 -*-
"""armcell — the things around a robot arm (boxes, planes, points, triangles) and how near its rods come to them.

:func:`arm_with_rods` adds a gripper or a carried part to the arm as thick rods. The things are given to
``armpath.arm_clearance`` and ``armreach.arm_reach`` as ``things=``, a mapping of names to one of

* ``{"box": (x, y, z), "pose": T}``: a solid box with these edge lengths in m, ``T`` (4 x 4) at its **centre**;
* ``{"plane": T}``: everything below the plane z = 0 of ``T`` is solid (a table top, a wall);
* ``{"points": P, "radius_m": r}``: balls round the points (M x 3) of a cloud; what lies between or behind them is not known;
* ``{"vertices": V, "faces": F}``: triangles; a closed surface is solid, an open one is only a surface.

Calculation only; nothing here moves a robot. Before a real arm moves, collisions, payload, acceleration and the safety
functions have to be checked separately.

The names in this module are provisional (:data:`PROVISIONAL`).
"""
from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

from armkin import _char_length, _check_arm, _check_poses, _finite, _positive

__all__ = ["arm_with_rods"]
PROVISIONAL = tuple(__all__)

#: The gap to a cloud is found by halving intervals to this accuracy, which is taken off: never too large, at most this much too small.
POINTS_TOL_M = 1e-5


def arm_with_rods(arm: dict, rods) -> dict:
    """The arm with a gripper or a carried part, as thick rods that move with the tip; for the gaps, not for the kinematics.

    ``rods`` is a mapping name -> ``(start, end, radius_m)`` with both ends as seen from the **tip** (z out of the tool, m), for
    example ``{"left finger": ((0.04, 0, -0.08), (0.04, 0, 0), 0.01)}``. A ball is a rod with equal ends. The arm needs a
    ``body``. A box is covered by several rods; they have to enclose it, as only they are looked at. Rods that move together are
    listed under ``fixed`` in ``arm_clearance``, not compared. Returned is a new arm. Put the tool on first (``arm_with_tool``): the rods stay
    where they are when the tip is moved later.
    """
    _check_arm(arm)
    if not arm.get("body"):
        raise ValueError("arm_with_rods: this arm has no body (see arm_preset); its links have no thickness")
    if not isinstance(rods, Mapping) or not rods:
        raise ValueError("arm_with_rods: rods must be a mapping name -> (start, end, radius_m)")
    taken = {b[0] for b in arm["body"]} | {"tool", "floor", "sheet"}
    more = []
    for name, rod in rods.items():
        if not isinstance(name, str) or name in taken:
            raise ValueError("arm_with_rods: the name %r is taken or no text" % (name,))
        if not isinstance(rod, (tuple, list)) or len(rod) != 3:
            raise ValueError("arm_with_rods: %r must be (start, end, radius_m)" % name)
        ends = np.stack([_finite("the ends of %r" % name, x, (3,)) for x in rod[:2]])
        ends = ends @ arm["tool"][:3, :3].T + arm["tool"][:3, 3]
        more.append((name, arm["n"], tuple(ends[0].tolist()), tuple(ends[1].tolist()), _positive("the radius of %r" % name, rod[2])))
    return {**arm, "body": [*arm["body"], *more], "rods": (*arm.get("rods", ()), *rods)}


# ---------------------------------------------------------------- distances of rods (their middle lines a-b)
def _segments(a, b, c, d) -> np.ndarray:
    """Distance between the segments a-b and c-d (last axis 3)."""
    u, v, r = b - a, d - c, a - c

    def dot(x, y):
        return np.sum(x * y, axis=-1)
    A, E, F, B, Cc = dot(u, u), dot(v, v), dot(v, r), dot(u, v), dot(u, r)
    A, E = np.maximum(A, 1e-18), np.maximum(E, 1e-18)
    den = A * E - B * B
    s = np.where(den > 1e-12 * A * E, np.clip((B * F - Cc * E) / np.maximum(den, 1e-300), 0, 1), 0.0)
    t = (B * s + F) / E
    s = np.where(t < 0, np.clip(-Cc / A, 0, 1), np.where(t > 1, np.clip((B - Cc) / A, 0, 1), s))
    t = np.clip(t, 0, 1)
    return np.linalg.norm(r + s[..., None] * u - t[..., None] * v, axis=-1)


def _to_box(a, b, T, half):
    """Distance of segments to a solid box, 0 inside. Its square is a parabola between the places where a side is crossed."""
    a, b = ((x - T[:3, 3]) @ T[:3, :3] for x in (a, b))
    u = b - a
    with np.errstate(divide="ignore", invalid="ignore"):
        cuts = np.concatenate([(half - a) / u, (-half - a) / u], axis=1)
    cuts = np.sort(np.concatenate([np.zeros((len(a), 1)), np.clip(np.nan_to_num(cuts, nan=0.0, posinf=0.0, neginf=0.0), 0, 1),
                                   np.ones((len(a), 1))], axis=1), axis=1)
    t0, t1 = cuts[:, :-1], cuts[:, 1:]
    mid = a[:, None] + (0.5 * (t0 + t1))[..., None] * u[:, None]
    side = np.where(mid > half, 1.0, np.where(mid < -half, -1.0, 0.0))    # outside of which faces, in each piece
    num = np.sum((side * half - np.abs(side) * a[:, None]) * u[:, None], axis=2)
    den = np.sum(np.abs(side) * u[:, None] ** 2, axis=2)
    t = np.clip(np.where(den > 0, num / np.where(den > 0, den, 1.0), t0), t0, t1)
    p = a[:, None] + t[..., None] * u[:, None]
    return np.linalg.norm(np.maximum(np.abs(p) - half, 0.0), axis=2).min(axis=1)


def _workers(n):
    return 6 if n > 2000 else 1                        # starting threads takes longer than a few questions


def _to_points(a, b, tree):
    """Distance of segments to a cloud. No point lies inside the ball round a place on the rod that touches the nearest one;
    two neighbouring balls so give a lower limit between them, and only pieces that can still win are halved."""
    n, u = len(a), b - a
    length = np.linalg.norm(u, axis=1)

    def look(i, t):
        return tree.query(a[i] + t[:, None] * u[i], workers=_workers(len(i)))[0]
    k = 9
    i = np.repeat(np.arange(n), k)
    t = np.tile(np.linspace(0, 1, k), n)
    g = look(i, t).reshape(n, k)
    best = g.min(axis=1)
    i = np.repeat(np.arange(n), k - 1)
    t0, t1 = (np.tile(np.linspace(0, 1, k)[s], n) for s in (slice(0, -1), slice(1, None)))
    g0, g1 = g[:, :-1].ravel(), g[:, 1:].ravel()
    while len(i):
        h = np.maximum((t1 - t0) * length[i], 1e-300)
        x = (g0 ** 2 - g1 ** 2 + h * h) / (2 * h)
        ring = g0 ** 2 - x * x
        low = np.where((x >= 0) & (x <= h) & (ring > 0), np.sqrt(np.maximum(ring, 0)), np.maximum((g0 + g1 - h) / 2, 0))
        go = (low < best[i] - POINTS_TOL_M) & (h > POINTS_TOL_M)
        i, t0, t1, g0, g1 = i[go], t0[go], t1[go], g0[go], g1[go]
        if not len(i):
            break
        tm = 0.5 * (t0 + t1)
        gm = look(i, tm)
        np.minimum.at(best, i, gm)
        i, t0, t1, g0, g1 = (np.concatenate(p) for p in ((i, i), (t0, tm), (tm, t1), (g0, gm), (gm, g1)))
    return np.maximum(best - POINTS_TOL_M, 0.0)


def _to_triangle(a, b, P):
    """Distance of segments a-b (N, 3) to triangles P (N, 3, 3), 0 where they cross."""
    d = np.min([_segments(a, b, P[:, k], P[:, (k + 1) % 3]) for k in range(3)], axis=0)
    e0, e1 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
    m = np.cross(e0, e1)
    size = np.linalg.norm(m, axis=1)
    flat = size <= 1e-14 * np.maximum((e0 ** 2).sum(1) + (e1 ** 2).sum(1), 1e-300)
    m = m / np.where(flat, 1.0, size)[:, None]

    def inside(p):
        ok = ~flat
        for k in range(3):
            ok = ok & (np.sum(np.cross(P[:, (k + 1) % 3] - P[:, k], p - P[:, k]) * m, axis=1) >= 0)
        return ok
    ha, hb = (np.sum((x - P[:, 0]) * m, axis=1) for x in (a, b))
    for x, h in ((a, ha), (b, hb)):                    # an end above the triangle
        d = np.where(inside(x), np.minimum(d, np.abs(h)), d)
    s = np.where(ha * hb < 0, ha / np.where(ha == hb, 1.0, ha - hb), 0.0)
    return np.where((ha * hb < 0) & inside(a + s[:, None] * (b - a)), 0.0, d)


def _winding(p, tri):
    """How often a closed surface goes round the points: about 0 outside, +-1 inside."""
    out = np.empty(len(p))
    step = max(1, int(2e6) // len(tri))
    for k in range(0, len(p), step):
        A, B, C = (tri[None, :, j] - p[k:k + step, None] for j in range(3))
        la, lb, lc = (np.linalg.norm(x, axis=2) for x in (A, B, C))
        det = np.sum(A * np.cross(B, C), axis=2)
        den = la * lb * lc + np.sum(A * B, 2) * lc + np.sum(B * C, 2) * la + np.sum(C * A, 2) * lb
        out[k:k + step] = np.arctan2(det, den).sum(axis=1) / (2 * math.pi)
    return out


def _crossed(p, tri):
    """Is one of six rays from each point crossed by an odd number of triangles? Needs no order of the corners. For a surface without
    gaps all six agree; for one that cannot be told they may not, and "inside" is then the safe answer."""
    out = np.zeros(len(p), bool)
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    step = max(1, int(2e6) // len(tri))
    for u in ((.5377, .8339, .1247), (-.6532, .2719, .7067), (.2113, -.5839, .7838)):      # along no edge that is likely
        h = np.cross(u, e2)
        det = np.sum(e1 * h, axis=1)
        f = np.where(np.abs(det) > 1e-300, 1 / np.where(det == 0, 1.0, det), 0.0)
        for k in range(0, len(p), step):
            s = p[k:k + step, None] - tri[None, :, 0]
            x = f * np.sum(s * h, axis=2)
            c = np.cross(s, e1)
            y = f * (c @ np.array(u))
            t = f * np.sum(c * e2, axis=2)
            hit = (f != 0) & (x >= 0) & (y >= 0) & (x + y <= 1)
            for way in (t > 0, t < 0):
                out[k:k + step] |= (hit & way).sum(axis=1) % 2 == 1
    return out


def _solid(F, tri) -> tuple[list, list]:
    """The closed parts of a surface, each as ("turned", triangles) or ("any", triangles), and what cannot be told of its inside.

    Triangles with the same corners are taken once, however they are turned: faces given from both sides, or twice. What hangs
    together by its edges is a part. It has an inside if no edge is left over. If all its faces are turned alike the winding number
    tells what is inside, else the number of faces on the way out."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    good = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0])
    F, tri = F[good], tri[good]
    if not len(F):
        return [], ["the surface has no area, so there is no inside"]
    order = np.argsort(F, axis=1)
    side = np.where(((order[:, 1] - order[:, 0]) % 3) == 1, 1, -1)     # turned like its sorted corners, or the other way
    _, first, same = np.unique(np.sort(F, axis=1), axis=0, return_index=True, return_inverse=True)
    net = np.bincount(same.reshape(-1), side, len(first)) != 0         # 0: as often from one side as from the other
    F, tri = F[first], tri[first]
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]).astype(np.int64)
    of = np.tile(np.arange(len(F)), 3)
    way = np.where(E[:, 0] < E[:, 1], 1, -1)
    edge = np.unique(np.sort(E, axis=1), axis=0, return_inverse=True)[1].reshape(-1)
    n = edge.max() + 1
    N, part = connected_components(coo_matrix((np.ones(len(of)), (of, len(F) + edge)), shape=(len(F) + n,) * 2), directed=False)
    part = part[:len(F)]
    out, said, open_, odd, turned = [], [], False, False, []

    def used(keep):                                    # per edge: how many triangles, and do their directions cancel
        k = keep[of]
        return np.bincount(edge[k], minlength=n), np.bincount(edge[k], way[k], n)
    for c in np.unique(part):
        mine = part == c
        count, sum_ = used(mine)
        if (count == 1).any():
            open_ = True
            continue
        if not (count % 2).any():
            alike = not sum_.any()
            out.append(("turned" if alike else "any", tri[mine]))
        else:                                          # walls between chambers, given from both sides, may be left out ...
            skin = mine & net
            count, sum_ = used(skin)
            if skin.any() and not sum_.any() and (np.abs(_winding(tri[mine & ~net].mean(axis=1), tri[skin])) > 0.5).all():
                alike = True
                out.append(("turned", tri[skin]))
            else:                                      # ... if what remains goes round them
                odd, alike = True, False
                out.append(("any", tri[mine]))
        if alike:
            x = out[-1][1]
            x = x - x[0, 0]
            turned.append((np.sign(np.sum(x[:, 0] * np.cross(x[:, 1], x[:, 2]))), x.min(axis=(0, 1)) + out[-1][1][0, 0], x.max(axis=(0, 1)) + out[-1][1][0, 0]))
    if open_:
        said.append("the surface is not closed, so its inside is not known" if not out else
                    "a part of the surface is not closed, so the inside of that part is not known")
    if odd:
        said.append("faces meet so that inside and outside cannot be told for certain; places that may be inside count as inside")
    if any(s != t and (a <= d).all() and (c <= b).all() for i, (s, a, b) in enumerate(turned) for t, c, d in turned[i + 1:]):
        said.append("closed parts that are turned opposite ways overlap: a hollow, or faces turned by mistake; both count as solid")
    return out, said


def _units(arm, things) -> list:
    """Notes on things whose size or place does not fit the length of the arm: most likely mm instead of m."""
    reach, base = _char_length(arm), np.asarray(arm.get("base", np.eye(4)))[:3, 3]
    out = []
    for name, x in things.items():
        if x["kind"] == "box":
            size, away = 2 * x["half"].max(), np.linalg.norm(x["pose"][:3, 3] - base) - np.linalg.norm(x["half"])
        elif x["kind"] == "plane":
            size, away = 0.0, abs((x["pose"][:3, 3] - base) @ x["pose"][:3, 2])
        else:
            P = x["tree"].data if x["kind"] == "points" else x["tri"].reshape(-1, 3)
            size, away = max(np.ptp(P, axis=0).max(), 2 * x.get("radius", 0.0)), np.linalg.norm(np.clip(base, P.min(axis=0), P.max(axis=0)) - base)
        if max(size, away) > 50 * reach:
            out.append("%s: %.3g m large, %.3g m away, but the arm reaches about %.2g m; lengths are in metres, not mm" % (name, size, max(away, 0), reach))
    for name, _, a, b, r in arm.get("body") or ():
        if max(np.linalg.norm(a), np.linalg.norm(b), r) > 50 * reach:
            out.append("%s: this part is much larger than the arm, which reaches about %.2g m; lengths are in metres, not mm" % (name, reach))
    return out


def _to_mesh(a, b, thing):
    """Distance of segments to triangles; 0 inside a closed surface."""
    tri, tree, mid, rad = thing["tri"], thing["tree"], thing["mid"], thing["rad"]
    # short pieces: the ball that holds all triangles worth asking is then small
    length = np.linalg.norm(b - a, axis=1)
    cut = np.maximum(np.ceil(length / 0.05), 1).astype(int)
    rod = np.repeat(np.arange(len(a)), cut)
    k = np.arange(len(rod)) - np.repeat(np.cumsum(cut) - cut, cut)
    u = (b - a)[rod] / cut[rod][:, None]
    p, half = a[rod] + k[:, None] * u, 0.5 * (length / cut)[rod]
    centre = p + 0.5 * u
    far, first = tree.query(centre, workers=_workers(len(centre)))
    out = np.full(len(a), np.inf)
    np.minimum.at(out, rod, _to_triangle(p, p + u, tri[first]))
    # a piece can only win if the nearest middle of a triangle is within reach
    ask = np.flatnonzero((far <= out[rod] + half + rad.max() + 1e-12) & (out[rod] > 0))
    for c in range(0, len(ask), 1024):
        m = ask[c:c + 1024]
        m = m[out[rod[m]] > 0]
        near = tree.query_ball_point(centre[m], (out[rod[m]] + half[m]) * (1 + 1e-9) + rad.max() + 1e-12, workers=_workers(len(m)))
        i = np.repeat(m, [len(x) for x in near])
        f = np.fromiter((j for x in near for j in x), np.int64, len(i))
        go = _segments(p[i], p[i] + u[i], mid[f], mid[f]) - rad[f] <= out[rod[i]] + 1e-12
        i, f = i[go], f[go]
        for g in range(0, len(i), 400_000):
            j = slice(g, g + 400_000)
            np.minimum.at(out, rod[i[j]], _to_triangle(p[i[j]], p[i[j]] + u[i[j]], tri[f[j]]))
    for how, part in thing["solid"]:                   # a rod that crosses nothing is inside with both ends or with none
        lo, hi = part.min(axis=(0, 1)), part.max(axis=(0, 1))
        ask = np.flatnonzero((out > 0) & (a >= lo).all(1) & (a <= hi).all(1))
        if len(ask):
            inside = np.abs(_winding(a[ask], part)) > 0.5 if how == "turned" else _crossed(a[ask], part)
            out[ask[inside]] = 0.0
    return out


# ---------------------------------------------------------------- the things
_KINDS = {"box": {"box", "pose"}, "plane": {"plane"}, "points": {"points", "radius_m"}, "vertices": {"vertices", "faces"}}


def _check_things(things) -> tuple[dict, list]:
    """The things in a form that can be asked quickly, and what they do not tell. Checked things pass unchanged."""
    if isinstance(things, _Things):
        return things, things.notes
    if not isinstance(things, Mapping):
        raise ValueError("things must be a mapping name -> thing, got %s" % type(things).__name__)
    from scipy.spatial import cKDTree
    out = _Things()
    for name, x in things.items():
        if not isinstance(name, str) or not isinstance(x, Mapping):
            raise ValueError("things: each needs a name (text) and a mapping, got %r: %s" % (name, type(x).__name__))
        kind = [k for k in _KINDS if k in x]
        if len(kind) != 1 or set(x) - _KINDS[kind[0]]:
            raise ValueError("things[%r] has the keys %s; one of %s is needed" % (
                name, sorted(map(str, x)), ", ".join(str(sorted(v)) for v in _KINDS.values())))
        kind = kind[0]
        lost = _KINDS[kind] - set(x) - {"radius_m"}
        if lost:
            raise ValueError("things[%r]: %s is missing" % (name, ", ".join(sorted(lost))))
        what = "things[%r][%%r]" % name
        if kind == "box":
            size = _finite(what % "box", x["box"], (3,))
            if not (size > 0).all():
                raise ValueError("%s must be three edge lengths above 0, got %s" % (what % "box", size))
            out[name] = {"kind": kind, "pose": _check_poses(what % "pose", x["pose"])[0][0], "half": size / 2}
        elif kind == "plane":
            out[name] = {"kind": kind, "pose": _check_poses(what % "plane", x["plane"])[0][0]}
        elif kind == "points":
            P = _finite(what % "points", x["points"])  # nan is refused: leave such pixels out before
            if P.ndim != 2 or P.shape[1] != 3 or not len(P):
                raise ValueError("%s must be (M, 3) with at least one point, got %s" % (what % "points", P.shape))
            r = 0.0 if x.get("radius_m") is None else _positive(what % "radius_m", x["radius_m"])
            out[name] = {"kind": kind, "tree": cKDTree(P), "radius": r}
            out.notes.append("%s: only the points are known, not what lies between or behind them" % name)
        else:
            V, F = _finite(what % "vertices", x["vertices"]), np.asarray(x["faces"])
            if V.ndim != 2 or V.shape[1] != 3 or F.ndim != 2 or F.shape[1] != 3 or not len(F) or F.dtype.kind not in "iu":
                raise ValueError("things[%r]: vertices must be (V, 3) and faces (F, 3) whole numbers" % name)
            if F.min() < 0 or F.max() >= len(V):
                raise ValueError("things[%r]: faces speak of vertices that do not exist" % name)
            tri = V[F]
            mid = tri.mean(axis=1)
            solid, said = _solid(np.unique(V, axis=0, return_inverse=True)[1].reshape(-1)[F], tri)
            out[name] = {"kind": "mesh", "tri": tri, "solid": solid, "mid": mid, "tree": cKDTree(mid),
                         "rad": np.linalg.norm(tri - mid[:, None], axis=2).max(axis=1)}
            out.notes += ["%s: %s" % (name, x) for x in said]
    return out, out.notes


class _Things(dict):
    """Checked things."""

    def __init__(self):
        super().__init__()
        self.notes = []


def _to_thing(a, b, thing) -> np.ndarray:
    """Distance of segments (N, 3) to a checked thing, without the radius of the rod."""
    kind = thing["kind"]
    if kind == "plane":
        T = thing["pose"]
        return np.minimum((a - T[:3, 3]) @ T[:3, 2], (b - T[:3, 3]) @ T[:3, 2])
    if kind == "box":
        return _to_box(a, b, thing["pose"], thing["half"])
    if kind == "points":
        return _to_points(a, b, thing["tree"]) - thing["radius"]
    return _to_mesh(a, b, thing)
