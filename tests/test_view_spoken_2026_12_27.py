"""Plain words in the field of the condition. The phrases were written before the rules (``PHRASES``, ``IN_MM``) and after them (``LATER``)."""
import numpy as np
import pytest
from _spoken_phrases import IN_MM, LATER, PHRASES
from PySide6 import QtCore
from PySide6.QtTest import QTest

import fullseye_view_spoken as spoken
from _view_features import app, pane, pane_type, scene  # noqa: F401
from fullseye_view_conditions import Condition, number_text
from fullseye_view_features_model import FeatureModel

Qt = QtCore.Qt


@pytest.fixture(scope="module")
def tables():
    rng = np.random.default_rng(3)
    labels, i = np.zeros((300, 400), np.int32), 0
    for y in range(0, 300, 50):
        for x in range(0, 400, 50):
            i += 1
            h, w = rng.integers(3, 40, 2)
            labels[y + 2:y + 2 + h, x + 2:x + 2 + w] = i
    picture = rng.integers(0, 255, labels.shape).astype(np.uint8)
    return FeatureModel.from_labels(labels, picture), FeatureModel.from_labels(labels, picture, scale=0.1, unit="mm")


def read(model, language, text):
    """The condition, with ``~`` for a guessed border; ``?`` when it asks back."""
    found = spoken.read(model, text, language)
    where = found.where
    for key, op, value in found.guesses:
        where = where.replace("%s %s %s" % (key, op, number_text(value)), "~%s %s" % (key, op))
    return where if found.sure else "?"


def test_nothing_is_read_wrongly_and_nearly_all_is_read(tables):
    right = asked = 0
    for model, rows in ((tables[0], PHRASES + LATER), (tables[1], IN_MM)):
        for language, text, meant in rows:
            got = read(model, language, text)
            assert got in (meant, "?"), (language, text, got)
            right += got == meant != "?"
            asked += got == "?" != meant
    assert right >= 184 and asked <= 2


def test_every_reading_is_a_condition_of_the_window_and_every_question_has_words(tables):
    from fullseye_view_features_words import WORDS
    wheres, problems = [], []
    for model, rows in ((tables[0], PHRASES + LATER), (tables[1], IN_MM)):
        for language, text, _ in rows:
            found = spoken.read(model, text, language)
            assert bool(found.where) != bool(found.problems)
            wheres += [(model, where) for where in [found.where] * found.sure + found.choices]
            problems += found.problems
    assert len(wheres) > 100 and len(problems) > 5
    for model, where in wheres:
        assert str(Condition(where, model.names)) == where
    for key, value in problems:
        assert key in WORDS and spoken.reason((key, value))


def test_a_guessed_border_is_the_third_at_that_end(tables):
    model = tables[0]
    model.where(spoken.read(model, "大きい物", "ja").where)
    assert abs(int(model.passing.sum()) - model.count / 3) <= 2
    model.where("")


def test_two_ways_give_both(tables):
    found = spoken.read(tables[0], "面積が200以上で細長い物を外す", "ja")
    assert not found.where and len(found.choices) == 2 and found.problems[0][0] == "ask two ways"


def test_enter_takes_the_reading_and_nothing_before(pane):
    pane.field.setFocus()
    QTest.keyClicks(pane.field, "area at least 200 and no holes")
    pane._typed(pane.field.text())
    assert pane.model.passing.all() and pane.hints.isVisible()
    assert "area >= 200 and holes == 0" in pane.hints.topLevelItem(0).text(0)
    QTest.keyClick(pane.field, Qt.Key.Key_Return)
    assert pane.field.text() == "area >= 200 and holes == 0" and str(pane.model.condition) == pane.field.text()


def test_the_command_takes_words_but_no_guess(pane):
    pane.command("where 面積が200以上")
    assert str(pane.model.condition) == "area >= 200"
    with pytest.raises(ValueError, match="nobody gave the border for area"):
        pane.command("where 大きい物")
    with pytest.raises(ValueError, match="did you mean area"):
        pane.command("where aera > 2")
    assert str(pane.model.condition) == "area >= 200"
