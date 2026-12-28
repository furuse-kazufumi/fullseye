"""Laminar flow along a duct of any cross-section (R097 part 3.5): closed forms, and the walls' pixel steps said."""
import math

import numpy as np
import pytest

from ductflow import duct_flow


def circle(cr, cc, R, n=720):
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return np.column_stack([cr + R * np.sin(t), cc + R * np.cos(t)])


def q_rect(W, H):
    a, b = min(W, H) / 2, max(W, H) / 2
    s = sum(math.tanh(i * math.pi * b / (2 * a)) / i ** 5 for i in range(1, 200, 2))
    return 4 * b * a ** 3 / 3 * (1 - 192 * a / (math.pi ** 5 * b) * s)


def test_circle_from_its_outline_is_poiseuille():
    R = 20.0
    r = duct_flow(np.zeros((48, 48), bool), 1e-3, viscosity_pa_s=1e-3, pressure_gradient_pa_m=100.0,
                  outline=circle(23.37, 23.61, R))
    Rm = R * 1e-3
    assert r["flow_rate_m3_s"] == pytest.approx(math.pi * Rm ** 4 * 100.0 / (8 * 1e-3), rel=1e-3)
    assert r["poiseuille_number"] == pytest.approx(64.0, rel=1e-3)
    assert r["wall_shear_max_pa"] == pytest.approx(100.0 * Rm / 2, rel=2e-3)
    assert r["wall_half_pixel_sensitivity"] is None


def test_annulus_from_two_outlines():
    R, ri = 20.0, 10.0
    r = duct_flow(None, 1.0, viscosity_pa_s=1.0, pressure_gradient_pa_m=1.0,
                  outline=[circle(25.3, 25.6, R), circle(25.3, 25.6, ri)[::-1]])
    q = math.pi / 8 * (R ** 4 - ri ** 4 - (R * R - ri * ri) ** 2 / math.log(R / ri))
    assert r["flow_rate_m3_s"] == pytest.approx(q, rel=2e-3)
    assert r["area_m2"] == pytest.approx(math.pi * (R * R - ri * ri), rel=1e-4)


def test_rectangle_picture_within_the_half_pixel_note():
    m = np.zeros((28, 48), bool)
    m[4:24, 4:44] = True                        # 40 x 20 pixels: the walls on the pixel edges are the true walls
    r = duct_flow(m, 1.0, viscosity_pa_s=1.0, pressure_gradient_pa_m=1.0)
    assert r["flow_rate_m3_s"] == pytest.approx(q_rect(40, 20), rel=0.01)
    assert r["wall_shear_max_pa"] is None and r["wall_shear_pa"] is None
    assert any("half a pixel" in t for t in r["notes"])
    assert any("mean wall shear" in t for t in r["notes"])


def test_flow_rate_given_and_sign():
    m = np.zeros((30, 30), bool)
    m[5:25, 5:25] = True
    a = duct_flow(m, 1e-3, viscosity_pa_s=2e-3, pressure_gradient_pa_m=-50.0)
    assert a["flow_rate_m3_s"] < 0 and a["max_velocity_m_s"] < 0
    b = duct_flow(m, 1e-3, viscosity_pa_s=2e-3, flow_rate_m3_s=a["flow_rate_m3_s"])
    assert b["pressure_gradient_pa_m"] == pytest.approx(-50.0, rel=1e-9)
    assert np.allclose(np.nan_to_num(a["velocity_m_s"]), np.nan_to_num(b["velocity_m_s"]))


def test_notes_for_thin_regions_and_fast_flow():
    m = np.zeros((20, 60), bool)
    m[8:11, 5:55] = True
    r = duct_flow(m, 1e-3, viscosity_pa_s=1e-3, pressure_gradient_pa_m=1.0)
    assert any("fewer than 6 pixels" in t for t in r["notes"])
    assert any("laminar" in t and "assumed" in t for t in r["notes"])
    m = np.zeros((60, 60), bool)
    m[5:55, 5:55] = True
    r = duct_flow(m, 1e-3, viscosity_pa_s=1e-3, flow_rate_m3_s=2e-4, density_kg_m3=1000.0)
    assert r["reynolds_number"] > 2000
    assert any("not laminar" in t for t in r["notes"])


def test_two_regions_share_the_gradient():
    m = np.zeros((30, 60), bool)
    m[5:25, 5:25] = True
    m[5:25, 35:55] = True
    r = duct_flow(m, 1.0, viscosity_pa_s=1.0, pressure_gradient_pa_m=1.0)
    assert r["n_regions"] == 2
    assert r["region_flow_m3_s"][0] == pytest.approx(r["region_flow_m3_s"][1], rel=1e-9)
    assert sum(r["region_flow_m3_s"]) == pytest.approx(r["flow_rate_m3_s"], rel=1e-9)


def test_refusals():
    m = np.ones((5, 5), bool)
    with pytest.raises(ValueError):
        duct_flow(np.zeros((5, 5), bool), 1.0, viscosity_pa_s=1.0, pressure_gradient_pa_m=1.0)
    with pytest.raises(ValueError):
        duct_flow(m, 1.0, viscosity_pa_s=1.0, pressure_gradient_pa_m=1.0, flow_rate_m3_s=1.0)
    with pytest.raises(ValueError):
        duct_flow(m, 1.0, viscosity_pa_s=0.0, pressure_gradient_pa_m=1.0)
    with pytest.raises(ValueError):
        duct_flow(m, -1.0, viscosity_pa_s=1.0, pressure_gradient_pa_m=1.0)
    with pytest.raises(ValueError):
        duct_flow(np.ones((3, 3, 3), bool), 1.0, viscosity_pa_s=1.0, pressure_gradient_pa_m=1.0)
    with pytest.raises(ValueError):
        duct_flow(np.full((4, 4), 2), 1.0, viscosity_pa_s=1.0, pressure_gradient_pa_m=1.0)
    with pytest.raises(ValueError):
        duct_flow(None, 1.0, viscosity_pa_s=1.0, pressure_gradient_pa_m=1.0, outline=[[0, 0], [1, 1]])
