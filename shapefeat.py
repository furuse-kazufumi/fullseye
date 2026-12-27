# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""shapefeat — 画像から形(円・長方形・長穴…)とその関係を読み、1 つの表にする。 / Read shapes and their relations into one table.

動機(2026-12-24、著者の言葉「作図機能の強化をしたい、その為には画像の特徴などを認識する機能が必要」):
輪郭を取る op・円や長方形を当てはめる op・寸法を描く op は揃っていたが、**画像 1 枚から「穴が 4 つ、同じ径、
等間隔」までを返す op が無かった**。ここはその間をつなぐ層で、返す表(``shapetable``)がそのまま
:mod:`shapedraw` の注記・図面の op の入力になる。

内容 / Contents:
  `detect_shapes`    画像 → 表(形 + 関係) / image → table (shapes and relations)
  `shapes_relations`  表 → 表(許容差を変えて関係を付け直す、手で直した表にも使える) / re-derive the relations

手順 / Method:
  1. 端の点: ガウス微分の勾配の極大を、勾配の対数に当てた放物線でサブピクセルにし、向きのある鎖につなぐ
     (Canny 1986 / Devernay 1995 の考え方)。端のぼけの幅も同じ 3 点から測る。
  2. 鎖を直線と円弧に分ける: 区間ごとの当てはめの残差 + 1 区間あたりの罰則の和を動的計画法で最小にする。
  3. 閉じた鎖に、円・楕円・角丸の箱(長方形・角丸長方形・長穴を含む)・多角形を当て、**いちばん少ない
     パラメータで許容差に入るもの**を採る。どれも入らなければ ``profile``(直線と円弧の列)のまま返す。
  4. 切れた鎖は、同じ直線・同じ円の続きである時だけつなぎ、つないだ分は ``coverage`` に出す。

