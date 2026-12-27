"""XLD 輪郭の追加演算: 多角形ブール・交差・幾何統合・parallels
(HALCON "Contours"/"XLD" chapter genuine 続き, numpy).

contours_xld のヘルパ(_contour/_rasterize/get_polygon_xld/*_closed_contours_xld)を再利用。
"""
from __future__ import annotations

import math

import numpy as np

from contours_xld import (_closed_contours_to_mask, _closing_point_repeated, _contour,
                          _require_closed_contours, get_polygon_xld,
                          union2_closed_contours_xld, intersection_closed_contours_xld,
                          difference_closed_contours_xld, symm_difference_closed_contours_xld)
from tools_geom import intersection_line_circle


# ── 多角形ブール(closed polygons)= 閉輪郭ブールに委譲 ──────────────────────── #
def union2_closed_polygons_xld(c1, c2):
    """2 閉多角形の和。開いた fragment は ``ValueError``。

    Union of explicitly closed polygons; open fragments raise ``ValueError``.
    入れ子の反対向き loop は穴、同じ向きは island。同じ向きだけの集合は単純な和。
    Nested opposite-oriented loops are holes; nested loops with the same orientation
    are islands.  A set whose loops all share one orientation remains a plain union.
    入れ子でない loop は向きに依らず塗る。閉点(終点が始点と同じ)は隣接辺または輪郭の
    広がりの 1e-6 以内で判定し、float32 の丸めを受ける。
    Loops that are not nested are filled whatever their orientation.  The closing point
    matches the first point within 1e-6 of the adjacent-edge or extent scale, so
    float32 round-off stays closed.
    結果は画素に丸められる(1 辺あたり最大 0.5 px)。詳しくは ``contours_xld`` の同名の閉輪郭版。
    The result is rasterised to whole pixels (up to 0.5 px per edge), see the closed-contour version.
    """
    _require_closed_contours(c1, "union2_closed_polygons_xld")
    _require_closed_contours(c2, "union2_closed_polygons_xld")
    return union2_closed_contours_xld(c1, c2)


def intersection_closed_polygons_xld(c1, c2):
    """2 閉多角形の積。開いた fragment は ``ValueError``。

    Intersection of explicitly closed polygons; open fragments raise ``ValueError``.
    入れ子の反対向き loop は穴、同じ向きは island。同じ向きだけの集合は単純な和。
    Nested opposite-oriented loops are holes; nested loops with the same orientation
    are islands.  A set whose loops all share one orientation remains a plain union.
    入れ子でない loop は向きに依らず塗る。閉点(終点が始点と同じ)は隣接辺または輪郭の
    広がりの 1e-6 以内で判定し、float32 の丸めを受ける。
    Loops that are not nested are filled whatever their orientation.  The closing point
    matches the first point within 1e-6 of the adjacent-edge or extent scale, so
    float32 round-off stays closed.
    結果は画素に丸められる(1 辺あたり最大 0.5 px)。詳しくは ``contours_xld`` の同名の閉輪郭版。
    The result is rasterised to whole pixels (up to 0.5 px per edge), see the closed-contour version.
    """
    _require_closed_contours(c1, "intersection_closed_polygons_xld")
    _require_closed_contours(c2, "intersection_closed_polygons_xld")
    return intersection_closed_contours_xld(c1, c2)


def difference_closed_polygons_xld(c1, c2):
    """2 閉多角形の差。開いた fragment は ``ValueError``。

    Difference of explicitly closed polygons; open fragments raise ``ValueError``.
    入れ子の反対向き loop は穴、同じ向きは island。同じ向きだけの集合は単純な和。
    Nested opposite-oriented loops are holes; nested loops with the same orientation
    are islands.  A set whose loops all share one orientation remains a plain union.
    入れ子でない loop は向きに依らず塗る。閉点(終点が始点と同じ)は隣接辺または輪郭の
    広がりの 1e-6 以内で判定し、float32 の丸めを受ける。
    Loops that are not nested are filled whatever their orientation.  The closing point
    matches the first point within 1e-6 of the adjacent-edge or extent scale, so
    float32 round-off stays closed.
    結果は画素に丸められる(1 辺あたり最大 0.5 px)。詳しくは ``contours_xld`` の同名の閉輪郭版。
    The result is rasterised to whole pixels (up to 0.5 px per edge), see the closed-contour version.
    """
    _require_closed_contours(c1, "difference_closed_polygons_xld")
    _require_closed_contours(c2, "difference_closed_polygons_xld")
    return difference_closed_contours_xld(c1, c2)


