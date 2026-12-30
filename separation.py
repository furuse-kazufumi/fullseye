"""Robot-to-object separation from pinhole depth images. / ピンホール深度画像からロボットと物体の距離を求める。

This is for planning and for studying a layout. It is not a monitor for a moving robot, not a safety device,
and not certified for protecting people. Nothing can be decided about space the cameras do not reach. If their
range is shorter than the diagonal of the room, the far walls give no return and the answer is often unknown.
計画・配置の検討用。動いている間の監視にも安全装置にも使えず、人を保護する認証も受けていない。
カメラの届かない空間は判定できない。届く距離が部屋の対角より短いと奥の壁が写らず、unknown になりやすい。

A camera supplies fx, fy, cx, cy, width, height, R (camera-to-world rotation), t_mm (optical centre),
and depth_mm (first-return optical-axis depth along each pixel's centre ray). Camera origins must be
free. NaN, 0 and values of max_range_mm or more mean no return. Pixels at a depth step, their neighbours and the
neighbours of missing pixels are not used as evidence of free space, because such pixels can blend two surfaces.
Mark other ambiguous returns as NaN. A radius derived from smallest_object_mm
tests whether a ball can fit between the observed rays, the robot, and the floor. Thinner objects or
features that cannot contain such a ball at the point of closest approach may be missed.
The centre ray at column c and row r is ((c - cx) / fx, (r - cy) / fy, 1) in camera coordinates.
カメラは焦点距離、主点、画素数、カメラから世界への回転 R、光学中心 t_mm、光軸深度 depth_mm を渡す。
カメラ位置は空いていること。深度は画素中心光線の最初の交差を表す。NaN・0・max_range_mm 以上は欠測とする。
深度の段差と欠測の画素、その隣の画素は二つの面が混ざり得るため、空きの証拠に使わない。
その他の曖昧な画素は NaN にする。
smallest_object_mm の直径の球が観測光線とロボット・床の間に入るかを調べる。
それより薄い物体や最近点に球が収まらない形状は見落とすことがある。
列 c、行 r の中心光線はカメラ座標で ((c - cx) / fx, (r - cy) / fy, 1)。

The grid ends at bounds_mm, with edge cells clipped to those limits. Space beyond its faces stays
unseen, except below the declared opaque floor. Returns outside bounds_mm still count. The robot
consists of solid spheres and capsules. Only their guaranteed interior is excluded from visibility checks.
A robot dict gives spheres as (centre_mm, radius_mm) and capsules as (start_mm, end_mm, radius_mm).
Returns consistent with the model surface and the declared errors are assigned to the model. Each part's
true solid must lie between the nominal part shrunk and expanded by its pose allowance. A return past
the guaranteed solid contradicts the model. The floor is a known opaque plane.
格子を bounds_mm と床面で切り、格子の外は床より下を除いて未観測とする。格子の外でも実測点は数える。
既知の球・カプセルの確実な内部だけを除外し、指定誤差の範囲で面と一致する点はモデルに帰属させる。
各部品の実形状は姿勢誤差分だけ縮小・拡大した形状の間にあること。確実な固体を透過する計測は矛盾とする。
床は既知の不透明な平面とする。
robot の spheres は (中心 mm, 半径 mm)、capsules は (始点 mm, 終点 mm, 半径 mm) の列。

An optional camera array, model_clear_mm, supplies stronger per-pixel evidence for an exact model.
It certifies every ray in the pixel up to that optical depth or the first robot/floor intersection
along that ray, whichever comes first. It replaces ordinary depth visibility evidence at those pixels,
and an unexpected measured return can shorten it. Rays that miss the model need evidence
all the way to the supplied depth. Use NaN without independent coverage evidence. Agreement at pixel
centres alone cannot supply this array. Space beyond the first model intersection still needs other views.
The cube counters use pixel footprints for diagnostics. The ball check uses certified ray segments.
model_clear_mm は正確なモデルに対する任意の画素別証拠。画素内の全光線について、指定深度と
モデル面までの手前側が空いていることを示す。通常の深度による空き判定を置き換え、想定外の
測定深度で範囲を短くできる。モデルに当たらない光線も指定深度まで確認が必要。
独立した証拠が無ければ NaN とする。画素中心の一致だけでは証拠にならず、モデルの裏は別視点が必要。
セルの集計は画素の範囲を用いる。球の判定は空き区間を確認した光線を用いる。
"""
from __future__ import annotations

from itertools import product
import math

import numpy as np
from lazy_scipy import ndimage


__all__ = ["separation_check", "separation_picture", "depth_noise", "depth_image"]

NOT_A_SAFETY_DEVICE = ("this is not a safety device and is not certified for protecting people; use it to plan "
                       "and check, never as the protective function")
SOURCE = ("sum of the approach, reaction, stopping, intrusion and uncertainty distances; choose every value from the "
          "standards that apply and the data of the equipment")
NOTHING_FOUND = "nothing_found_nearer"
EDGES_ONLY = "edge_pixels_only"
FEW_READINGS = "few_near_readings"
_CHANCE = 0.01  # Accepted chance per answer that noise alone forms a group. / 答え一回で雑音だけから群ができる確率の上限。
_MAX_RAY_TESTS = 40_000_000  # Bounds the time of the search for unseen balls. / 見えない球を探す時間の上限。
_GEOMETRY_EPS_MM = 1e-7
_MAX_GRID_CELLS = 4_000_000
_CENTRE_REFINEMENT_LEVELS = 4


def _vec(v, name, op, n=3):
    a = np.asarray(v, dtype=np.float64)
    if a.shape != (n,) or not np.all(np.isfinite(a)):
        raise ValueError("%s: %s must be %d finite numbers" % (op, name, n))
    return a


def _pos(v, name, op, zero_ok=False):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number, not %r" % (op, name, v)) from None
    if not math.isfinite(x) or x < 0 or (x == 0 and not zero_ok):
        raise ValueError("%s: %s must be %s" % (op, name, "0 or more" if zero_ok else "above 0"))
    return x


def _floor(value, op):
    if value is None:
        return None
    z = float(value)
    if not math.isfinite(z):
        raise ValueError("%s: floor_z_mm must be finite" % op)
    return z


def _depth_array(values, name, h, w, op, missing_zero=False):
    depth = np.asarray(values, dtype=np.float64)
    if missing_zero:
        depth = np.where(depth == 0, np.nan, depth)
    if depth.shape != (h, w):
        raise ValueError("%s: %s must be (height, width) = (%d, %d), got %s" % (op, name, h, w, depth.shape))
    if np.any(np.isinf(depth) | (depth <= 0)):
        raise ValueError("%s: %s depths must be finite and above 0 (NaN where nothing was measured)" % (op, name))
    return depth


def _camera(cam, op, need_depth=True):
    if not isinstance(cam, dict):
        raise ValueError("%s: a camera must be a dict" % op)
    fx = _pos(cam.get("fx", float("nan")), "fx", op)
    fy = _pos(cam.get("fy", float("nan")), "fy", op)
    cx, cy, w, h = _vec([cam.get(key, np.nan) for key in ("cx", "cy", "width", "height")],
                        "cx, cy, width and height", op, n=4)
    if w < 2 or h < 2 or w != math.floor(w) or h != math.floor(h):
        raise ValueError("%s: camera width and height must be integers of at least 2" % op)
    w, h = int(w), int(h)
    R = np.asarray(cam.get("R", np.eye(3)), dtype=np.float64)
    if (R.shape != (3, 3) or not np.all(np.isfinite(R))
            or not np.allclose(R.T @ R, np.eye(3), rtol=0.0, atol=1e-6) or np.linalg.det(R) <= 0):
        raise ValueError("%s: R must be a rotation (3 x 3, orthonormal, det +1)" % op)
    # Remove representation error from a rotation that passed validation. / 検証済み回転の丸め誤差を除く。
    u, _, vt = np.linalg.svd(R)
    R = u @ vt
    t = _vec(cam.get("t_mm"), "t_mm", op)
    out = {"fx": fx, "fy": fy, "cx": cx, "cy": cy, "W": w, "H": h, "R": R, "t": t}
    if need_depth:
        out["zero"] = np.asarray(cam.get("depth_mm"), dtype=np.float64) == 0
        out["noise"] = cam.get("depth_sd_mm")
        out["D"] = _depth_array(cam.get("depth_mm"), "depth_mm", h, w, op, missing_zero=True)
        if "model_clear_mm" in cam:
            out["model_clear"] = _depth_array(cam["model_clear_mm"], "model_clear_mm", h, w, op)
    return out


def _parts(spheres, capsules, op):
    parts = []
    for k, (c, r) in enumerate(spheres):
        c = _vec(c, "sphere centre", op)
        parts.append(("sphere %d" % k, c, c, _pos(r, "radius", op)))
    for k, (a, b, r) in enumerate(capsules):
        parts.append(("capsule %d" % k, _vec(a, "capsule end", op), _vec(b, "capsule end", op), _pos(r, "radius", op)))
    return parts


def _in_unit(x, name, op, low=0.0, high=math.inf, slow=""):
    """Refuse a value that is only plausible in another unit; 0 stays allowed.
    別の単位で渡したとしか思えない値を断る。0 は通す。
    """
    if x and not low <= x <= high:
        unit = {"mm_s": "mm/s", "mm": "mm", "s": "s"}["mm_s" if name.endswith("_mm_s") else name.rsplit("_", 1)[1]]
        raise ValueError("%s: %s = %g is outside %g to %g. Give it in %s%s" % (op, name, x, low, high, unit, slow if x < low else ""))
    return x


def _filled_holes(depth, sigma, width):
    """Mark straight runs without noise in a picture that has noise elsewhere, as copied or interpolated pixels give.
    ほかには雑音がある画像の中で、雑音の無い直線の並び(写した・補間した画素)に印を付ける。
    """
    found = np.zeros(depth.shape, dtype=bool)
    for axis in (0, 1):
        run = math.ceil(4 * width)
        if depth.shape[axis] < run + 2:
            continue
        with np.errstate(divide="ignore", invalid="ignore"):
            # Inverse depth is linear on a plane, so only noise and edges bend it. / 平面の逆深度は直線で、曲げるのは雑音と縁だけ。
            bend = np.abs(np.diff(1 / depth, 2, axis=axis)) * np.take(depth ** 2 / sigma, range(1, depth.shape[axis] - 1), axis=axis)
        finite = bend[np.isfinite(bend)]
        if not len(finite) or np.median(finite) < .1:
            continue
        shape = (run, 1) if axis == 0 else (1, run)
        # Equal neighbours are rare unless depth is rounded coarsely. Judge by how often a typical line has them.
        # 粗い丸めが無ければ、隣と同じ値は稀。普通の行(列)にどれだけあるかで判断する。
        same = np.diff(depth, axis=axis) == 0
        usual = max(1e-7, float(np.median(same.mean(axis=axis))))
        if usual < .05:
            still = ndimage.binary_opening(bend < .02 * np.median(finite), structure=np.ones(shape, dtype=bool))
            found |= np.pad(still, ((1, 1), (0, 0)) if axis == 0 else ((0, 0), (1, 1)))
        if usual < .5:
            run = max(1, math.ceil(math.log(depth.size / _CHANCE) / -math.log(usual)))
            if run <= same.shape[axis]:
                same = ndimage.binary_opening(same, structure=np.ones((run, 1) if axis == 0 else (1, run), dtype=bool))
                found |= np.pad(same, ((1, 0), (0, 0)) if axis == 0 else ((0, 0), (1, 0)))
    return found


def _robot(robot, op):
    if not isinstance(robot, dict):
        raise ValueError("%s: robot must be a dict with spheres and/or capsules" % op)
    unknown = sorted(str(key) for key in robot if key not in ("spheres", "capsules"))
    if unknown:
        raise ValueError("%s: robot has unknown keys %s. Use spheres and capsules" % (op, ", ".join(unknown)))
    parts = _parts(robot.get("spheres", []) or [], robot.get("capsules", []) or [], op)
    if not parts:
        raise ValueError("%s: the robot needs at least one sphere or capsule" % op)
    return parts


def _segment_offset(points, a, b):
    """Vector from a segment's nearest point. / 線分の最近点からのベクトル。"""
    ab = b - a
    length_sq = float(ab @ ab)
    if length_sq == 0:
        return points - a
    f = np.clip(((points - a) @ ab) / length_sq, 0.0, 1.0)
    return points - (a + f[:, None] * ab)


def _robot_dist(points, parts):
    """Signed distance to the closest part. / 最近部品までの符号付き距離。"""
    best = np.full(len(points), np.inf)
    who = np.zeros(len(points), dtype=int)
    for k, (_, a, b, r) in enumerate(parts):
        d = np.linalg.norm(_segment_offset(points, a, b), axis=1) - r
        nearer = d < best
        best[nearer] = d[nearer]
        who[nearer] = k
    if not np.all(np.isfinite(best)):
        raise ValueError("separation: model distances must be finite")
    return best, who


def _fixtures(fixtures, op):
    """Known solids that are not the robot, with their position error. / ロボット以外の既知の固体と位置誤差。"""
    if fixtures is None:
        return [], [], 0.0
    if not isinstance(fixtures, dict) or not set(fixtures) <= {"spheres", "capsules", "boxes", "error_mm"}:
        raise ValueError("%s: fixtures must be a dict with spheres, capsules, boxes and error_mm" % op)
    if "error_mm" not in fixtures:
        raise ValueError("%s: fixtures needs error_mm, the bound on the error of their surfaces" % op)
    solids = _parts(fixtures.get("spheres") or [], fixtures.get("capsules") or [], op)
    boxes = [(_vec(lo, "box min", op), _vec(hi, "box max", op)) for lo, hi in fixtures.get("boxes") or []]
    if any(np.any(lo >= hi) for lo, hi in boxes):
        raise ValueError("%s: box max must be greater than box min on every axis" % op)
    return solids, boxes, _pos(fixtures["error_mm"], "fixtures error_mm", op, True)


