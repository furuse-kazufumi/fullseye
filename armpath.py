# -*- coding: utf-8 -*-
"""armpath — from lines on a sheet to joint angles over time, and what the arm then really draws.

:func:`arm_writing_path` puts strokes on a sheet in space and adds the lifts of the pen, :func:`arm_path` chooses the
joint angles for the whole path at once, :func:`arm_path_error` puts them back through the forward kinematics and
measures the drawn line, also between the points, and :func:`arm_clearance` looks for the arm going through a sheet, the
floor or itself. The arm comes from :mod:`armkin`, letters from :mod:`strokefont`.

Calculation only; nothing here moves a robot. Before a real arm moves, collisions (with everything in the cell, not only
the simple bodies used here), payload, acceleration and the safety functions have to be checked separately.

The names in this module are provisional (:data:`PROVISIONAL`).
"""
from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np

from armcell import _units, _check_things, _to_thing
from armkin import (_TWO_PI, _char_length, _check_arm, _check_poses, _check_q, _finite, _forward, _hom, _jacobian,
                    _nearest_turns, _positive, _rank, _roll_at, _rz, _structure, _unit, _z_to, arm_ik, arm_ik_numeric)

__all__ = ["arm_writing_path", "arm_path", "arm_path_error", "arm_clearance"]
PROVISIONAL = tuple(__all__)


# ---------------------------------------------------------------- the sheet
def _along(P: np.ndarray, step: float) -> np.ndarray:
    """The polyline with extra points so that no two are further apart than ``step``; its own corners stay."""
    out = [P[:1]]
    for a, b in zip(P[:-1], P[1:]):
        k = max(1, math.ceil(float(np.linalg.norm(b - a)) / step - 1e-9))
        out.append(a + (b - a) * (np.arange(1, k + 1) / k)[:, None])
    return np.concatenate(out)


def arm_writing_path(strokes, paper_pose, *, lift_m: float = 0.01, step_m: float = 0.001,
                     travel_step_m: float = 0.005) -> dict:
    """Path of a pen tip in space for strokes on a sheet of paper, with the pen lifted between the strokes.

    ``strokes`` are polylines (K, 2) in metres on the sheet, for example of ``text_strokes``. ``paper_pose`` (4 x 4) is
    the sheet in the base frame of the arm: x along the line of text, y up the sheet, z out of it towards the pen; it may
    be tilted. Points are at most ``step_m`` apart on the paper and ``travel_step_m`` in the air, ``lift_m`` above it.

    Returned: ``points_m`` (N x 3), ``direction`` (3, the pen, into the paper), ``pen_down`` (N), ``stroke`` (N, -1 in
    the air) and ``paper_pose``. A point where the pen touches down or lifts counts as down.
    """
    H = _check_poses("paper_pose", paper_pose)[0]
    if len(H) != 1:
        raise ValueError("paper_pose must be one 4 x 4 matrix")
    H = H[0]
    lift, step, travel = _positive("lift_m", lift_m), _positive("step_m", step_m), _positive("travel_step_m", travel_step_m)
    lines = [_finite("strokes[%d]" % i, s) for i, s in enumerate(strokes)]
    if not lines or any(s.ndim != 2 or s.shape[1] != 2 or len(s) < 2 for s in lines):
        raise ValueError("strokes must be a list of (K, 2) arrays with at least 2 points each")
    parts, down, index = [], [], []

    def add(P, on, k):
        parts.append(P)
        down.append(np.full(len(P), on))
        index.append(np.full(len(P), k if on else -1))
    last = None
    for k, s in enumerate(lines):
        a, b = np.array([*s[0], 0.0]), np.array([*s[-1], 0.0])
        up = np.array([0, 0, lift])
        if last is None:
            add(_along(np.array([a + up, a]), travel)[:-1], False, k)
        else:
            add(_along(np.array([last, last + up, a + up, a]), travel)[1:-1], False, k)
        add(_along(np.column_stack([s, np.zeros(len(s))]), step), True, k)
        last = b
    add(_along(np.array([last, last + [0, 0, lift]]), travel)[1:], False, 0)
    P = np.concatenate(parts)
    return {"points_m": P @ H[:3, :3].T + H[:3, 3], "direction": -H[:3, 2], "pen_down": np.concatenate(down),
            "stroke": np.concatenate(index), "paper_pose": H}


# ---------------------------------------------------------------- choosing the joint angles
def _wrap(d: np.ndarray, turning: np.ndarray) -> np.ndarray:
    return np.where(turning, d - _TWO_PI * np.round(d / _TWO_PI), d)


def _smallest(arm: dict, q: np.ndarray) -> np.ndarray:
    """Smallest singular value as in :func:`armkin.arm_manipulability`; nan stays nan."""
    out = np.full(q.shape[:-1], np.nan)
    good = ~np.isnan(q[..., 0])
    if good.any():
        axes, _, tip = _forward(arm, q[good])
        J = _jacobian(axes, tip, arm["prismatic"])
        J[:, :3] /= _char_length(arm)
        out[good] = np.linalg.svd(J, compute_uv=False)[:, max(_rank(arm), 1) - 1]
    return out


def _cheapest(arm, C, node, jump, w):
    """Dynamic programme over the candidates C (M, K, n), full turns not counted. Returns the choice (M,) or the first
    point that cannot be joined to the ones before it."""
    M, K, n = C.shape
    turning = ~arm["prismatic"]
    cost = node[0].copy()
    back = np.zeros((M, K), np.int32)
    for i in range(1, M):
        a = np.flatnonzero(np.isfinite(cost))
        b = np.flatnonzero(np.isfinite(node[i]))
        d = np.abs(_wrap(C[i][b][:, None] - C[i - 1][a][None], turning))
        c = np.where(d.max(axis=2) <= jump, cost[a] + (d * d) @ w, np.inf)
        k = np.argmin(c, axis=1)
        new = np.full(K, np.inf)
        new[b] = c[np.arange(len(b)), k] + node[i][b]
        back[i, b] = a[k]
        if not np.isfinite(new).any():
            return None, i
        cost = new
    pick = np.empty(M, int)
    pick[-1] = int(np.argmin(cost))
    for i in range(M - 1, 0, -1):
        pick[i - 1] = back[i, pick[i]]
    return pick, -1


