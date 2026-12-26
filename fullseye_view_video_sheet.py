# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""One sheet for a report: the shown frame, its result, the curve and the marks, as SVG (text and curve stay sharp) or PNG. No Qt."""
from __future__ import annotations

import base64
import io
import os
from html import escape

import numpy as np

import fullseye_view_video_source as src
from fullseye_view_video_words import language, tr

WIDTH, EDGE = 1200, 24
INK, SOFT, LINE, BLUE, AMBER, PAPER = "#15191e", "#4a525d", "#c3c9d0", "#0a5bb5", "#b36b00", "#ffffff"
FONTS = {"ja": ("YuGothR.ttc", "meiryo.ttc", "NotoSansCJK-Regular.ttc"), "zh": ("msyh.ttc", "NotoSansCJK-Regular.ttc"), "tw": ("msjh.ttc", "NotoSansCJK-Regular.ttc"),
         "ko": ("malgun.ttf", "NotoSansCJK-Regular.ttc")}


class Svg:
    def __init__(self, height):
        self.parts = ['<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 %d %d" width="%d" height="%d" '
                      'font-family="Segoe UI, Noto Sans, Noto Sans CJK JP, sans-serif">' % (WIDTH, height, WIDTH, height),
                      '<rect width="100%%" height="100%%" fill="%s"/>' % PAPER]

    def text(self, x, y, words, size=15, colour=INK, anchor="start"):
        self.parts.append('<text x="%.1f" y="%.1f" font-size="%d" fill="%s" text-anchor="%s">%s</text>' % (x, y, size, colour, anchor, escape(words, quote=False)))

    def line(self, points, colour, width=1.0):
        self.parts.append('<polyline fill="none" stroke="%s" stroke-width="%.1f" stroke-linejoin="round" points="%s"/>'
                          % (colour, width, " ".join("%.1f,%.1f" % p for p in points)))

    def shape(self, points, colour):
        self.parts.append('<polygon fill="%s" points="%s"/>' % (colour, " ".join("%.1f,%.1f" % p for p in points)))

    def image(self, x, y, width, height, array):
        from PIL import Image
        space = io.BytesIO()
        Image.fromarray(array).save(space, "PNG")
        self.parts.append('<image x="%.1f" y="%.1f" width="%.1f" height="%.1f" xlink:href="data:image/png;base64,%s"/>'
                          % (x, y, width, height, base64.b64encode(space.getvalue()).decode("ascii")))

    def done(self):
        return ("\n".join(self.parts) + "\n</svg>\n").encode("utf-8")


class Png:
    def __init__(self, height):
        from PIL import Image, ImageDraw
        self.canvas = Image.new("RGB", (WIDTH, height), PAPER)
        self.pen, self.fonts = ImageDraw.Draw(self.canvas), {}

    def _font(self, size):
        from PIL import ImageFont
        if size not in self.fonts:
            self.fonts[size] = ImageFont.load_default(size)
            for name in FONTS.get(language(), ()) + ("segoeui.ttf", "DejaVuSans.ttf"):
                try:
                    self.fonts[size] = ImageFont.truetype(name, size)
                    break
                except OSError:
                    continue
        return self.fonts[size]

    def text(self, x, y, words, size=15, colour=INK, anchor="start"):
        self.pen.text((x, y), words, fill=colour, font=self._font(size), anchor={"start": "ls", "end": "rs", "middle": "ms"}[anchor])

    def line(self, points, colour, width=1.0):
        self.pen.line(points, fill=colour, width=max(1, round(width)), joint="curve")

    def shape(self, points, colour):
        self.pen.polygon(points, fill=colour)

    def image(self, x, y, width, height, array):
        from PIL import Image
        self.canvas.paste(Image.fromarray(array).convert("RGB").resize((round(width), round(height)), Image.Resampling.LANCZOS), (round(x), round(y)))

    def done(self):
        space = io.BytesIO()
        self.canvas.save(space, "PNG")
        return space.getvalue()


def _short(words, letters):
    return words if len(words) <= letters else words[:letters - 1] + "…"


