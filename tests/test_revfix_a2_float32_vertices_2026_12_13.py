"""REVFIX_A2 follow-up (N1): float32 contours keep the vertex-hit contract.

R11/R12 report a hit through a contour vertex once, at the input vertex.  The
review of the first fix found that float32 fragments still lost vertices or
returned the same vertex twice, because the edge parameters were computed in
float32.  These tests use float32 circles (the ordinary rounded output of
float32 pipelines) and count, for every vertex a chord passes through, how
many returned points coincide with it.  Before the follow-up fix the counts
were 0 (lost) or 2 (duplicated) for the pinned chords below.
"""

from __future__ import annotations

import numpy as np
import pytest

import contours_xld2


def _float32_circle(center_r, center_c, radius, n=100):
    theta = np.linspace(0.0, 2.0 * np.pi, n, dtype=np.float32)
    return np.column_stack([
        np.float32(center_r) + np.float32(radius) * np.sin(theta),
        np.float32(center_c) + np.float32(radius) * np.cos(theta),
    ]).astype(np.float32)


def _hits_at(points, vertex, tol=1e-4):
    points = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if len(points) == 0:
        return 0
    distance = np.max(np.abs(points - np.asarray(vertex, dtype=np.float64)), axis=1)
    return int(np.sum(distance <= tol))


# Chords of the review repro (centre (60, 50), radius 20, 100 points).  Before the
# follow-up fix (25, 70), (10, 40) and (3, 61) returned one vertex twice and (82, 83)
# lost one; with the same coordinates in float64 every vertex came back once.
PINNED_CHORDS = [(25, 70), (10, 40), (3, 61), (82, 83)]


@pytest.mark.parametrize("i, j", PINNED_CHORDS)
def test_n1_float32_line_through_two_vertices_returns_each_once(i, j):
    pts = _float32_circle(60.0, 50.0, 20.0)
    contour = {"shape": (128, 128), "cs": [pts]}
    line = (*pts[i].astype(np.float64), *pts[j].astype(np.float64))

    hits = contours_xld2.intersection_line_contour_xld(line, contour)
    as64 = contours_xld2.intersection_line_contour_xld(
        line, {"shape": (128, 128), "cs": [pts.astype(np.float64)]})

    assert hits.shape == (2, 2)
    assert _hits_at(hits, pts[i]) == 1
    assert _hits_at(hits, pts[j]) == 1
    # A float32 fragment gives the same points as the same coordinates in float64.
    np.testing.assert_array_equal(hits, as64)
    assert hits.dtype == np.float64


@pytest.mark.parametrize("i, j", PINNED_CHORDS)
def test_n1_float32_segment_and_open_contour_through_two_vertices(i, j):
    pts = _float32_circle(60.0, 50.0, 20.0)
    contour = {"shape": (128, 128), "cs": [pts]}
    a, b = pts[i].astype(np.float64), pts[j].astype(np.float64)
    # Extend the chord beyond both vertices so the hits are interior to the segment.
    seg = (*(a - 0.25 * (b - a)), *(b + 0.25 * (b - a)))
    seg_hits = contours_xld2.intersection_segment_contour_xld(seg, contour)
    assert seg_hits.shape == (2, 2)
    assert _hits_at(seg_hits, pts[i]) == 1
    assert _hits_at(seg_hits, pts[j]) == 1

    # A float32 open fragment whose two points are the circle's vertices.
    chord = {"shape": (128, 128), "cs": [pts[[i, j]].copy()]}
    contour_hits = contours_xld2.intersection_contours_xld(contour, chord)
    assert _hits_at(contour_hits, pts[i]) == 1
    assert _hits_at(contour_hits, pts[j]) == 1


def test_n1_float32_circle_entry_matches_the_same_coordinates_in_float64():
    pts = _float32_circle(60.0, 50.0, 20.0)
    contour = {"shape": (128, 128), "cs": [pts]}
    for i, j in PINNED_CHORDS:
        a, b = pts[i].astype(np.float64), pts[j].astype(np.float64)
        center = np.asarray((a + b) / 2.0, dtype=np.float32)
        radius = np.float32(np.hypot(*(b - a)) / 2.0)
        hits = contours_xld2.intersection_circle_contour_xld(center, radius, contour)
        as64 = contours_xld2.intersection_circle_contour_xld(
            center.astype(np.float64), np.float64(radius),
            {"shape": (128, 128), "cs": [pts.astype(np.float64)]})
        assert len(hits) == 2
        np.testing.assert_array_equal(hits, as64)


def test_n1_float32_random_chords_lose_no_vertex_and_repeat_only_the_closing_point():
    """300 float32 circles x 2 vertices: no vertex lost; at most the one known
    closing-point duplicate (review N2, unchanged since 1.2.10)."""
    rng = np.random.default_rng(7)
    lost = duplicated = 0
    for _ in range(300):
        pts = _float32_circle(rng.uniform(40, 80), rng.uniform(40, 80), rng.uniform(10, 30))
        i, j = sorted(rng.choice(99, 2, replace=False))
        line = (*pts[i].astype(np.float64), *pts[j].astype(np.float64))
        hits = contours_xld2.intersection_line_contour_xld(
            line, {"shape": (256, 256), "cs": [pts]})
        for vertex in (i, j):
            count = _hits_at(hits, pts[vertex])
            lost += count == 0
            duplicated += count > 1
    assert lost == 0
    assert duplicated <= 1
