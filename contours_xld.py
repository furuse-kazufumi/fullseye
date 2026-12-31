"""XLD 輪郭の生成・解析・集合演算(HALCON "Contours"/"XLD" chapter genuine, numpy).

contour = dict {shape:(H,W), cs:[Nx2 (row,col) float 配列, ...]}。
輪郭の解析幾何(接線角・多角形近似・モーメント・点内外判定)と、
閉輪郭のブール演算(ラスタライズ経由)を本物で実装。
"""
from __future__ import annotations

import warnings
from functools import lru_cache

import numpy as np
from _sectiongeom import _cross as _cross2d
from geometry_validation import _notice_no_direction
from geompred import _signed_ring_area


def _contour(shape, arrays):
    return {"shape": tuple(shape), "cs": [np.asarray(a, float).reshape(-1, 2) for a in arrays]}


def _closing_point_repeated(points):
    """始点と終点が輪郭の尺度に対して 1e-6 以内で同じかを返す。

    Return whether the first/last points coincide within 1e-6 of the adjacent-edge
    or contour-extent scale.  The relative-only tolerance accepts float32 closing
    round-off while keeping geometrically similar tiny open contours open.
    """
    a = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if len(a) < 2:
        return False
    gap = max(abs(float(a[0, 0]) - float(a[-1, 0])),
              abs(float(a[0, 1]) - float(a[-1, 1])))
    if gap == 0.0:
        return True
    edge_scale = max(abs(float(a[1, 0]) - float(a[0, 0])),
                     abs(float(a[1, 1]) - float(a[0, 1])),
                     abs(float(a[-1, 0]) - float(a[-2, 0])),
                     abs(float(a[-1, 1]) - float(a[-2, 1])))
    extent = max(float(np.ptp(a[:, 0])), float(np.ptp(a[:, 1])))
    return gap <= 1e-6 * max(edge_scale, extent)


# ── 生成 ─────────────────────────────────────────────────────────────────────── #
def gen_circle_contour_xld(row, col, radius, n=100, start=0.0, end=2 * np.pi, shape=(256, 256)):
    """円弧輪郭を生成(gen_circle_contour_xld)。"""
    t = np.linspace(start, end, int(n))
    arr = np.column_stack([row + radius * np.sin(t), col + radius * np.cos(t)])
    return _contour(shape, [arr])


def gen_ellipse_contour_xld(row, col, phi, ra, rb, n=100, start=0.0, end=2 * np.pi, shape=(256, 256)):
    """楕円弧輪郭を生成(gen_ellipse_contour_xld)。"""
    t = np.linspace(start, end, int(n))
    x = ra * np.cos(t); y = rb * np.sin(t)
    c = col + x * np.cos(phi) - y * np.sin(phi)
    r = row + x * np.sin(phi) + y * np.cos(phi)
    return _contour(shape, [np.column_stack([r, c])])


def gen_rectangle2_contour_xld(row, col, phi, length1, length2, shape=(256, 256)):
    """回転矩形の輪郭を生成(gen_rectangle2_contour_xld)。"""
    l1, l2 = length1, length2
    corners = np.array([[-l1, -l2], [l1, -l2], [l1, l2], [-l1, l2], [-l1, -l2]], float)
    ca, sa = np.cos(phi), np.sin(phi)
    R = np.array([[ca, -sa], [sa, ca]])
    pc = corners @ R.T
    return _contour(shape, [np.column_stack([row + pc[:, 1], col + pc[:, 0]])])


def gen_contour_polygon_xld(points, shape=(256, 256)):
    """点列から多角形輪郭を生成(gen_contour_polygon_xld)。"""
    return _contour(shape, [np.asarray(points, float).reshape(-1, 2)])


