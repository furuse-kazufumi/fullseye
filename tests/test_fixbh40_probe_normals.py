"""FIXBH40: 法線推定の探針は局所面を持つ。/ The normals probe has local surfaces."""

import numpy as np
import pytest
from scipy.spatial import cKDTree

import api
import normals_orient
import op_probe


def _neighborhood_eigenvalues(points, k):
    """k 近傍の共分散固有値。/ Covariance eigenvalues of each k-neighborhood."""
    points = np.asarray(points, float)
    _, idx = cKDTree(points).query(points, k=k + 1)
    centered = points[idx] - points[idx].mean(axis=1, keepdims=True)
    return np.linalg.eigvalsh(np.einsum("nki,nkj->nij", centered, centered))


def test_shared_points_probe_really_contains_rank_one_neighborhoods():
    """共通探針の拒否は op の欠陥ではない。/ The shared probe is truly degenerate here."""
    points = op_probe.structured_points()
    values = _neighborhood_eigenvalues(points, k=5)

    assert values[0, 1] == pytest.approx(0.0, abs=1e-18)
    assert values[0, 2] > 0.02
    with pytest.raises(ValueError, match="locally non-collinear"):
        normals_orient.estimate_oriented_normals(points, k=5)


def test_oriented_normals_probe_keeps_the_valid_surface_use_from_122():
    """1.2.2 からの正しい曲面入力を全ノブで保つ。/ Keep valid surface use at every knob."""
    maker, reason = op_probe.OP_PROBE_OVERRIDE["tb_estimate_oriented_normals"]
    points = maker()
    x, y = points[:, 0], points[:, 1]
    truth = np.column_stack([-0.5 * x, -0.3 * y, np.ones(len(points))])
    truth /= np.linalg.norm(truth, axis=1, keepdims=True)

    assert "共線" in reason
    assert np.min(_neighborhood_eigenvalues(points, k=5)[:, 1]) > 1e-4
    for a, b in ((0.0, 0.0), (0.15, 0.85), (3.0 / 7.0, 3.0 / 7.0),
                 (0.5, 0.5), (1.0, 1.0)):
        got = api.apply(points, "tb_estimate_oriented_normals", a, b,
                        on_error="raise", device="cpu", fast=False)
        np.testing.assert_allclose(np.linalg.norm(got, axis=1), 1.0, rtol=0, atol=1e-12)
        assert np.min(np.abs(np.einsum("ij,ij->i", got, truth))) > 0.97
        assert float(np.ptp(got[:, 0])) > 0.5
