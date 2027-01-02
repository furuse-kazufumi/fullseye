"""Measurement primitives (numpy + scipy) — line intensity profiles and simple
geometry, the "measure" tools a vision IDE provides. Points are (row, col)."""
from __future__ import annotations

import numpy as np
from numpy import arctan2 as _arctan2, degrees as _degrees
from geometry2d import _coordinate_delta
from geometry_validation import _notice_no_direction
from geompred import angle_wrap
from backend_safe import require_int_param, require_positive_finite
from reasons import _reason

__all__ = ["line_profile", "distance", "angle", "profile_stats",
           "region_perimeter_estimate",
           "fit_line", "fit_circle", "fit_circle_geometric", "roundness_profile",
           "fit_curve_principal_axis", "fit_ellipse", "fit_rectangle2",
           "fit_rectangle2_lsq"]


def line_profile(image, p0, p1, num=None):
    """Intensity along the segment p0 -> p1 (bilinear sampled). Returns a 1-D array
    (gray) or an (N, channels) array (color). ``num`` defaults to the pixel length.
    An empty image raises ``ValueError``. Samples outside the picture take the value of the
    nearest edge pixel, without a notice. ``num=0`` counts as not given.

    線分上の輝度を双一次補間で返す。空画像は ``ValueError``。絵の外の点には、いちばん近い縁の画素の値が入る(知らせは無い)。
    ``num=0`` は既定の数になる。
    """
    from scipy.ndimage import map_coordinates
    img = np.asarray(image, np.float64)
    if img.size == 0:
        raise ValueError("line_profile: image is empty — pass at least one pixel")
    if img.ndim not in (2, 3):
        raise ValueError("line_profile: image must be a 2-D or channel-last 3-D array")
    (y0, x0), (y1, x1) = p0, p1
    n = int(num) if num else int(np.hypot(_coordinate_delta(y1, y0), _coordinate_delta(x1, x0))) + 1
    ys = np.linspace(float(y0), float(y1), n)
    xs = np.linspace(float(x0), float(x1), n)
    if img.ndim == 2:
        return map_coordinates(img, [ys, xs], order=1, mode="nearest")
    return np.stack([map_coordinates(img[..., c], [ys, xs], order=1, mode="nearest")
                     for c in range(img.shape[2])], axis=-1)


def distance(p0, p1) -> float:
    """Euclidean distance between two (row, col) points."""
    return float(np.hypot(_coordinate_delta(p1[0], p0[0]), _coordinate_delta(p1[1], p0[1])))


class _AnglePointError(IndexError, ValueError):
    """A point lacks a row or column coordinate / 点の行または列座標が欠けている。"""


def angle(p0, p1, ref=None) -> float:
    """Angle of the segment p0 -> p1 in degrees (image y downward), in (-180, 180].

    With *ref*, a reference angle in degrees, the same direction is given in ``[ref - 180, ref + 180)`` (``angle_wrap``).
    Coincident points have no direction. They return the
    legacy arctangent value, typically 0 degrees (rightward for a real segment),
    wrapped if requested.
    An empty or incomplete point raises an error catchable as either
    ``IndexError`` or ``ValueError``.

    一致点では方向が定まらず、従来の逆正接の値（通常は右向きの 0 度）を返す。
    ``ref`` があれば同じ範囲変換を適用する。空または座標の足りない点は
    ``IndexError`` と ``ValueError`` のどちらでも捕捉できる例外を送出する。
    """
    try:
        dr, dc = _coordinate_delta(p1[0], p0[0]), _coordinate_delta(p1[1], p0[1])
    except IndexError as exc:
        raise _AnglePointError("angle: p0 and p1 must each have a row and column; a point is empty or incomplete") from exc
    if dr == 0 and dc == 0:
        _notice_no_direction("angle", "value")
    a = float(_degrees(_arctan2(dr, dc)))
    if ref is not None:
        return angle_wrap(a, ref)
    return 180.0 if a == -180.0 else a


def profile_stats(prof) -> dict:
    """min / max / mean / and the index of the strongest edge (|gradient| peak).

    1 点の profile には推定できる勾配がないため ``edge_at=0`` と定義する。
    A one-sample profile has no estimable gradient, so its documented sentinel is
    ``edge_at=0``; its finite sample still defines min, max, and mean. Empty input
    is rejected with a named ``ValueError``.
    """
    p = np.asarray(prof, np.float64)
    n = len(p)
    if n == 0:
        raise ValueError("profile_stats: prof is empty — pass at least one sample")
    trace = p if p.ndim == 1 else p.mean(-1)
    edge_at = 0
    if n > 1:
        if not np.isfinite(trace).all():
            # 非有限入力に対する従来の NumPy の位置規約も変えない。
            edge_at = int(np.argmax(np.abs(np.gradient(trace))))
        elif n == 2:
            edge_at = 0  # 前進差分と後退差分が同じなので先頭が tie-break。
        else:
            best = float(abs(trace[1] - trace[0]))
            inner = np.abs(trace[2:] - trace[:-2]) * 0.5
            inner_at = int(np.argmax(inner))
            if float(inner[inner_at]) > best:
                best = float(inner[inner_at])
                edge_at = inner_at + 1
            if float(abs(trace[-1] - trace[-2])) > best:
                edge_at = n - 1
    return {"n": int(n), "min": float(np.min(p)), "max": float(np.max(p)),
            "mean": float(np.mean(p)), "edge_at": edge_at}


def region_perimeter_estimate(region, method: str = "skimage") -> float:
    """Estimate a binary region's perimeter with an explicit estimator / 推定量を明示して領域の周囲長を測る。

    ``method='skimage'`` uses ``skimage.measure.perimeter`` with its four-neighbour
    convention, the same estimator used by the existing ``contlength`` and
    ``compactness`` operators for a single connected component. ``'crofton'`` uses
    ``skimage.measure.perimeter_crofton(..., directions=4)``. ``'chain'`` counts
    exposed four-direction pixel edges (a Freeman 4-chain length); it is available
    without scikit-image and is exact for an axis-aligned pixel square, but has a
    large positive bias for a circle.

    The value is in pixels and includes every foreground component and every hole.
    Foreground means ``region > 0.5``. An empty input (``region`` with zero
    elements) returns an empty perimeter (reason: without foreground pixels,
    no exposed edge exists to measure); its numeric value is ``0.0``.
    空の入力(``region`` が 0 要素)は空の周囲長を返す(理由: 前景画素が無く、測る
    露出辺も無い)。数値は ``0.0`` となる。これは普遍的に真な周囲長を選ぶのでは
    なく、次の *measurement convention* である:
    on the fixed closed-form probes (disc ``r=96``, square side ``128``), the
    ratios to truth are respectively ``1.0518 / 0.9922`` (``skimage``),
    ``1.0016 / 0.9459`` (``crofton``), and ``1.2799 / 1.0000`` (``chain``).
    Do not substitute its result into an existing feature threshold without
    revalidating that threshold.

    ``region`` must be a finite numeric 2-D array. Invalid dimensionality, values,
    or a method other than ``'skimage'``, ``'crofton'`` or ``'chain'`` raises
    ``ValueError``; the scikit-image methods raise ``ImportError`` when that
    optional dependency is unavailable. 既存 op の既定値は変更しない。推定量を
    選ぶ必要があるときだけ、この関数を明示して使う。
    """
    if method not in ("skimage", "crofton", "chain"):
        raise ValueError("region_perimeter_estimate: method must be 'skimage', 'crofton', or 'chain', got %r"
                         % (method,))
    try:
        arr = np.asarray(region)
    except Exception as exc:  # noqa: BLE001 - turn coercion failures into the API contract
        raise ValueError("region_perimeter_estimate: region must be a numeric 2-D array") from exc
    if arr.ndim != 2:
        raise ValueError("region_perimeter_estimate: region must be 2-D, got shape %r" % (arr.shape,))
    if arr.dtype.kind not in "biufc":
        raise ValueError("region_perimeter_estimate: region must be numeric, got dtype %s" % arr.dtype)
    if arr.dtype.kind == "c":
        raise ValueError("region_perimeter_estimate: region must be real-valued, got complex dtype")
    if not np.isfinite(arr).all():
        raise ValueError("region_perimeter_estimate: region contains NaN or infinity")
    mask = np.asarray(arr > 0.5, bool)
    if not mask.any():
        return 0.0
    if method == "chain":
        # Pixel-edge perimeter: every foreground/background transition is one
        # four-direction Freeman-chain step; image borders are background too.
        edges = (int(mask[0].sum()) + int(mask[-1].sum())
                 + int(mask[:, 0].sum()) + int(mask[:, -1].sum())
                 + int(np.count_nonzero(mask[1:, :] != mask[:-1, :]))
                 + int(np.count_nonzero(mask[:, 1:] != mask[:, :-1])))
        return float(edges)
    try:
        from skimage import measure as skmeasure
    except ImportError as exc:
        raise ImportError("region_perimeter_estimate: method=%r requires scikit-image; use method='chain' or install scikit-image"
                          % method) from exc
    if method == "skimage":
        return float(skmeasure.perimeter(mask, neighborhood=4))
    return float(skmeasure.perimeter_crofton(mask, directions=4))


