"""Thin scratches, cracks and fibres as regions, with the threshold set from the false detections allowed per image.

``scratch_regions(image, false_per_image)`` takes one gray image and the number of false regions the user accepts in
one image like it; it chooses the threshold itself and returns the regions it finds, each with its length, its
depth (width x contrast), how much stronger it is than the background's lines and, where the width is resolved,
its width and contrast. The way meant for use: give it good images, ``reference=`` (or learn them once with
``scratch_reference`` and pass the result); then the background is whitened by their spectrum and the threshold is
where unseen good images give the false count asked.

The statistic, per direction ``theta`` (all ``pi/n`` steps), per smoothing scale and per length ``L``:

1. the background is removed (the image minus a Gaussian of ``background_px`` with odd reflection at the border, so
   a linear ramp of lighting leaves nothing); with good images, the result is whitened (divided in frequency by the
   square root of the good images' mean power, smoothed over 2 bins); then it is smoothed with a Gaussian of the
   scale;
2. the image is sheared so that lines of direction ``theta`` become rows (one linear interpolation per column);
3. the valley contrast across the line is ``min(g(+d) - g, g(-d) - g)`` with ``d`` across the line: a step (the edge
   of a stain, a shading boundary) is light on one side only and gives zero, a groove gives its depth;
4. it is centred on its median and summed along the line in ``segments`` sections (cumulative sums, no cap on any
   pixel); the score is ``segments`` times the ``kth`` smallest section sum. A scratch is strong in every section, a
   spot or a glint in one or two, so a strong spot does not lift the score while a strong scratch keeps all of its
   strength;
5. the score is turned into a robust z (median, 1.4826 MAD over the image) per direction, scale and length, and the
   largest z over all of them is kept per pixel, sheared back.

The regions are the 8-connected components of ``z > 0.6 t`` that reach ``z > t`` and have at least 3 pixels.

The threshold ``t``: the regions of good images are counted exactly so at every ``t`` (each good image whitened by
the others, so that its own peaks are not flattened away); inside the counted range the count asked is read off,
beyond it the falling tail of ``log N`` is extended by a line. Without good images the opposite polarity of the image
itself (light lines when looking for dark ones) stands in for them: it has the same noise and grain. A light scratch or
the edge of a part on that side is no noise and lifts the threshold; places that stand out of the noise but stay under it are
counted (``unexamined``). With ``search="thorough"`` up to 12 parts (in a larger image 12 per 36000 px) that stand far above the rest (z over 7) are taken out with
their surroundings before the tail is read (``_own_tail``); more than that are taken for the texture of the surface and
stay in. A background whose light and dark sides differ (glints, dark stains) still breaks the stand-in, and the result
says so then. Lines of the background itself (abrasive marks, chip scratches) are lines: the threshold rises
above them, and ``strength_vs_background`` says how far above a region is.

When the measured width (depth over the deepest point) is under 3.5 pixels the blur sets the profile, so the width
and the contrast cannot be read apart; the depth (the integral of the profile across the line, contrast times width,
in gray levels x pixels) is still measured and is what the region reports. ``width_px`` and ``contrast`` are NaN
there and the region says so in its ``note``. A width that is given includes the blur (a 3 px line reads about
3.5 px, a 5 px line about 4.5 px at a blur of 0.7 px).

A background with streaks in one direction (polishing, grinding, rolling) raises the noise of the lines along the
streaks; the threshold there is the same z, so a scratch along the streaks is found only when it is stronger than
the streaks. When the gradient directions of the background are that ordered (coherence over 0.3), the result
carries a note with the angle and the factor by which a scratch along it must be stronger than one across it; it
does not answer "nothing" silently.

Angles are counter-clockwise from the +column axis in degrees, in [0, 180). Coordinates are (row, col) with the
pixel centre at the integer.

Cost: for each direction and scale a few passes over an image about as large as the input (one shear, two shifts,
one cumulative sum, a partial sort of the sections per length, one shear back); numpy only. The forms are shifts,
cumulative sums and line sums, so a compiled port is direct.
"""
from __future__ import annotations

import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np


_LOW = 0.6               # hysteresis: regions are z > _LOW * t that reach z > t
_BAND = 48               # rows of one direction worked on at a time
_MIN_PX = 3              # smallest region
_COHERENCE_NOTE = 0.3    # structure-tensor coherence above which the streak note is given
_T_FLOOR = 5.5           # lowest threshold read from one image's own opposite polarity
_Z_NOISE = 7.0           # the score is in noise sigmas: noise, grain, streaks and weaves stay under 5.5 in 180 x 200 px
_MANY = 12               # more parts than this (per 180 x 200 px, and at least) far above the tail are the surface's texture
_WIDTH_MIN_PX = 3.5      # narrower than this (as measured) the width and contrast are not resolved


# ---- filters -------------------------------------------------------------------------------------------------------
def _kernel(s):
    r = int(math.ceil(3.0 * s))
    x = np.arange(-r, r + 1, dtype=np.float64)
    k = np.exp(-0.5 * (x / s) ** 2)
    return r, (k / k.sum()).astype(np.float32)


def _sep(a, s, odd):
    """Separable Gaussian of sigma *s*; even reflection, or odd (point) reflection that keeps a linear ramp."""
    r, k = _kernel(s)
    out = a
    for ax in (0, 1):
        n = out.shape[ax]
        if odd:
            if n < r + 2:
                raise ValueError("image too small for the background scale")
            first = np.take(out, [0], axis=ax)
            last = np.take(out, [n - 1], axis=ax)
            lo = 2 * first - np.flip(np.take(out, np.arange(1, r + 1), axis=ax), axis=ax)
            hi = 2 * last - np.flip(np.take(out, np.arange(n - r - 1, n - 1), axis=ax), axis=ax)
            p = np.concatenate([lo, out, hi], axis=ax)
        else:
            p = np.pad(out, [(r, r) if i == ax else (0, 0) for i in range(2)], mode="symmetric")
        acc = np.zeros_like(out)
        for r0 in range(0, acc.shape[0], _BAND):             # bands of rows that fit in the cache
            band = acc[r0:r0 + _BAND]
            for i, w in enumerate(k):
                band += w * (p[r0 + i:r0 + i + band.shape[0]] if ax == 0 else p[r0:r0 + _BAND, i:i + n])
        out = acc
    return out


def _shear(a, k, off, nrows, fill):
    """``S[i, c] = a(i - off + c k, c)``, linear between rows; *fill* where that is outside *a*."""
    H, W = a.shape
    out = np.full((nrows, W), fill, np.float32)
    i = np.arange(nrows)
    for c in range(W):
        p = c * k - off
        p0 = math.floor(p)
        f = np.float32(p - p0)
        lo = max(0, -p0)                    # first i with i + p0 >= 0
        hi = min(nrows, H - 1 - p0)         # i + p0 + 1 <= H - 1
        col = a[:, c]
        if hi > lo:
            j = slice(lo + p0, hi + p0)
            out[lo:hi, c] = col[j] + f * (col[lo + p0 + 1:hi + p0 + 1] - col[j])
        if 0 <= H - 1 - p0 < nrows and f == 0:   # the last row lands exactly on a row of the output
            out[H - 1 - p0, c] = col[H - 1]
    return out


def _robust(s, blocks=None):
    """(median, 1.4826 MAD) of the sample *s*; with *blocks* (a list, told about it) the plain
    spread where half the values are one value."""
    med = float(np.median(s))
    mad = float(np.median(np.abs(s - med))) * 1.4826
    if blocks is not None and mad < 1e-3 * float(np.std(s)):        # blocks of a strong JPEG, a drawing
        blocks.append(True)
        mad = float(np.std(s))
    return med, max(mad, 1e-12)


def _kth_smallest(arrays, k):
    """The k-th smallest (1-based) of the arrays, element by element: an odd-even transposition sort of the list
    (elementwise min and max only, exact); much faster than np.partition along a short first axis."""
    a = list(arrays)
    n = len(a)
    if k == 1:
        return np.minimum.reduce(a)
    if n == 4 and k == 2:                    # the second smallest of four: 7 elementwise operations
        return np.minimum(np.maximum(np.minimum(a[0], a[1]), np.minimum(a[2], a[3])),
                          np.minimum(np.maximum(a[0], a[1]), np.maximum(a[2], a[3])))
    for p in range(n):
        for i in range(p % 2, n - 1, 2):
            lo = np.minimum(a[i], a[i + 1])
            a[i + 1] = np.maximum(a[i], a[i + 1])
            a[i] = lo
    return a[k - 1]


