"""Stereo depth building blocks (numpy + scipy only).

Dense two-frame stereo by fronto-parallel block matching — the first piece of a
perception stack that turns two views into depth, and depth into a terrain
heightmap / point cloud for locomotion and grasping. It builds on the same
windowed normalized-correlation idea as the (now-correct) NCC template operator,
and on the geometric-transform ops used for rectification.

Convention: `left` and `right` are **rectified** grayscale images of equal shape
with horizontal epipolar lines, and a scene feature at left column ``c`` appears
in the right image at column ``c - d`` for disparity ``d >= 0`` (nearer surfaces
-> larger ``d``). Depth follows ``Z = focal * baseline / d``.

Reference: Scharstein & Szeliski, "A Taxonomy and Evaluation of Dense Two-Frame
Stereo Correspondence Algorithms", IJCV 2002 (public literature — reimplemented,
not derived from any product).
"""
from __future__ import annotations

import numpy as np
from lazy_scipy import ndimage

from backend_safe import _notice
from geometry_validation import integral_value

_INF = float("inf")

__all__ = ["disparity_map", "disparity_subpixel", "lr_consistency",
           "depth_from_disparity", "reproject_to_points",
           "census_transform", "disparity_census", "disparity_sgm",
           "speckle_filter", "fill_disparity", "disparity_confidence"]


def _shift_right_cols(R: np.ndarray, d: int) -> np.ndarray:
    """Return ``Rd`` with ``Rd[y, x] = R[y, x - d]`` (edge-replicated on the left)."""
    if d == 0:
        return R
    Rd = np.empty_like(R)
    Rd[:, d:] = R[:, :-d]
    Rd[:, :d] = R[:, :1]
    return Rd


def _prepare_pair(left, right, op):
    """有限な作業画像と無効画素のマスク。 / Finite working images and masks for invalid pixels."""
    L = np.asarray(left, np.float64)
    R = np.asarray(right, np.float64)
    if L.shape != R.shape or L.ndim != 2:
        raise ValueError("%s: left/right must be equal-shape 2-D arrays" % op)
    valid_l, valid_r = np.isfinite(L), np.isfinite(R)
    bad = ~(valid_l & valid_r)
    if bad.any():
        if not valid_l.any() or not valid_r.any():
            raise ValueError("%s: an image has no finite pixel (all NaN/inf)" % op)
        return np.where(valid_l, L, L[valid_l].mean()), np.where(valid_r, R, R[valid_r].mean()), bad, valid_l, valid_r
    if not L.size:
        raise ValueError("%s: an image has no finite pixel (empty)" % op)
    return L, R, bad, None, None


def _invalidate_matches(out, d, bad, other_valid, direction=-1, fill=np.nan):
    """選んだ対応点も検証する。 / Also invalidate a match to a missing correspondence."""
    out[bad] = fill
    if other_valid is not None:
        cols = np.arange(d.shape[1]) + direction * d
        out[~np.take_along_axis(other_valid, cols, axis=1)] = fill
    return out


def _validate_block(block):
    """Require a positive integer matching window. / 窓幅は正の整数に限る。"""
    try:
        block = integral_value(block, "block")
    except ValueError:
        raise ValueError("block must be a positive integer (got %r)" % (block,))
    if block < 1:
        raise ValueError("block must be a positive integer (got %r)" % (block,))
    return block


def _matching_window(block, shape):
    k = _validate_block(block)
    if k > min(shape):
        raise ValueError(
            "block must not exceed the image dimensions (got %r for shape %r)"
            % (k, shape))
    return k


def _cost_volume(L: np.ndarray, R: np.ndarray, max_disp: int, block: int,
                 method: str, edge_cost=None) -> np.ndarray:
    """Per-disparity matching cost volume ``vol[d, y, x]`` (lower = better).

    The same windowed SAD/SSD/(1-NCC) cost the winner-take-all matcher argmin's
    over — sharing it lets the sub-pixel refiner read the cost curvature."""
    H, W = L.shape
    k = _matching_window(block, L.shape)

    def box(a):
        return ndimage.uniform_filter(a, k, mode="nearest")

    D = min(int(max_disp), W if edge_cost is not None else W - 1)
    vol = np.empty((D + 1, H, W), np.float64)
    if method == "ncc":
        lz = L - box(L)
        el = box(lz * lz)
    for d in range(0, D + 1):
        Rd = _shift_right_cols(R, d)
        if method == "sad":
            vol[d] = box(np.abs(L - Rd))
        elif method == "ssd":
            vol[d] = box((L - Rd) ** 2)
        elif method == "ncc":
            rz = Rd - box(Rd)
            den = np.sqrt(np.maximum(el * box(rz * rz), 1e-12))
            vol[d] = 1.0 - box(lz * rz) / den          # 1 - NCC: 0 = perfect match
        else:
            raise ValueError("method must be sad|ssd|ncc, got %r" % method)
        # 端の補間には隣接する延長窓の値も使う。整数の勝者は画像内に限る。
        # Keep the padded neighbour for interpolation, and restrict integer winners to the image.
        if edge_cost is not None and d:
            edge_cost[:, d - 1] = vol[d, :, d - 1]
        vol[d, :, :d] = np.inf
    return vol


