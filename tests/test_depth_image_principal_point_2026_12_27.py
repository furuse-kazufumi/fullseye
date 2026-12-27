# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The principal point can be given; leaving it out is announced."""
import warnings
import numpy as np
import pytest
import matching3d as M

F, H, W = 500.0, 30, 40
CX, CY = 21.0, 13.5
r, c = np.mgrid[:H, :W]
RAY = np.stack([(c - CX) / F, (r - CY) / F, np.ones((H, W))], -1)
Z = 2 / (1 - 1.0 * RAY[..., 0]) + 0.02 * np.sin(c / 5.0) * np.cos(r / 7.0)
X = (RAY * Z[..., None]).reshape(-1, 3)                              # pinhole formula


def test_refine_same_surface_gives_identity():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        p = M.refine_surface_model_pose_image(X, Z, focal=F, cx=CX, cy=CY)
    assert np.abs(X @ p["R"].T + p["t"] - X).max() < 1e-9


def test_find_uses_the_same_cloud(monkeypatch):
    seen = []
    monkeypatch.setattr(M, "find_deformable_surface_model", lambda m, cloud, *a: seen.append(cloud))
    M.find_surface_model_image(None, Z, F, cx=CX, cy=CY)
    assert np.abs(seen[0] - X).max() < 1e-12


def test_leaving_it_out_warns_and_keeps_the_old_number():
    with pytest.warns(UserWarning, match="principal point"):
        a = M.refine_surface_model_pose_image(X, Z, focal=F)
    b = M.refine_surface_model_pose_image(X, Z, focal=F, cx=0.0, cy=0.0)
    assert np.array_equal(a["R"], b["R"]) and np.array_equal(a["t"], b["t"])
