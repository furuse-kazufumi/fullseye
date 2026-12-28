"""One condition and all the ways to change it: field, board, histograms, list of names, samples, cells."""
import json
import math

import numpy as np
import pytest
from clockkit import limit
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

import fullseye_view_conditions as C
import selectcond
from fullseye_view_features_measure import COLUMNS
from fullseye_view_features_model import FeatureModel
from fullseye_view_features_words import LANGUAGES, WORDS
from _view_desk import empty_clipboard  # noqa: F401
from _view_features import app, pane, pane_type, scene  # noqa: F401

Qt = QtCore.Qt
Left, No, Shift, Ctrl = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier, Qt.KeyboardModifier.ControlModifier
INF = math.inf


@pytest.fixture
def many():
    """300 rectangles of many sizes and directions, one pixel among them."""
    rng = np.random.default_rng(4)
    labels = np.zeros((400, 600), np.int32)
    for i in range(300):
        y, x = 20 * (i // 30) * 2, 20 * (i % 30)
        h, w = rng.integers(1, 30), rng.integers(1, 18)
        labels[y:y + h, x:x + w] = i + 1
    return FeatureModel.from_labels(labels)


# -- one reader ------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("text, keeps", [
    ("area > 200", [7, 12]), ("area >= 200 and area <= 300", [3, 7]), ("200 <= area <= 300", [3, 7]), ("area = 200", [3]), ("面積 ≥ 200", [3, 7, 12]),
    ("area ＞ ２００", [7, 12]), ("area > 200 && area < 400", [7]), ("area < 20 || area > 1000", [9, 12]), ("AREA > 200 AND not area > 1000", [7]),
    ("area > 200 かつ area < 400", [7]), ("area<20または area>1000", [9, 12]), ("area / perimeter > 5", [12]), ("abs(area - 300) < 1", [7]),
    ("-area < -200", [7, 12]), ("(area + 100) / 2 > 150", [7, 12]), ("area > 2 * 100", [7, 12]),
    ("area in [200, 300]", [3, 7]), ("area not in [200, 300]", [9, 12]), ("top(area, 1)", [12]), ("bottom(area, 2)", [3, 9]), ("near(area, 290, 10%)", [7]),
    ("area < 1000 then top(area, 1)", [7]), ("nearest(3, 2, area)", [3, 7]), ("like(7, 5%, area)", [7]), ("", [3, 7, 9, 12]),
])
def test_the_field_reads_what_the_package_reads(scene, text, keeps):
    model = FeatureModel.from_labels(scene[0])
    model.where(text)
    assert model.numbers[model.passing].tolist() == keeps
    if text:                                                     # and what it shows is read again as the same
        shown = str(model.condition)
        assert shown.isascii()
        model.where(shown)
        assert model.numbers[model.passing].tolist() == keeps and str(model.condition) == shown


def test_the_shown_text_means_the_same_in_the_package(many):
    table = {k: many.value(k) for k in many.keys}
    for text in ("area > 100 and rect_width < 8", "面積 / 幅 > 12 or not 円形度 > 0.5", "top(area, 20) and rect_length in [5, 20]"):
        many.where(text)
        assert np.array_equal(selectcond.select_rows(table, str(many.condition), periods=C.PERIODS).keep, many.passing)


def test_a_region_without_a_value_meets_neither_a_condition_nor_its_opposite(many):
    lost = np.isnan(many.value("circularity"))
    assert lost.any()
    many.where("circularity > 0.5")
    first = many.passing
    many.where("not circularity > 0.5")
    assert not (first & lost).any() and not (many.passing & lost).any() and (first | many.passing | lost).all()


# -- the part of one column ------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("text, low, high, new", [
    ("", 200, 800, "area in [200, 800]"), ("", 200, None, "area >= 200"), ("", None, 800, "area <= 800"),
    ("area > 5 and holes == 0", 200, 800, "area in [200, 800] and holes == 0"), ("holes == 0 or holes > 3", 200, None, "(holes == 0 or holes > 3) and area >= 200"),
    ("area in [1, 2] and holes == 0", None, None, "holes == 0"), ("area > 5", None, None, ""),
    ("area >= 5 and holes == 0 and area <= 9", 6, 9, "area in [6, 9] and holes == 0"), ("holes == 0 then top(area, 3)", 5, None, "holes == 0 then top(area, 3) and area >= 5"),
])
def test_the_span_of_one_column_leaves_the_rest_alone(text, low, high, new):
    names = {k: k for k in COLUMNS}
    changed = C.Condition(text, names).with_span("area", low, high)
    assert changed == new
    if low is not None or high is not None:
        assert C.Condition(changed, names).span("area") == (-INF if low is None else low, INF if high is None else high)


