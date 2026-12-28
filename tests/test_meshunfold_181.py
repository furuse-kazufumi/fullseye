"""Unfolding a mesh flat: surfaces that unroll keep every length, others say where they are stretched, and what is measured in the
flat picture comes out right on the part."""
import math
import warnings

import numpy as np
import pytest

import meshrepair
import meshunfold as M


def grid_faces(nu, nv):
    i, j = np.meshgrid(np.arange(nu), np.arange(nv), indexing="ij")
    a = (i * (nv + 1) + j).ravel()
    b = a + nv + 1
    return np.concatenate([np.c_[a, b, b + 1], np.c_[a, b + 1, a + 1]])


def sheet(f, w, h, nu, nv):
    u, v = np.meshgrid(np.linspace(0, w, nu + 1), np.linspace(0, h, nv + 1), indexing="ij")
    return f(u.ravel(), v.ravel()), grid_faces(nu, nv)


def cylinder(r=30.0, arc=200.0, h=40.0, nu=40, nv=10):
    return sheet(lambda u, v: np.c_[r * np.cos(u), r * np.sin(u), v], math.radians(arc), h, nu, nv)


def cone(r0=20.0, slope=0.4, arc=200.0, h=40.0, nu=40, nv=10):
    return sheet(lambda u, v: np.c_[(r0 + slope * v) * np.cos(u), (r0 + slope * v) * np.sin(u), v], math.radians(arc), h, nu, nv)


def tube(slope=0.0, nu=48, nv=10, h=40.0):
    V, F = cone(20.0, slope, 360.0, h, nu, nv)
    n = nu * (nv + 1)
    return V[:n], F % n


def cap(r=30.0, half_deg=50.0, n=60):
    g = np.linspace(-1, 1, n + 1) * math.radians(half_deg)
    u, v = (x.ravel() for x in np.meshgrid(g, g, indexing="ij"))
    t = np.hypot(u, v)
    s = np.sinc(t / math.pi)
    F = grid_faces(n, n)
    used, F = np.unique(F[(t[F] <= math.radians(half_deg)).all(1)], return_inverse=True)
    return r * np.c_[u * s, v * s, np.cos(t)][used], F.reshape(-1, 3)


def edge_change(V, F, uv):
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    return np.abs(np.linalg.norm(uv[e[:, 0]] - uv[e[:, 1]], axis=1) / np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1) - 1).max()


@pytest.mark.parametrize("mesh", [cylinder(), cylinder(arc=340), cone(), sheet(lambda u, v: np.c_[(30 + u) * np.cos(u), (30 + u) * np.sin(u), v], 17.0, 20.0, 200, 8)])
def test_a_surface_that_unrolls_keeps_every_length(mesh):
    V, F = mesh
    r = M.mesh_unfold(V, F)
    assert edge_change(V, F, r["uv"]) < 1e-9
    assert r["ok"] and r["rounds"] < 5 and not r["notes"]


def test_a_sphere_is_stretched_at_the_rim_and_says_so():
    V, F = cap()
    r = M.mesh_unfold(V, F)
    assert r["ok"] and "does not unroll" in " ".join(r["notes"])
    height = V[F].mean(1)[:, 2]
    assert r["stretch_max"][height < 21].mean() > 1.05 and r["area_ratio"][height > 29].mean() < 0.95


def test_marks_measured_in_the_flat_have_their_real_size():
    V, F = cap(half_deg=60, n=100)
    flat = M.mesh_unfold(V, F)
    pic = M.mesh_unfold_raster(flat, 0.1)
    half = 0.12
    P = pic["points"] / np.linalg.norm(pic["points"], axis=2, keepdims=True)
    for tilt in (0.0, 0.7):                                             # the closed forms of a cap and an arc of a sphere
        axis = np.array([math.sin(tilt), 0, math.cos(tilt)])
        spot = P @ axis > math.cos(half)
        area = 2 * math.pi * 900 * (1 - math.cos(half))
        assert pic["px_area_mm2"][spot].sum() == pytest.approx(area, rel=0.01)
        ends = [30 * (math.cos(half) * axis + s * math.sin(half) * np.array([0, 1, 0])) for s in (-1, 1)]
        ends = M.mesh_unfold_to_flat(flat, ends, grid=pic)["pixels"]
        assert M.mesh_unfold_length(flat, ends, grid=pic)["length_mm"] == pytest.approx(60 * half, rel=0.002)
        if tilt == 0:                                                   # and the flat alone would be wrong
            assert spot.sum() * 0.01 < 0.95 * area


