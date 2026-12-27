# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Stress of a part: problems with a known answer, refusals, places without a finite stress, units of STEP files."""
import importlib.util
import json

import numpy as np
import pytest

import cadstress as C

STEEL = {"young_mpa": 210e3, "poisson": 0.3}


def circle(r, n=48, at=(0, 0)):
    t = np.linspace(0, 2 * np.pi, n + 1)[:-1]
    return np.column_stack([np.cos(t), np.sin(t)]) * r + at


def box(low=(None,) * 3, high=(None,) * 3):
    return {"low_mm": low, "high_mm": high}


PLATE = {"outline_mm": [(-50, -20), (50, -20), (50, 20), (-50, 20)], "holes_mm": [circle(5)], "thickness_mm": 4}
SLIDE = [{"where": box(high=(-50, None, None)), "move_mm": (0, None, None)}, {"where": box(high=(-50, -20, None)), "move_mm": (None, 0, None)}]
PULL = [{"where": box(low=(50, None, None)), "force_n": (16000, 0, 0)}]


def extruded(outline, holes, t):
    """Closed surface of a plate, from the triangles of the plane mesh."""
    import cadplane
    X, T, _ = cadplane.triangulate(cadplane._loops(outline, holes), 6.0, 72)
    n = T[:, :3].max() + 1
    X, T = X[:n], T[:, :3]
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    have = set(map(tuple, e.tolist()))
    rim = np.array([q for q in e.tolist() if (q[1], q[0]) not in have])
    V = np.vstack([np.column_stack([X, 0 * X[:, 0]]), np.column_stack([X, 0 * X[:, 0] + t])])
    return V, np.concatenate([T[:, ::-1], T + n, np.column_stack([rim, rim[:, 1] + n]), np.column_stack([rim[:, 0], rim[:, 1] + n, rim[:, 0] + n])])


def test_plate_with_a_hole():
    """3.24824 x the pull: series solution of the finite plate (spikes/cad_stress/cs_common.py, HoleSeries)."""
    r = C.cad_solve_stress(PLATE, young_mpa=70e3, poisson=0.33, supports=SLIDE, loads=PULL)
    p = r["peak"]
    assert r["method"] == "plane_stress" and p["undetermined"] is None
    assert p["von_mises_mpa"] == pytest.approx(324.824, rel=0.01)
    assert abs(abs(p["at_mm"][1]) - 5) < 0.01 and p["disagreement_percent"] < 8
    assert r["reactions_n"].sum(0) == pytest.approx([-16000, 0, 0], abs=1e-4) and r["force_imbalance_n"] < 1e-4 and r["torque_imbalance_nmm"] < 1e-2
    assert r["size_mm"] == pytest.approx([100, 40, 4]) and r["volume_mm3"] == pytest.approx((4000 - np.pi * 25) * 4, rel=2e-3)


def test_a_coarse_mesh_shows_in_the_disagreement():
    part = C._Plate(C._read_shape(PLATE, None, None), SLIDE, PULL)
    gap = []
    for h, per_turn in ((12.0, 6), (4.0, 24), (2.0, 72)):
        r = part.solve(h, per_turn, (), 70e3, 0.33)
        vm = C._mises(r["S"])
        gap.append(r["gap"][vm.argmax()] / vm.max())
    assert gap[0] > 1.5 * gap[1] > 2.2 * gap[2]


def ellipse(a, b, n=241):
    t = np.linspace(0, np.pi / 2, n)
    p = np.column_stack([a * np.cos(t), b * np.sin(t)])
    p[0, 1] = p[-1, 0] = 0
    return p


