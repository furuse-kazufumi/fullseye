# -*- coding: utf-8 -*-
"""grouping — put the rows of a table into groups by themselves: points, regions, pixels, anything with numbers.

One row per thing and one column per value, as for :mod:`selectcond`: the coordinates of a cloud, the features of regions
or contours, colours. The answer is one group number per row, so it goes straight into ``select_rows``.

* :func:`group_kmeans` — ``k`` round groups of similar width. Fast; every row gets a group.
* :func:`group_density` — crowds separated by emptier space, of any shape. ``k`` is not asked; stray rows get no group.
* :func:`group_mixture` — ``k`` normal distributions: long, tilted or overlapping groups, with a probability per row.
* :func:`group_count` — how many groups? A number, or "unclear".
* :func:`group_assign` — new rows into groups that were made before (the same standard for the next part).
* :func:`group_pixels` — the pixels of a picture by colour, as a label image.
* :func:`group_labelimage` — groups of regions painted back into the label image.
* :func:`group_label_convert` — between "0 is none, groups from 1" (here) and "-1 is none, groups from 0" (point clouds).

Rules that hold for all of them. Groups are numbered from 1, the largest first (equal sizes: by the centre); 0 is a row
in no group. The rows are put in a fixed order inside, so the order they come in does not change the answer, and the
random choices come from ``seed``. A row with a missing value gets 0 and a reason. Columns of different units are divided
by a width each, and the numbers used are in ``scales`` of the answer; plain coordinates are used as they are. Angles go
round: 179 degrees and -179 degrees are neighbours. No table of all distances is made: a million rows are fine.

The names of this module are provisional: they may change before 2.0.0.
"""
from __future__ import annotations

import math
import os
from typing import Any, Iterable, Mapping, Optional, Sequence, Union

import numpy as np

from arrayform import refuse_masked as _refuse_masked
__all__ = ["group_kmeans", "group_density", "group_mixture", "group_count", "group_assign", "group_pixels",
           "group_labelimage", "group_label_convert", "PIXEL_COLORS", "LABEL_FORMS"]

#: The colour values :func:`group_pixels` can compare.
PIXEL_COLORS: tuple[str, ...] = ("lab", "rgb")

#: The two ways of numbering groups: ``image`` 0 is none and groups start at 1, ``cloud`` -1 is none and they start at 0.
LABEL_FORMS: tuple[str, ...] = ("image", "cloud")

_THREADS = min(4, os.cpu_count() or 1)
_CHUNK = 65536
_MAX_REASONS = 1000
_FIT_ROWS = 50000          # starts, mixtures and the search for a radius look at so many rows at most
_LADDER_ROWS = 20000
_COUNT_ROWS = 3000
#: Columns of one unit: divided by one common width, so that distances keep their meaning.
_FAMILIES = (("x", "y", "z"), ("row", "col"), ("row", "column"), ("red", "green", "blue"), ("nx", "ny", "nz"),
             ("L", "a", "b"), ("mean_x", "mean_y", "mean_z"), ("mean_red", "mean_green", "mean_blue"))
_ANGLE_WORDS = ("angle", "orientation", "phi", "theta", "hue", "direction")
_PLAIN_ANGLES = {"slope_deg": 0.0, "hue_deg": 360.0}
_NOT_FEATURES = ("label", "index")


# --------------------------------------------------------------------------- #
# Reading a table                                                              #
# --------------------------------------------------------------------------- #
def _whole(op, name, v, low, high=None):
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) or v < low or (high and v > high):
        raise ValueError("%s: %s must be a whole number of at least %d%s, got %r"
                         % (op, name, low, " and at most %d" % high if high else "", v))
    return int(v)


def _positive(op, name, v, zero=False):
    ok = isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_))
    if not ok or not math.isfinite(v) or v < 0 or (v == 0 and not zero):
        raise ValueError("%s: %s must be a %s number, got %r" % (op, name, "non-negative" if zero else "positive", v))
    return float(v)


def _column(op, name, v):
    """One column as floats, with nan where there is no value."""
    if isinstance(v, np.ma.MaskedArray):
        v = v.astype(np.float64).filled(np.nan) if v.dtype.kind in "biuf" else np.asarray(v)
    a = np.asarray(v)
    if a.dtype.kind not in "biufO" or a.ndim != 1:
        raise ValueError("%s: column %r must be one number per row, got %s of shape %s" % (op, name, a.dtype, a.shape))
    try:
        a = a.astype(np.float64)
    except (TypeError, ValueError):
        raise ValueError("%s: column %r holds something that is not a number" % (op, name)) from None
    return np.where(np.isfinite(a), a, np.nan)


def _is_cloud(t):
    return isinstance(t, Mapping) and "points" in t and np.ndim(t["points"]) == 2


def _columns(op, table, names):
    """(names, columns, notes): what is grouped. An array has no names, so its columns are called column_0, ..."""
    notes, plain = [], False
    if isinstance(names, str):
        names = [names]
    if _is_cloud(table):
        have = {}
        for key, parts in (("points", "xyz"), ("normals", ("nx", "ny", "nz")), ("colors", ("red", "green", "blue"))):
            if table.get(key) is not None:
                a = np.asarray(table[key])
                if a.ndim != 2 or a.shape[1] != 3:
                    raise ValueError("%s: %s of a cloud must have the shape (N, 3), got %s" % (op, key, a.shape))
                if key == "colors" and a.dtype.kind in "iu":
                    a = a / float(np.iinfo(a.dtype).max)
                have.update({n: a[:, j] for j, n in enumerate(parts)})
        have.update(table.get("attributes") or {})
        table, names = have, list("xyz") if names is None else names
    if isinstance(table, Mapping):
        if names is None:
            names = [n for n, v in table.items() if n not in _NOT_FEATURES and not isinstance(v, (str, Mapping))
                     and np.ndim(v) == 1 and np.asarray(v).dtype.kind in "biufO"]
            left = [str(n) for n in table if n not in names]
            notes.append("columns used: %s%s" % (", ".join(map(str, names)) or "none",
                                                 "; not used: %s" % ", ".join(left[:20]) if left else ""))
        names = list(dict.fromkeys(names))
        lost = [n for n in names if n not in table]
        if lost:
            import difflib
            close = difflib.get_close_matches(str(lost[0]), list(map(str, table)), 3)
            raise ValueError("%s: the table has no column %r%s. It has: %s" % (
                op, lost[0], " (close: %s)" % ", ".join(close) if close else "", ", ".join(map(str, table)) or "none"))
        cols = [_column(op, n, table[n]) for n in names]
    else:
        a = np.asarray(table) if not isinstance(table, np.ma.MaskedArray) else table
        if a.ndim == 1:
            a = a[:, None]
        if a.ndim != 2:
            raise ValueError("%s: give a dict name -> values, a cloud, or an array (rows, columns); got shape %s"
                             % (op, np.shape(table)))
        every = ["column_%d" % j for j in range(a.shape[1])]
        names = every if names is None else list(dict.fromkeys(names))
        if any(n not in every for n in names):
            raise ValueError("%s: the columns of an array are called %s" % (op, ", ".join(every)))
        cols, plain = [_column(op, n, a[:, every.index(n)]) for n in names], True
    if not cols:
        raise ValueError("%s: there is no column of numbers to group by" % op)
    sizes = {len(c) for c in cols}
    if len(sizes) != 1:
        raise ValueError("%s: the columns have different lengths: %s"
                         % (op, ", ".join("%s %d" % (n, len(c)) for n, c in zip(names, cols))))
    return names, cols, notes, plain


