import numpy as np
import pytest

import calib_lm
from test_calib_lm import D_TRUE, K_TRUE, POSES, SHAPE


@pytest.mark.parametrize("pattern,pose_index,pedestal,contrast,dtype", [
    ((6, 4), 0, 46500, 28, ">u2"), ((8, 5), 1, 57500, 23, "<u2"),
])
def test_checkerboard_with_bright_pedestal(pattern, pose_index, pedestal, contrast, dtype):
    sim = calib_lm.sim_checkerboard(pattern, 20.0, K_TRUE, D_TRUE, POSES[pose_index],
                                    SHAPE, supersample=4)
    dark = np.rint(sim["image"] * contrast).astype(int)
    truth = sim["corners"]
    plain = calib_lm.find_checkerboard_corners(dark, pattern)
    bright = calib_lm.find_checkerboard_corners((dark + pedestal).astype(dtype), pattern)
    error = np.linalg.norm(bright - truth, axis=1).max()
    print("corners, maximum error", len(bright), error)
    assert error < 0.15
    np.testing.assert_allclose(bright, plain, atol=1e-9, rtol=0)
