# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""MCP 材料名と数値屈折率 / MCP material names and numeric indices."""

import math

import numpy as np
import pytest

from studio import parse_ledger_param
from test_mcp_ledger_params import _result, _spec, catalog, store
from test_mcp_parameter_ledger_regressions import _sellmeier


@pytest.mark.parametrize(("op", "parameter", "index_key", "name"), [
    ("bend_singlet", "index", "index", "N-BK7"),
    ("surface_reflectance", "n_before", "n_before", "N-BK7"),
    ("lens_system", "index_object", "index_object", "WATER"),
    ("noncoaxial_system", "index_object", "index_object", "WATER"),
    ("chromatic_confocal_limits", "layer_material", "n_layer", "N-BK7"),
])
@pytest.mark.parametrize("as_name", [False, True])
def test_isolated_optics_accepts_material_names_and_keeps_numeric_indices(catalog, store, op, parameter,
                                                                         index_key, name, as_name):
    stage = {"op": op, "params": {parameter: name if as_name else 1.4}}
    stages = [stage]
    if op == "chromatic_confocal_limits":
        stage["inputs"] = ["stage:1"]
        stages.insert(0, {"op": "chromatic_confocal_probe"})
    result = _result(catalog, store, stages)
    if not as_name:
        expected, tolerance = 1.4, 1e-12
    elif name == "WATER":
        # 水の D 線屈折率 / The refractive index of water at the sodium D line.
        expected, tolerance = 1.333, 5e-4
    else:
        # Schott N-BK7 の係数 / Schott N-BK7 Sellmeier coefficients.
        wavelength = (result["wavelength_nm"][1] * 1e-3 if op == "chromatic_confocal_limits" else 0.58756)
        expected = _sellmeier(wavelength, [1.03961212, 0.231792344, 1.01046945],
                              [0.00600069867, 0.0200179144, 103.560653])
        tolerance = 1e-9
    assert math.isclose(result[index_key], expected, abs_tol=tolerance, rel_tol=0)
    if op == "surface_reflectance":
        substrate = _sellmeier(0.58756, [1.03961212, 0.231792344, 1.01046945],
                               [0.00600069867, 0.0200179144, 103.560653])
        assert result["R"] == pytest.approx(((expected - substrate) / (expected + substrate))**2, abs=1e-9)


@pytest.mark.parametrize(("op", "parameter", "index_key"), [
    ("bend_singlet", "index", "index"), ("surface_reflectance", "n_before", "n_before"),
    ("lens_system", "index_object", "index_object"), ("noncoaxial_system", "index_object", "index_object"),
])
def test_isolated_optics_preserves_abbe_pairs(catalog, store, op, parameter, index_key):
    median_index = 1.62
    stages = [{"op": op, "params": {parameter: [median_index, 36.0]}}]
    assert _result(catalog, store, stages)[index_key] == pytest.approx(median_index, abs=1e-6)


@pytest.mark.parametrize("medium, index", [(1.4, 1.4), ([1.62, 36.0], 1.62), ("N-BK7", None)])
def test_the_medium_behind_a_surface_is_a_number_a_pair_or_a_name(catalog, store, medium, index):
    result = _result(catalog, store, [{"op": "surface_reflectance", "params": {"n_after": medium}}])
    if index is None:
        index = _sellmeier(0.58756, [1.03961212, 0.231792344, 1.01046945], [0.00600069867, 0.0200179144, 103.560653])
    assert result["n_after"] == pytest.approx(index, abs=1e-6)
    # 空気からの垂直入射 / Fresnel at normal incidence from air.
    assert result["R"] == pytest.approx(((index - 1.0) / (index + 1.0))**2, abs=1e-7)


def test_a_prism_takes_its_index_as_a_number(catalog, store):
    handle = store.put(np.array([550.0]), sort="signal", provenance=[])["handle"]
    got = _result(catalog, store, [{"op": "prism_min_deviation_deg", "inputs": [handle], "params": {"glass": 1.5}}])
    # 頂角 60°: 2 asin(1.5 sin 30°) − 60° / Minimum deviation of a 60 degree prism.
    assert np.asarray(got).ravel()[0] == pytest.approx(2.0 * math.degrees(math.asin(0.75)) - 60.0, abs=1e-9)


@pytest.mark.parametrize("op, parameter", [("surface_reflectance", "n_after"), ("prism_min_deviation_deg", "glass"),
                                           ("chromatic_confocal_spectrum", "substrate")])
@pytest.mark.parametrize("text, value", [("1.5", 1.5), ("SILICA", "SILICA")])
def test_the_studio_form_reads_a_number_or_a_name(op, parameter, text, value):
    assert parse_ledger_param(_spec(op, parameter), text) == value
