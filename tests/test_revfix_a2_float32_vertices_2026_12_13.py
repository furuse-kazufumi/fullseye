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

import math
from fractions import Fraction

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


# ── A2b C1: accepted hits must lie on the contour edge ──────────────────────── #
def _exact_edge_hit(edge, line):
    """Return the exact intersection parameter/point for the input float64 values."""
    r0, c0, r1, c1 = map(lambda value: Fraction(float(value)), edge)
    o0r, o0c, o1r, o1c = map(lambda value: Fraction(float(value)), line)
    er, ec = r1 - r0, c1 - c0
    fr, fc = o1r - o0r, o1c - o0c
    denominator = er * fc - ec * fr
    if denominator == 0:
        return None
    t = ((o0r - r0) * fc - (o0c - c0) * fr) / denominator
    return t, np.array([float(r0 + t * er), float(c0 + t * ec)])


@pytest.mark.parametrize("theta", [0.1, 1e-4])
@pytest.mark.parametrize("entry", ["line", "segment", "contour"])
def test_a2b_c1_interior_hit_uses_the_local_edge_parameter(theta, entry):
    """D2: ``intersection_lines`` is off-edge by 2..2061 edge lengths here."""
    a = np.array([40000.0, 60000.0])
    b = a + [1e-3, 0.0]
    midpoint = a + 0.5 * (b - a)
    direction = np.array([math.cos(theta), math.sin(theta)])
    line = (*np.subtract(midpoint, 5.0 * direction),
            *np.add(midpoint, 5.0 * direction))
    exact_t, expected = _exact_edge_hit((*a, *b), line)
    assert abs(float(exact_t) - 0.5) < 1e-8

    hits = _rv01_entries(line, [a, b])[entry]
    assert hits.shape == (1, 2)
    assert np.linalg.norm(hits[0] - expected) <= 1e-9


CASE_5975_POINTS = np.array([
    [40346.461493205374, 60075.433555136384],
    [40346.46148210132, 60075.433717155574],
    [40346.46133050617, 60075.433846328524],
    [40346.46111822971, 60075.43343204899],
    [40346.461493205374, 60075.433555136384],
])
CASE_5975_LINE = (
    40347.5049904606, 60077.47065705332,
    40344.90851175324, 60072.40335936174,
)


def _point_segment_distance(point, a, b):
    direction = b - a
    t = float(np.dot(point - a, direction) / np.dot(direction, direction))
    nearest = a + np.clip(t, 0.0, 1.0) * direction
    return float(np.linalg.norm(point - nearest))


@pytest.mark.parametrize("entry", ["line", "segment", "contour"])
def test_a2b_c1_review_case_5975_returns_only_points_on_its_edges(entry):
    hits = _rv01_entries(CASE_5975_LINE, CASE_5975_POINTS)[entry]
    assert hits.shape == (3, 2)
    relative_distances = []
    for point in hits:
        relative_distances.append(min(
            _point_segment_distance(point, a, b) / np.linalg.norm(b - a)
            for a, b in zip(CASE_5975_POINTS[:-1], CASE_5975_POINTS[1:])
        ))
    assert max(relative_distances) <= 1e-6


def test_a2b_c1_seeded_hits_stay_within_edge_scaled_position_tolerance():
    """Count every returned hit; none may be farther than 1e-6 edge lengths."""
    rng = np.random.default_rng(5975)
    checked = violations = 0
    for _ in range(400):
        a = rng.uniform(-1e5, 1e5, 2)
        length = 10 ** rng.uniform(-3.5, 1.0)
        edge_angle = rng.uniform(-np.pi, np.pi)
        b = a + length * np.array([math.cos(edge_angle), math.sin(edge_angle)])
        t = rng.uniform(-1e-8, 1.0 + 1e-8)
        target = a + t * (b - a)
        crossing_angle = edge_angle + rng.choice([-1.0, 1.0]) * 10 ** rng.uniform(-4, -0.1)
        direction = np.array([math.cos(crossing_angle), math.sin(crossing_angle)])
        half_length = 10 ** rng.uniform(0.0, 2.0)
        line = (*np.subtract(target, half_length * direction),
                *np.add(target, half_length * direction))
        for hits in _rv01_entries(line, [a, b]).values():
            for point in hits:
                checked += 1
                violations += _point_segment_distance(point, a, b) > length * 1e-6
    assert checked >= 1000
    assert violations == 0


