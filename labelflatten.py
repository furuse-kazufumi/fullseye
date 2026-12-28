# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Flatten a label or a marking on a cylinder (a can, a bottle, a shaft, a pipe) or a cone (a cup, a funnel) from one
ordinary photo, or from several taken round a turn.

``cylinder_from_edges(edge_lines, K, radius_mm)``: with the camera's matrix ``K`` and the cylinder's radius, the two
outline edges of the cylinder in the photo (each a line through two image points) fix where the cylinder is: each
edge and the camera centre make a plane tangent to the cylinder, the axis runs parallel to both, at the radius from
each. Returns the axis (a point and a direction, camera frame, mm).

``cylinder_flatten(image, K, axis_point_mm, axis_dir_mm, radius_mm, *, mm_per_px, ...)``: the surface opened flat:
column = arc length around the axis (0 facing the camera, growing to the right for an upright part), row = length along
the axis, both ``mm_per_px``. It shows the label as seen from outside, not mirrored. Per flat
pixel: ``obliquity_deg`` (the angle between the surface normal and the line of sight), ``image_px_per_flat_px``
(how many photo pixels one flat pixel spans: below 1 the flat picture is interpolated, finer than what was seen),
and ``flags``: 0 good, 1 oblique (above ``max_obliquity_deg``), 2 too coarse (``image_px_per_flat_px`` below
``min_sampling``, or with ``detail_mm`` fewer than 2 photo pixels across that detail), 3 not seen (the far side, or outside the photo). Lens distortion is taken out with ``dist``
(k1, k2, p1, p2[, k3], as ``camera_calibration_lm`` returns them) when given.

``cylinder_flatten_uncalibrated(image, edge_lines, *, radius_mm=None, mm_per_px=None)``: with no calibration, the
photo is taken as an orthographic view of a cylinder whose axis lies in the image plane: across the axis
``x = R sin(phi)``. Lengths along the axis are photo pixels times the scale from the diameter (radius given) or are
in units of the radius. Perspective breaks it (near edges and when the cylinder is close); the result says so.

``cylinder_label_render(label, label_mm_per_px, K, axis_point_mm, axis_dir_mm, radius_mm, shape)``: the photo of a
flat label wrapped round a cylinder (for tests).

``surface_from_edges(edge_lines, K, radius_mm, *, rim_points=None)``: with points along one circular rim, tells a
cone from a cylinder and measures its half angle (without a rim, or for the scale, the notes say what one view cannot
tell). ``cone_flatten`` opens a cone into its true flat shape (a sector of a ring). ``cylinder_stitch`` joins flat
pictures taken as the part turned into one turn round.

What one photo cannot tell is always in the notes: the scale (it follows the radius given) and, without a rim, a slight
cone. ``cylinder_unwrap`` opens a cylinder inside a volume (CT) and ``polar_unwrap`` a flat ring; this module opens the
outside of a part in an ordinary photo.
"""
from __future__ import annotations

import functools
import math

import numpy as np

__all__ = ["cylinder_from_edges", "cylinder_flatten", "cylinder_flatten_uncalibrated", "cylinder_label_render",
           "surface_from_edges", "rim_circle_pose", "cone_flatten", "cylinder_stitch"]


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
    """Unit axis d and the two directions across it: e1 points from the axis towards the camera, e2 = e1 x d. With d
    pointing down the photo e2 points right, so rows along d and columns along e2 show the surface as it is seen
    from outside, not mirrored."""
    d = d / np.linalg.norm(d)
    toc = -A - np.dot(-A, d) * d
    n = np.linalg.norm(toc)
    if n < 1e-9:
        raise ValueError("the camera sits on the cylinder's axis")
    e1 = toc / n
    e2 = np.cross(e1, d)
    return d, e1, e2


def _run(d, P, k):
    """The way a point at *P* moves in the photo (pixels right, down) when it goes along *d*: away from the photo's middle a step
    in depth moves it too, and pixels need not be square, so the 3-D direction alone does not tell."""
    return k[:2, :2] @ (d[:2] - P[:2] / P[2] * d[2])


def _down(d, P, k, label_down=None):
    """*d* or its opposite, whichever runs the way of *label_down* (row, column) in the photo at the point *P*; without
    it, down or to the right. The change-over is then on the diagonal: for an upright and for a lying part a little noise
    does not turn the flat picture round."""
    g = _run(d, P, k)
    w = (1.0, 1.0) if label_down is None else (label_down[1], label_down[0])
    return -d if g[0] * w[0] + g[1] * w[1] < 0 else d


def _label_down(v, op):
    if v is None:
        return None
    a = np.asarray(v, dtype=np.float64)
    if a.shape != (2,) or not np.all(np.isfinite(a)) or not np.any(a):
        raise ValueError("%s: label_down must be (rows, columns), the way the label's down points in the photo (got %r)" % (op, v))
    return a / np.linalg.norm(a)


def _way_note(d, P, k, label_down, op):
    """A note when it is not clear which end is up; refuses a *label_down* that runs across the axis."""
    g = _run(d, P, k)
    g = g / max(float(np.linalg.norm(g)), 1e-300)
    if label_down is not None:
        if abs(g[0] * label_down[1] + g[1] * label_down[0]) < 0.17:
            raise ValueError("%s: label_down (%.2g, %.2g) runs across the axis, which runs (%.2f, %.2f) in the photo (rows, "
                             "columns): the label's rows lie along the axis" % (op, *label_down, g[1], g[0]))
        return []
    if abs(g[0] + g[1]) < 0.25 * math.sqrt(2):
        return ["the axis runs near the diagonal of the photo, where 'down or to the right' does not say which end is up: give "
                "label_down"]
    return []


def _dist(dist, op):
    """Lens distortion as five numbers (k1, k2, p1, p2, k3), the order ``camera_calibration_lm`` returns; four are
    taken with k3 = 0. None stays None."""
    if dist is None:
        return None
    try:
        a = np.asarray(dist, dtype=np.float64)
    except (TypeError, ValueError):
        a = np.empty(0)
    if a.shape not in ((4,), (5,)) or not np.all(np.isfinite(a)):
        raise ValueError("%s: dist must be (k1, k2, p1, p2) or (k1, k2, p1, p2, k3), finite" % op)
    return np.append(a, 0.0) if a.size == 4 else a


def _bend(x, y, dist):
    """Normalised coordinates as the lens bends them."""
    k1, k2, p1, p2, k3 = dist
    r2 = x * x + y * y
    rad = 1 + r2 * (k1 + r2 * (k2 + r2 * k3))
    return x * rad + 2 * p1 * x * y + p2 * (r2 + 2 * x * x), y * rad + p1 * (r2 + 2 * y * y) + 2 * p2 * x * y


def _bend_slope(x, y, dist):
    """The derivatives of :func:`_bend`: d x' / d x, d x' / d y (the same as d y' / d x) and d y' / d y."""
    k1, k2, p1, p2, k3 = dist
    r2 = x * x + y * y
    rad, slope = 1 + r2 * (k1 + r2 * (k2 + r2 * k3)), k1 + r2 * (2 * k2 + 3 * r2 * k3)
    return (rad + 2 * x * x * slope + 2 * p1 * y + 6 * p2 * x, 2 * x * y * slope + 2 * p1 * x + 2 * p2 * y,
            rad + 2 * y * y * slope + 6 * p1 * y + 2 * p2 * x)


def _unbend(xd, yd, dist):
    """The inverse of :func:`_bend` on the branch that starts at the photo's middle; NaN where there is none (beyond the radius
    from which the formula runs backwards)."""
    xd, yd = np.asarray(xd, dtype=np.float64), np.asarray(yd, dtype=np.float64)
    k1, k2, _, _, k3 = dist
    rd, fold = np.hypot(xd, yd), math.sqrt(_fold_radius2(dist))

    def newton(x, y):
        bx, by = _bend(x, y, dist)
        xx, xy, yy = _bend_slope(x, y, dist)
        det = xx * yy - xy * xy
        ex, ey = bx - xd, by - yd
        return x - (yy * ex - xy * ey) / det, y - (xx * ey - xy * ex) / det

    def miss(x, y):
        bx, by = _bend(x, y, dist)
        return np.hypot(bx - xd, by - yd)

    def radial(r):
        return r * (1 + r * r * (k1 + r * r * (k2 + r * r * k3)))
    # the radius without the tangential part: halving, on a stretch where it only grows
    with np.errstate(all="ignore"):
        lo = np.zeros_like(rd)
        hi = np.full_like(rd, fold) if math.isfinite(fold) else np.maximum(rd, 1e-12)
        for _ in range(60 if not math.isfinite(fold) else 0):
            less = radial(hi) < rd
            if not less.any():
                break
            hi = np.where(less, 2 * hi, hi)
        for _ in range(24):
            mid = 0.5 * (lo + hi)
            up = radial(mid) < rd
            lo, hi = np.where(up, mid, lo), np.where(up, hi, mid)
        f = np.where(rd > 0, 0.5 * (lo + hi) / np.where(rd > 0, rd, 1.0), 1.0)
        x, y = xd * f, yd * f
        for _ in range(8):                                     # Newton, the tangential part too
            x, y = newton(x, y)
        good = (miss(x, y) < 1e-9 * (1 + rd)) & _unfolded(x, y, dist)
        if (dist[2] or dist[3]) and not np.all(good):
            # the tangential part can move the fold: from the middle of the photo, never over the fold, each step nearer
            px, py, t = np.zeros_like(rd), np.zeros_like(rd), np.ones_like(rd)
            for _ in range(80):
                nx, ny = newton(px, py)
                nx, ny = px + t * (nx - px), py + t * (ny - py)
                on = _unfolded(nx, ny, dist) & (miss(nx, ny) < miss(px, py))
                px, py, t = np.where(on, nx, px), np.where(on, ny, py), np.where(on, np.minimum(2 * t, 1.0), 0.5 * t)
            x, y = np.where(good, x, px), np.where(good, y, py)
            good |= miss(x, y) < 1e-9 * (1 + rd)
    return np.where(good, x, np.nan), np.where(good, y, np.nan)


@functools.lru_cache(maxsize=16)
def _fold_radii(dist):
    """For lenses with a tangential part: the radius at which :func:`_bend` first folds (the determinant of its slope falls to 0) in
    each of 720 sectors round the photo's middle, the smaller of the sector's two sides; inf: never."""
    k1, k2, p1, p2, k3 = dist
    rad, turn = np.array([1, 0, k1, 0, k2, 0, k3]), np.array([0, 0, k1, 0, 2 * k2, 0, 3 * k3])      # ascending powers of the radius
    out = []
    for th in np.linspace(-math.pi, math.pi, 721):
        c, s = math.cos(th), math.sin(th)
        line = np.eye(7)[1]
        xx = rad + 2 * c * c * turn + (2 * p1 * s + 6 * p2 * c) * line
        yy = rad + 2 * s * s * turn + (6 * p1 * s + 2 * p2 * c) * line
        xy = 2 * c * s * turn + (2 * p1 * c + 2 * p2 * s) * line
        z = np.roots((np.convolve(xx, yy) - np.convolve(xy, xy))[::-1])
        z = z[(np.abs(z.imag) < 1e-7 * np.abs(z)) & (z.real > 0)].real
        out.append(float(z.min()) if z.size else math.inf)
    out = np.array(out)
    return np.minimum(out[:-1], out[1:])


def _unfolded(x, y, dist):
    """Whether undistorted points lie on the side of the fold where the photo's middle is."""
    r = np.hypot(x, y)
    if not (dist[2] or dist[3]):
        return r < math.sqrt(_fold_radius2(dist))
    fold = _fold_radii(tuple(float(v) for v in dist))
    if np.all(r < fold.min()):
        return np.isfinite(r)
    i = np.nan_to_num((np.arctan2(y, x) + math.pi) * (fold.size / (2 * math.pi))).astype(np.int64)
    return r < fold[np.clip(i, 0, fold.size - 1)]


