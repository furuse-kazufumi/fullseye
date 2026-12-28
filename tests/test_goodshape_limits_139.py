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
