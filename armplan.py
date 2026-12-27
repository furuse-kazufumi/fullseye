# -*- coding: utf-8 -*-
"""armplan — is a whole motion of a robot arm free, also between its points, and a way round the things that stand there.

:func:`arm_motion_clearance` gives the smallest gap along a motion together with a value below which it cannot fall anywhere,
:func:`arm_free_path` looks for joint values from where the arm stands to a goal without touching anything. The things are
those of :mod:`armcell`, the thick rods those of ``armpath.arm_clearance``.

Calculation only; nothing here moves a robot. "Free" is said of the rods and the things that were given and of nothing else.
Before a real arm moves, collisions, payload, acceleration and the safety functions have to be checked separately.

The names in this module are provisional (:data:`PROVISIONAL`).
"""
from __future__ import annotations

import math

import numpy as np

from armcell import _check_things
from armkin import _char_length, _check_arm, _check_q, _finite, _positive
from armpath import _gap_rows

__all__ = ["arm_motion_clearance", "arm_free_path"]
PROVISIONAL = tuple(__all__)


class _Cell:
    """Gaps of one arm among fixed things, one column per pair, and how fast each can shrink.

    When joint j moves by dq, no place on a rod moves further than its largest distance from the axis times dq. Summed over the
    joints between the two partners this is the most the gap can change; ``rate`` (pairs x joints) holds these distances.
    """

    def __init__(self, arm, floor_z_m, things, leave_out, mounted, tool_radius_m, radius_m, slide_to):
        self.arm, self.args = arm, (floor_z_m, None, None, tool_radius_m, radius_m, mounted,
                                    None if things is None else _check_things(things)[0], leave_out)
        lim, slide, L = arm["limits"], arm["prismatic"], _char_length(arm)
        lo = np.where(np.isfinite(lim[:, 0]), lim[:, 0], np.where(slide, -L, -math.pi))
        hi = np.where(np.isfinite(lim[:, 1]), lim[:, 1], np.where(slide, L, math.pi))
        some = np.random.default_rng(0).uniform(np.minimum(lo, hi), np.maximum(lo, hi), (50, arm["n"]))
        rows, info, _ = _gap_rows(arm, some, *self.args)
        self.still = {x["parts"] for x in info["fixed"]}
        self.pairs = [(key, p) for key in ("floor", "things", "self") for _, p in rows[key]]
        self.pairs += [("self", x["parts"]) for x in info["left_out"] if ("self", x["parts"]) not in self.pairs
                       and x["parts"] not in self.still]
        self.place = {p: i for i, p in enumerate(self.pairs)}
        self.notes, self.cut = list(info["notes"]), False
        lever, link = self._levers(radius_m, slide_to)
        near = 1 if radius_m is not None else 0        # there the root of a rod belongs to the link before
        self.rate = np.zeros((len(self.pairs), arm["n"]))
        for i, (key, p) in enumerate(self.pairs):
            if key == "self":
                far = max(p, key=lambda x: link[x])
                first = max(min(link[x] for x in p) - near, 0)
                self.rate[i, first:] = lever[far][first:]
            else:
                self.rate[i] = lever[p if key == "floor" else p[0]]

    def _levers(self, radius_m, slide_to):
        arm, n = self.arm, self.arm["n"]
        pre, post = (np.stack([np.asarray(x) for x in arm[k]])[:, :3, 3] for k in ("pre", "post"))
        size = np.linalg.norm
        ends = {}                                      # rod -> (link it moves with, furthest place in the frame of that link)
        if radius_m is not None:
            for i in range(n):
                ends["joint %d - %d" % (i + 1, i + 2)] = (i + 1, float(size(pre[i + 1])) if i + 1 < n else 0.0)
        else:
            for name, k, a, b, _ in arm["body"]:
                ends[name] = (k, max(float(size(a)), float(size(b))))
        ends["tool"] = (n, float(size(arm["tool"][:3, 3])))
        lever = {}
        for name, (k, x) in ends.items():
            r = np.zeros(n)
            for j in range(k):
                if arm["prismatic"][j]:
                    r[j] = 1.0
                    continue
                r[j] = x + size(post[j, :2]) + sum(size(post[i]) + size(pre[i]) + slide_to[i] for i in range(j + 1, k))
            lever[name] = r
        return lever, {name: k for name, (k, _) in ends.items()}

    def gaps(self, q):
        """(rows x pairs); inf where a pair cannot be compared, which is remembered in ``cut``."""
        rows, info, cut = _gap_rows(self.arm, q, *self.args, still=self.still)
        G = np.full((len(q), len(self.pairs)), np.inf)
        for key, found in rows.items():
            for v, p in found:
                G[:, self.place[key, p]] = np.where(np.isnan(v), np.inf, v)
        self.cut |= bool(cut.any())
        return G

    def edges(self, A, B, GA, GB, need=None, tol=1e-3):
        """Straight motions A -> B in joint values. The gap at two places can shrink between them only as far as the parts move;
        pieces are halved until that decides. With ``need``: is every gap at least ``need`` everywhere? Without: the smallest
        gap of all to ``tol``. Returns ok, the smallest gap seen, the limit below it, where, which pair, steps, rows."""
        E = len(A)
        move = np.abs(B - A) @ self.rate.T
        seen = np.minimum(GA.min(axis=1), GB.min(axis=1))
        at = np.where(GA.min(axis=1) <= GB.min(axis=1), 0.0, 1.0)
        what = np.where(at == 0, GA.argmin(axis=1), GB.argmin(axis=1))
        low, step, asked = np.full(E, np.inf), np.zeros(E), 0
        e, t0, t1, g0, g1 = np.arange(E), np.zeros(E), np.ones(E), GA, GB
        while len(e):
            least = ((g0 + g1 - move[e] * (t1 - t0)[:, None]) / 2).min(axis=1)
            if need is None:
                go = least < seen.min() - tol
            else:
                go = (least < need) & (seen[e] >= need)
            np.minimum.at(low, e[~go], least[~go])
            np.maximum.at(step, e[~go], (t1 - t0)[~go])
            e, t0, t1, g0, g1 = e[go], t0[go], t1[go], g0[go], g1[go]
            if not len(e):
                break
            tm = 0.5 * (t0 + t1)
            gm = np.concatenate([self.gaps(A[e[k:k + 4096]] + tm[k:k + 4096, None] * (B - A)[e[k:k + 4096]])
                                 for k in range(0, len(e), 4096)])
            asked += len(e)
            m = gm.min(axis=1)
            for i in np.argsort(-m, kind="stable"):    # the smallest last
                if m[i] < seen[e[i]]:
                    seen[e[i]], at[e[i]], what[e[i]] = m[i], tm[i], gm[i].argmin()
            if need is not None:                       # at a place that was asked a little more is wanted: this ends the halving
                seen[e[m < need + tol]] = np.minimum(seen[e[m < need + tol]], np.nextafter(need, -np.inf))
            e, t0, t1, g0, g1 = (np.concatenate(x) for x in ((e, e), (t0, tm), (tm, t1), (g0, gm), (gm, g1)))
        return (seen >= need if need is not None else None), seen, np.minimum(low, seen), at, what, step, asked

    def name(self, i):
        key, p = self.pairs[i]
        return p if isinstance(p, tuple) else (p, key)


