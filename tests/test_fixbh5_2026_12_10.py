"""FIXBH5 regressions for findings 54--67 and their valid-input controls."""

from __future__ import annotations

import json
import struct

import numpy as np
import pytest

import backends_inverse
import calib_lm
import ctscan
import feat_fpfh
import fileio
import filmoptics
import match3d
import meshio_opt
import optics
import ops
import pointcloud
import pose_graph
import ppf
import raytrace
import raytrace3d
import signal1d
import transforms
import volgray
import volrestore


_FITS_TEXT_KEYS = {"RADESYS", "CTYPE1", "CTYPE2", "CTYPE3",
                   "CUNIT1", "CUNIT2", "CUNIT3"}
_FITS_NUMERIC_WCS_KEYS = tuple(
    key for key in fileio._FITS_WCS_KEYS if key not in _FITS_TEXT_KEYS
)


def _replace_fits_card(payload: bytes, keyword: str, field: bytes) -> bytes:
    raw = bytearray(payload)
    assert len(field) == 20
    for offset in range(0, len(raw), 80):
        if bytes(raw[offset:offset + 8]).decode("ascii").strip() == keyword:
            raw[offset + 10:offset + 30] = field
            return bytes(raw)
    raise AssertionError("test FITS payload has no %s card" % keyword)


def test_fits_read_rejects_every_nonfinite_numeric_wcs_key_and_roundtrips_finite_values():
    assert len(_FITS_NUMERIC_WCS_KEYS) == 34
    header = {key: (2 if key == "WCSAXES" else 1.25)
              for key in _FITS_NUMERIC_WCS_KEYS}
    payload = fileio.astro_fits_write(np.array([[7]], dtype=np.uint8), header=header)

    image, meta = fileio.astro_fits_read(payload)
    np.testing.assert_array_equal(image, [[7]])
    assert meta["wcs"] == header

    for key in _FITS_NUMERIC_WCS_KEYS:
        malformed = _replace_fits_card(payload, key, b"              1e9999")
        with pytest.raises(ValueError, match=rf"{key}.*finite numeric"):
            fileio.astro_fits_read(malformed)


