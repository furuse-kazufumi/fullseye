# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""solidconv: polygon -> solid -> section / shadow -> polygon, basic shapes. Truth: closed-form volumes and round trips."""
import numpy as np
import pytest

import planeconv as pc
import solidconv as sc

SQ = np.array([[0, 0], [4, 0], [4, 4], [0, 4.0]])


def closed(F):
    """every edge belongs to exactly two faces, which run along it in opposite directions"""
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]).astype(np.int64)
    n = F.max() + 1
    a, b = e[:, 0] * n + e[:, 1], e[:, 1] * n + e[:, 0]
    return len(np.unique(a)) == len(a) and np.array_equal(np.sort(a), np.sort(b))


def volume(m):
    V, F = m
    return float(np.einsum("ij,ij->", V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]])) / 6)


def surface(m):
    V, F = m
    return float(np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1).sum() / 2)


def tilted(at=(5.0, -3.0, 80.0)):
    return pc.plane_frame(point=at, normal=[0.3, -0.5, 0.8], x_axis=[1, 1, 0])


def test_region_to_solid_and_back():
    rng = np.random.default_rng(0)
    f, holes = tilted(), 0
    for k in range(40):
        M = rng.random((rng.integers(2, 26), rng.integers(2, 26))) < rng.uniform(0.3, 0.95)
        M[0, 0] = True
        p = pc.plane_region_to_polygon(M)
        holes += int(p["hole"].sum())
        m = sc.mesh_extrude_polygon(p, 1.7, f)
        edge = sum(np.hypot(*(np.roll(r, -1, 0) - r).T).sum() for r in p["rings"])
        assert closed(m[1]) and volume(m) == pytest.approx(M.sum() * 1.7, rel=1e-10)
        assert surface(m) == pytest.approx(2 * M.sum() + 1.7 * edge, rel=1e-10)          # no face lies over another
        grid = {"x0": 0, "y0": 0, "cell": 1, "shape": M.shape}
        c = sc.mesh_cut_by_plane(m, {**f, "origin": f["origin"] + 0.6 * f["axes"][2]})
        assert c["lines"] == [] and np.array_equal(pc.plane_polygon_to_region(c, grid=grid)["region"], M)
        s = sc.mesh_shadow_region(m, f, grid=grid)
        assert np.array_equal(s["region"], M) and s["n_outside"] == 0 and s["area"] == M.sum()
    assert holes > 100


def test_extrusion_of_awkward_outlines():
    rng = np.random.default_rng(5)
    done = 0
    for k in range(40):
        t = np.sort(rng.uniform(0, 2 * np.pi, int(rng.integers(12, 200))))
        if np.diff(np.append(t, t[0] + 2 * np.pi)).max() > 3:
            continue
        s = np.linspace(0, 2 * np.pi, int(rng.integers(3, 40)), endpoint=False)
        R = [rng.uniform(1.5, 9, len(t))[:, None] * np.stack([np.cos(t), np.sin(t)], 1), 0.4 * np.stack([np.cos(s), np.sin(s)], 1)]
        m = sc.mesh_extrude_polygon(R, 2.0)
        a = [0.5 * abs(np.sum(r[:, 0] * np.roll(r[:, 1], -1) - r[:, 1] * np.roll(r[:, 0], -1))) for r in R]
        assert closed(m[1]) and volume(m) == pytest.approx(2 * (a[0] - a[1]), rel=1e-9)
        done += 1
    assert done > 30
    corner, middle = np.array([[0, 0], [2, 1], [1, 2.0]]), np.array([[2, 0], [3, 1], [1, 1.0]])
    for hole, area in ((corner, 14.5), (middle, 15.0)):                               # a hole that touches the outline
        m = sc.mesh_extrude_polygon([SQ, hole], 1)
        assert closed(m[1]) and volume(m) == pytest.approx(area) and surface(m) > 2 * area
    nest = [SQ * k + (10 - 2 * k) for k in (5, 4, 3, 2)]                              # solid, hole, solid, hole
    assert volume(sc.mesh_extrude_polygon(nest, 1)) == pytest.approx(16 * (25 - 16 + 9 - 4))
    assert volume(sc.mesh_extrude_polygon(np.repeat(SQ[::-1], 2, 0), 1)) == pytest.approx(16)


def test_outlines_side_by_side_are_fine():
    m = sc.mesh_extrude_polygon([SQ, SQ + [4, 0], SQ + [8, 1], SQ + [12, 5]], 1)       # share an edge, a part of one, a corner
    assert closed(m[1]) and volume(m) == pytest.approx(64) and surface(m) == pytest.approx(4 * 48)


