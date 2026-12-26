"""Truth: the template is cut from the picture at a known place."""
import numpy as np
import color_pca as cp


def test_every_position_including_the_last_row_and_column():
    im = np.random.default_rng(5).random((12, 14))
    for r in range(12 - 5 + 1):
        for c in range(14 - 4 + 1):
            m = cp.exhaustive_match_mg(im, im[r:r + 5, c:c + 4])
            assert (m["row"], m["column"], m["score"]) == (r, c, 0.0)


def test_same_size_and_too_large():
    im = np.random.default_rng(6).random((10, 10))
    m = cp.exhaustive_match_mg(im, im, metric="ssd")
    assert (m["row"], m["column"], m["score"]) == (0, 0, 0.0)
    assert cp.exhaustive_match_mg(im[:4], im[:5]) is None    # halving rounds both to 2 rows