def _write_triangle_gltf(tmp_path, name: str, rotation) -> str:
    blob = struct.pack("<9f3H", 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 1, 2)
    (tmp_path / (name + ".bin")).write_bytes(blob)
    document = {
        "asset": {"version": "2.0"},
        "buffers": [{"uri": name + ".bin", "byteLength": len(blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": 36},
            {"buffer": 0, "byteOffset": 36, "byteLength": 6},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 1, "componentType": 5123, "count": 3, "type": "SCALAR"},
        ],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
        "nodes": [{"mesh": 0, "rotation": rotation}],
        "scenes": [{"nodes": [0]}],
        "scene": 0,
    }
    path = tmp_path / (name + ".gltf")
    path.write_text(json.dumps(document), encoding="utf-8")
    return str(path)


@pytest.mark.parametrize("rotation", ([0.0, 0.0, 0.0, 0.0],
                                      [float("inf"), 0.0, 0.0, 1.0]))
def test_gltf_rejects_zero_length_and_nonfinite_rotation_quaternions(tmp_path, rotation):
    path = _write_triangle_gltf(tmp_path, "invalid", rotation)
    with pytest.raises(ValueError, match="rotation.*finite|quaternion.*non-zero"):
        meshio_opt.read_gltf(path)
    with pytest.raises(ValueError, match="rotation.*finite|quaternion.*non-zero"):
        meshio_opt.read_gltf_merged(path)


def test_gltf_keeps_compatible_normalisation_of_finite_nonunit_quaternions(tmp_path):
    nonunit = _write_triangle_gltf(tmp_path, "nonunit", [0.0, 0.0, 2.0, 2.0])
    unit = _write_triangle_gltf(tmp_path, "unit", [0.0, 0.0, 2.0**-0.5, 2.0**-0.5])
    a = meshio_opt.read_gltf(nonunit)[0]["transform"]
    b = meshio_opt.read_gltf(unit)[0]["transform"]
    np.testing.assert_allclose(a, b, rtol=0.0, atol=2e-16)
    np.testing.assert_allclose(meshio_opt.read_gltf_merged(nonunit)[0],
                               meshio_opt.read_gltf_merged(unit)[0],
                               rtol=0.0, atol=2e-16)


@pytest.mark.parametrize("bad_h", [
    np.zeros((3, 3)),
    np.diag([1.0, 1.0, 0.0]),
    np.full((3, 3), np.inf),
    np.zeros((2, 3)),
])
def test_homography_pose_rejects_bad_shape_finiteness_and_rank(bad_h):
    with pytest.raises(ValueError, match="proj_hom_mat2d_to_pose.*H"):
        transforms.proj_hom_mat2d_to_pose(bad_h, np.eye(3))


def test_homography_pose_keeps_valid_full_rank_decomposition():
    pose = transforms.proj_hom_mat2d_to_pose(np.eye(3), np.eye(3))
    np.testing.assert_allclose(pose[:3, :3], np.eye(3), rtol=0.0, atol=1e-15)
    np.testing.assert_allclose(pose[:3, 3], [0.0, 0.0, 1.0], rtol=0.0, atol=0.0)
    with pytest.raises(ValueError, match="K.*rank 3"):
        transforms.proj_hom_mat2d_to_pose(np.eye(3), np.diag([1.0, 1.0, 0.0]))


def test_calibration_error_map_uses_intrinsic_skew_and_zero_skew_control():
    k_est = np.array([[100.0, 0.0, 50.0], [0.0, 100.0, 50.0], [0.0, 0.0, 1.0]])
    k_true = k_est.copy()
    k_true[0, 1] = 50.0
    result = calib_lm.calibration_error_map(
        {"K": k_est, "dist": np.zeros(5)}, k_true, np.zeros(5), (101, 101),
        step=20, depth=100.0, remove_rotation=False,
    )
    rows, _cols = np.meshgrid(result["rows"], result["cols"], indexing="ij")
    expected_dx = -k_true[0, 1] * (rows - k_true[1, 2]) / k_true[1, 1]
    np.testing.assert_allclose(result["dx_px"], expected_dx, rtol=0.0, atol=1e-14)
    assert result["max_px"] == pytest.approx(20.25, rel=0.0, abs=1e-14)
    assert result["max_3d_mm"] == pytest.approx(20.25, rel=0.0, abs=1e-14)

    control = calib_lm.calibration_error_map(
        {"K": k_est, "dist": np.zeros(5)}, k_est, np.zeros(5), (101, 101),
        step=20, remove_rotation=False,
    )
    np.testing.assert_array_equal(control["reproj_error_px"], 0.0)


def test_pose_graph_free_gauge_solves_the_minimal_valid_graph():
    poses = np.array([[0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
                      [0.0, 0.0, 0.0, 1.0, 2.0, 3.0]])
    rvec, translation = pose_graph.relative_pose(poses[0], poses[1])
    edges = [(0, 1, rvec, translation)]
    free = pose_graph.optimize_pose_graph(poses, edges, fix_first=False)
    fixed = pose_graph.optimize_pose_graph(poses, edges, fix_first=True)
    assert np.isfinite(free["poses"]).all()
    assert free["rmse"] <= 1e-15
    assert fixed["rmse"] <= 1e-15


def _ellipsoid_volume(n=16):
    z, y, x = np.mgrid[:n, :n, :n]
    c = (n - 1) / 2.0
    return (((z - c) ** 2 / 12.0 + (y - c) ** 2 / 7.0 +
             (x - c) ** 2 / 3.0) <= 1.0).astype(np.float64)


def _sh(volume):
    return match3d.sh_descriptor(volume, L=3, nradii=3, ntheta=12, nphi=24)


def test_sh_descriptor_handles_rectangular_padding_and_rotation_without_distortion():
    # sh_descriptor and match_sh_descriptor run on the optional torch backend (fullseye[gpu]);
    # input validation does not, so the rejection test below runs everywhere.
    # sh_descriptor は任意の torch 経路の op。入力の検査は torch なしで動くので下の拒否の試験は常に回る。
    pytest.importorskip("torch")
    cube = _ellipsoid_volume()
    padded = np.pad(cube, ((0, 0), (4, 4), (6, 6)))
    rotated = np.rot90(cube, axes=(1, 2))
    reference = _sh(cube)
    np.testing.assert_allclose(_sh(padded), reference, rtol=2e-6, atol=2e-6)
    np.testing.assert_allclose(_sh(rotated), reference, rtol=2e-5, atol=2e-6)
    assert match3d.match_sh_descriptor(cube, padded, L=3, nradii=3) >= 0.999999


def test_sh_descriptor_rejects_nonfinite_and_nonvolume_inputs():
    bad = np.ones((5, 5, 5))
    bad[0, 0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        match3d.sh_descriptor(bad)
    with pytest.raises(ValueError, match="3-D"):
        match3d.sh_descriptor(np.ones((5, 5)))


def _rotation(axis, angle):
    axis = np.asarray(axis, dtype=np.float64)
    axis /= np.linalg.norm(axis)
    x, y, z = axis
    cross = np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])
    return np.eye(3) + np.sin(angle) * cross + (1.0 - np.cos(angle)) * (cross @ cross)


def test_automatic_fpfh_and_ppf_normals_reject_collinear_clouds_in_every_orientation():
    line = np.column_stack([np.arange(11, dtype=np.float64), np.zeros((11, 2))])
    rotated = line @ _rotation([1.0, 2.0, 3.0], 0.83).T
    for points in (line, rotated):
        with pytest.raises(ValueError, match="non-collinear"):
            pointcloud.fpfh(points, k=5)
        with pytest.raises(ValueError, match="non-collinear"):
            ppf.ppf_model(points, k_normals=5)


def test_fpfh_duplicate_neighbours_are_omitted_in_both_implementations():
    points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0],
                       [0.0, 0.0, 1.0], [1.0, 1.0, 1.0]])
    normals = points - points.mean(axis=0)
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    duplicated_points = np.vstack([points, points[0]])
    duplicated_normals = np.vstack([normals, normals[0]])

    baseline = pointcloud.fpfh(points, normals=normals, k=5)
    duplicated = pointcloud.fpfh(duplicated_points, normals=duplicated_normals, k=5)
    assert np.isfinite(baseline).all()
    assert float(np.max(np.abs(duplicated))) < 1e4

    baseline_alt = feat_fpfh.compute_fpfh(points, normals)
    duplicated_alt = feat_fpfh.compute_fpfh(duplicated_points, duplicated_normals)
    assert np.isfinite(baseline_alt).all()
    assert float(np.max(np.abs(duplicated_alt))) <= 1.0