def _cell(arm, q, floor_z_m, things, leave_out, mounted, tool_radius_m, radius_m):
    if not arm.get("body") and radius_m is None:
        raise ValueError("this arm has no body; give radius_m, the thickness of its links")
    lim = np.abs(arm["limits"]).max(axis=1)
    far = np.where(np.isfinite(lim), lim, np.abs(q).max(axis=0))
    return _Cell(arm, floor_z_m, things, leave_out, mounted, tool_radius_m, radius_m,
                 np.where(arm["prismatic"], np.maximum(far, np.abs(q).max(axis=0)), 0.0))


def _said(cell, floor_z_m, things, leave_out):
    notes = []
    if floor_z_m is None and not any("plane" in x for x in (things or {}).values()):
        notes.append("no floor was given (floor_z_m)")
    if things is None:
        notes.append("no other things in the cell were given (things)")
    if cell.cut:
        notes.append("not every pair of parts of the arm could be compared everywhere (see left_out of arm_clearance)")
    return notes + cell.notes + ["left out as asked: %s - %s" % tuple(p) for p in leave_out]


def _whole(cell, q, tol):
    """Smallest gap of a motion through the rows ``q`` and the value it cannot fall below."""
    G = np.concatenate([cell.gaps(q[k:k + 4096]) for k in range(0, len(q), 4096)])
    if len(q) == 1:
        g = float(G.min())
        return {"gap_m": g, "proved_m": g, "at": 0.0, "parts": cell.name(int(G.argmin())), "step_deg": 0.0, "rows_checked": 1}
    _, seen, low, at, what, step, asked = cell.edges(q[:-1], q[1:], G[:-1], G[1:], tol=tol)
    k = int(np.argmin(seen))
    turn = np.where(cell.arm["prismatic"], 0.0, np.abs(np.diff(q, axis=0))).max(axis=1)
    return {"gap_m": float(seen[k]), "proved_m": float(low.min()), "at": float(k + at[k]), "parts": cell.name(int(what[k])),
            "step_deg": float(np.degrees((turn * step).max())), "rows_checked": asked + len(q)}


