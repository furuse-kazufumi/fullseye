# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""object_learn / object_judge: other implementations, two distributions whose best limit is known, and samples that must not be believed."""
import math

import numpy as np
import pytest
from scipy import stats

import partlearn as pl
from cropweed import fisher_lda_fit
from selectcond import select_rows

REL = 2.3e-10


def _two(seed, ng, nb, shift=2.0):
    """Ten items, each pair correlated 0.5; bad parts are moved in x0 (up) and x1 (down). The best possible: 2.3 % / 2.3 %."""
    r = np.random.default_rng(seed)
    x = r.normal(size=(ng + nb, 10)) @ np.linalg.cholesky(0.5 * np.ones((10, 10)) + 0.5 * np.eye(10)).T
    x[ng:, 0] += shift
    x[ng:, 1] -= shift
    return x, (np.arange(ng + nb) >= ng).astype(np.int64)


def _table(x, names=None):
    return dict(zip(names or ["x%d" % j for j in range(x.shape[1])], x.T))


def _learn(x, y, **more):
    names = more.pop("names", None)
    return pl.object_learn(_table(x, names), np.flatnonzero(y == 0) + 1, np.flatnonzero(y == 1) + 1, **more)


# ------------------------------------------------------------------------------------------------ the fits themselves
def test_the_quadratic_score_is_the_ratio_of_two_normal_densities():
    x, y = _two(0, 90, 60)
    got = pl._normal_score(pl._normal_fit(x, y, 1.0, 0.0), x)
    want = [stats.multivariate_normal(x[y == k].mean(0), np.cov(x[y == k], rowvar=False)).logpdf(x) for k in (0, 1)]
    assert got == pytest.approx(want[1] - want[0], rel=1e-9, abs=1e-9)


def test_the_linear_score_has_the_direction_of_the_fisher_operator():
    x, y = _two(1, 90, 60)
    z = (x - x.mean(0)) / x.std(0)
    s = pl._normal_score(pl._normal_fit(z, y, 0.0, 0.0), z)
    m = fisher_lda_fit(x, y, ridge=1e-13)
    other = z @ np.asarray(m["w"])
    a, b = s - s.mean(), other - other.mean()
    assert abs(a @ b) / math.sqrt((a @ a) * (b @ b)) == pytest.approx(1.0, rel=1e-9)


def test_the_quadratic_score_against_scikit_learn():
    """scikit-learn 1.9 divides the covariances by n, this module by n - 1: with that taken into account they are the same."""
    qda = pytest.importorskip("sklearn.discriminant_analysis").QuadraticDiscriminantAnalysis
    x, y = _two(2, 90, 60)
    m = qda(priors=[0.5, 0.5], store_covariance=True).fit(x, y)
    n = [(y == k).sum() for k in (0, 1)]
    fit = pl._normal_fit(x, y, 1.0, 0.0)
    share = [float(np.median(m.covariance_[k] / fit[k][1])) for k in (0, 1)]
    assert min(abs(share[0] - 1), abs(share[0] - (n[0] - 1) / n[0])) < 1e-9
    fit = [(mean, c * f) for (mean, c), f in zip(fit, share)]
    assert m.decision_function(x) == pytest.approx(pl._normal_score(fit, x), rel=1e-9, abs=1e-9)


@pytest.mark.parametrize("share", [0.35, 0.07, 0.008])
def test_the_regression_reaches_the_one_optimum_from_every_start(share):
    x, y = _two(3, 80, 40)
    q, _ = pl._with_squares((x - x.mean(0)) / x.std(0))
    penalty = share * pl._first_penalty(q, y)
    ends = []
    for k in range(10):
        r = np.random.default_rng(k)
        c, info = pl._logistic_fit(q, y, penalty, None if k == 0 else r.normal(0, 3 * k / 9, q.shape[1] + 1))
        assert info["converged"] and info["residual"] < 1e-6
        ends.append(c)
    assert np.ptp(ends, axis=0).max() < 5e-3 and np.ptp([q @ c[1:] + c[0] for c in ends], axis=0).max() < 5e-3
    # the conditions of the optimum, written out again
    w = np.where(y == 1, 0.5 / 40, 0.5 / 80)
    g = q.T @ (w * (1 / (1 + np.exp(-(ends[0][0] + q @ ends[0][1:]))) - y))
    used = ends[0][1:] != 0
    assert 0 < used.sum() < q.shape[1]
    assert np.abs(g[used] + penalty * np.sign(ends[0][1:][used])).max() < 1e-6 and np.abs(g[~used]).max() < penalty + 1e-6


