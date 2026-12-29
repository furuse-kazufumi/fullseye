"""How far a robot is from anything that could be a person, from depth cameras, without calling hidden space free.

This is not a safety device and is not certified for protecting people; it is a planning and checking aid. The
result says ``unknown`` whenever space that no camera saw into lies within the required distance.

``separation_check(cameras, robot, *, bounds_mm, voxel_mm, ...)``: each camera is a pinhole with a depth image (mm
along its optical axis, NaN where it measured nothing). The working space ``bounds_mm`` is cut into cubes of
``voxel_mm``. A cube is *free* when some camera saw past it: every pixel whose ray (through the pixel's centre)
passes through the cube's corner sphere measured farther than the cube (by more than ``margin_mm``), or saw the
floor (``floor_z_mm``). It is *occupied* when a camera measured a surface inside it (at the pixel of its centre),
and *unknown* otherwise: outside every camera's view, behind a surface, behind the robot, or where a camera measured
nothing. Occupied wins over free. Cubes inside the robot (spheres and capsules, grown by ``robot_margin_mm``, by
default half the cube's diagonal plus ``margin_mm`` plus one cube or two pixels at the robot's distance, whichever
is more: the robot's own surface fills the cubes that close, and a camera whose view runs on into the robot cannot
show the next shell empty) are left out, and the result says that nothing nearer than that can be told from the
robot. The same shell around any other object stays unknown, so an object reads as near as its shell: the answer
turns clear only about a shell beyond the required distance.

From the robot's surface the result gives the nearest measured surface point (apart from points on the robot
itself) and the nearest unknown cube: the distance, a lower bound (for a point minus half a pixel's diagonal at its
depth, for a cube minus half its diagonal; for both minus ``k_sigma`` times the depth noise, the robot pose error
and the calibration error), the place and the robot part. The required distance follows the idea of speed and
separation monitoring (ISO/TS 15066, with the approach speed of ISO 13855):
``S = v_h (T_r + T_s) + v_r T_r + S_s + C + Z_d + Z_r``. ``status`` is ``clear`` only when both lower bounds
reach S, ``too_close`` when a measured point is nearer, and ``unknown`` when only unseen space is nearer.

``depth_image(camera, spheres=, capsules=, boxes=, floor_z_mm=)`` draws the depth image such a camera sees of
simple shapes (for planning where to put cameras and for tests).

Camera: ``{"fx", "fy", "cx", "cy", "width", "height", "R", "t_mm", "depth_mm"}`` with ``R`` turning camera axes
into world axes (camera x = image columns, y = image rows, z = viewing direction) and ``t_mm`` the camera centre in
the world. Pixel (r, c) has its centre at the integer point and looks along ``((c - cx) / fx, (r - cy) / fy, 1)``.
Robot: ``{"spheres": [(centre_mm, radius_mm), ...], "capsules": [(a_mm, b_mm, radius_mm), ...]}``.
"""
from __future__ import annotations

import math

import numpy as np

NOT_A_SAFETY_DEVICE = ("this is not a safety device and is not certified for protecting people; use it to plan "
                       "and check, never as the protective function")
SOURCE = ("required distance after the idea of speed and separation monitoring in ISO/TS 15066:2016, with the "
          "approach speed idea of ISO 13855:2010; the formula only, no text of either")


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


def _camera(cam, op, need_depth=True):
    if not isinstance(cam, dict):
        raise ValueError("%s: a camera must be a dict" % op)
    fx = _pos(cam.get("fx", float("nan")), "fx", op)
    fy = _pos(cam.get("fy", float("nan")), "fy", op)
    cx = float(cam.get("cx", float("nan")))
    cy = float(cam.get("cy", float("nan")))
    W = int(cam.get("width", 0))
    H = int(cam.get("height", 0))
    if not (math.isfinite(cx) and math.isfinite(cy)) or W < 2 or H < 2:
        raise ValueError("%s: a camera needs cx, cy, width and height" % op)
    R = np.asarray(cam.get("R", np.eye(3)), dtype=np.float64)
    if R.shape != (3, 3) or not np.allclose(R.T @ R, np.eye(3), atol=1e-6) or np.linalg.det(R) < 0:
        raise ValueError("%s: R must be a rotation (3 x 3, orthonormal, det +1)" % op)
    t = _vec(cam.get("t_mm"), "t_mm", op)
    out = {"fx": fx, "fy": fy, "cx": cx, "cy": cy, "W": W, "H": H, "R": R, "t": t}
    if need_depth:
        D = np.asarray(cam.get("depth_mm"), dtype=np.float64)
        if D.shape != (H, W):
            raise ValueError("%s: depth_mm must be (height, width) = (%d, %d), got %s" % (op, H, W, D.shape))
        if np.any(D[np.isfinite(D)] <= 0):
            raise ValueError("%s: depths must be above 0 (NaN where nothing was measured)" % op)
        out["D"] = D
    return out


