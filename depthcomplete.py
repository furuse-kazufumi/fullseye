"""Depth completion with an uncertainty per pixel. Judge sizes and grasps on ``flag == 0`` (measured pixels) only.

Filled values can be used to close gaps in a picture, estimate normals, and plan where to look again. For size or grasp
decisions, start with measured pixels and reject or review ``stray`` readings. Exclude filled and unknown pixels from
direct measurements. 寸法計測や把持の判断には実測画素を使い、``stray`` は除外または確認する。補間画素と不明画素は直接の計測から外す。
Treat filled and unknown pixels as "there may be something here"::

    r = depth_complete(depth, image, noise_mm=0.5)
    read = np.where((r["flag"] == 0) & ~r["stray"], r["depth_mm"], np.nan)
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
around, from how far each reading near by is missed when it is left out, and where they cannot tell, the usual bending
of this depth image stands in), plus what is left beyond that. Two parts of the noise do not average out and are kept
whole: the steps the readings come in (whole mm, or coarser far away), and what neighbours in a row or column share.
Both are read from the depth image and said in ``notes``.

Steps: where the samples lie on two surfaces, or the image shows two, the pixel is filled only from samples like it in
``image``, and only if every displacement of the image within ``align_px`` leads to the same surface; a printed edge on
one surface is no reason to refuse; if that does not settle it, or there is no image, it is unknown. Measured pixels that stand alone in depth
(stray or mixed pixels at an edge) are kept as measured, marked in ``stray`` and not used for filling.

In a gap, a pixel whose colour is not where the colour around the gap leads is unknown (reason 4).

Measured on synthetic scenes (140 combinations of shape, holes and noise): outside the gaps 0.1 % of the filled pixels
are off by more than 3 uncertainties, with or without an image. In gaps with something hidden inside and no image it is
24 to 48 %. With an image, 0.1 % in gaps, no combination above 1 %. A hidden rod that differs from its ground in the image by only 6 times the grain is still filled over.
"""
from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from lazy_scipy import ndimage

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

    def one(i):
        row = ndimage.correlate1d(box, g * t ** i, axis=1, mode="constant")
        return {(i, j): ndimage.correlate1d(row, g * t ** j, axis=0, mode="constant")[at] for j in range(order + 1 - i)}
    out = {}
    for part in _two(one, range(order + 1), box.size > 200000):
        out.update(part)
    return out


def _two(work, items, large):
    """The results of *work* on *items*, in order; two threads where it is worth it."""
    if not large:
        return [work(i) for i in items]
    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(work, items))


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


def _fit(M, Q, Z, ZZ, neff, nz, bend, seen, loc=0.0, along=0.0, s=1.0, whole=True):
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
    # where the readings around are missed by more than their noise when each is left out in turn, that counts instead
    off2 = np.maximum(off2, loc * np.einsum("nk,nk->n", c, c))
    # errors shared along a row or a column do not average down within it: S / (sqrt(pi) s) readings act as one
    var_a = var * np.einsum("ni,nij,nj->n", Ai[:, 0], _matrix(Q, 3), Ai[:, 0]) * (
        1.0 + along * np.maximum(S / (math.sqrt(math.pi) * s) - 1.0, 0.0))
    # what even the second-order surface leaves, beyond what chance gives with so few samples: finer waves
    rest = 2.0 * np.maximum(q2 - seen * seen * (1.0 + 2.0 * np.sqrt(2.0 / np.maximum(dof, 1.0))), 0.0)
    if not whole:
        return beta[:, 0], s2, var_a + off2 + rest
    size = np.sqrt((b0[:, 3:] ** 2).sum(1))               # of the whole: a cylinder bends one way only
    free = np.linalg.inv(A6 * k + 1e-6 * k * S[:, None, None] * np.eye(6))
    err = np.sqrt(np.maximum(free[:, 3, 3] + free[:, 4, 4] + free[:, 5, 5], 0.0) * 0.4)   # the second-order terms average better than the mean: 0.375, 0.25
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


