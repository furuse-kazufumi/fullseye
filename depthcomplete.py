"""Depth completion with an uncertainty per pixel. Judge sizes and grasps on ``flag == 0`` (measured pixels) only.

Filled values are estimates, not readings: they are for a closed picture, for normals, for planning where to look
again. Cut the depth down to the readings before a part is measured or a grasp is chosen, and use the filled and the
unknown pixels as "there may be something here"::

    r = depth_complete(depth, image, noise_mm=0.5)
    read = np.where(r["flag"] == 0, r["depth_mm"], np.nan)      # NaN = not measured
    points = camera.depth_to_points(read, K)                    # drops the NaN pixels
    grasps = grasp.sample_antipodal_grasps(points, width_max=60.0)
    unseen = r["flag"] != 0                                     # a finger must not be sent there on trust
    risky = r["assumes_continuous"] | (r["flag"] == 2)          # look again from another side

``assumes_continuous`` marks the filled pixels that lie in a gap of the measurement, wider than the usual spacing of the
readings. A part hidden in there was not seen, with or without an image; the uncertainty there is that of "the surface
around goes on". Everywhere else it is that of the value.

It fills sparse or holed depth, never changes what was measured, and says "unknown" where it cannot be filled.

``depth_complete(depth, image=None, *, noise_mm, max_hole_px, step_mm, ...)`` returns the depth with every pixel
``flag``-ged: 0 measured (kept as given, uncertainty = ``noise_mm``), 1 filled (value and uncertainty), 2 unknown
(NaN), with the reason per pixel (``reason``: 0 none, 1 hole larger than ``max_hole_px``, 2 a step in depth runs
through the neighbourhood and nothing tells which side the pixel is on, 3 too few measured pixels around, 4 the image
shows something there that no measured pixel around belongs to).

How a pixel is filled: a plane by weighted least squares over the measured pixels around it, with Gaussian weights of
the smallest scale (1, 2, 4, ... px) that holds ``min_samples`` effective pixels not all on one line. Its uncertainty is
the standard deviation of the value against the true surface: the noise carried through the fit (the larger of
``noise_mm`` and what the samples show), plus what a bent surface adds to a plane (the bending is read from the samples
around, and where they cannot tell, the usual bending of this depth image stands in), plus what is left beyond that.

Steps: where the samples lie on two surfaces, or the image shows two, the pixel is filled only from samples like it in
``image``; if that does not settle it, or there is no image, it is unknown. Measured pixels that stand alone in depth
(stray or mixed pixels at an edge) are kept as measured, marked in ``stray`` and not used for filling.

In a gap, a pixel whose colour is not where the colour around the gap leads is unknown (reason 4).

Measured on synthetic scenes (140 combinations of shape, holes and noise): outside the gaps 0.1 % of the filled pixels
are off by more than 3 uncertainties, with or without an image. In gaps with something hidden inside and no image it is
24 to 51 %. With an image, 0.1 % in gaps; worst single combination 1.8 % (waves in the shadow of an edge under growing
noise). A hidden rod that differs from its ground in the image by only 6 times the grain is still filled over.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

MEASURED, FILLED, UNKNOWN = 0, 1, 2
R_NONE, R_LARGE_HOLE, R_STEP, R_FEW, R_UNLIKE = 0, 1, 2, 3, 4


def _moments(f, s, order, pix):
    """Sums of ``f * w * dx^i * dy^j`` (i + j <= order) at the pixels *pix*, w the Gaussian of scale s and the offsets
    in units of s. Separable and exact at zero (no FFT), over the box that holds *pix* only."""
    r = int(math.ceil(3 * s))
    t = np.arange(-r, r + 1, dtype=np.float64) / s
    g = np.exp(-0.5 * t * t)
    y0, y1 = max(int(pix[0].min()) - r, 0), min(int(pix[0].max()) + r + 1, f.shape[0])
    x0, x1 = max(int(pix[1].min()) - r, 0), min(int(pix[1].max()) + r + 1, f.shape[1])
    box, at = f[y0:y1, x0:x1], (pix[0] - y0, pix[1] - x0)
    out = {}
    for i in range(order + 1):
        row = ndimage.correlate1d(box, g * t ** i, axis=1, mode="constant")
        for j in range(order + 1 - i):
            out[i, j] = ndimage.correlate1d(row, g * t ** j, axis=0, mode="constant")[at]
    return out


_POW = ((0, 0), (1, 0), (0, 1), (2, 0), (1, 1), (0, 2))                      # 1, x, y, x^2, xy, y^2


def _matrix(M, n):
    return np.stack([np.stack([M[a[0] + b[0], a[1] + b[1]] for b in _POW[:n]], -1) for a in _POW[:n]], -2)


def _narrow(M, s):
    """The spread (px^2) of the samples' places along their narrowest direction: small when they lie on a line."""
    S = np.maximum(M[0, 0], 1e-300)
    mx, my = M[1, 0] / S, M[0, 1] / S
    cxx, cyy, cxy = M[2, 0] / S - mx * mx, M[0, 2] / S - my * my, M[1, 1] / S - mx * my
    return s * s * (0.5 * (cxx + cyy) - np.sqrt(0.25 * (cxx - cyy) ** 2 + cxy * cxy))


