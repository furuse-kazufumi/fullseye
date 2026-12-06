"""MC10 採点ストア巻き戻しと MC9 警告の回帰試験 / score-store rollback and warning regressions."""
from __future__ import annotations

import os
import types
import warnings

import numpy as np
import pytest

import fullseye
from fullseye.mcp import Catalog, call_tool
from fullseye.mcp import server as server_module
from fullseye.mcp.handles import HandleError, HandleStore


GOOD_BLOB_PIPELINE = [
    {"op": "gaussian"},
    {"op": "tophat", "a": 0.9},
    {"op": "otsu"},
    {"op": "count_obj"},
]
BAD_BLOB_PIPELINE = [{"op": "otsu"}, {"op": "count_obj"}]


def _snapshot(store: HandleStore) -> dict:
    return {
        "meta": {key: dict(value) for key, value in store._meta.items()},
        "order": list(store._meta),
        "stats": store.stats(),
        "files": {key: set(value) for key, value in store._files.items()},
        "viewers": dict(store._viewers),
    }


def _score_fixture(max_items=4):
    catalog = Catalog.load()
    store = HandleStore(roots=[], max_items=max_items, max_bytes=8 * 1024 * 1024)
    task = call_tool("fullseye_make_task", {"kind": "blob_count", "seed": 0}, catalog, store)
    assert not task["isError"], task
    victim = store.put(np.zeros((8, 8), dtype=np.float32),
                       sort="seq<image>", provenance=[{"owner": "victim"}])["handle"]
    return catalog, store, task["structuredContent"]["task_id"], victim


def _score(store, catalog, task_id, stages):
    return call_tool("fullseye_score_pipeline",
                     {"task_id": task_id, "stages": stages}, catalog, store)


@pytest.mark.parametrize(
    ("stages", "expected_error", "expected_passed"),
    [
        (GOOD_BLOB_PIPELINE, False, True),
        (BAD_BLOB_PIPELINE, False, False),
    ],
)
def test_mc10_score_restores_user_handles_on_success_and_scored_failure(
    stages, expected_error, expected_passed,
):
    catalog, store, task_id, victim = _score_fixture()
    before = _snapshot(store)

    result = _score(store, catalog, task_id, stages)

    assert result["isError"] is expected_error
    assert result["structuredContent"]["passed"] is expected_passed
    assert result["structuredContent"]["attempt_counted"] is True
    assert _snapshot(store) == before
    assert store.get(victim)[0]["provenance"] == [{"owner": "victim"}]


def test_mc10_score_restores_user_handles_on_executor_exception(monkeypatch):
    catalog, store, task_id, victim = _score_fixture()
    before = _snapshot(store)

    def fail(*_args, **_kwargs):
        raise RuntimeError("injected executor failure")

    monkeypatch.setattr(server_module, "_pipeline_dag", fail)
    result = _score(store, catalog, task_id, GOOD_BLOB_PIPELINE)

    assert result["isError"] is True
    assert result["structuredContent"]["reason"] == "exception"
    assert result["structuredContent"]["attempt_counted"] is True
    assert _snapshot(store) == before
    assert store.get(victim)[0]["provenance"] == [{"owner": "victim"}]


def test_mc10_score_restores_hidden_twin_handles_on_input_independent_refusal(monkeypatch):
    catalog, store, task_id, victim = _score_fixture()
    before = _snapshot(store)
    monkeypatch.setattr(server_module, "_same_output", lambda *_args: True)

    result = _score(store, catalog, task_id, GOOD_BLOB_PIPELINE)

    assert result["isError"] is True
    assert result["structuredContent"]["reason"] == "input_independent"
    assert result["structuredContent"]["attempt_counted"] is True
    assert _snapshot(store) == before
    assert store.get(victim)[0]["provenance"] == [{"owner": "victim"}]


def test_mc10_score_dedup_restores_the_callers_existing_task_handle():
    catalog, store, task_id, _victim = _score_fixture(max_items=8)
    task_handle = next(key for key, meta in store._meta.items()
                       if meta["provenance"] == [{"task": task_id}])
    before_meta = dict(store.get(task_handle)[0])
    before = _snapshot(store)

    result = _score(store, catalog, task_id, GOOD_BLOB_PIPELINE)

    assert result["structuredContent"]["passed"] is True
    assert _snapshot(store) == before
    assert store.get(task_handle)[0] == before_meta


def test_mc10_restore_removes_files_deferred_by_an_eviction(tmp_path):
    store = HandleStore(roots=[], max_items=1, thumb_dir=str(tmp_path))
    victim = store.put(np.zeros((8, 8), dtype=np.float32), sort="image", provenance=[])["handle"]
    thumb = store.write_thumb(victim, np.zeros((8, 8, 3), dtype=np.uint8), "baseline")
    before = _snapshot(store)
    checkpoint = store.begin_transaction()
    try:
        store.put(np.ones((8, 8), dtype=np.float32), sort="image", provenance=[])
    finally:
        store.restore(checkpoint)

    assert _snapshot(store) == before
    assert os.path.exists(thumb)
    assert store._deferred_deletions == set()


def test_mc9_exception_reemits_only_redacted_fallback_warning(monkeypatch, tmp_path):
    secret = str(tmp_path / "private" / "input.npy")

    def failing_apply(*_args, **_kwargs):
        warnings.warn("fallback cannot read %s" % secret,
                      fullseye.FullseyeFallbackWarning, stacklevel=1)
        warnings.warn("ordinary warning %s" % secret, RuntimeWarning, stacklevel=1)
        raise RuntimeError("apply failed")

    monkeypatch.setattr(fullseye, "apply", failing_apply)
    op = types.SimpleNamespace(name="threshold")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        output, degraded, error = server_module._run_op(
            np.zeros((2, 2), dtype=np.float64), op, 0.5, 0.5, True, roots=[str(tmp_path)]
        )

    assert output is None
    assert degraded == []
    assert error["type"] == "RuntimeError"
    assert [record.category for record in caught] == [RuntimeWarning, fullseye.FullseyeFallbackWarning]
    assert str(caught[0].message) == "ordinary warning %s" % secret
    assert "<root>/private/input.npy" in str(caught[1].message).replace("\\", "/")
