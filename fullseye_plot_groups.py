# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Charts that compare groups, for :mod:`fullseye_plot`: box plot, means with error bars, Pareto chart. Numbers first, below them the drawing. No Qt.

Every value keeps its row: ``of`` says to which group (box, bar) a row belongs, and the rows that are drawn one by one are in ``shown``.
"""
from __future__ import annotations

import math

import numpy as np

MAX_GROUPS = 200
SHOW_ALL = 20                                                    # up to so many values in a group are all drawn beside the mean
FEW = 5                                                          # fewer values than this make no box: they are drawn themselves
ERRORS = ("ci95", "sd", "sem")


# --------------------------------------------------------------------------- #
# what was given
# --------------------------------------------------------------------------- #
def _labels(column, what):
    """``(number of the group of each row (-1: missing), names)`` in the order of their first appearance."""
    names, of = {}, []
    for one in column.tolist() if isinstance(column, np.ndarray) else list(column):
        text = "" if one is None or isinstance(one, float) and math.isnan(one) else str(one)         # as it is: a name made shorter could join two groups
        of.append(names.setdefault(text, len(names)) if text.strip() else -1)
    if not names:
        raise ValueError("plot: %s names no group" % what)
    return np.array(of, np.int64), list(names)


def _as_written(column):
    """The cells of a column of a file as text: "1", "1.0" and "+1" are three names."""
    return getattr(column, "texts", None) or column


def given(data, value, by, names, kind):
    """``(values, group of each row, names of the groups, title of the column)``"""
    from fullseye_plot import _columns, _numbers
    table = _columns(data)
    pareto = kind == "pareto"
    if pareto and isinstance(data, dict) and data and by is None and value is None and all(np.ndim(v) == 0 for v in data.values()):
        of, found = _labels(list(data), "the table")             # {"scratch": 12, "dent": 5}
        return _numbers(list(data.values())), of, found, ""
    if table is not None and by is None and value is None:
        if pareto:
            raise ValueError("plot: say which column names the category with by=; the table has %s" % ", ".join(table))
        try:                                                     # one column for each group
            parts = [np.atleast_1d(_numbers(c, "column %r" % k)) for k, c in table.items()]
        except ValueError as exc:
            raise ValueError("%s (for a table with one column of values and one of groups pass value= and by=)" % exc) from None
        known = [k if k.strip() else str(i) for i, k in enumerate(table, 1)]
        return np.concatenate([p.ravel() for p in parts]), np.repeat(np.arange(len(parts)), [p.size for p in parts]), known, ""
    title = ""
    if table is not None:
        for key in (value, by) if not pareto or value is not None else (by,):
            if not isinstance(key, str) or key not in table:
                raise ValueError("plot: value= and by= name columns of the table; it has %s, not %r" % (", ".join(table), key))
        of, found = _labels(_as_written(table[by]), "column %r" % by)
        if value is None:
            return np.ones(of.size), of, found, ""
        return _numbers(table[value], "column %r" % value), of, found, str(value)
    if value is not None or isinstance(by, str):
        raise ValueError("plot: value= and by= name columns, but there is no table")
    if pareto and by is None and names is None:                  # a list with one category for each case
        words = np.asarray(data, dtype=object)
        if words.ndim != 1 or not words.size or not all(v is None or isinstance(v, str) or v != v for v in words.tolist()):
            raise ValueError("plot: pareto takes one category per case (words), {category: number}, or numbers with by=")
        of, found = _labels(words, "the list")
        return np.ones(of.size), of, found, ""
    values = _numbers(data) if not isinstance(data, (list, tuple)) or not data or np.ndim(data[0]) == 0 else None
    if values is None:                                           # a list of groups, which may have different lengths
        parts = [_numbers(one, "group %d" % i) for i, one in enumerate(data, 1)]
        if any(p.ndim != 1 for p in parts):
            raise ValueError("plot: a group is a row of numbers")
        values, of = np.concatenate(parts), np.repeat(np.arange(len(parts)), [p.size for p in parts])
        count = len(parts)
    elif values.ndim == 2:
        if min(values.shape) > 50:
            raise ValueError("plot: %d x %d numbers look like a picture; show it with fullseye.show(x)" % values.shape)
        count, of, values = len(values), np.repeat(np.arange(len(values)), values.shape[1]), values.ravel()
    elif values.ndim == 1 and (by is not None or pareto):
        of, found = _labels(names if by is None else by, "names" if by is None else "by")
        if of.size != values.size:
            raise ValueError("plot: %d names of groups for %d values" % (of.size, values.size))
        return values, of, found, ""
    elif values.ndim == 1:
        count, of = 1, np.zeros(values.size, np.int64)
    else:
        raise ValueError("plot: expected groups x values, got %d dimensions" % values.ndim)
    if by is not None:
        raise ValueError("plot: by= goes with a plain row of values; here every row is a group already, name them with names=")
    if names is None:
        names = [str(i + 1) for i in range(count)]
    elif isinstance(names, str) or len(names) != count or len({str(n) for n in names}) != count:
        raise ValueError("plot: names= has to be one different name for each of the %d groups" % count)
    return values, of, [str(n) if str(n).strip() else str(i + 1) for i, n in enumerate(names)], ""


# --------------------------------------------------------------------------- #
# the numbers
# --------------------------------------------------------------------------- #
def make(values, of, names, o, fig):
    """Fill *fig* for the kinds of this module."""
    from fullseye_plot import _some
    if len(names) > (MAX_GROUPS if fig["kind"] != "pareto" else 5000):
        raise ValueError("plot: %d groups are too many for one chart (at most %d)" % (len(names), MAX_GROUPS))
    drawn = [" ".join(n.split()) for n in names]
    if len(set(drawn)) != len(drawn):
        fig["notes"].append(("names differ only in their spaces: %s", ", ".join(sorted({d for d in drawn if drawn.count(d) > 1})[:4])))
    if (of < 0).any():
        fig["notes"].append(("without a group: %s", _some(np.nonzero(of < 0)[0] + 1)))
    of = np.where(np.isnan(values), -1, of)                      # a missing value belongs to no box
    fig.update(names=names, x="group", count=len(names), of=of, group_names=names)
    {"box": _box, "errorbar": _errorbar, "pareto": _pareto}[fig["kind"]](values, of, names, o, fig)


def _parts(values, of, count):
    order = np.argsort(of, kind="stable")
    ends = np.searchsorted(of[order], np.arange(count + 1))
    return [order[a:b] for a, b in zip(ends[:-1], ends[1:])]


def _box(values, of, names, o, fig):
    count = len(names)
    n, low, q1, middle, q3, high, mean = (np.full(count, np.nan) for _ in range(7))
    n = np.zeros(count, np.int64)
    shown, far = [], []
    for g, rows in enumerate(_parts(values, of, count)):
        x, n[g] = values[rows], rows.size
        if not rows.size:
            continue
        mean[g], (q1[g], middle[g], q3[g]) = x.mean(), np.percentile(x, (25, 50, 75))
        if rows.size < FEW:
            shown.append(rows)
            low[g], high[g] = x.min(), x.max()
            continue
        reach = 1.5 * (q3[g] - q1[g])
        inside = (x >= q1[g] - reach) & (x <= q3[g] + reach)
        low[g], high[g] = x[inside].min(), x[inside].max()       # values that were measured; they may lie inside the box
        far.append(rows[~inside])
    far = np.sort(np.concatenate(far)) if far else np.zeros(0, np.int64)
    levels = [{"role": role, "name": name, "at": at} for role, name, at in
              (("upper", "USL", o["usl"]), ("centre", "T", o["target"]), ("lower", "LSL", o["lsl"])) if at is not None]
    with np.errstate(invalid="ignore"):
        above = values > (np.inf if o["usl"] is None else o["usl"])
        below = values < (-np.inf if o["lsl"] is None else o["lsl"])
    shown = np.unique(np.concatenate([far, *shown, np.nonzero((above | below) & (of >= 0))[0]]))
    drawn_low, drawn_high = np.where(n >= FEW, np.fmin(low, q1), low), np.where(n >= FEW, np.fmax(high, q3), high)     # no whisker inside the box
    mark = {"shape": "box", "name": "value", "of": of, "y": middle, "low": drawn_low, "q1": q1, "q3": q3, "high": drawn_high, "mean": mean, "n": n,
            "boxed": n >= FEW, "shown": shown, "bad": above | below, "reach": np.concatenate([drawn_low, drawn_high, values[shown]])}
    fig["panels"] = [{"name": "value", "marks": [mark], "levels": levels, "share": 1.0, "zero": False}]
    fig["table"].update({"n": n, "whisker_low": low, "q1": q1, "median": middle, "q3": q3, "whisker_high": high, "mean": mean,
                         "far": np.bincount(of[far], minlength=count), "outside": np.bincount(of[(above | below) & (of >= 0)], minlength=count)})
    is_far = np.isin(np.arange(values.size), far)
    fig["outside"] = [{"row": int(r), "number": int(r) + 1, "panel": "value", "group": names[of[r]],
                       "reasons": ["above USL"] * bool(above[r]) + ["below LSL"] * bool(below[r]) + ["far from the box"] * bool(is_far[r])}
                      for r in np.nonzero((is_far | above | below) & (of >= 0))[0]]
    _facts(fig, n)
    if (n[n > 0] < FEW).any():
        fig["notes"].append(("no box for few values: %s", str(FEW)))
    if far.size:
        from fullseye_plot import _some
        fig["notes"].append(("far from the box: %s", _some(far + 1)))
    from fullseye_plot import _close_calls
    _close_calls(np.where(of >= 0, values, np.nan), [(n, o[k], s) for n, k, s in (("LSL", "lsl", -1), ("USL", "usl", 1)) if o[k] is not None], fig)
    fig["how"] = "how box"


def _facts(fig, n):
    fig["facts"] += [("n", int(n.sum())), ("groups", int(n.size))]
    if (n == 0).any():
        fig["notes"].append(("empty groups: %s", ", ".join(" ".join(fig["names"][i].split()) for i in np.nonzero(n == 0)[0][:12])))


def _errorbar(values, of, names, o, fig):
    from scipy.special import stdtrit
    from spc import _mean_std
    kind = o["error"] or "ci95"
    if kind not in ERRORS:
        raise ValueError("plot: error is %s, got %r" % (", ".join(ERRORS), kind))
    parts, count = _parts(values, of, len(names)), len(names)
    n = np.array([p.size for p in parts])
    both = [_mean_std(values[p])[:2] if p.size else (np.nan, np.nan) for p in parts]
    mean, sd = np.array([b[0] for b in both]), np.array([b[1] for b in both])
    with np.errstate(divide="ignore", invalid="ignore"):
        half = {"sd": sd, "sem": sd / np.sqrt(n), "ci95": stdtrit(np.maximum(n - 1, 1), 0.975) * sd / np.sqrt(n)}[kind]
    shown = np.sort(np.concatenate([p for p in parts if p.size <= SHOW_ALL] or [np.zeros(0, np.int64)])).astype(np.int64)
    levels = [] if o["target"] is None else [{"role": "centre", "name": "T", "at": o["target"]}]
    low, high = np.where(np.isnan(half), mean, mean - half), np.where(np.isnan(half), mean, mean + half)
    mark = {"shape": "error", "name": "mean", "of": of, "y": mean, "low": low, "high": high, "half": half, "n": n, "shown": shown,
            "bad": np.zeros(values.size, bool), "reach": np.concatenate([low, high, values[shown]])}
    fig["panels"] = [{"name": "mean", "marks": [mark], "levels": levels, "share": 1.0, "zero": False}]
    fig["table"].update({"n": n, "mean": mean, "sd": sd, "error": half, "low": np.where(np.isnan(half), np.nan, low), "high": np.where(np.isnan(half), np.nan, high)})
    fig["outside"] = []
    _facts(fig, n)
    if (n == 1).any():
        fig["notes"].append(("no error bar for one value",))
    if o["lsl"] is not None or o["usl"] is not None:
        fig["notes"].append(("limits of the specification are not drawn here",))
    if (n > SHOW_ALL).any():
        fig["notes"].append(("values of large groups are not drawn: %s", str(SHOW_ALL)))
    if shown.size:
        fig["notes"].append(("small dots are the values",))
    fig["how"] = "how " + kind


def _percent(part, total):
    return 100 * part / total if total < 1e300 else part / total * 100


def _pareto(values, of, names, o, fig):
    if (values[of >= 0] < 0).any():
        raise ValueError("plot: pareto adds the numbers up, so none may be negative (row %d)" % int(np.nonzero((values < 0) & (of >= 0))[0][0]))
    with np.errstate(over="ignore"):
        sums = np.bincount(of[of >= 0], values[of >= 0], minlength=len(names))
        total = float(sums.sum())
    if not math.isfinite(total):
        raise ValueError("plot: the sum of these numbers is larger than a double can hold")
    if total <= 0:
        raise ValueError("plot: pareto has nothing to show, the sum is 0")
    order = np.argsort(-sums, kind="stable")
    most = 12 if o["most"] is None else o["most"]
    if isinstance(most, bool) or not isinstance(most, (int, np.integer)) or not 1 <= most <= 100:
        raise ValueError("plot: most is how many categories get a bar of their own, 1 to 100, got %r" % (most,))
    rest = order[most:] if len(order) > most + 1 else order[:0]
    head = order[:len(order) - rest.size]
    place = np.full(len(names) + 1, -1)
    place[head], place[rest] = np.arange(head.size), head.size
    y = np.r_[sums[head], [sums[rest].sum()] if rest.size else []]
    shown = [names[i] for i in head] + (["…"] if rest.size else [])
    cases = np.bincount(of[of >= 0], minlength=len(names))
    whole = bool(np.all(y == np.round(y)))
    share = _percent(np.cumsum(y), total)
    bars = {"shape": "pareto", "name": "count", "of": place[of], "y": y, "total": total, "share": share, "rest": bool(rest.size), "whole": whole}
    fig.update(names=shown, x="category", count=y.size)
    fig["panels"] = [{"name": "count" if whole else "sum", "marks": [bars], "levels": [], "share": 1.0, "zero": True, "range": (0.0, total * 1.03)}]
    fig["table"].update({"sum": y.astype(np.int64) if whole and y.max() < 2.0 ** 63 else y, "cases": np.r_[cases[head], [cases[rest].sum()] if rest.size else []].astype(np.int64),
                         "percent": _percent(y, total), "cumulative_percent": share})
    fig["facts"] += [("total", int(total) if whole else total), ("categories", int(len(names))), ("categories for 80 %", int(np.searchsorted(_percent(np.cumsum(sums[order]), total), 80 - 1e-9) + 1))]
    fig["outside"] = []
    if rest.size:
        fig["notes"].append(("others: %s", str(rest.size)))
    if total < 30 and whole and np.all(values[of >= 0] == 1):
        fig["notes"].append(("few cases: %s", str(int(total))))
    fig["how"] = "how pareto"


# --------------------------------------------------------------------------- #
# the drawing
# --------------------------------------------------------------------------- #
def slot(place):
    """Pixels from one group to the next."""
    return place["box"][2] / (place["x"][1] - place["x"][0])


def spots(view, place, mark, em, rows=None):
    """``(rows, x, y)`` of single values. Values that would cover each other stand side by side; beside a mean they stand to its right."""
    shown = mark["shown"] if rows is None else rows
    values, of = view.plot.values[shown], mark["of"][shown]
    ys, xs = view.to_y(place, values) if shown.size else np.zeros(0), np.zeros(shown.size)
    r, room = em * 0.62, slot(place)
    side = room * 0.24 if mark["shape"] == "error" else 0.0
    for g in np.unique(of):
        here = np.nonzero(of == g)[0]
        here = here[np.argsort(ys[here], kind="stable")]
        lanes = []                                               # last y in each lane; lanes 0, +1, -1, +2, ... (to the right only beside a mean)
        most = max(1, int(room * (0.2 if side else 0.8) / r))
        for i in here:
            lane = next((k for k, last in enumerate(lanes) if ys[i] - last >= r), None)
            if lane is None:
                lane = len(lanes) if len(lanes) < most else int(np.argmin(lanes))
                lanes += [0.0] * (lane == len(lanes))
            lanes[lane] = ys[i]
            xs[i] = view.to_x(place, g + 1) + side + r * (lane if side else (lane + 1) // 2 * (1 if lane % 2 else -1))
    return shown, xs, ys


def draw(view, scene, look, panel, place, alert):
    mark = panel["marks"][0]
    em, (x, y, w, h) = look.em, place["box"]
    for level in panel["levels"]:
        at = view.to_y(place, level["at"])
        centre = level["role"] == "centre"
        scene.line([(x, at), (x + w, at)], look.muted if centre else alert, 1.4 if centre else 2.0, dash=(2, 3) if centre else None)
    half = min(slot(place) * 0.3, em * 3.2)
    if mark["shape"] == "pareto":
        _draw_pareto(view, scene, look, mark, place)
        return
    seen = [g for g in range(view.plot.fig["count"]) if mark["n"][g] and x <= view.to_x(place, g + 1) <= x + w]
    if mark["shape"] == "box":
        for g in seen:
            at = view.to_x(place, g + 1)
            if mark["boxed"][g]:
                low, q1, middle, q3, high = (view.to_y(place, mark[k][g]) for k in ("low", "q1", "y", "q3", "high"))
                scene.line([(at, low), (at, q1)], look.text, 1.4)
                scene.line([(at, q3), (at, high)], look.text, 1.4)
                for end in (low, high):
                    scene.line([(at - half * 0.45, end), (at + half * 0.45, end)], look.text, 1.4)
                scene.rect(at - half, q3, 2 * half, max(1.0, q1 - q3), look.curves[0], 0.45, look.text, 1.3)
                scene.line([(at - half, middle), (at + half, middle)], look.text, 2.6)
                m, r = view.to_y(place, mark["mean"][g]), em * 0.3
                scene.line([(at - r, m - r), (at + r, m + r)], look.text, 1.6)
                scene.line([(at - r, m + r), (at + r, m - r)], look.text, 1.6)
    rows, xs, ys = spots(view, place, mark, em)
    seen_rows = [i for i in range(rows.size) if x <= xs[i] <= x + w]
    for i in seen_rows:
        if mark["bad"][rows[i]]:
            view.diamond(scene, xs[i], ys[i], em * 0.42, alert)
        else:
            scene.dot(xs[i], ys[i], em * 0.24, None if mark["shape"] == "box" else look.muted, look.text if mark["shape"] == "box" else None, 1.3)
    if mark["shape"] == "box" and rows.size <= 24:               # the number of the row, where it does not touch another
        busy = []
        for i in seen_rows:
            text = str(rows[i] + 1)
            left, line = xs[i] + em * 0.6, ys[i]
            for level in panel["levels"]:                        # beside a limit the number goes to the side where the value lies
                limit = view.to_y(place, level["at"])
                if abs(limit - line) < em * 0.6:
                    line = limit + em * 0.75 * (1 if ys[i] > limit else -1)
            box = left, line - em * 0.45, left + look.measure(text, em * 0.85), line + em * 0.45
            if box[2] < x + w and not any(b[0] < box[2] and b[2] > box[0] and b[1] < box[3] and b[3] > box[1] for b in busy) \
                    and not any(j != i and box[0] < xs[j] + em * 0.4 and box[2] > xs[j] - em * 0.4 and box[1] < ys[j] < box[3] for j in seen_rows):
                scene.text(left, line, text, look.text, em * 0.85)
                busy.append(box)
    if mark["shape"] == "error":
        for g in seen:
            at, (low, m, high) = view.to_x(place, g + 1), (view.to_y(place, mark[k][g]) for k in ("low", "y", "high"))
            if math.isfinite(mark["half"][g]):
                scene.line([(at, low), (at, high)], look.text, 1.8)
                for end in (low, high):
                    scene.line([(at - half * 0.35, end), (at + half * 0.35, end)], look.text, 1.8)
            scene.dot(at, m, em * 0.42, look.curves[0], look.ground, 1.0)


def _draw_pareto(view, scene, look, mark, place):
    em, (x, y, w, h) = look.em, place["box"]
    ground, wide = view.to_y(place, 0.0), slot(place)
    ends = []
    busy = []
    for g, value in enumerate(mark["y"]):
        at, top = view.to_x(place, g + 1), view.to_y(place, value)
        if not x <= at <= x + w:
            continue
        a, b = max(x, at - wide * 0.45), min(x + w, at + wide * 0.45)
        rest = mark["rest"] and g == mark["y"].size - 1
        scene.rect(a, top, b - a, ground - top, look.muted if rest else look.curves[0], 0.45 if rest else 0.62)
        ends.append((at, view.to_y(place, mark["share"][g] / 100 * mark["total"])))
        busy.append((at, top, value))
    if len(ends) > 1:
        scene.line(ends, look.curves[1], 1.8)
    for px, py in ends:
        scene.rect(px - em * 0.26, py - em * 0.26, em * 0.52, em * 0.52, look.curves[1])
    from fullseye_plot_draw import number_text
    for (at, top, value), (_px, py) in zip(busy, ends):          # the number on its bar, unless the line runs there
        text = str(int(value)) if mark["whole"] else number_text(float(value), look.lang, 3)
        above = abs(py - (top - em * 0.75)) > em * 0.95
        if look.measure(text, em) < wide and (above or ground - top > em * 2.4):
            scene.text(at, top - em * 0.75 if above else top + em * 1.1, text, look.text, em, "center")


def percent_axis(view, scene, look, place, total):
    """0 to 100 % at the right: the same height as the sum at the left."""
    em, (x, y, w, h) = look.em, place["box"]
    for part in (0, 20, 40, 60, 80, 100):
        at = view.to_y(place, total * part / 100)
        scene.line([(x + w, at), (x + w + em * 0.3, at)], look.muted, 1)
        scene.text(x + w + em * 0.5, at, "%d %%" % part, look.muted, em)
    scene.line([(x + w, y), (x + w, y + h)], look.muted, 1)


def draw_selection(view, scene, look, place, rows):
    mark, em, (x, y, w, h) = view.plot.fig["panels"][0]["marks"][0], look.em, place["box"]
    of = mark["of"][rows]
    half = min(slot(place) * 0.3, em * 3.2) + em * 0.35
    if mark["shape"] == "pareto":
        part = np.bincount(of[of >= 0], view.plot.values[rows][of >= 0], minlength=mark["y"].size)
        for g in np.nonzero(part)[0]:
            at, top = view.to_x(place, g + 1), view.to_y(place, part[g])
            if x <= at <= x + w:
                a, b = max(x, at - slot(place) * 0.45), min(x + w, at + slot(place) * 0.45)
                scene.rect(a, top, b - a, view.to_y(place, 0) - top, look.mark, 0.45, look.mark, 1.6)
        return
    for g in np.unique(of[of >= 0]):
        at = view.to_x(place, g + 1)
        if x <= at <= x + w and (of == g).sum() == mark["n"][g] > 1:      # the whole group
            top, bottom = view.to_y(place, mark["high"][g]) - em * 0.5, view.to_y(place, mark["low"][g]) + em * 0.5
            scene.rect(at - half, top, 2 * half, bottom - top, look.mark, 0.10, look.mark, 2.0)
    drawn, xs, ys = spots(view, place, mark, em)
    where = dict(zip(drawn.tolist(), zip(xs, ys)))
    single = [r for r, g in zip(rows.tolist(), of.tolist()) if g >= 0 and ((of == g).sum() < mark["n"][g] or mark["n"][g] == 1)] if rows.size <= 2000 else []
    for r in single:                                             # a value inside the box is not drawn by itself: its ring shows where it lies
        px, py = where.get(r) or (view.to_x(place, mark["of"][r] + 1), view.to_y(place, view.plot.values[r]))
        if x <= px <= x + w:
            scene.dot(px, py, em * 0.55, None, look.mark, 2.0)


def at(view, place, x, y):
    """``(panel, group, mark[, row])`` under a place, or ``None``."""
    mark, em = view.plot.fig["panels"][0]["marks"][0], view.frame["look"].em
    if mark["shape"] == "error":                                 # the means are drawn last, so they are touched first
        away = np.hypot(view.to_x(place, np.arange(1, view.plot.fig["count"] + 1)) - x, view.to_y(place, mark["y"]) - y)
        away[mark["n"] == 0] = np.inf
        if away.min() <= em * 0.42:
            return 0, int(np.argmin(away)), 0
    if mark["shape"] != "pareto":
        rows, xs, ys = spots(view, place, mark, em)
        if rows.size:
            away = np.hypot(xs - x, ys - y)
            if away.min() <= em * 0.7:
                i = int(np.argmin(away))
                return 0, int(mark["of"][rows[i]]), 0, int(rows[i])
    where = view.from_x(place, x)
    g = round(where) - 1
    if not 0 <= g < view.plot.fig["count"]:
        return None
    off = abs(where - g - 1) * slot(place)
    if mark["shape"] == "pareto":
        return (0, g, 0) if off <= slot(place) * 0.45 and (y >= view.to_y(place, mark["y"][g]) or abs(y - view.to_y(place, mark["share"][g] / 100 * mark["total"])) < em) else None
    if not mark["n"][g] or off > min(slot(place) * 0.3, em * 3.2):
        return None
    return (0, g, 0) if view.to_y(place, mark["high"][g]) - em * 0.5 <= y <= view.to_y(place, mark["low"][g]) + em * 0.5 else None


def rows_in(view, place, ax, bx, ay, by):
    """The rows in a frame: bars that it touches, else the values that lie in it (those inside a box, too)."""
    mark = view.plot.fig["panels"][0]["marks"][0]
    if mark["shape"] == "pareto":
        xs, half = view.to_x(place, np.arange(1, mark["y"].size + 1)), slot(place) * 0.45
        return np.nonzero(np.isin(mark["of"], np.nonzero((xs + half > ax) & (xs - half < bx) & (view.to_y(place, mark["y"]) < by))[0]))[0]
    rows = np.nonzero(mark["of"] >= 0)[0]
    xs, ys = view.to_x(place, mark["of"][rows] + 1.0), view.to_y(place, view.plot.values[rows])
    drawn, dx, _dy = spots(view, place, mark, view.frame["look"].em)
    xs[np.searchsorted(rows, drawn)] = dx
    return rows[(xs >= ax) & (xs <= bx) & (ys >= ay) & (ys <= by)]


def tell(view, found, lang):
    """The lines for a box, a bar or a single value."""
    from fullseye_plot_draw import number_text
    from fullseye_plot_words import word
    _panel, g, _mark, *row = found
    plot, mark = view.plot, view.plot.fig["panels"][0]["marks"][0]
    unit = " " + plot.unit if plot.unit else ""

    def number(v):
        return number_text(float(v), lang, 5) + unit
    name = plot.drawn_names[g]
    if row:
        one = next((o for o in plot.outside if o["row"] == row[0]), None)
        return ["%s %d · %s" % (word("row", lang), row[0] + 1, name), number(plot.values[row[0]])] + [word(r, lang) for r in (one or {"reasons": ()})["reasons"]]
    if mark["shape"] == "pareto":
        table = plot.table
        value = str(int(mark["y"][g])) if mark["whole"] else number_text(float(mark["y"][g]), lang)
        return [word("others", lang) if mark["rest"] and g == mark["y"].size - 1 else name, "%s%s (%.1f %%)" % (value, unit, table["percent"][g]),
                "%s: %.1f %%" % (word("cumulative", lang), mark["share"][g])]
    head = "%s (n = %d)" % (name, mark["n"][g])
    if mark["shape"] == "error":
        return [head, "%s: %s" % (word("mean", lang), number(mark["y"][g]))] + ["± " + number(mark["half"][g])] * math.isfinite(mark["half"][g])
    return [head, "%s: %s" % (word("median", lang), number(mark["y"][g])), "%s: %s" % (word("mean", lang), number(mark["mean"][g]))] + (
        ["%s: %s … %s" % (word("box", lang), number(mark["q1"][g]), number(mark["q3"][g]))] if mark["boxed"][g] else [])