def test_the_picture_reads_the_right_way_from_outside():
    V, F = cylinder(arc=120)                                            # normals point outwards
    flat = M.mesh_unfold(V, F, up=(0, 0, 1))
    for side, sign in (("front", 1), ("back", -1)):
        pic = M.mesh_unfold_raster(flat, 0.5, side=side)
        H, W = pic["mask"].shape
        a, right, down = (pic["points"][p] for p in ((H // 2, W // 2), (H // 2, W // 2 + 4), (H // 2 + 4, W // 2)))
        assert down[2] < a[2]
        assert sign * np.dot(np.cross(right - a, a - down), a * [1, 1, 0]) > 0
        px = np.array([[10.25, 20.75], [3.0, 7.0]])
        there = M.mesh_unfold_to_3d(flat, px, grid=pic)
        back = M.mesh_unfold_to_flat(flat, there["points"], grid=pic)
        assert back["pixels"] == pytest.approx(px, abs=1e-8) and back["distance_mm"].max() < 1e-9
        assert there["points"][1] == pytest.approx(pic["points"][3, 7], abs=1e-9)


def test_values_per_vertex_and_per_face():
    V, F = cylinder(arc=120)
    flat = M.mesh_unfold(V, F, up=(0, 0, 1))
    pic = M.mesh_unfold_raster(flat, 0.5, values=V[:, 2], fill=-1)
    assert pic["image"][pic["mask"]] == pytest.approx(pic["points"][pic["mask"]][:, 2], abs=1e-9)
    col = M.mesh_unfold_raster(flat, 0.5, values=np.eye(3)[np.arange(len(F)) % 3])["image"]
    assert col.shape == pic["image"].shape + (3,) and np.all(col[pic["mask"]].sum(-1) == 1)
    with pytest.raises(ValueError, match="per vertex"):
        M.mesh_unfold_raster(flat, 0.5, values=np.ones(5))


@pytest.mark.parametrize("near", [None, (0.0, 20.0, 20.0)])
def test_a_tube_is_refused_then_cut_open(near):
    V, F = tube()
    with pytest.raises(ValueError, match="mesh_cut_open"):
        M.mesh_unfold(V, F)
    V2, F2 = M.mesh_cut_open(V, F, near=near)
    assert np.array_equal(V2[:len(V)], V) and np.array_equal(V2[F2], V[F])
    if near:
        assert np.abs(V2[len(V):, 0]).max() < 3 and V2[len(V):, 1].min() > 0
    flat = M.mesh_unfold(V2, F2, up=(0, 0, 1))
    assert flat["ok"] and edge_change(V2, F2, flat["uv"]) < 1e-9
    assert np.ptp(flat["uv"], axis=0) == pytest.approx([48 * 40 * math.sin(math.pi / 48), 40.0], rel=1e-9)
    again = M.mesh_cut_open(V2, F2)
    assert np.array_equal(again[1], F2)


def test_holes_stay_open_and_a_wide_cone_can_be_cut_to_its_hole():
    V, F = tube()
    c = V[F].mean(1)
    V2, F2 = M.mesh_cut_open(V, F[np.linalg.norm(c - [20, 0, 20], axis=1) > 6])
    flat = M.mesh_unfold(V2, F2)
    assert flat["ok"] and len(flat["summary"]["holes"]) == 1 and flat["summary"]["stretch_max"] < 1 + 1e-9
    V, F = tube(slope=2.0)                                              # half angle 63 degrees: its inner rim turns like a hole
    flat = M.mesh_unfold(V, F)
    assert flat["summary"]["stretch_max"] > 1.02 and "holes=True" in " ".join(flat["notes"])
    flat = M.mesh_unfold(*M.mesh_cut_open(V, F, holes=True))
    assert flat["summary"]["stretch_max"] < 1 + 1e-9 and flat["ok"]


def test_a_flat_that_lies_on_itself_is_told():
    # a surface that unrolls to a ring of 450 degrees: every triangle keeps its size, and a quarter of the flat is covered twice
    t = np.linspace(0, 2 * math.pi, 40001)
    lo, hi = 0.0, 1.2
    for _ in range(50):
        A = (lo + hi) / 2
        th = A * np.cos(2 * t)
        c = np.c_[np.cos(th) * np.cos(t), np.cos(th) * np.sin(t), np.sin(th)]
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
        lo, hi = (A, hi) if s[-1] < 2.5 * math.pi else (lo, A)
    ray = np.stack([np.interp(np.linspace(0, 0.999 * s[-1], 121), s, c[:, k]) for k in range(3)], 1)
    V = (ray[:, None] * np.linspace(10, 30, 9)[None, :, None]).reshape(-1, 3)
    F = grid_faces(120, 8)
    flat = M.mesh_unfold(V, F)
    assert not flat["flipped"].any() and flat["summary"]["stretch_max"] < 1.001
    assert not flat["ok"] and flat["summary"]["overlap_share"] == pytest.approx(0.4, abs=0.03)
    pic = M.mesh_unfold_raster(flat, 0.5)
    assert pic["overlap"].sum() / pic["mask"].sum() == pytest.approx(0.25, abs=0.02) and pic["notes"]


def test_what_a_mesh_can_not_show_is_told():
    V, F = cylinder(arc=340, nu=12, nv=4)                               # 28 degrees across each facet
    r = M.mesh_unfold(V, F)
    assert r["summary"]["chord_shortening"] == pytest.approx(math.radians(340 / 12) ** 2 / 24, rel=0.02)
    assert "coarse" in " ".join(r["notes"])
    V, F = cylinder(r=30, arc=100, h=50, nu=52, nv=50)
    noisy = V + np.random.default_rng(3).normal(0, 0.05, V.shape)
    r = M.mesh_unfold(noisy, F)
    assert r["summary"]["noise_mm"] == pytest.approx(0.05, rel=0.1)
    assert any("scatter" in t and "read off the mesh" in t for t in r["notes"]) and not "coarse" in " ".join(r["notes"])
    assert not "scatter" in " ".join(M.mesh_unfold(noisy, F, noise_mm=0.0)["notes"])


def test_the_settings_that_the_ledger_probe_can_not_move():
    V, F = cap(half_deg=70, n=30)
    done = M.mesh_unfold(V, F)
    short = M.mesh_unfold(V, F, iters=1)
    assert short["rounds"] == 1 and not short["ok"] and "not settled" in " ".join(short["notes"])
    rough = M.mesh_unfold(V, F, tol=1e-2)
    assert rough["rounds"] < done["rounds"] and not np.allclose(rough["uv"], done["uv"], atol=1e-6)


def test_a_wound_up_strip_with_scatter_settles_without_any_setting():
    V, F = spiral_strip()
    r = M.mesh_unfold(V, F)
    assert r["ok"] and r["rounds"] < 700                                   # 1614 when a failed mix threw all steps away
    true = M.mesh_unfold(V, F, tol=1e-12, iters=20000)
    assert np.allclose(r["stretch_max"], true["stretch_max"], rtol=0, atol=2e-5)


def test_a_path_over_a_hole_or_past_the_edge():
    V, F = sheet(lambda u, v: np.c_[u, v, 0 * u], 10.0, 10.0, 10, 10)
    c = V[F].mean(1)
    flat = M.mesh_unfold(V, F[~((c[:, 0] > 4) & (c[:, 0] < 6) & (c[:, 1] > 4) & (c[:, 1] < 6))], up=(0, 1, 0))
    r = M.mesh_unfold_length(flat, [[1, 5.1], [9, 5.1], [12, 5.1]])
    assert r["length_mm"] == pytest.approx(7.0) and r["outside_mm"] == pytest.approx(4.0) and r["notes"]
    out = M.mesh_unfold_to_3d(flat, [[5.0, 5.0], [1e6, 0], [0, 0]])
    assert out["face"].tolist()[:2] == [-1, -1] and np.isnan(out["points"][:2]).all() and out["face"][2] >= 0
    d = M.mesh_unfold_to_flat(flat, [[12.0, 3.3, 4.0]])
    assert d["distance_mm"][0] == pytest.approx(math.hypot(2, 4)) and d["uv"][0] == pytest.approx([10, 3.3])


def test_refusals_say_what_to_do():
    V, F = cylinder()
    turned = F.copy()
    turned[7] = turned[7][::-1]
    with pytest.raises(ValueError, match="orient_consistent"):
        M.mesh_unfold(V, turned)
    assert M.mesh_unfold(V, meshrepair.orient_consistent(V, turned)[0])["ok"]
    with pytest.raises(ValueError, match="weld_vertices"):
        M.mesh_unfold(V[F].reshape(-1, 3), np.arange(3 * len(F)).reshape(-1, 3))
    assert M.mesh_unfold(*meshrepair.weld_vertices(V[F].reshape(-1, 3), np.arange(3 * len(F)).reshape(-1, 3)))["ok"]
    box = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1.0]]), np.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [0, 3, 2]])
    with pytest.raises(ValueError, match="closed"):
        M.mesh_unfold(*box)
    with pytest.raises(ValueError, match="closed"):
        M.mesh_cut_open(*box)
    with pytest.raises(ValueError, match="separate pieces"):            # one edge loop and the right Euler number, but two pieces
        M.mesh_unfold(np.r_[V, box[0] + 99], np.r_[F, box[1] + len(V)])
    with pytest.raises(ValueError, match="more than two faces"):
        M.mesh_unfold(np.r_[V, [[0, 0, 0]]], np.r_[F, [[F[60, 0], F[60, 2], len(V)]]])
    with pytest.raises(ValueError, match="no area"):
        M.mesh_unfold(np.r_[V[:1], V[1:2] * 0 + V[0], V[2:]], F)
    for bad in ({"iters": 0}, {"tol": 2}, {"noise_mm": -1}, {"up": (0, 0, 0)}):
        with pytest.raises(ValueError):
            M.mesh_unfold(V, F, **bad)
    with pytest.raises(ValueError, match="mesh_unfold"):
        M.mesh_unfold_to_3d({"uv": 1}, [[0, 0]])
    with pytest.raises(ValueError, match="up"):
        M.mesh_unfold(*cap(half_deg=20, n=20), up=(0, 0, 1))