def arm_motion_clearance(arm: dict, q_rad, *, floor_z_m=None, things=None, leave_out=(), mounted=(), tool_radius_m: float = 0.005,
                         radius_m=None, tol_m: float = 1e-3) -> dict:
    """Smallest gap of an arm along a whole motion, with a value it cannot fall below anywhere, also between the rows.

    ``q_rad`` (M x n) are joint values passed one after another, each joint going straight from row to row (as those of
    ``arm_path`` or :func:`arm_free_path`). ``arm_clearance`` looks at the rows only; here every piece is halved until what the
    parts can move inside it no longer matters. The other arguments are those of ``arm_clearance``.

    Returned: ``gap_m``, the smallest gap at a place that was asked (negative = goes through), and ``proved_m``, at most
    ``tol_m`` smaller: what the parts can still move between two places is taken off, so no place of the motion has a smaller gap
    than that. ``at`` (2.25 = a quarter of the way from row 2 to row 3) and ``parts`` say where, ``step_deg`` is the largest
    turn of a joint between two neighbouring places asked, ``rows_checked`` their number, ``notes`` what was not looked at.

    This holds for the rods and the things given, for joints that keep to the straight motion, and in the calculation of a
    computer; a real controller may cut corners. Not for any decision about the safety of people.
    """
    q = _check_q(_check_arm(arm), q_rad)[0]
    tol = _positive("tol_m", tol_m)
    if not len(q):
        raise ValueError("arm_motion_clearance: q_rad has no rows")
    cell = _cell(arm, q, floor_z_m, things, leave_out, mounted, tool_radius_m, radius_m)
    if not cell.pairs:
        raise ValueError("arm_motion_clearance: there is nothing to compare")
    out = _whole(cell, q, tol)
    out["notes"] = _said(cell, floor_z_m, things, leave_out)
    return out


