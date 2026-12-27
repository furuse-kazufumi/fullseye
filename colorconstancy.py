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
  the card), a flat top below ``saturation`` (a picture that clips at 235 of 255), 10 to 14 bit data in a 16-bit
  image: a note, and ``for_pass_fail`` False. What the image cannot show is listed in ``not_checked``.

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

_METHODS = ("reference", "gray_world", "shades_of_gray", "gray_edge", "white_patch")


def _rgb(a, op, name="rgb"):
    x = np.asarray(a)
    if x.ndim != 3 or x.shape[2] != 3 or x.shape[0] < 2 or x.shape[1] < 2:
        raise ValueError("%s: %s must be an (H, W, 3) image (got shape %s)" % (op, name, getattr(x, "shape", None)))
    if np.issubdtype(x.dtype, np.integer):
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
    pc = [(q.mean(0), err(q)) for q in pc if len(q) >= 9 and np.all(q.mean(0) > 0)]
    best, noise = float("nan"), float("nan")
    for i in range(len(pc)):
        for j in range(i + 1, len(pc)):
            d = _angle_deg(pc[i][0], pc[j][0])
            if not d <= best:
                best, noise = d, 3.0 * (pc[i][1] + pc[j][1])
    return best, noise, err(px), m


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


def _flat_top(x, look, saturation):
    """The channels that clip below *saturation* on the looked-at pixels: over a fifth of them sit at exactly the
    image's largest value of that channel while the other channels still vary there."""
    out = []
    top = x.max(axis=(0, 1))
    px = x[look]
    for c in range(3):
        at = px[:, c] >= top[c]
        if 0 < top[c] < saturation and at.mean() > 0.2:
            others = px[at][:, [i for i in range(3) if i != c]]
            if min(len(np.unique(others[:, 0])), len(np.unique(others[:, 1]))) >= 4:
                out.append("RGB"[c])
    return out


