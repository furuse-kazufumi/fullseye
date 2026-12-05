import io
import json

import numpy as np
import pytest

from fullseye.mcp import Catalog, call_tool, dispatch
from fullseye.mcp.handles import HandleStore
from fullseye.mcp.server import write_message


def test_mc4_image_errors_redact_paths_through_call_and_dispatch(tmp_path):
    root = tmp_path / "private-root"
    root.mkdir()
    path = root / "corrupt.png"
    path.write_bytes(b"not an image")
    cat = Catalog.load()
    store = HandleStore(roots=[str(root)], thumb_dir=str(tmp_path / "thumbs"))

    with pytest.raises(Exception) as caught:
        call_tool("fullseye_load_image", {"path": str(path), "vision": "none"}, cat, store)
    message = str(caught.value)
    assert str(path) not in message
    assert str(tmp_path) not in message
    assert "<root>/corrupt.png" in message
    assert "unsupported or corrupt image format" in message

    response = dispatch({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "fullseye_load_image",
                    "arguments": {"path": str(path), "vision": "none"},
                    }}, cat, store)
    assert response["error"]["code"] == -32602
    assert str(path) not in json.dumps(response)
    assert "<root>/corrupt.png" in response["error"]["message"]


def test_mc4_safe_exception_detail_handles_repr_and_home_forms(tmp_path, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    store = HandleStore(roots=[str(root)], thumb_dir=str(tmp_path / "thumbs"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    detail = store.safe_exception_detail(
        PermissionError("denied %r" % str(root / "nested" / "locked.npy")))
    assert str(root) not in detail
    assert "locked.npy" in detail
    assert "PermissionError" in detail


def test_mc4_inspect_normalizes_nested_primitive_values_without_new_handles(tmp_path):
    cat = Catalog.load()
    store = HandleStore(roots=[], max_bytes=1_000_000, thumb_dir=str(tmp_path))
    value = (np.array([1, 2], dtype=np.int64), {"score": np.float64(1.5)},
             np.complex64(2 + 3j))
    handle = store.put(value, sort="primitive", provenance=[])["handle"]
    alive = store.stats()["alive"]

    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"},
                       cat, store)
    assert not result.get("isError")
    assert store.stats()["alive"] == alive
    assert result["structuredContent"]["value"] == [[1, 2], {"score": 1.5},
                                                       {"re": 2.0, "im": 3.0}]


def test_mc4_inspect_maps_nonfinite_values_to_null_and_records_them(tmp_path):
    cat = Catalog.load()
    store = HandleStore(roots=[], max_bytes=1_000_000, thumb_dir=str(tmp_path))
    handle = store.put((np.array([np.nan]), np.float64(np.inf)), sort="primitive",
                       provenance=[])["handle"]
    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"}, cat, store)
    structured = result["structuredContent"]
    assert structured["value"] == [[None], None]
    assert structured["non_finite"] == ["value[0][0]", "value[1]"]
    json.dumps(structured, allow_nan=False)


def test_mc4_large_inspect_value_is_dropped_before_list_materialization(tmp_path):
    cat = Catalog.load()
    store = HandleStore(roots=[], max_bytes=10_000_000, thumb_dir=str(tmp_path))
    handle = store.put((np.arange(10_000, dtype=np.int64),), sort="primitive",
                       provenance=[])["handle"]
    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"},
                       cat, store, max_structured_bytes=512)
    assert "structuredContent" not in result
    assert result["_meta"]["fullseye"]["structured_dropped"] is True
    assert result["_meta"]["fullseye"]["limit"] == 512
    assert "omitted" in result["content"][0]["text"]


def test_mc4_serialization_guard_converts_unserializable_response_to_internal_error():
    out = io.BytesIO()
    write_message(out, {"jsonrpc": "2.0", "id": 7,
                        "result": {"value": np.array([1])}}, framing="lines")
    response = json.loads(out.getvalue())
    assert response["error"]["code"] == -32603
