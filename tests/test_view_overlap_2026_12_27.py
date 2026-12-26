"""Regions that lie on top of each other, and the way between a picture and its table of features."""
import numpy as np
import pytest
from _view_desk import ai, desk  # noqa: F401
from _view_features import app, pane, pane_type, scene  # noqa: F401
from PIL import Image
from PySide6 import QtCore, QtGui
from PySide6.QtTest import QTest

import fullseye_view as view
from fullseye_view_features_measure import by_size
from fullseye_view_features_model import FeatureModel, pack

Left, No, Ctrl = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, QtCore.Qt.KeyboardModifier.ControlModifier


def stack():
    """1 = large, 2 = small inside, 3 = middle around the small one, 4 = alone. At (30, 30) lie 2, 3, 1 in the order of their size."""
    masks = [np.zeros((80, 120), bool) for _ in range(4)]
    masks[0][10:60, 10:60] = masks[1][26:36, 26:36] = masks[2][20:45, 20:45] = masks[3][10:20, 80:110] = True
    return masks


def numbers(model):
    return model.numbers[model.selected].tolist()


def test_every_region_is_measured_whole():
    masks = stack()
    model = FeatureModel.from_labels(masks)
    assert model.value("area").tolist() == [m.sum() for m in masks]
    alone = [FeatureModel.from_labels([m]) for m in masks]
    for key in ("x", "y", "rect_length", "rect_width", "circularity"):
        assert model.value(key).tolist() == pytest.approx([float(a.value(key)[0]) for a in alone], rel=2.3e-10)
    assert (model.labels() > 0).sum() == sum(m.sum() for m in masks)
    again = FeatureModel.from_labels(model.labels())             # what the window saves can be opened again
    assert again.value("area").tolist() == model.value("area").tolist() and again.hits(30, 30) == model.hits(30, 30)
    assert FeatureModel.from_labels(np.array(masks)).hits(30, 30) == [1, 2, 0]


def test_order_is_by_area_then_number():
    assert by_size([3, 2, 1, 0], np.array([5, 9, 5, 1])).tolist() == [3, 0, 2, 1]
    same = np.zeros((20, 20), bool)
    same[5:10, 5:10] = True
    assert FeatureModel.from_labels([same, same.copy()]).hits(6, 6) == [0, 1]


def test_contours_and_wrong_lists():
    square = np.array([[10, 10], [10, 30], [25, 30], [25, 10]], float)      # row, column
    model = FeatureModel.from_labels({"shape": (50, 60), "cs": [square]})
    assert model.hits(29, 12) == [0] and model.hits(12, 29) == []
    with pytest.raises(ValueError, match="how large"):
        pack([square], kind="features")
    with pytest.raises(ValueError, match="region 2 of the list"):
        pack([np.ones((9, 9), bool), np.ones((8, 9), bool)])
    empty = FeatureModel.from_labels([np.zeros((9, 9), bool), np.ones((9, 9), bool)])
    assert empty.numbers.tolist() == [2]                         # the numbers are the places in the list


def test_clicks_go_through_the_stack():
    model = FeatureModel.from_labels(stack())
    seen = []
    for _ in range(4):
        model.pick(30, 30)
        seen.append(numbers(model))
    assert seen == [[2], [3], [1], [2]]
    model.pick(12, 12)
    assert numbers(model) == [1]
    model.pick(30, 30)
    assert numbers(model) == [2]                                 # another place: from the start
    model.pick(100, 70)
    assert numbers(model) == []


def test_ctrl_adds_and_removes_one_by_one():
    model = FeatureModel.from_labels(stack())
    model.pick(90, 15)
    seen = []
    for _ in range(4):
        model.pick(30, 30, how="toggle")
        seen.append(numbers(model))
    assert seen == [[2, 4], [2, 3, 4], [1, 2, 3, 4], [1, 3, 4]]
    assert model.marked()["clicked"] == {"point": [30, 30], "labels": [2, 3, 1]}


@pytest.fixture
def stacked(pane, app):
    pane.set_content(pack(stack(), kind="features"), 2, keep=False)
    app.processEvents()
    return pane


def point(pane, x, y):
    return QtCore.QPointF(*pane.canvas.to_widget(x + 0.5, y + 0.5)).toPoint()


def test_mouse_table_and_status(stacked, app):
    from fullseye_view_features_words import word
    text = word("Region {number} ({place} of {all} here)").format
    said = []
    stacked.status.connect(said.append)
    QTest.mouseClick(stacked.canvas, Left, No, point(stacked, 30, 30))
    assert numbers(stacked.model) == [2] and text(number=2, place=1, all=3) in said[-1]
    place = QtCore.QPointF(point(stacked, 30, 30))               # a quick second click comes as a double click
    for kind in (QtCore.QEvent.Type.MouseButtonDblClick, QtCore.QEvent.Type.MouseButtonRelease):
        app.sendEvent(stacked.canvas, QtGui.QMouseEvent(kind, place, QtCore.QPointF(stacked.canvas.mapToGlobal(place)), Left, Left, No))
    assert numbers(stacked.model) == [3] and text(number=3, place=2, all=3) in said[-1]
    assert stacked.model.by_person


