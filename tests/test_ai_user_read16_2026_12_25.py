# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A 16-bit picture is read alike with OpenCV and without it (the default installation has only Pillow)."""
from __future__ import annotations

import numpy as np
import pytest

import fullseye
import imgio

Image = pytest.importorskip("PIL.Image")

SAMPLES = (np.linspace(0, 4000, 100)[None, :] * np.ones((80, 1))).astype(np.uint16)      # 12-bit data of a camera


@pytest.fixture(params=["png", "tif"])
def path(request, tmp_path):
    path = tmp_path / ("grey16." + request.param)
    Image.fromarray(SAMPLES).save(path)
    return str(path)


@pytest.mark.parametrize("codec", ["pillow", "installed"])
def test_a_16_bit_picture_keeps_its_values_at_every_entrance(path, codec, monkeypatch):
    if codec == "pillow":
        monkeypatch.setattr(imgio, "_cv2", lambda: None)
    truth = SAMPLES / 65535.0
    with open(path, "rb") as file:
        data = file.read()
    for grey in (imgio.load(path), fullseye.read_image(path), imgio._load_bytes(data), imgio._load_via_fallback(path, False)):
        assert np.allclose(grey, truth, atol=1e-9)
    assert np.allclose(imgio.load(path, color=True), truth[:, :, None], atol=1e-9)


def test_8_bit_pictures_are_read_as_before(tmp_path, monkeypatch):
    monkeypatch.setattr(imgio, "_cv2", lambda: None)
    rgb = np.random.default_rng(0).integers(0, 256, (40, 50, 3), dtype=np.uint8)
    for name, array in (("grey.png", rgb[..., 0]), ("rgb.png", rgb)):
        Image.fromarray(array).save(tmp_path / name)
        with Image.open(tmp_path / name) as im:
            assert np.array_equal(imgio.load(str(tmp_path / name)), np.asarray(im.convert("L"), np.float64) / 255.0)
            assert np.array_equal(imgio.load(str(tmp_path / name), color=True), np.asarray(im.convert("RGB"), np.float64) / 255.0)
