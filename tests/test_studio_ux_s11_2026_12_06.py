"""UX-S11 Studio guide, terminology, and partial-translation regression checks.

UX-S11 のクイックガイド・用語・部分訳表示を、実際の offscreen UI と照合する。
"""

import json
import re

import numpy as np
import pytest

import studio


_QUOTED = re.compile(r"「([^」]+)」")
_MNEMONIC = re.compile(r"\(&[A-Za-z]\)")


def _app():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "studio.ini"))
    _app()
    window, built = studio.build_window(studio.PipelineModel(np.ones((12, 12))))
    assert built is not None
    window.show()
    _app().processEvents()
    try:
        yield window
    finally:
        window._apply_language("en")
        window.quiesce()
        window.close_guard = None
        window.close()
        window.deleteLater()
        _app().processEvents()


def _visible_names(win):
    from PySide6 import QtWidgets

    def clean(value):
        value = _MNEMONIC.sub("", str(value or "")).replace("&&", "\x00")
        value = re.sub(r"(?<!&)\&(?!&)", "", value).replace("\x00", "&")
        return value.lstrip("&").strip()

    names = set()
    menus = list(win.findChildren(QtWidgets.QMenu)) + list(win._menus.values())
    for menu in set(menus):
        names.add(clean(menu.title()))
        names.update(clean(action.text()) for action in menu.actions())
    names.update(clean(action.text()) for action in win.menuBar().actions())
    names.update(clean(dock.windowTitle()) for dock in win._docks.values())
    return names


def _guide_action(win):
    return next(action for action in win._menus["help"].actions()
                if action.data() == "Quick guide")


def test_guide_names_are_real_menu_or_panel_names_in_all_languages(win):
    """Every quoted guide UI name is present in the corresponding live tree."""
    for lang in ("en", "ja", "zh", "tw", "ko", "de", "hi"):
        win._apply_language(lang)
        visible = _visible_names(win)
        quoted = set(_QUOTED.findall(studio.HELP_I18N[lang]))
        assert quoted <= visible, (lang, sorted(quoted - visible))
        assert "(en/ja/zh)" not in _guide_action(win).text()
        expected = "Quick guide" if lang == "en" else studio.STRINGS_I18N["Quick guide"][lang]
        assert _guide_action(win).text() == expected


def test_language_menu_marks_only_partial_languages(win):
    """Partial-translation percentages are visible on non-English/Japanese choices."""
    for code, action in win._lang_actions.items():
        if code in ("en", "ja"):
            assert "%" not in action.text()
        else:
            assert "%" in action.text()
    win._apply_language("ja")
    assert "部分訳" in win._lang_actions["zh"].text()
    win._apply_language("en")
    assert "partial translation" in win._lang_actions["zh"].text().lower()


def test_translation_percentages_are_measured_from_both_ledgers():
    """The displayed rates come from strings plus pending_translation, not assertions."""
    with open("studio_assets/i18n.json", encoding="utf-8") as stream:
        data = json.load(stream)
    rows = dict(data["strings"])
    rows.update({key: value for key, value in data["pending_translation"].items()
                 if key != "_note"})
    expected = {
        code: round(100 * sum(bool(row.get(code)) for row in rows.values()) / len(rows))
        for code in data["languages"] if code != "en"
    }
    assert studio.LANGUAGE_TRANSLATION_PERCENT == expected


def test_graphics_window_titles_are_translated_and_terms_are_consistent(win):
    """Graphics titles use the i18n row and Japanese has no stale terminology."""
    win._apply_language("ja")
    secondary = win._new_graphics_window()
    assert win._primary_gsub.windowTitle() == "グラフィクス 1"
    assert secondary.windowTitle() == "グラフィクス 2"
    assert "ノブ" not in "".join(row.get("ja", "") for row in studio.STRINGS_I18N.values())
    assert all("グラフィクスウィンドウ" not in row.get("ja", "")
               and "グラフィックス窓" not in row.get("ja", "")
               for row in studio.STRINGS_I18N.values())
