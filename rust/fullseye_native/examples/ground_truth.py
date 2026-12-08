"""Worked example: run all six kernels and assert the reference contract.

実行例 / Run from the dedicated environment:

    python rust/fullseye_native/examples/ground_truth.py
"""

from pathlib import Path
import sys

import numpy as np
from scipy import ndimage

try:
    import fullseye_native as native
except ImportError:  # Allows running before maturin develop with a clear message.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    raise RuntimeError("build the crate first: maturin develop --release --manifest-path rust/fullseye_native/Cargo.toml") from None


def _warp_reference(image: np.ndarray, matrix: np.ndarray, order: int) -> np.ndarray:
    values = np.asarray(matrix, dtype=np.float64).reshape(-1)
    scipy_matrix = np.array([[values[4], values[3]], [values[1], values[0]]])
    offset = np.array([values[5], values[2]])
    return ndimage.affine_transform(image, scipy_matrix, offset=offset, order=order, mode="reflect")


def main() -> None:
    image = np.arange(25, dtype=np.uint8).reshape(5, 5)
    normalized = image.astype(np.float32) / 255.0

    expected_gaussian = ndimage.gaussian_filter(normalized.astype(np.float64), 1.0, mode="reflect")
    got_gaussian = native.gaussian_u8(image, 1.0)
    expected_u8 = np.rint(expected_gaussian * 255.0).astype(np.uint8)
    assert np.array_equal(got_gaussian, expected_u8)

    assert np.array_equal(native.median_u8(image, 3), ndimage.median_filter(image, 3, mode="reflect"))
    assert np.array_equal(native.erode_u8(image, 3), ndimage.minimum_filter(image, 3, mode="reflect"))
    assert np.array_equal(native.dilate_u8(image, 3), ndimage.maximum_filter(image, 3, mode="reflect"))

    identity = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], dtype=np.float64)
    assert np.array_equal(native.warp_affine_u8(image, identity), image)
    assert np.array_equal(native.warp_affine_u8_fast(image, identity), image)

    matrix = np.array([[0.98, 0.10, -0.7], [-0.08, 1.02, 0.45]], dtype=np.float64)
    np.testing.assert_allclose(
        native.warp_affine_f32(normalized, matrix),
        _warp_reference(normalized.astype(np.float64), matrix, order=3),
        rtol=1e-5,
        atol=2e-6,
    )
    np.testing.assert_allclose(
        native.warp_affine_f32_fast(normalized, matrix),
        _warp_reference(normalized.astype(np.float64), matrix, order=1),
        rtol=1e-5,
        atol=2e-6,
    )

    sobel = native.sobel_mag_f32(normalized)
    gx = ndimage.sobel(normalized.astype(np.float64), axis=1, mode="reflect")
    gy = ndimage.sobel(normalized.astype(np.float64), axis=0, mode="reflect")
    expected_sobel = np.hypot(gx, gy)
    expected_sobel /= expected_sobel.max()
    np.testing.assert_allclose(sobel, expected_sobel, rtol=1e-5, atol=2e-6)
    print("fullseye_native ground truth: PASS")


if __name__ == "__main__":
    main()
