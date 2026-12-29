# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Insets of a picture as plain JSON (for a file and for the way to the window), and as files for a report. No Qt in here.

A file ``NAME.insets.json`` holds the places in pixels of the picture, together with the size and the fingerprint of that picture. It never holds the
picture itself, nor its path. The fingerprint is the SHA-256 of the pixels, so a file name may change and the notes still find their picture.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import math
import os
import re

import numpy as np

from fullseye_view_kinds import _name_to_read

from fullseye_view_chart_draw import Scene

FORMAT, VERSION, ENDING = "fullseye insets", 1, ".insets.json"
KEPT = ("number", "title", "target", "blocks", "source", "width", "folded")
MOST_PIXELS, MOST_SHAPES, MOST_POINTS = 64_000_000, 50_000, 2_000_000
_COLOUR = re.compile(r"#[0-9a-fA-F]{6}\Z")


# --------------------------------------------------------------------------- #
# pictures and drawings as JSON
# --------------------------------------------------------------------------- #
def png(pixels):
    from PIL import Image
    space = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(pixels)).save(space, "PNG")
    return space.getvalue()


def _packed(pixels):
    return {"png": base64.b64encode(png(pixels)).decode("ascii")}


def _pixels(value):
    """RGBA from ``{"png": ...}``; it may come from another process or from a file of somebody else."""
    from PIL import Image
    try:
        if set(value) != {"png"}:
            raise ValueError
        image = Image.open(io.BytesIO(base64.b64decode(value["png"], validate=True)), formats=["PNG"])
        if image.width * image.height > MOST_PIXELS:
            raise ValueError
        return np.array(image.convert("RGBA"))
    except (ValueError, TypeError, OSError, SyntaxError, binascii.Error, Image.DecompressionBombError):
        raise ValueError("a picture in the insets cannot be read: it is {\"png\": base64} with at most %d million pixels" % (MOST_PIXELS // 1_000_000)) from None


def scene_out(scene):
    shapes = []
    for kind, *rest in scene:
        if kind in ("line", "area"):
            rest[0] = np.round(rest[0], 3).tolist()
        elif kind == "image":
            rest[4] = _packed(rest[4])
        shapes.append([kind, *rest])
    return {"size": list(scene.size), "ground": scene.ground, "shapes": shapes}


def scene_in(value):
    """A Scene from its JSON, or ``ValueError``: every number is finite, every colour is #rrggbb."""
    def number(v, low=-1e6, high=1e6):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high:
            raise ValueError
        return float(v)

    def colour(v, need=False):
        if v is None and not need:
            return None
        if not isinstance(v, str) or not _COLOUR.match(v):
            raise ValueError
        return v

    def points(v, least):
        found = np.array(v, np.float64)
        if found.ndim != 2 or found.shape[1] != 2 or len(found) < least or not (np.abs(found) <= 1e6).all():
            raise ValueError
        return found
    try:
        scene, count = Scene(number(value["size"][0], 1, 20000), number(value["size"][1], 1, 20000), colour(value.get("ground"))), 0
        if len(value["shapes"]) > MOST_SHAPES:
            raise ValueError
        for kind, *v in value["shapes"]:
            if kind == "rect":
                x, y, w, h, fill, alpha, stroke, thick = v
                scene.rect(number(x), number(y), number(w), number(h), colour(fill), number(alpha, 0, 1), colour(stroke), number(thick, 0))
            elif kind == "line":
                at, ink, thick, alpha, dash = v
                at = points(at, 1)
                scene.line(at, colour(ink, True), number(thick, 0), number(alpha, 0, 1), [number(d, .01) for d in dash] if dash else None)
                count += len(at)
            elif kind == "area":
                at, ink, alpha = v
                at = points(at, 1)
                scene.area(at, colour(ink, True), number(alpha, 0, 1))
                count += len(at)
            elif kind == "dot":
                x, y, r, fill, stroke, thick = v
                scene.dot(number(x), number(y), number(r, 0), colour(fill), colour(stroke), number(thick, 0))
            elif kind == "text":
                x, y, text, ink, size, align, bold, turn = v
                if align not in ("left", "center", "right"):
                    raise ValueError
                scene.text(number(x), number(y), str(text)[:2000], colour(ink, True), number(size, 1, 500), align, bool(bold), bool(turn))
            elif kind == "image":
                x, y, w, h, pixels, smooth = v
                scene.image(number(x), number(y), number(w, 0), number(h, 0), _pixels(pixels), bool(smooth))
            else:
                raise ValueError
            if count > MOST_POINTS:
                raise ValueError
    except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        raise ValueError("a drawing in the insets cannot be read" + (": " + str(exc) if str(exc).startswith("a picture") else "")) from None
    return scene


def as_scene(value):
    """What a block ``{"scene": ...}`` takes: a Scene, its JSON, or a chart of the package. A chart of measured values stays one (``Measured``)."""
    if isinstance(value, Scene):
        return value
    from fullseye_view_insets_plot import measured
    plot = measured(value)
    if plot is not None:
        return plot
    if isinstance(value, dict) and "shapes" in value:
        return scene_in(value)
    import studio_theme
    from fullseye_view_widget import language
    dark, lang = studio_theme.current_name() != "panel", language()
    if isinstance(value, dict) and "chart" in value:            # {"chart": picture, "view": "histogram"}: for those who can write only JSON
        from fullseye_view_chart_model import chart
        value = chart(value["chart"], **{k: v for k, v in value.items() if k != "chart"})
    if isinstance(value, dict) and value.get("kind") == "chart":                       # fullseye.show takes the same: chart("a.png", view="histogram")
        from fullseye_view_chart_model import from_item
        value = from_item(value)
    if callable(getattr(value, "scene", None)):
        value = value.scene(380, 250, dark=dark, lang=lang)
    elif callable(getattr(value, "draw", None)):
        from fullseye_view_chart_model import Look
        value = value.draw(380, 250, Look(dark, lang))
    if not isinstance(value, Scene):
        raise ValueError("scene takes a chart, a plot or a drawing of fullseye_view_chart_draw.Scene, not %s" % type(value).__name__)
    return value


def as_pixels(value):
    """``(RGBA, (low, high) or None)`` of a picture of any type, as ``show`` shows it alone; the two numbers are those of black and white."""
    if isinstance(value, dict):
        return _pixels(value), None
    from fullseye_view_source import as_picture, display_range
    from fullseye_view_widget import eight_bit
    array, _notes = as_picture(value)
    low, high, _note = display_range(array)
    shown = eight_bit(array.astype(np.uint8) if array.dtype.kind == "b" else array, {"low": low, "high": high})
    if shown.ndim == 2:
        shown = np.repeat(shown[..., None], 3, 2)
    if shown.shape[2] == 3:
        shown = np.concatenate([shown, np.full((*shown.shape[:2], 1), 255, np.uint8)], 2)
    return np.ascontiguousarray(shown), None if array.dtype == np.uint8 or array.dtype.kind == "b" else (low, high)


def blocks_out(blocks):
    done = []
    for block in blocks:
        (kind, value), = block.items()
        if kind == "scene":
            value = scene_out(value) if isinstance(value, Scene) else value.out()
        elif kind == "image":
            value = _packed(value)
        elif kind == "zoom" and value.get("of"):
            value = dict(value, of=dict(value["of"], pixels=_packed(value["of"]["pixels"])))
        done.append({kind: value})
    return done


def plain(insets):
    """The insets of a model as plain JSON, which ``fullseye_view_insets_model.read_all`` takes."""
    done = []
    for inset in insets.all:
        one = {k: inset[k] for k in KEPT}
        one["blocks"] = blocks_out(inset["blocks"])
        for name in ("foreign", "hidden"):
            if inset.get(name):
                one[name] = True
        if inset["own"] and inset["spot"] is not None:           # where a person has put it, as a share of the free way in the window
            one["spot"] = [round(float(v), 5) for v in inset["spot"]]
        done.append(one)
    return done


# --------------------------------------------------------------------------- #
# the file
# --------------------------------------------------------------------------- #
def _as_stored(array):
    """The whole numbers of a file, when *array* is exactly these numbers divided by their largest one: with 8 bits where they are enough, else with 16."""
    if array.dtype.kind == "b":
        return array.astype(np.uint8) * np.uint8(255)
    if array.dtype == np.uint16:                                 # 8 bits written as 16: every number twice, 0xABAB
        return (array >> 8).astype(np.uint8) if (array % 257 == 0).all() else array
    if array.dtype.kind != "f" or not array.size or not (array.min() >= 0 and array.max() <= 1):
        return array
    for most, kind in ((255, np.uint8), (65535, np.uint16)):
        whole = np.rint(array.astype(np.float64) * most)
        if (np.abs(array - whole / most) <= 2 * np.finfo(array.dtype).eps).all():
            return whole.astype(kind)
    return array


def fingerprint(array):
    """Of the pixels: type, sides and numbers. The same picture from another file has the same, and so has the picture that was divided by 255 or 65535 to
    lie between 0 and 1, as an operator takes it."""
    array = _as_stored(np.asarray(array))
    array = np.ascontiguousarray(array.astype(array.dtype.newbyteorder("<"), copy=False))
    found = hashlib.sha256(("%s %s;" % (array.dtype.str, "x".join(map(str, array.shape)))).encode("ascii"))
    found.update(memoryview(array).cast("B"))
    return "sha256:" + found.hexdigest()


def document(insets, array):
    """What the file holds."""
    return {"format": FORMAT, "version": VERSION, "picture": {"width": int(array.shape[1]), "height": int(array.shape[0]), "fingerprint": fingerprint(array)},
            "insets": plain(insets)}


def text_of(insets, array):
    return json.dumps(document(insets, array), ensure_ascii=False, indent=1) + "\n"


def read_file(path):
    """The document in a file, as far as it is one."""
    path = _name_to_read(path)
    if os.path.getsize(path) > 1 << 28:
        raise ValueError("%s is too large for a file of insets" % os.path.basename(path))
    with open(path, encoding="utf-8-sig") as fh:
        try:
            value = json.load(fh)
        except (ValueError, RecursionError) as exc:
            raise ValueError("%s is no file of insets: %s" % (os.path.basename(path), exc)) from None
    if not is_document(value):
        raise ValueError("%s is no file of insets: \"format\": \"%s\" is missing" % (os.path.basename(path), FORMAT))
    return value


def is_document(value):
    return isinstance(value, dict) and value.get("format") == FORMAT


def listed(value, array, anyway=False):
    """The insets of a document for the picture *array*, as ``read_all`` takes them. Another size is always refused: the places mean nothing there. Other pixels
    are refused, too; with *anyway* the insets come, and each one says that it was made for another picture."""
    if value.get("version") != VERSION:
        raise ValueError("this file of insets has the version %s; this Fullseye reads version %d" % (value.get("version"), VERSION))
    picture, insets = value.get("picture"), value.get("insets")
    if not isinstance(picture, dict) or not isinstance(insets, list) or not all(isinstance(i, dict) for i in insets):
        raise ValueError("the file of insets is not complete: picture and insets are needed")
    size = int(array.shape[1]), int(array.shape[0])
    if (picture.get("width"), picture.get("height")) != size:
        raise ValueError("these insets belong to a picture of %s x %s pixels, and this one has %d x %d" % (picture.get("width"), picture.get("height"), *size))
    if picture.get("fingerprint") != fingerprint(array):
        if not anyway:
            raise ValueError("these insets belong to another picture: the size is the same, the pixels are not. To use them all the same, with a note in each: \"anyway\"")
        insets = [dict(i, foreign=True) for i in insets]
    return insets
