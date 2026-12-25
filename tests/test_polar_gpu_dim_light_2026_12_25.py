"""R084 OPEX-DIM in polar_gpu: float32 light that a polariser nearly put out goes into the next element (CPU torch)."""
import numpy as np
import pytest

pytest.importorskip("torch")

import optics
import polar_gpu as PG


@pytest.mark.parametrize("angle", [60.0, 80.0, 85.0, 89.0, 89.5, 89.9, 89.99, 90.0])
@pytest.mark.parametrize("second", [("polarizer", 30.0), ("quarter_wave", 30.0), ("retarder", 30.0, 40.0)])
@pytest.mark.parametrize("dtype,cast", [("float32", np.float64), ("float32", np.float32), ("float64", np.float32)])
def test_dim_light_goes_into_the_next_element(angle, second, dtype, cast):
    f = np.tile(np.array([1.0, 1.0, 0.0, 0.0], cast), (2, 3, 1))
    o = PG.mueller_chain_apply([("polarizer", angle)], f, device="cpu", dtype=dtype)
    want = np.cos(np.radians(angle)) ** 2
    np.testing.assert_allclose(o[..., 0], want, rtol=0, atol=2e-7)
    assert np.all(np.linalg.norm(o[..., 1:], axis=-1) <= o[..., 0] * (1.0 + 1e-9))
    o = PG.mueller_chain_apply([second], o, device="cpu", dtype=dtype)
    assert np.isfinite(o).all()


def test_an_unphysical_field_is_still_refused():
    for s in ([1.0, 1.01, 0.0, 0.0], [1e-4, 1.01e-4, 0.0, 0.0], [-1e-3, 0.0, 0.0, 0.0]):
        with pytest.raises(ValueError, match="unphysical"):
            PG.mueller_chain_apply([("polarizer", 0.0)], np.tile(np.array(s, np.float32), (2, 2, 1)),
                                   device="cpu", dtype="float32")


def test_float64_is_as_computed_by_optics():
    f = np.tile([1.0, 0.6, 0.0, 0.0], (2, 2, 1))
    o = PG.mueller_chain_apply([("polarizer", 89.0)], f, device="cpu", dtype="float64")
    want = optics.mueller_apply(optics.mueller_element("polarizer", 89.0), f[0, 0])
    np.testing.assert_allclose(o[0, 0], want, rtol=0, atol=1e-15)
