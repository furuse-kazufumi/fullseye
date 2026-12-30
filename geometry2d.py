"""2D/3D 幾何プリミティブ演算(HALCON "Tools" chapter の genuine core, numpy).

点/直線/線分/円の距離・角度・交点。metrology の基盤。HALCON 慣例で点は (row, col)、
直線・線分は 2 点 (row1,col1,row2,col2)。純粋な解析幾何=曖昧さのない genuine 実装。
"""
from __future__ import annotations

import math
import warnings
from fractions import Fraction
from numbers import Rational

import numpy as np

import predicates


def _exact_coordinate(value):
    """座標を丸めずに有理数として扱う / Represent a coordinate as a rational without rounding."""
    if isinstance(value, (float, np.floating)):
        return Fraction(*value.as_integer_ratio())
    return Fraction(value.item() if isinstance(value, np.generic) else value)


def _coordinate_delta(end, start):
    """局所差を求めてから倍精度化する / Subtract local coordinates before rounding to double."""
    if type(end) is float and type(start) is float:
        return end - start
    if isinstance(end, np.integer):
        end = int(end)
    if isinstance(start, np.integer):
        start = int(start)
    if isinstance(end, Rational) and isinstance(start, Rational):
        return float(end - start)
    if isinstance(end, Rational) or isinstance(start, Rational):
        real = start if isinstance(end, Rational) else end
        if isinstance(real, (float, np.floating)) and np.isfinite(real):
            exact = _exact_coordinate(real)
            return float(end - exact if real is start else exact - start)
    return float(end) - float(start)


def distance_pp(row1, col1, row2, col2) -> float:
    """2 点間の距離(distance_pp)。"""
    return math.hypot(_coordinate_delta(row2, row1), _coordinate_delta(col2, col1))


def _line_ab(r1, c1, r2, c2):
    """2 点を通る直線 a*col + b*row + c = 0 の (a,b,c)(正規化)。2 点が一致すれば ValueError。"""
    # ★2026-11-05 敵対的検証 N1: 長さ・長さ² に固定の 1e-12 を足していた。座標 1e-6 の図形では
    # 床が本体と同じ桁になり、線分外の交点を返す・2 円の交点が 1 個・Plücker 距離が半分になった。
    # 床は外し、退化(長さ 0)は明示的に扱う。
    a = _coordinate_delta(r2, r1)
    b = _coordinate_delta(c1, c2)
    c = -(a * float(c1) + b * float(r1))
    n = float(np.hypot(a, b))
    if not n > 0.0:
        raise ValueError("the line's two points coincide; no line is defined")
    return a / n, b / n, c / n


def distance_pl(row, col, r1, c1, r2, c2) -> float:
    """点から(無限)直線までの垂直距離(distance_pl)。"""
    dr, dc = _coordinate_delta(r2, r1), _coordinate_delta(c2, c1)
    length = math.hypot(dr, dc)
    if not length > 0.0:
        raise ValueError("the line's two points coincide; no line is defined")
    pr, pc = _coordinate_delta(row, r1), _coordinate_delta(col, c1)
    if (pr == 0.0 and pc == 0.0) or (pr == dr and pc == dc):
        return 0.0
    # 始点からの差で残差を測り、絶対座標の項どうしを相殺させない。
    # Measure the residual from the start point; do not cancel absolute terms.
    unit_dr, unit_dc = dr / length, dc / length
    left, right = unit_dr * pc, unit_dc * pr
    residual = abs(left - right)
    if residual < 1e-5 * abs(left):
        # ほぼ共線なら従来の丸めを保つ / Preserve the original rounding near collinearity.
        length = float(np.hypot(dr, dc))
        return abs((dr / length) * pc - (dc / length) * pr)
    return residual


def projection_pl(row, col, r1, c1, r2, c2):
    """点を直線へ正射影した足を返す(projection_pl)。"""
    A = np.array([r1, c1], float)
    rel = np.array([_coordinate_delta(row, r1), _coordinate_delta(col, c1)])
    d = np.array([_coordinate_delta(r2, r1), _coordinate_delta(c2, c1)])
    n = float(np.hypot(*d))
    if not n > 0.0:
        raise ValueError("projection_pl: the line's two points coincide")
    d = d / n
    return A + np.dot(rel, d) * d


def distance_ps(row, col, r1, c1, r2, c2) -> float:
    """点から線分までの距離(distance_ps)。"""
    p = np.array([row, col], float)
    A, B = np.array([r1, c1], float), np.array([r2, c2], float)
    ab = B - A
    ab2 = float(np.dot(ab, ab))
    # 長さ 0 の線分は点 A(以前の + 1e-12 は座標 1e-6 で足を線分の外へ押し出した)。
    t = float(np.clip(np.dot(p - A, ab) / ab2, 0, 1)) if ab2 > 0.0 else 0.0
    return float(np.hypot(*(p - (A + t * ab))))