def gen_cross_contour_xld(row, col, size=5.0, angle=0.0, shape=(256, 256)):
    """十字マーカー輪郭を生成(gen_cross_contour_xld)。"""
    ca, sa = np.cos(angle), np.sin(angle)
    h = [np.array([[row - size * sa, col - size * ca], [row + size * sa, col + size * ca]])]
    v = np.array([[row - size * ca, col + size * sa], [row + size * ca, col - size * sa]])
    return _contour(shape, h + [v])


def _unit_or_zero(v):
    """長さ 1 に正規化したベクトル。長さ 0 なら 0 ベクトル(床を足さない)。"""
    n = float(np.linalg.norm(v))
    return v / n if n > 0.0 else np.zeros_like(v, dtype=float)


def gen_contour_polygon_rounded_xld(points, radius=2.0, n=8, shape=(256, 256)):
    """角を丸めた多角形輪郭を生成(gen_contour_polygon_rounded_xld)。

    各角を半径 ``radius`` の円弧(両隣の辺に接する)で置き換え、1 つの角に ``n`` 点を置く。
    ``radius > 0`` では続けて同じ頂点(閉じた点列の終点を含む)を 1 点とみなす。円弧の接点までの長さは
    ``radius / tan(内角 / 2)`` で、隣の角の接点と重なる(辺が短すぎる)ときは ``ValueError``。

    Generate a rounded polygon contour. At least three vertices are required.
    Each corner becomes a circular arc of ``radius`` tangent to both edges, sampled
    with ``n`` points; ``ValueError`` when an edge is too short for its two arcs.
    """
    p = np.asarray(points, float).reshape(-1, 2)
    if not (np.isfinite(radius) and radius >= 0):
        raise ValueError("gen_contour_polygon_rounded_xld: radius must be finite and >= 0, "
                         f"got {radius!r}")
    if radius > 0:                                          # 重複した頂点には角が無い(0 なら以前の点列のまま)
        p = p[np.any(p != np.roll(p, -1, axis=0), axis=1)]
    out = []
    m = len(p)
    if m < 3:
        raise ValueError(
            "gen_contour_polygon_rounded_xld: points needs at least 3 vertices "
            f"(got {m})"
        )
    used = np.zeros(m)                                      # 各角が辺の上で使う長さ
    for i in range(m):
        prev = p[(i - 1) % m]; cur = p[i]; nxt = p[(i + 1) % m]
        v1 = prev - cur; v2 = nxt - cur
        # ★1.0 前の修正 2026-11-05 abs-floor: 以前は長さに + 1e-12(座標 1e-6 で丸めの位置が相対 1e-6 ずれた)。長さ 0 の辺は
        #   以前どおり 0 ベクトル。
        v1 = _unit_or_zero(v1); v2 = _unit_or_zero(v2)
        # 接点までの長さ = radius / tan(内角/2) = radius * (1 + cos) / sin。直角では radius。
        cos, sin = float(v1 @ v2), abs(float(_cross2d(v1, v2)))
        if radius == 0 or (sin < 1e-12 and cos < 0):        # 丸めない角・まっすぐな頂点
            out.extend((1 - t) * cur + t * cur for t in np.linspace(0, 1, int(n)))
            continue
        used[i] = radius * (1.0 + cos) / sin if sin >= 1e-12 else np.inf   # inf: 折り返し
        if not np.isfinite(used[i]):
            break
        a = cur + v1 * used[i]; b = cur + v2 * used[i]
        centre = cur + (v1 + v2) * (radius / sin)           # 二等分線上、両辺から radius
        sweep = np.arctan2(sin, -cos)                       # 円弧の開き = pi - 内角
        for t in np.linspace(0, 1, int(n)):
            if t == 0.0 or t == 1.0:                        # 接点は辺の上の点そのもの
                out.append(a if t == 0.0 else b)
                continue
            out.append(centre + (np.sin((1 - t) * sweep) * (a - centre)
                                 + np.sin(t * sweep) * (b - centre)) / np.sin(sweep))
    edge = np.hypot(*(np.roll(p, -1, axis=0) - p).T)
    if np.any(used + np.roll(used, -1) > edge * (1 + 1e-9)):
        raise ValueError(f"gen_contour_polygon_rounded_xld: radius {radius!r} is too large for "
                         "the edge lengths and angles of this polygon")
    out.append(out[0])
    return _contour(shape, [np.asarray(out)])