# --------------------------------------------------------------------------- #
# Geometric primitive fitting — the sub-pixel metrology HALCON does with       #
# fit_line_contour_xld / fit_circle_contour_xld / fit_ellipse_contour_xld.     #
# Fit a line / circle / ellipse to a set of (row, col) points (e.g. an XLD     #
# edge contour) by classical least squares; return the geometric parameters    #
# plus an honest RMS residual. Fail-closed: malformed or degenerate input       #
# raises ValueError rather than returning a meaningless fit.                    #
# --------------------------------------------------------------------------- #
def _as_points(points, min_n: int, name: str = "points") -> np.ndarray:
    p = np.asarray(points, np.float64)
    if p.ndim != 2 or p.shape[1] != 2:
        raise ValueError(f"{name} must be an (N, 2) array of (row, col); got shape {p.shape}")
    if not np.all(np.isfinite(p)):
        raise ValueError(f"{name} contains non-finite values")
    if len(p) < min_n:
        raise ValueError(f"{name} needs >= {min_n} points to fit; got {len(p)}")
    return p


def _centre_and_scale(p: np.ndarray, what: str):
    """Centroid ``(mx, my)`` and RMS radius ``scale`` of (row, col) points.

    ★2026-11-05 敵対的検証 N6/N8: 当てはめは重心を引いて ``scale`` で割った座標で解く。
    生の座標のまま ``x²`` を組むと、画像上の位置(オフセット 6000 px)で楕円の軸が 2 % ずれ、
    小さい物体(半径 8e-7)を絶対の床 ``1e-12`` で「退化」と捨てていた。退化(一致点)の判定は
    座標の大きさに対する相対量(丸めの屑 ~ eps·|p| の 450 倍)で行う。
    """
    y, x = p[:, 0], p[:, 1]
    mx, my = float(x.mean()), float(y.mean())
    xc, yc = x - mx, y - my
    scale = float(np.sqrt(np.mean(xc * xc + yc * yc)))
    mag = float(np.max(np.abs(p)))
    if not np.isfinite(scale) or scale == 0.0 or scale <= 1e-13 * mag:
        raise ValueError(f"points are coincident; no {what} is defined")
    return mx, my, xc, yc, scale


def _plus_90(ang: float) -> float:
    """[-90, 90) に畳んだ軸の角の下端だけを +90 に移し、(-90, 90] にする。

    垂直な軸が丸めで -90 と +90 に分かれないよう、:func:`_half_turn_angle` と同じ 1e-9 度の幅で
    寄せる。それ以外の角は 1 ビットも変えない(_half_turn_angle に替えると最後の桁が動く)。"""
    return 90.0 if ang + 90.0 < 1e-9 else ang


def fit_line(points) -> dict:
    """Total-least-squares line fit to (row, col) points — orthogonal regression via
    SVD, minimising the perpendicular distance (unlike y-on-x regression, it is
    isotropic and handles vertical lines). Returns a point on the line ``(cy, cx)``,
    a unit direction ``(dy, dx)``, the image-plane angle in degrees (y downward,
    in (-90, 90]), and the RMS orthogonal residual. Raises ``ValueError`` on < 2
    points or a coincident cluster with no defined direction. Nearly equal point
    spreads give a sampling-dependent line direction.
    点の広がりがほぼ等しい場合は点の配置で直線の向きが変わる。
    """
    p = _as_points(points, 2, "points")
    y, x = p[:, 0], p[:, 1]
    # 一致点の判定は座標の大きさに対する相対量(以前は s[0] <= 1e-12 の絶対量で、
    # 長さ 1e-13 の正しい線分を「一致点」と捨てていた。敵対的検証 2026-11-05 N6 の兄弟)。
    mx, my, _xc, _yc, _scale = _centre_and_scale(p, "line direction")
    _, s, vt = np.linalg.svd(np.column_stack([x - mx, y - my]),
                             full_matrices=False)  # full_matrices=False: U は捨てるのに (N,N) を確保していた(2026-09-06 実測 20000 点で 3.73 s / 3.2 GB → 0.88 ms、Vt はビット一致)
    dx, dy = float(vt[0, 0]), float(vt[0, 1])          # unit direction (col, row)
    resid = (x - mx) * (-dy) + (y - my) * dx           # signed perpendicular distance
    ang = np.degrees(np.arctan2(dy, dx))
    ang = _plus_90(((ang + 90.0) % 180.0) - 90.0)      # direction is a line, not a ray
    return {"cy": my, "cx": mx, "dy": dy, "dx": dx,
            "angle_deg": float(ang), "rms": float(np.sqrt(np.mean(resid ** 2)))}


def fit_circle(points) -> dict:
    """Algebraic (Kåsa / Coope) least-squares circle fit to (row, col) points: solve
    ``x² + y² = 2·cx·x + 2·cy·y + c`` in the least-squares sense — exact for points
    on a circle, and a standard robust estimator under moderate noise (Coope 1993).
    Returns centre ``(cy, cx)``, ``r``, and the RMS radial residual. Raises
    ``ValueError`` on < 3 points or a collinear/degenerate set (no finite circle).
    This algebraic fit is biased on short noisy arcs; use
    :func:`fit_circle_geometric` to minimise geometric radial distances."""
    p = _as_points(points, 3, "points")
    y, x = p[:, 0], p[:, 1]
    # ★2026-11-05 敵対的検証 N6: 重心を引き RMS 半径で割った座標で解く。生の座標では
    # x²+y² の桁落ちでオフセット 1e6 の r=2 が 2.00003 になり、r² <= 1e-12 の絶対の床で
    # 半径 8e-7 の円を「退化」と捨てていた。退化の判定はいずれも相対量。
    mx, my, xc, yc, scale = _centre_and_scale(p, "circle")
    # Collinear points admit only an infinite-radius (line) "circle": the algebraic
    # system is rank-deficient. Reject it explicitly (perpendicular spread ~ 0).
    _, sv, _ = np.linalg.svd(np.column_stack([xc, yc]),
                             full_matrices=False)  # U は捨てる(2026-09-06)
    if sv[1] <= 1e-9 * sv[0]:
        raise ValueError("points are collinear or coincident; no circle fit")
    u, v = xc / scale, yc / scale                      # 無次元(RMS 半径 1)
    a_mat = np.column_stack([2.0 * u, 2.0 * v, np.ones(len(u))])
    sol, *_ = np.linalg.lstsq(a_mat, u * u + v * v, rcond=None)
    cu, cv, c = float(sol[0]), float(sol[1]), float(sol[2])
    r2 = c + cu * cu + cv * cv                          # 無次元の r²
    if not np.isfinite(r2) or r2 <= 1e-12:
        raise ValueError("points are collinear or degenerate; no circle fit")
    cx, cy = mx + scale * cu, my + scale * cv
    r = float(scale * np.sqrt(r2))
    resid = np.hypot(x - cx, y - cy) - r
    return {"cy": cy, "cx": cx, "r": r, "rms": float(np.sqrt(np.mean(resid ** 2)))}


def fit_circle_geometric(points, *, max_iterations: int = 100,
                         radius_limit_factor: float = 1e6) -> dict:
    """短い円弧を含む ``(row, col)`` 点に幾何距離の最小二乗で円と半径を当てはめる。

    Kåsa's algebraic fit supplies the initial centre and radius, then a
    Levenberg--Marquardt solve minimises ``hypot(x-cx, y-cy) - r`` (Chernov &
    Lesort 2005).  Returns ``cy``, ``cx``, ``r``, geometric ``rms``,
    ``iterations`` and ``converged``. ``max_iterations`` is the maximum number
    of function evaluations. ``radius_limit_factor`` bounds the fitted radius
    relative to the point-cloud span; an exceeded bound is reported as
    ``ValueError`` instead of returning a line-like, effectively infinite
    circle. Non-finite, collinear, or fewer than three points are also rejected.
    """
    p = _as_points(points, 3, "points")
    initial = fit_circle(p)  # also performs the collinearity check
    return _refine_circle(p, initial, max_iterations, radius_limit_factor)


def _refine_circle(p, initial, max_iterations, radius_limit_factor, weight=None):
    """幾何距離の円フィットを共用 / Shared geometric fit with optional fixed weights."""
    from scipy.optimize import least_squares

    y, x = p[:, 0], p[:, 1]
    span = float(np.hypot(np.ptp(x), np.ptp(y)))
    if not isinstance(max_iterations, (int, np.integer)) or max_iterations < 1:
        raise ValueError("max_iterations must be a positive integer")
    lim = float(radius_limit_factor)
    if not np.isfinite(lim) or lim <= 1.0:
        raise ValueError("radius_limit_factor must be finite and > 1")

    def residual(q):
        d = np.hypot(x - q[0], y - q[1]) - q[2]
        return d if weight is None else d * weight

    sol = least_squares(residual, [initial["cx"], initial["cy"], initial["r"]],
                        method="lm", max_nfev=int(max_iterations),
                        ftol=1e-12, xtol=1e-12, gtol=1e-12)
    cx, cy, radius = map(float, sol.x)
    if (not np.all(np.isfinite(sol.x)) or radius <= 0.0
            or radius > lim * max(span, np.finfo(float).eps)):
        raise ValueError("geometric circle radius diverged; the arc is too line-like")
    res = residual(sol.x)
    return {"cy": cy, "cx": cx, "r": radius,
            "rms": float(np.sqrt(np.mean(res * res))),
            "iterations": int(sol.nfev), "converged": bool(sol.success)}


