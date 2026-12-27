"""The names of the features in conditions mean the same here as in the tables of the package."""
import numpy as np
import pytest

import fullseye_view_features_model as features
from fullseye_view_features_measure import COLUMNS, measure
from fullseye_view_features_words import WORDS


def bar():
    labels = np.zeros((60, 60), np.int32)
    labels[10:20, 5:45], labels[30:50, 10:30] = 1, 2             # 40 x 10, and a square of 20
    return labels


@pytest.mark.parametrize("old, new", [("width", "rect_width"), ("length", "rect_length"), ("orientation", "orientation_deg"),
                                      ("rect_angle", "rect_angle_deg"), ("Width", "rect_width"), ("compactness", "circularity")])
def test_a_name_with_another_meaning_is_answered_with_the_right_one(old, new):
    model = features.FeatureModel(features.make_item(bar(), labels=True))
    assert old not in COLUMNS and new in COLUMNS
    for command in ("where %s > 5" % old, "sort %s desc" % old, "columns %s" % old):
        with pytest.raises(ValueError, match="did you mean %s[?]" % new):
            model.run(command)


def test_the_new_names_and_the_words_of_the_heading_work():
    model = features.FeatureModel(features.make_item(bar(), labels=True))
    for text in ("rect_width < 15", "幅 < 15", "rect_length > 30", "長さ > 30", "orientation_deg == 0"):
        model.where(text)
        assert model.passing.tolist() == [True, False], text
    assert WORDS["rect_width"][0] == "Width" and WORDS["rect_length"][0] == "Length"


def test_a_square_has_no_direction_and_angles_turn_against_the_clock():
    found = measure(bar(), 2)
    assert np.isnan(found["orientation_deg"]).tolist() == np.isnan(found["rect_angle_deg"]).tolist() == [False, True]
    labels = np.zeros((60, 60), np.int32)
    for k in range(40):
        labels[50 - k, 5 + k:10 + k] = 1                         # from the lower left to the upper right
    found = measure(labels, 1)
    assert 40 < found["orientation_deg"][0] < 50 and 40 < found["rect_angle_deg"][0] < 50


def test_equally_small_boxes_give_the_upright_one():
    labels = np.zeros((9, 9), np.int32)
    labels[[2, 2, 3, 4], [2, 3, 3, 4]] = 1                       # 3 x 3 upright, 4.24 x 2.12 turned: the same area
    found = measure(labels, 1)
    assert found["rect_length"][0] == found["rect_width"][0] == 3


def test_hu1_is_that_of_the_centres_of_the_pixels():
    labels = np.zeros((9, 9), np.int32)
    labels[2:4, 3:5] = 1
    assert measure(labels, 1)["hu1"][0] == pytest.approx((0.25 + 0.25) / 4)
