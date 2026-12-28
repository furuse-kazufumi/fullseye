# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""anomaly_patch — patch-feature anomaly detection from good samples only (classical features, no learned network).

The family of methods that dominates visual-inspection research learns what *good* looks like
from a handful of good images and scores every patch of a test image by how far its feature is
from the good ones. The usual features come from a pretrained deep network; here they are
**classical, interpretable and deterministic**: multi-resolution gradient (structure-tensor)
channels, Gabor energies, rotation-invariant uniform local binary patterns, local spectral
bands and colour. Two scorers are built on them and share one yard-stick (``anomeval``):

  * :func:`patchdist_fit` / :func:`patchdist_score` — **a normal distribution per position**
    (a multivariate Gaussian of the patch feature at every grid cell; Mahalanobis distance).
    The covariance is estimated from n good images, so for n <= D (D = feature dimension) it is
    singular: the shrinkage toward ``tr(S)/D * I`` is therefore *declared* (``shrinkage="auto"``
    is the Ledoit–Wolf analytic intensity, a number in [0, 1] fixes it) and reported in the
    model; ``shrinkage="none"`` is only accepted when the covariance is full rank and is
    otherwise refused with a ``ValueError``.
  * :func:`patchbank_fit` / :func:`patchbank_score` — **a memory bank of good patch features**
    and the distance to the k nearest ones (exact, brute force). The bank is thinned by greedy
    k-centre covering (``coreset``), the covering radius is reported, and ``position_weight``
    appends the grid position to the feature so that a patch is compared with good patches from
    *where it should be*.

The feature stage is a separate op, :func:`patch_features`, so the features can be inspected and
reused. Everything is deterministic: random choices (the covering start, the random
projection, the random subset of dimensions) take an explicit ``seed``.

Assumptions (stated): good samples share a distribution per position (the Gaussian scorer) or
are covered by a modest number of patch prototypes (the bank). A stack that mixes defective
images into the good set weakens both; the bank is the more tolerant one, the Gaussian the more
data-efficient one.

