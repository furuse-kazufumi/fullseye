"""Many regions, each of one pixel: nothing is lost, nothing is made for each region, and the window goes on."""
import csv
import time

import numpy as np
import pytest

import fullseye_view_features_model as features

pytest.importorskip("PySide6")
from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

import fullseye_view_features_pane as view  # noqa: E402


def dots(side=600, step=2):
    labels = np.zeros((side, side), np.int32)
    count = len(range(0, side, step)) ** 2
    labels[::step, ::step] = np.arange(1, count + 1).reshape(-1, len(range(0, side, step)))
    return labels, count


@pytest.fixture
def pane():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    one = view.pane_class(QtWidgets, QtGui, QtCore)()
    one.resize(700, 420)
    one.show()
    yield one
    one.give_up()
    one.close()
    app.processEvents()


def show(pane, labels):
    pane.set_content(features.make_item(labels, np.zeros(labels.shape, np.uint8), labels=True), 1)
    QtWidgets.QApplication.processEvents()


def seen(pane):
    over = pane.canvas.overlay()
    return np.asarray(over[4]) >> 24


def test_more_than_the_old_limit_of_regions():
    assert features.MAX_REGIONS >= 1_000_000
    labels = np.arange(1, 2 * 710 * 500 + 1, dtype=np.int32).reshape(1000, 710)       # 710,000, side by side
    model = features.FeatureModel(features.make_item(labels, labels=True))
    assert model.count == labels.size and (model.value("area") == 1).all()
    assert model.select_area(0, 0, 710, 500) == 355_000
    facts = model.selection_facts()
    assert len(facts["labels"]) == 20 and facts["labels_total"] == 355_000


def test_not_one_pixel_is_lost_when_the_picture_is_small(pane):
    labels = np.zeros((3000, 4000), np.int32)
    spots = [(17, 33), (1501, 2222), (2999, 3999)]
    for i, (y, x) in enumerate(spots, 1):
        labels[y, x] = i
    show(pane, labels)
    canvas = pane.canvas
    assert canvas.scale < 0.2 and canvas.dense
    alpha = seen(pane)
    x0, y0 = canvas.overlay()[1:3]
    assert (alpha > 0).sum() <= 12                               # and they do not grow either
    for y, x in spots:
        a, b = canvas.to_widget(x + 0.5, y + 0.5)
        a, b = int(a) - x0, int(b) - y0
        assert alpha[max(0, b - 1):b + 2, max(0, a - 1):a + 2].any()


def test_the_density_does_not_paint_the_picture_over_and_outlines_come_back(pane):
    labels, _ = dots()
    show(pane, labels)
    assert pane.canvas.dense
    quarter = np.median(seen(pane))
    show_all = np.arange(1, 360_001, dtype=np.int32).reshape(600, 600)
    pane.set_content(features.make_item(show_all, np.zeros((600, 600), np.uint8), labels=True), 2)
    full = np.median(seen(pane))
    assert 0 < quarter < full < 255                              # more regions in the same place look denser
    told = []
    pane.status.connect(told.append)
    pane._say_where()
    assert "outlines" in told[-1] or "縁" in told[-1]
    pane.canvas.zoom(16 / pane.canvas.scale)
    QtWidgets.QApplication.processEvents()
    pane._say_where()
    assert not pane.canvas.dense and "outlines" not in told[-1] and "縁" not in told[-1]


def test_a_selected_pixel_is_not_hidden_by_its_outline(pane):
    labels, _ = dots()
    show(pane, labels)
    pane.canvas.zoom(9 / pane.canvas.scale)
    x, y = (int(v) // 2 * 2 for v in pane.canvas.middle)
    pane._picture_clicked(x, y, "set")
    assert pane.model.selected.sum() == 1
    left, top = pane.canvas.to_widget(x, y)
    a, b = pane.canvas.overlay()[1:3]
    inside = seen(pane)[int(top) - b + 3:int(top) - b + 6, int(left) - a + 3:int(left) - a + 6]
    edge = seen(pane)[int(top) - b:int(top) - b + 9, int(left) - a:int(left) - a + 9]
    assert (inside < 200).all() and (edge == 255).sum() >= 20


def test_a_long_table_is_written_beside_the_window(pane, tmp_path):
    labels, count = dots()
    show(pane, labels)
    told, path = [], tmp_path / "all.csv"
    pane.said.connect(told.append)
    pane.LONG = 1000
    pane._save_and_say(str(path))
    assert pane._job is not None and not path.exists()           # the window has its turn already
    end = time.monotonic() + 30
    while pane._job is not None and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)
    with open(path, encoding="utf-8-sig", newline="") as file:
        rows = list(csv.reader(file))
    assert len(rows) == count + 1 and rows[0][0] == "number" and [int(r[0]) for r in rows[1:]] == list(range(1, count + 1))
    other = tmp_path / "given_up.csv"
    pane._save_and_say(str(other))
    QtTest.QTest.keyClick(pane, QtCore.Qt.Key.Key_Escape)
    end = time.monotonic() + 10
    while time.monotonic() < end and len(told) and not told[-1].endswith(("given up", "取り消しました")):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)
    assert told[-1].endswith(("given up", "取り消しました")) and not other.exists()


