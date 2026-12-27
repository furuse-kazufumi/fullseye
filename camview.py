# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""camview — カメラ 1 個の型と、カメラの目で見た 2-D と 3-D の往復 / one camera type, and 2-D <-> 3-D through it.

座標の決まり / conventions (この 1 か所にまとめる):

* **画素 / pixels**: ``uv`` は (列 u, 行 v)。画素 ``(row=r, col=c)`` の**中心**が ``(u, v) = (c, r)``(:mod:`camera` と同じ。
  0.5 を足さない)。画像の範囲は ``-0.5 <= u < W - 0.5``。中心が ``c + 0.5`` の流儀の K は ``pixel_center="half"`` と言えば直す。
* **カメラの軸 / camera axes** (``axes``):
  ``"opencv"`` x 右・y 下・z 前 / ``"opengl"`` x 右・y 上・z 後ろ(-z を見る)/ ``"ros"`` x 前・y 左・z 上(REP 103 の body の軸)。
  ROS の *optical* の軸は ``"opencv"`` と同じ。
* **姿勢の向き / direction**: ``"world_to_camera"`` は ``X_cam = P X_world``、``"camera_to_world"`` はその逆
  (最後の列がカメラの位置)。
* **深さ / depth**: 視線に沿った長さではなく、光軸の向きの距離 z(前が正)。視線の長さは ``range`` と呼ぶ。
* **長さの単位**: K は画素、姿勢・点・深さは世界の単位。m か mm かは推測しない。``unit`` に書けば答えに載る。

姿勢を渡すのに ``axes`` と ``direction`` を言わない呼び出しは断る。4x4 の数字だけからは、どの決まりかは分からない。
どれか分からない時は、対応する点と画素の組を :func:`camera_convention_find` に渡せば、合う決まりが分かる。
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass, field

import numpy as np

import camera
from geometry_validation import check_rotation

__all__ = [
    "CameraModel", "camera_model", "camera_pose_convert", "camera_convention_find", "camera_conventions",
    "CAMERA_AXES", "POSE_DIRECTIONS", "view_points_to_pixels", "view_render",
    "view_pixels_to_rays", "view_pixels_to_points", "view_ray_hits", "view_region_to_points", "view_box_to_floor",
    "view_visible_points", "view_carry_to_points", "view_carry_to_faces", "view_carry_to_image", "view_visible_share",
    "view_point_uncertainty",
]

#: 軸の名前 -> その軸の座標を OpenCV の軸(x 右・y 下・z 前)へ移す回転。
CAMERA_AXES = {
    "opencv": np.eye(3),
    "opengl": np.diag([1.0, -1.0, -1.0]),
    "ros": np.array([[0.0, -1.0, 0.0], [0.0, 0.0, -1.0], [1.0, 0.0, 0.0]]),
}
POSE_DIRECTIONS = ("world_to_camera", "camera_to_world")


# --------------------------------------------------------------------------- #
# A. 型と決まり / the camera type and the conventions                          #
# --------------------------------------------------------------------------- #
def _choice(value, allowed, name, op):
    if value is None:
        raise ValueError("%s: %s is required — say one of %s. The numbers of a pose do not tell its convention "
                         "(camera_convention_find can, from points and their pixels)" % (op, name, ", ".join(allowed)))
    if not isinstance(value, str) or value not in allowed:
        raise ValueError("%s: %s must be one of %s, got %r" % (op, name, ", ".join(allowed), value))
    return value


def _rigid(pose, op) -> np.ndarray:
    """4x4 / 3x4 / ``(R, t)`` -> 4x4 の回転と移動。鏡映・拡大・最後の行の崩れは断る。"""
    if isinstance(pose, (tuple, list)) and len(pose) == 2 and np.shape(pose[0]) == (3, 3):
        R, t = np.asarray(pose[0], np.float64), np.asarray(pose[1], np.float64).ravel()
        if t.size != 3:
            raise ValueError("%s: pose as (R, t) needs t with 3 numbers" % op)
        T = np.eye(4)
        T[:3, :3], T[:3, 3] = R, t
    else:
        A = np.asarray(pose, np.float64)
        if A.shape not in ((4, 4), (3, 4)):
            raise ValueError("%s: pose must be 4x4, 3x4 or (R, t), got shape %r" % (op, A.shape))
        T = np.eye(4)
        T[:A.shape[0]] = A
    if not np.isfinite(T).all():
        raise ValueError("%s: pose contains NaN or Inf" % op)
    if not np.allclose(T[3], [0, 0, 0, 1], atol=1e-9):
        raise ValueError("%s: the last row of pose must be 0 0 0 1 (is the matrix transposed?)" % op)
    T[:3, :3] = check_rotation(T[:3, :3], op, proper=True)
    return T


def _inv(T):
    out = np.eye(4)
    out[:3, :3] = T[:3, :3].T
    out[:3, 3] = -T[:3, :3].T @ T[:3, 3]
    return out


def camera_pose_convert(pose, from_axes=None, from_direction=None, to_axes="opencv", to_direction="world_to_camera"):
    """カメラの姿勢 (4,4) を、ある決まりから別の決まりへ書き換える。

    ``from_axes`` / ``to_axes``: ``"opencv"``・``"opengl"``・``"ros"``(モジュールの説明を参照)。
    ``from_direction`` / ``to_direction``: ``"world_to_camera"``・``"camera_to_world"``。
    元の決まり 2 つは必ず言う(省くと ``ValueError``)。鏡映を含む行列は回転ではないので断る。
    世界の座標系には触れない: 世界の上下や左右を変えるものではない。
    """
    op = "camera_pose_convert"
    a = _choice(from_axes, tuple(CAMERA_AXES), "from_axes", op)
    d = _choice(from_direction, POSE_DIRECTIONS, "from_direction", op)
    b = _choice(to_axes, tuple(CAMERA_AXES), "to_axes", op)
    e = _choice(to_direction, POSE_DIRECTIONS, "to_direction", op)
    T = _rigid(pose, op)
    if d == "camera_to_world":
        T = _inv(T)
    S = np.eye(4)
    S[:3, :3] = CAMERA_AXES[b].T @ CAMERA_AXES[a]            # a の軸 -> OpenCV -> b の軸
    T = S @ T
    return _inv(T) if e == "camera_to_world" else T


@dataclass(frozen=True)
class CameraModel:
    """カメラ 1 個: K・ゆがみ・画像の大きさ・姿勢。中では必ず OpenCV の軸・world→camera で持つ。

    :func:`camera_model` で作る(姿勢の決まりを言わせるため)。``R``, ``t``: ``X_cam = R X_world + t``。``dist`` は
    ``[k1, k2, p1, p2, k3]`` か None。``given`` は、渡された時の決まり。
    """

    K: np.ndarray
    width: int
    height: int
    R: np.ndarray
    t: np.ndarray
    dist: np.ndarray | None = None
    unit: str | None = None
    given: dict = field(default_factory=dict)

    @property
    def center(self) -> np.ndarray:
        """カメラの位置(世界) / camera position in the world."""
        return -self.R.T @ self.t

    @property
    def forward(self) -> np.ndarray:
        """光軸の向き(世界の単位ベクトル) / viewing direction in the world."""
        return self.R[2].copy()

    @property
    def shape(self) -> tuple:
        return self.height, self.width

    def pose(self, axes=None, direction=None) -> np.ndarray:
        """この決まりで書いた姿勢 (4,4)。``axes`` と ``direction`` は必ず言う。"""
        return camera_pose_convert((self.R, self.t), "opencv", "world_to_camera",
                                   _choice(axes, tuple(CAMERA_AXES), "axes", "CameraModel.pose"),
                                   _choice(direction, POSE_DIRECTIONS, "direction", "CameraModel.pose"))


def camera_model(K, size, pose=None, *, axes=None, direction=None, dist=None, pixel_center="integer", unit=None):
    """カメラ 1 個を、内部行列・画像の大きさ・姿勢とその決まり・レンズのゆがみから作る。

    ``K`` (3,3) [画素]、``size = (width, height)``、``pose`` = 4x4・3x4・``(R, t)``。姿勢を渡す時は ``axes``
    (``"opencv"`` / ``"opengl"`` / ``"ros"``)と ``direction``(``"world_to_camera"`` / ``"camera_to_world"``)を必ず言う。
    言わない姿勢は推測せず断る。``pose=None`` はカメラの系 = 世界(OpenCV の軸: x 右・y 下・z 前)。
    ``dist = [k1, k2, p1, p2(, k3)]``(OpenCV の順、:func:`camera.distort_points` と同じ式)。
    ``pixel_center="half"``: 画素の中心を ``c + 0.5`` と数える K(COLMAP・OpenGL の流儀)。cx, cy から 0.5 を引いて持つ。
    ``unit``: 世界の長さの単位の名前(``"m"``, ``"mm"``)。計算には使わず、答えに載せる。

    返り値は :class:`CameraModel`。
    """
    op = "camera_model"
    A = np.array(K, np.float64)
    if A.shape != (3, 3) or not np.isfinite(A).all():
        raise ValueError("%s: K must be a finite 3x3 matrix, got shape %r" % (op, A.shape))
    if not (A[0, 0] > 0 and A[1, 1] > 0):
        raise ValueError("%s: fx and fy must be > 0, got %g and %g (a negative focal length hides an axis flip; "
                         "say axes='opengl' instead)" % (op, A[0, 0], A[1, 1]))
    if A[1, 0] != 0 or not np.array_equal(A[2], [0, 0, 1]):
        raise ValueError("%s: K must be [[fx, s, cx], [0, fy, cy], [0, 0, 1]] (is it transposed?)" % op)
    try:
        w, h = size
        ok = int(w) == w and int(h) == h and w > 0 and h > 0
    except (TypeError, ValueError):
        ok = False
    if not ok:
        raise ValueError("%s: size must be (width, height) in whole pixels, got %r" % (op, size))
    if _choice(pixel_center, ("integer", "half"), "pixel_center", op) == "half":
        A[0, 2] -= 0.5
        A[1, 2] -= 0.5
    if pose is None:
        if axes is not None or direction is not None:
            raise ValueError("%s: axes / direction given without a pose" % op)
        T = np.eye(4)
    else:
        T = camera_pose_convert(pose, _choice(axes, tuple(CAMERA_AXES), "axes", op),
                                _choice(direction, POSE_DIRECTIONS, "direction", op))
    d = None
    if dist is not None:
        d = np.asarray(dist, np.float64).ravel()
        if d.size not in (4, 5) or not np.isfinite(d).all():
            raise ValueError("%s: dist must be [k1, k2, p1, p2] or [k1, k2, p1, p2, k3], finite" % op)
        d = np.append(d, 0.0)[:5] if d.any() else None
    if unit is not None and not isinstance(unit, str):
        raise ValueError("%s: unit must be a name such as 'm' or 'mm'" % op)
    for a in (A, T, d):
        if a is not None:
            a.setflags(write=False)
    return CameraModel(A, int(w), int(h), T[:3, :3], T[:3, 3], d, unit,
                       {"axes": axes, "direction": direction, "pixel_center": pixel_center})


def _need_cam(cam, op) -> CameraModel:
    if not isinstance(cam, CameraModel):
        raise ValueError("%s: the camera must come from camera_model(K, size, pose, axes=..., direction=...), got %s"
                         % (op, type(cam).__name__))
    return cam


def camera_convention_find(pose, K, points, uv, *, dist=None, tol_px=2.0) -> dict:
    """姿勢の数字がどの決まりかを、点と画素の組から見つける。

    ``points`` (N,3) 世界の点と、それが写っている画素 ``uv`` (N,2)(列, 行)を渡す。3 組の軸 × 2 つの向きの 6 通りで
    写し、ずれの中央値を比べる。返り値: ``axes``・``direction``(決まらなければ None)、``error_px``、``table``(6 通り、
    ずれの小さい順。点が後ろへ回る決まりは ``inf``)、``swapped``(画素が (行, 列) の順だった時 True)、``reason``。
    2 つ以上が ``tol_px`` に入る時は選ばず None にし、その名前を ``reason`` に書く。
    """
    op = "camera_convention_find"
    P, Q = camera._pts3(points), camera._pts2(uv)
    if len(P) != len(Q) or len(P) < 3:
        raise ValueError("%s: needs at least 3 points and as many pixels, got %d and %d" % (op, len(P), len(Q)))
    rows = []
    for sw in (False, True):
        for a in CAMERA_AXES:
            for d in POSE_DIRECTIONS:
                T = camera_pose_convert(pose, a, d)
                z = P @ T[2, :3] + T[2, 3]
                e = np.inf
                if (z > 0).all():
                    q = camera.project_points(P, K, T[:3, :3], T[:3, 3])[0]
                    if dist is not None:
                        q = camera.distort_points(q, K, dist)
                    e = float(np.median(np.hypot(*(q - (Q[:, ::-1] if sw else Q)).T)))
                rows.append({"axes": a, "direction": d, "swapped": sw, "error_px": e})
    rows.sort(key=lambda r: r["error_px"])
    good = [r for r in rows if r["error_px"] <= tol_px]
    out = {"axes": None, "direction": None, "swapped": None, "error_px": rows[0]["error_px"], "table": rows, "reason": ""}
    if len(good) == 1:
        out.update({k: good[0][k] for k in ("axes", "direction", "swapped")})
    elif good:
        out["reason"] = "more than one convention fits: " + "; ".join(
            "%(axes)s %(direction)s%(s)s" % {**r, "s": " (row, col)" if r["swapped"] else ""} for r in good)
    else:
        out["reason"] = "no convention fits within %g px (best: %s %s, %.3g px)" % (
            tol_px, rows[0]["axes"], rows[0]["direction"], rows[0]["error_px"])
    return out


