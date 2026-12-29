# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Charts of measured values for inspection and process reports: control charts and the histogram with its specification limits.

:func:`plot` is the one door; the kind of chart is an argument::

    p = fullseye.plot(values, "individuals")              # or "xbar_r", "ewma", "cusum", "capability"
    p.outside                                             # [{"row": 17, "number": 18, "panel": "x", "reasons": ["above the upper limit"]}, ...]
    p.table                                               # the numbers of the chart, one column per name
    p.save("chart.png")                                   # also .svg, .csv, .json, .xlsx, .docx, .pptx
    fullseye.show(p)                                      # a window: a click on a point tells its row and shows its picture

The numbers are computed here and nowhere else (the limits by :mod:`spc`); :mod:`fullseye_plot_draw` only draws them, so the picture, the
window, the table and the Office file cannot differ. Rows count from 0 as in Python; the *number* that is written in a chart counts from 1.
"""
from __future__ import annotations

from _data_kind import kind_keywords as _kind_keywords

import copy
import math
import os
import re

import numpy as np

import fullseye_plot_more as more

CONTROL = ("individuals", "xbar_r", "ewma", "cusum", "capability")
GROUPED = ("box", "errorbar", "pareto")                           # fullseye_plot_groups
MORE = more.KINDS                                                # fullseye_plot_more: a table of numbers
KINDS = CONTROL + GROUPED + MORE
FAMILIES = (CONTROL, ("box", "errorbar"), ("pareto",), *more.FAMILIES)           # a window turns the same values into another chart of the family
RULES = ("limits", "western_electric", "nelson")
MAX_ROWS = 200_000
MAX_PICTURES = 2_000
FILES = (".csv", ".tsv")
THUMB = 480                                                      # longest side of a picture that goes to the window
#: What ``fullseye.show(values, kind="individuals", ...)`` takes; the same words as :func:`plot`.
OPTIONS = ("value", "by", "error", "most", "names", "subgroup", "lsl", "usl", "target", "sigma", "baseline", "exclude", "rules", "lam", "width", "k", "h", "bins", "quantity",
           "unit", "images", "image", "regions", "encoding", "delimiter", "decimal", "header", "skip_footer", *more.OPTIONS)
#: Settings that only some kinds have; with another kind they are refused, not ignored.
_ONLY = {**more.ONLY, "by": (*GROUPED, "bubble"), "error": ("errorbar",), "most": ("pareto",), "subgroup": CONTROL, "baseline": CONTROL, "exclude": CONTROL,
         "rules": ("individuals", "xbar_r"), "lam": ("ewma",), "width": ("ewma",), "k": ("cusum",), "h": ("cusum",), "bins": ("capability",),
         "sigma": ("ewma", "cusum", "individuals", "capability")}
#: How often a chart of 25 points has a mark although nothing has changed: per cent, for normal values and known limits (simulated).
FALSE_ALARM = {"limits": 6, "western_electric": 22, "nelson": 26}
#: The number that the authors gave to each pattern: bit -> number.
RULE_NUMBERS = {"western_electric": {1: 1, 2: 1, 64: 2, 128: 3, 4: 4}, "nelson": {1: 1, 2: 1, 8: 2, 16: 3, 32: 4, 64: 5, 128: 6, 256: 7, 512: 8}}
_DEFAULT = {"rules": "limits", "lam": 0.2, "width": 3.0, "k": 0.5, "h": 5.0}

#: Why a point is marked: bit -> word (``fullseye_plot_words``).
REASONS = {1: "above the upper limit", 2: "below the lower limit", 4: "8 in a row on one side", 8: "9 in a row on one side",
           16: "6 in a row rising or falling", 32: "14 in a row alternating", 64: "2 of 3 beyond 2 sigma", 128: "4 of 5 beyond 1 sigma",
           256: "15 in a row within 1 sigma", 512: "8 in a row beyond 1 sigma"}


def reasons_of(bits):
    """The words for the bits of one point."""
    return [text for bit, text in REASONS.items() if int(bits) & bit]


# --------------------------------------------------------------------------- #
# what was given
# --------------------------------------------------------------------------- #
class _FileColumns(dict):
    """The columns of a file, with a gap where a word stood for a missing number. ``read``: how it was read, for the facts; ``said``: notes about
    guesses; ``missing``: {column: {word: how often}}; ``units``: {column: unit}."""

    read, said, missing, units = None, (), {}, {}

    def measured(self, name):
        """The column was chosen for its numbers: when it has only words for a missing one (a probe that was off), these are gaps."""
        from fullseye_view_text import _is_no_value
        words = [t.strip() for t in self[name].texts]
        if any(words) and all(map(_is_no_value, words)):
            gaps = _Column([None] * len(words))
            gaps.texts = self[name].texts
            self[name] = gaps
            self.missing = {**self.missing, name: {w: words.count(w) for w in dict.fromkeys(words) if w}}
            if self.read:
                self.read = {**self.read, "missing": {**self.read.get("missing", {}), name: self.missing[name]}}


class _Column(list):
    """A column of a file; ``texts`` are its cells as they stand there."""

    texts = ()


def _file(data, **reading):
    """The columns of a .csv or .tsv file (read as the table window reads it, :func:`fullseye_view_text.table_columns`); else *data*."""
    reading = {k: v for k, v in reading.items() if v is not None}
    if not isinstance(data, (str, os.PathLike)):
        if reading:
            raise ValueError("plot: %s says how a file is read; these values are here already" % next(iter(reading)))
        return data
    path = os.path.abspath(os.path.expanduser(os.fspath(data)))
    if not path.lower().endswith(FILES):
        raise ValueError("plot: a text has to be the name of a .csv or .tsv file, got %r" % os.path.basename(path))
    from fullseye_view_text import _unit, reading_facts, reading_notes, table_columns
    names, cells, words = table_columns(path, **reading)
    if not cells or not len(cells[0]):
        raise ValueError("plot: %s has no rows" % os.path.basename(path))
    if len(set(names)) != len(names):
        raise ValueError("plot: %s has two columns with the same name" % os.path.basename(path))
    out = _FileColumns()
    for name, column in zip(names, cells):
        out[name] = _Column(None if isinstance(v, str) and (name in words.get("missing", ()) or not v.strip()) else v for v in column)
        if any(isinstance(v, str) for v in out[name]):
            out[name] = _Column(column)                          # words: a cell without one stays an empty name
        out[name].texts = list(getattr(column, "texts", None) or column)
    out.read, out.missing, out.said = reading_facts(words), words.get("missing", {}), reading_notes(words)
    out.units = {n: _unit(u) for n, u in words.get("units", {}).items()}
    if words.get("unguarded"):
        out.said.append(("read without the ' before a formula: %s", ", ".join(words["unguarded"][:4])))
    return out


def _columns(data):
    """*data* as {name: column} when it is a table (dict of columns, list of dicts, DataFrame), else ``None``."""
    if hasattr(data, "columns") and hasattr(data, "to_dict"):
        return {str(c): np.asarray(data[c]) for c in data.columns}
    if isinstance(data, dict):
        out = {str(k): v for k, v in data.items()}
        if len(out) != len(data):
            raise ValueError("plot: two columns of the table have the same name")
        return out
    if isinstance(data, (list, tuple)) and data and all(isinstance(r, dict) for r in data):
        return {str(k): [r.get(k) for r in data] for k in dict.fromkeys(k for r in data for k in r)}
    return None


_SUMS = {"total", "totals", "grandtotal", "subtotal", "sum", "合計", "計", "総計", "総合計", "小計", "合计", "总计", "总和", "小计", "總計", "總和", "합계", "총계", "총합", "소계",
         "gesamt", "gesamtsumme", "insgesamt", "summe", "zwischensumme", "somme", "totalgénéral", "soustotal"}


def _sums(data, *names, columns_are_groups=False):
    """``(rows, count, note)`` of the rows (or groups) that have the name of a sum, wherever they stand, or ``None``. They count as every other
    value; nobody may miss that. The names are looked for in the columns that were chosen for them; without a choice, in every column of words."""
    table = _columns(data)
    columns = [list(n) for n in names if n is not None and not isinstance(n, str)]
    texts = lambda c: np.asarray(getattr(c, "texts", None) or c, dtype=object).tolist()   # noqa: E731
    if table and (columns_are_groups or all(np.ndim(c) == 0 for c in table.values())):           # {"dent": 5, "Total": 17}
        columns.append(list(table))
    elif table:
        chosen = [n for n in names if isinstance(n, str)]
        columns += [texts(c) for k, c in table.items() if np.ndim(c) == 1 and (k in chosen if chosen or columns else not _numeric(c))]
    for column in columns:
        rows = [i for i, v in enumerate(column) if isinstance(v, str) and "".join(re.split(r"[\s:：.-]+", v)).casefold() in _SUMS]
        if rows and 2 * len(rows) <= len(column):                # more than that: it is the name of a quantity
            clean = [" ".join(column[i].split()) for i in rows]
            if rows == [len(column) - 1]:
                return rows, len(column), ("the last row %s counts as a value", clean[0])
            return rows, len(column), ("rows with the name of a sum count as values: %s",
                                       ", ".join("%d “%s”" % (i + 1, c) for i, c in zip(rows[:4], clean)) + (" … (%d)" % len(rows) if len(rows) > 4 else ""))
    return None


def _counted(sums, values):
    """The rows of *values* that belong to those of :func:`_sums` and hold a number."""
    rows, count, _note = sums
    size, rest = divmod(values.size, count)
    if rest or not size:                                         # groups of different sizes
        return rows
    return [i for i in rows if np.isfinite(values[i * size:(i + 1) * size]).any()]


def _said_columns(*wanted):
    """The names of columns among the arguments: each a name, a list of names or something else."""
    return [n for w in wanted for n in ([w] if isinstance(w, str) else w if isinstance(w, (list, tuple)) else ()) if isinstance(n, str)]


def _about_file(file, used, said, unit, column=""):
    """``(notes, unit)`` for a chart of the columns *used*: words that stood for a missing number, and the unit of the file when all have the same."""
    lost = ["%s × %d%s" % (w, n, " (%s)" % c if len(used) > 1 else "") for c in used for w, n in file.missing.get(c, {}).items()]
    if lost:
        said = [*said, ("no number in the file: %s", ", ".join(lost[:4]) + (" …" if len(lost) > 4 else ""))]
    found = {file.units.get(c, "") for c in used}
    column = column or (used[0] if len(used) == 1 else "")
    if not unit and len(found) == 1 and not (column and re.search(r"[\[(]%s[\])]" % re.escape(next(iter(found))), column)):
        unit = next(iter(found))
    return said, unit


def _numeric(column):
    """Numbers, possibly with gaps?"""
    found = [v for v in np.asarray(column, dtype=object).ravel().tolist() if v is not None]
    return bool(found) and all(isinstance(v, (int, float, np.number)) and not isinstance(v, bool) for v in found)


def _numbers(values, what="values", empty=False):
    """float64 with NaN where a value is missing. Infinite values, words, true/false and complex numbers are refused, and only missing
    values unless *empty*."""
    if isinstance(values, np.ma.MaskedArray):                    # masked: missing. True and false stay what they are, and are refused below
        values = values.astype(np.float64).filled(np.nan) if values.dtype.kind in "iuf" else values.astype(object).filled(None)
    if isinstance(values, (list, tuple)) and any(isinstance(v, (bool, np.bool_)) for one in values for v in (one if isinstance(one, (list, tuple)) else (one,))):
        raise ValueError("plot: %s has true or false among its numbers" % what)
    try:
        raw = np.asarray(values)
    except ValueError:
        raise ValueError("plot: %s has rows of different lengths" % what) from None
    if raw.dtype.kind == "O":
        if any(isinstance(v, (bool, np.bool_, str, bytes, complex)) for v in raw.ravel()):
            raise ValueError("plot: %s has values that are no numbers" % what)
        try:
            raw = np.array([np.nan if v is None else float(v) for v in raw.ravel()], np.float64).reshape(raw.shape)
        except (TypeError, ValueError):
            raise ValueError("plot: %s has values that are no numbers, or rows of different lengths" % what) from None
    if raw.dtype.kind not in "iuf":
        raise ValueError("plot: %s has to be numbers, got %s" % (what, raw.dtype))
    out = raw.astype(np.float64)
    if out.size == 0:
        raise ValueError("plot: %s is empty" % what)
    if np.isinf(out).any():
        row = int(np.argwhere(np.isinf(out))[0, 0]) + 1 if out.ndim else 1
        raise ValueError("plot: %s has infinite values (row %d)" % (what, row))
    if np.isnan(out).all() and not empty:
        raise ValueError("plot: %s has no finite value" % what)
    return out


def _given(data, value, names, subgroup):
    """``(values 1-D, size of a subgroup or None, names or None, name of the column)``"""
    table, title = _columns(data), ""
    if table is not None:
        if value is None:
            usable = [k for k, c in table.items() if k != names and _numeric(c)]
            if len(usable) != 1:
                raise ValueError("plot: say which column with value=; the table has %s" % ", ".join(table))
            value = usable[0]
        for key in (value, *([names] if isinstance(names, str) else [])):
            if key not in table:
                raise ValueError("plot: the table has no column %r; it has %s" % (key, ", ".join(table)))
        values, title = _numbers(table[value], "column %r" % value), str(value)
        names = (getattr(table[names], "texts", None) or table[names]) if isinstance(names, str) else names
    else:
        if value is not None:
            raise ValueError("plot: value= names a column of a table; these are plain numbers")
        if isinstance(names, str):
            raise ValueError("plot: names= is a list with one name per point (or the name of a column of a table)")
        values = _numbers(data)
    if values.ndim == 2:
        if subgroup is not None and subgroup != values.shape[1]:
            raise ValueError("plot: the rows have %d values, but subgroup=%r" % (values.shape[1], subgroup))
        subgroup = values.shape[1]
        if subgroup > 25 and values.shape[0] > 25:
            raise ValueError("plot: %d x %d numbers look like a picture; show it with fullseye.show(x)" % values.shape)
    elif values.ndim != 1:
        raise ValueError("plot: expected a row of values, or subgroups x values, got %d dimensions" % values.ndim)
    if subgroup is not None:
        if isinstance(subgroup, bool) or not isinstance(subgroup, (int, np.integer)) or subgroup < 1:
            raise ValueError("plot: subgroup is the number of values in a subgroup (a whole number), got %r" % (subgroup,))
        subgroup = int(subgroup)
    values = values.ravel()
    if values.size > MAX_ROWS:
        raise ValueError("plot: %d values are too many for one chart (at most %d)" % (values.size, MAX_ROWS))
    if names is not None:
        names = [str(n) for n in names]
    return values, subgroup, names, title


def _limit(value, what, positive=False):
    if value is None:
        return None
    if isinstance(value, (bool, str)) or not np.isscalar(value) or not math.isfinite(value) or positive and value <= 0:
        raise ValueError("plot: %s has to be a %snumber, got %r" % (what, "positive " if positive else "", value))
    return float(value)


# --------------------------------------------------------------------------- #
# control charts
# --------------------------------------------------------------------------- #
def run_rules(x, centre, sigma, rules):
    """The bits of :data:`REASONS` for patterns inside the limits. A missing value ends a pattern.

    ``"western_electric"`` (Western Electric 1956) and ``"nelson"`` (Nelson 1984, eight tests). The last point of a pattern gets the mark,
    and for "2 of 3" and "4 of 5" only a point that lies out there itself. These two need three (five) present points in a row."""
    x = np.asarray(x, np.float64)
    bits = np.zeros(x.size, np.int64)
    if rules not in RULES:
        raise ValueError("plot: rules is %s, got %r" % (", ".join(RULES), rules))
    if rules == "limits" or x.size == 0:
        return bits
    z = (x - centre) / sigma

    def full(condition, length):                                 # all of the last *length* fulfil it
        return np.convolve(condition, np.ones(length, np.int64))[:condition.size] >= length

    def part(condition, need, length):
        return (np.convolve(condition, np.ones(length, np.int64))[:condition.size] >= need) & condition & full(np.isfinite(x), length)
    with np.errstate(invalid="ignore"):
        for side in (z, -z):
            bits[part(side > 2, 2, 3)] |= 64
            bits[part(side > 1, 4, 5)] |= 128
            run, bit = (8, 4) if rules == "western_electric" else (9, 8)
            bits[full(side > 0, run)] |= bit
            if rules == "nelson" and x.size > 1:
                bits[1:][full(np.diff(side) > 0, 5)] |= 16       # six points are five steps
        if rules == "nelson":
            if x.size > 2:
                step = np.diff(x)
                bits[2:][full(np.sign(step[1:]) * np.sign(step[:-1]) < 0, 12)] |= 32               # fourteen points are thirteen steps with twelve turns
            bits[full(np.abs(z) < 1, 15)] |= 256
            bits[full(np.abs(z) > 1, 8)] |= 512
    return bits


def _beyond(x, low, high):
    with np.errstate(invalid="ignore"):
        return (x > high) * 1 | (x < low) * 2


def _base(baseline, count, what):
    """How many of the first points give the limits."""
    if baseline is None:
        return count
    if isinstance(baseline, bool) or not isinstance(baseline, (int, np.integer)) or not 2 <= baseline <= count:
        raise ValueError("plot: baseline is how many of the first %s give the limits, 2 to %d, got %r" % (what, count, baseline))
    return int(baseline)


def _used(values, o):
    """A copy of the points without those that ``exclude`` keeps out of the limits."""
    values = values.copy()
    values[list(o["excluded"])] = np.nan
    return values


def _spread(values, what="the values"):
    """Refuse values without any spread: no limit follows from them."""
    x = values[np.isfinite(values)]
    if x.size < 2:
        raise ValueError("plot: at least 2 values are needed, got %d" % x.size)
    if np.ptp(x) <= 16 * np.finfo(np.float64).eps * np.abs(x).max():
        raise ValueError("plot: %s are all equal (%g), so no limits follow from them" % (what, x[0]))


def _moving(values, sigma, base):
    """``(moving ranges, their mean, sigma)``: sigma from the first *base* values, as the mean range of two neighbours over 1.128."""
    ranges = np.r_[np.nan, np.abs(np.diff(values))]              # a missing value has no range before and after it
    used = ranges[:base][np.isfinite(ranges[:base])]
    mean = float(used.mean()) if used.size else float("nan")
    if sigma is None:
        if not used.size:
            raise ValueError("plot: no two neighbours are both present, so the spread is not known; pass sigma=")
        if mean <= 0:
            raise ValueError("plot: the values that give the limits are all equal, so no limits follow from them; pass sigma=")
        sigma = mean / 1.128
    return ranges, mean, sigma


def _mean(x):
    from spc import _mean_std
    return _mean_std(x[np.isfinite(x)])[0]


def _panel(name, y, of, levels, flags, share=1.0, join=True, zero=False, more=None):
    marks = [{"shape": "points", "name": name, "y": y, "flags": flags, "of": of, "join": join}]
    return {"name": name, "marks": marks + (more or []), "levels": levels, "share": share, "zero": zero}


def _level(role, name, at):
    return {"role": role, "name": name, "at": at}


def _few(notes, used, usual, key="few points: %s"):
    if used < usual:
        notes.append((key, str(used)))


def _individuals(values, o, fig):
    _spread(values)
    base = _base(o["baseline"], values.size, "values")
    used = _used(values, o)
    if np.isfinite(used[:base]).sum() < 2:
        raise ValueError("plot: the first %d values hold fewer than 2 numbers" % base)
    _ranges, mean_range, sigma = _moving(used, o["sigma"], base)
    ranges = np.r_[np.nan, np.abs(np.diff(values))]
    centre = _mean(used[:base]) if o["target"] is None else o["target"]
    low, high, top = centre - 3 * sigma, centre + 3 * sigma, 3.267 * (mean_range if o["sigma"] is None else 1.128 * sigma)
    bits = _beyond(values, low, high) | run_rules(values, centre, sigma, o["rules"])
    of = np.arange(values.size)
    range_centre = mean_range if o["sigma"] is None else 1.128 * sigma
    range_bits = _beyond(ranges, 0.0, top)
    fig["panels"] = [
        _panel("value", values, of, [_level("upper", "UCL", high), _level("centre", "CL", centre), _level("lower", "LCL", low)], bits, 0.62),
        _panel("moving range", ranges, of, [_level("upper", "UCL", top), _level("centre", "CL", range_centre)], range_bits, 0.38, zero=True)]
    fig["table"].update({"value": values, "lcl": low, "cl": centre, "ucl": high, "moving_range": ranges, "mr_cl": range_centre, "mr_ucl": top,
                         "sigma": sigma})
    fig["facts"] += [("n", int(np.isfinite(values).sum())), ("centre", centre), ("sigma", sigma), ("LCL", low), ("UCL", high)]
    fig["how"] = ("CL ± 3σ, %s; MR: 3.267 · MRbar (Shewhart; d2 = 1.128, D4 = 3.267 for n = 2)" % _sigma_text(o))
    _few(fig["notes"], int(np.isfinite(used[:base]).sum()), 20)


def _xbar_r(values, o, fig):
    from spc import spc_xbar_r
    n = o["subgroup"]
    if n is None:
        raise ValueError("plot: xbar_r needs subgroups: a table subgroups x values, or subgroup=5 for five values in a row")
    if not 2 <= n <= 10:
        raise ValueError("plot: xbar_r takes subgroups of 2 to 10 values, got %d; for single values use individuals" % n)
    if values.size % n:
        raise ValueError("plot: %d values do not divide into subgroups of %d" % (values.size, n))
    groups = values.reshape(-1, n)
    _spread(values)
    whole = np.isfinite(groups).all(1)
    base = _base(o["baseline"], len(groups), "subgroups")
    taken = whole.copy()
    taken[list(o["excluded"])] = False
    used = groups[:base][taken[:base]]
    if len(used) < 2:
        raise ValueError("plot: fewer than 2 complete subgroups give the limits")
    facts = spc_xbar_r(used)
    if facts["r_cl"] <= 0:
        raise ValueError("plot: every subgroup has equal values, so no limits follow from their ranges")
    if not whole.all():
        fig["notes"].append(("subgroups left out: %s", _some(np.nonzero(~whole)[0] + 1)))
    means = np.where(whole, groups.mean(1), np.nan)
    ranges = np.where(whole, np.ptp(groups, axis=1), np.nan)
    a2, centre = facts["a2"], facts["xbar_cl"] if o["target"] is None else o["target"]
    low, high = (facts["xbar_lcl"], facts["xbar_ucl"]) if o["target"] is None else (centre - a2 * facts["r_cl"], centre + a2 * facts["r_cl"])
    of = np.repeat(np.arange(len(groups)), n)
    bits = _beyond(means, low, high) | run_rules(means, centre, a2 * facts["r_cl"] / 3, o["rules"])
    levels = [_level("upper", "UCL", facts["r_ucl"]), _level("centre", "CL", facts["r_cl"])]
    if facts["r_lcl"] > 0:
        levels.append(_level("lower", "LCL", facts["r_lcl"]))
    fig["panels"] = [
        _panel("subgroup mean", means, of, [_level("upper", "UCL", high), _level("centre", "CL", centre), _level("lower", "LCL", low)], bits, 0.58),
        _panel("subgroup range", ranges, of, levels, _beyond(ranges, facts["r_lcl"], facts["r_ucl"]), 0.42, zero=True)]
    fig["count"], fig["x"] = len(groups), "subgroup"
    fig["table"].update({"xbar": means, "xbar_lcl": low, "xbar_cl": centre, "xbar_ucl": high, "r": ranges, "r_lcl": facts["r_lcl"],
                         "r_cl": facts["r_cl"], "r_ucl": facts["r_ucl"]})
    fig["facts"] += [("subgroups", len(groups)), ("values per subgroup", n), ("centre", centre), ("mean range", facts["r_cl"]), ("LCL", low), ("UCL", high)]
    fig["how"] = "CL ± A2 · Rbar; R: D3 · Rbar … D4 · Rbar; A2 = %g, D3 = %g, D4 = %g for n = %d (Shewhart; ISO 8258)" % (a2, facts["d3"], facts["d4"], n)
    _few(fig["notes"], len(used), 20)


def _present(values, o, fig):
    """For charts with a memory: the present values, their places, centre and sigma of the baseline."""
    _spread(values)
    here = np.nonzero(np.isfinite(values))[0]
    base = _base(o["baseline"], values.size, "values")
    used = _used(values, o)
    first = used[:base][np.isfinite(used[:base])]
    if first.size < 2:
        raise ValueError("plot: the first %d values hold fewer than 2 numbers" % base)
    sigma = _moving(used, o["sigma"], base)[2]
    centre = _mean(first) if o["target"] is None else o["target"]
    if o["target"] is None:
        fig["notes"].append(("target is the mean of these values",))
    _few(fig["notes"], int(first.size), 20)
    fig["facts"] += [("n", int(here.size)), ("target", centre), ("sigma", sigma)]
    return here, centre, sigma


def _spread_out(part, here, size):
    out = np.full(size, np.nan)
    out[here] = part
    return out


def _sigma_text(o):
    return "σ = %g" % o["sigma"] if o["sigma"] is not None else "σ = MRbar / 1.128"


def _ewma(values, o, fig):
    from spc import spc_ewma
    here, centre, sigma = _present(values, o, fig)
    facts = spc_ewma(values[here], centre, lam=o["lam"], L=o["width"], sigma=sigma)
    z, low, high = (_spread_out(facts[k], here, values.size) for k in ("z", "lcl", "ucl"))
    of = np.arange(values.size)
    flags = np.zeros(values.size, np.int64)                      # one answer for "outside": that of spc_ewma
    flags[here[np.array(facts["alarms"], int)]] = 2
    flags[here[np.array(facts["alarms_above"], int)]] = 1
    fig["panels"] = [_panel("weighted mean", z, of, [_level("upper", "UCL", high), _level("centre", "CL", centre), _level("lower", "LCL", low)],
                            flags, more=[{"shape": "crosses", "name": "value", "y": values, "of": of}])]
    fig["table"].update({"value": values, "ewma": z, "lcl": low, "cl": centre, "ucl": high, "sigma": sigma})
    fig["facts"] += [("LCL", facts["lcl_inf"]), ("UCL", facts["ucl_inf"])]
    fig["how"] = "z = λx + (1−λ)z, λ = %g; CL ± %g·σ·√(λ/(2−λ)·(1−(1−λ)^(2i))), %s (Roberts 1959)" % (facts["lam"], facts["L"], _sigma_text(o))


def _cusum(values, o, fig):
    from spc import spc_cusum
    here, centre, sigma = _present(values, o, fig)
    facts = spc_cusum(values[here], centre, k=o["k"] * sigma, h=o["h"] * sigma)
    up, down, h = _spread_out(facts["c_plus"], here, values.size), _spread_out(facts["c_minus"], here, values.size), facts["h"]
    of = np.arange(values.size)
    more = [{"shape": "points", "name": "sum below", "y": -down, "flags": _beyond(-down, -h, np.inf), "of": of, "join": True}]
    fig["panels"] = [_panel("sum above", up, of, [_level("upper", "+h", h), _level("centre", "", 0.0), _level("lower", "−h", -h)],
                            _beyond(up, -np.inf, h), more=more)]
    fig["panels"][0]["axis"] = "cumulative sum"
    fig["table"].update({"value": values, "c_plus": up, "c_minus": down, "h": h, "target": centre, "sigma": sigma})
    fig["facts"] += [("k", facts["k"]), ("h", h)]
    fig["how"] = "C+ = max(0, C+ + x − T − k), C− = max(0, C− − x + T − k); k = %gσ, h = %gσ, %s (Page 1954)" % (o["k"], o["h"], _sigma_text(o))
    fig["notes"].append(("sum below is drawn downwards",))


# --------------------------------------------------------------------------- #
# histogram with specification limits
# --------------------------------------------------------------------------- #
def _bin_edges(x, lsl, usl, bins):
    """Equal bars, one of whose borders is each specification limit: no bar holds good and bad values together."""
    low, high = float(x.min()), float(x.max())
    if bins is None:
        wide = (high - low) / min(60, max(5, np.histogram_bin_edges(x, "auto").size - 1))
        steps = np.diff(np.unique(x))
        steps = steps[steps > 1e-9 * max(abs(low), abs(high))]
        if steps.size:                                           # not finer than the values were read: no comb of full and empty bars
            fine = float(steps.min())
            wide = max(fine, round(wide / fine) * fine) if (high - low) / fine < 1000 else wide
    else:
        if isinstance(bins, bool) or not isinstance(bins, (int, np.integer)) or not 1 <= bins <= 1000:
            raise ValueError("plot: bins is a whole number from 1 to 1000, got %r" % (bins,))
        wide = (high - low) / int(bins)
    wide = max(wide, 4 * float(np.spacing(max(abs(low), abs(high)))))        # a bar holds several steps of a double, else borders fall together
    if lsl is not None and usl is not None:
        least = 4 * float(np.spacing(max(abs(low), abs(high))))
        count = max(1, min(round((usl - lsl) / wide), math.floor((usl - lsl) / least)))
        if count > 2000:                                         # limits far away from each other do not set the width, but one among the values is a border
            start = usl if low <= usl <= high else lsl if low <= lsl <= high else low
        else:
            wide, start = (usl - lsl) / count, lsl
    else:
        start = lsl if lsl is not None else usl if usl is not None else low
    first = min(0, math.floor((low - start) / wide + 1e-9))
    last = max(1, math.ceil((high - start) / wide - 1e-9))
    first = max(first, math.floor((low - start) / wide + 1e-9))      # only where there are values
    last = min(last, max(first + 1, math.ceil((high - start) / wide - 1e-9)))
    if last - first > 5000:
        raise ValueError("plot: the values and the limits need more than 5000 bars; pass bins=")
    first -= usl is not None and usl == low and start + wide * first >= usl      # values exactly at a limit are good: they need a bar on its good side
    last += lsl is not None and lsl == high and start + wide * last <= lsl
    edges = start + wide * np.arange(first, last + 1)
    for limit in (lsl, usl):                                     # exactly the limit, not the limit plus rounding
        if limit is not None:
            edges[np.abs(edges - limit) < 1e-6 * wide] = limit
    edges[0], edges[-1] = min(edges[0], low), max(edges[-1], high)
    return np.unique(edges), wide


def _capability(values, o, fig):
    from scipy.special import ndtr
    from spc import _mean_std, spc_capability
    _spread(values)
    lsl, usl, n = o["lsl"], o["usl"], o["subgroup"]
    if lsl is not None and usl is not None and lsl >= usl:
        raise ValueError("plot: lsl has to be below usl, got %g and %g" % (lsl, usl))
    x = values[np.isfinite(values)]
    if n is not None and o["sigma"] is not None:
        raise ValueError("plot: pass sigma or subgroup, not both: each says what the spread inside a subgroup is")
    edges, wide = _bin_edges(x, lsl, usl, o["bins"])
    if o["bins"] is not None and np.ptp(x) / o["bins"] < wide * 0.5 and wide <= 8 * np.spacing(np.abs(x).max()):
        fig["notes"].append(("fewer bars: the numbers are not finer",))
    place = np.clip(np.searchsorted(edges, x, "right") - 1, 0, edges.size - 2)
    if usl is not None:                                          # a value exactly at the upper limit is good: it belongs to the bar below
        at = np.nonzero(edges == usl)[0]
        if at.size and at[0] > 0:
            place[x == usl] = at[0] - 1
    of = np.full(values.size, -1)
    of[np.isfinite(values)] = place
    counts = np.bincount(place, minlength=edges.size - 1)
    with np.errstate(invalid="ignore"):
        bad = ((values < lsl) if lsl is not None else np.zeros(values.size, bool)) | ((values > usl) if usl is not None else False)
    bars = np.zeros(counts.size, np.int64)
    for i in np.unique(of[bad]):
        bars[i] = 2 if edges[i] < (lsl if lsl is not None else -np.inf) else 1
    mean, overall, near, middle = _mean_std(x)
    facts, within = [("n", int(x.size)), ("mean", mean), ("sigma overall", overall)], None
    if lsl is not None or usl is not None:
        given, method = {"sigma": o["sigma"]} if o["sigma"] is not None else {}, None
        if n is not None and not given:
            there = np.add.reduceat(np.isfinite(values), np.arange(0, values.size, n))
            if np.isin(there, (0, n)).all() and (n > 1 or there.all()):          # complete subgroups; an empty one says nothing
                if values.size % n:
                    raise ValueError("plot: %d values do not divide into subgroups of %d" % (values.size, n))
                c = spc_capability(x, lsl, usl, subgroup=n)
            elif np.isnan(values).any():                           # a subgroup keeps its members when one of them is missing
                steps = np.abs(np.diff(values))                  # one value in a subgroup: neighbours that are both there
                steps = steps[np.isfinite(steps)]
                if n > 1:                                        # a value that is alone in its subgroup says nothing about the spread, but it counts for the mean
                    given = {"subgroup": (np.arange(values.size) // n)[np.isfinite(values)], "within": "pooled"}
                elif steps.size and steps.mean() > 0:
                    from spc import _mean_range_factor
                    given, method = {"sigma": float(steps.mean()) / _mean_range_factor(2)}, "moving_range"
                c = spc_capability(x, lsl, usl, **given)
            else:
                if values.size % n:
                    raise ValueError("plot: %d values do not divide into subgroups of %d" % (values.size, n))
                c = spc_capability(x, lsl, usl, subgroup=n)
        else:
            c = spc_capability(x, lsl, usl, **given)
        if c["sigma_kind"] != "overall":
            within = c["std"]
            facts += [("sigma within", within), ("Cp", c["cp"]), ("Cpk", c["cpk"])]
        else:
            fig["notes"].append(("Cpk needs subgroups",))
        ppk = c["ppk"]
        half = 1.96 * math.sqrt(1 / (9 * x.size) + ppk ** 2 / (2 * (x.size - 1)))
        facts += [("Pp", c["pp"]), ("Ppk", ppk), ("Ppk 95 %", (ppk - half, ppk + half))]
        facts += [("outside", int(bad.sum()))]
        expected = (ndtr(((lsl - near) - middle) / overall) if lsl is not None else 0.0) + (ndtr((middle - (usl - near)) / overall) if usl is not None else 0.0)
        facts += [("outside if normal %", 100 * float(expected))]
        _few(fig["notes"], int(x.size), 50, "few values for an index: %s")
        fig["how"] = ("Ppk = min(USL − m, m − LSL) / 3s, m = Σx/n, s = √(Σ(x − m)²/(n − 1)); " + ("" if within is None else "Cpk: %s; " % {
            "rbar": "σ = Rbar / d2", "moving_range": "σ = MRbar / 1.128", "pooled": "σ = √(Σ(x − group m)²/(n − groups))",
            "given": "σ = %g" % within}[method or c["sigma_method"]]) + "95 %: Bissell 1990")
    else:
        fig["notes"].append(("no specification limits",))
        fig["how"] = "s = √(Σ(x − m)²/(n − 1)), m = Σx/n"
    fig["notes"].append(("curve is a normal distribution",))
    reach = 4 * max(overall, within or 0)
    grid = np.linspace(min(mean - reach, edges[0]), max(mean + reach, edges[-1]), 241)
    curves = [{"shape": "curve", "name": name, "x": grid, "y": x.size * wide * np.exp(-0.5 * ((grid - mean) / s) ** 2) / (s * math.sqrt(2 * math.pi))}
              for name, s in (("normal, all values", overall), ("normal, within subgroups", within)) if s]
    levels = [dict(_level(role, name, at), across=True) for role, name, at in
              (("spec", "LSL", lsl), ("target", "T", o["target"]), ("spec", "USL", usl), ("centre", "mean", mean)) if at is not None]
    fig["panels"] = [{"name": "count", "marks": [{"shape": "bars", "name": "count", "edges": edges, "y": counts, "flags": bars, "of": of}, *curves],
                      "levels": levels, "share": 1.0, "zero": True}]
    fig["count"], fig["x"], fig["facts"] = counts.size, "value", fig["facts"] + facts
    fig["bad"] = np.nonzero(bad)[0]
    middle = 0.5 * (edges[1:] + edges[:-1])
    fig["table"].update({"from": edges[:-1], "to": edges[1:], "count": counts})
    for curve, key in zip(curves, ("normal_overall", "normal_within")):
        fig["table"][key] = np.interp(middle, curve["x"], curve["y"])


def _some(numbers, most=12):
    """"3, 18, 48–60": three and more in a row become a range."""
    numbers = np.unique(np.asarray(numbers, np.int64))
    parts = []
    for run in np.split(numbers, np.nonzero(np.diff(numbers) > 1)[0] + 1):
        parts += ["%d–%d" % (run[0], run[-1])] if run.size > 2 else [str(n) for n in run.tolist()]
    return ", ".join(parts[:most]) + (" … (%d)" % numbers.size if len(parts) > most else "")


_MAKE = {"individuals": _individuals, "xbar_r": _xbar_r, "ewma": _ewma, "cusum": _cusum, "capability": _capability}


def _close_calls(values, limits, fig):
    """Notes for values beside a limit: *limits* is ``[(name, limit, side)]``, side +1 for an upper one. In the drawing they look equal."""
    ends = np.array([float(np.nanmin(values)), float(np.nanmax(values)), *(at for _n, at, _s in limits)])
    digits = max(0, min(9, 2 - math.floor(math.log10(np.ptp(ends) or 1.0))))
    near, same = [], []
    for name, at, side in limits:
        for i in np.nonzero(np.abs(values - at) < 10.0 ** -digits)[0]:
            gap = float(values[i]) - at
            if gap == 0:
                same.append(int(i) + 1)
            elif gap * side > 0 and "%.*f" % (digits, values[i]) == "%.*f" % (digits, at):
                more = min(15, 1 - math.floor(math.log10(abs(gap))))
                near.append("%d: %.*f (%s %.*f, %+.*f)" % (i + 1, more, values[i], name, more if name in ("UCL", "LCL") else digits, at, more, gap))
    if near:
        fig["notes"].append(("barely outside: %s", "; ".join(near[:4]) + (" … (%d)" % len(near) if len(near) > 4 else "")))
    if same:
        fig["notes"].append(("exactly at the limit: %s", _some(same)))


def _make(values, o, fig):
    """Fill *fig*; control charts first settle which points take no part in the limits, and say so."""
    kind, wish = fig["kind"], o["exclude"]
    if isinstance(wish, np.ndarray) or hasattr(wish, "tolist"):
        wish = np.atleast_1d(np.asarray(wish)).tolist()
    if kind == "capability":
        if wish is not None:
            raise ValueError("plot: exclude belongs to the control charts, not to capability")
        _capability(values, o, fig)
        _close_calls(values, [(n, o[k], s) for n, k, s in (("LSL", "lsl", -1), ("USL", "usl", 1)) if o[k] is not None], fig)
        return
    count = values.size // o["subgroup"] if kind == "xbar_r" and o["subgroup"] else values.size
    marked = isinstance(wish, str)
    if marked and (wish != "marked" or kind not in ("individuals", "xbar_r")):
        raise ValueError("plot: exclude is a list of points; \"marked\" goes with individuals and xbar_r, got %r for %s" % (wish, kind))
    out = set()
    for one in () if wish is None or marked else wish:
        if isinstance(one, bool) or not isinstance(one, (int, np.integer)) or not 0 <= one < count:
            raise ValueError("plot: exclude holds whole numbers from 0 to %d, got %r" % (count - 1, one))
        out.add(int(one))
    while True:
        trial = copy.deepcopy(fig)
        _MAKE[kind](values, {**o, "excluded": sorted(out)}, trial)
        beyond = {int(i) for panel in trial["panels"][:1 if kind == "individuals" else 2] for mark in panel["marks"] if "flags" in mark
                  for i in np.nonzero(mark["flags"] & 3)[0]}     # a large moving range has two points: it does not say which
        if not marked or beyond <= out:
            break
        out |= beyond
    fig.update(trial, excluded=sorted(out))
    marked_too = any((mark["flags"][:o["baseline"] or count] & 3).any() for panel in trial["panels"] for mark in panel["marks"] if "flags" in mark)
    if out:
        fig["notes"].append(("limits without: %s", _some(np.array(sorted(out)) + 1)))
    elif marked_too and not (o["sigma"] is not None and o["target"] is not None):
        fig["notes"].append(("limits with the marked points",))
    first = fig["panels"][0]
    if kind in ("individuals", "xbar_r"):
        _close_calls(first["marks"][0]["y"], [(lv["name"], lv["at"], 1 if lv["role"] == "upper" else -1) for lv in first["levels"] if lv["role"] != "centre"], fig)
    if o["rules"] != "limits" and kind in _ONLY["rules"]:
        fig["notes"].append(("%s rules: false alarms %s, %s", {"nelson": "Nelson", "western_electric": "Western Electric"}[o["rules"]],
                             str(FALSE_ALARM[o["rules"]]), str(FALSE_ALARM["limits"])))


# --------------------------------------------------------------------------- #
# the one door
# --------------------------------------------------------------------------- #
class Plot:
    """A computed chart. ``fig`` holds everything that is drawn; the methods write it out. Made by :func:`plot`."""

    def __init__(self, fig, values, options, title, quantity, unit, pictures=None):
        self.fig, self.values, self.options = fig, values, options
        self.title, self.quantity, self.unit, self.pictures = title, quantity, unit, pictures

    @property
    def kind(self):
        return self.fig["kind"]

    @property
    def table(self):
        """The numbers of the chart: {column: list}. A missing value is ``None``."""
        size, out = self.fig["count"], {"number": list(range(1, self.fig["count"] + 1))}
        if self.fig["names"] and not (self.kind in MORE and self.fig["again"]["names"] is None):
            out["name"] = list(self.fig["names"])
        for key, column in self.fig["table"].items():
            column = np.broadcast_to(np.asarray(column), (size,)).tolist()
            out[key] = [None if isinstance(v, float) and math.isnan(v) else v for v in column]
        reasons = [[] for _ in range(size)]
        for one in self.outside if self.kind in CONTROL[:4] else ():
            reasons[one["number"] - 1] += ["%s: %s" % (one["panel"], r) for r in one["reasons"]]
        if self.kind in CONTROL[:4]:
            out["reasons"] = ["; ".join(r) for r in reasons]
        return out

    @property
    def facts(self):
        """The single numbers beside the chart: {name: number}. ``read`` (for a file): how it was read, with the lines that are no rows."""
        return {**dict(self.fig["facts"]), **({"read": copy.deepcopy(self.read)} if self.read else {})}

    @property
    def notes(self):
        """What a reader has to know: few points, missing values, assumptions (English)."""
        return self.notes_in("en")

    def notes_in(self, lang):
        from fullseye_plot_words import word
        return [word(key, lang, *more) for key, *more in self.fig["notes"]]

    @property
    def outside(self):
        """The marked points with their reasons. For a histogram and a box plot: the values outside the specification or far from the box."""
        if "outside" in self.fig:
            return copy.deepcopy(self.fig["outside"])
        out = []
        if self.kind == "capability":
            lsl = self.options["lsl"]
            return [{"row": int(r), "number": int(r) + 1, "panel": "value",
                     "reasons": ["below LSL" if lsl is not None and self.values[r] < lsl else "above USL"]} for r in self.fig["bad"]]
        for panel in self.fig["panels"]:
            for mark in panel["marks"]:
                if "flags" in mark:
                    out += [{"row": int(i), "number": int(i) + 1, "panel": mark["name"], "reasons": reasons_of(mark["flags"][i])}
                            for i in np.nonzero(mark["flags"])[0]]
        return out

    # A chart of a table has several values in a row of the data; the others have one. Everything that means a row (rows_of, the selection,
    # the pictures and regions, the linked windows) asks these three.
    @property
    def row_count(self):
        """How many rows the data have."""
        return self.fig["cells"].shape[0] if self.kind in MORE else self.values.size

    def data_rows(self, items):
        """The rows of the data in which the values *items* stand (from 0, each once)."""
        return np.unique(np.asarray(items, np.int64) // (self.values.size // self.row_count))

    def values_in(self, rows):
        """The values that stand in *rows* of the data: their places in ``values``."""
        wide = self.values.size // self.row_count
        return (np.asarray(rows, np.int64).reshape(-1, 1) * wide + np.arange(wide)).ravel()

    def rows_of(self, item, mark=0, panel=0):
        """The rows of the data behind a point or a bar (both count from 0)."""
        if self.kind in MORE:
            return self.data_rows([item]).tolist() if 0 <= item < self.values.size else []
        return np.nonzero(self.fig["panels"][panel]["marks"][mark]["of"] == item)[0].tolist()

    def as_kind(self, kind):
        """The same values in another chart; what does not belong to that kind is left behind."""
        keep = {k: v for k, v in self.options.items() if v is not None and k != "exclude" and (k not in _ONLY or kind in _ONLY[k] and v != _DEFAULT.get(k))}
        if self.kind in GROUPED + MORE or kind in GROUPED + MORE:
            if not any(kind in f and self.kind in f for f in FAMILIES):
                raise ValueError("plot: %s cannot be turned into %s; call plot with the values" % (self.kind, kind))
            if self.kind in MORE:
                other = more.again(self.values, kind, self.options, self.fig["again"], self.title, self.quantity, self.unit)
                other.pictures = self.pictures
                return other._say(self.said, self.read)
            other = plot(self.values, kind, by=self.groups, title=self.title, quantity=self.quantity, unit=self.unit, **keep)
            other.pictures = self.pictures
            return other._say(self.said, self.read)
        size = self.options["subgroup"] or 1
        if kind == "capability" and keep.get("sigma") is not None:
            keep.pop("subgroup", None)                           # the known sigma says what the spread is
        names = self.options_names
        if names is not None and self.kind == "xbar_r" and kind != "xbar_r" and len(names) != self.values.size:
            names = [name for name in names for _ in range(size)]
        if keep.get("baseline") and "xbar_r" in (kind, self.kind) and kind != self.kind:       # counted in subgroups there, in values here
            keep["baseline"] = keep["baseline"] // size if kind == "xbar_r" else keep["baseline"] * size
        if kind == "capability":
            keep.pop("baseline", None)
        if self.fig.get("excluded") and kind != "capability":
            rows = [r for i in self.fig["excluded"] for r in (range(i * size, (i + 1) * size) if self.kind == "xbar_r" else (i,))]
            keep["exclude"] = sorted({r // size for r in rows}) if kind == "xbar_r" else rows
        other = plot(self.values, kind, title=self.title, quantity=self.quantity, unit=self.unit, names=names, **keep)
        other.pictures = self.pictures
        return other._say(self.said, self.read)

    options_names = read = None
    said = ()                                                    # notes about the file that was read; they go along to the window and to another kind

    def _say(self, said, read=None):
        """Notes that come from the data as they were given, and how the file was read. The window and the other kinds keep them."""
        self.said, self.read = [tuple(s) for s in said], read
        self.fig["notes"][:] = [*self.said, *(n for n in self.fig["notes"] if n not in self.said)]          # always in front, in a window too
        return self

    @property
    def drawn_names(self):
        """The names as they are drawn: in one line. ``fig["names"]`` keeps them as they were given."""
        names = self.fig["names"]
        return None if names is None else [" ".join(n.split()) for n in names]

    @property
    def groups(self):
        """The name of the group of every row (``None`` for the charts without groups)."""
        given = self.fig.get("given")
        return None if given is None else [given[1][i] if i >= 0 else None for i in given[0].tolist()]

    def __repr__(self):
        return "<Plot %s: %d %s, %d marked>" % (self.kind, self.fig["count"], self.fig["x"], len(self.outside))

    # -- ways out ----------------------------------------------------------------------- #
    def scene(self, width=960, height=600, dark=False, lang="en"):
        from fullseye_plot_draw import View
        return View(self).whole(width, height, dark, lang)

    def picture(self, width=960, height=600, dark=False, lang="en", scale=1.0):
        """A Pillow picture."""
        from fullseye_view_chart_draw import to_pillow
        return to_pillow(self.scene(width, height, dark, lang), scale, lang)

    def svg(self, width=960, height=600, dark=False, lang="en"):
        from fullseye_plot_draw import heading
        from fullseye_view_chart_draw import to_svg
        return to_svg(self.scene(width, height, dark, lang), lang, title=heading(self, lang))

    def csv(self):
        import csv
        import io
        space, table = io.StringIO(), self.table
        writer, quoting = csv.writer(space, lineterminator="\n"), csv.writer(space, lineterminator="\n", quoting=csv.QUOTE_ALL)
        for row in (tuple(table), *zip(*table.values())):        # a name that a spreadsheet would run as a formula stays a text; reading takes the ' off again
            row = ["" if v is None else "'" + v if isinstance(v, str) and v[:1] in "=+-@\t'" and v[:1] else v for v in row]
            (quoting if any(isinstance(v, str) and ("\r" in v or v != v.strip()) for v in row) or str(row[0]).startswith("#") else writer).writerow(row)
        return space.getvalue()

    def to_dict(self):
        facts = {k: list(v) if isinstance(v, tuple) else v for k, v in self.facts.items()}
        return {"kind": self.kind, "title": self.title, "quantity": self.quantity, "unit": self.unit, "facts": facts, "how": self.fig["how"],
                "notes": self.notes, "outside": self.outside, "table": self.table}

    def save(self, path, width=960, height=600, dark=False, lang="en", scale=2.0):
        """Write the chart; the ending decides. Returns the path.

        ``.png`` ``.svg`` pictures; ``.csv`` the table; ``.json`` table, facts, notes; ``.xlsx`` ``.docx`` ``.pptx`` a real Office chart whose
        numbers can be changed there (:mod:`fullseye_plot_office`)."""
        import io
        import json

        from formula_report import _write
        ending = os.path.splitext(os.fspath(path))[1].lower()
        if ending in (".xlsx", ".docx", ".pptx"):
            from fullseye_plot_office import write
            return write(path, [self], lang=lang)
        if ending == ".png":
            space = io.BytesIO()
            self.picture(width, height, dark, lang, scale).convert("RGB").save(space, "PNG")
            data = space.getvalue()
        elif ending == ".svg":
            data = self.svg(width, height, dark, lang).encode("utf-8")
        elif ending == ".csv":
            data = self.csv().encode("utf-8-sig")
        elif ending == ".json":
            data = json.dumps(self.to_dict(), ensure_ascii=False, indent=1).encode("utf-8")
        else:
            raise ValueError("plot: the name has to end in .png, .svg, .csv, .json, .xlsx, .docx or .pptx, got %r" % os.path.basename(os.fspath(path)))
        return _write(path, data, ending)


def plot(data, kind=None, *, value=None, by=None, names=None, subgroup=None, lsl=None, usl=None, target=None, sigma=None, baseline=None, exclude=None, rules=None,
         lam=None, width=None, k=None, h=None, bins=None, error=None, most=None, series=None, x=None, y=None, second=None, stacked=None,
         horizontal=None, levels=None, title="", quantity="", unit="", images=None, image=None, regions=None,
         encoding=None, delimiter=None, decimal=None, header=None, skip_footer=None):
    """Compute a chart of measured values.

    Parameters
    ----------
    data : a row of numbers; the name of a .csv file (then ``value``, ``by``, ``names`` name its columns); a table subgroups x values; or a table with columns (dict, list of dicts, DataFrame) and ``value="column"``.
        ``None`` and NaN are missing: they leave a gap, take no part in any number, and a note says how many there are.
    kind : ``"individuals"`` (single values and moving range), ``"xbar_r"`` (means and ranges of subgroups), ``"ewma"``, ``"cusum"``,
        ``"capability"`` (histogram with specification limits, Cp, Cpk, Pp, Ppk). Without it: xbar_r for subgroups, else individuals.
        ``"box"`` (quartiles, whiskers, far values) and ``"errorbar"`` (means) compare groups: ``{"line A": [...], "line B": [...]}``, a list
        of rows, or a plain row with ``by``. ``"pareto"`` counts categories: ``["scratch", "dent", ...]``, ``{"scratch": 12, ...}``, or
        numbers with ``by``.
        A table of numbers, rows x columns (one series for each column), or a table with columns: ``"bar"``, ``"area"``, ``"radar"`` (from 3
        rows on), ``"pie"``, ``"treemap"``, ``"waterfall"`` (one column), ``"combo"`` (bars, and lines on a second scale), ``"heatmap"``, ``"contour"``. ``"bubble"``: columns ``x``, ``y`` and
        ``value`` (the area of the bubble).
    by : the group of every value: a list, or the name of a column.
    names : one name per point (time, lot), or the name of a column.
    subgroup : how many values in a row belong together (needed for Cpk and for xbar_r from a plain row).
    lsl, usl : specification limits, for ``capability``. They are not drawn in a control chart: they say what the customer wants, not
        what the process does.
    target : the wanted value; the centre line of a control chart instead of the mean.
    sigma : the known standard deviation. Without it the mean moving range over 1.128 is used (``capability``: see ``spc.spc_capability``).
    baseline : only so many of the first points (subgroups) give the limits; the others are judged by them.
    exclude : points (subgroups for xbar_r) that take no part in the limits, as ``row`` of ``outside``: ``[17, 43]``. They stay in the chart and
        are judged. ``"marked"`` leaves out all beyond the limits and repeats that until no new one appears (individuals, xbar_r). Leave out
        only points whose cause is known: else the limits become too narrow.
    rules : ``"limits"``, ``"western_electric"`` or ``"nelson"``: patterns inside the limits are marked, too (individuals, xbar_r).
    lam, width : weight of the newest value (0.2) and the distance of the limits in sigma (3), for ``ewma``.
    k, h : slack (0.5) and decision limit (5) in sigma, for ``cusum``.
    bins : number of bars, for ``capability``; a border always lies at each limit.
    error : what the bars of ``errorbar`` are: ``"ci95"`` (95 % confidence interval of the mean, Student t), ``"sd"`` (standard deviation of
        the values) or ``"sem"`` (standard error of the mean). The drawing says which.
    most : how many categories of ``pareto`` get their own bar (12); the others become one bar at the end.
    series : names of the columns of plain numbers.
    x, y : ``bubble``: the two places of every row, or names of columns. ``heatmap``, ``contour``: the place of every column and of every row
        (growing numbers); with ``y`` the numbers grow upwards, without it the first row is at the top.
    stacked : ``True`` puts the series of ``bar`` on each other (negative ones downwards from 0), ``"percent"`` shows shares of each row.
    horizontal : ``True`` lays the bars of ``bar`` down: for long names.
    second : the columns of ``combo`` that are drawn as lines on the scale at the right.
    levels : for ``contour``: about how many lines, or their values.
    title, quantity, unit : words for the drawing ("Bore 3", "diameter", "mm").
    images : pictures or file names, one per row (or per subgroup): a chosen point shows its picture in the window.
    image, regions : one picture and its label image (arrays or files); row 0 belongs to the smallest label, and so on. ``image="window:NAME"``
        links the chart with an open window instead: with ``regions`` a picture, without them a table of regions. A selection in one of the
        two is then shown in the other.
    encoding, delimiter, decimal, header, skip_footer : how a file is read, for what is found out wrongly: ``"cp1252"``; ``";"`` or ``"tab"``;
        ``","`` as the decimal sign; the line with the names, counted from 1 (``False``: there is none); how many of the last lines are no rows.
        ``facts["read"]`` says how the file was read. A guess that could change the result is a note in the chart.

    Returns
    -------
    Plot
        with ``table``, ``facts``, ``notes``, ``outside``, ``rows_of(item)``, ``save(path)``.
    """
    data = _file(data, encoding=encoding, delimiter=delimiter, decimal=decimal, header=header, skip_footer=skip_footer)
    file = data if isinstance(data, _FileColumns) else None
    said = [] if file is None else list(file.said)
    strange = [] if file is None else [k for k in (value, by, names) if isinstance(k, str) and k not in file]
    if strange:
        line = file.read["header"] if file.read else 0
        raise ValueError("plot: there is no column %r; value=, by= and names= name columns of the table; it has %s (%s; header= says which line has the names)" % (
            strange[0], ", ".join(file), "the names were taken from line %d" % line if line else "no line was taken for names"))
    for name in _said_columns(value, x, y, second) if file is not None else ():
        if name in file:
            file.measured(name)
    word = None if kind is None else str(kind).strip().lower().replace("-", "_")
    if word is not None and word not in KINDS:
        raise ValueError("plot: the kind is one of %s, not %r" % (", ".join(KINDS), kind))
    sums = _sums(data, names, by, columns_are_groups=word in ("box", "errorbar") and value is None and by is None)
    extra = {"series": series, "x": x, "y": y, "second": second, "stacked": stacked, "horizontal": horizontal, "levels": levels}
    if word in MORE:
        settings = {"subgroup": subgroup, "baseline": baseline, "exclude": exclude, "rules": rules, "lam": lam, "width": width, "k": k, "h": h, "bins": bins, "error": error,
                    "most": most, "sigma": sigma, "lsl": lsl, "usl": usl, "target": target, "by": by, **extra}
        for key, one in settings.items():
            if one is not None and word not in _ONLY.get(key, ()):
                raise ValueError("plot: %s does not belong to %s" % (key, word))
        if file is not None:
            said, unit = _about_file(file, [c for c in _said_columns(value, x, y, second) if c in file] or [c for c in file if c != names and _numeric(file[c])], said, unit)
        out = more.build(data, word, {**extra, "by": by, "value": value, "names": names}, title, quantity, unit)
        if images is not None or image is not None or regions is not None:
            out.pictures = _pictures(images, image, regions, out.row_count, None)
        return out._say([*([sums[2]] if sums and _counted(sums, out.values) else []), *said], file and file.read)
    if word in GROUPED:
        from fullseye_plot_groups import given
        values, of, groups, column = given(data, value, by, names, word)
        size, names = subgroup, None
        if values.size > MAX_ROWS:
            raise ValueError("plot: %d values are too many for one chart (at most %d)" % (values.size, MAX_ROWS))
    else:
        values, size, names, column = _given(data, value, names, subgroup)
        word = word or ("xbar_r" if size is not None and size > 1 else "individuals")
    counted = _counted(sums, values) if sums else []
    total = [sums[2]] if counted else []
    if file is not None:
        cases = word == "pareto" and value is None and by is not None                  # rows are counted, no numbers are read
        said, unit = _about_file(file, [] if cases else [c for c in file if c == value or value is None and _numeric(file[c])], said, unit, column)
    said = total + said                                          # what changes the meaning of the numbers comes first
    o = {"subgroup": size, "baseline": baseline, "exclude": exclude, "rules": rules, "lam": lam, "width": width, "by": by, "error": error, "most": most, "k": k, "h": h, "bins": bins, **extra,
         "lsl": _limit(lsl, "lsl"), "usl": _limit(usl, "usl"), "target": _limit(target, "target"), "sigma": _limit(sigma, "sigma", True)}
    for key, kinds in _ONLY.items():
        if o[key] is not None and word not in kinds:
            raise ValueError("plot: %s belongs to %s, not to %s" % (key, ", ".join(kinds), word))
    if o["lsl"] is not None and o["usl"] is not None and o["lsl"] >= o["usl"]:
        raise ValueError("plot: lsl has to be below usl, got %g and %g" % (o["lsl"], o["usl"]))
    if word == "capability" and subgroup is None and o["sigma"] is not None:
        o["subgroup"] = None                                     # a table of subgroups with a known sigma: the sigma counts
    if baseline is not None and word == "capability":
        raise ValueError("plot: baseline belongs to the control charts, not to capability")
    fig = {"kind": word, "count": values.size, "names": None, "x": "number", "table": {}, "facts": [], "notes": [], "how": "", "panels": []}
    missing = np.nonzero(np.isnan(values))[0]
    if missing.size:
        fig["notes"].append(("missing values: %s", _some(missing + 1)))
    if word in CONTROL[:4] and (lsl is not None or usl is not None):
        fig["notes"].append(("limits of the specification are not drawn here",))
    if word in GROUPED:
        from fullseye_plot_groups import make
        o.pop("by")
        fig["given"] = of, groups
        make(values, of, groups, o, fig)
        out = Plot(fig, values, o, " ".join(str(title).split()), str(quantity) or column, str(unit))
        if images is not None or image is not None or regions is not None:
            out.pictures = _pictures(images, image, regions, values.size, None)
        return out._say(said, file and file.read)
    _make(values, {**o, **{key: v for key, v in _DEFAULT.items() if o[key] is None}}, fig)
    o["exclude"] = exclude if exclude is None or isinstance(exclude, str) else list(fig["excluded"])
    if names is not None:
        if len(names) not in (values.size, fig["count"]) or word == "capability" and len(names) != values.size:
            raise ValueError("plot: %d names for %d points" % (len(names), fig["count"]))
        if word != "capability":
            fig["names"] = names if len(names) == fig["count"] else names[::size]
    out = Plot(fig, values, o, " ".join(str(title).split()), str(quantity) or column, str(unit))
    out.options_names = names
    if images is not None or image is not None or regions is not None:
        out.pictures = _pictures(images, image, regions, values.size, size)
    if total and set(counted) <= set(fig.get("excluded") or ()):
        said = [s for s in said if s not in total]               # it is left out of the limits already
    return out._say(said, file and file.read)


# --------------------------------------------------------------------------- #
# the pictures behind the points
# --------------------------------------------------------------------------- #
def _small(array, side):
    """uint8 RGB or grey with at most *side* pixels in a row, and the step that was taken."""
    from fullseye_view_source import as_picture, display_range
    array = as_picture(array)[0]
    step = max(1, math.ceil(max(array.shape[:2]) / side))
    if step > 1:
        h, w = (n // step * step for n in array.shape[:2])
        if min(h, w) < step:                                     # too thin to be made smaller
            step = 1
        else:
            part = array[:h, :w].astype(np.float32)
            array = part.reshape(h // step, step, w // step, step, *array.shape[2:]).mean((1, 3))
    if array.dtype != np.uint8:
        low, high, _note = display_range(array)
        array = np.clip((array.astype(np.float64) - low) * (255.0 / ((high - low) or 1.0)), 0, 255)
        array = np.nan_to_num(array).round().astype(np.uint8)
    return array[:, :, :3] if array.ndim == 3 else array, step


def _pictures(images, picture, regions, rows, subgroup):
    from fullseye_view_source import read_picture
    if isinstance(regions, (str, os.PathLike)):
        regions = read_picture(os.path.abspath(os.path.expanduser(os.fspath(regions))))[0]
    if images is not None:
        if picture is not None or regions is not None:
            raise ValueError("plot: images (one per row) or image with regions, not both")
        images = list(images)
        per = {rows: 1, **({rows // subgroup: subgroup} if subgroup else {})}.get(len(images))
        if per is None:
            raise ValueError("plot: %d images for %d rows" % (len(images), rows))
        if len(images) > MAX_PICTURES:
            raise ValueError("plot: at most %d images go into one window, got %d" % (MAX_PICTURES, len(images)))
        found, paths = [], []
        for one in images:
            path = os.path.abspath(os.path.expanduser(os.fspath(one))) if isinstance(one, (str, os.PathLike)) else ""
            found.append(_small(read_picture(path)[0] if path else one, THUMB)[0])
            paths.append(path)
        return {"kind": "images", "arrays": found, "paths": paths, "per": per}
    window = isinstance(picture, str) and picture.lower().startswith("window:")
    if window and regions is None:                               # a table of regions knows its numbers itself
        return {"kind": "linked", "arrays": [], "paths": [], "per": 1, "numbers": None, "window": picture}
    if picture is None or regions is None:
        raise ValueError("plot: image and regions belong together")
    path = os.path.abspath(os.path.expanduser(os.fspath(picture))) if isinstance(picture, (str, os.PathLike)) and not window else ""
    if window:
        picture_name, path, picture = picture, "", np.asarray(regions)
    picture = read_picture(path)[0] if path else np.asarray(picture)
    labels = np.asarray(regions)
    if labels.dtype.kind not in "iu" or labels.shape != picture.shape[:2]:
        raise ValueError("plot: regions is a label image (whole numbers, 0 = background) with the size of the picture")
    numbers = np.unique(labels)
    numbers = numbers[numbers > 0]
    if numbers.size != rows:
        raise ValueError("plot: the label image has %d regions for %d rows" % (numbers.size, rows))
    small, step = (None, 1) if window else _small(picture, 1200)
    places = np.searchsorted(numbers, labels) + 1
    places[labels <= 0] = 0
    boxes = np.zeros((rows, 4), np.int64)                        # x0, y0, x1, y1 in the small picture
    from scipy.ndimage import find_objects
    for i, box in enumerate(find_objects(places.astype(np.int32), rows)):
        boxes[i] = box[1].start // step, box[0].start // step, -(-box[1].stop // step), -(-box[0].stop // step)
    if window:
        return {"kind": "linked", "arrays": [places.astype(np.int32), boxes], "paths": [], "per": 1, "numbers": numbers.tolist(), "window": picture_name}
    whole = [places.astype(np.uint16 if rows < 65536 else np.int32)] if step > 1 else []         # a click is looked up here: a tiny region may be missing in the small one
    return {"kind": "regions", "arrays": [small, places[step // 2::step, step // 2::step][:small.shape[0], :small.shape[1]].astype(np.int32), boxes, *whole],
            "paths": [path], "per": 1, "numbers": numbers.tolist()}


# --------------------------------------------------------------------------- #
# the way to the window
# --------------------------------------------------------------------------- #
@_kind_keywords(sort="data_kind")
def pack(value, /, kind=None, data_kind=None, labels=False, append=False, title="", unit="", **options):
    """The message for ``fullseye.show``: a :class:`Plot`, or values with the name of a kind of chart."""
    if isinstance(value, Plot):
        if options or kind not in (None, "plot", value.kind):
            raise ValueError("this chart is finished: give the options to fullseye.plot, or the values to show")
        made = value
    elif kind is None:
        return None
    else:
        made = plot(value, None if kind == "plot" else kind, title=title, unit=unit or "", **options)
    pictures = made.pictures
    meta = {"plot": made.kind, "title": made.title, "quantity": made.quantity, "unit": made.unit, "names": made.options_names,
            "groups": made.groups, "again": made.fig.get("again"), **({"said": made.said} if made.said else {}), **({"read": made.read} if made.read else {}),
            "options": {k: v.item() if isinstance(v, np.generic) else v for k, v in made.options.items() if v is not None},
            "pictures": None if pictures is None else {k: v for k, v in pictures.items() if k != "arrays"}}
    from fullseye_plot_draw import View
    meta["note"] = "; ".join([View(made).sentence(), *made.notes])[:600]     # the answer of show: an AI and a script read the result there
    if pictures is not None and pictures["kind"] == "linked":
        meta["source"] = meta["link"] = pictures["window"]        # source may be overwritten with where the numbers come from
    arrays = [np.ascontiguousarray(made.values)]
    if pictures is not None:
        arrays += [np.ascontiguousarray(a) for a in pictures["arrays"]]
    return {"kind": "plot", "label": "", "meta": meta, "arrays": arrays}


def from_item(item):
    """The :class:`Plot` of a message."""
    meta = item["meta"]
    if meta.get("again"):
        made = more.again(np.array(item["arrays"][0]), meta["plot"], meta["options"], meta["again"], meta["title"], meta["quantity"], meta["unit"])
    else:
        made = plot(np.array(item["arrays"][0]), meta["plot"], names=meta["names"], by=meta.get("groups"), title=meta["title"], quantity=meta["quantity"], unit=meta["unit"], **meta["options"])
    if meta["pictures"]:
        made.pictures = dict(meta["pictures"], arrays=[np.array(a) for a in item["arrays"][1:]])
    return made._say(meta.get("said", ()), meta.get("read"))