def _bending(zf, z2, mf, s, spots, nz, step, seen=None):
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
    if seen is None:
        # what six terms take out of the weighted squares depends on where the samples lie: worked out, not taken as 6
        B = _moments(mf, s / math.sqrt(2.0), 4, spots)
        B = _matrix({p: v * 0.5 ** (0.5 * (p[0] + p[1])) for p, v in B.items()}, 6)
        A, n = _matrix(cut(M), 6), neff[ok]
        left = 1.0 - np.trace(np.linalg.solve(A + 1e-6 * M[0, 0][ok][:, None, None] * np.eye(6), B), axis1=1, axis2=2) / M[0, 0][ok]
        good = left > 0.15
        if good.sum() < 20:
            return 0.0, None
        few = (1.0 - 2.0 / (9.0 * np.maximum(n * left, 1.0))) ** 3               # the median of chi^2/n is below 1
        q2 = q2 * np.maximum(n - 6.0, 1.0) / n / np.maximum(left, 0.15)
        q2, few = q2[good], few[good]
        seen = math.sqrt(float(np.median(q2 / few)))       # over all places: the calm ones alone would show too little
    calm = np.sqrt(s2) <= max(step / 4.0, 2.0 * seen)
    if calm.sum() < 20:
        return 0.0, seen
    size, err = size[calm], np.maximum(err[calm] * min(1.0, seen / nz), 1e-9 * nz)
    g = 1.0 / err ** 4                                                       # weighted by how well each holds
    own = np.sum(g * (np.minimum(size, np.percentile(size, 98)) ** 2 - err ** 2)) / g.sum()
    return math.sqrt(max(own, 0.0)) / (s * s), seen


