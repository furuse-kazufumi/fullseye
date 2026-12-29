# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The drawings of the lens window as lists of simple shapes, and what becomes of them: SVG and PNG here, the screen in the pane. No Qt.

One description for all three, so that a saved picture is the picture on the screen. A shape is a tuple:

    ("line", x0, y0, x1, y1, colour, width, dash)          ("poly", points (n, 2), stroke or None, width, dash, fill or None, closed)
    ("rays", points (rays, n, 2), colour, width, dash)     ("marks", points (n, 2), shape, size, colour)
    ("text", x, y, text, colour, size, align, bold)        align: two letters, l c r and t m b
    ("rect", x, y, w, h, fill, stroke)                     ("clip", x, y, w, h) ... ("end",)

Pixels, y downwards. ``measure(text, size, bold)`` gives the width of a text; the pane hands in that of Qt.
"""
from __future__ import annotations

import functools
import io
import math
import os

import numpy as np

from fullseye_view_tips import Cut
import fullseye_view_lens_trace as tracing
from fullseye_view_lens_data import glass_name, show
from fullseye_view_lens_result import sag

REAL = 96.0 / 25.4                                               # pixels per mm for the real size
TEXT, SMALL = 12, 11
#: Colours of the fields: told apart by people who do not see red and green, too; on dark and on light ground.
FIELDS = {"instrument": ("#56B4E9", "#F0A53A", "#2FC79A", "#F2E55C", "#E08CC0", "#FF8552", "#A9A6FF", "#C9C9C9", "#B9E26B"),
          "panel": ("#0066A8", "#B35A00", "#00785A", "#7A6800", "#A3417C", "#C23B22", "#5B4FC4", "#5A5A5A", "#4E7A0C")}
WAVES = {"instrument": ("#6FA8FF", "#5BD68B", "#FF7E6E"), "panel": ("#2456C8", "#137A3E", "#C4291C")}
SHAPES = ("dot", "cross", "box", "plus", "ring")


@functools.lru_cache(maxsize=8)
def palette(theme):
    """The colours of Fullseye by role, with those of the drawing added."""
    import studio_theme
    theme = studio_theme.normalise_theme(theme)
    c = dict(studio_theme.PALETTES[theme])
    dark = theme == "instrument"
    c.update(ground=c["bg0"] if dark else "#ffffff", glass="#7fb2d8", glass_line="#9cc4e4" if dark else "#3d6f96", axis="#6b7480" if dark else "#8a929c",
             ghost="#7d8590" if dark else "#8a9098", grid="#363c45" if dark else "#d5d9de", name=theme)
    return c


def wave_colours(waves, theme):
    """Short to long: blue, green, red."""
    base, order = WAVES[theme], np.argsort(np.argsort(waves))
    if len(waves) == 1:
        return [base[1]]
    out = []
    for i in order:
        x = 2.0 * i / (len(waves) - 1)
        a, b = base[min(1, int(x))], base[min(1, int(x)) + 1]
        part = x - min(1, int(x))
        out.append("#" + "".join("%02x" % round(int(a[j:j + 2], 16) * (1 - part) + int(b[j:j + 2], 16) * part) for j in (1, 3, 5)))
    return out


def field_colours(count, theme):
    return [FIELDS[theme][i % 9] for i in range(count)]


# --------------------------------------------------------------------------- #
# mm <-> pixels
# --------------------------------------------------------------------------- #
class Frame:
    """The place of the section in a drawing of *width* x *height* pixels: names above, dimensions and scale below, the lens between them.

    ``scale`` pixels per mm along the axis, ``scale * stretch`` in height, ``at`` the point (z, y) in the middle."""

    def __init__(self, model, width, height):
        self.width, self.height = max(1, width), max(1, height)
        self.names = 0 if height < 120 else 38 if height < 260 else 52
        self.rows = 0 if height < 190 else 1 if height < 280 else 3
        self.foot = 0 if height < 80 else 18 + (17 * self.rows + 4 if self.rows else 0)
        self.x, self.y, self.w, self.h = 0.0, float(self.names), float(self.width), max(1.0, self.height - self.names - self.foot)
        view, self.stretch = model.view, model.view["stretch"]
        self.whole = view["mode"] == "fit"
        if view["mode"] == "fit":
            z0, z1, y1 = extent(model.result)
            wide, high = max(z1 - z0, 1e-9), max(2.0 * y1, 1e-9)
            self.scale = min(max(1.0, self.w - 24.0) / wide, max(1.0, self.h - 8.0) / (high * self.stretch))
            self.at = ((z0 + z1) / 2.0, 0.0)
        else:
            self.scale, self.at = view["scale"], view["at"]
        self.cx, self.cy = self.x + self.w / 2.0, self.y + self.h / 2.0

    def px(self, z, y):
        return self.cx + (np.asarray(z, float) - self.at[0]) * self.scale, self.cy - (np.asarray(y, float) - self.at[1]) * self.scale * self.stretch

    def mm(self, x, y):
        return self.at[0] + (x - self.cx) / self.scale, self.at[1] - (y - self.cy) / (self.scale * self.stretch)


def extent(r):
    """z from, z to and half the height of what the whole lens shows."""
    z = [float(r.z.min()), float(r.z.max()), r.end_z]
    before = getattr(r, "lead", 0.15 * r.size)
    if not r.far and r.system["object_mm"] < 1.5 * (max(z) - min(z)):
        before = r.system["object_mm"]
    z.append(min(z[0], 0.0) - before)
    high = max(max(r.semi) * 1.08, _image_half(r))
    if not r.far and before == r.system["object_mm"]:
        high = max(high, max(abs(f) for f in r.fields))
    return min(z), max(z), high


def _image_half(r):
    """Half the height of the image plane in the drawing."""
    if r.rays is None or r.side == "image":
        return 0.6 * max(r.semi)
    y = np.abs(r.rays.y[-1].reshape(r.why.shape[0], r.why.shape[1], r.each)[:, :, :r.fan][r.why == 0])
    return float(min(np.nanmax(y, initial=0.0), 6.0 * max(r.semi))) * 1.05 + 1e-9 if y.size else 0.6 * max(r.semi)


def profile(r, i, count=33, half=None):
    """Points (z, y) of a surface from the lower to the upper rim, tilt and decentre included."""
    kept = r.__dict__.setdefault("profiles", {})                 # a picture needs each of them several times
    if (i, count, half) in kept:
        return kept[i, count, half]
    import raytrace as RT
    s = r.system["surfaces"][i]
    h = r.semi[i] if half is None else half
    y = np.linspace(-h, h, count)
    z = np.asarray(sag(s, y), float)
    if tuple(s["tilt"]) != (0.0, 0.0) or tuple(s["decenter"]) != (0.0, 0.0):
        p = np.stack([np.zeros(count), y, z], 1) @ RT._rot(*s["tilt"]).T
        y, z = p[:, 1] + s["decenter"][1], p[:, 2]
    kept[i, count, half] = z + r.z[i], y
    return kept[i, count, half]


def fans(r, frame, field, wave):
    """The rays of a field and a wavelength in pixels (rays, points, 2)."""
    first = (wave * len(r.fields) + field) * r.each
    z, y = r.rays.z[:, first:first + r.fan].T, r.rays.y[:, first:first + r.fan].T
    x, y = frame.px(r.path.back(z), y)
    return np.stack([x, y], 2)


def seen(points, frame):
    """The part of the lines *points* (lines, n, 2) that lies in the drawing, as single pieces (m, 2, 2): broken lines and huge zooms stay quick."""
    if len(points) == 0:
        return np.empty((0, 2, 2))
    a, b = points[:, :-1].reshape(-1, 2), points[:, 1:].reshape(-1, 2)
    fine = np.isfinite(a).all(1) & np.isfinite(b).all(1)
    a, b = a[fine], b[fine]
    d, t0, t1 = b - a, np.zeros(len(a)), np.ones(len(a))
    with np.errstate(all="ignore"):
        for axis, low, high in ((0, -20.0, frame.width + 20.0), (1, frame.y - 20.0, frame.y + frame.h + 20.0)):
            u, v = (low - a[:, axis]) / d[:, axis], (high - a[:, axis]) / d[:, axis]
            level, inside = d[:, axis] == 0, (a[:, axis] >= low) & (a[:, axis] <= high)
            t0 = np.maximum(t0, np.where(level, np.where(inside, 0.0, 2.0), np.minimum(u, v)))
            t1 = np.minimum(t1, np.where(level, 1.0, np.maximum(u, v)))
    keep = (t0 < t1) & (np.abs(d).sum(1) > 0)
    a, d, t0, t1 = a[keep], d[keep], t0[keep, None], t1[keep, None]
    return np.stack([a + t0 * d, a + t1 * d], 1)


def _distance(points, x, y):
    """Smallest distance of a pixel to each of the lines *points* (..., n, 2)."""
    a, b = points[..., :-1, :], points[..., 1:, :]
    d = b - a
    with np.errstate(all="ignore"):
        t = np.clip(((x - a[..., 0]) * d[..., 0] + (y - a[..., 1]) * d[..., 1]) / np.maximum((d * d).sum(-1), 1e-12), 0.0, 1.0)
        away = np.hypot(a[..., 0] + t * d[..., 0] - x, a[..., 1] + t * d[..., 1] - y)
    return np.nan_to_num(away, nan=1e9).min(-1)


def pick(model, x, y, size, reach=5.0):
    """See ``LensModel.pick``. A surface comes before a ray: rays are everywhere, and the ray beside the surface is easy to click."""
    r, frame, found = model.result, Frame(model, *size), []
    if not (frame.y - reach <= y <= frame.y + frame.h + reach and 0 <= x <= frame.width):
        return []
    for i in range(len(r.semi)):
        away = float(_distance(np.stack(frame.px(*profile(r, i)), 1), x, y))
        if away <= reach:
            found.append((0 if away <= 0.7 * reach else 2, away, ("surface", i)))
    if r.rays is not None:
        for f in range(len(r.fields)):
            for w in range(len(r.waves)):
                if f in model.hidden_fields or w in model.hidden_waves:
                    continue
                away = _distance(fans(r, frame, f, w), x, y)
                for k in np.nonzero(away <= reach)[0].tolist():
                    if model.lost or r.why[w, f, k] == 0:
                        found.append((1, float(away[k]) + (0.0 if w == r.primary else 0.01), ("ray", f, w, k)))
    found.sort(key=lambda e: e[:2])
    rays = [e for e in found if e[2][0] == "ray"][:4]            # a click after the other goes through a few, not through a hundred
    return [e[2] for e in found if e[2][0] == "surface" or e in rays]


def handles(model, frame):
    """Where the selected surface is taken: ``[(x, y, "move" or "bend"), ...]``."""
    s = model.selection
    if not s or s[0] != "surface":
        return []
    z, y = profile(model.result, s[1], 3)
    x, y = frame.px(z, y)
    out = [(float(x[1]), float(y[1]), "move")]
    if model.now["system"]["surfaces"][s[1]].get("f") is None:
        out += [(float(x[0]), float(y[0]), "bend"), (float(x[2]), float(y[2]), "bend")]
    return out


# --------------------------------------------------------------------------- #
# the section
# --------------------------------------------------------------------------- #
def nice(value):
    """The largest of 1, 2, 5, 10 ... that is not above *value*."""
    if not (value > 0 and math.isfinite(value)):
        return 1.0
    power = 10.0 ** math.floor(math.log10(value))
    return max(p * power for p in (1.0, 2.0, 5.0) if p * power <= value * (1 + 1e-9))


def groups(system):
    """Lenses: runs of surfaces with glass between them, as (first, last)."""
    out, start = [], None
    surf = system["surfaces"]
    for i, s in enumerate(surf):
        glass = i < len(surf) - 1 and not s["mirror"] and s.get("f") is None and s["n_value"] > 1.0005 and not surf[i + 1]["mirror"]
        if glass and start is None:
            start = i
        if not glass and start is not None:
            out.append((start, i))
            start = None
    return out


def section(model, width, height, theme="instrument", measure=None, draft=False):
    """The lens with its rays. *draft*: during a drag; thinner lines."""
    measure = measure or text_width
    r, c, frame, t = model.result, palette(theme), Frame(model, width, height), model.t
    surf, ops, thin = r.system["surfaces"], [], {}
    hidden = model.hidden
    chosen = model.selection[1] if model.selection and model.selection[0] == "surface" and "selection" not in hidden else None
    ops.append(("rect", 0, 0, width, height, c["ground"], None))
    ops.append(("clip", 0, frame.y, width, frame.h))
    left, right = frame.mm(0, 0)[0], frame.mm(width, 0)[0]
    x0, y0 = frame.px(left, 0.0)
    ops.append(("line", float(x0), float(y0), float(frame.px(right, 0.0)[0]), float(y0), c["axis"], 1, (10, 3, 2, 3)))
    rims = {}                                                    # surface -> half height of the lens to which it belongs
    for a, b in groups(r.system):
        edge = max(r.semi[a:b + 1]) * 1.04
        for i in range(a, b + 1):
            rims[i] = edge
        for i in range(a, b):
            (za, ya), (zb, yb) = _to_edge(r, i, edge), _to_edge(r, i + 1, edge)
            x, y = frame.px(np.concatenate([za, zb[::-1]]), np.concatenate([ya, yb[::-1]]))
            deep = min(1.0, max(0.0, (surf[i]["n_value"] - 1.4) / 0.6))
            ops.append(("poly", np.stack([x, y], 1), None, 0, None, c["glass"] + "%02x" % round(38 + 62 * deep), True))
    if model.changed and len(model.first.semi) == len(r.semi):   # what it was at the start
        for i in range(len(surf)):
            if model.first.z[i] != r.z[i] or model.start["system"]["surfaces"][i]["R"] != surf[i]["R"]:
                ops.append(("rays", seen(np.stack(frame.px(*profile(model.first, i)), 1)[None], frame), c["ghost"], 1, (2, 3)))
    ops += _rays(model, r, frame, theme, c, draft)
    for i, s in enumerate(surf):
        if i in rims:
            z, y = _to_edge(r, i, rims[i])
        else:
            z, y = profile(r, i)
        colour, line = c["accent"] if i == chosen else c["glass_line"], np.stack(frame.px(z, y), 1)
        if i == chosen or s["mirror"] or not draft:
            ops.append(("poly", line, colour, 2.4 if i == chosen or s["mirror"] else 1.3, None, None, False))
        else:
            thin.setdefault(len(line), []).append(line)          # thin lines in one go: half the time of the picture
        if s.get("f") is not None:                               # an ideal lens: a line with arrow heads
            for end, way in ((0, 1), (-1, -1)):
                x, y1 = (float(v[end]) for v in frame.px(z, y))
                d = way * (1 if s["f"] > 0 else -1) * -5
                ops += [("line", x, y1, x - 4, y1 + d, colour, 1.5, None), ("line", x, y1, x + 4, y1 + d, colour, 1.5, None)]
    ops += [("rays", np.array(lines), c["glass_line"], 1, None) for lines in thin.values()]
    ops += _stops(r, frame, c)
    for i in r.crossing:
        z, y = profile(r, i, 3)
        for end in (0, 2):
            x, yy = frame.px(z[end], y[end])
            ops.append(("marks", np.array([[float(x), float(yy)]]), "ring", 11, c["err"]))
    half = _image_half(r)
    for z, dash in ((r.image_z, (4, 3) if r.virtual or r.angular else None),) + (((-r.system["object_mm"], None),) if not r.far else ()):
        if z == r.image_z and (r.angular or r.distant):
            continue
        size = half if z == r.image_z else max(max(abs(f) for f in r.fields), 0.4 * max(r.semi))
        (x, ya), (_, yb) = frame.px(z, -size), frame.px(z, size)
        ops.append(("line", float(x), float(ya), float(x), float(yb), c["text"], 1.6, dash))
    for x, y, how in handles(model, frame) if "selection" not in hidden else ():
        ops.append(("marks", np.array([[x, y]]), "diamond" if how == "move" else "disc", 9, c["accent"]))
    ops.append(("end",))
    if frame.names:
        ops += _names(model, r, frame, c, measure, rims, chosen)[:1 if "names" in hidden else None]      # hidden: the ground stays, nothing moves
    if frame.rows:
        ops += _dimensions(r, frame, c, t, measure)[:1 if "dimensions" in hidden else None]
    return ops + _foot(model, r, frame, c, t, measure)[:1 if "scale" in hidden else None] if frame.foot else ops


def _to_edge(r, i, edge):
    """The surface inside its free diameter, and flat from there to the edge of the lens."""
    z, y = profile(r, i)
    if edge > r.semi[i] * (1 + 1e-9):
        z, y = np.concatenate([z[:1], z, z[-1:]]), np.concatenate([[-edge], y, [edge]])
    return z, y


def _rays(model, r, frame, theme, c, draft):
    if r.rays is None:
        return []
    ops, fields, waves = [], field_colours(len(r.fields), theme), wave_colours(r.waves, theme)
    count = r.fan * len(r.waves) * len(r.fields)
    width = 0 if draft else 0.5 if count > 200 else 0 if count > 120 else 1.2          # 0 and 0.5: one pixel of the screen; 0 a little more on a fine one
    marks = {}
    for f in reversed(range(len(r.fields))):
        for w in range(len(r.waves)):
            if f in model.hidden_fields or w in model.hidden_waves:
                continue
            points, lost = fans(r, frame, f, w), r.why[w, f] != 0
            colour = fields[f] if model.colour == "field" else waves[w]
            if draft and w != r.primary and model.colour == "field" and r.primary not in model.hidden_waves:
                # a drag must be quick: what lies on the line of the main wavelength (same colour, less than a pixel beside it) is not drawn twice
                beside = np.abs(points - fans(r, frame, f, r.primary)).max(axis=(1, 2)) >= 1.0
                other = beside | (r.why[w, f] != r.why[r.primary, f])
                points, lost, at = points[other], lost[other], r.at[w, f][other]
                rays = np.nonzero(other)[0]
            else:
                at, rays = r.at[w, f], np.arange(r.fan)
            if (~lost).any():
                ops.append(("rays", points[~lost] if frame.whole else seen(points[~lost], frame), colour, width, None))
            if lost.any() and model.lost:
                last = at[lost] + 2                      # points up to the loss
                part = points[lost][:, :int(last.max())]
                ops.append(("rays", part if frame.whole else seen(part, frame), colour, width, (5, 4)))
                for k in np.nonzero(lost)[0].tolist():
                    why, end = int(r.why[w, f, rays[k]]), points[k, -1]
                    marks.setdefault({tracing.CLIPPED: "stop", tracing.TOTAL: "total", tracing.MISSED: "ring"}.get(why, "cross"), []).append(end)
                    if why == tracing.TOTAL:                     # where the light goes instead
                        one = (w * len(r.fields) + f) * r.each + int(rays[k])
                        way = np.array([r.rays.stub[1, one] * (-1 if r.path.reverse else 1), -r.rays.stub[0, one] * frame.stretch])
                        way /= max(1e-9, float(np.hypot(*way)))
                        ops.append(("line", *map(float, end), *map(float, end + 26 * way), colour, 1.2, (2, 2)))
    for shape, points in marks.items():
        ops.append(("marks", np.array(points), shape, 7, c["err"] if shape != "total" else c["warn"]))
    s = model.selection
    if s and s[0] == "ray" and "selection" not in model.hidden:
        points = fans(r, frame, s[1], s[2])[s[3]]
        pieces = seen(points[None], frame)
        ops += [("rays", pieces, c["ground"], 6, None), ("rays", pieces, c["text"], 2.8, None)]
        ops.append(("marks", points[1:-1], "disc", 6, c["text"]))
    return ops


def _stops(r, frame, c):
    """The stop: two bars from its rim outwards. They stand on the surface that is the stop."""
    i = r.system["stop"]
    z, y = profile(r, i, 3)
    ops, longer = [], 0.35 * r.semi[i] + 6.0 / (frame.scale * frame.stretch)
    for end, way in ((0, -1.0), (2, 1.0)):
        (x, ya), (_, yb) = frame.px(z[end], y[end]), frame.px(z[end], y[end] + way * longer)
        ops += [("line", float(x), float(ya), float(x), float(yb), c["text"], 3, None), ("line", float(x) - 4, float(ya), float(x) + 4, float(ya), c["text"], 2, None)]
    return ops


def _apart(places, width):
    """Neighbours ``[place, width, wished place, number]`` push each other apart. A line shows what belongs to what."""
    places = sorted(([*p] for p in places), key=lambda p: p[2])
    if not places:
        return places
    gaps = [(p[1] + q[1]) / 2 for p, q in zip(places, places[1:])]
    up, down = [p[2] for p in places], [p[2] for p in places]
    for n, gap in enumerate(gaps):
        up[n + 1] = max(up[n + 1], up[n] + gap)
    for n in range(len(gaps) - 1, -1, -1):
        down[n] = min(down[n], down[n + 1] - gaps[n])
    at = [(u + d) / 2 for u, d in zip(up, down)]
    at[0] = max(at[0], places[0][1] / 2)
    for n, gap in enumerate(gaps):
        at[n + 1] = max(at[n + 1], at[n] + gap)
    at[-1] = min(at[-1], width - places[-1][1] / 2)
    for n in range(len(gaps) - 1, -1, -1):
        at[n] = min(at[n], at[n + 1] - gaps[n])
    for p, x in zip(places, at):
        p[0] = x
    return places


def _names(model, r, frame, c, measure, rims, chosen):
    """Numbers of the surfaces and names of the glasses above the lens. What has no room is left out, never the selected one; the table has all."""
    ops, surf, taken = [("rect", 0, 0, frame.width, frame.names, c["ground"], None)], r.system["surfaces"], []
    base, places = frame.names - 10, []
    for i in range(len(surf)):
        z, y = profile(r, i, 3, rims.get(i))
        x, w = float(frame.px(z[2], y[2])[0]), measure("S%d" % (i + 1), SMALL, i == chosen) + 5
        if 0 <= x <= frame.width:
            places.append([min(max(x, w / 2), frame.width - w / 2), w, x, i])
    for part in (1, 2, 4, 8, 16, 1000):                          # all of them, else every second, fourth ...: a number stays near its surface
        some = _apart([p for p in places if p[3] % part == part // 2 or p[3] in (chosen, r.system["stop"])], frame.width)
        if all(abs(p[0] - p[2]) <= 26 for p in some):
            break
    places = some
    for at, w, x, i in places:
        if any(abs(at - b) < (w + v) / 2 - 1.5 for b, v in taken):
            continue
        taken.append((at, w))
        colour = c["accent"] if i == chosen else c["muted"]
        ops.append(("text", at, base, "S%d" % (i + 1), colour, SMALL, "cb", i == chosen))
        top = float(frame.px(0.0, r.semi[i] if i not in rims else rims[i])[1])
        ops.append(("line", at, base + 1, x, frame.names + 1, c["axis"], 1, None))
        if top > frame.names + 6:                                # a thin line down to the rim
            ops.append(("line", x, frame.names, x, min(top - 3, frame.names + frame.h), c["grid"], 1, None))
    rows = [[] for _ in range(1 if frame.names < 45 else 2)]
    for i in range(len(surf) - 1):
        if i not in rims or i + 1 not in rims or surf[i]["n_value"] <= 1.0005:
            continue
        x = float(frame.px((r.z[i] + r.z[i + 1]) / 2, 0.0)[0])
        text = glass_name(surf[i]["n"])
        w = measure(text, SMALL, False) + 10
        for number, row in enumerate(rows):
            if x - w / 2 >= 0 and x + w / 2 <= frame.width and all(abs(x - a) >= (w + b) / 2 for a, b in row):
                row.append((x, w))
                ops.append(("text", x, 1 + 14 * (len(rows) - 1 - number), text, c["text"], SMALL, "ct", False))
                break
    return ops


def _arrow(ops, x0, x1, y, text, c, frame, measure, taken):
    """A dimension line with its text in the visible part; nothing when there is no room for the text."""
    a, b = max(4.0, min(x0, x1)), min(frame.width - 4.0, max(x0, x1))
    w = measure(text, SMALL, False)
    if b - a < 3 or a >= frame.width or b <= 0:
        return
    inside = b - a >= w + 26
    middle = (a + b) / 2 if inside else (b + 8 + w / 2 if b + 12 + w <= frame.width else a - 8 - w / 2)
    if middle - w / 2 < 2 or any(p < middle + w / 2 + 6 and q > middle - w / 2 - 6 for p, q in taken):
        return
    taken.append((min(a, middle - w / 2), max(b, middle + w / 2)))
    if inside:
        ops += [("line", a, y, middle - w / 2 - 5, y, c["muted"], 1, None), ("line", middle + w / 2 + 5, y, b, y, c["muted"], 1, None)]
    else:
        ops.append(("line", a, y, b, y, c["muted"], 1, None))
    for x, way in ((x0, 1 if x1 > x0 else -1), (x1, -1 if x1 > x0 else 1)):
        if 0 <= x <= frame.width:
            ops += [("line", x, y, x + 5 * way, y - 3, c["muted"], 1, None), ("line", x, y, x + 5 * way, y + 3, c["muted"], 1, None),
                    ("line", x, y - 6, x, y + 4, c["muted"], 1, None)]
    ops.append(("text", middle, y, text, c["text"], SMALL, "cm", False))


def _dimensions(r, frame, c, t, measure):
    top = frame.y + frame.h
    ops, p, last = [("rect", 0, top, frame.width, frame.height - top, c["ground"], None)], r.para, float(r.z[-1])

    def at(z):
        return float(frame.px(z, 0.0)[0])
    ops.append(("line", 0, top, frame.width, top, c["grid"], 1, None))
    lines = []
    if math.isfinite(p["efl"]) and abs(p["efl"]) < 1e6:
        rear = last + r.end * (p["bfl"] - p["efl"])
        lines.append((at(rear), at(last + r.end * p["bfl"]), "H′F′ = f′ = %s mm" % show(p["efl"], 3)))
        lines.append((at(last), at(last + r.end * p["bfl"]), "S%d–F′ = %s mm" % (len(r.z), show(p["bfl"], 3))))
    if not r.angular and not r.distant:
        lines.append((at(0.0), at(r.image_z), "S1–%s = %s mm" % (t("Image"), show(r.image_z, 3))))
    for row, (a, b, text) in enumerate(lines[:frame.rows]):
        _arrow(ops, a, b, top + 13 + 17 * row, text, c, frame, measure, [])
    return ops


def _foot(model, r, frame, c, t, measure):
    """Scale bar, whether both directions have the same scale, where object and image are, how many rays are lost."""
    y = frame.height - 9
    ops = [("rect", 0, frame.height - 18, frame.width, 18, c["ground"], None)]
    bar = nice(max(40.0, min(110.0, 0.16 * frame.width)) / frame.scale)
    x = 8 + bar * frame.scale
    for a in (8.0, x):
        ops.append(("line", a, y - 4, a, y + 4, c["text"], 1.5, None))
    ops.append(("line", 8, y, x, y, c["text"], 1.5, None))
    stretched = frame.stretch != 1.0
    pieces = [("%s mm" % show(bar), c["text"], False),
              (t("HEIGHT × %s: scales are NOT equal") % show(frame.stretch, 2), c["warn"], True) if stretched else (t("equal scales"), c["muted"], False)]
    if model.side == "image":
        pieces.append((t("rays from the image side"), c["text"], False))
    total = len(r.fields) * len(r.waves) * len(r.q)
    if r.trouble:
        end = (r.trouble, c["err"])
    elif r.lost:
        end = (t("%s of %s rays are lost") % (r.lost, total), c["warn"])
    else:
        end = (t("all %s rays reach the image") % total, c["muted"])
    if r.crossing and not r.trouble:
        end = (t("surfaces cross at the rim of %s") % "S%d" % (r.crossing[0] + 1), c["err"])
    pieces.append((t("object at infinity") if r.far else t("object at %s mm") % show(r.system["object_mm"], 2), c["muted"], False))
    if r.distant:                                                # its plane is not in the drawing
        pieces.append(("%s %s mm" % (t("Image distance"), show(r.image_mm, 2)), c["muted"], False))
    if r.virtual or r.angular:
        pieces.append((t("virtual image") if r.virtual else t("image at infinity"), c["muted"], False))
    x += 6
    room = frame.width - 8
    w = measure(end[0], SMALL, False)
    if x + sum(measure(p[0], SMALL, p[2]) + 14 for p in pieces[:2]) + w <= room:      # what is wrong goes to the right, if there is room for it
        ops.append(("text", room, y, end[0], end[1], SMALL, "rm", False))
        room -= w + 14
    elif r.trouble or r.lost or r.crossing:                      # more important than the distance of the object
        pieces.insert(1 if not stretched else 2, (end[0], end[1], False))
    for text, colour, bold in pieces:
        w = measure(text, SMALL, bold)
        if x + w > room:
            text = elide(text, room - x, measure, SMALL) if room - x > 60 else ""
        if text:
            ops.append(("text", x, y, text, colour, SMALL, "lm", bold))
        x += w + 14
        if x > room:
            break
    return ops


def elide(text, room, measure, size):
    """*text*, cut at its end so that it fits."""
    if measure(text, size, False) <= room:
        return text
    whole = text
    while text and measure(text + "…", size, False) > room:
        text = text[:-1]
    return Cut(text + "…", whole) if text else ""


# --------------------------------------------------------------------------- #
# spots, curves, head line
# --------------------------------------------------------------------------- #
def _cells(count, width, height, top, want):
    """Columns and rows so that the cells are as near to *want* (width / height) as possible."""
    best = min(range(1, count + 1), key=lambda n: abs(math.log((width / n) / max(1.0, (height - top) / math.ceil(count / n)) / want))
               + 1.0 * (n * math.ceil(count / n) - count) / count)
    rows = math.ceil(count / best)
    w, h = width / best, max(1.0, (height - top) / rows)
    return [((i % best) * w, top + (i // best) * h, w, h) for i in range(count)]


def _legend(model, r, theme, c, x, y, room, measure):
    """The wavelengths with their colours and signs."""
    ops, colours = [], wave_colours(r.waves, theme)
    for w, wave in enumerate(r.waves):
        text = "%s µm" % show(wave, 4)
        need = measure(text, SMALL, False) + 18
        if x + need > room:
            break
        ops.append(("marks", np.array([[x + 4.0, y]]), SHAPES[w % 5], 6, colours[w] if w not in model.hidden_waves else c["off"]))
        ops.append(("text", x + 11, y, text, c["muted"], SMALL, "lm", False))
        x += need
    return ops


def _size_text(value, angular):
    return "%s %s" % (show(value if angular else value * 1000.0, 2), "′" if angular else "µm")


def _title(ops, r, model, f, x, y, w, c, theme, measure):
    ops.append(("rect", x + 6, y + 4, 9, 9, field_colours(len(r.fields), theme)[f], None))
    ops.append(("text", x + 19, y + 9, model.field_name(f), c["text"], SMALL, "lm", True))
    return x + 23 + measure(model.field_name(f), SMALL, True)


def spots(model, width, height, theme="instrument", measure=None):
    """The spots of all fields at one scale, with their RMS radius."""
    measure = measure or text_width
    r, c, t = model.result, palette(theme), model.t
    ops = [("rect", 0, 0, width, height, c["ground"], None)]
    if r.rays is None:
        return ops + _wrapped(r.trouble, 10, 10, width - 20, c["err"], measure)
    angular, old = math.isinf(r.goal), model.first
    top = 18
    ops += _legend(model, r, theme, c, 8, 9, width - 90, measure)
    big = 0.0
    for f in range(len(r.fields)):
        some = np.hypot(r.spot_x[:, f], r.spot_y[:, f])
        big = max(big, float(np.nanmax(some, initial=0.0)))
    cells = _cells(len(r.fields), width, height, top, 0.95)
    side = min(cells[0][2] - 12, cells[0][3] - 34)
    scale = 0.47 * max(8.0, side) / max(big, 1e-9)
    colours = wave_colours(r.waves, theme)
    bar = nice(0.45 * max(8.0, side) / scale)
    text = _size_text(bar, angular)
    w = measure(text, SMALL, False)
    ops += [("text", width - 8, 9, text, c["text"], SMALL, "rm", False), ("line", width - 14 - w - bar * scale, 9, width - 14 - w, 9, c["text"], 1.5, None)]
    for a in (width - 14 - w - bar * scale, width - 14 - w):
        ops.append(("line", a, 6, a, 12, c["text"], 1.5, None))
    for f, (x, y, cw, ch) in enumerate(cells):
        ops.append(("rect", x + 2, y + 1, cw - 4, ch - 3, None, c["grid"]))
        _title(ops, r, model, f, x, y, cw, c, theme, measure)
        rms = r.rms[f]
        text = t("no ray arrives") if math.isnan(rms) else "RMS " + _size_text(rms, angular)
        if not math.isnan(rms) and model.changed and len(old.rms) == len(r.rms) and math.isinf(old.goal) == angular and not math.isnan(old.rms[f]):
            longer = "%s (%s %s)" % (text, t("start"), show(old.rms[f] if angular else old.rms[f] * 1000.0, 2))
            text = longer if measure(longer, SMALL, False) <= cw - 12 else text
        ops.append(("text", x + cw / 2, y + ch - 10, elide(text, cw - 8, measure, SMALL), c["muted"], SMALL, "cm", False))
        cx, cy = x + cw / 2, y + 16 + (ch - 34) / 2
        ops.append(("clip", x + 3, y + 15, cw - 6, max(1.0, ch - 32)))
        ops += [("line", cx - 5, cy, cx + 5, cy, c["axis"], 1, None), ("line", cx, cy - 5, cx, cy + 5, c["axis"], 1, None)]
        if f not in model.hidden_fields:
            for k in range(len(r.waves)):
                fine = np.isfinite(r.spot_x[k, f])
                if k not in model.hidden_waves and fine.any():
                    points = np.stack([cx + r.spot_x[k, f][fine] * scale, cy - r.spot_y[k, f][fine] * scale], 1)
                    ops.append(("marks", points, SHAPES[k % 5], 3.2, colours[k]))
        ops.append(("end",))
    return ops


def curves(model, width, height, theme="instrument", measure=None):
    """Transverse aberration over the stop, all fields at one scale: tangential as a line, sagittal broken; grey: the start."""
    measure = measure or text_width
    r, c, t = model.result, palette(theme), model.t
    ops = [("rect", 0, 0, width, height, c["ground"], None)]
    if r.rays is None:
        return ops + _wrapped(r.trouble, 10, 10, width - 20, c["err"], measure)
    angular, x = math.isinf(r.goal), 8.0
    for words, dash in ((t("tangential"), None), (t("sagittal"), (4, 3))) + (((t("start"), "old"),) if model.changed else ()):
        need = measure(words, SMALL, False) + 34
        if x + need > width - 4:
            break
        ops.append(("line", x, 9, x + 18, 9, c["ghost"] if dash == "old" else c["text"], 2.2 if dash == "old" else 1.4, None if dash == "old" else dash))
        ops.append(("text", x + 22, 9, words, c["muted"], SMALL, "lm", False))
        x += need
    ops += _legend(model, r, theme, c, x + 6, 9, width - 4, measure)
    big = max(float(np.nanmax(np.abs(r.dev_y), initial=0.0)), float(np.nanmax(np.abs(r.dev_x), initial=0.0)), 1e-9)
    step = next(p * 10.0 ** e for e in range(-12, 12) for p in (1, 2, 5) if p * 10.0 ** e >= big)
    colours, old = wave_colours(r.waves, theme), model.first
    same = model.changed and old.rays is not None and len(old.fields) == len(r.fields) and math.isinf(old.goal) == angular
    for f, (x, y, w, h) in enumerate(_cells(len(r.fields), width, height, 18, 1.15)):
        ops.append(("rect", x + 2, y + 1, w - 4, h - 3, None, c["grid"]))
        after = _title(ops, r, model, f, x, y, w, c, theme, measure)
        text = "± " + _size_text(step, angular)
        if after + 6 + measure(text, SMALL, False) <= x + w - 7:
            ops.append(("text", x + w - 7, y + 9, text, c["muted"], SMALL, "rm", False))
        a, b, cy, half = x + 8, x + w - 8, y + 17 + (h - 23) / 2, max(2.0, (h - 25) / 2)
        ops += [("line", a, cy, b, cy, c["axis"], 1, None), ("line", (a + b) / 2, cy - half, (a + b) / 2, cy + half, c["axis"], 1, None)]
        if f in model.hidden_fields:
            continue
        ops.append(("clip", a - 1, cy - half - 1, b - a + 2, 2 * half + 2))

        def line(q, v, colour, wide, dash):
            for run in _runs(v):
                points = np.stack([(a + b) / 2 + q[run] * (b - a) / 2, cy - v[run] / step * half], 1)
                ops.append(("poly", points, colour, wide, dash, None, False))
        if same:
            line(old.q, old.dev_y[old.primary, f], c["ghost"], 2.2, None)
        for k in range(len(r.waves)):
            if k not in model.hidden_waves:
                line(r.qx, r.dev_x[k, f], colours[k], 1.3, (4, 3))
                line(r.q, r.dev_y[k, f], colours[k], 1.5, None)
        ops.append(("end",))
    return ops


def _runs(values):
    """Slices of the finite parts with at least two points."""
    fine, out, start = np.isfinite(values), [], None
    for i, good in enumerate([*fine.tolist(), False]):
        if good and start is None:
            start = i
        if not good and start is not None:
            if i - start > 1:
                out.append(slice(start, i))
            start = None
    return out


def _wrapped(text, x, y, room, colour, measure, size=TEXT):
    lines, line = [], ""
    for word in text.split():
        longer = (line + " " + word).strip()
        if line and measure(longer, size, False) > room:
            lines.append(line)
            line = word
        else:
            line = longer
    return [("text", x, y + 16 * i, elide(one, room, measure, size), colour, size, "lt", False) for i, one in enumerate([*lines, line])]


def head(model, width, theme="instrument", measure=None, left=8):
    """Two lines above everything: focal length and F-number; fields and wavelengths. Returns ``(shapes, places)``; a place is
    ``(x, y, w, h, "field" or "wavelength", number from 1)``: a click there shows or hides it."""
    measure = measure or text_width
    r, c, t = model.result, palette(theme), model.t
    a, b = model.numbers(), model.numbers(model.first)
    ops, places, x = [("rect", 0, 0, width, HEAD, c["chrome"], None), ("line", 0, HEAD - 0.5, width, HEAD - 0.5, c["line"], 1, None)], [], left
    parts = []
    for text, key in (("f′ %s mm", "focal_length"), ("F/%s", "f_number")):
        if a[key] is not None:
            now, before = show(a[key], 2), show(b[key], 2)
            text = (text % now) if now != "∞" else text.replace(" mm", "") % now
            parts.append((text + (" (%s)" % before if now != before else ""), c["text"], True))
    if model.changed:
        parts.append(("● " + t("changed"), c["warn"], False))
    if model.name:
        parts.append((model.name, c["muted"], False))
    for text, colour, bold in parts:
        w = measure(text, TEXT, bold)
        if x + w > width - 6:
            text = elide(text, width - 6 - x, measure, TEXT) if width - 6 - x > 50 else ""
        if text:
            ops.append(("text", x, 11, text, colour, TEXT, "lm", bold))
        x += w + 14
        if x > width - 20:
            break
    x, colours = left, field_colours(len(r.fields), theme)
    for kind, count in (("field", len(r.fields)), ("wavelength", len(r.waves))):
        tints = colours if kind == "field" else wave_colours(r.waves, theme)
        hidden = model.hidden_fields if kind == "field" else model.hidden_waves
        for i in range(count):
            text = model.field_name(i) if kind == "field" else "%s%s" % (show(r.waves[i], 3), " µm" if i == count - 1 else "")
            w = measure(text, SMALL, False)
            if x + w + 14 > width - 4:
                ops.append(("text", x, 28, "…", c["muted"], SMALL, "lm", False))
                return ops, places
            off = i in hidden
            if kind == "field":
                ops.append(("rect", x, 24, 9, 9, None if off else tints[i], tints[i]))
            else:
                ops.append(("marks", np.array([[x + 4.0, 28.5]]), SHAPES[i % 5], 7, c["off"] if off else tints[i]))
            ops.append(("text", x + 13, 28.5, text, c["off"] if off else c["text"], SMALL, "lm", False))
            places.append((x - 3, 19, w + 20, 19, kind, i + 1))
            x += w + 24
        x += 6
    return ops, places


HEAD = 40


# --------------------------------------------------------------------------- #
# the whole report, for files
# --------------------------------------------------------------------------- #
def shifted(ops, dx, dy):
    """The shapes at another place."""
    out = []
    for o in ops:
        kind = o[0]
        if kind in ("line",):
            out.append((kind, o[1] + dx, o[2] + dy, o[3] + dx, o[4] + dy, *o[5:]))
        elif kind in ("text", "rect", "clip"):
            out.append((kind, o[1] + dx, o[2] + dy, *o[3:]))
        elif kind in ("poly", "rays", "marks"):
            out.append((kind, o[1] + np.array([dx, dy], float), *o[2:]))
        else:
            out.append(o)
    return out


def grid(head_row, rows, wide, x, y, width, height, c, measure, first=0.24):
    """A table as shapes. What does not fit below is counted in the last line."""
    count = len(head_row)
    widths = [width * first] + [width * (1 - first) / (count - 1)] * (count - 1)
    ops, line = [], 17
    room = max(1, int((height - line) // line))
    if len(rows) > room:
        rows, more = rows[:room - 1], len(rows) - room + 1
    else:
        more = 0

    def put(cells, y, colour, bold, second=False):
        left = x
        for i, cell in enumerate(cells):
            w = sum(widths[1:]) if second and i == 1 else widths[i]
            text, tint = (cell[0], c["warn"] if cell[1] else colour) if isinstance(cell, tuple) else (cell, colour)
            ops.append(("text", left + (4 if i == 0 or second else w - 4), y + 8.5, elide(text, w - 8, measure, SMALL), tint, SMALL, "lm" if i == 0 or second else "rm", bold))
            left += w
            if second and i == 1:
                break
    ops.append(("rect", x, y, width, line, c["bg1"], None))
    put(head_row, y, c["title"], True)
    for number, row in enumerate(rows):
        top = y + line * (number + 1)
        marked = isinstance(row[0], str) and row[0].startswith("§")
        if marked:
            ops.append(("rect", x, top, width, line, c["bg1"], None))
            row = [row[0][1:], *row[1:]]
        put(row, top, c["title"] if marked else c["text"], marked, number in wide)
    if more:
        ops.append(("text", x + 4, y + line * room + 8.5, "+ %d …" % more, c["muted"], SMALL, "lm", False))
    return ops


def report(model, width=1280, height=800, theme="panel", measure=None):
    """Head line, section, spots, curves, table and values on one sheet."""
    if not (320 <= width <= 8000 and 240 <= height <= 8000):
        raise ValueError("a picture is 320 to 8000 pixels wide and 240 to 8000 high, not %s x %s" % (width, height))
    measure = measure or text_width
    c = palette(theme)
    side = 0 if width < 700 else min(460, round(0.34 * width))
    below = 0 if height < 420 else round(0.32 * (height - HEAD))
    w, h = width - side, height - HEAD - below
    ops = [("rect", 0, 0, width, height, c["ground"], None), *head(model, width, theme, measure)[0]]
    ops += shifted(section(model, w, h, theme, measure), 0, HEAD)
    if below:
        half = w // 2
        ops += shifted(spots(model, half, below - 2, theme, measure), 0, HEAD + h + 2)
        ops += shifted(curves(model, w - half, below - 2, theme, measure), half, HEAD + h + 2)
        ops.append(("line", 0, HEAD + h, w, HEAD + h, c["line"], 1, None))
    if side:
        top, rows = model.surface_table()
        table = min((height - HEAD) * 0.62, 17 * (len(rows) + 1) + 4)
        values = model.values()
        ops += [("line", w, HEAD, w, height, c["line"], 1, None)]
        ops += grid(top, rows, (), w + 4, HEAD + 4, side - 8, table, c, measure, 0.2)
        y = HEAD + 10 + table
        ops.append(("text", w + 8, y + 9, elide(values["title"], side - 16, measure, TEXT), c["text"], TEXT, "lm", True))
        ops += grid(values["head"], values["rows"], values["wide"], w + 4, y + 20, side - 8, height - y - 22, c, measure, 0.36 if len(values["head"]) == 3 else 0.26)
    return ops


# --------------------------------------------------------------------------- #
# shapes -> SVG, PNG
# --------------------------------------------------------------------------- #
def mark(shape, x, y, size):
    """The lines ``[(points, filled), ...]`` of a small sign."""
    s = size / 2.0
    if shape in ("dot", "disc", "ring"):
        return [([(x + s * math.cos(a), y + s * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 13)], shape != "ring")]
    if shape == "cross":
        return [([(x - s, y - s), (x + s, y + s)], False), ([(x - s, y + s), (x + s, y - s)], False)]
    if shape == "plus":
        return [([(x - s, y), (x + s, y)], False), ([(x, y - s), (x, y + s)], False)]
    if shape == "box":
        return [([(x - s, y - s), (x + s, y - s), (x + s, y + s), (x - s, y + s), (x - s, y - s)], False)]
    if shape == "diamond":
        return [([(x - s, y), (x, y - s), (x + s, y), (x, y + s), (x - s, y)], True)]
    if shape == "stop":                                          # cut off: a short upright bar with a foot
        return [([(x, y - s), (x, y + s)], False), ([(x - s, y), (x + s, y)], False), ([(x - s * .7, y - s * .7), (x + s * .7, y + s * .7)], False)]
    return [([(x - s, y + s), (x, y - s), (x + s, y + s)], False)]                      # "total": a chevron


def svg(ops, width, height, title="lens"):
    """The shapes as an SVG file; text stays text."""
    from html import escape
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="Segoe UI, Noto Sans, Yu Gothic UI, '
           'Noto Sans CJK JP, sans-serif">' % (width, height, width, height), "<title>%s</title>" % escape(title)]
    clips = 0

    def paint(name, colour):
        if colour is None:
            return '%s="none"' % name
        if len(colour) == 9:
            return '%s="%s" %s-opacity="%.3f"' % (name, colour[:7], name, int(colour[7:], 16) / 255)
        return '%s="%s"' % (name, colour)

    def stroke(colour, wide, dash):
        return "%s stroke-width=\"%g\"%s" % (paint("stroke", colour), max(wide, 0.7), ' stroke-dasharray="%s"' % " ".join("%g" % d for d in dash) if dash else "")

    def path(points):
        return "M" + "L".join("%.2f %.2f" % (x, y) for x, y in np.clip(np.nan_to_num(np.asarray(points, float)), -1e6, 1e6).tolist())
    for o in ops:
        kind = o[0]
        if kind == "line":
            out.append('<path d="%s" fill="none" %s/>' % (path([o[1:3], o[3:5]]), stroke(*o[5:8])))
        elif kind == "poly":
            out.append('<path d="%s%s" %s %s/>' % (path(o[1]), "Z" if o[6] else "", paint("fill", o[5]), stroke(*o[2:5]) if o[2] else 'stroke="none"'))
        elif kind == "rays":
            out.append('<path d="%s" fill="none" %s/>' % ("".join(path(p) for p in o[1]), stroke(o[2], o[3], o[4])))
        elif kind == "marks":
            lines = [(path(p), full) for x, y in np.asarray(o[1]).tolist() for p, full in mark(o[2], x, y, o[3])]
            full, empty = "".join(p for p, f in lines if f), "".join(p for p, f in lines if not f)
            if full:
                out.append('<path d="%s" %s/>' % (full, paint("fill", o[4])))
            if empty:
                out.append('<path d="%s" fill="none" %s/>' % (empty, stroke(o[4], 1.2, None)))
        elif kind == "rect":
            out.append('<rect x="%g" y="%g" width="%g" height="%g" %s %s/>' % (*o[1:3], max(0, o[3]), max(0, o[4]), paint("fill", o[5]), paint("stroke", o[6])))
        elif kind == "text":
            _, x, y, text, colour, size, align, bold = o
            down = {"t": 0.8, "m": 0.35, "b": -0.2}[align[1]] * size
            out.append('<text x="%.2f" y="%.2f" font-size="%g" text-anchor="%s"%s %s>%s</text>' % (
                x, y + down, size, {"l": "start", "c": "middle", "r": "end"}[align[0]], ' font-weight="600"' if bold else "", paint("fill", colour), escape(text)))
        elif kind == "clip":
            clips += 1
            out.append('<clipPath id="c%d"><rect x="%g" y="%g" width="%g" height="%g"/></clipPath><g clip-path="url(#c%d)">' % (clips, *o[1:5], clips))
        elif kind == "end":
            out.append("</g>")
    return "\n".join(out) + "\n</svg>\n"


_FONTS = ("YuGothM.ttc", "meiryo.ttc", "msyh.ttc", "malgun.ttf", "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc",
          "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc", "NotoSansCJK-Regular.ttc",
          "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc")
_LATIN = ("segoeui.ttf", "/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
          "DejaVuSans.ttf")


@functools.lru_cache(maxsize=64)
def _font(size, wide=False):
    from PIL import ImageFont
    for name in _FONTS if wide else _LATIN:
        try:
            return ImageFont.truetype(name, size)
        except (OSError, ValueError):
            continue
    return ImageFont.load_default(size) if not wide else _font(size)


_SIGNS = ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf", "seguisym.ttf", "/System/Library/Fonts/Apple Symbols.ttf")


@functools.lru_cache(maxsize=4096)
def _knows(font, sign):
    """Does the font have this character? What it lacks looks like a character that no font has."""
    return font.getmask(sign, mode="1").getbbox() is None or bytes(font.getmask(sign)) != bytes(font.getmask("\uffff"))


@functools.lru_cache(maxsize=4096)
def _font_for(text, size):
    """The first font that has every character of the text."""
    from PIL import ImageFont
    asian = any(ord(ch) >= 0x2E80 for ch in text)
    first = _font(size, asian)
    if text.isascii() or all(_knows(first, ch) for ch in set(text)):
        return first
    for name in (*_SIGNS, *_FONTS):
        try:
            font = ImageFont.truetype(name, size)
        except (OSError, ValueError):
            continue
        if all(_knows(font, ch) for ch in set(text)):
            return font
    return first


@functools.lru_cache(maxsize=4096)
def text_width(text, size, bold=False):
    """The width of a text in pixels without Qt."""
    return _font_for(text, size * 4).getlength(text) / 4.0 + (0.03 * size * len(text) if bold else 0.0)


def png(ops, width, height, scale=2):
    """The shapes as the bytes of a PNG with *scale* pixels per unit; drawn twice as large and made smaller, because Pillow draws hard edges."""
    from PIL import Image, ImageDraw
    if width * height * scale * scale > 60_000_000:
        raise ValueError("a picture of %d x %d at %g pixels per unit is larger than 60 million pixels" % (width, height, scale))
    k = scale * 2
    whole = Image.new("RGB", (round(width * k), round(height * k)), "white")
    layers = [(whole, 0, 0)]

    def dashed(d, points, colour, wide, dash):
        points = np.asarray(points, float)
        points = points[np.isfinite(points).all(1)]
        points = np.clip(points, -1e5, 1e5)
        if len(points) < 2:
            return
        if not dash:
            d.line([tuple(p) for p in points.tolist()], fill=colour, width=wide, joint="curve")
            return
        pattern, at, left, on = [v * k for v in dash], 0, dash[0] * k, True
        limit = max(whole.size) * 1.5
        for (x0, y0), (x1, y1) in zip(points[:-1].tolist(), points[1:].tolist()):
            length = math.hypot(x1 - x0, y1 - y0)
            if length > 4 * limit:                               # far outside of the picture: no use in dashes
                continue
            done = 0.0
            while done < length:
                step = min(left, length - done)
                next_done = done + step
                # 全位相の停滞を拒否する / A zero remainder can still switch to an advancing phase.
                if next_done == done and done + max(pattern) == done:
                    raise ValueError("dash pattern cannot advance along the path")
                if on:
                    a, b = done / length, next_done / length
                    d.line([(x0 + (x1 - x0) * a, y0 + (y1 - y0) * a), (x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)], fill=colour, width=wide)
                done, left = next_done, left - step
                if left <= 1e-9:
                    at = (at + 1) % len(pattern)
                    left, on = pattern[at], at % 2 == 0
    for o in ops:
        image, ox, oy = layers[-1]
        kind, d, off = o[0], ImageDraw.Draw(image, "RGBA" if o[0] in ("poly", "rect") else None), np.array([ox, oy], float)
        if kind == "line":
            dashed(d, np.array([o[1:3], o[3:5]], float) * k - off, o[5], max(1, round(o[6] * k)), o[7])
        elif kind == "poly":
            points = np.clip(np.nan_to_num(np.asarray(o[1], float)) * k - off, -1e5, 1e5)
            if o[5]:
                d.polygon([tuple(p) for p in points.tolist()], fill=o[5])
            if o[2]:
                dashed(d, points, o[2], max(1, round(o[3] * k)), o[4])
        elif kind == "rays":
            for p in o[1]:
                dashed(d, p * k - off, o[2], max(1, round(max(o[3], 0.7) * k)), o[4])
        elif kind == "marks":
            for x, y in np.asarray(o[1], float).tolist():
                if not (math.isfinite(x) and abs(x) < 1e5 and abs(y) < 1e5):
                    continue
                for points, full in mark(o[2], x, y, o[3]):
                    points = [(a * k - ox, b * k - oy) for a, b in points]
                    d.polygon(points, fill=o[4]) if full else d.line(points, fill=o[4], width=round(1.2 * k))
        elif kind == "rect" and o[3] > 0 and o[4] > 0:
            x, y = o[1] * k - ox, o[2] * k - oy
            d.rectangle([x, y, x + o[3] * k, y + o[4] * k], fill=o[5], outline=o[6], width=round(k))
        elif kind == "text" and o[3]:
            _, x, y, text, colour, size, align, bold = o
            font = _font_for(text, round(size * k))
            x = x * k - ox - {"l": 0.0, "c": 0.5, "r": 1.0}[align[0]] * font.getlength(text)
            y = y * k - oy + {"t": 0.85, "m": 0.36, "b": -0.2}[align[1]] * size * k
            d.text((x, y), text, fill=colour, font=font, anchor="ls", stroke_width=round(0.018 * size * k) if bold else 0)
        elif kind == "clip":
            x, y, w, h = round(o[1] * k), round(o[2] * k), max(1, round(o[3] * k)), max(1, round(o[4] * k))
            layers.append((image.crop((x - ox, y - oy, x - ox + w, y - oy + h)), x, y))
        elif kind == "end":
            part, x, y = layers.pop()
            image, ox, oy = layers[-1]
            image.paste(part, (x - ox, y - oy))
    whole = whole.resize((round(width * scale), round(height * scale)), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    whole.save(out, "PNG", optimize=False)
    return out.getvalue()


def fonts_found():
    """For the notes and the tests: does this computer have a font for Japanese, Chinese and Korean?"""
    return os.path.basename(str(getattr(_font(12, True), "path", "") or "")) in {os.path.basename(f) for f in _FONTS}


# --------------------------------------------------------------------------- #
# shapes -> the drawing type of the package
# --------------------------------------------------------------------------- #
def _part(points, box):
    """The pieces of a polyline inside *box* (x0, y0, x1, y1), or the finite ones when there is no box."""
    pieces, piece = [], []
    for (ax, ay), (bx, by) in zip(points[:-1], points[1:]):
        t0, t1 = 0.0, 1.0
        if not all(map(math.isfinite, (ax, ay, bx, by))):
            t1 = -1.0
        elif box is not None:
            for d, low, high in ((bx - ax, box[0] - ax, box[2] - ax), (by - ay, box[1] - ay, box[3] - ay)):
                if d == 0:
                    t1 = t1 if low <= 0 <= high else -1.0
                else:
                    a, b = sorted((low / d, high / d))
                    t0, t1 = max(t0, a), min(t1, b)
        if t1 <= t0:
            pieces, piece = pieces + [piece], []
            continue
        start, stop = [ax + (bx - ax) * t0, ay + (by - ay) * t0], [ax + (bx - ax) * t1, ay + (by - ay) * t1]
        if not piece or t0 > 0.0:
            pieces, piece = pieces + [piece], [start]
        piece.append(stop)
    return [p for p in [*pieces, piece] if len(p) > 1]


def _inside(points, box):
    """The part of a closed outline inside *box*."""
    for axis, limit, sign in ((0, box[0], 1), (0, box[2], -1), (1, box[1], 1), (1, box[3], -1)) if box is not None else ():
        out = []
        for a, b in zip([points[-1], *points[:-1]], points):
            u, v = sign * (a[axis] - limit), sign * (b[axis] - limit)
            if u * v < 0:
                out.append([a[0] + (b[0] - a[0]) * u / (u - v), a[1] + (b[1] - a[1]) * u / (u - v)])
            if v >= 0:
                out.append(b)
        points = out
        if not points:
            break
    return points


def to_drawing(ops, width, height, title="lens", ground="#ffffff"):
    """The shapes as ``fullseye_diagram_format.Drawing``: to be kept as JSON or shown in a window for drawings. What is cut off here is cut
    off there, too; every shape has a name ("ray 3", "outline 2")."""
    from fullseye_diagram_format import Drawing, Line, Shape, Text
    elements, count, boxes = [Shape("ground", 0, 0, width, height, fill=ground, stroke="none", width=0, role="plain")], {}, [None]

    def name(kind):
        count[kind] = count.get(kind, 0) + 1
        return "%s %d" % (kind, count[kind])

    def ink(colour):
        return ("none", 1.0) if colour is None else (colour[:7], int(colour[7:], 16) / 255 if len(colour) == 9 else 1.0)

    def line(kind, points, colour, wide, dash):
        colour, alpha = ink(colour)
        for piece in _part(np.asarray(points, float).tolist(), boxes[-1]) if colour != "none" else ():
            elements.append(Line(name(kind), piece, stroke=colour, alpha=alpha, width=max(wide, 0.7), dash="solid" if not dash else "dot" if dash[0] <= 2 else "dash"))

    def area(kind, points, fill):
        fill, alpha = ink(fill)
        points = _inside(np.clip(np.nan_to_num(np.asarray(points, float)), -1e6, 1e6).tolist(), boxes[-1])
        if fill != "none" and len(points) > 2:
            elements.append(Shape(name(kind), form="polygon", points=points, fill=fill, alpha=alpha, stroke="none", width=0, role="plain"))
    for o in ops:
        kind = o[0]
        if kind == "line":
            line("line", [o[1:3], o[3:5]], *o[5:8])
        elif kind == "poly":
            points = np.asarray(o[1], float).tolist()
            if o[5]:
                area("area", points, o[5])
            if o[2]:
                line("outline", points + points[:1] if o[6] else points, o[2], o[3], o[4])
        elif kind == "rays":
            for p in o[1]:
                line("ray", p, o[2], o[3], o[4])
        elif kind == "marks":
            for x, y in np.asarray(o[1], float).tolist():
                for points, full in mark(o[2], x, y, o[3]) if math.isfinite(x) and math.isfinite(y) else ():
                    area("mark", points, o[4]) if full else line("mark", points, o[4], 1.2, None)
        elif kind == "rect" and o[3] > 0 and o[4] > 0:
            x, y, w, h = o[1:5]
            corners = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]
            area("box", corners, o[5])
            if o[6]:
                line("frame", corners + corners[:1], o[6], 1.0, None)
        elif kind == "text" and str(o[3]).strip():
            _, x, y, text, colour, size, align, bold = o
            if boxes[-1] is None or boxes[-1][0] <= x <= boxes[-1][2] and boxes[-1][1] <= y <= boxes[-1][3]:
                down = {"t": 0.45, "m": 0.0, "b": -0.55}[align[1]] * size
                elements.append(Text(name("text"), x, y + down, str(text), size, {"l": "start", "c": "middle", "r": "end"}[align[0]], bold=bool(bold),
                                     color=ink(colour)[0], role="plain"))
        elif kind == "clip":
            boxes.append((o[1], o[2], o[1] + max(0, o[3]), o[2] + max(0, o[4])))
        elif kind == "end":
            boxes.pop()
    return Drawing(kind="other", title=str(title)[:300], elements=elements)
