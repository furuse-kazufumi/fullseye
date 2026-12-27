"""Thin scratches, cracks and fibres as regions, with the threshold set from the false detections allowed per image.

``scratch_regions(image, false_per_image)`` takes one gray image and the number of false regions the user accepts in
one image of this size; it chooses the threshold itself and returns the regions it finds, each with its length, its
depth (width x contrast) and, where the width is resolved, its width and contrast.

The statistic, per direction ``theta`` (all ``pi/n`` steps), per smoothing scale and per length ``L``:

1. the background is removed (the image minus a Gaussian of ``background_px`` with odd reflection at the border, so
   a linear ramp of lighting leaves nothing) and the image is smoothed with a Gaussian of the scale;
2. the image is sheared so that lines of direction ``theta`` become rows (one linear interpolation per column);
3. the valley contrast across the line is ``min(g(+d) - g, g(-d) - g)`` with ``d`` across the line: a step (the edge
   of a stain, a shading boundary) is light on one side only and gives zero, a groove gives its depth;
4. it is centred on its median and capped at ``clip`` robust sigmas, so one dark spot adds at most that much;
5. it is summed along the line with a cumulative sum over each half of ``L``, and the smaller half counts twice, so a
   response needs both halves (a spot or a short stroke does not fill a long line);
6. the sum is turned into a robust z (median, 1.4826 MAD) per direction, scale and length, and the largest z over all
   of them is kept per pixel, sheared back.

The regions are the 8-connected components of ``z > 0.6 t`` that reach ``z > t`` and have at least 3 pixels.

The threshold ``t``: the same statistic for the opposite polarity (light lines when looking for dark ones) has the
same background (noise, texture, grain) and no scratches of this polarity, so the number of its regions above ``t``
estimates the false regions at ``t``. That number falls off exponentially in ``t``; the fit of ``log N`` against
``t`` over the part with 2 or more regions is extended to ``false_per_image``. Texture that is darker than it is light
(dark spots of paint or dirt) is not in that estimate, and a dark line that is not a scratch (a blurred scratch on
the stage, a fibre lying on the part) is found like a scratch.

When the measured width (depth over the deepest point) is under 3.5 pixels the blur sets the profile, so the width
and the contrast cannot be read apart; the depth (the integral of the profile across the line, contrast times width,
in gray levels x pixels) is still measured and is what the region reports. ``width_px`` and ``contrast`` are NaN
there and the region says so in its ``note``. A width that is given includes the blur (a 3 px line reads about
3.5 px, a 5 px line about 4.5 px at a blur of 0.7 px).

A background with streaks in one direction (polishing, grinding, rolling) raises the noise of the lines along the
streaks; the threshold there is the same z, so a scratch along the streaks needs a larger contrast. When the gradient
directions of the background are that ordered (coherence over 0.3), the result carries a note with the angle and the
factor by which a scratch along it must be stronger than one across it; it does not answer "nothing" silently.

Angles are counter-clockwise from the +column axis in degrees, in [0, 180). Coordinates are (row, col) with the
pixel centre at the integer.

Cost: for each direction and scale a few passes over an image about as large as the input (one shear, two shifts,
one cumulative sum per length, one shear back); numpy only. The forms are shifts, cumulative sums and line sums, so a
compiled port is direct.
"""
from __future__ import annotations

import math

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


