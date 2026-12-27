"""softmesh / softbody against closed formulas."""
import numpy as np
import pytest

import softbody as S
import softmesh as M
import tacdome


def near(axis, value):
    return lambda X: np.abs(X[:, axis] - value) < 1e-7


def rubber(poisson=0.5, young=3.0, **k):
    return S.soft_material("neo_hookean", young_mpa=young, poisson=poisson, source="test", **k)


BOX = M.soft_box_mesh((20, 20, 20), (1, 1, 1))["surface"]
SLIDE = [dict(where=near(a, 0), move_mm=[0 if i == a else None for i in range(3)]) for a in range(3)]


def cylinder(radius=10.0, height=20.0, n=96):
    t = np.arange(n) * 2 * np.pi / n
    x, y = radius * np.cos(t), radius * np.sin(t)
    V = np.r_[np.c_[x, y, 0 * t], np.c_[x, y, 0 * t + height], [[0, 0, 0], [0, 0, height]]]
    i = np.arange(n)
    j = (i + 1) % n
    F = np.r_[np.c_[i, j, n + j], np.c_[i, n + j, n + i], np.c_[0 * i + 2 * n, j, i], np.c_[0 * i + 2 * n + 1, n + i, n + j]]
    return V, F


@pytest.fixture(scope="module")
def cube():
    return M.soft_solid_mesh(BOX, 6.0)


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_solid_mesh_fills_the_surface(seed):
    q = M.soft_solid_mesh(BOX, 4.0, seed=seed)["quality"]
    assert q["volume_mm3"] == pytest.approx(8000.0, rel=1e-9)
    assert q["surface_closed"] and q["n_inverted"] == 0 and q["min_dihedral_deg"] >= 5
    q = M.soft_solid_mesh(cylinder(), 4.0, seed=seed)["quality"]
    assert abs(q["volume_error"]) < 0.003 < abs(q["volume_error_straight"])


def test_solid_mesh_is_repeatable_and_shares_faces_once():
    a, b = M.soft_solid_mesh(cylinder(), 5.0), M.soft_solid_mesh(cylinder(), 5.0)
    assert np.array_equal(a["tets"], b["tets"]) and np.array_equal(a["nodes"], b["nodes"])
    F = a["tets"][:, M._TET_FACES].reshape(-1, 3)
    r = F.argmin(axis=1)
    F = np.stack([F[np.arange(len(F)), (r + i) % 3] for i in range(3)], axis=1)
    assert len(np.unique(F, axis=0)) == len(F)          # a triangle never belongs to two tetrahedra on the same side


def test_solid_mesh_accepts_an_inward_surface_and_refuses_others():
    V, F = BOX
    assert M.soft_solid_mesh((V, F[:, ::-1]), 8.0)["quality"]["volume_mm3"] == pytest.approx(8000.0, rel=1e-9)
    with pytest.raises(ValueError, match="open"):
        M.soft_solid_mesh((V, F[1:]), 5.0)
    with pytest.raises(ValueError, match="same way"):
        M.soft_solid_mesh((V, np.r_[F[:1, ::-1], F[1:]]), 5.0)
    with pytest.raises(ValueError, match="coarse"):
        M.soft_solid_mesh((V, F), 60.0)
    with pytest.raises(ValueError, match="limit"):
        M.soft_solid_mesh((V, F), 0.2)


@pytest.mark.parametrize("kind", ["linear", "neo_hookean", "mooney_rivlin"])
def test_matrix_is_the_derivative_of_the_force(kind):
    k = dict(c1_mpa=0.2, c2_mpa=0.05) if kind == "mooney_rivlin" else dict(young_mpa=1.0)
    B = S._Body(M.soft_box_mesh((1, 1, 1), (1, 1, 1)), S.soft_material(kind, poisson=0.45, source="test", **k))
    rng = np.random.default_rng(0)
    z, d = 0.02 * rng.normal(size=B.nd), rng.normal(size=B.nd)
    _, data, _ = B.evaluate(z)
    fd = (B.evaluate(z + 1e-6 * d, False)[0] - B.evaluate(z - 1e-6 * d, False)[0]) / 2e-6
    A = B.matrix(data)
    assert np.abs(A @ d - fd).max() < 1e-8 * np.abs(fd).max()
    assert abs(A - A.T).max() < 1e-14


