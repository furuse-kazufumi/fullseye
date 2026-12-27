"""Colour constancy: the colour of the light from an image, and white balance that takes it out.

``illuminant_estimate(rgb, method=...)`` says what colour the light is, as linear RGB scaled to green = 1, with the
gains that undo it (``1 / illuminant``), from:

* ``"reference"``: a grey card or a white part, ``reference=`` its mask: the mean of the unsaturated pixels there.
  The way to use when the setup allows one; without it every method below assumes something about the scene;
* ``"gray_world"``: the scene averages to grey (Buchsbaum 1980);
* ``"shades_of_gray"``: the Minkowski ``p``-norm of each channel (Finlayson and Trezzi 2004; ``p=1`` is the grey
  world, large ``p`` the brightest pixels; default 6);
* ``"gray_edge"``: the edges average to grey: the ``p``-norm of the gradient magnitude per channel after a Gaussian
  of ``sigma`` px (van de Weijer, Gevers and Gijsenij 2007);
* ``"white_patch"``: the ``percentile`` of each channel (the brightest surfaces are white).

The light mixes with the surfaces in linear RGB, so an sRGB image (``encoding="srgb"``, the default) is linearised
first and white-balanced in linear RGB (a diagonal, von Kries correction), then encoded again.

It refuses or warns where a single colour of light cannot be read:

* saturated pixels (any channel at ``saturation`` or above, default 0.98) are left out: a clipped highlight has
  lost the light's colour. A reference that is more than half saturated is refused; over 5 % saturated in what was
  used gives a note;
* mixed light (daylight from a window and a lamp; two lamps): with several references (``reference=`` a label image,
  1, 2, ... one per card) their lights are compared, and more than ``mixed_deg`` (default 3 degrees) apart says mixed
  light for sure, and ``white_balance`` refuses that estimate. Without one, the method is run on ``tiles`` x
  ``tiles`` pieces and a plane in (row, col) is fitted to the pieces' log chromaticities: a trend that the scene's
  own scatter does not explain (permutation p <= 0.002) and that moves the light by more than ``mixed_deg`` looks
  like mixed light, though a scene whose colours change from one side to the other looks the same: of 120 photographs
  under one light (Cube++) 6 to 30 were taken for mixed, depending on the method, so ``white_balance`` warns there
  and goes on;
* a card that does not see one light all over (another light's shadow, a reflection of the part, a mask that is off
  the card), also in a pattern as fine as the shadows of slats; a flat top below ``saturation`` (a picture that clips at
  235 of 255); a card too dark to read, which is left out of the comparison of several: a note, and ``for_pass_fail``
  False. What the image cannot show is listed in ``not_checked``;
* an integer image whose values would fit a smaller scale (12-bit data in 16 bit, or a dark 16-bit picture: the values do
  not tell). ``full_scale=`` settles it: 4095, or 65535. Without it an sRGB image is not fit for a pass / fail, because
  the wrong scale bends its colours; in linear data the scale cancels, and only a card near the smaller scale's end is.

Of 600 drawn pictures of a good card each, 0 were turned down with plain noise, 26 after a JPEG (quality 75 to 97) and 83
after strong noise reduction: its coloured blotches look like a second light. Use the camera's raw or lightly processed
picture.

``for_pass_fail`` is about the light. A part can be clipped under a well read light: ``clipped`` counts such pixels and
says where they are, and ``white_balance`` warns.

``white_balance(rgb, illuminant)`` applies the correction, and with ``card_value=`` also brings the card to a fixed
brightness, so that a change of the exposure goes too.

**For a pass / fail on colour** use a card, never the card-free methods: on their own they move the colours more than
the light did (120 parts under the reference light: 46 to 58 judged as before, against 120 with no correction).
And a card is grey: it cannot show that two lamps of the same colour have different spectra. After a perfect correction
by the card, 42 surfaces with measured reflectances still differ from the same surfaces under D65 by this much
(Delta E 2000, median / 90 %): D50 0.9 / 1.7, a white phosphor LED 1.7 / 3.4, fluorescent FL2 5.6 / 9.6, incandescent
A 5.7 / 8.5. So keep the type of lamp, or photograph a good part next to the card under the same light and compare with
that: ``examples/color_inspection_under_changing_light.py`` shows both, with the width that is left.
"""
from __future__ import annotations

import math
import warnings

import numpy as np

#: Permutation p at or below which a trend of the light across the image counts (999 permutations: at most one
#: permutation as strong as the image). One light: 0 to 2 of 30 scenes flagged per method (notes, round 171).
_MIXED_P = 0.002

#: A card whose pieces see lights further apart than this (degrees), and further than their noise explains, is not
#: under one light. One degree is about 0.4 Delta E 2000 (D65 against D50: 11 degrees, 4.3).
_CARD_DEG = 1.0

#: A channel of a grey card is clipped when the others scatter by this many times what its own pile-up allows.
_WIDER = 3.0

#: Codes by which the mean colour of a group of pixels may be off: rounding does 0.5 at most, a JPEG more (quality 75: 2.5).
_ROUNDING = 2.5

_METHODS = ("reference", "gray_world", "shades_of_gray", "gray_edge", "white_patch")


#: The full scales that pictures come in, 8 to 16 bit.
_SCALES = (255, 1023, 4095, 16383, 65535)


