"""The panel "choose features", the sets with a name, and what stays for the next window."""
import json

import numpy as np
import pytest

import fullseye_view_choice as choice
import fullseye_view_features_model as features
from fullseye_view_features_measure import COLUMNS

pytest.importorskip("PySide6")
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

import fullseye_view_features_pane as view  # noqa: E402

On, Off = QtCore.Qt.CheckState.Checked, QtCore.Qt.CheckState.Unchecked


@pytest.fixture
def file(tmp_path, monkeypatch):
    monkeypatch.setenv("FULLSEYE_WINDOWS", str(tmp_path / "data" / "windows.json"))
    return tmp_path / "data" / "windows.json"


def new_pane(**options):
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    labels = np.zeros((60, 80), np.int32)
    labels[5:20, 5:30], labels[30:50, 40:60] = 1, 2
    pane = view.pane_class(QtWidgets, QtGui, QtCore)()
    pane.resize(900, 420)
    pane.item = features.make_item(labels, labels.astype(np.uint8), labels=True, **options)
    pane.set_content(pane.item, 1)
    pane.show()
    return pane


def test_the_panel_has_every_feature_and_acts_at_once(file):
    pane = new_pane()
    pane.choose_dialog()
    parts = pane.chooser.parts
    assert set(parts["items"]) == set(COLUMNS) - {"red", "green", "blue", "pattern_overlap", "pattern_overlap_share"} == set(pane.model.keys)                   # from the one table
    parts["items"]["perimeter"].setCheckState(0, On)
    assert pane.model.columns[-1] == "perimeter" and pane.model.columns_by_person
    parts["items"]["area"].setCheckState(0, Off)
    assert "area" not in pane.model.columns
    parts["groups"]["moments"].setCheckState(0, On)
    assert set(features.SETS["moments"]) <= set(pane.model.columns)
    parts["groups"]["moments"].setCheckState(0, Off)
    assert not set(features.SETS["moments"]) & set(pane.model.columns)
    parts["search"].setText("perimeter")
    assert not parts["items"]["perimeter"].isHidden() and parts["items"]["mean"].isHidden()
    for key in list(pane.model.columns):
        parts["items"][key].setCheckState(0, Off)
    assert len(pane.model.columns) == 1                          # never an empty table
    pane.close()


def test_the_order_by_dragging(file):
    pane = new_pane()
    pane.choose_dialog()
    order, before = pane.chooser.parts["order"], list(pane.model.columns)
    assert order.model().moveRow(QtCore.QModelIndex(), 0, QtCore.QModelIndex(), 3)
    assert pane.model.columns == before[1:3] + before[:1] + before[3:]
    pane.close()


def test_the_choice_stays_for_the_next_result_and_the_next_window(file):
    pane = new_pane()
    pane.choose_columns(["solidity", "area"])
    pane.set_content(pane.item, 2)
    assert pane.model.columns == ["solidity", "area"]
    other = new_pane()
    assert other.model.columns == ["solidity", "area"] and other.model.columns_by_person
    assert new_pane(columns="mean").model.columns == ["mean"]    # asked for: that counts in a new window
    other.first_columns()
    assert new_pane().model.columns == list(features.SETS["overview"])


def test_sets_with_a_name(file):
    pane = new_pane()
    pane.choose_columns(["area", "circularity"])
    pane.choose_dialog()
    parts = pane.chooser.parts
    parts["names"].setCurrentText("硬貨 1")
    parts["save"]()
    assert json.loads(file.read_text(encoding="utf-8"))["features"]["sets"] == {"硬貨_1": ["area", "circularity"]}
    pane.first_columns()
    pane.command("columns 硬貨_1")
    assert pane.model.columns == ["area", "circularity"]
    assert new_pane(columns="硬貨_1").model.columns == ["area", "circularity"]
    assert "硬貨_1" in [a.text() for a in pane.columns_menu().actions()]
    parts["names"].setCurrentText("硬貨_1")
    parts["remove"]()
    assert choice.choices()["sets"] == {}
    with pytest.raises(ValueError):
        choice.set_name("area")
    pane.close()


def test_a_broken_file_is_no_reason_to_fail_and_nothing_is_kept_without_a_screen(file, monkeypatch):
    file.parent.mkdir()
    file.write_text("{ broken", encoding="utf-8")
    assert choice.choices() == {"columns": [], "sets": {}} and new_pane().model.columns == list(features.SETS["overview"])
    assert choice.keep(columns=["area"]) is False and file.read_text(encoding="utf-8") == "{ broken"
    monkeypatch.delenv("FULLSEYE_WINDOWS")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    assert choice.path_of_choices() is None and choice.keep(columns=["area"]) is False


def test_all_features_as_csv(file):
    pane = new_pane()
    pane.choose_columns(["area"])
    shown, whole = (pane._text_of(what, pane.model).splitlines()[0].split(",") for what in ("csv", "csv_all"))
    assert len(shown) == 2 and len(whole) == 1 + len(pane.model.keys)
    pane.close()