@pytest.mark.filterwarnings("ignore")                                      # the name of the argument changes with the version
def test_the_regression_against_scikit_learn():
    lm = pytest.importorskip("sklearn.linear_model")
    x, y = _two(4, 80, 40)
    q, _ = pl._with_squares((x - x.mean(0)) / x.std(0))
    penalty = 0.05 * pl._first_penalty(q, y)
    c, _ = pl._logistic_fit(q, y, penalty)
    other = lm.LogisticRegression(penalty="l1", C=1 / penalty, solver="saga", tol=1e-11, max_iter=200000).fit(q, y, sample_weight=pl._weights(y))
    assert np.abs(c[1:] - other.coef_[0]).max() < 1e-4 and abs(c[0] - other.intercept_[0]) < 1e-4


def test_no_item_is_used_from_the_first_penalty_on():
    x, y = _two(5, 40, 40)
    first = pl._first_penalty(x, y)
    assert not pl._logistic_fit(x, y, first * 1.0001)[0][1:].any()
    assert np.count_nonzero(pl._logistic_fit(x, y, first * 0.99)[0][1:]) == 1


def test_a_regression_that_does_not_converge_is_refused(monkeypatch):
    x, y = _two(6, 60, 30)
    monkeypatch.setattr(pl, "_STEPS", 0)
    with pytest.raises(ValueError, match="no setting could be computed|did not converge"):
        _learn(x, y, method="few")


# ------------------------------------------------------------------------------------------------ parts whose truth is known
@pytest.mark.parametrize("method, most", [("normal", 4.5), ("few", 7.0)])
def test_near_the_best_possible_and_the_held_back_errors_are_true(method, most):
    told, new = [], []
    for seed in range(4):
        x, y = _two(seed, 100, 60)
        m = _learn(x, y, method=method, miss_cost=100 / 60)
        fresh, kind = _two(100 + seed, 20000, 20000)
        v = pl.object_judge(m, _table(fresh))["verdict"]
        new.append(50 * (np.mean(v[kind == 0] != "good") + np.mean(v[kind == 1] == "good")))
        told.append(m["held_back"]["error"])
        assert set(m["order"]["item"][:2]) == {"x0", "x1"} and m["convergence"]["converged"]
    assert 2.2 < np.mean(new) < most                                       # below 2.3 would be better than possible
    assert abs(np.mean(told) - np.mean(new)) < 2.5


def test_no_error_among_few_samples_is_no_proof():
    r = np.random.default_rng(0)
    h = _learn(np.r_[r.normal(size=(40, 2)), r.normal(9, 1, (30, 2))], (np.arange(70) >= 40).astype(int))["held_back"]
    assert h["missed"] == 0 and h["missed_at_most"] == pytest.approx(100 * (1 - 0.05 ** (1 / 30)), rel=REL)
    x, y = _two(16, 100, 60, shift=1.0)
    h = _learn(x, y)["held_back"]
    assert h["dropped"] < h["dropped_at_most"] and h["missed"] < h["missed_at_most"] and h["width"] > 0


def test_labels_without_meaning_are_not_believed():
    r, auc = np.random.default_rng(0), []
    for _ in range(5):
        m = _learn(r.normal(size=(120, 12)), np.arange(120) % 2)
        auc.append(m["held_back"]["auc"])
        assert "not surely better than guessing" in " | ".join(m["notes"])
    assert 0.4 < np.mean(auc) < 0.6


