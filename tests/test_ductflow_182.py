"""Slow flow along a duct: closed forms, walls from a picture and from an outline, and the cases where the answer would be wrong."""
import math
import warnings

import numpy as np
import pytest
from scipy import ndimage

from ductflow import duct_flow

ONE = {"viscosity_pa_s": 1e-3, "pressure_gradient_pa_m": 1e-3}


def circle(r, row, col, n=720):
    t = np.arange(n) * 2 * math.pi / n
    return np.c_[row + r * np.sin(t), col + r * np.cos(t)]


def disk(r, row, col, shape):
    y, x = np.mgrid[:shape[0], :shape[1]]
    return (y - row) ** 2 + (x - col) ** 2 < r * r


def rectangle_flow(a, b):
    m, n = np.meshgrid(*[np.arange(1, 400, 2.0)] * 2)
    return float((64 * a * b / math.pi ** 6 / (m * m * n * n * (m * m / a ** 2 + n * n / b ** 2))).sum())


def eccentric_flow(a, b, c):
    """A pipe of radius a round a rod of radius b, the middles c apart (Piercy, Hooper and Winny 1933), G / mu = 1."""
    f = (a * a - b * b + c * c) / (2 * c)
    m = math.sqrt(f * f - a * a)
    al, be = 0.5 * math.log((f + m) / (f - m)), 0.5 * math.log((f - c + m) / (f - c - m))
    n = np.arange(1, 60.0)
    s = float(np.sum(n * np.exp(-n * (be + al)) / np.sinh(n * (be - al))))
    return math.pi / 8 * (a ** 4 - b ** 4 - 4 * c * c * m * m / (be - al) - 8 * c * c * m * m * s)


SHAPES = {
    "round pipe": ([circle(20, 23.37, 23.61)], math.pi * 20 ** 4 / 8),
    "ellipse": ([circle(1, 0, 0) * [8, 24] + [10.3, 27.8]], math.pi / 4 * (8 * 24) ** 3 / (8 ** 2 + 24 ** 2)),
    "rectangle": ([np.array([[2.4, 3.3], [2.4, 43.3], [22.4, 43.3], [22.4, 3.3]])], rectangle_flow(40, 20)),
    "triangle": ([np.array([[2.2, 3.4], [2.2, 51.4], [2.2 + 24 * 3 ** 0.5, 27.4]])], 3 ** 0.5 * 48 ** 4 / 320),
    "rod off the middle": ([circle(24, 27.4, 27.7), circle(12, 27.4, 34.7)], eccentric_flow(24, 12, 7)),
}


@pytest.mark.parametrize("name", SHAPES)
def test_closed_forms_from_the_outline(name):
    outline, q = SHAPES[name]
    r = duct_flow(None, 1e-3, outline=outline, **ONE)
    assert r["flow_rate_m3_s"] == pytest.approx(q * 1e-12, rel=3e-3)
    assert r["hydraulic_resistance_pa_s_m4"] * r["flow_rate_m3_s"] == pytest.approx(1e-3, rel=1e-9)
    if name == "round pipe":
        assert r["poiseuille_number"] == pytest.approx(64, rel=1e-3)
        assert r["wall_shear_max_pa"] == pytest.approx(1e-3 * 0.02 / 2, rel=2e-3)
        assert r["max_velocity_m_s"] == pytest.approx(2 * r["mean_velocity_m_s"], rel=2e-3)


def test_a_thin_slot_across_the_pixels_is_told():
    y, x = np.mgrid[:40, :40]
    r = duct_flow((abs(y - x) < 2.2) & (abs(y + x - 39) < 25), 1e-3, **ONE)            # 3 pixels wide, at 45 degrees
    assert any("6 or fewer pixels" in t for t in r["notes"])


@pytest.mark.parametrize("scale", [1, 255])
def test_a_picture_says_what_its_pixels_hide(scale):
    m = np.zeros((28, 48), np.uint8)
    m[4:24, 4:44] = scale                                               # 40 x 20 whole pixels: the true walls
    r = duct_flow(m, 1e-3, **ONE)
    assert r["flow_rate_m3_s"] == pytest.approx(rectangle_flow(40, 20) * 1e-12, rel=0.01)
    assert r["wall_shear_max_pa"] is None and r["wall_shear_pa"] is None
    for rad in (6, 12, 24):
        r = duct_flow(disk(rad, 27.4, 27.7, (56, 56)), 1e-3, **ONE)
        off = abs(r["flow_rate_m3_s"] / (math.pi * rad ** 4 / 8 * 1e-12) - 1)
        assert off < r["wall_half_pixel_sensitivity"] and any("half a pixel" in t for t in r["notes"])