# -- the board --------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("text, mode, rows", [
    ("area >= 200", "all", [("area", ">=", 200, None)]), ("area > 200", "all", [("area", ">", 200, None)]),
    ("area >= 200 and holes == 0 and area <= 800", "all", [("area", "in", 200, 800), ("holes", "==", 0, None)]),
    ("area < 20 or area > 1000", "any", [("area", "<", 20, None), ("area", ">", 1000, None)]),
    ("near(area, 200, 10%) and top(mean, 3)", "all", [("area", "near", 200, (10.0, True)), ("mean", "top", 3, None)]),
    ("area / perimeter > 3 and holes != 1", "all", ["area / perimeter > 3", ("holes", "!=", 1, None)]),
    ("(area > 3 or holes > 1) and mean < 9", "all", ["area > 3 or holes > 1", ("mean", "<", 9, None)]),
    ("area > 3 then holes > 1 and mean < 9", "all", ["area > 3", ("holes", ">", 1, None), ("mean", "<", 9, None)]),
    ("not area > 3", "all", ["not area > 3"]), ("area not in [1, 5]", "all", ["area not in [1, 5]"]),
])
def test_a_condition_becomes_rows_and_the_rows_give_it_back(text, mode, rows):
    names = {k: k for k in COLUMNS}
    condition, board = C.Condition(text, names), C.Board()
    board.follow(condition)
    assert board.mode == mode
    assert [r.text() if r.how == "text" else (r.key, r.how, r.a, r.b) for r in board.rows] == rows
    again = C.Condition(board.text(), names)
    rng = np.random.default_rng(0)
    table = {k: rng.integers(0, 12, 500).astype(float) * f for k, f in (("area", 80), ("holes", 1), ("mean", 3), ("perimeter", 20))}
    assert np.array_equal(again.test(table.__getitem__, 500), condition.test(table.__getitem__, 500))
    board.follow(again)
    assert board.text() == str(again)


def test_a_row_that_is_off_is_kept_and_a_change_elsewhere_does_not_lose_it(many):
    many.where("area >= 100 and rect_width <= 8")
    many.board.rows[1].on = False
    many.where(many.board.text())
    assert str(many.condition) == "area >= 100" and len(many.board.rows) == 2
    many.set_range("area", 50, 200)
    assert [(r.key, r.on) for r in many.board.rows] == [("area", True), ("rect_width", False)]
    many.board.rows[1].on = True
    assert many.board.text() == "area in [50, 200] and rect_width <= 8"


def test_a_new_question_gets_numbers_that_make_sense(many):
    board = many.board
    board.add(many, "area")
    first = board.rows[0].a
    for how in C.HOWS:
        board.change(many, 0, how=how)
        row = board.rows[0]
        many.where(board.text())
        assert row.how == how and (row.b is not None) == (how in ("in", "near"))
    board.change(many, 0, key="rect_width", how=">=")
    assert board.rows[0].key == "rect_width" and board.rows[0].a != first and 0 < many.passing.sum() < many.count
    board.change(many, 0, how="in")
    board.change(many, 0, a=20, b=3)
    assert (board.rows[0].a, board.rows[0].b) == (3, 20)


def test_steps_cannot_be_joined_with_any(many):
    many.where("area > 3 then top(area, 9)")
    many.board.mode = C.ANY
    with pytest.raises(ValueError, match="then"):
        many.board.text()