def test_single_pixels_are_measured_as_the_full_way_does():
    from fullseye_view_features_measure import Runs, _shape, _shape_all, encode
    rng = np.random.default_rng(4)
    labels = np.zeros((200, 260), np.int32)
    labels[::3, ::3] = 1                                         # single pixels, also at the border
    labels[100:140, 100:150] = 0
    labels[104:120, 104:130], labels[125:127, 105:140], labels[130, 110:120] = 1, 1, 1
    from blob2d import blob_label
    index = np.asarray(blob_label(labels > 0)[0] if isinstance(blob_label(labels > 0), tuple) else blob_label(labels > 0)).astype(np.int32)
    order = np.concatenate([[0], rng.permutation(index.max()) + 1]).astype(np.int32)
    index = order[index]
    runs = Runs(*encode(index), index.shape, int(index.max()))
    fast, full = _shape(index, runs, True), _shape_all(index, runs, True)
    assert set(fast) == set(full)
    for key in full:
        assert np.asarray(fast[key], float) == pytest.approx(np.asarray(full[key], float), rel=1e-9, abs=1e-9, nan_ok=True), key


def test_what_a_pixel_does_not_have_is_no_value():
    labels = np.zeros((40, 40), np.int32)
    labels[2, 2], labels[6, 5:7], labels[10:20, 8], labels[25:35, 10:30] = 1, 2, 3, 4
    model = features.FeatureModel(features.make_item(labels, labels=True))
    none = {k: np.isnan(model.value(k)).tolist() for k in ("orientation_deg", "eccentricity", "rect_length", "circularity", "area", "x", "mu_xx")}
    assert none["orientation_deg"] == none["eccentricity"] == none["rect_length"] == [True, True, False, False]
    assert none["circularity"] == [True, True, False, False]
    assert not any(none["area"] + none["x"] + none["mu_xx"])
    assert model.text("circularity", model.value("circularity")[0]) == "–"
    for down in (False, True):
        model.sort("circularity", down)
        assert model.order[:2].tolist() == ([3, 2] if down else [2, 3])
    model.where("circularity > 0")
    assert model.counts()["passing"] == 2 and "2 have no circularity" in model.sentence()


def test_many_selected_numbers_do_not_lie_on_each_other(pane):
    labels, count = dots(1200)
    show(pane, labels)
    pane.command("where x > 600")
    pane.command("select all")
    tags = pane.canvas.numbers()
    high = pane.canvas.fontMetrics().ascent()
    boxes = [(t[1] - t[4] / 2, t[2] - high / 2, t[1] + t[4] / 2, t[2] + high / 2) for t in tags]
    assert not any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for i, a in enumerate(boxes) for b in boxes[i + 1:])
    told = []
    pane.status.connect(told.append)
    pane._say_where()
    assert str(count) in told[-1]


def test_a_condition_keeps_the_rows_and_a_selected_row_that_fails_looks_different(pane):
    labels = np.zeros((60, 60), np.int32)
    labels[5:15, 5:15], labels[5:15, 40:50] = 1, 2
    show(pane, labels)
    pane.command("where x > 30")
    pane.command("select all")
    assert pane.model.order.tolist() == [0, 1] and pane.model.passing.tolist() == [False, True]      # pale, not hidden
    table = pane.table
    image = table.viewport().grab().toImage()
    ratio = image.devicePixelRatio()
    colours = [image.pixelColor(int(3 * ratio), int((table.head + (k + 0.15) * table.row_height) * ratio)).name() for k in (0, 1)]
    assert colours[0] != colours[1]
    pane.command("only on")
    assert pane.model.order.tolist() == [1]                      # this hides them
