"""遠い原点に戻した姿勢の精度 / Precision of poses exported at a distant datum."""

from fractions import Fraction

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import camera
from calib_lm import camera_calibration_lm, stereo_calibration_lm


def _apply_exact(points, r, t):
    """倍精度の係数を有理数で評価する / Evaluate the returned binary64 coefficients as rationals."""
    rows = [list(map(Fraction, map(float, row))) for row in r]
    shift = list(map(Fraction, map(float, t)))
    return np.array([[float(sum(a * b for a, b in zip(row, p)) + d) for row, d in zip(rows, shift)]
                     for p in (list(map(Fraction, map(float, point))) for point in points)])


def _pixels(xyz, k):
    return (xyz @ k[:2].T) / xyz[:, 2, None]


def _rms(residual):
    return np.sqrt(np.mean(np.sum(residual**2, axis=-1)))


@pytest.mark.parametrize("seed,datum,planar", [(432, 2.0**48, False), (1474, -2.0**50, True)])
def test_exported_pnp_rms_or_datum_refusal(seed, datum, planar):
    xyz = np.random.default_rng(seed).integers(-16, 17, (30, 3)) * 0.25
    if planar:
        xyz[:, 2] = 0
    k = camera.intrinsic_matrix(710, 815, 321, 252, skew=-17)
    r = Rotation.from_rotvec([0.19, -0.42, 0.28]).as_matrix()
    uv = _pixels(xyz @ r.T + [0.875, -1.3125, 29.5], k)
    for base in (datum / 2**15, datum):
        shifted = xyz + np.array([base, -base / 2, base / 4])
        if base == datum:
            with pytest.raises(ValueError, match="cannot be represented at this datum"):
                camera.solve_pnp(shifted, uv, k)
        else:
            found_r, found_t, rms = camera.solve_pnp(shifted, uv, k)
            predicted = _pixels(_apply_exact(shifted, found_r, found_t), k)
            assert rms == pytest.approx(_rms(predicted - uv), abs=2e-12, rel=0)
            assert rms < 0.001


@pytest.mark.parametrize("datum,turn", [(2.0**51, 0.017), (-2.0**52, -0.021)])
def test_lm_refuses_unrepresentable_boards_and_reports_exported_residuals(datum, turn):
    xy = np.array([(x, y) for y in range(-12, 13, 4) for x in range(-15, 16, 5)], float)
    xyz = np.c_[xy, np.zeros(len(xy))]
    k = camera.intrinsic_matrix(787.5, 866.25, 310.25, 241)
    right_r = Rotation.from_rotvec([turn, -0.03, 0.06]).as_matrix()
    right_t = np.array([-4.125, 0.25, 0.125])
    left, right = [], []
    for i, (rx, ry) in enumerate([(0.24, 0.17), (-0.42, 0.07), (0.15, -0.31),
                                   (-0.36, -0.26), (0.28, 0.42), (0.04, -0.15)]):
        r = Rotation.from_rotvec([rx, ry, 0.07 - 0.055 * i]).as_matrix()
        local = xyz @ r.T + [2.5 - i, i * 0.6875 - 2.25, 36.5 + i * 4]
        left.append(_pixels(local, k)[:, ::-1])
        right.append(_pixels(local @ right_r.T + right_t, k)[:, ::-1])
    intrinsics = {"K": k, "dist": np.zeros(5)}
    for base in (datum / 2**23, datum):
        shifted = xy + [base, base / 4]
        if base == datum:
            with pytest.raises(ValueError, match="cannot be represented at this datum"):
                camera_calibration_lm(shifted, left, "none", (480, 620))
            with pytest.raises(ValueError, match="cannot be represented at this datum"):
                stereo_calibration_lm(shifted, left, right, "none", fix_intrinsics=True,
                                      calib_left=intrinsics, calib_right=intrinsics)
            continue
        mono = camera_calibration_lm(shifted, left, "none", (480, 620))
        stereo = stereo_calibration_lm(shifted, left, right, "none", fix_intrinsics=True,
                                       calib_left=intrinsics, calib_right=intrinsics)
        world = np.c_[shifted, xyz[:, 2]]
        res = [_pixels(_apply_exact(world, p[:3, :3], p[:3, 3]), mono["K"])[:, ::-1] - obs
               for p, obs in zip(mono["poses"], left)]
        np.testing.assert_allclose(mono["residuals"], res, atol=2e-12, rtol=0)
        np.testing.assert_allclose(mono["per_view_rms"], [_rms(e) for e in res], atol=2e-12, rtol=0)
        assert mono["reproj_rms"] == pytest.approx(_rms(np.array(res)), abs=2e-12, rel=0)
        cam_left = [_apply_exact(world, p[:3, :3], p[:3, 3]) for p in stereo["poses_left"]]
        err_l = np.array([_pixels(p, stereo["K1"])[:, ::-1] - obs for p, obs in zip(cam_left, left)])
        err_r = np.array([_pixels(p @ stereo["R"].T + stereo["T"], stereo["K2"])[:, ::-1] - obs
                          for p, obs in zip(cam_left, right)])
        assert stereo["rms_left"] == pytest.approx(_rms(err_l), abs=2e-12, rel=0)
        assert stereo["rms_right"] == pytest.approx(_rms(err_r), abs=2e-12, rel=0)
        assert stereo["reproj_rms"] == pytest.approx(_rms(np.array([err_l, err_r])), abs=2e-12, rel=0)