def _winning_disparities(L, R, max_disp, block, method):
    k = _matching_window(block, L.shape)
    D = min(int(max_disp), L.shape[1] - 1)
    # 視差候補が少ない場合は費用配列の方が作業領域を抑えられる。
    # For a short search, the cost volume can use less workspace.
    if D < 4:
        return _cost_volume(L, R, D, k, method).argmin(0)

    box_filter = ndimage.uniform_filter
    best = np.empty(L.shape)
    cost = np.empty_like(best)
    work = np.empty_like(best)
    winner = np.zeros(L.shape, dtype=np.intp)
    take = np.empty(L.shape, dtype=bool)
    nan = np.empty_like(take)
    if method == "ncc":
        lz = L - box_filter(L, k, mode="nearest")
        el = box_filter(lz * lz, k, mode="nearest")
        den = np.empty_like(best)
        rz = np.empty_like(best)
    for d in range(D + 1):
        Rd = _shift_right_cols(R, d)
        if method == "sad":
            np.subtract(L, Rd, out=work)
            np.abs(work, out=work)
            box_filter(work, k, output=cost, mode="nearest")
        elif method == "ssd":
            np.subtract(L, Rd, out=work)
            np.square(work, out=work)
            box_filter(work, k, output=cost, mode="nearest")
        elif method == "ncc":
            box_filter(Rd, k, output=rz, mode="nearest")
            np.subtract(Rd, rz, out=rz)
            np.multiply(rz, rz, out=work)
            box_filter(work, k, output=den, mode="nearest")
            np.multiply(el, den, out=den)
            np.maximum(den, 1e-12, out=den)
            np.sqrt(den, out=den)
            np.multiply(lz, rz, out=work)
            box_filter(work, k, output=cost, mode="nearest")
            np.divide(cost, den, out=cost)
            np.subtract(1.0, cost, out=cost)
        else:
            raise ValueError("method must be sad|ssd|ncc, got %r" % method)
        if d == 0:
            best, cost = cost, best
            continue
        cost[:, :d] = np.inf
        # 同点なら先の候補を残す。argmin は最初の NaN を選ぶ。
        # Keep the earlier candidate on ties. argmin selects the first NaN.
        np.less(cost, best, out=take)
        np.isnan(cost, out=nan)
        if nan.any():
            np.equal(best, best, out=take, where=nan)
        np.copyto(winner, d, where=take)
        np.minimum(best, cost, out=best)
    return winner


def disparity_map(left, right, max_disp: int = 16, block: int = 7,
                  method: str = "sad", reference: str = "left") -> np.ndarray:
    """Dense disparity by winner-take-all block matching.

    Parameters
    ----------
    left, right : (H, W) float arrays in [0, 1], rectified, same shape.
    max_disp    : largest disparity searched (0..max_disp inclusive).
    block       : matching window side (any positive integer no larger than the image).
    method      : 'sad' (default), 'ssd', or 'ncc' (zero-mean normalized).
    reference   : 'left' (default) indexes the map by left-image columns; 'right'
                  indexes it by right-image columns (the map needed for a
                  left-right consistency check — see :func:`lr_consistency`).

    Returns the per-pixel disparity (float, 0..max_disp). Border columns that
    never have full overlap are left at their best in-range match. Non-finite
    input pixels and matches to non-finite correspondence pixels return ``NaN``.
    非有限の対応画素も ``NaN`` を返す。
    """
    L, R, bad, valid_l, valid_r = _prepare_pair(left, right, "disparity_map")
    if reference == "right":
        # 右基準は左右を入れ替えて反転し、結果を反転して戻す。
        # For a right reference, swap and mirror the inputs, then mirror the result.
        L, R = R[:, ::-1], L[:, ::-1]
        mirrored = True
    elif reference == "left":
        mirrored = False
    else:
        raise ValueError("reference must be 'left' or 'right', got %r" % reference)
    if type(method) is not str or method not in ("sad", "ssd", "ncc"):
        d = _cost_volume(L, R, max_disp, block, method).argmin(0)
    else:
        d = _winning_disparities(L, R, max_disp, block, method)
    if mirrored:
        d = d[:, ::-1]
        return _invalidate_matches(d.astype(np.float64), d, bad, valid_l, direction=1)
    return _invalidate_matches(d.astype(np.float64), d, bad, valid_r)


