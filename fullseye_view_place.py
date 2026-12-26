# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Where a window goes: words, numbers, free spots and tiles. Pure arithmetic, no Qt.

Every rectangle is ``(x, y, width, height)`` in pixels of the desktop: one coordinate system for all
screens and windows (a screen to the left of or above the main one has negative numbers). A *screen* is a
dict ``{"number", "main", "x", "y", "width", "height", "free": [x, y, width, height], "scaling"}``; ``free``
is the screen without the task bar. :func:`with_terminal` adds what the terminal of the conversation leaves free.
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
CHROME = (22, 170)
#: A side of the terminal has room when a window of this size fits into it (pixels at 100 % scaling).
ROOM = (480, 360)
#: A terminal without such a side (maximized) is covered in part, but never where the person types: what opens by itself leaves this
#: share at its left free, and everything but "full", "center" and a place in pixels this share at the bottom.
KEEP_LEFT, KEEP_BELOW = 0.54, 0.20

HELP = ("place is one of %s, or four numbers x, y, width, height (pixels of the desktop, or fractions 0..1 of the free area)"
        % ", ".join(WORDS))


def parse(place):
    """*place* as ``("word", word)``, ``("part", (x, y, width, height))`` in fractions 0..1 or ``("pixels", ...)``; ``None`` stays ``None``.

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
    if numbers == (0, 0, 1, 1):
        return "word", "full"
    return "part" if all(0 <= v <= 1 for v in numbers) else "pixels", numbers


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
    """The area that two rectangles have in common."""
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


def clamp(rect, screen, area=None):
    """*rect* moved and cut so that it lies inside the free area of *screen* (or in *area* of it), not smaller than ``MIN_SIZE``."""
    fx, fy, fw, fh = area or screen["free"]
    scale = float(screen.get("scaling") or 1.0)
    width = int(round(min(max(rect[2], min(MIN_SIZE[0] * scale, fw)), fw)))
    height = int(round(min(max(rect[3], min(MIN_SIZE[1] * scale, fh)), fh)))
    x = int(round(min(max(rect[0], fx), fx + fw - width)))
    y = int(round(min(max(rect[1], fy), fy + fh - height)))
    return x, y, width, height


def resolve(place, screens, screen=None, current=None):
    """A parsed place as a rectangle inside a screen.

    *screen* is a number or ``None`` (the screen of *current*, the rectangle the window has now, else the
    main one, or that which :func:`with_terminal` prefers). Fractions and words count in the free area of that screen, beside
    a terminal in what it leaves free; pixels are pixels of the desktop.
    """
    kind, value = place
    if screen is not None:
        target = screen_by_number(screens, screen)
    elif current is not None:
        target = screen_of(current, screens)
    else:
        target = next((s for s in screens if s.get("prefer")), None) or main_screen(screens)
    if kind == "pixels":
        rect = value
        if screen is None:
            target = screen_of(rect, screens)
        elif screen_of(rect, screens) is not target:          # numbers counted from the corner of the named screen
            rect = (value[0] + target["x"], value[1] + target["y"], value[2], value[3])
        return clamp(rect, target)
    part = WORDS[value] if kind == "word" else value
    area = target["free"] if value in target.get("asked", ()) else target.get("words") or target["free"]
    fx, fy, fw, fh = area
    left, top = fx + round(part[0] * fw), fy + round(part[1] * fh)
    right, bottom = fx + round((part[0] + part[2]) * fw), fy + round((part[1] + part[3]) * fh)
    return clamp((left, top, right - left, bottom - top), target, area)


# --------------------------------------------------------------------------- #
# beside the terminal
# --------------------------------------------------------------------------- #
def sides(free, rect):
    """What *rect* leaves uncovered of *free*: ``{"right": [x, y, width, height], "left": ..., "below": ..., "above": ...}``."""
    fx, fy, fw, fh = free
    x0, y0 = max(fx, rect[0]), max(fy, rect[1])
    x1, y1 = min(fx + fw, rect[0] + rect[2]), min(fy + fh, rect[1] + rect[3])
    if x1 <= x0 or y1 <= y0:
        return {"right": list(free)}
    parts = {"right": [x1, fy, fx + fw - x1, fh], "left": [fx, fy, x0 - fx, fh],
             "below": [fx, y1, fw, fy + fh - y1], "above": [fx, fy, fw, y0 - fy]}
    return {name: part for name, part in parts.items() if part[2] > 0 and part[3] > 0}


def seen(content, size, scale=1.0):
    """How large a picture of *content* = (width, height, ...) pixels is seen in a window of *size* (the zoom of "fit")."""
    width, height = content[:2] if content and min(content) > 0 else (4, 3)
    return min(max(1.0, size[0] - CHROME[0] * scale) / width, max(1.0, size[1] - CHROME[1] * scale) / height)


def with_terminal(screens, terminal, content=None, near=()):
    """The *screens* for a conversation that runs in the window *terminal* = (x, y, width, height), as copies.

    The person types there, so it stays readable. Another screen takes the pictures (``"prefer"``). On the screen of the terminal
    three keys are added: ``"words"`` = the area in which words, fractions and tiles count, ``"alone"`` = the area for windows without
    a place, ``"spare"`` = the screen above the last lines of the terminal, for when windows that must stay fill the other areas,
    ``"asked"`` = the words that mean the whole screen all the same. The areas are the side of the terminal on which a picture
    of *content* = (width, height) is seen largest; the side where the windows *near* (rectangles) stand already comes first. Where no
    side has room for a window, "alone" is the right part of the screen, above the last lines of the terminal.
    """
    home = screen_of(terminal, screens)
    result = [dict(s) for s in screens]
    own = next(s for s in result if s["number"] == home["number"])
    others = [s for s in result if s is not own]
    if others:
        cx, cy = terminal[0] + terminal[2] / 2, terminal[1] + terminal[3] / 2
        min(others, key=lambda s: (not s.get("main"), math.hypot(s["x"] + s["width"] / 2 - cx, s["y"] + s["height"] / 2 - cy)))["prefer"] = True
    fx, fy, fw, fh = own["free"]
    scale = float(own.get("scaling") or 1.0)
    fits = {name: part for name, part in sides(own["free"], terminal).items()
            if part[2] >= ROOM[0] * scale and part[3] >= ROOM[1] * scale}
    own["terminal"] = [int(v) for v in terminal]
    height = int(min(fh * (1 - KEEP_BELOW), terminal[1] + terminal[3] - fh * KEEP_BELOW - fy))
    if height < ROOM[1] * scale:                                 # a flat terminal at the upper edge
        height = int(fh * (1 - KEEP_BELOW))
    own["spare"] = [fx, fy, fw, height]
    if fits:
        side = max(fits, key=lambda name: (sum(_overlap(rect, fits[name]) for rect in near), seen(content, fits[name][2:], scale)))
        own.update(side=side, words=fits[side], alone=fits[side], asked=("full",))
        return result
    left = fx + round(fw * KEEP_LEFT)
    own.update(side="over", words=[fx, fy, fw, height], alone=[left, fy, fx + fw - left, height], asked=("full", "center"))
    return result


def shares(count, area, side="right", scale=1.0):
    """*area* divided among *count* windows: one above the other in a high side of the terminal (right, left, over it), next to each
    other in a wide one (below, above); more than three in two or more lanes."""
    x, y, width, height = area
    high = side not in ("below", "above")
    length, across, least = (height, width, MIN_SIZE[::-1]) if high else (width, height, MIN_SIZE)
    lanes = 1 if count <= 3 else 2
    while lanes < count and length / math.ceil(count / lanes) < least[0] * scale and across / (lanes + 1) >= least[1] * scale:
        lanes += 1
    steps, result = math.ceil(count / lanes), []
    for i in range(count):
        step, lane = divmod(i, lanes)
        a0, a1 = length * step // steps, length * (step + 1) // steps
        b0, b1 = across * lane // lanes, across * (lane + 1) // lanes
        result.append((x + b0, y + a0, b1 - b0, a1 - a0) if high else (x + a0, y + b0, a1 - a0, b1 - b0))
    return result


def mostly(rect, area):
    """Does at least half of *rect* lie in *area*?"""
    return 2 * _overlap(rect, area) >= rect[2] * rect[3]


def empty_part(area, taken, content=None, scale=1.0, least=ROOM):
    """The part of *area* that covers no window in *taken* and shows a picture of *content* largest; ``None`` when none has room
    (*least* = smallest width and height at 100 % scaling)."""
    x, y, width, height = area
    taken = [r for r in taken if _overlap(area, r)]
    if not taken:
        return list(area)
    if len(taken) > 8:
        return None
    xs = sorted({x, x + width} | {v for r in taken for v in (r[0], r[0] + r[2]) if x < v < x + width})
    ys = sorted({y, y + height} | {v for r in taken for v in (r[1], r[1] + r[3]) if y < v < y + height})
    parts = [[a, b, c - a, d - b] for i, a in enumerate(xs) for c in xs[i + 1:] if c - a >= least[0] * scale
             for j, b in enumerate(ys) for d in ys[j + 1:] if d - b >= least[1] * scale]
    parts = [p for p in parts if not any(_overlap(p, r) for r in taken)]
    return max(parts, key=lambda p: (seen(content, p[2:], scale), p[0]), default=None)


def _beside(count, areas, keep, scale=1.0):
    """*count* rectangles side by side in the first of *areas* that has room for them beside the windows *keep*; ``None`` when none has."""
    for least in (ROOM, MIN_SIZE):
        for area in areas:
            part = empty_part(area, keep, None, scale, least)
            found = tiles(count, {"free": part}) if part else []
            if found and all(r[2] >= least[0] * scale and r[3] >= least[1] * scale for r in found):
                return found
    return None


def stepped(area, taken, scale=1.0):
    """*area* where it covers windows: a little to the right and below, so that their titles can still be seen."""
    step = int(32 * scale) * min(4, sum(1 for r in taken if _overlap(area, r)))
    return [area[0] + step, area[1] + step, area[2] - step, area[3] - step]


def wanted_size(content, screen):
    """Outer size of a new window for a picture of *content* = (width, height) pixels, or ``None``. A third number: the largest zoom.

    Small pictures are enlarged up to three times, large ones take at most 46 % of the free width, so that
    a second window finds room beside the first.
    """
    fw, fh = screen["free"][2:]
    scale = float(screen.get("scaling") or 1.0)
    most = (fw * 0.46, min(fh, fh * 0.76 + 30 * scale))          # 30: the row with the buttons takes nothing from the picture
    if not content or content[0] <= 0 or content[1] <= 0:
        return int(min(640 * scale, most[0])), int(min(520 * scale, most[1]))
    chrome = CHROME[0] * scale, CHROME[1] * scale
    room = max(1.0, most[0] - chrome[0]), max(1.0, most[1] - chrome[1])
    zoom = min(room[0] / content[0], room[1] / content[1], (content[2] if len(content) > 2 else 3.0) * scale)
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
    """*count* rectangles that fill the free area side by side (what a terminal leaves free): one row up to three, then a grid."""
    if count < 1:
        return []
    fx, fy, fw, fh = screen.get("words") or screen["free"]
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
    for area in (screen.get("words"), screen["free"]):
        if area:
            part = ((rect[0] - area[0]) / area[2], (rect[1] - area[1]) / area[3], rect[2] / area[2], rect[3] / area[3])
            for word, want in WORDS.items():
                if all(abs(a - b) <= slack for a, b in zip(part, want)):
                    return word
    return None
