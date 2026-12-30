"""Section topology, uncertainty and mesh-cut entry points. / 断面の輪、誤差幅、メッシュ切断経路の試験。"""
import json
import math
from types import SimpleNamespace

import numpy as np
import pytest

import fullseye as fs
from examples.section_dimensions import _right_angle_sheet, main as run_mesh_example
from test_sectiondims_115 import _turn, bent_sheet_ring, circle, rounded_rect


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


@pytest.mark.parametrize("scale", [0.01, 1., 10000.])
def test_thin_rotated_wall_and_corner_extremum(scale):
    tube = [_box(0, 0, 16, 12), _box(1, 1, 14, 10)[::-1]]
    rotated = [_turn(r*scale, .71, (3*scale, -2*scale)) for r in tube]
    result = fs.section_wall_thickness(rotated, noise_mm=0.)
    assert result["min_mm"]/scale == pytest.approx(1, abs=1e-8)
    assert result["max_mm"]/scale == pytest.approx(2*(2-math.sqrt(2)), abs=.006)
    assert len(result["max_at"]) == 2 and result["accepted"] <= result["samples"]
    r = fs.section_wall_thickness([_turn(_box(0, 0, 32, 0.00002)*scale, 1.13, (0, 0))], noise_mm=0.)
    assert r["min_mm"]/scale == pytest.approx(0.00002, abs=1e-9)


@pytest.mark.parametrize("declared", [False, True])
def test_noisy_sections_have_dimension_uncertainties(declared):
    sigma = .002
    rng = np.random.default_rng(192)
    kwargs = {"noise_mm": sigma} if declared else {}

    def jitter(r):
        return r + rng.normal(0, sigma, r.shape)

    ring, outside, inside, flat = bent_sheet_ring([16, 20, 24], [90, -75], 1.6, 2.5, step=.32)
    out = fs.bent_sheet([jitter(ring)], k_factor=.42, **kwargs)
    err = out["uncertainty"]
    assert out["noise_source"] == ("declared" if declared else "estimated")
    assert out["noise_mm"] == pytest.approx(sigma, rel=0 if declared else .65)
    assert abs(out["thickness_mm"]-1.6) < err["thickness_mm"] < .2
    assert abs(out["flat_length_mm"]-flat(.42)) < err["flat_length_mm"] < 2
    legs = sorted(zip(out["legs"], err["legs"]), key=lambda pair: pair[0]["straight_length_mm"])
    assert len(legs) == len(inside)
    for i, (leg, half) in enumerate(legs):
        assert abs(leg["inside_length_mm"]-inside[i]) < half["inside_length_mm"]
        assert abs(leg["outside_length_mm"]-outside[i]) < half["outside_length_mm"]
    assert len(out["bends"]) == len(err["bends"]) == len(inside) - 1
    for bend, half in zip(out["bends"], err["bends"]):
        assert abs(bend["inner_radius_mm"]-2.5) < half["inner_radius_mm"]
        assert abs(bend["outer_radius_mm"]-4.1) < half["outer_radius_mm"]

    wall = fs.section_wall_thickness([jitter(rounded_rect(24, 18, 4, step=.3)),
                                      jitter(rounded_rect(21, 15, 2.5, step=.3))], **kwargs)
    for key in ("min_mm", "max_mm"):
        assert abs(wall[key]-1.5) < wall["uncertainty"][key]

    holes = fs.section_holes([_box(0, 0, 20, 10), jitter(circle((3, 5), 2, 64)),
                              jitter(circle((10, 5), 1.5, 64))], **kwargs)
    assert abs(holes["ligament_mm"][0][1]-3.5) < holes["uncertainty"]["ligament_mm"][0][1]
    assert abs(holes["edge_distance_mm"][0]-1) < holes["uncertainty"]["edge_distance_mm"][0]


def test_unresolvable_bend_and_noise_parameters():
    ring, *_ = bent_sheet_ring([22, 18], [180], 2, 3, step=.3)
    with pytest.raises(ValueError, match="virtual sharp.*180-degree return"):
        fs.bent_sheet([ring], noise_mm=0.)
    with pytest.raises(ValueError, match="noise_mm"):
        fs.section_wall_thickness([_box(0, 0, 10, 2)], noise_mm=-.01)
    with pytest.raises(ValueError, match="opposite_deg"):
        fs.section_wall_thickness([_box(0, 0, 10, 2)], opposite_deg=181)
    with pytest.raises(ValueError, match="round_tol"):
        fs.section_holes([_box(0, 0, 10, 5)], round_tol=float("nan"))
    with pytest.raises(ValueError, match="point noise cannot be estimated.*noise_mm"):
        fs.section_wall_thickness([_box(0, 0, 12, 2)])