def disparity_subpixel(left, right, max_disp: int = 16, block: int = 7,
                       method: str = "ssd") -> np.ndarray:
    """Disparity refined to sub-pixel precision by a parabola fit.

    Fits ``a·x² + b·x + c`` through the winning cost and its two neighbours and
    takes the parabola's vertex, so a surface whose true disparity is 5.4 reads
    ~5.4 instead of snapping to the integer 5. 'ssd'/'ncc' give a smoother cost
    curve than 'sad' and refine more accurately. Pixels whose winner sits at the
    search-range border keep their integer disparity. At the image border
    the padded neighbour cost can refine the match inward only. The integer
    winner identifies the correspondence pixel for the validity check.
    探索範囲端では整数視差を保ち、画像端では内向きだけに補間する。"""
    L, R, bad, _, valid_r = _prepare_pair(left, right, "disparity_subpixel")
    edge_width = min(max(0, int(max_disp)), L.shape[1])
    edge_cost = np.empty((L.shape[0], edge_width), dtype=L.dtype)
    vol = _cost_volume(L, R, max_disp, block, method, edge_cost=edge_cost)
    D = vol.shape[0]
    d = vol.argmin(0)
    dm = np.clip(d - 1, 0, D - 1)[None]
    at_edge = d[:, :edge_width] == np.arange(edge_width)
    dp = np.minimum(d + 1, D - 1)[None]
    c0 = np.take_along_axis(vol, d[None], 0)[0]
    cm = np.take_along_axis(vol, dm, 0)[0]
    cp = np.take_along_axis(vol, dp, 0)[0]
    np.copyto(cp[:, :edge_width], edge_cost, where=at_edge)
    denom = cm - 2.0 * c0 + cp                      # >0 at a convex minimum
    # ``np.where`` は**両方の枝を評価する**ので、平坦な領域(denom == 0)では
    # 捨てられる側で 0/0 が起き、値は正しいまま RuntimeWarning だけが漏れていた
    # (2026-09-06、ライトフィールドの PoC が拾った)。兄弟の
    # ``lightfield.lf_epi_slope`` は最初から ``np.divide(..., where=)`` で書いて
    # あり、族内で作法が食い違っていた。計算しない側は**計算しない**。
    ok = denom > 1e-12
    offset = np.zeros_like(denom, dtype=np.float64)
    np.divide(0.5 * (cm - cp), denom, out=offset, where=ok)
    np.clip(offset, -0.5, 0.5, out=offset)
    edge_offset = offset[:, :edge_width]
    np.minimum(edge_offset, 0.0, out=edge_offset, where=at_edge)
    interior = (d > 0) & (d < D - 1)
    out = d.astype(np.float64) + np.where(interior, offset, 0.0)
    return _invalidate_matches(out, d, bad, valid_r)


def lr_consistency(disp_left, disp_right, max_diff: float = 1.0):
    """Left-right consistency mask (True = disparity is trustworthy).

    A correct left disparity ``dL`` at column ``x`` should be echoed by the
    right-referenced map at the matched column ``x - dL``. Where the two disagree
    by more than *max_diff* the pixel is an occlusion or a mismatch and should be
    dropped. Pass the ``reference='left'`` and ``reference='right'`` disparity
    maps of the same pair."""
    dL = np.asarray(disp_left, np.float64)
    dR = np.asarray(disp_right, np.float64)
    if dL.shape != dR.shape or dL.ndim != 2:
        raise ValueError("disparity maps must be equal-shape 2-D arrays")
    W = dL.shape[1]
    xx = np.arange(W)[None, :]
    xr_raw = np.round(xx - dL).astype(int)
    # a matched column outside [0, W) has no correspondence to check -> not
    # trustworthy (clamping it to column 0 would fabricate an agreement on the
    # left overlap-free margin, which is exactly what this check must reject).
    valid = (xr_raw >= 0) & (xr_raw < W)
    xr = np.clip(xr_raw, 0, W - 1)
    dR_at = np.take_along_axis(dR, xr, axis=1)
    return valid & (np.abs(dL - dR_at) <= float(max_diff))


