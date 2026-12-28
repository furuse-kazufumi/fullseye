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


# --- contact -----------------------------------------------------------------
TABLE = dict(shape="plane", point_mm=(0, 0, 0), normal=(0, 0, 1))


@pytest.mark.parametrize("shape", ["plane", "sphere", "cylinder"])
@pytest.mark.parametrize("slide", [0.01, 0.4])
def test_contact_matrix_is_the_derivative_of_its_force(shape, slide):
    import softcontact
    B = S._Body(M.soft_box_mesh((10, 10, 10), (2, 2, 2)), rubber())
    spec = {"plane": dict(TABLE, point_mm=(0, 0, 0.3)), "sphere": dict(shape=shape, point_mm=(5, 5, -20), radius_mm=20.4),
            "cylinder": dict(shape=shape, point_mm=(5, 5, -20), axis=(0, 1, 0), radius_mm=20.4)}[shape]
    c = softcontact._Contact(B, dict(spec, friction=0.3, move=[dict(by_mm=(0.2, 0.1, 0))]), 0)
    c.begin(np.zeros((B.n, 3)), 0.0)
    rng = np.random.default_rng(1)
    c.p = (B.X[:B.nc, 2] < 1e-9) * (0.1 + rng.random(B.nc))
    u = 0.003 * rng.normal(size=(B.n, 3)) + [0.2 - slide, 0.1, 0]
    d = rng.normal(size=(B.n, 3))
    _, K = c.evaluate(u, 1.0)
    assert c.active.any() and (slide < 0.1 or c.slip.any())
    fd = -(c.evaluate(u + 1e-7 * d, 1.0)[0] - c.evaluate(u - 1e-7 * d, 1.0)[0]) / 2e-7
    assert np.abs(K @ d.ravel() - fd).max() < 1e-6 * np.abs(fd).max()


def test_block_starts_to_slide_at_the_friction_angle():
    m = M.soft_box_mesh((10, 10, 10), (2, 2, 2))
    mat, g = rubber(0.5, 1.0, density_kg_m3=1000.0), 9806.65

    def on_slope(deg):
        a = np.radians(deg)
        return S.soft_equilibrium(m, mat, contacts=[dict(TABLE, friction=0.4)], gravity_mm_s2=(g * np.sin(a), 0, -g * np.cos(a)))["contacts"][0]

    c = on_slope(21.7)                                   # atan 0.4 = 21.80 degrees
    assert -c["along_n"][0] / c["normal_n"] == pytest.approx(np.tan(np.radians(21.7)), rel=1e-5)
    assert c["normal_n"] == pytest.approx(9.80665e-3 * np.cos(np.radians(21.7)), rel=1e-5)
    assert c["cone_excess"] < 1e-5 and 0 <= c["penetration_mm"] < 1e-3
    with pytest.raises(ValueError, match="do not hold"):
        on_slope(21.9)


def test_smooth_plate_gives_the_uniaxial_force():
    m = M.soft_box_mesh((10, 10, 10), (2, 2, 2))
    r = S.soft_equilibrium(m, rubber(), SLIDE[:2] + [dict(where=near(2, 0), move_mm=(None, None, 0))],
                           contacts=[dict(shape="plane", point_mm=(0, 0, 10), normal=(0, 0, -1), friction=0, move=[dict(by_mm=(0, 0, -2))])], steps=2)
    c = r["contacts"][0]
    assert c["normal_n"] == pytest.approx(tacdome.neohookean_cylinder_exact(0.2, mu=1.0, area=100.0)["F"], rel=1e-5)
    assert c["area_mm2"] == pytest.approx(125.0, rel=1e-5) and c["area_uncertainty_mm2"] == 0
    assert np.ptp(c["pressure_mpa"]) < 1e-4 * c["max_pressure_mpa"] and c["penetration_mm"] < 1e-5


