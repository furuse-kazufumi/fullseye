"""Smoke carried by a flow and spread by diffusion: against the closed form of a Gaussian puff (design 4.1)."""
import math

import numpy as np
import pytest

import scalartransport as S


def _err_2d(n, u, D, T=1.0, L=0.2, s0=0.01, start=(0.06, 0.05)):
    h = L / n
    r = S.scalar_transport_2d(S.gaussian_puff((n, n), h, start, s0), u, D, h, T, n_frames=2)
    exact = S.gaussian_puff((n, n), h, (start[0] + u[0] * T, start[1] + u[1] * T), math.sqrt(s0 ** 2 + 2 * D * T))
    return np.abs(r["frames"][-1] - exact).sum() * h * h, r


def test_a_puff_spreads_as_the_closed_form_to_second_order():
    e = [_err_2d(n, (0.0, 0.0), 1e-4, start=(0.1, 0.1))[0] for n in (32, 64, 128)]
    assert all(1.9 < math.log2(e[i] / e[i + 1]) < 2.2 for i in range(2)), e


def test_a_puff_carried_by_a_uniform_flow_moves_and_spreads_to_second_order():
    runs = [_err_2d(n, (0.02, 0.05), 2e-5) for n in (32, 64, 128)]
    e = [x[0] for x in runs]
    assert all(1.8 < math.log2(e[i] / e[i + 1]) < 2.3 for i in range(2)), e
    r = runs[-1][1]
    assert abs(r["mass"][-1] - r["mass"][0]) < 1e-14 and r["frames"].min() >= 0.0
    assert r["courant"] + r["diffusion_number"] <= 0.5 + 1e-12


def test_three_dimensions_converge_too():
    e = []
    for n in (12, 24, 48):
        L, h, D, s0, T, u = 0.1, 0.1 / n, 2e-5, 0.01, 0.5, (0.01, 0.0, 0.02)
        r = S.scalar_transport_3d(S.gaussian_puff((n, n, n), h, (0.04, 0.05, 0.04), s0), u, D, h, T, n_frames=2)
        ex = S.gaussian_puff((n, n, n), h, (0.04 + u[0] * T, 0.05, 0.04 + u[2] * T), math.sqrt(s0 ** 2 + 2 * D * T))
        e.append(np.abs(r["frames"][-1] - ex).sum() * h ** 3)
        assert abs(r["mass"][-1] - r["mass"][0]) < 1e-14
    assert all(1.8 < math.log2(e[i] / e[i + 1]) < 2.4 for i in range(2)), e


def test_a_swirling_flow_keeps_the_total_and_stays_positive():
    n, h = 64, 1.0 / 64
    rr, cc = (np.mgrid[0:n, 0:n] + 0.5) * h
    psi_r, psi_c = rr - 0.5, cc - 0.5
    u = np.stack([-psi_c, psi_r]) * 0.5                    # a solid-body turn, no divergence
    c0 = S.gaussian_puff((n, n), h, (0.3, 0.5), 0.05)
    r = S.scalar_transport_2d(c0, u, 1e-4, h, 2.0, n_frames=5)
    assert np.all(np.abs(r["mass"] - r["mass"][0]) < 1e-14) and r["frames"].min() >= 0.0
    assert r["frames"].max() <= c0.max() * (1 + 1e-12)      # no new maxima


def test_an_open_border_and_a_source_balance_to_rounding():
    n, h = 64, 0.2 / 64
    src = np.zeros((n, n))
    src[50, 10] = 5.0 / (h * h)                             # 5 units per second from one cell
    r = S.scalar_transport_2d(S.gaussian_puff((n, n), h, (0.1, 0.15), 0.01), (0.0, 0.08), 1e-4, h, 3.0,
                              source=src, boundary="open", n_frames=4)
    assert r["mass_from_sources"] == pytest.approx(15.0, rel=1e-12)
    assert r["mass_out_through_border"] > 1.0
    assert r["mass"][-1] == pytest.approx(r["mass"][0] + r["mass_from_sources"] - r["mass_out_through_border"],
                                          abs=1e-12)


def test_a_step_beyond_the_limit_and_bad_inputs_are_refused():
    c = np.zeros((16, 16))
    with pytest.raises(ValueError, match="too long"):
        S.scalar_transport_2d(c, (0.1, 0.0), 1e-3, 0.01, 1.0, dt_s=0.1)
    with pytest.raises(ValueError, match="velocity_m_s"):
        S.scalar_transport_2d(c, np.zeros((2, 8, 8)), 0.0, 0.01, 1.0)
    with pytest.raises(ValueError, match="diffusivity"):
        S.scalar_transport_2d(c, (0.0, 0.0), -1.0, 0.01, 1.0)
    with pytest.raises(ValueError, match="boundary"):
        S.scalar_transport_2d(c, (0.0, 0.0), 0.0, 0.01, 1.0, boundary="periodic")
    with pytest.raises(ValueError, match="finite"):
        S.scalar_transport_3d(np.full((4, 4, 4), np.nan), (0.0, 0.0, 0.0), 0.0, 0.01, 1.0)