# ── 解析 ─────────────────────────────────────────────────────────────────────── #
def get_contour_angle_xld(contour, k=2):
    """輪郭に沿った接線角(ラジアン)を各点で返す(get_contour_angle_xld)。"""
    out, steps = [], []
    for a in contour["cs"]:
        a = np.asanyarray(a)
        if type(a) is np.ndarray and a.dtype == np.float64 and a.ndim == 2 and len(a) > 1:                    # np.gradient(a, axis=0) without its checks
            d = np.empty_like(a)
            np.subtract(a[2:], a[:-2], out=d[1:-1])
            d[1:-1] /= 2.0
            d[0], d[-1] = a[1] - a[0], a[-1] - a[-2]
        else:
            d = np.gradient(a, axis=0)
        steps.append(d[:, :2] if d.ndim == 2 else np.column_stack([d[:, 0].ravel(), d[:, 1].ravel()]))
        out.append(np.arctan2(d[:, 0], d[:, 1]))
    if steps:
        pairs = np.ascontiguousarray(np.concatenate(steps), np.float64).view(np.complex128)      # a pair as one number: 0 only if both are
        if np.count_nonzero(pairs) < len(pairs):
            _notice_no_direction("get_contour_angle_xld", "0 at such a point",
                                 "the neighbours of a contour point are at the same place (repeated points, or a tip that turns back)")
    return out


def get_polygon_xld(contour, tolerance=2.0):
    """Douglas-Peucker で輪郭を多角形近似(get_polygon_xld)。頂点列を返す。"""
    def dp(pts, eps):
        if len(pts) < 3:
            return pts
        start, end = pts[0], pts[-1]
        line = end - start; L = float(np.linalg.norm(line))
        # 閉じた輪郭(始点 = 終点)は始点からの距離で分ける(以前は + 1e-12 で割って同じ扱い)
        d = (np.abs(_cross2d(line, pts - start)) / L if L > 0.0
             else np.linalg.norm(pts - start, axis=1))
        idx = int(d.argmax())
        if d[idx] > eps:
            left = dp(pts[:idx + 1], eps); right = dp(pts[idx:], eps)
            return np.vstack([left[:-1], right])
        return np.vstack([start, end])

    out = []
    for a in contour["cs"]:
        closed = len(a) > 2 and _closing_point_repeated(a)
        if closed:
            # 閉輪郭は始点から最遠の点で 2 分割してから DP(退化回避)
            far = int(np.hypot(a[:, 0] - a[0, 0], a[:, 1] - a[0, 1]).argmax())
            p1 = dp(a[:far + 1], tolerance); p2 = dp(a[far:], tolerance)
            out.append(np.vstack([p1[:-1], p2]))
        else:
            out.append(dp(a, tolerance))
    return out


def _strip_closing_point(a):
    """閉輪郭の重複した終点(始点と同じ)を落とす(点統計の偏り防止)。"""
    a = np.asarray(a, float).reshape(-1, 2)
    if len(a) > 2 and _closing_point_repeated(a):
        return a[:-1]
    return a


def moments_any_points_xld(contour):
    """輪郭点集合の重心・2 次中心モーメント(点あたり平均)(moments_any_points_xld)。
    閉輪郭の重複終点は数えない。閉点は輪郭の隣接辺または広がりの 1e-6 以内で判定し、
    float32 の丸めを受ける。Closing points within 1e-6 of edge/extent scale are omitted."""
    cs = [_strip_closing_point(a) for a in contour["cs"]]
    cs = [a for a in cs if len(a)]
    if not cs:
        raise ValueError("moments_any_points_xld: contour has no points")
    pts = np.vstack(cs)
    c = pts.mean(0)
    d = pts - c
    return {"centroid": c, "m20": float((d[:, 1] ** 2).mean()),
            "m02": float((d[:, 0] ** 2).mean()), "m11": float((d[:, 0] * d[:, 1]).mean()),
            "n": len(pts)}


