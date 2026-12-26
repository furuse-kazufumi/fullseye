# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""camview, part C: 2-D -> 3-D. Truth: round trips, closed forms, brute force over all triangles."""
import numpy as np
import pytest

import camview as cv
import render3d

K = np.array([[600.0, 0, 319.5], [0, 590.0, 239.5], [0, 0, 1]])
SIZE = (640, 480)
EYE = np.array([3.0, -2.0, 1.5])
LENSES = {"none": None, "barrel": [-0.30, 0.09, 0.001, -0.002, 0], "pincushion": [0.2, 0.05, 0, 0.001, 0]}
FLOOR = {"plane": {"point": [0, 0, -0.5], "normal": [0, 0, 1]}}


def camera(dist=None, eye=EYE, target=(0, 0, 0)):
    return cv.camera_model(K, SIZE, render3d.look_at(eye, target), axes="opengl", direction="world_to_camera", dist=dist, unit="m")


@pytest.mark.parametrize("lens", LENSES)
def test_round_trip_over_the_whole_picture(lens):
    cam = camera(LENSES[lens])
    rng = np.random.default_rng(0)
    uv = np.concatenate([rng.uniform([-0.5, -0.5], [639.4, 479.4], (3000, 2)), [[0, 0], [639, 0], [0, 479], [639, 479]]])
    z = rng.uniform(0.2, 20, len(uv))
    p = cv.view_pixels_to_points(cam, uv, z)
    assert p["ok"].all()
    q = cv.view_points_to_pixels(cam, p["points"])
    assert np.abs(q["uv"] - uv).max() < 2e-6 and np.abs(q["depth"] - z).max() < 1e-11
    back = cv.view_pixels_to_points(cam, uv, np.linalg.norm(p["points"] - cam.center, axis=1), depth_kind="range")
    assert np.abs(back["points"] - p["points"]).max() < 1e-11


def test_depth_image_nearest_and_plane():
    cam = camera()
    v = cv.view_render(cam, [FLOOR])
    uv = np.random.default_rng(1).uniform([20, 260], [600, 470], (500, 2))
    a = cv.view_pixels_to_points(cam, uv, v)["points"][:, 2] + 0.5
    b = cv.view_pixels_to_points(cam, uv, v, sample="plane")["points"][:, 2] + 0.5
    assert np.abs(b).max() < 1e-9 < 1e-4 < np.abs(a).max()
    D = v["depth"].copy()
    D[300, 300], D[301, 300], D[302, 300] = 0, np.nan, -1
    p = cv.view_pixels_to_points(cam, [[300, 300], [300, 301], [300, 302], [300, 310], [700, 10], [np.nan, 3]], D)
    assert p["ok"].tolist() == [False, False, False, True, False, False]
    assert p["reason"][0] == "no depth at this pixel" and p["reason"][4] == "outside the picture"
    # an edge: no point is made up between the two surfaces
    E = np.full((480, 640), 2.0)
    E[:, 320:] = 5.0
    z = cv.view_pixels_to_points(cam, [[319.4, 100.5], [319.6, 100.5]], E, sample="plane")["depth"]
    assert z.tolist() == [2.0, 5.0]


def soup(n=400, seed=3):
    rng = np.random.default_rng(seed)
    c = rng.uniform(-1.5, 1.5, (n, 1, 3))
    return (c + rng.normal(0, 0.5, (n, 3, 3))).reshape(-1, 3), np.arange(3 * n).reshape(-1, 3)


@pytest.mark.parametrize("lens", LENSES)
@pytest.mark.parametrize("eye", [EYE, (0.1, 0.2, 0.1)], ids=["outside", "inside"])
def test_all_hits_against_brute_force(lens, eye):
    """400 loose triangles, also with the camera in the middle of them (triangles behind and across its plane)."""
    cam = camera(LENSES[lens], eye=eye, target=(1, 1, -1) if eye is not EYE else (0, 0, 0))
    V, F = soup()
    uv = np.random.default_rng(4).uniform([0, 0], [639, 479], (60, 2))
    h = cv.view_ray_hits(cam, uv, [{"mesh": (V, F), "id": 6}])
    d = cv.view_pixels_to_rays(cam, uv)["per_depth"]
    got = [list(zip(h["face_id"][h["ray"] == i], h["depth"][h["ray"] == i])) for i in range(60)]
    total = 0
    for i in range(60):
        A = np.stack([V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]], np.broadcast_to(-d[i], (len(F), 3))], 2)
        s = np.linalg.solve(A, (cam.center - V[F[:, 0]])[..., None])[..., 0]
        k = np.flatnonzero((s[:, 0] >= 0) & (s[:, 1] >= 0) & (s[:, 0] + s[:, 1] <= 1) & (s[:, 2] > 0))
        k = k[np.argsort(s[k, 2])]
        assert [f for f, _ in got[i]] == k.tolist()
        assert [z for _, z in got[i]] == pytest.approx(s[k, 2].tolist(), rel=1e-9)
        total += len(k)
    assert total > 200 and h["n_hits"].sum() == total
    assert np.abs(cv.view_points_to_pixels(cam, h["points"])["uv"] - uv[h["ray"]]).max() < 2e-6


