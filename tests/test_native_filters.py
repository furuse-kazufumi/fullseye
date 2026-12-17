"""Exact-contract tests for optional Rust routes / optional Rust 経路の厳密契約テスト。"""

import numpy as np
import pytest

import fullseye
import native_gate
import native_filters


FILTERS = (
    "median", "gdilate", "gerode", "gopen", "gclose", "bothat",
    "tophat", "mean_box", "gauss_filter", "bilateral", "unsharp",
)


@pytest.fixture
def image():
    rng = np.random.default_rng(1208)
    return rng.random((19, 23), dtype=np.float64)


def test_native_filter_routes_match_the_numpy_contract(image, monkeypatch):
    """The worked example compares every default route with the same-run oracle."""
    pytest.importorskip("fullseye_native")
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "python")
    reference = {
        name: np.asarray(fullseye.apply(image, name, 0.6, 0.8)) for name in FILTERS
    }

    native_filters.clear_native_routes()
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "native")
    for name in FILTERS:
        got = np.asarray(fullseye.apply(image, name, 0.6, 0.8))
        np.testing.assert_allclose(got, reference[name], rtol=0.0, atol=2e-12, err_msg=name)
        assert got.dtype == np.float64
    assert [row["op"] for row in native_filters.native_routes()] == list(FILTERS)
    assert all(row["route"] == "native" for row in native_filters.native_routes())


def test_native_filter_border_and_shape_contracts(image, monkeypatch):
    """Signed edge cases cover the b=1 border and non-square morphology paths."""
    pytest.importorskip("fullseye_native")
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "python")
    for name, a, b in (
        ("median", 0.9, 1.0),
        ("mean_box", 0.9, 0.9),
        ("gauss_filter", 0.7, 0.9),
        ("gdilate", 0.4, 0.9),
        ("gerode", 0.4, 0.7),
        ("gopen", 0.4, 0.9),
        ("gclose", 0.4, 0.7),
    ):
        reference = np.asarray(fullseye.apply(image, name, a, b))
        monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "native")
        got = np.asarray(fullseye.apply(image, name, a, b))
        np.testing.assert_allclose(got, reference, rtol=0.0, atol=2e-12, err_msg=name)
        monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "python")


def test_native_filter_is_deterministic_across_callers(image, monkeypatch):
    """The same input gives the same output when calls are made concurrently."""
    pytest.importorskip("fullseye_native")
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "native")
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: fullseye.apply(image, "bilateral", 0.7, 0.3), range(8)))
    for result in results[1:]:
        np.testing.assert_array_equal(result, results[0])


def test_python_fallback_is_explicitly_recorded(image, monkeypatch):
    native_filters.clear_native_routes()
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "python")
    fullseye.apply(image, "median", 0.5, 0.5)
    row = native_filters.native_routes()[-1]
    assert row["op"] == "median"
    assert row["route"] == "python"
    assert "explicit Python" in row["reason"]


def test_auto_does_not_select_routes_that_failed_the_speed_gate(image, monkeypatch):
    """Auto mode follows the ledger for a measured-slower kernel."""
    native_filters.clear_native_routes()
    monkeypatch.setattr(native_gate, "_native_candidate", lambda: True)
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "auto")
    fullseye.apply(image, "mean_box", 0.5, 0.5)
    row = native_filters.native_routes()[-1]
    assert row["op"] == "mean_box"
    assert row["route"] == "python"
    assert "representative 256x256/1024x1024 exact-speed gate failed" in row["reason"]


def test_auto_keeps_gdilate_python_when_the_ledger_rejects_it(image, monkeypatch):
    """The shape-sensitive gdilate result follows its measured bucket row."""
    native_filters.clear_native_routes()
    monkeypatch.setattr(native_gate, "_native_candidate", lambda: True)
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "auto")
    fullseye.apply(image, "gdilate", 0.5, 0.5)
    row = native_filters.native_routes()[-1]
    assert row["op"] == "gdilate"
    assert row["route"] == "python"
    assert "representative 256x256/1024x1024 exact-speed gate failed" in row["reason"]


def test_auto_route_matches_the_measured_bucket(image, monkeypatch):
    """The selected route and the ledger decision are the same."""
    pytest.importorskip("fullseye_native")
    native_filters.clear_native_routes()
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "auto")
    fullseye.apply(image, "median", 0.5, 0.5)
    row = native_filters.native_routes()[-1]
    assert row["op"] == "median"
    allowed, _ = native_gate.native_allowed("median", image.shape)
    assert row["route"] == ("native" if allowed else "python")


def test_auto_is_fail_closed_when_the_ledger_is_missing(image, monkeypatch, tmp_path):
    """A missing ledger records Python instead of selecting an unknown native path."""
    native_filters.clear_native_routes()
    monkeypatch.setattr(native_gate, "_native_candidate", lambda: True)
    monkeypatch.setattr(native_gate, "LEDGER_PATH", tmp_path / "missing.json")
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "auto")
    fullseye.apply(image, "median", 0.5, 0.5)
    row = native_filters.native_routes()[-1]
    assert row["route"] == "python"
    assert "ledger unavailable" in row["reason"]


def test_native_numeric_boundaries_fail_closed(image):
    """Narrowing and sigma-derived allocation limits never produce NaN or panic."""
    native = pytest.importorskip("fullseye_native")
    with pytest.raises(ValueError, match="f32 minimum"):
        native.gaussian_f32(image.astype(np.float32), 1e-100)
    with pytest.raises(ValueError, match="safety limit"):
        native.filters_f64(image, "gauss_filter", 3, "reflect", "square", 1e308, 1.0, 1.0)
    with pytest.raises(ValueError, match="f32 minimum"):
        native.bilateral_f32(image.astype(np.float32), 3, 1e-100, 1.0)
