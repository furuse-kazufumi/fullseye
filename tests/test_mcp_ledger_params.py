# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""台帳引数の型と MCP 実行の回帰試験 / Ledger parameter kinds and MCP execution regressions."""

import inspect

import pytest

import opassist
from fullseye.mcp import server
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.handles import HandleStore
from fullseye.mcp.opworker import close_worker


def _spec(op, name):
    return next(row for row in opassist.param_spec(op) if row["name"] == name)


@pytest.fixture(scope="module")
def catalog():
    yield Catalog.load()
    close_worker()


@pytest.fixture
def store(tmp_path):
    return HandleStore(thumb_dir=str(tmp_path))


def _run(catalog, store, stages):
    return server.call_tool("fullseye_pipeline", {"stages": stages, "vision": "none"}, catalog, store)


def _result(catalog, store, stages):
    reply = _run(catalog, store, stages)
    assert not reply["isError"], reply["content"]
    stage = reply["structuredContent"]["stages"][-1]
    return store.get(stage.get("value_handle") or stage["handle"])[1]


@pytest.mark.parametrize(("op", "param", "value"), [
    ("lens_catalog", "maker", "Fujinon"),
    ("sensor_catalog", "maker", "Sony"),
    ("light_catalog", "kind", "ring"),
    ("glass_map", "material_class", "glass"),
])
def test_mcp_filters_catalogues_by_optional_text(catalog, store, op, param, value):
    fn = opassist._ledger_entry(op)[1]["func"]
    expected = fn(**{param: value})
    assert 0 < len(expected) < len(fn())
    actual = _result(catalog, store, [{"op": op, "params": {param: value}}])
    assert actual == expected
    if op == "lens_catalog":
        assert set(actual) == {"Fujinon HF8XA-1", "Fujinon HF25XA-1", "Fujinon HF35XA-1"}


def test_mcp_refuses_a_number_for_a_catalogue_text_filter(catalog, store):
    reply = _run(catalog, store, [{"op": "lens_catalog", "params": {"maker": 1.0}}])
    assert reply["isError"]
    assert reply["structuredContent"]["errors"][0]["reason"] == "parameter_type_mismatch"


@pytest.mark.parametrize(("op", "param", "value"), [
    ("cut_force_atkins", "model", "slice_push"),
    ("interp_barycentric", "nodes", "chebyshev2"),
])
def test_optional_model_and_node_names_are_text(op, param, value):
    row = _spec(op, param)
    assert row["kind"] == "text" and row["default"] is None
    assert server._check_isolated_param(op, row, value) is None


def test_optional_str_and_int_annotations_never_fall_back_to_number():
    bad = []
    for op in opassist.known_ops():
        fn = opassist._ledger_entry(op)[1]["func"]
        try:
            params = inspect.signature(fn).parameters
        except (TypeError, ValueError):
            continue
        for row in opassist.param_spec(op):
            p = params[row["name"]]
            ann = p.annotation
            if not isinstance(ann, str):
                ann = getattr(ann, "__name__", str(ann))
            ann = ann.replace(" ", "").removeprefix("typing.")
            if p.default is None and row["kind"] == "number" and ann in {
                "str", "int", "str|None", "None|str", "int|None", "None|int",
                "Optional[str]", "Optional[int]",
            }:
                bad.append((op, p.name, ann))
    assert not bad, bad


@pytest.mark.parametrize(("op", "param", "value"), [
    ("stft", "hop", 128),
    ("register_mi", "levels", 2),
])
def test_optional_numeric_parameters_still_accept_numbers(op, param, value):
    row = _spec(op, param)
    assert row["kind"] in {"int", "number"}
    assert server._check_isolated_param(op, row, value) is None
