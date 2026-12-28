"""Good-shape model at its limits: no variation, sharp corners, missing points, rare variation, far origins, units, JSON."""
from itertools import product

import numpy as np
import pytest

from goodshape import (good_shape_calibrate, good_shape_drift, good_shape_inspect, good_shape_model,
                       good_shape_outline)

BOX = np.array(list(product((-8, 8), (-4, 4), (-2, 2))), dtype=float)


def polygon(corners, step=1.0):
    """Points every *step* along a closed polygon, corners included."""
    v = np.asarray(corners, dtype=float)
    out = []
    for a, b in zip(v, np.roll(v, -1, axis=0)):
        n = int(round(np.linalg.norm(b - a) / step))
        out.append(a + (b - a) * np.arange(n)[:, None] / n)
    return np.concatenate(out)


ELL = polygon([[-8, -4], [12, -4], [12, 0], [0, 0], [0, 8], [-8, 8]])
SQUARE = polygon([[0, 0], [10, 0], [10, 10], [0, 10]])


# ---- good parts without any variation ---------------------------------------------------------------------------------
@pytest.mark.parametrize("prior_df", [0, 5])
@pytest.mark.parametrize("robust", [False, True])
def test_identical_good_parts_let_no_moved_point_pass(prior_df, robust):
    for shape, i, move in ((BOX, 7, (0, 0, 1.5)), (ELL, 3, (0, -0.01))):
        m = good_shape_model(np.repeat(shape[None], 10, axis=0), n_components=0, prior_df=prior_df, suspects="keep")
        bad = shape.copy()
        bad[i] += move
        r = good_shape_inspect(m, bad, false_alarm=0.1, robust=robust)
        assert r["verdict"] == "defect" and r["score"] > 1 and r["why"]
        assert not r["false_alarm"]["promised"] and "the same to the last digits" in " ".join(r["notes"])
        same = good_shape_inspect(m, shape, false_alarm=0.1, robust=robust)
        assert same["ok"] and np.all(np.isfinite(same["q"]))


def test_numbers_too_large_to_square_are_refused():
    rng = np.random.default_rng(0)
    good = BOX + rng.normal(0, 0.01, (12, 8, 3))
    m = good_shape_model(good, n_components=1, suspects="keep")
    bad = BOX.copy()
    bad[0, 0] = 1e160
    with pytest.raises(ValueError, match="1e100"):
        good_shape_inspect(m, bad)
    with pytest.raises(ValueError, match="1e100"):
        good_shape_model(good * 1e160)


# ---- sharp corners ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("shape, corner", [(ELL, (0, 0)), (ELL, (12, -4)), (SQUARE, (10, 10)), (SQUARE, (0, 0))])
def test_a_corner_moved_along_its_diagonal_is_seen(shape, corner):
    rng = np.random.default_rng(1390)
    m = good_shape_model(shape + rng.normal(0, 0.004, (20, *shape.shape)))
    i = int(np.flatnonzero(np.all(shape == corner, axis=1))[0])
    along = shape[(i + 1) % len(shape)] - shape[i - 1]
    for move in (0.75 * along, -0.75 * along, 0.1 * along):
        bad = shape.copy()
        bad[i] += move
        r = good_shape_inspect(m, bad)
        assert r["verdict"] == "defect" and i in r["beyond"], move
    slid = shape.copy()                                        # between corners a point may slide: it is still on the outline
    slid[3] += 0.4 * (shape[4] - shape[3])
    r = good_shape_inspect(m, slid)
    assert r["ok"] and "slid along" in " ".join(r["notes"])


def test_visible_depth_says_where_less_is_seen():
    rng = np.random.default_rng(5)
    good = SQUARE + rng.normal(0, 0.004, (20, 40, 2))
    good[:, 15, 0] += rng.normal(0, 0.08, 20)                  # one place varies 20 times as much
    m = good_shape_model(good, n_components=0, suspects="keep")
    r = good_shape_inspect(m, SQUARE)
    d = r["visible_depth"]
    assert d.shape == (40,) and int(np.argmax(d)) == 15 and d[15] > 5 * np.median(d)
    assert "visible_depth" in " ".join(r["notes"])
    for i, normal in ((5, (0, -1)), (15, (1, 0)), (25, (0, 1))):
        for share, want in ((0.7, False), (1.5, True)):
            bad = SQUARE.copy()
            bad[i] += share * d[i] * np.array(normal)
            assert (i in good_shape_inspect(m, bad)["beyond"]) == want


