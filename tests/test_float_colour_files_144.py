"""Colour PFM and float TIFF: the same picture with and without OpenCV, grey when grey is asked for."""
from __future__ import annotations

import os
import subprocess
import sys

import numpy as np
import pytest

import fullseye
import imgio
import raster

GREY = 0.299 * 0.9 + 0.587 * 0.5 + 0.114 * 0.1
RGB = np.array([0.9, 0.5, 0.1], np.float32)


@pytest.fixture(params=["opencv", "without"])
def reader(request, monkeypatch):
    if request.param == "without":
        monkeypatch.setattr(imgio, "_cv2", lambda: None)
    elif imgio._cv2() is None:
        pytest.skip("OpenCV is not installed")
    return request.param


def _picture():
    a = np.zeros((4, 5, 3), np.float32)
    a[1:] = RGB
    return a


def _write(path, a):
    if path.suffix == ".pfm":
        raster.write_pfm(path, a, scale=-1.0)
    else:
        fullseye.write_image(str(path), a, depth="float")


@pytest.mark.parametrize("ext", [".pfm", ".tif"])
def test_colour_file(tmp_path, reader, ext):
    p = tmp_path / ("c" + ext)
    _write(p, _picture())
    colour = fullseye.read_image(str(p), "color")
    assert colour.shape == (4, 5, 3) and colour[2, 2] == pytest.approx(RGB, abs=1e-7) and not colour[0].any()
    grey = fullseye.read_image(str(p))
    assert grey.shape == (4, 5) and grey[2, 2] == pytest.approx(GREY, abs=1e-7)
    assert imgio.load(str(p), method="mean")[2, 2] == pytest.approx(0.5, abs=1e-7)
    assert imgio._read_pixels(str(p))[2, 2] == pytest.approx(RGB)
    assert imgio._file_is_color(str(p)) is True


@pytest.mark.parametrize("ext", [".pfm", ".tif"])
def test_grey_file(tmp_path, reader, ext):
    p = tmp_path / ("g" + ext)
    _write(p, _picture()[..., 0])
    assert fullseye.read_image(str(p)).shape == (4, 5)
    colour = fullseye.read_image(str(p), "color")
    assert colour.shape == (4, 5, 3) and colour[2, 2] == pytest.approx([0.9] * 3, abs=1e-7)


def test_scale_and_byte_order_of_a_pfm(tmp_path, reader):
    for scale in (-2.0, 2.0):
        p = tmp_path / "s.pfm"
        raster.write_pfm(p, _picture(), scale=scale)
        assert fullseye.read_image(str(p), "color")[2, 2] == pytest.approx(RGB / 2, abs=1e-7)


def test_broken_file_is_still_a_clear_error(tmp_path, reader):
    p = tmp_path / "b.pfm"
    p.write_bytes(b"PF\n9 9\n-1.0\n" + b"\0" * 8)
    with pytest.raises(ValueError, match="b.pfm"):
        fullseye.read_image(str(p))


def test_really_without_opencv(tmp_path):
    p = tmp_path / "c.pfm"
    raster.write_pfm(p, _picture(), scale=-1.0)
    code = ("import sys; sys.modules['cv2'] = None\nimport fullseye\n"
            "print(*fullseye.read_image(sys.argv[1], 'color')[2, 2].round(3))")
    out = subprocess.run([sys.executable, "-c", code, str(p)], capture_output=True, text=True, env=os.environ.copy(),
                         cwd=os.path.dirname(imgio.__file__))
    assert out.stdout.split() == ["0.9", "0.5", "0.1"], out.stderr[-500:]
