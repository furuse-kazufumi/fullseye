"""Truth: a centred average commutes with turning the film round."""
import numpy as np
import pytest
import videops


@pytest.mark.parametrize("frames", [2, 4, 6])
def test_clamped_film_window_stays_centred(frames):
    v = np.random.default_rng(2).random((frames, 3, 3))          # window 7 does not fit
    assert np.allclose(videops.moving_average(v[::-1], 7), videops.moving_average(v, 7)[::-1], rtol=0, atol=1e-12)