def spiral_strip(turns=6, nu=900, nv=4, noise=0.05):
    """A long narrow strip wound up in a spiral, with scatter: the flat bends a little with every round, for hundreds of rounds."""
    V, F = sheet(lambda u, v: np.c_[(10 + 8 * u / u.max()) * np.cos(u), (10 + 8 * u / u.max()) * np.sin(u), v],
                 turns * 2 * math.pi, 8.0, nu, nv)
    return V + np.random.default_rng(1861).normal(0, noise, V.shape), F


def test_a_flat_still_moving_at_the_last_round_is_never_called_settled():
    V, F = spiral_strip()
    true = M.mesh_unfold(V, F, tol=1e-12, iters=20000)
    assert true["ok"]
    size = np.ptp(true["uv"][:, 0])

    def off(r):
        a, b = (x["uv"] @ [1, 1j] for x in (true, r))
        a, b = a - a.mean(), b - b.mean()
        return min(np.abs(a - c * np.vdot(c, a) / abs(np.vdot(c, a))).max() for c in (b, b.conj())) / size

    short = M.mesh_unfold(V, F, iters=200)
    assert short["rounds"] == 200 and off(short) > 5e-4                    # visibly not there yet
    assert not short["ok"] and "not settled after 200 rounds" in " ".join(short["notes"])