def _line_side(point, line_start, line_end) -> int:
    """直線に対する点の向きを安定に返す。/ Return a robust point-versus-line sign."""
    side = predicates.orient2d(line_start, line_end, point)
    # The fast predicate can underflow both products to zero at subnormal scales.
    # 高速判定の積がともに 0 へアンダーフローした場合だけ厳密符号で確定する。
    return predicates.orient2d_exact(line_start, line_end, point) if side == 0 else side


def _on_segment(a, b, p) -> bool:
    """Return whether the collinear point p lies on the closed segment a--b."""
    return (min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and
            min(a[1], b[1]) <= p[1] <= max(a[1], b[1]))


def _segments_intersect(a, b, c, d) -> bool:
    """Return whether two finite segments intersect, including endpoints."""
    o1 = predicates.orient2d(a, b, c)
    o2 = predicates.orient2d(a, b, d)
    o3 = predicates.orient2d(c, d, a)
    o4 = predicates.orient2d(c, d, b)
    if o1 == 0 and _on_segment(a, b, c):
        return True
    if o2 == 0 and _on_segment(a, b, d):
        return True
    if o3 == 0 and _on_segment(c, d, a):
        return True
    if o4 == 0 and _on_segment(c, d, b):
        return True
    return o1 != o2 and o3 != o4


def distance_ss(a1, b1, a2, b2, a3, b3, a4, b4) -> float:
    """2 線分間の最小距離(distance_ss)。"""
    points = np.asarray([a1, b1, a2, b2, a3, b3, a4, b4], dtype=float)
    if not np.isfinite(points).all():
        return float("nan")
    first = np.array([a1, b1], dtype=float)
    second = np.array([a2, b2], dtype=float)
    third = np.array([a3, b3], dtype=float)
    fourth = np.array([a4, b4], dtype=float)
    if _segments_intersect(first, second, third, fourth):
        return 0.0
    return float(min(
        distance_ps(a1, b1, a3, b3, a4, b4),
        distance_ps(a2, b2, a3, b3, a4, b4),
        distance_ps(a3, b3, a1, b1, a2, b2),
        distance_ps(a4, b4, a1, b1, a2, b2),
    ))


def distance_sl(a1, b1, a2, b2, r1, c1, r2, c2) -> float:
    """線分から直線までの最小距離(distance_sl)。交差または接触なら 0。"""
    coords = (r1, c1, r2, c2, a1, b1, a2, b2)
    values = np.asarray(coords, dtype=float)
    # Check finiteness before validating the line.  Non-finite input is a
    # documented NaN result; only finite coincident line points are invalid.
    # 非有限値は直線の退化検査より先に扱い、有限の一致点だけを拒否する。
    if not np.isfinite(values).all():
        return float("nan")
    _line_ab(r1, c1, r2, c2)  # validate the finite line before robust side tests
    if any((int(x) if isinstance(x, np.integer) else x) != float(y) for x, y in zip(coords, values)):
        # 丸めで交差判定が変わり得る / Preserve the orientation of coordinates that round in binary64.
        r, c, er, ec, ar, ac, br, bc = map(_exact_coordinate, coords)
        dr, dc = er - r, ec - c
        det_a = dr * (ac - c) - dc * (ar - r)
        det_b = dr * (bc - c) - dc * (br - r)
        side_a, side_b = (det_a > 0) - (det_a < 0), (det_b > 0) - (det_b < 0)
    else:
        line_a, line_b, seg_a, seg_b = values.reshape(4, 2)
        side_a = _line_side(seg_a, line_a, line_b)
        side_b = _line_side(seg_b, line_a, line_b)
    if side_a == 0 or side_b == 0 or side_a != side_b:
        return 0.0
    return float(min(distance_pl(a1, b1, r1, c1, r2, c2),
                     distance_pl(a2, b2, r1, c1, r2, c2)))


def angle_lx(r1, c1, r2, c2) -> float:
    """直線と x(列)軸の角 [rad] / Angle from the positive column axis in radians.

    一致点では警告して従来の数値を返す / Coincident endpoints warn and retain the legacy angle.
    """
    kind = type(r1)
    if (kind is float or kind is int) and kind is type(r2) is type(c1) is type(c2):
        dr, dc = r2 - r1, c2 - c1
    elif kind is np.float64 and kind is type(r2) is type(c1) is type(c2):
        dr, dc = float(r2) - float(r1), float(c2) - float(c1)
    else:
        dr, dc = _coordinate_delta(r2, r1), _coordinate_delta(c2, c1)
    if not (dr or dc):
        warnings.warn("angle_lx: coincident endpoints have no direction. The angle is a "
                      "compatibility value.", FutureWarning, stacklevel=2)
    return math.atan2(dr, dc)


