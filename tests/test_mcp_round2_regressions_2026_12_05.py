# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Regression tests for the second MCP bug-fix round / MCP 第 2 巡目の回帰試験。"""
from __future__ import annotations

import json

import numpy as np
import pytest

import fullseye
from fullseye.mcp import Catalog, call_tool
from fullseye.mcp.handles import HandleStore
from fullseye.mcp.tasks import TaskError, TaskStore


@pytest.fixture(scope="module")
def cat():
    return Catalog.load()


def test_pipeline_uses_canonical_sort_aliases_for_parameters_and_outputs(cat):
    """Aliases must reach execution and output rows / alias は実行と出力参照にも届く。"""
    store = HandleStore(roots=[], max_bytes=20_000_000, thumb_dir=None)
    sequence = store.put(
        np.stack([np.linspace(0.0, 1.0, 64).reshape(8, 8)] * 4),
        sort="seq<image>", provenance=[],
    )["handle"]
    mask = store.put(np.ones((8, 8), dtype=np.float64), sort="region", provenance=[])["handle"]
    parameter_result = call_tool(
        "fullseye_pipeline",
        {"handle": sequence, "bindings": {"have:mask": mask},
         "stages": [{"op": "decode_fringe", "params": {"mask": {"ref": "have:mask"}}}],
         "vision": "none"}, cat, store,
    )
    assert not parameter_result.get("isError"), parameter_result
    assert parameter_result["structuredContent"]["completed"] == 1
    assert parameter_result["structuredContent"]["handle"]

    store2 = HandleStore(roots=[], max_bytes=20_000_000, thumb_dir=None)
    image = store2.put(np.arange(64, dtype=np.float64).reshape(8, 8) / 64.0,
                       sort="image", provenance=[])["handle"]
    output_result = call_tool(
        "fullseye_pipeline",
        {"handle": image, "stages": [{"op": "gaussian", "a": 0.5, "b": 0.0}],
         "outputs": ["have:image2d"], "vision": "none"}, cat, store2,
    )
    structured = output_result["structuredContent"]
    assert not output_result.get("isError"), output_result
    assert structured["outputs"] == [{"ref": "have:image", "handle": image, "sort": "image"}]
    assert structured["handle"] == image


def test_export_rejects_large_json_before_materializing(monkeypatch, cat):
    """Large arrays are rejected from their shape estimate / 大配列は見積りで先に拒否する。"""
    store = HandleStore(roots=[], max_bytes=50_000_000, thumb_dir=None)
    handle = store.put(np.zeros((100_000, 3), dtype=np.float64), sort="points",
                       provenance=[])["handle"]
    real_to_jsonable = fullseye.to_jsonable
    calls = []

    def spy(value, sort, **kwargs):
        calls.append((value.shape, value.nbytes, sort))
        return real_to_jsonable(value, sort, **kwargs)

    monkeypatch.setattr(fullseye, "to_jsonable", spy)
    result = call_tool("fullseye_export_json", {"handle": handle}, cat, store,
                       max_structured_bytes=1024)
    assert result.get("isError")
    assert calls == []


def test_typed_json_addon_rejects_large_json_before_materializing(monkeypatch, cat):
    """The typed attachment has the same preflight / 型付き添付も同じ事前判定を使う。"""
    store = HandleStore(roots=[], max_bytes=50_000_000, thumb_dir=None)
    handle = store.put(np.zeros((100_000, 3), dtype=np.float64), sort="points",
                       provenance=[])["handle"]
    real_to_jsonable = fullseye.to_jsonable
    calls = []

    def spy(value, sort, **kwargs):
        calls.append((value.shape, value.nbytes, sort))
        return real_to_jsonable(value, sort, **kwargs)

    monkeypatch.setattr(fullseye, "to_jsonable", spy)
    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"}, cat, store,
                       max_structured_bytes=1024)
    assert not result.get("isError"), result
    assert "json" not in result["structuredContent"]
    assert calls == []


def test_task_store_rolls_back_quota_when_attempt_read_fails(tmp_path):
    """A corrupt attempts file must not consume a truth-key slot / 監査読取失敗で quota を消費しない。"""
    audit = tmp_path / "audit.jsonl"
    attempts = tmp_path / "audit.jsonl.attempts.json"
    attempts.write_text("{broken", encoding="utf-8")
    store = TaskStore(secret="s" * 32, audit_path=str(audit), max_truth_keys=1)

    with pytest.raises(TaskError) as first:
        store.make("blob_count", 1)
    assert first.value.reason == "attempt_store_unavailable"
    assert store._attempts == {}
    assert not store._items
    assert not store._pending_truth_keys

    attempts.write_text(json.dumps({}), encoding="utf-8")
    second = store.make("edge_subpixel", 2)
    assert second.kind == "edge_subpixel"
