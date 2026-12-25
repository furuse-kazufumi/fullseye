# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""MCP の光学・注意モード / Optical and attention modes through MCP."""

import math

import numpy as np
import pytest

import fullseye as fs
from test_mcp_ledger_params import _result, catalog, store


@pytest.mark.parametrize("op", ["ray_bundle", "ray_fan", "spot_diagram", "spot_stats"])
@pytest.mark.parametrize("aim", ["paraxial", "stop", None])
def test_ray_aim_modes_focus_an_axial_bundle(catalog, store, op, aim):
    # 理想レンズの軸上の像は原点 / An ideal lens images an axial point at the origin.
    system = fs.ledger.lens_system([{"f": 50.0, "ap": 5.0, "t": None}], stop=0)
    handle = store.put(system, sort="table", provenance=[])["handle"]
    params = {"field": 0.0}
    if aim is not None:
        params["aim"] = aim
    actual = _result(catalog, store, [{"op": op, "inputs": [handle], "params": params}])
    if op == "spot_stats":
        actual = actual["rms_radius"]
    elif op == "ray_bundle":
        assert np.asarray(actual["valid"]).all()
        actual = actual["image_xy"]
    elif op == "ray_fan":
        actual = actual[:, 1]
    np.testing.assert_allclose(actual, 0.0, atol=1e-12, rtol=0)


@pytest.mark.parametrize("coating", [None, [], "bare", "mgf2"])
def test_surface_reflectance_coating_matches_normal_incidence(catalog, store, coating):
    actual = _result(catalog, store, [{"op": "surface_reflectance", "params": {"coating": coating}}])
    substrate = actual["n_after"]
    # 四分の一波長膜のアドミタンス / Optical admittance of a quarter-wave film.
    admittance = 1.38**2 / substrate if coating == "mgf2" else substrate
    assert actual["R"] == pytest.approx(((1 - admittance) / (1 + admittance))**2, abs=5e-4)
    assert actual["R"] + actual["T"] == pytest.approx(1.0, abs=1e-12)


@pytest.mark.parametrize("op,param", [("ghost_analysis", "coatings"), ("ghost_image", "coatings")])
def test_ghost_coatings_accept_named_films_and_keep_empty_stacks(catalog, store, op, param):
    def run(coating):
        opts = {param: coating}
        if op == "ghost_image":
            opts.update(size=32, log=False)
        return _result(catalog, store, [{"op": "noncoaxial_example"},
                                       {"op": op, "inputs": ["stage:1"], "params": opts}])

    bare, empty, film = run("bare"), run([]), run("mgf2")
    if op == "ghost_analysis":
        # 垂直入射の二反射ゴースト / Two-reflection ghost at normal incidence.
        expected = ((1.5168 - 1) / (1.5168 + 1))**4
        assert bare["ghosts"][0]["energy_ratio"] == pytest.approx(expected, rel=1e-5)
        assert empty["ghosts"][0]["energy_ratio"] == pytest.approx(expected, rel=1e-5)
        assert 0 < film["ghosts"][0]["energy_ratio"] < expected
    else:
        np.testing.assert_allclose(empty, bare, rtol=0, atol=1e-12)
        assert bare.max() >= 1 and film.max() >= 1
        assert film.sum() < bare.sum()


@pytest.mark.parametrize("branch", ["reflect", "transmit", None])
def test_noncoaxial_trace_accepts_both_beamsplitter_branches(catalog, store, branch):
    stages = [{"op": "noncoaxial_example", "params": {"name": "epi_beamsplitter"}},
              {"op": "noncoaxial_trace", "inputs": ["stage:1"], "params": {"branch": branch}}]
    actual = _result(catalog, store, stages)["fields"][0]["chief"]["points"]
    # 反射は 90 度、透過の最初の区間はガラス内 / Reflection turns 90 degrees, transmission first travels in glass.
    delta = np.asarray(actual[2]) - np.asarray(actual[1])
    incident = np.asarray(actual[1]) - np.asarray(actual[0])
    incident /= np.linalg.norm(incident)
    normal = np.array([0.0, -math.sqrt(0.5), math.sqrt(0.5)])
    dot = incident @ normal
    if branch == "reflect":
        expected = incident - 2 * dot * normal
    else:
        tangent = (incident - dot * normal) / 1.5168
        expected = tangent + math.sqrt(1 - tangent @ tangent) * normal
    np.testing.assert_allclose(delta / np.linalg.norm(delta), expected, atol=1e-7, rtol=0)


@pytest.mark.parametrize("op", ["attention_weights", "attention_softmax", "attention_grouped", "attention_tiled"])
@pytest.mark.parametrize("mask", [None, "causal", "window"])
def test_attention_masks_match_the_uniform_allowed_prefix(catalog, store, op, mask):
    def put(array, sort):
        return store.put(array, sort=sort, provenance=[])["handle"]

    zeros = np.zeros((3, 3))
    expected = {None: np.ones((3, 3)) / 3,
                "causal": [[1, 0, 0], [0.5, 0.5, 0], [1 / 3, 1 / 3, 1 / 3]],
                "window": [[1, 0, 0], [0.5, 0.5, 0], [0, 0.5, 0.5]]}[mask]
    params = {"mask": mask}
    if mask == "window":
        params["window"] = 2
    if op == "attention_weights":
        inputs = [put(zeros, "attnmap")]
    else:
        inputs = [put(zeros, "tokens"), put(np.ones_like(zeros), "tokens"), put(np.eye(3), "tokens")]
        if op == "attention_grouped":
            params.update(n_heads=1, n_kv_heads=1)
    actual = _result(catalog, store, [{"op": op, "inputs": inputs, "params": params}])
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-12)