def test_grip_needs_weight_over_twice_the_friction():
    from softgrip import soft_grip
    m = M.soft_box_mesh((10, 10, 10), (2, 2, 2))
    mat = rubber(0.45, 0.05, density_kg_m3=2000.0)
    r = soft_grip(m, mat, squeeze_mm=0.5, friction=0.5, steps=2)
    assert r["holds"] and r["safety"] > 1
    assert r["min_force_n"] == pytest.approx(2e-6 * 1000 * 9.80665 / (2 * 0.5), rel=1e-9)
    s = r["min_squeeze_mm"]
    assert 0 < s < 0.5
    assert soft_grip(m, mat, squeeze_mm=1.1 * s, friction=0.5, steps=2)["holds"]
    loose = soft_grip(m, mat, squeeze_mm=0.9 * s, friction=0.5, steps=2)
    assert not loose["holds"] and "slips" in loose["reason"] and loose["safety"] < 1


def test_contact_and_grip_refusals():
    from softgrip import soft_grip
    m = M.soft_box_mesh((10, 10, 10), (1, 1, 1))
    with pytest.raises(ValueError, match="friction is required"):
        S.soft_equilibrium(m, rubber(), contacts=[TABLE])
    with pytest.raises(ValueError, match="unknown"):
        S.soft_equilibrium(m, rubber(), contacts=[dict(TABLE, friction=0, radius=3)])
    with pytest.raises(ValueError, match="density"):
        soft_grip(m, rubber(), squeeze_mm=1, friction=0.5)
    with pytest.raises(ValueError, match="level"):
        soft_grip(m, rubber(density_kg_m3=1000.0), squeeze_mm=1, friction=0.5, axis=(0, 0, 1))


def test_refined_mesh_is_finer_where_asked():
    m = M.soft_solid_mesh(BOX, 5.0, refine=[dict(center_mm=(0, 10, 10), radius_mm=3, edge_mm=1.2)])
    X = m["nodes"]
    d = np.linalg.norm(X - [0, 10, 10], axis=1)
    assert m["quality"]["volume_mm3"] == pytest.approx(8000.0, rel=1e-9) and m["quality"]["min_dihedral_deg"] >= 5
    assert (d < 3).sum() > 20 and len(X) < 1500


@pytest.mark.parametrize("edge, fine, seed", [(5.0, 2.2, 0), (4.0, 1.8, 0), (4.0, 1.8, 5)])
def test_no_inner_point_makes_a_dent_in_the_skin(edge, fine, seed):
    """These three balls had one or two outside corners 0.6-0.8 mm below the surface; closedness and volume did not show it."""
    s = M.soft_box_mesh((2, 2, 2), (12, 12, 12))["surface"]
    used, F = np.unique(s[1], return_inverse=True)
    V = np.tan((s[0][used] - 1.0) * np.pi / 4)
    V = 15.0 * V / np.linalg.norm(V, axis=1, keepdims=True)
    m = M.soft_solid_mesh((V, F.reshape(-1, 3)), edge, refine=[dict(center_mm=(x, 0, 0), radius_mm=8, edge_mm=fine) for x in (-15, 15)], seed=seed)
    r = np.linalg.norm(m["nodes"][np.unique(m["surface"][1])], axis=1)
    assert r.min() > 14.9                                # the facets of the input reach 14.9


def test_coarse_cylinder_is_tried_again_when_the_first_spread_loses_volume():
    t = np.arange(256) * 2 * np.pi / 256
    c, i = np.c_[5 * np.cos(t), 5 * np.sin(t)], np.arange(256)
    j = (i + 1) % 256
    V = np.r_[np.c_[c, 0 * t], np.c_[c, 0 * t + 10], [[0, 0, 0], [0, 0, 10]]]
    F = np.r_[np.c_[i, j, 256 + j], np.c_[i, 256 + j, 256 + i], np.c_[0 * i + 512, j, i], np.c_[0 * i + 513, 256 + i, 256 + j]]
    q = M.soft_solid_mesh((V, F), 4.0, seed=0)["quality"]           # the first spread gives -3.6 %
    assert abs(q["volume_error"]) < 0.03


# --- the public side ---------------------------------------------------------
SOFT_OPS = ["soft_solid_mesh", "soft_box_mesh", "soft_material", "soft_equilibrium", "soft_grip", "cable_properties", "cable_shape",
            "cable_stiffness_from_shape"]


