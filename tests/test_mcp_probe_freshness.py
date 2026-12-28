# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""実測 MCP 台帳の更新漏れを検出する / Detect drift in the measured MCP ledger."""

import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest

import opassist
from conftest import requires_backend
from fullseye.opsearch import _graph
from test_mcp_ledger_params import _result, catalog, store

LEDGER_PATH = Path(__file__).resolve().parents[1] / "docs" / "mcp_isolated_ops.json"


def test_every_isolation_candidate_has_a_probe_result():
    ledger = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
    allowed, refused = set(ledger["ops"]), set(ledger["refused"])
    candidates = {
        edge["op"] for edge in _graph()["edges"]
        if (edge.get("executor") or {}).get("kind") == "python"
        and (not edge["verified_executable"] or edge["executor"].get("isolation") == "worker")
    }
    assert not allowed & refused
    assert not candidates - (allowed | refused), sorted(candidates - (allowed | refused))
    assert date.fromisoformat(ledger["generated_date"]).isoformat() == ledger["generated_date"]
    assert ledger["numpy_version"]


def test_isolation_probe_matches_parameter_names():
    ledger = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
    drift = {}
    for op, record in ledger["ops"].items():
        actual = {row["name"] for row in record["params"]}
        expected = {row["name"] for row in opassist.param_spec(op) if row["kind"] != "data"}
        if actual != expected:
            drift[op] = (sorted(expected - actual), sorted(actual - expected))
    assert not drift, drift


def test_isolated_graph_uses_the_probed_schema():
    from fullseye.opsearch import PKG_GRAPH, _load_json

    ledger = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))["ops"]
    edges = {edge["op"]: edge for edge in _load_json(PKG_GRAPH)["edges"]
             if (edge.get("executor") or {}).get("isolation") == "worker"}
    assert set(edges) == set(ledger)
    for op, edge in edges.items():
        assert [(r["name"], r["kind"]) for r in edge["parameter_schema"]] == [
            (r["name"], r["kind"]) for r in ledger[op]["params"]
        ], op


def test_newly_executable_volume_ops_match_a_single_voxel(catalog, store):
    voxel = np.zeros((5, 5, 5))
    voxel[2, 2, 2] = 1
    handle = store.put(voxel, sort="voxel", provenance=[])["handle"]
    offset = np.indices(voxel.shape) - 2
    cubes = np.max(np.abs(offset), axis=0)
    euclidean = np.sqrt(np.sum(offset**2, axis=0))
    signed = euclidean.copy()
    signed[2, 2, 2] = -1
    torch_ops = {"edt_jfa": euclidean, "signed_distance_field": signed}
    for op, expected in (("morph_dilate3d", cubes <= 1), *torch_ops.items()):
        if op in torch_ops:
            # 距離場の 2 op は torch で計算する。torch の無い環境(CI の py3.12 / py3.14)では、上の op を確かめてから、
            # 確かめていない op の名前を出して skip する。torch があるはずの環境(CI の py3.11)では失敗になる。
            try:
                requires_backend("torch")
            except pytest.skip.Exception as skipped:
                pytest.skip("%s (not checked: %s)" % (skipped.msg, ", ".join(torch_ops)))
        actual = _result(catalog, store, [{"op": op, "inputs": [handle]}])
        np.testing.assert_allclose(actual, expected, rtol=1e-7, atol=0)


def test_newly_executable_convex_hull_gap_matches_parallel_faces(catalog, store):
    tetrahedron = np.array([[0, 0, 0], [0, 1, 0], [0, 0, 1], [1, 0, 0]], dtype=float)
    handles = [store.put(p, sort="points", provenance=[])["handle"]
               for p in (tetrahedron, tetrahedron + [4, 0, 0])]
    result = _result(catalog, store, [{"op": "convex_hull_gap", "inputs": handles}])
    assert result["separated"] is True
    assert result["gap_lower"] == pytest.approx(3)
    assert result["gap_upper"] == pytest.approx(3)


def test_newly_executable_oct_scan_has_the_requested_sampling_grid(catalog, store):
    params = {"n_columns": 12, "n_pixels": 256, "width_um": 200.0}
    result = _result(catalog, store, [{"op": "oct_bscan_simulate", "params": params}])
    assert result["kind"] == "oct_bscan_spectra"
    assert result["spectra"].shape == (12, 256)
    np.testing.assert_allclose(result["x_um"], np.linspace(0, 200, 12), atol=1e-12, rtol=0)
