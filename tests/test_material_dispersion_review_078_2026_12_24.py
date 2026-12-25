"""Table dispersion: a rounded staircase is refused, a straight table gives 0 everywhere (review 078)."""
import numpy as np
import pytest

import fiberoptics as F
import materials as M


def _gvd(rec, x):
    return float(F.material_gvd(rec, x, x + 1e-6, 2)[0, 1])


def _bk7(lo, hi, step):
    w = np.arange(lo, hi + 0.5 * step, step)
    return w, M.material_dispersion("N-BK7", lo, hi, len(w))[:, 1]


@pytest.mark.parametrize("x", [500.0, 550.0, 700.0, 800.0, 900.0])
def test_a_curve_rounded_to_a_few_levels_is_refused_not_zero(x):
    """R121_DISP-1: N-BK7 at 2 decimals has only 3 levels; its flat stretches gave D = -0 (truth -662 .. -83)."""
    w, n = _bk7(450.0, 1000.0, 10.0)
    rec = M.material_from_curves(n_curve=list(zip(w, np.round(n, 2))))
    with pytest.raises(ValueError, match="too coarse|no dispersion"):
        _gvd(rec, x)


@pytest.mark.parametrize("form", ["float32", "scaled"])
def test_a_rounding_hidden_by_float32_or_a_factor_is_refused(form):
    """The rounding to 3 decimals no longer shows in the digits (float32, or divided by 1.00027): the flat steps show it."""
    w, n = _bk7(500.0, 1100.0, 2.0)
    r = np.round(n, 3)
    r = r.astype(np.float32) if form == "float32" else r / 1.00027
    rec = M.material_from_curves(n_curve=np.stack([w, r], 1))
    for x in (700.0, 800.0, 900.0):
        with pytest.raises(ValueError, match="too coarse|no dispersion"):
            _gvd(rec, x)


def test_a_rounded_square_of_n_has_the_right_sign():
    w = np.arange(600.0, 1201.0, 5.0)
    n = M.material_dispersion("N-SF11", 600, 1200, len(w))[:, 1]
    rec = M.material_from_curves(n_curve=np.stack([w, np.sqrt(np.round(n * n, 3))], 1))
    truth = _gvd("N-SF11", 800.0)
    try:
        got = _gvd(rec, 800.0)
    except ValueError:
        return
    assert got < 0 and abs(got - truth) < 0.15 * abs(truth)             # was +4.86 against -551.8


@pytest.mark.parametrize("rows,a,b,k", [
    ([(w, 1.5) for w in (500.0, 600.0, 700.0, 800.0, 900.0)], 600, 800, 3),
    ([(w, 1.6 - 1.234567891e-4 * (w - 500)) for w in range(400, 1001, 50)], 450, 950, 5),
])
def test_a_straight_or_constant_table_gives_zero_near_its_ends_and_with_few_rows(rows, a, b, k):
    """R121_DISP-2: 1.3.1 returned 0 for these; the window fit refused them near the ends and below 8 rows."""
    rec = M.material_from_curves(n_curve=rows)
    assert np.all(F.material_gvd(rec, a, b, k)[:, 1] == 0.0)


@pytest.mark.parametrize("rows,a,b,k", [
    ([(w, 1.6 - 1e-4 * (w - 500)) for w in (500.0, 600.0, 700.0, 800.0, 900.0)], 600, 800, 3),
    ([(w, 1.6 - 1e-4 * (w - 500)) for w in range(400, 1001, 100)], 600, 800, 3),
])
def test_a_line_that_steps_by_its_own_rounding_is_refused(rows, a, b, k):
    """R127 OPT-1: rows at 2 decimals that step evenly may be a rounded glass curve (D far from 0); refused."""
    rec = M.material_from_curves(n_curve=rows)
    with pytest.raises(ValueError):
        F.material_gvd(rec, a, b, k)


def test_a_line_rounded_to_6_decimals_gives_zero():
    w = np.linspace(500.0, 1500.0, 80)
    rec = M.material_from_curves(n_curve=list(zip(w, np.round(1.6 - 1.3e-4 * (w - 500), 6))))
    assert np.allclose(F.material_gvd(rec, 550, 1450, 5)[:, 1], 0.0, atol=1e-9)


def test_a_fine_table_is_unchanged():
    w, n = _bk7(600.0, 1100.0, 5.0)
    rec = M.material_from_curves(n_curve=list(zip(w, np.round(n, 6))))
    for x in (700.0, 800.0, 900.0):
        truth = _gvd("N-BK7", x)
        assert abs(_gvd(rec, x) - truth) < 0.03 * abs(truth)


def test_four_or_fewer_rows_on_a_line_are_still_refused():
    rec = M.material_from_curves(n_curve=[(500.0, 1.6), (700.0, 1.58), (900.0, 1.56), (1100.0, 1.54)])
    with pytest.raises(ValueError):
        _gvd(rec, 800.0)
