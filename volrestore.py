# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""3-D restoration: Richardson–Lucy deconvolution for volumes.

The 2-D side has a 12-op ``restoration`` family; the voxel world had none —
yet deconvolution is *the* daily restoration task on volumes: a confocal /
widefield microscope stack is the true structure convolved with the
instrument's 3-D point-spread function (PSF), and Richardson–Lucy is the
standard iterative deblur under Poisson noise.

Provenance: W. H. Richardson, "Bayesian-Based Iterative Method of Image
Restoration", JOSA 62(1):55-59, 1972; L. B. Lucy, "An iterative technique for
the rectification of observed distributions", Astronomical Journal
79(6):745-754, 1974. The multiplicative update implemented here is the
classical ``x <- x * (K^T (y / (K x)))`` with FFT convolutions.

Honest limitations:

  * RL amplifies noise as iterations grow — the estimate first improves, then
    degrades ("semi-convergence"). There is no universal stopping rule; the
    test pins improvement at moderate iteration counts, not monotonicity.
  * The PSF is assumed known and shift-invariant. A wrong PSF gives a
    confidently wrong result — this cannot be detected here.
  * FFT convolution treats borders periodically-ish (``fftconvolve`` +
    ``mode='same'``); structure hard against the border deblurs less cleanly.

Fail-closed: 3-D only, float64, NaN/Inf rejected, non-negative input required
(RL is a Poisson model — negative intensities are meaningless and would break
the multiplicative update), voxel cap before FFT allocations.
"""
from __future__ import annotations

import math

import numpy as np

import arrayguard as _arrayguard
from lazy_optional import lazy_attribute

fftconvolve = lazy_attribute("scipy.signal", "fftconvolve")

__all__ = ["vol_richardson_lucy", "vol_gaussian_psf", "VOLRESTORE_OPS",
           "MAX_VOXELS"]

#: Public operators (facade wiring).
VOLRESTORE_OPS = ["vol_richardson_lucy", "vol_gaussian_psf"]

#: FFT convolutions allocate several complex temporaries; cap accordingly
#: (~16.7 M voxels, the volops Hessian budget).
MAX_VOXELS = 1 << 24

#: Negative voxels no lower than this fraction of ``max|vol|`` are treated as
#: floating-point rounding dust (e.g. the -1e-16 an FFT convolution leaves where
#: the exact value is 0) and clipped to 0 instead of rejected.
NEGATIVE_DUST_TOL = 1e-9


def _require_volume(vol, name: str = "vol") -> np.ndarray:
    raw_shape = _arrayguard.precheck_shape_and_elements(
        vol, name, "volrestore", MAX_VOXELS, expected_ndim=3,
        advice=_arrayguard.VOLUME_CAP_ADVICE)
    v = np.ascontiguousarray(vol, dtype=np.float64)
    if raw_shape is None:
        _arrayguard.precheck_shape_and_elements(
            v, name, "volrestore", MAX_VOXELS, expected_ndim=3,
            advice=_arrayguard.VOLUME_CAP_ADVICE)
    if v.ndim != 3:
        raise ValueError("%s must be a 3-D (D, H, W) volume, got a %d-D array"
                         % (name, v.ndim))
    if not np.isfinite(v).all():
        raise ValueError("%s has non-finite voxel(s) (NaN/Inf) — refusing"
                         % (name,))
    return v


#: vol_gaussian_psf のカーネル要素数上限(≈256³、float64 で 128MB)。PSF は
#: 装置のボケ幅(数〜数十 voxel)を表す小さなカーネルであり、これを超える
#: 要求は sigma/truncate の入力事故(fail-closed で拒否)。
PSF_MAX_ELEMENTS = 2 ** 24


def vol_gaussian_psf(sigma, truncate=4.0):
    """A normalised (sums to 1) 3-D Gaussian PSF kernel; *sigma* is a scalar or per-axis.
    Per-axis *sigma* is ``(sz, sy, sx)``, in voxels; the kernel spans ``+-truncate*sigma`` per axis
    (odd size, centre at the middle voxel). The convenient companion to
    :func:`vol_richardson_lucy` when the instrument PSF is well approximated
    as Gaussian. Kernels above ``PSF_MAX_ELEMENTS`` (~256^3) raise
    ``ValueError`` — a PSF that large is an input mistake, not an instrument.

    形: 各軸の半径 ``r = ceil(truncate * sigma)``、辺長 ``2r + 1``(奇数)の
    ``(2rz+1, 2ry+1, 2rx+1)`` float64 配列。軸順は ``(z, y, x)`` で、``sigma`` を
    ``(sz, sy, sx)`` で渡すとその順に対応する(異方 PSF)。3 本の 1-D Gaussian
    ``exp(-x^2 / (2 sigma^2))`` の外積を全体和で割るので、合計はちょうど 1、中心
    voxel が最大値。単位は voxel(mm の PSF 幅は spacing で割ってから渡す)。

    引数と検証(``ValueError``):
    - ``sigma``: 正の有限スカラ、または長さ 3 の正の有限値。2 乗が 0 に
      アンダーフローするほど小さい値(~1.5e-154 未満)は 0/0 になるので拒否。
    - ``truncate``: 正の有限値(既定 4.0 = 片側 4σ で打ち切り)。
    - 要素数 ``prod(2r+1)`` が ``PSF_MAX_ELEMENTS``(``2**24``)を超えると拒否
      (σ≈300 で 64 GB を確保しかけた実測が動機)。

    使いどころ: ``vol_richardson_lucy(vol, psf)`` の ``psf``。RL 側でも合計 1 に
    再正規化するので、ここで作ったカーネルをそのまま渡してよい。"""
    s = np.atleast_1d(np.asarray(sigma, dtype=np.float64))
    if s.size == 1:
        s = np.repeat(s, 3)
    if s.size != 3 or not np.isfinite(s).all() or (s <= 0.0).any():
        raise ValueError("sigma must be a positive scalar or length-3 "
                         "(sz, sy, sx), got %r" % (sigma,))
    tr = float(truncate)
    if not np.isfinite(tr) or tr <= 0.0:
        raise ValueError("truncate must be positive and finite, got %r"
                         % (truncate,))
    # PSF は本質的に小さいカーネル。sigma に桁違いの値が紛れると
    # (2⌈truncate·σ⌉+1)³ を従順に確保してしまう(連鎖ファザー wave-4 実測:
    # σ≈300 で 64GB / 90 秒)。暗黙の前提を fail-closed で明示する。
    sides = 2 * np.ceil(tr * s).astype(np.int64) + 1
    if math.prod(int(side) for side in sides) > PSF_MAX_ELEMENTS:
        raise ValueError(
            "PSF kernel would be %s voxels (> PSF_MAX_ELEMENTS=%d, ~%d MB); "
            "PSFs are small by nature — check sigma=%r / truncate=%r"
            % ("x".join(str(int(x)) for x in sides), PSF_MAX_ELEMENTS,
               PSF_MAX_ELEMENTS * 8 // 2 ** 20, sigma, truncate))
    if (s * s <= 0.0).any():
        raise ValueError("sigma %r is so small that sigma**2 underflows to 0 — "
                         "the Gaussian would be 0/0 = NaN; use a representable "
                         "sigma (> ~1.5e-154)" % (sigma,))
    axes = []
    for si in s:
        r = int(np.ceil(tr * si))
        x = np.arange(-r, r + 1, dtype=np.float64)
        axes.append(np.exp(-(x * x) / (2.0 * si * si)))
    k = axes[0][:, None, None] * axes[1][None, :, None] * axes[2][None, None, :]
    return k / k.sum()


def vol_richardson_lucy(vol, psf, iterations=10, clip_tiny=1e-12):
    """Richardson–Lucy deconvolution of a non-negative volume by a known PSF.

    *psf* is a 3-D non-negative kernel (any odd/even size smaller than the
    volume; it is normalised to sum 1 internally so overall intensity is
    preserved). *iterations* trades sharpness against noise amplification —
    5-30 is the practical range (see the module notes on semi-convergence).

    Negative voxels are refused (RL is a Poisson model) — except *rounding
    dust*: values no lower than ``-NEGATIVE_DUST_TOL * max|vol|`` (1e-9
    relative; an FFT-blurred observation typically carries -1e-16) are clipped
    to 0 instead of rejected, so the module's own forward model feeds back in.

    Returns the deblurred ``(D, H, W)`` float64 volume (non-negative).
    Measured on the test scene (binary sphere pair blurred by a sigma-2
    Gaussian): the RMSE to ground truth falls to 0.81x the blurred
    observation's at 10 iterations and 0.68x at 50 — genuine but *gradual*,
    because the residual is dominated by the spheres' hard edges, which RL
    recovers slowly. What converges fast is the *forward consistency*:
    re-blurring the estimate reproduces the observation almost exactly (that
    is the quantity the RL update actually optimises).

    ``clip_tiny`` floors only the forward-model denominator. It does not set
    the initial estimate's scale; every positive finite value therefore keeps
    the arithmetic finite, although an excessively large floor suppresses the update.
    """
    v = _require_volume(vol)
    vmin = float(v.min())
    if vmin < 0.0:
        # Rounding dust: an FFT forward model (this module's own
        # vol_gaussian_psf + fftconvolve) returns -3.6e-16 where the exact
        # answer is 0. Relative to the data's scale that is nothing — tolerate
        # it (NEGATIVE_DUST_TOL x max |v|) and clip to 0; anything larger is
        # genuinely negative data and is still refused.
        scale = max(float(np.abs(v).max()), np.finfo(np.float64).tiny)
        if vmin < -NEGATIVE_DUST_TOL * scale:
            raise ValueError("vol has negative voxel(s) (min %g vs max |v| %g) — "
                             "Richardson-Lucy models non-negative (Poisson) "
                             "intensities; only rounding dust below %g x max|v| "
                             "is tolerated" % (vmin, scale, NEGATIVE_DUST_TOL))
        v = np.maximum(v, 0.0)
    k = np.ascontiguousarray(psf, dtype=np.float64)
    if k.ndim != 3:
        raise ValueError("psf must be a 3-D kernel, got a %d-D array" % (k.ndim,))
    if not np.isfinite(k).all() or (k < 0.0).any() or not (k > 0.0).any():
        raise ValueError("psf must be non-negative, finite and not all-zero")
    if any(ks > vs for ks, vs in zip(k.shape, v.shape)):
        raise ValueError("psf shape %r exceeds the volume shape %r"
                         % (k.shape, v.shape))
    n = int(iterations)
    if n != iterations or n < 1:
        raise ValueError("iterations must be a positive integer, got %r"
                         % (iterations,))
    ct = float(clip_tiny)
    if not np.isfinite(ct) or ct <= 0.0:
        raise ValueError("clip_tiny must be a small positive finite number "
                         "(it floors the RL denominator against 0/0 = NaN), "
                         "got %r" % (clip_tiny,))
    # Scale before summing: finite PSF coefficients can have an overflowing
    # direct sum (for example two float64 maxima), even though their
    # sum-to-one normalisation is perfectly representable.
    k = k / float(k.max())
    total = float(k.sum())
    if not np.isfinite(total) or total <= 0.0:
        raise ValueError("psf normalisation must have a positive finite sum")
    k = k / total
    normalised_total = float(k.sum())
    if not np.isfinite(k).all() or not np.isfinite(normalised_total) or normalised_total <= 0.0:
        raise ValueError("psf normalisation produced non-finite or all-zero coefficients")
    k_mirror = k[::-1, ::-1, ::-1]
    from scipy.fft import irfftn, next_fast_len, rfftn

    full_shape = tuple(vs + ks - 1 for vs, ks in zip(v.shape, k.shape))
    fft_shape = tuple(next_fast_len(size) for size in full_shape)
    spectrum = rfftn(k, fft_shape)
    mirror_spectrum = rfftn(k_mirror, fft_shape)
    same_crop = tuple(slice((ks - 1) // 2, (ks - 1) // 2 + vs)
                      for ks, vs in zip(k.shape, v.shape))
    # Exact adjoint K^T: 'same'-cropped convolution by k starts its crop at
    # (m-1)//2 per axis, so its adjoint is the FULL correlation cropped at
    # m//2 per axis. For odd kernel sizes this equals
    # fftconvolve(..., k_mirror, mode='same') exactly; for EVEN sizes 'same'
    # would be off by one voxel per even axis — the update then feeds each
    # correction to the wrong voxel and the estimate diverges (measured:
    # a 2x2x2 delta PSF blew a flat volume up to ~1e91 in 10 iterations).
    adj_crop = tuple(slice(ks // 2, ks // 2 + vs)
                     for ks, vs in zip(k.shape, v.shape))
    if not np.any(v):
        return np.zeros_like(v)

    def convolve_crop(image, kernel_spectrum, crop):
        full = irfftn(rfftn(image, fft_shape) * kernel_spectrum, fft_shape)
        full = full[tuple(slice(0, size) for size in full_shape)]
        return full[crop]

    est = np.full(v.shape, float(v.mean()))
    for _ in range(n):
        # 核のスペクトルを 1 回だけ作り(第 3 便)、同じ FFT 形で畳み込む。
        denom = convolve_crop(est, spectrum, same_crop)
        ratio = v / np.maximum(denom, ct)
        est = est * convolve_crop(ratio, mirror_spectrum, adj_crop)
        np.maximum(est, 0.0, out=est)
        if not np.isfinite(est).all():
            raise ValueError("vol_richardson_lucy: update became non-finite; rescale vol or clip_tiny")
    return np.ascontiguousarray(est, dtype=np.float64)
