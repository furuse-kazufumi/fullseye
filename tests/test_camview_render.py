# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""camview, part B: 3-D -> 2-D. Truth: cv2.projectPoints, closed forms, and the existing renderers."""
import numpy as np
import pytest

import camview as cv
import render3d

K = np.array([[300.0, 0, 79.5], [0, 290.0, 59.5], [0, 0, 1]])
SIZE = (160, 120)
EYE = np.array([3.0, -2.0, 1.5])
LENSES = {"none": None, "barrel": [-0.32, 0.11, 0.001, -0.002, -0.01], "pincushion": [0.25, 0.1, 0, 0.001, 0]}


def camera(dist=None, eye=EYE, target=(0, 0, 0), K=K):
    return cv.camera_model(K, SIZE, render3d.look_at(eye, target), axes="opengl", direction="world_to_camera", dist=dist)


def cube(s=1.0, c=(0, 0, 0)):
    V = np.array([[x, y, z] for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)]) * s + c
    F = np.array([[0, 1, 3], [0, 3, 2], [4, 7, 5], [4, 6, 7], [0, 5, 1], [0, 4, 5], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4],
                  [1, 5, 7], [1, 7, 3]])
    return V, F


@pytest.mark.parametrize("lens", LENSES)
def test_points_agree_with_opencv(lens):
    cv2 = pytest.importorskip("cv2")
    cam = camera(LENSES[lens])
    P = np.random.default_rng(1).uniform(-0.95, 0.95, (200, 3))
    r = cv.view_points_to_pixels(cam, P)
    d = np.zeros(5) if cam.dist is None else cam.dist
    want = cv2.projectPoints(P, cv2.Rodrigues(cam.R)[0], cam.t, cam.K, d)[0][:, 0]
    assert r["in_lens"].all() and np.abs(r["uv"] - want).max() < 1e-9
    inside = (want >= -0.5).all(1) & (want[:, 0] < 159.5) & (want[:, 1] < 119.5)
    assert np.array_equal(inside, r["in_image"]) and 0 < inside.sum() < 200


def test_behind_beside_and_folded_points_are_told_apart():
    cam = cv.camera_model(K, SIZE, dist=[-0.32, 0, 0, 0, 0])
    # in view, behind, on the camera plane, beside the picture, so far out that the lens formula folds back
    r = cv.view_points_to_pixels(cam, [[0, 0, 2], [0, 0, -2], [1, 0, 0], [1, 0, 2], [3.5, 0, 2]])
    assert r["in_front"].tolist() == [True, False, False, True, True]
    assert r["in_lens"].tolist() == [True, False, False, True, False]
    assert r["in_image"].tolist() == [True, False, False, False, False]
    assert np.isnan(r["uv"][[1, 2, 4]]).all() and np.isfinite(r["uv"][[0, 3]]).all()
    assert len(cv.view_points_to_pixels(cam, np.zeros((0, 3)))["uv"]) == 0


@pytest.mark.parametrize("lens", LENSES)
def test_all_images_share_one_pixel_grid(lens):
    """Every pixel: its xyz projects back to the pixel, and depth, normal, face and object belong to that point."""
    cam = camera(LENSES[lens])
    V, F = cube()
    v = cv.view_render(cam, [{"mesh": (V, F), "id": 5}, {"sphere": {"center": [0.2, -1.1, 0.4], "radius": 0.3}, "id": 2},
                             {"plane": {"point": [0, 0, -0.5], "normal": [0, 0, 1]}, "id": 9}])
    o = v["object_id"]
    hit = o > 0
    assert set(np.unique(o)) == {2, 5, 9}                        # nothing but ground behind: the numbers are as given
    r, c = np.nonzero(hit)
    q = cv.view_points_to_pixels(cam, v["xyz"][hit])
    assert np.abs(q["uv"] - np.stack([c, r], 1)).max() < 2e-6
    assert np.abs(q["depth"] - v["depth"][hit]).max() < 1e-12
    cu = o == 5
    X, N, f = v["xyz"][cu], v["normal"][cu], v["face_id"][cu]
    a = np.argmax(np.abs(N), 1)
    k = np.arange(len(X))
    assert np.abs(X[k, a] - 0.5 * N[k, a]).max() < 1e-9          # on the side of the cube the normal names
    assert np.array_equal(a, np.argmax(np.abs(np.cross(V[F[f, 1]] - V[F[f, 0]], V[F[f, 2]] - V[F[f, 0]])), 1))
    s = o == 2
    assert np.abs(v["xyz"][s] - [0.2, -1.1, 0.4] - 0.3 * v["normal"][s]).max() < 1e-9
    assert np.abs(v["xyz"][o == 9][:, 2] + 0.5).max() < 1e-9
    assert (np.einsum("ij,ij->i", v["normal"][hit], v["xyz"][hit] - EYE) <= 1e-12).all()
    assert [(d["id"], d["pixels"]) for d in v["objects"]] == [(i, int((o == i).sum())) for i in (5, 2, 9)]