def test_hits_go_through_everything_and_say_in_or_out():
    cam = cv.camera_model(K, SIZE)
    objs = [{"box": {"center": [0, 0, 5], "size": [2, 2, 1]}, "id": 30}, {"sphere": {"center": [0, 0, 3], "radius": 0.5}, "id": 10},
            {"plane": {"point": [0, 0, 8], "normal": [0, 0, -1]}, "id": 20},
            {"points": [[0, 0, 4.0], [3, 3, 4]], "id": 5, "radius_px": 2},
            {"cylinder": {"center": [0, 0, 7], "axis": [0, 0, 1], "radius": 1, "height": 0.5}, "id": 40}]
    h = cv.view_ray_hits(cam, [[319.5, 239.5], [0, 0], [700, 240]], objs)
    a = h["ray"] == 0
    assert h["object_id"][a].tolist() == [10, 10, 5, 30, 30, 40, 40, 20]
    assert h["depth"][a] == pytest.approx([2.5, 3.5, 4, 4.5, 5.5, 6.75, 7.25, 8], rel=1e-12)
    assert h["order"][a].tolist() == list(range(8))
    # clicking the same place again: the object behind
    assert h["object_id"][a & h["first_of_object"]].tolist() == [10, 5, 30, 40, 20]
    assert h["from_outside"][a].tolist() == [True, False, False, True, False, True, False, True]
    assert h["face_id"][a].tolist() == [0, 0, -1, 4, 5, 2, 1, 0] and h["point_id"][a][2] == 0
    assert h["n_hits"].tolist()[0] == 8 and h["in_image"].tolist() == [True, True, False]


def test_shared_edge_is_one_hit_and_a_miss_has_a_reason():
    V = np.array([[-1.0, -1, 3], [1, -1, 3], [1, 1, 3], [-1, 1, 3]])
    F = np.array([[0, 1, 2], [0, 2, 3]])
    cam = cv.camera_model([[100, 0, 100], [0, 100, 100], [0, 0, 1]], (201, 201))
    h = cv.view_ray_hits(cam, [[100, 100], [110, 100], [190, 100]], [{"mesh": (V, F)}])
    assert h["n_hits"].tolist() == [1, 1, 0] and h["n_faces"].tolist() == [2, 1]
    assert h["reason"] == ["", "", "the ray hits nothing"]
    # two objects in the same place are both told
    h = cv.view_ray_hits(cam, [[110, 100]], [{"mesh": (V, F), "id": 7}, {"mesh": (V, F), "id": 3}])
    assert h["object_id"].tolist() == [7, 3]
    e = cv.view_ray_hits(cam, np.zeros((0, 2)), [])
    assert len(e["ray"]) == 0 and e["reason"] == []
    with pytest.raises(ValueError, match="gs"):
        cv.view_ray_hits(cam, [[1, 1]], [{"gs": {}}])


@pytest.mark.parametrize("lens", LENSES)
def test_first_hit_is_what_the_picture_shows(lens):
    cam = camera(LENSES[lens])
    V, F = soup(150)
    objs = [{"mesh": (V, F), "id": 2}, {"sphere": {"center": [0.5, -0.5, 0.5], "radius": 0.4}, "id": 8}, {**FLOOR, "id": 4}]
    v = cv.view_render(cam, objs)
    uv = np.random.default_rng(5).integers(0, [640, 480], (400, 2))
    h = cv.view_ray_hits(cam, uv, objs)
    f = h["order"] == 0
    seen = v["object_id"][uv[:, 1], uv[:, 0]]
    assert np.array_equal(np.unique(h["ray"]), np.flatnonzero(seen)) and f.sum() > 300
    k = uv[h["ray"][f]]
    assert np.array_equal(h["object_id"][f], v["object_id"][k[:, 1], k[:, 0]])
    assert np.array_equal(h["face_id"][f], v["face_id"][k[:, 1], k[:, 0]])
    assert np.abs(h["points"][f] - v["xyz"][k[:, 1], k[:, 0]]).max() < 1e-8


