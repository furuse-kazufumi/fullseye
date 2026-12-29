# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The icon of a pinned window: an arrow sticks in the target of Fullseye. :func:`arrow` says what is drawn for one size (numbers only), :func:`pinned_icon`
draws it with Qt. Every size is drawn for itself, like in ``assets/make_icon.py``: a small one has a thicker shaft and larger feathers."""
import math

ARROW, RIM = "#ff2d2d", "#ffffff"                                # the whole arrow, and the line around it
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def arrow(size):
    """What to draw in a square of *size* pixels, from below to above: ``("line", colour, width, points)`` and ``("polygon", colour, 0, points)``.
    The tip is in the middle, the feathers are at the top right."""
    small = size < 32
    middle, along, across = size / 2, math.sqrt(0.5), math.sqrt(0.5)
    shaft = max(size * 0.082, 2.2 if small else 2.6)
    rim = max(size * 0.03, 0.9)
    spread, begin, long_ = (0.17, 0.27, 0.30) if small else (0.125, 0.33, 0.25)

    def at(t, s):                                                # t along the arrow from its tip, s across, as parts of the size
        return middle + (t * along + s * across) * size, middle + (-t * along + s * across) * size

    end = 0.60
    feathers = [[at(begin, 0), at(begin + 0.09, side * spread), at(begin + 0.09 + long_ * 0.72, side * spread), at(begin + long_ * 0.72, 0)] for side in (1, -1)]
    head = [at(0, 0), at(0.13, 0.075 if not small else 0.10), at(0.13, -0.075 if not small else -0.10)]
    line = [at(0.05, 0), at(end - 0.02, 0)]
    shapes = [head, *feathers]
    return ([("line", RIM, shaft + 2 * rim, line)] + [("line", RIM, 2 * rim, [*shape, shape[0]]) for shape in shapes]
            + [("line", ARROW, shaft, line)] + [("polygon", ARROW, 0, shape) for shape in shapes])


def pinned_icon(QtGui, QtCore, plain):
    """The icon *plain* with the arrow, in every size."""
    icon, Qt = QtGui.QIcon(), QtCore.Qt
    for size in SIZES:
        picture = plain.pixmap(QtCore.QSize(size, size), 1.0).toImage()
        if picture.isNull():
            continue
        if (picture.width(), picture.height()) != (size, size):
            picture = picture.scaled(size, size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        picture = picture.convertToFormat(QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        picture.setDevicePixelRatio(1.0)
        with QtGui.QPainter(picture) as pen:
            pen.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            for what, colour, width, points in arrow(size):
                shape = QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in points])
                if what == "line":
                    pen.setPen(QtGui.QPen(QtGui.QColor(colour), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap if len(points) == 2 else Qt.PenCapStyle.RoundCap,
                                          Qt.PenJoinStyle.RoundJoin))
                    pen.drawPolyline(shape)
                else:
                    pen.setPen(Qt.PenStyle.NoPen)
                    pen.setBrush(QtGui.QColor(colour))
                    pen.drawPolygon(shape)
        icon.addPixmap(QtGui.QPixmap.fromImage(picture))
    return icon