def _rss(ZZ, A, rhs, beta):
    return np.maximum(ZZ - 2 * np.einsum("...i,...i->...", beta, rhs)
                      + np.einsum("...i,...ij,...j->...", beta, A, beta), 0.0)


def _fit(M, Q, Z, ZZ, neff, nz, bend, seen):
    """The plane at each pixel and what it is worth. -> (value, scatter variance about the plane, variance of the
    value against the true surface, size of the bending found, its own error).

    The plane is linear in the samples, so what a bent surface adds to it is known exactly: ``c`` times the three
    second-order coefficients. They come from a second-order fit over the same samples, held by the prior ``bend``
    (their usual size in this depth image): few samples then cannot claim a flat surface, they only claim the prior."""
    A = _matrix(M, 3)
    rhs = np.stack([Z[p] for p in _POW[:3]], -1)
    ridge = 1e-9 * M[0, 0][:, None, None]
    Ai = np.linalg.inv(A + ridge * np.eye(3))
    beta = np.einsum("nij,nj->ni", Ai, rhs)
    S = M[0, 0]
    s2 = _rss(ZZ, A, rhs, beta) / S * neff / np.maximum(neff - 3.0, 1.0)
    c = np.einsum("ni,nik->nk", Ai[:, 0], _matrix(M, 6)[:, :3, 3:])
    A6 = _matrix(M, 6)
    rhs6 = np.stack([Z[p] for p in _POW], -1)
    # the noise at this place: what the second-order fit leaves, held by the noise given, never below it
    b0 = np.linalg.solve(A6 + (1e-6 * S)[:, None, None] * np.eye(6), rhs6[..., None])[..., 0]
    dof = np.maximum(neff - 6.0, 0.0)
    q2 = _rss(ZZ, A6, rhs6, b0) / S * neff / np.maximum(dof, 1.0)
    var = np.maximum((q2 * dof + 4.0 * nz * nz) / (dof + 4.0), nz * nz)
    prior = np.zeros((6, 6))
    prior[3:, 3:] = np.eye(3) / max(bend, 1e-12) ** 2
    k = (S / Q[0, 0] / var)[:, None, None]                                  # weights -> information
    C = np.linalg.inv(A6 * k + prior + 1e-9 * k * S[:, None, None] * np.eye(6))
    b = np.einsum("nij,nj->ni", C, rhs6 * k[..., 0])
    off = np.einsum("nk,nk->n", c, b[:, 3:])
    # a bend is not the same all along a hole: 0.4 of the usual one stays open however many samples there are
    off2 = off * off + (0.4 * bend) ** 2 * np.einsum("nk,nk->n", c, c) + np.einsum("ni,nij,nj->n", c, C[:, 3:, 3:], c)
    var_a = var * np.einsum("ni,nij,nj->n", Ai[:, 0], _matrix(Q, 3), Ai[:, 0])
    # what even the second-order surface leaves, beyond what chance gives with so few samples: finer waves
    rest = 2.0 * np.maximum(q2 - seen * seen * (1.0 + 2.0 * np.sqrt(2.0 / np.maximum(dof, 1.0))), 0.0)
    size = np.sqrt((b0[:, 3:] ** 2).sum(1))               # of the whole: a cylinder bends one way only
    free = np.linalg.inv(A6 * k + 1e-6 * k * S[:, None, None] * np.eye(6))
    err = np.sqrt(np.maximum(free[:, 3, 3] + free[:, 4, 4] + free[:, 5, 5], 0.0))
    return beta[:, 0], s2, var_a + off2 + rest, size, err, q2


