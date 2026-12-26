"""Truth: the unit of a picture (ampere, metre, counts) does not decide whether it holds something."""
import numpy as np
import pytest

import filters_flow
import filters_freq
import fullseye as fs
import ops

pytest.importorskip("skimage")
SCALES = [1e-12, 1e-9, 1e-6, 1e-3, 1.0, 1e3, 1e6, 1e9, 1e12]
#: these bring the picture into 0..1 first, so units above 1 are cut off before (as in 1.3.4)
CLIPPED = {"scale_image_max", "xsk_meijering", "xsk3_corner_moravec", "xsk_struct_coherence"}
STRETCHED = sorted(CLIPPED | {"hx_shade_height_field", "hx_disparity_to_xyz", "hx_fit_surface1", "hx_fit_surface2",
                              "hx_nonmax_dir", "sk_frangi", "sk_meijering", "structure_tensor_coherence",
                              "structure_tensor_orientation"})
yy, xx = np.mgrid[:48, :60]
PICTURE = 0.15 + 0.6 * np.exp(-((yy - 20) ** 2 + (xx - 31) ** 2) / 90) + 0.2 * (xx > 42) + 0.04 * np.sin(yy / 2.0)


def run(name, x):
    if not any(o.name == name for o in ops.REGISTRY):
        pytest.skip(name + " needs a library that is not here")
    return np.asarray(fs.apply(x, name, 0.5, 0.5, on_error="raise"), float)


@pytest.mark.parametrize("scale", SCALES)
@pytest.mark.parametrize("name", STRETCHED)
def test_content_is_kept_in_any_unit(name, scale):
    if name in CLIPPED and scale > 1:
        pytest.skip("cut to 0..1 before")
    assert np.ptp(run(name, PICTURE * scale)) > 0.5


@pytest.mark.parametrize("scale", SCALES)
@pytest.mark.parametrize("name", STRETCHED + ["hx_detect_edge_segments"])
def test_rounding_is_not_content_in_any_unit(name, scale):
    dust = 2e-16 * np.random.default_rng(0).integers(-2, 3, PICTURE.shape)
    assert np.ptp(run(name, (0.5 + dust) * scale)) <= 1e-9 * max(1.0, scale)


@pytest.mark.parametrize("scale", SCALES)
def test_shading_of_an_even_slope_is_even(scale):
    assert np.ptp(run("hx_shade_height_field", scale * (0.1 + 0.007 * xx + 0.003 * yy))) == 0


@pytest.mark.parametrize("scale", SCALES)
def test_large_holes_are_filled_in_any_unit(scale):
    y, x = np.mgrid[:64, :64] / 63.0
    u = scale * (0.5 + 0.4 * (x * x - y * y))
    hole = np.zeros(u.shape, bool)
    hole[10:54, 8:50] = True
    start = np.where(hole, 0, u)
    assert np.abs(filters_freq.harmonic_interpolation(start, hole) - u).max() < 2e-3 * scale
    assert np.isfinite(filters_flow.inpainting_aniso(start, hole)).all()
