"""Fullseye 1.4.5 review regressions / 1.4.5 点検の回帰試験。"""

import ast
from pathlib import Path
import warnings

import numpy as np
import pytest

import api
from backend_safe import FullseyeFallbackWarning, clear_fallbacks
import camera
import fullseye_view
import match3d
import measure
import omni360
import range_image
import reconstruction
import reprconv
import stereo
import twoview
import volops


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def check_notices():
    clear_fallbacks(reset_warnings=True)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", FullseyeFallbackWarning)
        yield caught
    clear_fallbacks(reset_warnings=True)


def test_disparity_depth_warns_on_positive_infinity_once(check_notices):
    np.testing.assert_array_equal(stereo.depth_from_disparity([np.nan, -np.inf, 0, -2, 2]),
                                  [np.inf, np.inf, np.inf, np.inf, 0.5])
    assert not check_notices
    for _ in range(2):
        np.testing.assert_array_equal(stereo.depth_from_disparity([np.inf, 2]), [0, 0.5])
    assert len(check_notices) == 1
    assert "+inf" in str(check_notices[0].message)


@pytest.mark.parametrize(("calibration", "bad"), [
    (name, value) for name in ("focal", "baseline") for value in (0., -1., np.nan, np.inf)
])
def test_disparity_depth_warns_on_invalid_calibration(calibration, bad, check_notices):
    np.testing.assert_array_equal(stereo.depth_from_disparity([2.], **{calibration: bad}), [bad / 2])
    assert len(check_notices) == 1
    assert calibration in str(check_notices[0].message)


def test_reprojection_preserves_points_and_suggests_filtering(check_notices):
    np.testing.assert_array_equal(stereo.reproject_to_points([[2, np.nan, np.inf]], cx=0, cy=0), [[0, 0, 2]])
    assert not check_notices
    depth = [[0., -2., 3., np.nan]]
    for _ in range(2):
        np.testing.assert_array_equal(stereo.reproject_to_points(depth, cx=0, cy=0),
                                      [[0, 0, 0], [-2, 0, -2], [6, 0, 3]])
    assert len(check_notices) == 1
    assert "depth_to_points" in str(check_notices[0].message)
    np.testing.assert_array_equal(camera.depth_to_points(depth, np.eye(3)), [[6, 0, 3]])


def test_sibling_depth_conversions_keep_their_values(check_notices):
    np.testing.assert_array_equal(reconstruction.disparity_to_distance([-2., 2.]), [-25, 25])
    np.testing.assert_array_equal(reconstruction.distance_to_disparity([2., np.inf]), [25, 0])
    np.testing.assert_array_equal(reconstruction.disparity_to_point_3d(1, 1, 2.), [.05, .05, 25])
    np.testing.assert_array_equal(reconstruction.reconstruct_points_stereo([[1, 2]], [[1, 0]]),
                                  [[.1, .05, 25]])
    assert omni360.ods_depth_to_disparity([1.], .06, 64).item() > 0
    assert omni360.ods_disparity_to_depth([1.], .06, 64).item() > 0
    assert not check_notices
    np.testing.assert_array_equal(reconstruction.disparity_to_distance([-2., np.nan, np.inf]), [-25, np.nan, 0])
    np.testing.assert_array_equal(reconstruction.distance_to_disparity([2.], focal=0.), [0])
    np.testing.assert_array_equal(reconstruction.disparity_to_point_3d(1, 1, np.inf), [0, 0, 0])
    with np.errstate(invalid="ignore"):
        np.testing.assert_array_equal(reconstruction.reconstruct_points_stereo([[1, np.inf]], [[1, 0]]),
                                      [[np.nan, 0, 0]])
    np.testing.assert_array_equal(omni360.ods_disparity_to_depth([1.], 0., 64), [0])
    np.testing.assert_array_equal(omni360.ods_depth_to_disparity([1.], 0., 64), [0])
    assert {str(w.message).split("'")[1] for w in check_notices if w.category is FullseyeFallbackWarning} == {
        "disparity_to_distance", "distance_to_disparity",
        "reconstruct_points_stereo", "ods_disparity_to_depth", "ods_depth_to_disparity",
    }


@pytest.mark.parametrize("depth", [
    np.array([[2, 0, 4], [-2, 1, 5]], dtype=np.int32),
    [[2, 0, 4], [-2, 1, 5]],
    np.array([[[2], [0], [4]], [[-2], [1], [5]]]),
    np.ma.array([[2, 0, 4], [-2, 1, 5]], mask=[[1, 0, 0], [0, 0, 0]]),
])
def test_match3d_legacy_depth_shapes(depth, check_notices):
    points = match3d.depth_to_points(depth, 2, 4, 1, 1)
    np.testing.assert_array_equal(points, [[-1, -.5, 2], [2, -1, 4], [0, 0, 1], [2.5, 0, 5]])
    assert points.dtype == np.float64 and points.flags.c_contiguous and points.flags.writeable
    np.testing.assert_array_equal(match3d.depth_to_points(depth, 2, 4, 1, 1, stride=2),
                                  [[-1, -.5, 2], [2, -1, 4]])
    assert not check_notices