def _weights(mf, s, pix):
    M = _moments(mf, s, 4, pix)
    Q = _moments(mf, s / math.sqrt(2.0), 2, pix)       # the squared weights: a Gaussian of scale s / sqrt 2
    Q = {p: v * 0.5 ** (0.5 * (p[0] + p[1])) for p, v in Q.items()}
    return M, Q, np.where(Q[0, 0] > 0, M[0, 0] ** 2 / np.maximum(Q[0, 0], 1e-300), 0.0)


def _scatter(zf, z2, mf, s, pix):
    """The scatter (mm) of the samples about the plane at each pixel."""
    M = _moments(mf, s, 2, pix)
    Z = _moments(zf, s, 1, pix)
    A, S = _matrix(M, 3), M[0, 0]
    rhs = np.stack([Z[p] for p in _POW[:3]], -1)
    beta = np.linalg.solve(A + 1e-9 * S[:, None, None] * np.eye(3), rhs[..., None])[..., 0]
    return np.sqrt(_rss(_moments(z2, s, 0, pix)[0, 0], A, rhs, beta) / S)


def _bending(zf, z2, mf, s, spots, nz, step):
    """-> (bend, seen). ``seen``: the noise (mm) the samples themselves show at this scale, None if it cannot be told.
    ``bend``: the usual size of the second-order coefficients (mm per px^2) at the measured places *spots* away from steps,
    less what the noise alone puts into them. 0 when this scale holds too few samples to tell."""
    if len(spots[0]) < 20:
        return 0.0, None
    M, Q, neff = _weights(mf, s, spots)
    ok = (neff >= 10) & (_narrow(M, s) >= max(0.25, (0.25 * s) ** 2))
    if ok.sum() < 20:
        return 0.0, None
    spots = spots[0][ok], spots[1][ok]
    cut = lambda D: {p: v[ok] for p, v in D.items()}                         # noqa: E731
    _, s2, _, size, err, q2 = _fit(cut(M), cut(Q), _moments(zf, s, 2, spots), _moments(z2, s, 0, spots)[0, 0], neff[ok],
                               nz, step, nz)
    few = (1.0 - 2.0 / (9.0 * np.maximum(neff[ok] - 6.0, 1.0))) ** 3         # the median of chi^2/n is below 1
    seen = math.sqrt(float(np.median(q2 / few)))       # over all places: the calm ones alone would show too little
    calm = np.sqrt(s2) <= max(step / 4.0, 2.0 * seen)
    if calm.sum() < 20:
        return 0.0, seen
    size, err = size[calm], np.maximum(err[calm] * min(1.0, seen / nz), 1e-9 * nz)
    g = 1.0 / err ** 4                                                       # weighted by how well each holds
    own = np.sum(g * (np.minimum(size, np.percentile(size, 98)) ** 2 - err ** 2)) / g.sum()
    return math.sqrt(max(own, 0.0)) / (s * s), seen


def _lone_points(z, m, near, nz, step):
    """Measured pixels far from all their neighbours: more than 5 robust deviations from the median of the 12
    nearest, with none of those 12 at their own depth. A thin part has company at its depth; a stray point has not."""
    lone = np.zeros(m.shape, bool)
    py, px = np.nonzero(m)
    if len(py) < 13:
        return lone
    tree = cKDTree(np.column_stack([py, px]))
    v = z[py, px]
    who = np.nonzero(near[py, px])[0]
    for a in range(0, len(who), 100000):
        w = who[a:a + 100000]
        i = tree.query(np.column_stack([py[w], px[w]]), k=13)[1][:, 1:]
        nb = v[i]
        med = np.median(nb, 1)
        mad = 1.4826 * np.median(np.abs(nb - med[:, None]), 1)
        gap = np.maximum(5.0 * np.maximum(mad, nz), 6.0 * nz)
        bad = (np.abs(v[w] - med) > gap) & ((np.abs(nb - v[w][:, None]) < gap[:, None]).sum(1) < 2)
        # a mixed pixel at a step: two surfaces around it, itself between them and with no company
        X = np.stack([np.ones(i.shape), px[i] - px[w][:, None], py[i] - py[w][:, None]], -1)
        A = np.einsum("nki,nkj->nij", X, X) + 1e-6 * np.eye(3)
        fit = np.linalg.solve(A, np.einsum("nki,nk->ni", X, nb - med[:, None])[..., None])[..., 0]
        rough = np.sqrt((((nb - med[:, None]) - np.einsum("nki,ni->nk", X, fit)) ** 2).sum(1) / 9.0) > step / 4.0
        bad |= rough & ((np.abs(nb - v[w][:, None]) < 4.0 * nz).sum(1) < 3)
        lone[py[w][bad], px[w][bad]] = True
    return lone


