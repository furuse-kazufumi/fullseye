"""Table dispersion after the review of round 127: evenly stepping rounded curves, rounded lines, padded tails."""
import numpy as np
import pytest

import fiberoptics as F
import materials as M


def _gvd(rec, x):
    return float(F.material_gvd(rec, x, x + 1e-6, 2)[0, 1])


@pytest.mark.parametrize("rows,x", [
    ([(800., 1.484), (900., 1.483), (1000., 1.482), (1100., 1.481), (1200., 1.480)], 1000.0),   # PMMA, 3 decimals
    ([(w, round(v, 3)) for w, v in zip(range(500, 701, 50), (1.436, 1.435, 1.434, 1.433, 1.432))], 600.0),
])
def test_a_rounded_curve_that_steps_evenly_is_refused_not_zero(rows, x):
    """R127 OPT-1: D = -0.0 against -93.6 ps/(nm km) for the PMMA rows."""
    rec = M.material_from_curves(n_curve=rows)
    with pytest.raises(ValueError):
        _gvd(rec, x)


@pytest.mark.parametrize("dec", [5, 6, 7, 8, 9])
def test_a_rounded_line_gives_zero_up_to_both_ends(dec):
    """R127 OPT-5: at 8 and 9 decimals the ends were refused (the least-squares line is off by more than half a unit)."""
    w = np.arange(400.0, 1001.0, 50.0)
    rec = M.material_from_curves(n_curve=list(zip(w.tolist(), np.round(1.6 - 1.234567891e-4 * (w - 500), dec).tolist())))
    for x in (420.0, 700.0, 980.0):
        assert _gvd(rec, x) == 0.0


def test_a_table_padded_with_a_constant_tail_is_not_refused_far_from_the_tail():
    """R127 OPTICS-MISSED-6: one flat run at the end was read as the rounding of the whole table."""
    w = np.arange(400.0, 1001.0, 10.0)
    n = M.material_dispersion("SILICA", 400, 1000, len(w))[:, 1].copy()
    n[-8:] = n[-8]
    rec = M.material_from_curves(n_curve=np.stack([w, n], 1))
    for x in (600.0, 800.0):
        truth = _gvd("SILICA", x)
        assert abs(_gvd(rec, x) - truth) < 0.05 * abs(truth)


def test_runs_in_two_places_still_show_the_rounding():
    """A staircase with flats in several places keeps its rounding unit (R121_DISP-1 stays fixed)."""
    y = np.array([1.5, 1.5, 1.49, 1.49, 1.48, 1.48, 1.47, 1.47]) * 1.000277
    assert M._rounding_unit(y) > 1e-3
