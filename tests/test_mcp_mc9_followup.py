"""MC9 MCP redaction follow-up regressions / MC9 MCP 伏せ字の回帰試験。"""
from __future__ import annotations

import json
import warnings

import numpy as np
import pytest

from fullseye.mcp import Catalog, dispatch
from fullseye.mcp.handles import safe_exception_detail
from fullseye.mcp.handles import HandleStore


@pytest.mark.parametrize("message", [
    "cannot read ./data/a.png",
    "load ./examples/data/coins.png failed",
])
def test_mc9_dot_slash_relative_names_keep_their_context(message):
    assert safe_exception_detail(ValueError(message), roots=[], include_type=False) == message


def test_mc9_dot_slash_embedded_in_a_name_remains_fail_closed():
    message = "model.onnx./home/alice/secret.npy"
    assert safe_exception_detail(OSError(message), roots=[], include_type=False) == "details omitted"


def test_mc9_http_url_path_keeps_context_but_query_path_is_fail_closed():
    assert safe_exception_detail(
        ValueError("load https://example.com/docs/x failed"),
        roots=[], include_type=False,
    ) == "load https://example.com/docs/x failed"
    assert safe_exception_detail(
        OSError("HTTP 404: https://example.com/load?path=/home/alice/x.npy"),
        roots=[], include_type=False,
    ) == "details omitted"


def test_mc9_in_process_fallback_warning_redacts_stderr_text(tmp_path, monkeypatch):
    import fullseye

    image = np.zeros((4, 4), dtype=np.float64)
    store = HandleStore(roots=[str(tmp_path)], max_bytes=1_000_000, thumb_dir=str(tmp_path / "thumbs"))
    source = store.put(image, sort="image", provenance=[])["handle"]
    secret = str(tmp_path / "private" / "input.npy")

    def degraded_apply(arr, *_args, **_kwargs):
        warnings.warn(
            "fullseye: 'threshold' degraded to a fallback (op; cannot read %s)" % secret,
            fullseye.FullseyeFallbackWarning,
            stacklevel=1,
        )
        return arr

    monkeypatch.setattr(fullseye, "apply", degraded_apply)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = dispatch({
            "jsonrpc": "2.0", "id": 9, "method": "tools/call",
            "params": {"name": "fullseye_apply", "arguments": {
                "handle": source, "op": "threshold", "a": 0.5, "b": 0.5,
                "allow_degraded": True, "vision": "none"}},
        }, Catalog.load(), store)

    payload = json.dumps(result, ensure_ascii=False)
    assert result["result"]["isError"] is False
    assert secret not in payload
    assert len(caught) == 1
    assert secret not in str(caught[0].message)
    assert "<root>/private/input.npy" in str(caught[0].message).replace("\\", "/")