def test_same_as_render_mesh():
    cam = camera()
    V, F = cube()
    m = render3d.render_mesh(V, F, cam.pose("opengl", "world_to_camera"), cam.K, *SIZE, attributes=True)
    v = cv.view_render(cam, {"mesh": (V, F)})
    assert np.array_equal(v["depth"], m["depth"]) and np.array_equal(v["face_id"], m["face"])
    hit = v["face_id"] >= 0
    assert np.abs(v["normal"][hit] - (m["normals"][hit] @ np.diag([1.0, -1, -1])) @ cam.R).max() < 1e-12
    # the ray solver used for distorted cameras, on the same picture
    rays = cv._camera_rays(cam, cv._image_uv(cam))
    p, f, z = cv._cast_faces(rays[:, :2], (V @ cam.R.T + cam.t)[F], True)
    assert np.array_equal(p, np.flatnonzero(hit)) and np.abs(z - m["depth"].ravel()[p]).max() < 1e-12


def test_floor_that_passes_under_the_camera_is_drawn():
    """render_mesh leaves out a triangle with a vertex behind the camera; the view must not lose the floor."""
    cam = camera(eye=(0, 0, 1.0), target=(3, 0, 0))
    V = np.array([[-50.0, -50, 0], [50, -50, 0], [50, 50, 0], [-50, 50, 0]])
    F = np.array([[0, 1, 2], [0, 2, 3]])
    v = cv.view_render(cam, [{"mesh": (V, F)}])
    w = cv.view_render(cam, [{"plane": {"point": [0, 0, 0], "normal": [0, 0, 1]}}])
    near = w["depth"] < 40
    assert near.sum() > 9000 and (v["object_id"][near] == 1).all()
    assert np.abs(v["depth"][near] / w["depth"][near] - 1).max() < 1e-9


def test_shapes_agree_with_their_meshes():
    cam = camera()
    V, F = cube()
    G = np.linalg.qr(np.random.default_rng(2).normal(size=(3, 3)))[0]
    G *= np.sign(np.linalg.det(G))
    a = cv.view_render(cam, [{"box": {"center": [0.1, 0, 0], "size": [1, 1, 1], "R": G}}])
    b = cv.view_render(cam, [{"mesh": (V @ G.T + [0.1, 0, 0], F)}])
    both = (a["object_id"] > 0) & (b["object_id"] > 0)
    assert ((a["object_id"] > 0) != (b["object_id"] > 0)).sum() == 0 and both.sum() > 1000
    assert np.abs(a["depth"][both] - b["depth"][both]).max() < 1e-9
    c = cv.view_render(cam, [{"cylinder": {"center": [0, 0, 0.2], "axis": [0, 0, 2], "radius": 0.4, "height": 0.6}}])
    X, f = c["xyz"][c["object_id"] == 1], c["face_id"][c["object_id"] == 1]
    assert set(np.unique(f)) == {0, 1}                            # side and top; the bottom faces away
    assert np.abs(np.hypot(X[f == 0, 0], X[f == 0, 1]) - 0.4).max() < 1e-9 and np.abs(X[f == 1, 2] - 0.5).max() < 1e-9


