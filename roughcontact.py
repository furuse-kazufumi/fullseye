"""Elastic contact and sampled leak paths between rough surfaces.

粗面どうしの弾性接触と、標本化したすき間の流路を求める。使い方と限界は
:func:`rough_contact` を参照。See :func:`rough_contact` for the contract and limits.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from operator import index

import numpy as np
from scipy import fft, ndimage


def _heights(h, name):
    a = np.asanyarray(h)
    if np.iscomplexobj(a) or np.ma.is_masked(a):
        raise ValueError(f"rough_contact: {name} must contain real, unmasked heights")
    a = np.asarray(a, dtype=np.float64)
    if a.ndim != 2 or min(a.shape) < 4:
        raise ValueError(f"rough_contact: {name} must be a 2-D height map of at least 4 x 4 (got {a.shape})")
    if not np.all(np.isfinite(a)):
        raise ValueError(f"rough_contact: {name} must be finite (fill missing heights first)")
    return a


def _pos(v, name):
    x = float(v)
    if not (x > 0 and math.isfinite(x)):
        raise ValueError(f"{name} must be finite and above 0")
    return x


def _pixel_pitch(pixel_mm):
    if np.ndim(pixel_mm) != 0:
        raise ValueError("pixel_mm must be a single pitch in mm for square pixels")
    return _pos(pixel_mm, "pixel_mm")


def _love(x, y):
    """Integral of 1/r from the origin to (x, y). / 原点から (x, y) の矩形上の 1/r の積分。"""
    ax, ay = np.abs(x), np.abs(y)
    a = ax * np.arcsinh(ay / np.where(ax == 0, 1.0, ax))
    b = ay * np.arcsinh(ax / np.where(ay == 0, 1.0, ay))
    return np.sign(x) * np.sign(y) * (a + b)


def love_kernel(nr, nc, pixel_mm, E_star_MPa):
    """正方画素の半空間コンプライアンスを倍寸の FFT 格子で返す。

    Return the square-cell half-space compliance for a doubled FFT grid.

    Inputs are row/column counts, a scalar pitch in mm and the effective modulus
    in MPa. Entries are displacements in mm due to 1 MPa uniformly applied over
    one pixel (Love's integral). The zero offset is at [0, 0]. This uses a
    homogeneous elastic half-space and a normal load on square pixels.

    行列の画素数、正方画素のピッチ [mm]、有効弾性率 [MPa] を受け取る。
    一画素に一様な 1 MPa を載せた変位 [mm] を Love の積分で求め、
    倍寸の FFT 配列で返す。[0, 0] が原点。等質弾性半空間の法線荷重に限る。
    """
    nr, nc = index(nr), index(nc)
    if min(nr, nc) < 1:
        raise ValueError("love_kernel: row and column counts must be positive")
    scale = (_pixel_pitch(pixel_mm) / _pos(E_star_MPa, "E_star_MPa")) / math.pi
    if not (0 < scale < math.inf):
        raise ValueError("love_kernel: pitch and modulus exceed the numeric range")
    y = np.arange(nr + 2, dtype=float)[:, None] - 0.5
    x = np.arange(nc + 2, dtype=float)[None, :] - 0.5
    quadrant = np.diff(np.diff(_love(x, y), axis=0), axis=1)
    rows = np.r_[0:nr + 1, nr - 1:0:-1]
    cols = np.r_[0:nc + 1, nc - 1:0:-1]
    return quadrant[np.ix_(rows, cols)] * scale


class _Response:
    def __init__(self, shape, pixel, modulus, periodic):
        self.shape = shape
        nr, nc = shape
        if periodic:
            qr = fft.fftfreq(nr)[:, None]
            qc = fft.rfftfreq(nc)[None, :]
            frequency = np.hypot(qr, qc)
            self.spectrum = np.zeros_like(frequency)
            scale = (pixel / modulus) / math.pi
            np.divide(scale, frequency, out=self.spectrum, where=frequency != 0)
            # Force control fixes DC. / 荷重固定なので一様圧力の成分は変化しない。
            lower = scale / float(frequency.max())
            self.pad = None
        else:
            kernel = love_kernel(nr, nc, pixel, modulus)
            self.spectrum = fft.rfft2(kernel, workers=1).real.copy()
            lower = float(self.spectrum.min())
            self.pad = np.zeros((2 * nr, 2 * nc))
        # The restriction to the physical grid preserves the spectral lower bound.
        # 周期部分空間や物理領域への制限後もスペクトルの下界が成り立つ。
        self.lower_compliance = max(0.0, lower)
        self.preconditioner = None
        if nr * nc >= 64 ** 2:
            frequencies = np.hypot(fft.fftfreq(nr)[:, None], fft.rfftfreq(nc)[None, :])
            frequencies[0, 0] = 1.0 / max(nr, nc)
            self.preconditioner = frequencies

    def __call__(self, p):
        nr, nc = self.shape
        if self.pad is None:
            work = p
        else:
            self.pad[:nr, :nc] = p
            work = self.pad
        transformed = fft.rfft2(work, workers=1)
        transformed *= self.spectrum
        return fft.irfft2(transformed, s=work.shape, overwrite_x=True, workers=1)[:nr, :nc]

    def precondition(self, residual):
        if self.preconditioner is None:
            return residual
        transformed = fft.rfft2(residual, workers=1)
        transformed *= self.preconditioner
        return fft.irfft2(transformed, s=self.shape, overwrite_x=True, workers=1)


@dataclass
class _Contact:
    pressure: np.ndarray
    gap: np.ndarray
    separation: float
    iterations: int
    converged: bool
    gap_tolerance: float
    gap_error: float


def _dot(a, b):
    return float(np.einsum("ij,ij->", a, b))


def _solve(z, response, *, load, separation, tol, max_iter, initial=None):
    """Projected active-set CG for the unilateral gap g = separation - z + A p.

    片側拘束付きの射影 CG。すき間 g = 離隔 - 高さ + 弾性変位を用いる。
    """
    if initial is not None:
        p = initial.copy()
    elif load is not None:
        p = np.full_like(z, load / z.size)
    else:
        p = np.zeros_like(z)
    u = response(p) if p.any() else np.zeros_like(p)
    height_scale = float(np.ptp(z))
    if load is not None:
        # A flat periodic surface has zero DC displacement, even under nonzero load.
        # 平坦な周期面の一様荷重成分は変位ゼロなので、荷重の弾性尺度を下限にする。
        height_scale = max(height_scale, response.lower_compliance * (load / z.size))
        pressure_sum = float(p.sum())
        p *= load / pressure_sum
        u *= load / pressure_sum
    direction = None
    previous_norm = 1.0
    exact = True
    for it in range(max_iter + 1):
        active = p > 0
        g = u - z
        if load is not None:
            separation = -float(np.sum(g, where=active)) / np.count_nonzero(active)
        g += separation
        scale = max(height_scale, abs(separation), abs(float(u.min())), abs(float(u.max())))
        gap_tol = tol * scale
        error = max(0.0, -float(g.min()), float(np.max(g, where=active, initial=0)))
        if (error <= gap_tol or it == max_iter) and not exact:
            # Recheck the actual displacement at exit instead of relying on accumulated CG updates.
            # 終了時は CG の差分の累積でなく、圧力から変位を再計算して確かめる。
            u = response(p)
            g = u - z
            if load is not None:
                separation = -float(np.sum(g, where=active)) / np.count_nonzero(active)
            g += separation
            error = max(0.0, -float(g.min()), float(np.max(g, where=active, initial=0)))
            direction = None
            exact = True
        if error <= gap_tol or it == max_iter:
            break

        # An empty direction among loaded cells cannot hide penetration outside them.
        # 荷重セル内の探索方向がゼロでも、他のセルの食い込みは活性集合へ加える。
        active_error = float(np.max(np.abs(g), where=active, initial=0.0))
        entering = ~active & (g < -max(gap_tol, 0.5 * active_error))
        has_entering = entering.any()
        free = active | entering
        residual = np.where(free, g, 0.0)
        if load is not None:
            nfree = np.count_nonzero(free)
            np.subtract(residual, float(residual.sum()) / nfree, out=residual, where=free)
        if has_entering:
            preconditioned = residual
        else:
            # The inverse periodic response approximates the restricted compliance inverse.
            # 周期応答の逆を、制限されたコンプライアンスの逆の近似として使う。
            preconditioned = response.precondition(residual)
            if preconditioned is not residual:
                preconditioned[~free] = 0
                if load is not None:
                    np.subtract(preconditioned, float(preconditioned.sum()) / nfree,
                                out=preconditioned, where=free)
        norm = _dot(residual, preconditioned)
        if direction is None or has_entering:
            direction = preconditioned
        else:
            direction *= norm / previous_norm
            direction += preconditioned
        previous_norm = norm
        image = response(direction)
        curvature = _dot(direction, image)
        step = _dot(residual, direction) / curvature if curvature > 0 else 0.0
        if not (step > 0 and math.isfinite(step)):
            if not exact:
                u = response(p)
                direction = None
                exact = True
                continue
            break
        p -= step * direction
        changed_set = np.any(active & (p <= 0)) or has_entering
        clipped = float(p.min()) < 0
        np.maximum(p, 0, out=p)
        factor = 1.0
        if load is not None:
            p_sum = float(p.sum())
            if p_sum <= 0:
                raise ArithmeticError("rough_contact: pressure update lost the applied load")
            factor = load / p_sum
            p *= factor
        if clipped:
            u = response(p)
            exact = True
        else:
            u -= step * image
            u *= factor
            exact = False
        if changed_set or clipped:
            direction = None
    if not np.all(np.isfinite(p)) or not np.all(np.isfinite(g)):
        raise ArithmeticError("rough_contact: contact solve exceeded the numeric range")
    roundoff = 32 * float(np.finfo(float).eps) * scale
    return _Contact(p, g, separation, it, error <= gap_tol, gap_tol, error + roundoff)


def _solve_grid(z, pixel, modulus, periodic, *, force, separation, tol, max_iter, initial=None):
    cell_area = pixel * pixel
    if not (0 < cell_area < math.inf):
        raise ValueError("rough_contact: pixel area exceeds the numeric range")
    load = force / cell_area if force is not None else None
    if load is not None and not (0 < load / z.size < math.inf):
        raise ValueError("rough_contact: applied pressure exceeds the numeric range")
    if initial is None and z.size >= 128 ** 2 and all(n % 2 == 0 and n >= 8 for n in z.shape):
        # Restrict cell averages and prolong the pressure as an initial guess only.
        # セル平均で粗格子へ移し、補間した圧力は初期値にだけ使う。
        nr, nc = z.shape
        coarse_z = z.reshape(nr // 2, 2, nc // 2, 2).mean(axis=(1, 3))
        coarse, _ = _solve_grid(coarse_z, 2 * pixel, modulus, periodic,
                                force=force, separation=separation, tol=max(tol, 1e-5),
                                max_iter=min(max_iter, 128))
        if coarse.pressure.any():
            initial = _refine(coarse.pressure, periodic)
    response = _Response(z.shape, pixel, modulus, periodic)
    sol = _solve(z, response, load=load, separation=separation, tol=tol, max_iter=max_iter, initial=initial)
    return sol, response.lower_compliance


def _refine(a, periodic):
    """Bilinear cell-centre interpolation at half pitch. / 半ピッチのセル中心へ双線形補間。"""
    return ndimage.zoom(a, 2, order=1, grid_mode=True, prefilter=False,
                        mode="grid-wrap" if periodic else "nearest")


_DIAGONALS = np.ones((3, 3), dtype=bool)
_LIMIT_PX = 2.0


def _crossing(mask, wrap, diagonals=False, *, region=False):
    """Test for left-to-right crossing with the transverse boundary identified if periodic.

    左右の間の経路を探す。周期境界では流れと直交する上下辺の連結成分を同一視する。
    """
    if not np.all(mask.any(axis=0)):
        return None if region else False
    labels, count = ndimage.label(mask, structure=_DIAGONALS if diagonals else None)
    left = set(labels[:, 0]) - {0}
    right = set(labels[:, -1]) - {0}
    shared = left & right
    if shared and not region:
        return True
    parents = {}

    def root(label):
        while label in parents:
            if parents[label] in parents:
                parents[label] = parents[parents[label]]
            label = parents[label]
        return label

    if wrap:
        upper, lower = labels[0], labels[-1]
        pairs = [(upper, lower)]
        if diagonals:
            pairs += [(upper[:-1], lower[1:]), (upper[1:], lower[:-1])]
        for a, b in pairs:
            for i, j in zip(a, b):
                if i and j:
                    ri, rj = root(i), root(j)
                    if ri != rj:
                        parents[ri] = rj
        shared = {root(k) for k in left} & {root(k) for k in right}
    if not region:
        return bool(shared)
    lookup = np.zeros(count + 1, dtype=bool)
    for k in shared:
        lookup[k] = True
    for k in parents:
        lookup[k] = root(k) in shared
    return lookup[labels]


def _bottleneck(values, wrap, *, diagonals=False, above=None):
    """Find the exact maximin grid level. / 格子上の最大最小値を求める。"""
    levels = np.unique(values if above is None else values[values > above])
    lo, hi = 0, levels.size
    while lo < hi:
        mid = (lo + hi) // 2
        if _crossing(values >= levels[mid], wrap, diagonals):
            lo = mid + 1
        else:
            hi = mid
    return float(levels[lo - 1]) if lo else -math.inf


@dataclass
class _LeakGrid:
    clearance: np.ndarray
    error: float
    open_throat: float
    closed: bool
    pitch: float


def _leak_grid(solution, lower_compliance, pixel, noise, wrap, vertical):
    p, g = solution.pressure, solution.gap
    # A pointwise height perturbation e changes pressure in L2 by at most
    # sqrt(n)*e/lambda_min (strong monotonicity on the feasible pressure set).
    # 強単調性より点ごとの高さ誤差 e による圧力変化の L2 上界は sqrt(n)*e/lambda_min。
    reserve = (lower_compliance / math.sqrt(p.size)) * p
    clearance = np.where(p > 0, -reserve, g)
    if vertical:
        clearance = clearance.T
    error = solution.gap_error + noise
    open_throat = -math.inf
    closed = False
    if solution.converged:
        if _crossing(clearance > error, wrap):
            open_throat = _bottleneck(clearance, wrap, above=error)
        else:
            # Diagonal connections count as possible openings at an unresolved corner.
            # 角だけで接するすき間も、閉塞の判定では開き得る側に数える。
            closed = not _crossing(clearance >= -error, wrap, diagonals=True)
    return _LeakGrid(clearance, error, open_throat, closed, pixel)


def _weakest(grid, measured_pitch, wrap, vertical):
    values = grid.clearance
    level = _bottleneck(values, wrap, diagonals=True)
    route = _crossing(values >= level, wrap, diagonals=True, region=True)
    points = np.argwhere(route & (values == level))
    r, c = points[np.argmin(np.sum((points - (np.asarray(values.shape) - 1) / 2) ** 2, axis=1))]
    # Width of the contiguous possibly open cross-section through the bottleneck.
    # 絞り位置を通る、開き得る区間の横断幅。
    band = values[:, c] >= min(level, -grid.error)
    if wrap:
        band = np.roll(band, -r)
        closed = np.flatnonzero(~band)
        count = int(closed[0] + band.size - 1 - closed[-1]) if closed.size else band.size
    else:
        closed = np.flatnonzero(~band)
        lo = closed[closed < r]
        hi = closed[closed > r]
        count = (int(hi[0]) if hi.size else band.size) - (int(lo[-1]) if lo.size else -1) - 1
    width = count * grid.pitch
    rc = (c, r) if vertical else (r, c)
    location = tuple(float((k + 0.5) * grid.pitch / measured_pitch - 0.5) for k in rc)
    return {"rc_px": location, "rc_mm": tuple(k * measured_pitch for k in location),
            "width_px": width / measured_pitch, "width_mm": width,
            "clearance_mm": level, "required_pixel_mm": min(measured_pitch / 2, width / _LIMIT_PX)}


def _leak_result(z, coarse, lower_compliance, pixel, modulus, periodic, *,
                 force, separation, tol, max_iter, noise, inlet):
    vertical = inlet in ("top", "bottom")
    # An error in the first-touch height also moves the fixed-approach reference.
    # 押し込み指定では初接触高さの誤差も基準位置を動かす。
    gap_noise = noise if force is not None else 2 * noise
    sampled = _leak_grid(coarse, lower_compliance, pixel, gap_noise, periodic, vertical)
    refined = None
    status = "not resolved"
    reason = "Sampled contact solver did not converge."
    margin = None
    throat = sampled.open_throat
    if throat > 0:
        status = "path found"
        reason = "A sampled four-neighbour crossing exceeds the gap threshold."
    elif coarse.converged:
        fine, lower = _solve_grid(_refine(z, periodic), pixel / 2, modulus, periodic,
                                  force=force, separation=separation, tol=tol, max_iter=max_iter,
                                  initial=_refine(coarse.pressure, periodic) if coarse.pressure.any() else None)
        refined = _leak_grid(fine, lower, pixel / 2, gap_noise, periodic, vertical)
        throat = refined.open_throat
        if throat > 0:
            status = "path found"
            reason = "A four-neighbour crossing on the bilinear refinement exceeds the gap threshold."
        elif sampled.closed and refined.closed:
            status = "sealed"
            reason = (f"The contact barrier holds on both grids down to {_LIMIT_PX:g} measured pixels "
                      f"({_LIMIT_PX * pixel:.6g} mm).")
            margin = min(-_bottleneck(grid.clearance, periodic, diagonals=True) for grid in (sampled, refined))
        elif not fine.converged:
            reason = "Bilinearly refined contact solver did not converge."
        else:
            reason = "A contact barrier above the gap error and height noise is missing on one or both grids."
    weakest = None
    if status == "not resolved":
        candidate = refined if refined is not None and not refined.closed else sampled
        weakest = _weakest(candidate, pixel, periodic, vertical)
    return {
        "from": inlet, "status": status, "connected": status == "path found", "throat_mm": max(0.0, throat),
        "resolution_limit_px": _LIMIT_PX, "resolution_limit_mm": _LIMIT_PX * pixel,
        "height_noise_mm": noise, "refinement": "bilinear, half-pitch cell centres",
        "refined_pixel_mm": refined.pitch if refined is not None else None,
        "sampled_margin_required_mm": sampled.error,
        "refined_margin_required_mm": refined.error if refined is not None else None,
        "seal_margin_mm": margin, "weakest_spot": weakest, "reason": reason,
    }


def rough_contact(height1_mm, pixel_mm, *, height2_mm=None, E1_MPa, nu1, E2_MPa=None, nu2=None, force_N=None,
                  approach_mm=None, periodic=False, hardness_MPa=None, leak_from="left", tol=1e-10,
                  max_iter=2000, height_noise_mm=0.0):
    """向かい合う粗面の弾性接触を解き、測定ピッチと高さ誤差を考慮して流路を判定する。

    Solve frictionless elastic contact of facing height maps and check for a sampled leak.

    Input heights in mm point toward the opposing surface. Square pixels take a
    single pitch in mm. Give a normal force in N or an approach in mm from first
    touch. Approach control requires padded edges. The two moduli (MPa) and
    Poisson ratios combine as 1/E* = sum((1 - nu**2)/E). An omitted second
    height map is flat and an omitted second modulus denotes a rigid body.

    Results include pressure in MPa, signed gap and minimum gap in mm, contact
    area in mm² and a convergence flag. The gap tolerance is relative to the
    height/displacement scale. The gap error is the largest backward correction
    in height needed to satisfy the discrete equilibrium, plus a roundoff allowance.
    The iteration limit applies per grid.
    The small-slope, elastic half-space model marks pressure above an optional
    hardness without modeling yield.

    The leak status is "path found", "sealed", or "not resolved". Four-neighbour
    crossings above the gap error plus the declared absolute composite height
    noise (mm) are reported. Under approach control the noise allowance also
    covers the first-touch datum. A seal needs a contact barrier on both the measured
    grid and a separately solved half-pitch grid of bilinear cell-centre heights
    (edge heights extended constantly for padding, wrapped for periodicity).
    Closure allows possible diagonal openings and requires a pressure reserve
    sufficient for the combined gap error and height noise. The reported seal
    margin is the smaller worst-route reserve on the two grids. The legacy
    "connected" flag only indicates a found path.

    Periodic elasticity and interpolation wrap. A leak crosses a single cell
    from inlet to outlet, wrapping across the transverse seam. The cut
    inlet/outlet faces act as reservoirs and terminate the search in the flow direction.
    A seal applies to the sampled model at a declared width limit of two
    measured pitches. A groove narrower than the sampling of the measured
    picture cannot be ruled out. An unresolved result locates a bottleneck and
    gives its transverse possibly-open width in measured pixels and mm, with
    a target measurement pitch for that width. The coordinates use (row, column)
    with the first measured pixel centre as the origin. For a specific narrower
    groove of width w, measure at pitch at most w/2 and with sufficient vertical precision.

    向かい合う面の高さ [mm] を足し、等質弾性半空間の摩擦なし法線接触を解く。
    ピッチ [mm] は正方画素の一値。荷重 [N] または初接触からの押し込み [mm] を
    指定する。押し込み指定はパディング境界のみ。弾性率 [MPa] とポアソン比から
    合成弾性率を求める。硬さ超過は表示するだけで塑性は解かない。

    圧力 [MPa]、符号付きすき間とその最小値 [mm]、接触面積 [mm²]、収束を返す。
    流路は "path found"（開通）、"sealed"（閉塞）、"not resolved"（判定不能）。
    実測格子とセル中心を双線形補間した半ピッチ格子の両方で、圧縮の余裕が解の
    すき間誤差と合成高さ雑音の上限 [mm] を越える場合に閉塞と判定する。
    周期境界では流れと直交する継ぎ目も探索する。測定ピッチより細い溝は排除
    できない。判定不能のときは絞り位置、横断幅 [px, mm]、必要な測定ピッチを返す。
    """
    h1 = _heights(height1_mm, "height1_mm")
    pixel = _pixel_pitch(pixel_mm)
    z = h1 - h1.mean()
    if height2_mm is not None:
        h2 = _heights(height2_mm, "height2_mm")
        if h2.shape != h1.shape:
            raise ValueError("rough_contact: the two height maps must have the same shape")
        z += h2 - h2.mean()
    if not np.isfinite(z).all() or not math.isfinite(float(np.ptp(z))):
        raise ValueError("rough_contact: composite heights exceed the numeric range")
    compliance = _compliance(E1_MPa, nu1, "1")
    if E2_MPa is not None:
        compliance += _compliance(E2_MPa, nu2, "2")
    if not (0 < compliance < math.inf):
        raise ValueError("rough_contact: effective compliance exceeds the numeric range")
    modulus = _pos(1 / compliance, "E_star_MPa")
    if (force_N is None) == (approach_mm is None):
        raise ValueError("rough_contact: give exactly one of force_N and approach_mm")
    if approach_mm is not None and periodic:
        raise ValueError("rough_contact: approach_mm needs periodic=False (no periodic far-field reference)")
    if leak_from not in ("left", "right", "top", "bottom"):
        raise ValueError("rough_contact: leak_from must be left, right, top or bottom")
    tol = _pos(tol, "tol")
    if tol >= 1:
        raise ValueError("rough_contact: tol must be below 1")
    max_iter = index(max_iter)
    if max_iter < 1:
        raise ValueError("rough_contact: max_iter must be a positive integer")
    noise = float(height_noise_mm)
    if not (math.isfinite(2 * noise) and noise >= 0):
        raise ValueError("rough_contact: height_noise_mm must be finite and at least 0")
    hardness = _pos(hardness_MPa, "hardness_MPa") if hardness_MPa is not None else None
    zmax = float(z.max())
    force = None
    separation = None
    if force_N is not None:
        force = _pos(force_N, "force_N")
    else:
        approach = float(approach_mm)
        if not (math.isfinite(approach) and approach >= 0):
            raise ValueError("rough_contact: approach_mm must be finite and at least 0")
        separation = zmax - approach
    solution, lower = _solve_grid(z, pixel, modulus, periodic,
                                  force=force, separation=separation, tol=tol, max_iter=max_iter)
    leak = _leak_result(z, solution, lower, pixel, modulus, periodic,
                        force=force, separation=separation, tol=tol, max_iter=max_iter,
                        noise=noise, inlet=leak_from)

    pr, gap = solution.pressure, solution.gap
    contact = pr > 0
    area_px = pixel * pixel
    count = np.count_nonzero(contact)
    total_force = float(pr.sum()) * area_px
    notes = ["Elastic half-space (small slopes, frictionless).",
             "Periodic edges." if periodic else "Doubled padding with zero pressure outside the map.",
             "Fixed force." if force is not None else "Fixed approach."]
    plastic = None
    if hardness is not None:
        plastic = float(np.count_nonzero(pr > hardness) / max(count, 1))
        if plastic > 0:
            notes.append(f"Pressure exceeds hardness on {100 * plastic:.1f}% of contact (elastic result).")
    if not solution.converged:
        notes.append(f"The solver stopped after {solution.iterations} steps without meeting its gap tolerance.")
    pad = np.pad(contact, 1, mode="wrap" if periodic else "constant")
    inner = pad[1:-1, 1:-1] & pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:]
    edge_px = count - np.count_nonzero(inner)
    area_unc = 0.5 * edge_px * area_px
    if count and edge_px > 0.1 * count:
        notes.append(f"Contact area is resolved coarsely ({edge_px} of {count} cells border a gap or edge).")
    if not periodic and any(edge.any() for edge in (contact[0], contact[-1], contact[:, 0], contact[:, -1])):
        notes.append("Contact reaches the padded map's edge. Edge pressures depend on the crop.")
    return {
        "pressure_MPa": pr, "gap_mm": gap, "min_gap_mm": float(gap.min()), "contact": contact,
        "area_fraction": count / z.size, "area_mm2": count * area_px, "area_uncertainty_mm2": area_unc,
        "force_N": total_force, "approach_mm": zmax - solution.separation,
        "mean_pressure_MPa": total_force / (z.size * area_px), "max_pressure_MPa": float(pr.max()),
        "E_star_MPa": modulus, "fixed": "force" if force is not None else "approach",
        "edges": "periodic" if periodic else "padded twice, not periodic",
        "leak": leak, "plastic_share": plastic, "iterations": solution.iterations,
        "converged": solution.converged, "gap_error_mm": solution.gap_error,
        "gap_tolerance_mm": solution.gap_tolerance, "complementarity_MPa_mm": float(np.max(np.abs(pr * gap))),
        "notes": notes,
    }


def _compliance(modulus, nu, side):
    value = _pos(modulus, f"E{side}_MPa")
    ratio = float(nu) if nu is not None else math.nan
    if not -1 < ratio <= 0.5:
        raise ValueError(f"rough_contact: nu{side} must be greater than -1 and at most 0.5")
    return (1 - ratio ** 2) / value
