# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The Mahalanobis-Taguchi method on tables: published numbers, scipy, exhaustive search, and parts whose truth is known."""
import json
import math
import os

import numpy as np
import pytest
from scipy import stats

import mtmethod as mt
import spc
from doe import OA_PUBLISHED
from selectcond import select_rows

REL = 2.3e-10
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "mt_us7043401.json"), encoding="utf-8") as f:
    LIVER = json.load(f)


def _table(x, names=None):
    return dict(zip(names or ["x%d" % j for j in range(x.shape[1])], x.T))


def _parts(seed, ng, nb, shift=2.0):
    """Ten items, each pair correlated 0.5; bad parts are moved in x0 (up) and x1 (down) only."""
    r = np.random.default_rng(seed)
    x = r.normal(size=(ng + nb, 10)) @ np.linalg.cholesky(0.5 * np.ones((10, 10)) + 0.5 * np.eye(10)).T
    x[ng:, 0] += shift
    x[ng:, 1] -= shift
    return x, list(range(1, ng + 1)), list(range(ng + 1, ng + nb + 1))


# ------------------------------------------------------------------------------------------------ published numbers
def test_the_published_gains_follow_from_the_published_runs():
    plan = mt._regular_array(5)[:, :17]
    for runs in (LIVER["run_sn"], LIVER["run_sn_adjoint"]):
        sn = np.array(runs)
        with_it = np.array([sn[c].mean() for c in plan.T])
        gain = with_it - np.array([sn[~c].mean() for c in plan.T])
        assert np.abs(gain - LIVER["gain"]).max() < 0.0016          # printed with three decimals
    assert np.abs(np.array([np.array(LIVER["run_sn"])[c].mean() for c in plan.T]) - LIVER["level1"]).max() < 0.0011


def test_the_published_inverse_and_the_distances_by_the_adjoint_matrix():
    corr, inverse = np.array(LIVER["corr"]), np.array(LIVER["inverse"])
    assert np.abs(np.linalg.inv(corr) - inverse).max() < 0.11 and np.abs(inverse).max() > 16          # the correlation has three decimals
    assert np.linalg.det(corr) == pytest.approx(LIVER["determinant"], rel=0.01)
    assert np.array(LIVER["abnormal_md"]) * LIVER["determinant"] == pytest.approx(np.array(LIVER["abnormal_mda"]), abs=6e-6)


def test_the_mean_of_the_unit_space_is_the_published_one():
    s = mt.mt_space(_table(np.random.default_rng(0).normal(size=(200, 17))))
    assert s["md_sq_mean"] == pytest.approx(199 / 200, rel=REL) and round(s["md_sq_mean"], 3) == LIVER["normal_mean"]


def test_the_larger_arrays_continue_the_published_ones():
    for name, k in (("L4", 2), ("L8", 3), ("L16", 4)):
        assert np.array_equal(mt._regular_array(k), np.array(OA_PUBLISHED[name]["rows"]) == 1)
    a = np.where(mt._regular_array(6), 1, -1)
    assert np.array_equal(a.T @ a, 64 * np.eye(63))
    assert [mt._two_level(p)[0] for p in (1, 2, 3, 4, 5, 8, 9, 16, 17, 32)] == ["L4", "L4", "L8", "L8", "L16", "L16", "L32", "L32", "L64", "L64"]


def test_a_pair_is_not_credited_to_a_third_item():
    for p in (2, 3, 4, 7, 13, 30):
        a = np.where(mt._two_level(p)[1], 1, -1)
        assert a.shape[1] == p and np.array_equal(a.T @ a, len(a) * np.eye(p))
        mixed = 0
        for i in range(p):
            for j in range(i):
                mixed += int(np.abs(a[:, i] * a[:, j] @ np.delete(a, (i, j), 1)).sum())
        assert mixed == 0
    r = np.random.default_rng(13)
    x = r.normal(size=(120, 4))
    x[:, 1] = 0.98 * x[:, 0] + 0.1 * x[:, 1]
    x[80:, 1] += 0.7 * r.choice([-1, 1], 40)
    f = mt.mt_items(_table(x), range(1, 81), range(81, 121))
    assert set(f["item"][:2]) == {"x0", "x1"} and f["gain"][1] > f["gain"][2] + 3


# ------------------------------------------------------------------------------------------------ independent computations
def test_the_distance_is_that_of_scipy_and_of_spc():
    from scipy.spatial.distance import mahalanobis
    x, good, bad = _parts(1, 50, 10)
    s = mt.mt_space(_table(x), good)
    d = mt.mt_distance(s, _table(x))["md_sq"]
    inv = np.linalg.inv(np.cov(x[:50], rowvar=False))
    assert d == pytest.approx([mahalanobis(v, x[:50].mean(0), inv) ** 2 / 10 for v in x], rel=1e-9)
    old = spc.spc_mt_unit_space(x[:50])
    assert d == pytest.approx(spc.spc_mt_distance(x, old["mean"], old["std"], old["inv_corr"])["md_sq"], rel=REL)


def test_a_good_part_is_measured_by_the_others():
    x = np.random.default_rng(2).normal(size=(40, 5))
    s = mt.mt_space(_table(x))
    want = []
    for i in range(40):
        y = np.delete(x, i, 0)
        d = x[i] - y.mean(0)
        want.append(d @ np.linalg.inv(np.cov(y, rowvar=False)) @ d / 5)
    assert s["md_sq_new"] == pytest.approx(want, rel=1e-9) and s["md_sq_new"].mean() > s["md_sq_mean"]