def box_plate(w, h, nu=1, nv=1):
    return sheet(lambda u, v: np.c_[u, v, 0 * u], w, h, nu, nv)


@pytest.mark.parametrize("height", [1e-3, 1e-4, 2e-5])
@pytest.mark.parametrize("length", [1000.0, 400.0])
def test_a_mark_on_a_long_thin_triangle_stays_where_it_is(height, length):
    V = np.array([[0, 0, 0], [length, 0, 0], [length, height, 0]]) @ np.array([[0.6, 0.8, 0], [-0.8, 0.6, 0], [0, 0, 1]])
    flat = M.mesh_unfold(V, [[0, 1, 2]])
    w = np.array([[0.25, 0.25, 0.5], [0.125, 0.25, 0.625], [0.5, 0.5, 0], [1, 0, 0]])
    there = M.mesh_unfold_to_flat(flat, w @ V)
    assert np.abs(there["uv"] - w @ flat["uv"]).max() < 1e-6 and there["distance_mm"].max() < 1e-9
    off = M.mesh_unfold_to_flat(flat, w[:1] @ V + [0, 0, 3.0])                 # above it, and past its end
    assert off["distance_mm"][0] == pytest.approx(3) and np.abs(off["uv"] - w[:1] @ flat["uv"]).max() < 1e-6
    assert M.mesh_unfold_to_flat(flat, V[:1] - (V[1:2] - V[:1]) / length * 7)["distance_mm"][0] == pytest.approx(7)


