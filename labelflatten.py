"""Flatten a label or a marking on a cylinder (a can, a bottle, a shaft, a pipe) from one ordinary photo.

``cylinder_from_edges(edge_lines, K, radius_mm)``: with the camera's matrix ``K`` and the cylinder's radius, the two
outline edges of the cylinder in the photo (each a line through two image points) fix where the cylinder is: each
edge and the camera centre make a plane tangent to the cylinder, the axis runs parallel to both, at the radius from
each. Returns the axis (a point and a direction, camera frame, mm).

``cylinder_flatten(image, K, axis_point_mm, axis_dir_mm, radius_mm, *, mm_per_px, ...)``: the surface opened flat:
column = arc length around the axis (0 facing the camera), row = length along the axis, both ``mm_per_px``. Per flat
pixel: ``obliquity_deg`` (the angle between the surface normal and the line of sight), ``image_px_per_flat_px``
(how many photo pixels one flat pixel spans: below 1 the flat picture is interpolated, finer than what was seen),
and ``flags``: 0 good, 1 oblique (above ``max_obliquity_deg``), 2 stretched (``image_px_per_flat_px`` below
``min_sampling``), 3 not seen (the far side, or outside the photo). Lens distortion is taken out with ``dist``
(k1, k2, p1, p2) when given.

``cylinder_flatten_uncalibrated(image, edge_lines, *, radius_mm=None, mm_per_px=None)``: with no calibration, the
photo is taken as an orthographic view of a cylinder whose axis lies in the image plane: across the axis
``x = R sin(phi)``. Lengths along the axis are photo pixels times the scale from the diameter (radius given) or are
in units of the radius. Perspective breaks it (near edges and when the cylinder is close); the result says so.

``cylinder_label_render(label, label_mm_per_px, K, axis_point_mm, axis_dir_mm, radius_mm, shape)``: the photo of a
flat label wrapped round a cylinder (for tests).

The tables (lengths on the flat picture, how far round fine bars still read, and cases outside this model: a wrong
radius, edges off by a pixel, lens distortion not given, a slight cone, no calibration) are in the notes.
"""
from __future__ import annotations

import math

import numpy as np


def _vec3(v, name, op):
    a = np.asarray(v, dtype=np.float64)
    if a.shape != (3,) or not np.all(np.isfinite(a)):
        raise ValueError("%s: %s must be 3 finite numbers (got %r)" % (op, name, v))
    return a


def _K(K, op):
    k = np.asarray(K, dtype=np.float64)
    if k.shape != (3, 3) or not np.all(np.isfinite(k)) or k[0, 0] <= 0 or k[1, 1] <= 0 or abs(k[2, 2] - 1) > 1e-9:
        raise ValueError("%s: K must be a 3x3 camera matrix [[fx, s, cx], [0, fy, cy], [0, 0, 1]] (got %r)" % (op, K))
    return k


def _pos(v, name, op):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number (got %r)" % (op, name, v)) from None
    if not math.isfinite(f) or f <= 0:
        raise ValueError("%s: %s must be above 0 (got %r)" % (op, name, v))
    return f


def _frame(A, d):
    """Unit axis d and the two directions across it: e1 points from the axis towards the camera, e2 = d x e1."""
    d = d / np.linalg.norm(d)
    toc = -A - np.dot(-A, d) * d
    n = np.linalg.norm(toc)
    if n < 1e-9:
        raise ValueError("the camera sits on the cylinder's axis")
    e1 = toc / n
    e2 = np.cross(d, e1)
    return d, e1, e2


def _project(K, P, dist=None):
    x, y = P[..., 0] / P[..., 2], P[..., 1] / P[..., 2]
    if dist is not None:
        k1, k2, p1, p2 = dist
        r2 = x * x + y * y
        rad = 1 + k1 * r2 + k2 * r2 * r2
        x, y = x * rad + 2 * p1 * x * y + p2 * (r2 + 2 * x * x), y * rad + p1 * (r2 + 2 * y * y) + 2 * p2 * x * y
    u = K[0, 0] * x + K[0, 1] * y + K[0, 2]
    v = K[1, 1] * y + K[1, 2]
    return u, v


