# -*- coding: utf-8 -*-
"""armplan — is a whole motion of a robot arm free, also between its points, and a way round the things that stand there.

:func:`arm_motion_clearance` gives the smallest gap along a motion together with a value below which it cannot fall anywhere,
:func:`arm_gripper_clearance` does the same for fingers that open or close while the arm stands still, :func:`arm_free_path` looks for joint values from where the arm stands to a goal without touching anything. The things are
those of :mod:`armcell`, the thick rods those of ``armpath.arm_clearance``.

Calculation only; nothing here moves a robot. "Free" is said of the rods and the things that were given and of nothing else.
Before a real arm moves, collisions, payload, acceleration and the safety functions have to be checked separately.

The names in this module are provisional (:data:`PROVISIONAL`).
"""
from __future__ import annotations

import math
import time
from collections.abc import Mapping

import numpy as np

from armcell import _by_name, _check_things, _sunk, _to_thing, arm_with_rods
from armkin import _char_length, _check_arm, _check_q, _finite, _forward, _positive
from armpath import _gap_rows, _outside, _spread

__all__ = ["arm_motion_clearance", "arm_gripper_clearance", "arm_free_path"]
PROVISIONAL = tuple(__all__)


#: An end of a path with less than this to spare: the path is then shown for a clearance smaller by ``GIVE_M``, as no search can tell the two apart.
EDGE_M, GIVE_M = 4e-5, 2e-5


class _Stop(Exception):
    """The search has used up what it was allowed: ``max_rows`` or ``max_s``."""


