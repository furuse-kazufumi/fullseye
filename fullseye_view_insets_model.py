# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Small windows over a picture, each with a line to the place it is about. No Qt in here.

An inset is a plain dict: ``number``, ``title``, ``target`` (what the line points at), ``blocks`` (what is in it, from top to bottom), and where it stands.
Targets are kept in pixels of the picture, so the line points at the same pixels however the picture is moved, enlarged or turned; the insets themselves
stand still in the window. Everything is drawn into a ``fullseye_view_chart_draw.Scene``: the window, a PNG and an SVG get the same drawing.

Targets: ``{"point": [x, y]}`` a pixel, ``{"area": [x, y, width, height]}`` as everywhere in the window, ``{"circle": [x, y, radius]}`` and
``{"outline": [[x, y], ...]}`` with the middle of pixel (x, y) at x, y.

Blocks: ``{"zoom": {"area": [...], "factor": 8}}`` the pixels of a place, each one a square of whole screen pixels (both words may be left out);
``{"table": [[name, value, unit, state], ...]}`` (unit and state may be left out; state is ok, ng or warning); ``{"text": "..."}``;
``{"scene": ...}`` a chart, a plot or any other drawing of the package, and ``{"image": array}`` a picture of any size. ``{"zoom": {"of": array, "name":
"after"}}`` shows the same place in another picture of the same size, for example the result of another step.
"""
from __future__ import annotations

import math
import re
from collections import namedtuple

import numpy as np

from fullseye_view_chart_draw import Scene
from fullseye_view_insets_plot import EM
from fullseye_view_insets_words import tr

#: What the window shows now. *size*: logical pixels. *matrix* (a, b, c, d, e, f): x' = a x + c y + e, y' = b x + d y + f, from the picture, where pixel
#: (0, 0) covers 0..1, to the window. *ratio*: screen pixels per logical pixel. *picture*: its width and height.
View = namedtuple("View", "size matrix ratio picture")
#: How a drawing is made: measure(text, size, bold), cut(x, y, w, h) -> uint8 (h, w, 4) as shown in the window, colours by role, size of the letters.
Look = namedtuple("Look", "measure cut colour size")
MARGIN, PAD, GAP = 12, 7, 18                                     # to the edge of the window; inside an inset; between an inset and what it points at
BUTTON = 20
BUTTONS = "full", "window", "fold", "close"
STATES = {"ok": "OK", "ng": "not OK", "warning": "warning"}
BOARD = 8, 240, 200                                              # side of the squares behind transparent pixels, and their two greys: as in the picture window
MOST_LINKS = 12                                                  # more selected points have a frame in the picture, but no line
MOST = 200                                                       # insets of one picture


# --------------------------------------------------------------------------- #
# what the caller gives
# --------------------------------------------------------------------------- #
def _finite(values, count, what):
    try:
        numbers = [float(v) for v in values]
    except (TypeError, ValueError):
        numbers = []
    if len(numbers) != count or not all(map(math.isfinite, numbers)):
        raise ValueError("%s, not %r" % (what, values))
    return numbers


def read_target(target, picture):
    """A target in its full form, checked against the size of the *picture*. Short forms: [x, y], [x, y, width, height], [[x, y], ...]."""
    if target is None:
        return None
    if not isinstance(target, dict):
        target = list(target)
        if target and isinstance(target[0], (list, tuple, np.ndarray)):
            target = {"outline": target}
        elif len(target) in (2, 4):
            target = {"point" if len(target) == 2 else "area": target}
        else:
            raise ValueError("a target is [x, y], [x, y, width, height], a list of points, or {\"circle\": [x, y, radius]}, not %r" % (target,))
    if len(target) != 1 or next(iter(target)) not in ("point", "area", "circle", "outline"):
        raise ValueError("a target has one of point, area, circle and outline, not %s" % ", ".join(map(str, target)))
    (kind, value), (width, height) = next(iter(target.items())), picture
    if kind == "point":
        x, y = (math.floor(v) for v in _finite(value, 2, "a point is x, y in pixels of the picture"))
        box, value = (x, y, x + 1, y + 1), [x, y]
    elif kind == "area":
        value = x, y, w, h = _finite(value, 4, "an area is x, y, width, height in pixels of the picture")
        if w <= 0 or h <= 0:
            raise ValueError("an area needs a width and a height above 0, not %g x %g" % (w, h))
        box = x, y, x + w, y + h
    elif kind == "circle":
        value = x, y, r = _finite(value, 3, "a circle is x, y, radius in pixels of the picture")
        if r <= 0:
            raise ValueError("a circle needs a radius above 0, not %g" % r)
        box = x + .5 - r, y + .5 - r, x + .5 + r, y + .5 + r
    else:
        points = np.asarray(value, np.float64)
        if points.ndim != 2 or points.shape[1] != 2 or len(points) < 3 or not np.isfinite(points).all():
            raise ValueError("an outline is a list of at least 3 points x, y")
        points = points[::max(1, math.ceil(len(points) / 2000))]
        value, box = points.tolist(), (*(points.min(0) + .5), *(points.max(0) + .5))
    if box[0] >= width or box[1] >= height or box[2] <= 0 or box[3] <= 0:
        raise ValueError("this %s is outside of the picture, which has %d x %d pixels" % (kind, width, height))
    return {kind: list(value)}


def target_box(target):
    """(x0, y0, x1, y1) in the picture, where pixel (0, 0) covers 0..1."""
    points = edge_points(target)
    return (*points.min(0), *points.max(0))


def edge_points(target):
    """Points on the target at which a line may end, in the picture."""
    kind, value = next(iter(target.items()))
    if kind == "point":
        return np.array([[value[0] + .5, value[1] + .5]])
    if kind == "area":
        x, y, w, h = value
        return np.array([(x + w * i / 2, y + h * j / 2) for j in range(3) for i in range(3) if (i, j) != (1, 1)])
    if kind == "circle":
        turn = np.arange(24) * (math.pi / 12)
        return np.stack([value[0] + .5 + value[2] * np.cos(turn), value[1] + .5 + value[2] * np.sin(turn)], 1)
    return np.asarray(value, np.float64) + .5


def read_blocks(blocks, target, picture):
    """The blocks, checked and in their full form."""
    done = []
    for block in [blocks] if isinstance(blocks, dict) else list(blocks or ()):
        if not isinstance(block, dict) or len(block) != 1 or next(iter(block)) not in ("zoom", "table", "text", "scene", "image"):
            raise ValueError("a block has one of zoom, table, text, scene and image, not %s" % (", ".join(map(str, block)) if isinstance(block, dict) else type(block).__name__))
        kind, value = next(iter(block.items()))
        if kind == "zoom":
            value = {} if value in (None, True) else dict(value)
            if set(value) - {"area", "factor", "of", "name"}:
                raise ValueError("zoom takes area, factor, of and name, not %s" % ", ".join(sorted(map(str, set(value) - {"area", "factor", "of", "name"}))))
            if value.get("area") is None:
                if target is None:
                    raise ValueError("zoom needs an area, or the inset a target")
                x0, y0, x1, y1 = target_box(target)
                grow = 12 if "point" in target else 0 if "area" in target else 3
                area = x0 - grow, y0 - grow, x1 - x0 + 2 * grow, y1 - y0 + 2 * grow
            else:
                area = _finite(value["area"], 4, "the area of a zoom is x, y, width, height in pixels of the picture")
            x0, y0 = max(0, math.floor(area[0])), max(0, math.floor(area[1]))
            x1, y1 = min(picture[0], math.ceil(area[0] + area[2])), min(picture[1], math.ceil(area[1] + area[3]))
            if x1 <= x0 or y1 <= y0:
                raise ValueError("the area of the zoom is outside of the picture, which has %d x %d pixels" % tuple(picture))
            factor = value.get("factor")
            if factor is not None and (isinstance(factor, bool) or factor != int(factor) or not 1 <= factor <= 64):
                raise ValueError("the factor of a zoom is a whole number from 1 to 64 (screen pixels for one of the picture), not %r" % (factor,))
            other = value.get("of")
            value = {"area": [x0, y0, x1 - x0, y1 - y0], "factor": factor and int(factor)}
            if other is not None:
                value["of"] = _other(other, value["area"], picture, next(iter(block.values())).get("name"))
        elif kind == "table":
            rows = [list(row) if isinstance(row, (list, tuple)) else [row] for row in (value.items() if isinstance(value, dict) else value)]
            for row in rows:
                if not 1 <= len(row) <= 4 or len(row) == 4 and row[3] not in (None, "", *STATES):
                    raise ValueError("a row is [name, value, unit, state] with state ok, ng or warning, not %r" % (row,))
            value = [[_text(cell) for cell in row] + [""] * (4 - len(row)) for row in rows]
        elif kind == "text":
            value = clean(value)
        elif kind == "scene":
            from fullseye_view_insets_files import as_scene
            drawn = value = as_scene(value)
            if not isinstance(drawn, Scene) and drawn.regions is not None and not drawn.fits(picture):
                raise ValueError("the regions of the chart have %d x %d pixels, and the picture %d x %d: its rows would have no place there"
                                 % (*drawn.regions[0].shape[::-1], *picture))
            if isinstance(drawn, Scene):
                value = Scene(*drawn.size, drawn.ground)
                value.extend(s if s[0] != "text" else (*s[:3], clean(s[3]), *s[4:]) for s in drawn)
        else:
            from fullseye_view_insets_files import as_pixels
            value, ends = as_pixels(value)
            if ends:
                done += [{kind: value}, {"text": tr("black = %.6g, white = %.6g") % ends}]
                continue
        done.append({kind: value})
    return done


def _other(value, area, picture, name):
    """The place *area* in another picture, ready to be drawn: ``{"name", "pixels", "range"}``. It is kept as it looks, and only this place."""
    from fullseye_view_insets_files import as_pixels
    x, y, w, h = area
    if isinstance(value, dict):                                  # from a file or another process: the place alone
        pixels, _ends = as_pixels(value.get("pixels"))
        ends = value.get("range") and tuple(_finite(value["range"], 2, "the range of another picture is low, high"))
        name = value.get("name")
        if pixels.shape[:2] != (h, w):
            raise ValueError("the place in the other picture has %d x %d pixels, not %d x %d" % (pixels.shape[1], pixels.shape[0], w, h))
    else:
        pixels, ends = as_pixels(value)
        if pixels.shape[1::-1] != tuple(picture):
            raise ValueError("the other picture of a zoom has %d x %d pixels, and this one %d x %d: the same place needs the same size"
                             % (pixels.shape[1], pixels.shape[0], *picture))
        pixels = pixels[y:y + h, x:x + w].copy()
    return {"name": " ".join(clean(name or tr("another picture")).split())[:200], "pixels": pixels, "range": ends and list(ends)}


def clean(text):
    """The same letters in the window and in every file: what an XML file cannot hold becomes a blank already here."""
    return _NO_XML.sub(" ", str(text).replace("\r\n", "\n").replace("\r", "\n"))


def _text(value):
    if value is None:
        return ""
    if isinstance(value, (float, np.floating)):
        return "%.6g" % value
    return clean(value)


def on_board(pixels, ratio=1.0):
    """RGBA over the squares that the window shows behind a picture with transparent pixels, so it has the same colours in an inset and in a file."""
    if pixels.shape[2] < 4 or (pixels[..., 3] == 255).all():
        return pixels
    h, w = pixels.shape[:2]
    rows, columns = (np.floor(np.arange(n) / ratio / BOARD[0]).astype(int) for n in (h, w))
    ground = np.where((rows[:, None] + columns[None]) % 2 == 0, BOARD[1], BOARD[2])[..., None].astype(np.uint32)
    alpha = pixels[..., 3:].astype(np.uint32)
    seen = (pixels[..., :3] * alpha + ground * (255 - alpha) + 127) // 255
    return np.concatenate([seen.astype(np.uint8), np.full((h, w, 1), 255, np.uint8)], 2)


def shifted(scene, dx, dy, s=1.0):
    """The shapes of *scene*, *s* times as large and moved."""
    for shape in scene:
        kind, rest = shape[0], list(shape[1:])
        if kind in ("line", "area"):
            rest[0] = np.asarray(rest[0], np.float64) * s + (dx, dy)
            if kind == "line":
                rest[2] *= s
                rest[4] = rest[4] and [d * s for d in rest[4]]
        else:
            rest[0], rest[1] = rest[0] * s + dx, rest[1] * s + dy
            if kind in ("rect", "image"):
                rest[2], rest[3] = rest[2] * s, rest[3] * s
            if kind == "rect":
                rest[7] *= s
            elif kind == "dot":
                rest[2], rest[5] = rest[2] * s, rest[5] * s
            elif kind == "text":
                rest[4] *= s
        yield (kind, *rest)


# --------------------------------------------------------------------------- #
# one inset as a drawing
# --------------------------------------------------------------------------- #
def wrap(text, room, size, measure, bold=False):
    """The lines of *text*, none wider than *room*: broken at blanks, and inside a word only when it alone is too long (or has no blanks)."""
    lines = []
    for part in str(text).split("\n"):
        line = ""
        for word in part.split(" "):
            longer = line + " " + word if line else word
            if measure(longer, size, bold) <= room:
                line = longer
                continue
            if line:
                lines.append(line)
            while word and measure(word, size, bold) > room:
                low, high = 1, len(word)                         # the longest beginning that fits, at least one letter
                while low < high:
                    middle = (low + high + 1) // 2
                    low, high = (middle, high) if measure(word[:middle], size, bold) <= room else (low, middle - 1)
                lines.append(word[:low])
                word = word[low:]
            line = word
        lines.append(line)
    return lines


_NO_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
Panel = namedtuple("Panel", "scene facts")                       # drawing from (0, 0); what a test or a list wants to know


def _state(scene, x, y, state, colour):
    """A sign that differs by its shape, not only by its colour: a tick, a cross, a triangle."""
    if state == "ok":
        scene.line([(x - 4, y), (x - 1, y + 3.5), (x + 4.5, y - 4)], colour("ok"), 2)
    elif state == "ng":
        for s in (1, -1):
            scene.line([(x - 4, y - 4 * s), (x + 4, y + 4 * s)], colour("err"), 2)
    else:
        scene.line([(x, y - 5), (x + 5, y + 4), (x - 5, y + 4), (x, y - 5)], colour("warn"), 1.5)
        scene.line([(x, y - 2), (x, y + 1.5)], colour("warn"), 1.5)


def panel(inset, view, look, titled=None, width=None):
    """The drawing of one inset for this window. It has its title only while it is folded or in the list (*titled*): else the title comes over it, for
    the mouse and the keyboard, and nothing in it moves. *width*: exactly so wide, as a column of a window."""
    size, small, ratio = look.size, max(9, round(look.size * .86)), view.ratio
    line, low = math.ceil(size * 1.45), math.ceil(small * 1.4)
    (vw, vh), measure, colour = view.size, look.measure, look.colour
    titled = bool(inset.get("folded")) if titled is None else titled
    asked = width or inset.get("width")
    most = max(90, vw - 2 * MARGIN) if asked else max(110, min(vw - 2 * MARGIN, max(.42 * vw, 150), 420))
    most = min(most, vw - 2 * MARGIN) if vw > 60 and not width else vw
    room = min(asked or most, most) - 2 * PAD
    badge = max(16, math.ceil(measure(str(inset["number"]), small, True)) + 9) + 6 if titled and inset["number"] else 0
    blocks = [] if inset.get("folded") and not width else inset["blocks"]

    # the width: what the content wants, as far as there is room
    zooms, wants = {}, [measure(inset["title"], size, True) + badge + 2 if titled else 60]
    for i, block in enumerate(blocks):
        kind, value = next(iter(block.items()))
        if kind == "zoom":
            _x, _y, w, h = value["area"]
            high = max(24, .55 * vh - 40)
            wide = room if asked else min(room, max(240, (value["factor"] or 2) * w / ratio))       # twice as large as the pixels, if there is room
            fits = min(wide * ratio / w, (high if asked or value["factor"] else min(high, max(240, 2 * h / ratio))) * ratio / h)
            factor = min(math.floor(fits), value["factor"] or 64)
            less = 1 if factor >= 1 else math.ceil(1 / fits)
            zooms[i] = max(1, factor), less
            wants.append(math.ceil(w / less) * max(1, factor) / ratio)
        elif kind == "table":
            wants += [measure(n, size) + (18 if s else 0) + 14 + measure(" ".join(filter(None, (v, u))), size, True) for n, v, u, s in value]
        elif kind == "text":
            wants += [measure(t, size) for t in value.split("\n")]
        else:
            wants.append(value.size[0] if kind == "scene" else value.shape[1] / ratio)
    if inset.get("source") and (blocks or titled is False):
        if max(wants) < 150:                                     # it may take more lines: beside an enlarged place no empty bands for its sake
            wants.append(min(220, measure(tr("from %s") % inset["source"], small)))
    width = max(60, min(room, max(max(wants), asked - 2 * PAD if asked else 0)))
    width = math.ceil(width * ratio) / ratio

    scene, y = Scene(0, 0), PAD
    if titled:
        titles = wrap(inset["title"], max(20, width - badge), size, measure, True)
        if badge:
            scene.append(("badge", PAD + badge / 2 - 3, y + line / 2, str(inset["number"])))
        for text in titles:
            scene.text(PAD + badge, y + line / 2, text, colour("text"), size, bold=True)
            y += line
        y += 3 if blocks else 0
    facts = {"zooms": [], "charts": []}
    for i, block in enumerate(blocks):
        kind, value = next(iter(block.items()))
        if kind == "zoom":
            (factor, less), area = zooms[i], value["area"]
            other = value.get("of")
            pixels = other["pixels"] if other else look.cut(*area)
            if less > 1:
                pixels = _reduced(pixels, less)
            y = math.ceil(y * ratio) / ratio                     # on a border of the screen's pixels: every pixel of the picture gets the same share
            w, h = pixels.shape[1] * factor / ratio, pixels.shape[0] * factor / ratio
            x = round((PAD + (width - w) / 2) * ratio) / ratio
            # one number per pixel of the screen: the scaling of Qt computes with 16 bits after the point and can shift the last row
            scene.image(x, y, w, h, on_board(np.repeat(np.repeat(pixels, factor, 0), factor, 1) if factor > 1 else pixels, ratio), smooth=False)
            facts["zooms"].append({"area": list(area), "factor": factor, "mean_of": less, "box": [x, y, w, h], "pixels": pixels})
            y += h + 2
            note = (tr("reduced: mean of %d x %d pixels") % (less, less) if less > 1 else tr("x1 (one screen pixel for one of the picture)") if factor == 1
                    else tr("x%d (%d screen pixels for one of the picture)") % (factor, factor))
            notes = [note]
            if other:                                            # it has not the brightness of the window: say what black and white are
                notes = [other["name"], note] + ([tr("black = %.6g, white = %.6g") % tuple(other["range"])] if other["range"] else [])
            for n, text in ((n, t) for n, one in enumerate(notes) for t in wrap(one, width, small, measure)):
                scene.text(PAD, y + low / 2, text, colour("text" if other and not n else "muted"), small, bold=bool(other and not n))
                y += low
        elif kind == "table":
            for name, number, unit, state in value:
                left, worth = PAD + (18 if state else 0), " ".join(filter(None, (number, unit)))
                need = measure(worth, size, True)
                beside = width + PAD - left - need - 14
                if beside < min(measure(name, size), .35 * width):           # the value on lines of its own: it is never cut
                    names, worths = wrap(name, width + PAD - left, size, measure), wrap(worth, width + PAD - left, size, measure, True)
                    top = len(names) * line
                else:
                    names, worths, top = wrap(name, max(20, beside), size, measure), [worth], 0
                if state:
                    _state(scene, PAD + 6, y + line / 2, state, colour)
                for j, text in enumerate(names):
                    scene.text(left, y + (j + .5) * line, text, colour("text"), size)
                for j, text in enumerate(worths if worth else ()):
                    scene.text(PAD + width, y + top + (j + .5) * line, text, colour("text"), size, "right", True)
                y += max(len(names) * line, top + len(worths) * line if worth else 0)
        elif kind == "text":
            for text in wrap(value, width, size, measure):
                scene.text(PAD, y + line / 2, text, colour("text"), size)
                y += line
        elif kind == "scene" and not isinstance(value, Scene):   # a chart of measured values: drawn for this width, so its letters keep their size
            em = EM * look.size / 12 if look.size > 12 else EM
            wish, s = value.fitted(width, max(24, .6 * vh), em)
            drawn, x = value.scene(wish, em, measure), PAD + (width - wish[0] * s) / 2
            scene.rect(x, y, wish[0] * s, wish[1] * s, drawn.ground)
            scene.extend(shifted(drawn, x, y, s))
            facts["charts"].append({"chart": value, "box": (x, y, wish[0] * s, wish[1] * s), "scale": s, "how": (wish, em, measure)})
            y += wish[1] * s
        else:
            wide, high = value.size if kind == "scene" else (value.shape[1] / ratio, value.shape[0] / ratio)
            s = min(1.0, width / wide, max(24, .6 * vh) / high)
            x = PAD + (width - wide * s) / 2
            if kind == "scene":
                if value.ground:
                    scene.rect(x, y, wide * s, high * s, value.ground)
                scene.extend(shifted(value, x, y, s))
            else:
                scene.image(x, y, wide * s, high * s, on_board(value, ratio), smooth=s < 1)
            y += high * s
        y += 4
    told = blocks or titled is False                             # beside a large picture also without a block
    if inset.get("foreign") and told:
        for i, text in enumerate(wrap(tr("made for another picture"), max(30, width - 18), small, measure)):
            if not i:
                _state(scene, PAD + 6, y + low / 2, "warning", colour)
            scene.text(PAD + 18, y + low / 2, text, colour("text"), small)
            y += low
    if inset.get("source") and told:
        for text in wrap(tr("from %s") % inset["source"], width, small, measure):
            scene.text(PAD, y + low / 2, text, colour("muted"), small)
            y += low
        y += 3
    scene.size = width + 2 * PAD, math.ceil((y + (PAD - 4 if blocks else PAD)) * ratio) / ratio
    return Panel(scene, facts)


def _reduced(pixels, k):
    """The mean of k x k pixels; at the right and lower edge of those that are there."""
    pixels = on_board(pixels)                                    # a mean of colours that are not seen would be a colour that is not there
    h, w = pixels.shape[:2]
    rows, columns = np.arange(0, h, k), np.arange(0, w, k)
    total = np.add.reduceat(np.add.reduceat(pixels.astype(np.uint32), rows, 0), columns, 1)
    count = np.minimum(k, h - rows)[:, None, None] * np.minimum(k, w - columns)[None, :, None]
    return ((total + count // 2) // count).astype(np.uint8)


# --------------------------------------------------------------------------- #
# where they stand
# --------------------------------------------------------------------------- #
def to_window(view, points):
    a, b, c, d, e, f = view.matrix
    points = np.asarray(points, np.float64).reshape(-1, 2)
    return np.stack([a * points[:, 0] + c * points[:, 1] + e, b * points[:, 0] + d * points[:, 1] + f], 1)


def _crosses(p, q, a, b):
    """Does the line p-q cross the line a-b? Arrays of points are taken row by row."""
    def side(o, u, v):
        return (u[..., 0] - o[..., 0]) * (v[..., 1] - o[..., 1]) - (u[..., 1] - o[..., 1]) * (v[..., 0] - o[..., 0])
    return (side(p, q, a) * side(p, q, b) < 0) & (side(a, b, p) * side(a, b, q) < 0)


def _through(p, q, box):
    """Does the line p-q go through the rectangle (x0, y0, x1, y1)? All three may have rows."""
    d = q - p
    first, last = np.zeros(np.broadcast_shapes(p.shape, q.shape, box[..., :2].shape)[:-1]), None
    last = first + 1
    for i in (0, 1):
        flat = np.abs(d[..., i]) < 1e-9
        step = np.where(flat, 1, d[..., i])
        t0, t1 = (box[..., i] - p[..., i]) / step, (box[..., i + 2] - p[..., i]) / step
        outside = flat & ((p[..., i] < box[..., i]) | (p[..., i] > box[..., i + 2]))
        first = np.maximum(first, np.where(flat, np.where(outside, 2, 0), np.minimum(t0, t1)))
        last = np.minimum(last, np.where(flat, 1, np.maximum(t0, t1)))
    return first < last


def on_edge(box, tip):
    """The point of a rectangle that is nearest to *tip*."""
    return np.stack([np.clip(tip[..., 0], box[..., 0], box[..., 2]), np.clip(tip[..., 1], box[..., 1], box[..., 3])], -1)


Seen = namedtuple("Seen", "points box tip")                      # of a target in the window: points for the line, its box, the end of the line or None


def _seen(view, target):
    points = to_window(view, edge_points(target))
    inside = ((points >= 0) & (points <= view.size)).all(1)
    corners = to_window(view, [(x, y) for x in target_box(target)[::2] for y in target_box(target)[1::2]])
    low = np.clip(corners.min(0) - 24, 0, view.size)      # at the left and above stands its number
    high = np.clip(corners.max(0) + 6, 0, view.size)
    return Seen(points[inside] if inside.any() else np.clip(points, 9, np.maximum(9, np.subtract(view.size, 9))), np.array([*low, *high]), None)


def busy(pixels):
    """Where a small picture (RGBA) has something to see: ``(sums, whole)``, the edges added up from its corner; ``None`` when it has none."""
    grey = pixels[..., :3].astype(np.float64).mean(2)
    steps = np.zeros(grey.shape)
    steps[:, 1:] += np.abs(np.diff(grey, axis=1))
    steps[1:] += np.abs(np.diff(grey, axis=0))
    steps = np.clip(steps - 3 * np.median(steps) - 4, 0, 60)     # the noise of a camera and an even pattern are nothing to see
    sums = np.pad(steps.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    return (sums, float(sums[-1, -1])) if sums[-1, -1] > 0 else None


def arrange(view, sizes, targets, fixed, others=(), sight=None):
    """Places for insets of these *sizes* that hide no target and no other inset and whose lines do not cross.

    *targets*: one per inset, or ``None``; *others*: targets without an inset here, which are left free where that is possible; *sight*: of :func:`busy`, what there is to see in the
    picture is hidden as little as possible; *fixed*: ``{index: (x, y)}`` of those that stay. Returns ``{index: (x, y)}``; who is missing has no place.
    """
    vw, vh = view.size
    seen = [None if t is None else _seen(view, t) for t in targets]
    boxes = [(s.box, True) for s in seen if s is not None] + [(_seen(view, t).box, False) for t in others]
    a, b = to_window(view, [(0, 0), view.picture])
    paper = np.array([*np.minimum(a, b), *np.maximum(a, b)])

    def candidates(i):
        w, h = sizes[i]
        right, low = vw - MARGIN - w, vh - MARGIN - h
        if right < MARGIN - 1 or low < MARGIN - 1:
            return np.empty((0, 2))
        xs, ys = list(np.linspace(MARGIN, max(MARGIN, right), 13)), list(np.linspace(MARGIN, max(MARGIN, low), 11))
        if seen[i] is not None:
            x0, y0, x1, y1 = seen[i].box
            xs += [x0 - GAP - w, x1 + GAP, (x0 + x1 - w) / 2]
            ys += [y0 - GAP - h, y1 + GAP, (y0 + y1 - h) / 2]
        grid = np.array([(x, y) for y in ys for x in xs])
        return grid[(grid[:, 0] >= MARGIN - 1) & (grid[:, 0] <= right + 1) & (grid[:, 1] >= MARGIN - 1) & (grid[:, 1] <= low + 1)]

    def lines(i, box):
        """End and beginning of the line for each of the places *box* of inset i."""
        middle = (box[:, :2] + box[:, 2:]) / 2
        far = ((middle[:, None] - seen[i].points[None]) ** 2).sum(2)
        tip = seen[i].points[far.argmin(1)]
        return tip, on_edge(box, tip)

    def best(i, placed):
        spots = candidates(i)
        if not len(spots):
            return None
        box = np.concatenate([spots, spots + sizes[i]], 1)
        cost, bad = np.zeros(len(box)), np.zeros(len(box), bool)

        def common(other, room=0):
            w = np.minimum(box[:, 2], other[2] + room) - np.maximum(box[:, 0], other[0] - room)
            h = np.minimum(box[:, 3], other[3] + room) - np.maximum(box[:, 1], other[1] - room)
            return np.clip(w, 0, None) * np.clip(h, 0, None)
        for other, must in boxes:                                    # a target that fills the window cannot be left free: then as much of it as possible
            whole = max(1.0, (other[2] - other[0]) * (other[3] - other[1]))
            hidden = common(other) / whole
            cost += 4000 * hidden
            if must and whole < .25 * vw * vh:
                bad |= hidden > 0
        cost += 60 * common(paper) / (sizes[i][0] * sizes[i][1])           # beside the picture hides nothing
        if sight is not None:
            sums, whole = sight
            rows, columns = sums.shape[0] - 1, sums.shape[1] - 1
            span = np.maximum(paper[2:] - paper[:2], 1e-9)
            x = np.clip((box[:, ::2] - paper[0]) / span[0], 0, 1) * columns
            y = np.clip((box[:, 1::2] - paper[1]) / span[1], 0, 1) * rows
            (x0, x1), (y0, y1) = x.round().astype(int).T, y.round().astype(int).T
            cost += 1200 * (sums[y1, x1] - sums[y0, x1] - sums[y1, x0] + sums[y0, x0]) / whole
        if seen[i] is not None:
            tip, begin = lines(i, box)
            far = np.hypot(*(tip - begin).T)
            cost += 130 * far / math.hypot(vw, vh) + np.where(far < 10, 60, 0)
        for j, where in placed.items():
            other = np.array([*where, where[0] + sizes[j][0], where[1] + sizes[j][1]])
            bad |= common(other, 12) > 0                 # the number on the corner needs room, too
            if seen[i] is not None:
                cost += 1500 * _through(tip, begin, other[None])
            if seen[j] is not None:
                t, g = lines(j, other[None])
                cost += 1500 * _through(t, g, box)
                if seen[i] is not None:
                    cost += 1500 * _crosses(tip, begin, t, g)
        cost = np.where(bad, np.inf, cost)
        at = int(cost.argmin())
        return (float(cost[at]), tuple(spots[at].tolist())) if math.isfinite(cost[at]) else None

    free = [i for i in range(len(sizes)) if i not in fixed]
    middle = [None if s is None else (s.box[:2] + s.box[2:]) / 2 for s in seen]
    ways = [free]
    if 1 < len(free) <= 30:
        ways += [sorted(free, key=lambda i: (middle[i] is None, 0 if middle[i] is None else middle[i][1])),
                 sorted(free, key=lambda i: (middle[i] is None, 0 if middle[i] is None else middle[i][0]))]
    result, least = {}, None
    for way in ways:
        placed, costs = dict(fixed), {}
        for turn in range(1 if len(free) > 30 else 3):
            for i in way:
                old = placed.pop(i, None)
                found = best(i, placed)
                if found:
                    costs[i], placed[i] = found
                elif old:
                    placed[i] = old
        total = -len(placed), round(sum(costs.values()), 6)
        if least is None or total < least:
            result, least = placed, total
    return result


# --------------------------------------------------------------------------- #
# all insets of a picture
# --------------------------------------------------------------------------- #
def hidden_words(count):
    return tr("1 small window is hidden") if count == 1 else tr("%d small windows are hidden") % count


class Insets:
    """The insets of one picture. Every change can be undone; a change replaces the dict of an inset and never writes into it."""

    def __init__(self, picture):
        self.picture = tuple(picture)
        self.all, self.past = [], []
        self.fresh, self.window = True, None                     # do places have to be found? for which size of the window were they found?
        self.count, self._panels = 0, {}
        self.views = {}                                          # number -> the pane of the window that shows this inset alone
        self.watchers = []                                       # called after each change: every window that shows these insets paints again
        self.closed = False                                      # the picture they belong to is in no window any more
        self.viewed = self.back = None                           # the part of the picture in the window; the one in which insets that come back were hidden

    def tell(self):
        for watcher in list(self.watchers):
            watcher()

    def close(self):
        self.closed = True
        self.tell()

    def renew(self, new):
        """The same picture has come again, with the insets *new*. Those that were given with the same words stay as they are now, with their place and
        what is selected; others take their number, and a large window shows what is new. Those that the person or the AI has added stay, too."""
        if not new.all:
            return
        old = {i["number"]: i for i in self.all}
        found = [old[i["number"]] if i["number"] in old and old[i["number"]].get("given") == i.get("given") else i for i in new.all]
        numbers = {i["number"] for i in found}
        found += [i for i in self.all if not i.get("given") and i["number"] not in numbers]
        if len(found) != len(self.all) or any(a is not b for a, b in zip(found, self.all)):
            self.keep()
            self.all, self.count = found, max(self.count, new.count)
            self.changed(any(i["spot"] is None and not i["hidden"] for i in found))

    # -- changes --------------------------------------------------------------- #
    def keep(self):
        """Remember the present state for :meth:`undo`."""
        self.past = self.past[-49:] + [list(self.all)]

    def find(self, number):
        for i, inset in enumerate(self.all):
            if inset["number"] == number:
                return i
        raise ValueError("there is no inset %s; %s" % (number, "there are: " + ", ".join(str(i["number"]) for i in self.all) if self.all else "there is none"))

    def _made(self, words, old=None):
        words = dict(words)
        wrong = set(words) - {"title", "target", "blocks", "source", "width", "folded", "number", "foreign", "spot"} - ({"hidden"} if old is None else set())
        if wrong:
            raise ValueError("an inset takes title, target, blocks, source, width and folded, not %s%s" % (
                ", ".join(sorted(wrong)), " (inset hide N, inset show N)" if "hidden" in wrong else ""))
        if not isinstance(words.get("hidden", False), bool):
            raise ValueError("hidden is true or false, not %r" % (words["hidden"],))
        inset = dict(old or {"title": "", "target": None, "blocks": [], "source": "", "width": None, "folded": False, "spot": None, "own": False, "tip": None,
                             "listed": False, "hidden": words.get("hidden", False)})
        if "target" in words:
            inset["target"], inset["tip"] = read_target(words["target"], self.picture), None
        if "blocks" in words or old is None:
            blocks = words.get("blocks")
            if blocks is None:                                   # nothing said: the place, larger
                blocks = [{"zoom": {}}] if inset["target"] else []
            inset["blocks"] = read_blocks(blocks, inset["target"], self.picture)
        for name in ("title", "source"):
            if name in words:
                inset[name] = " ".join(clean(words[name] or "").split())
        if "width" in words:
            inset["width"] = None if words["width"] is None else max(60.0, _finite([words["width"]], 1, "width is a number of pixels")[0])
        if "folded" in words:
            inset["folded"] = bool(words["folded"])
        if words.get("foreign"):
            inset["foreign"] = True
        if words.get("spot") is not None:                        # from a file: where the person has put it
            inset["spot"], inset["own"] = tuple(min(1.0, max(0.0, v)) for v in _finite(words["spot"], 2, "spot is two shares of the way in the window")), True
        if not (inset["title"] or inset["blocks"]):
            raise ValueError("an inset needs a title, a target or blocks")
        return inset

    def add(self, **words):
        """A new inset; returns its number."""
        if len(self.all) >= MOST:
            raise ValueError("a picture has at most %d insets" % MOST)
        inset, number = self._made(words), words.get("number")
        if number is None:
            number = self.count + 1                              # a number is never used again: a window or the AI may still mean the old one
        elif isinstance(number, bool) or not isinstance(number, int) or not 0 < number < 1_000_000 or any(i["number"] == number for i in self.all):
            raise ValueError("the number of an inset is a whole number above 0 that no other one has, not %r" % (number,))
        self.count = max(self.count, number)
        inset["number"] = number
        self.keep()
        self.all.append(inset)
        self.changed(True)
        return inset["number"]

    def change(self, number, **words):
        at = self.find(number)
        inset = self._made(words, self.all[at])
        self.keep()
        self.all[at] = inset
        self.changed(True)

    def remove(self, number=None):
        """One, or with ``None`` all."""
        at = None if number is None else self.find(number)
        self.keep()
        self.all = [] if at is None else self.all[:at] + self.all[at + 1:]
        self.changed(True)

    def undo(self):
        """Back to before the last change; False when there was none."""
        if not self.past:
            return False
        hidden = {i["number"]: i for i in self.all if i["hidden"]}
        self.all = self.past.pop()
        self.fresh = any(i["spot"] is None and not i["listed"] for i in self.seen)
        self.back = next((hidden[i["number"]].get("then") or () for i in self.seen if i["number"] in hidden), self.back)
        self.changed(False)
        return True

    def put(self, number, **state):
        """Where an inset stands, without a step for undo: ``spot``, ``width``, ``own``, ``tip``."""
        at = self.find(number)
        self.all[at] = dict(self.all[at], **state)
        self.tell()

    def first(self, number):
        """This one gets a place before all others that nobody has moved: it comes out of the list, or back when it was hidden."""
        at = self.find(number)
        if self.all[at]["hidden"]:
            self.show([number])
            if not self.all[at]["folded"]:
                return
        else:
            self.keep()
        self.all[at] = dict(self.all[at], folded=False, listed=False)
        self.ahead = number
        self.changed(True)

    ahead = None

    # -- one by one out of sight ------------------------------------------------- #
    @property
    def seen(self):
        """Those that are not hidden one by one. That is a state of an inset; the eye of the window, which hides all of them, is a state of the window."""
        return [i for i in self.all if not i["hidden"]]

    def _states(self):
        return {i["number"]: (i["spot"], i["width"], i["folded"], i["listed"]) for i in self.all}

    def hide(self, numbers=None):
        """Out of sight with title, line and mark; ``None``: all. Content, selection and place stay, and nothing else moves. Returns how many went."""
        chosen = {i["number"] for i in self.all} if numbers is None else {self.all[self.find(n)]["number"] for n in numbers}
        going = [i["number"] for i in self.seen if i["number"] in chosen]
        if going:
            self.keep()
            self._turn(going, ())
        return len(going)

    def show(self, numbers=None):
        """Hidden ones come back, to the pixel as they were; one whose place has been taken in the meantime gets another. Returns how many came."""
        chosen = {i["number"] for i in self.all} if numbers is None else {self.all[self.find(n)]["number"] for n in numbers}
        coming = [i["number"] for i in self.all if i["hidden"] and i["number"] in chosen]
        if coming:
            self.keep()
            self._turn((), coming, () if numbers is None else coming)
        return len(coming)

    def alone(self, number):
        """Only this one is seen, all others are hidden: one step for :meth:`undo`."""
        inset = self.all[self.find(number)]
        going = [i["number"] for i in self.seen if i["number"] != number]
        if going or inset["hidden"]:
            self.keep()
            self._turn(going, [number] if inset["hidden"] else (), [number])
        return len(going)

    def _turn(self, going, coming, first=()):
        """*first*: these get a place of their own, also when they stand in the list."""
        states = self._states()
        there = {i["number"] for i in self.seen} | set(coming)
        for at, inset in enumerate(self.all):
            number = inset["number"]
            if number in going:
                self.all[at] = dict(inset, hidden=True, beside=states, then=self.viewed)
            elif number in coming or number in first:
                inset = dict(inset, hidden=False)
                beside, self.back = inset.pop("beside", {}), inset.pop("then", None) or ()
                taken = number in coming and any(beside.get(n) != states[n] for n in there - {number})
                if not inset["own"] and (taken or inset["listed"] and number in first):
                    inset.update(spot=None, listed=False, tip=None)
                if number in first and inset["listed"]:
                    inset["listed"] = False
                if number in first:
                    self.ahead = number
                self.all[at] = inset
        self.changed(False)

    def hidden_note(self, view, look):
        """A small line that says how many are hidden, where it covers no inset; for the window only, never for a copy or a file."""
        scene, count = Scene(*view.size), len(self.all) - len(self.seen)
        if not count:
            return scene
        text, small = hidden_words(count), self.small(look)
        w, h = look.measure(text, small, False) + 12, small + 8
        right, low = view.size[0] - w - 4, view.size[1] - h - 4
        boxes = [box for _i, _p, box, _t in self.laid(view, look)]
        spots = [(4, low), (right, low), (right / 2, low), (4, 4), (right, 4), (right / 2, 4)]
        x, y = min(spots, key=lambda s: sum(max(0.0, min(s[0] + w, b[2]) - max(s[0], b[0])) * max(0.0, min(s[1] + h, b[3]) - max(s[1], b[1] - 12)) for b in boxes))
        scene.rect(x, y, w, h, "#000000", .7)
        scene.text(x + 6, y + h / 2, text, "#ffffff", small)
        return scene

    def tidy(self):
        """Find new places for all, also for those that the person has moved."""
        self.keep()
        self.all = [dict(i, own=False, spot=None) for i in self.all]
        self.changed(True)

    def changed(self, places):
        self._panels.clear()
        self.fresh = self.fresh or places
        self.tell()

    # -- charts of measured values ----------------------------------------------- #
    def charts(self, inset=None):
        """The charts of one inset or of all."""
        return [b["scene"] for i in ([inset] if inset else self.all) for b in i["blocks"] if "scene" in b and not isinstance(b["scene"], Scene)]

    def seen_charts(self):
        return [chart for inset in self.seen for chart in self.charts(inset)]

    def choose(self, chart, rows, how="set"):
        """Select rows of a chart: every window and every file shows them, also at their places in the picture. No step for undo: no inset changes."""
        chart.view.select(rows, how)
        self.changed(False)

    def region_at(self, x, y, how="set", inset=None):
        """The pixel x, y of the picture was clicked: the charts whose region lies there select its row. True when there is one."""
        found = False
        for chart in self.charts(inset) if inset else self.seen_charts():
            if chart.fits(self.picture) and 0 <= x < self.picture[0] and 0 <= y < self.picture[1] and chart.regions[0][y, x]:
                chart.view.select([int(chart.regions[0][y, x]) - 1], how)
                found = True
        if found:
            self.changed(False)
        return found

    @staticmethod
    def chart_at(made, x, y):
        """``(chart, rows, lines)`` under a place of a panel; without rows where a chart has no point there; ``None`` beside the charts."""
        for one in made.facts.get("charts", ()):
            left, top, w, h = one["box"]
            if left <= x <= left + w and top <= y <= top + h:
                rows, lines = one["chart"].at((x - left) / one["scale"], (y - top) / one["scale"], *one["how"]) or ([], [])
                return one["chart"], rows, lines
        return None

    def _links(self, inset, made, box, view):
        """Lines from the selected points of the charts to their regions in the picture: ``[(at the region, at the point)]`` in the window."""
        done = []
        for one in made.facts.get("charts", ()):
            chart = one["chart"]
            if not chart.fits(self.picture) or not 0 < chart.rows.size <= MOST_LINKS or inset["folded"]:
                continue
            for row in chart.rows.tolist():
                spot, there = chart.spot(row, *one["how"]), self._region_box(chart, row, view)
                if spot is None or there[0] > view.size[0] or there[1] > view.size[1] or there[2] < 0 or there[3] < 0:
                    continue
                point = np.array([box[0] + one["box"][0] + spot[0] * one["scale"], box[1] + one["box"][1] + spot[1] * one["scale"]])
                tip = on_edge(there, point)
                far = math.hypot(*(point - tip))
                done.append((tip, tip + (point - tip) * max(0.0, 1 - .75 * one["how"][1] * one["scale"] / max(far, 1e-9))))
        return done

    def _region_box(self, chart, row, view):
        x0, y0, x1, y1 = chart.regions[1][row].tolist()
        corners = to_window(view, [(x0, y0), (x1, y1), (x0, y1), (x1, y0)])
        return np.array([*corners.min(0) - 3, *corners.max(0) + 3])

    def _several(self):
        """Are there two or more charts with places in this picture? Then a number of a row alone does not say whose it is."""
        return sum(chart.fits(self.picture) for chart in self.charts()) > 1

    def _chosen(self, scene, insets, view, look, colour, taken):
        """Frames and numbers of the selected rows, over the picture. With several charts the number of the small window stands before that of the row, as on
        the corner of the small window. No number covers another one or one of the boxes *taken*."""
        several, small = self._several(), self.small(look)
        high, taken = small + 4, list(taken)
        for inset in insets:
            charts = [c for c in self.charts(inset) if c.fits(self.picture)]
            for order, chart in enumerate(charts):
                name = "" if not several else str(inset["number"]) + (".%d" % (order + 1) if len(charts) > 1 else "")
                for row in chart.rows[:500].tolist():
                    x0, y0, x1, y1 = self._region_box(chart, row, view)
                    if x1 < 0 or y1 < 0 or x0 > view.size[0] or y0 > view.size[1]:
                        continue
                    self._both(scene, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], colour)
                    if chart.rows.size > 40:
                        continue
                    text = str((row if chart.view.by_rows else int(chart.view.items(np.array([row]))[0])) + 1)             # as it stands in the chart
                    first = look.measure(name, small, True) + 6 if name else 0
                    wide = first + look.measure(text, small, True) + 6
                    x, top = self._free_tag(x0, y0, y1, wide, high, view, taken)
                    taken.append((x, top, x + wide, top + high))
                    scene.rect(x, top, wide, high, "#000000", .8)
                    if name:
                        scene.rect(x, top, first, high, look.colour("text"))
                        scene.text(x + 3, top + high / 2, name, look.colour("bg1"), small, bold=True)
                    scene.text(x + first + 3, top + high / 2, text, "#ffffff", small, bold=True)

    @staticmethod
    def _free_tag(x0, y0, y1, wide, high, view, taken):
        """The left upper corner of a number beside the frame from *y0* to *y1*: above it, below it, farther away."""
        rows = [y for i in range(4) for y in (y0 - 1 - (i + 1) * high - i, y1 + 1 + i * (high + 1)) if 0 <= y <= view.size[1] - high]
        for top in rows:
            x = max(0.0, x0)
            while True:
                hit = [t for t in taken if t[0] < x + wide and t[2] > x and t[1] < top + high and t[3] > top]
                if not hit:
                    break
                x = max(t[2] for t in hit) + 2
            if x + wide <= view.size[0] and x - x0 < 3 * wide:
                return x, top
        return max(0.0, x0), max(0.0, y0 - high - 1)

    # -- places ---------------------------------------------------------------- #
    def panel(self, inset, view, look):
        key = inset["number"], inset["width"], inset["folded"], view.size, view.ratio, look.colour("bg1"), look.size
        if key not in self._panels or self._panels[key][0] is not inset["blocks"]:
            if len(self._panels) > 4 * MOST:
                self._panels.clear()
            self._panels[key] = inset["blocks"], panel(inset, view, look)
        return self._panels[key][1]

    @staticmethod
    def corner(view, size, spot):
        """The left upper corner of an inset. *spot* is a share of the free way, so an inset at an edge stays there when the window changes its size.
        On a border of the screen's pixels."""
        return tuple(round((MARGIN + share * max(0.0, room - 2 * MARGIN - own)) * view.ratio) / view.ratio
                     for share, room, own in zip(spot, view.size, size))

    @staticmethod
    def spot(view, size, corner):
        return tuple(min(1.0, max(0.0, (at - MARGIN) / max(1e-6, room - 2 * MARGIN - own))) for at, room, own in zip(corner, view.size, size))

    def settle(self, view, look, only=None):
        """Find the places that are missing. *only*: numbers of those that shall move, all others stay. Hidden ones take no place and keep theirs."""
        if not self.seen:
            self.fresh, self.window = False, view.size
            return
        sizes = [self.panel(i, view, look).scene.size for i in self.all]
        stay = {}
        for i, inset in enumerate(self.all):
            if not inset["hidden"] and inset["spot"] is not None and (inset["own"] or only is not None and inset["number"] not in only and not inset["listed"]):
                stay[i] = self.corner(view, sizes[i], inset["spot"])
        free = [i for i in range(len(self.all)) if i not in stay and not self.all[i]["hidden"]]
        if self.ahead is not None:
            free.sort(key=lambda i: self.all[i]["number"] != self.ahead)
        order = [*stay, *free]
        count, places = len(order), {}
        marked = [{"area": [int(a), int(b), int(c - a), int(d - b)]} for chart in self.seen_charts() if chart.fits(self.picture)
                  for a, b, c, d in chart.regions[1][:MOST].tolist()]                     # the places of the rows stay free where that is possible
        for _ in range(12):                                      # some have no place: the list of them needs one, too
            chosen = order[:count]
            left = [self.all[i] for i in order[count:]]
            room = [sizes[i] for i in chosen] + ([self.listing(left, view, look).scene.size] if left else [])
            aims = [self.all[i]["target"] for i in chosen] + ([None] if left else [])
            places = arrange(view, room, aims, {k: stay[i] for k, i in enumerate(chosen) if i in stay},
                             [i["target"] for i in left if i["target"]] + marked, self._sight())
            if len(places) == len(room) or count <= len(stay):
                break
            count = max(len(stay), min(count - 1, sum(k < count for k in places)))
        for k, i in enumerate(order):
            if k < count and k in places:
                self.all[i] = dict(self.all[i], spot=self.spot(view, sizes[i], places[k]), listed=False)         # the line keeps its end in the picture
            else:
                self.all[i] = dict(self.all[i], listed=True)
        self.list_at = places.get(count) if count < len(order) else None
        self.fresh, self.window = False, view.size

    list_at = None
    small_picture = None                                         # gives the picture as it is seen, small (RGBA); set by the window
    _seen_busy = None, None

    def _sight(self):
        if self.small_picture is None:
            return None
        pixels = self.small_picture()
        if pixels is None:
            return None
        key = hash(pixels.tobytes())
        if self._seen_busy[0] != key:
            self._seen_busy = key, busy(pixels)
        return self._seen_busy[1]

    def listing(self, insets, view, look):
        """The panel that names the insets without a place, a line for each."""
        most = max(1, int((view.size[1] * .5) // (look.size * 1.45)) - 2)
        rows = []
        for inset in insets[:most]:
            value = next((" ".join(filter(None, row[1:3])) for b in inset["blocks"] for row in b.get("table", ())), "")
            rows.append(["%d  %s" % (inset["number"], inset["title"]), value, "", ""])
        if len(insets) > most:
            rows.append([tr("%d more") % (len(insets) - most), "", "", ""])
        made = panel({"number": 0, "title": tr("more places"), "blocks": [{"table": rows}]}, view, look, titled=True)
        return Panel(made.scene, {"zooms": [], "rows": [i["number"] for i in insets[:most]]})

    def tip_of(self, inset, view, box):
        """The end of the line in the picture: chosen once for a place of the inset, then the same pixel until the inset is moved."""
        if inset["tip"] is None:
            points = edge_points(inset["target"])
            there = to_window(view, points)
            inside = ((there >= 0) & (there <= view.size)).all(1)
            if inside.any():
                points, there = points[inside], there[inside]
            middle = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            tip = tuple(points[((there - middle) ** 2).sum(1).argmin()].tolist())
            self.all[self.find(inset["number"])] = inset = dict(inset, tip=tip)
        return inset["tip"]

    def laid(self, view, look):
        """``[(inset, panel, box, tip or None)]`` for this window; *tip* in the window, also outside of it."""
        now, back, self.back = (view.size, tuple(view.matrix)), self.back, None
        self.viewed = now
        if self.fresh:
            self.settle(view, look)
        elif back is not None:                                   # some are seen again
            lost = {i["number"] for i in self.seen if i["spot"] is None or i["listed"] and self.list_at is None}
            if lost:
                self.settle(view, look, lost)
            elif back != now:                                    # another part of the picture is in the window since they were hidden
                self.window = view.size
                self.mend(view, look)
        elif self.window != view.size:                           # who still stands well stays, so everything is as before when the size comes back
            self.window = view.size
            self.mend(view, look)
            left = sum(i["listed"] for i in self.seen)
            if left:                                             # is there room for more of them when all may move?
                before, list_at = self.all, self.list_at
                self.all = list(before)
                self.settle(view, look)
                if sum(i["listed"] for i in self.seen) >= left:
                    self.all, self.list_at = before, list_at
        done = []
        for inset in self.seen:
            if inset["listed"] or inset["spot"] is None:
                continue
            made = self.panel(inset, view, look)
            x, y = self.corner(view, made.scene.size, inset["spot"])
            box = np.array([x, y, x + made.scene.size[0], y + made.scene.size[1]])
            done.append((inset, made, box, None if inset["target"] is None else to_window(view, [self.tip_of(inset, view, box)])[0]))
        return done

    def troubled(self, view, look):
        """Numbers of the insets that hide the end of a line or another inset, or whose line crosses another one, and that nobody has placed by hand."""
        laid, found = self.laid(view, look), set()
        for i, (inset, _p, box, _tip) in enumerate(laid):
            for j, (_other, _q, there, tip) in enumerate(laid):
                if i > j and (np.minimum(box[2:], there[2:]) - np.maximum(box[:2], there[:2]) > 0).all():
                    found.add(inset["number"])
                if tip is None or not ((tip >= 0) & (tip <= view.size)).all():
                    continue
                if (tip > box[:2] - 4).all() and (tip < box[2:] + 4).all():
                    found.add(inset["number"])
                elif i != j and laid[i][3] is not None and i < j and _crosses(laid[i][3], on_edge(box, laid[i][3]), tip, on_edge(there, tip)):
                    found.add(inset["number"])
        return {i["number"] for i in self.all if i["number"] in found and not i["own"]}

    def hiding(self, view, look):
        """How many places of the charts in view lie under each inset that nobody has placed by hand: ``{number: count}``."""
        places = [chart.regions[1][:MOST] for chart in self.seen_charts() if chart.fits(self.picture)]
        if not places:
            return {}
        middle = to_window(view, np.concatenate([(p[:, :2] + p[:, 2:]) / 2 for p in places]))
        middle = middle[((middle >= 0) & (middle <= view.size)).all(1)]
        count = {i["number"]: int(((middle > box[:2]) & (middle < box[2:])).all(1).sum()) for i, _p, box, _t in self.laid(view, look) if not i["own"]}
        return {n: c for n, c in count.items() if c}

    def mend(self, view, look):
        """The view has another part of the picture: who hides a target, a line or a place of a chart goes elsewhere, all others stay. True when one went."""
        found, before = self.troubled(view, look), self.hiding(view, look)
        if not found and not before:
            return False
        was, list_at = self.all, self.list_at
        self.all = list(was)
        self.settle(view, look, found | set(before))
        if not found and sum(self.hiding(view, look).values()) >= sum(before.values()):       # no better place: then no restless one
            self.all, self.list_at = was, list_at
            return False
        return True

    # -- the drawing ------------------------------------------------------------ #
    def lines(self, view, look, only=None):
        """What lies on the picture: the outlines of the targets, their numbers and the lines to the insets. *only*: just the mark of this inset, for a
        window that shows it alone."""
        scene, colour = Scene(*view.size), look.colour("annot")
        if only is not None:
            if only["target"] is not None:
                self._ring(scene, only, view, colour)
            self._chosen(scene, [only], view, look, colour, [])
            return scene
        for inset, made, box, tip in self.laid(view, look):
            if tip is not None:
                self._pointer(scene, inset, view, box, tip, colour)
            for ends in self._links(inset, made, box, view):
                self._both(scene, ends, colour)
        self._chosen(scene, self.seen, view, look, colour, [b for b in (self.number_box(i, view, look) for i in self.seen) if b])
        for inset in self.seen:
            if inset["listed"] and inset["target"] is not None:
                self._ring(scene, inset, view, colour)
            where = self.number_box(inset, view, look)
            if where:
                scene.rect(*where[:2], where[2] - where[0], where[3] - where[1], "#000000", .8)
                scene.text((where[0] + where[2]) / 2, (where[1] + where[3]) / 2, str(inset["number"]), "#ffffff", self.small(look), "center", True)
        return scene

    def panels(self, view, look, over=None):
        """The insets themselves; they come after the lines, so no line goes over one. *over*: ``(number, button)`` of the one that shows its title."""
        scene, laid = Scene(*view.size), self.laid(view, look)
        ways = [(on_edge(box, tip), tip) for _i, _p, box, tip in laid if tip is not None]
        ways += [ends for inset, made, box, _tip in laid for ends in self._links(inset, made, box, view)]
        for inset, made, box, _tip in laid:
            scene.extend(shifted(self.framed(inset, made, look, self._free_corner(inset, box, look, ways)), *box[:2]))
            for tip, point in self._links(inset, made, box, view):                         # the rest of the line, over the chart up to its point
                way = point - tip
                into = max([0.0] + [(edge - at) / step for at, step, low, high in zip(tip, way, box[:2], box[2:]) if abs(step) > 1e-9
                                    for edge in [low if step > 0 else high] if (edge - at) / step <= 1])
                scene.line([tip + into * way, point], look.colour("annot"), 1.6)
        left = [i for i in self.seen if i["listed"]]
        if self.list_at is not None and left:
            made = self.listing(left, view, look)
            scene.extend(shifted(self.framed(None, made, look), *self.corner(view, made.scene.size, self.spot(view, made.scene.size, self.list_at))))
        for inset, _made, box, _tip in self.laid(view, look) if over else ():
            if inset["number"] == over[0]:
                self._title(scene, inset, box, view, look, over[1])
        return scene

    def draw(self, view, look):
        """Everything as one Scene in the coordinates of the window."""
        scene = self.lines(view, look)
        scene.extend(self.panels(view, look))
        return scene

    @staticmethod
    def small(look):
        return max(9, round(look.size * .86))

    def _badge(self, inset, box, look, corner):
        """Middle and half width of the number on a corner (0, 0: left, top), in the coordinates of *box*."""
        half = max(8, look.measure(str(inset["number"]), self.small(look), True) / 2 + 4)
        out = half - 10                                          # a longer number reaches into the inset, not out of the window
        return (box[2] - box[0] - out if corner[0] else out, box[3] - box[1] + 3 if corner[1] else -3), half

    def _free_corner(self, inset, box, look, ways):
        """The corner for the number of an inset over which no line goes: with one it would be read as the number of that line."""
        for corner in ((0, 0), (0, 1), (1, 1), (1, 0)):
            (x, y), half = self._badge(inset, box, look, corner)
            if corner == (1, 0) and inset["number"] in self.views:                         # there is the sign of its own window
                continue
            around = np.array([box[0] + x - half - 4, box[1] + y - 12, box[0] + x + half + 4, box[1] + y + 12])
            if not any(_through(np.asarray(a, np.float64), np.asarray(b, np.float64), around) for a, b in ways):
                return corner
        return 0, 0

    def framed(self, inset, made, look, corner=(0, 0)):
        """An inset with its border, from (0, 0); its number sits on the corner, where it covers nothing of the content."""
        (width, height), colour, small, scene = made.scene.size, look.colour, self.small(look), Scene(*made.scene.size)
        scene.rect(-1, -1, width + 2, height + 2, colour("muted"))
        scene.rect(0, 0, width, height, colour("bg1"))
        marks = [s for s in made.scene if s[0] == "badge"]
        scene.extend(s for s in made.scene if s[0] != "badge")
        if inset is not None and not inset["folded"] and (
                inset["target"] is not None and len(self.all) > 1 or self._several() and any(c.fits(self.picture) for c in self.charts(inset))):
            marks.append(("badge", *self._badge(inset, (0, 0, width, height), look, corner)[0], str(inset["number"])))
        if inset is not None and inset["number"] in self.views:  # it is open in a window of its own, too: two sheets on the right corner
            for x, y in ((width - 4, -9), (width - 8, -5)):
                scene.rect(x, y, 10, 9, colour("bg1"), 1.0, colour("text"), 1)
        for _kind, x, y, text in marks:
            wide = max(8, look.measure(text, small, True) / 2 + 4)
            scene.rect(x - wide, y - 8, 2 * wide, 16, colour("text"))
            scene.text(x, y, text, colour("bg1"), small, "center", True)
        return scene

    @staticmethod
    def _both(scene, points, colour, dash=None):
        """A line that is seen on every ground: the colour of marks on a dark edge."""
        scene.line(points, "#000000", 4, .65)
        scene.line(points, colour, 2, 1.0, dash)

    def _ring(self, scene, inset, view, colour):
        """The outline of the target. Returns how far a line has to stay away from the middle of a pixel."""
        (kind, value), stay = next(iter(inset["target"].items())), 0
        if kind == "point":
            half = math.hypot(*view.matrix[:2]) / 2
            if half >= 5:                                        # a square around the pixel itself
                x, y = value
                ring, stay = to_window(view, [(x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1), (x, y)]), half * 1.2
            else:
                tip, turn = to_window(view, edge_points(inset["target"]))[0], np.arange(25) * (math.pi / 12)
                ring, stay = np.stack([tip[0] + 6 * np.cos(turn), tip[1] + 6 * np.sin(turn)], 1), 6
        elif kind == "area":
            x, y, w, h = value
            ring = to_window(view, [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)])
        elif kind == "circle":
            turn = np.arange(73) * (math.pi / 36)
            ring = to_window(view, np.stack([value[0] + .5 + value[2] * np.cos(turn), value[1] + .5 + value[2] * np.sin(turn)], 1))
        else:
            ring = to_window(view, np.asarray(value + value[:1]) + .5)
        if (ring.max(0) >= 0).all() and (ring.min(0) <= view.size).all():
            self._both(scene, ring, colour)
        return stay

    def _pointer(self, scene, inset, view, box, tip, colour):
        """The outline of the target and the line to it."""
        inside = ((tip >= 0) & (tip <= view.size)).all()
        begin = on_edge(np.asarray(box), np.asarray(tip))
        kind, stay = next(iter(inset["target"])), self._ring(scene, inset, view, colour)
        if inside:
            way = tip - begin
            far = math.hypot(*way)
            if far > 1:
                end = tip
                if stay:                                         # up to the ring: the pixel itself stays free
                    end = begin + way * max(0.0, 1 - stay / far)
                self._both(scene, [begin, end], colour)
                if kind != "point":
                    scene.dot(*tip, 3.2, colour, "#000000", 1)
            return
        # out of view: a dashed line to the edge, and an arrow there that shows the direction
        middle = (np.asarray(box[:2]) + box[2:]) / 2
        way, share = tip - middle, 1.0
        for i in (0, 1):
            limit = (view.size[i] - 5 if way[i] > 0 else 5) - middle[i]
            if abs(way[i]) > 1e-9:
                share = min(share, limit / way[i])
        end = middle + way * max(0.0, share)
        on = way / max(1e-9, math.hypot(*way))
        across = np.array([-on[1], on[0]])
        begin = on_edge(np.asarray(box), end)
        if math.hypot(*(end - begin)) > 12:
            self._both(scene, [begin, end - 10 * on], colour, [5, 4])
        head = [end, end - 12 * on + 6 * across, end - 12 * on - 6 * across]
        scene.area([end + 2.5 * on, end - 14 * on + 9 * across, end - 14 * on - 9 * across], "#000000", .7)
        scene.area(head, colour)

    def number_box(self, inset, view, look):
        """(x0, y0, x1, y1) of the number beside a target, or ``None``: one inset alone needs none, a target out of view has none."""
        if inset["target"] is None or len(self.all) < 2:
            return None
        points, small = to_window(view, edge_points(inset["target"])), self.small(look)
        (x, y), (right, low), (vw, vh) = points.min(0), points.max(0), view.size
        if x >= vw or y >= vh or right <= 0 or low <= 0:
            return None
        half = max(8, small * .75)
        wide = max(half, look.measure(str(inset["number"]), small, True) / 2 + 4)
        for other in self.seen:                                  # several about the same place: their numbers stand side by side
            if other is inset or other["number"] == inset["number"]:
                break
            if other["target"] is not None and np.hypot(*(to_window(view, edge_points(other["target"])).min(0) - points.min(0))) < 2 * half:
                x -= max(half, look.measure(str(other["number"]), small, True) / 2 + 4) * 2 + 2
        x, y = min(vw - wide - 1, max(wide + 1, x - wide - 5)), min(vh - half - 1, max(half + 1, y - half - 5))
        return x - wide, y - half, x + wide, y + half

    def bar(self, inset, box, view, look):
        """The title over an inset: ``(box, lines, {button: middle})``. It lies over the content, so nothing moves when it comes. It is wider than a small
        inset, so that the title can be read."""
        size, line = look.size, math.ceil(look.size * 1.45)
        badge = max(16, math.ceil(look.measure(str(inset["number"]), self.small(look), True)) + 9) + 6
        rest = badge + 2 * PAD + len(BUTTONS) * BUTTON
        wide = min(view.size[0] - 4, max(box[2] - box[0], min(320, look.measure(inset["title"], size, True) + rest + 2)))
        texts = wrap(inset["title"], max(30, wide - rest), size, look.measure, True)
        x = min(max(2, box[0]), view.size[0] - 2 - wide)
        place = x, box[1], x + wide, box[1] + max(1, len(texts)) * line + 8
        return place, texts, {name: (place[2] - PAD - BUTTON * (len(BUTTONS) - .5 - i), box[1] + 4 + line / 2) for i, name in enumerate(BUTTONS)}

    def _title(self, scene, inset, box, view, look, lit):
        (x0, y0, x1, y1), texts, places = self.bar(inset, box, view, look)
        colour, size, line = look.colour, look.size, math.ceil(look.size * 1.45)
        scene.rect(x0, y0, x1 - x0, y1 - y0, colour("rail"), 1.0, colour("accent"), 1)
        number, small = str(inset["number"]), self.small(look)
        wide = max(16, look.measure(number, small, True) + 8)
        scene.rect(x0 + PAD, y0 + 4 + line / 2 - 8, wide, 16, colour("text"))
        scene.text(x0 + PAD + wide / 2, y0 + 4 + line / 2, number, colour("bg1"), small, "center", True)
        for i, text in enumerate(texts):
            scene.text(x0 + PAD + wide + 6, y0 + 4 + (i + .5) * line, text, colour("text"), size, bold=True)
        ink = colour("text")
        for name, (x, y) in places.items():
            if name == lit:
                scene.rect(x - BUTTON / 2, y - BUTTON / 2, BUTTON, BUTTON, colour("rail_hi"))
            if name == "window":                                 # a sheet and an arrow out of it; open already: filled
                scene.line([(x, y - 4), (x - 5, y - 4), (x - 5, y + 5), (x + 4, y + 5), (x + 4, y)], ink, 1.5)
                scene.line([(x - 1, y + 1), (x + 5, y - 5)], ink, 1.5)
                scene.line([(x + 1, y - 5), (x + 5, y - 5), (x + 5, y - 1)], ink, 1.5)
                if inset["number"] in self.views:
                    scene.rect(x - 4, y + 1, 7, 3.5, ink)
            elif name == "full":                                 # a window with its bar
                scene.line([(x - 6, y - 5), (x + 6, y - 5), (x + 6, y + 5), (x - 6, y + 5), (x - 6, y - 5)], ink, 1.5)
                scene.line([(x - 6, y - 3), (x + 6, y - 3)], ink, 2.5)
            elif name == "fold":
                scene.line([(x - 5, y), (x + 5, y)], ink, 1.6)
                if inset["folded"]:
                    scene.line([(x, y - 5), (x, y + 5)], ink, 1.6)
            else:
                for s in (1, -1):
                    scene.line([(x - 4, y - 4 * s), (x + 4, y + 4 * s)], ink, 1.6)

    # -- the mouse --------------------------------------------------------------- #
    def touched(self, view, look, x, y, over=None):
        """``(number, part)`` of the inset at a place: part is full, window, fold, close (the buttons, only of *over*, which shows its title), size or body."""
        for inset, _made, box, _tip in sorted(self.laid(view, look), key=lambda laid: laid[0]["number"] != over):
            number, corner = inset["number"], (box[2] - x) + (box[3] - y)
            if number == over:
                place, _texts, places = self.bar(inset, box, view, look)
                if place[0] <= x <= place[2] and place[1] <= y <= place[3]:
                    return number, next((n for n, at in places.items() if max(abs(x - at[0]), abs(y - at[1])) <= BUTTON / 2), "body")
            if box[0] <= x <= box[2] and box[1] <= y <= box[3]:
                return number, "size" if not inset["folded"] and corner <= 18 else "body"
        return None

    def hit(self, view, look, x, y):
        """The number of the inset meant by a place beside the insets: the number at a target, or a line of the list (0: the list, but no line)."""
        left = [i for i in self.seen if i["listed"]]
        if self.list_at is not None and left:
            made = self.listing(left, view, look)
            x0, y0 = self.corner(view, made.scene.size, self.spot(view, made.scene.size, self.list_at))
            if 0 <= x - x0 <= made.scene.size[0] and 0 <= y - y0 <= made.scene.size[1]:
                texts = [(s[2], s[3].split(" ")[0]) for s in made.scene if s[0] == "text" and s[6] == "left"]
                near = min(((abs(at + y0 - y), int(t)) for at, t in texts if t.isdigit() and int(t) in made.facts["rows"]), default=(99, 0))
                return near[1] if near[0] <= look.size else 0
        for inset in reversed(self.seen):
            box = self.number_box(inset, view, look)
            if box and box[0] <= x <= box[2] and box[1] <= y <= box[3]:
                return inset["number"]
        return None

    def facts(self):
        """A plain list for the AI."""
        done = []
        for inset in self.all:
            one = {"number": inset["number"], "title": inset["title"], "target": inset["target"],
                   "blocks": [{"zoom": dict(b["zoom"], of=b["zoom"]["of"]["name"])} if "zoom" in b and b["zoom"].get("of") else b
                              if next(iter(b)) in ("zoom", "table", "text") else {"scene": b["scene"].facts()} if "scene" in b and not isinstance(b["scene"], Scene) else {next(iter(b)): True} for b in inset["blocks"]]}
            if inset["source"]:
                one["source"] = inset["source"]
            one["shown"] = "hidden" if inset["hidden"] else "in the list" if inset["listed"] else "folded" if inset["folded"] else "open"
            if inset["number"] in self.views:
                one["own_window"] = True
            if inset.get("foreign"):
                one["remark"] = "made for another picture"
            done.append(one)
        return done


# --------------------------------------------------------------------------- #
# words of a command
# --------------------------------------------------------------------------- #
COMMANDS = ('inset add {"target": [x, y, width, height], "title": "...", "blocks": [{"zoom": {"factor": 8}}, {"table": [["length", 0.42, "mm", "ng"]]}], '
            '"source": "where the numbers come from"} (a target is also [x, y], a list of points or {"circle": [x, y, radius]}), inset add X,Y,W,H TITLE, '
            'inset change N {...}, inset fold N, inset open N, inset hide N (out of sight, nothing is lost), inset show N (or all), inset only N (all others hidden), inset remove N (or all), inset window N (the same in a large window of its own), inset full N (fills this window; back with inset back), inset select N 3,18 (points of its chart, or marked, or none), '
            'inset undo, inset arrange, inset list')


def command(insets, text, window=None, full=None):
    """Do what a line that begins with "inset" says; returns the answer: a sentence, or facts with the sentence in "done".
    *window(number)* opens an inset in a window of its own; *full(number)* fills the window of the picture with it, *full(None)* goes back."""
    import json
    words = (text if isinstance(text, str) else " ".join(map(str, text))).strip().split(None, 2)
    what, rest = (words[1].lower() if len(words) > 1 else "list"), words[2] if len(words) > 2 else ""

    def facts(source):
        try:
            value = json.loads(source)
        except ValueError as exc:
            raise ValueError("this is no JSON (%s). Known: %s" % (exc, COMMANDS)) from None
        if not isinstance(value, dict):
            raise ValueError("an inset is written as {...}. Known: " + COMMANDS)
        return value

    def out_of_sight():
        count = len(insets.all) - len(insets.seen)
        return "%d of %d hidden" % (count, len(insets.all)) if count else "none is hidden"

    def number(source):
        try:
            return int(source.lstrip("#"))
        except ValueError:
            raise ValueError("which inset? Its number, not %r" % source) from None
    if what == "add":
        if rest.startswith("{"):
            words = facts(rest)
        else:
            place, _, title = rest.partition(" ")
            try:
                words = {"target": [float(v) for v in place.split(",")], "title": title}
            except ValueError:
                raise ValueError("where? Known: " + COMMANDS) from None
        words.pop("number", None)
        made = insets.add(**words)
        return {"done": "inset %d added" % made, "number": made}
    if what == "help":
        return COMMANDS
    if what == "list":
        facts = insets.facts()                                   # the sentence alone says enough for those who see only the text of an answer
        named = "; ".join("%d %s%s (%s)" % (f["number"], json.dumps(f["title"], ensure_ascii=False) if f["title"] else "without a title", "" if not f["target"] or "outline" in f["target"]
                                            else " at " + " ".join("%s %s" % (k, ",".join("%g" % v for v in p)) for k, p in f["target"].items()), f["shown"]) for f in facts[:20])
        return {"done": "%d inset%s%s%s" % (len(facts), "" if len(facts) == 1 else "s", ": " * bool(facts) + named, "; ..." * (len(facts) > 20)), "insets": facts}
    if what == "undo":
        return "the last change of the insets is undone" if insets.undo() else "there is nothing to undo"
    if what in ("hide", "show"):
        chosen = None if rest.strip().lower() == "all" else [number(n) for n in rest.replace(",", " ").split()] or [number("")]
        done = (insets.hide if what == "hide" else insets.show)(chosen)
        named = "all insets" if chosen is None else "inset%s %s" % ("s" * (len(chosen) > 1), ", ".join(map(str, chosen)))
        return "%s %s; %s" % (named, "hidden" if what == "hide" else "shown", out_of_sight()) if done or chosen is None else "%s: no change; %s" % (named, out_of_sight())
    if what == "only":
        insets.alone(number(rest))
        return "only inset %d is shown; %s" % (number(rest), out_of_sight())
    if what == "arrange":
        insets.tidy()
        return "the insets have new places"
    if what in ("remove", "close", "delete") and rest.lower() == "all":
        insets.remove()
        return "all insets removed"
    if what == "window":
        which = number(rest)
        insets.find(which)
        if window is None:
            raise ValueError("there is no way to open a window here")
        return window(which)
    if what in ("full", "maximize", "maximise", "back"):
        which = None if what == "back" else number(rest)
        if which is not None:
            insets.find(which)
        if full is None:
            raise ValueError("this window has no picture that a small window could cover")
        return full(which)
    if what == "select":
        which, _, more = rest.partition(" ")
        inset = insets.all[insets.find(number(which))]
        charts = insets.charts(inset)
        if not charts:
            raise ValueError("inset %s has no chart of measured values" % which)
        chart = charts[0]
        chart.view.do("clear" if more.strip().lower() in ("", "none") else "select " + more)
        insets.changed(False)
        lost = "" if chart.fits(insets.picture) or not chart.rows.size else "; the chart does not know the places of its rows in this picture (regions=)"
        return {"done": "inset %s: %s%s%s" % (which, chart.view.sentence(), lost, "; this inset is hidden" if inset["hidden"] else ""), **chart.facts()}
    if what in ("change", "fold", "open", "remove", "close", "delete"):
        which, _, more = rest.partition(" ")
        which = number(which)
        if what == "change":
            more = facts(more)
            more.pop("number", None)
            insets.change(which, **more)
            return "inset %d changed" % which
        if what == "fold":
            insets.change(which, folded=True)
        elif what == "open":
            insets.first(which)
        else:
            insets.remove(which)
        return "inset %d %s" % (which, {"fold": "folded", "open": "opened"}.get(what, "removed"))
    raise ValueError("%r is no command for insets. Known: %s" % (what, COMMANDS))


def _words_of(words):
    """A mark of the words of one inset: equal only for the same words."""
    import hashlib
    import json

    def plain(value):
        if isinstance(value, np.ndarray):
            return [value.dtype.str, value.shape, hashlib.sha256(np.ascontiguousarray(value).tobytes()).hexdigest()]
        return value.item() if isinstance(value, np.generic) else "%s %d" % (type(value).__name__, id(value))
    return hashlib.sha256(json.dumps(words, sort_keys=True, default=plain).encode("utf-8")).hexdigest()


def read_all(wanted, picture):
    """The insets of a list of dicts, as ``show(img, insets=[...])`` takes them."""
    insets = Insets(picture)
    for words in [wanted] if isinstance(wanted, dict) else wanted:
        if not isinstance(words, dict):
            raise ValueError("insets is a list of dicts such as {\"target\": [x, y, width, height], \"title\": \"...\"}")
        insets.add(**words)
        insets.all[-1]["given"] = _words_of(words)
    insets.past.clear()
    return insets
