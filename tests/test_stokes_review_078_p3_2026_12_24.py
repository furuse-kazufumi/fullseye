"""float32 Stokes vectors that arrive as a list of numpy floats or a torch tensor (review 078, R123_OPEX-4)."""
import numpy as np
import pytest

import optics


def _full(n=2000, seed=5):
    rng = np.random.default_rng(seed)
    d = rng.normal(size=(n, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    return np.column_stack([np.ones(n), d]).astype(np.float32)


def test_a_list_of_numpy_float32_is_judged_at_float32_precision():
    field = _full()
    assert len(field) > 0
    for v in field:
        assert optics.stokes_analyze(list(v))["dop"] == pytest.approx(1.0, abs=1e-6)
    v = _full(1)[0]
    optics.mueller_apply(np.eye(4), [v, v])


def test_the_allowance_width_is_pinned():
    """R123_OPEX-6: 8 epsilons of float32 beyond float64's on top of 1e-9; float64 and Python floats get 1e-9."""
    e32, e64 = float(np.finfo(np.float32).eps), float(np.finfo(np.float64).eps)
    assert optics._stokes_rel_tol(np.zeros(4, np.float32)) == pytest.approx(1e-9 + 8 * (e32 - e64))
    assert optics._stokes_rel_tol(np.zeros(4)) == 1e-9
    assert optics._stokes_rel_tol([0.0, 1.0]) == 1e-9
    assert optics._stokes_rel_tol([np.float32(1.0), 0.0]) == pytest.approx(1e-9 + 8 * (e32 - e64))


def test_a_float64_vector_above_dop_1_is_still_refused():
    with pytest.raises(ValueError, match="realisable"):
        optics.stokes_analyze(np.array([1.0, 1.0 + 5e-7, 0.0, 0.0]))


def test_a_torch_float32_tensor_is_judged_at_float32_precision():
    torch = pytest.importorskip("torch")
    field = _full(200)
    assert len(field) == 200
    for v in field:
        assert optics.stokes_analyze(torch.as_tensor(v))["dop"] == pytest.approx(1.0, abs=1e-6)
