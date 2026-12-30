# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Drawing and touching a :class:`fullseye_plot.Plot`: from its numbers to shapes, and from a place in the drawing back to the rows. No Qt.

:class:`View` is the state of a window: what is selected, where the mouse is, which part of the horizontal axis is seen. ``frame`` keeps the
two scales of every panel, so that a test (or a program) can turn a drawn place back into the value.
"""
from __future__ import annotations

import math
import re

import numpy as np

from fullseye_view_tips import Cut
import fullseye_plot_groups as grouped
import fullseye_plot_more as more
from fullseye_plot import FAMILIES, GROUPED, KINDS, MORE, REASONS, RULE_NUMBERS, _some, reasons_of
from fullseye_plot_words import word
from fullseye_view_chart_draw import Scene, axis_fraction, tick_texts, ticks
from fullseye_view_chart_model import Look
from fullseye_view_chart_words import decimal

ALERT = {True: "#FF7A33", False: "#C23B00"}
FACT_WORDS = ("mean", "sigma overall", "sigma within", "outside", "outside if normal %")


def number_text(value, lang="en", digits=4):
    """A number with *digits* that count."""
    if value is None:
        return "–"
    if isinstance(value, tuple):
        return " … ".join(number_text(v, lang, 3) for v in value)
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    text = "%.*g" % (digits, value)
    if "e" not in text and value and abs(value) < 10 ** digits:  # 1.4 -> 1.400: as many digits as were counted
        text = "%.*f" % (max(0, digits - 1 - math.floor(math.log10(abs(float(text))))), float(text))
    return decimal(text.replace("-", "−"), lang)


def heading(plot, lang="en"):
    return " · ".join(t for t in (word(plot.kind, lang), plot.title) if t)


def quantity_text(plot, lang, fallback="value"):
    name = plot.quantity or word(fallback, lang)
    return "%s [%s]" % (name, plot.unit) if plot.unit else name


def limit_text(plot, panel, level, lang="en"):
    """The number of a limit, the same in every size and file: with so many digits that it stands on the right side of every value beside it. A value that is
    marked for being above the limit is never below the number that is written there."""
    def last(at):
        return float(np.asarray(at)[np.isfinite(at)][-1]) if np.ndim(at) else float(at)
    levels = [lv for lv in panel["levels"] if lv["name"] and not (lv.get("across") and plot.kind != "capability")] or [level]
    rows = plot.kind == "capability" or plot.kind in GROUPED
    marks = [plot.values] if rows else [np.asarray(m["y"], np.float64) for m in panel["marks"]]
    every = np.concatenate([np.ravel(m) for m in marks] + [[last(lv["at"])] for lv in levels])
    every = every[np.isfinite(every)]
    span = float(np.ptp(every)) or abs(float(every[0])) or 1.0
    least = max(0, min(9, 2 - math.floor(math.log10(1.3 * span))))

    def right(digits):
        for lv in levels:
            at = last(lv["at"])
            beside = [m[np.nonzero(np.isfinite(lv["at"]))[0][-1:]] for m in marks] if np.ndim(lv["at"]) else marks        # a limit that grows: at its last point
            values = np.concatenate([np.ravel(m) for m in beside])
            values = values[np.isfinite(values) & (np.abs(values - at) > 1e-9 * span)]
            if (np.sign(values - at) != np.sign(values - round(at, digits))).any():
                return False
        return True
    digits = next((d for d in range(least, min(9, least + 4) + 1) if right(d)), least)
    return decimal(("%.*f" % (digits, last(level["at"]))).replace("-", "−"), lang)


class View:
    """What is seen of a plot, and what is selected in it."""

    HELP = ("select 3,18 (numbers as in the chart), select + 9, select - 9, select marked, select LOW..HIGH, select group NAME, select series NAME, clear, zoom LOW HIGH or fit, "
            "view %s, numbers" % " or ".join(KINDS))

    def __init__(self, plot):
        self.plot, self.rows, self.zoomed = plot, np.zeros(0, np.int64), None
        self.pointer = self._drag = None
        self.frame, self.hidden = {}, frozenset()

    @property
    def by_rows(self):
        """Does a number in the chart mean a row of the data (else a point or a subgroup)?"""
        return self.plot.kind == "capability" or self.plot.kind in GROUPED + MORE

    # -- selection -------------------------------------------------------------------------- #
    def select(self, rows, how="set"):
        rows = np.unique(np.asarray(rows, np.int64))
        rows = rows[(rows >= 0) & (rows < self.plot.values.size)]
        self.rows = {"set": lambda: rows, "add": lambda: np.union1d(self.rows, rows), "remove": lambda: np.setdiff1d(self.rows, rows),
                     "turn": lambda: np.setxor1d(self.rows, rows)}[how]()

    def rows_of_items(self, items):
        """The rows of points (or subgroups, or bars) of the chart."""
        return np.nonzero(np.isin(self._of(), items))[0]

    def _of(self):
        return self.plot.fig["panels"][0]["marks"][0]["of"]

    def items(self, rows=None):
        """The points or bars that the rows belong to."""
        found = np.unique(self._of()[self.rows if rows is None else rows])
        return found[found >= 0]

    def marked_rows(self):
        plot = self.plot
        if plot.kind == "capability":
            return plot.fig["bad"]
        if plot.kind in GROUPED:
            return np.array(sorted({o["row"] for o in plot.outside}), np.int64)
        return self.rows_of_items(sorted({o["row"] for o in plot.outside}))

    def selection(self):
        """Facts about the selection, or ``None``."""
        if not self.rows.size:
            return None
        rows, plot = self.rows, self.plot
        items = self.items()
        if plot.kind in MORE:                                    # the rows of the table, and which of its numbers
            r, c = np.divmod(rows, plot.fig["cells"].shape[1])
            out = {"rows": plot.data_rows(rows).tolist(), "numbers": (rows + 1).tolist(), "values": [None if math.isnan(v) else v for v in plot.values[rows].tolist()], "x": "row",
                   "names": [plot.fig["names"][i] for i in plot.data_rows(rows)], "cells": np.stack([r, c], 1).tolist(),
                   "labels": [" · ".join(t for t in (" ".join(plot.fig["names"][i].split()), " ".join(plot.fig["series"][j].split())) if t) for i, j in zip(r[:12], c[:12])]}
            if len(plot.fig["series"]) > 1:
                out["series"] = [plot.fig["series"][i] for i in np.unique(c)]
            if plot.pictures and plot.pictures["numbers" if plot.pictures["kind"] == "linked" else "kind"] is not None:
                out["pictures"] = self.picture_places(rows)
            return out
        numbers = rows + 1 if self.by_rows else items + 1
        out = {"rows": rows.tolist(), "numbers": numbers.tolist(), "values": [None if math.isnan(v) else v for v in plot.values[rows].tolist()],
               "x": plot.fig["x"]}
        if plot.kind in GROUPED:
            out["groups"], out["x"] = [plot.fig["names"][i] for i in items], "row"
        elif plot.fig["names"]:
            out["names"] = [plot.fig["names"][i] for i in items]
        elif plot.options_names and len(plot.options_names) == plot.values.size:
            out["names"] = [plot.options_names[i] for i in rows]
        if plot.pictures and plot.pictures["numbers" if plot.pictures["kind"] == "linked" else "kind"] is not None:
            out["pictures"] = [p for p in self.picture_places(rows)]
        return out

    def picture_places(self, rows):
        """Which pictures belong to the values: file names, numbers of the list, or numbers of the regions."""
        p, rows = self.plot.pictures, self.plot.data_rows(rows)
        if p["kind"] != "images":
            return [p["numbers"][r] for r in rows]
        return [p["paths"][i] or i for i in dict.fromkeys(int(r) // p["per"] for r in rows)]

    # -- drawing ---------------------------------------------------------------------------- #
    def whole(self, width, height, dark=False, lang="en", em=None, evidence=False):
        """Everything in one scene, for a file."""
        if not (isinstance(width, (int, np.integer)) and isinstance(height, (int, np.integer)) and 160 <= width <= 20000 and 120 <= height <= 20000):
            raise ValueError("size: expected a width from 160 and a height from 120 to 20000, got %r x %r" % (width, height))
        look = Look(dark, lang, em or max(11.0, min(20.0, min(width / 62, height / 36))))
        if not dark:                                             # the paper of a report
            look.ground = "#ffffff"
        frame, pointer = self.frame, self.pointer
        self.pointer = None
        try:
            scene = self.draw(width, height, look, evidence=evidence)
            scene.extend(self.draw_over(look, quiet=True))
            return scene
        finally:
            self.last, self.frame, self.pointer = self.frame, frame, pointer

    def draw(self, width, height, look, band=0.0, evidence=True):
        """The chart without what moves. *band*: height left free at the top for the buttons of the window."""
        scene = self._draw(width, height, look, band, evidence)
        if "cells of pixels" in self.frame:                      # known only now that there is a size: cells share a pixel, and the figure says so
            scene = self._draw(width, height, look, band, evidence, [("cells smaller than a pixel",)])
        if self.plot.kind in MORE and not self.frame["panels"]:
            scene = self._draw(width, height, look, band, evidence, compact=True)
        return scene

    def _draw(self, width, height, look, band, evidence, seen=(), compact=False):
        plot, em = self.plot, look.em
        fig = plot.fig
        scene = Scene(max(1, width), max(1, height), look.ground)
        self.frame = {"size": (width, height), "look": look, "panels": [], "evidence": None}
        if width < 160 or height < 120:
            return scene
        if compact:
            # 狭いときは説明より作図を優先 / Reserve room for marks before adding any text.
            self.frame["compact"] = True
            edge = min(em * 0.9, width * 0.05, height * 0.05)
            top = max(band, 0) + edge
            if height - top >= em * 5:
                scene.text(edge, top + em * 0.6, look.fit(heading(plot, look.lang), width - 2 * edge, em * 1.15), look.text, em * 1.15, bold=True)
                top += em * 1.65
            self._panels(scene, look, edge, top, width - edge, height - edge)
            return scene
        right = width - em * 0.8
        top = max(band, 0) + em * 0.6
        if evidence and plot.pictures and plot.pictures["kind"] != "linked":
            if width >= 34 * em:
                wide = min(width * 0.36, 30 * em)
                self.frame["evidence"] = (right - wide, top + em * 0.4, wide, height - top - em * 1.2)
                right -= wide + em * 1.2
        title = heading(plot, look.lang)
        wide = look.measure(title, em * 1.15, True)
        used = self._legend(scene, look, em * 0.9 + min(wide, right * 0.6) + em, right, top + em * 0.7)
        scene.text(em * 0.9, top + em * 0.7, look.fit(title, (right - em * 0.9 - max(0.0, used)) / 1.06, em * 1.15), look.text, em * 1.15, bold=True)
        if used == 0:                                            # no room beside the title: a line of its own
            top += em * 1.7
            self._legend(scene, look, em * 0.9, right, top + em * 0.7, cut=True)
        top += em * 2.0
        # below: how the limits were made, what a reader has to know, which points are marked
        lines = []
        for text, colour in self._sentences(look, seen):
            lines += [(t, colour) for t in _wrap(text, look, right - em * 1.8)]
        most = max(1, int(height * 0.3 / (em * 1.4)))
        if len(lines) > most:
            lines = lines[:most - 1] + [(Cut("…", " ".join(t for t, _colour in lines[most - 1:])), look.muted)] if most > 1 else lines[:1]
        bottom = height - em * 0.7 - len(lines) * em * 1.4
        for i, (text, colour) in enumerate(lines):
            at, left = bottom + em * (0.7 + 1.4 * i), em * 0.9
            if text.startswith("◆"):                             # the sign is drawn: not every font has it
                _diamond(scene, left + em * 0.35, at, em * 0.35, colour)
                text, left = text[1:], left + em * 1.0
            scene.text(left, at, text, look.text if colour != look.muted else colour, em * 0.92)
        bottom -= em * 0.5
        if plot.kind == "capability":
            right = self._facts(scene, look, right, top, bottom)
        self._panels(scene, look, em * 0.9, top, right, bottom)
        return scene

    def _sentences(self, look, seen=()):
        plot, lang = self.plot, look.lang
        out, groups = [], {}
        for one in plot.outside:
            for reason in [r for r in one["reasons"] if r != "far from the box"] if plot.kind != "capability" else ():
                groups.setdefault((one["panel"], reason), []).append(one["number"])
        rules = plot.options.get("rules")
        for (panel, reason), numbers in groups.items():
            rule = RULE_NUMBERS.get(rules, {}).get(next((b for b, t in REASONS.items() if t == reason), 0)) if panel == plot.fig["panels"][0]["name"] else None
            text = word(reason, lang) + (" [%s %d]" % ({"nelson": "Nelson"}.get(rules, "Western Electric"), rule) if rule else "")
            out.append(("◆%s, %s: %s" % (word(panel, lang), text, _some(numbers)), ALERT[look.dark]))
        first, notes = {word(key, lang, *more) for key, *more in plot.said}, plot.notes_in(lang)
        for key, *extra in seen:                                 # notes about this size of the drawing
            text = word(key, lang, *extra)
            notes = [text, *(n for n in notes if n != text)]
            first.add(text)
        out[:0] = [("· " + note, look.text) for note in notes if note in first]                    # how the data are to be understood: before all else
        out += [("· " + note, look.text) for note in notes if note not in first]
        if plot.fig["how"]:
            out.append((word(plot.fig["how"], lang), look.muted))
        return out

    def _legend(self, scene, look, left, right, y, cut=False):
        """Names of the marks (or of the curves of the histogram) when there are two or more, at the right end of the line. Returns the width
        that was used, 0 when there is no room; with *cut* long names are shortened instead."""
        marks, em = self.plot.fig["panels"][0]["marks"], look.em
        histogram = self.plot.kind == "capability"
        marks = marks[1:] if histogram else marks
        if len(marks) < (1 if histogram else 2) or "legend" in self.hidden:
            return -1.0
        texts = [word(mark["name"], look.lang) for mark in marks]
        if cut:
            texts = [look.fit(t, (right - left) / len(texts) - em * 2.6) for t in texts]
        wide = sum(look.measure(t, em) + em * 2.6 for t in texts)
        if wide > right - left and not cut:
            return 0.0
        x = right - wide + em * 0.6
        for mark, text in zip(marks, texts):
            at, r = x + em * 0.6, em * 0.3
            if histogram:
                colour, dash = self._curve(look, mark)
                scene.line([(x - em * 0.3, y), (x + em * 1.2, y)], colour, 1.8, dash=dash)
            elif mark["shape"] == "crosses":
                scene.line([(at - r, y - r), (at + r, y + r)], look.muted, 1.3)
                scene.line([(at - r, y + r), (at + r, y - r)], look.muted, 1.3)
            else:
                second = mark["name"] == "sum below"
                scene.line([(x, y), (x + em * 1.2, y)], look.curves[1 if second else 0], 1.8)
                scene.rect(at - r, y - r, 2 * r, 2 * r, look.curves[1]) if second else scene.dot(at, y, r, look.curves[0])
            scene.text(x + em * 1.5, y, text, look.text, em)
            x += look.measure(text, em) + em * 2.6
        return wide

    @staticmethod
    def _curve(look, curve):
        """Colour and dashes of a curve of the histogram."""
        return (look.text, (6, 3)) if curve["name"] == "normal, all values" else (look.curves[1], None)

    def _facts(self, scene, look, right, top, bottom):
        """The numbers of the capability at the right; without room they stay in the table and the status line."""
        em, lang = look.em, look.lang
        rows = []
        for key, value in self.plot.fig["facts"]:
            text = number_text(value, lang, 3 if key[:1] in "CP" else 4)
            if key == "mean":                                    # as many decimals as the spread has
                spread = 3 * self.plot.facts["sigma overall"]
                text = self._level_text(value, (0, spread), look)
            elif key == "outside":
                text = "%d / %d" % (value, self.plot.facts["n"])
            if key == "outside if normal %":
                text = (number_text(value, lang, 3) if value >= 0.001 else decimal("< 0.001", lang)) + " %"
            rows.append((word(key, lang) if key in FACT_WORDS else key, text))
        wide = max(look.measure(a, em) for a, _b in rows) + max(look.measure(b, em, True) for _a, b in rows) + em * 2.4
        if wide > (right - em) * 0.42 or len(rows) * em * 1.6 > bottom - top:
            return right
        x0 = right - wide
        scene.rect(x0, top + em * 1.6, wide, len(rows) * em * 1.6 + em * 0.6, look.plot)
        for i, (name, text) in enumerate(rows):
            y = top + em * (2.7 + 1.6 * i)
            scene.text(x0 + em * 0.7, y, name, look.muted, em)
            scene.text(right - em * 0.7, y, text, look.text, em, "right", bold=name in ("Cpk", "Ppk"))
        return x0 - em * 1.2

    def full(self):
        """The horizontal range with everything in it."""
        fig = self.plot.fig
        if self.plot.kind != "capability":
            return 0.4, fig["count"] + 0.6
        panel = fig["panels"][0]
        edges, more = panel["marks"][0]["edges"], [m["x"][[0, -1]] for m in panel["marks"][1:]]
        ends = np.concatenate([edges[[0, -1]], *more, [lv["at"] for lv in panel["levels"]]])
        gap = 0.03 * np.ptp(ends)
        return float(ends.min() - gap), float(ends.max() + gap)

    def _panels(self, scene, look, left, top, right, bottom):
        fig, em = self.plot.fig, look.em
        if self.plot.kind in MORE:
            more.draw(self, scene, look, left, top, right, bottom)
            return
        low, high = self.zoomed or self.full()
        names = self.plot.drawn_names
        room = bottom - top
        gap = em * 1.1
        histogram = self.plot.kind == "capability"
        turned = lines = 0
        if self.plot.kind in GROUPED:                            # every group has its name, upright when they are long, and its n
            wide = max(min(look.measure(t, em), em * 9) for t in self._names(look))
            turned = wide > (right - left - em * 9) / (high - low) - em * 0.5
            lines = (wide + em * 0.6 if turned else em * 1.4) + em * (1.4 if "n" in fig["panels"][0]["marks"][0] else 0)
        below = lines + em * (1.9 if self._axis_word() else 0.5) if lines else em * 3.2
        heights = [(room - below - gap * (len(fig["panels"]) - 1)) * panel["share"] for panel in fig["panels"]]
        ranges = [self._range(panel, max(0.09, min(0.3, em * 2.4 / max(1.0, h)))) for panel, h in zip(fig["panels"], heights)]
        level_texts = [[(lv, "%s %s" % (lv["name"], limit_text(self.plot, panel, lv, look.lang)) if lv["name"] else "0") for lv in panel["levels"] if not lv.get("across")]
                       for panel in fig["panels"]]
        pareto = self.plot.kind == "pareto"
        margin = look.measure("100 %", em) + em * 0.9 if pareto else max((look.measure(t, em) for texts in level_texts for _l, t in texts), default=0) + (em * 0.9 if any(level_texts) else 0)
        plots = []
        tick_rows = [ticks(a, b, max(2, h / (em * 2.4))) for (a, b), h in zip(ranges, heights)]
        tick_words = [_minus(tick_texts(t, decimal=decimal(".", look.lang))) for t in tick_rows]
        x0 = left + em * 1.9 + max(look.measure(t, em) for words in tick_words for t in words) + em * 0.6
        x1 = right - margin
        y = top
        if histogram:
            y += em * 2.9                                        # two rows for the names of the limits
            heights[0] -= em * 2.9
        if x1 - x0 < em * 4 or min(heights) < em * 2:
            return
        for index, (panel, (a, b), h) in enumerate(zip(fig["panels"], ranges, heights)):
            box = (x0, y, x1 - x0, h)
            self.frame["panels"].append({"box": box, "x": (low, high), "y": (a, b), "panel": index})
            place = self.frame["panels"][-1]
            scene.rect(*box, look.plot)
            for value, text in zip(tick_rows[index], tick_words[index]):
                at = self.to_y(place, value)
                scene.line([(x0, at), (x1, at)], look.line, 1, 0.55)
                scene.text(x0 - em * 0.45, at, text, look.muted, em, "right")
            name = panel.get("axis") or panel["name"]
            label = quantity_text(self.plot, look.lang, name) if name in ("value", "mean", "sum") else word(name, look.lang) + (
                " [%s]" % self.plot.unit if self.plot.unit and not histogram and not pareto else "")
            scene.text(left + em * 0.5, y + h / 2, look.fit(label, h + em), look.text, em, "center", turn=True)
            if self.plot.kind in GROUPED:
                grouped.draw(self, scene, look, panel, place, ALERT[look.dark])
                if pareto:
                    grouped.percent_axis(self, scene, look, place, panel["marks"][0]["total"])
            else:
                (self._bars if histogram else self._points)(scene, look, panel, place)
            self._level_names(scene, look, place, level_texts[index])
            scene.line([(x0, y), (x0, y + h), (x1, y + h)], look.muted, 1)
            plots.append(box)
            y += h + gap
        base = plots[-1][1] + plots[-1][3]
        place = self.frame["panels"][-1]
        if lines:
            self._group_names(scene, look, place, base, turned, lines, below)
            return
        if histogram:
            values = ticks(low, high, max(2, (x1 - x0) / (em * 6)))
            marks = list(zip(values, _minus(tick_texts(values, decimal=decimal(".", look.lang)))))
        else:
            wide = max((look.measure(n, em) for n in names), default=0) if names else look.measure(str(fig["count"]), em)
            wide = min(wide, em * 9)
            most = max(1, (x1 - x0) / (wide + em * 1.2))
            values = [v for v in ticks(low, high, most, whole=True) if 1 <= v <= fig["count"]]
            marks = [(v, look.fit(names[int(v) - 1], em * 9) if names else str(int(v))) for v in values]
        end = -1e9
        for value, text in marks:
            at, wide = self.to_x(place, value), look.measure(text, em)
            scene.line([(at, base), (at, base + em * 0.3)], look.muted, 1)
            if at - wide / 2 > end + em * 0.5:
                scene.text(at, base + em * 1.05, text, look.muted, em, "center")
                end = at + wide / 2
        label = quantity_text(self.plot, look.lang) if histogram else word(fig["x"], look.lang)
        scene.text((x0 + x1) / 2, base + em * 2.4, look.fit(label, x1 - x0), look.text, em, "center")

    def _names(self, look):
        names = self.frame.get("names") or self.plot.drawn_names
        return names[:-1] + [word("others", look.lang)] if self.plot.fig["panels"][0]["marks"][0].get("rest") else names

    def _axis_word(self):
        """Names speak for themselves; plain numbers need a word below them."""
        return self.plot.fig["x"] if all(n.isdigit() for n in self.plot.fig["names"]) else ""

    def _group_names(self, scene, look, place, base, turned, lines, below):
        em, (x, _y, w, _h), counts = look.em, place["box"], self.plot.fig["panels"][0]["marks"][0].get("n")
        room, free = grouped.slot(place), -1e9
        for i, name in enumerate(self._names(look)):
            at = self.to_x(place, i + 1)
            if not x <= at <= x + w:
                continue
            scene.line([(at, base), (at, base + em * 0.3)], look.muted, 1)
            text = look.fit(name, em * 9 if turned else room - em * 0.3)
            wide = em * 1.1 if turned else look.measure(text, em)
            if at - wide / 2 < free:
                continue
            free = at + wide / 2 + em * 0.1
            if turned:
                scene.text(at, base + em * 0.55 + look.measure(text, em) / 2, text, look.text, em, "center", turn=True)
            else:
                scene.text(at, base + em * 1.05, text, look.text, em, "center")
            if counts is not None and look.measure(str(counts[i]), em) < max(room - em * 0.2, wide):
                scene.text(at, base + lines - em * 0.35, str(counts[i]), look.muted, em, "center")
        if counts is not None:
            scene.text(x - em * 0.45, base + lines - em * 0.35, "n", look.muted, em, "right")
        if self._axis_word():
            scene.text(x + w / 2, base + below - em * 0.75, word(self._axis_word(), look.lang), look.text, em, "center")

    def _range(self, panel, part):
        """The vertical range; *part* of it stays free at each end, so that a number fits above the highest point."""
        if "range" in panel:
            return panel["range"]
        parts = [np.ravel(np.asarray(m.get("reach", m["y"]), np.float64)) for m in panel["marks"]]
        parts += [np.ravel(np.asarray(lv["at"], np.float64)) for lv in panel["levels"] if not lv.get("across")]
        values = np.concatenate(parts)
        values = values[np.isfinite(values)]
        a, b = float(values.min()), float(values.max())
        if panel["zero"]:
            a = min(a, 0.0)
        gap = (b - a or abs(b) or 1.0) * part
        return (a if panel["zero"] and a == 0 else a - gap), b + gap

    @staticmethod
    def to_x(place, value):
        (x, _y, w, _h), (a, b) = place["box"], place["x"]
        if max(abs(a), abs(b)) > 1e300 or abs(b - a) < 1e-300:
            return x + axis_fraction(np.asarray(value, np.float64) if np.ndim(value) else float(value), a, b) * w
        return x + (np.asarray(value, np.float64) - a) * (w / (b - a)) if np.ndim(value) else x + (float(value) - a) * w / (b - a)

    @staticmethod
    def to_y(place, value):
        (_x, y, _w, h), (a, b) = place["box"], place["y"]
        if max(abs(a), abs(b)) > 1e300 or abs(b - a) < 1e-300:
            return y + h - axis_fraction(np.asarray(value, np.float64) if np.ndim(value) else float(value), a, b) * h
        return y + h - (np.asarray(value, np.float64) - a) * (h / (b - a)) if np.ndim(value) else y + h - (float(value) - a) * h / (b - a)

    @staticmethod
    def from_x(place, at):
        (x, _y, w, _h), (a, b) = place["box"], place["x"]
        if max(abs(a), abs(b)) > 1e300 or abs(b - a) < 1e-300:
            t = (at - x) / w
            return (1 - t) * a + t * b
        return a + (at - x) * (b - a) / w

    @staticmethod
    def from_y(place, at):
        (_x, y, _w, h), (a, b) = place["box"], place["y"]
        if max(abs(a), abs(b)) > 1e300 or abs(b - a) < 1e-300:
            t = (y + h - at) / h
            return (1 - t) * a + t * b
        return a + (y + h - at) * (b - a) / h

    @staticmethod
    def _level_text(at, span, look):
        if np.ndim(at):
            at = np.asarray(at)[np.isfinite(at)][-1]             # limits that grow: the last one
        digits = max(0, min(9, 2 - math.floor(math.log10(span[1] - span[0]))))
        return decimal(("%.*f" % (digits, at)).replace("-", "−"), look.lang)

    def _level_names(self, scene, look, place, texts):
        """Names of the limits at the right, moved apart when they would touch."""
        em, (x, y, w, h) = look.em, place["box"]
        spots = sorted(([self.to_y(place, float(np.asarray(lv["at"])[np.isfinite(lv["at"])][-1]) if np.ndim(lv["at"]) else lv["at"]), text, lv]
                        for lv, text in texts), key=lambda s: s[0])
        for i in range(1, len(spots)):
            spots[i][0] = max(spots[i][0], spots[i - 1][0] + em * 1.15)
        limit = y + h + em * 0.4
        for spot in reversed(spots):
            spot[0] = min(spot[0], limit)
            limit = spot[0] - em * 1.15
        for at, text, level in spots:
            scene.text(x + w + em * 0.5, at, text, look.text if level["role"] != "centre" else look.muted, em)

    def _points(self, scene, look, panel, place):
        em, (x, y, w, h) = look.em, place["box"]
        a, b = place["x"]
        count = self.plot.fig["count"]
        first, last = max(0, math.floor(a) - 1), min(count, math.ceil(b) + 1)
        numbers = np.arange(first + 1, last + 1, dtype=np.float64)
        xs = self.to_x(place, numbers)
        inside = (xs >= x - 0.01) & (xs <= x + w + 0.01)
        for level in panel["levels"]:
            role = level["role"]
            colour, dash, thick = (look.muted, None, 1.2) if role == "centre" else (ALERT[look.dark], (6, 4), 2.0)
            if np.ndim(level["at"]):
                line = np.asarray(level["at"])[first:last]
                half = 0.5 * w / (b - a)                         # a limit belongs to its point: steps
                for piece in _runs(np.isfinite(line) & inside):
                    px, py = xs[piece], self.to_y(place, line[piece])
                    px = np.clip(np.stack([px - half, px + half], 1).ravel(), x, x + w)
                    scene.line(_thinned(px, np.repeat(py, 2), w), colour, thick, dash=dash)
            else:
                at = self.to_y(place, level["at"])
                scene.line([(x, at), (x + w, at)], colour, thick, dash=dash)
        step = w / (b - a)
        busy = []
        self._lines = [self.to_y(place, np.broadcast_to(np.asarray(lv["at"], np.float64), (count,))[first:last]) for lv in panel["levels"]]
        for order, mark in enumerate(panel["marks"]):
            ys = self.to_y(place, np.asarray(mark["y"], np.float64)[first:last])
            second = mark["name"] == "sum below"
            colour = look.curves[1 if second else 0]
            seen = np.isfinite(ys) & inside
            if mark["shape"] == "crosses":
                r = min(em * 0.28, step * 0.35)
                if r >= 1:
                    for px, py in zip(xs[seen], ys[seen]):
                        scene.line([(px - r, py - r), (px + r, py + r)], look.muted, 1.1)
                        scene.line([(px - r, py + r), (px + r, py - r)], look.muted, 1.1)
                continue
            for piece in _runs(seen):
                if piece.stop - piece.start > 1:
                    scene.line(_thinned(xs[piece], ys[piece], w), colour, 1.8)
            flags = np.asarray(mark["flags"])[first:last]
            r = min(em * 0.3, step * 0.36)
            lonely = seen & ~np.r_[False, seen[:-1]] & ~np.r_[seen[1:], False]
            for i in np.nonzero(seen & (flags == 0) & ((r >= 1.6) | lonely))[0]:
                if second:                                       # squares: told apart without the colour
                    scene.rect(xs[i] - max(r, 1.6), ys[i] - max(r, 1.6), 2 * max(r, 1.6), 2 * max(r, 1.6), colour)
                else:
                    scene.dot(xs[i], ys[i], max(r, 1.6), colour)
            r = em * 0.5
            marked = np.nonzero(seen & (flags != 0))[0]
            for i in marked:                                     # another shape and a number, not only another colour
                _diamond(scene, xs[i], ys[i], r, ALERT[look.dark])
                busy.append((xs[i] - r, ys[i] - r, xs[i] + r, ys[i] + r))
            for run in np.split(marked, np.nonzero(np.diff(marked) > 1)[0] + 1):
                if run.size > 2:                                 # many in a row: one label for all, "48–60"
                    self._number(scene, look, place, xs, ys, run[0], "%d–%d" % (first + run[0] + 1, first + run[-1] + 1), flags[run[0]] & 2, busy)
                else:
                    for i in run:
                        self._number(scene, look, place, xs, ys, i, str(first + i + 1), flags[i] & 2, busy)

    def _number(self, scene, look, place, xs, ys, i, text, below, busy):
        """The number of a marked point (*text*) beside it, where it covers no line, no limit, no mark and no other number."""
        em, (x, y, w, h) = look.em, place["box"]
        px, py = xs[i], ys[i]
        limits = [line[i] for line in self._lines]
        wide, up = look.measure(text, em * 0.92), 1 if below else -1
        near = slice(max(0, i - 3), i + 4)
        ax, ay = xs[near], ys[near]
        part = np.linspace(0, 1, 24)[:, None]
        line_x, line_y = (ax[:-1] + part * np.diff(ax)).ravel(), (ay[:-1] + part * np.diff(ay)).ravel()
        away = em * 0.95 + wide / 2
        for strict in (True, False):
            for dx, dy in ((0, up * em * 1.35), (away, 0), (-away, 0), (0, -up * em * 1.35), (away, up * em), (-away, up * em), (away, -up * em), (-away, -up * em),
                           (0, up * em * 2.4), (-away, up * em * 2.0), (away, up * em * 2.0), (away, -up * em * 2.2), (0, -up * em * 2.6), (away, -up * em * 3.4)):
                a, b, c, d = px + dx - wide / 2 - 1, py + dy - em * 0.5, px + dx + wide / 2 + 1, py + dy + em * 0.5
                if a < x or c > x + w or b < y or d > y + h or any(s[0] < c and s[2] > a and s[1] < d and s[3] > b for s in busy[-400:]):
                    continue
                if strict and (any(b - em * 0.3 < v < d + em * 0.3 for v in limits) or ((line_x > a) & (line_x < c) & (line_y > b) & (line_y < d)).any()):
                    continue
                scene.text(px + dx, py + dy, text, look.text, em * 0.92, "center")
                busy.append((a, b, c, d))
                return

    def _bars(self, scene, look, panel, place):
        em, (x, y, w, h) = look.em, place["box"]
        bars, curves = panel["marks"][0], panel["marks"][1:]
        edges = np.clip(self.to_x(place, bars["edges"]), x, x + w)
        ground = self.to_y(place, 0.0)
        for i in np.nonzero(bars["y"])[0]:
            left, wide = edges[i], edges[i + 1] - edges[i]
            if wide <= 0:
                continue
            gap = 1.0 if wide > 5 else 0.0
            top = self.to_y(place, bars["y"][i])
            if bars["flags"][i]:                                 # outside: other colour and a frame with strokes
                scene.rect(left, top, wide - gap, ground - top, ALERT[look.dark], 0.35, ALERT[look.dark], 1.4)
                for part in _strokes(left, top, wide - gap, ground - top, em * 0.55):
                    scene.line(part, ALERT[look.dark], 1.2)
            else:
                scene.rect(left, top, wide - gap, ground - top, look.curves[0], 0.62)
        for curve in curves:
            colour, dash = self._curve(look, curve)
            px = self.to_x(place, curve["x"])
            keep = (px >= x) & (px <= x + w)
            if keep.sum() > 1:
                scene.line(np.stack([px[keep], self.to_y(place, curve["y"][keep])], 1), colour, 1.8, dash=dash)
        taken = [[], []]
        for level in sorted(panel["levels"], key=lambda lv: ("spec", "target", "centre").index(lv["role"])):
            at = self.to_x(place, level["at"])
            if not x - 0.5 <= at <= x + w + 0.5:
                continue
            role = level["role"]
            colour, dash, thick = {"spec": (ALERT[look.dark], None, 2.2), "target": (look.text, (2, 3), 1.6), "centre": (look.muted, (8, 3, 2, 3), 1.4)}[role]
            text = "%s %s" % (word(level["name"], look.lang), limit_text(self.plot, panel, level, look.lang))
            wide = look.measure(text, em)
            middle = min(max(at, x + wide / 2), scene.size[0] - wide / 2 - 2)
            row = next((r for r in (0, 1) if all(abs(middle - m) > (wide + v) / 2 + em * 0.6 for m, v in taken[r])), None)
            scene.line([(at, y - em * 0.3), (at, y + h)], colour, thick, dash=dash)
            if row is not None:
                scene.text(middle, y - em * (0.95 + 1.2 * row), text, look.text if role != "centre" else look.muted, em, "center")
                taken[row].append((middle, wide))

    # -- what moves: selection, mouse, pictures -------------------------------------------------- #
    def draw_over(self, look=None, quiet=False):
        """The selection, the frame of the mouse, what lies under it, and the pictures of the points."""
        look = look or self.frame["look"]
        em, scene = look.em, Scene(*self.frame["size"])
        histogram = self.plot.kind == "capability"
        items = self.items()
        if self.plot.kind in MORE and items.size and self.frame["panels"] and "selection" not in self.hidden:
            more.draw_selection(self, scene, look, self.frame["panels"][0], self.rows)
        for place in self.frame["panels"] if self.plot.kind not in MORE else ():
            (x, y, w, h), panel = place["box"], self.plot.fig["panels"][place["panel"]]
            if self.plot.kind in GROUPED:
                if items.size and "selection" not in self.hidden:
                    grouped.draw_selection(self, scene, look, place, self.rows)
            elif items.size and "selection" not in self.hidden:
                if histogram:
                    bars = panel["marks"][0]
                    part = np.bincount(bars["of"][self.rows][bars["of"][self.rows] >= 0], minlength=bars["y"].size)
                    for i in np.nonzero(part)[0]:
                        a, b = np.clip(self.to_x(place, bars["edges"][i:i + 2]), x, x + w)
                        if b > a:                                # the share of the bar that is selected
                            top = self.to_y(place, part[i])
                            scene.rect(a, top, b - a - 1, self.to_y(place, 0) - top, look.mark, 0.45, look.mark, 1.6)
                else:
                    for i in items[:3000]:
                        at = self.to_x(place, i + 1)
                        if x <= at <= x + w:
                            scene.line([(at, y), (at, y + h)], look.mark, 1.0, 0.45)
                            for mark in panel["marks"]:
                                v = mark["y"][i]
                                if mark["shape"] == "points" and math.isfinite(v):
                                    scene.dot(at, self.to_y(place, v), em * 0.72, None, look.mark, 2.2)
        if self._drag and self._drag["moved"]:
            (ax, ay), (bx, by) = self._drag["from"], self._drag["to"]
            scene.rect(min(ax, bx), min(ay, by), abs(bx - ax), abs(by - ay), look.accent, 0.15, look.accent, 1.2)
        if self.frame["evidence"]:
            self._evidence(scene, look, self.frame["evidence"])
        if self.pointer and not self._drag and not quiet:
            self._tag(scene, look)
        return scene

    def _tag(self, scene, look):
        found, em = self.at(*self.pointer), look.em
        if found is None:
            return
        lines = self.tell(found, look.lang)
        wide = max(look.measure(t, em) for t in lines) + em * 1.2
        high = len(lines) * em * 1.4 + em * 0.6
        x, y = self.pointer
        left = x + em if x + em + wide < scene.size[0] else x - em - wide
        top = min(max(2, y - high - em * 0.5), scene.size[1] - high - 2)
        scene.rect(max(2, left), top, wide, high, look.ground, 0.96, look.line, 1)
        for i, text in enumerate(lines):
            scene.text(max(2, left) + em * 0.6, top + em * (1.0 + 1.4 * i), text, look.text if i == 0 else look.muted, em, bold=i == 0)

    def tell(self, found, lang):
        """The lines for a point or bar: number, name, value, reasons."""
        if self.plot.kind in MORE:
            return more.tell(self, found, lang)
        if self.plot.kind in GROUPED:
            return grouped.tell(self, found, lang)
        panel, item, order = found
        fig = self.plot.fig
        mark = fig["panels"][panel]["marks"][order]
        unit = " " + self.plot.unit if self.plot.unit else ""
        if self.plot.kind == "capability":
            a, b = mark["edges"][item:item + 2]
            span = (mark["edges"][0], mark["edges"][-1])
            look = self.frame["look"]
            return ["%s … %s%s" % (self._level_text(a, span, look), self._level_text(b, span, look), unit), "%s: %d" % (word("count", lang), mark["y"][item])] + (
                [word("outside the limits", lang)] if mark["flags"][item] else [])
        head = "%s %d" % (word(fig["x"], lang), item + 1) + (" · " + self.plot.drawn_names[item] if fig["names"] else "")
        value = abs(mark["y"][item]) if mark["name"] == "sum below" else mark["y"][item]
        lines = [head, "%s: %s%s" % (word(mark["name"], lang), number_text(float(value), lang, 5), unit)]
        return lines + [word(r, lang) for r in reasons_of(mark["flags"][item])]

    def _evidence(self, scene, look, box):
        """The pictures behind the selected points; before anything is selected, those of the marked ones."""
        em, (x, y, w, h), pictures = look.em, box, self.plot.pictures
        rows = self.rows
        head = word("selected: %s", look.lang, "")
        if rows.size:
            chosen = self.selection()
            numbers = chosen["numbers"]
            head = word("chosen: %s", look.lang, _shown_labels(chosen)) if "labels" in chosen else word("selected: %s", look.lang, ", ".join(map(str, numbers[:8])) + (" … (%d)" % len(numbers) if len(numbers) > 8 else ""))
        else:
            rows, head = self.marked_rows(), word("pictures of the marked points", look.lang)
            if not len(rows):
                head = ""
        scene.text(x, y + em * 0.6, look.fit(head, w), look.text, em, bold=True)
        y, h = y + em * 1.8, h - em * 1.8 - em * 3.2
        for i, line in enumerate(_wrap(word("hint", look.lang), look, w)[:2]):
            scene.text(x, y + h + em * (1.4 + 1.3 * i), line, look.muted, em * 0.92)
        if h < em * 4:
            return
        if pictures["kind"] == "regions":
            self._regions(scene, look, (x, y, w, h), self.plot.data_rows(rows))
            return
        places = list(dict.fromkeys(int(r) // pictures["per"] for r in self.plot.data_rows(rows)))
        if not places:
            scene.rect(x, y, w, h, look.plot)
            return
        across, down = _grid(min(len(places), 12), w, h, em)
        cw, ch = w / across, h / down
        for i, place in enumerate(places[:across * down]):
            cx, cy = x + i % across * cw, y + i // across * ch
            array = pictures["arrays"][place]
            tall, wide = array.shape[:2]
            scale = min((cw - em * 0.5) / wide, (ch - em * 1.7) / tall)
            scene.image(cx, cy, wide * scale, tall * scale, _rgba(array))
            more = len(places) - across * down if i == across * down - 1 else 0
            values = self.plot.values[self.plot.values_in(range(place * pictures["per"], (place + 1) * pictures["per"]))]
            text = "%d" % (place + 1) + (" · " + self.plot.drawn_names[place] if self.plot.kind not in GROUPED and self.plot.fig["names"] and len(self.plot.fig["names"]) == len(pictures["arrays"]) else "")
            if values.size == 1 and math.isfinite(values[0]):
                text += " · " + number_text(float(values[0]), look.lang, 5) + (" " + self.plot.unit if self.plot.unit else "")
            if more:
                text += " · " + word("%s more", look.lang, str(more))
            scene.text(cx, cy + tall * scale + em * 0.75, look.fit(text, cw - em * 0.4), look.text, em * 0.92)

    def _regions(self, scene, look, box, rows):
        """One picture: the chosen regions keep their light, get a frame and their number."""
        em, (x, y, w, h) = look.em, box
        picture, labels, boxes = self.plot.pictures["arrays"][:3]
        tall, wide = picture.shape[:2]
        scale = min(w / wide, h / tall)
        if h - tall * scale > em * 8 and 0 < len(rows):          # room below: the chosen regions, large
            self._close(scene, look, (x, y + tall * scale + em * 1.4, w, h - tall * scale - em * 1.4), rows)
        key = rows.tobytes() if isinstance(rows, np.ndarray) else tuple(rows)
        if getattr(self, "_shown", (None,))[0] != key:
            chosen = np.zeros(self.plot.row_count + 1, bool)
            chosen[np.asarray(rows, np.int64) + 1] = True
            pixels = _rgba(picture).copy()
            if len(rows):
                pixels[~chosen[labels], :3] = pixels[~chosen[labels], :3] // 2
            self._shown = key, pixels
        scene.image(x, y, wide * scale, tall * scale, self._shown[1])
        for r in np.asarray(rows, np.int64)[:200]:
            x0, y0, x1, y1 = boxes[r] * scale
            scene.rect(x + x0 - 2, y + y0 - 2, x1 - x0 + 4, y1 - y0 + 4, None, 1, look.mark if self.rows.size else ALERT[look.dark], 1.8)
            if len(rows) <= 40:
                text = str(r + 1)
                scene.rect(x + x0 - 2, y + y0 - 2 - em * 1.1, look.measure(text, em * 0.9) + em * 0.5, em * 1.1, look.ground, 0.85)
                scene.text(x + x0 + em * 0.1, y + y0 - 2 - em * 0.5, text, look.text, em * 0.9)

    def _close(self, scene, look, box, rows):
        """Each chosen region large, all at the same scale, so that their sizes can be compared."""
        em, (x, y, w, h) = look.em, box
        picture, _labels, boxes = self.plot.pictures["arrays"][:3]
        rows = np.asarray(rows, np.int64)
        count = min(len(rows), 12)
        across, down = _grid(count, w, h, em)
        rows = rows[:across * down]
        side = max(8, math.ceil(1.35 * (boxes[rows][:, 2:] - boxes[rows][:, :2]).max()))
        size = min(w / across - em * 0.5, h / down - em * 1.7, side * 8)
        for i, r in enumerate(rows):
            x0, y0 = ((boxes[r][:2] + boxes[r][2:] - side) // 2).tolist()
            part = np.zeros((side, side, *picture.shape[2:]), np.uint8)
            top, left = max(0, y0), max(0, x0)
            seen = picture[top:max(top, y0 + side), left:max(left, x0 + side)]
            part[top - y0:top - y0 + seen.shape[0], left - x0:left - x0 + seen.shape[1]] = seen
            cx, cy = x + i % across * (size + em * 0.5), y + i // across * (size + em * 1.7)
            scene.image(cx, cy, size, size, _rgba(part))
            value = self.plot.values[self.plot.values_in([r])]
            value = value[0] if value.size == 1 else math.nan    # several values in a row: they stand in the chart
            text = "%d" % (r + 1) + (" · " + number_text(float(value), look.lang, 5) + (" " + self.plot.unit if self.plot.unit else "") if math.isfinite(value) else "")
            scene.text(cx, cy + size + em * 0.75, look.fit(text, size), look.text, em * 0.92)

    # -- mouse -------------------------------------------------------------------------------------- #
    def panel_at(self, x, y):
        for place in self.frame["panels"]:
            left, top, w, h = place["box"]
            if left <= x <= left + w and top <= y <= top + h:
                return place
        return None

    def to_points(self):
        """Whether the mouse takes the nearest point here, not the bar or the cell under it."""
        if self.plot.kind in ("capability", "pareto", "heatmap", "contour"):
            return False
        return self.plot.kind not in MORE or any(kind == "dot" for kind, _g, _cell in self.frame.get("hits", ()))

    def at(self, x, y):
        """``(panel, item, mark)`` under a place, or ``None``: the nearest point of the column, or the bar."""
        place = self.panel_at(x, y)
        if place is None:
            return None
        if self.plot.kind in MORE:
            return more.at(self, place, x, y)
        if self.plot.kind in GROUPED:
            return grouped.at(self, place, x, y)
        marks = self.plot.fig["panels"][place["panel"]]["marks"]
        if self.plot.kind == "capability":
            i = int(np.searchsorted(marks[0]["edges"], self.from_x(place, x), "right")) - 1
            if not 0 <= i < marks[0]["y"].size or not marks[0]["y"][i]:
                return None
            return (place["panel"], i, 0) if self.to_y(place, marks[0]["y"][i]) - 2 <= y <= self.to_y(place, 0.0) + 2 else None             # on the bar
        reach = max(1, math.ceil(8 * (place["x"][1] - place["x"][0]) / place["box"][2]))
        near = round(self.from_x(place, x)) - 1
        best = None
        for order, mark in enumerate(marks):
            for i in range(max(0, near - min(reach, 50)), min(self.plot.fig["count"], near + min(reach, 50) + 1)):
                if math.isfinite(mark["y"][i]):
                    away = math.hypot(self.to_x(place, i + 1) - x, self.to_y(place, mark["y"][i]) - y)
                    if best is None or away < best[0]:
                        best = away, (place["panel"], i, order)
        return best[1] if best and best[0] <= 1.6 * self.frame["look"].em else None

    def move(self, x=None, y=None):
        """The mouse is here. True when something has to be painted."""
        old, self.pointer = self.pointer, None if x is None else (x, y)
        return old != self.pointer

    def region_at(self, x, y):
        """The row of the region under a place of the picture beside the chart."""
        box, pictures = self.frame["evidence"], self.plot.pictures
        if not box or pictures["kind"] != "regions":
            return None
        em = self.frame["look"].em
        left, top, w, h = box[0], box[1] + em * 1.8, box[2], box[3] - em * 5.0
        labels = pictures["arrays"][1]
        scale = min(w / labels.shape[1], h / labels.shape[0])
        if len(pictures["arrays"]) > 3:                          # the labels at their own size
            whole = pictures["arrays"][3]
            step = round(max(whole.shape) / max(labels.shape))
            labels, scale = whole, scale / step
        i, j = math.floor((y - top) / scale), math.floor((x - left) / scale)
        if not (0 <= i < labels.shape[0] and 0 <= j < labels.shape[1]):
            return None
        found = int(labels[i, j])
        if not found:                                            # a region that is thinner than 6 pixels of the screen is hit from 3 pixels away
            reach = math.ceil(3 / scale)
            a, b = max(0, i - reach), max(0, j - reach)
            part = labels[a:i + reach + 1, b:j + reach + 1]
            boxes = pictures["arrays"][2] * (min(w / pictures["arrays"][1].shape[1], h / pictures["arrays"][1].shape[0]))
            thin = np.r_[False, (boxes[:, 2:] - boxes[:, :2]).min(1) < 6]
            rows, columns = np.nonzero(thin[part])
            if rows.size:
                k = int(np.argmin((rows + a - i) ** 2 + (columns + b - j) ** 2))
                found = int(part[rows[k], columns[k]])
        return found - 1 if found else None

    def press(self, x, y, add=False):
        """The button goes down. True when a frame or a click has begun."""
        row = self.region_at(x, y)
        if row is not None:
            self.select(self.plot.values_in([row]), "turn" if add else "set")
            return True
        if self.panel_at(x, y) is None:
            return False
        self._drag = {"from": (x, y), "to": (x, y), "moved": False, "add": add}
        return True

    def drag(self, x, y):
        d = self._drag
        if d is not None:
            d["to"] = x, y
            d["moved"] = d["moved"] or math.hypot(x - d["from"][0], y - d["from"][1]) > 4

    def dragging(self):
        return self._drag is not None

    def release(self):
        """The button goes up: what lies in the frame, or the point under the click, is selected."""
        d, self._drag = self._drag, None
        if d is None:
            return
        if not d["moved"]:
            found = self.at(*d["from"])
            self.select([] if found is None else list(found[3:]) or self.rows_of_items([found[1]]), "turn" if d["add"] else "set")
            return
        place = self.panel_at(*d["from"])
        (ax, bx), (ay, by) = (sorted(v) for v in zip(d["from"], d["to"]))
        if self.plot.kind in MORE:
            self.select(more.rows_in(self, place, ax, bx, ay, by), "add" if d["add"] else "set")
            return
        if self.plot.kind in GROUPED:
            self.select(grouped.rows_in(self, place, ax, bx, ay, by), "add" if d["add"] else "set")
            return
        marks = self.plot.fig["panels"][place["panel"]]["marks"]
        if self.plot.kind == "capability":
            edges = self.to_x(place, marks[0]["edges"])
            items = np.nonzero((edges[1:] > ax) & (edges[:-1] < bx))[0]
        else:
            xs, items = self.to_x(place, np.arange(1, self.plot.fig["count"] + 1)), []
            for mark in marks:
                if mark["shape"] == "points":
                    ys = self.to_y(place, mark["y"])
                    with np.errstate(invalid="ignore"):
                        items += np.nonzero((xs >= ax) & (xs <= bx) & (ys >= ay) & (ys <= by))[0].tolist()
        self.select(self.rows_of_items(items), "add" if d["add"] else "set")

    # -- the part that is seen ----------------------------------------------------------------------- #
    def zoom_to(self, low=None, high=None):
        if low is None:
            self.zoomed = None
            return
        if self.plot.kind in MORE:
            raise ValueError("zoom: %s is always shown whole" % self.plot.kind)
        a, b = self.full()
        low, high = max(a, float(low)), min(b, float(high))
        if not high - low > (b - a) * 1e-4:
            raise ValueError("zoom: expected two growing numbers between %g and %g" % (a, b))
        self.zoomed = None if (low, high) == (a, b) else (low, high)

    def zoom_by(self, factor, x=None):
        if self.plot.kind in MORE:
            return False
        a, b = self.zoomed or self.full()
        places = self.frame.get("panels")
        middle = (a + b) / 2 if x is None or not places else min(b, max(a, self.from_x(places[0], x)))
        wide = (b - a) / factor
        whole = self.full()
        least = 3.0 if self.plot.kind != "capability" else (whole[1] - whole[0]) / 200
        wide = min(max(wide, least), whole[1] - whole[0])
        low = middle - (middle - a) * wide / (b - a)
        low = min(max(low, whole[0]), whole[1] - wide)
        old = self.zoomed
        self.zoomed = None if wide >= (whole[1] - whole[0]) * (1 - 1e-9) else (low, low + wide)
        return old != self.zoomed

    # -- one line of text for everything ---------------------------------------------------------------- #
    def do(self, text):
        """What the mouse can do, as a line of text. Returns a sentence; ``ValueError`` says what was expected."""
        text = str(text).strip()
        verb, _gap, rest = text.partition(" ")
        verb, rest = verb.lower(), rest.strip()
        if verb == "select" and rest:
            how = {"+": "add", "-": "remove"}.get(rest[0], "set")
            rest = rest.lstrip("+- ") if how != "set" else rest
            if rest == "marked":
                self.select(self.marked_rows(), how)
            elif self.plot.kind in MORE and rest.startswith(("group ", "series ")):
                which, _gap, name = rest.partition(" ")
                known, cells = [" ".join(n.split()) for n in self.plot.fig["names" if which == "group" else "series"]], np.arange(self.plot.values.size).reshape(self.plot.fig["cells"].shape)
                given = self.plot.fig["names" if which == "group" else "series"]
                known = given if name in given else known
                name = name if name in given else " ".join(name.split())
                if name not in known:
                    raise ValueError("select: the %s are %s, not %r" % ("groups" if which == "group" else "series", ", ".join(known[:30]), name))
                chosen = [i for i, one in enumerate(known) if one == name]
                self.select((cells[chosen] if which == "group" else cells[:, chosen]).ravel(), how)
            elif self.plot.kind in GROUPED and rest.startswith("group "):
                name = rest[6:].strip()
                names = self.plot.fig["names"]
                names = names if name in names or rest[6:] in names else self.plot.drawn_names
                name = rest[6:] if rest[6:] in names else name
                if names.count(name) != 1:
                    raise ValueError("select: the groups are %s, not %r" % (", ".join(names[:30]), name))
                self.select(self.rows_of_items([names.index(name)]), how)
            else:
                items = []
                for one in re.split(r"[\s,]+", rest):
                    span = re.fullmatch(r"(\d+)(?:\.\.(\d+))?", one)
                    if not span:
                        raise ValueError("select: expected numbers such as 3,18 or 5..9, or marked, not %r" % one)
                    low = int(span[1])
                    high = int(span[2] or low)
                    most = self.plot.values.size if self.by_rows else self.plot.fig["count"]
                    if not 1 <= low <= high <= most:
                        raise ValueError("select: the numbers go from 1 to %d, not %s" % (most, one))
                    items += range(low - 1, high)
                self.select(items if self.by_rows else self.rows_of_items(items), how)
        elif verb == "clear" and not rest:
            self.select([])
        elif verb == "zoom" and rest == "fit":
            self.zoom_to()
        elif verb == "zoom":
            try:
                low, high = map(float, re.split(r"[\s,]+", rest))
            except ValueError:
                raise ValueError("zoom: expected two numbers or fit, got %r" % rest) from None
            self.zoom_to(low, high)
        elif verb == "view":
            self.show_kind(rest)
        elif verb != "numbers" or rest:
            raise ValueError("unknown words %r. Known: %s" % (text, self.HELP))
        return self.sentence()

    def family(self):
        """The kinds of chart that can show the same values."""
        if self.plot.kind not in MORE:
            return next(f for f in FAMILIES if self.plot.kind in f)
        return self.plot.fig.setdefault("family", None) or self.plot.fig.update(family=more.possible(self.plot)) or self.plot.fig["family"]

    def show_kind(self, kind):
        """The same values in another chart; the selected rows stay selected."""
        family = self.family()
        if kind not in family:
            raise ValueError("view: expected %s, got %r" % (", ".join(family), kind))
        if kind != self.plot.kind:
            self.plot, self.zoomed, self.pointer = self.plot.as_kind(kind), None, None

    def sentence(self):
        """What the chart shows, in one line (English)."""
        plot, chosen = self.plot, self.selection()
        text = "%s, %d %s" % (word(plot.kind), plot.values.size, "values")
        facts = plot.facts
        limits = {lv["name"].lstrip("+"): limit_text(plot, plot.fig["panels"][0], lv) for lv in plot.fig["panels"][0]["levels"] if lv["name"] in ("UCL", "LCL", "+h")}
        said = ", ".join("%s %s" % (k, limits.get(k) or number_text(v)) for k, v in facts.items() if k in ("UCL", "LCL", "h", "Cp", "Cpk", "Ppk", "groups", "total", "categories", "categories for 80 %", "lowest", "highest", "sum") and v is not None)
        text += "; " + said if said or plot.kind not in MORE else ""
        numbers = list(dict.fromkeys(o["number"] for o in plot.outside))
        if plot.kind not in MORE:
            text += "; %d %s%s" % (len(numbers), "outside" if self.by_rows else "marked", " (no. %s)" % _short(numbers) if numbers else "")
        if chosen:
            text += "; selected no. " + _short(chosen["numbers"]) + (" (%s)" % _shown_labels(chosen) if "labels" in chosen else "")
        return text


def _minus(texts):
    return [t.replace("-", "−") for t in texts]


def _diamond(scene, x, y, r, colour):
    scene.area([(x - r, y), (x, y - r), (x + r, y), (x, y + r)], colour)


def _shown_labels(chosen):
    """The names of the chosen numbers: "Jan · dent, Feb · dent ... (18)"."""
    rest = len(chosen["numbers"]) - len(chosen["labels"][:6])
    return ", ".join(chosen["labels"][:6]) + (" … (%d)" % len(chosen["numbers"]) if rest > 0 else "")


def _short(numbers, most=12):
    return ", ".join(map(str, numbers[:most])) + (" ... (%d)" % len(numbers) if len(numbers) > most else "")


def _rgba(array):
    out = np.full((*array.shape[:2], 4), 255, np.uint8)
    out[:, :, :3] = array if array.ndim == 3 else array[:, :, None]
    return out


def _grid(count, w, h, em):
    """Columns and rows for *count* pictures of about the same size, each at least 7 letters high."""
    best = 1, 1, 0.0
    for across in range(1, count + 1):
        down = math.ceil(count / across)
        down = min(down, max(1, int(h // (em * 7))))
        size = min(w / across, h / down) * math.sqrt(min(count, across * down) / count)
        if size > best[2]:
            best = across, down, size
    return best[:2]


def _runs(flags):
    """The slices of the runs of True."""
    edge = np.flatnonzero(np.diff(np.r_[False, flags, False].astype(np.int8)))
    return [slice(a, b) for a, b in zip(edge[::2], edge[1::2])]


def _thinned(xs, ys, width):
    """Not more than four corners per pixel of width: first, lowest, highest and last value of each column."""
    if len(xs) <= 4 * width:
        return np.stack([xs, ys], 1)
    column = np.floor(xs).astype(np.int64)
    start = np.flatnonzero(np.r_[True, np.diff(column) > 0])
    stop = np.r_[start[1:], len(xs)]
    keep = np.unique(np.concatenate([start, stop - 1, *([[a + int(np.argmin(ys[a:b])), a + int(np.argmax(ys[a:b]))] for a, b in zip(start, stop)])]))
    return np.stack([xs[keep], ys[keep]], 1)


def _strokes(x, y, w, h, step):
    """Slanted strokes that fill a rectangle."""
    out, c = [], step
    while c < w + h and step > 1:
        a = (x + min(c, w), y + max(0.0, c - w))
        b = (x + max(0.0, c - h), y + min(c, h))
        out.append([a, b])
        c += step
    return out


def _wrap(text, look, width):
    """Lines not wider than *width*; Chinese and Japanese may break between any two signs."""
    size, lines, line = look.em * 0.92, [], ""
    for piece in re.findall(r"[\u3000-\u30ff\u4e00-\u9fff\uff00-\uffef]|[^\s\u3000-\u30ff\u4e00-\u9fff\uff00-\uffef]+\s*|\s+", text):
        if line and look.measure((line + piece).rstrip(), size) > width and piece not in "、。,)":
            lines.append(line.rstrip())
            line = ""
        while look.measure(piece.rstrip(), size) > width and len(piece) > 1:     # one word that is wider than the line
            cut = next((n for n in range(len(piece) - 1, 1, -1) if look.measure(piece[:n], size) <= width), 1)
            lines.append(piece[:cut])
            piece = piece[cut:]
        line += piece
    return lines + [line.rstrip()] if line.strip() else lines


View.diamond = staticmethod(_diamond)