def depth_from_disparity(disp, focal: float = 1.0, baseline: float = 1.0,
                         min_disp: float = 1e-6, doffs: float = 0.0) -> np.ndarray:
    """Metric depth ``Z = focal * baseline / (disparity + doffs)``.

    Pixels with ``disparity + doffs <= min_disp`` (no measurable parallax ->
    infinitely far / unmatched), NaN or negative infinity are returned as ``inf``
    with the default threshold. Use positive, finite ``focal`` and ``baseline``,
    and finite effective disparity above ``min_disp`` for a measured depth.
    A positive infinite effective disparity can produce zero depth and triggers a
    warning, as does invalid calibration. Mask such disparities before conversion.

    焦点距離と基線は有限かつ正、計測に使う補正後の視差は有限かつ ``min_disp`` より大きくする。
    補正後の視差が正の無限大だと深度が 0 になり得るため、無効な校正値と同様に警告する。
    既定のしきい値では NaN・負の無限大・しきい値以下の視差は欠測として ``inf`` を返す。

    ``doffs`` is the **principal-point offset** ``cx_right - cx_left`` in pixels.
    It is 0 only when the two rectified cameras share a principal point; real
    rectified benchmark data usually does not. Middlebury 2014, for instance,
    ships a per-scene ``doffs`` and defines depth as
    ``Z = baseline * f / (d + doffs)``.

    ★**Leaving it out does not just scale the scene, it bends it.** Measured on
    the Middlebury *motorcycle* pair (``f`` 994.978 px, ``baseline`` 193.001 mm,
    ``doffs`` 31.086 px, ground-truth disparity 7.33 .. 59.91 px): dropping
    ``doffs`` puts every point 1.519 .. 5.243x too far, and **the best single
    scale factor cannot repair it** — after fitting the optimal 0.3733 the
    residual is still 958.3 mm RMS on a 2889 mm depth range (33.2 %), with the
    far surfaces pushed +1676 mm out and the near ones pulled -926 mm in.
    A plane stops being a plane. See ``examples/poc_real_stereo_depth.py``.
    """
    d = np.asarray(disp, np.float64) + float(doffs)
    focal, baseline = float(focal), float(baseline)
    if not (0 < focal < _INF and 0 < baseline < _INF):
        _notice("depth_from_disparity", "focal and baseline must be positive and finite to measure depth.",
                slot="calibration")
    if np.fmax.reduce(d, axis=None, initial=-_INF) == _INF:
        _notice("depth_from_disparity", "effective disparity contains +inf, which can produce zero depth. "
                "Mark those pixels NaN before converting.", slot="disparity")
    z = np.full_like(d, _INF)
    np.divide(focal * baseline, d, out=z, where=d > min_disp)
    return z


def reproject_to_points(depth, fx: float = 1.0, fy: float = 1.0,
                        cx: float | None = None, cy: float | None = None):
    """Back-project a depth map to a camera-frame point cloud (N, 3) of finite
    points. Pinhole model: X = (u-cx)*Z/fx, Y = (v-cy)*Z/fy, Z = depth.

    Finite non-positive depths are retained and trigger a warning. Zero depth
    becomes the camera origin. Use :func:`camera.depth_to_points` to exclude
    non-positive and non-finite depths.
    有限な 0 以下の深度は警告して残す。0 はカメラ原点に写る。
    無効な深度を除くには :func:`camera.depth_to_points` を使う。
    """
    Z = np.asarray(depth, np.float64)
    H, W = Z.shape
    cx = (W - 1) / 2.0 if cx is None else cx
    cy = (H - 1) / 2.0 if cy is None else cy
    finite = np.isfinite(Z)
    zz = Z[finite]
    if zz.min(initial=_INF) <= 0:
        _notice("reproject_to_points", "finite non-positive depths are retained as points. "
                "Use camera.depth_to_points to exclude them.")
    v, u = np.nonzero(finite)
    xx = (u - cx) * zz / float(fx)
    yy = (v - cy) * zz / float(fy)
    return np.stack([xx, yy, zz], axis=1)


