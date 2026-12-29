# -*- coding: utf-8 -*-
"""selectcond — one way to say which items of a list stay: conditions on a table of named values.

Regions, contours, line segments, characters, points, Gaussians of a splat: whatever is selected, the question is
the same. There is a table with one column per feature and one row per item, and a condition such as
``"area > 200 and circularity > 0.8"``. :func:`select_rows` returns the row numbers that stay, and can say for every
row that goes what was wrong with it. :func:`condition_names` returns the names a condition uses, so that a caller
computes only those columns. Nothing here knows what a row stands for, and there is no loop over rows: a million
rows are fine. The reasons are kept as one answer per comparison and row, and become words only when asked for.

The text of a condition (it is read by the parser in this file, never by ``eval``)::

    area > 200                              <  <=  >  >=  ==  !=
    10 <= area <= 20                        both ends
    area in [10, 20]                        both ends included; area not in [10, 20] is the rest
    area / perimeter > 3                    + - * / and abs(...) of columns and numbers, compared with < <= > >= == !=
    width > height                          two columns
    closed and not (length < 5 or row > 90) and, or, not, parentheses; a yes/no column needs no comparison
    kind == "hole"                          a column of text, with == and != only
    near(area, 120, 10%)                    within 10 % of 120; near(area, 120, 5) is within 5
    like(7, 10%, area, circularity)         each named value within 10 % of the value of row 7
    like({area: 120, circularity: 0.9}, 5%) the same with a sample given by its values
    nearest(7, 3, area, circularity)        the 3 rows most similar to row 7 (row 7 is one of them)
    top(length, 3)   bottom(length, 3)      the 3 largest / smallest
    not outlier(distance, 5)                drop values more than 5 MAD from the median, on either side
    not outlier(distance, 5, high, label)   only the ones above it, judged inside each group of equal label
    area > 200 then top(circularity, 3)     first the left side, then the right side among what is left
    `mean gray` > 0.5                       back quotes around a name that is not a plain word
    area ≥ 200 かつ circularity ≥ 0.8       ≥ ≤ ≠, =, &&, ||, wide signs and digits, and the words for and / or in seven languages

``and`` binds tighter than ``or``, and ``then`` is the loosest. ``area > 200 and top(circularity, 3)`` keeps the
rows that are large *and* among the three roundest of **all** rows; with ``then`` it is the three roundest of the
large ones.

``str()`` of a condition is always the plain form with ``and``, ``or``, ``>=`` and the names as they are in the table, so a text
that was typed with other signs or words can be passed on.

A value that is missing (``nan``, ``None``, a masked entry) makes a comparison neither true nor false. A row whose
answer hangs on a missing value is dropped and listed in ``missing``; ``area > 200 or circularity > 0.8`` still
keeps a row with area 300 and no circularity. A calculation without a result (0 / 0, or with a missing value in it) is missing, too.

``outlier`` measures from the median in units of the MAD (the median of the distances to the median), because the mean
and the standard deviation are themselves pulled by the outliers. The MAD is used as it is; for a normal distribution
the standard deviation is 1.4826 MAD, so ``3`` there marks 4.3 % of good values and ``5`` marks 0.07 %. Where nearly
all values are equal (MAD 0), or a group has fewer than 5 rows with a value, nothing is judged: no row is an outlier,
and ``notes`` of the result says so.
"""
from __future__ import annotations

import difflib
import math
import re
from typing import Any, Iterable, Mapping, Optional, Sequence

import numpy as np

__all__ = ["Condition", "ConditionError", "Selection", "condition", "condition_names", "select_rows",
           "in_range", "outside", "top", "bottom", "near", "like", "nearest", "outlier",
           "MISSING_RULES", "OUTLIER_SIDES", "OUTLIER_MIN_ROWS"]

#: What to do with a row whose answer hangs on a missing value.
MISSING_RULES: tuple[str, ...] = ("drop", "keep", "error")

#: Which side of the median :func:`outlier` looks at.
OUTLIER_SIDES: tuple[str, ...] = ("both", "high", "low")

#: A group with fewer rows with a value than this is not judged by :func:`outlier`.
OUTLIER_MIN_ROWS = 5

_MAX_TEXT = 20000
_MAX_DEPTH = 60
_WORDS = ("and", "or", "not", "in", "then", "true", "false", "inf")
#: Other ways to write a sign; quoted texts and names in back quotes are left alone.
_SIGNS = {**{code: code - 0xFEE0 for code in range(0xFF01, 0xFF5F)}, 0x3000: " ", ord("≥"): ">=", ord("≧"): ">=", ord("≤"): "<=", ord("≦"): "<=",
          ord("≠"): "!=", ord("×"): "*", ord("÷"): "/", ord("−"): "-", ord("、"): " and "}
#: Words for "and" and "or". They are read as such only where a condition has just ended, so a column may have one of these names.
JOINING: dict[str, tuple[str, ...]] = {
    "and": ("かつ", "且つ", "并且", "並且", "而且", "且", "그리고", "und", "et"),
    "or": ("または", "又は", "もしくは", "或者", "或", "또는", "oder", "ou")}
_JOINED = {word: key for key, words in JOINING.items() for word in words}
_GLUED = re.compile(r"\s*(%s)" % "|".join(sorted((w for w in _JOINED if not w.isascii()), key=len, reverse=True)))      # no space around these
_FLIP = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "==", "!=": "!="}


class ConditionError(ValueError):
    """A condition that cannot be read, names an unknown column or does not fit the table."""


# --------------------------------------------------------------------------- #
# The tree                                                                     #
# --------------------------------------------------------------------------- #
class Condition:
    """A condition that has been read. ``str()`` gives its text; ``&``, ``|``, ``~`` and :meth:`then` combine.

    Make one with :func:`condition` (from text) or with :func:`in_range`, :func:`outside`, :func:`top`,
    :func:`bottom`, :func:`near`, :func:`like`, :func:`nearest`.
    """

    __slots__ = ("_node",)

    def __init__(self, node):
        self._node = node

    @property
    def names(self) -> list[str]:
        """The column names used, each once, in the order they appear."""
        out: list[str] = []
        _collect(self._node, out)
        return list(dict.fromkeys(out))

    def __and__(self, other):
        return Condition(("and", _parts("and", self, condition(other))))

    def __or__(self, other):
        return Condition(("or", _parts("or", self, condition(other))))

    def __invert__(self):
        _no_then(self._node, "not")
        return Condition(("not", self._node))

    def __rand__(self, other):
        return condition(other) & self

    def __ror__(self, other):
        return condition(other) | self

    @property
    def node(self) -> tuple:
        """The condition as nested tuples, for programs that show its parts. Kinds: ``and``, ``or``, ``then`` (children), ``not`` (child), ``cmp``
        (name, sign, value), ``calc`` (left, sign, right), ``in`` (name, low, high, outside), ``near``, ``top``, ``bottom``, ``flag``,
        ``like``, ``nearest``, ``outlier``."""
        return self._node

    def renamed(self, find) -> "Condition":
        """The same condition with ``find(name)`` for every name: for names that are written in another way or language."""
        return Condition(_renamed(self._node, find))

    def with_rows(self, place) -> "Condition":
        """The same with ``place(n)`` for every sample that is given by its row, ``like(7, ...)`` and ``nearest(7, ...)``: for tables whose rows
        have numbers of their own."""
        def walk(node):
            if node[0] in ("and", "or", "then"):
                return (node[0], tuple(walk(c) for c in node[1]))
            if node[0] == "not":
                return ("not", walk(node[1]))
            if node[0] in ("like", "nearest") and node[1][0] == "row":
                return (node[0], ("row", int(place(node[1][1]))), *node[2:])
            return node
        return Condition(walk(self._node))

    def then(self, other) -> "Condition":
        """``other``, asked only of the rows that this condition keeps."""
        return Condition(("then", _parts("then", self, condition(other))))

    def __bool__(self):
        raise TypeError("a Condition has no truth value: combine conditions with & | ~ (not with and / or / not)")

    def __eq__(self, other):
        return isinstance(other, Condition) and self._node == other._node

    def __hash__(self):
        return hash(str(self))

    def __str__(self):
        return _text(self._node, 0)

    def __repr__(self):
        return "condition(%r)" % str(self)


