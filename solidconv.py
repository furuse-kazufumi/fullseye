# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""solidconv — 平らな形と立体の行き来: 多角形 -> メッシュ、メッシュ -> 断面・影、基本の形 -> メッシュ。

決まり (この 1 か所にまとめる):

* **メッシュ**は ``(V, F)``。面は外から見て反時計回り(法線が外向き)。ここで作る立体は**閉じている**: どの辺も、ちょうど 2 枚の
  三角形が逆向きに分け合う。
* **多角形・平面の系・領域**は :mod:`planeconv` と同じ(外の輪は反時計回り、穴は時計回り、領域の行は下向き)。
* 領域からメッシュを作る時は、:func:`planeconv.plane_region_to_polygon` で多角形にしてから渡す。
* 長さの単位は渡したまま。
"""
from __future__ import annotations

import numpy as np

from planeconv import (_area, _array, _frame, _grid, _inner_point, _inside, _link, _polygon, _positive, _rings, plane_frame, plane_points_to_xy,
                       plane_xy_to_points)

__all__ = ["mesh_extrude_polygon", "mesh_revolve_polygon", "mesh_cut_by_plane", "mesh_shadow_region", "mesh_from_shape"]


def _mesh(mesh, op):
    from mesh import _integer_faces
    try:
        V, F = mesh
    except (TypeError, ValueError):
        raise ValueError("%s: the mesh must be (V, F)" % op) from None
    V = _array(V, 3, "V", op)
    F = _integer_faces(F, "F", op) if np.size(F) else np.zeros((0, 3), np.int64)
    if F.ndim != 2 or F.shape[1] != 3 or (F.size and (F.min() < 0 or F.max() >= len(V))):
        raise ValueError("%s: F must be (M, 3) vertex numbers within V" % op)
    return V, F.astype(np.int64)


def _count(n, least, name, op):
    if isinstance(n, bool) or not isinstance(n, (int, np.integer)) or n < least:
        raise ValueError("%s: %s must be a whole number >= %d, got %r" % (op, name, least, n))
    return int(n)


# --------------------------------------------------------------------------- #
# 多角形を三角形に                                                              #
# --------------------------------------------------------------------------- #
def _cross(a, b, c):
    return (b[..., 0] - a[..., 0]) * (c[..., 1] - a[..., 1]) - (b[..., 1] - a[..., 1]) * (c[..., 0] - a[..., 0])


def _bridge(loop, hole, X):
    """穴の輪 ``hole`` を外の輪 ``loop`` に 1 本の橋でつなぐ(どちらも点の番号の list)。"""
    H = X[hole]
    k = int(np.lexsort((H[:, 1], -H[:, 0]))[0])                    # 一番右の点から右へ
    m = H[k]
    P = X[loop]
    Q = np.roll(P, -1, 0)
    hit = (P[:, 1] <= m[1]) & (Q[:, 1] > m[1])                     # 外の輪は反時計回り: 右側の辺は上向き
    with np.errstate(divide="ignore", invalid="ignore"):
        x = P[:, 0] + (m[1] - P[:, 1]) / (Q[:, 1] - P[:, 1]) * (Q[:, 0] - P[:, 0])
    x = np.where(hit & (x >= m[0]), x, np.inf)
    e = int(np.argmin(x))
    if not np.isfinite(x[e]):
        raise ValueError("a hole is not inside its outer ring")
    p = e if P[e, 0] > Q[e, 0] else (e + 1) % len(loop)
    # 橋の候補 p が隠れていれば、三角形 (m, 交点, p) の中のへこんだ点のうち、水平に一番近い向きの点
    I = np.array([x[e], m[1]])
    tri = np.array([m, I, X[loop[p]]])
    if _cross(*tri) < 0:
        tri = tri[[0, 2, 1]]
    inside = (_cross(tri[0], tri[1], P) >= 0) & (_cross(tri[1], tri[2], P) >= 0) & (_cross(tri[2], tri[0], P) >= 0)
    inside &= (_cross(np.roll(P, 1, 0), P, Q) < 0) & (P[:, 0] >= m[0])
    inside[p] = True
    c = np.flatnonzero(inside)
    d = P[c] - m
    r = np.hypot(*d.T)
    order = np.lexsort((r, np.abs(np.arctan2(d[:, 1], d[:, 0]))))
    for j in c[order]:                                             # 同じ点を 2 度通る輪では、橋が中を通る側を選ぶ
        a, b, z = X[loop[j - 1]], X[loop[j]], X[loop[(j + 1) % len(loop)]]
        u, w = _cross(a, b, m) > 0, _cross(b, z, m) > 0
        if (u and w) if _cross(a, b, z) > 0 else (u or w):
            p = int(j)
            break
    return loop[:p + 1] + hole[k:] + hole[:k + 1] + loop[p:]


def _ears(loop, X):
    """1 本の輪(点の番号、反時計回り)を耳切りで三角形に。-> (n - 2, 3)"""
    n = len(loop)
    P = X[loop]
    idx = np.asarray(loop)
    nxt, prv = np.roll(np.arange(n), -1), np.roll(np.arange(n), 1)
    turn = _cross(P[prv], P, P[nxt])
    alive = np.ones(n, bool)
    refl = turn <= 0
    out = []
    i, tried, left = 0, 0, n
    loose = 0
    R = np.flatnonzero(refl)                                       # へこんだ点は減るだけ。x の順に並べ、耳の幅の中だけ見る
    R = R[np.argsort(P[R, 0], kind="stable")]
    Rx, seen = P[R, 0], n
    while left > 3:
        a, c = prv[i], nxt[i]
        good = turn[i] > 0 or loose == 2
        if good and loose < 2:
            tri = P[[a, i, c]]
            lo, hi = tri.min(0), tri.max(0)
            r = R[np.searchsorted(Rx, lo[0]):np.searchsorted(Rx, hi[0], "right")]
            r = r[refl[r] & alive[r] & (P[r, 1] >= lo[1]) & (P[r, 1] <= hi[1])]
            if len(r):
                q = P[r]
                same = (q == P[a]).all(1) | (q == P[i]).all(1) | (q == P[c]).all(1)
                hit = (_cross(P[a], P[i], q) >= 0) & (_cross(P[i], P[c], q) >= 0) & (_cross(P[c], P[a], q) >= (0 if loose == 0 else 1e-300))
                good = not (hit & ~same).any()
        if good:
            out.append((a, i, c))
            alive[i] = False
            nxt[a], prv[c] = c, a
            left -= 1
            for j in (a, c):
                turn[j] = _cross(P[prv[j]], P[j], P[nxt[j]])
                refl[j] = turn[j] <= 0
            if left < 0.75 * seen:
                R = R[refl[R] & alive[R]]
                Rx, seen = P[R, 0], left
            tried, loose = 0, 0
            i = nxt[c] if left > 3 else c                          # 隣は飛ばす: 扇形の細い三角形を減らす
            continue
        i = nxt[i]
        tried += 1
        if tried > left:
            tried, loose = 0, loose + 1
            if loose > 2:
                break
    out.append((prv[i], i, nxt[i]))
    return idx[np.array(out)]


def _triangulate(rings, hole, parent):
    """向きのそろった輪の組 -> ``(点 (N,2), 三角形 (M,3))``。点は輪の順(足しも消しもしない)。"""
    X = np.concatenate(rings)
    start = np.cumsum([0] + [len(r) for r in rings])
    size = float(np.ptp(X, axis=0).max())
    # 同じ場所を 2 度通る点は、判定の時だけ中の側へわずかに寄せて離す
    _, inv, cnt = np.unique(X, axis=0, return_inverse=True, return_counts=True)
    Y = (X - X.min(0)) / size
    twice = cnt[inv.ravel()] > 1
    if twice.any():
        for s, e in zip(start, start[1:]):
            p = Y[s:e].copy()
            d0, d1 = p - np.roll(p, 1, 0), np.roll(p, -1, 0) - p
            l0, l1 = np.hypot(*d0.T), np.hypot(*d1.T)
            d0, d1 = d0 / l0[:, None], d1 / l1[:, None]
            m = np.stack([-(d0 + d1)[:, 1], (d0 + d1)[:, 0]], 1)   # 進む向きの左 = 中
            g = twice[s:e]
            Y[s:e][g] += 1e-6 * np.minimum(l0, l1)[g, None] * m[g]
    T = []
    for k in np.flatnonzero(~hole):
        loop = list(range(start[k], start[k + 1]))
        kids = np.flatnonzero(parent == k)
        kids = kids[np.argsort([-Y[start[h]:start[h + 1], 0].max() for h in kids], kind="stable")] if len(kids) else kids
        for h in kids:
            loop = _bridge(loop, list(range(start[h], start[h + 1])), Y)
        T.append(_ears(loop, Y))
    return X, np.concatenate(T) if T else np.zeros((0, 3), np.int64)


def _depth(R, ar):
    """輪ごとに、その輪の内側の点を囲む、より大きい輪の数。輪どうしは突き抜けないので、内側のどの点で調べても同じ。"""
    lo, hi = np.array([r.min(0) for r in R]), np.array([r.max(0) for r in R])
    out = np.zeros(len(R), np.int64)
    for i, r in enumerate(R):
        q = _inner_point(r)
        near = (np.abs(ar) > abs(ar[i])) & (lo <= q).all(1) & (q <= hi).all(1)
        out[i] = sum(bool(np.all(_inside(R[j], q))) for j in np.flatnonzero(near))
    return out


def _crossing(rings):
    """ほかの辺を突き抜ける辺があれば、その場所 (x, y)。触れるだけの辺は数えない。"""
    A = np.concatenate(rings)
    B = np.concatenate([np.roll(r, -1, 0) for r in rings])
    lo, hi = np.minimum(A, B), np.maximum(A, B)
    o = np.argsort(lo[:, 0], kind="stable")
    A, B, lo, hi = A[o], B[o], lo[o], hi[o]
    cnt = np.searchsorted(lo[:, 0], hi[:, 0], "right") - np.arange(len(A)) - 1
    edge = np.concatenate([[0], np.cumsum(cnt)])
    i0 = 0
    while i0 < len(A):
        i1 = max(i0 + 1, int(np.searchsorted(edge, edge[i0] + 2_000_000, "right")) - 1)
        i = np.repeat(np.arange(i0, i1), cnt[i0:i1])
        j = i + 1 + np.arange(len(i)) - (edge[i] - edge[i0])
        g = (lo[i, 1] <= hi[j, 1]) & (lo[j, 1] <= hi[i, 1])
        i, j = i[g], j[g]
        eps = 1e-12 * np.hypot(*(B[i] - A[i]).T) * np.hypot(*(B[j] - A[j]).T)
        a, b, c, d = _cross(A[i], B[i], A[j]), _cross(A[i], B[i], B[j]), _cross(A[j], B[j], A[i]), _cross(A[j], B[j], B[i])
        hit = (((a > eps) & (b < -eps)) | ((a < -eps) & (b > eps))) & (((c > eps) & (d < -eps)) | ((c < -eps) & (d > eps)))
        if hit.any():
            k = int(np.flatnonzero(hit)[0])
            return A[i[k]] + c[k] / (c[k] - d[k]) * (B[i[k]] - A[i[k]])
        i0 = i1
    return None


def _doubled(rings):
    """向きをそろえた輪が同じ場所を 2 度覆っていれば、その高さ y。

    辺が突き抜け合わないので、頂点の高さで区切った帯の中では辺の順が変わらない。帯の真ん中で左から右へ数え、巻き数が
    どこでも 0 か 1 なら重なりは無い。
    """
    A = np.concatenate(rings)
    B = np.concatenate([np.roll(r, -1, 0) for r in rings])
    ys = np.unique(A[:, 1])
    tol = 1e-9 * float(np.ptp(A, axis=0).max())
    i0, i1 = np.searchsorted(ys, A[:, 1]), np.searchsorted(ys, B[:, 1])
    sign = np.where(i0 > i1, 1, -1)                                # 下向きの辺の右が中(外の輪は反時計回り)
    lo, hi = np.minimum(i0, i1), np.maximum(i0, i1)
    load = np.cumsum(np.bincount(lo, minlength=len(ys)) - np.bincount(hi, minlength=len(ys)))[:-1]
    s0 = 0
    total = np.concatenate([[0], np.cumsum(load)])
    while s0 < len(load):
        s1 = max(s0 + 1, int(np.searchsorted(total, total[s0] + 2_000_000, "right")) - 1)
        a, b = np.maximum(lo, s0), np.minimum(hi, s1)
        e = np.flatnonzero(b > a)
        cnt = (b - a)[e]
        k = np.repeat(e, cnt)
        slab = a[k] + np.arange(len(k)) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        y = (ys[slab] + ys[slab + 1]) / 2
        x = A[k, 0] + (y - A[k, 1]) / (B[k, 1] - A[k, 1]) * (B[k, 0] - A[k, 0])
        o = np.lexsort((x, slab))
        x, slab, w = x[o], slab[o], np.cumsum(sign[k][o])          # どの帯も合計 0
        last = np.append((slab[1:] != slab[:-1]) | (x[1:] - x[:-1] > tol), True)
        bad = last & ((w < 0) | (w > 1))
        if bad.any():
            q = slab[np.flatnonzero(bad)[0]]
            return float(ys[q] + ys[q + 1]) / 2
        s0 = s1
    return None


def _oriented(polygon, op):
    """受け取った輪を、入れ子の深さで外と穴に分けて向きをそろえる。"""
    R = _rings(polygon, op)
    if not R:
        raise ValueError("%s: the polygon has no rings" % op)
    R = [r[(r != np.roll(r, 1, 0)).any(1)] for r in R]
    ar = np.array([_area(r) if len(r) > 2 else 0.0 for r in R])
    if (ar == 0).any():
        raise ValueError("%s: ring %d encloses no area" % (op, int(np.flatnonzero(ar == 0)[0])))
    at = _crossing(R)
    if at is not None:
        raise ValueError("%s: the rings cross themselves or each other near (%g, %g)" % (op, *at))
    hole = _depth(R, ar) % 2 == 1
    if isinstance(polygon, dict) and "hole" in polygon:
        said = np.asarray(polygon["hole"], bool)
        if said.shape != hole.shape or (said != hole).any():
            raise ValueError("%s: the hole marks do not fit the nesting of the rings (expected %s)" % (op, hole.tolist()[:20]))
    R = [r if (a < 0) == h else r[::-1] for r, a, h in zip(R, ar, hole)]
    y = _doubled(R)
    if y is not None:
        raise ValueError("%s: the rings overlap near y = %g" % (op, y))
    return _polygon(R)


def _capped(polygon, op):
    p, e = _oriented(polygon, op), np.zeros((0, 2), np.int64)
    for again in (False, True):
        if again:                                                  # 輪どうしが点で触れている: その点で輪をつなぎ直す
            U, inv = np.unique(np.concatenate(p["rings"]), axis=0, return_inverse=True)
            inv = inv.ravel()
            a, b = inv[e[:, 0]], inv[e[:, 1]]
            p = _polygon([U[a[r]] for r in _link(a, b, U)])
        n = np.cumsum([0] + [len(r) for r in p["rings"]])
        e = np.concatenate([np.stack([s + np.arange(len(r)), s + (np.arange(len(r)) + 1) % len(r)], 1) for s, r in zip(n, p["rings"])])
        try:
            X, T = _triangulate(p["rings"], p["hole"], p["parent"])
        except ValueError:
            continue
        a = 0.5 * _cross(X[T[:, 0]], X[T[:, 1]], X[T[:, 2]])
        if np.abs(a).sum() <= p["area"] * (1 + 1e-6):
            return p, X, T, e
    raise ValueError("%s: could not split the polygon into triangles; its rings may run too close to each other" % op)


# --------------------------------------------------------------------------- #
# 多角形 -> 立体                                                                #
# --------------------------------------------------------------------------- #
def mesh_extrude_polygon(polygon, height, frame=None, *, base=0.0):
    """穴つきの多角形に厚みを付けて、閉じたメッシュにする(押し出し)。

    ``polygon``: :mod:`planeconv` の多角形(dict、(N,2)、輪の list)。印の無い輪は、入れ子の深さで外と穴に分ける。
    ``height``: 厚み。平面の法線の側へ ``base`` から ``base + height`` まで。負なら反対側へ。``frame``: 平面の系
    (:func:`planeconv.plane_frame`)。None なら世界の x-y 平面で、z へ押し出す。
    領域からは :func:`planeconv.plane_region_to_polygon` を通す。

    返り値 ``(V, F)``: 前半の N 点が底、後半の N 点が上(多角形の点の順。同じ点の繰り返しは 1 つにし、
    輪どうしが点で触れ合う時はその点で輪をつなぎ直すので、順が変わる)。面は、底、上、側面の順。閉じていて
    (どの辺もちょうど 2 枚)、体積は丸めの範囲で **多角形の面積 × 厚み**。平らな面の三角形は細長い物が混ざる(形は正しい)。
    点が多いと遅い: 縁の点が 4 千で 0.4 秒、4 万で 27 秒。
    輪が交わる、重なる、``hole`` の印が入れ子と合わない時は ``ValueError``。
    """
    op = "mesh_extrude_polygon"
    if np.ndim(height) or not np.isfinite(height) or height == 0 or not np.isfinite(base):
        raise ValueError("%s: height must be a finite number other than 0" % op)
    f = plane_frame(point=[0, 0, 0], normal=[0, 0, 1]) if frame is None else frame
    _frame(f, op)
    _, X, T, e = _capped(polygon, op)
    lo, hi = sorted((float(base), float(base) + float(height)))
    n = len(X)
    a, b = e.T
    V = np.concatenate([plane_xy_to_points(f, X, lo), plane_xy_to_points(f, X, hi)])
    F = np.concatenate([T[:, ::-1], T + n, np.stack([a, b, b + n], 1), np.stack([a, b + n, a + n], 1)])
    return V, F


def mesh_revolve_polygon(polygon, n=64, *, axis_point=(0.0, 0.0, 0.0), axis=(0.0, 0.0, 1.0), angle_deg=360.0):
    """穴つきの多角形を軸のまわりに回して、閉じたメッシュにする(回転体)。

    ``polygon`` の x は軸からの距離(0 以上)、y は軸に沿った位置(``axis_point`` が 0、``axis`` の向きが正)。``n``: 1 周を何等分
    するか(3 以上)。``angle_deg``: 回す角度(0 より大きく 360 まで)。360 未満なら両端に平らなふたが付き、分割の数は ``n`` に
    角度の割合を掛けて切り上げる。角度は ``axis`` の側から見て反時計回り。軸の上の点は 1 点にまとめる。

    返り値 ``(V, F)``。閉じている。円を n 角形にするので体積は小さめで、真の値(面積 × 重心の描く円周)の
    ``sin(t) / t`` 倍(t = 1 等分の角度)。n = 64 で −0.16 %、刻みを半分にすると不足は 1/4。

    なめらかな NURBS の断面を回した曲面の点の格子は ``nurbs_revolve``(三角形・穴・ふたは無い)。
    """
    op = "mesh_revolve_polygon"
    n = _count(n, 3, "n", op)
    if np.ndim(angle_deg) or not 0 < angle_deg <= 360:
        raise ValueError("%s: angle_deg must be in (0, 360]" % op)
    p, X, T, e = _capped(polygon, op)
    if X[:, 0].min() < 0:
        raise ValueError("%s: x is the distance from the axis and must be >= 0 (smallest: %g)" % (op, X[:, 0].min()))
    f = plane_frame(point=axis_point, normal=axis)
    full = angle_deg == 360
    m = n if full else max(1, int(np.ceil(n * angle_deg / 360 - 1e-9)))
    if not full and angle_deg / m >= 180:
        m = 2
    k = m if full else m + 1
    t = np.radians(angle_deg) * np.arange(k) / m
    on = X[:, 0] == 0
    N = len(X)
    # 点の番号: 軸の上の点は 1 つ、他は角度ごと
    num = np.empty((k, N), np.int64)
    num[:, on] = np.arange(on.sum())
    num[:, ~on] = on.sum() + np.arange(k * int((~on).sum())).reshape(k, -1)
    xy = np.stack([np.cos(t)[:, None] * X[:, 0], np.sin(t)[:, None] * X[:, 0]], -1)
    V = np.empty((num.max() + 1, 3))
    V[num.ravel()] = plane_xy_to_points(f, xy.reshape(-1, 2), np.tile(X[:, 1], k))
    F = []
    a, b = e.T
    for i in range(m):
        s, u = num[i], num[(i + 1) % k]
        # 断面 (r, z) の反時計回りの辺 a -> b の外は右側
        F += [np.stack([s[a], u[a], u[b]], 1), np.stack([s[a], u[b], s[b]], 1)]
    if not full:                                                   # 軸の上の辺は 2 枚のふたが分け合う
        F += [num[0][T], num[-1][T][:, ::-1]]
    F = np.concatenate(F)
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0])]
    return V, F


# --------------------------------------------------------------------------- #
# 立体 -> 断面・影                                                              #
# --------------------------------------------------------------------------- #
def _height_error(V, frame) -> np.ndarray:
    """頂点ごとの、平面からの高さの丸めの幅。これより小さい高さは「平面に載っている」とみなす。

    高さは ``sum(n_i (V_i - o_i))``。法線の成分が 0 の向きの座標は、いくら大きくても高さの誤差にならない。だから成分ごとに
    足す: 座標そのものの丸め(数回分)、差と積の丸め、法線の丸め(平面に沿って遠い頂点ほど効く)。
    """
    o, n = np.asarray(frame["origin"], np.float64), np.abs(np.asarray(frame["axes"], np.float64)[2])
    d, eps = np.abs(V - o), np.finfo(np.float64).eps
    return 8 * eps * ((np.abs(V) + np.abs(o)) @ n) + 1e-13 * (d @ n) + 4 * eps * d.sum(1)


def mesh_cut_by_plane(mesh, frame, *, side="above") -> dict:
    """メッシュを好きな平面で切り、閉じた輪(穴つきの多角形)と、閉じない線を分けて返す。

    ``frame``: 平面の系(:func:`planeconv.plane_frame`)。``side``: 平面に**ちょうど載る**頂点・辺・面の決まり。``"above"``
    (既定)は、平面から法線の側へ限りなく小さく動いた所の断面、``"below"`` は反対側。だから、平面に載った箱の底の面は
    ``"above"`` で輪郭になり、上の面は何も出ない(``"below"`` では逆)。平面に触れるだけの頂点や辺も出ない。
    ずらす計算はしない: 頂点の高さが 0 かどうかだけで決めるので、点は平面の上のまま。

    返り値: ``rings``・``hole``・``parent``・``area``・``n_parts``(:mod:`planeconv` の多角形と同じ形で、そのまま領域や押し出しに
    渡せる)・``face``(輪ごとに、各点から次の点までの線を作った三角形の番号。色や番号を運ぶのに使う)・``lines``(閉じない線
    (N,2) の list)・``line_face``・``frame``・``inside_out``(面が内向きだったので輪の向きを直した時 True)・``reason``(閉じない線が
    ある、内向き、何も切れない、の説明。普通は空)。

    場所が同じ頂点は 1 つとみなす(ばらばらの三角形のファイルでもつながる)。わずかに離れた頂点はつなげず、``lines`` に出る
    (先に ``weld_vertices`` で溶接する)。
    立体どうしが重なっているメッシュでは輪も重なり、``area`` は重なりを 2 度数える。平面 z = 一定を積み重ねる用途は
    ``mesh_slice_stack``。
    """
    op = "mesh_cut_by_plane"
    if side not in ("above", "below"):
        raise ValueError("%s: side must be 'above' or 'below', got %r" % (op, side))
    V, F = _mesh(mesh, op)
    q = plane_points_to_xy(frame, V)
    h, P = q["height"], q["xy"]
    h = np.where(np.abs(h) <= _height_error(V, frame), 0.0, h)
    U, same = np.unique(V, axis=0, return_inverse=True)
    G = same.ravel()[F]
    keep = np.flatnonzero((G[:, 0] != G[:, 1]) & (G[:, 1] != G[:, 2]) & (G[:, 2] != G[:, 0]))
    G = G[keep]
    hu, pu = np.zeros(len(U)), np.zeros((len(U), 2))
    hu[same.ravel()], pu[same.ravel()] = h, P
    up = hu > 0 if side == "above" else hu >= 0
    s = up[G]
    cut = s.any(1) & ~s.all(1)
    G, keep, s = G[cut], keep[cut], s[cut]
    n = len(U)
    ends = np.zeros((len(G), 2), np.int64)                         # (下がる辺, 上がる辺)の交点の番号
    for k in range(3):
        i, j = G[:, k], G[:, (k + 1) % 3]
        si, sj = s[:, k], s[:, (k + 1) % 3]
        lo, hi = np.minimum(i, j), np.maximum(i, j)
        code = np.where(hu[i] == 0, i * (n + 1), np.where(hu[j] == 0, j * (n + 1), lo * n + hi + n * (n + 1)))
        ends[:, 0] = np.where(si & ~sj, code, ends[:, 0])
        ends[:, 1] = np.where(~si & sj, code, ends[:, 1])
    ids, inv = np.unique(ends, return_inverse=True)
    inv = inv.reshape(-1, 2)
    vert = ids < n * (n + 1)
    Q = np.empty((len(ids), 2))
    Q[vert] = pu[ids[vert] // (n + 1)]
    lo, hi = np.divmod(ids[~vert] - n * (n + 1), n)
    w = (hu[lo] / (hu[lo] - hu[hi]))[:, None]
    Q[~vert] = pu[lo] + w * (pu[hi] - pu[lo])
    ok = inv[:, 0] != inv[:, 1]
    a, b, f = inv[ok, 0], inv[ok, 1], keep[ok]
    # 行きと帰りが重なる線(平面に載った辺を、両側の三角形が逆向きに出す)は幅が無いので消す
    m = len(ids)
    if len(a):
        order = np.lexsort((f, b, a))
        a, b, f = a[order], b[order], f[order]
        fw, bw = a * m + b, b * m + a
        rank = np.arange(len(fw)) - np.searchsorted(fw, fw)
        twin = np.searchsorted(fw, bw, "right") - np.searchsorted(fw, bw)
        live = rank >= twin
        a, b, f = a[live], b[live], f[live]
    out_, in_ = np.bincount(a, minlength=m), np.bincount(b, minlength=m)
    lines, line_face = [], []
    used = np.zeros(len(a), bool)
    if (out_ != in_).any():                                        # 閉じない線: 出る方が多い点から
        go = {}
        for e, v in enumerate(a.tolist()):
            go.setdefault(v, []).append(e)
        for v in np.repeat(np.arange(m), np.maximum(out_ - in_, 0)).tolist():
            path = []
            while go.get(v):
                e = go[v].pop(0)
                used[e] = True
                path.append(e)
                v = int(b[e])
            if path:
                lines.append(np.concatenate([Q[a[path]], Q[b[path[-1:]]]]))
                line_face.append(f[path])
    a, b, f = a[~used], b[~used], f[~used]
    loops = [r for r in _link(a, b, Q) if len(r) > 2]
    rings, face = [Q[a[r]] for r in loops], [f[r] for r in loops]
    solid = [abs(_area(r)) > 0 for r in rings]
    rings, face = [r for r, g in zip(rings, solid) if g], [r for r, g in zip(face, solid) if g]
    flip = sum(_area(r) for r in rings) < 0
    if flip:
        rings, face = [r[::-1] for r in rings], [np.roll(g[::-1], -1) for g in face]
    out = _polygon(rings, face=face)
    why = []
    if lines:
        why.append("%d line(s) do not close: the mesh has an open edge, or faces wound the other way" % len(lines))
    if flip:
        why.append("the faces of the mesh point inward")
    if not rings and not lines:
        why.append("the plane does not cut the mesh")
    out.update(n_parts=int((~out["hole"]).sum()), lines=lines, line_face=line_face, frame=frame, inside_out=bool(flip),
               reason="; ".join(why))
    return out


def mesh_shadow_region(mesh, frame, cell=None, *, grid=None) -> dict:
    """メッシュを平面へまっすぐ写した影を、領域の画像にする(平行な光、面の向きは問わない)。

    光は平面の法線に沿う。別の向きの影は、その向きを法線にした ``frame`` を渡す。``cell``・``grid`` と画素の決まりは
    :func:`planeconv.plane_polygon_to_region` と同じ: 画素の**中心**が影の中にある画素を採る。閉じていないメッシュでもよい。

    返り値: ``region`` (H,W) bool・``grid``・``area``・``n_outside``(画像の外へはみ出した三角形の数)。輪郭が要る時は
    :func:`planeconv.plane_region_to_polygon` へ。カメラから見た(遠近のある)影は ``view_render`` の ``object_id`` か
    ``render_mesh`` の ``silhouette``。
    """
    op = "mesh_shadow_region"
    V, F = _mesh(mesh, op)
    P = plane_points_to_xy(frame, V)["xy"]
    if (cell is None) == (grid is None):
        raise ValueError("%s: give either cell or grid" % op)
    if grid is None:
        c = _positive(cell, "cell", op)
        q = P[np.unique(F)] if F.size else np.zeros((1, 2))
        lo, hi = q.min(0), q.max(0)
        w, h = (np.ceil((hi - lo) / c * (1 - 1e-12)).astype(np.int64) + 2).tolist()
        grid = {"x0": float(lo[0] - c / 2), "y0": float(hi[1] + c / 2), "cell": c, "shape": (h, w)}
    x0, y0, c, h, w = _grid(grid, op)
    T = np.stack([(P[:, 0] - x0) / c, (y0 - P[:, 1]) / c], 1)[F]   # (M, 3, 2) = (列, 行)
    out = int(((T < -0.5 - 1e-9 * max(h, w)).any((1, 2)) | (T > np.array([w, h]) - 0.5 + 1e-9 * max(h, w)).any((1, 2))).sum())
    r0 = np.clip(np.ceil(T[:, :, 1].min(1)), 0, h).astype(np.int64) if len(T) else np.zeros(0, np.int64)
    r1 = np.clip(np.ceil(T[:, :, 1].max(1)), 0, h).astype(np.int64) if len(T) else np.zeros(0, np.int64)
    cnt = r1 - r0
    step = np.zeros((h, w + 1), np.int64)
    edge = np.concatenate([[0], np.cumsum(cnt)])
    i0 = 0
    while i0 < len(T):                                             # 大きいメッシュはまとめて少しずつ
        i1 = max(i0 + 1, int(np.searchsorted(edge, edge[i0] + 4_000_000, "right")) - 1)
        k = np.repeat(np.arange(i0, i1), cnt[i0:i1])
        r = r0[k] + np.arange(len(k)) - (edge[k] - edge[i0])
        lo, hi = np.full(len(k), np.inf), np.full(len(k), -np.inf)
        for u, v in ((0, 1), (1, 2), (2, 0)):
            a, b = T[k, u], T[k, v]
            s = a[:, 1] > b[:, 1]
            a, b = np.where(s[:, None], b, a), np.where(s[:, None], a, b)
            on = (a[:, 1] <= r) & (r < b[:, 1])
            x = a[on, 0] + (r[on] - a[on, 1]) / (b[on, 1] - a[on, 1]) * (b[on, 0] - a[on, 0])
            lo[on], hi[on] = np.minimum(lo[on], x), np.maximum(hi[on], x)
        g = lo <= hi
        np.add.at(step, (r[g], np.clip(np.ceil(lo[g]), 0, w).astype(np.int64)), 1)
        np.add.at(step, (r[g], np.clip(np.ceil(hi[g]), 0, w).astype(np.int64)), -1)
        i0 = i1
    region = np.cumsum(step, axis=1)[:, :w] > 0
    return {"region": region, "grid": {"x0": x0, "y0": y0, "cell": c, "shape": (h, w)}, "area": float(region.sum()) * c * c,
            "n_outside": out}


# --------------------------------------------------------------------------- #
# 基本の形 -> メッシュ                                                          #
# --------------------------------------------------------------------------- #
def mesh_from_shape(shape, n=64, *, pose=None):
    """箱・球・円柱・平面の板を、置いた場所と向きのままメッシュにする。

    ``shape`` は :func:`camview.view_render` と同じ書き方の dict: ``{"box": {"center", "size", "R"}}`` /
    ``{"sphere": {"center", "radius"}}`` / ``{"cylinder": {"center", "axis", "radius", "height"}}`` /
    ``{"plane": {"point", "normal", "size"}}``(``size`` = 1 辺か (x, y)。限りない平面はメッシュにできないので要る)。
    ``pose``: 物 → 世界の 4x4。``n``: 円の等分の数(球は経線 n 本、緯度は n/2 段)。箱と平面では使わない。

    返り値 ``(V, F)``。箱・球・円柱は閉じている。面の順: 箱は 2 枚ずつ -x, +x, -y, +y, -z, +z(``F`` の番号 // 2 が
    ``view_render`` の ``face_id``)、円柱は側面 2n 枚・軸の先の端 n 枚・反対の端 n 枚。

    点は真の面の上にあるので、体積は小さめになる。円柱は ``sin(t) / t`` 倍(t = 2π / n)、n = 64 で −0.16 %。球は n = 64 で
    −0.40 %。どちらも、刻みを半分にすると不足は 1/4 になる。箱は丸めだけ。

    三角形がほぼ同じ大きさの球は ``geodesic_dome``、ドーナツは ``mesh_torus``。点群は出来たメッシュを ``mesh_to_points`` へ、
    ボクセルは ``render3d.voxelize_solid`` か ``box_sdf`` などへ。
    """
    from camview import _prim, _rigid
    op = "mesh_from_shape"
    if not isinstance(shape, dict) or len(shape) != 1 or next(iter(shape)) not in ("box", "sphere", "cylinder", "plane"):
        raise ValueError("%s: shape must be a dict with one of box, sphere, cylinder, plane" % op)
    kind, spec = next(iter(shape.items()))
    spec = dict(spec) if isinstance(spec, dict) else spec
    size = None
    if kind == "plane" and isinstance(spec, dict):
        size = np.asarray(spec.pop("size", np.nan), np.float64).ravel()
        size = np.repeat(size, 2) if size.size == 1 else size
        if size.size != 2 or not (np.isfinite(size).all() and (size > 0).all()):
            raise ValueError("%s: a plane needs 'size': one length or (x, y), > 0" % op)
    p = _prim(kind, spec, op)
    n = _count(n, 3, "n", op)
    if kind == "box":
        c = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], np.float64) * p["half"]
        F = np.array([[0, 1, 3], [0, 3, 2], [4, 7, 5], [4, 6, 7], [0, 5, 1], [0, 4, 5], [2, 3, 7], [2, 7, 6],
                      [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    elif kind == "plane":
        c = np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]], np.float64) * np.append(size / 2, 0)
        F = np.array([[0, 1, 2], [0, 2, 3]])
    else:
        t = 2 * np.pi * np.arange(n) / n
        i, j = np.arange(n), (np.arange(n) + 1) % n
        if kind == "cylinder":
            r, h = p["radius"], p["height"] / 2
            ring = np.stack([r * np.cos(t), r * np.sin(t)], 1)
            c = np.concatenate([np.c_[ring, np.full(n, -h)], np.c_[ring, np.full(n, h)], [[0, 0, h], [0, 0, -h]]])
            F = np.concatenate([np.stack([i, j, j + n], 1), np.stack([i, j + n, i + n], 1),
                                np.stack([np.full(n, 2 * n), i + n, j + n], 1), np.stack([np.full(n, 2 * n + 1), j, i], 1)])
        else:
            m = max(2, (n + 1) // 2)
            z = np.pi * np.arange(1, m) / m
            c = np.stack([np.outer(np.sin(z), np.cos(t)), np.outer(np.sin(z), np.sin(t)), np.outer(np.cos(z), np.ones(n))], -1)
            c = p["radius"] * np.concatenate([c.reshape(-1, 3), [[0, 0, 1], [0, 0, -1]]])
            k = (np.arange(m - 2)[:, None] * n)
            a, b = (k + i).ravel(), (k + j).ravel()
            top, end, last = (m - 1) * n, (m - 1) * n + 1, (m - 2) * n
            F = np.concatenate([np.stack([np.full(n, top), i, j], 1), np.stack([a, a + n, b + n], 1), np.stack([a, b + n, b], 1),
                                np.stack([np.full(n, end), last + j, last + i], 1)])
    V = p["c"] + c @ p["R"]
    if pose is not None:
        T = _rigid(pose, op + ": pose (object to world)")
        V = V @ T[:3, :3].T + T[:3, 3]
    return V, F.astype(np.int64)
