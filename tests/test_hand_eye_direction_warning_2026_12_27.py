# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""hand_eye_calibration. Truth: a camera with a known mount X on a moving gripper looks at a fixed target; the
poses follow from the chain base <- gripper <- camera <- target."""
import warnings
import numpy as np
import pytest
import calib


def pose(v, t):
    a = np.linalg.norm(v)
    k = np.cross(np.eye(3), np.asarray(v) / a)
    P = np.eye(4)
    P[:3, :3] = (np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * k @ k).T
    P[:3, 3] = t
    return P


def setup(seed, noise_deg=0.0, spread=0.6, n=8):
    g = np.random.default_rng(seed)
    X, target = pose([.2, -.3, .5], [10, 20, 30]), pose([.1, .2, -1], [500, 100, 50])
    grip = [pose(g.normal(0, spread, 3), g.normal(0, 200, 3)) for _ in range(n)]
    shake = [pose(g.normal(0, np.radians(noise_deg) + 1e-12, 3), [0, 0, 0]) for _ in grip]
    cam_to_target = [np.linalg.inv(target) @ G @ X @ s for G, s in zip(grip, shake)]
    return X, grip, cam_to_target


def test_documented_direction_gives_the_mount_silently():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for seed in range(10):
            X, G, B = setup(seed)
            assert np.allclose(calib.hand_eye_calibration(G, B), X, atol=1e-6)
            calib.hand_eye_calibration(*setup(seed, noise_deg=1.0)[1:])      # 1 deg of noise is no reason to warn
    assert "camera to target" in calib.hand_eye_calibration.__doc__


def test_the_other_direction_is_reported():
    for seed in range(20):
        X, G, B = setup(seed)
        for solve in (calib.hand_eye_calibration, calib.calibrate_hand_eye):
            with pytest.warns(RuntimeWarning, match="invert poses_b"):
                solve(G, [np.linalg.inv(b) for b in B])
