"""Polarisation review 078: the DoP check follows the caller's precision, and float32 norms neither under- nor
overflow."""
import numpy as np
import pytest

import optics
import polar_gpu as PG


def _full(n, intensity, dtype):
    rng = np.random.default_rng(123)
    d = rng.normal(size=(n, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    return np.column_stack([np.full(n, intensity), d * intensity]).astype(dtype)


@pytest.mark.parametrize("intensity", [1e-30, 1e-6, 1.0, 1e6, 1e30])
def test_the_field_check_takes_fully_polarised_float32_at_the_callers_precision(intensity):
    """R123_OPEX-1: judged at float64's 1e-9 after the cast, 24 to 53 % of these were refused."""
    f = _full(10000, intensity, np.float32)
    assert PG._stokes_field_problem(f.astype(np.float64), optics._stokes_rel_tol(f)) == 0
    assert PG._stokes_field_problem(f.astype(np.float64), 1e-9) > 0       # what the old check saw


def test_the_field_check_refuses_float64_above_dop_1_whatever_the_tensor_type():
    """R123_OPEX-3: with dtype="float32" a float64 field with DoP 1 + 5e-7 was accepted."""
    x = np.array([1.0, 1.0 + 5e-7, 0.0, 0.0]).reshape(1, 1, 4)
    assert PG._stokes_field_problem(x, optics._stokes_rel_tol(x)) == 1


def test_the_safe_square_range_follows_the_tensor_precision():
    torch = pytest.importorskip("torch")
    assert PG._safe_square_range(torch.float64) == (1e-150, 1e150)
    lo, hi = PG._safe_square_range(torch.float32)
    assert 1e-16 < lo < 1e-14 and 1e15 < hi < 1e16


def test_mueller_chain_apply_takes_a_float32_field_and_refuses_a_float64_one_above_dop_1():
    pytest.importorskip("torch")
    f = _full(5000, 1.0, np.float32).reshape(50, 100, 4)
    for dt in ("float64", "float32"):
        PG.mueller_chain_apply([("quarter_wave", 30.0, 90.0)], f, device="cpu", dtype=dt)
    x = np.array([1.0, 1.0 + 5e-7, 0.0, 0.0]).reshape(1, 1, 4)
    for dt in ("float64", "float32"):
        with pytest.raises(ValueError, match="unphysical"):
            PG.mueller_chain_apply([("polarizer", 0.0)], x, device="cpu", dtype=dt)


@pytest.mark.parametrize("scale", [1e-30, 1e-25, 1e20, 1e30])
def test_float32_tensors_measure_the_polarised_part_at_any_magnitude(scale):
    """R123_OPEX-2: at 1e-30 fully polarised light read dop 0 and DoP = 2 was accepted; at 1e20 every fully
    polarised vector was refused."""
    torch = pytest.importorskip("torch")
    ok = torch.tensor([1.0, 0.6, 0.8, 0.0], dtype=torch.float32) * scale
    assert float(PG.stokes_analyze_batch(ok)["dop"]) == pytest.approx(1.0, rel=1e-5)
    with pytest.raises(ValueError, match="unphysical"):
        PG.stokes_analyze_batch(torch.tensor([1.0, 2.0, 0.0, 0.0], dtype=torch.float32) * scale)