def test_extrusion_keeps_the_points_and_the_side():
    f = tilted()
    V, F = sc.mesh_extrude_polygon(SQ, 3, f, base=1)
    q = pc.plane_points_to_xy(f, V)
    assert np.allclose(q["xy"], np.tile(SQ, (2, 1))) and np.allclose(q["height"], np.repeat([1, 4], 4))
    down = sc.mesh_extrude_polygon(SQ, -3, f)
    assert np.allclose(pc.plane_points_to_xy(f, down[0])["height"], np.repeat([-3, 0], 4)) and volume(down) == pytest.approx(48)


def test_bad_outlines_are_refused():
    for poly, word in ((SQ[[0, 2, 1, 3]] + [[0, 0], [0, 0], [0, 0], [0, 1]], "cross"), ([SQ, SQ + 2], "cross"), ([SQ, SQ], "overlap"), ([SQ, SQ + [1, 0]], "overlap"),
                       ([SQ, SQ[:, ::-1] * 1.0 + [2, 0]], "overlap"), ([np.array([[0, 0], [4, 2], [0, 4.0]]), np.array([[4, 0], [4, 4], [0, 2.0]])], "cross|overlap"),
                       ({"rings": [SQ, SQ + 9], "hole": [False, True]}, "hole marks"), ({"rings": []}, "no rings"),
                       (np.array([[0, 0], [1, 1], [2, 2.0]]), "no area")):
        with pytest.raises(ValueError, match=word):
            sc.mesh_extrude_polygon(poly, 1)
    for h in (0, np.nan, [1, 2]):
        with pytest.raises(ValueError, match="height"):
            sc.mesh_extrude_polygon(SQ, h)
    with pytest.raises(ValueError, match="distance from the axis"):
        sc.mesh_revolve_polygon(SQ - 1)
    for kw in ({"n": 2}, {"angle_deg": 0}, {"angle_deg": 361}):
        with pytest.raises(ValueError):
            sc.mesh_revolve_polygon(SQ, **kw)


@pytest.mark.parametrize("angle", [360, 270, 90, 10])
def test_revolved_solids(angle):
    cases = ((SQ * [1, 0.75], 4 * 3 * 2),                                             # touches the axis: a cylinder
             ([SQ + [5, 0], SQ / 4 + [6, 1]], 16 * 7 - 6.5),                          # a ring with a channel
             (np.array([[0, 0], [5, -2], [5, 2.0]]), 10 * 10 / 3))                    # one corner on the axis
    for poly, moment in cases:
        m = sc.mesh_revolve_polygon(poly, 360, axis_point=[1, 2, 3], axis=[1, 1, 0], angle_deg=angle)
        t = np.radians(1)
        assert closed(m[1]) and volume(m) == pytest.approx(moment * np.radians(angle) * np.sin(t) / t, rel=1e-9)
    V, _ = sc.mesh_revolve_polygon(SQ + [5, 2], 8, axis_point=[1, 2, 3], axis=[0, 0, 1])
    assert V[:, 2].min() == pytest.approx(5) and V[:, 2].max() == pytest.approx(9)


def voxels(M):
    """the outside of a set of unit cubes; its corners all lie on whole numbers"""
    P, V, F = np.pad(M, 1), [], []
    for ax in range(3):
        for s in (0, 1):
            c = np.argwhere(P & ~np.roll(P, -1 if s else 1, ax)) - 1
            u, v = (ax + 1) % 3, (ax + 2) % 3
            q = np.repeat(c[:, None], 4, 1).astype(float)
            q[:, :, ax] += s
            q[:, 1:3, u] += 1
            q[:, 2:, v] += 1
            i = np.arange(len(c))[:, None] * 4 + sum(map(len, V))
            V.append((q if s else q[:, ::-1]).reshape(-1, 3))
            F += [i + [0, 1, 2], i + [0, 2, 3]]
    return np.concatenate(V), np.concatenate(F)