#: 今ある関数の決まり。``tests/test_camview.py`` が、実際に点を写して 1 行ずつ確かめる(手で書いた値のままにしない)。
#: (関数, 軸, 向き, 画素の順, 深さ・後ろの点・注意)
_CONVENTIONS = (
    ("camera.project_points", "opencv", "world_to_camera", "uv", "returns z; points behind keep a pixel, z < 0"),
    ("bundle3d.project", "opencv", "world_to_camera", "uv", "rotation vector; points behind are not marked"),
    ("calib.project_3d_point", "opencv", "world_to_camera", "row_col", "points behind are not marked"),
    ("cadmap.cad_surface_to_pixel", "opencv", "world_to_camera", "uv", "in_front, in_image, occluded"),
    ("render3d.points_render", "opencv", "world_to_camera", "uv", "projection='perspective'; colour only"),
    ("match3d.render_point_depth", "opencv", "world_to_camera", "uv", "depth image"),
    ("visualhull.synthesize_silhouette", "opencv", "world_to_camera", "uv", "silhouette"),
    ("terrain.heightmap_depth_camera", "opencv", "world_to_camera", "uv", "depth image"),
    ("render3d.look_at", "opengl", "world_to_camera", "uv", "makes a pose"),
    ("visualhull.carve_look_at", "opencv", "world_to_camera", "uv", "makes a pose"),
    ("render3d.render_mesh", "opengl", "world_to_camera", "uv", "depth image, z > 0 in front"),
    ("render_shadow.unproject_to_world", "opengl", "world_to_camera", "uv", "depth image to world points"),
    ("driveworld.world_project_points", "opengl", "world_to_camera", "uv", "NaN behind"),
    ("driveworld.world_camera", "opengl", "world_to_camera", "uv", "colour, label, depth, face"),
    ("gsplatnp.gs_render", "opengl", "world_to_camera", "uv", "colour, label, depth"),
    ("balltrack.reproject", "opengl", "world_to_camera", "uv", "NaN behind"),
    ("annotate3d.annotate3d_project", "opengl", "world_to_camera", "uv", "visibility from a depth image"),
    ("carlabridge.carla_camera_pose", "opengl", "world_to_camera", "uv", "makes a pose from a CARLA transform"),
    ("diabolo.diabolo_camera", "opencv", "world_to_camera", "uv", "R and centre C instead of t: t = -R C"),
)


def camera_conventions() -> list:
    """今ある投影・描画の関数がどの決まりかの表(dict の list)。

    各行: ``function``・``axes``・``direction``・``pixel_order``(``"uv"`` = 列, 行 / ``"row_col"``)・``note``。
    :class:`CameraModel` の ``pose(axes, direction)`` にこの 2 つを渡せば、その関数に渡す 4x4 になる。
    画素の中心は、どれも整数(``pixel_center="integer"``)。
    """
    return [dict(zip(("function", "axes", "direction", "pixel_order", "note"), r)) for r in _CONVENTIONS]


# --------------------------------------------------------------------------- #
# 共通の部品 / shared parts                                                    #
# --------------------------------------------------------------------------- #
def _numbers(a) -> np.ndarray:
    """float64 の配列に。マスクの下の値は読まずに NaN にする。"""
    if isinstance(a, np.ma.MaskedArray):
        return a.astype(np.float64).filled(np.nan)
    return np.asarray(a, np.float64)


def _pixel_of(uv) -> np.ndarray:
    """小数の画素 -> それが入る画素の番号。ちょうど境 (.5) は必ず大きい側なので、画像の原点を動かしても変わらない。"""
    return np.floor(uv + 0.5).astype(np.int64)


def _points(a, name, op) -> np.ndarray:
    P = _numbers(a)
    if P.shape == (3,):
        P = P[None]
    if P.ndim != 2 or P.shape[1] != 3:
        raise ValueError("%s: %s must be (N, 3), got shape %r" % (op, name, P.shape))
    if not np.isfinite(P).all():
        raise ValueError("%s: %s contains NaN or Inf" % (op, name))
    return P


def _pixels(a, op) -> np.ndarray:
    q = _numbers(a)
    if q.shape == (2,):
        q = q[None]
    if q.ndim != 2 or q.shape[1] != 2:
        raise ValueError("%s: uv must be (N, 2) = (column, row), got shape %r" % (op, q.shape))
    return q


def _unit(v, name, op) -> np.ndarray:
    a = np.asarray(v, np.float64).ravel()
    n = float(np.linalg.norm(a)) if a.size == 3 else 0.0
    if not (np.isfinite(n) and n > 0):
        raise ValueError("%s: %s must be 3 finite numbers, not all zero" % (op, name))
    return a / n


def _first_root(coef) -> float:
    """多項式(高い次数から)の一番小さい正の根。無ければ inf。"""
    s = np.roots(coef)
    s = s[np.abs(s.imag) < 1e-12 * (1 + np.abs(s.real))].real
    s = s[s > 0]
    return float(s.min()) if s.size else np.inf


def _fold_radius(k1, k2, k3, P, c) -> np.ndarray:
    """ゆがみの式が折り返す半径。``P`` = |(p2, p1)|、``c`` (N,) = 向きと (p2, p1) のなす角の余弦。

    動径と接線の向きで書いたヤコビ行列は [[A + 6Pcr, 2Psr], [2Psr, B + 2Pcr]](A = 1 + 3k1 r^2 + 5k2 r^4 + 7k3 r^6、
    B = 1 + k1 r^2 + k2 r^4 + k3 r^6)。中心では単位行列で、行列式が初めて 0 になる半径が折り返し。行列式は r の 12 次式。
    1/r の多項式にすると最高次の係数が必ず 1 になるので、係数が 0 のレンズでも同じ式で解ける。
    """
    A = np.array([1, 0, 3 * k1, 0, 5 * k2, 0, 7 * k3])
    B = np.array([1, 0, k1, 0, k2, 0, k3])
    fixed = np.convolve(A, B)
    out = np.empty(len(c))
    for i in range(0, len(c), 20000):
        e = c[i:i + 20000]
        co = np.repeat(fixed[None], len(e), 0)                     # r の低い次数から
        co[:, 1:8] += 2 * P * e[:, None] * (A + 3 * B)
        co[:, 2] += (16 * e * e - 4) * P * P
        M = np.zeros((len(e), 12, 12))
        M[:, 0] = -co[:, 1:]
        M[:, np.arange(1, 12), np.arange(11)] = 1.0
        u = np.linalg.eigvals(M)
        u = np.where((np.abs(u.imag) <= 1e-7 * np.abs(u)) & (u.real > 0), u.real, 0.0).max(1)
        with np.errstate(divide="ignore"):
            out[i:i + 20000] = 1 / u
    return out


def _in_lens(cam, xy, slack=0.0) -> np.ndarray:
    """正規化した座標 (N,2) が、ゆがみの式の折り返しより内側か。その外の点は、式では内側へ戻って写ってしまう。"""
    if cam.dist is None:
        return np.isfinite(xy).all(1)
    k1, k2, p1, p2, k3 = cam.dist
    r2 = (xy ** 2).sum(1)
    P = float(np.hypot(p1, p2))
    if P == 0:
        return r2 <= _first_root([7 * k3, 5 * k2, 3 * k1, 1.0]) * (1 + slack)
    # どの向きでもまだ折り返さない半径と、どの向きでももう折り返した半径。間にある点だけ、その向きの折り返しを解く
    A, B = np.array([7 * k3, 0, 5 * k2, 0, 3 * k1, 0, 1.0]), np.array([k3, 0, k2, 0, k1, 0, 1.0])
    e = np.array([0, 0, 0, 0, 0, 6 * P, 0])
    safe, gone = min(_first_root(A - e), _first_root(B - e)), _first_root(A + e)
    r = np.sqrt(r2)
    ok = r <= safe * (1 - 1e-9)
    k = np.flatnonzero(~ok & (r <= gone * (1 + 1e-6)))
    if len(k):
        c = np.clip((xy[k, 0] * p2 + xy[k, 1] * p1) / (r[k] * P), -1, 1)
        ok[k] = r[k] <= _fold_radius(k1, k2, k3, P, c) * (1 + slack)
    return ok


def _distortion_jacobian(cam, xy) -> tuple:
    """ゆがんだ正規化座標を、ゆがみの無い正規化座標で微分した対称行列 ``(a, b, d)`` = [[a, b], [b, d]]。"""
    x, y = xy.T
    if cam.dist is None:
        return np.ones(len(x)), np.zeros(len(x)), np.ones(len(x))
    k1, k2, p1, p2, k3 = cam.dist
    r2 = x * x + y * y
    rad = 1 + r2 * (k1 + r2 * (k2 + r2 * k3))
    g = 2 * k1 + r2 * (4 * k2 + 6 * k3 * r2)
    return (rad + g * x * x + 2 * p1 * y + 6 * p2 * x, g * x * y + 2 * p1 * x + 2 * p2 * y,
            rad + g * y * y + 6 * p1 * y + 2 * p2 * x)


def _camera_rays(cam, uv):
    """画素 (N,2) -> カメラの系の向き (N,3)(z = 1)。ゆがみの式で戻せない画素は NaN。"""
    q = uv
    if cam.dist is not None:
        q = np.full(uv.shape, np.nan)
        ok = np.isfinite(uv).all(1)
        if ok.any():
            q[ok] = camera.undistort_points(uv[ok], cam.K, cam.dist)
            back = camera.distort_points(q[ok], cam.K, cam.dist)
            bad = ~(np.hypot(*(back - uv[ok]).T) < 1e-6)
            q[np.flatnonzero(ok)[bad]] = np.nan
    y = (q[:, 1] - cam.K[1, 2]) / cam.K[1, 1]
    x = (q[:, 0] - cam.K[0, 2] - cam.K[0, 1] * y) / cam.K[0, 0]
    d = np.stack([x, y, np.ones(len(x))], 1)
    d[~_in_lens(cam, d[:, :2], 1e-9)] = np.nan
    return d


def _image_uv(cam) -> np.ndarray:
    v, u = np.mgrid[0:cam.height, 0:cam.width]
    return np.stack([u.ravel(), v.ravel()], 1).astype(np.float64)


def _grey(c, n, op, what="color"):
    """色を (n,3) の [0,1] に。一つの色か、n 個の色。"""
    a = np.asarray(c, np.float64)
    if a.shape not in ((3,), (n, 3)) or not np.isfinite(a).all() or a.min(initial=0) < 0 or a.max(initial=1) > 1:
        raise ValueError("%s: %s must be one colour (3,) or %d colours (N, 3) in 0..1, got shape %r"
                         % (op, what, n, a.shape))
    return np.broadcast_to(a, (n, 3))


_KINDS = ("mesh", "points", "gs", "box", "sphere", "cylinder", "plane")


def _prim(kind, spec, op) -> dict:
    """基本の形を {中心, 軸 (行), 寸法} に。"""
    if not isinstance(spec, dict):
        raise ValueError("%s: %s must be a dict" % (op, kind))
    keys = {"box": ("center", "size"), "sphere": ("center", "radius"),
            "cylinder": ("center", "axis", "radius", "height"), "plane": ("point", "normal")}[kind]
    miss = [k for k in keys if k not in spec]
    extra = set(spec) - set(keys) - ({"R"} if kind == "box" else set())
    if miss or extra:
        raise ValueError("%s: %s needs %s%s, got %s" % (op, kind, ", ".join(keys), " (and R)" if kind == "box" else "",
                                                        ", ".join(sorted(spec)) or "nothing"))
    out = {"c": _points(spec["point" if kind == "plane" else "center"], "center", op)[0], "R": np.eye(3)}
    if kind == "box":
        s = np.asarray(spec["size"], np.float64).ravel()
        if s.size != 3 or not (np.isfinite(s).all() and (s > 0).all()):
            raise ValueError("%s: the size of a box must be 3 lengths > 0" % op)
        out["half"] = s / 2
        if "R" in spec:
            out["R"] = check_rotation(np.asarray(spec["R"], np.float64), op, proper=True).T
        return out
    for k in ("radius", "height"):
        if k in keys:
            out[k] = float(spec[k])
            if not (np.isfinite(out[k]) and out[k] > 0):
                raise ValueError("%s: %s of a %s must be > 0" % (op, k, kind))
    if kind in ("cylinder", "plane"):
        a = _unit(spec["axis" if kind == "cylinder" else "normal"], "axis / normal", op)
        b = np.cross(a, np.eye(3)[np.argmin(np.abs(a))])
        b /= np.linalg.norm(b)
        out["R"] = np.stack([b, np.cross(a, b), a])          # 行 = 形の x, y, z の軸(世界)
    return out


def _objects(objects, op) -> list:
    """物の一覧を、番号つきの同じ形に。番号は渡されたまま使い、振り直さない。"""
    if isinstance(objects, dict) or (isinstance(objects, tuple) and len(objects) == 2 and np.ndim(objects[0]) == 2):
        objects = [objects]
    if not isinstance(objects, (list, tuple)):
        raise ValueError("%s: objects must be a list of dicts such as {'mesh': (V, F), 'id': 3}" % op)
    out, seen = [], set()
    given = [isinstance(o, dict) and "id" in o for o in objects]
    if any(given) and not all(given):
        raise ValueError("%s: give every object an id, or none (then they are 1, 2, 3, ...)" % op)
    for i, o in enumerate(objects):
        o = {"mesh": o} if not isinstance(o, dict) else dict(o)
        if "V" in o and "F" in o and "mesh" not in o:        # driveworld の world
            o["mesh"] = (o["V"], o["F"])
        kind = [k for k in _KINDS if k in o]
        if len(kind) != 1:
            raise ValueError("%s: object %d must have exactly one of %s" % (op, i, ", ".join(_KINDS)))
        kind = kind[0]
        n = o.get("id", i + 1)
        if isinstance(n, bool) or not isinstance(n, (int, np.integer)) or n < 1:
            raise ValueError("%s: the id of object %d must be a whole number >= 1 (0 means nothing is there), got %r"
                             % (op, i, n))
        if int(n) in seen:
            raise ValueError("%s: id %d is used twice; merge the two objects or give them different ids" % (op, n))
        seen.add(int(n))
        r = {"id": int(n), "kind": kind, "name": str(o.get("name", ""))}
        T = np.eye(4) if o.get("pose") is None else _rigid(o["pose"], op + ": pose of object %d (object to world)" % i)
        if kind == "mesh":
            try:
                V, F = o["mesh"]
            except (TypeError, ValueError):
                raise ValueError("%s: 'mesh' must be (V, F)" % op) from None
            from mesh import _integer_faces
            V = _points(V, "V", op)
            F = _integer_faces(F, "F", op)
            if F.ndim != 2 or F.shape[1] != 3:
                raise ValueError("%s: F must be (M, 3), got shape %r" % (op, F.shape))
            if F.size and (F.min() < 0 or F.max() >= len(V)):
                raise ValueError("%s: F refers to a vertex that is not in V" % op)
            r["V"], r["F"] = V @ T[:3, :3].T + T[:3, 3], F
            if o.get("vertex_color") is not None:
                r["vertex_color"] = _grey(o["vertex_color"], len(V), op, "vertex_color")
            c = o.get("face_color", o.get("color"))
            r["color"] = _grey((0.7, 0.7, 0.7) if c is None else c, len(F), op)
        elif kind == "points":
            P = _points(o["points"], "points", op) if np.size(o["points"]) else np.zeros((0, 3))
            r["P"] = P @ T[:3, :3].T + T[:3, 3]
            r["color"] = _grey((0.7, 0.7, 0.7) if o.get("color") is None else o["color"], len(P), op)
            r["radius_px"] = float(o.get("radius_px", 1.5))
            if not 0 <= r["radius_px"] <= 64:
                raise ValueError("%s: radius_px must be 0..64" % op)
            if o.get("normals") is not None:
                N = _points(o["normals"], "normals", op)
                if len(N) != len(P):
                    raise ValueError("%s: %d normals for %d points" % (op, len(N), len(P)))
                r["N"] = N @ T[:3, :3].T
        elif kind == "gs":
            if o.get("pose") is not None:
                raise ValueError("%s: 'pose' is not supported for a gs object; move the splats themselves" % op)
            r["gs"] = o["gs"]
        else:
            p = _prim(kind, o[kind], op)
            p["c"] = T[:3, :3] @ p["c"] + T[:3, 3]
            p["R"] = p["R"] @ T[:3, :3].T
            r["prim"] = p
            r["color"] = _grey((0.7, 0.7, 0.7) if o.get("color") is None else o["color"], 1, op)
        out.append(r)
    return out