def draw(model, vector):
    """The sheet for *model* as bytes: SVG when *vector*, else PNG."""
    from fullseye_view_video_model import CURVES, clock_text
    frame, pictures = model.frame, []
    for what, title in (("original", tr("Original")), ("result", tr("Result") + "  " + model.process_text())):
        level = frame.level(what, 1200) if frame is not None and what in model.panels() else None
        if level is not None:
            pictures.append((title, level))
        elif what in model.panels() and what == "result" and frame is not None:
            pictures.append((title + ("" if frame.number is None else "  = %.6g" % frame.number) + (": " + frame.failed if frame.failed else ""), None))
    wide = (WIDTH - 2 * EDGE - 16 * (len(pictures) - 1)) / max(1, len(pictures))
    tall = min(620.0, max((wide * p.shape[0] / p.shape[1] for _t, p in pictures if p is not None), default=40.0))
    x, low, high, single = model.curve_columns(WIDTH - 2 * EDGE - 70)
    space = 190 if len(x) else 40
    sheet = (Svg if vector else Png)(int(78 + tall + 34 + space + 50))
    sheet.text(EDGE, 34, _short(model.name, 70), 20)
    sheet.text(EDGE, 58, "%s   %s   %d × %d   %s" % (tr("frame %s of %s", model.n, model.count), clock_text(model.times[model.n]), *model.size, os.path.basename(
        model.kind)), 14, SOFT)
    left, top = float(EDGE), 98.0
    for title, picture in pictures:
        sheet.text(left, top - 8, _short(title, int(wide / 8)), 14, SOFT)
        if picture is not None:
            scale = min(wide / picture.shape[1], tall / picture.shape[0])
            width, height = picture.shape[1] * scale, picture.shape[0] * scale
            small = src.resized(picture, (min(picture.shape[1], round(width * 2)), min(picture.shape[0], round(height * 2)))) if vector else picture
            sheet.image(left, top, width, height, np.ascontiguousarray(small))
        left += wide + 16
    top += tall + 34
    start, end = model.axis()
    a, b = EDGE + 70.0, float(WIDTH - EDGE)

    def across(seconds):
        return a + (seconds - start) / (end - start) * (b - a)
    foot = top + (150 if len(x) else 10)
    if len(x):
        least, most = float(low.min()), float(high.max())
        most = most if most > least else least + 1
        sheet.text(EDGE, top - 8, tr(CURVES[model.curve]), 14, BLUE)
        for value, y in ((most, top), (least, foot)):
            sheet.text(a - 8, y + 5, "%.4g" % value, 13, SOFT, "end")
            sheet.line([(a, y), (b, y)], LINE)
        points = []
        for px, lo, hi in zip(x, low, high):
            points += [(a + float(px), foot - (v - least) / (most - least) * (foot - top)) for v in ((lo, hi) if hi > lo else (lo,))]
        sheet.line(points, BLUE, 1.5) if len(points) > 1 else None
    for i in range(6):
        seconds = start + (end - start) * i / 5
        sheet.text(across(seconds), foot + 22, clock_text(seconds, 1), 13, SOFT, "start" if i == 0 else "end" if i == 5 else "middle")
    if model.loop:
        for n in model.loop:
            sheet.line([(across(model.times[n]), foot), (across(model.times[n]), foot + 8)], BLUE, 3)
        sheet.line([(across(model.times[model.loop[0]]), foot + 8), (across(model.times[model.loop[1]]), foot + 8)], BLUE, 3)
    for n, words in sorted(model.marks.items()):
        px = across(float(model.times[n]))
        if a - 1 <= px <= b + 1:
            sheet.shape([(px, foot - 6), (px + 6, foot), (px, foot + 6), (px - 6, foot)], AMBER)
            sheet.text(min(px, b - 60), foot + 42, _short(words or str(n), 24), 13, AMBER, "middle")
    now = across(float(model.times[model.n]))
    if a <= now <= b:
        sheet.line([(now, top - (0 if len(x) else 6)), (now, foot)], INK, 1.5)
    return sheet.done()