def _fold_radius2(dist):
    """The squared radius from which the distortion polynomial runs backwards (inf: never). Beyond it the formula
    brings points far outside the view back into the photo."""
    k1, k2, _, _, k3 = dist
    z = np.roots([7 * k3, 5 * k2, 3 * k1, 1.0])
    z = z[np.abs(z.imag) < 1e-12].real
    z = z[z > 0]
    return float(z.min()) if z.size else math.inf


def _project(K, P, dist=None):
    with np.errstate(divide="ignore", invalid="ignore"):
        x, y = P[..., 0] / P[..., 2], P[..., 1] / P[..., 2]
    if dist is not None:
        out = ~_unfolded(x, y, dist)
        x, y = _bend(x, y, dist)
        x, y = np.where(out, 1e9, x), np.where(out, 1e9, y)              # outside any photo
    u = K[0, 0] * x + K[0, 1] * y + K[0, 2]
    v = K[1, 1] * y + K[1, 2]
    return u, v


def _sample(img, r, c):
    H, W = img.shape[:2]
    inside = (r >= 0) & (r <= H - 1) & (c >= 0) & (c <= W - 1)
    r, c = np.where(inside, r, 0.0), np.where(inside, c, 0.0)
    rr, cc = np.clip(r, 0, H - 1), np.clip(c, 0, W - 1)
    r0 = np.minimum(np.floor(rr).astype(np.int64), H - 2)
    c0 = np.minimum(np.floor(cc).astype(np.int64), W - 2)
    fr, fc = rr - r0, cc - c0
    if img.ndim == 3:
        fr, fc = fr[..., None], fc[..., None]
    v = (img[r0, c0] * (1 - fr) * (1 - fc) + img[r0 + 1, c0] * fr * (1 - fc) + img[r0, c0 + 1] * (1 - fr) * fc
         + img[r0 + 1, c0 + 1] * fr * fc)
    return v, inside


def _white(a):
    """The white of an 8-bit or 16-bit picture (either byte order), None for any other."""
    t = np.asarray(a).dtype
    return {1: 255.0, 2: 65535.0}.get(t.itemsize) if t.kind == "u" else None


def _image(a, op, unit=True):
    """The photo as float64; an 8-bit or 16-bit one as 0 to 1 (255 or 65535 is 1), as the readers take it, unless not *unit*."""
    x = np.asarray(a, dtype=np.float64) / ((unit and _white(a)) or 1.0)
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
    _, _, vt = np.linalg.svd(pts - c, full_matrices=False) if len(pts) > 2 else np.linalg.svd(pts - c)
    return c, vt[0]