_BARY = 1e-9            # render3d と同じ
_PAIRS = 3_000_000


def _cast_faces(xy, Q, first_only):
    """原点からの視線 (x, y, 1) と三角形 ``Q`` (M,3,3)(カメラの系)の交点。

    -> ``(ray, face, z)``、視線ごとに手前から。漏れは無い: 三角形を z = 1 の面へ写した箱に入る視線を全部調べる。カメラの面を
    またぐ三角形は、前の部分の箱を使い、交点はもとの三角形で解く(頂点が 1 つ後ろにあるだけで床が消えることは無い)。
    """
    none = (np.zeros(0, np.int64), np.zeros(0, np.int64), np.zeros(0))
    ok = np.flatnonzero(np.isfinite(xy).all(1))
    if not len(ok) or not len(Q):
        return none
    xy0 = xy[ok]
    z = Q[:, :, 2]
    eps = 1e-9 * np.abs(z).max(1)                            # 三角形ごと: 遠い三角形が 1 枚あっても、近い面は消えない
    lo, hi = np.full((len(Q), 2), np.inf), np.full((len(Q), 2), -np.inf)
    front = z > eps[:, None]
    p = np.where(front[..., None], Q[:, :, :2] / np.where(front, z, 1.0)[..., None], np.nan)
    lo, hi = np.fmin(lo, np.fmin.reduce(p, axis=1)), np.fmax(hi, np.fmax.reduce(p, axis=1))
    cr = np.flatnonzero(front.any(1) & ~front.all(1))
    ec = eps[cr]
    for i, j in ((0, 1), (1, 2), (2, 0)):                    # z = eps の面で切った辺の点も箱に入れる
        a, b = Q[cr, i], Q[cr, j]
        cut = front[cr, i] != front[cr, j]
        w = np.where(cut, (ec - a[:, 2]) / np.where(cut, b[:, 2] - a[:, 2], 1.0), 0.0)[:, None]
        e = np.where(cut[:, None], (a + w * (b - a))[:, :2] / np.where(cut, ec, 1.0)[:, None], np.nan)
        lo[cr], hi[cr] = np.fmin(lo[cr], e), np.fmax(hi[cr], e)
    lo[~front.any(1)] = hi[~front.any(1)] = 0.0
    pad = 1e-8 * (hi - lo) + 1e-12 * (1 + np.abs(hi))
    g0, g1 = xy0.min(0), xy0.max(0)
    keep = np.flatnonzero(front.any(1) & (hi + pad >= g0).all(1) & (lo - pad <= g1).all(1))
    if not len(keep):
        return none
    # 視線を格子に分けて行ごとに並べる。箱の 1 行に入る視線は、並びの中の 1 つづきになる。
    ext = np.maximum(g1 - g0, 1e-12)
    ny = int(np.clip(np.ceil(np.sqrt(len(xy0) * ext[1] / ext[0])), 1, max(1, len(xy0))))
    nx = int(np.clip(np.ceil(len(xy0) / ny), 1, max(1, len(xy0))))
    dim = np.array([nx, ny])

    def cell(a):
        return np.clip(np.floor((a - g0) / ext * dim), 0, dim - 1).astype(np.int64)

    c = cell(xy0)
    key = c[:, 1] * nx + c[:, 0]
    order = np.argsort(key, kind="stable")
    start = np.zeros(nx * ny + 1, np.int64)
    start[1:] = np.cumsum(np.bincount(key, minlength=nx * ny))
    c0, c1 = cell(np.maximum((lo - pad)[keep], g0)), cell(np.minimum((hi + pad)[keep], g1))
    nrow = c1[:, 1] - c0[:, 1] + 1
    f = np.repeat(np.arange(len(keep)), nrow)
    row = c0[f, 1] + np.arange(len(f)) - np.repeat(np.cumsum(nrow) - nrow, nrow)
    s, e = start[row * nx + c0[f, 0]], start[row * nx + c1[f, 0] + 1]
    some = e > s
    f, s, n = f[some], s[some], (e - s)[some]
    cum = np.cumsum(n)
    A, near = Q[keep, 0], eps[keep]
    e1, e2 = Q[keep, 1] - A, Q[keep, 2] - A
    q = np.cross(-A, e1)
    tn = np.einsum("ij,ij->i", e2, q)
    scale = np.linalg.norm(e1, axis=1) * np.linalg.norm(e2, axis=1)
    got = []
    i0 = 0
    while i0 < len(n):
        base = cum[i0 - 1] if i0 else 0
        i1 = max(i0 + 1, int(np.searchsorted(cum, base + _PAIRS, "right")))
        k = np.repeat(np.arange(i0, i1), n[i0:i1])
        r = order[s[k] + np.arange(len(k)) - (cum[k] - n[k] - base)]
        t = f[k]
        x, y = xy0[r, 0], xy0[r, 1]
        inbox = ((x >= lo[keep[t], 0] - pad[keep[t], 0]) & (x <= hi[keep[t], 0] + pad[keep[t], 0])
                 & (y >= lo[keep[t], 1] - pad[keep[t], 1]) & (y <= hi[keep[t], 1] + pad[keep[t], 1]))
        r, t, x, y = r[inbox], t[inbox], x[inbox], y[inbox]
        E, G = e2[t], e1[t]
        px, py, pz = y * E[:, 2] - E[:, 1], E[:, 0] - x * E[:, 2], x * E[:, 1] - y * E[:, 0]     # d x e2
        det = G[:, 0] * px + G[:, 1] * py + G[:, 2] * pz
        hit = np.abs(det) > 1e-12 * scale[t] * np.sqrt(x * x + y * y + 1)
        inv = 1.0 / np.where(hit, det, 1.0)
        a = -A[t]
        u = (a[:, 0] * px + a[:, 1] * py + a[:, 2] * pz) * inv
        v = (x * q[t, 0] + y * q[t, 1] + q[t, 2]) * inv
        zz = tn[t] * inv
        hit &= (u >= -_BARY) & (v >= -_BARY) & (u + v <= 1 + _BARY) & (zz > near[t])
        r, t, zz = r[hit], keep[t[hit]], zz[hit]
        if first_only and len(r):
            o = np.lexsort((t, zz, r))
            o = o[np.r_[True, r[o][1:] != r[o][:-1]]]
            r, t, zz = r[o], t[o], zz[o]
        got.append((r, t, zz))
        i0 = i1
    if not got:
        return none
    r, t, zz = (np.concatenate(a) for a in zip(*got))
    o = np.lexsort((t, zz, r))
    if first_only and len(o):
        o = o[np.r_[True, r[o][1:] != r[o][:-1]]]
    return ok[r[o]], t[o], zz[o]


def _cast_prim(kind, p, o, d):
    """世界の視線 ``o + z d`` と基本の形の交点。 -> ``(z (N,k), 面の番号 (N,k), 法線 (N,k,3) 世界、外向き)``。無い所は NaN。

    面: 箱 0..5 = -x, +x, -y, +y, -z, +z / 円柱 0 = 側面, 1 = 軸の先の端, 2 = 反対の端 / 球・平面 0。
    """
    O = p["R"] @ (o - p["c"])
    D = d @ p["R"].T
    with np.errstate(divide="ignore", invalid="ignore"):
        if kind == "plane":
            z = (-O[2] / D[:, 2])[:, None]
            n = np.broadcast_to([0.0, 0, 1], (len(d), 1, 3))
            f = np.zeros(z.shape, np.int64)
            z = np.where(np.isfinite(z), z, np.nan)
        elif kind == "box":
            a, b = (-p["half"] - O) / D, (p["half"] - O) / D
            flat = D == 0
            out = flat & (np.abs(O) > p["half"])
            a, b = np.where(flat, -np.inf, a), np.where(flat, np.inf, b)
            near, far = np.minimum(a, b), np.maximum(a, b)
            i, j = np.argmax(near, 1), np.argmin(far, 1)
            k = np.arange(len(d))
            z = np.stack([near[k, i], far[k, j]], 1)
            z[~(z[:, 0] <= z[:, 1]) | out.any(1)] = np.nan
            up = np.stack([D[k, i] < 0, D[k, j] > 0], 1)
            f = np.stack([2 * i, 2 * j], 1) + up
            n = np.eye(3)[np.stack([i, j], 1)] * np.where(up, 1.0, -1.0)[..., None]
        else:
            r = p["radius"]
            m = 3 if kind == "sphere" else 2
            A, B, C = (D[:, :m] ** 2).sum(1), (D[:, :m] * O[:m]).sum(1), float((O[:m] ** 2).sum()) - r * r
            # 判別式は「視線から中心までの距離」で作る(B² - AC は小さい球が遠いと桁落ちする)
            q = O[:m] - (B / A)[:, None] * D[:, :m]
            s = np.sqrt((r * r - (q ** 2).sum(1)) / A)
            z = np.stack([-B / A - s, -B / A + s], 1)
            P = O + z[..., None] * D[:, None]
            f = np.zeros(z.shape, np.int64)
            if kind == "sphere":
                n = P / r
            else:
                h = p["height"] / 2
                z = np.where(np.abs(P[..., 2]) <= h, z, np.nan)
                n = P * [1 / r, 1 / r, 0]
                zc = np.stack([(h - O[2]) / D[:, 2], (-h - O[2]) / D[:, 2]], 1)
                pc = O + zc[..., None] * D[:, None]
                zc = np.where((pc[..., :2] ** 2).sum(-1) <= r * r, zc, np.nan)
                z = np.concatenate([z, zc], 1)
                f = np.concatenate([f, np.broadcast_to([1, 2], zc.shape)], 1)
                n = np.concatenate([n, np.broadcast_to([[0.0, 0, 1], [0, 0, -1]], (len(d), 2, 3))], 1)
        z = np.where(z > 0, z, np.nan)
    return z, f, n @ p["R"]


# --------------------------------------------------------------------------- #
# B. 3-D -> 2-D                                                                #
# --------------------------------------------------------------------------- #
def view_points_to_pixels(cam, points) -> dict:
    """世界の点 (N,3) をカメラの画素へ。

    返り値(どれも N 個、並びは入力のまま): ``uv`` (N,2) = (列, 行)、``depth`` = 光軸の向きの距離(後ろは負)、``in_front``、
    ``in_lens``(ゆがみの式が使える範囲。強い樽型では外の点が式の折り返しで画像の中へ戻って見えるので分ける)、``in_image``
    (前にあって、画素の範囲 ``-0.5 <= u < W - 0.5`` に写る)。後ろの点と式の範囲の外の点の ``uv`` は NaN。
    他の物に隠れているかは見ない(:func:`view_render` の深さと比べる)。
    """
    op = "view_points_to_pixels"
    cam = _need_cam(cam, op)
    P = _points(points, "points", op) if np.size(points) else np.zeros((0, 3))
    c = P @ cam.R.T + cam.t
    z = c[:, 2]
    front = z > 1e-12 * np.maximum(np.abs(c).max(1, initial=0), 1e-300)
    uv = np.full((len(P), 2), np.nan)
    xy = c[:, :2] / np.where(front, z, 1.0)[:, None]
    lens = front & _in_lens(cam, xy)
    if lens.any():
        q = xy[lens] @ cam.K[:2, :2].T + cam.K[:2, 2]
        uv[lens] = q if cam.dist is None else camera.distort_points(q, cam.K, cam.dist)
    with np.errstate(invalid="ignore"):
        inside = lens & (uv >= -0.5).all(1) & (uv[:, 0] < cam.width - 0.5) & (uv[:, 1] < cam.height - 0.5)
    return {"uv": uv, "depth": z, "in_front": front, "in_lens": lens, "in_image": inside}


def _splat(cam, r, lo=(0, 0), hi=None):
    """点の組 -> (画素の番号, 点の番号, 深さ)。画素ごとに一番手前の点。

    ``lo``, ``hi`` = (列, 行): 画像の代わりに、同じ格子の窓 [lo, hi) へ描く。画素の番号は窓の中で数える。
    """
    lo = np.asarray(lo)
    hi = np.array([cam.width, cam.height]) if hi is None else np.asarray(hi)
    q = view_points_to_pixels(cam, r["P"])
    i = np.flatnonzero(q["in_lens"])
    R = r["radius_px"]
    m = int(np.ceil(R))
    uv, z = q["uv"][i], q["depth"][i]
    near = ((uv >= lo - m - 1) & (uv <= hi + m)).all(1)
    i, uv, z = i[near], uv[near], z[near]
    base = _pixel_of(uv)
    pix, who = [], []
    for dy in range(-m, m + 1):
        for dx in range(-m, m + 1):
            c = base + [dx, dy]
            ok = ((c >= lo) & (c < hi)).all(1)
            if R > 0:                                        # 半径 0 は、点が入る 1 画素
                ok &= np.hypot(*(c - uv).T) <= R
            pix.append((c[ok, 1] - lo[1]) * (hi[0] - lo[0]) + c[ok, 0] - lo[0])
            who.append(np.flatnonzero(ok))
    pix, who = np.concatenate(pix), np.concatenate(who)
    o = np.lexsort((i[who], z[who], pix))
    o = o[np.r_[True, pix[o][1:] != pix[o][:-1]]] if len(o) else o
    return pix[o], i[who[o]], z[who[o]]


