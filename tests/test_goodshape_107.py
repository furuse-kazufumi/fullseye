"""Good-part shape variation (R107 G): truth from drawn outlines and point sets."""
import math

import numpy as np
import pytest

from goodshape import good_shape_calibrate, good_shape_inspect, good_shape_model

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
    dec = [good_shape_inspect(model, outline(rng))["decision"] for _ in range(200)]
    assert dec.count("defect") <= 10                      # 1 % asked; a model, so some slack


def test_notch_is_local_and_found_where_it_is(model):
    rng = np.random.default_rng(2)
    S0 = outline(rng)
    r = good_shape_inspect(model, notch(S0, 0.3))
    assert r["decision"] == "defect" and r["kind"] == "local"
    assert 30 in r["beyond"] and len(r["beyond"]) <= 7
    depth = np.linalg.norm(notch(S0, 0.3)[30] - S0[30])
    assert abs(-r["rest_mm"][30] / depth - 1) < 0.15     # inward, and not pulled smaller by the fit
    ls = good_shape_inspect(model, notch(S0, 0.3), robust=False)
    assert -ls["rest_mm"][30] < -r["rest_mm"][30]


def test_size_only_is_told_apart(model):
    rng = np.random.default_rng(3)
    rs = [good_shape_inspect(model, scaled(outline(rng), -0.02)) for _ in range(10)]
    assert all(r["decision"] == "defect" for r in rs)
    sizes = [r for r in rs if r["kind"] == "size"]
    assert len(sizes) >= 7                                # 275 of 300 in the notes' table
    assert all(abs(r["size_ratio"] - 0.98) < 0.008 for r in sizes)    # good variation that looks like size
    r2 = good_shape_inspect(model, notch(scaled(outline(rng), -0.02), 0.3))
    assert r2["kind"] == "local"


def test_sliding_points_do_not_alarm(model):
    rng = np.random.default_rng(4)
    dec = []
    for _ in range(50):
        S = outline(rng)
        dec.append(good_shape_inspect(model, 0.5 * (S + np.roll(S, -1, axis=0)))["decision"])
    assert dec.count("defect") <= 3


def test_unmeasured_points(model):
    rng = np.random.default_rng(5)
    S = notch(outline(rng), 0.3)
    S[60:80] = np.nan
    r = good_shape_inspect(model, S)
    assert np.all(np.isnan(r["rest_mm"][60:80])) and r["kind"] == "local"
    assert any("not measured" in t for t in r["notes"])


def test_calibrate_reports_a_rate(model):
    rng = np.random.default_rng(6)
    m2, rep = good_shape_calibrate(model, np.stack([outline(rng) for _ in range(30)]))
    assert rep["n"] == 30 and 0 <= rep["rate_95"][0] <= rep["rate"] <= rep["rate_95"][1] <= 1
    assert m2["calibrated_on"] == 30 and m2["m_eff"] > 0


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
    assert any("rests on a model" in t for t in m["notes"])
    P = part()
    P[10, 2] += 0.2
    r = good_shape_inspect(m, P)
    assert r["decision"] == "defect" and 10 in r["beyond"]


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
    from goodshape import good_shape_drift
    rng = np.random.default_rng(10)

    def wide(rng):
        return outline(rng, a=20.0 + rng.normal(0, 0.1), b=10.0 + rng.normal(0, 0.08))

    r = good_shape_drift(model, np.stack([wide(rng) for _ in range(20)]))
    assert r["changed"] and any("changed" in t for t in r["notes"])
    r0 = good_shape_drift(model, np.stack([outline(rng) for _ in range(20)]))
    assert not r0["changed"] and r0["n"] == 20
    with pytest.raises(ValueError):
        good_shape_drift(model, np.stack([outline(rng) for _ in range(3)]))
