import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import fullseye as fs
import ppf
from test_ppf import _ellipsoid


@pytest.mark.parametrize("seed,size,translation", [(46, 63, (7, -4, 2)), (51, 79, (-8, 3, 5))])
def test_ppf_consumers_accept_list_geometry(seed, size, translation):
    points, normals = _ellipsoid(n=size, seed=seed)
    scene = points + translation
    model = ppf.ppf_model(points, normals)
    hybrid = {**model, "points": points.tolist(), "normals": model["normals"].tolist()}
    fit = ppf.surface_match(hybrid, scene, normals)
    np.testing.assert_allclose(fit["t"], translation, rtol=0, atol=1e-10)
    assert fit["votes"] == ppf.surface_match(model, scene, normals)["votes"]
    want = ppf.ppf_pose_hypotheses(model, scene, normals, top_n=1)[0]
    got = ppf.ppf_pose_hypotheses(hybrid, scene, normals, top_n=1)[0]
    assert got.votes == want.votes
    np.testing.assert_array_equal(got.t, want.t)


@pytest.mark.parametrize("seed,key", [(86, "(4, 2, 5, 8)"), (17, "(2, 11, 15, 3)")])
def test_ppf_legacy_archive_can_be_rebuilt_from_saved_geometry(seed, key):
    points, normals = _ellipsoid(n=54, seed=seed)
    model = ppf.ppf_model(points, normals)
    archive, _ = fs.from_json(fs.to_json({**model, "table": {key: [(0, 0.2)]}}, "table"))
    for consume in (ppf.surface_match, ppf.ppf_pose_hypotheses):
        with pytest.raises(ValueError, match=r"rebuild with ppf_model.*dist_step.*angle_bins"):
            consume(archive, points, normals)
    rebuilt = ppf.ppf_model(archive["points"], archive["normals"], archive["dist_step"], archive["angle_bins"])
    fit = ppf.surface_match(rebuilt, points, normals)
    assert fit["votes"] > 0
    np.testing.assert_allclose(fit["t"], 0.0, rtol=0, atol=1e-10)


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
    assert len(original) > 0
    assert len(restored) == len(original)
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