def view_render(cam, objects, *, light=None, ambient=0.35, background=(0.0, 0.0, 0.0)) -> dict:
    """物の並びをカメラで見て、色・深さ・番号・法線・3-D 座標を同じ画素の並びで返す。

    ``objects`` は dict の list。1 つの dict に次のどれか 1 つ: ``"mesh": (V, F)``(``color`` 1 色か面ごと、``vertex_color``)/
    ``"points": (N,3)``(``color``、``normals``、``radius_px`` = 1.5)/ ``"gs"``: 3DGS の dict(:func:`gsplatnp.gs_from_world`)/
    ``"box": {center, size, R}`` / ``"sphere": {center, radius}`` / ``"cylinder": {center, axis, radius, height}`` /
    ``"plane": {point, normal}``(限りない平面)。どれにも ``"id"``(1 以上の整数、画像の中の番号)・``"name"``・
    ``"pose"``(物 → 世界の 4x4)を付けられる。番号を付けなければ並びの順に 1, 2, 3, ...。渡した番号は振り直さない。

    返り値(どれも (H, W) か (H, W, 3)): ``color``・``depth``(光軸の向きの距離、何も無い所は ``inf``)・``object_id``(何も無い所は 0。
    そのままラベル画像として使える)・``face_id``(その物の中の三角形の番号。箱は 0..5 = -x, +x, -y, +y, -z, +z、
    円柱は 0 側面・1, 2 端、点と 3DGS は -1)・``point_id``(点の組の中の点の番号、他は -1)・``normal``(世界の系、カメラの側を向く、
    分からない所は NaN)・``xyz``(世界の座標、何も無い所は NaN)。ほかに ``objects``(番号・種類・名前・写った画素数)、
    ``lost``(運べなかった物の説明)、``camera``。

    ``light``: None なら色そのまま。``"camera"``(カメラの側から照らす)か、光の来る向き (3,)(**世界の系**)を渡すと、明るさ
    ``ambient + (1 - ambient) |n・l|`` を掛ける。3DGS の色には掛けない。

    三角形は :func:`render3d.render_mesh` で描く(ゆがみ・skew のあるカメラと、カメラの面をまたぐ三角形は、画素ごとの視線との
    交点で解く)。基本の形は式で解くので、縁も滑らか。点は半径 ``radius_px`` の円(中心が円の中にある画素を塗る。0.7 より小さい
    半径では 1 画素も塗らない点がある。0 は特別で、どの点もそれが入る 1 画素を塗る)で、深さは点の深さ。3DGS は
    :func:`gsplatnp.gs_render`(不透明度 0.5 以上の画素だけ)で、ゆがみのあるカメラでは断る。
    """
    op = "view_render"
    cam = _need_cam(cam, op)
    obj = _objects(objects, op)
    H, W = cam.shape
    n = H * W
    plain = cam.dist is None and cam.K[0, 1] == 0
    rays = _camera_rays(cam, _image_uv(cam))
    dw = rays @ cam.R
    O = cam.center
    depth = np.full(n, np.inf)
    oid, face, pid = np.zeros(n, np.int64), np.full(n, -1, np.int64), np.full(n, -1, np.int64)
    normal = np.full((n, 3), np.nan)
    color = np.empty((n, 3))
    color[:] = _grey(background, 1, op, "background")
    unlit = np.zeros(n, bool)
    lost = []

    def put(pix, z, i, f=-1, p=-1, nrm=np.nan, col=0.0, dark=False):
        """手前なら書く。同じ深さは先の物。"""
        w = z < depth[pix]
        pix = pix[w]
        depth[pix], oid[pix] = z[w], i
        for a, b in ((face, f), (pid, p), (normal, nrm), (color, col)):
            a[pix] = b[w] if np.ndim(b) else b
        unlit[pix] = dark

    for r in obj:
        k = r["kind"]
        if k == "mesh" and len(r["F"]):
            V, F = r["V"], r["F"]
            Q = (V @ cam.R.T + cam.t)[F]
            hits = []
            if plain:
                import render3d
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning)       # 後ろの三角形の NaN の箱(意図した挙動)
                    v = render3d.render_mesh(V, F, cam.pose("opengl", "world_to_camera"), cam.K, W, H, attributes=True)
                g = np.asarray(v["face"]).ravel()
                p = np.flatnonzero(g >= 0)
                hits.append((p, g[p], v["depth"].ravel()[p]))
                part = np.flatnonzero((Q[:, :, 2].max(1) > 0) & (Q[:, :, 2].min(1) <= 1e-9))
            else:
                part = np.arange(len(F))
            if len(part):
                p, g, z = _cast_faces(rays[:, :2], Q[part], True)
                hits.append((p, part[g], z))
            fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
            fn = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-300)
            for p, g, z in hits:
                m = fn[g] * np.where(np.einsum("ij,ij->i", fn[g], dw[p]) > 0, -1.0, 1.0)[:, None]
                c = r["color"][g]
                if "vertex_color" in r:
                    X = O + z[:, None] * dw[p]
                    a, b, e = V[F[g, 0]], V[F[g, 1]] - V[F[g, 0]], V[F[g, 2]] - V[F[g, 0]]
                    N = np.cross(b, e)
                    nn = np.maximum((N ** 2).sum(1), 1e-300)
                    w1 = (np.cross(X - a, e) * N).sum(1) / nn
                    w2 = (np.cross(b, X - a) * N).sum(1) / nn
                    vc = r["vertex_color"][F[g]]
                    c = np.clip((1 - w1 - w2)[:, None] * vc[:, 0] + w1[:, None] * vc[:, 1] + w2[:, None] * vc[:, 2], 0, 1)
                put(p, z, r["id"], g, -1, m, c)
        elif k == "points":
            p, g, z = _splat(cam, r)
            m = np.full((len(p), 3), np.nan)
            if "N" in r:
                m = r["N"][g] / np.maximum(np.linalg.norm(r["N"][g], axis=1, keepdims=True), 1e-300)
                m = m * np.where(np.einsum("ij,ij->i", m, dw[p]) > 0, -1.0, 1.0)[:, None]
            else:
                lost.append("object %d: points without normals, normal is NaN and light has no effect" % r["id"])
            put(p, z, r["id"], -1, g, m, r["color"][g])
        elif k == "gs":
            if not plain:
                raise ValueError("%s: a gs object can only be drawn by a camera without lens distortion and skew" % op)
            import gsplatnp
            v = gsplatnp.gs_render(r["gs"], cam.pose("opengl", "world_to_camera"), cam.K, W, H, sky=color[0], ambient=1.0)
            z = v["depth"].ravel()
            p = np.flatnonzero(np.isfinite(z))
            put(p, z[p], r["id"], col=v["color"].reshape(-1, 3)[p], dark=True)
            lost.append("object %d: gs, no normal; depth is the opacity-weighted mean, pixels with opacity < 0.5 are "
                        "empty; the labels inside gs are not carried over" % r["id"])
        elif k not in ("mesh", "points"):
            z, f, m = _cast_prim(k, r["prim"], O, dw)
            j = np.argmin(np.where(np.isfinite(z), z, np.inf), 1)
            a = np.arange(n)
            z, f, m = z[a, j], f[a, j], m[a, j]
            p = np.flatnonzero(np.isfinite(z))
            m = m[p] * np.where(np.einsum("ij,ij->i", m[p], dw[p]) > 0, -1.0, 1.0)[:, None]
            put(p, z[p], r["id"], f[p], -1, m, np.broadcast_to(r["color"][0], m.shape))
    hit = oid > 0
    xyz = np.full((n, 3), np.nan)
    xyz[hit] = O + depth[hit, None] * dw[hit]
    if light is not None:
        v = -cam.forward if isinstance(light, str) and light == "camera" else _unit(light, "light", op)
        s = np.abs(normal @ v)
        s = np.where(np.isfinite(s) & ~unlit, ambient + (1 - ambient) * s, 1.0)
        color[hit] = np.clip(color[hit] * s[hit, None], 0, 1)
    if cam.dist is not None and not np.isfinite(rays).all():
        lost.append("%d pixels have no viewing ray: the distortion formula does not reach them" % (~np.isfinite(rays).all(1)).sum())
    ids, cnt = np.unique(oid, return_counts=True)
    cnt = dict(zip(ids.tolist(), cnt.tolist()))
    return {"color": color.reshape(H, W, 3), "depth": depth.reshape(H, W), "object_id": oid.reshape(H, W),
            "face_id": face.reshape(H, W), "point_id": pid.reshape(H, W), "normal": normal.reshape(H, W, 3),
            "xyz": xyz.reshape(H, W, 3), "camera": cam, "lost": lost,
            "objects": [{"id": r["id"], "kind": r["kind"], "name": r["name"], "pixels": cnt.get(r["id"], 0)} for r in obj]}


# --------------------------------------------------------------------------- #
# C. 2-D -> 3-D                                                                #
# --------------------------------------------------------------------------- #
def view_pixels_to_rays(cam, uv) -> dict:
    """画素 (N,2)(列, 行)→ 世界の視線。

    返り値: ``origin`` (3,)(カメラの位置)、``direction`` (N,3)(長さ 1)、``per_depth`` (N,3)(深さ 1 あたりの進み。
    ``origin + depth * per_depth`` がその深さの点)、``ok``(ゆがみの式で戻せず視線が決まらない画素は False、値は NaN)、
    ``in_image``。
    """
    op = "view_pixels_to_rays"
    cam = _need_cam(cam, op)
    q = _pixels(uv, op) if np.size(uv) else np.zeros((0, 2))
    d = _camera_rays(cam, q) @ cam.R
    with np.errstate(invalid="ignore"):
        inside = (q >= -0.5).all(1) & (q[:, 0] < cam.width - 0.5) & (q[:, 1] < cam.height - 0.5)
    return {"origin": cam.center, "direction": d / np.linalg.norm(d, axis=1, keepdims=True), "per_depth": d,
            "ok": np.isfinite(d).all(1), "in_image": inside}


def _depth_image(cam, depth, op):
    D = _numbers(depth["depth"] if isinstance(depth, dict) else depth)
    if D.shape != cam.shape:
        raise ValueError("%s: the depth image is %r but the camera makes %r (rows, columns)" % (op, D.shape, cam.shape))
    return np.where(np.isfinite(D) & (D > 0), D, np.nan)


def view_pixels_to_points(cam, uv, depth, *, depth_kind="z", sample="nearest") -> dict:
    """画素と深さ(深さ画像か、画素ごとの値)から、世界の座標の点を求める。

    ``uv`` (N,2) = (列, 行)、小数でよい。``depth``: N 個の深さ、深さ画像 (H,W)、または :func:`view_render` の返り値。
    0・負・NaN・inf の深さは「測れていない」。``depth_kind``: ``"z"``(光軸の向きの距離、深度カメラと描画の決まり)か
    ``"range"``(視線に沿った長さ、レーザー・ToF の生の値)。

    深さ画像の読み方 ``sample``: ``"nearest"`` は一番近い画素の深さ。``"plane"`` は 4 画素の 1/z を一次で補間する
    (ゆがみの無いカメラなら平面の上で厳密。``"range"`` の画像も、画素ごとに z に直してから補間する)。4 画素のどれかが欠ける所、最大と最小が 5 % を超えて違う所(物の縁)では、2 つの面の
    間の点を作らないよう ``"nearest"`` に戻す。

    返り値: ``points`` (N,3)(決まらない所は NaN)、``ok``、``reason``(N 個の文字列、決まった所は空)、``depth`` (z)。
    """
    op = "view_pixels_to_points"
    cam = _need_cam(cam, op)
    _choice(depth_kind, ("z", "range"), "depth_kind", op)
    _choice(sample, ("nearest", "plane"), "sample", op)
    r = view_pixels_to_rays(cam, uv)
    q = _pixels(uv, op) if np.size(uv) else np.zeros((0, 2))
    n = len(q)
    outside = np.zeros(n, bool)
    if isinstance(depth, dict) or np.ndim(depth) == 2:
        D = _depth_image(cam, depth, op)
        outside = ~r["in_image"]
        ranged = np.full(n, depth_kind == "range")
        g = np.where(outside[:, None], 0.0, q)
        c, w = np.clip(_pixel_of(g), 0, [cam.width - 1, cam.height - 1]).T
        z = D[w, c]
        if sample == "plane" and min(cam.shape) > 1:
            c0, w0 = np.clip(np.floor(g).astype(np.int64), 0, [cam.width - 2, cam.height - 2]).T
            a, b = np.clip(g[:, 0] - c0, 0, 1), np.clip(g[:, 1] - w0, 0, 1)
            s = np.stack([1 / D[w0 + j, c0 + i] for j in (0, 1) for i in (0, 1)])
            if depth_kind == "range":                              # 平面の上で一次式なのは 1/z。4 画素それぞれの視線で z に直す
                s = s * np.stack([np.linalg.norm(_camera_rays(cam, np.stack([c0 + i, w0 + j], 1).astype(np.float64)), axis=1)
                                  for j in (0, 1) for i in (0, 1)])
            smooth = np.isfinite(s).all(0) & (s.max(0) <= 1.05 * s.min(0))
            m = (1 - b) * ((1 - a) * s[0] + a * s[1]) + b * ((1 - a) * s[2] + a * s[3])
            z = np.where(smooth, 1 / np.where(smooth, m, 1.0), z)
            ranged &= ~smooth
    else:
        z = _numbers(depth).ravel()
        if len(z) not in (1, n):
            raise ValueError("%s: %d depths for %d pixels" % (op, len(z), n))
        z = np.broadcast_to(z, (n,))
        ranged = np.full(n, depth_kind == "range")
    z = np.where(np.isfinite(z) & (z > 0) & ~outside, z, np.nan)
    z = np.where(ranged, z / np.linalg.norm(r["per_depth"], axis=1), z)
    X = r["origin"] + z[:, None] * r["per_depth"]
    ok = np.isfinite(X).all(1)
    why = np.where(ok, "", np.where(outside, "outside the picture",
                                    np.where(r["ok"], "no depth at this pixel", "no viewing ray for this pixel")))
    return {"points": X, "ok": ok, "reason": why.tolist(), "depth": np.where(ok, z, np.nan)}


