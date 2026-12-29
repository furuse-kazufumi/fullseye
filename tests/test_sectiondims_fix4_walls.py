"""Extrema at clipped wall corners. / 欠けた角に接する内接円の極値。"""
import math

import numpy as np
import pytest

import fullseye as fs


def _sample_faces(outline, intervals):
    """Sample flats short of their vertices. / 頂点を外して平面を標本化する。"""
    return np.vstack([a + np.linspace(lo, hi, count)[:, None]*(b-a)
                      for a, b, (count, lo, hi) in zip(outline, np.roll(outline, -1, axis=0), intervals)])


def _sample_polygon(points, step):
    """Sample each polygon edge, retaining each vertex. / 各頂点を残して辺を標本化する。"""
    outline = np.asarray(points)
    return np.vstack([a + (b-a)*np.arange(n)[:, None]/n
                      for a, b in zip(outline, np.roll(outline, -1, axis=0))
                      for n in [max(1, math.ceil(np.linalg.norm(b-a)/step))]])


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


@pytest.mark.parametrize("declared", [False, True])
def test_noise_can_hide_the_flanks_of_a_small_sharp_burr(declared):
    t, sigma = 3.38, .026
    outer = [[0, 0], [14, 0], [14, 11.5], [7.045, 11.5], [7, 11.66], [6.955, 11.5], [0, 11.5]]
    inner = [[t, t], [14-t, t], [14-t, 11.5-t], [t, 11.5-t]]
    rng = np.random.default_rng(15)
    rings = [_sample_polygon(polygon, .48) for polygon in (outer, inner)]
    rings = [r+rng.normal(0., sigma, r.shape) for r in rings]
    result = fs.section_wall_thickness(rings, **({"noise_mm": sigma} if declared else {}))
    error = result["uncertainty"]
    # バリ両側の対向円は先端に向かって直径がゼロに近づく。
    # Disks touching both sides of the burr have diameter tending to zero at the tip.
    assert abs(result["min_mm"]) <= error["min_mm"]
    assert abs(result["max_mm"]-2*(2-math.sqrt(2))*t) <= error["max_mm"]


def test_coarse_island_covers_the_original_circle_with_estimated_noise():
    outer = _sample_polygon([[0, 0], [14, 0], [14, 12], [0, 12]], .61)
    hole = _sample_polygon([[2, 2], [12, 2], [12, 10], [2, 10]], .61)
    a = .17+(np.arange(9)+.21*np.sin(np.arange(9)))*(2*np.pi/9)
    radius = .78
    island = [7, 6]+radius*np.column_stack([np.cos(a), np.sin(a)])
    rng = np.random.default_rng(0)
    rings = [r+rng.normal(0., .002, r.shape) for r in (outer, hole, island)]
    result = fs.section_wall_thickness(rings)
    assert result["noise_source"] == "estimated"
    assert abs(result["min_mm"]-2*radius) <= result["uncertainty"]["min_mm"]
    assert abs(result["max_mm"]-4*(2-math.sqrt(2))) <= result["uncertainty"]["max_mm"]
