"""Measurement corrections for cropped regions and degenerate inputs / 領域の切り出しと縮退入力の測定を検査する。"""

import numpy as np
import pytest

import fullseye as fs


def _apply(image, name, a=0.5, b=0.5):
    return fs.apply(image, name, a, b, device="cpu", on_error="raise")


@pytest.mark.parametrize("shape", ["L", "triangle", "strip", "ring"])
def test_region_measurements_at_each_edge_and_corner(shape):
    y, x = np.indices((19, 23))
    pieces = {"L": (y < 13) | (x < 7), "triangle": x <= y + 4, "strip": y < 4,
              "ring": ((y - 9) / 9)**2 + ((x - 11) / 11)**2 <= 1}
    part = pieces[shape]
    if shape == "ring":
        part &= (y - 9)**2 + (x - 11)**2 > 16
    part = part[np.ix_(part.any(axis=1), part.any(axis=0))]
    h, w = part.shape
    middle = np.zeros((64, 72))
    middle[22:22 + h, 25:25 + w] = part
    reference = _apply(middle, "rectangularity")
    thickness = _apply(middle, "local_thickness", 1)[22:22 + h, 25:25 + w]
    if shape == "strip":
        np.testing.assert_equal(thickness * 24, np.full(part.shape, 4.0))
    for row in (0, 22, 64 - h):
        for col in (0, 25, 72 - w):
            image = np.zeros_like(middle)
            image[row:row + h, col:col + w] = part
            assert _apply(image, "rectangularity") == reference
            np.testing.assert_equal(_apply(image, "local_thickness", 1)[row:row + h, col:col + w], thickness)
    assert _apply(part.astype(float), "rectangularity") == reference
    np.testing.assert_equal(_apply(part.astype(float), "local_thickness", 1), thickness)


@pytest.mark.parametrize("name, dependency", [
    ("sk_medial", "skimage"), ("xsitk_signed_maurer_dist", "SimpleITK"),
    ("sk_find_boundaries", "skimage"), ("xmh_bwperim", "mahotas"),
])
def test_border_is_background_for_region_measurements(name, dependency):
    pytest.importorskip(dependency)
    part = np.ones((4, 12))
    padded = np.pad(part, 3)
    np.testing.assert_equal(_apply(part, name), _apply(padded, name)[3:-3, 3:-3])


@pytest.mark.parametrize("name", ["sk_remove_holes", "fill_up_shape"])
def test_a_small_open_notch_is_not_a_hole(name):
    pytest.importorskip("skimage")
    region = np.ones((12, 11))
    region[0:2, 3:5] = 0
    region[6:8, 6:8] = 0
    expected = region.copy()
    expected[6:8, 6:8] = 1
    np.testing.assert_equal(_apply(region, name), expected)


def test_local_thickness_in_volume_uses_a_background_exterior():
    from volops import vol_local_thickness

    slab = np.ones((4, 10, 12))
    interior = vol_local_thickness(np.pad(slab, 3))[3:-3, 3:-3, 3:-3]
    for z in (0, 3, 6):
        for y in (0, 3, 6):
            for x in (0, 3, 6):
                image = np.zeros((10, 16, 18))
                image[z:z+4, y:y+10, x:x+12] = slab
                np.testing.assert_equal(vol_local_thickness(image)[z:z+4, y:y+10, x:x+12], interior)
    np.testing.assert_equal(vol_local_thickness(slab), interior)


@pytest.mark.parametrize("shape", [(9, 9), (20, 24), (64, 80), (121, 121)])
@pytest.mark.parametrize("brightness", [0., 26 / 255, 77 / 255, 100 / 255, 179 / 255, 230 / 255, 1.])
def test_uniform_frames_have_no_subject(shape, brightness):
    pytest.importorskip("skimage")
    pytest.importorskip("cv2")
    image = np.full(shape, brightness)
    for name in ("sk_niblack", "sk_chan_vese", "segment_image_mser"):
        assert np.count_nonzero(_apply(image, name)) == 0, name
    assert _apply(image, "xsk3_estimate_sigma") == 0.0
    assert _apply(np.repeat(image[..., None], 3, axis=-1), "lines_color")["cs"] == []


