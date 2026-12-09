"""MCP UX-M1 response-shape regressions / MCP UX-M1 応答形式の回帰検査."""

from __future__ import annotations

import numpy as np

from fullseye.mcp import server
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.handles import HandleStore


def test_compact_summary_keeps_next_step_and_candidate_names() -> None:
    """Compact text keeps the fields needed by text-only agents."""
    text = server._structured_summary({
        "ok": False,
        "reason": "candidate_not_unique",
        "op": "otsu",
        "candidates": [{"name": "otsu"}, {"name": "threshold"}, {"name": "adaptive_threshold"}],
        "hint": "choose one candidate",
        "next_tool": "fullseye_choose",
        "fixes": [{"call": "fullseye_load_image(path=...)"}],
    })
    assert "op=otsu" in text
    assert "candidates=otsu,threshold,adaptive_threshold" in text
    assert "hint=choose one candidate" in text
    assert "next_tool=fullseye_choose" in text
    assert "fix=fullseye_load_image(path=...)" in text


def test_pipeline_unknown_stage_ref_is_one_error_and_explicit_inputs_are_tool_errors() -> None:
    """An unknown stage ref is actionable and does not add a false sort mismatch."""
    cat = Catalog.load()
    store = HandleStore(roots=[])
    handle = store.put(np.zeros((8, 8)), sort="image", provenance=[])["handle"]
    result = server.call_tool(
        "fullseye_pipeline",
        {"handle": handle, "stages": [{"op": "gaussian", "inputs": ["stage:0"]}]},
        cat,
        store,
    )
    assert result["isError"] is True
    errors = result["structuredContent"]["errors"]
    assert [error["reason"] for error in errors] == ["unknown_input_ref"]
    text = result["content"][0]["text"]
    assert "stage:1" in text and "have:image" in text
    assert "sort_mismatch" not in text


def test_pipeline_implicit_validation_error_keeps_checked_data() -> None:
    """Implicit validation errors remain JSON-RPC -32602 with checked data."""
    response = server.dispatch(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "fullseye_pipeline", "arguments": {
                "stages": [{"op": "gaussian"}],
            }},
        },
        Catalog.load(),
        HandleStore(roots=[]),
    )
    assert response["error"]["code"] == -32602
    assert response["error"]["data"]["errors"][0]["reason"] == "input_arity_mismatch"
    assert "段 1 gaussian: input_arity_mismatch" in response["error"]["message"]


def test_failed_pipeline_suggestion_is_error_with_reason_and_candidates() -> None:
    """A non-unique suggestion cannot be consumed as a successful proposal."""
    result = server.call_tool(
        "fullseye_suggest_pipeline",
        {"query": "otsu threshold", "start_sort": "image", "goal_sort": "region"},
        Catalog.load(),
    )
    assert result["isError"] is True
    structured = result["structuredContent"]
    assert structured["ok"] is False
    assert structured["reason"] == "candidate_not_unique"
    assert len(structured["candidates"]) >= 3
    assert all(name in result["content"][0]["text"] for name in (
        row["name"] for row in structured["candidates"][:3]
    ))
