"""幾何ツール: 交点・Plücker 直線・Hough・直線当てはめ(HALCON "Tools" chapter genuine, numpy).

点/線分/円/直線の解析幾何、Plücker 座標、方向つき Hough 変換。純粋な幾何式。
点/直線は (row, col) 座標。直線は (r0,c0,r1,c1) の 2 端点で表す。
"""
from __future__ import annotations

import math

import native_kernels
import numpy as np
import predicates
from geometry_validation import _notice_no_direction


_FLOAT64_EPS = np.finfo(np.float64).eps
_PARAMETER_TOLERANCE = 1e-9
_ERROR_BOUND_FACTOR = 16.0


def _p(x):
    return np.asarray(x, dtype=np.float64)


# ── 交点 ─────────────────────────────────────────────────────────────────────── #
def _intersection_parameters(l1, l2):
    """局所パラメータと誤差上限を返す。/ Return local parameters and error bounds."""
    first_type, second_type = type(l1[0]), type(l2[0])
    if first_type is int or second_type is int:
        integer_input = True
    elif first_type in (float, np.float64) and second_type in (float, np.float64):
        integer_input = False
    else:
        integer_input = ((isinstance(l1, np.ndarray)
                          and np.issubdtype(l1.dtype, np.integer))
                         or (isinstance(l2, np.ndarray)
                             and np.issubdtype(l2.dtype, np.integer))
                         or isinstance(l1[0], np.integer)
                         or isinstance(l2[0], np.integer))
    if integer_input:
        exact = _exact_intersection_data(l1, l2)
        if exact is None:
            return None
        t, u, exact_denominator, exact_n1, exact_n2 = exact
        if exact_denominator <= 1e-12 * exact_n1 * exact_n2:
            return None
        return t, u, (0.0, 0.0, exact_n1, exact_n2)
    r1, c1, r2, c2 = map(float, l1)
    r3, c3, r4, c4 = map(float, l2)
    if not all(map(math.isfinite, (r1, c1, r2, c2, r3, c3, r4, c4))):
        return None
    dr1, dc1 = r2 - r1, c2 - c1
    dr2, dc2 = r4 - r3, c4 - c3
    first_product = dr1 * dc2
    second_product = dc1 * dr2
    denominator = first_product - second_product
    n1 = math.hypot(dr1, dc1); n2 = math.hypot(dr2, dc2)
    if not all(map(math.isfinite, (dr1, dc1, dr2, dc2, first_product,
                                   second_product, denominator, n1, n2))):
        return None
    if n1 == 0.0 or n2 == 0.0:
        return None
    product_scale = abs(first_product) + abs(second_product)
    parallel_limit = 1e-12 * n1 * n2
    denominator_error = _ERROR_BOUND_FACTOR * _FLOAT64_EPS * product_scale
    if abs(abs(denominator) - parallel_limit) <= denominator_error:
        exact = _exact_intersection_data(l1, l2)
        if exact is None:
            return None
        t, u, exact_denominator, exact_n1, exact_n2 = exact
        if exact_denominator <= 1e-12 * exact_n1 * exact_n2:
            return None
        return t, u, (0.0, 0.0, exact_n1, exact_n2)
    if abs(denominator) <= parallel_limit:
        return None
    # 始点どうしの差だけで解き、絶対座標の積の差による桁落ちを避ける。
    # Solve from the start-point delta, avoiding cancellation of absolute products.
    delta_r, delta_c = r3 - r1, c3 - c1
    t_left, t_right = delta_r * dc2, delta_c * dr2
    u_left, u_right = delta_r * dc1, delta_c * dr1
    if not all(map(math.isfinite, (delta_r, delta_c, t_left, t_right,
                                   u_left, u_right))):
        return None
    t = (t_left - t_right) / denominator
    u = (u_left - u_right) / denominator
    t_error = (_ERROR_BOUND_FACTOR * _FLOAT64_EPS
               * (abs(t_left) + abs(t_right)) / abs(denominator))
    u_error = (_ERROR_BOUND_FACTOR * _FLOAT64_EPS
               * (abs(u_left) + abs(u_right)) / abs(denominator))
    return t, u, (t_error, u_error, n1, n2)


