"""1.3.10 の回帰と隣接条件。 / Regressions and their neighboring cases."""

import math
from itertools import product

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import metrology
import roughness
from feat_fpfh import _match_fpfh_descriptors, compute_fpfh
from features import match_descriptors
from fringe import decode_fringe
from fullseye.jsonio import from_json, to_json
from objmodel3d import volume_object_model_3d_relative_to_plane
from pointcloud import fpfh


@pytest.mark.parametrize("origin,tilt,point_dtype,plane_scale", [
    ((10.33, -20.22, 30.11), 1.04, np.float32, 1.0),
    ((70.17, -37.814, 48.02), 0.52, np.float64, 1.0),
    ((10.33, -20.22, 30.11), 1.04, np.float32, 0.125),
])
def test_volume_retains_frustum_base_with_float32_plane(origin, tilt, point_dtype, plane_scale):
    c, s = math.cos(tilt), math.sin(tilt)
    rotation = np.array([[1.0, 0, 0], [0, c, -s], [0, s, c]])
    local = np.array([[half * x, half * y, z] for half, z in [(5, 0), (2, 6)]
                      for x, y in product((-1, 1), repeat=2)])
    points = (local @ rotation.T + origin).astype(point_dtype)
    normal = rotation[:, 2]
    plane = (plane_scale * np.r_[normal, -normal @ origin]).astype(np.float32)
    expected = 6 * (100 + 40 + 16) / 3
    assert volume_object_model_3d_relative_to_plane(points, plane) == pytest.approx(expected, abs=2e-4)


def test_volume_rejects_nonfinite_plane_offset():
    points = np.array(list(product((0, 1), repeat=3)))
    with pytest.raises(ValueError, match="plane offset"):
        volume_object_model_3d_relative_to_plane(points, (0, 0, 1, np.nan))


def _measure_line(signal, taught, sigma, threshold):
    image = np.broadcast_to(signal[:, None], (len(signal), 106)).copy()
    model = metrology.create_metrology_model()
    metrology.add_metrology_object_line_measure(model, taught, 12, taught, 93, n=23)
    return metrology.apply_metrology_model(model, image, measure_length=6, sigma=sigma, threshold=threshold)[0]


@pytest.mark.parametrize("taught,slope,sigma,threshold", [(5, 2, 1, 20), (74, -3, 1.2, 2), (2, 5, 0.7, 3)])
def test_metrology_ramp_at_sensor_border_has_no_edge(taught, slope, sigma, threshold):
    result = _measure_line(280.0 + slope * np.arange(80), taught, sigma, threshold)
    assert result["edge_points"].shape == (0, 2)


@pytest.mark.parametrize("edge,contrast,taught", [(2.5, 130, 4), (76.5, -112, 75)])
def test_metrology_real_step_near_sensor_border(edge, contrast, taught):
    result = _measure_line(140.0 + contrast * (np.arange(80) > edge), taught, 1, 0.65 * abs(contrast))
    np.testing.assert_allclose(result["edge_points"][:, 0], np.full(23, edge), rtol=0, atol=0.05)
    assert np.all(np.sign(result["amplitudes"]) == -np.sign(contrast))
    assert np.min(np.abs(result["amplitudes"])) > 0.65 * abs(contrast)


def test_metrology_rechecks_native_winner_at_sensor_border(monkeypatch):
    def clamped_result(img, refs, normals, half, sigma, *, window):
        return np.column_stack((refs, np.full(len(refs), -33.0)))

    monkeypatch.setattr(metrology.native_kernels, "try_line_edges", clamped_result)
    result = _measure_line(28.0 + 2.0 * np.arange(80), 5, 1, 20)
    assert result["edge_points"].shape == (0, 2)


def test_metrology_requires_real_samples_on_both_sides_of_peak():
    result = _measure_line(140.0 + 130 * (np.arange(80) > 0), 2, 1, 20)
    assert result["edge_points"].shape == (0, 2)


@pytest.mark.parametrize("describe", [compute_fpfh, fpfh])
@pytest.mark.parametrize("seed,count,bins", [(122, 65, 12), (581, 83, 12), (292, 53, 14)])
def test_fpfh_cache_keeps_convention_and_refuses_legacy(describe, seed, count, bins):
    rng = np.random.default_rng(seed)
    sides = np.where(np.arange(count) % 2 == 0, 1.0, -1.0)
    points = np.c_[rng.uniform(-3, 3, (count, 2)), sides * 0.15]
    normals = np.c_[np.zeros((count, 2)), sides]
    rotation = Rotation.from_euler("xyz", [18, 42, -27], degrees=True).as_matrix()
    fresh = describe(points @ rotation.T, normals @ rotation.T, 12, bins)
    unmarked = fresh.view(np.dtype("float64"))
    legacy, _ = from_json(to_json(unmarked, "matrix"))
    for a, b in ((fresh, legacy), (legacy, fresh)):
        with pytest.raises(ValueError, match="Recompute.*descriptors"):
            match_descriptors(a, b)
    saved, sort = from_json(to_json(fresh, "matrix", readable=bins == 14))
    assert sort == "matrix"
    np.testing.assert_array_equal(saved, fresh)
    assert saved.dtype.metadata == fresh.dtype.metadata and fresh.dtype.metadata
    pairs = match_descriptors(fresh, saved)
    assert len(pairs) > count // 2
    np.testing.assert_array_equal(pairs[:, 0], pairs[:, 1])


