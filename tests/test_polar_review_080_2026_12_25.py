"""Polarisation review of round 127: a float32 result is taken by the next call, rel is checked, tiny and empty
fields (R127 OPT-2, OPT-8, OPT-11, OPTICS-MISSED-7)."""
import math

import numpy as np
import pytest

import optics
import polar_gpu as PG


def _full(shape, dtype, spread=0.0, seed=7):
    rng = np.random.default_rng(seed)
    d = rng.normal(size=shape + (3,))
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    s0 = 10.0 ** rng.uniform(-spread, 0.0, shape)
    return np.concatenate([s0[..., None], d * s0[..., None]], axis=-1).astype(dtype)


def test_the_float64_result_of_a_float32_field_goes_into_the_next_call():
    """R127 OPT-8: mueller_apply refused its own output from a float32 field (1397 of 3000)."""
    m = optics.mueller_element("quarter_wave", 30.0)
    out = optics.mueller_apply(m, _full((60, 50), np.float32, spread=3.0))
    assert out.dtype == np.float64
    again = optics.mueller_apply(m, out)
    assert again.shape == (60, 50, 4)


def test_the_float64_result_of_a_float32_vector_is_read_by_stokes_analyze():
    """R127 OPT-8: stokes_analyze called the result of a float32 vector 'not physically realisable'."""
    out = optics.mueller_apply(np.eye(4), np.array([1, .6, .8, 0], np.float32))
    assert optics.stokes_analyze(out)["dop"] <= 1.0


def test_a_float64_input_is_returned_as_computed():
    m = optics.mueller_element("quarter_wave", 30.0)
    s = np.array([1.0, 0.6, 0.8, 0.0])
    assert np.array_equal(optics.mueller_apply(m, s), m @ s)
    f = _full((20, 30), np.float64)
    assert np.array_equal(optics.mueller_apply(m, f), np.einsum("ij,...j->...i", m, f))


def test_an_unphysical_matrix_still_shows_in_the_output():
    """Only rounding is pulled back: a Mueller matrix that doubles the polarised part keeps DoP 2."""
    m = np.diag([1.0, 2.0, 2.0, 2.0])
    out = optics.mueller_apply(m, _full((10, 10), np.float32))
    s0 = out[..., 0]
    pol = np.linalg.norm(out[..., 1:], axis=-1)
    assert np.all(pol > 1.9 * s0)


def test_the_threaded_field_check_counts_as_one_pass():
    """R127 OPTICS-MISSED-7: the field check runs in blocks on threads; the count is that of one pass."""
    f = _full((700, 600), np.float64)
    f[::7, ::5, 1] *= 1.0 + 3e-9
    s0 = f[..., 0]
    pol = optics._stokes_pol_norm(f[..., 1], f[..., 2], f[..., 3])
    one_pass = int(((s0 < 0) | (pol > s0 * (1.0 + 1e-9) + 1e-12 * s0.max())).sum())
    assert one_pass > 0
    assert PG._stokes_field_problem(f, 1e-9) == one_pass


def test_a_zero_width_field_gives_an_empty_result():
    """R127 OPT-11: a (5, 0, 4) field raised ZeroDivisionError."""
    out = PG.mueller_chain_apply([("polarizer", 0.0)], np.zeros((5, 0, 4)), device="cpu")
    assert out.shape == (5, 0, 4)


@pytest.mark.parametrize("rel", [float("nan"), float("inf"), -1.0])
def test_rel_must_be_finite_and_not_negative(rel):
    """R127 OPT-11: rel=NaN or inf switched the physics check off (DoP 5 returned)."""
    torch = pytest.importorskip("torch")
    with pytest.raises(ValueError):
        PG.mueller_apply_batch(torch.eye(4, dtype=torch.float64), torch.tensor([[1., 5., 0, 0]], dtype=torch.float64),
                               rel=rel)


def test_two_float32_chain_calls_in_a_row_take_fully_polarised_light():
    """R127 OPT-2: the second call refused 1268 of 3000 vectors."""
    pytest.importorskip("torch")
    f = _full((40, 75), np.float64, spread=3.0)
    o = PG.mueller_chain_apply([("quarter_wave", 45.0)], f, device="cpu", dtype="float32")
    o = PG.mueller_chain_apply([("quarter_wave", 20.0)], o, device="cpu", dtype="float32")
    o = PG.mueller_chain_apply([("half_wave", 10.0)], o, device="cpu", dtype="float32")
    assert o.shape == (40, 75, 4)
    optics.mueller_apply(np.eye(4), o)                   # and numpy takes it too


def test_a_float32_field_through_a_default_chain_goes_on_to_the_next_call():
    """R127 OPT-8: after a default-dtype call on a float32 field the next call refused 1397 of 3000."""
    pytest.importorskip("torch")
    f = _full((40, 75), np.float32, spread=3.0)
    o = PG.mueller_chain_apply([("quarter_wave", 45.0)], f, device="cpu")
    PG.mueller_chain_apply([("quarter_wave", 20.0)], o, device="cpu")
    assert o.size == 12000
    for v in o.reshape(-1, 4)[:50]:
        assert optics.stokes_analyze(v)["dop"] <= 1.0 + 1e-9


def test_a_very_dim_float64_field_cast_to_float32_is_taken():
    """R127 OPT-11: at S0 = 1e-40 the float32 cast made 753 of 2000 fully polarised vectors 'unphysical'."""
    pytest.importorskip("torch")
    for scale in (1e-40, 1e-42, 1e-44):
        f = _full((40, 50), np.float64) * scale
        o = PG.mueller_chain_apply([("quarter_wave", 45.0)], f, device="cpu", dtype="float32")
        assert np.all(np.isfinite(o)) and math.isfinite(float(o.sum()))


@pytest.mark.parametrize("scale", [1.0, 1e-160, 1e160])
def test_measuring_only_the_nearly_polarised_pixels_gives_the_same_field(scale):
    """The cheap sum of squares only skips pixels that are clearly below DoP 1."""
    rng = np.random.default_rng(5)
    f = np.empty((4000, 4))
    d = rng.normal(size=(4000, 3))
    f[:, 0] = 1.0
    f[:, 1:] = d / np.linalg.norm(d, axis=1, keepdims=True) * np.resize([0.0, 0.5, 1 - 1e-9, 1.0, 1 + 4e-7, 1.1], 4000)[:, None]
    f *= scale
    got = optics._pull_dop_to_one(f.copy(), 1e-6)
    one_by_one = np.stack([optics._pull_dop_to_one(v.copy(), 1e-6) for v in f])
    assert np.array_equal(got, one_by_one)
    assert not np.array_equal(got, f)
    floor = np.linspace(0.0, 0.2, 4000) * scale                     # one floor for each pixel
    got = optics._pull_dop_to_one(f.copy(), 1e-6, floor)
    one_by_one = np.stack([optics._pull_dop_to_one(v.copy(), 1e-6, t) for v, t in zip(f, floor)])
    assert np.array_equal(got, one_by_one)
