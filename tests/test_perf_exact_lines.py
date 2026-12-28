import numpy as np
import pytest

import backends_auto
import fullseye


def _previous_band(labels, count):
    contours = [np.stack(np.where(labels == i), 1).astype(np.float64) for i in range(1, count + 1)]
    return [c for c in contours if len(c) >= 3]


@pytest.mark.parametrize("seed", range(27))
def test_lines_gauss_preserves_component_order(monkeypatch, seed):
    pytest.importorskip("skimage")
    rng = np.random.default_rng(seed)
    image = rng.random((37, 100))[:, ::2]
    image[rng.integers(0, 37), :25] = 0
    if seed % 6 == 0:
        image = image.astype(">f8")
    elif seed % 6 == 1:
        image.fill(0)
    elif seed % 6 == 2:
        image = image[:1, :1]
    elif seed % 6 == 3:
        image[0, 0] = np.nan
    image.setflags(write=False)
    a, b = 0.1 + 0.03 * (seed % 25), 0.75 if seed % 7 == 0 else 0.5
    if seed % 6 == 3:
        with pytest.raises(ValueError) as actual:
            fullseye.apply(image, "lines_gauss", a, b, on_error="raise")
        monkeypatch.setattr(backends_auto, "_ridge_band_contours", _previous_band)
        with pytest.raises(type(actual.value)) as expected:
            fullseye.apply(image, "lines_gauss", a, b, on_error="raise")
        assert str(actual.value) == str(expected.value)
        return
    actual = fullseye.apply(image, "lines_gauss", a, b, on_error="raise")
    monkeypatch.setattr(backends_auto, "_ridge_band_contours", _previous_band)
    expected = fullseye.apply(image, "lines_gauss", a, b, on_error="raise")
    assert actual["shape"] == expected["shape"]
    assert len(actual["cs"]) == len(expected["cs"])
    for got, want in zip(actual["cs"], expected["cs"]):
        assert got.dtype == want.dtype
        np.testing.assert_array_equal(got.view(np.uint64), want.view(np.uint64))