class _Cell:
    """Gaps of one arm among fixed things, one column per pair, and how fast each can shrink.

    When joint j moves by dq, no place on a rod moves further than its largest distance from the axis times dq. Summed over the
    joints between the two partners this is the most the gap can change; ``rate`` (pairs x joints) holds these distances. A joint
    that slides between the two moves the rod away from the axis: this is added from where the motion really goes (``slides``).
    """

    def __init__(self, arm, floor_z_m, things, leave_out, mounted, tool_radius_m, radius_m, q):
        self.arm, self.args = arm, (floor_z_m, None, None, tool_radius_m, radius_m, mounted,
                                    None if things is None else _check_things(things)[0], leave_out)
        lim, slide, L = arm["limits"], arm["prismatic"], _char_length(arm)
        lo = np.where(np.isfinite(lim[:, 0]), lim[:, 0], np.where(slide, -L, -math.pi))
        hi = np.where(np.isfinite(lim[:, 1]), lim[:, 1], np.where(slide, L, math.pi))
        lo, hi = np.minimum(np.minimum(lo, hi), q.min(axis=0)), np.maximum(np.maximum(lo, hi), q.max(axis=0))
        rows, info, _ = _gap_rows(arm, np.concatenate([q[:1], _spread(lo, hi, 50)]), *self.args)
        self.still = {x["parts"] for x in info["fixed"]}
        self.known = (self.still, info["seams"])
        self.pairs = [(key, p) for key in ("floor", "things", "self") for _, p in rows[key]]
        self.pairs += [("self", x["parts"]) for x in info["left_out"] if ("self", x["parts"]) not in self.pairs
                       and x["parts"] not in self.still]
        self.loose = bool(slide.any() or info["left_out"])      # may a rod be too short to be compared?
        self.limits, self.unseen = (np.inf, np.inf), {}
        self.asked = 0
        self.off = np.zeros(len(self.pairs), bool)     # pairs that are looked at elsewhere
        self.place = {p: i for i, p in enumerate(self.pairs)}
        self.notes = [x for x in info["notes"] if "outside the joint ranges" not in x]
        rows_out = np.flatnonzero(((q < lim[:, 0] - 1e-9) | (q > lim[:, 1] + 1e-9)).any(axis=1))
        if len(rows_out):
            self.notes.append(_outside(lim, q, rows_out))
        if info["mounted"]:
            self.notes.append("not compared with the floor, as asked (mounted): " + ", ".join(info["mounted"]))
        lever, link = self._levers(radius_m)
        near = 1 if radius_m is not None else 0        # there the root of a rod belongs to the link before
        n = arm["n"]
        self.rate, self.slides = np.zeros((len(self.pairs), n)), np.zeros((len(self.pairs), n, n))
        for i, (key, p) in enumerate(self.pairs):
            if key == "self":
                far = max(p, key=lambda x: link[x])
                first = max(min(link[x] for x in p) - near, 0)
            else:
                far, first = p if key == "floor" else p[0], 0
            self.rate[i, first:] = lever[far][first:]
            for j in range(first, link[far]):          # turning joint j moves what slides out beyond it
                if not slide[j]:
                    self.slides[i, j, j + 1:link[far]] = slide[j + 1:link[far]]
        self.slides = self.slides if self.slides.any() else None

    def _levers(self, radius_m):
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
        for x in arm.get("attached", {}).values():
            for name, k, a, b, _ in x["rods"]:
                ends[name] = (k, max(float(size(a)), float(size(b))))
        begin = float(size(np.asarray(arm.get("tool_start", np.zeros(3)), float)))      # a tool may start further out than its tip
        ends["tool"], ends["tool mount"] = (n, max(begin, float(size(arm["tool"][:3, 3])))), (n, begin)
        lever = {}
        for name, (k, x) in ends.items():
            r = np.zeros(n)
            for j in range(k):
                if arm["prismatic"][j]:
                    r[j] = 1.0
                    continue
                r[j] = x + size(post[j, :2]) + sum(size(post[i]) + size(pre[i]) for i in range(j + 1, k))
            lever[name] = r
        return lever, {name: k for name, (k, _) in ends.items()}

    def full(self, q):
        """(rows x pairs) gaps, and where a rod was too short (0 = nowhere, 1 / 2 = the first / second rod, 3 = both)."""
        self.asked += len(q)
        if self.asked > self.limits[0]:
            raise _Stop("max_rows")
        if time.monotonic() > self.limits[1]:
            raise _Stop("max_s")
        rows, _, short = _gap_rows(self.arm, q, *self.args, known=self.known)
        G = np.full((len(q), len(self.pairs)), np.inf)
        for key, found in rows.items():
            for v, p in found:
                G[:, self.place[key, p]] = v
        S = np.zeros(G.shape, np.uint8)
        for p, few in short.items():
            S[:, self.place["self", p]] = few
        G[:, self.off], S[:, self.off] = np.inf, 0
        return G, S

    def gaps(self, q):
        """(rows x pairs); inf where a pair cannot be compared."""
        G, S = self.full(q)
        return np.where(S > 0, np.inf, G) if self.loose else G

    def axes(self, c, q):
        """Both ends of the middle line of the part in pair ``c``, a pair with a thing, and its radius."""
        name, arm = self.pairs[c][1][0], self.arm
        axes, links, tip = _forward(arm, q)
        if self.args[4] is not None and name.startswith("joint "):
            X = np.concatenate([axes[:, :, :3, 3], links[:, -1:, :3, 3]], axis=1)
            i = int(name.split()[1]) - 1
            return X[:, i], X[:, i + 1], self.args[4]
        if name in ("tool", "tool mount"):
            flange = links[:, -1, :3, 3]
            begin = links[:, -1, :3, :3] @ np.asarray(arm.get("tool_start", np.zeros(3)), float) + flange
            return (begin, tip[:, :3, 3], self.args[3]) if name == "tool" else (flange, begin, self.args[3])
        k, a, b, r = next(x[1:] for x in (*(arm.get("body") or ()), *(r for h in arm.get("attached", {}).values() for r in h["rods"])) if x[0] == name)
        F = links[:, k - 1] if k else np.broadcast_to(arm.get("base", np.eye(4)), (len(q), 4, 4))
        return *(F[:, :3, :3] @ np.array(p, float) + F[:, :3, 3] for p in (a, b)), r

    def move(self, A, B):
        """The most each gap can change on the straight motions A -> B."""
        d = np.abs(B - A)
        out = d @ self.rate.T
        if self.slides is not None:
            out += np.einsum("ej,pji,ei->ep", d, self.slides, np.maximum(np.abs(A), np.abs(B)))
        return out

    def edges(self, A, B, GA, GB, need=None, tol=1e-3):
        """Straight motions A -> B in joint values. The gap at two places can shrink between them only as far as the parts move;
        pieces are halved until that decides. With ``need``: is every gap at least ``need`` everywhere? Without: the smallest
        gap of all to ``tol``. A rod that is too short at both ends of a piece is too short all along it (its length has no maximum
        in between): there the pair is not compared, and ``unseen`` keeps where. Returns ok, the smallest gap seen, the limit below it, where, which pair, steps, rows."""
        E = len(A)
        move = self.move(A, B)
        s0 = s1 = np.zeros((E, 0), np.uint8)
        if self.loose:
            (GA, s0), (GB, s1) = self.full(A), self.full(B)
            VA, VB = np.where(s0 > 0, np.inf, GA), np.where(s1 > 0, np.inf, GB)
        else:
            VA, VB = GA, GB
        seen = np.minimum(VA.min(axis=1), VB.min(axis=1))
        at = np.where(VA.min(axis=1) <= VB.min(axis=1), 0.0, 1.0)
        what = np.where(at == 0, VA.argmin(axis=1), VB.argmin(axis=1))
        low, step, asked = np.full(E, np.inf), np.zeros(E), 0
        e, t0, t1, g0, g1 = np.arange(E), np.zeros(E), np.ones(E), GA, GB
        while len(e):
            least = (g0 + g1 - move[e] * (t1 - t0)[:, None]) / 2
            if self.loose:
                gone = (s0 & s1) > 0
                least[gone] = np.inf
                some = least.min(axis=1)               # pieces that are not halved again: what is short at one end counts for all of it
                last = some >= (seen.min() - tol if need is None else need)
                for i, c in zip(*np.nonzero(gone | ((s0 | s1) > 0) & last[:, None])):
                    x = self.unseen.setdefault(c, [np.inf, -np.inf])
                    x[0], x[1] = min(x[0], e[i] + t0[i]), max(x[1], e[i] + t1[i])
            least = least.min(axis=1)
            if need is None:
                go = least < seen.min() - tol
            else:
                go = (least < need) & (seen[e] >= need)
            np.minimum.at(low, e[~go], least[~go])
            np.maximum.at(step, e[~go], (t1 - t0)[~go])
            e, t0, t1, g0, g1, s0, s1 = (x[go] for x in (e, t0, t1, g0, g1, s0, s1))
            if not len(e):
                break
            tm = 0.5 * (t0 + t1)
            gm, sm = (np.concatenate(x) for x in zip(*(self.full(A[e[k:k + 4096]] + tm[k:k + 4096, None] * (B - A)[e[k:k + 4096]])
                                                       for k in range(0, len(e), 4096))))
            sm = sm if self.loose else np.zeros((len(e), 0), np.uint8)
            asked += len(e)
            clear = np.where(sm > 0, np.inf, gm) if self.loose else gm
            m = clear.min(axis=1)
            for i in np.argsort(-m, kind="stable"):    # the smallest last
                if m[i] < seen[e[i]]:
                    seen[e[i]], at[e[i]], what[e[i]] = m[i], tm[i], clear[i].argmin()
            if need is not None:                       # at a place that was asked a little more is wanted: this ends the halving
                seen[e[m < need + tol]] = np.minimum(seen[e[m < need + tol]], np.nextafter(need, -np.inf))
            e, t0, t1, g0, g1, s0, s1 = (np.concatenate(x) for x in (
                (e, e), (t0, tm), (tm, t1), (g0, gm), (gm, g1), (s0, sm), (sm, s1)))
        return (seen >= need if need is not None else None), seen, np.minimum(low, seen), at, what, step, asked

    def name(self, i):
        key, p = self.pairs[i]
        return p if isinstance(p, tuple) else (p, key)


