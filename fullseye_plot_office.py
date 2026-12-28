# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Charts as real Office charts: Excel (.xlsx), Word (.docx) and PowerPoint (.pptx). Standard library and NumPy.

What is written is a chart of Office (DrawingML), not a picture: its colours, words and numbers can be changed there. Word and PowerPoint keep
the numbers in a small workbook inside the file ("Edit data"). The limits are written as numbers: **when a value is changed there, the limits
and the marks stay as Fullseye has computed them.** Heat maps, contour lines and tree maps have no such chart in every version of Office: they are
pictures, and the text beside them says so; Excel gets their numbers in the sheet. The sentences below the chart (reasons, notes, formula) are plain text.
"""
from __future__ import annotations

import io
import math
import zipfile

import numpy as np

import formula_report as office
from formula_report import _A, _R, _TYPE, _XML, _esc, _links, _types

_C = "http://schemas.openxmlformats.org/drawingml/2006/chart"
_S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_BOOK = _TYPE + "spreadsheetml."
_XLSX = '<Default Extension="xlsx" ContentType="%ssheet"/>' % _BOOK
BLUE, ALERT, GREY, BLACK, BROWN = "0072B2", "C23B00", "6B6B6B", "222222", "B35C00"
MAX_POINTS = 32_000                                              # what Excel takes in one series of a chart


# --------------------------------------------------------------------------- #
# the sheet with the numbers
# --------------------------------------------------------------------------- #
def _letters(column):
    """0 -> A, 26 -> AA."""
    text, column = "", column + 1
    while column:
        column, rest = divmod(column - 1, 26)
        text = chr(65 + rest) + text
    return text


def _clean(text):
    return "".join(c for c in str(text) if c in "\t\n" or c >= " " and not 0xD800 <= ord(c) < 0xE000 and ord(c) not in (0xFFFE, 0xFFFF))


def _cell(place, value):
    if value is None or isinstance(value, (float, np.floating)) and not math.isfinite(value):
        return ""
    if isinstance(value, str):
        text = _clean(value)
        keep = ' xml:space="preserve"' if text != text.strip() else ""
        return '<c r="%s" t="inlineStr"><is><t%s>%s</t></is></c>' % (place, keep, _esc(text))
    return '<c r="%s"><v>%s</v></c>' % (place, repr(value.item() if isinstance(value, np.generic) else value))


def _sheet(columns, drawing=False):
    """One worksheet from ``[(title, values), ...]``."""
    count = max([len(v) for _t, v in columns], default=0)
    rows = ['<row r="1">%s</row>' % "".join(_cell(_letters(c) + "1", t) for c, (t, _v) in enumerate(columns))]
    for r in range(count):
        cells = "".join(_cell("%s%d" % (_letters(c), r + 2), v[r]) for c, (_t, v) in enumerate(columns) if r < len(v))
        rows.append('<row r="%d">%s</row>' % (r + 2, cells))
    return (_XML + '<worksheet xmlns="%s" xmlns:r="%s"><sheetFormatPr defaultRowHeight="15"/><cols><col min="1" max="%d" width="13" customWidth="1"/></cols><sheetData>%s</sheetData>%s'
            '</worksheet>' % (_S, _R, max(1, len(columns)), "".join(rows), '<drawing r:id="rId1"/>' if drawing else ""))


def _book(sheets, charts=()):
    """The parts of a workbook. *sheets*: ``[(name, columns)]``; *charts*: for each sheet a list of charts (XML), beside its columns."""
    kinds = [("/xl/workbook.xml", _BOOK + "sheet.main+xml"), ("/xl/styles.xml", _BOOK + "styles+xml")]
    parts, number = [], 0
    for s, (_name, columns) in enumerate(sheets, 1):
        mine = charts[s - 1] if s <= len(charts) else []
        parts.append(("xl/worksheets/sheet%d.xml" % s, _sheet(columns, bool(mine))))
        kinds.append(("/xl/worksheets/sheet%d.xml" % s, _BOOK + "worksheet+xml"))
        if not mine:
            continue
        frames, links = [], []
        for i, chart in enumerate(mine):
            number += 1
            left, top, wide, high = len(columns) - 1, 1 + sum(17 if len(mine) > 1 else 24 for _ in mine[:i]), 12, 16 if len(mine) > 1 else 23
            frames.append('<xdr:twoCellAnchor><xdr:from><xdr:col>%d</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>%d</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from><xdr:to><xdr:col>%d'
                          '</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>%d</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to><xdr:graphicFrame macro=""><xdr:nvGraphicFramePr>'
                          '<xdr:cNvPr id="%d" name="Chart %d"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr><xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>%s'
                          '</xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>' % (left, top, left + wide, top + high, i + 2, i + 1, _graphic("rId%d" % (i + 1))))
            if isinstance(chart, bytes):
                frames[-1] = _sheet_picture(chart, left, top, i + 1)
                links.append(("rId%d" % (i + 1), "image", "../media/chart%d.png" % number))
                parts.append(("xl/media/chart%d.png" % number, chart))
                continue
            links.append(("rId%d" % (i + 1), "chart", "../charts/chart%d.xml" % number))
            parts.append(("xl/charts/chart%d.xml" % number, chart))
            kinds.append(("/xl/charts/chart%d.xml" % number, _TYPE + "drawingml.chart+xml"))
        parts += [("xl/worksheets/_rels/sheet%d.xml.rels" % s, _links([("rId1", "drawing", "../drawings/drawing%d.xml" % s)])),
                  ("xl/drawings/drawing%d.xml" % s, _XML + '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" xmlns:a="%s" xmlns:r="%s">%s</xdr:wsDr>'
                   % (_A, _R, "".join(frames))),
                  ("xl/drawings/_rels/drawing%d.xml.rels" % s, _links(links))]
        kinds.append(("/xl/drawings/drawing%d.xml" % s, _TYPE + "drawing+xml"))
    count = len(sheets)
    book = (_XML + '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets></workbook>'
            % (_S, _R, "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (_esc(name), i, i) for i, (name, _c) in enumerate(sheets, 1))))
    styles = (_XML + '<styleSheet xmlns="%s"><fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill>'
              '<fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1">'
              '<xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
              '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>' % _S)
    return [("[Content_Types].xml", _types(kinds)), ("_rels/.rels", _links([("rId1", "officeDocument", "xl/workbook.xml")])), ("xl/workbook.xml", book),
            ("xl/_rels/workbook.xml.rels", _links([("rId%d" % i, "worksheet", "worksheets/sheet%d.xml" % i) for i in range(1, count + 1)]
                                                  + [("rId%d" % (count + 1), "styles", "styles.xml")])), ("xl/styles.xml", styles), *parts]


def _sheet_picture(data, column, row, number):
    """A PNG beside the numbers, in its own shape."""
    wide, high = _size(data)
    return ('<xdr:oneCellAnchor><xdr:from><xdr:col>%d</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>%d</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from><xdr:ext cx="%d" cy="%d"/>'
            '<xdr:pic><xdr:nvPicPr><xdr:cNvPr id="%d" name="Picture %d"/><xdr:cNvPicPr/></xdr:nvPicPr><xdr:blipFill><a:blip r:embed="rId%d"/><a:stretch><a:fillRect/></a:stretch>'
            '</xdr:blipFill><xdr:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr></xdr:pic><xdr:clientData/>'
            '</xdr:oneCellAnchor>' % (column, row, 7000000, 7000000 * high // wide, number + 1, number, number, 7000000, 7000000 * high // wide))


def _size(png):
    return int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")


def _zipped(parts):
    space = io.BytesIO()
    with zipfile.ZipFile(space, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts:
            z.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
    return space.getvalue()


# --------------------------------------------------------------------------- #
# the chart
# --------------------------------------------------------------------------- #
def _graphic(link):
    return ('<a:graphic xmlns:a="%s"><a:graphicData uri="%s"><c:chart xmlns:c="%s" xmlns:r="%s" r:id="%s"/></a:graphicData></a:graphic>' % (_A, _C, _C, _R, link))


def _line(colour, points=1.75, dash=None):
    if colour is None:
        return "<a:ln><a:noFill/></a:ln>"
    return '<a:ln w="%d" cap="flat"><a:solidFill><a:srgbClr val="%s"/></a:solidFill>%s<a:round/></a:ln>' % (
        round(points * 12700), colour, '<a:prstDash val="%s"/>' % dash if dash else "")


def _solid(colour):
    return '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>' % colour


def _marker(symbol, size=6, colour=BLUE):
    if symbol is None:
        return '<c:marker><c:symbol val="none"/></c:marker>'
    look = _line(colour, 1.5) if symbol == "x" else "<a:ln><a:noFill/></a:ln>"
    return '<c:marker><c:symbol val="%s"/><c:size val="%d"/><c:spPr>%s%s</c:spPr></c:marker>' % (symbol, size, "<a:noFill/>" if symbol == "x" else _solid(colour), look)


class _Table:
    """The columns of the sheet, and the references of a chart to them (with the values, so that a chart is seen without opening the sheet)."""

    def __init__(self, name):
        self.name, self.columns = name, []

    def add(self, title, values):
        self.columns.append((title, [v.item() if isinstance(v, np.generic) else v for v in values]))
        return len(self.columns) - 1

    def title(self, column):
        return ("<c:tx><c:strRef><c:f>'%s'!$%s$1</c:f><c:strCache><c:ptCount val=\"1\"/><c:pt idx=\"0\"><c:v>%s</c:v></c:pt></c:strCache></c:strRef></c:tx>"
                % (self.name, _letters(column), _esc(_clean(self.columns[column][0]))))

    def values(self, tag, column):
        values, letter = self.columns[column][1], _letters(column)
        words = any(isinstance(v, str) for v in values)
        points = "".join('<c:pt idx="%d"><c:v>%s</c:v></c:pt>' % (i, _esc(_clean(v)) if words else repr(v)) for i, v in enumerate(values)
                         if v is not None and not (isinstance(v, float) and not math.isfinite(v)))
        return ("<c:%s><c:%sRef><c:f>'%s'!$%s$2:$%s$%d</c:f><c:%sCache>%s<c:ptCount val=\"%d\"/>%s</c:%sCache></c:%sRef></c:%s>"
                % (tag, "str" if words else "num", self.name, letter, letter, len(values) + 1, "str" if words else "num",
                   "" if words else "<c:formatCode>General</c:formatCode>", len(values), points, "str" if words else "num", "str" if words else "num", tag))


def _words(text, size, bold=False, turn=False, colour=BLACK):
    return ('<c:title><c:tx><c:rich><a:bodyPr%s/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="%d" b="%d"/></a:pPr><a:r><a:rPr lang="en-US" sz="%d" b="%d">%s</a:rPr><a:t>%s</a:t></a:r></a:p>'
            '</c:rich></c:tx><c:overlay val="0"/></c:title>' % (' rot="-5400000" vert="horz"' if turn else "", size, bold, size, bold, _solid(colour), _esc(_clean(text))))


def _axis(kind, own, other, place, title="", low=None, high=None, hidden=False, grid=False, skip=None, between=None, turn=False, number_format="General", crosses=None,
          down=False):
    """One axis; the order of its parts is prescribed by the format."""
    out = ['<c:axId val="%d"/><c:scaling><c:orientation val="%s"/>%s%s</c:scaling><c:delete val="%d"/><c:axPos val="%s"/>' % (
        own, "maxMin" if down else "minMax", "" if high is None else '<c:max val="%r"/>' % float(high), "" if low is None else '<c:min val="%r"/>' % float(low), hidden, place)]
    if grid:
        out.append("<c:majorGridlines><c:spPr>%s</c:spPr></c:majorGridlines>" % _line("D9D9D9", 0.75))
    if title:
        out.append(_words(title, 1000, turn=turn))
    out.append('<c:numFmt formatCode="%s" sourceLinked="0"/><c:majorTickMark val="out"/><c:minorTickMark val="none"/><c:tickLblPos val="low"/><c:spPr>%s</c:spPr>'
               '<c:crossAx val="%d"/><c:crosses val="%s"/>' % (_esc(number_format), _line("8C8C8C", 0.75), other, crosses or ("min" if kind == "catAx" else "autoZero")))
    if kind == "catAx":
        out.append('<c:auto val="0"/><c:lblAlgn val="ctr"/><c:lblOffset val="100"/>%s<c:noMultiLvlLbl val="1"/>' % (
            '<c:tickLblSkip val="%d"/><c:tickMarkSkip val="%d"/>' % (skip, skip) if skip and skip > 1 else ""))
    else:
        out.append('<c:crossBetween val="%s"/>' % (between or "between"))
    return "<c:%s>%s</c:%s>" % (kind, "".join(out), kind)


def _space(title, area, legend=True, leave=(), linked=True):
    """The whole chart part. *leave*: series that the legend does not name; *linked*: the numbers are in the workbook inside the file (rId1)."""
    names = "".join('<c:legendEntry><c:idx val="%d"/><c:delete val="1"/></c:legendEntry>' % i for i in leave)
    return (_XML + '<c:chartSpace xmlns:c="%s" xmlns:a="%s" xmlns:r="%s"><c:date1904 val="0"/><c:roundedCorners val="0"/><c:chart>%s<c:autoTitleDeleted val="0"/><c:plotArea><c:layout/>%s'
            '</c:plotArea>%s<c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/></c:chart><c:spPr>%s<a:ln><a:noFill/></a:ln></c:spPr><c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr>'
            '<a:defRPr sz="1000"/></a:pPr><a:endParaRPr lang="en-US"/></a:p></c:txPr>%s</c:chartSpace>'
            % (_C, _A, _R, _words(title, 1200, True), area, '<c:legend><c:legendPos val="b"/>%s<c:overlay val="0"/></c:legend>' % names if legend else "", _solid("FFFFFF"),
               '<c:externalData r:id="rId1"><c:autoUpdate val="0"/></c:externalData>' if linked else ""))


def _control(plot, name, lang):
    """The sheet and a function that makes the charts (one for each panel) of a control chart."""
    from fullseye_plot_draw import heading, quantity_text
    from fullseye_plot_words import word
    fig, table, count = plot.fig, _Table(name), plot.fig["count"]
    if count > MAX_POINTS:
        raise ValueError("an Office chart takes at most %d points, this one has %d; save it as .svg or .png" % (MAX_POINTS, count))
    where = table.add(word(fig["x"], lang), fig["names"] or list(range(1, count + 1)))
    drawn = []
    for panel in fig["panels"]:
        label = quantity_text(plot, lang) if panel["name"] == "value" else word(panel.get("axis") or panel["name"], lang) + (" [%s]" % plot.unit if plot.unit else "")
        series = []
        for level in panel["levels"]:
            column = table.add(level["name"] or "0", np.broadcast_to(np.asarray(level["at"], np.float64), (count,)).copy())
            series.append((column, _line(GREY, 1) if level["role"] == "centre" else _line(ALERT, 1.5, "dash"), _marker(None), ""))
        flagged = []                                             # one series for each side: both sums may be outside at the same point
        for mark in panel["marks"]:
            second = mark["name"] == "sum below"
            text = label if mark["name"] == "value" and mark["shape"] == "points" else word(mark["name"], lang)
            column, colour = table.add(text, mark["y"]), BROWN if second else BLUE
            if mark["shape"] == "crosses":
                series.append((column, _line(None), _marker("x", 6, GREY), ""))
                continue
            series.append((column, _line(colour), _marker("square" if second else "circle", 6 if count <= 60 else 3, colour), ""))
            flagged += [np.where(mark["flags"] != 0, mark["y"], np.nan)] if (mark["flags"] != 0).any() else []
        for one in flagged:                                      # another shape and the number of the point beside it
            names = ('<c:dLbls><c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr><c:dLblPos val="t"/><c:showLegendKey val="0"/><c:showVal val="0"/><c:showCatName val="1"/>'
                     '<c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbls>')
            series.append((table.add(word("marked", lang), one), _line(None), _marker("diamond", 10, ALERT), names))
        drawn.append((label, series))

    def make(linked):
        out = []
        for i, (label, series) in enumerate(drawn):
            rows = "".join('<c:ser><c:idx val="%d"/><c:order val="%d"/>%s<c:spPr>%s</c:spPr>%s%s%s%s<c:smooth val="0"/></c:ser>' % (
                n, n, table.title(column), look, marker, labels, table.values("cat", where), table.values("val", column)) for n, (column, look, marker, labels) in enumerate(series))
            area = ('<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>%s<c:marker val="1"/><c:axId val="101"/><c:axId val="102"/></c:lineChart>' % rows
                    + _axis("catAx", 101, 102, "b", word(fig["x"], lang) if i == len(drawn) - 1 else "", skip=max(1, math.ceil(count / 20)))
                    + _axis("valAx", 102, 101, "l", label, grid=True, turn=True))
            out.append(_space(heading(plot, lang) if i == 0 else label, area, linked=linked))
        return out
    return table, make


def _histogram(plot, name, lang):
    """Bars with a second, exact horizontal axis on which the curves and the limits stand (bars alone know only their order)."""
    from fullseye_plot_draw import View, heading, quantity_text
    from fullseye_plot_words import word
    table, panel = _Table(name), plot.fig["panels"][0]
    bars, curves = panel["marks"][0], panel["marks"][1:]
    # bars that are empty at both ends make room for the curves and the limits
    edges, counts, flags = bars["edges"], bars["y"], bars["flags"]
    low, high = View(plot).full()
    wide = float(np.median(np.diff(edges)))
    before, after = (max(0, math.ceil(v / wide - 0.2)) for v in (edges[0] - low, high - edges[-1]))      # the ends of a curve may be cut, no line may
    ends = [lv["at"] for lv in panel["levels"]] or [edges[0]]
    before, after = max(before, math.ceil((edges[0] - min(ends)) / wide - 1e-9)), max(after, math.ceil((max(ends) - edges[-1]) / wide - 1e-9))
    if before + after + counts.size > 10_000:                    # never without the limit that the chart is about
        raise ValueError("the limits are too far from the values for the bars of an Office chart (%d would be needed); pass fewer bins= or save it as .svg or .png"
                         % (before + after + counts.size))
    edges = np.r_[edges[0] - wide * np.arange(before, 0, -1), edges, edges[-1] + wide * np.arange(1, after + 1)]
    edges[0], edges[-1] = min(edges[0], *ends), max(edges[-1], *ends)            # the last bit of a line that stands on a border
    counts, flags = np.pad(counts, (before, after)), np.pad(flags, (before, after))
    low, high = float(edges[0]), float(edges[-1])
    steps = max(0, min(9, 1 - math.floor(math.log10(wide))))
    names = table.add("%s, %s" % (quantity_text(plot, lang), word("from - to", lang)), ["%.*f - %.*f" % (steps, a, steps, b) for a, b in zip(edges[:-1], edges[1:])])
    column = table.add(word("count", lang), counts)
    top = 1.08 * max(float(counts.max()), *(float(c["y"].max()) for c in curves))
    top = float("%.2g" % top)
    lines = []
    for curve, look in zip(curves, (_line(BLACK, 1.5, "dash"), _line(BROWN, 1.75))):
        keep = (curve["x"] >= low) & (curve["x"] <= high)
        x = table.add("x", curve["x"][keep])
        lines.append((x, table.add(word(curve["name"], lang), curve["y"][keep]), look, ""))
    for level in panel["levels"]:
        x = table.add(word(level["name"], lang) + " x", [level["at"], level["at"]])
        y = table.add("%s %s" % (word(level["name"], lang), View._level_text(level["at"], (low, high), _Plain(lang))), [0.0, top])
        look = {"spec": _line(ALERT, 2.25), "target": _line(BLACK, 1.5, "sysDot"), "centre": _line(GREY, 1.25, "lgDashDot")}[level["role"]]
        label = ('<c:dLbls><c:dLbl><c:idx val="1"/><c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr><c:dLblPos val="%s"/><c:showLegendKey val="0"/><c:showVal val="0"/><c:showCatName val="0"/>'
                 '<c:showSerName val="1"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbl><c:showLegendKey val="0"/><c:showVal val="0"/><c:showCatName val="0"/>'
                 '<c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbls>' % ("t" if level["role"] == "spec" else "r"))
        lines.append((x, y, look, label if level["role"] == "spec" else ""))

    def make(linked):
        points = "".join('<c:dPt><c:idx val="%d"/><c:invertIfNegative val="0"/><c:bubble3D val="0"/><c:spPr><a:pattFill prst="wdUpDiag"><a:fgClr><a:srgbClr val="%s"/></a:fgClr><a:bgClr>'
                         '<a:srgbClr val="FFFFFF"/></a:bgClr></a:pattFill>%s</c:spPr></c:dPt>' % (i, ALERT, _line(ALERT, 1.25)) for i in np.nonzero(flags)[0])
        first = ('<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:varyColors val="0"/><c:ser><c:idx val="0"/><c:order val="0"/>%s<c:spPr>%s%s</c:spPr>'
                 '<c:invertIfNegative val="0"/>%s%s%s</c:ser><c:gapWidth val="0"/><c:axId val="101"/><c:axId val="102"/></c:barChart>'
                 % (table.title(column), _solid("7FB8D8"), _line("FFFFFF", 0.75), points, table.values("cat", names), table.values("val", column)))
        second = "".join('<c:ser><c:idx val="%d"/><c:order val="%d"/>%s<c:spPr>%s</c:spPr>%s%s%s%s<c:smooth val="0"/></c:ser>' % (
            i, i, table.title(y), look, _marker(None), label, table.values("xVal", x), table.values("yVal", y)) for i, (x, y, look, label) in enumerate(lines, 1))
        area = (first + '<c:scatterChart><c:scatterStyle val="lineMarker"/><c:varyColors val="0"/>%s<c:axId val="103"/><c:axId val="104"/></c:scatterChart>' % second
                + _axis("catAx", 101, 102, "b", hidden=True)
                + _axis("valAx", 102, 101, "l", word("count", lang), 0.0, top, grid=True, turn=True)
                + _axis("valAx", 103, 104, "b", quantity_text(plot, lang), low, high, between="midCat")
                + _axis("valAx", 104, 103, "r", "", 0.0, top, hidden=True, between="midCat"))
        return [_space(heading(plot, lang), area, linked=linked)]
    return table, make


def _pareto(plot, name, lang):
    """Bars, and the cumulative share as a line on the axis at the right; 100 % stands as high as the whole sum."""
    from fullseye_plot_draw import heading
    from fullseye_plot_words import word
    table, mark = _Table(name), plot.fig["panels"][0]["marks"][0]
    names = plot.fig["names"][:-1] + [word("others", lang)] if mark["rest"] else plot.fig["names"]
    where = table.add(word("category", lang), names)
    label = word(plot.fig["panels"][0]["name"], lang) + (" [%s]" % plot.unit if plot.unit and not mark["whole"] else "")
    bars, line = table.add(label, mark["y"]), table.add(word("cumulative", lang) + " %", mark["share"])

    def make(linked):
        area = ('<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:varyColors val="0"/><c:ser><c:idx val="0"/><c:order val="0"/>%s<c:spPr>%s</c:spPr><c:invertIfNegative val="0"/>%s%s%s'
                '</c:ser><c:gapWidth val="11"/><c:axId val="101"/><c:axId val="102"/></c:barChart>'
                % (table.title(bars), _solid("7FB8D8"), _LABELS % ("outEnd", 1), table.values("cat", where), table.values("val", bars))
                + '<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/><c:ser><c:idx val="1"/><c:order val="1"/>%s<c:spPr>%s</c:spPr>%s%s%s<c:smooth val="0"/></c:ser><c:marker val="1"/>'
                '<c:axId val="103"/><c:axId val="104"/></c:lineChart>' % (table.title(line), _line(BROWN), _marker("square", 6, BROWN), table.values("cat", where), table.values("val", line))
                + _axis("catAx", 101, 102, "b") + _axis("valAx", 102, 101, "l", label, 0.0, mark["total"], grid=True, turn=True)
                + _axis("catAx", 103, 104, "b", hidden=True) + _axis("valAx", 104, 103, "r", "%", 0.0, 100.0, turn=True, crosses="max"))
        return [_space(heading(plot, lang), area, linked=linked)]
    return table, make


_LABELS = ('<c:dLbls><c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr><c:dLblPos val="%s"/><c:showLegendKey val="0"/><c:showVal val="%d"/><c:showCatName val="0"/><c:showSerName val="0"/>'
           '<c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbls>')


def _groups(plot, name, lang):
    """Boxes (the bars between the first and the last line of a line chart, the whiskers its high-low lines) or means with error bars; single
    values and limits stand on a second pair of axes with the same scale."""
    from fullseye_plot_draw import View, heading, quantity_text
    from fullseye_plot_words import word
    table, panel = _Table(name), plot.fig["panels"][0]
    mark, count, box = panel["marks"][0], plot.fig["count"], plot.kind == "box"
    where = table.add(word("group", lang), plot.fig["names"])
    label = quantity_text(plot, lang, panel["name"])
    a, b = View(plot)._range(panel, 0.08)
    step = 10.0 ** math.floor(math.log10((b - a) / 2))
    low, high = (round(f(v / step) * step, 1 - round(math.log10(step))) for f, v in ((math.floor, a), (math.ceil, b)))
    table.add("n", mark["n"])
    series = []
    if box:
        whole = mark["boxed"]                                    # the bars reach from the first series to the last, the lines from the lowest to the highest
        for key, text, sign in (("q1", "25 %", None), ("low", word("box", lang) + ": min", None), ("y", word("median", lang), "dash"), ("mean", word("mean", lang), "x"),
                                ("high", word("box", lang) + ": max", None), ("q3", "75 %", None)):
            series.append((table.add(text, np.where(whole, mark[key], np.nan)), _marker(sign, 12 if sign == "dash" else 7, BLACK), ""))
    else:
        half = table.add("±", mark["half"])
        bars = ('<c:errBars><c:errDir val="y"/><c:errBarType val="both"/><c:errValType val="cust"/><c:noEndCap val="0"/>%s%s<c:spPr>%s</c:spPr></c:errBars>'
                % (table.values("plus", half), table.values("minus", half), _line(BLACK, 1.75)))
        series.append((table.add(word("mean", lang), mark["y"]), _marker("circle", 9, BLUE), bars))
    second = []
    rows = mark["shown"]
    if rows.size:
        shift = 0.0 if box else 0.25
        for text, keep, sign in ((word("value", lang), ~mark["bad"][rows], _marker("circle", 4, GREY)), (word("marked", lang), mark["bad"][rows], _marker("diamond", 9, ALERT))):
            if keep.any():
                x = table.add("x", mark["of"][rows[keep]] + 1.0 + shift)
                second.append((x, table.add(text, plot.values[rows[keep]]), _line(None), sign))
    for level in panel["levels"]:
        x = table.add(level["name"] + " x", [0.5, count + 0.5])
        y = table.add("%s %s" % (level["name"], View._level_text(level["at"], (low, high), _Plain(lang))), [level["at"]] * 2)
        second.append((x, y, _line(GREY, 1.25, "sysDot") if level["role"] == "centre" else _line(ALERT, 2), _marker(None)))

    def make(linked):
        first = "".join('<c:ser><c:idx val="%d"/><c:order val="%d"/>%s<c:spPr>%s</c:spPr>%s%s%s%s<c:smooth val="0"/></c:ser>' % (
            i, i, table.title(c), _line(None), sign, more, table.values("cat", where), table.values("val", c)) for i, (c, sign, more) in enumerate(series))
        paint = "<c:spPr>%s%s</c:spPr>" % (_solid("A9CFE5"), _line(BLACK, 1.25))
        area = ('<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>%s%s<c:marker val="1"/><c:axId val="101"/><c:axId val="102"/></c:lineChart>' % (
            first, '<c:hiLowLines><c:spPr>%s</c:spPr></c:hiLowLines><c:upDownBars><c:gapWidth val="80"/><c:upBars>%s</c:upBars><c:downBars>%s</c:downBars></c:upDownBars>'
            % (_line(BLACK, 1.25), paint, paint) if box else ""))
        if second:
            area += '<c:scatterChart><c:scatterStyle val="lineMarker"/><c:varyColors val="0"/>%s<c:axId val="103"/><c:axId val="104"/></c:scatterChart>' % "".join(
                '<c:ser><c:idx val="%d"/><c:order val="%d"/>%s<c:spPr>%s</c:spPr>%s%s%s<c:smooth val="0"/></c:ser>' % (
                    i, i, table.title(y), look, sign, table.values("xVal", x), table.values("yVal", y)) for i, (x, y, look, sign) in enumerate(second, len(series)))
        area += _axis("catAx", 101, 102, "b") + _axis("valAx", 102, 101, "l", label, low, high, grid=True, turn=True)
        if second:
            area += (_axis("valAx", 103, 104, "b", "", 0.5, count + 0.5, hidden=True, between="midCat")
                     + _axis("valAx", 104, 103, "r", "", low, high, hidden=True, between="midCat"))
        leave = (0, 1, 4, 5) if box else ()
        return [_space(heading(plot, lang), area, linked=linked, leave=leave)]
    return table, make


COLOURS = (BLUE, BROWN, "00795A", "A8447F", "7A6A00", "C23B00", "3D50C8", "555555")
SIGNS = ("circle", "square", "diamond", "triangle")


def _paint(i, light=False):
    """The filling of series *i*: every second one has strokes, as in the drawing."""
    colour = COLOURS[i % len(COLOURS)]
    if i % 2:
        return ('<a:pattFill prst="wdUpDiag"><a:fgClr><a:srgbClr val="FFFFFF"/></a:fgClr><a:bgClr><a:srgbClr val="%s"/></a:bgClr></a:pattFill>' % colour)
    return '<a:solidFill><a:srgbClr val="%s"><a:alpha val="70000"/></a:srgbClr></a:solidFill>' % colour


def _many(plot, name, lang):
    """Bars, areas, radar, two scales: one series for each column of the table."""
    from fullseye_plot_draw import heading, quantity_text
    from fullseye_plot_words import word
    fig, kind, o = plot.fig, plot.kind, plot.options
    table, (rows, columns) = _Table(name), fig["cells"].shape
    where = table.add(word("row", lang), fig["names"])
    label = quantity_text(plot, lang)
    shown = fig["cells"]
    if kind == "area":                                           # a row with a gap has no area at all, here as in the drawing
        shown = np.where(np.isnan(shown).any(1, keepdims=True), np.nan, shown)
    series = [table.add(s or label, shown[:, i]) for i, s in enumerate(fig["series"])]
    if not np.array_equal(shown, fig["cells"], equal_nan=True):                 # what was measured there stands beside it
        for i, s in enumerate(fig["series"]):
            table.add("%s (%s)" % (s or label, word("value", lang)), fig["cells"][:, i])
    second = [i for i, s in enumerate(fig["series"]) if s in o.get("second", ())] if kind == "combo" else []
    first = [i for i in range(columns) if i not in second]
    stacked, flat = o.get("stacked"), bool(o.get("horizontal"))

    def one(i, look, more="", tail=""):
        return '<c:ser><c:idx val="%d"/><c:order val="%d"/>%s<c:spPr>%s</c:spPr>%s%s%s%s</c:ser>' % (
            i, i, table.title(series[i]), look, more, table.values("cat", where), table.values("val", series[i]), tail)

    def lines(chosen, tag, own, other, smooth):
        return "".join(one(i, _line(COLOURS[i % 8], 2.25), _marker(SIGNS[i % 4], 7, COLOURS[i % 8]), smooth) for i in chosen)

    def make(linked):
        skip = max(1, math.ceil(rows / 30))
        if kind == "radar":
            area = ('<c:radarChart><c:radarStyle val="marker"/><c:varyColors val="0"/>%s<c:axId val="101"/><c:axId val="102"/></c:radarChart>' % lines(range(columns), "radar", 101, 102, "")
                    + _axis("catAx", 101, 102, "b", grid=True) + _axis("valAx", 102, 101, "l", low=0.0, grid=True))
            return [_space(heading(plot, lang), area, columns > 1, linked=linked)]
        if kind == "area":
            area = ('<c:areaChart><c:grouping val="%s"/><c:varyColors val="0"/>%s<c:axId val="101"/><c:axId val="102"/></c:areaChart>'
                    % ("stacked" if columns > 1 else "standard", "".join(one(i, _paint(i)) for i in range(columns)))
                    + _axis("catAx", 101, 102, "b", skip=skip) + _axis("valAx", 102, 101, "l", label, grid=True, turn=True, between="midCat"))
            return [_space(heading(plot, lang), area, columns > 1, linked=linked)]
        grouping = "percentStacked" if stacked == "percent" else "stacked" if stacked else "clustered"
        labels = "" if len(first) * rows > 60 or kind == "combo" else _LABELS % ("ctr" if stacked else "outEnd", 1)
        bars = "".join(one(i, _paint(i), '<c:invertIfNegative val="0"/>' + labels) for i in first)
        area = ('<c:barChart><c:barDir val="%s"/><c:grouping val="%s"/><c:varyColors val="0"/>%s<c:gapWidth val="%d"/>%s<c:axId val="101"/><c:axId val="102"/></c:barChart>'
                % ("bar" if flat else "col", grouping, bars, 25 if stacked or len(first) == 1 else 40, '<c:overlap val="100"/>' if stacked else ""))
        if kind == "combo":
            area += ('<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>%s<c:marker val="1"/><c:axId val="103"/><c:axId val="104"/></c:lineChart>'
                     % lines(second, "line", 103, 104, '<c:smooth val="0"/>'))
            names = [", ".join(fig["series"][i] for i in part) for part in (first, second)]
            sides = _two_scales(plot)
            area += (_axis("catAx", 101, 102, "b", skip=skip) + _axis("valAx", 102, 101, "l", names[0] + (" [%s]" % plot.unit if plot.unit else ""), *sides[0], grid=True, turn=True)
                     + _axis("catAx", 103, 104, "b", hidden=True) + _axis("valAx", 104, 103, "r", names[1], *sides[1], turn=True, crosses="max"))
        else:
            # laid down: the first row at the top, so the axis runs downwards and the numbers cross it at its far end
            shown = word("share", lang) if stacked == "percent" else label
            area += (_axis("catAx", 101, 102, "l" if flat else "b", skip=skip, down=flat)
                     + _axis("valAx", 102, 101, "b" if flat else "l", shown, grid=True, turn=not flat, crosses="max" if flat else None,
                             number_format="0%" if stacked == "percent" else "General"))
        return [_space(heading(plot, lang), area, columns > 1, linked=linked)]
    return table, make


def _two_scales(plot):
    """Ends of the two scales as the drawing has them, 0 at the same height."""
    from fullseye_plot_draw import View
    view = View(plot)
    view.whole(1200, 800)
    return view.last["scales"]


def _pie(plot, name, lang):
    from fullseye_plot_draw import heading, quantity_text
    from fullseye_plot_words import word
    table = _Table(name)
    where, column = table.add(word("row", lang), plot.fig["names"]), table.add(quantity_text(plot, lang), plot.values)

    def make(linked):
        slices = "".join('<c:dPt><c:idx val="%d"/><c:bubble3D val="0"/><c:spPr><a:solidFill><a:srgbClr val="%s"><a:alpha val="70000"/></a:srgbClr></a:solidFill>%s</c:spPr></c:dPt>'
                         % (i, COLOURS[i % 8], _line("FFFFFF", 1.5)) for i in range(plot.values.size))
        labels = ('<c:dLbls><c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr><c:dLblPos val="outEnd"/><c:showLegendKey val="0"/><c:showVal val="0"/><c:showCatName val="1"/><c:showSerName val="0"/>'
                  '<c:showPercent val="1"/><c:showBubbleSize val="0"/><c:separator> </c:separator><c:showLeaderLines val="1"/></c:dLbls>')
        area = ('<c:pieChart><c:varyColors val="1"/><c:ser><c:idx val="0"/><c:order val="0"/>%s%s%s%s%s</c:ser><c:firstSliceAng val="0"/></c:pieChart>'
                % (table.title(column), slices, labels, table.values("cat", where), table.values("val", column)))
        return [_space(heading(plot, lang), area, False, linked=linked)]
    return table, make


def _waterfall(plot, name, lang):
    """Stacked bars on an invisible one. A step across 0 has a part above and a part below."""
    from fullseye_plot_draw import heading, quantity_text
    from fullseye_plot_words import word
    table, v = _Table(name), plot.values
    a, b = np.asarray(plot.fig["table"]["from"]), np.asarray(plot.fig["table"]["to"])
    low, high = np.minimum(a, b), np.maximum(a, b)
    where = table.add(word("row", lang), plot.fig["names"] + [word("sum", lang)])
    table.add(quantity_text(plot, lang), np.r_[v, b[-1]])
    hidden = table.add("0", np.r_[np.where(low > 0, low, np.where(high < 0, high, 0.0)), 0.0])
    above, below = np.maximum(high, 0) - np.maximum(low, 0), np.minimum(low, 0) - np.minimum(high, 0)
    series = [(hidden, "<a:noFill/>")]
    for i, (text, chosen) in enumerate(((word("increase", lang), v > 0), (word("decrease", lang), v < 0))):
        for part in (above, below):
            series.append((table.add(text, np.r_[np.where(chosen, part, 0.0), 0.0]), _paint(i)))
    series.append((table.add(word("sum", lang), np.r_[np.zeros(v.size), b[-1]]), _solid(GREY)))

    def make(linked):
        bars = "".join('<c:ser><c:idx val="%d"/><c:order val="%d"/>%s<c:spPr>%s</c:spPr><c:invertIfNegative val="0"/>%s%s</c:ser>' % (
            i, i, table.title(c), look, table.values("cat", where), table.values("val", c)) for i, (c, look) in enumerate(series))
        area = ('<c:barChart><c:barDir val="col"/><c:grouping val="stacked"/><c:varyColors val="0"/>%s<c:gapWidth val="40"/><c:overlap val="100"/><c:axId val="101"/><c:axId val="102"/></c:barChart>' % bars
                + _axis("catAx", 101, 102, "b") + _axis("valAx", 102, 101, "l", quantity_text(plot, lang), grid=True, turn=True))
        return [_space(heading(plot, lang), area, leave=(0, 2, 4), linked=linked)]
    return table, make


def _bubbles(plot, name, lang):
    from fullseye_plot_draw import heading
    from fullseye_plot_words import word
    table, o = _Table(name), plot.options
    x, y = (np.array([np.nan if v is None else v for v in o[k]], np.float64) for k in "xy")
    of = o.get("by") or [""] * x.size
    whole = np.isfinite(x) & np.isfinite(y) & np.isfinite(plot.values)
    names = [word(n, lang) if n in ("x", "y", "size") else n for n in plot.fig["axes"]]
    series = []
    for i, group in enumerate(dict.fromkeys(of)):
        rows = np.nonzero(whole & np.array([one == group for one in of]))[0]
        if rows.size:
            table.add(word("row", lang), [plot.fig["names"][r] for r in rows])
            series.append((i, table.add(names[0], x[rows]), table.add(group or names[1], y[rows]), table.add(names[2], plot.values[rows])))
    rest = np.nonzero(~whole)[0]
    if rest.size:                                                # no bubble, but what is known of these rows stays in the sheet
        table.add(word("row", lang), [plot.fig["names"][r] for r in rest])
        for title, column in zip(names, (x, y, plot.values)):
            table.add(title, column[rest])
        if o.get("by"):
            table.add(word("group", lang), [of[r] for r in rest])

    def make(linked):
        rows = "".join('<c:ser><c:idx val="%d"/><c:order val="%d"/>%s<c:spPr><a:solidFill><a:srgbClr val="%s"><a:alpha val="70000"/></a:srgbClr></a:solidFill>%s</c:spPr><c:invertIfNegative val="0"/>'
                       '%s%s%s<c:bubble3D val="0"/></c:ser>' % (n, n, table.title(cy), COLOURS[i % 8], _line("FFFFFF", 1), table.values("xVal", cx), table.values("yVal", cy), table.values("bubbleSize", cs))
                       for n, (i, cx, cy, cs) in enumerate(series))
        area = ('<c:bubbleChart><c:varyColors val="0"/>%s<c:bubbleScale val="60"/><c:showNegBubbles val="0"/><c:sizeRepresents val="area"/><c:axId val="103"/><c:axId val="104"/></c:bubbleChart>' % rows
                + _axis("valAx", 103, 104, "b", names[0], between="midCat", crosses="min") + _axis("valAx", 104, 103, "l", names[1], grid=True, turn=True, between="midCat", crosses="min"))
        return [_space(heading(plot, lang), area, len(series) > 1, linked=linked)]
    return table, make


def _drawn(plot, name, lang):
    """No chart of Office: the numbers for the sheet, and a PNG."""
    from fullseye_plot_more import _plain
    from fullseye_plot_words import word
    table, fig = _Table(name), plot.fig
    if plot.kind == "treemap":
        table.add(word("row", lang), fig["names"])
        table.add(word("value", lang), plot.values)
    else:
        x, y = plot.options.get("x"), plot.options.get("y")
        if max(fig["cells"].shape) > 1000:
            raise ValueError("a sheet takes at most 1000 x 1000 numbers of such a picture, got %d x %d; save it as .png or .svg" % fig["cells"].shape)
        table.add("y \\ x" if x or y else "", y or fig["names"])
        for i, column in enumerate(fig["cells"].T):
            table.add(_plain(x[i]) if x else fig["series"][i] or "1", column)

    def make(_linked):
        space = io.BytesIO()
        plot.picture(960, 600, lang=lang, scale=2.0).convert("RGB").save(space, "PNG")
        return [space.getvalue()]
    return table, make


PICTURES = ("heatmap", "contour", "treemap")
_FIXED = {"box": "office is fixed groups", "errorbar": "office is fixed groups", "pareto": "office is fixed groups", "waterfall": "office steps are fixed",
          **dict.fromkeys(PICTURES, "office is a picture"), **dict.fromkeys(("bar", "area", "radar", "combo", "bubble", "pie"), "office can be changed")}
_MAKE = {**dict.fromkeys(("bar", "area", "radar", "combo"), _many), "pie": _pie, "waterfall": _waterfall, "bubble": _bubbles, **dict.fromkeys(PICTURES, _drawn), "capability": _histogram, "pareto": _pareto, "box": _groups, "errorbar": _groups}


class _Plain:
    def __init__(self, lang):
        self.lang = lang


# --------------------------------------------------------------------------- #
# the three files
# --------------------------------------------------------------------------- #
def _sentences(plot, lang):
    from fullseye_plot_draw import View
    from fullseye_view_chart_model import Look
    look = Look(False, lang)
    from fullseye_plot_words import word
    return [word(_FIXED.get(plot.kind, "office is fixed"), lang)] + [t.replace("◆", "") for t, _colour in View(plot)._sentences(look)]


def _facts(plot, lang):
    from fullseye_plot_draw import FACT_WORDS
    from fullseye_plot_words import word
    names, values = [], []
    for key, value in plot.fig["facts"]:
        for extra, one in zip((" (low)", " (high)"), value) if isinstance(value, tuple) else (("", value),):
            names.append((word(key, lang) if key in FACT_WORDS else key) + extra)
            values.append(one)
    return names, values


def write(path, plots, lang="en"):
    """Write *plots* into one ``.xlsx``, ``.docx`` or ``.pptx`` as real charts, with their notes as text. Returns the path."""
    import os
    ending = os.path.splitext(os.fspath(path))[1].lower()
    if ending not in (".xlsx", ".docx", ".pptx"):
        raise ValueError("the name of the file must end in .xlsx, .docx or .pptx, not %r" % os.path.basename(os.fspath(path)))
    if not plots:
        raise ValueError("there is no chart to write")
    made = []
    for i, plot in enumerate(plots, 1):
        name = "Chart %d" % i
        made.append((plot, *_MAKE.get(plot.kind, _control)(plot, name, lang)))
    if ending == ".xlsx":
        sheets, charts = [], []
        for i, (plot, table, make) in enumerate(made, 1):
            sheets.append((table.name, table.columns + [(_sentences(plot, lang)[0], [])]))         # stands above the chart
            charts.append(make(False))
            names, values = _facts(plot, lang)
            notes = _sentences(plot, lang)
            sheets.append(("Notes %d" % i, [(plot.title or plot.kind, names), ("", values), ("", []), ("notes", notes)]))
            charts.append([])
        return office._write(path, _book(sheets, charts), ending)
    folder, parts, links, kinds, number = "word" if ending == ".docx" else "ppt", [], [], [], 0
    placed, pictures = [], {}
    for plot, table, make in made:
        found, mine = make(True), []
        book = None if isinstance(found[0], bytes) else _zipped(_book([(table.name, table.columns)]))
        for chart in found:
            number += 1
            if isinstance(chart, bytes):
                parts.append(("%s/media/chart%d.png" % (folder, number), chart))
                pictures[number] = _size(chart)
                mine.append(number)
                continue
            parts += [("%s/charts/chart%d.xml" % (folder, number), chart),
                      ("%s/charts/_rels/chart%d.xml.rels" % (folder, number), _links([("rId1", "package", "../embeddings/chart%d.xlsx" % number)])),
                      ("%s/embeddings/chart%d.xlsx" % (folder, number), book)]
            kinds.append(("/%s/charts/chart%d.xml" % (folder, number), _TYPE + "drawingml.chart+xml"))
            mine.append(number)
        placed.append((plot, mine))
    if ending == ".docx":
        body = []
        for plot, mine in placed:
            for n, i in enumerate(mine):
                if i in pictures:
                    links.append(("rIdC%d" % i, "image", "media/chart%d.png" % i))
                    size = 6100000, 6100000 * pictures[i][1] // pictures[i][0]
                    body.append('<w:p><w:pPr><w:keepNext/><w:spacing w:before="0" w:after="40"/></w:pPr><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="%d" cy="%d"/>'
                                '<wp:docPr id="%d" name="Picture %d" descr="%s"/><wp:cNvGraphicFramePr/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>'
                                '<pic:nvPicPr><pic:cNvPr id="%d" name="chart%d.png"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="rIdC%d"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                                '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
                                '</wp:inline></w:drawing></w:r></w:p>' % (*size, i, i, _esc(" ".join(_sentences(plot, lang))[:400]), i, i, i, *size))
                    continue
                share = plot.fig["panels"][n]["share"] if len(mine) > 1 else 0.66
                links.append(("rIdC%d" % i, "chart", "charts/chart%d.xml" % i))
                body.append('<w:p><w:pPr><w:keepNext/><w:spacing w:before="0" w:after="40"/></w:pPr><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="%d" cy="%d"/>'
                            '<wp:docPr id="%d" name="Chart %d" descr="%s"/><wp:cNvGraphicFramePr/>%s</wp:inline></w:drawing></w:r></w:p>'
                            % (6100000, round(5000000 * share), i, i, _esc(_clean(" ".join(_sentences(plot, lang))[:400])), _graphic("rIdC%d" % i)))
            if plot.kind == "capability":
                from fullseye_plot_draw import number_text
                body.append(_paragraph("   ".join("%s %s" % (a, number_text(b, lang)) for a, b in zip(*_facts(plot, lang)))))
            body += [_paragraph(text) for text in _sentences(plot, lang)]
            body.append(_paragraph(""))
        return office._write(path, office._docx_parts(body, links, kinds, _XLSX) + parts, ending)
    slides = []
    for s, (plot, mine) in enumerate(placed, 1):
        shapes, own, top = [], [("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml")], 150000
        texts = _sentences(plot, lang)
        if plot.kind == "capability":
            from fullseye_plot_draw import number_text
            texts.insert(0, "   ".join("%s %s" % (a, number_text(b, lang)) for a, b in zip(*_facts(plot, lang))))
        room = office._HIGH - top - 150000 - 260000 * min(6, len(texts) + 1)
        for n, i in enumerate(mine):
            high = round(room * (plot.fig["panels"][n]["share"] if len(mine) > 1 else 1.0))
            if i in pictures:
                wide = min(office._WIDE - 2 * office._EDGE, high * pictures[i][0] // pictures[i][1])
                own.append(("rId%d" % (n + 2), "image", "../media/chart%d.png" % i))
                shapes.append('<p:pic><p:nvPicPr><p:cNvPr id="%d" name="Picture %d" descr="%s"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="rId%d"/><a:stretch><a:fillRect/></a:stretch>'
                              '</p:blipFill><p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
                              % (n + 2, i, _esc(" ".join(texts)[:400]), n + 2, (office._WIDE - wide) // 2, top, wide, wide * pictures[i][1] // pictures[i][0]))
                top += high
                continue
            own.append(("rId%d" % (n + 2), "chart", "../charts/chart%d.xml" % i))
            shapes.append('<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="%d" name="Chart %d" descr="%s"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="%d" y="%d"/>'
                          '<a:ext cx="%d" cy="%d"/></p:xfrm>%s</p:graphicFrame>' % (n + 2, i, _esc(_clean(" ".join(texts)[:400])), office._EDGE, top, office._WIDE - 2 * office._EDGE, high,
                                                                                    _graphic("rId%d" % (n + 2))))
            top += high
        inside = "</a:p><a:p>".join('<a:r><a:rPr lang="en-US" sz="1200"/><a:t>%s</a:t></a:r>' % _esc(_clean(t)) for t in texts[:6])
        shapes.append(office._shape(len(mine) + 2, "Notes", office._EDGE, top + 40000, office._WIDE - 2 * office._EDGE, office._HIGH - top - 100000, inside, size=1200, anchor="t"))
        slides += office._slide(s, shapes, own)
    return office._write(path, office._pptx_head(len(placed), kinds, _XLSX) + slides + parts, ending)


def _paragraph(text):
    return ('<w:p><w:pPr><w:spacing w:before="0" w:after="20"/></w:pPr><w:r><w:rPr><w:sz w:val="18"/></w:rPr><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % _esc(_clean(text)))
