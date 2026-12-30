"""region 形態(HALCON "Morphology" chapter の genuine 追加, scipy)。"""
from __future__ import annotations

import numpy as np
from lazy_scipy import ndimage

from backend_safe import require_int_param


def _fill_enclosed_holes(mask, limit, fill):
    """Keep border-connected background open. / 枠につながる背景は埋めない。"""
    h, w = mask.shape
    if not mask.size:
        return fill(mask)
    # Ensure the exterior background component alone exceeds the size limit.
    # 外側の背景成分だけで面積上限を超えるようにする。
    edge = 2 * (h + w)
    if edge - 4 > limit and not (mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any()):
        return fill(mask)
    pad = 1 + limit // (edge + 4)
    return fill(np.pad(mask, pad))[pad:-pad, pad:-pad]


def _disc(r):
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return xx * xx + yy * yy <= r * r


# On a 1024x1024 mixed mask, the structuring-element/EDT opening times crossed
# at radius 9 (78.1/62.5 ms, process_time median of 3, 2026-10-21).
_EDT_DISC_RADIUS = 9


def _disc_erosion(region, radius):
    if radius < _EDT_DISC_RADIUS:
        return ndimage.binary_erosion(region, structure=_disc(radius))
    padded = np.pad(region, radius, constant_values=False)
    distance = ndimage.distance_transform_edt(padded)
    return distance[radius:-radius, radius:-radius] > radius


def _disc_dilation(region, radius):
    if radius < _EDT_DISC_RADIUS:
        return ndimage.binary_dilation(region, structure=_disc(radius))
    if not region.any():
        return np.zeros_like(region, dtype=bool)
    padded = np.pad(region, radius, constant_values=False)
    distance = ndimage.distance_transform_edt(~padded)
    return distance[radius:-radius, radius:-radius] <= radius


def _disc_opening(region, radius):
    return _disc_dilation(_disc_erosion(region, radius), radius)


def _disc_closing(region, radius):
    return _disc_erosion(_disc_dilation(region, radius), radius)


def top_hat(region, size: int = 3):
    """region - opening(region): 小さな明構造を抽出(top_hat)。"""
    reg = np.asarray(region) > 0.5
    op = _disc_opening(reg, 1 + int(size))
    return (reg & ~op).astype(np.float64)


def bottom_hat(region, size: int = 3):
    """closing(region) - region: 小さな暗構造(隙間)を抽出(bottom_hat)。"""
    reg = np.asarray(region) > 0.5
    cl = _disc_closing(reg, 1 + int(size))
    return (cl & ~reg).astype(np.float64)


def hit_or_miss(region, size: int = 1):
    """hit-or-miss 変換。前景 disc と、その外側の背景 ring は交わらない。The hit disc and miss ring are disjoint."""
    reg = np.asarray(region) > 0.5
    radius = require_int_param(size, "size", "hit_or_miss", minimum=0)
    hit = _disc(radius)
    outer = _disc(radius + 1)
    embedded_hit = np.zeros_like(outer)
    embedded_hit[1:-1, 1:-1] = hit
    miss = outer & ~embedded_hit
    fg = ndimage.binary_erosion(reg, structure=hit)
    bg = ndimage.binary_erosion(~reg, structure=miss)
    return (fg & bg).astype(np.float64)
