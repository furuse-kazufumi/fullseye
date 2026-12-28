# -*- coding: utf-8 -*-
"""mtmethod — the Mahalanobis-Taguchi method on a table of features: which items tell good from bad, and where to draw the line.

One row per part and one column per item, as :func:`objtable.object_table` gives it (any other table of numbers will do):

* :func:`mt_space` — the unit space: mean, spread and correlation of the good parts.
* :func:`mt_distance` — how far every part is from it, as the column ``md_sq``, ready for ``select_rows(table, "md_sq < 2.4")``.
* :func:`mt_items` — which items are worth using: a two-level orthogonal array and the larger-the-better SN ratio.
* :func:`mt_limit` — the limit of the distance, from what a missed bad part costs, or from the share of good parts one is ready to lose.
* :func:`mt_ranges` — a low and a high limit for single items, as a condition for :func:`objtable.object_select`.
* :func:`mt_optimize` — all of it in one call, checked on samples that were held back.

``md_sq`` is the squared Mahalanobis distance divided by the number of items, the MD of the literature on the method; good parts have about 1.
:func:`spc.spc_mt_distance` has the same quantity under the same name, and its square root as ``md``.

Three ways to a condition, and when to take which:

* ``object_suggest`` never drops a good sample. For few samples that a single limit or two can tell apart.
* ``mt_ranges`` weighs dropped good parts against missed bad ones. For many samples that overlap, when plain limits are wanted.
* ``md_sq < limit`` sees combinations: a part that is both long and light, though neither is unusual alone. A box of ranges cannot.
  It needs more good samples (three per item and more), and its reasons are harder to read; ``md_item`` names the item that weighs most.

It is not for good parts of two kinds: one unit space spans both, and what lies between them passes. ``mt_space`` looks for that.
Distances of picture patches are in :mod:`anomaly_patch`, which has nothing to do with this.

Taguchi, Chowdhury, Wu, *The Mahalanobis-Taguchi System* (2001); Taguchi, Jugulum, *The Mahalanobis-Taguchi Strategy* (2002). The names of
this module are provisional: they may change before 2.0.0.
"""
from __future__ import annotations

import math
import time
from typing import Any, Mapping, Optional

import numpy as np

import selectcond
from doe import _oa_published
from objitems import ITEMS
from objtable import _ALIGNED, _limit_between, _limit_text, _own_spread, _spread_of_angles, _turn_risk, _unturned
from spc import _mt_md, _mt_unit_space, spc_mt_sn_ratio

__all__ = ["mt_space", "mt_distance", "mt_items", "mt_limit", "mt_ranges", "mt_optimize"]

_LEAST_GOOD = 5
_ENOUGH = 3                       # good samples for each item
_SAME = 1e-3                      # an item with less than this share of its variance of its own repeats the others
_EXACT = 1e-8                     # nothing of its own at all: the item is computed from the others
_FLAT = 1e-6                      # a correlation with a smaller eigenvalue cannot be inverted with any sense
_FLOOR = 1e-4                     # smallest md_sq in an SN ratio: one bad part in the very centre must not decide alone
_SHUFFLES = 99
_REPEATS = 20
_AGAIN = 0.1                      # shrink where a correlation could not be inverted otherwise
_STEADY = 0.9
_TOGETHER = 1.0                   # dB
_APART = 4.0
_MOST_MISSING = 0.05
_MOST_ITEMS = {"mt_items": 600, "mt_optimize": 200}          # about a minute and 20 s with 1300 parts
_BINS = 24


_HOPEFUL = ("what is told about new parts is then too good. On real data (SECOM) 38 % of the good parts dropped and 41 % of the bad ones missed were told, "
            "and it was 53 % and 35 %; choose with one part of the samples and check with the other")


# --------------------------------------------------------------------------------------------------------------------- #
# Reading a table                                                                                                       #
# --------------------------------------------------------------------------------------------------------------------- #
def _as_mapping(table, op) -> Mapping:
    """The table as names and arrays; a pandas DataFrame, or a mapping of its columns, is taken as it is."""
    if not isinstance(table, Mapping):
        if not (hasattr(table, "columns") and hasattr(table, "iloc")):
            raise ValueError("%s: the table must be a mapping name -> values, as object_table gives it, got %s; give dict(name=[...], ...)"
                             % (op, type(table).__name__))
        table = {str(n): table[n] for n in table.columns}
    return {k: v.to_numpy() if hasattr(v, "to_numpy") and hasattr(v, "iloc") else v for k, v in table.items()}


def _same_units(op, learned: Mapping, now: Mapping) -> None:
    other = ["%s in %s, now in %s" % (n, u, now[n]) for n, u in learned.items() if n in now and now[n] != u]
    if other:
        raise ValueError("%s: the units are not those of the samples: %s; measure both with the same spacing" % (op, "; ".join(other)))


class _Table:
    """Numbers of a table: ``x`` (rows x items), their names and periods, the numbers of the rows."""

    def __init__(self, op: str, table: Any, items=None, periods=None, turned=None, exact=False):
        table = _as_mapping(table, op)
        self.op, self.notes, self.chosen_with, self.chosen_units, also = op, [], np.zeros(0), None, {}
        if isinstance(items, Mapping):
            try:
                self.chosen_units, also = items.get("units"), items.get("watch") or {}
                self.chosen_with, items = np.concatenate([items["samples"][k] for k in ("good", "bad")]), list(items["use"])
            except (KeyError, TypeError, ValueError):
                raise ValueError("%s: items must be names, or the answer of mt_items" % op) from None
        listed = [n for n in table.get("columns", ()) if n in table] or [
            k for k, v in table.items() if isinstance(k, str) and isinstance(v, (list, tuple, np.ndarray)) and np.ndim(v) == 1]
        known = [n for n in listed if n not in ("label", "md_sq", "md_item")]
        if items is None:
            names = [n for n in known if not (n in ITEMS and ITEMS[n].place)]
        else:
            names = list(dict.fromkeys(items.replace(",", " ").split() if isinstance(items, str) else items))
            strange = [n for n in names if n not in known]
            if strange:
                raise ValueError("%s: the table has no column %s; it has %s" % (op, ", ".join(map(repr, strange)), ", ".join(known)))
        if turned and not exact:
            names = _unturned([n for n in names if n in ITEMS], self.notes) + [n for n in names if n not in ITEMS]
        cols, self.names, text = [], [], []
        units = table.get("units")
        self.units = {n: str(units[n]) for n in names if n in units} if isinstance(units, Mapping) else {}
        if self.chosen_units is not None:
            _same_units(op, self.chosen_units, self.units)
        self.whole = set()                                                 # items that go in steps of 1
        for n in names:
            v = np.asarray(table[n])
            if v.dtype.kind in "iub" or (n in ITEMS and ITEMS[n].unit in ("count", "yes/no")):
                self.whole.add(n)
            elif self.units.get(n, "").startswith(("px", "voxel")) and n in ITEMS and ITEMS[n].unit in ("{L}", "{L}^2", "{L}^3"):
                self.whole.add(n)
            if v.dtype.kind in "OUSM":
                try:
                    v = np.array([math.nan if q is None else float(q) for q in v.tolist()])
                except (TypeError, ValueError):
                    text.append(n)
                    continue
            cols.append(v.astype(np.float64))
            self.names.append(n)
        if text:
            if items is not None:
                raise ValueError("%s: %s holds text, not numbers" % (op, ", ".join(text)))
            self.notes.append("left out, because they hold text: %s" % ", ".join(text))
        if len({len(c) for c in cols}) > 1:
            raise ValueError("%s: the columns have different lengths: %s" % (op, ", ".join("%s %d" % (n, len(c)) for n, c in zip(self.names, cols))))
        if not cols:
            raise ValueError("%s: there is no item to use%s" % (op, " (%s)" % "; ".join(self.notes) if self.notes else ""))
        self.x = np.array(cols).T.reshape(-1, len(cols))
        self.x[np.isinf(self.x)] = np.nan
        self.labels = np.asarray(table["label"]) if "label" in table else np.arange(1, len(self.x) + 1)
        if len(self.labels) != len(self.x) or len(np.unique(self.labels)) != len(self.x):
            raise ValueError("%s: label must have one number per row, each only once" % op)
        given = dict(periods or {})
        for n in given:
            if n not in known:
                raise ValueError("%s: periods names %r, which is no column of the table" % (op, n))
        self.periods = {n: float(given.get(n) or (ITEMS[n].period if n in ITEMS else 0) or 0) for n in self.names}
        self.source = table
        self.also = {n: w for n, w in also.items() if n in table and n not in self.names}       # left out by mt_items: still looked at from far
        self.beside = _Table(op, table, list(self.also), {n: w["period"] for n, w in self.also.items() if w["period"]}, exact=True) if self.also else None

    def rows(self, numbers, what: str) -> np.ndarray:
        """Places of the parts with these numbers."""
        numbers = np.asarray(numbers).reshape(-1)
        if numbers.dtype == bool:
            if len(numbers) != len(self.labels):
                raise ValueError("%s: %s has %d entries for %d rows" % (self.op, what, len(numbers), len(self.labels)))
            return np.flatnonzero(numbers)
        numbers = np.unique(numbers)
        at = np.flatnonzero(np.isin(self.labels, numbers))
        if len(at) != len(numbers):
            raise ValueError("%s: %s names parts that are not in the table: %s" % (
                self.op, what, np.setdiff1d(numbers, self.labels)[:10].tolist()))
        return at

    def groups(self, good, bad) -> tuple:
        g = self.rows(good, "good")
        b = self.rows(bad, "bad") if bad is not None else np.zeros(0, np.int64)
        both = np.intersect1d(g, b)
        if both.size:
            raise ValueError("%s: the parts %s are given as good and as bad" % (self.op, self.labels[both][:10].tolist()))
        if bad is not None and not b.size:
            raise ValueError("%s: bad is empty; leave it out when there are no bad samples" % self.op)
        return g, b

    def choice_note(self, g, b) -> list:
        """A word when the items were chosen with the samples that are now to judge them."""
        twice = int(np.isin(self.labels[np.concatenate([g, b])], self.chosen_with).sum())
        return ["%d of these samples were also used to choose the items: %s" % (twice, _HOPEFUL)] if twice else []

    def length(self) -> float:
        """Usual length of the parts in pixels, for the swing that turning gives; nan when the table does not say it."""
        t = self.source
        if "row_min" in t and "col_min" in t and "row_max" in t and "col_max" in t:
            sides = [np.asarray(t[a + "_max"], float) - np.asarray(t[a + "_min"], float) + 1 for a in ("row", "col")]
            return float(np.nanmedian(np.max(sides, axis=0))) if len(self.x) else math.nan
        if t.get("spacing") is None and "width" in t and "height" in t and len(self.x):
            return float(np.nanmedian(np.maximum(np.asarray(t["width"], float), np.asarray(t["height"], float))))
        return math.nan

    def direction_note(self, g, names, turned) -> list:
        """A word when the good parts lie in different directions and an item changes with it."""
        t = self.source
        moving = [n for n in names if n in ITEMS and ITEMS[n].turning != "same"]
        if turned is not None or not moving or "orientation_deg" not in t:
            return []
        longish = np.asarray(t["elongation"], float)[g] if "elongation" in t else np.full(len(g), 2.0)
        spread = _spread_of_angles(np.asarray(t["orientation_deg"], float)[g], longish)
        return [] if spread <= _ALIGNED else [
            "the good samples lie in different directions (%.0f degrees apart), and these items change when a part is turned: %s; "
            "turned=True leaves them out" % (spread, ", ".join(moving))]


def _unwrap(x: np.ndarray, centre: float, period: float) -> np.ndarray:
    return centre + np.mod(x - centre + period / 2, period) - period / 2


def _middle_angle(v: np.ndarray, period: float) -> tuple:
    """Mean direction and how much the values agree on it (1 all equal, 0 every direction)."""
    e = np.exp(2j * np.pi * v / period).mean()
    return float(np.angle(e) * period / (2 * np.pi)), float(abs(e))


