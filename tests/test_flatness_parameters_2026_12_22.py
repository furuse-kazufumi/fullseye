# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""``flatness_parameters``: ISO 12781 の名前(FLTt・FLTp・FLTv・FLTq、基準 LSPL)(2026-12-22)。

真値は対称に作った点群: 格子 x, y ∈ [-10, 10] の高さ 0 に、中央の山 +p と四隅の谷 −v を置く。x と y について偶なので
最小二乗の平面は水平で高さは平均 m、局所の偏差は z − m。全体を回して動かしても値は変わらない事も見る。
"""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import acceptance3d as A  # noqa: E402
import opsacceptance  # noqa: E402


def _cloud(p=0.03, v=0.02):
    g = np.linspace(-10.0, 10.0, 21)
    X, Y = np.meshgrid(g, g)
    Z = np.zeros_like(X)
    Z[10, 10] = p
    for i, j in ((0, 0), (0, 20), (20, 0), (20, 20)):
        Z[i, j] = -v
    P = np.column_stack([X.ravel(), Y.ravel(), Z.ravel()])
    m = Z.mean()
    return P, m, p, v


def _rot(P):
    a, b = 0.3, -0.7
    Rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    Rz = np.array([[np.cos(b), -np.sin(b), 0], [np.sin(b), np.cos(b), 0], [0, 0, 1]])
    R = Rz @ Rx
    return P @ R.T + np.array([5.0, -3.0, 100.0]), R


def test_names_and_values_on_a_symmetric_cloud():
    P, m, p, v = _cloud()
    r = A.flatness_parameters(P, outward=(0, 0, 1))
    d = P[:, 2] - m
    assert r["reference"] == "LSPL"
    assert r["FLTt"] == pytest.approx(p + v, abs=1e-12)
    assert r["FLTp"] == pytest.approx(p - m, abs=1e-12) and r["FLTv"] == pytest.approx(m + v, abs=1e-12)
    assert r["FLTp"] + r["FLTv"] == pytest.approx(r["FLTt"], abs=1e-12)
    assert r["FLTq"] == pytest.approx(np.sqrt(np.mean(d ** 2)), abs=1e-12)
    assert r["labels"]["FLTt"] == "FLTt %.6g (LSPL)" % r["FLTt"]


def test_the_material_side_swaps_peak_and_valley():
    P, m, p, v = _cloud()
    up = A.flatness_parameters(P, outward=(0, 0, 1))
    down = A.flatness_parameters(P, outward=(0, 0, -5))
    assert down["FLTp"] == pytest.approx(up["FLTv"], abs=1e-12) and down["FLTv"] == pytest.approx(up["FLTp"], abs=1e-12)
    assert down["FLTt"] == pytest.approx(up["FLTt"], abs=1e-12)
    assert np.dot(down["normal"], (0, 0, -1)) > 0


def test_without_outward_only_the_side_free_parameters():
    P, *_ = _cloud()
    r = A.flatness_parameters(P)
    assert "FLTp" not in r and "FLTv" not in r and set(r["labels"]) == {"FLTt", "FLTq"}


def test_invariant_under_a_rigid_motion():
    P, m, p, v = _cloud()
    Q, R = _rot(P)
    a = A.flatness_parameters(P, outward=(0, 0, 1))
    b = A.flatness_parameters(Q, outward=R @ np.array([0.0, 0.0, 1.0]))
    for k in ("FLTt", "FLTp", "FLTv", "FLTq"):
        assert b[k] == pytest.approx(a[k], abs=1e-10), k


def test_all_points_are_used_unlike_the_vdi_f():
    P, *_ = _cloud()
    assert A.flatness_parameters(P)["n_points"] == len(P)
    f = A.plane_flatness_error(P, exclude_fraction=0.0)["f"]
    assert A.flatness_parameters(P)["FLTt"] == pytest.approx(f, abs=1e-12)


@pytest.mark.parametrize("kw", [
    {"outward": (0, 0, 0)}, {"outward": (1, 0, 0)}, {"outward": (0, 0)}, {"outward": (0, 0, np.nan)},
])
def test_bad_outward_is_refused(kw):
    P, *_ = _cloud()
    with pytest.raises(ValueError):
        A.flatness_parameters(P, **kw)


def test_collinear_points_are_refused():
    x = np.linspace(0, 1, 20)
    with pytest.raises(ValueError):
        A.flatness_parameters(np.column_stack([x, 2 * x, 3 * x]))


def test_registered():
    assert "flatness_parameters" in opsacceptance.list_ops()
