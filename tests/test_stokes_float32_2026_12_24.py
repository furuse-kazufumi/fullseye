"""float32 の Stokes ベクトルの物理の確かめ(独立レビュー: 完全偏光の約半分を断っていた)。"""
import numpy as np
import pytest

import optics


def _full(n, dtype, seed=0):
    rng = np.random.default_rng(seed)
    d = rng.normal(size=(n, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    s0 = rng.uniform(0.1, 10.0, n)
    return np.column_stack([s0, d * s0[:, None]]).astype(dtype)


def test_fully_polarised_float32_vectors_are_taken():
    vs = _full(5000, np.float32)
    for v in vs:
        optics.stokes_analyze(v)
        optics.mueller_apply(np.eye(4), v)
    optics.stokes_analyze(np.array([1, 0.6, 0.8, 0], np.float32))


def test_a_float32_field_is_taken():
    vs = _full(4000, np.float32, seed=1).reshape(40, 100, 4)
    out = optics.mueller_apply(np.eye(4), vs)
    assert out.shape == (40, 100, 4)


def test_float64_is_judged_as_before():
    with pytest.raises(ValueError, match="not physically realisable"):
        optics.stokes_analyze(np.array([1.0, 1.0 + 3e-9, 0.0, 0.0]))
    optics.stokes_analyze(np.array([1.0, 1.0 + 5e-10, 0.0, 0.0]))
    with pytest.raises(ValueError, match="not physically realisable"):
        optics.stokes_analyze([1.0, 1.0 + 3e-9, 0.0, 0.0])


def test_an_unphysical_float32_vector_is_still_refused():
    with pytest.raises(ValueError, match="not physically realisable"):
        optics.stokes_analyze(np.array([1.0, 1.001, 0.0, 0.0], np.float32))
    with pytest.raises(ValueError):
        optics.mueller_apply(np.eye(4), np.array([[[1.0, 1.001, 0.0, 0.0]]], np.float32))


def test_the_gpu_batch_takes_float32_too():
    torch = pytest.importorskip("torch")
    import polar_gpu
    vs = torch.as_tensor(_full(2000, np.float32))
    polar_gpu.stokes_analyze_batch(vs)
    polar_gpu.mueller_apply_batch(torch.eye(4, dtype=torch.float32).expand(2000, 4, 4), vs)
