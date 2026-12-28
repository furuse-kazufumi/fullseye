# -*- coding: utf-8 -*-
"""armreach — which of many wanted poses can a robot arm take up, how well, and why not the others.

:func:`arm_reach` takes a list of tip poses (places to grip, to look from, to press) and gives one table: reachable or the
reason, nearness to a singular position, room to the ends of the joint ranges, gaps. Conditions are written as in
``object_select``. The arm comes from :mod:`armkin`, the gaps from :mod:`armpath`.

Calculation only; nothing here moves a robot. Before a real arm moves, collisions (with everything in the cell), payload,
acceleration and the safety functions have to be checked separately.

The names in this module are provisional (:data:`PROVISIONAL`).
"""
from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np

import selectcond
from armkin import (_char_length, _check_arm, _check_poses, _finite, _forward, _jacobian, _nearest_turns, _rank,
                    _structure, _task_rows, arm_ik, arm_ik_numeric, arm_ik_pen)
from armcell import _check_things, _units
from armpath import _by_label, _gap_rows

__all__ = ["arm_reach"]
PROVISIONAL = tuple(__all__)

_RANKED = ("top", "bottom", "nearest", "like", "outlier")   # these speak of other rows, that is of other poses
_WORDS = {"unreachable": "further away than the arm reaches, or nearer than it can fold",
          "singular": "only at a singular position",
          "not_found": "the search found no answer (no proof that there is none)"}


def _answers(arm, T, task, rolls, near):
    """(pose number, joint values) of every answer, one word per pose, and the joints in the way."""
    if "why" in _structure(arm):
        r = [arm_ik_numeric(arm, t, task=task, start_rad=near) for t in T]    # each for itself: the order does not matter
        k = np.flatnonzero([x["ok"] for x in r])
        return k, np.array([x["q_rad"] for x in r])[k], np.array([x["why"] for x in r], object), {}
    which: dict = {}
    if task == "pose":
        r = arm_ik(arm, T)
        cand, why = r["q_rad"], r["why"].astype(object)
        for i in np.flatnonzero(why == "limit"):       # which joints stand in the way
            which[int(i)] = [int(j) for j in np.flatnonzero(r["limit_joints"][i].any(axis=0))]
        again = r["try_search"] & (why != "ok")
        if near is not None:
            cand = _nearest_turns(arm, cand, near)
    else:
        r = arm_ik_pen(arm, T[:, :3, 3], T[:, :3, 2], rolls=rolls, near_rad=near)
        cand, why = r["candidates_rad"], r["why"].astype(object)
        again = (why != "ok") & (r["try_search"] | (why == "limit"))   # between the turns that were tried there may be one that fits
    pose, branch = np.nonzero(~np.isnan(cand[:, :, 0]))
    q = cand[pose, branch]
    # at a singular position the closed form gives nothing; the search does, and ``smallest`` tells
    for i in np.flatnonzero(again):
        r = arm_ik_numeric(arm, T[i], task=task, start_rad=near)
        if r["ok"]:
            pose, why[i] = np.append(pose, i), "ok"
            q = np.concatenate([q, r["q_rad"][None]])
    order = np.argsort(pose, kind="stable")
    return pose[order], q[order], why, which


