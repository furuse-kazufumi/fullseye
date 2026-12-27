# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""min_score decides ``found``."""
import numpy as np
import matching3d as M

g = np.random.default_rng(0)
u = g.random((250, 3))
u[np.arange(250), np.arange(250) % 3] = (np.arange(250) // 3) % 2          # points on the faces of a box
P = u * [4, 2, 1]
MODEL = M.create_deformable_surface_model(P)
T = np.array([1.0, 2.0, 3.0])


def test_object_present():
    r = M.find_deformable_surface_model(MODEL, P + T, None, 0.9)
    assert r["found"] is True and np.abs(P @ r["R"].T + r["t"] - (P + T)).max() < 1e-6


def test_object_absent():
    noise = g.random((200, 3)) * 50
    r = M.find_deformable_surface_model(MODEL, noise, None, 0.9)
    assert r["found"] is False
    assert M.find_deformable_surface_model(MODEL, noise, None, 0.0)["found"] is True


def test_image_entrance_passes_it_on():
    r = M.find_surface_model_image(MODEL, 40 + 5 * g.random((14, 14)), min_score=0.99)
    assert r["found"] is False
