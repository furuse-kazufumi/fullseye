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
