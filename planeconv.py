# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""planeconv — 平面の上の行き来: 3-D の点群 <-> 平面の座標 <-> 穴つきの多角形 <-> 領域。

座標の決まり (この 1 か所にまとめる):

* **平面の系** (``frame``、:func:`plane_frame` の dict): ``origin`` (3,) と ``axes`` (3,3)(行 = 平面の x の向き、y の向き、法線。
  右手系)。平面の座標 ``xy`` は、法線の側から平面を見下ろした時の右が +x、上が +y。長さの単位は点群のまま。
* **多角形** (``polygon``): ``rings`` は輪の list、輪は (N,2) の ``xy``(最後の点に最初の点をくり返さない)。外の輪は反時計回り、
  穴は時計回り。中身は偶奇の規則(輪を奇数回またぐ所が中)。受け取る側は、dict のほか、(N,2) 1 つや輪の list も受ける。
* **領域** (``region`` (H,W) bool と ``grid``): 画素 (row, col) の**中心**が ``x = x0 + col * cell``、``y = y0 - row * cell``
  (行は下向き、y は上向き。``pegsym.plane_topview`` と同じ向き)。
"""
from __future__ import annotations

import numpy as np

__all__ = ["plane_frame", "plane_points_to_xy", "plane_xy_to_points", "plane_points_to_polygon", "plane_polygon_to_region",
           "plane_region_to_polygon", "plane_polygon_to_points"]

_MAX_PIXELS = 1 << 28


def _array(a, width, name, op, *, nan=False):
    # マスクの下の値は読まない: NaN として扱う(NaN を受けない所では断る)
    p = a.astype(np.float64).filled(np.nan) if isinstance(a, np.ma.MaskedArray) else np.asarray(a, np.float64)
    if p.size == 0:
        return np.zeros((0, width))
    if p.shape == (width,):
        p = p[None]
    if p.ndim != 2 or p.shape[1] != width:
        raise ValueError("%s: %s must be (N, %d), got shape %r" % (op, name, width, p.shape))
    if np.isinf(p).any() or (not nan and np.isnan(p).any()):
        raise ValueError("%s: %s contains NaN or Inf" % (op, name))
    return p


def _direction(v, name, op):
    a = np.asarray(v, np.float64).ravel()
    n = float(np.linalg.norm(a)) if a.size == 3 else 0.0
    if not (np.isfinite(n) and n > 0):
        raise ValueError("%s: %s must be 3 finite numbers, not all zero" % (op, name))
    return a / n


def _positive(v, name, op):
    if np.ndim(v) or isinstance(v, (bool, str)) or not (np.isfinite(v) and v > 0):
        raise ValueError("%s: %s must be one number > 0, got %r" % (op, name, v))
    return float(v)


def _frame(frame, op):
    try:
        o, A = np.asarray(frame["origin"], np.float64), np.asarray(frame["axes"], np.float64)
        good = o.shape == (3,) and A.shape == (3, 3) and np.isfinite(o).all() and np.allclose(A @ A.T, np.eye(3), atol=1e-9)
    except (TypeError, KeyError, IndexError, ValueError):
        good = False
    if not good or np.linalg.det(A) < 0:
        raise ValueError("%s: the frame must come from plane_frame: origin (3,) and right-handed unit axes (3, 3)" % op)
    return o, A


def plane_frame(points=None, *, point=None, normal=None, x_axis=None, toward=None, inlier_tol=None) -> dict:
    """平面とその上の座標軸を決める(点群に当てはめるか、点と法線を渡す)。

    ``points`` (N,3) に最小二乗で当てはめるか、``point`` と ``normal`` を渡す。どちらか片方。``inlier_tol`` [点群の単位] を渡すと、
    RANSAC で平面を探し、そこからこの距離までの点だけで当てはめ直す(:func:`ransac3d.ransac_plane`)。

    法線の向き: ``toward`` (3,) を渡すとその点の側(カメラの位置など)。渡さなければ、当てはめた法線は一番大きい成分が正になる
    向き、渡した ``normal`` はそのまま。平面の x の向き: ``x_axis`` (3,) を平面に落とした向き。渡さなければ世界の x
    (平面とほぼ垂直なら世界の y)を落とした向き。点の並びや散らばり方では決めないので、点が少し変わっても回らない。

    返り値: ``origin``(当てはめた時は重心)・``axes`` (3,3)(行 = x, y, 法線)・``rms``(平面からのずれ、当てはめない時は None)・
    ``inliers``(使った点の番号、当てはめない時は None)。
    """
    op = "plane_frame"
    if (points is None) == (normal is None) or (point is None) != (normal is None):
        raise ValueError("%s: give either points, or point and normal" % op)
    rms = used = None
    if points is None:
        o, n = _array(point, 3, "point", op)[0], _direction(normal, "normal", op)
        if inlier_tol is not None:
            raise ValueError("%s: inlier_tol needs points" % op)
    else:
        P = _array(points, 3, "points", op)
        used = np.arange(len(P))
        if len(P) < 3:
            raise ValueError("%s: a plane needs at least 3 points, got %d" % (op, len(P)))
        if inlier_tol is not None:
            tol = _positive(inlier_tol, "inlier_tol", op)
            rng = np.random.default_rng(0)
            best = -1
            for _ in range(500):
                a, b, c = P[rng.choice(len(P), 3, replace=False)]
                m = np.cross(b - a, c - a)
                ln = np.linalg.norm(m)
                if ln <= 1e-12 * np.linalg.norm(b - a) * np.linalg.norm(c - a) or ln == 0:
                    continue
                g = np.abs((P - a) @ (m / ln)) <= tol
                if g.sum() > best:
                    best, used = int(g.sum()), np.flatnonzero(g)
        for _ in range(1 if inlier_tol is None else 5):
            o = P[used].mean(0)
            _, s, vt = np.linalg.svd(P[used] - o, full_matrices=False)
            if len(used) < 3 or s[1] <= 1e-9 * s[0] or s[0] == 0:
                raise ValueError("%s: the points lie on one line or at one place; they do not fix a plane" % op)
            n = vt[2]
            if inlier_tol is not None:
                new = np.flatnonzero(np.abs((P - o) @ n) <= tol)
                if np.array_equal(new, used) or len(new) < 3:
                    break
                used = new
        n = n * (np.sign(n[np.argmax(np.abs(n))]) or 1.0)
        rms = float(np.sqrt(np.mean(((P[used] - o) @ n) ** 2)))
    if toward is not None and (_array(toward, 3, "toward", op)[0] - o) @ n < 0:
        n = -n
    if x_axis is None:
        x = np.eye(3)[0] if abs(n[0]) < 0.9 else np.eye(3)[1]
    else:
        x = _direction(x_axis, "x_axis", op)
    x = x - (x @ n) * n
    if np.linalg.norm(x) < 1e-6:
        raise ValueError("%s: x_axis is perpendicular to the plane" % op)
    x = x / np.linalg.norm(x)
    return {"origin": o.copy(), "axes": np.stack([x, np.cross(n, x), n]), "rms": rms, "inliers": used}


def plane_points_to_xy(frame, points) -> dict:
    """3-D の点を平面へまっすぐ下ろし、平面の座標と高さにする。

    返り値(入力と同じ並び・同じ数なので、番号や色はそのまま対応する): ``xy`` (N,2)・``height`` (N,)(法線の側が正。
    :func:`plane_xy_to_points` に両方渡せば、丸めの範囲で元の点に戻る)。NaN の点は NaN のまま残す。
    カメラの視線に沿って写すのではなく、法線に沿って下ろす。
    """
    o, A = _frame(frame, "plane_points_to_xy")
    q = (_array(points, 3, "points", "plane_points_to_xy", nan=True) - o) @ A.T
    return {"xy": q[:, :2], "height": q[:, 2]}


def plane_xy_to_points(frame, xy, height=0.0) -> np.ndarray:
    """平面の座標 (N,2) と高さから、3-D の点 (N,3) へ戻す。

    ``height``: 平面からの高さ(1 つか N 個、法線の側が正)。0 なら平面の上の点。
    """
    op = "plane_xy_to_points"
    o, A = _frame(frame, op)
    q = _array(xy, 2, "xy", op, nan=True)
    h = np.asarray(height, np.float64).ravel()
    if len(h) not in (1, len(q)):
        raise ValueError("%s: %d heights for %d points" % (op, len(h), len(q)))
    return o + q @ A[:2] + np.broadcast_to(h, len(q))[:, None] * A[2]


def _area(p):
    q = p - p[0]
    x, y = q.T
    return 0.5 * float(x @ np.roll(y, -1) - y @ np.roll(x, -1))


def _inside(p, q):
    """点 ``q`` が輪 ``p`` の中か。"""
    a, b = p, np.roll(p, -1, 0)
    m = (a[:, 1] > q[1]) != (b[:, 1] > q[1])
    a, b = a[m], b[m]
    return bool((a[:, 0] + (q[1] - a[:, 1]) / (b[:, 1] - a[:, 1]) * (b[:, 0] - a[:, 0]) > q[0]).sum() % 2)


def _inner_point(p):
    """輪 ``p`` の内側の点。輪の太さに合わせて選ぶので、どんなに細い輪でも外へ出ない。

    頂点の高さで区切った帯のうち広いものの真ん中に横線を引き、輪の内側になる区間の真ん中を採る。
    """
    ys = np.unique(p[:, 1])
    gap = np.diff(ys)
    a, b = p, np.roll(p, -1, 0)
    best, q = 0.0, (p[0] + p[1]) / 2
    for i in np.argsort(-gap, kind="stable")[:8]:
        if gap[i] <= best:
            break
        y = ys[i] + gap[i] / 2
        m = (a[:, 1] > y) != (b[:, 1] > y)
        x = np.sort(a[m, 0] + (y - a[m, 1]) / (b[m, 1] - a[m, 1]) * (b[m, 0] - a[m, 0]))
        w = x[1::2] - x[::2]
        k = int(np.argmax(w))
        if min(gap[i], w[k]) > best:
            best, q = min(gap[i], w[k]), np.array([x[2 * k] + w[k] / 2, y])
    return q


def _link(a, b, xy):
    """中を左に見る辺 a -> b を輪につなぐ。1 点で触れ合う所では、同じ塊の側へ曲がって輪を分ける。

    -> 輪ごとの辺の番号(点は ``a[辺]``)。"""
    out = {}
    for i, v in enumerate(a.tolist()):
        out.setdefault(v, []).append(i)
    left = np.ones(len(a), bool)
    rings = []
    for s in range(len(a)):
        if not left[s]:
            continue
        ring, e = [], s
        while left[e]:
            left[e] = False
            ring.append(e)
            v = int(b[e])
            go = [i for i in out[v] if left[i] or i == s]
            if len(go) > 1:
                back = xy[a[e]] - xy[v]
                t0 = np.arctan2(back[1], back[0])
                d = xy[b[go]] - xy[v]
                turn = (t0 - np.arctan2(d[:, 1], d[:, 0])) % (2 * np.pi)      # 来た辺から時計回りに最初の辺
                turn[turn < 1e-12] = 2 * np.pi
                e = go[int(np.argmin(turn))]
            elif go:
                e = go[0]
        rings.append(ring)
    return rings


def _polygon(rings, **more) -> dict:
    """向きのそろった輪 -> 返り値の dict(穴の親つき)。大きい外の輪から。"""
    ar = np.array([_area(r) for r in rings]) if rings else np.zeros(0)
    order = np.lexsort((np.arange(len(ar)), -ar))
    rings, ar = [rings[i] for i in order], ar[order]
    outer = np.flatnonzero(ar > 0)
    parent = np.full(len(ar), -1)
    for h in np.flatnonzero(ar < 0):
        q = _inner_point(rings[h])
        for k in outer[::-1]:                                     # 小さい外の輪から
            if ar[k] >= -ar[h] and _inside(rings[k], q):
                parent[h] = k
                break
    for k, v in more.items():
        more[k] = [v[i] for i in order]
    return {"rings": rings, "hole": ar < 0, "parent": parent, "area": float(ar.sum()), **more}


def _rings(polygon, op) -> list:
    if isinstance(polygon, dict):
        if "rings" not in polygon:
            raise ValueError("%s: the polygon dict has no 'rings'" % op)
        polygon = polygon["rings"]
    elif isinstance(polygon, np.ndarray) and polygon.ndim == 2 or (len(polygon) and np.ndim(polygon[0]) == 1):
        polygon = [polygon]
    out = []
    for i, r in enumerate(polygon):
        p = _array(r, 2, "ring %d" % i, op)
        if len(p) > 1 and np.array_equal(p[0], p[-1]):
            p = p[:-1]
        if len(p) < 3:
            raise ValueError("%s: ring %d has fewer than 3 different points" % (op, i))
        out.append(p)
    return out


def plane_points_to_polygon(xy, gap=None) -> dict:
    """平面の上の点の集まりを、へこみと穴も追う多角形で囲む。

    ``xy`` (N,2)(:func:`plane_points_to_xy` の値)。``gap``: 点の無い所のうち、**この直径の円が入る所は外か穴**、入らない所は
    点のすき間とみなす(アルファ形状。円の直径で言う)。None なら点の間隔から決め、使った値を返す: 並んだ点なら間隔の 2.4 倍、
    ばらばらの点なら偶然の空きより大きい値。それより細いへこみや穴は埋まるので、大事な形があれば ``gap`` を自分で決める。

    返り値: ``rings``・``hole``(穴の印)・``parent``(穴を囲む外の輪の番号、外の輪は -1)・``index``(輪ごとの、元の点の番号)・
    ``area``(穴を引いた面積)・``gap``・``n_parts``・``unused``(どの輪の中にも入らなかった点の番号: 離れた点。同じ場所の点も全部)。

    多角形は点そのものを通るので、点が縁まで並んでいても面積は小さめになる。間隔 h の格子では、縁の長さ × 約 h/2 だけ小さく、間隔を
    半分にすると不足も約半分になる(:func:`plane_polygon_to_region` の画素の丸めとは別)。
    """
    from scipy.spatial import Delaunay, QhullError, cKDTree
    op = "plane_points_to_polygon"
    P = _array(xy, 2, "xy", op)
    U, first, same = np.unique(P, axis=0, return_index=True, return_inverse=True)
    if len(U) < 3:
        raise ValueError("%s: needs at least 3 different points, got %d" % (op, len(U)))
    if gap is None:
        k = min(9, len(U) - 1)
        d = cKDTree(U).query(U, k + 1)[0]
        dens = k / (np.pi * np.median(d[:, k]) ** 2)               # 縁の点に引かれないよう中央値
        s = 1 / np.sqrt(dens)
        regular = np.median(d[:, 1]) > 0.75 * s                    # ばらばらの点では 0.47 s
        gap = 2.4 * float(np.median(d[:, 1])) if regular else 2 * 0.75 * s * np.sqrt(np.log(len(U) + 1))
    else:
        gap = _positive(gap, "gap", op)
    # 一番近い点まで gap より遠い点は、どの三角形にも入れない。先に外す(遠くの 1 点が座標を粗くして、近くの形を消さないように)
    core = np.flatnonzero(cKDTree(U).query(U, 2)[0][:, 1] <= gap * (1 + 1e-6))
    tri = np.zeros((0, 3), np.int64)
    try:
        if len(core) > 2:
            mid = U[core].mean(0)
            tri = core[Delaunay((U[core] - mid) / float(np.ptp(U[core], axis=0).max())).simplices]
    except QhullError:
        pass
    if not len(tri):
        d = np.linalg.svd((U - U.mean(0)) / float(np.ptp(U, axis=0).max()), compute_uv=False)
        if d[1] <= 1e-12 * d[0]:
            raise ValueError("%s: the points lie on one line; they enclose no area" % op)
    A, B, C = U[tri[:, 0]], U[tri[:, 1]], U[tri[:, 2]]
    cr = (B - A)[:, 0] * (C - A)[:, 1] - (B - A)[:, 1] * (C - A)[:, 0]
    tri = np.where(cr[:, None] < 0, tri[:, [0, 2, 1]], tri)        # 反時計回りに
    side = np.linalg.norm([B - A, C - B, A - C], axis=2)
    ln = side.prod(0)
    with np.errstate(divide="ignore", invalid="ignore"):
        keep = ln / (2 * np.abs(cr)) <= gap / 2 * (1 + 1e-9)
    keep &= np.abs(cr) > 1e-14 * side.max(0) ** 2                  # 三角形ごとに: 離れた 1 点で近くの三角形を消さない
    tri = tri[keep]
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    n = len(U)
    code, back = e[:, 0] * n + e[:, 1], e[:, 1] * n + e[:, 0]
    e = e[~np.isin(code, back)]                                    # 隣の三角形と分け合わない辺
    e = e[np.lexsort((e[:, 1], e[:, 0]))]
    idx = [e[r, 0] for r in _link(e[:, 0], e[:, 1], U)]
    out = _polygon([U[r] for r in idx], index=[first[r] for r in idx])
    used = np.zeros(n, bool)
    used[tri.ravel()] = True
    out.update(gap=float(gap), n_parts=int((~out["hole"]).sum()),
               unused=np.flatnonzero(~used[same.ravel()]))
    return out


def _grid(grid, op):
    try:
        x0, y0, c = float(grid["x0"]), float(grid["y0"]), float(grid["cell"])
        h, w = (int(v) for v in grid["shape"])
        ok = np.isfinite([x0, y0, c]).all() and c > 0 and h > 0 and w > 0
    except (TypeError, KeyError, ValueError):
        ok = False
    if not ok:
        raise ValueError("%s: grid must be a dict with x0, y0, cell > 0 and shape (rows, columns)" % op)
    if h * w > _MAX_PIXELS:
        raise ValueError("%s: the region would have %d x %d pixels; use a larger cell" % (op, h, w))
    return x0, y0, c, h, w


def plane_polygon_to_region(polygon, cell=None, *, grid=None) -> dict:
    """平面の多角形(穴つき)を、領域の画像にする。

    ``cell``: 1 画素の大きさ [平面の単位]。画像の範囲は多角形に 1 画素の余白を付けて決め、左と上の端を画素の境に合わせる。決まった画像に合わせる時は ``grid`` を
    渡す(``{"x0", "y0", "cell", "shape"}``、モジュールの説明を参照)。画素の**中心**が中にある画素を採る。縁の上にちょうど乗る
    中心は片側だけ採るので、辺を分け合う 2 つの多角形が同じ画素を取り合う事も、すき間が空く事も無い。

    返り値: ``region`` (H,W) bool・``grid``・``area``(画素数 × 画素の面積)・``n_outside_rings``(画像の外へはみ出した輪の数)。
    面積のずれは、おおよそ縁の画素の数の平方根に比例し、画素を半分にすると平均で 1/3 ほどになる(まっすぐな縁が画素の列と
    そろう形では 1/2)。1 画素より細い所は消える事がある。
    """
    op = "plane_polygon_to_region"
    R = _rings(polygon, op)
    if (cell is None) == (grid is None):
        raise ValueError("%s: give either cell or grid" % op)
    if grid is None:
        c = _positive(cell, "cell", op)
        P = np.concatenate(R) if R else np.zeros((1, 2))
        lo, hi = P.min(0), P.max(0)
        # 多角形の左上の端を画素の境に合わせる: 軸にそろった縁が画素の中心の上に来ない
        w, h = (np.ceil((hi - lo) / c * (1 - 1e-12)).astype(np.int64) + 2).tolist()
        grid = {"x0": float(lo[0] - c / 2), "y0": float(hi[1] + c / 2), "cell": c, "shape": (h, w)}
    x0, y0, c, h, w = _grid(grid, op)
    flip = np.zeros((h, w + 1), np.int64)
    out = 0
    for p in R:
        q = np.stack([(p[:, 0] - x0) / c, (y0 - p[:, 1]) / c], 1)  # (列, 行)
        out += bool((q < -0.5).any() or (q > [w - 0.5, h - 0.5]).any())
        a, b = q, np.roll(q, -1, 0)
        r0 = np.clip(np.ceil(np.minimum(a[:, 1], b[:, 1])), 0, h).astype(np.int64)      # 行の中心 r: 下端 <= r < 上端
        r1 = np.clip(np.ceil(np.maximum(a[:, 1], b[:, 1])), 0, h).astype(np.int64)
        n = r1 - r0
        k = np.repeat(np.arange(len(q)), n)
        r = r0[k] + np.arange(len(k)) - np.repeat(np.cumsum(n) - n, n)
        # 端点を並べ替えて計算し、辺を逆にたどっても同じビットになるようにする(分け合う辺で食い違わない)
        s = a[k, 1] > b[k, 1]
        u, v = np.where(s[:, None], b[k], a[k]), np.where(s[:, None], a[k], b[k])
        x = u[:, 0] + (r - u[:, 1]) / (v[:, 1] - u[:, 1]) * (v[:, 0] - u[:, 0])
        np.add.at(flip, (r, np.clip(np.ceil(x), 0, w).astype(np.int64)), 1)
    region = np.cumsum(flip, axis=1)[:, :w] % 2 == 1
    return {"region": region, "grid": {"x0": x0, "y0": y0, "cell": c, "shape": (h, w)},
            "area": float(region.sum()) * c * c, "n_outside_rings": out}


def plane_region_to_polygon(region, grid=None) -> dict:
    """領域の画像を、画素の縁をたどる穴つきの多角形にする(戻すと 1 画素も違わない)。

    ``region`` (H,W): 0 でない所が中。``grid``: :func:`plane_polygon_to_region` の返り値の ``grid``。None なら 1 画素 = 1、
    ``x = 列``、``y = -行``。角だけで触れ合う画素は別の塊に分ける(4 近傍)。まっすぐ続く縁の点は省く。

    返り値: ``rings``・``hole``・``parent``・``area``(画素数 × 画素の面積と一致)・``n_parts``。縁は階段なので、斜めの縁の
    **長さ**は最大 1.41 倍に出て、画素を細かくしても減らない(面積は正しい)。長さが要る時は、
    領域を ``gen_contour_region_xld`` → ``smooth_contours_xld``(a = 1)へ通した、なめらかな輪郭で測る(半径 60 画素の円で誤差 0.1 %)。
    """
    op = "plane_region_to_polygon"
    M = np.ma.filled(region, 0) if isinstance(region, np.ma.MaskedArray) else np.asarray(region)
    if M.ndim != 2 or M.size == 0:
        raise ValueError("%s: region must be (H, W), got shape %r" % (op, M.shape))
    M = M != 0
    h, w = M.shape
    if grid is None:
        grid = {"x0": 0.0, "y0": 0.0, "cell": 1.0, "shape": (h, w)}
    x0, y0, c, gh, gw = _grid(grid, op)
    if (gh, gw) != (h, w):
        raise ValueError("%s: the grid is for %d x %d pixels, the region has %d x %d" % (op, gh, gw, h, w))
    E = np.pad(M, 1)
    m, W = E[1:-1, 1:-1], w + 1
    a, b = [], []
    # 画素 (r, c) の角は (r, c) .. (r+1, c+1)。y が上向きの系で、中を左に見る向き
    for free, s, t in ((~E[2:, 1:-1], (1, 0), (1, 1)), (~E[1:-1, 2:], (1, 1), (0, 1)),
                       (~E[:-2, 1:-1], (0, 1), (0, 0)), (~E[1:-1, :-2], (0, 0), (1, 0))):
        r, k = np.nonzero(m & free)
        a.append((r + s[0]) * W + k + s[1])
        b.append((r + t[0]) * W + k + t[1])
    a, b = np.concatenate(a), np.concatenate(b)
    ids, inv = np.unique(np.concatenate([a, b]), return_inverse=True)
    rr, cc = np.divmod(ids, W)
    q = np.stack([cc, -rr], 1).astype(np.float64)
    rings = []
    for r in _link(inv[:len(a)], inv[len(a):], q):
        p = q[inv[r]]
        d0, d1 = p - np.roll(p, 1, 0), np.roll(p, -1, 0) - p
        p = p[(d0 != d1).any(1)]                                   # 曲がり角だけ(辺はどれも長さ 1)
        rings.append(np.stack([x0 + (p[:, 0] - 0.5) * c, y0 + (p[:, 1] + 0.5) * c], 1))
    out = _polygon(rings)
    out["n_parts"] = int((~out["hole"]).sum())
    return out


def plane_polygon_to_points(frame, polygon, step=None, *, fill=False) -> dict:
    """平面の上の多角形を、3-D の輪郭と点群へ戻す。

    ``step`` [平面の単位]: 辺をこの間隔より細かく刻む(角の点はそのまま残す)。None なら角の点だけ。``fill=True``(``step`` が要る)
    なら、中も ``step`` の格子で埋める。

    返り値: ``contours``(輪ごとの (N,3)、輪の順と向きは入力のまま)・``points`` (M,3)(全部の輪の点、続けて中の点)・``ring``
    (M,)(その点の輪の番号、中の点は -1)・``normal`` (3,)(平面の法線)。平面からの高さは 0(点群から来た時の凹凸は失われている)。
    """
    op = "plane_polygon_to_points"
    _frame(frame, op)
    R = _rings(polygon, op)
    if step is not None:
        step = _positive(step, "step", op)
    elif fill:
        raise ValueError("%s: fill=True needs a step" % op)
    xy, ring = [], []
    for i, p in enumerate(R):
        if step is not None:
            d = np.roll(p, -1, 0) - p
            n = np.maximum(np.ceil(np.hypot(*d.T) / step * (1 - 1e-12)).astype(np.int64), 1)
            k = np.repeat(np.arange(len(p)), n)
            j = np.arange(len(k)) - np.repeat(np.cumsum(n) - n, n)
            p = p[k] + (j / n[k])[:, None] * d[k]
        xy.append(p)
        ring.append(np.full(len(p), i))
    lines = [plane_xy_to_points(frame, p) for p in xy]
    if fill and R:
        g = plane_polygon_to_region(R, step)
        r, c = np.nonzero(g["region"])
        xy.append(np.stack([g["grid"]["x0"] + c * step, g["grid"]["y0"] - r * step], 1))
        ring.append(np.full(len(r), -1))
    q = np.concatenate(xy) if xy else np.zeros((0, 2))
    return {"contours": lines, "points": plane_xy_to_points(frame, q), "ring": np.concatenate(ring) if ring else np.zeros(0, np.int64),
            "normal": np.array(frame["axes"][2], np.float64)}
