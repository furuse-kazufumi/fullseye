# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""posetree — 名前のある座標(台・手先・カメラ・部品)の間の姿勢をつなぐ。

「部品を台から見た姿勢」を、台 → 手先 → カメラ → 部品 の道をたどって答える。誤差も道にそって足し、一番効く姿勢を言う。

決まり / conventions
--------------------
* **向き**: 姿勢は「``of`` を ``seen_from`` から見た姿勢」。行列は ``of`` の座標の点を ``seen_from`` の座標へ写す
  (``p_seen_from = T @ p_of``)。ROS の言葉では ``seen_from`` = parent、``of`` = child。
* **書き方**: 6 要素や四元数は書き方が何通りもあり、数だけからは見分けられない。だから ``layout`` と、四元数なら
  ``quaternion="wxyz"`` / ``"xyzw"``、角なら ``angle_unit`` と ``order`` を必ず言う。言わなければ ``ValueError``。
* **長さ**: ``unit`` を必ず言う。木は自分の単位に直して持つ。
* **誤差**: 6×6 の共分散。並びは (x, y, z, 回転ベクトルの x, y, z)、長さは姿勢の単位、角は rad、軸は ``seen_from`` の軸。
  位置は ``of`` の原点の位置、回転は ``of`` の原点のまわり(ROS の PoseWithCovariance と同じ見方)。
  **言わない誤差は「不明」で、0 ではない**。誤差の無い姿勢は
  ``sd_axis_length=0, sd_axis_deg=0`` と書く。
* 中身はただの辞書と numpy の配列。

