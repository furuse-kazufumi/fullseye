# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""MCP 引数の形と演算結果を検査する / Check MCP argument shapes and computed results."""

import numpy as np
import pytest

from test_mcp_ledger_params import _result, _run, catalog, store


@pytest.mark.parametrize("dither", [None, "tpdf", "rpdf"])
def test_quantize_optional_dither(catalog, store, dither):
    signal = np.array([0.0, 0.24, 0.38, 0.61, 0.77, 1.0])
    handle = store.put(signal, sort="signal", provenance=[])["handle"]
    stage = {"op": "quantize", "inputs": [handle], "params": {"bits": 3, "seed": 4}}
    levels = 7 * signal
    if dither is not None:
        stage["params"]["dither"] = dither
        draws = np.random.default_rng(4).random((2, signal.size))
        count = 2 if dither == "tpdf" else 1
        levels = levels + (draws[:count] - 0.5).sum(axis=0)
    expected = np.clip(np.rint(levels), 0, 7) / 7
    np.testing.assert_allclose(_result(catalog, store, [stage]), expected, rtol=0, atol=1e-15)


def test_metrics_table_preserves_the_requested_order(catalog, store):
    report = {"psnr": 12.5, "ssim": 0.75, "contract": {"data_range": 1}}
    handle = store.put(report, sort="metrics", provenance=[])["handle"]
    stage = {"op": "metrics_table", "inputs": [handle], "params": {"order": ["ssim", "psnr"]}}
    assert [list(row) for row in _result(catalog, store, [stage])] == [
        ["ssim", 0.75], ["psnr", 12.5], ["条件: data_range", 1],
    ]
    for params in ({}, {"order": []}):
        stage["params"] = params
        assert [list(row) for row in _result(catalog, store, [stage])] == [
            ["psnr", 12.5], ["ssim", 0.75], ["条件: data_range", 1],
        ]


@pytest.mark.parametrize("bad_order", ["ssim", [1], [["ssim"]], ["a/b"], [".."], ["a" * 81], ["psnr"] * 4097])
def test_metrics_table_rejects_unsafe_or_non_text_lists(catalog, store, bad_order):
    handle = store.put({"contract": {"data_range": 1}}, sort="metrics", provenance=[])["handle"]
    r = _run(catalog, store, [{"op": "metrics_table", "inputs": [handle], "params": {"order": bad_order}}])
    assert r["isError"]
    error, = r["structuredContent"]["errors"]
    assert (error["reason"], error["value"]) == ("parameter_type_mismatch", "order")


def test_scene_material_accepts_null_and_refuses_mappings(catalog, store):
    stage = {"op": "scene_plane", "params": {"z_mm": -2.5}}
    for material in ({}, {"material": None}):
        stage["params"] = dict(material, z_mm=-2.5)
        actual = _result(catalog, store, [stage])
        assert actual["kind"] == "plane" and actual["z"] == -2.5 and actual["half"] is None
        assert actual["material"]["kind"] == "lambert"
        np.testing.assert_array_equal(actual["material"]["albedo"], [0.2, 0.2, 0.2])
    stage["params"]["material"] = {"kind": "lambert", "albedo": 0.6}
    r = _run(catalog, store, [stage])
    assert r["isError"]
    error, = r["structuredContent"]["errors"]
    assert (error["reason"], error["expected"]["kind"]) == ("parameter_type_mismatch", "null")


@pytest.mark.parametrize("geometry", [None, "surface", "thick_crystal_transmission"])
def test_scintillator_geometry_with_flat_qe(catalog, store, geometry):
    params = {"scintillator": "LSO", "n_points": 3, "e_min_kev": 10, "e_max_kev": 40,
              "photodetector_qe": [[200.0, 0.25], [1000.0, 0.25]]}
    if geometry is not None:
        params["emission_geometry"] = geometry
    r = _result(catalog, store, [{"op": "scintillator_sensor_qe", "params": params}])
    assert r["emission_geometry"] == (geometry or "surface")
    np.testing.assert_allclose(r["energy_kev"], [10, 20, 40])
    assert r["overlap"] == pytest.approx(0.25)
    np.testing.assert_allclose(r["electrons"], 0.25 * np.asarray(r["light_photons"]))


@pytest.mark.parametrize(("formats", "expected"), [
    (None, ["Fullseye"]), ("QRCode", ["Fullseye"]), (["EAN13", "QRCode"], ["Fullseye"]), ("EAN13", []),
])
def test_zxing_filters_with_a_name_or_name_list(catalog, store, formats, expected):
    pytest.importorskip("zxingcpp")
    from qrsym import qr_encode

    code = qr_encode("Fullseye")["modules"]
    image = 1.0 - np.kron(np.pad(code, 4), np.ones((4, 4)))
    handle = store.put(image, sort="image", provenance=[])["handle"]
    stages = [{"op": "read_symbols_zxing", "inputs": [handle], "params": {"formats": formats}}]
    result = _result(catalog, store, stages)
    assert result["texts"] == expected and result["n"] == len(expected)


def test_overlay_mask_keeps_its_blend_for_an_optional_style_name(catalog, store):
    image = store.put(np.zeros((3, 3)), sort="image", provenance=[])["handle"]
    mask = np.eye(3)
    region = store.put(mask, sort="region", provenance=[])["handle"]
    params = {"alpha": 0.25, "color": "wrong"}
    stage = {"op": "overlay_mask", "inputs": [image, region], "params": params}
    direct = _result(catalog, store, [stage])
    np.testing.assert_allclose(direct, mask * (0.25 * (0.835 + 0.369) / 3), atol=1e-15, rtol=0)
    params["style"] = "hatch"
    np.testing.assert_array_equal(_result(catalog, store, [stage]), direct)