def test_what_a_miss_costs_moves_the_limit():
    x, y = _two(7, 100, 60, shift=1.2)
    a, b = _learn(x, y, miss_cost=0.2)["held_back"], _learn(x, y, miss_cost=10)["held_back"]
    assert a["dropped"] < b["dropped"] and a["missed"] > b["missed"]


def test_the_limit_of_scores_of_either_sign_has_the_least_loss():
    r = np.random.default_rng(3)
    for cost in (0.5, 1.0, 4.0):
        g, b = r.normal(-1, 1, 40), r.normal(1, 1, 25)
        limit, loss = pl._least_loss(g, b, cost, positive=False)
        tries = np.r_[-9, np.sort(np.r_[g, b]) + 1e-9]
        assert loss == pytest.approx(min((g >= t).sum() + cost * (b < t).sum() for t in tries), rel=REL)
        assert (g >= limit).sum() + cost * (b < limit).sum() == pytest.approx(loss, rel=REL)


# ------------------------------------------------------------------------------------------------ unknown
@pytest.mark.parametrize("method", ["normal", "few"])
def test_a_missing_value_and_a_part_unlike_all_samples_are_unknown(method):
    x, y = _two(8, 100, 60)
    m = _learn(x, y, method=method)
    new = np.repeat(x[y == 0].mean(0)[None], 5, 0)
    new[1, 0] = np.nan
    new[2, 0] = np.inf
    new[3] += 60 * np.arange(10)
    new[4, 0] = 1e300
    t = pl.object_judge(m, _table(new))
    assert t["verdict"].tolist() == ["good"] + ["unknown"] * 4
    assert np.isnan(t["bad_score"][1:]).all() and np.isnan(t["reach"][1]) and t["reach"][3] > 1 > t["reach"][0]
    assert select_rows(t, "bad_score < 0").kept.tolist() == [0]


def test_an_item_that_is_not_in_use_may_be_missing():
    x, y = _two(9, 100, 60)
    x = np.c_[x[:, :2], np.random.default_rng(0).normal(size=160)]
    m = _learn(x, y, method="few", names=["a", "b", "noise"])
    unused = [n for n in ("a", "b", "noise") if n not in m["items"]]
    t = _table(x, ["a", "b", "noise"])
    want = pl.object_judge(m, t)["verdict"]
    assert m["items"][:2] == ["a", "b"] and "good" in want and "bad" in want
    assert len(unused) == 1
    for n in unused:
        assert np.array_equal(pl.object_judge(m, {k: v for k, v in t.items() if k != n})["verdict"], want)
    with pytest.raises(ValueError, match="no column 'a'"):
        pl.object_judge(m, {"b": x[:, 1], "noise": x[:, 2]})


def test_items_with_many_gaps_and_constant_ones_are_left_out_by_name():
    x, y = _two(10, 60, 40)
    x[::4, 5] = np.nan
    x[:, 6] = 3.0
    m = _learn(x, y)
    assert sorted(m["left_out"]) == ["x5", "x6"] and "25 of 100" in m["left_out"]["x5"] and "x5" not in m["items"]
    assert m["held_back"]["unknown_good"] < 5


# ------------------------------------------------------------------------------------------------ pictures of different days
def test_good_parts_that_changed_with_time_are_told():
    x, y = _two(11, 100, 60)
    names = ["area", "length"] + ["x%d" % j for j in range(2, 9)] + ["mean_gray"]
    x[:, 9] += np.where(np.arange(160) >= 50, 6.0, 0.0)                   # the lamp was changed after 50 good parts, all bad ones came later
    m = _learn(x, y, names=names)
    assert m["series"]["differ"] and m["series"]["auc"] > 0.95
    assert "may have learned that instead of the fault" in " | ".join(m["notes"])
    assert m["without_tone"]["error"] >= 0 and "x9" not in m["items"]
    mixed = np.random.default_rng(0).permutation(160)                      # the times say that both lamps were used in turn
    assert not _learn(x, y, names=names, taken=mixed)["series"]["differ"]


