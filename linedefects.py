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
* neither: the line score alone, with the opposite polarity of the image as the null (``scratches.scratch_regions``),
  A mark or an edge on that side lifts the threshold: a clear scratch beside an edge or a scratch of the other
  brightness is then often missed, and ``unexamined`` counts the places left (about half of the photographs without a
  scratch have some too). ``search="thorough"`` leaves such marks out
  of the count, and puts round edges and bands between edges into ``other_regions``; a thin strip between two edges can
  still be reported as a line, and a scratch on or within a few px of an edge can be missed.

The map smooths a line (the patch map over a patch, the line score over a section), so a region's own extent reads
0.7 to 0.95 of the line's length, and a region can hold a scratch together with the grooves beside it, or several
lines. Each region is therefore read again in the image:

1. the strongest straight stretch over the region is found over all directions, in the image and, with good images,
   in the image whitened by their spectrum, where the background's own streaks are gone;
2. the line is followed from there with one profile across it per pixel step (0.5 px apart, the background is the
   straight line through the profile's two outer parts, so shading and a slope do not count) and the profiles are
   taken again around the path followed;
3. the line is taken out and the rest of the region searched again, so lines that cross or run side by side are
   separate lines. Pieces that meet end to end (turning by 60 degrees or less) are read as one bent line.

The line is present at a step where the mean depth within 1 px of its centre is more than a quarter of the median
depth (a scratch thins out at its ends) and above the noise floor (the same mean on the outer parts, its median plus 4
robust sigmas); with good images it must show in the whitened image there too, so a scratch does not run on along a
groove. Gaps of up to 3 px (or a tenth of the length) are bridged onto pieces that are no shorter than the gap. The
error of an end is half the distance between where the depth crosses three quarters and a quarter of the median, plus
half a step, and at least 1.5 px. The width is the full width at half depth of the mean profile; it includes the
optical blur (a 3 px line reads about 3.2 px at a blur of 0.7 px) and is NaN under 2 px. Its error is the spread over
5 pieces of the line with 0.25 px for the sampling and what the blur may have added, judged from the flanks of the
profile; that of the depth the spread with 4 % for the background. ``contrast`` is the peak of the mean profile; its
error holds what the blur may have taken off. Under 2 px the peak says little about the contrast: ``contrast_err`` is
NaN, ``depth_px`` stays good. The peak reads 35 % low at a width of 1 px and 8 % at 2 px, because a pixel averages.
``search="thorough"`` puts that back (the peak is then ``contrast_peak``), so ``contrast`` does not fall with the width.
There ``contrast_resolved`` is False under 2 px, or where a blur may have taken off more than a fifth: the width is then
an estimate from the depth over the peak (``width_est_px``). Under 1 px width and contrast cannot be told apart:
``contrast`` is that of a line 1 px wide with the same depth, half the true one for a line 0.5 px wide. ``ends_err_px`` is the error of each end, along and across together.

What the error bars promise: for a line without "not settled" in its note, on a ground like the one measured below, the
true value lies within one bar in 68 % of the cases or more and within two bars in 95 % or more. Measured on 180 drawn
straight lines (1.5 to 20 px wide, 25 to 150 px long, any direction, blur 0 to 1.2 px, contrast 5 to 15 times the noise,
on plain, blotchy and unevenly lit grounds). It does not hold on the textured grounds listed at the end.

The centre of a mark 5 px wide or more is the middle between its two edges, and two lines beside each other are kept as
two only when the image comes back toward the ground between them; a wide mark is one line. A line must have two sides:
where the raw image returns to the ground on one side only, what was found is the edge between two gray levels (a part's
step), and the region goes to ``other_regions`` with that ``reason``. Dark and light lines that cross are both read, and
so are a dark and a light line side by side with 2 px or more of the ground to be seen between them, when the weaker has
0.35 or more of the other's contrast. Each is measured without the other, also when ``polarity`` asks for one of them
only. A light rim that touches a dark line (or the other way round) is not a line of its own, nor is a line of the other
polarity with less than 0.15 of its contrast in the same region of the map. Such a rim is taken off ``depth_px``: with a
rim of 0.46 to 0.87 of the line's contrast the depth read was 0.41 to 0.96 of the line's own, outside its error bar in 54
of 60 drawn lines.
``length_px`` is the distance between the ends (of a bent line too); ``straightness_px`` is the RMS distance of the
centre from the fitted line, ``continuity`` the share of steps between the ends where the line is present and ``gaps``
the number of breaks of 2 px or more.

``read_on`` says where the line was followed ("image", "whitened image", or "map" when the image shows no line and
the extent is the region's own). ``note`` starts with "not settled" when the image does not decide which line was
found: it runs along the streaks of the good images and is not clearly stronger, another direction is nearly as
strong, or the path followed is not the stretch found. Do not use the length, width and angle of such a line without
looking. The note also says when an end is at the image border, when several lines came from one region, and when a
line may go on along a streak of the background, where the whitened image no longer shows it (``length_err_px`` is
then at least that stretch).

A region is a line when it is at least ``min_length_px`` long and 3 times as long as it is wide (both as read
again); other regions go to ``other_regions`` (a spot, a pit, a stain), with their centre, size and score.
``region=`` limits where lines are looked for; ``false_per_image`` is then for the part inside. A line counts only
where its centre is inside: one that goes on outside ends at the border, with a note, and one that lies outside and only
reaches in through the blur of the map is left out. Lines wider than about 5 px (an opened crack) are measured up to ``max_width_px`` (default 24)
across. With the line score they are found only when ``widths_px`` reaches their width; ``search="thorough"`` found
most lines up to about 10 px with the default ``widths_px``.

With ``search="thorough"`` and no good images (neither *reference* nor *score_map*), pictures of parts, letters or strong JPEG blocks hold many
marks that look like scratches one by one. Broad bands between edges, strokes of like width and contrast close together
and faint marks in a crowd are then not given as lines; they are in ``other_regions`` with the reason, and a note says
so first. A net of cracks or a bundle of parallel scratches can end there too, but for what the normal search finds: look at
``other_regions``, give good images, or limit ``region=``. In an image without noise one scratch can be given more than once.

Where it does not do well (drawn scratches 200 um long, 4 and 8 um wide and 0.5 to 2 um deep on simulated surfaces of
256 x 256 pixels at 2 um, 16 good images, 0.1 false regions per image asked; 120 scratches per surface from two sets):

* milling marks: 7 found; cast skin: 10; rolled sheet: 53; shot blast: 66 -- against 119 on polish and 120 across a
  hairline finish. Where no line is reported on such a surface, that does not mean there is none.
* scratches along the streaks of a hairline finish: 103 found, but what is read is often a part of the scratch (a
  quarter to three quarters of its length) or a streak beside it, and the note does not always say so. Count them; do
  not judge them by their length or angle.
* shot blast and cast skin: the length read is a fifth to a half of the scratch, and now and then the line read is a
  chain of grains, not always with a note.
* rolled sheet: on 11 of the 53 the line read lies elsewhere or at another angle, without a note.
* the length of a scratch on polish, across a hairline finish, on turning marks and on rolled sheet lies within twice
  ``length_err_px`` in 3 of 4 cases: its ends thin out into the background.
* a bowed line that turns into the direction of the streaks: 5 of 30 came out short or in pieces, mostly without a note.
* a faint scratch 5 to 14 px beside the edge of a part: in 3 of 60 it was missed or its reading ran on along the edge,
  mostly without a note.
* lines that meet end to end with a turn of 60 degrees or less are read as one bent line; the note says so. Of three
  arms that meet in a Y, two are.
* two parallel lines less than about 6 px apart (centre to centre) can be read as one.
* learning 16 good images of 1448 x 1448 takes about 3 minutes on 3 cores and 3.1 GiB, one image then 7 s. Learn once
  and keep the result of ``line_reference``.

Angles are counter-clockwise from the +column axis in degrees, in [0, 180); coordinates are (row, col) with the pixel
centre at the integer.
"""
from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor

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
    # two images at a time: the channels of one 2 Mpx image take about 1 GB
    with ThreadPoolExecutor(max_workers=min(2, _sc._workers())) as ex:
        got = list(ex.map(lambda x: ap._features_of(x, spec), st))
    feats, names = np.stack([q[0] for q in got]), got[0][1]
    del got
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
    """The line score (z) of the whitened image, per polarity, and its noise (``_z_maps``)."""
    return _sc._z_maps(_sc._whiten(flat, gain), st["scales"], st["lengths"], ("dark", "light"), st["segments"],
                       st["kth"], st["n_directions"])


def _logn(z, ab):
    """-log of the regions per image expected at score z, from the tail log N = a + b z."""
    return -(ab[0] + ab[1] * z)


def _joined(zpd, zl, ref, pol):
    sl = zl["dark"] if pol == "dark" else (zl["light"] if pol == "light" else np.maximum(zl["dark"], zl["light"]))
    return np.maximum(_logn(zpd, ref["ab_patch"]), _logn(sl, ref["ab_line"][pol])).astype(np.float32)


def _curve_s(maps, t0=-2.0, dt=0.1):
    return _sc._count_curve(maps, t0, dt, lambda t: t - _LOW_S)


def _hyst(s, t):
    t, low = s.dtype.type(t), s.dtype.type(t - _LOW_S)    # the peaks are compared as the pixels are
    lab, n = _sc._label8(s > low)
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
    """Learn from good images what the surface looks like, as the ``reference`` of ``line_defects``.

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
    with ThreadPoolExecutor(max_workers=_sc._workers(4)) as ex:
        flats = list(ex.map(lambda x: x - _sc._sep(x, st["background_px"], odd=True), refs))
    pw = [_sc._power(f) for f in flats]
    gain = _sc._whitener(pw)
    zl = [_line_maps(f, _sc._whitener(pw[:i] + pw[i + 1:]), st)[0] for i, f in enumerate(flats)]
    ab_patch = _sc._tail_from(*_sc._curve(zpd), 0.1)[1]
    both = [np.maximum(z["dark"], z["light"]) for z in zl]
    ab_line = {"dark": _sc._tail_from(*_sc._curve([z["dark"] for z in zl]), 0.1)[1],
               "light": _sc._tail_from(*_sc._curve([z["light"] for z in zl]), 0.1)[1],
               "both": _sc._tail_from(*_sc._curve(both), 0.1)[1]}
    ref = {"kind": "line_reference", "shape": (H, W), "model": model, "centre": centre,
           "scale": scale, "gain": gain, "ab_patch": ab_patch, "ab_line": ab_line, "n_images": n, "settings": st}
    ref["curves"] = {p: _curve_s([_joined(zpd[i], zl[i], ref, p) for i in range(n)])
                     for p in ("dark", "light", "both")}
    # how strong the lines of the background itself get where the map is highest, by the search that reads a region:
    # a line no stronger than that is not settled by the image
    top = []
    for i in range(n):
        s = _joined(zpd[i], zl[i], ref, "both")
        smooth = _sc._sep(flats[i], 0.7, odd=False)
        white = _sc._sep(_sc._whiten(flats[i], gain), 0.7, odd=False)
        looks = [("image", smooth) + _sigma(smooth), ("whitened image", white) + _sigma(white)]
        t = _sc._tail_from(*ref["curves"]["both"], 2.0, t0=-2.0)[0]
        lab, keep, peak = _hyst(s, t)
        zs = [(0.0, 0.0)]
        for k in sorted(np.flatnonzero(keep), key=lambda k: -peak[k])[:4]:
            rr, cc = np.nonzero(lab == k)
            for _name, im, m, sd in looks:
                for sgn in (-1.0, 1.0):
                    f = _find_line(rr.astype(float), cc.astype(float), _clipped((im[rr, cc] - m) / sd * sgn),
                                   float(st["lengths"][0]))
                    if f is not None:
                        zs.append((f[0][0], math.degrees(-f[0][1]) % 180.0))
        top.append(max(zs))
    ref["line_z"] = float(np.quantile([q[0] for q in top], 0.75))
    ref["lines"] = [(float(z), float(a)) for z, a in top]                     # strength and angle, per good image
    return ref


def _background_z(ref, angle):
    """How strong the lines of the good images are that run within 15 degrees of *angle*, when 4 of 16 good images or
    more have one there (the streaks of the background); else 0."""
    q = [z for z, a in ref.get("lines", []) if abs((a - angle + 90.0) % 180.0 - 90.0) <= 15.0 and z > 0]
    return 1.5 * max(q) if len(q) >= max(2, 0.25 * ref["n_images"]) else 0.0


def _clipped(v):
    """Sigmas, those over 8 counted for a fifth: a strong spot stays a spot in a line sum."""
    return np.clip(v, -8.0, 8.0 + 0.2 * np.maximum(v - 8.0, 0.0))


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


def _flanks(p, dx):
    """Mean distance over which profile *p* falls from 3/4 to 1/4 of its peak, on its two sides; NaN if it does not."""
    i = int(np.argmax(p))
    out = []
    for q in (p[i:], p[:i + 1][::-1]):
        x = []
        for lev in (0.75, 0.25):
            under = np.flatnonzero(q <= lev * p[i])
            if not under.size or under[0] == 0:
                return float("nan")
            j = int(under[0])
            x.append(j - (lev * p[i] - q[j]) / (q[j - 1] - q[j]))
        out.append(x[1] - x[0])
    return float(np.mean(out) * dx)


def _blur_table():
    """For a band of width w = x sigmas under a Gaussian blur: flank over FWHM, 1 - w / FWHM and 1 - peak."""
    rows = []
    for x in np.geomspace(1.0, 40.0, 60):
        t = np.linspace(0.0, 0.5 * x + 5.0, 2000)
        f = np.array([0.5 * (math.erf((0.5 * x - v) / math.sqrt(2)) + math.erf((0.5 * x + v) / math.sqrt(2)))
                      for v in t])
        at = [float(np.interp(-q * f[0], -f, t)) for q in (0.75, 0.5, 0.25)]
        rows.append(((at[2] - at[0]) / (2 * at[1]), 1.0 - x / (2 * at[1]), 1.0 - f[0]))
    return np.array(rows[::-1]).T


_BLURRED = 0.2           # share of the contrast a blur has taken, by the flanks, from which it is called not resolved
_PIXEL = 0.55            # sigma of what the pixel and the reading between pixels do to a profile


def _true_contrast(m):
    """Turn ``contrast`` of the measured line *m* from the peak of its profile into the contrast of the line: a pixel
    averages over 1 px and the profile is read between pixels, which takes 35 % off the peak of a 1 px line and 8 % off
    a 2 px one. The width comes from the depth over the peak, which the noise moves least. Under 1 px width and contrast
    cannot be told apart in any image: it is then that of a line 1 px wide. An optical blur is not known and not
    corrected."""
    peak, depth = m["contrast"], m["depth_px"]
    m["contrast_peak"] = peak
    m["contrast_resolved"] = bool(np.isfinite(m["width_px"]) and not m.get("blurred", 0.0) > _BLURRED)
    m["width_est_px"] = m["width_px"]
    if not (np.isfinite(peak) and peak > 0):
        return
    w = np.linspace(1.0, 4.0, 121)
    left = np.array([math.erf(x / (2.0 * math.sqrt(2.0) * _PIXEL)) for x in w])
    if np.isfinite(m["width_px"]):
        k = float(np.interp(m["width_px"], w, left))
    else:
        m["width_est_px"] = float(np.interp(depth / peak if np.isfinite(depth) else 0.0, w / left, w))
        k = float(np.interp(m["width_est_px"], w, left))
    m["contrast"] = peak / k


_BLUR = []


def _blur_share(flank, fwhm):
    """How much of the width a blur has added and of the contrast it has taken (shares), from the flanks."""
    if not _BLUR:
        _BLUR.append(_blur_table())
    r, w, c = _BLUR[0]
    q = flank / fwhm if fwhm > 0 else float("nan")
    return (float(np.interp(q, r, w)), float(np.interp(q, r, c))) if np.isfinite(q) else (0.0, 0.0)


def _running_median(x, k):
    """The median of the 2 k + 1 values around each (fewer at the two ends); *x* finite."""
    n = x.size
    out = np.empty(n)
    if n > 2 * k:
        out[k:n - k] = np.sort(np.lib.stride_tricks.sliding_window_view(x, 2 * k + 1), axis=1)[:, k]
    for j in range(n) if n <= 2 * k else [*range(k), *range(n - k, n)]:
        out[j] = np.median(x[max(0, j - k):j + k + 1])
    return out


def _middle(D, ds, centre, wide):
    """The centre of a wide mark at every step: the middle between its two half-depth edges, read on the profiles of 9
    steps together. The path followed holds on to its offset over a flat bottom, which tilts the direction."""
    n = len(D)
    cs = np.cumsum(np.concatenate([np.zeros((1, ds.size)), D]), 0)
    out = centre.copy()
    dx = ds[1] - ds[0]
    for j in range(n):
        lo, hi = max(0, j - 4), min(n, j + 5)
        p = (cs[hi] - cs[lo]) / (hi - lo)
        i = int(round((centre[j] - ds[0]) / dx))
        h = 0.5 * float(p[max(0, i - int(0.5 * wide)):i + int(0.5 * wide) + 1].mean())      # +- a quarter of the width
        if not 0 < i < ds.size - 1 or not h > 0:
            continue
        a, b = np.flatnonzero(p[:i + 1] < h), np.flatnonzero(p[i:] < h)
        if not a.size or not b.size or a[-1] == i or b[0] == 0:
            continue
        a, b = int(a[-1]), i + int(b[0])
        xa, xb = a + (h - p[a]) / (p[a + 1] - p[a]), b - (h - p[b]) / (p[b - 1] - p[b])
        c = ds[0] + 0.5 * (xa + xb) * dx
        if abs(c - centre[j]) <= 0.5 * wide:
            out[j] = c
    return out


def _best_line(rr, cc, val, min_len, angles, near=None):
    """The straight stretch with the largest line sum over the pixels (rr, cc): for every angle and offset (1 px
    bins), windows along the line are cut into 4 sections and score 4 times their second smallest sum over the root
    of their length, so one bright spot does not make a line. *val* is in noise sigmas, positive on the line.
    Returns (z, angle, offset, t0, t1) about the pixels' mean, or None."""
    m0, m1 = float(rr.mean()), float(cc.mean())
    y, x = rr - m0, cc - m1
    best = None
    for th in angles:
        u0, u1 = math.sin(th), math.cos(th)
        t = y * u0 + x * u1
        d = -y * u1 + x * u0
        if near is not None:
            sel = np.abs(d - near) <= 4.0
            t, d, v = t[sel], d[sel], val[sel]
            if t.size < 3:
                continue
        else:
            v = val
        ta, da = float(t.min()), float(d.min())
        q = 4.0                                              # sections are multiples of 4 px
        nt, nd = int((float(t.max()) - ta) / q) + 1, int(float(d.max()) - da) + 2
        fd = d - da
        i0 = fd.astype(np.int64)
        w = fd - i0
        key = ((t - ta) / q).astype(np.int64) * nd
        S = (np.bincount(key + i0, weights=v * (1 - w), minlength=nt * nd)
             + np.bincount(key + i0 + 1, weights=v * w, minlength=nt * nd))[:nt * nd].reshape(nt, nd)
        cs = np.concatenate([np.zeros((1, nd)), np.cumsum(S, 0)])
        sec = max(1, int(round(min_len / (4 * q))))
        while True:
            span = 4 * sec
            if span > nt and sec > 1:
                break
            if span <= nt:
                B = cs[sec:] - cs[:-sec]
                part = [B[k * sec: B.shape[0] - (3 - k) * sec] for k in range(4)]
                z = 4.0 * _sc._kth_smallest(part, 2) / math.sqrt(span * q)
                k = int(np.argmax(z))
                i, j = divmod(k, nd)
                if best is None or z[i, j] > best[0]:
                    best = (float(z[i, j]), th, da + j, ta + i * q, ta + (i + span) * q)
            else:
                z = cs[-1] / math.sqrt(nt * q)
                j = int(np.argmax(z))
                if best is None or z[j] > best[0]:
                    best = (float(z[j]), th, da + j, ta, ta + nt * q)
            sec = max(sec + 1, int(round(sec * 1.4)))
    return None if best is None else best + ((m0, m1),)


def _find_line(rr, cc, val, min_len):
    """``_best_line`` over 3 degree steps, then 0.5 degree steps around the best; with it the best score more than
    20 degrees away from it (how far the direction is decided)."""
    if rr.size < 3:
        return None
    coarse = [math.pi * k / 60 for k in range(60)]
    per = [_best_line(rr, cc, val, min_len, [th]) for th in coarse]
    per = [q for q in per if q is not None]
    if not per:
        return None
    b = max(per, key=lambda q: q[0])
    far = [q[0] for q in per if abs((q[1] - b[1] + math.pi / 2) % math.pi - math.pi / 2) > math.radians(20)]
    fine = _best_line(rr, cc, val, min_len, [b[1] + math.radians(0.5 * k) for k in range(-6, 7)])
    if fine is not None and fine[0] >= b[0]:
        b = fine
    return b, (max(far) if far else -np.inf)


def _track(E, ds, near, step_cost, first):
    """The path across the profiles *E* (steps, offsets; higher is more line) with the largest sum when it may move
    one sample per step (dynamic programming); *near* weighs the offsets, *first* those of the
    first step."""
    n, m = E.shape
    acc = np.empty((n, m))
    back = np.zeros((n, m), np.int8)
    acc[0] = E[0] + near + first
    pad = np.full(m + 2, -np.inf)
    for i in range(1, n):
        pad[1:-1] = acc[i - 1]
        c = np.stack([pad[:-2] - step_cost, pad[1:-1], pad[2:] - step_cost])
        k = np.argmax(c, axis=0)
        back[i] = k - 1
        acc[i] = E[i] + near + c[k, np.arange(m)]
    j = int(np.argmax(acc[-1]))
    path = np.empty(n, np.int64)
    for i in range(n - 1, -1, -1):
        path[i] = j
        j += int(back[i, j])
    return ds[path]


def _measure(img, found, scan, sgn, min_len, max_w, find=None, half=None, path=None, taken=None,
             blank=False, also=None, grow=True, inside=None, wide=0.0, limits=None):
    """Read one line in *img*: ends, length, width, angle, contrast, straightness, continuity.

    *found* = (angle, offset, t0, t1, origin) is a stretch of it (``_find_line``), *scan* the extent of the region
    along it. *find* is the image the line is followed in (smoothed, or whitened by the good images: whitening takes
    out the background's own lines); widths and depths are read in *img*. *path* is the centre from a first pass, and
    the profiles are then taken around it. *taken* is a boolean image of lines already read, left out here; with
    *blank* its pixels are left out of the background and of the profile too (a line close beside this one).
    *also* is the whitened image: where it shows the line over the stretch found, a step counts only when it shows it
    there too, so a scratch does not run on along a groove of the background. *inside* is the inspected part of the
    image: the line counts only where its centre is inside; one with no such step comes back as {"outside": True} with
    its path. *wide* is the width of a wide mark (5 px or more) from the pass before: its centre is then followed as
    the middle of a band of that width, since every point of a flat bottom is as deep as its middle. *limits* = (t0, t1):
    the line is looked for between these steps only."""
    H, W = img.shape
    th, off0, t0, t1, ctr = found
    u = np.array([math.sin(th), math.cos(th)])                 # along (row, col)
    nrm = np.array([-u[1], u[0]])                              # across
    ctr = np.asarray(ctr, float) + off0 * nrm
    half_w = float(half)
    # a map shortens a line to 0.7 .. 0.95 of it: more each way
    ext = 4.0 if not grow else max(8.0, 0.25 * (scan[1] - scan[0]))
    ts = np.arange(math.floor(min(t0, scan[0]) - ext), math.ceil(max(t1, scan[1]) + ext) + 1, 1.0)
    ds = np.arange(-half_w, half_w + 0.25, 0.5)
    mid = np.zeros(ts.size) if path is None else np.interp(ts, path[0], path[1])
    R = ctr[0] + ts[:, None] * u[0] + (mid[:, None] + ds[None, :]) * nrm[0]
    C = ctr[1] + ts[:, None] * u[1] + (mid[:, None] + ds[None, :]) * nrm[1]
    inimg = (R >= -0.5) & (R <= H - 0.5) & (C >= -0.5) & (C <= W - 0.5)
    full = inimg.all(1)
    outer = np.abs(ds) >= half_w - 2.5
    Xo = np.stack([np.ones(int(outer.sum())), ds[outer]], 1)
    proj_o = np.linalg.pinv(Xo)                          # a straight background across the profile, per step

    beside, crowded = None, [0.0]
    if blank and taken is not None:
        beside = taken[np.clip(np.round(R).astype(np.int64), 0, H - 1), np.clip(np.round(C).astype(np.int64), 0, W - 1)]

    def depth_of(im):
        P = sgn * _bilinear(im, R, C)
        if beside is not None and beside[:, outer].any():
            # the straight background of each step from the outer samples that are not on another line
            wide = beside.copy()                          # and 1.5 px round it, where its blur still shows
            for q in range(1, 4):
                wide[:, q:] |= beside[:, :-q]
                wide[:, :-q] |= beside[:, q:]
            w = (outer[None, :] & ~wide).astype(np.float64)
            none = w.sum(1) < 3
            crowded[0] = float(none.mean())
            w[none] = outer.astype(np.float64)
            n, sx, sxx = w.sum(1), w @ ds, w @ (ds * ds)
            sy, sxy = np.sum(w * P, 1), (w * P) @ ds
            det = n * sxx - sx * sx
            ok = det > 0.05 * n * sxx                     # samples on one side only give a level, no slope
            slope = np.where(ok, (n * sxy - sx * sy) / np.where(ok, det, 1.0), 0.0)
            level = (sy - slope * sx) / n
            out = level[:, None] + slope[:, None] * ds[None, :] - P
            return np.where(beside & (np.abs(ds) > 0.5)[None, :], 0.0, out)
        coef = P[:, outer] @ proj_o.T                    # (steps, 2): level and slope of the outer parts
        return (coef[:, :1] + coef[:, 1:] * ds[None, :]) - P        # positive inside a line of this polarity

    Dimg = depth_of(img)
    D = Dimg if find is None else depth_of(find)
    noise = float(1.4826 * np.median(np.abs(D[:, outer] - np.median(D[:, outer]))) + 1e-12)
    E = (np.pad(D, ((0, 0), (1, 1)), mode="edge")[:, :-2] + D + np.pad(D, ((0, 0), (1, 1)), mode="edge")[:, 2:]) / 3
    E = np.where(inimg, np.minimum(E, 6.0 * max(noise, 1e-6) + 0.25 * np.abs(E)), 0.0)
    if taken is not None:
        ri = np.clip(np.round(R).astype(np.int64), 0, H - 1)
        ci = np.clip(np.round(C).astype(np.int64), 0, W - 1)
        E = np.where(taken[ri, ci], 0.0, E)
    if wide >= 5.0:
        n = 2 * int(round(0.5 * wide / 0.5)) + 1
        cs = np.cumsum(np.pad(E, ((0, 0), (n // 2 + 1, n // 2)), mode="edge"), axis=1)
        E = (cs[:, n:] - cs[:, :-n]) / n
        E = np.where(inimg, E, 0.0)
    reach = max(2.0, 0.4 * wide) if path is not None else max(3.0, 0.6 * half_w)
    E = np.where(np.abs(ds)[None, :] <= reach, E, -1e6)
    rows_ok = (inimg | (np.abs(ds) > 1.0)[None, :]).all(1)
    core = (ts >= t0) & (ts <= t1) & rows_ok
    if not core.any():
        return None
    # the centre: from the middle of the stretch found, where the line lies on the axis, outward both ways
    j0 = int(np.argmin(np.abs(ts - 0.5 * (t0 + t1))))
    near0 = -0.3 * noise * np.abs(ds)
    # a step aside costs a third of the line's own strength, so the path does not cross over to a line beside this one
    cost = max(0.5 * noise, 0.35 * float(np.median(E[core].max(1))))
    first = np.where(np.abs(ds) <= max(2.0, 0.4 * wide), 0.0, -1e6)       # both halves start on the axis, at one and the same offset
    up = _track(E[j0:], ds, near0 * 0.1, cost, first)
    dn = _track(E[:j0 + 1][::-1], ds, near0 * 0.1, cost, np.where(ds == up[0], 0.0, -1e6))[::-1]
    raw = np.concatenate([dn[:-1], up])
    k = np.round((raw + half_w) / 0.5).astype(int)
    kk = np.clip(k, 1, ds.size - 2)
    ar = np.arange(ts.size)
    y0, y1, y2 = E[ar, kk - 1], E[ar, kk], E[ar, kk + 1]
    den = y0 - 2 * y1 + y2
    off = np.where(np.abs(den) > 1e-12, 0.5 * (y0 - y2) / np.where(np.abs(den) > 1e-12, den, 1.0), 0.0)
    centre = ds[kk] + np.clip(off, -1.0, 1.0) * 0.5
    if wide >= 5.0:
        centre = _middle(D, ds, centre, wide)
    # presence: the mean depth within 1 px of the centre (a running median of the path), not the deepest point
    # itself, which noise alone lifts to about 2 sigmas
    cs_ = _running_median(centre, 4)
    near = np.abs(ds[None, :] - cs_[:, None]) <= 1.0
    within = np.ones(ts.size, bool)
    med_all = float(np.median(np.sum(np.where(near, D, 0.0), 1)[core] / np.maximum(near.sum(1), 1)[core]))
    if inside is not None:                               # the steps whose centre is in the inspected part
        q = np.round(ctr + ts[:, None] * u + (mid + cs_)[:, None] * nrm).astype(np.int64)
        within = ((q >= 0) & (q < (H, W))).all(1)
        within[within] = inside[q[within, 0], q[within, 1]]
        if not (core & within).any():
            j = np.flatnonzero(core)
            return {"outside": True, "path": (ts, mid + cs_), "steps": (int(j[0]), int(j[-1])),
                    "frame": (ctr, u, nrm), "width_px": min(0.5 * half_w, 4.0),
                    "angle_deg": math.degrees(math.atan2(-u[0], u[1])) % 180.0, "contrast": med_all}
        core &= within
    depth = np.sum(np.where(near, D, 0.0), 1) / np.maximum(near.sum(1), 1)
    med = float(np.median(depth[core]))
    # the same statistic on the profile's outer parts sets the noise floor
    k_out = max(1, int(near.sum(1).max()))
    o_idx = np.flatnonzero(outer)
    bgm = D[:, o_idx[:k_out]].mean(1) if o_idx.size >= k_out else np.zeros(ts.size)
    ok_ = full if full.any() else rows_ok
    bm = float(np.median(bgm[ok_]))
    floor = bm + 4.0 * 1.4826 * float(np.median(np.abs(bgm[ok_] - bm)))
    present = alone = rows_ok & (depth > max(0.25 * med, floor))
    if also is not None:
        D2 = depth_of(also)
        d2 = np.sum(np.where(near, D2, 0.0), 1) / np.maximum(near.sum(1), 1)
        b2 = D2[:, o_idx[:k_out]].mean(1) if o_idx.size >= k_out else np.zeros(ts.size)
        m2 = float(np.median(b2[ok_]))
        there = d2 > max(0.25 * float(np.median(d2[core])),
                         m2 + 3.0 * 1.4826 * float(np.median(np.abs(b2[ok_] - m2))))
        there = np.array([np.count_nonzero(there[max(0, j - 2):j + 3]) >= 3 for j in range(ts.size)])
        if there[core].mean() >= 0.7:
            present = alone & there
    if taken is not None:
        crossed = np.zeros(ts.size, bool)                 # steps where another line lies within 2 px of the centre
        for q in (-4, 0, 4):
            j = np.clip(kk + q, 0, ds.size - 1)
            crossed |= taken[np.clip(np.round(R[ar, j]).astype(int), 0, H - 1),
                             np.clip(np.round(C[ar, j]).astype(int), 0, W - 1)]
    else:
        crossed = np.zeros(ts.size, bool)
    if limits is not None:
        ok = (ts >= limits[0]) & (ts <= limits[1])
        present, alone, crossed = present & ok, alone & ok, crossed & ok
    unbound = present
    present, alone, crossed = present & within, alone & within, crossed & within
    if not present[core].any():
        return None
    # the run of present steps that holds the region, gaps bridged (a line already read, crossed here, is no gap)
    gap = max(_GAP_PX, int(0.1 * (t1 - t0)))

    def run_of(here):
        link = here | (crossed & rows_ok)
        idx = np.flatnonzero(link)
        pieces = np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1)      # unbroken runs of present steps
        inc = [bool((core[p]).any()) for p in pieces]
        lo = hi = max((i for i in range(len(pieces)) if inc[i]), key=lambda i: pieces[i].size)

        def solid(p, hole):            # 3 steps or more and no shorter than the hole before it (not a noise spike)
            return hole <= gap and p.size >= max(3, hole) and float(np.mean(depth[p])) >= 0.5 * med

        while lo > 0 and solid(pieces[lo - 1], pieces[lo][0] - pieces[lo - 1][-1] - 1):
            lo -= 1
        while hi < len(pieces) - 1 and solid(pieces[hi + 1], pieces[hi + 1][0] - pieces[hi][-1] - 1):
            hi += 1
        a, b = int(pieces[lo][0]), int(pieces[hi][-1])
        own = here & ~crossed                          # the ends are where this line shows, not one it meets
        if own[a:b + 1].any():
            a, b = a + int(np.argmax(own[a:b + 1])), b - int(np.argmax(own[a:b + 1][::-1]))
        return a, b, link

    a, b, link = run_of(present)
    a0, b0, _ = run_of(alone)
    border = bool((a > 0 and unbound[a - 1] and not within[a - 1])
                  or (b < ts.size - 1 and unbound[b + 1] and not within[b + 1]))
    more_at = (max(0, a - a0), max(0, b0 - b))
    hidden = sum(more_at)           # what the image alone would add, along the background's streaks
    shown = link[a:b + 1]
    continuity = float(shown.mean())
    brk = np.flatnonzero(np.diff(np.concatenate([[1], shown.astype(int), [1]])) != 0)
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

    l_a, l_b = end_err(a, -1), end_err(b, +1)
    l_err = math.hypot(l_a, l_b)
    hidden = hidden if hidden > max(6.0, 0.1 * (b - a)) else 0
    l_err = max(l_err, float(hidden))
    on = np.arange(a, b + 1)[present[a:b + 1]]
    if on.size < 3:
        return None
    tc = ts[on]
    cen = mid + centre                                         # the centre from the axis
    cfit = np.polyfit(tc, cen[on], 1) if on.size >= 3 else np.array([0.0, float(np.mean(cen[on]))])
    resid = cen[on] - np.polyval(cfit, tc)
    straight = float(np.sqrt(np.mean(resid ** 2)))
    slope = float(cfit[0])
    if on.size >= 4:
        sxx = float(np.sum((tc - tc.mean()) ** 2))
        s_err = float(np.sqrt(np.sum(resid ** 2) / max(on.size - 2, 1) / max(sxx, 1e-12)))
        # neighbouring steps share their noise (the path is smooth, the more so on a wide mark): count one independent
        # step in as many as the scatter stays on one side for, 4 or more
        c0 = float(np.sum(resid ** 2))
        run = 1.0
        for q in range(1, max(2, on.size // 4)):
            r_ = float(np.sum(resid[q:] * resid[:-q])) / max(c0, 1e-30)
            if r_ <= 0.05:
                break
            run += 2.0 * r_
        s_err = math.hypot(math.sqrt(max(4.0, 1.5 * run)) * s_err, 0.1 / max(float(np.ptp(tc)), 1.0))
    else:
        s_err = float("nan")
    # the local tilt of the centre against the profile's normal: a slanted cut reads wide by 1 / cos
    sm = _running_median(cen, 6)
    cosl = 1.0 / np.sqrt(1.0 + np.gradient(sm) ** 2)
    # the profiles moved onto the tracked centre, then their mean; steps beside another line are left out
    clean = on[~crossed[on] & full[on]]
    if taken is not None and not blank and clean.size:
        side = taken[np.clip(np.round(R[clean]).astype(int), 0, H - 1),
                     np.clip(np.round(C[clean]).astype(int), 0, W - 1)].any(1)
        clean = clean[~side] if (~side).sum() >= 5 else clean
    use = clean if clean.size >= 5 else on
    shift = np.round(centre[use] / 0.5).astype(int)
    prof = np.stack([np.roll(Dimg[j], -s) * cosl[j] for j, s in zip(use, shift)])
    meanp = prof.mean(0)
    slant = float(np.mean(cosl[use]))
    width = _fwhm(meanp, 0.5) * slant
    parts = np.array_split(np.arange(use.size), 5) if use.size >= 10 else []
    wp = [_fwhm(prof[p].mean(0), 0.5) * slant for p in parts if p.size]
    wp = [x for x in wp if np.isfinite(x)]
    # the spread along the line, and what does not average out: the 0.5 px sampling and the blur in the width, the
    # straight background under the line in the depth
    w_err = math.hypot(float(np.std(wp)) / math.sqrt(len(wp)), 0.25) if len(wp) >= 2 else float("nan")
    contrast = float(np.max(meanp)) / slant
    body = np.abs(ds) < half_w - 2.5
    depth_px = float(np.sum(meanp[body]) * 0.5)                  # gray levels x px: contrast times width
    dp = [float(np.sum(prof[p][:, body].mean(0)) * 0.5) for p in parts if p.size]
    d_err = (math.hypot(float(np.std(dp)) / math.sqrt(len(dp)), 0.04 * abs(depth_px)) if len(dp) >= 2
             else float("nan"))
    cdep = Dimg[on, np.clip(np.round((centre[on] + half_w) / 0.5).astype(int), 0, ds.size - 1)]
    c_err = float(np.std(cdep) / math.sqrt(on.size))
    if crowded[0] > 0.5:                                # no clear background beside the line to read them from
        width = w_err = depth_px = d_err = contrast = c_err = float("nan")
    less = 0.0
    if width >= 2.0:
        # what does not average out: a pixel's blur takes the more off the peak the narrower the line; the peak and
        # the depth over the width are two readings of one contrast
        more, less = _blur_share(_flanks(meanp, 0.5), _fwhm(meanp, 0.5))
        w_err = math.hypot(w_err, more * width)
        c_err = math.hypot(c_err, less * contrast / max(1.0 - less, 0.1), 0.1 * contrast / width, 0.01 * contrast, contrast - depth_px / width)
    else:                                               # the peak left by the blur: how far under the contrast is open
        width, w_err, c_err = float("nan"), float("nan"), float("nan")
    dirv = u + slope * nrm
    dirv /= np.linalg.norm(dirv)
    ang = math.degrees(math.atan2(-dirv[0], dirv[1])) % 180.0
    ang_err = math.degrees(s_err / (1 + slope * slope)) if np.isfinite(s_err) else float("nan")

    def end_at(j, near_end):
        # the offset of the end across the line and its error: on the fitted straight line, unless the centre followed
        # over the last steps lies elsewhere (a bent line)
        g = near_end if near_end.size >= 5 else on
        k1, c1 = np.polyfit(ts[g], cen[g], 1)
        r1 = cen[g] - np.polyval((k1, c1), ts[g])
        # an end of a fit is 2 / sqrt(n) of the scatter off; neighbouring steps share their noise (one in 4 counts)
        e1 = 4.0 * float(np.sqrt(np.sum(r1 ** 2) / max(g.size - 2, 1) / g.size))
        o1, o0 = k1 * ts[j] + c1, float(np.polyval(cfit, ts[j]))
        if abs(o1 - o0) > max(1.0, 2.0 * e1):
            return o1, math.hypot(e1, 0.25)
        return o0, math.hypot(min(e1, 4.0 * straight / math.sqrt(on.size)), 0.25)

    (o_a, x_a), (o_b, x_b) = end_at(a, on[:15]), end_at(b, on[-15:])
    p0, p1 = (tuple(float(x) for x in ctr + ts[j] * u + o * nrm) for j, o in ((a, o_a), (b, o_b)))
    length = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + 1.0
    cut = min(min(q[0], q[1], H - 1 - q[0], W - 1 - q[1]) for q in (p0, p1)) <= 2.0
    zmean = float(np.sum(depth[on]) / math.sqrt(on.size) / max(noise, 1e-12))
    ends_err = (math.hypot(l_a, x_a), math.hypot(l_b, x_b))
    if hidden:
        ends_err = tuple(max(e, float(h)) for e, h in zip(ends_err, more_at))
    return {"ends_rc_px": (p0, p1), "ends_err_px": ends_err, "length_px": length, "length_err_px": l_err,
            "width_px": width, "width_err_px": w_err, "depth_px": depth_px, "depth_err_px": d_err,
            "angle_deg": ang, "angle_err_deg": ang_err,
            "contrast": contrast, "contrast_err": c_err, "straightness_px": straight, "continuity": continuity,
            "gaps": gaps, "noise": noise, "read_on": "image", "half_window": half_w, "zmean": zmean,
            "path": (ts, sm), "steps": (a, b), "frame": (ctr, u, nrm), "cut": bool(cut), "hidden": hidden,
            "crowded": crowded[0] > 0.5, "border": border, "blurred": less,
            "is_line": bool(length >= min_len and (not np.isfinite(width) or length >= 3.0 * width))}


def _beside(m, n):
    """Whether line *n* runs along line *m* (15 degrees) within a few px of it for half of its length or more."""
    if abs((m["angle_deg"] - n["angle_deg"] + 90.0) % 180.0 - 90.0) > 15.0:
        return False
    ts, sm = m["path"]
    ctr, u, nrm = m["frame"]
    p, q = (np.asarray(e, float) for e in n["ends_rc_px"])
    x = p + np.linspace(0.0, 1.0, 21)[:, None] * (q - p) - ctr
    t, d = x @ u, x @ nrm
    lim = 8.0 + 2.0 * (m["width_px"] if np.isfinite(m["width_px"]) else 2.0)
    a, b = m["steps"]
    return bool(np.mean((np.abs(d - np.interp(t, ts, sm)) <= lim) & (t >= ts[a]) & (t <= ts[b])) >= 0.5)


def _bent(m, n):
    """When the measured lines *m* and *n* meet end to end and turn by 60 degrees or less, they are one bent line:
    (axis angle, origin, t0, t1, path) of both in the frame of its chord; else None."""
    def pts(q):
        ts, sm = q["path"]
        a, b = q["steps"]
        ctr, u, nrm = q["frame"]
        return ctr + ts[a:b + 1, None] * u + sm[a:b + 1, None] * nrm

    P, Q = pts(m), pts(n)
    d = [np.hypot(*(P[i] - Q[j])) for i, j in ((0, 0), (0, -1), (-1, 0), (-1, -1))]
    k = int(np.argmin(d))
    P = P[::-1] if k in (0, 1) else P                 # P runs to the joint, Q from it
    Q = Q[::-1] if k in (1, 3) else Q
    if d[k] > max(8.0, 0.15 * min(len(P), len(Q))):
        # both may have read the stretch between them: one ends on the other, whose own end has strayed at most 12 px
        dq, dp = np.hypot(*(P - Q[0]).T), np.hypot(*(Q - P[-1]).T)
        i, j = int(np.argmin(dq)), int(np.argmin(dp))
        if min(dq[i], dp[j]) > 4.0 or max(dq[i], dp[j]) > 12.0:
            return None
        if dq[i] <= dp[j]:
            P = P[:i + 1]
        else:
            Q = Q[j:]
        if min(len(P), len(Q)) < 9:
            return None
    e = min(8, len(P) - 1, len(Q) - 1)               # the directions at the joint
    v, w = P[-1] - P[-1 - e], Q[e] - Q[0]
    if e < 3 or float(v @ w) < math.cos(math.radians(60.0)) * float(np.hypot(*v) * np.hypot(*w)):
        return None
    X = np.concatenate([P, Q])
    c = X[-1] - X[0]
    c = c / max(float(np.hypot(*c)), 1e-9)
    th = math.atan2(c[0], c[1])
    ctr = X.mean(0)
    t = (X - ctr) @ c
    o = (X - ctr) @ np.array([-c[1], c[0]])
    i = np.argsort(t, kind="stable")
    t, o = t[i], o[i]
    grid = np.arange(math.floor(t[0]), math.ceil(t[-1]) + 1.0)
    g = np.interp(grid, t, o)
    g = np.convolve(np.pad(g, 3, mode="edge"), np.ones(7) / 7.0, mode="valid")
    return th, ctr, float(t[0]), float(t[-1]), (grid, g)


def _white_of(looks):
    return next((q[4] for q in looks if q[0] == "whitened image"), None)


def _joined_line(m, n, pol, seen, looks, min_len, mw, taken=None, inside=None):
    """The two measured lines read again as one bent line, or None when they do not meet end to end (``_bent``)."""
    j = _bent(m, n)
    if j is None:
        return None
    hw = min(mw, max(5.0, 1.5 * np.nanmax([m["width_px"], n["width_px"], 2.0]) + 3.0))
    whole = _measure(seen, (j[0], 0.0, j[2], j[3], j[1]), (j[2], j[3]), 1.0 if pol == "dark" else -1.0, min_len, mw,
                     find=[q[4] for q in looks if q[0] == m["read_on"]][0], half=hw, path=j[4], taken=taken,
                     grow=False, inside=inside)                       # both pieces have been checked; only the ends may move a little
    if (whole is None or whole.get("outside") or whole["length_px"] < 1.1 * max(m["length_px"], n["length_px"]) or not whole["is_line"]):
        return None
    whole.update({"read_on": m["read_on"], "agrees": m["agrees"] and n["agrees"]})
    whole.update({"parts": m["parts"] + n["parts"], "rival": 0.0, "open": False,
                  "line_z": max(m["line_z"], n["line_z"]),
                  "hidden": max(m["hidden"], n["hidden"])})
    return whole


def _join_across(found, seen, looks, min_len, mw, inside=None):
    """Lines of different regions of the map that meet end to end are one line: a bent or broken scratch leaves
    several regions. *found* = [[rr, cc, score, polarity, measure, lines in its region]]; returns it with those
    joined."""
    k = 0
    while k < len(found):
        i = k + 1
        while i < len(found):
            a, b = found[k], found[i]
            ea, eb = np.array(a[4]["ends_rc_px"]), np.array(b[4]["ends_rc_px"])
            near = np.abs(ea[:, None] - eb[None]).max(-1).min() <= 12.0 + 3.0 * (a[4]["straightness_px"]
                                                                              + b[4]["straightness_px"])
            w = (_joined_line(a[4], b[4], a[3], seen, looks, min_len, mw, inside=inside)
                 if near and a[3] == b[3] and "path" in a[4] and "path" in b[4] else None)
            if w is None:
                i += 1
                continue
            found[k] = [np.concatenate([a[0], b[0]]), np.concatenate([a[1], b[1]]), max(a[2], b[2]), a[3], w,
                        max(a[5], b[5])]
            del found[i]
            i = k + 1
        k += 1
    return found


def _band(meas, shape, extra):
    """Boolean image of the pixels within half the width plus *extra* px of a measured line's centre."""
    H, W = shape
    ts, sm = meas["path"]
    a, b = meas["steps"]
    ctr, u, nrm = meas["frame"]
    h = 0.5 * (meas["width_px"] if np.isfinite(meas["width_px"]) else 2.0) + extra
    P = ctr + ts[a:b + 1, None] * u + sm[a:b + 1, None] * nrm
    r0, c0 = np.maximum(np.floor(P.min(0) - h - 1).astype(int), 0)
    r1, c1 = np.minimum(np.ceil(P.max(0) + h + 2).astype(int), (H, W))
    out = np.zeros(shape, bool)
    if r1 <= r0 or c1 <= c0:
        return out
    yy, xx = np.mgrid[r0:r1, c0:c1]
    y, x = yy - ctr[0], xx - ctr[1]
    t = y * u[0] + x * u[1]
    d = y * nrm[0] + x * nrm[1]
    out[r0:r1, c0:c1] = (np.abs(d - np.interp(t, ts, sm)) <= h) & (t >= ts[a] - 2) & (t <= ts[b] + 2)
    return out


def _sigma(x):
    v = x.ravel()[::max(1, x.size // 200000)]
    m = float(np.median(v))
    return m, max(1.4826 * float(np.median(np.abs(v - m))), 1e-12)


_Z_MORE = 9.0            # a further line in a region: its line sum in noise sigmas, and the share of the first one's
_MORE = 0.3 
_Z_WEAK = 7.0            # under this the image hardly shows the line
_RIVAL = 0.75            # another direction this strong leaves the direction open
_TWIN = 0.7              # a parallel line close beside a stronger one: the lip of the same groove unless this strong
_FAINT = 0.15            # under this share of the contrast of a line of the other polarity: its echo in the background
_BESIDE = 0.35           # a mark of the other polarity beside a line is a line too from this share of its contrast
_EVEN_PX = 0.6           # width error of a wide mark of one width: 0.25 to 0.30 on drawn ones of 10 to 18 px
_CROWD = 12              # so many places above the threshold (per 180 x 200 px, and at least) are no single scratches
_LETTERS = 6             # so many alike lines, each within _LETTER_GAP px of the next, are letters or a pattern
_LETTER_GAP = 40.0
_MAX_LINES = 16          # lines read in one region


def _step_here(m, seen, sgn, taken=None, wary=False, bent=False):
    """Whether the measured line *m* is only the edge between two gray levels of the raw image (``_is_step``)."""
    ts, sm = m["path"]
    a, b = m["steps"]
    ctr, u, nrm = m["frame"]
    p = ctr + ts[a:b + 1, None] * u + sm[a:b + 1, None] * nrm
    at = _sc._across(seen, p[:, 0], p[:, 1], nrm)
    c = m["contrast"] if np.isfinite(m["contrast"]) else 0.0
    if taken is None:
        return (_sc._is_step(at, sgn, m["width_px"], c, wary)
                or bent and _sc._one_sided(at, sgn, m["width_px"], c, _grain(at)))

    def free(off):                                     # not where another line lies
        y = np.clip(np.round(p[:, :1] + off * nrm[0]).astype(int), 0, seen.shape[0] - 1)
        x = np.clip(np.round(p[:, 1:] + off * nrm[1]).astype(int), 0, seen.shape[1] - 1)
        return np.where(taken[y, x], np.nan, at(off))

    return (_sc._is_step(free, sgn, m["width_px"], c, wary)
            or bent and _sc._one_sided(free, sgn, m["width_px"], c, _grain(at)))


def _between_edges(m, seen):
    """Whether a mark of 3.5 px or more has no width of its own (its pieces disagree by a quarter of it) and the ground
    beside it is at two levels: it was read where two edges come near each other or one nears the image border."""
    if not (m["width_px"] >= 3.5 and not m["width_err_px"] <= 0.25 * m["width_px"]):
        return False
    ts, sm = m["path"]
    a, b = m["steps"]
    ctr, u, nrm = m["frame"]
    p = ctr + ts[a:b + 1, None] * u + sm[a:b + 1, None] * nrm
    at = _sc._across(seen, p[:, 0], p[:, 1], nrm)
    return _sc._sides_differ(at, m["width_px"], m["contrast"] if np.isfinite(m["contrast"]) else 0.0, _grain(at))


def _grain(at):
    """Noise of the raw image beside a line: the spread between neighbouring steps, which an edge does not raise."""
    q = np.diff(at(np.arange(-12.0, 12.01, 1.0)), axis=0)
    q = q[np.isfinite(q)]
    return 1.4826 * float(np.median(np.abs(q))) / math.sqrt(2.0) if q.size else 0.0


def _once(found, seen, background_px):
    """*found* without the readings that are there already. The two polarities are cut one at a time, so a region of one
    can lie on the echo that the background left beside a line of the other: the same line is then read from both, or
    the echo as a faint line of its own. The first is told by its place, the second by the raw image, which does not
    stand out of the ground there once the stronger line is left out, by a depth of the wrong sign or by a contrast under
    a tenth of that line's -> (kept, number of echoes)."""
    shape = seen.shape
    bands = [_band(q[4], shape, 1.5) if "path" in q[4] else None for q in found]
    order = sorted(range(len(found)), key=lambda k: -(found[k][4]["length_px"] * max(
        0.0, np.nan_to_num(found[k][4]["contrast"]))))
    kept, echoes = [], 0
    for k in order:
        q, m = found[k], found[k][4]
        if bands[k] is None:
            kept.append(k)
            continue
        n = max(1, int(bands[k].sum()))
        same = next((j for j in kept if bands[j] is not None and found[j][3] == q[3]
                     and np.count_nonzero(bands[j] & bands[k]) >= 0.6 * n), None)
        if same is not None:                               # its part of the map goes to the line it is
            f = found[same]
            f[0], f[1], f[2] = np.concatenate([f[0], q[0]]), np.concatenate([f[1], q[1]]), max(f[2], q[2])
            continue
        by = [j for j in kept if bands[j] is not None and found[j][3] != q[3]
              and _near(found[j][4], m, 3.0 * background_px)]
        if by and (m["depth_px"] <= 0 or m["contrast"] < 0.1 * max(found[j][4]["contrast"] for j in by) or not _stands_out(m, seen, 1.0 if q[3] == "dark" else -1.0,
                                  np.logical_or.reduce([_band(found[j][4], shape, 2.0) for j in by]))):
            echoes += 1
            continue
        kept.append(k)
    return [found[k] for k in sorted(kept)], echoes


def _stands_out(m, seen, sgn, other):
    """Whether line *m* differs from the ground beside it in the raw image, the pixels *other* left out: by a third of
    its contrast and 4 standard errors, against each side that can be seen."""
    ts, sm = m["path"]
    a, b = m["steps"]
    ctr, u, nrm = m["frame"]
    p = ctr + ts[a:b + 1, None] * u + sm[a:b + 1, None] * nrm
    at = _sc._across(np.where(other, np.nan, seen), p[:, 0], p[:, 1], nrm)
    h = 0.5 * (m["width_px"] if np.isfinite(m["width_px"]) else 2.0)
    return _sc._stands_out(at, sgn, h, m["contrast"])


_EDGE_WHY = "the edge between two gray levels or a band between edges"
_SPOT_WHY = "not line-shaped"
_LETTERS_WHY = "one of many alike lines close together: letters, a pattern or a net of cracks"
_FAINT_WHY = "faint, and one of many such places: the ground is not even noise (JPEG blocks, texture)"


def _points(m):
    ts, sm = m["path"]
    a, b = m["steps"]
    ctr, u, nrm = m["frame"]
    return (ctr + ts[a:b + 1, None] * u + sm[a:b + 1, None] * nrm)[::3]


def _alike(m, n, tol, wide):
    """Whether two lines have one contrast to within the share *tol* and one width to within *wide*."""
    w, v = (x["width_px"] if np.isfinite(x["width_px"]) else 1.5 for x in (m, n))
    return abs(w - v) <= max(0.5, wide * max(w, v)) and abs(m["contrast"] - n["contrast"]) <= tol * max(m["contrast"],
                                                                                                        n["contrast"])


def _with_known(found, others, known, shape):
    """Put the lines that the normal search reads (*known*, entries like those of *found*) into the thorough answer ->
    (found, others, the entries that hold one of them). One of them is there already when a line of its polarity covers 0.6
    of it; else it is added, in place of shorter readings of the same line and of the places that lie on it."""
    def band(q):
        if "path" in q[4]:
            return _band(q[4], shape, 1.5)
        out = np.zeros(shape, bool)
        out[q[0], q[1]] = True
        return out

    found = [(q, band(q)) for q in found]
    held = []
    for q in known:
        b = band(q)
        size = max(1, np.count_nonzero(b))
        by = [(np.count_nonzero(b & c) / size, k) for k, (g, c) in enumerate(found) if g[3] == q[3]]
        most, k = max(by, default=(0.0, -1))
        if most >= 0.6:                                     # its part of the map is the line's too
            g = found[k][0]
            at = np.unique(np.ravel_multi_index((np.concatenate([g[0], q[0]]), np.concatenate([g[1], q[1]])), shape))
            g[0], g[1] = np.unravel_index(at, shape)
            held.append(g)
            continue
        found = [(g, c) for g, c in found if g[3] != q[3] or any(g is h for h in held)
                 or np.count_nonzero(b & c) < 0.6 * np.count_nonzero(c)] + [(q, b)]
        held.append(q)
        others = [o for o in others if not b[tuple(int(round(x)) for x in o["center_rc_px"])]]
    return [g for g, _ in found], others, held


def _doubtful(found, others, edges, sigma, spread, area):
    """For a single image without good ones: the reason why a reading is not given as a line, or None, per entry of
    *found*. *others*: the places above the threshold that are no lines; *edges*: whether edges were read in the image;
    *sigma*, *spread*: the robust and the plain spread of the image less its background; *area*: its pixels."""
    larger = max(1.0, area / 36000.0)
    crowd = (len(found) + len(others)) / larger                 # places per 180 x 200 px
    why = [None] * len(found)
    ms = [q[4] for q in found]
    ok = [k for k, m in enumerate(ms) if "path" in m]
    for k in ok:
        m = ms[k]
        w, e = m["width_px"], m["width_err_px"]
        if w > 8.0 and m["straightness_px"] > 1.5:             # a broad mark that bends: the space between two edges
            why[k] = _EDGE_WHY
        elif edges and m["contrast"] >= 5.0 * sigma and (w >= 3.5 and not e <= 0.5 * w
                                                         or w > 6.5 and _note_of(m, 1).startswith(_UNSURE)):
            why[k] = _EDGE_WHY
    for k in ok:                                                # the other pieces of such a band
        if why[k] is None and ms[k]["width_px"] > 6.5 and any(
                why[j] and found[j][3] == found[k][3] and _alike(ms[j], ms[k], 0.15, 0.15) for j in ok if j != k):
            why[k] = _EDGE_WHY
    if crowd >= _CROWD:
        for k, m in enumerate(ms):
            if why[k] is None and not m["contrast"] >= max(3.0, crowd / 6.0) * spread:
                why[k] = _FAINT_WHY
    alone = [m["contrast"] >= 8.0 * spread for m in ms]         # a picture full of letters has a larger spread than that
    left = [k for k in ok if why[k] in (None, _FAINT_WHY) and np.isfinite(ms[k]["contrast"]) and not alone[k]]
    high = [q[2] for q in found]                                # letters are alike in strength: weaker marks do not count
    spots = [(np.array(q["center_rc_px"]), q["score"]) for q in others if q["reason"] == _SPOT_WHY]
    if len(others) >= _CROWD // 2 * larger:                     # among so many edges and spots, the lines beside them too
        marks = [(np.array(q["center_rc_px"]), q["score"]) for q in others]
        for k in left:
            p = _points(ms[k])
            if (sum(((p - c) ** 2).sum(-1).min() <= _LETTER_GAP ** 2 for c, h in marks if h >= 0.4 * high[k])
                    + sum(((p[:, None] - _points(ms[j])[None]) ** 2).sum(-1).min() <= _LETTER_GAP ** 2
                          for j in left if j != k and high[j] >= 0.4 * high[k])) >= 2:
                why[k] = _LETTERS_WHY
        left = [k for k in left if why[k] in (None, _FAINT_WHY)]
    if len(left) + len(spots) >= _LETTERS and len(left) >= 2:
        pts = {k: _points(ms[k]) for k in left}
        group = {k: k for k in left}

        def root(k):
            while group[k] != k:
                k = group[k]
            return k

        for i, k in enumerate(left):
            for j in left[i + 1:]:
                if (found[j][3] == found[k][3] and root(j) != root(k) and _alike(ms[j], ms[k], 0.4, 0.5)
                        and ((pts[j][:, None] - pts[k][None]) ** 2).sum(-1).min() <= _LETTER_GAP ** 2):
                    group[root(j)] = root(k)
        size = {}
        for r in {root(k) for k in left}:                       # with the bends and short strokes that are no lines
            own = [k for k in left if root(k) == r]
            size[r] = len(own) + (sum(min(((pts[k] - c) ** 2).sum(-1).min() for k in own) <= _LETTER_GAP ** 2
                                      for c, h in spots if h >= 0.4 * min(high[k] for k in own)) if len(own) >= 2 else 0)
        many = [k for k in left if size[root(k)] >= _LETTERS]
        for k in left:
            if k in many or any(found[j][3] == found[k][3] and _alike(ms[j], ms[k], 0.4, 0.5) for j in many):
                why[k] = _LETTERS_WHY
    told = [h for h, w in zip(high, why) if w == _LETTERS_WHY]
    if told and len(told) + sum(h >= 0.4 * np.median(told) for _, h in spots) >= _LETTERS:
        top = 2.5 * float(np.median(told))                      # a picture of letters: the rest cannot be told from them,
        why = [w or (_LETTERS_WHY if h <= top and not a else None) for w, h, a in zip(why, high, alone)]      # but for one far stronger
    return why


def _near(m, n, reach):
    """Whether half of line *n* or more lies within *reach* px (three times the background's scale) of the line *m*."""
    reach += 0.5 * m["width_px"] if np.isfinite(m["width_px"]) else 1.0
    (p, q), (e, f) = ([np.asarray(x, float) for x in k["ends_rc_px"]] for k in (m, n))
    x = e + np.linspace(0.0, 1.0, 21)[:, None] * (f - e)
    t = np.clip((x - p) @ (q - p) / max(float((q - p) @ (q - p)), 1e-9), 0.0, 1.0)
    return bool(np.mean(np.hypot(*(x - p - t[:, None] * (q - p)).T) <= reach) >= 0.5)


def _runs_on(m, seen, sgn):
    """(t0, t1) of the part of line *m* that has two sides, when its path ran on along the edge between two gray levels
    beside it (10 steps or more, judged by ``_is_step``); None when it did not."""
    ts, sm = m["path"]
    a, b = m["steps"]
    ctr, u, nrm = m["frame"]
    p = ctr + ts[a:b + 1, None] * u + sm[a:b + 1, None] * nrm
    w = m["width_px"] if np.isfinite(m["width_px"]) else 2.0
    low = _sc._side_levels(_sc._across(seen, p[:, 0], p[:, 1], nrm), sgn, 0.5 * w + 1.5, 0.5 * w + 4.5).min(1)
    low = np.array([np.median(low[max(0, j - 4):j + 5]) for j in range(low.size)])
    on = np.flatnonzero(low >= 0.35 * m["contrast"])       # NaN, at the border of the image, is neither
    if on.size < 10:
        return None
    lo, hi = 0, b - a
    if on[0] >= 10 and _sc._is_step(_sc._across(seen, p[:on[0], 0], p[:on[0], 1], nrm), sgn, w):
        lo = int(on[0])
    if hi - on[-1] >= 10 and _sc._is_step(_sc._across(seen, p[on[-1] + 1:, 0], p[on[-1] + 1:, 1], nrm), sgn, w):
        hi = int(on[-1])
    return None if (lo, hi) == (0, b - a) else (float(ts[a + lo]), float(ts[a + hi]))


def _apart(m, n, seen, sgn):
    """Whether the image comes back toward the ground between the lines *m* and *n* beside each other: at the
    shallowest point between them it is under 0.6 of the shallower one's depth. Else they are one wide mark."""
    ts, sm = n["path"]
    a, b = n["steps"]
    ctr, u, nrm = n["frame"]
    p = ctr + ts[a:b + 1, None] * u + sm[a:b + 1, None] * nrm
    tm, smm = m["path"]
    c2, u2, n2 = m["frame"]
    t = (p - c2) @ u2
    ok = (t >= tm[m["steps"][0]]) & (t <= tm[m["steps"][1]])
    if ok.sum() < 5:
        return True
    p = p[ok]
    q = c2 + t[ok][:, None] * u2 + np.interp(t[ok], tm, smm)[:, None] * n2
    k = np.linspace(-0.1, 1.1, 25)
    x = p[:, None] + k[None, :, None] * (q - p)[:, None]
    v = np.median(sgn * _bilinear(seen, x[..., 0], x[..., 1]), axis=0)        # low inside a line
    ground = []
    for e, g in ((m, sgn), (n, sgn)):
        ground.append(float(np.median(sgn * _bilinear(seen, *_beyond(e)))))
    base = float(np.mean(ground))
    peak = min(base - v[:7].min(), base - v[-7:].min())
    return bool(base - v[4:-4].max() < 0.6 * peak)


def _neighbours(m, img, sgn):
    """Marks of the other polarity that run beside the line *m* with the ground visible between them -> [(offset of its
    centre from that of *m*, depth of its peak)], at most one on each side.

    A scratch has a lit or dark lip that touches it: the gray level runs from one straight into the other. Another
    line is one when the mean profile stays at the ground (within a fifth of the shallower peak) for 2 px between the
    two, and when it stands out of what the profile does farther out. A part of the length is enough for it."""
    ts, sm = m["path"]
    a, b = m["steps"]
    ctr, u, nrm = m["frame"]
    w = m["width_px"] if np.isfinite(m["width_px"]) else 2.0
    near = max(8.0 + 2.0 * w, m["half_window"] + 3.0)              # as far as _beside looks, and what the profile takes in
    ds = np.arange(-near - 14.0, near + 14.25, 0.5)
    p = ctr + ts[a:b + 1, None] * u + sm[a:b + 1, None] * nrm
    r, c = p[:, :1] + ds * nrm[0], p[:, 1:] + ds * nrm[1]
    ok = (r >= 0) & (r <= img.shape[0] - 1) & (c >= 0) & (c <= img.shape[1] - 1)
    P = np.where(ok, sgn * _bilinear(img, r, c), np.nan)           # low inside *m*, high inside a neighbour
    best = {}
    n = b + 1 - a
    for part in [slice(0, n)] + ([slice(k * n // 3, (k + 1) * n // 3) for k in range(3)] if n >= 36 else []):
        use = ok[part].sum(0) >= max(5, 0.8 * len(P[part]))
        if use.sum() < 40:
            continue
        x, y = ds[use], np.nanmean(P[part][:, use], 0)
        free = np.abs(x) > 0.5 * w + 2.0
        for _ in range(6):                                         # the ground: a straight line through what is no mark
            if free.sum() < 12:
                break
            fit = np.polyfit(x[free], y[free], 1)
            res = y - np.polyval(fit, x)
            mid = float(np.median(res[free]))
            sd = 1.4826 * float(np.median(np.abs(res[free] - mid))) + 1e-12
            again = (np.abs(x) > 0.5 * w + 2.0) & (np.abs(res - mid) <= 3.0 * sd + 0.05 * abs(m["contrast"]))
            if again.sum() < 12 or (again == free).all():
                break
            free = again
        if free.sum() < 12:
            continue
        res = res - mid
        i0 = int(np.argmin(np.abs(x)))
        own = -float(res[max(0, i0 - 3):i0 + 4].min())
        for side in (-1, 1):
            at = np.flatnonzero((side * x > 0.5 * w + 1.0) & (np.abs(x) <= near))
            if own <= 0 or at.size < 5:
                continue
            j = int(at[np.argmax(res[at])])
            top = float(res[j])
            if top < max(_BESIDE * own, 6.0 * sd):
                continue
            lo, hi = sorted((i0, j))
            still = np.abs(res[lo:hi + 1]) <= 0.2 * min(top, own)
            run = max((len(q) for q in "".join("x" if q else " " for q in still).split()), default=0)
            if run * 0.5 >= 2.0 and top > best.get(side, (0.0, 0.0))[1]:
                best[side] = (float(x[j]), top)
    return list(best.values())


def _read_neighbours(out, pols, on_map, seen, looks, min_len, mw, inside, least, also):
    """The lines of the other polarity beside those of *out* (``_neighbours``), measured with those left out ->
    (those to report, those that only stay out of the profile of the line they lie beside)."""
    more, silent = [], []
    H, W = seen.shape
    _nm, im, mean, sd, follow = next(q for q in looks if q[0] == "image")
    for pol, m in out:
        if "path" not in m or not m["is_line"]:
            continue
        sgn, other = (1.0, "light") if pol == "dark" else (-1.0, "dark")
        ctr, u, nrm = m["frame"]
        ts, sm = m["path"]
        a, b = m["steps"]
        for off, _top in _neighbours(m, seen, sgn):
            q = ctr + ts[a:b + 1, None] * u + (sm[a:b + 1] + off)[:, None] * nrm
            r, c = np.round(q).astype(np.int64).T
            ok = (r >= 0) & (r < H) & (c >= 0) & (c < W)
            known = [k[1] for k in out + more + silent if k[0] == other and "path" in k[1]]
            if ok.sum() < 5 or any(np.mean(_band(k, (H, W), 2.0)[r[ok], c[ok]]) >= 0.3 for k in known):
                continue
            # where along the line it shows: the longest stretch of the smoothed image
            v = np.where(ok, sgn * (im[np.clip(r, 0, H - 1), np.clip(c, 0, W - 1)] - mean) / sd, 0.0)
            lit = np.convolve(np.pad(v, 4, mode="edge"), np.ones(9) / 9.0, mode="valid") > 1.0
            edge = np.flatnonzero(np.diff(np.concatenate([[0], lit.astype(int), [0]])))
            if not edge.size:
                continue
            k = int(np.argmax(edge[1::2] - edge[::2]))
            t0, t1 = float(ts[a + edge[2 * k]]), float(ts[a + edge[2 * k + 1] - 1])
            taken = _band(m, (H, W), 0.75)
            got, path, hw = None, (ts, sm + off), 7.0
            for _ in range(2):
                again = _measure(seen, (math.atan2(u[0], u[1]), 0.0, t0, t1, ctr), (t0, t1), -sgn, min_len, mw,
                                 find=follow, half=hw, path=path, taken=taken, blank=True, also=also, inside=inside)
                if again is None or again.get("outside"):
                    break
                got, path = again, again["path"]
                hw = min(max(5.0, 1.5 * (got["width_px"] if np.isfinite(got["width_px"]) else 2.0) + 3.0), mw)
            if got is None or not got["is_line"]:
                continue
            x = got["frame"][0] + got["path"][0][:, None] * got["frame"][1] + got["path"][1][:, None] * got["frame"][2]
            r, c = np.round(x[got["steps"][0]:got["steps"][1] + 1]).astype(np.int64).T
            ok = (r >= 0) & (r < H) & (c >= 0) & (c < W)
            v = _clipped(sgn * (im[r[ok], c[ok]] - mean) / sd)
            z = float(np.sum(v) / math.sqrt(max(ok.sum(), 1)))
            got.update({"line_z": z, "rival": 0.0, "parts": 1, "read_on": "image", "agrees": True, "open": False})
            here = np.mean(on_map[r[ok], c[ok]]) >= 0.5            # on this region of the map, not on the next one
            if other in pols and here and z >= least:
                more.append((other, got))
            else:
                silent.append((other, got))
    return more, silent


def _beyond(m):
    """Points on both sides of a measured line, its width and 3 px from its centre."""
    ts, sm = m["path"]
    a, b = m["steps"]
    ctr, u, nrm = m["frame"]
    w = (m["width_px"] if np.isfinite(m["width_px"]) else 2.0) + 3.0
    p = ctr + ts[a:b + 1, None] * u + sm[a:b + 1, None] * nrm
    p = np.concatenate([p - w * nrm, p + w * nrm])
    return p[:, 0], p[:, 1]


def _read_region(mask, pols, seen, looks, min_len, mw, weak_z=_Z_WEAK, inside=None, wide_at=math.inf, thorough=False):
    """The lines of one region of the map, strongest first -> (list of (polarity, measure), {"edges", "outside"}: how
    many steps between two gray levels and how many lines outside the inspected part were read and left out).

    *looks* = [(name, image, median, sigma, follow)]: where lines are looked for and the image they are then followed
    in; the whitened image too when there are good images. In each the strongest straight stretch over the region is
    found over all directions, so a region that covers a scratch and the grooves beside it is read along the scratch
    and not along the region's own axis.
    *thorough*: an edge does not hide a fainter line beside it, and a round edge is told too. A mark wider than *wide_at*
    whose width changes along it, or a narrower one with the ground at two levels besides, is a band between two edges.
    The line is then followed and measured, taken out, and the rest of the region is searched again."""
    H, W = mask.shape
    rs, cs = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
    r0, c0 = max(0, int(rs[0]) - 2), max(0, int(cs[0]) - 2)
    rr, cc = np.nonzero(_sc._dilate(mask[r0:int(rs[-1]) + 3, c0:int(cs[-1]) + 3], 2))
    rr, cc = rr + r0, cc + c0
    if inside is not None:
        ok = inside[rr, cc]
        rr, cc = rr[ok], cc[ok]
    y0, x0 = rr.astype(np.float64), cc.astype(np.float64)
    if rr.size > 60000:                                # a very large region: every k-th pixel
        k = rr.size // 60000 + 1
        rr, cc, y0, x0 = rr[::k], cc[::k], y0[::k], x0[::k]
        scale = math.sqrt(k)
    else:
        scale = 1.0
    taken = lined = None                               # looked at already; the lines among it
    white = _white_of(looks)
    out = []
    left_out = {"edges": 0, "outside": 0, "bands": 0}
    echo = {}                                          # looked at and left out, per polarity: a line of the other may cross
    beyond = []                                        # the lines outside the inspected part
    first = None
    top = 0.0                                          # the strongest line (or edge, unless thorough) so far
    for _ in range(_MAX_LINES):
        open_ = np.ones(rr.size, bool) if taken is None else ~taken[rr, cc]
        if open_.sum() < 3:
            break
        cand = []
        for name, im, m, sd, _f in looks:
            for pol in pols:
                free = open_ & ~echo[pol][rr, cc] if pol in echo else open_
                if free.sum() < 3:
                    continue
                v = (im[rr[free], cc[free]] - m) / sd * (-1.0 if pol == "dark" else 1.0) * scale
                f = _find_line(y0[free], x0[free], _clipped(v), min_len)
                if f is not None:
                    cand.append((f[0][0], f[1], name, im, pol, f[0]))
        if not cand:
            break
        z, z_far, _name, _im, pol, f = max(cand, key=lambda q: q[0])
        if ((top > 0 or left_out["edges"] or left_out["bands"]) and (z < max(_Z_MORE, weak_z) or z < _MORE * top)) or (left_out["outside"] and z < weak_z):
            break
        other = bool(out) and pol != out[0][0]
        sgn = 1.0 if pol == "dark" else -1.0
        found = (f[1], f[2], f[3], f[4], f[5])
        uu = (math.sin(f[1]), math.cos(f[1]))
        t = (y0 - f[5][0]) * uu[0] + (x0 - f[5][1]) * uu[1]
        d = -(y0 - f[5][0]) * uu[1] + (x0 - f[5][1]) * uu[0]
        on = np.abs(d - f[2]) <= 6.0
        scan = (float(t[on].min()), float(t[on].max())) if on.any() else (f[3], f[4])
        across = float(np.ptp(d)) + 1.0
        half = max(7.0, min(mw, 0.6 * across + 3.0))

        def leave_out(band=None):                      # no line of this polarity along this stretch: look elsewhere
            s_ = (np.abs(d - f[2]) <= 3.0) & (t >= f[3] - 2) & (t <= f[4] + 2)
            tk = echo.setdefault(pol, np.zeros((H, W), bool))
            tk[rr[s_], cc[s_]] = True
            if band is not None:
                tk |= band

        best = None
        order = [q for q in looks if q[0] == "image"] + [q for q in looks if q[0] != "image"]
        # nothing over the wide profile in either: a stronger mark in its outer parts can hide the line, look closer
        for nm, fi, hw in ([(q[0], q[4], half) for q in order]
                           + ([(q[0], q[4], 7.0) for q in order] if half > 7.0 else [])):
            if hw < half and best is not None:
                break
            mm = _measure(seen, found, scan, sgn, min_len, mw, find=fi, half=hw, taken=taken,
                          also=white if nm == "image" else None, inside=inside)
            if (math.isfinite(wide_at) and mm is not None and not mm.get("outside")
                    and _step_here(mm, seen, sgn, None if other else lined, other or bool(beyond), thorough)):
                mm["read_on"], mm["agrees"] = nm, False                # an edge already: no need to read it closer
                best = mm
                break
            w_was, kept = 0.0, None
            for turn in range(8):                      # twice as a thin line, then as a mark of its width
                if mm is None or mm.get("outside"):
                    break
                w = mm["width_px"] if np.isfinite(mm["width_px"]) else 2.0
                wide = w if w >= 5.0 and turn >= 2 else 0.0
                if turn >= 2 and (not wide or turn > 2 and abs(w - w_was) < 0.02 * w):
                    break
                w_was = w
                kept = mm if turn == 2 else kept
                hw = min(max(5.0, 1.5 * w + 3.0), mw if wide else mm["half_window"])
                m2 = _measure(seen, (f[1], f[2], f[3], f[4], f[5]), scan, sgn, min_len, mw, find=fi, half=hw,
                              path=mm["path"], taken=taken, also=white if nm == "image" else None, inside=inside,
                              wide=wide)
                if (m2 is None or m2.get("outside")
                        or not (np.isfinite(m2["width_px"]) or not np.isfinite(mm["width_px"]))):
                    break
                mm = m2
            # a width that grew on into the ground, or that the pieces of the line do not share, is no wide mark
            if kept is not None and (mm["width_px"] > 1.8 * kept["width_px"] or kept["is_line"] and not mm["is_line"]
                                     or not mm["width_err_px"] <= max(0.25 * mm["width_px"], kept["width_err_px"])):
                mm = kept
            part = _runs_on(mm, seen, sgn) if mm is not None and not mm.get("outside") else None
            if part is not None:
                w = mm["width_px"] if np.isfinite(mm["width_px"]) else 2.0
                m2 = _measure(seen, found, scan, sgn, min_len, mw, find=fi, half=mm["half_window"], path=mm["path"],
                              taken=taken, also=white if nm == "image" else None, inside=inside, limits=part,
                              wide=w if w >= 5.0 else 0.0)
                mm = m2 if m2 is not None and not m2.get("outside") and m2["is_line"] else mm
            if mm is None:
                continue
            if mm.get("outside"):
                best = mm if best is None else best
                break
            mm["read_on"] = nm
            # the line must be the one found: over most of the stretch, along it
            da = abs((mm["angle_deg"] + math.degrees(f[1]) + 90.0) % 180.0 - 90.0)
            most = min(27.0, max(8.0, 432.0 / max(f[4] - f[3], 1.0)))
            mm["agrees"] = bool(mm["length_px"] >= 0.6 * (f[4] - f[3]) and da <= most)
            if best is None or (mm["agrees"], mm["length_px"] if not mm["agrees"] else 0) > (
                    best["agrees"], best["length_px"] if not best["agrees"] else 0):
                best = mm
            if best["agrees"]:
                break
        if best is None:
            if other:
                leave_out()
                continue
            break
        if best.get("outside"):
            left_out["outside"] += 1
            beyond.append((pol, best))
            leave_out()
            bnd = _band(best, (H, W), 4.0)
            taken = bnd if taken is None else (taken | bnd)
            continue
        # what an edge leaves beside it is asked again, a line of the same polarity is not
        if _step_here(best, seen, sgn, None if other else lined, other or bool(beyond), thorough):
            left_out["edges"] += 1
            if not thorough:
                top = max(top, z)
            leave_out(_band(best, (H, W), 2.0))          # an edge is no measure for a scratch beside it
            continue
        if (best["width_px"] > wide_at and not best["width_err_px"] <= _EVEN_PX
                or math.isfinite(wide_at) and _between_edges(best, seen)):
            left_out["bands"] += 1
            leave_out(_band(best, (H, W), 2.0))
            continue
        best["line_z"], best["rival"], best["parts"] = z, z_far / max(z, 1e-9), 1
        # the pieces of a broken line lie in one region: the stretch found spans several, the one followed is as strong
        piece = (math.isfinite(wide_at) and bool(out) and pol == out[0][0] and best["is_line"]
                 and best["read_on"] == "image" and best["contrast"] >= 0.5 * out[0][1]["contrast"])
        if out and not piece and not (best["is_line"] and best["agrees"] and best["read_on"] == "image"):
            if other:
                leave_out()
                continue
            break                                      # the whitened image alone shows echoes beside a strong line
        bnd = _band(best, (H, W), 2.0)
        if any(p != pol and (_beside(q, best) or best["contrast"] < _FAINT * q["contrast"]) for p, q in out + beyond):
            leave_out(bnd)                             # the lit or dark lip of a line already read, or its echo
            continue
        for i, (_p, m) in enumerate(out):              # the rest of a bent line: read again as one
            others = [_band(q[1], (H, W), 2.0) for k, q in enumerate(out) if k != i]
            whole = (_joined_line(m, best, pol, seen, looks, min_len, mw,
                                  np.logical_or.reduce(others) if others else None, inside) if _p == pol else None)
            if whole is None:
                continue
            out[i] = (pol, whole)
            break
        else:
            near = [q[1] for q in out if _beside(q[1], best)]
            if not near or (z >= _TWIN * first and all(_apart(q, best, seen, sgn) for q in near)):
                out.append((pol, best))
        if first is None:
            first = z
        top = max(top, z)
        if not best["is_line"] and not best["border"]:
            break
        taken = bnd if taken is None else (taken | bnd)
        lined = bnd.copy() if lined is None else (lined | bnd)
    silent = []
    if out and out[0][1]["is_line"]:
        on_map = np.zeros((H, W), bool)
        on_map[rr, cc] = True
        more, silent = _read_neighbours(out, pols, on_map, seen, looks, min_len, mw, inside,
                                        max(_Z_MORE, weak_z, _MORE * top), white)
        out += more[:max(0, _MAX_LINES - len(out))]
    if len(out) + len(silent) > 1:                     # read again with the other lines left out of the background
        bands = [_band(q[1], (H, W), 0.75) for q in out + silent]
        for i, (p, m) in enumerate(out):
            ctr, u, _nrm = m["frame"]
            ts, (a, b) = m["path"][0], m["steps"]
            others = np.logical_or.reduce([bands[k] & ~bands[i] for k in range(len(bands)) if k != i])
            again = _measure(seen, (math.atan2(u[0], u[1]), 0.0, ts[a], ts[b], ctr), (ts[a], ts[b]),
                             1.0 if p == "dark" else -1.0, min_len, mw,
                             find=[q[4] for q in looks if q[0] == m["read_on"]][0], half=m["half_window"],
                             path=m["path"], taken=others, blank=True,
                             also=white if m["read_on"] == "image" else None, inside=inside,
                             wide=m["width_px"] if m["width_px"] >= 5.0 else 0.0)
            if again is not None and not again.get("outside") and again["is_line"] and again["length_px"] >= 0.8 * m["length_px"]:
                again.update({k: m[k] for k in ("read_on", "agrees", "line_z", "rival", "parts")})
                out[i] = (p, again)
    # a direction that rivals the first one is settled when it was read as a line of its own
    if out:
        # a wide mark holds a chord of width / sin(20 deg) at 20 degrees to it: that much is no rival
        m = out[0][1]
        own = 1.1 * math.sqrt(2.92 * m["width_px"] / m["length_px"]) if m["width_px"] >= 5.0 else 0.0
        out[0][1]["open"] = bool(out[0][1]["rival"] > max(_RIVAL, own) and len(out) == 1 and out[0][1]["parts"] == 1)
        for q in out[1:]:
            q[1]["open"] = False
    return out, left_out


_INNER = ("is_line", "noise", "half_window", "map_len", "zmean", "blurred", "path", "steps", "frame", "cut", "line_z", "rival",
          "agrees", "open", "parts", "crowded", "hidden", "border")
_UNSURE = "not settled: "


def _note_of(m, n_in_region, weak_z=_Z_WEAK):
    """What a reader must know about one measured line."""
    out = []
    if m["line_z"] < weak_z:
        out.append("it runs along the lines of the background and is not clearly stronger (%.0f sigmas)" % m["line_z"]
                   if weak_z > _Z_WEAK else "it is hardly above the noise (%.0f sigmas)" % m["line_z"])
    if m["open"]:
        out.append("another direction is nearly as strong (%.0f %%)" % (100 * m["rival"]))
    if not m["agrees"]:
        out.append("the line followed is not the stretch found first")
    s = _UNSURE + "; ".join(out) if out else ""
    more = []
    if m["cut"]:
        more.append("an end is at the image border: the line may go on")
    if m["border"]:
        more.append("an end is at the border of the region inspected: the line goes on outside")
    if m["hidden"]:
        more.append("it may go on for up to %d px along a streak of the background" % m["hidden"])
    if m["crowded"]:
        more.append("another line is too close to read the width and the depth")
    if m["parts"] > 1:
        more.append("one bent line put together from %d straight pieces that meet" % m["parts"])
    if n_in_region > 1:
        more.append("%d lines in one region of the map" % n_in_region)
    return "; ".join([q for q in [s] + more if q])


def _nearest_line(rr, cc, meas):
    """For every pixel the index of the nearest of the measured lines (distance to the segment)."""
    d = []
    for m in meas:
        p, q = (np.asarray(e, float) for e in m["ends_rc_px"])
        v = q - p
        k = np.clip(((rr - p[0]) * v[0] + (cc - p[1]) * v[1]) / max(float(v @ v), 1e-9), 0.0, 1.0)
        d.append(np.hypot(rr - p[0] - k * v[0], cc - p[1] - k * v[1]))
    return np.argmin(np.stack(d), axis=0)


def _along_border(mask, inside):
    """Whether a region of the map runs along the border of the inspected part for half its length or more: a line
    outside reaches in like that through the blur of the map."""
    rr, cc = np.nonzero(mask)
    H, W = mask.shape
    at = np.zeros(rr.size, bool)
    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        r, c = rr + dr, cc + dc
        ok = (r >= 0) & (r < H) & (c >= 0) & (c < W)
        at[ok] |= ~inside[r[ok], c[ok]]
    return bool(np.count_nonzero(at) >= 0.5 * max(np.ptp(rr), np.ptp(cc)) + 1)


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
            "ends_err_px": (0.3 * length / 0.85 * 0.5,) * 2, "length_px": length, "length_err_px": 0.3 * length / 0.85 * 0.5, "width_px": nan, "width_err_px": nan,
            "depth_px": nan, "depth_err_px": nan,
            "angle_deg": ang, "angle_err_deg": nan, "contrast": nan, "contrast_err": nan, "straightness_px": nan,
            "continuity": nan, "gaps": -1, "noise": nan, "read_on": "map", "half_window": nan, "map_len": length,
            "is_line": bool(length >= min_len and length >= 3.0 * width)}


def line_defects(image, false_per_image=0.1, *, score_map=None, threshold=None, reference=None, polarity="both",
                 region=None, min_length_px=None, max_width_px=24.0, widths_px=(1.0, 3.0), lengths_px=(16, 32, 64),
                 background_px=8.0, n_directions=None, segments=4, kth=None, search="normal"):
    """Find line defects such as scratches and cracks and measure each one: ends, length, width, contrast and direction, with
    error bands.

    Limits on photographs of real surfaces, without good images: of 369 marked lines on metal, concrete, plaster and wood the default covered half or
    more of 19, and ``search="thorough"`` of 36. Of 87 photographs without a scratch 32 and 58 got at least one line. The better numbers
    under *search* are from drawn pictures. An answer without a line does not mean a good part: try it on your own photographs first
    (docs/LINE_DEFECTS.en.md).

    Parameters
    ----------
    image : 2-D gray image (finite).
    false_per_image : false regions accepted per image like this one, > 0 (with ``reference`` or neither).
    score_map, threshold : a map of the image's shape (higher = more anomalous) and the threshold to cut it at;
        the regions are its 8-connected parts above it (3 px or more). Give both or neither.
    reference : 3 or more good images, or ``line_reference`` of them.
    polarity : ``"dark"``, ``"light"`` or ``"both"``: which lines to keep (a region's polarity is the sign of the
        smoothed image minus its background in the region).
    region : boolean image of the image's shape; only lines whose centre is inside it count, up to its border.
    min_length_px : shortest line (default the shortest of ``lengths_px``).
    max_width_px : widest line measured across (the profile spans twice this).
    widths_px, lengths_px, background_px, n_directions, segments, kth : the line score (``scratches``).
    search : ``"normal"``, or ``"thorough"``: fewer missed scratches for more false ones and more time. Measured without
        good images on drawn pictures (for real ones see above), a scratch counting as found when the labels (2 px wider) cover 30 % of its true
        centre line: missed 57 of 626 (normal 316), 30 of 116 beside edges (109), 16 of 29 on plates with holes (22); a
        false line on 41 of 360 pictures without a scratch (normal 21), 11 of the 41 with letters: do not use it on
        pictures with letters. Waiting time 1.9 times in the median and up to 4 times on pictures with edges or letters,
        1.1 times on others. Every line of the normal search is in the answer. On parts with
        letters ``reference`` is the better way; on plates with rows of holes it misses more than ``"thorough"``.

    Returns
    -------
    dict with ``lines`` (list of dicts: ``label``, ``polarity``, ``ends_rc_px`` and ``ends_err_px``, ``length_px`` and
    ``length_err_px``, ``width_px`` and ``width_err_px`` (NaN under 2 px), ``angle_deg`` and ``angle_err_deg``,
    ``contrast`` and ``contrast_err`` (gray levels), ``straightness_px``, ``continuity``, ``gaps``, ``area_px``,
    ``depth_px`` and ``depth_err_px`` (contrast times width, gray levels x px), ``read_on``, ``note``, ``score``,
    ``expected_false`` where the threshold was counted), ``other_regions`` (regions above the threshold
    that are not line-shaped: ``center_rc_px``, ``area_px``, ``score``, ``polarity``, ``reason``), ``labels`` (int32: 1..n the
    lines, 0 elsewhere), ``score`` (the map cut), ``threshold``, ``notes``, ``checked``, ``polarity`` (as asked) and
    ``unexamined``: without good images, how many places stand out of the noise (z over 7) but lie under the threshold (a
    note says so; None with ``reference`` or ``score_map``). It is no sign of a missed scratch: about half of the photographs without
    a scratch have such places too. With ``search="thorough"`` also ``detectable`` (else None): how
    faint a line this answer would still show (``contrast`` in gray levels from which a straight line ``length_px`` = 30
    long and ``width_px`` = 2 wide is found in about 9 of 10 cases, ``contrast_worst`` in the hardest direction; None with
    ``score_map``; without a line the first note says it too), and each line has ``contrast_peak``, ``contrast_resolved``
    and ``width_est_px`` (see the module text).
    """
    op = "line_defects"
    thorough = _sc._check_search(op, search)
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
    expected = cut = left = None
    alone = thorough and score_map is None and reference is None     # what a single image needs besides
    if score_map is not None:
        m = np.asarray(score_map, dtype=np.float64)
        if m.shape != (H, W) or not np.all(np.isfinite(m)):
            raise ValueError("%s: score_map must be a finite map of the image's shape %s" % (op, (H, W)))
        t = float(threshold)
        kind = np.asarray(score_map).dtype
        if kind.kind == "f" and kind.itemsize < 8 and math.isfinite(t):
            t = float(kind.type(t))                    # cut as ``score_map > threshold`` does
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
        with ThreadPoolExecutor(max_workers=1) as ex:                  # the two maps at the same time
            pd_map = ex.submit(_pd_map, a, reference["model"])
            zl, noise = _line_maps(flat, reference["gain"], st)
            zpd = (pd_map.result() - reference["centre"]) / reference["scale"]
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
        a_, b_ = reference["ab_line"][polarity]            # the z at which the line score alone reaches t
        cut = {q: -(t + a_) / b_ for q in (("dark", "light") if polarity == "both" else (polarity,))}
        source = ("%d good images: the patch map and the whitened line score joined, counted on good images left "
                  "out" % reference["n_images"])
    else:
        # one polarity at a time, the other as its null (half the false count each with "both"); the line score
        # of both polarities is computed once
        pols = ("dark", "light") if polarity == "both" else (polarity,)
        zmaps, noise = _sc._own_maps(flat, st, ("dark", "light"), thorough)
        lab = np.zeros((H, W), np.int32)
        s = np.full((H, W), -50.0)
        ts_, n_out = {}, {}
        for q in ("dark", "light"):
            null = "light" if q == "dark" else "dark"
            if thorough:
                ts_[q], _ab, _fit, n_out[q] = _sc._own_tail(zmaps[null], fpi / len(pols))
            else:
                ts_[q], n_out[q] = _sc._tail([zmaps[null]], fpi / len(pols))[0], 0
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
        cut = {q: ts_[q] for q in pols}
        if thorough:                                     # what the normal search reads, to be in the answer too
            zn = _sc._own_maps(flat, st, ("dark", "light"), False)[0] if noise["blocks"] else zmaps
            tn = {q: _sc._tail([zn["light" if q == "dark" else "dark"]], fpi / len(pols))[0] for q in pols}
            lab_n, s_n = np.zeros((H, W), np.int32), np.full((H, W), -50.0)
            for q in pols:
                if float(zn[q].max()) > tn[q]:
                    lq, kq, _ = _sc._hysteresis(zn[q], tn[q])
                    ok_ = kq[lq] & inside & (lab_n == 0)
                    lab_n[ok_] = lq[ok_] + int(lab_n.max())
                s_n = np.maximum(s_n, zn[q] - ts_[q])      # over the threshold of this answer
        left = _sc._unexamined([(zmaps[q], ts_[q]) for q in pols], lab > 0, None if region is None else inside)
        if left and not thorough:
            notes.append(_sc._unexamined_note(left))
        ts_ = [ts_[q] for q in pols]
        n = int(lab.max())
        keep = np.zeros(n + 1, bool)
        keep[1:] = np.bincount(lab.ravel(), minlength=n + 1)[1:] > 0
        t = 0.0
        source = ("the line score of this image, threshold z %s from the opposite polarity (no good images); score "
                  "is z over that threshold" % " and ".join("%.1f" % x for x in ts_)) + _sc._taken_out(max(n_out[q] for q in pols))
        if region is not None:
            notes.append("without good images the threshold is counted on the whole image, not only the region")
    # where lines are looked for: the image whitened by the good images, and the image itself
    looks = [("image", smooth) + _sigma(smooth) + (smooth0,)]
    if white is not None:
        looks.append(("whitened image", white) + _sigma(white) + (white,))
    labels = np.zeros((H, W), np.int32)
    lines = []
    only = None if region is None else inside
    weak_z = max(_Z_WEAK, reference.get("line_z", 0.0)) if isinstance(reference, dict) else _Z_WEAK

    def read(regions, ids, score, bent, wide_at=math.inf):
        """The regions *ids* read as lines -> (the lines, the others, how often each reason was given)."""
        found, others, told = [], [], {}
        for idx in ids:
            mreg = regions == idx
            sc_ = float(score[mreg].max())
            rr, cc = np.nonzero(mreg)
            # a lit scratch can show light on one side and dark on the other: read it both ways when either is asked
            tries = ("dark", "light") if polarity == "both" else (polarity,)
            got, left_out = _read_region(mreg, tries, seen, looks, min_len, mw, weak_z, only,
                                         wide_at, bent)
            got = [g for i, g in enumerate(got) if g[1]["is_line"] or i == 0]
            why = ("the line lies outside the region inspected; only its blur in the map reaches inside"
                   if left_out["outside"] else
                   "a band between two edges that are not parallel, not a line of one width"
                   if left_out["bands"] and not left_out["edges"] else
                   _SPOT_WHY if not left_out["edges"] else
                   "the edge between two gray levels (a part's step), not a groove or a ridge"
                   + ("" if only is None else "; it may be the flank of a line outside the region inspected"))
            if not got and any(left_out.values()):
                pol = "dark" if float(np.mean(smooth[mreg])) <= 0 else "light"
            elif not got and only is not None and _along_border(mreg, only):
                why = "the image shows no line here and the region lies along the border of the part inspected"
                pol = "dark" if float(np.mean(smooth[mreg])) <= 0 else "light"
            elif not got:
                pol = "dark" if float(np.mean(smooth[mreg])) <= 0 else "light"
                meas = _from_map(mreg, min_len) if (polarity == "both" or pol == polarity) else None
                if meas is not None:
                    meas["note"] = "the image does not show a line here: the extent is the map region's own"
                got = [(pol, meas)] if meas is not None else []
            if not got or not got[0][1]["is_line"]:
                others.append({"center_rc_px": (float(rr.mean()), float(cc.mean())), "area_px": int(mreg.sum()),
                               "score": sc_, "polarity": got[0][0] if got else pol, "reason": why})
                told[why] = told.get(why, 0) + 1
                continue
            near_of = _nearest_line(rr, cc, [g[1] for g in got]) if len(got) > 1 else np.zeros(rr.size, int)
            found += [[rr[near_of == i], cc[near_of == i], sc_, g[0], g[1], len(got)] for i, g in enumerate(got)]
        if len(found) <= 300:
            found = _join_across(found, seen, looks, min_len, mw, only)
        return found, others, told

    found, others, told = read(lab, np.flatnonzero(keep), s, alone, 6.0 * max(st["scales"]) if alone else math.inf)
    if alone and 1 < len(found) <= 300:
        found, echoes = _once(found, seen, st["background_px"])
        if echoes:
            notes.append("%d faint reading%s of the other polarity beside a stronger line left out: what the background "
                         "removed under that line leaves beside it" % (echoes, "" if echoes == 1 else "s"))
    known, apart = [], 0
    if alone and lab_n.any():
        found, others, known = _with_known(found, others, read(lab_n, np.unique(lab_n[lab_n > 0]), s_n, False)[0], (H, W))
        told = {why: sum(q["reason"] == why for q in others) for why in told}
        told = {why: n_ for why, n_ in told.items() if n_}
    if alone and found:
        doubt = _doubtful(found, others, any("edge" in why for why in told), max(_sigma(flat)[1], 0.5 * float(np.std(flat))),
                          float(np.std(flat)), flat.size)
        doubt = [None if any(q is g for g in known) else why for q, why in zip(found, doubt)]
        apart = sum(why is not None for why in doubt)
        for q, why in zip(found, doubt):
            if why is not None:
                p = np.stack(q[:2]) if q[0].size else np.array(q[4]["ends_rc_px"]).T        # none left by its neighbours
                others.append({"center_rc_px": tuple(p.mean(1).tolist()), "area_px": int(q[0].size),
                               "score": q[2], "polarity": q[3], "reason": why})
                told[why] = told.get(why, 0) + 1
        found = [q for q, why in zip(found, doubt) if why is None]
        found.sort(key=lambda q: not any(q is g for g in known))       # pixels that two lines share go to these
    if alone and (len(others) >= _CROWD * max(1.0, flat.size / 36000.0) or _LETTERS_WHY in told or _EDGE_WHY in told):
        notes.insert(0, "many edges, letters or patterns in this picture: what looks like them is in other_regions and not in "
                        "lines, and a scratch among them can be there too; pass good images (reference=) or look at a part "
                        "of the picture (region=)")
    for rr, cc, sc_, pol, meas, k in found:
        new = len(lines) + 1
        free = labels[rr, cc] == 0
        labels[rr[free], cc[free]] = new
        if "note" not in meas:                         # a line read off the map only carries its note already
            meas["note"] = _note_of(meas, k, max(_Z_WEAK, _background_z(reference, meas["angle_deg"])
                                                          if isinstance(reference, dict) else 0.0))
        if thorough:
            _true_contrast(meas)
        for q in _INNER:
            meas.pop(q, None)
        meas.update({"label": new, "polarity": pol, "area_px": int(rr.size), "score": sc_,
                     "expected_false": (math.exp(expected[0] + expected[1] * sc_) if expected else float("nan"))})
        lines.append(meas)
    unsure = [q["label"] for q in lines if q["note"].startswith(_UNSURE)]
    if unsure:
        notes.append("line%s %s: the image does not settle which line was found (see the line's note); check %s by eye "
                     "before using the length, width and angle" % ("" if len(unsure) == 1 else "s", ", ".join(
                         map(str, unsure[:20])), "it" if len(unsure) == 1 else "them"))
    for why, k in told.items():
        if why == "not line-shaped":
            why = "not line-shaped (shorter than %g px or under 3 times as long as wide)" % min_len
        notes.append("%d region%s above the threshold left out of the lines, see other_regions: %s"
                     % (k, "" if k == 1 else "s", why))
    vis = None if cut is None or not thorough else _sc._visible(noise["raw"], cut, st["background_px"], st["segments"], st["kth"],
                                                st["n_directions"], reference["gain"] if reference is not None else None,
                                                _sc._gray_step(image))
    if thorough and others:                              # never "no line, none this strong was missed" with these unseen
        notes.insert(0, ("%d line%s set apart as letters, a pattern or edges, and may be scratches: look at other_regions"
                         % (apart, " was" if apart == 1 else "s were") if apart else
                         "%d place%s above the threshold %s not given as lines: look at other_regions"
                         % (len(others), "" if len(others) == 1 else "s", "is" if len(others) == 1 else "are"))
                     + ("" if lines else "; no other line was found"))
    elif thorough and not lines:
        notes.insert(0, _sc._none_note("line" if polarity == "both" else "%s line" % polarity, vis))
    checked = [source + ("" if region is None else ", inside the region (%.0f %% of the image)" % (100 * frac)),
               "lines followed in the image smoothed by 0.7 px%s, widths and depths read in the image itself, across "
               "up to %g px" % (" and whitened by the good images" if reference is not None else "", mw)]
    return {"lines": lines, "other_regions": others, "labels": labels, "score": s, "threshold": float(t),
            "notes": notes, "checked": checked, "polarity": polarity, "detectable": vis,
            "unexamined": left}
