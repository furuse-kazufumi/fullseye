"""Truth: the known noise level, also when it differs from pixel to pixel (mean of the levels, not RMS)."""
import filters_freq as fq
import numpy as np
import pytest


@pytest.mark.parametrize("n", [2, 3, 5, 20])
def test_uniform_noise(n):
    rng = np.random.default_rng(3)
    images = [0.5 + rng.normal(0, 0.1, (300, 300)) for _ in range(n)]
    assert fq.noise_distribution_mean(images) == pytest.approx(0.1, rel=0.01)


def test_mean_of_two_noise_levels():
    rng = np.random.default_rng(4)
    level = np.where(np.arange(300) < 150, 0.02, 0.18)       # mean 0.10, RMS 0.128
    images = [rng.normal(0, 1, (300, 300)) * level for _ in range(3)]
    assert fq.noise_distribution_mean(images) == pytest.approx(0.10, rel=0.02)


def test_one_image_is_refused():
    with pytest.raises(ValueError, match="at least 2 images"):
        fq.noise_distribution_mean([np.zeros((4, 4))])

