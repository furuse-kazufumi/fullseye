"""R087, 11 findings, item 03: a smooth plastic hardly darkens when wet; wet_surface_appearance can now say so.

The op's formula is for a surface with no boundary of its own. A body with a smooth surface (n_body) traps light by total
reflection already when dry, and a water film does not change the critical angle to air, so wet / dry stays near 1.
The truth here is Saunderson's correction with Fresnel layers, computed independently with a finer rule.
"""
import numpy as np
import pytest

import watervision as V

NB, NW, LIGHT = 1.49, 1.333, 45.0


def _rs_rp(n1, n2, c1, c2):
    return ((n1 * c1 - n2 * c2) / (n1 * c1 + n2 * c2)) ** 2, ((n2 * c1 - n1 * c2) / (n2 * c1 + n1 * c2)) ** 2


def _stack(k, ns):
    tot = []
    for pol in (0, 1):
        r = np.zeros_like(k)
        for n1, n2 in list(zip(ns[:-1], ns[1:]))[::-1]:
            c1, c2 = np.sqrt(np.maximum(1 - (k / n1) ** 2, 0)), np.sqrt(np.maximum(1 - (k / n2) ** 2, 0))
            with np.errstate(invalid="ignore", divide="ignore"):
                a = np.where(k >= n2, 1.0, _rs_rp(n1, n2, c1, c2)[pol])
            r = np.where(a >= 1, 1.0, a + (1 - a) ** 2 * r / np.maximum(1 - a * r, 1e-300))
        tot.append(r)
    return (tot[0] + tot[1]) / 2


def _inside(ns):
    u = (np.arange(400000) + 0.5) / 400000
    return _stack(ns[0] * np.sqrt(u), ns).mean()


def _truth(a):
    k = np.array([np.sin(np.radians(LIGHT))])
    td, tw = 1 - _stack(k, (1.0, NB))[0], 1 - _stack(k, (1.0, NW, NB))[0]
    rd, rw = _inside((NB, 1.0)), _inside((NB, NW, 1.0))
    q = a / (td * (1 - rd) + rd * a)
    return tw * (1 - rw) * q / (1 - rw * q) / a


@pytest.mark.parametrize("a", [0.06, 0.2, 0.6, 0.8])
def test_smooth_plastic_hardly_changes_when_wet(a):
    r = V.wet_surface_appearance(a, 0.0, 100.0, 0.0, LIGHT, n_water=NW, n_body=NB)
    assert float(r["ratio"]) == pytest.approx(_truth(a), abs=2e-4)
    assert 1.0 < float(r["ratio"]) < 1.05


def test_without_n_body_nothing_changes():
    r = V.wet_surface_appearance(0.5, 0.5, 100.0, 0.0, LIGHT)
    assert float(r["ratio"]) < 0.8                      # the bare-surface formula, as before


def test_an_albedo_a_smooth_body_cannot_return_is_refused():
    with pytest.raises(ValueError, match="above what a smooth body"):
        V.wet_surface_appearance(0.99, 0.0, 100.0, 0.0, LIGHT, n_body=NB)