def test_the_window_shows_one_condition_in_every_place(pane):
    pane.show_board(True)
    pane.set_where("area >= 100")
    row = pane.board.rows[0]
    assert row.a.text() == "100" and pane.field.text() == "area >= 100"
    row.how.setCurrentIndex(row.how.findData("in"))
    row.how.activated.emit(row.how.currentIndex())
    row.a.setText("150")
    row.a.textEdited.emit("150")
    row.b.setText("400")
    row.b.textEdited.emit("400")
    assert pane.field.text() == "area in [150, 400]" and pane.model.condition.span("area") == (150, 400)
    pane._ranged("area", 200, None, False)                       # dragged in the heading
    assert row.a.text() == "200" and row.how.currentData() == ">=" and pane.field.text() == "area >= 200"
    pane.field.setText("holes == 1 or area < 20")
    pane.field.textEdited.emit(pane.field.text())
    assert pane.model.board.mode == "any" and pane.board.any.isChecked() and len(pane.board.rows) == 2
    assert "2" in pane.board.left.text() and "4" in pane.board.left.text()
    pane.board.rows[1].on.setChecked(False)
    assert pane.field.text() == "holes == 1" and len(pane.board.rows) == 2
    pane.board.rows[0].gone.click()
    assert pane.field.text() == "" and pane.model.passing.all()


def test_an_opened_board_changes_nothing_yet(pane):
    pane.show_board(True)
    assert pane.model.passing.all() and pane.field.text() == "" and len(pane.board.rows) == 1
    pane.board.rows[0].on.setChecked(True)
    assert pane.field.text().startswith("area >= ")
    QTest.keyClick(pane.board, Qt.Key.Key_Escape)
    assert not pane.board_open


def test_what_is_no_row_is_shown_and_survives(pane):
    pane.show_board(True)
    pane.set_where("area / perimeter > 1 and area >= 100")
    assert "area / perimeter > 1" in pane.board.rows[0].text.text() and pane.board.rows[0].text.isVisible()
    pane.board.rows[1].a.setText("250")
    pane.board.rows[1].a.textEdited.emit("250")
    assert pane.field.text() == "area / perimeter > 1 and area >= 250"


@pytest.mark.parametrize("width", [400, 430, 700, 1200])
def test_a_narrow_window_shows_every_part_of_a_row(pane, app, width):
    pane.resize(width, 640)
    pane.set_where("area in [60, 900] and circularity >= 0.6")
    pane.show_board(True)
    app.processEvents()
    assert pane.width() == width
    for row in pane.board.rows:
        for part in (row.on, row.key, row.how, row.bars, row.a, row.lost, row.gone):
            box = QtCore.QRect(part.mapTo(pane, QtCore.QPoint(0, 0)), part.size())
            assert part.isVisible() and box.left() >= 0 and box.right() < width and part.width() > 8


# -- cells ---------------------------------------------------------------------------------------------------------- #
def test_from_the_value_of_a_cell(scene):
    model = FeatureModel.from_labels(scene[0])
    row = model.numbers.tolist().index(7)
    assert C.cell_text(model, "area", row, ">=") == "area >= 300" and C.cell_text(model, "area", row, "near") == "near(area, 300, 10%)"
    model.where("area <= 500 and holes == 0")
    assert C.cell_text(model, "area", row, ">=") == "area in [300, 500] and holes == 0"
    assert C.cell_text(model, "area", row, "<=") == "area <= 300 and holes == 0"
    model.where("area <= 100")
    assert C.cell_text(model, "area", row, ">=") == "area >= 300"  # nothing would be left between the two


