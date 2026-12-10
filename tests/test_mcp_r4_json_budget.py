"""R4 MCP JSON-budget regressions / R4 MCP JSON 予算の回帰試験."""
from __future__ import annotations

import json

import numpy as np
import pytest

import fullseye
from fullseye.mcp import Catalog, call_tool
from fullseye.mcp.handles import HandleStore
from fullseye.mcp.server import _estimate_inspect_json_bytes, _estimated_json_bytes


@pytest.fixture(scope="module")
def cat():
    return Catalog.load()


def _put(store, value, sort):
    return store.put(value, sort=sort, provenance=[])["handle"]


@pytest.mark.parametrize("sort", ["region", "mask"])
@pytest.mark.parametrize("size", [400, 1000])
def test_export_accepts_rle_regions_that_fit_the_response_budget(cat, sort, size):
    store = HandleStore(roots=[], max_bytes=20_000_000, thumb_dir=None)
    value = np.zeros((size, size), dtype=bool)
    handle = _put(store, value, sort)

    result = call_tool("fullseye_export_json", {"handle": handle}, cat, store)

    assert result["isError"] is False, result
    back, back_sort = fullseye.from_jsonable(result["structuredContent"])
    assert back_sort == sort
    assert np.array_equal(back, value.astype(np.float64))


def test_export_accepts_checkerboard_rle_under_the_default_budget(cat):
    store = HandleStore(roots=[], max_bytes=2_000_000, thumb_dir=None)
    value = np.indices((400, 400)).sum(axis=0) % 2 == 0
    handle = _put(store, value, "region")

    result = call_tool("fullseye_export_json", {"handle": handle}, cat, store)

    assert result["isError"] is False, result
    back, _ = fullseye.from_jsonable(result["structuredContent"])
    assert np.array_equal(back, value.astype(np.float64))


def test_checkerboard_is_rejected_from_run_count_before_materialization(monkeypatch, cat):
    store = HandleStore(roots=[], max_bytes=2_000_000, thumb_dir=None)
    value = np.indices((400, 400)).sum(axis=0) % 2 == 0
    handle = _put(store, value, "region")
    calls = []
    real_to_jsonable = fullseye.to_jsonable

    def spy(array, sort, **kwargs):
        calls.append((array.shape, sort))
        return real_to_jsonable(array, sort, **kwargs)

    monkeypatch.setattr(fullseye, "to_jsonable", spy)
    result = call_tool("fullseye_export_json", {"handle": handle}, cat, store,
                       max_structured_bytes=100_000)

    assert result["isError"] is True
    assert "estimated JSON size" in result["content"][0]["text"]
    assert calls == []


@pytest.mark.parametrize(
    ("sort", "value", "readable", "expected_max"),
    [
        ("image", np.zeros((600, 600), dtype=bool), False, 512_000),
        ("image", np.zeros((250, 250), dtype=np.int64), True, 512_000),
        ("image", np.zeros((250, 250), dtype=np.float64), True, 512_000),
        ("counts", np.zeros(60_000, dtype=np.int64), True, 512_000),
    ],
)
def test_export_accepts_compact_or_readable_values_that_fit(cat, sort, value, readable,
                                                              expected_max):
    store = HandleStore(roots=[], max_bytes=20_000_000, thumb_dir=None)
    handle = _put(store, value, sort)

    result = call_tool("fullseye_export_json", {"handle": handle, "readable": readable},
                       cat, store)

    assert result["isError"] is False, result
    encoded = json.dumps(result["structuredContent"], ensure_ascii=False).encode("utf-8")
    assert len(encoded) <= expected_max
    back, back_sort = fullseye.from_jsonable(result["structuredContent"])
    assert back_sort == sort
    assert np.array_equal(back, value)


