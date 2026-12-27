"""Depth completion with an uncertainty per pixel: fill sparse or holed depth, say how sure, never change what was
measured, say "unknown" where it cannot be filled.

``depth_complete(depth, image=None, *, noise_mm, max_hole_px, step_mm, ...)`` returns the depth with every pixel
``flag``-ged: 0 measured (kept as given, uncertainty = ``noise_mm``), 1 filled (value and uncertainty), 2 unknown
(NaN), with the reason per pixel (``reason``: 0 none, 1 hole larger than ``max_hole_px``, 2 a step in depth runs
through the neighbourhood and nothing tells which side the pixel is on, 3 too few measured pixels around).

How a pixel is filled: a plane fitted by weighted least squares to the measured pixels around it, with Gaussian
weights of the smallest scale (1, 2, 4, ... px) that holds at least ``min_samples`` effective pixels. The
uncertainty is the standard deviation of the filled value against the true surface: the variance of the plane's
value at the pixel (the sandwich form for weighted least squares, which grows when the pixel lies outside its
samples) plus the scatter about the plane beyond ``noise_mm`` (where the surface is not a plane). Samples that lie
on one line (a scan line) do not make a plane: such a scale is skipped for the next. A neighbourhood whose scatter
about the plane is above ``step_mm / 4`` holds a step (two surfaces): there the fit is done again with the measured
pixels weighted also by their likeness to the pixel in ``image`` (a joint bilateral weight, ``guide_sigma`` in image
units); if the scatter is still above that, or there is no image, the pixel is unknown, so no value is made up
across a step. A ``noise_mm`` given too large makes the uncertainty too small where the surface is curved (the
excess scatter is taken for noise); too small makes it larger, and sets ``step_mm`` low (more unknown).

The tables of how well the uncertainty holds (error over uncertainty, coverage of 1 and 2 uncertainties) are in the
notes, also on cases outside this model (curved surfaces, an image whose edges are not depth edges, heavy-tailed
noise).
"""
from __future__ import annotations

import math

import numpy as np

MEASURED, FILLED, UNKNOWN = 0, 1, 2
R_NONE, R_LARGE_HOLE, R_STEP, R_FEW = 0, 1, 2, 3


def _gauss_kernels(s, H, W):
    """FFTs of the Gaussian of scale s and its moment kernels (dx, dy, dx2, dxdy, dy2), and of the squared
    Gaussian's, on a (2H, 2W) grid (zero padding: no wrap)."""
    r = int(math.ceil(3 * s))
    t = np.arange(-r, r + 1, dtype=np.float64)
    dy, dx = np.meshgrid(t, t, indexing="ij")
    g = np.exp(-(dx * dx + dy * dy) / (2 * s * s))
    shape = (H + 2 * r + 1, W + 2 * r + 1)
    ks = {"1": g, "x": g * dx, "y": g * dy, "xx": g * dx * dx, "xy": g * dx * dy, "yy": g * dy * dy}
    k2 = {k: v * g for k, v in ks.items()}
    F = {k: np.fft.rfft2(v[::-1, ::-1], s=shape) for k, v in ks.items()}
    F2 = {k: np.fft.rfft2(v[::-1, ::-1], s=shape) for k, v in k2.items()}
    return F, F2, r, shape


def _corr(Fa, Fk, r, shape, H, W):
    out = np.fft.irfft2(Fa * Fk, s=shape)
    return out[r:r + H, r:r + W]