def get_regress_params_xld(contour):
    """輪郭点への回帰直線パラメータ(法線 nr,nc と原点距離 dist、重心 row,col)
    (get_regress_params_xld)。fail-closed: 2 点未満の輪郭は ``ValueError``
    (以前は NaN を返していた)。"""
    out = []
    for k, a in enumerate(contour["cs"]):
        a = _strip_closing_point(a)
        if len(a) < 2:
            raise ValueError(f"get_regress_params_xld: contour {k} needs >= 2 points (got {len(a)})")
        c = a.mean(0); d = a - c
        _, V = np.linalg.eigh(np.cov(d.T))
        direction = V[:, 1]                                 # 最大分散方向
        normal = np.array([-direction[1], direction[0]])
        out.append({"nr": float(normal[0]), "nc": float(normal[1]),
                    "dist": float(normal @ c), "row": float(c[0]), "col": float(c[1])})
    return out


def test_xld_point(contour, row, col):
    """点が閉輪郭の内部にあるか(交差数法)(test_xld_point)。
    **閉じていない輪郭(始点≠終点)は HALCON と同じく常に False**(以前は暗黙に
    始点-終点を結んで判定していた: 半円の中心が True になっていた)。閉点は輪郭の
    隣接辺または広がりの 1e-6 以内で判定する。Closure uses a relative 1e-6
    edge/extent tolerance so float32 round-off remains closed."""
    import native_kernels
    parts = [np.asarray(a) for a in contour["cs"]]
    if parts and all(a.dtype == np.float64 and a.ndim == 2 and a.shape[1] == 2 for a in parts):
        done = native_kernels.try_lists("points_inside", [np.concatenate(parts), [len(a) for a in parts]], (row, col), len(parts))
        if done is not None:
            return [bool(x) for x in done]
    res = []
    for a in contour["cs"]:
        n = len(a)
        if n < 3 or not _closing_point_repeated(a):
            res.append(False)
            continue
        inside = False; j = n - 1
        for i in range(n):
            ri, ci = a[i]; rj, cj = a[j]
            if ((ci > col) != (cj > col)) and \
               (row < (rj - ri) * (col - ci) / (cj - ci) + ri):
                inside = not inside
            j = i
        res.append(inside)
    return res


def local_max_contours_xld(contour, image):
    """輪郭上でグレー値が局所最大となる点を抽出(local_max_contours_xld)。"""
    im = np.asarray(image, float); out = []
    for a in contour["cs"]:
        rr = np.clip(a[:, 0].round().astype(int), 0, im.shape[0] - 1)
        cc = np.clip(a[:, 1].round().astype(int), 0, im.shape[1] - 1)
        g = im[rr, cc]
        loc = np.nonzero((g[1:-1] > g[:-2]) & (g[1:-1] > g[2:]))[0] + 1
        out.append(a[loc])
    return out


# ── 閉輪郭ブール演算(ラスタライズ経由)──────────────────────────────────────── #
def _require_closed_contours(contour, op):
    """非空 fragment が明示的な閉輪郭か検査して配列を返す。

    Validate non-empty fragments as explicitly closed contours and return arrays.
    Empty fragments remain valid no-op inputs.
    """
    arrays = []
    for index, raw in enumerate(contour["cs"]):
        a = np.asarray(raw, dtype=np.float64).reshape(-1, 2)
        if len(a) == 0:
            continue
        if len(a) < 4:
            raise ValueError(
                f"{op}: contour fragment {index} needs at least 3 vertices plus "
                f"a repeated closing point (got {len(a)} points)"
            )
        if not _closing_point_repeated(a):
            raise ValueError(
                f"{op}: contour fragment {index} is open; repeat its first point "
                "at the end to close it explicitly"
            )
        arrays.append(a)
    return arrays


