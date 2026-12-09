"""UX-L2d real Qt context-menu regression checks / 本物の Qt 右クリック回帰検査。"""

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_real_viewport_context_events_open_all_four_list_menus():
    """A viewport QContextMenuEvent reaches each list's row menu / viewport から四一覧の行メニューを開く。"""
    from PySide6 import QtCore, QtGui, QtWidgets
    import studio

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    model = studio.PipelineModel(np.ones((16, 16)))
    model.stages = [["gaussian", 0.25, 0.5]]
    win, _ = studio.build_window(model=model)
    win.show()
    app.processEvents()
    win._report_error("Could not open image", "broken", show_modal=False)
    app.processEvents()

    cases = (
        (win._op_list, "Operator help", True),
        (win._stage_list, "Remove stage", False),
        (win._variables["list"], "Inspect in popup", False),
        (win._problems_list, "Ask an AI about this error", True),
    )
    try:
        for widget, expected, selects_under_cursor in cases:
            assert widget.contextMenuPolicy() == QtCore.Qt.CustomContextMenu
            assert widget.viewport().contextMenuPolicy() != QtCore.Qt.CustomContextMenu
            if not selects_under_cursor:
                widget.setCurrentRow(0)
            item = widget.item(0)
            assert item is not None and item.flags() != QtCore.Qt.NoItemFlags
            pos = widget.viewport().mapFrom(widget, widget.visualItemRect(item).center())
            event = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, pos)
            QtCore.QTimer.singleShot(0, lambda: (
                QtWidgets.QApplication.activePopupWidget().close()
                if QtWidgets.QApplication.activePopupWidget() is not None else None))
            assert QtWidgets.QApplication.sendEvent(widget.viewport(), event)
            menu = getattr(widget, "_last_context_menu", None)
            assert menu is not None
            labels = [action.text().replace("&", "") for action in menu.actions()
                      if not action.isSeparator()]
            assert labels
            assert any(expected in label for label in labels), (expected, labels)
    finally:
        win.quiesce()
        win.close_guard = None
        win.close()
        win.deleteLater()
        app.processEvents()
