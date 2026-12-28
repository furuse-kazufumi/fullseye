"""Good-part shape variation (R107 G): truth from drawn outlines and point sets."""
import math

import numpy as np
import pytest

from goodshape import (good_shape_calibrate, good_shape_drift, good_shape_inspect, good_shape_model,
                       good_shape_outline)

M = 120
T = np.linspace(0, 2 * math.pi, M, endpoint=False)


def outline(rng, noise=0.01, a=20.0, b=10.0):
    a = a + rng.normal(0, 0.05)
    b = b + rng.normal(0, 0.04)
    p = 6 + rng.normal(0, 0.3)
    c, s = np.cos(T), np.sin(T)
    S = np.column_stack([a * np.sign(c) * np.abs(c) ** (2 / p), b * np.sign(s) * np.abs(s) ** (2 / p)])
    S[:, 1] += rng.normal(0, 0.03) * (1 - (S[:, 0] / 20) ** 2)
    S += rng.normal(0, noise, S.shape)
    ang = rng.uniform(-math.pi, math.pi)
    R = np.array([[math.cos(ang), -math.sin(ang)], [math.sin(ang), math.cos(ang)]])
    return S @ R.T + rng.uniform(-50, 50, 2)


def notch(S, depth, at=30):
    S = S.copy()
    c = S.mean(0)
    for j in range(at - 2, at + 3):
        v = S[j] - c
        S[j] -= depth * v / np.linalg.norm(v) * math.exp(-0.5 * ((j - at) / 2.0) ** 2)
    return S


def scaled(S, e):
    c = S.mean(0)
    return c + (S - c) * (1 + e)


@pytest.fixture(scope="module")
def model():
    rng = np.random.default_rng(20)
    return good_shape_model(np.stack([outline(rng) for _ in range(25)]))


def test_components_and_false_alarms(model):
    assert 3 <= model["n_components"] <= 6
    rng = np.random.default_rng(1)
    dec = [good_shape_inspect(model, outline(rng))["verdict"] for _ in range(200)]
    assert dec.count("defect") <= 10                      # 1 % asked; a model, so some slack


def test_notch_is_local_and_found_where_it_is(model):
    rng = np.random.default_rng(2)
    S0 = outline(rng)
    r = good_shape_inspect(model, notch(S0, 0.3))
    assert r["verdict"] == "defect" and r["kind"] == "local"
    assert 30 in r["beyond"] and len(r["beyond"]) <= 7
    depth = np.linalg.norm(notch(S0, 0.3)[30] - S0[30])
    assert abs(-r["rest_across"][30] / depth - 1) < 0.15     # inward, and not pulled smaller by the fit
    ls = good_shape_inspect(model, notch(S0, 0.3), robust=False)
    assert -ls["rest_across"][30] < -r["rest_across"][30]


def test_size_only_is_told_apart(model):
    rng = np.random.default_rng(3)
    rs = [good_shape_inspect(model, scaled(outline(rng), -0.02)) for _ in range(10)]
    assert all(r["verdict"] == "defect" for r in rs)
    sizes = [r for r in rs if r["kind"] == "size"]
    assert len(sizes) >= 7                                # 275 of 300 in the notes' table
    assert all(abs(r["size_ratio"] - 0.98) < 0.008 for r in sizes)    # good variation that looks like size
    r2 = good_shape_inspect(model, notch(scaled(outline(rng), -0.02), 0.3))
    assert r2["kind"] == "local"


