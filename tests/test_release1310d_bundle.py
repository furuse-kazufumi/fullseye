import numpy as np
import pytest

import bundle3d as B
from test_bundle3d import _perturbed, _reviewer_scene


@pytest.mark.parametrize("seed,offset", [(6, (2e8, -3e8, 1e8)), (11, (-3e9, 2e9, -1e9))])
def test_bundle_adjust_keeps_camera_centres_at_a_distant_datum(seed, offset):
    cams, points, oc, op, uv, K = _reviewer_scene(seed=seed, n_cam=3, n_pt=19)
    cams0, points0 = _perturbed(cams, points, seed=seed)
    local = B.bundle_adjust(cams0, points0, oc, op, uv, K)
    global_cams = cams0.copy()
    for row in global_cams:
        row[3:] -= B.rvec_to_R(row[:3]) @ offset
    fit = B.bundle_adjust(global_cams, points0 + offset, oc, op, uv, K)
    centres = np.array([-B.rvec_to_R(row[:3]).T @ row[3:] for row in fit["cameras"]]) - offset
    expected = np.array([-B.rvec_to_R(row[:3]).T @ row[3:] for row in local["cameras"]])
    error = np.linalg.norm(centres - expected, axis=1).max()
    print("centre error, RMS", error, fit["rmse"])
    assert error < 1e-5
    assert fit["rmse"] < 2e-4
    assert fit["rmse"] == B.mean_reprojection_error(fit["cameras"], fit["points"], oc, op, uv, K)
    assert fit["scale_anchor"] == pytest.approx(local["scale_anchor"], abs=1e-6)
    np.testing.assert_array_equal(fit["cameras"][0], global_cams[0])