# --- census / illumination-robust matching ---------------------------------- #
def _popcount64(x: np.ndarray) -> np.ndarray:
    """Vectorized population count for a uint64 array (SWAR bit-twiddling)."""
    x = x.astype(np.uint64)
    m1 = np.uint64(0x5555555555555555)
    m2 = np.uint64(0x3333333333333333)
    m4 = np.uint64(0x0F0F0F0F0F0F0F0F)
    h01 = np.uint64(0x0101010101010101)
    x = x - ((x >> np.uint64(1)) & m1)
    x = (x & m2) + ((x >> np.uint64(2)) & m2)
    x = (x + (x >> np.uint64(4))) & m4
    return (x * h01) >> np.uint64(56)


def census_transform(img, window: int = 5) -> np.ndarray:
    """Census transform: encode each pixel by which of its neighbours it exceeds
    (Zabih & Woodfill, ECCV 1994).

    Returns a ``uint64`` code per pixel (window must be odd, ``window^2 - 1 <= 64``
    neighbours -> window <= 7). Because the code depends only on the *ordering* of
    intensities, it is invariant to any monotonic photometric change (gain +
    offset, vignetting) — which is exactly why census-based matching survives the
    left/right exposure differences that break raw SAD/SSD."""
    a = np.asarray(img, np.float64)
    if a.ndim != 2:
        raise ValueError("img must be 2-D")
    w = int(window)
    if w % 2 == 0 or w < 3:
        raise ValueError("window must be odd and >= 3")
    if w * w - 1 > 64:
        raise ValueError("window too large: %d neighbours exceed 64 bits" % (w * w - 1))
    pad = w // 2
    import native_kernels
    done = native_kernels.try_lists("census", [a], (*a.shape, w), a.shape)
    if done is not None:
        return done.astype(np.uint64)
    P = np.pad(a, pad, mode="edge")
    H, W = a.shape
    code = np.zeros((H, W), np.uint64)
    k = 0
    for dy in range(w):
        for dx in range(w):
            if dy == pad and dx == pad:
                continue
            neigh = P[dy:dy + H, dx:dx + W]
            bit = (a > neigh).astype(np.uint64) << np.uint64(k)
            code |= bit
            k += 1
    return code


def _census_cost_volume(Lc: np.ndarray, Rc: np.ndarray, D: int) -> np.ndarray:
    """端を延長した SGM のハミング距離。 / Edge-padded Hamming costs for SGM."""
    H, W = Lc.shape
    vol = np.empty((D + 1, H, W), np.float64)
    xor = np.empty_like(Lc)
    popcount = getattr(np, "bitwise_count", _popcount64)
    for d in range(D + 1):
        edge = min(d, W)
        np.bitwise_xor(Lc[:, :edge], Rc[:, :1], out=xor[:, :edge])
        np.bitwise_xor(Lc[:, edge:], Rc[:, :W - edge], out=xor[:, edge:])
        vol[d] = popcount(xor)
    return np.ascontiguousarray(np.moveaxis(vol, 0, -1))


def disparity_census(left, right, max_disp: int = 16, window: int = 5) -> np.ndarray:
    """Dense disparity by census + Hamming winner-take-all.

    Illumination-robust alternative to :func:`disparity_map`: matches the census
    codes (intensity *orderings*) instead of raw intensities, so a global gain /
    exposure difference between the two views no longer biases the match. Returns
    the per-pixel disparity (float, 0..max_disp), left-referenced. Non-finite
    correspondence pixels give NaN / 対応画素が非有限なら NaN。"""
    L, R, bad, _, valid_r = _prepare_pair(left, right, "disparity_census")
    Lc = census_transform(L, window)
    Rc = census_transform(R, window)
    W = Lc.shape[1]
    D = min(int(max_disp), W - 1)
    best_cost = np.full(Lc.shape, np.inf)
    best_disp = np.zeros(Lc.shape, np.intp)
    for d in range(D + 1):
        xor = Lc[:, d:] ^ Rc[:, :W - d]
        cost = np.bitwise_count(xor) if hasattr(np, "bitwise_count") else _popcount64(xor)
        current = best_cost[:, d:]
        better = cost < current
        current[better] = cost[better]
        best_disp[:, d:][better] = d
    return _invalidate_matches(best_disp.astype(np.float64), best_disp, bad, valid_r)


def _sgm_penalty(prev: np.ndarray, P1: float, P2: float) -> np.ndarray:
    """One SGM aggregation step for a line of pixels: ``prev`` is (M, D) previous
    path costs, returns the penalized term (M, D) already offset by ``min_d prev``."""
    mn = prev.min(1, keepdims=True)
    left = np.full_like(prev, np.inf)
    left[:, 1:] = prev[:, :-1] + P1
    right = np.full_like(prev, np.inf)
    right[:, :-1] = prev[:, 1:] + P1
    term = np.minimum(np.minimum(prev, left), np.minimum(right, mn + P2))
    return term - mn


