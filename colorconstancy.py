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
* mixed light (daylight from a window and a lamp; two lamps): with several references (``reference=`` a label
  image, 1, 2, ... one per card) their lights are compared, and more than ``mixed_deg`` (default 3 degrees) apart
  says mixed light for sure. Without one, the method is run on ``tiles`` x ``tiles`` pieces and a plane in (row, col)
  is fitted to the pieces' log chromaticities: a trend that the scene's own scatter does not explain (permutation
  p <= 0.002) and that moves the light by more than ``mixed_deg`` says mixed light, though a scene whose colours change
  from one side to the other looks the same. ``white_balance`` refuses an estimate that found mixed light.

``white_balance(rgb, illuminant)`` applies the correction. The tables of how well each method does, and how much a
colour judgement of an inspection moves with the light with and without correction, are in the notes.
"""
from __future__ import annotations

import math

import numpy as np

#: Permutation p at or below which a trend of the light across the image counts (999 permutations: at most one
#: permutation as strong as the image). One light: 0 to 2 of 30 scenes flagged per method (notes, round 171).
_MIXED_P = 0.002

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


def _estimate(lin, use, method, p, sigma, percentile):
    """Light colour (3,) from the linear pixels where *use* is True, or None where nothing is left."""
    if not use.any():
        return None
    px = lin[use]
    if method in ("reference", "gray_world"):
        e = px.mean(0)
    elif method == "shades_of_gray":
        e = np.mean(px ** p, axis=0) ** (1.0 / p)
    elif method == "white_patch":
        e = np.percentile(px, percentile, axis=0)
    else:                                                                    # gray_edge
        e = np.array([np.mean(_gauss_grad(lin[..., c], sigma)[use] ** p) ** (1.0 / p) for c in range(3)])
    if not np.all(e > 0):
        return None
    return e / e[1]


def _angle_deg(a, b):
    a = np.asarray(a, float) / np.linalg.norm(a)
    b = np.asarray(b, float) / np.linalg.norm(b)
    return float(np.degrees(np.arccos(np.clip(np.dot(a, b), -1.0, 1.0))))


def _mixed_trend(lin, use, method, p, sigma, percentile, tiles, mixed_deg):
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
                ej = _estimate(lin, use & sub, method, p, sigma, percentile)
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


def illuminant_estimate(rgb, method="gray_world", *, reference=None, encoding="srgb", p=6.0, sigma=1.0,
                        percentile=99.0, saturation=0.98, mask=None, tiles=4, mixed_deg=3.0):
    """The colour of the light in *rgb* -> dict (see the module text).

    Returns ``illuminant`` (linear RGB, green = 1), ``gains`` (``1 / illuminant``), ``method``, ``saturated_share``
    (of the pixels looked at), ``mixed`` (``detected``, ``spread_deg`` and, without a reference, ``p_value`` and
    ``map``: the pieces' lights, NaN where a piece had nothing; with several references ``lights``; None with one
    reference or ``tiles=1``), ``notes`` and ``checked``.
    """
    op = "illuminant_estimate"
    x = _rgb(rgb, op)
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
        n_ref = int(ref_lab.max())
        if n_ref < 1 or (ref_lab > 0).sum() < 9:
            raise ValueError("%s: reference must hold 9 or more pixels (True, or labels 1, 2, ... for several "
                             "cards)" % op)
        look = look & (ref_lab > 0)
    else:
        n_ref = 0
    if method != "reference" and reference is not None:
        raise ValueError("%s: reference= is for method 'reference' (got method %r)" % (op, method))
    lin = _to_linear(x, encoding, op)
    sat = np.any(x >= saturation, axis=2)
    use = look & ~sat
    share = float(sat[look].mean()) if look.any() else 0.0
    notes = []
    if method == "reference" and share > 0.5:
        raise ValueError("%s: %.0f %% of the reference is saturated (a channel at %g or more): its colour is lost; "
                         "lower the exposure" % (op, 100 * share, saturation))
    if share > 0.05:
        notes.append("%.0f %% of the pixels looked at are saturated and were left out; the light's colour rests on "
                     "the rest" % (100 * share))
    e = _estimate(lin, use, method, float(p), float(sigma), float(percentile))
    if e is None:
        raise ValueError("%s: no unsaturated pixel with all three channels above 0 is left to read the light from"
                         % op)
    mixed = None
    if method == "reference" and n_ref >= 2:
        lights = np.full((n_ref, 3), np.nan)
        for k in range(n_ref):
            uk = use & (ref_lab == k + 1)
            if uk.sum() >= 9:
                ek = _estimate(lin, uk, "reference", 1.0, 1.0, 50.0)
                if ek is not None:
                    lights[k] = ek
        ok = np.all(np.isfinite(lights), axis=1)
        spread = max((_angle_deg(lights[i], lights[j]) for i in range(n_ref) for j in range(i + 1, n_ref)
                      if ok[i] and ok[j]), default=float("nan"))
        det = bool(spread > mixed_deg)
        if det:
            notes.append("the references see light of different colours (%.1f degrees apart, more than %g): the "
                         "scene has mixed light and one gain cannot fit all of it; white_balance refuses this "
                         "result, use each reference's light on its own part" % (spread, mixed_deg))
        mixed = {"detected": det, "spread_deg": float(spread), "lights": lights, "p_value": None}
    elif method != "reference" and tiles > 1:
        mixed = _mixed_trend(lin, use, method, float(p), float(sigma), float(percentile), tiles, mixed_deg)
        if mixed["detected"]:
            notes.append("the light's colour changes across the image (%.1f degrees from one side to the other, "
                         "trend p = %.3f): looks like mixed light, so one gain cannot fit all of it; white_balance "
                         "refuses this result. A scene whose own colours change from one side to the other looks "
                         "the same to this test: grey cards in each part (reference=) settle it"
                         % (mixed["spread_deg"], mixed["p_value"]))
    if method not in ("reference",):
        notes.append("method %r assumes something about the scene (%s); a grey card or a white part (method "
                     "'reference') does not" % (method, {"gray_world": "it averages to grey",
                                                         "shades_of_gray": "its p-norm is grey",
                                                         "gray_edge": "its edges average to grey",
                                                         "white_patch": "its brightest surfaces are white"}[method]))
    return {"illuminant": e, "gains": 1.0 / e, "method": method, "saturated_share": share, "mixed": mixed,
            "notes": notes,
            "checked": ["%s, linear RGB (%s input), %d pixels used, %d saturated left out"
                        % (method, encoding, int(use.sum()), int((look & sat).sum()))]}


def white_balance(rgb, illuminant, *, encoding="srgb"):
    """*rgb* with the light *illuminant* (linear RGB, or ``illuminant_estimate``'s dict) taken out: each channel of
    the linear image divided by the light scaled to green = 1, clipped to [0, 1], encoded back."""
    op = "white_balance"
    x = _rgb(rgb, op)
    if isinstance(illuminant, dict):
        if (illuminant.get("mixed") or {}).get("detected"):
            raise ValueError("%s: the estimate found mixed light (see its notes): one gain cannot fit all of the "
                             "image; pass a light (3 values) for each part yourself" % op)
        e = illuminant["illuminant"]
    else:
        e = illuminant
    e = np.asarray(e, dtype=np.float64)
    if e.shape != (3,) or not np.all(np.isfinite(e)) or not np.all(e > 0):
        raise ValueError("%s: illuminant must be 3 positive values (got %r)" % (op, illuminant))
    lin = _to_linear(x, encoding, op)
    return _from_linear(lin / (e / e[1])[None, None, :], encoding)
