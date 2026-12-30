# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A drawing as a plain list of shapes, and the ways out of it: PNG (Pillow), SVG (text) and the screen (a QPainter handed in). No Qt.

Every chart is described once, so the window, the PNG and the SVG cannot differ. Coordinates are logical pixels from the top left corner.
"""
from __future__ import annotations

import base64
import io
import math
import os
import sys
from html import escape

import numpy as np


class Scene(list):
    """The shapes in drawing order. ``size`` is (width, height), ``ground`` the colour behind everything (``None`` = nothing)."""

    def __init__(self, width, height, ground=None):
        super().__init__()
        self.size, self.ground = (int(width), int(height)), ground

    def rect(self, x, y, w, h, fill=None, alpha=1.0, stroke=None, width=1.0):
        self.append(("rect", float(x), float(y), float(w), float(h), fill, alpha, stroke, width))

    def line(self, points, colour, width=1.0, alpha=1.0, dash=None):
        self.append(("line", np.asarray(points, np.float64).reshape(-1, 2), colour, width, alpha, dash))

    def area(self, points, fill, alpha=1.0):
        self.append(("area", np.asarray(points, np.float64).reshape(-1, 2), fill, alpha))

    def columns(self, x, width, upper, lower, fill):
        """Many upright bars of one *width* and one colour, for lines with more samples than pixels: arrays of left edges, upper and lower ends."""
        self.append(("columns", np.asarray(x, np.float64), float(width), np.asarray(upper, np.float64), np.asarray(lower, np.float64), fill))

    def dot(self, x, y, r, fill=None, stroke=None, width=1.5):
        self.append(("dot", float(x), float(y), float(r), fill, stroke, width))

    def text(self, x, y, text, colour, size, align="left", bold=False, turn=False):
        """*y* is the middle of the line. *turn*: upwards along a vertical axis."""
        self.append(("text", float(x), float(y), str(text), colour, float(size), align, bold, turn))

    def image(self, x, y, w, h, pixels, smooth=True):
        """*pixels*: uint8 (H, W, 4), RGBA."""
        self.append(("image", float(x), float(y), float(w), float(h), np.ascontiguousarray(pixels), smooth))

    def to_drawing(self, title=""):
        """The scene as the drawing type of the package (``fullseye_diagram_format.Drawing``): to be kept as JSON, shown in a window of its
        own, searched and marked. Every shape gets a name such as "line 3"; pictures in it become PNG."""
        from fullseye_diagram_format import Drawing, Line, Shape, Text
        elements, count = [], {}

        def name(kind):
            count[kind] = count.get(kind, 0) + 1
            return "%s %d" % (kind, count[kind])

        if self.ground:
            elements.append(Shape("ground", 0, 0, *self.size, fill=self.ground, stroke="none", width=0, role="plain"))
        for shape in self:
            kind = shape[0]
            if kind == "rect":
                _k, x, y, w, h, fill, alpha, stroke, thick = shape
                elements.append(Shape(name("box"), min(x, x + w), min(y, y + h), abs(w), abs(h), fill=fill or "none", alpha=float(alpha),
                                      stroke=stroke or "none", width=thick if stroke else 0, role="plain"))
            elif kind == "line" and len(shape[1]) > 1:
                _k, points, colour, thick, alpha, dash = shape
                elements.append(Line(name("line"), points.tolist(), stroke=colour, width=thick, alpha=float(alpha), role="plain",
                                     dash="solid" if not dash else "dot" if dash[0] <= 2 else "dash"))
            elif kind == "area" and len(shape[1]) > 2:
                elements.append(Shape(name("area"), form="polygon", points=shape[1].tolist(), fill=shape[2], alpha=float(shape[3]), stroke="none", width=0,
                                      role="plain"))
            elif kind == "columns":
                _k, xs, wide, upper, lower, fill = shape
                elements += [Shape(name("box"), x, y, wide, z - y, fill=fill, stroke="none", width=0, role="plain") for x, y, z in zip(xs.tolist(), upper.tolist(), lower.tolist())]
            elif kind == "dot":
                _k, x, y, r, fill, stroke, thick = shape
                elements.append(Shape(name("dot"), x - r, y - r, 2 * r, 2 * r, form="ellipse", fill=fill or "none", stroke=stroke or "none",
                                      width=thick if stroke else 0, role="plain"))
            elif kind == "image":
                from PIL import Image
                _k, x, y, w, h, pixels, _smooth = shape
                space = io.BytesIO()
                Image.fromarray(pixels).save(space, "PNG")
                elements.append(Shape(name("picture"), x, y, w, h, fill="none", stroke="none", width=0, role="plain",
                                      image=base64.b64encode(space.getvalue()).decode("ascii")))
            elif kind == "text" and shape[3].strip():
                _k, x, y, text, colour, size, align, bold, turn = shape
                elements.append(Text(name("text"), x, y, text, size, {"left": "start", "center": "middle", "right": "end"}[align], bold=bool(bold),
                                     turn=bool(turn), color=colour, role="plain"))
        return Drawing(kind="other", title=title, elements=elements)


# --------------------------------------------------------------------------- #
# ticks and numbers
# --------------------------------------------------------------------------- #
def axis_fraction(value, low, high):
    """軸上の比率 / Position on a finite axis, even when its span overflows."""
    low, high = float(low), float(high)
    span = high - low
    if math.isfinite(span):
        return (value - low) / span
    return (value * 0.5 - low * 0.5) / (high * 0.5 - low * 0.5)


def ticks(low, high, most, steps=(1, 2, 5), whole=False):
    """Round numbers between *low* and *high*, at most about *most* of them. *whole*: no step below 1."""
    low, high, most = float(low), float(high), max(1, int(most))
    if not (math.isfinite(low) and math.isfinite(high)) or high <= low:
        return [low] if math.isfinite(low) else []
    raw = high / most - low / most
    if raw <= 0 or not math.isfinite(raw):
        return [low]
    base = 10.0 ** math.floor(math.log10(raw)) if raw > 1e-300 else raw
    step = next((s * f * base for f in (1, 10, 100) for s in steps if s * f * base >= raw * (1 - 1e-9)), raw)
    if whole:
        step = max(1.0, step)
    first = math.ceil(low / step - 1e-9)
    count = min(200, int(math.floor(high / step + 1e-9) - first) + 1)
    return [0.0 if first + i == 0 else (first + i) * step for i in range(count)]


def angle_ticks(low, high, most):
    """Ticks for degrees: 1, 2, 5, 10, 15, 30, 45, 60, 90."""
    step = next((s for s in (1, 2, 5, 10, 15, 30, 45, 60, 90, 180) if (high - low) / s <= max(1, most)), 360)
    first = math.ceil(low / step - 1e-9)
    return [(first + i) * step for i in range(int(math.floor(high / step + 1e-9) - first) + 1)]


def log_ticks(high):
    """1, 10, 100 ... up to *high*."""
    return [10.0 ** i for i in range(int(math.floor(math.log10(max(1.0, high)) + 1e-9)) + 1)]


def tick_texts(values, compact=False, decimal="."):
    """One text per tick, with only the digits that tell them apart. *compact*: 20k, 1.5M."""
    if not values:
        return []
    top = max(abs(v) for v in values)
    if compact and top >= 10000:
        factor, unit = (1e9, "G") if top >= 1e10 else (1e6, "M") if top >= 1e6 else (1e3, "k")
        return ["0" if v == 0 else ("%g" % float("%.6g" % (v / factor))).replace(".", decimal) + unit for v in values]
    step = min((abs(b - a) for a, b in zip(values, values[1:])), default=top or 1.0)
    if not math.isfinite(step):
        step = top
    if top and (top >= 1e7 or top < 1e-4):
        need = math.floor(math.log10(top)) - math.floor(math.log10(step) + 1e-9) if step else 3
        digits = max(0, min(8, need))
        if len({"%.*e" % (digits, v) for v in values}) < len(set(values)):       # far from 0: as many digits as tell them apart
            digits = min(16, need)
        return ["0" if v == 0 else ("%.*e" % (digits, v)).replace("e+0", "e").replace("e-0", "e-").replace("e+", "e").replace(".", decimal)
                for v in values]
    digits = max(0, min(12, -math.floor(math.log10(step) + 1e-9))) if step else 3
    return [("%.*f" % (digits, v)).replace(".", decimal) for v in values]


# --------------------------------------------------------------------------- #
# Pillow
# --------------------------------------------------------------------------- #
_FONTS = {}
_FILES = {
    "latin": ("segoeui.ttf", "SFNS.ttf", "Helvetica.ttc", "NotoSans-Regular.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"),
    "ja": ("YuGothM.ttc", "YuGothR.ttc", "meiryo.ttc", "msgothic.ttc", "ヒラギノ角ゴシック W3.ttc", "NotoSansCJK-Regular.ttc", "NotoSansJP-Regular.otf"),
    "zh": ("msyh.ttc", "simsun.ttc", "PingFang.ttc", "NotoSansCJK-Regular.ttc", "NotoSansSC-Regular.otf", "wqy-zenhei.ttc"),
    "tw": ("msjh.ttc", "mingliu.ttc", "PingFang.ttc", "NotoSansCJK-Regular.ttc", "NotoSansTC-Regular.otf"),
    "ko": ("malgun.ttf", "gulim.ttc", "AppleSDGothicNeo.ttc", "NotoSansCJK-Regular.ttc", "NotoSansKR-Regular.otf", "NanumGothic.ttf"),
}
#: Which face of the collection NotoSansCJK-Regular.ttc has the forms of the language.
_FACE = {"ja": 0, "ko": 1, "zh": 2, "tw": 3}


def _font_folders():
    if os.name == "nt":
        return [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]
    if sys.platform == "darwin":
        return ["/System/Library/Fonts", "/System/Library/Fonts/Supplemental", "/Library/Fonts"]
    return ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.local/share/fonts")]


def _wide(text):
    return any(ord(c) >= 0x2E80 for c in text)


def font(size, lang="en", text=""):
    """A Pillow font that has the letters of *text*; the one inside Pillow when the system has none."""
    from PIL import ImageFont
    group = (lang if lang in _FACE else "ja") if _wide(text) else "latin"
    key = group, round(size * 4) / 4
    if key not in _FONTS:
        found = _FONTS.get(group)
        if found is None:
            files = {}
            for folder in _font_folders():
                for place, _folders, names in os.walk(folder):
                    files.update({n: os.path.join(place, n) for n in names if n in _FILES[group] and n not in files})
            found = _FONTS[group] = next((files[n] for n in _FILES[group] if n in files), "")
        try:
            face = _FACE.get(group, 0) if "NotoSansCJK" in found else 0
            _FONTS[key] = ImageFont.truetype(found, key[1], index=face) if found else ImageFont.load_default(key[1])
        except (OSError, ValueError):
            _FONTS[key] = ImageFont.load_default(key[1])
    return _FONTS[key]


def pillow_width(lang="en"):
    """``measure(text, size)`` for the layout of a PNG or SVG."""
    return lambda text, size, bold=False: font(size, lang, text).getlength(text) * (1.06 if bold else 1.0)


def _rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def to_pillow(scene, scale=1.0, lang="en"):
    """The scene as a Pillow picture. Shapes are drawn twice as large and made smaller (smooth edges), the texts at their final size."""
    from PIL import Image, ImageDraw
    width, height = (max(1, round(v * scale)) for v in scene.size)
    if width * height > 100_000_000:
        raise ValueError("a chart of %d x %d pixels is too large: at most 100 million pixels" % (width, height))
    fine = 2.0 * scale
    ground = Image.new("RGBA", (width * 2, height * 2), _rgb(scene.ground) + (255,) if scene.ground else (0, 0, 0, 0))
    texts = []

    def layer(box, paint):
        """Paint with transparency: only the part of the picture that is touched."""
        x0, y0 = max(0, math.floor(box[0])), max(0, math.floor(box[1]))
        x1, y1 = min(ground.width, math.ceil(box[2]) + 1), min(ground.height, math.ceil(box[3]) + 1)
        if x1 > x0 and y1 > y0:
            part = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
            paint(ImageDraw.Draw(part), x0, y0)
            ground.alpha_composite(part, (x0, y0))

    for shape in scene:
        kind = shape[0]
        if kind == "text":
            texts.append(shape)
        elif kind == "rect":
            _k, x, y, w, h, fill, alpha, stroke, thick = shape
            box = [x * fine, y * fine, max(x * fine, (x + w) * fine - 1), max(y * fine, (y + h) * fine - 1)]
            layer(box, lambda pen, dx, dy: pen.rectangle(
                [box[0] - dx, box[1] - dy, box[2] - dx, box[3] - dy], fill=_rgb(fill) + (round(255 * alpha),) if fill else None,
                outline=_rgb(stroke) + (255,) if stroke else None, width=max(1, round(thick * fine))))
        elif kind == "columns":
            _k, xs, wide, upper, lower, fill = shape
            pen, ink = ImageDraw.Draw(ground), _rgb(fill) + (255,)
            for x, y, z in zip((xs * fine).tolist(), (upper * fine).tolist(), (lower * fine).tolist()):
                pen.rectangle([round(x), round(y), max(round(x), round(x + wide * fine) - 1), max(round(y), round(z) - 1)], fill=ink)
        elif kind in ("line", "area"):
            points = shape[1] * fine
            if len(points) < 2:
                continue
            margin = 3 * fine
            box = [*(points.min(0) - margin), *(points.max(0) + margin)]
            if kind == "area":
                layer(box, lambda pen, dx, dy: pen.polygon([(px - dx, py - dy) for px, py in points], fill=_rgb(shape[2]) + (round(255 * shape[3]),)))
            else:
                _k, _p, colour, thick, alpha, dash = shape
                parts = _dashes(points, [d * fine for d in dash]) if dash else [points]
                ink = _rgb(colour) + (round(255 * alpha),)

                def strokes(pen, dx, dy):
                    for part in parts:
                        pen.line([(px - dx, py - dy) for px, py in part], fill=ink, width=max(1, round(thick * fine)), joint="curve")
                layer(box, strokes)
        elif kind == "dot":
            _k, x, y, r, fill, stroke, thick = shape
            box = [(x - r) * fine, (y - r) * fine, (x + r) * fine, (y + r) * fine]
            layer(box, lambda pen, dx, dy: pen.ellipse([box[0] - dx, box[1] - dy, box[2] - dx, box[3] - dy], fill=_rgb(fill) if fill else None,
                                                       outline=_rgb(stroke) if stroke else None, width=max(1, round(thick * fine))))
        elif kind == "image":
            _k, x, y, w, h, pixels, smooth = shape
            size = max(1, round(w * fine)), max(1, round(h * fine))
            part = Image.fromarray(pixels).resize(size, Image.Resampling.BILINEAR if smooth else Image.Resampling.NEAREST)
            ground.alpha_composite(part, (max(0, round(x * fine)), max(0, round(y * fine))))
    result = ground.resize((width, height), Image.Resampling.BOX)
    pen = ImageDraw.Draw(result)
    for _k, x, y, text, colour, size, align, bold, turn in texts:
        face, anchor = font(size * scale, lang, text), {"left": "lm", "center": "mm", "right": "rm"}[align]
        if turn:
            w, h = math.ceil(face.getlength(text)) + 4, math.ceil(size * scale * 1.6)
            part = Image.new("RGBA", (w, h), _rgb(colour) + (0,))
            ImageDraw.Draw(part).text((w / 2, h / 2), text, fill=_rgb(colour) + (255,), font=face, anchor="mm")
            part = part.transpose(Image.Transpose.ROTATE_90)
            result.alpha_composite(part, (max(0, round(x * scale - part.width / 2)), max(0, round(y * scale - part.height / 2))))
        else:
            pen.text((x * scale, y * scale), text, fill=_rgb(colour) + (255,), font=face, anchor=anchor, stroke_width=0.35 * scale if bold else 0)
    return result


def _dashes(points, pattern):
    """A line as the pieces of its dash pattern."""
    pieces, on, left, index = [], True, pattern[0], 0
    piece = [tuple(points[0])]
    for (x0, y0), (x1, y1) in zip(points[:-1], points[1:]):
        length = math.hypot(x1 - x0, y1 - y0)
        at = 0.0
        while length - at > left:
            next_at = at + left
            # 全位相の停滞を拒否する / A zero remainder can still switch to an advancing phase.
            if next_at == at and at + max(0.5, max(pattern)) == at:
                raise ValueError("dash pattern cannot advance along the path")
            at = next_at
            here = x0 + (x1 - x0) * at / length, y0 + (y1 - y0) * at / length
            if on:
                pieces.append(piece + [here])
            piece, on, index = [here], not on, index + 1
            left = max(0.5, pattern[index % len(pattern)])
        left -= length - at
        piece.append((x1, y1))
    return pieces + ([piece] if on and len(piece) > 1 else [])


# --------------------------------------------------------------------------- #
# SVG
# --------------------------------------------------------------------------- #
def to_svg(scene, lang="en", families="Segoe UI, Noto Sans, Helvetica, Arial, sans-serif", title=""):
    """The scene as SVG text; density pictures are embedded as PNG."""
    from PIL import Image
    width, height = scene.size
    n = lambda v: ("%.2f" % v).rstrip("0").rstrip(".")           # noqa: E731
    side = lambda v: n(v) if v == 0 or abs(v) >= 0.1 else "%.3g" % v       # noqa: E731  (a tiny shape keeps its size)
    path = lambda points: " ".join("%s,%s" % (n(x), n(y)) for x, y in points)      # noqa: E731
    clean = lambda text: "".join(c for c in text if c >= " ")    # noqa: E731
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="%s" xml:lang="%s">'
           % (width, height, width, height, escape(families, True), {"zh": "zh-Hans", "tw": "zh-Hant"}.get(lang, lang))]
    if title:
        out.append("<title>%s</title>" % escape(clean(title)))
    if scene.ground:
        out.append('<rect width="%d" height="%d" fill="%s"/>' % (width, height, scene.ground))
    for shape in scene:
        kind = shape[0]
        if kind == "rect":
            _k, x, y, w, h, fill, alpha, stroke, thick = shape
            out.append('<rect x="%s" y="%s" width="%s" height="%s" fill="%s" fill-opacity="%s"%s/>' % (
                n(x), n(y), side(w), side(h), fill or "none", n(alpha), ' stroke="%s" stroke-width="%s"' % (stroke, n(thick)) if stroke else ""))
        elif kind == "line":
            _k, points, colour, thick, alpha, dash = shape
            out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="%s" stroke-opacity="%s" stroke-linejoin="round"%s/>' % (
                path(points), colour, n(thick), n(alpha), ' stroke-dasharray="%s"' % " ".join(map(n, dash)) if dash else ""))
        elif kind == "area":
            out.append('<polygon points="%s" fill="%s" fill-opacity="%s"/>' % (path(shape[1]), shape[2], n(shape[3])))
        elif kind == "columns":
            _k, xs, wide, upper, lower, fill = shape
            if len(xs):
                out.append('<path d="%s" fill="%s"/>' % ("".join("M%s %sh%sV%sh-%sz" % (n(x), n(y), n(wide), n(z), n(wide)) for x, y, z in zip(xs, upper, lower)), fill))
        elif kind == "dot":
            _k, x, y, r, fill, stroke, thick = shape
            out.append('<circle cx="%s" cy="%s" r="%s" fill="%s"%s/>' % (
                n(x), n(y), n(r) if r >= 1 or r == 0 else "%.4g" % r, fill or "none", ' stroke="%s" stroke-width="%s"' % (stroke, n(thick)) if stroke else ""))
        elif kind == "image":
            _k, x, y, w, h, pixels, smooth = shape
            space = io.BytesIO()
            Image.fromarray(pixels).save(space, "PNG")
            out.append('<image x="%s" y="%s" width="%s" height="%s" preserveAspectRatio="none"%s href="data:image/png;base64,%s"/>' % (
                n(x), n(y), n(w), n(h), "" if smooth else ' style="image-rendering:pixelated"', base64.b64encode(space.getvalue()).decode("ascii")))
        elif kind == "text":
            _k, x, y, text, colour, size, align, bold, turn = shape
            out.append('<text x="%s" y="%s" dy="0.35em" fill="%s" font-size="%s" text-anchor="%s"%s%s>%s</text>' % (
                n(x), n(y), colour, n(size), {"left": "start", "center": "middle", "right": "end"}[align], ' font-weight="600"' if bold else "",
                ' transform="rotate(-90 %s %s)"' % (n(x), n(y)) if turn else "", escape(clean(text))))
    return "\n".join(out + ["</svg>", ""])


# --------------------------------------------------------------------------- #
# Qt
# --------------------------------------------------------------------------- #
def paint(scene, painter, QtGui, QtCore, base_font):
    """The scene through a QPainter. *base_font* gives the family; the sizes come from the scene."""
    Qt = QtCore.Qt
    if scene.ground:
        painter.fillRect(QtCore.QRectF(0, 0, *scene.size), QtGui.QColor(scene.ground))
    hints = QtGui.QPainter.RenderHint
    painter.setRenderHint(hints.Antialiasing, True)
    for shape in scene:
        kind = shape[0]
        if kind == "rect":
            _k, x, y, w, h, fill, alpha, stroke, thick = shape
            colour = QtGui.QColor(fill) if fill else None
            painter.setRenderHint(hints.Antialiasing, False)
            if colour:
                colour.setAlphaF(alpha)
                painter.fillRect(QtCore.QRectF(x, y, w, h), colour)
            if stroke:
                painter.setPen(QtGui.QPen(QtGui.QColor(stroke), thick))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(QtCore.QRectF(x, y, w, h))
            painter.setRenderHint(hints.Antialiasing, True)
        elif kind == "line":
            _k, points, colour, thick, alpha, dash = shape
            ink = QtGui.QColor(colour)
            ink.setAlphaF(alpha)
            pen = QtGui.QPen(ink, thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.RoundJoin)
            if dash:
                pen.setDashPattern([d / thick for d in dash])
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            straight = len(points) == 2 and (points[0] == points[1]).any()
            painter.setRenderHint(hints.Antialiasing, not straight)         # one sharp row of pixels, not two grey ones
            corners = [QtCore.QPointF(x, y) for x, y in points.tolist()]
            part = 16 if alpha == 1 and not dash else max(1, len(corners))  # the time for one stroke grows with the square of its corners
            for i in range(0, max(1, len(corners) - 1), part):
                painter.drawPolyline(corners[i:i + part + 1])
            painter.setRenderHint(hints.Antialiasing, True)
        elif kind == "area":
            colour = QtGui.QColor(shape[2])
            colour.setAlphaF(shape[3])
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(colour)
            painter.drawPolygon([QtCore.QPointF(x, y) for x, y in shape[1].tolist()])
        elif kind == "columns":
            _k, xs, wide, upper, lower, fill = shape
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QtGui.QColor(fill))
            ratio = painter.device().devicePixelRatioF() * wide
            wide += 0.0 if ratio == round(ratio) else 0.3        # columns that end inside of a pixel would leave pale seams
            painter.drawRects([QtCore.QRectF(x, y, wide, z - y) for x, y, z in zip(xs.tolist(), upper.tolist(), lower.tolist())])
        elif kind == "dot":
            _k, x, y, r, fill, stroke, thick = shape
            painter.setPen(QtGui.QPen(QtGui.QColor(stroke), thick) if stroke else Qt.PenStyle.NoPen)
            painter.setBrush(QtGui.QColor(fill) if fill else Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QtCore.QPointF(x, y), r, r)
        elif kind == "image":
            _k, x, y, w, h, pixels, smooth = shape
            image = QtGui.QImage(pixels.data, pixels.shape[1], pixels.shape[0], pixels.strides[0], QtGui.QImage.Format.Format_RGBA8888)
            painter.setRenderHint(hints.SmoothPixmapTransform, smooth)
            painter.drawImage(QtCore.QRectF(x, y, w, h), image)
        elif kind == "text":
            _k, x, y, text, colour, size, align, bold, turn = shape
            painter.setFont(sized(base_font, size, bold, QtGui))
            painter.setPen(QtGui.QColor(colour))
            flags = Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextDontClip | {
                "left": Qt.AlignmentFlag.AlignLeft, "center": Qt.AlignmentFlag.AlignHCenter, "right": Qt.AlignmentFlag.AlignRight}[align]
            box = QtCore.QRectF({"left": 0, "center": -1500, "right": -3000}[align], -40, 3000, 80)
            painter.save()
            try:
                painter.translate(x, y)
                if turn:
                    painter.rotate(-90)
                painter.drawText(box, int(flags), text)
            finally:
                painter.restore()


def sized(base, size, bold, QtGui):
    font = QtGui.QFont(base)
    font.setPixelSize(max(1, round(size)))
    font.setBold(bold)
    return font


def qt_width(base, QtGui):
    """``measure(text, size)`` for the layout on the screen."""
    metrics = {}

    def measure(text, size, bold=False):
        key = round(size), bold
        if key not in metrics:
            metrics[key] = QtGui.QFontMetricsF(sized(base, size, bold, QtGui))
        return metrics[key].horizontalAdvance(text)
    return measure
