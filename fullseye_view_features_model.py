# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The table of features of the regions in a picture, without a window: data, state, conditions, files. NumPy and Pillow, no Qt.

``pack`` runs in the process that calls ``fullseye.show(x, kind="features")``: it checks the input and measures. ``FeatureModel`` runs in
the viewer (and wherever a program wants the table): it holds what the person or the AI model has chosen. Everything that the mouse does
in the window is a method here, and ``run`` takes the same as one line of text::

    where area > 200 and circularity > 0.8      condition; "where" alone removes it. Also: area in [200, 800], top(area, 5), area / perimeter > 3
    pattern rect 10,20,300,200 overlap          a reference area (x, y, width, height; circle X,Y,RADIUS; polygon X,Y X,Y X,Y; regions 3,7) and what
                                                stays: overlap, inside or apart; without that word only its columns appear. "pattern off" removes it
    names                                       all names for conditions with unit, smallest and largest value and meaning
    range area 200 800                          the part of the condition for one column ("range area" removes it)
    limits area 200..800, circularity 0.8..     pass or fail; "limits" alone removes them
    select area 10,20,300,200 touch             regions in a rectangle (x, y, width, height); without touch only whole ones; + area adds
    sort area desc, rect_length asc | sort none up to two columns; gather on: selected rows first
    select 3, 7 | select + 9 | select passing | select none
    columns shape                               overview, shape, position, grey, moments, all, or names; "columns + mean", "columns - mean"
    only on                                     hide the regions that fail the condition (off: pale)
    only selected                               hide the regions that are not selected
    numbers auto                                the numbers in the picture: auto (those with room), on (all), off (only the selected ones)
    regions outline                             how the regions are drawn: outline, fill or off (only the selected ones)
    tool frame                                  what dragging does: move, pick or frame; rule touch: a rectangle takes all that it touches
    look 7                                      bring region 7 to the middle of the picture
    zoom 4 120,80                               fit, 1:1, in, out or a factor, and the pixel for the middle
    layout below                                table below the picture, side, or auto
