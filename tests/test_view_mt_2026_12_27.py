"""Good and bad samples in the regions window -> ranges in the histograms (mtmethod), computed beside the window."""
import threading
import time

import numpy as np
import pytest
from PySide6 import QtWidgets

pytest.importorskip("mtmethod")
import fullseye_view_conditions as conditions  # noqa: E402
import fullseye_view_mt as mt  # noqa: E402
from _view_features import app, pane, pane_type, scene  # noqa: E402, F401
from fullseye_view_features_model import FeatureModel, pack  # noqa: E402
from test_windows_134_2026_12_25 import Person, person  # noqa: E402, F401


def parts(seed=0, good=40, bad=15):
    """Bars: good ones 20 to 24 long and 8 high, bad ones 30 to 34 long."""
    rng = np.random.default_rng(seed)
    labels = np.zeros((20 * 8, 50 * 8), np.int32)
    for i in range(good + bad):
        y, x = 20 * (i // 8) + 4, 50 * (i % 8) + 4
        labels[y:y + 8 + int(rng.integers(0, 3)), x:x + int(rng.integers(20, 25) if i < good else rng.integers(30, 35))] = i + 1
    for i in range(good + bad):                                  # rough edges, as in a real picture
        ys, xs = np.nonzero(labels == i + 1)
        edge = (ys == ys.min()) | (ys == ys.max()) | (xs == xs.max())
        lost = edge & (rng.random(len(ys)) < rng.uniform(0.1, 0.4))
        labels[ys[lost], xs[lost]] = 0
    return labels, list(range(1, good + 1)), list(range(good + 1, good + bad + 1))


def marked(pane, count=(40, 15)):
    labels, good, bad = parts()
    pane.called = ""
    pane.set_content(pack(labels), 100)
    pane.show_board(True)
    pane.model.samples = {**{n: True for n in good[:count[0]]}, **{n: False for n in bad[:count[1]]}}
    pane.board.sync()
    return good, bad


def wait(board, seconds=60):
    end = time.monotonic() + seconds
    while board.job is not None and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)
    assert board.job is None


def test_from_samples_to_ranges_and_by_hand(pane):
    good, bad = marked(pane)
    board = pane.board
    assert board.best.isEnabled()
    board.best.click()
    assert board.job is not None and str(pane.model.condition) == ""         # the window goes on, nothing is changed yet
    wait(board)
    found = board.proposal
    assert found is not None and not found.lost and not found.kept, board.offered.text()
    assert "held back" in board.offered.text() or "取り分けた" in board.offered.text()
    board.accept()
    assert set(pane.model.numbers[pane.model.passing].tolist()) == set(good) and pane.field.text() == found.where
    assert pane.model.known and pane.board.gate.isVisibleTo(pane.board)
    pane.command("known off")
    span = next(k for k in pane.model.condition.columns if pane.model.condition.span(k))
    assert pane.model.condition.span(span) is not None           # the histogram has its range
    lengths = pane.model.value("rect_length")
    pane.command("where rect_length < 21.5")                     # by hand: the counts follow
    counts = mt.sample_counts(pane.model)
    stay = set(pane.model.numbers[lengths < 21.5].tolist())
    assert counts["dropped"] == [n for n in good if n not in stay] and counts["dropped"] and not counts["missed"]
    assert str(len(counts["dropped"])) in board.count.text() and str(pane.model.condition) == "rect_length < 21.5"


def test_the_same_as_the_function_itself():
    from mtmethod import mt_optimize
    labels, good, bad = parts(3)
    model = FeatureModel.from_labels(labels, scale=0.1, unit="mm")
    model.samples = {**{n: True for n in good}, **{n: False for n in bad}}
    job = mt.Job(model, 5)
    job.thread.join(60)
    whole = mt_optimize(mt.table_of(model), good, bad, miss_cost=5.0)
    assert not job.error and job.answer["held"] == tuple(len(whole["compare"]["held_back"]["box"][k]) for k in ("dropped_good", "missed_bad"))
    rows = conditions.Condition(job.answer["where"], model.names).test(model.value, model.count, model.numbers)
    assert job.answer["known"] and sorted(job.answer["suspects"]) == sorted(int(n) for n in whole["suspects"]["label"])
    meant = np.isin(model.numbers, whole["compare"]["samples"]["box"]["dropped_good"], invert=True)[:len(good)]
    assert np.array_equal(rows[:len(good)], meant)               # the same ranges in the names and units of the window


