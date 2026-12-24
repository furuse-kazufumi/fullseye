# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""小数の MCP パラメーター / Fractional MCP parameters."""

import numpy as np
import pytest

from fullseye.mcp import server
from test_mcp_ledger_params import _result, _spec, catalog, store


def test_mcp_bessel_accepts_fractional_order(catalog, store):
    x = np.array([1.0, 2.5])
    handle = store.put(x, sort="signal", provenance=[])["handle"]
    stages = [{"op": "bessel", "inputs": [handle], "params": {"order": 0.5}}]
    checked = server.validate_pipeline(stages, None, catalog, store=store)
    assert checked["valid"], checked["errors"]
    expected = np.sqrt(2 / (np.pi * x)) * np.sin(x)
    np.testing.assert_allclose(_result(catalog, store, stages), expected, rtol=1e-12, atol=0)


def test_mcp_viewport_accepts_fractional_angles(catalog, store):
    from omni360 import viewport_from_equirect

    equi = np.linspace(0.0, 1.0, 12 * 24 * 3).reshape(12, 24, 3)
    handle = store.put(equi, sort="rgbimage", provenance=[])["handle"]
    params = {"fov_deg": 75.5, "yaw": 1.5, "pitch": -2.5, "roll": 3.5, "size": [8, 8]}
    stages = [{"op": "viewport_from_equirect", "inputs": [handle], "params": params}]
    checked = server.validate_pipeline(stages, None, catalog, store=store)
    assert checked["valid"], checked["errors"]
    np.testing.assert_array_equal(_result(catalog, store, stages), viewport_from_equirect(equi, **params))


@pytest.mark.parametrize(("op", "param", "integer"), [
    ("stft", "win", 256),
    ("register_mi", "max_iter", 2),
    ("register_mi", "bins", 32),
    ("noncoaxial_drawing", "rotate_deg", 90),
])
def test_integer_knobs_still_refuse_fractions(op, param, integer):
    row = _spec(op, param)
    assert row["kind"] == "int"
    assert server._check_isolated_param(op, row, integer) is None
    assert "must be a finite integer" in server._check_isolated_param(op, row, 2.5)