def _unroll(arm, q, start=None):
    """Continuous angles, each joint moved by whole turns into its range: nearest to ``start`` at the first point, else to
    the middle. Also the joints that do not fit that way."""
    turning = ~arm["prismatic"]
    q = np.concatenate([q[:1], q[:1] + np.cumsum(_wrap(np.diff(q, axis=0), turning), axis=0)])
    if start is not None:
        q = q + (_nearest_turns(arm, q[0], start) - q[0])
        out = (q.min(axis=0) < arm["limits"][:, 0] - 1e-9) | (q.max(axis=0) > arm["limits"][:, 1] + 1e-9)
        return q, [int(j) for j in np.flatnonzero(out & turning)]
    lo, hi = arm["limits"][:, 0], arm["limits"][:, 1]
    misfit = []
    for j in np.flatnonzero(turning):
        a, b = q[:, j].min(), q[:, j].max()
        k = np.arange(math.ceil((max(lo[j], -1e4) - a) / _TWO_PI - 1e-9), math.floor((min(hi[j], 1e4) - b) / _TWO_PI + 1e-9) + 1)
        if not len(k):
            misfit.append(int(j))
            continue
        q[:, j] += _TWO_PI * k[int(np.argmin(np.abs(k * _TWO_PI + 0.5 * (a + b))))]
    return q, misfit


def _turn_states(arm, kept):
    """All combinations of full turns of the joints ``kept`` (T, n), 0 for the others, and the first and last per joint: those of
    the range, at most four to either side of 0 or, where the range does not contain it, of its end nearest to 0."""
    lo, hi = arm["limits"][:, 0], arm["limits"][:, 1]
    first, last = np.ceil((lo - math.pi) / _TWO_PI), np.floor((hi + math.pi) / _TWO_PI)
    first, last = np.minimum(first, last), np.maximum(first, last)
    mid = np.clip(0.0, first, last)
    first, last = np.maximum(first, mid - 4).astype(int), np.minimum(last, mid + 4).astype(int)
    own = [np.arange(a, b + 1) if k else np.zeros(1, int) for a, b, k in zip(first, last, kept)]
    return np.stack(np.meshgrid(*own, indexing="ij"), -1).reshape(-1, arm["n"]), first, last


def _with_turns(arm, C, node, jump, w, start=None, follow=()):
    """The same programme with the number of full turns as part of the state; used only where the cheap one winds out.

    All joints at once would need 3 to 5 states each, multiplied. So only the joints ``follow`` are counted; the others may
    turn as they like, which can only make a path cheaper. If the best path then fits into the ranges of the others too, it
    is the best of all; if not, the joints that wind out are counted as well and the search is repeated. A joint without
    limits is never counted. Four turns to either side are counted; the last value returned marks the joints that were counted
    and whose range goes further.
    """
    turning = ~arm["prismatic"]
    lo, hi = arm["limits"][:, 0], arm["limits"][:, 1]
    free = turning & ~np.isfinite(lo) & ~np.isfinite(hi)
    bound = turning & ~free
    C = np.where(bound, math.pi - np.mod(math.pi - C, _TWO_PI), C)
    follow = {int(j) for j in follow if bound[j]}
    while True:
        kept = np.array([j in follow for j in range(arm["n"])])
        G, first, last = _turn_states(arm, kept)
        pick, turns, stop = _count_turns(arm, C, node, jump, w, start, kept, G, first, last)
        capped = kept & ((lo < _TWO_PI * first - math.pi - 1e-9) | (hi > _TWO_PI * last + math.pi + 1e-9))
        if pick is None:
            return None, stop, capped
        q = C[np.arange(len(C)), pick]
        steps = np.concatenate([np.zeros((1, arm["n"]), int),
                                -np.cumsum(np.where(turning, np.round(np.diff(q, axis=0) / _TWO_PI), 0).astype(int), axis=0)])
        more = set()
        for j in np.flatnonzero(turning & ~kept):
            if free[j]:
                k = 0 if start is None else int(np.round((start[j] - q[0, j]) / _TWO_PI))
            else:
                near = None if start is None else _nearest_turns(arm, q[0], start)[j]
                fits = [k for k in range(first[j], last[j] + 1)
                        if ((q[:, j] + _TWO_PI * (steps[:, j] + k) >= lo[j] - 1e-9)
                            & (q[:, j] + _TWO_PI * (steps[:, j] + k) <= hi[j] + 1e-9)).all()
                        and (near is None or abs(q[0, j] + _TWO_PI * k - near) < 1e-6)]
                if not fits:
                    more.add(int(j))
                    continue
                k = fits[0]
            turns[:, j] = steps[:, j] + k
        if not more:
            return (pick, q + _TWO_PI * turns), -1, capped
        follow |= more


def _count_turns(arm, C, node, jump, w, start, kept, G, first, last):
    """One pass of :func:`_with_turns`: (choice, turns of the joints ``kept``, first point that cannot be joined)."""
    M, K, n = C.shape
    turning = ~arm["prismatic"]
    lo, hi = arm["limits"][:, 0], arm["limits"][:, 1]
    T = len(G)
    if M * K * T > 4e8:
        raise ValueError("arm_path: %d points with %d candidates and %d combinations of full turns are too many to follow; "
                         "use fewer rolls, or cut the path" % (M, K, T))
    low = np.where(kept, first, 0)
    size = np.where(kept, last - first + 1, 1)
    stride = np.array([int(np.prod(size[j + 1:])) for j in range(n)])

    def room(i):
        q = C[i][:, None] + _TWO_PI * G[None]
        return (((q >= lo - 1e-9) & (q <= hi + 1e-9)) | ~kept).all(axis=2)
    cost = np.where(room(0), node[0][:, None], np.inf)
    if start is not None:
        own = np.where(kept[None], 0, np.where(turning, np.nan_to_num(np.round((_nearest_turns(arm, C[0], start) - C[0]) / _TWO_PI)), 0))
        d = C[0][:, None] + _TWO_PI * (G[None] + own[:, None]) - start
        cost = np.where(np.isfinite(cost), cost + _KEEP * ((d * d) @ w), np.inf)
    back = []
    for i in range(1, M):
        a, b = (np.flatnonzero(np.isfinite(v)) for v in (cost.min(axis=1), node[i]))
        raw = C[i][b][:, None] - C[i - 1][a][None]
        turns = np.where(turning, np.round(raw / _TWO_PI), 0).astype(int)
        d = np.abs(raw - _TWO_PI * turns)
        turns[..., ~kept] = 0
        eb, ea = np.nonzero(d.max(axis=2) <= jump)
        new = np.full((K, T), np.inf)
        frm = np.full((K, T), -1, np.int64)
        for x, y in zip(eb, ea):                       # q_b + 2 pi g_b must continue q_a + 2 pi g_a: g_b = g_a - turns
            g = G - turns[x, y]
            fits = (((g >= first) & (g <= last)) | ~kept).all(axis=1)
            to = (g[fits] - low) @ stride
            c = cost[a[y], fits] + float((d[x, y] ** 2) @ w)
            row = new[b[x]]
            hit = c < row[to]
            row[to[hit]] = c[hit]
            frm[b[x], to[hit]] = a[y] * T + np.flatnonzero(fits)[hit]
        new += node[i][:, None]
        new[~np.isfinite(node[i])] = np.inf
        new[~room(i)] = np.inf
        if not np.isfinite(new).any():
            return None, None, i
        cost = new
        back.append(frm)
    s = int(np.argmin(cost))
    pick, out = np.empty(M, int), np.empty((M, n), int)
    for i in range(M - 1, -1, -1):
        pick[i], t = divmod(s, T)
        out[i] = G[t]
        if i:
            s = int(back[i - 1].reshape(-1)[s])
    return pick, out, -1