def _parts(kind, *conds):
    """The children of an and / or / then node; nested nodes of the same kind are flattened."""
    out = []
    for c in conds:
        if kind != "then":
            _no_then(c._node, kind)
        out.extend(c._node[1] if c._node[0] == kind else [c._node])
    return tuple(out)


def _no_then(node, where):
    if node[0] == "then":
        raise ConditionError("'then' cannot stand inside '%s': it separates whole steps, "
                             "\"first condition then second condition\"" % where)


def _renamed(node, find):
    k = node[0]
    if k in ("and", "or", "then"):
        return (k, tuple(_renamed(c, find) for c in node[1]))
    if k == "not":
        return ("not", _renamed(node[1], find))
    if k == "cmp":
        return ("cmp", find(node[1]), node[2], _renamed_value(node[3], find))
    if k == "calc":
        return ("calc", _renamed_value(node[1], find), node[2], _renamed_value(node[3], find))
    if k in ("like", "nearest"):
        sample = node[1] if node[1][0] == "row" else (node[1][0], tuple((find(n), v) for n, v in node[1][1]))
        return (k, sample, node[2], tuple(find(n) for n in node[3]))
    if k == "outlier":
        return (k, find(node[1]), node[2], node[3], None if node[4] is None else find(node[4]))
    return (k, find(node[1]), *node[2:])


def _renamed_value(v, find):
    if v[0] == "name":
        return ("name", find(v[1]))
    return v if v[0] in ("num", "text") else (v[0], *(_renamed_value(part, find) for part in v[1:]))


def _value_names(v, out):
    """The names in a value or a calculation."""
    if v[0] == "name":
        out.append(v[1])
    elif v[0] not in ("num", "text"):
        for part in v[1:]:
            _value_names(part, out)
    return out


def _collect(node, out):
    k = node[0]
    if k in ("and", "or", "then"):
        for c in node[1]:
            _collect(c, out)
    elif k == "not":
        _collect(node[1], out)
    elif k == "cmp":
        out.append(node[1])
        if node[3][0] == "name":
            out.append(node[3][1])
    elif k == "calc":
        _value_names(node[1], out)
        _value_names(node[3], out)
    elif k in ("like", "nearest"):
        out.extend(node[3])
    elif k == "outlier":
        out.append(node[1])
        if node[4] is not None:
            out.append(node[4])
    else:                                              # flag, in, near, top, bottom
        out.append(node[1])


def _name_text(name):
    if re.fullmatch(r"[^\W\d]\w*(\.\w+)*", name) and name.lower() not in _WORDS:
        return name
    return "`%s`" % name


def _num_text(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if math.isinf(v):
        return "inf" if v > 0 else "-inf"
    return repr(v)


def _value_text(v, level=0):
    """*level*: 0 sums, 1 products, 2 what stands after ``-`` or ``/``."""
    if v[0] in ("+", "-", "*", "/"):
        mine = 0 if v[0] in "+-" else 1
        s = "%s %s %s" % (_value_text(v[1], mine), v[0], _value_text(v[2], mine + 1))
        return "(%s)" % s if mine < level else s
    if v[0] == "neg":
        return "-" + _value_text(v[1], 2) if not level else "(-%s)" % _value_text(v[1], 2)
    if v[0] == "abs":
        return "abs(%s)" % _value_text(v[1])
    if v[0] == "name":
        return _name_text(v[1])
    if v[0] == "text":
        return '"%s"' % v[1].replace("\\", "\\\\").replace('"', '\\"')
    return _num_text(v[1])


def _tol_text(tol):
    return _num_text(tol[0]) + ("%" if tol[1] else "")


def _sample_text(s):
    if s[0] == "row":
        return str(s[1])
    return "{%s}" % ", ".join("%s: %s" % (_name_text(n), _num_text(v)) for n, v in s[1])


_LEVEL = {"then": 0, "or": 1, "and": 2, "not": 3}


def _text(node, level):
    k = node[0]
    if k in ("and", "or", "then"):
        mine = _LEVEL[k]
        s = (" %s " % k).join(_text(c, mine + 1) for c in node[1])
        return "(%s)" % s if mine < level else s
    if k == "not":
        return "not " + _text(node[1], 4 if node[1][0] in _LEVEL else 3)
    if k == "flag":
        return _name_text(node[1])
    if k == "cmp":
        return "%s %s %s" % (_name_text(node[1]), node[2], _value_text(node[3]))
    if k == "calc":
        return "%s %s %s" % (_value_text(node[1]), node[2], _value_text(node[3]))
    if k == "in":
        return "%s %s [%s, %s]" % (_name_text(node[1]), "not in" if node[4] else "in",
                                   _num_text(node[2]), _num_text(node[3]))
    if k == "near":
        return "near(%s, %s, %s)" % (_name_text(node[1]), _num_text(node[2]), _tol_text(node[3]))
    if k in ("top", "bottom"):
        return "%s(%s, %d)" % (k, _name_text(node[1]), node[2])
    if k == "outlier":
        more = [] if node[4] is None and node[3] == "both" else [node[3]]
        more += [] if node[4] is None else [_name_text(node[4])]
        return "outlier(%s)" % ", ".join([_name_text(node[1]), _num_text(node[2])] + more)
    arg = _tol_text(node[2]) if k == "like" else str(node[2])
    return "%s(%s)" % (k, ", ".join([_sample_text(node[1]), arg] + [_name_text(n) for n in node[3]]))


# --------------------------------------------------------------------------- #
# Making conditions without text                                               #
# --------------------------------------------------------------------------- #
def _number(v, what):
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        if math.isnan(v):
            raise ConditionError("%s is nan: no value can be compared with it" % what)
        return float(v)
    raise ConditionError("%s must be a number, got %r" % (what, v))


def _name(v):
    if not isinstance(v, str) or not v or "`" in v:
        raise ConditionError("a column name must be non-empty text without a back quote, got %r" % (v,))
    return v


def _count(v, what):
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) or v < 1:
        raise ConditionError("%s: the number of rows must be a whole number of 1 or more, got %r" % (what, v))
    return int(v)


def _tolerance(v, what):
    """(size, relative). Text such as ``"10%"`` gives (10, True), a number is absolute."""
    if isinstance(v, tuple):
        return v
    rel = isinstance(v, str)
    if rel:
        m = re.fullmatch(r"\s*(\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+)\s*%\s*", v)
        if not m:
            raise ConditionError("%s: the tolerance must be a number or a text such as '10%%', got %r" % (what, v))
        v = int(m.group(1)) if m.group(1).isdigit() else float(m.group(1))
    v = _number(v, what + ": the tolerance")
    if v < 0:
        raise ConditionError("%s: the tolerance must not be negative, got %r" % (what, v))
    return (v, rel)


def _range_node(name, lo, hi, out):
    lo = -math.inf if lo is None else _number(lo, "the lower end for %s" % name)
    hi = math.inf if hi is None else _number(hi, "the upper end for %s" % name)
    return ("in", _name(name), lo, hi, bool(out))


def in_range(name: str, lo: Optional[float] = None, hi: Optional[float] = None) -> Condition:
    """The values from ``lo`` to ``hi``, both included; ``None`` leaves an end open. Text: ``name in [lo, hi]``."""
    return Condition(_range_node(name, lo, hi, False))


def outside(name: str, lo: Optional[float] = None, hi: Optional[float] = None) -> Condition:
    """The values below ``lo`` or above ``hi`` (``lo`` and ``hi`` do not pass). Text: ``name not in [lo, hi]``."""
    return Condition(_range_node(name, lo, hi, True))


