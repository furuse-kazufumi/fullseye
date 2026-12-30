"""Small array helpers that several modules share: one body for one behaviour.

複数のモジュールが使う配列の小さな補助。中身が同じだった内部の関数を 1 か所に集めた物(2026-12-27)。
Internal: not part of the public interface.
"""
from __future__ import annotations

import functools
import inspect

import native_kernels
import numpy as np


FPFH_BIN_CONVENTION = "theta-pi-last_zero-upper"
FPFH_CONVENTION_KEY = "fpfh_convention"


def mark_fpfh(descriptors, implementation):
    """実装とビン規約を配列に付ける。 / Attach the implementation and bin convention to the array."""
    convention = f"{implementation}:{FPFH_BIN_CONVENTION}"
    return descriptors.view(np.dtype(descriptors.dtype, metadata={FPFH_CONVENTION_KEY: convention}))


def check_fpfh_conventions(left, right, *, required=False):
    """FPFH の規約を照合する。 / Require matching, current FPFH conventions."""
    a = (getattr(getattr(left, "dtype", None), "metadata", None) or {}).get(FPFH_CONVENTION_KEY)
    b = (getattr(getattr(right, "dtype", None), "metadata", None) or {}).get(FPFH_CONVENTION_KEY)
    if required or a is not None or b is not None:
        if a not in (f"compute_fpfh:{FPFH_BIN_CONVENTION}", f"fpfh:{FPFH_BIN_CONVENTION}") or a != b:
            raise ValueError("FPFH descriptors have a missing or incompatible convention. "
                             "Recompute both descriptors using the same FPFH function and save them as JSON matrices.")


def refuse_masked(a, name: str) -> None:
    """Raise if *a* (or an entry of a list) has masked values: ``np.asarray`` would use what lies under the mask."""
    for x in a if isinstance(a, (list, tuple)) else (a,):
        if isinstance(x, np.ma.MaskedArray) and np.ma.is_masked(x):
            raise ValueError("%s: %d values are masked, and the numbers under a mask must not be computed with. Leave these "
                             "rows out, or fill them with x.filled(value)" % (name, int(np.ma.count_masked(x))))


def no_masked(func):
    """Decorator: a call with a masked value in any argument raises instead of computing with the number under the mask."""
    names = tuple(inspect.signature(func).parameters)

    @functools.wraps(func)
    def checked(*args, **kwargs):
        for name, value in [*zip(names, args), *kwargs.items()]:
            refuse_masked(value, "%s: %s" % (func.__name__, name))
        return func(*args, **kwargs)
    return checked


def knob01(x) -> float:
    """``backends_regions3._knob`` と同じ(非有限は 0.5、[0,1] に切る)。"""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return 0.5
    if not np.isfinite(x):
        return 0.5
    return min(1.0, max(0.0, x))


def byte_table(transform):
    """全バイト値を変換した読取専用表。 / Read-only table of a transform over all byte values."""
    table = transform(np.arange(256, dtype=np.uint8))
    table.flags.writeable = False
    return table


def _touches_frame(mask):
    """Whether foreground touches any face of the array. / 前景が配列の面に触れているか。"""
    return any(np.swapaxes(mask, 0, axis)[end].any() for axis in range(mask.ndim) for end in (0, -1))


def _include_foreground_rim(boundary, mask):
    """Include foreground adjacent to the exterior. / 画像外の背景に接する前景を輪郭に加える。"""
    if mask.size:
        boundary[0] |= mask[0]
        boundary[-1] |= mask[-1]
        boundary[:, 0] |= mask[:, 0]
        boundary[:, -1] |= mask[:, -1]
    return boundary


def foreground_box(mask, *, halo=0):
    """前景を囲むスライス。空なら None。 / Bounding slices of a 2-D mask, or None if empty."""
    h, w = mask.shape
    if not mask.size:
        return None
    if (mask[0, 0] and mask[-1, -1]) or (mask[0, -1] and mask[-1, 0]):
        return slice(0, h), slice(0, w)
    rows = np.flatnonzero(mask.any(axis=1))
    if not rows.size:
        return None
    cols = np.flatnonzero(mask.any(axis=0))
    return (slice(max(0, rows[0] - halo), min(h, rows[-1] + 1 + halo)),
            slice(max(0, cols[0] - halo), min(w, cols[-1] + 1 + halo)))


def max_all_ones_rect(m: np.ndarray, *, component_boxes=False):
    """Largest axis-aligned all-True rectangle. Returns (top, left, bottom, right)."""
    h, w = m.shape
    if not m.any():
        return None
    found = native_kernels.try_lists("full_rectangle", [m], [h, w], (4,))
    if found is not None:
        return tuple(int(q) for q in found)
    if component_boxes and m.size > 4096:
        return _inner_rectangle_components(m)
    return _rectangle_stack(m)


def _rectangle_stack(m):
    h, w = m.shape
    height = np.zeros(w, dtype=np.int64)
    best = None                                           # (area, top, left, bottom, right)
    for r in range(h):
        height = np.where(m[r], height + 1, 0)
        stack = []                                        # (start_col, bar_height)
        for i in range(w + 1):
            cur = int(height[i]) if i < w else 0
            start = i
            while stack and stack[-1][1] > cur:
                idx, hgt = stack.pop()
                area = hgt * (i - idx)
                if hgt > 0 and (best is None or area > best[0]):
                    best = (area, r - hgt + 1, idx, r, i - 1)
                start = idx
            stack.append((start, cur))
    if best is None:
        return None
    return (best[1], best[2], best[3], best[4])


