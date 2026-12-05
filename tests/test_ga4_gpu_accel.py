"""GA4 regressions: tiny bilateral images and empty resident pipelines.

小画像の境界と空の常駐 pipeline を、CPU 正本と同じ契約で確認する。
"""

import numpy as np
import pytest

import accel
import accel_typed
import accel_vol
import depth_bilateral


HAS_TORCH = accel_typed._HAS_TORCH and accel_vol._HAS_TORCH


@pytest.mark.parametrize("shape", [(h, w) for h in (1, 2, 3) for w in (1, 2, 3)])
@pytest.mark.skipif(not accel_typed._HAS_TORCH, reason="torch is unavailable")
def test_typed_joint_bilateral_matches_cpu_for_tiny_shapes(shape):
    """Small axes must use NumPy reflect semantics without a padding error."""
    depth = (np.arange(np.prod(shape), dtype=np.float64).reshape(shape) + 10.0) / 10.0
    guide = depth + 0.07
    expected = depth_bilateral.joint_bilateral(
        depth, guide, 1.0, 0.3, chunk=None
    )
    actual = accel_typed.call(
        "joint_bilateral", depth, guide, 1.0, 0.3,
        chunk=None, device="cpu",
    )
    assert actual.shape == shape
    assert np.isfinite(actual).all()
    np.testing.assert_allclose(actual, expected, atol=2e-6, rtol=0.0)


@pytest.mark.skipif(not HAS_TORCH, reason="torch is unavailable")
def test_resident_pipeline_empty_and_one_stage_cases_match_2d_and_3d():
    """Empty batches are empty, empty steps are identity, and one stage runs."""
    image = np.arange(9, dtype=np.float64).reshape(3, 3) / 10.0
    volume = np.arange(27, dtype=np.float64).reshape(3, 3, 3) / 27.0
    step_2d = [("gauss_filter", 0.2, 0.4)]
    step_3d = [("vol_median_g", 0.5, 0.4)]

    assert accel.run_pipeline([], [], device="cpu") == []
    assert accel_vol.run_pipeline_vol([], [], device="cpu") == []
    assert np.array_equal(accel.run_pipeline([], [image], device="cpu")[0], image)
    assert np.array_equal(accel_vol.run_pipeline_vol([], [volume], device="cpu")[0], volume)
    assert np.array_equal(
        accel.run_pipeline(step_2d, [image], device="cpu")[0],
        accel.run_batch("gauss_filter", [image], 0.2, 0.4, "cpu")[0],
    )
    assert np.array_equal(
        accel_vol.run_pipeline_vol(step_3d, [volume], device="cpu")[0],
        accel_vol.run_batch_vol("vol_median_g", [volume], 0.5, 0.4, "cpu")[0],
    )
