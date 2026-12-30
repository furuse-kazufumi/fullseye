# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Stress of a part: problems with a known answer, refusals, places without a finite stress, units of STEP files."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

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
def test_step_without_cascadio_and_refusal(tmp_path, monkeypatch):
    f = tmp_path / "a.step"
    import sys

    from mesh import read_mesh
    from spikes.cad_stress.step_write import plate_step
    from fullseye_view3d import pack

    monkeypatch.setitem(sys.modules, "cascadio", None)
    plate_step(f, size=(20., 10., 2.), radius=2.)
    part = C.cad_read_step(f, tolerance_mm=0.05)
    assert part["backend"] == "stepmesh" and part["part_count"] == part["solids"] == 1 and part["unit_in_file"] == "mm"
    assert part["size_mm"] == pytest.approx([20, 10, 2])
    assert part["volume_mm3"] == pytest.approx((200 - np.pi * 4) * 2, rel=1e-3)
    assert part["centroid_mm"] == pytest.approx([0, 0, 1], abs=0.002)
    assert 0 < part["sampled_chord_error_mm"] <= 0.05
    with pytest.warns(UserWarning, match="STEP read by stepmesh"):
        V, F = read_mesh(f)
    np.testing.assert_array_equal(V, part["vertices_mm"])
    np.testing.assert_array_equal(F, part["faces"])
    item = pack(f)
    assert item["meta"]["unit"] == "mm" and "STEP read by stepmesh" in item["meta"]["note"]
    f.write_text("ISO-10303-21;\n#1=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));\n", encoding="ascii")
    with pytest.raises(ValueError, match=r'^stepmesh:.*pip install "fullseye\[step\]"'):
        C.cad_read_step(f)
    f.write_text("solid x")
    with pytest.raises(ValueError, match="not a STEP file"):
        C.cad_read_step(f)
    with pytest.raises(ValueError, match="no such file"):
        C.cad_read_step(tmp_path / "none.step")


def test_step_units_use_context(tmp_path):
    path = tmp_path / "units.step"
    text = """ISO-10303-21;
#1=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT($,.METRE.));
#2=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));
#3=(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNIT_ASSIGNED_CONTEXT((#2))REPRESENTATION_CONTEXT('','3D'));
"""
    path.write_text(text, encoding="ascii")
    assert C._step_units(path.read_text(encoding="ascii")) == ["mm"]
    path.write_text(text + text.splitlines()[-1].replace("#3", "#4").replace("#2", "#1"), encoding="ascii")
    assert C._step_units(path.read_text(encoding="ascii")) == ["m", "mm"]


def _test_glb(nodes, *meshes, roots=None):
    blob = bytearray()
    doc = {"scene": 0, "scenes": [{"nodes": list(range(len(nodes))) if roots is None else roots}], "nodes": nodes,
           "meshes": [], "accessors": [], "bufferViews": []}
    for vertices, faces in meshes:
        v, f = np.asarray(vertices, dtype="<f4"), np.asarray(faces, dtype="<u2")
        access = len(doc["accessors"])
        doc["meshes"].append({"primitives": [{"attributes": {"POSITION": access}, "indices": access + 1}]})
        for table, kind, count, width in ((v, 5126, len(v), "VEC3"), (f, 5123, f.size, "SCALAR")):
            view = len(doc["bufferViews"])
            doc["accessors"].append({"bufferView": view, "componentType": kind, "count": count, "type": width})
            doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": table.nbytes})
            blob.extend(table.tobytes())
            blob.extend(b"\0" * (-len(blob) % 4))
    j = json.dumps(doc).encode()
    j += b" " * (-len(j) % 4)
    head = b"glTF" + (2).to_bytes(4, "little") + (28 + len(j) + len(blob)).to_bytes(4, "little")
    return head + len(j).to_bytes(4, "little") + b"JSON" + j + len(blob).to_bytes(4, "little") + b"BIN\0" + blob


def test_glb_reader():
    data = _test_glb([{"translation": [0, 0, 5], "scale": [2, 2, 2], "mesh": 0}], ([[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2]]))
    V, F, parts = C._glb_triangles(data)
    assert V.tolist() == [[0, 0, 5], [2, 0, 5], [0, 2, 5]] and F.tolist() == [[0, 1, 2]]
    assert len(parts) == 1 and parts[0]["name"] == "node 0"
    assert parts[0]["vertices"] == (0, 3) and parts[0]["triangles"] == (0, 1)
    assert parts[0]["transform"][2] == [0, 0, 2, 5000]
    with pytest.raises(ValueError, match="could not be read"):
        C._glb_triangles(data[:60])