def test_good_parts_that_did_not_change_are_seldom_accused():
    said = 0
    for seed in range(30):
        x, y = _two(200 + seed, 60, 12)
        z = pl._series(x, y, ["x%d" % j for j in range(10)], dict.fromkeys(["x%d" % j for j in range(10)], 0.0), 0.05, "t", np.arange(72))
        said += z["differ"]
    assert said <= 2


def test_the_items_that_depend_on_the_light_can_be_named():
    x, y = _two(12, 60, 40)
    m = _learn(x, y, tone=["x0"])
    assert m["without_tone"]["error"] > m["held_back"]["error"] + 5        # the item that matters most is gone
    assert _learn(x, y)["without_tone"] is None
    with pytest.raises(ValueError, match="tone names 'nothing'"):
        _learn(x, y, tone="nothing")


# ------------------------------------------------------------------------------------------------ same answer, refusals
@pytest.mark.parametrize("method", ["normal", "few"])
def test_units_do_not_matter_and_the_answer_is_repeatable(method):
    x, y = _two(13, 60, 40)
    a, b, c = _learn(x, y, method=method), _learn(x, y, method=method), _learn(x * 10.0 ** np.arange(-4, 6), y, method=method)
    assert a["held_back"]["error"] == b["held_back"]["error"] and np.array_equal(a["model"]["limit"], b["model"]["limit"])
    assert c["held_back"]["error"] == pytest.approx(a["held_back"]["error"], rel=REL) and c["items"] == a["items"]


def test_an_angle_that_passes_its_end_is_one_heap():
    r = np.random.default_rng(1)
    angle = np.r_[r.normal(0, 3, 60), r.normal(25, 3, 30)] % 180
    m = pl.object_learn({"turn": angle, "x": r.normal(size=90)}, range(1, 61), range(61, 91), periods={"turn": 180})
    assert m["held_back"]["error"] < 3
    assert pl.object_judge(m, {"turn": [179.0, 1.0, 25.0], "x": [0.0, 0.0, 0.0]})["verdict"].tolist() == ["good", "good", "bad"]


def test_what_is_refused():
    x, y = _two(14, 30, 20)
    for more, text in (({"method": "best"}, "method must be"), ({"folds": 1}, "folds must be"), ({"repeats": 0}, "repeats must be"),
                       ({"miss_cost": 0}, "miss_cost"), ({"most_items": 5}, "10 items are more than 5"), ({"taken": [1, 2]}, "taken needs one"),
                       ({"taken": "when"}, "no column 'when'")):
        with pytest.raises(ValueError, match=text):
            _learn(x, y, **more)
    with pytest.raises(ValueError, match="at least 10 good and 10 bad"):
        pl.object_learn(_table(x), range(1, 31), range(31, 36))
    with pytest.raises(ValueError, match="no item is left"):
        pl.object_learn({"a": np.ones(50)}, range(1, 31), range(31, 51))


def test_a_damaged_model_is_refused():
    x, y = _two(15, 30, 20)
    m = _learn(x, y)["model"]
    t = _table(x)
    for bad in ({}, None, {**m, "kind": "mt_space"}, {k: v for k, v in m.items() if k != "limit"}, {**m, "std": m["std"][:3]}, {**m, "std": 0 * m["std"]},
                {**m, "used": np.array([99])}):
        with pytest.raises(ValueError, match="object_judge"):
            pl.object_judge(bad, t)


# ------------------------------------------------------------------------------------------------ the holes found in the Mahalanobis-Taguchi review
def test_wrong_samples_of_either_kind_are_named():
    x, y = _two(20, 60, 40)
    x[3] = [0, 0, 6, -6, 0, 0, 0, 0, 0, 0]
    x[70] = [0, 0, 0, 0, 0, 0, 7, -7, 0, 0]
    m = _learn(x, y)
    assert 4 in m["suspects"]["good"]["label"] and 71 in m["suspects"]["bad"]["label"]
    said = " | ".join(m["notes"])
    assert "good samples lie far from the others" in said and "bad samples lie far from the other bad ones" in said


