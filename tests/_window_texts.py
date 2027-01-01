"""Every text a window shows, in the order of its parts, for a comparison of two windows."""
from PySide6 import QtGui, QtWidgets


def texts(root):
    """``[(what, text)]``: buttons, labels, boxes, menus, tool tips, lists to choose from, headers, tabs, titles."""
    out = []

    def add(what, text):
        if text:
            out.append((what, str(text)))
    for a in root.findChildren(QtGui.QAction):
        add("action", a.text()); add("action tip", a.toolTip()); add("action status", a.statusTip())
    for w in [root, *root.findChildren(QtWidgets.QWidget)]:
        name = "%s %s" % (type(w).__name__, w.objectName())
        add(name + " tip", w.toolTip()); add(name + " title", w.windowTitle())
        for get in ("text", "title", "placeholderText", "prefix", "suffix"):
            if callable(getattr(w, get, None)) and not isinstance(w, QtWidgets.QAbstractScrollArea):
                add(name + " " + get, getattr(w, get)())
        if isinstance(w, QtWidgets.QComboBox):
            for i in range(w.count()):
                add(name + " entry", w.itemText(i))
        if isinstance(w, QtWidgets.QTabWidget):
            for i in range(w.count()):
                add(name + " tab", w.tabText(i))
        if isinstance(w, QtWidgets.QTableWidget):
            for i in range(w.columnCount()):
                add(name + " header", w.horizontalHeaderItem(i).text() if w.horizontalHeaderItem(i) else "")
        if isinstance(w, QtWidgets.QListWidget):
            for i in range(w.count()):
                add(name + " row", w.item(i).text()); add(name + " row tip", w.item(i).toolTip())
    return out