def test_the_shrinking_is_that_of_ledoit_and_wolf():
    cov = pytest.importorskip("sklearn.covariance")
    x = np.random.default_rng(3).normal(size=(20, 12)) @ np.linalg.cholesky(0.5 * np.ones((12, 12)) + 0.5 * np.eye(12)).T
    s = mt.mt_space(_table(x))
    assert s["shrink"] == pytest.approx(cov.ledoit_wolf_shrinkage((x - x.mean(0)) / x.std(0), assume_centered=True), rel=1e-9)
    assert len(s["notes"]) >= 1
    assert any("few" in n for n in s["notes"])


def test_the_share_of_good_parts_dropped_is_the_one_asked_for():
    r = np.random.default_rng(4)
    lost = []
    for _ in range(40):
        s = mt.mt_space(_table(r.normal(size=(30, 6))))
        limit = mt.mt_limit(s, allowed=0.05)
        assert limit["by"] in ("F", "counted") and (limit["limit"] == limit["F"] or limit["by"] == "counted")
        assert limit["F"] == pytest.approx((900 - 1) / (30 * 24) * stats.f.ppf(0.95, 6, 24), rel=1e-9)
        lost.append((mt.mt_distance(s, _table(r.normal(size=(1000, 6))))["md_sq"] >= limit["F"]).mean())
    assert np.mean(lost) == pytest.approx(0.05, abs=0.012)
    skew = mt.mt_space(_table(np.exp(1.2 * r.normal(size=(60, 6)))))
    bad_fit = mt.mt_limit(skew)
    assert bad_fit["fit"]["p_value"] < 0.05 and any("do not follow the distribution" in n for n in bad_fit["notes"])


def test_long_tails_do_not_undo_the_share_asked_for():
    """Real good parts have long tails; the limit must not jump to the farthest of them then (steel plates: 5 % asked, 0 to 1 % dropped)."""
    r, lost = np.random.default_rng(14), []
    for _ in range(40):
        limit = mt.mt_limit(s := mt.mt_space(_table(r.standard_t(3, size=(70, 6)))), allowed=0.05)
        assert limit["by"] in ("counted", "F")
        lost.append((mt.mt_distance(s, _table(r.standard_t(3, size=(1000, 6))))["md_sq"] >= limit["limit"]).mean())
    assert np.mean(lost) == pytest.approx(0.05, abs=0.025)


def test_a_sample_drawn_anew_may_lose_what_told_two_items_apart(monkeypatch):
    """Found on the steel plates: two columns alike but for a few parts gave a singular correlation in one of the repeats."""
    r = np.random.default_rng(0)
    a = (np.arange(95) % 2).astype(float)
    x = np.c_[a, a, r.normal(size=(95, 3))]
    x[0, 1] = 1.0 - x[0, 1]
    bad = r.normal(size=(20, 5)) + 2
    seen, gains = [], mt._gains
    monkeypatch.setattr(mt, "_gains", lambda space, *rest: seen.append(np.linalg.cond(space.shrunk())) or gains(space, *rest))
    mt.mt_items(_table(np.r_[x, bad]), range(1, 96), range(96, 116), repeats=30)
    assert len(seen) == 31 and max(seen) < 1e4


def test_long_tails_and_rounded_values_are_not_two_kinds():
    r = np.random.default_rng(15)
    rounded = np.round(243 - r.exponential(0.8, 500)) + r.normal(0, 0.05, 500)
    for x in (np.c_[rounded, r.normal(size=(500, 2))], np.exp(r.normal(size=(500, 3)))):
        assert not [n for n in mt.mt_space(_table(x))["notes"] if "separate groups" in n]


def test_the_box_is_the_best_box_or_nearly():
    miss = []
    for k in range(60):
        r = np.random.default_rng(k)
        x, cost, good = np.r_[r.normal(size=(8, 2)), r.normal(size=(6, 2)) * 2 + 0.5], (0.5, 1, 3)[k % 3], np.arange(14) < 8
        w, best = np.where(good, 1.0, -cost), 0.0
        v, u = np.sort(x[:, 0]), np.sort(x[:, 1])
        spans = [[(c >= q[a]) & (c <= q[b]) for a in range(14) for b in range(a, 14)] for c, q in ((x[:, 0], v), (x[:, 1], u))]
        best = max(best, (np.array(spans[0], float) * w @ np.array(spans[1], float).T).max())
        s = mt._Sorted(x, good, cost)
        miss.append(best - w[mt._inside(x, mt._ends(s, mt._box(s, 3)))].sum())
    assert min(miss) > -1e-9 and np.mean(np.array(miss) > 1e-9) <= 0.05


# ------------------------------------------------------------------------------------------------ parts whose truth is known
def test_the_two_items_that_matter_are_found_among_ten():
    other = []
    for seed in range(15):
        x, good, bad = _parts(seed, 60, 20)
        f = mt.mt_items(_table(x), good, bad)
        assert {"x0", "x1"} <= set(f["use"][:2]) and f["array"] == "L32" and f["sn_use"] > f["sn_all"]
        other.append(len(f["use"]) - 2)
    assert np.mean(other) < 2.5                                  # of eight; they are correlated with the two


