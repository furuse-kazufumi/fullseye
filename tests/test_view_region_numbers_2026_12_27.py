"""The numbers of the regions: automatic, all or off; the ones that matter are always there, and what is left out is told."""
import numpy as np
import pytest

import fullseye_view_features_model as features
import fullseye_view_features_words as words

pytest.importorskip("PySide6")
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

import fullseye_view_features_pane as view  # noqa: E402


@pytest.fixture
def pane():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    one = view.pane_class(QtWidgets, QtGui, QtCore)()
    one.resize(1000, 460)
    one.show()
    yield one
    one.close()
    app.processEvents()


def show(pane, labels, serial=1):
    pane.set_content(features.make_item(labels, np.zeros(labels.shape, np.uint8), labels=True), serial)
    QtWidgets.QApplication.processEvents()


def scene():
    """Six large regions, one tiny one alone (7), and four tiny ones (8..11) in a crowd without room beside them."""
    labels = np.zeros((300, 400), np.int32)
    for k in range(6):
        labels[20 + 90 * (k // 3):80 + 90 * (k // 3), 20 + 90 * (k % 3):80 + 90 * (k % 3)] = k + 1
    labels[240:243, 330:333] = 7
    return labels


def rows(pane):
    return [t[0] + 1 for t in pane.canvas.numbers()]


def test_a_small_region_gets_its_number_beside_it_with_a_line(pane):
    show(pane, scene())
    tags = {t[0] + 1: t for t in pane.canvas.numbers()}
    assert set(tags) == set(range(1, 8)) and all(tags[k][5] is None for k in range(1, 7)) and tags[7][5] is not None
    _, x, y, _, wide, line = tags[7]
    left, top = pane.canvas.to_widget(330, 240)
    right, bottom = pane.canvas.to_widget(333, 243)
    high = pane.canvas.fontMetrics().ascent()
    assert x - wide / 2 >= right or x + wide / 2 <= left or y - high / 2 >= bottom or y + high / 2 <= top      # not on the region


def test_states_and_the_same_setting_in_button_menu_command_and_next_result(pane):
    show(pane, scene())
    action = pane.actions_by_name["numbers"]
    assert action in pane.select_actions() and action in pane.menu_actions() and action.iconText() == words.word("numbers auto")
    for state in ("on", "off", "auto", "on"):
        action.trigger()
        assert pane.model.show_numbers == state and action.iconText() == words.word("numbers " + state) and words.word("numbers " + state) in action.text()
    pane.command("numbers off")
    assert action.iconText() == words.word("numbers off") and pane.canvas.numbers() == []
    pane._picture_clicked(331, 241, "set")
    assert rows(pane) == [7]                                     # the selected one stays
    show(pane, scene(), 2)
    assert pane.model.show_numbers == "off"
    with pytest.raises(ValueError, match="auto or on or off"):
        pane.command("numbers maybe")
    assert features.make_item(scene(), labels=True, numbers="on")["meta"]["numbers"] == "on"
    with pytest.raises(ValueError):
        features.make_item(scene(), labels=True, numbers="maybe")


def test_what_is_left_out_is_told_and_comes_back_with_the_zoom(pane):
    labels = np.arange(1, 1601, dtype=np.int32).reshape(40, 40).repeat(12, 0).repeat(12, 1)
    labels[::12] = labels[:, ::12] = 0
    show(pane, labels)
    told = []
    pane.status.connect(told.append)
    pane._say_where()
    pane.canvas.numbers()
    drawn, total = pane.canvas.left_out
    assert drawn < total == 1600 and words.word("numbers: {drawn} of {all}").format(drawn=drawn, all=total) in told[-1]
    pane._picture_clicked(18, 18, "set")
    assert rows(pane)[-1] == 42                                  # selected: always, and last, that is on top
    pane.canvas.zoom(8)
    pane.canvas.numbers()
    drawn, total = pane.canvas.left_out
    assert drawn == total > 0
    pane.canvas.fit()
    pane.command("numbers on")
    pane.canvas.numbers()
    assert pane.canvas.left_out == (1600, 1600)


def test_numbers_do_not_lie_on_each_other_when_automatic(pane):
    rng = np.random.default_rng(3)
    labels = np.zeros((400, 600), np.int32)
    for k in range(1, 120):
        y, x, h, w = rng.integers(0, 370), rng.integers(0, 560), rng.integers(3, 30), rng.integers(3, 40)
        labels[y:y + h, x:x + w] = k
    show(pane, labels)
    high = pane.canvas.fontMetrics().ascent()
    boxes = [(t[1] - t[4] / 2, t[2] - high / 2, t[1] + t[4] / 2, t[2] + high / 2) for t in pane.canvas.numbers()]
    assert len(boxes) > 20
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def test_the_region_under_the_mouse_has_its_number(pane):
    show(pane, scene())
    pane.command("numbers off")
    before = pane.canvas.grab().toImage()
    at = QtCore.QPointF(*pane.canvas.to_widget(50, 50))
    event = QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, at, pane.canvas.mapToGlobal(at), QtCore.Qt.MouseButton.NoButton, QtCore.Qt.MouseButton.NoButton,
                              QtCore.Qt.KeyboardModifier.NoModifier)
    pane.canvas.mouseMoveEvent(event)
    assert pane.canvas._hover == 0 and pane.canvas.grab().toImage() != before


def test_outline_fill_and_off(pane):
    show(pane, scene())
    x0, y0 = pane.canvas.overlay()[1:3]
    x, y = (int(v) for v in pane.canvas.to_widget(50, 50))

    def alpha():
        return int(np.asarray(pane.canvas.overlay()[4])[y - y0, x - x0] >> 24)
    assert alpha() == 0
    pane.command("regions fill")
    assert 0 < alpha() < 200
    pane.command("regions off")
    assert not (np.asarray(pane.canvas.overlay()[4]) >> 24).any()
    pane._picture_clicked(50, 50, "set")
    assert (np.asarray(pane.canvas.overlay()[4]) >> 24).any()    # the selected one stays


def test_many_regions_move_quickly(pane):
    import time
    labels = np.arange(1, 5001, dtype=np.int32).reshape(50, 100).repeat(20, 0).repeat(20, 1)
    labels[::20] = labels[:, ::20] = 0
    show(pane, labels)
    times = []
    for i in range(10):
        start = time.perf_counter()
        pane.canvas.zoom(1.2 if i % 2 else 1.5)
        pane.canvas.repaint()
        times.append(time.perf_counter() - start)
    assert sorted(times)[5] < 0.1