def _sample(img, r, c):
    H, W = img.shape[:2]
    inside = (r >= 0) & (r <= H - 1) & (c >= 0) & (c <= W - 1)
    rr, cc = np.clip(r, 0, H - 1), np.clip(c, 0, W - 1)
    r0 = np.minimum(np.floor(rr).astype(np.int64), H - 2)
    c0 = np.minimum(np.floor(cc).astype(np.int64), W - 2)
    fr, fc = rr - r0, cc - c0
    if img.ndim == 3:
        fr, fc = fr[..., None], fc[..., None]
    v = (img[r0, c0] * (1 - fr) * (1 - fc) + img[r0 + 1, c0] * fr * (1 - fc) + img[r0, c0 + 1] * (1 - fr) * fc
         + img[r0 + 1, c0 + 1] * fr * fc)
    return v, inside


def _image(a, op):
    x = np.asarray(a, dtype=np.float64)
    if x.ndim not in (2, 3) or x.shape[0] < 4 or x.shape[1] < 4 or not np.all(np.isfinite(x)):
        raise ValueError("%s: image must be a finite (H, W) or (H, W, C) array (got shape %s)" % (op, x.shape))
    return x


def _line(L, op):
    """An edge: (row0, col0, row1, col1), or (n, 2) points (row, col) along it -> (n, 2) points."""
    a = np.asarray(L, dtype=np.float64)
    if a.shape == (4,):
        a = a.reshape(2, 2)
    if a.ndim != 2 or a.shape[1] != 2 or len(a) < 2 or not np.all(np.isfinite(a)) or \
            np.max(np.hypot(a[:, 0] - a[0, 0], a[:, 1] - a[0, 1])) < 1e-6:
        raise ValueError("%s: an edge is (row0, col0, row1, col1) or (n, 2) points (row, col) along it, at least two "
                         "different points (got shape %s)" % (op, np.shape(L)))
    return a


def _fit_dir(pts):
    """Least-squares line through (n, 2) points -> (centre, unit direction)."""
    c = pts.mean(0)
    _, _, vt = np.linalg.svd(pts - c)
    return c, vt[0]


def cylinder_from_edges(edge_lines, K, radius_mm, *, dist=None):
    """The cylinder's axis from its two outline edges in the photo -> dict (``axis_point_mm``: the axis point
    nearest the camera, ``axis_dir_mm``: unit direction, ``distance_mm``, ``half_angle_deg``: half the angle the
    cylinder fills, ``notes``). Each edge is ``(row0, col0, row1, col1)``. Refused when the edges cross inside the
    photo's span or are the same line. ``dist`` (k1, k2, p1, p2): the lens distortion, taken out of the edges' end
    points (an edge bent by the lens is not straight: give points near its middle or a photo already undistorted)."""
    op = "cylinder_from_edges"
    k = _K(K, op)
    if dist is not None:
        dist = np.asarray(dist, dtype=np.float64)
        if dist.shape != (4,) or not np.all(np.isfinite(dist)):
            raise ValueError("%s: dist must be (k1, k2, p1, p2)" % op)
    R = _pos(radius_mm, "radius_mm", op)
    if len(edge_lines) != 2:
        raise ValueError("%s: give the two outline edges" % op)
    Ki = np.linalg.inv(k)
    normals = []
    for L in edge_lines:
        a = _line(L, op)
        q = np.array([_undistort(Ki @ np.array([c_, r_, 1.0]), dist) for r_, c_ in a])
        # the plane through the camera centre that best holds the rays: smallest singular vector
        _, _, vt = np.linalg.svd(q / np.linalg.norm(q, axis=1, keepdims=True))
        normals.append(vt[-1])
    n1, n2 = normals
    d = np.cross(n1, n2)
    if np.linalg.norm(d) < 1e-6:
        raise ValueError("%s: the two edges back-project to the same plane" % op)
    d = d / np.linalg.norm(d)
    if d[1] < 0:
        d = -d
    best = None
    for s1 in (1.0, -1.0):
        for s2 in (1.0, -1.0):
            M = np.vstack([n1, n2, d])
            X = np.linalg.solve(M, np.array([s1 * R, s2 * R, 0.0]))
            if X[2] <= 0:
                continue
            # the axis lies between the two tangent planes: the planes' sides as seen from the axis differ from
            # the side the other edge's points are on
            if np.sign(np.dot(n1, X)) == np.sign(np.dot(n1, _mid(edge_lines[1], Ki, op))) and \
                    np.sign(np.dot(n2, X)) == np.sign(np.dot(n2, _mid(edge_lines[0], Ki, op))):
                if best is None or X[2] < best[2]:
                    best = X
    if best is None:
        raise ValueError("%s: no cylinder in front of the camera fits these edges and radius" % op)
    dist = float(np.linalg.norm(best))
    half = math.degrees(math.asin(min(R / dist, 1.0)))
    notes = []
    if abs(np.dot(d, best / dist)) > 0.5:
        notes.append("the axis points %.0f degrees from the line of sight: the edges fix it poorly"
                     % math.degrees(math.acos(min(abs(np.dot(d, best / dist)), 1.0))))
    return {"axis_point_mm": best, "axis_dir_mm": d, "distance_mm": dist, "half_angle_deg": half, "notes": notes}


