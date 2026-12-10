"""XLD 輪郭の追加演算: 多角形ブール・交差・幾何統合・parallels
(HALCON "Contours"/"XLD" chapter genuine 続き, numpy).

contours_xld のヘルパ(_contour/_rasterize/get_polygon_xld/*_closed_contours_xld)を再利用。
"""
from __future__ import annotations


import numpy as np

from contours_xld import (_closed_contours_to_mask, _closing_point_repeated, _contour,
                          _require_closed_contours, get_polygon_xld,
                          union2_closed_contours_xld, intersection_closed_contours_xld,
                          difference_closed_contours_xld, symm_difference_closed_contours_xld)
from tools_geom import (intersection_segments, intersection_segment_line,
                        intersection_segment_circle)


# ── 多角形ブール(closed polygons)= 閉輪郭ブールに委譲 ──────────────────────── #
def union2_closed_polygons_xld(c1, c2):
    """2 閉多角形の和。開いた fragment は ``ValueError``。

    Union of explicitly closed polygons; open fragments raise ``ValueError``.
    """
    _require_closed_contours(c1, "union2_closed_polygons_xld")
    _require_closed_contours(c2, "union2_closed_polygons_xld")
    return union2_closed_contours_xld(c1, c2)


def intersection_closed_polygons_xld(c1, c2):
    """2 閉多角形の積。開いた fragment は ``ValueError``。

    Intersection of explicitly closed polygons; open fragments raise ``ValueError``.
    """
    _require_closed_contours(c1, "intersection_closed_polygons_xld")
    _require_closed_contours(c2, "intersection_closed_polygons_xld")
    return intersection_closed_contours_xld(c1, c2)


def difference_closed_polygons_xld(c1, c2):
    """2 閉多角形の差。開いた fragment は ``ValueError``。

    Difference of explicitly closed polygons; open fragments raise ``ValueError``.
    """
    _require_closed_contours(c1, "difference_closed_polygons_xld")
    _require_closed_contours(c2, "difference_closed_polygons_xld")
    return difference_closed_contours_xld(c1, c2)


def symm_difference_closed_polygons_xld(c1, c2):
    """2 閉多角形の対称差。開いた fragment は ``ValueError``。

    Symmetric difference of explicitly closed polygons; open fragments raise ``ValueError``.
    """
    _require_closed_contours(c1, "symm_difference_closed_polygons_xld")
    _require_closed_contours(c2, "symm_difference_closed_polygons_xld")
    return symm_difference_closed_contours_xld(c1, c2)


def intersection_region_contour_xld(region, contour):
    """領域と明示的な閉輪郭の交差。開輪郭は ``ValueError``。

    Intersect a region with explicitly closed contours; open fragments raise ``ValueError``.
    """
    shape = contour.get("shape", np.asarray(region).shape)
    m = _closed_contours_to_mask(contour, shape, "intersection_region_contour_xld")
    return np.asarray(region, bool) & m


# ── 輪郭交差(接触点)─────────────────────────────────────────────────────────── #
def _same_point(a, b):
    """座標尺度の丸め誤差内で 2 点が同じか。/ Same point at coordinate precision."""
    scale = max(abs(float(a[0])), abs(float(a[1])), abs(float(b[0])), abs(float(b[1])))
    tolerance = 64.0 * np.finfo(np.float64).eps * scale
    return abs(float(a[0]) - float(b[0])) <= tolerance and \
        abs(float(a[1]) - float(b[1])) <= tolerance


def _owned_by_segment(points, index, point, closed):
    """共有頂点を次の辺だけに所有させる。/ Give a shared vertex to the next edge only."""
    has_next = index + 1 < len(points) - 1 or closed
    return not (has_next and _same_point(point, points[index + 1]))


def _seg_intersections(a, b):
    out = []
    closed_a = _closing_point_repeated(a)
    closed_b = _closing_point_repeated(b)
    for i in range(len(a) - 1):
        for j in range(len(b) - 1):
            p = intersection_segments((a[i, 0], a[i, 1], a[i + 1, 0], a[i + 1, 1]),
                                      (b[j, 0], b[j, 1], b[j + 1, 0], b[j + 1, 1]))
            if (p is not None
                    and (not closed_a or _owned_by_segment(a, i, p, True))
                    and (not closed_b or _owned_by_segment(b, j, p, True))):
                out.append(p)
    return out


def intersection_contours_xld(contour1, contour2):
    """2 輪郭の交差点を返す(intersection_contours_xld)。"""
    out = []
    for a in contour1["cs"]:
        for b in contour2["cs"]:
            out.extend(_seg_intersections(a, b))
    return np.asarray(out) if out else np.zeros((0, 2))


def intersection_line_contour_xld(line, contour):
    """直線(2 端点)と輪郭の交差点(intersection_line_contour_xld)。"""
    out = []
    for a in contour["cs"]:
        closed = _closing_point_repeated(a)
        for i in range(len(a) - 1):
            p = intersection_segment_line((a[i, 0], a[i, 1], a[i + 1, 0], a[i + 1, 1]), line)
            if p is not None and (not closed or _owned_by_segment(a, i, p, True)):
                out.append(p)
    return np.asarray(out) if out else np.zeros((0, 2))


def intersection_segment_contour_xld(seg, contour):
    """線分と輪郭の交差点(intersection_segment_contour_xld)。"""
    out = []
    for a in contour["cs"]:
        closed = _closing_point_repeated(a)
        for i in range(len(a) - 1):
            p = intersection_segments(seg, (a[i, 0], a[i, 1], a[i + 1, 0], a[i + 1, 1]))
            if p is not None and (not closed or _owned_by_segment(a, i, p, True)):
                out.append(p)
    return np.asarray(out) if out else np.zeros((0, 2))


def intersection_circle_contour_xld(center, radius, contour):
    """円と輪郭の交差点(intersection_circle_contour_xld)。"""
    out = []
    for a in contour["cs"]:
        closed = _closing_point_repeated(a)
        for i in range(len(a) - 1):
            points = intersection_segment_circle(
                (a[i, 0], a[i, 1], a[i + 1, 0], a[i + 1, 1]), center, radius)
            if closed:
                points = [point for point in points
                          if _owned_by_segment(a, i, point, True)]
            out.extend(points)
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