def test_nafems_le1():
    """Elliptic membrane, 10 MPa outward on the outer edge: 92.7 MPa at the end of the inner edge (NAFEMS LE1; 1 mm here = 0.1 m there)."""
    out = np.vstack([ellipse(32.5, 27.5), ellipse(20, 10)[::-1]])
    outer = lambda P: (P[:, 0] / 32.5) ** 2 + (P[:, 1] / 27.5) ** 2 > 0.98     # noqa: E731
    r = C.cad_solve_stress({"outline_mm": out, "thickness_mm": 1.0}, **STEEL, supports=[{"where": box(high=(None, 0, None)), "move_mm": (None, 0, None)}, {"where": box(high=(0, None, None)), "move_mm": (0, None, None)}],
                           loads=[{"where": outer, "pressure_mpa": -10.0}], read_at_mm=[(20, 0, 0)])
    assert r["read"][0]["stress_mpa"][1, 1] == pytest.approx(92.7, rel=0.01)


def quarter_tube():
    a, b = np.linspace(0, np.pi / 2, 41), np.linspace(np.pi / 2, 0, 41)
    arc = lambda r, t: np.round(np.column_stack([r * np.cos(t), r * np.sin(t)]), 12)       # noqa: E731
    return np.vstack([arc(20, a), arc(10, b)])


INSIDE = lambda P: np.hypot(P[:, 0], P[:, 1]) < 10.01       # noqa: E731
SYMMETRY = [{"where": box(high=(None, 0, None)), "move_mm": (None, 0, None)}, {"where": box(high=(0, None, None)), "move_mm": (0, None, None)}]


def test_thick_cylinder_as_a_plate_and_as_a_solid():
    """Lame: inner pressure 10 MPa, radii 10 and 20 mm: 16.667 MPa around the inner wall."""
    load = [{"where": INSIDE, "pressure_mpa": 10.0}]
    r = C.cad_solve_stress({"outline_mm": quarter_tube(), "thickness_mm": 1.0}, **STEEL, supports=SYMMETRY, loads=load, read_at_mm=[(10, 0, 0)])
    assert r["read"][0]["stress_mpa"][1, 1] == pytest.approx(50 / 3, rel=0.005)
    solid = extruded(quarter_tube(), [], 5.0)
    r = C.cad_solve_stress(solid, **STEEL, supports=SYMMETRY + [{"where": box(high=(None, None, 0)), "move_mm": (None, None, 0)}], loads=load, read_at_mm=[(10, 0, 0)],
                           method="solid", edge_mm=2.5)
    assert r["method"] == "solid" and r["read"][0]["stress_mpa"][1, 1] == pytest.approx(50 / 3, rel=0.03)
    assert r["force_imbalance_n"] < 1e-3


def test_bending_beam():
    """100 x 10 x 10 mm, held at one end, 100 N down at the other: 30 MPa in the middle of the upper side."""
    beam = {"outline_mm": [(0, 0), (100, 0), (100, 10), (0, 10)], "thickness_mm": 10}
    r = C.cad_solve_stress(beam, **STEEL, supports=[{"where": box(high=(0, None, None)), "move_mm": (0, 0, 0)}], loads=[{"where": box(low=(100, None, None)), "force_n": (0, -100, 0)}], read_at_mm=[(50, 10, 0)])
    assert r["read"][0]["stress_mpa"][0, 0] == pytest.approx(30, rel=0.005) and r["read"][0]["distance_mm"] < 1e-9
    assert r["largest_displacement_mm"] == pytest.approx(0.1920, rel=0.02)                 # beam formula with shear
    assert r["peak"]["von_mises_mpa"] is None and "support" in r["peak"]["undetermined"]  # the clamped corners


L = {"outline_mm": [(0, 0), (60, 0), (60, 20), (20, 20), (20, 60), (0, 60)], "thickness_mm": 3}
HOLD_TOP = [{"where": box(low=(None, 60, None)), "move_mm": (0, 0, 0)}]
DOWN = [{"where": box(low=(60, None, None)), "force_n": (0, -200, 0)}]