def _robot(robot, op):
    if not isinstance(robot, dict):
        raise ValueError("%s: robot must be a dict with spheres and/or capsules" % op)
    parts = []
    for k, s in enumerate(robot.get("spheres", []) or []):
        c, r = s
        cv = _vec(c, "sphere centre", op)
        parts.append(("sphere %d" % k, cv, cv, _pos(r, "radius", op)))
    for k, s in enumerate(robot.get("capsules", []) or []):
        a, b, r = s
        parts.append(("capsule %d" % k, _vec(a, "capsule end", op), _vec(b, "capsule end", op), _pos(r, "radius", op)))
    if not parts:
        raise ValueError("%s: the robot needs at least one sphere or capsule" % op)
    return parts


def _seg_dist(P, a, b):
    """Distance of points P (N, 3) from the segment a-b."""
    ab = b - a
    L2 = float(ab @ ab)
    if L2 == 0:
        return np.linalg.norm(P - a, axis=1)
    t = np.clip(((P - a) @ ab) / L2, 0.0, 1.0)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1)


def _robot_dist(P, parts):
    """Distance of points from the robot's surface (negative inside) and the nearest part's index."""
    best = np.full(len(P), np.inf)
    who = np.zeros(len(P), dtype=int)
    for k, (_, a, b, r) in enumerate(parts):
        d = _seg_dist(P, a, b) - r
        m = d < best
        best[m] = d[m]
        who[m] = k
    return best, who


def _min_filter(D, R):
    """Least value over the pixels whose centres lie within R pixels of each pixel (a disc; a square above 8.5);
    NaN (nothing measured) and pixels outside the image count as 0 (nearest)."""
    A = np.where(np.isnan(D), 0.0, D)
    H, W = A.shape
    k = int(math.ceil(R))
    if k <= 0:
        return A
    P = np.pad(A, k, mode="constant", constant_values=0.0)
    out = np.full((H, W), np.inf)
    if R > 8.5:                                       # square, separable (covers the disc)
        tmp = np.full((H + 2 * k, W), np.inf)
        for j in range(2 * k + 1):
            tmp = np.minimum(tmp, P[:, j:j + W])
        for i in range(2 * k + 1):
            out = np.minimum(out, tmp[i:i + H, :])
        return out
    for di in range(-k, k + 1):
        for dj in range(-k, k + 1):
            if di * di + dj * dj <= R * R:
                out = np.minimum(out, P[k + di:k + di + H, k + dj:k + dj + W])
    return out


