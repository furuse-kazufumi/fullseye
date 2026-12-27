# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""camview, part A: the camera type and the conventions. Truth: a pinhole written out here, and cv2.projectPoints."""
import importlib
import itertools

import numpy as np
import pytest

import camview as cv

K = np.array([[520.0, 0, 150.0], [0, 500.0, 110.0], [0, 0, 1]])
W, H = 320, 240
EYE = np.array([1.5, -2.0, 1.2])


def truth_pose():
    """world -> camera, x right, y down, z forward: looks from EYE at the origin, tilted a little."""
    f = -EYE / np.linalg.norm(EYE)
    r = np.cross(f, [0.1, 0, 1.0])
    r /= np.linalg.norm(r)
    R = np.stack([r, np.cross(f, r), f])
    return R, -R @ EYE


R, T = truth_pose()
X = np.array([0.12, -0.05, 0.08])


def pinhole(P):
    c = P @ R.T + T
    return np.stack([K[0, 0] * c[:, 0] / c[:, 2] + K[0, 2], K[1, 1] * c[:, 1] / c[:, 2] + K[1, 2]], 1), c[:, 2]


UV = pinhole(X[None])[0][0]
COMBOS = list(itertools.product(cv.CAMERA_AXES, cv.POSE_DIRECTIONS))


def tri(p=X, s=0.02):
    """a small triangle around p that faces the camera"""
    a, b = R[0] * s, R[1] * s
    return np.array([p - a - b, p + 2 * a - b, p - a + 2 * b]), np.array([[0, 1, 2]])


def blob(mask):
    r, c = np.nonzero(mask)
    return np.array([c.mean(), r.mean()]) if len(r) else np.array([np.nan, np.nan])


def heightmap(P):
    """a plateau one cell wide at the point: where does its top appear?"""
    import terrain
    h = np.full((81, 81), 0.0)
    q = X[:2] - 40.5 * 0.05
    h[40, 40] = 0.0
    d = terrain.heightmap_depth_camera(h, P, K, 0.05, q, width=W, height=H)
    r, c = np.nonzero(np.isfinite(d))
    if not len(r):
        return np.array([np.nan, np.nan])
    i = np.argmin(np.hypot(c - UV[0], r - UV[1]))         # the ground point seen in the pixel nearest to the truth
    z = d[r[i], c[i]]
    g = R.T @ (np.linalg.solve(K, [c[i], r[i], 1.0]) * z - T)
    return UV if abs(g[2]) < 1e-3 and abs(c[i] - UV[0]) < 1 else np.array([np.nan, np.nan])


def carla(P):
    """the same camera as a CARLA transform -> pose; the returned pose must be the one of the table"""
    import carlabridge
    return UV if np.allclose(carlabridge.carla_camera_pose(carlabridge.camera_pose_to_carla(P)), P) and seen_gl(P) else UV * np.nan


def seen_gl(P):
    import driveworld
    c, r, _ = driveworld.world_project_points(X[None], P, K)
    return np.hypot(c[0] - UV[0], r[0] - UV[1]) < 1e-6


def world():
    V, F = tri()
    return {"V": V, "F": F, "face_color": np.ones((1, 3)), "face_label": np.array([3])}


def m(name):
    return importlib.import_module(name)


def look(name, P, **kw):
    """a function that makes a pose: compare with P for a camera without the extra tilt"""
    Q = m(name[0]).__dict__[name[1]](EYE, (0, 0, 0), (0.1, 0, 1.0))
    if isinstance(Q, tuple):
        A = np.eye(4)
        A[:3, :3], A[:3, 3] = Q
        Q = A
    return UV if np.allclose(Q, P, atol=1e-12) else UV * np.nan


def unproject(P):
    d = np.full((H, W), np.inf)
    c, r = np.rint(UV).astype(int)
    d[r, c] = pinhole(X[None])[1][0]
    w = m("render_shadow").unproject_to_world(d, P, K)[r, c]
    return pinhole(w[None])[0][0] if np.linalg.norm(w - X) < 0.01 else UV * np.nan


def gs(P):
    G = m("gsplatnp")
    V, F = tri(s=0.01)
    g = G.gs_from_world({**world(), "V": V, "objects": [{"name": "a", "faces": (0, 1), "f0": 0, "f1": 1, "v0": 0, "v1": 3}]}, spacing=0.004)
    return blob(G.gs_render(g, P, K, W, H)["alpha"] > 0.3)


def diabolo_cam(P):
    D = m("diabolo")
    q = D._project({"C": -P[:3, :3].T @ P[:3, 3], "R": P[:3, :3], "K": K, "shape": (H, W)}, X[None])[0]
    return q if P[2, :3] @ X + P[2, 3] > 0 else UV * np.nan