# --------------------------------------------------------------------------------------------------------------------- #
# The unit space                                                                                                        #
# --------------------------------------------------------------------------------------------------------------------- #
def _wide(v: np.ndarray, whole: bool, spreads: float = 6.0, beyond: float = 1.5) -> tuple:
    """How far a value may lie before it is unlike anything the good parts showed: 6 standard deviations, or half as far again as the farthest one.

    One value in all of them: half a step for items that go in steps of 1, otherwise nothing but the value itself.
    """
    low, high, mid = float(v.min()), float(v.max()), float(v.mean())
    if high - low <= 1e-9 * max(abs(low), abs(high), 1e-300):
        step = 0.5 if whole and mid == round(mid) else max(abs(mid) * 1e-6, 1e-9)
        return low - step, high + step
    sd = float(v.std(ddof=1))
    return mid - max(spreads * sd, beyond * (mid - low)), mid + max(spreads * sd, beyond * (high - mid))


def _strange(table: "_Table", watch: Mapping) -> tuple:
    """Rows with a value of an item in *watch* far from what the good parts showed, and which items it is for each row."""
    far, why = np.zeros(len(table.x), bool), [[] for _ in range(len(table.x))]
    for n, w in watch.items():
        if n not in table.names:
            continue
        v = table.x[:, table.names.index(n)]
        if w["period"]:
            v = _unwrap(v, (w["low"] + w["high"]) / 2, w["period"])
        with np.errstate(invalid="ignore"):
            out = (v < w["low"]) | (v > w["high"])
        far |= out
        for k in np.flatnonzero(out):
            why[k].append(n)
    return far, why


def _suspects(y: np.ndarray, labels: np.ndarray, names: list) -> dict:
    """Good samples that lie far from most of the others, measured with a middle and a spread that a quarter of wrong ones cannot move.

    Starts from the three quarters that lie closest together (concentration steps from three starts, after Rousseeuw and Van Driessen), then takes in every
    part that a new part of these would not surpass with probability 0.01 / n, until nothing changes. Nobody is removed: a person has to look.
    """
    from scipy import stats
    none = {"label": labels[:0], "md_sq": np.zeros(0), "item": [], "checked": True}
    unclear = {**none, "checked": False}
    n = len(y)
    mid = np.median(y, 0)
    spread = np.subtract(*np.percentile(y, (75, 25), axis=0)) / 1.349
    use = spread > 1e-9 * np.maximum(np.abs(y).max(0), 1e-300)
    if n < 8 or not use.any():
        return unclear
    z = (y[:, use] - mid[use]) / spread[use]
    p, names = z.shape[1], [n_ for n_, u in zip(names, use) if u]
    if n < 5 * p:                                                          # too few for all together: each item for itself
        far = np.abs(z)
        d, limit = far.max(1) ** 2, stats.t.ppf(1 - 0.005 / (n * p), max(int(0.75 * n) - 1, 3)) ** 2 * 1.3
        bad = np.flatnonzero(d > limit)
        return {"label": labels[bad], "md_sq": d[bad], "item": [names[j] for j in far[bad].argmax(1)], "checked": True} if len(bad) <= n // 4 else unclear

    def fit(rows):
        c = np.atleast_2d(np.cov(z[rows], rowvar=False)) + 1e-6 * np.eye(p)
        m = z[rows].mean(0)
        return m, c, np.einsum("ij,ij->i", z - m, np.linalg.solve(c, (z - m).T).T)
    h, best = math.ceil(0.75 * n), None
    length = np.sqrt((z ** 2).sum(1))
    for w in (np.tanh(z), stats.norm.ppf((stats.rankdata(z, axis=0) - 1 / 3) / (n + 1 / 3)), z / np.maximum(length, 1e-9)[:, None]):
        c = np.atleast_2d(np.cov(w, rowvar=False)) + 1e-6 * np.eye(p)
        rows = np.argsort(np.einsum("ij,ij->i", z, np.linalg.solve(c, z.T).T), kind="stable")[:h]
        for _ in range(50):
            m, c, d = fit(rows)
            new = np.argsort(d, kind="stable")[:h]
            if set(new) == set(rows):
                break
            rows = new
        size = np.linalg.slogdet(c)[1]
        if best is None or size < best[0] - 1e-9:
            best = size, d
    d = best[1] * stats.chi2.ppf(0.5, p) / max(float(np.median(best[1])), 1e-300)
    rows = np.flatnonzero(d <= stats.chi2.ppf(1 - 0.01 / n, p))
    m, c = z[rows].mean(0), None
    for _ in range(50):
        if len(rows) < p + 3:
            return unclear
        m, c, d = fit(rows)
        k = len(rows)
        inside = np.isin(np.arange(n), rows)
        own = d * k * (k - p) / (p * (k * k - 1))
        q = d / (k - 1) * k / (k - 1)                                      # those inside: measured without themselves
        left = (k * (k - 2) * k / (k - 1) ** 2) * (d / (k - 1)) / np.maximum(1 - q, 1e-12)
        own = np.where(inside, left * (k - 1) * (k - 1 - p) / (p * ((k - 1) ** 2 - 1)), own)
        new = np.flatnonzero(own <= stats.f.ppf(1 - 0.01 / n, p, k - 1 - p))
        if np.array_equal(new, rows):
            break
        rows = new
    bad = np.setdiff1d(np.arange(n), rows)
    if not len(bad):
        return none
    if len(bad) > n // 4:
        return unclear
    share = (z[bad] - m) * np.linalg.solve(c, (z[bad] - m).T).T
    order = np.argsort(-d[bad], kind="stable")
    return {"label": labels[bad][order], "md_sq": d[bad][order] / p, "item": [names[j] for j in share.argmax(1)[order]], "checked": True}


def _said_of_suspects(who: Mapping, n: int, limit: str = "") -> list:
    if not who["checked"]:
        return ["whether bad parts are among the %d good samples cannot be told: they are too few, or more than a quarter lie far from the rest" % n]
    if not len(who["label"]):
        return ["no good sample lies far from the others; that does not mean that all are good: bad parts that differ little (up to about 5 standard deviations in "
                "one item) cannot be noticed among them"]
    many = len(who["label"]) > 0.05 * n
    show = 10 if many else 12
    first = ", ".join("%s (%s)" % (a, i) for a, i in list(zip(who["label"].tolist(), who["item"]))[:show])
    return ["%d of the %d good samples lie far from the others: %s%s. They may be bad, or good parts may vary that much. If one is bad, bad parts like it will pass%s. Nothing was removed: %s. Bad "
            "samples that differ little cannot be noticed"
            % (len(who["label"]), n, first, ", ..." if len(who["label"]) > show else "", limit,
               "that is more than 5 % of the samples, so do not leave them all out; look at the first 10 only, and call again without those that are not good" if many
               else "look at them and call again without those that are not good")]


def _unmeasured(rest: np.ndarray, own: np.ndarray, shrink: float) -> tuple:
    """Items without any spread in the rows *rest*, and which of the rows *own* differ from these where they do not vary at all.

    Whether the others vary is asked of the others alone. How far off the row is must not decide it: next to a reading of 18230 a true spread of 0.08
    around 10 looks like none. "None" means for an item: within the rounding of its values, as for an item that is constant in all good parts; for a
    sum of items (``y - 4 x``): less than the share _EXACT of the variance, as for an item that is computed from the others.

    With shrinking, sums are looked at only when there are enough different rows to have a spread in every direction; with fewer, some sum is always
    constant by chance, and that is what the shrinking is for. With ``shrink`` 1 every item is measured on its own and no sum counts.
    """
    scale = 1e-9 * np.maximum(np.abs(rest).max(0), np.abs(own).max(0))
    mean, sd = rest.mean(0), rest.std(0, ddof=1)
    flat = sd <= scale
    lost = (flat & (np.abs(own - mean) > scale)).any(1)
    p = int((~flat).sum())
    if p > 1 and shrink < 1 and (not shrink or len(np.unique(rest, axis=0)) > p):
        z, u = ((x[:, ~flat] - mean[~flat]) / sd[~flat] for x in (rest, own))
        _, size, way = np.linalg.svd(z, full_matrices=len(z) < p)
        squares = np.zeros(p)
        squares[:len(size)] = size ** 2
        none = squares < _EXACT * (len(z) - 1)
        if none.any():
            off = (u @ way[none].T) ** 2
            least = np.maximum(squares[none] / _EXACT, np.maximum(_EXACT, 1e-12 * (u ** 2).sum(1))[:, None])      # more than the rounding of the row
            lost |= (off > least).any(1)
    return flat, lost


