"""Ground truth for optional-backend operators. / 任意依存の演算を解析解と照合する。"""

import math

import numpy as np
import pytest

import backends_auto
import backends_color
import fullseye as fs
from backend_safe import MissingDependencyError, events_since, mark


@pytest.fixture(params=["own", "opencv"])
def backend(request, monkeypatch):
    if request.param == "own":
        monkeypatch.setattr(backends_auto, "_HAS_CV", False)
        monkeypatch.setattr(backends_auto, "_HAS_SK", False)
        monkeypatch.setattr(backends_color, "_HAS_CV", False)
    else:
        pytest.importorskip("cv2")
    return request.param


def test_convexity_of_concave_polygon(backend):
    points = np.array([[0, 0], [0, 6], [2, 6], [2, 2], [5, 2], [5, 0]])
    contour = {"shape": (8, 8), "cs": [points[::-1] + 10**12]}
    if backend == "own":
        with pytest.raises(MissingDependencyError, match="opencv-python"):
            fs.apply(contour, "convexity_xld", on_error="raise")
        return
    # L shape area 18, hull cuts off a triangle of area 6. / L 字の面積は 18、凸包は 24。
    assert fs.apply(contour, "convexity_xld", on_error="raise") == 18 / 24
    line = {"shape": (8, 8), "cs": [np.array([[0, 0], [1, 2], [2, 4]])]}
    before = mark()
    assert fs.apply(line, "convexity_xld", on_error="raise") == 0
    assert any(event["source"] == "measurement" and "zero area" in event["error"]
               for event in events_since(before))


def test_bilateral_and_compatibility_guided_filter(backend):
    image = np.full((11, 13), 0.25)
    image[:, 6:] = 0.75
    a, b = 0.35, 0.65
    ss, sr = 1 + 3 * a, 0.05 + 0.4 * b
    w1, w2 = math.exp(-1 / (2 * ss**2)), math.exp(-2 / ss**2)
    wr = math.exp(-0.25 / (2 * sr**2))
    across = wr * (w1 + 2 * w1**2 + w2)
    same = 1 + 3 * w1 + 3 * w2 + 2 * w1**2
    delta = 0.5 * across / (same + across)
    out = fs.apply(image, "bilateral_filter", a, b, on_error="raise")
    np.testing.assert_array_equal(out, fs.apply(image, "guided_filter", a, b, on_error="raise"))
    np.testing.assert_allclose(out[:, 5], 0.25 + delta, atol=1e-6, rtol=0)
    np.testing.assert_allclose(out[:, 6], 0.75 - delta, atol=1e-6, rtol=0)
    np.testing.assert_allclose(out[:, 0], 0.25, atol=1e-6, rtol=0)


def test_hough_line_raster_at_zero_and_negative_normal(backend):
    if backend == "opencv":
        pytest.importorskip("skimage")
    h, w = 97, 180
    image = np.broadcast_to(np.arange(w) >= 40, (h, w)).astype(float)
    if backend == "own":
        with pytest.raises(MissingDependencyError, match="scikit-image"):
            fs.apply(image, "hough_line_trans", on_error="fallback")
        return
    out = fs.apply(image, "hough_line_trans", on_error="raise")
    # At theta=0, the two Sobel edges vote at rho=39 and 40. At
    # theta=-pi/2, each image row casts exactly two votes at -row.
    # θ=0 では各エッジ列に h 票、θ=-π/2 では負の行座標に 2 票。
    radius = math.ceil(math.hypot(h, w))
    rho = (np.arange(h) + 0.5) * ((2 * radius + 1) / h) - 0.5 - radius
    vertical = np.interp(rho, [38, 39, 40, 41], [0, 1, 1, 0], left=0, right=0)
    horizontal = np.interp(rho, [-h, -h + 1, 0, 1], [0, 2 / h, 2 / h, 0], left=0, right=0)
    np.testing.assert_allclose(out[:, w // 2], vertical, atol=1e-12, rtol=0)
    np.testing.assert_allclose(out[:, 0], horizontal, atol=1e-12, rtol=0)
    np.testing.assert_array_equal(fs.apply(np.zeros_like(image), "hough_line_trans", on_error="raise"), 0)


@pytest.mark.parametrize("phase,pattern", [(0, "BGGR"), (1, "GBRG"), (2, "RGGB"), (3, "GRBG")])
def test_bayer_demosaics_affine_rgb_planes(backend, phase, pattern):
    row, col = np.indices((9, 12))
    truth = np.stack((125 + row, 55 + col, 15 + row + col), axis=-1)
    raw = np.empty(row.shape)
    for i, channel in enumerate(pattern):
        part = np.s_[i // 2::2, i % 2::2]
        raw[part] = truth[part][..., "RGB".index(channel)]
    a = (phase + 0.5) / 4
    # Recover byte samples, including the copied border. / 8 bit の標本と外周の複製を確認。
    demosaiced = fs.apply(raw / 255, "cfa_to_rgb", a=a, on_error="raise")
    expected = np.pad(truth[1:-1, 1:-1], ((1, 1), (1, 1), (0, 0)), mode="edge")
    np.testing.assert_array_equal(demosaiced, expected / 255)
    np.testing.assert_array_equal(fs.apply(raw[:2] / 255, "cfa_to_rgb", a=a, on_error="raise"), 0)


def test_hough_line_requires_scikit_image_with_opencv(monkeypatch):
    pytest.importorskip("cv2")
    monkeypatch.setattr(backends_auto, "_HAS_SK", False)
    with pytest.raises(MissingDependencyError, match="scikit-image"):
        fs.apply(np.eye(9, 13), "hough_line_trans", on_error="raise")