座標は画素中心 = 整数、x は列(右)、y は行(下)。角度は画面で時計回りの度(:mod:`measure` の ``fit_*`` と同じ)。
"""
from __future__ import annotations

import math

import numpy as np

from backend_safe import require_int_param, require_positive_finite

__all__ = ["detect_shapes", "shapes_relations"]

#: 型 → 名前の頭文字 / id prefix per type.
PREFIX = {"circle": "C", "ellipse": "E", "rectangle": "R", "rounded_rectangle": "R", "slot": "S",
          "polygon": "P", "profile": "F", "path": "F", "line": "L", "arc": "A"}
#: 閉じた形 / closed shapes.
CLOSED = ("circle", "ellipse", "rectangle", "rounded_rectangle", "slot", "polygon", "profile")
#: 雑音の下で端の点の位置がばらつく量の係数 √(3/8): ノイズ σn・段差 A の段で、位置の標準偏差 = 0.612 σn / A
#: (2 次元ガウス微分の 2 階微分の分散 3σn²/(16πσ⁶) を、端での傾き A/(√(2π)σ³) で割ったもの)。
_EDGE_SD = math.sqrt(3.0 / 8.0)
_MAX_EDGE_POINTS = 2_000_000
#: 形にするのを試みる鎖の数の上限(長い順)。超えた分は表に入らず、``edges_explained`` が下がる。
_MAX_CHAINS = 1000
#: 表に書く座標の約束 / the coordinate convention written into every table.
COORDINATES = {"origin": "centre of the top-left pixel", "x": "right, in pixels (column)", "y": "down, in pixels (row)",
               "angle": "degrees, clockwise on the screen from +x", "size": "in 'unit'; everything else is in pixels"}


# --------------------------------------------------------------------------- #
# 1. 端の点と鎖 / edge points and chains
# --------------------------------------------------------------------------- #
def _gray(img, op):
    a = np.asarray(img)
    if a.dtype == bool:
        a = a.astype(np.float64)
    if a.dtype.kind not in "uif":
        raise ValueError("%s: expected a numeric image, got dtype %s" % (op, a.dtype))
    if a.ndim == 3 and a.shape[2] in (3, 4):
        a = a[..., :3].astype(np.float64) @ np.array([0.299, 0.587, 0.114])
    if a.ndim != 2:
        raise ValueError("%s: expected (H, W) or (H, W, 3) image, got shape %s" % (op, np.shape(img)))
    a = a.astype(np.float64)
    if min(a.shape) < 16:
        raise ValueError("%s: the image must be at least 16 x 16 pixels, got %s" % (op, a.shape))
    if not np.all(np.isfinite(a)):
        raise ValueError("%s: the image contains NaN or infinity" % op)
    return a


def _conv1(a, k, axis):
    """1 軸の相関(端は折り返し) / 1-D correlation with reflected borders."""
    import native_kernels
    if a.ndim == 2 and a.dtype == np.float64:
        done = native_kernels.try_lists("line_filter", [a, k], (*a.shape, axis), a.shape)
        if done is not None:
            return done
    r = len(k) // 2
    pad = [(0, 0), (0, 0)]
    pad[axis] = (r, r)
    p = np.pad(a, pad, mode="symmetric")
    n = a.shape[axis]
    out = np.zeros_like(a)
    for i, w in enumerate(k):
        out += w * (p[i:i + n] if axis == 0 else p[:, i:i + n])
    return out


def _gradient(a, sigma):
    r = int(math.ceil(4.0 * sigma))
    t = np.arange(-r, r + 1, dtype=np.float64)
    g = np.exp(-0.5 * (t / sigma) ** 2)
    g /= g.sum()
    d = t * g
    d /= np.sum(t * d)                       # 傾き 1 の斜面で 1 を返す / unit response on a unit ramp
    return _conv1(_conv1(a, g, 0), d, 1), _conv1(_conv1(a, g, 1), d, 0)


def _noise_sd(a):
    """画素の雑音の標準偏差(Immerkær 1996 の核、中央値で頑健に)。 / Robust pixel noise."""
    k = np.array([1.0, -2.0, 1.0])
    r = _conv1(_conv1(a, k, 0), k, 1)[1:-1, 1:-1]
    return float(np.median(np.abs(r))) * 1.4826 / 6.0


def _edge_points(a, sigma, g_low):
    """勾配の極大の点。返り値: x, y, 単位勾配 (ux, uy), 勾配の大きさ, 端のぼけ σt。"""
    gx, gy = _gradient(a, sigma)
    g = np.hypot(gx, gy)
    H, W = a.shape
    c = g[2:-2, 2:-2]
    horiz = np.abs(gx[2:-2, 2:-2]) >= np.abs(gy[2:-2, 2:-2])
    lo = np.where(horiz, g[2:-2, 1:-3], g[1:-3, 2:-2])
    hi = np.where(horiz, g[2:-2, 3:-1], g[3:-1, 2:-2])
    yy, xx = np.nonzero((c > g_low) & (c > lo) & (c >= hi))
    if len(yy) > _MAX_EDGE_POINTS:
        raise ValueError("detect_shapes: %d edge points exceed the limit %d; raise sigma or min_contrast"
                         % (len(yy), _MAX_EDGE_POINTS))
    h = horiz[yy, xx]
    tiny = np.finfo(float).tiny
    l0 = np.log(np.maximum(lo[yy, xx], tiny))
    l1 = np.log(c[yy, xx])
    l2 = np.log(np.maximum(hi[yy, xx], tiny))
    curv = l0 - 2.0 * l1 + l2                # < 0。ガウス形なら −1/σ² そのもの / exactly −1/σ² for a Gaussian
    off = np.clip(0.5 * (l0 - l2) / np.minimum(curv, -1e-9), -0.6, 0.6)
    y, x = yy + 2, xx + 2
    gg = c[yy, xx]
    ux, uy = gx[y, x] / gg, gy[y, x] / gg
    n = np.where(h, np.abs(ux), np.abs(uy))
    blur = n / np.sqrt(np.maximum(-curv, 1e-9))
    return x + np.where(h, off, 0.0), y + np.where(h, 0.0, off), ux, uy, gg, blur, (H, W), (y, x)


def _link(ex, ey, ux, uy, shape, yx):
    """点を、暗い側を同じ手に見る向きでつなぐ。next / prev の番号(無ければ −1)。"""
    n = len(ex)
    idx = np.full((shape[0] + 4, shape[1] + 4), -1, np.int64)
    Y, X = yx[0] + 2, yx[1] + 2
    idx[Y, X] = np.arange(n)
    nxt = np.full(n, -1, np.int64)
    prv = np.full(n, -1, np.int64)
    I, J, D = [], [], []
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            if dx == 0 and dy == 0:
                continue
            j = idx[Y + dy, X + dx]
            i = np.nonzero(j >= 0)[0]
            j = j[i]
            vx, vy = ex[j] - ex[i], ey[j] - ey[i]
            ci = uy[i] * vx - ux[i] * vy
            cj = uy[j] * vx - ux[j] * vy
            d = np.hypot(vx, vy)
            ok = (ci > 0.5 * d) & (cj > 0.5 * d) & (ux[i] * ux[j] + uy[i] * uy[j] > 0.3)
            I.append(i[ok]); J.append(j[ok]); D.append(d[ok])
    I, J, D = np.concatenate(I), np.concatenate(J), np.concatenate(D)
    order = np.lexsort((J, I, D))
    I, J, D = I[order], J[order], D[order]
    for _ in range(6):                       # 互いに最も近い組から決めていく / mutual nearest first
        free = (nxt[I] < 0) & (prv[J] < 0)
        I, J = I[free], J[free]
        if len(I) == 0:
            break
        rank = np.arange(len(I))
        bi = np.full(n, len(I), np.int64)
        bj = np.full(n, len(I), np.int64)
        np.minimum.at(bi, I, rank)
        np.minimum.at(bj, J, rank)
        m = (bi[I] == rank) & (bj[J] == rank)
        nxt[I[m]] = J[m]
        prv[J[m]] = I[m]
    return nxt, prv


def _chains(nxt, prv):
    """つながりをたどって番号の列にする。[(番号の配列, 閉じているか)]。"""
    nx = nxt.tolist()
    seen = np.zeros(len(nx), bool)
    out = []
    for start, closed in [(int(s), False) for s in np.nonzero(prv < 0)[0]] + [(s, True) for s in range(len(nx))]:
        if seen[start]:
            continue
        ch = []
        k = start
        while k >= 0 and not seen[k]:
            seen[k] = True
            ch.append(k)
            k = nx[k]
        out.append((np.array(ch, np.int64), closed))
    return out


# --------------------------------------------------------------------------- #
# 2. 直線と円弧への分割 / splitting a chain into lines and arcs
# --------------------------------------------------------------------------- #
class _Moments:
    """区間 [i, j) の直線・円の当てはめの残差を O(1) で返す累積和。"""

    def __init__(self, P):
        self.c = P.mean(0)
        q = P - self.c
        x, y = q[:, 0], q[:, 1]
        z = x * x + y * y
        cols = np.column_stack([np.ones(len(x)), x, y, x * x, x * y, y * y, x * z, y * z, z * z])
        self.S = np.vstack([np.zeros(9), np.cumsum(cols, 0)])

    def fit(self, i, j):
        """(SSE_line, SSE_arc, r, sagitta)。添字の配列を受ける。"""
        s = self.S[j] - self.S[i]
        n = np.maximum(s[..., 0], 1.0)
        mx, my = s[..., 1] / n, s[..., 2] / n
        sxx = s[..., 3] - n * mx * mx
        sxy = s[..., 4] - n * mx * my
        syy = s[..., 5] - n * my * my
        tr, dt = sxx + syy, np.sqrt(np.maximum((sxx - syy) ** 2 + 4.0 * sxy ** 2, 0.0))
        lmin, lmax = np.maximum(0.5 * (tr - dt), 0.0), 0.5 * (tr + dt)
        # 円(Kåsa): z' = 2a·x' + 2b·y' + c。x', y', z' は区間の重心からの座標
        sxz = (s[..., 6] - 2 * mx * s[..., 3] - 2 * my * s[..., 4] + (mx * mx + my * my) * s[..., 1])
        syz = (s[..., 7] - 2 * mx * s[..., 4] - 2 * my * s[..., 5] + (mx * mx + my * my) * s[..., 2])
        m2 = mx * mx + my * my
        szz = (s[..., 8] - 4 * mx * s[..., 6] - 4 * my * s[..., 7] + 2 * m2 * (s[..., 3] + s[..., 5])
               + 4 * mx * mx * s[..., 3] + 8 * mx * my * s[..., 4] + 4 * my * my * s[..., 5]
               - 4 * m2 * (mx * s[..., 1] + my * s[..., 2]) + n * m2 * m2)
        sz = tr
        sxz = sxz - mx * sz
        syz = syz - my * sz
        det = np.maximum(sxx * syy - sxy ** 2, 1e-12 * np.maximum(tr, 1e-6) ** 2)
        a = 0.5 * (syy * sxz - sxy * syz) / det
        b = 0.5 * (sxx * syz - sxy * sxz) / det
        r2 = tr / n + a * a + b * b
        sse_alg = np.maximum(szz - sz * sz / n - 2.0 * (a * sxz + b * syz), 0.0)
        r = np.sqrt(np.maximum(r2, 1e-300))
        half = np.sqrt(np.maximum(lmax / n * 3.0, 0.0))            # 弦の半分の目安 / half chord
        sag = np.where(half < r, r - np.sqrt(np.maximum(r * r - np.minimum(half, r) ** 2, 0.0)), r)
        return lmin, sse_alg / (4.0 * np.maximum(r2, 1e-300)), r, sag


def _split(P, s, trim, min_len, pen_line=9.0, pen_arc=14.0):
    """開いた点列を直線・円弧に分ける。返り値: (境目の番号の列, 総費用)。"""
    n = len(P)
    M = _Moments(P)

    def cost(i, j):
        # R121_SHAPE-02: 区間が両端の trim より短い時(ぼけの大きい短い鎖の、分けられない時の 1 区間)は、端を
        # 区間の中ほどまでしか削らない(以前は削った端が点の数を超え、IndexError だった)
        ii = np.minimum(i + trim, (i + j) // 2)
        jj = np.minimum(np.maximum(j - trim, ii + 1), j)
        ls, cs, r, sag = M.fit(ii, jj)
        cl = ls / (s * s) + pen_line
        ca = np.where((sag > s) & (r > 1.0), cs / (s * s) + pen_arc, np.inf)
        return np.minimum(cl, ca), ca < cl

    step = max(1, n // 240)
    b = np.unique(np.append(np.arange(0, n, step), n))
    K = len(b)
    best = np.full(K, np.inf)
    best[0] = 0.0
    back = np.zeros(K, np.int64)
    # R086 SHAPE-SPEED: the costs of every pair of grid points in one call (the same element-wise arithmetic as one
    # call per end point, so the same values), not K calls of a few hundred elements each
    ii, kk = np.nonzero(b[None, :] - b[:, None] >= min_len)
    table = np.full((K, K), np.inf)
    if len(ii):
        table[ii, kk] = cost(b[ii], b[kk])[0]
    for k in range(1, K):
        i = np.nonzero(b[k] - b[:k] >= min_len)[0]
        if len(i) == 0:
            continue
        c = best[i] + table[i, k]
        m = int(np.argmin(c))
        best[k], back[k] = c[m], i[m]
    if not np.isfinite(best[-1]):
        return [0, n], float(cost(np.array([0]), np.array([n]))[0][0])
    cut = [K - 1]
    while cut[-1] > 0:
        cut.append(int(back[cut[-1]]))
    br = [int(b[k]) for k in cut[::-1]]
    for _ in range(2 if step > 1 else 0):    # 粗い格子の境目を 1 点刻みで直す / refine to single points
        for k in range(1, len(br) - 1):
            t = np.arange(max(br[k - 1] + min_len, br[k] - step), min(br[k + 1] - min_len, br[k] + step) + 1)
            if len(t):
                c = cost(np.full(len(t), br[k - 1]), t)[0] + cost(t, np.full(len(t), br[k + 1]))[0]
                br[k] = int(t[int(np.argmin(c))])
    i, j = np.array(br[:-1]), np.array(br[1:])
    return br, float(np.sum(cost(i, j)[0]))


def _med(x):
    """np.median と同じ値(1 次元)。何十万回も呼ぶので、前置きの検査を省く。"""
    k = len(x) // 2
    if len(x) % 2:
        return float(np.partition(x, k)[k])
    y = np.partition(x, (k - 1, k))
    return 0.5 * float(y[k - 1] + y[k])


def _wls(residual, q0, P, s0, free=None, iters=30, jac=None):
    """Gauss-Newton + Tukey の重み。(q, 残差, 重み, 共分散/σ²)。``jac`` は residual の微分(None なら表から引く)。"""
    jac = jac or _JAC[residual]
    q = np.asarray(q0, float).copy()
    free = np.ones(len(q), bool) if free is None else np.asarray(free, bool)
    fi = np.nonzero(free)[0]
    C = np.full((len(q), len(q)), np.nan)
    w = np.ones(len(P))
    r = residual(q, P)
    for k_it in range(iters):
        # 最初の数回は尺度を広く取り、角や端の点が外れ値として捨てられるのを防ぐ / start wide, then tighten
        sc = max(1.4826 * _med(np.abs(r - _med(r))), s0 * max(1.0, 20.0 / (1.0 + 2.0 * k_it)))
        z = r / (4.685 * sc)
        w = np.where(np.abs(z) < 1.0, (1.0 - z * z) ** 2, 0.0)
        if np.count_nonzero(w) < len(fi) + 1:
            w = np.ones(len(P))
        Jm = jac(q, P)[:, fi]
        A = Jm.T @ (w[:, None] * Jm)
        try:
            d = np.linalg.solve(A + 1e-12 * np.trace(A) * np.eye(len(fi)), -Jm.T @ (w * r))
        except np.linalg.LinAlgError:
            break
        q[fi] += d
        r = residual(q, P)
        if np.max(np.abs(d)) < 1e-5 and k_it > 6:
            break
    try:
        C[np.ix_(fi, fi)] = np.linalg.inv(A)
    except np.linalg.LinAlgError:
        pass
    return q, r, w, C


def _line_res(q, P):                         # q = (cx, cy, θ)、cx, cy は固定点
    return -(P[:, 0] - q[0]) * math.sin(q[2]) + (P[:, 1] - q[1]) * math.cos(q[2])


def _circ_res(q, P):                         # q = (cx, cy, r)
    return np.hypot(P[:, 0] - q[0], P[:, 1] - q[1]) - q[2]


def _line_jac(q, P):
    c, s = math.cos(q[2]), math.sin(q[2])
    return np.column_stack([np.full(len(P), s), np.full(len(P), -c),
                            -(P[:, 0] - q[0]) * c - (P[:, 1] - q[1]) * s])


def _circ_jac(q, P):
    d = P - q[:2]
    return np.column_stack([-d / np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-12)[:, None], np.full(len(P), -1.0)])


def _box_res(q, P):
    """角丸の箱の符号つき距離。q = (cx, cy, θ, 半長 a, 半幅 b, 角の半径 ρ)。長穴は ρ = b。"""
    c, s = math.cos(q[2]), math.sin(q[2])
    dx, dy = P[:, 0] - q[0], P[:, 1] - q[1]
    u, v = np.abs(dx * c + dy * s) - (q[3] - q[5]), np.abs(-dx * s + dy * c) - (q[4] - q[5])
    return np.hypot(np.maximum(u, 0.0), np.maximum(v, 0.0)) + np.minimum(np.maximum(u, v), 0.0) - q[5]


def _box_jac(q, P):
    c, s = math.cos(q[2]), math.sin(q[2])
    dx, dy = P[:, 0] - q[0], P[:, 1] - q[1]
    u, v = dx * c + dy * s, -dx * s + dy * c
    U, V = np.abs(u) - (q[3] - q[5]), np.abs(v) - (q[4] - q[5])
    out = (U > 0) & (V > 0)                  # 角の丸みの中 / in a corner
    h = np.maximum(np.hypot(U, V), 1e-12)
    gu, gv = np.where(out, U / h, U > V), np.where(out, V / h, U <= V)
    nu, nv = gu * np.where(u < 0, -1.0, 1.0), gv * np.where(v < 0, -1.0, 1.0)
    return np.column_stack([-(nu * c - nv * s), -(nu * s + nv * c), nu * v - nv * u, -gu, -gv, gu + gv - 1.0])


def _slot_jac(p, P):                         # ρ = b: 半幅と角の半径が一緒に動く
    J = _box_jac(np.append(p, p[4]), P)
    J[:, 4] += J[:, 5]
    return J[:, :5]


def _ell_foot(q, P):
    """楕円までの距離(1 次の近似を法線方向の 2 回の反復で詰める)。q = (cx, cy, θ, a, b)。"""
    import native_kernels
    done = native_kernels.try_lists("ellipse_feet", [q, P], (), 2 + 5 * len(P), bits=False)
    if done is not None:
        u, v, t, fu, fv = done[2:].reshape(5, -1)
        return u, v, float(done[0]), float(done[1]), t, fu, fv
    c, s = math.cos(q[2]), math.sin(q[2])
    a, b = max(abs(q[3]), 1e-9), max(abs(q[4]), 1e-9)
    dx, dy = P[:, 0] - q[0], P[:, 1] - q[1]
    u, v = dx * c + dy * s, -dx * s + dy * c
    fu, fv = u.copy(), v.copy()              # 楕円の上の足 / foot point on the ellipse
    for _ in range(3):
        t = np.arctan2(fv / b, fu / a)
        eu, ev = a * np.cos(t), b * np.sin(t)
        tu, tv = -a * np.sin(t), b * np.cos(t)
        k = ((u - eu) * tu + (v - ev) * tv) / np.maximum(tu * tu + tv * tv, 1e-12)
        t = t + k
        fu, fv = a * np.cos(t), b * np.sin(t)
    return u, v, a, b, t, fu, fv


def _ell_res(q, P):
    u, v, a, b, _, fu, fv = _ell_foot(q, P)
    sign = np.where((u / a) ** 2 + (v / b) ** 2 >= 1.0, 1.0, -1.0)
    return sign * np.hypot(u - fu, v - fv)


def _ell_jac(q, P):
    u, v, a, b, t, _, _ = _ell_foot(q, P)
    ct, st, c, s = np.cos(t), np.sin(t), math.cos(q[2]), math.sin(q[2])
    h = np.maximum(np.hypot(b * ct, a * st), 1e-12)
    nu, nv = b * ct / h, a * st / h          # 足での外向きの法線 / outward normal at the foot
    return np.column_stack([-(nu * c - nv * s), -(nu * s + nv * c), nu * v - nv * u, -nu * ct, -nv * st])


_JAC = {_line_res: _line_jac, _circ_res: _circ_jac, _box_res: _box_jac, _ell_res: _ell_jac}


def _fit_line(P, s0):
    c = P.mean(0)
    _, _, vt = np.linalg.svd(P - c, full_matrices=False)
    d = vt[0]
    if np.dot(P[-1] - P[0], d) < 0:
        d = -d
    q, r, w, C = _wls(_line_res, [c[0], c[1], math.atan2(d[1], d[0])], P, s0,
                      free=[abs(d[1]) > abs(d[0]), abs(d[1]) <= abs(d[0]), True])
    return q, r, w, C


def _fit_circle(P, s0):
    c = P.mean(0)
    q = P - c
    k = max(float(np.sqrt(np.mean(np.sum(q * q, 1)))), 1e-9)
    u = q / k
    A = np.column_stack([2 * u, np.ones(len(u))])
    sol = np.linalg.lstsq(A, np.sum(u * u, 1), rcond=None)[0]
    r = k * math.sqrt(max(sol[2] + sol[0] ** 2 + sol[1] ** 2, 1e-12))
    return _wls(_circ_res, [c[0] + k * sol[0], c[1] + k * sol[1], r], P, s0)


# --------------------------------------------------------------------------- #
# 3. 鎖 → 形 / chains to shapes
# --------------------------------------------------------------------------- #
class _Ctx:
    """1 枚の画像で共通の値 / values shared by one image."""

    def __init__(self, shape, tol, blur, s_noise, min_size, spacing_sigma):
        self.shape = shape
        self.tol = max(tol, 3.0 * s_noise)           # 雑音がある時は許容差を広げる / widen by the noise
        self.s = max(0.4 * tol, 1.2 * s_noise)       # 分割で使う点のばらつきの尺度
        self.blur = blur
        self.sigma = spacing_sigma
        self.noise = s_noise
        self.min_size = min_size
        self.corr = max(1.0, 2.0 * math.sqrt(math.pi) * spacing_sigma)   # 独立でない点の数 / correlated points
        self.trim = int(math.ceil(1.5 * blur))
        self.min_len = int(max(math.ceil(4.0 * blur) + 2, 7))

    def good(self, r):
        a = np.abs(r)
        return (np.mean(a <= self.tol) >= 0.90 and np.quantile(a, 0.9) <= self.tol
                and math.sqrt(float(np.mean(np.minimum(a, self.tol) ** 2))) <= 0.6 * self.tol)

    def cost(self, r, k):
        return float(np.sum(np.minimum((r / self.s) ** 2, 25.0))) + k * math.log(len(r))

    def sd(self, C, r, w):
        """パラメータの標準偏差。隣り合う端の点は独立でないので ``corr`` 倍の分散にする。"""
        v = float(np.sum(w * r * r) / max(np.sum(w), 1.0))
        return np.sqrt(np.maximum(np.diag(C), 0.0) * max(v, self.noise ** 2) * self.corr)


def _arclen(P, closed):
    Q = np.vstack([P, P[:1]]) if closed else P
    return np.hypot(*np.diff(Q, axis=0).T)


def _segments(P, ctx, closed):
    """点列 → [(i, j)]。閉じた鎖は境目が始点に来るように回した点列も返す。"""
    br, _ = _split(P, ctx.s, ctx.trim, ctx.min_len)
    if closed and len(br) > 2:
        # 任意の始点は偽の境目になる。見つかった境目のうち、いちばん鋭い所から数え直す
        k = max(3, ctx.min_len // 2)
        best, at = -1.0, br[1]
        n = len(P)
        for b in br[1:-1]:
            t0 = P[(b - ctx.trim) % n] - P[(b - ctx.trim - k) % n]
            t1 = P[(b + ctx.trim + k) % n] - P[(b + ctx.trim) % n]
            c = 1.0 - float(np.dot(t0, t1)) / max(float(np.hypot(*t0) * np.hypot(*t1)), 1e-12)
            if c > best:
                best, at = c, b
        P = np.roll(P, -at, axis=0)
        br, _ = _split(P, ctx.s, ctx.trim, ctx.min_len)
    return P, list(zip(br[:-1], br[1:]))


def _primitive(P, i, j, ctx):
    """区間 [i, j) を直線か円弧として当てる(端のぼけの範囲は外す)。"""
    t = ctx.trim if j - i > 2 * ctx.trim + 5 else 0
    Q = P[i + t:j - t]
    ql, rl, wl, Cl = _fit_line(Q, ctx.s * 0.25)
    out = {"kind": "line", "q": ql, "r": rl, "w": wl, "C": Cl, "Q": Q, "i": i, "j": j,
           "E": (P[i], P[j - 1])}
    # 円弧に替えるには費用が 5 より多く減らないといけないので、直線の費用がもう小さければ試さない
    if len(Q) >= 5 and ctx.cost(rl, 2) > 3 * math.log(len(Q)) + 5.0:
        try:
            qc, rc, wc, Cc = _fit_circle(Q, ctx.s * 0.25)
        except (np.linalg.LinAlgError, ValueError):
            return out
        half = 0.5 * float(np.hypot(*(Q[-1] - Q[0])))
        turn = _turn(Q, qc)
        sag = qc[2] * (1.0 - math.cos(min(abs(turn) / 2.0, math.pi / 2)))
        if (np.all(np.isfinite(qc)) and 1.0 < qc[2] < 1e5 and (sag > ctx.s or half < 1e-6)
                and ctx.cost(rc, 3) + 5.0 < ctx.cost(rl, 2)):
            qc = qc.copy()
            qc[2] += ctx.blur ** 2 / (2.0 * qc[2])           # ぼけで内側へ寄った分を戻す
            out = {"kind": "arc", "q": qc, "r": rc, "w": wc, "C": Cc, "Q": Q, "i": i, "j": j,
                   "E": (P[i], P[j - 1]), "turn": turn}
    return out


def _turn(Q, q):
    """円の中心から見て点列が回った角(符号つき、画面で時計回りが正)[rad]。"""
    a = np.unwrap(np.arctan2(Q[:, 1] - q[1], Q[:, 0] - q[0]))
    return float(a[-1] - a[0])


def _tangent(seg, at_end):
    Q = seg["Q"]
    if seg["kind"] == "line":
        return np.array([math.cos(seg["q"][2]), math.sin(seg["q"][2])])
    p = Q[-1] if at_end else Q[0]
    d = p - seg["q"][:2]
    d = d / max(float(np.hypot(*d)), 1e-12)
    return np.array([-d[1], d[0]]) * (1.0 if seg["turn"] >= 0 else -1.0)


def _same_primitive(a, b, ctx):
    """a の続きが b か(同じ直線・同じ円、向きも同じ)。続きなら隙間の長さ、違えば None。"""
    if a["kind"] != b["kind"]:
        return None
    Q = np.vstack([a["Q"], b["Q"]])
    if a["kind"] == "line":
        q, r, _, _ = _fit_line(Q, ctx.s * 0.25)
        u = np.array([math.cos(q[2]), math.sin(q[2])])
        gap = float(np.dot(b["E"][0] - a["E"][1], u))
        if gap <= 0 or np.dot(_tangent(a, True), _tangent(b, False)) < 0.9:
            return None
    else:
        if a["turn"] * b["turn"] <= 0:
            return None
        q, r, _, _ = _fit_circle(Q, ctx.s * 0.25)
        t0 = math.atan2(a["E"][1][1] - q[1], a["E"][1][0] - q[0])
        t1 = math.atan2(b["E"][0][1] - q[1], b["E"][0][0] - q[0])
        g = ((t1 - t0) if a["turn"] > 0 else (t0 - t1)) % (2 * math.pi)
        used = abs(a["turn"]) + (abs(b["turn"]) if b is not a else 0.0)
        if used + g > 2 * math.pi + 0.1:
            return None
        gap = q[2] * g
    la, lb = float(np.sum(_arclen(a["Q"], False))), float(np.sum(_arclen(b["Q"], False)))
    if gap > 0.5 * (la + (lb if b is not a else 0.0)):
        return None
    if np.quantile(np.abs(r), 0.9) > ctx.tol:
        return None
    return gap


def _join(chains, ctx):
    """切れた鎖をつなぐ。chains = [(P, closed)]。返り値: [(P, closed, 隙間の合計)]。"""
    closed = [(P, True, 0.0) for P, c in chains if c]
    opened = [P for P, c in chains if not c]
    small = 3.0 * ctx.blur + 2.0
    items = []
    for P in opened:
        _, iv = _segments(P, ctx, False)
        segs = [_primitive(P, i, j, ctx) for i, j in iv]
        items.append((P, segs))
    n = len(items)
    cand = []
    if n:
        tail, head = [sa[-1] for _, sa in items], [sa[0] for _, sa in items]
        E1, E0 = np.array([P[-1] for P, _ in items]), np.array([P[0] for P, _ in items])
        T1, T0 = np.array([_tangent(s, True) for s in tail]), np.array([_tangent(s, False) for s in head])
        L1, L0 = (np.array([float(np.sum(_arclen(s["Q"], False))) for s in x]) for x in (tail, head))
        K1, K0 = (np.array([s["kind"] == "arc" for s in x]) for x in (tail, head))
        Q1, Q0 = (np.array([s["q"] for s in x]) for x in (tail, head))
    for ia in range(n):                       # 全部の組を当てはめると N² 回になるので、先に粗い条件で絞る
        g = E0 - E1[ia]
        d = np.hypot(g[:, 0], g[:, 1])
        near = d <= small
        near &= (d < 1e-9) | ((g @ T1[ia] > -0.3 * d) & (np.sum(g * T0, 1) > -0.3 * d))
        far = (K0 == K1[ia]) & (d <= 0.55 * (L1[ia] + L0)) & ~near
        if K1[ia]:
            far &= ((np.abs(Q0[:, 2] - Q1[ia, 2]) <= 0.5 * Q1[ia, 2])
                    & (np.hypot(Q0[:, 0] - Q1[ia, 0], Q0[:, 1] - Q1[ia, 1]) <= 0.5 * Q1[ia, 2]))
        else:
            far &= (T0 @ T1[ia] > 0.9) & (g @ T1[ia] > 0.9 * d)
        for ib in np.nonzero(near | far)[0]:
            A, sa = items[ia]
            if ia == ib and len(A) < 4 * small:
                continue
            if near[ib]:
                cand.append((d[ib], ia, int(ib), d[ib]))
            elif ia != ib or len(sa) > 1 or K1[ia]:
                gap = _same_primitive(tail[ia], head[ib], ctx)
                if gap is not None:
                    cand.append((d[ib], ia, int(ib), gap))
    nxt, prv, gaps = {}, {}, {}
    for d, ia, ib, gap in sorted(cand):
        if ia in nxt or ib in prv:
            continue
        nxt[ia] = ib
        prv[ib] = ia
        gaps[ia] = gap
    out, seen = list(closed), set()
    for s in [i for i in range(len(items)) if i not in prv] + list(range(len(items))):
        if s in seen:
            continue
        run, k = [], s
        while k is not None and k not in seen:
            seen.add(k)
            run.append(k)
            k = nxt.get(k)
        is_closed = k is not None and k == s and s in prv
        total = sum(gaps[i] for i in run if i in nxt and (nxt[i] in run))
        out.append((np.vstack([items[i][0] for i in run]), is_closed, total))
    return out


def _along_outlines(shapes, ctx):
    """開いた線のうち、閉じた形の線に沿って重なる物は、確かさを low にする(切れた輪郭の残りの切れ端)。"""
    closed = [(s, _boundary(s, 1.0)) for s in shapes if s.get("closed")]
    for s in shapes:
        if s.get("closed") or not closed:
            continue
        B = _boundary(s, 1.0)
        L = np.append(0.0, np.cumsum(np.hypot(*np.diff(B, axis=0).T)))
        k = np.linspace(0.0, L[-1], int(L[-1]) + 2)
        B = np.column_stack([np.interp(k, L, B[:, 0]), np.interp(k, L, B[:, 1])])
        for c, C in closed:
            if _path_within(B, C, ctx.tol + 2.0 * ctx.blur):
                s["reasons"] = sorted(set(s["reasons"]) | {"along_outline_of_" + c["id"]})
                s["certainty"] = "low"
                break
    return shapes


def _close_runs(runs, ctx, max_pieces=6):
    """雑音とぼけで切れた 1 つの輪郭(数本の開いた鎖)を、つなぐと円・楕円・箱に乗る時だけ 1 本にする。

    :func:`_join` は同じ直線・同じ円の続きの切れ目しかつながないので、雑音で鎖が直線と円弧の列(path)に
    分かれると、きれいな円 1 つが開いた線の数本になった。ここでは、終わりの近くから次の鎖が始まる順に
    つないで輪になり(切れ目の合計が周の 1/4 以下)、単純な形の許容差に入る時だけ置き換える。
    """
    opened = [i for i, (P, c, g) in enumerate(runs) if not c and len(P) >= 8]
    if len(opened) < 2:
        return runs
    starts = {i: runs[i][0][0] for i in opened}
    used, out = set(), []
    for i in sorted(opened, key=lambda i: -len(runs[i][0])):
        if i in used:
            continue
        chain, gap = [i], runs[i][2]
        while len(chain) < max_pieces:
            end = runs[chain[-1]][0][-1]
            per = sum(len(runs[k][0]) for k in chain)
            if math.hypot(*(end - runs[i][0][0])) <= max(3.0 * ctx.blur + 2.0, 0.05 * per) and len(chain) > 1:
                break
            cand = [(math.hypot(*(starts[k] - end)), k) for k in opened if k not in used and k not in chain]
            if not cand:
                break
            d, k = min(cand)
            if d > max(4.0 * (3.0 * ctx.blur + 2.0), 0.1 * per):
                break
            chain.append(k)
            gap += d + runs[k][2]
        if len(chain) < 2:
            continue
        P = np.vstack([runs[k][0] for k in chain])
        per = float(np.sum(_arclen(P, True)))
        d_end = math.hypot(*(P[-1] - P[0]))
        if gap + d_end > 0.25 * per or _shape_closed(P, gap + d_end, ctx, simple=True) is None:
            continue
        used.update(chain)
        out.append((P, False, gap))
    return [r for k, r in enumerate(runs) if k not in used] + out


def _fold(deg):
    """向きの無い軸の角度を (-90, 90] に。"""
    a = -((90.0 - deg) % 180.0) + 90.0
    return 90.0 if abs(abs(a) - 90.0) < 1e-9 else a


#: The corner radius [px] that blur alone gives a sharp corner, per px of edge blur (measured: 1.70 to 1.85).
_BLUR_CORNER = 1.85
#: The smallest hidden corner radius [px] that is reported. The fitted corner of a sharp square scatters (2.35 to 2.95 px
#: at an edge blur of 1.42 px), which reads as a hidden radius of up to 1.4 px where there is none.
_HIDDEN_CORNER_MIN = 1.5


def _box_shape(P, segs, ctx):
    """角丸の箱を当て、長方形・角丸長方形・長穴に見分ける。当たらなければ None。"""
    lines = [s for s in segs if s["kind"] == "line"]
    if not lines:
        return None
    longest = max(lines, key=lambda s: float(np.hypot(*(s["Q"][-1] - s["Q"][0]))))
    th = float(longest["q"][2])
    c, s = math.cos(th), math.sin(th)
    u, v = P[:, 0] * c + P[:, 1] * s, -P[:, 0] * s + P[:, 1] * c
    u0, u1, v0, v1 = u.min(), u.max(), v.min(), v.max()
    a, b = 0.5 * (u1 - u0), 0.5 * (v1 - v0)
    if min(a, b) < 2.0:
        return None
    cu, cv = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
    ctr = [cu * c - cv * s, cu * s + cv * c]
    if b > a:
        a, b, th = b, a, th + math.pi / 2
    best = None
    near = [float(np.median(np.abs(_box_res([ctr[0], ctr[1], th, a, b, k * b], P)))) for k in (0.0, 0.5, 0.95)]
    if min(near) > 4.0 * ctx.tol:                                  # 囲む箱から遠ければ箱ではない
        return None
    lack = max(4 * a * b - abs(_centroid(P)[1]), 0.0)              # 4 つの角で欠けた面積 = (4 − π)ρ²
    for rho in (min(math.sqrt(lack / (4 - math.pi)), 0.95 * b), 0.95 * b):
        q, r, w, C = _wls(_box_res, [ctr[0], ctr[1], th, a, b, rho], P, ctx.s * 0.25)
        if np.all(np.isfinite(q)) and q[3] > 1 and q[4] > 1 and (best is None or ctx.cost(r, 6) < best[0]):
            best = (ctx.cost(r, 6), q)
    if best is None:
        return None
    q = best[1]
    if q[4] > q[3]:
        q = np.array([q[0], q[1], q[2] + math.pi / 2, q[4], q[3], q[5]])
    rho = q[5]
    if rho >= q[4] - max(ctx.tol, 0.06 * q[4]):                    # 端が半円 → 長穴 / semicircular ends
        def res(p, X):
            return _box_res(np.array([p[0], p[1], p[2], p[3], p[4], p[4]]), X)
        d = np.abs(-(P[:, 0] - q[0]) * math.sin(q[2]) + (P[:, 1] - q[1]) * math.cos(q[2]))
        e = np.abs((P[:, 0] - q[0]) * math.cos(q[2]) + (P[:, 1] - q[1]) * math.sin(q[2])) - (q[3] - q[4])
        X = P.copy()                                               # 円弧の点だけ、ぼけの寄りを戻す
        on = e > 0
        sgn = np.where((P[:, 0] - q[0]) * math.cos(q[2]) + (P[:, 1] - q[1]) * math.sin(q[2]) > 0, 1.0, -1.0)
        cc = np.column_stack([q[0] + sgn * (q[3] - q[4]) * math.cos(q[2]), q[1] + sgn * (q[3] - q[4]) * math.sin(q[2])])
        dd = P - cc
        X[on] += (dd / np.maximum(np.hypot(dd[:, 0], dd[:, 1]), 1e-9)[:, None])[on] * (ctx.blur ** 2 / (2 * q[4]))
        del d
        p, r, w, C = _wls(res, q[:5], X, ctx.s * 0.25, jac=_slot_jac)
        if p[3] - p[4] < ctx.tol:
            return None                                            # 円と区別がつかない
        per = 4 * (p[3] - p[4]) + 2 * math.pi * p[4]
        return "slot", p, r, w, C, per, 5
    if rho < 3.0 * ctx.blur:                                       # ぼけだけで丸まった角 → 長方形
        cth, sth = math.cos(q[2]), math.sin(q[2])
        uu = np.abs((P[:, 0] - q[0]) * cth + (P[:, 1] - q[1]) * sth)
        vv = np.abs(-(P[:, 0] - q[0]) * sth + (P[:, 1] - q[1]) * cth)
        z = 3.0 * ctx.blur
        keep = ~((uu > q[3] - z) & (vv > q[4] - z))
        if np.count_nonzero(keep) < 12:
            return None

        def res(p, X):
            return _box_res(np.array([p[0], p[1], p[2], p[3], p[4], 0.0]), X)
        p, r, w, C = _wls(res, q[:5], P[keep], ctx.s * 0.25,
                          jac=lambda p, X: _box_jac(np.append(p, 0.0), X)[:, :5])
        # R086 SHAPE-CORNER: blur alone rounds a sharp corner to about 1.85 times the edge blur, and a corner of
        #   radius R to about sqrt(R^2 + (1.85 blur)^2). A corner rounder than blur explains may be a rounded
        #   rectangle that the blur hides (2.5 px of blur took corners of 4 to 6 px for sharp ones): say so.
        hidden = math.sqrt(max(rho * rho - (_BLUR_CORNER * ctx.blur) ** 2, 0.0))
        alt = "rounded_rectangle" if hidden >= max(0.5 * ctx.blur, _HIDDEN_CORNER_MIN) else None
        return "rectangle", p, r, w, C, 4 * (p[3] + p[4]), 5, alt
    cth, sth = math.cos(q[2]), math.sin(q[2])                      # 角の点だけ、ぼけの寄りを外へ戻す
    d = P - q[:2]
    u, v = d[:, 0] * cth + d[:, 1] * sth, -d[:, 0] * sth + d[:, 1] * cth
    eu, ev = np.abs(u) - (q[3] - rho), np.abs(v) - (q[4] - rho)
    on = (eu > 0) & (ev > 0)
    k = ctx.blur ** 2 / (2.0 * rho) / np.maximum(np.hypot(eu, ev), 1e-9)
    du, dv = np.where(on, np.sign(u) * eu * k, 0.0), np.where(on, np.sign(v) * ev * k, 0.0)
    X = P + np.column_stack([du * cth - dv * sth, du * sth + dv * cth])
    p, r, w, C = _wls(_box_res, q, X, ctx.s * 0.25)
    if not 0.0 < p[5] <= min(p[3], p[4]):                          # 角の丸みが決まらない(歪んだ角): 1 回目の値で固定
        p, r, w, C = _wls(_box_res, q, X, ctx.s * 0.25, free=[True] * 5 + [False])
    q = p
    return "rounded_rectangle", q, r, w, C, 4 * (q[3] + q[4]) - (8 - 2 * math.pi) * q[5], 6


def _ellipse_shape(P, ctx):
    from measure import fit_ellipse
    try:
        f = fit_ellipse(P[:, ::-1])
    except ValueError:
        return None
    if not (f["rb"] > 1.5 and f["ra"] < 1e5):
        return None
    q0 = [f["cx"], f["cy"], math.radians(f["angle_deg"]), f["ra"], f["rb"]]
    if np.median(np.abs(_ell_res(q0, P))) > 4.0 * ctx.tol:             # 初期値が遠ければ楕円ではない
        return None
    q, r, w, C = _wls(_ell_res, q0, P, ctx.s * 0.25)
    if not np.all(np.isfinite(q)) or min(q[3], q[4]) < 1.5:
        return None
    # ぼけの寄りは曲率で決まる: 法線方向に σ²κ/2 / blur shift along the normal is σ²κ/2
    c, s = math.cos(q[2]), math.sin(q[2])
    d = P - q[:2]
    uu, vv = (d[:, 0] * c + d[:, 1] * s) / q[3], (-d[:, 0] * s + d[:, 1] * c) / q[4]
    t = np.arctan2(vv, uu)
    den = np.hypot(q[4] * np.cos(t), q[3] * np.sin(t))
    kap = q[3] * q[4] / den ** 3
    nu, nv = q[4] * np.cos(t) / den, q[3] * np.sin(t) / den
    sh = 0.5 * ctx.blur ** 2 * kap
    X = P + np.column_stack([(nu * c - nv * s) * sh, (nu * s + nv * c) * sh])
    q, r, w, C = _wls(_ell_res, q, X, ctx.s * 0.25)
    q[3:] = np.abs(q[3:])
    if not np.all(np.isfinite(q)) or min(q[3], q[4]) < 1.5:
        return None
    if q[4] > q[3]:
        q = np.array([q[0], q[1], q[2] + math.pi / 2, q[4], q[3]])
        C = C[np.ix_([0, 1, 2, 4, 3], [0, 1, 2, 4, 3])]
    h = ((q[3] - q[4]) / (q[3] + q[4])) ** 2
    per = math.pi * (q[3] + q[4]) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))       # Ramanujan
    return "ellipse", q, r, w, C, per, 5


def _crossings(a, b):
    """2 つの区間(無限の直線・円)の交点と、そこで交わる角の正弦。"""
    if a["kind"] == "line" and b["kind"] == "line":
        ta, tb = a["q"][2], b["q"][2]
        den = math.sin(tb - ta)
        if abs(den) < 1e-6:
            return []
        dx, dy = b["q"][0] - a["q"][0], b["q"][1] - a["q"][1]
        t = (dx * math.sin(tb) - dy * math.cos(tb)) / den
        return [(np.array([a["q"][0] + t * math.cos(ta), a["q"][1] + t * math.sin(ta)]), abs(den))]
    if a["kind"] == "arc" and b["kind"] == "arc":
        ca, cb, ra, rb = a["q"][:2], b["q"][:2], a["q"][2], b["q"][2]
        D = float(np.hypot(*(cb - ca)))
        if D < 1e-6 or D > ra + rb or D < abs(ra - rb):
            return []
        u = (cb - ca) / D
        x = (D * D + ra * ra - rb * rb) / (2 * D)
        h = math.sqrt(max(ra * ra - x * x, 0.0))
        s = h * D / (ra * rb)
        return [(ca + x * u + k * h * np.array([-u[1], u[0]]), s) for k in (1.0, -1.0)]
    ln, ar = (a, b) if a["kind"] == "line" else (b, a)
    u = np.array([math.cos(ln["q"][2]), math.sin(ln["q"][2])])
    d = ar["q"][:2] - ln["q"][:2]
    foot = ln["q"][:2] + np.dot(d, u) * u
    h2 = ar["q"][2] ** 2 - float(np.sum((ar["q"][:2] - foot) ** 2))
    if h2 <= 0:
        return []
    h = math.sqrt(h2)
    return [(foot + k * h * u, h / ar["q"][2]) for k in (1.0, -1.0)]


def _meet(a, b, near, ctx, cross=True):
    """隣り合う 2 区間の境目の点。はっきり交わる時は交点、滑らかに接する所は継ぎ目の点を両方へ落とした中点。
    2 つの区間が ``tol`` より離れてすれ違う(段差がある)時は None。``cross`` が偽なら交点は使わない。"""
    for p, s in sorted(_crossings(a, b) if cross else (), key=lambda t: float(np.hypot(*(t[0] - near)))):
        if s > 0.25 and float(np.hypot(*(p - near))) < 6.0 * ctx.blur / max(s, 0.3):
            return p
        break
    pa, pb = _onto(a, near), _onto(b, near)
    if float(np.hypot(*(pa - pb))) > 2.0 * ctx.tol:
        return None
    return 0.5 * (pa + pb)                                             # ずれは両側に半分ずつ


def _fit_ok(seg, ctx):
    return bool(np.quantile(np.abs(seg["r"]), 0.9) <= ctx.tol)


def _through(q, p0, p1, X):
    """円 q を、両端 p0・p1 をちょうど通る円に直す(隣との継ぎ目が円から外れた時だけ)。

    円弧は中心・半径・角度だけから描かれるので、表の端の点と食い違うと、描いた図の継ぎ目が切れる。p0・p1 を通る円は
    中心が垂直二等分線の上を動く 1 変数の族なので、その 1 変数を点列に最小二乗で合わせる。
    An arc is redrawn from its centre, radius and angles, so it must pass through the two end points it states."""
    if max(abs(float(np.hypot(*(p - q[:2]))) - q[2]) for p in (p0, p1)) < 0.01:
        return q
    m, half = 0.5 * (p0 + p1), 0.5 * float(np.hypot(*(p1 - p0)))
    if half < 0.05:
        return q
    n = np.array([-(p1 - p0)[1], (p1 - p0)[0]]) / (2.0 * half)
    h = float(np.dot(q[:2] - m, n))
    d = X - m
    for _ in range(20 if len(X) >= 5 else 0):                          # 点が少なければ元の中心を二等分線へ落とすだけ
        c, r = h * n, math.hypot(h, half)
        far = np.maximum(np.hypot(d[:, 0] - c[0], d[:, 1] - c[1]), 1e-9)
        J = -((d - c) @ n) / far - h / r
        step = float(J @ (far - r)) / max(float(J @ J), 1e-12)
        h -= step
        if abs(step) < 1e-6 * (1.0 + abs(h)):
            break
    c = m + h * n
    return np.array([c[0], c[1], math.hypot(h, half)])


def _seg_out(s, p0, p1, P, ctx, joined=(True, True)):
    """内部の区間 → 表の区間。直線にも円弧にも乗らない区間は、点を間引いた折れ線で残す。"""
    e = int(3.0 * ctx.blur) + 2                                       # 隣と交わる端は、角の丸まりを数えない
    X = P[s["i"] + e * joined[0]:max(s["j"] - e * joined[1], s["i"] + e * joined[0] + 1)]
    q = s["q"] if s["kind"] == "line" else _through(s["q"], p0, p1, X)
    whole = _line_res(q, X) if s["kind"] == "line" else _circ_res(q, X)
    if not _fit_ok(s, ctx) or np.max(np.abs(whole)) > ctx.tol + 1.5 * ctx.blur:
        Q = _thin(P[s["i"]:s["j"]], 0.5 * ctx.tol)
        Q = np.vstack([[p0], Q[1:-1], [p1]])
        pts = [[float(x), float(y)] for x, y in Q]
        return {"type": "polyline", "p0": pts[0], "p1": pts[-1], "points": pts}
    o = {"type": s["kind"], "p0": [float(p0[0]), float(p0[1])], "p1": [float(p1[0]), float(p1[1])]}
    if s["kind"] == "arc" and np.hypot(*(p1 - p0)) ** 2 < 8.0 * 0.02 * q[2]:
        o["type"] = "line"                                             # 矢高が 0.02 px も無い円弧は直線と同じ
    elif s["kind"] == "arc":
        cx, cy, r = (float(v) for v in q)
        o.update(cx=cx, cy=cy, r=r, start_deg=math.degrees(math.atan2(p0[1] - cy, p0[0] - cx)) % 360.0,
                 end_deg=math.degrees(math.atan2(p1[1] - cy, p1[0] - cx)) % 360.0, clockwise=bool(s["turn"] > 0))
    return o


def _thin(P, tol):
    """Douglas-Peucker(再帰なし)。"""
    import native_kernels
    done = native_kernels.try_lists("polyline_thin", [P], (tol,), 1 + 2 * len(P)) if P.dtype == np.float64 and P.shape[1] == 2 else None
    if done is not None:
        return done[1:1 + 2 * int(done[0])].reshape(-1, 2).copy()
    keep = np.zeros(len(P), bool)
    keep[[0, -1]] = True
    todo = [(0, len(P) - 1)]
    while todo:
        i, j = todo.pop()
        if j - i < 2:
            continue
        v = P[j] - P[i]
        L = float(np.hypot(*v))
        d = P[i + 1:j] - P[i]
        e = np.abs(v[0] * d[:, 1] - v[1] * d[:, 0]) / L if L > 1e-9 else np.hypot(d[:, 0], d[:, 1])
        k = int(np.argmax(e))
        if e[k] > tol:
            keep[i + 1 + k] = True
            todo += [(i, i + 1 + k), (i + 1 + k, j)]
    return P[keep]


def _outline(P, segs, ctx, closed):
    """鎖の直線・円弧の列 → 表の区間(端の点を隣と共有する)。ぼけだけでできた角の小さな円弧は捨てる。"""
    keep = [s for s in segs if not (s["kind"] == "arc" and s["q"][2] < 3.5 * ctx.blur
                                    and len(s["Q"]) < 6 * ctx.blur + 4)]
    if len(keep) < (2 if closed else 1):
        keep = segs
    n = len(keep)
    p0 = [None] * n                                                    # 区間 k の始点と終点
    p1 = [None] * n

    def joint(k, cross=True):
        e1, e0 = keep[k - 1]["E"][1], keep[k]["E"][0]
        p = _meet(keep[k - 1], keep[k], 0.5 * (e0 + e1), ctx, cross)
        p1[k - 1], p0[k] = (p, p) if p is not None else (_onto(keep[k - 1], e1), _onto(keep[k], e0))

    for k in range(n) if closed else range(1, n):
        joint(k)
    # 細い楔では、両端の継ぎ目が同じ 1 つの交点を選んで直線がつぶれる。遠い方の継ぎ目は交点を使わない
    # On a thin wedge both joints can pick the same crossing; the farther one then falls back to the seam itself.
    for k, s in enumerate(keep):
        if s["kind"] == "line" and (closed or 0 < k < n - 1):
            v = s["E"][1] - s["E"][0]
            if np.dot(p1[k] - p0[k], v) < 0.3 * np.dot(v, v):
                far0, far1 = np.hypot(*(p0[k] - s["E"][0])), np.hypot(*(p1[k] - s["E"][1]))
                joint(k if far0 > far1 else (k + 1) % n, cross=False)
    if not closed:
        p0[0], p1[-1] = _onto(keep[0], keep[0]["E"][0]), _onto(keep[-1], keep[-1]["E"][1])
    out = []
    for k, s in enumerate(keep):
        out.append(_seg_out(s, p0[k], p1[k], P, ctx, (closed or k > 0, closed or k + 1 < n)))
        q = p0[(k + 1) % n] if closed or k + 1 < n else p1[k]
        if q is not p1[k]:                                             # 段差: 短い区間で結ぶ / a short jog
            out.append(_line_seg(p1[k], q))
    return keep, out


def _shape_closed(P, gap, ctx, simple=False):
    """閉じた鎖 → 形。``simple`` なら、単純な形に乗らない時は None(型の組を渡すとその型だけ)。"""
    n = len(P)
    q, r, w, C = _fit_circle(P, ctx.s * 0.25)
    length = _arclen(P, True)
    seen = float(np.sum(length[length < 3.0]))
    common = {"gap": gap, "seen": seen}
    if ctx.good(r) and q[2] >= 1.5:
        q = q.copy()
        q[2] += ctx.blur ** 2 / (2.0 * q[2])
        return dict(common, type="circle", q=q, r=r, w=w, C=C, per=2 * math.pi * q[2], alt=None)
    P, iv = _segments(P, ctx, True)
    segs = [_primitive(P, i, j, ctx) for i, j in iv]
    cands = []
    for f in (_box_shape(P, segs, ctx), _ellipse_shape(P, ctx)):
        if f is not None and ctx.good(f[2]):
            cands.append((ctx.cost(f[2], f[6]) * n / len(f[2]), f))
    if cands:
        cands.sort(key=lambda t: t[0])
        t, q, r, w, C, per = cands[0][1][:6]
        if isinstance(simple, tuple) and t not in simple:
            return None
        alt = cands[1][1][0] if len(cands) > 1 and cands[1][0] - cands[0][0] < 12.0 else None
        alt = cands[0][1][7] if len(cands[0][1]) > 7 and cands[0][1][7] else alt
        return dict(common, type=t, q=q, r=r, w=w, C=C, per=per, alt=alt)
    if simple:
        return None
    keep, so = _outline(P, segs, ctx, True)
    r = np.concatenate([s["r"] for s in keep])
    w = np.concatenate([s["w"] for s in keep])
    kind = "polygon" if len(so) >= 3 and all(g["type"] == "line" for g in so) else "profile"
    return dict(common, type=kind, segments=so, r=r, w=w, per=float(np.sum(length)), alt=None, centroid=_centroid(P))


def _centroid(P):
    x, y = P[:, 0] - P[0, 0], P[:, 1] - P[0, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    c = x * y1 - x1 * y
    A = float(np.sum(c)) / 2.0
    if abs(A) < 1e-9:
        return P.mean(0), 0.0
    return np.array([np.sum((x + x1) * c), np.sum((y + y1) * c)]) / (6.0 * A) + P[0], A


# --------------------------------------------------------------------------- #
# 4. 表 / the table
# --------------------------------------------------------------------------- #
def _f(v, nd=4):
    v = round(float(v), nd)
    return 0.0 if v == 0 else v


def _fu(v, upp, power=1):
    """``unit`` の単位の値を、0.0001 px に当たる桁で丸める(m の表でも有効な桁が残るように)。"""
    if v is None:
        return None
    nd = 4 + max(0, int(math.ceil(-power * math.log10(upp)))) if upp < 1.0 else 4
    return _f(v, nd)


#: 画像の明るさの単位の欄 / fields in the grey levels of the image.
_LEVEL_FIELDS = ("fill", "around", "right", "left", "stroke")


def _level_digits(rng):
    """明るさを丸める小数の桁。明暗の幅が 0.01 より小さい画像では増やす(1e-12 の画像の明るさが 0 に丸まった)。"""
    return 4 if not 0.0 < rng < 0.01 else max(4, 3 + int(math.floor(-math.log10(rng))))


def _is_flat(rng, top):
    """明暗の幅 *rng* が丸め屑か: 値の大きさ *top* の 1e-9 以下、または 1e-15 以下(0..1 の画像の丸め屑)。"""
    return rng <= max(1e-9 * top, 1e-15)


def _tidy(o, digits=4):
    """数を 0.0001 で(明るさは *digits* 桁で)丸め、素の JSON の型にする(``size``・``size_sd`` は丸め済み)。"""
    if isinstance(o, dict):
        return {k: v if k in ("size", "size_sd") else ([_f(x, digits) for x in v] if isinstance(v, (list, tuple))
                                                       else v if v is None else _f(v, digits)) if k in _LEVEL_FIELDS
                else _tidy(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_tidy(v) for v in o]
    return _f(o) if isinstance(o, (float, np.floating)) else o


def _line_seg(p, q):
    return {"type": "line", "p0": [float(p[0]), float(p[1])], "p1": [float(q[0]), float(q[1])]}


def _shape_segments(s):
    """表の 1 行 → 描く順の区間の列(line / arc / polyline)。円と楕円は区間を持たない(空)。

    長方形・角丸長方形・長穴・多角形は、行の形の値(cx, cy, l1, l2, …)から**その場で**作るので、値を手で直した
    行でも図と食い違わない。右上の角から時計回り。
    """
    t = s["type"]
    if t in ("circle", "ellipse"):
        return []
    if t in ("profile", "path"):
        return s["segments"]
    if t == "line":
        return [_line_seg(s["p0"], s["p1"])]
    if t == "arc":
        g = {"type": "arc", "cx": s["cx"], "cy": s["cy"], "r": s["r"], "clockwise": bool(s.get("clockwise", True))}
        g.update({k: s[k] for k in ("start_deg", "end_deg", "p0", "p1") if k in s})
        return [_full_arc(g)]
    if t == "polygon":
        V = s["vertices"]
        return [_line_seg(V[k], V[(k + 1) % len(V)]) for k in range(len(V))]
    a, b, th = float(s["l1"]), float(s["l2"]), math.radians(s.get("angle_deg", 0.0))
    rho = b if t == "slot" else float(s.get("corner_r", 0.0) if t == "rounded_rectangle" else 0.0)
    c, z = math.cos(th), math.sin(th)

    def at(u, v):
        return (s["cx"] + u * c - v * z, s["cy"] + u * z + v * c)
    out = []
    corner = [(1, -1, -90.0), (1, 1, 0.0), (-1, 1, 90.0), (-1, -1, 180.0)]     # 画面で時計回り(y は下)
    ends = []
    for i, (su, sv, a0) in enumerate(corner):
        cu, cv = su * (a - rho), sv * (b - rho)
        k0, k1 = math.radians(a0), math.radians(a0 + 90.0)
        ends.append((at(cu + rho * math.cos(k0), cv + rho * math.sin(k0)),
                     at(cu + rho * math.cos(k1), cv + rho * math.sin(k1)), at(cu, cv), a0))
    for i, (p, q, o, a0) in enumerate(ends):
        if rho > 0:
            deg = math.degrees(th)
            arc = {"type": "arc", "p0": list(p), "p1": list(q), "cx": o[0], "cy": o[1], "r": rho,
                   "start_deg": (a0 + deg) % 360.0, "end_deg": (a0 + 90.0 + deg) % 360.0, "clockwise": True}
            if t == "slot" and i in (1, 3):                    # 半円は 1 本にまとめる / one semicircle per end
                out[-1]["p1"], out[-1]["end_deg"] = arc["p1"], arc["end_deg"]
            else:
                out.append(arc)
        nxt = ends[(i + 1) % 4][0]
        if math.hypot(nxt[0] - q[0], nxt[1] - q[1]) > 1e-9:
            out.append(_line_seg(q, nxt))
    return out


def _full_arc(g):
    """円弧の区間に、足りない方の端の書き方(点か角度)を補う。"""
    g = dict(g)
    cx, cy, r = float(g["cx"]), float(g["cy"]), float(g["r"])
    for p, d in (("p0", "start_deg"), ("p1", "end_deg")):
        if d not in g:
            g[d] = math.degrees(math.atan2(g[p][1] - cy, g[p][0] - cx)) % 360.0
        if p not in g:
            k = math.radians(g[d])
            g[p] = [cx + r * math.cos(k), cy + r * math.sin(k)]
    return g


def _sweep(g):
    """円弧が回る角 [deg](0 < 角 ≤ 360)。"""
    d = (g["end_deg"] - g["start_deg"]) if g.get("clockwise", True) else (g["start_deg"] - g["end_deg"])
    d %= 360.0
    return d if d > 1e-9 else 360.0


def _seg_path(g, step):
    """区間 1 つの点列 [px]。"""
    if g["type"] == "line":
        return [g["p0"], g["p1"]]
    if g["type"] == "polyline":
        return list(g["points"])
    g = _full_arc(g)
    sw = math.radians(_sweep(g))
    n = max(3, int(math.ceil(g["r"] * sw / step)) + 1)
    k = math.radians(g["start_deg"]) + np.linspace(0.0, sw, n) * (1.0 if g.get("clockwise", True) else -1.0)
    out = [[g["cx"] + g["r"] * math.cos(z), g["cy"] + g["r"] * math.sin(z)] for z in k]
    out[0], out[-1] = list(g["p0"]), list(g["p1"])             # 隣の区間と同じ点で終わらせる
    return out


def _boundary(s, step=2.0):
    """形の線の点列 [px]。閉じた形は最初の点を最後に繰り返す。"""
    if s["type"] in ("circle", "ellipse"):
        a, b = (s["r"], s["r"]) if s["type"] == "circle" else (s["ra"], s["rb"])
        k = np.linspace(0, 2 * math.pi, max(16, int(math.ceil(2 * math.pi * a / step))) + 1)
        th = math.radians(s.get("angle_deg", 0.0)) if s["type"] == "ellipse" else 0.0
        u, v, c, z = a * np.cos(k), b * np.sin(k), math.cos(th), math.sin(th)
        return np.column_stack([s["cx"] + u * c - v * z, s["cy"] + u * z + v * c])
    out = []
    for g in _shape_segments(s):
        q = _seg_path(g, step)
        out += q if not out else q[1:] if q[0] == out[-1] else q
    P = np.array(out, float)
    return np.vstack([P, P[:1]]) if s["type"] in CLOSED and np.any(P[0] != P[-1]) else P


def _record(sh, ctx, upp, level):
    """内部の形 → 表の 1 行。位置と形は画素、``size`` は ``unit`` の単位。"""
    t = sh["type"]
    rec = {"id": "", "type": t, "closed": t in CLOSED}
    reasons = []
    size, sd = {}, {}

    def put(name, value, s=float("nan")):
        size[name] = _fu(value * upp, upp)
        sd[name] = _fu(s * upp, upp) if math.isfinite(s) and s < 1e6 else None
    if "C" in sh:
        q, e = sh["q"], ctx.sd(sh["C"], sh["r"], sh["w"])
    if t == "circle":
        rec.update(cx=q[0], cy=q[1], r=q[2])
        put("diameter", 2 * q[2], 2 * e[2])
    elif t == "ellipse":
        rec.update(cx=q[0], cy=q[1], ra=q[3], rb=q[4], angle_deg=_fold(math.degrees(q[2])))
        put("major", 2 * q[3], 2 * e[3])
        put("minor", 2 * q[4], 2 * e[4])
    elif t in ("rectangle", "rounded_rectangle", "slot"):
        rec.update(cx=q[0], cy=q[1], l1=q[3], l2=q[4], angle_deg=_fold(math.degrees(q[2])))
        put("length", 2 * q[3], 2 * e[3])
        put("width", 2 * q[4], 2 * e[4])
        if t == "slot":
            put("center_distance", 2 * (q[3] - q[4]), 2 * math.hypot(e[3], e[4]))
        elif t == "rounded_rectangle":
            rec["corner_r"] = q[5]
            put("corner_radius", q[5], e[5])
        rec["segments"] = _shape_segments(rec)
    elif t == "line":
        g = sh["segments"][0]
        rec.update(cx=0.5 * (g["p0"][0] + g["p1"][0]), cy=0.5 * (g["p0"][1] + g["p1"][1]), p0=g["p0"], p1=g["p1"],
                   angle_deg=_fold(math.degrees(q[2])))
        put("length", math.hypot(g["p1"][0] - g["p0"][0], g["p1"][1] - g["p0"][1]))
    elif t == "arc":
        g = sh["segments"][0]
        rec.update({k: g[k] for k in ("cx", "cy", "r", "p0", "p1", "start_deg", "end_deg", "clockwise")})
        rec["sweep_deg"] = _sweep(g)
        put("radius", q[2], e[2])
    else:
        rec["segments"] = sh["segments"]
        X = np.vstack([_seg_path(g, 1.0) for g in sh["segments"]])
        lo, hi = X.min(0), X.max(0)
        if t == "path":
            rec.update(cx=0.5 * (lo[0] + hi[0]), cy=0.5 * (lo[1] + hi[1]))
        else:
            c, A = sh["centroid"]
            rec.update(cx=c[0], cy=c[1])
            size["area"], sd["area"] = _fu(abs(A) * upp * upp, upp, 2), None
        put("extent_x", hi[0] - lo[0])
        put("extent_y", hi[1] - lo[1])
        if t == "polygon":
            V = np.array([g["p0"] for g in sh["segments"]])
            rec["vertices"] = V.tolist()
            del rec["segments"]                                # 頂点と同じ事を 2 度書かない
            L = np.hypot(*(np.roll(V, -1, 0) - V).T)
            R = np.hypot(*(V - V.mean(0)).T)
            m = len(V)
            rec["n_sides"] = m
            rec["regular"] = bool(np.ptp(L) <= 2 * ctx.tol and np.ptp(R) <= 2 * ctx.tol)
            if rec["regular"]:
                put("side", L.mean())
                if m % 2 == 0:
                    put("across_flats", 2 * R.mean() * math.cos(math.pi / m))
        if any(g["type"] == "polyline" for g in sh["segments"]):
            reasons.append("part_kept_as_polyline")
    rec["size"], rec["size_sd"] = size, sd
    rr, ww = sh["r"], sh["w"]
    rec["rms_px"] = math.sqrt(float(np.sum(ww * rr * rr) / max(np.sum(ww), 1e-12)))
    if "P" in sh:                                              # 描き直した線から、実際の端の点までの最大のずれ
        dev = _path_dev(sh["P"], _boundary(rec, 1.0))
        rec["max_dev_px"] = float(np.max(dev))
        if rec["max_dev_px"] > ctx.tol + 1.5 * ctx.blur:
            reasons.append("detail_lost")
    inl = float(np.mean(np.abs(rr) <= ctx.tol))
    cov = min(1.0, sh["seen"] / sh["per"]) * inl if sh["per"] > 0 else 0.0
    rec["coverage"] = cov
    rec.update(level)
    if sh["gap"] > 3.0 * ctx.blur + 2.0:
        reasons.append("gap_bridged")
    if inl < 0.97:
        reasons.append("part_of_outline_off_the_shape")
    if sh.get("alt"):
        reasons.append("could_be_" + sh["alt"])
    if sh.get("border"):
        reasons.append("touches_image_border")
    if cov < 0.8 and "gap_bridged" not in reasons:
        reasons.append("outline_incomplete")
    if t == "arc" and rec["sweep_deg"] < 40.0:
        reasons.append("short_arc_radius_uncertain")
    rec["certainty"] = "low" if reasons else "high"
    rec["reasons"] = reasons
    return _tidy(rec, getattr(ctx, "digits", 4))


def _path_devs(P, B, limit=np.inf):
    """点 P から点列 B(1 画素刻み)までの距離を、P の 256 点ごとに返す。近い順に探す代わりに、升目ごとに候補を絞る。

    A block with no segment within 6 px of its bounding box is farther than 6 px everywhere: with a smaller *limit* it
    is given as infinite instead of being measured against the whole of B.
    """
    a, b = B[:-1], B[1:]
    top, low = np.maximum(a, b), np.minimum(a, b)
    for i in range(0, len(P), 256):
        Q = P[i:i + 256]
        m = np.all((top >= Q.min(0) - 6.0) & (low <= Q.max(0) + 6.0), 1)
        if np.any(m):
            yield _dist_to_path(Q, a[m], b[m])
        else:
            yield _dist_to_path(Q, a, b) if limit > 5.9 else np.full(len(Q), np.inf)


def _path_dev(P, B):
    """点 P から点列 B までの距離。"""
    return np.concatenate(list(_path_devs(P, B)))


def _path_within(P, B, limit):
    """``np.max(_path_dev(P, B)) <= limit``, stopping at the first block of P that is farther away."""
    return all(float(np.max(d)) <= limit for d in _path_devs(P, B, limit))


def _half_extent(s):
    """形の外接円のおおよその半径 [px](並べ替えと比べるのに使う)。"""
    t = s["type"]
    if t == "circle":
        return s["r"]
    if t == "ellipse":
        return s["ra"]
    if t == "slot":
        return s["l1"]
    B = _boundary(s, 4.0)
    if t in ("line", "arc", "path"):
        return 0.5 * float(np.hypot(*np.ptp(B, axis=0)))
    return float(np.max(np.hypot(B[:, 0] - s["cx"], B[:, 1] - s["cy"])))


def _inside(P, x, y):
    """点 (x, y) が閉じた折れ線 P の中か(偶奇則)。"""
    x0, y0, x1, y1 = P[:-1, 0], P[:-1, 1], P[1:, 0], P[1:, 1]
    m = (y0 > y) != (y1 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
    return bool(np.count_nonzero(m & (x < xi)) % 2)


def _dir_items(shapes):
    """向きを持つ物 → (id, 角度, 長さ, 正方形か)。多角形と輪郭の辺は ``F1.2``(F1 の 2 番目の区間)と書く。"""
    out = []
    for s in shapes:
        t = s["type"]
        if t in ("rectangle", "rounded_rectangle", "slot"):
            out.append((s["id"], s["angle_deg"], 2 * s["l1"], t != "slot" and s["l1"] - s["l2"] < 1.0))
        elif t in ("line", "polygon", "profile", "path"):
            for k, g in enumerate(_shape_segments(s)):
                if g["type"] != "line":
                    continue
                dx, dy = g["p1"][0] - g["p0"][0], g["p1"][1] - g["p0"][1]
                L = math.hypot(dx, dy)
                if t == "line" or L >= max(10.0, 0.3 * _half_extent(s)):
                    out.append((s["id"] if t == "line" else "%s.%d" % (s["id"], k + 1),
                                math.degrees(math.atan2(dy, dx)), L, False))
    return out


def _ang_diff(a, b):
    return abs((a - b + 90.0) % 180.0 - 90.0)


def _directions(shapes, tol):
    groups = []
    for sid, ang, L, square in sorted(_dir_items(shapes), key=lambda t: -t[2]):
        for g in groups:
            lim = min(2.0, math.degrees(2.0 * tol / min(L, g["L"])))
            if _ang_diff(ang, g["angle"]) <= lim or (square and _ang_diff(ang + 90.0, g["angle"]) <= lim):
                g["members"].append(sid)
                g["dev"] = max(g["dev"], min(_ang_diff(ang, g["angle"]),
                                             _ang_diff(ang + 90.0, g["angle"]) if square else 180.0))
                break
        else:
            groups.append({"angle": ang, "L": L, "members": [sid], "dev": 0.0})
    rel = []
    for g in groups:
        if len(g["members"]) > 1:
            rel.append({"type": "parallel", "members": sorted(g["members"], key=_idkey), "angle_deg": _f(g["angle"]),
                        "max_dev_deg": _f(g["dev"])})
    for i, g in enumerate(groups):
        for h in groups[i + 1:]:
            lim = min(2.0, math.degrees(2.0 * tol / min(h["L"], g["L"])))
            d = abs(_ang_diff(g["angle"], h["angle"]) - 90.0)
            if d <= lim:
                rel.append({"type": "perpendicular", "members": [g["members"][0], h["members"][0]],
                            "max_dev_deg": _f(d)})
    return rel


def _idkey(s):
    a, _, b = s[1:].partition(".")
    return (s[:1], int(a) if a.isdigit() else 0, int(b) if b.isdigit() else 0)


_MAIN = {"circle": ("diameter",), "ellipse": ("major", "minor"), "rectangle": ("length", "width"),
         "rounded_rectangle": ("length", "width"), "slot": ("length", "width"), "arc": ("radius",)}


def _ends(g, keys):
    """組の中で、どれかの寸法が最小か最大の行(ほかの行とは比べなくてよい)。"""
    return [f(g, key=lambda s: s["size"][k]) for k in keys for f in (min, max)] if g else []


def _equal_groups(shapes, upp, tol):
    """同じ型・同じ寸法の組(1 個だけの組も含む)。"""
    out = []
    for t, keys in _MAIN.items():
        rest = sorted([s for s in shapes if s["type"] == t], key=lambda s: tuple(s["size"][k] for k in keys))
        while rest:
            g = []
            for s in rest:                                             # 組のどの 2 つも許容差の中
                if all(abs(s["size"][k] - m["size"][k]) <= tol * upp * (1 + 1e-9) for m in _ends(g, keys) for k in keys):
                    g.append(s)
            rest = [s for s in rest if s not in g]
            out.append(sorted(g, key=lambda s: _idkey(s["id"])))
    return out


def _steps_equal(v, tol):
    d = np.diff(v)
    return len(d) > 0 and float(np.max(np.abs(d - d.mean()))) <= tol


def _levels(x, tol):
    o = np.sort(x)
    cut = np.nonzero(np.diff(o) > 2 * tol)[0] + 1
    return [float(g.mean()) for g in np.split(o, cut)], max(float(np.ptp(g)) for g in np.split(o, cut))


def _grid(C, tol):
    """中心の点がすべて nx × ny の格子に乗るか。乗れば dict。"""
    n = len(C)
    d = C - C[0]
    L = np.hypot(d[:, 0], d[:, 1])
    for k in np.argsort(L)[1:]:
        th = math.atan2(d[k, 1], d[k, 0])
        th = (th + math.pi / 4) % (math.pi / 2) - math.pi / 4      # 横に近い軸を x 方向とする
        c, s = math.cos(th), math.sin(th)
        U, V = C[:, 0] * c + C[:, 1] * s, -C[:, 0] * s + C[:, 1] * c
        (lu, eu), (lv, ev) = _levels(U, tol), _levels(V, tol)
        if (len(lu) >= 2 and len(lv) >= 2 and len(lu) * len(lv) == n and max(eu, ev) <= 2 * tol
                and _steps_equal(lu, tol) and _steps_equal(lv, tol)):
            iu = np.argmin(np.abs(U[:, None] - np.array(lu)), 1)
            iv = np.argmin(np.abs(V[:, None] - np.array(lv)), 1)
            if len(np.unique(iv * len(lu) + iu)) != n:                 # 2 個が 1 つの升に入り、空いた升がある
                continue
            o = np.lexsort((iu, iv))
            return {"nx": len(lu), "ny": len(lv), "pitch_x": float(np.diff(lu).mean()),
                    "pitch_y": float(np.diff(lv).mean()), "angle_deg": math.degrees(th), "order": o}
    return None


def _ring(C, centre, tol):
    """*centre* のまわりに等角度で 1 周するか。centre が None なら点から求める(3 点以上)。"""
    n = len(C)
    if n < 3:
        return None
    if centre is None:
        A = np.column_stack([2 * C, np.ones(n)])
        sol, _, rank, _ = np.linalg.lstsq(A, np.sum(C * C, 1), rcond=None)
        if rank < 3:
            return None
        centre = sol[:2]
    d = C - centre
    R = np.hypot(d[:, 0], d[:, 1])
    if np.ptp(R) > 2 * tol or R.mean() < 2 * tol:
        return None
    a = np.arctan2(d[:, 1], d[:, 0]) % (2 * math.pi)
    o = np.argsort(a)
    step = np.diff(np.append(a[o], a[o][0] + 2 * math.pi))
    if np.max(np.abs(step - 2 * math.pi / n)) * R.mean() > 2 * tol:
        return None
    return {"cx": float(centre[0]), "cy": float(centre[1]), "R": float(R.mean()), "order": o}


def _rows(C, tol):
    """等間隔で 1 列に並ぶ 3 点以上の部分集合(長い順、重なりなし)。"""
    n = len(C)
    if n < 3 or n > 80:
        return []
    found = []
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            v = C[j] - C[i]
            if np.min(np.hypot(*(C - (C[i] - v)).T)) <= 2 * tol:
                continue                                              # もっと手前から始まる
            run = [i, j]
            while True:
                m = len(run)
                p = C[i] + (C[run[-1]] - C[i]) * (m / (m - 1.0))
                k = np.hypot(*(C - p).T)
                b = int(np.argmin(k))
                if k[b] > 2 * tol or b in run:
                    break
                run.append(b)
            if len(run) >= 3 and (v[0] > 0 or (abs(v[0]) <= 1e-9 and v[1] > 0)):
                found.append(run)
    out, used = [], set()
    for run in sorted(found, key=lambda r: (-len(r), float(np.hypot(*(C[r[1]] - C[r[0]]))), r)):
        if not used.intersection(run):
            used.update(run)
            out.append(run)
    return out


def _mirror(shapes, bnd, tol):
    """すべての閉じた形が互いに写る鏡映の軸を探す。"""
    if not shapes or len(shapes) > 60:
        return []
    C = np.array([[s["cx"], s["cy"]] for s in shapes])
    big = max(range(len(shapes)), key=lambda i: _half_extent(shapes[i]))
    g = C.mean(0)
    cand = []
    for s in shapes:
        if "angle_deg" in s:
            cand += [s["angle_deg"], s["angle_deg"] + 90.0]
    for i in range(len(shapes)):
        d = C[i] - g
        if np.hypot(*d) > 4 * tol:
            cand.append(math.degrees(math.atan2(d[1], d[0])))
        for j in range(i):
            e = C[i] - C[j]
            if shapes[i]["type"] == shapes[j]["type"] and np.hypot(*e) > 4 * tol:
                cand.append(math.degrees(math.atan2(e[1], e[0])) + 90.0)
    if shapes[big]["type"] == "polygon":
        for x, y in shapes[big]["vertices"]:
            cand.append(math.degrees(math.atan2(y - shapes[big]["cy"], x - shapes[big]["cx"])))
        V = np.array(shapes[big]["vertices"])
        for x, y in 0.5 * (V + np.roll(V, -1, 0)):
            cand.append(math.degrees(math.atan2(y - shapes[big]["cy"], x - shapes[big]["cx"])))
    elif shapes[big]["type"] == "profile":
        cand += [0.0, 90.0]
        cand += [math.degrees(math.atan2(s["p1"][1] - s["p0"][1], s["p1"][0] - s["p0"][0])) + k
                 for s in _shape_segments(shapes[big]) if s["type"] == "line" for k in (0.0, 90.0)]
    out, tried = [], []
    span = max(float(np.max(np.hypot(*(C - g).T))), _half_extent(shapes[big]))
    for a in cand:
        a = _fold(a)
        if any(_ang_diff(a, t) * math.pi / 180.0 * span < tol for t in tried):
            continue
        tried.append(a)
        u = np.array([math.cos(math.radians(a)), math.sin(math.radians(a))])

        def flip(X):
            d = np.asarray(X, float) - g
            return g + 2.0 * np.outer(d @ u, u) - d
        F = flip(C)
        worst, ok = 0.0, True
        for i, s in enumerate(shapes):
            hit = None
            for j, t in enumerate(shapes):
                e = float(np.hypot(*(F[i] - C[j])))
                if t["type"] != s["type"] or e > 2 * tol or abs(_half_extent(s) - _half_extent(t)) > 2 * tol:
                    continue
                if s["type"] != "circle":                             # 向きや形も写るか / orientation too
                    Q = flip(bnd[i][:: max(1, len(bnd[i]) // 40)])
                    e = max(e, float(np.max(_dist_to_path(Q, bnd[j][:-1], bnd[j][1:]))))
                    if e > 3 * tol:
                        continue
                hit = e if hit is None else min(hit, e)
            if hit is None:
                ok = False
                break
            worst = max(worst, hit)
        if ok:
            out.append({"cx": _f(g[0]), "cy": _f(g[1]), "angle_deg": _f(a), "max_dev_px": _f(worst)})
    return sorted(out, key=lambda t: (t["max_dev_px"]))


def _dist_to_path(Q, a, b):
    """点列 Q から線分 a[i]–b[i] の集まりまでの距離。"""
    v = b - a
    L2 = np.maximum(np.sum(v * v, 1), 1e-12)
    t = np.clip(np.einsum("ijk,jk->ij", Q[:, None] - a[None], v) / L2, 0.0, 1.0)
    return np.min(np.hypot(*(np.moveaxis(Q[:, None] - (a[None] + t[..., None] * v[None]), 2, 0))), 1)


def _geometry_size(s, upp):
    """行の形の値(cx・r・l1 …)から出した寸法(``unit`` の単位)。形の値から出せない寸法は含まない。"""
    t, out = s["type"], {}
    try:
        if t == "circle":
            out["diameter"] = 2 * float(s["r"])
        elif t == "ellipse":
            out["major"], out["minor"] = 2 * float(s["ra"]), 2 * float(s["rb"])
        elif t in ("rectangle", "rounded_rectangle", "slot"):
            out["length"], out["width"] = 2 * float(s["l1"]), 2 * float(s["l2"])
            if t == "slot":
                out["center_distance"] = 2 * (float(s["l1"]) - float(s["l2"]))
            elif t == "rounded_rectangle":
                out["corner_radius"] = float(s["corner_r"])
        elif t == "line":
            out["length"] = math.hypot(float(s["p1"][0]) - float(s["p0"][0]), float(s["p1"][1]) - float(s["p0"][1]))
        elif t == "arc":
            out["radius"] = float(s["r"])
        elif t == "polygon":
            # 頂点から(頂点を手で直した行の外形と対辺の寸法が、描いた輪郭と食い違っていた、SHAPE-06)
            V = np.asarray(s["vertices"], dtype=np.float64)
            if V.ndim == 2 and V.shape[1] == 2 and len(V) >= 3 and np.isfinite(V).all():
                out["extent_x"], out["extent_y"] = float(np.ptp(V[:, 0])), float(np.ptp(V[:, 1]))
                if _regular_now(s, V, upp):
                    m = len(V)
                    out["side"] = float(np.hypot(*(np.roll(V, -1, 0) - V).T).mean())
                    if m % 2 == 0:
                        out["across_flats"] = float(2 * np.hypot(*(V - V.mean(0)).T).mean() * math.cos(math.pi / m))
        elif t in ("profile", "path"):
            X = np.vstack([_seg_path(g, 1.0) for g in s["segments"]])
            out["extent_x"], out["extent_y"] = float(np.ptp(X[:, 0])), float(np.ptp(X[:, 1]))
    except (KeyError, TypeError, ValueError, IndexError):
        return {}
    return {k: _fu(v * upp, upp) for k, v in out.items()}


#: 頂点を手で直した正多角形を、まだ正多角形と見る辺と半径のばらつき(平均に対する比)。直していない行は検出の判定のまま
_REGULAR_SPREAD = 0.05


def _still_regular(V):
    """頂点 *V* の辺の長さと中心からの距離が、どちらも平均の 5 % 以内でそろうか。"""
    L = np.hypot(*(np.roll(V, -1, 0) - V).T)
    R = np.hypot(*(V - V.mean(0)).T)
    return bool(L.mean() > 0 and R.mean() > 0 and np.ptp(L) <= _REGULAR_SPREAD * L.mean()
                and np.ptp(R) <= _REGULAR_SPREAD * R.mean())


def _regular_now(s, V, upp):
    """正多角形の印の付いた行が、今の頂点 *V* でも正多角形か(R121_SHAPE-04)。

    検出のままの頂点(辺の数・辺の長さの平均・外形が ``size`` と合う)なら検出の判定のまま。頂点を手で直した行
    (外形が変わらない直し、内へ動かした頂点、消した頂点も)は、辺と中心からの距離のばらつきで判定し直す。"""
    if not s.get("regular"):
        return False
    return _still_regular(V) if _vertices_edited(s, V, upp) else True


def _vertices_edited(s, V, upp):
    """多角形の行の頂点 *V* が、検出のままでない(辺の数・辺の長さの平均・外形のどれかが ``size`` と合わない)か。"""
    size = s.get("size") or {}
    L = np.hypot(*(np.roll(V, -1, 0) - V).T)
    now = {"side": float(L.mean()) * upp, "extent_x": float(np.ptp(V[:, 0])) * upp,
           "extent_y": float(np.ptp(V[:, 1])) * upp}
    edited = s.get("n_sides") is not None and s.get("n_sides") != len(V)
    return edited or any(isinstance(size.get(k), (int, float)) and abs(float(size[k]) - v) > 1e-3 * upp + 1e-12
                         for k, v in now.items())


def _outline_centroid(s):
    """多角形・閉じた輪郭の今の形の (重心, 符号つきの面積) [px]。"""
    P = np.asarray(s["vertices"], np.float64) if s["type"] == "polygon" else _boundary(s, 0.25)[:-1]
    return _centroid(P)


def _fresh_geometry(s):
    """形の値から決まるほかの欄(中心・向き・区間・辺の数・弧の両端)を、今の形の値に合わせた行(元の行は変えない)。

    直していない行の欄は、丸めの差(0.002 px)の中なのでそのまま残る。多角形と閉じた輪郭の中心はいつも重心。
    弧は、両端と角度が食い違えば角度を採る(角度が無ければ両端の向き)。
    """
    t, new = s["type"], {}
    if t in ("polygon", "profile"):
        c = _outline_centroid(s)[0]
        new.update(cx=_f(c[0]), cy=_f(c[1]))
        if t == "polygon" and "n_sides" in s:
            new["n_sides"] = len(s["vertices"])
    elif t in ("path", "line"):
        X = np.vstack([_seg_path(g, 1.0) for g in _shape_segments(s)])
        c = 0.5 * (X.min(0) + X.max(0))
        new.update(cx=_f(c[0]), cy=_f(c[1]))
        if t == "line" and "angle_deg" in s:
            d = X[-1] - X[0]
            a = _f(_fold(math.degrees(math.atan2(d[1], d[0]))))
            if _ang_diff(a, float(s["angle_deg"] or 0.0)) * math.pi / 180.0 * float(np.hypot(*d)) > 0.01:
                new["angle_deg"] = a
    elif t == "arc":
        g = _full_arc({k: v for k, v in s.items() if v is not None})
        for p, d in (("p0", "start_deg"), ("p1", "end_deg")):
            k = math.radians(g[d])
            q = [_f(g["cx"] + g["r"] * math.cos(k)), _f(g["cy"] + g["r"] * math.sin(k))]
            if math.hypot(q[0] - g[p][0], q[1] - g[p][1]) > 0.02 + 1e-5 * g["r"]:
                new[p] = q
        if "sweep_deg" in s and abs(_sweep(g) - float(s["sweep_deg"] or 0.0)) > 1e-3:
            new["sweep_deg"] = _f(_sweep(g))
    elif t in ("rectangle", "rounded_rectangle", "slot") and "segments" in s:
        now, old = _tidy(_shape_segments(s)), s["segments"]
        if len(now) != len(old) or any(a["type"] != b.get("type") or b.get(k) is None or math.dist(a[k], b[k]) > 2e-3
                                       for a, b in zip(now, old) for k in ("p0", "p1")):
            new["segments"] = now
    for k in ("cx", "cy"):
        if k in new and _is_num(s.get(k)) and abs(new[k] - float(s[k])) <= 2e-3:
            del new[k]
    return dict(s, **new) if new else s


def _fresh_sizes(s, upp):
    """形の値を手で直した行は、``size`` を形の値から出し直す(変わった寸法の ``size_sd`` は None)。"""
    s = _fresh_geometry(s)
    g = _geometry_size(s, upp)
    size, sd = dict(s.get("size") or {}), dict(s.get("size_sd") or {})
    for k, v in g.items():
        old = size.get(k)
        if old is None or not isinstance(old, (int, float)) or abs(float(old) - v) > 1e-3 * upp + 1e-12:
            sd[k] = None
        size[k] = v
    if s.get("type") in ("polygon", "profile") and "extent_x" in g and "area" in size:
        # 面積はいつも今の頂点・区間から(外形・周の長さ・頂点の数が同じままの直しは、寸法を比べても見つからない)
        size["area"], sd["area"] = _fu(abs(_outline_centroid(s)[1]) * upp * upp, upp, 2), None
    out = dict(s, size=size, size_sd=sd)
    if s.get("type") == "polygon" and s.get("regular") and "extent_x" in g:
        for k in ("side", "across_flats"):
            if k not in g:
                # 直した頂点がもう正多角形でない(R121_SHAPE-04)か、辺の数が奇数になった: 古い寸法を残さない
                size.pop(k, None)
                sd.pop(k, None)
        if "side" not in g:
            out["regular"] = False
    return out


_NUM_FIELDS = ("cx", "cy", "r", "ra", "rb", "l1", "l2", "corner_r", "angle_deg", "start_deg", "end_deg", "sweep_deg",
               "rms_px", "max_dev_px", "coverage", "line_edges_px")
def _plain(v):
    """制御文字(改行を含む)の無い文字列か(id・型・単位。SVG と文字の表を壊さないように)。"""
    return isinstance(v, str) and not any(ord(c) < 32 or 0x7F <= ord(c) < 0xA0 or c in "\u2028\u2029" for c in v)


def _is_num(v):
    if isinstance(v, np.ndarray) and v.ndim == 0:     # R121_SHAPE-08: np.array(100.) も数(1.3.1 の表は受けていた)
        v = v[()]
    return isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_)) \
        and math.isfinite(float(v))


def _is_seq(v):
    """列(list・tuple・1 次元以上の numpy の配列。SHAPE-05: 手で作った表の ndarray の頂点を断っていた)。"""
    return isinstance(v, (list, tuple)) or (isinstance(v, np.ndarray) and v.ndim >= 1)


def _is_point(v):
    return _is_seq(v) and len(v) == 2 and all(_is_num(x) for x in v)


def _is_level(v):
    return v is None or _is_num(v) or (_is_seq(v) and len(v) in (3, 4) and all(_is_num(x) for x in v))


#: 型ごとに描くのに要る形の値 / the shape values each type needs.
NEED = {"circle": ("cx", "cy", "r"), "ellipse": ("cx", "cy", "ra", "rb"), "rectangle": ("cx", "cy", "l1", "l2"),
        "rounded_rectangle": ("cx", "cy", "l1", "l2", "corner_r"), "slot": ("cx", "cy", "l1", "l2"),
        "polygon": ("vertices",), "line": ("p0", "p1"), "arc": ("cx", "cy", "r"), "profile": ("segments",),
        "path": ("segments",)}


def _check_table(table, op, need_id=True):
    """形の表の欄の型を確かめる(壊れた表は ValueError。中で KeyError・TypeError にしない)。

    見るのは型と形だけ(足りない形の値は描く側が確かめる)。id・型・単位は制御文字の無い文字列。
    """
    if not isinstance(table, dict) or not isinstance(table.get("shapes"), list):
        raise ValueError("%s: expected a shape table (a dict with a list under 'shapes'), got %r"
                         % (op, type(table).__name__))
    for key in ("relations", "missed"):
        v = table.get(key)
        # R121_SHAPE-08: tuple の列も受ける(relations=() を断っていた)
        if v is not None and not (isinstance(v, (list, tuple)) and all(isinstance(x, (dict, list, tuple)) for x in v)):
            raise ValueError("%s: the table's %s must be a list, got %r" % (op, key, type(v).__name__))
    u = table.get("units_per_pixel")
    if u is not None and not (_is_num(u) and float(u) > 0):
        raise ValueError("%s: units_per_pixel must be a positive number or None, got %r" % (op, u))
    if table.get("unit") is not None and not _plain(table["unit"]):
        raise ValueError("%s: unit must be a plain text without control characters, got %r" % (op, table["unit"]))
    if not _is_level(table.get("background")):
        raise ValueError("%s: background must be a number, an RGB triple or None, got %r" % (op, table["background"]))
    for k, s in enumerate(table["shapes"]):
        if not isinstance(s, dict):
            raise ValueError("%s: row %d is not a dict" % (op, k))
        t = s.get("type")
        if not isinstance(t, str) or t not in PREFIX:
            raise ValueError("%s: row %d has unknown type %r (known: %s)" % (op, k, t, ", ".join(sorted(PREFIX))))
        sid = s.get("id")
        if (need_id or sid is not None) and not (_plain(sid) and sid):
            raise ValueError("%s: row %d needs an id without control characters, got %r" % (op, k, sid))
        name = "row %d (%s)" % (k, sid if _plain(sid) else t)
        miss = [f for f in NEED[t] + (("cx", "cy") if need_id else ()) if s.get(f) is None]
        if miss:
            raise ValueError("%s: %s lacks %s" % (op, name, ", ".join(dict.fromkeys(miss))))
        for f in _NUM_FIELDS:
            if s.get(f) is not None and not _is_num(s[f]):
                raise ValueError("%s: %s.%s must be a finite number, got %r" % (op, name, f, s[f]))
        for f in ("p0", "p1"):
            if s.get(f) is not None and not _is_point(s[f]):
                raise ValueError("%s: %s.%s must be an (x, y) point, got %r" % (op, name, f, s[f]))
        if "vertices" in s and not (_is_seq(s["vertices"]) and len(s["vertices"]) >= 3
                                    and all(_is_point(p) for p in s["vertices"])):
            raise ValueError("%s: %s.vertices must be at least 3 (x, y) points" % (op, name))
        if "segments" in s:
            segs = s["segments"]
            if not isinstance(segs, list) or not all(isinstance(g, dict) for g in segs):
                raise ValueError("%s: %s.segments must be a list of dicts" % (op, name))
            for i, g in enumerate(segs):
                if g.get("type") not in ("line", "arc", "polyline"):
                    raise ValueError("%s: %s.segments[%d] has unknown type %r" % (op, name, i, g.get("type")))
                for f in ("cx", "cy", "r", "start_deg", "end_deg"):
                    if g.get(f) is not None and not _is_num(g[f]):
                        raise ValueError("%s: %s.segments[%d].%s must be a finite number" % (op, name, i, f))
                for f in ("p0", "p1"):
                    if g.get(f) is not None and not _is_point(g[f]):
                        raise ValueError("%s: %s.segments[%d].%s must be an (x, y) point" % (op, name, i, f))
                if "points" in g and not (_is_seq(g["points"]) and len(g["points"]) >= 2
                                          and all(_is_point(p) for p in g["points"])):
                    raise ValueError("%s: %s.segments[%d].points must be at least 2 (x, y) points" % (op, name, i))
        for f in ("size", "size_sd"):
            v = s.get(f)
            if v is not None and not (isinstance(v, dict) and all(isinstance(a, str) and (b is None or _is_num(b))
                                                                   for a, b in v.items())):
                raise ValueError("%s: %s.%s must map names to numbers" % (op, name, f))
        for f in ("fill", "around", "right", "left", "stroke"):
            if not _is_level(s.get(f)):
                raise ValueError("%s: %s.%s must be a number, an RGB triple or None, got %r" % (op, name, f, s[f]))
        for f in ("within", "inside", "certainty"):
            if s.get(f) is not None and not _plain(s[f]):
                raise ValueError("%s: %s.%s must be a plain text or None, got %r" % (op, name, f, s[f]))
        if s.get("reasons") is not None and not (isinstance(s["reasons"], list) and all(_plain(r) for r in s["reasons"])):
            raise ValueError("%s: %s.reasons must be a list of plain texts" % (op, name))
    return table


def _table(table, op):
    if not isinstance(table, dict) or table.get("kind") != "shapetable" or not isinstance(table.get("shapes"), list):
        raise ValueError("%s: expected the table returned by detect_shapes, got %r" % (op, type(table).__name__))
    _check_table(table, op)
    ids = [s["id"] for s in table["shapes"]]
    if len(set(ids)) != len(ids):
        raise ValueError("%s: the ids of the table are not unique" % op)
    return table


def shapes_relations(table, tol_px=0.5):
    """形の表(shapetable)に、形どうしの関係を付け直して返す(同じ寸法・同心・等間隔・平行・対称など)。

    Re-derive the relations between the shapes of a table and return a new table. ``detect_shapes`` calls this
    already; call it again to change the tolerance or after editing rows by hand. 行の ``size`` は形の値(``r``・
    ``l1`` …)から出し直す(手で直した寸法は ``size_sd`` が None になる)。
    多角形と閉じた輪郭の面積・中心、長方形の ``segments``、線と弧の両端・向き・角も、今の形の値に合わせる。
    ``rms_px``・``max_dev_px``・``coverage``・``certainty``・明るさ・``within`` は検出した時の測定のまま残る。

    関係 / relations (``table["relations"]``、長さは表の ``unit``、位置は画素):
      ``equal_size``        同じ型で寸法が等しい組。``value``(平均)・``spread``(最大 − 最小)
      ``concentric``        円・楕円・円弧の中心が一致。``same_center`` は長方形・長穴を含む組
      ``equal_spacing``     同じ寸法の形が 1 列に等間隔(3 個以上、``members`` は並び順)。``pitch``・``angle_deg``
      ``grid``              同じ寸法の形が nx × ny の格子。``pitch_x``・``pitch_y``・``angle_deg``
      ``circular_pattern``  同じ寸法の形が円周に等角度で 1 周。``pitch_diameter``・``step_deg``・``cx``・``cy``
      ``parallel``・``perpendicular``  直線・長方形・長穴の向き(長方形は長い辺の向き、正方形は両方)
      ``mirror_symmetry``   閉じた形の全部が互いに写る軸。``axes``(cx, cy, angle_deg, max_dev_px)

    許容差は画素で 1 つだけ: 位置と寸法は ``tol_px`` 以内、向きは短い方の長さの両端のずれが ``tol_px`` 以内
    (上限 2°)。同じ寸法の組は、どの 2 つの差も ``tol_px`` 以内。格子・等間隔・対称は位置の誤差が両側から入るので 2 倍まで許す。表の ``edge_noise_px`` が大きい
    時は許容差をその 4 倍まで広げ、使った値を ``relation_tol_px`` に書く。**関係は許容差の中で一致したという
    測定であって、設計の意図ではない** —— 差は ``spread``・``max_dev_*`` で確かめられる。``profile`` と
    ``polygon`` の辺は平行・直交の対象にしない(辺は ``segments`` にある)。

    Raises: ValueError(表でない、``tol_px`` が正でない)。
    """
    op = "shapes_relations"
    _table(table, op)
    tol = require_positive_finite(tol_px, "tol_px", op)
    tol = max(tol, 4.0 * float(table.get("edge_noise_px") or 0.0))
    upp = float(table.get("units_per_pixel") or 1.0)
    shapes = [_fresh_sizes(s, upp) for s in table["shapes"]]     # 手で直した形の値に寸法を合わせる
    rel = []
    groups = _equal_groups(shapes, upp, tol)
    for g in groups:
        if len(g) < 2:
            continue
        keys = _MAIN[g[0]["type"]]
        rel.append({"type": "equal_size", "shape": g[0]["type"], "members": [s["id"] for s in g], "count": len(g),
                    "value": {k: _fu(np.mean([s["size"][k] for s in g]), upp) for k in keys},
                    "spread": {k: _fu(np.ptp([s["size"][k] for s in g]), upp) for k in keys}})
    # 中心の一致 / common centres
    rest = [s for s in shapes if s["type"] not in ("line", "polygon", "profile", "path")]
    while rest:
        a = rest[0]
        g = [s for s in rest if math.hypot(s["cx"] - a["cx"], s["cy"] - a["cy"]) <= tol]
        while len(g) > 2:                                             # 平均の中心からも許容差の中に
            C = np.array([[s["cx"], s["cy"]] for s in g])
            far = np.hypot(*(C - C.mean(0)).T)
            if far.max() <= tol * (1 + 1e-9):
                break
            g.pop(1 + int(np.argmax(far[1:])))
        rest = [s for s in rest if s not in g]
        if len(g) > 1:
            C = np.array([[s["cx"], s["cy"]] for s in g])
            name = "concentric" if all(s["type"] in ("circle", "ellipse", "arc") for s in g) else "same_center"
            rel.append({"type": name, "members": [s["id"] for s in g], "cx": _f(C[:, 0].mean()), "cy": _f(C[:, 1].mean()),
                        "max_dev_px": _f(np.max(np.hypot(*(C - C.mean(0)).T)))})
    # 並び / patterns
    centres = [np.array([s["cx"], s["cy"]]) for s in shapes if s["type"] in CLOSED]
    for g in groups:
        if len(g) < 3 or g[0]["type"] == "arc":
            continue
        C = np.array([[s["cx"], s["cy"]] for s in g])
        ids = [s["id"] for s in g]
        grid = _grid(C, tol) if 4 <= len(C) <= 2000 else None
        if grid:
            rel.append({"type": "grid", "members": [ids[k] for k in grid["order"]], "nx": grid["nx"], "ny": grid["ny"],
                        "pitch_x": _fu(grid["pitch_x"] * upp, upp), "pitch_y": _fu(grid["pitch_y"] * upp, upp),
                        "angle_deg": _f(grid["angle_deg"])})
        done = set(range(len(C))) if grid else set()
        ring = _ring(C, None, tol)
        if ring is None:
            for c in centres:
                R = np.hypot(*(C - c).T)
                for r0 in np.unique(np.round(R, 0)):
                    m = np.nonzero(np.abs(R - r0) <= 2 * tol + 0.5)[0]
                    if len(m) >= 3 and r0 > 2 * tol:
                        k = _ring(C[m], c, tol)
                        if k:
                            ring = dict(k, order=m[k["order"]])
                            break
                if ring:
                    break
        if ring:
            n = len(ring["order"])
            done |= {int(k) for k in ring["order"]}
            rel.append({"type": "circular_pattern", "members": [ids[k] for k in ring["order"]], "count": n,
                        "pitch_diameter": _fu(2 * ring["R"] * upp, upp), "step_deg": _f(360.0 / n),
                        "cx": _f(ring["cx"]), "cy": _f(ring["cy"])})
        left = [k for k in range(len(C)) if k not in done]
        for run in _rows(C[left], tol):
            Q = C[left][run]
            v = (Q[-1] - Q[0]) / (len(Q) - 1)
            rel.append({"type": "equal_spacing", "members": [ids[left[k]] for k in run], "count": len(run),
                        "pitch": _fu(np.hypot(*v) * upp, upp), "angle_deg": _f(_fold(math.degrees(math.atan2(v[1], v[0])))),
                        "max_dev_px": _f(np.max(np.hypot(*(Q - (Q[0] + np.outer(np.arange(len(Q)), v))).T)))})
    rel += _directions(shapes, tol)
    closed = [s for s in shapes if s["type"] in CLOSED]
    if len(closed) >= 2 or (closed and closed[0]["type"] in ("polygon", "profile")):
        axes = _mirror(closed, [_boundary(s) for s in closed], tol)
        if axes:
            rel.append({"type": "mirror_symmetry", "members": [s["id"] for s in closed], "n_axes": len(axes),
                        "axes": axes[:4]})
    return dict(table, shapes=shapes, relations=rel, relation_tol_px=_f(tol))


def detect_shapes(img, units_per_pixel=None, unit="mm", tol_px=0.5, min_size_px=10.0, min_contrast=0.1, sigma=None,
                  max_shapes=200):
    """画像から円・楕円・長方形・長穴・多角形・直線・円弧を見つけ、寸法と関係の表(shapetable)を返す。

    Find circles, ellipses, rectangles, slots, polygons, lines and arcs in one image and return a JSON-ready table
    with their sizes and relations. 引数なしで動く: ``detect_shapes(img)``。返る表はそのまま
    ``annotate_shapes(img, table)``(画像の上の寸法)と ``shapes_drawing(table)``(図面)に渡せる。

    Parameters
    ----------
    img : (H, W) か (H, W, 3)。値の範囲は問わない(明暗の差は画像の幅に対する割合で見る)。
    units_per_pixel, unit : 1 画素の実寸とその単位。**None(既定)なら寸法は画素のまま**で ``unit`` は ``"px"`` になる。
        縮尺を画像から推測することはしない。
    tol_px : 形からのずれの許容差 [px]。これに収まる、いちばん単純な形を採る。関係の許容差にも使う。
    min_size_px : これより小さい閉じた形と、この 2 倍より短い直線・円弧は表に入れない。
    min_contrast : 端の明暗の差の下限(画像の明暗の幅(軽くならした画像の 0.5–99.5 %)に対する割合)。
    sigma : 端を探すガウス微分の σ [px](0.5–10)。None なら 1.2 で、雑音の標準偏差が明暗の幅の 1/4 を超える時だけ、
        それに比例して 3 まで広げる。使った値は ``sigma_px``。
    max_shapes : 表に入れる数の上限(大きい順)。入れなかった数は ``dropped`` に書く。

    Returns
    -------
    dict(そのまま ``json.dumps`` できる): ``kind`` = ``"shapetable"``、``image_shape``、``coordinates``(座標と角度の
    約束を文で)、``unit``、``units_per_pixel``、``background``(下地の明るさ)、``edge_noise_px``(端の点の位置の雑音の
    見積もり)、``shapes``、``relations``(:func:`shapes_relations`)、``edges_explained``(見つけた端のうち表のどれかの
    線に乗った割合。端の幅が画像の短辺の 1/8(と 8 px)を超えて形にしなかった閉じた鎖、つまりぼけすぎた物の輪郭も
    分母に入る)、``missed``(どの線にも乗らなかった端のまとまりの位置。そういう輪郭も入る)、``dropped``。
    **この表だけで同じ図が描ける**(:func:`shapedraw.shapes_image`、:func:`shapedraw.shapes_drawing`)。
    ``shapes`` の 1 行:
      ``id``(C1, R1, S1, …)・``type``・位置と形(**画素**、画素中心 = 整数、角度は画面で時計回り):
      circle ``cx cy r`` / ellipse ``cx cy ra rb angle_deg`` / rectangle・rounded_rectangle・slot
      ``cx cy l1 l2 angle_deg``(半分の長さ、l1 ≥ l2)+ ``corner_r`` / polygon ``vertices`` / profile ``segments``
      / line ``p0 p1 angle_deg`` / arc ``cx cy r p0 p1 start_deg end_deg sweep_deg``。
      ``closed`` と ``segments``: 描く順に並んだ線分(``p0 p1``)・円弧(``p0 p1 cx cy r start_deg end_deg
      clockwise``)・折れ線(``p0 p1 points``)。前の終点が次の始点で、閉じた形は最後の終点が最初の始点に戻る。
      ``size``(**unit の単位**: diameter、length、width、center_distance、corner_radius、radius、across_flats、
      extent_x …)と ``size_sd``(雑音だけから出した標準偏差。系統誤差は含まない。出せない時は None)
      ``rms_px``・``max_dev_px``(この行だけで描き直した線から、実際の端の点までの最大のずれ)・``coverage``(輪郭のうち実際に見えて形に乗った割合 0–1)・``contrast``・
      ``inside``("dark" = 中が暗い / "bright" / 直線と円弧は None)・``within``(すぐ外側の形の id か None)
      ``certainty``("high" / "low")と ``reasons``(low の理由): ``gap_bridged``(切れ目をつないだ)、
      ``part_of_outline_off_the_shape``(輪郭の 3 % 超が形から外れる)、``could_be_<型>``(別の形とも区別が
      つかない)、``part_kept_as_polyline``(直線にも円弧にも乗らない所を折れ線で残した)、``outline_incomplete``、``touches_image_border``、
      ``short_arc_radius_uncertain``(40° 未満の円弧)、``detail_lost``(描き直した線から外れる細かい形がある)、
      ``thin_line_ends_blurred``(細い線の両端はぼけで少しずつ外へ出る)、``narrow_length_blurred``(幅の狭い長穴・棒の
      長さはぼけで少し長く出る。4〜5 px の棒で 0.7 px)、``thin_line_or_thin_ring``(両側の端の間隔が 3.5 px 未満で、
      線で描いた形か本物の細い輪かを見分けられない。線の中心の 1 つの形にした)。
      線で描いた形と線は ``line_drawing`` = True で、位置と寸法は**線の中心**、``stroke`` は線の明るさ、``line_edges_px``
      は線の両側の端の間隔(細い線では、ぼけで実際の線の幅より広い。1 px の線で約 3 px)。

    限界 / Limits:
      - 端は明暗の段として測る。線の両側の端の間隔が 3.5 px 未満か、端のぼけの 3.15 倍未満(ぼけが線の幅より大きく、
        間隔が線の幅でなくぼけで決まる)の時は、両側の端の平均で線の中心の 1 つの形にし、certainty を low にする
        (``thin_line_or_thin_ring``。1〜2 px の線の 200 × 120 の長方形で 0.001 px、直径 59 の円で 0.06 px。ぼけ 1.5 の
        1 px の線も 1 つの形)。間隔がぼけの 3.15〜3.4 倍の時は両側の端を返すが、ぼけた細い線かもしれないので low に
        する。それより広い細い輪・穴の中のピン・溝の中のキーと、線で描いた太い線は、両側が別々の形になる(同心の関係が
        付く)。細い線で描いた直線は ``line`` になる(ぼけていても。長さが自分の端の点の 2 倍を超える楕円などにはしない)。
        ぼけはその 2 本の端そのもののぼけで見る(画像の中ほかの形のぼけではない)。円・楕円・箱(正方形は 90 度回った
        当てはめも)のほか、多角形(三角形・六角形・L 形など、辺の数が同じで、どの辺も平行に同じ間隔)の 2 本の端も
        1 つの形にする。角の短い辺(線の太さで欠けた角)は、隣の辺の交わる角として見る。円弧の混じる輪郭(D の形など)
        と、辺が 1 対 1 に対応しない多角形(先の鋭い星)も、内側の端がどこでも外側から同じ距離なら、外側の端を半分の
        間隔だけ内へ移した線の中心の 1 つの形にする。内側の端が線の太さの内に収まるが同じ距離でない時は、両側を返して
        low にする。棒などが細い線かどうかも、その形自身の端のぼけで見る。
      - 切れ目は、同じ直線・同じ円の続きで、隙間が両側の長さの和の半分以下の時だけつなぐ。雑音とぼけで切れた鎖は、
        順につなぐと輪になり(切れ目の合計が周の 1/4 以下)、円・楕円・箱に乗る時だけ 1 つの形にする(``gap_bridged``)。
        閉じた形の線に沿う開いた線の切れ端は ``along_outline_of_<id>`` で low にする。角が欠けた長方形は
        直線 4 本のまま返す。重なった形・影でつながった形は ``profile`` になる。
      - レンズのひずみと傾いた視点は直さない(先に補正する)。傾きがあれば円は楕円になる。
      - 角の丸みがぼけの幅(σ と画像のぼけ)の 3 倍より小さいと、丸みは測れず rectangle になる。
      - 雑音・ぼけ・傾きで外れ始める所(合成画像の 10 個の形、実測 2026-12-24)。雑音の標準偏差 ÷ 明暗の差:
    0.3 まで全部、0.4 で 97 %、0.5–0.75 で約 9 割。中心のずれの最大は 0.1 で 0.14 px、0.3 で 0.40 px、0.75 で
    1.1 px。画像のぼけ σ: 2 px まで全部、3–4 px で 96–98 %、5 px で 70 %(寸法のずれは σ 2 で 0.08 px、4 で 1.1 px)。
    視点の傾き: 1° は全部同じ型、3–5° で角丸の外形が ``profile`` になり、10° で 7 個、20° で 3 個だけが元の型。
      - 時間は端の点の数で決まる。部品の画像は 640×260 で 0.3 秒、300 万画素に穴 96 個で 1.3 秒。ものの多い写真は遅く、
        636×472 の実写で約 6 秒(2026-12-24、4 コアの計算機)。

    Raises: ValueError(2-D でない、16 画素未満、NaN・無限大、引数が範囲の外)。明暗の幅が値の大きさの 1e-9 以下か 1e-15 以下の画像は、丸め屑とみなして一様(形は無い)とする。

    来歴: Canny (1986) の非極大の抑制 / Devernay (1995) のサブピクセルの端とつなぎ方 / 区間の当てはめの費用を最小に
    する分割は Bellman の動的計画法 / Halir & Flusser (1998) の楕円の初期値 / Immerkær (1996) の雑音の見積もり。
    """
    op = "detect_shapes"
    a = _gray(img, op)
    tol = require_positive_finite(tol_px, "tol_px", op)
    small = require_positive_finite(min_size_px, "min_size_px", op)
    mc = require_positive_finite(min_contrast, "min_contrast", op)
    sg = 1.2 if sigma is None else require_positive_finite(sigma, "sigma", op)
    cap = require_int_param(max_shapes, "max_shapes", op, minimum=1)
    if not 0.5 <= sg <= 10.0:
        raise ValueError("%s: sigma must be within 0.5 .. 10, got %r" % (op, sigma))
    if mc >= 1.0:
        raise ValueError("%s: min_contrast is a fraction of the image range and must be below 1, got %r"
                         % (op, min_contrast))
    upp = 1.0 if units_per_pixel is None else require_positive_finite(units_per_pixel, "units_per_pixel", op)
    if units_per_pixel is not None and (not isinstance(unit, str) or not unit or unit == "px"):
        raise ValueError("%s: unit must name the real unit of units_per_pixel (e.g. 'mm'), got %r" % (op, unit))
    out = {"kind": "shapetable", "image_shape": [int(v) for v in a.shape], "coordinates": dict(COORDINATES),
           "unit": "px" if units_per_pixel is None else unit,
           "units_per_pixel": None if units_per_pixel is None else upp, "background": None, "sigma_px": sg,
           "edge_noise_px": 0.0, "shapes": [], "relations": [], "edges_explained": 1.0, "missed": [], "dropped": 0}
    src = np.asarray(img)
    src = src[..., :3].astype(np.float64) if src.ndim == 3 else src.astype(np.float64)
    k = np.exp(-0.5 * (np.arange(-4, 5) / 1.5) ** 2)
    lo, hi = np.percentile(_conv1(_conv1(a, k / k.sum(), 0), k / k.sum(), 1), [0.5, 99.5])   # 雑音で幅が広がらないように
    rng = float(hi - lo)
    top = float(np.max(np.abs(a)))
    if _is_flat(rng, top):
        lo, hi = float(a.min()), float(a.max())
        rng = hi - lo
    ctx_digits = _level_digits(rng)
    ring = np.concatenate([src[0], src[-1], src[1:-1, 0], src[1:-1, -1]])
    bg = np.median(ring, axis=0).tolist()                             # 画像の縁の明るさの中央値
    out["background"] = [_f(v, ctx_digits) for v in bg] if isinstance(bg, list) else _f(bg, ctx_digits)
    if _is_flat(rng, top):
        return shapes_relations(out, tol)                             # 一様な画像: 形は無い
    a = (a - lo) / rng
    noise = _noise_sd(a)
    if sigma is None:
        sg = min(3.0, 1.2 * max(1.0, noise / 0.25))
        out["sigma_px"] = _f(sg)
    g_noise = noise / (math.sqrt(8.0 * math.pi) * sg * sg)
    root = math.sqrt(2.0 * math.pi)
    ex, ey, ux, uy, g, blur, shape, yx = _edge_points(a, sg, max(4.0 * g_noise, 0.25 * mc / (root * sg)))
    chains = []
    # 端の幅(ぼけ)が画像の短辺の 1/8 を超える鎖は、形の縁ではなく明るさの傾き(SHAPE-02: 傾きの画像で幅が
    # 3 万 px と出て、区間の番号が点の数を超えた)。Wider than 1/8 of the short side: a brightness gradient, not an edge.
    blur_max = max(8.0, min(a.shape[:2]) / 8.0)
    soft = []                       # R121_SHAPE-05: ぼけの上限で外した鎖も、説明できなかった端として数える
    if len(ex):
        nxt, prv = _link(ex, ey, ux, uy, shape, yx)
        for idx, closed in _chains(nxt, prv):
            if len(idx) >= 8:
                b = float(np.median(blur[idx]))
                c = float(np.median(g[idx])) * root * b               # 端の明暗の差 = 勾配の山 × √(2π) × ぼけ
                if not b <= blur_max:
                    if c >= mc and closed:            # 閉じた鎖は物の輪郭(開いた鎖は明るさの傾き)
                        soft.append(idx)
                    continue
                if c >= mc:
                    chains.append((idx, closed, b, c))
    XY = np.column_stack([ex, ey])
    if not chains:
        if soft:
            out["edges_explained"] = 0.0
            out["missed"] = [[_f(v, 1) for v in (*XY[i].min(0), *XY[i].max(0))]
                             for i in sorted(soft, key=lambda i: -len(i))[:20]]
        return shapes_relations(out, tol)
    chains.sort(key=lambda t: -len(t[0]))
    used = chains[:_MAX_CHAINS]                                        # 模様の多い画像: 長い順に絞る
    size = np.array([len(i) for i, _, _, _ in chains])
    b = float(np.median(np.repeat([v for _, _, v, _ in chains], size)))
    c = float(np.median(np.repeat([v for _, _, _, v in chains], size)))
    s_noise = _EDGE_SD * noise / c * (b / sg) ** 3
    ctx = _Ctx(shape, tol, b, s_noise, small, sg)
    ctx.base = (tol, s_noise, small, sg)
    ctx.digits = ctx_digits
    # R127 IMAGEOPS-03/-04: the blur of each edge point, so that two edges are judged by their own blur, not by the
    #   median of the whole image (a soft neighbour merged a sharp washer into one centre circle)
    ctx.blurmap = np.full(shape, np.nan)
    ctx.blurmap[yx] = blur
    out["edge_noise_px"] = _f(s_noise)
    todo = sorted(_close_runs(_join([(XY[i], cl) for i, cl, _, _ in used], ctx), ctx), key=lambda t: -_shape_size(t[0]))
    shapes = []
    while todo and len(shapes) < 1.5 * cap + 20:                           # 大きい順に、上限に少し余るまで / largest first
        s = _shapes_of(*todo.pop(0), ctx, upp, src)
        if s is not None:
            shapes.append(s)
    shapes = _absorb_inner_edges(_merge_strokes(shapes, ctx, upp, src), ctx)
    shapes.sort(key=lambda s: -_half_extent(s))
    out["dropped"] = max(0, len(shapes) - cap) + sum(_shape_size(P) >= small for P, _, _ in todo)
    out["shapes"] = _along_outlines(_name(shapes[:cap]), ctx)
    every = _explained(XY, out["shapes"], shape)
    idxs = [i for i, _, _, _ in chains] + soft
    hit = [every[i] for i in idxs]
    out["edges_explained"] = _f(np.mean(np.concatenate(hit)))
    miss = sorted([XY[i] for i, h in zip(idxs, hit) if np.mean(h) < 0.5], key=lambda P: -len(P))
    out["missed"] = [[_f(v, 1) for v in (*P.min(0), *P.max(0))] for P in miss[:20]]
    return shapes_relations(out, tol)


def _own_ctx(P, ctx):
    """R086 SHAPE-OWN-BLUR: the values of *ctx* for the chain *P* with its own edge blur. The image's median blur
    sets the fits' tolerance (the edge noise grows with the cube of the blur), the corner and narrow-bar limits and
    the curvature correction, so a sharp bar beside a blurred disc was fitted as if it were blurred (an ellipse
    instead of a slot). The image's values are kept where the chain's blur is within 10 % of them."""
    base = getattr(ctx, "base", None)
    if base is None or getattr(ctx, "blurmap", None) is None:
        return ctx
    own = _points_blur(P, ctx)
    if abs(own - ctx.blur) <= 0.1 * ctx.blur:
        return ctx
    tol, s_noise, small, sg = base
    out = _Ctx(ctx.shape, tol, own, s_noise * (own / ctx.blur) ** 3, small, sg)
    out.blurmap, out.base, out.digits = ctx.blurmap, base, getattr(ctx, "digits", 4)
    return out


def _shapes_of(P, closed, gap, ctx, upp, img):
    H, W = ctx.shape
    d = np.hypot(*np.diff(P, axis=0).T)
    P = P[np.append(True, d > 0.25)]                                  # ほぼ同じ場所の点を落とす
    if len(P) < 8:
        return None
    ctx = _own_ctx(P, ctx)
    if closed:
        if _shape_size(P) < ctx.min_size:
            return None
        A = _centroid(P)[1]
        return _thin_line(_record(dict(_shape_closed(P, gap, ctx), P=P), ctx, upp,
                                  _levels_of(P, img, ctx, 1.0 if A > 0 else -1.0)), ctx, upp, img, P)
    st = _arclen(P, False)
    if float(np.sum(st)) < 2.0 * ctx.min_size:
        return None
    ends = np.array([P[0], P[-1]])
    border = bool(np.min([ends, [W - 1, H - 1] - ends]) < 4.0 + 2 * ctx.blur)
    d_end = float(np.hypot(*(ends[1] - ends[0])))
    if d_end < 0.25 * float(np.sum(st)) and _shape_size(P) >= ctx.min_size:
        # 端どうしが近い鎖: 単純な閉じた形に乗るなら、切れ目のある形とみなす / nearly closed: try the simple shapes
        sh = _shape_closed(P, gap + d_end, ctx, simple=("circle", "ellipse") if border else True)
        if sh is None and not border and d_end <= 3.0 * max(ctx.blur, ctx.sigma) + 2.0:
            # R086 SHAPE-TIP: the edge of a sharp corner can fall short of the tip, which leaves the outline of a
            #   filled triangle open by a pixel or two there. An end gap that short closes it as any outline.
            sh = _shape_closed(P, gap + d_end, ctx)
        if sh is not None:
            return _thin_line(_record(dict(sh, P=P, border=border), ctx, upp,
                                      _levels_of(P, img, ctx, 1.0 if _centroid(P)[1] > 0 else -1.0)), ctx, upp, img, P)
    P, iv = _segments(P, ctx, False)
    keep, so = _outline(P, [_primitive(P, i, j, ctx) for i, j in iv], ctx, False)
    sh = {"type": so[0]["type"] if len(so) == 1 and so[0]["type"] != "polyline" else "path", "segments": so,
          "r": np.concatenate([k["r"] for k in keep]), "w": np.concatenate([k["w"] for k in keep]),
          "seen": float(np.sum(st[st < 3.0])), "per": float(np.sum(st)), "gap": gap, "border": border, "P": P}
    if sh["type"] != "path":
        sh.update(q=keep[0]["q"], C=keep[0]["C"])
    return _record(sh, ctx, upp, _levels_of(P, img, ctx, 0.0))


#: 両側の端を別々に測れる線・輪の幅の下限 [px]。端の間隔がこれ以上で、ぼけに比べても広ければ(_stroke_kind)、細い輪・
#: 穴の中のピン・溝の中のキーとして両側の端を別の形で返す(SHAPE-01: 肉厚 4 px の座金が線画の円 1 つになり、high だった)。
_SEPARABLE_PX = 3.5


#: 端の間隔と端のぼけの比(R121_SHAPE-01)。ぼけが線の幅より大きい線では、両側の端の間隔がぼけで決まり(線の幅に
#: よらず、ぼけの約 2.8〜3.1 倍)、ぼけた 1〜3 px の線と肉厚 4 px の輪を端の間隔だけでは見分けられない。比が
#: _UNRESOLVED_RATIO 未満の 2 本の端は線の中心の 1 つの形にし、_RESOLVED_RATIO 未満は両側を返すが low にする。
#: The ratio of edge spacing to edge blur: below the first, the spacing is set by the blur, not by the stroke.
_UNRESOLVED_RATIO = 3.15
_RESOLVED_RATIO = 3.4


def _local_blur(rec, ctx):
    """The median blur of the edge points on and next to the outline of *rec* (the image's median where too few are
    found)."""
    if getattr(ctx, "blurmap", None) is None:
        return ctx.blur
    return _points_blur(_boundary(rec, 1.0), ctx)


def _points_blur(B, ctx):
    """The median blur of the edge points at and next to the points *B* (x, y) (the image's median where too few
    are found)."""
    bm = getattr(ctx, "blurmap", None)
    if bm is None:
        return ctx.blur
    import native_kernels
    done = native_kernels.try_lists("map_median", [bm, B], (*bm.shape, ctx.blur), 1) if np.ndim(B) == 2 and np.shape(B)[1] == 2 else None
    if done is not None:
        return float(done[0])
    B = np.rint(np.asarray(B, float)).astype(int)
    H, W = bm.shape
    vals = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            x, y = B[:, 0] + dx, B[:, 1] + dy
            m = (x >= 0) & (y >= 0) & (x < W) & (y < H)
            vals.append(bm[y[m], x[m]])
    v = np.concatenate(vals)
    v = v[np.isfinite(v)]
    return float(np.median(v)) if v.size >= 8 else ctx.blur


def _stroke_kind(d, ctx, blur=None):
    """両側の端の間隔 *d* [px] の 2 本の端を、``"merge"``(線の中心の 1 つ)・``"ambiguous"``(両側、low)・``"separate"``
    のどれで返すか。*blur* はその 2 本の端のぼけ(省けば画像の中央値)。"""
    if d < _SEPARABLE_PX:
        return "merge"
    r = d / max(ctx.blur if blur is None else blur, 1e-9)
    if r < _UNRESOLVED_RATIO:
        return "merge"
    return "ambiguous" if r < _RESOLVED_RATIO else "separate"


def _stroke_max(ctx, blur=None):
    """両側の端のぼけが重なって、どちらの端も外へずれる線の幅の上限 [px](端のぼけ・端を探す σ の大きい方の 3 倍 + 0.5)。
    *blur* はその端のぼけ(画像の中央値より大きい時だけ使う。R127 IMAGEOPS-04: ぼけた細い円が、くっきりした隣の形の
    ぼけで測られて 2 つの円になった)。"""
    return 3.0 * max(ctx.blur, ctx.sigma, 0.0 if blur is None else blur) + 0.5


_FAMILY = {"circle": "circle", "ellipse": "ellipse", "rectangle": "box", "rounded_rectangle": "box", "slot": "box",
           "polygon": "polygon", "profile": "profile"}


def _corner_short(ctx):
    """Sides shorter than this [px] at a thin outline's corner are taken as the corner itself."""
    return 2.0 * max(ctx.blur, ctx.sigma) + 2.0