@lru_cache(maxsize=4)
def _raster_points(height, width):
    """小さい同形画像で共有する画素中心。/ Shared pixel centres for small shapes."""
    rr, cc = np.mgrid[0:height, 0:width]
    return np.column_stack([rr.ravel(), cc.ravel()])


def _rasterize(arr, shape):
    from matplotlib.path import Path
    H, W = int(shape[0]), int(shape[1])
    if H * W <= 262_144:
        pts = _raster_points(H, W)
    else:
        rr, cc = np.mgrid[0:H, 0:W]
        pts = np.column_stack([rr.ravel(), cc.ravel()])
    return Path(arr).contains_points(pts).reshape(H, W)


def _needs_exact_integer_deltas(points):
    """倍精度の整数範囲を調べる / Check whether conversion could round integer coordinates."""
    return (points.dtype.kind in "iu" and points.dtype.itemsize == 8
            and (int(points.max()) > 2**53 or int(points.min()) < -2**53))


def _polygon_terms(points):
    """靴紐公式と使用座標を返す / Return signed double area and the coordinates used."""
    if _needs_exact_integer_deltas(points):
        y0, x0 = map(int, points[0, :2])
        y, x = (points[:, :2].astype(object) - points[0, :2].astype(object)).astype(float).T
    else:
        y0, x0 = map(float, points[0, :2])
        points = points.astype(np.float64, copy=False)
        y, x = points[:, 0], points[:, 1]
        if max(abs(y0), abs(x0)) >= 1e5:
            y, x = y - y0, x - x0
        else:
            y0 = x0 = 0.0
    # np.roll と同じ順序で内積をとる / Keep the original dot-product order.
    y1 = np.concatenate((y[1:], y[:1]))
    x1 = np.concatenate((x[1:], x[:1]))
    xy, yx = float(np.dot(x, y1)), float(np.dot(y, x1))
    a2 = xy - yx
    # 小さな面積が大きな積の相殺に埋もれる場合も原点を移す。
    # Also translate small polygons when the two large dot products cancel.
    if y0 == x0 == 0.0 and abs(a2) <= 1e-6 * max(abs(xy), abs(yx)):
        y0, x0 = float(y[0]), float(x[0])
        if y0 or x0:
            y, x, y1, x1 = y - y0, x - x0, y1 - y0, x1 - x0
            a2 = float(np.dot(x, y1) - np.dot(y, x1))
    return a2, y, x, y1, x1, y0, x0


def _signed_area(arr):
    """輪郭の符号付き面積を返す。/ Return the signed contour area."""
    a = np.asarray(arr).reshape(-1, 2)
    if len(a) < 3:
        return 0.0
    return 0.5 * _polygon_terms(a)[0]


def _warn_raster_loss(arr, mask, op):
    """画素に丸めて面積が 10 % を超えて変わった loop を警告する(値は変えない)。

    細い loop は画素中心を 1 つも含まずに消え、答えが「重なり無し」に見える。黙って返さない。
    """
    area, count = abs(_signed_area(arr)), int(np.count_nonzero(mask))
    if abs(count - area) > 0.1 * area:
        warnings.warn(
            f"{op}: a closed contour of area {area:.4g} px^2 covers {count} pixel centres; this "
            "operation works on whole pixels, so thin parts (or parts outside 'shape') are lost. "
            "Scale the contours up before the call if this matters.", RuntimeWarning, stacklevel=5)