def symm_difference_closed_polygons_xld(c1, c2):
    """2 閉多角形の対称差。開いた fragment は ``ValueError``。

    Symmetric difference of explicitly closed polygons; open fragments raise ``ValueError``.
    入れ子の反対向き loop は穴、同じ向きは island。同じ向きだけの集合は単純な和。
    Nested opposite-oriented loops are holes; nested loops with the same orientation
    are islands.  A set whose loops all share one orientation remains a plain union.
    入れ子でない loop は向きに依らず塗る。閉点(終点が始点と同じ)は隣接辺または輪郭の
    広がりの 1e-6 以内で判定し、float32 の丸めを受ける。
    Loops that are not nested are filled whatever their orientation.  The closing point
    matches the first point within 1e-6 of the adjacent-edge or extent scale, so
    float32 round-off stays closed.
    結果は画素に丸められる(1 辺あたり最大 0.5 px)。詳しくは ``contours_xld`` の同名の閉輪郭版。
    The result is rasterised to whole pixels (up to 0.5 px per edge), see the closed-contour version.
    """
    _require_closed_contours(c1, "symm_difference_closed_polygons_xld")
    _require_closed_contours(c2, "symm_difference_closed_polygons_xld")
    return symm_difference_closed_contours_xld(c1, c2)


def intersection_region_contour_xld(region, contour):
    """領域と明示的な閉輪郭の交差。開輪郭は ``ValueError``。

    Intersect a region with explicitly closed contours; open fragments raise ``ValueError``.
    入れ子の反対向き loop は穴、同じ向きは island。同じ向きだけの集合は単純な和。
    Nested opposite-oriented loops are holes; nested loops with the same orientation
    are islands.  A set whose loops all share one orientation remains a plain union.
    入れ子でない loop は向きに依らず塗る。閉点(終点が始点と同じ)は隣接辺または輪郭の
    広がりの 1e-6 以内で判定し、float32 の丸めを受ける。
    Loops that are not nested are filled whatever their orientation.  The closing point
    matches the first point within 1e-6 of the adjacent-edge or extent scale, so
    float32 round-off stays closed.
    結果は画素に丸められる(1 辺あたり最大 0.5 px)。詳しくは ``contours_xld`` の同名の閉輪郭版。
    The result is rasterised to whole pixels (up to 0.5 px per edge), see the closed-contour version.
    """
    shape = contour.get("shape", np.asarray(region).shape)
    m = _closed_contours_to_mask(contour, shape, "intersection_region_contour_xld")
    return np.asarray(region, bool) & m


# ── 輪郭交差(接触点)─────────────────────────────────────────────────────────── #
_SEGMENT_PARAMETER_TOLERANCE = 1e-9   # tools_geom.intersection_segment_line と同じ / same as tools_geom
_VERTEX_PARAMETER_TOLERANCE = 16.0 * _SEGMENT_PARAMETER_TOLERANCE
_NEAR_END_WINDOW = 1e-3
_COORDINATE_EPS_FACTOR = 64.0
_FLOAT64_EPS = float(np.finfo(np.float64).eps)


def _as_float64_points(a):
    """fragment を float64 の (N, 2) にする(R15 の ``gen_parallels_xld`` と同じ形)。

    Return a fragment as float64 ``(N, 2)`` points.  float32 fragments are widened
    before the edge parameters are computed, so a hit through a vertex snaps to that
    vertex exactly as it does for the same coordinates given in float64.
    """
    return np.asarray(a, dtype=np.float64).reshape(-1, 2)


