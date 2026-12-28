# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""DIC の符号・単位・欠測の門 / Signed, physical and missing-data checks for DIC stress."""

import numpy as np
import pytest
from scipy import ndimage as ndi

import fullseye as fs


def test_plane_stress_uniaxial_and_negative_tensor_shear():
    stress = fs.stress_from_strain(
        [0.001, 0.0], [-0.00025, 0.0], [0.0, -0.001],
        100e9, 0.25, "plane_stress", 110e6)
    np.testing.assert_allclose(stress["sx"], [100e6, 0])
    np.testing.assert_allclose(stress["sy"], [0, 0], atol=1e-7)
    np.testing.assert_allclose(stress["sz"], [0, 0])
    np.testing.assert_allclose(stress["txy"], [0, -80e6])
    np.testing.assert_allclose(stress["s1"], [100e6, 80e6])
    np.testing.assert_allclose(stress["s2"], [0, -80e6], atol=1e-7)
    np.testing.assert_allclose(stress["angle_deg"], [0, -45])
    np.testing.assert_allclose(stress["von_mises"], [100e6, np.sqrt(3) * 80e6])
    np.testing.assert_allclose(stress["tresca"], [100e6, 160e6])
    np.testing.assert_array_equal(stress["yield_exceeded"], [False, True])
    np.testing.assert_array_equal(stress["valid"], [True, False])


def test_plane_strain_includes_third_principal_stress():
    stress = fs.stress_from_strain(0.001, 0.0, 0.0, 100e9, 0.25, "plane_strain", 80e6)
    np.testing.assert_allclose([stress[k] for k in ("sx", "sy", "sz", "s1", "s2")],
                               [120e6, 40e6, 40e6, 120e6, 40e6])
    assert stress["von_mises"] == pytest.approx(80e6)
    assert stress["tresca"] == pytest.approx(80e6)
    assert not stress["yield_exceeded"]

    compression = fs.stress_from_strain(-0.001, -0.001, 0, 100e9, 0.25, "plane_stress", 200e6)
    assert compression["s1"] == pytest.approx(-400e6 / 3)
    assert compression["tresca"] == pytest.approx(400e6 / 3)
    assert compression["isotropic"] and compression["angle_deg"] == 0


def test_temperature_free_expansion_and_constraint():
    thermal = dict(delta_temperature_k=np.array([[50], [-50]]), thermal_expansion_per_k=2e-5)
    free = fs.stress_from_strain([[0.001, np.nan], [-0.001, 0.0]], [[0.001], [-0.001]],
                                 0, 100e9, 0.25, "plane_stress", 200e6, **thermal)
    np.testing.assert_allclose(free["sx"][:, 0], [0, 0], atol=1e-7)
    assert np.isnan(free["sz"][0, 1]) and not free["valid"][0, 1]
    fixed = fs.stress_from_strain(0, 0, 0, 100e9, 0.25, "plane_strain", 200e6, **thermal)
    for k in ("sx", "sy", "sz"):
        np.testing.assert_allclose(fixed[k][:, 0], [-200e6, 200e6])
    np.testing.assert_allclose(fixed["von_mises"], 0)


@pytest.mark.parametrize("changes, match", [
    ({"mode": "auto"}, "mode"),
    ({"young_pa": -1}, "positive"),
    ({"mode": "plane_strain", "poisson": 0.5}, "poisson"),
    ({"yield_stress_pa": np.inf}, "yield_stress_pa"),
    ({"delta_temperature_k": 3}, "both"),
    ({"exy": 1j}, "real"),
    ({"exx": [0, 0], "eyy": [0, 0, 0]}, "broadcast"),
])
def test_stress_refusals(changes, match):
    args = dict(exx=0, eyy=0, exy=0, young_pa=100e9, poisson=0.25,
                mode="plane_stress", yield_stress_pa=200e6)
    with pytest.raises(ValueError, match=match):
        fs.stress_from_strain(**(args | changes))
    with pytest.raises(TypeError, match="mode"):
        fs.stress_from_strain(0, 0, 0, 100e9, 0.25, yield_stress_pa=200e6)


def test_masked_strain_is_signed_and_rejects_missing_or_collinear_support():
    y, x = np.mgrid[:48, :52]
    region = (x > 9) & (x < 46) & (y > 9) & ((x - 29)**2 + (y - 22)**2 > 36)
    region[2, 3:12] = True
    u = np.where(region, 0.003 * x - 0.006 * y + 2, 1e6)
    v = np.where(region, -0.002 * x - 0.001 * y - 4, np.nan)
    u[19, 10] = np.nan
    exx, eyy, exy = fs.strain_from_displacement(
        u, v, 9, "infinitesimal", spacing=2, region=region)
    assert np.isfinite(exx[19, 11]) and np.isfinite(exx[18, 23])
    assert np.isnan(exx[19, 10]) and np.isnan(exx[2, 7])
    assert np.isnan(exx[~region]).all()
    good = np.isfinite(exx)
    for field, truth in zip((exx, eyy, exy), (0.0015, -0.0005, -0.002)):
        np.testing.assert_allclose(field[good], truth, atol=1e-12, rtol=0)
    with pytest.raises(ValueError, match="binary mask"):
        fs.strain_from_displacement(u, v, 9, "green", region=region * 2)


