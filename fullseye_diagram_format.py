# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The drawing object: shapes, lines and texts with an identifier each, as dataclasses, JSON and SVG. Standard library only.

A program that draws a diagram (flow chart, sequence, states, timing, blocks) decides where everything goes and returns a
:class:`Drawing`. A window, a file or another program can then show it, search it, step through it and write it without knowing
what kind of diagram it is. ``docs/DRAWING_FORMAT.md`` describes the JSON; :func:`check` is the referee for both ways in.

>>> d = Drawing(kind="block", elements=[Shape("a", 0, 0, 80, 40), Text("a.t", 40, 20, "camera", of="a")])
>>> Drawing.from_json(d.to_json()) == d
True
"""
from __future__ import annotations

import dataclasses
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field

FORMAT = "fullseye-diagram"
VERSION = 1
KINDS = ("flow", "sequence", "state", "timing", "block", "other")
FORMS = ("rect", "round", "pill", "ellipse", "diamond", "hexagon", "cylinder", "polygon")
ENDS = ("none", "arrow", "open", "triangle", "dot", "circle", "cross")
CURVES = ("straight", "smooth")
DASHES = ("solid", "dash", "dot")
ANCHORS = ("start", "middle", "end")
ROLES = ("node", "group", "accent", "ok", "warn", "error", "note", "muted", "plain")
MAX_ELEMENTS = 50_000
MAX_NUMBER = 1e7
MAX_TEXT = 4000
MAX_IMAGE = 32 << 20                                             # characters of one picture

#: What a role looks like: (fill, line, text). "ground" is the paper; the marks are those of the window.
LOOKS = {
    "dark": {"ground": "#1d2126", "node": ("#2b333d", "#8fa3b8", "#e4e7eb"), "group": ("#23282f", "#566270", "#b4bcc7"),
             "accent": ("#1d4058", "#56b6e8", "#e4f3fc"), "ok": ("#1f4433", "#4cc38a", "#e2f6eb"), "warn": ("#4a3a17", "#e8b04a", "#fbeed2"),
             "error": ("#532528", "#f0646a", "#fde3e4"), "note": ("#3b3a2b", "#a39f6d", "#efecd2"), "muted": ("#262b31", "#66707c", "#9aa2ad"),
             "plain": ("none", "#b9c2cd", "#e4e7eb"),
             "select": "#56b6e8", "highlight": "#e8b04a", "found": "#c792ea", "step": "#4cc38a", "cursor": "#ff8a70", "cursor2": "#7fd6c2"},
    "light": {"ground": "#ffffff", "node": ("#eef2f7", "#4d6379", "#15191e"), "group": ("#f7f8fa", "#a2acb8", "#4a525d"),
              "accent": ("#dcecfb", "#0a5bb5", "#0b2f57"), "ok": ("#dff3e5", "#1a7a3c", "#0f3d1f"), "warn": ("#fbeccb", "#8a5a00", "#4a3000"),
              "error": ("#fbe0de", "#b3261e", "#5c120d"), "note": ("#fdf8d8", "#8b8347", "#3c381b"), "muted": ("#f0f1f3", "#8c949e", "#5d656f"),
              "plain": ("none", "#3d4854", "#15191e"),
              "select": "#0a5bb5", "highlight": "#b86e00", "found": "#8a3fb0", "step": "#1a7a3c", "cursor": "#c03a1c", "cursor2": "#00796b"},
}


class DrawingError(ValueError):
    """The drawing breaks a rule of the format. The text names the element, the field, what was expected and what came."""


@dataclass(slots=True)
class Shape:
    """A closed outline in the box *x, y, w, h* (a polygon: its *points*)."""
    id: str
    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0
    form: str = "rect"
    points: list = field(default_factory=list)                   # [[x, y], ...], only for the form polygon
    role: str = "node"
    fill: str = ""                                               # "#rrggbb" or "none"; "" = as the role says
    stroke: str = ""
    width: float = 1.5
    dash: str = "solid"
    of: str = ""                                                 # the element that this one is a part of
    alpha: float = 1.0                                           # how much of the fill covers what is below it, 0 ... 1
    image: str = ""                                              # a picture in the box of a rect: a PNG file as base64 text
    extra: dict = field(default_factory=dict)                    # fields of your own, x-...: kept as they are


@dataclass(slots=True)
class Line:
    """A line through *points*; *source* and *target* are the elements that it connects."""
    id: str
    points: list = field(default_factory=list)
    source: str = ""
    target: str = ""
    head: str = "none"                                           # sign at the last point
    tail: str = "none"                                           # sign at the first point
    curve: str = "straight"
    role: str = "plain"
    stroke: str = ""
    width: float = 1.5
    dash: str = "solid"
    of: str = ""
    alpha: float = 1.0
    extra: dict = field(default_factory=dict)                    # fields of your own, x-...: kept as they are


@dataclass(slots=True)
class Text:
    """Text whose middle (in height) is at *y*; *anchor* says which part of it is at *x*. A line break is ``\\n``."""
    id: str
    x: float = 0.0
    y: float = 0.0
    text: str = ""
    size: float = 14.0
    anchor: str = "middle"
    bold: bool = False
    mono: bool = False
    role: str = "node"
    color: str = ""
    width: float = 0.0                                           # the most that it may take; a longer text gets smaller. 0 = no limit
    back: bool = False                                           # with the colour of the paper behind it (a word on a line)
    of: str = ""
    turn: bool = False                                           # read upwards, as beside an upright axis
    extra: dict = field(default_factory=dict)                    # fields of your own, x-...: kept as they are


@dataclass(slots=True)
class Step:
    """One step of a sequence or a state chart: the elements that belong to it, and one line about it."""
    ids: list
    text: str = ""
    extra: dict = field(default_factory=dict)                    # fields of your own, x-...: kept as they are


@dataclass(slots=True)
class Axis:
    """Time runs from *t0* at *x0* to *t1* at *x1*; the cursor is drawn from *y0* to *y1*."""
    t0: float
    t1: float
    x0: float
    x1: float
    y0: float
    y1: float
    unit: str = ""
    extra: dict = field(default_factory=dict)                    # fields of your own, x-...: kept as they are


@dataclass(slots=True)
class Signal:
    """What a signal of a timing chart is worth: ``levels[i]`` from ``times[i]`` on. ``None`` = not known."""
    id: str                                                      # the element that draws it
    name: str = ""
    times: list = field(default_factory=list)
    levels: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)                    # fields of your own, x-...: kept as they are


TYPES = {"shape": Shape, "line": Line, "text": Text}
_NAMES = {Shape: "shape", Line: "line", Text: "text"}


@dataclass
class Drawing:
    """The whole diagram. *elements* are drawn in their order, the first one at the bottom."""
    kind: str = "other"
    title: str = ""
    elements: list = field(default_factory=list)
    steps: list = field(default_factory=list)
    axis: Axis | None = None
    signals: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)                    # fields of your own, x-...: kept as they are

    # -- JSON ------------------------------------------------------------------------- #
    def to_dict(self):
        """Plain dict; fields with their usual value are left out."""
        out = {"format": FORMAT, "version": VERSION, "kind": self.kind}
        if self.title:
            out["title"] = self.title
        out["elements"] = [{"type": _NAMES[type(e)], **_plain(e)} for e in self.elements]
        if self.steps:
            out["steps"] = [_plain(s) for s in self.steps]
        if self.axis is not None:
            out["axis"] = _plain(self.axis)
        if self.signals:
            out["signals"] = [_plain(s) for s in self.signals]
        return {**out, **self.extra}

    def to_json(self, indent=None):
        check(self)
        try:                                                     # check has seen all numbers; NaN in a field of your own stays, as it was read
            return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent, separators=None if indent else (",", ":"))
        except (TypeError, ValueError, RecursionError) as exc:
            raise DrawingError("a field of your own (x-...) cannot be written as JSON: %s" % exc) from None

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise DrawingError("a drawing is a JSON object with \"format\": \"%s\", not %s" % (FORMAT, _called(data)))
        if data.get("format") != FORMAT:
            raise DrawingError("this is no drawing: \"format\" must be \"%s\", got %s" % (FORMAT, _called(data.get("format"))))
        if data.get("version") != VERSION:
            raise DrawingError("this program reads version %d of the drawing format, got %s" % (VERSION, _called(data.get("version"))))
        _known(data, ("format", "version", "kind", "title", "elements", "steps", "axis", "signals"), "the drawing")
        elements = []
        for i, one in enumerate(_list(data.get("elements", []), "elements")):
            sort = one.get("type") if isinstance(one, dict) else None
            if not isinstance(sort, str) or sort not in TYPES:
                raise DrawingError("element %d: \"type\" must be shape, line or text, got %s" % (i + 1, _called(sort if isinstance(one, dict) else one)))
            elements.append(_make(TYPES[sort], one, "element %d" % (i + 1), ("type",)))
        axis = data.get("axis")
        return check(cls(kind=data.get("kind", "other"), title=data.get("title", ""), elements=elements,
                         steps=[_make(Step, s, "step %d" % (i + 1)) for i, s in enumerate(_list(data.get("steps", []), "steps"))],
                         axis=None if axis is None else _make(Axis, axis, "axis"),
                         signals=[_make(Signal, s, "signal %d" % (i + 1)) for i, s in enumerate(_list(data.get("signals", []), "signals"))],
                         extra=_own(data)))

    @classmethod
    def from_json(cls, text):
        if isinstance(text, (bytes, bytearray, memoryview)):
            try:
                text = bytes(text).decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise DrawingError("the drawing is not UTF-8 text (byte %d)" % exc.start) from None
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise DrawingError("the drawing is no valid JSON: line %d, column %d: %s" % (exc.lineno, exc.colno, exc.msg)) from None
        except RecursionError:
            raise DrawingError("the drawing is no valid JSON: it is nested too deeply") from None
        return cls.from_dict(data)

    def to_svg(self, theme="light", look=None):
        """The drawing as SVG text. *look*: see :func:`svg`."""
        return svg(self, theme, look)


# --------------------------------------------------------------------------- #
# checking
# --------------------------------------------------------------------------- #
def _called(value):
    text = "nothing" if value is None else json.dumps(value, ensure_ascii=False, default=repr) if isinstance(value, (str, int, float)) else "a " + type(value).__name__
    return text if len(text) <= 60 else text[:57] + "..."


_FIELDS = {}
for _cls in (Shape, Line, Text, Step, Axis, Signal):
    _FIELDS[_cls] = {f.name: (f.default if f.default is not dataclasses.MISSING else [] if f.default_factory is list else dataclasses.MISSING)
                     for f in dataclasses.fields(_cls) if f.name != "extra"}
_NEEDED = {c: [n for n, d in fields.items() if d is dataclasses.MISSING] for c, fields in _FIELDS.items()}


def _plain(thing):
    out = {}
    for name, usual in _FIELDS[type(thing)].items():
        value = getattr(thing, name)
        if usual is dataclasses.MISSING or value != usual:
            out[name] = value
    if thing.extra:
        out.update(thing.extra)
    return out


def _own(data):
    """The fields that a program has added for itself."""
    return {k: v for k, v in data.items() if str(k).startswith("x-")}


def _known(data, names, where):
    for key in data:
        if key not in names and not str(key).startswith("x-"):
            raise DrawingError("%s: unknown field %s; known are %s (a field of your own begins with x-)" % (where, _called(key), ", ".join(names)))


def _list(value, what):
    if not isinstance(value, (list, tuple)):
        raise DrawingError("%s must be a list, got %s" % (what, _called(value)))
    return value


def _make(cls, data, where, more=()):
    if not isinstance(data, dict):
        raise DrawingError("%s must be an object, got %s" % (where, _called(data)))
    fields = _FIELDS[cls]
    given = {k: v for k, v in data.items() if k in fields}
    if len(given) + len(more) != len(data):
        _known(data, (*more, *fields), where)
        given["extra"] = _own(data)
    for name in _NEEDED[cls]:
        if name not in given:
            raise DrawingError("%s: the field \"%s\" is missing" % (where, name))
    return cls(**given)


def _number(value, where, name, least=-MAX_NUMBER):
    if type(value) is float and least <= value <= MAX_NUMBER:
        return value
    try:
        number = float(value) if not isinstance(value, (str, bool)) else math.nan
    except (TypeError, ValueError, OverflowError):
        number = math.nan
    if not least <= number <= MAX_NUMBER:                        # false for NaN, too
        raise DrawingError("%s: %s must be a number from %g to %g, got %s" % (where, name, least, MAX_NUMBER, _called(value)))
    return number


def _extra(thing, where):
    if thing.extra and not (isinstance(thing.extra, dict) and all(isinstance(k, str) and k.startswith("x-") for k in thing.extra)):
        raise DrawingError("%s: extra must be a dict whose names begin with x-, got %s" % (where, _called(thing.extra if not isinstance(thing.extra, dict) else next(
            k for k in thing.extra if not (isinstance(k, str) and k.startswith("x-"))))))


def _choice(value, allowed, where, name):
    if value not in allowed:
        raise DrawingError("%s: %s must be one of %s, got %s" % (where, name, ", ".join(allowed), _called(value)))


def _string(value, where, name, most=MAX_TEXT):
    if not isinstance(value, str) or len(value) > most:
        raise DrawingError("%s: %s must be text of at most %d characters, got %s" % (where, name, most, _called(value)))


_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")


def _color(value, where, name):
    if value and value != "none" and not (isinstance(value, str) and _COLOR.match(value)):
        raise DrawingError("%s: %s must be \"#rrggbb\" or \"none\", got %s" % (where, name, _called(value)))


def _points(value, where, least):
    points = _list(value, where + ": points")
    done = []
    for point in points:
        if type(point) is list and len(point) == 2:              # the usual case, without a call: a large drawing has many points
            x, y = point
            if (type(x) is float or type(x) is int) and (type(y) is float or type(y) is int) and -MAX_NUMBER <= x <= MAX_NUMBER and -MAX_NUMBER <= y <= MAX_NUMBER:
                done.append([float(x), float(y)])
                continue
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise DrawingError("%s: a point is [x, y], got %s" % (where, _called(point)))
        done.append([_number(point[0], where, "x of a point"), _number(point[1], where, "y of a point")])
    if len(done) < least:
        raise DrawingError("%s: at least %d points are needed, got %d" % (where, least, len(done)))
    return done


def check(drawing):
    """The same drawing with all numbers as float, or :class:`DrawingError` with one sentence."""
    if not isinstance(drawing, Drawing):
        raise DrawingError("a Drawing is expected, got %s" % _called(drawing))
    _choice(drawing.kind, KINDS, "the drawing", "kind")
    _string(drawing.title, "the drawing", "title", 300)
    _extra(drawing, "the drawing")
    if len(_list(drawing.elements, "elements")) > MAX_ELEMENTS:
        raise DrawingError("%d elements are too many for one drawing (at most %d): draw a part of it" % (len(drawing.elements), MAX_ELEMENTS))
    ids = {}
    for i, e in enumerate(drawing.elements):
        cls = type(e)
        if cls not in _NAMES:
            raise DrawingError("element %d must be a Shape, Line or Text, got %s" % (i + 1, _called(e)))
        if not isinstance(e.id, str) or not e.id.strip() or len(e.id) > 200:
            raise DrawingError("element %d: id must be text of 1 to 200 characters, got %s" % (i + 1, _called(e.id)))
        where = "element %d (%s)" % (i + 1, e.id)
        if e.id in ids:
            raise DrawingError("%s: the id is used twice; each element needs one of its own" % where)
        ids[e.id] = e
        _choice(e.role, ROLES, where, "role")
        if e.extra:
            _extra(e, where)
        if cls is Text:
            e.x, e.y = _number(e.x, where, "x"), _number(e.y, where, "y")
            e.size, e.width = _number(e.size, where, "size", 0.1), _number(e.width, where, "width", 0)
            _string(e.text, where, "text")
            _choice(e.anchor, ANCHORS, where, "anchor")
            _color(e.color, where, "color")
            e.bold, e.mono, e.back, e.turn = e.bold is True, e.mono is True, e.back is True, e.turn is True
            continue
        e.width, e.alpha = _number(e.width, where, "width", 0), _number(e.alpha, where, "alpha", 0)
        if e.alpha > 1:
            raise DrawingError("%s: alpha must be from 0 to 1, got %g" % (where, e.alpha))
        _choice(e.dash, DASHES, where, "dash")
        _color(e.stroke, where, "stroke")
        if cls is Shape:
            _choice(e.form, FORMS, where, "form")
            _color(e.fill, where, "fill")
            if e.form == "polygon":
                e.points = _points(e.points, where, 3)
                xs, ys = [p[0] for p in e.points], [p[1] for p in e.points]
                e.x, e.y, e.w, e.h = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
            else:
                e.x, e.y = _number(e.x, where, "x"), _number(e.y, where, "y")
                e.w, e.h = _number(e.w, where, "w", 0), _number(e.h, where, "h", 0)
                if e.points:
                    raise DrawingError("%s: points belong to the form polygon only" % where)
            if e.image != "":
                if e.form != "rect" or not isinstance(e.image, str) or not e.image.startswith("iVBORw0KGgo") or len(e.image) > MAX_IMAGE:
                    raise DrawingError("%s: image must be a PNG file as base64 text of at most %d MB, in a rect" % (where, MAX_IMAGE >> 20))
        else:
            e.points = _points(e.points, where, 2)
            _choice(e.head, ENDS, where, "head")
            _choice(e.tail, ENDS, where, "tail")
            _choice(e.curve, CURVES, where, "curve")
    for e in drawing.elements:
        for name in ("of", "source", "target") if type(e) is Line else ("of",):
            other = getattr(e, name)
            if other != "" and (not isinstance(other, str) or other not in ids):
                raise DrawingError("%s: %s names %s, which is no element of this drawing" % (e.id, name, _called(other)))
        seen, at = {e.id}, e
        while at.of:
            if at.of in seen:
                raise DrawingError("%s: \"of\" leads back to the element itself" % e.id)
            seen.add(at.of)
            at = ids[at.of]
    for i, step in enumerate(_list(drawing.steps, "steps")):
        where = "step %d" % (i + 1)
        if not isinstance(step, Step):
            raise DrawingError("%s must be a Step, got %s" % (where, _called(step)))
        _string(step.text, where, "text")
        _extra(step, where)
        for one in _list(step.ids, where + ": ids"):
            if not isinstance(one, str) or one not in ids:
                raise DrawingError("%s names %s, which is no element of this drawing" % (where, _called(one)))
    a = drawing.axis
    if a is not None:
        if not isinstance(a, Axis):
            raise DrawingError("axis must be an Axis, got %s" % _called(a))
        for name in ("t0", "t1", "x0", "x1", "y0", "y1"):
            setattr(a, name, _number(getattr(a, name), "axis", name))
        _string(a.unit, "axis", "unit", 20)
        _extra(a, "axis")
        if not a.t1 > a.t0 or not a.x1 > a.x0 or not a.y1 >= a.y0:
            raise DrawingError("axis: t1 must be larger than t0, x1 than x0, and y1 not smaller than y0")
    if drawing.signals and a is None:
        raise DrawingError("signals need an axis: which time is at which x")
    for i, s in enumerate(_list(drawing.signals, "signals")):
        where = "signal %d" % (i + 1)
        if not isinstance(s, Signal):
            raise DrawingError("%s must be a Signal, got %s" % (where, _called(s)))
        if not isinstance(s.id, str) or s.id not in ids:
            raise DrawingError("%s names %s, which is no element of this drawing" % (where, _called(s.id)))
        _string(s.name, where, "name", 200)
        _extra(s, where)
        s.times = [_number(t, where, "a time") for t in _list(s.times, where + ": times")]
        if len(_list(s.levels, where + ": levels")) != len(s.times):
            raise DrawingError("%s (%s): as many levels as times are needed, got %d and %d" % (where, s.id, len(s.levels), len(s.times)))
        if any(b < a_ for a_, b in zip(s.times, s.times[1:])):
            raise DrawingError("%s (%s): the times must not go back" % (where, s.id))
        levels = []
        for level in s.levels:
            if level is None or isinstance(level, str):
                _string(level or "", where, "a level", 200)
            else:
                number = _number(level, where, "a level")
                level = int(number) if number == int(number) else number
            levels.append(level)
        s.levels = levels
    return drawing


# --------------------------------------------------------------------------- #
# geometry: one place for all who draw (SVG, Pillow, Qt)
# --------------------------------------------------------------------------- #
_K = 0.5522847498


def _ellipse(x, y, w, h):
    a, b, u, v = w / 2, h / 2, x + w / 2, y + h / 2
    return [("M", u + a, v), ("C", u + a, v + b * _K, u + a * _K, v + b, u, v + b), ("C", u - a * _K, v + b, u - a, v + b * _K, u - a, v),
            ("C", u - a, v - b * _K, u - a * _K, v - b, u, v - b), ("C", u + a * _K, v - b, u + a, v - b * _K, u + a, v), ("Z",)]


def _rounded(x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    k = r * (1 - _K)
    return [("M", x + r, y), ("L", x + w - r, y), ("C", x + w - k, y, x + w, y + k, x + w, y + r), ("L", x + w, y + h - r),
            ("C", x + w, y + h - k, x + w - k, y + h, x + w - r, y + h), ("L", x + r, y + h), ("C", x + k, y + h, x, y + h - k, x, y + h - r),
            ("L", x, y + r), ("C", x, y + k, x + k, y, x + r, y), ("Z",)]


def _poly(points, closed=True):
    return [("M" if i == 0 else "L", p[0], p[1]) for i, p in enumerate(points)] + ([("Z",)] if closed else [])


def shape_paths(s):
    """``[(sort, commands), ...]``; sort: "both" = filled with a line around it, "line" = only the line."""
    x, y, w, h = s.x, s.y, s.w, s.h
    if s.form == "polygon":
        return [("both", _poly(s.points))]
    if s.form == "rect":
        return [("both", _poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)]))]
    if s.form in ("round", "pill"):
        return [("both", _rounded(x, y, w, h, 7 if s.form == "round" else 1e9))]
    if s.form == "ellipse":
        return [("both", _ellipse(x, y, w, h))]
    if s.form == "diamond":
        return [("both", _poly([(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h), (x, y + h / 2)]))]
    if s.form == "hexagon":
        c = min(h / 2, w / 4)
        return [("both", _poly([(x + c, y), (x + w - c, y), (x + w, y + h / 2), (x + w - c, y + h), (x + c, y + h), (x, y + h / 2)]))]
    c = min(h / 4, w / 6 + 3)                                    # cylinder: c = height of the lid
    k, a, u = c / 2 * _K, w / 2, x + w / 2
    lid = [("C", x + w, y + c / 2 + k, u + a * _K, y + c, u, y + c), ("C", u - a * _K, y + c, x, y + c / 2 + k, x, y + c / 2)]
    body = [("M", x, y + c / 2), ("C", x, y + c / 2 - k, u - a * _K, y, u, y), ("C", u + a * _K, y, x + w, y + c / 2 - k, x + w, y + c / 2),
            ("L", x + w, y + h - c / 2), ("C", x + w, y + h - c / 2 + k, u + a * _K, y + h, u, y + h),
            ("C", u - a * _K, y + h, x, y + h - c / 2 + k, x, y + h - c / 2), ("Z",)]
    return [("both", body), ("line", [("M", x + w, y + c / 2)] + lid)]


def _end(tip, before, sort, width):
    """The sign at the end of a line: (paths, how much shorter the line must be)."""
    dx, dy = tip[0] - before[0], tip[1] - before[1]
    n = math.hypot(dx, dy)
    if sort == "none" or n == 0:
        return [], 0.0
    ux, uy, size = dx / n, dy / n, 7.0 + 2.0 * width

    def at(back, side):
        return (tip[0] - ux * back - uy * side, tip[1] - uy * back + ux * side)
    if sort == "arrow":
        return [("solid", _poly([tip, at(size, size * 0.42), at(size, -size * 0.42)]))], size * 0.9
    if sort == "triangle":
        return [("ground", _poly([tip, at(size * 1.1, size * 0.55), at(size * 1.1, -size * 0.55)]))], size * 1.1
    if sort == "open":
        return [("line", _poly([at(size, size * 0.45), tip, at(size, -size * 0.45)], False))], 0.0
    if sort == "cross":
        r = size * 0.45
        return [("line", _poly([at(r, r), at(-r, -r)], False)), ("line", _poly([at(r, -r), at(-r, r)], False))], 0.0
    r = size * 0.4
    return [("solid" if sort == "dot" else "ground", _ellipse(tip[0] - r, tip[1] - r, 2 * r, 2 * r))], r if sort == "circle" else 0.0


def _shorter(points, by):
    """The line without its last *by* units (never less than nothing)."""
    points = [tuple(p) for p in points]
    while by > 0 and len(points) >= 2:
        (ax, ay), (bx, by_) = points[-2], points[-1]
        n = math.hypot(bx - ax, by_ - ay)
        if n > by:
            f = (n - by) / n
            points[-1] = (ax + (bx - ax) * f, ay + (by_ - ay) * f)
            break
        if len(points) == 2:
            points[-1] = points[0]
            break
        points.pop()
        by -= n
    return points


def _distinct(points):
    out = [points[0]]
    for p in points[1:]:
        if p[0] != out[-1][0] or p[1] != out[-1][1]:
            out.append(p)
    return out if len(out) > 1 else [points[0], points[-1]]


def line_paths(e):
    """``[(sort, commands), ...]``; sort: "line", "solid" = filled with the colour of the line, "ground" = filled with the paper."""
    points = _distinct(e.points)
    head, cut = _end(points[-1], points[-2], e.head, e.width)
    tail, cut2 = _end(points[0], points[1], e.tail, e.width)
    if cut:
        points = _shorter(points, cut)
    if cut2:
        points = _shorter(points[::-1], cut2)[::-1]
    if e.curve == "smooth" and len(points) > 2:                  # through all points (Catmull-Rom as cubic curves)
        path = [("M", *points[0])]
        for i in range(len(points) - 1):
            p0, p1, p2, p3 = points[max(0, i - 1)], points[i], points[i + 1], points[min(len(points) - 1, i + 2)]
            path.append(("C", p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6,
                         p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, p2[0], p2[1]))
    else:
        path = _poly(points, False)
    return [("line", path)] + head + tail


def flat(commands, tolerance=0.25):
    """The path as a list of polylines."""
    parts, at = [], None
    for c in commands:
        if c[0] == "M":
            at = (c[1], c[2])
            parts.append([at])
        elif c[0] == "L":
            at = (c[1], c[2])
            parts[-1].append(at)
        elif c[0] == "C":
            (x0, y0), (x1, y1, x2, y2, x3, y3) = at, c[1:]
            size = abs(x1 - x0) + abs(y1 - y0) + abs(x3 - x2) + abs(y3 - y2) + abs(x2 - x1) + abs(y2 - y1)
            n = max(2, min(64, int(math.sqrt(size / tolerance) / 1.5) + 1))
            for i in range(1, n + 1):
                t = i / n
                u = 1 - t
                parts[-1].append((u * u * u * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t * t * t * x3,
                                  u * u * u * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t * t * t * y3))
            at = (x3, y3)
        elif parts and parts[-1]:
            parts[-1].append(parts[-1][0])
    return parts


LINE_HEIGHT = 1.3
_WIDTHS = {**dict.fromkeys("iljI.,:;|!'` ", 0.29), **dict.fromkeys("ftr()[]{}/\\-\"", 0.38), **dict.fromkeys("mwMW@%", 0.88),
           **dict.fromkeys("ABCDEFGHJKLNOPQRSTUVXYZ&", 0.67)}


def text_width(text, size=14.0, bold=False, mono=False):
    """About how wide the longest line of *text* is. An estimate without a font: for layouts, and for programs without a screen."""
    best = 0.0
    for line in text.split("\n"):
        width = 0.0
        for c in line:
            if unicodedata.east_asian_width(c) in "WF":
                width += 1.0
            elif not unicodedata.combining(c):
                width += 0.6 if mono else _WIDTHS.get(c, 0.57)
        best = max(best, width)
    return best * size * (1.07 if bold else 1.0)


def text_fit(e, width=None):
    """The size of the letters of *e*: smaller than asked for when the text would be wider than it may."""
    width = text_width(e.text, e.size, e.bold, e.mono) if width is None else width
    return e.size * e.width / width if e.width and width > e.width else e.size


def text_box(e, width=None):
    """(x, y, w, h) of a text; *width* is the measured one at the size asked for, else an estimate."""
    x, y, w, h = text_level(e, width)
    return (e.x + y - e.y, e.y - (x - e.x) - w, h, w) if e.turn else (x, y, w, h)


def text_level(e, width=None):
    """The same for the text before it is turned upwards around (e.x, e.y)."""
    size = text_fit(e, width)
    w = (text_width(e.text, e.size, e.bold, e.mono) if width is None else width) * size / e.size
    h = (e.text.count("\n") + 1) * size * LINE_HEIGHT
    return e.x - (0 if e.anchor == "start" else w / 2 if e.anchor == "middle" else w), e.y - h / 2, w, h


def box(e):
    """(x, y, w, h) of any element as it is drawn, without the thickness of its line."""
    if type(e) is Text:
        return text_box(e)
    if type(e) is Shape:
        return e.x, e.y, e.w, e.h
    xs, ys = [p[0] for p in e.points], [p[1] for p in e.points]
    if e.curve == "smooth" and len(e.points) > 2:                # it swings out beyond its points
        at = None
        for c in line_paths(e)[0][1]:
            if c[0] == "C":
                xs += _turns(at[0], c[1], c[3], c[5])
                ys += _turns(at[1], c[2], c[4], c[6])
            at = c[-2:]
    x, y = min(xs), min(ys)
    return x, y, max(xs) - x, max(ys) - y


def _turns(p0, p1, p2, p3):
    """One coordinate of a cubic curve at the places where it turns back."""
    if min(p0, p3) <= min(p1, p2) and max(p1, p2) <= max(p0, p3):
        return []
    a, b, c = p3 - 3 * p2 + 3 * p1 - p0, 2 * (p2 - 2 * p1 + p0), p1 - p0      # a t^2 + b t + c = 0
    if abs(a) <= 1e-12 * (abs(b) + abs(c)):
        places = [-c / b] if b else []
    else:
        root = b * b - 4 * a * c
        if root < 0:
            return []
        q = -0.5 * (b + math.copysign(math.sqrt(root), b))
        places = [q / a] + ([c / q] if q else [])
    return [(1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3 for t in places if 0 < t < 1]


def _ink(e):
    """How far an element reaches beyond its :func:`box`: half its line, and the signs at the ends of a line."""
    if type(e) is Text:
        return 3.0 if e.back else 0.0
    if type(e) is Line and (e.head != "none" or e.tail != "none"):
        return 5.0 + 1.8 * e.width                               # the cross has the longest arms
    return e.width / 2


def mix(color, ground, part):
    """*part* of *color* on *ground*, as "#rrggbb"."""
    if color == "none":
        return color
    a, b = int(color[1:], 16), int(ground[1:], 16)
    return "#%02x%02x%02x" % tuple(round(((a >> s) & 255) * part + ((b >> s) & 255) * (1 - part)) for s in (16, 8, 0))


GREY = 0.24                                                      # what is left of the colour of an element that is greyed out


def colors(e, look, grey=False):
    """(fill, line) of a shape, (paper, line) of a line, (paper or "none", letters) of a text."""
    fill, stroke, letters = look[e.role]
    ground = look["ground"]
    if type(e) is Shape:
        one, two = e.fill or fill, e.stroke or stroke
    elif type(e) is Line:
        one, two = ground, e.stroke or stroke
    else:
        one, two = ground if e.back else "none", e.color or letters
    if two == "none" and type(e) is Text:
        two = letters
    return (mix(one, ground, GREY), mix(two, ground, GREY)) if grey else (one, two)


# --------------------------------------------------------------------------- #
# SVG
# --------------------------------------------------------------------------- #
_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _xml(text):
    return _BAD.sub("\ufffd", str(text)).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _d(commands):
    return "".join(c[0] + " ".join("%.6g" % v if abs(v) < 1e5 else "%.2f" % v for v in c[1:]) for c in commands)


SANS = "'Noto Sans','Segoe UI','Helvetica Neue',Arial,'Noto Sans CJK JP','Yu Gothic UI',Meiryo,'Microsoft YaHei','Malgun Gothic',sans-serif"
MONO = "'DejaVu Sans Mono',Consolas,Menlo,monospace"
DASH = {"solid": None, "dash": (6, 4), "dot": (1.5, 3)}


def bounds(drawing, margin=24):
    """(x, y, w, h) of everything with a margin around it; a small empty sheet when there is nothing."""
    return _around([box(e) for e in drawing.elements], [_ink(e) for e in drawing.elements], margin)


def _around(boxes, inks, margin=24):
    """:func:`bounds` from the boxes; a thick line may need more than the margin."""
    if not len(boxes):
        return 0.0, 0.0, 320.0, 200.0
    more = [max(margin, v + 4) for v in inks]                      # 4: the edge of a highlight
    x, y = min(b[0] - m for b, m in zip(boxes, more)), min(b[1] - m for b, m in zip(boxes, more))
    right, bottom = max(b[0] + b[2] + m for b, m in zip(boxes, more)), max(b[1] + b[3] + m for b, m in zip(boxes, more))
    return x, y, right - x, bottom - y


def svg(drawing, theme="light", look=None, extra=(), size=None):
    """SVG text; every element is a ``<g data-id="...">``. *look*: a function id -> (greyed out?, colour of a mark or ""). *extra*:
    finished SVG to put on top; *size*: the box to show instead of all."""
    if theme not in LOOKS:
        raise ValueError("theme is dark or light, not %r" % (theme,))
    colours = LOOKS[theme]
    x, y, w, h = size or bounds(drawing)
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%.6g" height="%.6g" viewBox="%.8g %.8g %.8g %.8g">' % (w, h, x, y, w, h)]
    if drawing.title:
        out.append("<title>%s</title>" % _xml(drawing.title))
    out.append('<rect x="%.8g" y="%.8g" width="%.8g" height="%.8g" fill="%s"/>' % (x, y, w, h, colours["ground"]))
    for e in drawing.elements:
        grey, mark = look(e.id) if look else (False, "")
        one, two = colors(e, colours, grey)
        out.append('<g data-id="%s"%s>' % (_xml(e.id), ' data-of="%s"' % _xml(e.of) if e.of else ""))
        if type(e) is Text:
            size_, (tx, ty, tw, th) = text_fit(e), text_level(e)
            if e.turn:
                out.append('<g transform="rotate(-90 %.7g %.7g)">' % (e.x, e.y))
            if e.back:
                out.append('<rect x="%.7g" y="%.7g" width="%.6g" height="%.6g" fill="%s"/>' % (tx - 3, ty, tw + 6, th, one))
            for i, line in enumerate(e.text.split("\n")):
                out.append('<text x="%.7g" y="%.7g" font-family="%s" font-size="%.5g"%s text-anchor="%s" fill="%s" xml:space="preserve">%s</text>' % (
                    e.x, ty + (i + 0.5) * size_ * LINE_HEIGHT + size_ * 0.35, MONO if e.mono else SANS, size_,
                    ' font-weight="600"' if e.bold else "", e.anchor, two, _xml(line)))
            if e.turn:
                out.append("</g>")
        else:
            paths = shape_paths(e) if type(e) is Shape else line_paths(e)
            if mark:
                out.append('<path d="%s" fill="none" stroke="%s" stroke-width="%.4g" stroke-opacity="0.55" stroke-linejoin="round" stroke-linecap="round"/>'
                           % (_d(paths[0][1]), mark, e.width + 7))
            dash = DASH[e.dash]
            for i, (sort, commands) in enumerate(paths):
                fill = {"both": one, "line": "none", "solid": two, "ground": one}[sort]
                line = ' stroke="%s" stroke-width="%.4g" stroke-linejoin="round"' % (two, e.width) if two != "none" and e.width and sort != "solid" else ""
                if dash and i == 0 and line:
                    line += ' stroke-dasharray="%g %g"' % dash
                if e.alpha < 1:
                    line += ' %s="%.4g"' % ("fill-opacity" if type(e) is Shape else "opacity", e.alpha)
                out.append('<path d="%s" fill="%s"%s/>' % (_d(commands), fill, line))
            if type(e) is Shape and e.image:
                out.append('<image x="%.8g" y="%.8g" width="%.8g" height="%.8g" preserveAspectRatio="none"%s href="data:image/png;base64,%s"/>' % (
                    e.x, e.y, e.w, e.h, ' opacity="0.3"' if grey else "", e.image))
        out.append("</g>")
    return "\n".join([*out, *extra, "</svg>"]) + "\n"


# --------------------------------------------------------------------------- #
# one type for every drawing of the package
# --------------------------------------------------------------------------- #
def as_drawing(value):
    """Whatever draws in this package as a :class:`Drawing`, or ``None`` when *value* is no drawing.

    Taken: a :class:`Drawing`; its dict or JSON text; an object with a method ``to_drawing()``; and the drawings of ``optdraw``
    (``lens_section_drawing``, ``lens_element_drawing``, ``vision_setup_drawing``, ``noncoaxial_drawing``: a dict with
    ``"kind": "optdraw"``). A module with a new sort of picture needs only one of these to get the window, PNG, SVG and PDF."""
    if isinstance(value, Drawing):
        return value
    if hasattr(value, "to_drawing") and not isinstance(value, type):
        return check(value.to_drawing())
    if isinstance(value, dict) and value.get("format") == FORMAT:
        return Drawing.from_dict(value)
    if isinstance(value, dict) and value.get("kind") == "optdraw" and isinstance(value.get("entities"), list):
        return _from_optdraw(value)
    if isinstance(value, (str, bytes)) and value.lstrip()[:1] in ("{", b"{"):
        sign = '"%s"' % FORMAT
        return Drawing.from_json(value) if (sign in value if isinstance(value, str) else sign.encode("ascii") in value) else None
    return None


def _from_optdraw(source):
    """A drawing in millimetres with y up -> the same lines in pixels with y down, 1000 pixels long. Black lines take the colour of the
    theme, rays keep theirs. Slanting words (at a dimension line) stand level here."""
    import optdraw
    x0, y0, x1, y1 = (float(v) for v in source["frame"])
    k = 1000.0 / max(x1 - x0, y1 - y0, 1e-9)
    elements, used = [], {}

    def at(p):
        return [(float(p[0]) - x0) * k, (y1 - float(p[1])) * k]

    def name(e, sort):
        tag = str(e.get("tag") or sort)[:180]
        used[tag] = used.get(tag, 0) + 1
        return tag if used[tag] == 1 else "%s #%d" % (tag, used[tag])

    for e in source["entities"]:
        thick, _number_, sort, colour = optdraw.LAYERS[e["layer"]]
        level = {"role": "muted"} if colour == "#555555" else {"role": "plain"}
        own = "" if colour in ("#111111", "#555555") else colour
        look = {"stroke": own, "width": 2.4 if thick >= 0.5 else 1.3, "dash": {"CONTINUOUS": "solid"}.get(sort, "dash"), **level}
        kind = e["type"]
        if kind in ("line", "polyline"):
            points = [at(p) for p in e["points"]]
            if e.get("closed"):
                xs, ys = [p[0] for p in points], [p[1] for p in points]
                fill = (own or "#808890") if e.get("fill") else "none"
                elements.append(Shape(name(e, kind), min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys), form="polygon", points=points,
                                      fill=fill, **look))
            else:
                elements.append(Line(name(e, kind), points, **look))
        elif kind == "circle":
            (cx, cy), r = at(e["center"]), float(e["r"]) * k
            elements.append(Shape(name(e, kind), cx - r, cy - r, 2 * r, 2 * r, form="ellipse", fill="none", **look))
        elif kind == "arc":
            start, sweep = float(e["start_deg"]), (float(e["end_deg"]) - float(e["start_deg"])) % 360.0
            count = max(8, math.ceil(sweep / 3.0))
            elements.append(Line(name(e, kind), [
                at((e["center"][0] + e["r"] * math.cos(math.radians(start + sweep * i / count)),
                    e["center"][1] + e["r"] * math.sin(math.radians(start + sweep * i / count)))) for i in range(count + 1)], **look))
        elif str(e.get("text", "")).strip():
            size, angle = float(e["height"]) / optdraw.CAP_EM * k, math.radians(float(e.get("angle") or 0.0))
            text = _BAD.sub("\ufffd", str(e["text"]))
            wide, side = text_width(text, size, mono=True), e.get("align", "left")
            x, y = at(e["at"])
            if abs(angle) > 0.02:                                # the middle of the slanting words
                along, up = {"left": 0.5, "center": 0.0, "right": -0.5}[side] * wide, 0.35 * size
                x, y = x + along * math.cos(angle) - up * math.sin(angle), y - along * math.sin(angle) - up * math.cos(angle)
                elements.append(Text(name(e, kind), x, y, text, size, "middle", mono=True, color=own, back=True, **level))
            else:
                elements.append(Text(name(e, kind), x, y - 0.35 * size, text, size, {"left": "start", "center": "middle", "right": "end"}[side],
                                     mono=True, color=own, **level))
    return check(Drawing(kind="other", title=str(source.get("name") or "")[:300], elements=elements))
