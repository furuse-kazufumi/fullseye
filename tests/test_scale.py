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

    dest = tmp_path / "out.npy"
    before = _previous_tiles(mean, img, 0.5, 0.5, 39, 16)
    for call, kwargs in [(scale.process_tiled, {}), (scale.process_tiled_mt, {}),
                         (scale.process_tiled_memmap, {"dst": str(dest)})]:
        source = {"src" if call is scale.process_tiled_memmap else "img": img}
        with pytest.warns(UserWarning, match="mean_box can differ.*running sums.*run_tiled") as seen:
            got = call(mean, **source, **kwargs, tile=39, halo=16)
        assert len(seen) == 1
        np.testing.assert_array_equal(got, before)


def test_measured_reach_boundary_and_periodic_border():
    img = np.arange(3315, dtype=np.float64).reshape(51, 65) / 3315
    fn = ops.RT["gaussian"]
    halo = tile_info("gaussian")["reach"]
    with pytest.warns(UserWarning, match=f"can need a halo of {halo} pixels"):
        less = scale.process_tiled(fn, img, a=0.1, tile=17, halo=halo // 2)
    np.testing.assert_array_equal(less, fn(img, 0.1, 0.5))
    with pytest.warns(UserWarning, match="periodic border.*run_tiled"):
        around = scale.process_tiled(fn, img, a=1, b=1, tile=17, halo=halo)
    np.testing.assert_array_equal(around, _previous_tiles(fn, img, 1, 1, 17, halo))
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
    np.testing.assert_array_equal(scale.process_tiled(fn, img, tile=7, halo=0), _previous_tiles(fn, img, 0.5, 0.5, 7, 0))


def _previous_tiles(fn, img, a, b, tile, halo):
    """1.3.x の分割の計算 / The tiling loop of 1.3.x."""
    src = np.asarray(img, np.float64)
    out = np.empty(src.shape)
    for y in range(0, src.shape[0], tile):
        for x in range(0, src.shape[1], tile):
            top, left = max(0, y - halo), max(0, x - halo)
            part = np.asarray(fn(src[top:y + tile + halo, left:x + tile + halo], a, b), np.float64)
            core = out[y:y + tile, x:x + tile]
            core[...] = part[y - top:y - top + core.shape[0], x - left:x - left + core.shape[1]]
    return out


@pytest.mark.parametrize("halo", [0, 2, 16])
def test_own_and_unmeasured_functions_keep_the_answer_of_1_3_with_a_warning(halo, tmp_path):
    def own(v, a, _b):                                       # 端の幅で答えが変わる / depends on its window
        return v - a * v.mean()

    grey = np.random.default_rng(4).random((70, 65))
    colour, holes, masked = np.dstack([grey] * 3), grey.copy(), np.ma.array(grey, mask=grey > 0.5)
    holes[33, 20] = np.nan
    for fn, images in ((own, (grey, colour, holes, masked, grey[:0])), (ops.RT["cv_gaussian"], (grey,))):
        for img in images:
            want = _previous_tiles(fn, img, 0.4, 0.5, 32, halo)
            for call in (scale.process_tiled, scale.process_tiled_mt):
                with pytest.warns(UserWarning, match="has not been measured.*trusted_callable=True"):
                    np.testing.assert_array_equal(call(fn, img, 0.4, 0.5, tile=32, halo=halo), want)
    with pytest.warns(UserWarning, match="has not been measured"):
        out = scale.process_tiled_memmap(own, grey, np.empty_like(grey), 0.4, 0.5, tile=32, halo=halo)
    np.testing.assert_array_equal(out, _previous_tiles(own, grey, 0.4, 0.5, 32, halo))
    same = grey.copy()                                       # 同じ配列へ書き戻す使い方も続く / in place, as before
    with pytest.warns(UserWarning, match="has not been measured"):
        scale.process_tiled_memmap(lambda v, _a, _b: 2 * v, same, same, tile=32, halo=0)
    np.testing.assert_array_equal(same, 2 * grey)


@pytest.mark.parametrize("name", ["gaussian", "median", "max_filter", "threshold", "gdilate"])
def test_colour_and_nan_images_keep_the_answer_of_1_3(name):
    grey = np.random.default_rng(5).random((70, 65))
    holes = grey.copy()
    holes[33, 20] = np.nan
    fn = ops.RT[name]
    np.testing.assert_array_equal(scale.process_tiled(fn, holes, tile=32), _previous_tiles(fn, holes, 0.5, 0.5, 32, 16))
    for img in (np.dstack([grey] * 3), np.ma.array(grey, mask=grey > 0.5)):
        with pytest.warns(UserWarning, match="plain 2-D images only"):
            got = scale.process_tiled(fn, img, tile=32)
        np.testing.assert_array_equal(got, _previous_tiles(fn, img, 0.5, 0.5, 32, 16))


@pytest.mark.parametrize("name", ["mean_box", "local_std", "kuwahara", "sigma_image", "local_thickness"])
def test_operators_that_need_the_whole_image_keep_the_1_3_answer_with_one_warning(name):
    img = np.random.default_rng(4).random((50, 60))
    fn = ops.RT[name]
    assert not scale.scale_class(name)["tile_safe"]
    with pytest.warns(UserWarning, match="run_tiled") as seen:
        got = scale.process_tiled(fn, img, tile=32, halo=16)
    assert len([w for w in seen if "can differ" in str(w.message)]) == 1
    np.testing.assert_array_equal(got, _previous_tiles(fn, img, 0.5, 0.5, 32, 16))


def test_trusted_functions_are_silent_and_a_replaced_operator_counts_as_unmeasured(monkeypatch, recwarn):
    img = np.eye(5)

    def custom(v, _a, _b):
        return v

    np.testing.assert_array_equal(scale.process_tiled(custom, img, trusted_callable=True), img)
    monkeypatch.setitem(ops.RT, "gaussian", custom)
    assert scale.scale_class("gaussian")["tile_safe"] is False
    np.testing.assert_array_equal(scale.process_tiled(custom, img, trusted_callable=True), img)
    assert not [w for w in recwarn if "has not been measured" in str(w.message)]
    with pytest.raises(TypeError, match="callable"):
        scale.process_tiled("gaussian", img)