def test_an_item_the_model_does_not_use_still_makes_a_part_unknown():
    x, y = _two(9, 100, 60)
    x = np.c_[x[:, :2], np.random.default_rng(0).normal(size=160), np.ones(160)]
    names = ["a", "b", "noise", "thick"]
    m = _learn(x, y, method="few", names=names)
    assert "noise" not in m["items"] and "thick" in m["left_out"]
    middle = x[y == 0].mean(0)
    new = np.repeat(middle[None], 3, 0)
    new[1, 2] = 14.0
    new[2, 3] = 0.5
    t = pl.object_judge(m, _table(new, names))
    assert t["verdict"].tolist() == ["good", "unknown", "unknown"] and t["why"][0] == ""
    assert t["why"][1].startswith("noise is far") and t["why"][2].startswith("thick is far")
    assert "does not use noise" in " | ".join(m["notes"])


def test_units_and_pandas():
    x, y = _two(21, 40, 30)
    t = _table(x)
    g, b = range(1, 41), range(41, 71)
    m = pl.object_learn({**t, "units": {"x0": "mm"}}, g, b)
    with pytest.raises(ValueError, match="x0 in mm, now in px"):
        pl.object_judge(m, {**t, "units": {"x0": "px"}})
    want = pl.object_judge(m, t)["verdict"].tolist()
    pd = pytest.importorskip("pandas")
    assert pl.object_judge(pl.object_learn(pd.DataFrame(t), g, b), pd.DataFrame(t))["verdict"].tolist() == want


# ------------------------------------------------------------------------------------------------ review 1 of object_learn
def test_a_shift_of_the_whole_table_is_told_and_no_shift_is_not():
    x, y = _two(30, 100, 60)
    m = _learn(x, y)
    fresh = _two(31, 40, 4)[0]
    assert "shifted as a whole" in " | ".join(pl.object_judge(m, _table(fresh - 1.0))["notes"])
    said = ["shifted as a whole" in " | ".join(pl.object_judge(m, _table(_two(300 + k, 40, 4)[0])).get("notes", ())) for k in range(40)]
    assert sum(said) <= 2


