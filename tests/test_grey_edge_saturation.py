"""灰色値・連結・境界の契約。 / Grey levels, connectivity and border contracts."""
import warnings

import numpy as np
import pytest

import fullseye as fs
import image_gray
import imgio
import backend_safe
from backend_safe import FullseyeFallbackWarning


@pytest.fixture(autouse=True)
def _fresh_picture_warnings(monkeypatch):
    from fullseye import misfit

    monkeypatch.setattr(misfit, "_PICTURES", {})


@pytest.mark.parametrize("full_scale", [1023, 4095, 16383, 65535])
def test_measurements_report_saturated_part(full_scale):
    image = np.array([[full_scale, full_scale, 3], [0, 0, 0]], dtype=np.uint16)
    region = np.array([[True, True, True], [False, False, False]])
    options = {} if full_scale == 65535 else {"full_scale": full_scale}
    with pytest.warns(FullseyeFallbackWarning, match="clipped.*lower bound"):
        assert image_gray.gray_features(image, region, **options)["mean"] == (2 * full_scale + 3) / 3
    with pytest.warns(FullseyeFallbackWarning, match="clipped.*lower bound"):
        assert image_gray.area_center_gray(image, region, **options)["area"] == 2 * full_scale + 3


def test_out_of_range_level_warns_and_keeps_the_reading():
    with pytest.warns(FullseyeFallbackWarning, match="exceed.*1023"):
        assert image_gray.gray_features([[1024, 0]], full_scale=1023)["mean"] == 512.0
    with pytest.raises(ValueError, match="full_scale"):
        image_gray.gray_features([[3]], full_scale=np.nan)


@pytest.mark.parametrize("name", ["count_obj", "blob_count", "connect_and_holes", "cv_cc_count"])
def test_count_reports_both_connectivities_once(name):
    if name == "cv_cc_count":
        pytest.importorskip("cv2")
    mask = np.eye(4)
    with warnings.catch_warnings():
        warnings.simplefilter("error", FullseyeFallbackWarning)
        assert fs.apply(mask, name) == 1
    with pytest.warns(FullseyeFallbackWarning, match="4-connected.*4.*8-connected.*1") as notes:
        assert fs.apply(mask, name, check_connectivity=True) == 1
    assert len(notes) == 1


def test_corner_contacts_do_not_split_an_already_connected_part():
    from backend_safe import _has_corner_contact, _check_component_count, advice_mark, advice_since
    from scipy.ndimage import generate_binary_structure, label

    rng = np.random.default_rng(56)
    masks = [np.array([[1, 1, 1], [1, 0, 1], [0, 1, 1]], bool)]
    across_byte = np.zeros((2, 9), bool)
    across_byte[0, 7] = across_byte[1, 8] = True
    across_strip = np.zeros((18, 2), bool)
    across_strip[15, 1] = across_strip[16, 0] = True
    masks.extend((across_byte, across_byte[::-1], across_strip, np.ones((2, 1), bool)))
    assert _has_corner_contact(across_strip)
    assert not _has_corner_contact(np.ones((32, 32), bool))
    masks += [rng.random((31, 47)) < p for p in (0.15, 0.5, 0.85)]
    for mask in masks:
        n4, n8 = [label(mask, generate_binary_structure(2, c))[1] for c in (1, 2)]
        checkpoint = advice_mark()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FullseyeFallbackWarning)
            _check_component_count(mask, n4, 4, "count_obj")
        events = advice_since(checkpoint)
        assert len(events) == (n4 != n8)
        if events:
            assert events[0]["notice"]["en"].startswith(
                f"count_obj: 4-connected count is {n4}, 8-connected count is {n8}."
            )


def test_mcp_count_checks_connectivity():
    from fullseye.mcp.server import _run_op
    from api import find_op

    mark = backend_safe.advice_mark()
    with pytest.warns(FullseyeFallbackWarning, match="4-connected.*4.*8-connected.*1"):
        value, events, error = _run_op(np.eye(4), find_op("count_obj"), .5, .5, False,
                                       options={"check_connectivity": True})
    assert error is None and value == 1 and events == []
    events = backend_safe.advice_since(mark)
    assert len(events) == 1
    assert events[0]["notice"]["en"].startswith("count_obj: 4-connected count is 4, 8-connected count is 1.")