def _plane_fit(z, m, s):
    """Weighted plane fit at every pixel with Gaussian weights of scale s over the measured pixels m.
    -> (value, scatter variance, variance of the value, effective n)."""
    H, W = z.shape
    F, F2, r, shape = _gauss_kernels(s, H, W)
    zm = np.where(m, z, 0.0)
    Fm = np.fft.rfft2(m.astype(np.float64), s=shape)
    Fz = np.fft.rfft2(zm, s=shape)
    Fzz = np.fft.rfft2(zm * zm, s=shape)
    c = lambda Fa, k: _corr(Fa, F[k], r, shape, H, W)
    c2 = lambda Fa, k: _corr(Fa, F2[k], r, shape, H, W)
    S1, Sx, Sy, Sxx, Sxy, Syy = (c(Fm, k) for k in ("1", "x", "y", "xx", "xy", "yy"))
    Z1, Zx, Zy = c(Fz, "1"), c(Fz, "x"), c(Fz, "y")
    ZZ = c(Fzz, "1")
    Q1, Qx, Qy, Qxx, Qxy, Qyy = (c2(Fm, k) for k in ("1", "x", "y", "xx", "xy", "yy"))
    A = np.stack([np.stack([S1, Sx, Sy], -1), np.stack([Sx, Sxx, Sxy], -1), np.stack([Sy, Sxy, Syy], -1)], -2)
    B = np.stack([np.stack([Q1, Qx, Qy], -1), np.stack([Qx, Qxx, Qxy], -1), np.stack([Qy, Qxy, Qyy], -1)], -2)
    rhs = np.stack([Z1, Zx, Zy], -1)
    reg = 1e-9 * np.maximum(S1, 1e-300)[..., None, None] * np.eye(3)
    Ainv = np.linalg.inv(A + reg)
    beta = np.einsum("...ij,...j->...i", Ainv, rhs)
    # residual sum of squares: ZZ - 2 beta.rhs + beta A beta
    rss = ZZ - 2 * np.einsum("...i,...i->...", beta, rhs) + np.einsum("...i,...ij,...j->...", beta, A, beta)
    neff = np.where(Q1 > 0, S1 * S1 / np.maximum(Q1, 1e-300), 0.0)
    dof = np.maximum(neff - 3.0, 1e-9)
    s2 = np.maximum(rss, 0.0) / np.maximum(S1, 1e-300) * neff / dof
    # sandwich: var(beta) = s2 A^-1 B A^-1
    V = np.einsum("...ij,...jk,...kl->...il", Ainv, B, Ainv)
    var_a = s2 * V[..., 0, 0]
    # the spread of the samples' places along their narrowest direction (px^2): small when they lie on a line
    mx, my = Sx / np.maximum(S1, 1e-300), Sy / np.maximum(S1, 1e-300)
    cxx = Sxx / np.maximum(S1, 1e-300) - mx * mx
    cyy = Syy / np.maximum(S1, 1e-300) - my * my
    cxy = Sxy / np.maximum(S1, 1e-300) - mx * my
    spread = 0.5 * (cxx + cyy) - np.sqrt(np.maximum(0.25 * (cxx - cyy) ** 2 + cxy * cxy, 0.0))
    return beta[..., 0], s2, var_a, neff, spread


def _guided_fit(z, m, img, p, s, guide_sigma, rad):
    """Plane fit at pixel p over measured pixels within rad, weighted by distance and by likeness in img."""
    H, W = z.shape
    r0, c0 = p
    rs, re_ = max(r0 - rad, 0), min(r0 + rad + 1, H)
    cs, ce = max(c0 - rad, 0), min(c0 + rad + 1, W)
    mm = m[rs:re_, cs:ce]
    if mm.sum() < 4:
        return None
    yy, xx = np.nonzero(mm)
    dy, dx = yy + rs - r0, xx + cs - c0
    zz = z[rs:re_, cs:ce][mm]
    gi = img[rs:re_, cs:ce][mm]
    diff = gi - img[r0, c0]
    if diff.ndim > 1:
        diff = np.linalg.norm(diff, axis=-1)
    w = np.exp(-(dx * dx + dy * dy) / (2 * s * s)) * np.exp(-(diff * diff) / (2 * guide_sigma ** 2))
    if w.sum() <= 0:
        return None
    X = np.column_stack([np.ones_like(dx), dx, dy]).astype(np.float64)
    A = X.T @ (X * w[:, None])
    try:
        Ainv = np.linalg.inv(A + 1e-9 * w.sum() * np.eye(3))
    except np.linalg.LinAlgError:
        return None
    beta = Ainv @ (X.T @ (w * zz))
    res = zz - X @ beta
    neff = w.sum() ** 2 / np.sum(w * w)
    if neff < 4:
        return None
    C = np.cov(np.vstack([dx, dy]).astype(np.float64), aweights=w)
    if np.linalg.eigvalsh(C)[0] < max(0.25, (0.25 * s) ** 2):
        return None
    s2 = np.sum(w * res * res) / w.sum() * neff / max(neff - 3.0, 1e-9)
    B = X.T @ (X * (w * w)[:, None])
    var_a = s2 * (Ainv @ B @ Ainv)[0, 0]
    return beta[0], s2, var_a, neff


