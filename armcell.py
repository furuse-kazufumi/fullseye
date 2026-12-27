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

__all__ = ["arm_with_rods", "arm_attach", "arm_grasp", "arm_release"]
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
    taken = {b[0] for b in arm["body"]} | {"tool", "floor", "sheet"} | set(arm.get("attached", ()))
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
def arm_attach(arm: dict, name: str, shape, pose, *, touch=(), slip_m: float = 0.0, slip_deg: float = 0.0, fit_m: float = 0.008) -> dict:
    """The arm holding a part: a box, a cloud of points or a surface that moves with the tip and is compared like the arm itself.

    ``shape`` is ``{"box": (a, b, c)}``, ``{"points": P, "radius_m": r}`` or ``{"vertices": V, "faces": F}`` in the frame of the part, ``pose`` (4 x 4)
    this frame as seen from the **tip**. ``touch`` names the parts of the arm that may touch it: the fingers. It is compared with
    everything else, the line of the ``tool`` too, the things in the cell, the floor and the arm; ``leave_out`` and ``leaving`` accept its ``name``.

    Inside, the part becomes thick rods that **enclose** it: never smaller, and at most ``oversize_m`` larger on any side. ``fit_m`` is
    what is aimed at; a small value gives more rods, which takes longer. The inside of an open surface or behind a cloud stays unknown.

    ``slip_m`` and ``slip_deg`` say how far the part may sit off its place in the hand: any shift up to ``slip_m`` and any turn up to
    ``slip_deg`` about the tip. The rods grow by as much as each place of the part can move, so the ends of a long part grow most.

    A tool that is put on later (``arm_with_tool``) does not move the part: it stays where it is on the last link, and ``pose`` follows the new tip.

    Returned is a new arm; ``arm["attached"][name]`` has ``shape``, ``pose``, ``link``, ``link_pose`` (the part as seen from that link), ``touch``, ``rods``, ``oversize_m`` (without the slip) and
    ``slip_extra_m`` (the largest growth). The **weight** is not looked at: payload and the forces in the joints have to be checked elsewhere.
    """
    _check_arm(arm)
    held = dict(arm.get("attached", {}))
    parts = {b[0] for b in arm.get("body") or ()}
    if not isinstance(name, str) or not name or name in parts | set(held) | {"tool", "floor", "sheet"}:
        raise ValueError("arm_attach: the name %r is taken or no text" % (name,))
    if not isinstance(shape, Mapping) or "plane" in shape:
        raise ValueError("arm_attach: shape must be {'box': ...}, {'points': ...} or {'vertices': ..., 'faces': ...}")
    if "pose" in shape:
        raise ValueError("arm_attach: the pose belongs in pose=, as seen from the tip")
    T = _check_poses("pose", pose)[0][0]
    touch = (touch,) if isinstance(touch, str) else tuple(touch)
    odd = [t for t in touch if t not in parts | {"tool"} and not (isinstance(t, str) and t.startswith("joint "))]
    if odd:
        raise ValueError("arm_attach: touch names %s; the parts are %s" % (odd, tuple(parts)))
    slip, turn = float(_finite("slip_m", slip_m, ())), math.radians(float(_finite("slip_deg", slip_deg, ())))
    if slip < 0 or not 0 <= turn <= math.pi:
        raise ValueError("arm_attach: slip_m must not be negative and slip_deg must be from 0 to 180")
    checked = _check_things({name: {**shape, "pose": np.eye(4)} if "box" in shape else shape})[0][name]
    rods, over = _enclose(checked, _positive("fit_m", fit_m))
    out, most = [], 0.0
    for a, b, r in rods:
        a, b = a @ T[:3, :3].T + T[:3, 3], b @ T[:3, :3].T + T[:3, 3]
        k = max(1, math.ceil(np.linalg.norm(b - a) / 0.05)) if turn else 1      # short pieces: each grows by what it can swing
        at = a + np.linspace(0, 1, k + 1)[:, None] * (b - a)
        for u, v in zip(at[:-1], at[1:]):
            more = slip + 2 * math.sin(turn / 2) * (max(np.linalg.norm(u), np.linalg.norm(v)) + r)
            most = max(most, more)
            ends = [tuple((x @ arm["tool"][:3, :3].T + arm["tool"][:3, 3]).tolist()) for x in (u, v)]
            out.append(("%s %d" % (name, len(out)), arm["n"], *ends, float(r + more)))
    held[name] = {"shape": dict(shape), "pose": T, "link": arm["n"], "link_pose": arm["tool"] @ T, "touch": touch, "rods": tuple(out), "oversize_m": float(over), "slip_extra_m": float(most)}
    return {**arm, "attached": held}