def _aggregate_dir(C: np.ndarray, sy: int, sx: int, P1: float, P2: float) -> np.ndarray:
    """Aggregate the (H, W, D) cost volume along one cardinal path (sy, sx)."""
    H, W, _ = C.shape
    L = C.copy()
    if sx != 0:                                    # horizontal scan, vectorize over rows
        xs = range(1, W) if sx > 0 else range(W - 2, -1, -1)
        for x in xs:
            L[:, x, :] = C[:, x, :] + _sgm_penalty(L[:, x - sx, :], P1, P2)
    else:                                          # vertical scan, vectorize over cols
        ys = range(1, H) if sy > 0 else range(H - 2, -1, -1)
        for y in ys:
            L[y, :, :] = C[y, :, :] + _sgm_penalty(L[y - sy, :, :], P1, P2)
    return L


def _sgm_step_into(prev: np.ndarray, cost: np.ndarray, out: np.ndarray, tmp: np.ndarray,
                   P1: float, P2: float) -> None:
    """``out = cost + _sgm_penalty(prev, P1, P2)`` without temporaries (bit for bit the same).

    ★2026-11-09(binocular_disparity_ms の遅さの内訳): 1 歩ごとに ``full_like`` の一時配列を
    3〜4 枚作っていたのが集約の時間の大半だった。min は丸めの無い演算なので並べ方を変えても
    値は同じ、引き算と足し算は元と同じ順 —— 出力は bit 一致(tests/test_op_audit_optical_2026_11_09.py)。
    """
    mn = prev.min(1, keepdims=True)
    out[:, 0] = np.inf                                   # left = prev[d-1] + P1
    np.add(prev[:, :-1], P1, out=out[:, 1:])
    np.minimum(out, prev, out=out)
    tmp[:, -1] = np.inf                                  # right = prev[d+1] + P1
    np.add(prev[:, 1:], P1, out=tmp[:, :-1])
    np.minimum(tmp, mn + P2, out=tmp)
    np.minimum(out, tmp, out=out)
    np.subtract(out, mn, out=out)
    np.add(cost, out, out=out)


def _aggregate_dir_into(C: np.ndarray, S: np.ndarray, sy: int, sx: int,
                        P1: float, P2: float) -> None:
    """Aggregate one direction using only its previous row/column and add to ``S``."""
    H, W, _ = C.shape
    if sx != 0:
        lines, n, first = (lambda i: C[:, i, :]), W, (0 if sx > 0 else W - 1)
        sl = lambda i: (slice(None), i, slice(None))     # noqa: E731
        order = range(1, W) if sx > 0 else range(W - 2, -1, -1)
    else:
        lines, n, first = (lambda i: C[i, :, :]), H, (0 if sy > 0 else H - 1)
        sl = lambda i: (i, slice(None), slice(None))     # noqa: E731
        order = range(1, H) if sy > 0 else range(H - 2, -1, -1)
    prev = lines(first).copy()
    S[sl(first)] += prev
    cur = np.empty_like(prev)
    tmp = np.empty_like(prev)
    for i in order:
        _sgm_step_into(prev, lines(i), cur, tmp, P1, P2)
        S[sl(i)] += cur
        prev, cur = cur, prev


