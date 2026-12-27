"""Line defects -- scratches, cracks, fibres -- taken out of an anomaly map and measured again in the image.

``line_defects(image, ...)`` finds regions in a score map, keeps those shaped like lines and measures each one in the
image itself: its two ends, length, width, angle, contrast, how straight it is and how much of it is unbroken, each
with an error bar. Three ways to get the map:

* ``score_map=`` and ``threshold=``: any map where higher is more anomalous (``patchdist_score``,
  ``patchbank_score`` or another); the regions are the 8-connected parts above the threshold.
* ``reference=``: 3 or more good images (or ``line_reference(images)``, learnt once; 16 is a good number). Two maps
  are made and joined: the patch anomaly map of ``patchdist_fit(pool="global", stride=2)`` and the line score of
  ``scratches`` on the image whitened by the good images' spectrum. The line score finds what the patch map misses:
  scratches along the streaks of the background and lines on a grainy cast skin; the patch map finds what the line
  score misses: short or broken marks on turned and milled parts. Each map becomes ``-log`` of the false regions
  per image expected at that score (its own tail, from good images left out), the two are joined by their maximum
  and the joined map is counted again on the good images left out, so the threshold gives ``false_per_image`` for
  the two maps together, not twice that.
* neither: the line score alone, with the opposite polarity of the image as the null (``scratches.scratch_regions``).

The map smooths a line (the patch map over a patch, the line score over a section), so a region's own extent reads
0.7 to 0.95 of the line's length; the image is read again along and across each region. Along the main axis, one
profile across the line per pixel step (bilinear, 0.5 px apart, the background is the median of the profile's two
outer parts, so shading and a slope do not count); the line is present at a step where the deepest point of the
profile is more than a quarter of the median depth over the region (a scratch thins out at its ends; a quarter keeps
most of the thin part) and above the noise floor: the same deepest-point statistic taken on the profile's outer parts,
its median plus 4 robust sigmas. The ends are the outermost
present steps of the run that holds the region, bridging gaps of up to 3 px (or a tenth of the length) onto pieces of
3 steps or more whose mean depth is at least half the median; each end's error is half the distance between where
the depth crosses three quarters and a quarter
of the median there, plus half a step, and at least 1.5 px (the 1 px steps, and a blurred end reads about 1 px long
at a quarter depth). The width is the
full width at half depth of the mean profile (the profiles shifted onto the tracked centre), with the spread over
5 pieces of the line as its error; it includes the optical blur (a 3 px line reads about 3.5 px at a blur of
0.7 px) and is NaN under 2 px. ``straightness_px`` is the RMS distance of the tracked centre from the fitted line,
``continuity`` the share of steps between the ends where the line is present and ``gaps`` the number of breaks of
2 px or more.

A region is a line when it is at least ``min_length_px`` long and 3 times as long as it is wide (both as read
again); other regions go to ``other_regions`` (a spot, a pit, a stain), with their centre, size and score.
``region=`` limits where lines are looked for (a part's outline is a line too); ``false_per_image`` is then for
the part inside. Lines wider than about 5 px (an opened crack) are measured up to ``max_width_px`` (default 24)
across; with the line score they are found only when ``widths_px`` reaches their width.

Angles are counter-clockwise from the +column axis in degrees, in [0, 180); coordinates are (row, col) with the pixel
centre at the integer.
"""
from __future__ import annotations

import math

import numpy as np

import scratches as _sc

_GAP_PX = 3              # gaps bridged between pieces of one line (and a tenth of its length)
_LOW_S = 3.0             # hysteresis on the joined map: regions above t - 3 (20 times the expected count) reaching t
_PD_STRIDE = 2


def _as_image(a, op, name):
    return _sc._as_image(a, op, name)


def _pd_stride(n, H, W):
    """2, or the next power of two whose features of n images fit patchdist_fit's memory guard."""
    s = _PD_STRIDE
    while n * math.ceil(H / s) * math.ceil(W / s) * 64 > (1 << 26):
        s *= 2
    return s


def _pd_map(img, model):
    import anomaly_patch                                                  # noqa: PLC0415
    return anomaly_patch.patchdist_score(img, model)["map"]


