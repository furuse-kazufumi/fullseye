# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""工程能力指数: どの標準偏差で割ったか(群の中 / 全体 / 渡した値)と、公開の数値例。"""
import numpy as np
import pytest

import spc


@pytest.mark.parametrize("datum,sign,ticks", [
    (2.0**29, 1, [-315, -182, 209, 289]),
    (-(2.0**31), -1, [-209, -117, 89, 240]),
])
def test_capability_preserves_signed_distances_and_pooled_spread(datum, sign, ticks):
    unit = abs(np.spacing(datum))
    x = sign * unit * np.asarray(ticks, dtype=float)
    limits = (None, datum) if sign == 1 else (datum, None)
    result = spc.spc_capability(datum + x, *limits, subgroup=2, within="pooled")
    room = -sum(ticks) * unit / len(ticks)
    inside = unit * (sum((b - a)**2 for a, b in zip(ticks[::2], ticks[1::2])) / 4)**0.5
    print(result["cpk"], result["ppk"], result["std_within"], result["std_overall"])
    assert result["std_within"] == pytest.approx(inside, rel=1e-12, abs=0)
    assert result["cpk"] == pytest.approx(room / (3 * inside), rel=1e-12, abs=0)
    assert result["ppk"] == pytest.approx(room / (3 * x.std(ddof=1)), rel=1e-12, abs=0)

#: R の qcc 2.7 の pistonrings、最初の 25 群 × 5 個。74 mm からの差 [µm]。
RINGS = np.array([30, 2, 19, -8, 8, -5, -8, 1, 11, 4, -12, 24, 21, 5, 2, 2, -4, -7, 15, 9, -8, 7, 15, -11, 14, 9, -6, -3, -15, -7, -5, 6, -6, 0, 5, -15, 3, -7, 15, -12, 8, -5,
                  9, 5, 4, -2, 0, -10, 7, -5, -6, -2, -6, -5, -10, 4, 0, 7, 0, -4, -17, 2, -2, -3, 12, 6, -33, -6, 0, -16, 12, 14, -2, -1, 7, 0, -16, 5, -2, -4, -6, 12, -14,
                  5, 7, 6, 10, 18, 3, 0, -16, 2, 3, 5, -3, 0, 10, 13, 20, 3, -12, 1, 9, 5, -4, 4, -1, -10, 6, 9, 10, -11, -10, 9, 14, 15, 8, -7, 0, 10, -18, -16, -5, 17, 13]) / 1000 + 74
#: Steiner, Abraham, MacKay "Understanding Process Capability Indices"(Waterloo 大)の表 1、25 群 × 4 個 [µm]。
PILOT = np.array([-10, -6, 0, 0, -14, -4, -6, 4, -2, 12, -2, 8, -4, -6, -6, -2, 12, 6, 2, 2, 0, 0, -6, -8, 2, -6, 8, -6, 0, 6, 4, 8, 2, 4, 6, 8, -8, 0, -4, 2, 4, 2, 2, 6, -8, 4, -14, 6,
                  -10, 2, -10, 4, -8, 2, -4, 4, 6, 16, 10, 18, 2, 2, 0, 2, 12, 6, 0, 2, 2, 2, 0, -8, -6, -4, 2, 0, -2, 4, 0, 4, 2, 4, 2, 6, 0, 4, 2, 4, -2, 4, -2, 4, -10, 4, -12, 4,
                  6, 8, -4, 2], float)


def test_cpk_of_qcc():
    r = spc.spc_capability(RINGS, 73.95, 74.05, subgroup=5)
    assert np.ptp(RINGS.reshape(25, 5), axis=1).mean() / 2.326 == pytest.approx(0.009785039, abs=5e-10)                # qcc は表の d2 = 2.326 で割る
    assert r["std"] == r["std_within"] == pytest.approx(0.009785039, rel=4e-5)                                         # こちらは丸めていない d2 = 2.32593
    assert (r["cp"], r["cpk"]) == (pytest.approx(1.7033, rel=6e-5), pytest.approx(1.6632, rel=6e-5)) and (r["sigma_kind"], r["sigma_method"]) == ("within", "rbar")


def test_cpk_and_ppk_of_steiner():
    r = spc.spc_capability(PILOT, -25, 25, subgroup=4)
    assert (round(r["mean"], 2), round(r["std_overall"], 2), round(r["std_within"], 2)) == (0.74, 6.11, 4.74)
    assert (round(r["cpk"], 2), round(r["ppk"], 2)) == (1.71, 1.32)                       # 1.67 の合否の線の反対側に出る


