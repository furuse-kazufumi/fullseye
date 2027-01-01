"""Optical flow — dense two-frame motion (numpy + scipy only).

This adds the *temporal* axis to the perception stack. Where stereo turns two
*spatial* views into depth, optical flow turns two *time* frames into per-pixel
motion — the signal for validating physics in rendered video (onocollo), reading
limb motion for a body-language model (evis / hillco), and cueing events such as
contact, slip, or impact.

Two classical dense estimators are provided so a result can be cross-checked:

* **Lucas-Kanade** (local): windowed least-squares on the brightness-constancy
  gradient constraint, run coarse-to-fine over a Gaussian pyramid so motions
  larger than a pixel are recovered.
* **Horn-Schunck** (global): brightness constancy plus a global smoothness prior,
  solved by Jacobi iteration.

Convention: ``prev`` and ``nxt`` are equal-shape grayscale images in ``[0, 1]``.
The flow ``(u, v)`` is defined so that a feature at ``(x, y)`` in ``prev`` moves
to ``(x + u, y + v)`` in ``nxt`` — equivalently ``nxt[y, x] ≈ prev[y - v, x - u]``.
``u`` is the horizontal (column) motion, ``v`` the vertical (row) motion.

Reference: Lucas & Kanade 1981; Horn & Schunck, "Determining Optical Flow",
Artificial Intelligence 1981; Bouguet, "Pyramidal Implementation of the
Lucas-Kanade Feature Tracker", 2001 (public literature — reimplemented, not
derived from any product).
"""
from __future__ import annotations

import warnings
from functools import partial

import numpy as np
from geompred import angle_wrap
from lazy_scipy import ndimage

__all__ = [
    "optical_flow_lk", "optical_flow_hs", "warp_by_flow",
    "flow_magnitude", "flow_angle", "track_points",
]


def _box(a: np.ndarray, k: int) -> np.ndarray:
    return ndimage.uniform_filter(a, int(k), mode="nearest")


def _remap(img: np.ndarray, mapx: np.ndarray, mapy: np.ndarray) -> np.ndarray:
    """Bilinear sample: ``out[y, x] = img[mapy[y, x], mapx[y, x]]`` (edge-clamped)."""
    return ndimage.map_coordinates(img, [mapy, mapx], order=1, mode="nearest")


def _pyr_down(a: np.ndarray) -> np.ndarray:
    """Anti-aliased half-resolution copy."""
    return ndimage.gaussian_filter(a, 1.0, mode="nearest")[::2, ::2]


def _region_mask(region, shape, name="region"):
    mask = np.asarray(region)
    if mask.shape != shape or mask.dtype.kind not in "bifu" or not np.all((mask == 0) | (mask == 1)):
        raise ValueError(f"{name} must be a binary mask with shape {shape}")
    return mask.astype(bool, copy=False)


def _masked_down(image, mask):
    # マスク外を除いた正規化畳み込み / Normalized convolution excludes the background.
    weight = _pyr_down(mask.astype(float))
    coarse_mask = mask[::2, ::2]
    return np.divide(_pyr_down(image), weight, out=np.zeros_like(weight), where=coarse_mask)