def test_the_menu_of_a_cell_has_the_three_ways(pane):
    x, wide = next((x, w) for k, x, w in pane.table.places() if k == "area")
    at = QtCore.QPoint(x + 5, pane.table.head + pane.table.row_height // 2)
    QTest.mousePress(pane.table.viewport(), Qt.MouseButton.RightButton, No, at)
    found = [a for a in pane.menu_actions() if a is not None and "200" in a.text()]
    assert len(found) == 3
    found[0].trigger()
    assert pane.field.text() == "area >= 200"


# -- samples --------------------------------------------------------------------------------------------------------- #
def test_who_proposes_can_be_exchanged(pane, monkeypatch):
    asked = []

    def mine(model, good, bad):
        asked.append((good, bad))
        return C.Proposal("area in [100, 400]", {"area": (100, 400)}, note="mine")
    monkeypatch.setitem(C.PROPOSERS, "samples", mine)
    monkeypatch.setattr(C, "proposers", lambda: ["samples"])
    pane.show_board(True)
    for number, keep in ((3, True), (12, True), (7, False)):
        pane.model.select([number])
        pane.mark_samples(keep)
    assert pane.model.samples == {3: True, 12: True, 7: False} and pane.board.ask.isEnabled()
    pane.board.ask.click()
    found = pane.board.proposal
    assert asked == [([3, 12], [7])] and found.lost == [12] and found.kept == [7] and found.wrong == 2      # counted here, not believed
    assert "area in [100, 400]" in pane.board.offered.text() and "mine" in pane.board.offered.text() and pane.field.text() == ""
    pane.board.take.click()
    assert pane.field.text() == "area in [100, 400]" and not pane.board.offer.isVisible()
    pane.model.select([3])
    pane.mark_samples(True)                                      # the same mark again takes it away
    assert 3 not in pane.model.samples


def test_samples_with_object_suggest(scene):
    pytest.importorskip("objtable")
    model = FeatureModel.from_labels(scene[0], scene[1])
    with pytest.raises(ValueError, match="at least one"):
        C.propose(model)
    model.samples = {3: True, 7: True, 9: False, 12: False}
    found = C.propose(model)
    assert found.wrong == 0 and found.where
    model.where(found.where)
    assert set(model.numbers[model.passing].tolist()) == {3, 7}


# -- the list of names -------------------------------------------------------------------------------------------------- #
def test_every_column_is_in_the_list_once_with_all_that_is_needed(many):
    rows = C.names(many)
    assert len(rows) == len(COLUMNS) > 30
    assert sorted(r["key"] for r in rows) == sorted(COLUMNS)
    assert all(r["title"] and r["meaning"] and r["group"] in C.GROUPS for r in rows)
    places = [C.GROUPS.index(r["group"]) for r in rows]
    assert places == sorted(places)
    area = next(r for r in rows if r["key"] == "area")
    assert area["shown"] and area["unit"] == "px²" and (float(area["low"]), float(area["high"])) == (many.value("area").min(), many.value("area").max())
    assert not next(r for r in rows if r["key"] == "mean")["there"]          # there is no picture
    assert [r["key"] for r in C.names(many, "円形度")] == ["circularity"] == [r["key"] for r in C.names(many, "compactness")]


def test_the_meanings_come_from_the_dictionary_of_the_package():
    objtable = pytest.importorskip("objtable")
    known = objtable.object_items(ndim=2, lang="ja")
    for key, item in C.ITEM_OF.items():
        assert item in known["name"], key
        assert C.meaning(key, "ja") == known["definition"][known["name"].index(item)]


def test_a_shared_name_has_the_same_values_in_both_tables():
    """The list says that both are the same: the numbers must agree."""
    objtable = pytest.importorskip("objtable")
    rng = np.random.default_rng(2)
    labels = np.zeros((90, 120), np.int32)
    for i in range(12):
        y, x = 30 * (i // 4), 30 * (i % 4)
        labels[y + 2:y + 28, x + 2:x + 28][rng.random((26, 26)) < 0.75] = i + 1
    picture = rng.integers(0, 255, (90, 120, 3), np.uint8)
    model = FeatureModel.from_labels(labels, picture)
    model.set_pattern("circle 50,40,30")
    table = objtable.object_table(labels, picture, pattern=model.pattern["mask"], features=[C.ITEM_OF[k] for k in model.keys if k in C.ITEM_OF])
    for key in C.ITEM_OF:
        ours, theirs = np.asarray(model.value(key), float), np.asarray(table[C.ITEM_OF[key]], float)
        assert ours == pytest.approx(theirs, rel=1e-6, abs=1e-6, nan_ok=True), key


def test_the_names_of_object_table_are_read_too(scene):
    model = FeatureModel.from_labels(scene[0], scene[1])
    model.where("mean_gray >= 0 and euler_number == 1 and col_min >= 0")
    assert str(model.condition) == "mean >= 0 and euler == 1 and box_x >= 0"
    with pytest.raises(ValueError, match="did you mean rect_width"):       # there it is the upright box, in the heading the rotated one
        model.where("width > 3")


def test_object_select_reads_what_the_window_copies():
    objtable = pytest.importorskip("objtable")
    if not hasattr(objtable, "_WINDOW_NAMES"):
        pytest.skip("object_select does not know the names of the window yet")
    assert objtable._WINDOW_NAMES == {k: v for k, v in C.ITEM_OF.items() if k != v}


def test_a_hidden_name_is_pale_and_brings_its_column(pane):
    pane.show_names(True)
    assert "major" not in pane.model.columns
    pane.field.setText("area > 100")
    pane.field.setCursorPosition(10)
    pane.use_name("major")
    assert pane.field.text() == "area > 100 and major " and "major" in pane.model.columns
    pane._take_hint(len(pane.field.text()), len(pane.field.text()), "> 3")
    assert str(pane.model.condition) == "area > 100 and major > 3"


def test_the_list_as_a_table_and_as_a_page(pane, tmp_path, empty_clipboard):  # noqa: F811
    lines = pane._text_of("names", pane.model).rstrip("\n").split("\n")
    assert len(lines) == len(COLUMNS) + 1 and len({line.count("\t") for line in lines}) == 1
    pane.save_names(str(tmp_path / "names.html"))
    page = (tmp_path / "names.html").read_text(encoding="utf-8")
    assert all("<code>%s</code>" % k in page for k in COLUMNS) and page.startswith("<!DOCTYPE html>")
    assert "area\t" in pane.command("names") and "rect_length" in pane.command("names")


def test_the_turning_column_is_only_there_when_the_dictionary_has_it(pane, monkeypatch):
    pane.show_names(True)
    monkeypatch.setattr(C, "_dictionary", lambda language="en": {})
    pane.names.fill()
    assert not pane.names.turn.isVisible() and pane.names.tree.columnCount() == 4
    monkeypatch.setattr(C, "_dictionary", lambda language="en": {
        "area": {"definition": "a", "turning": "same"}, "width": {"definition": "w", "turning": "turns", "turning_hint": "use rect_length"}})
    pane.names.fill()
    assert pane.names.turn.isVisible() and pane.names.tree.columnCount() == 5
    assert [r["key"] for r in C.names(pane.model, turn="turns")] == ["box_w"]
    pane.set_where("box_w > 3")
    pane.show_board(True)
    assert "use rect_length" in pane.board.rows[0].note.text() and pane.board.rows[0].note.isVisible()


def test_the_names_below_the_headings_can_be_switched(pane):
    before = pane.table.head
    pane.actions_by_name["head_names"].trigger()
    assert pane.table.head > before and pane.actions_by_name["head_names"].isChecked()
    pane.grab()
    pane.actions_by_name["head_names"].trigger()
    assert pane.table.head == before


# -- while typing ------------------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("text, first", [
    ("ar", "area"), ("面", "area"), ("円形", "circularity"), ("Fläche", "area"), ("area > 200 and circ", "circularity"), ("area > 200 or 幅", "rect_width"),
    ("area ", ">="), ("area > 200 ", "and"), ("area > 200 a", "and"), ("to", "top("), ("(ar", "area"), ("not ar", "area"), ("top(ar", "area"), ("width", "rect_width"),
])
def test_what_is_offered(many, text, first):
    start, end, found = C.complete(many, text)
    offered = [f["insert"].strip() for f in found]
    assert first in offered[:4], offered[:6]
    assert text[start:end] == text[len(text) - (end - start):]