def _closed_contours_to_mask(contour, shape, op):
    """明示閉輪郭の集合を、向き付きの入れ子を保って mask にする。

    Rasterize explicitly closed contour fragments while preserving oriented
    nesting.  A top-level loop is filled regardless of direction, so disjoint
    clockwise inputs accepted by 1.2.9 remain valid.  Inside that component,
    an opposite-oriented loop is a hole and the outer orientation is an island.
    """
    arrays = _require_closed_contours(contour, op)
    if not arrays:
        return np.zeros(shape, dtype=bool)
    if len(arrays) == 1:
        mask = _rasterize(arrays[0], shape)
        _warn_raster_loss(arrays[0], mask, op)
        return mask

    areas = [_signed_area(a) for a in arrays]
    if all(np.signbit(area) == np.signbit(areas[0]) for area in areas[1:]):
        result = np.zeros(shape, dtype=bool)
        for a in arrays:
            mask = _rasterize(a, shape)
            _warn_raster_loss(a, mask, op)
            result |= mask
        return result

    entries = []
    for a, area in zip(arrays, areas):
        mask = _rasterize(a, shape)
        _warn_raster_loss(a, mask, op)
        rr, cc = np.nonzero(mask)
        if not len(rr):
            continue
        entries.append({
            "area": area,
            "mask": mask,
            "bounds": (int(rr.min()), int(rr.max()), int(cc.min()), int(cc.max())),
        })
    entries.sort(key=lambda item: abs(item["area"]), reverse=True)

    result = np.zeros(shape, dtype=bool)
    roots = []
    for entry in entries:
        r0, r1, c0, c1 = entry["bounds"]
        parent = None
        for root in roots:
            q0, q1, d0, d1 = root["bounds"]
            if q0 > r0 or q1 < r1 or d0 > c0 or d1 < c1:
                continue
            child_part = entry["mask"][r0:r1 + 1, c0:c1 + 1]
            root_part = root["mask"][r0:r1 + 1, c0:c1 + 1]
            if np.all(~child_part | root_part):
                parent = root
                break
        if parent is None:
            result |= entry["mask"]
            roots.append(entry)
        elif np.signbit(entry["area"]) == np.signbit(parent["area"]):
            result |= entry["mask"]
        else:
            result &= ~entry["mask"]
    return result


def _trace_mask_boundaries(mask):
    """2 値マスクの境界を **画素の辺(crack)に沿って追跡**し、閉ループのリストを返す。

    各ループは (K,2) の (row, col) float で始点==終点、頂点は画素の角(半整数座標)。
    外側境界も穴も、連結成分ごとに 1 本ずつ別のループになる。多角形面積は
    マスクの画素数に厳密に一致する。斜め接触は 4 連結として分ける(右折優先)。
    2026-09-02 以前は境界画素を重心まわりの角度でソートしていたため、星形でない
    領域(三日月・環)がぐちゃぐちゃになり面積も 6-13 % 小さかった。
    """
    m = np.asarray(mask, bool)
    if m.ndim != 2 or not m.any():
        return []
    H, W = m.shape
    pad = np.zeros((H + 2, W + 2), bool)
    pad[1:-1, 1:-1] = m
    import native_kernels
    edges = np.count_nonzero(pad[1:] != pad[:-1]) + np.count_nonzero(pad[:, 1:] != pad[:, :-1])
    done = native_kernels.try_lists("mask_borders", [m], (H, W), 1 + 3 * edges)   # a loop has 4 edges or more
    if done is not None:
        loops, at = [], 1
        for _ in range(int(done[0])):
            n = int(done[at])
            loops.append(done[at + 1:at + 1 + 2 * n].reshape(-1, 2).copy())
            at += 1 + 2 * n
        return loops
    pr, pc = np.nonzero(pad)
    # 各画素の 4 辺: 外側に隣接する辺だけを、画面上時計回り(内側が進行方向右手)で出す
    top = ~pad[pr - 1, pc]; right = ~pad[pr, pc + 1]
    bottom = ~pad[pr + 1, pc]; left = ~pad[pr, pc - 1]
    starts, ends = [], []
    starts.append(np.column_stack([pr[top], pc[top]])); ends.append(np.column_stack([pr[top], pc[top] + 1]))
    starts.append(np.column_stack([pr[right], pc[right] + 1])); ends.append(np.column_stack([pr[right] + 1, pc[right] + 1]))
    starts.append(np.column_stack([pr[bottom] + 1, pc[bottom] + 1])); ends.append(np.column_stack([pr[bottom] + 1, pc[bottom]]))
    starts.append(np.column_stack([pr[left] + 1, pc[left]])); ends.append(np.column_stack([pr[left], pc[left]]))
    S = np.vstack(starts); E = np.vstack(ends)
    key = lambda p: (int(p[0]), int(p[1]))  # noqa: E731
    out_edges: dict = {}
    for s, e in zip(S, E):
        out_edges.setdefault(key(s), []).append(key(e))
    for k in out_edges:
        out_edges[k].sort()
    loops = []
    for start in sorted(out_edges):
        while out_edges[start]:
            cur = start
            prev_dir = None
            loop = [start]
            while True:
                cands = out_edges[cur]
                if not cands:
                    break
                if len(cands) == 1 or prev_dir is None:
                    nxt = cands.pop(0)
                else:
                    # 右折優先(画面上時計回り): cross = dc1*dr2 - dr1*dc2 が最大の候補
                    best = max(range(len(cands)), key=lambda i: prev_dir[1] * (cands[i][0] - cur[0])
                               - prev_dir[0] * (cands[i][1] - cur[1]))
                    nxt = cands.pop(best)
                prev_dir = (nxt[0] - cur[0], nxt[1] - cur[1])
                loop.append(nxt)
                cur = nxt
                if cur == start:
                    break
            if len(loop) >= 4 and loop[0] == loop[-1]:
                arr = np.asarray(loop, float) - 1.5           # padded corner -> image coords
                loops.append(arr)
    # 外側境界(面積大)を先に
    def _area(a):
        return abs(_signed_ring_area(a))
    loops.sort(key=_area, reverse=True)
    return loops