@pytest.mark.parametrize("w, h, p", [(10.25, 4.25, 1.0), (20.0, 0.4, 1.0), (7.3, 7.3, 2.0), (0.3, 0.2, 1.0)])
@pytest.mark.parametrize("side", ["front", "back"])
def test_pixels_partly_on_the_part_keep_their_area(w, h, p, side):
    V, F = box_plate(w, h, 3, 2)
    flat = M.mesh_unfold(V, F, up=(0, 1, 0))
    pic = M.mesh_unfold_raster(flat, p, side=side, values=np.arange(len(F)))
    x, y = pic["x_mm"], pic["y_mm"]
    cover = [np.clip(np.minimum(m, c + p / 2) - np.maximum(0, c - p / 2), 0, None) for m, c in ((h, y), (w, x))]
    assert pic["px_area_mm2"] == pytest.approx(cover[0][:, None] * cover[1], abs=1e-9)
    assert pic["mask"].all() and np.isfinite(pic["points"]).all() and (pic["face"] >= 0).all()
    assert np.abs(pic["points"][..., 0] - x).max() <= p / 2 + 1e-9 and np.abs(pic["points"][..., 1] - y[:, None]).max() <= p / 2 + 1e-9


@pytest.mark.parametrize("mesh", [cap(half_deg=50, n=24), cylinder(arc=130, nu=9, nv=3)])
def test_the_area_of_the_picture_is_that_of_the_mesh(mesh):
    V, F = mesh
    area = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1).sum()
    flat = M.mesh_unfold(V, F)
    for p in (0.3, 3.0, 17.0):
        pic = M.mesh_unfold_raster(flat, p)
        assert pic["px_area_mm2"].sum() == pytest.approx(area, rel=1e-9) and not pic["px_area_mm2"][~pic["mask"]].any()


