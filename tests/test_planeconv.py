# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""planeconv: points <-> plane <-> polygon with holes <-> region. Truth: closed-form areas and round trips."""
import numpy as np
import pytest

import planeconv as pc

AREA = 60 * 40 - 30 * 20 - np.pi * 36
EDGE = 200 + 12 * np.pi


def inside(q):
    """an L with a round hole"""
    x, y = q.T
    return (x >= 0) & (x <= 60) & (y >= 0) & (y <= 40) & ~((x > 30) & (y > 20)) & ((x - 12) ** 2 + (y - 12) ** 2 >= 36)


def outline(n=720):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return [np.array([[0, 0], [60, 0], [60, 20], [30, 20], [30, 40], [0, 40.0]]), np.stack([12 + 6 * np.cos(t), 12 + 6 * np.sin(t)], 1)]


def cells(h):
    """points at the middle of cells of size h"""
    q = np.stack(np.meshgrid(np.arange(h / 2, 60, h), np.arange(h / 2, 40, h)), -1).reshape(-1, 2)
    return q[inside(q)]


def tilted():
    n = np.array([0.3, -0.5, 0.8])
    return pc.plane_frame(point=[5, -3, 80], normal=n, x_axis=[1, 1, 0])


def test_frame_from_points():
    f = tilted()
    A = f["axes"]
    assert np.linalg.det(A) == pytest.approx(1) and A[2] @ [0.3, -0.5, 0.8] == pytest.approx(np.sqrt(0.98)) and A[1] @ [1, 1, 0] == pytest.approx(0, abs=1e-12)
    rng = np.random.default_rng(0)
    P = pc.plane_xy_to_points(f, cells(1.0), rng.normal(0, 0.05, len(cells(1.0))))
    g = pc.plane_frame(P)
    assert g["axes"][2] @ A[2] > 1 - 1e-6 and g["rms"] == pytest.approx(0.05, rel=0.1) and len(g["inliers"]) == len(P)
    assert pc.plane_frame(P, toward=P[0] - 9 * A[2])["axes"][2] @ A[2] < -0.999
    # the axes do not follow the order or the choice of the points
    h = pc.plane_frame(P[rng.permutation(len(P))[:700]])
    assert np.abs(h["axes"] - g["axes"]).max() < 1e-3
    bad = np.concatenate([P, rng.uniform(-60, 60, (500, 3)) + [5, -3, 80]])
    r = pc.plane_frame(bad, inlier_tol=0.25)
    assert abs(r["axes"][2] @ A[2]) > 1 - 1e-5 and (r["inliers"] < len(P)).mean() > 0.97
    for kw in ({}, {"points": P, "normal": [0, 0, 1], "point": [0, 0, 0]}, {"normal": [0, 0, 1]}, {"points": P[:2]},
               {"points": np.outer(np.arange(9), [1, 2, 3])}, {"point": [0, 0, 0], "normal": [0, 0, 0]},
               {"point": [0, 0, 0], "normal": [0, 0, 1], "x_axis": [0, 0, 1]}):
        with pytest.raises(ValueError):
            pc.plane_frame(**kw)


def test_points_go_down_and_come_back():
    f = tilted()
    P = np.random.default_rng(1).normal(size=(200, 3)) * 50
    P[7] = np.nan
    q = pc.plane_points_to_xy(f, P)
    back = pc.plane_xy_to_points(f, q["xy"], q["height"])
    ok = np.arange(200) != 7
    assert np.abs(back[ok] - P[ok]).max() < 1e-12 and np.isnan(back[7]).all() and np.isnan(q["height"][7])
    flat = pc.plane_xy_to_points(f, q["xy"][ok])
    assert np.abs(np.linalg.norm(flat - P[ok], axis=1) - np.abs(q["height"][ok])).max() < 1e-12
    # seen from the side of the normal: x to the right, y up
    g = pc.plane_frame(point=[0, 0, 0], normal=[0, 0, 1])
    assert pc.plane_points_to_xy(g, [[2, 3, 4]])["xy"].tolist() == [[2, 3]]


