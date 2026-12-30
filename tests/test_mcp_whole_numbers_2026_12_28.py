# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Whole numbers through MCP: a table of row numbers (the faces of a mesh) stays whole, a camera matrix stays decimal.

What an argument is comes from the ledger (its kind), never from how the numbers look: ``[[1, 0, 0], ...]`` is a matrix for one
operator and a table of corners for another.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

import fullseye
import meshunfold
from fullseye.mcp import Catalog, server
from fullseye.mcp.handles import HandleStore

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import mcp_isolated_probe as probe  # noqa: E402

N = 12
ANGLE = np.linspace(0, 2 * np.pi, N, endpoint=False)
TUBE = np.array([[10 * np.cos(t), 10 * np.sin(t), z] for z in (0.0, 5.0, 11.0) for t in ANGLE])
FACES = [f for r in (0, N) for k in range(N) for f in
         ([r + k, r + (k + 1) % N, r + N + k], [r + (k + 1) % N, r + N + (k + 1) % N, r + N + k])]


@pytest.fixture(scope="module", autouse=True)
def worker():
    from fullseye.mcp.opworker import close_worker
    yield
    close_worker()


@pytest.fixture
def cat(monkeypatch):
    """The catalogue with ``mesh_cut_open`` as the probe and the generator of the graph write it (they are run by hand)."""
    import gen_op_facets
    import opassist
    from fullseye.opsearch import _graph
    edge = next(e for e in _graph()["edges"] if e["op"] == "mesh_cut_open")
    faces = np.asarray(FACES)
    rows = probe._whole_number_tables(probe._param_rows([sp for sp in opassist.param_spec("mesh_cut_open") if sp["kind"] != "data"],
                                                        op="mesh_cut_open"), {"faces": faces})
    row = next(x for x in probe._candidates() if x[0] == "mesh_cut_open")
    made = {"verified_executable": True, "parameter_schema": gen_op_facets._isolated_parameter_schema(rows),
            "executor": dict(edge["executor"], isolation="worker", ledger_module=row[2], ledger_table=row[3], key="mesh_cut_open",
                             data_names=["vertices"], literal_inputs=[], array_params=["faces"])}
    for key, value in made.items():
        monkeypatch.setitem(edge, key, value)
    monkeypatch.setattr(server, "_NORMALIZED_GRAPH_EDGES", None)
    yield Catalog.load()
    server._NORMALIZED_GRAPH_EDGES = None


def _cut(cat, faces):
    store = HandleStore()
    h = store.put(TUBE.copy(), sort="mesh", provenance=[])["handle"]
    result = server.call_tool("fullseye_pipeline", {"stages": [{"op": "mesh_cut_open", "inputs": [h], "params": {"faces": faces}}],
                                                    "vision": "none"}, cat, store)
    sc = result["structuredContent"]
    return result, None if result["isError"] else store.get(sc["handle"])[1]


@pytest.mark.parametrize("faces", [FACES, [[float(v) for v in f] for f in FACES]], ids=["whole", "3.0"])
def test_the_faces_of_a_mesh_arrive_as_whole_numbers(cat, faces):
    result, got = _cut(cat, faces)
    assert result["isError"] is False, result["content"][0]["text"]
    want = meshunfold.mesh_cut_open(TUBE, np.asarray(FACES))
    np.testing.assert_array_equal(got[0], want[0])
    np.testing.assert_array_equal(got[1], want[1])
    assert np.asarray(got[1]).dtype.kind in "iu"


@pytest.mark.parametrize("bad", [[[0, 1.5, 2]], [[0, True, 2]], [[0, 1, 10 ** 16]], [[0, 1, 10 ** 400]], [[0, "1", 2]], [[0, None, 2]],
                                 [[[[[0]]]]], [[0, 1, 2], [0, 1]]],
                         ids=["fraction", "bool", "1e16", "1e400", "text", "null", "deep", "ragged"])
def test_a_table_that_is_not_one_of_whole_numbers_is_refused(cat, bad):
    try:
        result, _ = _cut(cat, bad)
    except server.ArgError:
        return
    assert result["isError"] is True


def test_a_matrix_written_in_whole_numbers_is_still_decimal(monkeypatch):
    points = np.array([[1.0, 2.0, 4.0], [3.0, 1.0, 5.0]])
    seen = []
    real = server._run_isolated_stage
    monkeypatch.setattr(server, "_run_isolated_stage", lambda e, d, p, **kw: (seen.append(p["K"].dtype), real(e, d, p, **kw))[1])
    got = []
    for K in ([[3, 0, 1], [0, 3, 1], [0, 0, 1]], [[3.0, 0.0, 1.0], [0.0, 3.0, 1.0], [0.0, 0.0, 1.0]]):
        store = HandleStore()
        h = store.put(points, sort="points", provenance=[])["handle"]
        r = server.call_tool("fullseye_pipeline", {"stages": [{"op": "project_points", "inputs": [h], "params": {"K": K}}]},
                             Catalog.load(), store)
        assert r["isError"] is False, r["content"][0]["text"]
        got.append(store.get(r["structuredContent"]["handle"])[1])
    assert seen == [np.float64, np.float64]
    np.testing.assert_array_equal(got[0], got[1])


def test_only_the_sample_decides_what_is_a_table_of_whole_numbers():
    rows = [{"name": n, "kind": "number"} for n in ("faces", "K", "count")] + [{"name": "mode", "kind": "choice"}]
    out = probe._whole_number_tables(rows, {"faces": np.zeros((2, 3), np.int32), "K": np.eye(3), "count": 3})
    assert [r["kind"] for r in out] == ["int", "number", "number", "choice"]


def test_a_number_that_a_decimal_cannot_hold_is_refused():
    assert server._scalar_of(2 ** 53, "x") == 2 ** 53 and server._scalar_of(np.uint8(200), "x") == 200
    for big in (2 ** 53 + 1, np.int64(2 ** 60 + 1), np.uint64(2 ** 64 - 1)):
        with pytest.raises(server.ArgError, match="exactly"):
            server._scalar_of(big, "x")
    for value, fits in ((2 ** 53, True), (2 ** 60, True), (2 ** 53 + 1, False), (10 ** 400, False)):
        envelope = {"fullseye_sort": "feature", "version": 1, "payload": {"value": value}}
        if fits:
            assert fullseye.from_jsonable(envelope)[0] == value
        else:
            with pytest.raises(ValueError, match="exactly"):
                fullseye.from_jsonable(envelope)


def test_a_huge_parameter_is_refused_and_not_an_internal_error():
    row = {"name": "n", "kind": "number"}
    assert server._check_isolated_param("x", row, 10 ** 15) is None
    for bad in (10 ** 400, -10 ** 400, [1, 10 ** 400], 10 ** 15 + 1, True):
        assert "must be" in server._check_isolated_param("x", row, bad)


def test_labels_of_64_bits_are_printed_as_they_are():
    big = 2 ** 53 + 1
    assert str(big) in "\n".join(server._array_lines(np.array([[big, 2]]), "labels"))
    assert "9.0" in "\n".join(server._array_lines(np.array([[9, 2]]), "labels"))       # small ones as before
