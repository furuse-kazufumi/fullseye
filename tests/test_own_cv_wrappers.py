"""Direct reference checks for OpenCV compatibility ops / 互換演算を直接式で検証する。"""

import csv
from pathlib import Path

import numpy as np
import pytest

import fullseye as fs
from backend_safe import FullseyeFallbackWarning, MissingDependencyError
from fullseye.opsearch import search_ops
from lazy_optional import module_available


def _apply(image, op, a=0.5, b=0.5):
    return fs.apply(image, op, a, b, on_error="raise")


@pytest.mark.parametrize("name,value,expected", [
    ("cv_trunc", [[0., 0.75]], [[0., 0.5]]),
    ("cv_otsu", [[0.75]], [[1.]]),
    ("cv_adaptive_mean", [[0.25]], [[1.]]),
    ("cv_cc_count", [[1., 0., 0.], [0., 1., 0.], [0., 0., 0.], [1., 0., 0.]], 2.),
    ("xcv2_hitmiss", [[0., 1., 0.], [1., 0., 1.], [0., 1., 0.]],
     [[0., 0., 0.], [0., 1., 0.], [0., 0., 0.]]),
    ("xcv3_gray_hu1", [[1., 0.], [0., 1.]], 0.25),
    ("cv_median", [[0., 1., 0.]], [[0., 0., 0.]]),
    ("cv_box", [[0., 1.]], [[2/5, 3/5]]),
    ("cv_gaussian", [[0.25]], [[0.25]]),
    ("cv_laplacian", [[0., 1., 0.]], [[1., 1., 1.]]),
    ("cv_scharr", [[0., 1., 0., 0.]], [[0., 0., 1., 0.]]),
    ("cv_sharpen", [[0.25, 0.5, 0.25]], [[0., 0.75, 0.]]),
    ("xcv2_lap_var", [[0., 0.0625, 0.]], 5/18),
])
def test_reference_cases(name, value, expected):
    np.testing.assert_allclose(_apply(np.asarray(value), name), expected, rtol=0, atol=1e-14)


@pytest.mark.parametrize("a,b,expected", [(0., 0., [0, 1, 0]), (0., .1, [0, 1, 1]), (1., 0., [0, 1, 1])])
def test_adaptive_mean_rounds_the_replicated_window(a, b, expected):
    image = np.array([[100., 103., 104.]]) / 255
    np.testing.assert_array_equal(_apply(image, "cv_adaptive_mean", a, b), [expected])


@pytest.mark.parametrize("policy", ["raise", "fallback"])
def test_own_otsu_refuses_an_ambiguous_mask(policy):
    if module_available("cv2"):
        pytest.skip("requires OpenCV to be blocked")
    # Both splits give the same variance. / どちらの分割もクラス間分散は同じ。
    levels = np.array([[0., 1., 2.]]) / 255
    with pytest.raises(MissingDependencyError, match="opencv-python.*tied optimum"):
        fs.apply(levels, "cv_otsu", on_error=policy)


@pytest.mark.parametrize("name,bright,expected", [
    ("cv_blackhat", False, [[0, 0, 0, 0], [0, 0, 0, 1]]),
    ("cv_tophat", True, [[0, 0, 0, 0], [0, 0, 0, 1]]),
    ("cv_open", True, [[0, 0, 0, 0], [0, 0, 0, 0]]),
    ("cv_close", False, [[1, 1, 1, 1], [1, 1, 1, 1]]),
    ("cv_gradient", True, [[0, 1, 1, 1], [0, 1, 1, 1]]),
    ("cv_erode", False, [[1, 0, 0, 0], [1, 0, 0, 0]]),
    ("cv_dilate", True, [[0, 1, 1, 1], [0, 1, 1, 1]]),
])
def test_ellipse_uses_rounded_chords_and_in_bounds_extrema(name, bright, expected):
    # The 5x5 ellipse includes (dy, dx) = (1, 2). / 5x5 の楕円は (1, 2) を含む。
    image = np.zeros((2, 4))
    image[1, 3] = 1
    np.testing.assert_array_equal(_apply(image if bright else 1 - image, name), expected)
    source = image if bright else 1 - image
    np.testing.assert_array_equal(_apply(source[..., None], name), expected)
    result = _apply(np.stack([source, source * .5, source * .25], axis=-1), name)
    np.testing.assert_array_equal(result, np.asarray(expected)[..., None] * [1, .5, .25])