def test_faces_and_corners_exactly_on_the_plane():
    rng = np.random.default_rng(1)
    seen = 0
    for k in range(12):
        M = rng.random((7, 6, 5)) < rng.uniform(0.3, 0.8)
        m = voxels(M)
        for z in range(6):
            f = pc.plane_frame(point=[0, 0, z], normal=[0, 0, 1], x_axis=[1, 0, 0])
            for side, layer in (("above", z), ("below", z - 1)):
                want = M[:, :, layer] if 0 <= layer < 5 else np.zeros((7, 6), bool)
                c = sc.mesh_cut_by_plane(m, f, side=side)
                got = pc.plane_polygon_to_region(c, grid={"x0": 0.5, "y0": 5.5, "cell": 1, "shape": (6, 7)})["region"]
                assert c["lines"] == [] and c["area"] == pytest.approx(want.sum()) and np.array_equal(got, want.T[::-1])
                seen += int(want.sum())
        for n in ((1, 1, 0), (1, 1, 1), (2, -1, 1)):                                  # through corners and diagonals
            assert sc.mesh_cut_by_plane(m, pc.plane_frame(point=[3, 3, 2], normal=n))["lines"] == []
    assert seen > 1000


def test_section_of_a_ball_is_a_disc():
    f = pc.plane_frame(point=[1, 2, 6], normal=[1, 0.2, 2])
    h = (np.array([1, 2, 3]) - f["origin"]) @ f["axes"][2]
    lost = []
    for n in (32, 64, 128):
        c = sc.mesh_cut_by_plane(sc.mesh_from_shape({"sphere": {"center": [1, 2, 3], "radius": 10}}, n), f)
        assert c["n_parts"] == 1 and c["reason"] == "" and not c["inside_out"]
        lost.append(1 - c["area"] / (np.pi * (100 - h * h)))
    assert 0 < lost[2] < 0.002 and lost[0] / lost[1] == pytest.approx(4, rel=0.15) and lost[1] / lost[2] == pytest.approx(4, rel=0.15)


def test_section_tells_what_does_not_close():
    V, F = sc.mesh_from_shape({"sphere": {"center": [0, 0, 0], "radius": 10}}, 48)
    f = pc.plane_frame(point=[0, 0, 0.3], normal=[1, 0.2, 0.1])
    c = sc.mesh_cut_by_plane((V, F), f)
    assert len(c["rings"]) == 1 and len(c["face"][0]) == len(c["rings"][0])
    W, T = pc.plane_xy_to_points(f, c["rings"][0]), V[F[c["face"][0]]]
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    assert np.abs(((W - T[:, 0]) * n).sum(1)).max() < 1e-9 and np.abs(((np.roll(W, -1, 0) - T[:, 0]) * n).sum(1)).max() < 1e-9
    gone = np.ones(len(F), bool)
    gone[c["face"][0][[3, 30]]] = False
    o = sc.mesh_cut_by_plane((V, F[gone]), f)
    assert o["rings"] == [] and len(o["lines"]) == 2 and "do not close" in o["reason"]
    assert sum(len(g) for g in o["line_face"]) == len(c["face"][0]) - 2 == sum(len(x) - 1 for x in o["lines"])
    i = sc.mesh_cut_by_plane((V, F[:, ::-1]), f)
    assert i["inside_out"] and "inward" in i["reason"] and i["area"] == pytest.approx(c["area"])
    soup = sc.mesh_cut_by_plane((V[F].reshape(-1, 3), np.arange(F.size).reshape(-1, 3)), f)
    assert len(soup["rings"]) == 1 and soup["area"] == pytest.approx(c["area"])
    hollow = sc.mesh_cut_by_plane((np.vstack([V, V / 2]), np.vstack([F, F[:, ::-1] + len(V)])), f)
    assert hollow["hole"].tolist() == [False, True] and hollow["parent"].tolist() == [-1, 0]
    for far in (pc.plane_frame(point=[0, 0, 50], normal=[0, 0, 1]), pc.plane_frame(point=[0, 0, 10], normal=[0, 0, 1])):
        e = sc.mesh_cut_by_plane((V, F), far)                                         # misses, or only touches the pole
        assert e["rings"] == [] and e["lines"] == [] and "does not cut" in e["reason"]
    with pytest.raises(ValueError, match="side"):
        sc.mesh_cut_by_plane((V, F), f, side="on")


def test_shadow():
    f = tilted((0.0, 0.0, 0.0))
    ball = sc.mesh_from_shape({"sphere": {"center": [1, 2, 3], "radius": 10}}, 256)
    s = sc.mesh_shadow_region(ball, f, 0.05)
    assert s["area"] == pytest.approx(100 * np.pi, rel=1e-3)
    assert sc.mesh_shadow_region((ball[0], ball[1][:, ::-1]), f, grid=s["grid"])["region"].sum() == s["region"].sum()
    p = pc.plane_region_to_polygon(s["region"], s["grid"])
    assert p["n_parts"] == 1 and p["rings"][0].mean(0) == pytest.approx(pc.plane_points_to_xy(f, [[1, 2, 3]])["xy"][0], abs=0.05)
    part = sc.mesh_shadow_region(ball, f, grid={"x0": 0, "y0": 0, "cell": 1, "shape": (4, 4)})
    assert part["n_outside"] > 0
    with pytest.raises(ValueError, match="either"):
        sc.mesh_shadow_region(ball, f)