def _as_float64_values(values):
    """直線・線分・中心の座標を float64 の tuple にする。/ Widen coordinates to float64."""
    return tuple(np.asarray(values, dtype=np.float64).tolist())


def _segment_parameter(segment, point):
    """線分上の無次元位置。/ Return the dimensionless position along a segment."""
    r0, c0, r1, c1 = segment
    dr = r1 - r0
    dc = c1 - c0
    denominator = dr * dr + dc * dc
    if denominator == 0.0:
        return None
    return float(((point[0] - r0) * dr + (point[1] - c0) * dc) / denominator)


def _point_on_line(point, line, segment):
    """辺長基準の頂点許容で点が直線上か調べる。/ Test incidence at edge scale.

    許容は相手の直線を表す 2 点の距離でなく、辺長 × 1.6e-8 × 交差角の正弦とする。
    これは局所の辺パラメータで端から 1.6e-8 以内という公開契約と同じであり、長い
    直線が辺の外を通る点を頂点へ寄せない。浮動小数点の余裕 64 eps も辺長基準で足す。
    The tolerance is edge length times 1.6e-8 times the sine of the crossing angle,
    not the distance between the two points representing ``line``.  This is the public
    local-parameter vertex tolerance and prevents a long line from snapping an outside
    hit to the endpoint.  The 64-epsilon arithmetic allowance is edge-scaled too.
    """
    row, col = point
    r0, c0, r1, c1 = line
    dr = r1 - r0
    dc = c1 - c0
    length = math.hypot(dr, dc)
    if length == 0.0:
        return False
    sr0, sc0, sr1, sc1 = segment
    er = sr1 - sr0
    ec = sc1 - sc0
    edge_length = math.hypot(er, ec)
    if edge_length == 0.0:
        return False
    drow = row - r0
    dcol = col - c0
    distance = abs(dr * dcol - dc * drow) / length
    sin_angle = abs(er * dc - ec * dr) / (edge_length * length)
    tolerance = edge_length * sin_angle * (
        _VERTEX_PARAMETER_TOLERANCE + _COORDINATE_EPS_FACTOR * _FLOAT64_EPS
    )
    return distance <= tolerance


def _local_segment_parameter(segment, other):
    """線分の始点を原点にして、相手の直線と交わる無次元位置を求める(平行なら None)。

    Return the parameter along ``segment`` where it meets the line ``other``, computed
    from differences to the segment start (None for parallel or zero-length lines).
    ``intersection_lines`` multiplies absolute coordinates (``c1 * r2 - r1 * c2``); at a
    large common offset such as (24245, -8971) that cancels to ~1e-9 in the point,
    i.e. ~3e-6 of a 1e-3 edge, so a parameter taken from that point cannot decide the
    1.6e-8 vertex tolerance (RV-01).  Differences of nearby coordinates are exact, so
    this parameter keeps the relative precision of the edge itself.
    """
    r0, c0, r1, c1 = segment
    o0r, o0c, o1r, o1c = other
    er = r1 - r0
    ec = c1 - c0
    fr = o1r - o0r
    fc = o1c - o0c
    denominator = er * fc - ec * fr
    edge_length = math.hypot(er, ec)
    other_length = math.hypot(fr, fc)
    if (edge_length == 0.0 or other_length == 0.0
            or abs(denominator) <= 1e-12 * edge_length * other_length):
        return None
    return float(((o0r - r0) * fc - (o0c - c0) * fr) / denominator)