def arm_grasp(arm: dict, things, name: str, q_rad, *, touch=(), slip_m: float = 0.0, slip_deg: float = 0.0, fit_m: float = 0.008) -> dict:
    """The moment of gripping: a thing in the cell stops being one and becomes a part of the arm, just where it is.

    ``things`` as for ``arm_clearance``, ``name`` the one that is gripped, ``q_rad`` (n) where the arm stands. The other arguments are those of
    :func:`arm_attach`. Returned: ``arm`` (now holding it) and ``things`` (without it), for the motions that follow."""
    from armkin import arm_fk
    if not isinstance(things, Mapping) or name not in things:
        raise ValueError("arm_grasp: there is no thing %r; there are %s" % (name, tuple(things) if isinstance(things, Mapping) else things))
    q = _finite("q_rad", q_rad, (arm["n"],))
    x = dict(things[name])
    pose = np.linalg.inv(arm_fk(arm, q)["tip"]) @ _check_poses("pose", x.pop("pose", np.eye(4)))[0][0]
    pose[3] = 0, 0, 0, 1
    return {"arm": arm_attach(arm, name, x, pose, touch=touch, slip_m=slip_m, slip_deg=slip_deg, fit_m=fit_m),
            "things": {k: v for k, v in things.items() if k != name}}


def arm_release(arm: dict, things, name: str, q_rad) -> dict:
    """The moment of letting go: what the arm holds becomes a thing in the cell again, where the arm has brought it.

    Returned: ``arm`` (without it) and ``things`` (with it, at the place it has with the arm at ``q_rad``), for the motions that follow. It
    is taken to stay there: nothing falls or tips over in this calculation."""
    from armkin import arm_fk
    if name not in arm.get("attached", {}):
        raise ValueError("arm_release: the arm does not hold %r; it holds %s" % (name, tuple(arm.get("attached", ()))))
    if name in (things or {}):
        raise ValueError("arm_release: there is already a thing %r in the cell" % name)
    held = dict(arm["attached"])
    x = held.pop(name)
    T = arm_fk(arm, _finite("q_rad", q_rad, (arm["n"],)))["link_poses"][x["link"] - 1] @ x["link_pose"]      # whatever tool is on now
    back = dict(x["shape"])
    if "box" in back:
        back["pose"] = T
    else:
        key = "points" if "points" in back else "vertices"
        back[key] = np.asarray(back[key], float) @ T[:3, :3].T + T[:3, 3]
    return {"arm": {**arm, "attached": held}, "things": {**(things or {}), name: back}}