def arm_free_path(arm: dict, start_rad, goal_rad, *, clearance_m: float = 0.01, floor_z_m=None, things=None, leave_out=(), mounted=(),
                  tool_radius_m: float = 0.005, radius_m=None, step_deg: float = 2.0, max_nodes: int = 4000, seed: int = 0) -> dict:
    """Joint values from where the arm stands to a goal, without touching the things around: looked for, and proved if found.

    ``goal_rad`` is ``(n,)`` or several goals ``(K, n)``, for example the answers for several places to grip; the cheapest one that is
    reached is taken. If the straight motion is not free, random positions (``seed``; the same seed gives the same path) are
    joined to a net, the shortest way through it is checked, and what is found is shortened. The other arguments are those of
    ``arm_clearance``.

    ``ok`` True: every gap is at least ``clearance_m`` during the whole motion, also between the rows (``proved_m``; see
    :func:`arm_motion_clearance`). ``q_rad`` (M x n) are the rows, at most ``step_deg`` apart, ``corners`` the rows where the
    direction changes, ``goal`` the number of the goal reached; further ``gap_m``, ``at``, ``parts``, ``rows_checked``, ``nodes`` and ``notes``.

    ``ok`` False: ``why`` is ``start`` or ``goal`` (nearer than ``clearance_m`` to something there, or outside the joint ranges; ``parts`` and
    ``gap_m`` say what), or ``not_found``: **no proof that there is none**, try more ``max_nodes`` or another ``seed``. Goals are taken
    as they are, without other full turns. There is no timing: joint speed and acceleration, and the stop at every corner, are
    left to whoever moves the arm.
    """
    _check_arm(arm)
    n, slide, lim = arm["n"], arm["prismatic"], arm["limits"]
    start = _finite("start_rad", start_rad, (n,))
    goals = np.atleast_2d(_finite("goal_rad", goal_rad))
    if goals.ndim != 2 or goals.shape[1] != n or not len(goals):
        raise ValueError("goal_rad must be (%d,) or (K, %d), got %s" % (n, n, np.shape(goal_rad)))
    clear, fine = _positive("clearance_m", clearance_m), math.radians(_positive("step_deg", step_deg))
    for key, v, low in (("max_nodes", max_nodes, 1), ("seed", seed, 0)):
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)) or v < low:
            raise ValueError("%s must be a whole number of at least %d, got %r" % (key, low, v))
    ends = np.concatenate([start[None], goals])
    cell = _cell(arm, ends, floor_z_m, things, leave_out, mounted, tool_radius_m, radius_m)
    if not cell.pairs:
        raise ValueError("arm_free_path: there is nothing to compare")
    tol = min(1e-3, clear / 4)
    G = cell.gaps(ends)
    inside = ((ends >= lim[:, 0] - 1e-9) & (ends <= lim[:, 1] + 1e-9)).all(axis=1)
    fine_end = inside & (G.min(axis=1) >= clear)
    out = {"ok": False, "why": "not_found", "q_rad": np.full((0, n), np.nan), "corners": np.zeros(0, int), "goal": None,
           "gap_m": math.nan, "proved_m": math.nan, "at": math.nan, "parts": None, "step_deg": math.nan, "rows_checked": len(ends), "nodes": 0}

    def done():
        out["notes"] = _said(cell, floor_z_m, things, leave_out)
        return out
    if not fine_end[0] or not fine_end[1:].any():
        k = 0 if not fine_end[0] else 1 + int(np.argmax(np.where(inside[1:], G[1:].min(axis=1), -np.inf)))
        out.update(why="start" if k == 0 else "goal", gap_m=float(G[k].min()),
                   parts=cell.name(int(G[k].argmin())) if inside[k] else ("outside the joint ranges",))
        return done()
    scale = np.where(slide, 1.0 / _char_length(arm), 1.0)

    def far(a, b):
        return np.linalg.norm((a - b) * scale, axis=-1)
    number = np.flatnonzero(fine_end)                  # 0 = start, then the goals that are free
    X, GX = ends[number], G[number]
    K = len(X) - 1

    def ask(i, j):
        r = cell.edges(X[i], X[j], GX[i], GX[j], need=clear, tol=tol)
        out["rows_checked"] += r[-1]
        return r[0]
    direct = ask(np.zeros(K, int), np.arange(1, K + 1))
    way = None
    if direct.any():
        k = np.flatnonzero(direct)
        way = [0, 1 + int(k[np.argmin(far(X[0], X[1 + k]))])]
    else:
        way, X, GX = _net(cell, X, GX, K, ask_with=lambda *a: cell.edges(*a, need=clear, tol=tol), far=far, clear=clear + tol,
                          max_nodes=int(max_nodes), rng=np.random.default_rng(seed), scale=scale, out=out)
        if way is None:
            return done()
    goal = int(number[way[-1]]) - 1
    P, GP = _shorten(cell, X[way], GX[way], clear, tol, far, np.random.default_rng([seed, 1]), out)
    rows, corners = [P[:1]], [0]
    for a, b in zip(P[:-1], P[1:]):
        k = max(1, math.ceil(float((np.abs(b - a) * scale).max()) / fine - 1e-9))
        rows.append(a + (b - a) * (np.arange(1, k + 1) / k)[:, None])
        corners.append(corners[-1] + k)
    q = np.concatenate(rows)
    asked = out["rows_checked"]
    out.update(_whole(cell, q, tol))
    out["rows_checked"] += asked
    out.update(ok=True, why="ok", q_rad=q, corners=np.array(corners[1:-1], int), goal=goal)
    if out["proved_m"] < clear:                        # the last look allows ``tol`` below the smallest gap; ask for the limit itself
        G = cell.gaps(q)
        r = cell.edges(q[:-1], q[1:], G[:-1], G[1:], need=clear * (1 - 1e-9), tol=tol)
        out["proved_m"] = float(r[2].min())
    return done()