class _Space:
    """Mean, spread and (shrunk) correlation of good rows for the usable items; everything else is a note."""

    def __init__(self, x: np.ndarray, names: list, periods: dict, shrink: Optional[float], op: str,
                 most_missing: float = _MOST_MISSING, whole_items=()):
        self.op, self.left_out, self.constant, self.notes = op, {}, {}, []
        self.all_names = names
        centre = np.zeros(len(names))
        gone = np.isnan(x).sum(0)
        self.missing = {n: float(k) / len(x) for n, k in zip(names, gone) if k}
        keep = []
        for j, n in enumerate(names):
            v, period = x[:, j], periods[n]
            have = np.isfinite(v)
            if have.sum() < _LEAST_GOOD or gone[j] > max(1, most_missing * len(v)):               # a single gap costs one part, not the item
                self.left_out[n] = "%d of %d good parts (%.1f %%) have no value" % (gone[j], len(v), 100 * gone[j] / len(v))
                continue
            if period:
                centre[j], agree = _middle_angle(v[have], period)
                if agree < 0.5:
                    self.left_out[n] = "the good parts lie in every direction: the angle has no middle"
                    continue
            keep.append(j)
        y = self._straight(x, centre, [periods[n] for n in names])
        whole = np.isfinite(y[:, keep]).all(1) if keep else np.zeros(len(y), bool)
        self.used_rows = whole
        if keep and whole.sum() < _LEAST_GOOD:
            raise ValueError("%s: at least %d good parts with a value for every item are needed, there are %d" % (op, _LEAST_GOOD, whole.sum()))
        usable = []
        for j in keep:
            v = y[whole, j]
            if v.std() <= 1e-9 * max(np.abs(v).max(), 1e-300):
                self.constant[names[j]] = float(v[0])
                self.left_out[names[j]] = "all good parts have the value %.6g: no spread to measure against" % v[0]
            else:
                usable.append(j)
        self.wide = {}
        for j in keep:
            v = y[np.isfinite(y[:, j]), j]
            low, high = _wide(v, names[j] in whole_items)
            if not (periods[names[j]] and high - low >= periods[names[j]]):
                self.wide[names[j]] = {"low": low, "high": high, "period": float(periods[names[j]])}
        usable = self._without_repeats(y[whole], usable, names)
        if not usable:
            told = ["%s (%s)" % i for i in self.left_out.items()]
            more = "; and %d more" % (len(told) - 5) if len(told) > 5 else ""
            hint = "; good parts that are all alike do not show how much a good part may differ: mt_ranges takes such items, or give more samples"
            raise ValueError("%s: no item is left for a unit space: %s%s%s" % (op, "; ".join(told[:5]), more, hint if self.constant else ""))
        self.at, self.names = np.array(usable), [names[j] for j in usable]
        self.centre, self.period = centre[usable], np.array([periods[n] for n in self.names])
        self.fit(self._straight(x[:, usable], self.centre, self.period)[whole], shrink)

    @staticmethod
    def _straight(x, centre, period):
        """Angles brought to the side of their centre, everything else as it is."""
        y = np.array(x, np.float64)
        for j, p in enumerate(period):
            if p:
                y[:, j] = _unwrap(y[:, j], centre[j], p)
        return y

    def _without_repeats(self, y, usable, names):
        """Leaves out items that the ones before them already give, one after the other (a Cholesky step each)."""
        if len(usable) < 2:
            return usable
        r = np.atleast_2d(np.corrcoef(y[:, usable], rowvar=False))
        plenty = len(y) >= _ENOUGH * len(usable)                  # with fewer rows than that, chance alone fits an item by the others
        different = len(np.unique(y[:, usable], axis=0))         # copies of a part add nothing: beyond this many less one, any item fits
        kept, low = [], np.zeros((len(usable), len(usable)))
        for k in range(len(usable)):
            m = len(kept)
            if m:
                pair = np.abs(r[k, kept])
                row = np.linalg.solve(low[:m, :m], r[kept, k])
                rest = 1.0 - float(row @ row)
                if not plenty and (rest >= _EXACT or m >= different - 1):
                    rest = 1.0
                if min(rest, 1.0 - float(pair.max()) ** 2) < _SAME:
                    first = names[usable[kept[int(pair.argmax())]]]
                    self.left_out[names[usable[k]]] = ("nearly the same as %s (correlation %.4f)" % (first, r[k, kept[int(pair.argmax())]])
                                                       if 1 - pair.max() ** 2 < _SAME else "follows from the other items, most of all %s" % first)
                    continue
                low[m, :m], low[m, m] = row, math.sqrt(max(1.0 - float(row @ row), _SAME))
            else:
                low[0, 0] = 1.0
            kept.append(k)
        return [usable[k] for k in kept]

    def fit(self, y, shrink):
        self.rows = y
        n, p = self.n, self.p = y.shape
        self.mean, self.std, self.corr, self.inv, _, _ = _mt_unit_space(y, self.op)
        self.std = np.asarray(self.std).reshape(-1)
        given = shrink is not None
        if not given:
            shrink = 0.0 if n >= _ENOUGH * p else self._ledoit_wolf()
            if shrink:
                self.notes.append("%d good parts for %d items are few (%d or more are usual): the correlation is drawn %.0f %% towards none (Ledoit and "
                                  "Wolf); fewer items or more good parts are better" % (n, p, _ENOUGH * p, 100 * shrink))
        elif not 0 <= shrink <= 1:
            raise ValueError("%s: shrink must be from 0 to 1, got %r" % (self.op, shrink))
        elif not shrink and n < p + 2:
            raise ValueError("%s: %d good parts cannot give a correlation of %d items without shrink; at least %d are needed" % (self.op, n, p, p + 2))
        self.shrink = float(shrink)
        if p > 1 and np.linalg.eigvalsh(self.shrunk())[0] < _FLAT:
            different = len(np.unique(y, axis=0))
            if given:
                raise ValueError("%s: with shrink=%g the correlation of %s cannot be inverted: only %d of the %d good parts differ, or an item follows from the "
                                 "others; leave shrink out" % (self.op, shrink, ", ".join(self.names[:8]) + (", ..." if p > 8 else ""), different, n))
            self.shrink = max(self.shrink, _AGAIN)
            self.notes.append("in these %d good parts (%d of them different) some of the %d items follow from the others: the correlation is drawn %.0f %% towards "
                              "none; good parts that differ more are better" % (n, different, p, 100 * self.shrink))
        if self.shrink:
            self.inv = np.linalg.inv(self.shrunk())

    def shrunk(self):
        return (1 - self.shrink) * self.corr + self.shrink * np.eye(self.p)

    def _ledoit_wolf(self) -> float:
        """Share of the identity in the estimate with the least expected error (Ledoit, Wolf 2004, Lemma 3.4), for standardised items."""
        z = (self.rows - self.mean) / self.rows.std(axis=0)
        s = z.T @ z / self.n
        off = float(((s - np.eye(self.p)) ** 2).sum())
        noise = (float((np.einsum("ij,ij->i", z, z) ** 2).sum()) / self.n - float((s ** 2).sum())) / self.n
        return float(min(max(noise / off, 0.0), 1.0)) if off > 0 else 1.0

    def straight(self, x):
        return self._straight(x[:, self.at], self.centre, self.period)

    def md_sq(self, x) -> np.ndarray:
        """Squared distance / number of items for rows of the whole table; nan where a value is missing."""
        y = self.straight(x)
        out = np.full(len(y), np.nan)
        whole = np.isfinite(y).all(1)
        if whole.any():
            out[whole] = _mt_md(y[whole], self.mean, self.std, self.inv) ** 2
        return out

    def parts(self, x) -> np.ndarray:
        """Share of every item in ``md_sq``; the shares of a row add up to it."""
        z = (self.straight(x) - self.mean) / self.std
        return z * (z @ self.inv) / self.p

    def held_out(self) -> np.ndarray:
        """``md_sq`` of every good row from the unit space of the *other* good rows: what a new good part will have.

        Without shrinking this follows from the distance itself, no matrix is inverted again (Sherman and Morrison); otherwise in ten parts.
        ``nan`` where the others do not vary in some direction in which the row differs from them (see :func:`_unmeasured`): there is nothing to
        measure it against, and neither what a division by the rounding gives (4.8e12) nor the share of the shrinking may become a limit.
        """
        n, y = self.n, self.rows
        if not self.shrink and (n > self.p + 2 or n == self.p + 2 > 10):          # as few rows as that, and in parts: no inverse is left
            q = _mt_md(y, self.mean, self.std, self.inv) ** 2 * self.p / (n - 1)
            c = n / (n - 1)
            left = 1 - c * q                                               # share of the variance in the direction of the row that the others have
            out = c * c * (n - 2) * q / np.maximum(left, 1e-12) / self.p
            for i in np.flatnonzero(left < 1e-6):                          # hardly anything left of the difference: straight from the others
                out[i] = self._by_others(np.array([i]))[0]
            return out
        out = np.empty(n)
        order = np.random.default_rng(0).permutation(n)
        for part in np.array_split(order, min(n, 10)):
            out[part] = self._by_others(part)
            if len(part) > 1:                                              # the rows held back together may be the ones that can measure each other
                for i in part[np.isnan(out[part])]:
                    out[i] = self._by_others(np.array([i]))[0]
        return out

    def _by_others(self, part) -> np.ndarray:
        """``md_sq`` of the good rows *part* from the unit space of all the others; nan where these cannot measure it."""
        rest, own = np.delete(self.rows, part, 0), self.rows[part]
        flat, lost = _unmeasured(rest, own, self.shrink)
        if flat.any():                                                     # an item without a spread has no say, whatever its unit
            rest, own = np.where(flat, 0.0, rest), np.where(flat, 0.0, own)
        mean, std, corr, _, _, _ = _mt_unit_space(rest, self.op)
        inv = np.linalg.inv((1 - self.shrink) * corr + self.shrink * np.eye(self.p)) if self.shrink else np.linalg.pinv(corr)
        d = _mt_md(own, mean, np.asarray(std).reshape(-1), inv) ** 2
        d[lost] = np.nan
        return d

    def answer(self) -> dict:
        own = _mt_md(self.rows, self.mean, self.std, self.inv) ** 2
        return {"items": list(self.names), "n": self.n, "p": self.p, "mean": self.mean, "std": self.std, "corr": self.corr, "inv_corr": self.inv,
                "shrink": self.shrink, "periods": {n: float(v) for n, v in zip(self.names, self.period) if v},
                "centres": {n: float(c) for n, c, v in zip(self.names, self.centre, self.period) if v}, "md_sq": own,
                "md_sq_mean": float(own.mean()), "md_sq_new": self.held_out(), "left_out": dict(self.left_out), "constant": dict(self.constant),
                "missing": dict(self.missing), "watch": {n: w for n, w in self.wide.items() if n not in self.names}, "units": dict(self.units),
                "suspects": self.suspects}


def _from_answer(space: Mapping, table: _Table, op: str) -> _Space:
    s = object.__new__(_Space)
    try:
        s.op, s.names, s.n, s.p, s.shrink = op, list(space["items"]), int(space["n"]), int(space["p"]), float(space["shrink"])
        s.mean, s.std, s.inv = (np.asarray(space[k], np.float64) for k in ("mean", "std", "inv_corr"))
        s.period = np.array([space["periods"].get(n, 0.0) for n in s.names])
        # an angle is cut open opposite the mean direction, which is not the mean of the opened values; answers without centres have only that
        s.centre = np.array([(space.get("centres") or {}).get(n, m) for n, m in zip(s.names, s.mean)], np.float64)
    except (KeyError, TypeError, AttributeError):
        raise ValueError("%s: the first argument must be the answer of mt_space" % op) from None
    if s.mean.shape != (s.p,) or s.std.shape != (s.p,) or s.inv.shape != (s.p, s.p) or len(s.names) != s.p or not (s.std > 0).all() or not np.isfinite(s.centre).all():
        raise ValueError("%s: the unit space is damaged: mean, std and inv_corr do not fit its %d items" % (op, s.p))
    s.at = np.array([table.names.index(n) for n in s.names])
    return s


def _build(t: _Table, g: np.ndarray, shrink, notes: list, most_missing: float, look=True) -> _Space:
    if len(g) < _LEAST_GOOD:
        raise ValueError("%s: at least %d good parts are needed, got %d" % (t.op, _LEAST_GOOD, len(g)))
    s = _Space(t.x[g], t.names, t.periods, shrink, t.op, most_missing, t.whole)
    s.units = {n: t.units[n] for n in s.names + list(s.left_out) if n in t.units}
    if not look:
        return s
    notes += s.notes
    if s.left_out:
        notes.append("left out: " + "; ".join("%s: %s" % i for i in s.left_out.items()))
    if s.constant:
        notes.append("%s: the same in all good parts, so how much it may differ is not known; mt_distance calls a part with another value unknown"
                     % ", ".join(s.constant))
    lost = int((~s.used_rows).sum())
    if lost:
        holes = np.isnan(t.x[np.ix_(g, s.at)]).sum(0)
        most = np.argsort(-holes, kind="stable")[:5]
        notes.append("%d good parts are not used, because a value is missing: %s; one missing value leaves a part without a distance. Most are missing in %s"
                     % (lost, t.labels[g][~s.used_rows][:10].tolist(), ", ".join("%s (%d)" % (s.names[j], holes[j]) for j in most if holes[j])))
    s.suspects = _suspects(s.rows, t.labels[g][s.used_rows], s.names)
    notes += _said_of_suspects(s.suspects, len(g))
    if len(s.suspects["label"]):
        rest = g[~np.isin(t.labels[g], s.suspects["label"])]
        s.suspects["md_sq_new_without"] = np.zeros(0)
        try:
            again = _Space(t.x[rest], t.names, t.periods, shrink, t.op, most_missing, t.whole)
            if again.names == s.names:
                s.suspects["md_sq_new_without"] = again.held_out()
        except ValueError:                                                 # too few or too much alike without them
            pass
    said = _two_kinds(s)
    if said:
        notes.append(said)
    return s


def _alone(d: np.ndarray, labels: np.ndarray) -> list:
    """A word about good parts that the others cannot measure."""
    who = labels[np.isnan(d)]
    return ["the good parts %s have no md_sq_new (nan): without them the others do not vary there, so nothing tells how far off they are. They do not count "
            "for the limit; look at them" % who[:10].tolist()] if len(who) else []


def _share(v, op) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float, np.number)) or not 0 <= v <= 1:
        raise ValueError("%s: most_missing must be a share from 0 to 1, got %r" % (op, v))
    return float(v)


def _not_too_many(s: _Space, bad: np.ndarray, most, op: str, times: int) -> None:
    """Refuses before the work begins, with the time it would take here and another way."""
    limit = _MOST_ITEMS[op] if most is None else most
    if isinstance(limit, bool) or not isinstance(limit, (int, np.integer)) or limit < 1:
        raise ValueError("%s: most_items must be a whole number from 1, got %r" % (op, most))
    if s.p <= limit:
        return
    k = max(int(s.p - 1).bit_length() + 1, 2)
    half, z, corr = np.arange(s.p) % 2 == 0, (bad - s.mean) / s.std, s.shrunk()
    start = time.perf_counter()
    for _ in range(3):
        _sn(z, corr, half)
    minutes = (time.perf_counter() - start) / 3 * 2 ** k * times / 60
    raise ValueError(
        "%s: %d items are more than %d (most_items); trying them out takes about %s here%s. Leave out what cannot matter, or choose first, with "
        "samples of their own: f = mt_items(table, good[::2], bad[::2]%s), then mt_optimize(table, good[1::2], bad[1::2], items=f). Not with the same "
        "samples: %s" % (op, s.p, limit, "%.0f minutes" % minutes if minutes >= 1.5 else "%.0f seconds" % max(60 * minutes, 1),
                         "" if op == "mt_items" else ", the limits not counted",
                         "" if s.p <= _MOST_ITEMS["mt_items"] else ", most_items=%d" % s.p, _HOPEFUL))


