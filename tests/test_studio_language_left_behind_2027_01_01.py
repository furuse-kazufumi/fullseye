"""A window is built in English whatever language an earlier window left behind (2027-01-01).

The shared language went back to English only at the end of ``build_window``: a word put in place by ``tr`` during the build
was in the language of the earlier window ("目安箱…"), while the language of the new window was already English."""
import json
import pathlib
import re

import pytest

pytest.importorskip("PySide6")
from PySide6 import QtWidgets  # noqa: E402

import studio  # noqa: E402
from _window_texts import texts  # noqa: E402

EAST = re.compile("[\u3040-\u30ff\u4e00-\u9fff]")


@pytest.mark.parametrize("earlier", ["language only", "window closed", "window kept", "window hidden"])
def test_the_words_and_the_shared_language_agree(tmp_path, monkeypatch, earlier):
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    made = []

    def build():
        win, _model = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
        win.show(); app.processEvents(); made.append(win)
        return win

    def close(win):
        win.close_guard = lambda: True
        win.quiesce(); win.close(); app.processEvents()
    try:
        if earlier == "language only":
            studio._UI_LANG["code"] = "ja"
        else:
            first = build(); first._apply_language("ja")
            assert first._suggest_button.text() == "目安箱…"
            if earlier == "window closed":
                close(made.pop())
            elif earlier == "window hidden":
                first.hide()
        win = build()
        assert studio._UI_LANG["code"] == win._lang == "en"
        assert win._suggest_button.text() == studio.tr("Suggestion box…") == "Suggestion box…"
        for kind in (QtWidgets.QAbstractButton, QtWidgets.QLabel, QtWidgets.QGroupBox):
            widgets = win.findChildren(kind)
            assert widgets
            for w in widgets:
                text = w.title() if kind is QtWidgets.QGroupBox else w.text()
                assert not EAST.search(text), (w.objectName(), text)
        win._apply_language("ja")
        assert win._suggest_button.text() == "目安箱…" and studio._UI_LANG["code"] == "ja"
        win._apply_language("en")
        assert win._suggest_button.text() == "Suggestion box…" and studio._UI_LANG["code"] == "en"
    finally:
        for w in made:
            close(w)
        studio._UI_LANG["code"] = "en"


def _editor(win):
    win._insert_code_into_editor("x = 1\n")
    return win._pyedit["dlg"]


TOOLS = {
    "features": lambda w: w._feature_inspection["open"](),
    "video cube": lambda w: w._open_video_cube_panel(),
    "ledger": lambda w: w._open_ledger_runner("msa_gauge_rr"),
    "batch": lambda w: (w._show_batch_dialog(), w._batch_dlg)[1],
    "samples": lambda w: (w._show_samples(), w._samples_dlg)[1],
    "viewer": lambda w: (w._show_image_viewer(), w._viewer_dlg)[1],
    "find": lambda w: (w._find_panel_dialog(), w._panel_search_dialog)[1],
    "suggestion box": lambda w: (w._open_suggest(), w._suggestion_box)[1],
    "editor": _editor,
}


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """Windows one after another in one process. The shared language is set here and by the windows only."""
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    studio._UI_LANG["code"] = "en"
    made = []

    def build():
        win, _model = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
        win.show(); made.append(win); app.processEvents()
        return win

    def change(win, lang):
        win._apply_language(lang)
        for _ in range(3):
            app.processEvents()
    yield build, change
    for win in made:
        for box in win.findChildren(QtWidgets.QDialog):
            box.hide()
        win.close_guard = lambda: True
        win.quiesce(); win.close(); app.processEvents()
    studio._UI_LANG["code"] = "en"


def _different(a, b):
    return [(x, y) for x, y in zip(a, b) if x != y][:8] or ([] if len(a) == len(b) else [(len(a), len(b))])


def test_a_second_window_has_every_text_of_the_first(desk):
    """Buttons, menus, tool tips and all: in en, de and ja the same as in a process with one window."""
    build, change = desk
    first, alone = build(), {}
    for lang in ("en", "de", "ja"):
        change(first, lang); alone[lang] = texts(first)
    assert len(alone["en"]) > 5000 and len(_different(alone["en"], alone["ja"])) == 8
    assert studio._UI_LANG["code"] == "ja"                         # what the first one leaves behind
    second = build()
    for lang in ("en", "de", "ja", "en"):
        change(second, lang)
        assert _different(alone[lang], texts(second)) == [], lang
    assert _different(alone["ja"], texts(first)) == []              # and the first one is as it was