def _net(cell, X, GX, K, ask_with, far, clear, max_nodes, rng, scale, out, neighbours=12):
    """Random free positions, joined to their neighbours; edges are checked only when the shortest way uses them."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra
    from scipy.spatial import cKDTree
    lim, slide = cell.arm["limits"], cell.arm["prismatic"]
    span = np.where(slide, np.inf, math.pi)
    lo = np.maximum(lim[:, 0], X.min(axis=0) - span)
    hi = np.minimum(lim[:, 1], X.max(axis=0) + span)
    L = _char_length(cell.arm)
    lo, hi = np.where(np.isfinite(lo), lo, X.min(axis=0) - L), np.where(np.isfinite(hi), hi, X.max(axis=0) + L)
    known: dict = {}
    size = min(200, max_nodes)
    while True:
        want = size - (len(X) - 1 - K)
        for _ in range(20):                            # a share near the straight ways, the rest anywhere
            m = 2 * want
            new = rng.uniform(lo, hi, (m, len(lo)))
            t = rng.uniform(0, 1, (m // 3, 1))
            to = X[rng.integers(1, K + 1, m // 3)]
            new[:m // 3] = np.clip(X[0] + t * (to - X[0]) + rng.normal(0, 0.5, (m // 3, len(lo))) / scale, lo, hi)
            g = cell.gaps(new)
            out["rows_checked"] += m
            good = np.flatnonzero(g.min(axis=1) >= clear)[:want]
            X, GX = np.concatenate([X, new[good]]), np.concatenate([GX, g[good]])
            want -= len(good)
            if want <= 0:
                break
        out["nodes"] = N = len(X)
        d, j = cKDTree(X * scale).query(X * scale, k=min(neighbours, N))
        i = np.repeat(np.arange(N), j.shape[1])
        j = j.ravel()
        pairs = np.unique(np.sort(np.stack([i, j], 1)[i != j], axis=1), axis=0)
        bad = {e for e, ok in known.items() if not ok}
        keep = np.array([tuple(p) not in bad for p in pairs.tolist()], bool)
        pairs = pairs[keep]
        cost = far(X[pairs[:, 0]], X[pairs[:, 1]])
        alive = np.ones(len(pairs), bool)
        row = {tuple(p): k for k, p in enumerate(pairs.tolist())}
        while True:
            net = csr_matrix((cost[alive], (pairs[alive, 0], pairs[alive, 1])), shape=(N, N))
            dist, back = dijkstra(net, directed=False, indices=0, return_predecessors=True)
            k = 1 + int(np.argmin(dist[1:K + 1]))
            if not np.isfinite(dist[k]):
                break
            way = [k]
            while way[-1] != 0:
                way.append(int(back[way[-1]]))
            way.reverse()
            new = [e for e in (tuple(sorted(e)) for e in zip(way[:-1], way[1:])) if e not in known]
            if not new:
                return way, X, GX
            a, b = np.array(new).T
            r = ask_with(X[a], X[b], GX[a], GX[b])
            out["rows_checked"] += r[-1]
            for e, ok in zip(new, r[0].tolist()):
                known[e] = ok
                alive[row[e]] &= ok
        if size >= max_nodes:
            return None, X, GX
        size = min(2 * size, max_nodes)


def _shorten(cell, P, GP, clear, tol, far, rng, out, rounds=40, tries=24):
    """Cut corners at random: two places on the way are joined straight where that is free."""
    idle = 0
    for _ in range(rounds):
        if len(P) < 3 or idle >= 8:
            break
        d = far(P[1:], P[:-1])
        s = np.concatenate([[0.0], np.cumsum(d)])
        t = np.sort(rng.uniform(0, s[-1], (tries, 2)), axis=1)
        t[0] = 0, s[-1]
        t[1:len(P) - 1] = np.stack([s[:-2], s[2:]], 1)[:tries - 1] if len(P) - 2 <= tries - 1 else t[1:len(P) - 1]
        k = np.clip(np.searchsorted(s, t, side="right") - 1, 0, len(P) - 2)
        Y = P[k] + ((t - s[k]) / np.maximum(d[k], 1e-300))[..., None] * (P[k + 1] - P[k])
        gain = (t[:, 1] - t[:, 0]) - far(Y[:, 0], Y[:, 1])
        go = np.flatnonzero(gain > 1e-3 * s[-1])
        if not len(go):
            idle += 1
            continue
        G = cell.gaps(Y[go].reshape(-1, P.shape[1])).reshape(len(go), 2, -1)
        ok = cell.edges(Y[go, 0], Y[go, 1], G[:, 0], G[:, 1], need=clear, tol=tol)
        out["rows_checked"] += ok[-1] + 2 * len(go)
        win = np.flatnonzero(ok[0])
        if not len(win):
            idle += 1
            continue
        idle = 0
        w = win[np.argmax(gain[go][win])]
        i, (ka, kb) = go[w], k[go[w]]
        head, tail = P[:ka + 1], P[kb + 1:]
        mid, gmid = Y[i], G[w]
        P, GP = np.concatenate([head, mid, tail]), np.concatenate([GP[:ka + 1], gmid, GP[kb + 1:]])
        keep = np.concatenate([[True], far(P[1:], P[:-1]) > 1e-12])
        keep[-1] = True
        P, GP = P[keep], GP[keep]
    return P, GP
