"""Regression coverage for the 2026-12-06 matching round."""

from __future__ import annotations

import numpy as np
import pytest

import balltrack
import codematch
import features
import fiberoptics
import final_genuine2
import pxrd
import raytrace3d
import scale
import shapematch
import terrain


def _ones(a, _a, _b):
    return np.ones_like(a)


def _close_memmap(a):
    a.flush()
    a._mmap.close()


def test_tiling_rejects_bad_geometry_before_work_or_memmap_overwrite(tmp_path):
    image = np.zeros((8, 8), dtype=np.float64)
    bad_tiles = (0, -1, -1024, 2.5)
    for value in bad_tiles:
        for name, call in (
            ("process_tiled", lambda value=value: scale.process_tiled(_ones, image, tile=value)),
            ("process_tiled_mt", lambda value=value: scale.process_tiled_mt(_ones, image, tile=value)),
        ):
            with pytest.raises(ValueError, match=name):
                call()
        with pytest.raises(ValueError, match="_tile_specs"):
            scale._tile_specs(*image.shape, value, 0)

    with pytest.raises(ValueError, match="tiling_error"):
        scale.tiling_error(_ones, image, tile=-1, halo=0)
    with pytest.raises(ValueError, match="process_tiled_memmap"):
        scale.process_tiled_memmap(_ones, image, str(tmp_path / "unused.npy"), tile=2.5)
    with pytest.raises(ValueError, match="process_tiled"):
        scale.process_tiled(_ones, image, tile=4, halo=-1)

    src = scale.open_memmap(str(tmp_path / "src.npy"), shape=image.shape, mode="w+")
    src[:] = image
    _close_memmap(src)
    dst_path = tmp_path / "dst.npy"
    dst = scale.open_memmap(str(dst_path), shape=image.shape, mode="w+")
    dst[:] = 7.0
    _close_memmap(dst)
    before = dst_path.read_bytes()
    with pytest.raises(ValueError, match="process_tiled_memmap"):
        scale.process_tiled_memmap(_ones, str(tmp_path / "src.npy"), str(dst_path), tile=-1)
    assert dst_path.read_bytes() == before


def test_tiling_accepts_previous_valid_geometry_and_preserves_exact_output(tmp_path):
    image = np.arange(9 * 13, dtype=np.float64).reshape(9, 13)
    want = image.copy()
    for tile in (1, 16, np.int64(16), 16.0):
        assert np.array_equal(scale.process_tiled(lambda a, _a, _b: a, image,
                                                  tile=tile, halo=0, trusted_callable=True), want)
    assert np.array_equal(scale.process_tiled_mt(lambda a, _a, _b: a, image,
                                                tile=16.0, halo=0, trusted_callable=True, workers=1), want)
    dst_path = tmp_path / "dst.npy"
    out = scale.process_tiled_memmap(lambda a, _a, _b: a, image, str(dst_path),
                                     tile=np.int64(16), halo=0, trusted_callable=True, workers=1)
    assert np.array_equal(np.asarray(out), want)
    _close_memmap(out)


def test_shape_scores_are_zero_when_no_position_or_match_exists():
    model = shapematch.create_shape_model(np.arange(81.0).reshape(9, 9))
    small = np.zeros((8, 8), dtype=np.float64)
    for levels in ("auto", 0):
        for min_score in (0.0, -0.5):
            result = shapematch.find_shape_model(model, small, num_levels=levels,
                                                 min_score=min_score)
            assert (result["row"], result["col"], result["found"], result["score"]) == \
                (-1, -1, False, 0.0)

    flat = np.zeros((64, 64), dtype=np.float64)
    scaled = shapematch.find_scaled_shape_models(model, flat, scales=())
    aniso = shapematch.find_aniso_shape_models(model, flat, scale_r=(), scale_c=())
    local = shapematch.find_local_deformable_model(
        shapematch.create_local_deformable_model(np.arange(81.0).reshape(9, 9)), small)
    assert scaled["num"] == aniso["num"] == 0
    assert scaled["score"] == aniso["score"] == local["score"] == 0.0