#: Weight of staying at ``start_rad`` against the motion along the path: it decides first, the path only between equals.
_KEEP = 1e6


def arm_path(arm: dict, points_m, direction, *, rolls: int = 24, tip_speed_m_s: float = 0.05, speed_scale: float = 1.0,
             max_jump_rad: float = 0.5, near_singular: float = 0.01, start_rad=None) -> dict:
    """Joint angles over time for a pen along a path: the branch of the inverse is chosen for the whole path at once.

    ``points_m`` (N x 3) are close points of the path, ``direction`` (3) the pen, out of its tip. For an arm with a closed
    form (:func:`armkin.arm_ik`) all branches at ``rolls`` turns about the pen compete, and the sequence with the least
    joint motion that stays away from singular positions wins (dynamic programming; joint motion is counted relative to
    the speed limits). Answers that differ by a full turn compete too: the angles returned are continuous, never jump by
    360 degrees and stay inside the ranges. Any other arm is followed from several starts by :func:`armkin.arm_ik_numeric`.

    ``ok`` is True only if every point is reached without a jump of a joint above ``max_jump_rad``; otherwise ``q_rad`` is
    nan and ``problems`` names the points: a list of ``{"index", "why"}`` with ``unreachable``, ``limit``, ``singular``,
    ``not_found`` or ``jump`` (no answer there continues the ones before); where branches fail for different reasons,
    ``reasons`` lists them all. A path that passes nearer to a singular
    position than ``near_singular`` (smallest singular value, see ``arm_manipulability``) is returned with those points
    in ``problems`` as ``near_singular``; that happens only where no turn of the pen avoids it.

    ``time_s`` keeps the tip at ``tip_speed_m_s`` or slower and each joint within ``speed_scale`` of its speed limit, everywhere
    on the way when each joint moves evenly from one point to the next (the tip then runs on a curve that is a little longer than the
    straight piece);
    ``slowed`` marks the steps where a joint and not the tip sets the pace. Acceleration is **not** limited. Further:
    ``joint_speed`` (N - 1 x n), ``speed_ratio`` (n, largest share of the limit), ``roll_rad``, ``smallest`` (per point).

    ``start_rad`` is where the arm stands. The path then begins at the answer nearest to it from which the whole path can be
    followed, full turns included: if the pen is already at the first point, exactly there (a joint at 200 degrees stays at
    200). ``start_move_rad`` (n) is what is left to move before the first point, for example -2 pi where a joint has to be
    turned back by one turn because the path would leave its range; look at it before anything moves. It is None without
    ``start_rad``. That first motion itself is not planned, timed or checked.

    Where the shortest path would leave a range, full turns are counted, but only up to four to either side of 0 (or of the
    end nearest to 0 of a range that does not contain it). For a joint whose range goes further (a cable drum of +-10 turns, or a range open on one side) ``turns_capped`` (n) is then True: the
    answer is valid, yet one with less motion, or one at all where ``ok`` is False, may lie beyond. False = nothing was cut.
    """
    arm = _check_arm(arm)
    P = _finite("points_m", points_m)
    if P.ndim != 2 or P.shape[1] != 3 or len(P) < 2:
        raise ValueError("points_m must be (N, 3) with at least 2 points, got %s" % (P.shape,))
    if isinstance(rolls, bool) or not isinstance(rolls, (int, np.integer)) or rolls < 1:
        raise ValueError("rolls must be a whole number of at least 1, got %r" % (rolls,))
    tip_speed, scale = _positive("tip_speed_m_s", tip_speed_m_s), _positive("speed_scale", speed_scale)
    jump, near = _positive("max_jump_rad", max_jump_rad), _positive("near_singular", near_singular)
    if scale > 1:
        raise ValueError("speed_scale must not be above 1, the published limit")
    n, N = arm["n"], len(P)
    start = None if start_rad is None else _finite("start_rad", start_rad, (n,))
    H = np.tile(_hom(_z_to(_unit("direction", direction))), (N, 1, 1))
    H[:, :3, 3] = P
    turning = ~arm["prismatic"]
    known = np.isfinite(arm["speed"])
    w = np.where(known, 1.0 / np.where(known, arm["speed"], 1.0), 1.0 / math.pi) ** 2
    out = {"ok": False, "q_rad": np.full((N, n), np.nan), "time_s": np.full(N, np.nan), "problems": [], "points_m": P,
           "start_move_rad": None, "turns_capped": np.zeros(n, bool),
           "direction": _unit("direction", direction)}
    closed = "why" not in _structure(arm)
    if closed:
        turn = np.arange(rolls) * (_TWO_PI / rolls)
        if start is not None:                          # the turn about the pen that the arm has now is one of them
            turn = turn + _roll_at(arm, start, H[0, :3, :3])
        r = arm_ik(arm, (H[:, None] @ np.stack([_hom(_rz(a)) for a in turn])).reshape(-1, 4, 4))
        C = r["q_rad"].reshape(N, rolls * 8, n)
        reason = r["reason"].reshape(N, -1)
    else:
        C, reason = _followed(arm, H, start)
    alive = ~np.isnan(C[:, :, 0])
    for i in np.flatnonzero(~alive.any(axis=1)):
        out["problems"].append({"index": int(i), "why": next(k for k in ("limit", "singular", "not_found", "unreachable")
                                                               if (reason[i] == k).any()),
                                "reasons": tuple(sorted(set(reason[i].tolist())))})
    if out["problems"]:
        return out
    small = _smallest(arm, C)
    with np.errstate(invalid="ignore", divide="ignore"):
        node = np.where(alive, 1e-6 * (near / np.maximum(small, 1e-12)) ** 2 + np.where(small < near, 10.0, 0.0), np.inf)
    if start is not None:
        node[0] += _KEEP * np.nan_to_num(((_nearest_turns(arm, C[0], start) - start) ** 2) @ w, nan=np.inf)
    pick, stop = _cheapest(arm, C, node, jump, w)
    q = None
    if pick is not None:
        q, misfit = _unroll(arm, C[np.arange(N), pick], start)
        if misfit:
            if start is not None:                      # the turns are counted there, so take the estimate out again
                node[0] -= _KEEP * np.nan_to_num(((_nearest_turns(arm, C[0], start) - start) ** 2) @ w, nan=0.0)
            pick, stop, out["turns_capped"] = _with_turns(arm, C, node, jump, w, start, misfit)
            if pick is not None:
                pick, q = pick
    if pick is None:
        out["problems"].append({"index": int(stop), "why": "jump"})
        return out
    roll = np.full(N, np.nan)
    if closed:
        roll = np.unwrap(turn[pick // 8])
        q, roll = _smooth_roll(arm, H, q, roll, near, start)
    small = _smallest(arm, q)
    out["problems"] = [{"index": int(i), "why": "near_singular"} for i in np.flatnonzero(small < near)]
    dq = np.diff(q, axis=0)
    by_tip = np.maximum(np.linalg.norm(np.diff(P, axis=0), axis=1), _fastest(arm, q)) / tip_speed
    by_joint = (np.abs(dq) / (scale * arm["speed"])).max(axis=1)
    dt = np.maximum(np.maximum(by_tip, by_joint), 1e-6)
    v = dq / dt[:, None]
    if start is not None:
        out["start_move_rad"] = q[0] - start
    out.update(ok=True, q_rad=q, time_s=np.concatenate([[0.0], np.cumsum(dt)]), slowed=by_joint > by_tip, joint_speed=v,
               speed_ratio=(np.abs(v) / arm["speed"]).max(axis=0), roll_rad=roll, smallest=small)
    return out


def _smooth_roll(arm, H, q, roll, near, start):
    """The turn about the pen was chosen from a grid; spread its steps over the path and solve again on the same branch."""
    if np.ptp(roll) == 0:
        return q, roll
    from scipy.ndimage import gaussian_filter1d
    turning = ~arm["prismatic"]
    before = _smallest(arm, q).min()
    for sigma in (40.0, 15.0, 5.0):
        r = gaussian_filter1d(roll, sigma, mode="nearest")
        if start is not None:                          # the first point stays where it was chosen
            r += (roll[0] - r[0]) * np.exp(-np.arange(len(r)) / sigma)
        G = H.copy()
        c, s = np.cos(r)[:, None], np.sin(r)[:, None]
        G[:, :3, 0], G[:, :3, 1] = H[:, :3, 0] * c + H[:, :3, 1] * s, H[:, :3, 1] * c - H[:, :3, 0] * s
        a = arm_ik(arm, G)["q_rad"]
        # the branch number may change its meaning where the path crosses over, so take the answer nearest to the old one
        d = np.where(np.isnan(a), np.inf, np.abs(_wrap(a - q[:, None], turning))).max(axis=2)
        k = np.argmin(d, axis=1)
        if not np.isfinite(d[np.arange(len(q)), k]).all():
            continue
        new, misfit = _unroll(arm, a[np.arange(len(q)), k], None if start is None else q[0])
        step_new, step_old = (np.abs(np.diff(x, axis=0)).max() for x in (new, q))
        if not misfit and step_new <= step_old and _smallest(arm, new).min() >= min(near, before):
            return new, r
    return q, roll


def _fastest(arm, q) -> np.ndarray:
    """The longest speed of the tip on every step (N - 1) when all joints move evenly from one row of ``q`` to the next, for a
    step that takes 1 s; never too small, and about 0.01 % too large at most unless the tip hardly moves.

    The velocity of the tip is computed at places along the step. Between two of them it leaves the straight line that joins their
    values by at most ``h ** 2 / 8`` times the largest third derivative of the position, and a straight line is longest at an
    end. The third derivative has a bound that needs no angles: a length that the joints before it turn by ``W`` rad in all adds
    ``W ** 3`` times the length, a slide by ``d`` adds ``3 W ** 2 d`` more.
    """
    d, n, slide = np.diff(q, axis=0), arm["n"], arm["prismatic"]
    most = np.maximum(np.abs(q[:-1]), np.abs(q[1:]))
    W, third = np.zeros(len(d)), np.zeros(len(d))
    for i in range(n):
        third += W ** 3 * np.linalg.norm(arm["pre"][i][:3, 3])
        if slide[i]:
            third += W ** 3 * most[:, i] + 3 * W ** 2 * np.abs(d[:, i])
        else:
            W = W + np.abs(d[:, i])
        third += W ** 3 * np.linalg.norm(arm["post"][i][:3, 3])
    third += W ** 3 * np.linalg.norm(arm["tool"][:3, 3])
    out, todo, parts = np.zeros(len(d)), np.arange(len(d)), 2
    while len(todo):
        most_seen = np.empty(len(todo))
        some = max(1, 40000 // parts)
        for k in range(0, len(todo), some):
            e = todo[k:k + some]
            at = q[e][:, None] + d[e][:, None] * (np.arange(parts + 1) / parts)[None, :, None]
            axes, _, tip = _forward(arm, at.reshape(-1, n))
            v = _jacobian(axes, tip, slide)[:, :3].reshape(len(e), parts + 1, 3, n)
            most_seen[k:k + some] = np.linalg.norm(np.einsum("epxj,ej->epx", v, d[e]), axis=2).max(axis=1)
        more = third[todo] / (8.0 * parts ** 2)
        out[todo] = most_seen + more
        todo = todo[more > 1e-4 * most_seen] if parts < 512 else todo[:0]
        parts *= 4
    return out


def _followed(arm, H, start, starts: int = 6):
    """Candidates for an arm without a closed form: the path followed by search from several first answers."""
    N, n = len(H), arm["n"]
    C = np.full((N, starts, n), np.nan)
    reason = np.full((N, starts), "not_found", dtype="U11")
    for k in range(starts):
        r = arm_ik_numeric(arm, H, task="axis", start_rad=start if k == 0 else None, starts=8 if k == 0 else 24, seed=k) \
            if k == 0 else arm_ik_numeric(arm, H, task="axis", start_rad=_random_start(arm, k), starts=8, seed=k)
        C[:, k], reason[:, k] = r["q_rad"], r["why"]
        if k == 0 and not r["ok"].any():
            break
    return C, reason


def _random_start(arm, seed):
    lo, hi = np.clip(arm["limits"][:, 0], -math.pi, math.pi), np.clip(arm["limits"][:, 1], -math.pi, math.pi)
    return np.random.default_rng(1000 + seed).uniform(np.minimum(lo, hi), np.maximum(lo, hi) + 1e-12)


# ---------------------------------------------------------------- what is really drawn
def arm_path_error(arm: dict, q_rad, points_m, *, pen_down=None, paper_pose=None, between: int = 8) -> dict:
    """How far the drawn line is from the wanted one, in mm: joint angles put back through the forward kinematics.

    The tip is compared at the points and at ``between`` places inside every step, where each joint moves evenly from one
    value to the next, as a controller that interpolates joints does; there the distance is to the straight piece between
    the two points. ``pen_down`` (N) limits it to steps with the pen on the paper. With ``paper_pose`` the part square to
    the sheet is given too: ``above_mm`` (the pen floats) and ``below_mm`` (it is pressed in), largest values.

    Returned: ``at_points_max_mm``, ``at_points_mean_mm``, ``between_max_mm``, ``between_mean_mm``, ``worst_index`` (step)
    and ``tip_m`` (N - 1, ``between`` + 1, 3: the drawn line, step by step). Bending, backlash and calibration of a real
    arm are not in it.
    """
    arm = _check_arm(arm)
    q, one = _check_q(arm, q_rad)
    P = _finite("points_m", points_m)
    if one or P.shape != (len(q), 3) or len(q) < 2:
        raise ValueError("q_rad must be (N, n) and points_m (N, 3) with the same N of at least 2")
    if isinstance(between, bool) or not isinstance(between, (int, np.integer)) or between < 1:
        raise ValueError("between must be a whole number of at least 1, got %r" % (between,))
    on = np.ones(len(q), bool) if pen_down is None else np.asarray(pen_down)
    if on.shape != (len(q),) or on.dtype != bool:
        raise ValueError("pen_down must be N values True / False")
    step = on[:-1] & on[1:]
    if not step.any():
        raise ValueError("pen_down leaves no step with the pen on the paper")
    f = np.arange(between + 1) / (between + 1.0)
    Q = q[:-1, None] + (q[1:] - q[:-1])[:, None] * f[None, :, None]
    tip = _forward(arm, Q.reshape(-1, arm["n"]))[2][:, :3, 3].reshape(len(q) - 1, between + 1, 3)
    d = (P[1:] - P[:-1])[:, None]
    t = np.clip(np.sum((tip - P[:-1, None]) * d, axis=2) / np.maximum(np.sum(d * d, axis=2), 1e-300), 0, 1)
    off = np.linalg.norm(tip - P[:-1, None] - t[..., None] * d, axis=2) * 1e3
    at = np.linalg.norm(_forward(arm, q)[2][:, :3, 3] - P, axis=1)[on] * 1e3
    inside = np.where(step[:, None], off[:, 1:], -1.0)
    out = {"at_points_max_mm": float(at.max()), "at_points_mean_mm": float(at.mean()),
           "between_max_mm": float(inside.max()), "between_mean_mm": float(off[step, 1:].mean()),
           "worst_index": int(np.argmax(inside.max(axis=1))), "tip_m": tip}
    if paper_pose is not None:
        H = _check_poses("paper_pose", paper_pose)[0][0]
        ends = _forward(arm, q[on])[2][:, :3, 3]       # the last point of a stroke belongs to no step
        z = np.concatenate([(tip[step].reshape(-1, 3) - H[:3, 3]) @ H[:3, 2], (ends - H[:3, 3]) @ H[:3, 2]]) * 1e3
        out["above_mm"], out["below_mm"] = float(max(z.max(), 0.0)), float(max(-z.min(), 0.0))
    return out


# ---------------------------------------------------------------- does the arm go through something
def _segments(a, b, c, d) -> np.ndarray:
    """Distance between the segments a-b and c-d (last axis 3).

    The smallest distance is at an end of one of them, or where the common perpendicular of both lines meets both. All five
    places are looked at and the smallest counts. Each is the distance of two points that do lie on the segments, so nearly
    parallel segments, where the perpendicular cannot be computed well, need no threshold: there the ends decide.
    """
    u, v, r = b - a, d - c, a - c

    def dot(x, y):
        return np.sum(x * y, axis=-1)

    def share(top, below):                             # place on a segment, 0 to 1; a segment without a length is a point
        return np.clip(top / np.where(below > 0, below, 1.0), 0, 1)
    A, E, B, C, F = dot(u, u), dot(v, v), dot(u, v), dot(u, r), dot(v, r)
    cross = np.cross(u, v)
    s = share(dot(np.cross(v, r), cross), dot(cross, cross))
    pairs = ((s, share(B * s + F, E)), (0.0, share(F, E)), (1.0, share(B + F, E)), (share(-C, A), 0.0), (share(B - C, A), 1.0))
    return np.min([np.linalg.norm(r + np.asarray(s)[..., None] * u - np.asarray(t)[..., None] * v, axis=-1) for s, t in pairs], axis=0)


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


def arm_clearance(arm: dict, q_rad, *, floor_z_m=None, sheet_pose=None, sheet_size_m=None, tool_radius_m: float = 0.005,
                  radius_m=None, mounted=None, things=None, leave_out=()) -> dict:
    """Smallest gap between a robot arm, taken as thick rods, and a sheet, the floor and itself; negative = goes through.

    The rods are ``arm["body"]`` (``arm_preset``: they enclose the published surfaces of the arm) or, with ``radius_m``, the lines
    between the joints with that radius. ``floor_z_m`` is a level plane that the base stands on. ``sheet_pose`` (4 x 4, z
    out of the sheet, as in :func:`arm_writing_path`) and ``sheet_size_m`` ((x0, x1), (y0, y1)) give a flat rectangle; the
    tool is left out there, since its tip has to touch it (a part of the body that is only called ``tool`` is not). The tool is a rod from where it starts to the tip. Where
    :func:`armkin.arm_with_tool` was given an ``offset_m``, a second rod ``tool mount`` of the same radius goes straight from the flange
    (the origin of the last link) to that start, and is compared with everything, the sheet too: something has to hold the tool there.
    If yours is held by a thicker or bent part, the gap of that part is not in it. ``mounted`` names the rods that stand on the floor by design and are
    not compared with it, for example ``("base",)``, or ``("joint 1 - 2",)`` with ``radius_m``; nothing is left out without
    being named, so an arm that is bolted to the floor shows a negative gap until you say so.

    ``self`` is the smallest gap between two parts whose distance changes with the position of the arm. Pairs with a
    distance that never changes (found from random positions within the ranges) cannot collide by moving; they are listed in
    ``fixed`` with their gap; so cannot the neighbours in ``arm["apart"]``, which keep a distance at every angle (``apart``). Of two rods that share a joint
    the piece within the sum of their radii from it is left out, as they overlap there by design; the rest is compared, so
    a link that folds back onto its neighbour (less than about 60 degrees between them) shows. Where such a rod is no longer
    than that piece, nothing is left to compare in this row; the pair is then named in ``left_out`` with the number of
    ``rows`` it concerns (a sliding joint changes that from row to row).

    ``things`` are the other things in the cell, a mapping of names to boxes, planes, clouds of points or triangles::

        {"table": {"plane": T}, "carton": {"box": (0.3, 0.2, 0.1), "pose": T},            # T at the centre of the box
         "scan": {"points": P, "radius_m": 0.003}, "guard": {"vertices": V, "faces": F}}

    All parts are compared with all of them, the tool too; ``leave_out`` names pairs that touch by design, such as
    ``(("base", "table"),)``. Per thing the answer is in ``each``. A gap is the distance of the middle line of the rod less its
    radius; where that line itself is in something solid it is minus the radius, so it is no depth. For points it is
    never too large, but up to 0.01 mm too small. ``notes`` says what the things do not tell: a cloud nothing about the space between and behind its points,
    an open surface nothing about its inside. Grippers are added by :func:`armcell.arm_with_rods`,
    held parts by :func:`armcell.arm_attach`; what may touch such a part is counted in ``pairs`` as ``allowed``.

    A name changes no gap: parts are told apart by their place in the arm. A name in ``mounted``, ``leave_out`` or ``touch`` means every part of the body
    that has it, or all of a held part. One that means the tool and a part of the body too is refused. The rods of a held part ``bar`` are
    listed as ``bar 0``, ``bar 1`` ..., as ``bar 0 (held)`` where something else has that name.

    Returned: per check (``floor``, ``sheet``, ``self``, ``things``) a dict with ``gap_m``, ``index`` (row of ``q_rad``) and ``parts``;
    None where nothing was asked or no pair can change; ``fixed`` (list of ``parts``, ``gap_m``), ``left_out``
    (list of ``parts``, ``rows``), ``parts`` (names of all rods), ``mounted`` and ``pairs``: how many pairs were ``compared``,
    ``fixed``, ``apart`` and ``left_out`` in every row, together ``all``; ``left_out_in_some_rows`` counts those among the first that
    were not compared everywhere. ``self_complete`` is False as soon as any pair is missing in any row: the gap in ``self`` is
    then not that of the whole arm. ``rows_out_of_range`` are the rows the arm cannot take up because a joint would leave its range;
    they are compared all the same, and ``notes`` says so. A coarse look with rounded rod ends, tested only at the given rows: no cables, no
    gripper, no other object than those named, nothing between the rows. It does not replace the collision check of the real cell.
    """
    rows, out, _ = _gap_rows(arm, q_rad, floor_z_m, sheet_pose, sheet_size_m, tool_radius_m, radius_m, mounted, things,
                             leave_out)
    del out["ids"]                                     # only for armplan
    for key, found in _by_label(rows, out["names"]).items():
        if found:
            g, i, parts = min(((float(np.nanmin(v)), int(np.nanargmin(v)), p) for v, p in found), key=lambda x: x[0])
            out[key] = {"gap_m": g, "index": i, "parts": parts}
    for name in out["each"]:
        found = [(v, out["names"][p[0]]) for v, p in rows["things"] if p[1] == name]
        if found:
            g, i, part = min(((float(v.min()), int(v.argmin()), p) for v, p in found), key=lambda x: x[0])
            out["each"][name] = {"gap_m": g, "index": i, "part": part}
    del out["names"]
    return out


class _Part(NamedTuple):
    """One rod of an arm. Its number in the list of :func:`_parts` is what it is known by; the name is only shown and asked for."""

    name: str
    kind: str                                          # "joint" (a line between two joints), "body", "held", "tool" or "mount"
    of: str                                            # the held part it belongs to
    link: int                                          # moves with this link, 0 = the base
    a: tuple | None                                    # both ends in the frame of that link; None for "joint"
    b: tuple | None
    r: float


def _parts(arm, r_tool: float, r_joint=None) -> list:
    """All rods of an arm, always in the same order: links, held parts, tool, mount of the tool."""
    if r_joint is not None:
        out = [_Part("joint %d - %d" % (i + 1, i + 2), "joint", "", i + 1, None, None, r_joint) for i in range(arm["n"])]
    else:
        out = [_Part(name, "body", "", k, a, b, r) for name, k, a, b, r in arm.get("body") or ()]
    at, tip = np.asarray(arm.get("tool_start", (0.0, 0.0, 0.0)), float), np.asarray(arm["tool"], float)[:3, 3]      # in the frame of the last link
    tool = [_Part("tool", "tool", "", arm["n"], tuple(at.tolist()), tuple(tip.tolist()), r_tool)] if np.linalg.norm(tip - at) > 1e-9 else []
    if np.linalg.norm(at) > 1e-9:
        tool.append(_Part("tool mount", "mount", "", arm["n"], (0.0, 0.0, 0.0), tuple(at.tolist()), r_tool))
    held = arm.get("attached", {})
    taken = {p.name for p in (*out, *tool)} | set(held)
    for name, x in held.items():
        for rod, k, a, b, r in x["rods"]:
            label, n = rod, 1
            while label in taken:
                label, n = "%s (held%s)" % (rod, "" if n == 1 else " %d" % n), n + 1
            taken.add(label)
            out.append(_Part(label, "held", name, k, a, b, r))
    return out + tool


def _called(parts, name, what: str, rods: bool = True) -> list:
    """The numbers of the parts that a name given by the user means. One rod of a held part comes last (and only with ``rods``):
    its name was made here and must not stand in the way of one that was given."""
    ways = (("a part of the body", [i for i, p in enumerate(parts) if p.kind in ("body", "joint") and p.name == name]),
            ("a held part", [i for i, p in enumerate(parts) if p.kind == "held" and p.of == name]),
            ("the tool", [i for i, p in enumerate(parts) if p.kind in ("tool", "mount") and p.name == name]))
    ways = [w for w in ways if w[1]]
    if len(ways) > 1:
        raise ValueError("%s names %r, which is %s; give the part of the body another name" % (what, name, " and also ".join(w[0] for w in ways)))
    return ways[0][1] if ways else [i for i, p in enumerate(parts) if rods and p.kind == "held" and p.name == name]


def _pairs_called(parts, pairs, what: str) -> list:
    """Pairs (part, thing) of the user as (number, thing), and those whose part does not exist."""
    named = [(_called(parts, p[0], what), p) for p in pairs]
    return [(i, p[1]) for some, p in named for i in some], [tuple(p) for some, p in named if not some]


def _by_label(rows, names) -> dict:
    """The gaps of :func:`_gap_rows` with names in the place of numbers."""
    put = {"things": lambda p: (names[p[0]], p[1]), "self": lambda p: (names[p[0]], names[p[1]])}
    return {key: [(v, put.get(key, names.__getitem__)(p)) for v, p in found] for key, found in rows.items()}


def _gap_rows(arm, q_rad, floor_z_m, sheet_pose, sheet_size_m, tool_radius_m, radius_m, mounted, things=None,
              leave_out=(), known=None):
    """The gaps behind :func:`arm_clearance`: per check a list of (gap in every row, what); its answer without them;
    and the rows in which a pair of parts could not be compared. Parts are numbers here, those of :func:`_parts` (``names`` in the answer
    has their names). With ``known`` (``ids`` of an answer: the pairs with a fixed distance, the seams, the parts there are), as found
    before for the whole ranges: no gap is nan; a rod shorter than its seam counts with its far end, and the third answer says for
    each pair in which rows this was so (1 = the first rod, 2 = the second, 3 = both)."""
    arm = _check_arm(arm)
    q = _check_q(arm, q_rad)[0]
    r_tool = _positive("tool_radius_m", tool_radius_m)
    if not len(q):
        raise ValueError("arm_clearance: q_rad has no rows")
    # further positions, only to tell which pairs of parts can come nearer to each other at all
    lim, slide, L = arm["limits"], arm["prismatic"], _char_length(arm)
    lo = np.where(np.isfinite(lim[:, 0]), lim[:, 0], np.where(slide, -L, -math.pi))
    hi = np.where(np.isfinite(lim[:, 1]), lim[:, 1], np.where(slide, L, math.pi))
    lo, hi = np.minimum(np.minimum(lo, hi), q.min(axis=0)), np.maximum(np.maximum(lo, hi), q.max(axis=0))    # rows may be outside
    more = _spread(lo, hi, 200) if known is None else np.empty((0, arm["n"]))
    outside = np.flatnonzero(((q < lim[:, 0] - 1e-9) | (q > lim[:, 1] + 1e-9)).any(axis=1))
    n_q = len(q)
    q = np.concatenate([q, more])
    axes, links, tip = _forward(arm, q)
    frames = np.concatenate([np.tile(np.asarray(arm.get("base", np.eye(4))), (len(q), 1, 1, 1)), links], axis=1)
    if radius_m is None and not arm.get("body"):
        raise ValueError("arm_clearance: this arm has no body; give radius_m, the thickness of its links")
    parts = _parts(arm, r_tool, None if radius_m is None else _positive("radius_m", radius_m))
    names, kind = [p.name for p in parts], [p.kind for p in parts]
    X = np.concatenate([axes[:, :, :3, 3], links[:, -1:, :3, 3]], axis=1)
    rods = []                                          # (number, start, end, radius)
    for i, p in enumerate(parts):
        if p.kind == "joint":                          # one that never has a length is no part; which these are does not depend on the rows
            if i in known[2] if known is not None else np.linalg.norm(X[:, i + 1] - X[:, i], axis=1).max() > 1e-9:
                rods.append((i, X[:, i], X[:, i + 1], p.r))
        else:
            F = frames[:, p.link]
            rods.append((i, *(F[:, :3, :3] @ np.array(e, float) + F[:, :3, 3] for e in (p.a, p.b)), p.r))
    there = {rod[0] for rod in rods}
    held = arm.get("attached", {})
    allowed = set()                                    # rods of one held part, and what may touch it
    for name, x in held.items():
        mine = [i for i, p in enumerate(parts) if p.kind == "held" and p.of == name]
        touch = [i for t in x["touch"] for i in _called(parts, t, "arm_clearance: touch of %r" % name, rods=False)]
        allowed |= {(min(i, j), max(i, j)) for i in mine for j in (*mine, *touch)}
    size = _char_length(arm)
    flange, bent = links[:, -1, :3, 3], "mount" in kind
    begin = links[:, -1, :3, :3] @ np.asarray(arm["tool_start"], float) + flange if bent else flange

    if mounted is None or isinstance(mounted, str):
        mounted = () if mounted is None else (mounted,)
    if not isinstance(mounted, (tuple, list, set, frozenset)):
        raise ValueError("arm_clearance: mounted must be names of parts, got %r" % (mounted,))
    mounted = tuple(mounted)
    stands = {m: there.intersection(_called(parts, m, "arm_clearance: mounted")) for m in mounted}
    unknown = [m for m in mounted if not stands[m]]
    if unknown:
        raise ValueError("arm_clearance: mounted names %s; the parts are %s" % (unknown, [names[rod[0]] for rod in rods]))
    every, rods = rods, [(i, a[:n_q], b[:n_q], r) for i, a, b, r in rods]
    out = {"floor": None, "sheet": None, "self": None, "self_complete": True, "fixed": [], "left_out": [], "mounted": mounted,
           "parts": tuple(names[rod[0]] for rod in rods), "rows_out_of_range": tuple(outside.tolist()), "notes": []}
    if len(outside):
        out["notes"].append(_outside(lim, q[:n_q], outside))
    found = {"floor": [], "sheet": [], "self": [], "things": []}
    out.update(things=None, each={}, leave_out=())
    if things is None and len(leave_out):
        raise ValueError("arm_clearance: leave_out names pairs of a part and a thing, but there are no things")
    if things is not None:
        things, said = _check_things(things)
        if known is None:
            out["notes"] += said + _units(arm, things)
        if isinstance(leave_out, str) or not all(isinstance(p, (tuple, list)) and len(p) == 2 for p in leave_out):
            raise ValueError("arm_clearance: leave_out must be pairs (part, thing), got %r" % (leave_out,))
        skip, wrong = _pairs_called(parts, leave_out, "arm_clearance: leave_out")
        skip = set(skip)
        wrong += [(names[i], key) for i, key in skip if i not in there or key not in things]
        if wrong:
            raise ValueError("arm_clearance: leave_out names %s; the parts are %s, the things %s" % (wrong, out["parts"], tuple(things)))
        out["leave_out"], out["each"] = tuple(sorted({(names[i], key) for i, key in skip})), dict.fromkeys(things)
        found["things"] = [(_to_thing(a, b, x) - r, (i, key)) for key, x in things.items() for i, a, b, r in rods if (i, key) not in skip]
    apart = set() if radius_m is not None else {tuple(p) for p in arm.get("apart", ())}
    out["apart"] = tuple(sorted(apart))
    body = [p.name for p in parts if p.kind == "body"]
    far = {(body.index(m), body.index(k)) for m, k in apart if body.count(m) == 1 == body.count(k)}      # said of two parts of the body, not of two of one name
    if floor_z_m is not None:
        z = float(_finite("floor_z_m", floor_z_m, ()))
        found["floor"] = [(np.minimum(a[:, 2], b[:, 2]) - r - z, i) for i, a, b, r in rods if not any(i in s for s in stands.values())]
    if (sheet_pose is None) != (sheet_size_m is None):
        raise ValueError("sheet_pose and sheet_size_m belong together")
    if sheet_pose is not None:
        H = _check_poses("sheet_pose", sheet_pose)[0][0]
        S = _finite("sheet_size_m", sheet_size_m, (2, 2))
        if not (S[:, 0] < S[:, 1]).all():
            raise ValueError("sheet_size_m must be ((x0, x1), (y0, y1)) with x0 < x1 and y0 < y1")
        H = H.copy()
        H[:3, 3] += H[:3, :2] @ S.mean(axis=1)         # a box without thickness, at the centre of the sheet
        flat = np.append((S[:, 1] - S[:, 0]) / 2, 0.0)
        found["sheet"] = [(_to_box(a, b, H, flat) - r, i) for i, a, b, r in rods if kind[i] != "tool"]
    rows, cut, seams, short = found["self"], np.zeros(n_q, bool), {}, {}
    spared, told, still, gone_in, through = 0, 0, {}, set(), set()
    for i, (m, a, b, r) in enumerate(every):
        for k, c, d, s in every[i + 1:]:
            if (m, k) in allowed:
                spared += 1
                continue
            if (m, k) in far or known is not None and (m, k) in known[0]:
                told += (m, k) in far
                continue
            stiff = kind[m] == "tool"                  # with its mount one part, bent at the start of the tool
            if known is not None:
                seam = known[1][m, k]
            else:
                seam = None if stiff else _seam(a, b, flange, flange) if bent and kind[k] in ("tool", "mount") else _seam(a, b, c, d)
            if bent and kind[k] in ("tool", "mount") and not stiff:
                gap, few = _pair_bent(a, b, flange, begin, tip[:, :3, 3], r + s, seam)[kind[k] == "mount"]
            else:
                gap, few = _pair(a, b, c, d, r + s, seam)
            if known is not None:
                rows.append((gap - r - s, (m, k)))
                if few.any():
                    short[m, k] = few
                continue
            seams[m, k] = seam
            gap[few > 0] = np.nan
            cut |= np.isnan(gap[:n_q])
            gone = int(np.isnan(gap[:n_q]).sum())
            if gone:
                out["left_out"].append({"parts": (names[m], names[k]), "rows": gone})
                gone_in.add((m, k))
            if gone == n_q:
                continue
            if np.nanmax(gap) - np.nanmin(gap) < 1e-7 * size:
                out["fixed"].append({"parts": (names[m], names[k]), "gap_m": float(np.nanmin(gap) - r - s)})
                still[m, k] = out["fixed"][-1]["gap_m"]
                if still[m, k] < 0:
                    through |= {(parts[i].of, names[j]) for i, j in ((m, k), (k, m)) if kind[i] == "held"}
            else:
                rows.append((gap[:n_q] - r - s, (m, k)))
    out["names"] = names
    if known is not None:
        return found, out, short
    lost = sum(x["rows"] == n_q for x in out["left_out"])
    out["self_complete"] = not out["left_out"]
    out["pairs"] = {"compared": len(rows), "fixed": len(out["fixed"]), "apart": told, "allowed": spared, "left_out": lost, "all": len(every) * (len(every) - 1) // 2,
                    "left_out_in_some_rows": len(out["left_out"]) - lost}
    out["ids"] = (still, seams, there, gone_in)
    out["notes"] += ["%s: goes through %s in the hand, which is not named in touch" % p for p in sorted(through)]
    return found, out, cut


def _spread(lo, hi, n: int) -> np.ndarray:
    """Joint values anywhere within the ranges, and some with one joint at the end of its range."""
    rng = np.random.default_rng(0)
    out = rng.uniform(lo, hi, (n + 8 * len(lo), len(lo)))
    for j in range(len(lo)):
        out[n + 8 * j:n + 8 * j + 4, j], out[n + 8 * j + 4:n + 8 * j + 8, j] = lo[j], hi[j]
    return out


def _outside(lim, q, rows) -> str:
    joints = np.flatnonzero(((q < lim[:, 0] - 1e-9) | (q > lim[:, 1] + 1e-9)).any(axis=0)) + 1
    return "%d of %d rows are outside the joint ranges (joint %s, first in row %d); they are compared all the same" % (
        len(rows), len(q), ", ".join(map(str, joints)), rows[0])


def _seam(a, b, c, d):
    """Which ends of two rods are always at the same place: (end of the first, end of the second), or None."""
    for i, p in enumerate((a, b)):
        for k, o in enumerate((c, d)):
            if np.linalg.norm(p - o, axis=1).max() <= 1e-9:
                return i, k
    return None


def _pair(a, b, c, d, length: float, seam):
    """Distance of two rods over all positions; with a ``seam``, without the piece ``length`` long at that end. A rod that is no longer
    than that counts with its far end; the second answer names these rows (1 = the first rod, 2 = the second, 3 = both)."""
    if seam is None:
        return _segments(a, b, c, d), np.zeros(len(a), np.uint8)
    (p, p2), (o, o2) = ((a, b) if seam[0] == 0 else (b, a)), ((c, d) if seam[1] == 0 else (d, c))
    u, v = p2 - p, o2 - o
    lu, lv = np.linalg.norm(u, axis=1), np.linalg.norm(v, axis=1)
    f, g = (np.where(x > length, length / np.maximum(x, 1e-300), 1.0)[:, None] for x in (lu, lv))
    return _segments(p + u * f, p2, o + v * g, o2), ((lu <= length) + 2 * (lv <= length)).astype(np.uint8)


def _pair_bent(a, b, flange, begin, tip, length: float, seam):
    """As :func:`_pair` for a rod and the tool, and for that rod and the mount of the tool: together these are one part with a bend.
    With a ``seam`` the rod always ends at the flange. The piece left out is then counted along the mount and on into the tool; where
    the mount lies wholly in that piece, it has the answer of what follows."""
    if seam is None:
        none = np.zeros(len(a), np.uint8)
        return (_segments(a, b, begin, tip), none), (_segments(a, b, flange, begin), none)
    p, p2 = (a, b) if seam[0] == 0 else (b, a)
    u, m, t = p2 - p, begin - flange, tip - begin
    lu, lm, lt = (np.linalg.norm(x, axis=1) for x in (u, m, t))

    def after(start, way, size, cut):                  # the far end where nothing is left
        return start + way * np.where(size > cut, cut / np.maximum(size, 1e-300), 1.0)[:, None]
    rest = np.maximum(length - lm, 0.0)
    far, whole = after(p, u, lu, length), lm > length
    few = ((lu <= length) + 2 * (lt <= rest)).astype(np.uint8)
    tool = _segments(far, p2, after(begin, t, lt, rest), tip)
    mount = np.where(whole, _segments(far, p2, after(flange, m, lm, length), begin), tool)
    return (tool, few), (mount, np.where(whole, lu <= length, few).astype(np.uint8))