# ---- points that were not measured --------------------------------------------------------------------------------------
@pytest.mark.parametrize("seed, swap", [(89139, False), (7, True)])
def test_good_parts_half_hidden_are_no_defects_and_nothing_is_promised(seed, swap):
    rng = np.random.default_rng(seed)
    base = np.concatenate([BOX * [0.6, 1, 1], BOX * [0.4, 0.5, 0.5]])
    seen, hidden = np.arange(16) < 8, np.arange(16) >= 8
    seen, hidden = (hidden, seen) if swap else (seen, hidden)

    def good(n):
        a, b = rng.uniform(-1, 1, (2, n))
        return base + (0.003 * a[:, None, None] * seen[:, None] + 0.15 * b[:, None, None] * hidden[:, None]) * base

    n_def = 0
    for _ in range(4):
        m = good_shape_model(good(24), n_components=1, suspects="keep")
        for s in good(20):
            s[hidden] = np.nan
            r = good_shape_inspect(m, s, max_unmeasured=0.5, false_alarm=0.05)
            n_def += r["verdict"] == "defect"
            assert not r["false_alarm"]["promised"] and "points missing" in " ".join(r["notes"])
    assert n_def <= 8                                          # 5 % of 80 asked


# ---- saved and loaded ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("shape, k", [(ELL, 2), (BOX, 0)])
def test_a_model_from_json_judges_the_same(tmp_path, shape, k):
    import fullseye
    rng = np.random.default_rng(6)
    good = shape * (1 + rng.normal(0, 0.01, (20, 1, 1))) + rng.normal(0, 0.01, (20, *shape.shape))
    good[4, 0] += 0.5                                          # set aside, so with_suspects is saved too
    m = good_shape_model(good, n_components=k)
    path = str(tmp_path / "m.json")
    fullseye.save_json(m, "table", path)
    back = fullseye.load_json(path)
    back = back[0] if isinstance(back, tuple) else back
    bad = shape.copy()
    bad[2] += 0.3
    for s in (shape, bad, good[4]):
        a, b = good_shape_inspect(m, s), good_shape_inspect(back, s)
        assert a["verdict"] == b["verdict"] and a["score"] == pytest.approx(b["score"], rel=1e-9)
    assert good_shape_calibrate(back, good[5:12])["calibration"] == good_shape_calibrate(m, good[5:12])["calibration"]
    assert good_shape_drift(back, good[5:12])["p"] == pytest.approx(good_shape_drift(m, good[5:12])["p"], rel=1e-9)
    if shape is ELL:
        assert good_shape_outline(shape, back) == pytest.approx(good_shape_outline(shape, m), rel=1e-9)
    with pytest.raises(ValueError, match="damaged"):
        good_shape_inspect(dict(back, limits=[{}]), shape)


# ---- calibration counts defects, three points are enough ------------------------------------------------------------------
@pytest.mark.parametrize("i, push", [(4, 0.5), (11, 0.3)])
def test_calibration_counts_only_defects_as_false_alarms(i, push):
    rng = np.random.default_rng(i)
    good = ELL + rng.normal(0, 0.01, (20, *ELL.shape))
    odd = ELL.copy()
    odd[3, 1] -= push
    good[i] = odd
    m = good_shape_model(good)
    assert m["suspects"] == [i]
    c = good_shape_calibrate(m, odd + rng.normal(0, 0.003, (5, *ELL.shape)))["calibration"]
    assert (c["false_alarms"], c["unsure"], c["over_limit"], c["rate"]) == (0, 5, 5, 0.0)


@pytest.mark.parametrize("d", [2, 3])
def test_three_points_can_be_learnt_and_inspected(d):
    rng = np.random.default_rng(d)
    tri = np.array([[0, 0, 0], [10, 0, 0], [0, 6, 0]], dtype=float)[:, :d]
    m = good_shape_model(tri + rng.normal(0, 0.01, (20, 3, d)), closed=False)
    assert good_shape_inspect(m, tri)["ok"]
    bad = tri.copy()
    bad[1, 0] += 1
    assert good_shape_inspect(m, bad)["verdict"] == "defect"
    bad[1] = np.nan
    with pytest.raises(ValueError, match="measured points"):
        good_shape_inspect(m, bad)