def _exact_intersection_data(l1, l2):
    """浅い交差を厳密に解く。/ Return exact parameters and scales for a shallow crossing."""
    from fractions import Fraction

    def exact_coordinate(value):
        return Fraction(int(value)) if isinstance(value, (int, np.integer)) \
            else Fraction(float(value))

    r1, c1, r2, c2 = map(exact_coordinate, l1)
    r3, c3, r4, c4 = map(exact_coordinate, l2)
    dr1, dc1 = r2 - r1, c2 - c1
    dr2, dc2 = r4 - r3, c4 - c3
    denominator = dr1 * dc2 - dc1 * dr2
    if denominator == 0:
        return None
    delta_r, delta_c = r3 - r1, c3 - c1
    try:
        denominator_scale = abs(float(denominator))
        n1 = math.hypot(float(dr1), float(dc1))
        n2 = math.hypot(float(dr2), float(dc2))
    except OverflowError:
        return None
    if not all(map(math.isfinite, (denominator_scale, n1, n2))):
        return None
    return ((delta_r * dc2 - delta_c * dr2) / denominator,
            (delta_r * dc1 - delta_c * dr1) / denominator,
            denominator_scale, n1, n2)


def _exact_intersection_parameters(l1, l2):
    """不確かな線分判定を厳密に解き直す。/ Recompute uncertain segment parameters exactly."""
    data = _exact_intersection_data(l1, l2)
    return None if data is None else data[:2]


def _parameter_bound_is_uncertain(parameter, error):
    """契約境界が誤差帯に入るか。/ Whether the error interval meets a contract bound."""
    lower = -_PARAMETER_TOLERANCE
    upper = 1.0 + _PARAMETER_TOLERANCE
    return abs(parameter - lower) <= error or abs(parameter - upper) <= error


def _endpoint_on_line(endpoint, line):
    """端点が直線上に厳密にあるか。/ Whether an endpoint lies exactly on a line."""
    point = (endpoint[0], endpoint[1])
    first = (line[0], line[1])
    second = (line[2], line[3])
    # 輪郭で頻出する同一座標は適応述語を呼ばずに確定する。
    # Resolve the common identical-coordinate case without invoking the predicate.
    return point == first or point == second or predicates.orient2d(first, second, point) == 0


def _segment_parameters(l1, l2, check_second=False):
    """不確かな端だけ厳密に判定する。/ Resolve only numerically uncertain bounds exactly."""
    parameters = _intersection_parameters(l1, l2)
    if parameters is None:
        return None
    t, u, error_data = parameters
    t_error, u_error = error_data[:2]
    uncertain_t = _parameter_bound_is_uncertain(t, t_error)
    uncertain_u = check_second and _parameter_bound_is_uncertain(u, u_error)
    if uncertain_t:
        if _endpoint_on_line(l1[:2], l2):
            t = 0.0
            uncertain_t = False
        elif _endpoint_on_line(l1[2:], l2):
            t = 1.0
            uncertain_t = False
    if uncertain_u:
        if _endpoint_on_line(l2[:2], l1):
            u = 0.0
            uncertain_u = False
        elif _endpoint_on_line(l2[2:], l1):
            u = 1.0
            uncertain_u = False
    # 計算誤差帯が契約境界に重なる場合だけ、入力を二進有理数として解き直す。
    # Recompute as exact dyadics only when the error interval meets a contract bound.
    if uncertain_t or uncertain_u:
        exact = _exact_intersection_parameters(l1, l2)
        if exact is not None:
            return exact
    return t, u


def _point_at_parameter(line, parameter):
    """始点と局所方向から点を作る。/ Build a point from a start and local direction."""
    r1, c1, r2, c2 = map(float, line)
    return np.array([r1 + parameter * (r2 - r1),
                     c1 + parameter * (c2 - c1)])


def intersection_lines(l1, l2):
    """2 直線(各 2 点)の交点 (row, col) を返す(intersection_lines)。

    平行(なす角の正弦 < 1e-12)か、どちらかの直線の 2 点が一致するなら None。判定は長さに
    対する相対量で、座標の尺度に依らない(2026-11-05 敵対的検証 N1: 以前は外積の絶対値 < 1e-12 で、
    座標 1e-7 の直交する 2 直線を「平行」とした)。"""
    parameters = _intersection_parameters(l1, l2)
    if parameters is None:
        return None
    t, u, error_data = parameters
    n1, n2 = error_data[2], error_data[3]
    first_distance = abs(t) * n1
    second_distance = abs(u) * n2
    # 交点に近い始点から作り、同距離なら座標順で引数交換にも同じ側を選ぶ。
    # Build from the nearer start; break equal-distance ties independently of argument order.
    if second_distance < first_distance:
        return _point_at_parameter(l2, u)
    if second_distance == first_distance:
        first = tuple(map(float, l1))
        second = tuple(map(float, l2))
        if second < first:
            return _point_at_parameter(l2, u)
    return _point_at_parameter(l1, t)