def _angular_samples(points, gap_limit):
    """角度順と角度幅を求める / Sort bearings and assign capped angular quadrature weights."""
    angle = np.mod(np.degrees(np.arctan2(points[:, 0], points[:, 1])), 360.0) % 360.0
    order = np.argsort(angle, kind="stable")
    angle = angle[order]
    distinct = np.all(angle[1:] > angle[:-1])
    if distinct:
        bearings = angle
    else:
        bearings, inverse, counts = np.unique(angle, return_inverse=True, return_counts=True)
    ends = np.r_[bearings[1:], bearings[0] + 360.0]
    gaps = ends - bearings
    spans = np.minimum(gaps, gap_limit)
    weight = (spans + np.roll(spans, 1)) / 2.0
    missing = gaps > gap_limit
    if not distinct:
        weight = weight[inverse] / counts[inverse]
    return order, angle, weight, np.column_stack((bearings[missing], ends[missing])), gaps


def _roundness_pixels(value, unit):
    """画素単位へ戻す / Convert to pixels and reject results outside float64 range."""
    with np.errstate(over="ignore"):
        pixels = value * unit
    if not np.all(np.isfinite(pixels)):
        raise ValueError("roundness_profile: measurement exceeds the float64 pixel range")
    return pixels


def _roundness_seed(p, gap_limit):
    """幾何円と初期の方位 / Initial geometric circle and bearings."""
    seed = fit_circle_geometric(p)
    if not seed["converged"]:
        raise ValueError("roundness_profile: reference circle did not converge")
    origin = np.array([seed["cy"], seed["cx"]])
    scale = seed["r"]
    local = (p - origin) / scale
    return origin, scale, local, _angular_samples(local, gap_limit)


def _roundness_geometry(seed, gap_limit):
    """角度加重の基準円と偏差 / Angularly weighted reference circle and its deviations."""
    origin, scale, local, (order, _, weights, _, _) = seed
    # 種円で固定した重みで再当てはめ / Refit using weights fixed about the seed circle.
    fit = _refine_circle(local[order], {"cy": 0.0, "cx": 0.0, "r": 1.0},
                         100, 1e6, np.sqrt(weights / weights.mean()))
    if not fit["converged"]:
        raise ValueError("roundness_profile: reference circle did not converge")
    center = np.array([fit["cy"], fit["cx"]])
    delta = local - center
    radial = np.hypot(delta[:, 0], delta[:, 1])
    if radial.min() <= np.finfo(float).eps * fit["r"]:
        raise ValueError("roundness_profile: bearing is undefined at the fitted centre")
    order, angle, weights, missing, gaps = _angular_samples(delta, gap_limit)
    deviation = (radial[order] - fit["r"]) * scale
    return origin + center * scale, fit["r"] * scale, deviation, order, angle, weights, missing, gaps


def _roundness_harmonics(angle, weights, deviation, high, *, preliminary=False):
    """重み付き調和回帰 / Weighted harmonic fit with a conditioning check."""
    phase = np.deg2rad(angle[:, None]) * np.arange(1, high + 1)
    design = np.column_stack((np.ones(len(angle)), np.cos(phase), np.sin(phase)))
    if preliminary:
        weighted = design.T * weights
        gram = weighted @ design
        spectrum = np.linalg.eigvalsh(gram)
        if spectrum[0] <= 1e-6 * spectrum[-1]:
            return None
        return design, np.linalg.solve(gram, weighted @ deviation)
    root_weight = np.sqrt(weights)
    coeffs, _, rank, _ = np.linalg.lstsq(design * root_weight[:, None],
                                       deviation * root_weight, rcond=0.001)
    return (design, coeffs) if rank == design.shape[1] else None


def _roundness_mad(values):
    """残差の中央値と MAD による尺度 / Residual median and Gaussian-consistent MAD scale."""
    median = np.median(values)
    return median, np.median(np.abs(values - median)) / 0.6744897501960817


def _roundness_centering_error(amplitude, min_radius):
    """中心ずれで生じうる動径変化 / Radial change from the estimated shift of the centre."""
    orders = np.arange(1, len(amplitude) + 1)
    return amplitude[0] * (orders @ amplitude) / min_radius


def _roundness_clip(design, deviation, weights, keep, floor, *, damp=False):
    """保持点で残差を再評価 / Recheck every residual against the fit on retained points."""
    n, ncoeff = design.shape
    cutoff = 5.5 * floor
    for iteration in range(8):
        count = int(keep.sum())
        if count < max(2 * ncoeff, 3 * n / 4):
            return None
        selected = design[keep]
        weighted = selected.T * weights[keep]
        normal = weighted @ selected
        if damp and iteration == 0:
            normal.flat[::ncoeff + 1] += 0.003 * normal[0, 0]
        try:
            coeffs = np.linalg.solve(normal, weighted @ deviation[keep])
        except np.linalg.LinAlgError:
            return None
        residual = deviation - design @ coeffs
        median, scale = _roundness_mad(residual)
        corrected = scale * np.sqrt(count / (count - ncoeff))
        retain = np.abs(residual - median) <= 5.5 * max(corrected, floor)
        if np.array_equal(retain, keep) and (iteration or not damp):
            # 局所の飛びを多くの次数で追わない / Penalize harmonic energy when comparing trial masks.
            high = (ncoeff - 1) // 2
            energy = coeffs[2:high + 1] @ coeffs[2:high + 1] + coeffs[high + 2:] @ coeffs[high + 2:]
            score = np.square(np.minimum(np.abs(residual), cutoff)).sum() + ncoeff * energy
            return (retain, coeffs, score, corrected) if 4 * n / 5 <= count < n else None
        keep = retain
    return None


