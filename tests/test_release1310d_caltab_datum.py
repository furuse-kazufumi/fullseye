from fractions import Fraction

import numpy as np
import pytest

import caltab
from test_caltab import K, _pose


@pytest.mark.parametrize("offset,angles", [
    ((2**55, -2**56), (0.15, -0.24, 0.21)), ((-2**56, 2**55), (-0.19, 0.24, -0.17)),
])
def test_dot_plate_gate_rechecks_the_exported_pose(offset, angles):
    plate = caltab.create_caltab(4, 6, 32)
    T = _pose(*angles, (3, -2, 760))
    image = caltab.sim_caltab(plate, K, T, 256)["image"]
    close = caltab.find_marks_and_pose(image, K, plate)
    shifted = {**plate, "points": plate["points"] + offset}
    fit = caltab.find_marks_and_pose(image, K, shifted, max_reproj_rms=None)
    np.testing.assert_array_equal(shifted["points"] - offset, plate["points"])
    pixels = []
    for y, x in shifted["points"][fit["ideal_index"]]:
        u, v, z = [
            Fraction(a) * Fraction(x) + Fraction(b) * Fraction(y) + Fraction(t)
            for a, b, _, t in fit["pose"][:3]
        ]
        pixels.append([float(Fraction(K["fy"]) * v / z + K["cy"]),
                       float(Fraction(K["fx"]) * u / z + K["cx"])])
    residuals = np.linalg.norm(np.asarray(pixels) - fit["marks"], axis=1)
    rms = np.sqrt(np.mean(residuals**2))
    np.testing.assert_allclose(fit["residuals"], residuals, rtol=0, atol=1e-11)
    assert fit["reproj_rms"] == pytest.approx(rms, abs=1e-11)
    # How far the rounding at this datum moves the pose depends on the platform (measured: 1.2 to 46 times the error at the
    # local datum). The limit below lies between both errors, so only a gate on the returned pose refuses it.
    assert rms > 1.05 * close["reproj_rms"]
    with pytest.raises(ValueError, match="returned pose reprojection RMS.*local plate datum"):
        caltab.find_marks_and_pose(image, K, shifted, max_reproj_rms=(rms + close["reproj_rms"]) / 2)


@pytest.mark.parametrize("offset", [(8e8, -2e9), (-1.5e9, 3e9)])
def test_dot_plate_recovers_pose_at_distant_datum(offset):
    plate = caltab.create_caltab(5, 8, 12)
    T = _pose(0.13, -0.28, 0.2, (3, -2, 520))
    image = caltab.sim_caltab(plate, K, T, 256)["image"]
    close = caltab.find_marks_and_pose(image, K, plate)
    shifted = {**plate, "points": plate["points"] + offset}
    fit = caltab.find_marks_and_pose(image, K, shifted, max_reproj_rms=None)
    origin = np.array([*offset[::-1], 0.0])
    local_t = fit["pose"][:3, 3] + fit["pose"][:3, :3] @ origin
    xy = shifted["points"][:, ::-1]
    pixels = np.column_stack((xy, np.ones(len(xy)))) @ fit["homography"].T
    pixels = (pixels[:, :2] / pixels[:, 2:3])[fit["ideal_index"], ::-1]
    print("RMS and local translation error", fit["reproj_rms"],
          np.linalg.norm(local_t - close["pose"][:3, 3]))
    assert fit["reproj_rms"] == pytest.approx(close["reproj_rms"], abs=1e-8)
    np.testing.assert_array_equal(fit["ideal_index"], close["ideal_index"])
    np.testing.assert_allclose(fit["pose"][:3, :3], close["pose"][:3, :3], atol=1e-8, rtol=0)
    np.testing.assert_allclose(local_t, close["pose"][:3, 3], atol=2e-6, rtol=0)
    np.testing.assert_allclose(pixels, fit["marks"], atol=0.3, rtol=0)
