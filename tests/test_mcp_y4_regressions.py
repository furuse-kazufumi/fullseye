"""回帰テスト for the MCP transaction fixes / MCP の状態ロールバック回帰テスト。"""

import os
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


def _rpc_call(name, arguments, catalog, store):
    return server_module.dispatch({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }, catalog, store)


def test_failed_thumbnail_write_rolls_back_new_handle_and_lru_eviction(tmp_path):
    np.save(tmp_path / "incoming.npy", np.ones((8, 8), dtype=np.float64))
    store = HandleStore(roots=[str(tmp_path)], max_items=2,
                        thumb_dir=str(tmp_path / "thumbs"))
    catalog = Catalog.load()
    victim = store.put(np.zeros((8, 8)), sort="image", provenance=[])["handle"]
    existing = store.put(np.full((8, 8), 0.25), sort="image", provenance=[])["handle"]
    before_stats = store.stats()
    before_files = {key: set(paths) for key, paths in store._files.items()}
    before_order = list(store._meta)

    def fail_write(_handle, _rgb, _tag):
        raise OSError("simulated disk full")

    store.write_thumb = fail_write
    response = _rpc_call("fullseye_load_image",
                         {"path": "incoming.npy", "vision": "thumb"},
                         catalog, store)

    assert response["error"]["code"] == -32603
    assert _alive(store, victim) and _alive(store, existing)
    assert store.stats() == before_stats
    assert list(store._meta) == before_order
    assert store._files == before_files


def test_failed_pipeline_restores_evicted_thumbnail_file(monkeypatch, tmp_path):
    import fullseye
    import imgio

    thumb_dir = tmp_path / "thumbs"

    def fake_save(path, rgb):
        with open(path, "wb") as fh:
            fh.write(b"thumbnail:%s" % str(np.asarray(rgb).shape).encode())

    monkeypatch.setattr(imgio, "save", fake_save)
    store = HandleStore(roots=[], max_items=2, thumb_dir=str(thumb_dir))
    catalog = Catalog.load()
    victim = store.put(np.zeros((8, 8)), sort="image", provenance=[])["handle"]
    thumb = store.write_thumb(victim, np.zeros((8, 8, 3), dtype=np.uint8), "baseline")
    source = store.put(np.linspace(0.0, 1.0, 64).reshape(8, 8),
                       sort="image", provenance=[])["handle"]
    before_stats = store.stats()
    calls = []

    def fail_on_second_stage(value, name, a=0.5, b=0.5, **kwargs):
        calls.append(name)
        if len(calls) == 1:
            return np.asarray(value) + 0.125
        return np.full_like(np.asarray(value), np.nan)

    monkeypatch.setattr(fullseye, "apply", fail_on_second_stage)
    result = call_tool(
        "fullseye_pipeline",
        {"handle": source, "vision": "none",
         "stages": [
             {"op": "gaussian", "a": 0.1, "b": 0.5},
             {"op": "gaussian", "a": 0.2, "b": 0.5},
         ]},
        catalog, store)

    assert result["isError"] is True
    assert calls == ["gaussian", "gaussian"]
    assert _alive(store, victim)
    assert os.path.exists(thumb)
    assert thumb in store._files[victim]
    assert store.stats() == before_stats


def _viewer_spec():
    import json
    import pocviewer as pv

    tx = {"ja": "text"}
    return json.loads(json.dumps(
        pv.viewer_spec(
            "viewer-repro", tx, tx, tx,
            [pv.viewer_points_tab(
                "points", tx, "passed", tx,
                [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]],
                val=[0.0, 1.0], cbar={"lo": 0, "hi": 1},
            )],
        ),
        default=lambda value: value.tolist(),
    ))


def test_failed_viewer_write_preserves_old_file_and_quota(monkeypatch, tmp_path):
    import os
    import fullseye.mcp.handles as handles_module

    store = HandleStore(roots=[], thumb_dir=str(tmp_path), max_viewer_files=1)
    catalog = Catalog.load()
    viewer_spec = _viewer_spec()
    old_path = _rpc_call("fullseye_write_viewer",
                         {"spec": viewer_spec, "name": "old"},
                         catalog, store)["result"]["structuredContent"]["path"]
    old_bytes = open(old_path, "rb").read()
    new_path = os.path.join(str(tmp_path), "new.html")
    real_replace = handles_module.os.replace

    def fail_new(source, destination):
        if os.path.normcase(os.fspath(destination)) == os.path.normcase(new_path):
            raise OSError("simulated disk full")
        return real_replace(source, destination)

    monkeypatch.setattr(handles_module.os, "replace", fail_new)
    response = _rpc_call("fullseye_write_viewer",
                         {"spec": viewer_spec, "name": "new"},
                         catalog, store)

    assert response["error"]["code"] == -32603
    assert os.path.exists(old_path)
    assert open(old_path, "rb").read() == old_bytes
    assert any(row[0] == old_path for row in store._viewers.values())
    assert not os.path.exists(new_path)
    assert len(store._viewers) == 1