def test_mcp_pipeline_keeps_the_connectivity_notice():
    from fullseye.mcp import Catalog, call_tool
    from fullseye.mcp.handles import HandleStore

    store = HandleStore(roots=[], max_bytes=1_000_000, thumb_dir=None)
    mask = np.kron(np.eye(2), np.ones((5, 5)))
    handle = store.put(mask, data_kind="region", provenance=[])["handle"]
    result = call_tool("fullseye_pipeline", {
        "handle": handle, "stages": [{"op": "count_obj"}], "vision": "none",
    }, Catalog.load(), store)
    assert not result.get("isError"), result
    payload = result["structuredContent"]
    assert payload["value"] == 1
    assert payload["stages"][0]["degraded"] == [] and not payload["stages"][0].get("escalate")
    notices = payload["stages"][0]["advice"]
    assert len(notices) == 1
    assert notices[0]["notice"]["en"].startswith("count_obj: 4-connected count is 2, 8-connected count is 1.")


def test_connection_check_preserves_selected_neighborhood():
    from fslib import Region, connection, connection_opts, connection_opts

    reg = Region(np.eye(4, dtype=bool))
    mark = backend_safe.advice_mark()
    with pytest.warns(FullseyeFallbackWarning, match="4-connected.*4.*8-connected.*1") as notices:
        assert len(connection_opts(reg, check_connectivity=True).ids) == 1
        assert len(connection_opts(reg, neighborhood=4, check_connectivity=True).ids) == 4
    assert len(notices) == 1
    assert len(backend_safe.advice_since(mark)) == 2


@pytest.mark.parametrize("op", [image_gray.gray_features, image_gray.area_center_gray])
@pytest.mark.parametrize("pictures", [5, 1000])
def test_picture_warning_budget_and_complete_notices(op, pictures):
    backend_safe.clear_fallbacks(reset_warnings=True)
    image = np.full((32, 64), 8, dtype=np.uint8)
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("default", FullseyeFallbackWarning)
        for i in range(pictures):
            share = 41 if pictures == 5 else 41 + i
            image.flat[:share] = 255
            image.flat[-1] = i % 250
            mark = backend_safe.advice_mark()
            op(image)
            [event] = backend_safe.advice_since(mark)
            assert f"{share} of {image.size} selected pixels (2% or more)" in event["notice"]["en"]
            assert "真値の下限" in event["notice"]["ja"]
            assert len(notes) == min(i + 1, 4)
    messages = [str(note.message) for note in notes]
    assert all("lower bound" in message for message in messages[:3])
    assert "more pictures of this kind follow" in messages[3]
    assert backend_safe.fallback_counts() == {} and backend_safe.fallbacks() == []
    if pictures == 5:
        assert len(set(messages[:3])) == 1


def test_picture_warning_uses_content_across_calls_and_keeps_kinds_separate():
    image = np.full((2, 2), 7)
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always", FullseyeFallbackWarning)
        for _ in range(100):
            fs.area_center_gray(image.copy(), full_scale=7)
        assert len(notes) == 1
        for value in (8, 9, 10, 11, 12):
            image[0, 0] = value
            fs.area_center_gray(image, full_scale=7)
    # a picture with both kinds gives one warning that says both / 両方に当たる絵の警告は 1 つにまとまる
    assert sum("lower bound" in str(note.message) for note in notes) == 4
    assert sum("exceed the declared" in str(note.message) for note in notes) == 3
    assert sum("more pictures" in str(note.message) for note in notes) == 1
    assert str(notes[-1].message).startswith("fullseye: area_center_gray (above full scale)")


def test_object_table_keeps_notice_after_the_python_warning_budget():
    labels = np.ones((2, 2), dtype=int)
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("default", FullseyeFallbackWarning)
        for i in range(5):
            image = np.array([[255, i], [1, 2]], dtype=np.uint8)
            table = fs.object_table(labels, image, "gray")
            np.testing.assert_array_equal(table["mean_gray"], [(258 + i) / 4])
            assert "lower bounds" in " ".join(table["notes"])
            assert len(notes) == min(i + 1, 4)
    assert "more pictures of this kind follow" in str(notes[-1].message)


