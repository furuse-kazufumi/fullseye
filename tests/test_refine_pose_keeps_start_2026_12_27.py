# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The refined pose maps the MODEL (not the pre-moved model) on the scene."""
import numpy as np
import matching3d as M

P = np.random.default_rng(0).random((300, 3)) * [4, 2, 1]
c, s = np.cos(np.radians(50)), np.sin(np.radians(50))
R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
T = np.array([5.0, -3.0, 2.0])
Q = P @ R.T + T


def error(r):
    return np.abs(P @ r["R"].T + r["t"] - Q).max()


def test_exact_start():
    assert error(M.refine_surface_model_pose(P, Q, R, T)) < 1e-9


def test_start_slightly_off():
    d = np.radians(2)
    off = np.array([[np.cos(d), -np.sin(d), 0], [np.sin(d), np.cos(d), 0], [0, 0, 1]])
    assert error(M.refine_surface_model_pose(P, Q, off @ R, T + 0.02)) < 1e-6


def test_start_with_shift_only():
    r = M.refine_surface_model_pose(P, P + T, None, T)
    assert np.abs(r["R"] - np.eye(3)).max() < 1e-9 and np.abs(r["t"] - T).max() < 1e-9


def test_without_start_nothing_changes():
    from registration import icp
    A, t, *_ = icp(P, P + 0.03)
    r = M.refine_surface_model_pose(P, P + 0.03)
    assert np.array_equal(r["R"], A) and np.array_equal(r["t"], t)


# A shift given without a turn must be used: from the identity ICP ends in another minimum.
def test_shift_alone_is_used():
    x, y = np.meshgrid(np.arange(12.0), np.arange(4.0))
    P = np.column_stack([x.ravel(), y.ravel(), 0.1 * x.ravel() * y.ravel() % 0.3])
    T = np.array([5.0, 0.0, 0.0])                               # five grid steps along the plate
    r = M.refine_surface_model_pose(P, P + T, None, T)
    assert np.abs(P @ r["R"].T + r["t"] - (P + T)).max() < 1e-9