def _cell(arm, q, floor_z_m, things, leave_out, mounted, tool_radius_m, radius_m):
    if not arm.get("body") and radius_m is None:
        raise ValueError("this arm has no body; give radius_m, the thickness of its links")
    return _Cell(arm, floor_z_m, things, leave_out, mounted, tool_radius_m, radius_m, q)


def _said(cell, floor_z_m, things, leave_out):
    notes = []
    level = any(abs(np.asarray(x["plane"], float)[2, 2]) > .7 for x in (things or {}).values() if "plane" in x)     # no wall
    if floor_z_m is None and not level:
        notes.append("no floor was given (floor_z_m)")
    if things is None:
        notes.append("no other things in the cell were given (things)")
    if not cell.arm.get("attached"):
        notes.append("what the arm holds was not looked at; if it holds something, say so with arm_attach")
    if cell.unseen:
        notes.append("not compared everywhere, as a rod is too short there next to its joint (left_out): " + ", ".join(
            "%s - %s" % cell.name(c) for c in sorted(cell.unseen)))
    return notes + cell.notes + ["left out as asked: %s - %s" % tuple(p) for p in leave_out]


def _left(cell) -> dict:
    """What was not compared: pairs, and the first and last place (as ``at``) where that was so."""
    return {"complete": not cell.unseen, "left_out": [{"parts": cell.name(c), "from": float(x[0]), "to": float(x[1])}
                                                      for c, x in sorted(cell.unseen.items())]}


def _whole(cell, q, tol):
    """Smallest gap of a motion through the rows ``q`` and the value it cannot fall below."""
    cell.unseen = {}
    G = np.concatenate([cell.gaps(q[k:k + 4096]) for k in range(0, len(q), 4096)])
    if len(q) == 1:
        g = float(G.min())
        for c in np.flatnonzero(cell.full(q)[1][0]) if cell.loose else ():
            cell.unseen[c] = [0.0, 0.0]
        return {"gap_m": g, "proved_m": g, "at": 0.0, "parts": cell.name(int(G.argmin())), "step_deg": 0.0, "rows_checked": 1, **_left(cell)}
    _, seen, low, at, what, step, asked = cell.edges(q[:-1], q[1:], G[:-1], G[1:], tol=tol)
    k = int(np.argmin(seen))
    if not np.isfinite(seen[k]):                       # no pair could be compared anywhere
        return {"gap_m": math.nan, "proved_m": math.nan, "at": math.nan, "parts": None, "step_deg": math.nan, "rows_checked": asked + len(q), **_left(cell)}
    turn = np.where(cell.arm["prismatic"], 0.0, np.abs(np.diff(q, axis=0))).max(axis=1)
    return {"gap_m": float(seen[k]), "proved_m": float(low.min()), "at": float(k + at[k]), "parts": cell.name(int(what[k])),
            "step_deg": float(np.degrees((turn * step).max())), "rows_checked": asked + len(q),
            **_left(cell)}


