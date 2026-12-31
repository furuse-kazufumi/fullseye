# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The lens window without the window: data, numbers, edits, undo, commands, files. No Qt.

``LensModel(value)`` takes a ``raytrace.lens_system`` table, the result of ``lensfile.lens_file_read``, a ``.zmx`` file, a file written by
:meth:`LensModel.save` (``.lens.json``), ``{"surfaces": [...], "fields": [...], "wavelengths": [...]}`` or an array with the columns
R, t, n, k, free radius. It works on a copy: what was given is never changed. Surfaces are counted as in the window: S1, S2, ...

Everything the mouse does in the pane is a method here, and :meth:`LensModel.command` takes the same as text, for the command line and an
AI model. Lengths in mm, angles in degrees, wavelengths in um.
"""
from __future__ import annotations

from _data_kind import _kind_keywords

import copy
import csv as csv_module
import io
import json
import math
import os
from defs_io import _open_temporary

import numpy as np

import fullseye_view_lens_trace as tracing
from fullseye_view_lens_data import (INF, LARGEST, MAX_FIELDS, MAX_RAYS, MAX_WAVES, LensError, check_glasses, from_json, glass_name, is_lens,
                                     medium, number, number_list, numbers, _object_medium, _pack_template, read, rebuild, show, _shown_fields,
                                     _shown_waves, table_of, to_json)
from fullseye_view_lens_result import compute, _goal_distance, sag
from fullseye_view_lens_words import language, tr

PANELS = ("values", "table", "spots", "curves")
REASONS = {tracing.CLIPPED: "outside the free diameter of %s", tracing.MISSED: "misses %s", tracing.BEHIND: "%s lies behind the ray",
           tracing.TOTAL: "total reflection at %s", tracing.NO_IMAGE: "does not reach the image plane",
           tracing.NOT_AIMED: "cannot be aimed at the stop", tracing.PUPIL: "outside the pupil given in the file"}
COLUMNS = {"radius": "R", "r": "R", "thickness": "t", "t": "t", "distance": "t", "glass": "n", "n": "n", "index": "n", "medium": "n",
           "diameter": "ap", "d": "ap", "aperture": "ap", "conic": "k", "k": "k"}
NAMES = {"R": "Radius", "t": "Thickness", "n": "Glass", "ap": "Free Ø", "k": "Conic constant"}


OPTIONS = ("fields", "wavelengths")
FILES = (".zmx", ".lens.json")


@_kind_keywords(sort="data_kind")
def pack(value, kind=None, data_kind=None, labels=False, append=False, title="", fields=None, wavelengths=None):
    """The message for the viewer (see PANE in ``fullseye_view_service``), or ``None`` when *value* is no lens."""
    if isinstance(value, LensModel):
        data = value.state()
    elif is_lens(value) or kind is not None:
        data = read(value, fields, wavelengths)
    else:
        return None
    lens = {**{k: data[k] for k in ("system", "fields", "waves", "primary", "name", "note")}, "template": _pack_template(data["template"])}
    meta = {"type": "lens", "note": data["note"].rstrip("."), "lens": to_json(lens)}
    if data["source"]:
        meta["path"] = data["source"]
        try:
            facts = os.stat(data["source"])
            meta["stamp"] = [facts.st_size, facts.st_mtime_ns]
        except OSError:
            pass
    return {"kind": "lens", "label": "", "meta": meta, "arrays": [table_of(data["system"])]}


def _same_lens(one, two):
    """Do two messages bring the same lens from the same place? Equal lenses from two files are two lenses: each has its own original."""
    a, b = (item.get("meta") or {} for item in (one, two))
    return a.get("lens") is not None and a["lens"] == b.get("lens") and (a.get("path") or "") == (b.get("path") or "")


def unpack(item):
    """The model for a message of :func:`pack`. It stays with the message: the edits are still there when the person comes back to it."""
    if "_lens" not in item:
        lens = from_json(item["meta"].get("lens")) if isinstance(item.get("meta"), dict) else None
        if not isinstance(lens, dict):
            raise ValueError("this message holds no lens")
        model = LensModel({"system": lens["system"], "fields": lens["fields"], "wavelengths": lens["waves"], "primary": lens["primary"],
                           "name": lens.get("name") or item.get("label") or "", "note": lens.get("note") or "", "template": lens.get("template")})
        model.source = item["meta"].get("path") or ""
        item["_lens"] = model
    return item["_lens"]


def _count(value, most, what):
    """1 ... most -> 0 ... most - 1."""
    if isinstance(value, bool) or not str(value).isdigit() or not 1 <= int(value) <= most:
        raise ValueError("%s are 1 to %d, not %s" % (what, most, value))
    return int(value) - 1


def _plain(value):
    return float(value) if math.isfinite(value) else None


def _degrees(cosine):
    return math.degrees(math.acos(max(-1.0, min(1.0, float(cosine))))) if math.isfinite(cosine) else None


class LensModel:
    """One lens with its rays, the selection, the view and the history of the edits."""

    def __init__(self, value=None, fields=None, wavelengths=None, rays=21, code=None):
        if value is None:
            import lensfile
            value = lensfile.lens_file_read(None)
        elif isinstance(value, LensModel):
            value = value.state()
            value.update(wavelengths=value["waves"], template=_pack_template(value["template"]))
        if isinstance(rays, bool) or not isinstance(rays, int) or not 3 <= rays <= MAX_RAYS:
            raise ValueError("rays is the number of rays per field and wavelength, 3 to %d, not %r" % (MAX_RAYS, rays))
        data = read(value, fields, wavelengths)
        self.name, self.note, self.source, self.template = data["name"], data["note"], data["source"], data["template"]
        self.rays = rays if rays % 2 else rays + 1               # the chief ray is one of them
        self.start = {k: data[k] for k in ("system", "fields", "waves", "primary")}
        self.now = dict(self.start)
        self.code = language(code) if code else "en"
        self.side, self.colour, self.lost, self.panel = "object", "field", True, "values"
        self.hidden_fields, self.hidden_waves = set(), set()
        self.selection = None                                    # ("surface", i) or ("ray", field, wave, k), 0-based
        self.view = {"mode": "fit", "scale": 1.0, "at": (0.0, 0.0), "stretch": 1.0}
        self._undo, self._redo, self._hold = [], [], None
        self._result = self._first = self._warm = None

    # -- content -------------------------------------------------------------------- #
    def _compute(self, state, draft=False, warm=None):
        return compute(state["system"], state["fields"], state["waves"], state["primary"], self.rays, side=self.side, draft=draft, warm=warm)

    @property
    def result(self):
        """The rays and numbers of the present state."""
        if self._result is None:
            drag = self._hold is not None
            self._result = self._compute(self.now, draft=drag, warm=self._warm if drag else None)
            self._warm = self._result.warm if drag else None
        return self._result

    @property
    def first(self):
        """The result for the start values, seen from the same side."""
        if self._first is None or self._first.side != self.side:
            self._first = self.result if self._hold is None and self.now == self.start else self._compute(self.start)
        return self._first

    def state(self):
        """What a second window would need: a deep copy of the present lens."""
        return copy.deepcopy({**self.now, "name": self.name, "note": self.note, "source": self.source, "template": self.template})

    @property
    def changed(self):
        return self.now != self.start

    @property
    def dragging(self):
        return self._hold is not None

    @property
    def count(self):
        return len(self.now["system"]["surfaces"])

    def t(self, words):
        return tr(words, self.code)

    def _index(self, surface):
        """S3, "S3" or 3 -> 2."""
        text = str(surface).strip().lstrip("Ss")
        if isinstance(surface, bool) or not text.isdigit() or not 1 <= int(text) <= self.count:
            raise ValueError("surfaces are S1 to S%d, not %s" % (self.count, surface))
        return int(text) - 1

    # -- edits ---------------------------------------------------------------------- #
    def _take(self, **changes):
        """The new state; one step of undo, unless a drag is going on."""
        state = {**self.now, **changes}
        if state == self.now:
            return False
        if self._hold is None:
            self._undo.append(self.now)
            del self._undo[:-200]
            self._redo.clear()
        self.now, self._result = state, None
        self._sound()
        return True

    def _fits(self, s):
        """Is there still what was selected?"""
        return bool(s) and (s[1] < self.count if s[0] == "surface" else
                            s[1] < len(self.now["fields"]) and s[2] < len(self.now["waves"]) and s[3] < self.rays)

    def _sound(self):
        if not self._fits(self.selection):
            self.selection = None
        self.hidden_fields = {f for f in self.hidden_fields if f < len(self.now["fields"])}
        self.hidden_waves = {w for w in self.hidden_waves if w < len(self.now["waves"])}

    def _surfaces(self):
        return [dict(s) for s in self.now["system"]["surfaces"]]

    def _put(self, rows, **settings):
        system = rebuild(self.now["system"], rows, **settings)
        check_glasses(system, self.now["waves"])
        return self._take(system=system)

    @staticmethod
    def _free(row, target):
        """A typed value is stronger than a rule of the file that would set it."""
        if row.get("solve") and row["solve"].get("target") == target:
            row.pop("solve")

    def set(self, surface, what, value):
        """Change one number: *surface* 1 ... or 0 for the distance of the object; *what* radius, thickness, glass, diameter or conic."""
        key = COLUMNS.get(str(what).strip().casefold())
        if key is None:
            raise ValueError("%s cannot be set; use radius, thickness, glass, diameter or conic" % what)
        if str(surface).strip().casefold() in ("0", "s0", "object"):
            if key != "t":
                raise ValueError("the object has only a distance")
            return self.set_object(value)
        i = self._index(surface)
        rows, settings, label = self._surfaces(), {}, "S%d %s" % (i + 1, self.t(NAMES[key]))
        row, last = rows[i], i == self.count - 1
        automatic = value is None or isinstance(value, str) and value.strip().casefold() in ("auto", "none", "", self.t("auto").casefold())
        if row.get("f") is not None and key in ("R", "n", "k"):
            raise ValueError("S%d is an ideal lens: it has no radius and no glass" % (i + 1))
        if key == "n":
            row["n"] = medium(value)
        elif key == "R":
            row["R"] = number(value, label, "25.4", flat=True)
            if abs(row["R"]) < 1e-6:
                raise LensError("%s takes a number such as %s, not %s", label, "25.4", str(value))
            self._free(row, "c")
        elif key == "t":
            row["t"] = None if last and automatic else number(value, label, "2.5", low=0.0)
            self._free(row, "t")
            if last:
                settings["image_mm"] = None
        elif key == "ap":
            if automatic and i == self.now["system"]["stop"]:
                raise ValueError("S%d is the stop: its diameter sets the F-number and must be given" % (i + 1))
            row["ap"] = None if automatic else number(value, label, "12", low=0.0, positive=True) / 2.0
            row.pop("clip_scale", None)                      # the diameter that was typed is the one that cuts
        else:
            row["k"] = number(value, label, "-1", low=-1e4, high=1e4)
        return self._put(rows, **settings)

    def set_object(self, value):
        """Distance from the object to S1 in mm, or inf. The fields keep the direction of their chief rays."""
        distance = number(value, "%s %s" % (self.t("Object"), self.t("Thickness")), "500", low=0.0, flat=True, positive=True)
        old, fields = self.now["system"]["object_mm"], self.now["fields"]
        if distance == old:
            return False
        pupil = self.result.para["ep_position"]
        pupil = pupil if math.isfinite(pupil) else 0.0
        if math.isinf(old):
            fields = [-math.tan(math.radians(f)) * (distance + pupil) for f in fields]
        elif math.isinf(distance):
            fields = [max(-89.0, min(89.0, -math.degrees(math.atan2(f, old + pupil)))) for f in fields]
        elif old + pupil:
            fields = [f * (distance + pupil) / (old + pupil) for f in fields]
        system = rebuild(self.now["system"], object_mm=distance, field=0.0, vignetting=None)
        return self._take(system=system, fields=[round(f, 9) + 0.0 for f in fields])

    def set_stop(self, surface):
        """Another surface becomes the stop. When it has no free diameter it gets the present height of the marginal ray."""
        i, rows = self._index(surface), self._surfaces()
        if rows[i]["ap"] is None:
            height = abs(self.result.para["marginal"]["y"][i])
            rows[i]["ap"] = height if math.isfinite(height) and height > 1e-3 else self.result.semi[i]
        return self._put(rows, stop=i)

    def set_image(self, value):
        """Distance from the last surface to the image plane in mm; "auto": the paraxial image."""
        return self.set(self.count, "thickness", value)

    def set_fields(self, *fields):
        """The fields: angles in degrees (object at infinity) or heights of the object point in mm."""
        far = math.isinf(self.now["system"]["object_mm"])
        return self._take(fields=number_list(fields[0] if len(fields) == 1 else fields, "fields", MAX_FIELDS, "10",
                                             low=-89.0 if far else -LARGEST, high=89.0 if far else LARGEST))

    def set_wavelengths(self, *waves, primary=None):
        """The wavelengths in um; the middle one of the list is the main one unless *primary* (counted from 1) says another."""
        waves = number_list(waves[0] if len(waves) == 1 else waves, "wavelengths", MAX_WAVES, "0.5876", low=0.1, high=20.0)
        primary = len(waves) // 2 if primary is None else _count(primary, len(waves), "wavelengths")
        system = rebuild(self.now["system"], wavelength_um=waves[primary])
        check_glasses(system, waves)
        return self._take(system=system, waves=waves, primary=primary)

    def move(self, surface, dz):
        """Shift a surface along the axis; its neighbours stay, and it cannot pass them. Returns the shift that was possible."""
        return self._move(self._index(surface), number(dz, "S%s" % str(surface).lstrip("Ss"), "0.5"), self._surfaces())

    def _move(self, i, dz, rows):
        signs, system, settings = self.result.signs, self.now["system"], {}
        room = [-INF, INF]
        if i > 0:
            room = [-rows[i - 1]["t"], INF] if signs[i - 1] > 0 else [-INF, rows[i - 1]["t"]]
        elif not math.isinf(system["object_mm"]):
            room = [-system["object_mm"] * 0.999, INF]
        behind = rows[i]["t"] if system["image_mm"] is None or i < len(rows) - 1 else None
        if behind is not None:
            room = [room[0], min(room[1], behind)] if signs[i] > 0 else [max(room[0], -behind), room[1]]
        dz = max(room[0], min(room[1], dz))
        if i > 0:
            rows[i - 1]["t"] = max(0.0, rows[i - 1]["t"] + signs[i - 1] * dz)
            self._free(rows[i - 1], "t")
        elif not math.isinf(system["object_mm"]):
            settings["object_mm"] = system["object_mm"] + dz
        if behind is not None:
            rows[i]["t"] = max(0.0, behind - signs[i] * dz)
            self._free(rows[i], "t")
        elif i == len(rows) - 1 and system["image_mm"] is not None:
            settings["image_mm"] = system["image_mm"] - signs[i] * dz
        self._put(rows, **settings)
        return dz

    def bend(self, surface, height, dz):
        """Change the curvature so that the surface comes *dz* further to the right at the *height* above the axis. Returns the radius."""
        return self._bend(self._index(surface), number(height, "height", "5"), number(dz, "dz", "0.1"), self._surfaces())

    def _bend(self, i, height, dz, rows):
        row = rows[i]
        if row.get("f") is not None:
            raise ValueError("S%d is an ideal lens: it has no radius" % (i + 1))
        if height == 0:
            raise ValueError("a surface is bent at a height above the axis, not on it")
        k = max(0.0, 1.0 + row["k"])
        deep = float(sag({**row, "asph": (), "a2": 0.0, "odd": ()}, height)) + dz
        limit = max(self.result.semi[i], abs(height)) * math.sqrt(k) * 1.0005            # no surface ends inside its free diameter
        radius = INF if abs(deep) < 1e-9 * abs(height) else (height * height + (1.0 + row["k"]) * deep * deep) / (2.0 * deep)
        if abs(deep) * math.sqrt(k) >= abs(height) or abs(radius) < limit:
            radius = math.copysign(max(limit, 1e-3), deep)
        row["R"] = INF if abs(radius) > 1e6 else float("%.6g" % radius)
        self._free(row, "c")
        self._put(rows)
        return row["R"]

    # a drag of the mouse: grab, any number of drag_to, drop. One step of undo; meanwhile the spots have fewer points.
    def grab(self, surface, how="move", at=(0.0, 0.0)):
        """Begin to drag a surface: *how* "move" (along the axis) or "bend" (curvature); *at* = (z, y) in mm where it is held."""
        i = self._index(surface)
        if how not in ("move", "bend"):
            raise ValueError("a surface is dragged to move or to bend it, not to %s" % how)
        if how == "bend" and abs(at[1]) < 1e-9:
            raise ValueError("a surface is bent at a height above the axis, not on it")
        _ = self.first                                             # the comparison is there before the lens moves
        self._hold = {"i": i, "how": how, "at": (float(at[0]), float(at[1])), "state": self.now}
        self.selection = ("surface", i)

    def drag_to(self, z):
        """The mouse is now at *z*. Returns whether the lens has changed."""
        hold = self._hold
        if hold is None:
            raise ValueError("nothing is being dragged; begin with grab")
        before, held = self.now, self.result
        rows, self.now = [dict(s) for s in hold["state"]["system"]["surfaces"]], hold["state"]           # always from the beginning: no drift
        try:
            if hold["how"] == "move":
                self._move(hold["i"], z - hold["at"][0], rows)
            else:
                self._bend(hold["i"], hold["at"][1], z - hold["at"][0], rows)
        except ValueError:                                       # this place is impossible: the last possible one stays
            self.now, self._result = before, held
            return False
        changed = self.now != before
        self._result = None if changed else held
        return changed

    def drop(self):
        """End of the drag: all rays again, and one step of undo."""
        hold, self._hold = self._hold, None
        if hold is None:
            return False
        self._result = self._warm = None
        if self.now == hold["state"]:
            self.now = hold["state"]
            return False
        self._undo.append(hold["state"])
        self._redo.clear()
        return True

    def cancel(self):
        """Escape: the surface goes back to where it was grabbed."""
        hold, self._hold = self._hold, None
        if hold is not None:
            self.now, self._result, self._warm = hold["state"], None, None
        return hold is not None

    def can_undo(self):
        return bool(self._undo)

    def can_redo(self):
        return bool(self._redo)

    def undo(self):
        """One step back. ``False`` when there is none."""
        return self._travel(self._undo, self._redo)

    def redo(self):
        return self._travel(self._redo, self._undo)

    def _travel(self, source, target):
        self.cancel()
        if not source:
            return False
        target.append(self.now)
        self.now, self._result = source.pop(), None
        self._sound()
        return True

    def reset(self):
        """Back to the start values (this can be undone, too)."""
        self.cancel()
        return self._take(**self.start)

    def changes(self):
        """What differs from the start: ``[(place, what, start, now), ...]``."""
        a, b, out = self.start["system"], self.now["system"], []
        if a["object_mm"] != b["object_mm"]:
            out.append(("object", "t", a["object_mm"], b["object_mm"]))
        if a["stop"] != b["stop"]:
            out.append(("stop", "surface", "S%d" % (a["stop"] + 1), "S%d" % (b["stop"] + 1)))
        for i, (x, y) in enumerate(zip(a["surfaces"], b["surfaces"])):
            for key in ("R", "t", "n", "ap", "k"):
                if x[key] != y[key]:
                    old, new = (v[key] and 2 * v[key] if key == "ap" else v[key] for v in (x, y))
                    out.append(("S%d" % (i + 1), key, old, new))
        if a["image_mm"] != b["image_mm"]:
            out.append(("image", "t", a["image_mm"], b["image_mm"]))
        if self.start["fields"] != self.now["fields"] and a["object_mm"] == b["object_mm"]:
            out.append(("fields", "", self.start["fields"], self.now["fields"]))
        if self.start["waves"] != self.now["waves"]:
            out.append(("wavelengths", "", self.start["waves"], self.now["waves"]))
        return out

    # -- selection and view --------------------------------------------------------- #
    def select_surface(self, surface):
        self.selection = ("surface", self._index(surface))

    def select_ray(self, field, wave, ray):
        """Field, wavelength and ray, counted from 1 (ray 1 = lower rim of the stop, the middle one = chief ray)."""
        self.selection = ("ray", _count(field, len(self.now["fields"]), "fields"), _count(wave, len(self.now["waves"]), "wavelengths"),
                          _count(ray, self.rays, "rays"))

    def clear_selection(self):
        self.selection = None

    def step(self, by):
        """The next (1) or previous (-1) surface, or ray when a ray is selected."""
        s = self.selection
        if s and s[0] == "ray":
            self.selection = (*s[:3], max(0, min(self.rays - 1, s[3] + by)))
        else:
            self.selection = ("surface", max(0, min(self.count - 1, s[1] + by)) if s else (0 if by > 0 else self.count - 1))

    def set_side(self, side):
        """Rays from the "object" or from the "image" side."""
        if side not in ("object", "image"):
            raise ValueError("rays come from the side object or image, not %s" % side)
        if side == "image" and not tracing.is_plain(self.now["system"]):
            raise ValueError("rays from the image side need a lens without mirrors, tilts and decentres")
        if side != self.side:
            self.cancel()
            self.side, self._result = side, None

    def show_field(self, field, on=None):
        """Show or hide a field (counted from 1); without *on* the other way round."""
        self._toggle(self.hidden_fields, _count(field, len(self.now["fields"]), "fields"), on)

    def show_wavelength(self, wave, on=None):
        self._toggle(self.hidden_waves, _count(wave, len(self.now["waves"]), "wavelengths"), on)

    @staticmethod
    def _toggle(hidden, i, on):
        if i in hidden if on is None else on:
            hidden.discard(i)
        else:
            hidden.add(i)

    def set_colour(self, by):
        if by not in ("field", "wavelength"):
            raise ValueError("rays are coloured by field or by wavelength, not by %s" % by)
        self.colour = by

    def set_panel(self, name):
        if name not in PANELS:
            raise ValueError("panels are %s, not %s" % (", ".join(PANELS), name))
        self.panel = name

    def set_stretch(self, factor):
        """Draw heights larger than lengths; 1 = equal scales. The drawing says so."""
        self.view["stretch"] = number(factor, "stretch", "3", low=1.0, high=100.0)

    def set_zoom(self, zoom=None, at=None, area=None, size=(900, 500)):
        """*zoom*: "fit", "1:1" (real size on a screen with 96 dots per inch), "in", "out" or a multiple of the real size. *at* = (z, y) in the
        middle, *area* = (z, y, width, height) in mm with (z, y) the lower left corner. *size*: pixels of the drawing."""
        from fullseye_view_lens_draw import REAL, Frame
        frame = Frame(self, *size)
        view = {"mode": "free", "scale": frame.scale, "at": frame.at}
        if area is not None:
            box = numbers(area, 4, "area is z, y, width, height in mm")
            if box[2] <= 0 or box[3] <= 0:
                raise ValueError("area is z, y, width, height in mm; width and height must be larger than 0")
            view["scale"] = min(frame.w / box[2], frame.h / (box[3] * self.view["stretch"]))
            view["at"] = (box[0] + box[2] / 2, box[1] + box[3] / 2)
        if at is not None:
            view["at"] = tuple(numbers(at, 2, "at is z, y in mm"))
        if zoom is not None:
            word = str(zoom).strip().casefold().replace(" ", "")
            if word in ("fit", "whole", "all", "reset", "window"):
                view["mode"] = "fit" if at is None else "free"
            elif word in ("1:1", "actual", "1x", "100%"):
                view["scale"] = REAL
            elif word in ("in", "+", "out", "-"):
                view["scale"] *= 1.6 if word in ("in", "+") else 1 / 1.6
            else:
                try:
                    factor = float(word.rstrip("x%")) / (100 if word.endswith("%") else 1)
                except ValueError:
                    factor = -1.0
                if not (math.isfinite(factor) and factor > 0):
                    raise ValueError('zoom is "fit", "1:1", "in", "out" or a factor such as 4')
                view["scale"] = REAL * factor
        view["scale"] = max(1e-4, min(5000.0, view["scale"]))
        self.view.update(view)

    def zoom_at(self, factor, x, y, size):
        """The wheel: the point under the mouse stays where it is."""
        from fullseye_view_lens_draw import Frame
        frame = Frame(self, *size)
        z, h = frame.mm(x, y)
        scale = max(1e-4, min(5000.0, frame.scale * factor))
        part = frame.scale / scale
        self.view.update(mode="free", scale=scale, at=(z + (frame.at[0] - z) * part, h + (frame.at[1] - h) * part))

    def pan(self, dx, dy, size):
        """Move the drawing by pixels."""
        from fullseye_view_lens_draw import Frame
        frame = Frame(self, *size)
        self.view.update(mode="free", scale=frame.scale, at=(frame.at[0] - dx / frame.scale, frame.at[1] + dy / (frame.scale * self.view["stretch"])))

    def pick(self, x, y, size, reach=5.0):
        """What is under a pixel of the drawing: ``[("surface", i) or ("ray", field, wave, k), ...]``, nearest first."""
        from fullseye_view_lens_draw import pick
        return pick(self, x, y, size, reach)

    def click(self, x, y, size):
        """A click selects what is there; another click at the same place takes the next thing under the mouse; empty space selects nothing."""
        found = self.pick(x, y, size)
        if self.selection in found:
            self.selection = found[(found.index(self.selection) + 1) % len(found)]
        else:
            self.selection = found[0] if found else None
        return self.selection

    def keep_from(self, old):
        """This lens replaces *old* in the window: zoom, selection, side and panel stay where they still make sense."""
        self.code, self.colour, self.lost, self.panel = old.code, old.colour, old.lost, old.panel
        if old.side == "image" and tracing.is_plain(self.now["system"]):
            self.side = "image"
        self.view["stretch"] = old.view["stretch"]
        extent = [abs(r.end_z) + abs(r.z[-1]) + 1e-9 for r in (old.result, self.result)]
        if old.view["mode"] != "fit" and 0.5 < extent[1] / extent[0] < 2.0:
            self.view = dict(old.view)
        self.selection = old.selection if self._fits(old.selection) else None
        if len(old.now["fields"]) == len(self.now["fields"]):
            self.hidden_fields = set(old.hidden_fields)
        if len(old.now["waves"]) == len(self.now["waves"]):
            self.hidden_waves = set(old.hidden_waves)

    # -- numbers -------------------------------------------------------------------- #
    def numbers(self, result=None):
        """The figures of the head line and of the panel, as plain numbers (``None`` when there is none)."""
        r = result or self.result
        p, angular = r.para, math.isinf(r.goal)

        def good(v):
            return None if v is None or math.isnan(v) else float(v)
        return {"focal_length": good(p["efl"]), "back_focus": good(p["bfl"]), "f_number": good(p["fno"]), "image_distance": good(r.image_mm),
                "image_follows_focus": r.auto_image, "total_length": good(float(np.ptp(r.z)) + (r.image_mm if math.isfinite(r.image_mm) else 0.0)),
                "object_distance": float(r.system["object_mm"]), "magnification": None if r.far else good(p["magnification"]),
                "na_image": good(p["na_image"]), "spot_unit": "arcmin" if angular else "um",
                "spot_rms": [good(v if angular else v * 1000.0) for v in r.rms], "lost_rays": r.lost, "rays": len(r.fields) * len(r.waves) * len(r.q)}

    def field_name(self, f, result=None):
        r = result or self.result
        return show(r.fields[f], 2) + ("°" if r.far else " mm")

    def reason(self, why, surface, code=None):
        """Why a ray is lost; *surface* 0-based."""
        words = tr(REASONS[why], code or self.code)
        return words % ("S%d" % (surface + 1)) if "%s" in words else words

    def _loss(self, at):
        r = self.result
        why = int(r.rays.why[at])
        if not why:
            return None
        row = int(r.rays.at[at])
        surface = r.path.order[row] if 0 <= row < len(r.path.order) else -1
        return {"reason": self.reason(why, surface), "surface": "S%d" % (surface + 1) if surface >= 0 else None, "code": why}

    def surface_info(self, surface):
        """Everything about one surface. The marginal ray belongs to the field nearest to the axis, the chief ray to the outermost; both are real
        rays of the main wavelength, with the paraxial height beside."""
        i, r = self._index(surface), self.result
        s = r.system["surfaces"][i]
        out = {"surface": "S%d" % (i + 1), "radius": s["R"], "curvature": 0.0 if math.isinf(s["R"]) else 1.0 / s["R"], "thickness": s["t"],
               "glass": glass_name(s["n"]) or "air", "index": s["n_value"], "conic": s["k"], "asphere": list(s["asph"]), "diameter": 2.0 * r.semi[i],
               "diameter_given": s["ap"] is not None, "stop": i == r.system["stop"], "mirror": s["mirror"], "vertex_z": float(r.z[i]),
               "marginal": None, "chief": None}
        if r.rays is None:
            return out
        row, got = r.path.order.index(i), r.rays
        axis, outer = int(np.argmin(np.abs(r.fields))), int(np.argmax(np.abs(r.fields)))
        scale = math.tan(math.radians(r.fields[outer])) if r.far else r.fields[outer]
        for key, f, k, factor in (("marginal", axis, len(r.q) - 1, 1.0), ("chief", outer, r.middle, scale)):
            at = (r.primary * len(r.fields) + f) * r.each + k
            there = got.why[at] == 0 or got.at[at] >= row
            missed = got.at[at] == row and got.why[at] in (tracing.MISSED, tracing.BEHIND)
            facts = {"field": r.fields[f], "height": float(got.y[row + 1, at]) if there and not missed else None,
                     "angle_before": _plain(got.deg[row, at]) if there else None, "angle_after": _plain(got.deg[row + 1, at]),
                     "incidence": _degrees(got.cos_i[row, at]) if there else None, "refraction": _degrees(got.cos_t[row, at]) if there else None,
                     "lost": self._loss(at)}
            if r.side == "object" and (key == "chief" or r.fields[axis] == 0.0):
                facts["paraxial_height"] = r.para[key]["y"][i] * factor
                facts["paraxial_angle_after"] = math.degrees(math.atan(r.para[key]["u"][i] * factor))
            out[key] = facts
        return out

    def ray_info(self, field, wave, ray):
        """Heights, angles, incidence and refraction of one ray on every surface, its path and the reason when it is lost. Counted from 1.

        The path counts from the object point, or from the wave front through the first vertex when the object is at infinity; it ends at the
        image plane, at the loss, or at the last surface when the image is virtual or at infinity."""
        r = self.result
        if r.rays is None:
            raise ValueError("there are no rays: %s" % r.trouble)
        f, w, k = _count(field, len(r.fields), "fields"), _count(wave, len(r.waves), "wavelengths"), _count(ray, len(r.q), "rays")
        at, got = (w * len(r.fields) + f) * r.each + k, r.rays
        why, ends, rows = int(got.why[at]), int(got.at[at]) if got.why[at] else len(r.path.parts), []
        for row in range(min(ends + 1, len(r.path.parts))):
            broken = bool(why) and row == ends
            missed = broken and why in (tracing.MISSED, tracing.BEHIND)
            rows.append({"surface": "S%d" % (r.path.order[row] + 1), "z": float(r.path.back(got.z[row + 1, at])),
                         "height": None if missed else float(got.y[row + 1, at]), "angle_before": _plain(got.deg[row, at]),
                         "angle_after": None if broken else _plain(got.deg[row + 1, at]),
                         "incidence": None if missed else _degrees(got.cos_i[row, at]),
                         "refraction": None if missed or broken and why == tracing.TOTAL else _degrees(got.cos_t[row, at])})
        end, to_image, height = 0.0, math.isfinite(r.goal) and r.goal >= 0.0, float(got.y[-1, at])
        if not why and not (to_image and abs(r.path.image_z - (r.path.z[-1] + r.path.end * r.goal)) < 1e-9):
            end = float((got.z[-1, at] - got.z[-2, at]) / got.N[at])                 # the drawing ends somewhere else: that piece is no part of the path
            if to_image:                                         # but the way to the real end is
                rest = float(_goal_distance(r, got)[at])
                to_image = math.isfinite(rest)
                end, height = (end - rest, float(got.y[-2, at] + rest * got.M[at])) if to_image else (end, height)
        begin = 0.0
        if math.isinf(r.path.object_mm):
            slope = math.radians(got.deg[0, at])
            begin = float((got.z[0, at] - r.path.z[0]) * math.cos(slope) + got.y[0, at] * math.sin(slope))
        out = {"field": r.fields[f], "wavelength": r.waves[w], "pupil": float(r.q[k]), "surfaces": rows, "loss": self._loss(at), "side": r.side,
               "path": float(got.path[at]) + begin - end,
               "optical_path": float(got.opl[at]) + float(r.path.index[0][w]) * begin - float(r.path.index[-1][w]) * end, "path_to_image": bool(to_image), "image_height": None,
               "critical_angle": None, "exit_angle": None if why else _plain(got.deg[-1, at])}
        if not why and to_image:
            out["image_height"] = height
        elif why == tracing.TOTAL:
            out["critical_angle"] = math.degrees(math.asin(min(1.0, r.path.index[ends + 1][w] / r.path.index[ends][w])))
        return out

    # -- tables for the panels ------------------------------------------------------- #
    hidden = frozenset()                                         # what the window does not show: "names", "dimensions", "scale", "selection"

    def surface_table(self):
        """``(head, rows)``: the object, every surface, the image. A cell is ``(text, changed, editable)``."""
        r, t, now, was = self.result, self.t, self.now["system"], self.start["system"]
        head = ["", t("Radius"), t("Thickness"), t("Glass"), t("Free Ø")]
        nothing = ("", False, False)
        rows = [[(t("Object"), False, False), nothing, (show(now["object_mm"]), now["object_mm"] != was["object_mm"], True),
                 (glass_name(_object_medium(now)), False, False), nothing]]
        for i, (s, old) in enumerate(zip(now["surfaces"], was["surfaces"])):
            last, ideal = i == self.count - 1, s.get("f") is not None
            distance = r.image_mm if last else s["t"]
            auto = " " + t("auto")
            rows.append([("S%d" % (i + 1) + (" " + t("stop") if i == now["stop"] else ""), (i == now["stop"]) != (i == was["stop"]), False),
                         ("f %s" % show(s["f"]) if ideal else show(s["R"]), s["R"] != old["R"], not ideal),
                         (show(distance) + (auto if last and r.auto_image else ""), s["t"] != old["t"] or last and now["image_mm"] != was["image_mm"], True),
                         ("⟲" if s["mirror"] else glass_name(s["n"]), s["n"] != old["n"], not ideal and not s["mirror"]),
                         (show(2 * r.semi[i], 3) + ("" if s["ap"] is not None else auto), s["ap"] != old["ap"], True)])
        rows.append([(t("Image"), False, False), (show(now.get("image_R", INF)), False, False), nothing, nothing, nothing])
        return head, rows

    def edit_cell(self, row, column, text):
        """The person has typed into the table of :meth:`surface_table`."""
        what = {1: "radius", 2: "thickness", 3: "glass", 4: "diameter"}.get(column)
        if what is None or not 0 <= row <= self.count or row == 0 and what != "thickness":
            raise ValueError("this cell cannot be edited")
        text = str(text).strip()
        if what in ("thickness", "diameter") and text.endswith(self.t("auto")):
            text = "auto"
        return self.set(row, what, text)

    def values(self):
        """The panel "Values": ``{"title", "head", "rows", "wide"}`` for the selection, or for the whole lens. *wide*: rows whose second cell takes
        the rest of the line. A row that begins with "§" is a second head."""
        s = self.selection
        if s and s[0] == "surface":
            return self._surface_values(s[1])
        if s and self.result.rays is not None:
            return self._ray_values(*s[1:])
        a, b, t, rows, wide = self.numbers(), self.numbers(self.first), self.t, [], []
        for words, key, unit, digits in (("Focal length f′", "focal_length", " mm", 3), ("Back focus", "back_focus", " mm", 3), ("F-number", "f_number", "", 3),
                                         ("Image distance", "image_distance", " mm", 3), ("Total length", "total_length", " mm", 3),
                                         ("Magnification", "magnification", "", 4), ("Image-side NA", "na_image", "", 4)):
            if a[key] is not None:
                rows.append([t(words), show(a[key], digits) + ("" if math.isinf(a[key]) else unit), _difference(a[key], b[key], digits)])
        unit, same = "′" if a["spot_unit"] == "arcmin" else " µm", len(a["spot_rms"]) == len(b["spot_rms"]) and a["spot_unit"] == b["spot_unit"]
        for f, v in enumerate(a["spot_rms"]):
            rows.append(["%s %s" % (t("Spot RMS"), self.field_name(f)), "–" if v is None else show(v, 2) + unit,
                         _difference(v, b["spot_rms"][f], 2) if same else ""])
        if self.result.trouble:
            wide.append(len(rows))
            rows.append([t("Reason"), self.result.trouble, ""])
        for (why, i), count in self._why_lost():
            wide.append(len(rows))
            rows.append(["%d ×" % count, self.reason(why, i), ""])
        return {"title": self.name or t("Values"), "head": [t("Quantity"), t("Now"), t("Change")], "rows": rows, "wide": wide}

    def _why_lost(self):
        return sorted(self.result.reasons.items(), key=lambda e: -e[1])

    def _surface_values(self, i):
        t, info = self.t, self.surface_info(i + 1)
        s, old = self.now["system"]["surfaces"][i], self.start["system"]["surfaces"][i]
        distance = self.result.image_mm if i == self.count - 1 else s["t"]
        was = "%s: " % t("start")
        rows = [[t("Radius"), show(s["R"]) + ("" if math.isinf(s["R"]) else " mm"),
                 was + show(old["R"]) if math.isinf(s["R"]) != math.isinf(old["R"]) else _difference(s["R"], old["R"], 4)],
                [t("Thickness"), show(distance) + ("" if math.isinf(distance) else " mm") + ("" if s["t"] is not None else " " + t("auto")), _difference(s["t"], old["t"], 4)],
                [t("Glass"), info["glass"], "" if s["n"] == old["n"] else was + (glass_name(old["n"]) or "air")],
                [t("Index"), show(info["index"], 5), ""],
                [t("Free Ø"), show(info["diameter"], 3) + " mm", t("given" if info["diameter_given"] else "from the rays")]]
        wide = []
        if info["conic"]:
            rows.append([t("Conic constant"), show(info["conic"], 5), ""])
        if info["asphere"]:
            wide.append(len(rows))
            rows.append([t("Aspheric terms"), "  ".join("%.3g" % a for a in info["asphere"]), ""])
        if info["marginal"]:
            pair = info["marginal"], info["chief"]
            rows.append(["§", t("Marginal ray"), "%s %s" % (t("Chief ray"), self.field_name(int(np.argmax(np.abs(self.result.fields)))))])
            for words, key, unit, digits in (("Height", "height", " mm", 4), ("Paraxial", "paraxial_height", " mm", 4), ("Angle before", "angle_before", "°", 3),
                                             ("Angle after", "angle_after", "°", 3), ("Incidence", "incidence", "°", 3), ("Refraction", "refraction", "°", 3)):
                if any(x.get(key) is not None for x in pair):
                    rows.append([t(words), *("–" if x.get(key) is None else show(x[key], digits) + unit for x in pair)])
        return {"title": info["surface"] + (" · " + t("Stop") if info["stop"] else ""), "head": [t("Quantity"), t("Now"), t("Change")], "rows": rows, "wide": wide}

    def _ray_values(self, f, w, k):
        t, info = self.t, self.ray_info(f + 1, w + 1, k + 1)
        loss = info["loss"]
        rows = [[t("Reaches the image"), t("yes") if not loss else "%s: %s" % (t("no"), loss["reason"])]]
        if info["critical_angle"]:
            rows.append([t("Critical angle"), show(info["critical_angle"], 3) + "°"])
        begin = t("%s from the wave front at S1") if math.isinf(self.result.path.object_mm) else "%s"
        rows.append([t("Path to the loss") if loss else t("Total path"), begin % (show(info["path"]) + " mm" + ("" if loss or info["path_to_image"] else " → %s" % info["surfaces"][-1]["surface"]))])
        rows.append([t("Optical path"), show(info["optical_path"]) + " mm"])
        rows.insert(0, [t("Field"), "%s · %s µm · %s %s" % (self.field_name(f), show(info["wavelength"]), t("Pupil"), show(info["pupil"], 3))])
        if info["image_height"] is not None:
            rows.append(["%s: %s" % (t("Image") if info["side"] == "object" else t("Object"), t("Height")), show(info["image_height"]) + " mm"])
        wide = list(range(len(rows)))
        rows = [[*row, "", "", ""] for row in rows] + [["§" + t("Surface"), t("Height"), t("Angle"), t("Incidence"), t("Refraction")]]
        rows += [[s["surface"], show(s["height"]), show(s["angle_after"], 3), show(s["incidence"], 3), show(s["refraction"], 3)] for s in info["surfaces"]]
        title = "%s %d · %s · %s µm · %s %s" % (t("Ray"), k + 1, self.field_name(f), show(info["wavelength"]), t("Pupil"), show(info["pupil"], 3))
        return {"title": title, "head": [t("Quantity"), "", "", "", ""], "rows": rows, "wide": wide}

    # -- words ---------------------------------------------------------------------- #
    def sentence(self):
        """One sentence for an AI model, in English: the lens, what it does, what is lost, what was changed, what is selected."""
        a, r, now = self.numbers(), self.result, self.now

        def mm(v):
            return show(v, 3) + ("" if v is None or math.isinf(v) else " mm")

        def many(things, word):
            return "%d %s%s" % (len(things), word, "" if len(things) == 1 else "s")

        def say(v):
            return "none" if v is None else show(v) if isinstance(v, (int, float)) else ", ".join(map(show, v)) if isinstance(v, list) else glass_name(v)
        parts = ["%s: %d surfaces, f' = %s, F/%s, %s, %s up to %s, %s" % (
            "Lens %s" % json.dumps(self.name, ensure_ascii=False) if self.name else "Lens", self.count, mm(a["focal_length"]), show(a["f_number"], 2),
            "object at infinity" if r.far else "object at %s" % mm(now["system"]["object_mm"]), many(now["fields"], "field"),
            self.field_name(int(np.argmax(np.abs(now["fields"])))), many(now["waves"], "wavelength"))]
        if r.side == "image":
            parts.append("the rays come from the image side")
        if r.trouble:
            parts.append("no rays: %s" % r.trouble)
        else:
            parts.append("RMS spot radius %s %s" % (" / ".join(show(v, 2) for v in a["spot_rms"]), a["spot_unit"]))
            why = ", ".join("%d %s" % (n, self.reason(w, i, "en")) for (w, i), n in self._why_lost()[:3])
            parts.append("%d of %d rays are lost (%s)" % (r.lost, a["rays"], why) if r.lost else "all %d rays arrive" % a["rays"])
        changes = self.changes()
        if changes:
            told = ", ".join(("%s %s %s -> %s" % (place, _word(place, key), say(old), say(new))).replace("  ", " ")
                             for place, key, old, new in changes[:4])
            parts.append("changed from the start values: %s%s" % (told, " and %d more" % (len(changes) - 4) if len(changes) > 4 else ""))
        s = self.selection
        if s:
            parts.append("selected: S%d" % (s[1] + 1) if s[0] == "surface" else "selected: ray %d of field %d, wavelength %d" % (s[3] + 1, s[1] + 1, s[2] + 1))
        if self.view["stretch"] != 1.0:
            parts.append("the drawing stretches heights %s times" % show(self.view["stretch"], 2))
        return "; ".join(parts) + "."

    COMMANDS = ("set S3 radius 25.5 | thickness 2 | glass N-BK7 | diameter 20 | conic -1; move S3 0.5; bend S3 5 0.1; object 500 | inf; image auto | 48; "
                "stop S4; fields 0 7 10; wavelengths 0.486 0.588 0.656; select S3 | ray 2 1 21 | none; side object | image; zoom fit | 1:1 | 4; "
                "stretch 3; colour field | wavelength; lost on | off; field 2 on | off; wavelength 1 on | off; panel values | table | spots | curves; "
                "undo; redo; reset; numbers")

    def command(self, text):
        """The same as with the mouse, as text; several commands with ``;`` between them. When one is wrong the lens stays as it was before all of
        them. Returns :meth:`sentence`."""
        text = text if isinstance(text, str) else " ".join(map(str, text if isinstance(text, (list, tuple)) else ()))
        if not text.strip(" ;\n"):
            raise ValueError("a command was expected: %s" % self.COMMANDS)
        self.drop()
        now, undo, redo, part = self.now, list(self._undo), list(self._redo), ""
        try:
            for part in filter(None, (p.strip() for p in text.split(";"))):
                self._command(part)
        except ValueError as exc:
            self.now, self._undo, self._redo, self._result = now, undo, redo, None
            self._sound()
            raise ValueError("%s (command: %s)" % (exc, part)) from None
        return self.sentence()

    def _command(self, text):
        word, _, rest = text.partition(" ")
        word, rest = word.casefold(), rest.strip()
        parts = rest.split()

        def need(count, usage):
            if len(parts) < count:
                raise ValueError("%s was expected" % usage)

        def switch(value):
            if value.casefold() not in ("on", "off"):
                raise ValueError("on or off was expected, not %s" % value)
            return value.casefold() == "on"
        single = {"object": self.set_object, "image": self.set_image, "stop": self.set_stop, "side": self.set_side, "colour": self.set_colour,
                  "color": self.set_colour, "panel": self.set_panel, "stretch": self.set_stretch, "zoom": self.set_zoom}
        if word in single:
            need(1, "%s and a value" % word)
            single[word](rest)
        elif word == "set":
            need(3, "set S3 radius 25.5")
            self.set(parts[0], parts[1], " ".join(parts[2:]))
        elif word == "move":
            need(2, "move S3 0.5")
            self.move(parts[0], parts[1])
        elif word == "bend":
            need(3, "bend S3 HEIGHT DZ")
            self.bend(*parts[:3])
        elif word in ("fields", "wavelengths"):
            need(1, "%s and numbers" % word)
            (self.set_fields if word == "fields" else self.set_wavelengths)(rest.replace(", ", " "))
        elif word == "select":
            need(1, "select S3, select ray 2 1 21 or select none")
            if parts[0].casefold() == "ray":
                need(4, "select ray FIELD WAVELENGTH RAY")
                self.select_ray(*parts[1:4])
            elif parts[0].casefold() == "none":
                self.clear_selection()
            else:
                self.select_surface(parts[0])
        elif word == "lost":
            need(1, "lost on or lost off")
            self.lost = switch(parts[0])
        elif word in ("field", "wavelength"):
            need(2, "%s 2 off" % word)
            (self.show_field if word == "field" else self.show_wavelength)(parts[0], switch(parts[1]))
        elif word in ("undo", "redo"):
            if not getattr(self, word)():
                raise ValueError("there is nothing to %s" % word)
        elif word == "reset":
            self.reset()
        elif word == "save":                                     # a command never touches files: the caller has to be asked where it may write
            raise ValueError('a file is written by the action save: fullseye windows save NAME FILE')
        elif word != "numbers":
            raise ValueError("unknown command %s; use %s" % (word, self.COMMANDS))

    # -- files ---------------------------------------------------------------------- #
    def csv(self, what="surfaces", separator=","):
        """"surfaces", "values" (the panel), "rays" (every ray on every surface), "spots" or "curves"; decimal points, full precision."""
        r, out = self.result, io.StringIO()
        writer = csv_module.writer(out, delimiter=separator, lineterminator="\n")

        def write(row):
            writer.writerow(["" if v is None or isinstance(v, float) and math.isnan(v) else repr(float(v)) if isinstance(v, (float, np.floating)) else v
                             for v in row])
        if what not in ("surfaces", "values", "rays", "spots", "curves"):
            raise ValueError("a table is surfaces, values, rays, spots or curves, not %s" % what)
        if what not in ("surfaces", "values") and r.rays is None:
            raise ValueError("there are no rays: %s" % r.trouble)
        unit = "arcmin" if math.isinf(r.goal) else "mm"
        if what == "surfaces":
            write(["surface", "radius_mm", "thickness_mm", "glass", "index", "conic", "free_diameter_mm", "diameter_given", "stop"])
            write(["object", "", r.system["object_mm"], glass_name(_object_medium(r.system)), r.system["index_object"], "", "", "", ""])
            for i, s in enumerate(r.system["surfaces"]):
                write(["S%d" % (i + 1), s["R"], r.image_mm if i == self.count - 1 else s["t"], glass_name(s["n"]) or "air", s["n_value"], s["k"],
                       2 * r.semi[i], int(s["ap"] is not None), int(i == r.system["stop"])])
        elif what == "values":
            table = self.values()
            write([table["title"]])
            write(table["head"])
            for row in table["rows"]:
                write([c.lstrip("§") for c in row])
        elif what == "rays":
            write(["field", "wavelength_um", "pupil", "surface", "z_mm", "height_mm", "angle_before_deg", "angle_after_deg", "incidence_deg", "refraction_deg", "lost"])
            for f, w, k in np.ndindex(len(r.fields), len(r.waves), len(r.q)):
                info = self.ray_info(f + 1, w + 1, k + 1)
                for j, s in enumerate(info["surfaces"], 1):
                    write([info["field"], info["wavelength"], info["pupil"], *s.values(), info["loss"]["reason"] if info["loss"] and j == len(info["surfaces"]) else ""])
        elif what == "spots":
            write(["field", "wavelength_um", "dx_" + unit, "dy_" + unit])
            for w, f in np.ndindex(len(r.waves), len(r.fields)):
                for x, y in zip(r.spot_x[w, f], r.spot_y[w, f]):
                    if np.isfinite(x):
                        write([r.fields[f], r.waves[w], x, y])
        else:
            write(["field", "wavelength_um", "plane", "pupil", "aberration_" + unit])
            for w, f in np.ndindex(len(r.waves), len(r.fields)):
                for plane, q, v in (("tangential", r.q, r.dev_y[w, f]), ("sagittal", r.qx, r.dev_x[w, f])):
                    for a, b in zip(q, v):
                        write([r.fields[f], r.waves[w], plane, a, b])
        return out.getvalue()

    def picture(self, form="png", size=(1280, 800), theme="panel", scale=2, measure=None):
        """The whole report (drawing, spots, curves, table, values) as the bytes of a PNG or the text of an SVG."""
        import fullseye_view_lens_draw as draw
        ops = draw.report(self, *size, theme=theme, measure=measure)
        return draw.svg(ops, *size, title=self.name or "lens") if form == "svg" else draw.png(ops, *size, scale=scale)

    def to_drawing(self, size=(1280, 800), theme="panel"):
        """The whole report as the drawing type of the package: ``fullseye.show(lens, kind="diagram")``."""
        import fullseye_view_lens_draw as draw
        return draw.to_drawing(draw.report(self, *size, theme=theme), *size, title=self.name or "lens")

    def save(self, path, what=None, size=(1280, 800), theme="panel"):
        """Write ``.png`` or ``.svg`` (the whole report), ``.drawing.json`` (the same as a drawing of the package), ``.csv`` (*what* as in :meth:`csv`), ``.lens.json`` or ``.zmx`` (the lens as it is now).

        Complete or not at all, and never over the file from which the lens was read."""
        path = os.path.abspath(os.path.expanduser(os.fspath(path)))
        folder, lower = os.path.dirname(path), path.lower()
        if not os.path.isdir(folder):
            raise ValueError("there is no folder %s" % folder)
        if self.source and os.path.exists(path) and (os.path.realpath(path) == os.path.realpath(self.source)
                                                     or os.path.exists(self.source) and os.path.samefile(path, self.source)):
            raise ValueError("%s is the file from which this lens was read; give another name, the original stays as it is" % path)
        if lower.endswith(".svg"):
            data = self.picture("svg", size, theme).encode("utf-8")
        elif lower.endswith(".png"):
            data = self.picture("png", size, theme)
        elif lower.endswith(".csv"):
            data = ("\ufeff" + self.csv(what or "surfaces")).encode("utf-8")
        elif lower.endswith(".drawing.json"):
            data = self.to_drawing(size, theme).to_json(indent=1).encode("utf-8")
        elif lower.endswith(".json"):
            keep = {**self.now, "name": self.name, "note": self.note}
            if self.template is not None:
                keep["template"] = _pack_template(self.template)
            data = json.dumps({"fullseye_lens": 1, "wavelengths": keep.pop("waves"), **to_json(keep)}, ensure_ascii=False, indent=1).encode("utf-8")
        elif lower.endswith(".zmx"):
            data = self._zmx().encode("ascii", "replace")
        else:
            raise ValueError("%s: use a name that ends in .png, .svg, .csv, .drawing.json, .lens.json or .zmx" % os.path.basename(path))
        handle, temporary = _open_temporary(prefix=".fullseye-", dir=folder)
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(data)
            if os.name != "nt":                                  # a temporary file is private; the result gets the usual rights
                mask = os.umask(0)
                os.umask(mask)
                os.chmod(temporary, 0o666 & ~mask)
            os.replace(temporary, path)
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise
        return path

    def _zmx(self):
        """The lens as text for ``lensfile.lens_file_read``, with the fields and wavelengths of the window."""
        import lensfile
        system, old = self.now["system"], self.template
        template, moved = copy.deepcopy(old), old is not None and old["system"]["object_mm"] != system["object_mm"]
        if template is None or moved or _shown_fields(old["fields"]) != self.now["fields"]:
            template = lensfile._prescription_from_system(system)        # there is no file, or its header does not fit any more
            blank = {"x": 0.0, "weight": 1.0, "vdx": 0.0, "vdy": 0.0, "vcx": 0.0, "vcy": 0.0, "van": 0.0}
            template["fields"] = [{**blank, "y": f, "field": f} for f in self.now["fields"]]
            template["name"] = self.name
            if old is not None:                                  # a field that was in the file keeps its weight
                names = self.now["fields"]
                if moved and len(self.start["fields"]) == len(names):        # they went with the object
                    names = self.start["fields"]
                weights = {f["field"]: f["weight"] for f in reversed(old["fields"])}
                for record, name in zip(template["fields"], names):
                    record["weight"] = weights.get(name, 1.0)
        waves, primary, records = self.now["waves"], self.now["primary"], old["wavelengths"] if old is not None else []
        if records and _shown_waves(records, old["primary"])[0] == waves:         # nothing changed: every record of the file, also those not shown
            template["wavelengths"] = copy.deepcopy(records)
            if records[old["primary"]]["um"] != waves[primary]:
                template["primary"] = next(i for i, w in enumerate(records) if w["um"] == waves[primary])
            else:
                template["primary"] = old["primary"]
        else:
            weights = {w["um"]: w["weight"] for w in reversed(records)}
            template["wavelengths"] = [{"um": w, "weight": weights.get(w, 1.0)} for w in waves]
            template["primary"] = primary
        return lensfile.lens_file_write(template, system=system)["text"]


def _word(place, key):
    """What was changed, for the sentence."""
    return "free diameter" if key == "ap" else "distance" if place in ("object", "image") else NAMES.get(key, key).lower()


def _difference(new, old, digits):
    """"+0.310" when the number has changed visibly, else nothing."""
    if new is None or old is None or not (math.isfinite(new) and math.isfinite(old)) or abs(new - old) < 0.5 * 10.0 ** -digits:
        return ""
    return "%+.*f" % (digits, new - old)
