"""Analytic geometry checks for the registered operators / 登録演算を解析解と照合する。"""

import numpy as np
import pytest

import backends_auto
import fullseye as fs
from backend_safe import FullseyeFallbackWarning, events_since, mark


@pytest.fixture(params=["own", "opencv"])
def backend(request, monkeypatch):
    if request.param == "own":
        monkeypatch.setattr(backends_auto, "_HAS_CV", False)
    else:
        pytest.importorskip("cv2")
    return request.param


def _apply(arg, name, a=0.5, b=0.5):
    return np.asarray(fs.apply(arg, name, a, b, on_error="raise"))


def _contour(points):
    return {"shape": (80, 90), "cs": [points]}


@pytest.mark.parametrize("phi", [-0.43, 0.71])
def test_ellipse_axes_and_signed_orientation(backend, phi):
    t = np.arange(32) * (2 * np.pi / 32)
    u, v = 19 * np.cos(t), 8 * np.sin(t)
    c = _contour(np.column_stack((37 - np.sin(phi) * u + np.cos(phi) * v,
                                  42 + np.cos(phi) * u + np.sin(phi) * v)))
    atol = 1e-10 if backend == "own" else 1e-5
    np.testing.assert_allclose(_apply(c, "elliptic_axis_xld"), [19, 8, phi], rtol=0, atol=atol)
    assert float(_apply(c, "orientation_xld")) == pytest.approx((phi / np.pi) % 1, abs=atol)
    assert float(_apply(c, "diameter_xld")) == pytest.approx(38, abs=atol)


def test_polygon_moments_and_rectangle(backend):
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


@pytest.mark.parametrize("dtype", [np.float64, np.int64])
def test_own_exact_zero_signed_area(monkeypatch, dtype):
    monkeypatch.setattr(backends_auto, "_HAS_CV", False)
    # fresh-cross-044: the two signed lobes cancel on the original coordinates.
    # 元の座標では二つの有向面積が相殺する。
    points = np.array([[83, 93], [206, 214], [219, 110], [70, 197], [83, 93]], dtype=dtype)
    if dtype is np.float64:
        points /= 8
    else:
        points += 2**60
    c = _contour(points)
    before = mark()
    np.testing.assert_array_equal(_apply(c, "eccentricity_xld"), [1, 1, 0])
    assert _apply(c, "moments_xld") == 0
    assert {event["name"] for event in events_since(before) if "zero area" in event["error"]} == {
        "eccentricity_xld", "moments_xld",
    }


def test_hull_preserves_extreme_points(backend):
    corners = [(10, 12), (10, 42), (22, 42), (22, 12)]
    c = _contour(np.array(corners[:2] + [(19, 24)] + corners[2:], dtype=float))
    got = fs.apply(c, "shape_trans_xld", on_error="raise")
    assert got["shape"] == c["shape"]
    assert len(got["cs"]) == 1 and len(got["cs"][0]) == 4
    assert {tuple(p) for p in got["cs"][0]} == set(corners)


def test_own_hull_retains_a_nearly_collinear_extreme_in_order(monkeypatch):
    monkeypatch.setattr(backends_auto, "_HAS_CV", False)
    # The tiny turn is positive and must survive the hull filter.
    # 丸め誤差に近い左旋回でも凸包の頂点に残る。
    tip = (1 - 2**-52, 1)
    points = np.array([(3, 0), (2, 2), (0, 0), tip, (1.5, 1), (0, 0), tip])
    got = fs.apply(_contour(points), "shape_trans_xld", on_error="raise")
    np.testing.assert_array_equal(got["cs"][0], [(0, 0), tip, (2, 2), (3, 0)])


def test_collinear_ellipse_is_rejected(backend):
    t = np.arange(7, dtype=float)
    with pytest.raises(ValueError, match="collinear"):
        _apply(_contour(np.column_stack((t, 2 * t))), "elliptic_axis_xld")


def test_own_rectangularity_of_a_line_warns_and_returns_zero(monkeypatch):
    monkeypatch.setattr(backends_auto, "_HAS_CV", False)
    t = np.arange(7, dtype=float)
    line = _contour(np.column_stack((np.full_like(t, 3), t)))
    with pytest.warns(FullseyeFallbackWarning, match="zero area"):
        assert float(_apply(line, "rectangularity_xld")) == 0.0


@pytest.mark.parametrize("points,score,reason", [
    ([(3, 5), (9, 8), (9, 8 + 1/64), (3, 5 + 1/64), (3, 5)], 0.0, "pixel centres"),
    ([(3, 5), (3, 12), (5, 12), (5, 5), (3, 5)], 1.0, "3 pixels wide"),
])
def test_rectangularity_explains_raster_limits(backend, points, score, reason):
    before = mark()
    assert _apply(_contour(np.array(points, dtype=float)), "rectangularity_xld") == score
    notices = [event["notice"]["en"] for event in events_since(before)
               if event["name"] == "rectangularity_xld" and event["source"] == "measurement"]
    assert len(notices) == 1
    assert reason in notices[0]
    assert "polygon area divided by the area of its minimum-area enclosing rectangle" in notices[0]