def optical_flow_lk(prev, nxt, window: int = 15, levels: int = 3,
                    iters: int = 4, reg: float = 1e-3, *, region=None,
                    next_region=None, min_fraction: float = 0.25):
    """Dense pyramidal Lucas-Kanade flow.

    Parameters
    ----------
    prev, nxt : (H, W) float arrays in [0, 1], equal shape.
    window    : side of the least-squares aggregation window (odd).
    levels    : Gaussian-pyramid levels (coarse-to-fine); >1 recovers multi-pixel
                motion. Auto-capped when the image gets too small.
    iters     : refinement iterations per level.
    reg       : Tikhonov term added to the structure-tensor diagonal so flat,
                aperture-ambiguous regions resolve to zero flow instead of blowing up.

    Returns ``(u, v)`` float arrays of shape (H, W): ``u`` = horizontal motion,
    ``v`` = vertical motion, in pixels of the full-resolution frame.

    ``region`` is the binary part mask in ``prev``; ``next_region`` is its
    counterpart in ``nxt`` and defaults to the same mask for a stationary
    silhouette. Supply both when the silhouette moves. The pyramid averages
    only part pixels. The fit uses reference gradients and warped bilinear
    samples with complete in-part support. The result is NaN outside the part,
    where the centre cannot be sampled, or where fewer than ``min_fraction``
    of the nominal window or insufficient two-axis texture support the fit.
    Invalid masks or masked-path parameters raise ValueError. The usual
    brightness-constancy and local-motion assumptions still apply.

    領域を渡すと背景をピラミッド・補間・窓の計算から除く。外部、照合できない
    中心、標本または二方向の模様が不足した点は NaN。輪郭が移動する場合は
    両画像のマスクを渡す。領域を省くと従来の計算を使う。
    """
    P = np.asarray(prev, np.float64)
    N = np.asarray(nxt, np.float64)
    if P.shape != N.shape or P.ndim != 2:
        raise ValueError("prev/nxt must be equal-shape 2-D arrays")
    if min(P.shape) < 2:
        raise ValueError("prev/nxt must be at least 2x2 (need a spatial gradient)")
    pyrP = [P]
    pyrN = [N]
    masked = region is not None
    if not masked and next_region is not None:
        raise ValueError("next_region requires a reference region")
    if masked:
        if (not np.isfinite(min_fraction) or not 0 < min_fraction <= 1
                or not np.isfinite(reg) or reg < 0):
            raise ValueError("min_fraction must be in (0, 1] and reg must be finite and non-negative")
        if not np.isfinite(window) or not 3 <= window <= min(P.shape) or window % 2 != 1:
            raise ValueError("masked flow window must be odd, at least 3, and fit the image")
        if any(not np.isfinite(x) or x < 1 or x % 1 != 0 for x in (levels, iters)):
            raise ValueError("masked flow levels and iters must be positive integers")
        rp = _region_mask(region, P.shape)
        rn = rp if next_region is None else _region_mask(next_region, N.shape, "next_region")
        if not (np.isfinite(P[rp]).all() and np.isfinite(N[rn]).all()):
            raise ValueError("images must be finite inside their part masks")
        pyrRP, pyrRN = [rp], [rn]
        pyrP[0], pyrN[0] = np.where(rp, P, 0.0), np.where(rn, N, 0.0)
    k = max(3, int(window))
    for _ in range(max(1, int(levels)) - 1):
        if min(pyrP[-1].shape) < 16:          # stop before the window outgrows the level
            break
        if masked:
            if min(pyrP[-1].shape) // 2 < k:
                break
            pyrP.append(_masked_down(pyrP[-1], pyrRP[-1]))
            pyrN.append(_masked_down(pyrN[-1], pyrRN[-1]))
            pyrRP.append(pyrRP[-1][::2, ::2])
            pyrRN.append(pyrRN[-1][::2, ::2])
        else:
            pyrP.append(_pyr_down(pyrP[-1]))
            pyrN.append(_pyr_down(pyrN[-1]))

    u = np.zeros_like(pyrP[-1])
    v = np.zeros_like(pyrP[-1])
    good = np.zeros_like(u, dtype=bool) if masked else None
    for lvl in range(len(pyrP) - 1, -1, -1):
        p = pyrP[lvl]
        n = pyrN[lvl]
        H, W = p.shape
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
        if u.shape != p.shape:
            if masked:
                coarse = yy * 0.5, xx * 0.5
                weight = _remap(good.astype(float), coarse[1], coarse[0])
                u = _masked_prolong(u, good, coarse, weight)
                v = _masked_prolong(v, good, coarse, weight)
            else:
                # _pyr_down decimates by 2, so a coarse pixel of displacement is 2 fine
                # pixels: rescale the field to the finer grid and double its magnitude.
                u = ndimage.zoom(u, (H / u.shape[0], W / u.shape[1]), order=1) * 2.0
                v = ndimage.zoom(v, (H / v.shape[0], W / v.shape[1]), order=1) * 2.0
        Iy, Ix = np.gradient(p)               # template (prev) gradients — constant per level
        products = Ix * Ix, Iy * Iy, Ix * Iy
        if masked:
            rp, rn = pyrRP[lvl], pyrRN[lvl].astype(float)
            grad_ok = ndimage.binary_erosion(rp)
            box = partial(ndimage.uniform_filter, size=k, mode="constant")
        else:
            box = partial(_box, k=k)
            inv_xx, inv_xy, inv_yy = _lk_inverse(*(box(a) for a in products), reg)
        prev_res = np.inf
        u_prev, v_prev = u, v
        good_prev = np.zeros_like(p, dtype=bool) if masked else None
        steps = max(1, int(iters))
        for step in range(steps + masked):
            mapx = xx + u
            mapy = yy + v
            warped = _remap(n, mapx, mapy)   # align nxt onto prev with current flow
            It = warped - p
            inb = (mapx >= 0) & (mapx <= W - 1) & (mapy >= 0) & (mapy <= H - 1)
            if masked:
                # 差分と補間に背景を含めない / Require both stencils to stay on the part.
                centre = inb & (_remap(rn, mapx, mapy) >= 1.0 - 1e-12)
                use = grad_ok & centre
                It = np.where(use, It, 0.0)
                res = float(np.sum(It * It) / max(1, np.count_nonzero(use)))
            else:
                res = float(np.mean(It * It))
            # monotonic-residual guard: the fixed-template iteration is not
            # globally contractive, so stop (and undo the last step) once the
            # aggregate residual stops falling instead of letting it diverge.
            if res >= prev_res:
                u, v = u_prev, v_prev
                good = good_prev
                break
            prev_res = res
            u_prev, v_prev = u, v
            if masked:
                Ixx, Iyy, Ixy = (box(np.where(use, a, 0.0)) for a in products)
                trace = Ixx + Iyy
                det = Ixx * Iyy - Ixy * Ixy
                good = rp & centre & (box(use.astype(float)) >= min_fraction - 1e-12)
                good &= (trace > 0) & (det > 1e-6 * trace**2)
                good_prev = good
                if step == steps:
                    break
                inv_xx, inv_xy, inv_yy = _lk_inverse(Ixx, Iyy, Ixy, reg, good)
                inb = good
            Ixt = box(Ix * It)
            Iyt = box(Iy * It)
            # solve [[Ixx,Ixy],[Ixy,Iyy]] [du,dv]^T = [-Ixt,-Iyt]
            du = -inv_xx * Ixt + inv_xy * Iyt
            dv = inv_xy * Ixt - inv_yy * Iyt
            # freeze pixels whose sample already left the frame: there the warp is
            # edge-clamped so dIt/dflow = 0 and the solve would push them out forever.
            du = np.where(inb, du, 0.0)
            dv = np.where(inb, dv, 0.0)
            # clamp the per-step magnitude so a single high-gradient pixel cannot
            # overshoot (its box-averaged Hessian can have gain > 1).
            np.clip(du, -1.0, 1.0, out=du)
            np.clip(dv, -1.0, 1.0, out=dv)
            u = u + du
            v = v + dv
    if masked:
        return np.where(good, u, np.nan), np.where(good, v, np.nan)
    return u, v


