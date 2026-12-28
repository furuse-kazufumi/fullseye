"""Sparse feature detection, description and matching (numpy + scipy).

The sparse counterpart to :mod:`flow` (dense motion): find distinctive keypoints in
two images, describe a patch around each, and match them across the pair to get
point correspondences. Those correspondences feed :func:`camera.recover_pose` /
:func:`camera.solve_pnp` / :func:`odometry.pnp_odometry` — the feature-based front
end a robot uses for wide-baseline pose, relocalization and loop closure, where the
small-displacement assumption of dense optical flow breaks down.

Honest scope: the descriptor here is a **normalized intensity patch** matched by
SSD/NCC — invariant to affine illumination change but NOT to large rotation or
scale (that is what ORB/SIFT add). It is the right tool for small-to-moderate
baselines and template tracking; for large viewpoint change use the optional cv2
ORB path. numpy/scipy only.

Reference (public literature — reimplemented, not derived from any product):
- Harris & Stephens, "A combined corner and edge detector", Alvey 1988.
- Rosten & Drummond, "Machine learning for high-speed corner detection", ECCV 2006
  (FAST).
- Lowe, "Distinctive image features from scale-invariant keypoints", IJCV 2004
  (ratio test).
"""
from __future__ import annotations

import numpy as np
from arrayform import check_fpfh_conventions
from lazy_scipy import ndimage

__all__ = ["harris_corners", "fast_corners", "describe_patches",
           "match_descriptors", "match_keypoints"]

_FAST_RUN_TABLES = {}
_MAX_DISTANCE_CHUNK_BYTES = 64 * 1024 * 1024
_MAX_DESCRIPTOR_COUNT = _MAX_DISTANCE_CHUNK_BYTES // np.dtype(np.float64).itemsize


def _check_descriptor_counts(n1, n2, op):
    """線形の作業配列も有限に保つ / Bound even the linear bookkeeping arrays."""
    if int(n1) > _MAX_DESCRIPTOR_COUNT or int(n2) > _MAX_DESCRIPTOR_COUNT:
        raise ValueError(
            "%s: descriptor counts (%d, %d) exceed the safe per-set limit %d"
            % (op, n1, n2, _MAX_DESCRIPTOR_COUNT)
        )


