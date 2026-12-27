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
itself (light lines when looking for dark ones) stands in for them: it has the same noise and grain and no scratches
of this polarity, but a background whose light and dark sides differ (glints, dark stains) breaks that, and the
result says so then. Lines of the background itself (abrasive marks, chip scratches) are lines: the threshold rises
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
_MIN_PX = 3              # smallest region
_COHERENCE_NOTE = 0.3    # structure-tensor coherence above which the streak note is given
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
        for i, w in enumerate(k):
            sl = [slice(None), slice(None)]
            sl[ax] = slice(i, i + n)
            acc += w * p[tuple(sl)]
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


def _robust(s):
    """(median, 1.4826 MAD) of the sample *s*."""
    med = float(np.median(s))
    mad = float(np.median(np.abs(s - med))) * 1.4826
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


def _one_direction(g, k, cos_, d_px, lengths, segments, kth, pols):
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
    a_ = np.zeros_like(S)
    b_ = np.zeros_like(S)
    np.subtract(S[:-d], S[d:], out=a_[d:])
    np.subtract(S[d:], S[:-d], out=b_[:-d])
    ok = inside.copy()
    ok[d:] &= inside[:-d]
    ok[:d] = False
    ok[:-d] &= inside[d:]
    ok[-d:] = False
    pick = np.flatnonzero(ok.ravel())
    if pick.size > 40000:
        pick = pick[::pick.size // 20000]          # about 20000 values for the median and the MAD
    pick_r, pick_c = np.divmod(pick, W)
    zs, noise = {}, {}
    for pol in pols:
        if pol == "dark":
            v = np.minimum(a_, b_)
        else:
            v = np.maximum(a_, b_)
            np.negative(v, out=v)
        med0, sd0 = _robust(v.ravel()[pick])
        v -= med0
        v[~ok] = 0.0
        csp = np.zeros((v.shape[0], W + 1), v.dtype)
        np.cumsum(v, axis=1, out=csp[:, 1:])                # csp[:, j + 1] = sum v[:, 0 .. j]
        zb = np.full(v.shape, -np.inf, np.float32)
        for L in lengths:
            n = max(1, int(round(L * cos_ / segments)))       # columns per section
            span = n * segments
            if span >= W:
                continue
            m = W - span + 1                                 # lines that fit: sections end at j, j+n, ...
            B = csp[:, n:] - csp[:, :-n]                       # B[:, j] = sum v[:, j .. j + n - 1]
            sec = [B[:, q * n: q * n + m] for q in range(segments)]
            Tk = segments * _kth_smallest(sec, kth)
            c0 = span // 2                                    # the middle of the line
            pc = pick_c - c0
            sel = (pc >= 0) & (pc < m)
            tt = Tk[pick_r[sel], pc[sel]].astype(np.float32)
            tt = tt[np.isfinite(tt)]
            if tt.size < 10:
                continue
            med, mad = _robust(tt)
            zs_ = zb[:, c0:c0 + m]
            np.maximum(zs_, ((Tk.astype(np.float32) - med) / mad).astype(np.float32), out=zs_)
            noise[(pol, L)] = mad / sd0
        zb[~ok] = -np.inf
        zs[pol] = np.where(np.isfinite(zb), zb, -50.0).astype(np.float32)
    back = {p: _shear(z, -k, -off, H, -50.0) for p, z in zs.items()}
    return back, noise


def _z_maps(img, scales, lengths, pols, segments, kth, n_dir):
    H, W = img.shape
    best = {p: np.full((H, W), -50.0, np.float32) for p in pols}
    noise = {p: np.zeros(n_dir) for p in pols}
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
                return _one_direction(g, sn / cs, abs(cs), dpx, Ls, segments, kth, pols)
            res, nz = _one_direction(gT, cs / sn, abs(sn), dpx, Ls, segments, kth, pols)
            return {p: np.ascontiguousarray(z.T) for p, z in res.items()}, nz

        # the directions are independent and numpy lets go of the GIL in them: threads, then the maximum in order
        with ThreadPoolExecutor(max_workers=max(1, min(n_dir, os.cpu_count() or 1, 8))) as ex:
            for kk, (res, nz) in enumerate(ex.map(one, range(n_dir))):
                for p in pols:
                    z = res[p]
                    if step == 2:
                        z = np.repeat(np.repeat(z, 2, 0), 2, 1)[:H, :W]
                    np.maximum(best[p], z, out=best[p])
                    key = (p, max(Ls))
                    if key in nz:
                        noise[p][kk] = max(noise[p][kk], nz[key])
    return best, noise


def _mirror(a):
    """*a* mirrored to twice its size each way (so the FFT sees no edge)."""
    return np.concatenate([np.concatenate([a, a[:, ::-1]], 1), np.concatenate([a[::-1], a[::-1, ::-1]], 1)], 0)


def _power(f):
    return np.abs(np.fft.rfft2(_mirror(f))) ** 2


def _whitener(powers):
    """Gain 1 / sqrt(mean power) of the background from the good images' spectra (mirrored, flattened), the
    power smoothed over a few frequency bins so that a few images do not set a gain for each of their own peaks."""
    P = np.mean(powers, axis=0)
    ky = np.fft.fftfreq(P.shape[0])[:, None]
    kx = np.fft.fftfreq(2 * (P.shape[1] - 1))[None, :]
    # smooth the power with a Gaussian of 2 bins: multiply its Fourier transform (the autocorrelation side)
    full = np.concatenate([P, P[:, -2:0:-1]], axis=1)
    sm = np.real(np.fft.ifft2(np.fft.fft2(full) * np.exp(-2 * (np.pi * 2.0) ** 2 * (ky * ky + kx * kx))))
    P = np.maximum(sm[:, :P.shape[1]], 0.0)
    floor = 1e-3 * float(np.median(P))
    gain = 1.0 / np.sqrt(np.maximum(P, floor))
    gain[0, 0] = 0.0
    return gain / float(np.sqrt(np.mean(gain ** 2)))


def _whiten(f, gain):
    H, W = f.shape
    return np.fft.irfft2(np.fft.rfft2(_mirror(f)) * gain, s=(2 * H, 2 * W))[:H, :W].astype(np.float32)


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
    lab, n = _label8(z > _LOW * t)
    if n == 0:
        return lab, np.zeros(1, bool), np.zeros(1)
    peak = np.full(n + 1, -np.inf)
    np.maximum.at(peak, lab.ravel(), z.ravel())
    size = np.bincount(lab.ravel(), minlength=n + 1)
    keep = (peak > t) & (size >= _MIN_PX)
    keep[0] = False
    return lab, keep, peak


def _peaks(z, t0):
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
    top = max(float(z.max()) for z in znulls)
    ts, ns = [], []
    t = t0
    while t <= max(top, t0) + dt:
        n = sum(int(_hysteresis(z, t)[1].sum()) for z in znulls)
        ts.append(t)
        ns.append(n)
        if n == 0:
            break
        t += dt
    return np.array(ts), np.array(ns, float), len(znulls)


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


def _dilate(m, r):
    out = m.copy()
    for _ in range(r):
        p = np.pad(out, 1)
        out = (p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
               | p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:])
    return out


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
    """Learn from good images once, for ``scratch_regions(..., reference=)`` -> dict.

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
                    lengths_px=(16, 32, 64), background_px=8.0, n_directions=None, segments=4, kth=None):
    """Thin dark (or light) lines -- scratches, cracks, fibres -- as regions; the threshold comes from
    *false_per_image*.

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
    * ``notes``: list of strings (streaks along one direction, a threshold that cannot be trusted);
    * ``checked``: what was looked at.
    """
    op = "scratch_regions"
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
        zmaps, noise = _z_maps(work, scales, lengths, pols, seg, kk, nd)
        cnt = {p: _peaks(zmaps[p], 4.0).size for p in pols}
        if polarity == "both":
            null = min(cnt, key=cnt.get)
            t, ab, fitted = _tail([zmaps[null]], 0.5 * fpi)
            look = pols
        else:
            null = "light" if polarity == "dark" else "dark"
            t, ab, fitted = _tail([zmaps[null]], fpi)
            look = (polarity,)
        other = "dark" if null == "light" else "light"
        t_other = _tail([zmaps[other]], 0.5 * fpi if polarity == "both" else fpi)[0]
        if max(t, t_other) > 1.3 * min(t, t_other):
            notes.append("the light and dark sides of this background differ (thresholds %.1f from the light lines "
                         "and %.1f from the dark): the opposite polarity cannot stand in for good images here, so "
                         "the false count asked may not hold; pass reference= good images"
                         % ((t, t_other) if null == "light" else (t_other, t)))
        source = "the %s lines of this image" % null
    labels = np.zeros((H, W), np.int32)
    regions = []
    smooth = _sep(flat, scales[0], odd=False)
    if reference is not None and polarity == "both":
        # counted on the larger of the two maps, as the good images were
        zmaps["both"] = np.maximum(zmaps["dark"], zmaps["light"])
        look = ("both",)
    for pol in look:
        lab, keep, _ = _hysteresis(zmaps[pol], t)
        for idx in np.flatnonzero(keep):
            if labels[lab == idx].any() and polarity == "both":
                continue                                 # the same place as a region of the other polarity
            p = pol
            if pol == "both":
                at = np.argmax(np.where(lab == idx, zmaps["both"], -np.inf))
                p = "dark" if zmaps["dark"].ravel()[at] >= zmaps["light"].ravel()[at] else "light"
            sgn = 1.0 if p == "dark" else -1.0
            reg = _region_props(lab, idx, flat, smooth, sgn, zmaps[pol], ab, p)
            new = len(regions) + 1
            labels[(lab == idx) & (labels == 0)] = new
            reg["label"] = new
            regions.append(reg)
    st = _streak_note(flat, noise["dark" if look[0] == "both" else look[0]], nd)
    if st is not None:
        coh, ang, fac = st
        notes.append("the background has streaks at %.0f deg (coherence %.2f): a scratch along them needs about "
                     "%.1f times the depth of one across them to reach the same score, and is found only when it "
                     "is stronger than the streaks; none found along them does not mean none is there"
                     % (ang, coh, fac))
    if not fitted:
        notes.append("too few background lines to fit their tail; the threshold uses a slope of -3 per z and may "
                     "be off")
    zshow = zmaps[look[0]] if len(look) == 1 else np.maximum(zmaps["dark"], zmaps["light"])
    checked = ["%d directions, scales %s px, lengths %s px in %d sections (k = %d), background %g px%s"
               % (nd, ", ".join("%g" % s for s in scales), ", ".join(str(L) for L in lengths), seg, kk, bg,
                  ", whitened by the good images" if reference is not None else ""),
               "threshold from %s: log N = %.2f %+.2f z per image, N = %g at z = %.2f" % (source, ab[0], ab[1], fpi,
                                                                                          t)]
    return {"labels": labels, "regions": regions, "score_z": zshow, "threshold_z": float(t), "notes": notes,
            "checked": checked}