@pytest.mark.parametrize("turns, tilt", [(12, 25), (15, 20)])
def test_a_place_on_an_edge_under_a_second_sheet_is_told(turns, tilt):
    a = math.radians(tilt)                                                   # zigzag rays: the flat goes round more than once
    k = np.arange(turns)
    ray = np.c_[np.cos(k * math.pi / 6) * math.cos(a), np.sin(k * math.pi / 6) * math.cos(a), (-1.0) ** k * math.sin(a)]
    V, F = (ray[:, None] * np.array([10.0, 20, 30])[None, :, None]).reshape(-1, 3), grid_faces(turns - 1, 2)
    flat = M.mesh_unfold(V, F)
    uv = flat["uv"]
    mid = 0.5 * (uv[F] + uv[np.roll(F, -1, axis=1)]).reshape(-1, 2)
    e1, e2 = uv[F[:, 1]] - uv[F[:, 0]], uv[F[:, 2]] - uv[F[:, 0]]
    d, det = mid[:, None] - uv[F[:, 0]], e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    b, c = (d[..., 0] * e2[:, 1] - d[..., 1] * e2[:, 0]) / det, (e1[:, 0] * d[..., 1] - e1[:, 1] * d[..., 0]) / det
    w = np.stack([1 - b - c, b, c], 2)
    two = np.array([np.linalg.norm(np.ptp(np.einsum("ij,ijk->ik", q[s], V[F[s]]), axis=0)) > 1e-3 for q, s in zip(w, w.min(2) > -1e-9)])
    assert 0 < two.sum() < len(two) and np.array_equal(M.mesh_unfold_to_3d(flat, mid)["overlap"], two)
    plain = M.mesh_unfold(*cylinder())
    assert not M.mesh_unfold_to_3d(plain, plain["uv"])["overlap"].any()        # corners and edges of a flat with one sheet


@pytest.mark.parametrize("n", [4, 6])
def test_values_of_a_mesh_with_as_many_vertices_as_faces(n):
    t = np.arange(n) * 2 * math.pi / n                                      # a flat ring: 2 n vertices and 2 n faces
    V = np.r_[np.c_[5 * np.cos(t), 5 * np.sin(t), 0 * t], np.c_[2 * np.cos(t), 2 * np.sin(t), 0 * t]]
    i, j = np.arange(n), (np.arange(n) + 1) % n
    F = np.r_[np.c_[i, j, n + j], np.c_[i, n + j, n + i]]
    flat, values = M.mesh_unfold(V, F), 10.0 * np.arange(2 * n) + 10
    face = M.mesh_unfold_raster(flat, 0.2, values=values, values_per="face")
    assert np.array_equal(face["image"][face["mask"]], values[face["face"][face["mask"]]]) and not [t for t in face["notes"] if "values" in t]
    corner = M.mesh_unfold_raster(flat, 0.2, values=V[:, 0], values_per="vertex")
    assert corner["image"][corner["mask"]] == pytest.approx(corner["points"][corner["mask"]][:, 0], abs=1e-9)
    unsaid = M.mesh_unfold_raster(flat, 0.2, values=V[:, 0])
    assert "values_per" in " ".join(unsaid["notes"]) and np.array_equal(unsaid["image"], corner["image"])
    for bad in ({"values_per": "row"}, {"values_per": "face", "values": np.ones(3)}):
        with pytest.raises(ValueError, match="values"):
            M.mesh_unfold_raster(flat, 0.2, **{"values": values, **bad})


@pytest.mark.parametrize("nu, face, at", [(8, 1, (0.98, 0.01, 0.01)), (8, 5, (0.98, 0.01, 0.01)), (14, 79, (0.05, 0.9, 0.05))])
def test_the_cut_goes_through_the_point_asked_for(nu, face, at):
    V, F = tube(nu=nu, nv=3, h=15.0)
    p = np.array(at) @ V[F[face]]                                            # a vertex hidden inside one face: only 3 ways lead to it
    a, b, c = F[face]
    V, F = np.r_[V, [p]], np.r_[np.delete(F, face, axis=0), [[a, b, len(V)], [b, c, len(V)], [c, a, len(V)]]]
    V2, F2 = M.mesh_cut_open(V, F, near=p)
    assert np.all(V2 == p, axis=1).sum() == 2 and np.array_equal(V2[F2], V[F])
    assert M.mesh_unfold(V2, F2)["ok"]


