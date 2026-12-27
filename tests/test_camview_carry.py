# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""camview, parts D-F: carrying numbers, visible share, uncertainty. Truth: known scenes, closed forms, Monte Carlo."""
import numpy as np
import pytest
from scipy import ndimage

import camview as cv
import render3d

K = np.array([[300.0, 0, 159.5], [0, 300.0, 119.5], [0, 0, 1]])
SIZE = (320, 240)
EYES = [(3, -2, 1.5), (2.5, 2.5, 1.5), (-3, 0.5, 2.0)]
BARREL = [-0.25, 0.06, 0.001, 0, 0]


def camera(eye=EYES[0], target=(0, 0, 0), dist=None):
    return cv.camera_model(K, SIZE, render3d.look_at(eye, target), axes="opengl", direction="world_to_camera", dist=dist)


SCENE = [{"box": {"center": [0, 0, 0], "size": [1, 1, 1]}, "id": 40}, {"sphere": {"center": [1.1, -0.6, 0], "radius": 0.35}, "id": 7},
         {"plane": {"point": [0, 0, -0.5], "normal": [0, 0, 1]}, "id": 12}]


def views(dist=None, eyes=EYES):
    out = []
    for e in eyes:
        c = camera(e, dist=dist)
        v = cv.view_render(c, SCENE)
        out.append((c, v["object_id"], v["depth"]))
    return out


def cloud(n=3000):
    """points on the box and on the sphere, with the number of the thing they lie on"""
    rng = np.random.default_rng(0)
    a = rng.uniform(-0.5, 0.5, (n, 3))
    k = rng.integers(0, 3, n)
    a[np.arange(n), k] = 0.5 * rng.choice([-1, 1], n)
    b = rng.normal(size=(n, 3))
    b = np.array([1.1, -0.6, 0]) + 0.35 * b / np.linalg.norm(b, axis=1, keepdims=True)
    return np.concatenate([a, b]), np.repeat([40, 7], n)


def outward(P):
    """normals of cloud()"""
    n = len(P) // 2
    k = np.argmax(np.abs(P[:n]), 1)
    N = P - [1.1, -0.6, 0]
    N[:n] = 0
    N[np.arange(n), k] = np.sign(P[np.arange(n), k])
    return N


def truly_seen(cam, P):
    """from the exact ray to each point: nothing before it"""
    uv = cv.view_points_to_pixels(cam, P)
    h = cv.view_ray_hits(cam, uv["uv"], SCENE)
    first = np.full(len(P), np.inf)
    f = h["order"] == 0
    first[h["ray"][f]] = h["depth"][f]
    return uv["in_image"] & (first > uv["depth"] - 1e-6)


@pytest.mark.parametrize("dist", [None, BARREL], ids=["pinhole", "barrel"])
def test_visible_points_against_exact_rays(dist):
    cam = camera(dist=dist)
    P, _ = cloud()
    v, want = cv.view_render(cam, SCENE), truly_seen(cam, P)
    s = cv.view_visible_points(cam, P, v, normals=outward(P))
    wrong = s["visible"] != want
    assert wrong.mean() < 0.02 and 1000 < want.sum() < 5000
    side = v["object_id"] * 10 + v["face_id"]                               # wrong only within a pixel of an outline
    lo, hi = ndimage.minimum_filter(side, 3), ndimage.maximum_filter(side, 3)
    c, r = np.rint(s["uv"][wrong]).astype(int).T
    assert wrong.sum() > 0 and (lo != hi)[r, c].all()
    s = cv.view_visible_points(cam, P, v)                                   # just behind the outline of the sphere
    assert (s["visible"] != want).mean() < 0.05
    assert np.array_equal(s["visible"], np.array(s["state"]) == "visible")


