"""Review 080 SHADE-DIR: shaded_relief lights the slope that faces the light, as dem_hillshade does."""
import numpy as np
import pytest

import demops
import imgio


def _hill():
    y, x = np.mgrid[0:101, 0:101]
    return 30.0 * np.exp(-((x - 50) ** 2 + (y - 50) ** 2) / (2 * 15.0 ** 2))


def test_the_default_light_from_the_north_west_lights_the_north_west_side():
    s = imgio.shaded_relief(_hill())
    assert s[30, 30] > 0.9          # north-west side (row 0 is north, column 0 is west)
    assert s[70, 70] < 0.3          # south-east side


@pytest.mark.parametrize("azimuth", [0.0, 45.0, 90.0, 135.0, 200.0, 315.0])
@pytest.mark.parametrize("altitude", [20.0, 45.0, 70.0])
def test_it_agrees_with_dem_hillshade_with_central_differences(azimuth, altitude):
    y, x = np.mgrid[0:64, 0:64]
    h = _hill()[:64, :64] + 0.003 * x * y
    a = imgio.shaded_relief(h, azimuth, altitude)
    b = demops.dem_hillshade(h, 1.0, azimuth_deg=azimuth, altitude_deg=altitude, method="central")
    assert np.max(np.abs(a - b)[1:-1, 1:-1]) < 1e-12


def test_colorize_height_follows():
    h = _hill()
    rgb = imgio.colorize_height(h, relief=True)
    plain = imgio.colorize_height(h, relief=False)
    assert rgb[30, 30].sum() / plain[30, 30].sum() > rgb[70, 70].sum() / plain[70, 70].sum()
