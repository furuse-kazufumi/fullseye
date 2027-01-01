"""A change of the language translates the words of the program and leaves the names of the user (2027-01-01).

An open window translated every entry of every list whose text was also a row of the table of words: a CSV column "gray"
became "グレー", and the run could no longer find it. The same held for the values of an operator's arguments."""
import csv
import json
import os

import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6 import QtWidgets  # noqa: E402

import studio  # noqa: E402

with open(os.path.join(os.path.dirname(studio.__file__), "studio_assets", "i18n.json"), encoding="utf-8") as _f:
    ROWS = json.load(_f)["strings"]
NAMES = ("gray", "operator", "level")                                # also words of the program


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "settings.ini"))
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    made = []

    def make(ops=()):
        model = studio.PipelineModel(studio.demo_image(64))
        for op in ops:
            model.add_stage(op, .5, .5)
        win, model = studio.build_window(model)
        win.show(); made.append(win); app.processEvents()
        return win, model
    yield make
    for win in made:
        win.close_guard = lambda: True
        win.quiesce(); win.close(); app.processEvents()
    studio._UI_LANG["code"] = "en"


def _csv(path):
    with path.open("w", newline="", encoding="utf-8") as f:
        out = csv.writer(f); out.writerow(NAMES)
        for p in range(10):
            for o in range(3):
                for r in range(3):
                    out.writerow(("gray%d" % p, "operator%d" % o, 10 + p * .7 + o * .1 + r * .02))


def test_the_names_are_words_of_the_program():
    assert all(ROWS[n]["ja"] != n for n in NAMES)


@pytest.mark.parametrize("lang", ["ja", "zh", "tw", "ko", "de", "hi"])
def test_csv_columns_keep_their_names_and_the_result(window, tmp_path, lang):
    win, _model = window()
    win._apply_language("en")
    _csv(tmp_path / "m.csv")
    dlg = win._open_ledger_runner("msa_gauge_rr"); dlg.show()
    dlg._load_csv(str(tmp_path / "m.csv"))
    columns = dlg._state["column_widgets"]
    for param, name in zip(("part", "operator", "value"), NAMES):
        columns[param].setCurrentText(name)
    before = dlg._run()
    assert before is not None, dlg._state["error"]
    label = dlg._state["csv_label"].text()
    for code in (lang, "en", lang):
        win._apply_language(code)
        for w in columns.values():
            assert [w.itemText(i) for i in range(w.count())] == list(NAMES)
        assert [columns[p].currentText() for p in ("part", "operator", "value")] == list(NAMES)
        assert dlg._state["csv_label"].text() == label and "90" in dlg._state["data_check"].text()
        after = dlg._run()
        assert after is not None, dlg._state["error"]
        for key in before:
            np.testing.assert_equal(after[key], before[key])


def test_only_marked_lists_change(window):
    """Every list of an open window: an entry without the mark of a word keeps its text, whatever the text is."""
    win, _model = window()
    dlg = QtWidgets.QDialog(win); lay = QtWidgets.QVBoxLayout(dlg)
    combo, lst = QtWidgets.QComboBox(), QtWidgets.QListWidget()
    table, tree, tabs = QtWidgets.QTableWidget(1, 3), QtWidgets.QTreeWidget(), QtWidgets.QTabWidget()
    edit = QtWidgets.QLineEdit("gray"); spin = QtWidgets.QComboBox(); spin.setEditable(True); spin.addItems(NAMES)
    combo.addItems(NAMES); lst.addItems(NAMES); table.setHorizontalHeaderLabels(NAMES); tree.setHeaderLabels(NAMES)
    table.setItem(0, 0, QtWidgets.QTableWidgetItem("gray"))
    for w in (combo, lst, table, tree, tabs, edit, spin):
        lay.addWidget(w)
    dlg.show()
    win._apply_language("ja")
    assert [combo.itemText(i) for i in range(3)] == [spin.itemText(i) for i in range(3)] == list(NAMES)
    assert [lst.item(i).text() for i in range(3)] == [table.horizontalHeaderItem(i).text() for i in range(3)] == list(NAMES)
    assert [tree.headerItem().text(i) for i in range(3)] == list(NAMES)
    assert table.item(0, 0).text() == edit.text() == "gray"
    dlg.close()


def test_the_lists_of_words_follow_the_language(window):
    win, _model = window()
    win._apply_language("ja")
    dlg = win._open_video_cube_panel()
    boxes = [w for w in dlg.findChildren(QtWidgets.QComboBox) if w.count()]
    assert len(boxes) == 3
    for lang in ("en", "ja"):
        win._apply_language(lang)
        for w in boxes:
            for i in range(w.count()):
                key = w.itemData(i, studio._WORD_ROLE)
                assert w.itemText(i) == (key if lang == "en" else ROWS[key]["ja"]) and key
    dlg.close()


def test_two_windows_keep_their_own_language(window):
    """The language of ``tr`` is shared; the rows of a window are written in the language of that window."""
    first, model = window(("gaussian", "threshold"))
    first._apply_language("ja")
    first._stage_list.setCurrentRow(1)
    want = first._stage_list.item(1).text()
    assert "領域" in want
    second, _m = window(("gaussian", "threshold"))
    second._stage_list.setCurrentRow(1)
    assert second._lang == "en" and "region" in second._stage_list.item(1).text()
    slider = first._knob_sliders[0]
    slider.setValue(slider.value() + 20)
    while first._knob_timer.isActive():
        QtWidgets.QApplication.processEvents()
    row = first._stage_list.item(1).text()
    assert "領域" in row and "region" not in row
    assert "region" in second._stage_list.item(1).text()
    assert studio._UI_LANG["code"] == "en"                          # and the shared one is put back


def test_the_python_editor_keeps_the_names_of_its_files(window):
    win, _model = window()
    win._insert_code_into_editor("x = 1\n")
    ed = win._pyedit
    for name in NAMES:
        ed["open_tab"]("y = 1\n", name)
    tabs, dlg = ed["tabs"], ed["dlg"]
    tabs.tabBar().moveTab(0, tabs.count() - 1)
    names, title = [tabs.tabText(i) for i in range(tabs.count())], dlg.windowTitle()
    assert set(NAMES) < set(names) and title.endswith(tabs.tabText(tabs.currentIndex()))
    for lang in ("ja", "en"):
        win._apply_language(lang)
        assert [tabs.tabText(i) for i in range(tabs.count())] == names
        assert dlg.windowTitle().endswith(tabs.tabText(tabs.currentIndex()))
    assert dlg.windowTitle() == title
    dlg.hide()


def test_the_values_of_arguments_keep_their_text(window):
    """A choice of an operator's argument is handed over as it stands, so it is never translated."""
    win, _model = window()
    dlg = win._open_ledger_runner("msa_gauge_rr"); dlg.show()
    box = QtWidgets.QComboBox(dlg); box.addItems(["gray", "level"])
    win._apply_language("ja")
    assert box.currentText() == "gray" and box.itemText(1) == "level"
