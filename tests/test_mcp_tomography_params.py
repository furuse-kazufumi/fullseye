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


@pytest.mark.parametrize("op", ["ellipse_sinogram", "radon_transform"])
@pytest.mark.parametrize("explicit_false", [False, True])
def test_narrow_wedge_retry_keeps_input_angles_and_other_parameters(catalog, store, op, explicit_false):
    params = {"angles_deg": [0.0, 1.0, 2.0, 3.5], "n_detectors": 9}
    stage = {"op": op, "params": params}
    if op == "ellipse_sinogram":
        params.update(size=8, ellipses=DISK)
    else:
        params["n_detectors"] = 17
        image = np.zeros((9, 9))
        image[4, 4] = 1
        stage["inputs"] = [store.put(image, sort="image", provenance=[])["handle"]]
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
    else:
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
    np.testing.assert_allclose(result, expected, rtol=0, atol=1e-12)


def test_tomography_refuses_an_unknown_parameter(catalog, store):
    reply = _run(catalog, store, [{"op": "ellipse_sinogram", "params": {"unknown_wedge": True}}])
    assert reply["isError"]
    error, = reply["structuredContent"]["errors"]
    assert (error["reason"], error["value"]) == ("unknown_parameter", ["unknown_wedge"])
