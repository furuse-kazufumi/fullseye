"""A picture window and its linked chart, off screen, with synthetic mouse events: helpers for the tests of the chart."""
from __future__ import annotations

import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FULLSEYE_LANG", "en")

import numpy as np

import studio_theme
from PySide6 import QtCore, QtGui, QtWidgets

import fullseye_view_chart_model as charts
import fullseye_view_chart_pane as panes
import fullseye_view_source
import fullseye_view_widget

Qt = QtCore.Qt


def host(pane, width, height):
    """A window around a pane: buttons at the top left, status line below, like the viewer."""
    window = QtWidgets.QWidget()
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    box = QtWidgets.QVBoxLayout(window)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(0)
    pane.setParent(window)
    box.addWidget(pane, 1)
    line = QtWidgets.QLabel()
    line.setMinimumWidth(1)
    line.setStyleSheet(studio_theme.fill("QLabel {{ background: {chrome}; color: {muted}; padding: 3px 6px; }}"))
    pane.status.connect(line.setText)
    box.addWidget(line)
    tools = QtWidgets.QWidget(pane)
    tools.setObjectName("view_tools")
    tools.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    tools.setStyleSheet(studio_theme.fill("#view_tools {{ background: {chrome_rgba}; border-radius: 6px; }}"))
    row = QtWidgets.QHBoxLayout(tools)
    row.setContentsMargins(3, 3, 3, 3)
    row.setSpacing(2)
    for action in pane.tool_actions():
        button = QtWidgets.QToolButton(tools)
        button.setDefaultAction(action)
        button.setIconSize(QtCore.QSize(16, 16))
        button.setFixedSize(24, 24)
        button.setProperty("iconOnly", True)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        row.addWidget(button)
    tools.adjustSize()
    tools.move(6, 6)
    window.line = line
    window.resize(width, height)
    window.show()
    return window


def settle(app, *chart_panes):
    end = time.monotonic() + 20
    while time.monotonic() < end:
        app.processEvents()
        if all(p.quiet() for p in chart_panes):
            break
        time.sleep(0.005)
    app.processEvents()


def mouse(widget, kind, x, y, button=Qt.MouseButton.LeftButton, keys=Qt.KeyboardModifier.NoModifier):
    held = Qt.MouseButton.NoButton if kind == QtCore.QEvent.Type.MouseButtonRelease else button
    at = QtCore.QPointF(x, y)
    event = QtGui.QMouseEvent(kind, at, widget.mapToGlobal(at), Qt.MouseButton.NoButton if kind == QtCore.QEvent.Type.MouseMove else button, held, keys)
    QtWidgets.QApplication.sendEvent(widget, event)


def drag(widget, start, stop, keys=Qt.KeyboardModifier.NoModifier, button=Qt.MouseButton.LeftButton, steps=8, release=True):
    kinds = QtCore.QEvent.Type
    mouse(widget, kinds.MouseButtonPress, *start, button, keys)
    for i in range(1, steps + 1):
        mouse(widget, kinds.MouseMove, *(a + (b - a) * i / steps for a, b in zip(start, stop)), button, keys)
    if release:
        mouse(widget, kinds.MouseButtonRelease, *stop, button, keys)


def hover(widget, x, y):
    mouse(widget, QtCore.QEvent.Type.MouseMove, x, y, Qt.MouseButton.NoButton)


def pair(image, name, options=None, chart_size=(700, 560), picture_size=(620, 560), extra=()):
    """A picture window and a linked chart window."""
    picture = fullseye_view_widget.pane_class(QtWidgets, QtGui, QtCore)()
    item = fullseye_view_source.pack(image)
    picture.set_content(item, 1)
    chart = panes.pane_class(QtWidgets, QtGui, QtCore)()
    chart.set_content(charts._packed([image, *extra] if extra else image, name, **(options or {})), 1)
    left, right = host(picture, *picture_size), host(chart, *chart_size)
    chart.follow(picture)
    picture.canvas.fit()
    return picture, chart, left, right


def on_picture(picture, x, y):
    point = picture.canvas.mapFromScene(QtCore.QPointF(x + 0.5, y + 0.5))
    return point.x(), point.y()
