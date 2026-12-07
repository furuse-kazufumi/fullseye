"""GA11 regression tests for CPU/GPU physical-input validation parity."""

from __future__ import annotations

import math

import numpy as np
import pytest

torch = pytest.importorskip("torch")

import polar_gpu
import sfpolar


def _normals(batch=1, dtype=np.float64):
    raw = np.array(
        [[[-0.2, -0.1, 0.97], [0.1, -0.2, 0.97]],
         [[-0.1, 0.2, 0.97], [0.2, 0.1, 0.97]]],
        dtype=dtype,
    )
    out = raw / np.linalg.norm(raw, axis=-1, keepdims=True)
    return np.broadcast_to(out, (batch,) + out.shape).copy()


@pytest.mark.parametrize("name, call, needle", [
    ("nonfinite normals", lambda n: polar_gpu.sfp_render_batch(np.full_like(n, np.nan), device="cpu"), "non-finite"),
    ("non-unit normals", lambda n: polar_gpu.sfp_render_batch(n * 2.0, device="cpu"), "non-unit"),
    ("index one", lambda n: polar_gpu.sfp_render_batch(n, refractive_index=1.0, device="cpu"), "must be > 1"),
    ("negative radiance", lambda n: polar_gpu.sfp_render_batch(n, specular_radiance=-1.0, device="cpu"), "must be >= 0"),
    ("too few angles", lambda n: polar_gpu.sfp_render_batch(n, angles_deg=(0.0, 90.0), device="cpu"), "3..64"),
])
def test_sfp_batch_rejects_inputs_rejected_by_cpu(name, call, needle):
    """Every physical rejection in the CPU reference remains fail-closed in the batch path."""
    n = _normals()
    with pytest.raises(ValueError, match=needle):
        call(n)


def test_photoelastic_batch_rejects_negative_intensity():
    with pytest.raises(ValueError, match="out of range"):
        polar_gpu.photoelastic_images_batch(np.zeros((1, 1)), intensity=-1.0, device="cpu")


def test_photoelastic_batch_rejects_nonfinite_delta():
    with pytest.raises(ValueError, match="NaN or infinity"):
        polar_gpu.photoelastic_images_batch(np.array([[np.nan]]), device="cpu")


def test_dolp_batch_rejects_bad_inputs():
    with pytest.raises(ValueError, match="non-finite"):
        polar_gpu.dolp_to_zenith_batch(np.array([[np.nan]]), device="cpu")
    with pytest.raises(ValueError, match="must be > 1"):
        polar_gpu.dolp_to_zenith_batch(np.array([[0.2]]), refractive_index=1.0, device="cpu")


def test_jones_and_mueller_batch_reject_nonfinite_angles():
    for fn in (polar_gpu.jones_element_batch, polar_gpu.mueller_element_batch):
        with pytest.raises(ValueError, match="angle_deg must be finite"):
            fn("polarizer", angle_deg=np.nan, device="cpu")
        with pytest.raises(ValueError, match="angle_deg must be finite"):
            fn("polarizer", angle_deg=np.inf, device="cpu")


def test_valid_boundaries_and_batch_shapes_match_cpu():
    n64 = _normals(dtype=np.float64)
    n32 = _normals(dtype=np.float32)
    for n, dtype in ((n64, "float64"), (n32, "float32")):
        for batch in (1, 2):
            nb = np.broadcast_to(n[:1], (batch,) + n.shape[1:]).copy()
            got = polar_gpu.sfp_render_batch(
                nb, refractive_index=torch.tensor(1.0001),
                specular_radiance=torch.tensor(0.0), diffuse_radiance=torch.tensor(1.0),
                angles_deg=(0.0, 45.0, 90.0, 135.0), device="cpu", dtype=dtype,
            ).numpy()
            ref = np.stack([sfpolar.sfp_render(x, 1.0001, 0.0, 1.0) for x in nb])
            np.testing.assert_allclose(got, ref, atol=3e-6 if dtype == "float32" else 1e-13)
        assert polar_gpu.sfp_render_batch(n[:1], angles_deg=np.linspace(0.0, 360.0, 64), device="cpu", dtype=dtype).shape[1] == 64

    delta = np.full((2, 2, 2), (2.0 * math.pi * 200.0) * (1.0 - 1e-12))
    got = polar_gpu.photoelastic_images_batch(delta, intensity=torch.tensor(0.0), device="cpu")
    assert got.shape == (2, 4, 2, 2)
    np.testing.assert_array_equal(got.numpy(), 0.0)

    for rho in (np.array([[0.0]]), np.array([[1.0]]), np.array([[0.4000]])):
        got = polar_gpu.dolp_to_zenith_batch(rho, refractive_index=torch.tensor(1.5), device="cpu")
        ref = sfpolar.dolp_to_zenith(rho, 1.5, out_of_range="clamp")
        np.testing.assert_allclose(got["zenith_deg"].numpy(), ref["zenith_deg"], atol=1e-10)
        np.testing.assert_array_equal(got["n_solutions"].numpy(), ref["n_solutions"])


def test_jones_and_mueller_angle_edges_remain_finite():
    for fn in (polar_gpu.jones_element_batch, polar_gpu.mueller_element_batch):
        for angle in (0.0, 360.0, -45.0):
            result = fn("retarder", angle_deg=angle, retardance_deg=90.0, device="cpu")
            assert bool(torch.isfinite(result).all())
