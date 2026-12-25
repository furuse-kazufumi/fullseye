"""Pins for the table fit (review 078, R121_DISP-6)."""

import numpy as np
import pytest

import materials as M
import octscan


def test_the_oct_group_index_is_taken_in_a_table_range():
    """m09: asking for a second derivative there would refuse water beyond 1.129 um."""
    assert octscan._group_index_at("WATER", 1300.0, "t") == pytest.approx(1.342, abs=0.01)


def test_a_cubic_curve_gives_its_third_derivative():
    """m15: a quadratic fit gives no third derivative."""
    a, b, c3 = 1.5, -0.02, 0.03                     # n = a + b (x - 0.7) + c3 (x - 0.7)^3, x in um
    xs = np.linspace(0.40, 1.00, 61)
    rec = M._record(M.material_from_curves(n_curve=[(1000 * x, a + b * (x - 0.7) + c3 * (x - 0.7) ** 3) for x in xs]),
                    "t")
    h = 1e-3
    pts = np.array([0.7 - 2 * h, 0.7 - h, 0.7 + h, 0.7 + 2 * h])
    n = M._n_for_derivative(rec, 0.7, pts, 3, "t")
    d3 = (n[3] - 2 * n[2] + 2 * n[1] - n[0]) / (2 * h ** 3)
    assert d3 == pytest.approx(6 * c3, rel=1e-3)