@pytest.mark.parametrize("name", SOFT_OPS)
def test_call_example_in_the_help_runs(name):
    import textwrap
    import ops3d
    code = textwrap.dedent(ops3d.get(name).__doc__.split("call example::")[1])
    assert "assert" in code
    exec(compile(code, name, "exec"), {})


def test_ops_are_reached_by_name_and_translated():
    import hashlib
    import json
    from pathlib import Path
    import ops3d
    assert ops3d.list_ops("soft_body") == SOFT_OPS
    table = json.loads((Path(__file__).resolve().parents[1] / "docs/i18n/op_summary.json").read_text(encoding="utf-8"))["summaries"]
    for n in SOFT_OPS:
        e = table["3d/" + n]
        assert e["fp"] == hashlib.sha256(ops3d.info(n)["doc"].encode()).hexdigest()[:12]
        assert all(e[k] for k in ("en", "zh", "tw", "ko", "de", "hi"))


def test_place_as_a_box_is_the_same_as_a_function():
    m = M.soft_box_mesh((10, 10, 10), (2, 2, 2))
    kw = dict(max_stress_jump=1.0)
    a = S.soft_equilibrium(m, rubber(), [dict(where=near(2, 0), move_mm=(0, 0, 0)), dict(where=near(2, 10), move_mm=(0, 0, -1))], **kw)
    b = S.soft_equilibrium(m, rubber(), [dict(where={"high_mm": (None, None, 0)}, move_mm=(0, 0, 0)),
                                         dict(where={"low_mm": (None, None, 10)}, move_mm=(0, 0, -1))], **kw)
    assert np.array_equal(a["nodes_mm"], b["nodes_mm"])
    for bad in ({}, {"low": (0, 0, 0)}, {"low_mm": (0, 0)}, {"low_mm": (None, None, 11)}):
        with pytest.raises(ValueError, match="where|low_mm"):
            S.soft_equilibrium(m, rubber(), [dict(where=bad, move_mm=(0, 0, 0))])


def test_mixed_up_tables_are_refused():
    m = M.soft_box_mesh((10, 10, 10), (1, 1, 1))
    with pytest.raises(ValueError):
        S.soft_equilibrium(rubber(), m, [dict(where=near(2, 0), move_mm=(0, 0, 0))])
    with pytest.raises(ValueError):
        S.soft_equilibrium(m, m, [dict(where=near(2, 0), move_mm=(0, 0, 0))])


def _cylinder_surface(n=64):
    t, i = np.arange(n) * 2 * np.pi / n, np.arange(n)
    c, j = np.c_[5 * np.cos(t), 5 * np.sin(t)], (i + 1) % n
    V = np.r_[np.c_[c, 0 * t], np.c_[c, 0 * t + 10], [[0, 0, 0], [0, 0, 10]]]
    return V, np.r_[np.c_[i, j, n + j], np.c_[i, n + j, n + i], np.c_[0 * i + 2 * n, j, i], np.c_[0 * i + 2 * n + 1, n + i, n + j]]


def test_limits_and_feature_angle_do_something():
    s = _cylinder_surface()
    kept = M.soft_solid_mesh(s, 2.5)
    rim = lambda m: np.abs(np.linalg.norm(m["nodes"][np.abs(m["nodes"][:, 2]) < 1e-9][:, :2], axis=1) - 5).min()
    assert rim(kept) < 0.01                                          # corners on the sharp rim
    assert kept["quality"]["follows_surface"]
    try:                                                             # rim not kept: refused, or it says that it leaves the surface
        with pytest.warns(UserWarning, match="leaves the surface"):
            lost = M.soft_solid_mesh(s, 2.5, feature_angle_deg=120.0)
    except ValueError:
        pass
    else:
        assert not lost["quality"]["follows_surface"] and rim(lost) > 0.01
    with pytest.raises(ValueError, match="volume"):
        M.soft_solid_mesh(s, 2.5, max_volume_error=1e-7)
    m = M.soft_box_mesh((10, 10, 10), (1, 1, 1))
    with pytest.raises(ValueError, match="stress"):
        S.soft_equilibrium(m, rubber(), [dict(where=near(2, 0), move_mm=(0, 0, 0)), dict(where=near(2, 10), move_mm=(0, 0, -1))], max_stress_jump=1e-3)