def test_the_samples_held_back_tell_how_new_parts_will_do():
    told, true = [], []
    for seed in range(8):
        x, good, bad = _parts(seed, 100, 50)
        o = mt.mt_optimize(_table(x), good, bad)
        new, g, b = _parts(1000 + seed, 4000, 4000)
        t = mt.mt_distance(o["space"], _table(new))
        for kind, keep in (("md", select_rows(t, o["where_md"]).keep), ("box", select_rows(t, o["where"]).keep)):
            w = o["compare"]["held_back"][kind]
            told.append(len(w["dropped_good"]) / 100 + len(w["missed_bad"]) / 50)
            true.append((~keep[:4000]).mean() + keep[4000:].mean())
        assert o["chance"] < 1e-6
    assert np.mean(told) == pytest.approx(np.mean(true), abs=0.05)
    assert np.mean(true[::2]) < 0.7 * np.mean(true[1::2]) and np.mean(true[::2]) < 0.20          # best possible: 0.046


def test_the_limits_come_near_the_true_best_ones():
    r = np.random.default_rng(5)
    x = np.r_[r.normal(size=(2000, 3)), r.normal(size=(2000, 3)) + [3, 0, 0]]
    q = mt.mt_ranges(_table(x[:, :3]), range(1, 2001), range(2001, 4001), terms=1)
    assert list(q["ranges"]) == ["x0"] and q["ranges"]["x0"][0] is None and q["ranges"]["x0"][1] == pytest.approx(1.5, abs=0.2)
    dear = mt.mt_ranges(_table(x[:, :3]), range(1, 2001), range(2001, 4001), terms=1, miss_cost=10)
    assert dear["ranges"]["x0"][1] == pytest.approx(1.5 - math.log(10) / 3, abs=0.25)


def test_a_pair_that_does_not_fit_together_needs_the_distance():
    r = np.random.default_rng(6)
    a = r.normal(size=(120, 2))
    a[:, 1] = 0.95 * a[:, 0] + 0.3 * a[:, 1]
    a[80:, 1] -= 2.2 * np.sign(a[80:, 0])
    o = mt.mt_optimize({"length": a[:, 0], "weight": a[:, 1]}, range(1, 81), range(81, 121))
    assert set(o["items"]["use"]) == {"length", "weight"} and o["advice"] == "md"
    w = o["compare"]["held_back"]
    assert len(w["md"]["missed_bad"]) + len(w["md"]["dropped_good"]) < 0.5 * (len(w["box"]["missed_bad"]) + len(w["box"]["dropped_good"]))
    assert len(o["compare"]["samples"]["extra_dropped"]) + len(o["compare"]["samples"]["extra_missed"]) > 5


def test_samples_without_a_difference_are_said_to_have_none():
    said = []
    for seed in range(10):
        x = np.random.default_rng(seed).normal(size=(40, 12))
        o = mt.mt_optimize(_table(x), range(1, 21), range(21, 41))
        said.append((o["advice"] == "none" or o["chance"] > 0.05, o["ranges"]["sure"]))
    assert np.mean([a for a, _ in said]) >= 0.9 and np.mean([b for _, b in said]) <= 0.2


def test_good_parts_of_two_kinds_are_noticed_and_the_weakness_is_real():
    r = np.random.default_rng(7)
    x = r.normal(size=(60, 3))
    x[:30, 0] += 10
    s = mt.mt_space(_table(x))
    assert len(s["notes"]) >= 1
    assert any("two separate groups" in n for n in s["notes"])
    between = {"x0": [5.0], "x1": [0.0], "x2": [0.0]}
    assert mt.mt_distance(s, between)["md_sq"][0] < 1 < 5 < mt.mt_distance(mt.mt_space(_table(x), range(1, 31)), between)["md_sq"][0]
    quiet = [mt.mt_space(_table(f(np.random.default_rng(k).normal(size=(60, 8)))))["notes"] for k in range(20) for f in (np.asarray, np.exp)]
    assert not any("separate groups" in n for q in quiet for n in q)


# ------------------------------------------------------------------------------------------------ difficult items
def test_difficult_items_leave_with_a_reason():
    r = np.random.default_rng(8)
    a, c = r.normal(size=80), r.normal(size=80)
    gap = c.copy()
    gap[:40] = np.nan
    one = r.normal(size=80)
    one[5] = np.nan
    t = {"a": a, "twice": 2 * a + 1e-4 * c, "c": c, "sum": a + c, "holes": np.zeros(80), "gap": gap, "one": one, "turn": r.uniform(0, 360, 80)}
    s = mt.mt_space(t, periods={"turn": 360})
    assert s["items"] == ["a", "c", "one"] and s["n"] == 79 and s["constant"] == {"holes": 0.0}
    assert "Most are missing in one (1)" in " ".join(s["notes"])
    assert [w in s["left_out"][n] for n, w in (("twice", "same as a"), ("sum", "follows"), ("holes", "value 0"), ("gap", "40 of 80"), ("turn", "every direction"))] == [True] * 5
    d = mt.mt_distance(s, t)
    assert np.flatnonzero(np.isnan(d["md_sq"])).tolist() == [5] and d["md_item"][5] is None and d["missing"]["md_sq"][0]["labels"].tolist() == [6]
    with pytest.raises(ValueError, match="without shrink"):
        mt.mt_space(_table(r.normal(size=(8, 10))), shrink=0)
    with pytest.raises(ValueError, match="at least 5 good"):
        mt.mt_space(t, good=[1, 2, 3])