def angle_ll(ra1, ca1, rb1, cb1, ra2, ca2, rb2, cb2) -> float:
    """2 直線の鋭角 [rad] / Smaller angle between two lines in radians.

    一致点で定義された直線があれば警告する / Coincident endpoints warn and retain the legacy angle.
    """
    dr1, dc1 = _coordinate_delta(rb1, ra1), _coordinate_delta(cb1, ca1)
    dr2, dc2 = _coordinate_delta(rb2, ra2), _coordinate_delta(cb2, ca2)
    if dr1 == dc1 == 0.0 or dr2 == dc2 == 0.0:
        warnings.warn("angle_ll: coincident endpoints have no direction. The angle is a "
                      "compatibility value.", FutureWarning, stacklevel=2)
    a1 = math.atan2(dr1, dc1)
    a2 = math.atan2(dr2, dc2)
    d = (a2 - a1) % np.pi
    acute = d if d <= np.pi / 2 else np.pi - d
    if acute < 1e-5:
        # 平行に近いと差の桁が減る / Retain the original arctangent rounding for nearly parallel lines.
        a1 = float(np.arctan2(dr1, dc1))
        a2 = float(np.arctan2(dr2, dc2))
        d = (a2 - a1) % np.pi
        acute = d if d <= np.pi / 2 else np.pi - d
    return float(acute)


def intersection_lines(ra1, ca1, rb1, cb1, ra2, ca2, rb2, cb2):
    """2 直線の交点 (row, col) を返す(平行・2 点が一致する直線なら None、intersection_lines)。"""
    try:
        a1, b1, c1 = _line_ab(ra1, ca1, rb1, cb1)
        a2, b2, c2 = _line_ab(ra2, ca2, rb2, cb2)
    except ValueError:
        return None
    M = np.array([[b1, a1], [b2, a2]])                    # [row, col] 係数
    det = np.linalg.det(M)
    if abs(det) < 1e-12:
        return None
    row, col = np.linalg.solve(M, [-c1, -c2])
    return np.array([row, col])


def intersection_circles(row1, col1, r1, row2, col2, r2):
    """2 円の交点(0/1/2 点)を返す(intersection_circles)。"""
    dr, dc = _coordinate_delta(row2, row1), _coordinate_delta(col2, col1)
    d = np.hypot(dr, dc)
    r1, r2 = float(r1), float(r2)
    # 同心・接する判定は半径に対する相対量(2026-11-05 敵対的検証 N1: 以前は d < 1e-12・
    # h² <= 1e-12 の絶対量で、半径 1e-6 の 2 円の交点 2 個を 1 個にしていた)。
    rmax = max(abs(r1), abs(r2))
    if d > r1 + r2 or d < abs(r1 - r2) or d <= 1e-12 * rmax or d == 0:
        return []
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h2 = r1 * r1 - a * a
    ux, uy = dr / d, dc / d
    mx, my = row1 + a * ux, col1 + a * uy
    if h2 <= 1e-12 * rmax * rmax:
        return [np.array([mx, my])]
    h = np.sqrt(h2)
    return [np.array([mx + h * uy, my - h * ux]), np.array([mx - h * uy, my + h * ux])]


def get_points_ellipse(row, col, phi, ra, rb, n: int = 60) -> np.ndarray:
    """楕円周上の n 点を返す(get_points_ellipse)。"""
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    x, y = ra * np.cos(t), rb * np.sin(t)
    cp, sp = np.cos(phi), np.sin(phi)
    return np.column_stack([row + x * sp + y * cp, col + x * cp - y * sp])


def distance_point_line(px, py, pz, lx, ly, lz, dx, dy, dz) -> float:
    """3D 点から直線(点 l + 方向 d)までの距離(distance_point_line)。"""
    p = np.array([px, py, pz], float)
    l = np.array([lx, ly, lz], float)
    d = np.array([dx, dy, dz], float)
    n = float(np.linalg.norm(d))
    if not n > 0.0:
        raise ValueError("distance_point_line: the direction vector is zero")
    d = d / n
    return float(np.linalg.norm(np.cross(p - l, d)))