def test_exact_one_degree_rotation_is_stress_free_with_green_strain():
    y, x = np.mgrid[-30:31, -30:31]
    part = x**2 + y**2 >= 12**2
    theta = np.deg2rad(1)
    c, s = np.cos(theta), np.sin(theta)
    u, v = (c - 1) * x - s * y, s * x + (c - 1) * y
    green, linear = (fs.strain_from_displacement(u, v, 11, method, region=part)
                     for method in ("green", "infinitesimal"))
    expected = 100e9 * (c - 1) / (1 - 0.25)
    g, lin = (fs.stress_from_strain(*strain, 100e9, 0.25, "plane_stress", 200e6)
              for strain in (green, linear))
    assert g["valid"][part].all()
    np.testing.assert_allclose(g["von_mises"][part], 0, atol=0.01)
    np.testing.assert_allclose(lin["sx"][part], expected, atol=0.01)


def test_masked_flow_ignores_both_backgrounds_and_recovers_signed_translation():
    y, x = np.mgrid[:74, :82]
    rng = np.random.default_rng(25)
    ref = ndi.gaussian_filter(rng.random(x.shape), 1.2)
    cur = ndi.shift(ref, (-0.45, 0.6), order=3, mode="reflect")
    region = (x >= 12) & (x <= 70) & (y >= 12) & (y <= 62)
    target = (x >= 13) & (x <= 70) & (y >= 12) & (y <= 61)
    args = dict(window=15, levels=2, iters=6, region=region, next_region=target)
    u, v = fs.optical_flow_lk(np.where(region, ref, np.nan), np.where(target, cur, np.nan), **args)
    varied = fs.optical_flow_lk(np.where(region, ref, 1e3), np.where(target, cur, -1e4), **args)
    np.testing.assert_array_equal((u, v), varied)
    assert np.isnan(u[~region]).all()
    assert np.isfinite(u[30, 15]) and np.isfinite(v[30, 15])
    np.testing.assert_allclose([np.nanmedian(u[region]), np.nanmedian(v[region])],
                               [0.6, -0.45], atol=0.06, rtol=0)


def test_masked_flow_refuses_invalid_data_and_flags_unobservable_windows():
    img = np.arange(32 * 32).reshape(32, 32)
    mask = np.ones_like(img, dtype=bool)
    with pytest.raises(ValueError, match="next_region requires"):
        fs.optical_flow_lk(img, img, next_region=mask)
    with pytest.raises(ValueError, match="odd"):
        fs.optical_flow_lk(img, img, window=8, region=mask)
    with pytest.raises(ValueError, match="finite inside"):
        fs.optical_flow_lk(img * np.nan, img, region=mask)
    for region in (mask, img == img.max()):
        u, v = fs.optical_flow_lk(img, img, window=9, region=region)
        assert np.isnan(u).all() and np.isnan(v).all()


def test_uncertainty_order_statistic_units_and_missing_calls():
    sx = 1e6 * np.array([[1, -2], [3, np.nan]])
    sy, txy = 2 * sx, -3 * sx
    width = fs.stress_uncertainty(sx, sy, txy, 0.75)
    assert width["half_width_mpa"] == {"sx": 3, "sy": 6, "txy": 9}
    assert width["valid_fraction"] == {"sx": 0.75, "sy": 0.75, "txy": 0.75}
    assert width["sample_count"] == 4
    width = fs.stress_uncertainty(sx, sy, txy, 0.95)
    assert np.isnan(width["half_width_mpa"]["sx"]) and "invalid" in width["notes"][-1]
    stack = np.stack((sx, -sx))
    width = fs.stress_uncertainty(stack, stack, stack, region=[[255, 0], [255, 0]])
    assert width["sample_count"] == 4 and width["half_width_mpa"]["sx"] == 3
    with pytest.raises(ValueError, match="same HxW"):
        fs.stress_uncertainty(sx, sy, [50e6], 0.5)
    with pytest.raises(ValueError, match="coverage"):
        fs.stress_uncertainty(sx, sy, txy, 1.0)
    with pytest.raises(ValueError, match="one pixel"):
        fs.stress_uncertainty(sx, sy, txy, region=np.zeros_like(sx))
    with pytest.raises(ValueError, match="non-empty"):
        fs.stress_uncertainty(sx[:0], sy[:0], txy[:0])


def test_registered_door_retains_stress_and_uncertainty_results():
    exx = np.full((4, 5), 0.001)
    zero = np.zeros_like(exx)
    ans = fs.ledger.stress_from_strain(exx, zero, zero, 100e9, 0.0, "plane_stress", 120e6)
    np.testing.assert_allclose(ans["sx"], 100e6)
    samples = [np.full_like(zero, v) for v in (1e6, -2e6, 4e6)]
    widths = fs.ledger.stress_uncertainty(samples, samples, samples, 0.5)
    assert widths["half_width_mpa"] == {"sx": 2, "sy": 2, "txy": 2}


def test_incompressible_plane_stress_and_modulus_units_note():
    result = fs.stress_from_strain(0.001, -0.0005, 0, 3e6, 0.5, "plane_stress", 2e6)
    assert result["valid"] and result["sx"] == pytest.approx(3000)
    assert result["sy"] == pytest.approx(0)
    for young in (70, 70e3):
        result = fs.stress_from_strain(0.001, 0, 0, young, 0, "plane_stress", 350e6)
        assert result["sx"] == pytest.approx(0.001 * young)
        assert "MPa or GPa" in result["notes"][-1]
    masked = fs.stress_from_strain(np.ma.array([0.001, 0.5], mask=[0, 1]), 0, 0,
                                   3e6, 0.5, "plane_stress", 2e6)
    np.testing.assert_array_equal(masked["valid"], [True, False])
    assert np.isnan(masked["sx"][1])