def test_states_name_the_reason():
    cam = cv.camera_model(K, SIZE)
    D = np.full((240, 320), 2.0)
    D[:, :100] = np.nan
    P = [[0, 0, 2.0], [0, 0, 3.0], [0, 0, 1.0], [0, 0, -1.0], [9, 0, 2.0], [-0.8, 0, 2.0]]
    s = cv.view_visible_points(cam, P, D)
    assert s["state"] == ["visible", "hidden", "in front of the seen surface", "behind the camera", "outside the picture", "no depth there"]
    assert s["gap"][:3].tolist() == [0, 1, -1] and set(s["state"]) <= set(cv.VISIBLE_STATES)


@pytest.mark.parametrize("dist", [None, BARREL], ids=["pinhole", "barrel"])
def test_labels_come_to_the_points_unchanged_and_not_to_hidden_ones(dist):
    P, truth = cloud()
    vs = views(dist)
    r = cv.view_carry_to_points(vs, P, normals=outward(P))
    ok = r["ok"]
    assert ok.sum() > 3000 and (r["label"][ok] == truth[ok]).mean() > 0.985 and set(np.unique(r["label"])) <= {-1, 7, 12, 40}
    never = ~np.any([truly_seen(c, P) for c, _, _ in vs], axis=0)
    assert never.sum() > 300 and (r["label"][never] == -1).mean() > 0.97
    assert np.array_equal(r["n_views"], r["n_agree"] + r["n_disagree"])
    i = int(np.flatnonzero(r["n_views"] == 0)[0])
    assert "not seen in any of the 3 pictures" in r["reason"][i]


def test_votes_and_disagreement_are_counted():
    cam = cv.camera_model(K, SIZE)
    D = np.full((240, 320), 2.0)

    def img(n):
        return np.full((240, 320), n)

    P = [[0, 0, 2.0], [0, 0, 4.0]]
    r = cv.view_carry_to_points([(cam, img(5), D), (cam, img(900), D), (cam, img(5), D)], P)
    assert r["label"].tolist() == [5, -1] and r["n_agree"].tolist() == [2, 0] and r["n_disagree"].tolist() == [1, 0]
    assert r["n_hidden"].tolist() == [0, 3] and "hidden in 3" in r["reason"][1]
    t = cv.view_carry_to_points([(cam, img(5), D), (cam, img(900), D)], P)
    assert t["label"].tolist() == [-1, -1] and "tie" in t["reason"][0] and t["n_disagree"][0] == 2
    z = cv.view_carry_to_points([(cam, img(0), D)], P)                    # the picture says: nothing there
    assert z["label"].tolist() == [0, -1]
    c = cv.view_carry_to_points([(cam, np.full((240, 320, 3), g), D) for g in (0.2, 0.6)], P)
    assert c["color"][0] == pytest.approx([0.4] * 3) and c["spread"][0] == pytest.approx(0.2) and np.isnan(c["color"][1]).all()
    for bad in ([], [(cam, img(1))], [(cam, img(1) * 0.5, D)], [(cam, img(-1), D)], [(cam, img(1)[:5], D)],
                [(cam, img(1), D), (cam, np.zeros((240, 320, 3)), D)]):
        with pytest.raises(ValueError):
            cv.view_carry_to_points(bad, P)


def grid_box(m):
    """the box as a mesh with m x m x 2 triangles a side"""
    g = np.linspace(-0.5, 0.5, m + 1)
    V, F = [], []
    for ax in range(3):
        for s in (-0.5, 0.5):
            a, b = np.meshgrid(g, g, indexing="ij")
            p = np.insert(np.stack([a.ravel(), b.ravel()], 1), ax, s, axis=1)
            i = (np.arange(m)[:, None] * (m + 1) + np.arange(m)).ravel()
            F += [np.stack([i, i + 1, i + m + 2], 1) + len(V) * (m + 1) ** 2, np.stack([i, i + m + 2, i + m + 1], 1) + len(V) * (m + 1) ** 2]
            V.append(p)
    return np.concatenate(V), np.concatenate(F)


