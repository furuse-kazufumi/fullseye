"""MCP UX-M3 regressions / MCP UX-M3 回帰検査."""

from __future__ import annotations

import numpy as np

import fsi18n
from fullseye.mcp import server
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.handles import HandleStore


def _image_store() -> tuple[Catalog, HandleStore, str]:
    cat = Catalog.load()
    store = HandleStore(roots=[])
    handle = store.put(np.zeros((16, 16), dtype=np.float64), sort="image", provenance=[])["handle"]
    return cat, store, handle


def test_apply_and_pipeline_share_the_template_gate() -> None:
    """Template-dependent matching must fail closed on both MCP execution doors."""
    cat, store, handle = _image_store()
    apply = server.call_tool("fullseye_apply", {"handle": handle, "op": "ncc_locate"}, cat, store)
    pipeline = server.call_tool("fullseye_pipeline", {"handle": handle, "stages": [{"op": "ncc_locate"}]}, cat, store)
    assert apply["isError"] and pipeline["isError"]
    assert apply["structuredContent"]["reason"] == pipeline["structuredContent"]["reason"] == "missing_template_handle"
    assert [fix["tool"] for fix in apply["structuredContent"]["fixes"]] == ["fullseye_load_template", "fullseye_pipeline"]
    assert "missing_template_handle" in apply["content"][0]["text"]


def test_unused_knob_caution_is_localized_and_default_is_silent(monkeypatch) -> None:
    """Non-default unused knobs are reported in apply and validation, but defaults stay silent."""
    cat, store, handle = _image_store()
    fsi18n.set_language(None)
    monkeypatch.setenv("FULLSEYE_LANG", "en")
    applied = server.call_tool("fullseye_apply", {"handle": handle, "op": "otsu", "a": 0.9}, cat, store)
    assert applied["isError"] is False
    assert applied["structuredContent"]["cautions"] == ["a is unused by otsu (the result does not change)."]
    assert "Caution: a is unused by otsu (the result does not change)." in applied["content"][0]["text"]

    validated = server.call_tool("fullseye_validate_pipeline", {
        "start_sort": "image", "stages": [{"op": "otsu", "a": 0.9}],
    }, cat, store)
    assert validated["isError"] is False
    assert validated["structuredContent"]["cautions"] == applied["structuredContent"]["cautions"]
    assert "Caution: a is unused by otsu (the result does not change)." in validated["content"][0]["text"]

    monkeypatch.setenv("FULLSEYE_LANG", "ja")
    fsi18n.set_language(None)
    japanese = server.call_tool("fullseye_apply", {"handle": handle, "op": "otsu", "a": 0.9}, cat, store)
    assert japanese["structuredContent"]["cautions"] == ["a は otsu では使われない(結果は変わらない)。"]
    quiet = server.call_tool("fullseye_apply", {"handle": handle, "op": "otsu", "a": 0.5}, cat, store)
    assert "cautions" not in quiet["structuredContent"]
