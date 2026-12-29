"""Extrema at clipped wall corners. / 欠けた角に接する内接円の極値。"""
import numpy as np
import pytest

import fullseye as fs


def _sample_faces(outline, intervals):
    """Sample flats short of their vertices. / 頂点を外して平面を標本化する。"""
    return np.vstack([a + np.linspace(lo, hi, count)[:, None]*(b-a)
                      for a, b, (count, lo, hi) in zip(outline, np.roll(outline, -1, axis=0), intervals)])


def test_clipped_v_notch_cannot_certify_the_minimum():
    height, tip = 7.56, 3.84
    outline = np.array([[0, 0], [57, 0], [57, height], [41.1, height], [24.6, tip],
                        [15.8, height], [0, height]])
    samples = _sample_faces(outline, ((27, .26, .87), (4, .11, .88), (7, .20, .82),
                                      (8, .12, .73), (4, .25, .76), (7, .15, .72), (4, .18, .71)))
    # 頂点を直接測る場合は先端と平坦部で両極値を得る / Observed vertices resolve the tip and the flat plateau.
    exact = fs.section_wall_thickness([outline], noise_mm=0.)
    assert exact["min_mm"] == pytest.approx(tip)
    assert exact["max_mm"] == pytest.approx(height)
    sigma = .004
    rng = np.random.default_rng(19)
    theta = rng.uniform(-np.pi, np.pi)
    c, s = np.cos(theta), np.sin(theta)
    samples = samples @ [[c, s], [-s, c]] + rng.normal(0., sigma, samples.shape)
    with pytest.raises(ValueError, match="minimum.*unsupported corner"):
        fs.section_wall_thickness([samples], noise_mm=sigma)


def test_sparse_step_cannot_certify_the_maximum():
    height, low, mid = 5.95, 2.43, 3.45
    outline = np.array([[0, 0], [34.4, 0], [34.4, height], [25.6, height], [25.6, mid],
                        [13.6, mid], [13.6, low], [0, low]])
    samples = _sample_faces(outline, ((14, .19, .71), (2, .21, .86), (3, .20, .84), (2, .26, .74),
                                      (5, .15, .77), (2, .20, .74), (5, .22, .77), (2, .17, .76)))
    exact = fs.section_wall_thickness([outline], noise_mm=0.)
    assert exact["min_mm"] == pytest.approx(low)
    assert exact["max_mm"] == pytest.approx(height)
    with pytest.raises(ValueError, match="maximum.*unsupported corner"):
        fs.section_wall_thickness([samples], noise_mm=0.)