def _segment_hit_parameter(segment, other):
    """交点が線分内なら局所 t を返す。/ Return local ``t`` for a hit on a segment."""
    t = _local_segment_parameter(segment, other)
    if t is None or t < -_NEAR_END_WINDOW or t > 1.0 + _NEAR_END_WINDOW:
        return None
    if _NEAR_END_WINDOW < t < 1.0 - _NEAR_END_WINDOW:
        return t
    if _point_on_line(segment[:2], other, segment):
        t = 0.0
    elif _point_on_line(segment[2:], other, segment):
        t = 1.0
    if -_VERTEX_PARAMETER_TOLERANCE <= t <= 1.0 + _VERTEX_PARAMETER_TOLERANCE:
        return t
    return None


def _hit_on_segment(segment, other):
    """交点が線分内なら ``(point, t)`` を返す。/ Return ``(point, t)`` for a hit inside a segment.

    返す点は局所パラメータから ``A + t * (B - A)`` で作る。端の近く
    (``t`` が 0/1 から 1e-3 以内)では、相手の直線上にある線分端点へ寄せ、頂点の判定を
    隣の辺と一致させる(片方の辺が断り、もう片方が所有を譲って頂点が消える 1.2.11 途中版の誤りを防ぐ)。
    ``t`` は交点 ``point`` からでなく線分の始点からの差で求める(大きな座標の短い辺では
    ``point`` の桁落ちが頂点の許容 1.6e-8 を超え、外れた直線を頂点や内部の交点とした。RV-01)。
    Returned points are rebuilt as ``A + t * (B - A)`` from the local parameter.
    Hits within 1e-3 of an end may additionally snap to an incident segment endpoint.
    ``t`` is computed relative to the segment start, not from ``point``: at a large
    coordinate offset the cancellation in ``point`` exceeds the vertex tolerance of a
    short edge and turned a missing line into a vertex or interior hit (RV-01).
    """
    t = _segment_hit_parameter(segment, other)
    if t is None:
        return None
    r0, c0, r1, c1 = segment
    point = np.array([r0 + t * (r1 - r0), c0 + t * (c1 - c0)], dtype=np.float64)
    return point, t


def _vertex_index(points, index, t, closed):
    """端点の交点なら輪郭の頂点番号、内部なら None。/ Vertex index for an end hit, else None."""
    if t <= _VERTEX_PARAMETER_TOLERANCE:
        vertex = index
    elif t >= 1.0 - _VERTEX_PARAMETER_TOLERANCE:
        vertex = index + 1
    else:
        return None
    if closed and vertex == len(points) - 1:
        vertex = 0   # 明示的な閉点は始点と同じ頂点 / the closing point is the first vertex
    return vertex


class _FragmentHits:
    """1 つの輪郭 fragment の交点を集め、同じ頂点の交点を 1 点にまとめる。

    Collect one fragment's hits; hits snapped to the same vertex are reported once, in
    encounter order.  Hits away from vertices use the local edge parameter so the
    returned coordinates remain on the accepted edge.
    """

    def __init__(self, out):
        self.out = out
        self.seen = set()

    def add(self, point, vertex=None):
        if vertex is None:
            self.out.append(point)
            return
        # 両輪郭の頂点が重なる時も 1 点にするため、寄せた座標で数える。
        # Key by the snapped coordinates so coincident vertices of both contours merge.
        key = (float(point[0]), float(point[1]))
        if key not in self.seen:
            self.seen.add(key)
            self.out.append(point)


def _snap_to_vertex(points, index, hit, closed):
    """``(point, t)`` を頂点へ寄せて ``(point, key)`` を返す。/ Snap an end hit to its vertex."""
    point, t = hit
    vertex = _vertex_index(points, index, t, closed)
    if vertex is None:
        return point, None
    return np.array([points[vertex, 0], points[vertex, 1]], dtype=np.float64), vertex