def _guided(z, img, tree, py, px, pix, sg, nz, bend, step, soft, grain, gap):
    """The plane again over the 48 nearest samples, weighted by likeness in the image as well: at a step.
    -> (value, variance, good)."""
    n = len(pix[0])
    val, var, good = np.zeros(n), np.zeros(n), np.zeros(n, bool)
    k = min(48, len(py))
    for a in range(0, n, 20000):
        r, c = pix[0][a:a + 20000], pix[1][a:a + 20000]
        d, i = tree.query(np.column_stack([r, c]), k=k)
        s = np.maximum(d[:, -1:] / 2.0, 1.0)
        dx, dy = (px[i] - c[:, None]) / s, (py[i] - r[:, None]) / s
        diff = np.sqrt(((img[py[i], px[i]] - img[r, c][:, None]) ** 2).sum(-1))
        w = np.exp(-0.5 * (dx * dx + dy * dy)) * np.exp(-0.5 * (diff / sg) ** 2)
        w = np.where(diff < 3.0 * sg, w, 0.0)
        X = np.stack([np.ones_like(dx), dx, dy], -1)
        # once with all, then without the samples far from it (mixed pixels along the edge)
        zz = z[py[i], px[i]]
        o = np.argsort(np.where(w > 0, zz, np.inf), axis=1)
        cw = np.cumsum(np.take_along_axis(w, o, 1), 1)
        mid = np.take_along_axis(zz, np.take_along_axis(o, (cw >= 0.5 * cw[:, -1:]).argmax(1)[:, None], 1), 1)
        whole = np.maximum(w.sum(1), 1e-30)
        w = np.where(np.abs(zz - mid) <= step, w, 0.0)
        S = np.maximum(w.sum(1), 1e-30)
        neff = S * S / np.maximum((w * w).sum(1), 1e-60)
        Ai = np.linalg.inv(np.einsum("nki,nk,nkj->nij", X, w, X) + 1e-9 * S[:, None, None] * np.eye(3))
        lin = np.einsum("nj,nkj,nk->nk", Ai[:, 0], X, w)                    # the value is lin . samples
        beta = np.einsum("nij,nkj,nk,nk->ni", Ai, X, w, zz)
        res = zz - np.einsum("nki,ni->nk", X, beta)
        s2 = (w * res * res).sum(1) / S * neff / np.maximum(neff - 3.0, 1.0)
        u = np.maximum(s2, nz * nz)
        off = bend * s[:, 0] ** 2 * np.sqrt((lin * dx * dx).sum(1) ** 2 + (lin * dy * dy).sum(1) ** 2
                                            + (lin * dx * dy).sum(1) ** 2)
        M = {p: (w * dx ** p[0] * dy ** p[1]).sum(1) for p in _POW}
        val[a:a + 20000] = beta[:, 0]
        var[a:a + 20000] = u * (lin * lin).sum(1) + off * off + np.maximum(s2 - nz * nz, 0.0)
        # alike in the image but at two depths: the image does not separate them, and the larger group is not the answer
        # in a gap the colour must be that of the samples used, not only nearer to theirs than to others
        same = np.abs(np.einsum("nk,nkc->nc", w, soft[py[i], px[i]]) / S[:, None] - soft[r, c]).max(-1) <= np.maximum(
            6.0 * grain.max(), 0.5 * sg)
        good[a:a + 20000] = ((same | ~gap[r, c]) & (S >= 0.9 * whole) & (neff >= 6) & (np.sqrt(s2) <= step / 4.0) & (_narrow(M, s[:, 0]) >= 0.5)
                             & ((lin * lin).sum(1) < 4.0))
    return val, var, good


def _grain(g):
    return 1.4826 * float(np.median(np.abs(g - ndimage.uniform_filter(g, 9))))