def _enclose(thing, fit) -> tuple[list, float]:
    """Rods (start, end, radius) that together hold all of a checked thing, and how far they stick out of it at most."""
    if thing["kind"] == "box":
        size = 2 * thing["half"]
        k = int(np.argmax(size))
        i, j = (k + 1) % 3, (k + 2) % 3
        # square cells of width s, rods that end s/2 before the face: 0.366 s sticks out on every side
        n = [max(1, math.ceil(size[m] * (math.sqrt(3) - 1) / 2 / fit - 1e-9)) for m in (i, j)]
        s = np.array([size[i] / n[0], size[j] / n[1]])
        e = min(s.min(), size[k]) / 2
        r = math.sqrt(e * e + (s @ s) / 4) * (1 + 1e-12)
        out = []
        for x in range(n[0]):
            for y in range(n[1]):
                p = np.zeros(3)
                p[i], p[j] = (x + .5) * s[0] - size[i] / 2, (y + .5) * s[1] - size[j] / 2
                a, b = p.copy(), p.copy()
                a[k], b[k] = e - size[k] / 2, size[k] / 2 - e
                out.append((a, b, r))
        return out, r - e
    from scipy.spatial import cKDTree
    solid = None
    if thing["kind"] == "points":
        P, more = thing["tree"].data, thing["radius"]
    else:                                              # corners of triangles cut small: no place is further than h / sqrt(3) from one
        tri, h = thing["tri"], fit / 2
        while True:
            edge = np.linalg.norm(tri - np.roll(tri, -1, axis=1), axis=2)
            big = edge.max(axis=1) > h
            if not big.any():
                break
            if len(tri) > 2_000_000:
                raise ValueError("arm_attach: this surface is too large for fit_m = %g; take a larger one" % fit)
            t = tri[big]
            m = (t + np.roll(t, -1, axis=1)) / 2
            tri = np.concatenate([tri[~big], *(np.stack(x, 1) for x in ((t[:, 0], m[:, 0], m[:, 2]), (t[:, 1], m[:, 1], m[:, 0]),
                                                                        (t[:, 2], m[:, 2], m[:, 1]), (m[:, 0], m[:, 1], m[:, 2])))])
        P, more, solid = np.unique(tri.reshape(-1, 3), axis=0), h / math.sqrt(3), thing if thing["solid"] else None
    mid = P.mean(axis=0)
    own = np.linalg.svd(P[:: max(1, len(P) // 100_000)] - mid, full_matrices=False)[2] if len(P) > 3 else np.eye(3)
    own = own if own.shape == (3, 3) else np.eye(3)
    A = min((np.eye(3), own), key=lambda A: np.prod(np.ptp((P - mid) @ A.T, axis=0) + 1e-3))
    X = (P - mid) @ A.T
    X = X[:, np.argsort(-np.ptp(X, axis=0), kind="stable")]
    A = A[np.argsort(-np.ptp((P - mid) @ A.T, axis=0), kind="stable")]
    lo, span = X.min(axis=0), np.ptp(X, axis=0)
    n = np.maximum(np.ceil(span[1:] * .366 / fit - 1e-9), 1).astype(int)
    s = np.maximum(span[1:] / n, 1e-9)
    cell = np.minimum(((X[:, 1:] - lo[1:]) / s).astype(int), n - 1)
    key = cell[:, 0] * n[1] + cell[:, 1]
    order = np.lexsort((X[:, 0], key))
    X, key = X[order], key[order]
    out = []
    for x in np.split(X, np.flatnonzero(np.diff(key)) + 1):
        cut = np.flatnonzero(np.diff(x[:, 0]) > max(2 * fit, 2.1 * s.max()))      # nothing there: two rods ...
        if solid is not None and len(cut):             # ... unless that is the inside of something solid
            t = np.stack([(x[cut] + (x[cut + 1] - x[cut]) * f) for f in (.25, .5, .75)]).reshape(-1, 3) @ A + mid
            full = (_to_thing(t, t, solid) == 0).reshape(3, -1).any(axis=0)
            cut = cut[~full]
        for y in np.split(x, cut + 1):
            flat = (y[:, 1:].min(axis=0) + y[:, 1:].max(axis=0)) / 2
            side = np.linalg.norm(y[:, 1:] - flat, axis=1).max()
            a, b = y[0, 0], y[-1, 0]
            e = min((b - a) / 2, max(side / math.sqrt(2), 0.0))
            r = math.sqrt(side ** 2 + e ** 2) * (1 + 1e-12) + more
            out.append((np.array([a + e, *flat]) @ A + mid, np.array([b - e, *flat]) @ A + mid, max(r, 1e-6)))
    # how far the rods stick out: places on their skin, less than ``slack`` from any other, and their distance to the part
    tree, over, ball = cKDTree(P), 0.0, _ball()
    ring = np.linspace(0, 2 * math.pi, 64, endpoint=False)
    for a, b, r in out:
        long = float(np.linalg.norm(b - a))
        k = max(1, math.ceil(long / (fit / 2)))
        q = [a + r * ball, b + r * ball]
        if long > 0:
            u = np.linalg.svd((b - a)[None] / long)[2][1:]
            q.append(((a + np.linspace(0, 1, k + 1)[:, None] * (b - a))[:, None] + r * (np.cos(ring)[:, None] * u[0] + np.sin(ring)[:, None] * u[1])).reshape(-1, 3))
        q = np.concatenate(q)
        away, slack = tree.query(q)[0], max(0.08 * r, long / k / 2 + 0.05 * r)
        if solid is not None:                          # what lies inside does not stick out
            away = _outside_of(q, away, more, solid, over - slack)
        over = max(over, float(away.max(initial=0.0)) + slack)
    return out, over - (thing["radius"] if thing["kind"] == "points" else 0.0)


def _outside_of(q, away, h, solid, enough) -> np.ndarray:
    """The largest distance of places ``q`` from a solid (as an array of one or none). ``away`` is that from its skin, at most ``h`` too
    large. Around a place inside, everything nearer than the skin is inside too, so few places have to be asked."""
    best = max(enough, 0.0)
    while True:
        go = away > best
        q, away = q[go], away[go]
        if not len(q):
            return np.array([best])
        i = int(np.argmax(away))
        d = float(_to_thing(q[i:i + 1], q[i:i + 1], solid)[0])
        if d > 0:
            best = max(best, d)
            away[i] = -1.0
        else:
            away[np.linalg.norm(q - q[i], axis=1) <= max(away[i] - h, 0.0)] = -1.0


def _ball() -> np.ndarray:
    """1200 directions; none is further than 0.08 from one of them."""
    k = np.arange(1200) + .5
    z, t = 1 - 2 * k / 1200, math.pi * (1 + math.sqrt(5)) * k
    return np.stack([np.sqrt(1 - z * z) * np.cos(t), np.sqrt(1 - z * z) * np.sin(t), z], axis=1)


def _by_name(arm, pairs) -> list:
    """Pairs (part, thing), with the name of a held part standing for all of its rods."""
    held = arm.get("attached", {})
    return [(r[0], p[1]) for p in pairs for r in (held[p[0]]["rods"] if p[0] in held else ((p[0],),))]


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


def _to_skin(p, tri) -> np.ndarray:
    """Distance of places (N, 3) to the nearest of some triangles, every one asked."""
    out = np.full(len(p), np.inf)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    size = np.linalg.norm(n, axis=1)
    tri, n = tri[size > 0], n[size > 0] / size[size > 0, None]
    for s in range(0, len(p), max(1, 200_000 // len(tri))):
        x = p[s:s + max(1, 200_000 // len(tri))]
        best, over = np.full((len(x), len(tri)), np.inf), np.ones((len(x), len(tri)), bool)
        for k in range(3):
            a, d = tri[:, k], tri[:, (k + 1) % 3] - tri[:, k]
            at = x @ d.T - np.sum(a * d, axis=1)
            t = np.clip(at / np.sum(d * d, axis=1), 0, 1)
            w = [x[:, i, None] - a[:, i] - t * d[:, i] for i in range(3)]
            np.minimum(best, w[0] ** 2 + w[1] ** 2 + w[2] ** 2, out=best)
            m = np.cross(n, d)                         # in the plane, to the inside of this edge
            over &= x @ m.T - np.sum(a * m, axis=1) >= 0
        flat = np.abs(x @ n.T - np.sum(tri[:, 0] * n, axis=1))
        out[s:s + len(x)] = np.where(over, flat, np.sqrt(best)).min(axis=1)
    return out


def _sunk(a, b, thing) -> np.ndarray:
    """How deep segments (N, 3) reach into a thing: the largest distance of their places inside to its surface. 0 where the distance alone
    says it (planes, balls) and for a surface without an inside. It changes no faster than the ends of the segment move."""
    out = np.zeros(len(a))
    if thing["kind"] == "box":
        R, p = thing["pose"][:3, :3], thing["pose"][:3, 3]
        a, d = (a - p) @ R, (b - a) @ R
        c = np.concatenate([thing["half"] - a, thing["half"] + a], axis=1)     # room to the six sides, c + t m
        m = np.concatenate([-d, d], axis=1)
        i, k = np.triu_indices(6, 1)                   # the least of six lines is largest at an end or where two of them meet
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (c[:, k] - c[:, i]) / (m[:, i] - m[:, k])
        t = np.concatenate([np.clip(np.where(np.isfinite(t), t, 0.0), 0, 1), np.zeros((len(a), 1)), np.ones((len(a), 1))], axis=1)
        return np.maximum((c[:, None] + t[..., None] * m[:, None]).min(axis=2).max(axis=1), 0.0)
    if thing["kind"] != "mesh" or not thing["solid"]:
        return out
    skin, tri = {**thing, "solid": []}, thing["tri"]
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    row, lo, hi = [], [], []                           # pieces between two crossings of the surface
    for n in range(len(a)):
        d = b[n] - a[n]
        h, s = np.cross(d, e2), a[n] - tri[:, 0]
        det, c = np.sum(e1 * h, axis=1), np.cross(s, e1)
        with np.errstate(divide="ignore", invalid="ignore"):
            x, y, t = np.sum(s * h, axis=1) / det, c @ d / det, np.sum(c * e2, axis=1) / det
            hit = (np.abs(det) > 1e-300) & (x >= -1e-9) & (y >= -1e-9) & (x + y <= 1 + 1e-9) & (t > 0) & (t < 1)
        cut = np.unique(np.concatenate([[0.0], t[hit], [1.0]]))
        row += [n] * (len(cut) - 1)
        lo += cut[:-1].tolist()
        hi += cut[1:].tolist()
    row, lo, hi = np.array(row, int), np.array(lo), np.array(hi)
    mid = a[row] + ((lo + hi) / 2)[:, None] * (b - a)[row]
    go = np.flatnonzero(_to_mesh(mid, mid, thing) <= 0) if len(row) else row
    row, lo, hi = row[go], lo[go], hi[go]
    for _ in range(3 if len(row) else 0):              # the deepest place of each, ever finer
        t = lo[:, None] + (hi - lo)[:, None] * np.linspace(0, 1, 9)
        q = (a[row][:, None] + t[..., None] * (b - a)[row][:, None]).reshape(-1, 3)
        far = (_to_mesh(q, q, skin) if len(tri) > 2000 else _to_skin(q, tri)).reshape(t.shape)
        k, n = far.argmax(axis=1), np.arange(len(row))
        np.maximum.at(out, row, far[n, k])
        lo, hi = t[n, np.maximum(k - 1, 0)], t[n, np.minimum(k + 1, 8)]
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