@pytest.mark.parametrize("stretch", [0.7, 1.5])
def test_uniaxial_rubber_matches_the_exact_force(cube, stretch):
    top = [dict(where=near(2, 20), move_mm=(None, None, 20 * (stretch - 1)))]
    r = S.soft_equilibrium(cube, rubber(), SLIDE + top, steps=2)
    exact = -tacdome.neohookean_cylinder_exact(1 - stretch, mu=1.0, area=400.0)["F"] if stretch < 1 else 400 * (stretch - stretch ** -2)
    assert r["reactions_n"][3, 2] == pytest.approx(exact, rel=1e-8)
    assert r["force_imbalance_n"] < 1e-6 and r["stable"]
    assert r["volume_ratio"] == pytest.approx((1, 1, 1), abs=1e-7)
    m = S.soft_material("mooney_rivlin", c1_mpa=0.4, c2_mpa=0.1, poisson=0.5, source="test")
    r = S.soft_equilibrium(cube, m, SLIDE + top, steps=2)
    assert r["reactions_n"][3, 2] == pytest.approx(800 * (stretch - stretch ** -2) * (0.4 + 0.1 / stretch), rel=1e-8)


@pytest.mark.parametrize("nu", [0.0, 0.3, 0.4999, 0.5])
def test_pure_bending_is_exact_without_locking(nu):
    m, k = M.soft_solid_mesh(M.soft_box_mesh((40, 10, 10), (1, 1, 1))["surface"], 6.0), 1e-4

    def exact(X):
        x, y, z = X[:, 0], X[:, 1] - 5, X[:, 2] - 5
        return np.column_stack([k * x * z, -nu * k * y * z, -k * x * x / 2 - nu * k * (z * z - y * y) / 2])

    def pull(P, n):
        return np.column_stack([k * (P[:, 2] - 5), 0 * n[:, 0], 0 * n[:, 0]]) * n[:, :1]

    mat = S.soft_material("linear", young_mpa=1.0, poisson=nu, source="test")
    r = S.soft_equilibrium(m, mat, [dict(where=near(0, 0), move_mm=exact)], [dict(where=near(0, 40), traction_mpa=pull)])
    e = exact(m["nodes"])
    assert np.abs(r["displacement_mm"] - e).max() < 1e-7 * np.abs(e).max()


def test_hanging_bar_carries_its_weight():
    m = M.soft_box_mesh((5, 5, 100), (1, 1, 8))
    mat = S.soft_material("linear", young_mpa=1.0, poisson=0.0, density_kg_m3=1000.0, source="test")
    r = S.soft_equilibrium(m, mat, [dict(where=near(2, 100), move_mm=(0, 0, 0))], gravity_mm_s2=(0, 0, -9806.65))
    assert -r["displacement_mm"][:, 2].min() == pytest.approx(9.80665e-6 * 100 ** 2 / 2, rel=1e-8)
    assert r["reactions_n"][0, 2] == pytest.approx(9.80665e-6 * 2500, rel=1e-8)


def test_buckling_column_is_refused():
    m = M.soft_box_mesh((5, 5, 100), (1, 1, 14))
    euler = np.pi ** 2 * 625 / 12 / (4 * 100 ** 2)
    foot = [dict(where=near(2, 0), move_mm=(0, 0, 0))]
    ok = S.soft_equilibrium(m, rubber(0.0, 1.0), foot, [dict(where=near(2, 100), force_n=(0, 0, -0.95 * euler))])
    assert ok["stable"]
    with pytest.raises(ValueError, match="unstable"):
        S.soft_equilibrium(m, rubber(0.0, 1.0), foot, [dict(where=near(2, 100), force_n=(0, 0, -1.05 * euler))])


def test_refusals():
    m = M.soft_box_mesh((10, 10, 10), (2, 2, 2))
    with pytest.raises(ValueError, match="source"):
        S.soft_material("linear", young_mpa=1, poisson=0.3, source=" ")
    with pytest.raises(ValueError, match="Pa"):
        rubber(young=1e6)
    with pytest.raises(ValueError, match="poisson"):
        S.soft_material("neo_hookean", young_mpa=1, source="test")
    with pytest.raises(ValueError, match="slide in x|slide in y|turn about z"):
        S.soft_equilibrium(m, rubber(), [dict(where=near(2, 0), move_mm=(None, None, 0))])
    with pytest.raises(ValueError, match="density"):
        S.soft_equilibrium(m, rubber(), [dict(where=near(2, 0), move_mm=(0, 0, 0))], gravity_mm_s2=(0, 0, -9806.65))
    ends = [dict(where=near(2, 0), move_mm=(0, 0, 0)), dict(where=near(2, 10), move_mm=(0, 0, -2))]
    with pytest.raises(ValueError, match="neo_hookean"):
        S.soft_equilibrium(m, S.soft_material("linear", young_mpa=1, poisson=0.3, source="test"), ends)
    ends[1]["move_mm"] = (0, 0, -9.9)
    with pytest.raises(ValueError, match="no equilibrium|unstable"):
        S.soft_equilibrium(m, rubber(), ends)
