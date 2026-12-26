# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""posefit — 測った物から姿勢を出し、残差と共分散もつけて、座標の木(posetree)へそのまま渡す。

* :func:`frame_from_marks` — 形の分かる印の点と画像の点から、部品の姿勢(``solve_pnp`` + 共分散)
* :func:`frame_hand_eye` — カメラの取り付け位置(手先のカメラ・据え置きのカメラ)

どちらの共分散も、残差から測った雑音の大きさを、答えの式に通した物(1 次)。測り方に共通のずれ(校正の誤り・
板の寸法の誤り・腕のたわみ)は残差に出ないので、入っていない。
"""
from __future__ import annotations

import warnings

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from scipy.stats import chi2

from posetree import UNITS, _check_pose, _choice, _hat, _inverse, _name, _numbers, _rigid, _sample, frame_pose

__all__ = ["frame_from_marks", "frame_hand_eye"]

#: 2 つの答えの、合い方の差(対数尤度の 2 倍)がこれより小さければ、どちらとも言えない(exp(-10) = 1/20000。雑音も残差から測るので広めに)。
TELL_APART = 20.0
#: 決まり方の弱い向きの情報が、姿勢の雑音だけから生まれる情報の何倍要るか。10 倍で、偏りがおよそ 1 割。
OVER_NOISE = 10.0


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


def _other_answer(T, P, q, K):
    """2 つ目の答え: 印のいちばん薄い向きを、視線について裏返した姿勢から詰め直す(無ければ ``None``)。"""
    middle = P.mean(axis=0)
    m = np.linalg.svd(P - middle, full_matrices=False)[2][2]
    c = T[:3, :3] @ middle + T[:3, 3]
    sight = c / np.linalg.norm(c)
    R = (np.eye(3) - 2 * np.outer(sight, sight)) @ T[:3, :3] @ (np.eye(3) - 2 * np.outer(m, m))
    start = _rigid(R, c - R @ middle)
    scale = np.r_[np.full(3, np.linalg.norm(c)), np.ones(3)]
    fit = least_squares(lambda x: _picture_error(_moved(start, x), P, q, K).ravel(), np.zeros(6), x_scale=scale,
                        method="lm", xtol=1e-14, ftol=1e-14, gtol=1e-14)
    other = _moved(start, fit.x)
    if np.any(P @ other[2, :3] + other[2, 3] <= 0):
        return None
    apart = Rotation.from_matrix(other[:3, :3] @ T[:3, :3].T).magnitude()
    return other if apart > 1e-3 else None


def frame_from_marks(points3d, uv, K, *, uv_order=None, of=None, seen_from=None, unit=None, pixel_sd=None):
    """形の分かる印の点と、その画像の点から、部品の姿勢を残差と共分散つきで出す。

    ``points3d`` (N,3): 部品の座標での印の位置(``unit``)。``uv`` (N,2): 画像の点。``uv_order`` で並びを必ず言う:
    ``"column_row"``(x, y。OpenCV の点)か ``"row_column"``(配列の添字。HALCON の点)。**平らな印では、並びを
    取り違えても残差に出ない**(裏から見た別の姿勢にぴったり合う)。ゆがみは先に ``undistort_points`` で除いておく。
    ``K``: 内部パラメータ 3×3。

    ``of`` は部品、``seen_from`` はカメラの座標の名前。OpenCV の ``solvePnP`` の (rvec, tvec) と同じ向き。

    ``pixel_sd``: 画像の点の誤差(1 軸の標準偏差、画素)。分かっていれば渡す。省くと残差から測るので、7 点以上が要る。
    測った値は点が少ないほど当てにならない(8 点で ±22 % ほど)。残差が渡した値の 3 倍を超えれば断る。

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
    R, t, _ = camera.solve_pnp(P, q, K)
    first = _rigid(np.asarray(R), np.asarray(t).ravel())
    if np.any(P @ first[2, :3] + first[2, 3] <= 0):
        raise ValueError("%s: the pose puts marks behind the camera; check uv_order and the pairs" % op)
    second = _other_answer(first, P, q, K)
    answers = [first] if second is None else [first, second]
    misses = [float((_picture_error(T, P, q, K) ** 2).sum()) for T in answers]
    if len(answers) == 2 and misses[1] < misses[0]:
        answers, misses = answers[::-1], misses[::-1]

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

    candidates, bent = [], False
    for T, miss in zip(answers, misses):
        J = _picture_jacobian(T, P, K)
        size = np.linalg.norm(J, axis=0)
        if np.any(size == 0) or np.linalg.cond(J / size) > 1e8:
            raise ValueError("%s: these marks do not fix the pose (they are on one line, or all in one place)" % op)
        N = J / size
        cov = used ** 2 * np.linalg.inv(N.T @ N) / np.outer(size, size)
        c = frame_pose(T, of=of, seen_from=seen_from, layout="matrix", unit=unit, covariance=cov,
                       covariance_axes="seen_from")
        c["residual_rms"] = float(np.sqrt(miss / P.shape[0]))
        candidates.append(c)
        if T is answers[0] and used > 0:                       # 2 標準偏差動かした時、残差は 4 増えるはず
            s = np.sqrt(np.diag(cov))
            lam, V = np.linalg.eigh(cov / np.outer(s, s))
            for k in range(6):
                for sign in (-2.0, 2.0):
                    step = sign * np.sqrt(max(lam[k], 0.0)) * V[:, k] * s
                    rise = float((_picture_error(_moved(T, step), P, q, K) ** 2).sum() - miss) / used ** 2
                    bent |= not 2.7 < rise < 6.0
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
                     "or a second camera tell them apart"
                     % (candidates[0]["residual_rms"], candidates[1]["residual_rms"],
                        np.degrees(Rotation.from_matrix(answers[0][:3, :3].T @ answers[1][:3, :3]).magnitude())))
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


def frame_hand_eye(hands, boards, *, camera=None, mounted_on=None, unit=None, time_tol=0.0):
    """カメラの取り付け位置(手目校正)を、残差と共分散つきで出す。手先のカメラにも、据え置きのカメラにも使う。

    ``hands``: 腕の姿勢の並び(手先と台の間)。``boards``: 同じ時に撮った校正板の姿勢の並び(板とカメラの間)。どちらも
    :func:`frame_pose` で作った物で、向きと単位は姿勢が自分で言うので、逆向きで渡してもよい。i 番目どうしが同じ時刻。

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
    time_tol = float(_numbers(time_tol, (), "time_tol", op))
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
    if max(late) > time_tol:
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
