# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""解析的な変形の検出と棄却 / Recover analytic deformation and reject insufficient evidence."""
from __future__ import annotations

import numpy as np
import pytest

import fullseye as fs
from examples.shape_match_deform import (
    SCENE_CENTER, SCENE_SHAPE, TEMPLATE_CENTER, TEMPLATE_SHAPE, field_truth, render, rotation,
)
from shapematch import create_shape_model, find_shape_model, set_shape_model_origin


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
    np.testing.assert_array_equal(result["displacement"], 0)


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
    assert result["explained_fraction"] < 0.55


def test_similar_outer_edge_without_holes_is_rejected(model):
    scene = render(SCENE_SHAPE, SCENE_CENTER, present=False, decoy=True, angle=6)
    assert find_shape_model(model, scene, angles=(6,))["found"]
    result = fs.ledger.find_deformable_shape_model(model, scene, angles=(6,))
    assert result["score"] > 0.5 and result["explained_fraction"] > 0.55
    assert not result["found"] and result["displacement"] is None


@pytest.mark.parametrize("kwargs", [{"max_displacement": -1}, {"max_slope": np.nan},
                                  {"min_explained": 1.1}, {"angles": ()}, {"angles": ("5",)}])
def test_bad_match_settings_raise(model, kwargs):
    with pytest.raises(ValueError):
        fs.ledger.find_deformable_shape_model(model, model["template"], **kwargs)


def test_rejects_bad_model_and_image(model):
    with pytest.raises(ValueError, match="edge points"):
        fs.ledger.find_deformable_shape_model(dict(model, pts=[[-1, 0]]), model["template"])
    with pytest.raises(ValueError, match="non-finite"):
        fs.ledger.find_deformable_shape_model(model, np.full((3, 3), np.nan))
