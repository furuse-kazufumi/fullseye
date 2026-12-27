"""Independent review of 1.3.8 (REV138D): one-sided limits and constant samples. The truth is the drawing, exact arithmetic or a closed formula."""
import numpy as np
import pytest

import spc

REL = 2.3e-10


@pytest.mark.parametrize("lsl, usl, sigma, cpk, ppk", [(None, 7, None, 0.5, 0.5), (7, None, 1.0, -1.0, -0.5)])
def test_one_specification_limit(lsl, usl, sigma, cpk, ppk):
    r = spc.spc_capability([2, 4, 6], lsl, usl, sigma=sigma)
    assert r["cpk"] == pytest.approx(cpk, rel=REL) and r["ppk"] == pytest.approx(ppk, rel=REL)
    assert r["cp"] is None and r["pp"] is None and r["midpoint"] is None


def test_no_specification_limit_is_refused():
    with pytest.raises(ValueError, match="at least one"):
        spc.spc_capability([2, 4, 6], None, None)


@pytest.mark.parametrize("sample", [[0.1] * 3, [0.3, 0.1 + 0.2, 0.3], [1e6 + 0.1] * 7])
def test_rounding_is_no_spread(sample):
    with pytest.raises(ValueError, match="constant"):
        spc.spc_capability(sample, 0, 2e6)
    r = spc.spc_capability(sample, 0, 2e6, sigma=0.1)
    assert r["pp"] is None and r["ppk"] is None and r["std_overall"] == 0


@pytest.mark.parametrize("subgroup, within", [(3, "pooled"), (3, "rbar")])
def test_rounding_inside_the_subgroups_is_no_spread(subgroup, within):
    with pytest.raises(ValueError, match="constant"):
        spc.spc_capability([0.1] * 3 + [0.7] * 3, 0, 1, subgroup=subgroup, within=within)


def test_a_true_spread_that_is_small_is_kept():
    x = 1000 + 1e-9 * np.array([0.0, 1, 2, 3])
    assert spc.spc_capability(x, 999, 1001)["std_overall"] == pytest.approx(np.std(x, ddof=1), rel=REL)
