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
def test_region_measurements_keep_the_finite_frame(name, dependency):
    module = pytest.importorskip(dependency)
    part = np.ones((4, 12))
    if name == "sk_medial":
        expected = module.morphology.medial_axis(part.astype(bool), rng=0)
    elif name == "xsitk_signed_maurer_dist":
        image = module.GetImageFromArray(part.astype(np.uint8))
        distance = module.GetArrayFromImage(module.SignedMaurerDistanceMap(image, False, False, False))
        expected = np.clip(0.5 + 0.5 * np.tanh(distance / 5.5), 0, 1)
    elif name == "sk_find_boundaries":
        expected = module.segmentation.find_boundaries(part.astype(bool))
    else:
        expected = module.bwperim(part.astype(bool), n=4)
    np.testing.assert_array_equal(_apply(part, name), expected)


@pytest.mark.parametrize("name", ["sk_remove_holes", "fill_up_shape", "fill_up"])
@pytest.mark.parametrize("channels", [None, 1, 3])
def test_small_background_components_at_the_frame(name, channels):
    pytest.importorskip("skimage")
    region = np.ones((30, 30))
    region[12, 29] = 0
    region[15:17, 6] = 0
    region[:9, :10] = 0
    image = region if channels is None else np.repeat(region[..., None], channels, axis=2)
    expected = image.copy()
    if name != "fill_up":
        expected[12, 29] = 1
    # A replicated hole also reaches the channel faces. / 複製した穴はチャンネル軸の端にも達する。
    if name != "fill_up" or channels is None:
        expected[15:17, 6] = 1
    np.testing.assert_array_equal(_apply(image, name, a=0), expected)


@pytest.mark.parametrize("width", range(1, 13))
def test_local_thickness_counts_visible_strip_width(width):
    for part in (np.ones((width, 29)), np.ones((29, width)), np.ones((width, width))):
        for pad in (0, 5):
            for origin in ((0, 0), (0, pad), (pad, 0), (pad, pad)):
                y, x = origin
                h, w = part.shape
                image = np.zeros((h + 2 * pad, w + 2 * pad))
                image[y:y + h, x:x + w] = part
                pixels = _apply(image, "local_thickness", a=1) * 24
                np.testing.assert_array_equal(pixels, width * image)
    np.testing.assert_array_equal(_apply(np.ones((width, 29)), "local_thickness", a=0) * 2,
                                  np.full((width, 29), min(width, 2)))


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


def test_subpixel_edges_keep_a_box_blurred_step():
    from scipy.ndimage import uniform_filter1d

    _, x = np.indices((63, 81))
    gray = uniform_filter1d(0.18 + 0.64 * (x >= 43), size=4, axis=1)
    rgb = np.repeat(gray[..., None], 3, axis=-1)
    for name, image, count in (
        ("edges_sub_pix", gray, 126),
        ("edges_sub_pix_step", gray, 63),
        ("edges_color_sub_pix_dizenzo", rgb, 63),
    ):
        points = np.concatenate(_apply(image, name)["cs"])
        assert len(points) == count
        assert abs(points[:, 1] - 43).max() <= 1


def test_color_subpixel_edges_ignore_an_affine_plane_per_channel():
    y, x = np.indices((39, 75))
    ramp = 0.74 - 0.31 * x / 74 - 0.13 * y / 38
    rgb = np.stack((ramp, 0.12 + 0.60 * ramp, 0.30 + 0.40 * ramp), axis=-1)
    assert _apply(rgb, "edges_color_sub_pix_dizenzo")["cs"] == []


def test_mser_keeps_the_12_bit_quantization_convention():
    pytest.importorskip("cv2")
    pytest.importorskip("skimage")
    y, x = np.indices((63, 81))
    ellipse = ((y - 31) / 13)**2 + ((x - 42) / 16)**2 <= 1
    noise = np.random.default_rng(4173).normal(size=x.shape)
    gray = np.rint(2049 + 3 * ellipse + noise / noise.std()) / 4095
    result = _apply(gray, "segment_image_mser")
    from skimage.segmentation import find_boundaries

    # The byte conversion leaves the MSER frame region. / 8 bit への変換で MSER の枠領域が残る。
    interior = (y > 0) & (y < 62) & (x > 0) & (x < 80)
    assert np.count_nonzero(result) == 556
    np.testing.assert_array_equal(result, find_boundaries(interior))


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
    ("fill_up_shape", "a"),
])
def test_help_sweep_finds_previously_missed_controls(name, control):
    import ops
    from tools.impl2.knob_probe import _help_sweep

    pytest.importorskip("skimage")
    statuses, _, tested = _help_sweep(ops._BY_NAME[name], [control])
    assert tested > 0 and statuses[control] == "changed"


def test_fill_up_shape_probe_changes_at_the_reported_setting():
    import ops
    from tools.impl2.knob_probe import _help_inputs

    plate = _help_inputs(ops._BY_NAME["fill_up_shape"])[-1]
    assert _apply(plate, "fill_up_shape", 0).sum() == 866
    assert _apply(plate, "fill_up_shape", 0.14).sum() == 891