def arm_motion_clearance(arm: dict, q_rad, *, floor_z_m=None, things=None, leave_out=(), mounted=(), tool_radius_m: float = 0.005,
                         radius_m=None, tol_m: float = 1e-3, leaving=(), leave_gap_m: float = 0.003) -> dict:
    """Smallest gap of an arm along a whole motion, with a value it cannot fall below anywhere, also between the rows.

    ``q_rad`` (M x n) are joint values passed one after another, each joint going straight from row to row (as those of
    ``arm_path`` or :func:`arm_free_path`). ``arm_clearance`` looks at the rows only; here every piece is halved until what the
    parts can move inside it no longer matters. The other arguments are those of ``arm_clearance``.

    Returned: ``gap_m``, the smallest gap at a place that was asked (negative = goes through), and ``proved_m``, at most
    ``tol_m`` smaller: what the parts can still move between two places is taken off, so no place of the motion has a smaller gap
    than that. ``at`` (2.25 = a quarter of the way from row 2 to row 3) and ``parts`` say where, ``step_deg`` is the largest
    turn of a joint between two neighbouring places asked, ``rows_checked`` their number, ``notes`` what was not looked at.
    ``complete`` is False when something could not be judged (see also ``leaving``), or a pair of parts not compared, as a rod next to a sliding joint was too short there;
    ``left_out`` lists these pairs with the places ``from`` and ``to`` (as ``at``) between which that was so.

    ``leaving`` names pairs (part, thing) that touch at the start and come apart, such as a box that is lifted off another, or a pen and the
    paper. Such a pair is not compared until its gap has reached ``leave_gap_m`` for the first time, and like any other from there on. Until
    then it may not go further in than it was at the start. ``leaving`` in the answer has for each pair

    * ``start_gap_m``, ``left_at`` (None = never came apart; ``complete`` is then False), the least ``gap_m`` and ``proved_m`` after it left;
    * ``pressed_m``: 0 = it never went more than ``tol_m`` closer than at the start; else how much, at the place ``pressed_at``. ``gap_m`` and ``proved_m``
      of the whole motion then count it: a pair that was free at the start with the gap that was left, one that touched with minus ``pressed_m``;
    * ``pressed_capped``: ``pressed_m`` is only the least it can be, as the middle line of the rod went into the thing or through it. With
      ``pressed_m`` 0 it was deep inside from the start: whether it was pushed in cannot be told, and ``complete`` is False;
    * ``slid_m``: how far it moved before it began to come apart, while it overlapped as at the start. If that is further than a rod goes that
      is lifted straight off, it is not judged (what does it pass through beside its middle line?): a note says so, and ``complete`` is False.

    For setting something down, give the motion backwards (``q_rad[::-1]``).

    This holds for the rods and the things given, for joints that keep to the straight motion, and in the calculation of a
    computer; a real controller may cut corners. The weight of what the arm holds is not looked at. Not for any decision about the safety of people.
    """
    arm = _check_arm(arm)
    q = _check_q(arm, q_rad)[0]
    tol = _positive("tol_m", tol_m)
    if not len(q):
        raise ValueError("arm_motion_clearance: q_rad has no rows")
    cell = _cell(arm, q, floor_z_m, things, leave_out, mounted, tool_radius_m, radius_m)
    if not cell.pairs:
        raise ValueError("arm_motion_clearance: there is nothing to compare")
    leaving = _by_name(arm, leaving)
    gap = _positive("leave_gap_m", leave_gap_m)
    wrong = [p for p in leaving if ("things", p) not in cell.place]
    if wrong:
        raise ValueError("arm_motion_clearance: leaving names %s; it must be pairs (part, thing) that are compared" % (wrong,))
    own = [cell.place["things", p] for p in leaving]
    apart = _leave(cell, q, own, tol, gap)             # before they are taken out of the rest
    cell.off[own] = True
    out = _whole(cell, q, tol)
    for x in apart:
        near = x.pop("near_m")
        for g, low, at in ((x["gap_m"], x["proved_m"], x["at"]), (*(near or (math.nan,) * 2), x["pressed_at"])):
            if not math.isnan(g):                      # nan: nothing of it could be compared
                if not out["gap_m"] <= g:
                    out.update(gap_m=g, at=at, parts=x["parts"])
                out["proved_m"] = low if math.isnan(out["proved_m"]) else min(out["proved_m"], low)
        if x["left_at"] is None or x["beside"] or x["pressed_capped"] and not x["pressed_m"]:
            out["complete"] = False                    # not compared, or it cannot be told whether it was pushed in
    out["leaving"] = apart
    out["notes"] = _said(cell, floor_z_m, things, leave_out)
    for x in apart:
        if x["left_at"] is None:
            out["notes"].append("%s - %s: never came apart, not compared" % x["parts"])
        if x["pressed_m"]:
            out["notes"].append("%s - %s: pushed %s %.1f mm closer than at the start" % (
                *x["parts"], "at least" if x["pressed_capped"] else "up to", x["pressed_m"] * 1e3))
        elif x["pressed_capped"]:
            out["notes"].append("%s - %s: deep inside at the start; whether it was pushed further in cannot be told" % x["parts"])
        if x.pop("beside"):
            out["notes"].append("%s - %s: moved %.1f mm on without coming apart; what it goes through beside its middle line is not judged" % (
                *x["parts"], x["slid_m"] * 1e3))
    return out