def test_chamfer_uses_axial_and_diagonal_weights_with_no_outside_seeds():
    region = np.ones((2, 3))
    region[0, 0] = 0.5
    axial, diagonal = 0.955, 1.3693
    expected = np.array([[0, axial, 2 * axial], [axial, diagonal, axial + diagonal]]) / (axial + diagonal)
    np.testing.assert_allclose(_apply(region, "cv_dist"), expected, rtol=0, atol=1e-5)
    np.testing.assert_array_equal(_apply(np.ones((2, 3)), "cv_dist"), np.ones((2, 3)))
    np.testing.assert_array_equal(_apply(np.zeros((2, 3)), "cv_dist"), np.zeros((2, 3)))


def test_chamfer_chooses_nearest_seed_in_both_scan_directions():
    yy, xx = np.indices((5, 9))
    seeds = [(0, 7), (3, 1)]
    region = np.ones(yy.shape)
    distances = []
    for y, x in seeds:
        region[y, x] = 0
        dy, dx = np.abs(yy - y), np.abs(xx - x)
        distances.append(.955 * np.abs(dy - dx) + 1.3693 * np.minimum(dy, dx))
    expected = np.minimum.reduce(distances)
    expected /= expected.max()
    np.testing.assert_allclose(_apply(region, "cv_dist"), expected, rtol=0, atol=1e-6)
    np.testing.assert_allclose(_apply(region.T, "cv_dist"), expected.T, rtol=0, atol=1e-6)


def test_harris_preserves_negative_edges_and_mirrors_at_border():
    edge = np.array([[0., 0., 1., 1.]])
    np.testing.assert_allclose(_apply(edge, "cv_corner_harris"), [[0., 0., 0., 0.]], atol=2e-7)
    np.testing.assert_array_equal(_apply(np.full((4, 1), .5), "cv_corner_harris"), np.full((4, 1), .5))
    corner = np.zeros((11, 11))
    corner[5:, 5:] = 1
    result = _apply(corner, "cv_corner_harris")
    assert result[5, 5] == 1 and result[-1, 5] < .5 and result[0, 0] == .5


@pytest.mark.parametrize("contrast,expected", [(25, 0), (26, 1), (-26, 1)])
def test_canny_keeps_earlier_step_pixel_and_excludes_threshold_equality(contrast, expected):
    low = 0 if contrast > 0 else -contrast
    image = (low + np.array([[0., 0., contrast, contrast, contrast]])) / 255
    np.testing.assert_array_equal(_apply(image, "cv_canny", 0., 0.), [[0, expected, 0, 0, 0]])
    np.testing.assert_array_equal(_apply(image.T, "cv_canny", 0., 0.), [[0], [expected], [0], [0], [0]])


def test_canny_uses_strongest_channel_before_thinning():
    step = np.broadcast_to(np.array([0, 0, 26, 26, 26]) / 255, (3, 5))
    expected = np.broadcast_to([0, 1, 0, 0, 0], step.shape)
    np.testing.assert_array_equal(_apply(step[..., None], "cv_canny", 0., 0.), expected)
    rgb = np.stack([step / 2, step, np.zeros_like(step)], axis=-1)
    np.testing.assert_array_equal(_apply(rgb, "cv_canny", 0., 0.), expected)


def test_harris_asks_for_a_grey_picture_with_and_without_opencv():
    square = np.zeros((13, 15))
    square[3:8, 5:10] = 1
    expected = _apply(square, "cv_corner_harris")
    assert expected.min() < .5 < expected.max()
    np.testing.assert_array_equal(_apply(square[..., None], "cv_corner_harris"), expected)
    for colour in (np.dstack([square] * 3), np.dstack([square] * 4)):
        with pytest.raises(Exception, match="this is a colour picture and 'cv_corner_harris' works on grey ones"):
            _apply(colour, "cv_corner_harris")
        with pytest.warns(FullseyeFallbackWarning, match="the answer is the input itself"):
            np.testing.assert_array_equal(fs.apply(colour, "cv_corner_harris"), colour)