def _undistort(p, dist):
    if dist is None:
        return p
    xd, yd = p[0] / p[2], p[1] / p[2]
    x, y = xd, yd
    for _ in range(30):
        r2 = x * x + y * y
        rad = 1 + dist[0] * r2 + dist[1] * r2 * r2
        dx = 2 * dist[2] * x * y + dist[3] * (r2 + 2 * x * x)
        dy = dist[2] * (r2 + 2 * y * y) + 2 * dist[3] * x * y
        x, y = (xd - dx) / rad, (yd - dy) / rad
    return np.array([x, y, 1.0])


def _mid(L, Ki, op):
    c = _line(L, op).mean(0)
    return Ki @ np.array([c[1], c[0], 1.0])


def cylinder_flatten(image, K, axis_point_mm, axis_dir_mm, radius_mm, *, mm_per_px, phi_range_deg=(-90.0, 90.0),
                     s_range_mm=None, dist=None, max_obliquity_deg=70.0, min_sampling=0.5):
    """Open the cylinder in *image* flat -> dict (see the module).

    ``phi_range_deg``: the angles round the axis to open (0 faces the camera, counter-clockwise looking along
    ``axis_dir_mm``). ``s_range_mm``: the lengths along the axis from ``axis_point_mm`` (default: what the photo's
    height covers at the axis point, about). Returns ``image`` (rows: along the axis, columns: round it), ``s_mm``,
    ``arc_mm``, ``obliquity_deg``, ``image_px_per_flat_px``, ``flags``, ``image_rc`` (where each flat pixel came
    from), ``notes`` and ``checked``.
    """
    op = "cylinder_flatten"
    img = _image(image, op)
    k = _K(K, op)
    A = _vec3(axis_point_mm, "axis_point_mm", op)
    d0 = _vec3(axis_dir_mm, "axis_dir_mm", op)
    R = _pos(radius_mm, "radius_mm", op)
    pitch = _pos(mm_per_px, "mm_per_px", op)
    mo = float(max_obliquity_deg)
    if not 0 < mo < 90:
        raise ValueError("%s: max_obliquity_deg must be between 0 and 90 (got %r)" % (op, max_obliquity_deg))
    if dist is not None:
        dist = np.asarray(dist, dtype=np.float64)
        if dist.shape != (4,) or not np.all(np.isfinite(dist)):
            raise ValueError("%s: dist must be (k1, k2, p1, p2)" % op)
    try:
        d, e1, e2 = _frame(A, d0)
    except ValueError as e:
        raise ValueError("%s: %s" % (op, e)) from None
    p0, p1 = (math.radians(float(v)) for v in phi_range_deg)
    if not p1 > p0 or p1 - p0 > 2 * math.pi:
        raise ValueError("%s: phi_range_deg must increase and span at most 360 degrees" % op)
    H, W = img.shape[:2]
    if s_range_mm is None:
        half = 0.5 * H / k[1, 1] * float(A[2])
        s_range_mm = (-half, half)
    s0, s1 = (float(v) for v in s_range_mm)
    if not s1 > s0:
        raise ValueError("%s: s_range_mm must increase" % op)
    arc = np.arange(R * p0, R * p1 + 1e-9, pitch)
    ss = np.arange(s0, s1 + 1e-9, pitch)
    if arc.size * ss.size > 64_000_000:
        raise ValueError("%s: the flat picture would be %d x %d px; raise mm_per_px" % (op, ss.size, arc.size))
    phi = arc / R
    S, PHI = np.meshgrid(ss, phi, indexing="ij")
    nrm = np.cos(PHI)[..., None] * e1 + np.sin(PHI)[..., None] * e2
    P = A + S[..., None] * d + R * nrm
    u, v = _project(k, P, dist)
    view = -P / np.linalg.norm(P, axis=-1, keepdims=True)
    cosang = np.sum(nrm * view, axis=-1)
    obl = np.degrees(np.arccos(np.clip(cosang, -1, 1)))
    out, inside = _sample(img, v, u)
    # photo pixels per flat pixel: the smaller of the two directions' footprints
    du_s, dv_s = np.gradient(u, axis=0), np.gradient(v, axis=0)
    du_a, dv_a = np.gradient(u, axis=1), np.gradient(v, axis=1)
    samp = np.minimum(np.hypot(du_s, dv_s), np.hypot(du_a, dv_a))
    flags = np.zeros(S.shape, np.uint8)
    flags[obl > mo] = 1
    flags[(samp < min_sampling) & (flags == 0)] = 2
    unseen = (cosang <= 0) | ~inside | (P[..., 2] <= 0)
    flags[unseen] = 3
    if out.ndim == 3:
        out = np.where(unseen[..., None], np.nan, out)
    else:
        out = np.where(unseen, np.nan, out)
    notes = []
    vis = flags != 3
    if vis.any():
        a = obl[vis]
        notes.append("seen from %.0f to %.0f degrees round the axis; past %g degrees of obliquity (%.0f %% of what is "
                     "seen) the surface is foreshortened more than %.1f times and the flat picture there is blurred "
                     "across" % (math.degrees(phi[vis.any(axis=0)].min()), math.degrees(phi[vis.any(axis=0)].max()),
                                 mo, 100 * float(np.mean(a > mo)), 1 / math.cos(math.radians(mo))))
    if dist is None:
        notes.append("no lens distortion given: lengths near the photo's corners are off by what the lens bends")
    return {"image": out, "s_mm": ss, "arc_mm": arc, "obliquity_deg": obl, "image_px_per_flat_px": samp,
            "flags": flags, "image_rc": np.stack([v, u]), "notes": notes,
            "checked": ["pinhole with K%s, cylinder radius %g mm, axis at %.1f mm, %g mm per flat pixel"
                        % (" and distortion" if dist is not None else "", R, float(np.linalg.norm(A)), pitch)]}