@pytest.mark.parametrize("m", [4, 60], ids=["large faces", "smaller than a pixel"])
def test_labels_come_to_the_faces(m):
    V, F = grid_box(m)
    vs = views()
    r = cv.view_carry_to_faces(vs, V, F)
    N = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    bottom = (np.abs(V[F][..., 2] + 0.5) < 1e-12).all(1)
    assert len(N) == 12 * m * m and (r["label"][bottom] == -1).all() and "not seen" in r["reason"][int(np.flatnonzero(bottom)[0])]
    assert (r["label"][~bottom] == 40).mean() > 0.93 and (r["label"][~bottom & r["ok"]] == 40).mean() > 0.99
    assert np.array_equal(r["n_views"], r["n_agree"] + r["n_disagree"])
    col = [(c, cv.view_render(c, SCENE)["color"], d) for c, _, d in vs]
    c = cv.view_carry_to_faces(col, V, F)
    assert np.allclose(c["color"][c["ok"]], 0.7) and np.isnan(c["color"][bottom]).all()


def test_labels_come_to_another_camera():
    vs = views(BARREL)
    cam = camera((3.2, 0.4, 1.4))
    v = cv.view_render(cam, SCENE)
    r = cv.view_carry_to_image(cam, v, vs)
    ok = r["why"] == 0
    assert np.array_equal(ok, r["label"] >= 0) and ok.mean() > 0.6 and (r["label"][ok] == v["object_id"][ok]).mean() > 0.99
    assert set(np.unique(r["why"])) <= {0, 1, 2, 3, 4, 5} and (r["why"][v["object_id"] == 0] == 1).all()
    one = cv.view_carry_to_image(cam, v, vs[2:])                         # from the other side: hidden, so not filled
    assert (one["why"] == 2).sum() > 500 and (one["label"][one["why"] == 2] == -1).all()


def test_visible_share():
    """A box half covered by a wall, one half out of the picture, one whole, one behind the camera."""
    cam = cv.camera_model(K, SIZE)

    def plate(x, z, w=1.0, h=1.0, y=0.0):
        V = np.array([[x - w / 2, y - h / 2, z], [x + w / 2, y - h / 2, z], [x + w / 2, y + h / 2, z], [x - w / 2, y + h / 2, z]])
        return V, np.array([[0, 1, 2], [0, 2, 3]])

    left = -(159.5 + 0.5) / 300 * 6                                       # the left edge of the picture at z = 6
    r = cv.view_visible_share(cam, [{"mesh": plate(0, 6), "id": 11, "name": "half hidden"}, {"mesh": plate(-0.25, 3, 0.5, 2), "id": 3},
                                    {"mesh": plate(left, 6), "id": 5}, {"mesh": plate(0, -4), "id": 8}, {"mesh": plate(0, 9, .4, .4), "id": 9},
                                    {"mesh": plate(40, 6), "id": 6}, {"mesh": plate(1, 5, 1e-4, 1e-4), "id": 2},
                                    {"plane": {"point": [0, 0, 20], "normal": [0, 0, 1]}, "id": 1}])
    d = {o["id"]: o for o in r["objects"]}
    assert [o["id"] for o in r["objects"]] == [11, 3, 5, 8, 9, 6, 2, 1]
    assert d[11]["state"] == "partly hidden" and d[11]["share"] == pytest.approx(0.5, abs=0.02) and d[11]["hidden_by"] == {3: d[11]["hidden"]}
    assert d[3]["state"] == "visible" and d[3]["share"] == 1 and d[3]["total"] == 50 * 200
    assert d[5]["state"] == "cut by the picture edge" and d[5]["share"] == pytest.approx(0.5, abs=0.02) and d[5]["hidden"] == 0
    assert d[8]["state"] == "behind the camera" and d[9]["state"] == "hidden" and d[9]["share"] == 0 and set(d[9]["hidden_by"]) == {3, 11}
    assert d[6]["state"] == "outside the picture" and d[2]["state"] == "too small" and np.isnan(d[2]["share"])
    assert np.isnan(d[1]["share"]) and d[1]["reason"] == "the object has no end" and d[1]["hidden"] > 0
    assert all(o["visible"] == (r["view"]["object_id"] == o["id"]).sum() for o in r["objects"]) and len(d) == 8