def _periods(op, names, given):
    """Name -> period (0: a plain number). An angle whose period nobody said is refused, not guessed."""
    given = dict(given or {})
    lost = [n for n in given if n not in names]
    if lost:
        raise ValueError("%s: periods names %r, which is not grouped by" % (op, lost[0]))
    out = {}
    for n in names:
        if n in given:
            out[n] = _positive(op, "the period of %s" % n, 0.0 if given[n] is None else given[n], zero=True)
            continue
        word = str(n)
        angle = word.endswith(("_deg", "_rad")) or word in _ANGLE_WORDS
        out[n] = 0.0
        if angle:
            import contourfeat
            item = contourfeat.CONTOUR_ITEMS.get(word) or contourfeat.LINE_ITEMS.get(word)
            if word in _PLAIN_ANGLES:
                out[n] = _PLAIN_ANGLES[word]
            elif item is not None:
                out[n] = float(item.get("period") or 0.0)
            else:
                raise ValueError("%s: %r looks like an angle. Say after how much it comes round, e.g. periods={%r: 180} for "
                                 "an axis, 360 for a direction (pi, 2 pi in radians), or 0 for a plain number" % (op, n, n))
    return out


def _width(v):
    """The width of the middle 90 % of the values; of all values when that is 0. 0 for a column that is constant."""
    low, high = np.percentile(v, [5.0, 95.0])
    w = float(high - low)
    if not w > 0:
        w = float(v.max() - v.min())
    return w if w > 1e-9 * float(np.abs(v).max()) else 0.0


def _scales(op, names, cols, periods, scale, plain):
    """Name -> the number each column is divided by, and notes."""
    if isinstance(scale, Mapping):
        lost = [n for n in names if n not in scale] + [n for n in scale if n not in names]
        if lost:
            raise ValueError("%s: scale must give one number for each of %s (look at %r)" % (op, ", ".join(map(str, names)), lost[0]))
        return {n: _positive(op, "the scale of %s" % n, scale[n]) for n in names}, []
    if scale not in ("auto", "width", "none"):
        raise ValueError("%s: scale must be 'auto', 'width', 'none' or a dict name -> number, got %r" % (op, scale))
    family = {n: i for i, f in enumerate(_FAMILIES) for n in f if sum(m in names for m in f) > 1}
    one = plain or len(names) == 1 or (len({family.get(n, n) for n in names}) == 1)
    if scale == "none" or (scale == "auto" and one):
        return dict.fromkeys(names, 1.0), []
    out, flat = {}, []
    for n, c in zip(names, cols):
        out[n] = periods[n] / 2 if periods[n] else (_width(c) if len(c) else 0.0)
        if not out[n]:
            flat.append(str(n))
    if not plain:
        for f in range(len(_FAMILIES)):
            same = [n for n in names if family.get(n) == f and not periods[n]]
            for n in same:
                out[n] = max(out[m] for m in same) if len(same) > 1 else out[n]
    flat = [n for n in flat if not out.get(n, 1.0)]
    notes = ["the columns were divided by the numbers in scales, because their units differ"]
    if flat:
        notes.append("the same value in every row, no influence: %s" % ", ".join(flat))
    return {n: v or 1.0 for n, v in out.items()}, notes


class _Rows:
    """The rows that can be grouped, in a fixed order, as places in a space where distance is what the methods compare."""

    def __init__(self, op, table, names, scale, weights, periods, form=None):
        self.op = op
        names, cols, notes, plain = _columns(op, table, form["names"] if form else names)
        self.n = len(cols[0])
        bad = np.zeros(self.n, bool)
        for c in cols:
            bad |= np.isnan(c)
        self.names, self.missing = names, np.flatnonzero(bad)
        self.why_missing = ["no value in %s" % ", ".join(str(n) for n, c in zip(names, cols) if np.isnan(c[i]))
                            for i in self.missing[:_MAX_REASONS].tolist()]
        rows = np.flatnonzero(~bad)
        if len(self.missing):
            cols = [c[rows] for c in cols]
            notes.append("%d of %d rows have a missing value and are in no group" % (len(self.missing), self.n))
        if form is None:
            per = _periods(op, names, periods)
            weights = dict(weights or {})
            if any(n not in names for n in weights):
                raise ValueError("%s: weights names %r, which is not grouped by"
                                 % (op, [n for n in weights if n not in names][0]))
            w = {n: _positive(op, "the weight of %s" % n, weights.get(n, 1.0)) for n in names}
            sc, more = _scales(op, names, cols, per, scale, plain)
            notes += more
            shift = {n: float(np.median(c)) if len(c) and not per[n] else 0.0 for n, c in zip(names, cols)}
            form = {"names": names, "scales": sc, "weights": w, "periods": per, "shift": shift}
            order = np.lexsort(cols[::-1])                 # the fixed order
            rows, cols = rows[order], [c[order] for c in cols]
        self.form, self.notes, self.rows, self.cols = form, notes, rows, cols
        parts = []
        for n, c in zip(names, cols):
            f = form["weights"][n] / form["scales"][n]
            t = form["periods"][n]
            if t:                                          # on a circle as long as the period
                a = c * (2 * math.pi / t)
                parts += [np.cos(a) * (f * t / (2 * math.pi)), np.sin(a) * (f * t / (2 * math.pi))]
            else:
                parts.append((c - form["shift"][n]) * f)
        self.x = np.stack(parts, 1)
        if not np.isfinite(self.x).all():
            raise ValueError("%s: the values are too large to compare" % op)

    def answer(self, method, lab, k, **more):
        """The common answer. ``lab``: group of each used row, 0..k-1 or -1; renumbered here. ``rows_*``: one per row."""
        lab = np.asarray(lab)
        inside = lab >= 0
        size = np.bincount(lab[inside], minlength=k)
        centre = np.stack([np.bincount(lab[inside], self.x[inside, j], k) for j in range(self.x.shape[1])], 1)
        centre = centre / np.maximum(size, 1)[:, None]
        order = np.lexsort(tuple(centre.T[::-1]) + (-size,))
        order = order[size[order] > 0]
        new = np.zeros(k + 1, np.int64)
        new[order] = np.arange(1, len(order) + 1)
        number = new[lab]                                  # -1 takes the last entry, 0
        label = np.zeros(self.n, np.int32)
        label[self.rows] = number
        out = {"label": label, "count": len(order), "method": method}
        for name in [m for m in more if m.startswith("rows_")]:
            v = np.asarray(more.pop(name))
            full = np.zeros(self.n, bool) if v.dtype.kind == "b" else np.full(self.n, np.nan)
            full[self.rows] = v
            out[name[5:]] = full
        out["groups"] = self._table(number, len(order))
        texts = more.pop("why_outside", None)              # a function: used row -> text
        out["outside"] = np.flatnonzero(label == 0)
        place = {}
        if texts is not None and len(out["outside"]):
            first = out["outside"][:_MAX_REASONS]
            back = np.full(self.n, -1, np.int64)
            back[self.rows] = np.arange(len(self.rows))
            place = {int(r): texts(int(back[r])) for r in first if back[r] >= 0}
        place.update(zip(self.missing.tolist(), self.why_missing))
        out["reasons"] = [place.get(int(r), "") for r in out["outside"][:_MAX_REASONS]]
        out["missing"] = self.missing
        out.update({key: dict(self.form[key]) for key in ("scales", "weights", "periods")}, names=list(self.names))
        out["notes"] = self.notes + more.pop("notes", [])
        self.new_number = new
        out.update(more)
        return out, order

    def _table(self, number, k):
        size = np.bincount(number, minlength=k + 1)[1:]
        t = {"label": np.arange(1, k + 1, dtype=np.int32), "size": size.astype(np.int64), "share": size / max(self.n, 1)}
        with np.errstate(divide="ignore", invalid="ignore"):
            for n, c in zip(self.names, self.cols):
                per = self.form["periods"][n]
                if per:
                    a = c * (2 * math.pi / per)
                    co, si = (np.bincount(number, f(a), k + 1)[1:] / size for f in (np.cos, np.sin))
                    r = np.minimum(np.hypot(co, si), 1.0)
                    m = np.arctan2(si, co) * per / (2 * math.pi)
                    if len(c) and c.min() >= 0:
                        m = np.where(m < 0, m + per, m)
                    t["mean_%s" % n] = np.where(r > 1e-9, m, np.nan)
                    t["spread_%s" % n] = np.where(r > 1e-9, np.sqrt(-2 * np.log(r)) * per / (2 * math.pi), np.nan)
                else:
                    s = self.form["shift"][n]
                    m = np.bincount(number, c - s, k + 1)[1:] / size
                    d = c - s - np.r_[0.0, m][number]
                    t["mean_%s" % n] = m + s
                    t["spread_%s" % n] = np.sqrt(np.bincount(number, d * d, k + 1)[1:] / size)
        return t