def _leave(cell, q, own, tol, gap) -> list:
    """Pairs that touch at the start: where they come apart, and their gap from there on. All are asked at the same places, so
    close that no gap can change by more than ``tol`` between two of them.

    The gap of a rod whose middle line enters a thing stays at minus its radius. Until a pair is apart, the depth of the line is taken off
    as well (``_sunk``), so that a pen that starts with its point on a surface and one that goes in are not the same."""
    if not len(own):
        return []
    if len(q) < 2:
        raise ValueError("arm_motion_clearance: leaving needs a motion, at least 2 rows")
    move = cell.move(q[:-1], q[1:])[:, own].max(axis=1)
    k = np.maximum(np.ceil(move / tol), 1).astype(int)
    if k.sum() > 200_000:
        raise ValueError("arm_motion_clearance: the motion is too long to follow the pairs in leaving at tol_m=%g; give its first "
                         "piece alone, or a larger tol_m" % tol)
    at = np.concatenate([i + np.arange(m) / m for i, m in enumerate(k)] + [[len(q) - 1.0]])
    i = np.minimum(at.astype(int), len(q) - 2)
    P = q[i] + (at - i)[:, None] * (q[i + 1] - q[i])
    G = np.concatenate([cell.gaps(P[s:s + 4096])[:, own] for s in range(0, len(P), 4096)])
    ways = cell.move(P[:-1], P[1:])[:, own]
    out = []
    for j, c in enumerate(own):
        g, far = G[:, j].copy(), np.flatnonzero(G[:, j] >= gap)
        first = int(far[0]) if len(far) else len(g) - 1
        g0, unknown, went, beside, beyond, slid = float(g[0]), False, False, False, 0.0, 0.0
        if cell.pairs[c][0] == "things" and g[:first + 1].min() < 0:
            thing = cell.args[6][cell.pairs[c][1][1]]
            a, b, r = cell.axes(c, P[:first + 1])
            if thing["kind"] != "plane":
                n = np.flatnonzero(g[:first + 1] <= -r + 1e-9)         # the middle line meets the thing
                deep = _sunk(a[n], b[n], thing)
                solid = deep > 1e-6 if thing["kind"] == "box" or thing.get("solid") else g[n] < -r - 1e-6 if thing.get("radius") else True
                ends = np.minimum(_to_thing(a[n], a[n], thing), _to_thing(b[n], b[n], thing))
                through = solid & (ends > tol)         # it comes out again on the other side
                g[n] -= deep
                if len(n) and n[0] == 0 and (through[0] or -r - g[0] > tol):
                    unknown = True                     # it was inside already: deeper and nearer to the other side look alike
                elif through.any():
                    beyond = float(ends[through].max())
                went = bool(len(n)) and bool(-r - g[n].min() > 1e-6)
            if g0 < -tol:                              # overlaps from the start: how far does it go on like that?
                for grown in (min(2e-5, tol), tol):    # little growth over a short way, more over a longer one
                    on = g[:first + 1] <= g[0] + grown
                    m = len(on) if on.all() else int(np.argmin(on))
                    slid = float(max(np.linalg.norm(x[:m] - x[0], axis=1).max() for x in (a, b)))
                    # a rod that is lifted straight off something at its side, at most its radius away, goes this far meanwhile
                    beside |= slid > math.sqrt(2 * r * grown + grown ** 2) + tol
        between = (g[:-1] + g[1:] - ways[:, j]) / 2
        seen = float(g[:first + 1].min())
        low = min(seen, float(between[:first].min(initial=np.inf)))
        press = max(float(g[0]) - low, beyond)
        pushed = press > tol
        x = {"parts": cell.name(c), "start_gap_m": g0, "left_at": None, "pressed_m": press if pushed else 0.0,
             "pressed_at": float(at[int(np.argmin(g[:first + 1]))]), "pressed_capped": bool(unknown or beyond > 0 or pushed and went), "slid_m": slid,
             "beside": beside and not pushed and thing["kind"] != "plane",     # on a plane the gap says all
             "gap_m": math.nan, "proved_m": math.nan, "at": math.nan, "near_m": None}
        if pushed or g0 > 0 and seen < -1e-6:          # nearest of the time before it left: as it is if it started free, else as pushed in
            x["near_m"] = (max(g0, 0.0) - max(float(g[0]) - seen, beyond), max(g0, 0.0) - press)
        if len(far):
            m = first + int(np.argmin(g[first:]))
            x.update(left_at=float(at[first]), gap_m=float(g[m]), at=float(at[m]),
                     proved_m=min(float(g[m]), float(between[first:].min(initial=np.inf))))
        out.append(x)
    return out


class _Fingers(_Cell):
    """Rods that change their shape at the tip of an arm that stands still. A row holds (start, end, radius) of every rod."""

    def __init__(self, T, names, floor_z_m, things, leave_out):
        self.T, self.floor, self.things = T, floor_z_m, things
        self.loose, self.unseen = False, {}
        self.pairs = [("floor", n) for n in names] if floor_z_m is not None else []
        self.pairs += [("things", (n, k)) for k in things for n in names if (n, k) not in leave_out]
        self.rod = [names.index(p if key == "floor" else p[0]) for key, p in self.pairs]

    def full(self, q):
        X = q.reshape(len(q), -1, 7)
        a, b = (X[:, :, s] @ self.T[:3, :3].T + self.T[:3, 3] for s in (slice(0, 3), slice(3, 6)))
        G = np.empty((len(q), len(self.pairs)))
        for i, ((key, p), r) in enumerate(zip(self.pairs, self.rod)):
            d = np.minimum(a[:, r, 2], b[:, r, 2]) - self.floor if key == "floor" else _to_thing(a[:, r], b[:, r], self.things[p[1]])
            G[:, i] = d - X[:, r, 6]
        return G, np.zeros((len(q), 0), np.uint8)

    def move(self, A, B):
        d = (B - A).reshape(len(A), -1, 7)
        far = np.maximum(np.linalg.norm(d[..., :3], axis=2), np.linalg.norm(d[..., 3:6], axis=2)) + np.abs(d[..., 6])
        return far[:, self.rod]


