# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""別モジュールに渡る文字列の見本 / Samples for text forwarded across modules."""

import numpy as np

import fullseye as fs
import opassist
from fullseye.opsearch import _card_for_variant


def test_pure_water_sample_executes_with_two_path_attenuation():
    op = "underwater_inspection_image"
    args, params = opassist.sample_input(op)
    assert params["water_type"] == "pure"
    assert "water_type=<text>" in _card_for_variant(op)["call"]
    result, _ = fs.op_run(op, *args, **params)
    albedo, distance = args
    # Pope–Fry の吸収係数と Smith–Baker の散乱式 / Pope–Fry absorption and Smith–Baker scattering.
    absorption = np.array([0.2644, 0.0474, 0.01011])
    scatter = 0.00288 * (np.array([610.0, 540.0, 465.0]) / 500) ** -4.32
    path = distance[..., None]
    np.testing.assert_allclose(result["direct"], albedo * np.exp(-path * (2 * absorption + 1.5 * scatter)) / path**2)
    coastal, _ = fs.op_run(op, *args, water_type="jerlov_I")
    assert np.max(np.abs(coastal["direct"] - result["direct"])) > 0


def test_cross_registration_sample_executes_with_identity_transform():
    op = "register_cross"
    args, params = opassist.sample_input(op)
    assert params["dst_kind"] == "points"
    assert "dst_kind=<text>" in _card_for_variant(op)["call"]
    (rotation, shift), _ = fs.op_run(op, *args, **params)
    np.testing.assert_allclose(rotation, np.eye(3), rtol=0, atol=1e-12)
    np.testing.assert_allclose(shift, 0.0, rtol=0, atol=1e-12)
    delta = np.array([0.05, -0.03, 0.01])
    translated = dict(params, dst=params["dst"] + delta, dst_kind="3dgs")
    (rotation, shift), _ = fs.op_run(op, *args, **translated)
    np.testing.assert_allclose(rotation, np.eye(3), rtol=0, atol=1e-12)
    np.testing.assert_allclose(shift, delta, rtol=0, atol=1e-12)