def test_grip_refuses_an_empty_table():
    from softgrip import soft_grip
    with pytest.raises(ValueError, match="soft_solid_mesh"):
        soft_grip({}, rubber(density_kg_m3=1000.0), squeeze_mm=1, friction=0.5)


def test_unlikely_units_and_unknown_keys_are_refused():
    m = M.soft_box_mesh((10, 10, 10), (1, 1, 1))
    base = [dict(where=near(2, 0), move_mm=(0, 0, 0))]
    with pytest.raises(ValueError, match="m/s2"):
        S.soft_equilibrium(m, rubber(density_kg_m3=1100.0), base, gravity_mm_s2=(0, 0, -9.81))
    with pytest.raises(ValueError, match="g/cm3"):
        rubber(density_kg_m3=1.1)
    with pytest.raises(ValueError, match="rampp"):
        S.soft_equilibrium(m, rubber(), base, [dict(where=near(2, 10), force_n=(1, 0, 0), rampp=(0, 1))])
    with pytest.raises(ValueError, match="move_mm"):
        S.soft_equilibrium(m, rubber(), [dict(where=near(2, 0))])


# --- points of the independent review of 1.3.8 --------------------------------------------------------------------------------------
def _press(start, end, radius=0.5, **kw):
    ball = dict(shape="sphere", point_mm=(5, 5, start), radius_mm=radius, friction=0.0, move=[dict(by_mm=(0, 0, end - start))])
    return S.soft_equilibrium(M.soft_box_mesh((10, 10, 10), (2, 2, 2)), rubber(), [dict(where=near(2, 0), move_mm=(0, 0, 0))],
                              contacts=[ball], steps=3, **kw)


@pytest.mark.parametrize("start", [10.65, 10.40])
def test_ball_smaller_than_a_triangle_is_not_missed(start):
    r = _press(start, 10.40, max_stress_jump=99)
    c = r["contacts"][0]
    left = 0.5 - np.linalg.norm(r["nodes_mm"] - (5, 5, 10.40), axis=1).min()      # was 0.1 mm with no force
    assert left < 0.02 and c["normal_n"] > 0.01 and c["penetration_mm"] >= left - 1e-9
    assert c["point_n"] > 0 and c["resolved"] is False and r["reactions_n"][0, 2] == pytest.approx(c["normal_n"], rel=1e-3)
    with pytest.raises(ValueError, match="touches it only at a point"):
        _press(start, 10.40)


def test_ball_that_starts_inside_or_jumps_through_is_not_called_free():
    with pytest.raises(ValueError, match="inside"):
        _press(5.3, 5.2, max_stress_jump=99)


@pytest.mark.parametrize("n", [(1, 1, 1), (1, 0, 1)])                              # a corner and an edge of the box against a plate
def test_plate_on_a_corner_and_on_an_edge(n):
    n = np.array(n) / np.linalg.norm(n)
    top = np.where(n > 0, 10.0, 5.0)
    r = S.soft_equilibrium(M.soft_box_mesh((10, 10, 10), (2, 2, 2)), rubber(), [dict(where=near(2, 0), move_mm=(0, 0, 0))],
                           contacts=[dict(shape="plane", point_mm=top + 0.1 * n, normal=-n, friction=0.0, move=[dict(by_mm=-0.3 * n)])],
                           steps=2, max_stress_jump=99)
    over = ((r["nodes_mm"] - (top - 0.2 * n)) @ n).max()                          # 0.2 mm when the corner is not seen
    assert over < 0.02 and r["contacts"][0]["normal_n"] > 0.01


def _with_void(outer, lo, hi):
    f = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    v = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float)
    return np.r_[v * outer, lo + v * (hi - lo)], np.r_[f, f[:, ::-1] + 8]