def test_every_example_is_read(many):
    assert len(C.examples(many)) == 5
    for text in C.examples(many):
        many.where(text)
        assert 0 < many.passing.sum() < many.count, text


def test_a_wrong_name_is_repaired_with_one_click(pane):
    pane.field.setFocus()
    pane.field.setText("aera > 250 and hole == 0")
    pane.field.textEdited.emit(pane.field.text())
    assert pane._error and pane.hints.topLevelItemCount() >= 2 and pane.hints.isVisible()
    pane.hints.take(pane.hints.topLevelItem(0))
    assert pane.field.text() == "area > 250 and hole == 0"
    pane.hints.take(next(pane.hints.topLevelItem(i) for i in range(pane.hints.topLevelItemCount()) if "holes" in pane.hints.topLevelItem(i).text(0)))
    assert not pane._error and str(pane.model.condition) == "area > 250 and holes == 0"


def test_the_keys_alone_write_a_condition(pane):
    pane.field.setFocus()
    QTest.keyClick(pane.field, Qt.Key.Key_Down)
    assert pane.hints.isVisible()
    QTest.keyClicks(pane.field, "ar")
    QTest.keyClick(pane.field, Qt.Key.Key_Tab)
    assert pane.field.text() == "area "
    QTest.keyClicks(pane.field, "> 250")
    assert str(pane.model.condition) == "area > 250"
    QTest.keyClick(pane.field, Qt.Key.Key_Return)
    assert pane.field.text() == "area > 250" and not pane.hints.isVisible()


