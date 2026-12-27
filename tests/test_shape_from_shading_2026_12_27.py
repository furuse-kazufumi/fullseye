"""Truth: a known surface, lit by the full cosine law (normal . light), not by the formula under test."""
import numpy as np
import pytest
import reconstruction as rc


def scene(slant, tilt, n=64):
    y, x = np.mgrid[:n, :n] * 2 * np.pi / n
    w = 2 * np.pi / n
    z = 0.02 * np.sin(3 * x + 0.4) + 0.03 * np.cos(2 * y + x)
    p = w * (0.06 * np.cos(3 * x + 0.4) - 0.03 * np.sin(2 * y + x))       # dz/dcolumn
    q = w * (-0.06 * np.sin(2 * y + x))                                   # dz/drow
    light = np.array([np.sin(slant) * np.cos(tilt), np.sin(slant) * np.sin(tilt), np.cos(slant)])
    return z - z.min(), (-p * light[0] - q * light[1] + light[2]) / np.sqrt(1 + p * p + q * q)


@pytest.mark.parametrize("slant,tilt", [(0.7, 0.4), (1.0, 2.5), (0.3, -0.6)])
def test_height_is_recovered(slant, tilt):
    z, image = scene(slant, tilt)
    for f in (rc.sfs_pentland, rc.sfs_orig_lr, rc.sfs_mod_lr):
        assert np.abs(f(image, slant=slant, tilt=tilt) - z).max() < 0.1 * z.max()     # waves almost at right angles to the light are damped


def test_frontal_light_says_that_it_is_no_height():
    image = scene(0.0, 0.0)[1]
    with pytest.warns(RuntimeWarning, match="slant"):
        out = rc.sfs_pentland(image)
    assert np.abs(out - (image - image.min())).max() < 1e-12          # as before


@pytest.mark.parametrize("n", [64, 128, 512])
@pytest.mark.parametrize("unit", [1e-9, 1.0, 255.0])
def test_a_little_noise_does_not_destroy_the_height(n, unit):
    k = n / 128
    y, x = np.mgrid[:n, :n] / k
    z = k * (3 * np.exp(-((y - 60) ** 2 + (x - 66) ** 2) / 300) + 2 * np.exp(-((y - 90) ** 2 + (x - 30) ** 2) / 150))
    q, p = np.gradient(z)
    image = (np.cos(0.5) - np.sin(0.5) * (np.cos(0.7) * p + np.sin(0.7) * q)) / np.sqrt(1 + p * p + q * q)
    image = image + 0.01 * np.random.default_rng(3).standard_normal(z.shape)
    out = rc.sfs_pentland(image * unit, slant=0.5, tilt=0.7) / unit
    assert np.corrcoef(out.ravel(), z.ravel())[0, 1] > 0.85
    assert 0.9 < out.std() / z.std() < 1.15