def _mask_to_contour(mask, shape):
    """マスク → 境界ループ(外側 + 穴、成分ごと 1 本)の閉輪郭。"""
    return _contour(shape, _trace_mask_boundaries(mask))


def _binop_closed(c1, c2, op, op_name):
    shape = c1.get("shape", (256, 256))
    m1 = _closed_contours_to_mask(c1, shape, op_name)
    m2 = _closed_contours_to_mask(c2, shape, op_name)
    res = op(m1, m2)
    return _mask_to_contour(res, shape)


def union2_closed_contours_xld(contour1, contour2):
    """2 閉輪郭の和。開輪郭は ``ValueError``。

    Union of two explicitly closed contours; open fragments raise ``ValueError``.
    入れ子の反対向き loop は穴、同じ向きは island。同じ向きだけの集合は単純な和。
    Nested opposite-oriented loops are holes; nested loops with the same orientation
    are islands.  A set whose loops all share one orientation remains a plain union.
    入れ子でない loop は向きに依らず塗る。閉点(終点が始点と同じ)は隣接辺または輪郭の
    広がりの 1e-6 以内で判定し、float32 の丸めを受ける。
    Loops that are not nested are filled whatever their orientation.  The closing point
    matches the first point within 1e-6 of the adjacent-edge or extent scale, so
    float32 round-off stays closed.
    結果は画素に丸められる: 画素中心の内外で塗ってから境界を画素の辺に沿って追う(1 辺あたり最大
    0.5 px、``shape`` の外は切り捨て)。1 px より細い部分は消えうる。面積が大きく変わる輪郭は警告する。
    The result is rasterised to whole pixels (up to 0.5 px per edge; parts outside ``shape``
    are cut and slivers can vanish); a warning is issued when a loop changes much.
    """
    return _binop_closed(contour1, contour2, lambda a, b: a | b,
                         "union2_closed_contours_xld")