def cylinder_flatten_uncalibrated(image, edge_lines, *, radius_mm=None, mm_per_px=None, max_obliquity_deg=70.0):
    """Open a cylinder flat without calibration, taking the photo as an orthographic view (see the module) -> dict
    like :func:`cylinder_flatten` (``scale_known``: whether lengths are in mm). Along the axis it covers what the
    edges span; round it, the half facing the camera."""
    op = "cylinder_flatten_uncalibrated"
    img = _image(image, op)
    if len(edge_lines) != 2:
        raise ValueError("%s: give the two outline edges" % op)
    P1, P2 = _line(edge_lines[0], op), _line(edge_lines[1], op)
    c1, a1 = _fit_dir(P1)
    c2, a2 = _fit_dir(P2)
    if np.dot(a1, a2) < 0:
        a2 = -a2
    ang = math.degrees(math.acos(min(abs(np.dot(a1, a2)), 1.0)))
    ax = (a1 + a2) / np.linalg.norm(a1 + a2)                       # (row, col) along the axis
    if ax[0] < 0 or (ax[0] == 0 and ax[1] < 0):
        ax = -ax                                                    # down the photo, as cylinder_from_edges
    nx = np.array([ax[1], -ax[0]])                                  # across: the way phi grows (d x e1)
    o1, o2 = np.dot(c1, nx), np.dot(c2, nx)
    Rpx = abs(o2 - o1) / 2
    if Rpx < 2:
        raise ValueError("%s: the edges are less than 4 px apart" % op)
    centre_off = (o1 + o2) / 2
    mid = (c1 + c2) / 2
    scale_known = radius_mm is not None
    R = _pos(radius_mm, "radius_mm", op) if scale_known else 1.0
    mmpp = R / Rpx                                                   # mm (or radii) per photo pixel
    pitch = _pos(mm_per_px, "mm_per_px", op) if mm_per_px is not None else mmpp
    along = np.dot(np.vstack([P1, P2]) - mid, ax)                    # the length the edges span
    ss = np.arange(along.min() * mmpp, along.max() * mmpp + 1e-9, pitch)
    arc = np.arange(-0.5 * math.pi * R, 0.5 * math.pi * R + 1e-9, pitch)
    S, A_ = np.meshgrid(ss, arc, indexing="ij")
    phi = A_ / R
    x = np.sin(phi) * Rpx
    rc = mid[None, None, :] + (S / mmpp)[..., None] * ax + (centre_off - np.dot(mid, nx) + x)[..., None] * nx
    out, inside = _sample(img, rc[..., 0], rc[..., 1])
    obl = np.degrees(np.abs(phi))
    samp = np.minimum(np.cos(phi) * pitch / mmpp, pitch / mmpp)
    flags = np.zeros(S.shape, np.uint8)
    flags[obl > float(max_obliquity_deg)] = 1
    flags[(samp < 0.5) & (flags == 0)] = 2
    flags[~inside] = 3
    out = np.where(~inside[..., None] if out.ndim == 3 else ~inside, np.nan, out)
    notes = ["no calibration: taken as an orthographic view of a cylinder whose axis lies in the photo's plane; "
             "perspective (a near camera, the axis tilted towards the camera) makes the angles round the axis and "
             "the lengths along it wrong, more towards the edges (see the notes' table)"]
    if ang > 1.0:
        notes.append("the two edges are %.1f degrees from parallel: perspective, a cone or a tilted axis; the "
                     "orthographic opening does not hold" % ang)
    if not scale_known:
        notes.append("no radius: lengths are in units of the radius")
    return {"image": out, "s_mm": ss, "arc_mm": arc, "obliquity_deg": obl, "image_px_per_flat_px": samp,
            "flags": flags, "image_rc": np.moveaxis(rc, -1, 0), "scale_known": scale_known, "notes": notes,
            "checked": ["orthographic, radius %.1f px in the photo, %s" % (Rpx, "%g mm" % R if scale_known
                                                                            else "no scale")]}