# ── contour/region 距離(Tools 続き)──────────────────────────────────────────── #
# 空の入力との距離は inf(0.0 だと「接触」と区別できない)。mosaic.distance_rr_min_dil・realrun.min_distance と同じ。
# The distance to an empty contour or region is inf: 0.0 would read as contact.
def _cs_pts(v):
    if isinstance(v, dict):
        cs = v.get("cs", [])
        return np.concatenate([np.asarray(c, float) for c in cs], 0) if cs else np.zeros((0, 2))
    return np.asarray(v, float).reshape(-1, 2)


def _cs_segments(v):
    """contour の全線分の始点と終点 (S,2), (S,2)。fragment 同士は繋がない。1 点だけの fragment は長さ 0。"""
    parts = [np.asarray(c, float) for c in v.get("cs", [])] if isinstance(v, dict) else [_cs_pts(v)]
    parts = [p for p in parts if len(p)]
    return (np.concatenate([p[:-1] if len(p) > 1 else p for p in parts], 0),
            np.concatenate([p[1:] if len(p) > 1 else p for p in parts], 0))


def _pieces(p0, p1):
    """線分を平均の 2 倍以下の長さに刻む: (中心 (P,2), 元の線分の番号 (P,), 最大の半長)。

    刻まないと、長い辺が 1 本あるだけで探索半径が全体を覆い、全組を調べることになる。
    片の数は線分の数の 1.5 倍以下。"""
    length = np.hypot(*(p1 - p0).T)
    step = 2.0 * float(length.mean())
    k = np.maximum(1, np.ceil(length / step)).astype(np.intp) if step > 0.0 else np.ones(len(p0), np.intp)
    parent = np.repeat(np.arange(len(p0)), k)
    t = (np.arange(len(parent)) - np.repeat(np.cumsum(k) - k, k) + 0.5) / k[parent]
    return p0[parent] + t[:, None] * (p1 - p0)[parent], parent, 0.5 * float((length / k).max())


def _near_pairs(points, radius, tree, parent, half):
    """``points[i]`` から ``radius[i]`` 以内に来うる線分 j の組 (i, j) を小分けに返す(取りこぼし無し)。"""
    reach = (radius + half) * (1.0 + 1e-9) + 1e-9 * float(np.abs(points).max())
    for k in range(0, len(points), 256):
        hits = tree.query_ball_point(points[k:k + 256], reach[k:k + 256])
        i = np.repeat(np.arange(k, k + len(hits)), [len(h) for h in hits])
        yield i, parent[np.concatenate([np.asarray(h, dtype=np.intp) for h in hits])]


def _points_to_contour(a, contour, only_min=False):
    """各点から contour の **線分** までの最短距離 (N,) と、その足 (N,2)。

    ``only_min``: 全点の最小だけが要るとき。最小になりえない点は頂点までの距離(上限)のまま返す。"""
    from scipy.spatial import cKDTree
    p0, p1 = _cs_segments(contour)
    b = _cs_pts(contour)
    best, near = cKDTree(b).query(a, k=1)              # 頂点までの距離 = 上限
    foot = b[near].copy()
    d = p1 - p0
    dd = np.einsum("ij,ij->i", d, d)
    centre, parent, half = _pieces(p0, p1)
    tree = cKDTree(centre)
    # 片の中心までの距離も線分までの距離の上限。長い辺の途中の点で探索半径を縮める。
    to_centre = tree.query(a, k=1)[0]
    bound = np.minimum(best, to_centre)
    pick = np.arange(len(a))
    if only_min:                                       # 線分までの距離 >= 片の中心までの距離 - half
        top = float(bound.min())
        pick = np.flatnonzero(to_centre <= (top + half) * (1.0 + 1e-9) + 1e-9 * float(np.abs(a).max()))
    for m, j in _near_pairs(a[pick], bound[pick], tree, parent, half):
        i = pick[m]
        t = np.einsum("ij,ij->i", a[i] - p0[j], d[j])
        inside = (t > 0) & (t < dd[j])                 # 端に落ちる足は頂点なので計算済み
        i, j, t = i[inside], j[inside], t[inside]
        q = p0[j] + (t / dd[j])[:, None] * d[j]
        dist = np.hypot(*(a[i] - q).T)
        order = np.lexsort((-dist, i))                 # 点ごとに最小を最後に書く
        i, q, dist = i[order], q[order], dist[order]
        last = np.append(i[1:] != i[:-1], True) if len(i) else np.zeros(0, bool)
        i, q, dist = i[last], q[last], dist[last]
        better = dist < best[i]
        best[i[better]] = dist[better]
        foot[i[better]] = q[better]
    return best, foot


