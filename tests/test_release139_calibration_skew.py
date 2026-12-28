import fullseye as fs
import numpy as np
import pytest


@pytest.mark.parametrize("skew", [-46.0, 82.5])
def test_calibration_table_and_matrix_agree_with_signed_ground_truth(tmp_path, skew):
    camera = {"fx": 430.0, "fy": 760.0, "cx": 19.0, "cy": 11.0, "skew": skew}
    path = tmp_path / "calibration.json"
    fs.save_json(camera, "table", path)
    loaded, kind = fs.load_json(path)
    assert kind == "table"
    pose = np.eye(4)
    pose[:3, 3] = [4.0, -8.0, 320.0]
    xyz = np.array([[-13.0, 23.0, 0.0], [31.0, -12.0, 0.0]])
    x, y, z = (xyz + pose[:3, 3]).T
    pixels = np.column_stack([760.0 * y / z + 11.0, (430.0 * x + skew * y) / z + 19.0])
    for intrinsics in (camera, loaded):
        np.testing.assert_allclose(fs.ledger.project_3d_point(xyz, intrinsics, pose), pixels, atol=1e-12, rtol=0)
        np.testing.assert_allclose(
            fs.ledger.image_points_to_world_plane(intrinsics, pose, pixels), xyz[:, :2], atol=1e-12, rtol=0
        )
    maps = fs.ledger.gen_image_to_world_plane_map(loaded, pose, (5, 7))
    yw = (2 - 11.0) * 320.0 / 760.0
    xw = ((6 - 19.0) * 320.0 - skew * yw) / 430.0
    np.testing.assert_allclose([maps["x_map"][2, 6], maps["y_map"][2, 6]], [xw - 4, yw + 8],
                               atol=1e-12, rtol=0)
    radial = fs.ledger.gen_radial_distortion_map(loaded, 0.001, (5, 7))
    factor = 1 + 0.001 * ((6 - 19) ** 2 + (2 - 11) ** 2)
    np.testing.assert_allclose([radial["row_map"][2, 6], radial["col_map"][2, 6]],
                               [11 + (2 - 11) * factor, 19 + (6 - 19) * factor], atol=1e-12, rtol=0)
