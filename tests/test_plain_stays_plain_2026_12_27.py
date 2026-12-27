"""Truth: a plain picture stays plain when an offset is added and taken away again."""
import numpy as np
import pytest
import fullseye as fs

G = np.random.default_rng(0).random((40, 40))
OPS = ["scale_image_max", "sk_frangi", "sk_meijering", "xsk_meijering", "xsk3_corner_moravec", "hx_nonmax_dir",
       "hx_shade_height_field", "hx_disparity_to_xyz", "hx_detect_edge_segments",
       "structure_tensor_coherence", "structure_tensor_orientation"]


def run(x, op):
    return np.asarray(fs.apply(x, op, 0.5, 0.5, on_error="raise"))


@pytest.mark.parametrize("op", OPS)
def test_rounding_is_not_a_pattern(op):
    for level in (0.3, 0.62):
        assert np.ptp((level + G) - G) > 0                  # the picture does carry rounding errors
        assert np.ptp(run((level + G) - G, op)) < 1e-6


def test_real_low_contrast_is_still_stretched():
    r, c = np.mgrid[:40, :40]
    x = 0.4 + 1e-6 * (np.sin(c / 3.0) + 1) / 2              # 15 times below one step of a 16 bit camera
    assert np.ptp(run(x, "scale_image_max")) == pytest.approx(1.0)
    assert np.ptp(run(x, "hx_nonmax_dir")) == pytest.approx(1.0)
    assert run(x, "structure_tensor_coherence")[10:30, 10:30].min() > 0.99
    assert run(x, "sk_meijering").max() == pytest.approx(1.0)