def _measure(arm, q, task, near, gaps):
    """The columns of the table for joint values that reach their pose, their units, and the parts that
    go through the floor always."""
    slide, lim = arm["prismatic"], arm["limits"]
    axes, _, tip = _forward(arm, q)
    J = _task_rows(_jacobian(axes, tip, slide), tip, tip, task, _char_length(arm))[1]
    cols = {"smallest": np.linalg.svd(J, compute_uv=False)[:, max(_rank(arm, task), 1) - 1]}
    units = {"smallest": ""}
    room = np.minimum(q - lim[:, 0], lim[:, 1] - q)
    names = np.array([str(x) for x in arm["joint_names"]], object)
    for sel, name, unit, scale in ((~slide, "deg", "deg", 180 / math.pi), (slide, "m", "m", 1.0)):
        if not sel.any():
            continue
        cols["margin_" + name] = room[:, sel].min(axis=1) * scale
        cols["margin_joint" if name == "deg" else "margin_slide"] = names[sel][np.argmin(room[:, sel], axis=1)]
        units["margin_" + name] = unit
        if near is not None:
            cols["move_" + name], units["move_" + name] = np.abs(q - near)[:, sel].max(axis=1) * scale, unit
    if gaps is None:
        return cols, units, []
    rows, info, cut = gaps(q)
    rows = _by_label(rows, info["names"])
    stuck = [p for v, p in rows["floor"] if np.ptp(v) < 1e-9 and v[0] < 0]
    every, parts = [], []
    for key, found in rows.items():
        if not found:
            continue
        G = np.stack([v for v, _ in found])
        some = ~np.isnan(G).all(axis=0)
        k = np.argmin(np.where(np.isnan(G), np.inf, G), axis=0)
        g = np.where(some, G[k, np.arange(len(q))], np.nan)
        cols[key + "_m"], units[key + "_m"] = g, "m"
        every.append(g)
        said = [("%s - %s" % p if isinstance(p, tuple) else "%s - %s" % (p, key)) for _, p in found]
        parts.append(np.array(said, object)[k])
    if every:
        G = np.stack(every)
        k = np.argmin(np.where(np.isnan(G), np.inf, G), axis=0)
        cols["gap_m"], units["gap_m"] = G[k, np.arange(len(q))], "m"
        cols["gap_between"] = np.stack(parts)[k, np.arange(len(q))]
        cols["gap_between"][np.isnan(cols["gap_m"])] = None
    cols["gap_complete"] = ~cut
    return cols, units, stuck


def _steps(where):
    """The condition in two halves: what is asked of every answer, and what is asked of the poses."""
    if where is None:
        return None, None, None
    cond = selectcond.condition(where)

    def ranks(node):
        if node[0] in ("and", "or", "then"):
            return any(ranks(c) for c in node[1])
        return ranks(node[1]) if node[0] == "not" else node[0] in _RANKED
    parts = list(cond._node[1]) if cond._node[0] == "then" else [cond._node]
    k = next((i for i, p in enumerate(parts) if ranks(p)), len(parts))

    def join(p):
        return None if not p else selectcond.Condition(("then", tuple(p)) if len(p) > 1 else p[0])
    return cond, join(parts[:k]), join(parts[k:])


def _own(v) -> np.ndarray:
    """A column of the user as an array. Whole numbers stay whole: NumPy makes floats of them where one value is missing or they
    fit no integer type together, and two neighbours above 2**53 are then the same."""
    if isinstance(v, np.ma.MaskedArray):
        v = v.tolist()                                 # None where it is masked
    a = np.asarray(v)
    if not isinstance(v, np.ndarray) and a.dtype.kind == "f" and a.ndim == 1:
        v = list(v)
        if any(isinstance(x, (int, np.integer)) and abs(int(x)) > 2 ** 53 for x in v):
            a = np.empty(len(v), object)
            a[:] = v
    return a


def _missing(v) -> np.ndarray:
    """Where a column of objects has None or nan."""
    return np.array([x is None or x != x for x in v], bool)


def _is_number(v) -> bool:
    if v.dtype.kind != "O":
        return v.dtype.kind in "biuf"
    real = v[~_missing(v)]
    return bool(len(real)) and all(isinstance(x, (int, float, np.integer, np.floating, np.bool_)) for x in real)


def _column(v, gone=None):
    """A column for a condition, without the rows ``gone``. Whole numbers stay whole, also with gaps."""
    v = np.asarray(v)
    if v.dtype.kind == "O":
        miss = _missing(v)
        real = v[~miss]
        if len(real) and all(isinstance(x, (int, np.integer)) and not isinstance(x, bool) for x in real):
            for kind, lo, hi in ((np.int64, -2 ** 63, 2 ** 63), (np.uint64, 0, 2 ** 64)):
                if all(lo <= int(x) < hi for x in real):
                    v = np.ma.MaskedArray(np.array([0 if m else int(x) for x, m in zip(v, miss)], kind), miss)
                    break
    if gone is None:
        return v
    if v.dtype.kind in "biu":
        return np.ma.MaskedArray(np.ma.getdata(v), np.ma.getmaskarray(v) | gone)
    v = np.asarray(v, object).copy()
    v[gone] = None
    return v


def _sort_key(name, cols, n):
    """Numbers to sort by, small = good, missing last. Anything but floats is put in order exactly and counted from there."""
    if name is None:
        return np.zeros(n)
    down = name.startswith("-")
    v = np.asarray(cols[name.lstrip("-")])
    if v.dtype.kind == "O":
        miss = _missing(v)
        plain = [x.item() if isinstance(x, np.generic) else x for x in v]
        at = {x: i for i, x in enumerate(sorted({x for x, m in zip(plain, miss) if not m}))}      # Python compares 2**60 and 1.5 exactly
        v = np.array([math.nan if m else at[x] for x, m in zip(plain, miss)], float)
    elif v.dtype.kind != "f":
        v = np.unique(v, return_inverse=True)[1].reshape(-1).astype(float)
    return np.where(np.isnan(v), np.inf, -v if down else v)