def test_region_gives_the_points_and_the_place_of_a_plate():
    """A tilted plate 0.8 x 0.5, seen at an angle: centre, axes and size from the pixels alone."""
    G = render3d.look_at((0.3, -0.5, 1.0), (0, 0, 0))[:3, :3].T          # columns = axes of the plate
    V = np.array([[-.4, -.25, 0], [.4, -.25, 0], [.4, .25, 0], [-.4, .25, 0]]) @ G.T + [0.1, 0.2, 0.3]
    cam = camera(LENSES["barrel"])
    v = cv.view_render(cam, [{"mesh": (V, [[0, 1, 2], [0, 2, 3]]), "id": 7}, {**FLOOR, "id": 1}])
    r = cv.view_region_to_points(cam, v, box_xyxy=(0, 0, 639, 479), object_id=7)
    f = r["frame"]
    assert np.linalg.norm(f["center"] - [0.1, 0.2, 0.3]) < 3e-3 and f["axes_ok"]      # half a pixel here is 3 mm
    assert abs(f["axes"][0] @ G[:, 0]) > 0.99999 and f["axes"][2] @ G[:, 2] > 1 - 1e-9
    assert np.linalg.det(f["axes"]) == pytest.approx(1, abs=1e-12) and f["flatness"] < 1e-9
    assert f["extent"] == pytest.approx([0.8, 0.5], abs=0.015)
    assert set(r["objects"]) == {1, 7} and len(r["points"]) == r["objects"][7] and r["n_other"] == r["objects"][1]
    assert r["n_pixels"] == 640 * 480 == len(r["points"]) + r["n_other"] + r["n_missing"]
    # mask, contour as (column, row) and as (row, column) choose the same pixels
    c = np.array([[250.2, 180.3], [380.7, 190.1], [330.1, 300.4]])
    a = cv.view_region_to_points(cam, v, contour_xy=c)
    b = cv.view_region_to_points(cam, v, contour_rc=c[:, ::-1])
    m = np.zeros((480, 640), bool)
    m[a["uv"][:, 1].astype(int), a["uv"][:, 0].astype(int)] = True
    assert np.array_equal(a["points"], b["points"]) and len(a["points"]) > 5000
    assert np.array_equal(cv.view_region_to_points(cam, v, mask=m)["points"], a["points"])
    area = 0.5 * abs(np.cross(np.append(c[1] - c[0], 0), np.append(c[2] - c[0], 0))[2])
    assert m.sum() == pytest.approx(area, rel=0.02)


def test_region_says_why_there_is_nothing():
    cam = camera()
    v = cv.view_render(cam, [{"sphere": {"center": [0, 0, 0], "radius": 0.3}, "id": 3}])
    corner = {"box_xyxy": (0, 0, 20, 20)}
    assert cv.view_region_to_points(cam, v, **corner)["reason"] == "no pixel of the region has a depth"
    mid = {"box_xyxy": (315, 235, 325, 245)}
    assert "object 4 is not seen" in cv.view_region_to_points(cam, v, object_id=4, **mid)["reason"]
    assert cv.view_region_to_points(cam, v, box_xyxy=(-50, -50, -10, -10))["n_pixels"] == 0
    line = cv.view_region_to_points(cam, v, contour_xy=[[320, 240], [2, 2], [900, 5]], fill=False)
    assert np.isfinite(line["points"]).all(1).tolist() == [True, False, False] and line["n_missing"] == 2
    for bad in ({}, {**mid, "mask": np.ones((480, 640))}, {"mask": np.ones((640, 480))}, {"box_xyxy": (5, 5, 1, 9)}):
        with pytest.raises(ValueError):
            cv.view_region_to_points(cam, v, **bad)
    with pytest.raises(ValueError, match="object numbers"):
        cv.view_region_to_points(cam, v["depth"], object_id=3, **mid)
    # a square plate has no longer side: said, not guessed
    s = cv.view_render(cv.camera_model(K, SIZE), [{"mesh": ([[-1, -1, 4], [1, -1, 4], [1, 1, 4], [-1, 1, 4]], [[0, 1, 2], [0, 2, 3]])}])
    assert not cv.view_region_to_points(cv.camera_model(K, SIZE), s, box_xyxy=(0, 0, 639, 479))["frame"]["axes_ok"]


