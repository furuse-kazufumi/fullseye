# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""台帳の見本と混合型の回帰検査 / Regression checks for ledger examples and mixed types."""

import math

import numpy as np
import pytest
from scipy.ndimage import gaussian_filter, shift

import fullseye as fs
from fullseye.mcp import server
from fullseye.opsearch import _graph
from test_mcp_ledger_params import _result, _run, catalog, store
from tools.mcp_isolated_probe import sample_stages


def test_recorded_ecc_and_flow_examples_return_identity(catalog, store):
    edges = {edge["op"]: edge for edge in _graph()["edges"]}
    ecc = _result(catalog, store, sample_stages(edges["register_ecc"]["example"]["stages"], edges, store))
    np.testing.assert_allclose(ecc["warp"], np.eye(3), atol=1e-12, rtol=0)
    assert ecc["metric"] == pytest.approx(1.0)
    assert ecc["converged"]

    stages = edges["registration_to_flow2d"]["example"]["stages"]
    assert [stage["op"] for stage in stages] == ["register_ffd", "registration_to_flow2d"]
    flow = _result(catalog, store, sample_stages(stages, edges, store))
    np.testing.assert_allclose(flow, np.zeros((2, 64, 64)), atol=1e-12, rtol=0)


def test_ecc_still_recovers_the_reviewers_signed_shift():
    fixed = gaussian_filter(np.random.default_rng(11).random((64, 64)), 2.0)
    moving = shift(fixed, (1.0, -0.5), mode="nearest")
    ecc = fs.ledger.register_ecc(fixed, moving)
    np.testing.assert_allclose(ecc["warp"][:2, 2], [-0.5, 1.0], atol=0.02, rtol=0)
    assert ecc["metric"] > 0.99


@pytest.mark.parametrize(("params", "index", "label"), [
    ({}, 0, "L1"), ({"stop": 1}, 1, ""), ({"stop": 3}, 3, "M1"), ({"stop": "M1"}, 3, "M1"),
])
def test_aperture_stop_accepts_an_index_or_a_surface_label(catalog, store, params, index, label):
    result = _result(catalog, store, [{"op": "noncoaxial_system", "params": params}])
    assert result["stop"] == index
    assert result["records"][index]["label"] == label


def test_unknown_aperture_label_is_refused_by_the_operator(catalog, store):
    reply = _run(catalog, store, [{"op": "noncoaxial_system", "params": {"stop": "S1"}}])
    assert reply["isError"]
    assert "stop label 'S1' matches 0 surfaces" in reply["content"][0]["text"]


def test_load_asset_keeps_original_and_accepts_red_or_rgb(catalog, store):
    def sedan(**params):
        return _result(catalog, store, [{"op": "load_asset", "params": {"name": "sedan", **params}}])

    original = sedan()
    red_rgb = [0.74, 0.09, 0.11]
    red = sedan(paint="red")
    np.testing.assert_array_equal(sedan(paint="original", root=None)["color"], original["color"])
    np.testing.assert_array_equal(red["color"], sedan(paint=red_rgb)["color"])
    np.testing.assert_array_equal(red["V"], original["V"])
    np.testing.assert_allclose(np.ptp(red["V"], axis=0), [4.5, 1.8, 1.45])
    changed = (red["color"] != original["color"]).any(axis=1)
    body = red["color"][changed & (red["color"][:, 0] < 1.0)]
    assert len(body) > 0
    np.testing.assert_allclose(body[:, 1], body[:, 0] * (red_rgb[1] / red_rgb[0]))


@pytest.mark.parametrize("root", ["assets", 1, {"profile": "product_default.tolerance_mm"}])
def test_mcp_rejects_a_caller_supplied_asset_root(catalog, store, monkeypatch, root):
    def unexpected_worker(*args, **kwargs):
        pytest.fail("The directory argument must be rejected before worker execution")

    monkeypatch.setattr(server, "_run_isolated_stage", unexpected_worker)
    reply = _run(catalog, store, [{"op": "load_asset", "params": {"name": "sedan", "root": root}}])
    assert reply["isError"]
    error, = reply["structuredContent"]["errors"]
    assert error["reason"] == "parameter_type_mismatch"
    assert error["value"] == "root" and "non-null" in error["detail"]