def test_an_angle_goes_round():
    r = np.random.default_rng(9)
    turn = (180 + 3 * r.normal(size=70) + 180) % 360 - 180
    t = {"turn": turn, "size": r.normal(size=70)}
    s = mt.mt_space(t, periods={"turn": 360})
    d = mt.mt_distance(s, {"turn": [179.0, -179.0, 0.0], "size": [0.0] * 3})["md_sq"]
    assert d[0] < 1 and d[1] < 1 and d[2] > 500
    t["turn"] = np.r_[turn, 150.0, 155.0, -150.0, -160.0]
    t["size"] = np.r_[t["size"], 0.0, 0.1, 0.2, 0.3]
    q = mt.mt_ranges(t, range(1, 71), range(71, 75), periods={"turn": 360})
    low, high = q["ranges"]["turn"]
    assert 155 < low < 180 and -180 < high < -160
    assert select_rows(t, q["where"], periods=q["periods"]).kept.tolist() == list(range(70))


def test_only_good_parts_say_only_what_is_usual():
    x, good, _ = _parts(10, 80, 1)
    o = mt.mt_optimize(_table(x), good)
    assert o["items"] is None and o["advice"] == "good only" and o["compare"]["samples"]["box"]["missed_bad"] is None and math.isnan(o["limit"]["missed_bad"])
    assert len(o["ranges"]["ranges"]) == 10 and any("not known" in n for n in o["notes"])
    new = np.random.default_rng(11).normal(size=(20000, 10)) @ np.linalg.cholesky(0.5 * np.ones((10, 10)) + 0.5 * np.eye(10)).T
    assert 0 < (~select_rows(_table(new), o["where"]).keep).mean() < 0.02


def test_a_share_that_the_ranges_cannot_use_is_told():
    x, good, bad = _parts(0, 40, 20)
    for call in (mt.mt_ranges, lambda *a, **k: mt.mt_optimize(*a, **k)["ranges"]):
        assert "allowed is not used" in " ".join(call(_table(x), good, bad, allowed=0.05)["notes"])
        assert "allowed is not used" not in " ".join(call(_table(x), good, bad)["notes"])
    wide, narrow = (mt.mt_ranges(_table(x), good, allowed=a)["ranges"]["x0"] for a in (0.001, 0.3))
    assert wide[0] < narrow[0] < narrow[1] < wide[1]


def test_the_way_from_a_label_image():
    from objtable import object_select, object_table
    lab, r = np.zeros((40, 30 * 40), np.int32), np.random.default_rng(12)
    for k in range(40):
        h, w = (int(v) for v in r.integers(10, 16, 2)) if k < 28 else (int(r.integers(10, 16)), int(r.integers(20, 26)))
        lab[5:5 + h, 30 * k + 1:30 * k + 1 + w] = k + 1
        if k in (30, 31, 32):
            lab[7:9, 30 * k + 4:30 * k + 6] = 0
    good, bad = range(1, 29), range(29, 41)
    t = object_table(lab, features="width height holes orientation_deg row")
    o = mt.mt_optimize(t, good, bad)
    assert object_select(lab, o["where"])["labels"].tolist() == list(good)
    assert "row" not in o["ranges"]["histograms"] and "holes" in o["space"]["constant"] and o["ranges"]["turn_risk"].get("width", "").startswith("changes")
    assert "width" not in mt.mt_optimize(object_table(lab, features="area width holes"), good, bad, turned=True)["ranges"]["histograms"]
    h = o["ranges"]["histograms"]["width"]
    assert h["good"].sum() == 28 and h["bad"].sum() == 12 and h["high"] == o["ranges"]["ranges"]["width"][1]


def test_an_item_that_many_parts_lack_goes_and_the_rest_is_unknown():
    x, good, bad = _parts(3, 100, 30)
    x[:8, 9] = np.nan                               # 8 % of the good parts
    x[[8, 9, 100], 0] = np.nan                      # 2 % of the good parts and a bad one
    s = mt.mt_space(_table(x), good)
    assert "8 of 100 good parts (8.0 %)" in s["left_out"]["x9"] and s["missing"] == {"x0": 0.02, "x9": 0.08} and s["n"] == 98
    every = mt.mt_space(_table(x), good, most_missing=1)
    assert "x9" in every["items"] and every["n"] == 90
    o = mt.mt_optimize(_table(x), good, bad, items="x0 x1 x2")
    assert "x0" in o["space"]["items"]
    for w in (o["compare"]["samples"]["md"], o["compare"]["held_back"]["md"]):
        assert set(w["unknown_good"].tolist()) <= {9, 10} and set(w["unknown_bad"].tolist()) <= {101}
        assert not set(w["dropped_good"].tolist()) & {9, 10} and 101 not in w["missed_bad"].tolist()
    w = o["compare"]["samples"]["md"]
    assert w["unknown_good"].tolist() == [9, 10] and w["unknown_bad"].tolist() == [101] and "they are unknown, not good" in " ".join(o["notes"])
    assert not select_rows(o["table"], o["where_md"]).keep[[8, 9, 100]].any()
    one = np.random.default_rng(0).normal(size=(12, 2))
    one[3, 1] = np.nan                              # a single gap among few parts costs the part, not the item
    assert mt.mt_space(_table(one))["items"] == ["x0", "x1"]


