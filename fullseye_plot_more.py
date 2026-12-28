# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Charts of a table of numbers, for :mod:`fullseye_plot`: bars, areas, radar, pie, tree map, waterfall, two scales,
bubbles, heat map, contour lines. No Qt.

One number of the table is a *cell*: ``row * columns + column``. While a chart is drawn, every shape notes its cell in ``frame["hits"]``; a click,
a frame of the mouse and the selection use that list, so that there is one way back to the data for all kinds.
"""
from __future__ import annotations

import math

import numpy as np

from fullseye_view_chart_draw import axis_fraction

KINDS = ("bar", "area", "radar", "pie", "treemap", "waterfall", "combo", "bubble", "heatmap", "contour")
FAMILIES = (("bar", "area", "radar", "pie", "treemap", "waterfall"), ("combo",), ("bubble",), ("heatmap", "contour"))
OPTIONS = ("series", "x", "y", "second", "stacked", "horizontal", "levels")
#: Which kinds take which of the options.
ONLY = {"x": ("bubble", "heatmap", "contour"), "y": ("bubble", "heatmap", "contour"), "second": ("combo",), "stacked": ("bar",), "horizontal": ("bar",),
        "levels": ("contour",), "by": ("bubble",), "series": tuple(k for k in KINDS if k != "bubble")}
MAX_SERIES, MAX_ROWS = 12, 400
MOST_PIXELS = 1600                      # of the picture of a heat map, across and down
TINY = 1 / 2500                         # of the largest bubble: its radius is 1/50 of the largest, less than a pixel
_MAX_FLOAT = float(np.finfo(np.float64).max)


# --------------------------------------------------------------------------- #
# what was given
# --------------------------------------------------------------------------- #
def _one_line(text):
    """A name as it is drawn. The names themselves stay as they were given: "B" and " B" are two."""
    return " ".join(text.split())


def _plain(v):
    """A number for a name: short, but never the same text for two numbers."""
    text = "%.12g" % v
    return text if float(text) == v else repr(float(v))


def _keys(names, taken=("number", "name")):
    """A column of the table for each name, all different, and none of *taken*. A name that is free stays as it is."""
    names, taken = [n or "value" for n in names], set(taken)
    out = [None] * len(names)
    for i, name in enumerate(names):
        if name not in taken:
            out[i] = name
            taken.add(name)
    for i, name in enumerate(names):
        if out[i] is None:
            key, k = name + " (value)", 2
            while key in taken:
                key, k = "%s (value %d)" % (name, k), k + 1
            out[i] = key
            taken.add(key)
    return out


def _sum(v):
    """The sum without rounding on the way."""
    try:
        return math.fsum(v[np.isfinite(v)].tolist())
    except OverflowError:
        raise ValueError("plot: the sum of these numbers is larger than a double can hold") from None


def _part(v, of):
    """The share (0 to 1) of a number in the sum of the numbers *of*, all from 0 on."""
    most = float(np.nanmax(of))
    return float(v) / most / float(np.nansum(of / most))


def _table(data, value, names, series, kind):
    """``(rows x columns, names of the rows, names of the columns)``"""
    from fullseye_plot import _columns, _numbers, _numeric
    from fullseye_plot_groups import _as_written
    if isinstance(data, dict) and data and all(np.ndim(v) == 0 for v in data.values()) and names is None:
        return _numbers(list(data.values()))[:, None], [str(k) for k in data], [""]        # {"January": 12, ...}
    table = _columns(data)
    if table is not None:
        if isinstance(names, str):
            if names not in table:
                raise ValueError("plot: the table has no column %r; it has %s" % (names, ", ".join(table)))
            found = names
        else:
            words = []
            for k, c in table.items():
                cells = [v for v in np.asarray(c, dtype=object).tolist() if v is not None]
                words += [k] * (bool(cells) and all(isinstance(v, str) for v in cells))
            found = words[0] if names is None and len(words) == 1 else None                  # the one column of words names the rows
        wanted = [value] if isinstance(value, str) else list(value) if value is not None else [k for k, c in table.items() if k != found and _numeric(c)]
        if not wanted or any(k not in table for k in wanted):
            raise ValueError("plot: say with value= which columns hold the numbers; the table has %s" % ", ".join(table))
        parts = [_numbers(table[k], "column %r" % k, True) for k in wanted]      # one may be empty, not all: see build
        if len({p.shape for p in parts}) != 1 or parts[0].ndim != 1:
            raise ValueError("plot: the columns have different lengths")
        if series is not None:
            raise ValueError("plot: the columns of a table have their names; series= goes with plain numbers")
        names = [str(v) if v is not None else "" for v in np.asarray(_as_written(table[found]), dtype=object).tolist()] if found is not None else names
        values, series = np.stack(parts, 1), [str(k) for k in wanted]
    else:
        if value is not None or isinstance(names, str):
            raise ValueError("plot: value= and names= name columns, but there is no table")
        values = _numbers(data)
        values = values[:, None] if values.ndim == 1 else values
        if values.ndim != 2:
            raise ValueError("plot: expected rows x columns of numbers, got %d dimensions" % values.ndim)
    rows, columns = values.shape
    names = None if names is None else [str(n) for n in names]
    series = None if series is None else [str(n) for n in series]
    for what, given, count in (("names", names, rows), ("series", series, columns)):
        if given is not None and len(given) != count:
            raise ValueError("plot: %d %s for %d %s" % (len(given), what, count, "rows" if what == "names" else "columns"))
    if series is not None and len(set(series)) != len(series):
        raise ValueError("plot: two columns have the same name")
    return values, names, series


def _line(v, count, what):
    """The places of the rows or columns of a grid: growing numbers."""
    if v is None:
        return None
    from fullseye_plot import _numbers
    v = _numbers(v, what)
    if v.ndim != 1 or v.size != count or np.isnan(v).any() or not (v[1:] > v[:-1]).all():
        raise ValueError("plot: %s has to be %d growing numbers" % (what, count))
    return v.tolist()


def build(data, kind, o, title, quantity, unit):
    """The :class:`fullseye_plot.Plot` for the kinds of this module."""
    from fullseye_plot import Plot, _some
    fig = {"kind": kind, "names": None, "x": "row", "table": {}, "facts": [], "notes": [], "how": "how " + kind, "panels": [], "outside": []}
    if kind == "bubble":
        values, names, series = _bubble(data, o, fig)
    else:
        values, names, series = _table(data, o["value"], o["names"], o["series"], kind)
        if kind in ("heatmap", "contour"):
            _grid(values, names, series, kind, o, fig)
        else:
            if kind in ("pie", "treemap", "waterfall"):
                _parts_of_a_whole(values, series, kind, fig, str(unit))
            else:
                _series(values, names, series, kind, o, fig)
    if not np.isfinite(values).any():
        raise ValueError("plot: there is no finite value")
    gone = np.isnan(values).any(1) | fig.pop("no place", False)
    missing = np.nonzero(gone)[0]
    if missing.size:
        fig["notes"].insert(0, ("missing values in rows: %s", _some(missing + 1)))
    count = values.shape[0]
    fig.update(names=names or [str(i + 1) for i in range(count)], series=series or [str(i + 1) if values.shape[1] > 1 else "" for i in range(values.shape[1])], count=count, cells=values)
    if not fig["table"]:
        fig["table"] = dict(zip(_keys(fig["series"]), values.T))
    drawn = [_one_line(s) for s in series or ()]
    if len(set(drawn)) != len(drawn):
        fig["notes"].append(("names differ only in their spaces: %s", ", ".join(sorted({d for d in drawn if drawn.count(d) > 1})[:4])))
    fig["facts"] = [("n", int((~gone).sum() if kind == "bubble" else np.isfinite(values).sum())), *fig["facts"]]
    fig["panels"] = [{"name": "value", "marks": [{"shape": kind, "name": "value", "of": np.arange(values.size), "y": values.ravel()}], "levels": [], "share": 1.0, "zero": True}]
    options = {k: o[k] for k in ("x", "y", "second", "stacked", "horizontal", "levels", "by") if o.get(k) is not None}
    out = Plot(fig, values.ravel(), {**{k: None for k in ("lsl", "usl")}, **options}, " ".join(str(title).split()), str(quantity), str(unit))
    if kind != "bubble" and series and len(series) == 1 and not out.quantity:
        out.quantity = series[0]
    fig["again"] = {"names": names, "series": series if kind != "bubble" else None, "columns": values.shape[1], "axes": list(fig.get("axes") or ())}
    return out


def again(values, kind, options, given, title, quantity, unit):
    """The same chart from its numbers: for the window, and for another kind of the family."""
    from fullseye_plot import plot
    size = len(given["series"]) if given["series"] else given.get("columns") or 1
    keep = {k: v for k, v in options.items() if v is not None and (k not in ONLY or kind in ONLY[k])}
    out = plot(values.reshape(-1, size) if kind != "bubble" else values, kind, names=given["names"], series=given["series"], title=title, quantity=quantity, unit=unit, **keep)
    if given["axes"]:
        out.fig["axes"] = out.fig["again"]["axes"] = given["axes"]
    return out


def possible(plot):
    """The kinds of the family that can show this table."""
    found = []
    for kind in next(f for f in FAMILIES if plot.kind in f):
        try:
            again(plot.values, kind, plot.options, plot.fig["again"], "", "", plot.unit)
        except ValueError:
            continue
        found.append(kind)
    return tuple(found)


def _parts_of_a_whole(values, series, kind, fig, unit):
    """Pie, tree map and waterfall take one column."""
    from fullseye_plot import _some
    from fullseye_plot_groups import _percent
    rows, columns = values.shape
    if columns != 1:
        raise ValueError("plot: %s takes one column of numbers, got %d; bar takes several" % (kind, columns))
    v = values[:, 0]
    total = _sum(v)
    fig["facts"].append(("sum", total))
    if kind == "waterfall":
        if rows > 60:
            raise ValueError("plot: %d steps are too many for waterfall (at most 60)" % rows)
        after = np.array([_sum(v[:i + 1]) for i in range(rows)])               # the only sums: the drawing and Office take these
        fig["table"] = {_keys(series or [""], ("number", "name", "from", "to"))[0]: v, "from": np.r_[0.0, after[:-1]], "to": after}
        return
    if (v < 0).any():
        raise ValueError("plot: %s shows parts of a whole, so none may be negative (row %d); use bar" % (kind, int(np.nonzero(v < 0)[0][0]) + 1))
    if not total > 0:
        raise ValueError("plot: the sum is 0, so there are no shares")
    if rows > (24 if kind == "pie" else 300):
        raise ValueError("plot: %d rows are too many for %s; use bar or pareto" % (rows, kind))
    fig["table"] = {_keys(series or [""], ("number", "name", "share_percent"))[0]: v, "share_percent": _percent(v, total)}
    zero = np.nonzero(v == 0)[0]
    if zero.size:
        fig["notes"].append(("rows with the value 0 are not seen: %s", _some(zero + 1)))
    tiny = np.nonzero((v > 0) & (v < 1e-5 * total))[0]
    if kind == "treemap" and tiny.size:
        fig["notes"].append(("parts too small to be seen: %s", _some(tiny + 1)))
    slices = int((v > 0).sum())                                  # a missing value and a 0 have none
    if kind == "pie" and slices > 6:
        fig["notes"].append(("pie is hard to read: %s parts", str(slices)))
    if "%" in unit and abs(total - 100) > 0.5:
        fig["notes"].append(("the sum is %s %, not 100 %", "%.4g" % total))


def _series(values, names, series, kind, o, fig):
    rows, columns = values.shape
    if columns > MAX_SERIES:
        raise ValueError("plot: %d series are too many to be told apart (at most %d); a heatmap shows such a table" % (columns, MAX_SERIES))
    if rows > (MAX_ROWS if kind != "area" else 20000) or kind == "radar" and rows > 40:
        raise ValueError("plot: %d rows are too many for %s" % (rows, kind))
    if o["stacked"] not in (None, False, True, "percent"):
        raise ValueError('plot: stacked is True or "percent", got %r' % (o["stacked"],))
    negative = bool((values < 0).any())
    if o["stacked"] is True:
        for row in values:
            _sum(row[row > 0])
            _sum(row[row < 0])
    if kind == "bar":
        if o["stacked"] == "percent" and negative:
            raise ValueError("plot: shares of 100 % need numbers from 0 on")
        if o["stacked"]:
            fig["how"] = "how bar percent" if o["stacked"] == "percent" else "how bar stacked"
            with np.errstate(invalid="ignore"):
                if o["stacked"] == "percent" and (np.nan_to_num(values).max(1) == 0).any():
                    fig["notes"].append(("rows with the sum 0 have no shares",))
    elif kind == "area":
        if rows < 2:
            raise ValueError("plot: an area needs at least 2 rows")
        if columns > 1:
            if negative:
                raise ValueError("plot: areas are stacked, so none may be negative; use bar")
            whole = np.isfinite(values).all(1)
            if not whole.any():
                raise ValueError("plot: areas are stacked, and no row has a value in every column; use bar")
            for row in values[whole]:
                _sum(row)
            fig["how"] = "how area stacked"
            fig["notes"].append(("only the lowest area has a straight base",))
    elif kind == "radar":
        if rows < 3:
            raise ValueError("plot: a radar chart needs at least 3 rows (axes)")
        if negative:
            raise ValueError("plot: a radar chart starts at 0 in its middle, so none may be negative; use bar")
        if rows > 8 or columns > 3:
            fig["notes"].append(("radar is hard to read: %s axes, %s series", str(rows), str(columns)))
        top = np.nan_to_num(values, nan=-1.0).max(1)
        top = top[top >= 0]                                      # without the axes that have no value at all
        if top.size and top.min() < top.max() / 20:
            fig["notes"].append(("axes differ by more than 20 times",))
    elif kind == "combo":
        second = [o["second"]] if isinstance(o["second"], str) else list(o["second"] or [])
        if not second and columns == 2:
            second = [(series or ["1", "2"])[1]]
        known = series or [str(i + 1) for i in range(columns)]
        if not second or any(s not in known for s in second) or len(second) >= columns:
            raise ValueError("plot: second= names the columns for the axis at the right, some of %s but not all" % ", ".join(known))
        o["second"] = [str(s) for s in second]
        fig["notes"].append(("two axes: crossings mean nothing",))


def _grid(values, names, series, kind, o, fig):
    rows, columns = values.shape
    if min(rows, columns) < (2 if kind == "contour" else 1) or max(rows, columns) > 4000:
        raise ValueError("plot: %s takes 2 x 2 to 4000 x 4000 numbers, got %d x %d" % (kind, rows, columns))
    o["x"], o["y"] = _line(o["x"], columns, "x"), _line(o["y"], rows, "y")
    low, high = float(np.nanmin(values)), float(np.nanmax(values))
    fig["facts"] += [("lowest", low), ("highest", high)]
    if low == high:
        if kind == "contour":
            raise ValueError("plot: the values are all equal (%g), so there are no contour lines" % low)
        fig["notes"].append(("all values are equal",))
    if kind == "heatmap" and max(rows, columns) > MOST_PIXELS:       # in every size; for a smaller table the drawing knows, see "cells of pixels"
        fig["notes"].append(("cells smaller than a pixel",))
    if kind == "contour":
        from fullseye_view_chart_draw import ticks
        levels = o["levels"]
        if levels is None or isinstance(levels, (int, np.integer)) and not isinstance(levels, bool):
            if levels is not None and not 1 <= levels <= 50:
                raise ValueError("plot: levels is 1 to 50 lines, or their values, got %r" % (levels,))
            found = [v for v in ticks(low, high, levels or 8) if low < v < high]
            if not found or levels == 1 and not any(_has_line(values, v) for v in found):
                found = [_contour_level(values, low, high)]
        else:
            found = sorted({float(v) for v in np.asarray(levels, np.float64).ravel()})
            if not found or not all(math.isfinite(v) for v in found) or len(found) > 50:
                raise ValueError("plot: levels is 1 to 50 lines, or their values, got %r" % (levels,))
        empty = [v for v in found if not _has_line(values, v)] if levels is not None or np.isnan(values).any() else []
        if empty:
            fig["notes"].append(("levels without a line: %s", ", ".join(map(_plain, empty[:8]))))
        fig["levels"] = o["levels"] = found
    fig["how"] = "how %s" % kind if low >= 0 or high <= 0 else "how %s signed" % kind


def _bubble(data, o, fig):
    from fullseye_plot import _columns, _numbers, _some
    from fullseye_plot_groups import _as_written
    table = _columns(data)
    x, y, by, names = o["x"], o["y"], o["by"], o["names"]
    if table is not None:
        for key in (x, y, o["value"], *(k for k in (by, names) if k is not None)):
            if not isinstance(key, str) or key not in table:
                raise ValueError("plot: bubble needs x=, y= and value= (the size), columns of the table; it has %s, not %r" % (", ".join(table), key))
        fig["axes"] = (x, y, o["value"])
        x, y, size = (table[k] for k in (x, y, o["value"]))
        by, names = (None if k is None else list(_as_written(table[k])) for k in (by, names))
    else:
        size = _numbers(data)
        if size.ndim == 2 and size.shape[1] == 3 and x is None and y is None:
            x, y, size = size.T
        fig["axes"] = ("x", "y", "size")
    if x is None or y is None:
        raise ValueError("plot: bubble needs x= and y=, or rows of (x, y, size)")
    x, y, size = (_numbers(v, w) for v, w in ((x, "x"), (y, "y"), (size, "size")))
    if not x.shape == y.shape == size.shape or x.ndim != 1:
        raise ValueError("plot: x, y and size have different lengths")
    if (size < 0).any():
        raise ValueError("plot: the size of a bubble cannot be negative (row %d)" % (int(np.nonzero(size < 0)[0][0]) + 1))
    there = np.isfinite(x) & np.isfinite(y) & np.isfinite(size)
    if size.size > 5000 or not there.any() or not size[there].max() > 0:
        raise ValueError("plot: bubble takes 1 to 5000 rows and at least one size above 0")
    for what, one in (("by", by), ("names", names)):
        if one is not None and len(one) != size.size:
            raise ValueError("plot: %d %s for %d rows" % (len(one), what, size.size))
    o["x"], o["y"] = ([None if math.isnan(v) else v for v in a.tolist()] for a in (x, y))
    o["by"] = None if by is None else ["" if v is None else str(v) for v in by]
    if by is not None and len(set(o["by"])) > MAX_SERIES:
        raise ValueError("plot: %d groups are too many colours (at most %d)" % (len(set(o["by"])), MAX_SERIES))
    fig["table"] = {"x": x, "y": y, "size": size}
    fig["no place"] = ~there                                     # no bubble; what is known of the row stays in the table
    small = np.nonzero(there & (size <= size[there].max() * TINY))[0]
    if small.size:
        fig["notes"].append(("a cross marks a size of 0 or too small to be seen: %s", _some(small + 1)))
    return size[:, None], None if names is None else ["" if n is None else str(n) for n in names], [""]


# --------------------------------------------------------------------------- #
# parts of the drawing
# --------------------------------------------------------------------------- #
def _colour(look, i):
    """Colour of series *i*. After the last colour they come again, then with strokes (see :func:`_fill`)."""
    return look.curves[i % len(look.curves)]


def _fill(scene, look, i, points, box=None):
    """A bar (``box`` x, y, w, h) or a polygon of series *i*; every second one has strokes, so that a grey print tells neighbours apart."""
    if box is None:
        scene.area(points, _colour(look, i), 0.62)
        return
    x, y, w, h = box
    scene.rect(x, y, w, h, _colour(look, i), 0.68)
    if i % 2 and w > 5 and h > 3:
        from fullseye_plot_draw import _strokes
        for part in _strokes(x, y, w, h, look.em * (0.5 if i % 4 == 1 else 0.9)):
            scene.line(part, look.ground, 1.1, 0.8)


def _legend(scene, look, view, left, right, top, lines=(), joined=True, series=None):
    """Names of the series in rows; returns the height that was used. *lines*: series that are drawn as a line."""
    series = [_one_line(s) for s in (view.plot.fig["series"] if series is None else series)]
    if len(series) < 2 or "legend" in view.hidden or view.frame.get("compact"):
        return 0.0
    em, x, y = look.em, left, top + look.em * 0.6
    for i, name in enumerate(series):
        text = look.fit(name, (right - left) - em * 3)
        wide = look.measure(text, em) + em * 2.6
        if x > left and x + wide > right:
            x, y = left, y + em * 1.5
        if i in lines:
            if joined:
                scene.line([(x, y), (x + em * 1.2, y)], _colour(look, i), 2.0)
            _marker(scene, look, i, x + em * 0.6, y, em * 0.3)
        else:
            _fill(scene, look, i, None, (x, y - em * 0.45, em * 1.2, em * 0.9))
        scene.text(x + em * 1.6, y, text, look.text, em)
        x += wide
    return y - top + em * 1.1


def _marker(scene, look, i, x, y, r):
    """Dot, square, diamond, triangle: series without their colour."""
    c = _colour(look, i)
    if i % 4 == 0:
        scene.dot(x, y, r, c)
    elif i % 4 == 1:
        scene.rect(x - r, y - r, 2 * r, 2 * r, c)
    elif i % 4 == 2:
        scene.area([(x - 1.3 * r, y), (x, y - 1.3 * r), (x + 1.3 * r, y), (x, y + 1.3 * r)], c)
    else:
        scene.area([(x - 1.2 * r, y + r), (x, y - 1.2 * r), (x + 1.2 * r, y + r)], c)


def _ticks(look, low, high, room, wide=False, whole=False):
    from fullseye_plot_draw import _minus
    from fullseye_view_chart_draw import tick_texts, ticks
    from fullseye_view_chart_words import decimal
    found = ticks(low, high, max(2, room / (look.em * (6 if wide else 2.4))), whole=whole) or [low]
    return list(zip(found, _minus(tick_texts(found, decimal=decimal(".", look.lang)))))


def _axis_range(low, high, gap=0.06):
    """From 0, with room beyond the last value."""
    low, high = min(0.0, low), max(0.0, high)
    span = high - low
    room = (span or 1.0) * gap if math.isfinite(span) else high * gap - low * gap
    return max(-_MAX_FLOAT, low - room * (low < 0)), min(_MAX_FLOAT, high + room * (high > 0 or low == 0))


def _midpoint(low, high):
    """中点をオーバーフローさせない / The midpoint without overflowing the span."""
    span = high - low
    return low + span / 2 if math.isfinite(span) else low / 2 + high / 2


def _frame(view, scene, look, left, top, right, bottom, y_range, label, right_axis=None, percent=False):
    """Vertical scale, names of the rows below: ``(place, names are done)``. *right_axis*: ``(range, label)`` of a second scale."""
    em, names = look.em, view._names(look)
    compact = view.frame.get("compact")
    count = len(names)
    wide = max(min(look.measure(t, em), em * 9) for t in names)
    slot = (right - left - em * 7) / (count + 0.2)
    turned = wide > slot - em * 0.5
    lines = wide + em * 0.6 if turned else em * 1.4
    below = lines + em * (1.9 if view._axis_word() else 0.5)
    if compact:
        turned, lines = False, em * 1.4
        below = em * (3.3 if view._axis_word() else 1.9) if bottom - top >= em * 6 else 0
    h = bottom - top - below
    rows = _ticks(look, *y_range, h)
    other = _ticks(look, *right_axis[0], h) if right_axis else []
    x0 = left + em * 2.5 + max(look.measure(t, em) + em * 0.8 * percent for _v, t in rows)
    x1 = right - (max(look.measure(t, em) for _v, t in other) + em * 2.4 if other else em * 0.3)
    if compact:
        x0, x1 = x0 - em * 1.8, x1 + em * (1.8 if other else 0)
        rows, x0 = (rows, x0) if x0 - left < (right - left) / 3 else ([], left)
        other, x1 = (other, x1) if right - x1 < (right - left) / 3 else ([], right)
        if not below:
            rows, other, x0, x1 = [], [], left, right
    elif h < em * 3 or x1 - x0 < em * 4:
        return None
    place = {"box": (x0, top, x1 - x0, h), "x": (0.4, count + 0.6), "y": y_range, "panel": 0}
    view.frame["panels"].append(place)
    scene.rect(*place["box"], look.plot)
    for value, text in rows:
        at = view.to_y(place, value)
        scene.line([(x0, at), (x1, at)], look.line, 1, 0.55)
        scene.text(x0 - em * 0.45, at, text + (" %" if percent else ""), look.muted, em, "right")
    if not compact:
        scene.text(left + em * 0.5, top + h / 2, look.fit(label, h + em), look.text, em, "center", turn=True)
    if right_axis:
        side = {**place, "y": right_axis[0]}
        for value, text in other:
            at = view.to_y(side, value)
            scene.line([(x1, at), (x1 + em * 0.3, at)], look.muted, 1)
            scene.text(x1 + em * 0.5, at, text, look.muted, em)
        if not compact:
            scene.text(right - em * 0.5, top + h / 2, look.fit(right_axis[1], h + em), look.text, em, "center", turn=True)
        scene.line([(x1, top), (x1, top + h)], look.muted, 1)
    if below:
        view._group_names(scene, look, place, top + h, turned, lines, below)
    return place


def _base(view, scene, look, place):
    x, y, w, h = place["box"]
    zero = view.to_y(place, 0.0)
    scene.line([(x, y), (x, y + h)], look.muted, 1)
    scene.line([(x, zero), (x + w, zero)], look.muted, 1.2)


def draw(view, scene, look, left, top, right, bottom):
    view.frame["hits"] = []
    {"bar": _draw_bar, "area": _draw_area, "radar": _draw_radar, "pie": _draw_pie, "treemap": _draw_treemap, "waterfall": _draw_waterfall, "combo": _draw_combo, "bubble": _draw_bubble,
     "heatmap": _draw_grid, "contour": _draw_grid}[view.plot.kind](view, scene, look, left, top, right, bottom)


def _label(view, look):
    from fullseye_plot_draw import quantity_text
    return quantity_text(view.plot, look.lang)


def _number(view, look, v):
    """All numbers of a chart with the same decimals: as many as were given, at most so many that the largest has 4 digits."""
    from fullseye_plot_draw import number_text
    from fullseye_view_chart_words import decimal
    fig = view.plot.fig
    if "decimals" not in fig:
        x = view.plot.values[np.isfinite(view.plot.values)]
        top = float(np.abs(x).max()) or 1.0
        fig["decimals"] = None
        if top < 1e7:
            most = max(0, 3 - math.floor(math.log10(top)))
            exact = next((d for d in range(min(most, 7)) if np.allclose(np.round(x, d), x, rtol=0, atol=1e-9 * top)), most)
            if exact < 7:
                fig["decimals"] = exact
    if fig["decimals"] is None:
        return number_text(float(v), look.lang, 3)
    text = "%.*f" % (fig["decimals"], v)
    return decimal((text[1:] if text.startswith("-") and not float(text) else text).replace("-", "−"), look.lang)


def _parts(values, stacked):
    """``(low end, high end)`` of every bar. Stacked: positive ones upwards from 0, negative ones downwards."""
    v = np.nan_to_num(values)
    if stacked == "percent":
        most = v.max(1, keepdims=True)
        v = v / np.where(most > 1e300, most, 1.0)                # the sum of large numbers has to stay a number
        total = v.sum(1, keepdims=True)
        v = 100 * np.divide(v, total, out=np.zeros_like(v), where=total > 0)
    if not stacked:
        return np.zeros_like(v), v
    up, down = np.cumsum(np.maximum(v, 0), 1), np.cumsum(np.minimum(v, 0), 1)
    return np.where(v >= 0, up - np.maximum(v, 0), down - np.minimum(v, 0)), np.where(v >= 0, up, down)


def _draw_bar(view, scene, look, left, top, right, bottom):
    from fullseye_plot_words import word
    plot, em = view.plot, look.em
    values, stacked = plot.fig["cells"], plot.options.get("stacked")
    rows, columns = values.shape
    a, b = _parts(values, stacked)
    percent = stacked == "percent"
    span = (0.0, 100.0) if percent else _axis_range(float(min(a.min(), b.min())), float(max(a.max(), b.max())), 0.09)
    label = word("share", look.lang) if percent else _label(view, look)
    top += _legend(scene, look, view, left, right, top)
    across = 1 if stacked else columns
    if plot.options.get("horizontal"):
        place = _flat(view, scene, look, left, top, right, bottom, span, label, percent)
    else:
        place = _frame(view, scene, look, left, top, right, bottom, span, label, percent=percent)
    if place is None:
        return
    flat = bool(plot.options.get("horizontal"))
    slot = place["box"][3 if flat else 2] / (rows + 0.2)
    wide = slot * 0.8 / across
    for r in range(rows):
        for c in range(columns):
            if math.isnan(values[r, c]) or a[r, c] == b[r, c] == 0 and stacked:
                continue
            start = (r + 0.6) * slot - slot * 0.4 + (0 if stacked else c * wide)
            low, high = min(a[r, c], b[r, c]), max(a[r, c], b[r, c])
            gap = 1.0 if wide > 5 else 0.0
            if flat:
                x0, x1 = view.to_x(place, low), view.to_x(place, high)
                box = x0, place["box"][1] + start, x1 - x0, wide - gap
            else:
                y1, y0 = view.to_y(place, low), view.to_y(place, high)
                box = place["box"][0] + start, y0, wide - gap, y1 - y0
            _fill(scene, look, c, None, box)
            view.frame["hits"].append(("rect", box, r * columns + c))
            text = _number(view, look, values[r, c])
            room = look.measure(text, em)
            x, y, w, h = box
            if stacked:                                          # inside, on a plate: the strokes would run through it
                if w > room + em * 0.5 and h > em * 1.3:
                    if c % 2:
                        scene.rect(x + w / 2 - room / 2 - em * 0.15, y + h / 2 - em * 0.55, room + em * 0.3, em * 1.1, look.plot, 0.85)
                    scene.text(x + w / 2, y + h / 2, text, look.text, em, "center")
            elif flat and h > em * 0.95:
                minus = values[r, c] < 0
                if (x - room - em * 0.5 > place["box"][0]) if minus else (x + w + room + em * 0.5 < place["box"][0] + place["box"][2]):
                    scene.text(x - em * 0.3 if minus else x + w + em * 0.3, y + h / 2, text, look.text, em, "right" if minus else "left")
            elif not flat and w > room and (not view.frame.get("compact") or y - em >= top and y + h + em <= bottom):
                scene.text(x + w / 2, y + h + em * 0.7 if values[r, c] < 0 else y - em * 0.7, text, look.text, em, "center")
    x, y, w, h = place["box"]
    if flat:
        zero = view.to_x(place, 0.0)
        scene.line([(zero, y), (zero, y + h)], look.muted, 1.2)
    else:
        _base(view, scene, look, place)


def _flat(view, scene, look, left, top, right, bottom, span, label, percent):
    """The frame for bars that lie: names at the left, the first row at the top."""
    em, names = look.em, view.plot.drawn_names
    texts = [look.fit(n, min(em * 14, (right - left) * 0.35)) for n in names]
    x0, x1 = left + max(look.measure(t, em) for t in texts) + em * 0.8, right - em * 0.8
    h = bottom - top - em * 3.2
    axes = h >= em * 3 and x1 - x0 >= em * 4
    if not axes:
        if not view.frame.get("compact"):
            return None
        x0, x1, h = left, right, bottom - top
    place = {"box": (x0, top, x1 - x0, h), "x": span, "y": (len(names) + 0.6, 0.4), "panel": 0}
    view.frame["panels"].append(place)
    scene.rect(*place["box"], look.plot)
    if not axes:
        return place
    for value, text in _ticks(look, *span, x1 - x0, True):
        at = view.to_x(place, value)
        scene.line([(at, top), (at, top + h)], look.line, 1, 0.55)
        scene.text(at, top + h + em * 0.95, text + (" %" if percent else ""), look.muted, em, "center")
    scene.text((x0 + x1) / 2, top + h + em * 2.4, look.fit(label, x1 - x0), look.text, em, "center")
    free = -1e9
    for i, text in enumerate(texts):
        at = top + h * (i + 0.6) / (len(names) + 0.2)
        if at - free > em * 1.05:
            scene.text(x0 - em * 0.5, at, text, look.text, em, "right")
            free = at
    return place


def _draw_area(view, scene, look, left, top, right, bottom):
    values = view.plot.fig["cells"]
    rows, columns = values.shape
    whole = np.isfinite(values).all(1)
    a, b = _parts(np.where(whole[:, None], values, 0), columns > 1)
    top += _legend(scene, look, view, left, right, top, range(columns))
    place = _frame(view, scene, look, left, top, right, bottom, _axis_range(float(min(a.min(), b.min())), float(max(a.max(), b.max()))), _label(view, look))
    if place is None:
        return
    from fullseye_plot_draw import _runs
    xs = view.to_x(place, np.arange(1, rows + 1))
    for c in range(columns):
        low, high = view.to_y(place, a[:, c]), view.to_y(place, b[:, c])
        for run in _runs(whole):
            if run.stop - run.start > 1:
                _fill(scene, look, c, np.r_[np.stack([xs[run], high[run]], 1), np.stack([xs[run], low[run]], 1)[::-1]])
                scene.line(np.stack([xs[run], high[run]], 1), _colour(look, c), 2.0)
        alone = whole & ~np.r_[False, whole[:-1]] & ~np.r_[whole[1:], False]     # between two gaps: no area, only the mark
        for r in np.nonzero(whole)[0]:
            if xs[-1] - xs[0] > look.em * rows or alone[r]:
                _marker(scene, look, c, xs[r], high[r], look.em * 0.24)
            view.frame["hits"].append(("dot", (xs[r], high[r], look.em * 0.5), int(r) * columns + c))
    _base(view, scene, look, place)


def _draw_combo(view, scene, look, left, top, right, bottom):
    plot, em = view.plot, look.em
    values, series = plot.fig["cells"], plot.fig["series"]
    second = [i for i, s in enumerate(series) if s in plot.options["second"]]
    first = [i for i in range(len(series)) if i not in second]
    ends = [v[np.isfinite(v)] if np.isfinite(v).any() else np.array([0.0, 1.0]) for v in (values[:, first], values[:, second])]
    ranges = [_axis_range(float(v.min()), float(v.max()), 0.1) for v in ends]
    down = min(0.75, max(axis_fraction(0.0, a, b) for a, b in ranges))  # both zeros at the same height
    ranges = [(-max(b * down / (1 - down), -a) if down else 0.0, max(b, -a * (1 - down) / down) if down else b) for a, b in ranges]
    top += _legend(scene, look, view, left, right, top, second)
    view.frame["scales"] = ranges
    names = [", ".join(_one_line(series[i]) for i in part) for part in (first, second)]
    if plot.unit:
        names[0] += " [%s]" % plot.unit
    place = _frame(view, scene, look, left, top, right, bottom, ranges[0], names[0], (ranges[1], names[1]))
    if place is None:
        return
    rows, columns = values.shape
    slot = place["box"][2] / (rows + 0.2)
    wide = slot * 0.7 / len(first)
    for r in range(rows):
        for n, c in enumerate(first):
            if math.isfinite(values[r, c]):
                y0, y1 = sorted((view.to_y(place, 0.0), view.to_y(place, values[r, c])))
                box = place["box"][0] + (r + 0.6) * slot - slot * 0.35 + n * wide, y0, wide - (1 if wide > 5 else 0), y1 - y0
                _fill(scene, look, c, None, box)
                view.frame["hits"].append(("rect", box, r * columns + c))
    from fullseye_plot_draw import _runs
    side = {**place, "y": ranges[1]}
    xs = view.to_x(place, np.arange(1, rows + 1))
    for c in second:
        ys = view.to_y(side, values[:, c])
        for run in _runs(np.isfinite(ys)):
            scene.line(np.stack([xs[run], ys[run]], 1), look.ground, 4.0)
            scene.line(np.stack([xs[run], ys[run]], 1), _colour(look, c), 2.0)
        for r in np.nonzero(np.isfinite(ys))[0]:
            _marker(scene, look, c, xs[r], ys[r], em * 0.32)
            view.frame["hits"].append(("dot", (xs[r], ys[r], em * 0.6, em * 0.32), int(r) * columns + c))
    _base(view, scene, look, place)


def _draw_radar(view, scene, look, left, top, right, bottom):
    plot, em = view.plot, look.em
    values, names = plot.fig["cells"], plot.drawn_names
    rows, columns = values.shape
    top += _legend(scene, look, view, left, right, top, range(columns))
    texts = [look.fit(n, em * 9) for n in names]
    side = max(look.measure(t, em) for t in texts)
    radius = min((bottom - top) / 2 - em * 1.8, (right - left) / 2 - side - em)
    compact = view.frame.get("compact")
    if compact:
        radius = min(bottom - top, right - left) / 2 - min(em * 0.5, (bottom - top) * 0.1)
    elif radius < em * 3:
        return
    cx, cy = (left + right) / 2, (top + bottom) / 2
    rings = _ticks(look, 0.0, float(np.nanmax(values)) or 1.0, max(radius * 1.2, em * 10))
    step = rings[1][0] - rings[0][0]
    high = step * math.ceil(float(np.nanmax(values)) / step - 1e-9) or step
    rings = _ticks(look, 0.0, high, radius * 1.2)
    turn = 2 * np.pi * np.arange(rows) / rows
    ux, uy = np.sin(turn), -np.cos(turn)
    place = {"box": (cx - radius, cy - radius, 2 * radius, 2 * radius), "x": (-high, high), "y": (-high, high), "panel": 0}
    view.frame["panels"].append(place)

    def ring(v):
        r = radius * np.asarray(v) / high
        return np.stack([cx + ux * r, cy + uy * r], 1)
    scene.area(ring(np.full(rows, high)), look.plot)
    for value, _text_ in rings[1:]:
        points = ring(np.full(rows, value))
        scene.line(np.r_[points, points[:1]], look.line, 1, 0.8)
    busy = []
    for i, text in enumerate(texts):
        scene.line([(cx, cy), (cx + ux[i] * radius, cy + uy[i] * radius)], look.line, 1, 0.8)
        across = "center" if abs(ux[i]) < 0.15 else "left" if ux[i] > 0 else "right"
        tx, ty, wide = cx + ux[i] * (radius + em * 0.5), cy + uy[i] * (radius + em * 1.1), look.measure(text, em) * 1.04 + em * 0.3
        a = tx - wide * {"left": 0.0, "center": 0.5, "right": 1.0}[across]
        if not compact and not any(a < q and p < a + wide and abs(ty - at) < em * 1.15 for p, q, at in busy):
            scene.text(tx, ty, text, look.text, em, across)
            busy.append((a, a + wide, ty))
    for c in range(columns):
        points = ring(np.nan_to_num(values[:, c]))
        seen = np.isfinite(values[:, c])
        if seen.all():
            scene.area(points, _colour(look, c), 0.13)
        for i in range(rows):                                    # no line to a missing value
            j = (i + 1) % rows
            if seen[i] and seen[j]:
                scene.line([points[i], points[j]], _colour(look, c), 2.0, dash=(6, 3) if c % 2 else None)
        for i in np.nonzero(seen)[0]:
            _marker(scene, look, c, *points[i], em * 0.3)
            view.frame["hits"].append(("dot", (*points[i], em * 0.55), int(i) * columns + c))
    for value, text in rings if not compact else ():             # beside the first axis, over the areas
        wide = look.measure(text, em * 0.9)
        y = cy - radius * value / high
        scene.rect(cx + em * 0.35, y - em * 0.5, wide + em * 0.3, em, look.ground, 0.8)
        scene.text(cx + em * 0.5, y, text, look.muted, em * 0.9)


def _draw_waterfall(view, scene, look, left, top, right, bottom):
    """Every step begins where the last one ended; the bar at the end is the sum."""
    from fullseye_plot_words import word
    plot, em = view.plot, look.em
    v = plot.values
    before, after = plot.fig["table"]["from"], plot.fig["table"]["to"]
    view.frame["names"] = plot.drawn_names + [word("sum", look.lang)]
    place = _frame(view, scene, look, left, top, right, bottom, _axis_range(min(0.0, float(after.min())), max(0.0, float(after.max())), 0.09), _label(view, look))
    if place is None:
        return
    slot = place["box"][2] / (v.size + 1.2)
    wide = slot * 0.7
    for i in range(v.size + 1):
        a, b, value = (before[i], after[i], v[i]) if i < v.size else (0.0, after[-1], after[-1])
        if math.isnan(value):
            continue
        x = view.to_x(place, i + 1) - wide / 2
        y0, y1 = view.to_y(place, max(a, b)), view.to_y(place, min(a, b))
        if i == v.size:
            scene.rect(x, y0, wide, y1 - y0, look.muted, 0.75)
        else:                                                    # downwards: another colour, strokes and a minus
            _fill(scene, look, 1 if value < 0 else 0, None, (x, y0, wide, y1 - y0))
            view.frame["hits"].append(("rect", (x, y0, wide, y1 - y0), i))
            at = view.to_y(place, after[i])
            scene.line([(x + (0 if value < 0 else wide), at), (view.to_x(place, i + 2) - wide / 2, at)], look.muted, 1, dash=(3, 2))
        text = _number(view, look, value)
        if i < v.size and value > 0:
            text = "+" + text
        if look.measure(text, em) < slot - em * 0.2 and (not view.frame.get("compact") or y0 - em >= top and y1 + em <= bottom):
            down = value < 0
            scene.text(x + wide / 2, y1 + em * 0.7 if down else y0 - em * 0.7, text, look.text, em, "center", bold=i == v.size)
    _base(view, scene, look, place)


def _share(part, look):
    from fullseye_view_chart_words import decimal
    return "< 0.1 %".replace("0.1", decimal("0.1", look.lang)) if 0 < part < 0.0005 else decimal("%.1f" % (100 * part), look.lang) + " %"


def _draw_pie(view, scene, look, left, top, right, bottom):
    """From the top, clockwise, in the given order; name and share stand beside every slice, so that no colour has to be looked up."""
    plot, em = view.plot, look.em
    v = np.nan_to_num(plot.values)
    part = v / v.sum()
    ends = np.r_[0.0, np.cumsum(part)]
    across = (right - left) * 0.36
    radius = min((bottom - top) / 2 - em * 1.4, (right - left) / 2 - min(across, em * 16))
    compact = view.frame.get("compact")
    if compact:
        radius = min(bottom - top, right - left) / 2
    elif radius < em * 2:
        return
    cx, cy = (left + right) / 2, (top + bottom) / 2
    view.frame["panels"].append({"box": (cx - radius, cy - radius, 2 * radius, 2 * radius), "x": (-1.0, 1.0), "y": (-1.0, 1.0), "panel": 0})
    sides = ([], [])
    for i in np.nonzero(v)[0]:
        a, b = 2 * np.pi * ends[i], 2 * np.pi * ends[i + 1]
        turn = np.linspace(a, b, max(2, math.ceil((b - a) / 0.03) + 1))
        rim = np.stack([cx + radius * np.sin(turn), cy - radius * np.cos(turn)], 1)
        shape = rim if part[i] == 1 else np.r_[[[cx, cy]], rim]
        scene.area(shape, _colour(look, i), 0.68)
        if part[i] < 1:
            for end in (rim[0], rim[-1]):
                scene.line([(cx, cy), end], look.ground, 2.0)
        view.frame["hits"].append(("area", shape, int(i)))
        m = (a + b) / 2
        sides[int(m > np.pi)].append([cy - (radius + em * 0.9) * math.cos(m), int(i), m])
    for s, spots in enumerate(sides if not compact else ()):     # the texts of a side move apart
        spots.sort()
        step = em * 1.2
        if len(spots) * step > bottom - top:                     # no room for all: the small ones stay without
            keep = {i for _y, i, _m in sorted(spots, key=lambda t: -v[t[1]])[:int((bottom - top) // step)]}
            spots = [t for t in spots if t[1] in keep]
        for k, spot in enumerate(spots):
            spot[0] = max(spot[0], top + em * 0.6, spots[k - 1][0] + step if k else -1e9)
        floor = bottom - em * 0.6
        for spot in reversed(spots):
            spot[0] = min(spot[0], floor)
            floor = spot[0] - step
        for y, i, m in spots:
            sign = -1 if s else 1
            rx, ry = cx + radius * math.sin(m), cy - radius * math.cos(m)
            out = max(abs(rx - cx), math.sqrt(max(0.0, (radius + em * 0.5) ** 2 - (y - cy) ** 2))) + em * 0.7
            tx = cx + sign * out
            scene.line([(cx + radius * 0.94 * math.sin(m), cy - radius * 0.94 * math.cos(m)), (rx + sign * em * 0.2, ry), (tx - sign * em * 0.25, y)], look.muted, 1)
            tail = " " + _share(part[i], look)
            room = (right - tx if sign > 0 else tx - left) - look.measure(tail, em)
            scene.text(tx, y, look.fit(plot.drawn_names[i], room) + tail, look.text, em, "left" if sign > 0 else "right")


def _squares(sizes, x, y, w, h):
    """Rectangles ``(x, y, w, h)`` with the areas of *sizes* (largest first), as near to squares as this simple rule gives them (Bruls,
    Huizing, van Wijk 2000)."""
    sizes = np.asarray(sizes, np.float64)
    sizes = np.maximum((sizes / float(np.sum(sizes))) * (w * h), 1e-30)
    rest = np.r_[np.cumsum(sizes[::-1])[::-1], 0.0]              # the area that is left: a difference of lengths could be below 0
    right, bottom, out, i = x + w, y + h, [], 0

    def worst(row, side):
        total = sum(row)
        return max(side * side * max(row) / total ** 2, total ** 2 / (side * side * min(row)))
    while i < len(sizes):
        side, row = min(w, h), [sizes[i]]
        while i + len(row) < len(sizes) and worst(row + [sizes[i + len(row)]], side) <= worst(row, side):
            row.append(sizes[i + len(row)])
        i += len(row)
        thick, at = sum(row) / side, 0.0
        for one in row:
            long = one / thick
            out.append((x, y + at, thick, long) if w >= h else (x + at, y, long, thick))
            at += long
        if w >= h:
            w = rest[i] / h
            x = right - w
        else:
            h = rest[i] / w
            y = bottom - h
    return out


def _draw_treemap(view, scene, look, left, top, right, bottom):
    plot, em = view.plot, look.em
    v = np.nan_to_num(plot.values)
    names, order = plot.drawn_names, [int(i) for i in np.argsort(-v, kind="stable") if v[i] > 0]
    if bottom - top < em * 3 and not view.frame.get("compact"):
        return
    view.frame["panels"].append({"box": (left, top, right - left, bottom - top), "x": (0.0, 1.0), "y": (0.0, 1.0), "panel": 0})
    for k, (i, box) in enumerate(zip(order, _squares(v[order], left, top, right - left, bottom - top))):
        x, y, w, h = box
        scene.rect(x, y, w, h, _colour(look, k), 0.45, look.ground, 2.0)
        view.frame["hits"].append(("rect", box, i))
        rows = [names[i], _number(view, look, v[i]) + (" " + plot.unit if plot.unit else ""), _share(v[i] / v.sum(), look)]
        room = w - em * 0.8
        if h < em * 1.7 or room < em * 1.5:
            continue
        name = look.fit(rows[0], room)
        if len(name) < min(3, len(rows[0])):
            continue
        scene.text(x + em * 0.4, y + em * 0.9, name, look.text, em)
        for n, text in enumerate(rows[1:], 1):
            if h > em * (1.6 + 1.3 * n) and look.measure(text, em) < room:
                scene.text(x + em * 0.4, y + em * (0.9 + 1.3 * n), text, look.text, em)


def _draw_bubble(view, scene, look, left, top, right, bottom):
    from fullseye_plot_words import word
    plot, em = view.plot, look.em
    size = plot.values
    x, y = (np.array([np.nan if v is None else v for v in plot.options[k]], np.float64) for k in "xy")
    by = plot.options.get("by")
    groups = list(dict.fromkeys(by)) if by else [""]
    of = np.array([groups.index(b) for b in by]) if by else np.zeros(size.size, np.int64)
    if by and "legend" not in view.hidden:
        top += _legend(scene, look, view, left, right, top, range(len(groups)), False, groups)
    seen = np.isfinite(size) & np.isfinite(x) & np.isfinite(y)
    most = float(size[seen].max())
    big = min(right - left, bottom - top) * 0.075

    def span(v):
        a, b = float(v[seen].min()), float(v[seen].max())
        gap = (b - a or abs(a) or 1.0) * 0.14
        return a - gap, b + gap
    spans = span(x), span(y)
    names = [word(n, look.lang) if n in ("x", "y", "size") else _one_line(n) for n in plot.fig["axes"]]
    h = bottom - top - em * 3.2
    rows = _ticks(look, *spans[1], h)
    x0 = left + em * 2.5 + max(look.measure(t, em) for _v, t in rows)
    key = [v for v in (most, most / 4)]
    texts = [_number(view, look, v) for v in key]
    x1 = right - max(2 * big, *(look.measure(t, em) for t in texts), em * 4) - em * 1.2
    compact = view.frame.get("compact")
    if compact:
        x0, x1, h, rows = left, right, bottom - top, []
    elif h < em * 3 or x1 - x0 < em * 4:
        return
    place = {"box": (x0, top, x1 - x0, h), "x": spans[0], "y": spans[1], "panel": 0}
    view.frame["panels"].append(place)
    scene.rect(*place["box"], look.plot)
    for value, text in rows:
        at = view.to_y(place, value)
        scene.line([(x0, at), (x1, at)], look.line, 1, 0.55)
        scene.text(x0 - em * 0.45, at, text, look.muted, em, "right")
    for value, text in _ticks(look, *spans[0], x1 - x0, True) if not compact else ():
        at = view.to_x(place, value)
        scene.line([(at, top), (at, top + h)], look.line, 1, 0.35)
        scene.text(at, top + h + em * 0.95, text, look.muted, em, "center")
    if not compact:
        scene.text(left + em * 0.5, top + h / 2, look.fit(names[1], h), look.text, em, "center", turn=True)
        scene.text((x0 + x1) / 2, top + h + em * 2.4, look.fit(names[0], x1 - x0), look.text, em, "center")
    busy = []
    order = [i for i in np.argsort(-np.nan_to_num(size), kind="stable") if seen[i]]
    for i in order:                                              # the large ones first: no small one is hidden
        px, py, r = view.to_x(place, x[i]), view.to_y(place, y[i]), big * math.sqrt(size[i] / most)
        scene.dot(px, py, r, _colour(look, of[i]), look.ground if r > 1.5 else None, 1.2)
        if size[i] <= most * TINY:                               # no larger bubble than the others deserve: another sign
            for k in (-1, 1):
                scene.line([(px - em * 0.25, py - k * em * 0.25), (px + em * 0.25, py + k * em * 0.25)], _colour(look, of[i]), 1.5)
        if len(groups) > 1 and r > em * 0.4:
            _marker_hole(scene, look, of[i], px, py, em * 0.2)
        view.frame["hits"].append(("dot", (px, py, max(r, em * 0.4), r), int(i)))
    if plot.fig["again"]["names"] and size.size <= 40:
        spots = [h[1] for h in view.frame["hits"]]
        for i, (px, py, r, _drawn) in zip(order, spots):
            text = look.fit(plot.drawn_names[i], em * 9)
            wide = look.measure(text, em)
            for tx, ty in ((px + r + em * 0.3, py), (px - r - em * 0.3 - wide, py), (px - wide / 2, py - r - em * 0.7), (px - wide / 2, py + r + em * 0.7)):
                box = tx, ty - em * 0.5, tx + wide, ty + em * 0.5
                if box[0] > x0 and box[2] < x1 and box[1] > top and box[3] < top + h and not any(b[0] < box[2] and b[2] > box[0] and b[1] < box[3] and b[3] > box[1] for b in busy) \
                        and not any((s[0], s[1]) != (px, py) and box[0] < s[0] + s[2] and box[2] > s[0] - s[2] and box[1] < s[1] + s[2] and box[3] > s[1] - s[2] for s in spots):
                    scene.text(tx, ty, text, look.text, em)
                    busy.append(box)
                    break
    if not compact:
        cx, at = x1 + em * 0.8 + big, top + em * 0.7              # what a size looks like
        scene.text(right, at, look.fit(names[2], right - x1 - em * 0.4), look.text, em, "right")
        at += em
        for value, text in zip(key, texts):
            r = big * math.sqrt(value / most)
            scene.dot(cx, at + r, r, None, look.muted, 1.3)
            scene.text(cx, at + 2 * r + em * 0.75, text, look.muted, em, "center")
            at += 2 * r + em * 1.8
    scene.line([(x0, top), (x0, top + h), (x1, top + h)], look.muted, 1)


def _marker_hole(scene, look, i, x, y, r):
    """The sign of the group in the middle of a bubble."""
    if i % 4 == 0:
        scene.dot(x, y, r, look.ground)
    elif i % 4 == 1:
        scene.rect(x - r, y - r, 2 * r, 2 * r, look.ground)
    elif i % 4 == 2:
        scene.area([(x - 1.3 * r, y), (x, y - 1.3 * r), (x + 1.3 * r, y), (x, y + 1.3 * r)], look.ground)
    else:
        scene.area([(x - 1.2 * r, y + r), (x, y - 1.2 * r), (x + 1.2 * r, y + r)], look.ground)


# --------------------------------------------------------------------------- #
# heat map and contour lines
# --------------------------------------------------------------------------- #
def _cell_limits(z):
    """セルの範囲 / Extrema of each complete cell, missing if any corner is missing."""
    corners = np.stack([z[:-1, :-1], z[:-1, 1:], z[1:, 1:], z[1:, :-1]])
    return corners.min(0), corners.max(0)


def _has_line(z, level):
    """Is there a line of some length? One cell between a lower and a higher corner is enough; else the lines themselves say it."""
    low, high = _cell_limits(z)
    return bool(((low < level) & (level < high)).any()) or bool((high == level).any()) and any(np.ptp(line, 0).any() for line in _contour_lines(z, level))


def _contour_level(z, low, high):
    """自動の等値線が通る高さ / An automatic level that actually crosses a complete cell."""
    middle = _midpoint(low, high)
    if _has_line(z, middle):
        return middle
    lows, highs = _cell_limits(z)
    first = np.nextafter(lows, highs)
    interior = (first > lows) & (first < highs)
    if interior.any():
        a, b = lows[interior], highs[interior]
        widest = np.argmax(b * 0.5 - a * 0.5)
        return _midpoint(float(a[widest]), float(b[widest]))
    if _has_line(z, high):
        return high
    raise ValueError("plot: no representable contour level crosses a complete cell")


def _level_offsets(values, level):
    """等値線とセルの差を安定化 / Scale extreme cell offsets before forming products."""
    if max(float(np.abs(values).max()), abs(level)) > _MAX_FLOAT / 2:
        values, level = values * 0.5, level * 0.5
    offsets = values - level
    peak = float(np.abs(offsets).max())
    return offsets / peak if peak and (peak > 1e140 or peak < 1e-140) else offsets


def _contour_lines(z, level, fine=1):
    """The lines where the field *z* has the value *level*: arrays of ``(column, row)``; closed ones end where they begin. Inside a cell the
    field is bilinear, as the colours are: so are the two ways through a saddle told apart, and with *fine* above 1 every piece gets so many
    parts that follow the curve. A cell with a missing corner has no line."""
    z = np.asarray(z, np.float64)
    high = z >= level
    a, b, c, d = high[:-1, :-1], high[:-1, 1:], high[1:, 1:], high[1:, :-1]
    code = a * 1 + b * 2 + c * 4 + d * 8
    good = np.isfinite(z)
    code[~(good[:-1, :-1] & good[:-1, 1:] & good[1:, 1:] & good[1:, :-1])] = 0
    rows, columns = z.shape
    T, R, B, L = range(4)                                        # the sides of a cell
    pairs = {1: ((L, T),), 2: ((T, R),), 3: ((L, R),), 4: ((R, B),), 6: ((T, B),), 7: ((L, B),), 8: ((B, L),), 9: ((T, B),), 11: ((R, B),), 12: ((L, R),), 13: ((T, R),), 14: ((L, T),)}
    links = {}

    def edge(i, j, side):                                        # one number for a side, the same from both cells
        return 2 * ((i + (side == B)) * columns + j + (side == R)) + (side in (L, R))
    for i, j in np.argwhere((code > 0) & (code < 15)).tolist():
        kind = int(code[i, j])
        if kind in (5, 10):
            part = _level_offsets(z[i:i + 2, j:j + 2], level)
            part = part / np.abs(part).max()
            one, two = part[0, 0] * part[1, 1], part[0, 1] * part[1, 0]
            middle = one >= two if kind == 5 else one <= two     # the sign of the field in the saddle point
            two = ((T, R), (B, L)) if (kind == 5) == bool(middle) else ((L, T), (R, B))
        else:
            two = pairs[kind]
        # 補間には辺を結んだセルを使う。 / Interpolate in the cell that joined the edges.
        cell = i, j
        for p, q in two:
            p, q = edge(i, j, p), edge(i, j, q)
            links.setdefault(p, []).append((q, cell))
            links.setdefault(q, []).append((p, cell))

    def point(e):
        side, (i, j) = e % 2, divmod(e // 2, columns)
        v, w = z[i, j], z[i + 1, j] if side else z[i, j + 1]
        t = axis_fraction(level, v, w)
        return (j, i + t) if side else (j + t, i)
    out, used = [], set()
    for start in [e for e, to in links.items() if len(to) == 1] + list(links):       # open lines from their ends, then the closed ones
        if start in used:
            continue
        line, at = [(start, None)], start
        used.add(start)
        while True:
            onward = next(((e, cell) for e, cell in links[at] if e not in used), None)
            if onward is None:
                break
            line.append(onward)
            at, _ = onward
            used.add(at)
        if len(links[start]) == 2 and len(line) > 2:
            line.append(next(link for link in links[at] if link[0] == start))
        points = np.array([point(e) for e, _ in line])
        if fine > 1:
            points = np.concatenate([points[:1], *(
                _bend(z, level, cell, p, q, fine) for (_, cell), p, q in zip(line[1:], points[:-1], points[1:]))])
        out.append(points)
    return out


def _bend(z, level, cell, p, q, fine):
    """セル内の双線形等値線を細分する。 / Sample the bilinear isoline in *cell* up to and including *q*."""
    i, j = cell
    a, b, d, c = _level_offsets(z[i:i + 2, j:j + 2], level).ravel()
    k = a + c - b - d
    u, v = (p + (q - p) * (np.arange(1, fine + 1) / fine)[:, None] - (j, i)).T
    nx, ny = p[1] - q[1], q[0] - p[0]                            # from the straight piece sideways to the curve
    square, slope, off = k * nx * ny, (b - a + k * v) * nx + (d - a + k * u) * ny, a + (b - a) * u + (d - a) * v + k * u * v
    under = slope + np.copysign(np.sqrt(np.maximum(slope ** 2 - 4 * square * off, 0.0)), slope)
    step = np.divide(-2 * off, under, out=np.zeros_like(off), where=under != 0)
    out = np.clip(np.stack([u + step * nx, v + step * ny], 1), 0, 1) + (j, i)
    out[-1] = q
    return out


def _scale_colours(values, low, high):
    """RGB (0 to 255) of values: even steps from dark to light; with both signs two colours that meet at 0."""
    from imgio import apply_cmap
    if low < 0 < high:
        reach = max(-low, high)
        part, name = 0.5 + 0.5 * values / reach, "coolwarm"
    else:
        part, name = (values - low) / ((high - low) or 1.0), "viridis"
    rgb = np.asarray(apply_cmap(np.nan_to_num(np.clip(part, 0, 1)), name=name, vmin=0.0, vmax=1.0))
    return np.rint(rgb * 255).astype(np.uint8)


def _edges(places, count):
    """Borders of the cells: half way between the places."""
    if places is None:
        return np.arange(count + 1) + 0.5
    v = np.asarray(places)
    if count == 1:
        return np.array([v[0] - 0.5, v[0] + 0.5])
    middle = (v[1:] + v[:-1]) / 2
    return np.r_[2 * v[0] - middle[0], middle, 2 * v[-1] - middle[-1]]


def _grid_axis(places, count):
    """セル境界と節点 / Cell borders and nodes, in local coordinates if float spacing is too coarse."""
    nodes = np.asarray(places if places is not None else np.arange(1, count + 1), float)
    if places is not None:
        low, high = float(nodes[0]), float(nodes[-1])
        if count == 1 and abs(low) >= 2.0 ** 51:
            return np.array([-0.5, 0.5]), np.array([0.0]), True
        if count > 1:
            peak = max(abs(low), abs(high))
            if peak > 1e290 or high - low <= max(1e-290, peak * 1e-10):
                points = axis_fraction(nodes, low, high)
                return _edges(points, count), points, True
    return _edges(places, count), nodes, False


def _grid_ticks(look, span, room, places, nodes, local, wide=False, whole=False):
    """局所座標でも実座標を表示 / Label a rebased axis with the original coordinates."""
    if not local:
        return _ticks(look, *span, room, wide, whole)
    from fullseye_plot_draw import _minus
    from fullseye_view_chart_words import decimal
    step = max(1, math.ceil(len(nodes) * look.em * (8 if wide else 2.4) / max(room, 1)))
    at = sorted({*range(0, len(nodes), step), len(nodes) - 1})
    labels = [decimal(_plain(places[i]), look.lang) for i in at]
    return list(zip(nodes[at], _minus(labels)))


def _cells_of_pixels(edges, count):
    """For *count* pixels along an axis the cells ``first`` to ``last`` (one past it) that give the colour: the one in the middle of the pixel,
    or, where cells are narrower than a pixel, all whose middle lies in it. So no cell is left out."""
    cells, wide = edges.size - 1, (edges[-1] - edges[0]) / count
    first = np.clip(np.searchsorted(edges, edges[0] + (np.arange(count) + 0.5) * (edges[-1] - edges[0]) / count, "right") - 1, 0, cells - 1)
    last, narrow = first + 1, np.diff(edges) < wide * (1 - 1e-9)
    if narrow.any():
        of = np.clip(((edges[1:] + edges[:-1]) / 2 - edges[0]) / wide, 0, count - 1).astype(np.int64)
        a, b = np.searchsorted(of, np.arange(count)), np.searchsorted(of, np.arange(count), "right")
        several = (b - a > 1) | (b > a) & narrow[np.minimum(a, cells - 1)]
        first, last = np.where(several, a, first), np.where(several, b, last)
    return first, last


def _farthest(d, first, last):
    """Of the rows ``first`` to ``last`` of *d* the number farthest from 0, for each column. Missing only where all are."""
    if (last - first == 1).all():
        return d[first]
    d, at = np.concatenate([d, np.full((1, d.shape[1]), np.nan)]), np.stack([first, last], 1).ravel()
    up, down = np.fmax.reduceat(d, at)[::2], np.fmin.reduceat(d, at)[::2]
    return np.where(up >= -down, up, down)


def _draw_grid(view, scene, look, left, top, right, bottom):
    plot, em = view.plot, look.em
    z, contour = plot.fig["cells"], plot.kind == "contour"
    rows, columns = z.shape
    low, high = float(np.nanmin(z)), float(np.nanmax(z))
    given = plot.fig["again"]
    px, py = plot.options.get("x"), plot.options.get("y")
    ex, cx, local_x = _grid_axis(px, columns)
    ey, cy, local_y = _grid_axis(py, rows)
    if contour:                                                  # the lines live between the points
        xs, ys = (cx[0], cx[-1]), (cy[0], cy[-1])
    else:
        xs, ys = (ex[0], ex[-1]), (ey[0], ey[-1])
    upward = py is not None                                      # numbers grow upwards; a table is read from the top
    h = bottom - top - em * (3.2 if px is not None or given["series"] is None else 2.0)
    bar = _ticks(look, low, high if high > low else low + 1, h)
    row_names = given["names"] if py is None else None
    y_ticks = _grid_ticks(look, ys, h, py, cy, local_y, whole=not upward)
    texts = [look.fit(_one_line(n), em * 9) for n in row_names] if row_names else [t for _v, t in y_ticks]
    x0 = left + max(look.measure(t, em) for t in texts) + em * 0.8 + (0 if row_names else em * 1.7)
    named = bool(plot.quantity or plot.unit)
    x1 = right - max(look.measure(t, em) for _v, t in bar) - em * (4.8 if named else 3.2)
    column_names = [_one_line(s) for s in given["series"]] if px is None and given["series"] else None
    turned = bool(column_names) and max(min(look.measure(t, em), em * 9) for t in column_names) > (x1 - x0) / columns - em * 0.4
    if turned:
        h -= max(min(look.measure(t, em), em * 9) for t in column_names) - em * 0.8
    compact = view.frame.get("compact")
    if compact:
        x0, x1, h = left, right - em * 1.9, bottom - top
    elif h < em * 3 or x1 - x0 < em * 4:
        return
    x0, x1, top, h = float(math.ceil(x0)), float(math.floor(x1)), float(math.ceil(top)), float(math.floor(h) - 1)     # whole pixels: a file keeps the colour of each
    place = {"box": (x0, top, x1 - x0, h), "x": tuple(map(float, xs)), "y": tuple(map(float, ys if upward else ys[::-1])), "panel": 0, "edges": (ex, ey)}
    view.frame["panels"].append(place)
    # the picture: one colour for each cell, or bands between the lines
    wide, tall = max(2, min(MOST_PIXELS, int(x1 - x0))), max(2, min(MOST_PIXELS, int(h)))
    vx = xs[0] + (np.arange(wide) + 0.5) * (xs[1] - xs[0]) / wide
    vy = ys[0] + (np.arange(tall) + 0.5) * (ys[1] - ys[0]) / tall
    if contour:
        def places(at, c):
            i = np.clip(np.searchsorted(c, at, "right") - 1, 0, c.size - 2)
            return i, (at - c[i]) / (c[i + 1] - c[i])
        (i, s), (j, t) = places(vy, cy), places(vx, cx)
        s, t = s[:, None], t[None]
        field = (z[i][:, j] * (1 - s) + z[i + 1][:, j] * s) * (1 - t) + (z[i][:, j + 1] * (1 - s) + z[i + 1][:, j + 1] * s) * t
        ends = np.unique(np.r_[low, [v for v in (*plot.fig["levels"], 0.0) if low < v < high], high])       # 0 parts the two colours, line or not
        bands = (ends[1:] + ends[:-1]) / 2 if max(-low, high) <= _MAX_FLOAT / 2 else ends[1:] / 2 + ends[:-1] / 2
        shown = np.where(np.isnan(field), np.nan, bands[np.clip(np.searchsorted(ends, np.nan_to_num(field, nan=low), "right") - 1, 0, bands.size - 1)])
    else:
        r, c = _cells_of_pixels(ey, tall), _cells_of_pixels(ex, wide)
        if (r[1] - r[0]).max() == 1 == (c[1] - c[0]).max():
            shown = z[r[0]][:, c[0]]
        else:                                                    # several cells in a pixel: the one that differs most from the middle of all
            middle = float(np.nanmedian(z))
            shown = _farthest(_farthest(z - middle, *r).T, *c).T + middle
            view.frame["cells of pixels"] = r, c, middle
    pixels = np.full((tall, wide, 4), 255, np.uint8)
    pixels[:, :, :3] = _scale_colours(shown, low, high)
    ii, jj = np.nonzero(np.isnan(shown))
    pixels[ii, jj, :3] = np.where(((ii + jj) // 3 % 3 == 0)[:, None], 150, 215)      # missing: grey with strokes, no colour of the scale
    scene.image(x0, top, x1 - x0, h, pixels[::-1] if upward else pixels, smooth=False)
    if contour:
        busy = []
        fine = min(24, max(1, math.ceil(max((x1 - x0) / (columns - 1), h / (rows - 1)) / em)))
        for level in plot.fig["levels"]:
            for line in _contour_lines(z, level, fine):
                points = np.stack([view.to_x(place, np.interp(line[:, 0], np.arange(columns), cx)), view.to_y(place, np.interp(line[:, 1], np.arange(rows), cy))], 1)
                scene.line(points, "#ffffff", 2.6, 0.55)
                scene.line(points, "#111111", 1.1)
                text = _level_text(look, level, plot.fig["levels"])
                room = look.measure(text, em * 0.9)
                length = float(np.hypot(*np.diff(points, axis=0).T).sum())
                if length > room * 3.5:                          # its value, on a plate in the line
                    for k in (len(points) // 2, len(points) // 4, 3 * len(points) // 4, len(points) // 8):
                        qx, qy = points[k]
                        box = qx - room / 2 - 2, qy - em * 0.55, qx + room / 2 + 2, qy + em * 0.55
                        if box[0] > x0 and box[2] < x1 and box[1] > top and box[3] < top + h and not any(b[0] < box[2] and b[2] > box[0] and b[1] < box[3] and b[3] > box[1] for b in busy):
                            scene.rect(box[0], box[1], box[2] - box[0], box[3] - box[1], "#ffffff", 0.88)
                            scene.text(qx, qy, text, "#111111", em * 0.9, "center")
                            busy.append(box)
                            break
    elif rows * columns <= 900:                                  # the numbers, where they have room
        written = [[_number(view, look, v) if math.isfinite(v) else "–" for v in row] for row in z]
        need = max(look.measure(t, em) for row in written for t in row)
        bx, by = view.to_x(place, ex), view.to_y(place, ey)
        if np.abs(np.diff(bx)).min() > need + em * 0.4 and np.abs(np.diff(by)).min() > em * 1.3:
            ink = _scale_colours(z, low, high).astype(float) @ (0.299, 0.587, 0.114)
            for r in range(rows):
                for c in range(columns):
                    dark = ink[r, c] > 128 or math.isnan(z[r, c])
                    scene.text((bx[c] + bx[c + 1]) / 2, (by[r] + by[r + 1]) / 2, written[r][c], "#111111" if dark else "#ffffff", em, "center")
    if not compact:
        # scales
        if row_names:
            free = None
            for r, text in enumerate(texts):
                at = view.to_y(place, r + 1)
                if free is None or at - free > em * 1.05:
                    scene.text(x0 - em * 0.5, at, text, look.text, em, "right")
                    free = at
        else:
            free = -math.inf
            for value, text in _grid_ticks(look, ys, h, py, cy, local_y, whole=not upward):
                at = view.to_y(place, value)
                if local_y and abs(at - free) < em * 1.05:
                    continue
                scene.line([(x0 - em * 0.3, at), (x0, at)], look.muted, 1)
                scene.text(x0 - em * 0.5, at, text, look.muted, em, "right")
                free = at
            from fullseye_plot_words import word
            scene.text(left + em * 0.5, top + h / 2, "y" if upward else word("row", look.lang), look.text, em, "center", turn=True)
        if column_names:
            free = -1e9
            for c, name in enumerate(column_names):
                text, at = look.fit(name, em * 9), view.to_x(place, c + 1)
                need = em * 1.1 if turned else look.measure(text, em)
                if at - need / 2 > free:
                    if turned:
                        scene.text(at, top + h + em * 0.5 + look.measure(text, em) / 2, text, look.text, em, "center", turn=True)
                    else:
                        scene.text(at, top + h + em * 0.95, text, look.text, em, "center")
                    free = at + need / 2 + em * 0.1
        else:
            from fullseye_plot_words import word
            free = 0.0
            for value, text in _grid_ticks(look, xs, x1 - x0, px, cx, local_x, wide=True, whole=px is None):
                at = view.to_x(place, value)
                if local_x:
                    half = look.measure(text, em) / 2
                    if at - half < free or at + half > scene.size[0]:
                        continue
                    free = at + half + em * 0.3
                scene.line([(at, top + h), (at, top + h + em * 0.3)], look.muted, 1)
                scene.text(at, top + h + em * 1.05, text, look.muted, em, "center")
            scene.text((x0 + x1) / 2, top + h + em * 2.4, "x" if px is not None else word("column", look.lang), look.text, em, "center")
    # what the colours mean
    span = high - low
    # 極端な範囲でも中点を含める / Keep an exact middle sample in the overflow-safe ramp.
    mix = np.linspace(1, 0, 256 if math.isfinite(span) else 257)[:, None]
    ramp = low + mix * span if math.isfinite(span) else (1 - mix) * low + mix * high
    if contour:
        ramp = bands[np.clip(np.searchsorted(ends, ramp, "right") - 1, 0, bands.size - 1)]
    strip = np.full((*ramp.shape, 4), 255, np.uint8)
    strip[:, :, :3] = _scale_colours(ramp, low, high)
    bx = x1 + em * 0.9
    scene.image(bx, top, em, h, strip, smooth=False)
    if compact:
        return
    if high > low:
        for value, text in bar:
            at = top + h - axis_fraction(value, low, high) * h
            scene.line([(bx + em, at), (bx + em * 1.3, at)], look.muted, 1)
            scene.text(bx + em * 1.5, at, text, look.muted, em)
    else:
        scene.text(bx + em * 1.5, top + h / 2, _number(view, look, low), look.muted, em)
    if named:
        scene.text(right - em * 0.6, top + h / 2, look.fit(_label(view, look), h), look.text, em, "center", turn=True)


def _level_text(look, level, levels):
    from fullseye_view_chart_draw import tick_texts
    from fullseye_view_chart_words import decimal
    if len(levels) > 1 and level in levels:
        return tick_texts(levels, decimal=decimal(".", look.lang))[levels.index(level)].replace("-", "−")
    return decimal("%g" % level, look.lang).replace("-", "−")


# --------------------------------------------------------------------------- #
# from a place back to the numbers
# --------------------------------------------------------------------------- #
def _cell_at(view, place, x, y):
    """The cell of a grid under a place."""
    rows, columns = view.plot.fig["cells"].shape
    ex, ey = place["edges"]
    c = int(np.searchsorted(ex, view.from_x(place, x), "right")) - 1
    r = int(np.searchsorted(ey, view.from_y(place, y), "right")) - 1
    return r * columns + c if 0 <= r < rows and 0 <= c < columns else None


def at(view, place, x, y):
    """``(0, cell, 0)`` or ``None``."""
    if view.plot.kind in ("heatmap", "contour"):
        found = _cell_at(view, place, x, y)
        several = view.frame.get("cells of pixels")
        if found is not None and several:                        # the cell that gave the pixel its colour
            left, top, w, h = place["box"]
            (r, c, middle), z = several, view.plot.fig["cells"]
            down = (y - top) / h if place["y"][0] > place["y"][1] else 1 - (y - top) / h
            i, j = (min(max(0, int(p * v[0].size)), v[0].size - 1) for p, v in ((down, r), ((x - left) / w, c)))
            part = z[r[0][i]:r[1][i], c[0][j]:c[1][j]] - middle
            if part.size > 1 and np.isfinite(part).any():
                up, down = np.nanmax(part), np.nanmin(part)
                a, b = np.argwhere(part == (up if up >= -down else down))[0]     # as _farthest does: above and below equally far, the one above
                found = int((r[0][i] + a) * z.shape[1] + c[0][j] + b)
        return None if found is None else (0, found, 0)
    exact, near = [], []                                         # what is drawn there comes first, then what is close
    for order, (kind, g, cell) in enumerate(view.frame["hits"]):
        if kind == "area":
            if _inside(g, x, y):
                exact.append((1, 0.0, -order, cell))
            continue
        if kind == "dot":
            away = math.hypot(x - g[0], y - g[1])
            if len(g) > 3 and away <= g[3]:                      # the last bubble lies on top; of the small marks of a line the nearest is meant
                exact.append((0, 0.0 if view.plot.kind == "bubble" else away, -order, cell))
            elif away <= g[2] + 2:
                near.append((away, -order, cell))
            continue
        away = math.hypot(max(g[0] - x, 0.0, x - g[0] - g[2]), max(g[1] - y, 0.0, y - g[1] - g[3]))
        if away == 0:
            exact.append((1, 0.0, -order, cell))
        elif away <= 2:
            near.append((away, -order, cell))
    found = min(exact, default=None) or min(near, default=None)
    return None if found is None else (0, found[-1], 0)


def _inside(points, x, y):
    """Is the place in the polygon?"""
    a = np.asarray(points, np.float64)
    b = np.roll(a, -1, 0)
    cross = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        return bool(np.count_nonzero(cross & (x < (b[:, 0] - a[:, 0]) * (y - a[:, 1]) / (b[:, 1] - a[:, 1]) + a[:, 0])) % 2)


def rows_in(view, place, ax, bx, ay, by):
    """The cells in a frame of the mouse: bars that it touches, points in it."""
    if view.plot.kind in ("heatmap", "contour"):
        left, top, w, h = place["box"]
        ax, bx, ay, by = max(ax, left), min(bx, left + w), max(ay, top), min(by, top + h)
        one, two = _cell_at(view, place, ax + 1e-6, ay + 1e-6), _cell_at(view, place, bx - 1e-6, by - 1e-6)
        if one is None or two is None:
            return np.zeros(0, np.int64)
        columns = view.plot.fig["cells"].shape[1]
        (r0, c0), (r1, c1) = divmod(one, columns), divmod(two, columns)
        return (np.arange(min(r0, r1), max(r0, r1) + 1)[:, None] * columns + np.arange(min(c0, c1), max(c0, c1) + 1)).ravel()
    out = []
    for kind, g, cell in view.frame["hits"]:
        if kind == "rect" and g[0] < bx and g[0] + g[2] > ax and g[1] < by and g[1] + g[3] > ay:
            out.append(cell)
        elif kind == "dot" and ax <= g[0] <= bx and ay <= g[1] <= by:
            out.append(cell)
        elif kind == "area":
            m = np.mean(g, 0)
            if ax <= m[0] <= bx and ay <= m[1] <= by:
                out.append(cell)
    return np.unique(np.array(out, np.int64))


def draw_selection(view, scene, look, place, rows):
    chosen = set(rows.tolist())
    if view.plot.kind in ("heatmap", "contour"):
        count, columns = view.plot.fig["cells"].shape
        ex, ey = place["edges"]
        bx, by = view.to_x(place, ex), view.to_y(place, ey)
        left, top, w, h = place["box"]
        bx, by = np.clip(bx, left, left + w), np.clip(by, top, top + h)
        mask = np.zeros((count + 2, columns + 2), bool)
        r, c = np.divmod(rows, columns)
        mask[r + 1, c + 1] = True
        if rows.size <= 20000:                                   # one outline around cells that touch
            for i, j in np.argwhere(mask[1:, 1:-1] != mask[:-1, 1:-1]).tolist():
                scene.line([(bx[j], by[i]), (bx[j + 1], by[i])], look.mark, 2.4)
            for i, j in np.argwhere(mask[1:-1, 1:] != mask[1:-1, :-1]).tolist():
                scene.line([(bx[j], by[i]), (bx[j], by[i + 1])], look.mark, 2.4)
        return
    for kind, g, cell in view.frame["hits"]:
        if cell in chosen:
            if kind == "rect":
                scene.rect(*g, look.mark, 0.25, look.mark, 2.2)
            elif kind == "dot":
                scene.dot(g[0], g[1], g[2] + 2, None, look.mark, 2.4)
            else:
                scene.area(g, look.mark, 0.25)
                scene.line(np.r_[np.asarray(g), np.asarray(g)[:1]], look.mark, 2.2)


def tell(view, found, lang):
    from fullseye_plot_draw import number_text
    plot = view.plot
    r, c = divmod(found[1], plot.fig["cells"].shape[1])
    unit = " " + plot.unit if plot.unit else ""
    name, series = _one_line(plot.fig["names"][r]), _one_line(plot.fig["series"][c])
    options = plot.options
    if plot.kind in ("heatmap", "contour"):
        name = "y " + _plain(options["y"][r]) if options.get("y") else name
        series = "x " + _plain(options["x"][c]) if options.get("x") else series
    v = plot.fig["cells"][r, c]
    value = number_text(float(v), lang, 5) + unit if math.isfinite(v) else "–"
    if plot.kind == "bubble":
        return [name + (" · " + _one_line(options["by"][r]) if options.get("by") else ""),
                *("%s: %s" % (n, number_text(None if w is None else float(w), lang, 5)) for n, w in zip(plot.fig["axes"], (options["x"][r], options["y"][r], float(v))))]
    lines = [" · ".join(t for t in (name, series) if t), value]
    if plot.kind == "bar" and options.get("stacked") or plot.kind == "area" and plot.fig["cells"].shape[1] > 1:
        whole = np.abs(plot.fig["cells"][r])
        if math.isfinite(v) and np.nanmax(whole) > 0:
            lines.append("%.1f %%" % (100 * _part(abs(v), whole)))
    elif plot.kind in ("pie", "treemap") and math.isfinite(v):
        lines.append("%.1f %%" % (100 * _part(v, plot.values)))
    elif plot.kind == "waterfall":
        lines.append("%s … %s" % tuple(number_text(float(plot.fig["table"][k][r]), lang, 5) for k in ("from", "to")))
    return lines
