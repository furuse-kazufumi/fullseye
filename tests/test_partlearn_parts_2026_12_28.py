"""Independent review of 1.3.8 (REV138D): repeated pictures and yes-no gauges. The truth is the drawing, exact arithmetic or a closed formula."""
import numpy as np
import pytest

import partlearn

REL = 2.3e-10


@pytest.mark.parametrize("views", [1, 20])
def test_the_limit_of_missed_parts_counts_parts_and_not_pictures(views):
    x = np.repeat(np.r_[np.linspace(2, 4, 10), np.linspace(20, 22, 10)], views)
    r = partlearn.object_learn({"length": x}, range(1, 10 * views + 1), range(10 * views + 1, 20 * views + 1),
                               part=np.repeat(np.arange(20), views), repeats=1)["held_back"]
    assert r["missed"] == 0 and r["missed_at_most"] == pytest.approx(100 * (1 - 0.05 ** 0.1), rel=REL)
    assert (r["good_parts"], r["bad_parts"]) == (10, 10)


def test_repeated_pictures_do_not_make_the_good_parts_look_changed_with_time():
    accused = 0
    for seed in range(8):
        rng = np.random.default_rng(seed)
        x = np.repeat(np.r_[rng.normal(0, 1, (44, 2)), rng.normal(6, 1, (10, 2))], 5, 0) + rng.normal(0, 0.01, (270, 2))
        r = partlearn.object_learn({"a": x[:, 0], "b": x[:, 1]}, range(1, 221), range(221, 271), part=np.repeat(np.arange(54), 5), repeats=1)
        accused += r["series"]["differ"]
    assert accused <= 1


@pytest.mark.parametrize("n_good, n_bad", [(11, 121), (100, 11)])
def test_the_balanced_error_is_that_of_the_totals(n_good, n_bad):
    x = np.r_[np.linspace(-2, 2, n_good), np.linspace(0, 4, n_bad)]
    h = partlearn.object_learn({"length": x}, range(1, n_good + 1), range(n_good + 1, len(x) + 1), repeats=1)["held_back"]
    lost = len(h["dropped_good"]) + round(h["unknown_good"] * n_good / 100)
    assert h["error"] == pytest.approx(50 * (lost / n_good + len(h["missed_bad"]) / n_bad), rel=REL)


@pytest.mark.parametrize("method", ["normal", "few"])
def test_a_yes_no_gauge_is_learned(method):
    m = partlearn.object_learn({"gauge": np.repeat([0.0, 1.0], 10)}, range(1, 11), range(11, 21), method=method)
    assert partlearn.object_judge(m, {"gauge": [0.0, 1.0, 0.5, 5.0]})["verdict"].tolist() == ["good", "bad", "unknown", "unknown"]
    assert m["held_back"]["error"] == 0 and m["held_back"]["missed_at_most"] > 20


def test_two_yes_no_gauges_are_learned():
    g = np.repeat([0.0, 1.0], 12)
    m = partlearn.object_learn({"a": g, "b": 1 - g}, range(1, 13), range(13, 25))
    assert partlearn.object_judge(m, {"a": [0.0, 1.0], "b": [1.0, 0.0]})["verdict"].tolist() == ["good", "bad"]