def _seg_intersections(a, b):
    # 頂点を通る交点は隣り合う 2 辺から 2 度数えず、入力頂点の座標で 1 点だけ返す
    # (開いた輪郭の内部頂点も同じ)。line・segment・circle の入口も同じ規約。
    # A vertex hit is reported once, at the input vertex, for open and closed contours.
    out = []
    hits = _FragmentHits(out)
    closed_a = _closing_point_repeated(a)
    closed_b = _closing_point_repeated(b)
    for i in range(len(a) - 1):
        s1 = (a[i, 0], a[i, 1], a[i + 1, 0], a[i + 1, 1])
        for j in range(len(b) - 1):
            s2 = (b[j, 0], b[j, 1], b[j + 1, 0], b[j + 1, 1])
            t1 = _segment_hit_parameter(s1, s2)
            if t1 is None:
                continue
            h2 = _hit_on_segment(s2, s1)
            if h2 is None:
                continue
            va = _vertex_index(a, i, t1, closed_a)
            if va is not None:
                hits.add(np.array([a[va, 0], a[va, 1]], dtype=np.float64), ("a", va))
                continue
            point, key = _snap_to_vertex(b, j, h2, closed_b)
            hits.add(point, None if key is None else ("b", key))
    return out


def intersection_contours_xld(contour1, contour2):
    """2 輪郭の交差点(intersection_contours_xld)。

    頂点を通る交点は隣り合う 2 辺から 2 度数えず、fragment ごとに入力頂点の座標で 1 回だけ
    返す(開いた輪郭の内部頂点も同じ)。辺の端から辺の長さの 1.6e-8 以内の交点を頂点とみなす。
    座標は float64 で計算する(float32 の輪郭も同じ座標の float64 と同じ結果)。
    A hit through a vertex is returned once per fragment, at the input vertex's
    coordinates (interior vertices of open contours included); a hit within 1.6e-8 of
    the edge length from an edge end counts as a vertex hit.  Coordinates are computed
    in float64, so float32 contours give the result of the same coordinates in float64.
    """
    out = []
    fragments2 = [_as_float64_points(b) for b in contour2["cs"]]
    for a in contour1["cs"]:
        a = _as_float64_points(a)
        for b in fragments2:
            out.extend(_seg_intersections(a, b))
    return np.asarray(out) if out else np.zeros((0, 2))


def intersection_line_contour_xld(line, contour):
    """直線(2 端点)と輪郭の交差点(intersection_line_contour_xld)。

    頂点を通る交点は隣り合う 2 辺から 2 度数えず、fragment ごとに入力頂点の座標で 1 回だけ
    返す(開いた輪郭の内部頂点も同じ)。辺の端から辺の長さの 1.6e-8 以内の交点を頂点とみなす。
    座標は float64 で計算する(float32 の輪郭も同じ座標の float64 と同じ結果)。
    A hit through a vertex is returned once per fragment, at the input vertex's
    coordinates (interior vertices of open contours included); a hit within 1.6e-8 of
    the edge length from an edge end counts as a vertex hit.  Coordinates are computed
    in float64, so float32 contours give the result of the same coordinates in float64.
    """
    line = _as_float64_values(line)
    out = []
    for a in contour["cs"]:
        a = _as_float64_points(a)
        hits = _FragmentHits(out)
        closed = _closing_point_repeated(a)
        for i in range(len(a) - 1):
            edge = (a[i, 0], a[i, 1], a[i + 1, 0], a[i + 1, 1])
            hit = _hit_on_segment(edge, line)
            if hit is not None:
                hits.add(*_snap_to_vertex(a, i, hit, closed))
    return np.asarray(out) if out else np.zeros((0, 2))