def test_a_point_without_a_cut_through_it_gives_the_next_one_and_says_so():
    nu, nv = 24, 12
    V, F = tube(nu=nu, nv=nv)
    i, j = np.meshgrid(np.arange(nu), np.arange(nv), indexing="ij")          # a tongue, two cells wide, that ends in a hole
    gone = ((i >= 3) & (i < 11) & (j >= 2) & (j < 10) & ~((i >= 6) & (i < 8) & (j < 8))).ravel()
    F = F[~np.r_[gone, gone]]
    tip, foot = V[7 * (nv + 1) + 7], V[7 * (nv + 1) + 2]
    with pytest.warns(RuntimeWarning, match="nearest to near"):
        V2, F2 = M.mesh_cut_open(V, F, near=tip)
    assert np.array_equal(V2[F2], V[F]) and M.mesh_unfold(V2, F2)["ok"]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        V2, F2 = M.mesh_cut_open(V, F, near=foot + [0, 0, -20])
        M.mesh_cut_open(V, F, near=V[15 * (nv + 1) + 5])


@pytest.mark.parametrize("nu, h", [(12, 12.0), (30, 3.0)])
@pytest.mark.parametrize("near", [None, (0.0, 20.0, 1.0)])
def test_a_ring_of_one_row_of_faces_is_cut_across_one_edge(nu, h, near):
    V, F = tube(nu=nu, nv=1, h=h)
    V2, F2 = M.mesh_cut_open(V, F, near=near)
    assert len(V2) == len(V) + 2
    flat = M.mesh_unfold(V2, F2, up=(0, 0, 1))
    assert np.ptp(flat["uv"], axis=0) == pytest.approx([nu * 40 * math.sin(math.pi / nu), h], rel=1e-9)
    if near:
        assert np.linalg.norm(V2[len(V):, :2] - [0, 20], axis=1).max() < 20 * 2 * math.pi / nu


@pytest.mark.parametrize("across, noise", [(1, 0.07), (2, 0.05)])
def test_a_strip_too_narrow_to_read_its_scatter_says_so(across, noise):
    V, F = box_plate(60.0, across, 60, across)
    r = M.mesh_unfold(V + np.random.default_rng(9).normal(0, noise, V.shape), F)
    assert r["summary"]["noise_mm"] is None and r["summary"]["noise_lengthening"] is None
    assert "pass noise_mm" in " ".join(r["notes"])
    told = M.mesh_unfold(V, F, noise_mm=noise)
    assert told["summary"]["noise_lengthening"] == pytest.approx(2 * noise ** 2, rel=0.3) and "pass noise_mm" not in " ".join(told["notes"])


@pytest.mark.parametrize("nu", [16, 48])
def test_a_moebius_strip_gets_advice_that_works(nu):
    t = np.arange(nu) * 2 * math.pi / nu
    s = np.array([-3.0, 0, 3])
    V = np.stack([(20 + s * np.cos(t[:, None] / 2)) * np.cos(t[:, None]), (20 + s * np.cos(t[:, None] / 2)) * np.sin(t[:, None]),
                  s * np.sin(t[:, None] / 2)], 2).reshape(-1, 3)
    F = grid_faces(nu, 2)
    last = F >= 3 * nu
    F[last] = 2 - (F[last] - 3 * nu)                                       # the end is joined upside down
    for op in (M.mesh_unfold, M.mesh_cut_open):
        for faces in (F, meshrepair.orient_consistent(V, F)[0]):
            with pytest.raises(ValueError, match="only one side"):
                op(V, faces)
    keep = np.ones(len(F), bool)
    keep[[0, 1, 2 * nu, 2 * nu + 1]] = False
    F = meshrepair.orient_consistent(V, F[keep])[0]                           # what it says: a row of faces from edge to edge left out
    assert M.mesh_unfold(V, F)["rounds"] >= 1