def _straight(q, k):
    """Which of an edge's points lie on one line, and how the rest scatter -> (mask, sd in photo pixels, factor).

    *q*: (n, 3) rays with z = 1, in order along the edge. Starts from the line through two of the points with the
    least median distance, keeps what is within 4 robust standard deviations (5.5 with fewer than 30 points, never closer than
    0.15 px; all with fewer than 8). The factor
    is how much more a mean over the points scatters than it would if neighbours were independent (1: independent)."""
    n = len(q)
    p = np.column_stack([q[:, 0] * k[0, 0], q[:, 1] * k[1, 1]])
    keep = np.ones(n, bool)
    wide = 4.0 if n >= 30 else 5.5                          # few points: the robust scatter itself is uncertain
    if n >= 8:
        idx = np.unique(np.linspace(0, n - 1, min(n, 60)).astype(int))
        i, j = np.triu_indices(idx.size, 1)
        a, b = p[idx[i]], p[idx[j]]
        L = np.linalg.norm(b - a, axis=1)
        # the length that most points span (points evenly along it lie a quarter of it from their middle, in the median): the
        # whole extent would be set by a few points far away
        mid = np.median(p, axis=0)
        span = 4 * float(np.median(np.linalg.norm(p - mid, axis=1)))
        ok = L > 0.2 * span
        a, t = a[ok], ((b - a) / np.maximum(L, 1e-300)[:, None])[ok]
        if len(a):
            r = np.abs((p[idx, 0][None] - a[:, :1]) * t[:, 1:] - (p[idx, 1][None] - a[:, 1:]) * t[:, :1])
            m = int(np.argmin(np.median(r, axis=1)))
            # the line of the points in that span is known less well far beyond it
            x = np.abs((p - mid) @ t[m]) / max(span, 1e-300)
            # (by its measured scatter: the least distances below are for single points and do not grow with the distance)
            far = np.where(x > 0.75, x / 0.29 / math.sqrt(n / 2), 0.0)
            sd = 1.4826 * float(np.median(r[m]))
            keep = np.abs((p[:, 0] - a[m, 0]) * t[m, 1] - (p[:, 1] - a[m, 1]) * t[m, 0]) <= \
                np.hypot(max(wide * sd, 0.5), wide * sd * far)
            for _ in range(5):
                c, d = _fit_dir(p[keep])
                e = (p[:, 0] - c[0]) * d[1] - (p[:, 1] - c[1]) * d[0]
                sd = 1.4826 * float(np.median(np.abs(e[keep]))) * math.sqrt(keep.sum() / max(keep.sum() - 2, 1))
                new = np.abs(e) <= np.hypot(max(wide * sd, 0.15), wide * sd * far)
                if new.sum() < 4 or np.array_equal(new, keep):
                    break
                keep = new
    c, d = _fit_dir(p[keep])
    e = (p[keep, 0] - c[0]) * d[1] - (p[keep, 1] - c[1]) * d[0]
    m = e.size
    sd = math.sqrt(float(e @ e) / (m - 2)) if m > 2 else float("nan")
    f = 1.0
    if m >= 10 and sd > 1e-9:
        for lag in range(1, m // 3):
            rho = float(e[:-lag] @ e[lag:]) / float(e @ e)
            if rho < 2 / math.sqrt(m):
                break
            f += 2 * rho
    return keep, sd, math.sqrt(f)


def _plane_normal(q):
    """The normal of the plane through the camera that lies nearest the rays *q*."""
    return np.linalg.svd(q, full_matrices=len(q) < 3)[2][-1]


#: groups of points left out in turn for the uncertainties; with fewer points each is left out alone
_GROUPS = 60


def _normals_left_out(q):
    """:func:`_plane_normal` with a part of the rays left out in turn -> (groups, 3): each ray once, or every g-th together."""
    g = min(len(q), _GROUPS)
    each = np.einsum("ni,nj->nij", q, q)
    out = np.zeros((g, 3, 3))
    np.add.at(out, np.arange(len(q)) % g, each)
    return np.linalg.eigh(each.sum(0) - out)[1][:, :, 0]


def _axis_from_rays(Q1, Q2, R, mids, k, label_down=None):
    """The cylinder's axis from the unit rays of the two edges' points -> (axis point nearest the camera, direction)
    or None."""
    return _axis_from_planes(_plane_normal(Q1), _plane_normal(Q2), R, mids, k, label_down)


def _axis_from_planes(n1, n2, R, mids, k, label_down=None):
    """:func:`_axis_from_rays` from the normals of the edges' planes."""
    d = np.cross(n1, n2)
    if np.linalg.norm(d) < 1e-6:
        return None
    d = _down(d / np.linalg.norm(d), mids[0] + mids[1], k, label_down)
    best = None
    for s1 in (1.0, -1.0):
        for s2 in (1.0, -1.0):
            M = np.vstack([n1, n2, d])
            X = np.linalg.solve(M, np.array([s1 * R, s2 * R, 0.0]))
            # where the seen edges touch the cylinder is in front of the camera; the axis point nearest the camera need not be
            t = [float(q @ X) / float(q @ q - (q @ d) ** 2) for q in mids]
            if min(t) <= 0:
                continue
            # the axis lies between the two tangent planes: the planes' sides as seen from the axis differ from
            # the side the other edge's points are on
            if np.sign(np.dot(n1, X)) == np.sign(np.dot(n1, mids[1])) and \
                    np.sign(np.dot(n2, X)) == np.sign(np.dot(n2, mids[0])):
                if best is None or sum(t) < best[0]:
                    best = sum(t), X
    if best is None:
        return None
    return best[1], d


def _flat_coords(rays, X, d, R):
    """Where unit rays meet the cylinder (X, d, R), as (length along the axis, arc round it from the side facing
    the camera); NaN where they miss."""
    d_, e1, e2 = _frame(X, d)
    p = rays @ d_
    q = -np.dot(X, d_)
    a = np.sum(rays * rays, -1) - p * p
    b = -2 * (rays @ X) - 2 * p * q
    c = np.dot(X, X) - q * q - R * R
    disc = b * b - 4 * a * c
    t = (-b - np.sqrt(np.where(disc >= 0, disc, np.nan))) / (2 * a)
    w = t[:, None] * rays - X
    return w @ d_, R * np.arctan2(w @ e2, w @ e1)


def _rests_on_few(q):
    """How many of an edge's points lie far beyond the rest and settle its direction alone (0: none do)."""
    x = q[:, :2] / q[:, 2:]
    r = np.linalg.norm(x - np.median(x, axis=0), axis=1)
    far = r > 3 * 2 * float(np.median(r))                       # three times the half length that most points span
    return int(far.sum()) if len(q) >= 8 and np.sum(r[far] ** 2) > 0.5 * np.sum(r ** 2) else 0


def _edges(edge_lines, k, dist, op):
    """The two edges as unit rays in order along them, points off the line left out -> (rays, (used, given) per edge,
    scatter in photo pixels per edge, the factor of :func:`_straight`)."""
    if len(edge_lines) != 2:
        raise ValueError("%s: give the two outline edges" % op)
    Q, used, edge_sd, corr = [], [], [], 1.0
    for L in edge_lines:
        a = _line(L, op)
        q = _rays(a, k, dist, op)
        q = q[np.argsort(q[:, :2] @ _fit_dir(q[:, :2])[1], kind="stable")]     # in order along the edge
        keep, e_sd, f = _straight(q, k)
        used.append((int(keep.sum()), len(keep)))
        edge_sd.append(e_sd)
        corr = max(corr, f)
        q = q[keep]
        if (q[-1, :2] - q[0, :2]) @ (np.ones(2) if not Q else Q[0][-1, :2] / Q[0][-1, 2] - Q[0][0, :2] / Q[0][0, 2]) < 0:
            q = q[::-1]                                                          # both edges the same way round
        Q.append(q / np.linalg.norm(q, axis=1, keepdims=True))
    return Q, used, edge_sd, corr


def _cross(Q):
    """Whether the lines fitted to the two edges cross between their end points (the end points themselves scatter)."""
    ends = []
    for q in Q:
        x = q[:, :2] / q[:, 2:]
        m, t = _fit_dir(x)
        ends.append([m + float((e - m) @ t) * t for e in (x[0], x[-1])])
    (a, b), (c, d) = ends

    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _flat_test_rays(Q, X, d, R):
    """Unit rays to the seen surface of the cylinder, none more oblique than 70 degrees: along the length that the two edges cover
    together, round the axis; beyond the end of a shorter edge the flat picture is least certain. And from edge to edge: seen steeply,
    the front between their ends lies beyond the length where they touch. (When nothing is that square to the camera: all that is seen.)"""
    s = _edge_lengths(Q, X, d, R)
    d_, e1, e2 = _frame(X, d)
    ph = np.radians(np.arange(-90.0, 90.01, 0.5))
    n = np.cos(ph)[:, None] * e1 + np.sin(ph)[:, None] * e2
    for lim in (math.cos(math.radians(70)), 0.0):
        out = []
        for si in np.linspace(min(s), max(s), 5):                          # the limit at each length by itself
            P = X + si * d_ + R * n
            ray = P / np.linalg.norm(P, axis=1, keepdims=True)
            ok = np.flatnonzero((-np.sum(ray * n, axis=1) > lim) & (P[:, 2] > 0))
            if ok.size:
                out += list(ray[ok[np.linspace(0, ok.size - 1, 7).astype(int)]])
        for g in (0.0, 0.5, 1.0):
            a0, a1 = ((1 - g) * q[0] + g * q[-1] for q in Q)
            f = np.linspace(0.05, 0.95, 7)[:, None]
            ray = (1 - f) * a0 + f * a1
            ray /= np.linalg.norm(ray, axis=1, keepdims=True)
            at, arc = _flat_coords(ray, X, d, R)
            hit = np.isfinite(at)
            nn = np.cos(arc / R)[:, None] * e1 + np.sin(arc / R)[:, None] * e2
            out += list(ray[hit & (-np.sum(ray * nn, axis=1) > lim)])
        if len(out) > 5:
            break
    return np.array(out) if out else ray


def _edge_lengths(Q, X, d, R, tau=0.0):
    """Where the edges' end points are along the axis: where each ray touches the surface of radius ``R + s tau`` (s along *d*
    from *X*; a cylinder with *tau* 0) or passes it nearest."""
    a0, b0 = -float(X @ d), (X @ d) * d - X
    out = []
    for q in Q:
        for r in (q[0], q[-1]):
            a, b = float(r @ d), r - (r @ d) * d
            t = -(b @ b0 - tau * a * (R + tau * a0)) / (b @ b - (tau * a) ** 2)
            out.append(a0 + float(t) * a)
    return out


def cylinder_from_edges(edge_lines, K, radius_mm, *, dist=None, label_down=None):
    """写真に写った円柱(缶・瓶・筒)の左右の縁から、円柱の軸がどこを通るかを求める。

    The cylinder's axis from its two outline edges in the photo -> dict (``axis_point_mm``: the axis point
    nearest the camera, ``axis_dir_mm``: unit direction, ``distance_mm``, ``half_angle_deg``: half the angle the
    cylinder fills, ``position_sd_mm``, ``notes`` and the rest below). Each edge is ``(row0, col0, row1, col1)`` or (n, 2) points (row, col) along it.
    Refused when the edges cross between their end points or are the same line. ``dist`` (k1, k2, p1, p2[, k3]): the lens
    distortion, taken out of the edges' points (an edge bent by the lens is not straight: give points near its
    middle or a photo already undistorted).

    ``axis_dir_mm`` runs down in the photo, or to the right for a lying part, so that the flat picture is upright when the
    label is upright in the photo. ``label_down`` (rows, columns) gives another way: (-1, 0) for a part photographed upside down,
    (0, -1) for a lying one whose top is on the right. A note asks for it when the axis runs near the diagonal.

    Give several points along each edge (8 or more; ``edges_sub_pix`` or ``measure_pos`` find them), in any order. With
    8 or more, points off the line of the others are left out; ``edge_points_used`` has (used, given) for each edge and
    ``edge_sd_px`` the scatter of the used ones. ``s_range_mm`` is the length along the axis that the edges cover, for
    :func:`cylinder_flatten`.

    ``position_sd_mm``: how far the scatter of the edge points moves positions on the flat picture (one standard
    deviation at the worst place within ``s_range_mm`` and between the ends of the edges, up to 70 degrees of obliquity, a common shift taken out; from leaving one point out at a time, made larger when
    neighbouring points err together); a note when it is above 0.5 % of the radius; ``None`` with fewer than 3 points.
    It does not know a wrong radius, ``K`` or ``dist``. ``focal_1pct_mm``: how far a focal length 1 % off would move
    positions: about 0.1 % of the radius seen straight on, 0.8 % from 60 degrees above with 70 mm of edge at 250 mm (radius 33 mm),
    more with longer edges or nearer (1.6 % in one such view).

    Measured on simulated edges (0.2 px noise, 15 points each): positions good to 0.1 % of the radius for 33 mm at 250 mm,
    1 % for 10 mm seen from above. A cylinder that fills few pixels, or edges 2 px off, are much worse: read
    ``position_sd_mm``.

    呼び出し例 / call example::

        import labelflatten
        K = [[3000, 0, 800], [0, 3000, 600], [0, 0, 1]]
        left = [(200, 401), (600, 401), (1000, 401)]                 # (row, column) along each edge
        right = [(200, 1199), (600, 1199), (1000, 1199)]
        can = labelflatten.cylinder_from_edges([left, right], K, 33.0)
        assert abs(can["distance_mm"] - 250) < 1
    """
    op = "cylinder_from_edges"
    k = _K(K, op)
    dist = _dist(dist, op)
    R = _pos(radius_mm, "radius_mm", op)
    Q, used, edge_sd, corr = _edges(edge_lines, k, dist, op)
    if _cross(Q):
        raise ValueError("%s: the two edges cross each other between their end points: they are not the two outline edges of one "
                         "part" % op)
    mids = [q.mean(0) for q in Q]
    label_down = _label_down(label_down, op)
    sol = _axis_from_rays(Q[0], Q[1], R, mids, k, label_down)
    if sol is None:
        if np.linalg.norm(np.cross(_plane_normal(Q[0]), _plane_normal(Q[1]))) < 1e-6:
            raise ValueError("%s: the two edges back-project to the same plane" % op)
        raise ValueError("%s: no cylinder in front of the camera fits these edges and radius" % op)
    best, d = sol
    dist_mm = float(np.linalg.norm(best))
    half = math.degrees(math.asin(min(R / dist_mm, 1.0)))
    notes = []
    sight = mids[0] + mids[1]
    along = abs(float(d @ sight)) / float(np.linalg.norm(sight))
    if along > 0.9:
        notes.append("the axis points %.0f degrees from the line of sight: the edges fix it poorly"
                     % math.degrees(math.acos(min(along, 1.0))))
    notes.append("the radius given sets the scale: a radius off by 1 %% puts every length on the flat picture off by "
                 "1 %% (one view cannot tell the radius)" % ())
    notes += _way_note(d, mids[0] + mids[1], k, label_down, op)
    # how well the edge points fix the flat positions: leave one point out at a time
    psd, focal = None, None
    n1_, n2_ = len(Q[0]), len(Q[1])
    if n1_ >= 3 and n2_ >= 3:
        T = _flat_test_rays(Q, best, d, R)
        s0, c0 = _flat_coords(T, best, d, R)

        def moved(sol_, rays):
            s1, c1 = _flat_coords(rays, sol_[0], sol_[1], R)
            both = np.stack([s1 - s0, c1 - c0])
            seen = np.isfinite(both[0])
            return both - both[:, seen].mean(1, keepdims=True) if seen.sum() > 2 else None

        var, count = np.zeros((2, len(T))), np.zeros(len(T))
        full = [_plane_normal(q) for q in Q]
        for e in (0, 1):                                    # one edge at a time: the two edges' shares add up
            shifts = []
            for nj in _normals_left_out(Q[e]):
                planes = [nj, full[1]] if e == 0 else [full[0], nj]
                sj = _axis_from_planes(planes[0], planes[1], R, mids, k, label_down)
                m_ = moved(sj, T) if sj is not None else None
                if m_ is not None:
                    shifts.append(m_)
            if len(shifts) >= 2:
                a_ = np.array(shifts)
                ok_ = np.isfinite(a_[:, 0])
                n_ = np.maximum(ok_.sum(0), 1)
                a_ = np.where(ok_[:, None], a_, 0.0)
                var += (n_ - 1) / n_ * np.sum(np.where(ok_[:, None], a_ - a_.sum(0) / n_, 0.0) ** 2, 0)
                count += ok_.sum(0) >= 2
        if np.any(count == 2):
            psd = corr * float(np.sqrt(var.sum(0)[count == 2].max()))
            if psd > 0.005 * R:
                notes.append("the edge points fix the axis only so well: positions on the flat picture move by about "
                             "%.2f mm (one standard deviation, %.1f %% of the radius) with the scatter of the edge "
                             "points; more points, longer edges, a larger view of the cylinder or a view more across "
                             "the axis fix it better" % (psd, 100 * psd / R))
    if psd is None:
        notes.append("too few points to tell how well the edges fix the axis: give several points along each edge")
    # a focal length 1 % off: the same pixels, rays 1 % less spread
    k2 = k.copy()
    k2[:2, :2] *= 1.01
    M = np.linalg.inv(k2) @ k
    if n1_ >= 2 and n2_ >= 2:
        T2 = _flat_test_rays(Q, best, d, R)
        s0, c0 = _flat_coords(T2, best, d, R)
        sol2 = _axis_from_rays(Q[0] @ M.T, Q[1] @ M.T, R, [m_ @ M.T for m_ in mids], k, label_down)
        if sol2 is not None:
            r2 = T2 @ M.T
            s1, c1 = _flat_coords(r2 / np.linalg.norm(r2, axis=1, keepdims=True), sol2[0], sol2[1], R)
            a_ = np.stack([s1 - s0, c1 - c0])[:, np.isfinite(s1 - s0)]
            if a_.shape[1] > 2:
                focal = float(np.max(np.hypot(*(a_ - a_.mean(1, keepdims=True)))))
                if focal > 0.005 * R:
                    notes.append("from this view a focal length 1 %% off in K moves positions by up to %.2f mm (%.1f %% "
                                 "of the radius)" % (focal, 100 * focal / R))
    lost = [t - u for u, t in used]
    if any(lost):
        notes.append("%d of %d and %d of %d edge points are off the line of the others and were left out%s" % (
            lost[0], used[0][1], lost[1], used[1][1],
            ": check the edges, that is many" if max(a_ / b_ for a_, (_, b_) in zip(lost, used)) > 0.25 else ""))
    few = [_rests_on_few(q) for q in Q]
    if any(few):
        notes.append("the direction of an edge rests on %d of its points, far from the others: if they are not on the edge, the "
                     "axis is wrong and position_sd_mm does not show it" % max(few))
    # the length along the axis that the edges cover
    along = _edge_lengths(Q, best, d, R)
    return {"axis_point_mm": best, "axis_dir_mm": d, "distance_mm": dist_mm, "half_angle_deg": half,
            "radius_mm": R, "s_range_mm": (float(np.min(along)), float(np.max(along))), "position_sd_mm": psd,
            "focal_1pct_mm": focal, "edge_sd_px": tuple(edge_sd), "edge_points_used": tuple(used), "notes": notes}


def _px_per_mm(k, P, nrm, dist=None):
    """Photo pixels per mm of surface at the points *P* (normals *nrm*) in the direction where there are fewest: the smaller
    singular value of the projection's derivative along the surface. It does not depend on the flat picture's pixels."""
    # two unit directions in the surface
    ax = np.zeros_like(nrm)
    np.put_along_axis(ax, np.argmin(np.abs(nrm), -1)[..., None], 1.0, -1)
    t1 = np.cross(nrm, ax)
    t1 /= np.linalg.norm(t1, axis=-1, keepdims=True)
    x, y = P[..., 0] / P[..., 2], P[..., 1] / P[..., 2]
    g = []
    for t in (t1, np.cross(nrm, t1)):
        dx, dy = (t[..., 0] - x * t[..., 2]) / P[..., 2], (t[..., 1] - y * t[..., 2]) / P[..., 2]
        if dist is not None:
            xx, xy, yy = _bend_slope(x, y, dist)
            dx, dy = xx * dx + xy * dy, xy * dx + yy * dy
        g.append((k[0, 0] * dx + k[0, 1] * dy, k[1, 1] * dy))
    (us, vs), (ua, va) = g
    e, f, h = us * us + vs * vs, us * ua + vs * va, ua * ua + va * va
    return np.nan_to_num(np.sqrt(np.maximum(0.5 * (e + h - np.sqrt((e - h) ** 2 + 4 * f * f)), 0.0)))


def _limits(max_obliquity_deg, detail_mm, fill, op, image=None):
    mo = float(max_obliquity_deg)
    if not 0 < mo < 90:
        raise ValueError("%s: max_obliquity_deg must be between 0 and 90 (got %r)" % (op, max_obliquity_deg))
    if _white(image) and not math.isnan(fill) and not 0 <= fill <= 1:
        raise ValueError("%s: the flat picture of a uint8 or uint16 photo has values from 0 to 1, so fill must lie there too (got %r; "
                         "white is 1.0)" % (op, fill))
    return mo, None if detail_mm is None else _pos(detail_mm, "detail_mm", op), float(fill)


#: photo pixels needed across the smallest detail (two samples per line, Nyquist)
_PX_PER_DETAIL = 2.0


def _detail_note(samp, flags, pitch, detail, mo):
    """What the photo resolves on the seen part, in mm."""
    good = (flags != 3) & (samp > 0)
    if not good.any():
        return []
    mm = pitch / samp[good]
    t = "one photo pixel covers %.3f mm of the surface at best and %.3f mm at worst where flags is 0" % (
        mm.min(), (pitch / samp[flags == 0]).max()) if (flags == 0).any() else \
        "one photo pixel covers %.3f mm of the surface at best; no pixel has flag 0" % mm.min()
    if detail is None:
        return [t + "; give detail_mm (the narrowest bar or stroke) to have flag 2 where the photo is too coarse for it"]
    n = float(np.mean(flags[flags != 3] == 2))
    return [t + "; %.0f %% of what is seen has fewer than %g photo pixels across %g mm (flag 2)" % (
        100 * n, _PX_PER_DETAIL, detail)]


def _open(img, k, P, nrm, dist, mo, min_sampling, extra_unseen=None, pitch=1.0, detail=None, fill=math.nan):
    """Sample *img* at the surface points *P* (normals *nrm*) -> picture, obliquity, sampling, flags, u, v."""
    u, v = _project(k, P, dist)
    view = -P / np.linalg.norm(P, axis=-1, keepdims=True)
    cosang = np.sum(nrm * view, axis=-1)
    obl = np.degrees(np.arccos(np.clip(cosang, -1, 1)))
    out, inside = _sample(img, v, u)
    with np.errstate(all="ignore"):
        samp = _px_per_mm(k, P, nrm, dist) * pitch
    flags = np.zeros(P.shape[:-1], np.uint8)
    flags[obl > mo] = 1
    coarse = samp < min_sampling if detail is None else samp / pitch * detail < _PX_PER_DETAIL
    flags[coarse & (flags == 0)] = 2
    unseen = (cosang <= 0) | ~inside | (P[..., 2] <= 0)
    if extra_unseen is not None:
        unseen |= extra_unseen
    flags[unseen] = 3
    if out.ndim == 3:
        out = np.where(unseen[..., None], fill, out)
    else:
        out = np.where(unseen, fill, out)
    return out, obl, samp, flags, u, v


def _phi_range(v, op):
    """The two angles in degrees, checked; a whole turn may be a rounding error more than 360."""
    p0, p1 = (float(x) for x in v)
    if not p1 > p0 or p1 - p0 > 360 + 1e-9:
        raise ValueError("%s: phi_range_deg must increase and span at most 360 degrees" % op)
    return p0, p1


def _seen_along(shape, k, A, d, off, dist):
    """The lengths along ``A + s d + off`` that are in the photo, in one piece -> (s0, s1) or None."""
    def seen(ss):
        P = A + ss[:, None] * d + off
        u, v = _project(k, P, dist)
        return np.nonzero((P[:, 2] > 0) & (u >= 0) & (u <= shape[1] - 1) & (v >= 0) & (v <= shape[0] - 1))[0]
    lo, hi = -6 * float(np.linalg.norm(A)), 6 * float(np.linalg.norm(A))
    ok = seen(np.linspace(lo, hi, 4001))
    if not ok.size or ok[0] == 0 or ok[-1] == 4000:
        # the part lies far along its axis from A, or little of it shows: look evenly in angle, out to any length
        near = (lo if ok.size and ok[0] == 0 else math.inf), (hi if ok.size and ok[-1] == 4000 else -math.inf)
        foot = A + off - ((A + off) @ d) * d
        ss = np.linalg.norm(foot) * np.tan(np.linspace(-math.pi / 2, math.pi / 2, 20003)[1:-1]) - (A + off) @ d
        ok = seen(ss)
        if not ok.size:
            return None
        far = np.linalg.norm(A + off + ss[ok][:, None] * d, axis=1)
        ok = ok[far <= 6 * far.min()]                                   # not on to where the axis vanishes
        lo, hi = min(ss[max(ok[0] - 1, 0)], near[0]), max(ss[min(ok[-1] + 1, ss.size - 1)], near[1])
    for _ in range(3):                                                 # finer each time, one step wider than found
        ss = np.linspace(lo, hi, 4001)
        ok = seen(ss)
        if not ok.size:
            return None
        lo, hi = ss[max(ok[0] - 1, 0)], ss[min(ok[-1] + 1, ss.size - 1)]
    return float(ss[ok[0]]), float(ss[ok[-1]])


def _seen_round(A, d, e1, e2, R, s_range, mo):
    """Degrees round the axis seen at no more than *mo* degrees of obliquity, along the whole of *s_range* (all that is
    seen when nothing is that square to the camera)."""
    ph = np.radians(np.arange(-90.0, 90.01, 0.1))
    n = np.cos(ph)[:, None] * e1 + np.sin(ph)[:, None] * e2
    c = np.full(ph.size, np.inf)
    for s in np.linspace(float(s_range[0]), float(s_range[1]), 5):
        P = A + s * d + R * n
        c = np.minimum(c, -np.sum(P * n, axis=1) / np.linalg.norm(P, axis=1))
    for lim in (math.cos(math.radians(mo)), 0.0):
        ok = np.degrees(ph[c >= lim])
        if ok.size > 1:
            return float(ok[0]), float(ok[-1])
    return -90.0, 90.0


def cylinder_flatten(image, K, axis_point_mm, axis_dir_mm, radius_mm, *, mm_per_px, phi_range_deg=None,
                     s_range_mm=None, dist=None, max_obliquity_deg=70.0, min_sampling=0.5, detail_mm=None,
                     fill=float("nan")):
    """写真に写った円柱のラベルを、1 画素の mm が一定の平らな絵に開く。

    Open the cylinder in *image* flat -> dict. Give the result's ``image`` to the readers of text, bar codes and QR
    codes, to comparison with a good label, or to measuring: 1 px is ``mm_per_px`` everywhere.

    The rows run along ``axis_dir_mm``: the opposite direction gives the picture turned by 180 degrees.
    ``phi_range_deg``: the angles round the axis to open (0 faces the camera, growing to the right in
    the photo when ``axis_dir_mm`` points down it). ``None``: as far as ``max_obliquity_deg``
    allows. ``s_range_mm``: the lengths along the axis from ``axis_point_mm`` (``None``: all that is in the photo along
    the line facing the camera; ``s_range_mm`` of :func:`cylinder_from_edges` is the length its edges cover).
    ``detail_mm``: the narrowest bar or stroke to be read; flag 2 then marks where the photo has fewer than 2 pixels
    across it, whatever ``mm_per_px`` is. ``fill``: the value where nothing was seen (default NaN; the readers of bar
    codes and text refuse NaN, so give a grey value when the range goes past what is seen).
    A uint8 or uint16 photo gives a flat picture from 0 (black) to 1 (255 or 65535), ``fill`` too; a float photo keeps its values.
    ``photo_px_per_mm`` is how finely the photo saw each place, in its worst direction. Returns ``image`` (rows: along the axis, columns: round it), ``s_mm``,
    ``arc_mm``, ``obliquity_deg``, ``image_px_per_flat_px``, ``flags``, ``mm_per_px``, ``image_rc`` (where each flat pixel came
    from), ``radius_mm``, ``notes`` and ``checked``.

    呼び出し例 / call example::

        import numpy as np
        import labelflatten
        K = [[1500, 0, 320], [0, 1500, 240], [0, 0, 1]]
        photo = np.random.default_rng(0).random((480, 640))
        flat = labelflatten.cylinder_flatten(photo, K, (0, 0, 260), (0, 1, 0), 30.0, mm_per_px=0.2, detail_mm=0.4)
        assert flat["image"].shape == flat["flags"].shape
    """
    op = "cylinder_flatten"
    img = _image(image, op)
    k = _K(K, op)
    A = _vec3(axis_point_mm, "axis_point_mm", op)
    d0 = _vec3(axis_dir_mm, "axis_dir_mm", op)
    R = _pos(radius_mm, "radius_mm", op)
    pitch = _pos(mm_per_px, "mm_per_px", op)
    mo, detail, fill = _limits(max_obliquity_deg, detail_mm, fill, op, image)
    dist = _dist(dist, op)
    try:
        d, e1, e2 = _frame(A, d0)
    except ValueError as e:
        raise ValueError("%s: %s" % (op, e)) from None
    if s_range_mm is None:
        s_range_mm = _seen_along(img.shape, k, A, d, R * e1, dist)
        if s_range_mm is None:
            raise ValueError("%s: the cylinder is not in the photo (its line facing the camera projects outside it)" % op)
    if phi_range_deg is None:
        phi_range_deg = _seen_round(A, d, e1, e2, R, s_range_mm, mo)
    p0, p1 = (math.radians(v) for v in _phi_range(phi_range_deg, op))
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
    out, obl, samp, flags, u, v = _open(img, k, P, nrm, dist, mo, min_sampling, None, pitch, detail, fill)
    vis = flags != 3
    if not vis.any():
        have = _seen_along(img.shape, k, A, d, R * e1, dist)
        raise ValueError("%s: nothing of s_range_mm %.6g to %.6g and phi_range_deg %.6g to %.6g is seen in the photo; s counts from "
                         "axis_point_mm, and %s" % (op, s0, s1, math.degrees(p0), math.degrees(p1),
                                                    "the photo shows none of the line facing the camera" if have is None else
                                                    "the photo shows %.1f to %.1f mm" % have))
    notes = []
    rows = ss[vis.any(axis=1)]
    if rows.size < 0.98 * ss.size:
        notes.append("%.0f %% of s_range_mm is not in the photo; it shows %.1f to %.1f mm of it (s counts from axis_point_mm)"
                     % (100 * (1 - rows.size / ss.size), rows[0], rows[-1]))
    a = obl[vis]
    notes.append("seen from %.0f to %.0f degrees round the axis; past %g degrees of obliquity (%.0f %% of what is "
                 "seen) the surface is foreshortened more than %.1f times and the flat picture there is blurred "
                 "across" % (math.degrees(phi[vis.any(axis=0)].min()), math.degrees(phi[vis.any(axis=0)].max()),
                             mo, 100 * float(np.mean(a > mo)), 1 / math.cos(math.radians(mo))))
    notes += _detail_note(samp, flags, pitch, detail, mo)
    if dist is None:
        notes.append("no lens distortion given: lengths near the photo's corners are off by what the lens bends")
    return {"image": out, "s_mm": ss, "arc_mm": arc, "obliquity_deg": obl, "image_px_per_flat_px": samp,
            "photo_px_per_mm": samp / pitch, "flags": flags, "image_rc": np.stack([v, u]), "radius_mm": R, "mm_per_px": pitch, "notes": notes,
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
    if ax[0] + ax[1] < 0:
        ax = -ax                                                    # down or right, as cylinder_from_edges
    nx = np.array([-ax[1], ax[0]])                                  # across: to the right when ax runs down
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
    ``dist`` applied by iterating the inverse) and meet the near side of the cylinder. The photo has the label's own
    values, an integer label's too, and ``background`` is one of them."""
    op = "cylinder_label_render"
    lab = _image(label, op, unit=False)
    k = _K(K, op)
    A = _vec3(axis_point_mm, "axis_point_mm", op)
    d, e1, e2 = _frame(A, _vec3(axis_dir_mm, "axis_dir_mm", op))
    R = _pos(radius_mm, "radius_mm", op)
    lp = _pos(label_mm_per_px, "label_mm_per_px", op)
    dist = _dist(dist, op)
    H, W = (int(v) for v in shape)
    vv, uu = np.mgrid[0:H, 0:W].astype(np.float64)
    y = (vv - k[1, 2]) / k[1, 1]
    x = (uu - k[0, 2] - k[0, 1] * y) / k[0, 0]
    if dist is not None:
        x, y = (np.nan_to_num(v, nan=1e6) for v in _unbend(x, y, dist))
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


def _rays(points, k, dist, op="labelflatten"):
    """(n, 2) photo points (row, col) -> (n, 3) rays with z = 1, the lens distortion taken out."""
    q = np.column_stack([points[:, 1], points[:, 0], np.ones(len(points))]) @ np.linalg.inv(k).T
    if dist is not None:
        x, y = _unbend(q[:, 0], q[:, 1], dist)
        if not (np.all(np.isfinite(x)) and np.all(np.isfinite(y))):
            raise ValueError("%s: the lens distortion cannot be taken out of %d of the points: they lie beyond the radius "
                             "where these coefficients hold" % (op, int(np.sum(~np.isfinite(x) | ~np.isfinite(y)))))
        q = np.column_stack([x, y, np.ones(len(x))])
    return q


def _rim(points, op):
    pts = np.asarray(points, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < 6 or not np.all(np.isfinite(pts)):
        raise ValueError("%s: rim_points must be 6 or more finite (row, col) points (got shape %s)" % (op, pts.shape))
    return pts


def rim_circle_pose(rim_points, K, radius_mm, *, axis_point_mm, axis_dir_mm, dist=None, iters=50):
    """Where a circular rim of known radius sits, from points along its picture (an ellipse) -> dict
    (``center_mm``, ``normal``: unit, the side of ``axis_dir_mm``; ``rms_mm``: how far the points' rays miss the
    circle, in its plane; ``center_sd_mm`` and ``normal_sd_deg``: how well the points' scatter fixes them, one standard
    deviation; ``n_points``; ``notes``). Read the two uncertainties and not ``rms_mm``: a short arc fits many circles well, and
    one far from the right one leaves as little. ``axis_point_mm`` and ``axis_dir_mm`` (from :func:`cylinder_from_edges`)
    start the fit and pick which of the two circles that fit an ellipse is meant. Points are (row, col)."""
    op = "rim_circle_pose"
    k = _K(K, op)
    R = _pos(radius_mm, "radius_mm", op)
    pts = _rim(rim_points, op)
    A = _vec3(axis_point_mm, "axis_point_mm", op)
    d = _vec3(axis_dir_mm, "axis_dir_mm", op)
    d = d / np.linalg.norm(d)
    dist = _dist(dist, op)
    rays = _rays(pts, k, dist, op)
    C, n, res, cov, _ = min((_fit_circle(rays, R, c0, n0, iters) for c0, n0 in _circles_of(rays, R, A, d)),
                        key=lambda f: -abs(float(f[1] @ d)))
    n = -n if n @ d < 0 else n
    return _rim_result(C, n, res, cov, R)


def _rim_result(C, n, res, cov, R):
    """The dict of :func:`rim_circle_pose` from a fit of :func:`_fit_circle`."""
    csd, nsd = math.sqrt(float(np.trace(cov[:3, :3]))), math.degrees(math.sqrt(float(np.trace(cov[3:, 3:]))))
    notes = []
    if csd > 0.05 * R or nsd > 1.0:
        notes.append("the points fix the rim only so well: its centre to %.2g mm and its normal to %.2g degrees (one standard deviation; "
                     "with a short arc the error can be three times that): give points along more of the rim" % (csd, nsd))
    return {"center_mm": C, "normal": n, "rms_mm": float(np.sqrt(np.mean(res ** 2))), "center_sd_mm": csd, "normal_sd_deg": nsd,
            "n_points": len(res), "notes": notes}


def _circles_of(r, R, X, d):
    """The two circles of radius *R* whose picture is the ellipse through the rays *r* (z = 1) -> [(centre, normal)],
    from the ellipse fitted to them (Halir and Flusser 1998) and the axes of the cone it makes with the camera. When
    the points are no ellipse: the point of the axis (X, d) whose picture is nearest their middle."""
    m, w = r[:, :2].mean(0), float(np.std(r[:, :2])) or 1.0
    x, y = ((r[:, :2] - m) / w).T
    D1, D2 = np.column_stack([x * x, x * y, y * y]), np.column_stack([x, y, np.ones_like(x)])
    out = []
    try:
        T = -np.linalg.solve(D2.T @ D2, D2.T @ D1)
        M = np.linalg.solve(np.array([[0, 0, 2.0], [0, -1, 0], [2, 0, 0]]), D1.T @ D1 + D1.T @ D2 @ T)
        ev = np.linalg.eig(M)[1].real
        a1 = ev[:, int(np.argmax(4 * ev[0] * ev[2] - ev[1] ** 2))]
        a, b, c, e, f, g = np.concatenate([a1, T @ a1])
        N = np.array([[1 / w, 0, -m[0] / w], [0, 1 / w, -m[1] / w], [0, 0, 1]])
        S = N.T @ np.array([[a, b / 2, e / 2], [b / 2, c, f / 2], [e / 2, f / 2, g]]) @ N
        lam, V = np.linalg.eigh(S)
        if np.sum(lam > 0) == 1:
            lam, V = -lam[::-1], V[:, ::-1]
        if 4 * a * c - b * b > 0 and np.sum(lam > 0) == 2:              # eigh: lam[0] < 0 < lam[1] <= lam[2]
            l3, l2, l1 = lam
            v3, v1 = V[:, 0], V[:, 2]
            q, h = math.sqrt((l2 - l3) / (l1 - l3)), math.sqrt((l1 - l2) / (l1 - l3))
            z0 = l2 * R / math.sqrt(-l1 * l3)
            for sg in (1.0, -1.0):
                C = z0 * (sg * l3 / l2 * h * v1 - l1 / l2 * q * v3)
                n = sg * h * v1 - q * v3
                out.append((C, n) if C[2] > 0 else (-C, n))
    except np.linalg.LinAlgError:
        pass
    if out:
        return out
    ts = np.linspace(-20 * R, 20 * R, 801)
    P = X + ts[:, None] * d
    with np.errstate(divide="ignore", invalid="ignore"):
        off = np.where(P[:, 2] > 0, np.hypot(P[:, 0] / P[:, 2] - m[0], P[:, 1] / P[:, 2] - m[1]), np.inf)
    return [(P[int(np.argmin(off))], d)]


def _fit_circle(r, R, C, d, iters=50):
    """The circle of radius *R* on rays *r* (z = 1), started from centre *C* and normal *d* -> (centre, normal, how far the rays
    miss it in its plane, covariance of the five parameters, the function from parameters to (centre, normal))."""
    def resid(C, n):
        t = (n @ C) / (r @ n)
        X = t[:, None] * r
        return np.linalg.norm(X - C, axis=1) - R

    def unpack(x):
        e1 = np.cross(d, [1.0, 0, 0])
        if np.linalg.norm(e1) < 0.1:
            e1 = np.cross(d, [0, 1.0, 0])
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(d, e1)
        n = d + x[3] * e1 + x[4] * e2
        return C + x[:3], n / np.linalg.norm(n)

    x = np.zeros(5)
    lam = 1e-3
    f0 = resid(*unpack(x))
    for _ in range(iters):
        J = np.empty((len(r), 5))
        for j in range(5):
            h = np.zeros(5)
            h[j] = 1e-6 * (R if j < 3 else 1.0)
            J[:, j] = (resid(*unpack(x + h)) - f0) / h[j]
        g = J.T @ f0
        Hm = J.T @ J
        step = np.linalg.solve(Hm + lam * np.diag(np.diag(Hm) + 1e-12), -g)
        f1 = resid(*unpack(x + step))
        if f1 @ f1 < f0 @ f0:
            x, f0, lam = x + step, f1, lam / 3
            if np.linalg.norm(step[:3]) < 1e-9 * R and np.linalg.norm(step[3:]) < 1e-10:
                break
        else:
            lam *= 10
    J = np.empty((len(r), 5))
    for j in range(5):
        h = np.zeros(5)
        h[j] = 1e-6 * (R if j < 3 else 1.0)
        J[:, j] = (resid(*unpack(x + h)) - f0) / h[j]
    cov = np.linalg.pinv(J.T @ J) * float(f0 @ f0) / max(len(r) - 5, 1)
    Cf, n = unpack(x)
    return Cf, n, f0, cov, lambda dx: unpack(x + dx)


def _tan_half_angle(m, C, a, R):
    """tan of the half angle of the cone with rim (C, a, R) that the plane with normal *m* through the camera touches."""
    if m @ C < 0:
        m = -m
    return R * float(m @ a) / float(m @ C)


def _off_circle_px(rays, C, n, R, k):
    """How far the points miss the picture of the circle, photo pixels rms (across the picture, so a rim seen nearly
    edge-on does not look bad)."""
    _, e1, e2 = _frame(C, n)
    ph = np.linspace(0, 2 * math.pi, 721)
    P = C + R * (np.cos(ph)[:, None] * e1 + np.sin(ph)[:, None] * e2)
    scale = np.array([k[0, 0], k[1, 1]])
    c = P[:, :2] / P[:, 2:] * scale
    p = rays[:, :2] * scale
    a, b = c[:-1], np.diff(c, axis=0)
    t = np.clip(np.sum((p[:, None] - a) * b, -1) / np.maximum(np.sum(b * b, -1), 1e-300), 0, 1)
    d2 = np.sum((p[:, None] - a - t[..., None] * b) ** 2, -1).min(1)
    return math.sqrt(float(np.sum(d2)) / max(len(p) - 5, 1))


def _oval_as_cone(C, a, R, rays, pct=1.0):
    """What a true cylinder (C, a, R) reads when its rim is an ellipse *pct* % longer one way than the other, with the rim
    points where *rays* have them -> (half angle, difference between the two edges' half angles), degrees, each at its worst
    direction of the long way."""
    _, e1, e2 = _frame(C, a)
    X = (a @ C / (rays @ a))[:, None] * rays - C
    ps = np.arctan2(X @ e2, X @ e1)
    c = R / float(np.linalg.norm(C - (C @ a) * a))
    normals = [c * e1 + sg * math.sqrt(max(1 - c * c, 0.0)) * e2 for sg in (1.0, -1.0)]
    got = []
    q = 1 + 0.01 * pct
    ths = np.radians(np.arange(0.0, 180.0, 22.5))
    for th in ths:
        rr = R / np.sqrt(np.cos(ps - th) ** 2 / q + np.sin(ps - th) ** 2 * q)
        P = C + rr[:, None] * (np.cos(ps)[:, None] * e1 + np.sin(ps)[:, None] * e2)
        C1, a1, *_ = _fit_circle(P / P[:, 2:], R, C, a)
        a1 = a1 if a1 @ a > 0 else -a1
        t = [math.degrees(math.atan(_tan_half_angle(m, C1, a1, R))) for m in normals]
        got.append(((t[0] + t[1]) / 2, t[0] - t[1]))
    # it goes as the double angle of the long way: the top of that wave, which lies between the ways tried
    got = np.array(got)
    wave = np.exp(2j * ths) @ got / (len(ths) / 2)
    worst = np.maximum(np.abs(got).max(0), np.abs(got.mean(0)) + np.abs(wave))
    return float(worst[0]), float(worst[1])


def _rim_two_ways(rays, R, X, d, Q, k):
    """The rim's circle fitted both ways an ellipse can be a circle (tipped towards the camera or away), the likelier
    first -> list of (fit, turned) with fit from :func:`_fit_circle` and *turned* the sign that makes its normal run
    the way of *d* in the photo; and whether the order is sure.

    Which one is right: a rim whose points go all the way round is seen whole, so the part lies behind it. Otherwise
    the smaller misfit, when clearly smaller, and then the one nearer the edges' axis (right for a cylinder)."""
    fits = [f for f in (_fit_circle(rays, R, c0, n0) for c0, n0 in _circles_of(rays, R, X, d)) if f[0][2] > 0]
    if not fits:
        raise ValueError("surface_from_edges: the rim's points fit no circle of this radius in front of the camera")
    fits.sort(key=lambda f: -abs(float(f[1] @ d)))
    if len(fits) == 2 and abs(fits[0][1] @ fits[1][1]) > 1 - 1e-6:
        fits = fits[:1]
    first = fits[0]
    fits = [(f, 1.0 if _run(f[1], f[0], k) @ _run(d, f[0], k) >= 0 else -1.0) for f in fits]
    if len(fits) == 1:
        return fits, True

    def behind(f, turn):
        """cos of the angle between the way from the rim into the part and the line of sight."""
        a = turn * f[1]
        into = math.copysign(1.0, float(np.mean(_edge_lengths(Q, f[0], a, R))))
        return into * float(a @ f[0]) / float(np.linalg.norm(f[0]))

    C, n = first[0], first[1]
    _, e1, e2 = _frame(C, n)
    P = (n @ C / (rays @ n))[:, None] * rays - C
    ps = np.sort(np.arctan2(P @ e2, P @ e1))
    whole = max(float(np.max(np.diff(ps))), float(ps[0] + 2 * math.pi - ps[-1])) < math.radians(120)
    b = [behind(*f) for f in fits]
    if whole and (b[0] > 0) != (b[1] > 0):
        return (fits if b[0] > 0 else fits[::-1]), True
    e = [float(f[0][2] @ f[0][2]) for f in fits]
    dof = max(len(rays) - 5, 1)
    if max(e) > min(e) * (1 + 12.0 / dof):
        return (fits if e[0] < e[1] else fits[::-1]), True
    return fits, False


#: a half angle (degrees) that must be ruled out before a part is called a cylinder: it makes lengths 0.5 % off 10 mm along a
#: radius of 33 mm
_CONE_MATTERS = 1.0


def surface_from_edges(edge_lines, K, radius_mm, *, rim_points=None, dist=None, cone_sd=3.0,
                       min_half_angle_deg=0.1, max_rim_oval_pct=4.0, label_down=None):
    """写真の左右の縁と口の円から、円柱か円すい(コップ)かを見分け、軸と半角を求める。

    A cylinder, or a cone, from the two outline edges and, when given, points along one circular rim of radius
    ``radius_mm`` -> dict.

    Without ``rim_points`` this is :func:`cylinder_from_edges`, and the notes say what one view cannot tell: a cone
    has straight outline edges too, and the radius sets every length. With them, the rim fixes the axis, and each
    edge's plane (through the camera) gives the half angle: a plane tangent to a cone holds its apex, so
    ``tan(alpha) = R (m . a) / (m . C)`` for the edge plane's normal ``m`` (turned so that ``m . C > 0``), the rim's centre ``C`` and the axis ``a``.
    An ellipse is the picture of two circles, tipped towards the camera or away. Points all the way round a rim mean it
    is seen whole, so the part lies behind it; with points along a part of it only, a note says when both fit.
    The two edges give two values; their spread from leaving each edge point out in turn is the uncertainty.
    Returns ``kind`` (``cylinder``, ``cone`` or ``unsure``), ``half_angle_deg`` (positive when the radius grows
    along ``axis_dir_mm``), ``half_angle_sd_deg``, ``axis_point_mm`` (at the rim with a rim; the axis itself
    is the edges' unless it is a cone), ``axis_dir_mm``,
    ``apex_mm`` and ``opening_dir`` (the way the radius grows; give both to :func:`cone_flatten`; cone only),
    ``rim`` (the rim fit), ``notes``. ``kind`` is ``cone`` when the half angle is more than
    ``cone_sd`` uncertainties from 0 and the two edges agree, ``unsure`` when they do not agree, when a cone of 1 degree or more is as
    likely as a cylinder (little of the rim seen), or when the
    rim fits a circle worse (``rim_rms_px``) than 1 px and three times the edges' scatter (``edge_rms_px``).
    A rim out of round looks like a tilted circle, so a cylinder with an oval rim and a slight cone give the same
    picture. ``oval_equivalent_pct`` is how much longer one way than the other a cylinder's rim would have to be to give
    this half angle (with the rim seen 24, 35 or 45 degrees from above, 1 % reads as 0.03, 0.06 or 0.1 degrees). Below
    ``max_rim_oval_pct`` the answer is ``unsure`` (under ``min_half_angle_deg``, where it hardly matters,
    ``cylinder``), with a note. ``s_range_mm`` is the length the edges cover, from the rim's centre. ``label_down`` as in :func:`cylinder_from_edges`.

    呼び出し例 / call example::

        import labelflatten
        K = [[3000, 0, 800], [0, 3000, 600], [0, 0, 1]]
        edges = [(200, 401, 1000, 401), (200, 1199, 1000, 1199)]
        part = labelflatten.surface_from_edges(edges, K, 33.0)       # no rim given: a cylinder, with a note
        assert part["kind"] == "cylinder"
    """
    op = "surface_from_edges"
    cy = cylinder_from_edges(edge_lines, K, radius_mm, dist=dist, label_down=label_down)
    notes = list(cy["notes"])
    notes.append("the radius sets the scale: a radius x %% off makes every length x %% off, and nothing in one photo "
                 "shows it; check one known length on the part")
    if rim_points is None:
        notes.append("a cone's outline edges are straight too, so from the edges alone a slight cone (1 degree half "
                     "angle makes lengths about 1 % off) cannot be told from a cylinder; give points along a rim to "
                     "check")
        out = dict(cy)
        out.update({"kind": "cylinder", "half_angle_deg": float("nan"), "half_angle_sd_deg": float("nan"),
                    "apex_mm": None, "rim": None, "notes": notes})
        return out
    k = _K(K, op)
    R = _pos(radius_mm, "radius_mm", op)
    dist = _dist(dist, op)
    rim_rays = _rays(_rim(rim_points, op), k, dist, op)
    Q, _, edge_px, corr = _edges(edge_lines, k, dist, op)
    fits, sure = _rim_two_ways(rim_rays, R, cy["axis_point_mm"], cy["axis_dir_mm"], Q, k)
    (C, a, res, cov, at), turn = fits[0]
    rim = _rim_result(C, turn * a, res, cov, R)
    # how well the rim and the edges fit, in photo pixels: an oval rim fits worse than the edges' scatter explains
    rim_px = _off_circle_px(rim_rays, C, a, R, k)
    edge_rms = float(np.mean(edge_px))
    a = turn * a

    def alphas_of(normals, C_, a_):
        return np.array([math.degrees(math.atan(_tan_half_angle(m, C_, a_, R))) for m in normals])

    normals = [_plane_normal(q) for q in Q]
    alphas = alphas_of(normals, C, a)
    al, spread = float(alphas.mean()), abs(float(alphas[0] - alphas[1]))
    # uncertainty: the edges (one point left out at a time) and the rim (from its fit), for the mean and the difference
    var = np.zeros(2)
    for e in (0, 1):
        n_ = len(Q[e])
        if n_ < 4:
            var += np.nan
            continue
        jk = alphas_of(_normals_left_out(Q[e]), C, a)
        n_ = len(jk)
        v_ = corr ** 2 * (n_ - 1) / n_ * float(np.sum((jk - jk.mean()) ** 2))
        var += (0.25 * v_, v_)
    G = np.empty((2, 5))
    for j in range(5):
        h = np.zeros(5)
        h[j] = 1e-5 * (R if j < 3 else 1.0)
        Ch, ah = at(h)
        g = (alphas_of(normals, Ch, turn * ah) - alphas) / h[j]
        G[:, j] = g.mean(), g[0] - g[1]
    var += np.einsum("ij,jk,ik->i", G, cov, G)
    sd, sd_spread = (float(v) for v in np.sqrt(var))
    # the cylinder that the edges give, with its rim there: what do the ovals that are allowed read, themselves and not 1 %
    # times their size?
    ac, Xc = cy["axis_dir_mm"], cy["axis_point_mm"]
    Cc = Xc + ((C - Xc) @ ac) * ac
    per_pct, _ = _oval_as_cone(Cc, ac, R, rim_rays)
    oval_al, oval_spread = _oval_as_cone(Cc, ac, R, rim_rays, max_rim_oval_pct) if max_rim_oval_pct > 0 else (0.0, 0.0)
    oval_eq = abs(al) / per_pct if per_pct > 0 else math.inf
    if max_rim_oval_pct > 1 and 0 < oval_eq < math.inf:        # not quite proportional
        grow = (oval_al / max_rim_oval_pct - per_pct) / (max_rim_oval_pct - 1)
        oval_eq = abs(al) / (per_pct + grow * (min(oval_eq, 2 * max_rim_oval_pct) - 1))
    rim_bad = rim_px > max(1.0, 3 * edge_rms) if edge_rms == edge_rms else rim_px > 1.0
    if rim_bad:
        kind = "unsure"
        notes.append("the rim's points miss a circle of radius %g mm by %.2f px rms where the edges scatter %.2f px: "
                     "the rim is not round, not at that radius, or partly hidden, so the half angle (%.3f degrees) "
                     "cannot be trusted" % (R, rim_px, edge_rms, al))
    elif sd != sd:
        kind = "unsure"
        notes.append("give 4 or more points along each edge for the half angle's uncertainty")
    elif spread > max(cone_sd * sd_spread, 0.05) + oval_spread:
        kind = "unsure"
        notes.append("the two edges give half angles %.2f and %.2f degrees, further apart than their uncertainty "
                     "(%.2f) and a rim %g %% out of round explain: the rim or an edge is off, or the part is not a "
                     "surface of revolution" % (alphas[0], alphas[1], sd_spread, max_rim_oval_pct))
    elif abs(al) <= cone_sd * sd:
        kind = "cylinder"
        if abs(al) + cone_sd * sd > _CONE_MATTERS:
            kind = "unsure"
            notes.append("the half angle, %.2f +- %.2f degrees, is not told from 0, but a cone of up to %.1f degrees fits as well: give "
                         "points along more of the rim, more of them, or longer edges" % (al, sd, abs(al) + cone_sd * sd))
    elif abs(al) < min_half_angle_deg:
        kind = "cylinder"
        notes.append("the half angle %.3f degrees is beyond the noise but under %g degrees, and a cylinder whose rim is "
                     "%.1f %% longer one way than the other gives the same picture: taken as a cylinder"
                     % (al, min_half_angle_deg, oval_eq))
    elif abs(al) - cone_sd * sd < oval_al * 1.02:
        kind = "unsure"
        notes.append("a cone of %.2f degrees, or a cylinder whose rim is %.1f %% longer one way than the other: from "
                     "here the two give the same picture. If the rim is known to be rounder than that, give "
                     "max_rim_oval_pct below %.1f and it is a cone; if it is a cylinder, use cylinder_from_edges"
                     % (al, oval_eq, oval_eq))
    else:
        kind = "cone"
    if kind != "unsure" and len(fits) == 2:
        (C2, a2, *_), turn2 = fits[1]
        al2 = float(np.mean(alphas_of(normals, C2, turn2 * a2)))
        if abs(al) >= min_half_angle_deg and abs(al2) <= max(cone_sd * sd, min_half_angle_deg):
            kind = "unsure"
            notes.append("a cone of %.2f degrees seen into its rim, or a cylinder whose far rim is seen whole (glass): "
                         "the two give the same picture" % al)
        elif not sure and abs(al2 - al) > max(cone_sd * sd, min_half_angle_deg):
            notes.append("the rim's points also fit a rim tipped the other way, and then the part is a cone of %.2f "
                         "degrees: give points all the way round a rim that is seen whole" % al2)
            if kind == "cone":
                kind = "unsure"
    if kind != "cone":
        # the edges fix a cylinder's axis, and an oval rim does not tip it; the origin stays at the rim
        a = cy["axis_dir_mm"]
        C = cy["axis_point_mm"] + ((C - cy["axis_point_mm"]) @ a) * a
    apex = None
    if kind == "cone":
        apex = C - (R / math.tan(math.radians(al))) * a
        notes.append("a cone, half angle %.2f +- %.2f degrees: open it with cone_flatten (apex_mm, opening_dir); taken as a cylinder its "
                     "lengths would be off by about %.1f %% per 10 mm along the axis. A rim longer one way than the "
                     "other by 1 %% moves the half angle by up to %.2f degrees from this view"
                     % (al, sd, 100 * math.tan(math.radians(abs(al))) * 10 / R, per_pct))
    return {"kind": kind, "half_angle_deg": al, "half_angle_sd_deg": sd, "edge_half_angles_deg": [float(v) for v in alphas],
            "oval_equivalent_pct": oval_eq, "position_sd_mm": cy["position_sd_mm"],
            "s_range_mm": tuple(sorted(_edge_lengths(Q, C, a, R, math.tan(math.radians(al)) if kind == "cone" else 0.0))[g] for g in (0, -1)),
            "rim_rms_px": rim_px, "edge_rms_px": edge_rms,
            "axis_point_mm": C, "axis_dir_mm": a, "apex_mm": apex, "radius_mm": R, "rim": rim,
            "opening_dir": (a if al >= 0 else -a) if kind == "cone" else None,
            "distance_mm": float(np.linalg.norm(C)), "notes": notes}


def cone_flatten(image, K, apex_mm, axis_dir_mm, half_angle_deg, *, mm_per_px, slant_range_mm, phi_range_deg=(-90.0,
                 90.0), dist=None, max_obliquity_deg=70.0, min_sampling=0.5, detail_mm=None, fill=float("nan"),
                 label_down=None):
    """写真に写った円すい(コップ・漏斗)のラベルを、伸び縮みのない扇形の平らな絵に開く。

    Open a cone's surface into its true flat shape (a sector of a ring), as a label printed flat and wrapped round
    a cup lies -> dict like :func:`cylinder_flatten`.

    The flat picture has the apex at the origin; ``x`` across, ``y`` along the line facing the camera
    (``phi`` 0), both ``mm_per_px``. It is not mirrored, and upright when the label is upright in the photo (or runs down
    along ``label_down``, (rows, columns), as in :func:`cylinder_from_edges`): for a cone that opens upwards in the photo (a
    cup) the apex is below and ``y_mm`` is negative. ``slant_range_mm``: (near, far) distance from the apex along the surface.
    ``axis_dir_mm`` points from the apex into the cone (the way the radius grows). Pixels outside the sector are
    flag 3. ``detail_mm``, ``fill`` and the values of a uint8 or uint16 photo as in :func:`cylinder_flatten`. Also returns ``rho_mm`` (distance from the apex on the surface) and ``phi_deg`` per pixel.

    呼び出し例 / call example::

        import numpy as np
        import labelflatten
        K = [[1500, 0, 320], [0, 1500, 240], [0, 0, 1]]
        photo = np.random.default_rng(0).random((480, 640))
        flat = labelflatten.cone_flatten(photo, K, (0, 250, 260), (0, -1, 0), 7.0, mm_per_px=0.3, slant_range_mm=(230, 270))
        assert (flat["flags"] == 0).any()
    """
    op = "cone_flatten"
    img = _image(image, op)
    k = _K(K, op)
    V = _vec3(apex_mm, "apex_mm", op)
    al = float(half_angle_deg)
    if not 0 < abs(al) < 80:
        raise ValueError("%s: half_angle_deg must be between 0 and 80 (a cylinder: use cylinder_flatten)" % op)
    al = abs(math.radians(al))
    pitch = _pos(mm_per_px, "mm_per_px", op)
    mo, detail, fill = _limits(max_obliquity_deg, detail_mm, fill, op, image)
    r0, r1 = (float(v) for v in slant_range_mm)
    if not 0 <= r0 < r1:
        raise ValueError("%s: slant_range_mm must be (near, far) with 0 <= near < far" % op)
    dist = _dist(dist, op)
    a = _vec3(axis_dir_mm, "axis_dir_mm", op)
    a = a / np.linalg.norm(a)
    try:
        _, e1, e2 = _frame(V + r1 * math.cos(al) * a, a)
    except ValueError as e:
        raise ValueError("%s: %s" % (op, e)) from None
    face = V + 0.5 * (r0 + r1) * (math.cos(al) * a + math.sin(al) * e1)   # the middle of the line facing the camera
    label_down = _label_down(label_down, op)
    way = _way_note(a, face, k, label_down, op)
    up = 1.0 if _down(a, face, k, label_down) @ a > 0 else -1.0                              # -1: the cone opens up the photo
    e2 = up * e2                                                        # to the right in the photo
    p0, p1 = _phi_range(phi_range_deg, op)
    # 330 to 390 degrees are -30 to 30, the same upright picture; a middle of exactly half a turn is always +180, never -180
    whole = 360.0 * math.ceil((p0 + p1) / 720 - 0.5 - 1e-9)
    p0, p1 = math.radians(p0 - whole), math.radians(p1 - whole)
    sa = math.sin(al)
    psi0, psi1 = p0 * sa, p1 * sa                                       # the sector's angles in the flat
    corners = [(rr * math.sin(ps), up * rr * math.cos(ps)) for rr in (r0, r1) for ps in np.linspace(psi0, psi1, 33)]
    xs = np.array([c[0] for c in corners])
    ys = np.array([c[1] for c in corners])
    x = np.arange(xs.min(), xs.max() + 1e-9, pitch)
    y = np.arange(ys.min(), ys.max() + 1e-9, pitch)
    if x.size * y.size > 64_000_000:
        raise ValueError("%s: the flat picture would be %d x %d px; raise mm_per_px" % (op, y.size, x.size))
    Y, X = np.meshgrid(y, x, indexing="ij")
    rho = np.hypot(X, Y)
    psi = np.arctan2(X, up * Y)
    psi += 2 * math.pi * np.round((0.5 * (psi0 + psi1) - psi) / (2 * math.pi))      # the turn that the sector lies in
    phi = psi / sa
    out_sector = (rho < r0) | (rho > r1) | (psi < psi0) | (psi > psi1)
    ax = rho * math.cos(al)
    rad = rho * sa
    radial = np.cos(phi)[..., None] * e1 + np.sin(phi)[..., None] * e2
    P = V + ax[..., None] * a + rad[..., None] * radial
    nrm = math.cos(al) * radial - sa * a
    out, obl, samp, flags, u, v = _open(img, k, P, nrm, dist, mo, min_sampling, out_sector, pitch, detail, fill)
    if not np.any(flags != 3):
        raise ValueError("%s: nothing of slant_range_mm %.6g to %.6g and phi_range_deg is seen in the photo; the slant counts from "
                         "the apex" % (op, r0, r1))
    notes = ["a cone's surface opens flat with no stretch: lengths and angles on the flat picture are the surface's"] + way
    notes += _detail_note(samp, flags, pitch, detail, mo)
    if dist is None:
        notes.append("no lens distortion given: lengths near the photo's corners are off by what the lens bends")
    return {"image": out, "x_mm": x, "y_mm": y, "rho_mm": rho, "phi_deg": np.degrees(phi) + whole, "obliquity_deg": obl,
            "image_px_per_flat_px": samp, "photo_px_per_mm": samp / pitch, "flags": flags,
            "image_rc": np.stack([v, u]), "notes": notes,
            "checked": ["cone with half angle %.3f degrees, %g mm per flat pixel" % (math.degrees(al), pitch)]}


def _box_mean(a, m, h):
    """Mean of *a* over the (2 h + 1) square around each pixel, of the pixels in mask *m* only."""
    def total(x):
        c = np.zeros((x.shape[0] + 2 * h + 1, x.shape[1] + 2 * h + 1))
        c[1:, 1:] = np.pad(x, h).cumsum(0).cumsum(1)
        w = 2 * h + 1
        return c[w:, w:] - c[:-w, w:] - c[w:, :-w] + c[:-w, :-w]
    return total(a * m) / np.maximum(total(m.astype(float)), 1.0)


def _shift(a, b, ma, mb, most):
    """How far *b* lies from *a* (rows, columns; b(x) = a(x - shift)) from the normalised correlation over the shared
    part, each shift judged by the pixels both have -> (row, column, correlation, why not or None). Brightness and
    contrast do not matter. The row is None when the print is the same all along the rows (bars)."""
    h = 8
    xa, xb = (np.where(m, x - _box_mean(np.where(m, x, 0.0), m, h), 0.0) for x, m in ((a, ma), (b, mb)))
    ny, nx = (int(2 ** math.ceil(math.log2(n + q + 1))) for n, q in zip(a.shape, most))
    F = [np.fft.rfft2(v, (ny, nx)) for v in (xa, xb, ma.astype(float), mb.astype(float), xa * xa, xb * xb)]

    def corr(p, q):
        c = np.fft.irfft2(np.conj(F[p]) * F[q], (ny, nx))
        r, k = np.arange(-most[0], most[0] + 1), np.arange(-most[1], most[1] + 1)
        return c[np.ix_(r % ny, k % nx)]
    n = corr(2, 3)
    ea, eb = corr(4, 3), corr(2, 5)
    level = max(float(np.mean(np.abs(a[ma]))), float(np.mean(np.abs(b[mb]))), 1e-300)
    floor = (1e-6 * level) ** 2 * float(ma.sum())
    ok = (n > 0.25 * n.max()) & (ea > floor) & (eb > floor)
    z = np.where(ok, corr(0, 1) / np.sqrt(np.where(ok, ea * eb, 1.0)), -1.0)
    i, j = np.unravel_index(int(np.argmax(z)), z.shape)
    best = float(z[i, j])
    sub = []
    for v, t in ((z[:, j], i), (z[i], j)):
        d = 0.0
        if 0 < t < v.size - 1 and min(v[t - 1], v[t + 1]) > -1:
            q = v[t - 1] - 2 * v[t] + v[t + 1]
            d = 0.5 * (v[t - 1] - v[t + 1]) / q if q < 0 else 0.0
        sub.append(t + d)
    ds, da = sub[0] - most[0], sub[1] - most[1]
    if best < 0.7:
        return ds, da, best, "nothing to compare: no print there, or the two do not show the same"

    def falls(v, t):
        """Whether the correlation drops within 4 pixels of its top: if not, nothing tells the shift that way."""
        w = v[max(t - 4, 0):t + 5]
        return float(w[w > -1].min()) < 0.95 * best
    along, round_ = falls(z[:, j], i), falls(z[i], j)
    if not round_:
        return ds, da, best, "the print has no edges across the direction round the axis"
    # the best peak elsewhere: a local maximum outside the slope of the first one
    if along:
        p = np.pad(z, 1, constant_values=-1.0)
        top = np.all([z >= p[1 + a_:p.shape[0] - 1 + a_, 1 + b_:p.shape[1] - 1 + b_] for a_ in (-1, 0, 1)
                      for b_ in (-1, 0, 1) if a_ or b_], axis=0)
        top[max(i - 2, 0):i + 3, max(j - 2, 0):j + 3] = False
        peaks = z[top]
    else:
        v = np.pad(z[i], 1, constant_values=-1.0)
        top = (v[1:-1] >= v[:-2]) & (v[1:-1] >= v[2:])
        top[max(j - 2, 0):j + 3] = False
        peaks, ds = z[i][top], None
    if peaks.size and float(peaks.max()) > 0.9 * best:
        return ds, da, best, "the print repeats: several shifts fit"
    if j in (0, z.shape[1] - 1) or along and i in (0, z.shape[0] - 1):
        return ds, da, best, "the shift is past search_deg"
    return ds, da, best, None


def _overlaps(imgs, flg, R, pitch, search_deg, rounded):
    """Each pair of photos that share a good part: how far the second lies from the first there."""
    out = []
    grey = imgs.mean(-1) if imgs.ndim == 4 else imgs
    W = grey.shape[2]
    m_arc = max(2, int(math.ceil(R * math.radians(search_deg) / pitch)))
    for i in range(len(grey)):
        for j in range(i + 1, len(grey)):
            both = (flg[i] == 0) & (flg[j] == 0)
            cols = both.any(0)
            if not cols.any():
                continue
            # the shared parts, each in one piece (two photos opposite each other share two)
            start = int(np.argmin(cols))                                       # a column outside: roll the seam there (0: none)
            c = np.roll(cols, -start)
            edge = np.flatnonzero(np.diff(np.concatenate([[0], c.astype(int), [0]])))
            for c0, c1 in zip(edge[::2], edge[1::2]):
                idx = (np.arange(c0, c1) + start) % W
                a, b, m = grey[i][:, idx], grey[j][:, idx], both[:, idx]
                most = (min(m_arc, a.shape[0] // 3), min(m_arc, a.shape[1] // 3))
                if c1 - c0 < 8 or m.sum() < 100 or min(most) < 1:
                    out.append({"photos": (i, j), "pixels": int(m.sum()), "match": None, "shift_px": None, "shift_mm": None,
                                "turn_off_deg": None, "why_not": "the shared part is only %d x %d px" % (c1 - c0, m.any(1).sum())})
                    continue
                ds, da, best, why = _shift(np.where(m, a, 0.0), np.where(m, b, 0.0), m, m, most)
                da += float(np.mean(rounded[j][idx] - rounded[i][idx]))
                known = why is None
                out.append({"photos": (i, j), "pixels": int(m.sum()), "match": best,
                            "shift_px": (None if ds is None else float(ds), float(da)) if known else None,
                            "shift_mm": (None if ds is None else float(ds * pitch), float(da * pitch)) if known else None,
                            "turn_off_deg": math.degrees(-da * pitch / R) if known else None, "why_not": why})
    return out


def _too_small(p):
    """Whether the part that two photos share is too small to compare."""
    return p["shift_px"] is None and p["why_not"].startswith("the shared part is only")


def _fitting(pairs, max_shift_px):
    """How many overlaps lie on each other round the axis."""
    return sum(p["shift_px"] is not None and abs(p["shift_px"][1]) <= max_shift_px for p in pairs)


def _photos(ii):
    return "photo%s %s" % ("s" if len(ii) > 1 else "", ", ".join(str(i) for i in ii))


def _apart(pairs, n):
    """The photos in groups that checked overlaps connect -> a group number for each."""
    g = list(range(n))
    for p in pairs:
        if p["shift_px"] is not None:
            a, b = (g[i] for i in p["photos"])
            g = [a if v == b else v for v in g]
    return g


def _placed(flats, turns, arc, R, pitch):
    """Each flat picture's columns on the full turn -> pictures, obliquities, flags, and the part of a column rounded off."""
    circ, nb, H = 2 * math.pi * R, len(flats), len(flats[0]["s_mm"])
    imgs = np.full((nb, H, arc.size) + np.shape(flats[0]["image"])[2:], np.nan)
    obls = np.full((nb, H, arc.size), np.inf)
    flg = np.full((nb, H, arc.size), 3, np.uint8)
    rounded = np.zeros((nb, arc.size))                                      # the join takes whole columns
    for i, (f, tdeg) in enumerate(zip(flats, turns)):
        fa = np.asarray(f["arc_mm"])
        a_cam = arc + R * math.radians(float(tdeg))
        a_cam += circ * np.round((0.5 * (fa[0] + fa[-1]) - a_cam) / circ)      # the turn that this picture's angles are in
        j = np.round((a_cam - fa[0]) / pitch).astype(np.int64)
        rounded[i] = j - (a_cam - fa[0]) / pitch
        ok = (j >= 0) & (j < fa.size)
        jj = np.clip(j, 0, fa.size - 1)
        imgs[i][:, ok] = np.asarray(f["image"])[:, jj[ok]]
        obls[i][:, ok] = np.asarray(f["obliquity_deg"])[:, jj[ok]]
        flg[i][:, ok] = np.asarray(f["flags"])[:, jj[ok]]
    return imgs, obls, flg, rounded


def cylinder_stitch(flats, turns_deg, *, max_shift_px=1.5, search_deg=8.0):
    """回転台で回しながら撮った円柱の平らな絵を 1 周につなぎ、重なりのずれを画素で測る。

    Join flat pictures of one cylinder taken as it turned (a turntable) into one turn round -> dict.

    ``flats``: results of :func:`cylinder_flatten` with the same ``s_mm`` and pixel size; ``turns_deg``: how far
    the part had turned when each was taken, positive when the side facing the camera moved the way ``arc_mm`` grows: to the
    right in the photo for an axis that runs down (counter-clockwise seen from the top of an upright part), **up** in the photo
    for a lying part whose axis runs to the right. When only the opposite sign fits, a note says so. Each pixel of
    the full turn takes the photo that saw it least obliquely among those with flag 0 (or, failing that, the
    lowest flag). Returns ``image``, ``arc_mm`` (-pi R .. pi R), ``source`` (which photo, -1 none), ``flags``,
    ``obliquity_deg``, ``overlaps``, ``overlap_rms`` and ``notes``.

    ``overlaps`` checks the turns and the axis: for each two photos that share a part, how far the second's print lies
    from the first's there, by correlation, so contrast and light do not matter: ``shift_px`` and ``shift_mm`` (along
    the axis, round it), ``turn_off_deg`` (how much too large the second photo's turn is, relative to the
    first's), ``match`` (the correlation; None where the shared part is too small) and ``pixels``. A note names every shift above ``max_shift_px``.
    The shift along the axis is None when the print there is bars along it. Where no shift can be told (a shared part of a few pixels, no print there, a print that repeats, a shift past ``search_deg`` round the axis),
    ``shift_px`` is ``None`` and ``why_not`` says so. ``overlap_rms`` is the plain grey difference (None without
    a shared part); it grows with the print's contrast, so it has no limit of its own.
    A wrong turn is read to 0.05 degrees up to 0.9 degrees per column (``mm_per_px`` over the radius) with the axis known; at
    2 degrees per column it can be 0.3 off, and an axis taken from the edges adds its own error (0.1 in the worked example).

    呼び出し例 / call example::

        import numpy as np
        import labelflatten
        K = [[1500, 0, 320], [0, 1500, 240], [0, 0, 1]]
        photo = np.random.default_rng(0).random((480, 640))
        flats = [labelflatten.cylinder_flatten(photo, K, (0, 0, 260), (0, 1, 0), 30.0, mm_per_px=0.5, s_range_mm=(-10, 10))
                 for _ in range(3)]
        label = labelflatten.cylinder_stitch(flats, (0, 120, 240))
        assert label["image"].shape[1] == len(label["arc_mm"])
    """
    op = "cylinder_stitch"
    if isinstance(flats, dict) or not hasattr(flats, "__len__") or len(flats) < 2 or \
            not all(isinstance(f, dict) and "s_mm" in f and "arc_mm" in f for f in flats) or np.shape(turns_deg) != (len(flats),):
        raise ValueError("%s: give a list of 2 or more results of cylinder_flatten and turns_deg, a turn for each" % op)
    s0 = np.asarray(flats[0]["s_mm"])

    def step(f):
        a = np.asarray(f["arc_mm"])
        if a.size < 2 and "mm_per_px" not in f:
            raise ValueError("%s: a flat picture one column wide must carry mm_per_px, as cylinder_flatten returns it" % op)
        return float(a[1] - a[0]) if a.size > 1 else float(f["mm_per_px"])
    pitch = step(flats[0])
    for f in flats:
        if np.asarray(f["s_mm"]).shape != s0.shape or not np.allclose(f["s_mm"], s0) or \
                abs(step(f) - pitch) > 1e-9 * pitch:
            raise ValueError("%s: every flat picture must have the same s_mm and pixel size: open them all with one axis "
                             "(the turntable's, from one photo) and the same s_range_mm and mm_per_px" % op)
    R = float(flats[0]["radius_mm"])
    if any(abs(float(f["radius_mm"]) - R) > 1e-9 * R for f in flats):
        raise ValueError("%s: every flat picture must be of the same radius" % op)
    turns = np.asarray(turns_deg, dtype=np.float64)
    if turns.shape != (len(flats),) or not np.all(np.isfinite(turns)):
        raise ValueError("%s: turns_deg must be one finite angle per flat picture" % op)
    _pos(max_shift_px, "max_shift_px", op), _pos(search_deg, "search_deg", op)
    circ = 2 * math.pi * R
    arc = np.arange(-circ / 2, circ / 2, pitch)
    nb = len(flats)
    imgs, obls, flg, rounded = _placed(flats, turns, arc, R, pitch)
    key = flg.astype(np.float64) * 1000 + np.where(np.isfinite(obls), obls, 999)
    src = np.argmin(key, axis=0)
    take = np.take_along_axis(flg, src[None], 0)[0]
    src = np.where(take == 3, -1, src)
    out = np.take_along_axis(imgs, src.clip(0)[None, ..., None] if imgs.ndim == 4 else src.clip(0)[None], 0)[0]
    if out.ndim == 3:
        out = np.where((src < 0)[..., None], np.nan, out)
    else:
        out = np.where(src < 0, np.nan, out)
    both = (flg == 0).sum(0) >= 2
    diffs = []
    for i in range(nb):
        for j2 in range(i + 1, nb):
            m = (flg[i] == 0) & (flg[j2] == 0)
            if m.any():
                diffs.append(np.nanmean((imgs[i] - imgs[j2])[m].astype(np.float64) ** 2))
    overlap = float(math.sqrt(np.mean(diffs))) if diffs else None
    notes = []
    cover = float(np.mean(src >= 0))
    if cover < 0.999:
        notes.append("%.0f %% of the turn was seen by no photo" % (100 * (1 - cover)))
    if not both.any():
        notes.append("no two photos see the same part with flag 0: the turns and the axis cannot be checked")
    pairs = _overlaps(np.nan_to_num(imgs), flg, R, pitch, float(search_deg), rounded)
    for p in pairs:
        if p["shift_px"] is not None and math.hypot(p["shift_px"][0] or 0.0, p["shift_px"][1]) > max_shift_px:
            notes.append("photos %d and %d do not lie on each other: %s and %.1f px round it (%.2f mm): the second turn is "
                         "%.2f degrees too %s, or the axis or the radius is off" % (
                             *p["photos"], "%.1f px along the axis" % p["shift_px"][0] if p["shift_px"][0] is not None else
                             "a shift along the axis that the print does not show", p["shift_px"][1],
                             math.hypot(p["shift_mm"][0] or 0.0, p["shift_mm"][1]), abs(p["turn_off_deg"]),
                             "large" if p["turn_off_deg"] > 0 else "small"))
    group = _apart(pairs, nb)
    blind = [p for p in pairs if p["shift_px"] is None and
             (not _too_small(p) or group[p["photos"][0]] != group[p["photos"][1]])]
    if blind:
        notes.append("the turns were not checked between photos %s: %s" % (
            ", ".join("%d and %d" % p["photos"] for p in blind), "; ".join(sorted({p["why_not"] for p in blind}))))
    if len(set(group)) > 1 and both.any():
        sets = [[i for i in range(nb) if group[i] == g] for g in sorted(set(group), key=group.index)]
        alone, tied = [v[0] for v in sets if len(v) == 1], [v for v in sets if len(v) > 1]
        if alone:
            notes.append("the turn of %s was checked against none of the others" % _photos(alone))
        if len(tied) > 1:
            notes.append("%s were checked among themselves, but not one group against the other" % " and ".join(_photos(v) for v in tied))
    usable = [p for p in pairs if not _too_small(p)]
    if pairs and 2 * _fitting(pairs, max_shift_px) < max(len(usable), 1) and np.any(turns):
        im2, _, fl2, ro2 = _placed(flats, -turns, arc, R, pitch)
        back = _overlaps(np.nan_to_num(im2), fl2, R, pitch, float(search_deg), ro2)
        fit = _fitting(back, max_shift_px)
        if fit > _fitting(pairs, max_shift_px) and 2 * fit > sum(not _too_small(p) for p in back):
            notes.append("with the opposite sign the turns fit: give -turns_deg (positive is the way arc_mm grows: right in the photo "
                         "for an axis that runs down, up for one that runs to the right)")
    return {"image": out, "arc_mm": arc, "s_mm": s0, "radius_mm": R, "overlaps": pairs, "source": src, "flags": np.take_along_axis(flg, src.clip(0)[None],
            0)[0].astype(np.uint8) * (src >= 0) + 3 * (src < 0), "obliquity_deg": np.where(
            src >= 0, np.take_along_axis(obls, src.clip(0)[None], 0)[0], np.nan), "overlap_rms": overlap,
            "notes": notes}