def view_ray_hits(cam, uv, objects) -> dict:
    """画素の視線が当たる所を、手前から順に**全部**返す。

    ``uv`` (N,2) = (列, 行)。``objects`` は :func:`view_render` と同じ(``"gs"`` だけは面が無いので断る。描いた深さを
    :func:`view_pixels_to_points` に渡す)。隠れた物も、裏側の面も返す。同じ所をもう一度クリックして奥の物へ移るには、
    ``first_of_object`` が True の行を順に使う。

    返り値 — 当たり 1 つに 1 行(視線の順、その中は手前から): ``ray``(``uv`` の何番目か)・``order``(その視線の中で 0, 1, 2, ...)・
    ``depth``(光軸の向き)・``range``(視線に沿った長さ)・``points`` (M,3) 世界・``object_id``・``face_id``・``point_id``
    (:func:`view_render` と同じ番号)・``normal`` (M,3)(世界。面の巻き順の外向き、点は NaN)・``from_outside``(外側から
    当たった = 入る所。閉じた形では True と False が交互)・``first_of_object``・``n_faces``。
    視線ごと: ``n_hits`` (N,)・``reason``(当たりが無い理由、ある時は空)・``in_image``。

    2 つの三角形の境の辺に当たった時、同じ物・同じ向きの面で深さの差が相対 1e-9 以内のものは 1 行にまとめ(小さい番号の面)、
    まとめた数を ``n_faces`` に書く。点は、画素からの距離が ``radius_px`` 以内のものを当たりとする(0 なら同じ画素に入る点)。
    """
    op = "view_ray_hits"
    cam = _need_cam(cam, op)
    obj = _objects(objects, op)
    ry = view_pixels_to_rays(cam, uv)
    q = _pixels(uv, op) if np.size(uv) else np.zeros((0, 2))
    n, O, dw = len(q), ry["origin"], ry["per_depth"]
    cr = dw @ cam.R.T
    col = {k: [] for k in ("ray", "depth", "object_id", "face_id", "point_id", "normal", "from_outside", "at")}

    def add(ray, z, i, f, p, m, at):
        out = np.einsum("ij,ij->i", m, dw[ray]) < 0 if len(ray) else np.zeros(0, bool)
        for k, a in zip(col, (ray, z, i, f, p, m, out, at)):
            col[k].append(np.broadcast_to(a, (len(ray),) + np.shape(m)[1:]) if k == "normal" else np.broadcast_to(a, len(ray)))

    for at, r in enumerate(obj):
        k = r["kind"]
        if k == "gs":
            raise ValueError("%s: a gs object has no surface to hit; draw it with view_render and use the depth" % op)
        if k == "mesh":
            V, F = r["V"], r["F"]
            i, f, z = _cast_faces(cr[:, :2], (V @ cam.R.T + cam.t)[F], False)
            m = np.cross(V[F[f, 1]] - V[F[f, 0]], V[F[f, 2]] - V[F[f, 0]])
            add(i, z, r["id"], f, -1, m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-300), at)
        elif k == "points":
            p = view_points_to_pixels(cam, r["P"])
            i, f = [np.zeros(0, np.int64)], [np.zeros(0, np.int64)]
            for a in np.flatnonzero(ry["ok"]):
                with np.errstate(invalid="ignore"):
                    near = np.flatnonzero(np.hypot(*(p["uv"] - q[a]).T) <= r["radius_px"] if r["radius_px"] > 0 else
                                          (np.floor(p["uv"] + 0.5) == np.floor(q[a] + 0.5)).all(1))
                i.append(np.full(len(near), a))
                f.append(near)
            i, f = np.concatenate(i), np.concatenate(f)
            m = r["N"][f] if "N" in r else np.full((len(f), 3), np.nan)
            add(i, p["depth"][f], r["id"], -1, f, m, at)
        else:
            z, f, m = _cast_prim(k, r["prim"], O, dw)
            i, j = np.nonzero(np.isfinite(z))
            add(i, z[i, j], r["id"], f[i, j], -1, m[i, j], at)
    dt = {"depth": np.float64, "normal": np.float64, "from_outside": bool}
    c = {k: (np.concatenate(v) if v else np.zeros((0, 3) if k == "normal" else 0)).astype(dt.get(k, np.int64))
         for k, v in col.items()}
    o = np.lexsort((c["point_id"], c["face_id"], ~c["from_outside"], c["at"], c["depth"], c["ray"]))
    c = {k: v[o] for k, v in c.items()}
    M = len(o)
    # 境の辺: 同じ視線・物・向きで深さが同じ三角形を 1 行に
    nf = np.ones(M, np.int64)
    keep = np.ones(M, bool)
    mesh_ = np.array([r["kind"] == "mesh" for r in obj] + [False])
    b = 0
    for a in np.flatnonzero(mesh_[c["at"]] if M else np.zeros(0, bool)):
        b = a - 1
        while b >= 0 and c["ray"][b] == c["ray"][a] and c["depth"][a] - c["depth"][b] <= 1e-9 * c["depth"][a]:
            if keep[b] and c["at"][b] == c["at"][a] and c["from_outside"][b] == c["from_outside"][a]:
                keep[a] = False
                nf[b] += 1
                c["face_id"][b] = min(c["face_id"][b], c["face_id"][a])
                break
            b -= 1
    c = {k: v[keep] for k, v in c.items()}
    ray = c["ray"]
    cnt = np.bincount(ray, minlength=n) if len(ray) else np.zeros(n, np.int64)
    first = np.zeros(len(ray), bool)
    if len(ray):
        first[np.unique(ray * (len(obj) + 1) + c["at"], return_index=True)[1]] = True
    c.pop("at")
    why = ["" if cnt[i] else ("the ray hits nothing" if ry["ok"][i] else "no viewing ray for this pixel") for i in range(n)]
    c.update(order=np.arange(len(ray)) - (np.cumsum(cnt) - cnt)[ray], first_of_object=first, n_faces=nf[keep],
             points=O + c["depth"][:, None] * dw[ray], n_hits=cnt, reason=why, in_image=ry["in_image"])
    c["range"] = c["depth"] * np.linalg.norm(dw[ray], axis=1)
    return c


def _fill_polygon(xy, shape):
    """多角形の内側に中心がある画素(偶奇の規則)。"""
    H, W = shape
    out = np.zeros(shape, bool)
    a, b = xy, np.roll(xy, -1, 0)
    for r in range(max(0, int(np.ceil(xy[:, 1].min()))), min(H - 1, int(np.floor(xy[:, 1].max()))) + 1):
        m = (a[:, 1] <= r) != (b[:, 1] <= r)
        x = np.sort(a[m, 0] + (r - a[m, 1]) / (b[m, 1] - a[m, 1]) * (b[m, 0] - a[m, 0]))
        for s, e in zip(x[::2], x[1::2]):
            out[r, max(0, int(np.ceil(s))):max(0, min(W, int(np.floor(e)) + 1))] = True
    return out


def view_region_to_points(cam, view, *, mask=None, box_xyxy=None, contour_xy=None, contour_rc=None, fill=True,
                          object_id=None, one_surface=False, at_xy=None, depth_sd=None) -> dict:
    """画像の領域・矩形・輪郭 → その中に見えている 3-D の点の組と、その位置・向き。

    ``view``: :func:`view_render` の返り値か、深さ画像 (H,W)(深度カメラのものも可)。範囲は 1 つだけ選ぶ:
    ``mask`` (H,W) / ``box_xyxy`` = (列0, 行0, 列1, 行1)、両端の画素を含む / ``contour_xy`` (N,2) = (列, 行) か
    ``contour_rc`` (N,2) = (行, 列)。輪郭は内側を塗って使い、``fill=False`` なら輪郭の点だけを順に返す。
    ``object_id``: その番号の画素だけ使う(``view`` が :func:`view_render` の時)。

    返り値: ``points`` (M,3) 世界、``uv`` (M,2)、``object_id`` (M,)(番号の無い ``view`` では None)、``n_pixels``(範囲の画素)、
    ``n_missing``(深さが無くて落とした画素。``fill=False`` では落とさず NaN のまま残す)、``n_other``(他の番号で落とした画素)、
    ``n_off_surface``(別の面として落とした画素)、``objects``(中に見えた番号 → 画素数)、``frame``、``reason``(点が無い時の理由、
    または ``at_xy`` の画素が返した面に載っていない時の説明。普通は空)。

    ``one_surface=True``: 範囲の中の平らな面 1 枚だけを残す。箱の上の面と側面のように、同じ物の 2 つの面を分けるのに使う。
    ``at_xy`` = (列, 行) を渡すとその画素を含む面(まわりの面より小さくてもよい。2x2 画素から)、渡さなければ一番広い面。
    その画素に深さが無ければ隣の画素の面。その画素だけ深さが飛んでいる時は、まわりの面を返して
    ``reason`` に書く。1 画素の幅にしか見えない面は平面が決まらないので、別の面で代わりにせず、点は無しで ``reason`` に書く。
    1/深さは平らな面の上で画素の一次式になる事を使い、
    3x3 画素の平均のずれで分けるので、雑音より小さい段差の縁の画素も落とせる。``depth_sd``: 深さの雑音の標準偏差。None なら
    隣の画素との差から見積もる。雑音が隣の面との 1 画素あたりの段差より大きい時は、縁で 1〜2 画素ぶん広く残る。段差の 3 倍ほどに
    なると面を取り違える事がある(``frame`` の ``extent``・``flatness`` で気づける)。

    ``frame``: 見えている面を 1 枚の平らな板とみなした時の位置と向き。``center``、``axes`` (3,3)(行 = 長い向き、短い向き、
    カメラの側を向く法線の右手系)、``extent``(長い向き・短い向きの幅)、
    ``extent_tol``(その幅の、1 画素分の長さ。縁の位置は画素の粗さまでしか決まらない)、``flatness``(面からのずれの RMS)、
    ``axes_ok``(長短の差が 5 % 未満で面の中の向きが決まらない時 False)。画素の密度の違い(近い所・正面ほど密)は、1 画素が占める
    面積で直す。幅は、画素の視線とその板の交点で測る(斜めから見た時、深さの雑音で点が視線に沿って動いて幅が広がるのを
    避ける)。見えない側は入らないので、``center`` は物の中心ではなく見えている面の中心。点が 3 つ未満か 1 本の線なら None。
    """
    op = "view_region_to_points"
    cam = _need_cam(cam, op)
    D = _depth_image(cam, view, op)
    ids = np.asarray(view["object_id"]) if isinstance(view, dict) and "object_id" in view else None
    if object_id is not None and ids is None:
        raise ValueError("%s: object_id needs a view that has object numbers (from view_render)" % op)
    if sum(a is not None for a in (mask, box_xyxy, contour_xy, contour_rc)) != 1:
        raise ValueError("%s: give exactly one of mask, box_xyxy, contour_xy, contour_rc" % op)
    line = None
    if mask is not None:
        M = np.asarray(mask)
        if M.shape != cam.shape:
            raise ValueError("%s: mask is %r but the camera makes %r (rows, columns)" % (op, M.shape, cam.shape))
        M = M.astype(bool)
    elif box_xyxy is not None:
        b = np.asarray(box_xyxy, np.float64).ravel()
        if b.size != 4 or not np.isfinite(b).all() or b[2] < b[0] or b[3] < b[1]:
            raise ValueError("%s: box_xyxy must be (column0, row0, column1, row1) with column0 <= column1, row0 <= row1" % op)
        v, u = np.mgrid[0:cam.height, 0:cam.width]
        M = (u >= b[0]) & (u <= b[2]) & (v >= b[1]) & (v <= b[3])
    else:
        q = np.asarray(contour_rc, np.float64)[..., ::-1] if contour_xy is None else np.asarray(contour_xy, np.float64)
        q = _pixels(q, op)
        if not np.isfinite(q).all() or len(q) < (3 if fill else 1):
            raise ValueError("%s: the contour needs %d finite points or more" % (op, 3 if fill else 1))
        M = _fill_polygon(q, cam.shape) if fill else None
        line = None if fill else q
    if line is None:
        r, c = np.nonzero(M)
        uv = np.stack([c, r], 1).astype(np.float64)
        z = D[r, c]
    else:
        uv = line
        g = _pixel_of(uv)
        inside = ((g >= 0) & (g < [cam.width, cam.height])).all(1)
        c, r = np.where(inside[:, None], g, 0).T
        z = np.where(inside, D[r, c], np.nan)
    num = None if ids is None else ids[r, c].astype(np.int64)
    n = len(uv)
    other = np.zeros(n, bool) if object_id is None else (num != object_id) & np.isfinite(z)
    seen = {} if num is None else {int(i): int(k) for i, k in zip(*np.unique(num[np.isfinite(z)], return_counts=True))}
    z = np.where(other, np.nan, z)
    n_off, note = 0, ""
    if one_surface:
        if line is not None:
            raise ValueError("%s: one_surface needs an area, not a contour with fill=False" % op)
        had = np.isfinite(z)
        keep, note = _one_plane(cam, uv, z, at_xy, depth_sd, op)
        n_off = int((had & ~keep).sum())
        z = np.where(keep, z, np.nan)
    elif at_xy is not None or depth_sd is not None:
        raise ValueError("%s: at_xy and depth_sd belong to one_surface=True" % op)
    p = view_pixels_to_points(cam, uv, z)
    ok = p["ok"]
    X, d = p["points"], _camera_rays(cam, uv) @ cam.R if n else np.zeros((0, 3))
    why = note
    if not ok.any() and not note:
        why = ("the region has no pixels in the picture" if n == 0 else
               "object %s is not seen in the region" % object_id if other.any() else "no pixel of the region has a depth")
    out = {"n_pixels": n, "n_missing": int((~ok & ~other).sum()) - n_off, "n_other": int(other.sum()),
           "n_off_surface": n_off, "objects": seen,
           "frame": _surface_frame(X[ok], d[ok], p["depth"][ok], cam), "reason": why}
    s = ok if line is None else slice(None)
    return {"points": X[s], "uv": uv[s], "object_id": None if num is None else num[s], **out}


def _seed_plane(px, A, y, seed, s, shape):
    """指した画素 ``seed`` が載る面を、その画素から育てて求める。-> ``(平面, 面の画素 (bool), 雑音)`` か None。

    ``px`` (N,2) = (列, 行)、``A`` = (x, y, 1)、``y`` = 1/深さ。まず、その画素を含む小さい窓のうち 1 枚の平面に一番よく合うものを
    選ぶ。面の縁の画素でも、自分の面の側に寄った窓がある。次に、平面の予測の誤差の範囲で、つながった画素だけを足して広げる。
    """
    from scipy import ndimage
    H, W = shape
    at = np.full(shape, -1)
    at[px[:, 1], px[:, 0]] = np.arange(len(px))
    u, v = px[seed]
    B = A - A[seed] * [1, 1, 0]                              # 指した画素を原点に(遠い画素への外挿の誤差が正しく出る)
    best = None
    # とがった角や 1 画素の幅の所では、その画素を含む窓が無い。2 画素までずれた窓の平面が、その画素の深さを言い当てればよい
    for w, out in ((5, 0), (3, 0), (2, 0), (5, 2), (3, 2)):
        for i in range(-out, w + out):
            for j in range(-out, w + out):
                k = at[max(v - i, 0):max(v - i + w, 0), max(u - j, 0):max(u - j + w, 0)].ravel()
                k = k[k >= 0]
                if len(k) < max(4, 0.6 * w * w):
                    continue
                span = float(np.ptp(y[k]))
                # 2 行(2 列)だけの窓では、段差をまたぐ急な平面もぴったり合う
                if (len(np.unique(px[k, 0])) < 3 or len(np.unique(px[k, 1])) < 3) and span > 0.05 * float(y[k].max()):
                    continue
                U, d, Vt = np.linalg.svd(B[k], full_matrices=False)
                if d[2] <= 1e-10 * d[0]:
                    continue
                p = Vt.T @ ((U.T @ y[k]) / d)
                rms = float(np.sqrt(((B[k] @ p - y[k]) ** 2).sum() / (len(k) - 3)))
                off = 5 * s if not out else 4 * max(rms, s) * np.sqrt(1 + ((Vt[:, 2] / d) ** 2).sum())
                if rms <= 3 * s and abs(p[2] - y[seed]) <= off and (best is None or (max(rms, s), span) < best[0]):
                    best = (max(rms, s), span), k
        if best is not None:
            break
    if best is None:
        return None
    s = best[0][0]
    good = np.zeros(len(px), bool)
    good[best[1]] = True
    far = np.abs(px - px[seed]).max(1)
    rho = 3.0
    while True:
        near = np.flatnonzero(far <= rho)
        for _ in range(5):
            U, d, Vt = np.linalg.svd(B[good], full_matrices=False)
            if d[2] <= 1e-10 * d[0]:
                return None
            p = Vt.T @ ((U.T @ y[good]) / d)
            tol = 4 * s * np.sqrt(1 + ((B[near] @ Vt.T / d) ** 2).sum(1))
            g = np.zeros(shape, bool)
            i = near[np.abs(B[near] @ p - y[near]) <= tol]
            g[px[i, 1], px[i, 0]] = True
            g[v, u] = True
            lab = ndimage.label(g, np.ones((3, 3)))[0]
            new = lab[px[:, 1], px[:, 0]] == lab[v, u]
            if new.sum() < 4 or np.linalg.matrix_rank(B[new]) < 3:
                return None
            if np.array_equal(new, good):
                break
            good = new
        if rho >= far.max():
            break
        rho *= 1.5
    p = np.linalg.lstsq(B[good], y[good], rcond=None)[0]
    return np.array([p[0], p[1], p[2] - p[0] * A[seed, 0] - p[1] * A[seed, 1]]), good, s


