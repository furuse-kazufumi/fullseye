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