@pytest.fixture
def read_generated_step(tmp_path, monkeypatch):
    import sys

    path = tmp_path / "solids.step"

    def read(nodes, *meshes, source=None):
        path.write_text(source or "ISO-10303-21;\n#1=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));\n", encoding="ascii")

        def convert(_path, output, **_kwargs):
            Path(output).write_bytes(_test_glb(nodes, *((v / 1000, f) for v, f in meshes)))
            return 0

        monkeypatch.setitem(sys.modules, "cascadio", SimpleNamespace(step_to_glb=convert))
        return C.cad_read_step(path)

    return read


@pytest.mark.parametrize("offset", [(4, 2, 0), (4, 0, 0)], ids=["shared-edge", "shared-face"])
@pytest.mark.parametrize("separate", [False, True], ids=["one-part", "two-parts"])
def test_step_touching_solids(read_generated_step, offset, separate):
    v, f = block(l=4, w=2, t=1)
    other, g = block(l=6, w=2, t=1)
    other += offset
    if separate:
        part = read_generated_step([{"mesh": 0, "name": "Left"}, {"mesh": 1, "name": "Right"}], (v, f), (other, g))
    else:
        part = read_generated_step([{"mesh": 0}], (np.concatenate([v, other]), np.concatenate([f, g + len(v)])))
    assert part["part_count"] == (2 if separate else 1)
    assert part["solids"] is None
    assert part["volume_mm3"] == pytest.approx(8 + 12)
    assert part["centroid_mm"] == pytest.approx((8 * np.array([2, 1, 0]) + 12 * np.array([7, 1 + offset[1], 0])) / 20)


def test_cascadio_counts_multiple_solids_in_one_part(read_generated_step):
    from test_stepmesh_115 import W, _cube_faces

    w = W()
    v, f = block(l=2, w=2, t=2)
    vertices, faces = [], []
    for i in range(18):
        w.solid(_cube_faces(w, 2, (3 * i, 0, -1)))
        vertices.append(v + [3 * i, 0, 0])
        faces.append(f + i * len(v))
    part = read_generated_step([{"mesh": 0, "name": "One part"}],
                               (np.concatenate(vertices), np.concatenate(faces)), source=w.text())
    assert part["part_count"] == len(part["parts"]) == 1
    assert part["solids"] == 18
    assert "The file holds 18 solids. A stress calculation needs one solid." in part["warnings"]
    assert part["volume_mm3"] == pytest.approx(18 * 8)
    assert part["centroid_mm"] == pytest.approx([26.5, 1, 0])
    with pytest.raises(ValueError, match=r"18 solids\. A stress calculation needs one solid"):
        C.cad_solve_stress(part, young_mpa=70e3, poisson=0.33, supports=SLIDE, loads=PULL)


STEP_COUNTS = {                      # places of 2 mm cubes for each part -> bodies, part_count
    "one part": ([[0]], 1, 1),
    "one part, two pieces": ([[0, 5]], 2, 1),
    "one part, three pieces": ([[0, 5, 10]], 3, 1),
    "two parts that touch": ([[0], [2]], 1, 2),
    "two parts apart": ([[0], [5]], 2, 2),
    "two parts, four pieces": ([[0, 10], [5, 15]], 4, 2),
}


@pytest.mark.parametrize("entry", ["python", "op", "mcp", "command"])
@pytest.mark.parametrize("case", STEP_COUNTS)
def test_step_counts_pieces_parts_and_solids_at_every_entry(read_generated_step, tmp_path, case, entry):
    """``bodies`` is the number of separate pieces, as in 1.4.0, and is neither the number of parts nor that of solids."""
    from test_stepmesh_115 import W, _cube_faces

    groups, bodies, count = STEP_COUNTS[case]
    w, (v, f) = W(), block(l=2, w=2, t=2)
    for x in sum(groups, []):
        w.solid(_cube_faces(w, 2, (x, 0, -1)))
    meshes = [(np.concatenate([v + [x, 0, 0] for x in g]), np.concatenate([f + i * len(v) for i in range(len(g))])) for g in groups]
    nodes = [{"mesh": i, "name": f"Part {i}"} for i in range(len(groups))]
    part, path, solids = read_generated_step(nodes, *meshes, source=w.text()), tmp_path / "solids.step", len(sum(groups, []))
    if entry == "op":
        import fullseye

        part, _notes = fullseye.op_run("cad_read_step", str(path))
    elif entry == "mcp":
        from fullseye.mcp import tables

        part = tables.decode_geometry(".step", np.frombuffer(path.read_bytes(), np.uint8), str(tmp_path))["step"]
    elif entry == "command":                                         # what ``fullseye show part.step`` reads and says
        import fullseye_view3d

        options = {}
        what, _mesh = fullseye_view3d._read(str(path), None, options)
        assert what == "mesh" and (f"The file holds {solids} solids." in options["step_note"]) == (solids > 1)
        return
    assert (part["bodies"], part["part_count"], part["solids"]) == (bodies, count, solids)


