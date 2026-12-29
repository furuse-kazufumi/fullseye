"""旧版との照合。 / Comparison with the previous implementation."""

import warnings

import numpy as np
import pytest

import dmsym
from dmsym import _RADII, _global_threshold, _identify, _initial_quad, _refine_quad
from scipy import ndimage
from symrender import render_symbol


def _previous_iter_candidates(img, min_score=0.8):
    t = _global_threshold(img)
    if t is None:
        return
    dark = img < t
    nd = int(dark.sum())
    if nd < 16 or nd > dark.size - 16:
        return
    dist = ndimage.distance_transform_edt(~dark)
    seen = []
    H_, W_ = img.shape
    for rad in _RADII:
        grown = dist <= rad
        lab, n = ndimage.label(grown, structure=np.ones((3, 3), bool))
        if n == 0:
            continue
        counts = np.bincount(lab[dark], minlength=n + 1)
        counts[0] = 0
        for l in np.argsort(counts)[::-1][:2]:
            if counts[l] < 16:
                break
            rr, cc = np.nonzero(dark & (lab == l))
            if rr.min() <= 0 or cc.min() <= 0 or rr.max() >= H_ - 1 or cc.max() >= W_ - 1:
                continue                                 # 枠に触れる = 背景 / touches the border
            key = (rr.min(), rr.max(), cc.min(), cc.max(), len(rr))
            if key in seen:
                continue
            seen.append(key)
            q0 = _initial_quad(np.c_[cc, rr].astype(float))
            if q0 is None:
                continue
            q = _refine_quad(img, t, q0)
            if q is None:
                continue
            if not (np.all(np.isfinite(q)) and np.all(q > -0.25 * max(H_, W_))
                    and np.all(q < 1.25 * max(H_, W_))):
                continue
            cand = _identify(img, t, q, min_score)
            if cand is not None:
                yield cand


@pytest.mark.parametrize("seed", range(28))
def test_data_matrix_reader_preserves_candidates_and_payload(monkeypatch, seed):
    rng = np.random.default_rng(seed)
    text = f"LOT{seed:03}"
    patch = render_symbol(dmsym.dm_encode(text), 3., rotate_deg=float(rng.integers(-12, 13)))
    image = .98 + .02 * rng.random((102, 143))
    kind = seed % 14
    h, w = patch.shape
    row = 0 if kind == 0 else int(rng.integers(6, image.shape[0] - h - 5))
    col = int(rng.integers(6, image.shape[1] - w - 5))
    image[row:row+h, col:col+w] = patch
    if kind == 1:
        image = image[::-1, ::-1]
    elif kind == 2:
        image = image.astype(">f8")
    elif kind == 3:
        image.fill(1.)
    elif kind == 4:
        image = image[:1, :1]
    elif kind == 5:
        image = image[:0]
    elif kind == 6:
        image[0, 0] = np.nan
    elif kind == 7:
        image = np.ma.array(image, mask=(image < .5))
    elif kind == 8:
        image[:, :3:2] = 0.
    elif kind == 13:
        image = image.view(np.recarray)
    image.setflags(write=False)

    def observe():
        with warnings.catch_warnings(record=True) as logged:
            warnings.simplefilter("always")
            try:
                result = dmsym.dm_read(image)
            except ValueError as exc:
                result = type(exc), str(exc)
        return result, [(warning.category, str(warning.message)) for warning in logged]

    with monkeypatch.context() as old:
        old.setattr(dmsym, "_iter_candidates", _previous_iter_candidates)
        expected, expected_warnings = observe()
    actual, actual_warnings = observe()
    assert actual_warnings == expected_warnings
    np.testing.assert_equal(actual, expected)
    if kind >= 9:
        assert actual["text"] == text


def test_data_matrix_candidate_order_with_equal_symbols(monkeypatch):
    patch = render_symbol(dmsym.dm_encode("SAME LOT"), 3.)
    h, w = patch.shape
    image = np.ones((180, 240))
    image[22:22+h, 29:29+w] = patch
    image[92:92+h, 149:149+w] = patch
    with monkeypatch.context() as old:
        old.setattr(dmsym, "_iter_candidates", _previous_iter_candidates)
        expected = dmsym.dm_read(image)
    assert expected["text"] == "SAME LOT"
    np.testing.assert_equal(dmsym.dm_read(image), expected)
