"""Regression tests for batch APIs returning fewer results than inputs."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import numpy as np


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

    with monkeypatch.context() as patch:
        patch.setattr(volume.V, "run_batch_vol", lambda *args, **kwargs: [])
        with pytest.raises(AssertionError):
            volume.test_run_pipeline_vol_equals_perop()


pytest.importorskip("torch", reason="batch-output regressions exercise torch acceleration paths")


def test_batch_count_checks_reject_empty_outputs(monkeypatch):
    _run_count_regression(monkeypatch, truncate=False)


def test_batch_count_checks_reject_truncated_outputs(monkeypatch):
    _run_count_regression(monkeypatch, truncate=True)


@pytest.mark.skipif(not _load_test("test_accel_pipeline.py").HAS_TORCH,
                    reason="torch acceleration paths are unavailable")
def test_batch_apis_return_three_items_with_the_documented_element_shape():
    """Exercise every batch API with n=3 and assert count plus element shape."""
    pipeline = _load_test("test_accel_pipeline.py")
    bridge = _load_test("test_accel_bridge.py")
    volume = _load_test("test_accel_vol.py")
    match = _load_test("test_accel_match.py")
    toolkit = _load_test("test_accel_3d_toolkit.py")
    ops = __import__("ops")

    rng = np.random.default_rng(1205)
    imgs = [rng.random((24, 24)) for _ in range(3)]
    vols = [rng.random((20, 20, 20)) for _ in range(3)]
    template = toolkit._template(rad=3)
    scenes = [toolkit._scene(template, size=20, seed=i)[0] for i in range(3)]
    image_cases = [
        ("run_batch", lambda: pipeline.accel.run_batch("gauss_filter", imgs, 0.4, 0.4, "cpu"), (24, 24)),
        ("run_pipeline", lambda: pipeline.accel.run_pipeline([], imgs, device="cpu"), (24, 24)),
        ("bridge.run", lambda: bridge.B.run([ops.stage("kuwahara", 0.5, 0.4)], imgs, device="cpu"), (24, 24)),
        ("run_batch_vol", lambda: volume.V.run_batch_vol("vol_threshold_g", vols, 0.5, 0.4, "cpu"), (20, 20, 20)),
        ("run_pipeline_vol", lambda: volume.V.run_pipeline_vol(
            [("vol_threshold_g", 0.5, 0.4)], vols, device="cpu"), (20, 20, 20)),
        ("ncc_map_batch", lambda: match.M.ncc_map_batch(imgs, match._template(5), "cpu"), (24, 24)),
    ]
    for name, call, shape in image_cases:
        got = call()
        assert len(got) == 3, name
        assert all(np.asarray(item).shape == shape for item in got), name

    locate = match.M.ncc_locate_batch(imgs, match._template(5), "cpu")
    assert len(locate) == 3
    assert all(np.asarray(item).shape == (3,) for item in locate)

    locate_3d = toolkit.M.ncc_locate_3d(scenes, template, "cpu", subvoxel=False)
    assert len(locate_3d) == 3
    assert all(np.asarray(item).shape == (4,) for item in locate_3d)

    pyramid = toolkit.M.ncc_locate_3d_pyramid(scenes, template, "cpu", levels=2, win=3)
    assert len(pyramid) == 3
    assert all(np.asarray(item).shape == (4,) for item in pyramid)
