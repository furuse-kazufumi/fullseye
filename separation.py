"""Robot-to-object separation from pinhole depth images. / ピンホール深度画像からロボットと物体の距離を求める。

This is not a safety device and is not certified for protecting people. It is a planning and checking aid.
これは人を保護する安全装置ではなく、計画と確認のための道具。

A camera supplies fx, fy, cx, cy, width, height, R (camera-to-world rotation), t_mm (optical centre),
and depth_mm (optical-axis depth, with NaN for missing or ambiguous pixels). The caller must know that
the camera origins are free and that each pixel's depth, less its error allowance, is a lower bound
on the first hit throughout that pixel's footprint. A centre-ray sample or a blended/farther return
does not establish this. Use NaN for pixels without that evidence.
The centre ray at column c and row r is ((c - cx) / fx, (r - cy) / fy, 1) in camera coordinates.
カメラは焦点距離、主点、画素数、カメラから世界への回転 R、光学中心 t_mm、光軸深度 depth_mm を渡す。
カメラ位置は空いていること。画素の深度から誤差を引いた値は、その画素全体で最初の交差までの下限とする。
中心光線だけの測定や複数深度の混合値はこの条件を満たさない。不明画素は NaN にする。
列 c、行 r の中心光線はカメラ座標で ((c - cx) / fx, (r - cy) / fy, 1)。

The grid ends at bounds_mm, with edge cells clipped to those limits. Space beyond its faces stays
unseen, except below the declared opaque floor. Returns outside bounds_mm still count. The robot
consists of solid spheres and capsules. Only their known interior is excluded from visibility checks.
A robot dict gives spheres as (centre_mm, radius_mm) and capsules as (start_mm, end_mm, radius_mm).
A return that matches the rendered robot or floor within numerical roundoff is assigned to that model.
Unexpected returns still count. Viewing through the declared model makes the result indeterminate.
格子を bounds_mm と床面で切り、格子の外は床より下を除いて未観測とする。格子の外でも実測点は数える。
既知の球・カプセルの内部だけを除外する。描画と丸め誤差内で一致する点をモデル面に帰属させ、
他の実測点も数える。モデルを透過した計測があれば判定は不確定になる。
robot の spheres は (中心 mm, 半径 mm)、capsules は (始点 mm, 終点 mm, 半径 mm) の列。

An optional camera array, model_clear_mm, supplies stronger per-pixel evidence for an exact model.
It certifies every ray in the pixel up to that optical depth or the first robot/floor intersection
along that ray, whichever comes first. It replaces ordinary depth visibility evidence at those pixels,
and an unexpected measured return can shorten it. Rays that miss the model need evidence
all the way to the supplied depth. Use NaN without independent coverage evidence. Agreement at pixel
centres alone cannot supply this array. Space beyond the first model intersection still needs other views.
A cell on the robot boundary can be resolved by combining views of its subcells.
model_clear_mm は正確なモデルに対する任意の画素別証拠。画素内の全光線について、指定深度と
モデル面までの手前側が空いていることを示す。通常の深度による空き判定を置き換え、想定外の
測定深度で範囲を短くできる。モデルに当たらない光線も指定深度まで確認が必要。
独立した証拠が無ければ NaN とする。画素中心の一致だけでは証拠にならず、モデルの裏は別視点が必要。
ロボットの境界を含むセルは、小セルに分けて複数視点の観測を合わせられる。
"""
from __future__ import annotations

from itertools import product
import math

import numpy as np


NOT_A_SAFETY_DEVICE = ("this is not a safety device and is not certified for protecting people; use it to plan "
                       "and check, never as the protective function")
SOURCE = ("required distance after the idea of speed and separation monitoring in ISO/TS 15066:2016, with the "
          "approach speed idea of ISO 13855:2010; the formula only, no text of either")
_GEOMETRY_EPS_MM = 1e-7


