# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Integer input notices and the minimum-eigenvalue response / 整数画像の通知と最小固有値。"""

import sys
import warnings

import numpy as np
import pytest

import fullseye as fs


@pytest.mark.parametrize("dtype, full_scale", [(np.int32, 100), (np.int64, 100), (np.uint32, 100),
                                             (np.int16, 4095), (np.uint16, 4095)])
def test_integer_notice_by_op_and_type_without_rescaling(dtype, full_scale):
    fs.clear_fallbacks(reset_warnings=True)
    image = np.rint(np.linspace(0, full_scale, 101)).astype(dtype)[None, :].repeat(12, axis=0)
    divisor = int(np.iinfo(dtype).max)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always", fs.FullseyeFallbackWarning)
        fs.apply(image.astype(np.uint8), "gauss_filter")
        actual = fs.apply(image, "gauss_filter")
        fs.op.gauss_filter(image)
    assert len(seen) == 2
    message = str(seen[1].message)
    assert str(image.dtype) in message and f"largest value is {full_scale}" in message
    assert str(divisor) in message and "4095" in message
    expected = fs.apply(image.astype(np.float64) / divisor, "gauss_filter")
    np.testing.assert_array_equal(actual, expected)
    assert not fs.apply(actual, "threshold", a=.5).any()


def test_signed_notice_after_a_positive_input():
    fs.clear_fallbacks(reset_warnings=True)
    image = np.tile(np.arange(101, dtype=np.int32), (12, 1))
    with pytest.warns(fs.FullseyeFallbackWarning, match="largest value is 100"):
        fs.apply(image, "gauss_filter")
    with pytest.warns(fs.FullseyeFallbackWarning, match=r"negative pixels.*-50"):
        actual = fs.op.gauss_filter(image - 50)
    expected = fs.op.gauss_filter((image - 50).astype(np.float64) / np.iinfo(image.dtype).max)
    np.testing.assert_array_equal(actual, expected)
    assert actual.min() < 0 < actual.max()


def test_min_eigen_removes_only_negative_rounding_on_a_ramp():
    cv2 = pytest.importorskip("cv2")
    import ops

    y, x = np.mgrid[:48, :48]
    image = (x + y) / (x.max() + y.max())
    old = ops._norm(cv2.cornerMinEigenVal(image.astype(np.float32), 3)).astype(np.float64)
    actual = fs.apply(image, "cv_min_eigen", a=0)
    assert np.any(old > 0)
    assert np.all(actual >= 0)
    np.testing.assert_array_equal(actual[old > 0], old[old > 0])


def test_same_contract_in_graph_and_nary():
    from graphengine import FullseyeGraph

    fs.clear_fallbacks(reset_warnings=True)
    image = np.tile(np.arange(101, dtype=np.uint32), (12, 1))
    ref = image.astype(np.float64) / np.iinfo(image.dtype).max
    graph = FullseyeGraph().add("blur", "gauss_filter").add("sum", "add_image", ["$in", "blur"])
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always", fs.FullseyeFallbackWarning)
        result = graph.run(image, terminal="sum")
    assert len(seen) == 2
    assert {op for op in ("gauss_filter", "add_image") if any(op in str(w.message) for w in seen)} == {
        "gauss_filter", "add_image"
    }
    assert all("largest value is 100" in str(w.message) for w in seen)
    np.testing.assert_array_equal(result, graph.run(ref, terminal="sum"))


def test_cli_reads_underused_sensor_without_changing_scale(tmp_path, monkeypatch, capsys):
    import imgevolve
    from PIL import Image

    fs.clear_fallbacks(reset_warnings=True)
    source, output = tmp_path / "sensor.png", tmp_path / "blur.npy"
    image = np.tile(np.arange(0, 4096, 65, dtype=np.uint16), (12, 1))
    Image.fromarray(image).save(source)
    monkeypatch.setattr(sys, "argv", ["fullseye", "apply", "gauss_filter", str(source), str(output)])
    with pytest.warns(fs.FullseyeFallbackWarning, match=r"uint16.*65535.*4095"):
        assert imgevolve.main() == 0
    assert "applied" in capsys.readouterr().out
    np.testing.assert_array_equal(np.load(output), fs.apply(image.astype(np.float64) / 65535, "gauss_filter"))


def test_mcp_returns_the_integer_notice_in_the_response(tmp_path):
    from fullseye.mcp import Catalog, call_tool
    from fullseye.mcp.handles import HandleStore

    fs.clear_fallbacks(reset_warnings=True)
    image = np.tile(np.arange(101, dtype=np.int32), (12, 1))
    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path))
    handle = store.put(image, data_kind="image", provenance=[])["handle"]
    result = call_tool("fullseye_apply", {"op": "gauss_filter", "handle": handle, "allow_degraded": True,
                                         "vision": "none"}, Catalog.load(), store)
    assert not result["isError"]
    assert "最大値は 100" in result["content"][0]["text"]
    record = result["structuredContent"]
    assert "largest value is 100" in record["degraded"][0]["notice"]["en"]
    result_handle = record["handle"]
    np.testing.assert_array_equal(store.get(result_handle)[1],
                                  fs.apply(image.astype(np.float64) / np.iinfo(image.dtype).max, "gauss_filter"))