@pytest.mark.parametrize("share, bias", [(1, -.0025), (2, -.005), (5, -.0125)])
def test_saturation_threshold_follows_synthetic_mean_bias(share, bias):
    ideal = np.full((10, 10), 0.5)
    ideal.flat[:share] = 1.25
    measured = np.minimum(ideal, 1.0)
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always", FullseyeFallbackWarning)
        mean = image_gray.gray_features(measured, full_scale=1.0)["mean"]
        total = image_gray.area_center_gray(measured, full_scale=1.0)["area"]
    assert mean - ideal.mean() == pytest.approx(bias)
    assert total == measured.sum()
    assert ["lower bound" in str(note.message) for note in notices] == ([True, True] if share >= 2 else [])


@pytest.mark.parametrize(("method", "weights", "expected"), [
    ("bt601", None, [0.299, 0.587, 0.114]),
    ("bt709", None, [0.2126, 0.7152, 0.0722]),
    ("mean", None, [1 / 3] * 3),
    ("custom", [0.5, 0.25, 0.25], [0.5, 0.25, 0.25]),
])
def test_grey_formula_at_public_entry_points(tmp_path, method, weights, expected):
    rgb = np.eye(3)[None, :, :]
    opts = {"method": method, "weights": weights}
    np.testing.assert_array_equal(imgio.ensure_gray(rgb, **opts), [expected])
    np.testing.assert_array_equal(fs.apply(rgb, "rgb1_to_gray", **opts), [expected])
    np.testing.assert_array_equal(fs.apply(rgb, "rgb3_to_gray", **opts), [expected])
    path = tmp_path / "primaries.png"
    imgio.save(path, rgb)
    np.testing.assert_array_equal(fs.read_image(path, **opts), [expected])


@pytest.mark.parametrize("weights", [np.array([1 + 2j, 0, 0]), [1 + 0j, 0, 0]])
def test_grey_rejects_complex_coefficients(tmp_path, weights):
    rgb = np.array([[[.25, .5, .75]]])
    path = tmp_path / "rgb.png"
    imgio.save(path, rgb)
    for convert in (lambda: imgio.ensure_gray(rgb, weights=weights),
                    lambda: fs.read_image(path, weights=weights),
                    lambda: fs.apply(rgb, "rgb1_to_gray", weights=weights),
                    lambda: fs.apply(rgb, "rgb3_to_gray", weights=weights)):
        with pytest.raises(ValueError, match="three real"):
            convert()


def test_png_keeps_decoder_rounding_and_explicit_formula_matches(tmp_path, monkeypatch):
    cv2 = pytest.importorskip("cv2")
    from PIL import Image

    path = tmp_path / "rounding.png"
    Image.fromarray(np.array([[[0, 1, 0], [255, 0, 0]]], dtype=np.uint8)).save(path)
    monkeypatch.setattr(imgio, "_cv2", lambda: cv2)
    cv = fs.read_image(path)
    explicit = fs.read_image(path, method="bt601")
    monkeypatch.setattr(imgio, "_cv2", lambda: None)
    pil = fs.read_image(path)
    np.testing.assert_array_equal(cv, [[0, 76 / 255]])
    np.testing.assert_array_equal(pil, [[1 / 255, 76 / 255]])
    np.testing.assert_array_equal(explicit, fs.read_image(path, method="bt601"))


def test_jpeg_grey_uses_y_or_clipped_rgb(tmp_path, monkeypatch):
    cv2 = pytest.importorskip("cv2")
    from PIL import Image

    src = np.random.default_rng(23).integers(0, 256, size=(256, 256, 3), dtype=np.uint8)
    path = tmp_path / "colours.jpg"
    Image.fromarray(src).save(path)
    monkeypatch.setattr(imgio, "_cv2", lambda: cv2)
    cv = fs.read_image(path)
    cv_explicit = fs.read_image(path, method="bt601")
    monkeypatch.setattr(imgio, "_cv2", lambda: None)
    plain = fs.read_image(path)
    with Image.open(path) as jpeg:
        jpeg.draft("L", jpeg.size)
        np.testing.assert_array_equal(cv, np.asarray(jpeg, float) / 255)
    with Image.open(path) as jpeg:
        np.testing.assert_array_equal(plain, np.asarray(jpeg.convert("L"), float) / 255)
    assert np.max(np.abs(cv - plain)) > 1 / 255
    np.testing.assert_array_equal(cv_explicit, fs.read_image(path, method="bt601"))


