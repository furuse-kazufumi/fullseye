# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A picture with its small windows as a report: HTML, Word and PowerPoint. No Qt, and no Office program is needed or started.

First comes the picture as it was seen, then every small window with its number: the enlarged place, the values as a real table that can be changed and
copied, and where the numbers come from. The report names no file, no person and no path; what is in it was written in a small window or seen.
"""
from __future__ import annotations

import base64
import io
import os

import formula_report as office
import numpy as np
from fullseye_view_chart_draw import pillow_width, to_pillow, to_svg
from fullseye_view_insets_files import png
from fullseye_view_insets_model import STATES, _reduced, on_board, wrap
from fullseye_view_insets_words import tr

ENDINGS = (".html", ".htm", ".docx", ".pptx")
PT = 12700                                                       # EMU of a point
_SIGN = {"ok": "\u2713", "ng": "\u2717", "warning": "\u26a0"}      # a tick, a cross, a triangle: not only a colour


def sections(insets, cut, lang="en"):
    """``[{"number", "title", "parts", "source"}]``; parts: ``("picture", png, (width, height) in points, note)``, ``("table", rows)``, ``("text", text)``."""
    done = []
    for inset in insets.seen:
        parts = []
        for block in inset["blocks"]:
            (kind, value), = block.items()
            if kind == "zoom":
                other = value.get("of")
                pixels = other["pixels"] if other else cut(*value["area"])
                h, w = pixels.shape[:2]
                less = max(1, -(-max(h, w) // 1200))
                if less > 1:
                    pixels = _reduced(pixels, less)
                factor = 1 if less > 1 else min(value["factor"] or 64, 64, max(1, 720 // max(h, w)))
                shown = on_board(np.repeat(np.repeat(pixels, factor, 0), factor, 1))
                notes = [tr("reduced: mean of %d x %d pixels") % (less, less)] if less > 1 else [tr("enlarged x%d, not smoothed") % factor]
                notes.append("x=%d, y=%d, %d × %d" % tuple(value["area"]))
                if other:
                    notes = [other["name"], *notes] + ([tr("black = %.6g, white = %.6g") % tuple(other["range"])] if other["range"] else [])
                scale = 230 / max(shown.shape[:2])
                parts.append(("picture", png(shown), (shown.shape[1] * scale, shown.shape[0] * scale), "; ".join(notes)))
            elif kind == "image":
                scale = min(.75, 230 / max(value.shape[:2]))
                parts.append(("picture", png(on_board(value)), (value.shape[1] * scale, value.shape[0] * scale), ""))
            elif kind == "scene":
                space = io.BytesIO()
                to_pillow(value if isinstance(value, list) else value.scene(), 2.0, lang).save(space, "PNG")
                scale = min(.75, 300 / max(value.size))
                parts.append(("picture", space.getvalue(), (value.size[0] * scale, value.size[1] * scale), ""))
            else:
                if kind == "table" and not any(state for _name, _value, _unit, state in value):
                    value = [row[:3] for row in value]            # nothing was judged: a table of two columns (see _cells)
                parts.append((kind, value))
        if inset.get("foreign"):
            parts.append(("text", "%s %s" % (_SIGN["warning"], tr("made for another picture"))))
        done.append({"number": inset["number"], "title": inset["title"], "parts": parts, "source": inset["source"]})
    return done


def _cells(row):
    """Name, value with unit, and — in a table with at least one judgement — the judgement as a sign with its word."""
    name, value, unit = row[:3]
    cells = name, " ".join(filter(None, (value, unit)))
    if len(row) == 3:
        return cells
    return *cells, "%s %s" % (_SIGN[row[3]], tr(STATES[row[3]])) if row[3] else ""


def _heading(one):
    return ("%d  %s" % (one["number"], one["title"])).strip()


def write(path, seen, scene, insets, cut, lang="en", families=None):
    """*seen*: the picture as in the window (uint8, RGB); *scene*: the same as a Scene, for HTML; *cut*: gives the pixels of a place."""
    found, ending = sections(insets, cut, lang), os.path.splitext(path)[1].lower()
    if ending in (".html", ".htm"):
        return office._write(path, _html(found, scene, lang, families).encode("utf-8"), ending)
    if ending == ".docx":
        return office._write(path, _docx(found, seen), ending)
    if ending == ".pptx":
        return office._write(path, _pptx(found, seen, lang), ending)
    raise ValueError("a report is %s, not %r" % (", ".join(ENDINGS), ending))


# --------------------------------------------------------------------------- #
# HTML
# --------------------------------------------------------------------------- #
def _html(found, scene, lang, families):
    esc, out = office._esc, []
    for one in found:
        rows = ["<h2>%s</h2>" % esc(_heading(one))]
        for part in one["parts"]:
            if part[0] == "picture":
                _kind, data, (w, h), note = part
                rows.append('<figure><img alt="%s" width="%d" height="%d" src="data:image/png;base64,%s">%s</figure>' % (
                    esc(note or one["title"]), round(w * 4 / 3), round(h * 4 / 3), base64.b64encode(data).decode("ascii"), "<figcaption>%s</figcaption>" % esc(note) if note else ""))
            elif part[0] == "table":
                rows.append("<table>%s</table>" % "".join(
                    "<tr>%s</tr>" % "".join(form % esc(c) for form, c in zip(('<th scope="row">%s</th>', '<td class="n">%s</td>', "<td>%s</td>"), _cells(r))) for r in part[1]))
            else:
                rows.append("<p>%s</p>" % esc(part[1]).replace("\n", "<br>"))
        if one["source"]:
            rows.append('<p class="s">%s</p>' % esc(tr("from %s") % one["source"]))
        out.append("<section>%s</section>" % "".join(rows))
    drawing = to_svg(scene, lang, **({"families": families} if families else {}), title=tr("The picture and its small windows"))
    return ('<!DOCTYPE html>\n<html lang="%s"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>%s</title><style>:root{color-scheme:light dark}'
            "body{font:16px/1.6 system-ui,sans-serif;margin:2em auto;max-width:75em;padding:0 1em}svg{max-width:100%%;height:auto}img{max-width:100%%;height:auto;image-rendering:pixelated}"
            "section{break-inside:avoid;border-top:1px solid #8888;margin-top:1.5em}h2{font-size:1.1em}figure{margin:.6em 0}figcaption,.s{font-size:.85em;opacity:.8}"
            "table{border-collapse:collapse}th,td{border:1px solid #8888;padding:.25em .7em;text-align:left;font-weight:400}.n{text-align:right;font-weight:600}</style></head>"
            "<body>%s%s</body></html>\n" % ({"zh": "zh-Hans", "tw": "zh-Hant"}.get(lang, lang), esc(tr("The picture and its small windows")), drawing, "".join(out)))


# --------------------------------------------------------------------------- #
# Word
# --------------------------------------------------------------------------- #
def _docx(found, seen):
    esc, media, links = office._esc, [], []

    def run(s, bold=False, size=21):
        lines = '</w:t><w:br/><w:t xml:space="preserve">'.join(map(esc, s.split("\n")))
        return '<w:r><w:rPr>%s<w:sz w:val="%d"/></w:rPr><w:t xml:space="preserve">%s</w:t></w:r>' % ("<w:b/>" if bold else "", size, lines) if s else ""

    def paragraph(inside, after=80, keep=False, right=False):
        return '<w:p><w:pPr>%s<w:spacing w:before="0" w:after="%d"/>%s</w:pPr>%s</w:p>' % ("<w:keepNext/>" if keep else "", after, '<w:jc w:val="right"/>' if right else "", inside)

    def picture(data, size, words):
        i = len(media) + 1
        media.append(("word/media/picture%d.png" % i, data))
        links.append(("rIdP%d" % i, "image", "media/picture%d.png" % i))
        w, h = (round(v * PT) for v in size)
        return ('<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="%d" cy="%d"/><wp:docPr id="%d" name="Picture %d" descr="%s"/>'
                '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="%d" name="picture%d.png"/>'
                '<pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="rIdP%d"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/>'
                '<a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>'
                % (w, h, i, i, esc(words), i, i, i, w, h))

    def table(rows):
        line = '<w:%s w:val="single" w:sz="4" w:space="0" w:color="999999"/>'
        wide, cell = (4000, 2800, 2200) if len(rows[0]) > 3 else (5000, 4000), '<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/></w:tcPr>%s</w:tc>'
        return ('<w:tbl><w:tblPr><w:tblW w:w="9000" w:type="dxa"/><w:tblBorders>%s</w:tblBorders><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>%s</w:tblGrid>%s</w:tbl>'
                % ("".join(line % s for s in ("top", "left", "bottom", "right", "insideH", "insideV")), "".join('<w:gridCol w:w="%d"/>' % w for w in wide),
                   "".join('<w:tr><w:trPr><w:cantSplit/></w:trPr>%s</w:tr>' % "".join(cell % (w, paragraph(run(text, k == 1), 20, right=k == 1)) for k, (w, text) in enumerate(zip(wide, _cells(row))))
                           for row in rows))) + paragraph("", 60)
    scale = min(480 / seen.shape[1], 620 / seen.shape[0])
    body = [paragraph(picture(png(seen), (seen.shape[1] * scale, seen.shape[0] * scale), tr("The picture and its small windows")), 160)]
    for one in found:
        body.append(paragraph(run(_heading(one), True, 24), 60, True))
        for part in one["parts"]:
            if part[0] == "picture":
                body.append(paragraph(picture(part[1], part[2], part[3] or one["title"]), 20, bool(part[3])))
                body.append(paragraph(run(part[3], size=17), 80) if part[3] else "")
            elif part[0] == "table":
                body.append(table(part[1]))
            else:
                body.append(paragraph(run(part[1])))
        if one["source"]:
            body.append(paragraph(run(tr("from %s") % one["source"], size=17), 160))
    return office._docx_parts(body, links) + media


# --------------------------------------------------------------------------- #
# PowerPoint
# --------------------------------------------------------------------------- #
def _broken(text, points, width, lang, bold=False):
    """How many lines each paragraph of *text* takes in a box of *width* EMU, as lists of its lines; rather too many than too few."""
    measure = pillow_width(lang)
    return [wrap(part, .9 * (width / PT - 8), points, measure, bold) for part in text.split("\n")]


def _cut(text, lines, count):
    """Where the first *count* of *lines* end in *text*: blanks at which a line was broken are in the text only."""
    at = 0
    for one in lines[:count]:
        at = text.index(one, at) + len(one)
    return at


def _pptx(found, seen, lang="en"):
    esc, media, slides = office._esc, [], []
    wide, high, edge = office._WIDE, office._HIGH, office._EDGE

    def paragraphs(text, size, bold=False):
        inside = "".join('<a:p>%s</a:p>' % ('<a:r><a:rPr lang="en-US" sz="%d"%s/><a:t>%s</a:t></a:r>' % (size, ' b="1"' if bold else "", esc(t)) if t else "") for t in text.split("\n"))
        return inside[len("<a:p>"):-len("</a:p>")]                # _shape puts the outer paragraph around it

    class Page:
        def __init__(self):
            self.shapes, self.links = [], [("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml")]
            slides.append(self)

        def text(self, text, x, y, w, h, size, bold=False, name="Text"):
            self.shapes.append(office._shape(len(self.shapes) + 2, name, x, y, w, h, paragraphs(text, size, bold), size=size, anchor="t", bold=bold))

        def picture(self, data, x, y, w, h, size, words):
            """As large as it fits into the box, its left upper corner in the corner; returns its height."""
            scale = min(w / size[0], h / size[1])
            w, h = round(size[0] * scale), round(size[1] * scale)
            media.append(("ppt/media/picture%d.png" % (len(media) + 1), data))
            self.links.append(("rId%d" % (len(self.links) + 1), "image", "../media/picture%d.png" % len(media)))
            number = len(self.shapes) + 2
            self.shapes.append('<p:pic><p:nvPicPr><p:cNvPr id="%d" name="Picture %d" descr="%s"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
                               '<p:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
                               '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>' % (number, number, esc(words), self.links[-1][0], round(x), round(y), w, h))
            return h

        def table(self, rows, heights, x, y, w):
            number = len(self.shapes) + 2
            line = "".join('<a:%s w="6350"><a:solidFill><a:srgbClr val="999999"/></a:solidFill></a:%s>' % (s, s) for s in ("lnL", "lnR", "lnT", "lnB"))

            def cell(text, k):
                return ('<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr algn="%s"/>%s</a:p></a:txBody><a:tcPr marL="60000" marR="60000" marT="30000" marB="30000" anchor="ctr">%s<a:noFill/></a:tcPr></a:tc>'
                        % ("r" if k == 1 else "l", '<a:r><a:rPr lang="en-US" sz="1400"%s/><a:t>%s</a:t></a:r>' % (' b="1"' if k == 1 else "", esc(text)) if text else '<a:endParaRPr lang="en-US" sz="1400"/>', line))
            self.shapes.append('<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="%d" name="Table %d"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
                               '<p:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></p:xfrm><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblPr/>'
                               '<a:tblGrid>%s</a:tblGrid>%s</a:tbl></a:graphicData></a:graphic></p:graphicFrame>'
                               % (number, number, x, y, w, sum(heights), "".join('<a:gridCol w="%d"/>' % round(w * p) for p in shares(rows[0])),
                                  "".join('<a:tr h="%d">%s</a:tr>' % (step, "".join(cell(t, k) for k, t in enumerate(_cells(r)))) for r, step in zip(rows, heights))))
            return sum(heights)
    step = 370000

    def shares(row):
        """The part of the width of each column."""
        return (.42, .33, .25) if len(row) > 3 else (.55, .45)

    def line(points):
        return round(points * 1.3 * PT)

    def row_height(row, w):
        """Of a table: a long name takes several lines."""
        return max(step, 60000 + line(14) * max(sum(map(len, _broken(t, 14, w * p, lang, True))) for t, p in zip(_cells(row), shares(row))))
    room = wide - 2 * edge, high - 2 * 300000
    scale = min(room[0] / seen.shape[1], room[1] / seen.shape[0])
    Page().picture(png(seen), (wide - seen.shape[1] * scale) / 2, (high - seen.shape[0] * scale) / 2, *room, seen.shape[1::-1], tr("The picture and its small windows"))
    half, top, low = (wide - 2 * edge) // 2 - 150000, 1000000, high - 500000
    for one in found:
        queues = [[p for p in one["parts"] if p[0] == "picture"], [p for p in one["parts"] if p[0] != "picture"]]
        titles = [t for t in _broken(_heading(one), 24, wide - 2 * edge, lang, True)[0]]      # one line; the whole of a longer one comes as text
        if len(titles) > 1:
            queues[1].insert(0, ("text", _heading(one)))
        for part in list(queues[0]):                             # a long note below a picture goes to the texts
            if len(_broken(part[3], 11, half, lang)[0]) > 1:
                queues[0][queues[0].index(part)] = (*part[:3], "")
                queues[1].append(("small", part[3]))
        if one["source"]:
            queues[1].append(("small", tr("from %s") % one["source"]))
        while True:                                              # what finds no room goes on the next slide
            page, only = Page(), not (queues[0] and queues[1])
            page.text(titles[0], edge, 350000, wide - 2 * edge, 500000, 2400, True, "Title")
            y = top
            for k in range(min(2, len(queues[0]))):
                _kind, data, size, note = queues[0].pop(0)
                share = (low - top) // min(2, k + 1 + len(queues[0])) if k == 0 else low - y
                y += page.picture(data, edge, y, 2 * half if only else half, share - 350000, size, note or one["title"])
                if note:
                    page.text(note, edge, y + 30000, 2 * half if only else half, 300000, 1100, name="Note")
                y += 380000
            x, w, y, first = (edge, 2 * half, top, True) if only else (edge + half + 300000, half, top, True)
            while queues[1] and not (only and page.links[1:]):
                kind, value = queues[1][0]
                if kind == "table":
                    heights, fits = [row_height(r, w) for r in value], 0
                    while fits < len(value) and y + sum(heights[:fits + 1]) <= low:
                        fits += 1
                    if not fits and first:                       # one row higher than a slide: its words as text
                        queues[1][0:1] = [("text", " ".join(_cells(value[0])))] + ([(kind, value[1:])] if value[1:] else [])
                        continue
                    if not fits:
                        break
                    y += page.table(value[:fits], heights[:fits], x, y, w) + 150000
                    if len(value) > fits:
                        queues[1][0] = (kind, value[fits:])
                        break
                else:
                    size = 1100 if kind == "small" else 1600
                    broken, free = _broken(value, size // 100, w, lang), (low - y - 60000) // line(size // 100)
                    taken, used = [], 0
                    while broken and used + len(broken[0]) <= free:                    # whole paragraphs, so they can still be changed as such
                        used += len(broken[0])
                        broken.pop(0)
                        taken.append(value.split("\n")[len(taken)])
                    rest = value.split("\n")[len(taken):]
                    if broken and not taken and first and free > 0:                   # one paragraph longer than a slide: cut between two lines
                        taken, used = [rest[0][:_cut(rest[0], broken[0], free)]], free
                        rest[0] = rest[0][len(taken[0]):].lstrip(" ")
                    if not taken:
                        break
                    page.text("\n".join(taken), x, y, w, used * line(size // 100) + 60000, size)
                    y += used * line(size // 100) + 140000
                    if rest:
                        queues[1][0] = (kind, "\n".join(rest))
                        break
                queues[1].pop(0)
                first = False
            if not (queues[0] or queues[1]):
                break
    parts = [part for i, page in enumerate(slides, 1) for part in office._slide(i, page.shapes, page.links)]
    return office._pptx_head(len(slides)) + parts + media
