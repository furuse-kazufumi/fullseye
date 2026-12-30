# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Image export preserves data and explains display conversions / 保存時の値保持と表示変換の通知。"""

import warnings

import numpy as np
import pytest

import fullseye as fs
import imgio


@pytest.mark.parametrize("depth", [None, 16])
@pytest.mark.parametrize("value", [-0.001, 1.001, np.nan])
def test_warn_on_every_false_colour_save(tmp_path, depth, value):
    pytest.importorskip("cv2")
    path = tmp_path / "image.png"
    image = np.linspace(.4, .6, 16).reshape(4, 4)
    image[0, 0] = value
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("default", UserWarning)
        for _ in range(2):
            fs.write_image(path, image, depth=depth)
    assert len(seen) == 2
    message = str(seen[0].message)
    assert "1 pixel" in message and "finite range" in message
    assert "false colour" in message and "np.clip" in message
    assert imgio._read_pixels(path).shape == (4, 4, 3)


@pytest.mark.parametrize("save", [fs.write_image, imgio.save])
@pytest.mark.parametrize("extension", ["tif", "pfm"])
@pytest.mark.parametrize("channels", [None, 3])
def test_float_data_is_stored_as_samples(tmp_path, save, extension, channels):
    pytest.importorskip("cv2")
    path = tmp_path / f"image.{extension}"
    image = np.array([[1.001, -.001, np.nan], [np.inf, -np.inf, .6]], dtype=np.float32)
    if channels:
        image = np.stack([image, image[::-1], image[:, ::-1]], axis=-1)
    save(path, image, depth="float")
    stored = imgio._read_pixels(path)
    assert stored.dtype == np.float32
    np.testing.assert_array_equal(stored, image)


@pytest.mark.parametrize("dtype", [np.float16, np.float32])
def test_rounding_overshoot_stays_grey(tmp_path, dtype):
    pytest.importorskip("cv2")
    path = tmp_path / "image.png"
    top = np.nextafter(dtype(1), dtype(2))
    image = np.array([[.4, top], [.6, 0]], dtype=dtype)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        imgio.save(path, image)
    assert not seen
    np.testing.assert_array_equal(imgio._read_pixels(path), [[102, 255], [153, 0]])


@pytest.mark.parametrize("channels", [3, 4])
def test_colour_clipping_notice_counts_pixels(tmp_path, channels):
    pytest.importorskip("cv2")
    path = tmp_path / "image.png"
    image = np.full((2, 2, channels), .6)
    image[0, 0, :2] = [1.001, 1.8]
    image[1, 1, 0] = -.001
    with pytest.warns(UserWarning, match=r"2 pixels.*finite range \[-0.001, 1.8\].*clipped"):
        imgio.save(path, image, depth=16)
    output = imgio._read_pixels(path)
    assert output.shape == image.shape
    assert list(output[0, 0, :2]) == [65535, 65535]
    assert output[1, 1, 0] == 0


def test_float64_uses_legacy_tolerance(tmp_path):
    pytest.importorskip("cv2")
    path = tmp_path / "image.png"
    image = np.array([[.5, 1 + .5e-9]])
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always", imgio.ImageSaveWarning)
        fs.write_image(path, image)
    assert not seen
    assert imgio._read_pixels(path).shape == (1, 2)
    image[0, 1] = 1 + 2e-9
    with pytest.warns(imgio.ImageSaveWarning, match="false colour"):
        fs.write_image(path, image)
    assert imgio._read_pixels(path).shape == (1, 2, 3)


def test_studio_result_save_explains_false_colour(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    qt = pytest.importorskip("PySide6.QtWidgets")
    import studio

    app = qt.QApplication.instance() or qt.QApplication([])
    output = tmp_path / "result.png"
    monkeypatch.setattr(qt.QFileDialog, "getSaveFileName", lambda *args: (str(output), ""))
    win, _ = studio.build_window()
    try:
        win._state["raw"] = np.array([[.4, .5], [.6, 1.001]])
        messages = []
        for _ in range(2):                             # the banner on the picture tells it at every save, with nothing to close
            win._actions["save_result"].trigger()
            shown = [b for b in win.findChildren(qt.QLabel, "view_notice") if not b.isHidden() and "false colour" in b.text()]
            assert len(shown) == 1
            messages.append(shown[0].text())
            shown[0].hide()
        assert messages[0] == messages[1]
        assert "1 pixel" in messages[0] and "false colour" in messages[0] and "np.clip" in messages[0]
        assert imgio._read_pixels(output).shape == (2, 2, 3)
    finally:
        win.close_guard = lambda: True
        win.quiesce()
        win.close()
