"""旧版との照合。 / Comparison with the previous implementation."""

import numpy as np
import pytest

import backends_segment2 as segment
import native_kernels
from backends_segment2 import _as_gray, _knob


def _previous_sg_kmeans_intensity(v, a, b):
    g = _as_gray(v)
    x = g.ravel()
    k = 2 + int(round(_knob(a) * 4))
    if x.size < k or float(np.ptp(x)) < 1e-6:
        return np.zeros(g.shape, np.float64)
    found = native_kernels.try_lists("grey_classes", [g], [*g.shape, a], g.shape)
    if found is not None:
        return found
    cents = np.percentile(x, np.linspace(5.0, 95.0, k))
    labels = np.zeros(x.shape, dtype=np.int64)
    for _ in range(100):
        d = np.abs(x[:, None] - cents[None, :])
        labels = d.argmin(axis=1)
        new = np.array([x[labels == j].mean() if np.any(labels == j) else cents[j]
                        for j in range(k)], dtype=np.float64)
        if np.allclose(new, cents, atol=1e-9):
            cents = new
            break
        cents = new
    bright = int(cents.argmax())
    return (labels.reshape(g.shape) == bright).astype(np.float64)


@pytest.mark.parametrize("seed", range(28))
def test_kmeans_segments_the_same_samples(monkeypatch, seed):
    monkeypatch.setattr(native_kernels, "try_lists", lambda *args, **kwargs: None)
    rng = np.random.default_rng(seed)
    image = rng.random((73 + seed % 5, 138))[:, ::2]
    kind = seed % 14
    if kind == 0:
        image = np.round(image * 6) / 6
    elif kind == 1:
        image.fill(.125)
    elif kind == 2:
        image = image[::-1].astype(">f8")
    elif kind == 3:
        image = image[:1, :1]
    elif kind == 4:
        image = image[:0]
    elif kind == 5:
        image[:3, 0] = [np.nan, np.inf, -np.inf]
    elif kind == 6:
        image = np.ma.array(image, mask=(image > .9))
    elif kind == 7:
        image[::2] = np.nextafter(.5, 0)
        image[1::4] = .5
    elif kind == 13:
        image = image.view(np.recarray)
    image.setflags(write=False)
    knob = (seed % 5) / 4
    expected = _previous_sg_kmeans_intensity(image, knob, .5)
    actual = segment.sg_kmeans_intensity(image, knob, .5)
    assert actual.dtype == expected.dtype
    np.testing.assert_array_equal(actual, expected)


@pytest.mark.parametrize("cents", [[.1, .4, .7], [.1, .1, .7], [1e-310, .5, 1.0], [.7, .4, .1]])
def test_kmeans_assigns_binary64_values_adjacent_to_the_cut(cents):
    cents = np.array(cents)
    halfway = (cents[:-1] + cents[1:]) * .5
    x = np.tile(np.concatenate([cents, halfway, np.nextafter(halfway, 0), np.nextafter(halfway, 1)]), 512)
    expected = np.abs(x[:, None] - cents).argmin(axis=1)
    np.testing.assert_array_equal(segment._kmeans_intensity_labels(x, cents), expected)