def separation_check(cameras, robot, *, bounds_mm, voxel_mm, human_speed_mm_s=1600.0, robot_speed_mm_s,
                     reaction_s, stop_time_s, stop_distance_mm=None, intrusion_mm=0.0, depth_sd_mm=0.0, k_sigma=3.0,
                     robot_pose_error_mm=0.0, calibration_error_mm=None, margin_mm=None, robot_margin_mm=None,
                     floor_z_mm=None):
    """How far the robot is from occupied and from unseen space (see the module) -> dict with ``status``,
    ``required_mm`` and its terms, ``nearest_occupied`` (from the measured points) and ``nearest_unknown`` (from the
    cubes; each ``distance_mm``,
    ``lower_bound_mm``, ``where_mm``, ``robot_part``, or None), counts of free / occupied / unknown cubes and
    ``notes`` (the first: not a safety device)."""
    op = "separation_check"
    if isinstance(cameras, dict):
        cameras = [cameras]
    cams = [_camera(c, op) for c in cameras]
    if not cams:
        raise ValueError("%s: at least one camera is needed" % op)
    parts = _robot(robot, op)
    B = np.asarray(bounds_mm, dtype=np.float64)
    if B.shape != (2, 3) or not np.all(np.isfinite(B)) or np.any(B[1] <= B[0]):
        raise ValueError("%s: bounds_mm must be [[xmin, ymin, zmin], [xmax, ymax, zmax]] with max > min" % op)
    v = _pos(voxel_mm, "voxel_mm", op)
    n = np.ceil((B[1] - B[0]) / v).astype(int)
    if np.prod(n) > 4e6:
        raise ValueError("%s: %d cubes are too many (at most 4 million): use larger cubes or a smaller space"
                         % (op, int(np.prod(n))))
    vh = _pos(human_speed_mm_s, "human_speed_mm_s", op, True)
    vr = _pos(robot_speed_mm_s, "robot_speed_mm_s", op, True)
    Tr = _pos(reaction_s, "reaction_s", op, True)
    Ts = _pos(stop_time_s, "stop_time_s", op, True)
    Ss = 0.5 * vr * Ts if stop_distance_mm is None else _pos(stop_distance_mm, "stop_distance_mm", op, True)
    C = _pos(intrusion_mm, "intrusion_mm", op, True)
    sd = _pos(depth_sd_mm, "depth_sd_mm", op, True)
    ks = _pos(k_sigma, "k_sigma", op, True)
    pe = _pos(robot_pose_error_mm, "robot_pose_error_mm", op, True)
    ce = None if calibration_error_mm is None else _pos(calibration_error_mm, "calibration_error_mm", op, True)
    m = (max(ks * sd, 0.25 * v) if margin_mm is None else _pos(margin_mm, "margin_mm", op, True))
    h = 0.5 * math.sqrt(3.0) * v                    # half the cube's diagonal
    # a cube whose centre is within h + m of the robot's surface can be "occupied" by the robot's own surface, and
    # a camera whose view runs on into the robot cannot show the next shell empty (one cube, or two of its pixels
    # at the robot's distance, whichever is more): all of it is taken as the robot
    cen = np.mean([0.5 * (a + b) for _, a, b, _ in parts], axis=0)
    px = max(float(np.linalg.norm(cen - c["t"])) / min(c["fx"], c["fy"]) for c in cams)
    rm = (h + m + max(v, 2.0 * px) if robot_margin_mm is None else
          _pos(robot_margin_mm, "robot_margin_mm", op, True))
    point_margin = ks * sd + pe + (ce if ce is not None else 0.0) + 1.0     # a measured point on the robot itself
    Zd = ks * sd + (ce if ce is not None else 0.0) + h
    Zr = pe
    S = vh * (Tr + Ts) + vr * Tr + Ss + C + Zd + Zr

    ax = [B[0, k] + (np.arange(n[k]) + 0.5) * v for k in range(3)]
    X, Y, Z = np.meshgrid(ax[0], ax[1], ax[2], indexing="ij")
    P = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
    dist, who = _robot_dist(P, parts)
    inside_robot = dist < rm
    free = np.zeros(len(P), bool)
    occ = np.zeros(len(P), bool)
    seen_any = np.zeros(len(P), bool)
    for cam in cams:
        Q = (P - cam["t"]) @ cam["R"]              # world -> camera
        z = Q[:, 2]
        front = z > 1e-9
        zz = np.where(front, z, 1.0)
        c = cam["fx"] * Q[:, 0] / zz + cam["cx"]
        r = cam["fy"] * Q[:, 1] / zz + cam["cy"]
        rad = np.where(front, max(cam["fx"], cam["fy"]) * h / zz, np.inf)      # the corner sphere in pixels
        ci = np.rint(c).astype(np.int64)
        ri = np.rint(r).astype(np.int64)
        # every pixel whose ray (through its centre) passes through the sphere: centres within rad of the projected
        # centre, which is up to half a pixel's diagonal from the pixel it was rounded to
        Rq = np.where(front, np.ceil((rad + math.sqrt(0.5)) * 2) / 2, np.inf)
        k_need = np.ceil(Rq)
        inimg = front & (ci - k_need >= 0) & (ci + k_need <= cam["W"] - 1) & (ri - k_need >= 0) & \
            (ri + k_need <= cam["H"] - 1)
        seen_any |= front & (ci >= 0) & (ci <= cam["W"] - 1) & (ri >= 0) & (ri <= cam["H"] - 1)
        D = cam["D"]
        Dc = D                                     # depths for the free test
        if floor_z_mm is not None:
            # a pixel that saw the floor passed over everything above the floor on its way: it never blocks
            rr_, cc_ = np.mgrid[0:cam["H"], 0:cam["W"]]
            wz = cam["t"][2] + D * (cam["R"][2, 0] * (cc_ - cam["cx"]) / cam["fx"] +
                                    cam["R"][2, 1] * (rr_ - cam["cy"]) / cam["fy"] + cam["R"][2, 2])
            Dc = np.where(np.isfinite(D) & (wz <= float(floor_z_mm) + m), np.inf, D)
        # occupied: the centre pixel measured a surface inside the cube's depth range
        okc = front & (ci >= 0) & (ci <= cam["W"] - 1) & (ri >= 0) & (ri <= cam["H"] - 1)
        dc = np.full(len(P), np.nan)
        dc[okc] = D[ri[okc], ci[okc]]
        occ |= okc & np.isfinite(dc) & (np.abs(dc - z) <= h + m)
        # free: every pixel within the corner sphere measured farther than the cube
        Rc = np.where(Rq > 8.5, np.minimum(np.ceil(Rq), 64), Rq)
        inimg &= Rq <= 64
        levels = sorted(set(float(x) for x in np.unique(Rc[inimg]))) if np.any(inimg) else []
        for R_ in levels:
            sel = inimg & (Rc == R_)
            Mk = _min_filter(Dc, R_)
            free[sel] |= Mk[ri[sel], ci[sel]] > z[sel] + h + m
    free &= ~occ
    unknown = ~free & ~occ
    if floor_z_mm is not None:                        # below the floor nothing can stand
        below = P[:, 2] + 0.5 * v < float(floor_z_mm)
        unknown &= ~below
        occ &= ~below
    occ &= ~inside_robot
    unknown &= ~inside_robot

    # occupied, measured: every pixel's surface point, apart from the robot's own surface
    pts, gap = [], []
    for cam in cams:
        D = cam["D"]
        rr, cc = np.nonzero(np.isfinite(D))
        d = D[rr, cc]
        Qc = np.stack([(cc - cam["cx"]) / cam["fx"] * d, (rr - cam["cy"]) / cam["fy"] * d, d], 1)
        pts.append(Qc @ cam["R"].T + cam["t"])
        gap.append(d / min(cam["fx"], cam["fy"]) * math.sqrt(0.5))      # half a pixel's diagonal at that depth
    pts = np.vstack(pts) if pts else np.zeros((0, 3))
    gap = np.concatenate(gap) if gap else np.zeros(0)
    if floor_z_mm is not None and len(pts):
        keep = pts[:, 2] > float(floor_z_mm) + max(ks * sd, 0.5)
        pts, gap = pts[keep], gap[keep]
    inb = np.all((pts >= B[0]) & (pts <= B[1]), axis=1) if len(pts) else np.zeros(0, bool)
    pts, gap = pts[inb], gap[inb]
    pd, pw = _robot_dist(pts, parts) if len(pts) else (np.zeros(0), np.zeros(0, int))
    own = pd < point_margin
    no = None
    if np.any(~own):
        idx = np.nonzero(~own)[0]
        j = idx[int(np.argmin(pd[idx] - gap[idx]))]
        jd = idx[int(np.argmin(pd[idx]))]
        no = {"distance_mm": float(pd[jd]),
              "lower_bound_mm": float(pd[j] - gap[j]) - ks * sd - pe - (ce if ce is not None else 0.0),
              "where_mm": [float(x) for x in pts[jd]], "robot_part": parts[int(pw[jd])][0],
              "from": "measured points"}

    def nearest(mask):
        if not np.any(mask):
            return None
        idx = np.nonzero(mask)[0]
        j = idx[int(np.argmin(dist[idx]))]
        d = float(dist[j])
        lb = d - h - ks * sd - pe - (ce if ce is not None else 0.0)
        return {"distance_mm": d, "lower_bound_mm": lb, "where_mm": [float(x) for x in P[j]],
                "robot_part": parts[int(who[j])][0], "from": "cube centres"}
    nu = nearest(unknown)
    status = "clear"
    if no is not None and no["lower_bound_mm"] < S:
        status = "too_close"
    elif nu is not None and nu["lower_bound_mm"] < S:
        status = "unknown"
    notes = [NOT_A_SAFETY_DEVICE,
             "space no camera saw into is never counted as free: hidden, outside the views, behind the robot, or "
             "where a camera measured nothing",
             "cubes within %.0f mm of the robot's surface are taken as the robot itself: anything nearer than that "
             "cannot be told from the robot" % rm]
    if ce is None:
        notes.append("no calibration error was given: the lower bounds leave it out, so they hold only if the "
                     "cameras' poses are exact")
    if sd == 0:
        notes.append("depth noise 0 was assumed")
    if status == "unknown":
        notes.append("unseen space lies within the required distance at %s (from %s): a person could stand there"
                     % (["%.0f" % x for x in nu["where_mm"]], nu["robot_part"]))
    if Ss and stop_distance_mm is None:
        notes.append("the robot's stopping distance was taken as v_r T_s / 2 (even braking); give stop_distance_mm "
                     "from the robot's data")
    return {"status": status, "required_mm": float(S),
            "required_terms_mm": {"human_v_h_(T_r+T_s)": vh * (Tr + Ts), "robot_v_r_T_r": vr * Tr,
                                  "robot_stop_S_s": Ss, "intrusion_C": C, "sensor_Z_d": Zd, "robot_pose_Z_r": Zr},
            "formula": "S = v_h (T_r + T_s) + v_r T_r + S_s + C + Z_d + Z_r", "source": SOURCE,
            "nearest_occupied": no, "nearest_unknown": nu,
            "cubes": {"free": int(free.sum()), "occupied": int(occ.sum()), "unknown": int(unknown.sum()),
                      "robot": int(inside_robot.sum()), "size_mm": v,
                      "never_seen": int((~seen_any & ~inside_robot).sum())},
            "notes": notes}