def _resized_boxes(boxes, offset):
    """Move every face outwards. / 箱の各面を外側へ動かす。"""
    return [(lo - offset, hi + offset) for lo, hi in boxes if np.all(hi - lo > -2 * offset)]


def _solid_distance(points, parts, boxes):
    """Signed distance to the closest known solid. / 既知の固体までの符号付き距離。"""
    best = _robot_dist(points, parts)[0] if parts else np.full(len(points), np.inf)
    for lo, hi in boxes:
        q = np.maximum(lo - points, points - hi)
        best = np.minimum(best, np.linalg.norm(np.maximum(q, 0.0), axis=1) + np.minimum(q.max(axis=1), 0.0))
    return best


def _inside_cells(points, half, distance, radius, parts, pose_error):
    """Exclude cells enclosed by a known solid part. / 既知の固体の内部に収まるセルを除く。"""
    inside = distance + radius + pose_error < -_GEOMETRY_EPS_MM
    fringe = np.flatnonzero(~inside & (distance < -pose_error - _GEOMETRY_EPS_MM))
    for _, a, b, r in parts:
        # A convex capsule contains the cell if it contains all corners.
        # 凸なカプセルが全頂点を含むならセル全体も含む。
        limit = r - pose_error - _GEOMETRY_EPS_MM
        if limit <= 0 or not len(fringe):
            continue
        enclosed = np.ones(len(fringe), dtype=bool)
        for signs in product((-1, 1), repeat=3):
            corner = points[fringe] + half[fringe] * signs
            offset = _segment_offset(corner, a, b)
            enclosed &= np.sum(offset * offset, axis=1) < limit * limit
        inside[fringe[enclosed]] = True
        fringe = fringe[~enclosed]
    return inside


def _pixel_rays(cam):
    row, col = np.mgrid[:cam["H"], :cam["W"]]
    return np.stack(((col - cam["cx"]) / cam["fx"], (row - cam["cy"]) / cam["fy"], np.ones_like(row)), axis=-1)


def _render_depth(cam, rays, parts, boxes, floor):
    """First model intersection along each ray. / 各光線がモデルと最初に交わる深度。"""
    dw = rays @ cam["R"].T
    o = cam["t"]
    best = np.full(dw.shape[:2], np.inf)

    def take(t):
        np.minimum(best, np.where(t > 0.0, t, np.inf), out=best)

    def sphere(c, r):
        oc = o - c
        a = np.sum(dw * dw, axis=-1)
        b = dw @ oc
        disc = b * b - a * (oc @ oc - r * r)
        with np.errstate(invalid="ignore"):
            take((-b - np.sqrt(disc)) / a)

    for _, a, b, r in parts:
        sphere(a, r)
        ax = b - a
        length = float(np.linalg.norm(ax))
        if length == 0:
            continue
        sphere(b, r)
        u = ax / length
        oa = o - a
        axial_d = dw @ u
        axial_o = oa @ u
        dp = dw - axial_d[..., None] * u
        op = oa - axial_o * u
        A = np.sum(dp * dp, axis=-1)
        B = dp @ op
        C = op @ op - r * r
        with np.errstate(invalid="ignore", divide="ignore"):
            t = (-B - np.sqrt(B * B - A * C)) / A
            s = axial_o + t * axial_d
        take(np.where((s >= 0) & (s <= length), t, np.inf))
    for lo, hi in boxes:
        parallel = dw == 0
        with np.errstate(invalid="ignore", divide="ignore"):
            t1 = (lo - o) / dw
            t2 = (hi - o) / dw
        tn = np.max(np.where(parallel, -np.inf, np.minimum(t1, t2)), axis=-1)
        tf = np.min(np.where(parallel, np.inf, np.maximum(t1, t2)), axis=-1)
        intersects = ~np.any(parallel & ((o < lo) | (o > hi)), axis=-1)
        take(np.where(intersects & (tf >= tn), tn, np.inf))
    if floor is not None:
        with np.errstate(divide="ignore"):
            t = (floor - o[2]) / dw[..., 2]
        take(np.where(np.isfinite(t), t, np.inf))
    return best


def _inside_model(origin, parts, floor, error=0.0, boxes=()):
    if floor is not None and origin[2] <= floor + error:
        return True
    return bool(_solid_distance(origin[None, :], parts, boxes)[0] <= error)


def depth_image(camera, *, spheres=(), capsules=(), boxes=(), floor_z_mm=None):
    """Render centre-ray optical depths in mm, with NaN for misses or an embedded camera.
    球・カプセル・箱・床に対する画素中心光線の光軸深度（mm）。交差なし、またはカメラが物体内なら NaN。
    """
    op = "depth_image"
    cam = _camera(camera, op, need_depth=False)
    floor = _floor(floor_z_mm, op)
    parts = _parts(spheres, capsules, op)
    boxes = [(_vec(lo, "box min", op), _vec(hi, "box max", op)) for lo, hi in boxes]
    if any(np.any(lo >= hi) for lo, hi in boxes):
        raise ValueError("%s: box max must be greater than box min on every axis" % op)
    if (_inside_model(cam["t"], parts, floor)
            or any(np.all((lo <= cam["t"]) & (cam["t"] <= hi)) for lo, hi in boxes)):
        return np.full((cam["H"], cam["W"]), np.nan)
    depth = _render_depth(cam, _pixel_rays(cam), parts, boxes, floor)
    return np.where(np.isfinite(depth), depth, np.nan)


def _grid(low, high, voxel, op):
    """Centres and half-extents of clipped cells. / 切り詰めた格子の中心と半辺の長さ。"""
    if np.any(low >= high):
        return np.empty((0, 3)), np.empty((0, 3)), (0, 0, 0)
    with np.errstate(over="ignore", invalid="ignore"):
        counts = np.maximum(1, np.ceil((high - low) / voxel))
        total = np.prod(counts)
    if not math.isfinite(total) or total > _MAX_GRID_CELLS:
        raise ValueError("%s: too many cubes (at most 4 million): use larger cubes or a smaller space" % op)
    shape = tuple(counts.astype(int))
    edges = [np.minimum(lo + np.arange(n + 1) * voxel, hi) for lo, hi, n in zip(low, high, shape)]
    for axis, hi in zip(edges, high):
        axis[-1] = hi
    half_axes = [np.diff(x) * 0.5 for x in edges]
    axes = [x[:-1] + h for x, h in zip(edges, half_axes)]
    points = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1).reshape(-1, 3)
    half = np.stack(np.meshgrid(*half_axes, indexing="ij"), axis=-1).reshape(-1, 3)
    return points, half, shape


def _footprints(cam, points, half, calibration):
    """Enclose projected cells by pixel rectangles. / セル全体の投影を画素の長方形で囲む。"""
    q = (points - cam["t"]) @ cam["R"]
    radius = (half + calibration) @ np.abs(cam["R"])
    z_min = q[:, 2] - radius[:, 2]
    z_max = q[:, 2] + radius[:, 2]
    f = np.array([cam["fx"], cam["fy"]])
    centre = np.array([cam["cx"], cam["cy"]])
    limits = np.array([cam["W"], cam["H"]]) - 0.5
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        middle = q[:, :2] / q[:, 2, None] * f + centre
        lo = q[:, :2] - radius[:, :2]
        hi = q[:, :2] + radius[:, :2]
        u = lo / np.where(lo < 0, z_min[:, None], z_max[:, None]) * f + centre
        v = hi / np.where(hi > 0, z_min[:, None], z_max[:, None]) * f + centre
    seen = (q[:, 2] > 0) & np.all((middle >= -0.5) & (middle <= limits), axis=1)
    fits = (z_min > 0) & np.all((u > -0.5) & (v < limits) & (u <= v), axis=1)
    first = np.ceil(u[fits] - 0.5).astype(int)
    last = np.floor(v[fits] + 0.5).astype(int)
    return fits, seen, z_max[fits], first, last


def _pixel_minimum(depth, first, last):
    """Query rectangular minima with overlapping power-of-two tiles. / 重なる二冪タイルで矩形の最小深度を求める。"""
    if not len(first):
        return np.empty(0)
    sizes = last - first + 1
    levels = np.floor(np.log2(sizes)).astype(int)
    out = np.empty(len(first))
    cache = {(0, 0): depth}

    def tiles(x, y):
        key = (x, y)
        if key not in cache:
            if x:
                smaller = tiles(x - 1, y)
                step = 1 << (x - 1)
                blocks = np.minimum(smaller[:, :-step], smaller[:, step:])
            else:
                smaller = tiles(x, y - 1)
                step = 1 << (y - 1)
                blocks = np.minimum(smaller[:-step], smaller[step:])
            cache[key] = blocks
        return cache[key]

    rows = depth.shape[0].bit_length()
    codes = levels[:, 0] * rows + levels[:, 1]
    for code in np.unique(codes):
        x, y = divmod(int(code), rows)
        select = codes == code
        left, top = first[select].T
        right, bottom = (last[select] + 1 - (1 << x, 1 << y)).T
        table = tiles(x, y)
        out[select] = np.minimum(np.minimum(table[top, left], table[top, right]),
                                 np.minimum(table[bottom, left], table[bottom, right]))
    return out


def _before_part(points, half, sight, origin, a, b):
    """Bound the derivative of squared distance along the sight line over the cell.
    セル全体で、光線に沿った距離二乗の微分の上限を求める。
    """
    ab = b - a
    length = np.linalg.norm(ab)
    offset = points - a
    axial = 0.0
    if length > 0:
        u = ab / length
        p = offset @ u
        t = (origin - a) @ u
        extent = half @ np.abs(u)
        near, far = p - extent, p + extent
        # The axial derivative is quadratic before/after the segment and zero between the ends.
        # 線分の前後で軸方向の微分は二次式、端点間ではゼロ。
        f_near = (near - np.clip(near, 0, length)) * (near - t)
        f_far = (far - np.clip(far, 0, length)) * (far - t)
        axial = np.maximum(f_near, f_far)
        axial = np.where((near <= length) & (far >= 0), np.maximum(0, axial), axial)
        offset -= p[:, None] * u
        sight = sight - (sight @ u)[:, None] * u
    dot = np.sum(offset * sight, axis=1)
    variation = np.sum(np.abs(offset + sight) * half + half * half, axis=1)
    return dot + variation + axial <= -_GEOMETRY_EPS_MM


def _visible_exterior(points, half, origin, parts):
    """Prove the robot cannot conceal the exterior portion of each cell.
    ロボットの手前側または投影外にセルの外部が収まることを確認する。
    """
    sight = points - origin
    length = np.linalg.norm(sight, axis=1)
    direction = sight / length[:, None]
    h = np.linalg.norm(half, axis=1)
    visible = np.ones(len(points), dtype=bool)
    for _, a, b, r in parts:
        a_rel, b_rel = a - origin, b - origin
        a_along, b_along = direction @ a_rel, direction @ b_rel
        ap = a_rel - a_along[:, None] * direction
        bp = b_rel - b_along[:, None] * direction
        delta = bp - ap
        denom = np.sum(delta * delta, axis=1)
        f = np.clip(np.divide(-np.sum(ap * delta, axis=1), denom, out=np.zeros_like(denom), where=denom > 0), 0, 1)
        along = a_along + f * (b_along - a_along)
        miss = ((np.linalg.norm(ap + f[:, None] * delta, axis=1) > r + h + _GEOMETRY_EPS_MM)
                | (np.maximum(a_along, b_along) < np.minimum(0.0, length - h) - r)
                | (np.minimum(a_along, b_along) > length + r + h))

        # For a convex part, a distance derivative <= 0 at x puts x before the part or inside it.
        # 凸な部品に対して距離の微分が非正なら、点 x は部品の手前または内部にある。
        front = _before_part(points, half, sight, origin, a, b)
        visible &= miss | front
    return visible


def _covered_cells(cam, points, half, need, depth, model_evidence, parts, calibration, margin):
    """Find cells whose exterior is visible in this camera. / このカメラで外部を観測できたセルを求める。"""
    fits, seen, far, first, last = _footprints(cam, points, half, calibration)
    idx = np.flatnonzero(fits)
    threshold = far + margin
    covered = _pixel_minimum(depth, first, last) > threshold
    certified = False
    if model_evidence is not None:
        pending = np.flatnonzero(~covered & need[idx])
        fits_model = _pixel_minimum(model_evidence, first[pending], last[pending]) > threshold[pending]
        pending = pending[fits_model]
        visible = _visible_exterior(points[idx[pending]], half[idx[pending]], cam["t"], parts)
        covered[pending] = visible
        certified = bool(np.any(visible))
    return idx[covered], seen, certified


def _covered_subcells(points, half, views, parts, margin):
    """Prove a boundary cell by independent views of its octants. / 境界セルを八分割し各領域の視界を確かめる。"""
    signs = np.array(list(product((-1, 1), repeat=3)))
    half = half * .5
    children = (points[:, None, :] + half[:, None, :] * signs).reshape(-1, 3)
    extent = np.repeat(half, len(signs), axis=0)
    distance, _ = _robot_dist(children, parts)
    covered = _inside_cells(children, extent, distance, np.linalg.norm(extent, axis=1), parts, 0.0)
    certified = False
    for cam, depth, model in views:
        unseen = np.flatnonzero(~covered)
        if not len(unseen):
            break
        rows, _, supported = _covered_cells(cam, children[unseen], extent[unseen], ~covered[unseen],
                                            depth, model, parts, 0.0, margin)
        covered[unseen[rows]] = True
        certified |= supported
    return covered.reshape(-1, len(signs)).all(axis=1), certified


