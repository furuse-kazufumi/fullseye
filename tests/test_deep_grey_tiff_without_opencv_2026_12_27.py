"""Grey TIFF of every depth: read_image, bytes and the command line give the values of the file, with and without OpenCV."""
from __future__ import annotations

import sys

import numpy as np
import pytest

tifffile = pytest.importorskip("tifffile")
pytest.importorskip("PIL")

import imgevolve  # noqa: E402
import imgio  # noqa: E402

GREY = np.linspace(0, 65535, 1024).astype(np.uint16).reshape(32, 32)
TRUTH = GREY / 65535.0
FILES = {"uint16": GREY, "int16": (GREY.astype(int) - 32768).astype(np.int16),
         "uint32": (TRUTH * (2**32 - 1)).astype(np.uint32), "float32": TRUTH.astype(np.float32)}


@pytest.mark.parametrize("opencv", [True, False], ids=["opencv", "pillow"])
@pytest.mark.parametrize("kind", FILES)
def test_the_values_of_the_file_come_back(kind, opencv, tmp_path, monkeypatch):
    if opencv:
        pytest.importorskip("cv2")
    else:
        monkeypatch.setitem(sys.modules, "cv2", None)
    path = str(tmp_path / (kind + ".tif"))
    tifffile.imwrite(path, FILES[kind])
    with open(path, "rb") as fh:
        read = [imgio.load(path), imgio._load_bytes(fh.read()), imgevolve._imread(path, "image")]
    for got in read:
        assert np.abs(got - TRUTH).max() < 1e-6
