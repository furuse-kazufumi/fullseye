# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Test if pixel-centre sampling can account for a region's moment gap.

画素中心でのサンプリングだけで領域の二次モーメントの差を説明できるか調べる。
"""
from __future__ import annotations

import math

import numpy as np


_HALF_DIAGONAL = math.sqrt(0.5)


def sampling_gap_bound(area, perimeter, radius):
    """Bound the unnormalised central eigenvalue gap for an isotropic convex outline.

    等方な凸図形について、画素化後の非正規化中心モーメントの固有値差を抑える。
    """
    # The union of foreground cells differs from the true shape only within a
    # half pixel diagonal of its boundary. Steiner's outer strip and the inner
    # strip give area <= 2*d*P + pi*d**2. Cells add the same 1/12 to both variances.
    # 画素の対角線の半分の帯だけが変わる。画素を正方形として積分すると対角成分は等しく増える。
    d = _HALF_DIAGONAL
    strip = (2 * perimeter + math.pi * d) * d
    # About the true centroid the complex quadrupole integrates (x+iy)**2,
    # bounded by (R+d)**2 on the strip. Moving to the sampled centroid adds
    # at most area * shift**2, where shift <= strip * (R+d) / area.
    # 真の重心での二次積分の誤差に、サンプル重心への移動による誤差を加える。
    return strip * (radius + d) ** 2 * (1 + strip / area)


def _positive_margin(design, rhs, bounds):
    """Find a separating margin / 内外サンプルを分ける余裕を最大化する。"""
    from scipy.optimize import linprog

    size = design.shape[0]
    result = linprog([0.0] * design.shape[1] + [-1.0],
                     A_ub=np.column_stack((design, np.ones(size))), b_ub=rhs,
                     bounds=[*bounds, (0, None)], method="highs-ds")
    if result.success and result.x[-1] > 0:
        return result.x[:-1]
    return None


def _disc(inside, outside, points, mask):
    """Separate lifted samples with a circle / 二次式で画素を分ける円を探す。"""
    p = np.vstack((inside, outside))
    q = np.column_stack((p, np.ones(len(p))))
    rhs = (p * p).sum(axis=1)
    q[:len(inside)] *= -1
    rhs[:len(inside)] *= -1
    fit = _positive_margin(q, rhs, [(None, None)] * 3)
    return fit is not None and np.array_equal(
        (points * points).sum(axis=-1) <= points @ fit[:2] + fit[2], mask
    )


def _outside_normal_cones(inside, outside):
    """Angles that separate each exterior sample from the hull / 外側の画素を凸包と分ける角度の区間。"""
    rays = outside[:, None, :] - inside[None, :, :]
    ref = np.arctan2(outside[:, 1], outside[:, 0])
    delta = (np.arctan2(rays[..., 1], rays[..., 0]) - ref[:, None] + np.pi) % (2 * np.pi) - np.pi
    return ref + delta.max(axis=1) - np.pi / 2, ref + delta.min(axis=1) + np.pi / 2


def _normal_phases(lower, upper, period):
    """Intersect the separating cones modulo the side spacing / 辺の角度間隔で折り畳み、共通範囲を取る。"""
    narrow = upper - lower < period
    start, end = lower[narrow] % period, upper[narrow] % period
    events = np.r_[0, start, end, period]
    change = np.r_[np.count_nonzero(start > end), np.ones(len(start)), -np.ones(len(end)), 0]
    order = np.argsort(events)
    events, change = events[order], change[order]
    valid = (np.cumsum(change)[:-1] == len(start)) & (events[:-1] < events[1:])
    return zip(events[:-1][valid], events[1:][valid])


def _polygon(inside, outside, points, mask, lower, upper, n, interval):
    """Confirm a regular polygon by rasterising it / 描画し直して正多角形を確認する。"""
    # Rotate the side normals by atan(slope). Keeping their common scale
    # sqrt(1+slope**2) keeps all constraints linear for a chosen outside side.
    # 外側の点を分ける辺を選ぶと、辺の回転角の正接を使って制約を線形にできる。
    lo, hi = interval
    anchor = (lo + hi) / 2
    angles = anchor + (2 * np.pi / n) * np.arange(n)
    normals = np.column_stack((np.cos(angles), np.sin(angles)))
    tangents = normals[:, ::-1] * [-1, 1]
    relative = (angles - lower[:, None]) % (2 * np.pi)
    half_span = (hi - lo) / 2
    distances = outside @ normals.T
    allowed = (relative < (upper - lower)[:, None] + half_span) | (relative > 2 * np.pi - half_span)
    if not allowed.any(axis=1).all():
        return False
    inner_base = inside @ normals.T
    inner_slope = inside @ tangents.T
    inner_normals = np.tile(normals, (len(inside), 1))
    design = np.column_stack((inner_slope.ravel(), -inner_normals, -np.ones(inner_base.size)))
    bounds = [(-math.tan(half_span), math.tan(half_span)), (None, None), (None, None), (0, None)]

    # Try all nearest eligible sides first. At a corner either adjacent side
    # can exclude a pixel, so fall back to branching only for ambiguous pixels.
    # 近い候補辺を先に試す。角ではどちらの辺でも除ける画素だけを分岐する。
    near = np.argmax(np.where(allowed, distances, -np.inf), axis=1)
    all_outer = np.arange(len(outside))
    forced = allowed.sum(axis=1) == 1
    stack = [(all_outer[forced], near[forced]), (all_outer, near)]
    while stack:
        rows, sides = stack.pop()
        outside_design = np.column_stack((-(outside[rows] * tangents[sides]).sum(axis=1),
                                          normals[sides], np.ones(len(rows))))
        fit = _positive_margin(
            np.vstack((design, outside_design)),
            np.r_[-inner_base.ravel(), distances[rows, sides]], bounds,
        )
        if fit is None:
            continue
        slope, cx, cy, apothem = fit
        rotated = normals + slope * tangents
        offset = normals @ [cx, cy] + apothem
        misses = np.flatnonzero(np.all(outside @ rotated.T <= offset, axis=1))
        if not len(misses):
            if np.array_equal(np.all(points @ rotated.T <= offset, axis=-1), mask):
                return True
            continue
        new = np.setdiff1d(misses, rows, assume_unique=True)
        if len(new):
            row = new[np.argmin(allowed[new].sum(axis=1))]
            for side in np.flatnonzero(allowed[row]):
                stack.append((np.r_[rows, row], np.r_[sides, side]))
    return False


def gap_within_sampling_bound(width, area, gap, *, radius_factor=math.sqrt(2)):
    """Fast rejection for a disc or regular polygon / 円・正多角形の候補を上界で絞る。"""
    # The inscribed disc has a foreground sample at most 2*d from each tip:
    # move d inward and round. For n>=4, R<=sqrt(2)*r and P<=2*pi*R.
    # 内接円の端から d 戻って丸めると前景が得られる。短い方の幅から外接円半径を抑える。
    radius = radius_factor * ((width - 1) / 2 + 2 * _HALF_DIAGONAL)
    return gap <= sampling_gap_bound(area, 2 * math.pi * radius, radius)


def isotropic_outline(image, area, rr, cc, rc, *, square_box=False, allow_triangle=False):
    """Find a digitised isotropic outline with the observed samples, when possible.

    同じ画素が得られる円や正多角形を探す。候補を確認できない場合は元の角度を使う。
    """
    if not square_box and abs(rr - cc) <= 1e-12 * (rr + cc) and abs(rc) <= 1e-12 * (rr + cc):
        return True
    width = min(image.shape)
    if width <= 1:
        return False
    # An equilateral triangle has twice its inradius. / 正三角形の外接円半径は内接円半径の二倍。
    factor = 2 if allow_triangle else math.sqrt(2)
    if not gap_within_sampling_bound(width, area, math.hypot(rr - cc, 2 * rc), radius_factor=factor):
        return False

    from scipy.ndimage import binary_dilation, binary_erosion
    from scipy.spatial import ConvexHull, QhullError

    mask = np.pad(np.asarray(image, bool), 1)
    runs_per_row = (~mask[1:-1, :-1] & mask[1:-1, 1:]).sum(axis=1)
    if np.any(runs_per_row != 1):
        return False
    edge = mask & ~binary_erosion(mask)
    background = binary_dilation(mask) & ~mask
    size = max(image.shape)
    center = [mask.sum(axis=i) @ np.arange(mask.shape[1 - i]) / area for i in range(2)]
    inside = (np.argwhere(edge)[:, ::-1] - center) / size
    outside = (np.argwhere(background)[:, ::-1] - center) / size
    # A convex set needs to agree with the two ends of each occupied scanline,
    # their exterior neighbours, and the empty rows just beyond the crop.
    # 凸図形の画素を照合するには各行の両端と隣の外側画素、余白の空行を確認すればよい。
    check = edge | background
    check[[0, -1]] = True
    row, col = np.nonzero(check)
    grid = (np.column_stack((col, row)) - center) / size
    values = mask[row, col]
    try:
        inside = inside[ConvexHull(inside).vertices]
    except QhullError:
        return allow_triangle and _disc(inside, outside, grid, values)
    if _disc(inside, outside, grid, values):
        return True
    lower, upper = _outside_normal_cones(inside, outside)
    if np.any(lower >= upper):
        return False
    sides = range(4, 13, 4) if square_box else range(3 if allow_triangle else 4, 13)
    for n in sides:
        for interval in _normal_phases(lower, upper, 2 * np.pi / n):
            if _polygon(inside, outside, grid, values, lower, upper, n, interval):
                return True
    return False


def binary_contour_mask(points):
    """Recover a closed binary marching-squares contour's pixel centres.

    二値マーチングスクエア法の閉輪郭から画素中心を復元する。
    """
    p = np.asarray(points)
    if len(p) < 4 or not np.array_equal(p[0], p[-1]):
        return None
    local = p - np.floor(p.min(axis=0))
    odd = np.remainder(2 * local, 2)
    if not (np.isin(odd, (0, 1)).all() and np.all(odd.sum(axis=1) == 1)
            and np.all(np.abs(np.diff(local, axis=0)).sum(axis=1) == 1)):
        return None
    size = np.ceil(local.max(axis=0)).astype(int) + 1
    crossings = local[:-1][odd[:-1, 0] == 0].astype(int)
    toggle = np.zeros(size, dtype=bool)
    np.logical_xor.at(toggle, (crossings[:, 0], crossings[:, 1] + 1), True)
    return np.logical_xor.accumulate(toggle, axis=1)
