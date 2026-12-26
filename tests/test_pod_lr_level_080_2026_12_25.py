"""Review 080 POD-A9095: the likelihood-ratio a90/95 of hit/miss data uses chi2_1(level), and the signal-response fit keeps chi2_1(2*level - 1)."""
import math

import numpy as np
import pytest

import pod


def _data(n=300, seed=9, mu=-0.5, sg=0.2):
    from scipy import stats
    rng = np.random.default_rng(seed)
    a = np.exp(rng.uniform(math.log(0.1), math.log(1.5), n))
    return a, rng.random(n) < stats.norm.cdf((np.log(a) - mu) / sg)


@pytest.mark.parametrize("level", [0.9, 0.95, 0.99])
def test_the_critical_value_is_chi2_1_at_the_level(level):
    from scipy import stats
    a, h = _data()
    g = pod.pod_hitmiss_fit({"a": a, "hit": h}, link="probit", log_size=True, level=level, n_grid=2)
    assert g["lr_chi2"] == pytest.approx(float(stats.chi2.ppf(level, 1)), rel=1e-12)


def test_the_signal_response_bound_keeps_its_critical_value():
    """The deviance of pod_from_ahat's bound is chi2_1(2*level - 1), as its docstring says."""
    from scipy import stats
    rng = np.random.default_rng(3)
    a = rng.uniform(0.05, 0.3, 60)
    fit = pod.pod_ahat_fit({"a": a, "ahat": 200 + 5000 * a + rng.normal(0, 100, 60)})
    r = pod.pod_from_ahat(fit, 600.0)
    x, y = a, np.asarray(fit["y"], float)

    def loglik(t):                                    # profile over slope and sigma with a90 fixed at t
        from scipy import optimize
        z = stats.norm.ppf(0.9)
        f = lambda p: -np.sum(stats.norm.logpdf(y, 600.0 + z * math.exp(p[1]) + p[0] * (x - t), math.exp(p[1])))
        return -optimize.minimize(f, [5000.0, math.log(100.0)], method="Nelder-Mead",
                                  options={"xatol": 1e-9, "fatol": 1e-11, "maxiter": 8000}).fun
    dev = 2.0 * (loglik(r["a90"]) - loglik(r["a90_95_lr"]))
    assert dev == pytest.approx(float(stats.chi2.ppf(0.90, 1)), rel=1e-3)