@pytest.mark.parametrize("w, h, side", [(16.9, 0.34, "back"), (11.3, 5.3, "front"), (0.4, 9.2, "front")])
def test_a_pixel_at_the_edge_keeps_its_place_on_the_way_back(w, h, side):
    flat = M.mesh_unfold(*box_plate(w, h, 2, 1), up=(0, 1, 0))
    pic = M.mesh_unfold_raster(flat, 1.0, side=side)
    rc = np.argwhere(pic["mask"])
    middle = np.c_[pic["x_mm"][rc[:, 1]], pic["y_mm"][rc[:, 0]], 0 * rc[:, 0]]
    nearest = np.clip(middle, 0, [w, h, 0])
    assert pic["points"][pic["mask"]] == pytest.approx(nearest, abs=1e-9)
    back = M.mesh_unfold_to_3d(flat, rc, grid=pic)
    assert (back["face"] >= 0).all() and back["points"] == pytest.approx(nearest, abs=1e-9)
    ends = rc[[0, -1]]
    r = M.mesh_unfold_length(flat, ends, grid=pic)
    assert r["length_mm"] == pytest.approx(np.linalg.norm(nearest[-1] - nearest[0]), rel=1e-6) and r["outside_mm"] < 1e-6
    assert (M.mesh_unfold_to_3d(flat, rc[:1] - [3, 0], grid=pic)["face"] == -1).all()


@pytest.mark.parametrize("nu, h", [(14, 8.6), (17, 15.1)])
def test_a_point_on_an_ear_of_the_rim_does_not_stop_the_cut(nu, h):
    V, F = tube(nu=nu, nv=2, h=h)
    tip = 0.5 * (V[0] + V[3]) - [0, 0, h / 4]
    F = np.r_[F, [[3, 0, len(V)]]]
    V = np.r_[V, [tip]]
    with pytest.warns(RuntimeWarning, match="nearest to near"):
        V2, F2 = M.mesh_cut_open(V, F, near=tip)
    assert len(V2) == len(V) + 3 and np.array_equal(V2[F2], V[F]) and M.mesh_unfold(V2, F2)["ok"]


@pytest.mark.parametrize("wide", [12 + 2.4e-7, 7 + 3e-8])
def test_a_sliver_of_a_pixel_counts(wide):
    pic = M.mesh_unfold_raster(M.mesh_unfold(*box_plate(wide, 5.2), up=(0, 1, 0)), 1.0)
    assert pic["mask"].shape == (6, int(wide) + 1) and pic["mask"].all()
    assert pic["px_area_mm2"].sum() == pytest.approx(wide * 5.2, rel=1e-12)


@pytest.mark.parametrize("first, kind", [(2 ** 53, np.int64), (2 ** 63 + 5, np.uint64)])
def test_large_face_numbers_come_back_whole(first, kind):
    flat = M.mesh_unfold(*box_plate(6.0, 4.0), up=(0, 1, 0))
    ids = np.array([first, first + 1], kind)
    pic = M.mesh_unfold_raster(flat, 0.5, values=ids, values_per="face")
    assert pic["image"].dtype == kind and np.array_equal(pic["image"], ids[pic["face"]])


@pytest.mark.parametrize("lift", [2e-5, 6e-5])
def test_two_sheets_very_close_together_are_two_places(lift):
    t = np.linspace(0, 2 * math.pi * 1.2, 90)                                 # 1.2 turns of a ring that climbs by a hair
    r = np.array([10.0, 20])
    V = np.stack([np.outer(np.cos(t), r), np.outer(np.sin(t), r), np.outer(t, r * 0 + lift / 2 / math.pi)], 2).reshape(-1, 3)
    F = grid_faces(89, 1)
    flat = M.mesh_unfold(V, F)
    assert not flat["ok"] and M.mesh_unfold_to_3d(flat, flat["uv"][F[4]].mean(0))["overlap"][0]
    assert not M.mesh_unfold_to_3d(flat, flat["uv"][F[44]].mean(0))["overlap"][0]