def _edges(img, reach):
    """Pixels within *reach* of an edge in the image: on which side they are is not sure when the image and the depth
    are not aligned better than that."""
    out = np.zeros(img.shape[:2], bool)
    if reach > 0:
        for ch in range(img.shape[2]):
            g = img[:, :, ch]
            out |= (ndimage.maximum_filter(g, 2 * reach + 1) - ndimage.minimum_filter(g, 2 * reach + 1)
                    > 10.0 * _grain(g) + 1e-9)
    return out


def _unlike(img, mf, s, pix, S):
    """Pixels the image sets apart from the samples they would be filled from: the pixel is unlike them, or they
    are unlike each other, by well more than the image's fine grain. Such a pixel is filled only from samples like it:
    two flat surfaces on the two sides of a hole pass for one steep plane, and only the image tells."""
    far = np.zeros(len(pix[0]), bool)
    for ch in range(img.shape[2]):
        g = img[:, :, ch] - np.median(img[:, :, ch])
        grain = _grain(g)
        mean = _moments(g * mf, s, 0, pix)[0, 0] / S
        sq = _moments(g * g * mf, s, 0, pix)[0, 0] / S
        far |= np.maximum(np.abs(g[pix] - mean), np.sqrt(np.maximum(sq - mean * mean, 0.0))) > (
            6.0 * grain + 1e-9 * (1.0 + np.abs(mean)))
    return far


def _gaps(m, dist):
    """Pixels in a gap: inside an empty disc clearly wider than the usual spacing of the readings (at least 2 px; 2.5
    times the mean distance to a reading that their density gives). A part could hide in there unseen."""
    if not m.any():
        return np.ones(m.shape, bool), 0.0
    dense = float(np.median(ndimage.uniform_filter(m.astype(np.float64), 15, mode="reflect")[m]))
    reach = max(2.0, 1.25 / math.sqrt(max(dense, 1e-6)))
    core = dist >= reach
    return (ndimage.distance_transform_edt(~core) < reach) & ~m if core.any() else core, reach


def _off_colour(soft, mf, s, pix, grain):
    """Pixels in a gap whose colour (averaged over 3 x 3) is not where the colour around the gap leads: a plane fitted
    to the image over the measured pixels, with their own spread about it (a pattern) allowed for."""
    far = np.zeros(len(pix[0]), bool)
    M = _moments(mf, s, 2, pix)
    A, S = _matrix(M, 3), M[0, 0]
    for ch in range(soft.shape[2]):
        g = soft[:, :, ch] - np.median(soft[:, :, ch])
        Z = _moments(g * mf, s, 1, pix)
        rhs = np.stack([Z[p] for p in _POW[:3]], -1)
        beta = np.linalg.solve(A + 1e-9 * S[:, None, None] * np.eye(3), rhs[..., None])[..., 0]
        own = _rss(_moments(g * g * mf, s, 0, pix)[0, 0], A, rhs, beta) / S
        far |= np.abs(g[pix] - beta[:, 0]) > 4.0 * np.sqrt(own + (grain[ch] / 3.0) ** 2) + 1e-9
    return far