@pytest.mark.parametrize("contrast", [0.1, 0.001, 1e-6, 1e-8])
def test_weak_foreground_is_located(contrast):
    pytest.importorskip("skimage")
    pytest.importorskip("cv2")
    y, x = np.indices((64, 80))
    disk = (y - 32)**2 + (x - 40)**2 <= 12**2
    image = 0.5 + contrast * disk
    niblack = _apply(image, "sk_niblack")
    assert np.mean(niblack[disk]) > np.mean(niblack[~disk])
    chan_vese = _apply(image, "sk_chan_vese")
    assert chan_vese[32, 40] == 1 and chan_vese[3, 3] == 0
    mser = _apply(image, "segment_image_mser")
    assert mser[32, 27:30].any()
    for offset in (0.0, 0.5):
        ridge = offset + contrast * (abs(x - 40) <= 1)
        points = np.concatenate(_apply(np.repeat(ridge[..., None], 3, axis=-1), "lines_color")["cs"])
        assert np.max(abs(points[:, 1] - 40)) <= 5
    noisy = 0.5 + contrast * np.random.default_rng(0).normal(size=image.shape)
    assert _apply(noisy, "xsk3_estimate_sigma") == pytest.approx(5 * contrast, rel=.15)


def test_weak_structure_at_one_noise_standard_deviation():
    pytest.importorskip("skimage")
    y, x = np.indices((64, 80))
    sigma = 1e-6
    noise = sigma * np.random.default_rng(17).normal(size=x.shape)
    disk = (y - 32)**2 + (x - 40)**2 <= 12**2
    gray = 0.5 + sigma * disk + noise
    for name, margin in [("sk_niblack", .05), ("sk_chan_vese", .4)]:
        found = _apply(gray, name)
        assert found[disk].mean() - found[~disk].mean() > margin
    stripe = 0.5 + sigma * (abs(x - 40) <= 1) + noise
    lines = _apply(np.repeat(stripe[..., None], 3, axis=-1), "lines_color")
    points = np.concatenate(lines["cs"])
    assert np.mean(abs(points[:, 1] - 40) <= 5) > 2 * (11 / stripe.shape[1])


@pytest.mark.parametrize("width", [9, 33, 64, 100, 320])
@pytest.mark.parametrize("brightness", [0., 0.2, 0.25])
def test_ramp_returns_no_edges_but_a_step_does(width, brightness):
    ops = ("m1_measure_pos", "m1_fuzzy_measure_pos", "edges_sub_pix", "edges_sub_pix_step")
    row = np.linspace(brightness, 1 - brightness, width)
    ramp = np.tile(row, (48, 1))
    for reverse in (False, True):
        for name in ops:
            a = 0.0 if name.startswith("m1_") else .5
            image = ramp[:, ::-1] if reverse else ramp
            assert _apply(image, name, a)["cs"] == [], name
    split = width // 2
    step = np.zeros_like(ramp)
    step[:, split:] = 0.75
    for name in ops:
        a = 0.0 if name.startswith("m1_") else .5
        points = np.concatenate(_apply(step, name, a)["cs"])
        np.testing.assert_allclose(points[:, 1], split - 0.5, atol=0.2, err_msg=name)


@pytest.mark.parametrize("shape", [(1, 64), (64, 1), (1, 1)])
def test_singleton_axes_have_zero_derivative(shape):
    image = np.linspace(0, 1, max(shape)).reshape(shape)
    for name in ("structure_tensor_orientation", "structure_tensor_coherence", "hx_shade_height_field"):
        result = _apply(image, name)
        assert result.shape == image.shape and np.isfinite(result).all()
        if shape == (1, 1):
            expected = 0.5 if name == "structure_tensor_orientation" else 0.0
            np.testing.assert_equal(result, np.full(shape, expected))
    if shape != (1, 1):
        np.testing.assert_allclose(_apply(image, "structure_tensor_coherence"), 1.0)


def test_zero_point_contours_do_not_match_a_query():
    contour = np.array([[3., 2], [3, 9], [7, 9], [7, 2], [3, 2]])
    empty = np.zeros((0, 2))
    for cs in ([], [empty], [empty, contour, empty]):
        result = _apply({"shape": (16, 21), "cs": cs}, "hx_select_xld_point", 5 / 16, 4 / 21)
        if len(cs) == 3:
            np.testing.assert_equal(result["cs"], [contour])
        else:
            assert result["cs"] == []


@pytest.mark.parametrize("name, control", [
    ("hysteresis_threshold", "b"), ("ptile_threshold", "b"), ("select_shape", "a"),
    ("sigma_threshold", "a"), ("sigma_threshold", "b"), ("sk_adapthist", "a"), ("sk_sauvola", "b"),
])
def test_help_sweep_finds_previously_missed_controls(name, control):
    import ops
    from tools.impl2.knob_probe import _help_sweep

    pytest.importorskip("skimage")
    statuses, _, tested = _help_sweep(ops._BY_NAME[name], [control])
    assert tested > 0 and statuses[control] == "changed"