def _contour_crossing(contour1, contour2):
    """2 contour の線分どうしが互いの内部で交差していれば、その 1 点。無ければ None。"""
    a0, a1 = _cs_segments(contour1)
    b0, b1 = _cs_segments(contour2)
    mid, par_a, half_a = _pieces(a0, a1)
    centre, par_b, half_b = _pieces(b0, b1)

    def side(o, d, p):
        return d[:, 0] * (p[:, 1] - o[:, 1]) - d[:, 1] * (p[:, 0] - o[:, 0])
    from scipy.spatial import cKDTree
    tree = cKDTree(centre)
    close = tree.query(mid, k=1)[0] <= (half_a + half_b) * (1.0 + 1e-9) + 1e-9 * float(np.abs(mid).max())
    if not close.any():
        return None
    mid, par_a = mid[close], par_a[close]
    for m, j in _near_pairs(mid, np.full(len(mid), half_a), tree, par_b, half_b):
        i = par_a[m]
        da, db = a1[i] - a0[i], b1[j] - b0[j]
        s0, s1 = side(b0[j], db, a0[i]), side(b0[j], db, a1[i])
        t0, t1 = side(a0[i], da, b0[j]), side(a0[i], da, b1[j])
        hit = np.flatnonzero((np.sign(s0) * np.sign(s1) < 0) & (np.sign(t0) * np.sign(t1) < 0))
        if len(hit):
            k = hit[0]
            return a0[i[k]] + s0[k] / (s0[k] - s1[k]) * da[k]
    return None


def distance_cc_min(contour1, contour2) -> float:
    """2 contour 間の最小点間距離(distance_cc_min)。

    **頂点どうし**の距離で、辺の途中は見ない。輪郭(線分)どうしの最小距離は
    ``distance_cc_min_points``。"""
    from scipy.spatial import cKDTree
    a, b = _cs_pts(contour1), _cs_pts(contour2)
    if len(a) == 0 or len(b) == 0:
        return np.inf
    return float(cKDTree(b).query(a, k=1)[0].min())


def distance_cc(contour1, contour2) -> float:
    """2 contour 間の平均点間距離(distance_cc)。"""
    from scipy.spatial import cKDTree
    a, b = _cs_pts(contour1), _cs_pts(contour2)
    if len(a) == 0 or len(b) == 0:
        return np.inf
    return float(cKDTree(b).query(a, k=1)[0].mean())


def distance_contours_xld(contour_from, contour_to, mode: str = "point_to_point") -> float:
    """contour_from の各点から contour_to への最大距離(distance_contours_xld)。

    ``mode="point_to_point"``(既定、HALCON の Mode の既定と同じ)は contour_to の **頂点** まで、
    ``"point_to_segment"`` は **折れ線**(頂点の間の線分)までの距離。頂点の疎な輪郭では値が大きく違う。
    ``(N,2)`` 配列は 1 本の折れ線、``dict["cs"]`` の fragment 同士は繋がない。"""
    from scipy.spatial import cKDTree
    if mode not in ("point_to_point", "point_to_segment"):
        raise ValueError("distance_contours_xld: mode must be 'point_to_point' or "
                         f"'point_to_segment', got {mode!r}")
    a, b = _cs_pts(contour_from), _cs_pts(contour_to)
    if len(a) == 0 or len(b) == 0:
        return np.inf
    if mode == "point_to_segment":
        return float(_points_to_contour(a, contour_to)[0].max())
    return float(cKDTree(b).query(a, k=1)[0].max())


def distance_rr_min(region1, region2) -> float:
    """2 region(二値マスク)間の最小画素距離(distance_rr_min)。"""
    from scipy import ndimage
    r1 = np.asarray(region1) > 0.5
    r2 = np.asarray(region2) > 0.5
    if not r1.any() or not r2.any():
        return np.inf
    dt = ndimage.distance_transform_edt(~r2)
    return float(dt[r1].min())