def test_few_samples_are_named(pane):
    marked(pane, (4, 3))
    assert not pane.board.best.isEnabled()                       # fewer than five good ones
    with pytest.raises(ValueError, match="5 good"):
        mt.Job(pane.model)
    marked(pane, (5, 1))
    pane.board.best.click()
    wait(pane.board)
    if pane.board.offer.isVisibleTo(pane.board):
        text = pane.board.offered.text()
        assert "samples themselves" in text or "見本そのもの" in text


def endless(monkeypatch):
    import mtmethod
    begun = threading.Event()

    def work(*_a, **_k):
        begun.set()
        while True:
            sum(range(1000))
    monkeypatch.setattr(mtmethod, "mt_optimize", work)
    return begun


@pytest.mark.parametrize("how", ["button", "samples", "table"])
def test_it_can_be_stopped(pane, monkeypatch, how):
    begun = endless(monkeypatch)
    marked(pane)
    pane.board.best.click()
    job = pane.board.job
    assert begun.wait(20)
    if how == "button":
        pane.board.best.click()
    elif how == "samples":
        pane.model.samples = dict(list(pane.model.samples.items())[1:])
        wait(pane.board, 5)
    else:
        pane.set_content(pack(parts(1)[0]), 101)
        wait(pane.board, 5)
    job.thread.join(5)
    assert not job.thread.is_alive() and job.answer is None and pane.board.proposal is None


def test_columns_that_say_the_same(pane, monkeypatch):
    """Perfect rectangles: the columns depend on each other exactly. Either it works or the reason is said, never a word of linear algebra."""
    import mtmethod

    def fail(*_a, **_k):
        raise np.linalg.LinAlgError("Singular matrix")
    monkeypatch.setattr(mtmethod, "mt_optimize", fail)
    heard = []
    marked(pane)
    pane.said.connect(heard.append)
    pane.board.best.click()
    wait(pane.board)
    assert len(heard) == 1 and "Singular" not in heard[0]


def test_an_error_is_said(pane, monkeypatch):
    import mtmethod

    def refuse(*_a, **_k):
        raise ValueError("no column varies")
    monkeypatch.setattr(mtmethod, "mt_optimize", refuse)
    heard = []
    marked(pane)
    pane.said.connect(heard.append)
    pane.board.best.click()
    wait(pane.board)
    assert heard == ["no column varies"]


ANSWER = {"where": "rect_length < 27", "known": "rect_length in [18, 26] and rect_width in [6, 12]", "held": (0, 0), "order": [], "advice": "box", "sure": True,
          "suspects": [7, 3, 9, 1, 2, 4, 5], "unknown": {"good": [6], "bad": []}, "notes": ["where does not look at <area>: a fault that shows only there passes"]}


def test_what_is_unlike_all_good_samples_is_unknown_and_does_not_pass(pane):
    labels, good, bad = parts()
    labels[labels == 40] = 0
    y, x = np.nonzero(labels == 39)
    labels[y.min():y.min() + 16, x.min():x.min() + 22] = 39      # a new kind of fault: the right length, twice as high
    pane.called = ""
    pane.set_content(pack(labels), 100)
    pane.show_board(True)
    pane.model.samples = {**{n: True for n in good[:20]}, **{n: False for n in bad}}
    pane.board.show_ranges(ANSWER)
    pane.board.accept()
    model = pane.model
    row = model.numbers.tolist().index(39)
    assert conditions.Condition(ANSWER["where"], model.names).test(model.value, model.count, model.numbers)[row]        # with where alone it would pass
    assert not model.passing[row] and model.unknown[row]
    known = conditions.Condition(ANSWER["known"], model.names).test(model.value, model.count, model.numbers)
    marked_bad = np.isin(model.numbers, bad)
    assert (~known & marked_bad).any() and np.array_equal(model.unknown, ~known & ~marked_bad) and not model.passing[~known].any() and str(int(model.unknown.sum())) in pane.board.known.text()
    whole = conditions.Condition(model.whole_condition(), model.names).test(model.value, model.count, model.numbers)
    assert np.array_equal(whole, model.passing) and "rect_width" in model.repeat()                 # also outside of the window
    pane.command("where rect_length < 40")                       # by hand: what is unknown stays unknown
    assert not model.passing[row]
    counts = mt.sample_counts(model)
    assert counts["outside"] and set(counts["outside"]) <= set(bad) and "%d" % len(counts["outside"]) in pane.board.count.text()
    assert set(counts["unknown"]) == {n for n in good[:20] if model.unknown[model.numbers.tolist().index(n)]} and not set(counts["unknown"]) & set(counts["dropped"])
    pane.command("fit") if "fit" in model.COMMANDS else None
    over = pane.canvas.overlay()
    orange = 0xFFFF8C00
    assert over is not None and (over[4] == orange).any()
    model.select([39])
    pane.canvas.overlay()
    pane.mark_samples(False)                                     # marked as bad: no longer unknown, and still it does not pass
    model.select([])
    assert not (pane.canvas.overlay()[4] == orange).any() or model.unknown.any()
    assert not model.unknown[row] and not model.passing[row]
    pane.command("known off")
    assert model.passing[row] and not model.unknown.any()


