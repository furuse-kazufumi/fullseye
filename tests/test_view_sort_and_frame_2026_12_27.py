"""The table of features: sorting, and regions chosen with a rectangle."""
import time

import numpy as np
import pytest
from _view_desk import ai, desk  # noqa: F401
from _view_features import app, pane, pane_type, scene  # noqa: F401
from PySide6 import QtCore, QtGui
from PySide6.QtTest import QTest

import fullseye_view as view
from fullseye_view_features_model import FeatureModel, pack
from clockkit import limit

Left, No = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier
Shift, Ctrl = QtCore.Qt.KeyboardModifier.ShiftModifier, QtCore.Qt.KeyboardModifier.ControlModifier


def blocks(*sizes):
    """Separate blocks of 1 row; the size is the area."""
    labels = np.zeros((4 * len(sizes) + 2, max(sizes) + 4), np.int32)
    for i, size in enumerate(sizes):
        labels[4 * i + 2, 2:2 + size] = i + 1
    return labels


def rows(model):
    return model.numbers[model.order].tolist()


def test_three_clicks_numbers_and_ties():
    model = FeatureModel.from_labels(blocks(9, 10, 100, 9, 10))
    seen = []
    for _ in range(3):
        model.sort_step("area")
        seen.append(rows(model))
    assert seen == [[3, 2, 5, 1, 4], [1, 4, 2, 5, 3], [1, 2, 3, 4, 5]]      # as numbers, the smaller region number first


def test_second_column_and_lost_values():
    model = FeatureModel.from_labels(blocks(9, 10, 100, 9, 10))
    model.run("sort area:asc,number:desc")
    assert rows(model) == [4, 1, 5, 2, 3] and model.sort_text() == "area asc, number desc"
    model.sort("area")
    model.sort_step("y", second=True)                            # Shift + click: the lowest one first where the area is the same
    assert model.sorting == ("area", False) and rows(model) == [4, 1, 5, 2, 3]
    model._pixels["area"][1] = np.nan
    model._units.clear()
    for down in (False, True):
        model.sort("area", down)
        assert rows(model)[-1] == 2


def test_selection_stays_and_can_be_gathered():
    model = FeatureModel.from_labels(blocks(9, 10, 100, 9, 10))
    model.select([4, 1])
    model.sort("area", True)
    assert model.numbers[model.selected].tolist() == [1, 4] and model.labels().max() == 5
    model.run("gather on")
    assert rows(model) == [1, 4, 3, 2, 5]
    new = FeatureModel(pack(blocks(5, 6, 7, 8, 1), kind="features"), model)
    assert new.sorting == ("area", True) and new.gather and rows(new) == [4, 1, 3, 2, 5]
    text = new.to_text(columns=["area"]).splitlines()            # copies and files: the order that is seen, always with the number
    assert text[0].startswith("number") and [t.split(",")[0] for t in text[1:]] == ["4", "1", "3", "2", "5"]


def test_ten_thousand_rows_are_quick():
    labels = np.zeros((200, 200), np.int32)
    labels[::2, ::2] = np.arange(1, 10001).reshape(100, 100)
    model = FeatureModel.from_labels(labels)
    start = time.perf_counter()
    model.sort_step("x")
    assert len(model.order) == 10000 and time.perf_counter() - start < limit(1)


def test_rectangle_whole_or_touched():
    masks = [np.zeros((60, 60), bool) for _ in range(3)]
    masks[0][10:40, 10:40] = masks[1][20:25, 20:25] = masks[2][35:50, 35:50] = True
    model = FeatureModel.from_labels(masks)
    seen = lambda: model.numbers[model.selected].tolist()        # noqa: E731
    assert model.select_frame((10, 10, 30, 30)) == 2 and seen() == [1, 2]      # exactly the box of 1; 2 lies in 1 and counts too
    model.select_frame((11, 10, 30, 30))
    assert seen() == [2]
    model.select_frame((10, 10, 30, 30), rule="touch")
    assert seen() == [1, 2, 3]
    model.select_frame((45, 45, 100, 100), "set", "touch")       # over the edge of the picture
    assert seen() == [3]
    model.run("select + area 18,18,10,10")
    assert seen() == [2, 3]
    assert model.select_frame((0, 0, 5, 5)) == 0 and seen() == [] and model.marked()["frame"] == [0, 0, 5, 5]
    with pytest.raises(ValueError, match="inside"):
        model.select_frame((0, 0, 5, 5), rule="near")


