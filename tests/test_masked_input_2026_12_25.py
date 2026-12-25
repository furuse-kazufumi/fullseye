"""Masked arrays at the entrances: the ops compute with the data under the mask (fault search h03 on 1.3.2)."""
import numpy as np
import pytest

import api


def _masked(value):
    x = np.random.default_rng(0).random((32, 32))
    m = np.zeros(x.shape, bool)
    m[5, 5:9] = True
    x[m] = value
    return np.ma.array(x, mask=m)


ENTRANCES = {
    "apply": lambda x, policy: api.apply(x, "otsu", on_error=policy),
    "region op": lambda x, policy: api.apply(x, "connection", on_error=policy),
    "two inputs": lambda x, policy: api.apply([np.zeros((32, 32)), x], "add_image", on_error=policy),
    "pipeline": lambda x, policy: api.run_pipeline(x, [("median", 0.5, 0.5), ("otsu", 0.5, 0.5)], on_error=policy),
}


@pytest.mark.parametrize("policy", ["raise", "fallback", "warn"])
@pytest.mark.parametrize("entrance", ENTRANCES)
@pytest.mark.parametrize("value", [np.nan, np.inf])
def test_a_nan_under_the_mask_is_refused(entrance, policy, value):
    with pytest.raises(ValueError):
        ENTRANCES[entrance](_masked(value), policy)
