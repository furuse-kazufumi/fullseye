"""Review 080 COOC-ENERGY: the op's energy is the angular second moment (sum of P squared), not its square root."""
import numpy as np
import pytest

import backends_auto as B
from numpy_twins import graycomatrix


def _row():
    rows = [r for r in B.SEED if r[0] == "cooc_feature_matrix"]
    assert len(rows) == 1
    return rows[0]


def _asm(img, d):
    q = (np.clip(img, 0, 1) * 15).astype(np.uint8)
    P = graycomatrix(q, distances=[d], angles=[0.0], levels=16, symmetric=True, normed=True)[:, :, 0, 0]
    return float((P ** 2).sum())


@pytest.mark.parametrize("seed", [0, 1, 2])
@pytest.mark.parametrize("a", [0.0, 0.5])
def test_energy_is_the_angular_second_moment(seed, a):
    rng = np.random.default_rng(seed)
    img = np.clip(0.5 + 0.2 * rng.standard_normal((48, 64)), 0, 1)
    got = float(B._sh_cooc(_row()[5])(img, a, 0.5))
    assert got == pytest.approx(_asm(img, 1 + int(a * 3)), rel=1e-12)


def test_a_flat_image_has_energy_one_and_noise_far_less():
    fn = B._sh_cooc(_row()[5])
    assert float(fn(np.full((32, 32), 0.4), 0.0, 0.5)) == pytest.approx(1.0)
    assert float(fn(np.random.default_rng(5).random((64, 64)), 0.0, 0.5)) < 0.02
