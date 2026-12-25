# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""けん玉の文字列・数値の抗力 / Kendama drag as a name or a number."""

import math

import pytest

from studio import parse_ledger_param
from test_mcp_ledger_params import _result, _spec, catalog, store


@pytest.mark.parametrize(("text", "expected"), [("sphere", "sphere"), ("0.25", 0.25), ("", 0.4)])
def test_kendama_drag_through_studio_and_mcp(catalog, store, text, expected):
    cd = parse_ledger_param(_spec("kendama_params", "cd"), text)
    assert cd == expected
    params = {"ball_radius": 0.031, "mass": 0.079}
    reply = _result(catalog, store, [{"op": "kendama_params", "params": dict(params, cd=cd) if text else params}])
    assert reply["bp"]["cd"] == expected
    assert reply["bp"]["area"] == pytest.approx(math.pi * params["ball_radius"]**2)
    assert reply["bp"]["inertia"] == pytest.approx(2 * params["mass"] * params["ball_radius"]**2 / 5)
