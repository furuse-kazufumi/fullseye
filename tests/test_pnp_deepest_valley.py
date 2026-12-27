# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""平らな物の PnP: 残差のいちばん低い谷を返す(前は、浅い谷や裏返しの谷で止まる事があった)。"""
import numpy as np
import pytest
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

import camera
import pnp3d

K = np.array([[1800.0, 0, 640], [0, 1800, 480], [0, 0, 1]])
SOLVERS = [camera.solve_pnp, pnp3d.pnp_pose]


def _view(P, R, t, sd, rng):
    h = (P @ R.T + t) @ K.T
    return h[:, :2] / h[:, 2:] + rng.normal(0, sd, (len(P), 2))


def _lowest(P, q, t, rng, n=30):
    """散らした始めの向きから scipy で詰めた、いちばん低い rms。"""
    def miss(x):
        h = (P @ Rotation.from_rotvec(x[:3]).as_matrix().T + x[3:] * t[2]) @ K.T
        return (h[:, :2] / h[:, 2:] - q).ravel()

    best = np.inf
    for _ in range(n):
        fit = least_squares(miss, np.r_[Rotation.random(random_state=rng).as_rotvec(), t / t[2]], method="lm")
        T = Rotation.from_rotvec(fit.x[:3]).as_matrix()
        if np.all((P @ T.T + fit.x[3:] * t[2])[:, 2] > 0):
            best = min(best, np.sqrt(2 * fit.cost / len(P)))
    return best


@pytest.mark.parametrize("solve", SOLVERS)
def test_the_lowest_valley_is_returned(solve):
    failed = 0
    for seed in range(40):
        rng = np.random.default_rng(seed)
        P = np.c_[rng.uniform(-30, 30, (6, 2)), np.zeros(6)]
        t = np.array([20, 10, rng.uniform(600, 2000)])
        q = _view(P, Rotation.from_euler("xyz", [160, 0, rng.uniform(0, 360)], degrees=True).as_matrix(), t, 0.2, rng)
        failed += solve(P, q, K)[2] > _lowest(P, q, t, rng, 12) * (1 + 1e-4)
    assert failed == 0


@pytest.mark.parametrize("solve", SOLVERS)
def test_solid_models_and_exact_pictures_are_untouched(solve, monkeypatch):
    rng = np.random.default_rng(0)
    solid = rng.uniform(-30, 30, (12, 3))
    flat = np.c_[rng.uniform(-30, 30, (9, 2)), np.zeros(9)]
    R, t = Rotation.from_euler("xyz", [160, 10, 30], degrees=True).as_matrix(), np.array([5.0, 5, 800])
    cases = [(solid, _view(solid, R, t, 0.2, rng)), (flat, _view(flat, R, t, 0.0, rng))]
    now = [solve(P, q, K) for P, q in cases]
    monkeypatch.setattr(camera, "_pnp_deepest", lambda X, R, t, cost, refine: (R, t, cost))
    for (P, q), a in zip(cases, now):
        b = solve(P, q, K)
        assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])