def _vec(v, name, op, n=3):
    a = np.asarray(v, dtype=np.float64)
    if a.shape != (n,) or not np.all(np.isfinite(a)):
        raise ValueError("%s: %s must be %d finite numbers" % (op, name, n))
    return a


def _pos(v, name, op, zero_ok=False):
    x = float(v)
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


def _depth_array(values, name, h, w, op):
    depth = np.asarray(values, dtype=np.float64)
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
        out["D"] = _depth_array(cam.get("depth_mm"), "depth_mm", h, w, op)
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


def _robot(robot, op):
    if not isinstance(robot, dict):
        raise ValueError("%s: robot must be a dict with spheres and/or capsules" % op)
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


def _inside_model(origin, parts, floor, error=0.0):
    if floor is not None and origin[2] <= floor + error:
        return True
    return bool(parts and _robot_dist(origin[None, :], parts)[0][0] <= error)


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
    if not math.isfinite(total) or total > 4e6:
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


def _nearest_points(points, gaps, parts):
    d, who = _robot_dist(points, parts)
    best = None
    if len(d):
        # Canonical tie break so that camera reordering leaves diagnostics unchanged.
        # 同距離なら座標で選び、カメラの順番を入れ替えても結果を保つ。
        tied = np.flatnonzero(d == d.min())
        i = min(tied, key=lambda j: tuple(points[j]))
        best = {"distance_mm": float(d[i]), "lower_bound_mm": float(np.min(d - gaps)),
                "where_mm": points[i].tolist(), "robot_part": parts[who[i]][0], "from": "measured points"}
    return best


