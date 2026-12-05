"""Regression tests for batch APIs returning fewer results than inputs."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).parent.parent


def _load_test(name: str):
    path = ROOT / "tests" / name
    spec = importlib.util.spec_from_file_location("batch_count_" + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _run_count_regression(monkeypatch, truncate: bool) -> None:
    """Every listed batch comparison must reject empty or truncated output."""
    pipeline = _load_test("test_accel_pipeline.py")
    bridge = _load_test("test_accel_bridge.py")
    volume = _load_test("test_accel_vol.py")
    region = _load_test("test_accel_region.py")
    smoothing = _load_test("test_accel_smoothing.py")
    match = _load_test("test_accel_match.py")
    toolkit = _load_test("test_accel_3d_toolkit.py")

    def broken(original):
        if not truncate:
            return lambda *args, **kwargs: []

        return lambda *args, **kwargs: original(*args, **kwargs)[:-1]

    cases = [
        (pipeline.accel, "run_pipeline", pipeline.test_resident_pipeline_equals_perop_chain),
        (pipeline.accel, "run_batch", pipeline.test_resident_pipeline_equals_perop_chain),
        (pipeline.accel, "run_pipeline", pipeline.test_empty_pipeline_is_identity),
        (pipeline.accel, "run_pipeline", pipeline.test_single_op_pipeline_matches_run_batch),
        (pipeline.accel, "run_batch", pipeline.test_single_op_pipeline_matches_run_batch),
        (bridge.B, "run", bridge.test_all_accel_equals_run_pipeline),
        (bridge.accel, "run_pipeline", bridge.test_all_accel_equals_run_pipeline),
        (bridge.B, "run", bridge.test_all_cpu_equals_core),
        (region.accel, "run_batch", lambda: region.test_region_op_bit_exact("reg_dilate", 0.2)),
        (smoothing.accel, "run_batch", lambda: smoothing.test_simulate_defocus_faithful(0.3)),
        (smoothing.accel, "run_batch", lambda: smoothing.test_sk_tv_faithful(0.38)),
        (volume.V, "run_batch_vol", lambda: volume.test_parity_interior("vol_threshold_g")),
        (volume.V, "run_batch_vol", volume.test_threshold_bit_exact),
        (volume.V, "run_pipeline_vol", volume.test_run_pipeline_vol_equals_perop),
        (match.M, "ncc_map_batch", match.test_ncc_map_matches_core),
        (match.M, "ncc_locate_batch", match.test_ncc_locate_argmax_exact),
        (match.M, "ncc_locate_batch", match.test_no_template_returns_zeros),
        (toolkit.M, "ncc_locate_3d", toolkit.test_ncc_3d_localizes_exactly),
        (toolkit.M, "ncc_locate_3d_pyramid", toolkit.test_ncc_3d_pyramid_matches_full),
        (toolkit.V, "run_batch_vol", lambda: toolkit.test_vol_region_morphology_bit_exact(0.2)),
    ]

    for owner, attr, test in cases:
        with monkeypatch.context() as patch:
            patch.setattr(owner, attr, broken(getattr(owner, attr)))
            with pytest.raises(AssertionError):
                test()


pytest.importorskip("torch", reason="batch-output regressions exercise torch acceleration paths")


def test_batch_count_checks_reject_empty_outputs(monkeypatch):
    _run_count_regression(monkeypatch, truncate=False)


def test_batch_count_checks_reject_truncated_outputs(monkeypatch):
    _run_count_regression(monkeypatch, truncate=True)
