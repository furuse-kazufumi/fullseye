"""Truth: every pixel is counted once, or the caller is told."""
import numpy as np
import pytest
import image_gray as gy

BYTE = np.random.default_rng(3).integers(0, 256, (24, 24)).astype(float)


@pytest.mark.parametrize("f", [lambda x: gy.histo_2dim(x, x), lambda x: gy.histo_2dim(x / 255, x),
                               gy.gray_histo])
def test_byte_values_are_refused(f):
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        f(BYTE)


def test_cooccurrence_of_byte_values_warns():
    with pytest.warns(RuntimeWarning, match=r"\[0, 1\]"):
        gy.gen_cooc_matrix(BYTE)


def test_unit_values():
    x = BYTE / 255
    assert gy.histo_2dim(x, x).sum() == 24 * 24
    q = np.round(x * 7).astype(int); want = np.zeros((8, 8))
    for a, b in zip(q[:, :-1].ravel(), q[:, 1:].ravel()):
        want[a, b] += 1 / (24 * 23)
    assert np.allclose(gy.gen_cooc_matrix(x), want)
    assert np.array_equal(gy.gen_cooc_matrix(x + 1e-12), gy.gen_cooc_matrix(np.clip(x + 1e-12, 0, 1)))
    region = np.zeros((24, 24), bool); region[:5] = True    # what lies outside the region does not count
    assert gy.histo_2dim(np.where(region, x, 99), x, region).sum() == 5 * 24
