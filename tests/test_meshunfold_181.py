"""Unfolding a mesh flat: surfaces that unroll keep every length, others say where they are stretched, and what is measured in the
flat picture comes out right on the part."""
import math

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