def top(name: str, n: int) -> Condition:
    """The ``n`` rows with the largest value. On equal values the lower row number comes first."""
    return Condition(("top", _name(name), _count(n, "top")))


def bottom(name: str, n: int) -> Condition:
    """The ``n`` rows with the smallest value. On equal values the lower row number comes first."""
    return Condition(("bottom", _name(name), _count(n, "bottom")))


def near(name: str, value: float, tolerance) -> Condition:
    """The values within ``tolerance`` of ``value``; a tolerance such as ``"10%"`` is a share of ``value``."""
    tol = _tolerance(tolerance, "near")
    value = _number(value, "near: the value")
    if math.isinf(value):
        raise ConditionError("near: the value must be finite")
    if tol[1] and value == 0:
        raise ConditionError("near: a share of 0 is 0 — give the tolerance for %s as a number" % name)
    return Condition(("near", _name(name), value, tol))


def _sample(sample, names, what):
    if isinstance(sample, Mapping):
        items = tuple((_name(k), _number(v, "%s: the sample value of %s" % (what, k))) for k, v in sample.items())
        if any(math.isinf(v) for _, v in items):
            raise ConditionError("%s: the sample values must be finite" % what)
        have = [k for k, _ in items]
        names = tuple(names) or tuple(have)
        lost = [n for n in names if n not in have]
        if lost:
            raise ConditionError("%s: the sample has no value for %s" % (what, ", ".join(lost)))
        node = ("values", items)
    elif isinstance(sample, (int, np.integer)) and not isinstance(sample, (bool, np.bool_)) and sample >= 0:
        node = ("row", int(sample))
    else:
        raise ConditionError("%s: the sample must be a row number (0 or more) or a set of values "
                             "such as {area: 120}, got %r" % (what, sample))
    names = tuple(dict.fromkeys(_name(n) for n in names))
    if not names:
        raise ConditionError("%s: name at least one column to compare" % what)
    return node, names


def like(sample, tolerance, *names: str) -> Condition:
    """The rows whose every named value is within ``tolerance`` of the sample.

    ``sample`` is a row number or a mapping name → value (then ``names`` may be left out). A tolerance such as
    ``"10%"`` is a share of each sample value.
    """
    node, names = _sample(sample, names, "like")
    return Condition(("like", node, _tolerance(tolerance, "like"), names))


def nearest(sample, n: int, *names: str) -> Condition:
    """The ``n`` rows most similar to the sample.

    The difference in each column is divided by the standard deviation of that column, and the squares are added.
    When the sample is a row number, that row is itself one of the ``n``. At equal distance the sample row comes
    first, then the lower row number.
    """
    node, names = _sample(sample, names, "nearest")
    return Condition(("nearest", node, _count(n, "nearest"), names))


def outlier(name: str, k: float, side: str = "both", by: Optional[str] = None) -> Condition:
    """The rows whose value is more than ``k`` MAD away from the median; ``~outlier(...)`` / ``not outlier(...)`` drops
    them.

    ``side``: ``"both"``, ``"high"`` (above the median only) or ``"low"``. ``by``: a column of group numbers (or
    texts); the median and the MAD are then those of the row's own group. Nothing is judged in a group with fewer than
    :data:`OUTLIER_MIN_ROWS` values or with MAD 0: its rows are no outliers, and the result notes it.
    """
    k = _number(k, "outlier: the number of MAD")
    if isinstance(k, bool) or not 0 < k < math.inf:
        raise ConditionError("outlier: the number of MAD must be positive, got %r" % (k,))
    if side not in OUTLIER_SIDES:
        raise ConditionError("outlier: the side must be one of %s, got %r" % (", ".join(OUTLIER_SIDES), side))
    return Condition(("outlier", _name(name), k, side, None if by is None else _name(by)))


_BUILDERS = {"outlier": outlier, "near": near, "like": like, "nearest": nearest, "top": top, "bottom": bottom}


# --------------------------------------------------------------------------- #
# Reading the text                                                             #
# --------------------------------------------------------------------------- #
_TOKEN = re.compile(r"""\s*(?:
    (?P<num>(?:\d+(?:_\d+)*\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<name>[^\W\d]\w*(?:\.\w+)*)
  | `(?P<quoted>[^`]+)`
  | "(?P<dq>(?:[^"\\]|\\.)*)" | '(?P<sq>(?:[^'\\]|\\.)*)'
  | (?P<op><=|>=|==|!=|&&|\|\||[<>=()\[\]{},:%+*/-])
)""", re.X)
_HINTS = {"&": "write 'and'", "|": "write 'or'", "!": "write 'not' or !="}
_ONE_SIGN = {"=": ("op", "=="), "&&": ("word", "and"), "||": ("word", "or")}


def _plain_signs(text):
    """The text with plain signs and digits, except inside quotation marks."""
    if text.isascii():
        return text
    parts = re.split(r"""(`[^`]*`|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')""", text)
    return "".join(p if i % 2 else p.translate(_SIGNS) for i, p in enumerate(parts))


