"""幾何ツール: 交点・Plücker 直線・Hough・直線当てはめ(HALCON "Tools" chapter genuine, numpy).

点/線分/円/直線の解析幾何、Plücker 座標、方向つき Hough 変換。純粋な幾何式。
点/直線は (row, col) 座標。直線は (r0,c0,r1,c1) の 2 端点で表す。
"""
from __future__ import annotations

import math

import numpy as np


def _p(x):
    return np.asarray(x, dtype=np.float64)


# ── 交点 ─────────────────────────────────────────────────────────────────────── #
def _intersection_parameters(l1, l2):
    """局所の交点パラメータを返す。/ Return local ``t, u`` intersection parameters."""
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
    if product_scale > 0.0 and abs(denominator) <= 1e-6 * product_scale:
        exact = _exact_intersection_data(l1, l2)
        if exact is None:
            return None
        t, u, exact_denominator, exact_n1, exact_n2 = exact
        if exact_denominator <= 1e-12 * exact_n1 * exact_n2:
            return None
        return t, u, False
    if abs(denominator) <= 1e-12 * n1 * n2:
        return None
    # 始点どうしの差だけで解き、絶対座標の積の差による桁落ちを避ける。
    # Solve from the start-point delta, avoiding cancellation of absolute products.
    delta_r, delta_c = r3 - r1, c3 - c1
    t = (delta_r * dc2 - delta_c * dr2) / denominator
    u = (delta_r * dc1 - delta_c * dr1) / denominator
    return t, u, abs(denominator) < 1e-8 * n1 * n2


def _exact_intersection_data(l1, l2):
    """浅い交差を厳密に解く。/ Return exact parameters and scales for a shallow crossing."""
    from fractions import Fraction

    r1, c1, r2, c2 = map(Fraction, map(float, l1))
    r3, c3, r4, c4 = map(Fraction, map(float, l2))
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


def _segment_parameters(l1, l2, check_second=False):
    """不確かな端だけ厳密に判定する。/ Resolve only numerically uncertain bounds exactly."""
    parameters = _intersection_parameters(l1, l2)
    if parameters is None:
        return None
    t, u, ill_conditioned = parameters
    # 長い直線の端点差や浅い角度で端の判定が不確かな場合だけ、float64 入力を
    # 二進有理数として再計算する。通常経路は float 演算のままにする。
    # Re-evaluate only uncertain bounds as exact dyadic input; keep the usual path fast.
    near_first_end = min(abs(t), abs(t - 1.0)) <= 1e-5
    near_second_end = check_second and min(abs(u), abs(u - 1.0)) <= 1e-5
    if ill_conditioned or near_first_end or near_second_end:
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
    return _point_at_parameter(l1, parameters[0])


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
    return _point_at_parameter(seg, t) if -1e-9 <= t <= 1 + 1e-9 else None


def intersection_segments(s1, s2):
    """2 線分の交点(両線分内のみ)(intersection_segments)。"""
    parameters = _segment_parameters(s1, s2, check_second=True)
    if parameters is None:
        return None
    t, u = parameters
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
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
    """線分の向き(ラジアン、-pi/2..pi/2、line_orientation)。"""
    return float(np.arctan2(r2 - r1, c2 - c1))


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
    edge_mask: bool 2D、dir_row/dir_col: 各エッジ点の勾配方向成分。"""
    m = np.asarray(edge_mask, bool)
    ys, xs = np.where(m)
    theta_g = np.arctan2(dir_row[m], dir_col[m])          # 勾配 = 法線方向
    H, W = m.shape
    rho_max = np.hypot(H, W)
    nr = int(n_rho) if n_rho else int(2 * rho_max)
    acc = np.zeros((nr, int(n_angle)))
    for y, x, tg in zip(ys, xs, theta_g):
        ang = tg % np.pi
        ai = int(ang / np.pi * n_angle) % n_angle
        rho = x * np.cos(ang) + y * np.sin(ang)
        ri = int((rho + rho_max) / (2 * rho_max) * (nr - 1))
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