def test_a_sharp_inner_corner_has_no_largest_stress():
    r = C.cad_solve_stress(L, **STEEL, supports=HOLD_TOP, loads=DOWN)
    p = r["peak"]
    assert p["von_mises_mpa"] is None and "inner corner" in p["undetermined"] and p["at_mm"][:2] == pytest.approx([20, 20])
    assert p["change_percent"] > 5 and 0 < p["highest_away_mpa"] < r["von_mises_mpa"].max() and any("not determined" in w for w in r["warnings"])
    a = np.linspace(np.pi, np.pi / 2 * 3, 13)[::-1]        # with a radius of 5 mm the same corner has an answer
    fillet = np.column_stack([25 + 5 * np.cos(a), 25 + 5 * np.sin(a)])
    r = C.cad_solve_stress(dict(L, outline_mm=np.vstack([[(0, 0), (60, 0), (60, 20)], fillet, [(20, 60), (0, 60)]])), **STEEL, supports=HOLD_TOP, loads=DOWN)
    assert r["peak"]["undetermined"] is None and abs(r["peak"]["change_percent"]) < 3


def test_refusals_say_why():
    ok = dict(young_mpa=70e3, poisson=0.33, supports=SLIDE, loads=PULL)
    with pytest.raises(ValueError, match="free to move along y"):
        C.cad_solve_stress(PLATE, **dict(ok, supports=SLIDE[:1]))
    with pytest.raises(ValueError, match="turn in its plane"):
        C.cad_solve_stress(PLATE, **dict(ok, supports=[{"where": box(high=(-50, -20, None)), "move_mm": (0, 0, 0)}]))
    with pytest.raises(ValueError, match="bending"):
        C.cad_solve_stress(PLATE, **dict(ok, loads=[{"where": box(low=(50, None, None)), "force_n": (0, 0, 5)}]))
    with pytest.raises(ValueError, match="bending"):
        C.cad_solve_stress(PLATE, **dict(ok, supports=SLIDE + [{"where": box(low=(50, None, None)), "move_mm": (None, None, 0.1)}]))
    with pytest.raises(ValueError, match="selects nothing"):
        C.cad_solve_stress(PLATE, **dict(ok, loads=[{"where": box(low=(51, None, None)), "force_n": (1, 0, 0)}]))
    with pytest.raises(ValueError, match="5 %"):
        C.cad_solve_stress(PLATE, **dict(ok, young_mpa=70.0))
    two = np.zeros((40, 90), bool)
    two[5:35, 5:40] = two[5:35, 50:85] = True
    with pytest.raises(ValueError, match="2 separate parts"):
        C.cad_solve_stress(two, **ok, mm_per_px=1.0, thickness_mm=1.0)
    with pytest.raises(ValueError, match="closed surface"):
        C.cad_solve_stress(PLATE, **ok, method="solid")
    V, F = extruded(PLATE["outline_mm"], PLATE["holes_mm"], 4.0)
    with pytest.raises(ValueError, match="open|closed"):
        C.cad_solve_stress((V, F[1:]), **ok)


def test_a_flat_surface_becomes_a_plate_and_a_thick_one_a_solid():
    V, F = extruded(PLATE["outline_mm"], PLATE["holes_mm"], 4.0)
    ref = C.cad_solve_stress(PLATE, young_mpa=70e3, poisson=0.33, supports=SLIDE, loads=PULL)
    turned = V[:, [2, 0, 1]]                               # the same plate standing in the y-z plane
    s = [{"where": box(high=(None, -50, None)), "move_mm": (None, 0, None)}, {"where": box(high=(None, -50, -20)), "move_mm": (None, None, 0)}]
    r = C.cad_solve_stress((turned, F), young_mpa=70e3, poisson=0.33, supports=s, loads=[{"where": box(low=(None, 50, None)), "force_n": (0, 16000, 0)}])
    assert r["method"] == "plane_stress" and "x axis" in r["method_reason"] and r["size_mm"] == pytest.approx([4, 100, 40])
    assert r["peak"]["von_mises_mpa"] == pytest.approx(ref["peak"]["von_mises_mpa"], rel=0.01)
    thick = C._read_shape(extruded(PLATE["outline_mm"], PLATE["holes_mm"], 15.0), None, None)
    assert "loops" not in thick and "quarter" in thick["why"]