def illuminant_estimate(rgb, method=None, *, reference=None, encoding="srgb", p=6.0, sigma=1.0,
                        percentile=99.0, saturation=0.98, mask=None, tiles=4, mixed_deg=3.0):
    """The colour of the light in *rgb* -> dict (see the module text).

    ``method`` defaults to ``"reference"`` when ``reference=`` is given and to ``"gray_world"`` otherwise.

    Returns ``illuminant`` (linear RGB, green = 1), ``gains`` (``1 / illuminant``), ``method``, ``encoding``,
    ``for_pass_fail`` (True only from a card with nothing wrong found: False means for looks, not for judging a
    part's colour; the first of the ``notes`` says why), ``card`` (from a reference: ``level``, the mean linear RGB;
    ``uncertainty_deg``, one standard error of the light; ``spread_deg``, how far apart the lights on pieces of one
    card are), ``saturated_share`` (of the pixels looked at), ``mixed`` (``detected``, ``spread_deg`` and, without a
    reference, ``p_value`` and ``map``: the pieces' lights, NaN where a piece had nothing; with several references
    ``lights`` in the order of ``labels``; None with one reference or ``tiles=1``), ``notes``, ``checked`` and
    ``not_checked`` (what this image cannot show).
    """
    op = "illuminant_estimate"
    x = _rgb(rgb, op)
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
    flat = _flat_top(x, look, float(saturation))
    if flat:
        bad.append("channel %s stops at one value below saturation=%g on over a fifth of the pixels looked at: it looks "
                   "clipped there and the light's colour is wrong; lower the exposure, or saturation= to just below "
                   "that value (%s)" % (" and ".join(flat), saturation,
                                        ", ".join("%.3f" % x[..., "RGB".index(c)].max() for c in flat)))
    raw = np.asarray(rgb)
    if np.issubdtype(raw.dtype, np.integer) and np.iinfo(raw.dtype).max >= 32767 and raw.max() <= 16383:
        top = next(t for t in (1023, 4095, 16383) if raw.max() <= t)
        bad.append("the largest value of this %s image is %d: if it holds %d-bit data, divide by %d yourself, for "
                   "it was scaled by %d here, which hides saturation and bends sRGB values"
                   % (raw.dtype, raw.max(), int(math.log2(top + 1)), top, np.iinfo(raw.dtype).max))
    if share > 0.05:
        notes.append("%.0f %% of the pixels looked at are saturated and were left out; the light's colour rests on "
                     "the rest" % (100 * share))
    fld = lin
    if method == "gray_edge":
        fld, clean = _edge_field(lin, sat, float(sigma))
        use = use & clean
    e = _estimate(fld, use, method, float(p), float(percentile))
    if e is None:
        raise ValueError("%s: no unsaturated pixel with all three channels above 0 is left to read the light from"
                         % op)
    mixed = card = None
    if method == "reference":
        per = [_card_check(lin, use & (ref_lab == v)) for v in labels]
        card = {"labels": labels, "level": lin[use].mean(0), "uncertainty_deg": max(q[2] for q in per),
                "spread_deg": max((q[0] for q in per if q[0] == q[0]), default=float("nan"))}
        for v, (sp, noise, se, _) in zip(labels, per):
            who = "the card" if n_ref == 1 else "card %d" % v
            if sp > _CARD_DEG and sp > noise:
                bad.append("%s does not see one light: its pieces read lights %.1f degrees apart. A shadow or a second "
                           "light on it, a reflection of the part, or a mask that is partly off the card" % (who, sp))
            if se > 0.5:
                bad.append("%s is small or noisy: one standard error of the light is %.1f degrees; more pixels or more "
                           "light" % (who, se))
    if method == "reference" and n_ref >= 2:
        lights = np.array([q[3] / q[3][1] for q in per])
        spread = max(_angle_deg(lights[i], lights[j]) for i in range(n_ref) for j in range(i + 1, n_ref))
        det = bool(spread > mixed_deg)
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
    elif not (mixed and mixed["detected"]):
        not_checked.append("mixed light: without cards most of it goes unnoticed")
    return {"illuminant": e, "gains": 1.0 / e, "method": method, "encoding": encoding, "for_pass_fail": not bad,
            "card": card, "saturated_share": share, "mixed": mixed, "notes": bad + notes,
            "checked": ["%s, linear RGB (%s input), %d pixels used, %d saturated left out"
                        % (method, encoding, int(use.sum()), int((look & sat).sum()))],
            "not_checked": not_checked}


def white_balance(rgb, illuminant, *, encoding=None, card_value=None):
    """*rgb* with the light *illuminant* (linear RGB, or ``illuminant_estimate``'s dict) taken out: each channel of
    the linear image divided by the light scaled to green = 1, clipped to [0, 1], encoded back.

    ``encoding`` defaults to the estimate's, or to ``"srgb"`` for a light given as 3 values.

    The green channel is left as it is, so a change of the exposure stays (0.7 times the light: Delta E 2000 about 8).
    ``card_value=`` (linear, the card's reflectance, 0.18 for an 18 % card) takes it out as well: the image is scaled so
    that the card of the estimate comes out at that value. It needs an estimate from a reference, and warns when over
    1 % of the pixels go above 1 and are clipped.

    An estimate whose ``for_pass_fail`` is False gives a UserWarning with the reason: the picture may look right, a
    part's colour cannot be judged on it. Mixed light found by several cards is refused.
    """
    op = "white_balance"
    x = _rgb(rgb, op)
    level = None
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
    else:
        e = illuminant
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
    out = _to_linear(x, encoding, op) * (k / (e / e[1]))[None, None, :]
    if card_value is not None:
        over = float(np.any(out > 1.0, axis=2).mean())
        if over > 0.01:
            warnings.warn("%s: %.0f %% of the pixels go above 1 at card_value=%g and are clipped; their colour is not "
                          "right" % (op, 100 * over, card_value), UserWarning, stacklevel=2)
    return _from_linear(np.clip(out, 0.0, 1.0), encoding)
