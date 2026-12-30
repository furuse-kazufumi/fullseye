# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Regression oracles for the truth audit. / 数値監査の回帰検査。"""

import math

import numpy as np
import pytest
from scipy import stats

import fullseye as fs
from converge import mc_sequential_mean
from match3d import distance_line_line
from pod import pod_ahat_fit, pod_decision_tradeoff

TRIALS = 2000
LINE = np.array([[5.25, 3.5], [8.25, 7.5], [11.25, 11.5], [14.25, 15.5], [17.25, 19.5]])


@pytest.mark.parametrize("name", ["elliptic_axis_xld"])
def test_line_cannot_define_an_ellipse(name):
    pytest.importorskip("cv2")
    with pytest.raises(ValueError, match="line|collinear"):
        fs.apply({"shape": (43, 69), "cs": [LINE]}, name, on_error="raise")


def test_two_grey_levels_have_one_spacing():
    image = np.where(np.indices((43, 69))[1] < 21, 0.15, 0.35)
    assert fs.apply(image, "effective_bit_depth", on_error="raise") == pytest.approx(math.log2(6) / 16)


def test_grey_channel_count_on_both_cpu_routes():
    image = np.zeros((43, 69))
    assert fs.apply(image, "count_channels", on_error="raise") == 1
    assert fs.run_pipeline(image, ["count_channels"], on_error="raise") == 1
    assert fs.run_pipeline(image, ["gaussian", "count_channels"], on_error="raise") == 1
    assert fs.apply(np.repeat(image[..., None], 4, axis=2), "count_channels", on_error="raise") == 4


def test_length_and_circle_help_match_the_measurements():
    import inspect

    from fullseye.opsearch import op_cards

    xld = {"shape": (43, 69), "cs": [LINE]}
    for name in ("length_xld", "total_length"):
        assert fs.apply(xld, name, on_error="raise") == 20.0
        assert "px" in inspect.getdoc(getattr(fs.op, name))
    circle = {"shape": (43, 69), "cs": [np.array([[0, -2], [0, 2], [-3, 0], [3, 0]]) + 10.25]}
    assert fs.apply(circle, "hx_smallest_circle_xld", on_error="raise") == pytest.approx(3 / 69)
    fitted_radius = math.sqrt((2**2 + 3**2) / 2)
    rms = math.sqrt(((2 - fitted_radius)**2 + (3 - fitted_radius)**2) / 2)
    assert fs.apply(circle, "hx_fit_circle_contour", on_error="raise") == pytest.approx(rms / 69)
    cards = op_cards(["hx_smallest_circle_xld", "hx_fit_circle_contour"], budget_tokens=3000)["cards"]
    assert "longer side" in cards[0]["summary"]
    assert "RMS residual" in cards[1]["summary"]
    for lang in ("ja", "zh", "tw", "ko", "de", "hi"):
        local = op_cards(["hx_smallest_circle_xld", "hx_fit_circle_contour"], budget_tokens=3000, lang=lang)["cards"]
        assert len(local) == 2
        assert all(a["summary"] != b["summary"] for a, b in zip(local, cards))
