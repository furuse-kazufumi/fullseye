"""Direct reference checks for OpenCV compatibility ops / 互換演算を直接式で検証する。"""

import csv
from pathlib import Path

import numpy as np
import pytest

import fullseye as fs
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


def test_own_otsu_chooses_the_first_exact_tie():
    if module_available("cv2"):
        pytest.skip("requires OpenCV to be blocked")
    # Both splits give the same variance. / どちらの分割もクラス間分散は同じ。
    levels = np.array([[0., 1., 2.]]) / 255
    np.testing.assert_array_equal(_apply(levels, "cv_otsu"), [[0, 1, 1]])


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


def test_chamfer_uses_axial_and_diagonal_weights_with_no_outside_seeds():
    region = np.ones((2, 3))
    region[0, 0] = 0.5
    axial, diagonal = 0.955, 1.3693
    expected = np.array([[0, axial, 2 * axial], [axial, diagonal, axial + diagonal]]) / (axial + diagonal)
    np.testing.assert_allclose(_apply(region, "cv_dist"), expected, rtol=0, atol=1e-5)
    np.testing.assert_array_equal(_apply(np.ones((2, 3)), "cv_dist"), np.ones((2, 3)))
    np.testing.assert_array_equal(_apply(np.zeros((2, 3)), "cv_dist"), np.zeros((2, 3)))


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
        "cv_nlmeans": "bilateral_filter",
        "xcv3_denoise_tvl1": "dc_structure_texture",
        "xcv3_pyr_laplacian": "unsharp",
        "xcv_detail_enhance": "xpil_detail",
        "xcv_edge_preserving": "bilateral_filter",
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