def _sharp_corners(V, short):
    """*V* with every side shorter than *short* px replaced by the corner its two neighbours make (the corners of a
    thin outline come out cut off or doubled, by a 1 or 2 px side)."""
    V = [np.asarray(p, float) for p in V]
    changed = True
    while changed and len(V) > 3:
        changed = False
        n = len(V)
        L = [math.hypot(*(V[(i + 1) % n] - V[i])) for i in range(n)]
        i = int(np.argmin(L))
        if L[i] >= short:
            break
        p0, p1 = V[(i - 1) % n], V[i]                    # the side before
        q0, q1 = V[(i + 1) % n], V[(i + 2) % n]          # the side after
        u, v = p1 - p0, q1 - q0
        den = u[0] * v[1] - u[1] * v[0]
        if abs(den) <= math.sin(math.radians(20.0)) * math.hypot(*u) * math.hypot(*v):
            c = 0.5 * (V[i] + V[(i + 1) % n])            # a step in a straight side: the middle of the short side
        else:
            t = ((q0[0] - p0[0]) * v[1] - (q0[1] - p0[1]) * v[0]) / den
            c = p0 + t * u
        V[i] = c
        del V[(i + 1) % n]
        changed = True
    k = 0
    while k < len(V) and len(V) > 3:                     # a corner that turns by less than 8 degrees is no corner
        n = len(V)
        u, v = V[k] - V[(k - 1) % n], V[(k + 1) % n] - V[k]
        if abs(math.atan2(u[0] * v[1] - u[1] * v[0], u @ v)) < math.radians(8.0):
            del V[k]
        else:
            k += 1
    return np.array(V)


def _polygon_offset(a, b, short=4.0):
    """For two polygon rows: the inner one's vertices in the outer one's order and the distance of each inner side
    from the outer side it parallels, once sides shorter than *short* px are made into corners (None when the numbers
    of sides differ or a side is not parallel within 2 degrees). R127 IMAGEOPS-02 / IMAGEOPS-MISSED-1: the outline of
    a triangle, hexagon, L or any polygon drawn with a thin line gave its two edges as two polygons at high."""
    Va = _sharp_corners(a["vertices"], short)
    Vb = _sharp_corners(b["vertices"], short)
    n = len(Va)
    if n < 3 or len(Vb) != n:
        return None
    best = None
    for W in (Vb, Vb[::-1]):
        for k in range(n):
            R = np.roll(W, -k, axis=0)
            cost = float(np.sum(np.hypot(*(Va - R).T)))
            if best is None or cost < best[0]:
                best = (cost, R)
    Vb = best[1]
    d = []
    for i in range(n):
        ea, eb = Va[(i + 1) % n] - Va[i], Vb[(i + 1) % n] - Vb[i]
        la, lb = math.hypot(*ea), math.hypot(*eb)
        if la <= 0.0 or lb <= 0.0:
            return None
        if abs(_ang_diff(math.degrees(math.atan2(ea[1], ea[0])), math.degrees(math.atan2(eb[1], eb[0])))) > 2.0:
            return None
        mid = 0.5 * (Vb[i] + Vb[(i + 1) % n]) - Va[i]
        d.append(abs(float(ea[0] * mid[1] - ea[1] * mid[0])) / la)
    return Va, Vb, d


def _corner_of(s):
    return {"rounded_rectangle": s.get("corner_r", 0.0), "slot": s["l2"]}.get(s["type"], 0.0)


def _dist_to_polyline(Q, B):
    """The distance of each point of *Q* to the closed polyline *B* (its last point repeats the first)."""
    import native_kernels
    done = native_kernels.try_lists("polyline_distance", [Q, B], (), len(Q), bits=False)
    if done is not None:
        return done
    A, D = B[:-1], B[1:] - B[:-1]
    L2 = np.maximum(np.sum(D * D, 1), 1e-18)
    out = np.empty(len(Q))
    for k in range(0, len(Q), 256):
        q = Q[k:k + 256, None, :]
        t = np.clip(np.sum((q - A) * D, 2) / L2, 0.0, 1.0)
        out[k:k + 256] = np.min(np.hypot(*(q - A - t[..., None] * D).transpose(2, 0, 1)), 1)
    return out


def _profile_offset(a, b, ctx, blur=None):
    """R084 SHAPE-PROFILE: the edge spacing [px] when the outline *b* runs inside *a* at one distance all round
    (the two edges of a thin outline drawn in a line: a D, a star), else None. Polygons and profiles pair with
    each other, since the two edges of one stroke can come out as one of each."""
    Ba, Bb = _boundary(a, 0.5), _boundary(b, 0.5)
    if len(Ba) < 4 or len(Bb) < 4 or not all(_inside(Ba, float(x), float(y)) for x, y in Bb[::7]):
        return None
    din = _dist_to_polyline(Bb, Ba)
    d = float(np.median(din))
    lo, hi = np.quantile(din, [0.05, 0.95])
    if d <= 0 or hi - lo > max(ctx.tol, 0.5) or d > _stroke_max(ctx, blur):
        return None
    # the outer edge must follow the inner one too (corners of the outer edge stand off by more than d)
    dout = _dist_to_polyline(Ba, Bb)
    if float(np.mean(dout <= d + max(2.0 * ctx.tol, 1.0))) < 0.8:
        return None
    return d


def _loose_outline_pair(a, cands, ctx, blur_a, lb):
    """The index of a polygon or profile that lies inside the polygon or profile *a* and nowhere farther from it than
    a stroke's width, when the two did not pair as one stroke (None if there is none)."""
    outlines = ("polygon", "profile")
    if _FAMILY.get(a["type"]) not in outlines or a.get("inside") is None:
        return None
    Ba = None
    for j, b in cands:
        if _FAMILY.get(b["type"]) not in outlines or b.get("inside") in (None, a.get("inside")):
            continue
        if not 0.5 * _half_extent(a) <= _half_extent(b) < _half_extent(a):
            continue
        Ba = _boundary(a, 0.5) if Ba is None else Ba
        Bb = _boundary(b, 0.5)
        if not all(_inside(Ba, float(x), float(y)) for x, y in Bb[::7]):
            continue
        smax = _stroke_max(ctx, 0.5 * (blur_a + lb[j])) + max(2.0 * ctx.tol, 1.0)
        # the inner edge hugs the outer one everywhere; the outer one may stand off at sharp tips, where the inner
        #   edge of a thin blurred stroke falls short
        if float(np.max(_dist_to_polyline(Bb, Ba))) <= smax and \
                float(np.mean(_dist_to_polyline(Ba, Bb) <= smax)) >= 0.4:
            return j
    return None


def _offset_outline(rec, h):
    """The segments of the closed outline *rec* moved inwards by *h* px: lines along their inward normal, arcs to the
    radius h nearer the inside, polylines point by point; the joints where the moved neighbours meet."""
    segs = _shape_segments(rec)
    B = _boundary(rec, 0.5)
    moved = []
    for g in segs:
        P = np.array(_seg_path(g, 1.0), float)
        m = P[len(P) // 2] if len(P) > 2 else 0.5 * (P[0] + P[-1])
        if g["type"] == "line":
            t = np.subtract(g["p1"], g["p0"], dtype=float)
            t /= max(float(np.hypot(*t)), 1e-12)
            n = np.array([-t[1], t[0]])
            if not _inside(B, *(m + 0.25 * n)):
                n = -n
            o = m + h * n
            moved.append({"g": g, "kind": "line", "q": np.array([o[0], o[1], math.atan2(t[1], t[0])]),
                          "e0": np.asarray(g["p0"], float) + h * n, "e1": np.asarray(g["p1"], float) + h * n})
        elif g["type"] == "arc":
            c = np.array([g["cx"], g["cy"]], float)
            e = (m - c) / max(float(np.hypot(*(m - c))), 1e-12)
            r = g["r"] - h if _inside(B, *(m - 0.25 * e)) else g["r"] + h
            e0 = c + r * (np.asarray(g["p0"], float) - c) / max(float(np.hypot(*(np.asarray(g["p0"]) - c))), 1e-12)
            e1 = c + r * (np.asarray(g["p1"], float) - c) / max(float(np.hypot(*(np.asarray(g["p1"]) - c))), 1e-12)
            moved.append({"g": g, "kind": "arc", "q": np.array([c[0], c[1], r]), "e0": e0, "e1": e1})
        else:
            T = np.gradient(P, axis=0)
            N = np.column_stack([-T[:, 1], T[:, 0]]) / np.maximum(np.hypot(T[:, 0], T[:, 1]), 1e-12)[:, None]
            flip = np.array([not _inside(B, *(p + 0.25 * nn)) for p, nn in zip(P, N)])
            N[flip] *= -1.0
            Q = P + h * N
            moved.append({"g": g, "kind": "polyline", "Q": Q, "e0": Q[0], "e1": Q[-1]})
    n = len(moved)
    ends = [[m["e0"], m["e1"]] for m in moved]
    for k in range(n):
        prev, cur = moved[k - 1], moved[k]
        near = 0.5 * (prev["e1"] + cur["e0"])
        p = near
        if prev["kind"] != "polyline" and cur["kind"] != "polyline":
            for x, _ in sorted(_crossings(prev, cur), key=lambda t: float(np.hypot(*(t[0] - near)))):
                if float(np.hypot(*(x - near))) <= 3.0 * h + 1.0:
                    p = x
                break
        ends[k - 1][1], ends[k][0] = p, p
    out = []
    for m, (p0, p1) in zip(moved, ends):
        g = m["g"]
        if m["kind"] == "line":
            out.append(_line_seg(p0, p1))
        elif m["kind"] == "arc":
            cx, cy, r = (float(v) for v in m["q"])
            out.append({"type": "arc", "p0": [float(p0[0]), float(p0[1])], "p1": [float(p1[0]), float(p1[1])],
                        "cx": cx, "cy": cy, "r": r,
                        "start_deg": math.degrees(math.atan2(p0[1] - cy, p0[0] - cx)) % 360.0,
                        "end_deg": math.degrees(math.atan2(p1[1] - cy, p1[0] - cx)) % 360.0,
                        "clockwise": bool(g.get("clockwise", True))})
        else:
            Q = np.vstack([[p0], m["Q"][1:-1], [p1]])
            pts = [[float(x), float(y)] for x, y in Q]
            out.append({"type": "polyline", "p0": pts[0], "p1": pts[-1], "points": pts})
    return out


def _stroke_pair(a, b, ctx, blur=None):
    """線で描いた形の外側の端 ``a`` と内側の端 ``b`` なら、両側の端の間隔 [px](違えば None)。*blur* は 2 本の端のぼけ。"""
    fa, fb = _FAMILY.get(a["type"]), _FAMILY.get(b["type"])
    outlines = ("polygon", "profile")
    if fa is None or fb is None or a.get("inside") is None or a.get("inside") == b.get("inside"):
        return None
    if fa != fb and not (fa in outlines and fb in outlines):
        return None
    if "profile" in (fa, fb):
        return _profile_offset(a, b, ctx, blur)
    if fa == "polygon":
        got = _polygon_offset(a, b, _corner_short(ctx))
        if got is None:
            # R084 SHAPE-PROFILE: sides that do not pair one to one (a sharp star's tips) may still run at one distance
            return _profile_offset(a, b, ctx, blur)
        d = got[2]
        if min(d) <= 0 or max(d) - min(d) > max(ctx.tol, 0.5) or float(np.mean(d)) > _stroke_max(ctx, blur):
            return None
        return float(np.mean(d))
    if math.hypot(a["cx"] - b["cx"], a["cy"] - b["cy"]) > ctx.tol + 0.5:
        return None
    if fa == "circle":
        d = [a["r"] - b["r"]]
    else:
        turn = abs(_ang_diff(a["angle_deg"], b["angle_deg"]))
        if turn <= 2.0:
            d = [a["ra"] - b["ra"], a["rb"] - b["rb"]] if fa == "ellipse" else [a["l1"] - b["l1"], a["l2"] - b["l2"]]
        elif fa == "box" and abs(turn - 90.0) <= 2.0:
            # R127 IMAGEOPS-01: the two fits of a square can be 90 degrees apart (the same box, its sides named the
            #   other way round); a box that is not square gives sides that differ and is not paired
            d = [a["l1"] - b["l2"], a["l2"] - b["l1"]]
        else:
            return None
    if min(d) <= 0 or max(d) - min(d) > max(ctx.tol, 0.5) or float(np.mean(d)) > _stroke_max(ctx, blur):
        return None
    return float(np.mean(d))


def _merge_strokes(shapes, ctx, upp, img):
    """線で描いた形(外側と内側の 2 本の端)を、線の中心の 1 つの形にする。

    細い線では両側の端のぼけが重なり、どちらの端も外へずれる(1 px の線の 200 × 120 の長方形で、外側 201.97、
    内側 196.02)。ずれは両側で同じ大きさなので、中心の線は 2 つの端の平均で求まる(199.00)。角の丸みも、
    内側の角が尖っていれば外側の丸みから線の半分の幅を引く(ぼけが作った丸みを角と読まない)。
    """
    used, out = set(), []
    order = sorted(range(len(shapes)), key=lambda i: -_half_extent(shapes[i]))
    lb = [_local_blur(s, ctx) for s in shapes]       # R127 IMAGEOPS-03/-04: each outline's own edge blur
    for i in order:
        if i in used:
            continue
        a = shapes[i]
        best = None
        for j in order:
            if j == i or j in used:
                continue
            d = _stroke_pair(a, shapes[j], ctx, 0.5 * (lb[i] + lb[j]))
            if d is not None and _half_extent(shapes[j]) < _half_extent(a) and (best is None or d < best[1]):
                best = (j, d)
        if best is None:
            j = _loose_outline_pair(a, [(j, shapes[j]) for j in order if j != i and j not in used], ctx, lb[i], lb)
            if j is None:
                out.append(a)
                continue
            # R084 SHAPE-PROFILE: an outline inside another within a stroke's width, but not at one distance all
            #   round (a sharp star whose outer edge was fitted with arcs): one stroke or two edges cannot be told,
            #   so both rows are kept, marked low, as for an ambiguous pair
            used.update((i, j))
            for t in (a, shapes[j]):
                out.append(dict(t, reasons=sorted(set(t["reasons"]) | {"thin_line_or_thin_ring"}), certainty="low"))
            continue
        j, d = best
        kind = _stroke_kind(d, ctx, 0.5 * (lb[i] + lb[j]))
        if kind == "separate":
            out.append(a)
            continue
        used.update((i, j))
        if kind == "ambiguous":
            # R121_SHAPE-01: 両側の端を返すが、ぼけた細い線かもしれない(どちらの端も、ぼけで外へ 1〜2 px ずれうる)
            for t in (a, shapes[j]):
                out.append(dict(t, reasons=sorted(set(t["reasons"]) | {"thin_line_or_thin_ring"}), certainty="low"))
            continue
        out.append(_stroke_record(a, shapes[j], d, ctx, upp, img))
    return out


def _absorb_inner_edges(shapes, ctx):
    """R086 SHAPE-STAR: open pieces that run inside a polygon or profile, nowhere farther from it than a stroke's
    width, are the inner edge of the same thin stroke broken at sharp tips (a star drawn in a line). They are dropped,
    and the outline that holds them is marked low (``thin_line_or_thin_ring``): the outer edge of a thin stroke is
    not its centre line."""
    outlines = [i for i, s in enumerate(shapes) if s["type"] in ("polygon", "profile")]
    if not outlines:
        return shapes
    bounds = {i: _boundary(shapes[i], 0.5) for i in outlines}
    drop, mark = set(), set()
    for j, s in enumerate(shapes):
        if s.get("closed") or s["type"] not in ("path", "line", "arc") or "touches_image_border" in s["reasons"]:
            continue
        Q = _boundary(s, 0.5)
        if len(Q) < 2:
            continue
        for i in outlines:
            B = bounds[i]
            if not all(_inside(B, float(x), float(y)) for x, y in Q[::3]):
                continue
            smax = _stroke_max(ctx, _local_blur(shapes[i], ctx)) + max(2.0 * ctx.tol, 1.0)
            if float(np.max(_dist_to_polyline(Q, B))) <= smax:
                drop.add(j)
                mark.add(i)
                break
    out = []
    for k, s in enumerate(shapes):
        if k in drop:
            continue
        if k in mark:
            s = dict(s, reasons=sorted(set(s["reasons"]) | {"thin_line_or_thin_ring"}), certainty="low")
        out.append(s)
    return out


def _ink(rec, ctx, img, fallback):
    """線の明るさを、線の中心の上で測る(細い線は、端から離して測る fill に届かない)。"""
    B = _boundary(rec, 1.0)
    L = np.append(0.0, np.cumsum(np.hypot(*np.diff(B, axis=0).T)))
    s = np.linspace(0.0, L[-1], int(L[-1]) + 2)                       # 1 px ごとに(直線の行は両端の 2 点だけ)
    B = np.rint(np.column_stack([np.interp(s, L, B[:, 0]), np.interp(s, L, B[:, 1])])).astype(int)
    H, W = ctx.shape
    m = (B[:, 0] >= 0) & (B[:, 1] >= 0) & (B[:, 0] < W) & (B[:, 1] < H)
    ink = np.median(img[B[m, 1], B[m, 0]], axis=0) if np.any(m) else np.asarray(fallback)
    return [float(c) for c in ink] if np.ndim(ink) else float(ink)


def _fit_beyond_points(s, along, length):
    """当てはめた閉じた形が、自分の端の点の長さの 2 倍を超えて伸びるか(R121_SHAPE-03 と見落としの P1: ぼけた
    細い線が、長さ数百万 px の楕円になった)。そういう形は描けないので、線として返す。"""
    if s["type"] == "ellipse":
        return 2.0 * max(s["ra"], s["rb"]) > 2.0 * length + 4.0
    if s["type"] in ("slot", "rectangle", "rounded_rectangle"):
        return 2.0 * max(s["l1"], s["l2"]) > 2.0 * length + 4.0
    if s["type"] == "circle":
        return 2.0 * s["r"] > 2.0 * length + 4.0
    return False


def _thin_line(s, ctx, upp, img, P):
    """1 本の線で描いた直線(細長い閉じた端の輪)なら ``line`` の行にする。違えばそのまま返す。

    細い線は 1 つの閉じた輪(上と下の端)として見つかり、楕円・多角形・長穴として当てはめると、長さが
    何倍にもなったり(3 px の線が長さ 2276 の楕円)、型の無い多角形になったりする。輪の点の主軸の向きの幅が
    両側の端のぼけの重なる幅以下で、長さが幅の 3 倍以上なら、中心の線の両端を返す。
    """
    if s is None or not s.get("closed"):
        return s
    B = np.asarray(P, float)                                   # 当てはめた形でなく、端の点そのもので測る
    c = B.mean(0)
    w, v = np.linalg.eigh(np.cov((B - c).T))
    u = v[:, 1]
    along, across = (B - c) @ u, (B - c) @ v[:, 0]
    length, thick = float(np.ptp(along)), float(np.ptp(across))
    # R084 SHAPE-BAR: judge the outline by the blur of its own edge points. With the image's median, a sharp
    #   6 px bar beside a blurred disc took the disc's blur and became a line without a width.
    own = _points_blur(B, ctx)
    smax = 3.0 * max(own, ctx.sigma) + 0.5
    fit_too_long = thick <= smax and _fit_beyond_points(s, along, length)
    if not fit_too_long and (thick > smax or _stroke_kind(thick, ctx, own) == "separate"
                             or length < max(3.0 * thick, 2.0 * ctx.min_size)):
        if s["type"] in ("slot", "rectangle", "rounded_rectangle") and 2.0 * s["l2"] <= 4.0 * max(own, ctx.sigma) + 1.0:
            # 幅の狭い長穴・棒: 両側の端のぼけが端の丸みにかかり、長さが少し長く出る(4〜5 px の棒で 0.7 px)
            s = dict(s, reasons=sorted(set(s["reasons"]) | {"narrow_length_blurred"}), certainty="low")
        return s
    mid = c + u * 0.5 * (along.max() + along.min()) + v[:, 0] * 0.5 * (across.max() + across.min())
    p0, p1 = mid - 0.5 * length * u, mid + 0.5 * length * u
    if (p1[0], p1[1]) < (p0[0], p0[1]):
        p0, p1 = p1, p0
    rec = {"id": "", "type": "line", "closed": False, "cx": float(mid[0]), "cy": float(mid[1]),
           "p0": p0.tolist(), "p1": p1.tolist(), "angle_deg": _fold(math.degrees(math.atan2(u[1], u[0]))),
           "size": {"length": _fu(length * upp, upp)}, "size_sd": {"length": None}}
    # ずれ: 端の点から、線の中心から線の幅の半分だけ離れた 2 本の線まで
    dev = np.abs(np.abs(across - 0.5 * (across.max() + across.min())) - 0.5 * thick)
    rec["rms_px"], rec["max_dev_px"], rec["coverage"] = float(np.sqrt(np.mean(dev ** 2))), float(dev.max()), 1.0
    rec["line_drawing"] = True
    rec["line_edges_px"] = thick
    rec["stroke"] = _ink(rec, ctx, img, s.get("fill"))
    # 長さは線の端から端(ぼけで両端が少しずつ外へ出る。4 px の線で計 0.7 px)
    rec["reasons"] = sorted((set(s.get("reasons", [])) & {"gap_bridged", "touches_image_border"})
                            | {"thin_line_ends_blurred"})
    rec["certainty"] = "low"
    return _tidy(rec, getattr(ctx, "digits", 4))


def _stroke_record(a, b, d, ctx, upp, img):
    fam = _FAMILY[a["type"]]
    rec = {k: v for k, v in a.items() if k not in ("segments", "corner_r", "within")}
    rec["cx"], rec["cy"] = 0.5 * (a["cx"] + b["cx"]), 0.5 * (a["cy"] + b["cy"])
    size, sd = {}, {}

    def put(name, value, sa, sb):
        size[name] = _fu(value * upp, upp)
        sd[name] = None if sa is None or sb is None else _fu(0.5 * math.hypot(sa, sb), upp)
    sa, sb = a["size_sd"], b["size_sd"]
    if fam == "circle":
        rec["r"] = 0.5 * (a["r"] + b["r"])
        put("diameter", 2 * rec["r"], sa.get("diameter"), sb.get("diameter"))
    elif "profile" in (fam, _FAMILY[b["type"]]) or (fam == "polygon"
                                                     and _polygon_offset(a, b, _corner_short(ctx)) is None):
        # R084 SHAPE-PROFILE: the centre line is the outer edge moved inwards by half the edge spacing
        segs = _offset_outline(a, 0.5 * d)
        for k in ("vertices", "n_sides", "regular", "segments"):
            rec.pop(k, None)
        if all(g["type"] == "line" for g in segs):
            V = np.array([g["p0"] for g in segs], float)
            L = np.hypot(*(np.roll(V, -1, 0) - V).T)
            R = np.hypot(*(V - V.mean(0)).T)
            rec.update(type="polygon", vertices=V.tolist(), n_sides=len(V),
                       regular=bool(np.ptp(L) <= 2 * ctx.tol and np.ptp(R) <= 2 * ctx.tol))
            X = np.vstack([V, V[:1]])
        else:
            rec.update(type="profile", segments=segs)
            X = _boundary(rec, 0.5)
        x, y = X[:, 0], X[:, 1]
        cr = x[:-1] * y[1:] - x[1:] * y[:-1]
        A = 0.5 * float(cr.sum())
        if A != 0.0:
            rec["cx"] = float(np.sum((x[:-1] + x[1:]) * cr) / (6.0 * A))
            rec["cy"] = float(np.sum((y[:-1] + y[1:]) * cr) / (6.0 * A))
        size["area"], sd["area"] = _fu(abs(A) * upp * upp, upp, 2), None
        put("extent_x", float(np.ptp(x)), sa.get("extent_x"), sb.get("extent_x"))
        put("extent_y", float(np.ptp(y)), sa.get("extent_y"), sb.get("extent_y"))
    elif fam == "polygon":
        # the centre line of a mitred stroke has its corners half way between the outer and the inner corners
        Va_, Vb_, _ = _polygon_offset(a, b, _corner_short(ctx))
        V = 0.5 * (Va_ + Vb_)
        x, y = V[:, 0], V[:, 1]
        cr = x * np.roll(y, -1) - np.roll(x, -1) * y
        A = 0.5 * float(cr.sum())
        if A != 0.0:
            rec["cx"] = float(np.sum((x + np.roll(x, -1)) * cr) / (6.0 * A))
            rec["cy"] = float(np.sum((y + np.roll(y, -1)) * cr) / (6.0 * A))
        rec["vertices"] = V.tolist()
        L = np.hypot(*(np.roll(V, -1, 0) - V).T)
        R = np.hypot(*(V - V.mean(0)).T)
        m = len(V)
        rec["n_sides"] = m
        rec["regular"] = bool(np.ptp(L) <= 2 * ctx.tol and np.ptp(R) <= 2 * ctx.tol)
        size["area"], sd["area"] = _fu(abs(A) * upp * upp, upp, 2), None
        put("extent_x", float(np.ptp(x)), sa.get("extent_x"), sb.get("extent_x"))
        put("extent_y", float(np.ptp(y)), sa.get("extent_y"), sb.get("extent_y"))
        if rec["regular"]:
            put("side", float(L.mean()), sa.get("side"), sb.get("side"))
            if m % 2 == 0:
                put("across_flats", 2 * float(R.mean()) * math.cos(math.pi / m), sa.get("across_flats"),
                    sb.get("across_flats"))
    elif fam == "ellipse":
        rec["ra"], rec["rb"] = 0.5 * (a["ra"] + b["ra"]), 0.5 * (a["rb"] + b["rb"])
        put("major", 2 * rec["ra"], sa.get("major"), sb.get("major"))
        put("minor", 2 * rec["rb"], sa.get("minor"), sb.get("minor"))
    else:
        rec["l1"], rec["l2"] = 0.5 * (a["l1"] + b["l1"]), 0.5 * (a["l2"] + b["l2"])
        ro, ri = _corner_of(a), _corner_of(b)
        rho = 0.5 * (ro + ri) if ri > 0 else max(0.0, ro - d)
        if rho >= rec["l2"] - max(ctx.tol, 0.5):
            rec["type"], rho = "slot", rec["l2"]
        elif rho >= 3.0 * max(ctx.blur, ctx.sigma):
            rec["type"] = "rounded_rectangle"
        else:
            rec["type"], rho = "rectangle", 0.0
        put("length", 2 * rec["l1"], sa.get("length"), sb.get("length"))
        put("width", 2 * rec["l2"], sa.get("width"), sb.get("width"))
        if rec["type"] == "slot":
            put("center_distance", 2 * (rec["l1"] - rec["l2"]), sa.get("length"), sb.get("length"))
        elif rec["type"] == "rounded_rectangle":
            rec["corner_r"] = rho
            put("corner_radius", rho, sa.get("corner_radius"), sb.get("corner_radius"))
        rec["segments"] = _shape_segments(rec)
    rec["size"], rec["size_sd"] = size, sd
    rec["rms_px"] = max(a["rms_px"], b["rms_px"])
    rec["max_dev_px"] = max(a.get("max_dev_px", 0.0), b.get("max_dev_px", 0.0))
    rec["coverage"] = min(a["coverage"], b["coverage"])
    rec["line_drawing"] = True
    rec["line_edges_px"] = d          # 両側の端の間隔(細い線では、ぼけで実際の線の幅より広い)
    rec["stroke"] = _ink(rec, ctx, img, a.get("fill"))
    rec["inside"], rec["fill"], rec["around"] = b.get("inside"), b.get("fill"), a.get("around")
    # 端の間隔が _SEPARABLE_PX 未満では、線で描いた形か、本物の細い輪かを端から見分けられない
    rec["reasons"] = sorted(set(a["reasons"]) | set(b["reasons"]) | {"thin_line_or_thin_ring"})
    rec["certainty"] = "low"
    return _tidy(rec, getattr(ctx, "digits", 4))


def _shape_size(P):
    return float(max(np.ptp(P[:, 0]), np.ptp(P[:, 1])))


def _onto(s, p):
    if s["kind"] == "line":
        u = np.array([math.cos(s["q"][2]), math.sin(s["q"][2])])
        return s["q"][:2] + np.dot(p - s["q"][:2], u) * u
    d = p - s["q"][:2]
    return s["q"][:2] + d * (s["q"][2] / max(float(np.hypot(*d)), 1e-9))


def _levels_of(P, img, ctx, turn):
    """線の両側(端から離れた所)の明るさの中央値。元の画像の値のまま(色なら 3 つ組)。

    進む向きの右手(画面で)が明るい側になるように鎖を作ってある。``turn`` > 0 は時計回り = 右手が内側。
    """
    t = np.roll(P, -2, 0) - np.roll(P, 2, 0) if turn else np.gradient(P, axis=0)
    n = np.column_stack([-t[:, 1], t[:, 0]]) / np.maximum(np.hypot(t[:, 0], t[:, 1]), 1e-9)[:, None]
    H, W = ctx.shape
    k = max(2.0, 2.5 * ctx.blur)
    v = []
    for sg in (1.0, -1.0):                                             # 右手(明るい側)、左手
        R = np.rint(P + sg * k * n).astype(int)
        m = (R[:, 0] >= 0) & (R[:, 1] >= 0) & (R[:, 0] < W) & (R[:, 1] < H)
        v.append(np.median(img[R[m, 1], R[m, 0]], axis=0) if np.any(m) else np.zeros(img.shape[2:]))
    v = [[float(c) for c in x] if np.ndim(x) else float(x) for x in v]
    if turn == 0.0:
        return {"right": v[0], "left": v[1]}
    return {"inside": "bright" if turn > 0 else "dark", "fill": v[0] if turn > 0 else v[1],
            "around": v[1] if turn > 0 else v[0]}


def _explained(points, shapes, shape):
    """端の点のうち、表の線から約 1.5 画素以内にある物の印。"""
    H, W = shape
    m = np.zeros((H + 4, W + 4), bool)
    for s in shapes:
        B = _boundary(s, 1.0)
        L = np.append(0.0, np.cumsum(np.hypot(*np.diff(B, axis=0).T)))
        if L[-1] <= 0:
            continue
        t = np.linspace(0.0, L[-1], int(2 * L[-1]) + 2)
        x = np.clip(np.rint(np.interp(t, L, B[:, 0])).astype(int) + 2, 1, W + 2)
        y = np.clip(np.rint(np.interp(t, L, B[:, 1])).astype(int) + 2, 1, H + 2)
        k = 1 + int(math.ceil(0.5 * s.get("line_edges_px", 0.0)))     # 線で描いた形: 両側の端まで
        for dy in range(-k, k + 1):
            for dx in range(-k, k + 1):
                m[np.clip(y + dy, 0, H + 3), np.clip(x + dx, 0, W + 3)] = True
    q = np.rint(points).astype(int) + 2
    return m[np.clip(q[:, 1], 0, H + 3), np.clip(q[:, 0], 0, W + 3)]


def _name(shapes):
    """外側の形(within)を決め、上から下・左から右の順に id を付ける。"""
    closed = [s for s in shapes if s["type"] in CLOSED]
    poly = {id(s): _boundary(s) for s in closed}
    area = {id(s): abs(_centroid(poly[id(s)])[1]) for s in closed}
    parent = {}
    for s in shapes:
        B = _boundary(s, 4.0)
        B = B[:: max(1, len(B) // 8)]
        best = None
        for t in closed:
            if t is s or (id(s) in area and area[id(t)] <= area[id(s)]):
                continue
            if (best is None or area[id(t)] < area[id(best)]) and all(_inside(poly[id(t)], x, y) for x, y in B):
                best = t
        parent[id(s)] = best
    h = float(np.median([_half_extent(s) for s in shapes])) if shapes else 1.0
    order, row, y0 = [], [], None
    for s in sorted(shapes, key=lambda s: (s["cy"], s["cx"])):
        if y0 is not None and s["cy"] - y0 > max(h, 3.0):
            order += sorted(row, key=lambda s: s["cx"])
            row, y0 = [], None
        y0 = s["cy"] if y0 is None else y0
        row.append(s)
    order += sorted(row, key=lambda s: s["cx"])
    count = {}
    for s in order:
        p = PREFIX[s["type"]]
        count[p] = count.get(p, 0) + 1
        s["id"] = "%s%d" % (p, count[p])
    for s in order:
        q = parent[id(s)]
        s["within"] = None if q is None else q["id"]
    return order