@pytest.mark.parametrize("offset", [0, 2**56 + 7])
def test_own_rotated_thin_ellipse_and_polygon_covariance(monkeypatch, offset):
    monkeypatch.setattr(backends_auto, "_HAS_CV", False)
    a, b = 2**36, 2
    # These vertices lie on the same ellipse and form an affine image of
    # a symmetric polygon. / 同一楕円上の点で、対称な多角形をアフィン変換する。
    phase = [(5, 0), (4, 3), (0, 5), (-4, 3), (-5, 0), (-4, -3), (0, -5), (4, -3)]
    points = np.array([(-4 * a * u + 3 * b * v, 3 * a * u + 4 * b * v) for u, v in phase])
    contour = _contour(points + offset)
    phi = np.arctan2(4, 3)
    np.testing.assert_allclose(_apply(contour, "elliptic_axis_xld"), [25 * a, 25 * b, phi], rtol=1e-12)
    assert float(_apply(contour, "orientation_xld")) == pytest.approx(phi / np.pi, abs=1e-14)
    # For the polygon with unit scales the diagonal central moments are 247/42 and 223/42.
    # 伸縮前の多角形の二次中心モーメントから細長さを求める。
    assert _apply(contour, "eccentricity_xld")[0] == pytest.approx(a / b * np.sqrt(247 / 223), rel=1e-12)


def test_own_hull_preserves_far_integer_vertices(monkeypatch):
    monkeypatch.setattr(backends_auto, "_HAS_CV", False)
    corners = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], dtype=np.int64) + 2**56
    result = fs.apply(_contour(corners[[0, 2, 1, 3, 0]]), "shape_trans_xld", on_error="raise")
    np.testing.assert_array_equal(result["cs"][0], corners[[0, 3, 2, 1]])


def test_own_rectangularity_fills_both_bowtie_lobes(monkeypatch):
    monkeypatch.setattr(backends_auto, "_HAS_CV", False)
    contour = _contour(np.array([(2, 2), (12, 16), (12, 2), (2, 16), (2, 2)]))
    # An exact scanline count gives 87 filled pixels, 143 rectangle pixels,
    # and 79 shared pixels. / 走査線で塗りつぶしと矩形の共通画素を数える。
    assert float(_apply(contour, "rectangularity_xld")) == pytest.approx((2 * 79 - 87) / 143)


def test_own_projective_half_and_either_side(monkeypatch):
    monkeypatch.setattr(backends_auto, "_HAS_CV", False)
    x = np.broadcast_to(np.arange(7) > 3.5, (9, 7)).astype(float)
    a = (0.125 - 0.06) / 0.12
    before, after = a - 3 * np.spacing(a), a + 3 * np.spacing(a)
    # At column 3 the analytic pullback is 3.5 exactly. / 列 3 の逆写像は厳密に 3.5。
    assert [_apply(x, "projective_trans_region", t, 0)[3, 3] for t in (before, a, after)] == [0, 0, 1]
    assert [_apply(1 - x, "projective_trans_region", t, 0)[3, 3] for t in (before, a, after)] == [1, 0, 0]


def test_own_inverse_polar_cardinal_half_is_background(monkeypatch):
    monkeypatch.setattr(backends_auto, "_HAS_CV", False)
    polar = np.zeros((26, 7))
    polar[7] = 1
    # Down from the pole the angle row is 26/4 = 6.5. / 真下の角度行は 6.5。
    assert _apply(polar, "polar_trans_region_inv")[13, 3] == 0
    assert _apply(1 - polar, "polar_trans_region_inv")[13, 3] == 0


def test_own_projective_one_column_with_long_axis(monkeypatch):
    monkeypatch.setattr(backends_auto, "_HAS_CV", False)
    h = 524289
    image = np.linspace(0, 1, h)[:, None]
    rows = np.arange(h) / h
    # The left input/output edges are collinear at b=0.
    # b=0 では入力と出力の左辺が同じ直線上にある。
    d = 0.125
    source = (rows - d) / (1 - 2 * d) * h
    reflected = np.clip(np.where(source < 0, -source - 1, np.minimum(source, 2 * h - 1 - source)), 0, h - 1)
    np.testing.assert_allclose(_apply(image, "projective_trans_image", (d - .06) / .12, 0)[:, 0],
                               reflected / (h - 1), atol=1e-12, rtol=0)


@pytest.mark.parametrize("name", ["projective_trans_image", "projective_trans_image_size", "projective_trans_region"])
def test_projective_ramp_and_mask(backend, name):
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
        np.testing.assert_allclose(got, truth, rtol=0, atol=1e-12 if backend == "own" else 3e-4)


@pytest.mark.parametrize("name", ["polar_trans_image", "polar_trans_image_ext"])
def test_forward_polar_clockwise_ramp(backend, name):
    h, w = 48, 63
    rows = np.arange(h, dtype=float)
    image = np.tile((rows / (h - 1))[:, None], (1, w))
    theta = rows[:, None] * (2 * np.pi / h)
    radii = np.arange(w) * (h / (2 * w))
    truth = np.clip(0.5 + np.sin(theta) * radii / (h - 1), 0, 1)
    np.testing.assert_allclose(_apply(image, name), truth, rtol=0,
                               atol=1e-12 if backend == "own" else 4e-4)


def test_inverse_polar_angle_seam_radius_and_region(backend):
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
                               atol=1e-12 if backend == "own" else 1e-3)
    polar_region = np.tile((cols < 36).astype(float), (n, 1))
    got = _apply(polar_region, "polar_trans_region_inv")
    np.testing.assert_array_equal(got, radii < 35.5 / 2)