@pytest.mark.parametrize("size", [0.98, 0.995, 1.01, 1.03])
def test_size_of_a_nearly_round_part_is_told_as_size(size):
    """Nearly round: turning, one variation and the size look alike. 57 of 60 parts 1 % too large were called local."""
    rng = np.random.default_rng(31)
    u = 2 * math.pi * np.arange(M) / M
    n = np.column_stack([np.cos(u), np.sin(u)])
    lobes = np.array([0.07 * np.cos(2 * u + 1.0), 0.05 * np.cos(3 * u + 2.0), 0.04 * np.cos(5 * u)])

    def cam():
        S = (15 + 3 * np.cos(u) + 0.8 * np.cos(2 * u + 0.4) + rng.normal(size=3) @ lobes)[:, None] * n
        return S + rng.normal(0, 0.01, S.shape)

    m = good_shape_model(np.stack([cam() for _ in range(20)]))
    rs = [good_shape_inspect(m, cam() * size) for _ in range(12)]
    assert all(r["verdict"] == "defect" for r in rs) and sum(r["kind"] == "size" for r in rs) >= 10
    sizes = [r["size_ratio"] for r in rs if r["kind"] == "size"]
    assert len(sizes) >= 10 and max(abs(z - size) for z in sizes) < 0.002


def test_sliding_points_do_not_alarm(model):
    rng = np.random.default_rng(4)
    dec = []
    for _ in range(50):
        S = outline(rng)
        dec.append(good_shape_inspect(model, 0.5 * (S + np.roll(S, -1, axis=0)))["verdict"])
    assert dec.count("defect") <= 3


def test_unmeasured_points(model):
    rng = np.random.default_rng(5)
    S = notch(outline(rng), 0.3)
    S[60:80] = np.nan
    r = good_shape_inspect(model, S)
    assert np.all(np.isnan(r["rest_across"][60:80])) and r["kind"] == "local"
    assert "not measured" in " ".join(r["notes"])
    S = outline(rng)
    S[60:80] = np.nan
    r = good_shape_inspect(model, S)                       # nothing is known of a sixth of the part: that is not ok
    assert r["verdict"] == "unsure" and r["ok"] is False
    assert good_shape_inspect(model, S, max_unmeasured=0.2)["verdict"] == "ok"


def test_calibrate_reports_a_rate(model):
    rng = np.random.default_rng(6)
    m2 = good_shape_calibrate(model, np.stack([outline(rng) for _ in range(30)]))
    rep = m2["calibration"]
    assert rep["n"] == 30 and 0 <= rep["rate_95"][0] <= rep["rate"] <= rep["rate_95"][1] <= 1
    assert m2["calibrated_on"] == 30
    r = good_shape_inspect(m2, outline(rng))["false_alarm"]
    assert r["counted_on"] == 55 and not r["promised"]     # 99 are needed for 1 %
    assert good_shape_inspect(m2, outline(rng), false_alarm=0.05)["false_alarm"]["promised"]


def test_points_in_3d():
    rng = np.random.default_rng(7)
    g = np.stack(np.meshgrid(np.linspace(-10, 10, 8), np.linspace(-5, 5, 6)), -1).reshape(-1, 2)

    def part():
        z = rng.normal(0, 0.05) * (g[:, 0] / 10) ** 2 + rng.normal(0, 0.005, len(g))
        P = np.column_stack([g, z])
        a = rng.uniform(-0.5, 0.5)
        R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        return P @ R.T + rng.normal(0, 5, 3)

    m = good_shape_model(np.stack([part() for _ in range(15)]))
    assert m["dims"] == 3 and m["n_components"] >= 1
    assert "not promised" in " ".join(good_shape_inspect(m, part())["notes"])
    P = part()
    P[10, 2] += 0.2
    r = good_shape_inspect(m, P)
    assert r["verdict"] == "defect" and 10 in r["beyond"]


def test_refusals():
    rng = np.random.default_rng(8)
    few = np.stack([outline(rng) for _ in range(9)])
    with pytest.raises(ValueError):
        good_shape_model(few)
    with pytest.raises(ValueError):
        good_shape_model(np.zeros((12, 10, 4)))
    bad = np.stack([outline(rng) for _ in range(12)])
    bad[0, 0, 0] = np.nan
    with pytest.raises(ValueError):
        good_shape_model(bad)
    m = good_shape_model(np.stack([outline(rng) for _ in range(12)]))
    with pytest.raises(ValueError):
        good_shape_inspect(m, outline(rng)[:50])
    with pytest.raises(ValueError):
        good_shape_inspect(m, outline(rng), false_alarm=0.5)
    with pytest.raises(ValueError):
        good_shape_inspect({"mean": 1}, outline(rng))