def test_polygon_follows_notch_and_hole_and_the_error_halves():
    err = []
    for h in (2.0, 1.0, 0.5):
        p = pc.plane_points_to_polygon(cells(h))
        assert p["hole"].tolist() == [False, True] and p["parent"].tolist() == [-1, 0] and p["n_parts"] == 1 and len(p["unused"]) == 0
        assert all(np.array_equal(cells(h)[i], r) for i, r in zip(p["index"], p["rings"])) and len(p["rings"]) == 2
        err.append(1 - p["area"] / AREA)
        assert err[-1] * AREA == pytest.approx(EDGE * h / 2, rel=0.25)            # half a step along the whole outline
    assert err[0] / err[1] == pytest.approx(2, rel=0.2) and err[1] / err[2] == pytest.approx(2, rel=0.2)
    rng = np.random.default_rng(2)
    q = rng.uniform(0, [60, 40], (9600, 2))
    p = pc.plane_points_to_polygon(q[inside(q)])
    assert p["hole"].tolist() == [False, True] and 0 < 1 - p["area"] / AREA < 0.06
    wide = pc.plane_points_to_polygon(cells(1.0), gap=13.5)                      # the hole has diameter 12: filled
    assert not wide["hole"].any() and wide["gap"] == 13.5


def test_two_parts_a_part_in_a_hole_and_lone_points():
    g = np.stack(np.meshgrid(np.arange(31.0), np.arange(31.0)), -1).reshape(-1, 2)
    r = np.hypot(*(g - 15).T)
    ring, core = g[(r >= 9) & (r <= 15)], g[r <= 4]
    P = np.concatenate([ring, core, [[60.0, 60.0]], ring[:5]])                   # with repeated points
    p = pc.plane_points_to_polygon(P)
    assert p["n_parts"] == 2 and p["hole"].tolist() == [False, False, True] or p["hole"].tolist() == [False, True, False]
    assert p["parent"][p["hole"]].tolist() == [0] and p["unused"].tolist() == [len(ring) + len(core)]
    m = pc.plane_polygon_to_region(p, 0.5)
    x0, y0 = m["grid"]["x0"], m["grid"]["y0"]
    at = [m["region"][round((y0 - y) / 0.5), round((x - x0) / 0.5)] for x, y in ((15, 15), (15, 8.5), (15, 3.2))]
    assert at == [True, False, True]


@pytest.mark.parametrize("seed", range(6))
def test_region_to_polygon_and_back_is_exact(seed):
    """random specks: holes, corners that touch, parts in holes"""
    rng = np.random.default_rng(seed)
    M = rng.random((23, 31)) < (0.3 + 0.1 * seed)
    grid = {"x0": -3.3, "y0": 7.1, "cell": 0.37, "shape": M.shape}
    p = pc.plane_region_to_polygon(M, grid)
    assert p["area"] == pytest.approx(M.sum() * 0.37 ** 2, rel=1e-12)
    assert np.array_equal(pc.plane_polygon_to_region(p, grid=grid)["region"], M)
    from scipy import ndimage
    assert p["n_parts"] == ndimage.label(M)[1]                                   # neighbours by an edge
    # holes: background that is shut in, also counting corner to corner
    assert p["hole"].sum() == ndimage.label(np.pad(~M, 1, constant_values=True), np.ones((3, 3)))[1] - 1
    assert (p["parent"][p["hole"]] >= 0).all() and (seed < 3 or p["hole"].sum() > 5)
    a = np.array([pc._area(r) for r in p["rings"]])
    assert np.array_equal(a < 0, p["hole"])


def test_region_area_of_a_true_outline():
    for c in (1.0, 0.5):
        assert pc.plane_polygon_to_region([outline()[0]], c)["area"] == 1800      # along the pixel edges: exact
    rng = np.random.default_rng(3)

    def rms(c):
        e = []
        for a in rng.uniform(0, 6.28, 25):
            Q = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
            e.append(pc.plane_polygon_to_region([r @ Q.T for r in outline()], c)["area"] / AREA - 1)
        return np.sqrt(np.mean(np.square(e)))

    coarse, fine = rms(2.0), rms(0.5)
    assert coarse < 0.01 and fine < coarse / 3