def test_too_many_items_are_refused_with_another_way():
    r = np.random.default_rng(16)
    x = r.normal(size=(120, 30))
    x[80:, 0] += 3
    t, good, bad = _table(x), np.arange(1, 81), np.arange(81, 121)
    for call in (mt.mt_items, mt.mt_optimize):
        with pytest.raises(ValueError, match=r"30 items are more than 20 .*(seconds|minutes).*good\[::2\].*53 % and 35 %"):
            call(t, good, bad, most_items=20)
    f = mt.mt_items(t, good[::2], bad[::2])
    assert f["samples"]["good"].tolist() == good[::2].tolist() and "x0" in f["use"] and len(f["use"]) <= 20
    o = mt.mt_optimize(t, good[1::2], bad[1::2], items=f, most_items=20)
    assert set(o["space"]["items"]) <= set(f["use"]) and not [n for n in o["notes"] if "used to choose" in n]
    for again in (mt.mt_optimize(t, good, bad, items=f, most_items=20), mt.mt_ranges(t, good, bad, items=f)):
        assert [n for n in again["notes"] if n.startswith("60 of these samples were also used to choose the items")]
    with pytest.raises(ValueError, match="answer of mt_items"):
        mt.mt_optimize(t, good, bad, items={"use": ["x0"]})


def test_the_interval_of_one_item_is_that_of_all_items_together():
    r = np.random.default_rng(17)
    x = np.round(r.normal(size=(60, 5)), 1)
    x[r.random(x.shape) < 0.05] = np.nan
    s = mt._Sorted(x, np.arange(60) < 35, 1.5)
    for _ in range(20):
        keep, harder = r.random(60) < 0.7, float(r.choice([0.25, 1.0, 4.0]))
        whole = s.best(keep, harder)
        for j in range(5):
            assert [float(v[0]) for v in s.best(keep, harder, item=j)] == [float(v[j]) for v in whole]


def test_a_distance_of_exactly_zero_has_a_limit():
    assert mt.mt_limit([0.0, 0.2], [0.0, 0.1], miss_cost=5)["limit"] == 0.0                 # dropping all is cheapest
    keep = mt.mt_limit([0.0, 0.0], [0.0], miss_cost=0.1)
    assert keep["limit"] > 0 and keep["dropped_good"] == 0


def test_wrong_calls_are_refused():
    x, good, bad = _parts(0, 20, 5)
    t = _table(x)
    for call, word in ((lambda: mt.mt_items(t, good, [20]), "as good and as bad"), (lambda: mt.mt_items(t, good, [99]), "not in the table"),
                       (lambda: mt.mt_space(t, items="nothing"), "no column"), (lambda: mt.mt_ranges(t, good, bad, miss_cost=0), "miss_cost"),
                       (lambda: mt.mt_limit([]), "no distance"), (lambda: mt.mt_distance({}, t), "answer of mt_space"),
                       (lambda: mt.mt_space({"a": ["x", "y"]}), "no item"), (lambda: mt.mt_optimize(t, good, []), "bad is empty"),
                       (lambda: mt.mt_space(t, most_missing=2), "most_missing"), (lambda: mt.mt_items(t, good, bad, most_items=0), "most_items")):
        with pytest.raises(ValueError, match=word):
            call()


# ------------------------------------------------------------------------------------------------ parts that are too much alike
def _shapes(kind, seed, ng, nb, sizes):
    """Label image of exact rectangles or discs that come in a few *sizes* only, and its table."""
    import objtable
    r = np.random.default_rng(seed)
    good, bad = r.integers(12, 60, (sizes, 2)), r.integers(12, 60, (sizes, 2))
    lab, (row, col) = np.zeros((70, 70 * (ng + nb)), np.int32), np.mgrid[:70, :70]
    for k in range(ng + nb):
        w, h = (good if k < ng else bad)[k % sizes]
        inside = (row - 34) ** 2 + (col - 34) ** 2 <= (w / 2) ** 2 if kind == "disc" else (row >= 4) & (row < 4 + h) & (col >= 4) & (col < 4 + w)
        lab[:, 70 * k:70 * k + 70][inside] = k + 1
    return objtable.object_table(lab, features="area width height perimeter solidity extent circularity"), range(1, ng + 1), range(ng + 1, ng + nb + 1)


@pytest.mark.parametrize("kind", ["rectangle", "disc"])
def test_exact_shapes_in_a_few_sizes_give_an_answer(kind):
    seen = 0
    for seed in range(24):
        ng, nb = [(6, 3), (8, 4), (9, 5), (12, 6), (20, 8), (40, 12)][seed % 6]
        t, g, b = _shapes(kind, seed, ng, nb, 2 + seed % 5)
        o = mt.mt_optimize(t, g, b)
        s = mt.mt_space(t, g)
        assert np.isfinite(o["limit"]["limit"]) and np.isfinite(s["md_sq"]).all()
        assert set(s["items"]) | set(s["left_out"]) == {"area", "width", "height", "perimeter", "solidity", "extent", "circularity"}
        assert len(s["items"]) == 1 or np.linalg.eigvalsh((1 - s["shrink"]) * s["corr"] + s["shrink"] * np.eye(s["p"]))[0] > 9e-7
        assert "" not in s["left_out"].values()
        seen += 1
    assert seen == 24


