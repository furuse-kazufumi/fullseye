"""UX-S7 Studio regression coverage.

UX-S7 Studio のキー案内とメニューの回帰試験 / Offscreen checks that menu
shortcuts, the fixed panel-menu binding, and live tooltip/palette text share the
registry rather than stale literals.
"""

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import studio
import studio_keymap as km


def _app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    _app()
    model = studio.PipelineModel(np.ones((12, 12)))
    model.stages = [["gaussian", 0.25, 0.5]]
    window, built = studio.build_window(model=model)
    assert built is model
    window.show()
    _app().processEvents()
    try:
        yield window
    finally:
        window.quiesce()
        window.close_guard = None
        window.close()
        window.deleteLater()
        _app().processEvents()


def _plain_actions(menu):
    return [a for a in menu.actions() if not a.isSeparator()]


def test_menus_show_registry_actions_and_current_shortcuts(win):
    """Run/View/Edit/Panels expose the actions that own their displayed keys."""
    run = _plain_actions(win._menus["run"])
    assert win._actions["dbg_run"] in run
    assert win._actions["dbg_step"] in run
    assert win._actions["dbg_reset"] in run
    assert win._actions["run_all"] not in run
    assert win._actions["reset"] not in run
    assert win._actions["step"] not in run
    for cid in ("dbg_run", "dbg_step", "dbg_reset"):
        assert win._actions[cid].shortcuts()
        assert [a.shortcut().toString() for a in run if a is win._actions[cid]] == [
            win._keymap.keymap.keys(cid)[0]
        ]

    view = _plain_actions(win._menus["view"])
    assert win._actions["image_focus"] in view
    assert win._actions["find_panel"] in view
    assert win._actions["code_to_editor"] in _plain_actions(win._menus["edit"])
    projects = [a for a in _plain_actions(win._menus["panels"]) if a.text() == "Project"]
    assert projects == [win._actions["project_panel"]]
    assert projects[0].shortcut().toString() == win._keymap.keymap.keys("project_panel")[0]


def test_project_panel_action_toggles_the_real_dock(win):
    """Window > Panels > Project is a real show/hide action, not a one-way opener."""
    from PySide6 import QtWidgets

    dock = win._docks["project"]
    dock.hide()
    _app().processEvents()
    action = win._actions["project_panel"]
    assert not dock.isVisible() and not action.isChecked()
    action.trigger()
    _app().processEvents()
    assert dock.isVisible() and action.isChecked()
    action.trigger()
    _app().processEvents()
    assert not dock.isVisible() and not action.isChecked()
    action.trigger()
    _app().processEvents()
    assert dock.isVisible() and action.isChecked()


def test_panel_menu_is_fixed_and_alt_m_assignment_is_rejected(win):
    """The visible panel Alt+M binding participates in conflict detection."""
    fixed = km.BY_ID["fixed_panel_menu"]
    assert fixed.fixed and fixed.scope == "panel" and fixed.keys == ("Alt+M",)
    problems = win._keymap.assign("work_mode_build", ("Alt+M",))
    assert problems
    assert any(p.code == "ambiguous" and p.other == "fixed_panel_menu" for p in problems)
    assert win._keymap.keymap.keys("work_mode_build") == ("Ctrl+1",)


def test_tooltips_and_palette_follow_assignments(win):
    """Changed keys appear in the stage hint, run button, and palette search."""
    win._stage_list.setCurrentRow(0)
    win._actions["bypass"].trigger()
    _app().processEvents()
    assert "Ctrl+B" in win._stage_list.item(0).toolTip()

    assert not any(p.level == "error" for p in win._keymap.assign("bypass", ("Ctrl+Alt+B",)))
    assert "Ctrl+Alt+B" in win._stage_list.item(0).toolTip()
    assert "Ctrl+B" not in win._stage_list.item(0).toolTip()

    assert not any(p.level == "error" for p in win._keymap.assign("run_all", ("Ctrl+Alt+R",)))
    assert "Ctrl+Alt+R" in win._buttons["run_all"].toolTip()
    assert "Ctrl+Return" not in win._buttons["run_all"].toolTip()

    captured = []

    def drive_palette():
        palette = win._palette
        palette["edit"].setText("ctrl+shift+j")
        _app().processEvents()
        captured.extend(palette["list"].item(i).text() for i in range(palette["list"].count()))
        palette["edit"].window().done(0)

    from PySide6 import QtCore

    QtCore.QTimer.singleShot(0, drive_palette)
    win._actions["palette"].trigger()
    assert captured and captured[0].endswith("Project")
    assert not any("Open folder" in item for item in captured)


def test_python_editor_context_menu_reads_registry_key(monkeypatch, win):
    """The Python Editor context-menu label follows a reassigned ledger key."""
    from PySide6 import QtCore, QtGui, QtWidgets

    win._act_pyedit.trigger()
    _app().processEvents()
    editor = win._pyedit["open_tab"]("a3_distribution()", "s7.py")
    cursor = editor.textCursor()
    cursor.setPosition(len("a3_distribution"))
    editor.setTextCursor(cursor)

    labels = []

    def close_real_menu():
        menu = QtWidgets.QApplication.activePopupWidget()
        if menu is not None:
            labels.extend(action.text() for action in menu.actions())
            menu.close()

    QtCore.QTimer.singleShot(0, close_real_menu)
    event = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, QtCore.QPoint(4, 4))
    editor.contextMenuEvent(event)
    assert any("Ctrl+Shift+L" in label for label in labels)

    assert not any(p.level == "error" for p in win._keymap.assign(
        "python_editor_ledger_op", ("Ctrl+Alt+Shift+L",)))
    labels.clear()
    QtCore.QTimer.singleShot(0, close_real_menu)
    editor.contextMenuEvent(event)
    assert any("Ctrl+Alt+Shift+L" in label for label in labels)
    assert not any("Ctrl+Shift+L" in label for label in labels)
