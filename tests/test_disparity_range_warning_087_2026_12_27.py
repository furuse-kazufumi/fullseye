"""R087 DISP-RANGE: binocular_disparity_ms warns when the scene may reach past max_disp.

Pixels whose disparity is larger than max_disp get a wrong disparity or none, with no error. The share
of left disparities stuck at max_disp tells: scenes inside the range give none, scenes past it give
several percent.
"""
import warnings

import numpy as np
import pytest

import mvstereo


def _pair(d_left, d_right, H=40, W=120, seed=0):
    rng = np.random.default_rng(seed)
    base = rng.random((H, W + 2))
    base = (base[:, :-2] + base[:, 1:-1] + base[:, 2:]) / 3.0   # a little smoothing so that SAD has a valley
    d = np.linspace(d_left, d_right, W)
    left = base[:, :W]
    right = np.stack([np.interp(np.arange(W) + d, np.arange(W), left[r]) for r in range(H)])
    return left, right


def _run(left, right, max_disp):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        res = mvstereo.binocular_disparity_ms(left, right, max_disp=max_disp)
    return res, [w for w in caught if issubclass(w.category, RuntimeWarning) and "max_disp" in str(w.message)]


@pytest.mark.parametrize("d_left,d_right", [(20, 45), (33, 36)])
def test_a_scene_past_the_range_warns(d_left, d_right):
    res, caught = _run(*_pair(d_left, d_right), max_disp=24)
    assert res["at_max_fraction"] > mvstereo.DISP_AT_MAX_WARN
    assert len(caught) == 1 and "larger max_disp" in str(caught[0].message)


@pytest.mark.parametrize("d_left,d_right", [(6, 6), (10, 18)])
def test_a_scene_inside_the_range_does_not_warn(d_left, d_right):
    res, caught = _run(*_pair(d_left, d_right), max_disp=24)
    assert res["at_max_fraction"] <= mvstereo.DISP_AT_MAX_WARN
    assert caught == []