def _pd_learn(stack, stride, folds):
    """The patch model of all good images and the map of each good image under a model of the others (folds),
    with the patch features of every image computed once (``patchdist_fit(pool="global")`` would compute them again
    for every fold). Returns (model, held maps); the model is the dict ``patchdist_fit`` returns."""
    import anomaly_patch as ap                                            # noqa: PLC0415
    op = "patchdist_fit"
    st = ap._images(stack, "stack", op, min_n=2)
    spec = ap._spec(8, stride, (1.0, 2.0, 4.0), ("gradient", "gabor", "lbp"), 4, op)
    feats, names = ap._stack_features(st, spec)
    if feats.size > ap._MAX_FEATURES:
        raise ValueError("line_reference: %d feature values (> %d); use fewer or smaller good images"
                         % (feats.size, ap._MAX_FEATURES))
    n, gh, gw, d = feats.shape

    def fit(sel):
        mean, prec, lam = ap._gauss_fit(feats[sel].reshape(-1, 1, 1, d), "auto", 1e-6, op)
        return mean[0, 0], prec[0, 0], float(lam[0, 0])

    held = [None] * n
    for f in range(folds):
        out = np.arange(f, n, folds)
        mean, prec, _ = fit(np.setdiff1d(np.arange(n), out))
        for i in out:
            x = feats[i] - mean
            grid = np.sqrt(np.maximum(np.einsum("ijd,de,ije->ij", x, prec, x), 0.0))
            held[i] = ap._upsample_smooth(grid, st.shape[1:3], spec, 4.0)
    mean, prec, lam = fit(np.arange(n))
    model = {"kind": "patchdist", "mean": np.broadcast_to(mean, (gh, gw, d)),
             "precision": np.broadcast_to(prec, (gh, gw, d, d)), "shrinkage_map": np.broadcast_to(lam, (gh, gw)),
             "pool": "global", "shrinkage_mean": lam, "shrinkage": "auto", "n_train": int(n), "dim": int(d),
             "dims": np.arange(d), "names": list(names), "grid": (gh, gw), "image_shape": tuple(st.shape[1:3]),
             "colour": False, "patch": spec["patch"], "stride": spec["stride"], "scales": spec["scales"],
             "groups": spec["groups"], "n_orient": spec["n_orient"]}
    return model, held


def _line_maps(flat, gain, st):
    """The line score (z) of the whitened image, per polarity."""
    return _sc._z_maps(_sc._whiten(flat, gain), st["scales"], st["lengths"], ("dark", "light"), st["segments"],
                       st["kth"], st["n_directions"])[0]


def _logn(z, ab):
    """-log of the regions per image expected at score z, from the tail log N = a + b z."""
    return -(ab[0] + ab[1] * z)


def _joined(zpd, zl, ref, pol):
    sl = zl["dark"] if pol == "dark" else (zl["light"] if pol == "light" else np.maximum(zl["dark"], zl["light"]))
    return np.maximum(_logn(zpd, ref["ab_patch"]), _logn(sl, ref["ab_line"][pol])).astype(np.float32)


def _curve_s(maps, t0=-2.0, dt=0.1):
    top = max(float(m.max()) for m in maps)
    ts, ns = [], []
    t = t0
    while t <= max(top, t0) + dt:
        n = sum(int(_hyst(m, t)[1].sum()) for m in maps)
        ts.append(t)
        ns.append(n)
        if n == 0:
            break
        t += dt
    return np.array(ts), np.array(ns, float), len(maps)


def _hyst(s, t):
    lab, n = _sc._label8(s > t - _LOW_S)
    if n == 0:
        return lab, np.zeros(1, bool), np.zeros(1)
    peak = np.full(n + 1, -np.inf)
    np.maximum.at(peak, lab.ravel(), s.ravel())
    size = np.bincount(lab.ravel(), minlength=n + 1)
    keep = (peak > t) & (size >= _sc._MIN_PX)
    keep[0] = False
    return lab, keep, peak


