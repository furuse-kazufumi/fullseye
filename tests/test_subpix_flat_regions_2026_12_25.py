"""sp_plateaus / sp_lowlands_center: checked against a plain search, one region at a time."""
import numpy as np
import pytest
from scipy import ndimage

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
