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
    "region op": lambda x, policy: api.apply(x, "select_largest", on_error=policy),
    "two inputs": lambda x, policy: api.apply([np.zeros((32, 32)), x], "add_image", on_error=policy),
    "pipeline": lambda x, policy: api.run_pipeline(x, [("median", 0.5, 0.5), ("otsu", 0.5, 0.5)], on_error=policy),
}


ENTRANCES["template"] = lambda x, policy: api.apply(np.random.default_rng(1).random((64, 64)), "ncc_locate", template=x, on_error=policy)


@pytest.mark.parametrize("policy", ["raise", "fallback", "warn"])
@pytest.mark.parametrize("entrance", ENTRANCES)
def test_masked_entries_are_refused_with_a_way_out(entrance, policy):
    with pytest.raises(ValueError, match="4 of 1024 entries masked.*filled"):
        ENTRANCES[entrance](_masked(0.5), policy)


def test_allow_nonfinite_does_not_let_the_mask_through():
    with pytest.raises(ValueError, match="masked"):
        api.apply(_masked(np.nan), "otsu", allow_nonfinite=True)


@pytest.mark.parametrize("entrance", ENTRANCES)
def test_an_empty_mask_and_the_two_ways_out_give_the_plain_result(entrance):
    x = _masked(0.5)
    plain = np.asarray(ENTRANCES[entrance](np.asarray(x), "raise"))
    for same in (np.ma.array(np.asarray(x)), np.ma.array(np.asarray(x), mask=np.zeros(x.shape, bool)), x.filled(0.5)):
        assert np.array_equal(np.asarray(ENTRANCES[entrance](same, "raise")), plain)


@pytest.mark.parametrize("policy", ["raise", "fallback", "warn"])
@pytest.mark.parametrize("entrance", ENTRANCES)
@pytest.mark.parametrize("value", [np.nan, np.inf])
def test_a_nan_under_the_mask_is_refused(entrance, policy, value):
    with pytest.raises(ValueError):
        ENTRANCES[entrance](_masked(value), policy)