def test_an_item_that_is_the_sum_of_others_is_left_out_also_with_few_parts():
    x = np.random.default_rng(0).normal(size=(8, 4))
    x[:, 3] = x[:, 0] + x[:, 1]
    s = mt.mt_space(_table(x))
    assert s["items"] == ["x0", "x1", "x2"] and "follows from the other items" in s["left_out"]["x3"]
    x[:, 3] = np.random.default_rng(1).normal(size=8)
    assert mt.mt_space(_table(x))["left_out"] == {}


@pytest.mark.parametrize("op", [mt.mt_optimize, mt.mt_items])
def test_copies_of_one_part_are_refused_with_the_reason(op):
    t, g, b = _shapes("rectangle", 0, 10, 5, 1)
    with pytest.raises(ValueError, match="no item is left for a unit space: .*all good parts have the value .* and 2 more; .*mt_ranges takes such items"):
        op(t, g, b)
    assert mt.mt_ranges(t, g, b)["where"]


def test_copies_of_two_parts_leave_one_item():
    t, g, b = _shapes("rectangle", 1, 20, 6, 2)
    s = mt.mt_space(t, g)
    assert len(s["items"]) == 1 and any("nearly the same as" in v for v in s["left_out"].values())
    mt.mt_optimize(t, g, b)


def test_shrink_0_on_parts_that_do_not_differ_enough_is_refused_with_the_reason():
    x = np.repeat(np.random.default_rng(0).normal(size=(3, 4)), 3, axis=0)
    with pytest.raises(ValueError, match="only 3 of the 9 good parts differ"):
        mt.mt_space(_table(x), shrink=0)
    s = mt.mt_space(_table(x))
    assert s["shrink"] >= 0.1 or len(s["items"]) <= 2


# ------------------------------------------------------------------------------------------------ what must not pass in silence (review 1)
def _bars(seed, n, wrong=0):
    """Length, weight that goes with it, width; the first *wrong* ones weigh 1.0 too little."""
    r = np.random.default_rng(seed)
    a = r.normal(size=n)
    w = 9 + 0.2 * a + 0.05 * r.normal(size=n)
    w[:wrong] -= 1.0
    return {"length": 50 + a, "weight": w, "width": 20 + 0.5 * r.normal(size=n)}


@pytest.mark.parametrize("wrong", [1, 3, 6, 12])
def test_bad_parts_among_the_good_samples_are_named(wrong):
    s = mt.mt_space(_bars(0, 60, wrong))
    who = s["suspects"]
    assert len(set(who["label"].tolist()) & set(range(1, wrong + 1))) >= 0.9 * wrong and len(who["label"]) <= wrong + 1
    assert who["item"][0] in ("weight", "length") and s["n"] == 60                       # nothing was removed
    limit = mt.mt_limit(s)
    assert 3 < limit["limit_without_suspects"] < 6 and "lie far from the others: " in " | ".join(limit["notes"]) and "without them" in " | ".join(limit["notes"])
    assert wrong != 1 or (limit["limit"] > 50 and who["label"].tolist() == [1])


def test_good_samples_without_a_wrong_one_are_seldom_suspected():
    said = [len(mt.mt_space(_bars(seed, 60))["suspects"]["label"]) > 0 for seed in range(100)]
    assert sum(said) <= 5
    s = mt.mt_space(_bars(0, 7))                                           # too few to tell
    assert not s["suspects"]["checked"] and "cannot be told" in " | ".join(s["notes"])


def _width_only(seed=0):
    t = _bars(seed, 90)
    t["width"][60:] += 3.0
    return t, range(1, 61), range(61, 91)


def test_a_fault_in_an_item_that_is_not_used_is_unknown_and_not_good():
    o = mt.mt_optimize(*_width_only())
    assert o["items"]["use"] == ["width"]
    new = {"length": [50.0, 50.0, 50.0], "weight": [9.0, 12.0, 9.0], "width": [20.0, 20.0, -500.0]}
    t = mt.mt_distance(o["space"], new)
    assert select_rows(t, o["where_md"]).kept.tolist() == [0] and np.isnan(t["md_sq"][1])
    assert ("weight", [2]) in [(m["reason"].split()[0], m["labels"].tolist()) for m in t["missing"]["md_sq"]]
    assert select_rows(new, o["where"]).kept.tolist() == [0, 1, 2]                       # what the condition alone lets pass
    assert select_rows(new, "%s and %s" % (o["where_known"], o["where"])).kept.tolist() == [0]
    assert "weight" in o["ranges"]["unseen"] and "where does not look at length, weight" in " | ".join(o["notes"])
    assert "the distance does not use length, weight" in " | ".join(o["notes"])


def test_new_good_parts_are_hardly_ever_unknown():
    lost = [np.isnan(mt.mt_distance(mt.mt_optimize(*_width_only(seed))["space"], _bars(50 + seed, 20000))["md_sq"]).mean() for seed in range(3)]
    assert max(lost) <= 0.001