def separation_check(cameras, robot, *, bounds_mm, voxel_mm, human_speed_mm_s=1600.0, robot_speed_mm_s,
                     reaction_s, stop_time_s, stop_distance_mm=None, intrusion_mm=0.0, depth_sd_mm=0.0, k_sigma=3.0,
                     robot_pose_error_mm=0.0, calibration_error_mm=None, margin_mm=None, robot_margin_mm=None,
                     floor_z_mm=None):
    """Compare lower bounds on the nearest measured and unseen space with the required distance S.
    実測点と未観測空間までの距離下限を、必要距離 S と比較する。

    Returns a dict with status (clear, too_close, or unknown), required_mm and its terms,
    nearest_occupied, nearest_unknown, cube counts, and notes. A nearest item gives distance_mm,
    lower_bound_mm, where_mm, robot_part, and from. S is the sum of the approach, stopping, intrusion
    and uncertainty terms. A measured lower bound below S gives too_close. Otherwise unseen space
    below S gives unknown. Distances and allowances use mm. Depth, robot
    pose and calibration allowances must bound the actual errors for a clear result to hold.
    robot_margin_mm can increase the pose allowance. margin_mm can increase the depth allowance
    used for carving. Neither argument enlarges the excluded solid.
    判定、必要距離の各項、最も近い実測・未観測箇所、セル数、注記を返す。距離・余裕は mm。
    接近・停止・侵入・不確かさの項の和を S とする。距離下限が S 未満なら実測は too_close、未観測は unknown。
    clear の根拠には深度・姿勢・校正の誤差が指定範囲内であることが必要。余裕でロボット内部を広げない。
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
    vh = _pos(human_speed_mm_s, "human_speed_mm_s", op, True)
    vr = _pos(robot_speed_mm_s, "robot_speed_mm_s", op, True)
    Tr = _pos(reaction_s, "reaction_s", op, True)
    Ts = _pos(stop_time_s, "stop_time_s", op, True)
    Ss = 0.5 * vr * Ts if stop_distance_mm is None else _pos(stop_distance_mm, "stop_distance_mm", op, True)
    C = _pos(intrusion_mm, "intrusion_mm", op, True)
    sd = _pos(depth_sd_mm, "depth_sd_mm", op, True)
    depth_error = sd * _pos(k_sigma, "k_sigma", op, True)
    pose_error = _pos(robot_pose_error_mm, "robot_pose_error_mm", op, True)
    if robot_margin_mm is not None:
        pose_error = max(pose_error, _pos(robot_margin_mm, "robot_margin_mm", op, True))
    calibration = 0.0 if calibration_error_mm is None else _pos(calibration_error_mm, "calibration_error_mm", op, True)
    margin = max(depth_error, v * .25 if margin_mm is None else _pos(margin_mm, "margin_mm", op, True))
    h = .5 * math.sqrt(3) * v
    terms = {"human_v_h_(T_r+T_s)": vh * (Tr + Ts), "robot_v_r_T_r": vr * Tr, "robot_stop_S_s": Ss,
             "intrusion_C": C, "sensor_Z_d": depth_error + calibration + h, "robot_pose_Z_r": pose_error}
    S = sum(terms.values())
    error = depth_error + pose_error + calibration
    if not math.isfinite(S + error):
        raise ValueError("%s: required distance and combined errors must be finite" % op)
    notes = [NOT_A_SAFETY_DEVICE]
    if calibration_error_mm is None:
        notes.append("no calibration error was given. Clear requires exact camera calibration.")

    low, high = bounds[0].copy(), bounds[1]
    if floor is not None:
        low[2] = max(low[2], floor)
    points, half, shape = _grid(low, high, v, op)
    distance, who = _robot_dist(points, parts)
    radius = np.linalg.norm(half, axis=1)
    lower = distance - radius - error
    inside = _inside_cells(points, half, distance, radius, parts, pose_error)
    free = np.zeros(len(points), dtype=bool)
    observed = np.zeros(len(points), dtype=bool)
    occupied = np.zeros(len(points), dtype=bool)
    vertices, gaps = [], []
    skipped = 0
    contradictions = []
    certified = False
    usable = False
    exact = sd == 0.0 and error == 0.0
    refine = exact and any("model_clear" in cam for cam in cams)
    views = []

    for cam in cams:
        if _inside_model(cam["t"], parts, floor, pose_error + calibration):
            skipped += 1
            continue
        D = cam["D"]
        rays = _pixel_rays(cam)
        expected = _render_depth(cam, rays, parts, (), floor)
        valid = np.isfinite(D)
        match = valid & np.isclose(D, expected, rtol=1e-12, atol=_GEOMETRY_EPS_MM)
        passes_model = valid & (D > expected) & ~match
        world_rays = rays @ cam["R"].T
        keep = valid & ~match
        pts = cam["t"] + D[keep, None] * world_rays[keep]
        if not np.all(np.isfinite(pts)):
            raise ValueError("%s: depth_mm back-projection must be finite" % op)
        above = np.ones(len(pts), dtype=bool) if floor is None else pts[:, 2] > floor
        vertices.append(pts[above])
        gaps.append(D[keep][above] * math.hypot(0.5 / cam["fx"], 0.5 / cam["fy"])
                    + depth_error * np.linalg.norm(rays[keep][above], axis=1) + pose_error + calibration)
        if len(points):
            in_grid = above & np.all((pts >= low) & (pts <= high), axis=1)
            ijk = np.minimum(np.floor((pts[in_grid] - low) / v).astype(int), np.array(shape) - 1)
            occupied[np.ravel_multi_index(ijk.T, shape)] = True

        if np.any(passes_model):
            # A contradiction may indicate an incorrect pose or floor. / 姿勢や床面の誤りを示す矛盾。
            r, c = np.argwhere(passes_model)[0]
            contradictions.append((cam["t"] + world_rays[r, c] * expected[r, c]).tolist())
            continue

        depth = np.where(valid, D, 0.0)
        model_clear = cam.get("model_clear")
        model_evidence = None
        if model_clear is not None and exact:
            # Independent per-pixel evidence stops at the actual first model surface on each ray.
            # 独立した画素別証拠は、各光線が最初に当たるモデル面で止まる。
            use = np.isfinite(model_clear)
            if np.any(use):
                stop = np.where(valid & ~match, D, np.inf)
                model_evidence = np.where(use, np.minimum(model_clear, stop), depth)
                depth = np.where(use, 0.0, depth)
        usable |= bool(np.any(valid) or (model_evidence is not None and np.any(model_evidence > 0)))
        ids, seen, supported = _covered_cells(cam, points, half, ~inside & ~free, depth, model_evidence,
                                              parts, calibration, margin)
        observed |= seen
        certified |= supported
        free[ids] = True
        if refine:
            views.append((cam, depth, model_evidence))

    if refine and any(model is not None for _, _, model in views):
        near_boundary = np.flatnonzero(~inside & ~occupied & ~free & (distance <= radius) & (lower < S))
        # Bound the temporary arrays used for subcells. / 小セル用の一時配列をまとめて処理する量を制限する。
        for start in range(0, len(near_boundary), 8192):
            rows = near_boundary[start:start + 8192]
            resolved, supported = _covered_subcells(points[rows], half[rows], views, parts, margin)
            free[rows[resolved]] = True
            certified |= supported

    free &= ~occupied & ~inside
    occupied &= ~inside
    unknown = ~inside & ~occupied & ~free
    exterior, bounds_notes = _outside_bounds(bounds, floor, parts, S, error)
    unseen = list(exterior)
    if np.any(unknown):
        j = int(np.argmin(np.where(unknown, lower, np.inf)))
        unseen.append({"distance_mm": float(distance[j]), "lower_bound_mm": float(lower[j]),
                       "where_mm": points[j].tolist(), "robot_part": parts[who[j]][0], "from": "cube centres"})
    if contradictions:
        where = min(contradictions)
        d, part = _robot_dist(np.asarray([where]), parts)
        unseen.append({"distance_mm": float(d[0]), "lower_bound_mm": 0.0, "where_mm": where,
                       "robot_part": parts[part[0]][0], "from": "inconsistent model"})
        notes.append("depth returns pass behind the declared robot or floor. Check their poses and camera calibration.")
    if skipped:
        notes.append("%d camera(s) inside the robot or at or below the floor supplied no visibility evidence" % skipped)
    if certified:
        notes.append("visibility uses the supplied model_clear_mm evidence and assumes exact geometry and calibration")
    elif not exact and any("model_clear" in cam for cam in cams):
        notes.append("model_clear_mm requires zero depth, pose and calibration uncertainty")

    nearest_unknown = min(unseen, key=lambda x: x["lower_bound_mm"])
    nearest_occupied = _nearest_points(np.vstack(vertices), np.concatenate(gaps), parts) if vertices else None
    status = "clear"
    if nearest_occupied is not None and nearest_occupied["lower_bound_mm"] < S:
        status = "too_close"
    elif nearest_unknown["lower_bound_mm"] < S:
        status = "unknown"
        notes.append("unseen space lies within the required distance at %s (%s)"
                     % (["%.0f" % x for x in nearest_unknown["where_mm"]], nearest_unknown["from"]))
    elif not usable:
        status = "unknown"
    if not usable:
        notes.append("camera evidence is unavailable for visibility checks")
    notes.extend(bounds_notes)
    if Ss and stop_distance_mm is None:
        notes.append("the robot's stopping distance was taken as v_r T_s / 2 (even braking); give stop_distance_mm "
                     "from the robot's data")
    return {"status": status, "required_mm": float(S), "required_terms_mm": terms,
            "formula": "S = v_h (T_r + T_s) + v_r T_r + S_s + C + Z_d + Z_r", "source": SOURCE,
            "nearest_occupied": nearest_occupied, "nearest_unknown": nearest_unknown,
            "cubes": {"free": int(free.sum()), "occupied": int(occupied.sum()), "unknown": int(unknown.sum()),
                      "robot": int(inside.sum()), "size_mm": v, "never_seen": int((~observed & ~inside).sum())},
            "notes": notes}