"""
from __future__ import annotations

from _data_kind import _kind_keywords

import copy
import csv
import difflib
import io
import json
import math
import os
import re
import unicodedata
from types import SimpleNamespace

import numpy as np

import fullseye_view_pattern
import selectcond
from fullseye_view_choice import choices
from fullseye_view_conditions import AXES, MEANT, PERIODS, ITEM_OF, Board, Condition, folded, names_table, number_text, text_of, unknown_column
from fullseye_view_features_measure import COLOUR, COLUMNS, decode, encode, has_direction, layers_of, measure, regions_at, top_of

from fullseye_view_levels import bar_borders
from fullseye_view_select import RULES, Picking

KIND = "features"
HELP = (__doc__ or "").partition("::\n\n")[2].replace("\n    ", "\n").strip()  # the commands, as text
MAX_REGIONS = 2_000_000
MAX_PIXELS = 100_000_000
BINS = 32
SETS = {
    "overview": ("area", "rect_length", "rect_width", "orientation_deg", "circularity", "solidity", "holes", "mean", "contrast"),
    "shape": tuple(k for k, c in COLUMNS.items() if c.group == "shape"),
    "position": tuple(k for k, c in COLUMNS.items() if c.group == "position"),
    "grey": tuple(k for k, c in COLUMNS.items() if c.group == "grey"),
    "moments": tuple(k for k, c in COLUMNS.items() if c.group == "moments"),
    "all": tuple(COLUMNS),
}
OPTIONS = ("image", "scale", "unit", "where", "limits", "columns", "order", "only", "select", "numbers", "regions", "pattern")
NUMBERS, DRAWN = ("auto", "on", "off"), ("outline", "fill", "off")      # the numbers in the picture; how the regions are drawn
SAVES = (".csv", ".tsv", ".json", ".png")


# --------------------------------------------------------------------------- #
# input
# --------------------------------------------------------------------------- #
def _array(value, what):
    """A file name or an array as an array; the reason in one sentence when it is none."""
    if isinstance(value, (str, os.PathLike)):
        from fullseye_view_source import read_picture
        return read_picture(value)[0]
    if hasattr(value, "detach") and hasattr(value, "cpu"):
        value = value.detach().cpu().numpy()
    try:
        array = np.asarray(value)
    except ValueError:
        array = np.empty(0, object)
    if array.dtype.kind not in "buif":
        raise ValueError("%s must be an array of numbers or a picture file, not %s" % (what, type(value).__name__ if array.dtype == object
                                                                                      else "an array of %s" % array.dtype))
    return array


def _ids(numbers):
    """The numbers of regions: int64, or uint64 when one of them needs it."""
    numbers = np.asarray(numbers)
    return numbers.astype(np.uint64 if len(numbers) and numbers.max() > np.iinfo(np.int64).max else np.int64)


def as_regions(value, labels=False):
    """``(index, numbers, joined)``: the regions counted 1..n, the number of each in the label image, and whether each is known to be in one part.

    A mask (bool, or only two different values, the smaller one 0) is split into its parts (``blob2d.blob_label``, 8 neighbours). Whole
    numbers are labels, 0 is the background. 8 bit pictures with many values are refused unless *labels* says that they are labels:
    a grey photograph would otherwise become a table of nonsense.
    """
    from blob2d import blob_label

    array = _array(value, "the label image or mask")
    if array.ndim == 3 and array.shape[2] in (1, 3, 4) and array.size:
        first = array[:, :, :1]
        if (array[:, :, :3] == first).all():                     # a mask that a program has saved as RGB
            array = array[:, :, 0]
    if array.ndim != 2 or not array.size:
        raise ValueError("a label image or mask with height and width is expected, not an array of %s"
                         % ("x".join(map(str, array.shape)) or "one number"))
    if array.size > MAX_PIXELS:
        raise ValueError("%d x %d pixels are too many for this window, which takes %d million: measure a part"
                         % (array.shape[1], array.shape[0], MAX_PIXELS // 1_000_000))
    if array.dtype.kind == "f":
        if not np.isfinite(array).all():
            raise ValueError("the label image has NaN or infinite pixels: a mask (0 and 1) or whole numbers are expected")
        if (array != np.rint(array)).any():
            raise ValueError("a mask (0 and 1) or a label image with whole numbers is expected, but the values are fractions from %.4g to %.4g; "
                             "set a threshold first, for example image > 0.5" % (array.min(), array.max()))
    low, high = array.min(), array.max()
    if low < 0:
        raise ValueError("labels are 0 (background) and larger, the smallest value here is %g" % low)
    if array.dtype.kind == "f" and high >= 2.0 ** 64:
        raise ValueError("the numbers of regions go up to 2**64 - 1, the largest value here is %g" % high)
    if array.dtype == bool or not labels and ((array == 0) | (array == high)).all() and (high in (0, 1, 255, 65535)):
        index = blob_label(array != 0)
        count = int(index.max())
        numbers, joined = np.arange(1, count + 1), True
    else:
        if array.dtype.kind == "f":
            array = array.astype(np.int64) if high < 2 ** 53 else array.astype(np.float64)
        if high <= 4 * array.size:
            used = np.bincount(array.ravel().astype(np.int64), minlength=int(high) + 1) > 0
            used[0] = False
            numbers = np.flatnonzero(used)
            table = np.zeros(len(used), np.int32)
            table[numbers] = np.arange(1, len(numbers) + 1)
            index = table[array]
        else:
            values, index = np.unique(array, return_inverse=True)
            index = (index.reshape(array.shape) + (values[0] != 0)).astype(np.int32)
            numbers = _ids(values[values > 0])
        if array.dtype == np.uint8 and not labels and len(numbers) and high > len(numbers):
            raise ValueError("this looks like a grey picture (8 bit, %d different values), not like regions: set a threshold first, for example "
                             "image > 128, or say labels=True when the values are the numbers of regions" % (len(numbers) + bool(low == 0)))
        count, joined = len(numbers), False
    if count > MAX_REGIONS:
        raise ValueError("%d regions are more than this window takes (%d): most of them are probably noise; smooth the picture or remove "
                         "small regions first" % (count, MAX_REGIONS))
    return index, _ids(numbers), joined


def as_layers(value, shape=None):
    """``(layers, numbers, joined)`` for regions that may overlap, or ``None`` when *value* is one mask or label image.

    A list of masks or contours, a contour dictionary ``{"shape": ..., "cs": [...]}``, a bool array (regions, height, width), or whole
    numbers (layers, height, width) as this window saves them. An array that could be a colour picture as well: see :func:`_narrow_layers`."""
    if isinstance(value, dict) and "cs" in value:
        value, shape = list(value["cs"]), tuple(value["shape"])
    if isinstance(value, np.ndarray):
        if value.ndim != 3 or value.dtype.kind not in "bui" or not value.size or value.shape[2] in (1, 3, 4) and not _narrow_layers(value, shape):
            return None
        if value.dtype.kind == "b":
            value = list(value)
        elif value.min() < 0:
            raise ValueError("labels are 0 (background) and larger, the smallest value here is %d" % value.min())
        else:
            numbers = np.unique(value)
            numbers = numbers[numbers > 0]
            if sum(len(np.unique(layer[layer > 0])) for layer in value) != len(numbers):
                raise ValueError("a region number occurs in two layers: each region belongs to one layer")
            _room(value.size, len(numbers))
            return (np.searchsorted(numbers, value) + 1).astype(np.int32) * (value > 0), _ids(numbers), False
    if not isinstance(value, list) or not value or any(np.ndim(v) != 2 for v in value):
        return None
    layers, numbers = layers_of(value, shape)
    _room(layers.size, len(numbers))
    return layers, numbers, False


def _narrow_layers(value, shape=None):
    """Does an array (a, b, 1, 3 or 4) hold *a* layers of a narrow picture, and not a mask that was saved as a colour picture? The size of the
    picture (*shape*) tells it. Without one, equal channels mean colour; different ones cannot be one mask, so they are layers, as far as
    the type is not one of pictures. What is large in both directions is more likely a colour picture by mistake: it is refused."""
    if shape is not None:
        return tuple(value.shape[1:]) == tuple(shape) and tuple(value.shape[:2]) != tuple(shape)
    if value.shape[2] == 1 or value.dtype.kind != "b" and value.dtype not in (np.int32, np.int64) or (value[:, :, :3] == value[:, :, :1]).all():
        return False
    if min(value.shape[:2]) >= 32:
        raise ValueError("an array of %s with different channels is no mask: give one of (height, width), such as mask.any(2). For %d layers of a picture "
                         "%d wide and %d high give a list of masks: list(masks)" % ("x".join(map(str, value.shape)), *(value.shape[i] for i in (0, 2, 1))))
    return True


def _room(pixels, count):
    if pixels > MAX_PIXELS or count > MAX_REGIONS:
        raise ValueError("%d regions in layers of together %d million pixels are too many for this window, which takes %d million: measure a part"
                         % (count, pixels // 1_000_000, MAX_PIXELS // 1_000_000))


def _measure_layers(layers, count, picture):
    """The table of features for regions that overlap: each layer is measured alone. Only the contrast looks at the others: their pixels are no
    background."""
    out, taken = {}, (layers > 0).any(0) if len(layers) > 1 and picture is not None else None
    for layer in layers:
        rows = np.unique(layer)
        rows = rows[rows > 0]
        table = np.zeros(count + 1, np.int32)
        table[rows] = np.arange(1, len(rows) + 1)
        for key, values in measure(table[layer], len(rows), picture, taken=taken).items():
            out.setdefault(key, np.zeros(count))[rows - 1] = values
    return out


def as_scale(scale, unit):
    """``(length of a pixel, unit)``; no scale means pixels."""
    if scale is None or scale == "":
        if unit not in (None, "", "px"):
            raise ValueError("unit %s needs a scale: the length of one pixel in %s" % (unit, unit))
        return 1.0, "px"
    try:
        number = float(scale) if not isinstance(scale, bool) else math.nan
    except (TypeError, ValueError):
        number = math.nan
    if not (math.isfinite(number) and 1e-12 <= number <= 1e12):
        raise ValueError("scale is the length of one pixel, a number above 0 such as 0.05, not %r" % (scale,))
    unit = "mm" if unit in (None, "") else " ".join(str(unit).split())
    if len(unit) > 8 or not unit.isprintable():
        raise ValueError("unit is a short word such as mm or µm, not %r" % (unit,))
    return number, unit


def make_item(value, image=None, labels=False, scale=None, unit=None, note="", **view):
    """The message for the window: runs of the regions, their numbers, the measured table and the picture."""
    unknown = sorted(set(view) - set(OPTIONS))
    if unknown:
        raise ValueError("unknown option %s: use %s" % (", ".join(unknown), ", ".join(OPTIONS)))
    if isinstance(value, dict) and "labels" in value:
        image, value = value.get("image") if image is None else image, value["labels"]
    elif isinstance(value, tuple) and len(value) == 2 and image is None:
        value, image = value
    scale, unit = as_scale(scale, unit)
    image = None if image is None else _array(image, "the picture")
    value = _array(value, "the label image or mask") if isinstance(value, (str, os.PathLike)) else value
    layered = as_layers(value, None if image is None else image.shape[:2])
    if layered is None:
        index, numbers, joined = as_regions(value, labels)
    else:
        layers, numbers, joined = layered
        index = layers[0]
    notes = [note] if note else []
    meta = {"type": "%d regions" % len(numbers), "labels": True, "shape": list(index.shape), "scale": scale, "unit": unit}
    if image is not None:
        from fullseye_view_source import _wire, as_picture, display_range, full_alpha
        picture, more = as_picture(image)
        if picture.shape[:2] != index.shape:
            raise ValueError("the picture has %d x %d pixels, the regions %d x %d: both must have the same size"
                             % (picture.shape[1], picture.shape[0], index.shape[1], index.shape[0]))
        low, high, how = display_range(picture)
        notes += more + ([how] if how else [])
        meta.update(low=low, high=high, bool=picture.dtype.kind == "b")
        if picture.ndim == 3 and picture.shape[2] == 4:
            meta["alpha"] = full_alpha(picture)
        picture = _wire(picture)
    else:
        picture = None
    if layered is None:
        values, lengths = encode(index)
        columns = measure(index, len(numbers), picture, joined)
    else:
        values, lengths = encode(layers.reshape(-1, layers.shape[2]))
        columns = _measure_layers(layers, len(numbers), picture)
        meta["layers"] = len(layers)
        index = None
    meta.update(keys=list(columns), note="")
    for key, thing in view.items():
        if thing not in (None, ""):
            meta[key] = thing if isinstance(thing, (str, bool)) else json.loads(json.dumps(thing, default=float))
    table = np.array(list(columns.values()), np.float64).reshape(len(columns), len(numbers))
    if not len(numbers):
        numbers, table = np.zeros(1, np.int64), np.zeros((len(columns), 1))      # an array on the way to the viewer is never empty
    item = {"kind": KIND, "label": "", "meta": meta, "arrays": [values, lengths, numbers, np.ascontiguousarray(table)]
            + ([picture] if picture is not None else [])}
    model = FeatureModel(item, index=index)                      # a wrong condition or column is refused here, before a window opens
    meta["note"] = "; ".join([model.sentence().rstrip("."), *notes])          # the answer of show() ends with it
    return item


@_kind_keywords(sort="data_kind")
def pack(value, kind=None, data_kind=None, labels=False, append=False, title="", note="", image=None, **options):
    """For ``fullseye_view.pack``: a mask, a label image, a file with one, or ``{"labels": ..., "image": ...}``. ``None`` when *value* holds
    neither numbers nor a file name, so that the next kind is asked."""
    if value is None or isinstance(value, (bool, int, float, complex, bytes)):
        return None
    if isinstance(value, dict) and "labels" not in value and "cs" not in value:
        return None
    if not isinstance(labels, (bool, np.bool_)):                 # labels="3,7" or [3, 7]: only these regions in the table
        options = {"select": labels, "only": "selected", **options}
        labels = True
    labels = labels or data_kind in ("labels", "labelimage")
    item = make_item(value, image=image, labels=labels, note=note, **options)
    path = value if isinstance(value, (str, os.PathLike)) else ""
    if path:
        item["meta"]["path"] = os.path.abspath(os.path.expanduser(os.fspath(path)))
    if isinstance(image, (str, os.PathLike)):
        item["meta"]["image_path"] = os.path.abspath(os.path.expanduser(os.fspath(image)))
    return item


# --------------------------------------------------------------------------- #
# the model
# --------------------------------------------------------------------------- #
class FeatureModel(Picking):
    """The table and everything that is chosen in it. Rows are counted 0..n-1 in here; regions are called by their number in the label image."""

    def __init__(self, item, old=None, index=None):
        """*item* comes from :func:`pack`. *old*: the model whose place this one takes; what still makes sense is kept."""
        meta, arrays = item.get("meta") or {}, item.get("arrays") or []
        try:
            height, width = (int(v) for v in meta["shape"])
            self.keys = [k for k in meta["keys"] if k in COLUMNS]
            values, lengths, numbers, table = arrays[:4]
            if table.ndim != 2 or len(table) != len(meta["keys"]) or table.shape[1] != len(numbers):
                raise ValueError
            pixels, last = height * width * int(meta.get("layers") or 1), len(numbers)
            if (height < 1 or width < 1 or not 0 < pixels <= MAX_PIXELS or any(a.ndim != 1 or a.dtype.kind not in "iu" for a in (values, lengths, numbers))
                    or len(values) != len(lengths) or values.min() < 0 or values.max() > last or lengths.min() < 0
                    or len(arrays) > 4 and (arrays[4].shape[:2] != (height, width) or arrays[4].shape[2:] not in ((), (3,), (4,)))):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise ValueError("this is no table of features: make it with fullseye.show(labels, kind=\"features\")") from None
        self.shape, self.scale, self.unit = (height, width), float(meta.get("scale", 1)), str(meta.get("unit", "px"))
        self.meta, self.runs = meta, (values, lengths)
        depth = meta.get("layers")
        self.layers = decode(values, lengths, (int(depth) * height, width)).reshape(-1, height, width) if depth else None
        self.index = index if index is not None or depth else decode(values, lengths, self.shape)
        self.picture = arrays[4] if len(arrays) > 4 else None
        empty = len(numbers) == 1 and numbers[0] == 0
        self.numbers = numbers[:0] if empty else numbers
        self.count = len(self.numbers)
        table = table[:, :0] if empty else table
        rows = {k: i for i, k in enumerate(meta["keys"])}
        self._pixels = {k: table[rows[k]] for k in self.keys}    # lengths in pixels: what the picture needs
        if self.layers is not None:                              # what is seen from above: the smallest region of each pixel
            self.index = top_of(self.layers, self._pixels["area"])
        self._units = {}
        self._hist, self._foot = {}, {}
        self.names = {**{k: k for k in (*self.keys, *fullseye_view_pattern.KEYS)}, "number": "number"}
        from fullseye_view_features_words import WORDS
        for key in COLUMNS:                                      # 面積 > 200 is understood as well
            for name in WORDS[key]:
                for one in (name, name.replace(" ", "")):        # 中心 x is written 中心x
                    if one.isidentifier() and (key in self._pixels or COLUMNS[key].group == "pattern") and folded(one) not in MEANT:
                        self.names.setdefault(folded(one), key)
        for key, item in ITEM_OF.items():                        # the names of fullseye.object_table, where they mean nothing else here
            if key in self._pixels and folded(item) not in MEANT:
                self.names.setdefault(folded(item), key)
        self.pattern = None                                      # the reference area: {"shapes", "text", "mask"}
        self.hold = False                                        # the condition also for other things: a line of tests with one condition
        self.called = str(meta.get("called") or "")
        self.set_aside = None                                    # what other things have left behind: (their name, ["condition", "order" ...])
        self.dropped = []                                        # what could not be kept from the old table, in words
        self.revision = 0                                        # counts every change: a drawing made for another one is old
        self.columns = [k for k in SETS["overview"] if k in self._pixels]
        self.sorting = ("number", False)
        self.then = None                                         # a second column for rows that are equal in the first one: (key, down)
        self.gather = False                                      # selected rows first
        self.start_picking()
        self.columns_by_person = False                           # did the person choose the features?
        self.only, self.show_numbers, self.drawn, self.layout = False, "auto", "outline", "auto"
        self.wanted_view = "fit", None
        self.condition, self.passing = Condition("", self.names), np.ones(self.count, bool)
        self.known, self.in_known = Condition("", self.names), np.ones(self.count, bool)         # where the good samples lie: outside nothing is known
        self.board = Board()                                     # the condition as rows
        self.samples = {}                                        # number of a region -> True: one to keep, False: one to drop
        self.limits, self.good = {}, np.ones(self.count, bool)
        if old is not None:
            self._inherit(old)
        self._order = None
        self.apply_options(meta, old is None)

    @classmethod
    def from_labels(cls, labels, image=None, **options):
        """A model without a window: ``FeatureModel.from_labels(labels, image, scale=0.05, where="area > 2")``."""
        return cls(make_item(labels, image=image, **options))

    def apply_options(self, options, strict=True):
        """What the call asked for: where, limits, columns, order, only, select, numbers, regions."""
        for key, act in (("pattern", self.set_pattern), ("columns", self.set_columns), ("where", self.said), ("limits", self.set_limits),
                         ("order", lambda v: self.run("sort %s" % v if isinstance(v, str) else "sort %s" % " ".join(map(str, v)))),
                         ("select", lambda v: self.run("select %s" % v) if isinstance(v, str) else self.select(v)),
                         ("only", lambda v: self.set_only(_only(v))),
                         ("numbers", lambda v: self.run("numbers %s" % {True: "on", False: "off"}.get(v, v))), ("regions", lambda v: self.run("regions %s" % v))):
            if options.get(key) not in (None, ""):
                try:
                    act(options[key])
                except ValueError as exc:
                    if strict:
                        raise
                    self.dropped.append(str(exc))

    #: What another table under the same name takes over; :meth:`remains` holds it without the pictures.
    CARRIED = ("columns", "sorting", "then", "only", "show_numbers", "drawn", "layout", "unmarked", "by_person", "rule", "gather", "columns_by_person", "board", "samples", "limits",
               "unit", "scale", "shape", "hold", "called")

    def remains(self):
        """The choices in this table, small enough to be kept for the time when somebody goes back to it."""
        chosen = self.numbers[self.selected].copy()
        return SimpleNamespace(**{k: getattr(self, k) for k in self.CARRIED}, condition=str(self.condition), known=str(self.known), numbers=chosen, selected=np.ones(len(chosen), bool),
                               pattern=self.pattern and {"text": self.pattern["text"]}, picture=None)

    def other_things(self, old):
        """Does this table show other things than *old*? The names tell it, without their numbers: part_01 and part_02 are the same kind, screws and
        pills are not. Without names, or over the same picture (another step of the same work), it is the same kind."""
        if self.picture is not None and old.picture is not None and np.array_equal(self.picture, old.picture):
            return False
        now, before = (re.sub(r"[\W\d_]+", "", m.called).casefold() for m in (self, old))
        return bool(now and before and now != before)

    def _look_only(self, old):
        """Of other things only the way of showing them is kept: a condition for screws says nothing about pills."""
        self.columns = [k for k in old.columns if k in self._pixels] or self.columns
        self.show_numbers, self.drawn, self.layout, self.columns_by_person = old.show_numbers, old.drawn, old.layout, old.columns_by_person
        lost = [name for name, there in (("condition", str(old.condition) or str(old.known)), ("limits", old.limits), ("area", old.pattern), ("selection", old.selected.any()),
                                         ("order", old.sorting != ("number", False)), ("samples", old.samples)) if there]
        if lost:
            self.set_aside = old.called, lost

    def _inherit(self, old):
        self.hold = old.hold
        if not old.hold and self.other_things(old):
            self._look_only(old)
        else:
            self._take_over(old)

    def _take_over(self, old):
        """New data under the same name: selection by number, columns, sorting, condition and limits stay where they still mean something."""
        self.columns = [k for k in old.columns if k in self._pixels] or self.columns
        if old.sorting[0] in self.keys or old.sorting[0] in ("number", "verdict"):
            self.sorting = old.sorting
        self.only, self.show_numbers, self.drawn, self.layout, self.unmarked = old.only, old.show_numbers, old.drawn, old.layout, old.unmarked
        self.by_person, self.rule, self.gather = old.by_person, old.rule, old.gather
        self.columns_by_person = old.columns_by_person
        if old.then and old.then[0] in (*self.keys, "number", "verdict"):
            self.then = old.then
        self.board = old.board
        there = set(self.numbers.tolist()) if old.samples else ()
        self.samples = {n: keep for n, keep in old.samples.items() if n in there}
        chosen = old.numbers[old.selected]
        self.selected = np.isin(self.numbers, chosen) if len(chosen) else self.selected
        if (self.unit, self.scale == 1) != (old.unit, old.scale == 1) and (old.condition or old.limits):
            self.dropped.append("the condition and the limits were for %s, the new table is in %s" % (old.unit, self.unit))
            return
        if old.pattern is not None:
            try:
                if old.shape != self.shape:
                    raise ValueError("the pictures have different sizes")
                self.set_pattern(old.pattern["text"], show=False)
                self.columns = [k for k in old.columns if k in self._pixels] or self.columns
            except ValueError as exc:
                self.dropped.append("the reference area was removed: %s" % exc)
        try:
            self.set_known(str(old.known))
            self.where(str(old.condition))
        except ValueError as exc:
            self.dropped.append("the condition was removed: %s" % exc)
        gone = [k for k in old.limits if k not in self._pixels]
        self.set_limits({k: v for k, v in old.limits.items() if k not in gone})
        if gone:
            self.dropped.append("no limits any more for %s" % ", ".join(gone))

    # -- numbers -------------------------------------------------------------------- #
    def factor(self, key):
        return self.scale ** COLUMNS[key].power

    def value(self, key):
        """A column in the unit of the window, one number per region."""
        if key == "number":
            return self.numbers
        if key == "verdict":
            return self.good
        if key not in self._units:
            factor = self.factor(key)
            self._units[key] = self._pixels[key] if factor == 1 else self._pixels[key] * factor
        return self._units[key]

    def shown(self, key):
        """:meth:`value` as the window and its files show it: a round shape has no direction, although its pixels give an angle.
        Conditions and limits go on with :meth:`value`, as the functions of the package do."""
        values = self.value(key)
        if key != "orientation_deg" or not {"major", "minor", "area"} <= set(self._pixels):
            return values
        if ("shown", key) not in self._units:
            self._units["shown", key] = np.where(has_direction(*(self._pixels[k] for k in ("major", "minor", "area"))), values, np.nan)
        return self._units["shown", key]

    def pixels(self, key):
        return self._pixels[key]

    def unit_of(self, key):
        """The unit for the head of the column: px, mm², °, grey or nothing."""
        column = COLUMNS.get(key)
        if column is None:
            return ""
        return self.unit + {1: "", 2: "²", 4: "⁴"}[column.power] if column.power else column.unit

    def decimals(self, key):
        """How many decimals a column gets, the same for all its numbers: about four figures for the largest one. -1: with an exponent."""
        if key in ("number", "verdict") or COLUMNS[key].whole and self.factor(key) == 1:
            return 0
        if key in ("min", "max") and self.picture is not None and self.picture.ndim == 2 and self.picture.dtype.kind in "biu":
            return 0
        if ("decimals", key) not in self._hist:
            values = np.abs(self.value(key))
            top = float(np.max(values, where=np.isfinite(values), initial=0.0))
            self._hist["decimals", key] = 2 if top == 0 or top < 1e-3 and self.unit_of(key) == "°" else -1 if top >= 1e8 or top < 1e-3 else min(6, max(0, 3 - math.floor(math.log10(top))))
        return self._hist["decimals", key]

    def text(self, key, value):
        if value is None or not math.isfinite(value):
            return "–" if value is None or math.isnan(value) else "∞" if value > 0 else "-∞"
        decimals = self.decimals(key)
        return "%.3e" % value if decimals < 0 else "%.*f" % (decimals, round(float(value), decimals) + 0.0)

    # -- rows ----------------------------------------------------------------------- #
    @property
    def order(self):
        """The rows from the top to the bottom of the table."""
        if self._order is None:
            order = self._sorted_rows()
            if self.only == "selected":
                order = order[self.selected[order]] if self.selected.any() else order      # nothing selected: all, not an empty table
            elif self.only:
                order = order[self.passing[order]]
            self._order = order
        return self._order

    def _sorted_rows(self):
        """All rows in the order of the table, also those that it hides."""
        order = np.arange(self.count)
        for key, down in filter(None, (self.then, self.sorting)):      # the last one counts most; what is equal keeps its order: by number
            if key == "number":
                order = np.sort(order)[::-1 if down else 1]
                continue
            values = self.shown(key).astype(np.float64)[order]
            lost = np.isnan(values)                          # regions without a value are last, in both directions
            order = order[np.argsort(np.where(lost, np.inf, -values if down else values), kind="stable")]
            if lost.any():
                gone = np.isnan(self.shown(key).astype(np.float64)[order])
                order = np.concatenate([order[~gone], order[gone]])
        if self.gather and self.selected.any():
            chosen = self.selected[order]
            order = np.concatenate([order[chosen], order[~chosen]])
        return order

    def rows(self, start=0, stop=None, columns=None):
        """The numbers that the table shows, as a list of dicts from the top."""
        columns = self._keys(columns) if columns is not None else self.columns
        return [self.row(i, columns) for i in self.order[start:stop].tolist()]

    def row(self, i, columns=None):
        out = {"number": int(self.numbers[i])}
        if self.limits:
            out["verdict"] = "pass" if self.good[i] else "fail"
        out.update((k, _plain(self.shown(k)[i])) for k in (columns or self.columns))
        return out

    def at(self, x, y):
        """The row of the region at a pixel (of several the smallest one), or -1."""
        hits = self.hits(x, y)
        return hits[0] if hits else -1

    def hits(self, x, y):
        """The rows of all regions at a pixel, the smallest first."""
        return regions_at(self.index[None] if self.layers is None else self.layers, self._pixels["area"], x, y)

    def inside(self, box, rule):
        """Which regions lie whole in a rectangle of the picture (x, y, width, height in pixels), or touch it."""
        x, y, wide, high = box
        left, top, w, h = (self._pixels[k] for k in ("box_x", "box_y", "box_w", "box_h"))
        whole = (left >= x) & (top >= y) & (left + w <= x + wide) & (top + h <= y + high)
        if rule == "inside" or not self.count:
            return whole
        part = (slice(None), slice(max(0, y), max(0, y + high)), slice(max(0, x), max(0, x + wide)))
        return np.bincount((self.index[None] if self.layers is None else self.layers)[part].ravel(), minlength=self.count + 1)[1:] > 0

    def usual_side(self):
        """The side of a square as large as the median region, in pixels."""
        if "side" not in self._hist:
            self._hist["side"] = math.sqrt(float(np.median(self._pixels["area"]))) if self.count else 0.0
        return self._hist["side"]

    def box(self, i):
        """The upright box of a row in pixels: x, y, width, height."""
        return tuple(int(self._pixels[k][i]) for k in ("box_x", "box_y", "box_w", "box_h"))

    # -- what the person or the AI model chooses --------------------------------------- #
    def _changed(self, order=False):
        self.revision += 1
        if order:
            self._order = None

    def _key(self, name):
        name = str(name).strip()
        key = self.names.get(unicodedata.normalize("NFKC", name).casefold())
        if key is None:
            raise ValueError(unknown_column(name, self.keys))
        return key

    def _keys(self, names):
        names = [n for n in re.split(r"[\s,;]+", names) if n] if isinstance(names, str) else list(names)
        keys = []
        for name in names:
            if str(name) in SETS:
                if name == "grey" and self.picture is None:
                    raise ValueError("the grey values need a picture: give one with image=")
                keys += [k for k in SETS[name] if k in self._pixels]
            elif name not in self._pixels and str(name) in choices()["sets"]:      # a set that the person has named
                keys += [k for k in choices()["sets"][str(name)] if k in self._pixels]
            else:
                keys.append(self._key(name))
        if not keys:
            raise ValueError("which columns? %s, or names such as area" % ", ".join(SETS))
        return list(dict.fromkeys(keys))

    def set_columns(self, names):
        self.columns = self._keys(names)
        self._changed()

    def toggle_column(self, key):
        key = self._key(key)
        columns = [k for k in self.columns if k != key] if key in self.columns else sorted([*self.columns, key], key=self._place)
        self.set_columns(columns or [key])

    def _place(self, key):
        """A column that comes back takes its place in the usual order, unless the person has chosen another one."""
        return self.columns.index(key) if key in self.columns and self.columns != sorted(self.columns, key=self.keys.index) else self.keys.index(key)

    def selection_moves(self):
        return self.only == "selected" or self.gather

    def sort(self, key, down=False, then=None):
        """Sort the rows; *then* = (key, down) for rows that are equal. The numbers of the regions stay what they are."""
        pairs = [(k if k in ("number", "verdict") else self._key(k), bool(d)) for k, d in ((str(key).strip(), down), *([then] if then else []))]
        self.sorting, self.then = pairs[0], pairs[1] if len(pairs) > 1 else None
        self._changed(True)

    def sort_step(self, key, second=False):
        """A click on the name of a column: largest first, smallest first, as it was. *second* (Shift): the same for the second column."""
        old = self.then if second else self.sorting
        first = key in ("number", "verdict")                     # these begin with the smallest: 1, 2, 3 and the failed ones
        steps = [first is False, first]
        now = steps.index(old[1]) + 1 if old and old[0] == key and (key != "number" or second) else 1 if key == "number" and old and old[0] == key else 0
        new = (key, steps[now]) if now < 2 else None
        if second and self.sorting[0] not in ("number", key):
            self.then = new
        else:
            self.sorting, self.then = new or ("number", False), None
        self._changed(True)

    def sort_text(self):
        """The order in words: ``area desc, rect_length asc``."""
        return ", ".join("%s %s" % (k, "desc" if d else "asc") for k, d in filter(None, (self.sorting, self.then))) + (", selected first" if self.gather else "")

    def where(self, text=""):
        """Set the condition; an empty text removes it. ``ValueError`` says what is wrong, and the old condition stays."""
        condition = Condition("" if text is None else text, self.names)
        for key in condition.columns:
            if key in COLUMNS and key not in self._pixels:
                raise ValueError(unknown_column(key, self._pixels))
        passing = condition.test(self.value, self.count, self.numbers)
        self.condition, self.passing = condition, passing & self.in_known
        self.board.follow(condition)
        self._changed(self.only)

    def set_known(self, text=""):
        """The ranges in which the good samples lie. A region outside of them, or without a value for one of them, is neither good nor bad but unknown; it never
        meets the condition. An empty text removes this."""
        known = Condition("" if text is None else text, self.names)
        for key in known.columns:
            if key in COLUMNS and key not in self._pixels:
                raise ValueError(unknown_column(key, self._pixels))
        self.in_known = known.test(self.value, self.count, self.numbers) if known else np.ones(self.count, bool)
        self.known = known
        self.where(str(self.condition))

    @property
    def unknown(self):
        """The regions of which nothing is known. One that the person has marked as bad is bad, also where no good sample lies."""
        return ~self.in_known & ~self.marked_bad()

    def marked_bad(self):
        return np.isin(self.numbers, [n for n, keep in self.samples.items() if not keep])

    def whole_condition(self):
        """The condition for use outside of this window: with the ranges of the good samples, so that nothing unknown passes there."""
        parts = [str(c) for c in (self.known, self.condition) if c]
        return parts[0] if len(parts) == 1 else " and ".join("(%s)" % p for p in parts)

    def held(self):
        """The condition, the limits and the board as they are, for :meth:`put_back`: a drag that is given up must leave no trace."""
        return self.condition, dict(self.limits), list(self.board.rows), self.board.mode

    def put_back(self, held):
        """The state of :meth:`held` again, word for word: ``area > 4`` does not come back as ``area >= 4``."""
        condition, limits, rows, mode = held
        self.where(condition.read if condition else "")
        self.board.rows, self.board.mode = list(rows), mode
        if limits != self.limits:
            self.set_limits({key: pair for key, pair in limits.items() if key in self._pixels})

    def said(self, text=""):
        """:meth:`where` that also takes plain words, "area at least 200", for commands and programs. What it read is the condition afterwards."""
        try:
            self.where(text)
        except ValueError as exc:
            from fullseye_view_spoken import condition_of, looks_spoken
            if not looks_spoken(text):
                raise
            try:
                found = condition_of(self, text)
            except ValueError as why:
                raise ValueError("%s. As plain words: %s" % (exc, why)) from None
            self.where(found)

    # -- the area that the regions are compared with -------------------------------- #
    def set_pattern(self, text=None, show=True):
        """The reference area, in the words of ``fullseye_view_pattern``; nothing or ``off`` removes it, and what the condition said about it."""
        keys = fullseye_view_pattern.KEYS
        if text in (None, "", "off", "none"):
            if self.pattern is not None:
                rest = self._without_pattern()                   # may refuse: then everything stays
                self.pattern = None
                self.where(text_of(*rest))
                self._pattern_columns()
            return
        shapes = fullseye_view_pattern.read(text)
        mask = fullseye_view_pattern.mask_of(shapes, self.shape, self._layers(), self.numbers)
        self.pattern = {"shapes": shapes, "text": fullseye_view_pattern.text_of(shapes), "mask": mask}
        self._pattern_columns(*fullseye_view_pattern.overlap(mask, self._layers(), self._pixels["area"]))
        if show:
            self.columns += [k for k in keys if k not in self.columns]
        self.where(str(self.condition))                          # what it says about the area is asked again

    def _layers(self):
        return self.index[None] if self.layers is None else self.layers

    def _pattern_columns(self, *values):
        keys = fullseye_view_pattern.KEYS
        self.keys = [k for k in self.keys if k not in keys] + (list(keys) if values else [])
        for i, key in enumerate(keys):
            self._units.pop(key, None)
            self._pixels.pop(key, None)
            if values:
                self._pixels[key] = values[i]
        self._hist, self._foot = {}, {}
        if not values:
            self.columns = [k for k in self.columns if k not in keys]
            self.limits = {k: v for k, v in self.limits.items() if k not in keys}
            self.set_limits(self.limits)
            if self.sorting[0] in keys:
                self.sorting = ("number", False)
            if self.then and self.then[0] in keys:
                self.then = None
        self._changed(True)

    def _without_pattern(self):
        """The condition without the parts about the reference area, as ``(steps, parts)``."""
        def about(node):
            return any(k in fullseye_view_pattern.KEYS for k in selectcond.Condition(node).names)
        steps, parts = self.condition._steps()
        parts = [p for p in parts if not (p[0] in ("cmp", "in") and about(p))]
        if any(about(p) for p in (*steps, *parts)):
            raise ValueError("the condition uses the reference area within \"or\", \"not\" or a step before \"then\": change the condition first")
        return steps, parts

    def by_pattern(self, way):
        """Keep what lies over the reference area (``overlap``), completely in it (``inside``) or not over it (``apart``); the rest of the condition
        stays."""
        if way not in fullseye_view_pattern.WAYS:
            raise ValueError("a reference area takes overlap, inside or apart, not %r" % (way,))
        if self.pattern is None:
            raise ValueError(unknown_column("pattern_overlap", ()))
        steps, parts = self._without_pattern()
        self.where(text_of(steps, [*parts, fullseye_view_pattern.WAYS[way]]))

    def set_range(self, key, low=None, high=None):
        """The part of the condition for one column, as dragged in its histogram; without numbers it is removed. For a direction low > high is the
        span that goes round the end: 80 .. -80 are the 20 degrees around the vertical."""
        if low is not None and high is not None and low > high and self._key(key) not in PERIODS:
            low, high = high, low
        self.where(self.condition.with_span(self._key(key), low, high))

    def set_only(self, on=True):
        """Rows of the table: ``True`` = only the regions that meet the condition, ``"selected"`` = only the selected ones, ``False`` = all."""
        self.only = "selected" if on == "selected" else bool(on)
        self._changed(True)

    def set_limits(self, limits=None):
        """Pass or fail: ``{"area": (200, 800), "circularity": (0.8, None)}`` or the text ``area 200..800, circularity 0.8..``. A region without a
        value for one of the columns fails: it cannot be judged."""
        if isinstance(limits, str):
            limits = parse_limits(limits)
        new = {}
        for name, pair in (limits or {}).items():
            try:
                low, high = pair
                low, high = (-math.inf if low is None else float(low)), (math.inf if high is None else float(high))
            except (TypeError, ValueError):
                raise ValueError("limits are two numbers for each column, such as area 200..800, not %r" % (pair,)) from None
            if not low <= high:
                raise ValueError("the lower limit of %s (%g) is above the upper one (%g)" % (name, low, high))
            if low > -math.inf or high < math.inf:
                new[self._key(name)] = (low, high)
        good = np.ones(self.count, bool)
        for key, (low, high) in new.items():
            values = self.value(key)
            good &= (values >= low) & (values <= high)
        self.limits, self.good = new, good
        self._changed(self.sorting[0] == "verdict")

    def set_limit(self, key, low=None, high=None):
        """The limits of one column; the others stay."""
        key = self._key(key)
        self.set_limits({**{k: v for k, v in self.limits.items() if k != key}, **({} if low is None and high is None else {key: (low, high)})})

    def select_span(self, row, how="set"):
        """From the last clicked row to this one, in the order of the table (Shift + click)."""
        order = self.order
        places = [int(p[0]) if len(p) else None for p in (np.flatnonzero(order == self.anchor), np.flatnonzero(order == row))]
        anchor = self.anchor
        if None in places:
            return self.select_rows([row], how)
        self.select_rows(order[min(places):max(places) + 1], how)
        self.anchor = anchor
        return None

    def select_passing(self):
        self.select_rows(self.passing)

    def select_area(self, x, y, width, height, how="set", rule=None):
        """All regions in a rectangle of the picture (pixels), as drawn with the mouse. *rule*: inside (whole regions only) or touch."""
        left, top = math.floor(x), math.floor(y)
        return self.select_frame((left, top, math.ceil(x + width) - left, math.ceil(y + height) - top), how, rule)

    # -- what the table shows around the rows ------------------------------------------ #
    def counts(self):
        return {"regions": self.count, "passing": int(self.passing.sum()), "selected": int(self.selected.sum()),
                "failed_limits": int(self.count - self.good.sum()) if self.limits else None}

    def statistics(self, key):
        """Mean, deviation (divided by n, as everywhere in the package), smallest and largest value of the regions that meet the condition."""
        stamp = self._foot.get("condition")
        if stamp is not self.passing:
            self._foot = {"condition": self.passing, "rows": np.flatnonzero(self.passing)}
        if key not in self._foot:
            values = np.take(self.shown(key), self._foot["rows"]).astype(np.float64, copy=False)
            if len(values) and not math.isfinite(values.sum()):
                values = values[np.isfinite(values)]
            self._foot[key] = ({"n": 0, "mean": None, "deviation": None, "min": None, "max": None} if not len(values) else
                               {"n": len(values), "mean": float(values.mean()), "deviation": float(values.std()), "min": float(values.min()),
                                "max": float(values.max())})
        return self._foot[key]

    def histogram(self, key):
        """``{"all", "passing": counts, "low", "high", "log"}``. The scale is logarithmic when a few regions are more than 50 times larger than
        the median: else everything would stand in the first bar."""
        if key not in self._hist:
            values = self.shown(key)
            good = np.isfinite(values)
            used = values[good]
            low, high = (float(used.min()), float(used.max())) if len(used) else (0.0, 0.0)
            log = low > 0 and high > 50 * float(np.median(used))
            if key in AXES and high > low:                       # a direction has the whole turn as its axis
                log = False
            facts = {"low": low, "high": high, "log": log, "left": low, "right": high, "bars": BINS}
            steps = used / self.factor(key) if key in COLUMNS else used
            if high > low and not log and np.abs(steps - np.rint(steps)).max() < 1e-6:      # counts: each bar holds equally many whole numbers
                edges = bar_borders(round(float(steps.min())), round(float(steps.max())), BINS) * self.factor(key)
                facts.update(left=float(edges[0]), right=float(edges[-1]), bars=len(edges) - 1)
            if key in AXES and high > low:
                facts.update(left=AXES[key][0], right=AXES[key][1])
            left, right, bars = facts["left"], facts["right"], facts["bars"]
            where = np.full(self.count, BINS, np.uint8)
            if high > low:
                part = (np.log(used / low) / math.log(high / low)) if log else used / (right - left) - left / (right - left)
                where[good] = np.minimum(np.maximum(part, 0) * bars, bars - 1)
            elif len(used):
                where[good] = BINS // 2
            facts.update(where=where, all=np.bincount(where, minlength=BINS + 1)[:bars if high > low else BINS])
            self._hist[key] = facts
        facts = self._hist[key]
        if facts.get("stamp") is not self.passing:
            facts["passing"] = facts["all"] if self.passing.all() else np.bincount(facts["where"] + (BINS + 1) * self.passing, minlength=2 * BINS + 2)[BINS + 1:BINS + 1 + len(facts["all"])]
            facts["stamp"] = self.passing
        return facts

    def rounded(self, key, value, part, finer=1):
        """A value with as many digits as a place in the histogram has; *finer* = 10 for a tenth of that."""
        facts = self.histogram(key)
        low, high = facts["left"], facts["right"]
        if high <= low:
            return value
        step = abs(low * (high / low) ** part * math.log(high / low) / 200 if facts["log"] else (high - low) / 200) / finer
        value = round(value, -math.floor(math.log10(step)))
        return float(round(value)) if COLUMNS[key].whole and self.factor(key) == 1 else value

    def value_at(self, key, part, finer=1):
        """The value at a place 0..1 along the histogram, rounded to what a person can point at. The ends are open: ``None``."""
        facts = self.histogram(key)
        if part <= 0 or part >= 1 or facts["high"] <= facts["low"]:
            return None
        low, high = facts["left"], facts["right"]
        return self.rounded(key, low * (high / low) ** part if facts["log"] else low + (high - low) * part, part, finer)

    def part_of(self, key, value):
        """The reverse of :meth:`value_at`: where a value stands, 0..1."""
        facts = self.histogram(key)
        low, high = facts["left"], facts["right"]
        if not math.isfinite(value):
            return 0.0 if value < 0 else 1.0
        if high <= low:
            return 0.0 if value <= low else 1.0
        if facts["log"]:
            return min(1.0, max(0.0, math.log(max(value, low) / low) / math.log(high / low)))
        return min(1.0, max(0.0, (value - low) / (high - low)))

    def set_view(self, zoom="fit", at=None):
        """The part of the picture that a window shows: "fit", "1:1", "in", "out" or a factor, and the pixel (x, y) for the middle. The
        model only checks and keeps it (``wanted_view``): what is seen in the end depends on the size of the window."""
        text = str(zoom).strip().casefold()
        if text not in ("fit", "1:1", "in", "out"):
            factor = _number(text)
            if factor is None or not 0 < factor < 1000:
                raise ValueError("zoom is fit, 1:1, in, out or a factor such as 4, not %r" % (zoom,))
        if at is not None:
            pair = [_number(v) for v in (at.split(",") if isinstance(at, str) else at)]
            if len(pair) != 2 or None in pair or not (0 <= pair[0] <= self.shape[1] and 0 <= pair[1] <= self.shape[0]):
                raise ValueError("at is x,y inside of the picture (%d x %d pixels)" % (self.shape[1], self.shape[0]))
            at = tuple(pair)
        self.wanted_view = text, at

    # -- one line of text ----------------------------------------------------------------- #
    COMMANDS = ("where", "pattern", "names", "range", "limits", "select", "sort", "columns", "only", "gather", "hold", "known", "rule", "numbers", "regions", "look", "zoom", "layout")

    def run(self, text):
        """Do what one line says (see the top of this module) and answer with one sentence."""
        verb, _, rest = str(text).strip().partition(" ")
        verb, rest = verb.casefold(), rest.strip()
        if verb == "where":
            self.said(rest)
        elif verb == "names":
            return names_table(self).strip()
        elif verb == "pattern":
            area, _, way = rest.rpartition(" ")
            if way in fullseye_view_pattern.WAYS:
                before = self.pattern["text"] if self.pattern else None, list(self.columns)
                if area:
                    self.set_pattern(area)
                try:
                    self.by_pattern(way)
                except ValueError:
                    if area:
                        self.set_pattern(before[0])
                        self.columns = before[1]
                    raise
            else:
                self.set_pattern(rest)
        elif verb == "range":
            words = re.split(r"[\s,]+|\.\.", rest)
            if not words[0] or len(words) > 3:
                raise ValueError("range takes a column and two numbers: range area 200 800; - leaves one side open")
            numbers = [_number(w) for w in words[1:]] + [None, None]
            self.set_range(words[0], *numbers[:2])
        elif verb == "limits":
            self.set_limits(rest)
        elif verb == "select":
            self._select_text(rest)
        elif verb == "sort":
            if rest.casefold() in ("none", "off"):
                rest = "number"
            pairs = [p.split() for p in rest.casefold().replace(":", " ").split(",")]
            if len(pairs) > 2 or any(not p or len(p) > 2 or len(p) == 2 and p[1] not in ("asc", "desc", "up", "down") for p in pairs):
                raise ValueError("sort takes one or two columns, each with asc or desc: sort area desc, rect_length asc; sort none")
            pairs = [(p[0], p[-1] in ("desc", "down")) for p in pairs]
            self.sort(*pairs[0], then=pairs[1] if pairs[1:] else None)
        elif verb == "gather":
            self.gather = _switch(rest)
            self._changed(True)
        elif verb == "known":
            self.set_known("" if rest.casefold() in ("off", "none") else rest)
        elif verb == "hold":
            self.hold = _switch(rest)
            self._changed(False)
        elif verb == "rule":
            if rest.casefold() not in RULES:
                raise ValueError("rule is inside (whole regions) or touch, not %r" % rest)
            self.rule = rest.casefold()
            self._changed()
        elif verb == "columns":
            sign, names = (rest[0], rest[1:]) if rest[:1] in ("+", "-") else ("", rest)
            keys = self._keys(names)
            if sign == "+":
                keys = list(dict.fromkeys([*self.columns, *keys]))
            elif sign == "-":
                keys = [k for k in self.columns if k not in keys] or self.columns[:1]
            self.set_columns(keys)
        elif verb == "only":
            self.set_only(_only(rest))
        elif verb == "numbers":
            self.show_numbers = _one_of("numbers", {"yes": "on", "true": "on", "no": "off", "false": "off", "": "on"}.get(rest.lower(), rest), NUMBERS)
            self._changed()
        elif verb == "regions":
            self.drawn = _one_of("regions", rest, DRAWN)
            self._changed()
        elif verb == "look":
            self.select([_whole(rest)])
        elif verb == "zoom":
            words = rest.split()
            if not 1 <= len(words) <= 2:
                raise ValueError("zoom takes fit, 1:1, in, out or a factor, and perhaps the pixel for the middle: zoom 4 120,80")
            self.set_view(words[0], words[1] if len(words) > 1 else None)
        elif verb == "layout":
            if rest not in ("auto", "side", "below"):
                raise ValueError("layout is auto, side or below")
            self.layout = rest
            self._changed()
        else:
            raise ValueError("unknown command %r: use %s" % (verb, ", ".join(self.COMMANDS)))
        return self.sentence()

    def _select_text(self, rest):
        word = rest.casefold()
        if word in ("passing", "all"):
            return self.select_rows(self.passing if word == "passing" else np.ones(self.count, bool))
        if word in ("none", ""):
            return self.select_rows([])
        if word == "failed":
            return self.select_rows(~self.good)
        area = re.fullmatch(r"([+-]?)\s*area\s+(-?\d+)[\s,]+(-?\d+)[\s,]+(\d+)[\s,]+(\d+)(?:\s+(inside|touch))?", word)
        if area:
            sign, *box, rule = area.groups()
            return self.select_area(*map(int, box), {"+": "add", "-": "remove"}.get(sign, "set"), rule)
        how = {"+": "add", "-": "remove"}.get(word[:1], "set")
        return self.select([_whole(w) for w in re.split(r"[\s,;]+", word.lstrip("+- ")) if w], how)

    # -- facts and sentences ---------------------------------------------------------------- #
    def describe(self):
        counts = self.counts()
        height, width = self.shape
        return {"size": [width, height], "room": [width + max(width, round(1.2 * height)), height], "type": "%d regions" % self.count, "note": self.sentence(), "counts": counts,
                "columns": list(self.columns), "units": {k: self.unit_of(k) for k in self.columns if self.unit_of(k)},
                "sort": self.sort_text(), "numbers": self.show_numbers, "regions": self.drawn,
                **({"where": self.whole_condition()} if self.condition or self.known else {}), **({"limits": self.limits_text()} if self.limits else {}),
                "repeat": self.repeat()}

    def without_value(self):
        """``[(key, count)]``: features of the condition that some regions do not have. These regions do not meet it."""
        words = self.condition.columns
        lost = [(k, int(np.count_nonzero(np.isnan(self.value(k))))) for k in self.keys if k in words]
        return [(k, n) for k, n in lost if n]

    def sentence(self):
        """What the window says, for an AI model."""
        if not self.count:
            return "The picture (%d x %d pixels) has no regions." % (self.shape[1], self.shape[0])
        counts, first = self.counts(), next((k for k in self.columns if k in ("area", "rect_length", "mean")), self.columns[0])
        parts = ["%d region%s" % (self.count, "" if self.count == 1 else "s")]
        if self.condition:
            parts.append("%d of %d meet %s" % (counts["passing"], self.count, self.condition))
            parts += ["%d have no %s" % (n, k) for k, n in self.without_value()]
        if self.pattern is not None:
            words = self.pattern["text"]
            parts.append("reference area: %s (%d pixels)" % (words if len(words) <= 80 else words[:77] + "...", self.pattern["mask"].sum()))
        if self.limits:
            parts.append("%d pass and %d fail the limits %s" % (self.count - counts["failed_limits"], counts["failed_limits"], self.limits_text()))
        facts = self.statistics(first)
        if facts["n"]:
            unit = self.unit_of(first)
            parts.append("average %s%s %s%s (%s to %s)" % (first, " of those that meet it" if self.condition else "", self.text(first, facts["mean"]),
                                                        " " + unit if unit else "", self.text(first, facts["min"]), self.text(first, facts["max"])))
        if counts["selected"]:
            parts.append("selected: %s" % self.selection_text())
        return "; ".join(parts + self.dropped) + "."

    def selection_text(self, most=8):
        numbers = self.numbers[self.selected]
        return ", ".join(map(str, numbers[:most].tolist())) + (" and %d more" % (len(numbers) - most) if len(numbers) > most else "")

    def marked(self):
        """What the person has selected, in the words of the service: a point or an area, and what is there."""
        rows = np.flatnonzero(self.selected)
        if not len(rows):
            return self.selection_facts() if self.frame is not None else None
        if len(rows) == 1:
            i = int(rows[0])
            facts = ["%s %s%s" % (k, self.text(k, float(self.shown(k)[i])), " " + self.unit_of(k) if self.unit_of(k) else "") for k in self.columns[:4]]
            return {**self.selection_facts(), "point": [round(float(self._pixels["x"][i])), round(float(self._pixels["y"][i]))],
                    "value": "region %d: %s" % (self.numbers[i], ", ".join(facts))}
        x, y = self._pixels["box_x"][rows], self._pixels["box_y"][rows]
        right, bottom = (x + self._pixels["box_w"][rows]).max(), (y + self._pixels["box_h"][rows]).max()
        return {**self.selection_facts(), "area": [int(x.min()), int(y.min()), int(right - x.min()), int(bottom - y.min())], "value": "regions %s" % self.selection_text()}

    def limits_text(self):
        return ", ".join("%s %s..%s" % (k, "" if low == -math.inf else number_text(low), "" if high == math.inf else number_text(high))
                         for k, (low, high) in self.limits.items())

    def repeat(self, form="cli"):
        """The condition, limits and scale as a command for the next picture. *form*: cli or python."""
        options = {}
        if self.picture is not None:
            options["image"] = "PICTURE"
        if self.unit != "px" or self.scale != 1:
            options.update(scale=self.scale, unit=self.unit)
        if self.pattern is not None:
            options["pattern"] = self.pattern["text"]
        if self.condition:
            options["where"] = self.whole_condition()
        if self.limits:
            options["limits"] = self.limits_text()
        if form == "python":
            inside = ", ".join("%r: %s" % (k, "picture" if k == "image" else repr(v)) for k, v in options.items())
            return 'fullseye.show(labels, kind="features", options={%s})' % inside
        if form != "cli":
            raise ValueError("form is cli or python, not %r" % (form,))
        return "fullseye show LABELS --kind features" + "".join(' --set "%s=%s"' % (k, v) for k, v in options.items())

    def kept(self):
        """The label image with only the regions that meet the condition, with their old numbers."""
        table = np.zeros(self.count + 1, self.numbers.dtype)
        table[1:][self.passing] = self.numbers[self.passing]
        return table[self.index if self.layers is None else top_of(self.layers, self._pixels["area"], self.passing)]

    def labels(self):
        """The label image as it was given; regions that overlap come in layers (layer, height, width)."""
        return np.concatenate([np.zeros(1, self.numbers.dtype), self.numbers])[self.index if self.layers is None else self.layers]

    # -- files ---------------------------------------------------------------------------- #
    def _chosen(self, rows):
        """The rows for a file, in the order of the table. What the table hides at the moment (``only``) makes no difference."""
        if rows == "all":
            return np.arange(self.count)
        order = self._sorted_rows()
        return order[(self.selected if rows == "selected" and self.selected.any() else self.passing)[order]]

    def heads(self, columns=None):
        return [k + (" [%s]" % self.unit_of(k) if self.unit_of(k) else "") for k in (columns or self.columns)]

    def apart(self, stop):
        """A copy that another thread may write to a file while this one changes. *stop* is asked now and then and may raise."""
        twin = copy.copy(self)
        twin.selected, twin._stop = self.selected.copy(), stop
        return twin

    _stop = None
    STEP = 20_000                                                # rows between two questions whether to go on

    def _parts(self, chosen):
        for start in range(0, len(chosen), self.STEP):
            if self._stop is not None:
                self._stop(start / len(chosen))
            yield chosen[start:start + self.STEP]

    def to_text(self, separator=",", rows="passing", columns=None, decimal="."):
        """CSV (or with a tab what spreadsheets take from the clipboard). *rows*: passing, selected (all passing when none is) or all.
        *columns*: names or a set; those of the table when left out. Numbers have full precision, regions without a value an empty cell."""
        columns = self._keys(columns) if columns is not None else self.columns
        chosen = self._chosen(rows)
        space = io.StringIO(newline="")
        writer = csv.writer(space, delimiter=separator, lineterminator="\r\n" if separator == "\t" else "\n")
        writer.writerow(["number"] + (["result"] if self.limits else []) + self.heads(columns))
        values = {key: self.shown(key) for key in columns}
        for some in self._parts(chosen):
            parts = [list(map(str, self.numbers[some].tolist()))]
            if self.limits:
                parts.append(np.where(self.good[some], "pass", "fail").tolist())
            for key in columns:
                texts = ["" if v != v else number_text(v) for v in values[key][some].tolist()]
                parts.append([t.replace(".", decimal) for t in texts] if decimal != "." else texts)
            writer.writerows(zip(*parts))
        return space.getvalue()

    def to_json(self, rows="passing", columns=None):
        columns = self._keys(columns) if columns is not None else self.columns
        chosen = self._chosen(rows)
        facts = {"kind": KIND, "picture": [self.shape[1], self.shape[0]], "scale": self.scale, "unit": self.unit, "counts": self.counts(),
                 "where": self.whole_condition(), "limits": {k: [None if math.isinf(v) else v for v in pair] for k, pair in self.limits.items()},
                 "units": {k: self.unit_of(k) for k in columns}, "statistics": {k: self.statistics(k) for k in columns},
                 "regions": [self.row(i, columns) for some in self._parts(chosen) for i in some.tolist()]}
        return json.dumps(facts, ensure_ascii=False, allow_nan=False)

    def save(self, path, rows="passing", columns=None):
        """Write .csv, .tsv, .json or .png (the picture with the numbered outlines), completely or not at all."""
        path = os.path.abspath(os.path.expanduser(os.fspath(path)))
        ext = os.path.splitext(path)[1].lower()
        if ext == ".csv":
            data = self.to_text(",", rows, columns).encode("utf-8-sig")      # the mark lets Excel read mm² and µm
        elif ext == ".tsv":
            data = self.to_text("\t", rows, columns).encode("utf-8-sig")
        elif ext == ".json":
            data = self.to_json(rows, columns).encode("utf-8")
        elif ext == ".png":
            space = io.BytesIO()
            self.to_image().save(space, "PNG")
            data = space.getvalue()
        else:
            raise ValueError("%s is not a format for this window: use %s" % (ext or "a name without an ending", ", ".join(SAVES)))
        write_whole(path, data)

    def to_image(self):
        """The picture with the outlines and numbers as a Pillow image: regions that fail the condition are pale, those outside of the limits red."""
        from PIL import Image, ImageDraw, ImageFont

        height, width = self.shape
        times = max(1, min(8, 900 // max(height, width)))
        base = self.grey8()
        base = np.repeat(base[:, :, None], 3, 2) if base.ndim == 2 else base[:, :, :3]
        base = np.repeat(np.repeat(base, times, 0), times, 1)
        selected = self.seen_selection()
        states, chosen, marks = np.concatenate([[0], self.states()]), np.concatenate([[False], selected]), []
        if self.drawn == "off":                                  # as in the window: only what is selected is drawn
            states[~chosen] = 0
        for layer in self.index[None] if self.layers is None else self.layers:
            index = np.repeat(np.repeat(layer, times, 0), times, 1)
            state = states[index]
            edge = np.zeros(index.shape, bool)
            for a, b in ((edge[1:], index[1:] != index[:-1]), (edge[:-1], index[1:] != index[:-1]), (edge[:, 1:], index[:, 1:] != index[:, :-1]),
                         (edge[:, :-1], index[:, 1:] != index[:, :-1])):
                a |= b
            base = np.where((state == 2)[:, :, None], base // 4 + 130, base).astype(np.uint8)
            if self.layers is not None:                          # where regions overlap the colour is stronger
                inside = state == 1
                base[inside] = (base[inside] * 0.8 + np.array(self.mark) * 0.2).astype(np.uint8)
            for code, colour in enumerate((STATE_COLOURS[0], self.mark, *STATE_COLOURS[2:])):
                base[edge & (state == code) & (index > 0)] = colour
            if self.unknown.any() and self.drawn != "off":
                base[edge & np.concatenate([[False], self.unknown])[index]] = UNKNOWN_COLOUR
            marks.append(edge & chosen[index])
        for mark in marks:                                       # last: a selected region is seen whole, also below others
            base[mark] = SELECTED_COLOUR
        picture = Image.fromarray(base)
        if self.count and (self.show_numbers != "off" or selected.any()):
            pen, size = ImageDraw.Draw(picture), max(12, min(base.shape[:2]) // 60)
            font = ImageFont.load_default(size)
            unknown = self.unknown
            for i in np.argsort(-self._pixels["area"], kind="stable")[:2000].tolist():
                x, y, wide, high = (v * times for v in self.box(i))
                text = str(self.numbers[i]) + "?" * int(unknown[i])
                if (self.show_numbers != "off" or selected[i]) and pen.textlength(text, font) < wide and size < high:
                    pen.text(((self._pixels["x"][i] + 0.5) * times, (self._pixels["y"][i] + 0.5) * times), text, "white" if self.passing[i] else "#d0d0d0",
                             font, "mm", stroke_width=2, stroke_fill="black")
        return picture

    unmarked = False                                             # the window does not show what is selected

    def seen_selection(self):
        """The selected regions, as far as they are marked in the picture."""
        return np.zeros(self.count, bool) if self.unmarked else self.selected

    @property
    def mark(self):
        """The colour of the outlines: the usual blue, or in a colour picture the one that is found least in it, so that it is not lost there."""
        if "mark" not in self._hist:
            self._hist["mark"] = mark_for(self.picture)
        return self._hist["mark"]

    def states(self):
        """One code per region: 1 meets the condition, 2 does not (pale), 3 meets it but lies outside of the limits."""
        return np.where(self.passing, np.where(self.good, 1, 3), 2).astype(np.uint8)

    def grey8(self):
        """The picture as shown, 8 bit. Without a picture the regions are light on dark."""
        if self.picture is None:
            return np.where(self.index > 0, np.uint8(150), np.uint8(40))
        from fullseye_view_widget import eight_bit
        return eight_bit(self.picture, {k: v for k, v in self.meta.items() if k != "labels"})


#: Colours for outlines. Magenta is what is selected, red what lies outside of the limits, orange what is unknown.
MARKS = ((86, 182, 232), (255, 214, 10), (60, 235, 90))


def _lab(rgb):
    v = np.asarray(rgb, float) / 255
    v = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
    x = v @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]) / np.array([0.9505, 1.0, 1.089])
    f = np.where(x > 0.008856, np.cbrt(x), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def mark_for(picture):
    """The colour of ``MARKS`` that the fewest pixels come near to (CIELAB); the blue stays unless another one is clearly better."""
    if picture is None or picture.ndim != 3 or picture.shape[2] < 3 or not picture.size:
        return MARKS[0]
    step = max(1, int(math.sqrt(picture.shape[0] * picture.shape[1] / 20000)))
    part = picture[::step, ::step, :3].reshape(-1, 3)
    top = float(np.iinfo(part.dtype).max) if part.dtype.kind in "ui" else 1.0
    seen = _lab(np.clip(np.nan_to_num(part.astype(float) / top), 0, 1) * 255)
    near = [float(np.mean(np.clip(1 - np.linalg.norm(seen - _lab(c), axis=1) / 60, 0, 1))) for c in MARKS]
    best = int(np.argmin(near))
    return MARKS[best] if near[best] < near[0] - 0.02 else MARKS[0]


UNKNOWN_COLOUR = (255, 140, 0)                                   # neither good nor bad: with a question mark at its number
STATE_COLOURS = ((0, 0, 0), (86, 182, 232), (150, 150, 150), (240, 100, 106))       # background, passes, pale, outside of the limits
SELECTED_COLOUR = (224, 64, 251)


# --------------------------------------------------------------------------- #
# small things
# --------------------------------------------------------------------------- #
def parse_limits(text):
    """``area 200..800, circularity 0.8..`` as a dict."""
    limits = {}
    for part in filter(None, (p.strip() for p in re.split(r"[,;]", text))):
        found = re.fullmatch(r"(\w+)\s*[:=]?\s+(\S*?)\s*\.\.\s*(\S*)", part) or re.fullmatch(r"(\w+)\s*[:=]\s*(\S*?)\s*\.\.\s*(\S*)", part)
        if not found or not (found[2] or found[3]):
            raise ValueError("limits look like area 200..800, circularity 0.8.. (one side may stay open), not %r" % part)
        limits[found[1]] = tuple(_number(v) if v else None for v in found.groups()[1:])
    return limits


def _number(text):
    if text in ("", "-", "*"):
        return None
    try:
        number = float(text)
    except ValueError:
        number = math.nan
    if math.isnan(number):
        raise ValueError("%r is no number" % text)
    return number


def _whole(text):
    if not re.fullmatch(r"\d{1,20}", str(text)):
        raise ValueError("a region is called by its number, not by %r; also: passing, failed, all, none, area x,y,width,height" % text)
    return int(text)


def _one_of(name, value, words):
    if str(value).strip().casefold() not in words:
        raise ValueError("%s takes %s, not %r" % (name, " or ".join(words), value))
    return str(value).strip().casefold()


def _switch(value):
    word = str(value).strip().casefold()
    if word in ("on", "true", "yes", "1", ""):
        return True
    if word in ("off", "false", "no", "0"):
        return False
    raise ValueError("on or off, not %r" % (value,))


def _only(value):
    return "selected" if str(value).strip().casefold() == "selected" else _switch(value)


def _plain(value):
    value = float(value)
    return None if not math.isfinite(value) else int(value) if value.is_integer() and abs(value) < 2 ** 53 else value


def write_whole(path, data):
    """A file is there completely or not at all: a temporary file beside it, then a rename."""
    from defs_io import _open_temporary
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        raise FileNotFoundError("no folder %s" % folder)
    handle, temporary = _open_temporary(prefix=".fullseye-", dir=folder)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        if os.name != "nt":
            mask = os.umask(0)
            os.umask(mask)
            os.chmod(temporary, 0o666 & ~mask)
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise
