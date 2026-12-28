# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""posefit — 測った物から姿勢を出し、残差と共分散もつけて、座標の木(posetree)へそのまま渡す。

* :func:`frame_from_marks` — 形の分かる印の点と画像の点から、部品の姿勢(``solve_pnp`` + 共分散)
* :func:`frame_hand_eye` — カメラの取り付け位置(手先のカメラ・据え置きのカメラ)

どちらの共分散も、残差から測った雑音の大きさを、答えの式に通した物(1 次)。測り方に共通のずれ(校正の誤り・
板の寸法の誤り・腕のたわみ)は残差に出ないので、入っていない。
"""
from __future__ import annotations

import warnings
from itertools import combinations

import numpy as np

from lazy_scipy import lazy_attribute

from posetree import UNITS, _check_pose, _choice, _hat, _inverse, _name, _no_negative, _numbers, _rigid, _sample, frame_pose

least_squares = lazy_attribute("scipy.optimize", "least_squares")
Rotation = lazy_attribute("scipy.spatial.transform", "Rotation")
chi2 = lazy_attribute("scipy.stats", "chi2")

__all__ = ["frame_from_marks", "frame_hand_eye"]

#: 2 つの答えの、合い方の差(対数尤度の 2 倍)がこれより小さければ、どちらとも言えない。
#: 作った場面 4,300 回で、よく合う方が違う側だったのは、差 8〜12 で 1 %、12 以上で 0(512 回中)。
TELL_APART = 16.0
#: 決まり方の弱い向きの情報が、姿勢の雑音だけから生まれる情報の何倍要るか。10 倍で、偏りがおよそ 1 割。
OVER_NOISE = 10.0
#: 細長い 4・5 点の印で、線からの出っ張りが画像の上で雑音の何倍見えれば測れるとするか。作った場面 4,000 回で、64 倍以上なら
#: 違う姿勢(20 度以上)は 0、誤差が言った標準偏差の 4.5 倍を超えたのも 0。32〜64 倍では 1.5 %、8〜16 倍では 8 % が超えた。
SEEN_OFF_LINE = 64.0


def _exp(x):
    """誤差 6 個(位置, 回転ベクトル)を姿勢に足す: 位置はそのまま足し、回転は左から掛ける。"""
    return x[:3], Rotation.from_rotvec(x[3:]).as_matrix()


def _moved(T, x):
    d, R = _exp(x)
    return _rigid(R @ T[:3, :3], T[:3, 3] + d)


# --------------------------------------------------------------------------- #
# 印の点から
# --------------------------------------------------------------------------- #
def _picture_error(T, P, q, K):
    h = (P @ T[:3, :3].T + T[:3, 3]) @ K.T
    return h[:, :2] / h[:, 2:] - q


def _picture_jacobian(T, P, K):
    """画像の点を、位置の誤差と回転の誤差(カメラの軸、部品の原点のまわり)で微分。(2N, 6)"""
    X = P @ T[:3, :3].T
    h = (X + T[:3, 3]) @ K.T
    d_h = (K[None, :2] * h[:, 2, None, None] - h[:, :2, None] * K[None, 2:]) / h[:, 2, None, None] ** 2
    turn = np.zeros((P.shape[0], 3, 3))
    turn[:, 0, 1], turn[:, 0, 2], turn[:, 1, 2] = X[:, 2], -X[:, 1], X[:, 0]
    turn -= np.swapaxes(turn, 1, 2)
    return np.concatenate([d_h, d_h @ turn], axis=2).reshape(-1, 6)


def _descend(T, P, q, K, steps=60):
    """姿勢の組 ``T`` (m,4,4) を、それぞれ残差の一番低い所まで詰める(LM、解析の微分、いちどに計算)。(T, 残差の2乗和)"""
    T, lam = T.copy(), np.full(len(T), 1e-3)

    def look(T):
        X = np.einsum("mij,nj->mni", T[:, :3, :3], P)
        h = (X + T[:, None, :3, 3]) @ K.T
        e = h[..., :2] / h[..., 2:] - q
        cost = (e ** 2).sum(axis=(1, 2))
        return X, h, e, np.where(np.all(h[..., 2] > 0, axis=1) & np.isfinite(cost), cost, np.inf)

    X, h, e, cost = look(T)
    for _ in range(steps):
        d = (K[None, None, :2] * h[..., 2, None, None] - h[..., :2, None] * K[None, None, 2:]) / h[..., 2, None, None] ** 2
        turn = np.zeros(X.shape[:2] + (3, 3))
        turn[..., 0, 1], turn[..., 0, 2], turn[..., 1, 2] = X[..., 2], -X[..., 1], X[..., 0]
        turn -= np.swapaxes(turn, 2, 3)
        J = np.concatenate([d, d @ turn], axis=3).reshape(len(T), -1, 6)
        J = np.where(np.isfinite(J), J, 0.0)
        H = np.swapaxes(J, 1, 2) @ J
        grow = np.einsum("mii->mi", H)
        H = H + np.einsum("mi,ij->mij", lam[:, None] * grow + 1e-12 * grow.max(axis=1, keepdims=True) + 1e-300, np.eye(6))
        r = np.where(np.isfinite(e), e, 0.0).reshape(len(T), -1)
        x = -np.linalg.solve(H, np.einsum("mri,mr->mi", J, r)[..., None])[..., 0]
        N = T.copy()
        N[:, :3, :3] = Rotation.from_rotvec(x[:, 3:]).as_matrix() @ T[:, :3, :3]
        N[:, :3, 3] += x[:, :3]
        X1, h1, e1, c1 = look(N)
        ok = c1 < cost
        lam = np.where(ok, np.maximum(lam * 0.3, 1e-12), np.minimum(lam * 5.0, 1e8))
        T[ok], X[ok], h[ok], e[ok], cost[ok] = N[ok], X1[ok], h1[ok], e1[ok], c1[ok]
    return T, cost


def _valleys(first, P, q, K):
    """よく合う姿勢を全部(残差の低い順)。``[(姿勢, 残差の2乗和)]``

    平らな印は、視線について裏返した 2 つの向きにほぼ同じだけ合い、その間に浅い谷もある。1 つの答えから裏返すだけでは
    浅い谷を拾うので、印の面の向きを視線のまわりに散らして、全部を詰めてから比べる。
    """
    middle = P.mean(axis=0)
    m = np.linalg.svd(P - middle, full_matrices=False)[2][2]
    c = first[:3, :3] @ middle + first[:3, 3]
    sight = c / np.linalg.norm(c)
    normal = first[:3, :3] @ m
    if normal @ sight < 0:
        m, normal = -m, -normal
    side = np.cross(sight, np.eye(3)[np.argmin(np.abs(sight))])
    side /= np.linalg.norm(side)
    up = np.cross(sight, side)
    mirror = (np.eye(3) - 2 * np.outer(sight, sight)) @ first[:3, :3] @ (np.eye(3) - 2 * np.outer(m, m))
    turns = [first[:3, :3], mirror]
    for lean, count in ((0.0, 1), (0.3, 6), (0.8, 6), (1.2, 6)):
        for k in range(count):
            way = np.cos(lean) * sight + np.sin(lean) * (np.cos(2 * np.pi * k / count) * side
                                                         + np.sin(2 * np.pi * k / count) * up)
            v, w = np.cross(normal, way), 1.0 + float(normal @ way)
            if w > 1e-9:                                       # normal を way へ運ぶ一番小さい回転
                turns.append((np.eye(3) + _hat(v) + _hat(v) @ _hat(v) / w) @ first[:3, :3])
    T, cost = _descend(np.array([_rigid(R, c - R @ middle) for R in turns]), P, q, K)
    out = []
    for i in np.argsort(cost, kind="stable"):
        if np.isfinite(cost[i]) and all(Rotation.from_matrix(T[i, :3, :3] @ o[:3, :3].T).magnitude() > 1e-3
                                        for o, _ in out):
            out.append((T[i], float(cost[i])))
    return out


def _wide_covariance(T, cov, miss, used, P, q, K):
    """残差が 2 次に増えない所の共分散: 残差から決まる起こりやすさで重みをつけた、答えからのずれの 2 乗の平均。

    点の数が少なく正面に近い平らな印では、谷の底が平らで長く、1 次の式は小さすぎる。元の共分散を広げた分布から点を取り、
    ``exp(-残差の増えた分 / 2σ²)`` で重みをつける。重みが一部の点に片寄ったら ``None``。
    """
    s = np.sqrt(np.diag(cov))
    lam, V = np.linalg.eigh(cov / np.outer(s, s))
    A = s[:, None] * V * np.sqrt(np.maximum(lam, 0.0))
    wide, dof = 2.0, 5.0
    rng = np.random.default_rng(0)
    z = rng.normal(size=(4000, 6)) / np.sqrt(rng.chisquare(dof, (4000, 1)) / dof)
    x = wide * z @ A.T
    X = np.einsum("mij,nj->mni", Rotation.from_rotvec(x[:, 3:]).as_matrix(), P @ T[:3, :3].T)
    h = (X + (T[:3, 3] + x[:, :3])[:, None]) @ K.T
    rise = ((h[..., :2] / h[..., 2:] - q) ** 2).sum(axis=(1, 2)) - miss
    rise = np.where(np.all(h[..., 2] > 0, axis=1), rise, np.inf)
    w = -0.5 * rise / used ** 2 + 0.5 * (dof + 6) * np.log1p((z ** 2).sum(axis=1) / dof)
    w = np.exp(w - w.max())
    w /= w.sum()
    if 1.0 / (w ** 2).sum() < 100:
        return None
    C = np.einsum("m,mi,mj->ij", w, x, x)
    return 0.5 * (C + C.T)


def _refitted_covariance(T, cov, used, P, q, K):
    """細長い印の共分散: 答えの姿勢の画像に雑音を足しては詰め直した、答えからのずれの 2 乗の平均。

    細長い印では谷が曲がっていて、1 次の式も、そこから取った点(:func:`_wide_covariance`)も谷底に乗らない。
    標準偏差は 1 次の式より小さくしない。
    """
    seen = q + _picture_error(T, P, q, K)
    noise = np.random.default_rng(0).normal(0.0, used, (400,) + q.shape)
    near, cost = _descend(np.repeat(T[None], 400, axis=0), P, seen + noise, K)
    near = near[np.isfinite(cost)]
    x = np.concatenate([near[:, :3, 3] - T[:3, 3], Rotation.from_matrix(near[:, :3, :3] @ T[:3, :3].T).as_rotvec()], axis=1)
    C = x.T @ x / len(x)
    sd = np.sqrt(np.diag(C))
    grow = np.maximum(np.sqrt(np.diag(cov)) / sd, 1.0)
    return C * np.outer(grow, grow)


def _few_marks(P, q, K, op, pixel_sd):
    """4・5 点の平らな印の、始めの姿勢(面から画像への射影)と、細長い印か。詰めるのと、もう 1 つの答えを探すのは :func:`_valleys`。"""
    import camera

    n = P.shape[0]
    if n < 4:
        raise ValueError("%s: needs at least 4 marks, got %d" % (op, n))
    s = np.linalg.svd(P - P.mean(axis=0), compute_uv=False)
    if not s[1] > 1e-6 * s[0]:
        raise ValueError("%s: these marks do not fix the pose (they are on one line, or all in one place)" % op)
    if s[2] > 0.05 * s[1]:
        raise ValueError("%s: needs at least 6 marks when they are not in one plane, got %d; 4 or 5 will do in one plane, "
                         "such as the corners of a board" % (op, n))
    # 3 点が一直線の 4 点では射影が決まらず、答えも 3 つ以上ありうる(もう 1 つを見落とす)。どの 3 点も線に載らない 4 点が要る
    flat = (P - P.mean(axis=0)) @ np.linalg.svd(P - P.mean(axis=0), full_matrices=False)[2][:2].T

    def height(a, b, c):
        u, v = b - a, c - a
        return abs(u[0] * v[1] - u[1] * v[0]) / max(np.linalg.norm(x) for x in (u, v, c - b)) if len({*map(tuple, (a, b, c))}) == 3 else 0.0

    def off_line(p, four):
        return min(height(*p[list(three)]) for three in combinations(four, 3))

    size, fours = np.ptp(flat, axis=0).max(), list(combinations(range(n), 4))
    thin = max(off_line(flat, four) for four in fours) < 0.01 * size
    if thin:                                                   # 細長い: 形の比でなく、画像の上で雑音よりはっきり線から出ているか
        fours = [four for four in fours if off_line(flat, four) > 1e-6 * size]
        if not fours:
            raise ValueError("%s: three of these %d marks are on one line (or in one place), and then more than two poses can fit; use four "
                             "marks of which no three are on a line, such as the corners of a board, or 6 or more" % (op, n))
        seen = max(off_line(q, four) for four in fours)
        if seen < SEEN_OFF_LINE * pixel_sd:
            raise ValueError("%s: three of these %d marks are nearly on one line: in the picture they are off it by %.3g pixels, and with an "
                             "error of %.3g pixels (pixel_sd) at least %.3g are needed to fix the pose; use a wider target, a closer view or 6 or "
                             "more marks" % (op, n, seen, pixel_sd, SEEN_OFF_LINE * pixel_sd))
    return (*camera._pnp_planar(P, q, K), thin)


def frame_from_marks(points3d, uv, K, *, uv_order=None, of=None, seen_from=None, unit=None, pixel_sd=None):
    """形の分かる印の点と、その画像の点から、部品の姿勢を残差と共分散つきで出す。

    ``points3d`` (N,3): 部品の座標での印の位置(``unit``)。``uv`` (N,2): 画像の点。``uv_order`` で並びを必ず言う:
    ``"column_row"``(x, y。OpenCV の点)か ``"row_column"``(配列の添字。HALCON の点)。**平らな印では、並びを
    取り違えても残差に出ない**(裏から見た別の姿勢にぴったり合う)。ゆがみは先に ``undistort_points`` で除いておく。
    ``K``: 内部パラメータ 3×3。

    印は 6 点以上。同じ平面にあるなら 4 点(板の四隅など。どの 3 点も一直線に並ばない事)か 5 点でもよい。その時は残差から雑音を測れないので ``pixel_sd`` が要る。
    幅が長さの 1 % ほどしかない細長い印は、画像の上で線からの出っ張りが ``pixel_sd`` の 64 倍以上見えていれば受ける。

    ``of`` は部品、``seen_from`` はカメラの座標の名前。OpenCV の ``solvePnP`` の (rvec, tvec) と同じ向き。

    ``pixel_sd``: 画像の点の誤差(1 軸の標準偏差、画素)。分かっていれば渡す。省くと残差から測るので、7 点以上が要る。
    測った値は点が少ないほど当てにならない(8 点で ±22 % ほど)ので、渡した方が 2 つの答えを見分けやすい。残差が渡した値の
    3 倍を超えれば断る。残差が丸めだけ(計算で作った点)なら共分散は 0 で、``note`` に書く。

    **平らな印には答えが 2 つある**(遠い・小さい・正面に近いほど見分けにくい)。2 つとも ``candidates`` に入れ、残差で
    分けられない時は ``ambiguous=True``、``covariance=None``(不明)にして ``RuntimeWarning`` を出す。ほかの手がかり(置き方など)
    で選べるなら ``candidates`` の片方を使う。1 つずつは共分散もついた :func:`frame_pose` の辞書。

    返り値は、よく合う方の :func:`frame_pose` の辞書(そのまま :func:`frame_tree` へ)に、次を足した物:
    ``residual_rms``・``residual_max``(画素、点ごとのずれの長さ)・``worst``(ずれの一番大きい点の番号)・``pixel_sd``
    (使った値)・``n_free``(残差の自由度)・``candidates``(1 つか 2 つ。``residual_rms`` つき)・``ambiguous``・``note``。

    ``K`` の誤差・印の寸法の誤差は共分散に入らない。共分散が決まらない配置(一直線など)と、カメラの後ろに出る答えは
    ``ValueError``。
    """
    op = "frame_from_marks"
    import camera

    P = _numbers(points3d, (len(points3d), 3), "points3d", op)
    q = _numbers(uv, (P.shape[0], 2), "uv", op)
    _choice(uv_order, ("column_row", "row_column"), "uv_order", op,
            "; is the first number of each picture point the column (x) or the row (y)?")
    if uv_order == "row_column":
        q = q[:, ::-1]
    K = _numbers(K, (3, 3), "K", op)
    n_free = 2 * P.shape[0] - 6
    if pixel_sd is not None:
        pixel_sd = float(_numbers(pixel_sd, (), "pixel_sd", op))
        if pixel_sd <= 0:
            raise ValueError("%s: pixel_sd must be > 0" % op)
    elif P.shape[0] < 7:
        raise ValueError("%s: %d marks leave too little to measure the error of the picture points; use 7 or more, or "
                         "say pixel_sd" % (op, P.shape[0]))
    thin = False
    if P.shape[0] < 6:
        R, t, thin = _few_marks(P, q, K, op, pixel_sd)
    else:
        R, t, _ = camera.solve_pnp(P, q, K)
    first = _rigid(np.asarray(R), np.asarray(t).ravel())
    if np.any(P @ first[2, :3] + first[2, 3] <= 0):
        raise ValueError("%s: the pose puts marks behind the camera; check uv_order and the pairs" % op)
    found = _valleys(first, P, q, K)
    if not found or (_picture_error(first, P, q, K) ** 2).sum() <= found[0][1] * (1 + 1e-9) + 1e-18:
        found = [(first, float((_picture_error(first, P, q, K) ** 2).sum()))] + found[1:]        # solve_pnp の答えのまま
    answers, misses = [T for T, _ in found[:2]], [c for _, c in found[:2]]

    away = np.linalg.norm(_picture_error(answers[0], P, q, K), axis=1)
    measured = float(np.sqrt(misses[0] / n_free))
    used, notes = measured if pixel_sd is None else pixel_sd, []
    if pixel_sd is not None and misses[0] > pixel_sd ** 2 * chi2.isf(1e-6, n_free):
        if measured > 3.0 * pixel_sd:
            raise ValueError("%s: the marks do not fit the picture: the error left over is %.3g pixels, %.3g times "
                             "pixel_sd, and mark %d is off by %.3g pixels. Check the pairs, the size of the part and K"
                             % (op, measured, measured / pixel_sd, int(np.argmax(away)), away.max()))
        notes.append("the error left over is %.3g pixels, more than pixel_sd %.3g; the larger one is used"
                     % (measured, pixel_sd))
        used = measured

    exact = used < 1e-8                                        # 計算で作った点: 丸めだけが残る
    candidates, bent = [], False
    for T, miss in zip(answers, misses):
        J = _picture_jacobian(T, P, K)
        size = np.linalg.norm(J, axis=0)
        if np.any(size == 0) or np.linalg.cond(J / size) > 1e8:
            raise ValueError("%s: these marks do not fix the pose (they are on one line, or all in one place)" % op)
        N = J / size
        cov = np.zeros((6, 6)) if exact else used ** 2 * np.linalg.inv(N.T @ N) / np.outer(size, size)
        if thin and not exact:
            cov = _refitted_covariance(T, cov, used, P, q, K)
        elif not exact:                                        # 2 標準偏差動かした時、残差は 4 増えるはず
            s = np.sqrt(np.diag(cov))
            lam, V = np.linalg.eigh(cov / np.outer(s, s))
            step = 2.0 * (np.sqrt(np.maximum(lam, 0.0)) * V).T * s
            rise = [((_picture_error(_moved(T, x), P, q, K) ** 2).sum() - miss) / used ** 2 for x in (*step, *-step)]
            if min(rise) < 3.6 or max(rise) > 4.4:
                wide = _wide_covariance(T, cov, miss, used, P, q, K)
                if wide is None:
                    bent |= T is answers[0]
                else:                                          # 1 次の式より小さくはしない
                    grow = np.maximum(np.sqrt(np.diag(wide)) / s, 1.0) * s / np.sqrt(np.diag(wide))
                    cov = wide * np.outer(grow, grow)
        c = frame_pose(T, of=of, seen_from=seen_from, layout="matrix", unit=unit, covariance=_no_negative(cov, 1e-6),
                       covariance_axes="seen_from")
        c["residual_rms"] = float(np.sqrt(miss / P.shape[0]))
        candidates.append(c)
    ambiguous = False
    if len(answers) == 2:
        if pixel_sd is None:
            gap = np.inf if misses[0] <= 0 else n_free * np.log(misses[1] / misses[0])
        else:
            gap = (misses[1] - misses[0]) / used ** 2
        ambiguous = bool(gap < TELL_APART)
    if ambiguous:
        notes.append("two poses fit the marks about equally well (%.3g and %.3g pixels), %.3g deg apart, so neither can "
                     "be called right; see candidates. Marks that are not in one plane, a closer or a more slanted view, "
                     "or a second camera tell them apart%s"
                     % (candidates[0]["residual_rms"], candidates[1]["residual_rms"],
                        np.degrees(Rotation.from_matrix(answers[0][:3, :3].T @ answers[1][:3, :3]).magnitude()),
                        "" if pixel_sd is not None else "; so can pixel_sd, when you know the error of the points"))
    elif bent:
        notes.append("the error of this pose is too uneven for a covariance, so it is left unknown; use marks that are "
                     "not in one plane, or a closer or a more slanted view")
    out = dict(candidates[0], residual_rms=float(np.sqrt((away ** 2).mean())), residual_max=float(away.max()),
               worst=int(np.argmax(away)), pixel_sd=used, n_free=n_free, candidates=candidates, ambiguous=ambiguous,
               note=". ".join(notes))
    if ambiguous or bent:
        out["covariance"] = None
    if notes:
        warnings.warn("%s: %s" % (op, out["note"]), RuntimeWarning, stacklevel=2)
    if exact:
        out["note"] = ("the marks fit exactly, as in a computed picture, so the covariance is 0; pass pixel_sd to get the "
                       "error a real picture would give")
    return out


# --------------------------------------------------------------------------- #
# カメラの取り付け
# --------------------------------------------------------------------------- #
def _same_pair(poses, what, op):
    poses = [_check_pose(p, op) for p in poses]
    if not poses:
        raise ValueError("%s: %s is empty" % (op, what))
    pair = {poses[0]["of"], poses[0]["seen_from"]}
    for p in poses:
        if {p["of"], p["seen_from"]} != pair:
            raise ValueError("%s: every pose in %s must be between the same two frames; got %s and %s"
                             % (op, what, sorted(pair), sorted({p["of"], p["seen_from"]})))
    return poses, pair


def _seen(p, seen_from, unit):
    """姿勢を、seen_from から見た向きと unit にそろえる。(行列, 共分散か None)"""
    s = _sample(p, unit, p["seen_from"] != seen_from)
    return s["matrix"], s["covariance"]


class _HandEye:
    """A(mounted_on を other から)と B(板をカメラから)に、カメラと板の姿勢を当てはめる。"""

    def __init__(self, A, B):
        import calib

        self.A, self.B, self.n = A, B, len(A)
        with warnings.catch_warnings():                        # 合わない組は、呼び手が残差で判断して言う
            warnings.simplefilter("ignore", RuntimeWarning)
            X = np.asarray(calib.hand_eye_calibration(list(A), [_inverse(b) for b in B]))
        W = A @ X @ B                                          # 板を other から見た(どの組でも同じはず)
        self.X = X
        self.board = _rigid(Rotation.from_matrix(W[:, :3, :3]).mean().as_matrix(), W[:, :3, 3].mean(axis=0))
        self.reach = max(float(np.linalg.norm(B[:, :3, 3], axis=1).mean()), 1e-300)
        self.scale = np.tile(np.repeat([self.reach, 1.0], 3), 2)
        for _ in range(3):                                     # 重みと答えを交互に
            s = self.spread(self.errors())
            self.w = np.repeat(1.0 / np.maximum(s, [1e-12 * self.reach, 1e-12]), 3)
            fit = least_squares(lambda x: (self.errors(x) * self.w).ravel(), np.zeros(12), x_scale=self.scale,
                                method="lm", xtol=1e-14, ftol=1e-14, gtol=1e-14)
            self.X, self.board = _moved(self.X, fit.x[:6]), _moved(self.board, fit.x[6:])

    @staticmethod
    def spread(e):
        """位置と回転の、1 軸あたりの大きさ。"""
        return np.sqrt([(e[:, :3] ** 2).mean(), (e[:, 3:] ** 2).mean()])

    def errors(self, x=np.zeros(12), A=None):
        """組ごとの (予想 − 測定): カメラから見た板。(n, 6)"""
        T = np.linalg.inv((self.A if A is None else A) @ _moved(self.X, x[:6])) @ _moved(self.board, x[6:])
        e = np.empty((self.n, 6))
        e[:, :3] = T[:, :3, 3] - self.B[:, :3, 3]
        e[:, 3:] = Rotation.from_matrix(T[:, :3, :3] @ np.swapaxes(self.B[:, :3, :3], 1, 2)).as_rotvec()
        return e

    def jacobian(self, A=None):
        """重みつきの残差の微分(中心差分、scale を 1 とした向き)。(6n, 12)"""
        J = np.empty((self.n * 6, 12))
        for k in range(12):
            d = np.zeros(12)
            d[k] = 1e-6 * self.scale[k]
            J[:, k] = ((self.errors(d, A) - self.errors(-d, A)) * self.w).ravel() / 2e-6
        return J

    def off(self):
        """残差が、板の動きの何割か(位置と回転の大きい方)。合っていれば 0 に近い。

        ほとんど動いていない時は雑音と比べる事になるので、板までの距離の 0.5 %・0.01 rad を下限にする。
        """
        R = Rotation.from_matrix(self.B[:, :3, :3])
        moved = np.c_[self.B[:, :3, 3] - self.B[:, :3, 3].mean(axis=0), (R * R.mean().inv()).as_rotvec()]
        return float((self.spread(self.errors()) / np.maximum(self.spread(moved), [0.005 * self.reach, 0.01])).max())


def _weak_directions(fit, J, noise):
    """決まらない向き ``[(位置の向き 3, 回転の向き 3)]``。

    姿勢の雑音は、動かしていない向きにも見かけの情報を作る。残差の大きさの雑音を腕の姿勢に足して情報がどれだけ
    生まれるかを測り、その ``OVER_NOISE`` 倍に届かない向きは、決まったとみなさない。
    """
    _, S, Vt = np.linalg.svd(J, full_matrices=False)
    rng, made = np.random.default_rng(0), np.zeros(12)
    for _ in range(12):
        A = np.array([_moved(a, np.repeat(noise, 3) * rng.normal(size=6)) for a in fit.A])
        made += (((fit.jacobian(A) - J) @ Vt.T) ** 2).sum(axis=0) / 12
    weak = (S ** 2 < OVER_NOISE * made) | (S < 1e-8 * S[0])
    return [(v[:3], v[3:6]) for v in Vt[weak]]


def _say_weak(weak, fit, camera, mounted_on, noise, op):
    def way(v):
        v = v / np.linalg.norm(v)
        v = v * np.sign(v[np.argmax(np.abs(v))])
        return "(%s)" % ", ".join("%.2f" % (round(x, 2) + 0.0) for x in v)

    lost = []
    for p, r in weak:
        if max(np.linalg.norm(p), np.linalg.norm(r)) < 1e-6:
            continue
        lost.append("its place along %s" % way(p) if np.linalg.norm(p) >= np.linalg.norm(r) else
                    "its turn about %s" % way(r))
    R = Rotation.from_matrix(fit.A[:, :3, :3])
    turns = (R.mean().inv() * R).as_rotvec()
    _, S, Vt = np.linalg.svd(turns, full_matrices=False)
    S = np.degrees(S / np.sqrt(fit.n))
    if S[0] < 1.0:
        moved, do = "the hand hardly turned (%.2g deg)" % S[0], "add poses turned by 20 to 40 deg about two directions"
    else:
        moved = ("the hand turned about %s by %.3g deg but across it only by %.2g deg, and the poses are uncertain by "
                 "%.2g deg" % (way(Vt[0]), S[0], S[1], np.degrees(noise[1])))
        do = "add poses tilted by 20 to 40 deg about %s" % way(Vt[1])
    raise ValueError("%s: these poses do not fix where %r is on %r: %s cannot be told. %s. To fix it, %s (directions are "
                     "in the axes of %r)" % (op, camera, mounted_on, " and ".join(lost) or "a part of it",
                                             moved[0].upper() + moved[1:], do, mounted_on))


def frame_hand_eye(hands, boards, *, camera=None, mounted_on=None, unit=None, time_tol=None):
    """カメラの取り付け位置(手目校正)を、残差と共分散つきで出す。手先のカメラにも、据え置きのカメラにも使う。

    ``hands``: 腕の姿勢の並び(手先と台の間)。``boards``: 同じ時に撮った校正板の姿勢の並び(板とカメラの間)。どちらも
    :func:`frame_pose` で作った物で、向きと単位は姿勢が自分で言うので、逆向きで渡してもよい。i 番目どうしが同じ時刻。
    保存した姿勢表も可。 / Accepts pose tables restored by ``load_json``.

    ほかの道具の名前との対応(``frame_pose`` に付ける札):

    * OpenCV ``R_gripper2base, t_gripper2base`` / ロボットの表示する手先の位置 — ``of="hand", seen_from="base"``
    * OpenCV ``R_target2cam, t_target2cam`` / ``solvePnP`` の rvec, tvec / :func:`frame_from_marks` —
      ``of="board", seen_from="camera"``
    * OpenCV の答え ``R_cam2gripper`` — ``of="camera", seen_from="hand"``(この関数の答えと同じ向き)
    * HALCON ``calibrate_hand_eye`` の ``tool_in_base_pose`` — ``of="hand", seen_from="base"``、``obj_in_cam_pose`` —
      ``of="board", seen_from="camera"``。HALCON の答え ``tool_in_cam_pose``・``base_in_cam_pose`` は、この関数の答えの逆
      (``of="hand"`` か ``"base"``、``seen_from="camera"``)
    * ``hand_eye_calibration`` の ``poses_a`` — ``of="hand", seen_from="base"``、``poses_b`` —
      ``of="camera", seen_from="board"``

    ``camera``: カメラの座標の名前。``mounted_on``: カメラが付いている座標の名前。手先に付けたなら手先(板は台の側に固定)、
    据え置きなら台(板は手先に固定)。``unit``: 答えの長さの単位。``time_tol`` [秒]: 組の 2 つが ``time`` を持つ時に許す差。
    省くと丸めの差だけ(1e-9 秒か、時刻の桁に対する丸めの大きい方)を許す。別々の時計の時刻なら幅を言う。0 なら厳密。

    ``hand_eye_calibration`` の答えから始め、「カメラから見た板」のずれが全部の組で一番小さくなるように詰める。位置と回転の
    重みは、ずれの大きさから決める。5 組以上。

    断る時(``ValueError``):

    * 時刻が ``time_tol`` より違う組がある
    * 残差が板の動きの 3 割を超える。``hands`` か ``boards`` の片方の札を逆にすると合う時は、そう言う。**両方とも逆だと
      ぴったり合ってしまい、数からは分からない**(答えが、カメラでなく板の姿勢になる)
    * 決まらない向きがある。手先を 1 方向にしか回していないと、その軸に沿った位置は決まらない(雑音で決まったように見える
      だけ)。どの向きが決まらないか、どう動かして撮り足すかを言う。2 方向以上に 20〜40° ほど傾けると良い

    残差が板の動きの 1 割を超える時と、姿勢の言う誤差の 3 倍を超える時は、``note`` に書いて ``RuntimeWarning`` を出す。

    返り値は ``camera`` を ``mounted_on`` から見た :func:`frame_pose` の辞書(共分散つき)に、次を足した物:

    * ``residual_rms_length``・``residual_max_length``(``unit``)、``residual_rms_deg``・``residual_max_deg`` — 組ごとの、
      予想した板と測った板のずれ
    * ``worst`` — 位置か回転のずれが、ふつうの組に比べて一番大きい組の番号
    * ``board`` — 板の姿勢(4×4)。``board_seen_from`` から見た物
    * ``n_free`` — 残差の自由度を組の数で数えた物(組の数 − 2)。共分散の標準偏差の当てになり方は、
      およそ ±100/√(2·n_free) %
    * ``note`` — 注意(無ければ空)

    共分散は、組ごとの雑音が独立で、どの組も同じ大きさとみなす。板の寸法や ``K`` の誤り、腕の寸法の誤りのような、全部の組に
    同じように入る誤りは出ない。
    """
    op = "frame_hand_eye"
    camera, mounted_on = _name(camera, "camera", op), _name(mounted_on, "mounted_on", op)
    _choice(unit, tuple(UNITS), "unit", op)
    strict = time_tol is not None and float(_numbers(time_tol, (), "time_tol", op)) == 0.0
    time_tol = 0.0 if time_tol is None else float(time_tol)
    if time_tol < 0:
        raise ValueError("%s: time_tol must be >= 0 seconds" % op)
    hands, arm = _same_pair(hands, "hands", op)
    boards, view = _same_pair(boards, "boards", op)
    if camera not in view:
        raise ValueError("%s: boards are between %s, and none of them is the camera %r" % (op, sorted(view), camera))
    if mounted_on not in arm:
        raise ValueError("%s: hands are between %s, and none of them is mounted_on %r" % (op, sorted(arm), mounted_on))
    if arm & view:
        raise ValueError("%s: the frame %s is in both hands and boards" % (op, sorted(arm & view)))
    n = len(hands)
    if len(boards) != n:
        raise ValueError("%s: %d hands but %d boards; they must be pairs" % (op, n, len(boards)))
    if n < 5:
        raise ValueError("%s: needs 5 or more pairs to say how large the error is, got %d" % (op, n))
    late = [abs(h["time"] - b["time"]) if None not in (h["time"], b["time"]) else 0.0 for h, b in zip(hands, boards)]
    longest = max([abs(p["time"]) for p in hands + boards if p["time"] is not None], default=0.0)
    rounding = 0.0 if strict else max(1e-9, 8 * np.finfo(float).eps * longest)
    if max(late) > time_tol + rounding:
        i = int(np.argmax(late))
        raise ValueError("%s: pair %d is not of one moment: the hand is at %r s and the board at %r s, %.6g s apart "
                         "(time_tol %.6g). Pair the poses by time, or ask frame_lookup for the hand at the time of the "
                         "picture" % (op, i, hands[i]["time"], boards[i]["time"], late[i], time_tol))
    (other,) = arm - {mounted_on}
    A, CA = zip(*(_seen(p, other, unit) for p in hands))       # mounted_on を other から見た
    B, CB = zip(*(_seen(p, camera, unit) for p in boards))     # 板をカメラから見た
    A, B, notes = np.array(A), np.array(B), []

    fit = _HandEye(A, B)
    off = fit.off()
    if off > 0.05:                                             # 合い方が悪い: 片方の札を逆にすると合うか
        try:
            turned = _HandEye(A, np.linalg.inv(B)).off()
        except ValueError:
            turned = np.inf
        if turned < 0.3 * off:
            raise ValueError("%s: the poses do not fit together (what is left over is %.0f%% of the motion), but they do "
                             "(%.2g%%) when one of the two lists is taken the other way round. `of` and `seen_from` are "
                             "swapped in hands or in boards; the numbers cannot say in which. solve_pnp and OpenCV's "
                             "solvePnP give the board seen from the camera; a robot shows the hand seen from the base"
                             % (op, 100 * off, 100 * turned))
        if off > 0.3:
            raise ValueError("%s: the poses do not fit together: what is left over is %.0f%% of the motion, also with the "
                             "directions swapped. Check that hands[i] and boards[i] are of the same moment, the units, "
                             "and mounted_on" % (op, 100 * off))
        if off > 0.1:
            notes.append("what is left over is %.0f%% of the motion; check the pairs (the worst is in `worst`)"
                         % (100 * off))

    e = fit.errors()
    noise = fit.spread(e) * np.sqrt(n / (n - 2))
    J = fit.jacobian()
    weak = _weak_directions(fit, J, noise)
    if weak:
        _say_weak(weak, fit, camera, mounted_on, noise, op)
    if all(c is not None for c in CA + CB):                    # 姿勢の言う誤差と、残差を比べる
        said = np.zeros(2)
        for a, b, ca, cb in zip(A, B, CA, CB):
            G = np.zeros((6, 6))
            back = (a[:3, :3] @ fit.X[:3, :3]).T
            G[:3, :3], G[:3, 3:], G[3:, 3:] = -back, back @ _hat(fit.board[:3, 3] - a[:3, 3]), -back
            v = np.diag(G @ ca @ G.T + cb)
            said += [v[:3].mean() / n, v[3:].mean() / n]
        said = np.sqrt(np.maximum(said, 0.0))
        if np.any(noise > np.maximum(3.0 * said, [1e-9 * fit.reach, 1e-9])):
            notes.append("what is left over, %.3g %s and %.3g deg per axis, is more than 3 times the error the poses say, "
                         "%.3g %s and %.3g deg" % (noise[0], unit, np.degrees(noise[1]), said[0], unit,
                                                   np.degrees(said[1])))
    # 答えの動き = −(JᵀJ)⁻¹ Jᵀ × 残差の動き。雑音の 6×6 は、残差から(組の数 − 2 で割って)そのまま測る
    G = np.linalg.pinv(J)[:6].reshape(6, n, 6) * fit.w
    C = np.einsum("aik,kl,bil->ab", G, e.T @ e / (n - 2), G) * np.outer(fit.scale[:6], fit.scale[:6])
    out = frame_pose(fit.X, of=camera, seen_from=mounted_on, layout="matrix", unit=unit, covariance=0.5 * (C + C.T),
                     covariance_axes="seen_from")
    far, turn = np.linalg.norm(e[:, :3], axis=1), np.degrees(np.linalg.norm(e[:, 3:], axis=1))
    usual = [max(float(np.median(v)), 1e-300) for v in (far, turn)]
    out.update(residual_rms_length=float(np.sqrt((far ** 2).mean())), residual_max_length=float(far.max()),
               residual_rms_deg=float(np.sqrt((turn ** 2).mean())), residual_max_deg=float(turn.max()),
               worst=int(np.argmax(np.maximum(far / usual[0], turn / usual[1]))), board=fit.board, board_seen_from=other,
               n_free=n - 2, note=". ".join(notes))
    if notes:
        warnings.warn("%s: %s" % (op, out["note"]), RuntimeWarning, stacklevel=2)
    return out