References (published literature only): T. Defard et al., ICPR Workshops 2020 (a Gaussian per
position, Mahalanobis); K. Roth et al., CVPR 2022 (a memory bank of patch features and a
greedy coreset); O. Sener, S. Savarese, ICLR 2018 (k-centre greedy); O. Ledoit, M. Wolf,
J. Multivar. Anal. 88:365, 2004 (the analytic shrinkage intensity); T. Ojala et al., IEEE TPAMI
24:971, 2002 (rotation-invariant uniform local binary patterns); J. G. Daugman, JOSA A 2:1160,
1985 (Gabor).
"""
from __future__ import annotations

import math

import numpy as np

from pixel_scale import _check_scale, _scale_of

__all__ = ["patch_features", "patchdist_fit", "patchdist_score", "patchbank_fit",
           "patchbank_score", "FEATURE_GROUPS"]

#: feature groups: mean intensity / structure tensor / Gabor energy / rotation-invariant uniform LBP
#: histogram / local spectral bands of the patch / colour opponents (needs an (H, W, 3) image).
FEATURE_GROUPS = ("intensity", "gradient", "gabor", "lbp", "fourier", "color")

_MAX_VALUES = 1 << 27                  # memory guard for one call
_MAX_FEATURES = 1 << 26                # stored model feature values
_EPS = 1e-12
_LBP_BINS = 10
_FOURIER_BANDS = 3
_KNN_BANK_BLOCK = 8192               # cap one query distance slab at about 16 MiB
_PATCH_BLOCK_VALUES = 1 << 20        # 一時ブロックの上限。 / Target size of a temporary patch block.


# ----------------------------------------------------------------------------- validation
def _int(v, name, op, lo, hi):
    if isinstance(v, (bool, np.bool_)):
        raise ValueError("%s: %s must be an integer, got %r" % (op, name, v))
    if isinstance(v, (float, np.floating)) and math.isfinite(float(v)) and float(v) == int(v):
        v = int(v)
    if not isinstance(v, (int, np.integer)):
        raise ValueError("%s: %s must be an integer, got %r" % (op, name, v))
    v = int(v)
    if not lo <= v <= hi:
        raise ValueError("%s: %s must be in [%d, %d], got %d" % (op, name, lo, hi, v))
    return v


def _num(v, name, op, lo, hi, lo_open=False):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number, got %r" % (op, name, v)) from None
    if isinstance(v, (bool, np.bool_)) or not math.isfinite(f) or f > hi or f < lo or (lo_open and f == lo):
        raise ValueError("%s: %s must be in %s%g, %g], got %r" % (op, name, "(" if lo_open else "[", lo, hi, v))
    return f


def _spec(patch, stride, scales, groups, n_orient, op):
    patch = _int(patch, "patch", op, 2, 64)
    stride = _int(stride, "stride", op, 1, patch)
    if isinstance(scales, (int, float, np.integer, np.floating)):
        scales = (scales,)
    sc = tuple(_num(s, "scales", op, 0.5, 16.0) for s in scales)
    if len(sc) == 0 or len(set(sc)) != len(sc):
        raise ValueError("%s: scales must be a non-empty list of distinct sigmas (px), got %r" % (op, scales))
    if isinstance(groups, str):
        groups = (groups,)
    gr = tuple(groups)
    bad = [g for g in gr if g not in FEATURE_GROUPS]
    if len(gr) == 0 or bad or len(set(gr)) != len(gr):
        raise ValueError("%s: groups must be a non-empty subset of %s, got %r" % (op, FEATURE_GROUPS, groups))
    return {"patch": patch, "stride": stride, "scales": sc, "groups": gr,
            "n_orient": _int(n_orient, "n_orient", op, 1, 16)}


def _images(x, name, op, min_n=1):
    """(n, H, W) gray or (n, H, W, 3) colour, finite float64."""
    if isinstance(x, (list, tuple)):
        if len(x) == 0:
            raise ValueError("%s: %s is empty (0 images)" % (op, name))
        raw = [np.asarray(item) for item in x]
        total = sum(item.size for item in raw)
        if total > _MAX_VALUES:
            raise ValueError("%s: %s has %d values (> %d); downsample first" %
                             (op, name, total, _MAX_VALUES))
        arrs = [np.asarray(item, dtype=np.float64) for item in raw]
        if len({a.shape for a in arrs}) != 1:
            raise ValueError("%s: images in %s differ in shape: %s" % (op, name, sorted({a.shape for a in arrs})))
        a = np.stack(arrs, axis=0)
    else:
        raw = np.asarray(x)
        if raw.size > _MAX_VALUES:
            raise ValueError("%s: %s has %d values (> %d); downsample first" %
                             (op, name, raw.size, _MAX_VALUES))
        a = np.asarray(raw, dtype=np.float64)
    if a.size == 0:
        raise ValueError("%s: %s is empty" % (op, name))
    if a.ndim == 2:
        a = a[None]
    if a.ndim not in (3, 4) or (a.ndim == 4 and a.shape[-1] != 3):
        raise ValueError("%s: %s must be (n, H, W) or (n, H, W, 3), got shape %s" % (op, name, a.shape))
    if a.size > _MAX_VALUES:
        raise ValueError("%s: %s has %d values (> %d); downsample first" % (op, name, a.size, _MAX_VALUES))
    if a.shape[0] < min_n:
        raise ValueError("%s: %s needs at least %d images, got %d" % (op, name, min_n, a.shape[0]))
    if not np.isfinite(a).all():
        raise ValueError("%s: %s contains non-finite values" % (op, name))
    return a


def _one(x, name, op):
    a = np.asarray(x, dtype=np.float64)
    if a.size == 0:
        raise ValueError("%s: %s is empty" % (op, name))
    if a.ndim == 2 or (a.ndim == 3 and a.shape[-1] == 3):
        if not np.isfinite(a).all():
            raise ValueError("%s: %s contains non-finite values" % (op, name))
        return a
    raise ValueError("%s: %s must be a 2-D image or (H, W, 3), got shape %s" % (op, name, a.shape))


# ----------------------------------------------------------------------------- pixel channels
def _gray(img):
    return img if img.ndim == 2 else img @ np.array([0.299, 0.587, 0.114])


def _gabor_kernel(scale, theta):
    """Zero-mean complex Gabor: wavelength 4*scale px, envelope sigma 0.56*wavelength."""
    lam = 4.0 * scale
    se = 0.56 * lam
    half = int(math.ceil(3.0 * se))
    yy, xx = np.mgrid[-half:half + 1, -half:half + 1].astype(np.float64)
    env = np.exp(-(xx * xx + yy * yy) / (2.0 * se * se))
    u = xx * math.cos(theta) + yy * math.sin(theta)
    g = env * np.exp(2j * math.pi * u / lam)
    g -= env * (g.sum() / env.sum())
    return g, half


def _gabor_energy(gray, scale, k, n_orient):
    from scipy.signal import fftconvolve        # noqa: PLC0415
    g, half = _gabor_kernel(scale, math.pi * k / n_orient)
    lim = min(gray.shape) - 1
    if half > lim:                              # kernel larger than the image: crop its support
        c = half
        g = g[c - lim:c + lim + 1, c - lim:c + lim + 1]
        half = lim
    pad = np.pad(gray, half, mode="reflect")
    return np.abs(fftconvolve(pad, g, mode="valid"))


def _lbp_riu2(sm, r):
    """Rotation-invariant uniform LBP code (0..9) with 8 compass neighbours at integer radius r."""
    h, w = sm.shape
    r = min(max(1, int(r)), min(h, w) - 1)
    import native_kernels
    done = native_kernels.try_lists("lbp_riu2", [sm], (h, w, r), (h, w))
    if done is not None:
        return done.astype(np.int64)
    pad = np.pad(sm, r, mode="reflect")
    bits = []
    for a in range(8):
        dy = int(round(-r * math.sin(2.0 * math.pi * a / 8.0)))
        dx = int(round(r * math.cos(2.0 * math.pi * a / 8.0)))
        bits.append(pad[r + dy:r + dy + h, r + dx:r + dx + w] >= sm)
    b = np.stack(bits).astype(np.int8)
    trans = sum((b[a] != b[(a + 1) % 8]).astype(np.int8) for a in range(8))
    return np.where(trans <= 2, b.sum(axis=0), 9)


def _pixel_channels(img, gray, spec):
    """画素特徴を一つずつ作る。 / Generate pixel channels one at a time."""
    from scipy import ndimage as ndi            # noqa: PLC0415
    for s in spec["scales"]:
        tag = "s%g" % s
        if "intensity" in spec["groups"]:
            yield "mean_" + tag, ndi.gaussian_filter(gray, s, mode="reflect")
        if "gradient" in spec["groups"]:
            gx = ndi.gaussian_filter(gray, s, order=(0, 1), mode="reflect")
            gy = ndi.gaussian_filter(gray, s, order=(1, 0), mode="reflect")
            mag = np.hypot(gx, gy)
            den = mag + _EPS
            yield "grad_mag_" + tag, mag
            yield "grad_c2_" + tag, (gx * gx - gy * gy) / den
            yield "grad_s2_" + tag, 2.0 * gx * gy / den
            del gx, gy, mag, den
        if "gabor" in spec["groups"]:
            for k in range(spec["n_orient"]):
                yield "gabor%d_%s" % (k, tag), _gabor_energy(gray, s, k, spec["n_orient"])
        if "lbp" in spec["groups"]:
            code = _lbp_riu2(ndi.gaussian_filter(gray, 0.5 * s, mode="reflect") if s > 1.0 else gray,
                             int(round(s)))
            for c in range(_LBP_BINS):
                yield "lbp%d_%s" % (c, tag), (code == c).astype(np.float64)
            del code
        if "color" in spec["groups"]:
            sm = np.stack([ndi.gaussian_filter(img[..., c], s, mode="reflect") for c in range(3)], axis=-1)
            yield "opp_rg_" + tag, sm[..., 0] - sm[..., 1]
            yield "opp_yb_" + tag, 0.5 * (sm[..., 0] + sm[..., 1]) - sm[..., 2]
            del sm


def _pool(chans, patch, stride, *, shape=None, out=None):
    """窓の画素平均を書き込む。 / Write the box mean of each selected channel."""
    if out is None:
        shape = np.asarray(chans[0]).shape
        h, w = shape
        out = np.empty(((h - patch) // stride + 1, (w - patch) // stride + 1, len(chans)))
        chans = enumerate(chans)
    h, w = shape
    gh, gw = out.shape[:2]
    ii = np.empty((h + 1, w + 1), dtype=np.float64)
    r0 = np.arange(gh) * stride
    c0 = np.arange(gw) * stride
    for k, channel in chans:
        ii.fill(0.0)
        np.cumsum(channel, axis=0, out=ii[1:, 1:])
        np.cumsum(ii[1:, 1:], axis=1, out=ii[1:, 1:])
        a = ii[r0[:, None] + patch, c0[None, :] + patch]
        b = ii[r0[:, None], c0[None, :] + patch]
        d = ii[r0[:, None] + patch, c0[None, :]]
        e = ii[r0[:, None], c0[None, :]]
        out[..., k] = (a - b - d + e) / float(patch * patch)
    return out


def _fourier_into(gray, patch, stride, bands, out):
    """窓ごとの周波数特徴を分割して書き込む。 / Write spectral bands in blocks of independent windows."""
    from numpy.lib.stride_tricks import sliding_window_view      # noqa: PLC0415
    win = sliding_window_view(gray, (patch, patch))[::stride, ::stride]
    gh, gw = win.shape[:2]
    han = np.outer(np.hanning(patch + 2)[1:-1], np.hanning(patch + 2)[1:-1])
    rad = np.hypot(np.fft.fftfreq(patch)[:, None], np.fft.fftfreq(patch)[None, :])
    edges = np.linspace(0.0, 0.75, _FOURIER_BANDS + 1)          # corner frequency of a patch is 0.707
    non_dc = rad > 0
    masks = [(dst, (rad > edges[b]) & (rad <= edges[b + 1])) for b, dst in bands]
    step = max(2, _PATCH_BLOCK_VALUES // (patch * patch))
    for start in range(0, gh * gw, step):
        stop = min(start + step, gh * gw)
        # 最後の窓だけでも加算順を保つ。 / Keep the reduction order when the tail has one window.
        first = start - 1 if start and stop - start == 1 else start
        r, c = np.divmod(np.arange(first, stop), gw)
        power = np.abs(np.fft.fft2(win[r, c] * han, axes=(-2, -1))) ** 2
        tot = power[..., non_dc].sum(axis=-1) + _EPS
        for dst, mask in masks:
            out[r, c, dst] = np.log10(power[..., mask].sum(axis=-1) / tot + 1e-6)


def _feature_shape(img, spec):
    """格子と特徴軸の大きさを求める。 / Get grid and feature dimensions before allocating."""
    h, w = img.shape[:2]
    patch, stride = spec["patch"], spec["stride"]
    if min(h, w) < patch:
        raise ValueError("patch_features: the image %s is smaller than patch=%d" % ((h, w), patch))
    if "color" in spec["groups"] and img.ndim != 3:
        raise ValueError("patch_features: group 'color' needs an (H, W, 3) image")
    widths = {"intensity": 1, "gradient": 3, "gabor": spec["n_orient"], "lbp": _LBP_BINS,
              "color": 2, "fourier": 0}
    pixel_dim = len(spec["scales"]) * sum(widths[group] for group in spec["groups"])
    dim = pixel_dim + (_FOURIER_BANDS if "fourier" in spec["groups"] else 0)
    return (h - patch) // stride + 1, (w - patch) // stride + 1, dim


def _features_into(img, spec, dims, out, total_dim):
    """選んだ特徴を出力に直接書く。 / Write selected features directly into the destination."""
    gray = _gray(img)
    positions = {dim: j for j, dim in enumerate(dims)}
    names = [""] * len(dims)
    has_fourier = "fourier" in spec["groups"]
    pixel_dim = total_dim - (_FOURIER_BANDS if has_fourier else 0)

    def selected_channels():
        for i, (name, channel) in enumerate(_pixel_channels(img, gray, spec)):
            if i in positions:
                j = positions[i]
                names[j] = name
                yield j, channel

    if any(dim < pixel_dim for dim in dims):
        _pool(selected_channels(), spec["patch"], spec["stride"], shape=gray.shape, out=out)
    if has_fourier:
        bands = [(i - pixel_dim, j) for i, j in positions.items() if i >= pixel_dim]
        if bands:
            _fourier_into(gray, spec["patch"], spec["stride"], bands, out)
            for b, j in bands:
                names[j] = "fourier_b%d" % b
    return names


def _features_of(img, spec):
    """画像一枚のパッチ特徴と名前。 / All patch features and channel names for one image."""
    gh, gw, dim = _feature_shape(img, spec)
    out = np.empty((gh, gw, dim))
    names = _features_into(img, spec, range(dim), out, dim)
    return out, names


def _stack_features(stack, spec):
    f0, names = _features_of(stack[0], spec)
    out = np.empty((stack.shape[0],) + f0.shape)
    out[0] = f0
    for i in range(1, stack.shape[0]):
        out[i] = _features_of(stack[i], spec)[0]
    return out, names


def patch_features(image, patch=8, stride=4, scales=(1.0, 2.0, 4.0), groups=("gradient", "gabor", "lbp"),
                   n_orient=4):
    """Classical patch features on a grid: one D-vector per patch (``table``).

    ``image`` is (H, W) or (H, W, 3). Pixel channels are computed at every Gaussian scale in
    ``scales`` (sigma, px) and averaged over ``patch`` x ``patch`` windows every ``stride`` px:
    ``intensity`` (smoothed mean), ``gradient`` (Gaussian-derivative magnitude and the
    doubled-angle components |g|cos2t, |g|sin2t: the structure tensor), ``gabor`` (zero-mean
    Gabor energy, wavelength 4 sigma, ``n_orient`` orientations), ``lbp`` (histogram of the 10
    rotation-invariant uniform local binary patterns, radius = round(sigma)), ``color``
    (red-green and yellow-blue opponents, needs a colour image). ``fourier`` is computed on the
    raw patches, not per scale: the log share of a Hann-windowed patch's spectrum in three
    radial bands. Returns ``features`` (gh, gw, D), ``names`` (D), ``grid`` (gh, gw), ``dim``
    and the parameters.

    Raises ``ValueError`` on an empty / non-finite / wrongly shaped image, an image smaller
    than ``patch``, unknown groups, or ``color`` on a gray image.
    """
    op = "patch_features"
    img = _one(image, "image", op)
    spec = _spec(patch, stride, scales, groups, n_orient, op)
    f, names = _features_of(img, spec)
    return {"features": f, "names": names, "grid": f.shape[:2], "dim": f.shape[-1],
            "patch": spec["patch"], "stride": spec["stride"], "scales": spec["scales"],
            "groups": spec["groups"], "n_orient": spec["n_orient"]}


# ----------------------------------------------------------------------------- shrinkage
def _lw_intensity(xc, s_mle):
    """Ledoit–Wolf (2004) analytic intensity for one position. xc: (n, D) centred, s_mle = xc'xc/n."""
    n, d = xc.shape
    m = np.trace(s_mle) / d
    d2 = float(((s_mle - m * np.eye(d)) ** 2).sum()) / d
    if d2 <= 0.0:
        return 1.0
    b2 = (float((np.sum(xc * xc, axis=1) ** 2).sum()) - n * float((s_mle ** 2).sum())) / (n * n * d)
    return float(min(max(b2, 0.0) / d2, 1.0))