def test_a_constant_item_gets_a_range_only_when_its_steps_are_known():
    t = {"length": np.random.default_rng(0).normal(50, 1, 40), "thick": np.ones(40), "holes": np.ones(40), "pins": np.ones(40, np.int64)}
    r = mt.mt_ranges(t, range(1, 41))
    assert "thick" not in r["ranges"] and r["ranges"]["holes"] == (0.5, 1.5) and r["ranges"]["pins"] == (0.5, 1.5) and r["unseen"] == ["thick"]
    new = {"length": [50.0, 50.0], "thick": [1.0, 0.5], "holes": [1, 1], "pins": [1, 1]}
    assert select_rows(new, r["where_known"]).kept.tolist() == [0]
    d = mt.mt_distance(mt.mt_space(t), new)
    assert np.isfinite(d["md_sq"][0]) and np.isnan(d["md_sq"][1])


def test_other_units_than_those_of_the_samples_are_refused():
    t = _bars(1, 40)
    s = mt.mt_space({**t, "units": {"length": "mm", "weight": "g"}})
    with pytest.raises(ValueError, match="length in mm, now in px"):
        mt.mt_distance(s, {**t, "units": {"length": "px", "weight": "g"}})
    want = mt.mt_distance(s, {**t, "units": {"length": "mm"}})["md_sq"]
    assert np.array_equal(mt.mt_distance(s, t)["md_sq"], want)
    w, g, b = _width_only()
    f = mt.mt_items({**w, "units": {"width": "mm"}}, g, b)
    with pytest.raises(ValueError, match="width in mm, now in px"):
        mt.mt_optimize({**w, "units": {"width": "px"}}, g, b, items=f)


def test_a_table_of_pandas_gives_the_same_answer():
    pd = pytest.importorskip("pandas")
    t = _bars(2, 40)
    want = mt.mt_space(t)["md_sq"]
    for frame in (pd.DataFrame(t), dict(pd.DataFrame(t))):
        s = mt.mt_space(frame)
        assert np.array_equal(s["md_sq"], want) and np.array_equal(mt.mt_distance(s, frame)["md_sq"], mt.mt_distance(s, t)["md_sq"])
    with pytest.raises(ValueError, match=r"give dict\(name="):
        mt.mt_space([1, 2, 3])


def test_few_samples_are_told_and_what_a_window_needs_is_in_the_answer():
    t, g, b = _width_only()
    t["weight"][[4, 70]] = np.nan
    o = mt.mt_optimize(t, g, b, items=["width", "weight"])
    assert set(o["unknown"]) == {"good", "bad"} and "label" in o["suspects"]
    assert "too good by 0.2 to 0.4" in " | ".join(o["notes"])
    big = {k: np.r_[v[:60], v[:60] + 0.01, v[60:], v[60:] + 0.01] for k, v in _width_only()[0].items()}
    assert "too good by" not in " | ".join(mt.mt_optimize(big, range(1, 121), range(121, 181))["notes"])


def test_items_left_out_by_mt_items_are_still_looked_at_from_far():
    t, g, b = _width_only()
    f = mt.mt_items(t, g, b)
    o = mt.mt_optimize(t, g, b, items=f)
    assert f["use"] == ["width"] and "length, weight" in " | ".join(o["notes"])
    new = {"length": [50.0, 50.0], "weight": [9.0, 12.0], "width": [20.0, 20.0]}
    assert select_rows(mt.mt_distance(o["space"], new), o["where_md"]).kept.tolist() == [0]
    assert select_rows(new, "%s and %s" % (o["where_known"], o["where"])).kept.tolist() == [0]
    r = mt.mt_ranges(t, g, b, items=f)
    assert "weight" in r["unseen"] and "weight" in r["where_known"]


def test_an_empty_list_of_suspects_is_no_proof_and_a_long_one_no_order():
    s = mt.mt_space(_bars(0, 60))
    assert len(s["suspects"]["label"]) == 0 and "does not mean that all are good" in " | ".join(s["notes"])
    assert "does not mean that all are good" in " | ".join(mt.mt_limit(s)["notes"])
    assert "do not leave them all out; look at the first 10 only" in " | ".join(mt.mt_space(_bars(0, 60, 6))["notes"])
    assert "do not leave them all out" not in " | ".join(mt.mt_space(_bars(0, 60, 1))["notes"])


# ------------------------------------------------------------------------------------------------ what the review of 1.3.7 found
def _one_out(x, i):
    y = np.delete(x, i, 0)
    d = x[i] - y.mean(0)
    return d @ np.linalg.solve(np.atleast_2d(np.cov(y, rowvar=False)), d) / x.shape[1]


@pytest.mark.parametrize("level,far", [(0.0, 100.0), (4.2, 5.0), (1e-12, 3e-12), (7.0, -900.0)])
def test_a_part_that_the_others_cannot_measure_sets_no_limit(level, far):
    """Before: 4.8e12 came out of the rounding, became the limit, and a reading of 10000 passed."""
    x = np.array([level] * 5 + [far])
    s = mt.mt_space({"reading": x})
    assert np.isnan(s["md_sq_new"]).tolist() == [False] * 5 + [True] and "[6] have no md_sq_new" in " | ".join(s["notes"])
    assert s["md_sq_new"][:5] == pytest.approx([_one_out(x[:, None], i) for i in range(5)], rel=1e-9)
    limit = mt.mt_limit(s)["limit"]
    assert limit < 100
    assert mt.mt_distance(s, {"reading": [level + 100 * (far - level)]})["md_sq"][0] > limit