def _sort_keys(name, cols, n):
    """The same for ``lexsort``, with a second key that puts a missing value after an infinite one."""
    v = np.zeros(n) if name is None else np.asarray(cols[name.lstrip("-")])
    return _sort_key(name, cols, n), _missing(v) if v.dtype.kind == "O" else v != v


def arm_reach(arm: dict, tip_pose, where=None, *, task: str = "pose", sort: str = "-smallest", values=None, start_rad=None,
              rolls: int = 12, floor_z_m=None, sheet_pose=None, sheet_size_m=None, tool_radius_m: float = 0.005,
              radius_m=None, mounted=(), things=None, leave_out=(), reasons: int = 100) -> dict:
    """Which of many poses can the arm take up, how well, and why not the others: one table, a condition, the best first.

    Parameters
    ----------
    arm : dict
        From ``arm_preset``, ``arm_from_urdf`` or ``arm_from_dh``, with the tool (``arm_with_tool``).
    tip_pose : (N, 4, 4) or (4, 4)
        Wanted poses of the tip, as seen from the frame in which the base of the arm is given, z pointing out of the tool.
        ``grasp_pose`` has its approach along x and the jaws along y; ``grasp_pose(g)[:, [1, 2, 0, 3]]`` is the same with the
        approach along z and the jaws along x.
    where : str or mapping, optional
        Condition over the columns, in the language of ``object_select``: ``"smallest > 0.05 and margin_deg > 10 and gap_m > 0.02"``,
        ``"gap_m > 0.02 then top(score, 5)"``. Without it every reachable pose is kept, also one whose gap is negative.
    task : str
        ``"pose"``, or ``"axis"``: turning about z of the tip is free (a suction cup, a pen); ``rolls`` turns are tried.
    sort : str
        The column to sort by, ``"-"`` in front = large first. It decides the order and which answer of a pose is shown.
    values : mapping, optional
        Columns of your own, one value per pose, such as ``{"score": [...]}``; for ``where`` and ``sort``.
    start_rad : (n,), optional
        Where the arm stands. Every answer is then given with the full turns nearest to it, and ``move_deg`` is the largest
        turn of a joint to get there.
    floor_z_m, sheet_pose, sheet_size_m, tool_radius_m, radius_m, mounted, things, leave_out
        As in ``arm_clearance``. Without a ``body`` in the arm and without ``radius_m`` no gap is computed and ``notes`` says so.
    reasons : int
        For so many of the dropped poses the reason is put into words.

    Returns
    -------
    dict
        ``found``, ``poses`` (numbers of the kept poses, best first), ``best`` (the first, or None), ``q_rad`` (N x n, nan where
        there is no answer) and ``table``, both with one row per wanted pose in the order given, so that ``q_rad[best]`` belongs to
        ``tip_pose[best]``. Further ``dropped``, ``undecided`` (dropped as a value was missing), ``reasons`` (number to words),
        ``units``, ``condition`` and ``notes``: what was **not** looked at.

        Columns: ``reachable``, ``why`` (``ok``, ``unreachable``, ``limit``, ``singular``, ``not_found``), ``answers`` (how many),
        ``smallest`` (smallest singular value of the task, 0 = singular), ``margin_deg`` and ``margin_joint`` (room to the nearest
        end of a joint range, and of which joint), ``move_deg``; ``floor_m``, ``sheet_m``, ``self_m``, ``things_m``, their least ``gap_m`` (negative =
        goes through), ``gap_between`` (which parts) and ``gap_complete`` (False: a pair of parts could not be compared). Sliding
        joints have ``margin_m``, ``margin_slide`` and ``move_m``.

    Notes
    -----
    A pose without an answer is never kept. A pose often has several answers (elbow up or down). The condition is asked of **every** answer, and a pose stays if one
    of them satisfies it; shown is the best of those by ``sort``, with answers that go through something behind all others.
    From the first step on (``then``) that compares rows with each other (``top``, ``bottom``, ``nearest``, ``like``, ``outlier``) the
    condition is asked of the poses, each with the answer chosen so far.

    A pose at a singular position counts as reachable, with ``smallest`` near 0; such answers are searched for only where there is
    no other. An arm without a closed form gets one answer
    per pose from a search, and ``not_found`` is then no proof. The way to the pose is not looked at, only the pose itself, and
    only the parts named above: nothing else in the cell. Not for any decision about the safety of people.

    Examples
    --------
    >>> import numpy as np
    >>> import fullseye as fs
    >>> T = np.tile(np.diag([1.0, -1.0, -1.0, 1.0]), (3, 1, 1))      # straight down
    >>> T[:, :3, 3] = [[0.4, 0.2, 0.1], [0.5, 0.0, 0.2], [1.5, 0.0, 0.2]]
    >>> r = fs.ledger.arm_reach(fs.ledger.arm_preset("ur5e"), T, "margin_deg > 20", sort="-gap_m")
    >>> sorted(r["poses"].tolist()), r["reasons"][2].split(":")[0]
    ([0, 1], 'unreachable')
    """
    op = "arm_reach"
    arm = _check_arm(arm)
    T = _check_poses("tip_pose", tip_pose)[0]
    N, n = len(T), arm["n"]
    if task not in ("pose", "axis"):
        raise ValueError("%s: task must be 'pose' or 'axis', got %r" % (op, task))
    for key, v, low in (("rolls", rolls, 1), ("reasons", reasons, 0)):
        if isinstance(v, bool) or not isinstance(v, (int, np.integer)) or v < low:
            raise ValueError("%s: %s must be a whole number of at least %d, got %r" % (op, key, low, v))
    near = None if start_rad is None else _finite("start_rad", start_rad, (n,))
    cond, first, later = _steps(where)
    own = {}
    if values is not None and not isinstance(values, Mapping):
        raise ValueError("%s: values must be a mapping name -> one value per pose, got %s" % (op, type(values).__name__))
    for k, v in (values or {}).items():
        a = _own(v)
        if not isinstance(k, str) or a.shape != (N,):
            raise ValueError("%s: values[%r] must hold one value per pose (%d), got shape %s" % (op, k, N, a.shape))
        own[k] = a
    body = bool(arm.get("body")) or radius_m is not None
    if not body and (things is not None or floor_z_m is not None or sheet_pose is not None or sheet_size_m is not None):
        raise ValueError("%s: this arm has no body; give radius_m, the thickness of its links, for the gaps" % op)

    if things is not None:
        things = _check_things(things)[0]              # once, not for every call

    def gaps(q):
        return _gap_rows(arm, q, floor_z_m, sheet_pose, sheet_size_m, tool_radius_m, radius_m, mounted, things, leave_out)
    pose, q, why, which = _answers(arm, T, task, int(rolls), near)
    # with no answer at all the columns are still needed, for their names; one row that is thrown away
    empty = not len(pose)
    if empty:
        pose, q = np.zeros(1, int), np.clip(np.zeros((1, n)), arm["limits"][:, 0], arm["limits"][:, 1])
    cols, units, stuck = _measure(arm, q, task, near, gaps if body else None)
    if empty:
        pose, q, cols = pose[:0], q[:0], {k: v[:0] for k, v in cols.items()}
    clash = sorted(set(own) & (set(cols) | {"pose", "reachable", "why", "answers"}))
    if clash:
        raise ValueError("%s: values has the names %s, which the table uses itself" % (op, clash))
    count = np.bincount(pose, minlength=N)
    wide = {"pose": pose, "reachable": np.ones(len(pose), bool), "why": np.full(len(pose), "ok", object),
            "answers": count[pose], **cols, **{k: v[pose] for k, v in own.items()}}
    numeric = [k for k, v in wide.items() if _is_number(np.asarray(v))]
    if not isinstance(sort, str) or sort.lstrip("-") not in numeric or sort.startswith("--"):
        raise ValueError("%s: sort must be one of the columns %s, with '-' in front for large first, got %r" % (op, ", ".join(numeric), sort))
    if cond is not None:
        selectcond._check_names(cond.names, wide.keys())

    # one answer per pose: those that satisfy the condition first, then those that go through nothing, then by ``sort``
    m = len(pose)
    fits, open_, sel = np.ones(m, bool), np.zeros(m, bool), None
    if first is not None and m:
        sel = selectcond.select_rows({k: _column(v) if k in own else v for k, v in wide.items()}, first)
        fits = sel.keep
        open_[sel.missing] = True
    through = np.nan_to_num(cols["gap_m"], nan=0.0) < 0 if "gap_m" in cols else np.zeros(m, bool)
    order = np.lexsort((np.arange(m), *_sort_keys(sort, wide, m), through, ~fits, pose))
    head = order[np.unique(pose[order], return_index=True)[1]]
    row = np.full(N, -1)
    row[pose[head]] = head
    has = row >= 0

    table = {"pose": np.arange(N), "reachable": has, "why": why, "answers": count}
    for k, v in cols.items():
        kind = np.asarray(v).dtype.kind
        full = np.full(N, np.nan) if kind == "f" else np.full(N, None, object)
        full[has] = v[row[has]]
        table[k] = full
    table.update(own)
    out_q = np.full((N, n), np.nan)
    out_q[has] = q[row[has]]
    words: dict = {}
    keep = has.copy()
    keep[has] = fits[row[has]]
    undecided = np.zeros(N, bool)
    undecided[has] = open_[row[has]] & ~fits[row[has]]
    notes = list(sel.notes) if sel is not None else []
    gone = np.flatnonzero(~keep)[:reasons]
    if sel is not None:
        some = gone[has[gone]]
        for i, text in zip(some.tolist(), sel.reasons(row[some])):
            words[i] = text if count[i] == 1 else "none of %d answers; the best: %s" % (count[i], text)
    names = [str(x) for x in arm["joint_names"]]
    for i in gone[~has[gone]].tolist():
        if why[i] == "limit":
            j = which.get(i)
            words[i] = "limit: reached only with a joint outside its range" + (" (%s)" % ", ".join(names[k] for k in j) if j else "")
        else:
            words[i] = "%s: %s" % (why[i], _WORDS.get(why[i], ""))
    if later is not None and keep.any():
        # all poses stay in the table, so that like(7, ...) means pose 7; those dropped so far have no values to rank
        view = {k: _column(v, ~keep) for k, v in table.items() if k in later.names}
        sel = selectcond.select_rows(view, later)
        lost = np.flatnonzero(keep & ~sel.keep)
        for i, text in zip(lost.tolist(), sel.reasons(lost)):
            if len(words) < reasons:
                words[i] = text
        undecided |= keep & np.isin(np.arange(N), sel.missing)
        keep &= sel.keep
        notes += sel.notes
    # best first
    through = np.zeros(N, bool)
    if "gap_m" in table:
        through = np.nan_to_num(table["gap_m"], nan=0.0) < 0
    kept = np.lexsort((np.arange(N), *_sort_keys(sort, table, N), through))
    kept = kept[keep[kept]]

    if things is None:
        notes.append("no other things in the cell were given (things)")
    else:
        notes += things.notes + _units(arm, things) + ["left out as asked: %s - %s" % tuple(p) for p in leave_out]
    if not arm.get("attached"):
        notes.append("what the arm holds was not looked at; if it holds something, say so with arm_attach")
    if not body:
        notes.append("gaps were not looked at: the arm has no body; give radius_m")
    else:
        if floor_z_m is None and not any(x["kind"] == "plane" and abs(x["pose"][2, 2]) > .7 for x in (things or {}).values()):
            notes.append("no floor was given (floor_z_m)")
        cut = has & (table["gap_complete"] == False)                    # noqa: E712 (an object column)
        if cut.any():
            notes.append("in %d poses not every pair of parts of the arm could be compared (gap_complete)" % cut.sum())
        if stuck and m > 1:
            notes.append("%s: through the floor in every answer; what stands there has to be named in mounted" % ", ".join(stuck))
        if through[kept].any():
            notes.append("%d of the kept poses go through something (gap_m < 0)" % through[kept].sum())
    if "why" in _structure(arm):
        notes.append("this arm has no closed form: one answer per pose from a search, and not_found is no proof")
    if undecided.any():
        notes.append("%d poses are dropped because a value is missing (see undecided)" % undecided.sum())
    dropped = np.flatnonzero(~keep)
    if len(dropped) > len(words):
        notes.append("reasons for %d of the %d dropped poses; reasons=%d gives all" % (len(words), len(dropped), len(dropped)))
    return {"found": bool(len(kept)), "poses": kept, "best": int(kept[0]) if len(kept) else None, "q_rad": out_q, "table": table,
            "dropped": dropped, "undecided": np.flatnonzero(undecided), "reasons": dict(sorted(words.items())), "units": units,
            "condition": None if cond is None else str(cond), "notes": notes}