def _masked_prolong(flow, good, coarse, weight):
    values = _remap(np.where(good, flow, 0.0), coarse[1], coarse[0])
    return np.divide(2 * values, weight, out=np.zeros_like(weight), where=weight > 0)


def _lk_inverse(ixx, iyy, ixy, reg, good=None):
    # 平均勾配強度に比例する正則化 / Scale the regularizer with gradient energy.
    lam = reg * float(ixx.mean() + iyy.mean()) + 1e-20
    ixx, iyy = ixx + lam, iyy + lam
    det = ixx * iyy - ixy * ixy
    if good is not None:
        det = np.where(good, det, 1.0)
    return iyy / det, ixy / det, ixx / det


_HS_AVG = np.array([[1 / 12, 1 / 6, 1 / 12],
                    [1 / 6, 0.0, 1 / 6],
                    [1 / 12, 1 / 6, 1 / 12]])


def _hs_solve(Ix, Iy, It, u, v, a2: float, iters: int, tol: float):
    """Jacobi iteration of the Horn-Schunck normal equations from the start ``(u, v)``.

    Solves ``Ix*u + Iy*v + It = 0`` under the global smoothness prior ``a2`` until
    the largest per-pixel update falls below *tol* (or *iters* sweeps). Returns
    ``(u, v, sweeps)`` — the count lets a caller see whether it converged."""
    # floor the denominator so a flat region with alpha=0 gives 0 flow, not 0/0=NaN
    den = np.maximum(a2 + Ix * Ix + Iy * Iy, 1e-12)
    n = 0
    for n in range(1, max(1, int(iters)) + 1):
        ub = ndimage.convolve(u, _HS_AVG, mode="nearest")
        vb = ndimage.convolve(v, _HS_AVG, mode="nearest")
        t = (Ix * ub + Iy * vb + It) / den
        un = ub - Ix * t
        vn = vb - Iy * t
        delta = max(float(np.abs(un - u).max()), float(np.abs(vn - v).max()))
        u, v = un, vn
        if delta < tol:
            break
    return u, v, n


