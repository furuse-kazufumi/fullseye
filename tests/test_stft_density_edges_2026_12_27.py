"""Truth: Parseval; the density of a constant 1 and of (-1)^n integrates to their mean square, 1."""
import acoustics
import numpy as np
import pytest

N = np.arange(8192)


def _integral(x, **kw):
    r = acoustics.stft(x, 1000, scaling="density", **kw)
    return float((np.abs(r["spectra"][:, r["interior"]]) ** 2).mean(axis=1).sum() * (r["freqs"][1] - r["freqs"][0]))


@pytest.mark.parametrize("x, want", [(np.ones(8192), 1.0), ((-1.0) ** N, 1.0),
                                     (np.sin(2 * np.pi * 125 * N / 1000), 0.5)])
def test_density_integrates_to_the_mean_square(x, want):
    assert _integral(x, win=512) == pytest.approx(want, abs=1e-6)
    assert _integral(x, win=256, nfft=512) == pytest.approx(want, abs=1e-6)


@pytest.mark.parametrize("nfft", [256, 257, 300])
def test_round_trip(nfft):
    x = np.random.default_rng(0).standard_normal(4096) + 3.0
    for scaling in ("none", "amplitude", "density"):
        assert np.abs(acoustics.istft(acoustics.stft(x, 1000, win=256, nfft=nfft, scaling=scaling)) - x).max() < 1e-13


def test_a_transform_stored_by_1_3_2_is_still_inverted():
    x = np.random.default_rng(1).standard_normal(4096) + 3.0
    old = acoustics.stft(x, 1000, scaling="none")
    old["scale"] = float(np.sqrt(2.0 / (1000 * (old["window_values"] ** 2).sum())))
    old["spectra"] = old["spectra"] * old["scale"]
    old["scaling"] = "density"
    assert np.abs(acoustics.istft(old) - x).max() < 1e-13


@pytest.mark.parametrize("nfft", [255, 256])
def test_highest_row_by_the_definition(nfft):
    # an odd nfft has no Nyquist row: its last row keeps the factor 2
    x = np.random.default_rng(2).standard_normal(2000)
    r = acoustics.stft(x, 1000, win=nfft, hop=nfft // 2, scaling="density")
    j = int(np.flatnonzero(r["interior"])[0])
    i = int(round(r["times"][j] * 1000))
    w = r["window_values"]
    p = np.abs(np.fft.rfft(x[i:i + nfft] * w)) ** 2 / (1000 * (w ** 2).sum())
    p[1:(nfft + 1) // 2] *= 2
    np.testing.assert_allclose(np.abs(r["spectra"][:, j]) ** 2, p, rtol=1e-9, atol=1e-18)