def depth_complete(depth, image=None, *, noise_mm, invalid=None, max_hole_px=16.0, step_mm=None, min_samples=8.0,
                   guide_sigma=None, max_scale_px=None, align_px=1):
    """Fill holes in a depth image (mm) with an uncertainty per pixel; judge sizes and grasps on flag == 0 (measured) only.

    ``depth``: (H, W) in mm; NaN, inf and, if given, the value ``invalid`` (e.g. 0) are holes. ``image``: an
    optional (H, W) or (H, W, C) image aligned with the depth to within ``align_px`` pixels (whole number; near an
    image edge, closer than that, a pixel at a step is unknown), used where it or the depth shows two surfaces. ``noise_mm``: the sensor's
    noise (standard deviation, mm), the uncertainty of a measured pixel and the least scatter a fit may claim.
    ``max_hole_px``: a pixel farther than this from any measured pixel is unknown. ``step_mm``: a jump in depth
    that counts as a step (default 10 times ``noise_mm``). ``min_samples``: the effective number of measured
    pixels a fit needs. ``guide_sigma``: the scale of the likeness weight in image units (default a quarter of
    the image's 5..95 % range). ``max_scale_px``: the largest Gaussian scale (default
    ``max_hole_px``).

    Returns ``depth_mm`` (measured kept bit for bit, filled values, NaN where unknown), ``uncertainty_mm``,
    ``flag`` (0 measured, 1 filled, 2 unknown), ``reason`` (0 none, 1 large hole, 2 step, 3 too few around,
    4 unlike its surroundings in the image), ``assumes_continuous`` (filled pixels in a gap:
    right only if the surface goes on), ``stray`` (measured pixels left out of the fits), ``noise_seen_mm``,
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
        img = img.reshape(H, W, -1)
        if guide_sigma is None:
            lo, hi = np.percentile(img, [5, 95])
            guide_sigma = max((hi - lo) / 4.0, 1e-12)
        else:
            guide_sigma = float(guide_sigma)
            if not guide_sigma > 0:
                raise ValueError("%s: guide_sigma must be above 0" % op)
    dist = ndimage.distance_transform_edt(~m)
    out = np.where(m, z, np.nan)
    unc = np.where(m, nz, np.nan)
    flag = np.where(m, MEASURED, UNKNOWN).astype(np.uint8)
    reason = np.zeros((H, W), np.uint8)
    scale = np.full((H, W), np.nan)
    todo = ~m
    reason[todo & (dist > hole)] = R_LARGE_HOLE
    todo &= dist <= hole
    near = ndimage.binary_dilation(todo, iterations=int(min(3 * smax, 24))) if todo.any() else todo
    lone = _lone_points(z, m, near, nz, step)              # left out of the fits; they stay in the answer as measured
    use = m & ~lone
    if isinstance(align_px, bool) or int(align_px) != align_px or not 0 <= align_px <= 16:
        raise ValueError("%s: align_px must be a whole number from 0 to 16 (got %r)" % (op, align_px))
    edge = _edges(img, int(align_px)) if img is not None else None
    if img is not None:
        soft = ndimage.uniform_filter(img, (3, 3, 1))
        grain = np.array([_grain(img[:, :, ch]) for ch in range(img.shape[2])])
    gap, reach = _gaps(m, dist)
    z0 = float(np.median(z[m])) if m.any() else 0.0                        # fitted about this: the sums stay small
    zf = np.where(use, z - z0, 0.0)
    mf, z2 = use.astype(np.float64), zf * zf
    py, px = np.nonzero(use)
    tree = None
    bend, seen = 0.0, None
    spots = np.nonzero(use & near)                     # where the surface's bending is read: samples by the holes
    pick = np.random.default_rng(0).permutation(len(spots[0]))[:10000]
    spots = spots[0][pick], spots[1][pick]
    s = 1.0
    while todo.any() and s <= smax * (1 + 1e-9):
        pix = np.nonzero(todo)
        M, Q, neff = _weights(mf, s, pix)
        # enough samples, and not all on one line (a plane needs two directions)
        ok = (neff >= nmin) & (M[0, 0] > 1e-3) & (_narrow(M, s) >= max(0.25, (0.25 * s) ** 2))
        if ok.any():
            pix = pix[0][ok], pix[1][ok]
            M, Q, neff = {p: v[ok] for p, v in M.items()}, {p: v[ok] for p, v in Q.items()}, neff[ok]
            Z = _moments(zf, s, 2, pix)
            ZZ = _moments(z2, s, 0, pix)[0, 0]
            n = len(neff)
            val, s2, var = (np.empty(n) for _ in range(3))
            more, here = _bending(zf, z2, mf, s, spots, nz, step)
            bend = max(bend, more)
            if seen is None and here is not None:      # the finest scale that can tell: the least bending in it
                seen = here
                if step_mm is None and seen < nz:
                    step = 10.0 * max(seen, 0.1 * nz)
            low = nz if seen is None else min(max(seen, 0.1 * nz), nz)
            for a in range(0, n, 50000):
                i = slice(a, a + 50000)
                cut = lambda D: {p: v[i] for p, v in D.items()}              # noqa: E731
                val[i], s2[i], var[i] = _fit(cut(M), cut(Q), cut(Z), ZZ[i], neff[i], nz,
                                              max(1.5 * bend * s * s, 0.05 * nz), low)[:3]
            steep = np.sqrt(s2) > step / 4.0
            # inside a hole the two sides alone can pass for one steep plane: a window twice as wide must agree
            j = np.nonzero(~steep & (dist[pix] > 1.5 * s))[0]
            if len(j):
                steep[j] = _scatter(zf, z2, mf, 2.0 * s, (pix[0][j], pix[1][j])) > step / 4.0
            bad = np.zeros(n, bool)
            if img is not None:                        # a surface that no sample shows, but the image does
                bad = _unlike(img, mf, s, pix, M[0, 0])
                j = np.nonzero(gap[pix] & ~bad)[0]
                if len(j):
                    bad[j] = _off_colour(soft, mf, s, (pix[0][j], pix[1][j]), grain)
            fill = ~steep & ~bad
            if not fill.all() and img is not None:
                if tree is None:
                    tree = cKDTree(np.column_stack([py, px]))
                j = np.nonzero(~fill)[0]
                gv, gs, good = _guided(zf, img, tree, py, px, (pix[0][j], pix[1][j]), guide_sigma, nz, bend, step, soft, grain, gap)
                good &= ~edge[pix[0][j], pix[1][j]]
                j, gv, gs = j[good], gv[good], gs[good]
                val[j], var[j], fill[j] = gv, gs, True
            r, c = pix
            out[r[fill], c[fill]] = val[fill] + z0
            unc[r[fill], c[fill]] = np.sqrt(var[fill])
            flag[r[fill], c[fill]] = FILLED
            scale[r[fill], c[fill]] = s
            reason[r[~fill], c[~fill]] = np.where(steep[~fill], R_STEP, R_UNLIKE)
            todo[pix] = False
        s *= 2.0
    reason[todo] = R_FEW
    notes = []
    if invalid is None and np.count_nonzero(z == 0.0) > 0.001 * z.size:
        notes.append("%d pixels are exactly 0 and count as measured; if 0 means no reading, pass invalid=0"
                     % np.count_nonzero(z == 0.0))
    if seen is not None and not nz / 1.7 <= seen <= nz * 1.7:
        notes.append("noise_mm is %g but the measured pixels scatter by about %.3g mm: %s" % (
            nz, seen, "the larger one is kept in the uncertainty, the smaller one is used to look for bends and steps"
            if seen < nz else "give a larger noise_mm (or the surface is finer than the samples show); the scatter found "
            "around each pixel is in its uncertainty"))
    counts = {"measured": int(m.sum()), "filled": int((flag == FILLED).sum()),
              "unknown_large_hole": int((reason == R_LARGE_HOLE).sum()), "unknown_step": int((reason == R_STEP).sum()),
              "unknown_few": int((reason == R_FEW).sum())}
    if counts["unknown_step"]:
        notes.append("%d pixels next to a step in depth are unknown: %s" % (
            counts["unknown_step"], "nothing tells which side they are on (give an image)" if img is None else
            "the image does not separate the two surfaces there"))
    n = int((reason == R_UNLIKE).sum())
    counts["unknown_unlike"] = n
    if n:
        notes.append("%d pixels look unlike the measured pixels around them in the image and are unknown" % n)
    if counts["unknown_large_hole"]:
        notes.append("%d pixels are farther than %g px from any measured pixel and are unknown"
                     % (counts["unknown_large_hole"], hole))
    assumed = gap & (flag == FILLED)
    counts["assumes_continuous"] = int(assumed.sum())
    if assumed.any():
        notes.append("%d filled pixels lie in gaps of the measurement (more than %.2g px without a reading), marked in "
                     "assumes_continuous: a part hidden in there was not seen, and their uncertainty holds only if the "
                     "surface around goes on through the gap%s" % (
                         counts["assumes_continuous"], reach, "" if img is None else
                         "; the image shows nothing there, which is no proof"))
    if lone.any():
        notes.append("%d measured pixels stand alone in depth (stray or mixed pixels): kept as measured, marked in "
                     "stray, not used for filling" % int(lone.sum()))
    return {"depth_mm": out, "uncertainty_mm": unc, "flag": flag, "reason": reason, "scale_px": scale,
            "assumes_continuous": assumed, "stray": lone, "noise_seen_mm": seen, "counts": counts, "notes": notes,
            "checked": ["weighted plane fits at scales 1..%g px, at least %g effective samples, step above %g mm "
                        "re-fitted %s" % (smax, nmin, step / 4.0, "with the image" if img is not None else
                                          "(no image: unknown)")]}