def test_mouse_frame_after_zoom_and_escape(pane, app):
    canvas = pane.canvas
    canvas.zoom(2.0)

    def at(x, y):
        return QtCore.QPointF(*canvas.to_widget(x, y))

    def send(kind, x, y, keys=Shift, buttons=Left):
        app.sendEvent(canvas, QtGui.QMouseEvent(kind, at(x, y), QtCore.QPointF(canvas.mapToGlobal(at(x, y))), Left, buttons, keys))
    kinds = QtCore.QEvent.Type
    send(kinds.MouseButtonPress, 66, 15)
    send(kinds.MouseMove, 112, 62)
    before = canvas.middle
    send(kinds.MouseButtonRelease, 112, 62)
    assert pane.model.numbers[pane.model.selected].tolist() == [12] and canvas.middle == before
    assert pane.model.frame["rule"] == "inside" and pane.model.by_person
    send(kinds.MouseButtonPress, 0, 0)
    send(kinds.MouseMove, 100, 60)
    QTest.keyClick(canvas, QtCore.Qt.Key.Key_Escape)
    send(kinds.MouseButtonRelease, 100, 60)
    assert pane.model.numbers[pane.model.selected].tolist() == [12]      # nothing has changed


def test_command_and_list(desk, tmp_path, capsys):
    from PIL import Image
    Image.fromarray(blocks(9, 10, 100, 9, 10).astype(np.uint8)).save(tmp_path / "l.png")
    assert view.cli(["show", str(tmp_path / "l.png"), "--kind", "features", "--set", "select=1,2,3,4,5", "--sort", "area:desc,number:desc", "--window", "s"]) == 0
    view.windows("do", "s", what="select area 0,0,20,12")
    capsys.readouterr()
    assert view.cli(["windows", "list", "s"]) == 0
    out = capsys.readouterr().out
    assert ".sort=area desc, number desc" in out and ".labels=1,2" in out and ".frame=0,0,20,12" in out and ".frame_rule=inside" in out


def test_features_chosen_by_the_person_stay(pane):
    from fullseye_view_features_words import word
    pane.command("columns area,circularity")
    assert pane.model.columns == ["area", "circularity"]
    pane.command("sort area desc")
    said = []
    pane.status.connect(said.append)
    pane._toggle_column("area")                                  # the entry of the menu
    assert pane.model.columns == ["circularity"] and rows(pane.model)[0] == 12
    assert word("sorted by {name}, which is hidden").format(name=word("area") + " ▼") in said[-1]
    with pytest.raises(ValueError, match="the person has chosen the features circularity"):
        pane.command("columns area")
    pane.set_content(pack(blocks(5, 6), kind="features", columns="area"), 9)
    assert pane.model.columns == ["circularity"] and pane.model.sorting == ("area", True)
    pane.command("columns area anyway")
    assert pane.model.columns == ["area"]


def test_features_on_the_command_line(desk, tmp_path):
    from PIL import Image
    Image.fromarray(blocks(9, 10).astype(np.uint8)).save(tmp_path / "l.png")
    assert view.cli(["show", str(tmp_path / "l.png"), "--labels", "--features", "circularity,area", "--window", "f"]) == 0
    assert view.windows("list", "f")["windows"][0]["columns"] == ["circularity", "area"]


def test_the_menu_is_the_person(pane):
    pane._do("columns shape")
    before = list(pane.model.columns)
    pane._do("columns - %s" % before[0])                         # "Hide this column"
    assert pane.model.columns == before[1:] and pane.model.columns_by_person
