# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""解析的な変形の検出と棄却 / Recover analytic deformation and reject insufficient evidence."""
from __future__ import annotations

import numpy as np
import pytest
from scipy.interpolate import RegularGridInterpolator

import fullseye as fs
from examples.shape_match_deform import (
    SCENE_CENTER, SCENE_SHAPE, TEMPLATE_CENTER, TEMPLATE_SHAPE, field_truth, render, rotation,
)
from examples.shape_match_deform_inspect import PLATES, render as render_plate
from shapematch import (
    _deformable_rigid_motion, _distinct_deformable_hits, create_shape_model, find_shape_model,
    set_shape_model_origin,
)


@pytest.fixture(scope="module")
def model():
    return create_shape_model(render(TEMPLATE_SHAPE, TEMPLATE_CENTER))


def test_deformed_match_recovers_signed_bend_and_stretch(model):
    scene = render(SCENE_SHAPE, SCENE_CENTER, bend=-9, stretch=0.04, angle=-10, noise=2)
    result = fs.ledger.find_deformable_shape_model(model, scene, angles=(-20, -10, 0))
    assert result["found"]
    assert result["angle"] == -10
    assert result["explained_fraction"] > 0.85
    field = result["displacement"]
    truth = field_truth(result, SCENE_CENTER, -9, 0.04, -10)
    assert np.sqrt(np.mean(np.sum((field - truth)**2, axis=-1))) < 4
    local = field @ rotation(-10)
    mid = local[len(local) // 2]
    assert mid[len(mid) // 2, 0] < (mid[0, 0] + mid[-1, 0]) / 2 - 4
    assert mid[-1, 1] - mid[0, 1] > 4
    assert result["max_displacement"] == pytest.approx(np.linalg.norm(field, axis=-1).max())
    assert result["max_displacement"] <= 16


def test_rigid_pose_and_score_preserved(model):
    scene = render(SCENE_SHAPE, SCENE_CENTER)
    rigid = find_shape_model(model, scene)
    result = fs.ledger.find_deformable_shape_model(model, scene)
    assert result["found"] and rigid["found"]
    assert (result["row"], result["col"], result["angle"], result["score"]) == (
        rigid["row"], rigid["col"], rigid["angle"], rigid["score"])
    assert result["max_displacement"] == 0
    assert result["pose_angle"] == result["angle"]
    np.testing.assert_array_equal(result["displacement"], 0)
    assert result["trained_edges_confirmed"] is result["field_confirmed"] is True
    assert result["matches"][0]["trained_edges_confirmed"] is result["matches"][0]["field_confirmed"] is True
    assert result["unconfirmed_parts"] == []


def test_rigid_fine_texture_survives_the_smoothed_edge_verifier():
    r, c = np.ogrid[-31:32, -72:73]
    plate = ((r + 0.08 * c) / 19)**2 + (c / 63)**2 < 1
    texture = 0.70 + 0.22 * np.cos(2 * np.pi * c / 3) - 0.16 * np.sin(2 * np.pi * (r + 0.19 * c) / 3.4)
    template = np.clip(np.where(plate, texture, 0.12), 0, 1)
    scene = np.pad(template, ((37, 64), (53, 27)), constant_values=0.12)
    model = create_shape_model(template)
    rigid = find_shape_model(model, scene)
    assert rigid["found"] and rigid["score"] > 0.99
    for settings in ({}, {"max_displacement": 0}):
        hit = fs.ledger.find_deformable_shape_model(model, scene, **settings)
        assert hit["found"] and (hit["row"], hit["col"]) == (68, 125)
        assert hit["score"] == rigid["score"] and hit["missing_edge_fraction"] == 0
        np.testing.assert_array_equal(hit["displacement"], 0)


def test_supported_rigid_motion_is_reassigned_to_the_pose():
    nodes = np.stack(np.meshgrid([-9, 0, 9], [-27, -9, 9, 27], indexing="ij"), axis=-1)
    points = nodes.reshape(-1, 2)
    frame = rotation(8).T
    turned = rotation(4.5).T
    translation = np.array([67.9, 103.4])
    moved = np.array([1.7, -2.4])
    unobserved = np.zeros_like(nodes, dtype=float)
    unobserved[:, -1] = [8, -5]
    grid = nodes @ (turned - frame) + moved + unobserved
    weight = np.ones(nodes.shape[:2])
    weight[:, -1] = 0
    residual, offset, fitted_frame, turn = _deformable_rigid_motion(
        grid, nodes, points @ frame + translation, grid.reshape(-1, 2), translation, frame, weight.ravel())
    assert turn == pytest.approx(-3.5)
    np.testing.assert_allclose(fitted_frame, turned, atol=1e-12)
    np.testing.assert_allclose(offset, translation + moved, atol=1e-12)
    np.testing.assert_allclose(residual, unobserved, atol=1e-12)
    np.testing.assert_allclose(nodes @ fitted_frame + offset + residual, nodes @ frame + translation + grid)


def test_saved_model_preserves_a_rotated_taught_origin(model):
    taught = set_shape_model_origin(model, 35.5, 105.25)
    saved = {key: value.tolist() if isinstance(value, np.ndarray) else value for key, value in taught.items()}
    scene = render(SCENE_SHAPE, SCENE_CENTER, angle=12)
    result, notes = fs.op_run("find_deformable_shape_model", saved, scene, angles=(12,), strict=True)
    expected = (np.array(taught["origin"]) - TEMPLATE_CENTER) @ rotation(12).T + SCENE_CENTER
    assert result["found"] and notes == []
    np.testing.assert_allclose([result["row"], result["col"]], expected, atol=0.25)


def test_occlusion_and_motion_bounds(model):
    scene = render(SCENE_SHAPE, SCENE_CENTER, bend=12, stretch=0.04, hidden=0.30,
                   clutter=True, noise=8, seed=731, angle=6, contrast=0.46)
    angles = (0, 6, 12)
    result = fs.ledger.find_deformable_shape_model(model, scene, angles=angles)
    assert result["found"]
    assert 0.55 <= result["explained_fraction"] < 0.9
    assert not fs.ledger.find_deformable_shape_model(model, scene, angles=angles, min_explained=0.95)["found"]
    assert not fs.ledger.find_deformable_shape_model(
        model, scene, angles=angles, max_displacement=1, max_slope=0.025)["found"]
    field = result["displacement"]
    for i, key in enumerate(("grid_rows", "grid_cols")):
        assert np.linalg.norm(np.diff(field, axis=i), axis=-1).max() <= np.diff(result[key]).min() * 0.25 + 1e-10


def test_no_pose_or_field_without_support(model):
    scene = render(SCENE_SHAPE, SCENE_CENTER, present=False, clutter=True, noise=8)
    result = fs.ledger.find_deformable_shape_model(model, scene)
    assert result["found"] is False
    assert result["row"] is None and result["col"] is None and result["angle"] is None
    assert result["displacement"] is None and result["max_displacement"] is None
    assert result["supported"] is None and result["matches"] == []
    assert result["explained_fraction"] < 0.55
    assert result["trained_edges_confirmed"] is result["field_confirmed"] is False
    assert result["unconfirmed_parts"] == []
    assert result["shape_departures"] == []


def test_part_pose_can_have_an_unconfirmed_bore():
    r, c = np.ogrid[-34:35, -110:111]
    shell = (c / 98)**6 + ((r - 0.04 * c) / 22)**6 < 1
    bore = ((r + 3) / 7)**2 + ((c - 26) / 10)**2 < 1
    slot = (r + 3)**2 + np.maximum(np.abs(c - 26) - 9, 0)**2 < 4**2
    pilot = (r - 7)**2 + (c + 48)**2 < 5**2
    template = np.where(shell & ~bore & ~pilot, 0.8, 0.12)
    model = create_shape_model(template)
    match = fs.ledger.find_deformable_shape_model
    correct = np.pad(template, ((22, 23), (47, 32)), constant_values=0.12)
    substituted = np.pad(np.where(shell & ~slot & ~pilot, 0.8, 0.12), ((22, 23), (47, 32)), constant_values=0.12)
    assert match(model, correct)["trained_edges_confirmed"]
    hit = match(model, substituted)
    assert hit["found"] and (hit["row"], hit["col"]) == (56, 157)
    assert hit["trained_edges_confirmed"] is hit["field_confirmed"] is False
    bore_parts = [p for p in hit["unconfirmed_parts"] if np.linalg.norm(np.subtract(p["center"], [31, 136])) < 3]
    assert bore_parts and all(p["length"] >= 30 and p["support"] < 0.8 for p in bore_parts)


def test_hidden_and_cut_rigid_parts_retain_the_pose(model):
    scene = render(SCENE_SHAPE, SCENE_CENTER)
    hidden = scene.copy()
    hidden[:, SCENE_CENTER[1] + 77:] = 0.16
    cut = SCENE_CENTER[1] - 61
    clipped = scene[:, cut:]
    for picture, expected in ((hidden, SCENE_CENTER), (clipped, (SCENE_CENTER[0], SCENE_CENTER[1] - cut))):
        hit = fs.ledger.find_deformable_shape_model(model, picture)
        assert hit["found"] and hit["partly_seen"]
        assert hit["trained_edges_confirmed"] is hit["field_confirmed"] is False and hit["unconfirmed_parts"]
        np.testing.assert_allclose([hit["row"], hit["col"]], expected, atol=0.5)
        np.testing.assert_array_equal(hit["displacement"], 0)


def test_shape_model_explains_when_the_rotated_canvas_does_not_fit(model):
    scene = model["template"][:25, :40]
    miss = find_shape_model(model, scene, angles=(5, 15))
    assert miss["found"] is False and (miss["row"], miss["col"], miss["score"]) == (-1, -1, 0.0)
    assert "No rotated template" in miss["note"]
    miss = find_shape_model(model, np.zeros(SCENE_SHAPE), angles=(5, 15))
    assert miss["found"] is False and "note" not in miss


def test_similar_outer_edge_without_holes_is_rejected(model):
    scene = render(SCENE_SHAPE, SCENE_CENTER, present=False, decoy=True, angle=6)
    assert find_shape_model(model, scene, angles=(6,))["found"]
    result = fs.ledger.find_deformable_shape_model(model, scene, angles=(6,))
    assert result["score"] > 0.5 and result["explained_fraction"] > 0.55
    assert not result["found"] and result["displacement"] is None
    target = render(SCENE_SHAPE, SCENE_CENTER, angle=6)
    assert fs.ledger.find_deformable_shape_model(model, target, angles=(6,))["found"]


@pytest.mark.parametrize("radius", [5, 11])
def test_filled_opening_is_rejected_with_surrounding_edges_visible(radius):
    r, c = np.ogrid[-46:47, -123:124]
    plate = (c / 114)**4 + ((r - 0.035 * c) / 27)**4 <= 1
    bore = np.abs(c - 37) / (1.5 * radius) + np.abs(r - 5) / radius < 1
    pilot = np.abs(c + 44) / 14 + np.abs(r + 8) / 8 < 1
    template = np.where(plate & ~bore & ~pilot, 0.84, 0.12)
    model = create_shape_model(template)
    match = fs.ledger.find_deformable_shape_model
    assert match(model, template)["found"]
    filled = np.where(plate & ~pilot, 0.84, 0.12)
    assert find_shape_model(model, filled)["score"] > 0.8
    result = match(model, filled)
    assert not result["found"] and result["matches"] == []
    assert result["missing_edge_fraction"] is None
    covered = np.where(np.abs(c - 37) > 1.5 * radius + 2, template, 0.12)
    result = match(model, covered)
    assert result["found"] and result["partly_seen"]
    assert result["missing_edge_fraction"] == 1 - result["explained_fraction"]


@pytest.mark.parametrize("angle", [-9, 0, 9])
@pytest.mark.parametrize("bend", [9, 12])
def test_refined_ranking_recovers_the_true_angle(model, angle, bend):
    scene = render(SCENE_SHAPE, SCENE_CENTER, bend=bend, angle=angle)
    hit = fs.ledger.find_deformable_shape_model(model, scene, angles=(-9, 0, 9))
    assert hit["found"] and hit["angle"] == angle
    interp = RegularGridInterpolator((hit["grid_rows"], hit["grid_cols"]), hit["displacement"])
    center = [hit["row"], hit["col"]] + interp([TEMPLATE_CENTER])[0]
    expected = SCENE_CENTER + rotation(angle) @ [bend, 0]
    np.testing.assert_allclose(center, expected, atol=2)
    truth = field_truth(hit, SCENE_CENTER, bend, 0, angle)
    np.testing.assert_allclose(hit["displacement"][hit["supported"]], truth[hit["supported"]], atol=3)


def test_large_bend_and_saturated_field_are_refused(model):
    match = fs.ledger.find_deformable_shape_model
    legal = render(SCENE_SHAPE, SCENE_CENTER, bend=12)
    hit = match(model, legal, max_displacement=10)
    assert hit["found"] and 9 < hit["max_displacement"] < 10
    assert hit["trained_edges_confirmed"] is True and hit["field_confirmed"] is False
    clear = match(model, legal, max_displacement=11)
    assert clear["trained_edges_confirmed"] is clear["field_confirmed"] is True
    np.testing.assert_allclose(clear["displacement"], hit["displacement"], rtol=0, atol=1e-12)
    saturated = match(model, legal, max_displacement=8)
    assert not saturated["found"] and saturated["explained_fraction"] > 0.95
    slope_limited = match(model, legal, max_slope=0.12)
    assert not slope_limited["found"] and slope_limited["explained_fraction"] > 0.95
    misfit = match(model, render(SCENE_SHAPE, SCENE_CENTER, bend=28))
    assert not misfit["found"] and misfit["explained_fraction"] > 0.55


def test_hidden_end_can_match_but_misaligned_visible_end_is_refused(model):
    scene = render(SCENE_SHAPE, SCENE_CENTER, bend=8)
    cut = SCENE_CENTER[1] + 62
    shifted = scene.copy()
    shifted[:, cut:] = np.roll(scene[:, cut:], 10, axis=0)
    match = fs.ledger.find_deformable_shape_model
    misfit = match(model, shifted)
    assert not misfit["found"] and misfit["explained_fraction"] > 0.75
    hidden = scene.copy()
    hidden[:, cut:] = 0.16
    hit = match(model, hidden)
    assert hit["found"] and hit["partly_seen"] and hit["visible_ends"] == (True, False)
    assert hit["supported"][:, 0].all() and not hit["supported"][:, -1].any()
    assert match(model, scene)["visible_ends"] == (True, True)


def test_middle_occlusion_marks_extrapolated_nodes(model):
    scene = render(SCENE_SHAPE, SCENE_CENTER, bend=12)
    c = SCENE_CENTER[1]
    scene[:, c - 30:c + 30] = 0.16
    hit = fs.ledger.find_deformable_shape_model(model, scene)
    assert hit["found"] and hit["partly_seen"] and hit["visible_ends"] == (True, True)
    assert hit["supported"].dtype == bool and hit["supported"].shape == hit["displacement"].shape[:2]
    hidden = np.abs(hit["grid_cols"] - TEMPLATE_CENTER[1]) < 20
    assert hidden.any() and not hit["supported"][:, hidden].any()
    assert hit["supported"][:, [0, -1]].all()


def test_only_matching_the_larger_component_is_insufficient():
    r, c = np.ogrid[:95, :151]
    major = ((r - 28) / 15)**2 + ((c - 75) / 57)**2 <= 1
    separate = ((r - 70) / 9)**2 + ((c - 79) / 23)**2 <= 1
    partial = np.where(major, 0.84, 0.16)
    template = partial + 0.68 * separate
    model = create_shape_model(template)
    match = fs.ledger.find_deformable_shape_model
    assert match(model, template)["found"]
    miss = match(model, partial)
    assert not miss["found"] and miss["explained_fraction"] > 0.6


def test_multiple_distinct_matches_and_ambiguity(model):
    template = model["template"]
    scene = np.full((310, 560), 0.16)
    starts = [(8, 12), (107, 303), (207, 62)]
    h, w = template.shape
    for r, c in starts:
        scene[r:r + h, c:c + w] = template
    match = fs.ledger.find_deformable_shape_model
    single = match(model, scene)
    assert len(single["matches"]) == 1 and not single["ambiguous"]
    full = match(model, scene, max_matches=5)
    assert len(full["matches"]) == len(starts) and not any(hit["ambiguous"] for hit in full["matches"])
    assert {(hit["row"], hit["col"]) for hit in full["matches"]} == {
        (r + TEMPLATE_CENTER[0], c + TEMPLATE_CENTER[1]) for r, c in starts}
    assert (full["row"], full["col"], full["score"]) == tuple(
        full["matches"][0][key] for key in ("row", "col", "score"))
    assert not match(model, template)["ambiguous"]


def test_refinement_can_rank_a_different_part_first(model):
    decoy = model["template"].copy()
    decoy[51:68, 172:189] = 0.81
    scene = np.full((230, 560), 0.16)
    h, w = decoy.shape
    scene[8:8 + h, 12:12 + w] = decoy
    scene[107:107 + h, 303:303 + w] = render(TEMPLATE_SHAPE, TEMPLATE_CENTER, bend=12)
    assert find_shape_model(model, scene)["col"] == 12 + TEMPLATE_CENTER[1]
    hit = fs.ledger.find_deformable_shape_model(model, scene)
    assert hit["found"] and hit["col"] == pytest.approx(303 + TEMPLATE_CENTER[1], abs=0.25)


def test_equivalent_angles_flag_ambiguity_without_duplicating_the_part():
    r, c = np.ogrid[-18:19, -65:66]
    template = np.where((r / 13)**2 + (c / 57)**2 <= 1, 0.8, 0.2)
    model = create_shape_model(template)
    hit = fs.ledger.find_deformable_shape_model(model, template, angles=(180, 0), max_matches=2)
    assert hit["found"] and hit["angle"] == 180 and hit["ambiguous"]
    assert len(hit["matches"]) == 1


@pytest.mark.parametrize("score, ambiguous", [(0.985, True), (0.975, False)])
def test_voting_edges_control_suppression_and_the_ambiguity_margin(score, ambiguous):
    x = np.arange(80)
    edges = np.column_stack([np.full_like(x, 25), x])
    hits = [(dict(score=1.0, angle=0), edges, True),
            (dict(score=0.99, angle=0), edges + [3, 0], True),
            (dict(score=score, angle=180), edges[::-1], True)]
    matches = _distinct_deformable_hits(hits, np.array([25, 80]), max_matches=3)
    assert [(item["score"], item["ambiguous"]) for item in matches] == [(1.0, ambiguous), (0.99, False)]


def test_verified_rigid_pose_survives_a_saturated_fit_on_the_same_edges():
    c = np.arange(80)
    edges = np.column_stack([np.full_like(c, 25), c])
    warp = dict(score=0.99, angle=0)
    rigid = dict(score=0.8, angle=0, _rigid_evidence=0.94)
    hits = [(warp, edges, False), (rigid, edges, True)]
    assert _distinct_deformable_hits(hits, np.array([25, 80]), 1) == [dict(score=0.8, angle=0, ambiguous=False)]
    hits[0] = (dict(warp, _missing_enclosed=True), edges, False)
    assert _distinct_deformable_hits(hits, np.array([25, 80]), 1) == []


def test_exact_even_scene_and_rotated_narrow_scene(model):
    match = fs.ledger.find_deformable_shape_model
    template = model["template"][:-1, :-1]
    hit = match(create_shape_model(template), template)
    assert hit["found"] and (hit["row"], hit["col"]) == tuple(np.array(template.shape) // 2)
    narrow = np.pad(np.rot90(model["template"]), ((7, 7), (8, 8)), constant_values=0.16)
    hit = match(model, narrow, angles=(0, 90))
    assert hit["found"] and (hit["row"], hit["col"], hit["angle"]) == (123, 58, 90)


def test_visible_edge_footprint_fits_a_crop_smaller_than_the_template(model):
    template = model["template"]
    row, col = TEMPLATE_CENTER
    tight = template[row - 38:row + 39, col - 101:col + 102]
    assert all(np.array(tight.shape) < template.shape)
    for angle, scene in ((0, tight), (90, np.rot90(tight))):
        hit = fs.ledger.find_deformable_shape_model(model, scene, angles=(angle,))
        assert hit["found"] and hit["score"] > 0.98
        assert (hit["row"], hit["col"]) == tuple(np.array(scene.shape) // 2)


@pytest.mark.parametrize("kwargs", [{"max_displacement": -1}, {"max_slope": np.nan},
                                  {"min_explained": 1.1}, {"angles": ()}, {"angles": ("5",)},
                                  {"max_displacement": 10**400}, {"max_matches": 0},
                                  {"max_matches": 1.5}, {"grid_pitch": np.nan}, {"smooth_sigma": -1}])
def test_bad_match_settings_raise(model, kwargs):
    with pytest.raises(ValueError):
        fs.ledger.find_deformable_shape_model(model, model["template"], **kwargs)
    assert fs.ledger.find_deformable_shape_model(model, model["template"])["found"]


def test_rejects_bad_model_and_image(model):
    with pytest.raises(ValueError, match="edge points"):
        fs.ledger.find_deformable_shape_model(dict(model, pts=[[-1, 0]]), model["template"])
    with pytest.raises(ValueError, match="non-finite"):
        fs.ledger.find_deformable_shape_model(model, np.full((3, 3), np.nan))


def test_bad_pixel_and_masked_rows_raise_but_plain_rows_work(model):
    match = fs.ledger.find_deformable_shape_model
    template = model["template"]
    masked = np.ma.array(template, mask=template > 0.5)
    for image in (masked, list(masked)):
        with pytest.raises(ValueError, match="masked"):
            match(model, image)
    bad = template.astype(object)
    bad[0, 0] = object()
    with pytest.raises(ValueError, match="real numbers"):
        match(model, bad)
    legal = np.ma.array(template, mask=False)
    hit = match(model, list(legal))
    assert hit["found"] and (hit["row"], hit["col"]) == TEMPLATE_CENTER


def test_grey_plug_weakens_trained_edges_under_uniform_exposure_change():
    plate = PLATES[0]
    model = create_shape_model(render_plate(plate))
    match = fs.ledger.find_deformable_shape_model
    assert match(model, render_plate(plate, gain=0.74, bias=0.07))["trained_edges_confirmed"]
    plugged = render_plate(plate, kind="plug", size=12, gain=0.74, bias=0.07)
    hit = match(model, plugged)
    assert hit["found"] and hit["explained_fraction"] > 0.98 and hit["field_confirmed"]
    assert not hit["trained_edges_confirmed"]
    center = np.array(plugged.shape) // 2 + plate.bores[1][:2]
    weak = [p for p in hit["unconfirmed_parts"] if p.get("reason") == "low_contrast"]
    assert weak
    assert any(np.linalg.norm(np.subtract(p["center"], center)) < 2 and p["support"] < 0.5 for p in weak)


def test_closed_bore_departure_is_measured_against_the_surrounding_bow():
    plate = PLATES[0]
    template = render_plate(plate)
    model = create_shape_model(template)
    match = fs.ledger.find_deformable_shape_model
    assert match(model, render_plate(plate, bend_pct=3))["shape_departures"] == []
    oval = match(model, render_plate(plate, bend_pct=3, kind="oval", size=4))
    assert oval["found"]
    y, x, radius = plate.bores[2]
    expected_center = np.array(template.shape) // 2 + [y, x]
    departure, = [p for p in oval["shape_departures"] if np.linalg.norm(p["center"] - expected_center) < 2]
    theta = np.linspace(0, 2 * np.pi, 720, endpoint=False)
    radial_change = 1 / np.hypot(np.cos(theta) / (radius + 4), np.sin(theta) / radius) - radius
    assert departure["departure_px"] == pytest.approx(np.quantile(radial_change, 0.8), abs=0.75)
    assert departure["departure_px"] > departure["tolerance_px"] >= 1.45


def test_rectification_samples_signed_motion_after_the_taught_pose():
    template = np.pad(np.full((3, 5), 0.8), 2, constant_values=0.15)
    model = set_shape_model_origin(create_shape_model(template), 2, 3)
    rows, cols = np.array([1, 3, 5]), np.array([1, 4, 7])
    rr, cc = np.meshgrid(rows, cols, indexing="ij")
    grid = np.stack((0.25 + 0.25 * rr, -0.5 + 0.1 * cc), axis=-1)
    supported = np.ones(rr.shape, bool)
    supported[0, 0] = False
    hit = dict(found=True, row=4.25, col=4.5, pose_angle=90,
               grid_rows=rows.tolist(), grid_cols=cols.tolist(), displacement=grid.tolist(),
               supported=supported.tolist())
    y, x = np.indices((13, 15))
    picture = 0.04 * y + 0.005 * x
    scene_valid = np.ones_like(picture, bool)
    scene_valid[4, 5] = False
    rectified, notes = fs.op_run("rectify_deformable_shape_match", model, picture, hit,
                                 scene_valid=scene_valid, strict=True)
    assert notes == []
    r, c = np.indices(template.shape)
    sample_row = 4.25 - (c - 3) + (0.25 + 0.25 * np.clip(r, 1, 5))
    sample_col = 4.5 + (r - 2) + (-0.5 + 0.1 * np.clip(c, 1, 7))
    unseen = (sample_row < 0) | ((np.abs(sample_row - 4) < 1) & (np.abs(sample_col - 5) < 1))
    unsupported = (r < 1) | (r > 5) | (c < 1) | (c > 7) | ((r < 3) & (c < 4))
    np.testing.assert_array_equal(rectified["unseen"], unseen)
    np.testing.assert_array_equal(rectified["unsupported"], unsupported)
    np.testing.assert_array_equal(rectified["valid"], ~(unseen | unsupported))
    np.testing.assert_allclose(rectified["image"], np.where(unseen, 0, 0.04 * sample_row + 0.005 * sample_col), atol=1e-12)


def test_rectification_of_exact_and_missing_matches_and_bad_masks(model):
    image = model["template"]
    match = fs.ledger.find_deformable_shape_model(model, image)
    rectify = fs.ledger.rectify_deformable_shape_match
    result = rectify(model, image, match["matches"][0])
    np.testing.assert_array_equal(result["image"], image)
    assert result["valid"].any() and not result["unseen"].any()
    missing = fs.ledger.find_deformable_shape_model(model, np.zeros_like(image))
    result = rectify(model, image, missing)
    assert result["unseen"].all() and result["unsupported"].all()
    assert not result["valid"].any() and not result["image"].any()
    with pytest.raises(ValueError, match="grid axes"):
        rectify(model, image, dict(match, grid_rows=[0, 0]))
    with pytest.raises(ValueError, match="scene_valid"):
        rectify(model, image, match, scene_valid=np.ones_like(image))