# -- the mouse in a histogram --------------------------------------------------------------------------------------------------- #
W = 400


def at(model, key, value):
    return model.part_of(key, value) * (W - 1)


def test_what_the_mouse_takes_hold_of(many):
    a, b = at(many, "area", 100), at(many, "area", 300)
    for x, what in ((a, "low"), (a - 6, "low"), (a + 6, "low"), (b, "high"), (b + 6, "high"), ((a + b) / 2, "middle"), (a - 30, "new"), (b + 30, "new")):
        assert C.under(many, "area", (100, 300), x, W) == what, x
    assert C.under(many, "area", (100, INF), b, W) == "low" == C.under(many, "area", (100, INF), a, W)      # open: only the end moves
    assert C.under(many, "area", (-INF, 300), a, W) == "high" and C.under(many, "area", None, a, W) == "new"


def test_two_ends_in_one_place_can_both_be_taken(many):
    x = at(many, "area", 200)
    assert C.under(many, "area", (200, 200), x - 3, W) == "low" and C.under(many, "area", (200, 200), x + 3, W) == "high"
    assert C.under(many, "area", (200, 201), x - 3, W) == "low" and C.under(many, "area", (200, 201), x + 4, W) == "high"
    grip = C.Grip(many, "area", W, (200, 200), "low", x - 3)
    assert grip.to(x - 60)[0] < 200 and grip.span[1] == 200


def test_the_middle_moves_the_span_and_keeps_its_width(many):
    start = at(many, "area", 200)
    grip = C.Grip(many, "area", W, (100, 300), "middle", start)
    low, high = grip.to(start + 40)
    assert low > 100 and high - low == 200
    low, high = grip.to(start + 4000)
    assert high == many.value("area").max() and high - low == 200
    low, high = grip.to(start - 4000)
    assert low == many.value("area").min() and high - low == 200
    assert grip.to(start) == (100, 300)


def test_an_end_does_not_jump_to_the_mouse_and_ctrl_is_ten_times_slower(many):
    x = at(many, "area", 100)
    grip = C.Grip(many, "area", W, (100, 300), "low", x + 5)
    assert abs(grip.to(x + 5.001)[0] - 100) <= 2
    slow, quick = C.Grip(many, "area", W, (100, 300), "low", x), C.Grip(many, "area", W, (100, 300), "low", x)
    assert 0 < slow.to(x + 50, True)[0] - 100 < (quick.to(x + 50)[0] - 100) / 5


def test_an_end_that_passes_the_other_one_changes_places(many):
    x = at(many, "area", 100)
    low, high = C.Grip(many, "area", W, (100, 300), "low", x).to(at(many, "area", 350))
    assert low == 300 and high > 330


def test_a_direction_goes_round(many):
    rng = np.random.default_rng(1)
    many._pixels["orientation_deg"] = rng.uniform(-90, 90, many.count)
    model = many
    model.set_range("orientation_deg", 70, -70)
    assert str(model.condition) == "orientation_deg in [70, -70]"
    turned = model.value("orientation_deg")
    assert np.array_equal(model.passing, (turned >= 70) | (turned <= -70)) and model.passing.any()
    x = at(model, "orientation_deg", 80)
    assert C.under(model, "orientation_deg", (70, -70), x, W) == "middle" and C.under(model, "orientation_deg", (70, -70), at(model, "orientation_deg", 0), W) == "new"
    low, high = C.Grip(model, "orientation_deg", W, (60, 80), "middle", at(model, "orientation_deg", 70)).to(at(model, "orientation_deg", 90))
    assert low == pytest.approx(80, abs=1) and high == pytest.approx(-80, abs=1)


