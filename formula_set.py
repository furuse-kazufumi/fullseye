# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Typesetting of the trees of :mod:`formula_tree`: places of the glyphs, then a picture or SVG outlines.

数式の組版。木 -> 字と線の置き場所(:class:`Box`) -> 画素ごとの被覆率(numpy だけ)か SVG の線。
字の線と寸法は ``fullseye/data/FORMULA_GLYPHS.npz``(STIX Two Math から作った物、SIL OFL 1.1)で、最初に組む時だけ読む。
日本語など、そこに無い字は手元の書体から線を取る(fontTools)。書体が無い時は、別の印に替えずに :class:`FormulaError` で知らせる。

規則は TeX の本と OpenType の MATH の表による。長さは em(字の大きさ)単位の寸法に ``size`` を掛けた物、y は上向き。
"""
from __future__ import annotations

import functools
import json
import os

import numpy as np

from formula_tree import ACCENTS, ENVIRONMENTS, FormulaError, has_limits, letter, parse, shown_name

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fullseye", "data", "FORMULA_GLYPHS.npz")
MAX_PIXELS = 40_000_000

#: 式の中の文(\text)で、組み込みの字に無い字を探す書体。annotate の並びを使う(下の _text_fonts)。
_INSTALL = ("Install one, for example the Linux package fonts-noto-cjk, or give the path of a font file with font_path=")


class MathGlyphs:
    """The glyph data that ships with Fullseye."""

    def __init__(self, path=_DATA):
        with np.load(path, allow_pickle=False) as z:
            self.chars = dict(zip(z["chars"].tolist(), z["char_glyph"].tolist()))
            self.advance, self.italic, self.top = z["advance"] / 1000.0, z["italic"] / 1000.0, z["top"] / 1000.0
            self._ops, self._points = z["ops"], np.cumsum(z["points"].astype(np.int64), axis=0) / 1000.0
            self._op_end, self._point_end = z["op_end"].tolist(), z["point_end"].tolist()
            meta = json.loads(z["meta"].tobytes().decode("utf-8"))
        self.meta = meta
        self.C = {k: v / (100.0 if "Percent" in k else 1000.0) for k, v in meta["constants"].items()}
        self.overlap = meta["overlap"] / 1000.0
        self.grow = {side: {int(k): v for k, v in table.items()} for side, table in meta["grow"].items()}
        self._kern = meta["kern"]
        self._box = {}

    def kern(self, g, corner, height):
        """How far a script moves (em, mostly to the left) at the *corner* tl, tr, bl, br of a glyph, at *height*."""
        got = self._kern.get(str(g), {}).get(corner)
        return got[1][int(np.searchsorted(got[0], height * 1000.0, side="right"))] / 1000.0 if got else 0.0

    def find(self, c):
        return self.chars.get(ord(c))

    def outline(self, g):
        """(ops, points): ``ops`` are indices into "MLQCZ"; the points are in em, y upwards."""
        a, b = (self._op_end[g - 1], self._point_end[g - 1]) if g else (0, 0)
        return self._ops[a:self._op_end[g]], self._points[b:self._point_end[g]]

    def bounds(self, g):
        if g not in self._box:
            p = _curve_extent(*self.outline(g))
            self._box[g] = p
        return self._box[g]

    def width(self, g):
        return float(self.advance[g])


class FileGlyphs:
    """Glyphs of a font file of this computer, read with fontTools (part of the normal installation through Matplotlib)."""

    def __init__(self, path):
        from fontTools.ttLib import TTCollection, TTFont
        self.path = path
        with open(path, "rb") as fh:
            many = fh.read(4) == b"ttcf"
        self.font = TTCollection(path, lazy=True).fonts[0] if many else TTFont(path, lazy=True)
        self.chars, self._set, self._em = self.font.getBestCmap(), self.font.getGlyphSet(), self.font["head"].unitsPerEm
        self._line = {}

    def find(self, c):
        return self.chars.get(ord(c))

    def outline(self, g):
        if g not in self._line:
            from fontTools.pens.recordingPen import DecomposingRecordingPen
            pen = DecomposingRecordingPen(self._set)
            self._set[g].draw(pen)
            ops, pts = [], []
            for op, p in pen.value:
                if op != "qCurveTo":
                    ops.append({"moveTo": 0, "lineTo": 1, "curveTo": 3}.get(op, 4))
                    pts += p
                    continue
                if p[-1] is None:                                        # 線上の点の無い輪郭
                    p = list(p[:-1])
                    start = tuple((a + b) / 2 for a, b in zip(p[-1], p[0]))
                    ops.append(0)
                    pts.append(start)
                    p.append(start)
                if len(p) == 1:
                    ops.append(1)
                    pts += p
                for a, b in zip(p[:-1], p[1:]):
                    last = b is p[-1]
                    ops.append(2)
                    pts += [a, b if last else ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)]
            self._line[g] = np.array(ops, np.uint8), np.array(pts, float).reshape(-1, 2) / self._em
        return self._line[g]

    def bounds(self, g):
        return _curve_extent(*self.outline(g))

    def width(self, g):
        return self._set[g].width / self._em


_TAKES = (1, 1, 2, 3, 0)


def _segments(ops, points, steps):
    """The outline as closed polygons; every curve becomes *steps* straight pieces."""
    out, now, i = [], [], 0
    t = np.linspace(0.0, 1.0, steps + 1)[1:, None]
    for op in ops.tolist():
        p = points[i:i + _TAKES[op]]
        i += _TAKES[op]
        if op == 0:
            if now:
                out.append(np.concatenate(now))
            now = [p]
        elif op == 1:
            now.append(p)
        elif op == 2:
            now.append((1 - t) ** 2 * now[-1][-1] + 2 * t * (1 - t) * p[0] + t * t * p[1])
        elif op == 3:
            now.append((1 - t) ** 3 * now[-1][-1] + 3 * t * (1 - t) ** 2 * p[0] + 3 * t * t * (1 - t) * p[1] + t ** 3 * p[2])
    if now:
        out.append(np.concatenate(now))
    return [q for q in out if len(q) > 2]


def _curve_extent(ops, points):
    polygons = _segments(ops, points, 16)
    if not polygons:
        return 0.0, 0.0, 0.0, 0.0
    p = np.concatenate(polygons)
    return (*p.min(0).tolist(), *p.max(0).tolist())


@functools.lru_cache(maxsize=1)
def math_glyphs():
    return MathGlyphs()


@functools.lru_cache(maxsize=8)
def _file_glyphs(path):
    return FileGlyphs(path)


def _text_fonts(font_path=None):
    """The fonts for the characters that the built-in glyphs do not have: *font_path*, or those found on this computer."""
    if font_path is not None:
        yield _file_glyphs(os.path.abspath(os.fspath(font_path)))       # 無い・読めない時は、そのまま例外
        return
    import annotate
    for path in dict.fromkeys(annotate.FONT_CANDIDATES + annotate.FONT_FALLBACKS):
        if os.path.exists(path):
            try:
                yield _file_glyphs(path)
            except ImportError as exc:
                raise FormulaError("characters outside the built-in mathematical font need fontTools: python -m pip install fonttools") from exc
            except Exception:                                            # 壊れた書体は次の候補へ
                continue


# --------------------------------------------------------------------------- #
# Boxes
# --------------------------------------------------------------------------- #
class Box:
    """A typeset piece: width, height above and depth below the baseline, and the marks in it.

    marks: ``("glyph", x, y, font, glyph, size, node)`` か ``("rule", x, y, width, height, None, node)``(x, y は左下)。
    italic: 右上への傾きの分(上の添字をずらす)。single: 1 字だけか(添字の高さの決め方が変わる)。
    """
    __slots__ = ("w", "h", "d", "marks", "italic", "single", "top")

    def __init__(self, w=0.0, h=0.0, d=0.0, marks=(), italic=0.0, single=False, top=None):
        self.w, self.h, self.d, self.marks, self.italic, self.single, self.top = w, h, d, list(marks), italic, single, top

    def put(self, box, x, y=0.0):
        self.marks += [(m[0], m[1] + x, m[2] + y, *m[3:]) for m in box.marks]
        self.h, self.d = max(self.h, box.h + y), max(self.d, box.d - y)

    def ink(self):
        """(x0, y0, x1, y1) of what is really drawn."""
        r = np.array([mark_rect(m) for m in self.marks] or [(0.0, 0.0, 0.0, 0.0)])
        return (*r[:, :2].min(0).tolist(), *r[:, 2:].max(0).tolist())


def mark_rect(m):
    if m[0] == "rule":
        return m[1], m[2], m[1] + m[3], m[2] + m[4]
    x0, y0, x1, y1 = m[3].bounds(m[4])
    return m[1] + x0 * m[5], m[2] + y0 * m[5], m[1] + x1 * m[5], m[2] + y1 * m[5]


_CLASSES = "ord op bin rel open close punct inner".split()
#: 左の種類 × 右の種類 -> 空き(0 なし、1 細い、2 中、3 太い。負は、添字の中では空けない)。TeXbook 18 章の表。
_SPACING = {"ord": (0, 1, -2, -3, 0, 0, 0, -1), "op": (1, 1, 0, -3, 0, 0, 0, -1), "bin": (-2, -2, 0, 0, -2, 0, 0, -2), "rel": (-3, -3, 0, 0, -3, 0, 0, -3),
            "open": (0,) * 8, "close": (0, 1, -2, -3, 0, 0, 0, -1), "punct": (-1, -1, 0, -1, -1, -1, -1, -1), "inner": (-1, 1, -2, -3, -1, 0, -1, -1)}
_WIDTHS = (0.0, 3 / 18, 4 / 18, 5 / 18)
#: TeX の書き方の段: D D' T T' S S' SS SS'(' は詰めた形)。
_D, _T, _S, _SS = 0, 2, 4, 6


class Setter:
    """Typesets a tree. *size* is the size of the letters (the em) in pixels."""

    def __init__(self, size=32.0, font_path=None):
        self.size, self.font_path, self.glyphs = float(size), font_path, math_glyphs()
        self.C = self.glyphs.C

    # -- sizes and styles --------------------------------------------------- #
    def em(self, style):
        return self.size * (1.0, 1.0, self.C["ScriptPercentScaleDown"], self.C["ScriptScriptPercentScaleDown"])[style // 2]

    @staticmethod
    def upper(style):
        return min(_S if style < _S else _SS, _SS) + style % 2

    def lower(self, style):
        return self.upper(style) | 1

    @staticmethod
    def numerator(style):
        return min(style + 2, _SS + style % 2)

    # -- characters --------------------------------------------------------- #
    def glyph(self, font, g, z, node):
        x0, y0, x1, y1 = font.bounds(g)
        built_in = font is self.glyphs
        top = float(font.top[g]) if built_in and font.top[g] > -30 else (x0 + x1) / 2
        return Box(font.width(g) * z, y1 * z, -y0 * z, [("glyph", 0.0, 0.0, font, g, z, node)], float(font.italic[g]) * z if built_in else 0.0, True, top * z)

    def character(self, c, z, node):
        g = self.glyphs.find(c)
        if g is not None:
            return self.glyph(self.glyphs, g, z, node)
        for font in _text_fonts(self.font_path):
            g = font.find(c)
            if g is not None:
                return self.glyph(font, g, z, node)
        where = "the font %s" % self.font_path if self.font_path is not None else "any font found on this computer"
        raise FormulaError("the character %r (U+%04X) is not in %s, so the formula is not drawn. %s" % (c, ord(c), where, _INSTALL))

    def word(self, text, z, node, style=None):
        out = Box()
        for c in text:
            if c in " \u00a0":
                out.w += 0.25 * z
                continue
            b = self.character(letter(c, style), z, node)
            out.put(b, out.w)
            out.w += b.w
            out.italic, out.top = max(b.italic, mark_rect(b.marks[0])[2] - b.w), b.top     # 立った f も右上へ出る
        out.single = len(text) == 1
        return out

    def tall(self, c, total, z, node, centred=True):
        """The character *c* at least *total* high: a larger form, or one put together from parts; centred on the axis."""
        base = self.glyphs.find(c)
        sizes, parts = self.glyphs.grow["v"].get(base, ([], []))
        for g in [base] + sizes:
            box = self.glyph(self.glyphs, g, z, node)
            if box.h + box.d >= total:
                break
        else:
            if parts:
                box = self.assembled(parts, total, z, node)
        if not centred:
            return box
        shift = self.C["AxisHeight"] * z - (box.h - box.d) / 2
        out = Box(box.w, box.h + shift, box.d - shift, italic=box.italic)
        out.marks = [(m[0], m[1], m[2] + shift, *m[3:]) for m in box.marks]
        return out

    def assembled(self, parts, total, z, node):
        lap, n = self.glyphs.overlap * z, 1
        while True:
            row = [p for p in parts for _ in range(n if p[4] else 1)]
            full = sum(p[3] for p in row) / 1000 * z - (len(row) - 1) * lap
            if full >= total or n >= 2000 or not any(p[4] for p in parts):
                break
            n += 1
        if len(row) > 1 and full > total:                                # 余る分は重なりを増やす
            most = min(min(a[2], b[1]) for a, b in zip(row, row[1:])) / 1000 * z
            lap = max(lap, min(most, lap + (full - total) / (len(row) - 1)))
        out, y = Box(h=-1e9, d=-1e9), 0.0
        for p in row:
            b = self.glyph(self.glyphs, p[0], z, node)
            out.put(b, 0.0, y + b.d)
            out.w = max(out.w, b.w)
            y += p[3] / 1000 * z - lap
        return out

    # -- rows --------------------------------------------------------------- #
    @staticmethod
    def classes(nodes):
        """TeX の規則: 前後に相手の無い二項演算子(-1 の - など)は普通の字として扱う。"""
        kinds = [n.cls for n in nodes if n.kind not in ("space", "style")]
        for i, k in enumerate(kinds):
            if k == "bin" and (i == 0 or kinds[i - 1] in ("bin", "op", "rel", "open", "punct")):
                kinds[i] = "ord"
            elif k in ("rel", "close", "punct") and i and kinds[i - 1] == "bin":
                kinds[i - 1] = "ord"
        if kinds and kinds[-1] == "bin":
            kinds[-1] = "ord"
        return kinds

    @staticmethod
    def gap(left, right, z, style):
        k = _SPACING[left][_CLASSES.index(right)]
        return 0.0 if k < 0 and style >= _S else _WIDTHS[abs(k)] * z

    def row(self, nodes, style, before=None):
        """*before* is the class of what stands to the left of the row (the first column of aligned)."""
        out, kinds, last, italic = Box(h=-1e9, d=-1e9), iter(self.classes(nodes)), before, 0.0
        for n in nodes:
            z = self.em(style)
            if n.kind == "style":
                style = (_D if n.text == "displaystyle" else _T) + style % 2
                continue
            if n.kind == "space":
                out.w += n.opt * z
                continue
            k = next(kinds)
            if last is not None:
                out.w += self.gap(last, k, z, style)
                if k in ("close", "open") or n.kind == "fence":           # 斜めの字の右上が括弧に当たらないように
                    out.w += italic
            b = self.node(n, style)
            out.put(b, out.w)
            out.w += b.w
            last, italic = k, b.italic
            out.top = b.top
        drawn = [n for n in nodes if n.kind != "style"]
        if len(drawn) == 1 and drawn[0].kind != "space":
            out.italic, out.single = b.italic, b.single
        else:
            out.top = None
        if out.h < -1e8:
            out.h = out.d = 0.0
        return out

    def node(self, n, style):
        return getattr(self, "_" + n.kind)(n, style, self.em(style))

    def _row(self, n, style, z):
        return self.row(n.kids, style)

    def _sym(self, n, style, z):
        if isinstance(n.opt, float):
            return self.tall(n.text, n.opt * z, z, n) if n.text else Box()
        return self.character(letter(n.text, n.opt), z, n)

    def _num(self, n, style, z):
        b = self.word(n.text, z, n, n.opt)
        b.single = True                                                  # 10^2 の 2 は、1 字の時と同じ高さに
        return b

    def _text(self, n, style, z):
        return self.word(n.text, z, n)

    def _name(self, n, style, z):
        return self.word(shown_name(n), z, n)

    def _big(self, n, style, z):
        return self.tall(n.text, self.C["DisplayOperatorMinHeight"] * z if style < _T else 0.0, z, n)

    def _frac(self, n, style, z):
        C = self.C
        style = {"dfrac": _D, "tfrac": _T}.get(n.text, style // 2 * 2) + style % 2
        z, shown = self.em(style), style < _T
        a, b = self.row(n.kids[0].kids, self.numerator(style)), self.row(n.kids[1].kids, self.numerator(style) | 1)
        axis, thick, pad, side = C["AxisHeight"] * z, C["FractionRuleThickness"] * z, 0.06 * z, 0.07 * z
        width = max(a.w, b.w) + 2 * pad
        out = Box(width + 2 * side, h=-1e9, d=-1e9)
        if n.text == "binom":
            up, down = C["StackTopDisplayStyleShiftUp" if shown else "StackTopShiftUp"] * z, C["StackBottomDisplayStyleShiftDown" if shown else "StackBottomShiftDown"] * z
            short = C["StackDisplayStyleGapMin" if shown else "StackGapMin"] * z - ((up - a.d) - (b.h - down))
            if short > 0:
                up, down = up + short / 2, down + short / 2
        else:
            up = max(C["FractionNumeratorDisplayStyleShiftUp" if shown else "FractionNumeratorShiftUp"] * z,
                     axis + thick / 2 + C["FractionNumDisplayStyleGapMin" if shown else "FractionNumeratorGapMin"] * z + a.d)
            down = max(C["FractionDenominatorDisplayStyleShiftDown" if shown else "FractionDenominatorShiftDown"] * z,
                       -axis + thick / 2 + C["FractionDenomDisplayStyleGapMin" if shown else "FractionDenominatorGapMin"] * z + b.h)
            out.marks.append(("rule", side, axis - thick / 2, width, thick, None, n))
        out.put(a, side + (width - a.w) / 2, up)
        out.put(b, side + (width - b.w) / 2, -down)
        return out

    def _root(self, n, style, z):
        C = self.C
        body = self.row(n.kids[0].kids, style | 1)
        thick, gap = C["RadicalRuleThickness"] * z, C["RadicalDisplayStyleVerticalGap" if style < _T else "RadicalVerticalGap"] * z
        need = max(body.h, 0.45 * z) + max(body.d, 0.0) + gap + thick
        sign = self.tall("√", need, z, n, centred=False)
        gap += max(0.0, sign.h + sign.d - need) / 2
        top = max(body.h, 0.45 * z) + gap + thick
        y, x, out = top - sign.h, 0.0, Box(h=-1e9, d=-1e9)
        if n.kids[1] is not None:
            index = self.row(n.kids[1].kids, _SS)
            x = max(0.0, C["RadicalKernBeforeDegree"] * z + index.w + C["RadicalKernAfterDegree"] * z)
            out.put(index, x - C["RadicalKernAfterDegree"] * z - index.w, y - sign.d + C["RadicalDegreeBottomRaisePercent"] * (sign.h + sign.d) + index.d)
        out.put(sign, x, y)
        right = max(mark_rect(m)[2] for m in sign.marks)
        out.marks.append(("rule", x + right - 0.02 * z, top - thick, sign.w - right + body.w + 0.08 * z, thick, None, n))
        out.put(body, x + sign.w)
        out.w, out.h = x + sign.w + body.w + 0.06 * z, max(out.h, top + C["RadicalExtraAscender"] * z)
        return out

    def _fence(self, n, style, z):
        return self.fenced(self.row(n.kids[0].kids, style), *n.opt, style, n)

    def fenced(self, body, left, right, style, n):
        z = self.em(style)
        axis = self.C["AxisHeight"] * z
        reach = 2 * max(body.h - axis, body.d + axis)
        need = max(0.901 * reach, reach - 0.5 * z)                        # TeX の \delimiterfactor と \delimitershortfall
        out = Box(h=-1e9, d=-1e9)
        for c in (left, None, right):
            b = body if c is None else self.tall(c, need, z, n) if c else Box(0.12 * z)
            if c == right and c is not None and body.italic:
                out.w += body.italic
            out.put(b, out.w)
            out.w += b.w
        return out

    def _accent(self, n, style, z):
        body = self.row(n.kids[0].kids, style | 1)
        C, out = self.C, Box(body.w, body.h, body.d, body.marks, body.italic, body.single, body.top)
        if n.text in ("overline", "underline"):
            thick, gap = C["OverbarRuleThickness"] * z, C["OverbarVerticalGap"] * z
            y = body.h + gap if n.text == "overline" else -body.d - gap - thick
            out.marks.append(("rule", 0.0, y, body.w + body.italic, thick, None, n))
            out.h, out.d = max(out.h, y + 2 * thick), max(out.d, -y + thick)
            return out
        sign = self.glyph(self.glyphs, self.glyphs.find(ACCENTS[n.text]), z, n)
        lift = max(0.0, body.h - C["AccentBaseHeight"] * z)
        out.put(sign, (body.top if body.top is not None and body.single else body.w / 2) - sign.top, lift)
        return out

    def _grid(self, n, style, z):
        """TeX の寸法: 行の間 12pt(字 10pt)、列の間は 2 × \\arraycolsep = 1em、cases は行 1.2 倍、aligned は行に 3pt 足す。"""
        lines, cases = n.text in ("aligned", "gathered"), n.text == "cases"
        inner = _D if lines else max(style, _T)
        z = self.em(inner)
        rows = [[self.row(c.kids, inner, "ord" if n.text == "aligned" and j % 2 else None) for j, c in enumerate(r)] for r in n.kids]
        columns = max(map(len, rows))
        widths = [max((r[j].w for r in rows if j < len(r)), default=0.0) for j in range(columns)]
        up, down = (1.008, 0.432) if cases else (0.84, 0.36)
        extra = 0.3 if lines else 0.0
        ys, y, low = [], 0.0, 0.0
        for i, r in enumerate(rows):
            h, d = max([b.h for b in r] + [up * z]), max([b.d for b in r] + [down * z])
            if i == 0:
                top = h
            else:
                y -= low + extra * z + h
            ys.append(y)
            low = d
        height = top - (y - low)
        shift = self.C["AxisHeight"] * z + height / 2 - top
        out, x = Box(h=-1e9, d=-1e9), 0.0
        for j in range(columns):
            for r, y in zip(rows, ys):
                if j < len(r):
                    free = widths[j] - r[j].w
                    out.put(r[j], x + (0.0 if cases or n.text == "aligned" and j % 2 else free if n.text == "aligned" else free / 2), y + shift)
            x += widths[j]
            if j < columns - 1:
                x += (0.0 if j % 2 == 0 else 1.0) * z if n.text == "aligned" else z
        out.w, out.h, out.d = x, top + shift, height - top - shift
        left, right = ENVIRONMENTS[n.text]
        return self.fenced(out, left, right, max(style, _T), n) if left or right else out

    def _script(self, n, style, z):
        C, (base, low, high) = self.C, n.kids
        b = self.row(base.kids, style) if base.kind == "row" else self.node(base, style)
        lo = None if low is None else self.row(low.kids, self.lower(style))
        hi = None if high is None else self.row(high.kids, self.upper(style))
        if has_limits(base) and (style < _T or base.opt == "limits"):
            return self.limits(b, lo, hi, z)
        out = Box(b.w, b.h, b.d, b.marks)
        up = down = right = 0.0
        if hi is not None:
            up = max(C["SuperscriptShiftUpCramped" if style % 2 else "SuperscriptShiftUp"] * z, 0.0 if b.single else b.h - C["SuperscriptBaselineDropMax"] * z,
                     hi.d + C["SuperscriptBottomMin"] * z)
        if lo is not None:
            down = max(C["SubscriptShiftDown"] * z, 0.0 if b.single else b.d + C["SubscriptBaselineDropMin"] * z, lo.h - C["SubscriptTopMax"] * z)
        if hi is not None and lo is not None:
            short = C["SubSuperscriptGapMin"] * z - ((up - hi.d) - (lo.h - down))
            if short > 0:
                rise = min(short, max(0.0, C["SuperscriptBottomMaxWithSubscript"] * z - (up - hi.d)))
                up, down = up + rise, down + short - rise
        def nearer(script, shift, corner, other):                        # OpenType: 2 つの高さで見て、寄せの少ない方
            m, k = (b.marks[-1] if b.single and b.marks else None), (script.marks[0] if script.marks else None)
            edge, far = (b.h, -script.d) if corner == "tr" else (-b.d, script.h)
            total = []
            for height in (shift + far, edge):                           # 元の字の基線から測った高さ
                v = 0.0
                if m is not None and m[0] == "glyph" and m[3] is self.glyphs:
                    v += self.glyphs.kern(m[4], corner, (height - m[2]) / m[5]) * m[5]
                if k is not None and k[0] == "glyph" and k[3] is self.glyphs:
                    v += self.glyphs.kern(k[4], other, (height - shift) / k[5]) * k[5]
                total.append(v)
            return max(total)

        sign = base.kind == "big"                                        # 大きい記号は、下の添字を傾きの分だけ左へ
        if hi is not None:
            x = b.w + (0.0 if sign else b.italic + nearer(hi, up, "tr", "bl"))
            out.put(hi, x, up)
            right = x + hi.w
        if lo is not None:
            x = b.w + (-b.italic if sign else nearer(lo, -down, "br", "tl"))
            out.put(lo, x, -down)
            right = max(right, x + lo.w)
        out.w = max(b.w, right + C["SpaceAfterScript"] * z)
        return out

    def limits(self, b, lo, hi, z):
        C = self.C
        width = max(x.w for x in (b, lo, hi) if x is not None)
        out = Box(width, h=-1e9, d=-1e9)
        out.put(b, (width - b.w) / 2)
        if hi is not None:
            out.put(hi, (width - hi.w) / 2 + b.italic / 2, b.h + max(C["UpperLimitGapMin"] * z + hi.d, C["UpperLimitBaselineRiseMin"] * z))
        if lo is not None:
            out.put(lo, (width - lo.w) / 2 - b.italic / 2, -b.d - max(C["LowerLimitGapMin"] * z + lo.h, C["LowerLimitBaselineDropMin"] * z))
        return out


def typeset(source, size=32.0, font_path=None):
    """The :class:`Box` of a formula (LaTeX or a tree)."""
    size = float(size)
    if not 1.0 <= size <= 2000.0:
        raise FormulaError("the size of the letters is 1 to 2000 pixels, not %g" % size)
    return Setter(size, font_path).row(parse(source).kids, _D)


# --------------------------------------------------------------------------- #
# Box -> picture, SVG
# --------------------------------------------------------------------------- #
def coverage(polygons, height, width):
    """Which share of each pixel lies inside the closed polygons (N x 2: x, y downwards)? Exact areas, no sampling."""
    a = np.concatenate([np.stack([p, np.roll(p, -1, axis=0)], axis=1) for p in polygons])
    x0, y0, x1, y1 = a[:, 0, 0], a[:, 0, 1], a[:, 1, 0], a[:, 1, 1]
    keep = y0 != y1
    x0, y0, x1, y1 = x0[keep], y0[keep], x1[keep], y1[keep]
    every = np.arange(len(x0))
    ids, ts = [every, every], [np.zeros(len(x0)), np.ones(len(x0))]
    for p, q in ((x0, x1), (y0, y1)):                                    # 画素の境で線を切る
        first, end = np.floor(np.minimum(p, q)).astype(np.int64) + 1, np.ceil(np.maximum(p, q)).astype(np.int64)
        count = np.maximum(end - first, 0)
        i = np.repeat(every, count)
        k = first[i] + np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
        ids.append(i)
        ts.append((k - p[i]) / (q[i] - p[i]))
    i, t = np.concatenate(ids), np.concatenate(ts)
    order = np.lexsort((t, i))
    i, t = i[order], t[order]
    s = np.flatnonzero(i[1:] == i[:-1])
    j, ta, tb = i[s], t[s], t[s + 1]
    dy = (tb - ta) * (y1 - y0)[j]
    xm, ym = x0[j] + (ta + tb) / 2 * (x1 - x0)[j], y0[j] + (ta + tb) / 2 * (y1 - y0)[j]
    c, r = np.clip(np.floor(xm).astype(np.int64), 0, width - 1), np.clip(np.floor(ym).astype(np.int64), 0, height - 1)
    f = xm - c
    cell = r * (width + 1) + c
    total = np.bincount(np.concatenate([cell, cell + 1]), np.concatenate([dy * (1 - f), dy * f]), height * (width + 1)).reshape(height, width + 1)
    return np.clip(np.abs(np.cumsum(total, axis=1)[:, :width]), 0.0, 1.0)


def frame(box, pad):
    """(left, top, width, height) of the picture: the box and everything that is drawn, with *pad* around it."""
    x0, y0, x1, y1 = box.ink()
    left, top = min(0.0, x0) - pad, max(box.h, y1) + pad
    return left, top, int(np.ceil(max(box.w, x1) + pad - left)), int(np.ceil(top + max(box.d, -y0) + pad))


def mark_coverage(m, left, top, steps=None):
    """(row, column, coverage) of one mark in the picture whose upper left corner is (*left*, *top*)."""
    x, y = m[1] - left, top - m[2]
    if m[0] == "rule":
        polygons = [np.array([(x, y - m[4]), (x + m[3], y - m[4]), (x + m[3], y), (x, y)])]
    else:
        z = m[5]
        polygons = [p * (z, -z) + (x, y) for p in _segments(*m[3].outline(m[4]), steps or (4 if z < 20 else 8 if z < 100 else 24))]
    if not polygons:
        return None
    q = np.concatenate(polygons)
    c0, r0 = np.floor(q.min(0)).astype(int)
    c1, r1 = np.ceil(q.max(0)).astype(int) + 1
    return r0, c0, coverage([p - (c0, r0) for p in polygons], r1 - r0, c1 - c0)


def raster(box, pad=4.0):
    """Coverage 0 to 1 of the formula, and the row of its baseline."""
    left, top, width, height = frame(box, pad)
    if width * height > MAX_PIXELS:
        raise FormulaError("the picture would have %d x %d pixels; at most %d million are drawn. Use a smaller size" % (width, height, MAX_PIXELS // 1_000_000))
    out = np.zeros((height, width))
    for m in box.marks:
        got = mark_coverage(m, left, top)
        if got is None:
            continue
        r, c, a = got
        a = a[max(0, -r):, max(0, -c):]
        r, c = max(r, 0), max(c, 0)
        part = out[r:r + a.shape[0], c:c + a.shape[1]]
        np.maximum(part, a[:part.shape[0], :part.shape[1]], out=part)
    return out, top


def _number(v):
    return ("%.3f" % v).rstrip("0").rstrip(".").replace("-0", "0") if abs(v) < 0.0005 else ("%.3f" % v).rstrip("0").rstrip(".")


def mark_path(m, left=0.0, top=0.0):
    """The outline of one mark as SVG path data (y downwards)."""
    x, y = m[1] - left, top - m[2]
    if m[0] == "rule":
        return "M%s %sh%sv%sh%sz" % tuple(map(_number, (x, y - m[4], m[3], m[4], -m[3])))
    ops, points = m[3].outline(m[4])
    points, out, i = points * (m[5], -m[5]) + (x, y), [], 0
    for op in ops.tolist():
        n = _TAKES[op]
        out.append("MLQCZ"[op] + " ".join(_number(v) for v in points[i:i + n].ravel().tolist()))
        i += n
    return "".join(out)


def svg(box, pad=4.0, color="#000000", background=None, title=""):
    """The formula as an SVG picture made of outlines only: no font is needed to show it."""
    from html import escape
    left, top, width, height = frame(box, pad)
    ground = '<rect width="%d" height="%d" fill="%s"/>' % (width, height, escape(background, quote=True)) if background else ""      # 100% は Qt が 100 と読む
    paths = "".join('<path d="%s"/>' % d for d in (mark_path(m, left, top) for m in box.marks) if d)
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img"><title>%s</title>%s<g fill="%s">%s</g></svg>'
            % (width, height, width, height, escape(title), ground, escape(color, quote=True), paths))
