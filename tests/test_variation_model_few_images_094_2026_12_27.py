"""compare_variation_model widens the band for a model of few good images, so that k keeps its false rate
(R094 item 2; the answers changed, see CHANGELOG)."""
import math
import warnings

import numpy as np
import pytest

import inspection as I

H, W = 64, 80


def _rate(n, k=3.0, runs=30):
    flagged = 0
    for s in range(runs):
        rng = np.random.default_rng(s)
        m = I.create_variation_model([0.5 + rng.normal(0, 0.01, (H, W)) for _ in range(n)])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            flagged += I.compare_variation_model(0.5 + rng.normal(0, 0.01, (H, W)), m, k).sum()
    return flagged / (runs * H * W)


@pytest.mark.parametrize("n", [3, 10, 30])
def test_the_false_rate_per_pixel_is_that_of_k_whatever_the_number_of_images(n):
    nominal = math.erfc(3.0 / math.sqrt(2.0))                  # 0.27 %
    assert _rate(n) == pytest.approx(nominal, rel=0.15)


def test_the_band_factor_is_the_prediction_interval_and_tends_to_k():
    assert I._t_sf(2.0, 5) == pytest.approx(0.05096973941, rel=1e-9)
    assert I._t_sf(4.302652730, 2) == pytest.approx(0.025, rel=1e-8)
    assert I._band_factor(3.0, 3) == pytest.approx(27.162, rel=1e-4)
    assert I._band_factor(3.0, 10) == pytest.approx(4.5264, rel=1e-4)
    assert I._band_factor(3.0, 100000) == pytest.approx(3.0, rel=1e-4)
