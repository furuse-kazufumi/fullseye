"""shallow_water_2d: water at rest stays at rest, Ritter's dam break, Thacker's bowl, the volume balance."""
import math

import numpy as np
import pytest

import shallowwater as S


def _ritter(x, t, h0, g=9.81):
    c0 = math.sqrt(g * h0)
    s = x / t
    return np.where(s <= -c0, h0, np.where(s >= 2 * c0, 0.0, (2 * c0 - s) ** 2 / (9 * g)))


def _dam(n):
    dx = 2.0 / n
    x = (np.arange(n) + 0.5) * dx - 1.0
    return np.repeat(np.where(x < 0, 0.1, 0.0)[None, :], 3, axis=0), x, dx


@pytest.mark.parametrize("order", [1, 2])
def test_water_at_rest_over_a_bumpy_partly_dry_bed_stays_at_rest(order):
    rng = np.random.default_rng(0)
    n, dx = 30, 0.05
    yy, xx = np.mgrid[0:n, 0:n] * dx
    bed = 0.3 * np.exp(-((xx - 0.75) ** 2 + (yy - 0.75) ** 2) / 0.1) + 0.05 * rng.random((n, n))
    depth = np.maximum(0.0, 0.25 - bed)
    assert (depth == 0).any()
    res = S.shallow_water_2d(depth, dx, 0.5, bed_m=bed, order=order, n_frames=2)
    assert np.abs(res["velocity_m_s"][-1]).max() < 1e-12
    assert np.abs(res["depth_m"][-1] - depth).max() < 1e-12
    assert abs(res["conserved"]["balance_m3"]) < 1e-15


def test_ritter_dam_break_converges_and_rows_match_columns():
    errs = []
    for n in (100, 200):
        h0, x, dx = _dam(n)
        res = S.shallow_water_2d(h0, dx, 0.2, n_frames=2)
        errs.append(np.abs(res["depth_m"][-1][1] - _ritter(x, 0.2, 0.1)).mean() * 2.0)
        assert abs(res["conserved"]["balance_m3"]) < 1e-15
    assert errs[1] < 6e-4 and errs[0] / errs[1] > 1.7
    h0, x, dx = _dam(100)
    a = S.shallow_water_2d(h0, dx, 0.2, n_frames=2)["depth_m"][-1][1]
    b = S.shallow_water_2d(h0.T.copy(), dx, 0.2, n_frames=2)["depth_m"][-1][:, 1]
    assert np.array_equal(a, b)


def test_first_order_is_less_accurate_on_the_dam_break():
    h0, x, dx = _dam(100)
    e1 = np.abs(S.shallow_water_2d(h0, dx, 0.2, order=1, n_frames=2)["depth_m"][-1][1] - _ritter(x, 0.2, 0.1)).mean()
    e2 = np.abs(S.shallow_water_2d(h0, dx, 0.2, order=2, n_frames=2)["depth_m"][-1][1] - _ritter(x, 0.2, 0.1)).mean()
    assert e2 < 0.7 * e1


def test_thacker_bowl_with_a_moving_shoreline():
    h0, a, eta = 0.1, 1.0, 0.5
    errs = []
    for n in (32, 64):
        dx = 4.0 / n
        start = S.thacker_bowl((n, n), dx, 0.0, h0, a, eta)
        half = 0.5 * start["period_s"]
        res = S.shallow_water_2d(start["depth_m"], dx, half, bed_m=start["bed_m"],
                                 velocity_m_s=start["velocity_m_s"], n_frames=2)
        truth = S.thacker_bowl((n, n), dx, half, h0, a, eta)
        errs.append(np.abs(res["depth_m"][-1] - truth["depth_m"]).sum() * dx * dx)
        assert abs(res["conserved"]["balance_m3"]) < 1e-14
        assert res["depth_m"].min() >= 0.0
    assert errs[1] < 7e-3 and errs[0] / errs[1] > 2.0


def test_thacker_bowl_closed_form():
    tb = S.thacker_bowl((9, 9), 0.25, 0.0, 0.1, 1.0, 0.5)
    w = math.sqrt(2 * 9.81 * 0.1) / 1.0
    assert tb["omega_rad_s"] == pytest.approx(w)
    assert tb["period_s"] == pytest.approx(2 * math.pi / w)
    wet = tb["depth_m"] > 0
    assert np.allclose(tb["velocity_m_s"][0][wet], 0.5 * w) and np.allclose(tb["velocity_m_s"][1][wet], 0.0)
    assert np.all(tb["velocity_m_s"][:, ~wet] == 0.0)


def test_open_border_balance():
    h = np.full((12, 30), 0.1)
    h[:, :8] = 0.2
    res = S.shallow_water_2d(h, 0.05, 1.0, velocity_m_s=(0.0, 0.5), boundary="open", n_frames=3)
    c = res["conserved"]
    assert abs(c["volume_m3"][-1] - c["volume_m3"][0] + c["out_m3"]) < 1e-14
    assert abs(c["balance_m3"]) < 1e-14


def test_refinement_reports_the_difference_to_half_cells():
    h0, x, dx = _dam(40)
    res = S.shallow_water_2d(h0, dx, 0.1, n_frames=3, refinement=True)
    l1 = res["refinement"]["l1_depth_m"]
    assert l1.shape == (3,) and l1[0] == 0.0 and 0 < l1[-1] < 0.01
    assert res["refinement"]["n_steps_fine"] > res["n_steps"]


def test_a_step_beyond_the_limit_stops_with_the_reason():
    h0, x, dx = _dam(100)
    with pytest.raises(ValueError, match="largest stable step"):
        S.shallow_water_2d(h0, dx, 0.2, dt_s=0.01)
    res = S.shallow_water_2d(h0, dx, 0.02, dt_s=0.002, n_frames=2)
    assert res["courant_max"] <= 0.5


@pytest.mark.parametrize("kw", [
    {"depth_m": -np.ones((4, 4))},
    {"depth_m": np.full((4, 4), np.nan)},
    {"depth_m": np.ones(5)},
    {"bed_m": np.zeros((3, 3))},
    {"velocity_m_s": np.zeros((3, 4, 4))},
    {"boundary": "periodic"},
    {"order": 3},
    {"cell_size_m": 0},
    {"duration_s": -1},
    {"n_frames": 0},
])
def test_refusals(kw):
    args = {"depth_m": np.ones((4, 4)) * 0.1, "cell_size_m": 0.1, "duration_s": 0.1}
    args.update(kw)
    with pytest.raises(ValueError):
        S.shallow_water_2d(**args)