def test_the_example_of_the_nist_handbook():
    x = np.array([14.0, 18.0])                                                          # 平均 16。手引き 6.1.6 は s = 2
    r = spc.spc_capability(x, 8, 20, sigma=2)
    assert (r["cp"], round(r["cpk"], 4), r["sigma_kind"]) == (1.0, 0.6667, "given")
    assert r["ppk"] == pytest.approx(4 / (3 * np.sqrt(8))) and r["std_within"] is None


def test_without_subgroups_the_value_named_cpk_is_ppk_and_the_answer_says_so():
    r = spc.spc_capability(PILOT, -25, 25)
    assert r["std"] == float(PILOT.std(ddof=1)) == r["std_overall"] and r["cpk"] == r["ppk"] and r["cp"] == r["pp"]            # 前の版の値のまま
    assert r["sigma_kind"] == "overall" and "Ppk" in r["note"] and "subgroup=" in r["note"] and r["std_within"] is None
    assert "Ppk" in spc.spc_capability.__doc__


def test_labels_and_pooled():
    rng = np.random.default_rng(3)
    order = rng.permutation(100)
    names = np.array(["lot%02d" % k for k in np.repeat(np.arange(25), 4)])
    same = spc.spc_capability(PILOT[order], -25, 25, subgroup=names[order])
    assert same["cpk"] == pytest.approx(spc.spc_capability(PILOT, -25, 25, subgroup=4)["cpk"], rel=1e-12)
    r = spc.spc_capability(PILOT, -25, 25, subgroup=4, within="pooled")
    assert r["std"] == pytest.approx(np.sqrt(PILOT.reshape(25, 4).var(axis=1, ddof=1).mean()), rel=1e-12) and r["sigma_method"] == "pooled"
    uneven = spc.spc_capability([1.0, 3.0, 2.0, 2.0, 5.0], 0, 9, subgroup=[0, 0, 1, 1, 1], within="pooled")
    assert uneven["std"] == pytest.approx(np.sqrt((2 + 6) / 3))


def test_moving_range_and_the_factor():
    r = spc.spc_capability([1.0, 3.0, 2.0, 6.0], 0, 9, subgroup=1)
    assert r["std"] == pytest.approx((2 + 1 + 4) / 3 / (2 / np.sqrt(np.pi)), rel=1e-9) and r["sigma_method"] == "moving_range"
    assert [round(spc._mean_range_factor(n), 3) for n in (2, 3, 4, 5, 10, 25)] == [1.128, 1.693, 2.059, 2.326, 3.078, 3.931]      # 教科書の d2 の表


def test_the_spread_inside_the_subgroups_is_recovered():
    rng = np.random.default_rng(0)
    x = (rng.normal(0, 2, (4000, 1)) + rng.normal(0, 0.5, (4000, 5))).ravel()
    for how in ("rbar", "pooled"):
        r = spc.spc_capability(x, -9, 9, subgroup=5, within=how)
        assert r["std_within"] == pytest.approx(0.5, rel=0.02) and r["std_overall"] == pytest.approx(np.sqrt(4.25), rel=0.04)


def test_a_constant_series_with_a_given_sigma_still_answers():
    r = spc.spc_capability([5.0, 5.0], 0, 10, sigma=1)
    assert r["cpk"] == pytest.approx(5 / 3) and r["ppk"] is None and r["pp"] is None


@pytest.mark.parametrize("kw, words", [
    ({"subgroup": 3}, "do not divide"), ({"subgroup": 2, "sigma": 1.0}, "not both"), ({"subgroup": [1, 2]}, "one label per measurement"), ({"subgroup": 0}, "subgroup"),
    ({"subgroup": 2.5}, "subgroup"), ({"subgroup": [0, 0, 1, 2]}, "no range"), ({"subgroup": [0, 1, 2, 3], "within": "pooled"}, "no spread"), ({"subgroup": 1, "within": "pooled"}, "moving range"),
    ({"subgroup": 2, "within": "sbar"}, "within"), ({"subgroup": [0, 0, 1, np.nan]}, "not finite")])
def test_what_is_refused(kw, words):
    with pytest.raises(ValueError, match=words):
        spc.spc_capability([1.0, 3.0, 2.0, 6.0], 0, 9, **kw)


def test_equal_values_inside_every_subgroup_are_refused():
    with pytest.raises(ValueError, match="standard deviation"):
        spc.spc_capability([1.0, 1.0, 2.0, 2.0], 0, 9, subgroup=2)
