"""Second independent review of 1.3.8 (REV138E), liquids, air and grown surfaces: every truth here is made without the
formula of the product."""
import math
import warnings

import numpy as np
import pytest

import dropshape
import scalartransport
import shallowwater


# ---- shallowwater: the budget starts from the depth given ----------------------------------------------------------
@pytest.mark.parametrize("n_frames", [1, 2, 5])
def test_the_water_budget_does_not_depend_on_the_frames_asked_for(n_frames):
    h = np.full((3, 60), 0.02)
    h[:, :30] = 0.05
    r = shallowwater.shallow_water_2d(h, 0.02, 0.9, boundary="open", n_frames=n_frames)
    c = r["conserved"]
    left = float(r["depth_m"][-1].sum()) * 0.02 ** 2
    assert abs(c["out_m3"]) > 1e-6                                  # water did cross the border
    assert abs(left - float(h.sum()) * 0.02 ** 2 + c["out_m3"] - c["clipped_m3"]) < 1e-15
    assert abs(c["balance_m3"]) < 1e-15


def test_short_waves_at_the_start_are_reported_with_the_last_frame_only():
    x = np.arange(64) * 0.01
    h = np.tile(0.5 + 0.02 * np.cos(2 * np.pi * x / 0.16), (3, 1))   # waves a third as long as the water is deep
    got = []
    for n in (1, 2):
        with pytest.warns(RuntimeWarning, match="short against the depth"):
            got.append(shallowwater.shallow_water_2d(h, 0.01, 0.3, n_frames=n, order=1)["short_wave_error"])
    assert got[0] == pytest.approx(got[1], rel=1e-12)


# ---- dropshape: "determined" is about the interval that is returned ------------------------------------------------
def _noisy_drop(noise, seed, volume=5.0, angle=78.0, pix=0.0075):
    r = dropshape.drop_profile(volume, angle, surface_tension_mn_m=62.0)
    x, up = r["x_mm"] / pix, r["z_mm"] / pix
    pts = np.vstack([np.column_stack([400.0 - up, 300.0 + s * x]) for s in (1, -1)])[::12]
    return pts + np.random.default_rng(seed).normal(0.0, noise, pts.shape), pix


def test_a_determined_surface_tension_has_an_interval_within_its_promise():
    said = []
    for k in range(40):
        pts, pix = _noisy_drop(0.1 + 0.03 * k, k, 3.0)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            f = dropshape.drop_shape_fit(pts, 400.0, pix)
        lo, hi = f["surface_tension_interval_mn_m"]
        said.append(f["surface_tension_determined"])
        if said[-1]:
            assert 0.5 * (hi - lo) < 0.25 * f["surface_tension_mn_m"]
        else:
            assert f["surface_tension_mn_m"] is None and f["surface_tension_why"]
    assert any(said) and not all(said)                              # both sides of the limit were tried


# ---- scalartransport: a cell is judged by what it holds itself -----------------------------------------------------
@pytest.mark.parametrize("far", [0.0, 1.0, 1e4, 1e9])
@pytest.mark.parametrize("place", [(0, 0), (4, 5)])
def test_a_sink_that_empties_its_cell_is_refused_whatever_the_other_cells_hold(far, place):
    c = np.full((8, 8), 2e-6)
    c[place] = max(far, 2e-6)
    s = np.zeros_like(c)
    s[4, 4] = -5e-6                                                 # empty after 0.4 s
    with pytest.raises(ValueError, match="takes away more than there is"):
        scalartransport.scalar_transport_2d(c, (0, 0), 0.0, 0.1, 2.0, s, n_frames=2)
    r = scalartransport.scalar_transport_2d(c, (0, 0), 0.0, 0.1, 0.39, s, n_frames=2)
    assert r["frames"][-1][4, 4] == pytest.approx(2e-6 - 5e-6 * 0.39, rel=1e-6)


def test_a_sink_that_takes_exactly_what_there_is_is_still_answered():
    rng = np.random.default_rng(5)
    for _ in range(20):
        c = 10.0 ** rng.uniform(-6, 3, (6, 7))
        t = float(rng.uniform(0.5, 9.0))
        r = scalartransport.scalar_transport_2d(c, (0, 0), 0.0, 0.1, t, -c / t, n_frames=3, dt_s=t / 37)
        assert np.abs(r["frames"][-1]).max() < 1e-12 * c.max()