def test_basic_shapes_and_the_step():
    R = tilted()["axes"].T
    box = {"box": {"center": [1, 2, 3], "size": [60, 40, 20], "R": R}}
    m = sc.mesh_from_shape(box)
    assert closed(m[1]) and volume(m) == pytest.approx(48000) and surface(m) == pytest.approx(8800)
    q = (m[0][m[1]].mean(1) - [1, 2, 3]) @ R
    side = np.array([-30, 30, -20, 20, -10, 10])[np.arange(12) // 2]
    assert np.allclose(q[np.arange(12), np.arange(12) // 4], side)                    # two faces for each of -x, +x, -y, ...
    lost = {}
    for n in (16, 32, 64, 128):
        t = 2 * np.pi / n
        a = sc.mesh_from_shape({"cylinder": {"center": [1, 2, 3], "axis": [1, 2, 3], "radius": 10, "height": 30}}, n)
        b = sc.mesh_from_shape({"sphere": {"center": [1, 2, 3], "radius": 25}}, n)
        assert closed(a[1]) and closed(b[1]) and volume(a) == pytest.approx(3000 * np.pi * np.sin(t) / t)
        assert np.allclose(np.linalg.norm(b[0] - [1, 2, 3], axis=1), 25)
        lost[n] = 1 - volume(b) / (4 / 3 * np.pi * 25 ** 3)
    assert lost[64] == pytest.approx(0.0040, rel=0.01) and lost[64] / lost[128] == pytest.approx(4, rel=0.01)
    V, F = sc.mesh_from_shape({"plane": {"point": [1, 2, 3], "normal": [1, 0, 1], "size": (4, 2)}})
    assert surface((V, F)) == pytest.approx(8) and np.cross(V[1] - V[0], V[2] - V[0]) @ [1, 0, 1] > 0
    P = np.eye(4)
    P[:3, :3], P[:3, 3] = R, [7, 8, 9]
    w = sc.mesh_from_shape(box, pose=P)
    assert np.allclose(w[0], m[0] @ R.T + [7, 8, 9]) and np.array_equal(w[1], m[1])
    for bad in ({}, {"cone": {}}, {"box": {"center": [0, 0, 0]}}, {"plane": {"point": [0, 0, 0], "normal": [0, 0, 1]}},
                {"sphere": {"center": [0, 0, 0], "radius": -1}}):
        with pytest.raises(ValueError):
            sc.mesh_from_shape(bad)
    with pytest.raises(ValueError, match="whole number"):
        sc.mesh_from_shape({"sphere": {"center": [0, 0, 0], "radius": 1}}, 2)


def test_face_numbers_match_the_view():
    """the face number of a box is the same one the camera view reports"""
    import camview as cv
    box = {"box": {"center": [0, 0, 100], "size": [40, 40, 40]}}
    V, F = sc.mesh_from_shape(box)
    for eye, face in (([0, 0, -1], 4), ([1, 0, 0], 1), ([0, -1, 0], 2)):              # looking from -z, +x, -y
        z = -np.array(eye, float)
        x = np.array([0, 0, 1.0]) if eye[2] == 0 else np.array([1.0, 0, 0])
        T = np.eye(4)
        T[:3, :3] = np.stack([x, np.cross(z, x), z])
        T[:3, 3] = -T[:3, :3] @ (np.array([0, 0, 100]) + 100 * np.array(eye))
        cam = cv.camera_model([[200, 0, 50], [0, 200, 50], [0, 0, 1]], (100, 100), T, axes="opencv", direction="world_to_camera")
        assert int(cv.view_render(cam, [box])["face_id"][50, 50]) == face
        assert np.allclose((V[F[2 * face:2 * face + 2]] - [0, 0, 100]) @ eye, 20)


def test_names_come_from_one_table():
    import fullseye
    import opssolidconv as ledger
    import sectiondims

    expected = {name: getattr(mod, name) for mod in (sc, sectiondims) for name in mod.__all__}
    assert set(ledger.NAMES) == set(expected) and set(ledger.OPSSOLIDCONV) == set(ledger.NAMES.values())
    assert not ledger.missing()
    assert all(getattr(fullseye, new) is expected[old] for old, new in ledger.NAMES.items())