def send(widget, kind, point, buttons, keys=No):
    button = Left if kind != QtCore.QEvent.Type.MouseMove else Qt.MouseButton.NoButton
    QtWidgets.QApplication.sendEvent(widget, QtGui.QMouseEvent(kind, QtCore.QPointF(point), QtCore.QPointF(widget.mapToGlobal(point)), button, buttons, keys))


def test_dragging_in_the_heading_middle_end_outside_and_esc(pane):
    E, table = QtCore.QEvent.Type, pane.table
    pane.set_where("area in [100, 300]")
    x, wide = next((x, w) for k, x, w in table.places() if k == "area")
    box = table.bars_of(x, wide)
    spot = lambda v: QtCore.QPoint(box.left() + round(pane.model.part_of("area", v) * (box.width() - 1)), box.center().y())  # noqa: E731
    middle = (spot(100) + spot(300)) / 2
    view = table.viewport()
    if spot(300).x() - spot(100).x() > 16:                       # wide enough to take the middle
        send(view, E.MouseMove, middle, Qt.MouseButton.NoButton)
        assert view.cursor().shape() == Qt.CursorShape.OpenHandCursor
        send(view, E.MouseButtonPress, middle, Left)
        send(view, E.MouseMove, middle + QtCore.QPoint(12, 0), Left)
        moved = pane.model.condition.span("area")
        assert moved != (100, 300) and pane.field.text() != "area in [100, 300]"
        event = QtGui.QKeyEvent(E.KeyPress, Qt.Key.Key_Escape, No)
        QtWidgets.QApplication.sendEvent(table, event)
        assert pane.model.condition.span("area") == (100, 300)
        send(view, E.MouseMove, middle + QtCore.QPoint(20, 0), Left)      # given back: the mouse moves nothing any more
        send(view, E.MouseButtonRelease, middle, Qt.MouseButton.NoButton)
        assert pane.model.condition.span("area") == (100, 300)
    send(view, E.MouseMove, spot(300), Qt.MouseButton.NoButton)
    assert view.cursor().shape() == Qt.CursorShape.SplitHCursor
    send(view, E.MouseButtonPress, spot(300) + QtCore.QPoint(3, 0), Left)
    send(view, E.MouseMove, spot(300) + QtCore.QPoint(15, 0), Left)
    send(view, E.MouseButtonRelease, spot(300) + QtCore.QPoint(15, 0), Qt.MouseButton.NoButton)
    low, high = pane.model.condition.span("area")
    assert low == 100 and high > 300


def test_limits_are_moved_the_same_way_and_the_condition_stays(pane):
    E, table = QtCore.QEvent.Type, pane.table
    pane.command("limits area 100..300")
    x, wide = next((x, w) for k, x, w in table.places() if k == "area")
    box = table.bars_of(x, wide)
    start = QtCore.QPoint(box.left() + round(pane.model.part_of("area", 100) * (box.width() - 1)), box.center().y())
    send(table.viewport(), E.MouseButtonPress, start, Left, Shift)
    send(table.viewport(), E.MouseMove, start - QtCore.QPoint(10, 0), Left, Shift)
    send(table.viewport(), E.MouseButtonRelease, start, Qt.MouseButton.NoButton, Shift)
    assert pane.model.limits["area"][0] < 100 and pane.model.limits["area"][1] == 300 and not pane.model.condition


def test_a_click_opens_the_large_one_and_its_keys_move_the_ends(pane, app):
    E, table = QtCore.QEvent.Type, pane.table
    x, wide = next((x, w) for k, x, w in table.places() if k == "area")
    point = table.bars_of(x, wide).center()
    send(table.viewport(), E.MouseButtonPress, point, Left)
    send(table.viewport(), E.MouseButtonRelease, point, Qt.MouseButton.NoButton)
    closer = pane.closer
    assert closer.isVisible() and closer.key == "area" and not pane.model.condition
    closer.low.setText("100")
    closer.high.setText("400")
    closer.high.textEdited.emit("400")
    assert pane.field.text() == "area in [100, 400]"
    QTest.keyClick(closer.bars, Qt.Key.Key_Right)
    low = pane.model.condition.span("area")[0]
    assert low > 100
    QTest.keyClick(closer.bars, Qt.Key.Key_Down)                 # now all of it
    QTest.keyClick(closer.bars, Qt.Key.Key_Right)
    moved = pane.model.condition.span("area")
    assert moved[1] - moved[0] == pytest.approx(400 - low, abs=2) and moved[0] > low
    QTest.keyClick(closer, Qt.Key.Key_Escape)
    assert not closer.isVisible()