def test_valid_fpfh_and_ppf_features_remain_rotation_invariant():
    points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0],
                       [0.0, 0.0, 1.0], [1.0, 1.0, 0.2], [0.3, 0.8, 1.2]])
    rotation = _rotation([2.0, -1.0, 3.0], 0.61)
    turned = points @ rotation.T
    np.testing.assert_allclose(pointcloud.fpfh(turned, k=5), pointcloud.fpfh(points, k=5),
                               rtol=0.0, atol=2e-12)
    original_ppf = ppf.ppf_model(points, k_normals=5)["table"].keys
    turned_ppf = ppf.ppf_model(turned, k_normals=5)["table"].keys
    np.testing.assert_array_equal(turned_ppf, original_ppf)


def _disc(size):
    axis = np.linspace(-1.0, 1.0, size)
    x, y = np.meshgrid(axis, axis)
    return ((x * x + y * y) <= 1.0).astype(np.float64)


def test_pupil_blur_preserves_unit_flux_at_every_image_position():
    shape = (7, 8)
    for index in np.ndindex(shape):
        image = np.zeros(shape, dtype=np.float64)
        image[index] = 1.0
        result = optics.pupil_blur(image, _disc(32), defocus_waves=3.0,
                                   wavelength_um=0.55, f_number=1.5,
                                   pixel_pitch_um=5.0, oversample=8)
        assert float(result.sum()) == pytest.approx(1.0, rel=0.0, abs=2e-12)


def test_absorbing_film_returns_separate_r_t_a_and_ghost_adapter_uses_true_t():
    coating = [("TI", 5.0), ("SIO2", 80.0)]
    result = raytrace3d.surface_reflectance(1.0, "N-BK7", coating=coating,
                                            wavelength_um=0.55, angle_deg=0.0)
    substrate = raytrace.refractive_index("N-BK7", 0.55)
    args = {"layers": coating, "substrate": substrate, "wavelengths_nm": [550.0],
            "angle_deg": 0.0, "ambient": 1.0}
    expected_t = float(filmoptics.multilayer_reflectance(
        **args, quantity="transmittance")[0, 1])
    expected_a = float(filmoptics.multilayer_reflectance(
        **args, quantity="absorptance")[0, 1])
    assert result["T"] == pytest.approx(expected_t, rel=0.0, abs=1e-15)
    assert result["A"] == pytest.approx(expected_a, rel=0.0, abs=1e-15)
    assert result["R"] + result["T"] + result["A"] == pytest.approx(1.0, abs=2e-15)

    system = raytrace3d.noncoaxial_system([
        {"R": 51.68, "t": 5.0, "n": (1.5168, 64.17), "ap": 0.3},
        {"R": np.inf, "t": 40.0, "n": 1.0},
        {"R": np.inf, "t": None, "n": "N-BK7", "ap": 20.0},
    ], stop=0)
    coatings = raytrace3d._coatings_arg(system, {2: coating}, "test")
    ghost_r, ghost_t = raytrace3d._surface_R(system, 2, coatings, 0.55)
    before, after = raytrace3d._media(system)
    ghost_surface = raytrace3d.surface_reflectance(before[2], after[2], coating=coating,
                                                   wavelength_um=0.55)
    assert ghost_t == pytest.approx(ghost_surface["T"], rel=0.0, abs=1e-15)
    assert ghost_r == pytest.approx(ghost_surface["R"], rel=0.0, abs=1e-15)
    assert abs(ghost_t - (1.0 - ghost_r)) > 0.3

    transparent = raytrace3d.surface_reflectance(1.0, "N-BK7", coating="MGF2")
    assert transparent["A"] == 0.0
    assert transparent["T"] == pytest.approx(1.0 - transparent["R"], abs=2e-15)