def test_step_without_cascadio_counts_pieces(tmp_path, monkeypatch):
    import sys

    from test_stepmesh_115 import W, _cube_faces

    monkeypatch.setitem(sys.modules, "cascadio", None)
    for places, bodies in (((0,), 1), ((0, 5), 2), ((0, 2), 1), ((0, 5, 10), 3)):
        w = W()
        for x in places:
            w.solid(_cube_faces(w, 2, (x, 0, -1)))
        (tmp_path / "part.step").write_text(w.text(), encoding="ascii")
        part = C.cad_read_step(tmp_path / "part.step")
        assert part["backend"] == "stepmesh" and (part["bodies"], part["solids"]) == (bodies, len(places))


def test_stress_refuses_separate_pieces_when_the_solids_are_unknown(read_generated_step):
    v, f = block(l=2, w=2, t=2)
    part = read_generated_step([{"mesh": 0}], (np.concatenate([v, v + [5, 0, 0]]), np.concatenate([f, f + len(v)])))
    assert part["solids"] is None and part["bodies"] == 2 and part["volume_mm3"] == pytest.approx(16)
    with pytest.raises(ValueError, match="2 separate bodies"):
        C.cad_solve_stress(part, young_mpa=70e3, poisson=0.33, supports=SLIDE, loads=PULL)


def test_step_weld_tolerance_is_local_to_each_part(read_generated_step):
    v, f = block(l=4, w=2, t=1)
    nodes = [{"mesh": 0, "name": "Near"}, {"mesh": 0, "name": "Far", "translation": [1e4, 0, 0]}]
    part = read_generated_step(nodes, (v, f))
    assert part["volume_mm3"] == pytest.approx(16)
    assert part["centroid_mm"] == pytest.approx([5e6 + 2, 1, 0])


@pytest.mark.parametrize("inward", [True, False], ids=["cavity", "wrong-direction"])
def test_step_inner_shell(read_generated_step, inward):
    v, f = block(l=8, w=6, t=4)
    inner, g = block(l=2, w=2, t=2)
    if inward:
        g = g[:, ::-1]
    part = read_generated_step([{"mesh": 0, "name": "Housing"}],
                               (np.concatenate([v, inner + [1, 1, 0]]), np.concatenate([f, g + len(v)])))
    if inward:
        assert part["volume_mm3"] == pytest.approx(192 - 8)
        assert part["centroid_mm"] == pytest.approx((192 * np.array([4, 3, 0]) - 8 * np.array([2, 2, 0])) / (192 - 8))
    else:
        assert part["volume_mm3"] is None and part["centroid_mm"] is None
        assert len(part["warnings"]) > 0
        assert any("Housing" in w and "triangles face away from the cavity" in w for w in part["warnings"])


def test_step_warning_limits_names(read_generated_step):
    v, f = block(l=4, w=2, t=1)
    names = [f"Part {i:03d}" for i in range(233)]
    part = read_generated_step([{"mesh": 0, "name": name} for name in names], (v, f[:-1]))
    assert part["volume_mm3"] is None and part["centroid_mm"] is None
    assert [p["name"] for p in part["parts"]] == names
    warnings = "\n".join(part["warnings"])
    assert [name for name in names if name in warnings] == names[:5]
    assert "and 228 more" in warnings