def disparity_sgm(left, right, max_disp: int = 16, window: int = 5,
                  P1: float = 5.0, P2: float = 50.0, paths: int = 4) -> np.ndarray:
    """Semi-Global Matching disparity (Hirschmüller, CVPR 2005 / PAMI 2008).

    Aggregates a census matching cost along several 1-D paths under a smoothness
    penalty (``P1`` for a +/-1 disparity step, ``P2`` for larger jumps), then takes
    the winner. The path aggregation approximates a 2-D smoothness prior, so the
    result has far fewer isolated mismatches than the raw winner-take-all
    :func:`disparity_census` / :func:`disparity_map` — the standard high-quality
    passive-stereo method. ``paths`` is 2 (horizontal only) or 4 (cardinal, the
    default 4-path variant). Returns per-pixel disparity (float), left-referenced.

    Non-finite input: an image with **no** finite pixel raises ``ValueError``; for a
    partly non-finite pair the pixels that are NaN/inf in either image come back as
    ``NaN`` (invalid). Paths use edge padding. A winning match outside the
    image or on a non-finite right correspondence returns ``NaN``.
    経路は端を延長して集約し、選んだ対応画素が画像外または非有限なら ``NaN``。"""
    if paths not in (2, 4):
        raise ValueError("paths must be 2 or 4")
    L, R, bad, _, valid_r = _prepare_pair(left, right, "disparity_sgm")
    D = min(int(max_disp), L.shape[1] - 1)
    C = _census_cost_volume(census_transform(L, window), census_transform(R, window), D)
    import native_kernels
    S = native_kernels.try_lists("path_costs", [C], (*C.shape, paths, P1, P2), C.shape)
    if S is None:
        dirs = [(0, 1), (0, -1)] + ([(1, 0), (-1, 0)] if paths == 4 else [])
        S = np.zeros_like(C)
        for sy, sx in dirs:
            _aggregate_dir_into(C, S, sy, sx, float(P1), float(P2))
    d = S.argmin(-1)
    cols = np.arange(d.shape[1]) - d
    bad |= cols < 0
    if valid_r is not None:
        bad |= ~np.take_along_axis(valid_r, np.maximum(cols, 0), axis=1)
    return np.where(bad, np.nan, d)


