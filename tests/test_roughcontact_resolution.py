"""粗面接触の釣り合いと収束の門。 / Check equilibrium and convergence."""

import math
from sys import float_info

import numpy as np
import pytest

from roughcontact import rough_contact


def _periodic_displacement(pressure, pixel, modulus):
    """Independent full complex FFT of the half-space law. / 独立な複素 FFT の半空間応答。"""
    ky = np.fft.fftfreq(pressure.shape[0], d=pixel)[:, None]
    kx = np.fft.fftfreq(pressure.shape[1], d=pixel)[None, :]
    k = np.hypot(ky, kx)
    compliance = np.zeros_like(k)
    np.divide(1, math.pi * modulus * k, out=compliance, where=k != 0)
    return np.fft.ifft2(np.fft.fft2(pressure) * compliance).real


def test_signed_gap_and_complementarity_on_spike_and_cutoff():
    pixel, modulus = 0.005, 80
    impulse = np.zeros((8, 8))
    impulse[4, 4] = 1
    unit = _periodic_displacement(impulse, pixel, modulus)
    height = 1e-4 * impulse
    load_limit = height.max() / (unit.max() - unit.min())
    collapse = height.max() * (1 - 1 / unit.size) / unit.max()
    force = (load_limit + collapse) * pixel ** 2 / 2
    options = dict(E1_MPa=modulus, nu1=0, periodic=True, force_N=force)

    for cap in (1, 200):
        result = rough_contact(height, pixel, max_iter=cap, **options)
        p = result["pressure_MPa"]
        signed = height.max() - result["approach_mm"] - height + _periodic_displacement(p, pixel, modulus)
        np.testing.assert_allclose(result["gap_mm"], signed, rtol=0, atol=2e-19)
        assert result["min_gap_mm"] == pytest.approx(signed.min(), rel=0, abs=2e-19)
        assert result["force_N"] == pytest.approx(force, rel=5e-16)
        assert p.min() == 0
        if cap == 1:
            assert not result["converged"]
            assert result["min_gap_mm"] < -1e-6
        else:
            assert result["converged"]
            assert signed.min() >= -result["gap_tolerance_mm"]
            assert abs(signed[p > 0]).max() <= result["gap_tolerance_mm"]
            assert result["complementarity_MPa_mm"] <= p.max() * result["gap_tolerance_mm"]
            assert np.count_nonzero(p) > 1


def test_refuse_subnormal_force_or_mean_pressure():
    flat = np.zeros((4, 4))
    options = dict(E1_MPa=182, nu1=0, periodic=True)
    with pytest.raises(ValueError, match="square pixels"):
        rough_contact(flat, (0.01, 0.02), force_N=0.1, **options)
    with pytest.raises(ValueError, match="force_N is too small"):
        rough_contact(flat, 1.0, force_N=1e-322, **options)
    with pytest.raises(ValueError, match="applied pressure exceeds the numeric range"):
        rough_contact(flat, 1.0, force_N=float_info.min, **options)
    result = rough_contact(flat, 1.0, force_N=1e-300, **options)
    assert result["converged"] and result["force_N"] == pytest.approx(1e-300, rel=1e-14, abs=0)


def test_rough_contact_facade_and_ledger():
    import fullseye as fs

    assert {"rough_contact", "love_kernel"} <= set(fs.__all__)
    kw = dict(E1_MPa=80, nu1=0, periodic=True, force_N=0.1)
    a = fs.rough_contact(np.zeros((5, 8)), 0.01, **kw)
    b = fs.ledger.rough_contact(np.zeros((5, 8)), 0.01, **kw)
    assert a["converged"] and b["converged"] and "leak" not in a
    assert np.array_equal(a["pressure_MPa"], b["pressure_MPa"])
    assert [r["name"] for r in fs.list_ops(search="rough_contact", include_ledger=True)] == ["rough_contact"]
    np.testing.assert_array_equal(fs.love_kernel(5, 8, 0.01, 80), fs.ledger.love_kernel(5, 8, 0.01, 80))