@pytest.mark.parametrize("edge, before", [(2.1, 9.39), (1.6, 2.75)])
def test_solid_mesh_says_or_avoids_material_in_a_void(edge, before):
    import warnings
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        m = M.soft_solid_mesh(_with_void(12.0, 3.5, 8.5), edge, curved=False, seed=3)
    A, q = m["nodes"][m["tets"]], m["quality"]
    L = np.random.default_rng(1).dirichlet(np.ones(4), 400)                       # places drawn evenly in every tetrahedron
    P = np.einsum("qa,mai->mqi", L, A)
    vol = np.abs(np.linalg.det(A[:, 1:] - A[:, :1])) / 6
    void = float((vol * ((P > 3.5) & (P < 8.5)).all(axis=2).mean(axis=1)).sum())
    assert void < 0.6 * before
    assert q["outside_mm3"] == pytest.approx(void, abs=0.15)
    assert q["missing_mm3"] == pytest.approx(max(1603 - q["volume_mm3"] + q["outside_mm3"], 0), abs=1e-6)
    assert q["follows_surface"] == (not w) and (void < 0.3 or w)


@pytest.mark.parametrize("a", [50.0, 1.0])
def test_small_acceleration_is_computed_as_given(a):
    from softgrip import soft_grip
    m, mat = M.soft_box_mesh((10, 10, 10), (2, 2, 2)), rubber(density_kg_m3=1000.0)
    r = S.soft_equilibrium(m, mat, [dict(where=near(2, 0), move_mm=(0, 0, 0))], gravity_mm_s2=(0, 0, -a))
    assert r["reactions_n"][0] == pytest.approx([0, 0, 1e-6 * a], abs=1e-12 * a)          # 1 g
    g = soft_grip(m, mat, squeeze_mm=0.2, friction=0.5, gravity_mm_s2=(0, 0, -a), steps=2)
    assert g["holds"] and g["min_force_n"] == pytest.approx(1e-6 * a, rel=2.3e-10)


def test_repair_of_a_mesh_has_a_limit_and_repeats():
    s = _with_void(12.0, 3.5, 8.5)
    with pytest.warns(UserWarning, match="max_repair_s"):
        raw = M.soft_solid_mesh(s, 2.1, curved=False, seed=3, max_repair_s=0)
    assert raw["quality"]["spreads_tried"] == 1 and raw["quality"]["outside_mm3"] == pytest.approx(9.39, rel=0.1)
    # rounding differs between machines, and with it the path of the repair: a budget of 5 left 1.4, 0.85 or 5.9 mm3; 20 left at most 1.4 for ten seeds
    a, b = (M.soft_solid_mesh(s, 2.1, curved=False, seed=3, max_repair_s=20) for _ in range(2))
    assert np.array_equal(a["nodes"], b["nodes"]) and a["quality"]["outside_mm3"] < 5
    with pytest.raises(ValueError, match="max_repair_s"):
        M.soft_solid_mesh(s, 2.1, max_repair_s=-1)


def test_grip_of_a_ball_on_a_coarse_mesh_still_answers_and_does_not_ask_too_little():
    from softgrip import soft_grip
    t, p = np.meshgrid(np.linspace(0, np.pi, 13)[1:-1], np.linspace(0, 2 * np.pi, 25)[:-1], indexing="ij")
    v = np.r_[np.c_[(np.sin(t) * np.cos(p)).ravel(), (np.sin(t) * np.sin(p)).ravel(), np.cos(t).ravel()], [[0, 0, 1], [0, 0, -1]]] * 7
    f = []
    for j in range(24):
        n = (j + 1) % 24
        f += [(264, j, n), (265, 240 + n, 240 + j)]
        for i in range(10):
            f += [(24 * i + j, 24 * i + 24 + j, 24 * i + 24 + n), (24 * i + j, 24 * i + 24 + n, 24 * i + n)]
    ball = M.soft_solid_mesh((v, np.array(f)), 3.5)
    mat = S.soft_material("neo_hookean", source="example", young_mpa=0.05, poisson=0.45, density_kg_m3=1100.0)
    r = soft_grip(ball, mat, squeeze_mm=1.5, friction=0.5, steps=3, max_stress_jump=0.6)
    hertz = 4 / 3 * 0.05 / (1 - 0.45 ** 2) * np.sqrt(7) * 0.75 ** 1.5
    assert r["holds"] and r["grip_force_n"] == pytest.approx(hertz, rel=0.3)
    q, n = r["squeeze_curve"]["squeeze_mm"], r["squeeze_curve"]["force_n"]
    assert np.interp(r["min_squeeze_mm"], q, n) >= 0.5 * r["min_force_n"]                