def test_sheet_tolerances_change_acceptance():
    ring = _right_angle_sheet(3, 2, 12, 8)
    ring[0, 0] += .07
    out = fs.bent_sheet([ring], thickness_tol=.05, straight_tol_deg=.8, noise_mm=.001)
    assert abs(out["thickness_mm"] - 2) <= out["uncertainty"]["thickness_mm"]
    with pytest.raises(ValueError, match="thickness varies"):
        fs.bent_sheet([ring], thickness_tol=.01, straight_tol_deg=.8, noise_mm=.001)
    with pytest.raises(ValueError, match="not parallel"):
        fs.bent_sheet([ring], thickness_tol=.05, straight_tol_deg=.05, noise_mm=.001)


@pytest.mark.parametrize("clip_last", [False, True])
@pytest.mark.parametrize("chord", [0., 5*(1-math.cos(math.pi/128))])
def test_cutoff_between_flanks_does_not_measure_the_missing_end(clip_last, chord):
    ring = _right_angle_sheet(3., 2., 12., 8.)
    far_corners = len(ring)//2
    ring[[0, -1], 1] += 1.5
    if clip_last:
        ring[[far_corners-1, far_corners], 0] += 1.
    else:
        ring = np.insert(ring, far_corners, [-8., 4.], axis=0)
    out = fs.bent_sheet([ring], noise_mm=0., chord_error_mm=chord, k_factor=.4)
    err = out["uncertainty"]
    assert out["thickness_mm"] == pytest.approx(2.)
    assert out["bends"][0]["inner_radius_mm"] == pytest.approx(3.)
    assert out["flat_length_mm"] is None and err["flat_length_mm"] is None
    legs = sorted(zip(out["legs"], err["legs"]), key=lambda pair: -abs(pair[0]["direction_deg"]-90.))
    for key, truth in (("straight_length_mm", 8.), ("inside_length_mm", 11.), ("outside_length_mm", 13.)):
        assert legs[1][0][key] is None and legs[1][1][key] is None
        if clip_last:
            assert legs[0][0][key] is None and legs[0][1][key] is None
        else:
            assert abs(legs[0][0][key]-truth) <= legs[0][1][key]


def test_gapped_arc_chord_does_not_become_an_extra_bend():
    radius, thickness, a, b = 2., 1.5, 16., 15.
    theta = (np.pi/2)*np.r_[np.linspace(0., .31, 10), np.linspace(.69, 1., 8)]
    arc = np.column_stack([np.cos(theta), np.sin(theta)])
    faces = [np.vstack([np.c_[np.full(6, rad), np.linspace(-a, -1., 6)],
                        rad*arc, np.c_[np.linspace(-1., -b, 6), np.full(6, rad)]])
             for rad in (radius+thickness, radius)]
    middle = radius+thickness/2
    outline = np.vstack([faces[0], [-b, middle], faces[1][::-1], [middle, -a]])
    result = fs.bent_sheet([outline], noise_mm=0., k_factor=.4)
    bend, = result["bends"]
    assert bend["angle_deg"] == pytest.approx(90.)
    assert bend["inner_radius_mm"] == pytest.approx(radius)
    assert result["thickness_mm"] == pytest.approx(thickness)
    assert result["flat_length_mm"] == pytest.approx(a+b+np.pi/2*(radius+.4*thickness))


def test_chord_allowance_does_not_hide_observed_bend_departures():
    """Point samples still show the arc. / 矢高の許容値が大きくても実測点は円弧を示す。"""
    thickness = 2.5
    ring, *_ = bent_sheet_ring([12., 15.], [35.], thickness, 1.8, step=.3)
    out = fs.section_wall_thickness([ring], noise_mm=0., chord_error_mm=.25)
    assert out["dimension"] == "wall_thickness"
    for key in ("min_mm", "max_mm"):
        assert abs(out[key]-thickness) <= out["uncertainty"][key]


def test_developed_length_covers_noise_in_shared_end_samples():
    ring, _, _, flat = bent_sheet_ring([8., 10.], [75.], 1.6, 2.4, step=.62)
    sigma, k = .011, .38
    ring += np.random.default_rng(214).normal(0., sigma, ring.shape)
    result = fs.bent_sheet([ring], noise_mm=sigma, k_factor=k)
    assert abs(result["flat_length_mm"]-flat(k)) <= result["uncertainty"]["flat_length_mm"]


