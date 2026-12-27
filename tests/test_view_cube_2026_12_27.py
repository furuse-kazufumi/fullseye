"""The cube of the 3-D window, the picture turned in its own plane, and the centre of rotation."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6 import QtCore, QtGui  # noqa: E402

import fullseye_view3d as v3  # noqa: E402
import fullseye_view_cube as cubes  # noqa: E402

V = np.array([[0, 0, 0], [4, 0, 0], [0, 3, 0], [0, 0, 2.0]]) + 5.0
F = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])


@pytest.fixture(scope="module")
def pane():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w = v3.pane_class(QtWidgets, QtGui, QtCore)()
    w.resize(500, 400)
    w.show()
    w.set_content(v3.pack((V, F), unit="mm"), 1)
    app.processEvents()
    yield w
    w.release()
    w.close()


def click(pane, at):
    B, T = QtCore.Qt.MouseButton, QtCore.QEvent.Type
    for kind, button, held in ((T.MouseMove, B.NoButton, B.NoButton), (T.MouseButtonPress, B.LeftButton, B.LeftButton),
                               (T.MouseButtonRelease, B.LeftButton, B.NoButton)):
        QtWidgets.QApplication.sendEvent(pane._cube, QtGui.QMouseEvent(kind, QtCore.QPointF(*at), QtCore.QPointF(*at), button, held,
                                                                       QtCore.Qt.KeyboardModifier.NoModifier))


def where(pane, point):
    x, y, _, _ = pane.camera().project(np.asarray(pane.scene.place(point), float)[None], pane.width(), pane.height())
    return np.array([x[0], y[0]], float)


def test_every_side_edge_and_corner_leads_to_its_view(pane):
    faces = cubes.faces()
    assert len(faces) == 26
    for d, corners in faces.items():
        yaw, pitch = cubes.view_of(d)
        pane.look((yaw + 25) % 360, max(-65, min(65, pitch + (20 if pitch <= 0 else -20))))
        click(pane, pane._cube._flat(corners.mean(0)[None])[0])
        seen = pane.view()
        assert seen["pitch"] == pytest.approx(pitch, abs=0.1), d
        assert abs(pitch) > 89 or abs((seen["yaw"] - yaw + 180) % 360 - 180) < 0.1, d


def test_curved_arrows_turn_the_picture_clockwise(pane):
    pane.look(0, 0)
    up = where(pane, [5, 5, 7]) - where(pane, [5, 5, 5])
    assert up[1] < 0 and abs(up[0]) < 1e-3
    middle = pane._cube._arrows()["roll_right"].at(4)
    click(pane, (middle.x(), middle.y()))
    turned = where(pane, [5, 5, 7]) - where(pane, [5, 5, 5])
    assert pane.view()["view"] == "0,0,45" and turned[0] > 0 > turned[1]
    pane.look(0, 0)                                              # a view that is asked for is upright
    assert pane.view()["view"] == "front"
    pane.set_view(view="30,20,45")
    assert (pane.view()["yaw"], pane.view()["pitch"], pane.view()["roll"]) == (30, 20, 45)


@pytest.mark.parametrize("pivot, point", [("origin", [0, 0, 0]), ("9,5,5", [9, 5, 5]), ("object", [7, 6.5, 6])])
def test_the_chosen_point_stays_where_it_is(pane, pivot, point):
    pane.set_about(None)
    pane.fit()
    pane.look(20, 15)
    before = where(pane, [6, 6, 6])
    pane.set_view(pivot=pivot)
    assert np.allclose(where(pane, [6, 6, 6]), before)           # choosing it moves nothing
    fixed = where(pane, point)
    pane._turn(40, -25)
    pane._roll_by(45)
    assert np.allclose(where(pane, point), fixed, atol=1e-6) and not np.allclose(where(pane, [6, 6, 6]), before, atol=1)
    assert pane.view()["pivot"] == pivot
    pane.set_view(pivot="view")
    assert "pivot" not in pane.view()


def test_wrong_words_are_refused(pane):
    for words in ({"pivot": "north"}, {"pivot": "1,2"}, {"pivot": "mark"}, {"view": "1,2,3,4"}, {"view": "10,20,nan"}):
        with pytest.raises(ValueError):
            pane.set_view(**words)


def test_the_cube_is_no_part_of_a_copied_picture(pane):
    pane.fit()
    with_cube = pane.picture(1.0)
    pane._cube.hide()
    without = pane.picture(1.0)
    pane._cube.show()
    assert with_cube == without