def arm_gripper_clearance(arm: dict, q_rad, stages, *, floor_z_m=None, things=None, leave_out=(), tol_m: float = 1e-3) -> dict:
    """Smallest gap of a gripper that opens or closes while the arm stands still, with a value it cannot fall below on the way.

    ``q_rad`` (n) is where the arm stands. ``stages`` are the shapes of the gripper one after another, at least two, each a mapping of
    rods as for :func:`armcell.arm_with_rods` (ends as seen from the tip) with the same names. Between two stages the ends of the rods go
    straight; fingers that swing on an arc need so many stages that this does not matter. ``leave_out`` names the pairs that are to
    touch, the fingers and the part they grip.

    Returned as by :func:`arm_motion_clearance`: ``gap_m``, ``proved_m``, ``at`` (0.5 = half way from the first stage to the second),
    ``parts``, ``rows_checked`` and ``notes``. The rods are compared with the floor and the things, not with each other and not with the
    arm; ask :func:`armpath.arm_clearance` of the arm with the first and the last shape for that.
    """
    arm = _check_arm(arm)
    q = _check_q(arm, q_rad)[0]
    if len(q) != 1:
        raise ValueError("arm_gripper_clearance: the arm stands still; q_rad must be one row of %d" % arm["n"])
    tol = _positive("tol_m", tol_m)
    if isinstance(stages, Mapping) or len(stages) < 2:
        raise ValueError("arm_gripper_clearance: stages must be at least two shapes of the gripper, one after another")
    plain = {**arm, "body": [("base", 0, (0, 0, 0), (0, 0, 0), 1.0)], "tool": np.eye(4), "tool_start": np.zeros(3)}      # only to check the rods
    names, rows = None, []
    for k, stage in enumerate(stages):
        body = arm_with_rods(plain, stage)["body"][1:]
        names = [b[0] for b in body] if names is None else names
        if {b[0] for b in body} != set(names):
            raise ValueError("arm_gripper_clearance: stage %d has other rods than the first" % k)
        at = {b[0]: b for b in body}
        rows.append([v for n in names for v in (*at[n][2], *at[n][3], at[n][4])])
    if floor_z_m is None and things is None:
        raise ValueError("arm_gripper_clearance: there is nothing to compare; give things or floor_z_m")
    checked, notes = ({}, []) if things is None else _check_things(things)
    skip = {tuple(p) for p in leave_out}
    wrong = [p for p in skip if len(p) != 2 or p[0] not in names or p[1] not in checked]
    if wrong:
        raise ValueError("arm_gripper_clearance: leave_out names %s; the rods are %s, the things %s" % (wrong, tuple(names), tuple(checked)))
    cell = _Fingers(_forward(arm, q)[2][0], names, None if floor_z_m is None else float(_finite("floor_z_m", floor_z_m, ())), checked, skip)
    if not cell.pairs:
        raise ValueError("arm_gripper_clearance: every pair is left out")
    X = np.array(rows, float)
    G = cell.gaps(X)
    _, seen, low, at, what, _, asked = cell.edges(X[:-1], X[1:], G[:-1], G[1:], tol=tol)
    k = int(np.argmin(seen))
    return {"gap_m": float(seen[k]), "proved_m": float(low.min()), "at": float(k + at[k]), "parts": cell.name(int(what[k])),
            "rows_checked": asked + len(X), "notes": [*notes, *["left out as asked: %s - %s" % p for p in sorted(skip)],
                                                      "the gripper was not compared with the arm and with itself"]}