def optical_flow_hs(prev, nxt, alpha: float = 1.0, iters: int = 2000,
                    tol: float = 1e-4, levels: int = 3, warps: int = 3):
    """Dense Horn-Schunck flow (global smoothness) — iterated to convergence,
    coarse-to-fine, with re-linearisation (warping) between passes.

    The classical scheme is a single Jacobi sweep budget on one linearisation
    of brightness constancy. That has two failure modes this version removes:

    * **Truncated Jacobi.** Jacobi diffuses the data term across the image one
      pixel per sweep, so a fixed budget of ~100 sweeps returns only ~20 % of a
      1-px translation on a 100-px frame (measured 2026-09-02: 0.27 px at 100
      sweeps, 0.64 at 300, 1.1 at 1000). Each pass now iterates until the
      largest per-pixel update is below *tol* (or *iters* sweeps), and the
      solve starts from a coarse level of a Gaussian pyramid (*levels*) so the
      smooth component converges in few sweeps.
    * **Fixed linearisation.** The gradient constraint is only first-order, so
      even the fully converged one-shot solution over/under-shoots (1.2 px for a
      true 1 px, 2.7 px for 2 px). Each pass (*warps*) re-warps *nxt* by the
      current flow and re-linearises about it, which drives a translation to
      its true value.

    Expected accuracy on band-limited texture: a uniform translation of a few
    pixels is recovered to within ~5 % in the interior (the border band of
    roughly one pyramid-level window stays biased by edge clamping); flows
    larger than ~4 px per level rely on the pyramid, as in
    :func:`optical_flow_lk`. *alpha* weights the smoothness prior (larger =
    smoother/blurrier flow). Returns ``(u, v)`` like :func:`optical_flow_lk`.
    """
    P = np.asarray(prev, np.float64)
    N = np.asarray(nxt, np.float64)
    if P.shape != N.shape or P.ndim != 2:
        raise ValueError("prev/nxt must be equal-shape 2-D arrays")
    if min(P.shape) < 2:
        raise ValueError("prev/nxt must be at least 2x2 (need a spatial gradient)")
    a2 = float(alpha) ** 2
    pyrP = [P]
    pyrN = [N]
    for _ in range(max(1, int(levels)) - 1):
        if min(pyrP[-1].shape) < 16:
            break
        pyrP.append(_pyr_down(pyrP[-1]))
        pyrN.append(_pyr_down(pyrN[-1]))
    u = np.zeros_like(pyrP[-1])
    v = np.zeros_like(pyrP[-1])
    for lvl in range(len(pyrP) - 1, -1, -1):
        p = pyrP[lvl]
        n = pyrN[lvl]
        H, W = p.shape
        if u.shape != p.shape:                # prolong: 2x grid, 2x magnitude
            u = ndimage.zoom(u, (H / u.shape[0], W / u.shape[1]), order=1) * 2.0
            v = ndimage.zoom(v, (H / v.shape[0], W / v.shape[1]), order=1) * 2.0
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
        for _ in range(max(1, int(warps))):
            warped = _remap(n, xx + u, yy + v)   # nxt brought onto prev by the current flow
            Iy, Ix = np.gradient((p + warped) * 0.5)
            # linearise about the current flow (u0, v0): Ix*u + Iy*v + It' = 0 with
            # It' = (warped - prev) - Ix*u0 - Iy*v0, so the solve is for the TOTAL flow
            It = (warped - p) - Ix * u - Iy * v
            u, v, _ = _hs_solve(Ix, Iy, It, u, v, a2, iters, tol)
    return u, v


def warp_by_flow(img, u, v):
    """Warp *img* forward by the flow: ``out[y, x] = img[y - v, x - u]``.

    Warping ``prev`` by its flow to ``nxt`` reconstructs ``nxt`` — the standard
    way to *check* a flow estimate (residual vs. ``nxt`` should shrink)."""
    a = np.asarray(img, np.float64)
    H, W = a.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    U = np.asarray(u, np.float64)
    V = np.asarray(v, np.float64)
    if a.ndim == 3:
        return np.stack([_remap(a[..., c], xx - U, yy - V) for c in range(a.shape[2])], axis=-1)
    return _remap(a, xx - U, yy - V)