def _two_kinds(s: _Space) -> str:
    """A word when the good parts form two groups with hardly anything between them. One unit space over both lets what lies between pass.

    Each item, and the three directions of largest spread, are cut into two groups of least variance. The middle third between their centres holds
    21 % of a normal distribution and 17 % of an even one; it must hold significantly less than 15 %, and below 5 %.
    The centres must also lie 4 or more standard deviations of the groups apart. On real tables true groups had 4.7 and more; long tails and values
    rounded to a few steps came to 3.2.
    """
    from scipy import stats
    z = (s.rows - s.mean) / s.std
    n = s.n
    if s.p > 1:
        z = np.hstack([z, z @ np.linalg.eigh(s.corr)[1][:, :-4:-1]])
    v = np.sort(z, axis=0)
    left = np.arange(1, n)[:, None]
    total = np.cumsum(v, 0)
    a, b = total[:-1] / left, (total[-1] - total[:-1]) / (n - left)
    k = (left * a ** 2 + (n - left) * b ** 2).argmax(0)
    worst = (_APART, 0, 0)
    for j in range(v.shape[1]):
        low, high, share = a[k[j], j], b[k[j], j], (k[j] + 1) / n
        between = int(((v[:, j] > (2 * low + high) / 3) & (v[:, j] < (low + 2 * high) / 3)).sum())
        if (0.15 <= share <= 0.85 and between < 0.05 * n and len(np.unique(v[:, j])) >= 10
                and stats.binom.cdf(between, n, 0.15) < 0.01 / v.shape[1]):
            inside = math.sqrt((((v[:k[j] + 1, j] - low) ** 2).sum() + ((v[k[j] + 1:, j] - high) ** 2).sum()) / n)
            worst = max(worst, ((high - low) / max(inside, 1e-12), j, k[j] + 1))
    if not worst[2]:
        return ""
    return ("the good parts form two separate groups (%s; %d and %d parts): one unit space spans both and can let pass what lies between. If these are two "
            "kinds of parts, try one for each (group_kmeans finds them) and compare, each then has fewer samples; if the item is a setting of the machine "
            "and not of the part, leave it out; if there is only one kind of part, look whether the regions are cut out alike" % (
                "clearest in %s" % s.names[worst[1]] if worst[1] < s.p else "seen in all items together", worst[2], n - worst[2]))


def mt_space(table: dict, good: list[int] | None = None, items: str | list[str] | None = None, turned: bool | None = None, shrink: float | None = None,
             periods: dict | None = None, most_missing: float = 0.05) -> dict:
    """The unit space of the MT method: what good parts look like, as mean, spread and correlation of their features.

    Parameters
    ----------
    table : dict
        One row per part, as :func:`object_table` gives it, or any mapping of names to columns of numbers.
    good : list of int, optional
        Numbers (``label``) of the good parts. Default: all rows are good.
    items : str, list or dict, optional
        Items to use, or the answer of :func:`mt_items` (its ``use``). Default: all numbers of the table without places and angles.
    turned : bool, optional
        ``True``: the parts lie in any direction, leave out items that change with it. As in :func:`object_suggest`.
    shrink : float, optional
        How far the correlation is drawn towards none, 0 to 1. Default 0 with at least three good parts per item, otherwise the share by Ledoit and
        Wolf, and a note.
    periods : dict, optional
        Period of columns that are angles, for example ``{"turn": 360}``. Those of :func:`object_table` are known.
    most_missing : float
        An item that a larger share of the good parts lacks is left out (never for a single part). One missing value leaves a part without a distance.
        With 1 no item goes for that reason. On a real table (SECOM, 590 items) 0.05 left 11 % of the good parts without a distance, 0.2 left 38 %.

    Returns
    -------
    dict
        ``items`` (those in use), ``mean``, ``std``, ``corr``, ``inv_corr``, ``n``, ``p``, ``shrink``, ``periods``, ``centres`` (mean direction of each angle: it is measured from there);
        ``md_sq`` of the good parts (mean ``(n - 1) / n``), ``md_sq_new`` (of each good part measured by the others: what new good parts will have,
        larger than 1; ``nan`` when the others are all alike there, so that nothing measures it);
        ``suspects`` (good samples far from most others, perhaps bad ones: ``label``, ``md_sq``, ``item``; ``checked`` False: could not be told; nothing is removed), ``watch`` (items that are not
        in the distance, and from where on a value is unlike all good parts), ``units``,
        ``left_out`` (item to reason), ``missing`` (item to the share of the good parts that lack it, also for items in use), ``constant`` (items with a
        single value among the good parts) and ``notes``. An empty input or fewer than
        5 good parts raise ``ValueError``.

    Notes
    -----
    What happens to difficult items, always with a reason in ``left_out``: a value that is the same in all good parts has no spread; an item that
    repeats another (correlation above 0.9995) or follows from the others would make the correlation unsolvable, the first one stays;
    an item that many good parts lack goes (*most_missing*), otherwise the parts without a value go. An angle is measured from the mean
    direction, so that -179 and 179 are 2 apart; when the good parts lie in every direction it goes.

    The method of the adjoint matrix (MTA) is not offered: for every solvable matrix it is the same distance times the determinant, and
    for a matrix that lacks two or more ranks the adjoint is zero.

    Examples
    --------
    >>> import numpy as np
    >>> r = np.random.default_rng(0); a = r.normal(size=60)
    >>> s = mt_space({"length": 50 + a, "weight": 9 + 0.2 * a + 0.05 * r.normal(size=60), "holes": np.zeros(60)})
    >>> s["items"], round(s["md_sq_mean"] * 60, 6), list(s["left_out"])
    (['length', 'weight'], 59.0, ['holes'])
    """
    t = _Table("mt_space", table, items, periods, turned)
    g = np.arange(len(t.x)) if good is None else t.rows(good, "good")
    s = _build(t, g, shrink, t.notes, _share(most_missing, "mt_space"))
    out = s.answer()
    return {**out, "notes": t.notes + _alone(out["md_sq_new"], t.labels[g][s.used_rows]) + t.direction_note(g, s.names, turned)}


def mt_distance(space: dict, table: dict) -> dict:
    """The table with the Mahalanobis distance of every part from the unit space as a further column, ``md_sq``.

    Parameters
    ----------
    space : dict
        Answer of :func:`mt_space`.
    table : dict
        Table with at least the items of the unit space, in the same units.

    Returns
    -------
    dict
        The table with two more columns: ``md_sq`` (squared distance / number of items, about 1 for good parts; ``nan`` = unknown: a value
        is missing, or an item that the distance does not use is far from all good samples, ``missing`` tells which) and
        ``md_item`` (the item with the largest share in it). Keep or drop with ``select_rows(answer, "md_sq < 2.4")``. An empty input (no
        rows) gives empty columns.

    Examples
    --------
    >>> import numpy as np
    >>> r = np.random.default_rng(0); a = r.normal(size=60)
    >>> s = mt_space({"length": 50 + a, "weight": 9 + 0.2 * a + 0.05 * r.normal(size=60)})
    >>> t = mt_distance(s, {"length": [50.0, 51.5], "weight": [9.0, 8.7]})      # the second: each within 1.5 sigma, together impossible
    >>> [bool(v) for v in t["md_sq"] < 5]
    [True, False]
    """
    op = "mt_distance"
    if not isinstance(space, Mapping) or "items" not in space:
        raise ValueError("%s: the first argument must be the answer of mt_space" % op)
    table, watch = _as_mapping(table, op), space.get("watch") or {}
    seen = [n for n in watch if n in table and n not in space["items"]]
    t = _Table(op, table, [*space["items"], *seen], {**{n: watch[n]["period"] for n in seen if watch[n]["period"]}, **(space.get("periods") or {})}, exact=True)
    _same_units(op, space.get("units") or {}, t.units)
    out = _with_distance(_from_answer(space, t, op), t, watch)
    blind = [n for n in watch if n not in table]
    if blind:
        out["notes"] = [*out.get("notes", ()), "not in this table, so nobody looks whether they are far off: %s" % ", ".join(blind)]
    return out


def _with_distance(s: _Space, t: _Table, watch: Mapping) -> dict:
    d = s.md_sq(t.x)
    gap = np.isnan(d)
    far, why = _strange(t, watch)
    if t.beside is not None:
        more, other = _strange(t.beside, watch)
        far, why = far | more, [a + b for a, b in zip(why, other)]
    d[far] = np.nan
    none = np.isnan(d)
    weight = np.where(none[:, None], -np.inf, s.parts(t.x)) if len(d) else np.zeros((0, s.p))
    worst = np.array(s.names, dtype=object)[weight.argmax(1)] if len(d) else np.zeros(0, object)
    worst[none] = None
    out = dict(t.source)
    old = [n for n in t.source.get("columns", [n for n in t.source if np.ndim(t.source[n]) == 1]) if n not in ("md_sq", "md_item")]
    out.update(md_sq=d, md_item=worst, columns=[*old, "md_sq", "md_item"])
    if "units" in out:
        out["units"] = {**out["units"], "md_sq": "-", "md_item": "-"}
    if none.any():
        out["missing"] = {**dict(out.get("missing", {})), "md_sq": [
            {"reason": r, "labels": q} for r, q in [("an item of the unit space has no value", t.labels[gap])] + [
                ("%s is far from all good samples, and the distance does not look at it" % n, t.labels[[n in w for w in why]]) for n in watch] if len(q)]}
    return out


# --------------------------------------------------------------------------------------------------------------------- #
# Which items                                                                                                           #
# --------------------------------------------------------------------------------------------------------------------- #
def _two_level(p: int) -> tuple:
    """Two-level orthogonal array for *p* items, True = the item is used: published up to L16, then by the same rule.

    The items get the last half of the columns. What two items do only together falls on a column of the first half then; with the items on the
    first columns, a pair (length and width) would be credited to whatever stands on the third.
    """
    k = max(int(p - 1).bit_length() + 1, 2)
    name = "L%d" % 2 ** k
    plan = _oa_published(name, "mt_items") == 1 if k <= 4 else _regular_array(k)
    return name, plan[:, 2 ** (k - 1) - 1:][:, :p]


def _regular_array(k: int) -> np.ndarray:
    """L(2^k) in Taguchi's order of the columns: column c is the parity of the run number under the bits of c, highest bit first."""
    run, col = np.arange(2 ** k)[:, None], np.arange(1, 2 ** k)
    flipped = sum(((col >> i) & 1) << (k - 1 - i) for i in range(k))
    odd = run & flipped
    parity = sum((odd >> i) & 1 for i in range(k)) % 2
    return parity == 0


def _sn(z: np.ndarray, corr: np.ndarray, use: np.ndarray) -> float:
    """Larger-the-better SN ratio in dB of the distances of bad parts with some of the items; none at all counts as distance 1."""
    if not use.any():
        return 0.0
    y = z[:, use]
    d = np.einsum("ij,ij->i", y, np.linalg.solve(corr[np.ix_(use, use)], y.T).T) / use.sum()
    return spc_mt_sn_ratio(np.sqrt(np.maximum(d, _FLOOR)))["sn_ratio_db"]


def _gains(s: _Space, bad: np.ndarray, plan: np.ndarray) -> tuple:
    """SN ratio of every run of the plan, and for every item its mean with and without the item."""
    z = (bad - s.mean) / s.std
    r = s.shrunk()
    sn = np.array([_sn(z, r, use) for use in plan])
    with_it = np.array([sn[plan[:, j]].mean() for j in range(s.p)])
    without = np.array([sn[~plan[:, j]].mean() for j in range(s.p)])
    return sn, with_it, without


def _steady(s: _Space, bad: np.ndarray, plan: np.ndarray, gain: np.ndarray, repeats: int) -> np.ndarray:
    """Share of the repeats, with good and bad parts drawn anew, in which the gain of an item has the same sign."""
    same, rng = np.zeros(s.p), np.random.default_rng(0)
    again = object.__new__(_Space)
    again.p = s.p
    least = np.linalg.eigvalsh(s.corr)[0]
    for _ in range(repeats):
        rows = s.rows[rng.integers(0, s.n, s.n)]
        again.mean, std = rows.mean(0), rows.std(0, ddof=1)
        again.std = np.where(std > 1e-9 * s.std, std, s.std)
        z = (rows - again.mean) / again.std
        again.corr = z.T @ z / (s.n - 1)
        np.fill_diagonal(again.corr, 1.0)
        again.shrink = s.shrink or (0.0 if s.n >= _ENOUGH * s.p else _AGAIN)          # a sample drawn anew has fewer different rows
        if np.linalg.eigvalsh(again.shrunk())[0] < (_FLAT if again.shrink else max(1e-3 * least, 1e-9)):     # and may lose what told two items apart
            again.shrink = max(again.shrink, _AGAIN)
        _, with_it, without = _gains(again, bad[rng.integers(0, len(bad), len(bad))], plan)
        same += (with_it > without) == (gain > 0)
    return same / repeats