@pytest.mark.parametrize("lens", LENSES)
def test_box_to_floor(lens):
    """A thin upright board facing the camera: foot, width and height come back."""
    cam = camera(LENSES[lens], eye=(0, 0, 1.6), target=(6, 0, 0.6))
    foot = np.array([5.0, 0.0, 0.0])
    P = foot + [[0, 0, 0], [0, 0, 1.7], [0, 0.3, 0], [0, -0.3, 0]]
    uv = cv.view_points_to_pixels(cam, P)["uv"]
    r = cv.view_box_to_floor(cam, (uv[2, 0], uv[1, 1], uv[3, 0], uv[0, 1]))
    assert r["ok"].tolist() == [True] and np.linalg.norm(r["foot"][0] - foot) < 0.02
    assert r["height"][0] == pytest.approx(1.7, abs=0.02) and r["width"][0] == pytest.approx(0.6, abs=0.01)
    assert r["distance"][0] == pytest.approx(5, abs=0.02)
    x0, y0, x1, y1 = uv[2, 0], uv[1, 1], uv[3, 0], uv[0, 1]
    r = cv.view_box_to_floor(cam, [(x0, y0, x1, 479.5), (x0, 1, x1, 30), (-0.5, y0, x1, y1), (x0, -0.5, x1, y1)])
    assert r["ok"].tolist() == [False, False, False, True] and np.isnan(r["foot"][:3]).all()
    assert "lower edge" in r["reason"][0] and "horizon" in r["reason"][1] and "side" in r["reason"][2]
    assert np.isnan(r["height"][3]) and "height unknown" in r["reason"][3] and np.isfinite(r["foot"][3]).all()
    low = cv.view_box_to_floor(cam, (x0, y0, x1, y1), floor_point=(0, 0, 3))
    assert "not above" in low["reason"][0]


def test_example_click_to_grasp():
    import importlib.util
    import pathlib
    path = pathlib.Path(__file__).resolve().parents[1] / "examples" / "camera_click_to_grasp.py"
    spec = importlib.util.spec_from_file_location("camera_click_to_grasp", path)
    ex = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ex)
    r = ex.main()
    assert r["shift_mm"] < 2 and r["angle_deg"] < 1 and r["order"] == [10, 30, 1]


def test_one_surface_takes_the_top_of_a_box_and_its_true_size():
    """Top 0.16 x 0.07 seen at an angle with 1 mm depth noise: the size within one pixel, no side face."""
    cam = cv.camera_model([[560, 0, 319.5], [0, 560, 239.5], [0, 0, 1]], SIZE,
                          render3d.look_at((0.30, -0.34, 0.30), (0, 0.05, 0.03)), axes="opengl", direction="world_to_camera")
    v = cv.view_render(cam, [{"box": {"center": [0.05, 0.02, 0.03], "size": [0.07, 0.16, 0.06]}, "id": 4}])
    at = cv.view_points_to_pixels(cam, [0.05, 0.02, 0.06])["uv"][0]
    top = v["face_id"] == 5
    for seed in range(3):
        d = v["depth"] + np.random.default_rng(seed).normal(0, 0.001, cam.shape)
        r = cv.view_region_to_points(cam, d, mask=v["object_id"] == 4, one_surface=True, at_xy=at)
        f = r["frame"]
        assert (np.abs(f["extent"] - [0.16, 0.07]) <= f["extent_tol"]).all() and f["extent_tol"].max() < 0.003
        got = np.zeros(cam.shape, bool)
        got[r["uv"][:, 1].astype(int), r["uv"][:, 0].astype(int)] = True
        assert (got != top).sum() < 0.02 * top.sum() and f["axes"][2][2] > 0.9999
        assert r["n_off_surface"] + len(r["points"]) == (v["object_id"] == 4).sum() and r["n_missing"] == 0
    with pytest.raises(ValueError, match="not on a pixel"):
        cv.view_region_to_points(cam, v, mask=top, one_surface=True, at_xy=(3, 3))
    with pytest.raises(ValueError, match="one_surface"):
        cv.view_region_to_points(cam, v, mask=top, at_xy=at)