@pytest.mark.parametrize("defect, diagnostic", [
    ("hole", "3 open edges"), ("reversed", "turned inside out"), ("flipped-triangle", "running unevenly"),
])
def test_step_with_bad_part_withholds_mass_properties(tmp_path, monkeypatch, defect, diagnostic):
    import sys

    path = tmp_path / "parts.step"
    path.write_text("ISO-10303-21;\n#1=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));\n", encoding="ascii")
    v, f = block(l=4, w=2, t=1)
    nodes = [{"mesh": 0, "name": "sound"}]
    data = _test_glb(nodes, (v / 1000, f))

    def convert(_path, output, **_kwargs):
        Path(output).write_bytes(data)
        return 0

    monkeypatch.setitem(sys.modules, "cascadio", SimpleNamespace(step_to_glb=convert))
    part = C.cad_read_step(path)
    assert part["backend"] == "cascadio"
    assert part["volume_mm3"] == pytest.approx(8)
    assert part["centroid_mm"] == pytest.approx([2, 1, 0])

    bad = {"hole": f[:-1], "reversed": f[:, ::-1], "flipped-triangle": np.vstack([f[0, ::-1], f[1:]])}[defect]
    nodes.append({"mesh": 1, "name": "defective casting", "translation": [0.01, 0, 0]})
    data = _test_glb(nodes, (v / 1000, f), (v / 1000, bad))
    part = C.cad_read_step(path)
    assert part["volume_mm3"] is None and part["centroid_mm"] is None
    assert len(part["warnings"]) > 0
    assert "defective casting" in part["mass_properties_reason"] and diagnostic in part["mass_properties_reason"]
    assert any("defective casting" in w and diagnostic in w for w in part["warnings"])
    assert all("0 open edges" not in w for w in part["warnings"])
    with pytest.raises(ValueError, match="no valid solid volume"):
        C.cad_solve_stress(part, young_mpa=70e3, poisson=0.33, supports=SLIDE, loads=PULL)


def test_cascadio_keeps_touching_occurrences_and_a_construction_surface(tmp_path, monkeypatch):
    import sys

    from test_stepmesh_115 import W, _cube_faces

    path = tmp_path / "assembly.step"
    w = W()
    w.solid(_cube_faces(w, 2, (0, 0, -1)))
    w.solid(_cube_faces(w, 2, (2, 0, -1)))
    sheet = _cube_faces(w, 2, (0, 0, 4))[0]
    shell = w.add(f"OPEN_SHELL('',(#{sheet}))")
    surface = w.add(f"SHELL_BASED_SURFACE_MODEL('Datum sheet',(#{shell}))")
    w.add(f"MANIFOLD_SURFACE_SHAPE_REPRESENTATION('Datum fixture',(#{surface}),#{w.context()})")
    path.write_text(w.text(), encoding="ascii")
    v, f = block(l=2, w=2, t=2)
    rotation = np.sqrt(0.5)
    nodes = [{"name": "Fixture", "translation": [0.01, -0.02, 0.025], "rotation": [0, 0, rotation, rotation], "children": [1, 2, 3]},
             {"name": "Left", "mesh": 0}, {"name": "Right", "mesh": 0, "translation": [0.002, 0, 0]},
             {"name": "Datum fixture", "mesh": 1}]
    v_datum = np.array([[0, 0, 4], [2, 0, 4], [0, 2, 4]])

    def convert(_path, output, *, tol_linear, tol_angular):
        assert tol_linear == 0.05 and tol_angular > 0
        Path(output).write_bytes(_test_glb(nodes, (v / 1000, f), (v_datum / 1000, [[0, 1, 2]]), roots=[0]))
        return 0

    monkeypatch.setitem(sys.modules, "cascadio", SimpleNamespace(step_to_glb=convert))
    part = C.cad_read_step(path, tolerance_mm=0.05)
    assert part["backend"] == "cascadio" and part["sampled_chord_error_mm"] is None
    assert part["part_count"] == part["solids"] == 2 and [p["name"] for p in part["parts"]] == ["Left", "Right"]
    assert part["volume_mm3"] == pytest.approx(16)
    assert part["centroid_mm"] == pytest.approx([9, -18, 25])
    right = part["parts"][1]
    assert right["node_names"] == ("Fixture", "Right") and right["occurrence_path"] == (0, 2)
    assert np.asarray(right["transform"])[:3, 3] == pytest.approx([10, -18, 25])
    datum, = part["surfaces"]
    assert datum["source_surfaces"] == ["Datum sheet"] and datum["triangles"] == (24, 25)
    assert len(part["vertices_mm"]) == 19
    assert np.all(part["faces"][12:24] >= 8) and np.all(part["faces"][24:] >= 16)

    nodes[-1]["name"] = "=>[0:1:1:3]"
    unknown = C.cad_read_step(path, tolerance_mm=0.05)
    assert unknown["volume_mm3"] is None and unknown["centroid_mm"] is None
    assert len(unknown["warnings"]) > 0
    assert any("could not match construction surfaces 'Datum sheet'" in w for w in unknown["warnings"])


