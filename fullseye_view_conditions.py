# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What the window of regions knows about conditions, without a window: one condition, and every way to change it. NumPy only, no Qt.

There is one condition (:class:`Condition`, read by ``selectcond``, the reader of the whole package). The field of the window shows it as text, the
histograms show the span of each column, and the board (:class:`Board`) shows it as rows. Whatever is changed gives a new text, and the others follow.

What the window shows is decided here and drawn elsewhere: :func:`names` (the list of names), :func:`complete` and :func:`fixes` (while typing),
:func:`examples`, :func:`propose` (a condition from samples), :class:`Grip` (what the mouse has taken hold of in a histogram).
"""
from __future__ import annotations

import difflib
import html
import math
import re
import unicodedata
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Optional

import numpy as np

import selectcond
from fullseye_view_features_measure import COLOUR, COLUMNS

#: Names that other tables give to something else (the width of the upright box, a direction in radians): never taken for a column here.
MEANT = {"length": "rect_length", "width": "rect_width", "orientation": "orientation_deg", "rect_angle": "rect_angle_deg", "compactness": "circularity"}
#: Columns that go round: -90 and 90 are the same direction.
PERIODS = {"orientation_deg": 180.0, "rect_angle_deg": 180.0}
AXES = {key: (-90.0, 90.0) for key in PERIODS}


def folded(name):
    return unicodedata.normalize("NFKC", str(name)).casefold()


def number_text(value):
    """A number for a condition: short, and read back as the same number."""
    return "%d" % value if float(value).is_integer() and abs(value) < 1e15 else repr(float(value))


def _number(value):
    return int(value) if float(value).is_integer() and abs(value) < 1e15 else float(value)


def unknown_column(name, keys):
    keys = list(dict.fromkeys(keys))
    if name in COLUMNS and name not in keys:
        if COLUMNS[name].group == "grey":
            return "%s needs a %spicture: give one with image=" % (name, "colour " if name in COLOUR else "")
        if COLUMNS[name].group == "pattern":
            return "%s needs a reference area: first \"pattern rect X,Y,WIDTH,HEIGHT\", circle X,Y,RADIUS or regions 3,7" % name
        return "%s is not in this table" % name
    if folded(name) in MEANT:
        return "there is no column %s; did you mean %s?" % (name, MEANT[folded(name)])
    near = difflib.get_close_matches(folded(name), keys, 3, 0.5)
    return "there is no column %s; %s" % (name, "did you mean %s?" % " or ".join(near) if near else "the columns are %s" % ", ".join(keys))


# --------------------------------------------------------------------------- #
# the condition of the window: a thin door to selectcond
# --------------------------------------------------------------------------- #
class Condition:
    """A condition on the columns of the window. ``selectcond`` reads and answers it; here are the names of the window (in its languages, too)
    and the part of the condition that belongs to one column."""

    def __init__(self, text, names):
        """*text*: text, a node of ``selectcond`` or nothing. *names*: every word that means a column -> its key."""
        self.names, self.read = names, None
        if isinstance(text, tuple):
            text = selectcond.Condition(text)
        if isinstance(text, selectcond.Condition) or str(text or "").strip():
            self.read = selectcond.condition(text).renamed(self._key)

    def _key(self, name):
        key = self.names.get(folded(name))
        if key is None:
            raise ValueError(unknown_column(name, self.names.values()))
        return key

    @property
    def node(self):
        return self.read.node if self.read is not None else None

    @property
    def columns(self):
        return self.read.names if self.read is not None else []

    def __bool__(self):
        return self.read is not None

    def __str__(self):
        return str(self.read) if self.read is not None else ""

    def test(self, value_of, count, numbers=None):
        """True where the condition holds. A region that has no value for a column (NaN) never meets a comparison with it, nor its ``not``.
        *numbers*: the numbers of the regions, for samples such as ``like(7, 10%, area)``."""
        if self.read is None:
            return np.ones(count, bool)

        def place(number):
            row = np.flatnonzero(numbers == number)
            if not len(row):
                raise ValueError("there is no region %s to compare with" % number)
            return row[0]
        if numbers is not None:
            self.read.with_rows(place)                           # only to refuse a number that is not there
        return selectcond._select({k: value_of(k) for k in self.read.names}, self.read, periods=PERIODS, numbers=numbers, each="region").keep

    # -- the parts that belong to one column: what is dragged in its histogram -------- #
    def _steps(self):
        """``(the steps before the last one, the parts of the last step)``: a region that stays meets all these parts."""
        if self.read is None:
            return (), ()
        steps = self.node[1] if self.node[0] == "then" else (self.node,)
        return steps[:-1], steps[-1][1] if steps[-1][0] == "and" else steps[-1:]

    def span(self, key):
        """``(low, high)`` that the condition sets for a column by itself; ``None`` when it sets none. low > high: a direction round the end.
        ``()``: what it leaves is no span, but nothing at all or several pieces (:meth:`pieces`)."""
        found = [s[1:] for s in map(span_of, self._steps()[1]) if s and s[0] == key]
        if len(found) < 2:
            return found[0] if found else None
        left = self.pieces(key)
        if len(left) == 2 and key in AXES and left[0][0] <= AXES[key][0] and left[1][1] >= AXES[key][1]:
            return left[1][0], left[0][1]                        # both ends of the axis are the same direction
        return left[0] if len(left) == 1 else ()

    def pieces(self, key):
        """``[(low, high)]`` in rising order: what all parts of the condition for one column leave of its axis. Empty when they exclude each other."""
        left = [((-math.inf, False), (math.inf, False))]         # each end: the number, and whether it is itself left out
        for part in self._steps()[1]:
            found = span_of(part)
            if not found or found[0] != key:
                continue
            strict = part[0] == "cmp" and part[2] in (">", "<")
            low, high = (found[1], strict and part[2] == ">"), (found[2], strict and part[2] == "<")
            new = [(low, high)] if low[0] <= high[0] else [((-math.inf, False), high), (low, (math.inf, False))]
            left = [(max(a, c), min(b, d, key=lambda end: (end[0], not end[1]))) for a, b in left for c, d in new]
            left = [(a, b) for a, b in left if a[0] < b[0] or a[0] == b[0] and not (a[1] or b[1])]
        return sorted((a[0], b[0]) for a, b in left)

    def with_span(self, key, low, high):
        """The text of this condition with another span for one column; everything else in it stays, and stays where it is."""
        before, parts = self._steps()
        new, out = span_node(key, low, high), []
        for part in parts:
            if (span_of(part) or (None,))[0] != key:
                out.append(part)
            elif new is not None:
                out.append(new)
                new = None
        return text_of(before, out + ([new] if new is not None else []))


def text_of(before, parts):
    """The text of steps and of the parts of the last step."""
    last = [("and", tuple(parts)) if len(parts) > 1 else parts[0]] if parts else []
    steps = [*before, *last]
    return "" if not steps else str(selectcond.Condition(("then", tuple(steps)) if len(steps) > 1 else steps[0]))


def span_of(node):
    """``(column, low, high)`` of a comparison with a number or a range, else ``None``."""
    if node[0] == "cmp" and node[3][0] == "num" and not isinstance(node[3][1], bool) and node[2] != "!=":
        value = float(node[3][1])
        return node[1], value if node[2] in (">", ">=", "==") else -math.inf, value if node[2] in ("<", "<=", "==") else math.inf
    return (node[1], float(node[2]), float(node[3])) if node[0] == "in" and not node[4] else None


def span_node(key, low, high):
    low, high = (None if v is None or not math.isfinite(v) else _number(v) for v in (low, high))
    if low is not None and high is not None:
        return ("in", key, low, high, False)
    return None if low is None and high is None else ("cmp", key, ">=", ("num", low)) if high is None else ("cmp", key, "<=", ("num", high))


# --------------------------------------------------------------------------- #
# the board: the condition as rows
# --------------------------------------------------------------------------- #
#: What a row can ask, in the order of its list.
HOWS = (">=", "<=", "in", "==", ">", "<", "!=", "near", "top", "bottom")
ALL, ANY = "all", "any"


@dataclass
class Row:
    """One row: a column, what is asked, one or two numbers. ``how`` = "text" is a part that has no form as a row: it is shown as it is written
    and never changed. ``first``: a step of its own before the others (``... then ...``)."""

    key: str = ""
    how: str = ">="
    a: Any = 0
    b: Any = None
    on: bool = True
    node: Optional[tuple] = None
    first: bool = False
    draft: bool = False                                          # put there to begin with; the first change switches it on

    def tree(self):
        if self.how == "text":
            return self.node
        if self.how == "in":
            return ("in", self.key, _number(self.a), _number(self.b), False)
        if self.how == "near":
            return ("near", self.key, _number(self.a), self.b)
        if self.how in ("top", "bottom"):
            return (self.how, self.key, max(1, int(self.a)))
        return ("cmp", self.key, self.how, ("num", _number(self.a)))

    def text(self):
        return str(selectcond.Condition(self.tree()))

    def span(self):
        """What the histogram of the row shows as taken."""
        if self.how == "near":
            room = abs(self.a) * self.b[0] / 100 if self.b[1] else self.b[0]
            if self.key in PERIODS:                              # over the end of the axis it goes on at the other one
                turn = PERIODS[self.key]
                return AXES[self.key] if 2 * room >= turn else tuple(v if -turn / 2 <= v <= turn / 2 else (v + turn / 2) % turn - turn / 2
                                                                     for v in (self.a - room, self.a + room))
            return self.a - room, self.a + room
        found = span_of(self.tree()) if self.how != "text" else None
        return found[1:] if found else None


def row_of(node):
    """The row for one part of a condition; what a row cannot say becomes a row of text, also a question about the number of a region: it is a
    name and no measure, without a histogram."""
    if node[0] in ("cmp", "in", "near", "top", "bottom") and node[1] not in COLUMNS:
        return Row(how="text", node=node)
    if node[0] == "cmp" and node[3][0] == "num" and not isinstance(node[3][1], bool) and math.isfinite(node[3][1]):
        return Row(node[1], node[2], node[3][1])
    if node[0] == "in" and not node[4] and any(map(math.isfinite, node[2:4])):
        if all(map(math.isfinite, node[2:4])):
            return Row(node[1], "in", node[2], node[3])
        return Row(node[1], ">=", node[2]) if math.isfinite(node[2]) else Row(node[1], "<=", node[3])
    if node[0] == "near":
        return Row(node[1], "near", node[2], node[3])
    if node[0] in ("top", "bottom"):
        return Row(node[1], node[0], node[2])
    if node[0] == "and" and len(node[1]) == 2:                   # inside of "any": two ends of one column
        pair = joined([row_of(n) for n in node[1]])
        if len(pair) == 1:
            return pair[0]
    return Row(how="text", node=node)


def joined(rows):
    """``area >= 200`` and ``area <= 800`` are one row with a range."""
    out = []
    for row in rows:
        other = next((r for r in out if r.key == row.key and {r.how, row.how} == {">=", "<="}), None)
        low, high = (other, row) if other and other.how == ">=" else (row, other)
        if other and low.a <= high.a:
            out[out.index(other)] = Row(row.key, "in", low.a, high.a)
        else:
            out.append(row)
    return out


@dataclass
class Board:
    """The rows and how they are joined. A row that is switched off is known here only: it is not in the condition."""

    rows: list = field(default_factory=list)
    mode: str = ALL

    def follow(self, condition):
        """Show another condition: the rows that are switched off stay."""
        try:
            if self.text() == str(condition):
                return
        except ValueError:
            pass
        off, rows = [r for r in self.rows if not r.on and not r.draft], []
        node = condition.node
        if node is not None:
            before = node[1][:-1] if node[0] == "then" else ()
            last = node[1][-1] if node[0] == "then" else node
            rows = [Row(how="text", node=n, first=True) for n in before]
            if last[0] == "or" and not before:
                self.mode = ANY
                rows += [row_of(n) for n in last[1]]
            else:
                parts = last[1] if last[0] == "and" else (last,)
                rows += joined([row_of(n) for n in parts])
                if len(rows) > 1:
                    self.mode = ALL
        self.rows = rows + off

    def text(self):
        """The condition of the rows that are switched on."""
        rows = [r for r in self.rows if r.on]
        first, rest = [r.node for r in rows if r.first], [r.tree() for r in rows if not r.first]
        if self.mode == ANY and first and rest:
            raise ValueError("steps with 'then' cannot be joined with 'any'")
        if self.mode == ANY and len(rest) > 1:
            parts = [p for node in rest for p in (node[1] if node[0] == "or" else (node,))]
            return str(selectcond.Condition(("or", tuple(parts))))
        parts = [p for node in rest for p in (node[1] if node[0] == "and" else (node,))]
        return text_of(first, parts)

    def add(self, model, key=None):
        """A new row for a column, asking for something that already takes effect: the larger half."""
        used = [r.key for r in self.rows]
        key = key or next((k for k in model.columns if k not in used), model.columns[0])
        self.rows.append(Row(key, ">=", usual(model, key)))
        return len(self.rows) - 1

    def change(self, model, i, **new):
        """Change one row; a new column or a new question gets numbers that make sense for it."""
        row = self.rows[i]
        if row.draft:
            new = {"on": True, **new, "draft": False}
        key, how = new.get("key", row.key), new.get("how", row.how)
        if key != row.key:
            new.setdefault("a", usual(model, key))
            row = replace(row, b=None)
        if how != row.how or key != row.key:
            low, high = ends(model, key)
            a = new.get("a", row.a)
            if how in ("top", "bottom"):
                new["a"] = 5 if row.how not in ("top", "bottom") or key != row.key else a
                new["b"] = None
            elif row.how in ("top", "bottom"):
                a = new["a"] = usual(model, key)
            if how == "in" and new.get("b") is None:
                new["a"], new["b"] = (low, a) if row.how in ("<=", "<") and low < a else (a, max(high, a))
            elif how == "near" and not isinstance(new.get("b"), tuple):
                new["b"] = tolerance(key)
            elif how not in ("in", "near"):
                if row.how == "in" and "a" not in new and how in ("<=", "<"):
                    new["a"] = row.b
                new["b"] = None
        if how == "in" and key not in PERIODS:
            a, b = new.get("a", row.a), new.get("b", row.b)
            if a > b:
                new["a"], new["b"] = b, a
        self.rows[i] = replace(row, **new)

    def remove(self, i):
        del self.rows[i]


def ends(model, key):
    """The smallest and the largest value of a column."""
    facts = model.histogram(key)
    return facts["low"], facts["high"]


def usual(model, key):
    """A first number for a column: its median, rounded like a dragged one."""
    values = model.value(key)
    values = values[np.isfinite(values)]
    if not len(values):
        return 0
    middle = float(np.median(values))
    found = model.value_at(key, model.part_of(key, middle)) if len(values) > 1 else middle
    return _number(middle if found is None else found)


def tolerance(key):
    """What "like this one" means: 10 %, for directions 5 degrees."""
    return (5, False) if key in PERIODS else (10, True)


def dropped_by(model, row):
    """How many regions of all do not meet this row alone."""
    return model.count - int(Condition(row.tree(), model.names).test(model.value, model.count, model.numbers).sum())


def cell_text(model, key, row, how):
    """The new condition for "only at least / at most / near the value of this row"."""
    value = _number(float(model.value(key)[row]))
    if not math.isfinite(value):
        raise ValueError("region %d has no %s" % (model.numbers[row], key))
    if how == "near":
        before, parts = model.condition._steps()
        near = ("near", key, value, tolerance(key))
        return text_of(before, [p for p in parts if (span_of(p) or (p[1] if p[0] == "near" else None,))[0] != key] + [near])
    low, high = model.condition.span(key) or (None, None)
    low, high = (value, high) if how == ">=" else (low, value)
    if low is not None and high is not None and low > high:
        low, high = (value, None) if how == ">=" else (None, value)
    return model.condition.with_span(key, low, high)


# --------------------------------------------------------------------------- #
# a condition from samples; who proposes can be exchanged
# --------------------------------------------------------------------------- #
@dataclass
class Proposal:
    """What a proposer answers. *where*: the condition. *spans*: ``{column: (low, high)}``, ends may be infinite. *lost*: numbers of the samples to
    keep that it drops, *kept*: numbers of the samples to drop that it keeps. *sure*: False when a condition as good as this is
    found by chance as easily. *note*: one sentence of the proposer."""

    where: str
    spans: dict = field(default_factory=dict)
    lost: list = field(default_factory=list)
    kept: list = field(default_factory=list)
    note: str = ""
    sure: bool = True
    known: str = ""                                              # the ranges of the good samples: outside a region is unknown

    @property
    def wrong(self):
        return len(self.lost) + len(self.kept)


#: name -> function(model, good, bad) -> Proposal (or a condition as text). *good*, *bad*: numbers of the regions that were marked.
#: ``ValueError`` says why there is no proposal; ``ImportError`` that this proposer is not installed.
PROPOSERS: dict[str, Callable] = {}

#: column here -> the item of ``object_items`` with the same definition. Meaning, and how it turns with the part, come from there.
ITEM_OF = {**{k: k for k in ("area", "rect_length", "rect_width", "orientation_deg", "perimeter", "circularity", "convexity", "solidity", "holes", "feret_max",
                             "feret_min", "major", "minor", "eccentricity", "extent", "equiv_diameter", "rect_angle_deg", "hu1", "hu2", "pattern_overlap",
                             "pattern_overlap_share")},
           "euler": "euler_number", "x": "col", "y": "row", "box_x": "col_min", "box_y": "row_min", "box_w": "width", "box_h": "height", "rect_x": "rect_col",
           "rect_y": "rect_row", "border": "touches_border", "mean": "mean_gray", "min": "min_gray", "max": "max_gray", "deviation": "deviation_gray",
           "contrast": "contrast_gray", "red": "mean_r", "green": "mean_g", "blue": "mean_b"}
_COLUMN_OF = {item: key for key, item in ITEM_OF.items()}
#: Where a region lies or how it is turned says nothing about what kind of thing it is: not used for a proposal.
_PLACES = ("x", "y", "box_x", "box_y", "rect_x", "rect_y", "border", "orientation_deg", "rect_angle_deg", "hu1", "hu2")


def by_samples(model, good, bad):
    """``fullseye.object_suggest``: few columns that divide the samples with the widest gap."""
    from objtable import object_suggest
    if model.layers is not None:
        raise ValueError("regions that lie on top of each other cannot be proposed for yet")
    labels = np.concatenate([np.zeros(1, model.numbers.dtype), model.numbers])[model.index]
    items = [ITEM_OF[k] for k in model.keys if k in ITEM_OF and k not in _PLACES]
    found = object_suggest(labels, good, bad, image=model.picture, features=items, spacing=None if model.scale == 1 else model.scale)
    if not found["where"]:
        raise ValueError("no feature divides these samples: mark others, or more of them")
    where = selectcond.condition(found["where"]).renamed(lambda name: _COLUMN_OF.get(name, name))
    return Proposal(str(where), sure=bool(found["sure"]))


PROPOSERS["samples"] = by_samples


def proposers():
    """The proposers that can be used here."""
    out = []
    for name in PROPOSERS:
        if name == "samples":
            try:
                import objtable
                if not hasattr(objtable, "object_suggest"):
                    continue
            except ImportError:
                continue
        out.append(name)
    return out


def propose(model, by="samples"):
    """A condition from the regions that are marked in ``model.samples`` ({number: True to keep, False to drop}). How many samples it gets wrong
    is counted here with the numbers of the window, whoever proposes."""
    good, bad = ([n for n, keep in model.samples.items() if keep is want] for want in (True, False))
    if not good or not bad:
        raise ValueError("mark at least one region to keep and one to drop")
    found = PROPOSERS[by](model, good, bad)
    return judged(model, found if isinstance(found, Proposal) else Proposal(str(found)))


def judged(model, found):
    """The proposal *found* with what it does to the samples of the window."""
    good, bad = ([n for n, keep in model.samples.items() if keep is want] for want in (True, False))
    condition = Condition(found.where, model.names)
    keep = condition.test(model.value, model.count, model.numbers)
    if found.known:
        keep = keep & Condition(found.known, model.names).test(model.value, model.count, model.numbers)
    stays = dict(zip(model.numbers.tolist(), keep.tolist()))
    found.where = str(condition)
    found.spans = found.spans or {k: condition.span(k) for k in condition.columns if condition.span(k)}
    found.lost, found.kept = [n for n in good if not stays[n]], [n for n in bad if stays[n]]
    return found


# --------------------------------------------------------------------------- #
# the names: one list for the window, commands, the copy and the printed page
# --------------------------------------------------------------------------- #
GROUPS = ("size", "shape", "direction", "position", "pattern", "brightness", "texture", "moments")
_GROUP = {**dict.fromkeys(("area", "rect_length", "rect_width", "perimeter", "feret_max", "feret_min", "major", "minor", "equiv_diameter", "box_w", "box_h"), "size"),
          **dict.fromkeys(("orientation_deg", "rect_angle_deg"), "direction"), **dict.fromkeys(("deviation", "contrast"), "texture")}


def group_of(key):
    column = COLUMNS[key]
    return _GROUP.get(key) or {"grey": "brightness"}.get(column.group, column.group)


def meaning(key, language="en"):
    """One line on what a column is. It comes from the dictionary of ``object_items``; for what is not in there, from the definition of the column."""
    items = _dictionary(language)
    return items[ITEM_OF[key]]["definition"] if ITEM_OF.get(key) in items else COLUMNS[key].text


_items: dict = {}


def _dictionary(language="en"):
    """``{item: {"definition", "turning", ...}}`` from ``object_items``, the one list of features of the package; empty where it is not installed."""
    if language not in _items:
        try:
            from objtable import LANGUAGES, object_items
            found = object_items(lang=language if language in LANGUAGES else "en", ndim=2)
            columns = {k: v for k, v in found.items() if hasattr(v, "__len__") and not isinstance(v, str) and len(v) == len(found["name"])}
            _items[language] = {name: {k: v[i] for k, v in columns.items()} for i, name in enumerate(found["name"])}
        except ImportError:
            _items[language] = {}
    return _items[language]


#: How a feature behaves when the part is turned, as ``object_items`` says it in its column ``turning`` (where it has one).
TURNING = ("same", "turns", "follows")


def turning(key, language="en"):
    """``(same, turns or follows, a hint such as another feature to use)``; empty texts when the dictionary does not say it."""
    item = _dictionary(language).get(ITEM_OF.get(key), {})
    return str(item.get("turning") or ""), str(item.get("turning_hint") or "")


def titles(key):
    """Every heading of a column in the languages of the window."""
    from fullseye_view_features_words import WORDS
    return tuple(dict.fromkeys(WORDS[key]))


def names(model, search="", turn=""):
    """``[{"key", "title", "unit", "group", "meaning", "low", "high", "shown", "there", "turning"}]`` in the order of the groups. *shown*: is it a column of
    the table now? The others work in a condition as well. *there*: can it be used (grey values need a picture)?"""
    from fullseye_view_features_words import language, word
    out, wanted = [], folded(search).split()
    for key in sorted(COLUMNS, key=lambda k: GROUPS.index(group_of(k))):
        there = key in model.keys
        text, turns = meaning(key, language()), turning(key, language())[0]
        if turn and turns != turn:
            continue
        if wanted and not all(w in folded(" ".join((key, *titles(key), text, *(m for m, k in MEANT.items() if k == key)))) for w in wanted):
            continue
        low, high = span_of_data(model, key) if there else (None, None)
        out.append({"key": key, "title": word(key), "unit": model.unit_of(key), "group": group_of(key), "meaning": text, "low": low, "high": high,
                    "shown": key in model.columns, "there": there, "turning": turns})
    return out


def span_of_data(model, key):
    """Smallest and largest value as texts of the window, ``None`` without any."""
    if ("ends", key) not in model._hist:
        values = model.value(key)
        with np.errstate(invalid="ignore"):
            low, high = (float(f.reduce(values)) for f in (np.fmin, np.fmax)) if len(values) else (math.nan, math.nan)
        model._hist["ends", key] = (None, None) if math.isnan(low) else (model.text(key, low), model.text(key, high))
    return model._hist["ends", key]


HEADS = ("Heading", "Name in a condition", "Unit", "Meaning", "Smallest", "Largest")


def names_table(model, form="tsv"):
    """The list as text: ``tsv`` for a spreadsheet, ``html`` as a page to print."""
    from fullseye_view_features_words import language, word
    rows = names(model)
    turns = any(r["turning"] for r in rows)
    heads = (*HEADS, "When the part is turned") if turns else HEADS
    cells = [(r["title"], r["key"], r["unit"], r["meaning"], r["low"] or "", r["high"] or "", *([word("turning " + r["turning"]) if r["turning"] else ""] if turns else []))
             for r in rows]
    if form == "tsv":
        return "\n".join("\t".join(c) for c in ([word(h) for h in heads], *cells)) + "\n"
    if form != "html":
        raise ValueError("form is tsv or html, not %r" % (form,))
    line = lambda c, tag: "<tr>%s</tr>" % "".join("<%s>%s</%s>" % (tag, "<code>%s</code>" % html.escape(v) if i == 1 and tag == "td" else html.escape(v), tag) for i, v in enumerate(c))  # noqa: E731
    body, last = [], None
    for row, c in zip(rows, cells):
        if row["group"] != last:
            last = row["group"]
            body.append('<tr class="group"><td colspan="%d">%s</td></tr>' % (len(heads), html.escape(word("group " + last))))
        body.append(line(c, "td"))
    title = html.escape(word("Names for conditions"))
    return ('<!DOCTYPE html>\n<html lang="%s"><head><meta charset="utf-8"><title>%s</title><style>body{font:10pt sans-serif;margin:2em;color:#111;background:#fff}'
            'table{border-collapse:collapse;width:100%%}td,th{border-bottom:1px solid #bbb;padding:3px 8px;text-align:left;vertical-align:top}'
            'code{font-weight:bold}.group td{background:#eee;font-weight:bold}tr{break-inside:avoid}thead{display:table-header-group}</style></head>'
            '<body><h1>%s</h1><p>%s</p><table><thead>%s</thead><tbody>\n%s\n</tbody></table></body></html>\n') % (
        {"tw": "zh-Hant", "zh": "zh-Hans"}.get(language(), language()), title, title, " &nbsp; ".join("<code>%s</code>" % html.escape(e) for e in examples(model)),
        line([word(h) for h in heads], "th"), "\n".join(body))


# --------------------------------------------------------------------------- #
# while typing
# --------------------------------------------------------------------------- #
FUNCTIONS = ("not ", "top(", "bottom(", "near(", "abs(")
SIGNS = (">=", "<=", ">", "<", "==", "!=", "in [")
WORDS_BETWEEN = ("and", "or", "then")


def examples(model):
    """Five conditions with the numbers of this table, each a way to write."""
    first = next((k for k in ("area", *model.columns) if k in model.keys), model.keys[0])
    other = next((k for k in ("circularity", "solidity", *model.columns) if k in model.keys and k != first), first)
    middle = number_text(usual(model, first))
    low, high = (model.value_at(first, p) for p in (0.25, 0.75))
    return ["%s >= %s" % (first, middle), "%s >= %s and %s >= %s" % (first, middle, other, number_text(usual(model, other))),
            "%s in [%s, %s]" % (first, number_text(low if low is not None else 0), number_text(high if high is not None else 1)), "top(%s, 5)" % first,
            "not near(%s, %s, 10%%)" % (first, middle)]


def _state(before):
    """What can follow this text: ``name``, ``sign`` or ``between``."""
    before = before.rstrip()
    if not before:
        return "name"
    if re.search(r"[\d\])]$", before) and not re.search(r"[^\W\d]\w*$", before):
        return "between"
    last = re.search(r"([^\W\d][\w.]*|`[^`]+`)$", before)
    if not last or last.group().lower() in ("and", "or", "not", "then", "in") or last.group() in selectcond._JOINED:
        return "name"
    return "between" if re.search(r"(<=|>=|==|!=|[<>=])\s*$", before[:last.start()]) else "sign"


def complete(model, text, cursor=None):
    """What can stand at the cursor: ``(start, end, [{"insert", "title", "unit", "low", "high", "meaning", "kind"}])``; the insert takes the place
    of ``text[start:end]``. A name is found by its key, by the heading in every language and by its other names."""
    cursor = len(text) if cursor is None else cursor
    begun = re.search(r"[^\W\d][\w.]*$", text[:cursor])
    start = begun.start() if begun else cursor
    part, state = folded(text[start:cursor]), _state(text[:start])
    end = cursor + len(re.match(r"[\w.]*", text[cursor:]).group()) if part else cursor
    plain = lambda insert, kind: {"insert": insert, "title": "", "unit": "", "low": None, "high": None, "meaning": "", "kind": kind}  # noqa: E731
    if state != "name":
        if state == "sign":
            found = [plain(s, "sign") for s in SIGNS if not part]
        else:
            found = [plain(w + " ", "between") for w in WORDS_BETWEEN if w.startswith(part) or any(j.startswith(part) for j in selectcond.JOINING.get(w, ()))]
        return start, end, found if not (len(found) == 1 and found[0]["insert"].strip() == part) else []
    ranked = []
    for place, row in enumerate(names(model)):
        if not row["there"]:
            continue
        words = [folded(w) for w in (row["key"], *titles(row["key"]), *(m for m, k in MEANT.items() if k == row["key"]))]
        rank = 0 if part in words else 1 if any(w.startswith(part) for w in words) else 2 if any(part in w for w in words) else None
        if rank is not None:
            ranked.append((rank if part else 0 if row["shown"] else 1, model.columns.index(row["key"]) if row["shown"] else 99, place, row))
    found = [{**{k: row[k] for k in ("title", "unit", "low", "high", "meaning")}, "insert": row["key"] + " ", "kind": "name"} for *_, row in sorted(ranked, key=lambda r: r[:3])]
    if part and len(found) and found[0]["insert"].strip() == part and end == cursor:
        found = found if len(found) > 1 else []
    return start, end, found + [plain(f, "function") for f in FUNCTIONS if f.startswith(part)]


def fixes(model, text):
    """For names that do not exist: ``[(start, end, name, [close names])]``."""
    out, known = [], {**{folded(t): k for k in model.keys for t in titles(k)}, **model.names, **MEANT}
    for found in re.finditer(r"`[^`]*`|\"[^\"]*\"|'[^']*'|(?<![\w.])[^\W\d][\w.]*", text):
        name = found.group()
        after = text[found.end():].lstrip()[:1]
        if name[0] in "`\"'" or folded(name) in model.names or name.lower() in selectcond._WORDS or name in selectcond._JOINED:
            continue
        if after == "(" and name in (*selectcond._BUILDERS, "abs"):
            continue
        if folded(name) in MEANT:
            near = [MEANT[folded(name)]]
        else:
            near = list(dict.fromkeys(known[n] for n in difflib.get_close_matches(folded(name), list(known), 6, 0.55)))[:3]
        near = [k for k in near if k in model.keys]
        if near:
            out.append((found.start(), found.end(), name, near))
    return out


# --------------------------------------------------------------------------- #
# the mouse in a histogram: the same rules for the small one in the heading and the large one of the board
# --------------------------------------------------------------------------- #
#: How far from an end the mouse takes hold of it, in pixels: more than the grip is wide.
REACH = 7
LOW, HIGH, MIDDLE, NEW = "low", "high", "middle", "new"


def part_at(model, key, value):
    return model.part_of(key, value)


def under(model, key, span, x, width):
    """What the mouse at *x* (pixels from the left of a histogram that is *width* wide) would take hold of: ``low``, ``high``, ``middle`` or ``new``."""
    if not span or span == (-math.inf, math.inf):
        return NEW
    a, b = (model.part_of(key, v) * (width - 1) for v in span)
    open_low, open_high = math.isinf(span[0]), math.isinf(span[1])
    near = [(abs(x - at), end) for at, end, is_open in ((a, LOW, open_low), (b, HIGH, open_high)) if not is_open and abs(x - at) <= REACH]
    if near:
        if len(near) == 2 and abs(a - b) <= REACH:               # one on top of the other: each is taken from its own side
            return LOW if x < (a + b) / 2 or a == b and x <= a and a > 0 and b >= width - 1 else HIGH
        return min(near)[1]
    inside = a < x < b if a <= b else x > a or x < b
    return NEW if not inside else MIDDLE if not (open_low or open_high) else LOW if open_high else HIGH


@dataclass
class Grip:
    """What is being dragged. ``to(x)`` gives the new span for each place of the mouse; ``before`` is the span to go back to."""

    model: Any
    key: str
    width: int
    before: Optional[tuple]
    what: str
    x: float
    fine: bool = False
    limits: bool = False

    def __post_init__(self):
        self.at, self.start = float(self.x), float(self.x)       # *at*: where the grip is, slower than the mouse when Ctrl is held
        self.span, self.moved = self.before, False
        if self.what in (LOW, HIGH):
            self.shift = self.model.part_of(self.key, self.before[self.what == HIGH]) * (self.width - 1) - self.x      # the end does not jump to the mouse
        else:
            self.shift = 0.0

    def value(self, x):
        """The value at a place; the ends of the histogram are open."""
        part = (x + 0.5) / self.width
        found = self.model.value_at(self.key, part, 10 if self.fine else 1)
        return found if found is not None else -math.inf if part <= 0.5 else math.inf

    def to(self, x, fine=False):
        self.at += (x - self.x) * (0.1 if fine else 1)
        self.x, self.fine, self.moved = x, self.fine or fine, True
        if self.what == NEW:
            low, high = sorted((self.value(self.start), self.value(self.at)))
            self.span = (-math.inf, math.inf) if low == high and math.isinf(low) else (low, high)
        elif self.what == MIDDLE:
            self.span = shifted(self.model, self.key, self.before, (self.at - self.start) / max(1, self.width - 1), 10 if self.fine else 1)
        else:
            low, high = self.before
            here = self.value(self.at + self.shift)
            if self.key in PERIODS and not self.limits and math.isfinite(low) and math.isfinite(high):
                here = min(AXES[self.key][1], max(AXES[self.key][0], here))
                self.span = (here, high) if self.what == LOW else (low, here)      # over the other end: the span goes round
            elif self.what == LOW:
                self.span = (here, high) if here <= high else (high, here)
            else:
                self.span = (low, here) if here >= low else (here, low)
        return self.span


def shifted(model, key, span, by, finer=1):
    """A span moved by a share *by* of the histogram, as wide as before; it stops at the ends of the data. A direction goes round."""
    low, high = span
    facts = model.histogram(key)
    if key in PERIODS:
        step = model.rounded(key, by * (facts["right"] - facts["left"]), 0.5, finer)
        turn = lambda v: _number(round((v + step + 90) % 180 - 90, 9))  # noqa: E731
        return (turn(low), turn(high)) if high - low < 180 else span
    if facts["log"]:                                             # on a logarithmic scale the same width on the screen is the same ratio
        a, b = (model.part_of(key, v) for v in span)
        by = min(max(by, -a), 1 - b)
        ratio = (facts["high"] / facts["low"]) ** by
        return tuple(model.rounded(key, v * ratio, p + by, finer) for v, p in ((low, a), (high, b)))
    ends_ = (facts["low"], facts["high"]) if facts["high"] > facts["low"] else (low, high)
    step = model.rounded(key, by * (facts["right"] - facts["left"]), 0.5, finer)
    step = min(max(step, min(0, ends_[0] - low)), max(0, ends_[1] - high))
    clean = lambda v: float("%.12g" % (v + step))  # noqa: E731
    return clean(low), clean(high)


def nudged(model, key, span, what, steps, finer=1):
    """A span after an arrow key: *steps* small steps for an end or for all of it."""
    facts = model.histogram(key)
    if what == MIDDLE:
        return shifted(model, key, span, steps / 200, finer) if all(map(math.isfinite, span)) else nudged(model, key, span, HIGH if math.isinf(span[0]) else LOW, steps, finer)
    old = span[what == HIGH]
    if not math.isfinite(old):
        old = facts["high" if what == HIGH else "low"]
    if facts["log"]:
        step = old * ((facts["high"] / facts["low"]) ** (1 / 200) - 1)
    else:
        step = (facts["right"] - facts["left"]) / 200
    step = model.rounded(key, step, model.part_of(key, old), finer) or 1
    new = float("%.12g" % (old + steps * abs(step)))
    if key in PERIODS:
        new = (new + 90) % 180 - 90
        return (new, span[1]) if what == LOW else (span[0], new)
    new = min(max(new, facts["low"]), facts["high"])
    return (min(new, span[1]), span[1]) if what == LOW else (span[0], max(new, span[0]))
