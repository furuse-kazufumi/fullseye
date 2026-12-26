# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 9. Truth: EFL = R / (n - 1) for every drawn R; the worst lens is the one farthest outside the limits."""
import math
import numpy as np
import pytest
import lenstol as LT
import raytrace as RT

INF = math.inf

S = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 4.0}, {"R": math.inf, "t": 97.0, "n": 1.0}], stop=0)


def run(**crit):
    m = LT.tolerance_monte_carlo(S, LT.tolerance_table(S, defaults={"radius_pct": 3.0}), LT.tolerance_criteria(rings=2, **crit),
                                 trials=40, _return_draws=True)
    return m, 51.68 * (1 + m["draws"]["radius_pct:0:y"] / 100.0) / 0.5168


@pytest.mark.parametrize("lo,hi", [(99.9, 105.0), (95.0, 100.1), (99.0, 101.0), (90.0, 110.0)])
def test_worst_trial_two_limits(lo, hi):
    m, f = run(efl={"min": lo, "max": hi})
    miss = np.maximum(f - hi, lo - f)
    assert m["worst_trial"]["index"] == int(np.argmax(miss))
    assert m["worst_trial"]["score"] == pytest.approx(miss.max(), abs=1e-9)


def test_a_failing_lens_is_worse_than_a_passing_one():
    """back_focus has no limit here and moves by millimetres; it must not outvote the lenses that fail."""
    m, f = run(rms_spot={"max": 0.05}, back_focus=True)
    assert 0.0 < m["yield"] < 1.0
    assert m["worst_trial"]["values"]["rms_spot"] > 0.05


def test_without_limits_the_largest_spot_is_worst():
    m, _ = run(rms_spot=True)
    assert m["worst_trial"]["values"]["rms_spot"] == m["criteria"]["rms_spot"]["histogram"]["edges"][-1]


def _distortion(seed):
    s = RT.lens_system([{"R": INF, "t": 15.0, "n": 1.0, "ap": 2.0}, {"R": INF, "t": 4.0, "n": 1.6, "ap": 14.0}, {"R": -40.0, "t": 66.0, "n": 1.0}], stop=0)
    m = LT.tolerance_monte_carlo(s, LT.tolerance_table(s, {"radius_pct": 3.0}), LT.tolerance_criteria(distortion=True, fields=[15.0], rings=2), trials=12, seed=seed)
    e = m["criteria"]["distortion"]["histogram"]["edges"]
    return m, max((e[0], e[-1]), key=abs)


def test_09_worst_trial_by_distortion_and_by_the_limited_criterion():
    m, want = _distortion(0)
    assert m["worst_trial"]["values"]["distortion"] == want
    s = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 4.0}, {"R": INF, "t": 97.0, "n": 1.0}], stop=0)
    m = LT.tolerance_monte_carlo(s, LT.tolerance_table(s, {"radius_pct": 3.0}), LT.tolerance_criteria(rms_spot={"max": 0.05}, back_focus=True, rings=2), trials=30, seed=0)
    assert m["worst_trial"]["values"]["rms_spot"] == m["criteria"]["rms_spot"]["histogram"]["edges"][-1]
    assert m["worst_trial"]["score"] == pytest.approx(m["worst_trial"]["values"]["rms_spot"] - 0.05, abs=1e-15)
