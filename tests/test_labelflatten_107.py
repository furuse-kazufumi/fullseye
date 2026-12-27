"""Flattening a label on a cylinder from one photo (R107 E): truth from a rendered label."""
import math

import numpy as np
import pytest

from labelflatten import (cylinder_flatten, cylinder_flatten_uncalibrated, cylinder_from_edges,
                          cylinder_label_render)

K = np.array([[1500.0, 0, 320], [0, 1500.0, 240], [0, 0, 1]])
R = 30.0


def outline(A, d, K, R, s_values=(-30.0, 0.0, 30.0)):
    """Exact outline edges as (row, col) points: the generators where the line of sight grazes the cylinder."""
    A = np.asarray(A, float)
    d = np.asarray(d, float) / np.linalg.norm(d)
    toc = -A - np.dot(-A, d) * d
    h = np.linalg.norm(toc)
    e1 = toc / h
    e2 = np.cross(d, e1)
    c = R / h
    edges = []
    for sgn in (1, -1):
        pts = []
        for s in s_values:
            P = A + s * d + R * (c * e1 + sgn * math.sqrt(1 - c * c) * e2)
            pts.append((K[1, 1] * P[1] / P[2] + K[1, 2], K[0, 0] * P[0] / P[2] + K[0, 2]))
        edges.append(np.array(pts))
    return edges


def checker(R, lp, height_mm=80.0, sq=2.0):
    H, W = int(height_mm / lp), int(round(2 * math.pi * R / lp))
    yy, xx = np.mgrid[0:H, 0:W]
    return (((yy * lp // sq) + (xx * lp // sq)) % 2).astype(float)


@pytest.mark.parametrize("d", [(0, 1, 0), (0, math.cos(0.3), -math.sin(0.3)), (math.sin(0.2), math.cos(0.2), 0)])
def test_axis_from_exact_edges(d):
    A = np.array([5.0, -3.0, 280.0])
    d = np.asarray(d, float) / np.linalg.norm(d)
    cy = cylinder_from_edges(outline(A, d, K, R), K, R)
    got_d = cy["axis_dir_mm"]
    assert abs(abs(np.dot(got_d, d)) - 1) < 1e-9
    # the returned point lies on the true axis
    w = cy["axis_point_mm"] - A
    assert np.linalg.norm(w - np.dot(w, d) * d) < 1e-6


def test_flat_picture_matches_label():
    A, d, lp = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0]), 0.2
    lab = checker(R, lp)
    img = cylinder_label_render(lab, lp, K, A, d, R, (480, 640))
    cy = cylinder_from_edges(outline(A, d, K, R), K, R)
    res = cylinder_flatten(img, K, cy["axis_point_mm"], cy["axis_dir_mm"], R, mm_per_px=lp,
                           phi_range_deg=(-60, 60), s_range_mm=(-30, 30))
    # the label's column for arc a is (a / R + pi) / (2 pi) * circumference / lp (render starts at -180 deg)
    arc, s = res["arc_mm"], res["s_mm"]
    col = ((arc / R + math.pi) * R) / lp
    row = (s + 40.0) / lp
    tru = lab[np.clip(np.floor(row).astype(int), 0, lab.shape[0] - 1)][:, np.clip(np.floor(col).astype(int), 0,
                                                                                    lab.shape[1] - 1)]
    ok = res["flags"] == 0
    assert ok.mean() > 0.9
    # squares of 2 mm: away from their edges the flat picture equals the label
    far = (np.abs((s[:, None] % 2.0) - 1.0) < 0.6) & (np.abs(((arc[None, :] + math.pi * R) % 2.0) - 1.0) < 0.6)
    assert np.mean(np.abs(res["image"] - tru)[ok & far] < 0.25) > 0.98


def test_flags_far_side_and_oblique():
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0])
    img = np.ones((480, 640))
    res = cylinder_flatten(img, K, A, d, R, mm_per_px=0.5, phi_range_deg=(-180, 180), s_range_mm=(-10, 10))
    phi = np.degrees(res["arc_mm"] / R)
    f = res["flags"][0]
    assert np.all(f[np.abs(phi) > 95] == 3)            # the far side is never seen
    assert np.all(f[np.abs(phi) < 40] == 0)
    assert np.all(f[(np.abs(phi) > 75) & (np.abs(phi) < 85)] >= 1)
    assert np.all(np.isnan(res["image"][res["flags"] == 3]))
    mid = np.argmin(np.abs(res["s_mm"]))
    assert np.all(res["obliquity_deg"][mid][np.abs(phi) < 1] < 1)