# function -> pixel (as the function orders it) of the point X, for a pose P in some convention
PROBES = {
    "camera.project_points": lambda P: front(m("camera").project_points(X[None], K, P[:3, :3], P[:3, 3])),
    "bundle3d.project": lambda P: m("bundle3d").project(X[None], m("bundle3d").R_to_rvec(P[:3, :3]), P[:3, 3], K)[0],
    "calib.project_3d_point": lambda P: m("calib").project_3d_point(X[None], K, P)[0],
    "cadmap.cad_surface_to_pixel": lambda P: (lambda r: r["uv"][0] if r["in_front"][0] else UV * np.nan)(
        m("cadmap").cad_surface_to_pixel(tri(), X[None], K, P[:3, :3], P[:3, 3], (W, H))),
    "render3d.points_render": lambda P: blob(m("render3d").points_render(
        X[None], np.ones((1, 3)), (H, W), K, P[:3, :3], P[:3, 3], projection="perspective")[..., 0] > 0.1),
    "match3d.render_point_depth": lambda P: blob(m("match3d").render_point_depth(X[None], K, (H, W), P[:3, :3], P[:3, 3]) > 0),
    "visualhull.synthesize_silhouette": lambda P: blob(m("visualhull").synthesize_silhouette(X[None], K, P[:3, :3], P[:3, 3], (H, W))),
    "terrain.heightmap_depth_camera": heightmap,
    "render3d.look_at": lambda P: look(("render3d", "look_at"), P),
    "visualhull.carve_look_at": lambda P: look(("visualhull", "carve_look_at"), P),
    "render3d.render_mesh": lambda P: blob(m("render3d").render_mesh(*tri(), P, K, W, H)["silhouette"] > 0),
    "render_shadow.unproject_to_world": unproject,
    "driveworld.world_project_points": lambda P: np.array(m("driveworld").world_project_points(X[None], P, K)[:2])[:, 0],
    "driveworld.world_camera": lambda P: blob(m("driveworld").world_camera(world(), P, K, W, H)["label"] == 3),
    "gsplatnp.gs_render": gs,
    "balltrack.reproject": lambda P: m("balltrack").reproject(X[None], P, K)[0],
    "annotate3d.annotate3d_project": lambda P: annotate(P),
    "carlabridge.carla_camera_pose": carla,
    "diabolo.diabolo_camera": diabolo_cam,
}


def front(r):
    return r[0][0] if r[1][0] > 0 else UV * np.nan


def annotate(P):
    t = m("annotate3d").annotate3d_project(X[None], P, K, shape=(H, W))
    t = t[0] if isinstance(t, list) else t
    q = t["uv"] if "uv" in t else (t["u"], t["v"])
    return np.asarray(q, float).reshape(-1)[:2] if np.asarray(t.get("in_front", t.get("front", True))).ravel()[0] else UV * np.nan


@pytest.mark.parametrize("row", cv.camera_conventions(), ids=lambda r: r["function"])
@pytest.mark.filterwarnings("ignore")
def test_table_is_what_the_functions_do(row):
    """A point is really drawn with all 6 conventions; only the one in the table lands on the right pixel."""
    cam = cv.camera_model(K, (W, H), (R, T), axes="opencv", direction="world_to_camera")
    want = UV if row["pixel_order"] == "uv" else UV[::-1]
    fits = []
    for a, d in COMBOS:
        try:
            q = np.asarray(PROBES[row["function"]](cam.pose(a, d)), float)
        except (ValueError, ZeroDivisionError):
            continue
        z = cam.pose(a, d)
        if np.isfinite(q).all() and np.hypot(*(q - want)) < 1.0:
            fits.append((a, d))
        assert z.shape == (4, 4)
    assert fits == [(row["axes"], row["direction"])]


def test_every_probe_is_in_the_table():
    assert set(PROBES) == {r["function"] for r in cv.camera_conventions()} and len(PROBES) >= 19


def test_axes_mean_what_they_say():
    """One point 2 forward, 0.3 right, 0.1 down of a camera at the origin, written by hand in each convention."""
    by_hand = {"opencv": [0.3, 0.1, 2], "opengl": [0.3, -0.1, -2], "ros": [2, -0.3, -0.1]}
    cam = cv.camera_model(K, (W, H))
    for a, p in by_hand.items():
        assert cam.pose(a, "world_to_camera")[:3, :3] @ np.array([0.3, 0.1, 2]) == pytest.approx(p, abs=1e-15)