@pytest.mark.parametrize(("border", "edge"), [
    ("constant", 6 / 5), ("nearest", 8 / 5), ("reflect", 9 / 5), ("mirror", 11 / 5),
])
def test_smoothing_border_uses_the_named_samples(border, edge):
    image = np.tile(np.arange(1, 6) / 5, (5, 1))
    result = fs.apply(image, "mean_image", a=0.3, border=border)
    assert result[2, 0] == pytest.approx(edge / 5)


def test_cv_gaussian_borders_match_opencv_and_wrap_names_the_alternative():
    cv2 = pytest.importorskip("cv2")
    image = np.arange(1, 26, dtype=float).reshape(5, 5) / 25
    for border, mode in (("constant", cv2.BORDER_CONSTANT), ("nearest", cv2.BORDER_REPLICATE),
                         ("reflect", cv2.BORDER_REFLECT), ("mirror", cv2.BORDER_REFLECT_101)):
        expect = cv2.GaussianBlur(image, (0, 0), .3 + 2.7 * .5, borderType=mode)
        np.testing.assert_array_equal(fs.apply(image, "cv_gaussian", border=border), expect)
    np.testing.assert_array_equal(fs.apply(image, "cv_gaussian"), expect)
    for run in (lambda: fs.apply(image, "cv_gaussian", border="wrap"),
                lambda: fs.find_op("cv_gaussian").fn(image, .5, .5, border="wrap")):
        with pytest.raises(ValueError, match="constant, mirror, nearest, reflect.*use gaussian"):
            run()


def test_convol_image_apply_uses_reflected_correlation():
    from scipy.ndimage import correlate

    image = np.arange(1, 13, dtype=float).reshape(3, 4) / 12
    kernel = np.array([[0, 0, 1]])
    expected = correlate(image, kernel / (1 + 1e-8), mode="reflect")
    np.testing.assert_array_equal(fs.apply([image, kernel], "convol_image"), expected)
    assert expected[0, 0] > image[0, 0]


def test_mean_box_wh_running_sum_can_spread_nan_beyond_the_window():
    from ops import _mean_box_wh

    image = np.ones((2, 5))
    image[0, 0] = np.nan
    assert np.isnan(_mean_box_wh(image, .2, .2)).all()
    with pytest.raises(ValueError, match="input contains NaN"):
        fs.apply(image, "mean_box_wh", a=.2, b=.2)
    mark = backend_safe.mark()
    np.testing.assert_array_equal(fs.apply(image, "mean_box_wh", a=.2, b=.2, allow_nonfinite=True),
                                  np.nan_to_num(image))
    [event] = backend_safe.events_since(mark)
    assert "non_finite_output: 10 of 10 values" in event["error"]


def test_upgrade_checker_flags_implicit_grey_conversion():
    from fullseye.upgrade_check import _python_findings

    findings, _ = _python_findings(
        "from fullseye import read_image\nread_image('a.png')\n"
        "read_image('a.png', 'color')\nread_image('a.png', method='bt601')\n"
        "read_image('a.jpg', 'region')\nread_image('a.jpeg', method='bt601')\n",
        "read.py",
    )
    assert sorted((row.change, row.line) for row in findings) == [
        ("read_image_grey_rounding", 2), ("read_image_grey_rounding", 5)]


def test_grey_notices_are_warnings_only():
    """No ledger row, no refusal by strict calls, one warning per call. / 台帳に入らず、strict でも断らず、1 回の呼び出しで 1 回。"""
    clipped = np.array([[255, 255], [1, 2]], np.uint8)
    over = np.array([[9.0, 7.0], [7.0, 1.0]])
    calls = [
        lambda: fs.gray_features(clipped), lambda: fs.area_center_gray(clipped), lambda: fs.gray_features(over, full_scale=7),
        lambda: fs.object_table(np.ones((2, 2), int), over, "gray", full_scale=7),
        lambda: fs.apply(clipped, "gray_features", on_error="raise"),
        lambda: fs.apply(np.eye(3), "count_obj", check_connectivity=True, on_error="raise"),
        lambda: fs.apply(np.eye(5), "blob_count", check_connectivity=True, on_error="raise"),
    ]
    for i, call in enumerate(calls):
        backend_safe.clear_fallbacks(reset_warnings=True)
        with warnings.catch_warnings(record=True) as told:
            warnings.simplefilter("always")
            assert call() is not None
        assert (i, len(told), backend_safe.fallbacks()) == (i, 1, [])