def test_drift_finds_a_wider_batch_and_not_a_normal_one(model):
    """Second round: a batch whose good variation has doubled is called changed; a normal batch is not."""
    rng = np.random.default_rng(10)

    def wide(rng):
        return outline(rng, a=20.0 + rng.normal(0, 0.1), b=10.0 + rng.normal(0, 0.08))

    r = good_shape_drift(model, np.stack([wide(rng) for _ in range(20)]))
    assert r["changed"] and any("changed" in t for t in r["notes"])
    usual = [good_shape_drift(model, np.stack([outline(rng) for _ in range(20)])) for _ in range(8)]
    assert sum(r0["changed"] for r0 in usual) <= 2 and usual[0]["n"] == 20      # one model, so the 8 are not independent
    with pytest.raises(ValueError):
        good_shape_drift(model, np.stack([outline(rng) for _ in range(3)]))


# ---- 1.3.9, from the check of the first version: each of these failed before ------------------------------------------
U = 2 * math.pi * np.arange(M) / M


def bracket(rng, noise="gauss", extra=None, wide=1.0):
    """Own truth: an uneven lobed outline, three smooth variations across it, four kinds of noise of sd 0.01."""
    rad = 14 + 2.2 * np.cos(U) + 1.5 * np.cos(2 * U + 0.4) + 0.9 * np.cos(3 * U + 1.0)
    S = np.column_stack([rad * np.cos(U), rad * np.sin(U)])
    n = S / np.linalg.norm(S, axis=1, keepdims=True)
    a = wide * rng.normal(0, 1, 3) * np.array([0.07, 0.05, 0.035])
    S = S + (a @ np.array([np.cos(4 * U + 0.3), np.cos(3 * U + 2.0), np.cos(5 * U + 1.1)]))[:, None] * n
    if noise == "gauss":
        e = rng.normal(size=(M, 2))
    elif noise == "laplace":
        e = rng.laplace(size=(M, 2)) / math.sqrt(2)
    elif noise == "t3":
        e = rng.standard_t(3, (M, 2)) / math.sqrt(3)
    else:                                                  # neighbours alike
        k = np.exp(-0.5 * (np.minimum(np.arange(M), M - np.arange(M)) / 3.0) ** 2)
        e = np.real(np.fft.ifft(np.fft.fft(rng.normal(size=(M, 2)), axis=0) * np.fft.fft(k / np.linalg.norm(k))[:, None], axis=0))
    S = S + 0.01 * e
    if extra is not None:
        S = S + extra[:, None] * n
    t = rng.uniform(-3, 3)
    return S @ np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]]) + rng.uniform(-30, 30, 2)


def dent(depth, width=9, at=40):
    d = np.minimum((np.arange(M) - at) % M, (at - np.arange(M)) % M)
    return -depth * np.exp(-0.5 * (d / (width / 3.0)) ** 2)


@pytest.mark.parametrize("noise, most", [("laplace", 0.08), ("near", 0.08), ("t3", 0.12)])
def test_noise_that_is_not_gaussian_keeps_near_the_asked_rate(noise, most):
    """1 % asked, 20 good parts: the first version gave 12 % (Laplace), 32 % (neighbours alike), 39 % (t, 3 df)."""
    rate = []
    for seed in range(3):
        rng = np.random.default_rng([1, seed])
        m = good_shape_model(np.stack([bracket(rng, noise) for _ in range(20)]))
        rs = [good_shape_inspect(m, bracket(rng, noise)) for _ in range(80)]
        rate.append(np.mean([r["score"] > 1 for r in rs]))
        assert all(not r["false_alarm"]["promised"] and any("not promised" in t for t in r["notes"]) for r in rs)
    assert np.mean(rate) <= most