def line_reference(images, *, widths_px=(1.0, 3.0), lengths_px=(16, 32, 64), background_px=8.0, n_directions=None,
                   segments=4, kth=None):
    """Learn from good images once, for ``line_defects(..., reference=)`` -> dict.

    ``images``: 3 or more good images (a list or an array (N, H, W); 16 is a good number), of one size and setup.
    Keeps the patch distribution (``patchdist_fit(pool="global", stride=2)``, the step doubled until the images fit
    its memory guard), the whitening gain of the line score, the tail of each map and the count of the joined map,
    all from good images left out (4 folds for the patch map, one image at a time for the whitening). The settings
    of the line score are kept with it; ``line_defects`` refuses other ones.
    """
    op = "line_reference"
    r = np.asarray(images)
    refs = [_as_image(x, op, "image") for x in ([r] if r.ndim == 2 else list(r))]
    if len(refs) < 3:
        raise ValueError("%s: give 3 or more good images (got %d): the threshold is counted on good images left out "
                         "of the fit" % (op, len(refs)))
    if any(x.shape != refs[0].shape for x in refs):
        raise ValueError("%s: the images must all have one shape" % op)
    st = _sc._settings(op, widths_px, lengths_px, background_px, n_directions, segments, kth)
    H, W = refs[0].shape
    if min(H, W) < max(2 * st["lengths"][0], int(math.ceil(3 * st["background_px"])) + 2):
        raise ValueError("%s: images %dx%d are too small for lengths_px %d and background_px %g"
                         % (op, H, W, st["lengths"][0], st["background_px"]))
    n = len(refs)
    stack = np.stack(refs)
    stride = _pd_stride(n, H, W)
    model, pd_held = _pd_learn(stack, stride, min(n, 4))
    allpd = np.stack(pd_held)
    centre = float(np.median(allpd))
    scale = float(1.4826 * np.median(np.abs(allpd - centre))) or 1.0
    zpd = [(m - centre) / scale for m in pd_held]
    flats = [x - _sc._sep(x, st["background_px"], odd=True) for x in refs]
    pw = [_sc._power(f) for f in flats]
    gain = _sc._whitener(pw)
    zl = [_line_maps(f, _sc._whitener(pw[:i] + pw[i + 1:]), st) for i, f in enumerate(flats)]
    ab_patch = _sc._tail_from(*_sc._curve(zpd), 0.1)[1]
    both = [np.maximum(z["dark"], z["light"]) for z in zl]
    ab_line = {"dark": _sc._tail_from(*_sc._curve([z["dark"] for z in zl]), 0.1)[1],
               "light": _sc._tail_from(*_sc._curve([z["light"] for z in zl]), 0.1)[1],
               "both": _sc._tail_from(*_sc._curve(both), 0.1)[1]}
    ref = {"kind": "line_reference", "shape": (H, W), "model": model, "centre": centre,
           "scale": scale, "gain": gain, "ab_patch": ab_patch, "ab_line": ab_line, "n_images": n, "settings": st}
    ref["curves"] = {p: _curve_s([_joined(zpd[i], zl[i], ref, p) for i in range(n)])
                     for p in ("dark", "light", "both")}
    return ref


def _bilinear(img, r, c):
    H, W = img.shape
    r = np.clip(r, 0.0, H - 1.000001)
    c = np.clip(c, 0.0, W - 1.000001)
    r0 = np.floor(r).astype(np.int64)
    c0 = np.floor(c).astype(np.int64)
    fr, fc = r - r0, c - c0
    return ((1 - fr) * ((1 - fc) * img[r0, c0] + fc * img[r0, c0 + 1])
            + fr * ((1 - fc) * img[r0 + 1, c0] + fc * img[r0 + 1, c0 + 1]))


def _fwhm(p, dx):
    """Full width at half of the peak of profile *p* (sampled every *dx*), around its peak; NaN if it does not fall
    to half on both sides."""
    i = int(np.argmax(p))
    h = 0.5 * p[i]
    if not (h > 0):
        return float("nan")
    lo = i
    while lo > 0 and p[lo] > h:
        lo -= 1
    hi = i
    while hi < p.size - 1 and p[hi] > h:
        hi += 1
    if p[lo] > h or p[hi] > h:
        return float("nan")
    xl = lo + (h - p[lo]) / (p[lo + 1] - p[lo])
    xh = hi - (h - p[hi]) / (p[hi - 1] - p[hi])
    return float((xh - xl) * dx)