def intersection_segment_contour_xld(seg, contour):
    """線分と輪郭の交差点(intersection_segment_contour_xld)。

    頂点を通る交点は隣り合う 2 辺から 2 度数えず、fragment ごとに入力頂点の座標で 1 回だけ
    返す(開いた輪郭の内部頂点も同じ)。辺の端から辺の長さの 1.6e-8 以内の交点を頂点とみなす。
    座標は float64 で計算する(float32 の輪郭も同じ座標の float64 と同じ結果)。
    A hit through a vertex is returned once per fragment, at the input vertex's
    coordinates (interior vertices of open contours included); a hit within 1.6e-8 of
    the edge length from an edge end counts as a vertex hit.  Coordinates are computed
    in float64, so float32 contours give the result of the same coordinates in float64.
    """
    seg = _as_float64_values(seg)
    out = []
    for a in contour["cs"]:
        a = _as_float64_points(a)
        hits = _FragmentHits(out)
        closed = _closing_point_repeated(a)
        for i in range(len(a) - 1):
            edge = (a[i, 0], a[i, 1], a[i + 1, 0], a[i + 1, 1])
            if _segment_hit_parameter(seg, edge) is None:
                continue
            h2 = _hit_on_segment(edge, seg)
            if h2 is not None:
                hits.add(*_snap_to_vertex(a, i, h2, closed))
    return np.asarray(out) if out else np.zeros((0, 2))


def _segment_circle_hits(segment, center, radius):
    """線分内の円との交点 ``(point, t)``。/ Circle hits inside a segment with their parameter."""
    if _segment_parameter(segment, segment[:2]) is None:
        return []
    out = []
    for point in intersection_line_circle(segment, center, radius):
        t = _segment_parameter(segment, point)
        if -_SEGMENT_PARAMETER_TOLERANCE <= t <= 1.0 + _SEGMENT_PARAMETER_TOLERANCE:
            out.append((point, t))
    return out


def intersection_circle_contour_xld(center, radius, contour):
    """円と輪郭の交差点(intersection_circle_contour_xld)。

    頂点を通る交点は隣り合う 2 辺から 2 度数えず、fragment ごとに入力頂点の座標で 1 回だけ
    返す(開いた輪郭の内部頂点も同じ)。辺の端から辺の長さの 1.6e-8 以内の交点を頂点とみなす。
    座標は float64 で計算する(float32 の輪郭も同じ座標の float64 と同じ結果)。
    A hit through a vertex is returned once per fragment, at the input vertex's
    coordinates (interior vertices of open contours included); a hit within 1.6e-8 of
    the edge length from an edge end counts as a vertex hit.  Coordinates are computed
    in float64, so float32 contours give the result of the same coordinates in float64.
    """
    center = _as_float64_values(center)
    radius = float(radius)
    out = []
    for a in contour["cs"]:
        a = _as_float64_points(a)
        hits = _FragmentHits(out)
        closed = _closing_point_repeated(a)
        for i in range(len(a) - 1):
            edge = (a[i, 0], a[i, 1], a[i + 1, 0], a[i + 1, 1])
            for hit in _segment_circle_hits(edge, center, radius):
                hits.add(*_snap_to_vertex(a, i, hit, closed))
    return np.asarray(out) if out else np.zeros((0, 2))


# ── 輪郭の統合(幾何基準)────────────────────────────────────────────────────── #
def _dir(a):
    d = a[-1] - a[0]
    norm = np.linalg.norm(d)
    return np.divide(d, norm, out=np.zeros_like(d, dtype=float), where=norm > 0.0)


def _endpoints(a):
    return a[0], a[-1]


