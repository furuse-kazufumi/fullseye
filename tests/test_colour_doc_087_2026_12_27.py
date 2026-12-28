"""R087 COLOUR-DOC: the colour capability page asks for the same input that rgb_to_lab takes.

rgb_to_lab removes the sRGB transfer curve itself, so it wants gamma-encoded sRGB. The page told the
reader to pass linear RGB, which removes the curve twice.
"""
from pathlib import Path

import numpy as np

import imgmetrics

PAGE = Path(__file__).resolve().parents[1] / "docs" / "capabilities" / "colour-and-delta-e.md"


def test_the_page_asks_for_gamma_encoded_srgb():
    text = PAGE.read_text(encoding="utf-8")
    assert "RGB(線形)を Lab に" not in text
    assert "ガンマ付きの sRGB" in text
    assert "linear_to_srgb" in text.split("---", 2)[1]       # offered in the front matter's alternatives


def test_linear_input_needs_linear_to_srgb_first():
    srgb = np.array([0.8, 0.2, 0.2])
    linear = imgmetrics.srgb_to_linear(srgb)
    assert np.allclose(imgmetrics.rgb_to_lab(imgmetrics.linear_to_srgb(linear)), imgmetrics.rgb_to_lab(srgb))
    assert not np.allclose(imgmetrics.rgb_to_lab(linear), imgmetrics.rgb_to_lab(srgb), atol=1.0)