def area_intersection_rectangle2(row1, col1, phi1, l1a, l1b,
                                 row2, col2, phi2, l2a, l2b, n: int = 60,
                                 method: str = "exact") -> float:
    """Return the intersection area of two oriented rectangles.

    ``method="exact"`` (the default) translates the rectangles to their common
    midpoint, normalizes all lengths by the largest half-side, then clips the
    two convex polygons.  Its inside tolerance is eight floating-point ulps
    relative to the edge and point distances; an exact separating-axis test
    still makes edge/corner contact and every representable positive gap have
    area zero.  Containment is evaluated analytically, so nested rectangles
    retain the smaller area down to the floating-point range.  The final area
    is multiplied in two guarded steps; it is zero or infinity only when the
    mathematical result is outside the binary64 range.
    Crossing needles whose normalized thickness is below one ulp remain a
    precision limit and may return zero even when their exact overlap is
    positive; analytic containment does not have this limitation.
    ``method="grid"`` is a selectable sampling approximation.  For identical
    half-side-one squares at angle pi/4 its measured absolute error is 0.13333
    at ``n=60`` and 0.01333 at ``n=600``.  Touching edges and zero half-lengths
    have area zero.
    """
    if method not in {"grid", "exact"}:
        raise ValueError("method must be 'grid' or 'exact'")

    values = (row1, col1, phi1, l1a, l1b,
              row2, col2, phi2, l2a, l2b)
    if not all(np.isfinite(value) for value in values):
        from fslib import FsValueError
        raise FsValueError("area_intersection_rectangle2: non-finite input")

    def vertices(r, c, phi, la, lb):
        cp, sp = np.cos(phi), np.sin(phi)
        # Counter-clockwise (x=column, y=row).
        u, v = np.array([cp, sp]), np.array([-sp, cp])
        centre = np.array([c, r])
        return [centre + sx * la * u + sy * lb * v
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    if method == "exact":
        if min(l1a, l1b, l2a, l2b) <= 0:
            return 0.0

        # Subtract before constructing vertices: centre +/- half-side loses the
        # half-side outright when a perfectly ordinary rectangle is far away.
        origin_row = 0.5 * row1 + 0.5 * row2
        origin_col = 0.5 * col1 + 0.5 * col2
        row_delta = _coordinate_delta(row2, row1)
        col_delta = _coordinate_delta(col2, col1)
        if np.isfinite(row_delta):
            r1, r2 = -0.5 * row_delta, 0.5 * row_delta
        else:
            r1, r2 = row1 - origin_row, row2 - origin_row
        if np.isfinite(col_delta):
            c1, c2 = -0.5 * col_delta, 0.5 * col_delta
        else:
            c1, c2 = col1 - origin_col, col2 - origin_col

        # Overflow-safe circumcircle rejection.  Scaling by the largest item
        # keeps both the centre separation and radii finite.
        sep_scale = max(abs(r1), abs(c1), abs(r2), abs(c2),
                        l1a, l1b, l2a, l2b)
        sr1, sc1, sr2, sc2 = (r1 / sep_scale, c1 / sep_scale,
                              r2 / sep_scale, c2 / sep_scale)
        distance = float(np.hypot(sr2 - sr1, sc2 - sc1))
        radii = (float(np.hypot(l1a / sep_scale, l1b / sep_scale)) +
                 float(np.hypot(l2a / sep_scale, l2b / sep_scale)))
        if distance > radii:
            return 0.0

        length_scale = max(l1a, l1b, l2a, l2b)
        exact_args = (r1 / length_scale, c1 / length_scale,
                      phi1, l1a / length_scale, l1b / length_scale,
                      r2 / length_scale, c2 / length_scale,
                      phi2, l2a / length_scale, l2b / length_scale)

        def axes(phi):
            cp, sp = float(np.cos(phi)), float(np.sin(phi))
            return (np.array([cp, sp]), np.array([-sp, cp]))

        centre1 = np.array([exact_args[1], exact_args[0]])
        centre2 = np.array([exact_args[6], exact_args[5]])
        axes1, axes2 = axes(phi1), axes(phi2)
        delta = centre2 - centre1

        def radius_on(axis, rect_axes, la, lb):
            return la * abs(float(np.dot(axis, rect_axes[0]))) + \
                   lb * abs(float(np.dot(axis, rect_axes[1])))

        # The four rectangle normals form an exact separating-axis test.
        for axis in axes1 + axes2:
            reach1 = radius_on(axis, axes1, exact_args[3], exact_args[4])
            reach2 = radius_on(axis, axes2, exact_args[8], exact_args[9])
            if abs(float(np.dot(delta, axis))) >= reach1 + reach2:
                return 0.0

        def contains(host_centre, host_axes, ha, hb,
                     inner_centre, inner_axes, ia, ib):
            d = inner_centre - host_centre
            return all(abs(float(np.dot(d, axis))) +
                       radius_on(axis, inner_axes, ia, ib) <= half
                       for axis, half in zip(host_axes, (ha, hb)))

        def restore_area(area_normalized):
            # This order avoids forming S**2, which can overflow or underflow
            # even when the final result is representable.
            with np.errstate(over="ignore", under="ignore"):
                return float((area_normalized * length_scale) * length_scale)

        if contains(centre1, axes1, exact_args[3], exact_args[4],
                    centre2, axes2, exact_args[8], exact_args[9]):
            with np.errstate(over="ignore", under="ignore"):
                return float((4.0 * min(l2a, l2b)) * max(l2a, l2b))
        if contains(centre2, axes2, exact_args[8], exact_args[9],
                    centre1, axes1, exact_args[3], exact_args[4]):
            with np.errstate(over="ignore", under="ignore"):
                return float((4.0 * min(l1a, l1b)) * max(l1a, l1b))

        # Parallel rectangles have a closed-form interval intersection.  Apart
        # from being faster, this preserves very shallow representable overlap
        # without polygon-coordinate cancellation.
        if phi1 == phi2:
            cp, sp = float(np.cos(phi1)), float(np.sin(phi1))
            dc, dr = col_delta, row_delta
            du = dc * cp + dr * sp
            dv = -dc * sp + dr * cp
            overlap_u = max(0.0, min(l1a, du + l2a) - max(-float(l1a), du - l2a))
            overlap_v = max(0.0, min(l1b, dv + l2b) - max(-float(l1b), dv - l2b))
            contact_tol = 8 * np.finfo(float).eps * max(l1a, l1b, l2a, l2b)
            if overlap_u <= contact_tol or overlap_v <= contact_tol:
                return 0.0
            return float(overlap_u * overlap_v)

        subject = vertices(*exact_args[:5])
        clip = vertices(*exact_args[5:])
        eps_rel = np.finfo(float).eps * 8
        for a, b in zip(clip, clip[1:] + clip[:1]):
            edge = b - a
            def side(p):
                return edge[0] * (p[1] - a[1]) - edge[1] * (p[0] - a[0])
            def is_inside(p, value):
                return value >= -eps_rel * np.hypot(*edge) * np.hypot(*(p - a))
            old, subject = subject, []
            if not old:
                break
            prev, prev_side = old[-1], side(old[-1])
            for cur in old:
                cur_side = side(cur)
                cur_inside = is_inside(cur, cur_side)
                prev_inside = is_inside(prev, prev_side)
                if cur_inside:
                    if not prev_inside:
                        t = float(np.clip(prev_side / (prev_side - cur_side), 0.0, 1.0))
                        subject.append(prev + (cur - prev) * t)
                    subject.append(cur)
                elif prev_inside:
                    t = float(np.clip(prev_side / (prev_side - cur_side), 0.0, 1.0))
                    subject.append(prev + (cur - prev) * t)
                prev, prev_side = cur, cur_side
        if len(subject) < 3:
            return 0.0
        p = np.asarray(subject)
        p = p - p[0]
        area = 0.5 * abs(np.dot(p[:, 0], np.roll(p[:, 1], -1)) -
                         np.dot(p[:, 1], np.roll(p[:, 0], -1)))
        return restore_area(area)

    def inside(pts, r, c, phi, la, lb):
        d = pts - [r, c]
        cp, sp = np.cos(-phi), np.sin(-phi)
        x = d[:, 1] * cp - d[:, 0] * sp
        y = d[:, 1] * sp + d[:, 0] * cp
        return (np.abs(x) <= la) & (np.abs(y) <= lb)
    corners = np.asarray(vertices(row1, col1, phi1, l1a, l1b) +
                         vertices(row2, col2, phi2, l2a, l2b))
    lo = corners[:, ::-1].min(axis=0)
    hi = corners[:, ::-1].max(axis=0)
    gy, gx = np.meshgrid(np.linspace(lo[0], hi[0], n), np.linspace(lo[1], hi[1], n))
    pts = np.column_stack([gy.ravel(), gx.ravel()])
    both = inside(pts, row1, col1, phi1, l1a, l1b) & inside(pts, row2, col2, phi2, l2a, l2b)
    cell = (hi[0] - lo[0]) * (hi[1] - lo[1]) / (n * n)
    return float(both.sum() * cell)


def _distance_lc_fragments(contour):
    """Normalize the supported contour forms without inventing cross-fragment edges.

    (N,2) is one polyline; (K,N,2) and ``dict['cs']`` are separate fragments.
    (N,2) は 1 本の折れ線、(K,N,2) と ``dict['cs']`` は別々の断片として扱う。
    """
    if isinstance(contour, dict):
        raw = contour.get("cs", [])
        if isinstance(raw, np.ndarray) and raw.ndim == 3:
            raw = list(raw)
        elif isinstance(raw, np.ndarray) and raw.ndim == 2:
            raw = [raw]
        else:
            raw = list(raw)
    else:
        try:
            array = np.asarray(contour, dtype=float)
        except (TypeError, ValueError) as exc:
            raise ValueError("distance_lc: contour must have shape (N, 2) or (K, N, 2)") from exc
        if array.size == 0:
            return []
        if array.ndim == 2 and array.shape[1] == 2:
            raw = [array]
        elif array.ndim == 3 and array.shape[2] == 2:
            raw = list(array)
        else:
            raise ValueError("distance_lc: contour must have shape (N, 2) or (K, N, 2)")

    fragments = []
    for index, fragment in enumerate(raw):
        array = np.asarray(fragment, dtype=float)
        if array.size == 0:
            array = np.empty((0, 2), dtype=float)
        if array.ndim != 2 or array.shape[1] != 2:
            raise ValueError(f"distance_lc: fragment {index} must have shape (N, 2)")
        fragments.append(array)
    return fragments


def distance_lc(r1, c1, r2, c2, contour) -> float:
    """直線から contour の折れ線までの最小距離(distance_lc)。交差なら 0。

    ``(N,2)`` arrays are one polyline; ``(K,N,2)`` arrays and ``dict['cs']``
    keep fragments separate.  Non-finite input returns NaN, while a finite
    coincident line raises ``ValueError``.
    """
    fragments = _distance_lc_fragments(contour)
    line_values = np.asarray([r1, c1, r2, c2], dtype=float)
    if not np.isfinite(line_values).all() or any(not np.isfinite(a).all() for a in fragments):
        return float("nan")
    if not fragments or all(len(a) == 0 for a in fragments):
        return np.inf
    _line_ab(r1, c1, r2, c2)  # validate the finite line before local residuals
    line_a = np.array([r1, c1], dtype=float)
    line_b = np.array([r2, c2], dtype=float)
    direction = line_b - line_a
    line_length = float(np.hypot(*direction))
    unit_direction = direction / line_length
    distances = []
    for fragment in fragments:
        delta = fragment - line_a
        distances.extend(np.abs(unit_direction[0] * delta[:, 1] -
                                unit_direction[1] * delta[:, 0]).tolist())
        for p, q in zip(fragment[:-1], fragment[1:]):
            side_p = _line_side(p, line_a, line_b)
            side_q = _line_side(q, line_a, line_b)
            if side_p == 0 or side_q == 0 or side_p != side_q:
                return 0.0
    return float(min(distances))


def distance_lr(r1, c1, r2, c2, region) -> float:
    """直線から region(二値)までの最小距離(distance_lr)。"""
    reg = np.asarray(region) > 0.5
    ys, xs = np.nonzero(reg)
    if len(ys) == 0:
        return np.inf
    return float(min(distance_pl(y, x, r1, c1, r2, c2) for y, x in zip(ys, xs)))


def distance_sr(a1, b1, a2, b2, region) -> float:
    """線分から region までの最小距離(distance_sr)。"""
    reg = np.asarray(region) > 0.5
    ys, xs = np.nonzero(reg)
    if len(ys) == 0:
        return np.inf
    return float(min(distance_ps(y, x, a1, b1, a2, b2) for y, x in zip(ys, xs)))


def distance_cc_min_points(contour1, contour2):
    """2 contour 間の最小距離とその最近点対を返す(distance_cc_min_points)。

    contour は **折れ線** として扱い、``p1`` / ``p2`` は辺の途中の点にもなる。交差すれば距離 0 で、
    ``p1 = p2`` = 交点の 1 つ。頂点どうしの最小距離は ``distance_cc_min``。"""
    a, b = _cs_pts(contour1), _cs_pts(contour2)
    if len(a) == 0 or len(b) == 0:
        return {"distance": np.inf, "p1": None, "p2": None}
    # 交差しない線分どうしの最短は必ずどちらかの端点で起きるので、両方向を測れば足りる
    dist, foot = _points_to_contour(a, contour2, only_min=True)
    back, foot_back = _points_to_contour(b, contour1, only_min=True)
    k, m = int(np.argmin(dist)), int(np.argmin(back))
    if min(dist[k], back[m]) > 0.0:
        cross = _contour_crossing(contour1, contour2)
        if cross is not None:
            return {"distance": 0.0, "p1": cross, "p2": cross.copy()}
    if back[m] < dist[k]:
        return {"distance": float(back[m]), "p1": foot_back[m], "p2": b[m]}
    return {"distance": float(dist[k]), "p1": a[k], "p2": foot[k]}


def distance_point_pluecker_line(px, py, pz, mx, my, mz, lx, ly, lz) -> float:
    """3D 点から Pluecker 直線(モーメント m, 方向 l)までの距離(distance_point_pluecker_line)。"""
    l = np.array([lx, ly, lz], float); m = np.array([mx, my, mz], float)
    p = np.array([px, py, pz], float)
    ln = float(np.linalg.norm(l))
    if not ln > 0.0:
        raise ValueError("distance_point_pluecker_line: the direction vector is zero")
    return float(np.linalg.norm(np.cross(p, l / ln) - m / ln))
