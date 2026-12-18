"""Ground-truth and fail-closed tests for the optional Rust extension."""

import numpy as np
import pytest
from scipy import ndimage

import fullseye_native as native


def _u8_reference_float(output):
    return np.rint(np.asarray(output, dtype=np.float64) * 255.0).clip(0, 255).astype(np.uint8)


def _bilateral_reference(x, diameter=5, sigma_color=0.25, sigma_space=3.01):
    x = np.asarray(x, dtype=np.float64)
    radius = diameter // 2
    out = np.zeros_like(x)
    weights = np.zeros_like(x)
    for dy in range(-radius, radius + 1):
        rows = np.clip(np.arange(x.shape[0]) + dy, 0, x.shape[0] - 1)
        for dx in range(-radius, radius + 1):
            cols = np.clip(np.arange(x.shape[1]) + dx, 0, x.shape[1] - 1)
            shifted = x[np.ix_(rows, cols)]
            spatial = np.exp(-(dx * dx + dy * dy) / (2.0 * sigma_space * sigma_space))
            weight = spatial * np.exp(-((shifted - x) ** 2) / (2.0 * sigma_color * sigma_color))
            out += weight * shifted
            weights += weight
    return out / weights


def _warp_reference(x, matrix, order):
    matrix = np.asarray(matrix, dtype=np.float64).reshape(-1)
    scipy_matrix = np.array([[matrix[4], matrix[3]], [matrix[1], matrix[0]]])
    offset = np.array([matrix[5], matrix[2]])
    return ndimage.affine_transform(x, scipy_matrix, offset=offset, order=order, mode="reflect")


def test_gaussian_and_float_contract_against_ground_truth():
    rng = np.random.default_rng(11)
    u8 = rng.integers(0, 256, (17, 19), dtype=np.uint8)
    f32 = (u8.astype(np.float32) / 255.0)
    for sigma in (1.0, 3.0):
        reference = ndimage.gaussian_filter(f32.astype(np.float64), sigma, mode="reflect")
        assert np.max(np.abs(native.gaussian_u8(u8, sigma).astype(np.int16) - _u8_reference_float(reference).astype(np.int16))) <= 1
        np.testing.assert_allclose(native.gaussian_f32(f32, sigma), reference.astype(np.float32), rtol=1e-5, atol=1e-6)


def test_median_and_morphology_are_exact_on_structured_input():
    image = np.arange(13 * 15, dtype=np.uint8).reshape(13, 15)
    for size in (3, 5):
        np.testing.assert_array_equal(native.median_u8(image, size), ndimage.median_filter(image, size, mode="reflect"))
    for size in (3, 7, 15):
        np.testing.assert_array_equal(native.erode_u8(image, size), ndimage.minimum_filter(image, size, mode="reflect"))
        np.testing.assert_array_equal(native.dilate_u8(image, size), ndimage.maximum_filter(image, size, mode="reflect"))


def test_bilateral_warp_and_sobel_match_signed_reference_values():
    rng = np.random.default_rng(12)
    image = rng.random((15, 17), dtype=np.float32)
    reference_bilateral = _bilateral_reference(image)
    np.testing.assert_allclose(native.bilateral_f32(image, 5, 0.25, 3.01), reference_bilateral, rtol=1e-5, atol=2e-6)

    matrix = np.array([[0.98, 0.10, -0.7], [-0.08, 1.02, 0.45]], dtype=np.float64)
    reference_warp_cubic = _warp_reference(image, matrix, order=3)
    np.testing.assert_allclose(
        native.warp_affine_f32(image, matrix), reference_warp_cubic, rtol=1e-5, atol=2e-6
    )
    reference_warp_fast = _warp_reference(image, matrix, order=1)
    np.testing.assert_allclose(
        native.warp_affine_f32_fast(image, matrix), reference_warp_fast, rtol=1e-5, atol=2e-6
    )

    gx = ndimage.sobel(image.astype(np.float64), axis=1, mode="reflect")
    gy = ndimage.sobel(image.astype(np.float64), axis=0, mode="reflect")
    reference_sobel = np.hypot(gx, gy)
    reference_sobel /= reference_sobel.max()
    np.testing.assert_allclose(native.sobel_mag_f32(image), reference_sobel, rtol=1e-5, atol=2e-6)


def test_readonly_and_strided_inputs_are_copied_safely():
    base = np.arange(20 * 24, dtype=np.uint8).reshape(20, 24)
    view = base[::2, 1::3]
    view.setflags(write=False)
    got = native.median_u8(view, 3)
    np.testing.assert_array_equal(got, ndimage.median_filter(view, 3, mode="reflect"))
    assert got.flags.c_contiguous


def test_small_binary_images_and_repeated_calls_are_deterministic():
    for image in (
        np.array([[0]], dtype=np.uint8),
        np.array([[0, 255, 0], [255, 0, 255], [0, 255, 0]], dtype=np.uint8),
    ):
        calls = [
            lambda: native.gaussian_u8(image, 1.0),
            lambda: native.median_u8(image, 3),
            lambda: native.bilateral_u8(image, 5, 0.25, 3.01),
            lambda: native.erode_u8(image, 15),
            lambda: native.dilate_u8(image, 15),
            lambda: native.warp_affine_u8(image, np.eye(2, 3, dtype=np.float64)),
            lambda: native.warp_affine_u8_fast(image, np.eye(2, 3, dtype=np.float64)),
            lambda: native.sobel_mag_u8(image),
        ]
        for call in calls:
            first = call()
            second = call()
            np.testing.assert_array_equal(first, second)


@pytest.mark.parametrize(
    "call",
    [
        lambda: native.gaussian_u8(np.ones((2, 2), dtype=np.uint8), 0),
        lambda: native.median_u8(np.ones((2, 2), dtype=np.uint8), 4),
        lambda: native.bilateral_u8(np.ones((2, 2), dtype=np.uint8), 4, 0.25, 3.0),
        lambda: native.bilateral_u8(np.ones((2, 2), dtype=np.uint8), 5, np.nan, 3.0),
        lambda: native.warp_affine_f32(np.ones((2, 2), dtype=np.float32), np.ones((3, 2), dtype=np.float64)),
        lambda: native.warp_affine_f32_fast(np.ones((2, 2), dtype=np.float32), np.ones((3, 2), dtype=np.float64)),
        lambda: native.warp_affine_f32(np.ones((2, 2), dtype=np.float32), np.full((2, 3), np.nan)),
        lambda: native.gaussian_f32(np.array([[np.nan]], dtype=np.float32), 1.0),
    ],
)
def test_invalid_inputs_fail_closed(call):
    with pytest.raises((TypeError, ValueError)):
        call()