def test_volume_intensity_transforms_cover_the_full_finite_float64_range():
    limit = np.finfo(np.float64).max
    full = np.array([[[-limit, 0.0, limit]]])
    unit = np.array([[[0.0, 0.5, 1.0]]])
    np.testing.assert_array_equal(
        volgray.vol_window_level(unit, 0.5, 1.0, (-limit, limit)), full)
    np.testing.assert_array_equal(volgray.vol_gamma(full, 1.0), full)
    np.testing.assert_allclose(volgray.vol_stretch(full, 0.0, 100.0), unit,
                               rtol=0.0, atol=0.0)
    np.testing.assert_allclose(volgray.vol_equalize(full, nbins=3),
                               [[[1.0 / 3.0, 2.0 / 3.0, 1.0]]],
                               rtol=0.0, atol=1e-15)

    normal = np.array([[[0.0, 0.5, 1.0]]])
    np.testing.assert_array_equal(volgray.vol_window_level(normal, 0.5, 1.0), normal)
    np.testing.assert_array_equal(volgray.vol_gamma(normal, 1.0), normal)
    np.testing.assert_array_equal(volgray.vol_stretch(normal, 0.0, 100.0), normal)


def test_richardson_lucy_stays_finite_for_every_positive_finite_floor_and_2d_sibling():
    volume = (np.arange(27, dtype=np.float64) + 1.0).reshape(3, 3, 3)
    psf = np.ones((1, 1, 1), dtype=np.float64)
    reference = volrestore.vol_richardson_lucy(volume, psf, iterations=1, clip_tiny=1e-12)
    np.testing.assert_allclose(reference, volume, rtol=1e-12, atol=1e-12)
    extreme = volrestore.vol_richardson_lucy(volume, psf, iterations=2, clip_tiny=1e307)
    assert np.isfinite(extreme).all()
    assert float(extreme.min()) >= 0.0

    image = np.arange(25, dtype=np.float64).reshape(5, 5) / 24.0
    restored_2d = backends_inverse.iv_richardson_lucy(image, 0.5, 0.0)
    assert restored_2d.shape == image.shape
    assert np.isfinite(restored_2d).all()


def test_tv_reconstruct_rejects_zero_operator_and_keeps_covered_geometry_finite():
    missed = ctscan.ct_scan_geometry(scan="parallel", n_views=3, n_u=3, n_v=3,
                                     vol_shape=(3, 3, 3), du=10.0, offset_u=1.4)
    missed_projection = ctscan.ct_forward_project(np.ones((3, 3, 3)), missed, device="cpu")
    np.testing.assert_array_equal(missed_projection, 0.0)
    with pytest.raises(ValueError, match="tv_reconstruct.*no rays intersecting"):
        ctscan.tv_reconstruct(np.zeros_like(missed_projection), missed, n_iter=1, device="cpu")

    covered = ctscan.ct_scan_geometry(scan="parallel", n_views=3, n_u=3, n_v=3,
                                      vol_shape=(3, 3, 3))
    projection = ctscan.ct_forward_project(np.ones((3, 3, 3)), covered, device="cpu")
    result = ctscan.tv_reconstruct(projection, covered, n_iter=1, device="cpu")
    assert result.shape == (3, 3, 3)
    assert np.isfinite(result).all()


@pytest.mark.parametrize("function", [signal1d.lowpass, signal1d.highpass])
def test_signal_cutoff_rejects_out_of_range_and_keeps_boundaries(function):
    values = np.array([1.0, -1.0] * 4)
    for bad in (-0.25, 1.25, np.nan, np.inf):
        with pytest.raises(ValueError, match=rf"{function.__name__}.*cutoff.*\[0, 1\]"):
            function(values, cutoff=bad)
    for valid in (0.0, 0.2, 1.0):
        result = function(values, cutoff=valid)
        assert result.shape == values.shape
        assert np.isfinite(result).all()


def test_image_lowpass_highpass_variants_keep_their_normalized_knob_boundaries():
    image = np.eye(8, dtype=np.float64)
    for function in (ops._lowpass, ops._highpass):
        for knob in (0.0, 1.0):
            result = function(image, knob, 0.5)
            assert result.shape == image.shape
            assert np.isfinite(result).all()
            assert float(result.min()) >= 0.0
            assert float(result.max()) <= 1.0
