# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""狭角の明示とリトライを検査する / Check narrow-angle opt-in and replay the suggested call."""

import math

import numpy as np
import pytest

from fullseye.mcp import server
from test_mcp_ledger_params import _result, _run, catalog, store

DISK = [[0, 0, 0.4, 0.4, 0, 1]]
DISK_PROJECTION = np.tile(2 * np.sqrt(np.maximum(0, 1.6**2 - np.arange(-4, 5)**2)), (4, 1))


@pytest.mark.parametrize(("op", "sort", "shape", "extra", "expected"), [
    ("radon_transform", "image", (9, 9), {"n_detectors": 17}, np.zeros((4, 17))),
    ("radon_volume", "voxel", (2, 9, 9), {"n_detectors": 17}, np.zeros((2, 4, 17))),
    ("backproject_sinogram", "sinogram", (4, 9), {"size": 9}, np.zeros((9, 9))),
    ("ellipse_sinogram", None, None, {"size": 8, "n_detectors": 9, "ellipses": DISK}, DISK_PROJECTION),
    ("fbp_volume", "sinostack", (2, 4, 9), {"size": 9}, np.zeros((2, 9, 9))),
    ("filtered_backprojection", "sinogram", (4, 9), {"size": 9}, np.zeros((9, 9))),
    ("metal_trace_interpolate", "sinogram", (4, 9), {"image_threshold": 1}, np.zeros((4, 9))),
    ("sinogram_center_of_rotation", "sinogram", (4, 9), {}, 1.0),
])
def test_tomography_explicit_false_matches_default(catalog, store, op, sort, shape, extra, expected):
    params = {"angles_deg": [0, 45, 90, 135], **extra}
    stage = {"op": op, "params": params}
    if sort:
        values = np.zeros(shape)
        if op == "sinogram_center_of_rotation":
            values[:, 5] = 1
        stage["inputs"] = [store.put(values, sort=sort, provenance=[])["handle"]]
    baseline = _result(catalog, store, [stage])
    params["allow_narrow_wedge"] = False
    actual = _result(catalog, store, [stage])
    np.testing.assert_allclose(actual, expected, atol=1e-12, rtol=0)
    np.testing.assert_array_equal(actual, baseline)


RETRY_OPS = (
    "ellipse_sinogram", "radon_transform", "radon_volume", "backproject_sinogram",
    "filtered_backprojection", "fbp_volume", "metal_trace_interpolate",
)


def test_retry_cases_cover_every_allowed_operator():
    assert set(RETRY_OPS) == server._NARROW_WEDGE_RETRY_OPS


@pytest.mark.parametrize("op", RETRY_OPS)
@pytest.mark.parametrize("explicit_false", [False, True])
def test_narrow_wedge_retry_keeps_input_angles_and_other_parameters(catalog, store, op, explicit_false):
    params = {"angles_deg": [0.0, 1.0, 2.0, 3.5]}
    stage = {"op": op, "params": params}
    values = None
    if op == "ellipse_sinogram":
        params.update(size=8, ellipses=DISK, n_detectors=9)
    elif op in ("radon_transform", "radon_volume"):
        params.update(n_detectors=17)
        values = np.zeros((9, 9))
        values[4, 4] = 1
        sort = "image"
        if op == "radon_volume":
            values = np.stack([values, -2 * values])
            sort = "voxel"
    else:
        values = np.tile(np.arange(1.0, 5.0)[:, None], (1, 17))
        params.update(size=9)
        sort = "sinogram"
        if op == "metal_trace_interpolate":
            params.update(image_threshold=100.0)
        else:
            params.update(span_deg=4.0)
            if op in ("filtered_backprojection", "fbp_volume"):
                params.update(filter_name="none")
            if op == "fbp_volume":
                values = np.stack([values, -2 * values])
                sort = "sinostack"
    if values is not None:
        stage["inputs"] = [store.put(values, sort=sort, provenance=[])["handle"]]
    if explicit_false:
        params["allow_narrow_wedge"] = False
    args = {"stages": [stage], "outputs": ["stage:1"], "vision": "none"}
    refused = server.call_tool("fullseye_pipeline", args, catalog, store)
    assert refused["isError"]
    retry = refused["structuredContent"]["retry"]
    assert retry["change"] in refused["content"][0]["text"]
    assert retry["arguments"] != args
    assert retry["arguments"] == dict(args, stages=[dict(stage, params=dict(params, allow_narrow_wedge=True))])
    reply = server.call_tool(retry["tool"], retry["arguments"], catalog, store)
    assert not reply["isError"], reply["content"]
    result = store.get(reply["structuredContent"]["handle"])[1]
    if op == "ellipse_sinogram":
        expected = DISK_PROJECTION
    elif op in ("radon_transform", "radon_volume"):
        # 単一画素の双線形補間はテント関数の積 / The interpolated impulse is a product of tent functions.
        extent = 9 / math.sqrt(2) + 1
        intervals = math.ceil(2 * extent)
        dt = 2 * extent / intervals
        samples = [-extent + i * dt for i in range(intervals + 1)]
        expected = []
        for degrees in params["angles_deg"]:
            angle = math.radians(degrees)
            c, s = math.cos(angle), math.sin(angle)
            expected.append([
                dt * sum(max(0, 1 - abs(det * c - t * s)) * max(0, 1 - abs(det * s + t * c)) for t in samples)
                for det in range(-8, 9)
            ])
        if op == "radon_volume":
            expected = np.stack([expected, -2 * np.asarray(expected)])
    elif op == "metal_trace_interpolate":
        expected = values
    else:
        # 各投影は検出器軸に沿って一定 / The projections are constant along the detector axis.
        expected = np.full((9, 9), 2.5 * math.radians(4.0))
        if op == "fbp_volume":
            expected = np.stack([expected, -2 * expected])
    np.testing.assert_allclose(result, expected, rtol=0, atol=1e-12)