def test_a_region_below_others_has_its_whole_outline(stacked, app):
    def magenta():
        image = stacked.canvas.overlay()[3]
        found = 0
        for x in range(10, 60):                                  # the upper edge of 1 and, below 3 and 2, nothing is missing
            c = image.pixelColor(point(stacked, x, 10) - QtCore.QPoint(stacked.canvas.overlay()[1], stacked.canvas.overlay()[2]))
            found += c.red() > 150 and c.green() < 120 and c.blue() > 150
        return found
    assert magenta() == 0
    stacked.model.select([1])
    assert magenta() == 50
    stacked.model.select([3])                                    # 3 lies under 2: its fill also goes through 2
    x, y = stacked.canvas.overlay()[1:3]
    inside = stacked.canvas.overlay()[3].pixelColor(point(stacked, 30, 30) - QtCore.QPoint(x, y))
    assert 0 < inside.alpha() < 255


def test_only_selected_rows(stacked):
    stacked.command("select 2,4")
    stacked.command("only selected")
    assert [r["number"] for r in stacked.model.rows()] == [2, 4]
    stacked.command("select 1")
    assert [r["number"] for r in stacked.model.rows()] == [1]
    stacked.command("select none")
    assert len(stacked.model.rows()) == 4


def test_a_program_does_not_change_what_the_person_selected(stacked):
    stacked.command("select 4")                                  # nobody has selected anything yet
    QTest.mouseClick(stacked.canvas, Left, No, point(stacked, 30, 30))
    for words in ("select 1", "select none", "look 4"):
        with pytest.raises(ValueError, match="the person has selected 2"):
            stacked.command(words)
    stacked.set_content(pack(stack(), kind="features", select="4"), 3)
    assert numbers(stacked.model) == [2] and "the selection of the person stays" in stacked.model.sentence()
    stacked.command("select 1 anyway")
    assert numbers(stacked.model) == [1] and stacked.model.marked()["by"] == "program"


def test_link_with_a_picture_window(stacked, app):
    from PySide6 import QtWidgets

    import fullseye_view_widget
    maker = getattr(fullseye_view_widget, "pane_class", None) or fullseye_view_widget.picture_pane_class
    other = maker(QtWidgets, QtGui, QtCore)()
    try:
        other.resize(500, 400)
        other.show()
        other.set_content(view.pack(np.full((80, 120), 90, np.uint8)), 1)
        app.processEvents()
        stacked.follow(other)
        canvas = other.canvas
        spot = canvas.mapFromScene(QtCore.QPointF(30.5, 30.5))
        before = canvas.viewport().grab().toImage()
        QTest.mouseClick(canvas.viewport(), Left, No, spot)
        QTest.mouseClick(canvas.viewport(), Left, No, spot)
        assert numbers(stacked.model) == [3]
        app.processEvents()
        assert canvas.viewport().grab().toImage() != before      # the outline is drawn there
        other.set_content(view.pack(np.full((40, 60), 90, np.uint8)), 2)      # another size: the link rests
        app.processEvents()
        QTest.mouseClick(canvas.viewport(), Left, No, canvas.mapFromScene(QtCore.QPointF(15.5, 15.5)))
        assert numbers(stacked.model) == [3]
        stacked.follow(None)
    finally:
        other.close()
        other.deleteLater()
        app.processEvents()


def test_command_line_and_list(desk, tmp_path, capsys):
    labels = np.zeros((60, 80), np.uint8)
    labels[5:15, 5:15], labels[20:40, 20:40], labels[45:50, 60:70] = 3, 7, 9
    Image.fromarray(labels).save(tmp_path / "l.png")
    assert view.cli(["show", str(tmp_path / "l.png"), "--labels", "3,7", "--window", "f"]) == 0
    assert view.cli(["show", "--labels", str(tmp_path / "l.png"), "--window", "p"]) == 0      # the file does not belong to --labels
    capsys.readouterr()
    assert view.cli(["windows", "list", "f"]) == 0
    out = capsys.readouterr().out
    assert ".labels=3,7" in out and ".labels_by=program" in out
    facts = view.windows("list", "f")["windows"][0]
    assert facts["kind"] == "features" and facts["marked"]["labels"] == [3, 7]
    assert view.windows("list", "p")["windows"][0]["kind"] == "picture"
    with pytest.raises(ValueError, match="no region 5"):
        view.show(labels, labels=[5], window="f")
