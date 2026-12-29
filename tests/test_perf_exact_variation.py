import math
import warnings

import numpy as np
import pytest

import inspection
import pixel_scale
import varmodel
from inspection import (
    _BLIND_WARN, _FEW_IMAGES, _FLAGGED_WARN, _GAIN_WARN, _WIDE_WARN, _ZERO_SPREAD_WARN,
    _brightness_range, _mark_unread, _only, _threshold,
)
from pixel_scale import _check_scale, _integer_input
from varmodel import (
    _COUNT_WARN, _MODEL_KEYS, _TREND_WARN, _fourier_shift, _image, _model_ref_spec,
    _offset, _stats, _translate_maps, _trim_unseen,
)


def _previous_create_variation_model(images) -> dict:
    source = images if isinstance(images, np.ndarray) else tuple(images)
    stack = np.stack([np.asarray(im, dtype=np.float64) for im in source], axis=0)
    unread = int(np.count_nonzero(~np.isfinite(stack).all(axis=0)))
    if unread:
        warnings.warn("create_variation_model: %d of %d pixels are unreadable (NaN or infinite) in at least one of the good "
                      "images; the model has no value there, and the compare functions mark them as not inspected"
                      % (unread, stack[0].size), RuntimeWarning, stacklevel=2)
    with np.errstate(invalid="ignore"):
        std = stack.std(0)
    same = np.all(stack == stack[0], axis=0)                   # equal samples: the rounding of their mean is no spread
    std = np.where(same, 0.0, std)
    zero = float(np.mean(std == 0.0))
    if zero > _ZERO_SPREAD_WARN:
        warnings.warn("create_variation_model: %.0f %% of the pixels do not vary across the %d good images; "
                      "compare_variation_model flags any change there, noise included (use images with their own "
                      "noise, or compare_ext_variation_model with abs_thresh)" % (100 * zero, len(stack)),
                      RuntimeWarning, stacklevel=2)
    with np.errstate(invalid="ignore"):
        mean = np.where(same, stack[0], stack.mean(0))
    return {"mean": mean, "std": std, "n": int(len(stack)), **_scale_of(stack, source, allow_unread=bool(unread))}

def _check_compare(img, model, flagged, op, band, k, widen, kind):
    mean = np.asarray(model["mean"], dtype=np.float64)
    n = model.get("n")
    low, high = _brightness_range(kind, mean, img)
    blind = float(np.mean((mean - band <= low) & (mean + band >= high)))      # neither black nor full brightness leaves the band
    if blind > _BLIND_WARN:
        warnings.warn("%s: at %.0f %% of the pixels the band covers the whole range of brightness, so no defect can be "
                      "flagged there (n = %s good images, k = %g; use more good images or a smaller k)"
                      % (op, 100 * blind, "?" if n is None else n, k), RuntimeWarning, stacklevel=3)
    elif widen:
        std = np.asarray(model["std"], dtype=np.float64)
        ratio = float(np.max(band)) / max(abs(k) * float(np.max(std)) + 1e-6, 1e-300)
        if ratio > _WIDE_WARN:
            warnings.warn("%s: with only %s good images the band is %.1f times k std; defects inside it are not flagged "
                          "(use more good images, or widen=False)" % (op, n, ratio),
                          RuntimeWarning, stacklevel=3)
    elif n is not None and int(n) < _FEW_IMAGES:
        warnings.warn("%s: %s good images are too few for k std: good parts get flagged as well (16 to 29 %% of the pixels with "
                      "3 images on photographs, k = 3); use 10 or more, better 30 (widen=True keeps the false rate of k but "
                      "misses more defects)" % (op, n), RuntimeWarning, stacklevel=3)
    lit = mean > 0.1 * max(float(np.max(mean)), 1e-12)
    if np.any(lit):
        gain = float(np.median(img[lit] / mean[lit]))
        if abs(gain - 1.0) > _GAIN_WARN:
            warnings.warn("%s: the image is %+.0f %% brighter than the model overall; the flagged pixels come "
                          "mostly from that, not from defects (match the lighting or normalise first)"
                          % (op, 100 * (gain - 1.0)), RuntimeWarning, stacklevel=3)
            return
    share = float(np.mean(flagged))
    if share > _FLAGGED_WARN:
        warnings.warn("%s: %.0f %% of the pixels are flagged; the image is probably not aligned with the model, or "
                      "the model has too few good images for this k (n = %s)" % (op, 100 * share, model.get("n", "?")),
                      RuntimeWarning, stacklevel=3)