def _workers(most=8):
    return max(1, min(os.cpu_count() or 1, most))


def _one_direction(g, k, cos_, d_px, lengths, segments, kth, pols, blocks=None):
    """z of the line statistic for one direction; *g* has its lines along rows after a shear of slope *k*."""
    H, W = g.shape
    ck = (W - 1) * k
    off = max(0.0, ck)
    nrows = H + int(math.ceil(abs(ck))) + 1
    S = _shear(g, k, off, nrows, np.nan)
    inside = np.isfinite(S)
    S[~inside] = 0.0
    d = max(1, int(round(d_px / cos_)))
    # the valley across the line: a = g(-d) - g and b = g(+d) - g (rows within d of the edge are not ok)
    ok = inside.copy()
    ok[d:] &= inside[:-d]
    ok[:d] = False
    ok[:-d] &= inside[d:]
    ok[-d:] = False
    pick = np.flatnonzero(ok.ravel())
    if pick.size > 40000:
        pick = pick[::pick.size // 20000]          # about 20000 values for the median and the MAD
    pick_r, pick_c = np.divmod(pick, W)
    # the work is done in bands of rows that fit in the cache, each over the columns that have valid pixels
    bands = []
    any_col = ok.any(1)
    for r0 in range(0, nrows, _BAND):
        r1 = min(r0 + _BAND, nrows)
        if any_col[r0:r1].any():
            cols = np.flatnonzero(ok[r0:r1].any(0))
            bands.append((r0, r1, int(cols[0]), int(cols[-1]) + 1))
    zs, noise = {}, {}
    s_mid = S[pick_r, pick_c]
    va, vb = S[pick_r - d, pick_c] - s_mid, S[pick_r + d, pick_c] - s_mid
    for pol in pols:
        med0, sd0 = _robust(np.minimum(va, vb) if pol == "dark" else -np.maximum(va, vb), blocks)
        csp = np.zeros((nrows, W + 1), S.dtype)            # csp[:, j + 1] = sum v[:, 0 .. j]
        for r0, r1, _c0, _c1 in bands:
            lo, hi = max(r0, d), min(r1, nrows - d)         # rows within d of the edge are not ok
            if hi <= lo:
                continue
            mid = S[lo:hi]
            v = S[lo - d:hi - d] - mid
            w = S[lo + d:hi + d] - mid
            if pol == "dark":
                np.minimum(v, w, out=v)
            else:
                np.maximum(v, w, out=v)
                np.negative(v, out=v)
            v -= med0
            v[~ok[lo:hi]] = 0.0
            np.cumsum(v, axis=1, out=csp[lo:hi, 1:])
        plan = []
        for L in lengths:
            n = max(1, int(round(L * cos_ / segments)))       # columns per section
            span = n * segments
            if span >= W:
                continue
            m = W - span + 1                                 # lines that fit: sections end at j, j+n, ...
            c0 = span // 2                                    # the middle of the line
            pc = pick_c - c0
            sel = (pc >= 0) & (pc < m)
            pr, pc = pick_r[sel], pc[sel]
            tt = (segments * _kth_smallest([csp[pr, pc + (q + 1) * n] - csp[pr, pc + q * n]
                                            for q in range(segments)], kth)).astype(np.float32)
            tt = tt[np.isfinite(tt)]
            if tt.size < 10:
                continue
            med, mad = _robust(tt, blocks)
            noise[(pol, L)] = mad / sd0
            noise[(pol, L, "raw")] = (n, med, mad)
            plan.append((n, c0, m, med, mad))
        z = np.full((nrows, W), -50.0, np.float32)
        for r0, r1, k0, k1 in bands:
            zb = np.full((r1 - r0, k1 - k0), -np.inf, np.float32)
            for n, c0, m, med, mad in plan:
                j0, j1 = max(k0 - c0, 0), min(k1 - c0, m)          # the first sections' columns
                if j1 <= j0:
                    continue
                B = csp[r0:r1, j0 + n:j1 + segments * n] - csp[r0:r1, j0:j1 + (segments - 1) * n]
                Tk = segments * _kth_smallest([B[:, q * n:q * n + j1 - j0] for q in range(segments)], kth)
                zs_ = zb[:, j0 + c0 - k0:j1 + c0 - k0]
                np.maximum(zs_, ((Tk.astype(np.float32) - med) / mad).astype(np.float32), out=zs_)
            good = ok[r0:r1, k0:k1] & np.isfinite(zb)
            z[r0:r1, k0:k1][good] = zb[good]
        zs[pol] = z
    back = {p: _shear(z, -k, -off, H, -50.0) for p, z in zs.items()}
    return back, noise


def _z_maps(img, scales, lengths, pols, segments, kth, n_dir, blocks=False):
    H, W = img.shape
    best = {p: np.full((H, W), -50.0, np.float32) for p in pols}
    noise = {p: np.zeros(n_dir) for p in pols}
    blocks = [] if blocks else None
    noise["raw"] = []                                 # what ``_visible`` needs of every scale, direction and length
    for s in scales:
        g = _sep(img, s, odd=False)
        step = 2 if s >= 1.4 else 1                   # smooth enough to take every 2nd pixel
        if step == 2:
            g = g[::2, ::2]
        Ls = [max(4, int(round(L / step))) for L in lengths]
        gT = np.ascontiguousarray(g.T)
        dpx = max(1.0, 2.0 * s / step)

        def one(kk):
            th = math.pi * kk / n_dir                  # rows down: clockwise on the screen from +col
            sn, cs = math.sin(th), math.cos(th)
            if abs(cs) >= abs(sn):
                return _one_direction(g, sn / cs, abs(cs), dpx, Ls, segments, kth, pols, blocks)
            res, nz = _one_direction(gT, cs / sn, abs(sn), dpx, Ls, segments, kth, pols, blocks)
            return {p: np.ascontiguousarray(z.T) for p, z in res.items()}, nz

        # the directions are independent and numpy lets go of the GIL in them: threads, then the maximum in order
        with ThreadPoolExecutor(max_workers=min(n_dir, _workers())) as ex:
            for kk, (res, nz) in enumerate(ex.map(one, range(n_dir))):
                for p in pols:
                    z = res[p]
                    if step == 2:
                        z = np.repeat(np.repeat(z, 2, 0), 2, 1)[:H, :W]
                    np.maximum(best[p], z, out=best[p])
                    noise["raw"] += [(p, s, step, kk, L) + nz[(p, L, "raw")] for L in Ls if (p, L, "raw") in nz]
                    key = (p, max(Ls))
                    if key in nz:
                        noise[p][kk] = max(noise[p][kk], nz[key])
    noise["blocks"] = bool(blocks)                    # some spread was replaced: the scores are not those without *blocks*
    return best, noise


def _mirror(a):
    """*a* mirrored to twice its size each way (so the FFT sees no edge)."""
    return np.concatenate([np.concatenate([a, a[:, ::-1]], 1), np.concatenate([a[::-1], a[::-1, ::-1]], 1)], 0)


def _power(f):
    from scipy import fft                                                 # noqa: PLC0415
    return np.abs(fft.rfft2(_mirror(f), workers=_workers())) ** 2


def _whitener(powers):
    """Gain 1 / sqrt(mean power) of the background from the good images' spectra (mirrored, flattened), the
    power smoothed over a few frequency bins so that a few images do not set a gain for each of their own peaks."""
    P = np.mean(powers, axis=0)
    ky = np.fft.fftfreq(P.shape[0])[:, None]
    kx = np.fft.fftfreq(2 * (P.shape[1] - 1))[None, :]
    # smooth the power with a Gaussian of 2 bins: multiply its Fourier transform (the autocorrelation side)
    full = np.concatenate([P, P[:, -2:0:-1]], axis=1)
    from scipy import fft                                                 # noqa: PLC0415
    w = _workers()
    kx = kx[:, :full.shape[1] // 2 + 1]
    sm = fft.irfft2(fft.rfft2(full, workers=w) * np.exp(-2 * (np.pi * 2.0) ** 2 * (ky * ky + kx * kx)), s=full.shape,
                    workers=w)
    P = np.maximum(sm[:, :P.shape[1]], 0.0)
    floor = 1e-3 * float(np.median(P))
    gain = 1.0 / np.sqrt(np.maximum(P, floor))
    gain[0, 0] = 0.0
    return gain / float(np.sqrt(np.mean(gain ** 2)))


def _whiten(f, gain):
    H, W = f.shape
    from scipy import fft                                                 # noqa: PLC0415
    w = _workers()
    return fft.irfft2(fft.rfft2(_mirror(f), workers=w) * gain, s=(2 * H, 2 * W), workers=w)[:H, :W].astype(np.float32)


# ---- regions -------------------------------------------------------------------------------------------------------
def _label8(mask):
    """8-connected labels 1..n of a boolean mask (numpy only: minimum label over edges, with pointer jumping)."""
    H, W = mask.shape
    f = np.flatnonzero(mask.ravel())
    lab = np.zeros(H * W, np.int64)
    if f.size == 0:
        return lab.reshape(H, W), 0
    pos = np.full(H * W, -1, np.int64)
    pos[f] = np.arange(f.size)
    r, c = np.divmod(f, W)
    ea, eb = [], []
    for dr, dc in ((0, 1), (1, -1), (1, 0), (1, 1)):
        rr, cc = r + dr, c + dc
        okn = (rr < H) & (cc >= 0) & (cc < W)
        q = np.full(f.size, -1, np.int64)
        q[okn] = pos[rr[okn] * W + cc[okn]]
        m = q >= 0
        ea.append(np.flatnonzero(m))
        eb.append(q[m])
    ea = np.concatenate(ea)
    eb = np.concatenate(eb)
    L = np.arange(f.size)
    while True:
        m = np.minimum(L[ea], L[eb])
        new = L.copy()
        np.minimum.at(new, ea, m)
        np.minimum.at(new, eb, m)
        np.minimum.at(new, L, new)             # hook the roots
        while True:
            nxt = new[new]
            if np.array_equal(nxt, new):
                break
            new = nxt
        if np.array_equal(new, L):
            break
        L = new
    roots, inv = np.unique(L, return_inverse=True)
    lab[f] = inv + 1
    return lab.reshape(H, W), int(roots.size)


def _hysteresis(z, t):
    t, low = z.dtype.type(t), z.dtype.type(_LOW * t)      # the peaks are compared as the pixels are
    lab, n = _label8(z > low)
    if n == 0:
        return lab, np.zeros(1, bool), np.zeros(1)
    peak = np.full(n + 1, -np.inf)
    np.maximum.at(peak, lab.ravel(), z.ravel())
    size = np.bincount(lab.ravel(), minlength=n + 1)
    keep = (peak > t) & (size >= _MIN_PX)
    keep[0] = False
    return lab, keep, peak


def _peaks(z, t0):
    t0 = z.dtype.type(t0)
    lab, n = _label8(z > t0)
    if not n:
        return np.zeros(0)
    peak = np.full(n + 1, -np.inf)
    np.maximum.at(peak, lab.ravel(), z.ravel())
    size = np.bincount(lab.ravel(), minlength=n + 1)
    return peak[1:][size[1:] >= _MIN_PX]


def _curve(znulls, t0=3.5, dt=0.25):
    """(t, N over all maps, number of maps): the regions counted exactly as the result does (``z > 0.6 t`` reaching
    ``t``, 3 px or more), at t = t0, t0 + dt, ... until none is left."""
    return _count_curve(znulls, t0, dt, lambda t: _LOW * t)


def _count_curve(maps, t0, dt, low):
    """(t, N over all maps, number of maps) at t = t0, t0 + dt, ... until none is left: the regions of
    ``map > low(t)`` that reach ``t`` and have 3 px or more."""
    top = max(float(m.max()) for m in maps)
    ts = []
    t = t0
    while t <= max(top, t0) + dt:
        ts.append(t)
        t += dt
    ns = np.zeros(len(ts), np.int64)
    lows = [low(t) for t in ts]
    with ThreadPoolExecutor(max_workers=min(len(maps), _workers(4))) as ex:
        for n in ex.map(lambda m: _count_levels(m, ts, lows), maps):
            ns += n
    none = np.flatnonzero(ns == 0)
    k = int(none[0]) + 1 if none.size else len(ts)
    return np.array(ts[:k]), ns[:k].astype(float), len(maps)


def _count_levels(s, ts, lows):
    """For every level k: how many 8-connected regions of ``s > lows[k]`` reach ``ts[k]`` and have 3 px or more.

    One pass from the highest level down: a pixel joins at the first level it is above, a pair of neighbours when
    both are in, and the regions so far are merged (union-find), so each pixel and pair is handled once and not once
    per level as with a labelling per level; the counts are the same."""
    from scipy import sparse                                              # noqa: PLC0415
    import scipy.sparse.csgraph                                           # noqa: PLC0415,F401
    H, W = s.shape
    # both cuts in the type of the map, so a peak equal to a cut after rounding is not above it here either
    lows, ts = np.asarray(lows, s.dtype), np.asarray(ts, s.dtype)
    small = np.int16 if len(ts) < 32000 else np.int32
    lev = np.searchsorted(lows, s.ravel(), side="left").astype(small).reshape(H, W)       # in at the levels k < lev
    out = np.zeros(len(ts), np.int64)
    if not lev.any():
        return out
    pid = np.arange(H * W, dtype=np.int32).reshape(H, W)
    right = np.minimum(lev[:, :-1], lev[:, 1:])
    down = np.minimum(lev[:-1], lev[1:])
    # a diagonal pair counts only when neither pixel beside it joins the two at the same level or before
    d1 = np.minimum(lev[:-1, :-1], lev[1:, 1:])
    d2 = np.minimum(lev[:-1, 1:], lev[1:, :-1])
    d1[np.maximum(lev[:-1, 1:], lev[1:, :-1]) >= d1] = 0
    d2[np.maximum(lev[:-1, :-1], lev[1:, 1:]) >= d2] = 0
    ea, eb, el = [], [], []
    for e, p, q in ((right, pid[:, :-1], pid[:, 1:]), (down, pid[:-1], pid[1:]), (d1, pid[:-1, :-1], pid[1:, 1:]),
                    (d2, pid[:-1, 1:], pid[1:, :-1])):
        m = np.flatnonzero(e)
        ea.append(p.ravel()[m])
        eb.append(q.ravel()[m])
        el.append(e.ravel()[m])
    ea, eb, el = np.concatenate(ea), np.concatenate(eb), np.concatenate(el)
    fall = (len(ts) - el).astype(small)                             # 0 for the highest level; int16 sorts by radix
    order = np.argsort(fall, kind="stable")
    ea, eb = ea[order], eb[order]
    ends = np.cumsum(np.bincount(fall, minlength=len(ts)))                       # pairs in at level k, k falling
    parent = pid.ravel()
    peak = s.ravel().astype(np.float64)
    size = np.ones(H * W, np.int64)
    flag, slot = np.zeros(H * W, bool), np.zeros(H * W, np.int32)
    big = np.zeros(0, np.int32)                          # the regions of 3 px or more

    def find(x):
        while True:
            p = parent[x]
            g = parent[p]
            if np.array_equal(p, g):
                return p
            parent[x] = g
            x = g

    e0 = 0
    for j, k in enumerate(range(len(ts) - 1, -1, -1)):
        e1 = int(ends[j])
        if e1 > e0:
            a, b = find(ea[e0:e1]), find(eb[e0:e1])
            d = a != b
            a, b = a[d], b[d]
            e0 = e1
            if a.size:
                flag[a] = True
                flag[b] = True
                u = np.flatnonzero(flag)
                flag[u] = False
                n = u.size
                slot[u] = np.arange(n, dtype=np.int32)
                g = sparse.coo_matrix((np.ones(a.size, np.int8), (slot[a], slot[b])), shape=(n, n))
                nc, lab = sparse.csgraph.connected_components(g, directed=False)
                rep = np.empty(nc, np.int32)
                rep[lab[::-1]] = u[::-1]                 # the first member stands for the merged region
                pk = np.full(nc, -np.inf)
                np.maximum.at(pk, lab, peak[u])
                sz = np.bincount(lab, weights=size[u], minlength=nc).astype(np.int64)
                parent[u] = rep[lab]
                peak[rep], size[rep] = pk, sz
                big = np.unique(np.concatenate([big, rep[sz >= _MIN_PX]]))
                big = big[parent[big] == big]
        out[k] = int(np.count_nonzero(peak[big] > ts[k]))
    return out


def _tail_from(ts, ns, nmap, target, t0=3.5):
    """Threshold where the regions per map fall to *target*, and (a, b) of log N = a + b t (N per map).

    Inside the counted range the count is read off (log-linear between the two counts around it); beyond it the
    falling tail is extended by its log-linear fit. At low t regions merge, so only the part after the largest
    count is the tail."""
    peak = int(np.argmax(ns))
    tail = np.arange(ns.size) >= peak
    use = tail & (ns >= 1) & (ns <= 20 * nmap)
    if use.sum() < 3:
        use = tail & (ns >= 1)
    fitted = bool(use.sum() >= 3)
    if fitted:
        b, a = np.polyfit(ts[use], np.log(ns[use]), 1)
    elif (ns >= 1).any():
        j = int(np.flatnonzero(ns >= 1)[-1])
        a, b = math.log(ns[j]) + 3.0 * ts[j], -3.0
    else:
        a, b = math.log(1.0) + 3.0 * t0, -3.0       # nothing even at t0: the steepest usual tail
    a -= math.log(nmap)
    b = min(float(b), -0.05)                      # heavy tails (lines in the background itself) stay heavy
    t = (math.log(target) - a) / b
    goal = target * nmap
    below = np.flatnonzero(tail & (ns <= goal) & (ns > 0))
    if below.size and below[0] > 0:
        j = int(below[0])
        n0, n1 = ns[j - 1], ns[j]
        t = float(ts[j - 1] + (ts[j] - ts[j - 1]) * (math.log(n0) - math.log(goal)) / max(math.log(n0 / n1), 1e-12))
    return max(t, t0), (float(a), float(b)), fitted


def _tail(znulls, target):
    return _tail_from(*_curve(znulls), target)


_SEEN_LEN, _SEEN_WIDTH = 30.0, 2.0      # the line whose contrast ``_visible`` tells
_SEEN_MORE = 1.6                        # measured: a line must also be followed and measured, and lies between two directions


def _visible(raw, thresholds, background_px, segments, kth, n_dir, gain=None, step=0.0):
    """The contrast from which a straight line 30 px long and 2 px wide passes the threshold in about 9 of 10 cases ->
    dict, or None when nothing could be computed.

    From the statistic itself: the profile of such a line after the background is removed (and whitened by *gain*) and
    smoothed gives its valley, the sections it covers its sum, and the spread of the sums over this image (*raw*, of
    ``_z_maps``) its z; asked is the threshold and 1.3 sigmas more, times a factor set on drawn lines. The best scale and length count
    per direction; ``contrast`` is enough in three quarters of the directions, ``contrast_worst`` in all."""
    f = (np.arange(128) + 0.5) / 256.0
    w = _SEEN_WIDTH
    base = (1.0 - np.exp(-2.0 * (math.pi * background_px * f) ** 2)) * w * np.sinc(w * f) * np.sinc(f) * 2.0 / 256.0
    need = {p: np.full(n_dir, np.inf) for p in thresholds}
    unit = {}
    for p, s, step, kk, L, n, med, mad in raw:
        if p not in need:
            continue
        th = math.pi * kk / n_dir
        cs = max(abs(math.cos(th)), abs(math.sin(th)))
        if (s, kk) not in unit:
            H = base * np.exp(-2.0 * (math.pi * s * f) ** 2)
            if gain is not None:                          # its frequencies lie on the ray across the line
                i = np.round(f * abs(math.cos(th)) * gain.shape[0]).astype(int) % gain.shape[0]
                if math.sin(th) * math.cos(th) > 0:       # the normal (cos, -sin) in (row, col)
                    i = (-i) % gain.shape[0]
                j = np.minimum(np.round(f * abs(math.sin(th)) * 2 * (gain.shape[1] - 1)).astype(int), gain.shape[1] - 1)
                H = H * gain[i, j]
            d = max(1, int(round(max(1.0, 2.0 * s / step) / cs))) * cs * step
            unit[(s, kk)] = float(np.sum(H * (1.0 - np.cos(2.0 * math.pi * f * d))))
        cover = min(1.0, _SEEN_LEN / (L * step * (segments - kth + 1) / segments))
        r = segments * n * cover * unit[(s, kk)]
        if r > 0:
            need[p][kk] = min(need[p][kk], _SEEN_MORE * ((thresholds[p] + 1.3) * mad + med) / r)
    out = {}
    for p, v in need.items():
        if np.isfinite(v).any():
            v = np.where(np.isfinite(v), v, np.nan)
            out[p] = (float(np.nanpercentile(v, 75)), float(np.nanmax(v)), math.degrees(-math.pi * int(np.nanargmax(v)) / n_dir) % 180.0)
    if not out or not all(v[0] > 1e-9 for v in out.values()):    # no noise to judge by: a picture of one colour
        return None
    out = {p: (max(v[0], step), max(v[1], step), v[2]) for p, v in out.items()}     # under one gray level is not seen
    p = max(out, key=lambda q: out[q][1])
    return {"length_px": _SEEN_LEN, "width_px": _SEEN_WIDTH, "contrast": out[p][0], "contrast_worst": out[p][1],
            "worst_angle_deg": out[p][2], "polarity": p}


def _taken_out(n):
    return "" if not n else (" (%d part%s of them far above the noise, a mark or an edge, not counted)"
                             % (n, "" if n == 1 else "s"))


def _gray_step(image):
    """The smallest contrast the image can hold: 1 for whole numbers, else 0 (not known)."""
    return 1.0 if np.asarray(image).dtype.kind in "iu" else 0.0


def _none_note(what, seen):
    """The note of an answer without a line: how strong one would have to be."""
    if seen is None:
        return "no %s found; the ground has no noise to judge by, so how faint a line would have been seen cannot be told" % what
    return ("no %s found: a straight line %g px long and %g px wide is found in about 9 of 10 cases from a contrast of "
            "about %.3g gray levels (%.3g at %.0f deg, the hardest direction); a fainter, shorter or narrower one may "
            "be there unseen" % (what, seen["length_px"], seen["width_px"], seen["contrast"], seen["contrast_worst"],
                                 seen["worst_angle_deg"]))


SEARCHES = ("normal", "thorough")
_NO_NOISE = 1e6          # a score no image with noise reaches


def _check_search(op, search):
    if not (isinstance(search, str) and search in SEARCHES):
        raise ValueError("%s: search must be 'normal' or 'thorough' (got %r)" % (op, search))
    return search == "thorough"


def _own_maps(flat, st, pols, thorough):
    """``_z_maps`` of an image without good ones. Where half of it is one value the noise reads 0 and the scores have
    no bounds: no threshold can be counted on them, so they are taken again over the plain spread."""
    args = (flat, st["scales"], st["lengths"], pols, st["segments"], st["kth"], st["n_directions"])
    got = _z_maps(*args, blocks=thorough)
    if not thorough and max(float(got[0][p].max()) for p in pols) > _NO_NOISE:
        got = _z_maps(*args, blocks=True)
    return got


def _unexamined(cuts, answered, inside=None):
    """How many places stand out of the noise (z over 7, 3 px or more) but stay under the threshold: *cuts* is a list of
    (score map, threshold), *answered* the pixels above it. A threshold of 7 or less leaves none."""
    count = 0
    for z, t in cuts:
        if t <= _Z_NOISE:
            continue
        lab, n = _label8(z > _Z_NOISE)
        if n:
            size = np.bincount((lab if inside is None else lab[inside]).ravel(), minlength=n + 1) >= _MIN_PX
            size[np.unique(lab[answered])] = False
            size[0] = False
            count += int(np.count_nonzero(size))
    return count


def _unexamined_note(n):
    return ("%d place%s that stand%s out of the noise %s not examined: the threshold of this image lies above %s. To miss "
            "less use search=\"thorough\"; leave letters and edges out with region="
            % (n, "" if n == 1 else "s", "s" if n == 1 else "", "was" if n == 1 else "were", "it" if n == 1 else "them"))


def _own_tail(z, target):
    """Threshold from one image's own opposite polarity *z* -> (t, (a, b) of log N = a + b t, fitted, structures).

    Two things made the plain tail of ``_tail`` run away on a single image: a real mark or the edge of a part on the
    opposite side is one region at every score, and a map of few regions leaves the slope open (it then sat at its
    limit, -0.05, with a threshold of 60 on plain noise). So the peaks are counted here without hysteresis
    (the 8-connected parts of ``z > t``, dozens per image at z = 3), those that stand far above the tail of the rest are taken
    out with their surroundings (a line there is a *structure*, not noise) and the tail is fitted again to what is
    left. More than ``_MANY`` such parts are the texture of the surface: then they stay in. Where nothing
    stands above z = 10 the plain tail is read as well and the lower of the two is taken."""
    ts = np.arange(2.5, 9.01, 0.25)
    keep = np.ones(z.shape, bool)
    whole = z > -40.0                                         # -50: no line of any length fits there
    out, n_out, best = np.zeros(z.shape, bool), 0, None
    for _ in range(4):
        zz = np.where(keep, z, -50.0).astype(z.dtype)
        n = _count_levels(zz, ts, ts).astype(float)
        share = np.count_nonzero(keep & whole) / max(1, np.count_nonzero(whole))
        k0 = int(np.argmax(n))
        use = (np.arange(n.size) >= k0) & (n >= 3)
        if share < 0.25:
            break
        if use.sum() < 3:                                     # a small or quiet image: down to the last part
            use = (np.arange(n.size) >= k0) & (n >= 1)
        if use.sum() >= 2:
            b, a = np.polyfit(ts[use], np.log(n[use] / share), 1, w=np.sqrt(n[use]))
            b = min(float(b), -0.5)
        else:                                                 # the slope of ``_tail_from`` when it has none
            a, b = math.log(max(n[k0], 1.0) / share) + 3.0 * ts[k0], -3.0
        best = (float(a), b)
        t = max((math.log(target) - a) / b, _T_FLOOR)
        lab, m = _label8(zz > 3.0)
        if not m:
            break
        peak = np.full(m + 1, -np.inf)
        np.maximum.at(peak, lab.ravel(), zz.ravel())
        far = peak > min(t, _Z_NOISE)
        far[0] = False
        if not far.any():
            break
        out |= _dilate(far[lab], 4)
        n_out = _label8(out)[1]                               # the pieces of one edge are one part
        if n_out > _MANY * max(1.0, z.size / 36000.0):
            return _tail([z], target) + (0,)
        keep = ~out
    if best is None:
        return _tail([z], target) + (0,)
    t = max((math.log(target) - best[0]) / best[1], _T_FLOOR)
    if float(z.max()) <= 10.0:                                # nothing here breaks the plain tail (and it is quick)
        plain = _tail([z], target)
        if plain[0] <= t:
            return plain + (n_out,)
    return t, best, True, n_out


def _dilate(m, r):
    out = m.copy()
    for _ in range(r):
        p = np.pad(out, 1)
        out = (p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
               | p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:])
    return out


def _side_levels(at, sgn, lo, hi):
    """Depth of a line against each of its two sides, per step: (steps, 2), NaN where a side leaves the image.
    *at* = f(offsets) -> the raw image at these offsets across the line, (steps, offsets), NaN outside. The level of
    a side is its mean over *lo* .. *hi* px from the centre, carried to the centre along the slope both sides share
    (the smaller of the two, 0 when they disagree), so an illumination ramp is no step."""
    c = np.arange(-1.0, 1.01, 0.5)
    o = np.arange(lo, hi + 0.01, 0.5)
    mid = at(c).mean(1)
    left, right = at(-o), at(o)
    x = o - o.mean()
    k = np.stack([-(left @ x), right @ x], 1) / float(x @ x)
    ok = np.isfinite(k).all(1) & np.isfinite(mid)
    slope = 0.0
    if ok.any():
        kl, kr = np.median(k[ok], axis=0)
        slope = math.copysign(min(abs(kl), abs(kr)), kl) if kl * kr > 0 else 0.0
    out = sgn * np.stack([left.mean(1) + slope * o.mean() - mid, right.mean(1) - slope * o.mean() - mid], 1)
    out[~ok] = np.nan
    return out


def _is_step(at, sgn, width, contrast=0.0, wary=False):
    """Whether what was read as a line is the edge between two gray levels: the raw image returns to the ground on
    one side only. Read in 5 pieces along the line, next to it and further out; a groove or a ridge has two sides. *contrast* is the depth read against a straight background fitted
    beside the line: when neither side shows it, that background made it (it cut the corner of an edge).
    *wary*: for a reading that a stronger line nearby may have made, both sides must show a third of it."""
    h = 0.5 * (width if width >= 2.0 else 2.0)
    asked = 0
    for lo, hi in ((h + 1.5, h + 4.5), (h + 4.0, h + 9.0), (h + 8.0, h + 15.0)):
        d = _side_levels(at, sgn, lo, hi)
        d = d[np.isfinite(d).all(1)]
        if len(d) < 10:
            continue
        asked += 1
        m = d.mean(0)
        weak = int(np.argmin(m))
        full = max(float(m[1 - weak]), contrast)
        if wary and full > 0 and m[weak] < 0.35 * full:
            return True
        if not (full > 0 and m[weak] < 0.2 * full):
            return False
        p = np.array([q.mean(0) for q in np.array_split(d, 5)])
        full = np.maximum(p[:, 1 - weak], contrast)
        gap = full - p[:, weak]
        # every piece says so, and alike: grains beside a scratch on a rough ground do neither
        if not (p[:, weak] < 0.35 * full).all() or gap.mean() < 3.0 * gap.std(ddof=1):
            return False
    return asked > 0


def _mean_seen(v):
    """Mean of each row over what lies inside the image; NaN where nothing does."""
    ok = np.isfinite(v)
    n = ok.sum(1)
    return np.where(n > 0, np.where(ok, v, 0.0).sum(1) / np.maximum(n, 1), np.nan)


def _one_sided(at, sgn, width, contrast, noise):
    """Whether a reading follows the edge between two gray levels, straight or curved: at most of its steps the image
    returns to the ground on one side only. Judged step by step along the path (means over 5 steps), so the round edge
    of a part that a straight stretch cuts, or an edge whose levels change along it, is seen too; ``_is_step`` asks for
    the same picture in every fifth of the line. Only for marks of 5 noise sigmas or more: a fainter one is kept."""
    if not contrast >= 5.0 * noise:
        return False
    h = 0.5 * (width if width >= 2.0 else 2.0)
    edge = False
    for lo, hi in ((h + 1.0, h + 3.0), (h + 3.5, h + 7.0)):
        o = np.arange(lo, hi + 0.01, 0.5)
        d = np.stack([_mean_seen(at(-o)), at(np.arange(-1.0, 1.01, 0.5)).mean(1), _mean_seen(at(o))], 1)
        d = d[np.isfinite(d).all(1)]
        if len(d) < 10:
            continue
        c = np.cumsum(np.concatenate([np.zeros((1, 3)), d]), 0)
        d = sgn * (c[5:] - c[:-5]) / 5.0
        side = np.minimum(d[:, 0], d[:, 2]) - d[:, 1]
        if (side >= 0.3 * contrast).mean() >= 0.5:         # two sides, near or farther out: a line, with a neighbour maybe
            return False
        edge |= bool((np.abs(d[:, 0] - d[:, 2]) >= 0.5 * contrast).mean() >= 0.4)
    return edge


def _sides_differ(at, width, contrast, noise):
    """Whether the ground beside a mark of 5 noise sigmas or more is at two levels, half its contrast apart, or out of
    the image on one side, at 4 of 10 steps or more."""
    if not contrast >= 5.0 * noise:
        return False
    o = np.arange(0.5 * width + 1.0, 0.5 * width + 3.01, 0.5)
    a, b = _mean_seen(at(-o)), _mean_seen(at(o))
    return bool((~(np.abs(a - b) < 0.5 * contrast)).mean() >= 0.4)


def _across(img, r, c, nrm):
    """f(offsets) -> *img* at the points (r, c) moved by each offset along *nrm* (bilinear), NaN outside."""
    H, W = img.shape

    def at(off):
        y, x = r[:, None] + off[None, :] * nrm[0], c[:, None] + off[None, :] * nrm[1]
        out = (y < 0) | (y > H - 1) | (x < 0) | (x > W - 1)
        y, x = np.clip(y, 0, H - 1.000001), np.clip(x, 0, W - 1.000001)
        i, j = y.astype(np.int64), x.astype(np.int64)
        i2, j2 = np.minimum(i + 1, H - 1), np.minimum(j + 1, W - 1)
        fy, fx = y - i, x - j
        v = ((1 - fy) * ((1 - fx) * img[i, j] + fx * img[i, j2]) + fy * ((1 - fx) * img[i2, j] + fx * img[i2, j2]))
        return np.where(out, np.nan, v)

    return at


def _region_path(smooth, m, sgn):
    """(points along the region, their normal, pixels across) with the deepest point across the main axis as centre, or
    None when it is too short."""
    rr, cc = np.nonzero(m)
    if rr.size < 10:
        return None
    pts = np.stack([rr, cc], 1).astype(np.float64)
    ctr = pts.mean(0)
    ax = np.linalg.eigh(np.cov((pts - ctr).T))[1][:, 1]
    nrm = np.array([-ax[1], ax[0]])
    t, d = (pts - ctr) @ ax, (pts - ctr) @ nrm
    k = np.floor(t - t.min()).astype(np.int64)
    o = np.lexsort((sgn * smooth[rr, cc], k))              # the deepest pixel of every step along the axis
    first = o[np.unique(k[o], return_index=True)[1]]
    if first.size < 10:
        return None
    path = np.array([np.median(d[first][max(0, j - 4):j + 5]) for j in range(first.size)])
    p = ctr + t[first][:, None] * ax + path[:, None] * nrm
    across = float(np.count_nonzero(m)) / first.size
    return p, nrm, across


def _region_is_step(img, smooth, m, sgn, thorough=False):
    """``_is_step`` for a region of the line score; *thorough*: round edges too (``_one_sided``)."""
    path = _region_path(smooth, m, sgn)
    if path is None:
        return False
    p, nrm, across = path
    at = _across(img, p[:, 0], p[:, 1], nrm)
    if _is_step(at, sgn, min(across, 12.0)):
        return True
    if not thorough:
        return False
    q = at(np.arange(-12.0, 12.01, 1.0))
    low = float(np.nanmedian(sgn * at(np.arange(-1.0, 1.01, 0.5))))
    far = sgn * np.concatenate([q[:, :7], q[:, -7:]], 1)
    return _one_sided(at, sgn, min(across, 6.0), float(np.nanpercentile(far, 75)) - low,
                      1.4826 * float(np.nanmedian(np.abs(np.diff(q, axis=0)))) / math.sqrt(2.0))


def _stands_out(at, sgn, half, contrast):
    """Whether a line differs from the ground beside it: by a third of its *contrast* and 4 standard errors, against
    the sides that *at* (``_across``, NaN where not to be looked at) shows. True when too little is
    seen to tell: a scratch is not dropped on a guess."""
    o = np.arange(half + 1.5, half + 4.6, 0.5)
    a, b = _mean_seen(at(-o)), _mean_seen(at(o))
    a, b = np.where(np.isfinite(a), a, b), np.where(np.isfinite(b), b, a)      # one side only where the other is hidden
    d = sgn * (0.5 * (a + b) - _mean_seen(at(np.arange(-1.0, 1.01, 0.5))))     # their mean: a ramp of light is no ground
    d = d[np.isfinite(d)]
    return d.size < 8 or bool(d.mean() >= max(0.33 * contrast, 4.0 * d.std() / math.sqrt(d.size)))


def _region_is_echo(img, smooth, m, sgn, other, near):
    """Whether a region is only what the background removal left beside a stronger mark of the other polarity: most of it
    is *near* one and the raw image, the pixels *other* of those marks left out, does not stand out there."""
    if near is None or near[m].mean() < 0.5:
        return False
    path = _region_path(smooth, m, sgn)
    if path is None:
        return False
    p, nrm, across = path
    r, c = np.clip(np.round(p).astype(int), 0, np.array(img.shape) - 1).T
    depth = max(0.0, float(np.median(-sgn * smooth[r, c])))
    return not _stands_out(_across(np.where(other, np.nan, img), p[:, 0], p[:, 1], nrm), sgn, 0.5 * min(across, 6.0), depth)


def _region_props(lab, idx, flat, smooth, sgn, z, ab, pol):
    m = lab == idx
    rr, cc = np.nonzero(m)
    r0, r1 = max(rr.min() - 8, 0), min(rr.max() + 9, lab.shape[0])
    c0, c1 = max(cc.min() - 8, 0), min(cc.max() + 9, lab.shape[1])
    mb = m[r0:r1, c0:c1]
    band = _dilate(mb, 2)
    ring = _dilate(mb, 6) & ~_dilate(mb, 3) & (lab[r0:r1, c0:c1] == 0)
    fb = flat[r0:r1, c0:c1] * sgn
    sb = smooth[r0:r1, c0:c1] * sgn
    base = float(np.median(fb[ring])) if ring.any() else 0.0
    pts = np.stack([rr, cc], 1).astype(np.float64)
    ctr = pts.mean(0)
    cov = np.cov((pts - ctr).T) if len(pts) > 2 else np.eye(2)
    w, v = np.linalg.eigh(cov)
    ax = v[:, 1]
    proj = (pts - ctr) @ ax
    length = float(proj.max() - proj.min() + 1.0)
    # angle of the axis, counter-clockwise from +col with rows down
    ang = math.degrees(math.atan2(-ax[0], ax[1])) % 180.0
    depth = float(np.sum(base - fb[band])) / length          # gray x px: contrast times width
    # contrast: the deepest point across the line, per 1 px step along the main axis, then the median of those
    br, bc = np.nonzero(band)
    pos = np.floor(((np.stack([br + r0, bc + c0], 1) - ctr) @ ax)).astype(np.int64)
    inl = (pos >= np.floor(proj.min())) & (pos <= np.ceil(proj.max()))
    dep = base - sb[br, bc]
    if inl.any():
        p, dv = pos[inl] - pos[inl].min(), dep[inl]
        deepest = np.full(int(p.max()) + 1, -np.inf)
        np.maximum.at(deepest, p, dv)
        deepest = deepest[np.isfinite(deepest)]
        contrast = float(np.median(deepest))
    else:
        contrast = float("nan")
    width = depth / contrast if contrast > 0 else float("nan")
    note = ""
    if not (width >= _WIDTH_MIN_PX):
        note = ("narrower than %g px: width and contrast are not resolved, depth_px is width x contrast"
                % _WIDTH_MIN_PX)
        width, contrast = float("nan"), float("nan")
    zp = float(z[m].max())
    expected = math.exp(ab[0] + ab[1] * zp)
    z1 = -ab[0] / ab[1]                     # the score of the strongest background line in one image
    return {"label": int(idx), "polarity": pol, "center_rc_px": (float(ctr[0]), float(ctr[1])),
            "length_px": length, "angle_deg": ang, "depth_px": depth, "width_px": width, "contrast": contrast,
            "area_px": int(m.sum()), "score_z": zp, "expected_false": expected,
            "confidence": math.exp(-expected), "strength_vs_background": zp / z1 if z1 > 0 else float("nan"),
            "note": note}


def _streak_note(flat, noise, n_dir):
    """(coherence, angle_deg CCW of the streaks, factor) or None."""
    g = _sep(flat, 1.0, odd=False)
    gr, gc = np.gradient(g)
    jrr, jcc, jrc = float(np.mean(gr * gr)), float(np.mean(gc * gc)), float(np.mean(gr * gc))
    tr = jrr + jcc
    if tr <= 0:
        return None
    coh = math.sqrt((jrr - jcc) ** 2 + 4 * jrc ** 2) / tr
    if coh <= _COHERENCE_NOTE:
        return None
    # the dominant gradient (rows down) and the streaks across it
    phi = 0.5 * math.atan2(2 * jrc, jcc - jrr)                 # gradient angle from +col, rows down
    th = (phi + 0.5 * math.pi) % math.pi                         # streak direction, rows down
    k_par = int(round(th / math.pi * n_dir)) % n_dir
    k_orth = (k_par + n_dir // 2) % n_dir
    fac = float(noise[k_par] / noise[k_orth]) if noise[k_orth] > 0 else float("nan")
    return coh, math.degrees(-th) % 180.0, fac


# ---- the op --------------------------------------------------------------------------------------------------------
def _settings(op, widths_px, lengths_px, background_px, n_directions, segments, kth):
    widths = [float(w) for w in np.atleast_1d(widths_px)]
    lengths = sorted({int(round(float(L))) for L in np.atleast_1d(lengths_px)})
    if not widths or not all(math.isfinite(w) and w > 0 for w in widths):
        raise ValueError("%s: widths_px must be positive numbers (got %r)" % (op, widths_px))
    if not lengths or lengths[0] < 4:
        raise ValueError("%s: lengths_px must be numbers of at least 4 (got %r)" % (op, lengths_px))
    bg = float(background_px)
    if not (math.isfinite(bg) and bg > 0):
        raise ValueError("%s: background_px must be finite and > 0 (got %r)" % (op, background_px))
    nd = int(n_directions) if n_directions is not None else max(8, int(round(lengths[-1] / 2.0)))
    if nd < 4:
        raise ValueError("%s: n_directions must be >= 4 (got %r)" % (op, n_directions))
    seg = int(segments)
    if not 2 <= seg <= 16 or seg != segments:
        raise ValueError("%s: segments must be an integer from 2 to 16 (got %r)" % (op, segments))
    kk = seg // 2 if kth is None else int(kth)
    if not 1 <= kk <= seg:
        raise ValueError("%s: kth must be from 1 to segments (got %r)" % (op, kth))
    if lengths[0] < 2 * seg:
        raise ValueError("%s: the shortest length %d is too short for %d sections (at least 2 px each)"
                         % (op, lengths[0], seg))
    scales = sorted({max(0.7, 0.5 * w) for w in widths})
    return {"scales": scales, "lengths": lengths, "background_px": bg, "n_directions": nd, "segments": seg,
            "kth": kk}


def scratch_reference(images, *, widths_px=(1.0, 3.0), lengths_px=(16, 32, 64), background_px=8.0,
                      n_directions=None, segments=4, kth=None):
    """Learn from good images what the background looks like, as the ``reference`` of ``scratch_regions``.

    ``images``: good images (a list or an array (N, H, W); one is allowed, 3 or more hold the false count asked
    better), all of one size and setup. Keeps their mean background spectrum (to whiten every image) and, per
    polarity, how many regions the good images give at each score -- each good image whitened by the others, so
    that its own peaks are not flattened away and the count is what an unseen good image gives. The settings are
    kept with it; ``scratch_regions`` uses them and refuses other ones.
    """
    op = "scratch_reference"
    r = np.asarray(images)
    rl = [r] if r.ndim == 2 else list(r)
    if not rl:
        raise ValueError("%s: images is empty" % op)
    refs = [_as_image(x, op, "image") for x in rl]
    if any(x.shape != refs[0].shape for x in refs):
        raise ValueError("%s: the images must all have one shape" % op)
    st = _settings(op, widths_px, lengths_px, background_px, n_directions, segments, kth)
    bg = st["background_px"]
    H, W = refs[0].shape
    if min(H, W) < max(2 * st["lengths"][0], int(math.ceil(3 * bg)) + 2):
        raise ValueError("%s: images %dx%d are too small for lengths_px %d and background_px %g"
                         % (op, H, W, st["lengths"][0], bg))
    rflat = [x - _sep(x, bg, odd=True) for x in refs]
    pw = [_power(f) for f in rflat]
    gain = _whitener(pw)
    maps = []
    for i, f in enumerate(rflat):
        g_i = _whitener(pw[:i] + pw[i + 1:]) if len(pw) > 1 else gain
        maps.append(_z_maps(_whiten(f, g_i), st["scales"], st["lengths"], ("dark", "light"), st["segments"],
                            st["kth"], st["n_directions"])[0])
    curves = {"dark": _curve([m["dark"] for m in maps]), "light": _curve([m["light"] for m in maps]),
              "both": _curve([np.maximum(m["dark"], m["light"]) for m in maps])}
    return {"kind": "scratch_reference", "shape": (H, W), "gain": gain, "curves": curves, "n_images": len(refs),
            "settings": st}


def _as_image(a, op, name):
    a = np.asarray(a)
    if a.ndim != 2 or a.size == 0 or not np.issubdtype(a.dtype, np.number):
        raise ValueError("%s: %s must be a 2-D numeric array (got shape %r)" % (op, name, getattr(a, "shape", None)))
    a = a.astype(np.float32)
    if not np.all(np.isfinite(a)):
        raise ValueError("%s: %s has NaN or infinite values" % (op, name))
    return a


def scratch_regions(image, false_per_image=0.1, *, polarity="dark", reference=None, widths_px=(1.0, 3.0),
                    lengths_px=(16, 32, 64), background_px=8.0, n_directions=None, segments=4, kth=None,
                    search="normal"):
    """Find thin dark or light lines (scratches, cracks, fibres) as regions, with the threshold set by the number of false
    regions accepted per image.

    Limits on photographs of real surfaces, without good images: with its defaults (dark lines only) it covered half or more of 11 of 315 marked lines
    on metal, concrete and wood; 5 of 87 photographs without a scratch got a region. An answer without a region does not mean a good
    part: try it on your own photographs first (docs/LINE_DEFECTS.en.md).

    Parameters
    ----------
    image : 2-D array of gray levels (finite).
    false_per_image : the false regions accepted in an image like this one, > 0.
    polarity : ``"dark"``, ``"light"`` or ``"both"``.
    reference : good images of the same size and setup (one, or a list or an array of several); the way this op
        is meant to be used. Their mean spectrum whitens the background of every image before the line sums, and
        the threshold is where the good images give ``false_per_image`` regions each. Without it the threshold is
        estimated from the opposite polarity of the image itself (with ``"both"``, the polarity with fewer
        regions), which fails on backgrounds whose light and dark sides differ (glints); the result says so then.
    widths_px : the line widths looked for; each gives a smoothing scale ``max(0.7, w / 2)``.
    lengths_px : the line lengths summed over (the shortest line found is about the shortest length).
    background_px : sigma of the Gaussian whose result is taken as the background (lighting, shading).
    n_directions : directions over 180 degrees; default ``max(8, round(max(lengths_px) / 2))``.
    segments : each line is cut into this many sections; ``kth`` : the score is ``segments`` times the k-th
        smallest section sum (default ``segments // 2``), so a line must be strong in most sections: a spot or a
        glint fills one or two, a scratch all of them. ``kth=1`` asks for all sections (a broken line is missed).
    search : ``"normal"``, or ``"thorough"``: without good images marks and edges of the other polarity do not lift the
        threshold, so far fewer scratches are missed on drawn pictures; on photographs of real surfaces ``line_defects`` gained little (what the normal search finds is all in the answer), but edges and letters give more false ones and it takes longer
        (numbers in ``line_defects`` and docs/LINE_DEFECTS.en.md). Do not use it on pictures with letters.

    Returns a dict:

    * ``labels``: int32 image, 0 = nothing, 1..n = the regions in ``regions``;
    * ``regions``: list of dicts with ``label``, ``polarity``, ``center_rc_px``, ``length_px`` (extent along the
      main axis), ``angle_deg``, ``depth_px`` (contrast x width, gray levels x px, read across the line),
      ``width_px`` and ``contrast`` (NaN under 3.5 px), ``area_px``, ``score_z``, ``expected_false`` (false
      regions per image expected at this score or more), ``confidence`` (``exp(-expected_false)``),
      ``strength_vs_background`` (the score over that of the strongest background line expected in one image)
      and ``note``;
    * ``score_z``: float32 image of the largest z (of the polarity asked; ``"both"``: the larger of the two);
    * ``threshold_z``: the threshold chosen;
    * ``notes``: list of strings (streaks along one direction, a threshold that cannot be trusted, how many regions
      were left out because they are the edge between two gray levels and not a scratch);
    * ``checked``: what was looked at;
    * ``polarity``: the polarity asked (the default looks at dark lines only);
    * ``unexamined``: without good images, how many places stand out of the noise (z over 7) but lie under the threshold; a
      note says so (None with ``reference``). It is no sign of a missed scratch: about half of the photographs without one have such places;
    * ``detectable`` (None unless ``search="thorough"``): how faint a scratch this answer would still show: ``contrast``, the gray levels from which a
      straight line ``length_px`` = 30 long and ``width_px`` = 2 wide is found in about 9 of 10 cases (in three quarters of
      the directions; ``contrast_worst`` at ``worst_angle_deg`` in the hardest one). Not for the ground beside an edge.
    """
    op = "scratch_regions"
    thorough = _check_search(op, search)
    a = _as_image(image, op, "image")
    try:
        fpi = float(false_per_image)
    except (TypeError, ValueError):
        raise ValueError("%s: false_per_image must be a number (got %r)" % (op, false_per_image)) from None
    if not (math.isfinite(fpi) and fpi > 0):
        raise ValueError("%s: false_per_image must be finite and > 0 (got %r)" % (op, false_per_image))
    if polarity not in ("dark", "light", "both"):
        raise ValueError("%s: polarity must be 'dark', 'light' or 'both' (got %r)" % (op, polarity))
    st = _settings(op, widths_px, lengths_px, background_px, n_directions, segments, kth)
    if reference is not None and not (isinstance(reference, dict) and reference.get("kind") == "scratch_reference"):
        reference = scratch_reference(reference, widths_px=widths_px, lengths_px=lengths_px,
                                      background_px=background_px, n_directions=n_directions, segments=segments,
                                      kth=kth)
    if reference is not None:
        if reference["settings"] != st:
            raise ValueError("%s: the reference was learnt with other settings %r; pass the same ones or learn it "
                             "again" % (op, reference["settings"]))
        if tuple(reference["shape"]) != a.shape:
            raise ValueError("%s: the reference was learnt on images %s, not %s" % (op, reference["shape"], a.shape))
    scales, lengths, bg = st["scales"], st["lengths"], st["background_px"]
    nd, seg, kk = st["n_directions"], st["segments"], st["kth"]
    H, W = a.shape
    if min(H, W) < max(2 * lengths[0], int(math.ceil(3 * bg)) + 2):
        raise ValueError("%s: image %dx%d is too small for lengths_px %d and background_px %g"
                         % (op, H, W, lengths[0], bg))
    pols = ("dark", "light")
    flat = a - _sep(a, bg, odd=True)
    notes = []
    if reference is not None:
        work = _whiten(flat, reference["gain"])
        zmaps, noise = _z_maps(work, scales, lengths, pols, seg, kk, nd)
        look = pols if polarity == "both" else (polarity,)
        t, ab, fitted = _tail_from(*reference["curves"][polarity], fpi)
        n_ref = reference["n_images"]
        source = "%d good image%s" % (n_ref, "" if n_ref == 1 else "s")
        if n_ref < 3:
            notes.append("the threshold rests on %d good image%s; 3 or more hold the asked false count better"
                         % (n_ref, "" if n_ref == 1 else "s"))
    else:
        work = flat
        zmaps, noise = _own_maps(work, st, pols, thorough)

        def tail(z, target):
            return _own_tail(z, target) if thorough else _tail([z], target) + (0,)

        cnt = {p: _peaks(zmaps[p], 4.0).size for p in pols}
        if polarity == "both":
            null = min(cnt, key=cnt.get)
            t, ab, fitted, n_out = tail(zmaps[null], 0.5 * fpi)
            look = pols
        else:
            null = "light" if polarity == "dark" else "dark"
            t, ab, fitted, n_out = tail(zmaps[null], fpi)
            look = (polarity,)
        if thorough:                                     # what the normal search gives is in the answer too
            zn = _own_maps(work, st, pols, False)[0] if noise["blocks"] else zmaps
            plain = _tail([zn[null]], 0.5 * fpi if polarity == "both" else fpi)[0]
        other = "dark" if null == "light" else "light"
        t_other = tail(zmaps[other], 0.5 * fpi if polarity == "both" else fpi)[0]
        if max(t, t_other) > 1.3 * min(t, t_other):
            notes.append("the light and dark sides of this background differ (thresholds %.1f from the light lines "
                         "and %.1f from the dark): the opposite polarity cannot stand in for good images here, so "
                         "the false count asked may not hold; pass reference= good images"
                         % ((t, t_other) if null == "light" else (t_other, t)))
        source = "the %s lines of this image" % null + _taken_out(n_out)
    labels = np.zeros((H, W), np.int32)
    regions = []
    steps = 0
    smooth = _sep(flat, scales[0], odd=False)
    if reference is not None and polarity == "both":
        # counted on the larger of the two maps, as the good images were
        zmaps["both"] = np.maximum(zmaps["dark"], zmaps["light"])
        look = ("both",)
    echoes, beside, above = 0, {}, np.zeros((H, W), bool)
    if reference is None and thorough:
        from scipy.ndimage import distance_transform_edt                  # noqa: PLC0415
        for p in look:                                   # the marks of the other polarity, for the echoes beside them
            z_o = zmaps["light" if p == "dark" else "dark"]
            lab, keep, _ = _hysteresis(z_o, t)
            if keep.any():
                other = keep[lab]
                beside[p] = (_dilate(other, 1), distance_transform_edt(~other) <= 3.0 * bg)
    for pol in look:
        lab, keep, _ = _hysteresis(zmaps[pol], t)
        if reference is None and t > _Z_NOISE:
            above |= keep[lab]
        for idx in np.flatnonzero(keep):
            if labels[lab == idx].any() and polarity == "both":
                continue                                 # the same place as a region of the other polarity
            p = pol
            if pol == "both":
                at = np.argmax(np.where(lab == idx, zmaps["both"], -np.inf))
                p = "dark" if zmaps["dark"].ravel()[at] >= zmaps["light"].ravel()[at] else "light"
            sgn = 1.0 if p == "dark" else -1.0
            if _region_is_step(a, smooth, lab == idx, sgn, thorough):
                steps += 1
                continue
            if pol in beside and _region_is_echo(a, smooth, lab == idx, sgn, *beside[pol]):
                echoes += 1
                continue
            reg = _region_props(lab, idx, flat, smooth, sgn, zmaps[pol], ab, p)
            new = len(regions) + 1
            labels[(lab == idx) & (labels == 0)] = new
            reg["label"] = new
            regions.append(reg)
    if reference is None and thorough:
        for pol in look:
            lab, keep, _ = _hysteresis(zn[pol], plain)
            for idx in np.flatnonzero(keep):
                m = lab == idx
                size, bare = int(m.sum()), m & (labels == 0)
                sgn = 1.0 if pol == "dark" else -1.0
                if not bare.any() or _region_is_step(a, smooth, m, sgn):
                    continue
                on = np.bincount(labels[m], minlength=len(regions) + 1)[1:]
                if size - int(bare.sum()) >= 0.6 * size:            # there already: its rest goes to that region
                    labels[bare] = 1 + int(np.argmax(on))
                    continue
                reg = _region_props(lab, idx, flat, smooth, sgn, zmaps[pol], ab, pol)
                reg["label"] = len(regions) + 1
                labels[bare] = reg["label"]
                regions.append(reg)
    st = _streak_note(flat, noise["dark" if look[0] == "both" else look[0]], nd)
    if st is not None:
        coh, ang, fac = st
        notes.append("the background has streaks at %.0f deg (coherence %.2f): a scratch along them needs about "
                     "%.1f times the depth of one across them to reach the same score, and is found only when it "
                     "is stronger than the streaks; none found along them does not mean none is there"
                     % (ang, coh, fac))
    if echoes:
        notes.append("%d region%s left out: the shadow that the background removal leaves beside a stronger mark of the "
                     "other polarity, not in the image itself" % (echoes, "" if echoes == 1 else "s"))
    if steps:
        notes.append("%d region%s left out: the edge between two gray levels (a part's step), where the image returns "
                     "to the ground on one side only; a scratch does on both" % (steps, "" if steps == 1 else "s"))
    if not fitted:
        notes.append("too few background lines to fit their tail; the threshold uses a slope of -3 per z and may "
                     "be off")
    left = _unexamined([(zmaps[p], t) for p in look], above) if reference is None else None
    if left and not thorough:
        notes.append(_unexamined_note(left))
    seen, checked_pol = None, []
    if thorough:
        seen = _visible(noise["raw"], {p: t for p in (("dark", "light") if polarity == "both" else (polarity,))}, bg, seg,
                        kk, nd, reference["gain"] if reference is not None else None, _gray_step(image))
        if not regions:
            notes.append(_none_note("scratch" if polarity == "both" else "%s scratch" % polarity, seen))
        if polarity != "both":
            rest = "light" if polarity == "dark" else "dark"
            n_rest = int(np.count_nonzero(_hysteresis(zmaps[rest], t)[1]))
            checked_pol = ["only %s lines were looked for" % polarity]
            if n_rest:
                notes.append("%s; %d %s region%s as strong %s in the image too (a line, an edge, or what a strong %s line "
                             "leaves beside it): polarity=\"both\" looks at them"
                             % (checked_pol[0], n_rest, rest, "" if n_rest == 1 else "s", "is" if n_rest == 1 else "are",
                                polarity))
        else:
            checked_pol = ["dark and light lines were looked for"]
    zshow = zmaps[look[0]] if len(look) == 1 else np.maximum(zmaps["dark"], zmaps["light"])
    checked = ["%d directions, scales %s px, lengths %s px in %d sections (k = %d), background %g px%s"
               % (nd, ", ".join("%g" % s for s in scales), ", ".join(str(L) for L in lengths), seg, kk, bg,
                  ", whitened by the good images" if reference is not None else ""),
               "threshold from %s: log N = %.2f %+.2f z per image, N = %g at z = %.2f" % (source, ab[0], ab[1], fpi,
                                                                                          t)] + checked_pol
    return {"labels": labels, "regions": regions, "score_z": zshow, "threshold_z": float(t), "notes": notes,
            "checked": checked, "polarity": polarity, "detectable": seen, "unexamined": left}