実機を動かす命令は出さない。人の近くでの安全の判定に使える物ではない。
"""
from __future__ import annotations

import warnings

import numpy as np

from lazy_scipy import lazy_attribute

Rotation = lazy_attribute("scipy.spatial.transform", "Rotation")
Slerp = lazy_attribute("scipy.spatial.transform", "Slerp")

__all__ = ["frame_pose", "frame_pose_as", "frame_tree", "frame_lookup"]

#: 長さの単位 -> m。
UNITS = {"m": 1.0, "cm": 1e-2, "mm": 1e-3, "um": 1e-6}

#: 姿勢の書き方。名前の並びが、そのまま数の並び。
LAYOUTS = ("matrix", "rotation_translation", "translation_euler", "euler_translation", "translation_quaternion",
           "quaternion_translation", "translation_rotvec", "rotvec_translation")

_EULER_ORDERS = tuple(a + b + c for a in "xyz" for b in "xyz" for c in "xyz" if a != b and b != c)


# --------------------------------------------------------------------------- #
# 入口の検査
# --------------------------------------------------------------------------- #
def _name(value, what, op):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("%s: %s must be the name of a coordinate frame, such as 'base' or 'camera', got %r. "
                         "The pose is that of `of` seen from `seen_from` (p_seen_from = T @ p_of)" % (op, what, value))
    return value


def _choice(value, choices, what, op, why=""):
    if value not in choices:
        raise ValueError("%s: say %s, one of %s, got %r%s"
                         % (op, what, ", ".join(repr(c) for c in choices), value, why))
    return value


def _numbers(value, shape, what, op):
    try:
        a = np.asarray(value, np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError("%s: %s must be numbers" % (op, what)) from exc
    if a.shape != shape:
        raise ValueError("%s: %s must have the shape %s, got %s" % (op, what, shape, a.shape))
    if not np.all(np.isfinite(a)):
        raise ValueError("%s: %s has values that are not finite" % (op, what))
    return a


def _rotation(R, tol, op):
    """回転かを確かめ、丸めの分だけ近い回転に直す。"""
    off = float(np.abs(R @ R.T - np.eye(3)).max())
    if off > tol:
        raise ValueError("%s: the 3x3 part is not a rotation: R R^T differs from the identity by %.3g (allowed %.3g). "
                         "A scale, a transposed or a rounded matrix does this" % (op, off, tol))
    if np.linalg.det(R) < 0.0:
        raise ValueError("%s: the 3x3 part mirrors (determinant -1), so it is not a rotation; one axis points the "
                         "wrong way" % op)
    U, _, Vt = np.linalg.svd(R)
    return U @ Vt


def _rigid(R, t):
    T = np.eye(4)
    T[:3, :3], T[:3, 3] = R, t
    return T


def _hat(v):
    return np.array([[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]])


def _inverse(T):
    R, t = T[:3, :3], T[:3, 3]
    return _rigid(R.T, -R.T @ t)


def _inverse_jacobian(T):
    """逆の姿勢の誤差 = J @ 元の姿勢の誤差(1 次)。"""
    R, t = T[:3, :3], T[:3, 3]
    J = np.zeros((6, 6))
    J[:3, :3] = J[3:, 3:] = -R.T
    J[:3, 3:] = -R.T @ _hat(t)
    return J


def _least_variance(C):
    """``(一番小さい固有値, 固有値, 固有ベクトル, ならした大きさ)``。どの軸の標準偏差も 1 にならして見る。

    長さと角の大きさの違いを消すため。同じ種類(位置・回転)の一番大きい軸の 1/1000 より小さい軸は、1/1000 の物として量る
    (誤差の無い軸の 0 に出た丸めを、負の分散と読まない)。
    """
    d = np.sqrt(np.maximum(np.diag(C), 0.0))
    s = np.maximum(d, 1e-3 * np.repeat([d[:3].max(), d[3:].max()], 3))
    s[s == 0] = 1.0
    w, V = np.linalg.eigh(C / np.outer(s, s))
    return float(w[0]), w, V, s


def _no_negative(C, dust=np.inf):
    """丸めで負に落ちた向きの分散を 0 に直した共分散。負の向きが無ければ(1e-14 まで)そのまま。

    ``dust`` より大きい負は丸めではないので触らない(:func:`_covariance` が断る)。
    """
    least, w, V, s = _least_variance(C)
    if least >= -1e-14 or least < -dust:
        return C
    C = (V * np.maximum(w, 0.0)) @ V.T * np.outer(s, s)
    return 0.5 * (C + C.T)


def _covariance(C, op, *, repair=True):
    C = _numbers(C, (6, 6), "covariance", op)
    # 丸めの屑だけを通す。単精度で持っていた数は、その桁の丸めまで
    dust = 1e-6 if np.array_equal(C, C.astype(np.float32)) else 1e-9
    size = float(np.abs(C).max())
    if float(np.abs(C - C.T).max()) > 1e-6 * size:
        raise ValueError("%s: covariance must be symmetric" % op)
    symmetric = 0.5 * (C + C.T)
    least = _least_variance(symmetric)[0]
    if least < -dust:
        raise ValueError("%s: covariance has a negative variance in some direction (%.3g, when every axis is scaled to 1), "
                         "so no error can have it. If the numbers were rounded for printing, give all their digits"
                         % (op, least))
    return _no_negative(symmetric) if repair else C


def _euler_args(order, angle_unit, op):
    _choice(angle_unit, ("deg", "rad"), "angle_unit", op)
    if not isinstance(order, str) or order.lower() not in _EULER_ORDERS or order not in (order.lower(), order.upper()):
        raise ValueError("%s: say the order of the three angles, such as order='xyz' (about the fixed axes x, then y, "
                         "then z: R = Rz Ry Rx) or order='XYZ' (about the axes that turn along: R = Rx Ry Rz), got %r"
                         % (op, order))


def _unused(layout, op, **given):
    """書き方に関係の無い指定を黙って捨てない。"""
    for name, value in given.items():
        if value is not None:
            raise ValueError("%s: %s has no meaning for layout=%r" % (op, name, layout))


# --------------------------------------------------------------------------- #
# 姿勢 1 つ
# --------------------------------------------------------------------------- #
def frame_pose(value, *, of=None, seen_from=None, layout=None, unit=None, quaternion=None, order=None, angle_unit=None,
               covariance=None, covariance_axes=None, sd_axis_length=None, sd_axis_deg=None, time=None,
               rotation_tol=1e-4):
    """姿勢を 1 つ、どの座標をどこから見た物か・書き方・単位を言って、決まった形の辞書にする。

    ``of`` を ``seen_from`` から見た姿勢: 行列は ``p_seen_from = T @ p_of``。どちらの名前も省けない。

    ``layout``(省けない)と ``value``:

    * ``"matrix"`` — 4×4。``hand_eye_calibration`` の答え(カメラ → 手先)は ``of="camera", seen_from="hand"``。
      3×3 の部分は直交と行列式 +1 を ``rotation_tol`` まで確かめる
    * ``"rotation_translation"`` — ``(R, t)``・``(R, t, 残差)``(``solve_pnp``)・``R`` と ``t`` を持つ辞書や物
      (``find_surface_pose``・``CameraModel``)。どれも物(世界)の点をカメラの座標へ写すので ``seen_from`` がカメラ。
      ``found=False`` の答えは断る
    * ``"translation_euler"`` / ``"euler_translation"`` — 6 要素。``order`` と ``angle_unit`` も要る。``pose_compose`` の
      仲間は ``"translation_euler"``、``hom_mat3d_to_pose`` は ``"euler_translation"``(どちらも ``order="xyz"``、rad)
    * ``"translation_quaternion"`` / ``"quaternion_translation"`` — 7 要素。``quaternion="wxyz"``(Fullseye・MuJoCo)か
      ``"xyzw"``(ROS・scipy)も要る
    * ``"translation_rotvec"`` / ``"rotvec_translation"`` — 6 要素。``angle_unit`` も要る。``pose_graph`` は後の方(rad)

    ``unit``: ``"m"`` ``"cm"`` ``"mm"`` ``"um"``。``time``: 秒。動く座標だけに書く。

    誤差は 2 通りで言える。言わなければ**不明**(0 ではない):

    * ``sd_axis_length``(``unit`` の長さ)と ``sd_axis_deg``(度) — **1 軸あたり**の標準偏差。数 1 つ(3 軸に同じ)か
      3 つ(``seen_from`` の x, y, z)。2 つとも書く。誤差が無いなら両方に 0
    * ``covariance`` 6×6 — (x, y, z, 回転ベクトル x, y, z)、長さは ``unit``、角は rad。``covariance_axes`` に
      ``"seen_from"`` か ``"of"``(どちらの座標の軸で書いたか)も要る

    よその名前との対応(どれも「``of`` の点を ``seen_from`` の座標へ写す」): OpenCV ``R_gripper2base`` は
    ``of="gripper", seen_from="base"``、``R_target2cam`` と ``solvePnP`` の答えは ``of="target", seen_from="camera"``、
    ``R_cam2gripper`` は ``of="camera", seen_from="gripper"``。HALCON の ``tool_in_base_pose`` は
    ``of="tool", seen_from="base"``(「A In B」の A が ``of``)。ROS は parent = ``seen_from``、child = ``of``。

    返り値: ``{kind, of, seen_from, unit, matrix (4,4), covariance (6,6) か None, time}``。共分散は ``seen_from`` の軸に直してある。

    Example::

        hand_eye = frame_pose(X, of="camera", seen_from="hand", layout="matrix", unit="mm", sd_axis_length=0.3,
                              sd_axis_deg=0.05)
    """
    op = "frame_pose"
    of, seen_from = _name(of, "of", op), _name(seen_from, "seen_from", op)
    if of == seen_from:
        raise ValueError("%s: of and seen_from are both %r" % (op, of))
    _choice(layout, LAYOUTS, "layout", op, "; the numbers alone do not tell the order")
    _choice(unit, tuple(UNITS), "unit", op)
    rotation_tol = float(_numbers(rotation_tol, (), "rotation_tol", op))
    if not 0.0 <= rotation_tol < 0.1:
        raise ValueError("%s: rotation_tol must be from 0 to 0.1, got %r" % (op, rotation_tol))

    if layout == "matrix":
        _unused(layout, op, quaternion=quaternion, order=order, angle_unit=angle_unit)
        M = _numbers(value, (4, 4), "value", op)
        if np.abs(M[3] - [0.0, 0.0, 0.0, 1.0]).max() > 1e-9:
            raise ValueError("%s: the last row of the matrix must be 0 0 0 1, got %s (is it transposed?)" % (op, M[3]))
        R, t = M[:3, :3], M[:3, 3]
    elif layout == "rotation_translation":
        _unused(layout, op, quaternion=quaternion, order=order, angle_unit=angle_unit)
        if isinstance(value, dict):
            if value.get("found") is False:
                raise ValueError("%s: the pose was not found (%s), so it has no place in a chain"
                                 % (op, value.get("reason", "")))
            if "R" not in value or "t" not in value:
                raise ValueError("%s: the dict needs 'R' and 't'" % op)
            R, t = value["R"], value["t"]
        elif hasattr(value, "R") and hasattr(value, "t"):
            own = getattr(value, "unit", None)
            if own is not None and own != unit:
                raise ValueError("%s: the camera says its unit is %r, not %r" % (op, own, unit))
            R, t = value.R, value.t
        elif isinstance(value, (tuple, list)) and len(value) in (2, 3):
            R, t = value[0], value[1]
        else:
            raise ValueError("%s: value must be (R, t), or have R and t" % op)
        R = _numbers(R, (3, 3), "R", op)
        t = _numbers(np.ravel(t), (3,), "t", op)
    else:
        first, second = layout.split("_")
        turn = second if first == "translation" else first
        n = 4 if turn == "quaternion" else 3
        v = _numbers(value, (3 + n,), "value", op)
        t, r = (v[:3], v[3:]) if first == "translation" else (v[n:], v[:n])
        if turn == "quaternion":
            _unused(layout, op, order=order, angle_unit=angle_unit)
            _choice(quaternion, ("wxyz", "xyzw"), "quaternion", op,
                    " (Fullseye and MuJoCo write w first, ROS and scipy write w last)")
            size = float(np.linalg.norm(r))
            if abs(size - 1.0) > rotation_tol:
                raise ValueError("%s: the quaternion has the length %.6g, not 1" % (op, size))
            R = Rotation.from_quat(np.roll(r, -1) if quaternion == "wxyz" else r).as_matrix()
        elif turn == "euler":
            _unused(layout, op, quaternion=quaternion)
            _euler_args(order, angle_unit, op)
            R = Rotation.from_euler(order, r, degrees=angle_unit == "deg").as_matrix()
        else:
            _unused(layout, op, quaternion=quaternion, order=order)
            _choice(angle_unit, ("deg", "rad"), "angle_unit", op)
            R = Rotation.from_rotvec(r, degrees=angle_unit == "deg").as_matrix()
    R = _rotation(R, rotation_tol, op)

    if covariance is not None:
        if sd_axis_length is not None or sd_axis_deg is not None:
            raise ValueError("%s: give covariance, or sd_axis_length and sd_axis_deg, not both" % op)
        _choice(covariance_axes, ("seen_from", "of"), "covariance_axes", op)
        C = _covariance(covariance, op)
        if covariance_axes == "of":
            J = np.kron(np.eye(2), R)
            C = J @ C @ J.T
    else:
        _unused("no covariance", op, covariance_axes=covariance_axes)
        C = None
        if (sd_axis_length is None) != (sd_axis_deg is None):
            raise ValueError("%s: give both sd_axis_length and sd_axis_deg (0 when there is no error); an error that is "
                             "left out is unknown, not zero" % op)
        if sd_axis_length is not None:
            sd = np.concatenate([_numbers(np.repeat(v, 3) if np.ndim(v) == 0 else v, (3,), what, op) for v, what in
                                 ((sd_axis_length, "sd_axis_length"), (sd_axis_deg, "sd_axis_deg"))])
            if np.any(sd < 0):
                raise ValueError("%s: sd_axis_length and sd_axis_deg must be >= 0" % op)
            sd[3:] = np.radians(sd[3:])
            C = np.diag(sd ** 2)
    if time is not None:
        time = float(_numbers(time, (), "time", op))
    return {"kind": "frame_pose", "of": of, "seen_from": seen_from, "unit": unit, "matrix": _rigid(R, t),
            "covariance": C, "time": time}


def _pose_values(p, op):
    """保存表の数値を検査して配列に戻す / Restore and validate arrays from a saved table."""
    T, C = p["matrix"], p["covariance"]
    if type(T) is list:
        T = _numbers(T, (4, 4), "matrix", op)
        if not np.array_equal(T[3], [0.0, 0.0, 0.0, 1.0]):
            raise ValueError("%s: the last row of the matrix must be 0 0 0 1" % op)
        _rotation(T[:3, :3], 1e-9, op)
    if type(C) is list:
        C = _covariance(C, op, repair=False)
    return T, C


def _check_pose(p, op):
    if not isinstance(p, dict) or p.get("kind") != "frame_pose":
        raise ValueError("%s: needs poses made by frame_pose (they say their frames, layout and unit), got %s"
                         % (op, type(p).__name__))
    if type(p["matrix"]) is list or type(p["covariance"]) is list:
        T, C = _pose_values(p, op)
        return {**p, "matrix": T, "covariance": C}
    return p


#: 特異な所からの角 [rad]。単精度で持った回転(丸め 6e-8 の数)でも、これより外なら本当に離れている
_LOCKED = 5e-7


def _euler_sd(k, angles, C):
    """固定の軸 ``k`` の順の角 3 つの標準偏差 [度](1 次)。回転ベクトルの誤差 = 角の変化 × それぞれの軸の向き。"""
    axes, turn = np.empty((3, 3)), np.eye(3)
    for i in (2, 1, 0):                                       # 後から掛けた回転だけが、前の軸の向きを変える
        axes[:, i] = turn[:, "xyz".index(k[i])]
        turn = turn @ Rotation.from_euler(k[i], angles[i]).as_matrix()
    J = np.linalg.inv(axes)
    return np.degrees(np.sqrt(np.maximum(np.diag(J @ C[3:, 3:] @ J.T), 0.0)))


def frame_pose_as(pose, layout=None, *, unit=None, quaternion=None, order=None, angle_unit=None):
    """姿勢の辞書を、よその書き方(行列・四元数・6 要素)の数に書き出す。

    ``frame_pose`` の逆。``layout``・``unit``・``quaternion``・``order``・``angle_unit`` の意味も同じで、要る物は必ず言う。
    返り値は ``"matrix"`` が (4,4)、``"rotation_translation"`` が ``(R, t)``、ほかは 6 か 7 個の数。
    保存した姿勢表も可。 / Accepts pose tables restored by ``load_json``.

    四元数は w ≥ 0 の側で返す。角 3 つの書き方では、真ん中の角が特異な所(``xyz`` なら ±90°)だと残りの 2 つが決まらないので断る。
    断るのは特異な所から 5e-7 rad(0.00003°)以内だけ: 単精度の丸めでもそれだけずれるので、残りの 2 つは丸めを読んだ数になる。
    その外でも、近いほど最初と最後の角は姿勢の誤差に敏感になる(誤差 ÷ 特異な所からの角)。共分散のある姿勢で、その標準偏差が
    10° を超える時は ``RuntimeWarning``。3 つを合わせた向きは、その時も正しい。
    """
    op = "frame_pose_as"
    pose = _check_pose(pose, op)
    _choice(layout, LAYOUTS, "layout", op)
    _choice(unit, tuple(UNITS), "unit", op)
    R, t = pose["matrix"][:3, :3], pose["matrix"][:3, 3] * (UNITS[pose["unit"]] / UNITS[unit])
    if layout in ("matrix", "rotation_translation"):
        _unused(layout, op, quaternion=quaternion, order=order, angle_unit=angle_unit)
        return _rigid(R, t) if layout == "matrix" else (R.copy(), t.copy())
    first, second = layout.split("_")
    turn = second if first == "translation" else first
    rot = Rotation.from_matrix(R)
    if turn == "quaternion":
        _unused(layout, op, order=order, angle_unit=angle_unit)
        _choice(quaternion, ("wxyz", "xyzw"), "quaternion", op)
        q = rot.as_quat()
        q = -q if q[3] < 0 else q
        r = np.roll(q, 1) if quaternion == "wxyz" else q
    elif turn == "euler":
        _unused(layout, op, quaternion=quaternion)
        _euler_args(order, angle_unit, op)
        k = order.lower()
        if order.isupper():                                   # 動く軸の xyz = 固定の軸の zyx
            k = k[::-1]
        a, _, c = ("xyz".index(x) for x in k)
        # 特異な所からの角の sin。R[c, a] は ±1 に近いと 2 乗でしか動かないので、同じ行の残りの 2 つから取る
        away = float(np.linalg.norm(np.delete(R[c], a)))
        if away < _LOCKED:
            raise ValueError("%s: at this pose the first and the last angle of order=%r are not determined "
                             "(gimbal lock, %.2g rad away); use a quaternion or a matrix" % (op, order, away))
        r = rot.as_euler(order, degrees=angle_unit == "deg")
        if pose.get("covariance") is not None and away < 0.1:
            sd = _euler_sd(k, rot.as_euler(k), pose["covariance"])
            if max(sd[0], sd[2]) > 10.0:
                warnings.warn("%s: this pose is %.2g deg from the gimbal lock of order=%r, so its error makes the first and "
                              "the last angle uncertain by %.3g deg (standard deviation); only the three together are right. "
                              "A quaternion or a matrix has no such place"
                              % (op, np.degrees(np.arcsin(min(away, 1.0))), order, max(sd[0], sd[2])),
                              RuntimeWarning, stacklevel=2)
    else:
        _unused(layout, op, quaternion=quaternion, order=order)
        _choice(angle_unit, ("deg", "rad"), "angle_unit", op)
        r = rot.as_rotvec(degrees=angle_unit == "deg")
    return np.concatenate([t, r] if first == "translation" else [r, t])


# --------------------------------------------------------------------------- #
# 木
# --------------------------------------------------------------------------- #
def _sample(p, unit, flip):
    """姿勢 1 つを、木の単位と、つなぎの向きにそろえる。"""
    k = UNITS[p["unit"]] / UNITS[unit]
    T, C = p["matrix"].copy(), p["covariance"]
    T[:3, 3] *= k
    if C is not None:
        s = np.repeat([k, 1.0], 3)
        C = C * np.outer(s, s)
    if flip:
        if C is not None:
            J = _inverse_jacobian(T)
            C = J @ C @ J.T
        T = _inverse(T)
    return {"matrix": T, "covariance": C, "time": p["time"]}


def _difference(A, B):
    """2 つの姿勢の食い違い: 原点の距離と回転の角 [deg]。"""
    turn = Rotation.from_matrix(A[:3, :3].T @ B[:3, :3]).magnitude()
    return float(np.linalg.norm(A[:3, 3] - B[:3, 3])), float(np.degrees(turn))


def _same_place(A, B):
    """丸めの差だけか。"""
    length, deg = _difference(A, B)
    return length <= 1e-9 * max(1.0, float(np.linalg.norm(A[:3, 3]))) and deg <= 1e-6


def _same_error(C, D, reach):
    """2 つの共分散が、丸めの差だけか。成分の大きさは標準偏差の積で量る(0 の成分に出る丸めを差と読まない)。

    向きを逆にすると、角の誤差 × 距離 ``reach`` が位置に入って打ち消し合い、その大きさの丸めが残る。
    """
    d = np.sqrt(np.maximum(np.maximum(np.diag(C), np.diag(D)), 0.0))
    d = np.maximum(d, 1e-6 * np.repeat([d[:3].max(), d[3:].max()], 3))
    turned = np.r_[np.full(3, d[:3].max() + reach * d[3:].max()), np.full(3, d[3:].max())]
    return bool(np.all(np.abs(C - D) <= 1e-6 * np.outer(d, d) + 1e-12 * np.outer(turned, turned)))


def _path(links, start, goal):
    """start から goal までのつなぎの列 ``[(番号, 逆向きか)]``。無ければ ``None``。"""
    came, queue = {start: None}, [start]
    while queue:
        at = queue.pop(0)
        if at == goal:
            out = []
            while came[at] is not None:
                at, i, flip = came[at]
                out.append((i, flip))
            return out[::-1]
        for i, link in enumerate(links):
            for here, there, flip in ((link["seen_from"], link["of"], False), (link["of"], link["seen_from"], True)):
                if here == at and there not in came:
                    came[there] = (at, i, flip)
                    queue.append(there)
    return None


def _group(links, start):
    """start とつながっている座標の名前。"""
    seen, grew = {start}, True
    while grew:
        grew = False
        for link in links:
            ends = {link["of"], link["seen_from"]}
            if len(ends & seen) == 1:
                seen |= ends
                grew = True
    return seen


def frame_tree(poses, *, unit=None, root=None, max_gap=None, on_mismatch="refuse"):
    """姿勢の組を、名前でたどれる座標の木にまとめる。

    ``poses``: :func:`frame_pose` で作った姿勢の並び。``unit``: 木の長さの単位(省けない。姿勢ごとの単位から直す)。
    向きはどちらで渡してもよい(「カメラを手先から」と「手先をカメラから」は同じつなぎ)。
    保存した姿勢表も可。 / Accepts pose tables restored by ``load_json``.

    **動く座標**は、同じ組を ``time`` つきで 2 つ以上渡す。時刻は組ごとに全部違う事。その時は ``root``(動かない座標の名前、
    例 ``"base"``)も必ず言う。時刻の間は、``root`` に近い方の座標から見た遠い方の座標の、位置を直線・回転を球面で補間する。
    見る側で道すじが変わる(台から見て真っすぐな動きは、手先から見ると曲がる)ので、姿勢を渡す向きや順番では決めない。
    ``max_gap`` [秒] を超えて空いた所は :func:`frame_lookup` が補間を断る。

    木にならない時:

    * 同じ組を 2 回(時刻なし)入れて食い違う、または輪になる → ``on_mismatch="refuse"``(既定)は、食い違いの大きさを
      書いた ``ValueError``。``"report"`` は、後から来た方を道に使わず、``mismatches`` に
      ``{of, seen_from, through, length, deg}`` を入れて返す(平均はしない)。丸めの差で合う輪は食い違いに数えない
    * 同じ組で、同じ値(丸めの差だけ)なら 1 つにまとめる。ただし誤差は、言っている方を取る
    * つながっていない座標があってもよい。その間をたずねた時に :func:`frame_lookup` が断る

    返り値: ``{kind, unit, root, frames, links, mismatches, max_gap}``。``links`` は ``{of, seen_from, samples}`` の並び。

    Example::

        tree = frame_tree([base_hand, hand_camera, camera_part], unit="mm")
        part = frame_lookup(tree, of="part", seen_from="base")
    """
    op = "frame_tree"
    _choice(unit, tuple(UNITS), "unit", op)
    _choice(on_mismatch, ("refuse", "report"), "on_mismatch", op)
    if isinstance(poses, dict):
        poses = [poses]
    poses = [_check_pose(p, op) for p in poses]
    if not poses:
        raise ValueError("%s: needs at least one pose" % op)
    if root is not None:
        _name(root, "root", op)
    if max_gap is not None:
        max_gap = float(_numbers(max_gap, (), "max_gap", op))
        if max_gap <= 0:
            raise ValueError("%s: max_gap must be > 0 seconds" % op)

    groups, frames = {}, []
    for p in poses:
        a, b = p["of"], p["seen_from"]
        for x in (b, a):
            if x not in frames:
                frames.append(x)
        key = (a, b) if (a, b) in groups or (b, a) not in groups else (b, a)
        groups.setdefault(key, []).append(_sample(p, unit, key != (a, b)))

    links, mismatches = [], []

    def differs(of, seen_from, through, A, B, what):
        length, deg = _difference(A, B)
        if on_mismatch == "report" and _same_place(A, B):
            return
        if on_mismatch == "refuse":
            raise ValueError("%s: %s. The two answers for %r seen from %r differ by %.6g %s and %.6g deg. Leave one out, "
                             "or pass on_mismatch='report'" % (op, what, of, seen_from, length, unit, deg))
        mismatches.append({"of": of, "seen_from": seen_from, "through": through, "length": length, "deg": deg})

    for (of, seen_from), samples in groups.items():
        pair = "%r seen from %r" % (of, seen_from)
        timed = [s["time"] is not None for s in samples]
        if any(timed) and not all(timed):
            raise ValueError("%s: %s is given both with and without a time" % (op, pair))
        if all(timed):
            samples = sorted(samples, key=lambda s: s["time"])
            times = [s["time"] for s in samples]
            twice = [t for t, u in zip(times, times[1:]) if t == u]
            if twice:
                raise ValueError("%s: %s is given twice for the time %r" % (op, pair, twice[0]))
        else:
            keep = samples[0]
            for s in samples[1:]:
                if not _same_place(keep["matrix"], s["matrix"]):
                    differs(of, seen_from, [seen_from, of], keep["matrix"], s["matrix"], "%s is given twice" % pair)
                elif keep["covariance"] is None:
                    keep = s
                elif s["covariance"] is not None and not _same_error(
                        keep["covariance"], s["covariance"], float(np.linalg.norm(keep["matrix"][:3, 3]))):
                    raise ValueError("%s: %s is given twice with different errors" % (op, pair))
            samples = [keep]
        around = _path(links, seen_from, of)
        if around is not None:                                # 輪: 前からの道と比べる
            names = _names(links, around, seen_from)
            if any(len(links[i]["samples"]) > 1 or links[i]["samples"][0]["time"] is not None for i, _ in around) \
                    or len(samples) > 1 or samples[0]["time"] is not None:
                raise ValueError("%s: %s closes a loop through %s with moving frames; a tree has one way between two "
                                 "frames, so leave one pose out" % (op, pair, " - ".join(names)))
            T = np.eye(4)
            for i, flip in around:
                M = links[i]["samples"][0]["matrix"]
                T = T @ (_inverse(M) if flip else M)
            differs(of, seen_from, names, T, samples[0]["matrix"],
                    "%s closes a loop through %s, and a tree has one way between two frames" % (pair, " - ".join(names)))
            continue
        links.append({"of": of, "seen_from": seen_from, "samples": samples})
    if root is not None and root not in frames:
        raise ValueError("%s: no frame is called %r, the root; the poses have %s"
                         % (op, root, ", ".join(repr(f) for f in frames)))
    for link in links:                                        # 動くつなぎは、root に近い方から見た姿勢にそろえる
        if len(link["samples"]) < 2:
            continue
        pair = "%r and %r" % (link["of"], link["seen_from"])
        if root is None:
            raise ValueError("%s: %s move against each other. Say root, the frame that stands still (such as 'base'): "
                             "between the times the farther frame is moved straight as seen from the nearer one, and the "
                             "path depends on which one that is" % (op, pair))
        ways = [_path(links, root, link[k]) for k in ("of", "seen_from")]
        if ways[0] is None:
            raise ValueError("%s: %s move against each other, but are not connected to the root %r" % (op, pair, root))
        if len(ways[0]) < len(ways[1]):
            link["of"], link["seen_from"] = link["seen_from"], link["of"]
            link["samples"] = [_sample({**s, "unit": unit}, unit, True) for s in link["samples"]]
    return {"kind": "frame_tree", "unit": unit, "root": root, "frames": frames, "links": links, "mismatches": mismatches,
            "max_gap": max_gap}


def _names(links, path, start):
    out = [start]
    for i, flip in path:
        out.append(links[i]["seen_from" if flip else "of"])
    return out


def _at(link, time, max_gap, op):
    """つなぎの、時刻 time での姿勢と共分散と、補間した間隔 [秒](補間していなければ ``None``)。"""
    s = link["samples"]
    if s[0]["time"] is None:
        return (*_pose_values(s[0], op), None)
    pair = "%r seen from %r" % (link["of"], link["seen_from"])
    if time is None:
        raise ValueError("%s: %s moves (it has times), so say the time" % (op, pair))
    times = np.array([x["time"] for x in s])
    if not times[0] <= time <= times[-1]:
        far = times[0] - time if time < times[0] else time - times[-1]
        raise ValueError("%s: %s is known from %r to %r s; %r s is %.6g s outside, and poses are not extrapolated"
                         % (op, pair, float(times[0]), float(times[-1]), time, far))
    j = int(np.searchsorted(times, time))
    if times[j] == time:
        return (*_pose_values(s[j], op), None)
    a, b, gap = s[j - 1], s[j], float(times[j] - times[j - 1])
    if max_gap is not None and gap > max_gap:
        raise ValueError("%s: %s has no pose between %r and %r s; the gap of %.6g s is longer than max_gap %.6g s"
                         % (op, pair, a["time"], b["time"], gap, max_gap))
    u = (time - a["time"]) / gap
    A, CA = _pose_values(a, op)
    B, CB = _pose_values(b, op)
    pairR = Rotation.from_matrix(np.stack([A[:3, :3], B[:3, :3]]))
    if (pairR[0].inv() * pairR[1]).magnitude() > np.pi - 1e-6:
        raise ValueError("%s: %s turns by 180 deg between %r and %r s, so the way round is not determined; "
                         "give poses closer in time" % (op, pair, a["time"], b["time"]))
    R = Slerp([0.0, 1.0], pairR)(u).as_matrix()
    T = _rigid(R, (1 - u) * A[:3, 3] + u * B[:3, 3])
    # 前後の誤差が独立か同じかは分からない。同じ(一番大きい)場合の値を使う
    if CA is None or CB is None:
        return T, None, gap
    return T, (1 - u) * CA + u * CB, gap


def _sizes(C):
    """位置と回転の誤差の大きさ: sqrt(3 軸の分散の和)。回転は度。"""
    return float(np.sqrt(max(np.trace(C[:3, :3]), 0.0))), float(np.degrees(np.sqrt(max(np.trace(C[3:, 3:]), 0.0))))


def frame_lookup(tree, of=None, seen_from=None, time=None):
    """座標 ``of`` を座標 ``seen_from`` から見た姿勢を、木の道をたどって答える。誤差の合計と、一番効く姿勢も。

    ``time`` [秒]: 道に動く座標がある時は必ず言う。時刻の間は、木の ``root`` に近い方の座標から見て、位置は直線、
    回転は球面で補間する。範囲の外は断る(推し量らない)。
    保存した木の表も可。 / Accepts trees restored by ``load_json``.

    返り値は :func:`frame_pose` と同じ辞書(そのまま別の木に入れられる)に、次を足した物:

    * ``path`` — たどった座標の名前(``seen_from`` から ``of`` へ)
    * ``covariance`` — 6×6(``seen_from`` の軸、(x, y, z, 回転ベクトル)、角は rad)。**道に誤差の分からない姿勢が
      1 つでもあれば** ``None``
    * ``sd_total_length``・``sd_total_deg`` — 位置(木の単位)と向き(度)の誤差の大きさ = **3 軸の合計**(分散の和の平方根)。
      **1 軸あたり**は ``sd_axis_length``(3,)・``sd_axis_deg``(3,)で、:func:`frame_pose` の同じ名前の引数と同じ物。
      分からなければ ``None``
    * ``unknown_links`` — 誤差の分からない姿勢の名前 ``(of, seen_from)`` の並び
    * ``known_covariance``・``known_sd_total_length``・``known_sd_total_deg`` — 分かっている分だけの合計。全体の誤差ではない
    * ``by_link`` — 姿勢ごとの効き ``{of, seen_from, sd_total_length, sd_total_deg}``。``sd_total_length`` には、その姿勢の傾きが先の長さで
      広がった分も入る
    * ``main_link_length``・``main_link_deg`` — 位置と向きに一番効く姿勢 ``(of, seen_from)``。不明があれば ``None``
    * ``note`` — 注意(無ければ空)

    誤差は 1 次の伝播で、姿勢ごとの誤差は互いに独立とみなす。同じ校正から出た 2 つの姿勢のように関係がある時は合わない。
    つながっていない座標・知らない名前は ``ValueError``。
    """
    op = "frame_lookup"
    if not isinstance(tree, dict) or tree.get("kind") != "frame_tree":
        raise ValueError("%s: needs a tree made by frame_tree" % op)
    of, seen_from = _name(of, "of", op), _name(seen_from, "seen_from", op)
    for x in (of, seen_from):
        if x not in tree["frames"]:
            raise ValueError("%s: no frame is called %r; the tree has %s"
                             % (op, x, ", ".join(repr(f) for f in tree["frames"])))
    if time is not None:
        time = float(_numbers(time, (), "time", op))
    links = tree["links"]
    path = _path(links, seen_from, of)
    if path is None:
        raise ValueError("%s: %r and %r are not connected: %r is with %s. Add a pose between the two groups"
                         % (op, of, seen_from, of, sorted(_group(links, of) - {of})))

    steps, notes = [], []
    for i, flip in path:
        T, C, gap = _at(links[i], time, tree["max_gap"], op)
        if gap is not None and tree["max_gap"] is None:
            notes.append("%r seen from %r is interpolated over a gap of %.6g s; how far the motion left the straight way "
                         "in between is not in the error (max_gap sets a limit)"
                         % (links[i]["of"], links[i]["seen_from"], gap))
        if flip:
            if C is not None:
                J = _inverse_jacobian(T)
                C = J @ C @ J.T
            T = _inverse(T)
        steps.append((links[i], T, C))
    total = np.eye(4)
    for _, T, _ in steps:
        total = total @ T

    known, unknown, by_link, before, wide = np.zeros((6, 6)), [], [], np.eye(4), False
    for link, T, C in steps:
        who = (link["of"], link["seen_from"])
        here = before @ T
        if C is None:
            unknown.append(who)
            by_link.append({"of": who[0], "seen_from": who[1], "sd_total_length": None, "sd_total_deg": None})
        else:
            # つなぎの先の原点から答えの原点までの腕の長さだけ、傾きが位置の誤差になる
            J, R = np.zeros((6, 6)), before[:3, :3]
            J[:3, :3] = J[3:, 3:] = R
            J[:3, 3:] = -_hat(total[:3, 3] - here[:3, 3]) @ R
            part = J @ C @ J.T
            known += part
            length, deg = _sizes(part)
            wide |= deg > 10.0
            by_link.append({"of": who[0], "seen_from": who[1], "sd_total_length": length, "sd_total_deg": deg})
        before = here
    known = _no_negative(0.5 * (known + known.T))             # 逆向きの打ち消しで残る丸め
    k_length, k_deg = _sizes(known)

    def largest(key):
        rows = [r for r in by_link if r[key]]
        if unknown or not rows:
            return None
        best = max(rows, key=lambda r: r[key])
        return best["of"], best["seen_from"]

    if unknown:
        notes.append("the error of %s is unknown, so the total is unknown; known_* holds only the rest"
                     % ", ".join("%r seen from %r" % u for u in unknown))
    if wide:
        notes.append("an angle error above 10 deg is too large for this first-order sum; expect it to be off")
    if tree["mismatches"]:
        notes.append("the tree was made from poses that disagree (see its mismatches); that is not part of the error")
    ok = not unknown
    axis = np.sqrt(np.maximum(np.diag(known), 0.0))
    return {"kind": "frame_pose", "of": of, "seen_from": seen_from, "unit": tree["unit"], "matrix": total,
            "covariance": known.copy() if ok else None, "time": time, "path": _names(links, path, seen_from),
            "sd_total_length": k_length if ok else None, "sd_total_deg": k_deg if ok else None,
            "sd_axis_length": axis[:3] if ok else None, "sd_axis_deg": np.degrees(axis[3:]) if ok else None,
            "unknown_links": unknown, "known_covariance": known, "known_sd_total_length": k_length,
            "known_sd_total_deg": k_deg,
            "by_link": by_link, "main_link_length": largest("sd_total_length"), "main_link_deg": largest("sd_total_deg"),
            "note": ". ".join(notes)}