def cylinder_label_render(label, label_mm_per_px, K, axis_point_mm, axis_dir_mm, radius_mm, shape, *, dist=None,
                          background=0.0, phi0_label_deg=-180.0, s0_label_mm=None):
    """The photo (``shape`` = (H, W)) of a flat *label* wrapped round a cylinder -> (H, W[, C]). The label's columns
    run round the axis from ``phi0_label_deg``, its rows along the axis from ``s0_label_mm`` (default: centred on
    the axis point); ``label_mm_per_px`` its pixel size. Rays are cast from the camera (pinhole ``K``, optional
    ``dist`` applied by iterating the inverse) and meet the near side of the cylinder."""
    op = "cylinder_label_render"
    lab = _image(label, op)
    k = _K(K, op)
    A = _vec3(axis_point_mm, "axis_point_mm", op)
    d, e1, e2 = _frame(A, _vec3(axis_dir_mm, "axis_dir_mm", op))
    R = _pos(radius_mm, "radius_mm", op)
    lp = _pos(label_mm_per_px, "label_mm_per_px", op)
    H, W = (int(v) for v in shape)
    vv, uu = np.mgrid[0:H, 0:W].astype(np.float64)
    y = (vv - k[1, 2]) / k[1, 1]
    x = (uu - k[0, 2] - k[0, 1] * y) / k[0, 0]
    if dist is not None:
        xd, yd = x.copy(), y.copy()
        for _ in range(20):
            r2 = x * x + y * y
            rad = 1 + dist[0] * r2 + dist[1] * r2 * r2
            dx = 2 * dist[2] * x * y + dist[3] * (r2 + 2 * x * x)
            dy = dist[2] * (r2 + 2 * y * y) + 2 * dist[3] * x * y
            x, y = (xd - dx) / rad, (yd - dy) / rad
    ray = np.stack([x, y, np.ones_like(x)], -1)
    # |(t ray - A) - ((t ray - A).d) d|^2 = R^2
    a_ = ray - np.sum(ray * d, -1, keepdims=True) * d
    b_ = -A - np.dot(-A, d) * d
    qa = np.sum(a_ * a_, -1)
    qb = 2 * np.sum(a_ * b_, -1)
    qc = np.dot(b_, b_) - R * R
    disc = qb * qb - 4 * qa * qc
    hit = disc >= 0
    t = (-qb - np.sqrt(np.maximum(disc, 0))) / (2 * np.maximum(qa, 1e-300))
    P = t[..., None] * ray
    rel = P - A
    s = np.sum(rel * d, -1)
    phi = np.arctan2(np.sum(rel * e2, -1), np.sum(rel * e1, -1))
    s0 = -0.5 * lab.shape[0] * lp if s0_label_mm is None else float(s0_label_mm)
    col = (np.degrees(phi) - phi0_label_deg) / 360.0 * (2 * math.pi * R) / lp
    col = col % ((2 * math.pi * R) / lp)
    row = (s - s0) / lp
    val, inside = _sample(lab, row, col)
    ok = hit & (t > 0) & inside
    if val.ndim == 3:
        return np.where(ok[..., None], val, background)
    return np.where(ok, val, background)
