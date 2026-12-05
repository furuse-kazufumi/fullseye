"""回帰テスト for the MCP transaction fixes / MCP の状態ロールバック回帰テスト。"""

import numpy as np
import pytest

from fullseye.mcp import Catalog, call_tool
from fullseye.mcp.handles import HandleError, HandleStore
from fullseye.mcp import server as server_module


def _alive(store, handle):
    try:
        store.get(handle)
        return True
    except HandleError:
        return False


def test_failed_pipeline_restores_handles_and_eviction(monkeypatch):
    catalog = Catalog.load()
    store = HandleStore(roots=[], max_items=4, max_bytes=10_000_000)
    victim = store.put(np.full((64, 64), 0.11), sort="image", provenance=[{"seed": "victim"}])["handle"]
    source = store.put(np.linspace(0.0, 1.0, 64 * 64).reshape(64, 64),
                       sort="image", provenance=[{"seed": "source"}])["handle"]
    original = server_module.get_system
    monkeypatch.setattr(server_module, "get_system",
                        lambda name: 70_000 if name == "mcp_pipeline_max_intermediate_bytes" else original(name))

    stages = [{"op": "gaussian", "a": 0.1, "b": 0.5},
              {"op": "gaussian", "a": 0.2, "b": 0.5},
              {"op": "gaussian", "a": 0.3, "b": 0.5}]
    for _ in range(3):
        result = call_tool("fullseye_pipeline",
                           {"handle": source, "vision": "none", "stages": stages},
                           catalog, store)
        assert result["isError"]
        failed = next(row for row in result["structuredContent"]["stages"] if row["status"] == "failed")
        assert failed["reason"] == "resource_limit"
        assert store.stats()["alive"] == 2
        assert _alive(store, victim)
        assert _alive(store, source)


def test_make_task_rolls_back_when_input_handle_cannot_be_stored():
    catalog = Catalog.load()
    store = HandleStore(roots=[], max_items=4, max_bytes=1)
    tasks = server_module._task_store(store)
    checkpoint = tasks.checkpoint()
    put_calls = []
    original_put = store.put

    def spy_put(*args, **kwargs):
        put_calls.append({
            "items": len(tasks._items),
            "attempts": tasks._attempts.copy(),
            "pending": tasks._pending_truth_keys.copy(),
        })
        return original_put(*args, **kwargs)

    store.put = spy_put
    for seed in range(3):
        with pytest.raises(server_module.ArgError, match="above byte limit"):
            call_tool("fullseye_make_task", {"kind": "blob_count", "seed": seed}, catalog, store)
        assert put_calls[-1]["items"] == 1
        assert put_calls[-1]["attempts"]
        assert not put_calls[-1]["pending"]
        assert tasks.checkpoint() == checkpoint
    assert len(put_calls) == 3


def test_score_type_gate_does_not_resave_evicted_task_input():
    catalog = Catalog.load()
    store = HandleStore(roots=[], max_items=2, max_bytes=10_000_000)
    task = call_tool("fullseye_make_task", {"kind": "blob_count", "seed": 11}, catalog, store)["structuredContent"]
    task_id = task["task_id"]
    task_input = task["input"]["handle"]
    victim = store.put(np.full((5, 5), 0.23), sort="image", provenance=[{"seed": "victim"}])["handle"]
    store.put(np.full((5, 5), 0.37), sort="image", provenance=[{"seed": "other"}])
    assert not _alive(store, task_input)
    assert victim in store._meta

    result = call_tool("fullseye_score_pipeline",
                       {"task_id": task_id, "stages": [{"op": "not_a_real_op"}]},
                       catalog, store)
    content = result["structuredContent"]
    assert result["isError"]
    assert content["reason"] == "type_gate"
    assert content["attempt_counted"] is False
    assert not _alive(store, task_input)
    assert _alive(store, victim)