class _Parser:
    def __init__(self, text):
        self.text = text = _plain_signs(text)
        self.toks = []                                 # (kind, value, position)
        self.depth = 0
        opened, self.close = [], {}                    # where the bracket of a token closes
        self.i = 0
        pos, end = 0, len(text.rstrip())
        while pos < end:
            ended = self.toks and (self.toks[-1][0] in ("num", "name", "col", "text") or self.toks[-1][1] in (")", "]"))
            glued = _GLUED.match(text, pos) if ended and not text.isascii() else None
            if glued:
                self.toks.append(("word", _JOINED[glued.group(1)], glued.start(1)))
                pos = glued.end()
                continue
            m = _TOKEN.match(text, pos)
            if not m:
                while text[pos].isspace():
                    pos += 1
                self.fail("cannot read %r" % text[pos], pos, _HINTS.get(text[pos]))
            kind = m.lastgroup
            val = m.group(kind)
            at = m.start(kind)
            if (kind == "num" and m.end() < len(text) and (text[m.end()].isalnum() or text[m.end()] in "_.")
                    and not _GLUED.match(text, m.end()) and not re.match(r"(?i)(and|or|then)\b", text[m.end():])):
                self.fail("cannot read the number", at, "a name that starts with a digit goes in back quotes")
            if kind in ("dq", "sq"):
                kind, val = "text", re.sub(r"\\(.)", r"\1", val)
            elif kind == "name" and val.lower() in _WORDS:
                kind, val = "word", val.lower()
            elif kind == "quoted":
                kind = "col"
            if kind == "op":
                kind, val = _ONE_SIGN.get(val, (kind, val))
                if val == "(":
                    opened.append(len(self.toks))
                elif val == ")" and opened:
                    self.close[opened.pop()] = len(self.toks)
            self.toks.append((kind, val, at))
            pos = m.end()
        self.toks.append(("end", "", len(text)))

    def fail(self, what, at=None, hint=None):
        at = self.toks[self.i][2] if at is None else at
        near_text = self.text[max(0, at - 20):at] + " >>> " + self.text[at:at + 20]
        raise ConditionError("condition: %s at character %d (%s)%s"
                             % (what, at + 1, near_text.strip(), " — " + hint if hint else ""))

    def peek(self, kind, val=None):
        t = self.toks[self.i]
        return t[0] == kind and (val is None or t[1] == val)

    def take(self, kind, val=None):
        if self.peek(kind, val):
            self.i += 1
            return True
        return False

    def need(self, val, hint=None):
        if not self.take("op", val):
            self.fail("expected '%s'" % val, None, hint)

    def deeper(self):
        self.depth += 1
        if self.depth > _MAX_DEPTH:
            self.fail("more than %d levels of parentheses or 'not'" % _MAX_DEPTH)

    # grammar: steps = either ('then' either)*; either = both ('or' both)*; both = single ('and' single)*
    def steps(self):
        out = self.chain("then", lambda: self.chain("or", lambda: self.chain("and", self.single)))
        if not self.peek("end"):
            if self.peek("word", "then"):
                self.fail("'then' cannot stand here")
            self.fail("expected 'and', 'or', 'then' or the end")
        return out

    def chain(self, word, item):
        parts = [Condition(item())]
        while self.take("word", word) or self.peek("name") and _JOINED.get(self.toks[self.i][1].lower()) == word and self.take("name"):
            parts.append(Condition(item()))
        return parts[0]._node if len(parts) == 1 else (word, _parts(word, *parts))

    def single(self):
        if self.take("word", "not"):
            self.deeper()
            node = ("not", self.single())
            self.depth -= 1
            return node
        if self.peek("op", "(") and not self.calculates(self.i):
            self.i += 1
            self.deeper()
            node = self.chain("or", lambda: self.chain("and", self.single))
            if self.peek("word", "then"):
                self.fail("'then' cannot stand inside parentheses", None, "it separates whole steps")
            self.need(")")
            self.depth -= 1
            return node
        t = self.toks[self.i]
        if t[0] == "name" and self.toks[self.i + 1][:2] == ("op", "("):
            if t[1] == "abs":
                return self.comparison()
            if t[1] not in _BUILDERS:
                close = difflib.get_close_matches(t[1], list(_BUILDERS), 1)
                self.fail("unknown function %r" % t[1], None,
                          ("did you mean %s? " % close[0] if close else "") + "there are " + ", ".join((*_BUILDERS, "abs")))
            return self.call(t[1])
        return self.comparison()

    def calculates(self, i):
        """Is the bracket at token *i* part of a calculation, as in ``(a + b) / 2 > 3``? What stands behind it tells."""
        after = self.toks[self.close[i] + 1] if i in self.close else ("end", "")
        return after[0] == "op" and after[1] in (*"+-*/", *_FLIP) or after[:2] == ("word", "in")

    def column(self):
        t = self.toks[self.i]
        if t[0] not in ("name", "col"):
            self.fail("expected the name of a column")
        self.i += 1
        return t[1]

    def number(self):
        sign = -1 if self.take("op", "-") else 1
        if sign == 1:
            self.take("op", "+")
        t = self.toks[self.i]
        self.i += 1
        if t[:2] == ("word", "inf"):
            return sign * math.inf
        if t[0] == "num":
            return sign * (int(t[1]) if t[1].isdigit() else float(t[1]))
        self.i -= 1
        self.fail("expected a number")

    def value(self):
        t = self.toks[self.i]
        if t[0] in ("name", "col"):
            self.i += 1
            return ("name", t[1])
        if t[0] == "text":
            self.i += 1
            return ("text", t[1])
        if t[0] == "word" and t[1] in ("true", "false"):
            self.i += 1
            return ("num", t[1] == "true")
        if t[0] in ("num", "op") or t[:2] == ("word", "inf"):
            return ("num", self.number())
        self.fail("expected a name, a number or a quoted text")

    # value = product (('+' | '-') product)*; product = factor (('*' | '/') factor)*; factor = '-' factor | '(' value ')' | abs(value) | value
    def calculation(self, signs=("+", "-")):
        """A value, or a calculation of names and numbers."""
        part = self.factor if signs[0] == "*" else lambda: self.calculation(("*", "/"))
        out, count = part(), 0
        while self.toks[self.i][0] == "op" and self.toks[self.i][1] in signs:
            sign = self.toks[self.i][1]
            count += 1
            if count > _MAX_DEPTH:
                self.fail("more than %d steps in one calculation" % _MAX_DEPTH)
            self.i += 1
            out = (sign, self.counts(out), self.counts(part()))
        return out

    def counts(self, v):
        if v[0] == "text" or v[0] == "num" and isinstance(v[1], bool):
            self.fail("a calculation needs names and numbers")
        return v

    def factor(self):
        t, after = self.toks[self.i], self.toks[min(self.i + 1, len(self.toks) - 1)]
        inner = None
        if t[0] == "op" and t[1] in ("-", "+") and not (after[0] == "num" or after[:2] == ("word", "inf")):
            self.i += 1
            self.deeper()
            inner = self.counts(self.factor())
            inner = ("neg", inner) if t[1] == "-" else inner
        elif t[:2] == ("op", "(") or t[:2] == ("name", "abs") and after[:2] == ("op", "("):
            self.i += 1 if t[0] == "op" else 2
            self.deeper()
            inner = self.calculation()
            self.need(")")
            inner = inner if t[0] == "op" else ("abs", self.counts(inner))
        if inner is None:
            return self.value()
        self.depth -= 1
        return inner

    def comparison(self):
        start = self.toks[self.i][2]
        left = self.calculation()
        if left[0] == "name":
            out = self.peek("word", "not") and self.toks[self.i + 1][:2] == ("word", "in")
            if out or self.peek("word", "in"):
                self.i += 2 if out else 1
                self.need("[", "a range is written [low, high]")
                lo = self.number()
                self.need(",")
                hi = self.number()
                self.need("]")
                return _range_node(left[1], lo, hi, out)
        nodes = []
        while self.toks[self.i][0] == "op" and self.toks[self.i][1] in _FLIP:
            op = self.toks[self.i][1]
            self.i += 1
            right = self.calculation()
            plain = ("name", "num", "text")
            if left[0] == "name" and right[0] in plain:
                nodes.append(("cmp", left[1], op, right))
            elif right[0] == "name" and left[0] in plain:
                nodes.append(("cmp", right[1], _FLIP[op], left))
            elif "text" not in (left[0], right[0]) and _value_names(left, _value_names(right, [])):
                nodes.append(("calc", self.counts(left), op, self.counts(right)))
            else:
                self.fail("a comparison needs the name of a column", start,
                          "a name is written without quotation marks" if "text" in (left[0], right[0]) else None)
            left = right
        if not nodes:
            if left[0] == "name":
                return ("flag", left[1])
            self.fail("a comparison needs the name of a column", start)
        for n in nodes:
            if n[3][0] == "text" and n[2] not in ("==", "!="):
                self.fail("a text can only be compared with == and !=", start)
        return nodes[0] if len(nodes) == 1 else ("and", tuple(nodes))

    def tolerance(self):
        v = self.number()
        if self.take("op", "%"):
            return "%r%%" % v
        return v

    def sample(self):
        if not self.take("op", "{"):
            return self.number()
        out = {}
        while True:
            n = self.column()
            if n in out:
                self.fail("%s is given twice" % n)
            self.need(":")
            out[n] = self.number()
            if not self.take("op", ","):
                break
        self.need("}")
        return out

    def call(self, name):
        at = self.toks[self.i][2]
        self.i += 2                                    # name (
        first = self.sample() if name in ("like", "nearest") else self.column()
        self.need(",")
        if name == "outlier":
            args = [self.number()]
            while len(args) < 3 and self.take("op", ","):
                args.append(self.column())
            if len(args) > 1 and args[1] not in OUTLIER_SIDES:
                self.fail("the third part of outlier must be both, high or low", at,
                          "outlier(%s, 5, both, %s) judges inside each group of %s" % (first, args[1], args[1]))
        else:
            args = [self.number() if name != "like" else self.tolerance()]
        if name == "near":
            self.need(",")
            args.append(self.tolerance())
        if name in ("like", "nearest"):
            while self.take("op", ","):
                args.append(self.column())
        self.need(")")
        try:
            return _BUILDERS[name](first, *args)._node
        except ConditionError as e:
            self.fail(str(e), at)