def _some(n, most, rng):
    """At most ``most`` of n rows, in ascending order, or None for all."""
    return None if n <= most else np.sort(rng.choice(n, most, replace=False))


# --------------------------------------------------------------------------- #
# k-means                                                                      #
# --------------------------------------------------------------------------- #
def _chunks(n, work):
    """``work(slice)`` for all pieces of n rows, in order, on a few threads."""
    parts = [slice(i, min(i + _CHUNK, n)) for i in range(0, n, _CHUNK)]
    if len(parts) < 3:
        return [work(s) for s in parts]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(_THREADS) as pool:
        return list(pool.map(work, parts))


def _squares(x, c):
    """Squared distances of rows x to the centres c."""
    if len(c) * x.shape[1] <= 64 or len(x) * len(c) < 4096:
        d = np.empty((len(x), len(c)))                     # subtract first: exact also far from the origin
        for j in range(len(c)):
            t = x - c[j]
            d[:, j] = np.einsum("ij,ij->i", t, t)
        return d
    d = np.einsum("ij,ij->i", x, x)[:, None] - 2 * (x @ c.T) + np.einsum("ij,ij->i", c, c)
    return np.maximum(d, 0.0, out=d)


def _assign(x, c):
    """(nearest centre, squared distance to it) of every row."""
    def work(s):
        d = _squares(x[s], c)
        j = d.argmin(1)
        return j, d[np.arange(len(j)), j]
    got = _chunks(len(x), work)
    return np.concatenate([g[0] for g in got]), np.concatenate([g[1] for g in got])


def _lloyd(x, c, iterations=300, tol=0.0):
    """Move the centres to the means of their rows until no row changes. (labels, centres, sum of squares, settled)."""
    c, k = np.array(c, np.float64), len(c)
    old, settled = None, False
    for _ in range(iterations):
        lab, d = _assign(x, c)
        if old is not None and np.array_equal(lab, old):
            settled = True
            break
        old = lab
        size = np.bincount(lab, minlength=k)
        new = np.stack([np.bincount(lab, x[:, j], k) for j in range(x.shape[1])], 1) / np.maximum(size, 1)[:, None]
        for j in np.flatnonzero(size == 0):                # an empty group starts again at the row worst served
            far = int(np.argmax(d))
            new[j], d[far] = x[far], -1.0
        moved = float(((new - c) ** 2).sum())
        c = new
        if moved <= tol:
            settled = True
            break
    lab, d = _assign(x, c)
    return lab, c, float(d.sum()), settled


def _spread_start(x, k, rng):
    """k-means++: every next centre is a row drawn with a chance that grows with the square of its distance to the ones
    there are; the best of a few draws is taken."""
    first = int(rng.integers(len(x)))
    c = [x[first]]
    d = _squares(x, x[first:first + 1])[:, 0]
    draws = 2 + int(math.log(k))
    for _ in range(1, k):
        total = np.cumsum(d)
        pick = np.minimum(np.searchsorted(total, rng.random(draws) * total[-1], side="right"), len(x) - 1)
        each = np.minimum(_squares(x, x[pick]), d[:, None])
        best = int(np.argmin(each.sum(0)))
        c.append(x[pick[best]])
        d = each[:, best]
    return np.stack(c)


def _kmeans(x, k, starts, rng):
    """The best of several starts. On many rows the starts look at a part, and the best goes on over all rows."""
    part = _some(len(x), _FIT_ROWS, rng)
    y = x if part is None else x[part]
    best = None
    for _ in range(starts if k > 1 else 1):
        got = _lloyd(y, _spread_start(y, k, rng))
        if best is None or got[2] < best[2] * (1 - 1e-12):
            best = got
    if part is not None:
        best = _lloyd(x, best[1], tol=1e-6 * float(x.var(0).sum()))
    return best


def _different(x):
    """The number of different rows; equal ones are neighbours in the fixed order."""
    return int(len(x) and 1 + np.count_nonzero((x[1:] != x[:-1]).any(1)))


def _enough(op, r, k):
    if not len(r.x):
        raise ValueError("%s: no row has a value in every column, so there is nothing to group" % op)
    have = _different(r.x)
    if have < k:
        raise ValueError("%s: %d groups were asked for, but only %d rows differ" % (op, k, have))


def _sureness(x, c):
    """(b - a) / b with the distances a to the nearest centre and b to the next."""
    if len(c) < 2:
        return np.full(len(x), np.nan)

    def work(s):
        d = np.sqrt(np.partition(_squares(x[s], c), 1, axis=1)[:, :2])
        return np.where(d[:, 1] > 0, 1 - d[:, 0] / np.where(d[:, 1] > 0, d[:, 1], 1), 0.0)
    return np.concatenate(_chunks(len(x), work))


def group_kmeans(table: Any, k: int, *, names: Union[str, Iterable[str], None] = None,
                 scale: Union[str, Mapping[str, float]] = "auto", weights: Optional[Mapping[str, float]] = None,
                 periods: Optional[Mapping[str, float]] = None, starts: int = 5, seed: int = 0) -> dict:
    """Put the rows of a table (points, regions, colours) into k groups around k centres (k-means).

    Good for round groups of similar width, and to divide something evenly. It cuts crescents and rings apart, splits a
    wide group next to narrow ones, and gives stray rows a group too: use ``group_density`` or ``group_mixture`` there.
    It always finds ``k`` groups, also where there are none: ask ``group_count``.

    Parameters
    ----------
    table : dict, cloud or array
        Name → one value per row; or a point cloud (dict with ``points``); or an array (rows, columns). An empty input
        (no rows) is refused with ValueError.
    k : int
        Number of groups.
    names : list of str, optional
        The columns to group by. Default: all columns of numbers except ``label`` and ``index``; x, y, z of a cloud.
    scale : str or dict
        What each column is divided by before distances are compared. ``"auto"``: nothing for an array or for columns of one
        kind (x, y, z), else as ``"width"``: the width of the middle 90 % of its values, one common width for x, y, z or
        red, green, blue, half the period for an angle. ``"none"``: nothing. A dict name → number: these. The numbers used
        are in ``scales`` of the answer.
    weights : dict, optional
        Name → how much a column counts (1 is normal, 2 counts double).
    periods : dict, optional
        Name → after how much an angle comes round (180 for an axis, 360 for a direction, 0 for a plain number). Needed for
        angles that are not values of ``contour_features`` / ``line_features``.
    starts : int
        How often to begin anew; the best answer is taken.
    seed : int
        For the random starts. The same seed gives the same answer.

    Returns
    -------
    dict
        ``label``: the group of each row, from 1 with the largest first, 0 for a row in no group. ``count``. ``sureness``
        per row: 0 half way between two centres, 1 at its own. ``groups``: a table with ``label``, ``size``, ``share``,
        ``mean_<name>`` and ``spread_<name>`` (standard deviation). ``outside`` and ``reasons``: rows without a group and
        why; ``missing``: those without a value. ``scales``, ``weights``, ``periods``, ``names``, ``notes``. ``within``:
        sum of the squared distances to the centres. ``model``: for ``group_assign``.

    Examples
    --------
        >>> r = group_kmeans({"length": [10, 11, 30, 31, 32, None], "width": [2, 2, 5, 5, 5, 5]}, 2)
        >>> r["label"].tolist(), r["groups"]["mean_length"].tolist(), r["reasons"]
        ([2, 2, 1, 1, 1, 0], [31.0, 10.5], ['no value in length'])
    """
    op = "group_kmeans"
    k, starts = _whole(op, "k", k, 1, 10000), _whole(op, "starts", starts, 1)
    rng = np.random.default_rng(_whole(op, "seed", seed, 0))
    r = _Rows(op, table, names, scale, weights, periods)
    _enough(op, r, k)
    lab, c, within, settled = _kmeans(r.x, k, starts, rng)
    notes = [] if settled else ["the centres were still moving after 300 rounds"]
    out, order = r.answer("kmeans", lab, k, rows_sureness=_sureness(r.x, c), notes=notes, within=within)
    c = c[order]
    d = np.sqrt(((r.x - c[out["label"][r.rows] - 1]) ** 2).sum(1))
    reach = np.zeros(len(c))
    np.maximum.at(reach, out["label"][r.rows] - 1, d)
    out["model"] = {"method": "kmeans", "form": r.form, "centers": c, "reach": reach}
    return out