def _pick(s: _Space, bad: np.ndarray, gain: np.ndarray, steady: np.ndarray) -> np.ndarray:
    """The items worth using: a gain that is still there with other samples. Never none; all of them, when these say clearly more together.

    The gain of an item is a mean over sets of other items. Two items that only tell something as a pair (long *and* light) can both come out
    negative; the SN ratio of the whole set shows it.
    """
    use = (gain > 0) & (steady >= _STEADY)
    if not use.any():
        use[gain.argmax()] = True
    z, corr, every = (bad - s.mean) / s.std, s.shrunk(), np.ones(s.p, bool)
    return every if not use.all() and _sn(z, corr, every) > _sn(z, corr, use) + _TOGETHER else use


def _choose(s: _Space, bad: np.ndarray, repeats: int) -> list:
    """Places (in the unit space) of the items worth using."""
    if s.p == 1:
        return [0]
    plan = _two_level(s.p)[1]
    _, a, b = _gains(s, bad, plan)
    return np.flatnonzero(_pick(s, bad, a - b, _steady(s, bad, plan, a - b, repeats))).tolist()


def _with_a_say(s: _Space, t: "_Table", b) -> tuple:
    """Bad parts that choose the items: those with a value for every item that are not unknown whatever is chosen, being far from all good
    samples in an item that the distance cannot use. The second answer is False when none is left; the first then has the unknown ones."""
    y, far = s.straight(t.x[b]), _beyond(s, t)[b]
    whole = np.isfinite(y).all(1)
    some = bool((whole & ~far).any())
    return y[whole & ~far] if some else y[whole], some


def _whole(s: _Space, x: np.ndarray) -> np.ndarray:
    y = s.straight(x)
    return y[np.isfinite(y).all(1)]


def mt_items(table: dict, good: list[int], bad: list[int], items: str | list[str] | None = None, turned: bool | None = None, shrink: float | None = None,
             periods: dict | None = None, repeats: int = 20, most_missing: float = 0.05, most_items: int | None = None) -> dict:
    """Which features tell bad parts from good ones: gain in SN ratio of using each, from an orthogonal array.

    Every item is a factor with the levels *used* and *not used*. For each run of the array the distances of the bad parts are computed with the
    items of that run and put into the larger-the-better SN ratio; the gain of an item is the mean with it minus the mean without it. A
    positive gain says that the bad parts stand out more when the item is used.

    Parameters
    ----------
    table, good, items, turned, shrink, periods, most_missing
        As in :func:`mt_space`.
    bad : list of int
        Numbers of the bad parts. The gains are about these; a kind of fault that is not among them has no say, nor has a part that is far from all
        good ones in an item without a spread: it is unknown whatever is chosen (``notes`` says how many).
    repeats : int
        So often the gains are computed again from samples drawn anew (with repetition), to see which signs hold; 5 or more.
    most_items : int, optional
        With more items than this ``ValueError`` before the work begins, with the time it would take. Default 600.

    Returns
    -------
    dict
        ``item``, ``gain`` (dB, largest first), ``sn_used``, ``sn_unused`` and ``steady`` (share of the repeats with the same sign of the gain); ``use``
        (a gain above 0 in at least 9 of 10 repeats; or all items, when these together have an SN ratio more than 1 dB higher) and ``drop`` (the others),
        ``unsure`` (those in ``drop`` that do have a gain above 0, but not
        steadily; the textbooks would use them); ``array`` (L4, L8, L16 as published, then L32, L64, ... by the
        same rule; the items stand on the columns that no pair of items disturbs), ``runs`` (yes/no table) with ``run_sn``; ``sn_all``, ``sn_use`` (all
        items, and those in ``use``); ``samples`` (numbers of the ``good`` and ``bad`` parts it is based on), ``left_out``, ``missing`` and ``notes``.
        An empty input raises ``ValueError``.

    Notes
    -----
    An item that is alike in good and bad parts can still have a gain, when it goes along with a useful one: it tells what the useful one should
    have been. With many items (more than about 30) chance lets useless ones through as well.

    To check a choice, give the whole answer to :func:`mt_optimize` as *items*, with other samples: ``f = mt_items(t, good[::2], bad[::2])``, then
    ``mt_optimize(t, good[1::2], bad[1::2], items=f)``. With the same samples it says so in ``notes``: the numbers are too good then.

    Examples
    --------
    >>> import numpy as np
    >>> r = np.random.default_rng(1); x = r.normal(size=(60, 4)); x[50:, 0] += 5
    >>> f = mt_items({k: x[:, j] for j, k in enumerate("abcd")}, good=range(1, 51), bad=range(51, 61))
    >>> f["use"], f["array"]
    (['a'], 'L8')
    """
    op = "mt_items"
    t = _Table(op, table, items, periods, turned)
    g, b = t.groups(good, bad)
    if isinstance(repeats, bool) or not 5 <= int(repeats) <= 10000:
        raise ValueError("%s: repeats must be 5 to 10000, got %r" % (op, repeats))
    s = _build(t, g, shrink, t.notes, _share(most_missing, op))
    _not_too_many(s, _whole(s, t.x[b]), most_items, op, int(repeats) + 1)
    return {**_item_answer(s, t, g, b, int(repeats)), "samples": {"good": t.labels[g], "bad": t.labels[b]}, "left_out": s.left_out, "missing": s.missing,
            "units": s.units, "suspects": s.suspects, "watch": s.wide, "notes": t.notes + t.direction_note(g, s.names, turned)}


def _item_answer(s: _Space, t: _Table, g, b, repeats: int) -> dict:
    y, some = _with_a_say(s, t, b)
    if not len(y):
        raise ValueError("%s: no bad part has a value for every item" % t.op)
    whole = len(_whole(s, t.x[b]))
    if whole < len(b):
        t.notes.append("%d bad parts are not used, because a value is missing" % (len(b) - whole))
    if not some:
        t.notes.append("every bad part is unknown already (far from all good samples in an item that the distance cannot use), so there is nothing to choose "
                       "the items by: all are kept")
    elif len(y) < whole:
        t.notes.append("%d bad parts have no say in the choice of the items: they are far from all good samples in an item that the distance cannot use, and "
                       "so unknown whatever is chosen" % (whole - len(y)))
    name, plan = _two_level(s.p)
    if s.p == 1:
        name, plan = "none", np.array([[True], [False]])
        t.notes.append("a single item: there is nothing to choose")
    run, a, c = _gains(s, y, plan)
    gain = a - c
    steady = _steady(s, y, plan, gain, repeats) if s.p > 1 else np.ones(1)
    order = np.argsort(-gain, kind="stable")
    use = _pick(s, y, gain, steady) if some else np.ones(s.p, bool)
    if not some:
        pass
    elif use.all() and not ((gain > 0) & (steady >= _STEADY)).all() and s.p > 1:
        t.notes.append("all items are kept, also those without a gain: together they set the bad parts farther apart than the ones with a gain do; "
                       "some tell something only as a pair")
    elif gain.max() <= 0:
        t.notes.append("no item has a positive gain: the bad parts do not stand out from the good ones; %s is the least bad" % s.names[order[0]])
    if len(y) < 5:
        t.notes.append("only %d bad parts: the gains tell about these parts, not about the kind of fault" % len(y))
    z, corr = (y - s.mean) / s.std, s.shrunk()
    return {"item": [s.names[j] for j in order], "gain": gain[order], "sn_used": a[order], "sn_unused": c[order],
            "steady": steady[order], "use": [s.names[j] for j in order if use[j]],
            "drop": [s.names[j] for j in order if not use[j]], "unsure": [s.names[j] for j in order if not use[j] and gain[j] > 0],
            "array": name, "runs": plan[:, order], "run_sn": run,
            "sn_all": _sn(z, corr, np.ones(s.p, bool)), "sn_use": _sn(z, corr, use)}


# --------------------------------------------------------------------------------------------------------------------- #
# Where to draw the line for the distance                                                                               #
# --------------------------------------------------------------------------------------------------------------------- #
def _positive(v, name, op, high=math.inf):
    if isinstance(v, bool) or not isinstance(v, (int, float, np.number)) or not 0 < float(v) < high:
        raise ValueError("%s: %s must be a number above 0%s, got %r" % (op, name, "" if high == math.inf else " and below %g" % high, v))
    return float(v)


def _least_loss(good: np.ndarray, bad: np.ndarray, cost: float, positive: bool = True) -> tuple:
    """Limit with the least (dropped good + cost x missed bad): keep what lies below. Of equal ones the widest gap: in the logarithm for
    distances, as it is for scores of either sign (*positive* False)."""
    v = np.unique(np.concatenate([good, bad]))
    drop = len(good) - np.searchsorted(np.sort(good), v, "right")          # limit just above v[i]
    miss = np.searchsorted(np.sort(bad), v, "right")
    loss = np.concatenate([[len(good)], drop + cost * miss])
    if not positive:
        ends = np.concatenate([[v[0] - 1.0], v, [v[-1] + 1.0]])
        best = np.flatnonzero(loss <= loss.min() + 1e-9)
        k = int(best[np.diff(ends)[best].argmax()])
        return (float(ends[k]) + float(ends[k + 1])) / 2, float(loss[k])
    ends = np.concatenate([[v[0] / 2], v, [v[-1] * 2 or 1.0]])
    wide = np.log(np.maximum(ends[1:], 1e-300)) - np.log(np.maximum(ends[:-1], 1e-300))
    best = np.flatnonzero(loss <= loss.min() + 1e-9)
    k = int(best[wide[best].argmax()])
    low, high = float(ends[k]), float(ends[k + 1])
    if low == high:                                                         # a distance of exactly 0 and nothing kept
        return low, float(loss[k])
    return _limit_between(low, high, math.sqrt(low * high) if low > 0 else None), float(loss[k])


def mt_limit(good: Any, bad: Any = None, miss_cost: float = 1.0, allowed: float | None = None) -> dict:
    """The limit of ``md_sq`` above which a part is dropped, from the cost of a missed bad part or the share of good parts to lose.

    Parameters
    ----------
    good : dict or array_like
        Answer of :func:`mt_space`, or ``md_sq`` of good parts that were *not* used for the unit space (those that were look closer than new ones).
    bad : array_like, optional
        ``md_sq`` of bad parts. Then, without *allowed*, the limit is where ``dropped good parts + miss_cost x missed bad parts`` is least.
    miss_cost : float
        What a missed bad part costs, when a good part dropped costs 1.
    allowed : float, optional
        Share of the good parts that may be dropped, for example 0.01. Default without *bad*: 0.01.

    Returns
    -------
    dict
        ``limit``; ``by``: ``"loss"``, ``"counted"`` (from the good parts themselves, when 5 or more lie beyond the limit, or 1 or more and F does not fit), ``"F"`` (from the
        distribution that ``md_sq`` of new parts has when the items are normally distributed) or ``"largest good part"`` (a good part lies beyond
        that, or there is no such distribution); ``counted`` and ``F`` (both limits, ``nan`` when there is none); ``fit`` (does that distribution hold:
        ``p_value`` of a Kolmogorov-Smirnov test, and the ``share_beyond`` its 95 % line, which
        should be 0.05); ``dropped_good``, ``missed_bad`` (shares among the samples given, ``nan`` without bad ones), ``curve`` (``limit``, ``dropped``,
        ``missed``, to draw), ``suspects`` (as in :func:`mt_space`, None for bare distances), ``limit_without_suspects`` (``nan``: none, or not known) and ``notes``. An empty input raises ``ValueError``.

    Examples
    --------
    >>> mt_limit([0.4, 0.8, 1.1, 1.9, 0.7], bad=[1.5, 6.0, 9.0], miss_cost=5)["limit"]
    1.28
    >>> mt_limit([0.4, 0.8, 1.1, 1.9, 0.7], bad=[1.5, 6.0, 9.0], miss_cost=0.5)["limit"]
    3.4
    """
    op = "mt_limit"
    space = good if isinstance(good, Mapping) else None
    if space is not None and "md_sq_new" not in space:
        raise ValueError("%s: good must be the answer of mt_space or distances" % op)
    d = np.asarray(space["md_sq_new"] if space is not None else good, np.float64).reshape(-1)
    e = None if bad is None else np.asarray(bad, np.float64).reshape(-1)
    cost, allowed = _positive(miss_cost, "miss_cost", op), None if allowed is None else _positive(allowed, "allowed", op, 1)
    size = None if space is None else (int(space["n"]), int(space["p"]), float(space["shrink"]))
    out = _limit_answer(op, d, e, cost, allowed, size)
    who = (space or {}).get("suspects")
    out["suspects"], out["limit_without_suspects"] = who, math.nan
    if who:
        rest = who.get("md_sq_new_without", ())
        if e is None and np.isfinite(rest).any():
            out["limit_without_suspects"] = _limit_answer(op, rest, None, cost, allowed, (len(rest), *size[1:]))["limit"]
        out["notes"] += _said_of_suspects(who, size[0], _moved(out["limit"], out["limit_without_suspects"]))
    return out


