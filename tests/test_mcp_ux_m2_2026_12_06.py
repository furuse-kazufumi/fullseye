"""MCP UX-M2 regressions / MCP UX-M2 の案内文回帰。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fullseye.mcp import server
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.handles import HandleStore, SAMPLE_DIR


@pytest.fixture
def mcp_store() -> tuple[Catalog, HandleStore]:
    return Catalog.load(), HandleStore(roots=[SAMPLE_DIR])


def test_schema_errors_name_constraints_received_values_and_close_names(monkeypatch) -> None:
    """Schema failures identify the repair values / schema 違反は直し方を示す。"""
    monkeypatch.setenv("FULLSEYE_LANG", "en")
    import fsi18n
    fsi18n.set_language(None)
    with pytest.raises(server.ArgError, match=r'one of \["auto", "none", "thumb"\].*small'):
        server._validate({"type": "object", "properties": {
            "vision": {"type": "string", "enum": ["auto", "none", "thumb"]}},
            "additionalProperties": False}, {"vision": "small"})
    with pytest.raises(server.ArgError, match=r"at most 1\.0.*1\.5"):
        server._validate({"type": "object", "properties": {
            "a": {"type": "number", "maximum": 1.0}}, "additionalProperties": False}, {"a": 1.5})
    with pytest.raises(server.ArgError, match=r"allowed arguments: \[.*color.*\].*color"):
        server._validate({"type": "object", "properties": {
            "color": {"type": "boolean"}}, "additionalProperties": False}, {"colour": True})
    with pytest.raises(server.ArgError, match=r"at least 2 items.*received: 1"):
        server._validate({"type": "object", "properties": {
            "lines": {"type": "array", "minItems": 2}}, "additionalProperties": False}, {"lines": [1]})
    with pytest.raises(server.ArgError, match=r"at least 2 characters.*received: 0"):
        server._validate({"type": "object", "properties": {
            "query": {"type": "string", "minLength": 2}}, "additionalProperties": False}, {"query": ""})


def test_unknown_named_parameter_is_one_error(mcp_store) -> None:
    """An unknown physical name does not become a second range error."""
    cat, store = mcp_store
    handle = server.call_tool("fullseye_load_image", {"path": "coins", "vision": "none"}, cat, store)[
        "structuredContent"]["handle"]
    result = server.call_tool("fullseye_pipeline", {
        "handle": handle, "stages": [{"op": "gaussian", "params": {"sigma": 2}}],
    }, cat, store)
    errors = result["structuredContent"]["errors"]
    assert [error["reason"] for error in errors] == ["unknown_parameter"]
    assert "sigma_px" in result["content"][0]["text"]


def test_sort_guidance_has_three_candidates_on_both_validation_surfaces(mcp_store) -> None:
    """Sort mismatches carry three concrete repairs / 型不一致は候補を三つ返す。"""
    cat, store = mcp_store
    checked = server.validate_pipeline([{"op": "count_obj"}], "image", cat)
    error = next(error for error in checked["errors"] if error["reason"] == "sort_mismatch")
    assert len(error["fixes"]) == 3
    assert "regiongrowing" in checked["errors"][0]["fixes"][0]["stage"]
    assert any(fix["stage"] in {"otsu", "threshold"} for fix in error["fixes"])
    handle = server.call_tool("fullseye_load_image", {"path": "coins", "vision": "none"}, cat, store)[
        "structuredContent"]["handle"]
    with pytest.raises(server.ArgError) as exc_info:
        server.call_tool("fullseye_apply", {"handle": handle, "op": "count_obj"}, cat, store)
    assert len(exc_info.value.data["fixes"]) == 3
    assert "regiongrowing" in str(exc_info.value)


def test_stack_error_names_every_file_and_shape(mcp_store) -> None:
    """Ragged stacks explain their source files / 不揃いの形をファイル別に示す。"""
    cat, store = mcp_store
    with pytest.raises(server.ArgError, match=r"coins=\[303, 384\].*camera=\[512, 512\]"):
        server.call_tool("fullseye_load_stack", {
            "paths": ["coins", "camera"], "sort": "seq<image>"}, cat, store)


def test_all_listed_samples_have_bilingual_descriptions(mcp_store) -> None:
    """Every advertised sample explains its content in both languages."""
    cat, store = mcp_store
    result = server.call_tool("fullseye_list_samples", {}, cat, store)
    rows = result["structuredContent"]["sample_details"]
    assert rows and all(row["what"] and row["what_ja"] for row in rows)
    manifest = json.loads((Path(SAMPLE_DIR) / "manifest.json").read_text(encoding="utf-8"))
    images = manifest["images"]
    assert images
    assert all(item.get("description") and item.get("description_ja") for item in images)