@pytest.mark.parametrize("a,d", COMBOS)
def test_same_camera_from_every_convention(a, d):
    ref = cv.camera_model(K, (W, H), (R, T), axes="opencv", direction="world_to_camera")
    cam = cv.camera_model(K, (W, H), ref.pose(a, d), axes=a, direction=d)
    assert cam.center == pytest.approx(EYE, abs=1e-14) and np.abs(cam.R - R).max() < 1e-14
    assert cam.forward == pytest.approx(-EYE / np.linalg.norm(EYE), abs=1e-14)
    if d == "camera_to_world":
        assert ref.pose(a, d)[:3, 3] == pytest.approx(EYE, abs=1e-14)


def test_pose_without_convention_is_refused():
    P = np.eye(4)
    for kw in ({}, {"axes": "opencv"}, {"direction": "world_to_camera"}):
        with pytest.raises(ValueError, match="required"):
            cv.camera_model(K, (W, H), P, **kw)
    with pytest.raises(ValueError, match="one of"):
        cv.camera_model(K, (W, H), P, axes="OpenCV", direction="world_to_camera")
    with pytest.raises(ValueError, match="without a pose"):
        cv.camera_model(K, (W, H), axes="opencv")


def test_bad_matrices_are_refused():
    kw = {"axes": "opencv", "direction": "world_to_camera"}
    mirror = np.diag([1.0, 1, -1, 1])
    moved = np.eye(4)
    moved[3, :3] = [1, 2, 3]
    for P in (mirror, moved, np.eye(4) * 2, np.full((4, 4), np.nan), np.eye(3)):
        with pytest.raises(ValueError):
            cv.camera_model(K, (W, H), P, **kw)
    for bad in (K.T, K * [[-1], [1], [1]], K[:2], K * np.nan):
        with pytest.raises(ValueError):
            cv.camera_model(bad, (W, H))
    for size in ((0, 5), (10.5, 5), 7, None):
        with pytest.raises(ValueError):
            cv.camera_model(K, size)
    with pytest.raises(ValueError):
        cv.camera_model(K, (W, H), dist=[0.1, 0.2, 0.3])


def test_half_pixel_centres():
    K2 = K.copy()
    K2[:2, 2] += 0.5
    assert cv.camera_model(K2, (W, H), pixel_center="half").K == pytest.approx(K, abs=1e-12)


@pytest.mark.parametrize("a,d", COMBOS)
@pytest.mark.parametrize("swap", [False, True])
def test_convention_is_found_from_points(a, d, swap):
    P = np.random.default_rng(3).uniform(-0.4, 0.4, (12, 3))
    uv = pinhole(P)[0]
    pose = cv.camera_pose_convert((R, T), "opencv", "world_to_camera", a, d)
    r = cv.camera_convention_find(pose, K, P, uv[:, ::-1] if swap else uv)
    assert (r["axes"], r["direction"], r["swapped"]) == (a, d, swap) and r["error_px"] < 1e-9


def test_no_convention_or_two_are_not_guessed():
    P = np.random.default_rng(3).uniform(-0.4, 0.4, (12, 3))
    r = cv.camera_convention_find((R, T), K, P, pinhole(P)[0] + 40)
    assert r["axes"] is None and "no convention" in r["reason"]
    # the identity pose is its own inverse: both directions fit
    P[:, 2] += 3
    uv = P[:, :2] / P[:, 2:] * [K[0, 0], K[1, 1]] + K[:2, 2]
    r = cv.camera_convention_find(np.eye(4), K, P, uv)
    assert r["axes"] is None and "more than one" in r["reason"]


def test_ledger_reads_every_name_from_one_place(monkeypatch):
    """The names are provisional: one table renames the operator in the ledger and in the package."""
    import fullseye
    import opscamview as ledger
    import typed_catalog
    assert set(ledger.NAMES) == set(cv.__all__) - {"CAMERA_AXES", "POSE_DIRECTIONS", "VISIBLE_STATES"} and not ledger.missing()
    assert len(ledger.OPSCAMVIEW) == 17 == len(ledger.NAMES) - 1
    assert all(m["provisional"] is True for m in ledger.OPSCAMVIEW.values())
    assert all(getattr(fullseye, new) is getattr(cv, old) for old, new in ledger.NAMES.items())
    here = [r[0] for r in typed_catalog.catalog() if r[1] == "camview"]
    assert sorted(here) == sorted(ledger.OPSCAMVIEW)
    monkeypatch.setitem(ledger.NAMES, "view_render", "another_name")
    table = ledger._build()
    assert table["another_name"]["func"] is cv.view_render and "view_render" not in table
    assert ledger.public()["another_name"] is cv.view_render