def _one_direction(g, k, cos_, d_px, lengths, clip, pols):
    """z of the line statistic for one direction; *g* has its lines along rows after a shear of slope *k*."""
    H, W = g.shape
    ck = (W - 1) * k
    off = max(0.0, ck)
    nrows = H + int(math.ceil(abs(ck))) + 1
    S = _shear(g, k, off, nrows, np.nan)
    inside = np.isfinite(S)
    S[~inside] = 0.0
    d = max(1, int(round(d_px / cos_)))
    up = np.empty_like(S)
    dn = np.empty_like(S)
    up[d:] = S[:-d]
    up[:d] = S[:d]
    dn[:-d] = S[d:]
    dn[-d:] = S[-d:]
    ok = inside.copy()
    ok[d:] &= inside[:-d]
    ok[:d] = False
    ok[:-d] &= inside[d:]
    ok[-d:] = False
    pick = np.flatnonzero(ok.ravel())
    if pick.size > 40000:
        pick = pick[::pick.size // 20000]          # about 20000 values for the median and the MAD
    zs, noise = {}, {}
    for pol in pols:
        v = np.minimum(up - S, dn - S) if pol == "dark" else np.minimum(S - up, S - dn)
        med0, sd0 = _robust(v.ravel()[pick])
        v -= med0
        np.minimum(v, clip * sd0, out=v)
        v[~ok] = 0.0
        cs = np.cumsum(v, axis=1)
        zb = np.full(v.shape, -np.inf, np.float32)
        for L in lengths:
            n = max(2, int(round(0.5 * L * cos_)))
            if n >= W:
                continue
            B = cs.copy()
            B[:, n:] -= cs[:, :-n]                     # B[:, j] = sum v[:, j-n+1 .. j]
            T = np.full(v.shape, -np.inf, np.float32)
            T[:, :-n] = 2.0 * np.minimum(B[:, :-n], B[:, n:])
            T[:, :n - 1] = -np.inf                     # a left half that leaves the image
            tt = T.ravel()[pick]
            tt = tt[np.isfinite(tt)]
            if tt.size < 10:
                continue
            med, mad = _robust(tt)
            np.maximum(zb, (T - med) / mad, out=zb)
            noise[(pol, L)] = mad / sd0
        zb[~ok] = -np.inf
        zs[pol] = np.where(np.isfinite(zb), zb, -50.0).astype(np.float32)
    back = {p: _shear(z, -k, -off, H, -50.0) for p, z in zs.items()}
    # the statistic at column j is centred between j and j+1 along the line: half a column, ignored
    return back, noise


def _z_maps(img, scales, lengths, pols, clip, n_dir):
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
        for kk in range(n_dir):
            th = math.pi * kk / n_dir                  # rows down: clockwise on the screen from +col
            sn, cs = math.sin(th), math.cos(th)
            if abs(cs) >= abs(sn):
                res, nz = _one_direction(g, sn / cs, abs(cs), dpx, Ls, clip, pols)
            else:
                res, nz = _one_direction(gT, cs / sn, abs(sn), dpx, Ls, clip, pols)
                res = {p: np.ascontiguousarray(z.T) for p, z in res.items()}
            for p in pols:
                z = res[p]
                if step == 2:
                    z = np.repeat(np.repeat(z, 2, 0), 2, 1)[:H, :W]
                np.maximum(best[p], z, out=best[p])
                key = (p, max(Ls))
                if key in nz:
                    noise[p][kk] = max(noise[p][kk], nz[key])
    return best, noise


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


def _tail(znull, target, t0=3.0):
    """Threshold where the regions of *znull* fall to *target*, and (a, b) of log N = a + b t.

    The regions of ``z > t0`` are labelled once; N(t) is the number of them (3 px or more) that reach above t."""
    lab, n = _label8(znull > t0)
    if n:
        peak = np.full(n + 1, -np.inf)
        np.maximum.at(peak, lab.ravel(), znull.ravel())
        size = np.bincount(lab.ravel(), minlength=n + 1)
        pk = np.sort(peak[1:][size[1:] >= _MIN_PX])
    else:
        pk = np.zeros(0)
    ts = np.arange(t0, 30.0, 0.125)
    ns = pk.size - np.searchsorted(pk, ts, side="right")
    use = (ns >= 2) & (ns <= 200)
    fitted = bool(use.sum() >= 3)
    if fitted:
        b, a = np.polyfit(ts[use], np.log(ns[use].astype(float)), 1)
    elif (ns >= 1).any():
        j = int(np.flatnonzero(ns >= 1)[-1])
        a, b = math.log(ns[j]) + 3.0 * ts[j], -3.0
    else:
        a, b = math.log(1.0) + 3.0 * t0, -3.0       # nothing above t0: the steepest usual tail
    b = min(float(b), -0.5)
    return max((math.log(target) - a) / b, t0), (float(a), float(b)), fitted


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
    return {"label": int(idx), "polarity": pol, "center_rc_px": (float(ctr[0]), float(ctr[1])),
            "length_px": length, "angle_deg": ang, "depth_px": depth, "width_px": width, "contrast": contrast,
            "area_px": int(m.sum()), "score_z": zp, "expected_false": expected,
            "confidence": math.exp(-expected), "note": note}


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
def scratch_regions(image, false_per_image=0.1, *, polarity="dark", widths_px=(1.0, 3.0),
                    lengths_px=(16, 32, 64), background_px=8.0, n_directions=None, clip=2.5):
    """Thin dark (or light) lines -- scratches, cracks, fibres -- as regions; the threshold comes from
    *false_per_image*.

    Parameters
    ----------
    image : 2-D array of gray levels (finite).
    false_per_image : the false regions accepted in this image (estimated from the opposite polarity), > 0.
    polarity : ``"dark"``, ``"light"`` or ``"both"``. With ``"both"`` the threshold is estimated from the polarity
        with fewer regions and the same threshold is used for both, each allowed half the false regions.
    widths_px : the line widths looked for; each gives a smoothing scale ``max(0.7, w / 2)``.
    lengths_px : the line lengths summed over (the shortest line found is about the shortest length).
    background_px : sigma of the Gaussian whose result is taken as the background (lighting, shading).
    n_directions : directions over 180 degrees; default ``max(8, round(max(lengths_px) / 2))``.
    clip : cap of one pixel's valley contrast, in robust sigmas.

    Returns a dict:

    * ``labels``: int32 image, 0 = nothing, 1..n = the regions in ``regions``;
    * ``regions``: list of dicts with ``label``, ``polarity``, ``center_rc_px``, ``length_px`` (extent along the
      main axis), ``angle_deg``, ``depth_px`` (contrast x width, gray levels x px, read across the line),
      ``width_px`` and ``contrast`` (NaN under 3.5 px), ``area_px``, ``score_z``, ``expected_false`` (false
      regions per image expected at this score or more), ``confidence`` (``exp(-expected_false)``) and ``note``;
    * ``score_z``: float32 image of the largest z (of the polarity asked; ``"both"``: the larger of the two);
    * ``threshold_z``: the threshold chosen;
    * ``notes``: list of strings (streaks along one direction, few regions in the estimate);
    * ``checked``: what was looked at.
    """
    op = "scratch_regions"
    a = np.asarray(image)
    if a.ndim != 2 or a.size == 0 or not np.issubdtype(a.dtype, np.number):
        raise ValueError("%s: image must be a 2-D numeric array (got shape %r)" % (op, getattr(a, "shape", None)))
    a = a.astype(np.float32)
    if not np.all(np.isfinite(a)):
        raise ValueError("%s: image has NaN or infinite values" % op)
    try:
        fpi = float(false_per_image)
    except (TypeError, ValueError):
        raise ValueError("%s: false_per_image must be a number (got %r)" % (op, false_per_image)) from None
    if not (math.isfinite(fpi) and fpi > 0):
        raise ValueError("%s: false_per_image must be finite and > 0 (got %r)" % (op, false_per_image))
    if polarity not in ("dark", "light", "both"):
        raise ValueError("%s: polarity must be 'dark', 'light' or 'both' (got %r)" % (op, polarity))
    widths = [float(w) for w in np.atleast_1d(widths_px)]
    lengths = sorted({int(round(float(L))) for L in np.atleast_1d(lengths_px)})
    if not widths or not all(math.isfinite(w) and w > 0 for w in widths):
        raise ValueError("%s: widths_px must be positive numbers (got %r)" % (op, widths_px))
    if not lengths or lengths[0] < 4:
        raise ValueError("%s: lengths_px must be numbers of at least 4 (got %r)" % (op, lengths_px))
    bg = float(background_px)
    if not (math.isfinite(bg) and bg > 0):
        raise ValueError("%s: background_px must be finite and > 0 (got %r)" % (op, background_px))
    H, W = a.shape
    if min(H, W) < max(2 * lengths[0], int(math.ceil(3 * bg)) + 2):
        raise ValueError("%s: image %dx%d is too small for lengths_px %d and background_px %g"
                         % (op, H, W, lengths[0], bg))
    nd = int(n_directions) if n_directions is not None else max(8, int(round(lengths[-1] / 2.0)))
    if nd < 4:
        raise ValueError("%s: n_directions must be >= 4 (got %r)" % (op, n_directions))
    clip = float(clip)
    if not (math.isfinite(clip) and clip > 0):
        raise ValueError("%s: clip must be finite and > 0 (got %r)" % (op, clip))

    flat = a - _sep(a, bg, odd=True)
    scales = sorted({max(0.7, 0.5 * w) for w in widths})
    zmaps, noise = _z_maps(flat, scales, lengths, ("dark", "light"), clip, nd)
    notes = []
    if polarity == "both":
        counts = {p: int(_hysteresis(zmaps[p], 4.0)[1].sum()) for p in ("dark", "light")}
        null = min(counts, key=counts.get)
        t, ab, fitted = _tail(zmaps[null], 0.5 * fpi)
        look = ("dark", "light")
    else:
        null = "light" if polarity == "dark" else "dark"
        t, ab, fitted = _tail(zmaps[null], fpi)
        look = (polarity,)
    labels = np.zeros((H, W), np.int32)
    regions = []
    smooth = _sep(flat, scales[0], odd=False)
    for pol in look:
        lab, keep, _ = _hysteresis(zmaps[pol], t)
        sgn = 1.0 if pol == "dark" else -1.0
        for idx in np.flatnonzero(keep):
            reg = _region_props(lab, idx, flat, smooth, sgn, zmaps[pol], ab, pol)
            new = len(regions) + 1
            labels[(lab == idx) & (labels == 0)] = new
            reg["label"] = new
            regions.append(reg)
    st = _streak_note(flat, noise[look[0]], nd)
    if st is not None:
        coh, ang, fac = st
        notes.append("the background has streaks at %.0f deg (coherence %.2f): a scratch along them needs about "
                     "%.1f times the depth of one across them to reach the same score; none found along them does "
                     "not mean none is there" % (ang, coh, fac))
    if not fitted:
        notes.append("the %s lines gave too few regions to fit their tail; the threshold uses a slope of -3 per z "
                     "and may be off" % null)
    zshow = zmaps[look[0]] if len(look) == 1 else np.maximum(zmaps["dark"], zmaps["light"])
    checked = ["%d directions, scales %s px, lengths %s px, background %g px"
               % (nd, ", ".join("%g" % s for s in scales), ", ".join(str(L) for L in lengths), bg),
               "threshold from the %s lines: log N = %.2f %+.2f z, N = %g at z = %.2f" % (null, ab[0], ab[1], fpi, t)]
    return {"labels": labels, "regions": regions, "score_z": zshow, "threshold_z": float(t), "notes": notes,
            "checked": checked}