def union_collinear_contours_xld(contour, max_dist=5.0, max_angle=0.15):
    """共線な輪郭断片を統合(union_collinear_contours_xld)。"""
    cs = [a.copy() for a in contour["cs"]]
    merged = True
    while merged and len(cs) > 1:
        merged = False
        for i in range(len(cs)):
            for j in range(i + 1, len(cs)):
                ang = np.arccos(np.clip(abs(_dir(cs[i]) @ _dir(cs[j])), -1, 1))
                # Keep this order for equal gaps: end-start, end-end,
                # start-end, start-start.  同じ距離ではこの順を契約にする。
                endpoints = [
                    (np.linalg.norm(cs[i][-1] - cs[j][0]), 1, 0),
                    (np.linalg.norm(cs[i][-1] - cs[j][-1]), 1, 1),
                    (np.linalg.norm(cs[i][0] - cs[j][-1]), 0, 1),
                    (np.linalg.norm(cs[i][0] - cs[j][0]), 0, 0),
                ]
                gap, ei, ej = min(endpoints, key=lambda item: item[0])
                if ang < max_angle and gap < max_dist:
                    left, right = cs[i], cs[j]
                    if ei == 1 and ej == 0:
                        joined = np.concatenate([left, right])
                    elif ei == 1 and ej == 1:
                        joined = np.concatenate([left, right[::-1]])
                    elif ei == 0 and ej == 1:
                        joined = np.concatenate([right, left])
                    else:
                        joined = np.concatenate([right[::-1], left])
                    axis = _dir(left)
                    projection_delta = np.diff(joined @ axis)
                    if (projection_delta.size and
                            not (np.all(projection_delta >= -1e-12) or
                                 np.all(projection_delta <= 1e-12))):
                        joined = joined[np.argsort(joined @ axis)]
                    cs[i] = joined; cs.pop(j); merged = True
                    break
            if merged:
                break
    return _contour(contour.get("shape", (256, 256)), cs)


def union_collinear_contours_ext_xld(contour, max_dist=5.0, max_angle=0.15):
    """共線統合(拡張パラメータ版)(union_collinear_contours_ext_xld)。"""
    return union_collinear_contours_xld(contour, max_dist, max_angle)


def union_straight_contours_xld(contour, max_dist=5.0, max_angle=0.15):
    """直線的な輪郭を統合(union_straight_contours_xld)。"""
    return union_collinear_contours_xld(contour, max_dist, max_angle)


def union_cotangential_contours_xld(contour, max_dist=5.0, max_angle=0.2):
    """接線連続な輪郭を統合(union_cotangential_contours_xld)。"""
    return union_collinear_contours_xld(contour, max_dist, max_angle)


def _fit_circle(a):
    A = np.column_stack([a[:, 1], a[:, 0], np.ones(len(a))])
    bb = a[:, 1] ** 2 + a[:, 0] ** 2
    sol, *_ = np.linalg.lstsq(A, bb, rcond=None)
    cx = sol[0] / 2; cy = sol[1] / 2
    r = np.sqrt(max(0.0, sol[2] + cx ** 2 + cy ** 2))
    return np.array([cy, cx]), r


def union_cocircular_contours_xld(contour, max_radius_diff=5.0):
    """共円(同一円上)な輪郭を統合(union_cocircular_contours_xld)。

    Arcs are joined in their measured angular direction, independent of input
    order or reversal.  角度の増減を測って最短の円周側へつなぐため、入力順と向きに依存しない。
    """
    cs = [a.copy() for a in contour["cs"]]
    fits = [_fit_circle(a) if len(a) >= 3 else None for a in cs]
    tau = 2.0 * np.pi

    def candidate(first, second, center):
        first_angles = np.unwrap(np.arctan2(first[:, 0] - center[0],
                                            first[:, 1] - center[1]))
        second_angles = np.unwrap(np.arctan2(second[:, 0] - center[0],
                                             second[:, 1] - center[1]))
        first_direction = np.sign(first_angles[-1] - first_angles[0])
        second_direction = np.sign(second_angles[-1] - second_angles[0])
        if first_direction != 0 and second_direction != 0 and first_direction != second_direction:
            second = second[::-1]
            second_angles = np.unwrap(np.arctan2(second[:, 0] - center[0],
                                                 second[:, 1] - center[1]))
        direction = first_direction if first_direction != 0 else second_direction
        if direction == 0:
            direction = 1.0
        forward_signed = direction * (second_angles[0] - first_angles[-1])
        backward_signed = direction * (first_angles[0] - second_angles[-1])
        if forward_signed < 0.0 and backward_signed < 0.0:
            # Keep an overlap negative instead of turning it into almost a
            # full revolution with modulo arithmetic.  重なりを一周分の隙間にしない。
            if direction * (first_angles[0] - second_angles[0]) <= 0.0:
                return float(forward_signed), np.concatenate([first, second])
            return float(backward_signed), np.concatenate([second, first])
        # Multiplying by the measured direction is essential for clockwise arcs.
        # 測定した向きを掛けてから mod を取り、時計回りでも隙間の側を誤らない。
        forward_gap = (direction * (second_angles[0] - first_angles[-1])) % tau
        backward_gap = (direction * (first_angles[0] - second_angles[-1])) % tau
        if forward_gap <= backward_gap:
            return float(forward_gap), np.concatenate([first, second])
        return float(backward_gap), np.concatenate([second, first])

    while len(cs) > 1:
        best = None
        for i in range(len(cs)):
            for j in range(i + 1, len(cs)):
                if len(cs[i]) < 3 or len(cs[j]) < 3:
                    continue
                ci, ri = fits[i]; cj, rj = fits[j]
                if abs(ri - rj) >= max_radius_diff or np.linalg.norm(ci - cj) >= max_radius_diff:
                    continue
                gap, joined = candidate(cs[i], cs[j], ci)
                key = (gap, i, j)
                if best is None or key < best[0]:
                    best = (key, i, j, joined)
        if best is None:
            break
        _, i, j, joined = best
        cs[i] = joined
        fits[i] = _fit_circle(joined)
        cs.pop(j); fits.pop(j)
    return _contour(contour.get("shape", (256, 256)), cs)