def _measure(img, mask, sgn, min_len, max_w, find=None, half=None):
    """Read a line again in *img* (smoothed): ends, length, width, angle, contrast, straightness, continuity.
    *find* (the same image whitened, when good images are given) is where the line is followed and its ends are
    found: whitening takes out the background's own lines; the width and the contrast are read in *img*."""
    H, W = img.shape
    rr, cc = np.nonzero(mask)
    pts = np.stack([rr, cc], 1).astype(np.float64)
    ctr = pts.mean(0)
    cov = np.cov((pts - ctr).T) if len(pts) > 2 else np.eye(2)
    w_, v_ = np.linalg.eigh(cov)
    u = v_[:, 1]                                        # along (row, col)
    nrm = np.array([-u[1], u[0]])                       # across
    proj = (pts - ctr) @ u
    across = (pts - ctr) @ nrm
    t0, t1 = float(proj.min()), float(proj.max())
    if half is None:
        half_w = max(6.0, min(float(max_w), 2.0 * float(across.max() - across.min() + 1.0)))
    else:
        half_w = float(half)
    ext = max(8.0, 0.25 * (t1 - t0))      # a map shortens a line to 0.7 .. 0.95 of it: a quarter more each way
    ts = np.arange(math.floor(t0 - ext), math.ceil(t1 + ext) + 1, 1.0)
    ds = np.arange(-half_w, half_w + 0.25, 0.5)
    R = ctr[0] + ts[:, None] * u[0] + ds[None, :] * nrm[0]
    C = ctr[1] + ts[:, None] * u[1] + ds[None, :] * nrm[1]
    inimg = (R >= 0) & (R <= H - 1) & (C >= 0) & (C <= W - 1)
    rows_ok = inimg.all(1)
    outer = np.abs(ds) >= half_w - 2.5

    Xo = np.stack([np.ones(int(outer.sum())), ds[outer]], 1)
    proj_o = np.linalg.pinv(Xo)                          # a straight background across the profile, per step

    def depth_of(im):
        P = sgn * _bilinear(im, R, C)
        coef = P[:, outer] @ proj_o.T                    # (steps, 2): level and slope of the outer parts
        return (coef[:, :1] + coef[:, 1:] * ds[None, :]) - P        # positive inside a line of this polarity

    Dimg = depth_of(img)
    D = Dimg if find is None else depth_of(find)
    noise = float(1.4826 * np.median(np.abs(D[:, outer] - np.median(D[:, outer]))) + 1e-12)
    inner = np.abs(ds) <= max(2.0, 0.5 * half_w)
    Di = np.where(inner[None, :], D, -np.inf)
    k = np.argmax(Di, axis=1)
    depth = D[np.arange(ts.size), k]
    # sub-sample centre by a parabola through the deepest sample and its neighbours
    kk = np.clip(k, 1, ds.size - 2)
    y0, y1, y2 = D[np.arange(ts.size), kk - 1], D[np.arange(ts.size), kk], D[np.arange(ts.size), kk + 1]
    den = y0 - 2 * y1 + y2
    off = np.where(np.abs(den) > 1e-12, 0.5 * (y0 - y2) / np.where(np.abs(den) > 1e-12, den, 1.0), 0.0)
    centre = ds[kk] + np.clip(off, -1.0, 1.0) * 0.5
    core = (ts >= t0) & (ts <= t1) & rows_ok
    if not core.any():
        core = rows_ok
    # presence: the mean depth within 1 px of the centre (a running median of the deepest points), not the deepest
    # point itself, which noise alone lifts to about 2 sigmas
    cs_ = np.array([np.median(centre[max(0, j - 4):j + 5]) for j in range(ts.size)])
    near = np.abs(ds[None, :] - cs_[:, None]) <= 1.0
    dmean = np.sum(np.where(near, D, 0.0), 1) / np.maximum(near.sum(1), 1)
    med = float(np.median(dmean[core])) if core.any() else 0.0
    # the same statistic on the profile's outer parts sets the noise floor
    k_out = max(1, int(near.sum(1).max()))
    o_idx = np.flatnonzero(outer)
    bgm = D[:, o_idx[:k_out]].mean(1) if o_idx.size >= k_out else np.zeros(ts.size)
    bm = float(np.median(bgm[rows_ok])) if rows_ok.any() else 0.0
    floor = bm + 4.0 * 1.4826 * float(np.median(np.abs(bgm[rows_ok] - bm))) if rows_ok.any() else 0.0
    present = rows_ok & (dmean > max(0.25 * med, floor))
    depth = dmean
    if not present[core].any():
        return None
    # the run of present steps that holds the region, gaps bridged
    gap = max(_GAP_PX, int(0.1 * (t1 - t0)))
    idx = np.flatnonzero(present)
    pieces = np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1)      # unbroken runs of present steps
    inc = [bool((core[p]).any()) for p in pieces]
    if not any(inc):
        return None
    # start from the longest piece over the region, then grow outward: a map's region is wider than the line, so
    # being over the region does not make a piece part of the line
    lo = hi = max((i for i in range(len(pieces)) if inc[i]), key=lambda i: pieces[i].size)
    # grow outward over gaps of up to *gap* px, onto pieces of 3 steps or more (a noise spike is not a line)
    def solid(p):
        return p.size >= 3 and float(np.mean(depth[p])) >= 0.5 * med

    while lo > 0 and pieces[lo][0] - pieces[lo - 1][-1] - 1 <= gap and solid(pieces[lo - 1]):
        lo -= 1
    while hi < len(pieces) - 1 and pieces[hi + 1][0] - pieces[hi][-1] - 1 <= gap and solid(pieces[hi + 1]):
        hi += 1
    a, b = int(pieces[lo][0]), int(pieces[hi][-1])
    length = float(ts[b] - ts[a] + 1.0)
    seg = present[a:b + 1]
    continuity = float(seg.mean())
    brk = np.flatnonzero(np.diff(np.concatenate([[1], seg.astype(int), [1]])) != 0)
    gaps = int(sum(1 for s0, s1 in zip(brk[::2], brk[1::2]) if s1 - s0 >= 2))

    def end_err(j0, step):
        # distance between the 3/4 and 1/4 crossings of the depth near this end, halved
        q3 = q1 = None
        j = j0
        while 0 <= j < ts.size:
            if q3 is None and depth[j] < 0.75 * med:
                q3 = j
            if depth[j] < 0.25 * med:
                q1 = j
                break
            j += step
        if q3 is None or q1 is None:
            return 1.5
        return max(1.5, 0.5 * abs(ts[q1] - ts[q3]) + 0.5)

    l_err = math.hypot(end_err(a, -1), end_err(b, +1))
    on = np.arange(a, b + 1)[seg]
    tc = ts[on]
    cfit = np.polyfit(tc, centre[on], 1) if on.size >= 3 else np.array([0.0, float(np.mean(centre[on]))])
    resid = centre[on] - np.polyval(cfit, tc)
    straight = float(np.sqrt(np.mean(resid ** 2))) if on.size else float("nan")
    slope = float(cfit[0])
    if on.size >= 4:
        sxx = float(np.sum((tc - tc.mean()) ** 2))
        s_err = float(np.sqrt(np.sum(resid ** 2) / max(on.size - 2, 1) / max(sxx, 1e-12)))
    else:
        s_err = float("nan")
    # the profiles moved onto the tracked centre, then their mean
    shift = np.round(centre[on] / 0.5).astype(int)
    prof = np.stack([np.roll(Dimg[j], -s) for j, s in zip(on, shift)])
    meanp = prof.mean(0)
    width = _fwhm(meanp, 0.5)
    parts = np.array_split(np.arange(on.size), 5) if on.size >= 10 else []
    wp = [_fwhm(prof[p].mean(0), 0.5) for p in parts if p.size]
    wp = [x for x in wp if np.isfinite(x)]
    w_err = float(np.std(wp) / math.sqrt(len(wp))) if len(wp) >= 2 else float("nan")
    contrast = float(np.max(meanp))
    body = np.abs(ds) < half_w - 2.5
    depth_px = float(np.sum(meanp[body]) * 0.5)                  # gray levels x px: contrast times width
    dp = [float(np.sum(prof[p][:, body].mean(0)) * 0.5) for p in parts if p.size]
    d_err = float(np.std(dp) / math.sqrt(len(dp))) if len(dp) >= 2 else float("nan")
    cdep = Dimg[on, np.clip(np.round((centre[on] + half_w) / 0.5).astype(int), 0, ds.size - 1)]
    c_err = float(np.std(cdep) / math.sqrt(on.size)) if on.size else float("nan")
    if not (width >= 2.0):
        width, w_err = float("nan"), float("nan")
    # the fitted centre line tilts the axis by atan(slope) toward the normal
    dirv = u + slope * nrm
    dirv /= np.linalg.norm(dirv)
    ang = math.degrees(math.atan2(-dirv[0], dirv[1])) % 180.0
    ang_err = math.degrees(s_err / (1 + slope * slope)) if np.isfinite(s_err) else float("nan")

    def point(j):
        q = ctr + ts[j] * u + np.polyval(cfit, ts[j]) * nrm
        return (float(q[0]), float(q[1]))

    return {"ends_rc_px": (point(a), point(b)), "length_px": length, "length_err_px": l_err,
            "width_px": width, "width_err_px": w_err, "depth_px": depth_px, "depth_err_px": d_err,
            "angle_deg": ang, "angle_err_deg": ang_err,
            "contrast": contrast, "contrast_err": c_err, "straightness_px": straight, "continuity": continuity,
            "gaps": gaps, "noise": noise, "read_on": "image", "half_window": half_w, "map_len": t1 - t0 + 1.0,
            "is_line": bool(length >= min_len and (not np.isfinite(width) or length >= 3.0 * width))}


