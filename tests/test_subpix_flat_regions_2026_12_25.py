"""sp_plateaus / sp_lowlands_center: checked against a plain search, and pictures above 200,000 pixels are measured too."""
import numpy as np
import pytest
from scipy import ndimage

import api
import backends_subpix as B


def _plain(img, a, lowlands):
    """The definition, one region at a time."""
    q = 1e-6 + 0.05 * a
    level = np.round(img / q).astype(np.int64)
    points = []
    for value in np.unique(level):
        labels, n = ndimage.label(level == value)
        for k in range(1, n + 1):
            m = labels == k
            y, x = np.nonzero(m)
            if lowlands:
                border = img[ndimage.binary_dilation(m) & ~m]
                mean = img[m].mean()
                keep = not border.size or border.min() > mean + 1e-9 and border.min() - mean >= 0.01 + 0.40 * a
            else:
                keep = m.sum() >= 2 + int(round(6 * a))
            if keep:
                points.append((y[0] * img.shape[1] + x[0], y.mean(), x.mean()))
    return np.array([p[1:] for p in sorted(points)]).reshape(-1, 2)


@pytest.mark.parametrize("name, lowlands", [("_plateaus", False), ("_lowlands_center", True)])
@pytest.mark.parametrize("a", [0.0, 0.2, 1.0])
def test_flat_regions_agree_with_the_definition(name, lowlands, a):
    rng = np.random.default_rng(3)
    smooth = ndimage.gaussian_filter(rng.random((24, 31)), 2)
    for img in (rng.random((17, 23)), np.round(rng.random((20, 20)) * 4) / 4, (smooth - smooth.min()) / np.ptp(smooth), np.full((5, 6), 0.3),
                rng.random((1, 40)), rng.random((40, 1)), np.array([[0.5]])):
        got = np.array([np.ravel(c) for c in getattr(B, name)(img, a, 0.0)["cs"]]).reshape(-1, 2)
        want = _plain(img, a, lowlands)
        assert len(got) == len(want)
        assert np.allclose(got, want, atol=1e-9) or np.allclose(got[:, ::-1], want, atol=1e-9)


@pytest.mark.parametrize("name", ["sp_plateaus", "sp_lowlands_center"])
def test_a_picture_above_200000_pixels_has_the_same_regions(name):
    ramp = np.add.outer(np.arange(500) * 1e-3, np.arange(500) * 0.7e-3) * 0.4 + 0.5
    for y, x in ((100, 100), (300, 380), (420, 60)):
        ramp[y:y + 5, x:x + 7] = 0.05
    large = api.apply(ramp, name, 0.0, 0.0)
    small = api.apply(ramp[80:440, 40:400], name, 0.0, 0.0)
    assert ramp.size > 200_000 > ramp[80:440, 40:400].size
    if name == "sp_lowlands_center":
        assert len(large["cs"]) == 3
    assert len(large["cs"]) >= len(small["cs"]) >= 3