def test_samples_to_look_at_again_can_be_clicked_and_are_not_removed(pane):
    marked(pane)
    before = dict(pane.model.samples)
    pane.board.show_ranges(ANSWER)
    text = pane.board.told.text()
    assert [text.index(">%d<" % n) for n in ANSWER["suspects"][:5]] == sorted(text.index(">%d<" % n) for n in ANSWER["suspects"][:5])
    assert "&lt;area&gt;" in text and ">6<" in text              # the notes and the samples without a value are there, too
    pane.board.told.linkActivated.emit("7")
    assert pane.model.numbers[pane.model.selected].tolist() == [7]
    pane.board.told.linkActivated.emit("7,3,9,1,2,4,5")
    assert pane.model.selected.sum() == 7 and pane.model.samples == before


def test_the_unknown_goes_to_the_next_part_of_the_same_kind(pane):
    marked(pane)
    pane.board.show_ranges(ANSWER)
    pane.board.accept()
    pane.set_content(pack(parts(2)[0]), 101)
    assert str(pane.model.known) and str(pane.model.condition)


def test_in_the_real_viewer(person):  # noqa: F811
    """The same in the process that holds the windows: marked, calculated, used; what is unlike all good parts does not pass."""
    import fullseye_view as view
    labels, good, bad = parts()
    y, x = np.nonzero(labels == 40)
    labels[y.min():y.min() + 18, x.min():x.min() + 22] = 40
    view.show(labels, kind="features")
    at = "windows[1].pane"
    person.does("[setattr(%s.model, 'samples', %r), %s.show_board(True), %s.board.sync(), %s.board.best.click()] and None" % (
        at, {**{n: True for n in good[:36]}, **{n: False for n in bad}}, at, at, at))
    end = time.monotonic() + 60
    while person.does("%s.board.job is not None" % at) and time.monotonic() < end:
        time.sleep(0.2)
    assert person.does("%s.board.proposal is not None" % at) is True
    person.does("%s.board.accept()" % at)
    passing, unknown, text = person.does("[%s.model.numbers[%s.model.passing].tolist(), %s.model.numbers[%s.model.unknown].tolist(), %s.count.text()]" % ((at,) * 5))
    assert 40 in unknown and not set(unknown) & set(bad) and 40 not in passing and not set(passing) & set(bad) and set(good[:36]) <= set(passing) and str(len(unknown)) in text
    person.does("%s.grab()  and None" % at)


def test_a_mark_changes_the_colour_at_once(pane):
    marked(pane)
    pane.board.show_ranges({**ANSWER, "known": "rect_length in [18, 26] and number != 39"})
    pane.model.samples = {n: k for n, k in pane.model.samples.items() if n != 39}
    pane.board.accept()
    assert pane.model.numbers[pane.model.unknown].tolist() == [39]
    assert (pane.canvas.overlay()[4] == 0xFFFF8C00).any()
    pane.model.select([39])
    pane.mark_samples(False)
    pane.model.selected[:] = False
    assert not (pane.canvas.overlay()[4] == 0xFFFF8C00).any() and not pane.model.passing[38]