def _from_map(mask, min_len):
    """When the image does not show the line apart from its background (a scratch along the streaks without good
    images), the region of the map itself: its extent along and across its main axis."""
    rr, cc = np.nonzero(mask)
    pts = np.stack([rr, cc], 1).astype(np.float64)
    if len(pts) < 3:
        return None
    ctr = pts.mean(0)
    w_, v_ = np.linalg.eigh(np.cov((pts - ctr).T))
    u = v_[:, 1]
    pr = (pts - ctr) @ u
    ac = (pts - ctr) @ v_[:, 0]
    length = float(pr.max() - pr.min() + 1.0)
    width = float(ac.max() - ac.min() + 1.0)
    ang = math.degrees(math.atan2(-u[0], u[1])) % 180.0
    nan = float("nan")
    return {"ends_rc_px": (tuple(map(float, ctr + pr.min() * u)), tuple(map(float, ctr + pr.max() * u))),
            "length_px": length, "length_err_px": 0.3 * length / 0.85 * 0.5, "width_px": nan, "width_err_px": nan,
            "depth_px": nan, "depth_err_px": nan,
            "angle_deg": ang, "angle_err_deg": nan, "contrast": nan, "contrast_err": nan, "straightness_px": nan,
            "continuity": nan, "gaps": -1, "noise": nan, "read_on": "map", "half_window": nan, "map_len": length,
            "is_line": bool(length >= min_len and length >= 3.0 * width)}