def _moved(limit: float, without: float) -> str:
    return "; the limit is %.3g, without them %.3g" % (limit, without) if math.isfinite(without) else ""


def _limit_answer(op, d, e, cost, allowed, size) -> dict:
    notes = []
    d, lost = d[np.isfinite(d)], int((~np.isfinite(d)).sum())
    if e is not None:
        lost += int((~np.isfinite(e)).sum())
        e = e[np.isfinite(e)]
    if lost:
        notes.append("%d parts without a distance are not used" % lost)
    if not d.size or (e is not None and not e.size):
        raise ValueError("%s: there is no distance of a %s part" % (op, "good" if not d.size else "bad"))
    if (d < 0).any() or (e is not None and (e < 0).any()):
        raise ValueError("%s: a squared distance cannot be negative" % op)
    counted = by_f = math.nan
    fit = {"p_value": math.nan, "share_beyond": math.nan}
    share = allowed if allowed is not None else 0.01
    beyond = len(d) * share
    if beyond >= 1:
        counted = float(np.nextafter(np.quantile(d, 1 - share, method="higher"), np.inf))
    if size is not None and not size[2] and size[0] > size[1] + 1:
        from scipy import stats
        n, p, _ = size
        by_f = float((n * n - 1) / (n * (n - p)) * stats.f.ppf(1 - share, p, n - p))
        m = n - 1                                                 # each good part was measured by the m others
        if m > p:
            law = stats.f(p, m - p, scale=(m * m - 1) / (m * (m - p)))
            fit = {"p_value": float(stats.kstest(d, law.cdf).pvalue), "share_beyond": float((d > law.ppf(0.95)).mean())}
    fits = fit["p_value"] >= 0.05 and fit["share_beyond"] <= 0.05 + 2 * math.sqrt(0.05 * 0.95 / len(d))
    if e is not None and allowed is None:
        limit, _ = _least_loss(d, e, cost)
        by = "loss"
    elif beyond >= 5 or (math.isfinite(counted) and not (math.isfinite(by_f) and fits)):
        limit, by = counted, "counted"
        if beyond < 5:
            notes.append("the limit is counted from the %d good parts farthest out, which is rough; %d good parts would be enough for a share of %g %%"
                         % (math.ceil(beyond), math.ceil(5 / share), 100 * share))
    elif math.isfinite(by_f) and (fits or d.max() <= by_f):
        limit, by = by_f, "F"
    else:
        limit, by = float(np.nextafter(d.max(), np.inf)), "largest good part"
        notes.append("%d good parts are too few to count a share of %g %% (%d are needed): the limit is the largest distance among them"
                     % (len(d), 100 * share, math.ceil(5 / share)))
    if by != "loss" and beyond < 5 and math.isfinite(by_f) and not fits:
        notes.append("the good parts do not follow the distribution behind F (p = %.2g, %.0f %% beyond its 95 %% line)"
                     % (fit["p_value"], 100 * fit["share_beyond"]))
    if e is None:
        notes.append("without bad parts nothing is known about how many of them pass")
    grid = np.geomspace(max(min(d.min(), limit) / 1.5, 1e-6), max(d.max(), limit, e.max() if e is not None else 0) * 1.1, 200)
    curve = {"limit": grid, "dropped": 1 - np.searchsorted(np.sort(d), grid, "left") / len(d),
             "missed": np.full(200, np.nan) if e is None else np.searchsorted(np.sort(e), grid, "left") / len(e)}
    return {"limit": float(limit), "by": by, "counted": counted, "F": by_f, "fit": fit, "dropped_good": float((d >= limit).mean()),
            "missed_bad": math.nan if e is None else float((e < limit).mean()), "curve": curve, "notes": notes}


# --------------------------------------------------------------------------------------------------------------------- #
# A low and a high limit for single items                                                                               #
# --------------------------------------------------------------------------------------------------------------------- #
class _Sorted:
    """The samples sorted by every item once; then the best interval of every item is a matter of running sums."""

    def __init__(self, x: np.ndarray, is_good: np.ndarray, cost: float):
        self.x, self.good = x, is_good
        self.weight = np.where(is_good, 1.0, -cost)
        n, p = x.shape
        self.order = np.argsort(x, axis=0, kind="stable")          # missing values last
        v = np.take_along_axis(x, self.order, 0)
        self.v, have = v, np.isfinite(v)
        self.count = have.sum(0)
        with np.errstate(invalid="ignore"):
            self.new = np.vstack([np.ones((1, p), bool), v[1:] > v[:-1]]) & have               # a run of equal values starts
        self.last = np.vstack([self.new[1:] | ~have[1:], np.ones((1, p), bool)]) & have        # and ends
        both = [_own_spread(c[is_good & np.isfinite(c)], c[~is_good & np.isfinite(c)]) if (np.isfinite(c) & is_good).any() and (np.isfinite(c) & ~is_good).any()
                else 1.0 for c in x.T]
        self.spread = np.array(both)
        self._by_item = [np.ascontiguousarray(a.T) for a in (self.order, have, self.new, self.last)]          # one row for each item

    def best(self, keep: np.ndarray, harder: float = 1.0, item: Optional[int] = None) -> tuple:
        """For every item the interval with the largest (kept good - cost x kept bad) among the rows *keep*: value, first, last place.
        With *item* for that one only."""
        order, have, new, last = (a if item is None else a[item:item + 1] for a in self._by_item)
        w = np.where(keep, np.where(self.good, self.weight, harder * self.weight), 0.0)[order] * have
        total = np.cumsum(w, 1)
        before = np.where(new, total - w, np.inf)
        at = np.minimum.accumulate(before, 1)
        gain = np.where(last, total - at, -np.inf)
        # of equally good intervals the longest: the last end, the first start
        top = gain.max(1)
        end = w.shape[1] - 1 - (gain[:, ::-1] >= top[:, None] - 1e-9).argmax(1)
        start = (before <= at[np.arange(len(w)), end][:, None] + 1e-9).argmax(1)
        return top, start, end

    def inside(self, j, start, end) -> np.ndarray:
        with np.errstate(invalid="ignore"):
            return (self.x[:, j] >= self.v[start, j]) & (self.x[:, j] <= self.v[end, j])


def _box(s: _Sorted, terms: int) -> dict:
    """``{item: (first, last)}`` with little loss: item after item, each time all limits anew. That can end beside the
    best box, so it starts from the three best first items, each with a limit that is right, too mild and too strict; the best end counts."""
    n, p = s.x.shape
    every = np.ones(n, bool)
    none = float(s.weight.sum())
    top = s.best(every)[0]
    answers = [(none, {})]
    for first, harder in ((int(f), h) for f in np.argsort(-top, kind="stable")[:3] for h in (1.0, 0.25, 4.0)):
        box, value, ask = {}, none, first
        _, a, b = s.best(every, harder)
        begin = s.inside(first, int(a[first]), int(b[first]))
        gain, a, b = s.best(begin)
        gain[first] = -np.inf
        other = int(gain.argmax())
        while True:
            trial = {**box, ask: None}
            if not box and harder != 1.0 and terms > 1 and p > 1:
                trial = {ask: None, other: (int(a[other]), int(b[other]))}
            for _ in range(10):                                    # each item of the box in turn, the others fixed
                before = dict(trial)
                for j in list(trial):
                    rest = every.copy()
                    for i, r in trial.items():
                        if i != j and r is not None:
                            rest &= s.inside(i, *r)
                    _, a, b = s.best(rest, item=j)
                    trial[j] = (int(a[0]), int(b[0]))
                if trial == before:
                    break
            keep = every.copy()
            for i, r in trial.items():
                keep &= s.inside(i, *r)
            now = float(s.weight[keep].sum())
            if now <= value + 1e-9:
                break
            box, value = trial, now
            if len(box) >= terms:
                break
            gain, a, b = s.best(keep)
            gain[list(box)] = -np.inf
            ask = int(gain.argmax())
            if gain[ask] <= value + 1e-9:
                break
        answers.append((value, box))
    value, box = max(answers, key=lambda a: (a[0], -len(a[1])))
    return box


def _ends(s: _Sorted, box: dict) -> dict:
    """The limits as numbers, in the middle of the gap to the next sample that must stay out; an end that keeps nothing out is open."""
    out = {}
    for j, (a, b) in box.items():
        others = np.ones(len(s.x), bool)
        for i, r in box.items():
            if i != j:
                others &= s.inside(i, *r)
        v = s.x[others & np.isfinite(s.x[:, j]), j]
        first, last = s.v[a, j], s.v[b, j]
        below, above = v[v < first], v[v > last]
        low = None if not below.size else _limit_between(float(below.max()), float(first))
        high = None if not above.size else _limit_between(float(last), float(above.min()))
        if low is not None or high is not None:
            out[j] = (low, high)
    return out


def _inside(x: np.ndarray, ends: dict) -> np.ndarray:
    keep = np.ones(len(x), bool)
    with np.errstate(invalid="ignore"):
        for j, (low, high) in ends.items():
            keep &= np.isfinite(x[:, j]) & (True if low is None else x[:, j] > low) & (True if high is None else x[:, j] < high)
    return keep


def _condition(names, periods, centre, ends) -> tuple:
    """Text of the condition and the ranges; angles come back to their usual span and may go round."""
    parts, ranges = [], {}
    for j, (low, high) in ends.items():
        n, period = names[j], periods[names[j]]
        if period:
            low, high = (centre[j] + s * period / 2 if e is None else e for e, s in ((low, -1), (high, 1)))
            low, high = (float(_unwrap(np.array(e), 0.0, period)) for e in (low, high))
        ranges[n] = (low, high)
        if low is not None and high is not None:
            parts.append(str(selectcond.in_range(n, low, high)))
        else:
            parts.append(str(selectcond.condition("`%s` %s %s" % (n, ">" if high is None else "<", _limit_text(low if high is None else high)))))
    return " and ".join(parts), ranges


def _box_from_good(x: np.ndarray, allowed: float, whole=()) -> dict:
    """Without bad parts: for every item the range that a new good part leaves with probability allowed / items (normal distribution), at least that of the samples."""
    from scipy import stats
    out, p = {}, x.shape[1]
    for j in range(p):
        v = x[np.isfinite(x[:, j]), j]
        if len(v) < _LEAST_GOOD:
            continue
        low, high = float(v.min()), float(v.max())
        if high > low:
            wide = float(v.std(ddof=1) * math.sqrt(1 + 1 / len(v)) * stats.t.ppf(1 - allowed / (2 * p), len(v) - 1))
            step = (high - low) * 1e-3
            out[j] = (_limit_between(min(low, v.mean() - wide) - step, min(low, v.mean() - wide)), _limit_between(max(high, v.mean() + wide), max(high, v.mean() + wide) + step))
        elif j in whole and low == round(low):                              # a width for other items would be made up
            out[j] = (low - 0.5, high + 0.5)
    return out


