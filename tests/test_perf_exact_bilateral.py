import warnings

import numpy as np
import pytest

from ops import _bilateral, _shift_edge


def _previous_bilateral(v, a, b):
    ss, sr, radius = 1.0 + 3.0 * a, 0.05 + 0.4 * b, 2
    out = np.zeros_like(v, np.float64)
    total = np.zeros_like(v, np.float64)
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            neighbor = _shift_edge(v, dy, dx)
            w = np.exp(-(dx * dx + dy * dy) / (2 * ss * ss)) * np.exp(-((neighbor - v) ** 2) / (2 * sr * sr))
            out += w * neighbor
            total += w
    return out / np.maximum(total, 1e-8)


@pytest.mark.parametrize("seed", range(28))
def test_bilateral_matches_previous_full_frame(monkeypatch, seed):
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "python")
    rng = np.random.default_rng(seed)
    shape = (rng.integers(67, 112), 2 * rng.integers(67, 112))
    image = rng.random(shape)[:, ::2]
    if seed == 0:
        image = image[:1, :1]
    elif seed == 1:
        image = image[:0]
    elif seed == 2:
        image[2, 2] = np.nan
    elif seed == 3:
        image[2, 2] = np.inf
    elif seed == 4:
        image = image.astype(">f8")
    elif seed == 5:
        image -= 0.5
    elif seed == 6:
        image.fill(0.0)
        image[-1, 0] = 1.0
    image.setflags(write=False)
    a, b = rng.random(2) if seed > 7 else (0.0, 0.0)
    if seed == 1:
        with pytest.raises(ValueError, match="can't extend empty axis"):
            _previous_bilateral(image, a, b)
        with pytest.raises(ValueError, match="can't extend empty axis"):
            _bilateral(image, a, b)
        return
    with warnings.catch_warnings(record=True) as previous:
        warnings.simplefilter("always")
        expected = _previous_bilateral(image, a, b)
    with warnings.catch_warnings(record=True) as current:
        warnings.simplefilter("always")
        actual = _bilateral(image, a, b)
    assert [(w.category, str(w.message)) for w in current] == [(w.category, str(w.message)) for w in previous]
    assert actual.dtype == expected.dtype
    np.testing.assert_allclose(actual, expected, rtol=2.3e-10, atol=0.0)