def test_fifty_parts_do_not_get_components_of_noise():
    for seed in range(3):
        rng = np.random.default_rng([2, seed])
        assert good_shape_model(np.stack([bracket(rng) for _ in range(50)]))["n_components"] <= 5   # it was up to 36


def test_a_promise_needs_counted_parts_and_is_kept():
    rng = np.random.default_rng(3)
    m = good_shape_model(np.stack([bracket(rng, "near") for _ in range(99)]))
    rs = [good_shape_inspect(m, bracket(rng, "near")) for _ in range(300)]
    fa = rs[0]["false_alarm"]
    assert fa["promised"] and fa["counted_on"] == 99 and abs(fa["one_set_95"] - (1 - 0.05 ** (1 / 99))) < 1e-9
    assert np.mean([r["score"] > 1 for r in rs]) <= 0.045     # 3 % for one set, and the error of 300 parts
    assert not good_shape_inspect(m, bracket(rng), false_alarm=0.005)["false_alarm"]["promised"]


def test_the_left_out_parts_are_judged_as_new_parts_are():
    """The counted limit is worth nothing if the fit of the left-out parts differs from that of new ones."""
    import goodshape
    rng = np.random.default_rng(4)
    x = np.stack([bracket(rng, "near") for _ in range(30)])
    m = good_shape_model(x, n_components=3, suspects="keep")
    for i in range(4):
        q = good_shape_model(np.delete(x, i, axis=0), n_components=3, suspects="keep")
        got = goodshape._part_score(q, x[i], 0.01)[1]
        assert got[0] == pytest.approx(m["loo_tops"][i, 0], rel=0.15)


@pytest.mark.parametrize("n_bad", [1, 2])
@pytest.mark.parametrize("depth", [0.1, 0.25])
def test_bad_parts_among_the_good_ones_do_not_make_the_same_defect_ok(n_bad, depth):
    rng = np.random.default_rng([5, n_bad])
    x = np.stack([bracket(rng, extra=dent(depth) if i < n_bad else None) for i in range(20)])
    m = good_shape_model(x)
    assert set(range(n_bad)) <= set(m["suspects"]) and any("set aside" in t for t in m["notes"])
    rs = [good_shape_inspect(m, bracket(rng, extra=dent(depth))) for _ in range(20)]
    assert all(not r["ok"] and r["verdict"] in ("unsure", "defect") for r in rs)
    assert sum(any("set-aside" in t for t in r["why"]) for r in rs) >= 10
    assert good_shape_inspect(m, bracket(rng, extra=np.cos(9 * U) * 0.05))["verdict"] != "ok"
    assert good_shape_model(x, suspects="keep")["suspects"] == []


def test_a_wide_shallow_dent_is_found():
    """1.5 times the noise at every one of 60 points: one point alone does not show it."""
    rng = np.random.default_rng(6)
    m = good_shape_model(np.stack([bracket(rng) for _ in range(30)]))
    got = [good_shape_inspect(m, bracket(rng, extra=0.03 * np.cos(9 * U))) for _ in range(20)]
    assert sum(r["verdict"] == "defect" for r in got) >= 18 and not any(r["ok"] for r in got)


