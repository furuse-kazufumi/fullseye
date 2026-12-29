"""Measured halo tiling regressions / 実測済みハロー分割の回帰試験。"""
from __future__ import annotations

import numpy as np
import pytest

import ops
import scale
from tiled import TilingError, run_tiled, tile_info


@pytest.mark.parametrize("name", ["gaussian", "gerode", "gdilate", "median", "threshold"])
def test_tiled_matches_whole_for_local_ops(name):
    img = np.random.default_rng(139).random((77, 101))
    fn = ops.RT[name]
    halo = tile_info(name)["reach"]
    out = scale.process_tiled(fn, img, a=1.0, tile=19, halo=halo)
    np.testing.assert_array_equal(out, fn(img, 1.0, 0.5))


def test_scale_class_uses_the_measured_table():
    for op in ops.REGISTRY:
        info = tile_info(op.name)
        allowed = info["tile_class"] == "exact" and not info["strips"] and not info["statistics"]
        allowed = allowed and info["align"] == 1
        assert scale.scale_class(op)["tile_safe"] is allowed, op.name
    assert scale.scale_class("threshold")["class"] == "tile_safe"
    assert scale.scale_class("mean_box")["tile_safe"] is False
    assert scale.scale_class("mean_box")["reason"].startswith("running sums")
    assert scale.scale_class("sobel_mag")["class"] == "global_reduce"
    assert scale.scale_class("lowpass")["class"] == "memory_bound"
    assert scale.scale_class("polar_trans_image")["class"] == "cv2_limited"
    assert scale.scale_class("otsu")["tile_safe"] is False


def test_mean_box_needs_carried_sums_to_preserve_threshold_decisions(tmp_path):
    img = np.random.default_rng(139).random((96, 101))
    mean = ops.RT["mean_box"]
    threshold = ops.RT["threshold"]
    a = 0.47711632303907836
    whole = mean(img, 0.5, 0.5)
    assert scale.tiling_error(mean, img, tile=39, halo=16) > 0
    expected = threshold(whole, a, 0.5)
    stages = [("mean_box", 0.5, 0.5), ("threshold", a, 0.5)]
    np.testing.assert_array_equal(run_tiled(img, stages, tile=39), expected)
    assert np.count_nonzero(expected) > 0
    assert np.count_nonzero(expected == 0) > 0

    dest = tmp_path / "refused.npy"
    for call, kwargs in [(scale.process_tiled, {}), (scale.process_tiled_mt, {}),
                         (scale.process_tiled_memmap, {"dst": str(dest)})]:
        source = {"src" if call is scale.process_tiled_memmap else "img": img}
        with pytest.raises(TilingError, match="mean_box.*running sums"):
            call(mean, **source, **kwargs, tile=39, halo=16, trusted_callable=True)
    assert not dest.exists()


def test_measured_reach_boundary_and_periodic_border():
    img = np.arange(3315, dtype=np.float64).reshape(51, 65) / 3315
    fn = ops.RT["gaussian"]
    halo = tile_info("gaussian")["reach"]
    with pytest.raises(TilingError, match="halo .* too small"):
        scale.process_tiled(fn, img, a=1, tile=17, halo=halo - 1)
    with pytest.raises(TilingError, match="periodic border"):
        scale.process_tiled(fn, img, a=1, b=1, tile=17, halo=halo)
    got = scale.process_tiled_mt(fn, img, a=1, b=0.8, tile=17, halo=halo, workers=2)
    np.testing.assert_array_equal(got, fn(img, 1, 0.8))


def test_registered_threshold_at_zero_halo_and_ties(tmp_path):
    img = np.tile([0.0, 0.499, 0.5, 0.501, 1.0], (23, 7))
    expected = np.tile([0.0, 0.0, 0.0, 1.0, 1.0], (23, 7))
    fn = ops.RT["threshold"]
    out = scale.process_tiled_memmap(fn, img, str(tmp_path / "binary.npy"), tile=7, halo=0)
    np.testing.assert_array_equal(out, expected)
    out._mmap.close()
    img[-1, -1] = np.nan
    with pytest.raises(TilingError, match="NaN or infinity"):
        scale.process_tiled(fn, img, tile=7, halo=0)


def test_unknown_callable_and_changed_implementation_are_refused(monkeypatch):
    img = np.eye(5)

    def custom(v, _a, _b):
        return v

    with pytest.raises(TilingError, match="callable is not measured"):
        scale.process_tiled(custom, img)
    np.testing.assert_array_equal(scale.process_tiled(custom, img, trusted_callable=True), img)
    monkeypatch.setitem(ops.RT, "gaussian", custom)
    assert scale.scale_class("gaussian")["tile_safe"] is False
    with pytest.raises(TilingError, match="registered implementation was replaced"):
        scale.process_tiled(custom, img, trusted_callable=True)