def test_what_cannot_be_measured_does_not_depend_on_the_unit_with_shrinking_either():
    for shrink in (0.3, 1):
        got = [mt.mt_space({"a": [0, 0, 0, 0, 0, k], "b": [1, 2, 4, 3, 5, 1]}, shrink=shrink)["md_sq_new"] for k in (1, 1000)]
        assert np.isnan(got[0]).tolist() == [False] * 5 + [True] and got[0][:5] == pytest.approx(got[1][:5], rel=1e-9)


def test_two_items_that_only_one_part_tells_apart_leave_that_part_unmeasured():
    x = np.random.default_rng(0).normal(size=(30, 2))
    x[:, 1] = x[:, 0]
    x[4, 1] += 2.0
    s = mt.mt_space(_table(x))
    assert s["items"] == ["x0", "x1"] and np.flatnonzero(np.isnan(s["md_sq_new"])).tolist() == [4]


def test_a_far_good_part_that_can_be_measured_keeps_its_distance():
    x = np.r_[np.random.default_rng(0).normal(size=30), 1e3][:, None]
    s = mt.mt_space(_table(x))
    assert s["md_sq_new"][30] == pytest.approx(_one_out(x, 30), rel=1e-6) and s["md_sq_new"][30] > 1e5
    few = np.random.default_rng(1).normal(size=(14, 12))                    # as few as shrink=0 allows; in ten parts it was up to 50 times too small
    assert mt.mt_space(_table(few), shrink=0)["md_sq_new"] == pytest.approx([_one_out(few, i) for i in range(14)], rel=1e-6)


def test_a_bad_part_that_is_unknown_anyway_does_not_move_the_limit():
    """Before: the limit was 0 and dropped all good parts, to catch a bad one that no limit lets pass."""
    t = {"reading": [0, 1, 2, 3, 4, 2], "holes": [0, 0, 0, 0, 0, 1]}
    o = mt.mt_optimize(t, good=[1, 2, 3, 4, 5], bad=[6], miss_cost=10)
    w = o["compare"]["samples"]["md"]
    assert w["unknown_bad"].tolist() == [6] and w["dropped_good"].tolist() == [] and w["missed_bad"].tolist() == [] and o["limit"]["limit"] > 0
    assert "made from the good parts alone" in " | ".join(o["notes"])
    r = np.random.default_rng(3)                                            # known and unknown bad parts together: as if the unknown ones were not there
    x = np.c_[r.normal(size=(70, 3)), np.zeros(70)]
    x[50:60, 0] += 6
    x[60:, 3] = 1
    names, good = ["a", "b", "c", "holes"], range(1, 51)
    both = mt.mt_optimize(_table(x, names), good, range(51, 71), items=names, miss_cost=5)
    s = both["space"]
    want = mt.mt_limit(s["md_sq_new"], mt.mt_distance(s, _table(x[50:60], names))["md_sq"], miss_cost=5)["limit"]
    assert both["limit"]["limit"] == want and both["compare"]["samples"]["md"]["unknown_bad"].tolist() == list(range(61, 71))
    assert len(both["compare"]["held_back"]["md"]["dropped_good"]) <= 5


def test_the_space_measures_an_angle_as_it_was_learned():
    """Before: the angle was cut open around the mean of the values, not the mean direction: 12.2 while learning, 10.9 when used again."""
    values, query = [0, 1, 2, 3, 120], -160
    want = (query - np.mean(values)) ** 2 / np.var(values, ddof=1)
    o = mt.mt_optimize({"turn": [*values, query]}, good=[1, 2, 3, 4, 5], periods={"turn": 360})
    s = o["space"]
    saved = json.loads(json.dumps({k: np.asarray(s[k]).tolist() if k in ("mean", "std", "inv_corr") else s[k]
                                   for k in ("items", "n", "p", "shrink", "mean", "std", "inv_corr", "periods", "centres", "watch", "units")}))
    for space in (s, saved):
        assert mt.mt_distance(space, {"turn": [query, query + 360]})["md_sq"] == pytest.approx([want, want], rel=1e-9)
    assert o["table"]["md_sq"][5] == pytest.approx(want, rel=1e-9)
    older = {k: v for k, v in s.items() if k != "centres"}
    assert np.isfinite(mt.mt_distance(older, {"turn": [2.0]})["md_sq"][0])
    with pytest.raises(ValueError, match="damaged"):
        mt.mt_distance({**s, "centres": {"turn": math.nan}}, {"turn": [2.0]})


def test_a_turn_of_the_check_that_fails_does_not_throw_the_answer_away():
    t = {"reading": [0, 0, 0, 0, 0, 0, 0, 2, 10, 10, 10, 10]}
    o = mt.mt_optimize(t, range(1, 9), range(9, 13))
    assert o["space"]["md_sq"][7] == pytest.approx(6.125, rel=REL) and o["compare"]["held_back"] is None and math.isnan(o["chance"])
    assert "could not be made" in " | ".join(o["notes"]) and "no item is left" in " | ".join(o["notes"])
    assert select_rows(o["table"], o["where_md"]).kept.tolist()[:7] == list(range(7)) and not o["compare"]["samples"]["md"]["missed_bad"].size
