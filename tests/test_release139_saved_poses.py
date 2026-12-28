import fullseye as fs
import numpy as np
import pytest
from scipy.spatial.transform import Rotation


def _frame(matrix, child, parent, time=None, with_covariance=True):
    cov = np.diag([0.02, 0.01, 0.03, 1e-8, 2e-8, 3e-8]) if with_covariance else None
    return fs.frame_pose(matrix, of=child, seen_from=parent, layout="matrix", unit="mm",
                         covariance=cov, covariance_axes="seen_from" if with_covariance else None, time=time)


def _saved(value, path):
    fs.save_json(value, "table", path)
    loaded, kind = fs.load_json(path)
    assert kind == "table"
    return loaded


@pytest.mark.parametrize("shift,covariance", [([-9.0, 17.0, 231.0], True), ([33.0, -25.0, 710.0], False)])
def test_saved_poses_feed_the_tree_layout_conversion_and_hand_eye(tmp_path, shift, covariance):
    path = tmp_path / "poses.json"
    mount = np.eye(4)
    mount[:3, :3] = Rotation.from_rotvec([0.23, -0.38, 0.09]).as_matrix()
    mount[:3, 3] = shift
    fixed = np.eye(4)
    fixed[:3, 3] = [210, 90, 950]
    hands, boards = [], []
    for i, (r, t) in enumerate(zip(
        [[.1, .15, .2], [.12, -.2, .3], [-.34, .1, .2], [-.15, .16, -.13], [.21, .2, -.2]],
        [[40, 80, 10], [-31, 60, 20], [0, 35, 60], [74, -30, 40], [51, 21, 90]],
    )):
        hand = np.eye(4)
        hand[:3, :3], hand[:3, 3] = Rotation.from_rotvec(r).as_matrix(), t
        hands.append(_frame(hand, "hand", "base", i, covariance))
        boards.append(_frame(np.linalg.solve(hand @ mount, fixed), "board", "camera", i, covariance))
    loaded = _saved({"hands": hands, "boards": boards}, path)
    for (key, raw) in (("hands", hands), ("boards", boards)):
        np.testing.assert_array_equal(
            fs.frame_pose_as(loaded[key][0], layout="matrix", unit="mm"), raw[0]["matrix"]
        )
    labels = {"camera": "camera", "mounted_on": "hand", "unit": "mm"}
    actual = fs.frame_hand_eye(loaded["hands"], loaded["boards"], **labels)
    np.testing.assert_allclose(actual["matrix"], mount, atol=1e-9, rtol=0)
    cam_pose = _frame(mount, "camera", "hand", with_covariance=covariance)
    tree = fs.frame_tree([_saved(cam_pose, path), *loaded["hands"], *loaded["boards"]], root="base", unit="mm")
    reloaded_tree = _saved(tree, path)
    actual_board = fs.frame_lookup(reloaded_tree, of="board", seen_from="base", time=0)
    np.testing.assert_allclose(actual_board["matrix"], fixed, atol=1e-9, rtol=0)
    reference = fs.frame_lookup(tree, of="board", seen_from="base", time=0.5)
    answer = fs.frame_lookup(reloaded_tree, of="board", seen_from="base", time=0.5)
    np.testing.assert_array_equal(answer["matrix"], reference["matrix"])
    np.testing.assert_array_equal(answer["covariance"], reference["covariance"])


@pytest.mark.parametrize("key,value", [("matrix", [[1.0]]), ("covariance", [[float("inf")]])])
def test_bad_saved_pose_arrays_raise_value_error(key, value):
    pose = _frame(np.eye(4), "board", "camera")
    pose[key] = value
    with pytest.raises(ValueError, match=key):
        fs.frame_pose_as(pose, layout="matrix", unit="mm")
