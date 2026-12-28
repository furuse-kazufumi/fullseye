"""Unfolding a mesh flat (R097 part 3): surfaces that unroll keep every length; a sphere is stretched and says so."""
import math

import numpy as np
import pytest

from meshunfold import mesh_unfold, mesh_unfold_raster, mesh_unfold_to_3d, mesh_unfold_to_flat


def grid_faces(nu, nv):
    F = []
    for i in range(nu):
        for j in range(nv):
            a = i * (nv + 1) + j
            b, c, d = a + nv + 1, a + nv + 2, a + 1
            F += [(a, b, c), (a, c, d)]
    return np.array(F)


def cylinder(R=30.0, H=40.0, arc_deg=200.0, nu=30, nv=8):
    ph = np.radians(np.linspace(-arc_deg / 2, arc_deg / 2, nu + 1))
    P, Z = np.meshgrid(ph, np.linspace(0, H, nv + 1), indexing="ij")
    return np.column_stack([R * np.cos(P.ravel()), R * np.sin(P.ravel()), Z.ravel()]), grid_faces(nu, nv)


def cone(R0=20.0, R1=35.0, H=40.0, arc_deg=200.0, nu=30, nv=8):
    ph = np.radians(np.linspace(-arc_deg / 2, arc_deg / 2, nu + 1))
    P, T = np.meshgrid(ph, np.linspace(0, 1, nv + 1), indexing="ij")
    r = R0 + (R1 - R0) * T
    return np.column_stack([(r * np.cos(P)).ravel(), (r * np.sin(P)).ravel(), (H * T).ravel()]), grid_faces(nu, nv)


def edge_change(V, F, uv):
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    return np.max(np.abs(np.linalg.norm(uv[e[:, 0]] - uv[e[:, 1]], axis=1) /
                         np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1) - 1))


@pytest.mark.parametrize("make", [cylinder, cone])
def test_unrolling_surfaces_keep_lengths(make):
    V, F = make()
    r = mesh_unfold(V, F, iters=400)
    assert edge_change(V, F, r["uv"]) < 1e-4
    assert abs(r["summary"]["stretch_max"] - 1) < 1e-4 and abs(r["summary"]["stretch_min"] - 1) < 1e-4
    assert not r["flipped"].any() and not r["notes"]


def test_sphere_is_stretched_and_says_so():
    s = math.sin(math.radians(50)) / math.sqrt(2)
    g = np.linspace(-s, s, 25)
    X, Y = np.meshgrid(g, g, indexing="ij")
    V = 30 * np.column_stack([X.ravel(), Y.ravel(), np.sqrt(1 - X.ravel() ** 2 - Y.ravel() ** 2)])
    r = mesh_unfold(V, grid_faces(24, 24), iters=400)
    assert r["summary"]["stretch_max"] > 1.02 and r["summary"]["stretch_min"] < 0.99
    assert any("does not unroll" in t for t in r["notes"])
    # stretched most at the rim, least at the middle
    cen = np.mean(V[grid_faces(24, 24)], axis=1)
    mid = np.argmin(np.hypot(cen[:, 0], cen[:, 1]))
    assert r["stretch_max"][mid] < np.max(r["stretch_max"])


def test_both_ways_and_raster():
    V, F = cylinder()
    r = mesh_unfold(V, F, iters=400)
    rng = np.random.default_rng(0)
    fi = rng.integers(0, len(F), 50)
    w = rng.dirichlet([1, 1, 1], 50)
    P = np.einsum("kj,kjd->kd", w, V[F[fi]])
    uv, face, dist = mesh_unfold_to_flat(r, P)
    assert np.all(dist < 1e-9)
    back, tri = mesh_unfold_to_3d(r, uv)
    assert np.allclose(back, P, atol=1e-9)
    out, tri = mesh_unfold_to_3d(r, [[1e6, 1e6]])
    assert tri[0] == -1 and np.all(np.isnan(out))
    ras = mesh_unfold_raster(r, 1.0)
    inside = ras["face"] >= 0
    assert inside.mean() > 0.9
    # every pixel inside lies on the cylinder
    pts = ras["points"][inside]
    assert np.allclose(np.hypot(pts[:, 0], pts[:, 1]), 30.0, atol=0.2)


def test_refusals():
    V, F = cylinder(arc_deg=360, nu=30)
    n = 30 * 9
    with pytest.raises(ValueError, match="boundaries"):
        mesh_unfold(V[:n], F % n)                      # a tube: two rims
    with pytest.raises(ValueError):
        mesh_unfold(V, F + len(V))
    bad = V.copy()
    bad[1] = bad[0]
    with pytest.raises(ValueError):
        mesh_unfold(bad, F)
    with pytest.raises(ValueError):
        mesh_unfold_to_3d({"uv": 1}, [[0, 0]])


def test_what_the_mesh_can_not_show_is_noted():
    V, F = cylinder(arc_deg=340, nu=12, nv=4)
    r = mesh_unfold(V, F, iters=400)
    assert r["summary"]["chord_shortening_max"] > 0.009
    assert any("finer mesh" in t for t in r["notes"])
    V, F = cylinder(R=10.0, arc_deg=90, nu=40, nv=10)
    r = mesh_unfold(V, F, iters=400, noise_mm=0.05)
    assert r["summary"]["noise_lengthening"] > 0.01
    assert any("noise" in t for t in r["notes"])
    r = mesh_unfold(V, F, iters=400, noise_mm=0.0)
    assert not r["notes"]