def test_fpfh_match_refuses_different_implementations():
    points = np.random.default_rng(172).normal(size=(27, 3))
    normals = np.broadcast_to([0.0, 0.0, 1.0], points.shape)
    with pytest.raises(ValueError, match="same FPFH function"):
        match_descriptors(compute_fpfh(points, normals), fpfh(points, normals))
    legacy = compute_fpfh(points, normals).view(np.dtype("float64"))
    with pytest.raises(ValueError, match="Recompute.*descriptors"):
        _match_fpfh_descriptors(legacy, legacy)


@pytest.mark.parametrize("shape,dark,excluded,cutoff", [
    ((48, 65), 19, 24, 0.2), ((27, 47), 11, 14, 0.3), ((25, 37), 7, 15, None),
])
def test_fringe_accepts_matching_one_dimensional_mask(shape, dark, excluded, cutoff):
    y, x = np.indices(shape)
    height = (x - shape[1] // 2) / 80 - (y - shape[0] // 2) / 96
    reference = x / 8
    amplitude = np.where(x == dark, 0.02, 0.28)
    frames = 0.6 + amplitude * np.cos(reference + height - np.arange(4)[:, None, None] * np.pi / 2)
    mask = x[0] != excluded
    valid = (x != excluded) & ((x != dark) if cutoff is not None else True)
    got = decode_fringe(frames, ref_phase=reference, k=1.25, mask=mask, min_modulation=cutoff)
    np.testing.assert_array_equal(np.isfinite(got), valid)
    np.testing.assert_allclose(got[valid], 1.25 * height[valid], rtol=0, atol=1e-12)
    with pytest.raises(ValueError, match="mask shape"):
        decode_fringe(frames, mask=mask[:-1], min_modulation=cutoff)


@pytest.mark.parametrize("rows,width,cutoffs", [(19, 25, (3, 10)), (20, 27, (3, 12)), (23, 31, (4, 14))])
def test_surface_crop_refusal_names_mirror_mode(rows, width, cutoffs):
    short, long = cutoffs
    z = np.broadcast_to(np.cos(2 * np.pi * np.arange(width) / (width - 1)), (rows, width))
    with pytest.raises(ValueError, match='mode="mirror".*end_effect='):
        roughness.surface_filter(z, 1, long, short)
    rough, wave = roughness.surface_filter(z, 1, long, short, end_effect="mirror")
    gains = []
    for cutoff in cutoffs:
        radius = math.ceil(0.75 * cutoff)
        x = np.arange(-radius, radius + 1)
        weights = np.exp(-(np.pi * x / cutoff) ** 2 / math.log(2))
        gains.append(weights @ np.cos(2 * np.pi * x / (width - 1)) / weights.sum())
    np.testing.assert_allclose(rough, gains[0] * (1 - gains[1]) * z, atol=1e-14, rtol=0)
    np.testing.assert_allclose(wave, gains[0] * gains[1] * z, atol=1e-14, rtol=0)


@pytest.mark.parametrize("value,count,cutoff", [(1.0, 513, 12), (-2.75, 257, 24), (1e8, 1024, 9)])
def test_robust_spline_returns_exact_constant_background(value, count, cutoff):
    z = np.full(count, value)
    rough, background, info = roughness.robust_spline_profile(z, 1, cutoff)
    np.testing.assert_array_equal(background, z)
    np.testing.assert_array_equal(rough, np.zeros_like(z))
    assert info["converged"] and info["n_zero_weight"] == 0


@pytest.mark.parametrize("value,count,cutoff", [(0.0, 513, 12), (-2.75, 8192, 6), (0.0, 65536, 12)])
def test_robust_gaussian_constant_avoids_affine_fallback(value, count, cutoff, monkeypatch):
    def fallback(*args):
        pytest.fail("A constant profile should not need the affine fallback")

    monkeypatch.setattr(roughness, "_affine_fixed_point", fallback)
    z = np.full(count, value)
    rough, background, info = roughness.robust_gaussian_profile(z, 1, cutoff)
    np.testing.assert_array_equal(background, z)
    np.testing.assert_array_equal(rough, np.zeros_like(z))
    assert info["iterations"] == 1 and info["n_zero_weight"] == 0
    with pytest.raises(ValueError, match="Nyquist"):
        roughness.robust_gaussian_profile(z, 1, 1)
