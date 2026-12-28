# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Charts of a table of numbers, for :mod:`fullseye_plot`: bars, areas, radar, pie, tree map, waterfall, two scales,
bubbles, heat map, contour lines. No Qt.

One number of the table is a *cell*: ``row * columns + column``. While a chart is drawn, every shape notes its cell in ``frame["hits"]``; a click,
a frame of the mouse and the selection use that list, so that there is one way back to the data for all kinds.
"""
from __future__ import annotations

import math

import numpy as np

KINDS = ("bar", "area", "radar", "pie", "treemap", "waterfall", "combo", "bubble", "heatmap", "contour")
FAMILIES = (("bar", "area", "radar", "pie", "treemap", "waterfall"), ("combo",), ("bubble",), ("heatmap", "contour"))
OPTIONS = ("series", "x", "y", "second", "stacked", "horizontal", "levels")
#: Which kinds take which of the options.
ONLY = {"x": ("bubble", "heatmap", "contour"), "y": ("bubble", "heatmap", "contour"), "second": ("combo",), "stacked": ("bar",), "horizontal": ("bar",),
        "levels": ("contour",), "by": ("bubble",), "series": tuple(k for k in KINDS if k != "bubble")}
MAX_SERIES, MAX_ROWS = 12, 400


# --------------------------------------------------------------------------- #
# what was given
# --------------------------------------------------------------------------- #
def _text(v):
    return " ".join(str(v).split())     # whole: cut names would join two series


def _table(data, value, names, series, kind):
    """``(rows x columns, names of the rows, names of the columns)``"""
    from fullseye_plot import _columns, _numbers, _numeric
    from fullseye_plot_groups import _as_written
    if isinstance(data, dict) and data and all(np.ndim(v) == 0 for v in data.values()) and names is None:
        return _numbers(list(data.values()))[:, None], [_text(k) for k in data], [""]        # {"January": 12, ...}
    table = _columns(data)
    if table is not None:
        if isinstance(names, str):
            if names not in table:
                raise ValueError("plot: the table has no column %r; it has %s" % (names, ", ".join(table)))
            found = names
        else:
            words = [k for k, c in table.items() if not _numeric(c) and all(v is None or isinstance(v, str) for v in np.asarray(c, dtype=object).tolist())]
            found = words[0] if names is None and len(words) == 1 else None                  # the one column of words names the rows
        wanted = [value] if isinstance(value, str) else list(value) if value is not None else [k for k, c in table.items() if k != found and _numeric(c)]
        if not wanted or any(k not in table for k in wanted):
            raise ValueError("plot: say with value= which columns hold the numbers; the table has %s" % ", ".join(table))
        parts = [_numbers(table[k], "column %r" % k) for k in wanted]
        if len({p.shape for p in parts}) != 1 or parts[0].ndim != 1:
            raise ValueError("plot: the columns have different lengths")
        if series is not None:
            raise ValueError("plot: the columns of a table have their names; series= goes with plain numbers")
        names = [_text(v) if v is not None else "" for v in np.asarray(_as_written(table[found]), dtype=object).tolist()] if found is not None else names
        values, series = np.stack(parts, 1), [_text(k) for k in wanted]
    else:
        if value is not None or isinstance(names, str):
            raise ValueError("plot: value= and names= name columns, but there is no table")
        values = _numbers(data)
        values = values[:, None] if values.ndim == 1 else values
        if values.ndim != 2:
            raise ValueError("plot: expected rows x columns of numbers, got %d dimensions" % values.ndim)
    rows, columns = values.shape
    names = None if names is None else [_text(n) for n in names]
    series = None if series is None else [_text(n) for n in series]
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
    if v.ndim != 1 or v.size != count or np.isnan(v).any() or not (np.diff(v) > 0).all():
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
    missing = np.nonzero(np.isnan(values).any(1))[0]
    if missing.size:
        fig["notes"].insert(0, ("missing values in rows: %s", _some(missing + 1)))
    count = values.shape[0]
    fig.update(names=names or [str(i + 1) for i in range(count)], series=series or [str(i + 1) if values.shape[1] > 1 else "" for i in range(values.shape[1])], count=count, cells=values)
    if not fig["table"]:
        fig["table"] = {name + " (value)" if name in ("number", "name") else name or "value": values[:, i] for i, name in enumerate(fig["series"])}
    fig["facts"] = [("n", int(np.isfinite(values).sum())), *fig["facts"]]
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
    rows, columns = values.shape
    if columns != 1:
        raise ValueError("plot: %s takes one column of numbers, got %d; bar takes several" % (kind, columns))
    v = values[:, 0]
    total = float(np.nansum(v))
    fig["facts"].append(("sum", total))
    if kind == "waterfall":
        if rows > 60:
            raise ValueError("plot: %d steps are too many for waterfall (at most 60)" % rows)
        after = np.cumsum(np.nan_to_num(v))
        fig["table"] = {(series or [""])[0] or "value": v, "from": np.r_[0.0, after[:-1]], "to": after}
        return
    if (v < 0).any():
        raise ValueError("plot: %s shows parts of a whole, so none may be negative (row %d); use bar" % (kind, int(np.nonzero(v < 0)[0][0])))
    if not total > 0:
        raise ValueError("plot: the sum is 0, so there are no shares")
    if rows > (24 if kind == "pie" else 300):
        raise ValueError("plot: %d parts are too many for %s; use bar or pareto" % (rows, kind))
    fig["table"] = {(series or [""])[0] or "value": v, "share_percent": 100 * v / total}
    zero = np.nonzero(v == 0)[0]
    if zero.size:
        fig["notes"].append(("rows with the value 0 are not seen: %s", _some(zero + 1)))
    if kind == "pie" and rows > 6:
        fig["notes"].append(("pie is hard to read: %s parts", str(rows)))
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
    if kind == "bar":
        if o["stacked"] == "percent" and negative:
            raise ValueError("plot: shares of 100 % need numbers from 0 on")
        if o["stacked"]:
            fig["how"] = "how bar percent" if o["stacked"] == "percent" else "how bar stacked"
            with np.errstate(invalid="ignore"):
                if o["stacked"] == "percent" and (np.nansum(values, 1) == 0).any():
                    fig["notes"].append(("rows with the sum 0 have no shares",))
    elif kind == "area":
        if rows < 2:
            raise ValueError("plot: an area needs at least 2 rows")
        if columns > 1:
            if negative:
                raise ValueError("plot: areas are stacked, so none may be negative; use bar")
            fig["how"] = "how area stacked"
            fig["notes"].append(("only the lowest area has a straight base",))
    elif kind == "radar":
        if rows < 3:
            raise ValueError("plot: a radar chart needs at least 3 rows (axes)")
        if negative:
            raise ValueError("plot: a radar chart starts at 0 in its middle, so none may be negative; use bar")
        if rows > 8 or columns > 3:
            fig["notes"].append(("radar is hard to read: %s axes, %s series", str(rows), str(columns)))
        top = np.nanmax(values, 1)
        if top.min() < top.max() / 20:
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
    if kind == "contour":
        from fullseye_view_chart_draw import ticks
        levels = o["levels"]
        if levels is None or isinstance(levels, (int, np.integer)) and not isinstance(levels, bool):
            if levels is not None and not 1 <= levels <= 50:
                raise ValueError("plot: levels is 1 to 50 lines, or their values, got %r" % (levels,))
            found = [v for v in ticks(low, high, levels or 8) if low < v < high]
        else:
            found = sorted({float(v) for v in np.asarray(levels, np.float64).ravel()})
            if not found or not all(math.isfinite(v) for v in found) or len(found) > 50:
                raise ValueError("plot: levels is 1 to 50 lines, or their values, got %r" % (levels,))
            outside = [v for v in found if not low < v < high]
            if outside:
                fig["notes"].append(("levels without a line: %s", ", ".join("%g" % v for v in outside[:8])))
        fig["levels"] = o["levels"] = found
    fig["how"] = "how %s" % kind if low >= 0 or high <= 0 else "how %s signed" % kind


def _bubble(data, o, fig):
    from fullseye_plot import _columns, _numbers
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
        raise ValueError("plot: the size of a bubble cannot be negative (row %d)" % int(np.nonzero(size < 0)[0][0]))
    if size.size > 5000 or not np.nanmax(size) > 0:
        raise ValueError("plot: bubble takes 1 to 5000 rows and at least one size above 0")
    for what, one in (("by", by), ("names", names)):
        if one is not None and len(one) != size.size:
            raise ValueError("plot: %d %s for %d rows" % (len(one), what, size.size))
    o["x"], o["y"] = ([None if math.isnan(v) else v for v in a.tolist()] for a in (x, y))
    o["by"] = None if by is None else [_text(v) for v in by]
    if by is not None and len(set(o["by"])) > MAX_SERIES:
        raise ValueError("plot: %d groups are too many colours (at most %d)" % (len(set(o["by"])), MAX_SERIES))
    fig["table"] = {"x": x, "y": y, "size": size}
    size = np.where(np.isnan(x) | np.isnan(y), np.nan, size)
    return size[:, None], None if names is None else [_text(n) for n in names], [""]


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


def _legend(scene, look, view, left, right, top, lines=(), joined=True):
    """Names of the series in rows; returns the height that was used. *lines*: series that are drawn as a line."""
    series = view.plot.fig["series"]
    if len(series) < 2 or "legend" in view.hidden:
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
    found = ticks(low, high, max(2, room / (look.em * (6 if wide else 2.4))), whole=whole)
    return list(zip(found, _minus(tick_texts(found, decimal=decimal(".", look.lang)))))


def _axis_range(low, high, gap=0.06):
    """From 0, with room beyond the last value."""
    low, high = min(0.0, low), max(0.0, high)
    room = (high - low or 1.0) * gap
    return low - room * (low < 0), high + room * (high > 0 or low == 0)


def _frame(view, scene, look, left, top, right, bottom, y_range, label, right_axis=None, percent=False):
    """Vertical scale, names of the rows below: ``(place, names are done)``. *right_axis*: ``(range, label)`` of a second scale."""
    em, names = look.em, view._names(look)
    count = len(names)
    wide = max(min(look.measure(t, em), em * 9) for t in names)
    slot = (right - left - em * 7) / (count + 0.2)
    turned = wide > slot - em * 0.5
    lines = wide + em * 0.6 if turned else em * 1.4
    below = lines + em * (1.9 if view._axis_word() else 0.5)
    h = bottom - top - below
    rows = _ticks(look, *y_range, h)
    other = _ticks(look, *right_axis[0], h) if right_axis else []
    x0 = left + em * 2.5 + max(look.measure(t, em) + em * 0.8 * percent for _v, t in rows)
    x1 = right - (max(look.measure(t, em) for _v, t in other) + em * 2.4 if other else em * 0.3)
    if h < em * 3 or x1 - x0 < em * 4:
        return None
    place = {"box": (x0, top, x1 - x0, h), "x": (0.4, count + 0.6), "y": y_range, "panel": 0}
    view.frame["panels"].append(place)
    scene.rect(*place["box"], look.plot)
    for value, text in rows:
        at = view.to_y(place, value)
        scene.line([(x0, at), (x1, at)], look.line, 1, 0.55)
        scene.text(x0 - em * 0.45, at, text + (" %" if percent else ""), look.muted, em, "right")
    scene.text(left + em * 0.5, top + h / 2, look.fit(label, h + em), look.text, em, "center", turn=True)
    if right_axis:
        side = {**place, "y": right_axis[0]}
        for value, text in other:
            at = view.to_y(side, value)
            scene.line([(x1, at), (x1 + em * 0.3, at)], look.muted, 1)
            scene.text(x1 + em * 0.5, at, text, look.muted, em)
        scene.text(right - em * 0.5, top + h / 2, look.fit(right_axis[1], h + em), look.text, em, "center", turn=True)
        scene.line([(x1, top), (x1, top + h)], look.muted, 1)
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
    """All numbers of a chart with the same decimals: as many as were given, but not more than the largest needs for 4 digits."""
    from fullseye_plot_draw import number_text
    from fullseye_view_chart_words import decimal
    fig = view.plot.fig
    if "decimals" not in fig:
        x = view.plot.values[np.isfinite(view.plot.values)]
        top = float(np.abs(x).max()) or 1.0
        most = max(0, 3 - math.floor(math.log10(top)))
        exact = next((d for d in range(most) if np.allclose(np.round(x, d), x, rtol=0, atol=1e-9 * top)), max(0, most - 1))
        fig["decimals"] = exact if exact < 7 and top < 1e7 else None
    if fig["decimals"] is None:
        return number_text(float(v), look.lang, 3)
    text = "%.*f" % (fig["decimals"], v)
    return decimal((text[1:] if text.startswith("-") and not float(text) else text).replace("-", "−"), look.lang)


def _parts(values, stacked):
    """``(low end, high end)`` of every bar. Stacked: positive ones upwards from 0, negative ones downwards."""
    v = np.nan_to_num(values)
    if stacked == "percent":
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
            elif not flat and w > room:
                scene.text(x + w / 2, y + h + em * 0.7 if values[r, c] < 0 else y - em * 0.7, text, look.text, em, "center")
    x, y, w, h = place["box"]
    if flat:
        zero = view.to_x(place, 0.0)
        scene.line([(zero, y), (zero, y + h)], look.muted, 1.2)
    else:
        _base(view, scene, look, place)


def _flat(view, scene, look, left, top, right, bottom, span, label, percent):
    """The frame for bars that lie: names at the left, the first row at the top."""
    em, names = look.em, view.plot.fig["names"]
    texts = [look.fit(n, min(em * 14, (right - left) * 0.35)) for n in names]
    x0, x1 = left + max(look.measure(t, em) for t in texts) + em * 0.8, right - em * 0.8
    h = bottom - top - em * 3.2
    if h < em * 3 or x1 - x0 < em * 4:
        return None
    place = {"box": (x0, top, x1 - x0, h), "x": span, "y": (len(names) + 0.6, 0.4), "panel": 0}
    view.frame["panels"].append(place)
    scene.rect(*place["box"], look.plot)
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
    a, b = _parts(values, columns > 1)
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
        for r in np.nonzero(whole)[0]:
            if xs[-1] - xs[0] > look.em * rows:
                _marker(scene, look, c, xs[r], high[r], look.em * 0.24)
            view.frame["hits"].append(("dot", (xs[r], high[r], look.em * 0.5), int(r) * columns + c))
    _base(view, scene, look, place)


def _draw_combo(view, scene, look, left, top, right, bottom):
    plot, em = view.plot, look.em
    values, series = plot.fig["cells"], plot.fig["series"]
    second = [i for i, s in enumerate(series) if s in plot.options["second"]]
    first = [i for i in range(len(series)) if i not in second]
    ranges = [_axis_range(float(np.nanmin(values[:, part])), float(np.nanmax(values[:, part])), 0.1) for part in (first, second)]
    down = min(0.75, max(-a / (b - a) for a, b in ranges))       # both zeros at the same height
    ranges = [(-max(b * down / (1 - down), -a) if down else 0.0, max(b, -a * (1 - down) / down) if down else b) for a, b in ranges]
    top += _legend(scene, look, view, left, right, top, second)
    view.frame["scales"] = ranges
    names = [", ".join(series[i] for i in part) for part in (first, second)]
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
            view.frame["hits"].append(("dot", (xs[r], ys[r], em * 0.6), int(r) * columns + c))
    _base(view, scene, look, place)


def _draw_radar(view, scene, look, left, top, right, bottom):
    plot, em = view.plot, look.em
    values, names = plot.fig["cells"], plot.fig["names"]
    rows, columns = values.shape
    top += _legend(scene, look, view, left, right, top, range(columns))
    texts = [look.fit(n, em * 9) for n in names]
    side = max(look.measure(t, em) for t in texts)
    radius = min((bottom - top) / 2 - em * 1.8, (right - left) / 2 - side - em)
    if radius < em * 3:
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
    for i, text in enumerate(texts):
        scene.line([(cx, cy), (cx + ux[i] * radius, cy + uy[i] * radius)], look.line, 1, 0.8)
        across = "center" if abs(ux[i]) < 0.15 else "left" if ux[i] > 0 else "right"
        scene.text(cx + ux[i] * (radius + em * 0.5), cy + uy[i] * (radius + em * 1.1), text, look.text, em, across)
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
    for value, text in rings:                                    # beside the first axis, over the areas
        wide = look.measure(text, em * 0.9)
        y = cy - radius * value / high
        scene.rect(cx + em * 0.35, y - em * 0.5, wide + em * 0.3, em, look.ground, 0.8)
        scene.text(cx + em * 0.5, y, text, look.muted, em * 0.9)


def _draw_waterfall(view, scene, look, left, top, right, bottom):
    """Every step begins where the last one ended; the bar at the end is the sum."""
    from fullseye_plot_words import word
    plot, em = view.plot, look.em
    v = plot.values
    after = np.cumsum(np.nan_to_num(v))
    before = np.r_[0.0, after[:-1]]
    view.frame["names"] = plot.fig["names"] + [word("sum", look.lang)]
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
        if look.measure(text, em) < slot - em * 0.2:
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
    if radius < em * 2:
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
    for s, spots in enumerate(sides):                            # the texts of a side move apart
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
            scene.text(tx, y, look.fit(plot.fig["names"][i], room) + tail, look.text, em, "left" if sign > 0 else "right")


def _squares(sizes, x, y, w, h):
    """Rectangles ``(x, y, w, h)`` with the areas of *sizes* (largest first), as near to squares as this simple rule gives them (Bruls,
    Huizing, van Wijk 2000)."""
    sizes = np.asarray(sizes, np.float64) * (w * h / float(np.sum(sizes)))
    out, i = [], 0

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
            x, w = x + thick, w - thick
        else:
            y, h = y + thick, h - thick
    return out


def _draw_treemap(view, scene, look, left, top, right, bottom):
    plot, em = view.plot, look.em
    v = np.nan_to_num(plot.values)
    order = [int(i) for i in np.argsort(-v, kind="stable") if v[i] > 0]
    if bottom - top < em * 3:
        return
    view.frame["panels"].append({"box": (left, top, right - left, bottom - top), "x": (0.0, 1.0), "y": (0.0, 1.0), "panel": 0})
    for k, (i, box) in enumerate(zip(order, _squares(v[order], left, top, right - left, bottom - top))):
        x, y, w, h = box
        scene.rect(x, y, w, h, _colour(look, k), 0.45, look.ground, 2.0)
        view.frame["hits"].append(("rect", box, i))
        rows = [plot.fig["names"][i], _number(view, look, v[i]) + (" " + plot.unit if plot.unit else ""), _share(v[i] / v.sum(), look)]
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
        old = plot.fig["series"]
        plot.fig["series"] = groups
        top += _legend(scene, look, view, left, right, top, range(len(groups)), False)
        plot.fig["series"] = old
    most = float(np.nanmax(size))
    big = min(right - left, bottom - top) * 0.075
    seen = np.isfinite(size)

    def span(v):
        a, b = float(v[seen].min()), float(v[seen].max())
        gap = (b - a or abs(a) or 1.0) * 0.14
        return a - gap, b + gap
    spans = span(x), span(y)
    names = [word(n, look.lang) if n in ("x", "y", "size") else n for n in plot.fig["axes"]]
    h = bottom - top - em * 3.2
    rows = _ticks(look, *spans[1], h)
    x0 = left + em * 2.5 + max(look.measure(t, em) for _v, t in rows)
    key = [v for v in (most, most / 4)]
    texts = [_number(view, look, v) for v in key]
    x1 = right - max(2 * big, *(look.measure(t, em) for t in texts), em * 4) - em * 1.2
    if h < em * 3 or x1 - x0 < em * 4:
        return
    place = {"box": (x0, top, x1 - x0, h), "x": spans[0], "y": spans[1], "panel": 0}
    view.frame["panels"].append(place)
    scene.rect(*place["box"], look.plot)
    for value, text in rows:
        at = view.to_y(place, value)
        scene.line([(x0, at), (x1, at)], look.line, 1, 0.55)
        scene.text(x0 - em * 0.45, at, text, look.muted, em, "right")
    for value, text in _ticks(look, *spans[0], x1 - x0, True):
        at = view.to_x(place, value)
        scene.line([(at, top), (at, top + h)], look.line, 1, 0.35)
        scene.text(at, top + h + em * 0.95, text, look.muted, em, "center")
    scene.text(left + em * 0.5, top + h / 2, look.fit(names[1], h), look.text, em, "center", turn=True)
    scene.text((x0 + x1) / 2, top + h + em * 2.4, look.fit(names[0], x1 - x0), look.text, em, "center")
    busy = []
    order = [i for i in np.argsort(-np.nan_to_num(size), kind="stable") if seen[i]]
    for i in order:                                              # the large ones first: no small one is hidden
        px, py, r = view.to_x(place, x[i]), view.to_y(place, y[i]), max(1.5, big * math.sqrt(size[i] / most))
        scene.dot(px, py, r, _colour(look, of[i]), look.ground, 1.2)
        if len(groups) > 1 and r > em * 0.4:
            _marker_hole(scene, look, of[i], px, py, em * 0.2)
        view.frame["hits"].append(("dot", (px, py, max(r, em * 0.4)), int(i)))
    if plot.fig["again"]["names"] and size.size <= 40:
        spots = [h[1] for h in view.frame["hits"]]
        for i, (px, py, r) in zip(order, spots):
            text = look.fit(plot.fig["names"][i], em * 9)
            wide = look.measure(text, em)
            for tx, ty in ((px + r + em * 0.3, py), (px - r - em * 0.3 - wide, py), (px - wide / 2, py - r - em * 0.7), (px - wide / 2, py + r + em * 0.7)):
                box = tx, ty - em * 0.5, tx + wide, ty + em * 0.5
                if box[0] > x0 and box[2] < x1 and box[1] > top and box[3] < top + h and not any(b[0] < box[2] and b[2] > box[0] and b[1] < box[3] and b[3] > box[1] for b in busy) \
                        and not any((s[0], s[1]) != (px, py) and box[0] < s[0] + s[2] and box[2] > s[0] - s[2] and box[1] < s[1] + s[2] and box[3] > s[1] - s[2] for s in spots):
                    scene.text(tx, ty, text, look.text, em)
                    busy.append(box)
                    break
    cx, at = x1 + em * 0.8 + big, top + em * 0.7                 # what a size looks like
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
def _contour_lines(z, level):
    """The lines where the field *z* (linear between its points) has the value *level*: arrays of ``(column, row)``; closed ones end where they
    begin. A cell with a missing corner has no line; in a saddle the mean of the four corners decides."""
    z = np.asarray(z, np.float64)
    high = z >= level
    a, b, c, d = high[:-1, :-1], high[:-1, 1:], high[1:, 1:], high[1:, :-1]
    code = a * 1 + b * 2 + c * 4 + d * 8
    code[~np.isfinite(z[:-1, :-1] + z[:-1, 1:] + z[1:, 1:] + z[1:, :-1])] = 0
    rows, columns = z.shape
    T, R, B, L = range(4)                                        # the sides of a cell
    pairs = {1: ((L, T),), 2: ((T, R),), 3: ((L, R),), 4: ((R, B),), 6: ((T, B),), 7: ((L, B),), 8: ((B, L),), 9: ((T, B),), 11: ((R, B),), 12: ((L, R),), 13: ((T, R),), 14: ((L, T),)}
    links = {}

    def edge(i, j, side):                                        # one number for a side, the same from both cells
        return 2 * ((i + (side == B)) * columns + j + (side == R)) + (side in (L, R))
    for i, j in np.argwhere((code > 0) & (code < 15)).tolist():
        kind = int(code[i, j])
        if kind in (5, 10):
            middle = z[i:i + 2, j:j + 2].mean() >= level
            two = ((T, R), (B, L)) if (kind == 5) == bool(middle) else ((L, T), (R, B))
        else:
            two = pairs[kind]
        for p, q in two:
            p, q = edge(i, j, p), edge(i, j, q)
            links.setdefault(p, []).append(q)
            links.setdefault(q, []).append(p)

    def point(e):
        side, (i, j) = e % 2, divmod(e // 2, columns)
        v, w = z[i, j], z[i + 1, j] if side else z[i, j + 1]
        t = (level - v) / (w - v)
        return (j, i + t) if side else (j + t, i)
    out, used = [], set()
    for start in [e for e, to in links.items() if len(to) == 1] + list(links):       # open lines from their ends, then the closed ones
        if start in used:
            continue
        line, at = [start], start
        used.add(start)
        while True:
            onward = next((e for e in links[at] if e not in used), None)
            if onward is None:
                break
            line.append(onward)
            used.add(onward)
            at = onward
        if len(links[start]) == 2 and len(line) > 2:
            line.append(start)
        out.append(np.array([point(e) for e in line]))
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


def _draw_grid(view, scene, look, left, top, right, bottom):
    plot, em = view.plot, look.em
    z, contour = plot.fig["cells"], plot.kind == "contour"
    rows, columns = z.shape
    low, high = float(np.nanmin(z)), float(np.nanmax(z))
    given = plot.fig["again"]
    px, py = plot.options.get("x"), plot.options.get("y")
    ex, ey = _edges(px, columns), _edges(py, rows)
    if contour:                                                  # the lines live between the points
        cx, cy = np.asarray(px if px is not None else np.arange(1, columns + 1), float), np.asarray(py if py is not None else np.arange(1, rows + 1), float)
        xs, ys = (cx[0], cx[-1]), (cy[0], cy[-1])
    else:
        xs, ys = (ex[0], ex[-1]), (ey[0], ey[-1])
    upward = py is not None                                      # numbers grow upwards; a table is read from the top
    h = bottom - top - em * (3.2 if px is not None or given["series"] is None else 2.0)
    bar = _ticks(look, low, high if high > low else low + 1, h)
    row_names = given["names"] if py is None else None
    texts = [look.fit(n, em * 9) for n in row_names] if row_names else [t for _v, t in _ticks(look, *ys, h, whole=not upward)]
    x0 = left + max(look.measure(t, em) for t in texts) + em * 0.8 + (0 if row_names else em * 1.7)
    named = bool(plot.quantity or plot.unit)
    x1 = right - max(look.measure(t, em) for _v, t in bar) - em * (4.8 if named else 3.2)
    column_names = given["series"] if px is None else None
    turned = bool(column_names) and max(min(look.measure(t, em), em * 9) for t in column_names) > (x1 - x0) / columns - em * 0.4
    if turned:
        h -= max(min(look.measure(t, em), em * 9) for t in column_names) - em * 0.8
    if h < em * 3 or x1 - x0 < em * 4:
        return
    place = {"box": (x0, top, x1 - x0, h), "x": tuple(map(float, xs)), "y": tuple(map(float, ys if upward else ys[::-1])), "panel": 0}
    view.frame["panels"].append(place)
    # the picture: one colour for each cell, or bands between the lines
    wide, tall = max(2, min(1600, int(x1 - x0))), max(2, min(1600, int(h)))
    vx = xs[0] + (np.arange(wide) + 0.5) * (xs[1] - xs[0]) / wide
    vy = ys[0] + (np.arange(tall) + 0.5) * (ys[1] - ys[0]) / tall
    if contour:
        def places(at, c):
            i = np.clip(np.searchsorted(c, at, "right") - 1, 0, c.size - 2)
            return i, (at - c[i]) / (c[i + 1] - c[i])
        (i, s), (j, t) = places(vy, cy), places(vx, cx)
        s, t = s[:, None], t[None]
        field = (z[i][:, j] * (1 - s) + z[i + 1][:, j] * s) * (1 - t) + (z[i][:, j + 1] * (1 - s) + z[i + 1][:, j + 1] * s) * t
        ends = np.r_[low, [v for v in plot.fig["levels"] if low < v < high], high]
        bands = (ends[1:] + ends[:-1]) / 2
        shown = np.where(np.isnan(field), np.nan, bands[np.clip(np.searchsorted(ends, np.nan_to_num(field, nan=low), "right") - 1, 0, bands.size - 1)])
    else:
        shown = z[np.clip(np.searchsorted(ey, vy, "right") - 1, 0, rows - 1)][:, np.clip(np.searchsorted(ex, vx, "right") - 1, 0, columns - 1)]
    pixels = np.full((tall, wide, 4), 255, np.uint8)
    pixels[:, :, :3] = _scale_colours(shown, low, high)
    ii, jj = np.nonzero(np.isnan(shown))
    pixels[ii, jj, :3] = np.where(((ii + jj) // 3 % 3 == 0)[:, None], 150, 215)      # missing: grey with strokes, no colour of the scale
    scene.image(x0, top, x1 - x0, h, pixels[::-1] if upward else pixels, smooth=False)
    if contour:
        busy = []
        for level in plot.fig["levels"]:
            for line in _contour_lines(z, level):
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
    # scales
    if row_names:
        free = None
        for r, text in enumerate(texts):
            at = view.to_y(place, r + 1)
            if free is None or at - free > em * 1.05:
                scene.text(x0 - em * 0.5, at, text, look.text, em, "right")
                free = at
    else:
        for value, text in _ticks(look, *ys, h, whole=not upward):
            at = view.to_y(place, value)
            scene.line([(x0 - em * 0.3, at), (x0, at)], look.muted, 1)
            scene.text(x0 - em * 0.5, at, text, look.muted, em, "right")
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
        for value, text in _ticks(look, *xs, x1 - x0, True, whole=px is None):
            at = view.to_x(place, value)
            scene.line([(at, top + h), (at, top + h + em * 0.3)], look.muted, 1)
            scene.text(at, top + h + em * 1.05, text, look.muted, em, "center")
        scene.text((x0 + x1) / 2, top + h + em * 2.4, "x" if px is not None else word("column", look.lang), look.text, em, "center")
    # what the colours mean
    ramp = low + (np.arange(256)[::-1, None] + 0.5) / 256 * (high - low)
    if contour:
        ramp = bands[np.clip(np.searchsorted(ends, ramp, "right") - 1, 0, bands.size - 1)]
    strip = np.full((256, 1, 4), 255, np.uint8)
    strip[:, :, :3] = _scale_colours(ramp, low, high)
    bx = x1 + em * 0.9
    scene.image(bx, top, em, h, strip, smooth=False)
    if high > low:
        for value, text in bar:
            at = top + h - (value - low) / (high - low) * h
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
    options, (rows, columns) = view.plot.options, view.plot.fig["cells"].shape
    c = int(np.searchsorted(_edges(options.get("x"), columns), view.from_x(place, x), "right")) - 1
    r = int(np.searchsorted(_edges(options.get("y"), rows), view.from_y(place, y), "right")) - 1
    return r * columns + c if 0 <= r < rows and 0 <= c < columns else None


def at(view, place, x, y):
    """``(0, cell, 0)`` or ``None``."""
    if view.plot.kind in ("heatmap", "contour"):
        found = _cell_at(view, place, x, y)
        return None if found is None else (0, found, 0)
    for kind, g, cell in reversed(view.frame["hits"]):
        if kind == "rect" and g[0] <= x <= g[0] + g[2] and g[1] - 2 <= y <= g[1] + g[3] + 2 or kind == "dot" and math.hypot(x - g[0], y - g[1]) <= g[2] + 2 \
                or kind == "area" and _inside(g, x, y):
            return 0, cell, 0
    return None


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
        options, (count, columns) = view.plot.options, view.plot.fig["cells"].shape
        bx, by = (view.to_x(place, _edges(options.get("x"), columns)), view.to_y(place, _edges(options.get("y"), count)))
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
    name, series = plot.fig["names"][r], plot.fig["series"][c]
    options = plot.options
    if plot.kind in ("heatmap", "contour"):
        name = "y %g" % options["y"][r] if options.get("y") else name
        series = "x %g" % options["x"][c] if options.get("x") else series
    v = plot.fig["cells"][r, c]
    value = number_text(float(v), lang, 5) + unit if math.isfinite(v) else "–"
    if plot.kind == "bubble":
        return [name + (" · " + options["by"][r] if options.get("by") else ""),
                *("%s: %s" % (n, number_text(None if w is None else float(w), lang, 5)) for n, w in zip(plot.fig["axes"], (options["x"][r], options["y"][r], float(v))))]
    lines = [" · ".join(t for t in (name, series) if t), value]
    if plot.kind == "bar" and options.get("stacked") or plot.kind == "area" and plot.fig["cells"].shape[1] > 1:
        total = float(np.nansum(np.abs(plot.fig["cells"][r])))
        if total:
            lines.append("%.1f %%" % (100 * abs(v) / total))
    elif plot.kind in ("pie", "treemap") and math.isfinite(v):
        lines.append("%.1f %%" % (100 * v / float(np.nansum(plot.values))))
    elif plot.kind == "waterfall":
        lines.append("%s … %s" % tuple(number_text(float(plot.fig["table"][k][r]), lang, 5) for k in ("from", "to")))
    return lines