def test_match3d_legacy_non_singleton_trailing_axis_rejection(check_notices):
    with pytest.raises(IndexError, match="boolean index"):
        match3d.depth_to_points(np.ones((1, 2, 3)), 2, 4, 1, 1)
    assert not check_notices


@pytest.mark.parametrize("depth", [
    np.asfortranarray([[2., 3., 4.], [5., 6., 7.]]),
    np.array([[2., 5.], [3., 6.], [4., 7.]]).T,
])
def test_organized_depth_keeps_c_order(depth, check_notices):
    depth.setflags(write=False)
    points = range_image.depth_to_organized_points(depth, 2, 4, 1, 1)
    expected = [[[-1, -.5, 2], [0, -.75, 3], [2, -1, 4]],
                [[-2.5, 0, 5], [0, 0, 6], [3.5, 0, 7]]]
    np.testing.assert_array_equal(points, expected)
    assert points.dtype == np.float64 and points.flags.c_contiguous and points.flags.writeable
    np.testing.assert_array_equal(points.ravel(order="K"), np.ravel(expected))
    assert not check_notices


def test_point_3d_keeps_its_values_and_says_in_its_page_that_it_does_not_warn(check_notices):
    point = reconstruction.disparity_to_point_3d
    np.testing.assert_array_equal(point(5, 9, -2., 400., .25, 1., 1.), [-1., -.5, -50.])
    for disparity in (0., 1e-10, np.nan):
        np.testing.assert_array_equal(point(5, 9, disparity, 400., .25), [np.nan] * 3)
    assert not check_notices
    for _ in range(2):
        zero = point(5, 9, -np.inf, 400., .25)
        np.testing.assert_array_equal(zero, [0.] * 3)
        assert np.signbit(zero).all()
    np.testing.assert_array_equal(point(5, 9, 0., 400., -1.), [np.nan] * 3)
    np.testing.assert_array_equal(point(5, 9, 2., -400., -1.), [-4.5, -2.5, 200.])
    # 1 点の計算は約 0.3 µs で、調べるだけで 15 % 遅くなる。 / A check alone costs 15 % of this 0.3 us call.
    assert not check_notices
    assert "infinite disparity gives depth 0" in point.__doc__ and "disparity_to_distance" in point.__doc__


def test_sibling_backprojections_apply_their_own_depth_conventions(check_notices):
    np.testing.assert_array_equal(camera.backproject([[0, 0]], -2, np.eye(3)), [[0, 0, -2]])
    np.testing.assert_array_equal(range_image.depth_to_organized_points([[0, -2]]),
                                  [[[0, 0, 0], [1, 0, -2]]])
    assert not check_notices
    np.testing.assert_array_equal(camera.backproject([[1, 1]], 0, np.eye(3)), [[0, 0, 0]])
    np.testing.assert_array_equal(range_image.depth_to_organized_points([[0, -2]], 1, 1, 0, 0),
                                  [[[0, 0, 0], [-2, 0, -2]]])
    assert len(check_notices) == 2
    assert all("depth_to_points" in str(w.message) for w in check_notices)
    np.testing.assert_array_equal(match3d.depth_to_points([[0, -2, np.inf]], 1., 1., -1., -1.),
                                  [[np.inf, np.inf, np.inf]])
    assert len(check_notices) == 3
    assert "+inf" in str(check_notices[-1].message)


@pytest.fixture
def color_file(tmp_path):
    from PIL import Image

    path = tmp_path / "color.png"
    Image.new("RGB", (1, 1), (255, 0, 0)).save(path)
    return str(path)


@pytest.mark.parametrize(("kind", "suggestion"), [
    ("colour", "color"), ("rgb", "colorimage"), ("bogus", None),
    ("Color", "color"), (None, None), (3, None),
])
def test_read_image_unknown_kinds_keep_grey(color_file, check_notices, kind, suggestion):
    grey = api.read_image(color_file)
    assert grey.shape == (1, 1) and 0.29 < grey.item() < 0.31
    assert not check_notices
    for _ in range(2):
        np.testing.assert_array_equal(api.read_image(color_file, data_kind=kind), grey)
    assert len(check_notices) == 1
    message = str(check_notices[0].message)
    assert "data_kind" in message and all(repr(name) in message for name in ("image", "region", "color", "colorimage"))
    if suggestion:
        assert f"Did you mean {suggestion!r}?" in message