@pytest.mark.skipif(importlib.util.find_spec("cascadio") is None, reason="the optional package cascadio is not installed")
def test_step_units_and_size(tmp_path):
    write = pytest.importorskip("spikes.cad_stress.step_write").plate_step
    for unit in ("mm", "inch", "m"):
        write(str(tmp_path / "p.step"), unit=unit)
        p = C.cad_read_step(tmp_path / "p.step")
        assert p["backend"] == "cascadio"
        assert p["unit_in_file"] == unit and p["size_mm"] == pytest.approx([100, 40, 4], rel=1e-5) and not p["warnings"] and p["bodies"] == 1
        assert p["volume_mm3"] == pytest.approx((4000 - np.pi * 25) * 4, rel=1e-3)
    r = C.cad_solve_stress(p, young_mpa=70e3, poisson=0.33, supports=SLIDE, loads=PULL)
    assert r["method"] == "plane_stress" and r["peak"]["von_mises_mpa"] == pytest.approx(324.824, rel=0.01)
    write(str(tmp_path / "p.step"), unit="m", scale=1.0)   # says m, the numbers are mm
    p = C.cad_read_step(tmp_path / "p.step")
    assert p["size_mm"][0] == pytest.approx(1e5, rel=1e-5) and "is the unit" in p["warnings"][0]


# --------------------------------------------------------------------------- #
# what a plate cannot show
# --------------------------------------------------------------------------- #
def block(l=24.0, w=8.0, t=2.0):
    """A closed box 0..l, 0..w, -t/2..t/2."""
    V = np.array([(x, y, z) for z in (-t / 2, t / 2) for x, y in ((0, 0), (l, 0), (l, w), (0, w))])
    F = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7)]
    for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
        F += [(a, b, b + 4), (a, b + 4, a + 4)]
    return V, np.array(F)


ROOT_END = [{"where": box(high=(0, None, None)), "move_mm": (0, 0, 0)}]
TIP = box(low=(24, None, None))
ALU = {"young_mpa": 70e3, "poisson": 0.0}


def test_a_moment_across_the_thickness_is_not_dropped():
    """End traction 30 z MPa: +-30 MPa at the two faces and a drop of 0.12343 mm; the resultant force is 0 (review REV138A, 2)."""
    bend = [{"where": TIP, "traction_mpa": lambda P, n: np.column_stack([30.0 * P[:, 2], 0 * P[:, 0], 0 * P[:, 0]])}]
    r = C.cad_solve_stress(block(), **ALU, supports=ROOT_END, loads=bend, edge_mm=2.4, read_at_mm=[(12, 4, 1), (12, 4, -1)])
    assert r["method"] == "solid" and "middle of the thickness" in r["method_reason"]
    assert [q["stress_mpa"][0, 0] for q in r["read"]] == pytest.approx([30, -30], rel=1e-4)
    assert r["largest_displacement_mm"] == pytest.approx(30 / 70e3 * 24 ** 2 / 2, rel=0.01)
    with pytest.raises(ValueError, match="bending"):
        C.cad_solve_stress(block(), **ALU, supports=ROOT_END, loads=bend, method="plane")
    flat = {"outline_mm": [(0, 0), (24, 0), (24, 8), (0, 8)], "thickness_mm": 2}         # no solid to fall back to
    with pytest.raises(ValueError, match="bending"):
        C.cad_solve_stress(flat, **ALU, supports=ROOT_END, loads=[{"where": TIP, "traction_mpa": lambda P, n: np.column_stack([30.0 * (P[:, 2] - 1), 0 * P[:, 0], 0 * P[:, 0]])}])


def upper(x):
    return lambda P: (P[:, 0] > x) & (P[:, 2] > -1e-9)


BENT = {
    "two ends with opposite moments": (ROOT_END, [{"where": box(), "traction_mpa": lambda P, n: np.column_stack([30.0 * P[:, 2] * n[:, 0], 0 * P[:, 0], 0 * P[:, 0]])}]),
    "pull on the upper half of the end": (ROOT_END, [{"where": upper(23.999), "traction_mpa": (10.0, 0, 0)}]),
    "shear on the upper face": (ROOT_END, [{"where": box(low=(None, None, 1)), "traction_mpa": (1.0, 0, 0)}]),
    "push on the upper face": (ROOT_END, [{"where": box(low=(None, None, 1)), "pressure_mpa": 0.1}]),
    "held at the lower edge only": ([{"where": box(high=(0, None, -1)), "move_mm": (0, 0, 0)}, {"where": box(high=(0, None, None)), "move_mm": (None, None, 0)}, {"where": TIP, "move_mm": (None, None, 0)}],
                                    [{"where": TIP, "force_n": (160, 0, 0)}]),
    "end turned by the support": (ROOT_END + [{"where": TIP, "move_mm": lambda P: np.column_stack([0.01 * P[:, 2], np.full((len(P), 2), np.nan)])}], []),
    "faces moved apart": (ROOT_END + [{"where": box(low=(24, None, 1)), "move_mm": (0.01, None, None)}, {"where": box(low=(24, None, None), high=(None, None, -1)), "move_mm": (-0.01, None, None)}], []),
}