@pytest.mark.parametrize("tool", sorted(TOOLS))
def test_a_tool_window_opened_in_japanese_changes_like_one_opened_in_english(desk, tool):
    build, change = desk
    a = build(); change(a, "en"); in_english = TOOLS[tool](a)
    b = build(); change(b, "ja"); in_japanese = TOOLS[tool](b)
    assert EAST.search(" ".join(t for _what, t in texts(in_japanese)))
    for lang in ("en", "de", "ja"):
        change(a, lang); change(b, lang)
        assert _different(texts(in_english), texts(in_japanese)) == [], lang


def test_two_english_texts_with_one_translation_are_told_apart(desk):
    build, change = desk
    rows = studio.STRINGS_I18N
    assert rows["Image viewer"]["ja"] == rows["Image Viewer"]["ja"]
    win = build(); change(win, "ja")
    for key in ("Image viewer", "Image Viewer"):
        box = QtWidgets.QDialog(win); label = QtWidgets.QPushButton(studio.tr(key), box)
        win._localize(box); change(win, "en")
        assert label.text() == key
        change(win, "ja")


@pytest.mark.parametrize("tool", sorted(TOOLS))
def test_a_tool_window_is_in_the_language_of_the_window_it_is_opened_from(desk, tool):
    """Another window was set to German last: the title of the feature inspection of a Japanese window was English."""
    build, change = desk
    a = build(); change(a, "ja"); alone = texts(TOOLS[tool](a))
    b = build(); change(b, "ja")
    other = build(); change(other, "de")
    assert _different(alone, texts(TOOLS[tool](b))) == []
    assert studio._UI_LANG["code"] == "de"                  # the language of the other window is as it was


@pytest.mark.parametrize("tool", sorted(TOOLS))
def test_a_tool_window_shown_again_is_in_the_language_of_now(desk, tool):
    """Opened in Japanese, closed, the language changed, opened again: as if it had been opened in that language."""
    build, change = desk
    a = build(); change(a, "ja"); TOOLS[tool](a).close()
    change(a, "de"); again = TOOLS[tool](a)
    b = build(); change(b, "de"); fresh = TOOLS[tool](b)
    if tool == "editor":                                            # a document more: the titles and buttons are compared
        assert again.windowTitle().rstrip(" *") == fresh.windowTitle().rstrip(" *")      # the second opening typed into it
        kinds = lambda w: sorted(t for what, t in texts(w) if what.startswith(("QPushButton", "QToolButton")))
        assert kinds(again) == kinds(fresh)
    else:
        assert _different(texts(again), texts(fresh)) == []


def test_the_choices_of_the_settings_are_in_the_language_of_now(desk, monkeypatch):
    build, change = desk
    win = build()
    seen = {}

    def run(dlg):
        for lang in ("ja", "ko", "de", "en", "de"):
            change(win, lang)
            seen.setdefault(lang, []).append([[w.itemText(i) for i in range(w.count())] for w in dlg._strip_combos + dlg._theme_combos])
        return QtWidgets.QDialog.Rejected
    monkeypatch.setattr(QtWidgets.QDialog, "exec", run)
    win._open_system_settings()
    assert seen["de"][0] == seen["de"][1]
    assert len({str(v[0]) for v in seen.values()}) == 4
    for lang in ("ja", "ko", "de", "en"):
        change(win, lang)
        for box, prefix, modes in zip(seen[lang][0], ("strip_", "overflow_"), (studio.studio_panels.STRIP_MODES, studio.studio_panels.OVERFLOW_MODES)):
            assert box == [studio.studio_panels.plain_text(win._actions[prefix + m].text()).split(": ", 1)[-1] for m in modes], lang


def test_no_makeshift_translation_is_shown():
    """A mark for "not translated yet" in front of the English ("UI-Hinweis: Editor") is never in a table."""
    with open(pathlib.Path(studio.__file__).parent / "studio_assets" / "i18n.json", encoding="utf-8") as f:
        tables = json.load(f)
    found, rows = [], 0
    for name, table in tables.items():
        for key, row in (table.items() if isinstance(table, dict) else ()):
            for lang, text in (row.items() if isinstance(row, dict) else ()):
                rows += 1
                if re.match(r"(UI-Hinweis|界面提示|介面提示|화면 안내|UI सूचना)\s*[:：]", str(text)) or re.fullmatch(
                        r"[^:：]{1,24}[:：]\s*" + re.escape(key), str(text)):
                    found.append((name, lang, text))
    assert rows > 5000 and found == []
