"""Analytic geometry checks for the registered operators / 登録演算を解析解と照合する。"""

import warnings

import numpy as np
import pytest

import backends_auto
import fullseye as fs
from backend_safe import MissingDependencyError, events_since, mark


@pytest.fixture
def opencv():
    pytest.importorskip("cv2")


def _apply(arg, name, a=0.5, b=0.5):
    return np.asarray(fs.apply(arg, name, a, b, on_error="raise"))


def _contour(points):
    return {"shape": (80, 90), "cs": [points]}


@pytest.mark.parametrize("phi", [-0.43, 0.71])
def test_ellipse_axes_and_signed_orientation(opencv, phi):
    t = np.arange(32) * (2 * np.pi / 32)
    u, v = 19 * np.cos(t), 8 * np.sin(t)
    c = _contour(np.column_stack((37 - np.sin(phi) * u + np.cos(phi) * v,
                                  42 + np.cos(phi) * u + np.sin(phi) * v)))
    atol = 1e-5
    np.testing.assert_allclose(_apply(c, "elliptic_axis_xld"), [19, 8, phi], rtol=0, atol=atol)
    assert float(_apply(c, "orientation_xld")) == pytest.approx((phi / np.pi) % 1, abs=atol)
    assert float(_apply(c, "diameter_xld")) == pytest.approx(38, abs=atol)


def test_polygon_moments_and_rectangle(opencv):
    rect = _contour(np.array([[10, 12], [10, 42], [22, 42], [22, 12], [10, 12]], dtype=float)[::-1])
    area = 30 * 12
    anisometry = 30 / 12
    bulkiness = np.pi / 3
    expected = [anisometry, bulkiness, anisometry * bulkiness - 1]
    np.testing.assert_allclose(_apply(rect, "eccentricity_xld"), expected, atol=1e-12, rtol=0)
    moment = (30**2 + 12**2) / (12 * area)
    assert float(_apply(rect, "moments_xld")) == pytest.approx(moment, abs=1e-10)
    np.testing.assert_allclose(_apply(rect, "elliptic_axis_xld"),
                               [30 / np.sqrt(3), 12 / np.sqrt(3), 0], atol=1e-12, rtol=0)
    assert float(_apply(rect, "rectangularity_xld")) == 1.0
    np.testing.assert_array_equal(_apply(_contour(np.empty((0, 2))), "eccentricity_xld"), [1, 1, 0])


def test_hull_preserves_extreme_points(opencv):
    corners = [(10, 12), (10, 42), (22, 42), (22, 12)]
    c = _contour(np.array(corners[:2] + [(19, 24)] + corners[2:], dtype=float))
    got = fs.apply(c, "shape_trans_xld", on_error="raise")
    assert got["shape"] == c["shape"]
    assert len(got["cs"]) == 1 and len(got["cs"][0]) == 4
    assert {tuple(p) for p in got["cs"][0]} == set(corners)


def test_collinear_ellipse_is_rejected(opencv):
    t = np.arange(7, dtype=float)
    with pytest.raises(ValueError, match="collinear"):
        _apply(_contour(np.column_stack((t, 2 * t))), "elliptic_axis_xld")


@pytest.mark.parametrize("policy", [None, "raise"])
@pytest.mark.parametrize("name, expected", [
    ("area_center_xld", [0.0, 6.0, 9.0]),
    ("circularity_xld", 0.0),
    ("compactness_xld", 1.0),
    ("convexity_xld", 0.0),
    ("eccentricity_xld", [1.0, 1.0, 0.0]),
    ("hx_dist_ellipse_contour", 0.5942795870332103),
    ("hx_dist_ellipse_points", 1.0),
    ("hx_fit_circle_contour", 0.016606845595839324),
    ("moments_xld", 0.0),
    ("rectangularity_xld", 5 / 7),
    ("xg_elliptic_axis", 1e6),
])
def test_opencv_line_measurements_keep_baseline_value_and_notice(opencv, name, expected, policy):
    t = np.arange(9, dtype=float)
    contour = {"shape": (41, 37), "cs": [np.column_stack((t + 2, 2 * t + 1))]}
    before = mark()
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always")
        actual = fs.apply(contour, name, 0.73, 0.23, on_error=policy)
    np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=0)
    assert not notices
    assert not events_since(before)


@pytest.mark.parametrize("policy", [None, "raise"])
@pytest.mark.parametrize("points", [
    np.column_stack((np.arange(9) + 2, 2 * np.arange(9) + 1)),
    np.array([[2, 3], [5, 6], [8, 9], [8, 3], [5, 6], [2, 9]]),
])
def test_opencv_orientation_keeps_baseline_fit(opencv, points, policy):
    import cv2

    # OpenCV perturbs singular fits. / OpenCV は特異な当てはめに摂動を加える。
    cv2.setRNGSeed(1)
    _, (d1, d2), angle = cv2.fitEllipse(points[:, ::-1].astype(np.float32))
    expected = (-(angle + (90 if d1 < d2 else 0)) % 180) / 180
    cv2.setRNGSeed(1)
    before = mark()
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always")
        assert fs.apply(_contour(points), "orientation_xld", on_error=policy) == expected
    assert not notices
    assert not events_since(before)