def _roundness_strays(design, coeffs, deviation, angle, weights, gaps, radius, floor):
    """急な跳びを手掛かりに残差を再判定 / Use abrupt radial jumps to seed residual clipping."""
    n = len(deviation)
    residual = deviation - design @ coeffs
    if np.max(np.abs(residual)) <= floor:
        return None, False

    # 急な跳びは角度差でも補正 / Scale adjacent jumps for uneven angular spacing.
    opening = np.diff(angle, prepend=angle[-1] - 360.0)
    jump = np.diff(residual, prepend=residual[-1])
    spacing = np.maximum(1.0, opening / (3 * np.median(gaps)))
    scaled_jump = jump / spacing
    median, scale = _roundness_mad(scaled_jump)
    edges = np.flatnonzero(np.abs(scaled_jump - median) > 4.5 * max(scale, floor))
    if edges.size:
        # 中心ずれが滑らかなローブに作る残差を許容 / Allow smooth leakage from an offset centre.
        high = (len(coeffs) - 1) // 2
        amplitudes = np.hypot(coeffs[1:high + 1], coeffs[high + 1:])
        centering = _roundness_centering_error(amplitudes, max(radius + deviation.min(), floor))
        span = np.minimum(2.0, (high + 1) * np.deg2rad(opening[edges]))
        edges = edges[np.abs(scaled_jump[edges] - median) > centering * span / spacing[edges]]
    if len(edges) < 2:
        return None, bool(len(edges))

    # 近い逆向きの跳びを組にする / Pair nearby opposite jumps, starting with the shortest spans.
    ends = np.roll(edges, -1)
    spans = (ends - edges) % n
    paired = (jump[edges] * jump[ends] < 0.0) & (spans <= n // 5)
    keep = np.ones(n, dtype=bool)
    used = np.zeros(len(edges), dtype=bool)
    pairs = np.flatnonzero(paired)
    for idx in pairs[np.argsort(spans[pairs], kind="stable")]:
        end = (idx + 1) % len(edges)
        if not (used[idx] or used[end]):
            keep[np.arange(edges[idx], edges[idx] + spans[idx]) % n] = False
            used[idx] = used[end] = True

    clip_floor = max(floor, scale / np.sqrt(2.0))
    best = _roundness_clip(design, deviation, weights, keep, clip_floor)
    # 集中した大きな跳びは一つの区間として試す / Also try the span of a dense group of jumps.
    magnitude = np.abs(scaled_jump[edges] - median)
    strong = edges[magnitude >= 0.10 * magnitude.max()]
    extended = np.r_[strong, strong + n]
    last = np.searchsorted(extended, strong + (n + 4) // 5, side="right") - 1
    width = extended[last] - strong
    number = last - np.arange(len(strong)) + 1
    start = int(np.argmax(number * n - width))
    if number[start] >= max(2, (len(strong) + 1) // 2) and width[start] > 1:
        block = keep.copy()
        block[np.arange(strong[start], extended[last[start]]) % n] = False
        # 幅のある区間は区間外から推定 / Predict a cluster from outside its angular span.
        trials = () if best is not None and np.array_equal(best[0], block) else (True, False)
        for damp in trials:
            alternative = _roundness_clip(design, deviation, weights, block, clip_floor, damp=damp)
            if alternative is not None and (best is None or alternative[2] < best[2]):
                best = alternative
    if best is None:
        return None, True
    keep, coeffs, _, noise = best
    return (keep, coeffs, noise), False


def _roundness_seed_strays(seed, high, floor):
    """大きな飛びは種円の高調波で先に確認 / Screen conspicuous jumps with a harmonic fit about the seed."""
    _, radius, local, (order, angle, weight, missing, gaps) = seed
    if missing.size or len(gaps) < 3 * (2 * high + 1):
        return None
    radial = np.hypot(local[order, 0], local[order, 1])
    if radial.min() <= np.finfo(float).eps:
        return None
    deviation = (radial - 1.0) * radius
    jump = np.diff(deviation, prepend=deviation[-1])
    center, scale = _roundness_mad(jump)
    if np.max(np.abs(jump - center)) <= 7.0 * max(scale, floor):
        return None
    fit = _roundness_harmonics(angle, weight, deviation, high, preliminary=True)
    return None if fit is None else _roundness_strays(*fit, deviation, angle, weight, gaps, radius, floor)[0]


def _roundness_refit(p, center, radius, coeffs, high, gap_limit, tolerance):
    """残った点で円と周期形状を推定 / Refit the circle and periodic shape on the retained rows."""
    # 欠測の偏りを一次成分で補正 / Use the first harmonic to correct for uneven retained bearings.
    frequencies = np.arange(1, high + 1)
    for _ in range(5):
        shift = coeffs[[high + 1, 1]]
        center = center + shift
        radius += coeffs[0]
        delta = p - center
        theta = np.arctan2(delta[:, 0], delta[:, 1])
        phase = theta[:, None] * frequencies
        design = np.column_stack((np.ones(len(theta)), np.cos(phase), np.sin(phase)))
        radial = np.hypot(delta[:, 0], delta[:, 1])
        gram = design.T @ design
        try:
            coeffs = np.linalg.solve(gram, design.T @ (radial - radius))
        except np.linalg.LinAlgError:
            return None
        if np.max(np.abs(coeffs[[high + 1, 1]])) <= tolerance:
            break
    else:
        return None
    spectrum = np.linalg.eigvalsh(gram)
    if spectrum[0] <= 1e-6 * spectrum[-1]:
        return None
    radius += coeffs[0]
    coeffs[0] = 0.0
    if not np.isfinite(radius) or radius <= 0.0 or radial.min() <= np.finfo(float).eps * radius:
        return None
    order, angle, weights, missing, gaps = _angular_samples(delta, gap_limit)
    if gaps.max() >= 180.0 or len(gaps) < design.shape[1]:
        return None
    geometry = center, radius, radial[order] - radius, order, angle, weights, missing, gaps
    return geometry, (design[order], coeffs)


def _roundness_reasons(result, *, points, need, gap_deg, order, source, high, highest_order, suspect, fitted):
    """真円度と山の数に共通する理由。 / Reasons that hold back both the roundness and the lobe count."""
    found = []
    arcs = result["missing_arcs_deg"]
    if len(arcs):
        widest = arcs[int(np.argmax(arcs[:, 1] - arcs[:, 0]))]
        found.append(("partial_outline", widest, {"missing_deg": float(widest[1] - widest[0])}))
    strays = result["stray_indices"]
    if strays.size:
        found.append(("stray_points", None, {"count": int(strays.size)}))
    if suspect:
        found.append(("unresolved_jump", None, {}))
    if source is None:
        found.append(("order_limit_missing", None, {}))
    elif source > high:
        found.append(("order_limit_above_fit", None, {"limit": source, "max_order": high}))
    elif order is not None and order > source:
        found.append(("order_above_limit", None, {"found": order, "limit": source}))
    if points < need:
        found.append(("too_few_points", None, {"have": points, "need": need}))
    elif not len(arcs) and high > highest_order:
        found.append(("points_too_sparse", None, {"have": gap_deg, "need": 180.0 / high, "order": high}))
    elif not fitted and not len(arcs):
        found.append(("fit_failed", None, {"have": points}))
    return found


def roundness_profile(points, *, form_order=3, max_order=8, max_gap_deg=30.0,
                      source_max_order=None):
    """輪郭の真円度を測り、角度別の動径偏差と高調波成分を返す。

    入力は画素座標の (N,2) の (行, 列) 点列。マスクされた座標を含む行は除外し、
    完全に同じ点は一度だけ使う。有効な異なる点が三つ未満なら拒否する。
    ``status="ok"`` は点が一周そろい、外れ点が無いという意味だけを持つ。真円度を言い切れるのは
    ``roundness_confirmed`` が真の時、山の数を言い切れるのは ``lobe_count`` が None でない時。
    ``peak_to_valley_px`` は全部の点の幅で雑音を含み、``fitted_peak_to_valley_px`` は当てはめた形の幅。
    幾何距離の最小二乗円を基準とし、点の密集を補正する角度幅で重み付けする。
    偏差は外側が正で、角度は右が 0 度、画像上で時計回り。
    ``form_order`` 以下をうねりより低い形状成分とし、``max_order`` までの
    残りをうねりとする。欠測のある輪郭は ``coverage_status="partial_outline"``、点が半円内に
    収まる場合は ``"insufficient_coverage"`` とし、円と真円度は暫定値とする。
    欠測角度を補間せず、階数不足や極端な悪条件では高調波の結果を None とする。
    方位が十分にある全周輪郭では、当てはめ残差の急な跳びを調べ、除外候補を外して
    円と高調波を再推定する。``stray_indices`` は入力行の番号で、重複した除外点も列挙する。
    除外時は ``status="stray_points"`` になり、``coverage_status`` は残った方位の被覆を示す。
    狭いバリやへこみも除外候補になる。欠陥の評価には全点の ``peak_to_valley_px`` と
    該当行を確認する。``inlier_peak_to_valley_px`` は残った点だけの山谷差。
    両方とも同じ基準円を使う。
    ``noise_px`` は残差の MAD による推定。``fitted_peak_to_valley_px`` は観測方位上の
    当てはめ曲線の山谷差。``peak_to_valley_uncertainty_px`` はノイズと既知の次数上限を超える
    成分の RMS の和を 6 倍し、方位間で極値を外す上限を加えた目安。
    被覆と次数を確認でき、除外や未解決の跳びがなく、山谷差がこの不確かさを上回り、
    当てはめの MAD 尺度がノイズと帯域外 RMS の和の 2 倍を超える場合に ``roundness_confirmed`` が真になる。
    ローブ数には、測定と独立に分かっている次数上限 ``source_max_order`` が必要。
    等間隔に近い全周観測で、上限と当てはめ範囲を分解できる場合だけ確定する。
    最強の二成分の差がノイズと中心推定の影響の範囲内なら ``lobe_count`` は None、
    ``lobe_count_candidates`` はその二次数を振幅順に返す。
    ``lobe_count`` が 0 なのは、次数 2 以上のどの成分も山谷差が 1 px 未満という意味で、山が無いという意味ではない
    (山谷差 0.3 px の 3 山も 0 になる。小さな山は ``harmonic_amplitude_px`` で見る)。
    ローブ数を確定でき、観測点上のうねりの山谷差が 1 px 以上ならうねりを分解済みとする。

    ``status="ok"`` means only that the points go all the way round and none is a stray.
    The roundness is established when ``roundness_confirmed`` is true, and the number of
    lobes when ``lobe_count`` is not None. ``peak_to_valley_px`` is the range of all points
    and contains the noise. ``fitted_peak_to_valley_px`` is the range of the fitted shape.

    Measure a nearly circular, radially single-valued outline in pixel
    ``(row, col)`` coordinates. The reference is a geometric least-squares
    circle, with fixed angular weights computed about an initial geometric
    circle. Each bearing's weight is half the sum of its adjacent gaps, each
    capped at ``max_gap_deg`` (finite, in (0, 180]); ties share that weight.
    The same rule about the final centre weights the profile RMS and the
    regular harmonic fit. After rejection, the joint fit uses equal weights
    on retained points and adjusts the centre using the first harmonic.
    If that fit cannot establish a reference, it falls back to the angularly
    weighted geometric circle on those points.

    Returns ``center_rc``, ``radius_px``, ``reference_circle``,
    ``angle_deg`` (sorted, clockwise from +column), ``deviation_px``
    (positive outside), ``deviation_pct`` (of radius), ``rms_px``, and ``missing_arcs_deg``
    (open intervals exceeding the gap limit, possibly ending above 360).
    ``coverage_status`` is ``"ok"`` for full angular coverage at the requested gap
    limit, ``"partial_outline"`` when there are missing arcs, and
    ``"insufficient_coverage"`` when the bearings fit inside a semicircle.
    The circle and roundness values are provisional under either coverage flag.

    On a full outline with at least three distinct bearings per coefficient,
    abrupt adjacent differences in the harmonic residuals seed a robust refit.
    It clips departures above 5.5 robust scales, estimated from the data
    with a relative roundoff floor. ``stray_indices`` lists the zero-based
    original rows, including duplicates of rejected points. ``status`` is
    ``"stray_points"`` when rows were rejected and otherwise matches
    ``coverage_status``. A narrow burr or dent can be a real surface defect.
    Check those rows and ``peak_to_valley_px``, the observed range of all
    usable points. ``inlier_peak_to_valley_px`` gives the observed range of
    the retained points about the same reference. The arrays, RMS and gap
    fields describe the retained points.

    A joint sine/cosine fit on the measured bearings splits into
    ``form_px`` (DC through ``form_order``), ``waviness_px`` (higher orders
    through ``max_order``), and ``residual_px`` (unmodelled deviation).
    Orders must be integers with ``1 <= form_order < max_order``. The indexed
    ``harmonic_amplitude_px`` includes the absolute DC term at index zero.
    ``lobe_count_candidate`` is the strongest fitted order from 2 up whose
    individual peak to valley is at least 1 px, or zero if none reaches it.
    ``highest_resolved_order`` is the sampling limit: the largest integer
    order with more than two distinct bearings per cycle across the largest
    circular gap, including the seam and gaps below ``max_gap_deg``.
    ``source_max_order`` is an independently known, nonnegative integer upper
    bound on the outline's radial harmonic order about the reference centre.
    Finite bearings alone cannot rule out higher-order aliases. ``max_order``
    controls the fit. ``lobe_count`` confirms the candidate only with a known
    source bound inside the fitted band, a candidate within that bound, an
    entire fitted band inside the sampling limit, and full coverage with the
    largest bearing gap at most 1.25 times the smallest. Two orders within
    twice the larger of the residual scale and the amplitude error allowance,
    plus twice the estimated effect of centering, leave the count unset.
    ``lobe_count_candidates`` gives those two orders in decreasing amplitude
    order, the single leading candidate when separated, or an empty tuple.
    When the count is None, ``waviness_resolved`` is None. Otherwise it
    indicates whether the fitted waviness spans at least 1 px at the measured bearings.
    ``noise_px`` is the Gaussian-scaled median absolute deviation of the
    residuals, adjusted for fitted degrees of freedom. It is None when
    residual degrees of freedom are unavailable. ``fitted_peak_to_valley_px``
    is the fitted range at retained bearings. ``peak_to_valley_uncertainty_px``
    adds six times the noise budget to an upper bound on missed extrema
    between bearings from the fitted curvature. The noise budget is the
    residual noise scale plus the RMS of fitted orders above a known source
    bound, with a roundoff floor.
    ``roundness_confirmed`` requires full coverage, a known source bound
    within the fit and the whole fitted band within the sampling limit.
    It also requires at least three distinct bearings per fitted coefficient,
    a fitted span above the allowance, and a fitted MAD scale above twice
    the noise budget across those bearings. An outline with rejected points
    or unresolved abrupt jumps keeps its fitted span provisional.
    With insufficient coverage, too few independent samples, or relative
    singular values below 0.001, harmonic fields are None. Gaps receive no
    interpolated values.

    Raises ValueError for malformed points, non-finite usable coordinates,
    fewer than three distinct usable points, a degenerate or unconverged
    circle, a sample at its centre, results outside float64, or invalid parameters.

    ``reasons`` は決まらなかった答えの理由の並びで、全部決まれば空。``fullseye.explain_result(result)`` で文になる。
    ``reasons`` lists why an answer is undecided and is empty when nothing is left open.
    ``fullseye.explain_result(result, lang="en")`` puts it into words.
    """
    op = "roundness_profile"
    low = require_int_param(form_order, "form_order", op, minimum=1)
    high = require_int_param(max_order, "max_order", op, minimum=low + 1)
    source = (None if source_max_order is None else
              require_int_param(source_max_order, "source_max_order", op, minimum=0))
    gap_limit = require_positive_finite(max_gap_deg, "max_gap_deg", op)
    if gap_limit > 180.0:
        raise ValueError("roundness_profile: max_gap_deg must be in (0, 180]")
    usable = None
    if np.ma.isMaskedArray(points) and points.ndim == 2 and points.shape[1] == 2:
        usable = ~np.ma.getmaskarray(points).any(axis=1)
        points = points.data[usable]
    if np.iscomplexobj(points):
        raise ValueError("roundness_profile: points must be real")
    supplied = _as_points(points, 0)
    p, inverse = np.unique(supplied, axis=0, return_inverse=True)
    if len(p) < 3:
        raise ValueError(f"roundness_profile: needs >= 3 distinct usable points to fit; got {len(p)}")
    # 円の初期推定より先に正規化 / Normalize before the seed circle squares any coordinates.
    unit = float(np.ldexp(1.0, int(np.frexp(np.max(np.abs(p)))[1]) - 1))
    p = p / unit
    ncoeff = 2 * high + 1
    seed = _roundness_seed(p, gap_limit)
    center, radius, _, (order, _, _, _, _) = seed
    floor = 64.0 * np.finfo(float).eps * max(1.0, radius)
    stray_indices = np.empty(0, dtype=np.intp)
    reference = "geometric_least_squares"
    suspect = False
    clipped = _roundness_seed_strays(seed, high, floor)
    if clipped is None:
        center, radius, deviation, order, angle, weights, missing, gaps = _roundness_geometry(seed, gap_limit)
        fit = (_roundness_harmonics(angle, weights, deviation, high)
               if gaps.max() < 180.0 and len(gaps) >= ncoeff else None)
        if fit is not None and not missing.size and len(gaps) >= 3 * ncoeff:
            clipped, suspect = _roundness_strays(*fit, deviation, angle, weights, gaps, radius, floor)
    if clipped is not None:
        retain, coeffs, noise = clipped
        kept = np.ones(len(p), dtype=bool)
        kept[order] = retain
        rows = np.flatnonzero(~kept[inverse.ravel()])
        stray_indices = rows if usable is None else np.flatnonzero(usable)[rows]
        kept_points = p[kept]
        tolerance = max(floor, 1e-8 * radius, 0.1 * noise / np.sqrt(len(kept_points)))
        refit = _roundness_refit(kept_points, center, radius, coeffs, high, gap_limit, tolerance)
        if refit is None:
            geometry = _roundness_geometry(_roundness_seed(kept_points, gap_limit), gap_limit)
            _, _, dev, _, angles, weight, _, spacing = geometry
            fit = (_roundness_harmonics(angles, weight, dev, high)
                   if spacing.max() < 180.0 and len(spacing) >= ncoeff else None)
        else:
            geometry, fit = refit
            reference = "harmonic_least_squares"
        center, radius, deviation, order, angle, weights, missing, gaps = geometry
    largest_gap = float(gaps.max())
    # 最大間隔でも一周期に二点超 / Require over two bearings per cycle across the largest gap.
    highest_order = min((len(gaps) - 1) // 2, int(np.ceil(180.0 / largest_gap)) - 1)
    status = "partial_outline" if missing.size else "ok"
    if largest_gap >= 180.0:
        status = "insufficient_coverage"
    radius_px = float(_roundness_pixels(radius, unit))
    if radius_px <= 0.0:
        raise ValueError("roundness_profile: radius is too small to represent in float64 pixels")
    measured_span = float(np.ptp(deviation))
    raw_span = measured_span
    if stray_indices.size:
        delta = p - center
        raw_span = float(np.ptp(np.hypot(delta[:, 0], delta[:, 1])))
    rms = float(np.sqrt(np.average(deviation ** 2, weights=weights)))
    result = {"status": "stray_points" if stray_indices.size else status, "coverage_status": status,
              "reference_circle": reference, "stray_indices": stray_indices,
              "center_rc": _roundness_pixels(center, unit), "radius_px": radius_px,
              "angle_deg": angle, "deviation_px": _roundness_pixels(deviation, unit),
              "deviation_pct": deviation / radius * 100.0,
              "peak_to_valley_px": _roundness_pixels(raw_span, unit),
              "inlier_peak_to_valley_px": _roundness_pixels(measured_span, unit),
              "rms_px": _roundness_pixels(rms, unit),
              "missing_arcs_deg": missing, "form_px": None, "waviness_px": None,
              "residual_px": None, "harmonic_amplitude_px": None, "lobe_count": None,
              "lobe_count_candidate": None, "highest_resolved_order": highest_order,
              "waviness_resolved": None, "lobe_count_candidates": (), "noise_px": None,
              "fitted_peak_to_valley_px": None, "peak_to_valley_uncertainty_px": None,
              "roundness_confirmed": False, "reasons": []}
    shared = dict(points=len(gaps), need=3 * ncoeff, gap_deg=largest_gap, source=source, high=high,
                  highest_order=highest_order, suspect=suspect)

    def undecided(found, about):
        result["reasons"] += [_reason(code, about, where=where, **values) for code, where, values in found]

    if fit is None:
        found = _roundness_reasons(result, order=None, fitted=False, **shared)
        undecided(found, "roundness_confirmed")
        undecided(found, "lobe_count")
        return result
    design, coeffs = fit
    cos_coeff, sin_coeff = coeffs[1:high + 1], coeffs[high + 1:]
    terms = design[:, 1:high + 1] * cos_coeff + design[:, high + 1:] * sin_coeff
    form = coeffs[0] + terms[:, :low].sum(axis=1)
    wave = terms[:, low:].sum(axis=1)
    amplitude_local = np.r_[abs(coeffs[0]), np.hypot(cos_coeff, sin_coeff)]
    amplitude = _roundness_pixels(amplitude_local, unit)
    dominant = 2 + int(np.argmax(amplitude[2:]))
    candidate = dominant if amplitude[dominant] >= 0.5 else 0
    residual = deviation - form - wave
    fitted = form + wave
    fitted_span = float(np.ptp(fitted))
    result.update(form_px=_roundness_pixels(form, unit), waviness_px=_roundness_pixels(wave, unit),
                  residual_px=_roundness_pixels(residual, unit), harmonic_amplitude_px=amplitude,
                  lobe_count_candidate=candidate, lobe_count_candidates=(candidate,) if candidate else (),
                  fitted_peak_to_valley_px=_roundness_pixels(fitted_span, unit))
    found = _roundness_reasons(result, order=candidate, fitted=True, **shared)
    if len(gaps) <= ncoeff:
        undecided(found, "roundness_confirmed")
        undecided(found, "lobe_count")
        return result
    _, scale = _roundness_mad(residual)
    noise = scale * np.sqrt(len(gaps) / (len(gaps) - ncoeff))
    # 欠測で極値を外す上限 / Bound extrema missed between measured bearings.
    orders = np.arange(1, high + 1, dtype=float)
    angular_error = (np.deg2rad(largest_gap) / 2) ** 2 * (orders ** 2 @ amplitude_local[1:])
    out_of_band_rms = (float(np.linalg.norm(amplitude_local[source + 1:])) / np.sqrt(2.0)
                       if source is not None and source < high else 0.0)
    noise_budget = max(noise + out_of_band_rms, floor)
    uncertainty = 6 * noise_budget + angular_error
    resolvable = (not suspect and not stray_indices.size and source is not None
                  and candidate <= source <= high <= highest_order and status == "ok")
    confirmed = (resolvable and len(gaps) >= 3 * ncoeff and fitted_span > uncertainty
                 and _roundness_mad(fitted)[1] > 2 * noise_budget)
    result.update(noise_px=_roundness_pixels(noise, unit),
                  peak_to_valley_uncertainty_px=_roundness_pixels(uncertainty, unit),
                  roundness_confirmed=bool(confirmed))
    if not confirmed:
        undecided(found, "roundness_confirmed")
        if fitted_span <= uncertainty:
            undecided([("below_noise", None, {"measured": result["fitted_peak_to_valley_px"],
                                              "limit": result["peak_to_valley_uncertainty_px"]})], "roundness_confirmed")
        elif not found:
            undecided([("deviation_local", None, {"noise": result["noise_px"]})], "roundness_confirmed")
    error = max(3 * noise * np.sqrt(2.0 / (len(gaps) - ncoeff)), floor)
    rivals = amplitude_local[2:].copy()
    rivals[dominant - 2] = -1.0
    runner_up = 2 + int(np.argmax(rivals))
    centering_error = _roundness_centering_error(amplitude_local[1:], max(radius + deviation.min(), floor))
    separation = 2 * (max(noise, error) + centering_error)
    tied = (candidate > 0 and high > 2
            and amplitude_local[dominant] - amplitude_local[runner_up] <= separation)
    if tied:
        result["lobe_count_candidates"] = (dominant, runner_up)
    above_noise = amplitude_local[dominant] > error if candidate else amplitude[dominant] + error * unit < 0.5
    if resolvable and not tied and above_noise and largest_gap <= 1.25 * gaps.min():
        result.update(lobe_count=candidate, waviness_resolved=float(np.ptp(wave)) * unit >= 1.0)
        return result
    # 真円度だけに要る点数の条件は、山の数には当てはまらない。
    # The stricter point count applies to the roundness only.
    undecided([entry for entry in found if entry[0] != "too_few_points" or high > highest_order], "lobe_count")
    if tied:
        undecided([("rival_lobes", None, {"first": dominant, "second": runner_up})], "lobe_count")
    elif not above_noise:
        undecided([("lobes_near_noise", None, {"order": dominant, "measured": float(amplitude[dominant])})], "lobe_count")
    if not missing.size and largest_gap > 1.25 * gaps.min():
        undecided([("uneven_points", None, {"smallest": float(gaps.min()), "largest": largest_gap})], "lobe_count")
    return result


def fit_curve_principal_axis(points, degree: int = 2,
                             *, isotropy_ratio: float = 0.95) -> dict:
    """斜めの曲がった縁を主軸へ回してから多項式 ``y'=f(x')`` を当てはめる。

    Returns the image-plane ``angle_deg``, ``centroid`` (row, col), polynomial
    ``coefficients`` in NumPy's descending-power convention, orthonormal
    ``axes`` (rows are local x/y axes in col,row order), local coordinates,
    ``fitted_points`` in the original row/col frame, and a gradient-normalised
    geometric ``rms``. ``degree`` must be at least one and leave more samples
    than coefficients. A nearly round cloud (minor/major variance ratio at or
    above ``isotropy_ratio``) is rejected because its principal direction is
    undefined.
    """
    p = _as_points(points, 3, "points")
    degree = require_int_param(degree, "degree", "fit_curve_principal_axis", minimum=1)
    if degree < 1 or len(p) <= degree:
        raise ValueError("degree must be >= 1 with more points than coefficients")
    ratio_limit = float(isotropy_ratio)
    if not (0.0 < ratio_limit < 1.0):
        raise ValueError("isotropy_ratio must be in (0, 1)")
    xy = p[:, ::-1]
    center = xy.mean(0)
    _, s, vt = np.linalg.svd(xy - center, full_matrices=False)
    if s[0] <= np.finfo(float).eps * np.linalg.norm(xy - center) or (s[1] / s[0]) ** 2 >= ratio_limit:
        raise ValueError("point cloud is too isotropic; no principal axis is defined")
    if np.linalg.det(vt) < 0:
        vt[1] *= -1
    if vt[0, 0] < 0:
        vt *= -1
    local = (xy - center) @ vt.T
    coef = np.polyfit(local[:, 0], local[:, 1], degree)
    fitted_local = np.column_stack([local[:, 0], np.polyval(coef, local[:, 0])])
    fitted_xy = center + fitted_local @ vt
    slope = np.polyval(np.polyder(coef), local[:, 0])
    geometric = (local[:, 1] - fitted_local[:, 1]) / np.sqrt(1.0 + slope * slope)
    angle = _plus_90(float(((np.degrees(np.arctan2(vt[0, 1], vt[0, 0])) + 90) % 180) - 90))
    return {"angle_deg": angle, "centroid": center[::-1].copy(),
            "coefficients": coef, "axes": vt, "local_points": local,
            "fitted_points": fitted_xy[:, ::-1],
            "rms": float(np.sqrt(np.mean(geometric * geometric)))}


_ELLIPSE_GRAM_ROUNDOFF = 32 * np.finfo(float).eps


def fit_ellipse(points) -> dict:
    """Direct least-squares ellipse fit to (row, col) points — Halir & Flusser 1998,
    the numerically-stable form of Fitzgibbon 1996 that is guaranteed to return an
    ellipse-specific conic (never a hyperbola/parabola). Returns centre ``(cy, cx)``,
    the semi-major/minor axes ``ra >= rb``, the major-axis image-plane angle in
    degrees (y downward, in (-90, 90]), and the RMS algebraic residual of the
    unit-normalised conic. Raises ``ValueError`` on < 5 points or a point set that
    admits no ellipse (collinear / hyperbolic).
    For a circular fit the angle can depend on point spacing and roundoff.
    円に近い当てはめでは、点の配置や丸めによって角度が変わる。

    点が楕円を一意に決めない場合も拒否する / Reject conic systems with fewer than
    five independent constraints.
    """
    p = _as_points(points, 5, "points")
    y, x = p[:, 0], p[:, 1]
    # ★2026-11-05 敵対的検証 N8: Halir-Flusser の散布行列を生の座標で組むと、x⁴ と 1 が同じ
    # 行列に並び、画像上の位置だけで答えが変わっていた(ra=5, rb=4, 20° が中心 (6000,8000) で
    # 5.119 / 3.912 / 21.94°)。重心を引き RMS 半径で割った (u, v) で解いて戻す
    # (Hartley 正規化と同じ考え)。rms は従来どおり元の座標での単位正規化した 2 次曲線の残差。
    mx, my, xc, yc, sc = _centre_and_scale(p, "ellipse")
    un, vn = xc / sc, yc / sc
    d1 = np.column_stack([un * un, un * vn, vn * vn])  # quadratic part
    d2 = np.column_stack([un, vn, np.ones(len(un))])   # linear part
    s1, s2, s3 = d1.T @ d1, d1.T @ d2, d2.T @ d2
    try:
        t = -np.linalg.solve(s3, s2.T)
    except np.linalg.LinAlgError:
        raise ValueError("degenerate point set; no ellipse fit") from None
    m = s1 + s2 @ t
    # 二次項を一次項から分離した Gram 行列は少なくとも階数 2 が必要。
    # The projected quadratic Gram matrix needs rank >= 2; check the original
    # design only when cancellation could account for all its 2x2 minors.
    g00, g11, g22 = m[0, 0], m[1, 1], m[2, 2]
    scale = max(s1[0, 0], s1[2, 2])
    roundoff = _ELLIPSE_GRAM_ROUNDOFF * scale**2
    if (g00 * g11 - m[0, 1] ** 2 <= roundoff
            and g00 * g22 - m[0, 2] ** 2 <= roundoff
            and g11 * g22 - m[1, 2] ** 2 <= roundoff):
        # 設計列の尺度をそろえ、細い楕円の制約を残す / Equilibrate columns to retain thin ellipse constraints.
        design = np.column_stack((d1, d2))
        scales = np.max(np.abs(design), axis=0)
        np.divide(design, scales, out=design, where=scales != 0.0)
        if np.linalg.matrix_rank(design) < 5:
            raise ValueError("point set does not uniquely determine an ellipse")
    m = np.array([m[2] / 2.0, -m[1], m[0] / 2.0])      # premultiply by inv(C1)
    _evals, evecs = np.linalg.eig(m)
    evecs = np.real(evecs)                             # degenerate sets can yield complex evecs
    cond = 4.0 * evecs[0] * evecs[2] - evecs[1] ** 2   # 4ac - b² > 0 selects the ellipse
    valid = np.where(cond > 0)[0]
    if len(valid) == 0:
        raise ValueError("point set admits no ellipse (collinear or hyperbolic)")
    a1 = evecs[:, valid[0]]
    a2 = t @ a1
    a, b, c, d, e, f = (float(a1[0]), float(a1[1]), float(a1[2]),
                        float(a2[0]), float(a2[1]), float(a2[2]))
    m0 = np.array([[a, b / 2.0], [b / 2.0, c]])        # 2×2 quadratic form
    try:
        u0, v0 = np.linalg.solve(m0, [-d / 2.0, -e / 2.0])
    except np.linalg.LinAlgError:
        raise ValueError("degenerate ellipse conic; no centre") from None
    f_center = a * u0 * u0 + b * u0 * v0 + c * v0 * v0 + d * u0 + e * v0 + f
    lam, vec = np.linalg.eigh(m0)                      # ascending eigenvalues
    # The conic's overall sign is arbitrary (eigenvector direction), so test the
    # sign-invariant shape: same-signed eigenvalues => ellipse; the semi-axes are
    # sqrt(-f_center / lam), which must be real and positive.
    if lam[0] * lam[1] <= 0:
        raise ValueError("point set admits no ellipse (hyperbolic quadratic form)")
    ratios = -f_center / lam
    if not np.all(np.isfinite(ratios)) or np.any(ratios <= 0):
        raise ValueError("point set admits no ellipse (degenerate quadratic form)")
    axes = sc * np.sqrt(ratios)                        # a semi-axis per eigenvector (元の単位)
    imaj = int(np.argmax(axes))
    ra, rb = float(axes[imaj]), float(axes[1 - imaj])
    vmaj = vec[:, imaj]                                # (x, y) direction of the major axis
    ang = np.degrees(np.arctan2(float(vmaj[1]), float(vmaj[0])))
    ang = _plus_90(((ang + 90.0) % 180.0) - 90.0)
    x0, y0 = mx + sc * float(u0), my + sc * float(v0)
    # (u, v) = ((x-mx)/sc, (y-my)/sc) の 2 次曲線を sc² 倍して元の座標の係数へ戻す。
    coef = np.array([
        a, b, c,
        -2.0 * a * mx - b * my + d * sc,
        -b * mx - 2.0 * c * my + e * sc,
        a * mx * mx + b * mx * my + c * my * my - d * sc * mx - e * sc * my + f * sc * sc,
    ], np.float64)
    coef = coef / (np.linalg.norm(coef) or 1.0)
    resid = (coef[0] * x * x + coef[1] * x * y + coef[2] * y * y
             + coef[3] * x + coef[4] * y + coef[5])
    return {"cy": float(y0), "cx": float(x0), "ra": ra, "rb": rb,
            "angle_deg": float(ang), "rms": float(np.sqrt(np.mean(resid ** 2)))}


def _half_turn_angle(ang: float) -> float:
    """Fold an axis angle (deg) into ``(-90, 90]``; within 1e-9 deg of +-90 snaps to 90.

    An undirected axis is defined modulo 180 deg. ``((a + 90) % 180) - 90`` lands in
    ``[-90, 90)``, and floating-point noise on a vertical axis flipped it between
    ``-90`` and ``+90`` for the same rectangle (2026-11-09 probe)."""
    a = float(-((90.0 - float(ang)) % 180.0) + 90.0)        # (-90, 90]
    if abs(abs(a) - 90.0) < 1e-9:
        a = 90.0
    return a


def _rectangle_rms(pts, centre, long_axis, a_half, b_half) -> float:
    """RMS distance of (x, y) points to a rectangle outline (signed box SDF, Quilez)."""
    sdf = _rectangle_distances(pts, centre, long_axis, a_half, b_half)
    return float(np.sqrt(np.mean(sdf ** 2)))


def _rectangle_distances(pts, centre, long_axis, a_half, b_half):
    """矩形輪郭への符号付き距離。 / Signed distances to the rectangle outline."""
    u2 = long_axis
    v2 = np.array([-u2[1], u2[0]])
    rel = pts - centre
    qu = np.abs(rel @ u2) - a_half
    qv = np.abs(rel @ v2) - b_half
    return _rectangle_boundary_distance(qu, qv)


def _rectangle_boundary_rms(qu, qv):
    """境界までの距離の RMS / RMS distance to the rectangular boundary."""
    sdf = _rectangle_boundary_distance(qu, qv)
    return float(np.sqrt(np.mean(sdf ** 2)))


def _rectangle_boundary_distance(qu, qv):
    """半辺長からの差を境界距離に変換。 / Convert distances from the side lines into boundary distance."""
    return np.hypot(np.maximum(qu, 0.0), np.maximum(qv, 0.0)) + np.minimum(np.maximum(qu, qv), 0.0)


def _bounding_rectangle(hull):
    """凸包の各辺の向きで外接矩形を調べる / Test the bounding rectangle at each hull edge angle."""
    best = None
    for i in range(len(hull)):
        edge = hull[(i + 1) % len(hull)] - hull[i]
        norm = float(np.hypot(edge[0], edge[1]))
        if norm == 0.0:
            continue
        u = edge / norm
        v = np.array([-u[1], u[0]])
        pu, pv = hull @ u, hull @ v
        width, height = float(np.ptp(pu)), float(np.ptp(pv))
        area = width * height
        if best is None or area < best[0]:
            centre = ((pu.max() + pu.min()) / 2.0) * u + ((pv.max() + pv.min()) / 2.0) * v
            best = (area, width, height, u, centre)
    return best


def fit_rectangle2(points) -> dict:
    """Minimum-area oriented bounding rectangle of (row, col) points, via rotating
    calipers on the convex hull (an optimal min-area rectangle has one side
    collinear with a hull edge; Freeman & Shapira 1975). This is HALCON's
    ``smallest_rectangle2`` / OpenCV's ``cv2.minAreaRect`` (identical half sides
    in the 2026-11-09 probe), **not** the least-squares fit of HALCON
    ``fit_rectangle2_contour_xld`` — for that use :func:`fit_rectangle2_lsq`.

    Returns centre ``(cy, cx)``, the two half-side lengths ``l1 >= l2``, the
    long-side angle ``angle_deg`` and the RMS distance of the points to the
    rectangle boundary (~0 for points on a rectangle outline).

    Angle convention: ``atan2(d_row, d_col)`` of the long side in degrees with
    rows growing downward — i.e. **clockwise on screen**, the opposite sign of
    HALCON's ``phi`` (counter-clockwise). Range ``(-90, 90]``: a vertical long
    side is always ``+90.0`` (before 2026-11-09 the same rectangle came out as
    ``+90`` or ``-90`` depending on rounding). Other angles are not bit-identical to
    the pre-2026-11-09 values: the half-turn folding moves them by rounding only
    (434 of 2000 random rectangles, at most 2.8e-14 degrees).

    Limits: because it encloses every point, noise and outliers bias the sides
    outward — on a 40x20 half-side outline, sigma 0.5 px gives l1/l2 +4.3 %/+7.4 %,
    sigma 1 px +8 %/+15 %, and one far outlier turns l1 = 40 into 170.
    Raises ``ValueError`` on < 3 points, non-finite values or a collinear set.
    Tied minimum rectangles and equal side lengths make the angle ambiguous.
    最小面積が同じ矩形が複数ある場合や、辺長が等しい場合は角度が一意に決まらない。
    遠い原点の座標は局所化 / Distant coordinates are projected in a local frame.
    """
    from scipy.spatial import ConvexHull
    try:                                               # public since scipy 1.8
        from scipy.spatial import QhullError
    except ImportError:                                # older scipy
        from scipy.spatial.qhull import QhullError
    p = _as_points(points, 3, "points")
    pts = np.column_stack([p[:, 1], p[:, 0]])          # (x, y)
    # 遠い原点での投影の桁落ちを防ぐ / Keep distant coordinates local during the hull and projections.
    coord_scale = max(abs(pts[0, 0]), abs(pts[0, 1]))
    origin = pts[0] if coord_scale >= 1e5 else None
    if origin is not None:
        pts = pts - origin
    try:
        hull = ConvexHull(pts)
    except QhullError:
        raise ValueError("points are collinear or degenerate; no rectangle fit") from None
    _, w, ht, u, centre = _bounding_rectangle(pts[hull.vertices])
    # 短辺が座標の尺度に比べ極小なら、通常範囲の座標でも局所投影する。
    # A very thin rectangle can lose projected width at a modest origin too.
    if origin is None and min(w, ht) < 1e-5 * coord_scale:
        origin = pts[0]
        pts = pts - origin
        _, w, ht, u, centre = _bounding_rectangle(pts[hull.vertices])
    long_axis = u if w >= ht else np.array([-u[1], u[0]])
    a_half, b_half = max(w, ht) / 2.0, min(w, ht) / 2.0
    ang = _half_turn_angle(np.degrees(np.arctan2(float(long_axis[1]), float(long_axis[0]))))
    rms = _rectangle_rms(pts, centre, long_axis, a_half, b_half)
    if origin is not None:
        centre = centre + origin
    return {"cy": float(centre[1]), "cx": float(centre[0]), "l1": a_half, "l2": b_half,
            "angle_deg": float(ang), "rms": rms}


def _rectangle_lsq_state(pts, c, th, half, tc, span):
    """矩形の割当と重み / Compute side assignments, residuals and Tukey weights."""
    u = np.array([np.cos(th), np.sin(th)])
    v = np.array([-u[1], u[0]])
    rel = pts - c
    qu, qv = rel @ u, rel @ v
    # A side segment decides assignment. / 各点を近い辺の線分に割り当てる。
    du, dv = np.abs(qu) - half[0], np.abs(qv) - half[1]
    on_u = np.abs(du) + np.maximum(dv, 0.0) <= np.abs(dv) + np.maximum(du, 0.0)
    s_k = np.where(np.where(on_u, qu, qv) < 0.0, -1.0, 1.0)
    n = np.where(on_u[:, None], u, v) * s_k[:, None]
    r = np.einsum("ij,ij->i", n, rel) - np.where(on_u, half[0], half[1])
    # 重みは辺の延長ではなく線分までの距離で決める。
    # Use distance to the finite side to weight the signed normal residual.
    excess = np.maximum(np.where(on_u, dv, du), 0.0)
    residual = np.copysign(np.hypot(r, excess), r)
    # 有限な残差の中央値を作業配列で求める / Partition one scratch array for both medians.
    middle = len(r) // 2
    lower = (len(r) - 1) // 2
    work = residual.copy()
    work.partition((lower, middle))
    med = work[middle] if lower == middle else (work[lower] + work[middle]) * 0.5
    np.subtract(residual, med, out=work)
    np.abs(work, out=work)
    work.partition((lower, middle))
    mad = work[middle] if lower == middle else (work[lower] + work[middle]) * 0.5
    sc = max(1.4826 * mad, 1e-9 * span)
    z = residual / (tc * sc)
    w = np.where(np.abs(z) < 1.0, (1.0 - z * z) ** 2, 0.0)
    return rel, on_u, n, r, w, du, dv


def fit_rectangle2_lsq(points, max_iter: int = 50, tukey_c: float = 4.685, *, init=None) -> dict:
    """Robust least-squares rectangle fitted to outline points (row, col).

    Starts from :func:`fit_rectangle2` (min-area rectangle) of the points that
    are not isolated (8th-nearest-neighbour distance <= 3x the median; an
    outline is dense, a stray point is not), then alternates
    (1) assigning each point to the nearest of the 4 side segments and (2) one
    Gauss-Newton step on ``(cx, cy, theta, l1, l2)`` minimising the Tukey-
    weighted signed point-to-side distances (scale = 1.4826 * MAD, floored at
    1e-9 of the point span so an exact outline converges). This is the
    counterpart of HALCON ``fit_rectangle2_contour_xld`` (least squares with
    robust weights), which :func:`fit_rectangle2` is *not*.

    ``init`` (optional): a start rectangle as a dict with ``cy, cx, l1, l2,
    angle_deg`` (e.g. a nominal shape or an earlier fit). It replaces the
    min-area start, which is ambiguous for few points per side (two points on
    each side of a square also lie on a square turned by 45 deg).

    Measured (2026-11-09, half sides 40x20 at 25 deg, 2000 outline points,
    sigma 1 px): min-area l1/l2 = 43.18/23.05, this function within 0.1 px and
    0.1 deg; one far outlier (min-area l1 = 170) gets weight 0.

    Returns the keys of :func:`fit_rectangle2` (``cy, cx, l1 >= l2,
    angle_deg`` in ``(-90, 90]`` clockwise on screen, ``rms`` = RMS distance of
    the inlier points to their side) plus ``inlier_fraction`` (Tukey weight > 0)
    and ``iterations``. 残差と内点は最終矩形で評価 / Statistics describe the returned fit.

    Limits: the min-area start must put most points on the right side — a
    dense cluster of outliers (not isolated stray points) survives the start
    filter and drags the start too far. The points must sample all four sides; a side with no
    inlier keeps its min-area extent.

    Raises:
        ValueError: < 4 points, non-finite values, a collinear set, or
            ``max_iter`` / ``tukey_c`` not positive.
    """
    p = _as_points(points, 4, "points")
    if int(max_iter) < 1:
        raise ValueError(f"max_iter must be >= 1; got {max_iter!r}")
    tc = float(tukey_c)
    if not np.isfinite(tc) or tc <= 0.0:
        raise ValueError(f"tukey_c must be a finite positive number; got {tukey_c!r}")
    # 外接矩形は孤立した点 1 個で辺が伸びる(40 -> 170)。初期値だけは孤立点を除いて作る:
    # 8 番目の近傍までの距離が中央値の 3 倍を超える点(輪郭は密、孤立点は疎)。
    if init is None:
        from scipy.spatial import cKDTree
        kk = int(min(8, len(p) - 1))
        dk = cKDTree(p).query(p, k=kk + 1)[0][:, -1]
        dense = dk <= 3.0 * float(np.median(dk))
        try:
            init = fit_rectangle2(p[dense]) if dense.sum() >= 3 else fit_rectangle2(p)
        except ValueError:
            init = fit_rectangle2(p)
    pts = np.column_stack([p[:, 1], p[:, 0]])                # (x, y)
    span = float(np.ptp(pts, axis=0).max()) or 1.0
    c = np.array([init["cx"], init["cy"]], np.float64)
    th = float(np.radians(init["angle_deg"]))
    half = np.array([init["l1"], init["l2"]], np.float64)
    for it in range(1, int(max_iter) + 1):
        rel, on_u, n, r, w, _, _ = _rectangle_lsq_state(pts, c, th, half, tc, span)
        J = np.empty((len(pts), 5))
        J[:, 0:2] = -n
        # 法線の角度微分は 90 度回転 / The angular derivative is the normal rotated by a quarter turn.
        J[:, 2] = -n[:, 1] * rel[:, 0] + n[:, 0] * rel[:, 1]
        J[:, 3] = np.where(on_u, -1.0, 0.0)
        J[:, 4] = np.where(on_u, 0.0, -1.0)
        sw = np.sqrt(w)
        free = np.ones(5, bool)
        free[3] = bool(w[on_u].any())
        free[4] = bool(w[~on_u].any())
        if free[3] and free[4]:
            # Fortran 順序は既存の列選択と同じ / Match the column layout of the subset solve.
            weighted = np.empty(J.shape, order="F")
            np.multiply(J, sw[:, None], out=weighted)
            delta, *_ = np.linalg.lstsq(weighted, -r * sw, rcond=None)
        else:
            sol, *_ = np.linalg.lstsq(J[:, free] * sw[:, None], -r * sw, rcond=None)
            delta = np.zeros(5)
            delta[free] = sol
        c = c + delta[0:2]
        th = th + float(delta[2])
        half = half + delta[3:5]
        if np.all(np.abs(delta[[0, 1, 3, 4]]) <= 1e-12 * span) and abs(delta[2]) <= 1e-12:
            break
    half = np.abs(half)
    _, _, _, _, w, du, dv = _rectangle_lsq_state(pts, c, th, half, tc, span)
    long_u = np.array([np.cos(th), np.sin(th)])
    if half[1] > half[0]:
        half = half[::-1]
        long_u = np.array([-long_u[1], long_u[0]])
    ang = _half_turn_angle(np.degrees(np.arctan2(long_u[1], long_u[0])))
    inl = w > 0
    rms = _rectangle_boundary_rms(du[inl], dv[inl]) if inl.any() else float("nan")
    return {"cy": float(c[1]), "cx": float(c[0]), "l1": float(half[0]), "l2": float(half[1]),
            "angle_deg": float(ang), "rms": rms,
            "inlier_fraction": float(inl.mean()), "iterations": int(it)}
