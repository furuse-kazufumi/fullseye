"""Which features a person wants to see: a panel with all of them, and the file that keeps the choice and the sets with a name.

The list of features comes from ``fullseye_view_features_measure.COLUMNS`` alone: one more there is one more here."""
from __future__ import annotations

import json
import os
import re

import studio_theme
from fullseye_view_features_measure import COLUMNS
from fullseye_view_features_words import word


def path_of_choices():
    """The file: ``FULLSEYE_WINDOWS``, else in the folder for data of this user. ``None`` without a screen: nothing is kept there."""
    if os.environ.get("FULLSEYE_WINDOWS"):
        return os.environ["FULLSEYE_WINDOWS"]
    if os.environ.get("QT_QPA_PLATFORM", "").startswith(("offscreen", "minimal")):
        return None
    if os.name == "nt":
        folder = os.environ.get("LOCALAPPDATA")
        return os.path.join(folder, "Fullseye", "windows.json") if folder else None
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "fullseye", "windows.json")


def choices():
    """``{"columns": [names], "sets": {name: [names]}}``. A missing or broken file is an empty one."""
    found = {"columns": [], "sets": {}}
    try:
        with open(path_of_choices() or "", encoding="utf-8") as file:
            kept = json.load(file)["features"]
        found["columns"] = [str(k) for k in kept.get("columns", [])][:200]
        found["sets"] = {str(n): [str(k) for k in keys][:200] for n, keys in list(kept.get("sets", {}).items())[:200]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return found


def keep(**changed):
    """Write *columns* or *sets*, completely or not at all. False when that is not possible: a window never fails for it."""
    path = path_of_choices()
    if path is None:
        return False
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        whole = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as file:
                whole = json.load(file)
        whole = whole if isinstance(whole, dict) else {}
        whole["features"] = {**choices(), **changed}
        part = "%s.%d" % (path, os.getpid())
        with open(part, "w", encoding="utf-8") as file:
            json.dump(whole, file, ensure_ascii=False, indent=1)
        os.replace(part, path)
    except (OSError, ValueError):
        return False
    return True


def set_name(text):
    """A name for a set as it can be given in a command: one word."""
    name = re.sub(r"[\s,;]+", "_", text.strip())[:40]
    if not name or name in COLUMNS or not name.isprintable():
        raise ValueError(word("a set needs a name of its own"))
    return name


def panel(QtWidgets, QtCore, pane):
    """The panel "choose features" of a pane. What is changed in it is seen in the table at once."""
    Qt, Role = QtCore.Qt, QtCore.Qt.ItemDataRole.UserRole
    On, Part, Off = Qt.CheckState.Checked, Qt.CheckState.PartiallyChecked, Qt.CheckState.Unchecked
    dialog = QtWidgets.QDialog(pane)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setWindowTitle(word("Choose features"))
    dialog.setStyleSheet(studio_theme.fill("QDialog {{ background: {chrome}; }}"))
    search, tree, order = QtWidgets.QLineEdit(), QtWidgets.QTreeWidget(), QtWidgets.QListWidget()
    search.setPlaceholderText(word("Search a feature"))
    search.setClearButtonEnabled(True)
    tree.setColumnCount(2)
    tree.setHeaderHidden(True)
    order.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.InternalMove)
    order.setFixedWidth(170)
    groups, items, busy = {}, {}, [False]
    for key in pane.model.keys:
        column = COLUMNS[key]
        if column.group not in groups:
            top = groups[column.group] = QtWidgets.QTreeWidgetItem(tree, [word("greys" if column.group == "grey" else column.group)])
            top.setFlags(top.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            top.setExpanded(True)
        item = items[key] = QtWidgets.QTreeWidgetItem(groups[column.group], [" ".join(filter(None, (word(key), pane.table.unit(key)))), column.text])
        item.setData(0, Role, key)
        item.setToolTip(1, column.text)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
    tree.setColumnWidth(0, 220)

    def show():
        """The state of the table in the panel."""
        busy[0] = True
        chosen = pane.model.columns
        for key, item in items.items():
            item.setCheckState(0, On if key in chosen else Off)
        for top in groups.values():
            count = sum(top.child(i).checkState(0) == On for i in range(top.childCount()))
            top.setCheckState(0, On if count == top.childCount() else Part if count else Off)
        if [order.item(i).data(Role) for i in range(order.count())] != chosen:
            order.clear()
            for key in chosen:
                one = QtWidgets.QListWidgetItem(word(key), order)
                one.setData(Role, key)
        busy[0] = False

    def choose(keys):
        if keys:                                                 # one column stays: an empty table says nothing
            pane.choose_columns(keys)
        show()

    def ticked(item, _column):
        if busy[0]:
            return
        key, on, chosen = item.data(0, Role), item.checkState(0) == On, list(pane.model.columns)
        mine = [key] if key else [item.child(i).data(0, Role) for i in range(item.childCount())]
        choose(chosen + [k for k in mine if k not in chosen] if on else [k for k in chosen if k not in mine])

    def moved(*_):
        if not busy[0]:
            choose([order.item(i).data(Role) for i in range(order.count())])

    def find(text):
        text = text.strip().casefold()
        for key, item in items.items():
            item.setHidden(text not in " ".join((key, word(key), COLUMNS[key].text)).casefold())
        for top in groups.values():
            top.setHidden(all(top.child(i).isHidden() for i in range(top.childCount())))
    tree.itemChanged.connect(ticked)
    order.model().rowsMoved.connect(moved)
    search.textChanged.connect(find)

    names = QtWidgets.QComboBox()
    names.setEditable(True)
    names.lineEdit().setPlaceholderText(word("Name of a set"))

    def list_sets(now=""):
        names.clear()
        names.addItems(sorted(choices()["sets"]))
        names.setCurrentText(now)

    def use():
        keys = [k for k in choices()["sets"].get(names.currentText(), ()) if k in items]
        if keys:
            choose(keys)

    def save():
        try:
            name = set_name(names.currentText())
        except ValueError as exc:
            pane.said.emit(str(exc))
            return
        kept = keep(sets={**choices()["sets"], name: list(pane.model.columns)})
        pane.said.emit(word("saved: %s") % name if kept else word("not saved: %s") % name)
        list_sets(name)

    def remove():
        keep(sets={n: k for n, k in choices()["sets"].items() if n != names.currentText()})
        list_sets()

    def button(text, run):
        one = QtWidgets.QPushButton(word(text))
        one.setAutoDefault(False)
        one.clicked.connect(lambda: run())
        return one
    names.activated.connect(lambda _: use())
    sets, body, both = QtWidgets.QHBoxLayout(), QtWidgets.QVBoxLayout(dialog), QtWidgets.QHBoxLayout()
    sets.addWidget(names, 1)
    for text, run in (("Save the set", save), ("Delete the set", remove), ("Initial form", lambda: (pane.first_columns(), show()))):
        sets.addWidget(button(text, run))
    right = QtWidgets.QVBoxLayout()
    hint = QtWidgets.QLabel(word("Order: drag"))
    right.addWidget(hint)
    right.addWidget(order)
    both.addWidget(tree, 1)
    both.addLayout(right)
    body.addWidget(search)
    body.addLayout(both, 1)
    body.addLayout(sets)
    for widget, name in ((search, "Search a feature"), (tree, "Choose features"), (order, "Order: drag"), (names, "Name of a set")):
        widget.setAccessibleName(word(name))
    list_sets()
    show()
    dialog.parts = {"search": search, "tree": tree, "order": order, "names": names, "items": items, "groups": groups, "save": save, "remove": remove, "use": use, "show": show}
    dialog.resize(720, 520)
    return dialog