def test_shape_match_keeps_flat_and_score_contracts_on_real_search_paths():
    flat = np.zeros((64, 64), dtype=np.float64)
    centered = np.zeros((30, 30), dtype=np.float64)
    centered[7:23, 7:23] = 1.0
    model = shapematch.create_shape_model(centered)
    single = shapematch.find_shape_model(model, flat, num_levels=0, min_score=0.5)
    assert (single["row"], single["col"], single["score"], single["found"]) == \
        (15, 15, 0.0, False)

    small_model = shapematch.create_shape_model(np.arange(81.0).reshape(9, 9))
    for result in (
        shapematch.find_shape_models(small_model, flat, num_levels=0,
                                     min_score=0.0, max_matches=10),
        shapematch.find_scaled_shape_models(small_model, flat, min_score=0.0,
                                            max_matches=10),
        shapematch.find_aniso_shape_models(small_model, flat, min_score=0.0,
                                           max_matches=10),
    ):
        assert result["num"] == 10
        assert all(0.0 <= match["score"] <= 1.0 for match in result["matches"])
        assert 0.0 <= result.get("score", result["matches"][0]["score"]) <= 1.0

    angles = shapematch.find_shape_model(small_model, flat, angles=(0,), min_score=0.5)
    assert angles["score"] == 0.0 and angles["found"] is False