@pytest.mark.parametrize("case", BENT)
def test_whatever_bends_a_plate_is_no_plate(case):
    supports, loads = BENT[case]
    with pytest.raises(ValueError, match="bending"):
        C.cad_solve_stress(block(), **ALU, supports=supports, loads=loads, method="plane")
    r = C.cad_solve_stress(block(), **ALU, supports=supports, loads=loads, edge_mm=4.0)
    assert r["method"] == "solid" and "calculated as a solid" in r["method_reason"]
    assert abs(r["displacement_mm"][:, 2]).max() > 1e-4                    # it does bend


def test_what_does_not_bend_stays_a_plate():
    pull = [{"where": TIP, "force_n": (160, 0, 0)}]
    halves = [{"where": upper(23.999), "force_n": (80, 0, 0)}, {"where": lambda P: (P[:, 0] > 23.999) & (P[:, 2] < 1e-9), "force_n": (80, 0, 0)}]
    slide = [{"where": box(high=(0, None, None)), "move_mm": (0, None, None)}, {"where": box(high=(0, 0, -1)), "move_mm": (None, 0, None)}]      # the pin at one corner point carries nothing
    for loads in (pull, halves):
        r = C.cad_solve_stress(block(), **ALU, supports=slide, loads=loads)
        assert r["method"] == "plane_stress" and r["stress_mpa"][:, 0, 0] == pytest.approx(10.0, rel=1e-6)
    r = C.cad_solve_stress(block(), **ALU, supports=slide, loads=[{"where": lambda P: abs(P[:, 2]) > 0.999, "traction_mpa": (0.1, 0, 0)}], read_at_mm=[(0, 4, 0), (12, 4, 0)])
    assert r["method"] == "plane_stress" and r["load_n"] == pytest.approx([2 * 0.1 * 24 * 8, 0, 0])         # both flat faces pulled alike
    assert [q["stress_mpa"][0, 0] for q in r["read"]] == pytest.approx([2.4, 1.2], rel=0.02)
    with pytest.raises(ValueError, match="through the thickness"):
        C.cad_solve_stress(block(), **ALU, supports=slide, loads=[{"where": box(), "pressure_mpa": 5.0}], method="plane")


def test_a_point_outside_goes_to_the_nearest_place():
    """Bending in the plane, sx = 6 y: the nearest place of (-4, 4.375) is (0, 4.375) with 26.25 MPa, not a lower stress further on (review REV138A, 4)."""
    beam = {"outline_mm": [(0, -5), (24, -5), (24, 5), (0, 5)], "thickness_mm": 2}
    exact = lambda P: 6 / 70e3 * np.column_stack([P[:, 0] * P[:, 1], -0.5 * (P[:, 0] ** 2 + 0.25 * P[:, 1] ** 2), 0 * P[:, 0]])      # noqa: E731
    Q = np.array([(x, y, 1.0) for x in (-4.0, 28.0) for y in np.linspace(-4.75, 4.75, 39)] + [(-3, 9, 1), (12, 2.5, 100), (12, 2.5, 0.3)])
    r = C.cad_solve_stress(beam, young_mpa=70e3, poisson=0.25, supports=[{"where": box(high=(0, None, None)), "move_mm": exact}], edge_mm=4.0, read_at_mm=Q,
                           loads=[{"where": box(low=(24, None, None)), "traction_mpa": lambda P, n: np.column_stack([6 * P[:, 1], 0 * P[:, 0], 0 * P[:, 0]])}])
    near = np.clip(Q, [0, -5, 0], [24, 5, 2])
    assert np.array([q["at_mm"] for q in r["read"]]) == pytest.approx(near, abs=1e-9)
    assert [q["distance_mm"] for q in r["read"]] == pytest.approx(np.linalg.norm(near - Q, axis=1), abs=1e-9)
    assert [q["stress_mpa"][0, 0] for q in r["read"]] == pytest.approx(6 * near[:, 1], abs=1e-6)