def flow_magnitude(u, v) -> np.ndarray:
    """Per-pixel speed ``sqrt(u^2 + v^2)``."""
    return np.hypot(np.asarray(u, np.float64), np.asarray(v, np.float64))


def flow_angle(u, v, ref=None) -> np.ndarray:
    """Per-pixel motion direction ``atan2(v, u)`` in radians, range (-pi, pi].

    With *ref*, a reference angle in radians, the same directions are given in ``[ref - pi, ref + pi)`` (``angle_wrap``).
    """
    a = np.arctan2(np.asarray(v, np.float64), np.asarray(u, np.float64))
    return a if ref is None else angle_wrap(a, ref, unit="rad")


def _count_flat_windows(img, pts, half) -> int:
    """How many of the points have one brightness *half* pixels around / 窓の中が一様な点の数。"""
    H, W = img.shape
    x, y = pts.T
    inside = (x >= 0) & (x <= W - 1) & (y >= 0) & (y <= H - 1)
    r, c = y[inside].astype(int), x[inside].astype(int)
    near = img[r, c]
    may = (near == img[np.minimum(r + 1, H - 1), c]) & (near == img[r, np.minimum(c + 1, W - 1)])
    if not may.any():                                          # the usual case: some pattern right at the point
        return 0
    r, c, near = r[may], c[may], near[may]
    r0, r1 = np.maximum(r - half, 0), np.minimum(r + half + 2, H)
    c0, c1 = np.maximum(c - half, 0), np.minimum(c + half + 2, W)
    edge = np.ones(len(r), bool)                               # most others show a difference at one of these places
    for y, x in ((r0, c0), (r0, c1 - 1), (r1 - 1, c0), (r1 - 1, c1 - 1), (r0, c), (r1 - 1, c), (r, c0), (r, c1 - 1)):
        edge &= img[y, x] == near
    if not edge.any():
        return 0
    r0, r1, c0, c1, near = r0[edge], r1[edge], c0[edge], c1[edge], near[edge]
    top, left = r0.min(), c0.min()
    box = img[top:r1.max(), left:c1.max()]
    if len(r0) * (4000 + int(((r1 - r0) * (c1 - c0)).max())) < 8 * box.size:
        return sum(bool((img[p:q, s:t] == v).all()) for p, q, s, t, v in zip(r0, r1, c0, c1, near))
    # many points: count the differing neighbours once for all
    r0, r1, c0, c1 = r0 - top, r1 - top, c0 - left, c1 - left
    steps = np.zeros(box.shape, np.int32)
    steps[1:, 1:] = (box[1:, 1:] != box[:-1, 1:]) | (box[1:, 1:] != box[1:, :-1])
    np.cumsum(steps, axis=0, out=steps)
    np.cumsum(steps, axis=1, out=steps)
    r1, c1 = r1 - 1, c1 - 1
    # all but the corner (r0, c0), and that one was compared above
    return int((steps[r1, c1] - steps[r0, c1] - steps[r1, c0] + steps[r0, c0] == 0).sum())


def _warn_flat_points(img, pts, half, sparse) -> None:
    """Announce the points inside the frame with one brightness all around / まわりが一様な点の数を知らせる。"""
    H, W = img.shape
    half = min(half, max(H, W))
    if sparse:                                                 # few points, and only a small part of a large picture
        flat = 0
        for x, y in pts.tolist():
            if 0 <= x <= W - 1 and 0 <= y <= H - 1:
                r, c = int(y), int(x)
                flat += bool((img[max(r - half, 0):r + half + 2, max(c - half, 0):c + half + 2] == img[r, c]).all())
    else:
        flat = _count_flat_windows(img, pts, half)
    if flat:
        then = ("the positions given for them mean nothing" if sparse else
                "the positions given for them are not reliable: they come only from what lies farther away, if at all")
        warnings.warn("track_points: %d of %d points have a surrounding of one brightness in the first picture, so their motion "
                      "cannot be seen there and %s; ok says only that they are inside the frame" % (flat, len(pts), then),
                      RuntimeWarning, stacklevel=3)


