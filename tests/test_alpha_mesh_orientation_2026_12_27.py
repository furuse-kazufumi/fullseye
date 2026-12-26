# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""alpha_shape_mesh returns one winding: outward."""
import numpy as np
import recon3d


def solid_box():
    g = np.stack(np.meshgrid(*(np.arange(n) * 0.5 for n in (5, 7, 11)), indexing="ij"), -1).reshape(-1, 3)
    return g + np.random.default_rng(0).normal(size=g.shape) * 1e-6


def volume(V, F):                                           # divergence theorem
    return np.einsum("ij,ij->i", V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]])).sum() / 6


def test_box_2x3x5():
    V, F = recon3d.alpha_shape_mesh(solid_box() + [100, 0, -50], 1 / 0.6)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    pairs = set(map(tuple, e.tolist()))
    assert len(pairs) == len(e) and all((b, a) in pairs for a, b in pairs)     # each edge once per direction
    assert abs(volume(V, F) - 30) < 1e-3                                       # 2 * 3 * 5, positive = outward


def test_single_tetrahedron_every_normal_points_out():
    T = np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]])
    V, F = recon3d.alpha_shape_mesh(T, 0.5)
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    assert len(F) == 4 and (np.einsum("ij,ij->i", n, V[F].mean(1) - T.mean(0)) > 0).all()
    assert abs(volume(V, F) - 1 / 6) < 1e-15


def test_same_faces_in_the_same_order():
    F = recon3d.alpha_shape_mesh(solid_box(), 1 / 0.6)[1]
    S = np.sort(F, axis=1)
    assert np.array_equal(S, np.unique(S, axis=0))
