"""回帰: 一様な高さの粗さ / Regression: roughness of constant heights."""

import numpy as np
import pytest

from roughness import profile_params, surface_params


@pytest.mark.parametrize("datum,n", [(0.2, 41), (-0.7, 53)])
@pytest.mark.parametrize("kind", ["profile", "band_declared", "band_checked"])
def test_constant_nonbinary_heights_refuse_undefined_moments(datum, n, kind):
    if kind == "profile":
        with pytest.raises(ValueError, match="Rq = 0"):
            profile_params(np.full(n, datum))
    else:
        with pytest.raises(ValueError, match="Sq = 0"):
            surface_params(np.full((17, n), datum), assume_filtered=(kind == "band_declared"))