# ── parallels / segment / NURBS ─────────────────────────────────────────────── #
def gen_parallels_xld(contour, distance=5.0):
    """各輪郭に平行なオフセット輪郭を生成(gen_parallels_xld)。"""
    out = []
    for a in contour["cs"]:
        a = np.asarray(a, dtype=np.float64).reshape(-1, 2)
        closed = _closing_point_repeated(a)
        points = a[:-1] if closed else a
        if closed and len(points) == 1:
            d = np.zeros_like(points)
        elif closed:
            d = np.empty_like(points)
            d[1:-1] = points[2:] - points[:-2]
            d[0] = points[1] - points[-1]
            d[-1] = points[0] - points[-2]
        else:
            d = np.gradient(points, axis=0)
        # ★1.0 前の修正 2026-11-05 abs-floor: 以前は接線の長さに + 1e-12。座標 1e-6 の輪郭ではオフセットが相対 1e-6 ずれた。
        #   床なしで割り、接線が 0 の点(重なった点)は以前どおりオフセット 0。
        norm = np.hypot(d[:, 0], d[:, 1])[:, None]
        nvec = np.divide(np.column_stack([-d[:, 1], d[:, 0]]), norm,
                         out=np.zeros_like(points, dtype=float), where=norm > 0.0)
        if closed:
            plus = np.empty_like(a)
            minus = np.empty_like(a)
            np.multiply(nvec, distance, out=plus[:-1])
            np.multiply(nvec, -distance, out=minus[:-1])
            plus[:-1] += points
            minus[:-1] += points
            plus[-1] = plus[0]
            minus[-1] = minus[0]
        else:
            plus = points + distance * nvec
            minus = points - distance * nvec
        out.extend([plus, minus])
    return _contour(contour.get("shape", (256, 256)), out)


def mod_parallels_xld(contour, distance=5.0):
    """平行輪郭の生成(パラメータ変更版)(mod_parallels_xld)。"""
    return gen_parallels_xld(contour, distance)


def max_parallels_xld(contour, distance=5.0):
    """最大距離までの平行輪郭群(max_parallels_xld)。"""
    return gen_parallels_xld(contour, distance)


def segment_contours_xld(contour, max_line_dist=2.0):
    """輪郭を直線分に分割(segment_contours_xld)。"""
    polys = get_polygon_xld(contour, max_line_dist)
    out = []
    for poly in polys:
        for i in range(len(poly) - 1):
            out.append(np.vstack([poly[i], poly[i + 1]]))
    return _contour(contour.get("shape", (256, 256)), out)
