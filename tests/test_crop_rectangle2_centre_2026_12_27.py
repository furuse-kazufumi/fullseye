"""Truth: in a picture whose value is a linear function, the mean of a centred crop is the value at the centre."""
import numpy as np
import pytest
import image_gen as ig

r, c = np.mgrid[:61, :61].astype(float)


@pytest.mark.parametrize("l1,l2", [(5, 3), (5.5, 3), (5.4, 3.3), (5.9, 2.7), (0.4, 0.2)])
@pytest.mark.parametrize("phi", [0.0, 0.5, -1.2])
def test_centre(l1, l2, phi):
    for im, want in ((r, 30.3), (c, 28.6)):
        out = ig.crop_rectangle2(im, 30.3, 28.6, phi, l1, l2)
        assert out.shape == (int(2 * l2 + 1), int(2 * l1 + 1))
        assert out.mean() == pytest.approx(want, abs=1e-9)