def _distance_chunk_rows(n_columns):
    """64 MiB 以下の距離帯の行数 / Rows in a distance strip of at most 64 MiB."""
    return max(1, _MAX_DISTANCE_CHUNK_BYTES // (np.dtype(np.float64).itemsize * int(n_columns)))


def _squared_distances(A, B):
    """実数記述子の L2 距離の 2 乗 / Squared L2 distances for float descriptors."""
    d = (A ** 2).sum(1)[:, None] + (B ** 2).sum(1)[None, :] - 2.0 * A @ B.T
    return np.maximum(d, 0.0, out=d)


def _nearest_two_chunked(A, B, mutual):
    """行帯ごとの最近傍 2 個と列側の最近傍 / Two row neighbours and column neighbours."""
    n_rows, n_columns = A.shape[0], B.shape[0]
    best = np.empty(n_rows, dtype=np.intp)
    best_distance = np.empty(n_rows, dtype=np.float64)
    second_distance = np.empty(n_rows, dtype=np.float64)
    back = np.empty(n_columns, dtype=np.intp) if mutual else None
    back_distance = np.empty(n_columns, dtype=np.float64) if mutual else None
    columns = np.arange(n_columns)
    chunk_rows = _distance_chunk_rows(n_columns)

    for i0 in range(0, n_rows, chunk_rows):
        i1 = min(i0 + chunk_rows, n_rows)
        block = A[i0:i1]
        if i1 - i0 < chunk_rows < n_rows:
            padded = np.zeros((chunk_rows, A.shape[1]), dtype=A.dtype)
            padded[:i1 - i0] = block
            block = padded
        d = _squared_distances(block, B)[:i1 - i0]
        if n_columns >= 2:
            nn = np.argsort(d, axis=1)[:, :2]
            rows = np.arange(i1 - i0)
            best[i0:i1] = nn[:, 0]
            best_distance[i0:i1] = d[rows, nn[:, 0]]
            second_distance[i0:i1] = d[rows, nn[:, 1]]
        else:
            best[i0:i1] = 0
            best_distance[i0:i1] = d[:, 0]
            second_distance[i0:i1] = np.inf

        if mutual:
            local_back = np.argmin(d, axis=0)
            local_distance = d[local_back, columns]
            if i0 == 0:
                back[:] = local_back
                back_distance[:] = local_distance
            else:
                # ``argmin`` picks the first row on equal distances.  A NaN also wins over a
                # finite value in NumPy's current full-matrix ``argmin``; keep that behaviour.
                # 等距離は先の行を残す。NaN も従来の全行列 argmin と同じ選択にする。
                replace = ((local_distance < back_distance) |
                           (np.isnan(local_distance) & ~np.isnan(back_distance)))
                back[replace] = i0 + local_back[replace]
                back_distance[replace] = local_distance[replace]

    return best, best_distance, second_distance, back


def _check_max_n(max_n, op):
    """Validate a non-negative feature-count limit; ``None`` means unlimited."""
    if max_n is None:
        return None
    try:
        n = int(max_n)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("%s: max_n must be a non-negative integer or None, got %r" %
                         (op, max_n)) from None
    if n != max_n or n < 0:
        raise ValueError("%s: max_n must be a non-negative integer or None, got %r" %
                         (op, max_n))
    return n


def _fast_run_table(n_contig):
    table = _FAST_RUN_TABLES.get(n_contig)
    if table is None:
        patterns = np.arange(65536, dtype=np.uint32)
        doubled = patterns | (patterns << 16)
        table = np.zeros(65536, dtype=bool)
        for shift in range(16):
            table |= ((doubled >> shift) & ((1 << n_contig) - 1)) == ((1 << n_contig) - 1)
        _FAST_RUN_TABLES[n_contig] = table
    return table


def _gray(img):
    a = np.asarray(img, np.float64)
    if a.ndim == 3:
        a = a[..., :3].mean(-1)
    if a.ndim != 2:
        raise ValueError("img must be 2-D (or H,W,3)")
    return a


def _nms_peaks(response, min_distance, thresh, max_n):
    """Non-max-suppressed peaks of a response map, strongest first (row, col)."""
    size = 2 * int(min_distance) + 1
    mx = ndimage.maximum_filter(response, size, mode="constant", cval=-np.inf)
    peaks = (response == mx) & (response >= thresh)
    ys, xs = np.where(peaks)
    if ys.size == 0:
        return np.empty((0, 2), int)
    vals = response[ys, xs]
    order = np.argsort(-vals)
    ys, xs = ys[order], xs[order]
    if max_n is not None and ys.size > max_n:
        ys, xs = ys[:max_n], xs[:max_n]
    return np.stack([ys, xs], 1)


def harris_corners(img, sigma: float = 1.0, k: float = 0.04,
                   thresh_rel: float = 0.01, min_distance: int = 5,
                   max_n: int = 500) -> np.ndarray:
    """Harris corner keypoints (Harris & Stephens 1988), strongest first.

    Builds the Gaussian-windowed structure tensor from image gradients, scores each
    pixel ``R = det(M) - k*trace(M)^2``, and returns the non-max-suppressed peaks
    above ``thresh_rel * R.max()`` that are at least *min_distance* apart. Returns
    keypoints as (N, 2) ``(row, col)``."""
    max_n = _check_max_n(max_n, "harris_corners")
    g = _gray(img)
    gy, gx = np.gradient(g)
    Ixx = ndimage.gaussian_filter(gx * gx, sigma)
    Iyy = ndimage.gaussian_filter(gy * gy, sigma)
    Ixy = ndimage.gaussian_filter(gx * gy, sigma)
    det = Ixx * Iyy - Ixy * Ixy
    trace = Ixx + Iyy
    R = det - k * trace * trace
    if R.max() <= 0:
        return np.empty((0, 2), int)
    return _nms_peaks(R, min_distance, float(thresh_rel) * R.max(), max_n)


def fast_corners(img, thresh: float = 0.05, min_distance: int = 5,
                 max_n: int = 500, n_contig: int = 9) -> np.ndarray:
    """FAST-style corner keypoints (Rosten & Drummond 2006), strongest first.

    A pixel is a corner if at least *n_contig* contiguous pixels on the radius-3
    Bresenham circle are all brighter than centre+thresh or all darker than
    centre-thresh. The corner score (used for NMS ordering) is the summed absolute
    contrast over the ring. Returns (N, 2) ``(row, col)``."""
    max_n = _check_max_n(max_n, "fast_corners")
    g = _gray(img)
    if not 9 <= int(n_contig) <= 16:
        raise ValueError("n_contig must be between 9 and 16")
    # the 16 offsets of the radius-3 FAST ring, clockwise from top
    ring = [(-3, 0), (-3, 1), (-2, 2), (-1, 3), (0, 3), (1, 3), (2, 2), (3, 1),
            (3, 0), (3, -1), (2, -2), (1, -3), (0, -3), (-1, -3), (-2, -2), (-3, -1)]
    H, W = g.shape
    score = np.zeros_like(g)
    if H < 7 or W < 7:
        return np.empty((0, 2), int)
    centre = g[3:-3, 3:-3]
    if H * W <= 256 * 256:
        # The batch allocation costs more than 16 small slices on small levels.
        # 小さい段では一括配列の確保費が勝たないため、従来の exact path を使う。
        bright = np.zeros(centre.shape, np.uint16)
        dark = np.zeros(centre.shape, np.uint16)
        inner_score = np.zeros_like(centre)
        for bit, (dy, dx) in enumerate(ring):
            sample = g[3 + dy:H - 3 + dy, 3 + dx:W - 3 + dx]
            bright |= ((sample > centre + thresh).astype(np.uint16) << bit)
            dark |= ((sample < centre - thresh).astype(np.uint16) << bit)
            inner_score += np.abs(sample - centre)
    else:
        # Build the 16 ring samples once; mask reduction is batched while the
        # score keeps the original left-to-right accumulation order exactly.
        # 大きい画像では輪を一度に比較し、応答の加算順は従来どおり保つ。
        samples = np.stack([g[3 + dy:H - 3 + dy, 3 + dx:W - 3 + dx] for dy, dx in ring], axis=0)
        bits = np.arange(16, dtype=np.uint16)[:, None, None]
        bright = np.bitwise_or.reduce((samples > centre[None] + thresh).astype(np.uint16) << bits, axis=0)
        dark = np.bitwise_or.reduce((samples < centre[None] - thresh).astype(np.uint16) << bits, axis=0)
        inner_score = np.zeros_like(centre)
        for bit in range(16):
            inner_score += np.abs(samples[bit] - centre)
    table = _fast_run_table(int(n_contig))
    is_corner = table[bright] | table[dark]
    score[3:-3, 3:-3] = inner_score * is_corner
    if score.max() <= 0:
        return np.empty((0, 2), int)
    return _nms_peaks(score, min_distance, 1e-9, max_n)


def describe_patches(img, keypoints, patch: int = 9):
    """Zero-mean, unit-norm intensity-patch descriptor around each keypoint.

    A square window of odd side ``s = 2*(patch//2)+1`` (so an even *patch* rounds up)
    is normalized (mean-subtracted, L2-normalized) so its dot product with another is
    the correlation — illumination-affine invariant. Keypoints closer than ``s//2`` to
    the border are dropped. Returns ``(descriptors (M, s*s), kept_keypoints (M, 2))``."""
    g = _gray(img)
    kp = np.asarray(keypoints, int).reshape(-1, 2)
    r = int(patch) // 2
    side = 2 * r + 1                                 # actual odd window side (even patch rounds up)
    H, W = g.shape
    keep = (kp[:, 0] >= r) & (kp[:, 0] < H - r) & (kp[:, 1] >= r) & (kp[:, 1] < W - r)
    kp = kp[keep]
    desc = np.empty((kp.shape[0], side * side))      # match the extracted window, not patch^2
    for i, (y, x) in enumerate(kp):
        p = g[y - r:y + r + 1, x - r:x + r + 1].ravel()
        p = p - p.mean()
        nrm = np.linalg.norm(p)
        desc[i] = p / nrm if nrm > 1e-12 else p
    return desc, kp


def match_descriptors(desc1, desc2, ratio: float = 0.8, mutual: bool = True):
    """Match two descriptor sets by nearest neighbour with Lowe's ratio test.

    For each descriptor in set 1, finds its two nearest neighbours in set 2 (by SSD)
    and keeps the match only if the best is clearly better than the second
    (``d1 < ratio * d2``, Lowe 2004), rejecting ambiguous matches. With
    ``mutual=True`` the match must also be each other's best (symmetric). Returns
    match index pairs ``(M, 2)`` into (set1, set2).
    FPFH の入力には双方に同じ規約が必要。 / FPFH inputs must both carry the same convention."""
    check_fpfh_conventions(desc1, desc2)
    A = np.asarray(desc1, np.float64)
    B = np.asarray(desc2, np.float64)
    if A.shape[0] == 0 or B.shape[0] == 0:
        return np.empty((0, 2), int)
    if A.shape[1] != B.shape[1]:
        raise ValueError("descriptor dimensions differ")
    _check_descriptor_counts(A.shape[0], B.shape[0], "match_descriptors")
    best, best_distance, second_distance, b_best = _nearest_two_chunked(A, B, mutual)
    r2 = float(ratio) ** 2
    passes = np.where(np.isfinite(second_distance),
                      best_distance < r2 * second_distance, True)
    if mutual:
        passes &= b_best[best] == np.arange(A.shape[0])
    i = np.flatnonzero(passes)
    return np.column_stack([i, best[i]]).astype(int)


def match_keypoints(img1, img2, detector: str = "harris", patch: int = 9,
                    ratio: float = 0.8, **detector_kw):
    """Detect, describe and match keypoints between two images in one call.

    Runs *detector* ('harris' or 'fast') on both images, describes patches, and
    matches them. Returns ``(pts1, pts2)`` corresponding points as (M, 2) **(x, y)**
    pixel coordinates (ready for :func:`camera.recover_pose` / :func:`camera.solve_pnp`).
    Extra keyword args go to the detector."""
    det = {"harris": harris_corners, "fast": fast_corners}.get(detector)
    if det is None:
        raise ValueError("detector must be 'harris' or 'fast', got %r" % (detector,))
    k1 = det(img1, **detector_kw)
    k2 = det(img2, **detector_kw)
    d1, kp1 = describe_patches(img1, k1, patch)
    d2, kp2 = describe_patches(img2, k2, patch)
    m = match_descriptors(d1, d2, ratio=ratio)
    if m.shape[0] == 0:
        return np.empty((0, 2), float), np.empty((0, 2), float)
    pts1 = kp1[m[:, 0]][:, ::-1].astype(np.float64)    # (row,col) -> (x,y)
    pts2 = kp2[m[:, 1]][:, ::-1].astype(np.float64)
    return pts1, pts2