def _outside_bounds(bounds, floor, parts, required, error):
    """Distance to each exterior face's half-space above the floor.
    各境界面の外側で床より上にある半空間までの距離。
    """
    results = []
    notes = []
    for axis, label in enumerate("xyz"):
        for i, sign in enumerate((-1, 1)):
            edge = bounds[i, axis]
            if axis == 2 and sign == -1 and floor is not None and edge <= floor:
                continue
            plane = np.eye(3)[axis] * sign
            normals = np.array([plane])
            offsets = np.array([edge * sign])
            if floor is not None and (axis != 2 or sign == -1):
                normals = np.vstack((normals, (0., 0., 1.)))
                offsets = np.r_[offsets, floor]
            elif floor is not None:
                offsets[0] = max(edge, floor)
            candidates = []
            for name, a, b, r in parts:
                # A segment's squared distance to the region is piecewise quadratic.
                # 線分上で領域までの距離の二乗は区分二次式になる。
                gap = offsets - normals @ a
                step = normals @ (b - a)
                ts = [0.0, 1.0]
                ts.extend(np.clip(gap[step != 0] / step[step != 0], 0, 1))
                if len(step) == 2 and np.any(step != 0):
                    ts.append(np.clip(gap @ step / (step @ step), 0, 1))
                points = a + np.asarray(ts)[:, None] * (b - a)
                corrections = np.maximum(offsets - points @ normals.T, 0.0)
                distances = np.linalg.norm(corrections, axis=1)
                j = int(np.argmin(distances))
                nearest = (points[j] + corrections[j] @ normals).tolist()
                candidates.append((max(0.0, distances[j] - r), nearest, name))
            d, where, part = min(candidates)
            side = label + ("-min" if sign < 0 else "-max")
            results.append({"distance_mm": float(d), "lower_bound_mm": float(d - error), "where_mm": where,
                            "robot_part": part, "from": "bounds_mm " + side})
            if d - error < required:
                reach = max(sign * a[axis] + r for _, p, q, r in parts for a in (p, q))
                enough = sign * math.ceil(reach + error + required)
                if axis == 2 and sign < 0 and floor is not None:
                    enough = max(floor, enough)
                direction = "at most" if sign < 0 else "at least"
                span = sign * (enough - bounds[1 - i, axis])
                notes.append("bounds_mm %s at %g mm leaves unseen space within the required distance. "
                             "Set %s to %s %g mm (%g mm on %s with the opposite face fixed)."
                             % (side, edge, side, direction, enough, span, label))
    return results, notes


def _nearest_points(points, gaps, parts, blended=None):
    d, who = _robot_dist(points, parts)
    best = None
    if len(d):
        # Canonical tie break so that camera reordering leaves diagnostics unchanged.
        # 同距離なら座標で選び、カメラの順番を入れ替えても結果を保つ。
        tied = np.flatnonzero(d == d.min())
        i = min(tied, key=lambda j: tuple(points[j]))
        best = {"distance_mm": float(d[i]), "lower_bound_mm": float(np.min(d - gaps)),
                "where_mm": points[i].tolist(), "robot_part": parts[who[i]][0], "from": "measured points"}
        if blended is not None:
            best["edge_blend"] = bool(blended[i])
    return best


def _noise(spec, op):
    """Standard deviation of depth as a function of depth, or per pixel. / 深度の標準偏差(深度の関数か画素ごと)。"""
    if spec is None:
        return 0.0, 0.0, None
    if isinstance(spec, dict):
        if set(spec) != {"a_mm", "b_per_mm"}:
            raise ValueError("%s: depth_sd_mm as a dict needs a_mm and b_per_mm (sd = a_mm + b_per_mm * depth**2)" % op)
        return _pos(spec["a_mm"], "a_mm", op, True), _pos(spec["b_per_mm"], "b_per_mm", op, True), None
    values = np.asarray(spec, dtype=np.float64)
    if values.ndim == 0:
        return _pos(values, "depth_sd_mm", op, True), 0.0, None
    if values.ndim != 2 or np.any(~(values >= 0)) or np.any(np.isinf(values)):
        raise ValueError("%s: a depth_sd_mm array must hold one finite value of 0 or more per pixel" % op)
    return 0.0, 0.0, values


def _noise_at(noise, depth, k):
    """Bound the deviation, allowing for the error of the depth it is read from. / 読んだ深度の誤差も見込んだ標準偏差。"""
    a, b, values = noise
    if values is not None:
        return np.broadcast_to(values, np.shape(depth)) if np.ndim(depth) == 2 else np.full(np.shape(depth), values.max())
    if b == 0:
        return np.full(np.shape(depth), a)
    return a + b * (depth + k * (a + b * np.square(depth))) ** 2


def _resolution(cams, noises, k, places, voxel_diagonal):
    """Pixel pitch and range noise where they are worst, each place judged by its best camera.
    場所ごとに最もよいカメラで見た画素間隔と距離の雑音の、最も悪い場所での値。
    """
    pixel = np.full(len(places), np.inf)
    noise = pixel.copy()
    for cam, spec in zip(cams, noises):
        q = (places - cam["t"]) @ cam["R"]
        z = q[:, 2]
        with np.errstate(divide="ignore", invalid="ignore"):
            uv = q[:, :2] / z[:, None]
        limit = np.array([[-.5 - cam["cx"], -.5 - cam["cy"]], [cam["W"] - .5 - cam["cx"], cam["H"] - .5 - cam["cy"]]])
        limit = limit / [cam["fx"], cam["fy"]]
        seen = (z > 0) & np.all((uv >= limit[0]) & (uv <= limit[1]), axis=1)
        pixel[seen] = np.minimum(pixel[seen], z[seen] * math.hypot(1 / cam["fx"], 1 / cam["fy"]))
        noise[seen] = np.minimum(noise[seen], 2 * k * _noise_at(spec, z[seen], k) * np.sqrt(1 + np.sum(uv[seen] ** 2, axis=1)))
    seen = np.isfinite(pixel)
    return {"voxel_mm": voxel_diagonal, "pixel_pitch_mm": float(pixel[seen].max(initial=0.0)),
            "depth_noise_mm": float(noise[seen].max(initial=0.0))}


def _disc_support(radius):
    """For any ray that pierces a disc of this radius in pixels, the fewest of the 8 neighbours centred in the disc
    and the fewest of the 24 pixels around it that lie wholly inside. The second counts rays of partly covered pixels.
    半径(画素)の円を貫く光線に対し、中心が円に入る隣の画素(8 個中)の最少数と、
    円に収まる周囲の画素(24 個中)の最少数。後者は一部だけ覆われた画素の光線で数える。
    """
    angle, share = np.meshgrid(np.linspace(0, 2 * math.pi, 73), np.linspace(0, 1, 41))
    centre = radius * np.stack((share * np.cos(angle), share * np.sin(angle)), axis=-1).reshape(-1, 1, 2)
    around = np.array([q for q in product(range(-2, 3), repeat=2) if q != (0, 0)], dtype=float)
    offset = np.abs(around - centre)
    close = np.max(np.abs(around), axis=1) == 1
    whole = np.linalg.norm(offset + .5, axis=-1) <= radius
    border = np.linalg.norm(np.abs(centre[:, 0]) + .5, axis=-1) > radius
    return (int(np.sum(np.linalg.norm(offset[:, close], axis=-1) <= radius, axis=1).min()),
            int(np.sum(whole[border], axis=1).min()))


def _too_many_missing(missing, cam, depth, size, noisy):
    """Pixels beside so many missing ones that a dark object of this size could hide there, or that too few
    neighbours are left to check an outlier.
    この大きさの暗い物が隠れ得るほど周囲の欠測が多い画素と、外れを確かめる隣の画素が足りない画素。
    """
    def count(width):
        half = width // 2
        padded = np.pad(missing, half, constant_values=True).astype(int)
        return ndimage.convolve(padded, np.ones((width, width), int), mode="constant")[half:-half, half:-half]

    radius = np.where(missing, 0.0, .5 * size * min(cam["fx"], cam["fy"]) / np.where(missing, 1.0, depth))
    allowed = np.zeros(depth.shape, dtype=int)
    spare = np.zeros(depth.shape, dtype=int)
    for level in (1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0):
        hit, whole = _disc_support(level)
        allowed[radius >= level] = max(0, whole - 1)
        # Two measured neighbours on the object must remain. / 物の上に測れた隣の画素を二つ残す。
        spare[radius >= level] = max(0, hit - 2)
    blocked = count(5) > allowed
    return blocked | (count(3) > spare) if noisy else blocked


def _solve_tail(chance, tail, low=0.0):
    """Smallest k with tail(k) at most this chance. / 裾の確率がこの値以下になる最小の k。"""
    lo, hi = low, 40.0
    for _ in range(60):
        mid = .5 * (lo + hi)
        lo, hi = (lo, mid) if tail(mid) <= chance else (mid, hi)
    return hi


def _ray_sigmas(k, width):
    """Noise allowance of a free ray, in standard deviations. / 空き光線の雑音の余裕(標準偏差の倍数)。

    With independent noise a ray and two neighbours must fail together. Noise shared over width pixels makes them
    fail as one, so the allowance grows until the chance is the same.
    独立な雑音なら光線と隣の二画素が同時に外れる必要がある。連動すると一緒に外れるため、同じ確率まで余裕を広げる。
    """
    if width == 1 or k == 0:
        return k
    chance = (.5 * math.erfc(k / math.sqrt(2))) ** (3 / (1 + 2 / width ** 2))
    return max(k, _solve_tail(chance, lambda x: .5 * math.erfc(x / math.sqrt(2)), k))


def _chance_rule(pixels, k, width=1.0, chance=_CHANCE):
    """Group size and deviation that noise alone reaches with less than this chance in one picture.
    一枚の画像で雑音だけではこの確率未満でしか届かない、群の画素数と外れの大きさ。

    Every pixel counts as a place where a group can start, also when noise is shared, because smooth noise has more
    places to peak than pixels / width**2. 雑音が連動しても、群の始まる場所は全画素として数える。
    """
    q = math.erfc(k / math.sqrt(2))
    area = width * width
    group = next(m for m, shapes in enumerate((1, 4, 20, 110, 638, 3832, 23592, 147941, 940982, 6053180), 1)
                 if pixels * shapes * q ** m <= chance or m == 10)
    limit = _solve_tail(chance, lambda x: pixels * math.erfc(x / math.sqrt(2)), k)
    mean = max(1.0, pixels / area) * q
    return group, math.ceil(group * area), limit, (mean + 5 * math.sqrt(mean) + 5) * area


def _split_by_chance(mask, deviation, pixels, k, noisy, width, chance=_CHANCE, blend=None):
    """Split pixels into groups too large for noise and what noise explains. Pixels of blend, at edges of the known
    surfaces, do not add to the size of a group unless they deviate more than noise can.
    画素を、雑音では大きすぎる群と、雑音で説明できる物に分ける。既知の面の縁の画素(blend)は、雑音で届かないほど
    外れた時だけ群の大きさに数える。
    """
    label, n = ndimage.label(mask, structure=np.ones((3, 3), dtype=int))
    size = np.bincount(label.ravel(), minlength=n + 1)
    if not noisy:
        return label, size, mask, np.zeros_like(mask)
    cells, group, limit, most = _chance_rule(pixels, k, width, chance)
    # Shared noise makes wide groups, but hardly ever this far from the surface. / 連動は広い群を作るが、大きくは外れない。
    beyond = mask & (deviation > limit)
    strong = np.bincount(label[beyond], minlength=n + 1)
    counted = mask if blend is None else mask & (~blend | beyond)
    large = mask & ((np.bincount(label[counted], minlength=n + 1) >= group) | (strong >= cells))[label]
    explained = mask & ~large & (deviation <= limit)
    if np.count_nonzero(explained) > most:
        explained[:] = False
    return label, size, large, explained


def _group_width(label, groups, depth, keep, raised, cam, size, reach):
    """Greatest width in mm of the objects the near groups belong to, None where a view cannot tell.
    近い群が属する物の最大の幅(mm)。この視点では決められない時は None。

    The width is rounded up by two pixels. A view cannot tell if the object leaves the picture or if something that
    stands on the floor in front of it touches its outline, because the rest may be hidden.
    幅は二画素分だけ大きめに取る。画面から出る物と、手前の物が輪郭に接する物は、残りが隠れ得るので決めない。
    """
    if len(groups) > 32:
        return None
    widest = 0.0
    pitch = 1 / min(cam["fx"], cam["fy"])
    for g in groups:
        near = label == g
        z = float(np.median(depth[near]))
        body = keep & (np.abs(depth - z) < size + float(np.max(reach[near])))
        filled = ndimage.convolve(body.astype(int), np.ones((3, 3), int), mode="constant") >= 4
        body |= np.isnan(depth) & filled
        part, _ = ndimage.label(body, structure=np.ones((3, 3), dtype=int))
        body = np.isin(part, np.setdiff1d(part[near], [0])) | near
        inner = float(ndimage.distance_transform_edt(np.pad(body, 1)).max())
        width = (2 * inner + 1) * z * pitch
        if width < .75 * size:
            rim = _dilate(_dilate(body)) & ~body & raised
            if np.any(body[[0, -1]]) or np.any(body[:, [0, -1]]) or np.any(rim & (depth < z + reach + z * pitch)):
                return None
        widest = max(widest, width)
    return widest


def _mark_near(cam, depth, world_rays, mask, gap, parts, required):
    """Marked readings whose distance to the robot could be below the required one. / 必要距離より近いかもしれない読み。"""
    near = np.zeros_like(mask)
    near[mask] = _robot_dist(cam["t"] + depth[mask, None] * world_rays[mask], parts)[0] - gap[mask] < required
    return near


