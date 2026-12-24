# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Where a window goes: words, numbers, free spots and tiles. Pure arithmetic, no Qt.

Every rectangle is ``(x, y, width, height)`` in pixels of the desktop: one coordinate system for all
screens and windows (a screen to the left of or above the main one has negative numbers). A *screen* is a
dict ``{"number", "main", "x", "y", "width", "height", "free": [x, y, width, height], "scaling"}``; ``free``
is the screen without the task bar.
"""
from __future__ import annotations

import math
import re

#: The words for a place -> part of the free area (x, y, width, height as fractions).
WORDS = {
    "left": (0.0, 0.0, 0.5, 1.0), "right": (0.5, 0.0, 0.5, 1.0),
    "top": (0.0, 0.0, 1.0, 0.5), "bottom": (0.0, 0.5, 1.0, 0.5),
    "top-left": (0.0, 0.0, 0.5, 0.5), "top-right": (0.5, 0.0, 0.5, 0.5),
    "bottom-left": (0.0, 0.5, 0.5, 0.5), "bottom-right": (0.5, 0.5, 0.5, 0.5),
    "center": (0.2, 0.15, 0.6, 0.7), "full": (0.0, 0.0, 1.0, 1.0),
}
#: Other spellings that people and models use.
SAME = {"centre": "center", "middle": "center", "fullscreen": "full", "full-screen": "full", "maximize": "full",
        "maximized": "full", "max": "full", "whole": "full", "upper-left": "top-left", "upper-right": "top-right",
        "lower-left": "bottom-left", "lower-right": "bottom-right", "left-top": "top-left", "right-top": "top-right",
        "left-bottom": "bottom-left", "right-bottom": "bottom-right", "topleft": "top-left", "topright": "top-right",
        "bottomleft": "bottom-left", "bottomright": "bottom-right", "left-half": "left", "right-half": "right",
        "top-half": "top", "bottom-half": "bottom", "upper": "top", "lower": "bottom", "above": "top", "below": "bottom"}
#: No window is made smaller than this (pixels at 100 % scaling): the buttons would no longer fit.
MIN_SIZE = (280, 200)
#: Wanted outer size of a new window besides its picture (frame, title, status line), pixels at 100 %.
CHROME = (22, 140)

HELP = ("place is one of %s, or four numbers x, y, width, height (pixels of the desktop, or fractions 0..1 of the free area)"
        % ", ".join(WORDS))


def parse(place):
    """*place* as ``("word", word)`` or ``("numbers", (x, y, width, height))``; ``None`` stays ``None``.

    ``ValueError`` names the right words, so that the next try of an agent is right.
    """
    if place is None or (isinstance(place, str) and not place.strip()):
        return None
    if isinstance(place, str):
        word = re.sub(r"[\s_]+", "-", place.strip().lower())
        word = SAME.get(word, word)
        if word in WORDS:
            return "word", word
        parts = [p for p in re.split(r"[\s,;xX\[\]()]+", place.strip()) if p]
        try:
            numbers = [float(p) for p in parts]
        except ValueError:
            numbers = None
        if not numbers:
            raise ValueError("unknown place %r: %s" % (place[:60], HELP))
        place = numbers
    if isinstance(place, dict):
        try:
            place = [place[k] for k in ("x", "y", "width", "height")]
        except KeyError as exc:
            raise ValueError("place without %s: %s" % (exc.args[0], HELP)) from None
    try:
        numbers = tuple(float(v) for v in place)
    except (TypeError, ValueError):
        raise ValueError("place not understood: %s" % HELP) from None
    if len(numbers) != 4 or not all(math.isfinite(v) for v in numbers):
        raise ValueError("%d number%s for a place: %s" % (len(numbers), "" if len(numbers) == 1 else "s", HELP))
    if numbers[2] <= 0 or numbers[3] <= 0:
        raise ValueError("width and height of a place are larger than 0: %s" % HELP)
    return "numbers", numbers


def screen_by_number(screens, number):
    """The screen with this number; ``ValueError`` names the numbers that exist."""
    for screen in screens:
        if screen["number"] == number:
            return screen
    raise ValueError("no screen %r; there %s: %s" % (number, "is one screen" if len(screens) == 1 else "are screens",
                                                      ", ".join(str(s["number"]) for s in screens)))


def main_screen(screens):
    """The main screen (the first one when none is marked)."""
    return next((s for s in screens if s.get("main")), screens[0])


def _overlap(a, b):
    width = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    height = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return width * height if width > 0 and height > 0 else 0


def screen_of(rect, screens):
    """The screen that holds most of *rect*, else the nearest one."""
    best = max(screens, key=lambda s: _overlap(rect, (s["x"], s["y"], s["width"], s["height"])))
    if _overlap(rect, (best["x"], best["y"], best["width"], best["height"])):
        return best
    cx, cy = rect[0] + rect[2] / 2, rect[1] + rect[3] / 2

    def distance(s):
        dx = max(s["x"] - cx, 0, cx - s["x"] - s["width"])
        dy = max(s["y"] - cy, 0, cy - s["y"] - s["height"])
        return dx * dx + dy * dy
    return min(screens, key=distance)


def clamp(rect, screen):
    """*rect* moved and cut so that it lies inside the free area of *screen*, not smaller than ``MIN_SIZE``."""
    fx, fy, fw, fh = screen["free"]
    scale = float(screen.get("scaling") or 1.0)
    width = int(round(min(max(rect[2], min(MIN_SIZE[0] * scale, fw)), fw)))
    height = int(round(min(max(rect[3], min(MIN_SIZE[1] * scale, fh)), fh)))
    x = int(round(min(max(rect[0], fx), fx + fw - width)))
    y = int(round(min(max(rect[1], fy), fy + fh - height)))
    return x, y, width, height


def resolve(place, screens, screen=None, current=None):
    """A parsed place as a rectangle inside a screen.

    *screen* is a number or ``None`` (the screen of *current*, the rectangle the window has now, else the
    main one). Fractions and words count in the free area of that screen; pixels are pixels of the desktop.
    """
    kind, value = place
    if screen is not None:
        target = screen_by_number(screens, screen)
    elif current is not None:
        target = screen_of(current, screens)
    else:
        target = main_screen(screens)
    if kind == "numbers" and not all(0 <= v <= 1 for v in value):
        rect = value
        if screen is None:
            target = screen_of(rect, screens)
        elif screen_of(rect, screens) is not target:          # numbers counted from the corner of the named screen
            rect = (value[0] + target["x"], value[1] + target["y"], value[2], value[3])
        return clamp(rect, target)
    part = WORDS[value] if kind == "word" else value
    fx, fy, fw, fh = target["free"]
    left, top = fx + round(part[0] * fw), fy + round(part[1] * fh)
    right, bottom = fx + round((part[0] + part[2]) * fw), fy + round((part[1] + part[3]) * fh)
    return clamp((left, top, right - left, bottom - top), target)


def wanted_size(content, screen):
    """Outer size of a new window for a picture of *content* = (width, height) pixels, or ``None``.

    Small pictures are enlarged up to three times, large ones take at most 46 % of the free width, so that
    a second window finds room beside the first.
    """
    fw, fh = screen["free"][2:]
    scale = float(screen.get("scaling") or 1.0)
    most = (fw * 0.46, fh * 0.76)
    if not content or content[0] <= 0 or content[1] <= 0:
        return int(min(640 * scale, most[0])), int(min(520 * scale, most[1]))
    chrome = CHROME[0] * scale, CHROME[1] * scale
    room = max(1.0, most[0] - chrome[0]), max(1.0, most[1] - chrome[1])
    zoom = min(room[0] / content[0], room[1] / content[1], 3.0 * scale)
    width, height = content[0] * zoom + chrome[0], content[1] * zoom + chrome[1]
    low = min(420 * scale, most[0]), min(320 * scale, most[1])
    return int(min(max(width, low[0]), most[0])), int(min(max(height, low[1]), most[1]))


def _spots(size, screen, taken):
    """Corner positions worth trying for a window of *size*, from the right to the left."""
    fx, fy, fw, fh = screen["free"]
    width, height = size
    xs = {fx + fw - width, fx, fx + (fw - width) // 2}
    ys = {fy, fy + (fh - height) // 2, fy + fh - height}
    for x, y, w, h in taken:
        xs |= {x - width, x + w}
        ys |= {y, y - height, y + h}
    xs = [x for x in xs if fx <= x <= fx + fw - width]
    ys = [y for y in ys if fy <= y <= fy + fh - height]
    return [(x, y) for x in sorted(xs, reverse=True) for y in sorted(ys)]


def free_spot(content, screens, taken, prefer=None):
    """A place for a new window that covers no window in *taken*.

    *prefer* = the screen to begin with (dict). When the wanted size does not fit any more the window becomes
    smaller, down to ``MIN_SIZE``; when no screen has room left it goes where it covers least.
    """
    first = prefer or main_screen(screens)
    order = [first] + [s for s in screens if s is not first]
    for share in (1.0, 0.85, 0.7, 0.55, 0.45, 0.35):
        for screen in order:
            scale = float(screen.get("scaling") or 1.0)
            full = wanted_size(content, screen)
            size = tuple(int(max(v * share, m * scale)) for v, m in zip(full, MIN_SIZE))
            if size[0] > screen["free"][2] or size[1] > screen["free"][3]:
                continue
            for x, y in _spots(size, screen, taken):
                if not any(_overlap((x, y, *size), other) for other in taken):
                    if not taken:                              # the first window: right side, middle of the height
                        y = screen["free"][1] + (screen["free"][3] - size[1]) // 2
                    return clamp((x, y, *size), screen)
    size = wanted_size(content, first)
    step = int(32 * float(first.get("scaling") or 1.0))
    fx, fy, fw = first["free"][:3]
    spots = [(fx + fw - size[0] - i * step, fy + i * step) for i in range(12)] + _spots(size, first, taken)
    best = min(spots, key=lambda p: sum(_overlap((p[0], p[1], *size), other) for other in taken))
    return clamp((*best, *size), first)


def tiles(count, screen):
    """*count* rectangles that fill the free area side by side: one row up to three, then a grid."""
    if count < 1:
        return []
    fx, fy, fw, fh = screen["free"]
    across = count if count <= 3 else {5: 3, 6: 3, 7: 4, 8: 4}.get(count, math.ceil(math.sqrt(count) - 1e-9))
    down = math.ceil(count / across)
    if fw < fh:
        across, down = down, across
    result = []
    for i in range(count):
        row, column = divmod(i, across)
        left, right = fx + column * fw // across, fx + (column + 1) * fw // across
        top, bottom = fy + row * fh // down, fy + (row + 1) * fh // down
        result.append((left, top, right - left, bottom - top))
    return result


def word_for(rect, screens, slack=0.04):
    """The word that describes *rect* ("left", "top-right", ...) or ``None``: for the list of windows."""
    screen = screen_of(rect, screens)
    fx, fy, fw, fh = screen["free"]
    part = ((rect[0] - fx) / fw, (rect[1] - fy) / fh, rect[2] / fw, rect[3] / fh)
    for word, want in WORDS.items():
        if all(abs(a - b) <= slack for a, b in zip(part, want)):
            return word
    return None
