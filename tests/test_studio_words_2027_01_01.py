"""The words of the Studio window follow its language, and the two counts of the regions explain each other."""
import json
import os
import re

import numpy as np
import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtWidgets  # noqa: E402

import studio  # noqa: E402

LANGS = ("ja", "en", "zh", "tw", "ko", "de")
JA = re.compile("[ぁ-んァ-ヶ]")
OPS = ("otsu", "invert_region", "sk_clear_border", "count_obj")


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _plate(specks):
    """A bright plate with 6 dark holes and *specks* single dark pixels, each too small for the region table."""
    y, x = np.mgrid[:360, :480]
    img = np.full((360, 480), 0.1)
    img[20:340, 25:455] = 0.8
    for i in range(6):
        img[(y - 90 - 160 * (i // 3)) ** 2 + (x - 90 - 140 * (i % 3)) ** 2 <= 20 ** 2] = 0.1
    img[40, 60:60 + 4 * specks:4] = 0.1
    return img


@pytest.fixture
def window(app, monkeypatch, tmp_path):
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    made = []

    def make(specks=0, ops=OPS):
        model = studio.PipelineModel(_plate(specks))
        for op in ops:
            model.add_stage(op)
        win, model = studio.build_window(model)
        made.append(win)
        win.resize(1200, 900)
        win.show()
        win._stage_list.setCurrentRow(len(ops) - 1)
        app.processEvents()
        return win, model
    yield make
    for win in made:
        win.close_guard = lambda: True
        win.quiesce()
        win.close()
        app.processEvents()
    studio._UI_LANG["code"] = "en"


def _select(app, win, row):
    win._stage_list.setCurrentRow(row)
    app.processEvents()
    app.processEvents()


def _button(win):
    return win.findChild(QtWidgets.QAbstractButton, "see_regions_table")


@pytest.mark.parametrize("lang", [c for c in LANGS if c != "en"])
def test_the_rows_and_the_status_line_have_no_words_of_the_program(app, window, lang):
    win, model = window()
    model.output()
    win._apply_language(lang)
    _select(app, win, 2)
    rows = [win._stage_list.item(i).text() for i in range(4)]
    for row, op in zip(rows, OPS):
        said = row.split("->", 1)[1]
        assert not re.search(r"region|feature|obj|area|mean|\bcalc\b|cache" if lang != "de" else r"region:|feature|obj|area|mean|\bcalc\b|cache", said), row
        assert op in row
    assert " obj" not in win._img_info.text()
    text = studio._cache_text(model.cache_summary())
    assert "cache" not in text and "live" not in text and "4" in text


def test_english_rows_are_as_before(app, window):
    win, model = window()
    model.output()
    _select(app, win, 2)
    assert re.search(r"->  region: 6 obj, area=0\.0\d\d  ·  .* ms  ·  1\.3 MB  ·  ↺ cache$|⟳ calc$", win._stage_list.item(2).text())
    assert studio._cache_text(model.cache_summary()).startswith("cache ")


def test_a_run_is_called_a_run():
    for key in ("Current settings: changed / displayed result: run %d", "Current settings: unchanged / displayed result: run %d", "Run %d"):
        row = studio.STRINGS_I18N[key]
        assert "世代" not in row["ja"] and "代" not in row["zh"] + row["tw"] and "세대" not in row["ko"] and "Generation" not in row["de"]
        assert all(text.count("%d") == 1 for text in row.values())


@pytest.mark.parametrize("lang", LANGS)
def test_the_two_counts_explain_each_other(app, window, lang):
    win, model = window(specks=20)
    win._apply_language(lang)
    _select(app, win, 2)
    row, button = win._stage_list.item(2).text(), _button(win)
    digits = [int(n) for n in re.findall(r"\d+", button.text())]
    assert digits == [6, 20]                                    # 6 in the table, 20 small ones not
    assert studio.tr("region: %d obj (all), area=%s").split("%s")[0] % 26 in row
    assert button.width() >= button.sizeHint().width() and button.isVisibleTo(win)
    frame = button.parentWidget()
    assert button.geometry().right() <= frame.width(), (button.geometry(), frame.size())
    if lang != "en":
        assert button.text() != "See as a table (6, without 20 small ones)"


@pytest.mark.parametrize("lang", LANGS)
def test_without_small_regions_both_stay_short(app, window, lang):
    win, model = window()
    win._apply_language(lang)
    _select(app, win, 2)
    assert _button(win).text() == studio.tr("See as a table (%d)") % 6
    assert studio.tr("region: %d obj, area=%s").split("%s")[0] % 6 in win._stage_list.item(2).text()


def test_the_counts_are_those_of_the_table():
    rng = np.random.default_rng(1)
    raw = (rng.random((200, 300)) > 0.9).astype(float)
    shown, small = studio._region_table_counts(raw)
    objs, _ = studio.region_feature_objects(raw, min_area=studio._region_table_min_area(raw.size))
    assert shown == studio._region_table_count(raw) == min(len(objs), studio.REGION_TABLE_MAX)
    assert shown + small == studio.inspect_result(raw)["regions"] and small == studio.inspect_result(raw)["small_regions"]


def _texts(root):
    for w in [root] + root.findChildren(QtWidgets.QWidget):
        for name in ("text", "title", "windowTitle", "toolTip", "placeholderText"):
            get = getattr(w, name, None)
            if callable(get):
                yield get()
        if isinstance(w, QtWidgets.QComboBox):
            yield from (w.itemText(i) for i in range(w.count()))
        if isinstance(w, QtWidgets.QListWidget):
            yield from (w.item(i).text() for i in range(w.count()))
        if isinstance(w, QtWidgets.QTableWidget):
            yield from (w.horizontalHeaderItem(i).text() for i in range(w.columnCount()) if w.horizontalHeaderItem(i))


def test_open_tool_windows_change_to_english(app, window):
    win, model = window()
    win._apply_language("ja")
    _select(app, win, 2)
    opened = [win._feature_inspection["open"](), win._open_video_cube_panel(), win._open_eye_brain_panel()]
    opened[0]._feat["set_cloud"](np.random.default_rng(0).random((200, 3)))
    app.processEvents()
    assert sum(bool(JA.search(t)) for d in opened for t in _texts(d)) > 30
    checked = [opened[0]._feat["checks"].item(i).checkState() for i in range(3)]
    win._apply_language("en")
    app.processEvents()
    left = sorted({t for d in opened for t in _texts(d) if JA.search(t)})
    assert left == []
    assert [opened[0]._feat["checks"].item(i).checkState() for i in range(3)] == checked
    win._apply_language("ja")                                    # and back
    assert opened[0].windowTitle() == "特徴量の検査" and opened[0]._feat["checks"].item(0).text() == "面積"
    for d in opened:
        d.close()


def test_a_window_built_while_the_language_is_japanese_changes_to_english(app, window):
    studio._UI_LANG["code"] = "ja"                               # as beside a first window in Japanese
    win, _model = window()
    win._apply_language("ja")
    assert sum(bool(JA.search(t or "")) for t in _texts(win)) > 100
    win._apply_language("en")
    app.processEvents()
    assert sorted({t for t in _texts(win) if JA.search(t or "")}) == []


def test_every_new_row_has_the_languages():
    with open(os.path.join(os.path.dirname(studio.__file__), "studio_assets", "i18n.json"), encoding="utf-8") as f:
        rows = json.load(f)["strings"]
    for key in ("region: %d obj, area=%s", "region: %d obj (all), area=%s", "feature = %s", "image %s mean=%s", "See as a table (%d)",
                "See as a table (%d, without %d small ones)", "kept results %.1f / %.1f MB", "%d of %d stages", "bypass"):
        assert {"ja", "zh", "tw", "ko", "de"} <= set(rows[key]), key
        for text in rows[key].values():
            assert re.findall(r"%[.\d]*[dsf]", text) == re.findall(r"%[.\d]*[dsf]", key), (key, text)
