# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 8. Truth: EFL = R / (n - 1) of a plano-convex lens for every drawn R, and the extremes of the sample itself."""
import math
import numpy as np
import pytest
import lenstol as LT
import raytrace as RT

INF = math.inf

S = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 4.0}, {"R": math.inf, "t": 97.0, "n": 1.0}], stop=0)


def run(pct=3.0, comp=None, trials=40, **crit):
    m = LT.tolerance_monte_carlo(S, LT.tolerance_table(S, defaults={"radius_pct": pct}), LT.tolerance_criteria(rings=2, **crit),
                                 comp, trials=trials, _return_draws=True)
    return m, 51.68 * (1 + m["draws"]["radius_pct:0:y"] / 100.0) / 0.5168


@pytest.mark.parametrize("lim", [{"min": 99.0}, {"max": 101.0}, {"min": 99.9, "max": 105.0}, {"min": 95.0, "max": 100.1}, {}])
def test_worst_focal_length(lim):
    m, f = run(efl=lim)
    bad = np.max([f - lim[k] if k == "max" else lim[k] - f for k in lim], axis=0) if lim else abs(f - 100.0)
    assert m["criteria"]["efl"]["worst"] == pytest.approx(f[np.argmax(bad)], rel=1e-9)


@pytest.mark.parametrize("crit,side", [({"mtf": {"frequency_cpmm": 20, "min": 0.1}}, 0), ({"mtf": {"frequency_cpmm": 20}}, 0),
                                       ({"rms_spot": True}, -1), ({"rms_spot": {"max": 0.1}}, -1)])
def test_worst_end_of_the_sample(crit, side):
    stat = run(2.0, trials=10, **crit)[0]["criteria"][next(iter(crit))]
    assert stat["worst"] == stat["histogram"]["edges"][side]


def test_longest_compensator_travel_keeps_its_sign():
    m, _ = run(1.0, LT.tolerance_compensators("t1", iterations=4), trials=8, rms_spot=True)
    t = m["compensator_travel"]["t1"]
    lo, hi = t["histogram"]["edges"][0], t["histogram"]["edges"][-1]
    assert abs(lo) > hi > 0.0                                       # this seed: the longest travel is a negative one
    assert t["worst"] == pytest.approx(lo)


def test_tolerance_analysis_worst_focal_length():
    seeds = [RT.tolerance_analysis(S, {"radius_pct": 3.0}, trials=12, seed=k, rings=2)["efl"] for k in range(4)]
    f0 = 100.0
    assert all(abs(e["worst"] - f0) >= max(abs(e["p5"] - f0), abs(e["p95"] - f0)) for e in seeds)
    assert any(e["worst"] < f0 for e in seeds)


def _distortion(seed):
    s = RT.lens_system([{"R": INF, "t": 15.0, "n": 1.0, "ap": 2.0}, {"R": INF, "t": 4.0, "n": 1.6, "ap": 14.0}, {"R": -40.0, "t": 66.0, "n": 1.0}], stop=0)
    m = LT.tolerance_monte_carlo(s, LT.tolerance_table(s, {"radius_pct": 3.0}), LT.tolerance_criteria(distortion=True, fields=[15.0], rings=2), trials=12, seed=seed)
    e = m["criteria"]["distortion"]["histogram"]["edges"]
    return m, max((e[0], e[-1]), key=abs)


def test_08_worst_distortion_is_the_largest_one():
    for seed in range(3):
        m, want = _distortion(seed)
        assert m["criteria"]["distortion"]["worst"] == want