def _previous_compare_variation_model(image, model, k: float = 3.0, *, widen: bool = False):
    op = "compare_variation_model"
    img = np.asarray(image, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        dev = np.abs(img - model["mean"])
    band = _threshold(model, k, widen)
    out = (dev > band).astype(np.float64)
    seen = _mark_unread(out, dev, band, op)
    if seen is None:
        _check_scale(image, img, model, op, same_dtype_family=False, preserve_exposure=True)
        _check_compare(img, model, out, op, band, k, widen, np.asarray(image).dtype)
    elif seen.any():                                           # the other warnings go by the pixels that were read
        part = dict(model, mean=_only(model["mean"], seen), std=_only(model["std"], seen))
        readable = _only(img, seen)
        _check_scale(image, readable, model, op, same_dtype_family=False, preserve_exposure=True)
        _check_compare(readable, part, out[seen], op, _only(band, seen), k, widen, np.asarray(image).dtype)
    return out

def _previous_compare_ext_variation_model(image, model, k: float = 3.0, abs_thresh: float = 0.05, *, widen: bool = False):
    img = np.asarray(image, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        dev = np.abs(img - model["mean"])
    band = _threshold(model, k, widen)
    out = ((dev > band) & (dev > abs_thresh)).astype(np.float64)
    seen = _mark_unread(out, dev, band, "compare_ext_variation_model")
    if seen is None:
        _check_compare(img, model, out, "compare_ext_variation_model", band, k, widen, np.asarray(image).dtype)
    elif seen.any():                                           # the other warnings go by the pixels that were read
        part = dict(model, mean=_only(model["mean"], seen), std=_only(model["std"], seen))
        _check_compare(_only(img, seen), part, out[seen], "compare_ext_variation_model",
                       _only(band, seen), k, widen, np.asarray(image).dtype)
    return out

def _magnitudes(x):
    v = np.asarray(x, dtype=np.float64).ravel()
    return np.quantile(np.abs(v[::max(1, v.size // 1000000)]), (np.arange(100) + 0.5) / 100.0)

def _scale_of(st, images, *, allow_unread=False):
    if allow_unread:
        finite = np.isfinite(st)
        if not finite.all():
            st = st[finite]
        if not st.size:
            return {}
    first = images[0] if isinstance(images, (list, tuple)) else images
    return {"input_range": (float(st.min()), float(st.max())), "input_integer": _integer_input(images),
            "input_dtype": str(np.asarray(first).dtype), "input_quantiles": tuple(float(q) for q in _magnitudes(st))}

def _previous_varmodel_score(image, model, mask=None, align="check"):
    op = "varmodel_score"
    img = _image(image, "image", op)
    if not isinstance(model, dict) or any(k not in model for k in _MODEL_KEYS):
        raise ValueError("%s: model must be the table returned by varmodel_fit (keys %s)" % (op, _MODEL_KEYS))
    center = np.asarray(model["center"], dtype=np.float64)
    spread = np.asarray(model["spread"], dtype=np.float64)
    valid = np.asarray(model["valid"], dtype=bool)
    if img.shape != center.shape:
        raise ValueError("%s: image %s and model %s differ in shape" % (op, img.shape, center.shape))
    k = float(model["k"])
    if not (k > 0 and math.isfinite(k)):
        raise ValueError("%s: model k must be a positive finite number, got %r" % (op, model["k"]))
    if align not in ("check", "translate"):
        raise ValueError("%s: align must be 'check' or 'translate', got %r" % (op, align))
    _check_scale(image, img, model, op, same_dtype_family=False, preserve_exposure=True)
    tol = float((model.get("alignment") or {}).get("max_misalign_px", 0.5))
    al = model.get("alignment") or {}
    if al.get("observable", True):
        rr0, cc0, _psr = _offset(center, img, _model_ref_spec(model, center))
    else:                                                 # 構造の無い模型: 並進は測れず、効きもしない
        rr0 = cc0 = 0.0
    off = (rr0, cc0)
    mag = max(abs(rr0), abs(cc0))
    use = valid & (spread > 0)
    h, w = img.shape
    if align == "check":
        if mag > tol:
            raise ValueError("%s: the image is displaced by (%.2f, %.2f) px against the model "
                             "(> max_misalign_px=%g); register it (align='translate')"
                             % (op, rr0, cc0, tol))
        work = img
        ir = ic = 0
    else:
        if mag > min(h, w) / 4.0:
            raise ValueError("%s: the image is displaced by %.1f px (> a quarter of the image)" % (op, mag))
        work = _fourier_shift(img, -rr0, -cc0)
        ir, ic = int(round(rr0)), int(round(cc0))
        use = use.copy()
        _trim_unseen(use, (rr0, cc0))
    z = np.zeros_like(img)
    z[use] = (work[use] - center[use]) / spread[use]
    if ir or ic:                                          # 模型の座標 → 画像の座標(整数の並進)
        z, use = _translate_maps(z, use, ir, ic)
    if mask is not None:
        mm = np.asarray(mask)
        if mm.shape != img.shape:
            raise ValueError("%s: mask %s must match the image %s" % (op, mm.shape, img.shape))
        asked = mm.astype(bool)
        use = use & asked
        z = np.where(use, z, 0.0)
    else:
        asked = np.ones(img.shape, dtype=bool)
    n_unseen = int(np.count_nonzero(asked & ~use))
    if not use.any():
        raise ValueError("%s: none of the %d pixels asked for can be scored (offset (%.2f, %.2f) px; the mask is empty, or it "
                         "lies outside the model's valid pixels or outside the overlap of image and model)"
                         % (op, int(asked.sum()), rr0, cc0))
    if mask is not None and n_unseen:
        warnings.warn("varmodel_score: %d of the %d pixels of the mask were not inspected (outside the model's valid pixels, "
                      "or outside the overlap of image and model); n_exceed says nothing about them"
                      % (n_unseen, int(asked.sum())), RuntimeWarning, stacklevel=2)
    exceed = use & (np.abs(z) > k)
    from scipy import ndimage as ndi                       # noqa: PLC0415
    lab, nreg = ndi.label(exceed, structure=np.ones((3, 3), dtype=int))
    regions = []
    if nreg:
        objs = ndi.find_objects(lab)
        for i, sl in enumerate(objs, start=1):
            sub = lab[sl] == i
            zz = z[sl][sub]
            rr, cc = np.nonzero(sub)
            j = int(np.argmax(np.abs(zz)))
            pos = int((zz > 0).sum())
            neg = int((zz < 0).sum())
            regions.append({
                "label": i, "area": int(sub.sum()), "peak_z": float(zz[j]),
                "mean_abs_z": float(np.abs(zz).mean()),
                "polarity": "bright" if neg == 0 else ("dark" if pos == 0 else "mixed"),
                "centroid": (float(rr.mean() + sl[0].start), float(cc.mean() + sl[1].start)),
                "bbox": (int(sl[0].start), int(sl[1].start), int(sl[0].stop), int(sl[1].stop)),
                "peak_pos": (int(rr[j] + sl[0].start), int(cc[j] + sl[1].start)),
            })
        regions.sort(key=lambda r: (-round(abs(r["peak_z"]), 9), r["label"]))
    nv = int(use.sum())
    ne = int(exceed.sum())
    far = float(model["far"])
    pval = float(_stats().binom.sf(ne - 1, nv, far)) if nv else 1.0
    trend = _z_trend(z, use & ~exceed)
    if trend > _TREND_WARN and ne > _COUNT_WARN * far * nv:
        warnings.warn("varmodel_score: the image differs from the model as a whole, by up to %.2f sigma (a plane fitted "
                      "to z on the in-band pixels), as after a change of light or of lot; the declared false-alarm "
                      "rate (far = %g) does not hold for it (%d pixels out of band, %.1f expected). Fit or calibrate "
                      "the model on images taken in these conditions." % (trend, far, ne, far * nv),
                      RuntimeWarning, stacklevel=2)
    return {"z": z, "exceed": exceed, "regions": regions, "n_regions": int(nreg),
            "n_exceed": ne, "n_valid": nv, "n_unseen": n_unseen, "k": k, "far": far,
            "expected_false": far * nv, "count_pvalue": pval, "offset": off, "align": align, "valid": use,
            "max_abs_z": float(np.abs(z).max()) if nv else 0.0, "z_trend": trend}

def _z_trend(z, inband):
    r, c = np.nonzero(inband)
    if r.size < 3:
        return 0.0
    h, w = z.shape
    A = np.column_stack([np.ones(r.size), r / max(h - 1, 1) - 0.5, c / max(w - 1, 1) - 0.5])
    co = np.linalg.lstsq(A, z[r, c], rcond=None)[0]
    return float(max(abs(co[0] + co[1] * u + co[2] * v) for u in (-0.5, 0.5) for v in (-0.5, 0.5)))


def _capture(fn, *args, **kwargs):
    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always")
        try:
            result = fn(*args, **kwargs)
        except (ValueError, TypeError) as error:
            result = (type(error), str(error))
    return result, [(entry.category, str(entry.message)) for entry in recorded]


def _assert_same(got, want):
    if isinstance(want, np.ndarray):
        assert got.dtype == want.dtype
        if want.dtype == np.float64:
            np.testing.assert_array_equal(got.view(np.uint64), want.view(np.uint64))
        else:
            np.testing.assert_array_equal(got, want)
    elif isinstance(want, dict):
        assert got.keys() == want.keys()
        for key in want:
            _assert_same(got[key], want[key])
    elif isinstance(want, (list, tuple)):
        assert type(got) is type(want)
        assert len(got) == len(want)
        for g, w in zip(got, want):
            _assert_same(g, w)
    else:
        assert got == want


@pytest.mark.parametrize("seed", range(28))
def test_variation_matches_previous_checks_and_statistics(monkeypatch, seed):
    rng = np.random.default_rng(seed)
    h, w = 33 + seed % 5, 43
    base = rng.random((h, w))
    stack = base + rng.normal(0, 0.03, (4, h, w))
    image = base + rng.normal(0, 0.03, (h, w))
    if seed == 0:
        stack = stack[:, :1, :1]
        image = image[:1, :1]
    elif seed == 1:
        stack = stack[:0]
    elif seed % 7 == 2:
        stack[0, 0, 0] = np.nan
        image[2, 3] = np.inf
    elif seed % 7 == 3:
        stack[:, :8, :] = -0.0
        image += 0.14
    elif seed % 7 == 4:
        stack, image = stack.astype(">f8"), image.astype(">f8")
    elif seed % 7 == 5:
        stack, image = stack[:, ::2], image[::2]
    elif seed % 7 == 6:
        image *= 255
    stack.setflags(write=False)
    image.setflags(write=False)
    old_model, old_warnings = _capture(_previous_create_variation_model, stack)
    new_model, new_warnings = _capture(inspection.create_variation_model, stack)
    _assert_same(new_model, old_model)
    assert new_warnings == old_warnings
    if isinstance(old_model, dict):
        for name, previous in (("compare_variation_model", _previous_compare_variation_model),
                               ("compare_ext_variation_model", _previous_compare_ext_variation_model)):
            with monkeypatch.context() as m:
                m.setattr(pixel_scale, "_magnitudes", _magnitudes)
                expected = _capture(previous, image, old_model, widen=seed % 3 == 0)
            actual = _capture(getattr(inspection, name), image, new_model, widen=seed % 3 == 0)
            _assert_same(actual, expected)


@pytest.mark.parametrize("seed", range(28))
def test_varmodel_score_matches_previous_overlap_and_plane(monkeypatch, seed):
    rng = np.random.default_rng(seed)
    shape = (40 + seed % 8, 49)
    center = rng.uniform(0.2, 0.7, shape)
    image = center + rng.normal(0, 0.035, shape)
    spread = rng.uniform(0.01, 0.04, shape)
    valid = rng.random(shape) >= 0.1
    mask = None if seed % 3 == 0 else rng.random(shape) >= 0.2
    if seed % 9 == 2:
        mask = np.zeros(shape, dtype=bool)
    elif seed % 9 == 3:
        image[0, 0] = np.nan
    elif seed % 9 == 4:
        image = image.astype(">f8")
    elif seed % 9 == 5:
        image = image[::-1]
    elif seed % 9 == 6:
        image += np.linspace(-0.19, 0.19, shape[0])[:, None]
    elif seed % 9 == 7:
        center.fill(0.5)
        image.fill(0.5)
    image.setflags(write=False)
    model = {"center": center, "spread": spread, "k": 2.5, "far": 0.01, "valid": valid,
             "spread_kind": "std", "n": 12, "alignment": {"observable": False},
             **_scale_of(center, center)}
    with monkeypatch.context() as m:
        m.setattr(pixel_scale, "_magnitudes", _magnitudes)
        expected = _capture(_previous_varmodel_score, image, model, mask)
    actual = _capture(varmodel.varmodel_score, image, model, mask)
    _assert_same(actual, expected)