def test_the_contours_of_a_grey_picture_are_an_outline():
    fs = pytest.importorskip("fullseye")
    y, x = np.mgrid[:16, :60]
    # a slot 40 x 4.6 pixels: a mask makes 4 or 5 pixels of its width
    cover = np.clip(np.minimum(y - 5.2, 9.8 - y) + 0.5, 0, 1) * np.clip(np.minimum(x - 9.7, 49.7 - x) + 0.5, 0, 1)
    cover = ndimage.gaussian_filter(cover, 0.8)                         # a real lens is never sharper than this
    q = rectangle_flow(40, 4.6) * 1e-12
    mask = duct_flow(cover > 0.5, 1e-3, **ONE)["flow_rate_m3_s"] / q - 1
    line = duct_flow(None, 1e-3, outline=fs.apply(cover, "threshold_sub_pix", 0.6, 0.5, device="cpu"), **ONE)["flow_rate_m3_s"] / q - 1
    assert abs(mask) > 0.2 and abs(line) < 0.06


def test_flow_given_turned_round_and_two_channels():
    m = np.zeros((30, 60), bool)
    m[5:25, 5:25] = m[5:25, 35:45] = True
    a = duct_flow(m, 1e-3, viscosity_pa_s=2e-3, pressure_gradient_pa_m=-0.5)
    assert a["flow_rate_m3_s"] < 0 and a["max_velocity_m_s"] < 0 and np.isnan(a["axial_velocity_m_s"][0, 0])
    b = duct_flow(m, 1e-3, viscosity_pa_s=2e-3, flow_rate_m3_s=a["flow_rate_m3_s"])
    assert b["pressure_gradient_pa_m"] == pytest.approx(-0.5, rel=1e-9)
    assert a["n_regions"] == 2 and a["region_flow_m3_s"].sum() == pytest.approx(a["flow_rate_m3_s"], rel=1e-9)
    assert a["region_flow_m3_s"][a["regions"][10, 10] - 1] / a["region_flow_m3_s"][a["regions"][10, 40] - 1] > 4


def test_a_flow_that_is_not_laminar_is_told_with_and_without_the_density():
    m = disk(24, 27.4, 27.7, (56, 56))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        slow = duct_flow(m, 1e-3, viscosity_pa_s=1e-3, flow_rate_m3_s=2e-6, density_kg_m3=1000)
        assert slow["laminar"] is True and slow["reynolds_number"] == pytest.approx(53, abs=1)
        unknown = duct_flow(m, 1e-3, viscosity_pa_s=1e-3, flow_rate_m3_s=2e-4)
    assert unknown["laminar"] is None and unknown["density_limit_kg_m3"] < 1000
    assert any("a liquid this result does not hold" in t for t in unknown["notes"])
    with pytest.warns(RuntimeWarning, match="not laminar"):
        fast = duct_flow(m, 1e-3, viscosity_pa_s=1e-3, flow_rate_m3_s=2e-4, density_kg_m3=1000)
    assert fast["laminar"] is False and fast["reynolds_number"] == pytest.approx(2000 * 1000 / unknown["density_limit_kg_m3"])
    with pytest.warns(RuntimeWarning, match="too fast"):
        duct_flow(m, 1e-3, viscosity_pa_s=1e-3, flow_rate_m3_s=1.0)


def test_units_mixed_up_are_told():
    m = disk(24, 27.4, 27.7, (56, 56))
    r = duct_flow(m, 0.05, viscosity_pa_s=1e-3, pressure_gradient_pa_m=1e-9)     # 0.05 mm given as 0.05
    assert any("in metres" in t for t in r["notes"])
    r = duct_flow(m, 5e-5, viscosity_pa_s=1e-6, pressure_gradient_pa_m=1e-3)
    assert any("kinematic" in t for t in r["notes"])


def test_outlines_that_would_give_a_wrong_number_are_refused():
    ring = circle(20, 30.3, 30.6)
    turn = np.arange(400) * 2 * math.pi / 400
    for outline, section, words in (
            (ring, np.zeros((40, 40), bool), "reaches past"), ([ring, circle(20, 30.3, 50.6)], None, "crosses"), (ring[:540], None, "open"),
            (np.c_[30 + 20 * np.sin(2 * turn), 30 + 20 * np.sin(turn)], None, "inside and outside"), (ring - 15, None, "0 or more"),
            ([[0, 0], [1, 1]], None, "k >= 3"), (5, None, "closed curve")):
        with pytest.raises(ValueError, match=words):
            duct_flow(section, 1e-3, outline=outline, **ONE)


def test_refusals():
    m = np.zeros((9, 9), bool)
    m[1:8, 1:8] = True
    good = {"section": m, "pixel_size_m": 1e-3, **ONE}
    duct_flow(**good)
    for change in ({"section": m & False}, {"section": np.ones((3, 3, 3), bool)}, {"section": m * 0.4}, {"section": None}, {"flow_rate_m3_s": 1.0},
                   {"pressure_gradient_pa_m": None}, {"viscosity_pa_s": 0}, {"viscosity_pa_s": "water"}, {"pixel_size_m": -1}, {"pixel_size_m": None},
                   {"density_kg_m3": 0}, {"pressure_gradient_pa_m": math.nan}):
        with pytest.raises(ValueError, match="duct_flow"):
            duct_flow(**{**good, **change})
    m[:] = True
    assert any("edge of the picture" in t for t in duct_flow(**good)["notes"])