def test_pose_moves_the_object_and_colours_travel():
    cam = camera()
    V, F = cube()
    P = np.eye(4)
    P[:3, 3] = [0.1, 0.2, 0.3]
    col = np.linspace(0, 1, 36).reshape(12, 3)
    a = cv.view_render(cam, [{"mesh": (V, F), "pose": P, "color": col}])
    b = cv.view_render(cam, [{"mesh": (V + P[:3, 3], F), "color": col}])
    hit = a["object_id"] > 0
    assert np.array_equal(a["face_id"], b["face_id"]) and hit.sum() > 1000
    assert np.array_equal(a["color"][hit], col[a["face_id"][hit]])
    v = cv.view_render(cam, [{"mesh": (V, F), "vertex_color": V + 0.5}])
    hit = v["object_id"] > 0
    assert np.abs(v["color"][hit] - (v["xyz"][hit] + 0.5)).max() < 1e-9       # a colour that is the position
    s = cv.view_render(cam, [{"mesh": (V, F), "color": (1, 1, 1)}], light=[0, 0, 5], ambient=0.25)
    top = np.abs(s["normal"][..., 2]) > 0.5
    assert top.sum() > 50 and np.abs(s["color"][top] - 1).max() < 1e-12
    assert np.abs(s["color"][(s["object_id"] > 0) & ~top] - 0.25).max() < 1e-12


def test_points_keep_their_numbers_and_the_nearest_wins():
    cam = cv.camera_model(K, SIZE)
    P = np.array([[0.01, 0.01, 4.0], [0.005, 0.005, 2.0], [0.2, 0.1, 2.0], [0, 0, -2.0]])
    v = cv.view_render(cam, [{"points": P, "id": 4, "radius_px": 0, "color": [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 1]]}])
    assert sorted(v["point_id"][v["object_id"] == 4]) == [1, 2]
    r, c = np.argwhere(v["point_id"] == 1)[0]
    assert v["depth"][r, c] == 2.0 and v["color"][r, c].tolist() == [0, 1, 0] and np.isnan(v["normal"][r, c]).all()
    assert "without normals" in " ".join(v["lost"])
    w = cv.view_render(cam, [{"points": P, "radius_px": 3, "normals": np.tile([0, 0, 1.0], (4, 1))}])
    assert (w["object_id"] > 0).sum() > 40 and np.allclose(w["normal"][w["object_id"] > 0], [0, 0, -1])


def test_splats_agree_with_the_mesh_they_were_made_from():
    import gsplatnp
    V, F = cube()
    world = {"V": V, "F": F, "face_color": np.full((12, 3), 0.5), "face_label": np.full(12, 3),
             "objects": [{"name": "a", "faces": (0, 12), "f0": 0, "f1": 12, "v0": 0, "v1": 8}]}
    g = gsplatnp.gs_from_world(world, spacing=0.04)
    cam = camera()
    a, b = cv.view_render(cam, [{"gs": g, "id": 8}]), cv.view_render(cam, [{**world, "id": 8}])
    A, B = a["object_id"] == 8, b["object_id"] == 8
    assert (A & B).sum() / (A | B).sum() > 0.85
    assert np.median(np.abs(a["depth"][A & B] - b["depth"][A & B])) < 0.05
    with pytest.raises(ValueError, match="distortion"):
        cv.view_render(camera(LENSES["barrel"]), [{"gs": g}])


def test_empty_and_wrong_input():
    cam = camera()
    v = cv.view_render(cam, [])
    assert (v["object_id"] == 0).all() and np.isinf(v["depth"]).all() and np.isnan(v["xyz"]).all()
    V, F = cube()
    ok = {"mesh": (V, F)}
    for bad in ([{**ok, "id": 0}], [{**ok, "id": 1.5}], [{**ok, "id": 1}, {**ok, "id": 1}], [{**ok, "id": 1}, ok], [{}],
                [{**ok, "sphere": {}}], [{"sphere": {"center": [0, 0, 0], "radius": -1}}], [{"mesh": (V, F + 5)}], 5,
                [{"mesh": (V, F), "color": [2, 0, 0]}], [{"box": {"center": [0, 0, 0]}}], [{"mesh": (V * np.nan, F)}]):
        with pytest.raises(ValueError):
            cv.view_render(cam, bad)
    with pytest.raises(ValueError, match="camera_model"):
        cv.view_render(np.eye(4), [ok])
