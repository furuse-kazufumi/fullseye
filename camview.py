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


# --------------------------------------------------------------------------- #
# 共通の部品 / shared parts                                                    #
# --------------------------------------------------------------------------- #
def _points(a, name, op) -> np.ndarray:
    P = np.asarray(a, np.float64)
    if P.shape == (3,):
        P = P[None]
    if P.ndim != 2 or P.shape[1] != 3:
        raise ValueError("%s: %s must be (N, 3), got shape %r" % (op, name, P.shape))
    if not np.isfinite(P).all():
        raise ValueError("%s: %s contains NaN or Inf" % (op, name))
    return P


def _pixels(a, op) -> np.ndarray:
    q = np.asarray(a, np.float64)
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


def _lens_limit(cam) -> float:
    """ゆがみの式が折り返す所の半径の 2 乗(正規化した座標)。その外の点は式では内側へ戻って写ってしまう。"""
    if cam.dist is None:
        return np.inf
    k1, k2, _, _, k3 = cam.dist
    s = np.roots([7 * k3, 5 * k2, 3 * k1, 1.0])
    s = s[np.abs(s.imag) < 1e-12 * (1 + np.abs(s.real))].real
    s = s[s > 0]
    return float(s.min()) if s.size else np.inf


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
    d[~(x * x + y * y <= _lens_limit(cam) * (1 + 1e-9))] = np.nan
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
    eps = 1e-9 * float(np.abs(z).max())
    if not eps > 0:
        return none
    lo, hi = np.full((len(Q), 2), np.inf), np.full((len(Q), 2), -np.inf)
    front = z > eps
    p = np.where(front[..., None], Q[:, :, :2] / np.where(front, z, 1.0)[..., None], np.nan)
    lo, hi = np.fmin(lo, np.fmin.reduce(p, axis=1)), np.fmax(hi, np.fmax.reduce(p, axis=1))
    cr = np.flatnonzero(front.any(1) & ~front.all(1))
    for i, j in ((0, 1), (1, 2), (2, 0)):                    # z = eps の面で切った辺の点も箱に入れる
        a, b = Q[cr, i], Q[cr, j]
        cut = front[cr, i] != front[cr, j]
        w = np.where(cut, (eps - a[:, 2]) / np.where(cut, b[:, 2] - a[:, 2], 1.0), 0.0)[:, None]
        e = np.where(cut[:, None], (a + w * (b - a))[:, :2] / eps, np.nan)
        lo[cr], hi[cr] = np.fmin(lo[cr], e), np.fmax(hi[cr], e)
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
    A = Q[keep, 0]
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
        hit &= (u >= -_BARY) & (v >= -_BARY) & (u + v <= 1 + _BARY) & (zz > eps)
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
    """世界の点 (N,3) をカメラの画素へ / world points to pixels, with the reason when a point is not in the picture.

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
    lens = front & ((xy ** 2).sum(1) <= _lens_limit(cam))
    if lens.any():
        q = xy[lens] @ cam.K[:2, :2].T + cam.K[:2, 2]
        uv[lens] = q if cam.dist is None else camera.distort_points(q, cam.K, cam.dist)
    with np.errstate(invalid="ignore"):
        inside = lens & (uv >= -0.5).all(1) & (uv[:, 0] < cam.width - 0.5) & (uv[:, 1] < cam.height - 0.5)
    return {"uv": uv, "depth": z, "in_front": front, "in_lens": lens, "in_image": inside}


def _splat(cam, r):
    """点の組 -> (画素の番号, 点の番号)。画素ごとに一番手前の点。"""
    q = view_points_to_pixels(cam, r["P"])
    i = np.flatnonzero(q["in_lens"])
    R = r["radius_px"]
    m = int(np.ceil(R))
    uv, z = q["uv"][i], q["depth"][i]
    near = (np.abs(uv - [(cam.width - 1) / 2, (cam.height - 1) / 2]) <= [cam.width / 2 + m + 1, cam.height / 2 + m + 1]).all(1)
    i, uv, z = i[near], uv[near], z[near]
    base = np.rint(uv).astype(np.int64)
    pix, who = [], []
    for dy in range(-m, m + 1):
        for dx in range(-m, m + 1):
            c = base + [dx, dy]
            ok = ((c >= 0) & (c < [cam.width, cam.height])).all(1)
            if dx or dy:
                ok &= np.hypot(*(c - uv).T) <= R
            pix.append(c[ok, 1] * cam.width + c[ok, 0])
            who.append(np.flatnonzero(ok))
    pix, who = np.concatenate(pix), np.concatenate(who)
    o = np.lexsort((i[who], z[who], pix))
    o = o[np.r_[True, pix[o][1:] != pix[o][:-1]]] if len(o) else o
    return pix[o], i[who[o]], z[who[o]]


def view_render(cam, objects, *, light=None, ambient=0.35, background=(0.0, 0.0, 0.0)) -> dict:
    """物の並びをカメラで見て、色・深さ・番号・法線・3-D 座標を同じ画素の並びで返す / everything a camera sees, per pixel.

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
    交点で解く)。基本の形は式で解くので、縁も滑らか。点は半径 ``radius_px`` の円で、深さは点の深さ。3DGS は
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