@pytest.mark.parametrize("angles", [
    [20.0, 20.7, 21.9, 23.0, 24.5],
    [100.0, 100.3, 100.9, 101.2, 101.6, 102.0],
    np.linspace(0, 6.28, 9).tolist(),
])
def test_center_of_rotation_omits_unusable_retry(catalog, store, angles):
    detector = np.arange(-16.0, 17.0)
    theta = np.deg2rad(angles)
    center = 4 * np.cos(theta) + 3 * np.sin(theta) + 2.25
    sinogram = np.exp(-0.5 * ((detector[None, :] - center[:, None]) / 1.1) ** 2)
    handle = store.put(sinogram, sort="sinogram", provenance=[])["handle"]
    params = {"angles_deg": angles}
    stage = {"op": "sinogram_center_of_rotation", "inputs": [handle], "params": params}
    refused = _run(catalog, store, [stage])
    assert refused["isError"]
    assert "retry" not in refused["structuredContent"]
    assert "min_condition appropriate to the scan" in refused["content"][0]["text"]

    params["allow_narrow_wedge"] = True
    refused = _run(catalog, store, [stage])
    assert refused["isError"]
    assert "reciprocal condition number" in refused["content"][0]["text"]
    assert "retry" not in refused["structuredContent"]

    params["min_condition"] = 1e-9
    assert _result(catalog, store, [stage]) == pytest.approx(2.25, abs=3e-6)


def test_narrow_wedge_retries_preserve_links_and_requested_output(catalog, store):
    angles = [0.0, 1.0, 2.0, 3.5]
    args = {"vision": "none", "outputs": ["stage:2"], "stages": [
        {"op": "ellipse_sinogram", "params": {
            "angles_deg": angles, "size": 8, "ellipses": DISK, "n_detectors": 9,
        }},
        {"op": "metal_trace_interpolate", "inputs": ["stage:1"], "params": {
            "angles_deg": angles, "image_threshold": 100.0,
        }},
    ]}
    for index in range(len(args["stages"])):
        reply = server.call_tool("fullseye_pipeline", args, catalog, store)
        assert reply["isError"]
        retry = reply["structuredContent"]["retry"]
        stages = list(args["stages"])
        stage = stages[index]
        stages[index] = dict(stage, params=dict(stage["params"], allow_narrow_wedge=True))
        assert retry["tool"] == "fullseye_pipeline"
        assert retry["arguments"] == dict(args, stages=stages)
        args = retry["arguments"]
    reply = server.call_tool("fullseye_pipeline", args, catalog, store)
    assert not reply["isError"], reply["content"]
    np.testing.assert_allclose(store.get(reply["structuredContent"]["handle"])[1], DISK_PROJECTION, atol=1e-12, rtol=0)


def test_tomography_refuses_an_unknown_parameter(catalog, store):
    reply = _run(catalog, store, [{"op": "ellipse_sinogram", "params": {"unknown_wedge": True}}])
    assert reply["isError"]
    error, = reply["structuredContent"]["errors"]
    assert (error["reason"], error["value"]) == ("unknown_parameter", ["unknown_wedge"])
