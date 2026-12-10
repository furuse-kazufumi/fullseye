"""FIXBH7 の 80〜83 の回帰試験。Regression gates for FIXBH7 findings 80-83."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import ndimage

import backends
import filters_freq
import fullseye as fs
import morph_minkowski
import normalized_threshold as normalized


def test_80_ordinary_thresholds_and_standardization_keep_their_ground_truth():
    reference = np.array([[-1.0, -0.25, 0.5, 1.0]], dtype=np.float64)
    reference_threshold = normalized.ptile_threshold(reference, p=0.5, polarity="bright")
    assert reference_threshold == pytest.approx(0.125)
    np.testing.assert_array_equal(
        reference > reference_threshold, np.array([[False, False, True, True]])
    )
    for method in ("zscore", "robust", "percentile"):
        raw = normalized.image_standardize_raw(reference, method=method)
        assert np.isfinite(raw).all()
        assert raw[0, 0] < 0.0 < raw[0, -1]
        public = normalized.image_standardize(reference, method=method)
        assert np.isfinite(public).all() and np.all((0.0 <= public) & (public <= 1.0))


def test_80_finite_hdr_thresholds_and_standardization_are_scale_invariant():
    reference = np.array([[-1.0, -0.25, 0.5, 1.0]], dtype=np.float64)
    hdr = reference * 1.0e300
    reference_threshold = normalized.ptile_threshold(reference, p=0.5, polarity="bright")
    hdr_threshold = normalized.ptile_threshold(hdr, p=0.5, polarity="bright")
    assert np.isfinite(hdr_threshold)
    np.testing.assert_array_equal(hdr > hdr_threshold, reference > reference_threshold)

    for method in ("zscore", "robust", "percentile"):
        expected_raw = normalized.image_standardize_raw(reference, method=method)
        actual_raw = normalized.image_standardize_raw(hdr, method=method)
        np.testing.assert_allclose(actual_raw, expected_raw, rtol=1e-14, atol=1e-14)
        np.testing.assert_allclose(
            normalized.image_standardize(hdr, method=method),
            normalized.image_standardize(reference, method=method),
            rtol=1e-14,
            atol=1e-14,
        )

    sigma_reference = np.array([[-1.0, -0.1, 0.1, 1.0]])
    expected_mask = np.array([[True, False, False, True]])
    np.testing.assert_array_equal(
        normalized.sigma_threshold(
            sigma_reference, k=1.0, polarity="both", standardization="robust"
        ),
        expected_mask,
    )
    np.testing.assert_array_equal(
        normalized.sigma_threshold(
            sigma_reference * 1.0e300,
            k=1.0,
            polarity="both",
            standardization="robust",
        ),
        expected_mask,
    )


def test_80_phase_correlation_hdr_sibling_keeps_the_measured_shift():
    reference = np.zeros((8, 8), dtype=np.float64)
    reference[2:5, 1:4] = np.arange(1.0, 10.0).reshape(3, 3)
    moved = np.roll(reference, (1, -2), axis=(0, 1))

    ordinary = filters_freq.phase_correlation_shift(
        reference, moved, window=None, method="parabola"
    )
    hdr = filters_freq.phase_correlation_shift(
        reference * 1.0e300, moved * 1.0e300, window=None, method="parabola"
    )
    assert (ordinary["row_shift"], ordinary["col_shift"]) == (-1.0, 2.0)
    assert (hdr["row_shift"], hdr["col_shift"]) == (-1.0, 2.0)
    assert np.isfinite(hdr["peak"]) and np.isfinite(hdr["peak_ratio"])


def test_81_ordinary_u8_quantization_keeps_1_2_9_values():
    np.testing.assert_array_equal(
        backends._u8(np.array([[0.0, 0.5, 1.0]])),
        np.array([[0, 127, 255]], dtype=np.uint8),
    )


def test_81_u8_and_cv_otsu_preserve_finite_hdr_order():
    hdr = np.array(
        [[-1.0e308, 1.0e308], [-1.0e308, 1.0e308]], dtype=np.float64
    )
    expected_u8 = np.array([[0, 255], [0, 255]], dtype=np.uint8)
    np.testing.assert_array_equal(backends._u8(hdr), expected_u8)
    np.testing.assert_array_equal(
        fs.apply(hdr, "cv_otsu", on_error="raise"),
        np.array([[0.0, 1.0], [0.0, 1.0]]),
    )


def _cross_neighbours(shape, center):
    image = np.zeros(shape, dtype=np.float64)
    row, col = center
    for drow, dcol in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        rr, cc = row + drow, col + dcol
        if 0 <= rr < shape[0] and 0 <= cc < shape[1]:
            image[rr, cc] = 1.0
    return image


def test_82_ordinary_hitmiss_still_finds_an_interior_cross_hole():
    control = _cross_neighbours((5, 5), (2, 2))
    assert np.argwhere(fs.apply(control, "xcv2_hitmiss", on_error="raise") > 0.5).tolist() == [
        [2, 2]
    ]


def test_82_hitmiss_requires_every_neighbour_to_be_inside_the_image():
    border_points = (
        (0, 2),
        (4, 2),
        (2, 0),
        (2, 4),
        (0, 0),
        (0, 4),
        (4, 0),
        (4, 4),
    )
    for point in border_points:
        candidate = _cross_neighbours((5, 5), point)
        result = fs.apply(candidate, "xcv2_hitmiss", on_error="raise")
        assert result[point] == 0.0

    np.testing.assert_array_equal(
        fs.apply(np.array([[0.0, 1.0, 0.0, 1.0, 0.0]]), "xcv2_hitmiss", on_error="raise"),
        np.zeros((1, 5)),
    )
    np.testing.assert_array_equal(
        fs.apply(np.array([[0.0], [1.0], [0.0], [1.0], [0.0]]), "xcv2_hitmiss", on_error="raise"),
        np.zeros((5, 1)),
    )


_MINKOWSKI_CALLS = [
    ("minkowski_add1", lambda r, s: morph_minkowski.minkowski_add1(r, s), "dilate"),
    ("minkowski_add2", lambda r, s: morph_minkowski.minkowski_add2(r, s, 1), "dilate"),
    ("minkowski_sub1", lambda r, s: morph_minkowski.minkowski_sub1(r, s), "erode"),
    ("minkowski_sub2", lambda r, s: morph_minkowski.minkowski_sub2(r, s, 1), "erode"),
    ("erosion2", lambda r, s: morph_minkowski.erosion2(r, s), "erode"),
    ("dilation2", lambda r, s: morph_minkowski.dilation2(r, s), "dilate"),
]


@pytest.mark.parametrize(("name", "call", "expected"), _MINKOWSKI_CALLS)
def test_83_ordinary_minkowski_elements_keep_1_2_9_results(name, call, expected):
    region = np.zeros((7, 7), dtype=bool)
    region[2:5, 2:5] = True
    element = np.ones((3, 3), dtype=bool)
    ground_truth = (
        ndimage.binary_dilation(region, structure=element)
        if expected == "dilate"
        else ndimage.binary_erosion(region, structure=element)
    )
    np.testing.assert_array_equal(call(region, element), ground_truth)


@pytest.mark.parametrize(("name", "call", "expected"), _MINKOWSKI_CALLS)
def test_83_minkowski_rejects_all_false_elements(name, call, expected):
    del expected
    region = np.zeros((7, 7), dtype=bool)
    region[2:5, 2:5] = True
    empty_element = np.zeros((3, 3), dtype=bool)
    with pytest.raises(
        ValueError, match=rf"{name}: structuring element must contain at least one active pixel"
    ):
        call(region, empty_element)
