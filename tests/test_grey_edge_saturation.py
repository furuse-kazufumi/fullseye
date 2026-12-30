"""灰色値・連結・境界の契約。 / Grey levels, connectivity and border contracts."""
import warnings

import numpy as np
import pytest

import fullseye as fs
import image_gray
import imgio
from backend_safe import FullseyeFallbackWarning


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
    from backend_safe import _has_corner_contact, _check_component_count, events_since, mark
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
        checkpoint = mark()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FullseyeFallbackWarning)
            _check_component_count(mask, n4, 4, "count_obj")
        events = events_since(checkpoint)
        assert len(events) == (n4 != n8)
        if events:
            assert events[0]["notice"]["en"].startswith(
                f"count_obj: 4-connected count is {n4}, 8-connected count is {n8}."
            )


def test_mcp_count_checks_connectivity():
    from fullseye.mcp.server import _run_op
    from api import find_op

    with pytest.warns(FullseyeFallbackWarning, match="4-connected.*4.*8-connected.*1"):
        value, events, error = _run_op(np.eye(4), find_op("count_obj"), .5, .5, False)
    assert error is None and value == 1
    assert len(events) == 1
    assert events[0]["notice"]["en"].startswith("count_obj: 4-connected count is 4, 8-connected count is 1.")


def test_mcp_pipeline_keeps_the_connectivity_notice():
    from fullseye.mcp import Catalog, call_tool
    from fullseye.mcp.handles import HandleStore

    store = HandleStore(roots=[], max_bytes=1_000_000, thumb_dir=None)
    handle = store.put(np.eye(4), data_kind="region", provenance=[])["handle"]
    result = call_tool("fullseye_pipeline", {
        "handle": handle, "stages": [{"op": "count_obj"}], "vision": "none",
    }, Catalog.load(), store)
    assert not result.get("isError"), result
    payload = result["structuredContent"]
    assert payload["value"] == 1
    notices = payload["stages"][0]["degraded"]
    assert len(notices) == 1
    assert notices[0]["notice"]["en"].startswith("count_obj: 4-connected count is 4, 8-connected count is 1.")


def test_connection_check_preserves_selected_neighborhood():
    from fslib import Region, connection, connection_opts

    reg = Region(np.eye(4, dtype=bool))
    with pytest.warns(FullseyeFallbackWarning, match="4-connected.*4.*8-connected.*1"):
        assert len(connection(reg, check_connectivity=True).ids) == 1
    with pytest.warns(FullseyeFallbackWarning, match="4-connected.*4.*8-connected.*1"):
        assert len(connection_opts(reg, neighborhood=4, check_connectivity=True).ids) == 4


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
