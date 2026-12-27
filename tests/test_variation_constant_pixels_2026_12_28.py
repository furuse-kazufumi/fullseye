"""A pixel with the same value in every good image has no spread, whatever the rounding of its mean says."""
import numpy as np
import pytest

from inspection import create_variation_model
from varmodel import varmodel_fit


def test_constant_pixels_are_constant():
    y, x = np.ogrid[:8, :8]
    base = np.where((y >= 2) & (x >= 2) & (y < 6) & (x < 6), 0.75, 0.25)
    for value in (0.125, 0.1, 0.3, 77.7):
        for n in (3, 7, 10):
            train = np.stack([base + (i - n // 2) / 256 for i in range(n)])
            train[:, 2, 3] = value
            with pytest.raises(ValueError, match="1 valid pixels have zero spread"):
                varmodel_fit(train, spread="std", far=0.01)
            m = varmodel_fit(train, spread="std", far=0.01, spread_floor=0.001)
            assert m["n_floored"] == 1 and m["spread"][2, 3] == 0.001 and m["center"][2, 3] == value


def test_classic_model_warns_about_constant_pixels():
    base = np.where(np.eye(8) > 0, 0.75, 0.25)
    for value in (0.125, 0.1, 0.3):
        train = np.stack([base - 1 / 256, base, base + 1 / 256])
        train[:, 2, 3] = value
        with pytest.warns(RuntimeWarning, match="do not vary across the 3 good images"):
            m = create_variation_model(train)
        assert m["std"][2, 3] == 0.0 and m["mean"][2, 3] == value


@pytest.mark.parametrize("scale", [1.0, 255.0, 65535.0])
def test_one_grey_level_in_65535_is_a_spread(scale):
    """The smallest step a 16-bit camera gives is kept: only rounding is taken for no spread."""
    good = np.full((5, 8, 8), 0.7 * scale)
    good[::2] += scale / 65535
    good[:, 0, :4] = np.random.default_rng(0).random((5, 4)) * scale
    m = varmodel_fit(good, spread="std", far=0.01)
    assert m["n_floored"] == 0 and np.array_equal(m["spread"], good.std(axis=0, ddof=1))
    assert np.array_equal(create_variation_model(good)["std"], good.std(axis=0))
