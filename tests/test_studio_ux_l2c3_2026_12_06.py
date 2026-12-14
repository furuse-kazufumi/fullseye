"""Focused UX-L2c3 checks using real offscreen Qt controls."""

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import studio


def _app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(tmp_path, monkeypatch):
    for name in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA"):
        value = tmp_path / name.lower()
        value.mkdir()
        monkeypatch.setenv(name, str(value))
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    monkeypatch.setenv("FULLSEYE_NO_SHORTCUTS", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    assert os.environ["FULLSEYE_STUDIO_SETTINGS"].startswith(str(tmp_path))
    assert os.environ["USERPROFILE"].startswith(str(tmp_path))
    assert os.environ["HOME"].startswith(str(tmp_path))
    assert os.environ["APPDATA"].startswith(str(tmp_path))
    assert os.environ["LOCALAPPDATA"].startswith(str(tmp_path))
    app = _app()
    model = studio.PipelineModel(np.ones((12, 12)))
    window, built = studio.build_window(model=model)
    assert built is model
    window.show()
    app.processEvents()
    original = studio._UI_LANG.get("code", "en")
    try:
        yield window
    finally:
        window._apply_language(original)
        window.quiesce()
        window.close_guard = None
        window.close()
        window.deleteLater()
        app.processEvents()


def _palette_items(win, query):
    from PySide6 import QtCore

    result = []

    def drive():
        palette = win._palette
        palette["edit"].setText(query)
        _app().processEvents()
        result.extend(palette["list"].item(i).text() for i in range(palette["list"].count()))
        palette["edit"].window().done(0)

    QtCore.QTimer.singleShot(0, drive)
    win._actions["palette"].trigger()
    return result


def test_palette_exact_shortcuts_and_english_prefixes(win):
    win._apply_language("en")
    assert _palette_items(win, "ctrl+f")[0] == "▸ Find in Program"
    assert _palette_items(win, "f1")[0] == "▸ Help for the selected operator"
    assert _palette_items(win, "ctrl+shift+j")[0] == "▸ Project"
    win._apply_language("ja")
    sample_items = _palette_items(win, "sample")
    assert sample_items
    assert any("見本" in item for item in sample_items)
    edge_items = _palette_items(win, "sample: edge")
    assert edge_items
    assert any("Edge" in item for item in edge_items)
    ledger_items = _palette_items(win, "ledger: piv_quiver")
    assert ledger_items
    assert any("piv_quiver" in item for item in ledger_items)


def test_run_menu_uses_real_shortcuts_once_and_layout_menu_rebuilds(win):
    assert win._actions["dbg_run"].text() == "Run all"
    assert win._actions["dbg_run"].shortcut().toString() == "F5"
    assert win._actions["dbg_step"].text() == "Step"
    assert win._actions["dbg_step"].shortcut().toString() == "F6"
    assert win._actions["dbg_reset"].text() == "Reset to start"
    assert win._actions["dbg_reset"].shortcut().toString() == "Shift+F5"

    win._apply_language("ja")
    win._layouts_menu.actions()[0].trigger()
    assert win.statusBar().currentMessage() == "レイアウト: バランス(標準)"
    win._apply_language("en")
    labels = [a.text() for a in win._layouts_menu.actions() if not a.isSeparator()]
    assert labels[:3] == ["Balanced (default)", "Graphics focus", "Code focus"]