@pytest.mark.parametrize("scale", [1e12, 1e40])
def test_harris_refuses_float32_overflow(scale):
    if module_available("cv2"):
        pytest.skip("the check belongs to the path without OpenCV")
    image = np.zeros((5, 5))
    image[2:, 2:] = scale
    with pytest.raises(ValueError, match="float32 response range"):
        _apply(image, "cv_corner_harris")


@pytest.mark.parametrize("name", ["xcv_inpaint", "xcv_watershed_markers"])
def test_grayscale_only_cv_ops_name_the_colour_and_not_a_missing_opencv(name):
    if not module_available("cv2"):
        pytest.skip("requires OpenCV")
    image = np.full((9, 11), .25)
    image[3:6, 4:7] = .75
    rgb = np.repeat(image[..., None], 3, axis=-1)
    with pytest.raises(Exception, match="this is a colour picture") as caught:
        _apply(rgb, name)
    assert not isinstance(caught.value, MissingDependencyError)


@pytest.mark.parametrize("steps,normalised", [(-1, False), (0, True), (1, True)])
def test_laplacian_normalisation_boundary(steps, normalised):
    base = 0.125
    image = np.array([[base, base + 5e-9 + steps * np.spacing(base)]])
    # On a reflected two-pixel row, each Laplacian has magnitude twice the step.
    # 反射境界の二画素行では、ラプラシアンの絶対値は画素差の二倍になる。
    magnitude = 2 * (image[0, 1] - base)
    expected = 1.0 if normalised else magnitude
    np.testing.assert_allclose(_apply(image, "cv_laplacian"), [[expected, expected]], rtol=0,
                               atol=1e-8 if normalised else 2e-16)


def test_missing_wrappers_explain_dependency_in_calls_and_search():
    if module_available("cv2"):
        pytest.skip("requires OpenCV to be blocked")
    path = Path(__file__).resolve().parents[1] / "docs" / "OWN2.csv"
    with path.open(encoding="utf-8") as stream:
        restored = {
            "cv_blackhat", "cv_canny", "cv_close", "cv_corner_harris", "cv_dilate", "cv_dist",
            "cv_erode", "cv_gradient", "cv_open", "cv_tophat",
        }
        remaining = [row["baseline_registry_loss"] for row in csv.DictReader(stream)
                     if row["comparison_result"] == "differs" and row["baseline_registry_loss"] not in restored]
    accepted = {
        "cv_adaptive_gauss": "adaptive_gauss_thresh",
        "cv_bilateral": "bilateral_filter",
        "cv_clahe": "clahe",
        "cv_good_features": "API fullseye.harris_corners(image) for Harris coordinates",
        "cv_hough_circles": "hough_circle_trans for an accumulator",
        "cv_nlmeans": "bilateral_filter",
        "xcv3_denoise_tvl1": "dc_structure_texture",
        "xcv3_pyr_laplacian": "unsharp",
        "xcv_detail_enhance": "xpil_detail",
        "xcv_edge_preserving": "bilateral_filter",
        "xcv_inpaint": "xsk_inpaint with scikit-image",
        "xcv_watershed_markers": "sg_watershed_gradient",
    }
    assert accepted.keys() <= set(remaining)
    for name in remaining:
        with pytest.raises(fs.MissingBackendError, match="needs OpenCV") as error:
            _apply(np.zeros((5, 5)), name)
        message = str(error.value)
        dependency = f'Operator {name!r} needs OpenCV. Install the "opencv" extra with pip install "fullseye[opencv]".'
        if name in accepted:
            prefix = f"{dependency} Consider the Fullseye alternative {accepted[name]}"
            if name == "cv_bilateral":
                assert message == prefix + "."
            else:
                assert message.startswith(prefix + " ")
        else:
            assert message == dependency
        with pytest.raises(fs.MissingBackendError) as chain_error:
            fs.run_pipeline(np.zeros((5, 5)), [name])
        assert str(chain_error.value).endswith(message)
        result = search_ops(name, k=1)
        assert result["ops"][0]["name"] == name
        assert result["ops"][0]["next_call"] == result["ops"][0]["unavailable"] == result["hint"]
        assert fs.op_find(name, limit=1)[0]["next_call"] == result["hint"] == message
