import numpy as np
import pytest

import calib_lm
from test_calib_lm import D2, D_TRUE, K2, K_TRUE, OBJ, OBJ3, POSES, R_REL, T_REL


@pytest.mark.parametrize("skews,with_poses", [((-49.0, 17.0), True), ((0.0, -65.0), False)])
def test_fixed_stereo_keeps_signed_skew(skews, with_poses):
    left, right = [], []
    tables = []
    for K, d, skew, second in [(K_TRUE, D_TRUE, skews[0], False), (K2, D2, skews[1], True)]:
        K = K.copy()
        K[0, 1] = skew
        poses = []
        for P in POSES[:4]:
            Q = P.copy()
            if second:
                Q[:3, :3], Q[:3, 3] = R_REL @ P[:3, :3], R_REL @ P[:3, 3] + T_REL
            poses.append(Q)
            xyz = OBJ3 @ Q[:3, :3].T + Q[:3, 3]
            x, y = (xyz[:, :2] / xyz[:, 2, None]).T
            k1, k2, p1, p2, k3 = d
            r2 = x*x + y*y
            rad = 1 + k1*r2 + k2*r2**2 + k3*r2**3
            distorted = np.column_stack((x*rad + 2*p1*x*y + p2*(r2 + 2*x*x),
                                         y*rad + p1*(r2 + 2*y*y) + 2*p2*x*y))
            (right if second else left).append((distorted @ K[:2, :2].T + K[:2, 2])[:, ::-1])
        tables.append({"K": K, "dist": d, **({"poses": poses} if with_poses else {})})
    fit = calib_lm.stereo_calibration_lm(OBJ, left, right, fix_intrinsics=True,
                                        calib_left=tables[0], calib_right=tables[1])
    print("skew, translation error, RMS", [fit[key][0, 1] for key in ("K1", "K2")],
          np.linalg.norm(fit["T"] - T_REL), fit["reproj_rms"])
    for j, table in enumerate(tables, 1):
        np.testing.assert_array_equal(fit[f"K{j}"], table["K"])
        np.testing.assert_array_equal(fit[f"dist{j}"], table["dist"])
    np.testing.assert_allclose(fit["T"], T_REL, atol=1e-7, rtol=0)
    np.testing.assert_allclose(fit["R"], R_REL, atol=1e-9, rtol=0)
    assert fit["reproj_rms"] < 1e-9
