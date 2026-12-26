# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""posefit — 測った物から姿勢を出し、残差と共分散もつけて、座標の木(posetree)へそのまま渡す。

* :func:`frame_from_marks` — 形の分かる印の点と画像の点から、部品の姿勢(``solve_pnp`` + 共分散)
* :func:`frame_hand_eye` — カメラの取り付け位置(手先のカメラ・据え置きのカメラ)

どちらの共分散も、残差から測った雑音の大きさを、答えの式に通した物(1 次)。測り方に共通のずれ(校正の誤り・
板の寸法の誤り・腕のたわみ)は残差に出ないので、入っていない。
"""
from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation

from posetree import UNITS, _check_pose, _choice, _inverse, _name, _numbers, _rigid, frame_pose

__all__ = ["frame_from_marks", "frame_hand_eye"]


def _exp(x):
    """誤差 6 個(位置, 回転ベクトル)を姿勢に足す: 位置はそのまま足し、回転は左から掛ける。"""
    return x[:3], Rotation.from_rotvec(x[3:]).as_matrix()


def _moved(T, x):
    d, R = _exp(x)
    return _rigid(R @ T[:3, :3], T[:3, 3] + d)


def _off(A, B):
    """A と B の差 6 個(B を基準、B の seen_from の軸)。"""
    return np.r_[A[:3, 3] - B[:3, 3], Rotation.from_matrix(A[:3, :3] @ B[:3, :3].T).as_rotvec()]


def frame_from_marks(points3d, uv, K, *, of=None, seen_from=None, unit=None, pixel_sd=None):
    """形の分かる印の点と、その画像の点から、部品の姿勢を残差と共分散つきで出す。

    ``points3d`` (N,3): 部品の座標での印の位置(``unit``)。``uv`` (N,2): 画像の (列, 行)。ゆがみは先に
    ``undistort_points`` で除いておく。``K``: 内部パラメータ 3×3。姿勢は ``solve_pnp`` の答えそのもの。

    ``of`` は部品、``seen_from`` はカメラの座標の名前。

    ``pixel_sd``: 画像の点の誤差(1 軸の標準偏差、画素)。分かっていれば渡す。省くと残差から測るので、7 点以上が要る。
    測った値は点が少ないほど当てにならない(8 点で ±22 % ほど)。

    返り値は :func:`frame_pose` の辞書(共分散つき。そのまま :func:`frame_tree` へ)に、次を足した物:
    ``residual_rms``・``residual_max``(画素、点ごとのずれの長さ)・``pixel_sd``(使った値)・``n_free``(残差の自由度)。

    ``K`` の誤差・印の寸法の誤差・点の取り違えは共分散に入らない。取り違えは ``residual_max`` に出る。
    共分散が決まらない配置(一直線など)と、カメラの後ろに出る答えは ``ValueError``。
    """
    op = "frame_from_marks"
    import camera

    P = _numbers(points3d, (len(points3d), 3), "points3d", op)
    q = _numbers(uv, (P.shape[0], 2), "uv", op)
    K = _numbers(K, (3, 3), "K", op)
    n_free = 2 * P.shape[0] - 6
    if pixel_sd is not None:
        pixel_sd = float(_numbers(pixel_sd, (), "pixel_sd", op))
        if pixel_sd <= 0:
            raise ValueError("%s: pixel_sd must be > 0" % op)
    elif P.shape[0] < 7:
        raise ValueError("%s: %d marks leave too little to measure the error of the picture points; use 7 or more, or "
                         "say pixel_sd" % (op, P.shape[0]))
    R, t, _ = camera.solve_pnp(P, q, K)
    X = P @ np.asarray(R).T
    C = X + np.asarray(t).ravel()
    if np.any(C[:, 2] <= 0):
        raise ValueError("%s: the pose puts marks behind the camera; check that uv is (column, row) and the pairs" % op)
    h = C @ K.T
    err = h[:, :2] / h[:, 2:] - q
    # 画像の点を、位置の誤差と回転の誤差(カメラの軸、部品の原点のまわり)で微分
    d_h = (K[None, :2] * h[:, 2, None, None] - h[:, :2, None] * K[None, 2:]) / h[:, 2, None, None] ** 2
    turn = np.zeros((P.shape[0], 3, 3))
    turn[:, 0, 1], turn[:, 0, 2], turn[:, 1, 2] = X[:, 2], -X[:, 1], X[:, 0]
    turn -= np.swapaxes(turn, 1, 2)
    J = np.concatenate([d_h, d_h @ turn], axis=2).reshape(-1, 6)
    size = np.linalg.norm(J, axis=0)
    if np.any(size == 0) or np.linalg.cond(J / size) > 1e8:
        raise ValueError("%s: these marks do not fix the pose (they are on one line, or all in one place)" % op)
    N = J / size
    away = np.linalg.norm(err, axis=1)
    used = float(np.sqrt((err ** 2).sum() / n_free)) if pixel_sd is None else pixel_sd
    cov = used ** 2 * np.linalg.inv(N.T @ N) / np.outer(size, size)
    out = frame_pose((R, t), of=of, seen_from=seen_from, layout="rotation_translation", unit=unit, covariance=cov,
                     covariance_axes="seen_from")
    out.update(residual_rms=float(np.sqrt((away ** 2).mean())), residual_max=float(away.max()), pixel_sd=used,
               n_free=n_free)
    return out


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
    """姿勢を、seen_from から見た向きと unit にそろえた行列。"""
    T = p["matrix"].copy()
    T[:3, 3] *= UNITS[p["unit"]] / UNITS[unit]
    return T if p["seen_from"] == seen_from else _inverse(T)


def frame_hand_eye(hands, boards, *, camera=None, mounted_on=None, unit=None):
    """カメラの取り付け位置(手目校正)を、残差と共分散つきで出す。手先のカメラにも、据え置きのカメラにも使う。

    ``hands``: 腕の姿勢の並び(手先と台の間)。``boards``: 同じ時に撮った校正板の姿勢の並び(板とカメラの間)。どちらも
    :func:`frame_pose` で作った物で、向きと単位は姿勢が自分で言うので、逆向きで渡してもよい。i 番目どうしが同じ時刻。

    ``camera``: カメラの座標の名前。``mounted_on``: カメラが付いている座標の名前。手先に付けたなら手先(板は台の側に固定)、
    据え置きなら台(板は手先に固定)。``unit``: 答えの長さの単位。

    ``hand_eye_calibration`` の答えから始め、「カメラから見た板」のずれが全部の組で一番小さくなるように詰める。位置と回転の
    重みは、ずれの大きさから決める。5 組以上。回転の軸が 2 方向以上に散った姿勢が要る(30〜60° ほど傾けると良い)。

    返り値は ``camera`` を ``mounted_on`` から見た :func:`frame_pose` の辞書(共分散つき)に、次を足した物:

    * ``residual_rms_length``・``residual_max_length``(``unit``)、``residual_rms_deg``・``residual_max_deg`` — 組ごとの、
      予想した板と測った板のずれ
    * ``worst`` — 位置か回転のずれが、ふつうの組に比べて一番大きい組の番号
    * ``board`` — 板の姿勢(4×4)。``board_seen_from`` から見た物
    * ``n_free`` — 残差の自由度を組の数で数えた物(組の数 − 2)。共分散の標準偏差の当てになり方は、
      およそ ±100/√(2·n_free) %

    共分散は、組ごとの雑音が独立で、どの組も同じ大きさとみなす。板の寸法や ``K`` の誤り、腕の寸法の誤りのような、全部の組に
    同じように入る誤りは出ない。
    """
    op = "frame_hand_eye"
    import warnings

    import calib
    from scipy.optimize import least_squares

    camera, mounted_on = _name(camera, "camera", op), _name(mounted_on, "mounted_on", op)
    _choice(unit, tuple(UNITS), "unit", op)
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
    (other,) = arm - {mounted_on}
    A = np.array([_seen(p, other, unit) for p in hands])       # mounted_on を other から見た
    B = np.array([_seen(p, camera, unit) for p in boards])     # 板をカメラから見た
    with warnings.catch_warnings():                            # 合わない組は、下で残差の大きさとして言う
        warnings.simplefilter("ignore", RuntimeWarning)
        X = np.asarray(calib.hand_eye_calibration(list(A), [_inverse(b) for b in B]))
    W = A @ X @ B                                              # 板を other から見た(どの組でも同じはず)
    board = _rigid(Rotation.from_matrix(W[:, :3, :3]).mean().as_matrix(), W[:, :3, 3].mean(axis=0))

    def errors(x):
        """組ごとの (予想 − 測定): カメラから見た板。(n, 6)"""
        T = np.linalg.inv(A @ _moved(X, x[:6])) @ _moved(board, x[6:])
        e = np.empty((n, 6))
        e[:, :3] = T[:, :3, 3] - B[:, :3, 3]
        e[:, 3:] = Rotation.from_matrix(T[:, :3, :3] @ np.swapaxes(B[:, :3, :3], 1, 2)).as_rotvec()
        return e

    reach = max(float(np.linalg.norm(B[:, :3, 3], axis=1).mean()), 1e-300)
    floor = np.array([1e-12 * reach, 1e-12])
    scale = np.r_[np.full(3, reach), np.ones(3), np.full(3, reach), np.ones(3)]
    for _ in range(3):                                         # 重みと答えを交互に
        e = errors(np.zeros(12))
        s = np.maximum(np.sqrt([(e[:, :3] ** 2).mean(), (e[:, 3:] ** 2).mean()]), floor)
        w = np.repeat(1.0 / s, 3)
        fit = least_squares(lambda x: (errors(x) * w).ravel(), np.zeros(12), x_scale=scale, method="lm",
                            xtol=1e-14, ftol=1e-14, gtol=1e-14)
        X, board = _moved(X, fit.x[:6]), _moved(board, fit.x[6:])

    e = errors(np.zeros(12))
    J = np.empty((n * 6, 12))                                  # 重みつきの残差の微分(中心差分)
    for k in range(12):
        d = np.zeros(12)
        d[k] = 1e-6 * scale[k]
        J[:, k] = ((errors(d) - errors(-d)) * w).ravel() / (2e-6)
    if np.linalg.cond(J) > 1e8:
        raise ValueError("%s: these poses do not fix the camera; turn the hand about two or more directions" % op)
    # 答えの動き = −(JᵀJ)⁻¹ Jᵀ × 残差の動き。雑音の 6×6 は、残差から(組の数 − 2 で割って)そのまま測る
    G = np.linalg.pinv(J)[:6].reshape(6, n, 6) * w
    noise = e.T @ e / (n - 2)
    C = np.einsum("aik,kl,bil->ab", G, noise, G) * np.outer(scale[:6], scale[:6])
    out = frame_pose(X, of=camera, seen_from=mounted_on, layout="matrix", unit=unit, covariance=0.5 * (C + C.T),
                     covariance_axes="seen_from")
    far, turn = np.linalg.norm(e[:, :3], axis=1), np.degrees(np.linalg.norm(e[:, 3:], axis=1))
    usual = [max(float(np.median(v)), 1e-300) for v in (far, turn)]
    out.update(residual_rms_length=float(np.sqrt((far ** 2).mean())), residual_max_length=float(far.max()),
               residual_rms_deg=float(np.sqrt((turn ** 2).mean())), residual_max_deg=float(turn.max()),
               worst=int(np.argmax(np.maximum(far / usual[0], turn / usual[1]))), board=board, board_seen_from=other,
               n_free=n - 2)
    return out