def condition(what) -> Condition:
    """Read a condition: a text, a :class:`Condition` (returned as it is), or a mapping name → ``(low, high)``.

    The mapping means "every one of these ranges"; ``None`` leaves an end open.

        >>> condition("area > 200 and (circularity > 0.8 or 10 <= row <= 20)").names
        ['area', 'circularity', 'row']
        >>> str(condition({"area": (200, None)}))
        'area in [200, inf]'
    """
    if isinstance(what, Condition):
        return what
    if isinstance(what, str):
        if not what.strip():
            raise ConditionError("condition: the text is empty — write for example 'area > 200'")
        if len(what) > _MAX_TEXT:
            raise ConditionError("condition: the text has %d characters, at most %d are read" % (len(what), _MAX_TEXT))
        return Condition(_Parser(what).steps())
    if isinstance(what, Mapping) and what:
        nodes = []
        for k, v in what.items():
            if isinstance(v, str) or not isinstance(v, (tuple, list, np.ndarray)) or len(v) != 2:
                raise ConditionError("condition: the range of %r must be two numbers (low, high), got %r" % (k, v))
            nodes.append(_range_node(_name(k), v[0], v[1], False))
        return Condition(nodes[0] if len(nodes) == 1 else ("and", tuple(nodes)))
    raise ConditionError("condition: give a text such as 'area > 200', a Condition or a mapping "
                         "name -> (low, high), got %r" % (what,))


# --------------------------------------------------------------------------- #
# Names                                                                        #
# --------------------------------------------------------------------------- #
_read = condition                                      # select_rows has an argument of the same name


def _check_names(used, available):
    have = [n for n in available if isinstance(n, str)]
    lost = [n for n in used if n not in have]
    if not lost:
        return
    said = []
    low = {h.lower(): h for h in reversed(have)}
    for n in lost:
        close = [low[c] for c in difflib.get_close_matches(n.lower(), list(low), 3, 0.6)]
        said.append("%r%s" % (n, " (did you mean %s?)" % " / ".join(close) if close else ""))
    raise ConditionError("condition: unknown name %s. The names are: %s"
                         % (", ".join(said), ", ".join(have) if have else "none, the table is empty"))


def condition_names(what, available: Optional[Iterable[str]] = None) -> list[str]:
    """The names a condition uses, each once, in the order they appear: compute only these columns.

    With ``available`` (all names the caller can compute) a name that is not among them is refused here, before
    anything is computed, with the closest names.

        >>> condition_names("area > 200 and circularity > 0.8 or area < 5")
        ['area', 'circularity']
    """
    names = condition(what).names
    if available is not None:
        _check_names(names, available)
    return names


# --------------------------------------------------------------------------- #
# Answering                                                                    #
# --------------------------------------------------------------------------- #
def _short(v):
    """A number for a message: six digits when they are the whole number, otherwise ten."""
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    s = "%.6g" % v
    return s if float(s) == v else "%.10g" % v


def _time_texts(a):
    """Times of numpy as text, such as "2026-12-27 09:30:00" or with ".250" when they have a fraction; None for NaT."""
    out = []
    for v in np.datetime_as_string(a).tolist():
        day, _, clock = v.partition("T")
        clock, _, rest = (clock or "00:00:00").partition(".")
        out.append(None if v == "NaT" else "%s %s%s" % (day, clock, "." + rest if rest.strip("0") else ""))
    return out


def _whole_type(values):
    """int64 or uint64, whichever holds all these whole numbers; None when neither does."""
    lo, hi = int(min(values)), int(max(values))
    return np.int64 if -2 ** 63 <= lo and hi < 2 ** 63 else np.uint64 if lo >= 0 and hi < 2 ** 64 else None


def _whole_with_gaps(data, a):
    """Whether a list that NumPy made float64 holds whole numbers that float64 may have rounded."""
    big = np.abs(a) >= 2.0 ** 53
    return bool(big.any()) and (all(isinstance(v, (int, np.integer)) or v != v for v in data) or not all(map(_keeps, data)))


def _keeps(v):
    """Whether float64 holds the number *v* as it is."""
    try:
        return isinstance(v, (float, np.floating)) or float(v) == v
    except OverflowError:
        return False


def _exactly(v, *others):
    """*v* to be compared with *others*: Python numbers where float64 would round a whole number, else as it is."""
    if v.dtype.kind in "iu" and any(isinstance(w, float) or getattr(w, "dtype", v.dtype) != v.dtype for w in others) and _far_from_zero(v, 0):
        return v.astype(object)
    return v


class _Column:
    """One column: ``v`` the values (numbers or text), ``miss`` where there is none."""

    __slots__ = ("name", "v", "miss", "kind", "period", "eps")

    def __init__(self, name, data, period):
        self.name = name
        self.period = None
        mask = np.ma.getmaskarray(data) if isinstance(data, np.ma.MaskedArray) else None
        try:
            a = np.asarray(np.ma.getdata(data) if mask is not None else data)
        except ValueError:                             # rows of unequal length
            a = np.empty((0, 0))
        if a.ndim != 1:
            raise ConditionError("condition: column %r must be a list with one value per row" % name)
        gap = a.dtype.kind == "f" and not isinstance(data, np.ndarray) and _whole_with_gaps(data, a)
        if a.dtype.kind == "O" or gap or (a.dtype.kind in "US" and not isinstance(data, np.ndarray)):
            # a list that mixes text and numbers becomes text in NumPy: look at the elements themselves
            a = np.empty(len(data), object)
            a[:] = data if not isinstance(data, np.ma.MaskedArray) else np.ma.getdata(data)
            types = set(map(type, a[~mask] if mask is not None else a))
            none = np.not_equal(a, a).astype(bool) | np.equal(a, None).astype(bool)     # nan or None
            real = set(map(type, a[~none] if mask is None else a[~none & ~mask]))
            if real and all(issubclass(t, str) for t in real):
                fill, kind = "", str
            elif real and all(issubclass(t, (bool, np.bool_)) for t in real):
                fill, kind = False, bool
            elif real and all(issubclass(t, (int, np.integer)) and not issubclass(t, bool) for t in real) \
                    and _whole_type(a[~none] if mask is None else a[~none & ~mask]):
                # whole numbers with gaps stay whole: float64 cannot tell 2**53 from 2**53 + 1
                fill, kind = 0, _whole_type(a[~none] if mask is None else a[~none & ~mask])
            elif all(issubclass(t, (int, float, np.integer, np.floating, np.bool_)) for t in types - {type(None)}) \
                    and not all(map(_keeps, a[~none] if mask is None else a[~none & ~mask])):
                # beyond 64 bits, or large whole numbers among others: Python's own numbers, which compare exactly
                a = np.array([v.item() if isinstance(v, np.generic) else v for v in a], object)
                fill, kind = 0, object
            elif all(issubclass(t, (int, float, np.integer, np.floating, np.bool_)) for t in types - {type(None)}):
                fill, kind = math.nan, np.float64
            else:
                raise ConditionError("condition: column %r mixes text and numbers, or holds other objects" % name)
            mask = none if mask is None else mask | none
            a = np.where(mask, fill, a).astype(kind)
        if a.dtype.kind == "M":                        # a time is compared as text: "2026-12-27 09:30:00"
            none = np.isnat(a) if mask is None else mask | np.isnat(a)
            a, mask = np.array([v or "" for v in _time_texts(a)], dtype=str), none
        k = a.dtype.kind
        self.eps = float(np.finfo(a.dtype).eps) if k == "f" else 0.0
        if k not in "biufU" and not (k == "O" and kind is object):
            raise ConditionError("condition: column %r holds %s; numbers, yes/no or text can be compared"
                                 % (name, a.dtype))
        if k == "f":
            a = a.astype(np.float64, copy=False)
            nan = np.isnan(a)
            mask = nan if mask is None else mask | nan
        self.v = a
        self.miss = np.zeros(a.shape, bool) if mask is None else np.asarray(mask, bool)
        self.kind = {"b": "flag", "U": "text"}.get(k, "number")
        if period is not None:
            p = _number(period, "the period of %s" % name)
            if not (0 < p < math.inf) or self.kind != "number":
                raise ConditionError("condition: the period of %r must be a positive number, on a column of numbers"
                                     % name)
            self.period = p

    def numbers(self, what):
        if self.kind == "text":
            raise ConditionError("condition: %s needs numbers, but column %r holds text" % (what, self.name))
        return self.v.astype(np.float64, copy=False)

    def shown(self, i):
        if self.miss[i]:
            return "%s has no value" % self.name
        v = self.v[i]
        if self.kind == "text":
            return "%s = %r" % (self.name, str(v))
        if self.kind == "flag":
            return "%s = %s" % (self.name, "true" if v else "false")
        return "%s = %s" % (self.name, _short(v))