# ── A2b C2: endpoint tolerance must not grow with line representation ───────── #
@pytest.mark.parametrize("half_length, outside_fraction", [(1e5, 1e-6), (1e6, 1e-6), (1e6, 1e-5)])
@pytest.mark.parametrize("entry", ["line", "segment", "contour"])
def test_a2b_c2_long_line_outside_a_short_edge_is_not_snapped(
        half_length, outside_fraction, entry):
    a = np.array([0.0, 0.0])
    b = np.array([1e-3, 0.0])
    direction = np.array([0.6, 0.8])
    outside = b + outside_fraction * (b - a)
    line = (*np.subtract(outside, half_length * direction),
            *np.add(outside, half_length * direction))
    exact_t, _ = _exact_edge_hit((*a, *b), line)
    assert float(exact_t - 1) > 50 * 1.6e-8
    assert _rv01_entries(line, [a, b])[entry].shape == (0, 2)


CASE_4128_POINTS = np.array([
    [-0.0, -0.0],
    [-0.00010000055937156608, 9.152218987907454e-05],
    [-0.00038435468745205004, 0.00010800246023445168],
    [-0.0005433071389569176, -0.00018889086706765155],
    [-0.0004514365259789537, -0.0003864701204057963],
    [-0.0, -0.0],
])
CASE_4128_LINE = (
    414.6737065839262, -92.86452475555195,
    -377.08153469097556, 84.44603959501555,
)


@pytest.mark.parametrize("entry", ["line", "segment", "contour"])
def test_a2b_c2_review_case_4128_has_no_intersection(entry):
    exact_parameters = [
        _exact_edge_hit((*a, *b), CASE_4128_LINE)[0]
        for a, b in zip(CASE_4128_POINTS[:-1], CASE_4128_POINTS[1:])
    ]
    assert all(not (-Fraction(16, 10**9) <= t <= 1 + Fraction(16, 10**9))
               for t in exact_parameters)
    assert _rv01_entries(CASE_4128_LINE, CASE_4128_POINTS)[entry].shape == (0, 2)


def _exact_expected_single_edge(edge, line):
    exact_t, exact_point = _exact_edge_hit(edge, line)
    vertex_tolerance = Fraction(16, 10**9)
    if abs(exact_t) <= vertex_tolerance:
        return np.asarray(edge[:2], dtype=np.float64)
    if abs(exact_t - 1) <= vertex_tolerance:
        return np.asarray(edge[2:], dtype=np.float64)
    if 0 < exact_t < 1:
        return exact_point
    return None


def test_a2b_fraction_sweep_is_exact_for_lines_up_to_one_million():
    """Float inputs get a ``Fraction`` truth; all three entries must match it."""
    rng = np.random.default_rng(20261214)
    line_half_lengths = np.array([2.0, 1e5, 3e5, 1e6])
    wrong = checked = 0
    used_lengths = set()
    for index in range(600):
        a = rng.uniform(-1e5, 1e5, 2)
        length = 10 ** rng.uniform(-3.0, 1.0)
        edge_angle = rng.uniform(-np.pi, np.pi)
        edge_direction = np.array([math.cos(edge_angle), math.sin(edge_angle)])
        b = a + length * edge_direction
        crossing_angle = edge_angle + rng.uniform(0.2, np.pi - 0.2)
        line_direction = np.array([math.cos(crossing_angle), math.sin(crossing_angle)])
        half_length = float(line_half_lengths[index % len(line_half_lengths)])
        used_lengths.add(half_length)

        kind = index % 3
        if kind == 0:  # accepted use: one point is the exact input vertex
            target = b
            line = (*target, *np.add(target, half_length * line_direction))
        elif kind == 1:  # interior intersection
            target = a + rng.uniform(0.05, 0.95) * (b - a)
            line = (*np.subtract(target, half_length * line_direction),
                    *np.add(target, half_length * line_direction))
        else:  # crisp outside miss, 62.5..62500 times the vertex tolerance
            target = b + 10 ** rng.uniform(-6.0, -3.0) * (b - a)
            line = (*np.subtract(target, half_length * line_direction),
                    *np.add(target, half_length * line_direction))

        edge = (*a, *b)
        expected = _exact_expected_single_edge(edge, line)
        for hits in _rv01_entries(line, [a, b]).values():
            checked += 1
            if expected is None:
                wrong += len(hits) != 0
            else:
                wrong += not (
                    hits.shape == (1, 2)
                    and np.linalg.norm(hits[0] - expected) <= length * 1e-6
                )
    assert used_lengths == {2.0, 1e5, 3e5, 1e6}
    assert checked == 1800
    assert wrong == 0