def test_sampled_end_allows_axial_jitter_at_the_middle():
    """A noisy cap remains measurable. / 端面の中点に雑音があっても長さを測れる。"""
    straight = [16., 21.]
    ring, outside, inside, flat = bent_sheet_ring(straight, [75.], 1.6, 2.4, step=.62)
    sigma, k = .015, .39
    ring[-1, 0] -= 3.75*sigma
    result = fs.bent_sheet([ring], noise_mm=sigma, k_factor=k)
    half = result["uncertainty"]
    assert abs(result["flat_length_mm"]-flat(k)) <= half["flat_length_mm"]
    legs = sorted(zip(result["legs"], half["legs"]), key=lambda pair: pair[0]["straight_length_mm"])
    keys = ("straight_length_mm", "inside_length_mm", "outside_length_mm")
    assert len(legs) == len(straight)
    for (leg, error), values in zip(legs, zip(straight, inside, outside)):
        assert all(abs(leg[key]-truth) <= error[key] for key, truth in zip(keys, values))


@pytest.mark.parametrize("sigma", [0., .008])
def test_two_sharp_corners_resolve_each_sheet_end_with_wider_intervals(sigma):
    straight = [8., 11.]
    ring, outside, inside, flat = bent_sheet_ring(straight, [75.], 1.6, 2.4, step=.48)
    cap_midpoints = [len(ring)//2-1, len(ring)-1]
    ring += np.random.default_rng(214).normal(0., sigma, ring.shape)
    full = fs.bent_sheet([ring], noise_mm=sigma, k_factor=.39)
    sparse = fs.bent_sheet([np.delete(ring, cap_midpoints, axis=0)], noise_mm=sigma, k_factor=.39)
    ref = sorted(zip(straight, inside, outside))
    keys = ("straight_length_mm", "inside_length_mm", "outside_length_mm")
    for out in (full, sparse):
        legs = sorted(zip(out["legs"], out["uncertainty"]["legs"]), key=lambda pair: pair[0][keys[0]])
        assert len(legs) == len(ref)
        for (leg, half), values in zip(legs, ref):
            assert all(abs(leg[key]-truth) <= half[key] for key, truth in zip(keys, values))
        assert abs(out["flat_length_mm"]-flat(.39)) <= out["uncertainty"]["flat_length_mm"]
    assert sparse["uncertainty"]["flat_length_mm"] > full["uncertainty"]["flat_length_mm"]


@pytest.mark.parametrize("rounded", [False, True])
def test_supported_terminal_flats_do_not_certify_a_skew_or_rounded_closure(rounded):
    ring, *_ = bent_sheet_ring([8., 11.], [75.], 1.6, 2.4, step=.48)
    if rounded:
        theta = np.linspace(0., np.pi, 7)[1:-1]
        ring = np.vstack([ring[:-1], .8*np.column_stack([-np.sin(theta), np.cos(theta)])])
        with pytest.raises(ValueError, match="does not fit paired tangent bends and square ends"):
            fs.bent_sheet([ring], noise_mm=0., k_factor=.39)
        return
    ring[0, 0] -= .45
    ring = ring[:-1]
    result = fs.bent_sheet([ring], noise_mm=0., k_factor=.39)
    assert result["thickness_mm"] == pytest.approx(1.6)
    assert result["flat_length_mm"] is None
    assert sum(leg["straight_length_mm"] is None for leg in result["legs"]) == 1


def test_facade_ledger_help_and_mesh_example():
    import typed_catalog

    for name in ("section_wall_thickness", "section_holes", "bent_sheet"):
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
    data = {"rings": [_box(0, 0, 12, 2)]}
    assert fs.ledger.section_wall_thickness(data, noise_mm=0)["max_mm"] == pytest.approx(2.)
    measured, _warnings = fs.op_run("section_wall_thickness", data, noise_mm=0)
    assert measured["min_mm"] == pytest.approx(2.)
    run_mesh_example()


def test_cli_help_reads_live_ledger(monkeypatch, capsys):
    import api
    import imgevolve

    monkeypatch.setattr(api, "_shipped_index", lambda: {})
    assert imgevolve.cmd_has(SimpleNamespace(op="section_holes")) == 0
    msg = capsys.readouterr().out
    assert "IMPLEMENTED (typed ledger)" in msg and "module=sectiondims" in msg
