"""Truth: the measured scatter over simulated Gaussian noise, and the exact variance for independent frames."""
import acoustics
import numpy as np
import pytest


@pytest.mark.parametrize("win, hop, window", [(64, None, "hann"), (64, 63, "hann"), (64, 16, "boxcar")])
def test_noise_sigma_is_the_measured_standard_deviation(win, hop, window):
    rng = np.random.default_rng(0)
    sk = []
    for _ in range(150):
        r = acoustics.spectral_kurtosis(rng.standard_normal(8192), 16000, win=win, hop=hop, window=window)
        sk.append(r["kurtosis"][3:-3])
    assert r["noise_sigma"] == pytest.approx(np.std(sk), rel=0.10)


def test_independent_frames():
    r = acoustics.spectral_kurtosis(np.random.default_rng(1).standard_normal(8192), 16000, win=64, hop=64,
                                    window="boxcar")
    k = r["n_frames"]
    # Nita & Gary, PASP 122:595 (2010), eq. 53, for (K+1)/(K-1) times this ratio; exact for every K
    exact = np.sqrt(4 * k * k / ((k - 1) * (k + 2) * (k + 3))) * (k - 1) / (k + 1)
    assert r["noise_sigma"] == pytest.approx(exact, rel=1e-12)


@pytest.mark.parametrize("n, win, hop, window", [(640, 64, 64, "boxcar"), (512, 64, 32, "hann"), (2048, 256, 64, "hann")])
def test_few_frames(n, win, hop, window):
    rng = np.random.default_rng(2)
    sk = []
    for _ in range(1500):
        r = acoustics.spectral_kurtosis(rng.standard_normal(n), 16000, win=win, hop=hop, window=window)
        sk.append(r["kurtosis"][4:-4])
    assert r["noise_sigma"] == pytest.approx(np.std(sk), rel=0.13)