def _inner_rectangle_components(mask):
    """各成分の外接枠で探索する。 / Search within the bounding box of each component."""
    from scipy import ndimage

    labels, count = ndimage.label(mask)
    if count > 256:
        return _rectangle_stack(mask)
    best = None
    for label, (rows, cols) in enumerate(ndimage.find_objects(labels, count), 1):
        component = labels[rows, cols] == label
        if component.all():
            top, left, bottom, right = 0, 0, component.shape[0] - 1, component.shape[1] - 1
        else:
            top, left, bottom, right = _rectangle_stack(component)
        area = (bottom - top + 1) * (right - left + 1)
        bottom += rows.start
        right += cols.start
        # 下端行、右端列の順で同点を解く。 / Ties follow the original bottom-row and right-edge scan order.
        key = (-area, bottom, right)
        if best is None or key < best[0]:
            best = key, (top + rows.start, left + cols.start, bottom, right)
    return best[1] if best is not None else None


def gray01(v):
    """Coerce input to a finite 2-D float64 image in [0,1] (fail-soft)."""
    refuse_masked(v, "image")
    x = np.asarray(v, np.float64)
    if x.ndim == 3:                       # accidental colour -> luma
        x = x.mean(axis=-1)
    elif x.ndim != 2:
        x = np.atleast_2d(x).astype(np.float64)
    x = np.nan_to_num(x, nan=0.0, posinf=1.0, neginf=0.0)
    if x.size == 0:
        return np.zeros((1, 1), np.float64)
    return np.clip(x, 0.0, 1.0)


def size_of(a) -> int:
    """Element count of *a* without promoting it to float64 first."""
    shp = getattr(a, "shape", None)
    if shp is None:
        shp = np.shape(a)
    n = 1
    for d in shp:
        n *= int(d)
    return n if shp else 1


def float_array_unmasked(a, name: str) -> np.ndarray:
    """Coerce to float64, refusing the two silent-truncation traps."""
    if np.ma.is_masked(a):
        raise ValueError("%s is a masked array with masked (invalid) entries — "
                         "coercion would strip the mask and use the raw values "
                         "underneath; fill or drop them explicitly" % (name,))
    if np.iscomplexobj(a):
        raise ValueError("%s is complex — coercion to float64 would silently "
                         "discard the imaginary part; take .real/.imag/abs() "
                         "explicitly" % (name,))
    arr = np.ascontiguousarray(a, dtype=np.float64)
    if not np.isfinite(arr).all():
        n = int((~np.isfinite(arr)).sum())
        raise ValueError("%s has %d non-finite value(s) (NaN/Inf) — refusing"
                         % (name, n))
    return arr


def point_cloud_checked(points, min_points: int, name: str = "points") -> np.ndarray:
    """(N,3) の実数点群であることを検証し、float64 の連続配列にして返す。

    点数不足・次元違い・非有限値を明示的な ValueError で弾く(黙って NaN を
    下流に流さない)。
    """
    refuse_masked(points, name)
    arr = np.asarray(points, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] != 3:
        raise ValueError(
            f"{name} must be a point cloud of shape (N,3): shape={arr.shape}"
        )
    n = arr.shape[0]
    if n < min_points:
        raise ValueError(
            f"{name} has too few points: N={n} (this metric needs at least {min_points} points)"
        )
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains NaN/Inf; remove them during preprocessing")
    return np.ascontiguousarray(arr)


def mask_2d(v) -> np.ndarray:
    """Coerce any region-ish input to a 2-D boolean foreground mask (fail-soft)."""
    refuse_masked(v, "region")
    a = np.asarray(v, dtype=np.float64)
    if a.ndim == 0:
        a = a.reshape(1, 1)
    elif a.ndim == 1:
        a = a.reshape(1, -1)
    elif a.ndim > 2:
        a = a.reshape(a.shape[0], -1)
    return np.isfinite(a) & (a > 0.5)


def finite_vec3(x, name="vector"):
    refuse_masked(x, name)
    a = np.asarray(x, np.float64).reshape(-1)
    if a.shape != (3,) or not np.all(np.isfinite(a)):
        raise ValueError("%s must be a finite (3,) vector" % name)
    return a


def points_n3(a) -> np.ndarray:
    refuse_masked(a, "points")
    a = np.asarray(a, np.float64)
    if a.ndim != 2 or a.shape[1] != 3:
        raise ValueError("expected (N, 3) points, got shape %r" % (a.shape,))
    return a


def distant_origin(points):
    """遠い原点なら点の中心と幅を返す / Return a local datum and span when the input datum is distant."""
    lo, hi = points.min(axis=0), points.max(axis=0)
    width = hi - lo
    span = width.max()
    if span > 0 and np.max(np.abs(points[0])) > 32 * span:
        return lo + 0.5 * width, span
    return None, span


def canonical_theta(theta):
    """角度の ±π を +π へそろえる。 / Map roundoff at the negative π endpoint to positive π."""
    theta[theta <= -np.pi + 4 * np.spacing(np.pi)] = np.pi
    return theta


def fpfh_zero_bin(columns, angles, bins):
    """丸め幅内のゼロは右側のビンへ。 / Put roundoff-sized zero angles in the upper bin."""
    if bins % 2 == 0:
        columns[np.abs(angles) <= 64 * np.finfo(float).eps] = bins // 2


def quat_mul_wxyz(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return np.array([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2])


def pixel_centre_grid(h, w):
    """画素**中心**の座標 (y, x)。左上画素の中心が (0.5, 0.5)。"""
    y = np.arange(h, dtype=np.float64)[:, None] + 0.5
    x = np.arange(w, dtype=np.float64)[None, :] + 0.5
    return y, x