# --------------------------------------------------------------------------- #
# Density                                                                      #
# --------------------------------------------------------------------------- #
def _components(n, a, b, base=None):
    """Connected parts of n things joined by the pairs a, b (on top of the parts ``base``)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    if base is not None:
        a, b, n = base[a], base[b], int(base.max()) + 1 if len(base) else 0
    if not n:
        return np.zeros(0, np.int64)
    part = connected_components(coo_matrix((np.ones(len(a), np.int8), (a, b)), shape=(n, n)), directed=False)[1]
    return part.astype(np.int64) if base is None else part.astype(np.int64)[base]


def _cells(x, side):
    """One number per occupied box of the given side."""
    code = np.zeros(len(x), np.int64)
    for j in range(x.shape[1]):
        q = np.floor((x[:, j] - x[:, j].min()) / side)
        if q.max() >= 2 ** 40:                             # far beyond any use: rank instead
            q = np.unique(q, return_inverse=True)[1]
        q = q.astype(np.int64)
        span = int(q.max()) + 1
        if int(code.max()) + 1 > 2 ** 62 // span:
            code = np.unique(code, return_inverse=True)[1].reshape(-1)
        code = code * span + q
    return code


def _at_border(x, part, radius):
    """Rows that have a row of another part in a box next to theirs. Only up to three columns are looked at: rows near in
    all columns are near in three."""
    use = np.argsort(-(x.max(0) - x.min(0)), kind="stable")[:3]
    q = [np.floor((x[:, j] - x[:, j].min()) / radius).astype(np.int64) + 1 for j in use]
    span = [int(v.max()) + 2 for v in q]
    if math.prod(span) > 2 ** 62:
        return np.ones(len(x), bool)
    step = [math.prod(span[i + 1:]) for i in range(len(span))]
    code = sum(v * s for v, s in zip(q, step))
    order = np.argsort(code, kind="stable")
    cell, start = np.unique(code[order], return_index=True)
    low, high = np.minimum.reduceat(part[order], start), np.maximum.reduceat(part[order], start)
    lo, hi = low.copy(), high.copy()
    for move in np.ndindex(*(3,) * len(step)):
        want = cell + sum((m - 1) * s for m, s in zip(move, step))
        at = np.minimum(np.searchsorted(cell, want), len(cell) - 1)
        ok = cell[at] == want
        lo[ok], hi[ok] = np.minimum(lo[ok], low[at[ok]]), np.maximum(hi[ok], high[at[ok]])
    out = np.empty(len(x), bool)
    out[order] = np.repeat(lo != hi, np.diff(np.r_[start, len(x)]))
    return out


def _pairs_near(x, k, bound):
    """Pairs among the rows of x within ``bound``, at most k per row; and which rows may have more."""
    from scipy.spatial import cKDTree
    tree, a, b, more = cKDTree(x), [], [], np.zeros(len(x), bool)
    k = min(k, len(x))
    if k < 2:
        return np.zeros(0, np.int64), np.zeros(0, np.int64), more
    for i in range(0, len(x), _CHUNK):
        d, j = tree.query(x[i:i + _CHUNK], k=k, distance_upper_bound=bound, workers=_THREADS)
        ok = np.isfinite(d)
        a.append(np.nonzero(ok)[0] + i)
        b.append(j[ok])
        more[i:i + _CHUNK] = ok[:, -1] & (k < len(x))
    return np.concatenate(a), np.concatenate(b), more


def _join(x, part, open_, radius, bound):
    """Join the parts that come within the radius of each other. ``open_``: rows whose neighbours are not all known; a pair
    that was not seen has both ends among them."""
    for k in (32, 128):
        see = np.flatnonzero(open_)
        see = see[_at_border(x[see], part[see], radius)] if len(see) else see
        if not len(see):
            return part
        a, b, more = _pairs_near(x[see], k, bound)
        part = _components(len(x), see[a], see[b], part)
        open_ = np.zeros(len(x), bool)
        open_[see[more]] = True
    see = np.flatnonzero(open_)
    see = see[_at_border(x[see], part[see], radius)] if len(see) else see
    if not len(see):
        return part
    from scipy.spatial import cKDTree                      # crowded borders: part against the rest, nearest row only
    p, y = part[see], x[see]
    kind, p = np.unique(p, return_inverse=True)
    order = np.argsort(p, kind="stable")
    size = np.bincount(p)
    start = np.r_[0, np.cumsum(size)]
    a, b = [], []
    for g in np.argsort(size, kind="stable")[:-1].tolist():
        own = order[start[g]:start[g + 1]]
        low, high = y[own].min(0) - bound, y[own].max(0) + bound
        near = np.flatnonzero(((y >= low) & (y <= high)).all(1) & (p != g))
        if len(near):
            d, j = cKDTree(y[own]).query(y[near], distance_upper_bound=bound, workers=_THREADS)
            ok = np.isfinite(d)
            a.append(near[ok])
            b.append(own[j[ok]])
    if a:
        part = _components(len(x), see[np.concatenate(a)], see[np.concatenate(b)], part)
    return part


def _crowds(x, radius, need):
    """Groups by density (DBSCAN), exact. Rows of x in the fixed order. (label or -1, number of groups, is it a core row,
    rows within the radius: exact where that is fewer than ``need``)."""
    from scipy.spatial import cKDTree
    n = len(x)
    first = np.r_[True, (x[1:] != x[:-1]).any(1)]          # equal rows are one place with a count
    of = np.cumsum(first) - 1
    u, count = x[first], np.bincount(of)
    m = len(u)
    bound = radius * (1 + 1e-12)                           # a distance equal to the radius counts, up to rounding
    k = min(need, m)
    keep = min(8, m)
    tree = cKDTree(u)
    near, seen = np.full((m, keep), -1, np.int32 if m < 2 ** 31 else np.int64), np.empty(m, np.int64)
    open_ = np.zeros(m, bool)
    more = max(k, keep)
    for i in range(0, m, _CHUNK):
        d, j = tree.query(u[i:i + _CHUNK], k=more, distance_upper_bound=bound, workers=_THREADS)
        d, j = d.reshape(-1, more), j.reshape(-1, more)
        ok = np.isfinite(d)
        seen[i:i + _CHUNK] = np.where(ok, np.r_[count, 0][np.where(ok, j, m)], 0).sum(1)
        near[i:i + _CHUNK] = np.where(ok, j, -1)[:, :keep]
        open_[i:i + _CHUNK] = ok[:, keep - 1] & (keep < m)
    core = seen >= need
    lab = np.full(m, -1, np.int64)
    parts = 0
    at = np.flatnonzero(core)
    if len(at):
        back = np.full(m + 1, -1, np.int64)
        back[at] = np.arange(len(at))
        a = np.repeat(np.arange(len(at)), keep)
        b = back[near[at].reshape(-1)]                     # -1 (nobody) reads the last entry, -1
        a, b = a[b >= 0], b[b >= 0]
        y = u[at]
        cell = _cells(y, radius / math.sqrt(y.shape[1]) * (1 - 1e-9))      # rows of one such box are all within the radius
        order = np.argsort(cell, kind="stable")
        same = np.flatnonzero(cell[order][1:] == cell[order][:-1])
        part = _components(len(at), np.r_[a, order[same]], np.r_[b, order[same + 1]])
        part = _join(y, part, open_[at], radius, bound)
        parts = int(part.max()) + 1
        lab[at] = part
        rest = np.flatnonzero(~core)
        if len(rest):                                      # a row near a core row joins the nearest one
            t = near[rest]
            hit = (t >= 0) & core[np.maximum(t, 0)]
            has = hit.any(1)
            lab[rest[has]] = lab[t[has, hit[has].argmax(1)]]
            left = rest[~has & open_[rest]]
            if len(left):
                d, j = cKDTree(y).query(u[left], distance_upper_bound=bound, workers=_THREADS)
                ok = np.isfinite(d)
                lab[left[ok]] = part[j[ok]]
    return lab[of], parts, core[of], seen[of]


def _find_radius(x, need):
    """The radius in the middle of the longest range over which the number of groups stays the same. (radius, note)."""
    from scipy.spatial import cKDTree
    k = min(need, len(x))
    d = cKDTree(x).query(x, k=[k], workers=_THREADS)[0][:, 0]
    low, high = np.percentile(d, [25.0, 100.0])
    if not low > 0:
        low = float(d[d > 0].min()) if (d > 0).any() else 0.0
    if not low > 0:
        return None, None
    wide = float(np.sqrt(((x.max(0) - x.min(0)) ** 2).sum()))
    r, got = float(low), []
    while len(got) < 60 and r <= max(wide, low):
        lab, parts, _, _ = _crowds(x, r, need)
        size = np.bincount(lab[lab >= 0], minlength=max(parts, 1))
        got.append((r, int((size >= max(need, 0.01 * len(x))).sum()), float(size.sum()) / len(x), float(size.max()) / len(x)))
        if got[-1][3] > 0.995:
            break
        r *= 1.12
    runs, i = [], 0
    while i < len(got):
        j = i
        while j + 1 < len(got) and got[j + 1][1] == got[i][1]:
            j += 1
        if got[i][1] >= 2 and got[j][2] >= 0.5:
            runs.append((j - i, j, i))
        i = j + 1
    if runs and max(runs)[0] >= 3:                         # the same over a factor of 1.4 or more
        _, j, i = max(runs)
        return math.sqrt(got[i][0] * got[j][0]), None
    one = [g for g in got if g[1] == 1 and g[2] >= 0.9] or [got[-1]]
    return one[0][0], "not clear: no radius separates these rows into two or more groups"


def group_density(table: Any, radius: Optional[float] = None, *, min_rows: int = 10,
                  names: Union[str, Iterable[str], None] = None, scale: Union[str, Mapping[str, float]] = "auto",
                  weights: Optional[Mapping[str, float]] = None, periods: Optional[Mapping[str, float]] = None,
                  seed: int = 0) -> dict:
    """Find the crowds among the rows of a table, of any shape, and leave stray rows out (DBSCAN).

    A row with at least ``min_rows`` rows within ``radius`` (itself counted) is in a crowd; crowds that touch are one
    group. The number of groups is not asked. It follows crescents and rings, and its weak side is one radius for all: a
    thin group next to a dense one is lost or the dense ones melt together, and a bridge of rows joins two groups. With
    many columns (more than about 10) distances become alike and nothing stands out.

    Parameters
    ----------
    table : dict, cloud or array
        As in ``group_kmeans``. An empty input (no rows) is refused with ValueError.
    radius : float, optional
        How near neighbours are, in the unit of the coordinates, or of the scaled columns when ``scales`` are not 1. Left out,
        the radius is taken from the longest range over which the number of groups stays the same; ``radius`` of the answer
        holds it, and ``notes`` says when that is not clear. With more than 20000 rows that search and the crowds
        come from 20000 of them, and every other row joins the group of the nearest crowded one within the radius.
    min_rows : int
        How many rows make a crowd. More of them ignore more noise.
    names, scale, weights, periods
        As in ``group_kmeans``.
    seed : int
        For the choice of the 20000 rows.

    Returns
    -------
    dict
        As ``group_kmeans``, with ``core`` (the row is inside a crowd, not at its edge) in place of ``sureness``, and
        ``radius``, ``min_rows``. The rows in ``outside`` have the number of rows near them in ``reasons``.

    Examples
    --------
        >>> r = group_density([[0, 0], [0, 1], [1, 0], [9, 9], [9, 8], [50, 0]], radius=1.5, min_rows=2)
        >>> r["label"].tolist(), r["reasons"]
        ([1, 1, 1, 2, 2, 0], ['1 rows within 1.5 (asked: 2), and no crowded row there'])
    """
    op = "group_density"
    need = _whole(op, "min_rows", min_rows, 1)
    rng = np.random.default_rng(_whole(op, "seed", seed, 0))
    r = _Rows(op, table, names, scale, weights, periods)
    _enough(op, r, 1)
    x, part, notes = r.x, None, []
    if radius is None:
        part = _some(len(x), _LADDER_ROWS, rng)
        y = x if part is None else x[part]
        radius, note = _find_radius(y, need)
        if radius is None:
            raise ValueError("%s: a radius cannot be found, because nearly all rows are equal; give one" % op)
        notes += [note] if note else []
    else:
        radius = _positive(op, "radius", radius)
    if part is None:
        lab, parts, core, seen = _crowds(x, radius, need)
        places, of = x[core], lab[core]
        if not core.any():
            notes.append("no row has %d rows within %.4g: make the radius larger or min_rows smaller" % (need, radius))
    else:
        from scipy.spatial import cKDTree
        small, parts, c, _ = _crowds(y, radius, need)
        places, of = y[c], small[c]
        lab, core, seen = np.full(len(x), -1, np.int64), np.zeros(len(x), bool), None
        core[part[c]] = True
        if len(places):
            d, j = cKDTree(places).query(x, distance_upper_bound=radius * (1 + 1e-12), workers=_THREADS)
            ok = np.isfinite(d)
            lab[ok] = of[j[ok]]
        notes.append("radius and crowds were found on %d of %d rows; groups of fewer than about %d rows can be missed. "
                     "core marks rows among those %d. Give a radius to use all rows"
                     % (len(y), len(x), math.ceil(need * len(x) / len(y)), len(y)))

    def why(i):
        if seen is None:
            return "no crowded row within %.4g" % radius
        return "%d rows within %.4g (asked: %d), and no crowded row there" % (seen[i], radius, need)

    out, _ = r.answer("density", lab, max(parts, 1), rows_core=core, why_outside=why, notes=notes, radius=float(radius),
                      min_rows=need)
    stray = len(out["outside"]) - len(r.missing)
    if stray > 0.1 * len(x):
        out["notes"].append("%.0f %% of the rows are in no group" % (100.0 * stray / len(x)))
    out["model"] = {"method": "density", "form": r.form, "places": places, "place_label": r.new_number[of].astype(np.int32),
                    "radius": float(radius), "count": out["count"]}
    return out


# --------------------------------------------------------------------------- #
# Mixture of normal distributions                                              #
# --------------------------------------------------------------------------- #
def _normals(fit):
    return {"shares": fit["weights"], "means": fit["means"], "covariances": fit["covs"]}


def _chances(x, model):
    """Per row: log density of each normal distribution with its share."""
    from mvclass import _log_gauss
    return np.stack([np.log(max(w, 1e-300)) + _log_gauss(x, m, c)
                     for w, m, c in zip(model["shares"], model["means"], model["covariances"])], 1)


def _most_likely(x, model):
    def work(s):
        p = _chances(x[s], model)
        j = p.argmax(1)
        top = p[np.arange(len(j)), j]
        return j, 1.0 / np.exp(p - top[:, None]).sum(1)
    got = _chunks(len(x), work)
    return np.concatenate([g[0] for g in got]), np.concatenate([g[1] for g in got])


def group_mixture(table: Any, k: int, *, names: Union[str, Iterable[str], None] = None,
                  periods: Optional[Mapping[str, float]] = None, starts: int = 5, seed: int = 0) -> dict:
    """Put the rows of a table into k groups that may be long, tilted or overlap (mixture of normal distributions).

    Each group has its own size and shape, so units do not matter and there is no ``scale``. ``sureness`` is the probability
    of the group. Crescents, rings and stray rows do not fit a normal distribution: use ``group_density`` there. It needs
    clearly more rows per group than columns.

    Parameters
    ----------
    table, k, names, periods, starts, seed
        As in ``group_kmeans``, which gives the starts. An empty input (no rows) is refused with ValueError. With more than
        50000 rows the distributions are fitted to 50000 of them.

    Returns
    -------
    dict
        As ``group_kmeans``, without ``within``.

    Examples
    --------
        >>> import numpy as np
        >>> t = np.linspace(-1, 1, 50)
        >>> two = np.r_[np.c_[9 * t, 0.1 * np.sin(99 * t)], np.c_[9 * t, 2 + 0.1 * np.cos(77 * t)]]
        >>> [len(set(group_mixture(two, 2)["label"][s].tolist())) for s in (slice(0, 50), slice(50, 100))]
        [1, 1]
    """
    from mvclass import _em
    op = "group_mixture"
    k, starts = _whole(op, "k", k, 1, 1000), _whole(op, "starts", starts, 1)
    rng = np.random.default_rng(_whole(op, "seed", seed, 0))
    r = _Rows(op, table, names, "none", None, periods)
    _enough(op, r, k)
    wide = r.x.std(0)
    wide[~(wide > 1e-9 * np.abs(r.x).max())] = 1.0
    z = r.x / wide
    part = _some(len(z), _FIT_ROWS // 10, rng)
    y = z if part is None else z[part]
    if _different(y) < k:
        part, y = None, z
    d = y.shape[1]
    best = None
    # Starts of several kinds: round groups; the same with the main axes made equally wide; and along one main axis alone,
    # which finds long groups side by side.
    e, v = np.linalg.eigh(np.cov(y.T, bias=True).reshape(d, d))
    turned = (y @ v) / np.sqrt(np.maximum(e, 1e-6 * max(float(e.max()), 1e-300)))
    kinds = [y, turned] + [turned[:, [j]] for j in range(d)]
    for i in range(starts if k > 1 else 1):
        space = kinds[i % len(kinds)]
        lab = _lloyd(space, _spread_start(space, k, rng), 50)[0]
        size = np.bincount(lab, minlength=k)
        means = np.stack([y[lab == j].mean(0) if size[j] else y[int(rng.integers(len(y)))] for j in range(k)])
        covs = np.stack([np.cov(y[lab == j].T, bias=True).reshape(d, d) if size[j] > d else np.eye(d) for j in range(k)])
        fit = _em(y, k, 200, 1e-7, 1e-6, rng, start=(np.maximum(size, 1) / np.maximum(size, 1).sum(), means,
                                                     covs + 1e-6 * np.eye(d)))
        p = _chances(y, _normals(fit))
        top = p.max(1)
        fits = float((top + np.log(np.exp(p - top[:, None]).sum(1))).sum())
        if best is None or fits > best[0] + 1e-9 * abs(best[0]):
            best = (fits, fit)
    fit, used = best[1], len(y)
    if part is not None:                                   # the best one goes on over more rows
        more = _some(len(z), _FIT_ROWS, rng)
        y = z if more is None else z[more]
        fit, used = _em(y, k, 100, 1e-6, 1e-6, rng, start=(fit["weights"], fit["means"], fit["covs"])), len(y)
    model = _normals(fit)
    lab, sure = _most_likely(z, model)
    notes = [] if used == len(z) else ["fitted to %d of %d rows" % (used, len(z))]
    out, order = r.answer("mixture", lab, k, rows_sureness=sure, notes=notes)
    if out["count"] < k:
        out["notes"].append("only %d of %d groups have rows" % (out["count"], k))
    out["scales"] = {}
    m = {"method": "mixture", "form": r.form, "width": wide, **{key: a[order] for key, a in model.items()}}
    lab = out["label"][r.rows] - 1
    m["reach"] = np.zeros(len(order))
    np.maximum.at(m["reach"], lab, _standard_distance(z, lab, m))
    out["model"] = m
    return out


# --------------------------------------------------------------------------- #
# How many                                                                     #
# --------------------------------------------------------------------------- #
def _silhouettes(x, labels):
    """The mean silhouette for each labelling, over all rows of x, in pieces."""
    ones = [np.eye(int(lab.max()) + 1)[lab] for lab in labels]
    sizes = [o.sum(0) for o in ones]
    total = np.zeros(len(labels))
    for i in range(0, len(x), 512):
        d = np.sqrt(_squares(x[i:i + 512], x))
        for t, (lab, o, size) in enumerate(zip(labels, ones, sizes)):
            s, own = d @ o, lab[i:i + 512]
            at = np.arange(len(own))
            a = s[at, own] / np.maximum(size[own] - 1, 1)
            s /= size
            s[at, own] = np.inf
            b = s.min(1)
            total[t] += np.where(size[own] > 1, (b - a) / np.maximum(np.maximum(a, b), 1e-300), 0.0).sum()
    return total / len(x)


def group_count(table: Any, *, largest: int = 10, names: Union[str, Iterable[str], None] = None,
                scale: Union[str, Mapping[str, float]] = "auto", weights: Optional[Mapping[str, float]] = None,
                periods: Optional[Mapping[str, float]] = None, seed: int = 0) -> dict:
    """How many groups do the rows of a table form? A number, or 0 when that is not clear.

    k-means is tried with 2, 3, ... groups. For each the silhouette is computed: 1 when every row is much nearer to its own
    group than to the next, 0 when it is between two. The same is done with rows without any groups (spread evenly, and one
    normal distribution of the same shape), because k-means finds something there too. The number is clear when the best
    silhouette is at least 0.5, 0.1 above those, 0.02 above the other numbers, and not at ``largest``. The answer is about round groups: for
    crescents and rings ``group_density`` finds the number itself.

    Parameters
    ----------
    table, names, scale, weights, periods, seed
        As in ``group_kmeans``. An empty input (no rows) is refused with ValueError. At most 3000 rows are looked at.
    largest : int
        The largest number of groups to try.

    Returns
    -------
    dict
        ``k``: the number, or 0 when it is not clear. ``clear``, ``reason`` (a sentence), ``best`` (the highest silhouette,
        clear or not) and ``elbow`` (where the curve of ``within`` bends most). ``tried``: a table with ``k``,
        ``silhouette``, ``without_groups`` (the highest silhouette of rows without groups) and ``within``.

    Examples
    --------
        >>> import numpy as np
        >>> x = np.random.default_rng(0).normal(size=(300, 2))
        >>> x[100:200] += 12; x[200:] += (12, -12)
        >>> group_count(x)["k"], group_count(x[:100])["k"]
        (3, 0)
    """
    op = "group_count"
    largest = _whole(op, "largest", largest, 2, 100)
    rng = np.random.default_rng(_whole(op, "seed", seed, 0))
    r = _Rows(op, table, names, scale, weights, periods)
    _enough(op, r, 1)
    part = _some(len(r.x), _COUNT_ROWS, rng)
    x = r.x if part is None else r.x[part]
    top = min(largest, _different(x), len(x) - 1)
    notes = r.notes + ([] if part is None else ["looked at %d of %d rows" % (len(x), len(r.x))])
    base = {"scales": dict(r.form["scales"]), "weights": dict(r.form["weights"]), "periods": dict(r.form["periods"]),
            "names": list(r.names), "missing": r.missing, "notes": notes}
    if top < 2 or len(x) < 10:
        none = np.zeros(0)
        return {"k": 0, "clear": False, "reason": "too few different rows to judge (%d)" % _different(x), "best": 0, "elbow": 0,
                "tried": {"k": np.zeros(0, np.int64), "silhouette": none, "without_groups": none, "within": none}, **base}

    def curve(y, starts):
        got = [_kmeans(y, k, starts, rng) for k in range(2, min(top, _different(y)) + 1)]
        s = _silhouettes(y, [g[0] for g in got])
        return np.r_[s, np.full(top - 1 - len(s), -1.0)], [g[2] for g in got]

    s, within = curve(x, 5)
    middle = x.mean(0)
    _, _, v = np.linalg.svd(x - middle, full_matrices=False)
    t = (x - middle) @ v.T
    low, high, wide = t.min(0), t.max(0), t.std(0)
    empty = np.full(len(s), -1.0)
    for i in range(6):
        y = rng.uniform(low, high, t.shape) if i % 2 else rng.normal(size=t.shape) * wide
        empty = np.maximum(empty, curve(y, 2)[0])
    ks = np.arange(2, 2 + len(s))
    j = int(np.argmax(s))
    best = int(ks[j])
    others = np.delete(s, j)
    line = np.r_[float(((x - middle) ** 2).sum()), within]     # from k = 1
    gap = (line[0] + (line[-1] - line[0]) * np.linspace(0, 1, len(line))) - line
    elbow = int(np.argmax(gap)) + 1 if len(line) > 2 else 0
    if s[j] < 0.5:
        reason = "unclear: with the best number, %d, the silhouette is only %.2f (0.5 is needed)" % (best, s[j])
    elif s[j] < empty[j] + 0.1:
        reason = ("unclear: rows without any groups give nearly the same silhouette for %d groups (%.2f against %.2f)"
                  % (best, empty[j], s[j]))
    elif len(others) and s[j] < others.max() + 0.02:
        o = int(ks[ks != best][int(np.argmax(others))])
        reason = "unclear: %d and %d groups fit alike (silhouette %.3f and %.3f)" % (best, o, s[j], others.max())
    elif best == largest and largest > 2:
        reason = "unclear: the best number is the largest that was tried, %d; try more with largest" % best
    else:
        reason = "%d groups: silhouette %.2f, against %.2f for rows without groups" % (best, s[j], empty[j])
    clear = not reason.startswith("unclear")
    return {"k": best if clear else 0, "clear": clear, "reason": reason, "best": best, "elbow": elbow,
            "tried": {"k": ks, "silhouette": s, "without_groups": empty, "within": np.asarray(within)}, **base}


# --------------------------------------------------------------------------- #
# New rows, pictures, numbers                                                  #
# --------------------------------------------------------------------------- #
def group_assign(groups: Mapping, table: Any, *, limit: Optional[float] = None) -> dict:
    """Put new rows into groups that were made before, with the same centres and scales.

    The next part is judged by the standard of the first: groups are not made anew and keep their numbers.

    Parameters
    ----------
    groups : dict
        The answer of ``group_kmeans``, ``group_density`` or ``group_mixture`` (or its ``model``).
    table : dict, cloud or array
        New rows with the same columns. An empty input (no rows) returns empty columns (reason: a picture without parts is
        an ordinary case).
    limit : float, optional
        For k-means and mixtures: a row farther out than ``limit`` times the farthest row the group was made of gets
        0. 1 allows what was there before; left out, every row gets a group. (Crowds have their radius.)

    Returns
    -------
    dict
        ``label``: the group of each new row, 0 for none. ``distance``: to the centre as a share of the farthest row of
        that group (above 1: outside of what was there before); for crowds, to the nearest crowded row as a share of the
        radius, ``nan`` when there is none within it. ``outside``, ``reasons``, ``missing``, ``count``, ``notes``.

    Examples
    --------
        >>> r = group_kmeans([[0.0], [1.0], [10.0], [11.0], [12.0]], 2)
        >>> group_assign(r, [[0.4], [30.0]])["label"].tolist(), group_assign(r, [[0.4], [30.0]], limit=2)["label"].tolist()
        ([2, 1], [2, 0])
    """
    op = "group_assign"
    m = groups.get("model", groups) if isinstance(groups, Mapping) else None
    if not isinstance(m, Mapping) or not {"method", "form"} <= set(m):
        raise ValueError("%s: groups must be the answer of group_kmeans, group_density or group_mixture" % op)
    if limit is not None:
        limit = _positive(op, "limit", limit)
        if m["method"] == "density":
            raise ValueError("%s: groups by density have their radius; limit is for k-means and mixtures" % op)
    r = _Rows(op, table, None, None, None, None, form=m["form"])
    label, share = np.zeros(r.n, np.int32), np.full(r.n, np.nan)
    if len(r.x) and m["method"] == "density":
        if len(m["places"]):
            from scipy.spatial import cKDTree
            d, j = cKDTree(m["places"]).query(r.x, distance_upper_bound=m["radius"] * (1 + 1e-12), workers=_THREADS)
            ok = np.isfinite(d)
            label[r.rows[ok]] = m["place_label"][j[ok]]
            share[r.rows[ok]] = d[ok] / m["radius"]
        count = int(m["count"])
    elif len(r.x):
        if m["method"] == "kmeans":
            lab, d = _assign(r.x, m["centers"])
            d = np.sqrt(d)
        else:
            z = r.x / m["width"]
            lab = _most_likely(z, m)[0]
            d = _standard_distance(z, lab, m)
        reach = np.asarray(m["reach"])[lab]
        with np.errstate(divide="ignore", invalid="ignore"):
            f = np.where(d > 0, d / reach, 0.0)
        label[r.rows] = lab + 1 if limit is None else np.where(f <= limit * (1 + 1e-12), lab + 1, 0)
        share[r.rows] = f
        count = len(m["reach"])
    else:
        count = int(m["count"]) if m["method"] == "density" else len(m["reach"])
    outside = np.flatnonzero(label == 0)
    place = dict(zip(r.missing.tolist(), r.why_missing))
    text = ("no crowded row within %.4g" % m["radius"] if m["method"] == "density" else
            "%.3g times as far out as the farthest row of the nearest group (limit %s)")
    reasons = [place[i] if i in place else (text if m["method"] == "density" else text % (share[i], limit))
               for i in outside[:_MAX_REASONS].tolist()]
    return {"label": label, "distance": share, "count": count, "outside": outside, "reasons": reasons, "missing": r.missing,
            "method": m["method"], "notes": r.notes}


def _standard_distance(z, lab, model):
    """Distance from the mean of the own group, in standard deviations along each direction."""
    out = np.zeros(len(z))
    for j, (m, c) in enumerate(zip(model["means"], model["covariances"])):
        at = np.flatnonzero(lab == j)
        if len(at):
            out[at] = np.sqrt((np.linalg.solve(np.linalg.cholesky(c), (z[at] - m).T) ** 2).sum(0))
    return out


def group_pixels(image: Any, k: int, *, colors: str = "lab", position: float = 0.0, mask: Any = None, starts: int = 5,
                 seed: int = 0) -> np.ndarray:
    """Put the pixels of a picture into k groups of similar colour, as a label image (k-means).

    Parts of one colour get one number, wherever they are; ``blob_label`` of one group separates them. Shading and shine
    change the colour, so a dark side can become a group of its own.

    Parameters
    ----------
    image : array (H, W, 3) or (H, W)
        Colour (0..1 or whole numbers) or grey. An empty input (no pixels) is refused with ValueError.
    k : int
        Number of groups, the background included.
    colors : str
        ``"lab"``: L*a*b*, where distance is about how different two colours look. ``"rgb"``: the values as they are. A grey
        picture uses its values.
    position : float
        0: colour alone. Larger values hold near pixels together: with 1, the longer side of the picture counts as much as
        the width of the colours.
    mask : array (H, W), optional
        Only these pixels are grouped; the others get 0.
    starts, seed
        As in ``group_kmeans``.

    Returns
    -------
    array (H, W) of int32
        The group of each pixel, from 1 with the largest first; 0 outside of the mask and where a value is missing.
        For centres and sizes use ``group_kmeans`` on ``image.reshape(-1, 3)``.

    Examples
    --------
        >>> import numpy as np
        >>> img = np.zeros((4, 4, 3)); img[:, 3] = (1, 0, 0)
        >>> group_pixels(img, 2)[0].tolist()
        [1, 1, 1, 2]
    """
    op = "group_pixels"
    a = np.asarray(image)
    if a.dtype.kind not in "biuf" or not (a.ndim == 2 or (a.ndim == 3 and a.shape[2] == 3)):
        raise ValueError("%s: image must be (H, W) or (H, W, 3) numbers, got %s of shape %s" % (op, a.dtype, a.shape))
    if not a.size:
        raise ValueError("%s: image is empty — there is no pixel to group" % op)
    if colors not in PIXEL_COLORS:
        raise ValueError("%s: colors must be one of %s, got %r" % (op, ", ".join(PIXEL_COLORS), colors))
    position = _positive(op, "position", position, zero=True)
    h, w = a.shape[:2]
    use = np.ones((h, w), bool)
    if mask is not None:
        _refuse_masked(mask, "%s: mask" % op)
        use = np.asarray(mask).astype(bool)
        if use.shape != (h, w):
            raise ValueError("%s: mask must have the shape %s of the picture, got %s" % (op, (h, w), use.shape))
        use = use.copy()
    if a.dtype.kind == "f":
        use &= np.isfinite(a if a.ndim == 2 else a.sum(2))
    if np.ma.is_masked(image):                         # a missing value like nan
        hidden = np.ma.getmaskarray(image)
        use &= ~(hidden if a.ndim == 2 else hidden.any(2))
    v = a[use]
    if v.ndim == 1:
        v = v[:, None].astype(np.float64)
    elif colors == "lab" and len(v):
        from imgmetrics import rgb_to_lab
        v = rgb_to_lab(v[None])[0]
    v = v.astype(np.float64)
    if position and len(v):
        wide = max(_width(v[:, j]) for j in range(v.shape[1])) or 1.0
        v = np.c_[v, np.argwhere(use) * (position * wide / max(h, w))]
    out = np.zeros((h, w), np.int32)
    out[use] = group_kmeans(v, k, starts=starts, seed=seed)["label"] if len(v) else 0
    return out


def group_labelimage(labels: Any, groups: Any, *, ids: Optional[Sequence[int]] = None) -> np.ndarray:
    """Paint the groups of regions back into the picture: a label image with one number per group.

    Parameters
    ----------
    labels : array (H, W) of int
        The label image the regions came from. 0 is the background.
    groups : dict or array
        The answer of a ``group_`` function (one row per region), or one group number per region.
    ids : array, optional
        The label of the region in each row, as ``blob_features(...)["label"]``. Left out, the rows are the labels that
        occur, in ascending order.

    Returns
    -------
    array (H, W) of int32
        The group number at every pixel; 0 in the background and in regions without a group or a row. Regions of one group
        now share a number; ``labels`` still has the old ones. An empty input (``labels`` without pixels) returns an empty
        picture (reason: there is nothing to paint).

    Examples
    --------
        >>> import numpy as np
        >>> group_labelimage(np.array([[1, 0, 2], [3, 0, 9]]), [5, 6, 5], ids=[1, 2, 3]).tolist()
        [[5, 0, 6], [5, 0, 0]]
    """
    op = "group_labelimage"
    _refuse_masked(labels, "%s: labels" % op)
    lab = np.asarray(labels)
    if lab.ndim != 2 or lab.dtype.kind not in "biu":
        raise ValueError("%s: labels must be a 2-D array of whole numbers, got %s of shape %s" % (op, lab.dtype, lab.shape))
    number = np.asarray(groups["label"] if isinstance(groups, Mapping) and "label" in groups else groups)
    if number.ndim != 1 or (number.size and number.dtype.kind not in "iu"):
        raise ValueError("%s: groups must be one whole number per region (or the answer of a group_ function)" % op)
    if number.size and (int(number.min()) < 0 or int(number.max()) > np.iinfo(np.int32).max):
        raise ValueError("%s: group numbers start at 0 for none; group_label_convert changes -1 for none" % op)
    if not lab.size:
        return np.zeros(lab.shape, np.int32)
    kind, at = np.unique(lab, return_inverse=True)
    if ids is None:
        ids = kind[kind != 0]
        if len(ids) != len(number):
            raise ValueError("%s: the picture has %d regions, but groups has %d rows; say with ids which region each row is"
                             % (op, len(ids), len(number)))
    ids = np.asarray(ids)
    if ids.shape != number.shape or (ids.size and ids.dtype.kind not in "iu") or len(np.unique(ids)) != len(ids):
        raise ValueError("%s: ids must be one label per row of groups, each once" % op)
    if (ids == 0).any():
        raise ValueError("%s: 0 is the background and cannot be a region" % op)
    value = np.zeros(len(kind), np.int32)
    order = np.argsort(ids)
    if len(ids) and len(kind):
        t = np.minimum(np.searchsorted(ids[order], kind), len(ids) - 1)
        hit = ids[order][t] == kind
        value[hit] = number[order][t[hit]]
    return value[at.reshape(lab.shape)]


def group_label_convert(labels: Any, to: str = "cloud") -> np.ndarray:
    """Change the numbering of groups between label images (0 is none) and point clouds (-1 is none).

    The ``group_`` functions and label images count groups from 1 and use 0 for none. ``euclidean_cluster``,
    ``region_growing``, ``plane_segmentation`` and the ``label`` of a cloud count from 0 and use -1 for none. Read in the wrong form, the stray
    points become a group, or the first group is lost. All numbers move by one, and the way back gives the same numbers.

    Parameters
    ----------
    labels : array of int
        Group numbers, of any shape. An empty input (``labels`` with no numbers) returns an empty array
        (reason: a cloud may be empty).
    to : str
        ``"cloud"``: from 0 / 1.. to -1 / 0.. . ``"image"``: from -1 / 0.. to 0 / 1.. .

    Returns
    -------
    array of int32
        The same groups with the other numbers.

    Examples
    --------
        >>> group_label_convert([0, 1, 2], "cloud").tolist(), group_label_convert([-1, 0, 1], "image").tolist()
        ([-1, 0, 1], [0, 1, 2])
    """
    op = "group_label_convert"
    if to not in LABEL_FORMS:
        raise ValueError("%s: to must be one of %s, got %r" % (op, ", ".join(LABEL_FORMS), to))
    _refuse_masked(labels, "%s: labels" % op)
    a = np.asarray(labels)
    if a.size and a.dtype.kind not in "iu":
        raise ValueError("%s: labels must be whole numbers, got %s" % (op, a.dtype))
    low, step = (0, -1) if to == "cloud" else (-1, 1)
    high = np.iinfo(np.int32).max - max(step, 0)       # the answer must fit into int32 as well
    if a.size and (int(a.min()) < low or int(a.max()) > high):
        raise ValueError("%s: to=%r expects numbers from %d to %d, got %d..%d" % (op, to, low, high, a.min(), a.max()))
    return a.astype(np.int32) + np.int32(step)