def intersection_line_circle(line, center, radius):
    """直線と円の交点を返す(0/1/2 点)(intersection_line_circle)。"""
    r1, c1, r2, c2 = line; cr, cc = center
    d = _p([r2 - r1, c2 - c1]); f = _p([r1 - cr, c1 - cc])
    a = d @ d; b = 2 * (f @ d); cq = f @ f - radius ** 2
    if a == 0:
        raise ValueError("intersection_line_circle: the line's two points coincide")
    disc = b * b - 4 * a * cq
    if disc < 0:
        return []
    sq = np.sqrt(disc)
    ts = [(-b - sq) / (2 * a), (-b + sq) / (2 * a)]
    return [np.array([r1, c1]) + t * d for t in dict.fromkeys(ts)]


def intersection_segment_line(seg, line):
    """線分と直線の交点(線分内のみ)(intersection_segment_line)。"""
    parameters = _segment_parameters(seg, line)
    if parameters is None:
        return None
    # ★2026-11-05 敵対的検証 N1: 長さ・長さ² に固定の 1e-12 を足していた。座標 1e-6 の図形では
    # 床が本体と同じ桁になり、線分外の交点を返す・2 円の交点が 1 個・Plücker 距離が半分になった。
    # 床は外し、退化(長さ 0)は明示的に扱う。
    t = parameters[0]
    return (_point_at_parameter(seg, t)
            if -_PARAMETER_TOLERANCE <= t <= 1 + _PARAMETER_TOLERANCE else None)


def intersection_segments(s1, s2):
    """2 線分の交点(両線分内のみ)(intersection_segments)。"""
    parameters = _segment_parameters(s1, s2, check_second=True)
    if parameters is None:
        return None
    t, u = parameters
    if (-_PARAMETER_TOLERANCE <= t <= 1 + _PARAMETER_TOLERANCE
            and -_PARAMETER_TOLERANCE <= u <= 1 + _PARAMETER_TOLERANCE):
        return _point_at_parameter(s1, t)
    return None


def intersection_segment_circle(seg, center, radius):
    """線分と円の交点(線分内のみ)(intersection_segment_circle)。"""
    r1, c1, r2, c2 = seg
    out = []
    if (r2 - r1) ** 2 + (c2 - c1) ** 2 == 0:
        return out     # 長さ 0 の線分(輪郭の重複点)は交点なし(以前も NaN を経て空だった)
    for pt in intersection_line_circle(seg, center, radius):
        t = ((pt[0] - r1) * (r2 - r1) + (pt[1] - c1) * (c2 - c1)) / \
            ((r2 - r1) ** 2 + (c2 - c1) ** 2)
        if -1e-9 <= t <= 1 + 1e-9:
            out.append(pt)
    return out


# ── 直線特徴 ─────────────────────────────────────────────────────────────────── #
def line_orientation(r1, c1, r2, c2):
    """線分の向き(ラジアン、-pi/2 < phi <= pi/2、line_orientation)。col 軸から row 軸(画像下向き)へ正。

    始点・終点を入れ替えても同じ向き(垂直な線は常に +pi/2)。始点から終点への **方向** が
    要るときは ``np.arctan2(r2 - r1, c2 - c1)`` を使う。"""
    dr, dc = r2 - r1, c2 - c1
    phi = float(np.arctan2(dr, dc))
    # 角の値でなく dc の符号で折り返す: float32 の pi/2 は float64 の pi/2 より大きい。
    if dc < 0:
        phi += np.pi if phi < 0 else -np.pi
    elif dc == 0:
        if dr == 0:
            _notice_no_direction("line_orientation", "0")
        phi = abs(phi) if dr != 0 else 0.0
    return min(phi, np.pi / 2)


def line_position(r1, c1, r2, c2):
    """線分の中点・長さ・向き(line_position)。"""
    return {"row": (r1 + r2) / 2, "column": (c1 + c2) / 2,
            "length": float(np.hypot(r2 - r1, c2 - c1)),
            "phi": line_orientation(r1, c1, r2, c2)}


# ── Plücker 直線座標 ─────────────────────────────────────────────────────────── #
def points_to_pluecker_line(p1, p2):
    """3D 2 点から直線の Plücker 座標 (方向 d, モーメント m) を返す(points_to_pluecker_line)。"""
    p1 = _p(p1).ravel(); p2 = _p(p2).ravel()
    d = p2 - p1
    m = np.cross(p1, p2)
    return {"direction": d, "moment": m}


def point_direction_to_pluecker_line(point, direction):
    """3D 点と方向から Plücker 座標を返す(point_direction_to_pluecker_line)。"""
    p = _p(point).ravel(); d = _p(direction).ravel()
    return {"direction": d, "moment": np.cross(p, d)}


