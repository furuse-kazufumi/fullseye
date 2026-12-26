"""Truth: one component, or n equal ones, have nu and n*nu effective degrees of freedom exactly."""
import numpy as np
import pytest
import spc
from scipy.stats import t


def _budget(u, dof):
    return spc.gum_expanded({"u": u, "sensitivity": [1.0] * len(u), "dof": dof})


def test_one_component_keeps_its_degrees_of_freedom():
    for nu in range(1, 40):
        for u in (0.013, 0.05, 0.1, 0.3, 0.7, 1.1, 2.3):
            r = _budget([u], [nu])
            assert r["dof_used"][0] == nu
            assert r["coverage_factor"][0] == t.ppf(0.975, nu)


@pytest.mark.parametrize("n", [2, 3, 5, 7])
def test_equal_components_add_up(n):
    for u in (0.013, 0.1, 0.3, 0.7):
        assert _budget([u] * n, [9] * n)["dof_used"][0] == 9 * n


def test_a_real_fraction_is_still_cut():
    r = _budget([1.0, 1.0], [4, 5])                  # 4 / (1/4 + 1/5) = 8.888...
    assert r["dof_used"][0] == 8.0 and r["dof_effective"][0] == pytest.approx(80 / 9)


@pytest.mark.parametrize("nu", [1e6, 3e12, 1e13, 1e20])
def test_large_values_are_not_raised(nu):
    assert _budget([1.0], [nu])["dof_used"][0] == nu