def line_defects(image, false_per_image=0.1, *, score_map=None, threshold=None, reference=None, polarity="both",
                 region=None, min_length_px=None, max_width_px=24.0, widths_px=(1.0, 3.0), lengths_px=(16, 32, 64),
                 background_px=8.0, n_directions=None, segments=4, kth=None):
    """Line defects in *image*, measured in the image -> dict (see the module text).

    Parameters
    ----------
    image : 2-D gray image (finite).
    false_per_image : false regions accepted per image like this one, > 0 (with ``reference`` or neither).
    score_map, threshold : a map of the image's shape (higher = more anomalous) and the threshold to cut it at;
        the regions are its 8-connected parts above it (3 px or more). Give both or neither.
    reference : 3 or more good images, or ``line_reference`` of them.
    polarity : ``"dark"``, ``"light"`` or ``"both"``: which lines to keep (a region's polarity is the sign of the
        smoothed image minus its background in the region).
    region : boolean image of the image's shape; lines are looked for inside it only.
    min_length_px : shortest line (default the shortest of ``lengths_px``).
    max_width_px : widest line measured across (the profile spans twice this).
    widths_px, lengths_px, background_px, n_directions, segments, kth : the line score (``scratches``).

    Returns
    -------
    dict with ``lines`` (list of dicts: ``label``, ``polarity``, ``ends_rc_px``, ``length_px`` and
    ``length_err_px``, ``width_px`` and ``width_err_px`` (NaN under 2 px), ``angle_deg`` and ``angle_err_deg``,
    ``contrast`` and ``contrast_err`` (gray levels), ``straightness_px``, ``continuity``, ``gaps``, ``area_px``,
    ``score``, ``expected_false`` where the threshold was counted), ``other_regions`` (regions above the threshold
    that are not line-shaped: ``center_rc_px``, ``area_px``, ``score``, ``polarity``), ``labels`` (int32: 1..n the
    lines, 0 elsewhere), ``score`` (the map cut), ``threshold``, ``notes`` and ``checked``.
    """
    op = "line_defects"
    a = _as_image(image, op, "image")
    H, W = a.shape
    if polarity not in ("dark", "light", "both"):
        raise ValueError("%s: polarity must be 'dark', 'light' or 'both' (got %r)" % (op, polarity))
    try:
        fpi = float(false_per_image)
    except (TypeError, ValueError):
        raise ValueError("%s: false_per_image must be a number (got %r)" % (op, false_per_image)) from None
    if not (math.isfinite(fpi) and fpi > 0):
        raise ValueError("%s: false_per_image must be finite and > 0 (got %r)" % (op, false_per_image))
    if (score_map is None) != (threshold is None):
        raise ValueError("%s: give score_map and threshold together" % op)
    if score_map is not None and reference is not None:
        raise ValueError("%s: give score_map and threshold, or reference, not both" % op)
    mw = float(max_width_px)
    if not (math.isfinite(mw) and 2.0 <= mw <= 256.0):
        raise ValueError("%s: max_width_px must be in [2, 256] (got %r)" % (op, max_width_px))
    st = _sc._settings(op, widths_px, lengths_px, background_px, n_directions, segments, kth)
    min_len = float(st["lengths"][0] if min_length_px is None else min_length_px)
    if not (math.isfinite(min_len) and min_len >= 2):
        raise ValueError("%s: min_length_px must be >= 2 (got %r)" % (op, min_length_px))
    if region is None:
        inside = np.ones((H, W), bool)
    else:
        inside = np.asarray(region)
        if inside.shape != (H, W) or inside.dtype != bool:
            raise ValueError("%s: region must be a boolean image of the image's shape %s (got %s %s)"
                             % (op, (H, W), getattr(inside, "dtype", None), getattr(inside, "shape", None)))
        if not inside.any():
            raise ValueError("%s: region has no pixel" % op)
    frac = float(inside.mean())
    notes = []
    flat = a - _sc._sep(a, st["background_px"], odd=True)
    smooth = _sc._sep(flat, 0.7, odd=False)
    seen = a                                         # widths and depths are read here: nothing removed or smoothed
    smooth0 = _sc._sep(a, 0.7, odd=False)            # the line is followed here
    white = None                                     # ... or here, whitened by the good images
    expected = None
    if score_map is not None:
        m = np.asarray(score_map, dtype=np.float64)
        if m.shape != (H, W) or not np.all(np.isfinite(m)):
            raise ValueError("%s: score_map must be a finite map of the image's shape %s" % (op, (H, W)))
        t = float(threshold)
        if not math.isfinite(t):
            raise ValueError("%s: threshold must be finite (got %r)" % (op, threshold))
        s = np.where(inside, m, -np.inf)
        lab, n = _sc._label8(s > t)
        size = np.bincount(lab.ravel(), minlength=n + 1)
        keep = size >= _sc._MIN_PX
        keep[0] = False
        source = "the score map given, cut at %g" % t
    elif reference is not None:
        if not (isinstance(reference, dict) and reference.get("kind") == "line_reference"):
            reference = line_reference(reference, widths_px=widths_px, lengths_px=lengths_px,
                                       background_px=background_px, n_directions=n_directions, segments=segments,
                                       kth=kth)
        if reference["settings"] != st:
            raise ValueError("%s: the reference was learnt with other settings %r; pass the same ones or learn it "
                             "again" % (op, reference["settings"]))
        if tuple(reference["shape"]) != (H, W):
            raise ValueError("%s: the reference was learnt on images %s, not %s" % (op, reference["shape"], (H, W)))
        zpd = (_pd_map(a, reference["model"]) - reference["centre"]) / reference["scale"]
        zl = _line_maps(flat, reference["gain"], st)
        white = _sc._sep(_sc._whiten(flat, reference["gain"]), 0.7, odd=False)

        s = np.where(inside, _joined(zpd, zl, reference, polarity), -50.0).astype(np.float32)
        t, ab, fitted = _sc._tail_from(*reference["curves"][polarity], fpi / frac, t0=-2.0)
        expected = (ab[0] + math.log(frac), ab[1])
        if not fitted:
            notes.append("too few regions on the good images to fit their tail; the threshold may be off")
        if reference["model"]["stride"] > _PD_STRIDE:
            notes.append("the patch grid is every %d px, not %d: the good images were too many or too large for the "
                         "memory guard of patchdist_fit, and short faint lines are found less often"
                         % (reference["model"]["stride"], _PD_STRIDE))
        lab, keep, _ = _hyst(s, t)
        source = ("%d good images: the patch map and the whitened line score joined, counted on good images left "
                  "out" % reference["n_images"])
    else:
        # one polarity at a time, the other as its null (half the false count each with "both"); the line score
        # of both polarities is computed once
        pols = ("dark", "light") if polarity == "both" else (polarity,)
        zmaps, noise = _sc._z_maps(flat, st["scales"], st["lengths"], ("dark", "light"), st["segments"], st["kth"],
                                   st["n_directions"])
        lab = np.zeros((H, W), np.int32)
        s = np.full((H, W), -50.0, np.float32)
        ts_ = {}
        for q in ("dark", "light"):
            null = "light" if q == "dark" else "dark"
            ts_[q] = _sc._tail([zmaps[null]], fpi / len(pols))[0]
        for q in pols:
            lq, kq, _ = _sc._hysteresis(zmaps[q], ts_[q])
            ok_ = kq[lq] & inside & (lab == 0)
            lab[ok_] = lq[ok_] + int(lab.max())
            s = np.maximum(s, zmaps[q] - ts_[q])
        if max(ts_.values()) > 1.3 * min(ts_.values()):
            notes.append("the light and dark sides of this background differ (thresholds %.1f for dark lines and "
                         "%.1f for light): the opposite polarity cannot stand in for good images here, so the false "
                         "count asked may not hold; pass reference= good images" % (ts_["dark"], ts_["light"]))
        sn = _sc._streak_note(flat, noise[pols[0]], st["n_directions"])
        if sn is not None:
            notes.append("the background has streaks at %.0f deg (coherence %.2f): a line along them is found only "
                         "when it is about %.1f times stronger than one across them" % (sn[1], sn[0], sn[2]))
        ts_ = [ts_[q] for q in pols]
        n = int(lab.max())
        keep = np.zeros(n + 1, bool)
        keep[1:] = np.bincount(lab.ravel(), minlength=n + 1)[1:] > 0
        t = 0.0
        source = ("the line score of this image, threshold z %s from the opposite polarity (no good images); score "
                  "is z over that threshold" % " and ".join("%.1f" % x for x in ts_))
        if region is not None:
            notes.append("without good images the threshold is counted on the whole image, not only the region")
    labels = np.zeros((H, W), np.int32)
    lines, others = [], []
    for idx in np.flatnonzero(keep):
        mreg = lab == idx
        sc_ = float(s[mreg].max())
        rr, cc = np.nonzero(mreg)
        # a lit scratch can show light on one side and dark on the other: read it both ways when either is asked
        tries = ("dark", "light") if polarity == "both" else (polarity,)
        cr, cc_ = np.nonzero(mreg & (s >= t))
        if cr.size >= 3:
            q = np.stack([cr, cc_], 1).astype(np.float64)
            q -= q.mean(0)
            core_len = float(np.ptp(q @ np.linalg.eigh(np.cov(q.T))[1][:, 1]) + 1.0)
        else:
            core_len = float(np.ptp(rr) + 1.0)
        best = None
        for pol in tries:
            sg = 1.0 if pol == "dark" else -1.0
            mm = _measure(seen, mreg, sg, min_len, mw, find=smooth0)
            if white is not None and (mm is None or mm["length_px"] < 0.6 * core_len):
                # the image does not show the line apart from its background (a scratch along the streaks):
                # follow it in the image whitened by the good images
                mw_ = _measure(seen, mreg, sg, min_len, mw, find=white)
                if mw_ is not None and (mm is None or mw_["length_px"] > mm["length_px"]):
                    mm = mw_
                    mm["read_on"] = "whitened image"
            if mm is not None and np.isfinite(mm["width_px"]):
                # read again with the profile only as wide as the line needs: less background curvature
                hw = max(5.0, 1.5 * mm["width_px"] + 3.0)
                if hw < mm["half_window"] - 1.0:
                    m2 = _measure(seen, mreg, sg, min_len, mw, find=white if mm["read_on"] != "image" else smooth0,
                                  half=hw)
                    if m2 is not None:
                        m2["read_on"] = mm["read_on"]
                    if m2 is not None and np.isfinite(m2["width_px"]):
                        mm = m2
            if mm is not None:
                mm.pop("half_window", None)
                mm.pop("map_len", None)
                key = (mm["is_line"], mm["length_px"] * max(mm["contrast"], 0.0))
                if best is None or key > best[0]:
                    best = (key, pol, mm)
        if best is not None:
            pol, meas = best[1], best[2]
        else:
            pol = "dark" if float(np.mean(smooth[mreg])) <= 0 else "light"
            meas = _from_map(mreg, min_len) if (polarity == "both" or pol == polarity) else None
        if meas is None or not meas.pop("is_line"):
            others.append({"center_rc_px": (float(rr.mean()), float(cc.mean())), "area_px": int(mreg.sum()),
                           "score": sc_, "polarity": pol})
            continue
        meas.pop("noise")
        new = len(lines) + 1
        labels[mreg & (labels == 0)] = new
        meas.update({"label": new, "polarity": pol, "area_px": int(mreg.sum()), "score": sc_,
                     "expected_false": (math.exp(expected[0] + expected[1] * sc_) if expected else float("nan"))})
        lines.append(meas)
    if others:
        notes.append("%d region%s above the threshold %s not line-shaped (shorter than %g px or under 3 times as "
                     "long as wide): see other_regions" % (len(others), "" if len(others) == 1 else "s",
                                                          "is" if len(others) == 1 else "are", min_len))
    checked = [source + ("" if region is None else ", inside the region (%.0f %% of the image)" % (100 * frac)),
               "lines followed in the image smoothed by 0.7 px%s, widths and depths read in the image itself, across "
               "up to %g px" % (" and whitened by the good images" if reference is not None else "", mw)]
    return {"lines": lines, "other_regions": others, "labels": labels, "score": s, "threshold": float(t),
            "notes": notes, "checked": checked}
