"""scalartransport on receipt: other flows against closed forms and random walkers, and what used to be wrong without a word."""
import math
import warnings

import numpy as np
import pytest

import scalartransport as S

G = S.gaussian_puff


def _quiet(f, *a, **k):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        return f(*a, **k)


def test_diagonal_flow_and_cells_of_two_sizes():
    h = (0.001, 0.002)
    r = _quiet(S.scalar_transport_2d, G((160, 80), h, (0.05, 0.05), 0.016), (0.04, 0.03), 5e-5, h, 1.0, n_frames=2)
    e = G((160, 80), h, (0.09, 0.08), math.sqrt(0.016 ** 2 + 1e-4))
    assert np.abs(r["frames"][-1] - e).max() < 0.02 * e.max()


def test_a_diverging_flow_thins_the_smoke_as_the_exact_answer_and_says_so():
    n, h, a = 128, 0.2 / 128, 0.5
    x = np.arange(n) * h - 0.1
    u = np.stack(np.broadcast_arrays(a * x[:, None], a * x[None, :]))
    with pytest.warns(RuntimeWarning, match="divergence"):
        r = S.scalar_transport_2d(G((n, n), h, (0.11, 0.1), 0.012), u, 0.0, h, 1.0, n_frames=2, boundary="open")
    s = math.exp(a)
    e = G((n, n), h, (0.1 + 0.01 * s, 0.1), 0.012 * s)
    assert np.abs(r["frames"][-1] - e).max() < 0.02 * e.max()
    assert r["divergence_per_s"] == pytest.approx(2 * a, rel=1e-9)


def test_a_shear_flow_spreads_as_random_walkers_do():
    n, h, D, rng = 128, 0.2 / 128, 5e-5, np.random.default_rng(0)
    rows = np.arange(n)[:, None] * h * np.ones(n)
    r = S.scalar_transport_2d(G((n, n), h, (0.1, 0.1), 0.01), np.stack([0 * rows, rows - 0.1]), D, h, 1.0, n_frames=2)
    p = rng.normal(0, 0.01, (2, 200000))
    for _ in range(100):
        q = p + rng.normal(0, math.sqrt(2 * D * 0.01), p.shape)
        p = np.stack([q[0], q[1] + 0.005 * (p[0] + q[0])])
    c = r["frames"][-1] / r["frames"][-1].sum()
    y, x = rows - 0.1, rows.T - 0.1
    got = [(c * y * y).sum(), (c * x * x).sum(), (c * y * x).sum()]
    assert np.allclose(got, np.cov(p)[[0, 1, 0], [0, 1, 1]], rtol=0.03)


@pytest.mark.parametrize("boundary", ["closed", "open"])
def test_random_flows_never_go_negative_and_balance(boundary):
    rng = np.random.default_rng(3)
    for _ in range(40):
        c = rng.random((9, 11)) * (rng.random((9, 11)) < 0.3)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r = S.scalar_transport_2d(c, rng.normal(size=(2, 9, 11)), 0.3, 1.0, 2.0, boundary=boundary, n_frames=2)
        assert r["frames"].min() > -1e-15
        assert abs(r["mass"][0] - r["mass"][-1] - r["mass_out_through_border"]) < 1e-12


def test_a_thin_puff_on_coarse_cells_is_reported():
    def run(n):
        h = 0.2 / n
        r = S.scalar_transport_2d(G((n, n), h, (0.06, 0.05), 0.01), (0.02, 0.05), 2e-5, h, 1.0, n_frames=2)
        return r, 1 - r["frames"][-1].max() / G((n, n), h, (0.08, 0.10), math.sqrt(1.4e-4)).max()
    with pytest.warns(RuntimeWarning, match="too thin for these cells"):
        r, low = run(32)
    assert 0.25 < low < 0.32 and 0.8 * low < r["peak_loss_estimate"] < 1.6 * low
    r, low = _quiet(run, 128)
    assert low < 0.03 and r["peak_loss_estimate"] < 0.06


def test_walls_and_borders_that_do_not_fit_the_flow_are_reported():
    c = G((32, 32), 0.01, (0.1, 0.1), 0.03)
    with pytest.warns(RuntimeWarning, match="closed wall"):
        S.scalar_transport_2d(c, (0.0, 0.2), 0.0, 0.01, 2.0, n_frames=2)
    with pytest.warns(RuntimeWarning, match="open border"):
        S.scalar_transport_2d(c, (0.0, 0.0), 2e-3, 0.01, 5.0, boundary="open", n_frames=2)
    g = (np.mgrid[0:64, 0:64] + 0.5) / 64 * np.pi                       # a vortex that turns along its walls
    u = 0.05 * np.stack([-np.sin(g[0]) * np.cos(g[1]), np.cos(g[0]) * np.sin(g[1])])
    _quiet(S.scalar_transport_2d, G((64, 64), 0.01, (0.2, 0.3), 0.08), u, 1e-3, 0.01, 5.0, n_frames=2)


def test_the_size_of_the_numbers_does_not_matter():
    c = G((24, 24), 0.01, (0.1, 0.1), 0.03, total=1e-3)
    a = S.scalar_transport_2d(c, (0.02, 0.01), 1e-5, 0.01, 1.0, n_frames=2)
    for s in (1e-200, 1e200):
        b = S.scalar_transport_2d(c * s, (0.02, 0.01), 1e-5, 0.01, 1.0, n_frames=2)
        assert np.allclose(b["frames"] / s, a["frames"], rtol=1e-12, atol=1e-12)
    b = S.scalar_transport_2d(c.astype(np.float32), (0.02, 0.01), 1e-5, 0.01, 1.0, n_frames=2)
    assert np.allclose(b["frames"], a["frames"], rtol=1e-5, atol=1e-6)


def test_a_puff_thinner_than_a_cell_keeps_its_amount():
    for s in (0.0005, 0.002, 0.03):
        assert G((64, 64), 0.01, (0.31, 0.317), s, total=2.5).sum() * 1e-4 == pytest.approx(2.5, rel=1e-9)


@pytest.mark.parametrize("change, words", [
    (dict(concentration=-np.ones((8, 8))), "concentration must be >= 0"),
    (dict(concentration=np.ones((8, 8)) * 1j), "complex"),
    (dict(concentration=np.ma.masked_array(np.ones((8, 8)), np.eye(8))), "masked"),
    (dict(concentration=[["a"]]), "array of numbers"),
    (dict(velocity_m_s=(0.0, float("nan"))), "velocity_m_s must be finite"),
    (dict(velocity_m_s=np.zeros((8, 8, 2))), "component first"),
    (dict(cell_size_m=(0.1, 0.1, 0.1)), "one per axis"),
    (dict(n_frames=2.5), "whole number"),
    (dict(n_frames=10 ** 8), "fewer frames"),
    (dict(velocity_m_s=(1e9, 0.0)), "check the units"),
    (dict(source=-np.ones((8, 8)) * 5), "takes away more"),
])
def test_wrong_input_is_refused_with_the_reason(change, words):
    good = dict(concentration=np.ones((8, 8)), velocity_m_s=(0.0, 0.0), diffusivity_m2_s=1e-3, cell_size_m=0.1, duration_s=100.0)
    S.scalar_transport_2d(**good)
    with pytest.raises(ValueError, match=words):
        S.scalar_transport_2d(**{**good, **change})
