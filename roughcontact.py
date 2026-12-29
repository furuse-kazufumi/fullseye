"""Elastic contact between rough surfaces.

粗面どうしの弾性接触を解き、圧力・接触面積・すき間を求める。使い方と限界は
:func:`rough_contact` を参照。See :func:`rough_contact` for the contract and limits.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from operator import index
from sys import float_info

import numpy as np

from lazy_optional import lazy_module

fft = lazy_module("scipy.fft")               # loaded at the first call, not when Fullseye starts
ndimage = lazy_module("scipy.ndimage")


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


def _solve_grid(z, pixel, modulus, periodic, *, force, separation, tol, max_iter):
    cell_area = pixel * pixel
    if not (0 < cell_area < math.inf):
        raise ValueError("rough_contact: pixel area exceeds the numeric range")
    load = force / cell_area if force is not None else None
    if load is not None and not (float_info.min <= load / z.size < math.inf):
        raise ValueError("rough_contact: applied pressure exceeds the numeric range")
    initial = None
    if z.size >= 128 ** 2 and all(n % 2 == 0 and n >= 8 for n in z.shape):
        # Restrict cell averages and prolong the pressure as an initial guess only.
        # セル平均で粗格子へ移し、補間した圧力は初期値にだけ使う。
        nr, nc = z.shape
        coarse_z = z.reshape(nr // 2, 2, nc // 2, 2).mean(axis=(1, 3))
        coarse = _solve_grid(coarse_z, 2 * pixel, modulus, periodic,
                             force=force, separation=separation, tol=max(tol, 1e-5),
                             max_iter=min(max_iter, 128))
        if coarse.pressure.any():
            initial = _refine(coarse.pressure, periodic)
    response = _Response(z.shape, pixel, modulus, periodic)
    return _solve(z, response, load=load, separation=separation, tol=tol, max_iter=max_iter, initial=initial)


def _refine(a, periodic):
    """Bilinear cell-centre interpolation at half pitch. / 半ピッチのセル中心へ双線形補間。"""
    return ndimage.zoom(a, 2, order=1, grid_mode=True, prefilter=False,
                        mode="grid-wrap" if periodic else "nearest")


def rough_contact(height1_mm, pixel_mm, *, height2_mm=None, E1_MPa, nu1, E2_MPa=None, nu2=None, force_N=None,
                  approach_mm=None, periodic=False, hardness_MPa=None, tol=1e-10, max_iter=2000):
    """向かい合う粗面の弾性接触を解き、圧力・接触面積・すき間を返す。

    Solve frictionless elastic contact of facing height maps for pressure, contact area and gap.

    Input heights in mm point toward the opposing surface. Square pixels take a
    single pitch in mm. Give a normal force in N or an approach in mm from first
    touch. Approach control requires padded edges. The two moduli (MPa) and
    Poisson ratios combine as 1/E* = sum((1 - nu**2)/E). An omitted second
    height map is flat and an omitted second modulus denotes a rigid body.

    Results include pressure in MPa, signed gap and minimum gap in mm, contact
    area in mm² and a convergence flag. The gap tolerance is relative to the
    height/displacement scale. The gap error is the largest backward correction
    in height needed to satisfy the discrete equilibrium, plus a roundoff allowance.
    The iteration limit applies per grid. Subnormal forces or mean pressures
    are refused.
    The small-slope, elastic half-space model marks pressure above an optional
    hardness without modeling yield. The gap is known at the measured points
    only, and a scratch narrower than the pitch can fall between them.

    向かい合う面の高さ [mm] を足し、等質弾性半空間の摩擦なし法線接触を解く。
    ピッチ [mm] は正方画素の一値。荷重 [N] または初接触からの押し込み [mm] を
    指定する。押し込み指定はパディング境界のみ。弾性率 [MPa] とポアソン比から
    合成弾性率を求める。硬さ超過は表示するだけで塑性は解かない。

    圧力 [MPa]、符号付きすき間とその最小値 [mm]、接触面積 [mm²]、収束を返す。
    荷重または平均圧力が非正規化数になる入力は受け付けない。
    すき間が分かるのは測った点だけで、ピッチより細い傷は点の間に落ちる事がある。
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
    tol = _pos(tol, "tol")
    if tol >= 1:
        raise ValueError("rough_contact: tol must be below 1")
    max_iter = index(max_iter)
    if max_iter < 1:
        raise ValueError("rough_contact: max_iter must be a positive integer")
    hardness = _pos(hardness_MPa, "hardness_MPa") if hardness_MPa is not None else None
    zmax = float(z.max())
    force = None
    separation = None
    if force_N is not None:
        force = _pos(force_N, "force_N")
        if force < float_info.min:
            raise ValueError("rough_contact: force_N is too small for reliable force balance")
    else:
        approach = float(approach_mm)
        if not (math.isfinite(approach) and approach >= 0):
            raise ValueError("rough_contact: approach_mm must be finite and at least 0")
        separation = zmax - approach
    solution = _solve_grid(z, pixel, modulus, periodic,
                           force=force, separation=separation, tol=tol, max_iter=max_iter)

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
        "plastic_share": plastic, "iterations": solution.iterations,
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
