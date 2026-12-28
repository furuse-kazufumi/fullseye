import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import fullseye as fs
import ppf
from test_ppf import _ellipsoid


@pytest.mark.parametrize("seed,size,translation", [(14, 74, (6., -3., 2.)), (27, 83, (-2., 5., -7.))])
def test_saved_ppf_model_repeats_matches_and_hypotheses(tmp_path, seed, size, translation):
    points, normals = _ellipsoid(n=size, seed=seed)
    R = Rotation.from_rotvec([0.21, -0.3, 0.16]).as_matrix()
    scene = points @ R.T + translation
    scene_normals = normals @ R.T
    model = ppf.ppf_model(points, normals, angle_bins=26)
    direct = ppf.surface_match(model, scene, scene_normals)
    path = tmp_path / "ppf.json"
    fs.save_json(model, "table", path)
    loaded, sort = fs.load_json(path)
    assert sort == "table"
    for fit in (ppf.surface_match(loaded, scene, scene_normals),
                ppf.find_surface_pose(scene, loaded, scene_normals=scene_normals)):
        print("translation error and votes", np.linalg.norm(fit["t"] - translation), fit["votes"])
        np.testing.assert_allclose(fit["t"], translation, atol=1e-10, rtol=0)
        np.testing.assert_allclose(fit["R"], R, atol=1e-10, rtol=0)
        np.testing.assert_array_equal(fit["t"], direct["t"])
        np.testing.assert_array_equal(fit["R"], direct["R"])
        assert fit["votes"] == direct["votes"]
    original = ppf.ppf_pose_hypotheses(model, scene, scene_normals, top_n=3)
    restored = ppf.ppf_pose_hypotheses(loaded, scene, scene_normals, top_n=3)
    assert original and len(restored) == len(original)
    for want, got in zip(original, restored):
        np.testing.assert_array_equal(got.R, want.R)
        np.testing.assert_array_equal(got.t, want.t)
        assert got.votes == want.votes


@pytest.mark.parametrize("column,index,value", [
    ("keys", 1, -1), ("keys", 1, 1 << 63), ("keys", 0, True), ("offsets", 0, 1),
    ("model_indices", 0, -1), ("model_indices", 0, 0.5), ("alphas", 0, 4.0),
])
def test_restored_ppf_rejects_malformed_buckets(column, index, value):
    points, normals = _ellipsoid(n=8, seed=34)
    model = ppf.ppf_model(points, normals)
    loaded, _ = fs.from_json(fs.to_json(model, "table"))
    loaded["table"][column][index] = value
    with pytest.raises(ValueError, match="PPF table"):
        ppf.surface_match(loaded, points, normals)
    with pytest.raises(ValueError, match="PPF table"):
        ppf.ppf_pose_hypotheses(loaded, points, normals)
