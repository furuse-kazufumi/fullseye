"""tf_radon_sinogram / xsk2_radon: nothing of a non-square image leaves the detector.

Truth: the total of a projection is the same at every angle, and the centre of mass of the projection at angle t is the
projection of the object's centre of mass (moments 0 and 1 of the Radon transform)."""
import warnings

import numpy as np
import pytest

import fullseye as fs


def moments(sino):
    s = np.asarray(sino, float)
    return s.sum(1), (s * np.arange(s.shape[1])).sum(1) / np.maximum(s.sum(1), 1e-12)


@pytest.mark.parametrize("shape,centre", [((40, 90), (12, 8)), ((90, 40), (80, 30))])
def test_mass_and_centre(shape, centre):
    H, W = shape
    im = np.zeros(shape)
    im[centre[0] - 3:centre[0] + 4, centre[1] - 3:centre[1] + 4] = 1.0
    D = int(np.ceil(np.hypot(H, W)))                          # detector pixels before the resize
    y = centre[0] + (D - H) // 2                              # the object in the padded square
    x = centre[1] + (D - W) // 2

    with warnings.catch_warnings():
        warnings.simplefilter("error")                        # scikit-image warns when content leaves the circle
        a = fs.apply(im, "tf_radon_sinogram", a=1.0, b=0.5, on_error="raise")
        b = np.asarray(fs.apply(im, "xsk2_radon", on_error="raise")).T
    m, c = moments(a)                                          # rows: angle; columns: detector 0..D-1 in W samples
    t = np.pi * np.arange(H) / H
    mid = (D - 1) / 2.0
    assert m.min() > 0.8 * m.max()                             # D pixels read at W points: up to 20 % for a 7 px object
    assert np.abs(c * (D - 1) / (W - 1) - (mid + (x - mid) * np.cos(t) + (y - mid) * np.sin(t))).max() < 0.5
    m, c = moments(b)                                          # scikit-image: axis at D//2, other sense of rotation
    t = np.pi * ((np.arange(W) + 0.5) / W - 0.5 / max(H, W))
    mid = D // 2
    assert m.min() > 0.9 * m.max()
    assert np.abs((c + 0.5) * D / H - 0.5 - (mid + (x - mid) * np.cos(t) - (y - mid) * np.sin(t))).max() < 0.5