def track_points(prev, nxt, points, method="dense", **flow_kwargs):
    """Track sparse points from *prev* to *nxt* (a Lucas-Kanade point tracker).

    *points* is (N, 2) as ``(x, y)`` pixel coordinates. Returns ``(tracked, ok)``:
    the (N, 2) positions in *nxt* and a boolean mask that is False where a point
    left the frame. Positions come from bilinearly sampling the dense
    :func:`optical_flow_lk` field, so *flow_kwargs* (``window``/``levels``/``iters``)
    tune the underlying estimate. ``method="sparse"`` searches only a window
    around each point.  It is intended for few points in large frames and can
    differ from dense-field sampling by up to 1 pixel for integer translations
    within its search radius.  The no-argument ``"dense"`` path is unchanged.
    Use it to follow a marker on a limb or an object across a video.

    ``ok`` says only whether the result lies inside the frame, not whether the point was found. It is also True for a
    motion beyond the reach of the method: ``"sparse"`` looks up to ``2**levels`` pixels to each side and gives whole
    pixels only, and ``"dense"`` was measured good to about 8 pixels with its defaults and wrong at 20. Compare the
    patches around both positions when the motion may be larger. A point whose surroundings in *prev* are of one
    brightness cannot be followed; a ``RuntimeWarning`` counts these.

    ``ok`` は結果が画面の内側にあるかだけで、見つけた保証ではない(大きすぎる動きでも True)。``"sparse"`` の答えは
    整数画素で、探す範囲は上下左右 ``2**levels`` 画素。まわりが一様で追えない点の数は ``RuntimeWarning`` で知らせる。"""
    if method not in ("dense", "sparse"):
        raise ValueError("track_points: method must be 'dense' or 'sparse'")
    if method == "sparse":
        P = np.asarray(prev, np.float64)
        N = np.asarray(nxt, np.float64)
        if P.shape != N.shape or P.ndim != 2 or min(P.shape) < 2:
            raise ValueError("prev/nxt must be equal-shape 2-D arrays of at least 2x2")
        pts = np.asarray(points, np.float64).reshape(-1, 2)
        window = max(3, int(flow_kwargs.pop("window", 15)))
        levels = max(1, int(flow_kwargs.pop("levels", 3)))
        flow_kwargs.pop("iters", 4)
        flow_kwargs.pop("reg", 1e-3)
        if flow_kwargs:
            raise TypeError("track_points: unknown sparse options: %s" % sorted(flow_kwargs))
        half = window // 2
        radius = 2 ** levels
        _warn_flat_points(P, pts, half, True)
        oy, ox = np.mgrid[-half:half + 1, -half:half + 1]
        tracked = pts.copy()
        for q, (x, y) in enumerate(pts):
            template = ndimage.map_coordinates(P, [y + oy, x + ox], order=1,
                                               mode="nearest")
            best = (np.inf, 0, 0)
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    patch = ndimage.map_coordinates(
                        N, [y + dy + oy, x + dx + ox], order=1, mode="nearest")
                    score = float(np.mean((patch - template) ** 2))
                    if score < best[0]:
                        best = (score, dx, dy)
            tracked[q] += (best[1], best[2])
        H, W = P.shape
        ok = ((tracked[:, 0] >= 0) & (tracked[:, 0] <= W - 1)
              & (tracked[:, 1] >= 0) & (tracked[:, 1] <= H - 1))
        return tracked, ok
    u, v = optical_flow_lk(prev, nxt, **flow_kwargs)
    pts = np.asarray(points, np.float64).reshape(-1, 2)
    _warn_flat_points(np.asarray(prev, np.float64), pts,          # as far as the coarsest level of the pyramid sees
                      (max(3, int(flow_kwargs.get("window", 15))) // 2 + 1) * 2 ** (max(1, int(flow_kwargs.get("levels", 3))) - 1), False)
    xs, ys = pts[:, 0], pts[:, 1]
    du = ndimage.map_coordinates(u, [ys, xs], order=1, mode="nearest")
    dv = ndimage.map_coordinates(v, [ys, xs], order=1, mode="nearest")
    tracked = pts + np.stack([du, dv], axis=1)
    H, W = np.asarray(prev).shape[:2]
    ok = ((tracked[:, 0] >= 0) & (tracked[:, 0] <= W - 1)
          & (tracked[:, 1] >= 0) & (tracked[:, 1] <= H - 1))
    return tracked, ok
