# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A chart of measured values (:func:`fullseye.plot`) in a small window over a picture. No Qt.

It is kept as a chart, not as a drawing: it is drawn new for every width, so its letters keep their size, and a click on a point finds the rows. The rows that
are selected belong to the chart itself, so the small window, the large one and every file show the same.

``{"scene": plot}`` or ``{"scene": {"plot": values, "kind": "individuals", "select": "marked"}}``; what is not ``select`` goes to :func:`fullseye.plot`.
With ``regions=`` (a label image of the size of the picture) every row has its place in the picture; a chart that was made with ``image=`` and ``regions=`` knows
them already.
"""
from __future__ import annotations

import base64
import binascii
import copy
import math
import zlib

import numpy as np

from fullseye_view_tips import cut, like
from fullseye_view_chart_draw import Scene

SIZE = 380, 250                                                  # as it likes to be, with letters of EM pixels
EM, LEAST = 11.0, (260, 200)                                     # smaller than this it is drawn like this and reduced
EDGE = 1.4                                                       # where fullseye_plot_draw writes the names of the vertical axes, in letters
SHORT = {"moving range": "MR", "subgroup mean": "X̄", "subgroup range": "R", "weighted mean": "EWMA", "sum above": "CUSUM"}
MOST_LABELS = 200_000_000


def measured(value):
    """The chart that a block ``{"scene": ...}`` means, or ``None`` when it is another drawing."""
    import fullseye_plot as fp
    if isinstance(value, Measured):
        return value
    if isinstance(value, fp.Plot):
        return Measured(value)
    if not isinstance(value, dict) or "plot" not in value:
        return None
    words = dict(value)
    given, rows = words.pop("plot"), words.pop("select", None)
    if isinstance(given, dict) and "meta" in given:              # from a file or another process
        if words:
            raise ValueError("a chart that is finished takes only select, not %s" % ", ".join(sorted(map(str, words))))
        made = _read(given)
    else:
        if words.get("regions") is not None and words.get("image") is None:
            words["image"] = "window:"                           # the picture under the small window
        made = Measured(given if isinstance(given, fp.Plot) and not words else fp.plot(given, **words))
    if rows is not None:
        made.choose(rows)
    return made


class Measured:
    """A chart, what is selected in it, and the places of its rows in the picture (``regions``: label image and boxes, or ``None``)."""

    size = SIZE

    def __init__(self, plot):
        from fullseye_plot_draw import View
        self.plot, self.regions, pictures = copy.copy(plot), None, plot.pictures
        if pictures is not None and pictures["kind"] in ("linked", "regions") and pictures["arrays"]:
            arrays = pictures["arrays"]
            self.regions = _places(arrays[0] if pictures["kind"] == "linked" else arrays[3] if len(arrays) > 3 else arrays[1], plot.values.size)
        self.plot.pictures = None if self.regions is None else {"kind": "linked", "arrays": list(self.regions), "paths": [], "per": 1, "numbers": pictures["numbers"],
                                                                 "window": "window:"}
        self.view, self._drawn = View(self.plot), {}

    def fits(self, picture):
        """Are the places those of a picture of this size (width, height)?"""
        return self.regions is not None and self.regions[0].shape == (picture[1], picture[0])

    # -- the selection ----------------------------------------------------------------- #
    @property
    def rows(self):
        return self.view.rows

    def choose(self, rows):
        """*rows*: whole numbers from 0, or "marked"."""
        if isinstance(rows, str):
            if rows != "marked":
                raise ValueError("select is a list of rows (from 0) or \"marked\", not %r" % rows)
            rows = self.view.marked_rows()
        rows = np.atleast_1d(np.asarray(rows if len(np.shape(rows)) == 0 or len(rows) else [], None if len(np.shape(rows)) == 0 or len(rows) else np.int64))
        if rows.dtype.kind not in "iu" or rows.ndim != 1 or rows.size and not (0 <= rows.min() and rows.max() < self.plot.values.size):
            raise ValueError("select holds whole numbers from 0 to %d, or is \"marked\"" % (self.plot.values.size - 1))
        self.view.select(rows)

    def facts(self):
        """For the AI: what the chart says, and what is selected."""
        chosen = self.view.selection()
        return {"plot": self.view.sentence(), **({"selected": chosen} if chosen else {})}

    # -- the drawing ------------------------------------------------------------------- #
    def fitted(self, width, most, em=EM):
        """``(width, height)`` of the drawing and how much it is reduced, for a column of *width* and at most *most* high."""
        least = [v * em / EM for v in LEAST]
        high = max(least[1], min(most, width * SIZE[1] / SIZE[0] + 20 * em / EM))
        size = max(math.ceil(least[0]), math.floor(width)), max(math.ceil(least[1]), math.floor(high))
        return size, min(1.0, width / size[0], max(24, most) / size[1])

    def _made(self, size, em, measure=None):
        """The drawing and where its scales are. *measure*: of the font that will be painted, else that of a file."""
        import studio_theme
        from fullseye_view_chart_model import Look
        from fullseye_view_insets_model import clean
        from fullseye_view_widget import language
        key = tuple(size), em, studio_theme.current_name() != "panel", language(), self.rows.tobytes(), measure
        if key not in self._drawn:
            if len(self._drawn) > 12:
                self._drawn.clear()
            view, look = self.view, Look(key[2], key[3], em, measure)
            raw = view.draw(int(size[0]), int(size[1]), look, evidence=False)
            raw.extend(view.draw_over(look, quiet=True))
            raw = [s if s[0] != "text" or not s[8] or abs(s[1] - EDGE * em) > .01 else self._short(s, look) for s in raw]
            scene = Scene(int(size[0]), int(size[1]), look.ground)
            scene.extend(s if s[0] != "text" else (*s[:3], like(s[3], clean(s[3])), *s[4:]) for s in raw)
            self._drawn[key] = scene, view.frame
        return self._drawn[key]

    def _short(self, shape, look):
        """The name of a vertical axis that was cut (``movi…``): without its unit, or the letters that quality charts have for it."""
        if not shape[3].endswith("…"):
            return shape
        from fullseye_plot_draw import quantity_text
        from fullseye_plot_words import word
        place = min(self.view.frame["panels"], key=lambda p: abs(p["box"][1] + p["box"][3] / 2 - shape[2]))
        panel = self.plot.fig["panels"][place["panel"]]
        name, unit = panel.get("axis") or panel["name"], " [%s]" % self.plot.unit if self.plot.unit else ""
        whole = quantity_text(self.plot, look.lang, name) if name in ("value", "mean", "sum") else word(name, look.lang) + unit
        letters = SHORT.get(panel["name"], "")
        for text in (whole, whole[:-len(unit)] if unit and whole.endswith(unit) else "", letters + unit if letters else "", letters):
            if text and look.measure(text, look.em) <= place["box"][3] + look.em:
                return (*shape[:3], cut(text, whole), *shape[4:])
        return shape

    def scene(self, size=SIZE, em=EM, measure=None):
        return self._made(size, em, measure)[0]

    def at(self, x, y, size=SIZE, em=EM, measure=None):
        """``(rows, lines that tell it)`` of the point or bar under a place of the drawing, or ``None``."""
        from fullseye_view_widget import language
        view = self.view
        view.frame = self._made(size, em, measure)[1]
        found = view.at(x, y)
        return found and (list(found[3:]) or view.rows_of_items([found[1]]).tolist(), view.tell(found, language()))

    def spot(self, row, size=SIZE, em=EM, measure=None):
        """Where a row stands in the drawing, or ``None``."""
        import fullseye_plot_groups as grouped
        view, frame = self.view, self._made(size, em, measure)[1]
        if not frame["panels"]:
            return None
        place, value = frame["panels"][0], float(self.plot.values[row])
        mark = self.plot.fig["panels"][0]["marks"][0]
        item = int(mark["of"][row])
        if item < 0 or not math.isfinite(value):
            return None
        if self.plot.kind == "capability":
            x, y = view.to_x(place, float(mark["edges"][item:item + 2].mean())), view.to_y(place, float(mark["y"][item]))
        elif self.plot.kind in grouped_kinds():
            x, y = view.to_x(place, item + 1), view.to_y(place, float(mark["y"][item]) if mark["shape"] == "pareto" else value)
            if mark["shape"] != "pareto":
                rows, xs, ys = grouped.spots(view, place, mark, em)
                there = np.nonzero(rows == row)[0]
                if there.size:
                    x, y = float(xs[there[0]]), float(ys[there[0]])
        else:
            heights = [float(m["y"][item]) for m in self.plot.fig["panels"][0]["marks"] if m["shape"] == "points"]
            heights = [h for h in heights if math.isfinite(h)]
            if not heights:
                return None
            x, y = view.to_x(place, item + 1), view.to_y(place, max(heights, key=abs) if len(heights) > 1 else heights[0])
        left, top, w, h = place["box"]
        return (float(x), float(y)) if left - 1 <= x <= left + w + 1 and top - 1 <= y <= top + h + 1 else None

    # -- as JSON ----------------------------------------------------------------------- #
    def out(self):
        import fullseye_plot as fp
        item = fp.pack(self.plot)
        meta = {k: v for k, v in item["meta"].items() if k not in ("note", "source", "link", "pictures")}
        one = {"meta": meta, "values": [None if math.isnan(v) else v for v in self.plot.values.tolist()]}
        if self.regions is not None:
            labels = np.ascontiguousarray(self.regions[0], "<i4")
            one["regions"] = {"size": [labels.shape[1], labels.shape[0]], "numbers": [int(n) for n in self.plot.pictures["numbers"]],
                              "zlib": base64.b64encode(zlib.compress(labels.tobytes(), 6)).decode("ascii")}
        return {"plot": one, **({"select": self.rows.tolist()} if self.rows.size else {})}


def grouped_kinds():
    from fullseye_plot import GROUPED
    return GROUPED


def _places(labels, count):
    """Labels from 1 to *count*, and the box x0, y0, x1, y1 of each."""
    from scipy.ndimage import find_objects
    labels, boxes = np.asarray(labels).astype(np.int32), np.zeros((count, 4), np.int64)
    for i, box in enumerate(find_objects(labels, count)):
        if box is not None:
            boxes[i] = box[1].start, box[0].start, box[1].stop, box[0].stop
    return labels, boxes


def _read(given):
    """A chart from its JSON; it may come from a file of somebody else."""
    import fullseye_plot as fp
    try:
        meta = dict(given["meta"], pictures=None)
        values = np.array([math.nan if v is None else v for v in given["values"]], np.float64)
        made, places = fp.from_item({"meta": meta, "arrays": [values]}), given.get("regions")
        if places is not None:
            (w, h), numbers = places["size"], places["numbers"]
            if not all(isinstance(v, int) and v > 0 for v in (w, h)) or 4 * w * h > 4 * MOST_LABELS or len(numbers) != values.size:
                raise ValueError("its regions do not fit")
            raw = zlib.decompressobj().decompress(base64.b64decode(places["zlib"], validate=True), 4 * w * h + 1)
            if len(raw) != 4 * w * h:
                raise ValueError("its regions do not fit")
            labels = np.frombuffer(raw, "<i4").reshape(h, w)
            if labels.min() < 0 or labels.max() > values.size:
                raise ValueError("its regions do not fit")
            made.pictures = {"kind": "linked", "arrays": [labels], "numbers": [int(n) for n in numbers]}
        return Measured(made)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, binascii.Error, zlib.error) as exc:
        raise ValueError("a chart in the insets cannot be read: %s" % exc) from None
