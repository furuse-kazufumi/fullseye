# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Second review of 1.3.6, windows for regions and charts (REV136B 4, 5, 10, 20-22, 29-32, 53-60, 66, 67, 70).

What is expected comes from NumPy on the numbers of the picture or from a count by hand, never from the window itself."""
import csv
import io
import json
import math

import numpy as np
import pytest

import fullseye_view_chart_model as charts
import fullseye_view_conditions as conditions
import fullseye_view_features_measure as measuring
import fullseye_view_features_model as features
import fullseye_view_levels as levels
from fullseye_view_chart_model import Look, Model

LOOK = Look(measure=lambda text, size, bold=False: len(text) * size / 2)


def table_of(labels, **options):
    return features.FeatureModel(features.pack(labels, **{"labels": True, "columns": "area", **options}))


def three():
    """Areas 4, 9 and 20."""
    labels = np.zeros((20, 24), np.int32)
    labels[2:4, 2:4], labels[7:10, 8:11], labels[12:16, 15:20] = 1, 2, 3
    return labels


@pytest.fixture(scope="module")
def pane_type():
    from PySide6 import QtCore, QtGui, QtWidgets
    from fullseye_view_features_pane import pane_class
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    yield pane_class(QtWidgets, QtGui, QtCore)
    app.processEvents()


# -- 4: which rows are written ------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("only", [False, True, "selected"])
@pytest.mark.parametrize("sort", ["number", "area desc"])
def test_rows_of_a_file_do_not_depend_on_what_the_table_hides(only, sort):
    model = table_of(three(), where="area > 4", select=[1, 3], only=only, order=sort)
    numbers = {kind: [r["number"] for r in json.loads(model.to_json(kind))["regions"]] for kind in ("passing", "selected", "all")}
    written = [int(r["number"]) for r in csv.DictReader(io.StringIO(model.to_text(",", "passing")))]
    down = sort != "number"
    assert numbers == {"passing": [3, 2] if down else [2, 3], "selected": [3, 1] if down else [1, 3], "all": [1, 2, 3]}
    assert written == numbers["passing"]


def test_save_and_copy_of_the_window(pane_type, tmp_path):
    pane = pane_type()
    pane.set_content(features.pack(three(), labels=True, columns="area", where="area > 4", only="selected", select=[1]), 1)
    pane.save(tmp_path / "a.csv")
    rows = csv.DictReader(io.StringIO((tmp_path / "a.csv").read_text(encoding="utf-8-sig")))
    assert [int(r["number"]) for r in rows] == [2, 3]
    pane.command("only on")
    assert [int(r["number"]) for r in csv.DictReader(io.StringIO(pane._text_of("csv", pane.model)))] == [1]


def test_numbers_in_a_file_are_read_back_as_the_same_numbers():
    labels = three()
    model = table_of(labels, scale=1 / 3e4, unit="m", columns="area,x,rect_length")
    rows = list(csv.reader(io.StringIO(model.to_text(","))))[1:]
    for column, key in enumerate(("area", "x", "rect_length"), 1):
        assert [float(r[column]) for r in rows] == model.value(key).tolist()


# -- 5: numbers of regions beyond int64 ------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("numbers", [(1, 2 ** 63 + 5), (2 ** 63 + 5, 2 ** 63 + 6), (7, 2 ** 64 - 1), (2 ** 53 + 1, 2 ** 63 - 1)])
def test_large_numbers_of_regions_stay_what_they_are(numbers):
    labels = np.zeros((4, 6), np.uint64)
    labels[0, :2], labels[2, 1:5] = numbers
    model = table_of(labels)
    assert [r["number"] for r in json.loads(model.to_json())["regions"]] == list(numbers)
    assert [r[0] for r in list(csv.reader(io.StringIO(model.to_text(","))))[1:]] == [str(n) for n in numbers]
    assert np.array_equal(model.labels(), labels) and np.array_equal(model.kept(), labels)
    model.run("select %d" % numbers[1])
    assert model.selected.tolist() == [False, True]
    model.where("number == %d" % numbers[1])
    assert model.passing.tolist() == [False, True]
    with pytest.raises(ValueError, match="no region"):
        model.select([numbers[1] - 7])


def test_large_numbers_in_layers():
    layers = np.zeros((2, 6, 6), np.uint64)
    layers[0, 1:3, 1:3], layers[1, 2:5, 2:5] = 2 ** 63 + 1, 2 ** 63 + 2
    model = table_of(layers)
    assert model.numbers.tolist() == [2 ** 63 + 1, 2 ** 63 + 2] and np.array_equal(model.labels(), layers)


def test_numbers_beyond_64_bits_are_refused():
    with pytest.raises(ValueError, match="2\\*\\*64"):
        table_of(np.array([[0.0, 2.0 ** 64]]))


# -- 20: Esc while dragging ---------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("where", ["area > 4", "area > 4 and area < 20", "area == 9", "area >= 4 then top(area, 2)", "not (area > 9)", ""])
def test_a_drag_that_is_given_up_leaves_no_trace(pane_type, where):
    from PySide6 import QtCore
    pane = pane_type()
    pane.set_content(features.pack(three(), labels=True, columns="area", where=where, limits="area 5..15"), 1)
    table, model = pane.table, pane.model
    before = str(model.condition), model.passing.tolist(), [r.text() for r in model.board.rows], model.board.mode, dict(model.limits)
    box = QtCore.QRect(10, 20, 100, 30)
    for limits in (False, True):
        for x in (12, box.left() + round(model.part_of("area", 4) * 99), 60):
            table._begin_drag("area", box, x, limits)
            table._drag_to(x + 23)
            assert table.give_back()
            assert (str(model.condition), model.passing.tolist(), [r.text() for r in model.board.rows], model.board.mode, dict(model.limits)) == before
    assert pane.field.text() == before[0]


def test_a_drag_on_the_board_that_is_given_up(pane_type):
    from PySide6 import QtCore, QtGui
    pane = pane_type()
    pane.resize(900, 600)
    pane.set_content(features.pack(three(), labels=True, columns="area", where="area > 4 and area < 20"), 1)
    pane.show_board()
    bars = pane.board.rows[0].bars
    kinds, left = QtCore.QEvent.Type, QtCore.Qt.MouseButton.LeftButton

    def mouse(kind, x):
        spot = QtCore.QPointF(x, bars.height() / 2)
        return QtGui.QMouseEvent(kind, spot, spot, left, left, QtCore.Qt.KeyboardModifier.NoModifier)
    bars.mousePressEvent(mouse(kinds.MouseButtonPress, bars.box().left() + 2))
    bars.mouseMoveEvent(mouse(kinds.MouseMove, bars.box().left() + bars.box().width() // 2))
    assert str(pane.model.condition) != "area > 4 and area < 20"
    assert bars.give_back()
    assert str(pane.model.condition) == "area > 4 and area < 20" and pane.model.numbers[pane.model.passing].tolist() == [2]


# -- 29: what several parts for one column leave --------------------------------------------------------------------------------- #
def bars_at(angles):
    """A line of 11 pixels for each direction."""
    labels = np.zeros((30, 30 * len(angles)), np.int32)
    for i, angle in enumerate(angles):
        for t in np.linspace(-10, 10, 81):
            labels[round(15 - t * math.sin(math.radians(angle))), round(30 * i + 15 + t * math.cos(math.radians(angle)))] = i + 1
    return labels


@pytest.mark.parametrize("text, span, pieces", [
    ("orientation_deg >= 45 and orientation_deg <= -45", (), []),
    ("orientation_deg >= -45 and orientation_deg <= 45", (-45, 45), [(-45, 45)]),
    ("orientation_deg in [45, -45] and orientation_deg >= 60", (60, math.inf), [(60, math.inf)]),
    ("orientation_deg in [45, -45] and orientation_deg in [60, -30]", (60, -45), [(-math.inf, -45), (60, math.inf)]),
    ("orientation_deg in [45, -45] and orientation_deg in [-60, 60]", (), [(-60, -45), (45, 60)]),
    ("orientation_deg in [45, -45]", (45, -45), [(-math.inf, -45), (45, math.inf)]),
    ("area >= 10 and area <= 5", (), []),
    ("area > 5 and area <= 5", (), []),
    ("area >= 5 and area <= 5", (5, 5), [(5, 5)]),
    ("area > 5 and area < 9 and area >= 6", (6, 9), [(6, 9)]),
])
def test_the_span_of_a_column_is_what_all_parts_leave(text, span, pieces):
    model = table_of(bars_at([0, 30, 50, 90, -50, -30]), where=text)
    key = text.split()[0]
    assert model.condition.span(key) == span and model.condition.pieces(key) == pieces
    inside = [any(a <= v <= b for a, b in pieces) for v in model.value(key).tolist()]
    if ">" not in text.replace(">=", ""):
        assert model.passing.tolist() == inside
    if not span:
        assert {conditions.under(model, key, span, x, 100) for x in range(0, 100, 7)} == {conditions.NEW}


def test_a_condition_that_leaves_nothing_is_drawn_and_can_be_dragged(pane_type):
    from PySide6 import QtCore
    pane = pane_type()
    pane.resize(700, 400)
    pane.set_content(features.pack(bars_at([0, 90]), labels=True, columns="orientation_deg", where="orientation_deg >= 45 and orientation_deg <= -45"), 1)
    pane.grab()
    pane.table._begin_drag("orientation_deg", QtCore.QRect(0, 0, 100, 30), 40, False)
    pane.table._drag_to(60)
    low, high = pane.model.condition.span("orientation_deg")
    assert -90 < low < 0 < high < 90 and pane.model.passing.tolist() == [True, False]


def test_about_a_direction_near_the_end_of_the_axis():
    row = conditions.Row("orientation_deg", "near", 88, (5, False))
    assert row.span() == (83, -87)
    assert conditions.Row("orientation_deg", "near", 10, (5, False)).span() == (5, 15)
    assert conditions.Row("orientation_deg", "near", 10, (95, False)).span() == (-90, 90)


# -- 30: contrast beside regions of another layer ---------------------------------------------------------------------------------- #
def test_contrast_takes_no_pixel_of_another_region():
    first = np.zeros((12, 13), bool)
    first[4:6, 4:6] = True
    second = first.copy()
    second[4:6, 6] = True
    grey = np.full(first.shape, 7, np.uint16)
    grey[first], grey[4:6, 6] = 50, 3000
    model = table_of([first, second], image=grey)
    assert model.value("contrast")[0] == 43
    assert model.value("contrast")[1] == pytest.approx((4 * 50 + 2 * 3000) / 6 - 7, rel=1e-12)


def test_contrast_is_the_same_for_a_list_and_a_label_image():
    rng = np.random.default_rng(3)
    labels, grey = np.zeros((40, 50), np.int32), rng.integers(0, 4000, (40, 50)).astype(np.uint16)
    labels[5:9, 5:12], labels[11:20, 6:9], labels[9:12, 14:20] = 1, 2, 3
    whole = np.zeros_like(labels, bool)
    whole[30:33, 40:44] = True
    apart = table_of([labels == n for n in (1, 2, 3)] + [whole, whole], image=grey)       # the last two need two layers
    together = table_of(labels, image=grey)
    assert apart.layers is not None and len(apart.layers) == 2
    assert apart.value("contrast")[:3].tolist() == together.value("contrast").tolist()


# -- 31: contours ---------------------------------------------------------------------------------------------------------------------- #
def inside_by_hand(contour, y, x):
    """Even-odd rule for one point, or on the line."""
    odd = False
    for (y0, x0), (y1, x1) in zip(contour, np.roll(contour, -1, 0)):
        cross = (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)
        if abs(cross) < 1e-12 and min(x0, x1) <= x <= max(x0, x1) and min(y0, y1) <= y <= max(y0, y1):
            return True
        if (y0 <= y) != (y1 <= y) and x < x0 + (y - y0) / (y1 - y0) * (x1 - x0):
            odd = not odd
    return odd


def test_a_contour_holds_the_pixels_whose_centre_lies_in_it():
    rng = np.random.default_rng(1)
    for trial in range(150):
        contour = rng.uniform(-3, 14, (rng.integers(3, 9), 2))
        if trial % 3 == 0:
            contour = np.rint(contour)                           # corners on the pixels, lines through them
        elif trial % 3 == 1:
            contour = np.rint(contour * 2) / 2
        expected = np.array([[inside_by_hand(contour, y, x) for x in range(12)] for y in range(10)])
        assert np.array_equal(measuring._filled(contour, (10, 12)), expected), contour


def test_areas_of_contours():
    square = np.array([(0.75, 0.75), (0.75, 2.25), (2.25, 2.25), (2.25, 0.75)])
    assert table_of({"shape": (6, 6), "cs": [square, square * 2 + 0.25]}).value("area").tolist() == [4, 9]
    assert table_of({"shape": (6, 6), "cs": [np.array([(1, 1), (1, 3), (4, 3), (4, 1)])]}).value("area").tolist() == [12]
    line = np.array([(2, 1), (2, 4), (2, 2)])                    # there and back
    assert table_of({"shape": (6, 6), "cs": [line]}).value("area").tolist() == [4]


# -- 32: the command keeps the size of a pixel ------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("scale, unit", [(2, "px"), (0.5, "px"), (1 / 3, "px"), (1 / 3, "mm"), (1, "mm"), (1, "px")])
def test_the_command_repeats_the_condition_with_the_same_scale(scale, unit):
    labels = three()
    limit = 9 * scale ** 2
    model = table_of(labels, scale=scale, unit=unit, where="area >= %r" % limit)
    seen = {}

    class fullseye:                                              # noqa: N801 - the name in the command
        show = staticmethod(lambda value, kind, options: seen.update(options))
    eval(model.repeat("python"), {"fullseye": fullseye, "labels": labels})
    again = table_of(labels, **seen)
    assert model.passing.tolist() == again.passing.tolist() == [False, True, True]
    assert (again.scale, again.unit) == (model.scale, model.unit)
    assert ("scale" in seen) == (scale != 1 or unit != "px")
    for name, value in seen.items():
        assert '--set "%s=%s"' % (name, value) in model.repeat("cli")


# -- 53, 54: the zoomed picture ------------------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("shape", [(513, 513), (257, 300), (130, 259), (64, 64)])
def test_the_last_row_and_column_stay_in_the_reduced_picture(shape):
    from fullseye_view_features_pane import _halved
    for corner in ("row", "column"):
        picture = np.zeros((*shape, 3), np.uint8)
        picture[(-1, slice(None)) if corner == "row" else (slice(None), -1)] = 255
        small = _halved(picture)
        assert small.shape == ((shape[0] + 1) // 2, (shape[1] + 1) // 2, 3)
        side = small[-1] if corner == "row" else small[:, -1]
        assert (side == (255 if shape[corner == "column"] % 2 else 127)).all() or not shape[corner == "column"] % 2 and side.min() >= 126
        assert (small[:-1, :-1] == 0).all()


def test_the_last_row_is_seen_in_the_window(pane_type):
    labels = np.zeros((513, 513), np.int32)
    labels[-1] = 1
    pane = pane_type()
    pane.set_content(features.pack(labels, image=(labels * 255).astype(np.uint8), labels=True, columns="area"), 1)
    pane.canvas.resize(260, 260)
    pane.canvas.set_scale(0.4)
    ground = pane.canvas.ground()
    _, bottom = pane.canvas.to_widget(256, 512.5)
    assert max(ground.pixelColor(130, y).red() for y in range(int(bottom) - 2, int(bottom) + 2)) > 60


def test_no_outline_where_only_the_window_ends(pane_type):
    labels = np.zeros((300, 300), np.int32)
    labels[50:250, 50:250] = 1
    pane = pane_type()
    pane.set_content(features.pack(labels, labels=True, columns="area"), 1)
    canvas = pane.canvas
    canvas.resize(120, 100)
    canvas.set_scale(4)
    canvas.center(150, 150)
    over = canvas.overlay()[3]
    assert {over.pixelColor(x, y).alpha() for x in range(120) for y in (0, 50, 99)} == {0}
    canvas.center(50, 150)                                       # its left border runs through the window
    over = canvas.overlay()[3]
    line = [over.pixelColor(x, 50).alpha() for x in range(120)]
    assert line == [over.pixelColor(x, 0).alpha() for x in range(120)] and 255 in line[58:62] and set(line[64:]) == {0} and set(line[:56]) == {0}


def test_a_region_at_the_border_of_the_picture_keeps_its_outline(pane_type):
    pane = pane_type()
    pane.set_content(features.pack(np.ones((40, 40), np.int32), labels=True, columns="area"), 1)
    pane.canvas.resize(400, 400)
    pane.canvas.set_scale(5)
    image = pane.canvas.overlay()[3]
    assert [image.pixelColor(*at).alpha() for at in ((0, 100), (100, 0), (199, 100), (100, 199))] == [255] * 4


# -- 55: a histogram between two values ------------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("values, low, high", [
    (np.arange(5), 1.2, 2.8), (np.arange(5), 1, 3), (np.arange(200), 20.5, 90.5), (np.arange(256) / 255, 0.1001, 0.5), (np.arange(5), 1.2, 1.8),
    ((np.arange(256) / 255).astype(np.float32), 0.25, 0.75)])
def test_a_histogram_counts_nothing_beside_its_ends(values, low, high):
    counts, edges = levels.histogram(values, 7, low, high)
    assert counts.sum() == np.count_nonzero((values >= low) & (values <= high)) and len(edges) == len(counts) + 1


# -- 66: a condition on the number of a region on the board -------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("where, stay", [("number == 2", [2]), ("number in [2, 3] and area > 9", [3]), ("number >= 2 and number <= 2", [2]),
                                         ("number == 1 or area > 9", [1, 3]), ("top(number, 1)", [3])])
def test_the_board_shows_a_condition_on_the_number(pane_type, where, stay):
    pane = pane_type()
    pane.resize(900, 600)
    pane.set_content(features.pack(three(), labels=True, columns="area", where=where), 1)
    pane.show_board()
    pane.grab()
    assert pane.model.numbers[pane.model.passing].tolist() == stay
    text = pane.model.board.text()
    assert conditions.Condition(text, pane.model.names).test(pane.model.value, 3, pane.model.numbers).tolist() == pane.model.passing.tolist()


# -- 67: stacks of narrow masks -------------------------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("shape", [(2, 5, 3), (3, 7, 4), (5, 40, 3), (40, 6, 3)])
def test_a_stack_of_narrow_masks_is_a_stack(shape):
    masks = np.zeros(shape, bool)
    for i in range(shape[0]):
        masks[i, i % 3:i % 3 + 2, i % shape[2]] = True
    model = table_of(masks)
    assert model.count == shape[0] and set(model.value("area").tolist()) == {2} and model.shape == shape[1:]


def test_masks_saved_as_colour_and_mistakes():
    mask = np.zeros((40, 50), bool)
    mask[3:6, 4:9] = True
    for array in (np.repeat(mask[:, :, None], 3, 2), mask[:, :, None], (np.repeat(mask[:, :, None], 3, 2) * 255).astype(np.uint8)):
        assert features.FeatureModel(features.pack(array, columns="area")).value("area").tolist() == [15]
    colour = np.random.default_rng(0).random((40, 50, 3)) > 0.5
    with pytest.raises(ValueError, match="list of masks"):
        features.pack(colour)
    same = np.zeros((4, 9, 3), bool)                             # equal channels: the size of the picture tells what is meant
    same[1, 2:5] = True
    assert features.FeatureModel(features.pack(same, image=np.zeros((9, 3), np.uint8), columns="area")).shape == (9, 3)
    assert features.FeatureModel(features.pack(same, image=np.zeros((4, 9), np.uint8), columns="area")).shape == (4, 9)


# -- 10, 58: numbers and command of a profile ------------------------------------------------------------------------------------------------------- #
def test_distances_and_values_of_a_profile_keep_their_digits():
    data = np.random.default_rng(5).random((3, 9))
    model = Model(data, view="profile", units={"value": "DN", "length": "m", "per_pixel": 1.3e-7})
    rows = list(csv.reader(io.StringIO(model.text_table(","))))
    assert [float(r[0]) for r in rows[1:10]] == [i * 1.3e-7 for i in range(9)]
    assert [float(r[1]) for r in rows[1:10]] == data[1].tolist()
    edges = [r for r in rows[12:] if r]
    assert len(edges) == len(model.profile()["edges"]) > 0
    assert [float(r[0]) for r in edges] == [e["at"] for e in model.profile()["edges"]]
    assert [float(r[2]) for r in edges[:-1]] == [e["next"] for e in model.profile()["edges"][:-1]]


@pytest.mark.parametrize("options", [
    {"units": {"value": "DN", "length": "m", "per_pixel": 1e-7}}, {"units": {"length": "µm", "per_pixel": 2.5}, "line_width": 3, "edge_share": 0.6},
    {"channel": "green", "line": (0.1234567, 1.5, 7.7654321, 4)}, {"channels": True, "units": {"value": "my unit"}}, {}])
def test_the_command_of_a_profile_measures_the_same(options, tmp_path, capsys):
    import shlex
    from PIL import Image
    colour = np.random.default_rng(2).integers(0, 255, (9, 12, 3)).astype(np.uint8)
    Image.fromarray(colour).save(tmp_path / "a.png")
    path = (tmp_path / "a.png").as_posix()
    model = Model(colour, paths=[path], view="profile", **options)
    seen = []

    class fullseye:                                              # noqa: N801 - the name in the command
        show = staticmethod(seen.append)
    eval(model.commands()["python"], {"fullseye": fullseye, "image": colour, "chart": charts.chart})
    again = charts.from_item(seen[0])
    assert again.table() == model.table() and again.length_unit() == model.length_unit()
    words = shlex.split(model.commands()["shell"])
    assert words[:2] == ["fullseye", "chart"]
    assert charts.cli([*words[2:], "--save", str(tmp_path / "a.csv")]) == 0
    assert list(csv.reader(io.StringIO((tmp_path / "a.csv").read_text(encoding="utf-8-sig")))) == list(csv.reader(io.StringIO(model.text_table(","))))


# -- 21, 70: typed limits ------------------------------------------------------------------------------------------------------------------------------ #
def pictures():
    rng = np.random.default_rng(8)
    fine = 0.5 + rng.integers(0, 40, (60, 70)) * 1e-5
    return {"float64": fine, "float32": fine.astype(np.float32), "wide": rng.normal(0, 900, (60, 70)), "int64": rng.integers(-10 ** 7, 10 ** 7, (60, 70)),
            "uint8": rng.integers(0, 256, (60, 70)).astype(np.uint8), "colour": rng.random((60, 70, 3)), "nan": np.where(rng.random((60, 70)) < 0.1, np.nan, fine)}


@pytest.mark.parametrize("name", list(pictures()))
def test_a_typed_limit_selects_what_numpy_selects(name, tmp_path):
    image = pictures()[name]
    model = Model(image)
    values = model.picture.raw("grey")
    kind = values.dtype.type if values.dtype.kind == "f" else float
    some = np.sort(values[np.isfinite(values)])
    low, high = float(some[len(some) // 3]), float(some[len(some) // 2])
    space = {"image": image, "fullseye_view_chart_model": charts, "fullseye": __import__("fullseye")}
    for a, b in ((low, None), (low + abs(low) * 1e-6, None), (low, high), (low * 0.7 + high * 0.3, high), (float(some[-1]), None), (float(some[0]), low)):
        a = float(a)
        model.do("threshold %r" % a if b is None else "range %r %r" % (a, b))
        expected = (values >= kind(a)) & (values <= (kind(b) if b is not None else some[-1]))
        facts = model.selection()
        assert np.array_equal(model.mask(), expected), (a, b)
        assert facts["pixels"] == expected.sum() and facts["regions"] == charts.count_regions(expected)
        assert np.array_equal(model.mask(area=(5, 7, 40, 50)), expected[7:50, 5:40]) and np.array_equal(model.mask(step=3), expected[::3, ::3])
        command = model.commands()["python"]
        if name != "nan" or b is not None:
            mask = np.asarray(eval(command, space))
            assert np.array_equal(mask > 0.5 if mask.dtype != bool else mask, expected), command
        key, count = model.count_job() or (None, lambda: facts["regions"])
        assert count() == facts["regions"]


def test_the_examples_of_the_review():
    model = Model(np.array([[0.50001, 0.50010, 0.50019]]))
    model.do("threshold 0.50015")
    assert model.mask().tolist() == [[False, False, True]] and model.selection()["low"] == 0.50015
    model = Model(np.array([[0.234567, 1.0]]))
    model.do("threshold 1")
    assert model.mask().tolist() == [[False, True]]
    with pytest.raises(ValueError, match="expected values between"):
        model.do("threshold 1.01")


def test_whole_numbers_beyond_float64():
    image = np.array([[0, 2 ** 53, 2 ** 53 + 1, 2 ** 53 + 2]], np.int64)
    model = Model(image)
    model.do("threshold %d" % (2 ** 53 + 1))
    assert model.mask().tolist() == [[False, False, True, True]]
    assert charts.threshold(image, low=2 ** 53 + 1).tolist() == [[False, False, True, True]]
    assert charts.threshold(np.array([[3, 250]], np.uint8), low=-5, high=1000).all() and not charts.threshold(np.array([[3, 250]], np.uint8), low=300).any()


def test_dragging_one_line_keeps_the_number_typed_for_the_other():
    values = pictures()["float64"]
    model = Model(values)
    model.do("range 0.50005 0.50015")
    model.draw(800, 500, LOOK)
    x, y, w, h = model.frame["plot"]
    model.do("zoom 0.499 0.502")
    model.draw(800, 500, LOOK)
    at = model.frame["px"](model._borders()[0])
    assert model.hit(at, y + h / 2) in ("low", "high") and model.draw_over()
    assert model.press(at - 1, y + h / 2)
    model.drag(at - 200, y + h / 2)
    model.release()
    low, high = model.selected_values()
    assert low < 0.50005 and high == 0.50015
    assert np.array_equal(model.mask(), (values >= low) & (values <= 0.50015))


def test_a_typed_limit_holds_for_the_next_picture():
    first, second = np.array([[0.1, 0.5, 0.9, 1.4]]), np.array([[0.2, 0.50001, 1.2, 5.0]])
    model = Model(first)
    model.do("threshold 0.50001")
    model.replace([second])
    assert model.mask().tolist() == [[False, True, True, True]]
    model.do("range 0.3 1.2")
    model.replace([np.array([[0.2, 0.300001, 1.2, 1.20001, 70.0]])])
    assert model.mask().tolist() == [[False, True, True, False, False]]


# -- 22: hues ------------------------------------------------------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("start, stop, count", [(0, 0.1, 1), (0.3, 0.4, 1), (0.4, 0.6, 2), (359.95, 0.05, 2), (120, 120.2, 1), (-0.1, 0, 1), (0, 360, 720), (90, 90, 720),
                                                (0, 0.5, 1), (350, 20, 60)])
def test_a_narrow_range_of_hues_is_not_the_whole_turn(start, stop, count):
    rgb = np.array([[[255, 0, 0], [0, 255, 0], [0, 0, 255]]], np.uint8)
    model = Model(rgb, view="hue")
    model.select_hue(start, stop)
    assert model.hues[1] == count
    if count < 720:
        first = model.hues[0] / 2
        assert (start - first) % 360 <= 0.5 and ((stop - start) % 360) <= count / 2 + 0.5
    red = -model.hues[0] % 720 < count                           # half a degree is one step: the whole step in which the range lies
    assert model.mask()[0, 0] == red
    if count < 60:
        assert model.mask()[0, 1] == (start == 120) and not model.mask()[0, 2]


# -- 56, 57: statistics and the active picture --------------------------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("name", list(pictures()))
def test_statistics_come_from_the_numbers(name):
    model = Model(pictures()[name])
    values = model.picture.raw("grey")
    values = values[np.isfinite(values)].astype(np.float64)
    facts = model.statistics()
    assert facts["exact"] and facts["count"] == values.size and (facts["min"], facts["max"]) == (values.min(), values.max())
    assert facts["median"] == np.median(values)
    assert facts["mean"] == pytest.approx(values.mean(), rel=1e-12, abs=1e-9) and facts["std"] == pytest.approx(values.std(), rel=1e-10)


def test_statistics_of_two_equal_values_and_of_huge_ones():
    facts = Model(np.array([[0.25, 0.25]])).statistics()
    assert (facts["mean"], facts["median"], facts["std"]) == (0.25, 0.25, 0.0)
    facts = Model(np.array([[-1e300, 1e300, 1e300, 1e300]])).statistics()
    assert facts["mean"] == pytest.approx(5e299) and facts["std"] == pytest.approx(math.sqrt(0.75) * 1e300)


def test_the_summary_is_about_the_active_picture():
    first, second = np.full((2, 2), 200, np.uint8), np.array([[200, 0], [0, 0]], np.uint8)
    model = Model([first, second], names=["first", "second"], paths=["a.png", "b.png"])
    model.do("picture 2")
    text = model.do("threshold 128")
    facts = model.selection()
    assert facts["pixels"] == model.mask().sum() == 1 and facts["shares"] == {"first": 1.0, "second": 0.25}
    assert "1 pixels" in text and "mean 50," in text and "b.png" in model.command()
    model.do("picture 1")
    assert model.selection()["pixels"] == 4 and "a.png" in model.command()


# -- 59: slopes at the border ------------------------------------------------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("step", [1, 2, 3])
def test_slopes_are_the_same_in_both_directions(step):
    image = np.random.default_rng(4).integers(0, 200, (11, 14)).astype(np.uint8)
    rows, columns = (len(range(0, n, step)) for n in image.shape)
    across = charts.Picture(image)._gradient(slice(0, 11, step), step)
    down = charts.Picture(image.T)._gradient(slice(0, 14, step), step)
    gy, gx = np.gradient(image.astype(np.float64))
    assert across.shape == (rows, columns) and across == pytest.approx(np.hypot(gx, gy)[::step, ::step], rel=1e-5) and down.T == pytest.approx(across, rel=1e-6)
    ramp = np.tile(np.arange(4, dtype=np.uint8) * 6, (4, 1))
    assert (charts.Picture(ramp.T)._gradient(slice(0, 4), 1) == 6).all() and (charts.Picture(ramp.T)._gradient(slice(2, 4), 1) == 6).all()


# -- 60: the zoomed 2-D histogram ------------------------------------------------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("ends, width, ratio", [((10.5, 30.5, 10.5, 30.5), 800, 1.0), ((10.2, 14.9, 3.3, 200.7), 800, 1.0), ((0, 255, 0, 255), 220, 1.0), ((3.7, 251.2, 0, 255), 260, 1.0)])
def test_each_cell_stands_where_the_axis_has_it(ends, width, ratio):
    data = np.random.default_rng(6).random((40, 40))
    model = Model(data, view="joint", features=("grey", "grey"))
    ax, ay = model.picture.get(model._key()).axes
    model.zoom_to(ax.value(ends[0]), ax.value(ends[1]), ay.value(ends[2]), ay.value(ends[3]))
    scene = model.draw(width, 600, LOOK, ratio=ratio)
    counts = model.picture.get(model._key()).counts.reshape(256, 256)[:ay.count, :ax.count]
    px, py, box = model.frame["px"], model.frame["py"], model.frame["plot"]
    images = [s for s in scene if s[0] == "image" and s[1] < box[0] + box[2] - 1e-6]
    a0, a1, b0, b1 = model.visible()
    cells = np.argwhere(counts[int(b0):math.ceil(b1), int(a0):math.ceil(a1)]) + (int(b0), int(a0))
    assert len(cells) >= 5
    missed = []
    for j, i in cells:
        for part in (0.04, 0.5, 0.96):                           # near both borders of the cell and in its middle
            x, y = px(max(i, a0) * (1 - part) + min(i + 1, a1) * part), py(max(j, b0) * (1 - part) + min(j + 1, b1) * part)
            hits = [s for s in images if s[1] <= x <= s[1] + s[3] and s[2] <= y <= s[2] + s[4]]
            if not any(s[5][min(s[5].shape[0] - 1, int((y - s[2]) / s[4] * s[5].shape[0])), min(s[5].shape[1] - 1, int((x - s[1]) / s[3] * s[5].shape[1])), 3] for s in hits):
                missed.append((i, j, part))
    assert missed == []
    left, right = min(s[1] for s in images), max(s[1] + s[3] for s in images)
    assert left == pytest.approx(box[0]) and right == pytest.approx(box[0] + box[2])