@pytest.mark.parametrize("dist", [None, BARREL], ids=["pinhole", "barrel"])
@pytest.mark.parametrize("kind", ["depth", "plane"])
def test_uncertainty_against_monte_carlo(dist, kind):
    """Shake everything 20000 times and compare the whole covariance matrix, not only its size."""
    cam = camera((0, -3, 2.0), dist=dist)
    uv = np.array([[60.0, 200.0], [250, 140]])
    e = dict(pixel_sd=0.7, focal_sd=1.5, center_sd=0.5, rotation_sd=0.002, position_sd=0.004)
    plane = ([0, 0, -0.5], [0, 0, 1])
    z = np.array([2.5, 3.5])
    kw = {"depth": z, "depth_sd": 0.01} if kind == "depth" else {"plane": plane}
    r = cv.view_point_uncertainty(cam, uv, **kw, **e)
    assert r["ok"].all()
    rng = np.random.default_rng(1)
    n = 20000
    for i in range(2):
        q = uv[i] + rng.normal(0, e["pixel_sd"], (n, 2)) - rng.normal(0, e["center_sd"], (n, 2))
        q = cam.K[:2, 2] + (q - cam.K[:2, 2]) / (1 + rng.normal(0, e["focal_sd"], (n, 1)) / 300)     # before the lens is undone
        c = cv._camera_rays(cam, q)
        w = rng.normal(0, e["rotation_sd"], (n, 3))
        d = (c + np.cross(w, c)) @ cam.R
        O = cam.center + rng.normal(0, e["position_sd"], (n, 3))
        t = z[i] + rng.normal(0, 0.01, n) if kind == "depth" else ((-0.5 - O[:, 2]) / d[:, 2])
        X = O + t[:, None] * d
        C = np.cov(X.T)
        assert np.linalg.norm(r["cov"][i] - C) < 0.05 * np.linalg.norm(C)
        assert np.linalg.norm(X.mean(0) - r["points"][i]) < 3e-3
    if kind == "plane":
        assert np.abs(r["sd_xyz"][:, 2]).max() < 1e-12                    # it stays on the floor


def test_uncertainty_points_the_right_way():
    cam = cv.camera_model(K, SIZE)
    r = cv.view_point_uncertainty(cam, [[159.5, 119.5]], 2.0, depth_sd=0.05, pixel_sd=0.3)
    assert r["sd"][0] == pytest.approx([0.05, 0.002, 0.002], rel=1e-9) and abs(r["axes"][0, 0, 2]) == pytest.approx(1)
    assert r["along_view"][0] == pytest.approx(0.05) and r["main_source"] == ["depth"]
    assert r["by_source"]["pixel"][0] == pytest.approx(0.002 * np.sqrt(2), rel=1e-9)
    # the farther the place on the floor, the more a tilt of the camera matters, and along the line of sight
    floor = camera((0, -3, 2.0), target=(0, 3, 0))
    f = cv.view_point_uncertainty(floor, [[159.5, 200], [159.5, 60], [159.5, 1]], plane=([0, 0, 0], [0, 0, 1]), rotation_sd=0.01)
    assert f["sd"][1, 0] > 3 * f["sd"][0, 0] and abs(f["axes"][1, 0, 1]) > 0.99 and f["main_source"][0] == "rotation"
    assert not f["ok"][2] and "does not meet" in f["reason"][2] and np.isnan(f["sd"][2]).all()
    assert f["reason"][0] == ""
    for bad in ({}, {"depth": 1.0, "plane": ([0, 0, 0], [0, 0, 1])}, {"depth": 1.0, "pixel_sd": -1},
                {"plane": ([0, 0, 0], [0, 0, 1]), "depth_sd": 0.1}):
        with pytest.raises(ValueError):
            cv.view_point_uncertainty(cam, [[1, 1]], **bad)