def test_nearest_place_on_tetrahedra():
    """Against a dense search on the faces of a small mesh."""
    from scipy.spatial import Delaunay
    rng = np.random.default_rng(3)
    X = rng.random((40, 3))
    T = Delaunay(X).simplices
    r = {"X": X, "T": T, "S": np.einsum("ni,jk->njk", X[:, :1], np.eye(3)), "gap": X[:, 1]}
    hull = Delaunay(X).convex_hull
    W = rng.dirichlet(np.ones(3) * 0.5, 4000)
    for q in np.r_[rng.random((10, 3)) * 3 - 1, X.mean(0)[None]]:
        at, S, gap = C._read_at(r, q, (0, 1, 2), None)
        dense = np.linalg.norm(np.einsum("wa,fai->fwi", W, X[hull]) - q, axis=2).min()
        inside = Delaunay(X).find_simplex(q) >= 0
        assert np.linalg.norm(at - q) <= (1e-12 if inside else dense) and (inside or np.linalg.norm(at - q) > dense - 0.05)
        assert S[0, 0] == pytest.approx(at[0]) and gap == pytest.approx(at[1])


# --------------------------------------------------------------------------- #
# the chosen part of a surface is added up as it is, not in whole elements (review REV138C, 1)
# --------------------------------------------------------------------------- #
GLIDE = [{"where": box(high=(0, None, None)), "move_mm": (0, None, None)}, {"where": box(high=(0, 0, None)), "move_mm": (None, 0, None)}]


def strips(*zs, y=(0, 8), pull=8.0):
    """Strips of the end x = 24, between two heights and two sides; the traction is along x."""
    return [{"where": lambda P: (P[:, 0] > 24 - 1e-7) & (P[:, 1] >= y[0]) & (P[:, 1] <= y[1]) & np.any([(P[:, 2] >= a) & (P[:, 2] <= b) for a, b in zs], axis=0), "traction_mpa": (pull, 0, 0)}]


@pytest.mark.parametrize("zs", ([(-1, 1)], [(-1, -0.75), (0.75, 1)], [(-1, -0.64), (0.64, 1)], [(-0.05, 0.05)], [(-0.5, -0.47), (0.47, 0.5)]))
def test_strips_through_the_thickness_keep_their_force(zs):
    force = 8.0 * 8 * sum(b - a for a, b in zs)
    boxes = [{"where": box(low=(24, None, a), high=(None, None, b)), "traction_mpa": (8.0, 0, 0)} for a, b in zs]
    for loads in (strips(*zs), boxes):
        r = C.cad_solve_stress(block(), **ALU, supports=GLIDE, loads=loads, edge_mm=4.0, read_at_mm=[(12, 4, 0)])
        assert r["method"] == "plane_stress" and r["load_n"] == pytest.approx([force, 0, 0], rel=1e-6, abs=1e-6) and r["reactions_n"].sum(0) == pytest.approx([-force, 0, 0], rel=1e-6, abs=1e-6)
        assert r["read"][0]["stress_mpa"][0, 0] == pytest.approx(force / 16, rel=1e-5)
        assert any("% of the thickness" in w for w in r["warnings"]) == (zs != [(-1, 1)])


def test_uneven_strips_bend_and_are_calculated_as_a_solid():
    """0.20 mm at the lower and 0.36 mm at the upper edge: 35.84 N and 7.37 Nmm about the middle; both halves look alike from a few levels."""
    held = [{"where": box(high=(0, None, None)), "move_mm": (0, 0, 0)}]
    loads = strips((-1, -0.8), (0.64, 1))
    with pytest.raises(ValueError, match="bending"):
        C.cad_solve_stress(block(), **ALU, supports=held, loads=loads, method="plane")
    r = C.cad_solve_stress(block(), **ALU, supports=held, loads=loads, edge_mm=4.0, read_at_mm=[(12, 4, 1), (12, 4, -1)])
    force, moment = 8 * 8 * 0.56, 8 * 8 * (0.36 * 0.82 - 0.2 * 0.9)
    assert r["method"] == "solid" and "do not fit into the thickness" in r["method_reason"]
    assert r["load_n"] == pytest.approx([force, 0, 0], rel=1e-5, abs=1e-5) and r["reactions_n"].sum(0) == pytest.approx([-force, 0, 0], rel=1e-5, abs=1e-5)
    assert [q["stress_mpa"][0, 0] for q in r["read"]] == pytest.approx([force / 16 + moment * 6 / (8 * 4), force / 16 - moment * 6 / (8 * 4)], rel=0.03)