def depth_image(camera, *, spheres=(), capsules=(), boxes=(), floor_z_mm=None):
    """Depth (mm along the optical axis, NaN where the ray meets nothing) that *camera* sees of spheres
    ``(centre_mm, radius_mm)``, capsules ``(a_mm, b_mm, radius_mm)``, axis-aligned boxes ``(min_mm, max_mm)`` and a
    floor at ``floor_z_mm``."""
    op = "depth_image"
    cam = _camera(camera, op, need_depth=False)
    H, W = cam["H"], cam["W"]
    rr, cc = np.mgrid[0:H, 0:W].astype(np.float64)
    dcam = np.stack([(cc - cam["cx"]) / cam["fx"], (rr - cam["cy"]) / cam["fy"], np.ones((H, W))], -1)
    dw = dcam @ cam["R"].T                              # direction in the world, per unit camera z
    o = cam["t"]
    best = np.full((H, W), np.inf)                      # camera z of the nearest hit (= ray parameter)

    def take(t):
        nonlocal best
        best = np.where((t > 1e-9) & (t < best), t, best)

    def sphere_t(c, r):
        oc = o - c
        a = np.sum(dw * dw, -1)
        b = 2 * np.sum(dw * oc, -1)
        cc_ = float(oc @ oc) - r * r
        disc = b * b - 4 * a * cc_
        with np.errstate(invalid="ignore"):
            s = np.sqrt(disc)
            t1 = (-b - s) / (2 * a)
            t2 = (-b + s) / (2 * a)
        t = np.where(t1 > 1e-9, t1, t2)
        return np.where(disc >= 0, t, np.inf)

    for c, r in spheres:
        take(sphere_t(_vec(c, "sphere centre", op), _pos(r, "radius", op)))
    for a, b, r in capsules:
        a = _vec(a, "capsule end", op)
        b = _vec(b, "capsule end", op)
        r = _pos(r, "radius", op)
        take(sphere_t(a, r))
        take(sphere_t(b, r))
        # the cylinder between the ends
        ax = b - a
        L = float(np.linalg.norm(ax))
        if L > 0:
            u = ax / L
            oa = o - a
            dp = dw - (dw @ u)[..., None] * u
            op_ = oa - (oa @ u) * u
            A = np.sum(dp * dp, -1)
            Bq = 2 * np.sum(dp * op_, -1)
            Cq = float(op_ @ op_) - r * r
            disc = Bq * Bq - 4 * A * Cq
            with np.errstate(invalid="ignore", divide="ignore"):
                t = (-Bq - np.sqrt(disc)) / (2 * A)
            s = (oa @ u) + t * (dw @ u)
            ok = (disc >= 0) & (A > 0) & (s >= 0) & (s <= L)
            take(np.where(ok, t, np.inf))
    for lo, hi in boxes:
        lo = _vec(lo, "box min", op)
        hi = _vec(hi, "box max", op)
        with np.errstate(divide="ignore", invalid="ignore"):
            t1 = (lo - o) / dw
            t2 = (hi - o) / dw
        tn = np.nanmax(np.minimum(t1, t2), -1)
        tf = np.nanmin(np.maximum(t1, t2), -1)
        take(np.where((tf >= tn) & (tf > 0), np.where(tn > 0, tn, np.inf), np.inf))
    if floor_z_mm is not None:
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (float(floor_z_mm) - o[2]) / dw[..., 2]
        take(np.where(np.isfinite(t), t, np.inf))
    return np.where(np.isfinite(best), best, np.nan)
