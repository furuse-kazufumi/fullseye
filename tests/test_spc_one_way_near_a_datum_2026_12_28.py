"""Capability of values that lie close together far from 0, with a limit anywhere: against the exact calculation with fractions. Two repairs of
this met in 1.3.11 (1.3.10: a limit at the mean; the charts: small spreads); there is one way now, and it has to do what each of them did."""
from decimal import Decimal, getcontext
from fractions import Fraction

import numpy as np
import pytest

import spc


@pytest.mark.parametrize("subgroup, within", [(None, "rbar"), (5, "pooled")])
@pytest.mark.parametrize("middle, spread", [(20.0, 0.01), (1e6, 1e-3), (1e9, 1e-5), (-5e8, 2e-4)])
@pytest.mark.parametrize("off", [1e-7, 0.4, 5.0])
def test_capability_agrees_with_fractions(middle, spread, off, subgroup, within):
    getcontext().prec = 50
    x = middle + spread * np.random.default_rng(4).standard_normal(50)
    exact = [Fraction(float(v)) for v in x]
    groups = [exact[i:i + (subgroup or 50)] for i in range(0, 50, subgroup or 50)]
    square = sum((v - sum(g) / len(g)) ** 2 for g in groups for v in g) / (50 - len(groups))
    deviation = Fraction((Decimal(square.numerator) / Decimal(square.denominator)).sqrt())
    limit = float(x.mean()) + off * spread
    got = spc.spc_capability(x, None, limit, subgroup=subgroup, within=within)
    assert got["std"] == pytest.approx(float(deviation), rel=2.3e-10)
    assert got["cpk"] == pytest.approx(float((Fraction(limit) - sum(exact) / 50) / (3 * deviation)), rel=2.3e-10, abs=1e-15)