def _one_plane(cam, uv, z, at, sd, op) -> tuple:
    """深さのある画素のうち、1 枚の平面に乗るもの(bool)と説明。平面の上では 1/z が正規化した座標の一次式。"""
    from scipy import ndimage
    shape = cam.shape
    c, r = uv.astype(np.int64).T
    ok = np.isfinite(z)
    keep = np.zeros(len(z), bool)
    ray = _camera_rays(cam, uv) if len(uv) else np.zeros((0, 3))
    ok &= np.isfinite(ray).all(1)
    if ok.sum() < 9:
        return keep, "one_surface needs at least 9 pixels with a depth, the region has %d" % ok.sum() if ok.any() else ""
    idx = np.flatnonzero(ok)
    A, y = np.stack([ray[idx, 0], ray[idx, 1], np.ones(len(idx))], 1), 1.0 / z[idx]
    pool = np.arange(len(idx))
    seed = None
    if at is not None:
        q = _pixels(at, op)
        if len(q) != 1 or not np.isfinite(q).all():
            raise ValueError("%s: at_xy must be one pixel (column, row)" % op)
        gap = np.hypot(*(uv[idx] - q[0]).T)
        seed = int(np.argmin(gap))
        if gap[seed] > 1.5:
            raise ValueError("%s: at_xy (%g, %g) is not on a pixel of the region with a depth" % (op, *q[0]))
        if (uv[idx[seed]] != _pixel_of(q[0])).any():         # その画素に深さが無い: 隣の画素のうち、多い方の面のもの
            k = np.flatnonzero(gap <= 1.5)
            seed = int(k[np.argsort(y[k], kind="stable")[len(k) // 2]])
        pool = pool[gap <= max(6.0, np.sort(gap)[min(len(gap), 60) - 1])]
    img = np.full(shape, np.nan)
    img[r[idx], c[idx]] = y
    if sd is None:                                       # 2 階の差は平面の上で 0、雑音では sqrt(6) 倍
        dd = np.concatenate([(img[:, 2:] - 2 * img[:, 1:-1] + img[:, :-2]).ravel(), (img[2:] - 2 * img[1:-1] + img[:-2]).ravel()])
        dd = dd[np.isfinite(dd)]
        s = 1.4826 * float(np.median(np.abs(dd))) / np.sqrt(6) if len(dd) else 0.0
    else:
        s = float(sd) / float(np.median(z[ok])) ** 2
        if not (np.isfinite(s) and s >= 0):
            raise ValueError("%s: depth_sd must be >= 0" % op)
    s = max(s, 1e-7 * float(np.median(y)))
    rng = np.random.default_rng(0)
    sub = np.arange(len(idx)) if len(idx) <= 4000 else np.sort(rng.choice(len(idx), 4000, replace=False))
    if at is not None:
        sub = pool
    best, plane = -1, None
    for _ in range(300):
        t = rng.choice(pool, 3, replace=False)
        if abs(np.linalg.det(A[t])) < 1e-14:
            continue
        p = np.linalg.solve(A[t], y[t])
        k = int((np.abs(A[sub] @ p - y[sub]) < 2.5 * s).sum())
        if k > best:
            best, plane = k, p
    weight = np.zeros(shape)
    weight[r[idx], c[idx]] = 1.0

    def nine(a):
        return ndimage.uniform_filter(a, 3, mode="constant") * 9

    def settle(plane, s):
        """平面 -> それに載る、つながった画素。画素で平面を解き直すのをくり返す。"""
        good = np.zeros(len(idx), bool)
        for _ in range(15):
            e = np.zeros(shape)
            e[r[idx], c[idx]] = A @ plane - y
            here = weight * (np.abs(e) <= 25 * s)        # はっきり別の面にある画素は、縁の画素の平均にも多数決にも入れない
            cnt = nine(here)
            m = nine(e * here) / np.maximum(cnt, 1)
            # 平均のずれは雑音の 3 倍 / sqrt(画素数) まで、1 画素だけのずれは 5 倍まで
            g = (np.abs(m) <= 3 * s / np.sqrt(np.maximum(cnt, 1))) & (np.abs(e) <= 5 * s) & (weight > 0)
            # 雑音で落ちた穴を埋め、面から離れてたまたま合った画素を落とす
            g = (nine(g.astype(np.float64)) >= 0.5 * cnt + 0.25) & (here > 0)
            lab, k = ndimage.label(g)
            if not k:
                break
            n = lab[r[idx[seed]], c[idx[seed]]] if seed is not None else 0
            if n == 0:
                if seed is not None:
                    near = lab[r[idx[pool]], c[idx[pool]]]
                    near = near[near > 0]
                    n = int(np.bincount(near).argmax()) if len(near) else 0
                n = n or int(np.bincount(lab.ravel())[1:].argmax()) + 1
            new = (lab == n)[r[idx], c[idx]]
            if new.sum() < 3 or np.array_equal(new, good):
                break
            good = new
            plane = np.linalg.lstsq(A[good], y[good], rcond=None)[0]
        return good, plane

    good, note = np.zeros(len(idx), bool), ""
    if plane is not None:
        good, plane = settle(plane, s)
    if seed is not None and not (good[seed] and abs(A[seed] @ plane - y[seed]) <= 5 * s):
        # 広い面に引かれた。深さの雑音は、指した画素の深さで 1/z に直す
        k = float((y[seed] / np.median(y)) ** 2)
        grown = _seed_plane(np.stack([c[idx], r[idx]], 1), A, y, seed,
                            max(s * (k if sd is not None else max(k, 1.0)), 1e-7 * float(y[seed])), shape)
        if grown is not None:
            good, _ = settle(grown[0], grown[2])
            if (good & grown[1]).sum() < 0.5 * grown[1].sum():
                good = grown[1]                          # 小さい面: 多数決で痩せる前のもの
            good[seed] = True
        elif good.any():
            # 深さの近い隣が、返そうとしている面の外にもある: 飛んだ 1 画素ではなく、1 画素の幅の別の面
            alone = np.abs(np.stack([c[idx], r[idx]], 1) - [c[idx[seed]], r[idx[seed]]]).max(1) == 1
            alone = not (alone & ~good & (np.abs(y - y[seed]) <= max(5 * s, 0.05 * y[seed]))).any()
            if alone:
                note = "the depth at at_xy stands alone; this is the surface around it"
            else:
                good[:] = False
                note = "the surface at at_xy is too narrow in the picture to tell its plane"
    if not good.any() and not note:
        note = "no flat surface was found in the region"
    keep[idx[good]] = True
    return keep, note


def _surface_frame(X, d, depth, cam):
    """見えている点の組(視線 ``d``、深さ)-> 平らな板とみなした位置・向き・幅。"""
    if len(X) < 3:
        return None
    size = float(np.ptp(X, axis=0).max())
    w = np.ones(len(X)) / len(X)
    if not size > 0:
        return None
    for _ in range(3):                                   # 面の向き -> 1 画素の面積 -> 重みつきで解き直す
        c = w @ X
        val, vec = np.linalg.eigh((X - c).T @ ((X - c) * w[:, None]))
        if val[1] <= 1e-12 * val[2]:
            return None
        nrm = vec[:, 0]
        off = (X - c) @ nrm
        rms = float(np.sqrt(w @ off ** 2))
        w = depth ** 2 / np.maximum(np.abs(d @ nrm), 1e-3)       # 1 画素が面の上で占める面積(d は深さ 1 あたりの進み)
        w /= w.sum()
    if nrm @ d.mean(0) > 0:
        nrm = -nrm
    long = vec[:, 2] * np.sign(vec[np.argmax(np.abs(vec[:, 2])), 2])
    ax = np.stack([long, np.cross(nrm, long), nrm])
    # 幅: 視線と板の交点で測る。板がほとんど真横なら点そのもの
    dn = d @ nrm
    e = (X - c) @ ax.T
    if (np.abs(dn) > 1e-2).all():
        e = e + (((c - X) @ nrm) / dn)[:, None] * (d @ ax.T)
    q = view_points_to_pixels(cam, c[None] + 1e-4 * size * np.array([[0, 0, 0], ax[0], ax[1]]))["uv"]
    with np.errstate(divide="ignore", invalid="ignore"):
        tol = 1e-4 * size / np.hypot(*(q[1:] - q[0]).T)
    return {"center": c, "axes": ax, "extent": np.ptp(e[:, :2], axis=0), "extent_tol": tol, "flatness": rms,
            "axes_ok": bool(np.sqrt(val[2] / val[1]) > 1.05)}


def view_box_to_floor(cam, box_xyxy, floor_point=(0.0, 0.0, 0.0), floor_normal=(0.0, 0.0, 1.0)) -> dict:
    """検出の矩形から、物が立つ床の上の位置と、その幅・高さを求める。

    ``box_xyxy`` (N,4) か (4,) = (列0, 行0, 列1, 行1)、物の縁の位置。床は ``floor_point`` を通り ``floor_normal`` を上とする平面。

    仮定(これが外れると答えも外れる): 物は床に立ち、矩形の下の辺が床との境で、画像の下は床の下の向き(カメラが横倒しでない)。
    ``foot`` (N,3) は下の辺の中央の視線と床の交点で、**カメラに近い側の接点**。物の中心は奥行きの半分だけ奥にある。
    ``width``・``height`` は、``foot`` に立つカメラ向きの鉛直の板に矩形を写した幅と高さ(奥行きの無い板とみなした値)。
    ``distance``: カメラの真下から ``foot`` までの、床の上の距離。

    ``ok`` と ``reason``: 下の辺が画像の下の縁に掛かる(足元が切れている)、視線が床に当たらない(地平線より上)、床がカメラより
    上にある、では値を NaN にして理由を書く。上・左右が切れている時は ``foot`` は使えるが、``height`` / ``width`` は NaN
    (左右が切れると下の辺の中央もずれるので ``foot`` も NaN)。
    """
    op = "view_box_to_floor"
    cam = _need_cam(cam, op)
    b = np.asarray(box_xyxy, np.float64)
    b = b[None] if b.shape == (4,) else b
    if b.ndim != 2 or b.shape[1] != 4 or not np.isfinite(b).all() or (b[:, 2:] <= b[:, :2]).any():
        raise ValueError("%s: box_xyxy must be (N, 4) = (column0, row0, column1, row1) with column0 < column1, row0 < row1" % op)
    p0, up = _points(floor_point, "floor_point", op)[0], _unit(floor_normal, "floor_normal", op)
    n, O = len(b), cam.center
    high = float((O - p0) @ up)
    mid = (b[:, 0] + b[:, 2]) / 2

    def rays(u, v):
        return view_pixels_to_rays(cam, np.stack([u, v], 1))["per_depth"]

    dn = rays(mid, b[:, 3])
    with np.errstate(divide="ignore", invalid="ignore"):
        z = -high / (dn @ up)
        foot = O + z[:, None] * dn
        flat = foot - O + high * up                             # 床の上の、カメラの真下 -> 足元
        dist = np.linalg.norm(flat, axis=1)
        toward = flat / dist[:, None]

        def on_board(u, v):
            d = rays(u, v)
            s = dist / np.einsum("ij,ij->i", d, toward)
            return O + np.where(s > 0, s, np.nan)[:, None] * d

        side = np.cross(toward, up)
        width = np.abs(np.einsum("ij,ij->i", on_board(b[:, 2], b[:, 3]) - on_board(b[:, 0], b[:, 3]), side))
        height = (on_board(mid, b[:, 1]) - p0) @ up
    cut = {"left": b[:, 0] <= -0.5, "right": b[:, 2] >= cam.width - 0.5, "top": b[:, 1] <= -0.5,
           "bottom": b[:, 3] >= cam.height - 0.5}
    why = []
    for i in range(n):
        if high <= 0:
            why.append("the camera is not above the floor")
        elif cut["bottom"][i]:
            why.append("the foot is cut off by the lower edge of the picture")
        elif cut["left"][i] or cut["right"][i]:
            why.append("the box is cut off at the side of the picture")
        elif not (np.isfinite(z[i]) and z[i] > 0):
            why.append("the lower edge of the box is not on the floor (above the horizon)")
        else:
            why.append("")
    ok = np.array([not w for w in why], bool)
    foot[~ok] = np.nan
    for a in (width, height, dist, z):
        a[~ok] = np.nan
    height[cut["top"]] = np.nan
    why = [w or ("height unknown: the box is cut off at the upper edge" if cut["top"][i] else "") for i, w in enumerate(why)]
    return {"foot": foot, "width": width, "height": height, "distance": dist, "depth": z, "ok": ok, "reason": why}


# --------------------------------------------------------------------------- #
# D. 番号と色を運ぶ / carrying numbers and colours                             #
# --------------------------------------------------------------------------- #
#: :func:`view_visible_points` の ``state``。
VISIBLE_STATES = ("visible", "hidden", "outside the picture", "behind the camera", "outside the lens formula",
                  "no depth there", "in front of the seen surface", "facing away")


def view_visible_points(cam, points, depth, *, tol=None, normals=None) -> dict:
    """世界の点が、この深さ画像のカメラから見えているか。

    ``depth``: (H,W) の深さ画像か :func:`view_render` の返り値(場面の全部の物を入れたもの)。``tol``: 点の深さと画像の深さの差を
    同じ面とみなす幅 [世界の単位]。None なら点の深さの 0.5 %。斜めの面では 1 画素の中でも深さが変わるので、隣の画素との差
    (上下・左右の小さい側)の分を足して比べる。

    返り値(N 個): ``visible``・``state``(``"visible"`` / ``"hidden"`` / ``"outside the picture"`` / ``"behind the camera"`` /
    ``"outside the lens formula"`` / ``"no depth there"`` / ``"in front of the seen surface"`` = 画像はその点の奥を見ている。
    物が動いたか、姿勢が合っていない)/ ``"facing away"``・``uv``・``depth``・``gap``(点の深さ - 画像の深さ。正なら手前に何かある)。

    ``normals`` (N,3)(世界、外向き)を渡すと、カメラに背を向けた点を ``"facing away"`` として除く。渡さない時、丸い物の輪郭の
    すぐ裏や、薄い板の裏の点は、見えている面から ``tol`` 以内なので見えていると判定される。
    """
    op = "view_visible_points"
    cam = _need_cam(cam, op)
    D = _depth_image(cam, depth, op)
    if tol is not None and not (np.isfinite(tol) and tol >= 0):
        raise ValueError("%s: tol must be >= 0" % op)
    p = view_points_to_pixels(cam, points)
    n = len(p["depth"])
    ins = p["in_image"]
    g = np.where(ins[:, None], p["uv"], 0.0)
    c, r = np.clip(_pixel_of(g), 0, [cam.width - 1, cam.height - 1]).T
    E = np.pad(D, 1, constant_values=np.nan)
    d = D[r, c]

    def slope(a, b):
        m = np.fmin(np.abs(a - d), np.abs(b - d))
        return np.where(np.isfinite(m), m, 0.0)

    allow = (0.005 * np.abs(p["depth"]) if tol is None else tol) + slope(E[r + 1, c], E[r + 1, c + 2]) + slope(E[r, c + 1], E[r + 2, c + 1])
    gap = np.where(ins, p["depth"] - d, np.nan)
    known = ins & np.isfinite(d)
    code = np.full(n, 0)
    if normals is not None:
        N = _points(normals, "normals", op) if np.size(normals) else np.zeros((0, 3))
        if len(N) != n:
            raise ValueError("%s: %d normals for %d points" % (op, len(N), n))
        code[known & (np.einsum("ij,ij->i", N, cam.center - _points(points, "points", op)) <= 0)] = 7
    code[known & (gap > allow)] = 1
    code[known & (gap < -allow)] = 6
    code[ins & ~known] = 5
    code[~ins] = 2
    code[p["in_front"] & ~p["in_lens"]] = 4
    code[~p["in_front"]] = 3
    return {"visible": code == 0, "state": [VISIBLE_STATES[i] for i in code], "uv": p["uv"], "depth": p["depth"], "gap": gap}


def _view_list(views, op) -> list:
    """[(camera, image, depth), ...] -> 検査済みの list と、番号か色か。"""
    if isinstance(views, tuple) and len(views) in (2, 3) and isinstance(views[0], CameraModel):
        views = [views]
    if not isinstance(views, (list, tuple)) or not len(views):
        raise ValueError("%s: views must be a list of (camera, image, depth)" % op)
    out, kinds = [], set()
    for i, v in enumerate(views):
        if not isinstance(v, (tuple, list)) or len(v) != 3:
            raise ValueError("%s: view %d must be (camera, image, depth); without a depth image a hidden point cannot be "
                             "told from a seen one" % (op, i))
        cam, img, dep = v
        _need_cam(cam, op)
        if np.ma.is_masked(img):
            raise ValueError("%s: image %d has masked pixels; give them a number of their own" % (op, i))
        a = np.asarray(img)
        if a.shape[:2] != cam.shape or a.ndim not in (2, 3) or (a.ndim == 3 and a.shape[2] != 3):
            raise ValueError("%s: image %d is %r but the camera makes %r" % (op, i, a.shape, cam.shape))
        if a.ndim == 2 and not (np.issubdtype(a.dtype, np.integer) or a.dtype == bool):
            raise ValueError("%s: image %d is a grey image of type %s; pass whole numbers (labels) or colours (H, W, 3)"
                             % (op, i, a.dtype))
        kinds.add("color" if a.ndim == 3 else "label")
        if a.ndim == 3:
            a = a / 255.0 if a.dtype == np.uint8 else a.astype(np.float64)
        else:
            a = a.astype(np.int64)
        out.append((cam, a, _depth_image(cam, dep, op)))
    if len(kinds) != 1:
        raise ValueError("%s: mix of label images and colour images" % op)
    return out, kinds.pop()


def _vote(item, label, weight, n):
    """(物の番号, 票の番号, 重み) -> 一番多い番号・その票・2 位の票・全部の票。同数は決めない (-1)。"""
    win, a, b, tot = np.full(n, -1, np.int64), np.zeros(n), np.zeros(n), np.bincount(item, weight, n)
    if len(item):
        u, inv = np.unique(np.stack([item, label], 1), axis=0, return_inverse=True)
        w = np.bincount(inv.ravel(), weight)
        o = np.lexsort((-w, u[:, 0]))
        it, w, lb = u[o, 0], w[o], u[o, 1]
        first = np.flatnonzero(np.r_[True, it[1:] != it[:-1]])
        win[it[first]], a[it[first]] = lb[first], w[first]
        sec = first + 1
        sec = sec[(sec < len(it))]
        sec = sec[it[sec] == it[sec - 1]]
        b[it[sec]] = w[sec]
        win[(a == b) & (a > 0)] = -1
    return win, a, b, tot


def _carried(kind, item, value, weight, n, empty):
    """票をまとめて返り値にする。"""
    seen = np.bincount(item, minlength=n) if len(item) else np.zeros(n, np.int64)
    out = {"n_views": seen}
    if kind == "color":
        s = np.stack([np.bincount(item, weight * value[:, k], n) for k in range(3)], 1)
        w = np.bincount(item, weight, n)[:, None]
        with np.errstate(divide="ignore", invalid="ignore"):
            m = s / w
            var = np.stack([np.bincount(item, weight * (value[:, k] - m[item, k]) ** 2, n) for k in range(3)], 1) / w
        out.update(color=m, spread=np.sqrt(var).max(1), ok=seen > 0, reason=[empty(i) if seen[i] == 0 else "" for i in range(n)])
        return out
    win, a, b, tot = _vote(item, value, np.ones(len(item)), n)
    out.update(label=win, n_agree=np.where(win >= 0, a, 0).astype(np.int64),
               n_disagree=np.where(win >= 0, tot - a, tot).astype(np.int64), ok=win >= 0)
    out["reason"] = ["" if win[i] >= 0 else (empty(i) if seen[i] == 0 else "the views do not agree: a tie") for i in range(n)]
    return out


def view_carry_to_points(views, points, *, tol=None, normals=None) -> dict:
    """画像の番号か色を、点群の点へ運ぶ(何枚でも)。

    ``views``: ``[(camera, image, depth), ...]``。``image`` は番号の画像(整数 (H,W)、番号は 0 以上)か色の画像 (H,W,3)
    (0..1、uint8 は 255 で割る)。``depth`` はそのカメラの深さ画像。深さが要るのは、隠れた点に手前の物の番号を付けないため
    (見えているかは :func:`view_visible_points`、``tol``・``normals`` も同じ。法線があれば渡すと、輪郭のすぐ裏の点に
    隣の物の番号が付かない)。

    番号: 点が見えている画像ごとに 1 票、多数決。番号は振り直さない。0(何も無い)も画像の答えなので 1 票に数える。
    返り値(N 個): ``label``(**決まらない点は -1**: どの画像にも見えないか、同数)・``n_views``(見えていた画像の数)・
    ``n_agree``(選んだ番号の票)・``n_disagree``(食い違った票)・``ok``・``reason``・``n_hidden``・``n_outside``。
    色: ``color`` (N,3) は見えた画像の平均、``spread`` は画像の間の標準偏差(3 色の最大)、見えない点は NaN。
    """
    op = "view_carry_to_points"
    vs, kind = _view_list(views, op)
    P = _points(points, "points", op) if np.size(points) else np.zeros((0, 3))
    n = len(P)
    item, value, hid, outs = [], [], np.zeros(n, np.int64), np.zeros(n, np.int64)
    for cam, img, dep in vs:
        s = view_visible_points(cam, P, dep, tol=tol, normals=normals)
        k = np.flatnonzero(s["visible"])
        c, r = np.clip(_pixel_of(s["uv"][k]), 0, [cam.width - 1, cam.height - 1]).T
        if kind == "label" and len(k) and img[r, c].min() < 0:
            raise ValueError("%s: a label image holds negative numbers; -1 is kept for 'undecided'" % op)
        item.append(k)
        value.append(img[r, c])
        st = np.array(s["state"], dtype=object)
        hid += np.isin(st, ("hidden", "facing away"))
        outs += np.isin(st, VISIBLE_STATES[2:5])
    m = len(vs)

    def empty(i):
        return "not seen in any of the %d pictures: hidden in %d, outside %d, no matching depth in %d" % (
            m, hid[i], outs[i], m - hid[i] - outs[i])

    item, value = np.concatenate(item), np.concatenate(value)
    return {**_carried(kind, item, value, np.ones(len(item)), n, empty), "n_hidden": hid, "n_outside": outs}


def view_carry_to_faces(views, V, F, *, tol=None) -> dict:
    """画像の番号か色を、何枚でもまとめて、メッシュの面 1 枚ずつへ運ぶ。

    ``views``・``tol``・決まり方は :func:`view_carry_to_points` と同じ。画像ごとに、その面が写っていて手前に何も無い画素の
    多数決(色は平均)で 1 票を作り、画像の間で多数決する。1 画素にも満たない面は、重心が見えていればその画素で票を作る。

    返り値(面ごと): ``label``(決まらない面は -1)か ``color``・``n_views``・``n_agree``・``n_disagree``・``ok``・``reason``・
    ``n_pixels``(見えた画素の合計)・``mixed``(画像の中で票が割れた画素の割合。大きい面に 2 つの物が写っている印)。
    1 つの画像の中で同数の時は、その画像は票を出さない。
    """
    op = "view_carry_to_faces"
    vs, kind = _view_list(views, op)
    o = _objects([{"mesh": (V, F)}], op)[0]
    V, F = o["V"], o["F"]
    n = len(F)
    mid = V[F].mean(1) if n else np.zeros((0, 3))
    item, value, npx, mix = [], [], np.zeros(n, np.int64), np.zeros(n)
    for cam, img, dep in vs:
        if not n:
            break
        g = view_render(cam, [{"mesh": (V, F)}])
        f = g["face_id"].ravel()
        pix = np.flatnonzero(f >= 0)
        s = view_visible_points(cam, g["xyz"].reshape(-1, 3)[pix], dep, tol=tol)["visible"]
        pix = pix[s]
        f = f[pix]
        rest = np.flatnonzero(np.bincount(f, minlength=n) == 0)       # 画素に写らない小さい面
        q = view_visible_points(cam, mid[rest], dep, tol=tol)
        s = q["visible"].copy()
        k = np.flatnonzero(s)                                         # 自分のメッシュに隠れていないか(視線で厳密に)
        i, _, z = _cast_faces(_camera_rays(cam, q["uv"][k])[:, :2], (V @ cam.R.T + cam.t)[F], True)
        near = np.full(len(k), np.inf)
        near[i] = z
        s[k[near < q["depth"][k] * (1 - 1e-6)]] = False
        c, r = np.clip(_pixel_of(np.where(s[:, None], q["uv"], 0)), 0, [cam.width - 1, cam.height - 1]).T
        pix, f = np.concatenate([pix, (r * cam.width + c)[s]]), np.concatenate([f, rest[s]])
        npx += np.bincount(f, minlength=n)
        got = np.unique(f)
        if kind == "label":
            a = img.ravel()[pix]
            if len(a) and a.min() < 0:
                raise ValueError("%s: a label image holds negative numbers; -1 is kept for 'undecided'" % op)
            win, top, _, tot = _vote(f, a, np.ones(len(f)), n)
            mix += tot - top
            got = got[win[got] >= 0]
            value.append(win[got])
        else:
            a = img.reshape(-1, 3)[pix]
            w = np.bincount(f, minlength=n)[got]
            value.append(np.stack([np.bincount(f, a[:, k], n)[got] / w for k in range(3)], 1))
        item.append(got)
    item = np.concatenate(item) if item else np.zeros(0, np.int64)
    value = np.concatenate(value) if value else np.zeros((0, 3) if kind == "color" else 0)

    def empty(i):
        return "every picture is split evenly on this face" if npx[i] else "not seen in any of the %d pictures" % len(vs)

    return {**_carried(kind, item, value, np.ones(len(item)), n, empty), "n_pixels": npx, "mixed": mix / np.maximum(npx, 1)}


def view_carry_to_image(cam, depth, views, *, tol=None) -> dict:
    """ほかのカメラの画像の番号か色を、このカメラの画素へ運ぶ。

    ``cam``・``depth``: 行き先のカメラと、その深さ画像。各画素が見ている 3-D の点を求め、:func:`view_carry_to_points` で
    ``views``(元の画像)から番号を集める。元の画像から隠れている所には付けない。3-D の物・面・点の番号をそのまま画像に
    したい時は :func:`view_render` の ``object_id``・``face_id``・``point_id`` を使う。

    返り値は :func:`view_carry_to_points` と同じ名前の (H,W) の画像(``label`` は決まらない所 -1、``color`` は NaN)。
    ``reason`` の代わりに ``why`` (H,W): 0 = 決まった、1 = この画素に深さが無い、2 = 元のどの画像からも隠れている、
    3 = 元のどの画像の外でもある、4 = 同数、5 = その他(深さが合わない、理由が画像ごとに違う)。
    """
    op = "view_carry_to_image"
    cam = _need_cam(cam, op)
    D = _depth_image(cam, depth, op).ravel()
    vs, kind = _view_list(views, op)
    P = view_pixels_to_points(cam, _image_uv(cam), D)
    k = np.flatnonzero(P["ok"])
    r = view_carry_to_points(vs, P["points"][k], tol=tol)
    why = np.ones(len(D), np.int64)
    m = len(vs)
    why[k] = np.select([r["ok"], r["n_views"] > 0, r["n_hidden"] == m, r["n_outside"] == m], [0, 4, 2, 3], 5)
    out = {"why": why.reshape(cam.shape)}
    for a, none in (("label", -1), ("color", np.nan), ("spread", np.nan), ("n_views", 0), ("n_agree", 0), ("n_disagree", 0)):
        if a in r:
            img = np.full((len(D),) + r[a].shape[1:], none, r[a].dtype)
            img[k] = r[a]
            out[a] = img.reshape(cam.shape + r[a].shape[1:])
    return out


# --------------------------------------------------------------------------- #
# E. 見えている割合 / how much is seen                                         #
# --------------------------------------------------------------------------- #
def _corners(r):
    """物を囲む点(世界)。限りない物は None。"""
    k = r["kind"]
    if k == "mesh":
        return r["V"][np.unique(r["F"])]
    if k == "points":
        return r["P"]
    if k in ("plane", "gs"):
        return None
    p = r["prim"]
    h = p["half"] if k == "box" else np.array([p["radius"], p["radius"], p["radius"] if k == "sphere" else p["height"] / 2])
    g = np.array([[i, j, m] for i in (-1, 0, 1) for j in (-1, 0, 1) for m in (-1, 0, 1)], np.float64)
    return p["c"] + (g * h) @ p["R"]


def view_visible_share(cam, objects) -> dict:
    """物ごとに、見えている・隠れている・画面の外の割合と、何に隠されているかを出す。

    ``objects`` は :func:`view_render` と同じ。物を 1 つだけで描いた時の画素(画面の外まで広げて数える)を全体とし、それを
    見えている・他の物に隠れている・画面の外、の 3 つに分ける。画素で数えるので「カメラから見た面積」の割合で、裏側の面は
    数えない。

    返り値: ``objects`` = dict の list(渡した順): ``id``・``kind``・``name``・``visible``・``hidden``・``outside``・``total``
    (画素数)・``share`` = visible / total(分からない時は NaN)・``hidden_by``({隠している物の番号: 画素数})・``state``・
    ``reason``。``state``: ``"visible"``(全部)/ ``"partly hidden"`` / ``"cut by the picture edge"`` /
    ``"partly hidden and cut by the picture edge"`` / ``"hidden"`` / ``"outside the picture"`` / ``"behind the camera"`` /
    ``"too small"``(1 画素にも当たらない)。ほかに ``view``(全部を描いた :func:`view_render` の返り値)。

    ``share`` が NaN になる時: 限りない平面、3DGS、カメラの面をまたぐ物・ゆがみの式の外まで広がる物・画面の 3 倍より大きくはみ出す物
    (全体の画素数が決まらない)。``visible`` と ``hidden`` はその時も正しい。3DGS は ``visible`` だけで、他は -1。
    """
    op = "view_visible_share"
    cam = _need_cam(cam, op)
    obj = _objects(objects, op)
    src = [objects] if isinstance(objects, (dict, tuple)) else list(objects)
    src = [dict(o) if isinstance(o, dict) else {"mesh": o} for o in src]
    view = view_render(cam, objects)
    ids = view["object_id"]
    out = []
    for r, o in zip(obj, src):
        i = r["id"]
        row = {"id": i, "kind": r["kind"], "name": r["name"], "visible": int((ids == i).sum()), "hidden": 0, "outside": 0,
               "total": 0, "share": np.nan, "hidden_by": {}, "state": "", "reason": ""}
        out.append(row)
        if r["kind"] == "gs":
            row.update(hidden=-1, outside=-1, total=-1, state="visible" if row["visible"] else "hidden",
                       reason="a gs object is only counted where it is seen")
            continue
        C = _corners(r)
        lo, hi, whole = np.array([0, 0]), np.array([cam.width, cam.height]), False
        if C is None:
            row["reason"] = "the object has no end"
        elif not len(C):
            row.update(state="too small", reason="the object is empty")
            continue
        else:
            q = view_points_to_pixels(cam, C)
            if (q["depth"] <= 0).all():
                row.update(state="behind the camera", reason="behind the camera", share=0.0)
                continue
            if not q["in_front"].all():
                row["reason"] = "the object reaches behind the camera; its full size in the picture is not defined"
            elif not q["in_lens"].all():
                row["reason"] = "the object reaches beyond the range of the distortion formula"
            else:
                m = 2 + int(np.ceil(r.get("radius_px", 0)))
                # 凸な形の縁は角の外へ出ない(ゆがみで曲がる分は、箱の 1/4 の余裕)
                pad = np.zeros(2) if cam.dist is None else 0.25 * np.ptp(q["uv"], axis=0)
                a, b = np.floor(q["uv"].min(0) - pad) - m, np.ceil(q["uv"].max(0) + pad) + m + 1
                size = hi.astype(np.float64)
                whole = bool((a > -3 * size).all() and (b < 4 * size).all())
                if whole:
                    lo, hi = a.astype(np.int64), b.astype(np.int64)
                else:
                    row["reason"] = "the object is much larger than the picture"
        # その物だけを、必要な窓で描く(主点をずらすだけで、画素の格子は同じ)
        K = cam.K.copy()
        K[:2, 2] -= lo
        w = CameraModel(K, int(hi[0] - lo[0]), int(hi[1] - lo[1]), cam.R, cam.t, cam.dist, cam.unit, cam.given)
        if r["kind"] == "points":                                 # 画素は同じ格子で選ぶ(境の点が隣の画素へ移らない)
            rr, cc = np.divmod(_splat(cam, r, lo, hi)[0], w.width)
        else:
            rr, cc = np.nonzero(view_render(w, [{**o, "id": 1}])["object_id"])
        rr, cc = rr + lo[1], cc + lo[0]
        ins = (rr >= 0) & (cc >= 0) & (rr < cam.height) & (cc < cam.width)
        got = ids[rr[ins], cc[ins]]
        over = got[(got != i) & (got > 0)]                        # 何も無い画素に隠される事は無い
        row["hidden"], row["outside"] = len(over), int((~ins).sum())
        row["hidden_by"] = {int(a): int(b) for a, b in zip(*np.unique(over, return_counts=True))}
        row["total"] = row["visible"] + row["hidden"] + row["outside"]
        v, h, x = row["visible"], row["hidden"], row["outside"] or not whole
        if whole and row["total"]:
            row["share"] = v / row["total"]
        if not row["total"]:
            row["state"] = "too small" if whole else "outside the picture"
        elif v:
            row["state"] = {(0, 0): "visible", (1, 0): "partly hidden", (0, 1): "cut by the picture edge",
                            (1, 1): "partly hidden and cut by the picture edge"}[int(h > 0), int(bool(x))]
        else:
            row["state"] = "hidden" if h else "outside the picture"
    return {"objects": out, "view": view}


# --------------------------------------------------------------------------- #
# F. 不確かさ / uncertainty                                                    #
# --------------------------------------------------------------------------- #
def view_point_uncertainty(cam, uv, depth=None, *, plane=None, pixel_sd=0.0, depth_sd=0.0, focal_sd=0.0, center_sd=0.0,
                           rotation_sd=0.0, position_sd=0.0) -> dict:
    """画素から出した 3-D の位置の誤差を、大きさと向きで。

    点は ``uv`` (N,2) と ``depth`` (N 個、光軸の向き) から、または ``plane=(point, normal)`` との交点(床の上の位置など)から出す。
    どちらか 1 つを渡す。誤差はどれも標準偏差で、互いに独立とみなす:

    ``pixel_sd`` [px] (u と v それぞれ)・``depth_sd`` [世界の単位] (1 つか N 個。ステレオなら ``z**2 * 視差の誤差 / (f * 基線)``)・
    ``focal_sd`` [px] (fx と fy に共通)・``center_sd`` [px] (cx, cy それぞれ)・``rotation_sd`` [rad] (カメラの x, y, z 軸の
    まわりそれぞれ。1 度は 0.01745)・``position_sd`` [世界の単位] (カメラの位置の x, y, z それぞれ)。

    返り値: ``points`` (N,3)・``cov`` (N,3,3)(世界の系)・``sd`` (N,3)(誤差の楕円体の半径、大きい順)・``axes`` (N,3,3)
    (行 = その向き、世界の単位ベクトル)・``sd_xyz`` (N,3)(世界の軸ごと)・``along_view`` (N,)(視線に沿った標準偏差)・
    ``by_source``({原因の名前: (N,) その原因だけの時の sqrt(trace)})・``main_source``(N 個、一番効く原因。誤差が全部 0 なら空)・
    ``ok``・``reason``。

    一次の伝播なので、誤差が小さい時の値。視線と面がなす角が誤差と同じくらい小さい所(遠くの床)では実際より小さく出るので、
    面と視線のなす角の誤差が角そのものの 1/5 を超える点には ``reason`` に書く(値は返す)。
    """
    op = "view_point_uncertainty"
    cam = _need_cam(cam, op)
    if (depth is None) == (plane is None):
        raise ValueError("%s: give either depth or plane=(point, normal)" % op)
    sds = {"pixel": pixel_sd, "focal length": focal_sd, "image centre": center_sd, "rotation": rotation_sd, "position": position_sd}
    for k, s in sds.items():
        if np.ndim(s) or not (np.isfinite(s) and s >= 0):
            raise ValueError("%s: the %s error must be one number >= 0" % (op, k))
    q = _pixels(uv, op) if np.size(uv) else np.zeros((0, 2))
    n = len(q)
    sz = np.asarray(depth_sd, np.float64).ravel()
    if len(sz) not in (1, n) or not (np.isfinite(sz) & (sz >= 0)).all():
        raise ValueError("%s: depth_sd must be one number or one per pixel, >= 0" % op)
    if plane is not None and sz.any():
        raise ValueError("%s: depth_sd has no effect on the intersection with a plane" % op)
    ry = view_pixels_to_rays(cam, q)
    d = ry["per_depth"]
    why = np.where(ry["ok"], "", "no viewing ray for this pixel").astype(object)
    if plane is None:
        z = _numbers(depth).ravel()
        if len(z) not in (1, n):
            raise ValueError("%s: %d depths for %d pixels" % (op, len(z), n))
        z = np.where(np.isfinite(z) & (z > 0), z, np.nan) * np.ones(n)
        why[ry["ok"] & ~np.isfinite(z)] = "no depth at this pixel"
    else:
        try:
            p0, m = plane
        except (TypeError, ValueError):
            raise ValueError("%s: plane must be (point, normal)" % op) from None
        p0, m = _points(p0, "plane point", op)[0], _unit(m, "plane normal", op)
        with np.errstate(divide="ignore", invalid="ignore"):
            z = ((p0 - cam.center) @ m) / (d @ m)
        z = np.where(np.isfinite(z) & (z > 0), z, np.nan)
        why[ry["ok"] & ~np.isfinite(z)] = "the viewing ray does not meet the plane in front of the camera"
    cols, name = [], []

    def add(what, v, s):
        cols.append(v * (np.ones(n) * s)[:, None])
        name.append(what)

    xc = _camera_rays(cam, q)
    ja, jb, jd = _distortion_jacobian(cam, xc[:, :2])
    fx, fy, skew = cam.K[0, 0], cam.K[1, 1], cam.K[0, 1]
    with np.errstate(divide="ignore", invalid="ignore"):
        det = ja * jd - jb * jb
        det = np.where(det > 0, det, np.nan)                       # 折り返しの上では画素の誤差が限りなく大きくなる
        inv = np.array([[jd, -jb], [-jb, ja]]) / det               # d(ゆがみの無い x, y) / d(ゆがんだ x, y)
    grad = []
    for e in ((1 / fx, 0.0), (-skew / (fx * fy), 1 / fy)):         # d(ゆがんだ x, y) / du, dv
        t = np.stack([inv[0, 0] * e[0] + inv[0, 1] * e[1], inv[1, 0] * e[0] + inv[1, 1] * e[1], np.zeros(n)], 1)
        grad.append(z[:, None] * (t @ cam.R))
        add("pixel", grad[-1], pixel_sd)
        add("image centre", grad[-1], center_sd)
    # 焦点距離が df 伸びると、同じ画素は、もとのカメラの画素で -(ゆがんだ x, y) df だけずれた所と同じ視線になる(skew があっても)
    yd = (q[:, 1] - cam.K[1, 2]) / fy
    xd = (q[:, 0] - cam.K[0, 2] - skew * yd) / fx
    add("focal length", -(xd[:, None] * grad[0] + yd[:, None] * grad[1]), focal_sd)
    add("depth", d, sz)
    for k in range(3):
        add("rotation", np.cross(np.eye(3)[k], z[:, None] * xc) @ cam.R, rotation_sd)
        add("position", np.broadcast_to(np.eye(3)[k], (n, 3)), position_sd)
    J = np.stack(cols, 2)                                          # (N, 3, 原因)
    if plane is not None:                                          # ずれた視線が面と交わる所まで、視線に沿って動かす
        with np.errstate(divide="ignore", invalid="ignore"):
            J = J - d[:, :, None] * (np.einsum("i,nij->nj", m, J) / (d @ m)[:, None])[:, None]
            ln = np.linalg.norm(d, axis=1)
            graze = np.arcsin(np.clip(np.abs(d @ m) / ln, 0, 1))
            wob = np.sqrt((pixel_sd ** 2 + center_sd ** 2) / cam.K[1, 1] ** 2 + rotation_sd ** 2)
        why[(why == "") & (wob > 0.2 * graze)] = "the ray is nearly parallel to the plane: the true error is larger and lopsided"
    X = ry["origin"] + z[:, None] * d
    ok = np.isfinite(X).all(1) & np.isfinite(J).all((1, 2))
    J = np.where(ok[:, None, None], J, 0.0)
    cov = np.einsum("nij,nkj->nik", J, J)
    val, vec = np.linalg.eigh(cov) if n else (np.zeros((0, 3)), np.zeros((0, 3, 3)))
    names = [s for s in dict.fromkeys(name)]
    by = {s: np.sqrt((J[:, :, [i for i, t in enumerate(name) if t == s]] ** 2).sum((1, 2))) for s in names}
    tab = np.stack([by[s] for s in names], 1)
    main = [names[int(np.argmax(t))] if good and t.any() else "" for t, good in zip(tab, ok)]
    dn = np.where(ok[:, None], d, 1.0)
    dn = dn / np.linalg.norm(dn, axis=1, keepdims=True)
    along = np.sqrt(np.maximum(np.einsum("ni,nij,nj->n", dn, cov, dn), 0))
    sd, ax = np.sqrt(np.maximum(val[:, ::-1], 0)), np.swapaxes(vec, 1, 2)[:, ::-1].copy()
    sx = np.sqrt(np.einsum("nii->ni", cov))
    for a in (X, cov, sd, ax, sx, along, *by.values()):
        a[~ok] = np.nan
    return {"points": X, "cov": cov, "sd": sd, "axes": ax, "sd_xyz": sx, "along_view": along, "by_source": by,
            "main_source": main, "ok": ok, "reason": why.tolist()}
