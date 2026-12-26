# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Reconstructed points equal the scene, in units of the camera distance."""
import numpy as np
import pytest
import reconstruction as rc

K = np.array([[500.0, 0, 320], [0, 480, 200], [0, 0, 1]])


def rot(axis, deg):
    """Rodrigues formula, written out here."""
    a = np.asarray(axis, float) / np.linalg.norm(axis)
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    x = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + s * x + (1 - c) * x @ x


def view(X, R, t):
    q = (X @ R.T + t) @ K.T
    return q[:, :2] / q[:, 2:]


# cam 2 moves to the right / left / up / forward / backward: known by construction
MOVES = [(-1, 0, 0), (1, 0, 0), (0, 1, 0), (0.2, 0.1, -1), (0.2, 0.1, 1)]


def scene(move, seed=0):
    X = np.random.default_rng(seed).random((60, 3)) * [2, 1.5, 1.5] + [-1, -0.7, 4]
    t = 0.4 * np.asarray(move, float) / np.linalg.norm(move)
    return X, rot([1, 2, -1], 6.0), t


@pytest.mark.parametrize("move", MOVES)
def test_points_equal_the_scene(move):
    X, R, t = scene(move)
    r = rc.reconst3d_from_fundamental_matrix(view(X, np.eye(3), np.zeros(3)), view(X, R, t), K)
    assert np.abs(r["points_3d"] - X / np.linalg.norm(t)).max() < 1e-4
    assert np.abs(r["R"] - R).max() < 1e-6 and np.abs(r["t"] - t / np.linalg.norm(t)).max() < 1e-6