def _missed(zf, mf, s, use, pix, sd, step):
    """How far the plane misses the readings around each pixel: every reading near the pixels is predicted without
    itself, and what is missed beyond the noise *sd* is put down to bending. -> mean square miss per unit of the
    second-order terms the plane leaves out (so it carries over to wider holes), at *pix*."""
    want = np.zeros(use.shape, bool)
    want[pix] = True
    at = np.nonzero(use & (ndimage.maximum_filter(want, 2 * int(math.ceil(2 * s)) + 1)))
    if len(at[0]) < 20:
        return np.zeros(len(pix[0]))
    v, cc, d2 = (np.zeros(len(at[0])) for _ in range(3))
    rows = np.unique(at[0])
    cuts = np.unique(rows[::max(len(rows) * 100000 // max(len(at[0]), 1), 1)])
    spans = [slice(*np.searchsorted(at[0], (y, z), "left")) for y, z in zip(cuts, np.append(cuts[1:], rows[-1] + 1))]

    def part(i):                                       # by bands of rows: small in memory
        here = at[0][i], at[1][i]
        M, Z = _moments(mf, s, 3, here), _moments(zf, s, 1, here)
        q = _moments(mf, s / math.sqrt(2.0), 0, here)[0, 0] - 1.0
        M[0, 0], Z[0, 0] = M[0, 0] - 1.0, Z[0, 0] - zf[here]                 # without itself (offset 0, weight 1)
        ok = (M[0, 0] > 0.5) & (M[0, 0] ** 2 > 5.0 * q)
        if not ok.any():
            return
        M, Z, q = {p: w[ok] for p, w in M.items()}, {p: w[ok] for p, w in Z.items()}, q[ok]
        A = np.stack([np.stack([M[e[0] + f[0], e[1] + f[1]] for f in _POW], -1) for e in _POW[:3]], -2)
        a0 = np.linalg.solve(A[:, :, :3] + 1e-9 * M[0, 0][:, None, None] * np.eye(3),
                             np.broadcast_to(np.eye(3)[:, :1], (len(q), 3, 1)))[..., 0]
        miss = zf[here][ok] - np.einsum("ni,ni->n", a0, np.stack([Z[p] for p in _POW[:3]], -1))
        c = np.einsum("ni,nik->nk", a0, A[:, :, 3:])
        fine = np.abs(miss) < step / 2.0                                     # a step is not a bend
        w = np.nonzero(ok)[0][fine] + i.start
        v[w] = (sd * sd * (1.0 + a0[:, 0] * q / M[0, 0]))[fine]
        cc[w], d2[w] = np.einsum("nk,nk->n", c, c)[fine], miss[fine] ** 2
    for i in spans:
        part(i)
    num, den, one = (np.zeros(use.shape) for _ in range(3))
    num[at], den[at], one[at] = d2 - v, cc, v * v
    w = 1.5 * s
    top = _moments(num, w, 0, pix)[0, 0]
    chance = np.sqrt(2.0 * _moments(one, w / math.sqrt(2.0), 0, pix)[0, 0])
    return 6.0 * np.maximum(top - 2.0 * chance, 0.0) / np.maximum(_moments(den, w, 0, pix)[0, 0], 1e-3)


def _grid(v, nz, step, told=None):
    """The steps the readings come in (a sensor that writes whole mm; coarser far away for some): -> (values, step at
    each), or None; with a third item if the values are few but do not tell their step. A step above *step* is a jump between surfaces, one far below the noise does not matter."""
    u = np.unique(v)
    if told:
        return u, np.full(len(u), float(told))
    if len(v) < 20:
        return None
    fixed = 0.0
    k = math.floor(math.log10(step))
    eps = 4.0 * float(np.finfo(np.float32).eps) * float(np.abs(u).max())
    # from zero; and, when many readings share few values, from one another (a sensor's zero may lie anywhere)
    for w in (u, u - u[0]) if 1 < len(u) <= len(v) / 4 else (u,):
        for q in sorted((f * 10.0 ** j for j in range(k - 3, k + 1) for f in (1.0, 1.25, 2.0, 2.5, 5.0)), reverse=True):
            if not fixed and 0.05 * nz <= q <= step and eps < 0.05 * q and np.all(np.abs(w / q - np.rint(w / q)) * q <= eps):
                fixed = q
    if not fixed and 1 < len(u) <= len(v) / 4:         # an odd step (0.137 mm): the least difference, if all are multiples
        q = float(np.diff(u).min())
        w = (u - u[0]) / q
        if 0.05 * nz <= q <= step and eps < 0.05 * q and np.all(np.abs(w - np.rint(w)) <= 0.05):
            fixed = q
    q = np.full(len(u), fixed)
    if len(u) >= 8 and len(u) <= len(v) / 8:                                 # many readings on few values: their spacing
        d = ndimage.median_filter(np.diff(u), 5, mode="nearest")
        d = np.append(d, d[-1])
        q = np.maximum(q, np.where(d <= step, d, 0.0))
    if not q.any() and len(u) <= len(v) / 50:          # a few values and no telling their step: the noise given stays whole
        return u, np.full(len(u), math.sqrt(12.0) * nz), "unknown"
    return (u, q) if q.any() else None


def _goes_on(g, use, axis):
    """Whether what the rows (axis 0) or columns (axis 1) have in common goes on from one to the next, as a shape does
    (a corrugated sheet) and noise does not: by the correlation of their means at distances of 1 to 8."""
    g, use = g[2:-2, 2:-2], use[2:-2, 2:-2]            # the mean over 5 is one-sided at the border
    g, use = (g, use) if axis == 0 else (g.T, use.T)
    top, low = np.zeros(9), 0.0
    for a in range(0, g.shape[1], 32):                 # in strips: a slanting shape would blur over the whole width
        n = use[:, a:a + 32].sum(1)
        p = np.where(n >= 8, np.where(use, g, 0.0)[:, a:a + 32].sum(1) / np.maximum(n, 1), 0.0)
        top += [p[:len(p) - k] @ p[k:] for k in range(9)]
        low += float((n >= 8).sum())
    if not top[0] > 0:
        return False
    white = np.array([1.0, -0.3, -0.35, 0.1, 0.05, 0.0, 0.0, 0.0, 0.0])    # noise less its mean over 5
    return bool(np.abs(top / top[0] - white).max() > max(0.35, 3.5 / math.sqrt(g.shape[0])))


def _along(zf, use):
    """The share of the noise variance that neighbours in a row, and in a column, have in common; from how much less
    they differ than diagonal neighbours do. 0 when too few pairs tell."""
    full = ndimage.uniform_filter(use.astype(np.float64), 5)
    g = zf - ndimage.uniform_filter(zf, 5) / np.maximum(full, 1e-9)
    use = use & (full > 0.6)                           # with fewer readings a slope would pass for it

    def half(a, b, ua, ub):
        d = (a - b)[ua & ub]
        return (np.median(np.abs(d)) / 0.6745) ** 2 if len(d) >= 400 else None
    h = half(g[:, 1:], g[:, :-1], use[:, 1:], use[:, :-1])
    v = half(g[1:], g[:-1], use[1:], use[:-1])
    x = half(g[1:, 1:], g[:-1, :-1], use[1:, 1:], use[:-1, :-1])
    y = half(g[1:, :-1], g[:-1, 1:], use[1:, :-1], use[:-1, 1:])
    if None in (h, v, x, y) or not max(x, y) > 0:
        return 0.0
    rows, cols = 1.0 - h / max(v, x, y), 1.0 - v / max(h, x, y)
    if max(rows, cols) <= 0.12 or _goes_on(g, use, 0 if rows >= cols else 1):
        return 0.0
    share = max(rows, cols)
    return min(share, 0.98) if share > 0.12 else 0.0


def _lone_points(z, m, near, nz, step):
    """Measured pixels far from all their neighbours: more than 5 robust deviations from the median of the 12
    nearest, with none of those 12 at their own depth. A thin part has company at its depth; a stray point has not."""
    lone = np.zeros(m.shape, bool)
    py, px = np.nonzero(m)
    if len(py) < 13:
        return lone
    from scipy.spatial import cKDTree
    tree = cKDTree(np.column_stack([py, px]))
    v = z[py, px]
    who = np.nonzero(near[py, px])[0]
    for a in range(0, len(who), 100000):
        w = who[a:a + 100000]
        i = tree.query(np.column_stack([py[w], px[w]]), k=13, workers=2)[1][:, 1:]
        nb = v[i]
        med = np.median(nb, 1)
        mad = 1.4826 * np.median(np.abs(nb - med[:, None]), 1)
        gap = np.maximum(5.0 * np.maximum(mad, nz), 6.0 * nz)
        bad = (np.abs(v[w] - med) > gap) & ((np.abs(nb - v[w][:, None]) < gap[:, None]).sum(1) < 2)
        # a mixed pixel at a step: two surfaces around it, itself between them and with no company
        X = np.stack([np.ones(i.shape), px[i] - px[w][:, None], py[i] - py[w][:, None]], -1)
        A = np.einsum("nki,nkj->nij", X, X) + 1e-6 * np.eye(3)
        fit = np.linalg.solve(A, np.einsum("nki,nk->ni", X, nb - med[:, None])[..., None])[..., 0]
        rms = np.sqrt((((nb - med[:, None]) - np.einsum("nki,ni->nk", X, fit)) ** 2).sum(1) / 9.0)
        own = max(nz, float(np.median(rms)))           # a noise given too small must not make strays of plain readings
        rough = rms > max(step / 4.0, 2.5 * own)
        bad |= rough & ((np.abs(nb - v[w][:, None]) < 4.0 * own).sum(1) < 3)
        lone[py[w][bad], px[w][bad]] = True
    return lone


def _reach_count(nmin, n):
    return min(max(48, min(int(6 * nmin), 600)), n)


def _guided(z, img, tree, py, px, pix, sg, nz, bend, step, soft, grain, gap, nmin, move, kept, k):
    """The plane again over the nearest samples, weighted by likeness in the image as well (moved by *move* px): at a
    step. -> (value, variance, good, effective samples, enough to compare with a plane found without the image,
    distance of the farthest sample)."""
    H, W = img.shape[:2]
    n = len(pix[0])
    val, var, good = np.zeros(n), np.zeros(n), np.zeros(n, bool)
    got, some, far = np.zeros(n), np.zeros(n, bool), np.zeros(n)
    many = max(4000 * 48 // k, 500)

    def part(a):
        r, c = pix[0][a:a + many], pix[1][a:a + many]
        ro, co = np.clip(r + move[0], 0, H - 1), np.clip(c + move[1], 0, W - 1)
        if kept[1] is None:
            d, i = tree.query(np.column_stack([r, c]), k=k, workers=2)
        else:
            d, i = kept[1][kept[0][a:a + many]], kept[2][kept[0][a:a + many]]
        s = np.maximum(d[:, -1:] / 2.0, 1.0)
        dx, dy = (px[i] - c[:, None]) / s, (py[i] - r[:, None]) / s
        yo, xo = np.clip(py[i] + move[0], 0, H - 1), np.clip(px[i] + move[1], 0, W - 1)
        diff = np.sqrt(((img[yo, xo] - img[ro, co][:, None]) ** 2).sum(-1))
        w = np.exp(-0.5 * (dx * dx + dy * dy)) * np.exp(-0.5 * (diff / sg) ** 2)
        w = np.where(diff < 3.0 * sg, w, 0.0)
        X = np.stack([np.ones_like(dx), dx, dy], -1)
        # once with all, then without the samples far from it (mixed pixels along the edge)
        zz = z[py[i], px[i]]
        o = np.argsort(np.where(w > 0, zz, np.inf), axis=1)
        cw = np.cumsum(np.take_along_axis(w, o, 1), 1)
        mid = np.take_along_axis(zz, np.take_along_axis(o, (cw >= 0.5 * cw[:, -1:]).argmax(1)[:, None], 1), 1)
        whole = np.maximum(w.sum(1), 1e-30)
        cut = np.abs(zz - mid) > step
        q = np.nonzero((cut & (w > 0)).any(1))[0]
        if len(q):                                     # a slope reaches as far as a step over many pixels: one plane, no cut
            A = np.einsum("nki,nk,nkj->nij", X[q], w[q], X[q]) + 1e-9 * whole[q][:, None, None] * np.eye(3)
            b = np.linalg.solve(A, np.einsum("nki,nk,nk->ni", X[q], w[q], zz[q])[..., None])[..., 0]
            rms = np.sqrt((w[q] * (zz[q] - np.einsum("nki,ni->nk", X[q], b)) ** 2).sum(1) / whole[q])
            cut[q[rms <= min(1.3 * nz, step / 4.0)]] = False
        w = np.where(cut, 0.0, w)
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
        val[a:a + many] = beta[:, 0]
        var[a:a + many] = u * (lin * lin).sum(1) + off * off + np.maximum(s2 - nz * nz, 0.0)
        # alike in the image but at two depths: the image does not separate them, and the larger group is not the answer
        # in a gap the colour must be that of the samples used, not only nearer to theirs than to others
        # (its own colour, or the mean over 3 x 3; beside an edge that mean is mixed)
        limit = np.maximum(6.0 * grain.max(), 0.5 * sg)
        same = np.minimum(np.abs(np.einsum("nk,nkc->nc", w, soft[yo, xo]) / S[:, None] - soft[ro, co]).max(-1),
                          np.abs(np.einsum("nk,nkc->nc", w, img[yo, xo]) / S[:, None] - img[ro, co]).max(-1)) <= limit
        good[a:a + many] = ((same | ~gap[r, c]) & (S >= 0.9 * whole) & (neff >= nmin) & (np.sqrt(s2) <= step / 4.0) 
                             & (_narrow(M, s[:, 0]) >= 0.5) & ((lin * lin).sum(1) < 4.0))
        got[a:a + many], far[a:a + many] = neff, d[:, -1]
        some[a:a + many] = ((same | ~gap[r, c]) & (S >= 0.9 * whole) & (neff >= 3.0) & (np.sqrt(s2) <= step / 4.0)
                            & ((lin * lin).sum(1) < 4.0))
    _two(part, range(0, n, many), n > many)
    return val, var, good, got, some, far


def _grain(g):
    return 1.4826 * float(np.median(np.abs(g - ndimage.uniform_filter(g, 9))))


def _by_an_edge(img, reach, grain):
    """Pixels within *reach* (rows, columns) of a clear edge in the image: a reading there takes the colour of either side."""
    out = np.zeros(img.shape[:2], bool)
    for ch in range(img.shape[2] if max(reach) > 0 else 0):
        g = img[:, :, ch]
        size = 2 * reach[0] + 1, 2 * reach[1] + 1
        out |= ndimage.maximum_filter(g, size) - ndimage.minimum_filter(g, size) > 10.0 * grain[ch] + 1e-9
    return out


def _offsets(reach):
    """All displacements of the image to try, none first, then the far ones (they refuse soonest)."""
    one = range(-reach, reach + 1)
    return sorted(((i, j) for i in one for j in one), key=lambda o: (o != (0, 0), -abs(o[0]) - abs(o[1])))


def _register(z, use, img, jump, reach):
    """Where the image lies on the depth, from the steps that are seen in both: at each pair of neighbouring readings
    with a jump, the image is searched for its edge. -> (displacements that fit, the best first; number of places), or
    None when fewer than 8 places tell, their edges are faint, or they do not agree on one displacement."""
    if reach < 1:
        return None
    H, W = use.shape
    offs = _offsets(reach)
    score = []
    for ax in (0, 1):
        dz = np.abs(np.diff(z, axis=ax))
        both = use[1:] & use[:-1] if ax == 0 else use[:, 1:] & use[:, :-1]
        r, c = np.nonzero(both & (dz > jump))
        g = np.sqrt((np.diff(img, axis=ax) ** 2).sum(-1))
        score.append(np.stack([g[np.clip(r + i, 0, g.shape[0] - 1), np.clip(c + j, 0, g.shape[1] - 1)] for i, j in offs], -1))
    score = np.concatenate(score)
    if len(score) < 8:
        return None
    if len(score) > 20000:
        score = score[np.random.default_rng(0).permutation(len(score))[:20000]]
    best = int(score.mean(0).argmax())
    usual = float(np.median(np.concatenate([np.sqrt((np.diff(img, axis=a) ** 2).sum(-1)).ravel() for a in (0, 1)])))
    top = score[:, best]
    if np.median(top) < 5.0 * usual or (top >= 0.7 * score.max(1)).mean() < 0.9:
        return None
    less = top[:, None] - score
    sure = less.mean(0) > np.maximum(4.0 * less.std(0) / math.sqrt(len(score)), 0.1 * top.mean())
    left = [o for k, o in enumerate(offs) if not sure[k] or k == best]       # the least of those it cannot tell apart, first
    return sorted(left, key=lambda o: abs(o[0]) + abs(o[1])), len(score)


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


def _slits(use):
    """Pixels of gaps that are long though narrow (a missing column, a crack): longer than the readings' usual
    scattering would leave. A crease or a thin part can lie along such a gap and show next to nothing beside it."""
    if use.all() or not use.any():
        return np.zeros(use.shape, bool)
    p = 1.0 - float(np.median(ndimage.uniform_filter(use.astype(np.float64), 15, mode="reflect")[use]))
    out = np.zeros(use.shape, bool)
    n = max(5, int(math.ceil(math.log(1e-4) / math.log(max(p, 1e-3))))) if p < 0.97 else 0
    if 0 < n <= 101:
        for k in (np.ones((1, n), bool), np.ones((n, 1), bool), np.eye(n, dtype=bool), np.eye(n, dtype=bool)[::-1]):
            if min(use.shape[0] - k.shape[0], use.shape[1] - k.shape[1]) >= 0:
                out |= _open(~use, k)
    if p < 0.25:                                       # at other slants: pieces that hang together
        lab, m = ndimage.label(~use, np.ones((3, 3)))
        out |= (np.bincount(lab.ravel(), minlength=m + 1) >= (8 if p < 0.12 else 14))[lab] & ~use
    return out


def _open(a, k):
    """Opening by a straight line of pixels, by running sums along it."""
    n = max(k.shape)
    dy, dx = (0, 1) if k.shape[0] == 1 else (1, 0) if k.shape[1] == 1 else (1, 1) if k[0, 0] else (1, -1)
    H, W = a.shape
    run = np.zeros((H, W), np.int32)                   # how many in a row end here
    if dy == 0:
        for c in range(W):
            run[:, c] = np.where(a[:, c], (run[:, c - 1] if c else 0) + 1, 0)
    else:
        for r in range(H):
            back = np.zeros(W, np.int32)
            if r:
                back = run[r - 1] if dx == 0 else np.append(0, run[r - 1, :-1]) if dx == 1 else np.append(run[r - 1, 1:], 0)
            run[r] = np.where(a[r], back + 1, 0)
    if dy == 0:
        for c in range(W - 2, -1, -1):
            run[:, c] = np.where(a[:, c], np.maximum(run[:, c], run[:, c + 1]), 0)
    else:
        for r in range(H - 2, -1, -1):
            nxt = run[r + 1] if dx == 0 else np.append(run[r + 1, 1:], 0) if dx == 1 else np.append(0, run[r + 1, :-1])
            run[r] = np.where(a[r], np.maximum(run[r], nxt), 0)
    return run >= n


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
                   guide_sigma=None, max_scale_px=None, align_px=1,
                   depth_step_mm=None):
    """Fill holes in a depth image (mm) with an uncertainty per pixel; judge sizes and grasps on flag == 0 (measured) only.

    For sizes and grasps, also reject or review measured pixels marked ``stray``. Exclude filled and unknown pixels
    from direct measurements. 寸法計測や把持の判断では、実測画素のうち ``stray`` は除外または確認し、補間画素と不明画素は計測から外す。

    ``depth``: (H, W) in mm; NaN, inf and, if given, the value ``invalid`` (e.g. 0) are holes. ``image``: an
    optional (H, W) or (H, W, C) image aligned with the depth to within ``align_px`` pixels (whole number), used where
    it or the depth shows two surfaces. Where steps seen in both tell the displacement, it is measured and used (said in
    ``notes``); else a pixel for which one within ``align_px`` picks another surface is unknown. ``noise_mm``: the sensor's
    noise (standard deviation, mm), the uncertainty of a measured pixel and the least scatter a fit may claim.
    ``max_hole_px``: a pixel farther than this from any measured pixel is unknown. ``step_mm``: a jump in depth
    that counts as a step (default 10 times ``noise_mm``). ``min_samples``: the effective number of measured
    pixels a fit needs. ``guide_sigma``: the scale of the likeness weight in image units (default a quarter of
    the image's 5..95 % range). ``max_scale_px``: the largest Gaussian scale (default
    ``max_hole_px``). ``depth_step_mm``: the step in which the sensor writes depth, if known (default: looked for in
    the readings).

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
    if lone.any():                                     # how far a reading is counts from those that can be used
        dist = ndimage.distance_transform_edt(~use)
        reason[todo & (dist > hole)] = R_LARGE_HOLE
        todo &= dist <= hole
    gap, reach = _gaps(use, dist)
    gap &= ~m
    slit = _slits(use) & ~m
    if depth_step_mm is not None and not (math.isfinite(float(depth_step_mm)) and float(depth_step_mm) > 0):
        raise ValueError("%s: depth_step_mm must be above 0 (got %r)" % (op, depth_step_mm))
    if isinstance(align_px, bool) or int(align_px) != align_px or not 0 <= align_px <= 16:
        raise ValueError("%s: align_px must be a whole number from 0 to 16 (got %r)" % (op, align_px))
    z0 = float(np.median(z[m])) if m.any() else 0.0                        # fitted about this: the sums stay small
    moves, placed = [(0, 0)], None
    if img is not None:
        moves = _offsets(int(align_px))
        placed = _register(z - z0, use, img, step, int(align_px))
        if placed is not None:                         # seen where both show their edges: put the image there
            (dy, dx), n = placed[0][0], placed[1]
            img = img[np.clip(np.arange(H) + dy, 0, H - 1)][:, np.clip(np.arange(W) + dx, 0, W - 1)]
            moves = [(i - dy, j - dx) for i, j in placed[0]]
        soft = ndimage.uniform_filter(img, (3, 3, 1))
        grain = np.array([_grain(img[:, :, ch]) for ch in range(img.shape[2])])
    zf = np.where(use, z - z0, 0.0)
    grid = _grid(z[use], nz, step, depth_step_mm)
    along = _along(zf, use)
    least = np.inf                                     # the fewest effective samples any filled pixel stands on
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
            more, here = _bending(zf, z2, mf, s, spots, nz, step, seen)
            bend = max(bend, more)
            if seen is None and here is not None:      # the finest scale that can tell: the least bending in it
                seen = here
                if step_mm is None and 1.3 * seen < nz:   # but no jump is smaller than a few steps of the readings
                    floor = 0.0 if grid is None else 4.0 * float(np.median(grid[1]))
                    step = min(max(13.0 * seen, nz, floor), 10.0 * nz)
            low = nz if seen is None else min(max(seen, 0.1 * nz), nz)
            sd = nz if seen is None else max(seen, 0.1 * nz)
            loc = _missed(zf, mf, s, use, pix, min(sd, nz), step)

            def part(a):
                i = slice(a, a + 50000)
                cut = lambda D: {p: v[i] for p, v in D.items()}              # noqa: E731
                val[i], s2[i], var[i] = _fit(cut(M), cut(Q), cut(Z), ZZ[i], neff[i], nz,
                                              max(1.5 * bend * s * s, 0.05 * nz), low, loc[i], along, s, False)     # noqa: B023 - used at once
            _two(part, range(0, n, 50000), n > 50000)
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
                    sure = use & ~_by_an_edge(img, [max(abs(o[a]) for o in moves) for a in (0, 1)], grain)
                    if sure.sum() >= 0.2 * use.sum():  # else the image is all edges: they say nothing about sides
                        py, px = np.nonzero(sure)
                    from scipy.spatial import cKDTree
                    tree = cKDTree(np.column_stack([py, px]))
                j = np.nonzero(~fill)[0]
                k = _reach_count(nmin, len(py))
                while len(j):
                    back = pix[0][j], pix[1][j]
                    near_d = near_i = None             # the nearest samples, looked up once for all offsets
                    if len(j) * k <= 200000 * 48:
                        near_d, near_i = tree.query(np.column_stack(back), k=k, workers=2)
                        near_i = near_i.astype(np.int32)
                    keep, flat, first, more = np.arange(len(j)), ~steep[j], None, j[:0]
                    for o in moves:                    # wherever the image may lie, it must point to the same surface
                        ask = np.union1d(keep, np.nonzero(flat)[0])
                        if not len(ask):
                            break
                        gv, gs, good, got, some, far = _guided(zf, img, tree, py, px, (back[0][ask], back[1][ask]), guide_sigma,
                                                               nz, bend, step, soft, grain, gap, nmin, o,
                                                               (ask, near_d, near_i), k)
                        if first is None:
                            first = gv, gs, got        # ask is everything, in order
                            # too few of the pixel's colour among the nearest: look farther, up to the largest scale
                            wide = ~good & ~(flat & some & (np.abs(gv - val[j]) <= step / 2.0)) & (got < nmin) & (got > 1.5) & (far < 3.0 * smax) & (k < min(len(py), 3000))
                            more = j[wide]
                            keep = keep[~wide]
                            flat &= ~wide
                        v0, s0 = first[0][ask], first[1][ask]
                        good &= np.abs(gv - v0) <= np.minimum(3.0 * np.sqrt(gs + s0), step / 2.0)
                        # the depth alone says one surface, and the samples of the pixel's colour lie on it: a printed edge
                        some &= np.abs(gv - val[j[ask]]) <= np.minimum(3.0 * np.sqrt(gs + var[j[ask]]), step / 2.0)
                        flat[ask] &= some
                        keep = ask[good & np.isin(ask, keep)]
                    fill[j[flat]] = True
                    keep = keep[~flat[keep]]
                    gv, gs, got = (v[keep] for v in first)
                    i = j[keep]
                    val[i], var[i], neff[i], fill[i] = gv, gs * (1.0 + 2.0 * along), got, True
                    j, k = more, min(4 * k, len(py))
            if grid is not None:                       # readings that share a step share its error: it stays whole
                q = np.interp(val + z0, *grid[:2])
                own = max((min(nz, seen) if seen is not None else 0.0) ** 2, 0.0) - q * q / 12.0
                var += q * q / 12.0 * np.exp(-4.0 * math.pi ** 2 * np.maximum(own, 0.0) / np.maximum(q * q, 1e-300))
            if fill.any():
                least = min(least, float(neff[fill].min()))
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
    assumed = (gap | slit) & (flag == FILLED)
    counts["assumes_continuous"] = int(assumed.sum())
    if assumed.any():
        notes.append("%d filled pixels lie in gaps of the measurement (more than %.2g px without a reading, or long and narrow), marked in "
                     "assumes_continuous: a part hidden in there was not seen, and their uncertainty holds only if the "
                     "surface around goes on through the gap (a crease along a missing line can be off by more)%s" % (
                         counts["assumes_continuous"], reach, "" if img is None else
                         "; the image shows nothing there, which is no proof"))
    if grid is not None and len(grid) == 3:
        notes.append("the readings hold only a few values and do not tell the sensor's step: noise_mm is taken as an error "
                     "that does not average out (pass depth_step_mm if the sensor writes depth in steps)")
    elif grid is not None and float(grid[1].max()) > nz:
        notes.append("the readings come in steps of up to %.3g mm: that part of the error does not average out and is in "
                     "the uncertainty" % float(grid[1].max()))
    if placed is not None and (placed[0][0] != (0, 0) or len(moves) < (2 * int(align_px) + 1) ** 2):
        notes.append("the image was placed on the depth by the steps seen in both (%d places): moved by (%d, %d) px, %d of "
                     "%d displacements left open; holes beside other steps are taken to be displaced alike"
                     % (placed[1], placed[0][0][0], placed[0][0][1], len(moves), (2 * int(align_px) + 1) ** 2))
    if along:
        notes.append("neighbours along a row or column share about %.0f %% of their error; the uncertainty is larger for it"
                     % (100 * along))
    if lone.any():
        notes.append("%d measured pixels stand alone in depth (stray or mixed pixels): kept as measured, marked in "
                     "stray, not used for filling" % int(lone.sum()))
    return {"depth_mm": out, "uncertainty_mm": unc, "flag": flag, "reason": reason, "scale_px": scale,
            "assumes_continuous": assumed, "stray": lone, "noise_seen_mm": seen, "counts": counts, "notes": notes,
            "checked": ["weighted plane fits at scales 1..%g px, at least %g effective samples asked%s, step above %g mm "
                        "re-fitted %s" % (smax, nmin, ", %.3g the least used" % least if least < np.inf else "", step / 4.0, "with the image" if img is not None else
                                          "(no image: unknown)")]}
