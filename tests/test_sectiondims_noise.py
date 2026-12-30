"""Section topology, uncertainty and mesh-cut entry points. / 断面の輪、誤差幅、メッシュ切断経路の試験。"""
import json
import math
from types import SimpleNamespace

import numpy as np
import pytest

import fullseye as fs
from examples.section_dimensions import main as run_mesh_example
from test_sectiondims_115 import circle


def _box(x, y, w, h):
    return np.array([[x, y], [x+w, y], [x+w, y+h], [x, y+h]])


def test_rings_keep_their_own_parent_and_signed_clearance():
    angles = (np.arange(32)+.5)*(2*np.pi/32)
    hole = np.column_stack([np.cos(angles), np.sin(angles)])
    edge = (1 + math.cos(math.pi/32))/2
    # 多角形の隙間は正、当てた円の隙間は負 / The chord clears the edge, the fitted circle overlaps it.
    plate = _box(-4, -3, 4+edge, 6)
    another = _box(8, -4, 8, 8)
    result = fs.section_holes([hole[::-1], another, circle((12, 0), 2, 64), plate[::-1]], noise_mm=0)
    assert [h["ring"] for h in result["holes"]] == [0, 2]
    assert result["edge_distance_mm"] == pytest.approx([edge-1, 2])
    assert result["edge_distance_mm"][0] < 0
    assert result["centre_distance_mm"][0][1] == pytest.approx(12)
    assert result["ligament_mm"] == [[None, None], [None, None]]
    json.dumps(result, allow_nan=False)


def test_nested_island_is_material_and_invalid_cuts_fail_closed():
    rings = [_box(-10, -10, 20, 20), _box(-7, -7, 14, 14), _box(-4, -4, 8, 8), circle((0, 0), 2, 64)]
    r = fs.section_holes({"rings": rings, "lines": []}, noise_mm=0)
    assert r["holes"][0]["ring"] == 3
    assert r["other_inner_rings"] == 1
    assert r["edge_distance_mm"] == pytest.approx([2])
    with pytest.raises(ValueError, match="open lines.*Repair the mesh"):
        fs.section_holes({"rings": rings, "lines": [[[8, 0], [9, 0]]]})
    for x in (-2, -1):
        with pytest.raises(ValueError, match="cross or touch"):
            fs.section_holes([_box(0, 0, 10, 10), _box(x, 1, 2, 2), circle((7, 7), 1, 64)])


def test_uncertain_roundness_preserves_other_hole_dimensions():
    outer = _box(0, 0, 26, 10)
    near_limit = circle((5, 5), 2, 16)
    unresolved = circle((13, 5), 2, 15)
    clear = circle((21, 5), 2, 64)
    result = fs.section_holes([outer, near_limit, unresolved, clear], noise_mm=.002)
    assert [h["ring"] for h in result["holes"]] == [1, 2, 3]
    assert [h["roundness_resolved"] for h in result["holes"]] == [False, False, True]
    assert [h["ring"] for h in result["unresolved_inner_rings"]] == [1, 2]
    assert result["ligament_mm"][0] == pytest.approx([None, 4, 12])
    h = fs.section_holes([outer, unresolved], noise_mm=.002)
    assert h["holes"][0]["diameter_mm"] == pytest.approx(4)
    assert "finer cut" in h["unresolved_inner_rings"][0]["reason"]


@pytest.mark.parametrize("declared", [False, True])
def test_noisy_sections_have_dimension_uncertainties(declared):
    sigma = .002
    rng = np.random.default_rng(192)
    kwargs = {"noise_mm": sigma} if declared else {}

    def jitter(r):
        return r + rng.normal(0, sigma, r.shape)

    holes = fs.section_holes([_box(0, 0, 20, 10), jitter(circle((3, 5), 2, 64)),
                              jitter(circle((10, 5), 1.5, 64))], **kwargs)
    assert abs(holes["ligament_mm"][0][1]-3.5) < holes["uncertainty"]["ligament_mm"][0][1]
    assert abs(holes["edge_distance_mm"][0]-1) < holes["uncertainty"]["edge_distance_mm"][0]


def test_invalid_round_tolerance_refuses():
    with pytest.raises(ValueError, match="round_tol"):
        fs.section_holes([_box(0, 0, 10, 5)], round_tol=float("nan"))


def test_facade_ledger_help_and_mesh_example():
    import typed_catalog

    name = "section_holes"
    assert name in fs.__all__
    spec = fs.op_assist(name, measure=False)
    assert spec["module"] == "sectiondims"
    assert spec["params"][0]["name"] == "rings" and spec["params"][0]["sort"] == "table"
    noise = next(p for p in spec["params"] if p["name"] == "noise_mm")
    assert noise["kind"] == "number" and noise["unit"] == "mm"
    assert next(p for p in spec["params"] if p["name"] == "chord_error_mm")["unit"] == "mm"
    row = next(row for row in typed_catalog.catalog() if row[0] == name)
    assert row[1:4] == ("solidconv", ["table"], "table")
    sample, _warnings = fs.op_run(name)
    assert sample["noise_mm"] == 0 and sample["uncertainty"]
    run_mesh_example()


def test_cli_help_reads_live_ledger(monkeypatch, capsys):
    import api
    import imgevolve

    monkeypatch.setattr(api, "_shipped_index", lambda: {})
    assert imgevolve.cmd_has(SimpleNamespace(op="section_holes")) == 0
    msg = capsys.readouterr().out
    assert "IMPLEMENTED (typed ledger)" in msg and "module=sectiondims" in msg