def test_a_piece_of_the_end_that_no_edge_ends_at():
    """From y = 1.3 to 2.9 of 8 mm: force and moment in the plane do not depend on the mesh."""
    y = (1.3, 2.9)
    force = 8.0 * 1.6 * 2
    exact = lambda at: force / 16 - force * (2.1 - 4) * (4 - at) * 12 / (2 * 8 ** 3)          # noqa: E731
    for edge in (1.7, 4.0, 7.0):
        for loads in (strips((-1, 1), y=y), [{"where": box(low=(24, y[0], None), high=(None, y[1], None)), "traction_mpa": (8.0, 0, 0)}]):
            r = C.cad_solve_stress(block(), **ALU, supports=ROOT_END, loads=loads, edge_mm=edge, read_at_mm=[(11, 1, 0), (11, 7, 0)], method="plane")
            assert r["load_n"][0] == pytest.approx(force, rel=1e-6)
            assert [q["stress_mpa"][0, 0] for q in r["read"]] == pytest.approx([exact(1), exact(7)], rel=0.02)


def test_places_that_look_for_the_end_themselves_and_loose_limits():
    """``x > x.max() - ...`` sees the outermost points in every call, and the 0.001 mm of the sides beside the end are not a load."""
    for where in (lambda P: P[:, 0] > P[:, 0].max() - 1e-6, lambda P: P[:, 0] > 23.999, box(low=(23.999, None, None))):
        r = C.cad_solve_stress(block(), **ALU, supports=GLIDE, loads=[{"where": where, "traction_mpa": (10.0, 0, 0)}])
        assert r["load_n"] == pytest.approx([160, 0, 0], rel=1e-9, abs=1e-6) and r["stress_mpa"][:, 0, 0] == pytest.approx(10.0, rel=1e-6)


def test_a_function_that_is_zero_on_a_part():
    pull = lambda P, n: np.column_stack([np.where(abs(P[:, 2]) >= 0.64, 8.0, 0.0), 0 * P[:, 0], 0 * P[:, 0]])          # noqa: E731
    r = C.cad_solve_stress(block(), **ALU, supports=GLIDE, loads=[{"where": TIP, "traction_mpa": pull}])
    assert r["method"] == "plane_stress" and r["load_n"][0] == pytest.approx(8 * 8 * 0.72, rel=1e-6)


def test_a_solid_takes_the_chosen_part_of_its_triangles():
    """A 0.3 mm strip across the end of a bar with 2 mm triangles, and a round patch: force and pressure from their area."""
    held = [{"where": box(high=(0, None, None)), "move_mm": (0, 0, 0)}]
    disc = lambda P: (P[:, 2] > 3 - 1e-6) & (np.hypot(P[:, 0] - 15, P[:, 1] - 4) <= 1.7)          # noqa: E731
    loads = [{"where": box(low=(24, None, 1.0), high=(None, None, 1.3)), "traction_mpa": (50.0, 0, 0)}, {"where": disc, "pressure_mpa": 3.0}]
    r = C.cad_solve_stress(block(t=6.0), **ALU, supports=held, loads=loads, edge_mm=2.5)
    want = [50 * 8 * 0.3, 0, -3 * np.pi * 1.7 ** 2]
    assert r["method"] == "solid" and r["load_n"] == pytest.approx(want, rel=1e-4, abs=1e-6) and -r["reactions_n"].sum(0) == pytest.approx(want, rel=1e-4, abs=1e-3)


def test_a_support_between_the_nodes_holds():
    """Two narrow supports, one of them between two nodes of the end: left out, the part would lean on the other alone."""
    end = lambda a, b: {"where": box(low=(None, a, None), high=(0, b, None)), "move_mm": (0, None, None)}          # noqa: E731
    pin = {"where": box(high=(0, 0, None)), "move_mm": (None, 0, None)}
    both = {"where": lambda P: (P[:, 0] < 1e-6) & ((P[:, 1] < 1e-6) | (abs(P[:, 1] - 6.71) < 0.05)), "move_mm": (0, None, None)}
    for supports in ([both, pin], [end(0, 0), end(6.66, 6.76), pin]):
        r = C.cad_solve_stress(block(), **ALU, supports=supports, loads=[{"where": TIP, "force_n": (160, 0, 0)}], edge_mm=4.0)
        assert r["reactions_n"][:, 0].sum() == pytest.approx(-160)
    assert r["reactions_n"][1, 0] == pytest.approx(-160 * 4 / 6.71, rel=0.12)