def test_other_first_point_direction_or_mirror_is_never_ok_and_the_outline_puts_it_right():
    rng = np.random.default_rng(7)
    x = [bracket(rng) for _ in range(20)]
    first = good_shape_outline(x[0], n_points=M)
    m = good_shape_model([good_shape_outline(s, first) for s in x])
    raw = good_shape_model(np.stack(x))
    for turn in (lambda s: np.roll(s, 40, axis=0), lambda s: s[::-1]):
        rs = [good_shape_inspect(raw, turn(bracket(rng))) for _ in range(10)]
        assert not any(r["ok"] for r in rs) and any("good_shape_outline" in t for r in rs for t in r["why"])
        good = [good_shape_inspect(m, good_shape_outline(turn(bracket(rng)), m)) for _ in range(20)]
        assert sum(r["verdict"] == "defect" for r in good) <= 2
        mixed = np.stack([turn(s) if i % 2 else s for i, s in enumerate(x)])
        with pytest.raises(ValueError, match="good_shape_outline"):
            good_shape_model(mixed)
    over = [good_shape_inspect(raw, bracket(rng) * [1, -1]) for _ in range(10)]
    assert all(r["verdict"] == "defect" for r in over) and any(r["kind"] == "mirrored" for r in over)
    assert good_shape_inspect(m, good_shape_outline(bracket(rng) * [1, -1], m))["verdict"] == "defect"


def test_the_outline_keeps_the_place_and_depth_of_a_dent():
    rng = np.random.default_rng(8)
    x = [bracket(rng) for _ in range(20)]
    first = good_shape_outline(x[0], n_points=M)
    m = good_shape_model([good_shape_outline(s, first) for s in x])
    r = good_shape_inspect(m, good_shape_outline(np.roll(bracket(rng, extra=dent(0.4)), 17, axis=0), m))
    assert r["kind"] == "local" and abs(-np.min(r["rest_across"]) / 0.4 - 1) < 0.12
    assert abs(int(np.argmin(r["rest_across"])) - 40) <= 4 and np.max(np.abs(np.delete(r["rest_across"], range(25, 56)))) < 0.06


def test_the_outline_refuses_what_is_not_an_outline():
    with pytest.raises(ValueError, match="open"):
        good_shape_outline(np.column_stack([np.arange(50.0), np.sin(np.arange(50) / 9.0)]))
    with pytest.raises(ValueError, match="no contour"):
        good_shape_outline({"shape": (5, 5), "cs": []})
    with pytest.raises(ValueError):
        good_shape_outline(np.zeros((20, 2)))
    big = np.column_stack([9 * np.cos(U), 5 * np.sin(U)])
    big = np.vstack([big, big[:1]]) + 15
    a = good_shape_outline({"shape": (30, 30), "cs": [15 + (big - 15) / 9, big]}, n_points=60)
    assert a.shape == (60, 2) and np.ptp(a[:, 0]) > 17           # the largest one


def test_unsure_is_not_ok_for_the_judge_either():
    from fullseye.judge import judge
    rng = np.random.default_rng(9)
    m = good_shape_model(np.stack([bracket(rng) for _ in range(20)]))
    seen = set()
    for depth in (0.0, 0.02, 0.03, 0.035, 0.04, 0.3):
        for _ in range(6):
            r = good_shape_inspect(m, bracket(rng, extra=dent(depth, 3)))
            v = judge(r, {"ok": {"eq": True}})
            seen.add(r["verdict"])
            assert (v.status == "ok") == (r["verdict"] == "ok") and r["ok"] is (r["verdict"] == "ok")
            assert (r["score"] > 1) == (r["verdict"] == "defect") and bool(r["why"]) == (r["verdict"] != "ok")
    assert seen == {"ok", "unsure", "defect"}


def test_drift_looks_share_the_false_alarm():
    rng = np.random.default_rng(10)
    m = good_shape_model(np.stack([bracket(rng) for _ in range(20)]))
    b = np.stack([bracket(rng, wide=2.5) for _ in range(20)])
    one, many = good_shape_drift(m, b), good_shape_drift(m, b, looks=10 ** 15)
    assert one["changed"] and one["p"] == many["p"] and not many["changed"]
    assert any("adds up" in t for t in one["notes"])
    with pytest.raises(ValueError):
        good_shape_drift(m, b, looks=0)