_OPS = {"<": np.less, "<=": np.less_equal, ">": np.greater, ">=": np.greater_equal,
        "==": np.equal, "!=": np.not_equal}
_T, _F, _U = 1, 0, -1                                  # true, false, cannot be told


def _far_from_zero(v, w):
    """Whether whole numbers reach the size from which float64 rounds them."""
    return abs(w) > 2 ** 53 or bool(v.size) and (int(v.max()) > 2 ** 53 or int(v.min()) < -2 ** 53)


def _allowed(value, tol):
    return abs(value) * tol[0] / 100.0 if tol[1] else tol[0]


def _group_medians(v, g, count):
    """The median of ``v`` in every group 0 .. count-1 (``g`` is the group of each value); nan for an empty group."""
    order = np.lexsort((v, g))
    s = v[order]
    size = np.bincount(g, minlength=count)
    first = np.cumsum(size) - size
    out = np.full(count, np.nan)
    has = size > 0
    lo, hi = s[(first + (size - 1) // 2)[has]], s[(first + size // 2)[has]]
    out[has] = lo + (hi - lo) / 2.0
    return out


class _Eval:
    """Answers of every node for every row (1, 0 or -1), and the words for one row."""

    def __init__(self, cols, n, numbers=None, each="row"):
        self.cols, self.n = cols, n
        self.numbers, self.each = numbers, each
        self.memo = {}
        self.notes = {}
        self.samples = {}
        self.spread = {}

    def tri(self, ok, miss):
        a = np.asarray(ok, bool).astype(np.int8)
        if miss.any():
            np.putmask(a, miss, _U)
        return a

    def run(self, node, alive):
        a = self._run(node, alive)
        self.memo[id(node)] = a
        return a

    def _run(self, node, alive):
        k = node[0]
        if k in ("and", "or"):
            parts = [self.run(c, alive) for c in node[1]]
            # in the order false < cannot be told < true (0, 1, 3) "and" is the smaller and "or" the larger answer; there and back by bits
            out, take = parts[0] * np.int8(3) & np.int8(3), np.minimum if k == "and" else np.maximum
            for p in parts[1:]:
                take(out, p * np.int8(3) & np.int8(3), out=out)
            out *= np.int8(3)
            out <<= np.int8(6)
            out >>= np.int8(6)
            return out
        if k == "not":
            p = self.run(node[1], alive)
            return np.where(p == _U, np.int8(_U), np.int8(1) - p)
        if k in ("like", "nearest"):
            return self.sample(node, alive)
        if k == "outlier":
            return self.outliers(node, alive)
        if k == "calc":
            with np.errstate(all="ignore"):
                a, b = self.calculate(node[1]), self.calculate(node[3])
                miss = np.isnan(a) | np.isnan(b)
                return self.tri(np.broadcast_to(_OPS[node[2]](a, b), (self.n,)), miss)
        c = self.cols[node[1]]
        if k == "flag":
            if c.kind != "flag":
                raise ConditionError("condition: %r alone is only possible for a yes/no column — compare it, "
                                     "for example %s" % (c.name, '%s == "..."' % c.name if c.kind == "text"
                                                         else "%s > 0" % c.name))
            return self.tri(c.v, c.miss)
        if k == "cmp":
            return self.compare(c, node[2], node[3])
        if k == "in":
            v = c.numbers("a range") if c.kind != "number" else c.v
            lo, hi, out = node[2:]
            if c.period is None or math.isinf(lo) or math.isinf(hi):
                if lo > hi:                            # (with a period only when an end is open)
                    raise ConditionError("condition: the range of %s is upside down: %s is larger than %s"
                                         % (c.name, _num_text(lo), _num_text(hi)))
                v = _exactly(v, lo, hi)
                ok = (v >= lo) & (v <= hi)
            elif lo - hi >= c.period:
                raise ConditionError("condition: the range of %s goes back by more than its period %s: [%s, %s]"
                                     % (c.name, _num_text(c.period), _num_text(lo), _num_text(hi)))
            else:
                v = v.astype(np.float64)
                with np.errstate(invalid="ignore"):
                    ok = (v == lo) | (v == hi) | (np.mod(v - lo, c.period) <= np.mod(hi - lo, c.period))
                ok = (ok | (hi - lo >= c.period)) & ~np.isinf(v)
            return self.tri(ok != out, c.miss)
        if k == "near":
            tol = _allowed(node[2], node[3])
            return self.tri(self.gap(c, c.numbers("near"), node[2]) <= tol, c.miss)
        return self.rank(node, c, alive)

    def calculate(self, v):
        """The numbers of a calculation, one per row or one for all; nan where a value is missing."""
        if v[0] == "num":
            return np.float64(v[1])
        if v[0] == "name":
            c = self.cols[v[1]]
            return np.where(c.miss, np.nan, c.numbers("a calculation")) if c.miss.any() else c.numbers("a calculation")
        parts = [self.calculate(p) for p in v[1:]]
        return {"+": np.add, "-": np.subtract, "*": np.multiply, "/": np.divide, "neg": np.negative, "abs": np.abs}[v[0]](*parts)

    def compare(self, c, op, right):
        if right[0] == "name":
            d = self.cols[right[1]]
            if (c.kind == "text") != (d.kind == "text"):
                raise ConditionError("condition: %s holds %s and %s holds %s — they cannot be compared"
                                     % (c.name, c.kind, d.name, d.kind))
            if c.kind == "text" and op not in ("==", "!="):
                raise ConditionError("condition: %s and %s hold text, compare them with == or !=" % (c.name, d.name))
            return self.tri(_OPS[op](_exactly(c.v, d.v), _exactly(d.v, c.v)), c.miss | d.miss)
        if (right[0] == "text") != (c.kind == "text"):
            raise ConditionError("condition: column %r holds %s, it cannot be compared with %s"
                                 % (c.name, c.kind, _value_text(right)))
        if c.kind == "flag" and not isinstance(right[1], bool) and right[1] not in (0, 1):
            raise ConditionError("condition: column %r holds yes/no, compare it with true or false" % c.name)
        v = c.v.astype(np.int64) if c.kind == "flag" else c.v
        w = int(right[1]) if isinstance(right[1], bool) else right[1]
        if isinstance(w, int) and v.dtype.kind in "iu":
            info = np.iinfo(v.dtype)                   # NumPy 1.x cannot compare with an int that does not fit
            if not info.min <= w <= info.max:
                return self.tri(np.full(self.n, bool(_OPS[op](0, 1 if w > 0 else -1))), c.miss)
            w = v.dtype.type(w)
        return self.tri(_OPS[op](_exactly(v, w), w), c.miss)

    @staticmethod
    def gap(c, v, w):
        with np.errstate(invalid="ignore"):
            if c.kind == "number" and c.v.dtype.kind in "iu" and isinstance(w, int) and _far_from_zero(c.v, w):
                d = np.array([abs(int(x) - w) for x in c.v.tolist()], np.float64)     # the difference first, then float64
            elif c.v.dtype.kind == "O":
                d = np.array([abs(x - w) for x in c.v.tolist()], np.float64)
            else:
                d = np.abs(v - w)
            if c.period is not None:
                d = np.mod(d, c.period)
                d = np.minimum(d, c.period - d)
        return np.where(np.isnan(d), np.inf, d)

    def take(self, node, key, miss, alive, n, first=None):
        """The n rows with the smallest key among the alive ones; equal keys: row *first*, then the lower row number."""
        rows = np.flatnonzero(alive & ~miss)
        if first is not None and alive[first] and not miss[first]:
            rows = np.append(first, rows[rows != first])
        order = rows[np.argsort(key[rows], kind="stable")]
        place = np.zeros(self.n, np.int64)
        place[order] = np.arange(1, order.size + 1)
        self.notes[id(node)] = (place, order.size)
        return self.tri((place > 0) & (place <= n), miss)

    def rank(self, node, c, alive):
        if c.kind == "text":
            c.numbers(node[0])
        v = c.v.astype(np.int64) if c.kind == "flag" else c.v
        if node[0] == "top":                           # the bits turned round reverse every integer exactly
            v = -v if v.dtype.kind in "fO" else ~v
        return self.take(node, v, c.miss, alive, node[2])

    def sample(self, node, alive):
        kind, (how, s), arg, names = node
        said = s
        if how == "row" and self.numbers is not None:
            found = np.flatnonzero(self.numbers == s)
            if not found.size:
                raise ConditionError("condition: %s names %s %d, which is not there" % (kind, self.each, s))
            s = int(found[0])
        if how == "row" and s >= self.n:
            raise ConditionError("condition: %s names row %d, but the table has %d rows (0 to %d)"
                                 % (kind, s, self.n, self.n - 1))
        ok = np.ones(self.n, bool)
        miss = np.zeros(self.n, bool)
        total = np.zeros(self.n)
        values = self.samples[id(node)] = {}
        given = dict(s) if how == "values" else {}
        for n in names:
            c = self.cols[n]
            v = c.numbers(kind)
            if how == "row":
                if c.miss[s] or np.isinf(v[s]):
                    raise ConditionError("condition: the sample %s %d has no finite value for %s" % (self.each, said, n))
                w = c.v[s] if c.v.dtype.kind == "O" else int(c.v[s]) if c.kind == "number" and c.v.dtype.kind in "iu" and _far_from_zero(c.v, 0) else float(v[s])
            else:
                w = given[n]
            values[n] = w
            miss |= c.miss
            d = self.gap(c, v, w)
            if kind == "like":
                if arg[1] and w == 0:
                    raise ConditionError("condition: the sample value of %s is 0 and a share of 0 is 0 — "
                                         "give the tolerance as a number" % n)
                ok &= c.miss | (d <= _allowed(w, arg))
            else:
                f = v[alive & ~c.miss & np.isfinite(v)]
                sd = 0.0
                if f.size:
                    # the mean of the differences to the sample is taken off, so a circular column works too
                    e = f - w
                    if c.period is not None:
                        e = np.mod(e + c.period / 2.0, c.period) - c.period / 2.0
                    sd = float(np.std(e))
                with np.errstate(over="ignore"):
                    total += (d / sd) ** 2 if sd > 0 else np.where(d > 0, np.inf, 0.0)
        if kind == "like":
            return self.tri(ok, miss & ok)             # a known value too far away decides, whatever is missing
        return self.take(node, total, miss, alive, arg, s if how == "row" else None)

    def outliers(self, node, alive):
        _, name, k, side, by = node
        c = self.cols[name]
        v = c.numbers("outlier")
        if c.period is not None:
            raise ConditionError("condition: outlier cannot judge %r, which is circular: the median of a circular "
                                 "value is not defined" % name)
        miss = c.miss
        if by is None:
            labels, g = np.array([""]), np.zeros(self.n, np.int64)
        else:
            miss = miss | self.cols[by].miss
            labels, g = np.unique(self.cols[by].v, return_inverse=True)
            g = g.reshape(-1)
        base = np.flatnonzero(alive & ~miss & np.isfinite(v))
        size = np.bincount(g[base], minlength=labels.size)
        med = _group_medians(v[base], g[base], labels.size)
        mad = _group_medians(np.abs(v[base] - med[g[base]]), g[base], labels.size)
        few = size < OUTLIER_MIN_ROWS
        # equal values that differ by the rounding of their own type count as equal
        flat = ~few & (np.nan_to_num(mad) <= 4.0 * c.eps * np.abs(np.nan_to_num(med)))
        judged = ~few & ~flat
        with np.errstate(invalid="ignore"):
            d = v - med[g]
            far = {"both": np.abs(d), "high": d, "low": -d}[side] > k * mad[g]
        a = self.tri(far & judged[g], miss)
        used = alive & ~miss
        there = np.bincount(g[used], minlength=labels.size) > 0        # groups that still have rows in this step
        self.spread[id(node)] = {
            "group": labels[there] if by is not None else None, "rows": size[there], "median": med[there],
            "mad": mad[there], "outliers": np.bincount(g[used & (a == _T)], minlength=labels.size)[there],
            "judged": judged[there], "few": few[there], "share": float(np.mean(a[used] == _T)) if used.any() else 0.0,
            "_all": (med, mad, g, judged)}
        return a

    def outlier_notes(self, node):
        """What could not be judged, in words."""
        s, name, by = self.spread[id(node)], node[1], node[4]
        out = []
        for mask, why in ((~s["judged"] & ~s["few"], "nearly all values of %s are equal (MAD 0)" % name),
                          (s["few"], "fewer than %d rows have a value of %s" % (OUTLIER_MIN_ROWS, name))):
            hit = np.flatnonzero(mask)
            if hit.size:
                where = ""
                if by is not None:
                    where = " in %d of %d groups of %s (%s%s)" % (
                        hit.size, mask.size, by, ", ".join(str(x) for x in s["group"][hit[:5]].tolist()),
                        ", ..." if hit.size > 5 else "")
                out.append("%s: not judged%s, no row there counts as an outlier: %s" % (_text(node, 0), where, why))
        return out

    def leaves(self, node):
        if node[0] in ("and", "or"):
            return [x for c in node[1] for x in self.leaves(c)]
        return self.leaves(node[1]) if node[0] == "not" else [node]

    # ---- words ---- #
    def why(self, node, i, want):
        """Why ``node`` does not have the answer ``want`` in row ``i``, as a list of clauses."""
        k = node[0]
        if k == "not":
            return self.why(node[1], i, not want)
        if k in ("and", "or"):
            guilty = [c for c in node[1] if self.memo[id(c)][i] != int(want)]
            if (k == "and") == want:                   # one failing part is enough: name every one that fails
                return [w for c in guilty for w in self.why(c, i, want)]
            said = [" and ".join(self.why(c, i, want)) for c in guilty]
            return ["none of the alternatives holds: " + " / ".join(said) if want
                    else "all of these hold: " + " / ".join(said)]
        asked = _text(node, 0) if want else "not " + _text(node, 3)
        names = list(dict.fromkeys(self._names(node)))
        said = ", ".join(self.cols[n].shown(i) for n in names)
        if id(node) in self.samples:
            said += "; the sample has " + ", ".join("%s = %s" % (n, _short(w))
                                                    for n, w in self.samples[id(node)].items())
        if id(node) in self.spread and self.memo[id(node)][i] != _U:
            med, mad, g, judged = self.spread[id(node)]["_all"]
            v = float(self.cols[node[1]].numbers("outlier")[i])
            j = g[i]
            said += (", %s MAD from the median %s" % (_short(float("%.3g" % (abs(v - med[j]) / mad[j]))),
                                                      _short(float("%.6g" % med[j]))) if judged[j] else ", not judged")
        if id(node) in self.notes and self.memo[id(node)][i] != _U:
            place, of = self.notes[id(node)]
            said += (", place %d of %d" % (place[i], of) if place[i] else ", not ranked")
        return ["%s (asked: %s)" % (said, asked)]

    @staticmethod
    def _names(node):
        out = []
        _collect(node, out)
        return out


class Selection:
    """What :func:`select_rows` found.

    ``kept`` / ``dropped`` / ``missing`` are row numbers of the input, ascending (``int64``); ``missing`` are the rows
    whose answer hung on a missing value. ``keep`` is the same as one yes/no per row, ready to index an array.
    ``count`` is the number of rows, ``names`` the columns used, ``condition`` the condition as it was understood.
    ``checks`` holds the answers of every single comparison, :meth:`reasons` puts them into words. ``dropped_share`` is
    the share of the rows that went (0 to 1). ``notes`` says what could not be judged; it is empty when all was.
    """

    __slots__ = ("keep", "missing", "names", "condition", "notes", "_steps", "_left")

    def __init__(self, keep, missing, cond, steps, left):
        self.keep = keep
        self.missing = np.flatnonzero(missing).astype(np.int64)
        self.names = cond.names
        self.condition = str(cond)
        self._steps = steps                            # (node, its answers) per step
        self._left = left                              # the step in which a row went, 0 = kept
        self.notes = [t for node, ev in steps for leaf in ev.leaves(node) if leaf[0] == "outlier"
                      for t in ev.outlier_notes(leaf)]

    @property
    def kept(self) -> np.ndarray:
        return np.flatnonzero(self.keep).astype(np.int64)

    @property
    def dropped(self) -> np.ndarray:
        return np.flatnonzero(~self.keep).astype(np.int64)

    @property
    def count(self) -> int:
        return int(self.keep.size)

    @property
    def dropped_share(self) -> float:
        return 1.0 - len(self) / self.count if self.count else 0.0

    @property
    def checks(self) -> list[dict]:
        """One entry per comparison: ``condition`` (its text), ``step`` (1 unless the condition has a ``then``) and
        ``answer``, an ``int8`` per row: 1 true, 0 false, -1 not to be told because a value is missing.

        An ``outlier`` has more: ``share``, the outliers among the rows it was asked of, and ``groups`` with one entry
        per group (one in all without a group column) in ``group``, ``rows``, ``median``, ``mad``, ``outliers`` and
        ``judged``."""
        out = []
        for k, (node, ev) in enumerate(self._steps, 1):
            for leaf in ev.leaves(node):
                one = {"step": k, "condition": _text(leaf, 0), "answer": ev.memo[id(leaf)]}
                if leaf[0] == "outlier":
                    s = ev.spread[id(leaf)]
                    one["share"] = s["share"]
                    one["groups"] = {n: s[n] for n in ("group", "rows", "median", "mad", "outliers", "judged")}
                out.append(one)
        return out

    def reasons(self, rows: Optional[Iterable[int]] = None) -> list[str]:
        """One text per row in ``rows`` (row numbers of the input; without it, all of ``dropped``). A kept row gives
        an empty text."""
        out = []
        for i in (self.dropped if rows is None else np.atleast_1d(np.asarray(rows, np.int64))).tolist():
            if not 0 <= i < self.count:
                raise ConditionError("Selection.reasons: there is no row %d, the table has %d rows" % (i, self.count))
            k = int(self._left[i])
            if k:
                node, ev = self._steps[k - 1]
                out.append(("step %d: " % k if len(self._steps) > 1 else "") + "; ".join(ev.why(node, i, True)))
            else:
                out.append("")
        return out

    def to_dict(self, max_reasons: int = 1000) -> dict:
        """The same as plain arrays, lists and texts: what ``fullseye.ledger.select_rows`` returns.

        ``reasons`` holds the texts of the first ``max_reasons`` entries of ``dropped``."""
        checks = []
        for c in self.checks:
            c = dict(c)
            if "groups" in c:
                c["groups"] = {k: v for k, v in c["groups"].items() if v is not None}
            checks.append(c)
        return {"kept": self.kept, "dropped": self.dropped, "undecided": self.missing, "count": self.count,
                "dropped_share": self.dropped_share, "names": list(self.names), "condition": self.condition,
                "reasons": self.reasons(self.dropped[:max_reasons]), "notes": list(self.notes), "checks": checks}

    def __len__(self):
        return int(np.count_nonzero(self.keep))

    def __repr__(self):
        return "<Selection: %d of %d rows kept by %r, %d with a missing value%s>" % (
            len(self), self.count, self.condition, self.missing.size, ", see notes" if self.notes else "")


def select_rows(table: Mapping[str, Sequence], condition: Any, *, missing: str = "drop",
                periods: Optional[Mapping[str, float]] = None) -> Selection:
    """Which rows of a table satisfy a condition, and why the others do not.

    Parameters
    ----------
    table : mapping
        Feature name → one value per row (a list or a 1-D array of numbers, yes/no or text). Only the columns that
        the condition names are read; all of those must have the same length.
    condition : str, Condition or mapping
        For example ``"area > 200 and circularity > 0.8"``; the whole language is described at the top of this
        module. A mapping name → ``(low, high)`` asks for every one of the ranges. An unknown name is refused
        with the closest names.
    missing : str
        A row whose answer hangs on a missing value (``nan``, ``None``, masked): ``"drop"`` (default) drops it,
        ``"keep"`` keeps it, ``"error"`` refuses the call. In every case ``missing`` of the result lists it.
    periods : mapping, optional
        Name → period of a circular value, e.g. ``{"angle": 180}``. Ranges, ``near``, ``like`` and ``nearest`` then
        go round: ``angle in [170, 10]`` is the 20 degrees around 0. ``<`` and ``>`` stay plain comparisons.

    Returns
    -------
    Selection
        ``kept``, ``dropped`` and ``missing`` (row numbers of the input), ``keep`` (yes/no per row), ``checks`` (the
        answers per comparison), ``dropped_share``, ``notes`` (what could not be judged) and ``reasons()`` (texts,
        made when asked for). Through ``fullseye.ledger.select_rows``: the plain dict of :meth:`Selection.to_dict`
        (there the undecided rows are under ``undecided``).

    Examples
    --------
        >>> t = {"area": [120, 300, 250, 900], "circularity": [0.9, 0.85, 0.4, None]}
        >>> r = select_rows(t, "area > 200 and circularity > 0.8")
        >>> r.kept.tolist(), r.dropped.tolist(), r.missing.tolist()
        ([1], [0, 2, 3], [3])
        >>> r.reasons()[1]
        'circularity = 0.4 (asked: circularity > 0.8)'
    """
    return _select(table, condition, missing, periods)


def _select(table, condition, missing="drop", periods=None, numbers=None, each="row") -> Selection:
    """:func:`select_rows` for rows that have numbers of their own: ``like(41, ...)`` and ``nearest(41, ...)`` then mean the row with
    ``numbers == 41``, and every sentence says 41 and not the row.  *each*: what a row is called, for example "region"."""
    cond = _read(condition)
    if missing not in MISSING_RULES:
        raise ConditionError("select_rows: missing must be one of %s, got %r" % (", ".join(MISSING_RULES), missing))
    if not isinstance(table, Mapping):
        raise ConditionError("select_rows: the table must be a mapping name -> values, got %s" % type(table).__name__)
    names = cond.names
    _check_names(names, table.keys())
    periods = dict(periods or {})
    cols = {n: _Column(n, table[n], periods.get(n)) for n in names}
    sizes = {n: c.v.size for n, c in cols.items()}
    n = sizes[names[0]]
    if len(set(sizes.values())) != 1:
        raise ConditionError("select_rows: the columns have different lengths: %s"
                             % ", ".join("%s %d" % s for s in sizes.items()))
    alive = np.ones(n, bool)
    unknown = np.zeros(n, bool)
    left = np.zeros(n, np.int16)
    done = []
    for k, node in enumerate(cond._node[1] if cond._node[0] == "then" else (cond._node,), 1):
        ev = _Eval(cols, n, numbers, each)
        a = ev.run(node, alive)
        open_ = a < 0
        open_ &= alive
        if missing == "error" and open_.any():
            i = int(np.flatnonzero(open_)[0])
            raise ConditionError("select_rows: %d %ss have no value where the condition needs one; %s %d: %s"
                                 % (int(open_.sum()), each, each, i if numbers is None else numbers[i], "; ".join(ev.why(node, i, True))))
        unknown |= open_
        stay = a > 0
        if missing == "keep":
            stay |= open_
        stay &= alive
        left += (alive ^ stay) * np.int16(k)
        alive = stay
        done.append((node, ev))
    return Selection(alive, unknown, cond, done, left)