# --- disparity post-processing ---------------------------------------------- #
def speckle_filter(disp, max_diff: float = 1.0, min_size: int = 50):
    """Remove small speckle regions from a disparity map (Hirschmüller 2008 / the
    OpenCV ``filterSpeckles`` idea).

    Connects 4-neighbour pixels whose disparities differ by <= *max_diff* into
    regions and invalidates (sets to ``NaN``) any region with fewer than *min_size*
    pixels — the isolated mismatches a stereo matcher sprays into textureless or
    occluded areas. Returns ``(cleaned_disp, valid_mask)``."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import connected_components

    d = np.asarray(disp, np.float64)
    if d.ndim != 2:
        raise ValueError("disp must be 2-D")
    H, W = d.shape
    n = H * W
    ids = np.arange(n).reshape(H, W)
    edges_r, edges_c = [], []
    hor = np.abs(d[:, 1:] - d[:, :-1]) <= max_diff
    edges_r.append(ids[:, :-1][hor]); edges_c.append(ids[:, 1:][hor])
    ver = np.abs(d[1:, :] - d[:-1, :]) <= max_diff
    edges_r.append(ids[:-1, :][ver]); edges_c.append(ids[1:, :][ver])
    r = np.concatenate(edges_r) if edges_r else np.zeros(0, int)
    c = np.concatenate(edges_c) if edges_c else np.zeros(0, int)
    graph = csr_matrix((np.ones(r.size + c.size),
                        (np.concatenate([r, c]), np.concatenate([c, r]))), shape=(n, n))
    ncomp, labels = connected_components(graph, directed=False)
    sizes = np.bincount(labels, minlength=ncomp)
    valid = (sizes[labels] >= min_size).reshape(H, W)
    valid &= np.isfinite(d)               # a NaN input pixel is never a valid region
    out = d.copy()
    out[~valid] = np.nan
    return out, valid


def fill_disparity(disp, valid=None) -> np.ndarray:
    """Fill invalid disparities by row-wise interpolation, biased to the background.

    For each invalid pixel takes the nearer of its left/right valid neighbours in
    the same row and keeps the *smaller* disparity (the farther, background surface)
    — the standard hole-filling for occlusion gaps left by an L/R consistency check
    or :func:`speckle_filter`. ``valid`` is the trust mask; **the default is
    ``np.isfinite(disp)`` alone** — a measured 0 (a far surface) is legitimate and
    is kept, and ``+inf`` / ``-inf`` count as holes just like ``NaN``. (★The line
    here used to say "finite & positive", which the code never did; the mismatch
    was found on 2026-09-08 while feeding it real Middlebury ground truth, whose
    holes are ``+inf`` rather than the ``NaN`` its distributor documents. See
    ``examples/poc_real_stereo_depth.py``.) Rows with no valid pixel stay ``NaN``.
    Returns the filled map."""
    d = np.asarray(disp, np.float64).copy()
    if d.ndim != 2:
        raise ValueError("disp must be a 2-D (H, W) map")
    if valid is None:
        valid = np.isfinite(d)            # a measured 0 disparity (far surface) is
    else:                                 # legitimate; only NaN/inf is a hole here.
        valid = np.asarray(valid, bool)
        if valid.shape != d.shape:
            raise ValueError("valid mask shape %r != disp shape %r" % (valid.shape, d.shape))
    H, W = d.shape
    cols = np.arange(W)[None, :]
    # forward fill: index of last valid pixel at or before each column (-1 if none)
    fidx = np.where(valid, cols, -1)
    fidx = np.maximum.accumulate(fidx, axis=1)
    # backward fill: index of next valid pixel at or after each column (W if none)
    bidx = np.where(valid, cols, W)
    bidx = np.minimum.accumulate(bidx[:, ::-1], axis=1)[:, ::-1]
    rows = np.arange(H)[:, None]
    fval = np.where(fidx >= 0, d[rows, np.clip(fidx, 0, W - 1)], np.nan)
    bval = np.where(bidx < W, d[rows, np.clip(bidx, 0, W - 1)], np.nan)
    filled = np.fmin(fval, bval)                   # smaller = background; ignores NaN
    out = np.where(valid, d, filled)
    return out


def disparity_confidence(left, right, max_disp: int = 16, block: int = 7,
                         method: str = "ssd", *, disparity=None) -> np.ndarray:
    """Per-pixel matching confidence in [0, 1] from the cost curve (PKRN-style).

    Peak-ratio confidence: compares the winning cost ``c1`` with the best cost
    ``c2`` *outside a +/-1 window of the winner* (the runner-up basin), so
    ``conf = 1 - (c1+eps)/(c2+eps)``. A sharp, isolated minimum (well-textured pixel)
    gives ``conf -> 1``; a flat or repetitive cost curve, where a rival disparity is
    almost as good (textureless region, the disparity is untrustworthy), gives
    ``conf -> 0``. A missing sample in either winning window or an absent competing
    basin gives zero confidence. Mark known unusable samples (including clipped
    pixels) with NaN. Returns an (H, W) float array.

    Pass a left-referenced ``disparity`` map to check an estimate from another
    matcher, such as Census or SGM. The estimate must round to the same integer
    disparity as the block winner in both directions. A larger reverse disparity
    suggests an occlusion. All disagreements and invalid estimates score zero.
    Agreement can still occur for a wrong match on repeated texture, and the check
    does not verify the fractional part of a subpixel estimate.

    勝った窓に無効画素がある場合や比較対象がない場合は信頼度ゼロ。飽和などの
    既知の無効画素は NaN にする。``disparity`` を渡すと整数に丸めた視差を
    左右両方向のブロック照合で検証する。逆方向の視差が大きい場合は遮蔽の可能性がある。
    不一致や無効な視差はゼロ。反復模様での誤一致やサブピクセル精度は判定できない。
    """
    L, R, bad, valid_l, valid_r = _prepare_pair(left, right, "disparity_confidence")
    if disparity is not None:
        disparity = np.asarray(disparity, np.float64)
        if disparity.shape != L.shape:
            raise ValueError("disparity must have the same shape as left/right")
    vol = _cost_volume(L, R, int(max_disp), block, method)
    D = vol.shape[0]
    d1 = vol.argmin(0)
    c1 = np.take_along_axis(vol, d1[None], axis=0)[0]
    exclude = np.clip(d1[None] + np.arange(-1, 2)[:, None, None], 0, D - 1)
    np.put_along_axis(vol, exclude, np.inf, axis=0)
    c2 = vol.min(0)
    del vol
    eps = 1e-6
    conf = np.where(np.isfinite(c2), 1.0 - (c1 + eps) / (c2 + eps), 0.0)
    conf = np.clip(conf, 0.0, 1.0)
    if valid_r is not None:
        # 偶数窓は左右両方向の範囲を覆い、NCC は平均除去と集計の窓を覆う。
        # Cover both orientations of even windows and both averaging stages of NCC.
        radius = (int(block) // 2) * (2 if method == "ncc" else 1)
        size = 2 * radius + 1
        bad |= ~ndimage.minimum_filter(valid_l, size=size, mode="nearest")
        support_r = ndimage.minimum_filter(valid_r, size=size, mode="nearest")
        _invalidate_matches(conf, d1, bad, support_r, fill=0.0)
    if disparity is not None:
        columns = np.arange(L.shape[1])
        agrees = ((np.rint(disparity) == d1) & (disparity >= 0) &
                  (disparity <= np.minimum(columns, D - 1)))
        # 逆向きにも同じ対応点を選ぶ必要がある。 / The reverse winner must select the same pair.
        reverse = disparity_map(left, right, max_disp, block, method, reference="right")
        conf[~(agrees & lr_consistency(d1, reverse, max_diff=0))] = 0.0
    return conf