def test_neighbours_neither_overlap_nor_leave_a_gap():
    rng = np.random.default_rng(4)
    c = rng.uniform(5, 25, 2)
    rim = np.array([[0, 0], [30, 0], [30, 30], [0, 30.0]])
    grid = {"x0": 0.0, "y0": 30.0, "cell": 0.5, "shape": (61, 61)}
    parts = [pc.plane_polygon_to_region(np.stack([rim[i], rim[(i + 1) % 4], c]), grid=grid)["region"] for i in range(4)]
    whole = pc.plane_polygon_to_region(rim, grid=grid)["region"]
    assert np.array_equal(np.sum(parts, axis=0), whole.astype(int)) and whole.sum() == 3600


def test_whole_way_round_in_space():
    f = tilted()
    X = pc.plane_xy_to_points(f, cells(0.5))
    g = pc.plane_frame(X, x_axis=f["axes"][0], toward=X[0] + f["axes"][2])
    p = pc.plane_points_to_polygon(pc.plane_points_to_xy(g, X)["xy"])
    b = pc.plane_polygon_to_points(g, p)
    assert all(np.abs(line - X[i]).max() < 1e-12 for line, i in zip(b["contours"], p["index"])) and len(b["contours"]) == 2
    d = pc.plane_polygon_to_points(g, p, 0.5, fill=True)
    s = pc.plane_points_to_xy(g, d["points"])
    assert np.abs(s["height"]).max() < 1e-12 and set(np.unique(d["ring"])) == {-1, 0, 1}
    assert (d["ring"] < 0).sum() * 0.25 == pytest.approx(p["area"], rel=0.02) and np.allclose(d["normal"], g["axes"][2])
    line = pc.plane_polygon_to_points(g, [[0, 0], [1, 0], [0, 1]], 0.3)["contours"][0]
    assert np.linalg.norm(np.diff(line, axis=0), axis=1).max() <= 0.3 and len(line) == 4 + 5 + 4


def test_wrong_input_is_refused():
    f = tilted()
    sq = np.array([[0, 0], [1, 0], [1, 1], [0, 1.0]])
    for call in (lambda: pc.plane_points_to_polygon([[0, 0], [1, 1]]), lambda: pc.plane_points_to_polygon([[0, 0], [1, 1], [2, 2], [3, 3]]),
                 lambda: pc.plane_points_to_polygon(sq, gap=0), lambda: pc.plane_points_to_polygon(sq * np.nan),
                 lambda: pc.plane_polygon_to_region(sq), lambda: pc.plane_polygon_to_region(sq, -1), lambda: pc.plane_polygon_to_region(sq[:2], 1),
                 lambda: pc.plane_polygon_to_region(sq, 1e-9), lambda: pc.plane_polygon_to_region(sq, grid={"x0": 0}),
                 lambda: pc.plane_region_to_polygon(np.ones(5)), lambda: pc.plane_region_to_polygon(np.ones((5, 5)), {"x0": 0, "y0": 0, "cell": 1, "shape": (4, 5)}),
                 lambda: pc.plane_polygon_to_points(f, sq, fill=True), lambda: pc.plane_points_to_xy({"origin": [0, 0, 0]}, sq),
                 lambda: pc.plane_xy_to_points(f, sq, [1, 2])):
        with pytest.raises(ValueError):
            call()
    empty = pc.plane_region_to_polygon(np.zeros((4, 4)))
    assert empty["rings"] == [] and empty["area"] == 0 and len(pc.plane_polygon_to_points(f, empty)["points"]) == 0
    far = pc.plane_polygon_to_region(sq, grid={"x0": 9, "y0": 9, "cell": 1, "shape": (3, 3)})
    assert not far["region"].any() and far["n_outside_rings"] == 1


def test_names_come_from_one_table():
    import fullseye
    import opsplaneconv as ledger
    assert set(ledger.NAMES) == set(pc.__all__) and len(ledger.OPSPLANECONV) == 7 and not ledger.missing()
    assert all(getattr(fullseye, new) is getattr(pc, old) for old, new in ledger.NAMES.items())