def depth_complete(depth, image=None, *, noise_mm, invalid=None, max_hole_px=16.0, step_mm=None, min_samples=8.0,
                   guide_sigma=None, max_scale_px=None):
    """Fill the holes of *depth* (mm) with an uncertainty per pixel -> dict (see the module).

    ``depth``: (H, W) in mm; NaN, inf and, if given, the value ``invalid`` (e.g. 0) are holes. ``image``: an
    optional (H, W) or (H, W, C) image aligned with the depth, used only at steps. ``noise_mm``: the sensor's
    noise (standard deviation, mm), the uncertainty of a measured pixel and the least scatter a fit may claim.
    ``max_hole_px``: a pixel farther than this from any measured pixel is unknown. ``step_mm``: a jump in depth
    that counts as a step (default 10 times ``noise_mm``). ``min_samples``: the effective number of measured
    pixels a fit needs. ``guide_sigma``: the scale of the likeness weight in image units (default a quarter of
    the image's 5..95 % range). ``max_scale_px``: the largest Gaussian scale (default
    ``max_hole_px``).

    Returns ``depth_mm`` (measured kept bit for bit, filled values, NaN where unknown), ``uncertainty_mm``,
    ``flag`` (0 measured, 1 filled, 2 unknown), ``reason`` (0 none, 1 large hole, 2 step, 3 too few around),
    ``scale_px`` (the Gaussian scale used), ``counts``, ``notes`` and ``checked``.
    """
    op = "depth_complete"
    z = np.asarray(depth, dtype=np.float64)
    if z.ndim != 2 or z.shape[0] < 4 or z.shape[1] < 4:
        raise ValueError("%s: depth must be (H, W) with H, W >= 4 (got shape %s)" % (op, z.shape))
    H, W = z.shape
    try:
        nz = float(noise_mm)
    except (TypeError, ValueError):
        raise ValueError("%s: noise_mm must be a number (got %r)" % (op, noise_mm)) from None
    if not math.isfinite(nz) or nz <= 0:
        raise ValueError("%s: noise_mm must be above 0: the uncertainty rests on it (got %r)" % (op, noise_mm))
    m = np.isfinite(z)
    if invalid is not None:
        m &= z != float(invalid)
    if m.sum() < 3:
        raise ValueError("%s: fewer than 3 measured pixels" % op)
    hole = float(max_hole_px)
    if not math.isfinite(hole) or hole < 1:
        raise ValueError("%s: max_hole_px must be 1 or more (got %r)" % (op, max_hole_px))
    step = 10.0 * nz if step_mm is None else float(step_mm)
    if not math.isfinite(step) or step <= nz:
        raise ValueError("%s: step_mm must be above noise_mm (got %r)" % (op, step_mm))
    nmin = float(min_samples)
    if not 4 <= nmin <= 1000:
        raise ValueError("%s: min_samples must be from 4 to 1000 (got %r)" % (op, min_samples))
    smax = hole if max_scale_px is None else float(max_scale_px)
    img = None
    if image is not None:
        img = np.asarray(image, dtype=np.float64)
        if img.shape[:2] != (H, W) or img.ndim not in (2, 3) or not np.all(np.isfinite(img)):
            raise ValueError("%s: image must be finite and of the depth's shape (got %s)" % (op, img.shape))
        if guide_sigma is None:
            lo, hi = np.percentile(img, [5, 95])
            guide_sigma = max((hi - lo) / 4.0, 1e-12)
        else:
            guide_sigma = float(guide_sigma)
            if not guide_sigma > 0:
                raise ValueError("%s: guide_sigma must be above 0" % op)
    from scipy import ndimage                                                # noqa: PLC0415
    dist = ndimage.distance_transform_edt(~m)
    out = np.where(m, z, np.nan)
    unc = np.where(m, nz, np.nan)
    flag = np.where(m, MEASURED, UNKNOWN).astype(np.uint8)
    reason = np.zeros((H, W), np.uint8)
    scale = np.full((H, W), np.nan)
    todo = ~m
    reason[todo & (dist > hole)] = R_LARGE_HOLE
    todo &= dist <= hole
    s = 1.0
    z0 = float(np.median(z[m]))                       # fitted about this: the sums in the FFTs stay small
    zf = np.where(m, z - z0, 0.0)
    while todo.any() and s <= smax + 1e-9:
        val, s2, var_a, neff, spread = _plane_fit(zf, m, s)
        val = val + z0
        # enough samples, and not all on one line (a plane needs two directions)
        ok = todo & (neff >= nmin) & np.isfinite(val) & (spread >= max(0.25, (0.25 * s) ** 2))
        if ok.any():
            # against the true surface: the plane's own error at the pixel, plus what the scatter shows beyond the
            # noise (the surface is not a plane there)
            bias2 = np.maximum(s2 - nz * nz, 0.0)
            stepy = ok & (np.sqrt(s2) > step / 4.0)
            plain = ok & ~stepy
            out[plain] = val[plain]
            unc[plain] = np.sqrt(bias2[plain] + np.maximum(var_a[plain], 0.0))
            flag[plain] = FILLED
            scale[plain] = s
            for p in zip(*np.nonzero(stepy)):
                g = _guided_fit(zf, m, img, p, s, guide_sigma, int(math.ceil(3 * s))) if img is not None else None
                if g is not None and math.sqrt(g[1]) <= step / 4.0:
                    out[p] = g[0] + z0
                    unc[p] = math.sqrt(max(g[1] - nz * nz, 0.0) + max(g[2], 0.0))
                    flag[p] = FILLED
                    scale[p] = s
                else:
                    reason[p] = R_STEP
            todo &= ~ok
        s *= 2.0
    reason[todo] = R_FEW
    notes = []
    counts = {"measured": int(m.sum()), "filled": int((flag == FILLED).sum()),
              "unknown_large_hole": int((reason == R_LARGE_HOLE).sum()), "unknown_step": int((reason == R_STEP).sum()),
              "unknown_few": int((reason == R_FEW).sum())}
    if counts["unknown_step"]:
        notes.append("%d pixels next to a step in depth are unknown: %s" % (
            counts["unknown_step"], "nothing tells which side they are on (give an image)" if img is None else
            "the image does not separate the two surfaces there"))
    if counts["unknown_large_hole"]:
        notes.append("%d pixels are farther than %g px from any measured pixel and are unknown"
                     % (counts["unknown_large_hole"], hole))
    notes.append("the uncertainty is that of a plane fitted around each pixel; on curved surfaces and with noise "
                 "that is not Gaussian it holds less well (see the notes' tables)")
    return {"depth_mm": out, "uncertainty_mm": unc, "flag": flag, "reason": reason, "scale_px": scale,
            "counts": counts, "notes": notes,
            "checked": ["weighted plane fits at scales 1..%g px, at least %g effective samples, step above %g mm "
                        "re-fitted %s" % (smax, nmin, step / 4.0, "with the image" if img is not None else
                                          "(no image: unknown)")]}