def test_the_large_one_of_the_board_follows_the_same_rules(pane, app):
    E = QtCore.QEvent.Type
    pane.show_board(True)
    pane.set_where("area in [100, 300]")
    app.processEvents()
    bars, model = pane.board.rows[0].bars, pane.model
    box = bars.box()
    spot = lambda v: QtCore.QPoint(box.left() + round(model.part_of("area", v) * (box.width() - 1)), 15)  # noqa: E731
    middle = (spot(100) + spot(300)) / 2
    send(bars, E.MouseButtonPress, middle, Left)
    send(bars, E.MouseMove, middle + QtCore.QPoint(30, 0), Left)
    low, high = model.condition.span("area")
    assert low > 100 and pane.board.rows[0].a.text() == C.number_text(low) and pane.field.text() == str(model.condition)
    QtWidgets.QApplication.sendEvent(bars, QtGui.QKeyEvent(E.KeyPress, Qt.Key.Key_Escape, No))
    assert model.condition.span("area") == (100, 300)
    send(bars, E.MouseButtonRelease, middle, Qt.MouseButton.NoButton)


# -- words ------------------------------------------------------------------------------------------------------------------------- #
def test_every_word_of_these_parts_is_there_in_every_language():
    import re
    from pathlib import Path
    root = Path(C.__file__).parent
    for name in ("fullseye_view_features_board.py", "fullseye_view_features_pane.py", "fullseye_view_conditions.py"):
        for key in re.findall(r'word\("([^"]+)"\)', (root / name).read_text(encoding="utf-8")):
            assert key in WORDS or key.endswith(" "), (name, key)
    for key in [*("group " + g for g in C.GROUPS), *("turning " + t for t in C.TURNING), *C.HEADS]:
        assert len(WORDS[key]) == len(LANGUAGES) and all(WORDS[key])


def test_a_million_regions_answer_while_a_grip_is_dragged():
    import time
    rng = np.random.default_rng(0)
    n = 1_000_000
    table = {"area": rng.gamma(2, 200, n), "circularity": rng.random(n), "mean": rng.random(n)}
    condition = C.Condition("area in [200, 800] and circularity > 0.5 and mean < 0.9", {k: k for k in table})
    begin = time.perf_counter()
    kept = condition.test(table.__getitem__, n)
    assert time.perf_counter() - begin < limit(1.0) and kept.sum() == ((table["area"] >= 200) & (table["area"] <= 800) & (table["circularity"] > 0.5) & (table["mean"] < 0.9)).sum()


def test_the_state_goes_into_json(many):
    json.dumps(C.names(many))
    json.dumps(C.complete(many, "ar"))


def test_the_same_regions_as_the_window_of_1_3_5():
    """217 conditions, answered by the reader the window had before: who is accepted now is answered the same. Refused now, on purpose: a part that
    compares no column, a number in base 16, a comment. The empty text is no condition, and the window handles it itself."""
    from pathlib import Path
    data = json.loads((Path(__file__).parent / "data" / "view_conditions_1_3_5.json").read_text(encoding="utf-8"))
    table = {k: np.array([math.nan if v is None else v for v in column]) for k, column in data["table"].items()}
    count, read, now_refused, now_read = len(table["area"]), 0, [], 0
    with np.errstate(all="ignore"):
        for text, bits in data["kept"].items():
            try:
                kept = C.Condition(text, data["names"]).test(table.__getitem__, count)
            except ValueError:
                now_refused += [text] if bits is not None else []
                continue
            if bits is None:
                now_read += 1
            else:
                read += 1
                assert np.array_equal(kept, np.unpackbits(np.frombuffer(bytes.fromhex(bits), np.uint8))[:count].astype(bool)), text
    assert read >= 170 and now_read >= 15
    assert set(now_refused) <= {"1 < 2 < area", "area < 300 > 100", "2 * 3 > 5", "area > 0x10", "area > 200 # big", ""}, now_refused