def _usual(t: _Table, g) -> tuple:
    """The table with angles brought to the side of the good parts; items without any use for limits are left out."""
    x, centre, keep = t.x.copy(), np.zeros(len(t.names)), []
    for j, n in enumerate(t.names):
        v = x[g, j]
        v = v[np.isfinite(v)]
        if not v.size:
            continue
        if t.periods[n]:
            centre[j], agree = _middle_angle(v, t.periods[n])
            if agree < 0.5:
                continue
            x[:, j] = _unwrap(x[:, j], centre[j], t.periods[n])
        keep.append(j)
    return x, centre, keep


def _histogram(v, is_good, is_bad, low, high) -> dict:
    v = np.where(np.isfinite(v), v, np.nan)
    used = v[(is_good | is_bad) & np.isfinite(v)]
    a, b = (float(used.min()), float(used.max())) if used.size else (0.0, 1.0)
    if b <= a:
        a, b = a - 0.5, b + 0.5
    edges = np.linspace(a, b, _BINS + 1)
    g, h = (np.histogram(v[m & np.isfinite(v)], edges)[0] for m in (is_good, is_bad))
    return {"edges": edges, "good": g, "bad": h, "low": low, "high": high}


def mt_ranges(table: dict, good: list[int], bad: list[int] | None = None, items: str | list[str] | None = None, miss_cost: float = 1.0, terms: int = 3,
              allowed: float | None = None, turned: bool | None = None, periods: dict | None = None) -> dict:
    """A low and a high limit for single features with the least loss on good and bad samples, as a condition for :func:`object_select`.

    The loss is ``dropped good parts + miss_cost x missed bad parts``. For each item the best interval is found exactly; items are added one after
    the other, and all limits are set anew each time.

    Parameters
    ----------
    table, good, items, turned, periods
        As in :func:`mt_space`.
    bad : list of int, optional
        Numbers of the bad parts. Without them the ranges only say what good parts look like: every item gets one, wide enough that a new good part
        leaves any of them with the probability *allowed*. Which items matter, and what passes, cannot be known then.
    miss_cost : float
        What a missed bad part costs, when a good part dropped costs 1.
    terms : int
        At most so many items get limits.
    allowed : float, optional
        Only without *bad*, see there (0.01 when not given). With bad parts the loss decides, and ``notes`` says that it was not used.

    Returns
    -------
    dict
        ``where`` (the condition; empty when no limit lowers the loss), ``ranges`` (item to ``(low, high)``, ``None`` = open), ``dropped_good`` and
        ``missed_bad`` (numbers of the samples it gets wrong; ``missed_bad`` is None without bad ones), ``loss``, ``chance`` (how often limits as good are
        found when good and bad are mixed up at random) and ``sure`` (False when that is 0.05 or more), ``turn_risk`` as in
        :func:`object_suggest`, ``histograms`` (item to ``edges``, ``good``, ``bad``, ``low``, ``high``), ``periods`` for ``select_rows`` and ``notes``. An
        empty input raises ``ValueError``.

    Notes
    -----
    The search is good, not perfect: against trying every box of two items it missed the least loss in 1 of 200 small cases, by 1.

    These are the numbers on the samples from which the limits were made: new parts do worse. :func:`mt_optimize` checks that.

    Examples
    --------
    >>> t = {"area": [10, 11, 12, 13, 30, 31, 9.5, 12.5], "holes": [0, 0, 0, 0, 0, 0, 0, 1]}
    >>> mt_ranges(t, good=[1, 2, 3, 4], bad=[5, 6, 7, 8])["where"]
    'area in [9.75, 22.0] and holes < 0.5'
    """
    op = "mt_ranges"
    t = _Table(op, table, items, periods, turned)
    g, b = t.groups(good, bad)
    t.notes += t.choice_note(g, b)
    if isinstance(terms, bool) or not 1 <= int(terms) <= 50:
        raise ValueError("%s: terms must be 1 to 50, got %r" % (op, terms))
    return _range_answer(t, g, b if bad is not None else None, _positive(miss_cost, "miss_cost", op), int(terms),
                         None if allowed is None else _positive(allowed, "allowed", op, 1), turned)


def _fit_box(x, keep, g, b, cost, terms) -> dict:
    s = _Sorted(x[np.ix_(np.concatenate([g, b]), keep)], np.arange(len(g) + len(b)) < len(g), cost)
    return {keep[j]: r for j, r in _ends(s, _box(s, terms)).items()}


def _known_ends(t: _Table, x: np.ndarray, g, keep) -> dict:
    """Ends beyond which a value is unlike all good samples *g*, for every item that has one."""
    out = {}
    for j in keep:
        v = x[g, j]
        v = v[np.isfinite(v)]
        if len(v) >= _LEAST_GOOD and len(v) >= (1 - _MOST_MISSING) * len(g):
            low, high = _wide(v, t.names[j] in t.whole)
            if not (t.periods[t.names[j]] and high - low >= t.periods[t.names[j]]):
                out[j] = (low, high)
    return out


def _far(x: np.ndarray, ends: dict) -> np.ndarray:
    """Rows with a value outside *ends*; a missing value is not outside."""
    out = np.zeros(len(x), bool)
    with np.errstate(invalid="ignore"):
        for j, (low, high) in ends.items():
            out |= (x[:, j] < low) | (x[:, j] > high)
    return out


def _range_answer(t: _Table, g, b, cost, terms, allowed, turned) -> dict:
    shuffles = _SHUFFLES if t.x.size <= 20000 else 39
    if not len(g):
        raise ValueError("%s: at least one good part is needed" % t.op)
    x, centre, keep = _usual(t, g)
    notes, chance = list(t.notes), math.nan
    if b is None:
        if len(g) < _LEAST_GOOD:
            raise ValueError("%s: at least %d good parts are needed when there are no bad ones, got %d" % (t.op, _LEAST_GOOD, len(g)))
        steps = [k for k, j in enumerate(keep) if t.names[j] in t.whole]
        ends = {keep[j]: r for j, r in _box_from_good(x[np.ix_(g, keep)], 0.01 if allowed is None else allowed, steps).items()}
        notes.append("only good parts: the ranges say what is usual. Which items matter and how many bad parts pass is not known")
        b = np.zeros(0, np.int64)
    else:
        if allowed is not None:
            notes.append("allowed is not used for the ranges when there are bad parts: the least loss decides (miss_cost)")
        ends = _fit_box(x, keep, g, b, cost, terms)
    where, ranges = _condition(t.names, t.periods, centre, ends)
    known = _known_ends(t, x, g, keep)
    where_known = _condition(t.names, t.periods, centre, known)[0]
    unseen = [t.names[j] for j in keep if j not in ends] + list(t.also)
    if t.also:
        beside = _condition(list(t.also), {n: w["period"] for n, w in t.also.items()}, [(w["low"] + w["high"]) / 2 for w in t.also.values()],
                            {k: (w["low"], w["high"]) for k, w in enumerate(t.also.values())})[0]
        where_known = " and ".join(q for q in (where_known, beside) if q)
    if unseen:
        notes.append("where does not look at %s: a fault that shows only there passes. Parts outside where_known are unlike all good samples: call them unknown "
                     "(where_known and where)" % ", ".join(unseen))
    stay = _inside(x, ends)
    dropped, missed = t.labels[g[~stay[g]]], t.labels[b[stay[b]]]
    loss = len(dropped) + cost * len(missed)
    if len(b):
        if not where:
            notes.append("no limit lowers the loss: the bad parts lie among the good ones in every single item")
        every, rng, alike = np.concatenate([g, b]), np.random.default_rng(0), 0
        for _ in range(shuffles):
            mixed = rng.permutation(every)
            u, v = mixed[:len(g)], mixed[len(g):]
            in_ = _inside(x, _fit_box(x, keep, u, v, cost, terms))
            alike += (~in_[u]).sum() + cost * in_[v].sum() <= loss + 1e-9
        chance = (alike + 1) / (shuffles + 1)
        if chance >= 0.05:
            notes.append("not certain: with good and bad mixed up at random, limits as good as these are found in %.0f %% of the cases (%d good, %d bad parts, "
                         "%d items); add samples" % (100 * chance, len(g), len(b), len(keep)))
    risk = {}
    if turned is not False and len(b):
        cuts = [{"item": t.names[j], "limit": e, "good": tuple(np.nanpercentile(x[g, j], (0, 100))), "bad": tuple(np.nanpercentile(x[b, j], (0, 100)))}
                for j, r in ends.items() for e in r if e is not None and t.names[j] in ITEMS and np.isfinite(x[b, j]).any()]
        risk = _turn_risk(cuts, t.length())
        notes += ["%s: %s" % (n, why) for n, why in risk.items() if ITEMS[n].turning == "same"]
    notes += t.direction_note(g, [t.names[j] for j in ends], turned)
    good, bad = (np.isin(np.arange(len(x)), q) for q in (g, b))
    return {"where": where, "where_known": where_known, "unseen": unseen, "ranges": ranges, "dropped_good": dropped,
            "missed_bad": missed if len(b) else None, "loss": float(loss) if len(b) else math.nan,
            "chance": chance, "sure": bool(where) and chance < 0.05, "turn_risk": risk,
            "histograms": {t.names[j]: _histogram(x[:, j], good, bad, *ends.get(j, (None, None))) for j in keep},
            "periods": {n: v for n, v in t.periods.items() if v and n in ranges}, "notes": notes, "_ends": ends}


# --------------------------------------------------------------------------------------------------------------------- #
# All of it                                                                                                             #
# --------------------------------------------------------------------------------------------------------------------- #
def _beyond(s: _Space, t: _Table) -> np.ndarray:
    """Rows far from all good samples in an item that the distance does not use: unknown, whatever their distance."""
    far = _strange(t, {n: w for n, w in s.wide.items() if n not in s.names})[0]
    return far if t.beside is None else far | _strange(t.beside, t.also)[0]


def _with_verdict(s: _Space, t: _Table, g, b, held: np.ndarray) -> tuple:
    """Distances from which the limit is made: of the good parts (*held*, each by the others) and of the bad ones, None when no bad one is left.

    ``nan`` for parts that are unknown anyway: no limit lets them pass or drops them, so they must not move it.
    """
    far = _beyond(s, t)
    d = np.where(far[g[s.used_rows]], np.nan, held)
    if not len(b):
        return d, None
    e = np.where(far[b], np.nan, s.md_sq(t.x[b]))
    return d, e if np.isfinite(e).any() else None


def _fit_distance(t: _Table, g, b, shrink, cost, allowed, most_missing) -> tuple:
    """Unit space with the items worth using, and the limit; what a fold of the check has to do again from the start."""
    s = _build(t, g, shrink, [], most_missing, look=False)
    if len(b):
        y, some = _with_a_say(s, t, b)
        if some:
            chosen = _choose(s, y, _REPEATS)
            if len(chosen) < s.p:
                s = _narrowed(s, chosen, t, g, shrink)
    d, e = _with_verdict(s, t, g, b, s.held_out())
    d = d[np.isfinite(d)]
    if e is not None and len(d) and allowed is None:
        return s, _least_loss(d, e[np.isfinite(e)], cost)[0]
    return s, _limit_answer(t.op, d, None, cost, allowed, (s.n, s.p, s.shrink))["limit"]


def _narrowed(s: _Space, chosen: list, t: _Table, g, shrink) -> _Space:
    """The unit space of some of its items only, all good parts with a value for these."""
    part = object.__new__(_Space)
    part.__dict__.update(s.__dict__)
    part.notes = []
    part.at, part.names, part.centre, part.period = s.at[chosen], [s.names[j] for j in chosen], s.centre[chosen], s.period[chosen]
    y = part.straight(t.x[g])
    part.used_rows = np.isfinite(y).all(1)
    part.fit(y[part.used_rows], shrink)
    return part