def pluecker_line_to_point_direction(pluecker):
    """Plücker 座標から直線上の 1 点と方向を復元(pluecker_line_to_point_direction)。"""
    # ★2026-11-05 敵対的検証 N1: 長さ・長さ² に固定の 1e-12 を足していた。座標 1e-6 の図形では
    # 床が本体と同じ桁になり、線分外の交点を返す・2 円の交点が 1 個・Plücker 距離が半分になった。
    # 床は外し、退化(長さ 0)は明示的に扱う。
    d = _p(pluecker["direction"]); m = _p(pluecker["moment"])
    dd = float(d @ d)
    if not dd > 0.0:
        raise ValueError("pluecker line has a zero direction vector")
    point = np.cross(d, m) / dd
    return {"point": point, "direction": d}


def pluecker_line_to_points(pluecker, t0=0.0, t1=1.0):
    """Plücker 直線上の 2 点を返す(pluecker_line_to_points)。"""
    pd = pluecker_line_to_point_direction(pluecker)
    p, d = pd["point"], pd["direction"]
    return np.array([p + t0 * d, p + t1 * d])


def distance_point_pluecker_line(point, pluecker):
    """3D 点と Plücker 直線の距離(distance_point_pluecker_line)。"""
    pd = pluecker_line_to_point_direction(pluecker)
    p0, d = pd["point"], pd["direction"]
    v = _p(point).ravel() - p0
    return float(np.linalg.norm(np.cross(v, d)) / np.linalg.norm(d))   # d ≠ 0 は上で検査済み


# ── 方向つき Hough 変換 ──────────────────────────────────────────────────────── #
def hough_line_trans_dir(edge_mask, dir_row, dir_col, n_angle=180, n_rho=None):
    """勾配方向を使う方向つき Hough 直線変換(hough_line_trans_dir)。
    edge_mask: bool 2D、dir_row/dir_col: 各エッジ点の勾配方向成分。

    票は **最も近い** 格子点に入る: 列 ``ai`` は角 ``ai / n_angle * pi``、行 ``ri`` は
    ``rho = ri / (n_rho - 1) * 2 * rho_max - rho_max``(``rho_max`` = 画像の対角長)。
    角は 180 度で 0 に戻り、そのとき rho の符号が変わる。"""
    m = np.asarray(edge_mask, bool)
    ys, xs = np.where(m)
    theta_g = np.arctan2(dir_row[m], dir_col[m])          # 勾配 = 法線方向
    H, W = m.shape
    rho_max = np.hypot(H, W)
    nr = int(n_rho) if n_rho else int(2 * rho_max)
    n = int(n_angle)
    found = native_kernels.try_lists("directed_lines", [ys, xs, theta_g], [H, W, n, nr], nr * n + ys.size)
    if found is None:
        acc = np.zeros((nr, n))
    else:                                                 # 升の境に乗った点だけが残る / only the pixels between two cells are left
        acc, rest = found[:nr * n].reshape(nr, n).copy(), found[nr * n:] != 0
        ys, xs, theta_g = ys[rest], xs[rest], theta_g[rest]
    for y, x, tg in zip(ys, xs, theta_g):
        ang = tg % np.pi
        # int() の切り捨てだと票が平均で半目盛り下に入り、読み出す側の式と食い違う
        ai = int(np.rint(ang / np.pi * n_angle))
        rho = x * np.cos(ang) + y * np.sin(ang)
        if ai >= n_angle:                                 # 180 度 = 0 度、法線の向きが逆になる
            ai, rho = 0, -rho
        ri = int(np.rint((rho + rho_max) / (2 * rho_max) * (nr - 1)))
        acc[ri, ai] += 1
    return acc


def hough_lines_dir(edge_mask, dir_row, dir_col, n_angle=180, thresh=None):
    """方向つき Hough のピークから直線 (rho, angle) を検出(hough_lines_dir)。"""
    acc = hough_line_trans_dir(edge_mask, dir_row, dir_col, n_angle)
    H, W = np.asarray(edge_mask, bool).shape
    rho_max = np.hypot(H, W)
    thr = thresh if thresh is not None else 0.5 * acc.max()
    peaks = np.argwhere(acc >= thr)
    nr = acc.shape[0]
    lines = []
    for ri, ai in peaks:
        rho = ri / (nr - 1) * 2 * rho_max - rho_max
        angle = ai / n_angle * np.pi
        lines.append((float(rho), float(angle), float(acc[ri, ai])))
    lines.sort(key=lambda t: -t[2])
    return lines