def arm_free_path(arm: dict, start_rad, goal_rad, *, clearance_m: float = 0.01, floor_z_m=None, things=None, leave_out=(), mounted=(),
                  tool_radius_m: float = 0.005, radius_m=None, step_deg: float = 2.0, max_nodes: int = 4000,
                  max_rows: int = 100_000, max_s: float = 300.0, seed: int = 0) -> dict:
    """Joint values from where the arm stands to a goal, without touching the things around: looked for, and proved if found.

    ``goal_rad`` is ``(n,)`` or several goals ``(K, n)``, for example the answers for several places to grip; the cheapest one that is
    reached is taken. If the straight motion is not free, random positions (``seed``; the same seed gives the same path) are
    joined to a net, the shortest way through it is checked, and what is found is shortened. The other arguments are those of
    ``arm_clearance``.

    ``ok`` True: every gap is at least ``clearance_m`` during the whole motion, also between the rows (``proved_m``; see
    :func:`arm_motion_clearance`); a start that is nearer than that is the one exception, see below. If an end has less than 0.04 mm to spare, this holds to 0.02 mm. ``q_rad`` (M x n) are the rows, at most ``step_deg`` apart, ``corners`` the rows where the
    direction changes, ``goal`` the number of the goal reached; further ``gap_m``, ``at``, ``parts``, ``rows_checked``, ``nodes``, ``notes``, and ``complete``
    / ``left_out`` as for a motion: a pair that could not be compared does not make ``ok`` False.

    Where the arm stands nearer to something than ``clearance_m``, but does not touch it, the first piece may only lead away from it: the
    pairs that are too near never come nearer than at the start (to 0.1 mm) until they have ``clearance_m``, and have it from there on.
    ``start_gap_m`` is the gap at the start, ``clear_from`` (as ``at``) where the last of them is far enough; ``gap_m`` and ``proved_m`` speak of what follows.

    ``ok`` False: ``why`` is ``start`` (touches something, no straight way off it was found, or outside the joint ranges) or ``goal`` (nearer
    than ``clearance_m`` or outside the ranges; ``parts`` and ``gap_m`` say what), or ``not_found``: **no proof that there is none**, try more ``max_nodes``
    or another ``seed``; or ``max_rows`` / ``max_s``: the search was stopped before it was through. ``max_rows`` limits the positions that are asked, so
    the same input still gives the same answer. ``max_s`` (seconds) is only a safety net: if it stops the search the answer depends on the
    speed of the computer. The last look at a path that was found is not cut short, so the call can take a little longer. Goals are taken
    as they are, without other full turns. There is no timing: joint speed and acceleration, and the stop at every corner, are
    left to whoever moves the arm.

    This search is a small check that needs only numpy and scipy, on Windows too. For planning at scale, for timing and for the control
    of a real arm use the planners made for it (MoveIt, OMPL and others).
    """
    arm = _check_arm(arm)
    n, slide, lim = arm["n"], arm["prismatic"], arm["limits"]
    start = _finite("start_rad", start_rad, (n,))
    goals = np.atleast_2d(_finite("goal_rad", goal_rad))
    if goals.ndim != 2 or goals.shape[1] != n or not len(goals):
        raise ValueError("goal_rad must be (%d,) or (K, %d), got %s" % (n, n, np.shape(goal_rad)))
    clear, fine = _positive("clearance_m", clearance_m), math.radians(_positive("step_deg", step_deg))
    for key, v, low in (("max_nodes", max_nodes, 1), ("max_rows", max_rows, 1), ("seed", seed, 0)):
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)) or v < low:
            raise ValueError("%s must be a whole number of at least %d, got %r" % (key, low, v))
    end_s = _positive("max_s", max_s)
    ends = np.concatenate([start[None], goals])
    cell = _cell(arm, ends, floor_z_m, things, leave_out, mounted, tool_radius_m, radius_m)
    if not cell.pairs:
        raise ValueError("arm_free_path: there is nothing to compare")
    G = cell.gaps(ends)
    inside = ((ends >= lim[:, 0] - 1e-9) & (ends <= lim[:, 1] + 1e-9)).all(axis=1)
    spare, eased = G.min(axis=1) - clear, 0.0
    if (inside & (spare >= -1e-9) & (spare < EDGE_M)).any():
        eased = min(GIVE_M, clear / 2)
        clear -= eased
    fine_end = inside & (spare >= -1e-9)
    fine_end[0] = inside[0] and G[0].min() >= clear
    # the search asks for a little more than ``clear``; an end with less to spare than that must not be shut out by it
    tol = min(1e-3, clear / 4)
    if fine_end.any():
        tol = float(np.clip((G[fine_end].min(axis=1).min() - clear) / 3, min(5e-6, tol), tol))
    out = {"ok": False, "why": "not_found", "q_rad": np.full((0, n), np.nan), "corners": np.zeros(0, int), "goal": None,
           "gap_m": math.nan, "proved_m": math.nan, "at": math.nan, "parts": None, "start_gap_m": float(G[0].min()), "clear_from": math.nan,
           "step_deg": math.nan, "complete": False, "left_out": [], "rows_checked": 0, "nodes": 0}
    more = []

    def done(**kw):
        out.update(kw, rows_checked=cell.asked)
        out["notes"] = _said(cell, floor_z_m, things, leave_out) + more
        return out
    off = not fine_end[0] and inside[0] and G[0].min() > 0      # too near at the start, but not touching
    if not (fine_end[0] or off) or not fine_end[1:].any():
        k = 0 if not (fine_end[0] or off) else 1 + int(np.argmax(np.where(inside[1:], G[1:].min(axis=1), -np.inf)))
        return done(why="start" if k == 0 else "goal", gap_m=float(G[k].min()),
                    parts=cell.name(int(G[k].argmin())) if inside[k] else ("outside the joint ranges",))
    scale = np.where(slide, 1.0 / _char_length(arm), 1.0)

    def far(a, b):
        return np.linalg.norm((a - b) * scale, axis=-1)

    def ask(a, b, ga, gb):
        return cell.edges(a, b, ga, gb, need=clear, tol=tol)
    number = np.flatnonzero(fine_end[1:])              # the goals that are free
    X, GX = ends[1:][number], G[1:][number]
    K = len(X)
    cell.limits = (cell.asked + int(max_rows), time.monotonic() + end_s)
    leg = None
    try:
        first, gfirst = start, G[0]
        if off:
            leg = _escape(cell, start, G[0], X, clear, tol, scale, np.random.default_rng([seed, 2]))
            if leg is None:
                more.append("the arm stands too near to something and no straight way off it was found")
                return done(why="start", gap_m=float(G[0].min()), parts=cell.name(int(G[0].argmin())))
            first, gfirst = leg, cell.gaps(leg[None])[0]
        X, GX = np.concatenate([first[None], X]), np.concatenate([gfirst[None], GX])
        direct = ask(np.repeat(X[:1], K, 0), X[1:], np.repeat(GX[:1], K, 0), GX[1:])[0]
        if direct.any():
            k = np.flatnonzero(direct)
            way = [0, 1 + int(k[np.argmin(far(X[0], X[1 + k]))])]
        else:
            way, X, GX = _net(cell, X, GX, K, ask_with=ask, far=far, clear=clear + tol,
                              max_nodes=int(max_nodes), rng=np.random.default_rng(seed), scale=scale, out=out)
            if way is None:
                return done()
    except _Stop as e:
        more.append("the search was stopped by %s before it was through" % e)
        return done(why=str(e))
    goal = int(number[way[-1] - 1])
    P, GP, stopped = _shorten(cell, X[way], GX[way], clear, tol, far, np.random.default_rng([seed, 1]))
    if stopped:
        more.append("the path was not shortened to the end: stopped by %s" % stopped)
    cell.limits = (np.inf, np.inf)
    if leg is not None:
        P = np.concatenate([start[None], P])
        P = P[np.append(True, np.abs(np.diff(P, axis=0)).max(axis=1) > 0)]      # the way off may end at the goal
    rows, corners = [P[:1]], [0]
    for a, b in zip(P[:-1], P[1:]):
        k = max(1, math.ceil(float((np.abs(b - a) * scale).max()) / fine - 1e-9))
        rows.append(a + (b - a) * (np.arange(1, k + 1) / k)[:, None])
        corners.append(corners[-1] + k)
    q = np.concatenate(rows)
    cut = corners[1] if leg is not None else 0

    def look(q, shift):
        r, unseen = _whole(cell, q, tol), cell.unseen
        if r["proved_m"] < clear and len(q) > 1:       # that look allows ``tol`` below the smallest gap; ask for the limit itself
            g = cell.gaps(q)
            r["proved_m"] = float(cell.edges(q[:-1], q[1:], g[:-1], g[1:], need=clear * (1 - 1e-9), tol=tol)[2].min())
        r["at"] += shift
        return r, {c: [x[0] + shift, x[1] + shift] for c, x in unseen.items()}
    r, unseen = look(q[cut:], cut)
    out["clear_from"] = 0.0
    if leg is not None:
        near = np.flatnonzero(G[0] < clear)
        apart = _leave(cell, q[:cut + 1], near, min(tol, 1e-4), clear + min(tol, 1e-4))
        cell.off[near] = True
        r2, unseen2 = look(q[:cut + 1], 0)
        cell.off[near] = False
        out["clear_from"] = max(x["left_at"] for x in apart)
        for c, x in unseen2.items():
            y = unseen.get(c, x)
            unseen[c] = [min(x[0], y[0]), max(x[1], y[1])]
        for x in (r2, *apart):
            if x["gap_m"] < r["gap_m"]:
                r.update({k: x[k] for k in ("gap_m", "at", "parts")})
            r["proved_m"] = min(r["proved_m"], x["proved_m"])
        r["step_deg"] = max(r["step_deg"], r2["step_deg"])
    cell.unseen = unseen
    r.update(_left(cell))
    if r["proved_m"] < clear * (1 - 1e-6):             # never say ok to what was not shown
        more.append("a path was found, but its clearance could not be shown")
        return done()
    out.update(r)
    if eased:
        more.append("an end has less than %g mm to spare: the path is shown for clearance_m less %g mm" % (EDGE_M * 1e3, eased * 1e3))
    return done(ok=True, why="ok", q_rad=q, corners=np.array(corners[1:-1], int), goal=goal)


