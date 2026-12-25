"""The refusal says the window rule that is applied (review 078, R121_DISP-5)."""
import numpy as np
import pytest

import fiberoptics as F
import materials as M


def _quadratic(n):
    xs = np.linspace(400.0, 1000.0, n)
    return M.material_from_curves(n_curve=[(x, 1.52 - 0.04 * (x / 1000 - 0.7) + 0.06 * (x / 1000 - 0.7) ** 2)
                                           for x in xs])


def test_a_seven_row_curve_is_refused_with_the_rule_it_breaks():
    """Three rows on each side were refused although the message asked for two."""
    with pytest.raises(ValueError) as e:
        F.material_gvd(_quadratic(7), 700, 700.001, 2)
    msg = str(e.value)
    assert "two window widths" in msg and "6 distinct rows" in msg and "0.8" in msg
    assert "at least 2 rows on each side)" not in msg


def test_an_eight_row_curve_gives_a_value():
    assert np.all(np.isfinite(np.asarray(F.material_gvd(_quadratic(8), 700, 700.001, 2), float)))
