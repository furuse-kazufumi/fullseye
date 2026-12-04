import numpy as np
import pytest

import volops


def test_vol_local_std_rejects_nonfinite_volume_before_calculation():
    volume = np.ones((3, 3, 3), dtype=np.float64)
    volume[1, 1, 1] = np.nan

    with pytest.raises(ValueError, match="non-finite"):
        volops.vol_local_std(volume, size=3)
