"""回帰: 返した形状の内点 / Regression: consensus of the returned primitive."""

import numpy as np
import pytest

import ransac_fit


@pytest.mark.parametrize("kind", ["plane", "sphere", "line"])
@pytest.mark.parametrize("seed", [271, 772])
def test_ransac_labels_follow_the_returned_fit(kind, seed):
    rng = np.random.default_rng(seed)
    mismatches = 0
    stats_mismatches = 0
    thresh = 0.19
    for trial in range(12):
        points = rng.normal(size=(54, 3))
        if kind == "plane":
            points[:, 2] *= 0.17
            model, mask, info = ransac_fit.ransac_plane(points, thresh, iters=64, seed=trial)
            distance = np.abs((points - model["point"]) @ model["normal"])
        elif kind == "sphere":
            points /= np.linalg.norm(points, axis=1, keepdims=True)
            points *= rng.normal(4, 0.22, len(points))[:, None]
            model, mask, info = ransac_fit.ransac_sphere(points, thresh, iters=64, seed=trial)
            distance = np.abs(np.linalg.norm(points - model["center"], axis=1) - model["radius"])
        else:
            points[:, 1:] *= 0.17
            model, mask, info = ransac_fit.ransac_line(points, thresh, iters=64, seed=trial)
            distance = np.linalg.norm(np.cross(points - model["point"], model["direction"]), axis=1)
        expected = distance < thresh
        mismatches += np.count_nonzero(mask != expected)
        count = int(expected.sum())
        stats_mismatches += (info["n_inliers"], info["inlier_ratio"]) != (count, count / len(points))
    print(kind, seed, mismatches, stats_mismatches)
    assert mismatches == 0
    assert stats_mismatches == 0


@pytest.mark.parametrize("datum,step", [(2.0**40, (35, 18)), (-2.0**46, (-21, -16))])
def test_minimal_refit_reports_its_actual_support(datum, step):
    ulp = abs(float(np.spacing(datum)))
    points = datum + ulp * np.array([[0, 0, 0], [*step, 0]])
    threshold = ulp / 32
    model, mask, info = ransac_fit.ransac_line(points, threshold, iters=8)
    distance = np.linalg.norm(np.cross(points - model["point"], model["direction"]), axis=1)
    expected = distance < threshold
    np.testing.assert_array_equal(mask, expected)
    assert info["n_inliers"] == np.count_nonzero(expected)
    assert info["inlier_ratio"] == np.mean(expected)
    assert info["degenerate"] == (np.count_nonzero(expected) < 2)
