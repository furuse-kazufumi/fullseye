"""Truth: analytic derivatives, inverted after column scaling."""
import mathestimation as me
import numpy as np
import pytest


def _std(J, sigma):
    d = np.sqrt((J ** 2).sum(0))
    return sigma * np.sqrt(np.diag(np.linalg.inv((J / d).T @ (J / d)))) / d


def _gauss(x, A, mu, s):
    g = np.exp(-0.5 * ((x - mu) / s) ** 2)
    return np.stack([g, A * g * (x - mu) / s ** 2, A * g * (x - mu) ** 2 / s ** 3], 1)


@pytest.mark.parametrize("k", [1.0, 1e-3, 1e-6, 1e-9, 1e3])
def test_gaussian_peak_in_any_unit(k):
    x = np.linspace(-10, 10, 201) * k
    got = me.crlb_gaussian(x, [1.0, 0.0, 2 * k], 0.01)["std"]
    np.testing.assert_allclose(got, _std(_gauss(x, 1.0, 0.0, 2 * k), 0.01), rtol=1e-6)


def test_narrow_line_at_a_large_position():
    x = 1550.0 + np.linspace(-0.005, 0.005, 201)     # nm, line width 1 pm
    np.testing.assert_allclose(me.crlb_gaussian(x, [1.0, 1550.0, 0.001], 0.01)["std"],
                               _std(_gauss(x, 1.0, 1550.0, 0.001), 0.01), rtol=1e-4)


def test_decay_and_sinusoid_over_a_long_axis():
    x = np.linspace(0, 1e6, 500)
    A, q = 2.0, 3e-6
    J = np.stack([np.exp(-q * x), -A * x * np.exp(-q * x)], 1)
    np.testing.assert_allclose(me.crlb_gaussian(x, [A, q], 0.1, model="exp_decay")["std"], _std(J, 0.1), rtol=1e-6)
    f, p = 1.234e-5, 0.4
    w = 2 * np.pi * f * x + p
    J = np.stack([np.sin(w), A * 2 * np.pi * x * np.cos(w), A * np.cos(w)], 1)
    np.testing.assert_allclose(me.crlb_gaussian(x, [A, f, p], 0.1, model="sinusoid")["std"], _std(J, 0.1), rtol=1e-6)