def _held_back(t, g, b, x, keep, shrink, cost, allowed, terms, folds, most_missing) -> Optional[dict]:
    """Everything made again without a part of the samples, and tried on that part. Which samples go wrong then, by distance and by box."""
    k = min(folds, len(g), len(b))
    if k < 2 or len(g) - math.ceil(len(g) / k) < _LEAST_GOOD:
        return None
    rng = np.random.default_rng(0)
    parts = [np.array_split(rng.permutation(v), k) for v in (g, b)]
    by_md, by_box, seen = (np.zeros(len(x), bool) for _ in range(3))
    score = np.full(len(x), np.nan)                                        # nan = no distance; inf = far beyond, or beyond a limit of 0
    for i in range(k):
        test = np.concatenate([parts[0][i], parts[1][i]])
        tg, tb = np.setdiff1d(g, test), np.setdiff1d(b, test)
        s, limit = _fit_distance(t, tg, tb, shrink, cost, allowed, most_missing)
        d = s.md_sq(t.x[test])
        d[_beyond(s, t)[test]] = np.nan
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            score[test] = np.where((limit == 0) & (d == 0), 1.0, d / limit)          # a limit of 0 keeps nothing, not even a distance of 0
            by_md[test] = d < limit
        ends = _fit_box(x, keep, tg, tb, cost, terms)
        by_box[test], seen[test] = _inside(x[test], ends), _known(x[test], ends) & ~_far(x[test], _known_ends(t, x, tg, keep))
        by_box[test] &= seen[test]
    if t.beside is not None:
        beyond = _strange(t.beside, t.also)[0]
        by_box[beyond], seen[beyond] = False, False
    from scipy import stats
    a, c = score[g], score[b]
    a, c = a[~np.isnan(a)], c[~np.isnan(c)]
    p = float(stats.mannwhitneyu(c, a, alternative="greater").pvalue) if a.size and c.size else math.nan
    return {"folds": k, "md": by_md, "box": by_box, "p_value": p, "has_md": ~np.isnan(score), "has_box": seen}


def _known(x, ends) -> np.ndarray:
    """Rows with a value for every item that has a limit."""
    return np.isfinite(x[:, list(ends)]).all(1)


def _wrong(t, g, b, stay, known) -> dict:
    """The parts a condition gets wrong, and those it can say nothing about, because a value is missing: they do not pass, and are not good."""
    return {"dropped_good": t.labels[g[~stay[g] & known[g]]], "missed_bad": t.labels[b[stay[b]]] if len(b) else None,
            "unknown_good": t.labels[g[~known[g]]], "unknown_bad": t.labels[b[~known[b]]] if len(b) else None}


def mt_optimize(table: dict, good: list[int], bad: list[int] | None = None, items: str | list[str] | None = None, miss_cost: float = 1.0,
                allowed: float | None = None, terms: int = 3, turned: bool | None = None, shrink: float | None = None, periods: dict | None = None,
                folds: int = 5, most_missing: float = 0.05, most_items: int | None = None) -> dict:
    """From good and bad samples to a condition: useful features, the limit of the distance, ranges, and what each of them gets wrong.

    Builds the unit space of the good parts, keeps the items with a gain (:func:`mt_items`), sets the limit of the distance (:func:`mt_limit`) and
    the ranges of single items (:func:`mt_ranges`), and compares the two ways. A limit of the distance is a tilted ellipse, ranges are a
    box: they are never the same, and ``compare`` says what the box loses.

    Parameters
    ----------
    table, good, items, turned, shrink, periods, most_missing
        As in :func:`mt_space`. When *items* is the answer of :func:`mt_items`, give other samples here than there; ``notes`` says when some are the same.
    bad : list of int, optional
        Numbers of the bad parts. Without them there is no choice of items, the limit comes from *allowed*, and nothing is said about what passes.
    miss_cost, terms
        As in :func:`mt_ranges`.
    allowed : float, optional
        Share of the good parts that may be dropped by the limit of the distance, instead of the least loss. Without *bad*: 0.01.
    folds : int
        So many times a part of the samples is held back and everything is made again without it.
    most_items : int, optional
        With more items than this ``ValueError`` before the work begins, with the time it would take and another way. Default 200.

    Returns
    -------
    dict
        ``items`` (as from :func:`mt_items`; None without bad parts), ``space``, ``limit`` (as from :func:`mt_limit`), ``where_md`` (the condition on the column
        ``md_sq`` of ``table``), ``ranges`` (as from :func:`mt_ranges`), ``where`` (its condition for :func:`object_select`), ``where_known`` (outside it a
        part is unlike all good samples in some item, also in those that ``where`` does not look at: use both, ``where_known and where``),
        ``suspects`` (good samples far from the others, perhaps bad ones: ``label``, ``md_sq``, ``item``, ``checked``; an empty list is no proof that all are good),
        ``unknown`` (numbers of the ``good`` and ``bad`` samples without a verdict by the distance), ``table`` (with ``md_sq``),
        ``compare``: for ``samples`` and for ``held_back`` the numbers of the ``dropped_good`` and ``missed_bad`` parts by ``md`` and by ``box``,
        ``unknown_good`` and ``unknown_bad`` (a value is missing: they do not pass, and are counted neither as right nor as dropped), and what the box
        gets wrong beyond the distance (``extra_dropped``, ``extra_missed``); ``held_back`` is None when there are too few samples,
        or when they give no unit space without the ones held back (``notes`` says which).
        ``advice``: ``"box"`` (as good as the distance and easier to read), ``"md"`` (the box loses more), ``"none"`` (neither is better than
        keeping or dropping everything) or ``"good only"``; ``chance`` (how likely the held-back distances come out so without any
        difference; ``nan`` when nothing was held back) and ``notes``. An empty input raises ``ValueError``.

    Examples
    --------
    >>> import numpy as np
    >>> r = np.random.default_rng(3); a = r.normal(size=(90, 3)); a[:, 1] = 0.95 * a[:, 0] + 0.3 * a[:, 1]
    >>> a[60:, 1] -= 2.2 * np.sign(a[60:, 0])                                   # bad: length and weight do not belong together
    >>> o = mt_optimize({"length": a[:, 0], "weight": a[:, 1]}, good=range(1, 61), bad=range(61, 91))
    >>> o["items"]["use"], o["advice"]
    (['weight', 'length'], 'md')
    """
    op = "mt_optimize"
    t = _Table(op, table, items, periods, turned)
    g, b = t.groups(good, bad)
    cost, terms = _positive(miss_cost, "miss_cost", op), int(terms)
    if not 1 <= terms <= 50:
        raise ValueError("%s: terms must be 1 to 50, got %r" % (op, terms))
    if isinstance(folds, bool) or not 2 <= int(folds) <= 100:
        raise ValueError("%s: folds must be 2 to 100, got %r" % (op, folds))
    allowed = None if allowed is None else _positive(allowed, "allowed", op, 1)
    most_missing = _share(most_missing, op)
    t.notes += t.choice_note(g, b)
    notes = t.notes
    s = _build(t, g, shrink, notes, most_missing)
    missing = s.missing
    found = None
    if len(b):
        _not_too_many(s, _whole(s, t.x[b]), most_items, op, (_REPEATS + 1) * (int(folds) + 1))
        found = {**_item_answer(s, t, g, b, _REPEATS), "samples": {"good": t.labels[g], "bad": t.labels[b]}, "left_out": s.left_out, "missing": missing}
        chosen = [s.names.index(n) for n in found["use"]]
        if len(chosen) < s.p:
            left, fixed = s.left_out, s.constant
            s = _narrowed(s, sorted(chosen), t, g, shrink)
            s.left_out, s.constant = {**left, **{n: "no gain" for n in found["drop"]}}, fixed
            notes += s.notes
    space = {**s.answer(), "notes": []}
    space["watch"].update(t.also)
    notes += _alone(space["md_sq_new"], t.labels[g][s.used_rows])
    d, e = _with_verdict(s, t, g, b, space["md_sq_new"])
    if len(b) and e is None:
        notes.append("every bad part is unknown already (far from all good samples in an item that the distance does not use, or a value is missing), so the "
                     "limit is made from the good parts alone")
    limit = _limit_answer(op, d, e, cost, allowed, (s.n, s.p, s.shrink))
    who = space["suspects"]
    limit["suspects"], limit["limit_without_suspects"] = who, math.nan
    if len(who["label"]):
        rest = g[~np.isin(t.labels[g], who["label"])]
        if len(rest) >= _LEAST_GOOD:
            try:
                limit["limit_without_suspects"] = float(_fit_distance(t, rest, b, shrink, cost, allowed, most_missing)[1])
            except ValueError:                                             # too few or too much alike without them
                pass
        notes[:] = [n for n in notes if "good samples lie far from the others" not in n] + _said_of_suspects(
            who, len(g), _moved(limit["limit"], limit["limit_without_suspects"]))
    shown = _with_distance(s, t, space["watch"])
    gone = [n for n in space["watch"] if n not in s.constant]
    if gone:
        notes.append("the distance does not use %s: a fault that shows only there is noticed only when the value is far from all good samples (then md_sq is nan, "
                     "unknown)" % ", ".join(gone))
    quiet = _Table(op, table, items, periods, turned)
    quiet.notes = []
    box = _range_answer(quiet, g, b if len(b) else None, cost, terms, allowed, turned)
    ends = box.pop("_ends")
    x, _, keep = _usual(t, g)
    in_reach = ~_far(x, _known_ends(t, x, g, keep))
    if t.beside is not None:
        in_reach &= ~_strange(t.beside, t.also)[0]
    bound = limit["limit"]
    with np.errstate(invalid="ignore"):
        by_md = shown["md_sq"] < bound
    compare = {"samples": _side_by_side(t, g, b, by_md, _inside(x, ends) & in_reach, np.isfinite(shown["md_sq"]), _known(x, ends) & in_reach), "held_back": None}
    lost = np.isnan(shown["md_sq"])
    unknown = [len(compare["samples"]["md"][k]) if len(v) else 0 for k, v in (("unknown_good", g), ("unknown_bad", b))]
    if any(unknown):
        notes.append("%d good and %d bad parts have no distance, because a value is missing or an item is far from all good samples: they are unknown, not good, and where_md does not let them pass"
                     % tuple(unknown))
    advice, chance = "good only", math.nan
    if len(b):
        why, judged = "", compare["samples"]
        try:
            check = _held_back(t, g, b, x, keep, shrink, cost, allowed, terms, int(folds), most_missing)
        except ValueError as exc:                                          # the few parts left in one turn may give no unit space; all of them did
            check, why = None, str(exc)
        if why:
            notes.append("the check on parts held back could not be made, so how the conditions do on new parts is not known: without some of the samples, %s" % why)
        elif check is None:
            notes.append("too few samples to hold some back: how the conditions do on new parts is not known")
        else:
            judged = compare["held_back"] = {"folds": check["folds"], **_side_by_side(t, g, b, check["md"], check["box"], check["has_md"], check["has_box"])}
            chance = check["p_value"]
        md, one = (len(judged[k]["dropped_good"]) + len(judged[k]["unknown_good"]) + cost * len(judged[k]["missed_bad"]) for k in ("md", "box"))
        nothing = min(len(g), cost * len(b))
        if min(md, one) >= nothing:
            advice = "none"
            notes.append("neither way does better than keeping or dropping every part: these features do not tell the samples apart")
        else:
            advice = "box" if one <= md and box["where"] else "md"
        if min(len(g), len(b)) <= 30 and check is not None:
            notes.append("with 30 samples or fewer of a kind the errors told for parts held back can be too good by 0.2 to 0.4 (share of good dropped + share of bad "
                         "missed) in a single case; on average they are right")
        if min(len(g), len(b)) < 10:
            notes.append("%d good and %d bad samples are few: a single other sample can move the limits" % (len(g), len(b)))
    return {"items": found, "space": space, "limit": limit, "where_md": "md_sq < %s" % repr(bound), "ranges": box, "where": box["where"],
            "where_known": box["where_known"], "suspects": who, "unknown": {"good": t.labels[g[lost[g]]], "bad": t.labels[b[lost[b]]]}, "table": shown,
            "compare": compare, "advice": advice, "chance": chance,
            "notes": list(dict.fromkeys(notes + limit["notes"] + box["notes"] + t.direction_note(g, s.names, turned)))}


def _side_by_side(t, g, b, by_md, by_box, has_md, has_box) -> dict:
    return {"md": _wrong(t, g, b, by_md, has_md), "box": _wrong(t, g, b, by_box, has_box), "extra_dropped": t.labels[g[by_md[g] & ~by_box[g]]],
            "extra_missed": t.labels[b[~by_md[b] & by_box[b]]] if len(b) else None}