def _escape(cell, x0, g0, goals, clear, tol, scale, rng):
    """The end of a straight motion that leads away from everything nearer than ``clear`` and keeps ``clear`` to the rest, or None."""
    near = np.flatnonzero(g0 < clear)
    fine, lim = min(tol, 1e-4), cell.arm["limits"]

    def good(x1):
        Q = x0 + np.linspace(0, 1, 33)[:, None] * (x1 - x0)
        g = cell.gaps(Q)
        away = np.logical_or.accumulate(g[:, near] >= clear + fine, axis=0)
        if not np.where(away, g[:, near] >= clear, g[:, near] >= g0[near] - fine).all():
            return False                               # a quick look first
        cell.off[near] = True
        try:
            G = cell.gaps(Q[[0, -1]])
            if G.min() < clear or not cell.edges(Q[:1], Q[-1:], G[:1], G[1:], need=clear, tol=fine)[0][0]:
                return False
        finally:
            cell.off[near] = False
        if cell.move(x0[None], x1[None])[0, near].max() / fine > 150_000:
            return False
        return all(x["left_at"] is not None and not x["pressed_m"] and x["proved_m"] >= clear
                   for x in _leave(cell, np.stack([x0, x1]), near, fine, clear + fine))
    for x in goals[np.argsort(np.linalg.norm((goals - x0) * scale, axis=1), kind="stable")]:
        if good(x):
            return x
    n, h = len(x0), 1e-3
    step = np.eye(n) * h / scale
    slope = (cell.gaps(x0 + step)[:, near] - cell.gaps(x0 - step)[:, near]) / (2 * h)       # joints x pairs
    up = slope @ np.exp(-(g0[near] - g0[near].min()) / max(clear, 1e-6))
    ways = np.concatenate([[up], (goals - x0) * scale, slope.T, up + rng.normal(size=(60, n)) * np.linalg.norm(up) / math.sqrt(n), rng.normal(size=(60, n))])
    size = np.linalg.norm(ways, axis=1, keepdims=True)
    ways = (ways / np.where(size > 0, size, 1.0))[size[:, 0] > 0]
    ways = ways[(ways @ slope).min(axis=1) > -1e-6]    # not towards any of them
    for length in (.02, .05, .1, .2, .4, .8):
        E = np.clip(x0 + length * ways / scale, lim[:, 0], lim[:, 1])
        if not len(E):
            return None
        for x in E[cell.gaps(E).min(axis=1) >= clear + 3 * tol][:12]:
            if good(x):
                return x
    return None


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
            for e, ok in zip(new, r[0].tolist()):
                known[e] = ok
                alive[row[e]] &= ok
        if size >= max_nodes:
            return None, X, GX
        size = min(2 * size, max_nodes)


def _shorten(cell, P, GP, clear, tol, far, rng, rounds=40, tries=24):
    """Cut corners at random: two places on the way are joined straight where that is free. Also: what stopped it, or None."""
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
        try:
            G = cell.gaps(Y[go].reshape(-1, P.shape[1])).reshape(len(go), 2, -1)
            ok = cell.edges(Y[go, 0], Y[go, 1], G[:, 0], G[:, 1], need=clear, tol=tol)
        except _Stop as e:
            return P, GP, str(e)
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
    return P, GP, None
