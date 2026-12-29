# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""fullseye_suggest_icon — the picture of the suggestion box: a box with a slot on top and a sheet of paper halfway in it. Drawn for Fullseye.

All edges lie on a grid of 16, so that it stays sharp at 16 px. The dark outline carries the shape on a light ground and for people who see colours
differently; the yellow is the one that stays apart from the colours for error, caution and done in both themes (``tests/test_suggestion_box…``).
"""

BOX, LID, LINE = "#ffd21f", "#ffe680", "#4a3200"
#: Every size in which it is drawn: 16, 20, 24 and 32 at 100, 150 and 200 %.
SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 64)
SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">
<rect x="1" y="5" width="14" height="11" rx="1" fill="{line}"/>
<rect x="2" y="6" width="12" height="3" fill="{lid}"/>
<rect x="2" y="10" width="12" height="5" fill="{box}"/>
<rect x="3" y="7" width="10" height="1" fill="{line}"/>
<rect x="4" y="0" width="8" height="8" fill="{line}"/>
<rect x="5" y="1" width="6" height="6" fill="#ffffff"/>
<rect x="6" y="2" width="4" height="1" fill="#7a7f87"/>
<rect x="6" y="4" width="3" height="1" fill="#7a7f87"/>
</svg>"""

_made = {}


def _icon(box=BOX, lid=LID, line=LINE):
    """The picture as a ``QIcon``, drawn for each of :data:`SIZES`."""
    from PySide6 import QtCore, QtGui, QtSvg
    key = box, lid, line
    if key not in _made:
        drawing, made = QtSvg.QSvgRenderer(QtCore.QByteArray(SVG.format(box=box, lid=lid, line=line).encode())), QtGui.QIcon()
        for size in SIZES:
            picture = QtGui.QPixmap(size, size)
            picture.fill(QtCore.Qt.GlobalColor.transparent)
            with QtGui.QPainter(picture) as painter:
                drawing.render(painter, QtCore.QRectF(0, 0, size, size))
            made.addPixmap(picture)
        _made[key] = made
    return _made[key]