@pytest.mark.parametrize("cd", [None, 0.25, "sphere"])
def test_ball_params_preserves_numeric_drag_and_accepts_sphere(catalog, store, cd):
    radius, mass = 0.03, 0.005
    params = {"radius": radius, "mass": mass}
    if cd is not None:
        params["cd"] = cd
    result = _result(catalog, store, [{"op": "ball_params", "params": params}])
    assert result["cd"] == (0.4 if cd is None else cd)
    assert result["area"] == pytest.approx(math.pi * radius**2)
    assert result["inertia"] == pytest.approx(2 * mass * radius**2 / 3)


def _sellmeier(wavelength_um, b, c):
    w2 = wavelength_um**2
    return math.sqrt(1 + sum(bi * w2 / (w2 - ci) for bi, ci in zip(b, c)))


@pytest.mark.parametrize(("core", "cladding"), [(1.52, 1.46), ("N-BK7", 1.46), (1.52, "N-BK7")])
def test_fiber_accepts_names_in_either_index(catalog, store, core, cladding):
    # Schott N-BK7 の Sellmeier 係数 / Schott N-BK7 Sellmeier coefficients.
    bk7 = _sellmeier(0.5876, [1.03961212, 0.231792344, 1.01046945],
                     [0.00600069867, 0.0200179144, 103.560653])
    params = {"n_core": core, "n_clad": cladding, "wavelength_nm": 587.6}
    actual = _result(catalog, store, [{"op": "fiber_numerical_aperture", "params": params}])
    nc = bk7 if core == "N-BK7" else core
    ncl = bk7 if cladding == "N-BK7" else cladding
    assert actual["n_core"] == pytest.approx(nc)
    assert actual["n_clad"] == pytest.approx(ncl)
    assert actual["na"] == pytest.approx(math.sqrt(nc**2 - ncl**2))


@pytest.mark.parametrize("name", ["n_film", "n_sub", "n_out"])
def test_thin_film_accepts_material_names_and_numeric_indices(catalog, store, name):
    wavelength_um = 0.5876
    # Malitson の石英ガラス / Malitson's fused-silica dispersion.
    silica = _sellmeier(wavelength_um, [0.6961663, 0.4079426, 0.8974794],
                        [0.0684043**2, 0.1162414**2, 9.896161**2])
    handle = store.put(np.array([wavelength_um * 1000]), sort="signal", provenance=[])["handle"]
    thickness_nm = wavelength_um * 1000 / (4 * silica) if name == "n_film" else 0.0
    stage = {"op": "thin_film_reflectance", "inputs": [handle],
             "params": {"thickness_nm": thickness_nm, name: "SILICA"}}
    # 四分の一波長膜の光学アドミタンスは n² / A quarter-wave film has optical admittance n² in air.
    admittance = silica**2 if name == "n_film" else silica
    expected = ((1 - admittance) / (1 + admittance)) ** 2
    np.testing.assert_allclose(_result(catalog, store, [stage]), [expected], rtol=1e-10)
    stage["params"][name] = silica
    np.testing.assert_allclose(_result(catalog, store, [stage]), [expected], rtol=1e-10)


@pytest.mark.parametrize("index", ["SILICA", 1.52])
def test_thin_film_rgb_has_no_reflection_with_matching_indices(catalog, store, index):
    normals = np.array([[[0.0, 0.0, 1.0]]])
    handle = store.put(normals, sort="normalmap", provenance=[])["handle"]
    stage = {"op": "thin_film_rgb", "inputs": [handle],
             "params": {name: index for name in ("n_film", "n_sub", "n_out")}}
    np.testing.assert_allclose(_result(catalog, store, [stage]), np.zeros((1, 1, 3)), atol=1e-15, rtol=0)