def test_picture_region():
    y, x = np.mgrid[0:200, 0:500]
    region = np.hypot(x - 249.5, y - 99.5) * 0.2 >= 5
    s = [{"where": box(high=(0, None, None)), "move_mm": (0, None, None)}, {"where": box(high=(0, 0, None)), "move_mm": (None, 0, None)}]
    r = C.cad_solve_stress(region, young_mpa=70e3, poisson=0.33, supports=s, loads=[{"where": box(low=(99.8, None, None)), "force_n": (16000, 0, 0)}], mm_per_px=0.2, thickness_mm=4.0)
    assert r["size_mm"] == pytest.approx([100, 40, 4], abs=1e-6) and r["peak"]["von_mises_mpa"] == pytest.approx(324.8, rel=0.03)


# --------------------------------------------------------------------------- #
# STEP
# --------------------------------------------------------------------------- #
def test_step_needs_the_optional_package_and_says_how(tmp_path, monkeypatch):
    f = tmp_path / "a.step"
    f.write_text("ISO-10303-21;\n#1=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));\n")
    import sys
    monkeypatch.setitem(sys.modules, "cascadio", None)
    with pytest.raises(ImportError, match="pip install cascadio"):
        C.cad_read_step(f)
    assert C._step_units(f) == ["mm"]
    f.write_text("solid x")
    with pytest.raises(ValueError, match="not a STEP file"):
        C.cad_read_step(f)
    with pytest.raises(ValueError, match="no such file"):
        C.cad_read_step(tmp_path / "none.step")


def test_glb_reader():
    v, f = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], "<f4"), np.array([0, 1, 2], "<u2")
    blob = v.tobytes() + f.tobytes() + b"\0\0"
    doc = {"scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"translation": [0, 0, 5], "scale": [2, 2, 2], "mesh": 0}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}, {"bufferView": 1, "componentType": 5123, "count": 3, "type": "SCALAR"}],
           "bufferViews": [{"buffer": 0, "byteLength": 36}, {"buffer": 0, "byteOffset": 36, "byteLength": 6}]}
    j = json.dumps(doc).encode()
    j += b" " * (-len(j) % 4)
    head = b"glTF" + (2).to_bytes(4, "little") + (28 + len(j) + len(blob)).to_bytes(4, "little")
    data = head + len(j).to_bytes(4, "little") + b"JSON" + j + len(blob).to_bytes(4, "little") + b"BIN\0" + blob
    V, F = C._glb_triangles(data)
    assert V.tolist() == [[0, 0, 5], [2, 0, 5], [0, 2, 5]] and F.tolist() == [[0, 1, 2]]
    with pytest.raises(ValueError, match="could not be read"):
        C._glb_triangles(data[:60])


@pytest.mark.skipif(importlib.util.find_spec("cascadio") is None, reason="the optional package cascadio is not installed")
def test_step_units_and_size(tmp_path):
    write = pytest.importorskip("spikes.cad_stress.step_write").plate_step
    for unit in ("mm", "inch", "m"):
        write(str(tmp_path / "p.step"), unit=unit)
        p = C.cad_read_step(tmp_path / "p.step")
        assert p["unit_in_file"] == unit and p["size_mm"] == pytest.approx([100, 40, 4], rel=1e-5) and not p["warnings"] and p["bodies"] == 1
        assert p["volume_mm3"] == pytest.approx((4000 - np.pi * 25) * 4, rel=1e-3)
    r = C.cad_solve_stress(p, young_mpa=70e3, poisson=0.33, supports=SLIDE, loads=PULL)
    assert r["method"] == "plane_stress" and r["peak"]["von_mises_mpa"] == pytest.approx(324.824, rel=0.01)
    write(str(tmp_path / "p.step"), unit="m", scale=1.0)   # says m, the numbers are mm
    p = C.cad_read_step(tmp_path / "p.step")
    assert p["size_mm"][0] == pytest.approx(1e5, rel=1e-5) and "is the unit" in p["warnings"][0]
