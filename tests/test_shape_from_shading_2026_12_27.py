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
        assert np.abs(f(image, slant=slant, tilt=tilt) - z).max() < 0.03 * z.max()


def test_frontal_light_says_that_it_is_no_height():
    image = scene(0.0, 0.0)[1]
    with pytest.warns(RuntimeWarning, match="slant"):
        out = rc.sfs_pentland(image)
    assert np.abs(out - (image - image.min())).max() < 1e-12          # as before
