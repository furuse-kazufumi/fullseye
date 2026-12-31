"""A wave that does not fit into the picture is announced; the help says which direction one pixel has."""
from __future__ import annotations

import inspect
import warnings

import numpy as np
import pytest

import backend_safe
import fullseye
import mathops
import shapefeat

READ = {"wave_fringe_period": lambda g: mathops.wave_fringe_period(g),
        "wave_dominant_frequency": lambda g: mathops.wave_dominant_frequency(g)["period_px"]}


def _wave(period, phase=0.0):
    return np.tile(0.5 + 0.4 * np.sin(2 * np.pi * np.arange(128) / period + phase), (64, 1))


@pytest.mark.parametrize("name", READ)
@pytest.mark.parametrize("phase", [0.0, 1.0, 2.0])
def test_long_wave_is_announced(name, phase):
    for period in (100, 128, 200, 500):
        backend_safe.clear_fallbacks(reset_warnings=True)
        with pytest.warns(backend_safe.FullseyeFallbackWarning, match="fewer than about 1.5 periods"):
            READ[name](_wave(period, phase))


@pytest.mark.parametrize("name", READ)
def test_wave_that_fits_is_silent_and_right(name):
    backend_safe.clear_fallbacks(reset_warnings=True)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for period in (4, 8, 16.5, 40, 60):
            assert READ[name](_wave(period)) == pytest.approx(period, rel=0.03)


def test_vertical_wave_too():
    backend_safe.clear_fallbacks(reset_warnings=True)
    with pytest.warns(backend_safe.FullseyeFallbackWarning, match=r"\(128 px\)"):
        mathops.wave_dominant_frequency(_wave(200).T)


def test_direction_of_one_pixel_and_of_two():
    for at in ((5, 5), (0, 0), (19, 19)):
        m = np.zeros((20, 20))
        m[at] = 1
        assert fullseye.apply(m, "orientation_region") == 0.25      # as in 1.4.2; the help says so
    assert "1 画素だけの領域は 0.25" in fullseye.find_op("orientation_region").doc
    m = np.zeros((20, 20))
    m[5, 5:7] = 1
    assert fullseye.apply(m, "orientation_region") == 0.0
    assert fullseye.apply(m.T, "orientation_region") == 0.5
    m[4:8, 4:8] = 1
    assert fullseye.apply(m, "orientation_region") == 0.5


def test_help_of_detect_shapes_names_only_what_a_row_has():
    im = np.full((120, 160), 0.2)
    im[30:80, 30:90] = 0.8
    row = shapefeat.detect_shapes(im)["shapes"][0]
    text = inspect.getdoc(shapefeat.detect_shapes)
    for key in ("coverage", "fill", "around", "inside", "within", "certainty", "rms_px", "max_dev_px"):
        assert "``%s``" % key in text and key in row, key
    assert "``contrast``" not in text