def _rgb(a, op, name="rgb", full_scale=None):
    x = np.asarray(a)
    if x.ndim != 3 or x.shape[2] != 3 or x.shape[0] < 2 or x.shape[1] < 2:
        raise ValueError("%s: %s must be an (H, W, 3) image (got shape %s)" % (op, name, getattr(x, "shape", None)))
    if full_scale is not None:
        if isinstance(full_scale, bool) or not (isinstance(full_scale, (int, float, np.integer, np.floating))
                                                and 0 < full_scale < math.inf):
            raise ValueError("%s: full_scale must be a positive number, the value that stands for 1 (got %r)"
                             % (op, full_scale))
        if x.max() > full_scale:
            raise ValueError("%s: the largest value of %s is %g, above full_scale=%g" % (op, name, x.max(), full_scale))
        x = x.astype(np.float64) / float(full_scale)
    elif np.issubdtype(x.dtype, np.integer):
        x = x.astype(np.float64) / np.iinfo(x.dtype).max
    x = np.asarray(x, dtype=np.float64)
    if not np.all(np.isfinite(x)) or x.min() < -1e-6 or x.max() > 1 + 1e-6:
        raise ValueError("%s: %s must be finite and in [0, 1] (integers are scaled by their dtype)" % (op, name))
    return np.clip(x, 0.0, 1.0)


def _to_linear(x, encoding, op):
    if encoding == "linear":
        return x
    if encoding == "srgb":
        import gfx2d                                                      # noqa: PLC0415
        return gfx2d.srgb_to_linear(x)
    raise ValueError("%s: encoding must be 'srgb' or 'linear' (got %r)" % (op, encoding))


def _from_linear(x, encoding):
    if encoding == "linear":
        return x
    import gfx2d                                                          # noqa: PLC0415
    return gfx2d.linear_to_srgb(np.clip(x, 0.0, 1.0))


def _code_step(raw, x, full_scale):
    """The distance of two neighbouring codes in *x* (0: not rounded, as far as the values show)."""
    if np.issubdtype(raw.dtype, np.integer):
        return 1.0 / float(np.iinfo(raw.dtype).max if full_scale is None else full_scale)
    for t in _SCALES:
        if np.all(np.abs(x * t - np.rint(x * t)) < 1e-6 * max(1.0, t / 255.0)):
            return 1.0 / t
    return 0.0


def _lin_step(level, step, encoding):
    """What one code *step* is in linear light at the linear *level* (array)."""
    if encoding == "linear" or step == 0:
        return np.full(np.shape(level), float(step))
    v = np.asarray(level, float)
    v = _from_linear(np.repeat(v.reshape(1, -1, 1), 3, axis=2), encoding)[0, :, 0].reshape(v.shape)
    return step * np.where(v <= 0.04045, 1 / 12.92, 2.4 / 1.055 * ((v + 0.055) / 1.055) ** 1.4)


def _where(bad):
    """How many pixels, which channels and where, of an (H, W, 3) boolean image."""
    any_ = bad.any(axis=2)
    n = int(any_.sum())
    r, c = np.nonzero(any_)
    return {"count": n, "share": n / any_.size, "by_channel": [int(v) for v in bad.sum(axis=(0, 1))],
            "box": (int(r.min()), int(c.min()), int(r.max()) + 1, int(c.max()) + 1) if n else None}


def _gauss_grad(ch, sigma):
    """Gradient magnitude of one channel after a Gaussian of *sigma* (separable, reflected edges)."""
    r = max(1, int(math.ceil(3 * sigma)))
    t = np.arange(-r, r + 1, dtype=np.float64)
    g = np.exp(-0.5 * (t / sigma) ** 2)
    g /= g.sum()
    dg = t * np.exp(-0.5 * (t / sigma) ** 2)
    dg /= np.sum(dg * t)                                 # a ramp of slope 1 gives 1

    def conv(a, k, axis):
        p = np.pad(a, [(r, r) if i == axis else (0, 0) for i in range(2)], mode="reflect")
        out = np.zeros_like(a)
        for i, kv in enumerate(k):
            sl = [slice(None), slice(None)]
            sl[axis] = slice(i, i + a.shape[axis])
            out += kv * p[tuple(sl)]
        return out

    gx = conv(conv(ch, g, 0), dg, 1)
    gy = conv(conv(ch, g, 1), dg, 0)
    return np.hypot(gx, gy)


def _edge_field(lin, sat, sigma):
    """Per-channel gradient magnitude (H, W, 3), and where it is free of saturated pixels: the filters reach
    ``ceil(3 sigma)`` px, and the edge of a clipped highlight says nothing about the light."""
    grad = np.stack([_gauss_grad(lin[..., c], sigma) for c in range(3)], axis=-1)
    if not sat.any():
        return grad, np.ones(sat.shape, bool)
    r = max(1, int(math.ceil(3 * sigma)))
    near = sat
    for axis in (0, 1):                                  # a box dilation by r: is there a saturated pixel within r?
        n = near.shape[axis]
        c = np.concatenate([np.zeros_like(np.take(near, [0], axis), int), np.cumsum(near, axis)], axis)
        hi, lo = np.minimum(np.arange(n) + r + 1, n), np.maximum(np.arange(n) - r, 0)
        near = np.take(c, hi, axis) > np.take(c, lo, axis)
    return grad, ~near


def _estimate(lin, use, method, p, percentile):
    """Light colour (3,) from the linear pixels where *use* is True, or None where nothing is left. For gray_edge
    *lin* is the gradient field."""
    if not use.any():
        return None
    px = lin[use]
    if method in ("reference", "gray_world"):
        e = px.mean(0)
    elif method == "white_patch":
        e = np.percentile(px, percentile, axis=0)
    else:                                                                    # shades_of_gray, gray_edge
        e = np.mean(px ** p, axis=0) ** (1.0 / p)
    if not np.all(e > 0):
        return None
    return e / e[1]