def intersection_closed_contours_xld(contour1, contour2):
    """2 閉輪郭の積。開輪郭は ``ValueError``。

    Intersection of explicitly closed contours; open fragments raise ``ValueError``.
    入れ子の反対向き loop は穴、同じ向きは island。同じ向きだけの集合は単純な和。
    Nested opposite-oriented loops are holes; nested loops with the same orientation
    are islands.  A set whose loops all share one orientation remains a plain union.
    入れ子でない loop は向きに依らず塗る。閉点(終点が始点と同じ)は隣接辺または輪郭の
    広がりの 1e-6 以内で判定し、float32 の丸めを受ける。
    Loops that are not nested are filled whatever their orientation.  The closing point
    matches the first point within 1e-6 of the adjacent-edge or extent scale, so
    float32 round-off stays closed.
    結果は画素に丸められる: 画素中心の内外で塗ってから境界を画素の辺に沿って追う(1 辺あたり最大
    0.5 px、``shape`` の外は切り捨て)。1 px より細い部分は消えうる。面積が大きく変わる輪郭は警告する。
    The result is rasterised to whole pixels (up to 0.5 px per edge; parts outside ``shape``
    are cut and slivers can vanish); a warning is issued when a loop changes much.
    """
    return _binop_closed(contour1, contour2, lambda a, b: a & b,
                         "intersection_closed_contours_xld")


def difference_closed_contours_xld(contour1, contour2):
    """2 閉輪郭の差。開輪郭は ``ValueError``。

    Difference of explicitly closed contours; open fragments raise ``ValueError``.
    入れ子の反対向き loop は穴、同じ向きは island。同じ向きだけの集合は単純な和。
    Nested opposite-oriented loops are holes; nested loops with the same orientation
    are islands.  A set whose loops all share one orientation remains a plain union.
    入れ子でない loop は向きに依らず塗る。閉点(終点が始点と同じ)は隣接辺または輪郭の
    広がりの 1e-6 以内で判定し、float32 の丸めを受ける。
    Loops that are not nested are filled whatever their orientation.  The closing point
    matches the first point within 1e-6 of the adjacent-edge or extent scale, so
    float32 round-off stays closed.
    結果は画素に丸められる: 画素中心の内外で塗ってから境界を画素の辺に沿って追う(1 辺あたり最大
    0.5 px、``shape`` の外は切り捨て)。1 px より細い部分は消えうる。面積が大きく変わる輪郭は警告する。
    The result is rasterised to whole pixels (up to 0.5 px per edge; parts outside ``shape``
    are cut and slivers can vanish); a warning is issued when a loop changes much.
    """
    return _binop_closed(contour1, contour2, lambda a, b: a & ~b,
                         "difference_closed_contours_xld")


def symm_difference_closed_contours_xld(contour1, contour2):
    """2 閉輪郭の対称差。開輪郭は ``ValueError``。

    Symmetric difference of explicitly closed contours; open fragments raise ``ValueError``.
    入れ子の反対向き loop は穴、同じ向きは island。同じ向きだけの集合は単純な和。
    Nested opposite-oriented loops are holes; nested loops with the same orientation
    are islands.  A set whose loops all share one orientation remains a plain union.
    入れ子でない loop は向きに依らず塗る。閉点(終点が始点と同じ)は隣接辺または輪郭の
    広がりの 1e-6 以内で判定し、float32 の丸めを受ける。
    Loops that are not nested are filled whatever their orientation.  The closing point
    matches the first point within 1e-6 of the adjacent-edge or extent scale, so
    float32 round-off stays closed.
    結果は画素に丸められる: 画素中心の内外で塗ってから境界を画素の辺に沿って追う(1 辺あたり最大
    0.5 px、``shape`` の外は切り捨て)。1 px より細い部分は消えうる。面積が大きく変わる輪郭は警告する。
    The result is rasterised to whole pixels (up to 0.5 px per edge; parts outside ``shape``
    are cut and slivers can vanish); a warning is issued when a loop changes much.
    """
    return _binop_closed(contour1, contour2, lambda a, b: a ^ b,
                         "symm_difference_closed_contours_xld")