@pytest.mark.parametrize("name", ["projective_trans_image", "projective_trans_image_size", "projective_trans_region"])
def test_projective_ramp_and_mask(opencv, name):
    h, w = 40, 64
    x = np.arange(w)
    d = 0.06 + 0.12 * 0.5
    # Invert X = (1-2d)u/(1-2du) for b=0 / b=0 の射影式を逆に解く。
    source_col = x / (1 - 2 * d + 2 * d * x / w)
    if name.endswith("region"):
        got = _apply(np.tile((x >= 30).astype(float), (h, 1)), name, b=0)
        np.testing.assert_array_equal(got, np.tile(source_col > 29.5, (h, 1)))
    else:
        got = _apply(np.tile(x / (w - 1), (h, 1)), name, b=0)
        truth = np.tile(np.minimum(source_col, w - 1) / (w - 1), (h, 1))
        np.testing.assert_allclose(got, truth, rtol=0, atol=3e-4)


@pytest.mark.parametrize("name", ["polar_trans_image", "polar_trans_image_ext"])
def test_forward_polar_clockwise_ramp(opencv, name):
    h, w = 48, 63
    rows = np.arange(h, dtype=float)
    image = np.tile((rows / (h - 1))[:, None], (1, w))
    theta = rows[:, None] * (2 * np.pi / h)
    radii = np.arange(w) * (h / (2 * w))
    truth = np.clip(0.5 + np.sin(theta) * radii / (h - 1), 0, 1)
    np.testing.assert_allclose(_apply(image, name), truth, rtol=0,
                               atol=4e-4)


def test_inverse_polar_angle_seam_radius_and_region(opencv):
    n = 64
    rows, cols = np.ogrid[:n, :n]
    dr, dc = rows - (n - 1) / 2, cols - (n - 1) / 2
    radii = np.hypot(dr, dc)
    valid = radii <= n / 2 - 1
    inverse_angle = (np.arctan2(dr, dc) * (n / (2 * np.pi))) % n
    angular = np.cos(np.arange(n) * (2 * np.pi / n))
    polar = 0.4 + 0.2 * angular[:, None] + 0.3 * cols / (n - 1)
    # Interpolate the analytic angular samples through the seam / 角度の端を周期補間する。
    angle_signal = np.interp(inverse_angle, np.arange(n), angular, period=n)
    truth = np.where(valid, 0.4 + 0.2 * angle_signal + 0.6 * radii / (n - 1), 0)
    np.testing.assert_allclose(_apply(polar, "polar_trans_image_inv"), truth, rtol=0,
                               atol=1e-3)
    polar_region = np.tile((cols < 36).astype(float), (n, 1))
    got = _apply(polar_region, "polar_trans_region_inv")
    np.testing.assert_array_equal(got, radii < 35.5 / 2)


#: The largest difference measured against OpenCV, as written in the notes of the operators.
#: OpenCV との差の実測の最大。op の説明に書いた数と同じ。
_WARP_DIFFERENCE = {"polar_trans_image": 3e-5, "polar_trans_image_ext": 3e-5, "polar_trans_image_inv": 0.014,
                    "projective_trans_image": 2e-4, "projective_trans_image_size": 2e-4}


@pytest.mark.parametrize("name", sorted(_WARP_DIFFERENCE) + ["polar_trans_region_inv", "projective_trans_region"])
@pytest.mark.parametrize("shape", [(31, 64), (97, 97), (128, 77)])
def test_warps_without_opencv_stay_within_the_stated_difference(opencv, monkeypatch, name, shape):
    yy, xx = np.indices(shape)
    pictures = [np.random.default_rng(5).random(shape), ((yy // 4 + xx // 4) % 2).astype(float), (xx > shape[1] / 3).astype(float)]
    region = "region" in name
    for picture in pictures[region:]:
        for a, b in ((0.5, 0.5), (0.0, 1.0)):
            monkeypatch.setattr(backends_auto, "_HAS_CV", True)
            want = _apply(picture, name, a, b)
            monkeypatch.setattr(backends_auto, "_HAS_CV", False)
            got = _apply(picture, name, a, b)
            assert got.shape == want.shape and got.dtype == want.dtype
            if region:
                assert set(np.unique(got)) <= {0.0, 1.0}
                assert np.mean(got != want) <= 0.01            # edge pixels only; small pictures have more of them
            else:
                assert np.abs(got - want).max() <= _WARP_DIFFERENCE[name]


@pytest.mark.parametrize("name", ["eccentricity_xld", "elliptic_axis_xld", "moments_xld",
                                 "orientation_xld", "shape_trans_xld"])
def test_contour_measurements_require_opencv(monkeypatch, name):
    monkeypatch.setattr(backends_auto, "_HAS_CV", False)
    contour = _contour(np.array([(3, 5), (3, 12), (5, 12), (5, 5), (3, 5)]))
    with pytest.raises(MissingDependencyError, match="opencv-python"):
        _apply(contour, name)


@pytest.mark.parametrize("have_cv", [True, False])
def test_contour_measurements_with_shared_implementation(monkeypatch, have_cv):
    monkeypatch.setattr(backends_auto, "_HAS_CV", have_cv)
    contour = _contour(np.array([(3, 5), (3, 12), (5, 12), (5, 5), (3, 5)]))
    before = mark()
    assert _apply(contour, "diameter_xld") == np.float32(np.sqrt(53))
    assert _apply(contour, "rectangularity_xld") == 1
    assert not events_since(before)
