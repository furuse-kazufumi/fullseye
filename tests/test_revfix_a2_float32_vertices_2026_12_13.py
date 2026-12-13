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


# ── RV-01: short edges at a large coordinate offset ─────────────────────────── #
# Independent review of the float64 fix (VERIFY_VREVFIX_A2 RV-01): an edge of length
# ~1e-3 near (24245, -8971) and a line that misses its end B by 3.1e-6 edge lengths
# (about 195 times the documented 1.6e-8 vertex tolerance).  The cancellation of the
# absolute-coordinate products in ``intersection_lines`` put the computed edge
# parameter within 3.3e-9 of 1, so all three entries snapped the line to B.  1.2.10
# (079a1e918c) returned no hit for all three, as the geometry requires.
RV01_A = np.array([24245.438912599107, -8971.267340174672])
RV01_B = np.array([24245.439834864566, -8971.266953617529])
RV01_LINE = (24246.212949153865, -8973.111484532337, 24244.666720581015, -8969.422422700312)


def _rv01_entries(line, edge_points):
    edge = {"shape": (1, 1), "cs": [np.asarray(edge_points, dtype=np.float64)]}
    other = {"shape": (1, 1), "cs": [np.array([line[:2], line[2:]], dtype=np.float64)]}
    return {
        "line": contours_xld2.intersection_line_contour_xld(line, edge),
        "segment": contours_xld2.intersection_segment_contour_xld(line, edge),
        "contour": contours_xld2.intersection_contours_xld(edge, other),
    }


def test_rv01_fixed_input_really_misses_the_edge_end_by_more_than_the_tolerance():
    direction = np.subtract(RV01_LINE[2:], RV01_LINE[:2])
    miss = abs(direction[0] * (RV01_B[1] - RV01_LINE[1])
               - direction[1] * (RV01_B[0] - RV01_LINE[0])) / np.hypot(*direction)
    edge_length = np.hypot(*(RV01_B - RV01_A))
    assert 1e-3 - 1e-9 < edge_length < 1e-3 + 1e-9
    assert miss / edge_length > 100 * 1.6e-8   # 3.1e-6 of the edge length


@pytest.mark.parametrize("entry", ["line", "segment", "contour"])
def test_rv01_short_edge_at_large_offset_missed_by_the_line_returns_no_hit(entry):
    hits = _rv01_entries(RV01_LINE, [RV01_A, RV01_B])[entry]
    assert hits.shape == (0, 2)


@pytest.mark.parametrize("entry", ["line", "segment", "contour"])
def test_rv01_control_line_through_the_short_edge_end_returns_it_once(entry):
    """1.2.2 usage: a line that does pass through a vertex keeps returning it, at a
    large coordinate offset and on a 1e-3 edge, once and at the input vertex."""
    direction = np.subtract(RV01_LINE[2:], RV01_LINE[:2])
    through_b = (*RV01_B, *(RV01_B + direction))
    hits = _rv01_entries(through_b, [RV01_A, RV01_B])[entry]
    assert hits.shape == (1, 2)
    np.testing.assert_array_equal(hits[0], RV01_B)


@pytest.mark.parametrize("entry", ["line", "segment", "contour"])
def test_rv01_control_interior_vertex_at_large_offset_is_returned_once(entry):
    """1.2.2 usage: an open polyline with an interior vertex at (24245, -8971) and a
    line through that vertex (given by points 2 px away on either side)."""
    vertex = RV01_B
    polyline = [vertex + [-0.7, -0.4], vertex, vertex + [0.6, -0.5]]
    line = (*(vertex - [2.0, 0.3]), *(vertex + [2.0, 0.3]))
    hits = _rv01_entries(line, polyline)[entry]
    assert hits.shape == (1, 2)
    np.testing.assert_allclose(hits[0], vertex, rtol=0, atol=1e-9)


def test_rv01_seeded_short_edges_at_large_offsets_no_false_or_lost_vertex():
    """Seeded sweep: edges 3e-4..10 long at offsets up to 3e4.  A line missing an
    end by 1e-6 edge lengths gives no hit; a line through the end gives it once."""
    rng = np.random.default_rng(11)
    false_hits = bad_true = 0
    for _ in range(200):
        offset = rng.uniform(-3e4, 3e4, 2)
        length = 10 ** rng.uniform(-3.5, 1.0)
        angle = rng.uniform(0.0, np.pi)
        a = offset
        b = offset + length * np.array([np.cos(angle), np.sin(angle)])
        beta = angle + rng.uniform(0.3, np.pi - 0.3)
        u = np.array([np.cos(beta), np.sin(beta)])
        outside = b + (b - a) / np.hypot(*(b - a)) * length * 1e-6
        missing = (*(outside - 2 * u), *(outside + 2 * u))
        false_hits += sum(len(h) for h in _rv01_entries(missing, [a, b]).values())
        for h in _rv01_entries((*b, *(b + 2 * u)), [a, b]).values():
            bad_true += not (h.shape == (1, 2) and np.array_equal(h[0], b))
    assert false_hits == 0
    assert bad_true == 0
