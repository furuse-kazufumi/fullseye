# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Files with formulas for a report: Word and PowerPoint (the formulas can be edited there) and HTML (MathML).

数式の入った Word(.docx)・PowerPoint(.pptx)・HTML を作る。標準ライブラリと numpy だけで書き、python-docx などは要らない。

式は絵ではなく Office の数式(OMML)として入るので、開いて直せる。``pictures=True`` で、横に「こう見えるはず」の絵も置く。
Office の数式の見た目は Office が決めるので、字の形や空きは絵と少し違う。
"""
from __future__ import annotations

import html as _html
import os
import re
import struct
from defs_io import _open_temporary
import zipfile
import zlib

import numpy as np

import formula_set
import formula_tree
from formula_tree import FormulaError

_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG = "http://schemas.openxmlformats.org/package/2006"
_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R = _REL
_TYPE = "application/vnd.openxmlformats-officedocument."
_EM = 32.0                                                               # 絵を作る時の字の大きさ(画素)
MAX_FORMULAS = 200
MAX_CHARACTERS = 100_000                                                              # 1 つのファイルの式の字の合計


def png_bytes(coverage, color=(0, 0, 0)):
    """A PNG with a transparent ground: *coverage* 0 to 1 becomes the opacity of *color*."""
    a = np.round(np.clip(coverage, 0, 1) * 255).astype(np.uint8)
    rows = np.empty((a.shape[0], 1 + a.shape[1] * 4), np.uint8)
    rows[:, 0] = 0
    rows[:, 1:].reshape(*a.shape, 4)[..., :3] = color
    rows[:, 1:].reshape(*a.shape, 4)[..., 3] = a

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    head = struct.pack(">IIBBBBB", a.shape[1], a.shape[0], 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(rows.tobytes(), 6)) + chunk(b"IEND", b"")


class _Item:
    def __init__(self, given, font_path, pictures):
        caption, source = ("", given) if isinstance(given, (str, formula_tree.Node)) else given
        self.caption, self.tree = _clean(caption), formula_tree.parse(source)
        self.latex = formula_tree.latex(self.tree)
        self.png = None
        if pictures:
            cover, _ = formula_set.raster(formula_set.typeset(self.tree, _EM, font_path), 4)
            self.png, self.shape = png_bytes(cover), cover.shape


def _clean(text):
    """字だけ(XML に書けない制御文字は断る)。"""
    text = str(text)
    if any(ord(c) < 32 and c not in "\t\n" or 0xD800 <= ord(c) < 0xE000 or ord(c) in (0xFFFE, 0xFFFF) for c in text):
        raise FormulaError("a caption has a control character")
    return " ".join(text.split())


def _items(formulas, font_path, pictures):
    if isinstance(formulas, (str, formula_tree.Node)):
        formulas = [formulas]
    formulas = list(formulas)
    if not 1 <= len(formulas) <= MAX_FORMULAS:
        raise FormulaError("1 to %d formulas in one file, not %d" % (MAX_FORMULAS, len(formulas)))
    out, total = [], 0
    for i, given in enumerate(formulas, 1):
        text = given[-1] if isinstance(given, (tuple, list)) and given else given
        total += len(text) if isinstance(text, str) else 0
        if total > MAX_CHARACTERS:
            raise FormulaError("the formulas have more than %d characters in all; write several files" % MAX_CHARACTERS)
        try:
            out.append(_Item(given, font_path, pictures))
        except FormulaError as exc:
            raise FormulaError("formula %d: %s" % (i, exc)) from None
    return out


def _write(path, parts, ending):
    path = os.path.abspath(os.fspath(path))
    if os.path.splitext(path)[1].lower() != ending:
        raise ValueError("the name of the file must end in %s, not %r" % (ending, os.path.basename(path)))
    # 途中で失敗した時に、前のファイルを壊さない
    fd, part = _open_temporary(dir=os.path.dirname(path), suffix=ending + ".part")
    try:
        with os.fdopen(fd, "wb") as fh:
            if isinstance(parts, bytes):
                fh.write(parts)
            else:
                with zipfile.ZipFile(fh, "w", zipfile.ZIP_DEFLATED) as z:
                    for name, data in parts:
                        z.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
        os.replace(part, path)
    except BaseException:
        if os.path.exists(part):
            os.unlink(part)
        raise
    return path


def _types(overrides, more=""):
    rows = more + "".join('<Override PartName="%s" ContentType="%s"/>' % o for o in overrides)
    return (_XML + '<Types xmlns="%s/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>%s</Types>' % (_PKG, rows))


def _links(rows):
    return _XML + '<Relationships xmlns="%s/relationships">%s</Relationships>' % (
        _PKG, "".join('<Relationship Id="%s" Type="%s/%s" Target="%s"/>' % (i, _REL, kind, target) for i, kind, target in rows))


#: what XML 1.0 cannot hold, also not as a number: control characters, halves of surrogate pairs, two unused codes
_NO_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _esc(text):
    """For XML and HTML. A character that would make the whole file unreadable becomes a blank."""
    return _html.escape(_NO_XML.sub(" ", str(text)), quote=True)


def _fit(shape, em, width, height=None):
    """The size of a picture in EMU: letters of *em* points, but not wider than *width* (nor higher than *height*)."""
    scale = em * 12700 / _EM
    scale = min(scale, width / shape[1], *([height / shape[0]] if height else []))
    return round(shape[1] * scale), round(shape[0] * scale)


# --------------------------------------------------------------------------- #
# Word
# --------------------------------------------------------------------------- #
def _docx_parts(body, links=(), kinds=(), more=""):
    """The parts of a Word file (A4) around the paragraphs of *body*. *links*, *kinds*, *more*: relations and types of what the body refers to."""
    document = (_XML + '<w:document xmlns:w="%s" xmlns:m="%s" xmlns:r="%s" xmlns:a="%s" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
                'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:body>%s<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>'
                % (_W, formula_tree.OMML_NS, _R, _A, "".join(body)))
    styles = (_XML + '<w:styles xmlns:w="%s"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Yu Gothic"/><w:sz w:val="22"/></w:rPr></w:rPrDefault>'
              '</w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>' % _W)
    return [("[Content_Types].xml", _types([("/word/document.xml", _TYPE + "wordprocessingml.document.main+xml"), ("/word/styles.xml", _TYPE + "wordprocessingml.styles+xml"),
                                            *kinds], more)),
            ("_rels/.rels", _links([("rId1", "officeDocument", "word/document.xml")])), ("word/document.xml", document), ("word/styles.xml", styles),
            ("word/_rels/document.xml.rels", _links([("rIdS", "styles", "styles.xml"), *links]))]


def write_docx(path, formulas, title="", pictures=False, font_path=None):
    """Write a Word file; every formula is an equation that Word can edit.

    formulas: 式(LaTeX)か (見出し, 式) の並び。pictures: 各式の横に絵を置く。返す物は書いたファイルの絶対パス。
    """
    items = _items(formulas, font_path, pictures)

    def text(s, bold=False, size=21):
        if not s:
            return ""
        return '<w:r><w:rPr>%s<w:sz w:val="%d"/></w:rPr><w:t xml:space="preserve">%s</w:t></w:r>' % ("<w:b/>" if bold else "", size, _esc(s))

    def paragraph(inside, after=80):
        return '<w:p><w:pPr><w:spacing w:before="0" w:after="%d"/></w:pPr>%s</w:p>' % (after, inside)

    def equation(item):
        return ('<w:p><w:pPr><w:spacing w:before="60" w:after="60"/></w:pPr><m:oMathPara><m:oMathParaPr><m:jc m:val="left"/></m:oMathParaPr><m:oMath>%s</m:oMath></m:oMathPara></w:p>'
                % formula_tree.omml(item.tree))

    def drawing(i, item):
        w, h = _fit(item.shape, 11, 4600 * 635)
        return paragraph('<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="%d" cy="%d"/><wp:docPr id="%d" name="Formula %d" descr="%s"/>'
                         '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="%d" name="formula%d.png"/>'
                         '<pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="rIdP%d"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/>'
                         '<a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>'
                         % (w, h, i, i, _esc(item.latex), i, i, i, w, h), 60)

    body = [paragraph(text(_clean(title), True, 28), 200)] if title else []
    for i, item in enumerate(items, 1):
        if item.caption:
            body.append(paragraph('<w:r><w:rPr><w:b/><w:sz w:val="21"/></w:rPr><w:t xml:space="preserve">%s</w:t></w:r>' % _esc(item.caption), 40))
        if pictures:
            line = '<w:%s w:val="single" w:sz="4" w:space="0" w:color="BBBBBB"/>'
            cell = '<w:tc><w:tcPr><w:tcW w:w="4819" w:type="dxa"/><w:vAlign w:val="center"/></w:tcPr>%s</w:tc>'
            body.append('<w:tbl><w:tblPr><w:tblW w:w="9638" w:type="dxa"/><w:tblBorders>%s</w:tblBorders><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid><w:gridCol w:w="4819"/>'
                        '<w:gridCol w:w="4819"/></w:tblGrid><w:tr>%s%s</w:tr></w:tbl>' % ("".join(line % s for s in ("top", "left", "bottom", "right", "insideH", "insideV")),
                                                                                       cell % equation(item), cell % drawing(i, item)))
            body.append(paragraph("", 60))
        else:
            body.append(equation(item))
    links = [("rIdP%d" % i, "image", "media/formula%d.png" % i) for i, _ in enumerate(items, 1) if pictures]
    return _write(path, _docx_parts(body, links) + [("word/media/formula%d.png" % i, item.png) for i, item in enumerate(items, 1) if pictures], ".docx")


# --------------------------------------------------------------------------- #
# PowerPoint
# --------------------------------------------------------------------------- #
def _theme():
    colours = [("dk1", "000000"), ("lt1", "FFFFFF"), ("dk2", "1F2A37"), ("lt2", "EEF1F4"), ("accent1", "0A5FB4"), ("accent2", "C55A11"), ("accent3", "3C8D5A"), ("accent4", "B8860B"),
               ("accent5", "6A4C93"), ("accent6", "5B6770"), ("hlink", "0A5FB4"), ("folHlink", "6A4C93")]
    solid = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    font = '<a:latin typeface="Calibri"/><a:ea typeface="Yu Gothic"/><a:cs typeface=""/>'
    return (_XML + '<a:theme xmlns:a="%s" name="Plain"><a:themeElements><a:clrScheme name="Plain">%s</a:clrScheme><a:fontScheme name="Plain"><a:majorFont>%s</a:majorFont>'
            '<a:minorFont>%s</a:minorFont></a:fontScheme><a:fmtScheme name="Plain"><a:fillStyleLst>%s</a:fillStyleLst><a:lnStyleLst>%s</a:lnStyleLst><a:effectStyleLst>%s</a:effectStyleLst>'
            '<a:bgFillStyleLst>%s</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>'
            % (_A, "".join('<a:%s><a:srgbClr val="%s"/></a:%s>' % (n, c, n) for n, c in colours), font, font, solid * 3,
               "".join('<a:ln w="%d">%s</a:ln>' % (w, solid) for w in (6350, 12700, 19050)), "<a:effectStyle><a:effectLst/></a:effectStyle>" * 3, solid * 3))


_GROUP = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/>'
          '<a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')
_SPACES = 'xmlns:a="%s" xmlns:r="%s" xmlns:p="%s"' % (_A, _R, _P)
_WIDE, _HIGH, _EDGE = 12192000, 6858000, 457200


def _shape(number, name, x, y, w, h, body, fill="<a:noFill/>", size=2000, anchor="ctr", bold=False):
    return ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>%s</p:spPr><p:txBody><a:bodyPr wrap="square" lIns="45720" tIns="0" rIns="45720" bIns="0" anchor="%s"/>'
            '<a:lstStyle><a:lvl1pPr algn="l"><a:defRPr sz="%d"%s/></a:lvl1pPr></a:lstStyle><a:p>%s</a:p></p:txBody></p:sp>'
            % (number, _esc(name), x, y, w, h, fill, anchor, size, ' b="1"' if bold else "", body))


def _slide(number, shapes, links):
    """The two parts of one slide."""
    return [("ppt/slides/slide%d.xml" % number, _XML + '<p:sld %s><p:cSld><p:spTree>%s%s</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'
             % (_SPACES, _GROUP, "".join(shapes))),
            ("ppt/slides/_rels/slide%d.xml.rels" % number, _links(links))]


def _pptx_head(count, others=(), more=""):
    """The parts of a PowerPoint file around *count* slides. *others*, *more*: the types of what the slides refer to."""
    level = "".join('<a:lvl%dpPr><a:defRPr sz="1800"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/></a:defRPr></a:lvl%dpPr>' % (i, i)
                    for i in range(1, 10))
    master = (_XML + '<p:sldMaster %s><p:cSld><p:bg><p:bgPr><a:solidFill><a:schemeClr val="bg1"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>%s</p:spTree></p:cSld>'
              '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" '
              'folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle>%s</p:titleStyle><p:bodyStyle>%s</p:bodyStyle>'
              '<p:otherStyle>%s</p:otherStyle></p:txStyles></p:sldMaster>' % (_SPACES, _GROUP, level, level, level))
    layout = (_XML + '<p:sldLayout %s type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>%s</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'
              % (_SPACES, _GROUP))
    show = (_XML + '<p:presentation %s><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>%s</p:sldIdLst><p:sldSz cx="%d" cy="%d"/>'
            '<p:notesSz cx="6858000" cy="9144000"/><p:defaultTextStyle>%s</p:defaultTextStyle></p:presentation>'
            % (_SPACES, "".join('<p:sldId id="%d" r:id="rId%d"/>' % (255 + s, s + 2) for s in range(1, count + 1)), _WIDE, _HIGH, level))
    main = "presentationml."
    kinds = [("/ppt/presentation.xml", _TYPE + main + "presentation.main+xml"), ("/ppt/slideMasters/slideMaster1.xml", _TYPE + main + "slideMaster+xml"),
             ("/ppt/slideLayouts/slideLayout1.xml", _TYPE + main + "slideLayout+xml"), ("/ppt/theme/theme1.xml", _TYPE + "theme+xml")]
    kinds += [("/ppt/slides/slide%d.xml" % s, _TYPE + main + "slide+xml") for s in range(1, count + 1)]
    head = [("[Content_Types].xml", _types([*kinds, *others], more)), ("_rels/.rels", _links([("rId1", "officeDocument", "ppt/presentation.xml")])), ("ppt/presentation.xml", show),
            ("ppt/_rels/presentation.xml.rels", _links([("rId1", "slideMaster", "slideMasters/slideMaster1.xml"), ("rId2", "theme", "theme/theme1.xml")]
                                                       + [("rId%d" % (s + 2), "slide", "slides/slide%d.xml" % s) for s in range(1, count + 1)])),
            ("ppt/slideMasters/slideMaster1.xml", master),
            ("ppt/slideMasters/_rels/slideMaster1.xml.rels", _links([("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml"), ("rId2", "theme", "../theme/theme1.xml")])),
            ("ppt/slideLayouts/slideLayout1.xml", layout), ("ppt/slideLayouts/_rels/slideLayout1.xml.rels", _links([("rId1", "slideMaster", "../slideMasters/slideMaster1.xml")])),
            ("ppt/theme/theme1.xml", _theme())]
    return head


def write_pptx(path, formulas, title="", pictures=False, per_slide=4, font_path=None):
    """Write a PowerPoint file; every formula is an equation that PowerPoint 2010 and later can edit.

    古い版やほかのソフトでは、式の所に絵が出る(同じ場所の代わりの絵)。per_slide: 1 枚に並べる式の数(1〜8)。
    """
    if not isinstance(per_slide, (int, np.integer)) or isinstance(per_slide, bool) or not 1 <= per_slide <= 8:
        raise ValueError("per_slide is a whole number from 1 to 8, not %r" % (per_slide,))
    items, title = _items(formulas, font_path, True), _clean(title)
    slides = [items[i:i + per_slide] for i in range(0, len(items), per_slide)]
    parts, media = [], 0
    top = 900000 if title else 300000
    step = (_HIGH - top - 200000) // per_slide
    for s, group in enumerate(slides, 1):
        shapes, links, number = [], [("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml")], 1

        def run(t):
            return '<a:r><a:rPr lang="en-US"/><a:t>%s</a:t></a:r>' % _esc(t) if t else ""
        if title:
            number += 1
            shapes.append(_shape(number, "Title", _EDGE, 200000, _WIDE - 2 * _EDGE, 600000, run(title), size=2400, bold=True))
        for k, item in enumerate(group):
            y, media = top + k * step, media + 1
            high = 300000 if item.caption else 0
            if item.caption:
                number += 1
                shapes.append(_shape(number, "Caption %d" % media, _EDGE, y, _WIDE - 2 * _EDGE, high, run(item.caption), size=1400))
            width = (_WIDE - 2 * _EDGE) // (2 if pictures else 1) - 100000
            room = step - high - 100000
            links.append(("rId%d" % (len(links) + 1), "image", "../media/formula%d.png" % media))
            blip = '<a:blip r:embed="%s"/>' % links[-1][0]
            pw, ph = _fit(item.shape, 20, width, room)
            number += 1
            where = (number, "Formula %d" % media, _EDGE, y + high, width, room)
            math = ('<a14:m xmlns:a14="http://schemas.microsoft.com/office/drawing/2010/main"><m:oMathPara xmlns:m="%s"><m:oMathParaPr><m:jc m:val="left"/></m:oMathParaPr><m:oMath>%s</m:oMath>'
                    '</m:oMathPara></a14:m><a:endParaRPr lang="en-US" sz="2000"/>' % (formula_tree.OMML_NS, formula_tree.omml(item.tree, slides=True)))
            other = (number, "Formula %d" % media, _EDGE, y + high + (room - ph) // 2, pw, ph)
            shapes.append('<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"><mc:Choice xmlns:a14="http://schemas.microsoft.com/office/drawing/2010/main" '
                          'Requires="a14">%s</mc:Choice><mc:Fallback>%s</mc:Fallback></mc:AlternateContent>'
                          % (_shape(*where, math), _shape(*other, '<a:endParaRPr lang="en-US"/>', "<a:blipFill>%s<a:stretch><a:fillRect/></a:stretch></a:blipFill>" % blip)))
            if pictures:
                number += 1
                shapes.append('<p:pic><p:nvPicPr><p:cNvPr id="%d" name="Picture of formula %d" descr="%s"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
                              '<p:blipFill>%s<a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
                              '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
                              % (number, media, _esc(item.latex), blip, _WIDE // 2 + 100000, y + high + (room - ph) // 2, pw, ph))
            parts.append(("ppt/media/formula%d.png" % media, item.png))
        parts += _slide(s, shapes, links)
    return _write(path, _pptx_head(len(slides)) + parts, ".pptx")


# --------------------------------------------------------------------------- #
# HTML
# --------------------------------------------------------------------------- #
def html_page(formulas, title="", pictures=False, font_path=None):
    """One HTML page (a string) with the formulas as MathML; nothing is loaded from the net."""
    items, out = _items(formulas, font_path, False), []
    for item in items:
        row = formula_tree.mathml(item.tree)
        if pictures:
            row = '<div class="pair"><div>%s</div><div>%s</div></div>' % (
                row, formula_set.svg(formula_set.typeset(item.tree, 22, font_path), 4, "currentColor", title=item.latex))
        out.append("<figure>%s%s</figure>" % ("<figcaption>%s</figcaption>" % _esc(item.caption) if item.caption else "", row))
    title = _clean(title)
    return ('<!DOCTYPE html>\n<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>%s</title><style>:root{color-scheme:light dark}'
            'body{font:16px/1.6 system-ui,sans-serif;margin:2em auto;max-width:60em;padding:0 1em}figure{margin:1.2em 0;overflow-x:auto;overflow-y:hidden;padding:.4em 0}math{font-size:1.25em}'
            '.pair{display:grid;grid-template-columns:1fr 1fr;gap:1em;align-items:center}</style></head><body>%s%s</body></html>\n'
            % (_esc(title or "Formulas"), "<h1>%s</h1>" % _esc(title) if title else "", "".join(out)))


def write_html(path, formulas, title="", pictures=False, font_path=None):
    """Write :func:`html_page` to a file."""
    ending = ".htm" if os.path.splitext(os.fspath(path))[1].lower() == ".htm" else ".html"
    return _write(path, html_page(formulas, title, pictures, font_path).encode("utf-8"), ending)