def _angle_deg(a, b):
    a = np.asarray(a, float) / np.linalg.norm(a)
    b = np.asarray(b, float) / np.linalg.norm(b)
    return float(np.degrees(np.arccos(np.clip(np.dot(a, b), -1.0, 1.0))))


def _card_check(lin, sel):
    """Does one card see one light? -> (spread_deg, spread_noise_deg, uncertainty_deg, level).

    The card's box is cut into up to 3 x 3 pieces and the pieces' lights are compared: ``spread_deg`` is the widest
    pair, ``spread_noise_deg`` what the pixels' own scatter gives such a pair (3 standard errors of each). A card too
    small for two pieces of 9 px has no spread (NaN). ``uncertainty_deg`` is one standard error of the whole card's
    light; it takes the pixels' noise as independent, which a compressed or denoised picture does not keep."""
    px = lin[sel]
    m = px.mean(0)

    def err(q):                                          # standard error of the light's direction, degrees
        c = q[:, [0, 2]] - q[:, [1]] * (m[[0, 2]] / m[1])               # what is left of R and B after the light
        return float(np.degrees(np.hypot(*(c.std(0) / math.sqrt(len(q)))) / np.linalg.norm(m)))

    r, c = np.nonzero(sel)
    r0, c0 = r.min(), c.min()
    k = [min(3, (v.max() - v.min() + 1) // 3) for v in (r, c)]
    pid = ((r - r0) * k[0] // (r.max() - r0 + 1)) * k[1] + (c - c0) * k[1] // (c.max() - c0 + 1)
    pc = [px[pid == i] for i in range(k[0] * k[1])]
    pc = [(q.mean(0), err(q)) for q in pc if len(q) >= 9 and np.any(q.mean(0) > 0)]     # a channel may be dark
    best, noise = float("nan"), float("nan")
    for i in range(len(pc)):
        for j in range(i + 1, len(pc)):
            d = _angle_deg(pc[i][0], pc[j][0])
            if not d <= best:
                best, noise = d, 3.0 * (pc[i][1] + pc[j][1])
    return best, noise, err(px), m


def _no_light(px):
    """Is there no light to read on these linear pixels: none, or the brightest channel is at 0 on over 30 % of them
    (noise around black, cut off at 0, reads as a light of its own)?"""
    return len(px) == 0 or float((px[:, int(np.argmax(px.mean(0)))] <= 0).mean()) > 0.3


def _two_lights(lin, sel, step, encoding):
    """Do the pixels of one card fall into two groups of different light, however finely they are interleaved?
    -> (found, angle_deg, limit_deg).

    The pieces of ``_card_check`` each average a fine pattern (the shadows of slats) to the same mixture. Here the
    chromaticities of small blocks (1 x 1, 2 x 2, 4 x 4, 1 x 8, 8 x 1) are split in two along their main axis where the
    groups are best separated. Noise splits too, but the two halves of one hump lie about 2.7 times their inner scatter
    apart, whatever the noise's size and reach; two groups count from ``3 + 16 / sqrt(blocks)`` times on (above the
    99.9 % point of Gaussian, heavy-tailed and blurred noise), more than ``_CARD_DEG`` apart, more than the rounding to
    codes can do, and when they move the card's light by more than 0.1 degrees. ``limit_deg``: two lights closer than
    this do not show in the card's noise."""
    r, c = np.nonzero(sel)
    box = (slice(r.min(), r.max() + 1), slice(c.min(), c.max() + 1))
    q, s = lin[box], sel[box]
    whole = lin[sel].mean(0)
    axis = whole / np.linalg.norm(whole)
    best, limit = 0.0, float("nan")
    for a, b in ((1, 1), (2, 2), (4, 4), (1, 8), (8, 1)):
        h, w = q.shape[0] // a, q.shape[1] // b
        if h * w < 24:
            continue
        ok = s[:h * a, :w * b].reshape(h, a, w, b).all(axis=(1, 3))
        m = q[:h * a, :w * b].reshape(h, a, w, b, 3).mean(axis=(1, 3))[ok]
        nrm = np.linalg.norm(m, axis=1)
        m, nrm = m[nrm > 0], nrm[nrm > 0]
        if len(m) > 40000:
            pick = np.random.default_rng(0).choice(len(m), 40000, replace=False)
            m, nrm = m[pick], nrm[pick]
        n = len(m)
        if n < 24:
            continue
        u = m / nrm[:, None]
        u = u - (u @ axis)[:, None] * axis                                # across the card's light: radians, nearly
        u = u - u.mean(0)
        t = u @ np.linalg.eigh(u.T @ u)[1][:, -1]
        o = np.argsort(t, kind="stable")
        t, m = t[o], m[o]
        k = np.arange(1, n)
        low = np.cumsum(t)[:-1]                                           # t sums to 0
        i = int(np.argmax(low ** 2 / (k * (n - k)))) + 1                  # the split with the least scatter inside
        inner = math.sqrt(max(float(np.sum((t[:i] - t[:i].mean()) ** 2) + np.sum((t[i:] - t[i:].mean()) ** 2)), 0.0)
                          / (n - 2))
        need = (3.0 + 16.0 / math.sqrt(n)) * math.degrees(inner)
        limit = np.fmin(limit, max(need, _CARD_DEG))
        if min(i, n - i) < max(4, 0.05 * n):
            continue
        g = [m[:i].mean(0), m[i:].mean(0)]
        d = _angle_deg(g[0], g[1])
        rounding = sum(_ROUNDING * math.degrees(float(np.linalg.norm(_lin_step(v, step, encoding)) / np.linalg.norm(v)))
                       for v in g)
        shift = _angle_deg(m.mean(0), g[int(n - i > i)])
        if d > max(_CARD_DEG, need, rounding) and shift > 0.1:
            best = max(best, d)
    return best > 0, best, float(limit)


def _mixed_trend(lin, use, method, p, percentile, tiles, mixed_deg):
    """Is there a smooth change of the light's colour across the image? The method is run on each of tiles x tiles
    pieces; the pieces' log chromaticities are fitted by a plane in (row, col). Under one light the pieces scatter
    with the scene's colours and the plane explains little; under two lights it explains much. Significance by
    permuting the pieces' places (999 times, seed 0); detected when p <= 0.002 and the plane's light changes by more
    than *mixed_deg* from one side to the other."""
    H, W = use.shape
    rr = np.linspace(0, H, tiles + 1).astype(int)
    cc = np.linspace(0, W, tiles + 1).astype(int)
    mp = np.full((tiles, tiles, 3), np.nan)
    for i in range(tiles):
        for j in range(tiles):
            sub = np.zeros((H, W), bool)
            sub[rr[i]:rr[i + 1], cc[j]:cc[j + 1]] = True
            if (use & sub).sum() >= 16:
                ej = _estimate(lin, use & sub, method, p, percentile)
                if ej is not None:
                    mp[i, j] = ej
    ok = np.all(np.isfinite(mp), axis=2)
    out = {"detected": False, "spread_deg": float("nan"), "p_value": float("nan"), "map": mp}
    if ok.sum() < 6:
        return out
    ii, jj = np.nonzero(ok)
    y = np.log(mp[ok][:, [0, 2]])                                         # log R/G, log B/G
    X = np.column_stack([np.ones(len(ii)), (ii + 0.5) / tiles - 0.5, (jj + 0.5) / tiles - 0.5])

    def r2(yy):
        beta, *_ = np.linalg.lstsq(X, yy, rcond=None)
        res = yy - X @ beta
        tot = yy - yy.mean(0)
        return 1.0 - float(np.sum(res ** 2)) / max(float(np.sum(tot ** 2)), 1e-300), beta

    obs, beta = r2(y)
    rng = np.random.default_rng(0)
    hits = sum(r2(y[rng.permutation(len(y))])[0] >= obs for _ in range(999))
    pv = (hits + 1) / 1000.0
    corners = np.array([[1, a, b] for a in (-0.5, 0.5) for b in (-0.5, 0.5)])
    lights = [np.array([math.exp(v[0]), 1.0, math.exp(v[1])]) for v in corners @ beta]
    spread = max(_angle_deg(lights[a], lights[b]) for a in range(4) for b in range(a + 1, 4))
    out.update(spread_deg=float(spread), p_value=float(pv), detected=bool(pv <= _MIXED_P and spread > mixed_deg))
    return out


def _flat_top(x, lin, look, saturation, step, encoding, levels):
    """The channels that clip below *saturation* on the looked-at pixels: over a fifth of them sit at exactly the
    image's largest value of that channel while the others still vary there.

    With *levels* (``_clip_levels``) the pixels are of one grey card, and its channels should scatter alike. A Gaussian
    that has a share f of n pixels on its top code and none above is narrower than ``1 / (z(1 - 1 / n) + z(f))`` codes: it
    is clipped when both others scatter by what would be 3 times that here, or brighten together by it, or when a second
    channel stops at the same value and the third does. The count of distinct codes does not enter: three are enough. A value where the whole image is
    clipped counts as well. On a scene (*levels* None) nothing ties the channels; the others must show 4 values or more."""
    from statistics import NormalDist                                     # noqa: PLC0415
    out = []
    top = x.max(axis=(0, 1))
    px, li = x[look], lin[look]
    at = px >= top
    share = at.mean(0)
    pinned = (top > 0) & (top < saturation) & (share > 0.2)
    for c in np.nonzero(pinned)[0]:
        o = [i for i in range(3) if i != c]
        q = li[at[:, c]]
        if levels is None:
            if min(len(np.unique(q[:, i])) for i in o) >= 4 and _cut_off(x, c, top):
                out.append("RGB"[c])
            continue
        n, level = len(px), float(q[0, c])
        z = NormalDist().inv_cdf
        most = 1.0 / (z(1 - 1 / n) + z(min(share[c], 1 - 1 / n)))         # codes
        mean = np.maximum(q.mean(0), 1e-300)
        var = np.maximum(q.var(0) - _lin_step(mean, step, encoding) ** 2 / 12, 0)            # without the rounding's own
        code = max(float(_lin_step(level, step, encoding)), 1e-3 * level)
        here = np.sqrt(var) * np.minimum(1.0, level / mean) / code
        u, v = q[:, o[0]] / mean[o[0]] - 1, q[:, o[1]] / mean[o[1]] - 1
        shade = math.sqrt(max(float(np.mean(u * v)), 0.0)) * level / code              # what both others do together
        twin = [i for i in o if pinned[i] and top[i] == top[c]]
        seen = max(here[[i for i in o if i not in twin[:1]]].min(), shade)
        if levels[c] < saturation or (len(q) >= 9 and seen >= _WIDER * most):
            out.append("RGB"[c])
    return out


def _cut_off(x, c, top):
    """Whether what piles up at the largest value *top* of channel *c* looks cut off, and is not one surface with that
    value: other pixels come up to within 5 % of it (1 % of the pile or more, as the noise and the shading of a clipped
    surface leave them), or another channel stops at the same value."""
    v = x[..., c]
    pile = np.count_nonzero(v >= top[c])
    twin = any(top[i] == top[c] and 5 * np.count_nonzero(x[..., i] >= top[i]) >= pile for i in range(3) if i != c)
    return bool(twin or np.count_nonzero(v >= 0.95 * top[c]) - pile >= max(3, 0.01 * pile))


def _clip_levels(x, saturation, step):
    """The value at which each channel of the image counts as clipped: *saturation*, or below it the channel's largest
    value when many pixels (0.1 %, 9 or more) of different colours pile up there, 4 times what a code holds on average on
    the 4 codes below it, and they look cut off (``_cut_off``) -> (the three values, {channel: (value, pixels)} of those
    that pile up and do not: a surface of one even colour does that as well)."""
    out, open_ = np.full(3, float(saturation)), {}
    tops = x.max(axis=(0, 1))
    for c in range(3):
        top = x[..., c].max()
        if 0 < top < saturation:
            q = x[x[..., c] >= top]
            below = 0 if step == 0 else np.count_nonzero(x[..., c] >= top - 4.5 * step) - len(q)
            if len(q) >= max(9, 1e-3 * x.shape[0] * x.shape[1], below):
                if min(len(np.unique(q[:, i])) for i in range(3) if i != c) >= 4:
                    if _cut_off(x, c, tops):
                        out[c] = top
                    else:
                        open_[c] = (float(top), len(q))
    return out, open_


def _clip_info(x, lin, light, k, levels):
    """What clipping takes from the picture *x* when *light* is divided out -> (dict, (H, W) mask, uncut output)."""
    out = lin * (k / np.asarray(light))[None, None, :]
    was, over = x >= levels, out > 1.0 + 1e-9
    d = _where(was | over)
    d.update(input=_where(was), output=_where(over))
    return d, (was | over).any(axis=2), out


def illuminant_estimate(rgb, method=None, *, reference=None, encoding="srgb", p=6.0, sigma=1.0,
                        percentile=99.0, saturation=0.98, mask=None, tiles=4, mixed_deg=3.0, full_scale=None):
    """Estimate the colour of the light in a picture, from a grey card or from the scene, and say whether it is good enough for
    a pass / fail.

    ``method`` defaults to ``"reference"`` when ``reference=`` is given and to ``"gray_world"`` otherwise.

    Returns ``illuminant`` (linear RGB, green = 1), ``gains`` (``1 / illuminant``), ``method``, ``encoding``,
    ``for_pass_fail`` (True only from a card with nothing wrong found: False means for looks, not for judging a
    part's colour; the first of the ``notes`` says why, or what cannot be told), ``card`` (from a reference: ``level``, the
    mean linear RGB; ``unreadable``, the labels of cards too dark to read; ``uncertainty_deg``, one standard error of the
    light; ``spread_deg``, how far apart the lights on pieces of one card are; ``two_lights_deg``, how far apart two lights
    in a fine pattern on it are, 0 when none is found, and ``two_lights_limit_deg``, what the noise would hide),
    ``clipped`` (the pixels of the whole image that lose their colour: ``count``, ``share``, ``by_channel``, ``box`` = first
    row, first column, last row + 1, last column + 1, or None; the same under ``input``, clipped in the picture, and
    ``output``, above 1 once the light is taken out), ``clip_levels`` (per channel, where the picture counts as clipped),
    ``full_scale``, ``saturated_share`` (of the pixels looked at), ``mixed`` (``detected``, ``spread_deg`` and, without a
    reference, ``p_value`` and ``map``: the pieces' lights, NaN where a piece had nothing; with several references
    ``lights`` in the order of ``labels``, NaN for an unreadable card; None with one reference or ``tiles=1``), ``notes``, ``checked`` and
    ``not_checked`` (what this image cannot show).

    ``full_scale`` is the pixel value that stands for 1, the sensor's upper limit: 4095 for 12-bit data in a 16-bit image,
    65535 to say that a dark 16-bit picture uses the whole scale. Default: the dtype's largest value; floats are in [0, 1].
    For an sRGB picture that stops at 235 of 255 the curve still belongs to 255: use ``saturation=235 / 255`` there.
    """
    op = "illuminant_estimate"
    x = _rgb(rgb, op, full_scale=full_scale)
    if method is None:
        method = "gray_world" if reference is None else "reference"
    if method not in _METHODS:
        raise ValueError("%s: method must be one of %s (got %r)" % (op, ", ".join(_METHODS), method))
    for nm, v, lo, hi in (("p", p, 1.0, 64.0), ("sigma", sigma, 0.3, 32.0), ("percentile", percentile, 50.0, 100.0),
                          ("saturation", saturation, 0.5, 1.0), ("mixed_deg", mixed_deg, 0.1, 45.0)):
        if not (isinstance(v, (int, float)) and lo <= float(v) <= hi):
            raise ValueError("%s: %s must be in [%g, %g] (got %r)" % (op, nm, lo, hi, v))
    if not (isinstance(tiles, int) and 1 <= tiles <= 16):
        raise ValueError("%s: tiles must be an integer in [1, 16] (got %r)" % (op, tiles))
    H, W = x.shape[:2]
    look = np.ones((H, W), bool)
    if mask is not None:
        look = np.asarray(mask)
        if look.shape != (H, W) or look.dtype != bool or not look.any():
            raise ValueError("%s: mask must be a boolean image of the image's shape with a pixel in it" % op)
    if method == "reference":
        if reference is None:
            raise ValueError("%s: method 'reference' needs reference=, the mask of a grey card or a white part" % op)
        ref = np.asarray(reference)
        if ref.shape != (H, W) or not (ref.dtype == bool or np.issubdtype(ref.dtype, np.integer)):
            raise ValueError("%s: reference must be a boolean or integer image of the image's shape" % op)
        ref_lab = ref.astype(np.int64) if ref.dtype == bool else np.where(ref > 0, ref, 0).astype(np.int64)
        labels = [int(v) for v in np.unique(ref_lab) if v > 0]            # a 0 / 255 mask is one card, not 255
        n_ref = len(labels)
        if n_ref < 1 or min((ref_lab == v).sum() for v in labels) < 9:
            raise ValueError("%s: reference must hold 9 or more pixels (True, or labels 1, 2, ... for several "
                             "cards), each card" % op)
        look = look & (ref_lab > 0)
        if min((look & (ref_lab == v)).sum() for v in labels) < 9:
            raise ValueError("%s: mask leaves fewer than 9 pixels of a card" % op)
    else:
        n_ref = 0
    if method != "reference" and reference is not None:
        raise ValueError("%s: reference= is for method 'reference' (got method %r)" % (op, method))
    lin = _to_linear(x, encoding, op)
    sat = np.any(x >= saturation, axis=2)
    use = look & ~sat
    share = float(sat[look].mean()) if look.any() else 0.0
    notes, bad = [], []                                  # bad: what makes a pass / fail unsafe
    for v in (labels if method == "reference" else ()):
        sv = float(sat[look & (ref_lab == v)].mean())
        if sv > 0.5:
            raise ValueError("%s: %.0f %% of the reference%s is saturated (a channel at %g or more): its colour is "
                             "lost; lower the exposure"
                             % (op, 100 * sv, "" if n_ref == 1 else " (card %d)" % v, saturation))
    raw = np.asarray(rgb)
    step = _code_step(raw, x, full_scale)
    grey = method == "reference"                         # each card by itself: two cards may be under two lights
    levels, piles = _clip_levels(x, float(saturation), step)
    low = np.array([piles[c][0] if c in piles else levels[c] for c in range(3)])      # on a grey card a pile needs no more proof
    seen = [_flat_top(x, lin, look & (ref_lab == v), float(saturation), step, encoding, low) for v in labels] if grey \
        else [_flat_top(x, lin, look, float(saturation), step, encoding, None)]
    flat = [c for c in "RGB" if any(c in f for f in seen)]
    if flat:
        bad.append("channel %s stops at one value below saturation=%g on over a fifth of the pixels looked at: it looks "
                   "clipped there and the light's colour is wrong; lower the exposure, or saturation= to just below "
                   "that value (%s)" % (" and ".join(flat), saturation,
                                        ", ".join("%.3f" % x[..., "RGB".index(c)].max() for c in flat)))
    unsure = None
    if full_scale is None and np.issubdtype(raw.dtype, np.integer):
        most, full = int(raw.max()), int(np.iinfo(raw.dtype).max)
        fits = [t for t in _SCALES if most <= t and t <= full // 2]       # a smaller scale that would hold it all
        if fits and (full > 65535 or most <= 16383):
            unsure = "the largest value of this %s image is %d, and it was scaled by %d here" % (raw.dtype, most, full)
            say = ("if it holds %d-bit data, divide by %d or give full_scale=%d; if it is only dark, full_scale=%d says so"
                   % (int(math.log2(fits[0] + 1)), fits[0], fits[0], full))
            near = float(np.any(raw[look] >= saturation * fits[0], axis=1).mean())
            if encoding != "linear":                    # the wrong scale bends the sRGB curve
                bad.append("cannot tell whether the light's colour is right: %s; %s. A wrong scale bends sRGB values"
                           % (unsure, say))
            elif near > 0.01:                           # linear: the scale cancels, unless it hides a saturation
                bad.append("cannot tell whether the light's colour is right: %s; %.0f %% of the pixels looked at would be "
                           "saturated at %d; %s" % (unsure, 100 * near, fits[0], say))
            else:
                unsure += ", which does not change the light's colour, but saturation at a lower value would go unseen: " \
                          + say
    if share > 0.05:
        notes.append("%.0f %% of the pixels looked at are saturated and were left out; the light's colour rests on "
                     "the rest" % (100 * share))
    fld = lin
    if method == "gray_edge":
        fld, clean = _edge_field(lin, sat, float(sigma))
        use = use & clean
    if method == "reference":
        dark = [v for v in labels if _no_light(lin[use & (ref_lab == v)])]
        for v in dark:
            bad.append("%s is too dark to read a light from it (black, or lost in the noise at 0)%s"
                       % ("the card" if n_ref == 1 else "card %d" % v,
                          "" if n_ref == len(dark) else "; it was left out and compared with no other card"))
        if 0 < len(dark) < n_ref:
            use = use & ~np.isin(ref_lab, dark)
    e = _estimate(fld, use, method, float(p), float(percentile))
    if e is None:
        raise ValueError("%s: no unsaturated pixel with all three channels above 0 is left to read the light from"
                         % op)
    mixed = card = None
    if method == "reference":
        read = [v for v in labels if v not in dark] or labels
        per = {v: _card_check(lin, use & (ref_lab == v)) for v in read}
        two = {v: _two_lights(lin, use & (ref_lab == v), step, encoding) for v in read}
        card = {"labels": labels, "unreadable": dark, "level": lin[use].mean(0),
                "uncertainty_deg": max(q[2] for q in per.values()),
                "spread_deg": max((q[0] for q in per.values() if q[0] == q[0]), default=float("nan")),
                "two_lights_deg": max(q[1] for q in two.values()),
                "two_lights_limit_deg": max((q[2] if q[2] == q[2] else math.inf) for q in two.values())}
        for v, (sp, noise, se, m) in per.items():
            who = "the card" if n_ref == 1 else "card %d" % v
            if sp > _CARD_DEG and sp > noise:
                bad.append("%s does not see one light: its pieces read lights %.1f degrees apart. A shadow or a second "
                           "light on it, a reflection of the part, or a mask that is partly off the card" % (who, sp))
            elif two[v][0] and not flat:                 # a clipped channel makes two groups as well
                bad.append("%s does not see one light: its pixels fall into two groups %.1f degrees apart. The fine shadow "
                           "of a grid or slats under a second light, a pattern, or something on the card"
                           % (who, two[v][1]))
            if se > 0.5:
                bad.append("%s is small or noisy: one standard error of the light is %.1f degrees; more pixels or more "
                           "light" % (who, se))
            zero = lin[use & (ref_lab == v)] <= 0
            if v not in dark and zero.mean(0).max() > 0.05:
                bad.append("%s is too dark in channel %s: %.0f %% of its pixels are at 0 there and pull the light's colour; "
                           "more light" % (who, "RGB"[int(zero.mean(0).argmax())], 100 * zero.mean(0).max()))
    if method == "reference" and n_ref >= 2:
        lights = np.full((n_ref, 3), np.nan)             # in the order of labels; NaN: nothing to read there
        for i, v in enumerate(labels):
            if v in per and per[v][3][1] > 0:
                lights[i] = per[v][3] / per[v][3][1]
        pairs = [(_angle_deg(per[a][3], per[b][3]), 3.0 * (per[a][2] + per[b][2]))
                 for i, a in enumerate(read) for b in read[i + 1:] if a not in dark and b not in dark]
        spread = max((d for d, _ in pairs), default=float("nan"))
        det = any(d > mixed_deg and d > noise for d, noise in pairs)      # more than the cards' own noise
        if det:
            bad.append("the references see light of different colours (%.1f degrees apart, more than %g): the "
                         "scene has mixed light and one gain cannot fit all of it; white_balance refuses this "
                         "result, use each reference's light on its own part" % (spread, mixed_deg))
        mixed = {"detected": det, "spread_deg": float(spread), "lights": lights, "labels": labels,
                 "p_value": None}
    elif method != "reference" and tiles > 1:
        mixed = _mixed_trend(fld, use, method, float(p), float(percentile), tiles, mixed_deg)
        if mixed["detected"]:
            notes.append("the light's colour changes across the image (%.1f degrees from one side to the other, "
                         "trend p = %.3f): mixed light, or a scene whose own colours change from one side to the "
                         "other, which looks the same to this test (one in four to one in twenty photographs under one "
                         "light). If it is mixed, one gain cannot fit all of it; grey cards in each part (reference=) "
                         "settle it"
                         % (mixed["spread_deg"], mixed["p_value"]))
    if method != "reference":
        bad.insert(0, "for looks only, not for a pass / fail on colour: method %r assumes something about the scene "
                   "(%s), and the parts in view move the answer. For an inspection photograph a grey card or a white part "
                   "along (reference=)" % (method, {"gray_world": "it averages to grey",
                                                    "shades_of_gray": "its p-norm is grey",
                                                    "gray_edge": "its edges average to grey",
                                                    "white_patch": "its brightest surfaces are white"}[method]))
    not_checked = ["whether the values are really %s: the wrong encoding= moves a strong cast by 15 degrees and leaves "
                   "no trace" % ("linear" if encoding == "linear" else "sRGB-encoded")]
    if method == "reference":
        not_checked += ["whether what reference= marks is grey: a tint of it goes into every colour",
                        "the lamp's spectrum: another type of lamp shifts colours that no grey card shows"]
        if n_ref == 1:
            not_checked.append("mixed light: one card sees only the light at its own place; put a second one where the "
                               "light may differ")
        for v in read:
            q = x[use & (ref_lab == v)]
            if np.all(q == q[0]) and np.any(q[0] >= x.max(axis=(0, 1))):
                not_checked.append("whether %s is clipped below saturation=%g: all its pixels have one and the same value, "
                                   "the image's largest" % ("the card" if n_ref == 1 else "card %d" % v, saturation))
        if card["two_lights_limit_deg"] > 3:
            not_checked.append("a second light in a fine pattern on a card%s"
                               % (": too few pixels to see one" if math.isinf(card["two_lights_limit_deg"]) else
                                  ", unless it is more than %.0f degrees off: the noise hides it"
                                  % card["two_lights_limit_deg"]))
    elif not (mixed and mixed["detected"]):
        not_checked.append("mixed light: without cards most of it goes unnoticed")
    if unsure and encoding == "linear" and not any(unsure in b for b in bad):
        not_checked.append("the full scale: " + unsure)
    for c in flat:
        levels["RGB".index(c)] = x[..., "RGB".index(c)].max()
    for c, (v, n) in piles.items():
        if "RGB"[c] not in flat:
            not_checked.append("whether channel %s is clipped at %.3f, below saturation=%g: %d pixels have exactly this value "
                               "and none is a little darker, which one even surface shows as well. They are not counted as "
                               "clipped; if the camera stops there, give saturation=%.3f" % ("RGB"[c], v, saturation, n, v))
    clip = _clip_info(x, lin, e, 1.0, levels)[0]
    if clip["input"]["count"] or clip["output"]["count"]:
        not_checked.append("the parts' own colours: %d pixels of the image are clipped (%d in the picture, %d go above 1 "
                           "when this light is taken out); see clipped, a part there is not right"
                           % (clip["count"], clip["input"]["count"], clip["output"]["count"]))
    return {"illuminant": e, "gains": 1.0 / e, "method": method, "encoding": encoding, "for_pass_fail": not bad,
            "clipped": clip, "clip_levels": levels, "full_scale": full_scale,
            "card": card, "saturated_share": share, "mixed": mixed, "notes": bad + notes,
            "checked": ["%s, linear RGB (%s input), %d pixels used, %d saturated left out"
                        % (method, encoding, int(use.sum()), int((look & sat).sum()))],
            "not_checked": not_checked}


def white_balance(rgb, illuminant, *, encoding=None, card_value=None, full_scale=None, return_info=False):
    """Take the colour of the light out of a picture, in linear light.

    *illuminant*: linear RGB, or the dict of ``illuminant_estimate``. Each channel of the linear image is divided by the light
    scaled to green = 1, clipped to [0, 1] and encoded back.

    ``encoding`` defaults to the estimate's, or to ``"srgb"`` for a light given as 3 values.

    The green channel is left as it is, so a change of the exposure stays (0.7 times the light: Delta E 2000 about 8).
    ``card_value=`` (linear, the card's reflectance, 0.18 for an 18 % card) takes it out as well: the image is scaled so
    that the card of the estimate comes out at that value. It needs an estimate from a reference.

    **Clipped pixels** have lost their colour, however good the card is: those at the sensor's end in the picture (0.98, or
    the ``saturation=`` and ``clip_levels`` of the estimate) and those that go above 1 when the light is taken out. Over
    0.1 % of the pixels give a UserWarning with their number and place. ``return_info=True`` returns ``(image, info)``:
    ``info["clipped"]`` as in ``illuminant_estimate`` (any number of pixels) and ``info["clipped_mask"]``, (H, W), so that
    ``info["clipped_mask"][part].any()`` says whether a part can be judged.

    ``full_scale`` is the value that stands for 1 (see ``illuminant_estimate``); it goes along with the estimate.

    An estimate whose ``for_pass_fail`` is False gives a UserWarning with the reason: the picture may look right, a
    part's colour cannot be judged on it. Mixed light found by several cards is refused.
    """
    op = "white_balance"
    level, levels = None, np.full(3, 0.98)
    if isinstance(illuminant, dict):
        if illuminant.get("method") == "reference" and (illuminant.get("mixed") or {}).get("detected"):
            raise ValueError("%s: the estimate found mixed light (see its notes): one gain cannot fit all of the "
                             "image; pass a light (3 values) for each part yourself" % op)
        e = illuminant["illuminant"]
        was = illuminant.get("encoding")
        if encoding is None:
            encoding = was
        elif was is not None and was != encoding:
            raise ValueError("%s: the light was estimated with encoding=%r, this call says %r" % (op, was, encoding))
        if illuminant.get("for_pass_fail") is False:
            warnings.warn("%s: not for a pass / fail on colour: %s" % (op, "; ".join(illuminant["notes"])), UserWarning,
                          stacklevel=2)
        level = (illuminant.get("card") or {}).get("level")
        levels = np.asarray(illuminant.get("clip_levels", levels), dtype=np.float64)
        told = illuminant.get("full_scale")
        if full_scale is None:
            full_scale = told
        elif told is not None and told != full_scale:
            raise ValueError("%s: the light was estimated with full_scale=%r, this call says %r" % (op, told, full_scale))
    else:
        e = illuminant
    x = _rgb(rgb, op, full_scale=full_scale)
    encoding = "srgb" if encoding is None else encoding
    e = np.asarray(e, dtype=np.float64)
    if e.shape != (3,) or not np.all(np.isfinite(e)) or not np.all(e > 0):
        raise ValueError("%s: illuminant must be 3 positive values (got %r)" % (op, illuminant))
    k = 1.0
    if card_value is not None:
        if level is None:
            raise ValueError("%s: card_value= needs an estimate from a card (illuminant_estimate with reference=)" % op)
        if isinstance(card_value, bool) or not (isinstance(card_value, (int, float)) and 0 < card_value <= 1):
            raise ValueError("%s: card_value must be in (0, 1] (got %r)" % (op, card_value))
        k = float(card_value) / float(level[1])
    clip, where, out = _clip_info(x, _to_linear(x, encoding, op), e / e[1], k, levels)
    if clip["share"] > 1e-3:
        warnings.warn("%s: %.2g %% of the pixels are clipped (%d in the picture, %d go above 1%s), in rows %d to %d, columns "
                      "%d to %d; their colour is not right. return_info=True gives the mask"
                      % (op, 100 * clip["share"], clip["input"]["count"], clip["output"]["count"],
                         "" if card_value is None else " at card_value=%g" % card_value,
                         clip["box"][0], clip["box"][2] - 1, clip["box"][1], clip["box"][3] - 1),
                      UserWarning, stacklevel=2)
    out = _from_linear(np.clip(out, 0.0, 1.0), encoding)
    return (out, {"clipped": clip, "clipped_mask": where}) if return_info else out
