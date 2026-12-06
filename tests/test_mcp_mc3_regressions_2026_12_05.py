import numpy as np
import pytest

from fullseye.mcp import Catalog, call_tool
from fullseye.mcp import server as S
from fullseye.mcp import tasks as T
from fullseye.mcp.diagnose import side_by_side, stats_of
from fullseye.mcp.handles import HandleStore


@pytest.mark.parametrize("shape", [(0, 0, 3), (0, 4, 3), (4, 0, 3), (1, 1, 3)])
def test_empty_and_single_pixel_colour_inputs_are_safe_for_stats_thumb_and_preview(tmp_path, shape):
    value = np.zeros(shape, dtype=np.float64)
    stats = stats_of(value)
    assert stats["shape"] == list(shape)
    preview = side_by_side(value, None, out_is_quantity=False)
    if shape[0] == 0 or shape[1] == 0:
        assert preview is None
    else:
        assert preview.shape[0] == 96 and preview.shape[2] == 3

    path = tmp_path / "input.npy"
    np.save(path, value, allow_pickle=False)
    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path / "thumbs"))
    result = call_tool("fullseye_load_image", {"path": str(path), "vision": "thumb"}, Catalog.load(), store)
    assert result["isError"] is False, result
    assert result["structuredContent"]["stats"]["shape"] == list(shape)


def test_score_audit_preflight_does_not_evict_existing_handles(tmp_path):
    audit_dir = tmp_path / "audit-dir"
    audit_dir.mkdir()
    store = HandleStore(roots=[], max_items=1, max_bytes=10_000_000)
    store._fullseye_tasks = T.TaskStore(audit_path=str(audit_dir))
    made = call_tool("fullseye_make_task", {"kind": "blob_count", "seed": 7}, Catalog.load(), store)
    task_id = made["structuredContent"]["task_id"]
    sentinel = store.put(np.arange(16.0).reshape(4, 4), sort="image", provenance=[])["handle"]

    result = call_tool("fullseye_score_pipeline", {
        "task_id": task_id, "stages": [{"op": "otsu"}]
    }, Catalog.load(), store)
    assert result["structuredContent"]["reason"] == "audit_store_unavailable"
    assert list(store._meta) == [sentinel]
    assert store._fullseye_tasks.attempts_of("blob_count", 7) == 0


def test_pipeline_does_not_return_evicted_nested_handles():
    store = HandleStore(roots=[], max_items=1, max_bytes=64 * 1024 * 1024)
    result = call_tool("fullseye_pipeline", {
        "stages": [{"op": "bottle_image", "params": {
            "radius_mm": 30.0, "wall_mm": 2.0, "height_mm": 120.0,
            "fill_fraction": 0.6, "n_glass": 1.52, "n_liquid": 1.333,
            "pixel_pitch_um": 200.0,
        }}],
        "vision": "none",
    }, Catalog.load(), store)
    assert result["isError"] is False, result
    structured = result["structuredContent"]
    row = structured["stages"][0]
    refs = [structured.get("handle"), row.get("value_handle")]
    refs.extend(field.get("handle") for field in row.get("field_handles", []))
    refs = list(dict.fromkeys(ref for ref in refs if ref))
    for ref in refs:
        store.get(ref)
    assert row.get("field_handles", []) == []


@pytest.mark.parametrize("value", [np.full((4, 4), np.nan), np.full((4, 4), np.inf)])
def test_all_nonfinite_arrays_are_escalated(value):
    store = HandleStore(roots=[], max_bytes=1_000_000)
    handle = store.put(value, sort="image", provenance=[])["handle"]
    result = call_tool("fullseye_inspect", {
        "handle": handle, "vision": "none"
    }, Catalog.load(), store)
    structured = result["structuredContent"]
    assert structured["verdict"] == "nonfinite"
    assert structured["escalate"] is True
    assert "non-finite" in " ".join(structured["reasons"])