def test_colorimage_is_a_quiet_alias_on_file_and_window(color_file, monkeypatch, check_notices):
    rgb = np.array([[[1., 0., 0.]]])
    monkeypatch.setattr(fullseye_view, "window_data", lambda *args: (rgb, {}))
    for kind in ("color", "colorimage"):
        np.testing.assert_array_equal(api.read_image(color_file, data_kind=kind), rgb)
        np.testing.assert_array_equal(api.read_image("window:main", data_kind=kind), rgb)
        np.testing.assert_array_equal(fullseye_view.window_image("main", data_kind=kind)[0], rgb)
        with pytest.raises(ValueError, match="require a grayscale result"):
            api.read_image(color_file, data_kind=kind, method="bt709")
    np.testing.assert_array_equal(api.read_image(color_file, data_kind="region"), [[0.]])
    assert not check_notices
    np.testing.assert_array_equal(fullseye_view.window_image("main", data_kind="rgb")[0], [[0.299]])
    assert len(check_notices) == 1
    assert "window_image" in str(check_notices[0].message)


def test_granulometry_warns_only_when_density_is_negative(check_notices):
    volume = np.pad(np.ones((3, 3, 3)), 2)
    assert volops.vol_granulometry(volume, [1, 2, 3])["density"] == [0., 1.]
    assert volops.vol_granulometry(volume, [2, 1])["density"] == [0.]
    assert not check_notices
    for _ in range(2):
        assert volops.vol_granulometry(volume, [3, 1, 2])["density"] == [-1., 0.]
    assert len(check_notices) == 1
    assert "ascending" in str(check_notices[0].message)


def test_angle_signed_endpoint_and_empty_input(check_notices):
    origin = (0., 0.)
    left = (-0., -1.)
    assert measure.angle(origin, left) == 180.
    assert measure.angle(origin, left, ref=0.) == -180.
    assert measure.angle(origin, (0., 1.)) == 0.
    assert not check_notices
    with pytest.raises(IndexError, match="angle:.*empty") as exc:
        measure.angle([], [])
    assert isinstance(exc.value, ValueError)


def test_representation_angles_document_both_signed_endpoints():
    np.testing.assert_array_equal(reprconv.normals_to_angles([[-1., -0., 0.], [-1., 0., 0.]]),
                                  [[-180., 0.], [180., 0.]])
    rotation = np.diag([1., -1., -1.])
    rotation[2, 1] = -0.
    assert reprconv.matrix_to_angle(rotation) == -180.
    rotation[2, 1] = 0.
    assert reprconv.matrix_to_angle(rotation) == 180.
    for convert in (reprconv.normals_to_angles, reprconv.matrix_to_angle):
        assert "[-180, 180]" in convert.__doc__


def test_triangulation_explains_both_degeneracy_contracts(check_notices):
    P = np.eye(3, 4)
    uv = np.zeros((1, 2))
    for triangulate in (camera.triangulate, twoview.triangulate):
        points, mask = triangulate(uv, uv, P, P, return_mask=True)
        np.testing.assert_array_equal(points, [[np.nan, np.nan, np.nan]])
        np.testing.assert_array_equal(mask, [True])
        assert ":func:`reconstruction.triangulate_points`" in triangulate.__doc__
        assert "origin" in triangulate.__doc__
    np.testing.assert_array_equal(reconstruction.triangulate_points(P, P, uv, uv), [[0, 0, 0]])
    assert any("'triangulate_points'" in str(w.message) for w in check_notices)
    assert "origin" in reconstruction.triangulate_points.__doc__


def test_text_repair_example_explains_font_dependent_status():
    page = (ROOT / "docs/capabilities/fix-text-in-images.md").read_text(encoding="utf-8")
    example = page.split("## 最初の 1 本", 1)[1].split("## 裏づけ", 1)[0]
    assert "font weight and size" in page
    assert all(term in example for term in ("failed_verification", "skipped", 'item["status"]', "元の字"))


def test_studio_refusal_checks_allow_slow_startup():
    source = (ROOT / "tests/test_studio_program_guard_2026_12_05.py").read_text(encoding="utf-8")
    refusal_tests = {"test_worker_sys_module_routes_reject_loaded_qt",
                     "test_worker_sys_attributes_delegate_and_are_restored",
                     "test_worker_sys_proxy_still_blocks_qt_and_modules_replacement"}
    deadlines = {
        test.name: [keyword.value.value for node in ast.walk(test) if isinstance(node, ast.Call)
                    for keyword in node.keywords if keyword.arg == "time_limit_s"]
        for test in ast.parse(source).body
        if isinstance(test, ast.FunctionDef) and test.name in refusal_tests
    }
    assert deadlines == dict.fromkeys(refusal_tests, [10.0])


def test_kernels_document_partial_optional_outputs():
    rust = (ROOT / "rust/fullseye_kernels_capi/src/lib.rs").read_text(encoding="utf-8")
    for symbol in ("fsk_raster_mesh", "fsk_ball_flight", "fsk_project_points"):
        before = rust.split(f'fn {symbol}(', 1)[0]
        block = before[before.rfind("\n}\n"):]
        assert "returns `FSK_E_NULL`" in block, symbol


def test_sdk_ctest_documents_where_numpy_is_loaded():
    page = (ROOT / "docs/C_API.md").read_text(encoding="utf-8")
    assert "CTest" in page and 'import numpy' in page
    assert "VIRTUAL_ENV" in page and "site-packages" in page
