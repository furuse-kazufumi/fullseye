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

from dataclasses import dataclass, field

import numpy as np

import camera
from geometry_validation import check_rotation

__all__ = [
    "CameraModel", "camera_model", "camera_pose_convert", "camera_convention_find", "camera_conventions",
    "CAMERA_AXES", "POSE_DIRECTIONS",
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
    """カメラの姿勢 (4,4) を、ある決まりから別の決まりへ書き換える / rewrite a camera pose in another convention.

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
    """カメラ 1 個を作る / build one camera: K, image size, pose with its convention, lens distortion.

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
    """姿勢の数字がどの決まりかを、点と画素の組から見つける / which convention is this pose in?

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
    """今ある投影・描画の関数がどの決まりかの表(dict の list) / the convention each existing function uses.

    各行: ``function``・``axes``・``direction``・``pixel_order``(``"uv"`` = 列, 行 / ``"row_col"``)・``note``。
    :class:`CameraModel` の ``pose(axes, direction)`` にこの 2 つを渡せば、その関数に渡す 4x4 になる。
    画素の中心は、どれも整数(``pixel_center="integer"``)。
    """
    return [dict(zip(("function", "axes", "direction", "pixel_order", "note"), r)) for r in _CONVENTIONS]