def test_lens_distortion_given_with_edge_points():
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0])
    dist = (-0.2, 0.0, 0.0, 0.0)
    # distort the exact outline points the way the lens would
    Kd = K
    edges = []
    for e in outline(A, d, K, R, s_values=np.linspace(-30, 30, 9)):
        y = (e[:, 0] - Kd[1, 2]) / Kd[1, 1]
        x = (e[:, 1] - Kd[0, 2]) / Kd[0, 0]
        r2 = x * x + y * y
        f = 1 + dist[0] * r2
        edges.append(np.column_stack([y * f * Kd[1, 1] + Kd[1, 2], x * f * Kd[0, 0] + Kd[0, 2]]))
    cy = cylinder_from_edges(edges, K, R, dist=dist)
    w = cy["axis_point_mm"] - A
    assert np.linalg.norm(w - np.dot(w, d) * d) < 1e-6
    cy0 = cylinder_from_edges(edges, K, R)
    w0 = cy0["axis_point_mm"] - A
    assert np.linalg.norm(w0 - np.dot(w0, d) * d) > 0.05     # ignoring the lens moves the axis


def test_wrong_radius_scales_lengths():
    """Outside the model's reach: a radius 2 % off moves the axis 2 % further and lengths scale with it."""
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0])
    cy = cylinder_from_edges(outline(A, d, K, R), K, R * 1.02)
    assert abs(cy["distance_mm"] / 260.0 - 1.02) < 1e-6


def test_uncalibrated_far_camera():
    Kf = np.array([[60000.0, 0, 320], [0, 60000.0, 240], [0, 0, 1]])
    A, d, lp = np.array([0.0, 0.0, 10000.0]), np.array([0.0, 1.0, 0.0]), 0.25
    lab = checker(R, lp)
    img = cylinder_label_render(lab, lp, Kf, A, d, R, (480, 640))
    edges = outline(A, d, Kf, R)
    res = cylinder_flatten_uncalibrated(img, edges, radius_mm=R, mm_per_px=lp)
    assert res["scale_known"]
    assert any("orthographic" in t for t in res["notes"])
    # where the flat picture's column comes from: x = R sin(phi) about the centre column
    rc = res["image_rc"]
    phi = res["arc_mm"] / R
    j = np.argmin(np.abs(phi - 0.5))
    i = rc.shape[1] // 2
    assert abs(abs(rc[1, i, j] - 320) - R * math.sin(phi[j]) * 60000 / 10000) < 0.5
    # same side as the calibrated opening: phi grows towards d x e1 (-x here, smaller columns)
    assert rc[1, i, j] < 320
    res2 = cylinder_flatten_uncalibrated(img, edges)
    assert not res2["scale_known"] and any("radius" in t for t in res2["notes"])


def test_uncalibrated_notes_non_parallel_edges():
    edges = [np.array([[0.0, 100.0], [400.0, 110.0]]), np.array([[0.0, 300.0], [400.0, 290.0]])]
    res = cylinder_flatten_uncalibrated(np.zeros((400, 400)), edges, radius_mm=20)
    assert any("parallel" in t for t in res["notes"])


@pytest.mark.parametrize("kw", [dict(K=np.eye(2)), dict(radius_mm=0.0), dict(radius_mm=float("nan"))])
def test_refusals(kw):
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0])
    args = dict(edge_lines=outline(A, d, K, R), K=K, radius_mm=R)
    args.update(kw)
    with pytest.raises(ValueError):
        cylinder_from_edges(args["edge_lines"], args["K"], args["radius_mm"])


def test_refusals_edges_and_flatten():
    e = [(0, 10, 100, 10)]
    with pytest.raises(ValueError):
        cylinder_from_edges(e, K, R)
    with pytest.raises(ValueError):
        cylinder_from_edges([(0, 10, 100, 10), (0, 10, 100, 10)], K, R)
    with pytest.raises(ValueError):
        cylinder_from_edges([(0, 10, 0, 10), (0, 50, 100, 50)], K, R)
    img = np.zeros((480, 640))
    with pytest.raises(ValueError):
        cylinder_flatten(img, K, [0, 0, 260], [0, 1, 0], R, mm_per_px=0.0)
    with pytest.raises(ValueError):
        cylinder_flatten(img, K, [0, 0, 260], [0, 1, 0], R, mm_per_px=0.5, max_obliquity_deg=95)
    with pytest.raises(ValueError):
        cylinder_flatten(img, K, [0, 0, 260], [0, 0, 1], R, mm_per_px=0.5)   # the camera on the axis
    with pytest.raises(ValueError):
        cylinder_flatten(img, K, [0, 0, 260], [0, 1, 0], R, mm_per_px=0.5, phi_range_deg=(10, -10))