def test_pictures_of_the_same_part_are_held_back_together():
    r = np.random.default_rng(0)
    which = np.repeat(np.arange(40), 6)
    x = r.normal(size=(40, 6))[which] + 0.05 * r.normal(size=(240, 6))
    y = (which >= 20).astype(np.int64)                                     # good and bad without any meaning
    a, b = _learn(x, y, repeats=1), _learn(x, y, repeats=1, part=which)
    assert b["held_back"]["error"] >= 40 > a["held_back"]["error"] + 5
    assert "part=..." in " | ".join(a["notes"]) and "part=..." not in " | ".join(b["notes"])
    said = [pl._alike(_two(400 + k, 60, 1)[0]) for k in range(20)]
    assert sum(said) <= 1
    with pytest.raises(ValueError, match="different good and"):
        _learn(x, y, part=which // 10)


def test_a_part_off_to_the_other_side_is_mostly_not_good():
    x, y = _two(32, 100, 60)
    m = _learn(x, y)
    fresh = _two(33, 4000, 1)[0][:4000]
    away = fresh.copy()
    away[:, 0] -= 4 / math.sqrt(2)
    away[:, 1] += 4 / math.sqrt(2)
    assert np.mean(pl.object_judge(m, _table(away))["verdict"] == "good") <= 0.4
    assert np.mean(pl.object_judge(m, _table(fresh))["verdict"] == "unknown") <= 0.05


def test_the_day_and_the_light_are_told():
    x, y = _two(34, 60, 40)
    names = ["mean_gray", "deviation_gray"] + ["x%d" % j for j in range(8)]
    said = " | ".join(_learn(x, y, names=names, taken=np.arange(100))["notes"])
    assert "all bad samples were taken after all good ones" in said and "lives on the light" in said
    said = " | ".join(_learn(x, y, taken=np.random.default_rng(0).permutation(100))["notes"])
    assert "all bad samples were taken" not in said and "lives on the light" not in said


# ------------------------------------------------------------------------------------------------ review 2 of object_learn
@pytest.mark.parametrize("what", ["part", "taken"])
@pytest.mark.parametrize("by_name", [True, False])
def test_the_column_that_says_which_or_when_is_no_item(what, by_name):
    x, y = np.random.default_rng(0).normal(size=(120, 4)), (np.arange(120) >= 60).astype(np.int64)
    number = np.arange(120) // (3 if what == "part" else 1)                # good ones first: the number alone tells good from bad
    t = {**_table(x), "nr": number, "copy": number * 2.0 + 5}
    g, b = range(1, 61), range(61, 121)
    kw = {what: "nr" if by_name else number}
    m = pl.object_learn({k: v for k, v in t.items() if k != "copy"}, g, b, **kw)
    said = " | ".join(m["notes"])
    assert "nr" not in m["order"]["item"] and "nr says w" in said and "value for value" not in said
    assert m["held_back"]["error"] >= 40
    assert "copy goes along with %s, value for value" % what in " | ".join(pl.object_learn(t, g, b, **kw)["notes"])
    with pytest.raises(ValueError, match="no item left besides"):
        pl.object_learn(t, g, b, items=["nr"], **{what: "nr"})


def test_what_was_not_looked_at_is_said():
    x, y = _two(40, 60, 40)
    said = " | ".join(_learn(x, y)["notes"])
    assert "as if each row were a part of its own" in said and "different days was not looked at" in said
    number = np.random.default_rng(0).permutation(100)
    a = _learn(x, y, part=number, taken=number)
    said = " | ".join(a["notes"])
    assert "as if each row were a part of its own" not in said and "different days was not looked at" not in said
    named = _learn(x, y, part=["P%03d" % k for k in number], taken=[str(np.datetime64("2026-01-01") + int(k)) for k in number])
    assert named["held_back"]["error"] == a["held_back"]["error"] and named["series"]["auc"] == a["series"]["auc"]
    few = " | ".join(pl.object_judge(a, _table(x[:5]))["notes"])
    many = " | ".join(pl.object_judge(a, _table(x[:60]))["notes"])
    assert "are too few (10 are needed)" in few and "would not be told" in many
    assert "only this table says the units of x0" in " | ".join(pl.object_judge(a, {**_table(x), "units": {"x0": "mm"}})["notes"])


def test_5_standard_deviations_in_an_unused_item_are_mostly_unknown():
    r, passed, lost = np.random.default_rng(1), [], []
    for seed in range(5):
        x, y = _two(seed, 100, 60)
        x = np.c_[x[:, :2], r.normal(size=160)]
        m = _learn(x, y, method="few", names=["a", "b", "noise"], repeats=1)
        if "noise" in m["items"]:
            continue
        new = np.c_[_two(700 + seed, 2000, 1)[0][:2000, :2], r.normal(size=2000)]
        lost.append(np.mean(pl.object_judge(m, _table(new, ["a", "b", "noise"]))["verdict"] == "unknown"))
        new[:, 2] += 5
        passed.append(np.mean(pl.object_judge(m, _table(new, ["a", "b", "noise"]))["verdict"] == "good"))
    assert len(passed) >= 3 and np.mean(passed) < 0.3 and np.mean(lost) < 0.05


def test_a_number_forgotten_among_the_items_is_told():
    x, y = _two(41, 60, 40)
    m = pl.object_learn({**_table(x), "nr": np.arange(100) // 2}, range(1, 61), range(61, 101))
    assert "nr only grows or only falls from row to row" in " | ".join(m["notes"])
    assert "only grows or only falls" not in " | ".join(_learn(x, y)["notes"])