def _surrounding_depth(depth, mask):
    """Median depth of the measured neighbours of the marked pixels. / 印の画素の周囲で測れた深度の中央値。"""
    row, col = np.nonzero(mask)
    padded = np.pad(depth, 1, constant_values=np.nan)
    values = np.stack([padded[row + 1 + y, col + 1 + x] for y, x in product((-1, 0, 1), repeat=2) if (y, x) != (0, 0)])
    values = np.sort(values, axis=0)
    count = np.sum(np.isfinite(values), axis=0)
    out = np.full(depth.shape, np.nan)
    found = count > 0
    out[row[found], col[found]] = values[(count[found] - 1) // 2, np.flatnonzero(found)]
    return out


def _resized_parts(parts, offset):
    """Offset each solid's radius. / 各固体の半径を増減する。"""
    return [(name, a, b, r + offset) for name, a, b, r in parts if r + offset > 0]


def _dilate(mask):
    """Add the eight neighbours of every marked pixel. / 印の付いた画素の周囲八画素を加える。"""
    padded = np.pad(mask, 1)
    rows = padded[:-2] | padded[1:-1] | padded[2:]
    return rows[:, :-2] | rows[:, 1:-1] | rows[:, 2:]


def _depth_steps(depth, cam, depth_error):
    """Mark pixels at a depth step. / 深度の段差にある画素を求める。

    A plane has inverse depth linear in the pixel position, so a bend of the inverse depth separates a step
    from a slanted surface. Both the bend and the step must exceed the noise plus the pixel pitch at that depth.
    平面の逆深度は画素位置の一次式なので、逆深度の折れで段差と斜めの面を区別する。
    折れと段差の両方が、雑音とその深度での画素間隔の和を超える画素を選ぶ。
    """
    steps = np.zeros(depth.shape, dtype=bool)
    for values, marked, f in ((depth, steps, cam["fx"]), (depth.T, steps.T, cam["fy"])):
        if values.shape[1] < 3:
            marked[:] = True
            continue
        a, b, c = values[:, :-2], values[:, 1:-1], values[:, 2:]
        near = np.minimum(np.minimum(a, b), c)
        step = np.maximum(np.maximum(a, b), c) - near
        error = depth_error if marked is steps else depth_error.T
        error = np.maximum(np.maximum(error[:, :-2], error[:, 1:-1]), error[:, 2:])
        with np.errstate(invalid="ignore"):
            bend = np.abs(1 / a + 1 / c - 2 / b) * near * near
            marked[:, 1:-1] |= (step > 2 * error + near / f) & (bend > 4 * error + 2 * near / f)
    return steps


def _nearest_neighbour_depth(depth):
    """Smallest value in each pixel's neighbourhood, ignoring NaN. / NaN を除き、各画素の周囲で最小の値。"""
    padded = np.pad(np.where(np.isnan(depth), np.inf, depth), 1, constant_values=np.inf)
    rows = np.minimum(np.minimum(padded[:-2], padded[1:-1]), padded[2:])
    return np.minimum(np.minimum(rows[:, :-2], rows[:, 1:-1]), rows[:, 2:])


def _free_segments(cam, rays, world_rays, stop, low, high, calibration):
    """Clip the known free part of each ray to the grid. / 空き区間を格子の境界で切る。"""
    lo = (low + calibration) - cam["t"]
    hi = (high - calibration) - cam["t"]
    parallel = world_rays == 0
    with np.errstate(divide="ignore", invalid="ignore"):
        t1, t2 = lo / world_rays, hi / world_rays
    first = np.maximum(0., np.max(np.where(parallel, -np.inf, np.minimum(t1, t2)), axis=-1))
    last = np.minimum(stop - _GEOMETRY_EPS_MM,
                      np.min(np.where(parallel, np.inf, np.maximum(t1, t2)), axis=-1))
    valid = (last > first) & ~np.any(parallel & ((lo > 0) | (hi < 0)), axis=-1) & np.all(lo < hi)
    return cam, rays, first, last, valid


def _segment_clearance(q, rays, first, last):
    """Distance to a finite ray segment in camera coordinates. / カメラ座標での有限光線までの距離。"""
    with np.errstate(over="ignore", invalid="ignore"):
        z = np.sum(q * rays, axis=-1) / np.sum(rays * rays, axis=-1)
        distance = np.linalg.norm(q - np.clip(z, first, last)[..., None] * rays, axis=-1)
    if not np.all(np.isfinite(distance)):
        raise ValueError("separation_check: free-ray distances must be finite")
    return distance


def _sample_clearance(points, view):
    """Distance to the ray of the nearest pixel. / 最も近い画素の光線までの距離。"""
    cam, rays, first, last, valid = view
    q = (points - cam["t"]) @ cam["R"]
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        uv = q[:, :2] / np.maximum(q[:, 2, None], _GEOMETRY_EPS_MM)
        uv = uv * [cam["fx"], cam["fy"]] + [cam["cx"], cam["cy"]]
    col, row = np.rint(np.clip(uv, 0, [cam["W"] - 1, cam["H"] - 1])).astype(int).T
    distance = np.full(len(points), np.inf)
    use = valid[row, col]
    ix = row[use], col[use]
    distance[use] = _segment_clearance(q[use], rays[ix], first[ix], last[ix])
    return distance


def _edge_doubts(cam, depth, mask, gap, allowance, parts, floor, fixtures, required, views):
    """Edge pixels near the robot whose sight line no other camera has seen to be free.
    ほかのカメラが視線の空きを確かめていない、ロボット近くの縁の画素。

    A blend of two model surfaces and a thin object at the edge can give the same depth. The object could be
    anywhere in front of the reading, so every place on the sight line within the required distance must lie
    within one pixel of a free ray of another camera. Places too close to the robot to tell apart are skipped.
    二つのモデル面の混合と縁にある細い物は同じ深度になり得る。物は読みより手前のどこにもあり得るため、
    必要距離内の視線上の全点が、ほかのカメラの空き光線から一画素以内にある時だけ疑いを外す。
    ロボットに近すぎて区別できない点は除く。
    """
    row, col = np.nonzero(mask)
    ray = np.stack(((col - cam["cx"]) / cam["fx"], (row - cam["cy"]) / cam["fy"], np.ones(len(row))), axis=-1)
    ray = ray @ cam["R"].T
    z = depth[row, col]
    points = cam["t"] + z[:, None] * ray
    distance, _ = _robot_dist(points, parts)
    near = np.flatnonzero((distance - gap[row, col] < required) & ((floor is None) | (points[:, 2] > (floor or 0.0))))
    doubt = np.zeros(len(row), dtype=bool)
    pitch = math.hypot(1 / cam["fx"], 1 / cam["fy"])
    for start in range(0, len(near), 256):
        rows = near[start:start + 256]
        step = z[rows] * pitch
        # The required distance bounds the useful part of each sight line. / 必要距離で視線の調べる範囲を限る。
        span = np.max([np.linalg.norm(np.asarray([p, q]) - cam["t"], axis=1).max() + r for _, p, q, r in parts]) + required
        count = int(min(np.ceil(min(z[rows].max(), span) / step.min()), 4096))
        t = z[rows, None] - step[:, None] * np.arange(count)
        line = cam["t"] + t[..., None] * ray[rows, None]
        flat = line.reshape(-1, 3)
        d, _ = _robot_dist(flat, parts)
        reach = np.repeat(step + allowance[row[rows], col[rows]], count)
        tested = (t.ravel() > 0) & (d < required) & (d > reach)
        if fixtures[0] or fixtures[1]:
            tested &= _solid_distance(flat, *fixtures) > reach
        if floor is not None:
            tested &= flat[:, 2] > floor + reach
        left = np.flatnonzero(tested)
        for view in views:
            if view[0] is cam or not len(left):
                continue
            other = view[0]
            ahead = (flat[left] - other["t"]) @ other["R"][:, 2]
            limit = np.maximum(ahead, 0.0) * math.hypot(1 / other["fx"], 1 / other["fy"])
            left = left[~(_sample_clearance(flat[left], view) <= limit)]
        doubt[rows[np.unique(left // count)]] = True
    return points[doubt], gap[row, col][doubt]


def _nearby_clearance(points, radius, view, budget):
    """Search every pixel with a ray that could intersect the search ball.
    探索球に交わり得る光線の画素をすべて調べる。
    """
    cam, rays, first, last, valid = view
    q = (points - cam["t"]) @ cam["R"]
    extent = radius[:, None]
    zlo, zhi = q[:, 2, None] - extent, q[:, 2, None] + extent
    lo, hi = q[:, :2] - extent, q[:, :2] + extent
    scale, centre = np.array([cam["fx"], cam["fy"]]), np.array([cam["cx"], cam["cy"]])
    limit = np.array([cam["W"], cam["H"]]) - 1
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        lo = lo / np.where(lo < 0, zlo, zhi) * scale + centre
        hi = hi / np.where(hi > 0, zlo, zhi) * scale + centre
    left = np.ceil(np.clip(np.where(zlo > 0, lo - _GEOMETRY_EPS_MM, 0), 0, limit + 1)).astype(int)
    right = np.floor(np.clip(np.where(zlo > 0, hi + _GEOMETRY_EPS_MM, limit), -1, limit)).astype(int)
    widths, heights = np.maximum(0, right - left + 1).T
    counts = widths * heights
    rows = np.flatnonzero((counts > 0) & (zhi[:, 0] > 0))
    distance = np.full(len(points), np.inf)
    # Batch the ray queries. A single centre may project across the whole frame.
    # 光線の探索をまとめて行う。単一の中心が画面全体に投影されることがある。
    cumulative = np.r_[0, np.cumsum(counts[rows])]
    begin = 0
    while begin < len(rows) and budget[0] > 0:
        end = max(begin + 1, int(np.searchsorted(cumulative, cumulative[begin] + 65536, side="right")) - 1)
        selected = rows[begin:end]
        pair = np.repeat(selected, counts[selected])
        offset = np.arange(len(pair)) - np.repeat(cumulative[begin:end] - cumulative[begin], counts[selected])
        x, y = left[pair, 0] + offset % widths[pair], left[pair, 1] + offset // widths[pair]
        use = valid[y, x]
        ix = y[use], x[use]
        d = _segment_clearance(q[pair[use]], rays[ix], first[ix], last[ix])
        np.minimum.at(distance, pair[use], d)
        budget[0] -= len(pair)
        begin = end
    return distance


def _ball_clearance(points, half, extent, solid_distance, floor, views, calibration, ball, budget):
    """Upper bound the clearance throughout each centre cell. / 各中心セル全体で空き半径の上限を求める。"""
    clearance = np.maximum(0., solid_distance) + extent
    if floor is not None:
        clearance = np.minimum(clearance, points[:, 2] + half[:, 2] - floor)
    # Distance to any certified free point is an upper bound on the radius that can fit.
    # 空きと確認した点までの距離は、入れる球の半径の上限となる。
    centre_allowance = calibration + extent
    limit = ball - _GEOMETRY_EPS_MM
    search_radius = limit - centre_allowance
    for view in views:
        pending = np.flatnonzero((clearance >= limit) & (search_radius > 0))
        if not len(pending) or budget[0] <= 0:
            return clearance
        budget[0] -= 2 * len(pending)
        d = _sample_clearance(points[pending], view) + centre_allowance[pending]
        clearance[pending] = np.minimum(clearance[pending], d)
    for view in views:
        pending = np.flatnonzero((clearance >= limit) & (search_radius > 0))
        if not len(pending):
            break
        d = _nearby_clearance(points[pending], search_radius[pending], view, budget) + centre_allowance[pending]
        clearance[pending] = np.minimum(clearance[pending], d)
    return clearance


def _gap_at_centres(centres, floor, possible_parts, fixtures, views, calibration):
    """Measure the unresolved ray-model gap at chosen centres. / 選んだ中心で光線モデルの未観測半径を求める。"""
    fit = np.maximum(0., np.minimum(_robot_dist(centres, possible_parts)[0],
                                    _solid_distance(centres, *fixtures[:2]) - fixtures[2]))
    if floor is not None:
        fit = np.minimum(fit, centres[:, 2] - floor)
    for cam, rays, first, last, valid in views:
        rays, first, last = rays[valid], first[valid], last[valid]
        for k, q in enumerate((centres - cam["t"]) @ cam["R"]):
            d = _segment_clearance(q, rays, first, last)
            fit[k] = min(fit[k], max(0., d.min(initial=np.inf) - calibration))
    return fit


def _unseen_balls(low, high, floor, parts, fixtures, views, voxel, size, required, error, pose, calibration, op, budget):
    """Bound boxes of possible ball centres, refining unresolved cells.
    球の中心候補を含むセルの上限を求め、未解決なセルを細分する。
    """
    ball = size * .5
    reach = required + error + ball
    lo = np.maximum(low - ball, np.min([np.minimum(a, b) - r for _, a, b, r in parts], axis=0) - reach)
    hi = np.minimum(high + ball, np.max([np.maximum(a, b) + r for _, a, b, r in parts], axis=0) + reach)
    if floor is not None:
        lo[2] = max(lo[2], floor + ball)
    # A ball centred just outside the grid can still reach the guarded space inside it.
    # 格子の外に中心のある球も格子内の監視範囲に達することがある。
    points, half, _ = _grid(lo, hi, voxel, op)
    certain_parts = _resized_parts(parts, -pose)
    possible_parts = _resized_parts(parts, pose)
    signs = np.array(list(product((-1, 1), repeat=3)))
    for level in range(_CENTRE_REFINEMENT_LEVELS + 1):
        extent = np.linalg.norm(half, axis=1)
        distance, who = _robot_dist(points, parts)
        lower = distance - extent - ball - error
        rows = lower < required
        if not np.any(rows):
            return None, None
        points, half, extent = points[rows], half[rows], extent[rows]
        distance, who, lower = distance[rows], who[rows], lower[rows]
        solid = np.full(len(points), np.inf)
        if len(certain_parts) == len(parts):
            solid = distance + pose
        elif certain_parts:
            solid = _robot_dist(points, certain_parts)[0]
        if fixtures[0] or fixtures[1]:
            solid = np.minimum(solid, _solid_distance(points, *fixtures[:2]) + fixtures[2])
        clearance = _ball_clearance(points, half, extent, solid, floor, views, calibration, ball, budget)
        pending = np.flatnonzero(clearance >= ball - _GEOMETRY_EPS_MM)
        if not len(pending):
            return None, None
        candidates = pending[np.argsort(-clearance[pending], kind="stable")[:len(signs)]]
        centres = points[candidates]
        fit = _gap_at_centres(centres, floor, possible_parts, fixtures, views, calibration)
        witness = (fit >= ball) & (distance[candidates] - ball - error < required)
        if np.any(witness) or budget[0] <= 0 or level == _CENTRE_REFINEMENT_LEVELS or len(pending) * len(signs) > _MAX_GRID_CELLS:
            break
        half = half[pending] * .5
        points = (points[pending, None, :] + half[:, None, :] * signs).reshape(-1, 3)
        half = np.repeat(half, len(signs), axis=0)

    i = pending[np.argmin(lower[pending])]
    nearest = {"distance_mm": float(distance[i] - ball), "lower_bound_mm": float(lower[i]),
               "where_mm": points[i].tolist(), "robot_part": parts[who[i]][0], "from": "unseen ball centres"}
    j = int(np.argmax(fit))
    maximum = clearance[candidates[0]] * 2
    largest = {"where_mm": centres[j].tolist(), "diameter_mm": float(fit[j] * 2),
               "diameter_upper_bound_mm": float(maximum) if np.isfinite(maximum) else None}
    return nearest, largest


def separation_check(cameras, robot, *, bounds_mm, voxel_mm, smallest_object_mm,
                     max_range_mm, human_speed_mm_s, robot_speed_mm_s,
                     reaction_s, stop_time_s, stop_distance_mm, intrusion_mm, depth_sd_mm,
                     robot_pose_error_mm, calibration_error_mm, k_sigma=3.0, margin_mm=None, robot_margin_mm=None,
                     floor_z_mm=None, zero_depth="not_measured", fixtures=None,
                     noise_correlation_px=None, picture_age_s=None, camera_time_spread_s=None, raw_depth=None,
                     dark_objects_read_zero=None):
    """Compare lower bounds on the nearest measured and unseen space with the required distance S.
    実測点と未観測空間までの距離下限を、必要距離 S と比較する。

    This does not replace a safety device. nothing_found_nearer is only given when the facts at the end of the example are stated.
    安全機器の代わりにはならない。例の最後の事実を渡した時だけ nothing_found_nearer と答える。

    Example / 最初の例:

        import numpy as np, separation as sp
        from scipy import ndimage
        robot = {"capsules": [((0, 0, 0), (0, 0, 800), 100.0)]}
        room = [((-3100, -3100, 0), (-3000, 3100, 3000)), ((3000, -3100, 0), (3100, 3100, 3000)),
                ((-3100, -3100, 0), (3100, -3000, 3000)), ((-3100, 3000, 0), (3100, 3100, 3000))]
        random = np.random.default_rng(0)
        cameras, widths, sizes = [], [], []
        for a in np.radians([45, 135, 225, 315]):
            t = np.array([2500 * np.cos(a), 2500 * np.sin(a), 2400.0])
            z = np.array([0, 0, 500.0]) - t
            z /= np.linalg.norm(z)
            x = np.cross(z, [0, 0, 1.0])
            x /= np.linalg.norm(x)
            cam = dict(fx=200.0, fy=200.0, cx=159.5, cy=119.5, width=320, height=240,
                       R=np.stack([x, np.cross(z, x), z], axis=1), t_mm=t)
            # 1. Take pictures of the empty cell. They are drawn here, with noise of 2 mm shared over 3 pixels.
            #    空の場所を何枚か撮る。ここでは 2 mm、3 画素で連動する雑音を付けて描く。
            still = sp.depth_image(cam, capsules=robot["capsules"], boxes=room, floor_z_mm=0)
            noise = ndimage.uniform_filter(random.normal(0, 6.0, (20, 240, 320)), (0, 3, 3))
            pictures = still + noise
            # 2. Measure the size and the width of the noise, here in the middle. / 雑音の大きさと連動の幅を中央で測る。
            measured = sp.depth_noise(pictures[:, 80:160, 100:220])
            widths.append(measured["noise_correlation_px"])
            sizes.append(measured["median_sd_mm"])
            cameras.append(dict(cam, depth_mm=pictures[-1]))
        # 3. Pass both on. The speeds, times and distances are examples, not recommended values.
        #    両方を渡す。速さ・時間・距離は例で、推奨値ではない。
        result = sp.separation_check(
            cameras, robot, bounds_mm=[[-2000, -2000, 0], [2000, 2000, 2200]], voxel_mm=100, smallest_object_mm=200,
            floor_z_mm=0, max_range_mm=None, human_speed_mm_s=1500, robot_speed_mm_s=250, reaction_s=0.1,
            stop_time_s=0.2, stop_distance_mm=25, intrusion_mm=0, robot_pose_error_mm=0, calibration_error_mm=0,
            depth_sd_mm=max(sizes), noise_correlation_px=max(widths),
            # Put in what you measured. These depths are drawn, so they are raw. / 測った値を書く。この深度は計算で作ったので生。
            picture_age_s=0.1, camera_time_spread_s=0.03,
            raw_depth=True)  # On a real cell delete this line until you have checked the settings. / 実機では設定を確かめるまで、この行を消す。
        print(result["summary"])
        picture = sp.separation_picture(result, robot, cameras)  # RGB, seen from above / 上から見た絵

    Pass raw depth. raw_depth=True declares that neither the camera nor your program filled holes or averaged over time.
    Look at the camera's settings to find out, and leave the argument out if you do not know. A dark coat gives a hole,
    and a filled hole shows the wall behind the person, so a wrong declaration can give nothing_found_nearer with a
    person inside S. Runs of pixels without noise are treated as holes, but a fill taken from an earlier picture cannot
    be recognised.
    生の深度を渡す。raw_depth=True は、カメラもプログラムも穴埋めと時間方向の平均をしていないという申告。カメラの設定を
    見て確かめ、分からなければ渡さない。暗い服は穴になり、埋めると後ろの壁の値になるため、誤った申告をすると、人が S の
    内側にいても nothing_found_nearer と出ることがある。雑音の無い画素の並びは穴として扱うが、前の画像の値で埋めた跡は
    見分けられない。

    picture_age_s is the age of the oldest picture when the answer is used, and camera_time_spread_s the time between
    the first and the last picture. S grows by human_speed_mm_s * picture_age_s, and free rays shrink by the way a
    person covers in half the spread. If one is None, the answer is unknown instead of
    nothing_found_nearer. One camera needs no spread. too_close and the other warnings are given without these facts.
    missing_facts lists the arguments that were left out, and summary repeats the declared values.
    Read the time of each picture from the camera, at the middle of the exposure, on one clock for all cameras. The age is the
    time at which the robot uses the answer, computing included, minus the oldest of them. The spread is the newest minus the oldest.
    Use 320 x 240 pixels or more. In a test of 40 empty cells with 4 to 8 cameras, an age of 0.1 s and a spread of 0.033 s, 160 x 120
    pixels gave an answer in 22 % and 320 x 240 in 95 %. The others were unknown.
    picture_age_s は答えを使う時の最も古い画像の古さ、camera_time_spread_s は最初と最後の画像の時刻差。
    S に人の速さ×古さを足し、空き光線を時刻差の半分に人が動く分だけ細くする。None なら
    nothing_found_nearer の代わりに unknown と答える。カメラ一台なら時刻差は要らない。too_close などの警告は、
    渡さなくても出す。渡していない引数は missing_facts に、申告した値は
    summary に入る。時刻は各画像の露光の中央をカメラから読み、全カメラで同じ時計に合わせる。古さは、計算の時間も含めて
    ロボットが答えを使う時刻から最も古い時刻を引いた値。時刻差は最も新しい時刻から最も古い時刻を引いた値。
    320×240 画素以上を勧める。4〜8 台・古さ 0.1 秒・時刻差 0.033 秒の空の 40 場面で、答えが出た割合は
    160×120 で 22 %、320×240 で 95 %。残りは unknown。

    For planning and for studying a layout, not for monitoring a moving robot. Not a safety device and not
    certified for protecting people. The status nothing_found_nearer means that no object of at least
    smallest_object_mm is nearer than S in the space the cameras cover. Smaller objects, such as a hand or an arm
    below that size, and the absence of people have not been checked.
    human_speed_mm_s, intrusion_mm, stop_time_s and stop_distance_mm have no default. Choose them from the
    standards that apply and the data of the equipment. max_range_mm is the value from which a depth means no
    return. Give None only if the camera never writes its range limit as a number. Cameras whose range is shorter
    than the diagonal of the room often leave the answer unknown.
    計画・配置の検討用。動いている間の監視・安全装置ではなく、人を保護する認証も受けていない。
    nothing_found_nearer は、smallest_object_mm 以上の物が見える範囲で S より近くに無いことを表す。
    それより小さい物(手や腕など)と、人がいないことは確かめていない。人の速さ・侵入距離・停止時間・停止距離は
    規格と装置の資料から使う人が決める。max_range_mm 以上の深度は欠測とする。上限を数値で書かないカメラだけ None。
    カメラの届く距離が部屋の対角より短いと unknown になりやすい。

    depth_sd_mm, robot_pose_error_mm and calibration_error_mm have no default either. Give None where the value is
    not known. The summary then says that it is not included.
    edge_pixels_only means that the only near readings are at edges of the robot or the floor, where two surfaces
    in one pixel and a thin object look the same. Such readings are set aside only where other cameras have seen
    their whole sight line to be free within the required distance. nearest_edge names the place.
    深度の雑音・ロボットの姿勢誤差・校正誤差にも既定は無い。分からない時は None とし、答えの文に入れていないと出す。
    edge_pixels_only は、近い読みがロボットか床の縁の画素だけの時の答え。二つの面の混合と細い物は区別できない。
    ほかのカメラが必要距離内の視線全体を空きと見た時だけ、その読みを外す。場所は nearest_edge に入る。

    depth_sd_mm is one number, a dict {"a_mm": a, "b_per_mm": b} for a + b * depth**2, or an array per pixel. A camera
    may carry its own depth_sd_mm. S uses the value at the farthest part of the robot, and every reading its own.
    zero_depth says what 0 means: "not_measured" (default) or "nothing_in_range", free up to max_range_mm.
    Do not use "nothing_in_range" with a camera that also writes 0 for dark or shiny objects, as most do. Such an object
    would count as free space and be missed. The answer is then unknown instead of nothing_found_nearer, unless you state
    with dark_objects_read_zero=False that dark and shiny objects never give 0 in your camera. Hold a black cloth and a
    shiny part in front of it to find out, and leave the argument out if you do not know.
    fixtures gives known solids that are not the robot: spheres, capsules, boxes as (min, max) and error_mm. They may
    be seen without counting as near, and the space behind them stays unseen.
    too_close needs a group of touching pixels larger than noise forms with a chance of 1 % per answer, all cameras together, and at least a
    tenth of the pixels an object of the declared size would cover. few_near_readings means fewer than that, but more
    than noise explains. Readings that noise explains are set aside and counted in chance. This cannot hide an object of
    the declared size, because rays that end on it leave its place unseen. chance["missed_object"] bounds the chance
    that they all read too far by more than k_sigma, for Gaussian noise that is shared over noise_correlation_px.
    noise_correlation_px is the width of the area over which noise moves together, 1 for independent pixels.
    Without it the noise is taken as independent. In 720 empty cells that we made with shared noise, too_close appeared in 0.4 % with
    the right width and in 10.7 % without it. With noise as large as 5 mm at 1 m the answer can stay unknown in an empty cell.
    If it is not known, take 100 pictures of a wall that does not move and pass them to depth_noise. Too small a value
    gives false too_close and weakens the bound on misses. A larger value needs larger groups and shortens free rays.
    nearest_occupied has edge_blend, true where the reading is at a depth step and may be a blend that reads too near.
    nearest_clean is the nearest reading away from steps. With too_close it is None if every near reading is at one. The status does not depend on it.
    only_thinner_than_declared is true when every near object looks narrower than 3/4 of smallest_object_mm, about
    near_width_mm, in the views that show it whole. It is false when no view does,
    which is common, so false does not mean that the object has the declared size. advice says what to change when the status is unknown.
    depth_sd_mm は一つの数、a + b × 深度の 2 乗の係数、画素ごとの配列のどれか。カメラごとの depth_sd_mm も使える。
    zero_depth は 0 の意味(測れなかった・届く範囲に何も無い)。暗い物や光る物にも 0 を返すカメラ
    (多くがそう)で "nothing_in_range" を使うと、その物を空きと数えて見逃す。暗い物や光る物が
    0 にならないと、黒い布や光る部品を写して確かめ、dark_objects_read_zero=False と渡した時だけ nothing_found_nearer と答える。fixtures は位置の分かっている固体で、写っていても
    近い物とせず、陰は死角のまま。too_close は、雑音では全カメラを合わせた答え一回につき 1 % 未満の確率でしかできない大きさの群で、
    指定の物が覆う画素の一割以上の時に出す。それより少なく雑音で説明できない読みは few_near_readings とする。
    雑音で説明できる読みは外して件数を chance に入れる。指定の大きさの物に当たった光線はそこで止まり、その場所は
    見えていないままなので、外しても見逃さない。missed_object は見逃しの確率の上限で、雑音は正規分布とする。
    noise_correlation_px は雑音が一緒に動く範囲の幅(画素)。1 は独立で、渡さない時も独立とみなす。連動する雑音で
    自作した空の 720 場面では、余計な too_close は正しい幅を渡すと 0.4 %、渡さないと 10.7 % だった。1 m で 5 mm ほどの
    大きな雑音では、空の場所でも unknown のままで、近くに無いと言えない事がある。分からない時は、動かない壁を
    100 コマ撮って depth_noise に渡す。小さすぎると誤った too_close が出て、見逃しの上限も保てない。
    nearest_occupied の edge_blend は、深度の段差にあり、混合で近く出ているかもしれない読みの印。
    nearest_clean は段差を除いた最も近い読み。too_close で近い読みがすべて段差なら None。判定には使わない。only_thinner_than_declared は、近い物がすべて
    全体の写った視点で指定の 3/4 より細く見える時に真(幅は near_width_mm)。全体が写った視点が無い時は偽で、
    そうなる事は多い。偽でも、指定の大きさがあるとは限らない。
    advice は unknown の時に何を直せばよいかを示す。

    Returns a dict with status (nothing_found_nearer, too_close, few_near_readings, edge_pixels_only, or unknown), required_mm and its
    terms, nearest_occupied, nearest_unknown, nearest_outside, nearest_edge, largest_unseen, a summary, cube counts, and notes. A nearest item gives
    distance_mm, lower_bound_mm, where_mm, robot_part, and from. An unseen-ball item's where_mm gives
    its centre, with the distance referring to its surface. S is the sum of the approach, stopping,
    intrusion and uncertainty terms. A measured lower bound below S gives too_close. An exterior bound below S,
    or an unseen ball of the declared smallest_object_mm that could reach within S, gives unknown.
    With too_close the search for unseen balls is skipped, and largest_unseen is None.
    largest_unseen brackets the largest possible diameter near the guarded region using a sampled
    fit at where_mm and an upper bound over candidate cells (None if unbounded). The fit uses the
    free segments supported by the depth evidence. A centre cell can stay unresolved at the refinement
    limit. Thinner objects or features may be missed.
    The declaration must reach the largest of the voxel diagonal, the pixel diagonal at the far edge
    of the grid, and twice the range allowance. These limits use mm and are returned as resolution_mm
    and smallest_supported_mm. Depth, robot pose and calibration allowances must bound actual errors.
    calibration_error_mm bounds displacement of a corresponding point anywhere along a ray, including
    the camera origin. robot_margin_mm can increase the pose allowance. margin_mm can shorten free rays.
    too_close の時は未観測の球を探さず、largest_unseen は None とする。
    判定、必要距離の各項、最も近い実測・未観測箇所、最大の未観測箇所、概要、セル数、注記を返す。
    未観測の球では位置は中心、距離は球の表面までを表す。
    接近・停止・侵入・不確かさの項の和を S とする。実測の距離下限が S 未満なら too_close、
    格子外の距離下限が S 未満、または指定直径の球が S 内に達し得るなら unknown とする。
    largest_unseen は監視範囲付近で、観測に基づく空き光線までの候補点の直径とセル全体での上限を返す。
    細分の上限に達した中心セルは未解決のままとする。
    指定より薄い物体や形状は見落とすことがある。指定直径はセルの対角長、格子遠端の画素対角長、
    距離誤差の二倍の最大値以上とする。深度・姿勢・校正の誤差は指定範囲内とする。
    校正誤差はカメラ位置を含め光線上の各点の位置ずれを制限する。各余裕で姿勢・深度の許容誤差を増やせる。
    """
    op = "separation_check"
    cams = [_camera(c, op) for c in ([cameras] if isinstance(cameras, dict) else cameras)]
    if not cams:
        raise ValueError("%s: at least one camera is needed" % op)
    parts = _robot(robot, op)
    bounds = np.asarray(bounds_mm, dtype=np.float64)
    if bounds.shape != (2, 3) or not np.all(np.isfinite(bounds)) or np.any(bounds[1] <= bounds[0]):
        raise ValueError("%s: bounds_mm must be [[xmin, ymin, zmin], [xmax, ymax, zmax]] with max > min" % op)
    floor = _floor(floor_z_mm, op)
    v = _pos(voxel_mm, "voxel_mm", op)
    size = _in_unit(_pos(smallest_object_mm, "smallest_object_mm", op), "smallest_object_mm", op, 5)
    vh = _in_unit(_pos(human_speed_mm_s, "human_speed_mm_s", op), "human_speed_mm_s", op, 300, 10000,
                  ". For slower people pass 300, which is on the safe side")
    vr = _in_unit(_pos(robot_speed_mm_s, "robot_speed_mm_s", op, True), "robot_speed_mm_s", op, 10, 50000,
                  ". For a slower robot pass 10, which is on the safe side")
    Tr = _in_unit(_pos(reaction_s, "reaction_s", op, True), "reaction_s", op, 0, 30)
    Ts = _in_unit(_pos(stop_time_s, "stop_time_s", op, True), "stop_time_s", op, 0, 60)
    if stop_distance_mm is None or intrusion_mm is None:
        raise ValueError("%s: stop_distance_mm and intrusion_mm must be numbers" % op)
    Ss = _in_unit(_pos(stop_distance_mm, "stop_distance_mm", op, True), "stop_distance_mm", op, 0, 20000)
    # Even braking covers half of speed times stop time. / 一定の減速なら、速さ×停止時間の半分を進む。
    if Ss and vr * Ts > 10 * Ss:
        raise ValueError("%s: stop_distance_mm = %g is too short for robot_speed_mm_s = %g and stop_time_s = %g. "
                         "Give it in mm" % (op, Ss, vr, Ts))
    max_range = math.inf if max_range_mm is None else _in_unit(
        _pos(max_range_mm, "max_range_mm", op), "max_range_mm", op, 50)
    if np.max(bounds[1] - bounds[0]) < 20:
        raise ValueError("%s: bounds_mm is less than 20 mm long. Give it in mm" % op)
    for c in cams:
        seen = c["D"][np.isfinite(c["D"])]
        if len(seen) and seen.max() < 50:
            raise ValueError("%s: every depth is below 50. Give depth_mm in mm" % op)
    age = 0.0 if picture_age_s is None else _in_unit(_pos(picture_age_s, "picture_age_s", op, True), "picture_age_s", op, 0, 10)
    spread = 0.0 if camera_time_spread_s is None else _in_unit(
        _pos(camera_time_spread_s, "camera_time_spread_s", op, True), "camera_time_spread_s", op, 0, 10)
    if picture_age_s is not None and spread > age:
        raise ValueError("%s: picture_age_s is the age of the oldest picture and cannot be below camera_time_spread_s" % op)
    age = max(age, spread)
    if raw_depth not in (None, True):
        raise ValueError("%s: depth with filled holes or averaged over time cannot be used, because it can hide a dark or "
                         "moving person. Turn these filters off in the camera and pass NaN in the holes" % op)
    C = _in_unit(_pos(intrusion_mm, "intrusion_mm", op, True), "intrusion_mm", op, 5, 5000)
    left_out = [name for name, value in (("depth noise", 0 if all(c["noise"] is not None for c in cams) else depth_sd_mm), ("robot pose error", robot_pose_error_mm),
                                         ("calibration error", calibration_error_mm)) if value is None]
    k = _pos(k_sigma, "k_sigma", op, True)
    noises = [_noise(depth_sd_mm if c["noise"] is None else c["noise"], op) for c in cams]
    for c, spec in zip(cams, noises):
        if spec[2] is not None and spec[2].shape != (c["H"], c["W"]):
            raise ValueError("%s: a depth_sd_mm array must match the picture of its camera" % op)
    for a, b, x in noises:
        # A value in metres would shorten S. / m で渡した値は S を縮める。
        if x is None and b == 0:
            _in_unit(a, "depth_sd_mm", op, .01)
    width = 1.0 if noise_correlation_px is None else _pos(noise_correlation_px, "noise_correlation_px", op)
    if width < 1:
        raise ValueError("%s: noise_correlation_px must be 1 (independent pixels) or more" % op)
    k_ray = _ray_sigmas(k, width)
    share = _CHANCE / (3 * len(cams))  # Three kinds of groups per camera. / カメラごとに三種類の群を調べる。
    solids, boxes, fixture_error = _fixtures(fixtures, op)
    if zero_depth not in ("not_measured", "nothing_in_range"):
        raise ValueError("%s: zero_depth must be 'not_measured' or 'nothing_in_range'" % op)
    if zero_depth == "nothing_in_range" and max_range_mm is None:
        raise ValueError("%s: zero_depth 'nothing_in_range' needs max_range_mm" % op)
    # The noise term of S is taken at the farthest part of the robot. / S の雑音の項はロボットの最も遠い所で取る。
    depth_error = 0.0
    for c, spec in zip(cams, noises):
        z = max(float((end - c["t"]) @ c["R"][:, 2]) + r for _, a, b, r in parts for end in (a, b))
        if spec[2] is not None:
            # Walls beyond the robot do not enter S. / ロボットより遠い壁の値は S に入れない。
            depth_error = max(depth_error, k * float(spec[2][c["D"] <= z].max(initial=0.0)))
            continue
        depth_error = max(depth_error, k * float(_noise_at(spec, np.array([max(z, 0.0)]), k)[0]))
    exact_depth = all(k * max(a, b, 0.0 if x is None else x.max()) == 0 for a, b, x in noises)
    pose_error = 0.0 if robot_pose_error_mm is None else _pos(robot_pose_error_mm, "robot_pose_error_mm", op, True)
    if robot_margin_mm is not None:
        pose_error = max(pose_error, _pos(robot_margin_mm, "robot_margin_mm", op, True))
    calibration = 0.0 if calibration_error_mm is None else _pos(calibration_error_mm, "calibration_error_mm", op, True)
    margin = 0.0 if margin_mm is None else _pos(margin_mm, "margin_mm", op, True)
    drift = .5 * spread * vh  # A person moves this far from the middle of the spread. / 時刻差の中央から人が動く距離。
    h = .5 * math.sqrt(3) * v
    terms = {"human_v_h_(T_r+T_s)": vh * (Tr + Ts), "picture_age_v_h_T_a": vh * age, "robot_v_r_T_r": vr * Tr, "robot_stop_S_s": Ss,
             "intrusion_C": C, "sensor_Z_d": depth_error + calibration + h, "robot_pose_Z_r": pose_error}
    S = sum(terms.values())
    error = depth_error + pose_error + calibration
    if not math.isfinite(S + error):
        raise ValueError("%s: required distance and combined errors must be finite" % op)
    notes = [NOT_A_SAFETY_DEVICE]
    if Ss > vr * Ts * (1 + 1e-9):
        notes.append("stop_distance_mm is longer than robot_speed_mm_s times stop_time_s, which a braking robot cannot travel. The speed "
                     "is too small or the distance includes a reserve. Check that the speed is in mm/s, not cm/s.")
    elif Ss == 0 and vr * Ts > 0:
        notes.append("stop_distance_mm is 0 although the robot moves and needs time to stop. Give the distance it travels while stopping.")
    for name, value in (("robot_pose_error_mm", pose_error), ("calibration_error_mm", calibration)):
        if 0 < value < .05:
            notes.append(f"{name} is {value:g} mm. Repeatability is not absolute accuracy. Give the absolute error, in mm.")
    if not exact_depth and noise_correlation_px is None:
        notes.append("depth noise was taken as independent from pixel to pixel. Give noise_correlation_px if it is not.")
    if dark_objects_read_zero not in (None, False, True):
        raise ValueError("%s: dark_objects_read_zero must be True, False or None" % op)
    missing_facts = []
    if picture_age_s is None:
        missing_facts.append("picture_age_s")
    if camera_time_spread_s is None and len(cams) > 1:
        missing_facts.append("camera_time_spread_s")
    if raw_depth is None:
        missing_facts.append("raw_depth")
    if zero_depth == "nothing_in_range" and dark_objects_read_zero is not False:
        missing_facts.append("dark_objects_read_zero")
    how = {"picture_age_s": "picture_age_s (measured)", "camera_time_spread_s": "camera_time_spread_s (measured)",
           "raw_depth": "raw_depth (see the camera's settings for hole filling and averaging)",
           "dark_objects_read_zero": "dark_objects_read_zero (test with a black cloth)"}
    ask = ("A person could be missed because these facts about the pictures are not declared: "
           + ", ".join(how[name] for name in missing_facts)
           + ". Find them out and declare what is true. Leave out what you do not know.") if missing_facts else None
    declared = [] if picture_age_s is None else [f"oldest picture {age:g} s old"]
    if camera_time_spread_s is not None:
        declared.append(f"{spread:g} s between the first and the last picture")
        if spread == 0 and len(cams) > 1:
            notes.append("camera_time_spread_s was declared as 0. This is true only if one trigger starts all cameras.")
    if raw_depth:
        declared.append("depth neither hole-filled nor averaged over time")
    if zero_depth == "nothing_in_range" and dark_objects_read_zero is False:
        declared.append("dark objects never read 0")
    declared.append(f"person at most {vh:g} mm/s, robot {vr:g} mm/s")
    if ask:
        notes.append(ask)
    if left_out:
        notes.append("no value was given for " + ", ".join(left_out) + ". The answer does not include them.")

    low, high = bounds[0].copy(), bounds[1]
    if floor is not None:
        low[2] = max(low[2], floor)
    points, half, shape = _grid(low, high, v, op)
    distance, _ = _robot_dist(points, parts)
    radius = np.linalg.norm(half, axis=1)
    lower = distance - radius - error
    resolution = _resolution(cams, noises, k, points[(lower < S) & (distance > 0)], 2 * h)
    # Noise is reported but does not limit the declaration. It shortens the free rays instead.
    # 雑音は値を返すだけで宣言を制限しない。空き光線を短くする形で効く。
    supported_size = max(resolution["voxel_mm"], resolution["pixel_pitch_mm"])
    if not math.isfinite(supported_size) or size < supported_size:
        raise ValueError(f"{op}: smallest_object_mm {size:g} is below the smallest supported value "
                         f"of {float(supported_size)!r} mm (voxel {resolution['voxel_mm']:.9g} mm, "
                         f"pixel pitch {resolution['pixel_pitch_mm']:.9g} mm). Use voxel_mm of at most "
                         f"{size / math.sqrt(3):.4g} and pixels at most {size:g} mm apart near the robot, or declare a larger size")
    inside = _inside_cells(points, half, distance, radius, parts, pose_error)
    free = np.zeros(len(points), dtype=bool)
    observed = np.zeros(len(points), dtype=bool)
    occupied = np.zeros(len(points), dtype=bool)
    vertices, gaps = [], []
    skipped = 0
    model_returns = 0
    contradictions = []
    certified = False
    usable = False
    exact = exact_depth and pose_error == 0.0 and calibration == 0.0 and fixture_error == 0.0
    refine = exact and any("model_clear" in cam for cam in cams)
    views, ray_views, edges, near_groups = [], [], [], []
    few_points, few_gaps, blended, widths = [], [], [], []
    missing_share, filled_pixels = 0.0, 0
    chance = {"pixels": 0, "expected_outliers": 0.0, "set_aside": 0, "false_group": 0.0, "missed_object": 0.0}
    outliers, misses = [], []                                    # one number per camera, added at the end: the order of the cameras must not show
    model_error = pose_error + calibration
    possible_parts = _resized_parts(parts, model_error)
    certain_parts = _resized_parts(parts, -model_error)
    known_error = fixture_error + calibration
    possible_boxes, certain_boxes = _resized_boxes(boxes, known_error), _resized_boxes(boxes, -known_error)
    possible_solids = possible_parts + _resized_parts(solids, known_error)
    certain_solids = certain_parts + _resized_parts(solids, -known_error)

    for cam, spec in zip(cams, noises):
        if _inside_model(cam["t"], possible_solids, None if floor is None else floor + calibration, 0.0, possible_boxes):
            skipped += 1
            continue
        D = np.where(cam["D"] < max_range, cam["D"], np.nan)
        nothing = cam["zero"] & (zero_depth == "nothing_in_range")
        D = np.where(nothing, max_range, D)
        rays = _pixel_rays(cam)
        ray_length = np.linalg.norm(rays, axis=-1)
        valid = np.isfinite(D)
        sigma = _noise_at(spec, np.where(valid, D, 0.0), k)
        filled = _filled_holes(D, sigma, width) & ~nothing if k > 0 else np.zeros_like(valid)
        if np.any(filled):
            filled_pixels += int(filled.sum())
            D = np.where(filled, np.nan, D)
            valid &= ~filled
        reach = k * sigma
        slack = reach + _GEOMETRY_EPS_MM
        noisy = bool(np.any(sigma[valid] > 0)) and k > 0
        missing_share = max(missing_share, 1.0 - float(np.mean(valid)))
        steps = _dilate(_depth_steps(D, cam, reach))
        unsure = steps | _too_many_missing(~valid, cam, D, size, noisy)
        world_rays = rays @ cam["R"].T
        expected = _render_depth(cam, rays, certain_solids, certain_boxes, None if floor is None else floor - calibration)
        first_possible = expected if model_error == 0.0 and known_error == 0.0 else _render_depth(
            cam, rays, possible_solids, possible_boxes, None if floor is None else floor + calibration)
        if exact:
            match = valid & np.isclose(D, expected, rtol=1e-12, atol=_GEOMETRY_EPS_MM)
            passes_model = valid & (D > expected) & ~match
        else:
            passes_model = valid & (D - slack > expected)
            plausible = valid & ~passes_model & (D + slack >= first_possible)
            hits = cam["t"] + D[plausible, None] * world_rays[plausible]
            ray_error = ray_length[plausible] * reach[plausible] + _GEOMETRY_EPS_MM
            on_surface = np.abs(_robot_dist(hits, parts)[0]) <= ray_error + model_error
            if solids or boxes:
                on_surface |= np.abs(_solid_distance(hits, solids, boxes)) <= ray_error + known_error
            if floor is not None:
                on_surface |= (np.abs(hits[:, 2] - floor) <= calibration + _GEOMETRY_EPS_MM
                               + reach[plausible] * np.abs(world_rays[plausible, 2]))
            match = np.zeros_like(valid)
            match[plausible] = on_surface
        model_returns += int(np.count_nonzero(match & ~nothing))
        gap_map = (np.where(valid, D, 0.0) * math.hypot(0.5 / cam["fx"], 0.5 / cam["fy"])
                   + reach * ray_length + pose_error + calibration)
        # The robot and the floor alone can give these depths where two of their surfaces share a pixel.
        # ロボットと床の二面が一画素に入るだけで、この深度になり得る。
        front = _nearest_neighbour_depth(first_possible)
        back = -_nearest_neighbour_depth(-expected)
        # A blend carries the noise of the farthest surface in it. / 混合画素には、混ざった中で最も遠い面の雑音が入る。
        noise_around = -_nearest_neighbour_depth(-np.where(valid, sigma, np.nan))
        noise_around = np.where(np.isfinite(noise_around), noise_around, sigma)
        blend = back > front + 4 * reach + 2 * np.where(valid, D, 0.0) * math.hypot(1 / cam["fx"], 1 / cam["fy"])
        loose = np.where(blend, k * noise_around, reach) + _GEOMETRY_EPS_MM
        edge = valid & ~match & ~nothing & (D + loose >= front) & (D - loose <= back)
        passes_model &= ~edge
        unsure |= edge
        keep = valid & ~match & ~edge & ~nothing
        pts = cam["t"] + D[keep, None] * world_rays[keep]
        if not np.all(np.isfinite(pts)):
            raise ValueError("%s: depth_mm back-projection must be finite" % op)
        # Decide on groups of pixels. A picture of this size always holds a few readings beyond k_sigma.
        # 画素の群で決める。この画素数なら k_sigma を超える読みは必ず少し出る。
        pixels = int(np.count_nonzero(valid))
        chance["pixels"] += pixels
        above = np.ones(keep.shape, dtype=bool)
        near = _mark_near(cam, D, world_rays, keep, gap_map, parts, S)
        if floor is not None:
            above[keep] = pts[:, 2] > floor
        near &= above
        with np.errstate(divide="ignore", invalid="ignore"):
            deviation = np.where(D < first_possible, first_possible - D, D - expected)
            deviation = deviation / np.where(blend, noise_around, sigma)
            around = _surrounding_depth(D, near)
            far_around = np.zeros_like(near)
            measured = near & np.isfinite(around)
            far_around[measured] = (_robot_dist(cam["t"] + around[measured, None] * world_rays[measured], parts)[0]
                                    - gap_map[measured] >= S)
            deviation = np.where(far_around, np.minimum(deviation, np.abs(D - around) / sigma), deviation)
        label, group_size, large, by_chance = _split_by_chance(near, deviation, pixels, k, noisy, width, share, blend)
        if noisy:
            q = math.erfc(k / math.sqrt(2))
            outliers.append(pixels * q)
            chance["false_group"] = _CHANCE
            # A miss needs a ray through the object and its measured neighbours all beyond the allowance.
            # 見逃しには、物を貫く光線と周囲の読みがすべて余裕を超えて外れる必要がある。
            z = max(1.0, float(np.min([(end - cam["t"]) @ cam["R"][:, 2] for _, a, b, _ in parts for end in (a, b)])) - S)
            covered = min(pixels, math.pi / 4 * size * size * cam["fx"] * cam["fy"] / z ** 2)
            misses.append(covered * (q / 2) ** 3)
        chance["set_aside"] += int(np.count_nonzero(by_chance))
        if np.any(large):
            depth_of = ndimage.median(D, label, np.arange(len(group_size)))
            with np.errstate(divide="ignore", invalid="ignore"):
                full = math.pi / 4 * size * size * cam["fx"] * cam["fy"] / np.square(depth_of)
            enough = large & (group_size >= np.ceil(.1 * np.nan_to_num(full)))[label]
        else:
            enough = large
        few = near & ~enough & ~by_chance
        far = keep & above & ~near
        for mask, where, sizes in ((enough, vertices, gaps), (far, vertices, gaps), (few, few_points, few_gaps)):
            if np.any(mask):
                where.append(cam["t"] + D[mask, None] * world_rays[mask])
                sizes.append(gap_map[mask])
                if where is vertices:
                    blended.append(steps[mask])
        if np.any(enough):
            raised = np.ones(D.shape, dtype=bool)
            if floor is not None:
                raised = cam["t"][2] + D * world_rays[..., 2] > floor + calibration + reach * ray_length + 2 * gap_map
            widths.append(_group_width(label, np.unique(label[enough]), D, keep & above, raised, cam, size, reach))
        near_groups.append(int(np.count_nonzero(enough)))
        _, _, _, edge_noise = _split_by_chance(edge, deviation, pixels, k, noisy, width, share, blend)
        chance["set_aside"] += int(np.count_nonzero(_mark_near(cam, D, world_rays, edge_noise, gap_map, parts, S)))
        if np.any(edge & ~edge_noise):
            edges.append((cam, D, edge & ~edge_noise, gap_map, np.maximum(reach, margin) + error))
        _, _, _, by_noise = _split_by_chance(passes_model, deviation, pixels, k, noisy, width, share, blend)
        unsure |= by_noise
        passes_model &= ~by_noise
        above = above[keep]
        if len(points):
            in_grid = above & np.all((pts >= low) & (pts <= high), axis=1)
            ijk = np.minimum(np.floor((pts[in_grid] - low) / v).astype(int), np.array(shape) - 1)
            occupied[np.ravel_multi_index(ijk.T, shape)] = True

        if np.any(passes_model):
            # A contradiction may indicate an incorrect pose or floor. / 姿勢や床面の誤りを示す矛盾。
            r, c = np.argwhere(passes_model)[0]
            contradictions.append((cam["t"] + world_rays[r, c] * expected[r, c]).tolist())
            continue

        # Rays are evidence only where the declared object covers two pixels. / 指定の物が二画素以上に写る範囲だけを証拠とする。
        cap = size / (2 * math.hypot(1 / cam["fx"], 1 / cam["fy"]))
        depth = np.where(valid & ~unsure, _nearest_neighbour_depth(D), 0.0)
        allowance = np.maximum(k_ray * sigma, margin)
        cell_margin = np.maximum(allowance, v * .25) if margin_mm is None else allowance
        model_clear = cam.get("model_clear")
        model_evidence = None
        stop = depth
        if model_clear is not None and exact:
            # Independent per-pixel evidence stops at the actual first model surface on each ray.
            # 独立した画素別証拠は、各光線が最初に当たるモデル面で止まる。
            use = np.isfinite(model_clear)
            if np.any(use):
                unexpected = np.where(valid & ~match, D, np.inf)
                model_evidence = np.where(use, np.minimum(model_clear, unexpected), depth)
                stop = np.where(use, np.minimum(model_evidence, expected), depth)
                depth = np.where(use, 0.0, depth)
        segments = _free_segments(cam, rays, world_rays, np.minimum(stop - allowance, cap), low, high, calibration + drift)
        if np.any(segments[-1]):
            ray_views.append(segments)
            if model_evidence is not None:
                certified |= bool(np.any(segments[-1] & np.isfinite(model_clear)))
        usable |= bool(np.any(valid) or (model_evidence is not None and np.any(model_evidence > 0)))
        ids, seen, supported = _covered_cells(cam, points, half, ~inside & ~free, depth - cell_margin,
                                              None if model_evidence is None else model_evidence - cell_margin,
                                              parts, calibration + drift, 0.0)
        observed |= seen
        certified |= supported
        free[ids] = True
        if refine:
            views.append((cam, depth - cell_margin, None if model_evidence is None else model_evidence - cell_margin))

    if refine and any(model is not None for _, _, model in views):
        near_boundary = np.flatnonzero(~inside & ~occupied & ~free & (distance <= radius) & (lower < S))
        # Bound the temporary arrays used for subcells. / 小セル用の一時配列をまとめて処理する量を制限する。
        for start in range(0, len(near_boundary), 8192):
            rows = near_boundary[start:start + 8192]
            resolved, supported = _covered_subcells(points[rows], half[rows], views, parts, 0.0)
            free[rows[resolved]] = True
            certified |= supported

    free &= ~occupied & ~inside
    occupied &= ~inside
    unknown = ~inside & ~occupied & ~free
    exterior, bounds_notes = _outside_bounds(bounds, floor, parts, S, error)
    nearest_occupied = _nearest_points(np.vstack(vertices), np.concatenate(gaps), parts,
                                       np.concatenate(blended)) if vertices else None
    nearest_few = _nearest_points(np.vstack(few_points), np.concatenate(few_gaps), parts) if few_points else None
    too_close = any(near_groups)
    nearest_clean = None
    if vertices and not np.all(np.concatenate(blended)):
        clean = ~np.concatenate(blended)
        nearest_clean = _nearest_points(np.vstack(vertices)[clean], np.concatenate(gaps)[clean], parts)
        nearest_clean["from"] = "measured points away from depth steps"
        if too_close and nearest_clean["lower_bound_mm"] >= S:
            nearest_clean = None
    seen_whole = [w for w in widths if w is not None]
    thinner = bool(seen_whole) and max(seen_whole) < .75 * size
    hidden = largest = nearest_edge = None
    budget = [_MAX_RAY_TESTS]
    if not too_close:
        doubts = [_edge_doubts(*item[:4], item[4] + 2 * drift, parts, floor, (solids, boxes), S, ray_views) for item in edges]
        if doubts:
            nearest_edge = _nearest_points(np.vstack([d[0] for d in doubts]), np.concatenate([d[1] for d in doubts]), parts)
        if nearest_edge is not None:
            nearest_edge["from"] = "edge pixels"
        hidden, largest = _unseen_balls(low, high, floor, parts, (solids, boxes, fixture_error + calibration), ray_views, v, size, S, error,
                                       pose_error, calibration + drift, op, budget)
    unseen = exterior + ([hidden] if hidden is not None else [])
    if contradictions:
        where = min(contradictions)
        d, part = _robot_dist(np.asarray([where]), parts)
        unseen.append({"distance_mm": float(d[0]), "lower_bound_mm": 0.0, "where_mm": where,
                       "robot_part": parts[part[0]][0], "from": "inconsistent model"})
        notes.append("depth returns pass behind the declared robot or floor. Check their poses and camera calibration.")
    if skipped:
        notes.append("%d camera(s) inside the robot or at or below the floor supplied no visibility evidence" % skipped)
    if model_returns:
        notes.append(f"{model_returns} depth returns are consistent with the declared robot or floor surface "
                     "and its error bounds")
    if certified:
        notes.append("visibility uses the supplied model_clear_mm evidence and assumes exact geometry and calibration")
    elif not exact and any("model_clear" in cam for cam in cams):
        notes.append("model_clear_mm requires zero depth, pose and calibration uncertainty")

    nearest_unknown = min(unseen, key=lambda x: x["lower_bound_mm"])
    nearest_outside = min(exterior, key=lambda x: x["lower_bound_mm"])
    status = NOTHING_FOUND
    action = None
    if too_close:
        status = "too_close"
        action = "Move the measured obstruction until its distance lower bound reaches S."
        if nearest_occupied["edge_blend"]:
            action += (" The nearest reading is at a depth step, where two surfaces can blend, so the object may be farther. ")
            action += ("Every near reading is at a step." if nearest_clean is None else
                       f"Away from steps the nearest is {nearest_clean['distance_mm']:.1f} mm.")
        if thinner:
            action += (f" Everything near looks at most {max(seen_whole):.0f} mm wide, thinner than the declared "
                       f"{size:g} mm, in the {len(seen_whole)} view(s) that show it whole.")
    elif nearest_unknown["lower_bound_mm"] < S:
        status = "unknown"
        if contradictions:
            action = "Check the robot and floor poses and the camera calibration."
        elif bounds_notes:
            action = bounds_notes[0]
        elif usable and largest is not None:
            where = ", ".join(f"{x:.1f}" for x in largest["where_mm"])
            action = f"Aim a camera at ({where}) mm from a different angle to cover this gap."
    elif not usable:
        status = "unknown"
    few_count = sum(map(len, few_points))
    if status == NOTHING_FOUND and nearest_few is not None:
        status = FEW_READINGS
        where = ", ".join(f"{x:.1f}" for x in nearest_few["where_mm"])
        action = (f"{few_count} readings are nearer than S, the nearest at ({where}) mm. They are fewer than an object of "
                  "the declared size would give, but noise does not explain them. Check that place.")
    elif status == NOTHING_FOUND and nearest_edge is not None:
        status = EDGES_ONLY
        where = ", ".join(f"{x:.1f}" for x in nearest_edge["where_mm"])
        action = (f"Only pixels on the edges of the robot or the floor read nearer than S, near ({where}) mm. They may "
                  "be two surfaces blended in one pixel or a thin object. Check that place, or let another camera see it.")
    if too_close and noise_correlation_px is None and not exact_depth:
        notes.append("the near readings may be a clump of noise. Measure the width with depth_noise and pass noise_correlation_px "
                     "to get fewer false alarms. Treat the answer as too_close until then.")
    if status == NOTHING_FOUND and ask:
        status = "unknown"
        action = ask
    if not usable:
        notes.append("camera evidence is unavailable for visibility checks")
        if action is None:
            action = "Supply valid depth returns from cameras with free origins."
    notes.extend(bounds_notes)
    advice = []
    if status == "unknown" and action is ask is not None:
        advice.append(ask)
    elif status == "unknown":
        if ask:
            advice.append(ask)
        advice.extend(bounds_notes)
        fit = 0.0 if largest is None else largest["diameter_mm"]
        if 2 * resolution["pixel_pitch_mm"] > size:
            advice.append(f"Pixels are {resolution['pixel_pitch_mm']:.0f} mm apart at the worst place. Sight lines count only "
                          f"where the declared object covers two. Use a picture with more pixels, move the cameras closer, or "
                          f"declare at least {math.ceil(2 * resolution['pixel_pitch_mm'])} mm.")
        if resolution["depth_noise_mm"] > size:
            advice.append(f"Depth noise spans {resolution['depth_noise_mm']:.0f} mm at the worst place, more than the declared "
                          "size. Move the cameras closer or declare a larger size.")
        if missing_share > .05:
            advice.append(f"Up to {100 * missing_share:.0f} % of the pixels of a camera have no return. A dark object could hide "
                          "there. Do not fill the gaps. Add a camera or light that sees these places, or declare a larger size.")
        if budget[0] <= 0:
            advice.append("The search for unseen places was stopped at its limit before every place was decided. Use fewer "
                          "pixels or cameras, a larger size, or pictures with fewer gaps.")
        elif largest is not None and fit < size:
            advice.append("The largest gap found is smaller than the declared size but could not be ruled out. Try a smaller "
                          f"voxel_mm (now {v:g}).")
        if len(cams) - skipped < 4 and not bounds_notes:
            advice.append(f"Only {len(cams) - skipped} camera(s) could be used. Space behind the robot usually needs four or more.")
        if filled_pixels:
            advice.append(f"{filled_pixels} pixels carry no noise, as filled holes do, and were treated as missing. "
                          "Turn hole filling off in the camera.")
        if drift > 0 and drift + calibration >= .25 * size:
            advice.append(f"A person moves {drift:.0f} mm within half the time spread of the cameras. Trigger them closer together.")
        if len(advice) == bool(ask) and action is not None:
            advice.append(action)
        if largest is not None:
            advice.append("If a dark or shiny object may stand there, its pixels have no return. Look at that place, or add light or a camera.")
        if not advice:
            advice.append("Add a camera that sees the place given in nearest_unknown.")
    diameter_text = str(size).removesuffix(".0")
    label = status.replace("_", " ")
    if status == NOTHING_FOUND:
        label = (f"no object of at least {diameter_text} mm is nearer than S in the space the cameras cover. "
                 f"Objects smaller than {diameter_text} mm and the absence of people were not checked")
    measured = "none" if nearest_occupied is None else f"{nearest_occupied['distance_mm']:.1f} mm"
    summary = f"{label}. S = {S:.1f} mm. Nearest measured distance {measured}."
    if largest is not None:
        where = ", ".join(f"{x:.1f}" for x in largest["where_mm"])
        upper = largest["diameter_upper_bound_mm"]
        upper_text = "unbounded" if upper is None else f"up to {upper:.1f} mm across"
        summary += (f" Unseen gap of {largest['diameter_mm']:.1f} mm near ({where}) mm. "
                    f"Largest possible gap {upper_text}.")
    if action is not None:
        summary += f" {action}"
    chance["expected_outliers"], chance["missed_object"] = math.fsum(outliers), math.fsum(misses)
    if chance["set_aside"]:
        summary += (f" {chance['set_aside']} near readings of {chance['pixels']} were set aside as noise "
                    f"({chance['expected_outliers']:.0f} beyond {k:g} sd are expected by chance).")
    summary += " Declared by the caller, not checked: " + ", ".join(declared) + "."
    if left_out:
        summary += " Not included, no value given: " + ", ".join(left_out) + "."
    return {"status": status, "required_mm": float(S), "required_terms_mm": terms,
            "formula": "S = v_h (T_r + T_s + T_a) + v_r T_r + S_s + C + Z_d + Z_r", "source": SOURCE,
            "smallest_object_mm": size, "smallest_supported_mm": float(supported_size), "resolution_mm": resolution,
            "nearest_occupied": nearest_occupied, "nearest_unknown": nearest_unknown, "nearest_outside": nearest_outside,
            "nearest_edge": nearest_edge, "nearest_few": nearest_few, "nearest_clean": nearest_clean,
            "only_thinner_than_declared": thinner if too_close else None,
            "near_width_mm": float(max(seen_whole)) if thinner else None, "advice": advice, "missing_facts": missing_facts, "chance": chance, "largest_unseen": largest, "summary": summary,
            "cubes": {"free": int(free.sum()), "occupied": int(occupied.sum()), "unknown": int(unknown.sum()),
                      "robot": int(inside.sum()), "size_mm": v, "never_seen": int((~observed & ~inside).sum())},
            "notes": notes}


def separation_picture(result, robot, cameras=(), *, pixels=480):
    """Draw the answer of separation_check from above, as an RGB uint8 picture.
    separation_check の答えを上から見た RGB の絵にする。

    Grey is the robot, light orange the required distance S around it, blue squares the cameras. A red dot is the nearest
    reading and a purple ring the largest unseen gap. The picture is flat, so heights are not shown, and it is no evidence that a place is free.
    灰色がロボット、薄い橙が必要距離 S、青い四角がカメラ。赤い点は最も近い読み、紫の輪は最大の死角。
    高さは描かない。色の無い場所が空いている証拠にはならない。
    """
    op = "separation_picture"
    n = int(_pos(pixels, "pixels", op))
    if n < 32:
        raise ValueError("%s: pixels must be 32 or more" % op)
    if not isinstance(result, dict) or "required_mm" not in result:
        raise ValueError("%s: result must come from separation_check" % op)
    parts = _robot(robot, op)
    cams = [_camera(c, op, need_depth=False) for c in ([cameras] if isinstance(cameras, dict) else cameras)]
    S = result["required_mm"]
    marks = [result[name] for name in ("nearest_occupied", "nearest_few", "nearest_edge") if result.get(name)][:1]
    gap = result.get("largest_unseen")
    flat = [(name, a * [1, 1, 0], b * [1, 1, 0], r) for name, a, b, r in parts]
    reach = [end[:2] + sign * (r + S) for _, a, b, r in flat for end in (a, b) for sign in (-1, 1)]
    reach += [c["t"][:2] for c in cams] + [np.asarray(m["where_mm"])[:2] for m in marks + ([gap] if gap else [])]
    low, high = np.min(reach, axis=0), np.max(reach, axis=0)
    step = 1.1 * float(np.max(high - low)) / n
    centre = (low + high) / 2
    x = centre[0] + (np.arange(n) - (n - 1) / 2) * step
    y = centre[1] - (np.arange(n) - (n - 1) / 2) * step
    X, Y = np.meshgrid(x, y)
    distance = _robot_dist(np.stack([X, Y, np.zeros_like(X)], axis=-1).reshape(-1, 3), flat)[0].reshape(n, n)
    picture = np.full((n, n, 3), 255, dtype=np.uint8)
    picture[distance < S] = (255, 226, 190)
    picture[np.abs(distance - S) < step] = (220, 130, 30)
    picture[distance <= 0] = (110, 110, 110)
    dot = max(3.0, n / 100) * step
    for c in cams:
        picture[np.maximum(np.abs(X - c["t"][0]), np.abs(Y - c["t"][1])) < dot] = (30, 90, 200)
    if gap:
        away = np.hypot(X - gap["where_mm"][0], Y - gap["where_mm"][1])
        picture[np.abs(away - max(gap["diameter_mm"] / 2, dot)) < 1.5 * step] = (130, 40, 160)
    for m in marks:
        picture[np.hypot(X - m["where_mm"][0], Y - m["where_mm"][1]) < dot] = (210, 30, 30)
    return picture


def depth_noise(frames, *, max_range_mm=None):
    """Measure depth noise from repeated pictures of a scene that does not move, such as a wall. Take about 100.
    動かない場面(壁など)を繰り返し撮った画像から深度の雑音を測る。100 コマほど撮る。

    frames has the shape (pictures, height, width) in mm. 0, NaN and max_range_mm or more are missing. Returns
    sd_mm per pixel (NaN where fewer than half of the pictures have a value), median_sd_mm, noise_correlation_px and
    pixels. The width is the square root of the summed correlation between a pixel and the pixels around it.
    Drift of the whole picture counts as shared noise. Pass the results to separation_check.
    frames は (枚数, 高さ, 幅) の mm。0・NaN・max_range_mm 以上は欠測。画素ごとの標準偏差、その中央値、
    雑音の連動の幅、使えた画素数を返す。幅は、ある画素と周囲の画素の相関の和の平方根。
    """
    op = "depth_noise"
    z = np.array(frames, dtype=np.float64)
    if z.ndim != 3 or len(z) < 10 or min(z.shape[1:]) < 3:
        raise ValueError("%s: frames must be (pictures, height, width) with at least 10 pictures" % op)
    limit = math.inf if max_range_mm is None else _pos(max_range_mm, "max_range_mm", op)
    z[~((z > 0) & (z < limit))] = np.nan
    measured = np.isfinite(z)
    count = measured.sum(axis=0)
    good = count >= max(2, len(z) / 2)
    if not np.any(good):
        raise ValueError("%s: no pixel was measured in half of the pictures" % op)
    values = np.where(measured, z, 0.0)
    offset = np.where(measured, values - values.sum(axis=0) / np.maximum(count, 1), 0.0)
    sd = np.where(good, np.sqrt(np.sum(offset ** 2, axis=0) / np.maximum(count - 1, 1)), np.nan)
    use = measured & (good & (sd > 0))
    unit = np.divide(offset, sd, out=np.zeros_like(offset), where=use)
    area = 1.0
    reach = min(24, min(z.shape[1:]) - 1)
    for dy in range(reach + 1):
        for dx in range(-reach, reach + 1):
            if dy == 0 and dx <= 0:
                continue
            here = (slice(None), slice(dy, None), slice(max(dx, 0), z.shape[2] + min(dx, 0)))
            there = (slice(None), slice(0, z.shape[1] - dy), slice(max(-dx, 0), z.shape[2] - max(dx, 0)))
            pairs = np.count_nonzero(use[here] & use[there])
            if pairs:
                shared = float(np.sum(unit[here] * unit[there])) / pairs
                # Chance correlation stays below this. / 偶然の相関はこれより小さい。
                if shared > max(.02, 4 / math.sqrt(pairs)):
                    area += 2 * shared
    return {"sd_mm": sd, "median_sd_mm": float(np.nanmedian(sd)), "noise_correlation_px": math.sqrt(area),
            "pixels": int(np.count_nonzero(good))}