def test_fpfh_no_ransac_candidate_reports_zero_fitness():
    import feat_fpfh

    rng = np.random.default_rng(0)
    src = rng.normal(size=(300, 3))
    rotation = np.array(((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))
    dst = src @ rotation.T + np.array((0.5, -0.2, 0.3))
    _, _, info = feat_fpfh.register_fpfh(
        src, dst, voxel_size=0, ransac_iters=0, edge_sim=0.99999999)
    assert info["n_corr"] >= 3
    assert info["fitness"] == 0.0


def _cross(size=24):
    image = np.zeros((size, size), dtype=np.float64)
    c = size // 2
    image[c - 3:c + 3, 3:size - 3] = 1.0
    image[3:size - 3, c - 3:c + 3] = 1.0
    return image


def test_shape_match_limits_reject_zero_negative_and_keep_int_conversion_matches():
    model_image = _cross()
    model = shapematch.create_shape_model(model_image)
    scene = np.zeros((120, 120), dtype=np.float64)
    for r, c in ((30, 30), (60, 90), (92, 42)):
        scene[r - 12:r + 12, c - 12:c + 12] += model_image

    for value in (0, -1, -5):
        for call in (
            lambda value=value: shapematch.find_shape_models(model, scene, num_levels=0, max_matches=value),
            lambda value=value: shapematch.find_scaled_shape_models(model, scene, scales=(), max_matches=value),
            lambda value=value: shapematch.find_aniso_shape_models(
                model, scene, scale_r=(), scale_c=(), max_matches=value),
        ):
            with pytest.raises(ValueError, match="max_matches"):
                call()

    for value, expected in ((2.5, 2), (3.7, 3)):
        results = (
            shapematch.find_shape_models(model, scene, num_levels=0,
                                         min_score=0.4, max_matches=value),
            shapematch.find_shape_models(model, scene,
                                         min_score=0.4, max_matches=value),
            shapematch.find_scaled_shape_models(model, scene,
                                                min_score=0.4, max_matches=value),
        )
        assert all(result["num"] == expected for result in results)

    flat = shapematch.find_shape_models(model, scene, num_levels=0,
                                        min_score=0.4, max_matches=np.int64(3))
    auto = shapematch.find_shape_models(model, scene, min_score=0.4, max_matches=3)
    assert flat["num"] == auto["num"] == 3
    assert sorted((m["row"], m["col"], m["score"]) for m in flat["matches"]) == \
        sorted((m["row"], m["col"], m["score"]) for m in auto["matches"])


def test_radial_reach_is_bounded_by_image_and_large_values_are_bit_identical(monkeypatch):
    background = np.arange(8 * 12, dtype=np.float64).reshape(8, 12)
    image = background + 0.1
    original_pad = codematch.np.pad
    widths = []

    def guarded_pad(array, pad_width, *args, **kwargs):
        widths.append(int(pad_width))
        assert int(pad_width) <= max(background.shape) - 1
        return original_pad(array, pad_width, *args, **kwargs)

    monkeypatch.setattr(codematch.np, "pad", guarded_pad)
    bounded = codematch.radial_reach_filter(background, image, t_p=0.05, max_reach=11)
    huge = codematch.radial_reach_filter(background, image, t_p=0.05, max_reach=1_000_000_000)
    assert widths == [11, 11, 11, 11]
    for key in ("foreground", "decided", "rrc", "valid_dirs", "agree_fraction", "reach"):
        assert np.array_equal(bounded[key], huge[key]), key
    for key in ("decided_fraction", "foreground_fraction", "t_p", "agree_thresh",
                "decided_required", "refusal_margin"):
        assert bounded[key] == huge[key], key


@pytest.mark.parametrize("fn,kwargs", [
    (features.harris_corners, {"max_n": -1}),
    (features.fast_corners, {"max_n": 2.5}),
])
def test_feature_limits_are_fail_closed(fn, kwargs):
    with pytest.raises(ValueError, match="max_n"):
        fn(np.zeros((32, 32), dtype=np.float64), **kwargs)


def test_feature_limits_keep_none_zero_and_numpy_integer_semantics():
    image = np.zeros((32, 32), dtype=np.float64)
    image[8:24, 8:24] = 1.0
    assert features.harris_corners(image, max_n=0).shape[0] == 0
    assert features.fast_corners(image, max_n=0).shape[0] == 0
    assert features.harris_corners(image, max_n=np.int64(4)).shape == (4, 2)
    assert features.fast_corners(image, max_n=None).shape == (4, 2)


@pytest.mark.parametrize("name,call", [
    ("max_candidates", lambda: balltrack.ball_detect(np.zeros((16, 16)), max_candidates=-1)),
    ("max_points", lambda: final_genuine2.points_sojka(np.zeros((16, 16)), max_points=-1)),
    ("max_peaks", lambda: pxrd.diffraction_peaks(np.arange(8.0), np.arange(8.0), max_peaks=-1)),
    ("max_modes", lambda: fiberoptics.fiber_lp_modes(6.0, max_modes=-1)),
    ("max_n", lambda: terrain.foothold_candidates(np.zeros((16, 16)), max_n=-1)),
    ("max_rows", lambda: raytrace3d.ghost_analysis(None, max_rows=-1)),
])
def test_named_sibling_limits_reject_negative_values(name, call):
    with pytest.raises(ValueError, match=name):
        call()


def test_named_sibling_zero_limits_do_not_append_or_slice_from_the_end():
    image = np.zeros((32, 32), dtype=np.float64)
    image[10:22, 10:22] = 1.0
    assert balltrack.ball_detect(image, thresh=0.5, max_candidates=0) == []
    assert final_genuine2.points_sojka(image, max_points=0).shape[0] == 0
    assert fiberoptics.fiber_lp_modes(6.0, max_modes=0)["n_modes"] == 0
    assert terrain.foothold_candidates(image, min_score=0.0, max_n=0) == []


def test_sibling_limits_apply_int_conversion_and_supported_none():
    image = np.zeros((64, 64), dtype=np.float64)
    for y, x in ((8, 8), (8, 40), (40, 8), (40, 40)):
        image[y:y + 4, x:x + 4] = 1.0
    balls_float = balltrack.ball_detect(image, thresh=0.5, max_candidates=2.5)
    balls_int = balltrack.ball_detect(image, thresh=0.5, max_candidates=2)
    balls_none = balltrack.ball_detect(image, thresh=0.5, max_candidates=None)
    assert len(balls_float) == len(balls_int) == 2
    assert len(balls_none) >= 4

    points_float = final_genuine2.points_sojka(image, max_points=2.5)
    points_int = final_genuine2.points_sojka(image, max_points=2)
    points_none = final_genuine2.points_sojka(image, max_points=None)
    assert points_float.shape == points_int.shape == (2, 2)
    assert points_none.shape[0] >= 4

    modes_float = fiberoptics.fiber_lp_modes(6.0, max_modes=2.5)
    modes_int = fiberoptics.fiber_lp_modes(6.0, max_modes=2)
    modes_none = fiberoptics.fiber_lp_modes(6.0, max_modes=None)
    assert len(modes_float["modes"]) == len(modes_int["modes"]) == 2
    assert len(modes_none["modes"]) >= 2

    grid = np.ones((16, 16), dtype=np.float64)
    feet_float = terrain.foothold_candidates(grid, min_score=0.0, min_dist=0.0, max_n=2.5)
    feet_int = terrain.foothold_candidates(grid, min_score=0.0, min_dist=0.0, max_n=2)
    feet_none = terrain.foothold_candidates(grid, min_score=0.0, min_dist=0.0, max_n=None)
    assert len(feet_float) == len(feet_int) == 2
    assert len(feet_none) >= 4


def test_diffraction_peaks_rejects_none_but_keeps_truncating_float_limits():
    x = np.linspace(5.0, 30.0, 200)
    y = np.exp(-((x - 12.0) / 0.3) ** 2) + 0.8 * np.exp(-((x - 23.0) / 0.4) ** 2) + 0.02
    with pytest.raises(ValueError, match="max_peaks"):
        pxrd.diffraction_peaks(x, y, min_snr=2.0, max_peaks=None, noise=0.01)
    float_limit = pxrd.diffraction_peaks(x, y, min_snr=2.0, max_peaks=2.5, noise=0.01)
    int_limit = pxrd.diffraction_peaks(x, y, min_snr=2.0, max_peaks=2, noise=0.01)
    assert np.array_equal(float_limit["two_theta"], int_limit["two_theta"])