def test_typed_addon_keeps_a_readable_zero_counts_array(cat):
    store = HandleStore(roots=[], max_bytes=2_000_000, thumb_dir=None)
    handle = _put(store, np.zeros(60_000, dtype=np.int64), "counts")

    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"}, cat, store)

    assert result.get("isError") is not True
    assert "json" in result["structuredContent"]
    back, sort = fullseye.from_jsonable(result["structuredContent"]["json"])
    assert sort == "counts"
    assert np.array_equal(back, np.zeros(60_000, dtype=np.int64))


@pytest.mark.parametrize("sort", ["region", "mask"])
def test_typed_addon_still_omits_rle_regions(cat, sort):
    store = HandleStore(roots=[], max_bytes=1_000_000, thumb_dir=None)
    handle = _put(store, np.zeros((4, 4), dtype=bool), sort)

    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"}, cat, store)

    assert result.get("isError") is not True
    assert "json" not in result["structuredContent"]


@pytest.mark.parametrize("value", [
    {"counts": np.zeros(60_000, dtype=np.int64)},
    [index % 10 for index in range(20_000)],
])
def test_inspect_keeps_values_whose_json_fits_the_budget(value, cat):
    store = HandleStore(roots=[], max_bytes=2_000_000, thumb_dir=None)
    handle = _put(store, value, "primitive")

    result = call_tool("fullseye_inspect", {"handle": handle, "vision": "none"}, cat, store)

    assert result.get("isError") is not True
    assert "structuredContent" in result
    assert result["structuredContent"]["value"] is not None


def test_upper_bound_matrix_covers_all_requested_encodings():
    cases = []
    specs = {
        "region": (2, 3), "mask": (2, 3), "image": (2, 3),
        "points": (2, 3), "counts": (6,), "matrix": (2, 3),
    }
    for sort, shape in specs.items():
        for dtype in (np.bool_, np.uint8, np.int64, np.float64):
            if dtype == np.bool_:
                values = np.resize(np.array([False, True], dtype=dtype), shape)
            else:
                values = np.arange(np.prod(shape), dtype=dtype).reshape(shape)
            if dtype == np.float64:
                values = values.astype(dtype)
                values.flat[-1] = np.nan
            for readable in (False, True):
                cases.append((sort, values, readable))

    assert len(cases) >= 48
    for sort, value, readable in cases:
        estimate = _estimated_json_bytes(value, sort, readable=readable)
        actual = len(json.dumps(fullseye.to_jsonable(value, sort, readable=readable),
                                ensure_ascii=False).encode("utf-8"))
        assert estimate >= actual, (sort, value.dtype, readable, estimate, actual)


def test_rle_upper_bound_rejects_before_materializing_multiple_digit_runs(monkeypatch, cat):
    value = np.zeros((1, 1_000_000), dtype=np.uint8)
    for start in range(200, value.size, 400):
        value.flat[start:start + 200] = 1
    actual = len(json.dumps(fullseye.to_jsonable(value, "region"),
                            ensure_ascii=False).encode("utf-8"))
    estimate = _estimated_json_bytes(value, "region")
    assert estimate >= actual > 16_000

    store = HandleStore(roots=[], max_bytes=2_000_000, thumb_dir=None)
    handle = _put(store, value, "region")
    calls = []

    def forbidden(*_args, **_kwargs):
        calls.append(True)
        raise AssertionError("to_jsonable must not run above the response budget")

    monkeypatch.setattr(fullseye, "to_jsonable", forbidden)
    result = call_tool("fullseye_export_json", {"handle": handle}, cat, store,
                       max_structured_bytes=16_000)
    assert result["isError"] is True
    assert calls == []


@pytest.mark.parametrize("value", [
    np.zeros(60_000, dtype=np.int64),
    [index % 10 for index in range(20_000)],
])
def test_inspect_lower_bound_is_below_materialized_json(value):
    estimate = _estimate_inspect_json_bytes(value, 1_000_000)
    actual = len(json.dumps(value.tolist() if isinstance(value, np.ndarray) else value,
                            ensure_ascii=False).encode("utf-8"))
    assert estimate <= actual