def _shrinkage_spec(shrinkage, op):
    if isinstance(shrinkage, str):
        if shrinkage not in ("auto", "none"):
            raise ValueError("%s: shrinkage must be 'auto', 'none' or a number in [0, 1], got %r" % (op, shrinkage))
        return shrinkage
    f = _num(shrinkage, "shrinkage", op, 0.0, 1.0)
    return "none" if f == 0.0 else f                                 # 0 means no shrinkage: the full-rank rule applies


def _gauss_fit(feats, shrinkage, ridge, op):
    """Per-position mean, precision matrix of the shrunk covariance and the shrinkage used. feats (n, gh, gw, D)."""
    n, gh, gw, d = feats.shape
    mean = feats.mean(axis=0)
    mean_square = float(np.mean(feats ** 2))
    xc = feats - mean
    s = np.einsum("nijd,nije->ijde", xc, xc) / n                    # maximum-likelihood covariance per position
    m = np.trace(s, axis1=2, axis2=3) / d
    if not float(np.median(m)) > 1e-18 * max(mean_square, _EPS):
        raise ValueError("%s: the good images show no variation in the features (the median variance is zero relative to the feature scale); "
                         "an identical stack gives no model of what varies" % op)
    ident = np.eye(d)
    if shrinkage == "auto":
        lam = np.empty(gh * gw)
        xflat = xc.reshape(n, -1, d)
        sflat = s.reshape(-1, d, d)
        for a in range(0, gh * gw, 256):
            xb = xflat[:, a:a + 256, :]
            sb = sflat[a:a + 256]
            mb = np.trace(sb, axis1=1, axis2=2) / d
            d2 = ((sb - mb[:, None, None] * ident) ** 2).sum((1, 2)) / d
            # 共分散は計算済み。 / The covariance has already used the centred samples.
            np.square(xb, out=xb)
            b2 = ((np.sum(xb, axis=2) ** 2).sum(axis=0)
                  - n * (sb ** 2).sum((1, 2))) / (n * n * d)
            lam[a:a + len(sb)] = np.where(d2 <= 0.0, 1.0,
                                           np.minimum(np.maximum(b2, 0.0) / d2, 1.0))
        lam = lam.reshape(gh, gw)
        del xb, xflat
    elif shrinkage == "none":
        lam = np.zeros((gh, gw))
    else:
        lam = np.full((gh, gw), float(shrinkage))
    del xc
    if shrinkage == "none" and n - 1 < d:
        raise ValueError("%s: shrinkage='none' needs a full-rank covariance, but n=%d good images "
                         "give rank <= %d for D=%d features; declare a shrinkage (shrinkage='auto' or a "
                         "number in (0, 1]) or use more good images / fewer features" % (op, n, n - 1, d))
    diag = None if shrinkage == "none" else ridge * max(float(np.median(m)), _EPS) * ident
    prec = np.empty(s.shape)
    # 全位置の中央値で正則化し、行ブロックごとに解く。 / Keep the whole-grid ridge and solve in row blocks.
    step = max(1, _PATCH_BLOCK_VALUES // (gw * d * d))
    try:
        for start in range(0, gh, step):
            rows = slice(start, start + step)
            weight = lam[rows]
            sig = (1.0 - weight)[..., None, None] * s[rows] + (weight * m[rows])[..., None, None] * ident
            if diag is not None:
                sig += diag
            chol = np.linalg.cholesky(sig)
            cinv = np.linalg.solve(chol, np.broadcast_to(ident, chol.shape))
            prec[rows] = np.einsum("ijkd,ijke->ijde", cinv, cinv)  # (L L')^-1 = L'^-1 L^-1
    except np.linalg.LinAlgError:
        raise ValueError("%s: the covariance is singular at some position with shrinkage=%r (a feature "
                         "is constant over the good images there); drop that feature group or raise "
                         "the shrinkage" % (op, shrinkage)) from None
    return mean, prec, lam


def _upsample_smooth(grid_map, shape, spec, smooth):
    from scipy import ndimage as ndi            # noqa: PLC0415
    gh, gw = grid_map.shape
    p, st = spec["patch"], spec["stride"]
    rr = np.clip((np.arange(shape[0]) - (p - 1) / 2.0) / st, 0, gh - 1)
    cc = np.clip((np.arange(shape[1]) - (p - 1) / 2.0) / st, 0, gw - 1)
    full = ndi.map_coordinates(grid_map, np.meshgrid(rr, cc, indexing="ij"), order=1, mode="nearest")
    return ndi.gaussian_filter(full, smooth, mode="nearest") if smooth > 0 else full


def _spec_of(model, op, kind):
    if not isinstance(model, dict) or model.get("kind") != kind:
        raise ValueError("%s: model must be the dict returned by %s" % (
            op, "patchdist_fit" if kind == "patchdist" else "patchbank_fit"))
    return {"patch": model["patch"], "stride": model["stride"], "scales": tuple(model["scales"]),
            "groups": tuple(model["groups"]), "n_orient": model["n_orient"]}


def _check_shape(img, model, op):
    if tuple(img.shape[:2]) != tuple(model["image_shape"]) or (img.ndim == 3) != bool(model["colour"]):
        raise ValueError("%s: the test image %s does not match the model's training images %s%s"
                         % (op, img.shape, tuple(model["image_shape"]), " (colour)" if model["colour"] else ""))


def _select_dims(d, n_dims, seed, op):
    if n_dims is None:
        return np.arange(d)
    nd = _int(n_dims, "n_dims", op, 1, d)
    return np.sort(np.random.default_rng(_int(seed, "seed", op, 0, 2 ** 31 - 1)).permutation(d)[:nd])


def patchdist_fit(stack, patch=8, stride=4, scales=(1.0, 2.0, 4.0), groups=("gradient", "gabor", "lbp"),
                  n_orient=4, shrinkage="auto", n_dims=None, seed=0, ridge=1e-6, pool="position"):
    """良品画像のパッチ特徴から正規分布を学習する。

    Learn a normal distribution of the patch feature at every grid position from good images (``table``).

    ``stack`` is (n, H, W) or (n, H, W, 3) of good images, n >= 2, registered well enough that a
    grid cell sees the same content. The feature is ``patch_features`` (same parameters). At
    every cell the mean and the covariance (maximum likelihood, divided by n) of the D-dimensional
    feature are estimated; n <= D makes the covariance singular, so the **shrinkage toward
    tr(S)/D * I is declared**: ``"auto"`` is the Ledoit–Wolf analytic intensity per position,
    a number in (0, 1] fixes it, ``"none"`` (or 0) is accepted only when n - 1 >= D and the
    covariance is positive definite and otherwise refused. ``n_dims`` keeps a seeded random subset of the
    D dimensions (the memory trick of the original method), ``ridge`` (relative to the median
    variance, applied unless ``shrinkage="none"``) is a numerical floor against exactly constant
    channels. ``pool="position"`` (default) estimates one distribution per grid cell, right when
    the content is registered; ``pool="global"`` estimates ONE distribution from the patches of
    all cells and images (n * gh * gw samples, overlapping patches are not independent), right
    for a stationary texture whose content at a cell differs from image to image and which has
    far more samples than dimensions.

    Returns the model: per-position ``mean`` and ``precision`` (inverse of the shrunk
    covariance), ``shrinkage_map`` and its mean ``shrinkage_mean``, ``n_train``, ``dim``,
    ``dims`` (kept channels), the feature parameters and ``image_shape``. Pass it to
    ``patchdist_score``.

    Raises ``ValueError`` for fewer than two images, a singular covariance with
    ``shrinkage="none"``, a constant feature that stays singular, or invalid parameters.

    特徴は順に計算し、位置ごとの精度行列が大きすぎる場合は学習前に拒否する。
    Features are extracted a channel or a block of patches at a time. A position model still
    stores a dense precision matrix at each cell; if the model is too large, reduce
    ``n_dims`` or increase ``stride``. Use ``pool="global"`` for a shared distribution.

    >>> good = np.stack([np.full((8, 8), v) for v in (0.25, 0.5, 0.75)])
    >>> model = patchdist_fit(good, stride=2, scales=(1.0,), groups=("intensity",), shrinkage=1.0)
    >>> np.testing.assert_allclose(model["mean"], 0.5)
    """
    op = "patchdist_fit"
    st = _images(stack, "stack", op, min_n=2)
    spec = _spec(patch, stride, scales, groups, n_orient, op)
    sh = _shrinkage_spec(shrinkage, op)
    rg = _num(ridge, "ridge", op, 0.0, 1.0)
    if "color" in spec["groups"] and st.ndim != 4:
        raise ValueError("%s: group 'color' needs colour images (n, H, W, 3)" % op)
    if pool not in ("position", "global"):
        raise ValueError("%s: pool must be 'position' or 'global', got %r" % (op, pool))
    gh, gw, dim = _feature_shape(st[0], spec)
    dims = _select_dims(dim, n_dims, seed, op)
    d = len(dims)
    cells = gh * gw
    if pool == "position" and cells * d * d > _MAX_FEATURES:
        raise ValueError("%s: the per-position precision matrices need %d values (> %d); use n_dims <= %d, "
                         "a larger stride, or pool='global' if a shared distribution fits your data"
                         % (op, cells * d * d, _MAX_FEATURES, math.isqrt(_MAX_FEATURES // cells)))
    feature_count = st.shape[0] * cells * d
    feature_limit = _MAX_VALUES if pool == "global" else _MAX_FEATURES
    if feature_count > feature_limit:
        raise ValueError("%s: %d selected feature values (> %d); use fewer images, a smaller n_dims or a larger stride"
                         % (op, feature_count, feature_limit))
    # 旧実装と同じ特徴軸先頭の配置で集計する。 / Preserve the feature-first memory layout and reduction order.
    feats = np.empty((d, st.shape[0], gh, gw)).transpose(1, 2, 3, 0)
    for i, image in enumerate(st):
        names = _features_into(image, spec, dims, feats[i], dim)
    if pool == "global":
        mean, prec, lam = _gauss_fit(feats.reshape(-1, 1, 1, d), sh, rg, op)
        mean = np.broadcast_to(mean, (gh, gw, mean.shape[-1]))
        prec = np.broadcast_to(prec, (gh, gw) + prec.shape[2:])
        lam = np.broadcast_to(lam, (gh, gw))
    else:
        mean, prec, lam = _gauss_fit(feats, sh, rg, op)
    return {"kind": "patchdist", "mean": mean, "precision": prec, "shrinkage_map": lam, "pool": pool,
            "shrinkage_mean": float(lam.mean()), "shrinkage": sh, "n_train": int(st.shape[0]),
            "dim": d, "dims": dims, "names": names,
            "grid": mean.shape[:2], "image_shape": tuple(st.shape[1:3]), "colour": st.ndim == 4,
            "patch": spec["patch"], "stride": spec["stride"], "scales": spec["scales"],
            "groups": spec["groups"], "n_orient": spec["n_orient"], **_scale_of(st, stack)}


def patchdist_score(image, model, smooth=4.0):
    """画像の各パッチをモデルの正規分布に対するマハラノビス距離で採点する。

    Score one image against a per-position normal distribution: the Mahalanobis distance per patch (``table``).

    ``model`` comes from ``patchdist_fit``; ``image`` must have the training images' shape. The
    grid of distances ``sqrt((x - mu)' P (x - mu))`` is interpolated (bilinear, between patch
    centres) to the image size and smoothed by a Gaussian of ``smooth`` px (0 = no smoothing).
    Returns ``map`` (H, W; higher = more anomalous), ``grid`` (the raw distances),
    ``image_score`` (the maximum of the smoothed map), ``smooth`` and ``scale_checked``: True when the
    image is seen to be on the pixel scale of the good images. **False = this cannot be told**, so make
    sure of it yourself: most of the picture is far brighter or darker (the light, a large defect, or
    12 bit against 8 bit as floats), or the model was saved before 1.3.7 and does not hold the scale.

    Raises ``ValueError`` for a model that is not a ``patchdist_fit`` result, a different image
    shape, a negative / non-finite ``smooth``, or an image on another pixel scale than the good ones
    (as 0..1 against 0..255, or 8 against 12 or 16 bit integers); a defect within that scale is scored.

    選んだ特徴だけを保持し、格子上の距離は分割して求める。
    Only the selected channels are retained. Grid distances are evaluated in row blocks.

    >>> good = np.stack([np.full((8, 8), v) for v in (0.25, 0.5, 0.75)])
    >>> model = patchdist_fit(good, stride=2, scales=(1.0,), groups=("intensity",), shrinkage=1.0)
    >>> np.testing.assert_allclose(patchdist_score(good[1], model)["map"], 0.0, atol=1e-12)
    """
    op = "patchdist_score"
    spec = _spec_of(model, op, "patchdist")
    img = _one(image, "image", op)
    sm = _num(smooth, "smooth", op, 0.0, 64.0)
    _check_shape(img, model, op)
    checked = _check_scale(image, img, model, op, same_dtype_family=False)
    gh, gw, dim = _feature_shape(img, spec)
    dims = np.asarray(model["dims"])
    d = dims.size
    if dims.ndim != 1 or dims.dtype.kind not in "iu" or not d or np.any((dims < 0) | (dims >= dim)) or np.unique(dims).size != d:
        raise ValueError("%s: model dims must select distinct feature channels" % op)
    f = np.empty((d, gh, gw)).transpose(1, 2, 0)
    _features_into(img, spec, dims, f, dim)
    mean, precision = model["mean"], model["precision"]
    grid = np.empty((gh, gw))
    step = max(1, _PATCH_BLOCK_VALUES // (gw * d * d))
    for start in range(0, gh, step):
        rows = slice(start, start + step)
        x = f[rows] - mean[rows]
        d2 = np.einsum("ijd,ijde,ije->ij", x, precision[rows], x)
        grid[rows] = np.sqrt(np.maximum(d2, 0.0))
    full = _upsample_smooth(grid, img.shape[:2], spec, sm)
    return {"map": full, "grid": grid, "image_score": float(full.max()), "smooth": sm, "scale_checked": checked}


# ----------------------------------------------------------------------------- memory bank
def _position_columns(gh, gw, weight, d):
    ii, jj = np.meshgrid(np.arange(gh) / max(gh - 1, 1), np.arange(gw) / max(gw - 1, 1), indexing="ij")
    return weight * math.sqrt(d) * np.stack([ii, jj], axis=-1)


def _greedy_kcenter(x, m, seed, proj_dim):
    """Greedy k-centre selection of m rows of x (Sener and Savarese 2018) with distances in a seeded random
    projection to proj_dim dimensions. Returns the indices and the covering radius after the selection."""
    n, d = x.shape
    rng = np.random.default_rng(seed)
    z = x if (proj_dim is None or proj_dim >= d) else x @ (rng.standard_normal((d, proj_dim)) / math.sqrt(proj_dim))
    first = int(rng.integers(0, n))
    sel = np.empty(m, dtype=np.int64)
    sel[0] = first
    mind = ((z - z[first]) ** 2).sum(axis=1)
    for t in range(1, m):
        nxt = int(np.argmax(np.round(mind, 10)))
        sel[t] = nxt
        mind = np.minimum(mind, ((z - z[nxt]) ** 2).sum(axis=1))
    return sel, float(math.sqrt(max(float(mind.max()), 0.0)))


def patchbank_fit(stack, patch=8, stride=4, scales=(1.0, 2.0, 4.0), groups=("gradient", "gabor", "lbp"),
                  n_orient=4, coreset=0.1, proj_dim=32, position_weight=0.0, seed=0):
    """Build a memory bank of good patch features, thinned by greedy k-centre covering (``table``).

    ``stack`` is (n, H, W) or (n, H, W, 3) of good images (n >= 1). Features are standardised
    with the mean and the standard deviation of each dimension over all good patches. With
    ``position_weight`` > 0 the grid position (0..1 in each direction) times ``position_weight *
    sqrt(D)`` is appended, so a patch is compared with good patches from nearby positions
    (0 = position-free). ``coreset`` in (0, 1] is the fraction of patches kept: the greedy
    k-centre cover picks, from a seeded start, always the patch farthest from the ones already
    kept, measuring distances in a seeded random projection to ``proj_dim`` dimensions (None =
    exact). The covering radius in that space after the selection is returned: the largest
    distance from any good patch to the bank. ``coreset=1`` keeps everything (radius 0, no
    selection, so ``seed`` and ``proj_dim`` have no effect).

    Returns the model: ``bank`` (m, D'), ``mean`` / ``std`` (D), ``n_total`` patches, ``n_memory``,
    ``fraction``, ``covering_radius``, the feature parameters, ``image_shape`` and the pixel scale
    of the good images: ``input_range`` (min, max), ``input_quantiles`` (100 quantiles of the absolute
    value), ``input_integer`` (integer dtype or not) and ``input_dtype``.
    ``patchbank_score`` refuses an image on another scale (see there).

    Raises ``ValueError`` for invalid parameters, a feature that is constant over all good patches,
    or a stack that would exceed the memory guard.
    """
    op = "patchbank_fit"
    st = _images(stack, "stack", op, min_n=1)
    spec = _spec(patch, stride, scales, groups, n_orient, op)
    frac = _num(coreset, "coreset", op, 0.0, 1.0, lo_open=True)
    pw = _num(position_weight, "position_weight", op, 0.0, 100.0)
    seed = _int(seed, "seed", op, 0, 2 ** 31 - 1)
    pd = None if proj_dim is None else _int(proj_dim, "proj_dim", op, 1, 4096)
    if "color" in spec["groups"] and st.ndim != 4:
        raise ValueError("%s: group 'color' needs colour images (n, H, W, 3)" % op)
    feats, names = _stack_features(st, spec)
    n, gh, gw, d = feats.shape
    if feats.size > _MAX_FEATURES:
        raise ValueError("%s: %d feature values (> %d); use fewer images or a larger stride"
                         % (op, feats.size, _MAX_FEATURES))
    flat = feats.reshape(-1, d)
    mean = flat.mean(axis=0)
    std = flat.std(axis=0)
    floor = 1e-9 * max(float(std.max()), _EPS)
    if (std <= floor).any():
        bad = [names[i] for i in np.nonzero(std <= floor)[0][:5]]
        raise ValueError("%s: feature(s) %s are constant over all good patches (cannot be standardised); "
                         "drop that group or use richer images" % (op, bad))
    z = (feats - mean) / std
    if pw > 0.0:
        z = np.concatenate([z, np.broadcast_to(_position_columns(gh, gw, pw, d), (n, gh, gw, 2))], axis=-1)
    z = z.reshape(-1, z.shape[-1])
    m = int(min(z.shape[0], max(1, math.ceil(frac * z.shape[0]))))
    if m == z.shape[0]:                                   # nothing to thin: every patch is kept, the cover is exact
        sel, radius = np.arange(m), 0.0
    else:
        sel, radius = _greedy_kcenter(z, m, seed, pd)
    return {"kind": "patchbank", "bank": z[sel], "mean": mean, "std": std, "n_total": int(z.shape[0]),
            "n_memory": int(m), "fraction": float(m) / z.shape[0], "covering_radius": radius,
            "position_weight": pw, "names": names, "grid": (gh, gw), "image_shape": tuple(st.shape[1:3]),
            "colour": st.ndim == 4, "patch": spec["patch"], "stride": spec["stride"],
            "scales": spec["scales"], "groups": spec["groups"], "n_orient": spec["n_orient"],
            **_scale_of(st, stack)}


def _knn_dist(q, bank, k, chunk=256):
    """Mean distance to the k nearest rows of bank for every row of q (exact, chunked)."""
    b2 = (bank ** 2).sum(axis=1)
    out = np.empty(q.shape[0])
    for a in range(0, q.shape[0], chunk):
        qq = q[a:a + chunk]
        if bank.shape[0] > _KNN_BANK_BLOCK:
            top = np.full((len(qq), k), np.inf)
            q2 = (qq ** 2).sum(axis=1)[:, None]
            for j in range(0, bank.shape[0], _KNN_BANK_BLOCK):
                stop = min(j + _KNN_BANK_BLOCK, bank.shape[0])
                slab = qq @ bank[j:stop].T
                slab *= -2.0
                slab += q2
                slab += b2[None, j:stop]
                np.maximum(slab, 0.0, out=slab)
                merged = np.concatenate((top, slab), axis=1)
                merged.partition(k - 1, axis=1)
                top = merged[:, :k]
            out[a:a + chunk] = np.sqrt(top).mean(axis=1)
            continue
        d2 = qq @ bank.T
        d2 *= -2.0
        d2 += (qq ** 2).sum(axis=1)[:, None]
        d2 += b2[None, :]
        np.maximum(d2, 0.0, out=d2)
        if k == 1:
            out[a:a + chunk] = np.sqrt(d2.min(axis=1))
        else:
            d2.partition(k - 1, axis=1)
            out[a:a + chunk] = np.sqrt(d2[:, :k]).mean(axis=1)
    return out


def patchbank_score(image, model, k=1, smooth=4.0):
    """Score one image by the distance of each patch to its ``k`` nearest good patches in the bank (``table``).

    ``model`` comes from ``patchbank_fit``; ``image`` must have the training images' shape. The
    distance (Euclidean, in standardised feature space; the mean over the k nearest) is computed
    exactly by brute force, interpolated to the image size and smoothed by a Gaussian of
    ``smooth`` px. Returns ``map`` (H, W), ``grid`` (raw distances), ``image_score`` (maximum of
    the smoothed map), ``k``, ``smooth`` and ``scale_checked`` (True: the image is seen to be on the
    pixel scale of the good images; False: this cannot be told, see ``patchdist_score``).

    Raises ``ValueError`` for a model that is not a ``patchbank_fit`` result, a different image
    shape, ``k`` larger than the bank, a negative / non-finite ``smooth``, or an image on another
    pixel scale than the good images (integer vs float dtype, or most of the image many times brighter
    or darker and beyond their scale, as 0..1 against 0..255); a defect within that scale is scored.
    """
    op = "patchbank_score"
    spec = _spec_of(model, op, "patchbank")
    img = _one(image, "image", op)
    checked = _check_scale(image, img, model, op)
    sm = _num(smooth, "smooth", op, 0.0, 64.0)
    bank = model["bank"]
    kk = _int(k, "k", op, 1, bank.shape[0])
    _check_shape(img, model, op)
    f, _ = _features_of(img, spec)
    gh, gw, d = f.shape
    z = (f - model["mean"]) / model["std"]
    if model["position_weight"] > 0.0:
        z = np.concatenate([z, _position_columns(gh, gw, model["position_weight"], d)], axis=-1)
    grid = _knn_dist(z.reshape(-1, z.shape[-1]), bank, kk).reshape(gh, gw)
    full = _upsample_smooth(grid, img.shape[:2], spec, sm)
    return {"map": full, "grid": grid, "image_score": float(full.max()), "k": kk, "smooth": sm, "scale_checked": checked}
