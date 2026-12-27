# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""写真からの剛体・変形・欠測の検査 / Image-based rigid-motion, deformation and failure checks."""

import numpy as np
import pytest
from scipy import ndimage as ndi

import fullseye as fs
from examples.poc_dic_stress import (
    POISSON, YOUNG_PA, YIELD_PA, SpeckleTrial, coverage_trial,
    kirsch_displacement, measure,
)
from photoelastic import kirsch_plate_stress


def _zero(x, y):
    return 0.0, 0.0


def _estimate(flow, region):
    strain = fs.strain_from_displacement(flow["u"], flow["v"], 41, "green", region=region)
    return fs.stress_from_strain(*strain, YOUNG_PA, POISSON, "plane_stress", YIELD_PA)


def test_no_load_motion_keeps_still_noise_floor_and_signed_displacement():
    trial = SpeckleTrial(320)
    x, y = trial.x, trial.y
    r = np.hypot(x, y)
    interior = (r > 70) & (np.maximum(np.abs(x), np.abs(y)) < 115)
    assert interior.sum() > 20_000
    floor = None

    def plate(x, y):
        return np.hypot(x, y) >= 39

    for angle, tx, ty in ((0, 0, 0), (0.5, 0, 0), (1, 0, 0), (2, 0, 0),
                          (0, -3, 0), (0, 5.5, 0), (0, 0, 10), (2, 6, -8)):
        a, b, part, target = trial.pair(_zero, plate, angle=angle, shift=(tx, ty))
        a = a + 0.01 * np.random.default_rng(1).standard_normal(a.shape)
        b = b + 0.01 * np.random.default_rng(2).standard_normal(b.shape)
        out = fs.ledger.dic_displacement(a, b, region=part, next_region=target)
        stress = _estimate(out, part)
        good = interior & stress["valid"]
        assert good.sum() > 0.99 * interior.sum()
        median = np.median(stress["von_mises"][good]) / 1e6
        if floor is None:
            floor = median
            assert 0 < floor < 22
        assert median <= 1.5 * floor
        c, s = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
        np.testing.assert_allclose(out["u"][good], ((c - 1) * x - s * y + tx)[good], atol=0.06)
        np.testing.assert_allclose(out["v"][good], (s * x + (c - 1) * y + ty)[good], atol=0.06)
        assert np.max(out["remaining_px"][good]) <= 0.08
        assert np.isfinite(out["residual"][good]).all()


def test_magnification_remains_in_maps_and_has_signed_biaxial_summary():
    trial = SpeckleTrial(320)
    scale = 0.0005
    displacement = lambda x, y: (scale * x, scale * y)
    full = lambda x, y: np.ones(x.shape, bool)
    a, b, part, target = trial.pair(displacement, full)
    out = fs.dic_displacement(a, b, region=part.astype(np.uint8) * 255, next_region=target)
    ans = _estimate(out, part)
    core = ans["sx"][40:-40, 40:-40] / 1e6
    assert np.isfinite(core).mean() > 0.99
    expected = YOUNG_PA * (scale + 0.5 * scale**2) / (1 - POISSON) / 1e6
    assert np.nanmedian(core) == pytest.approx(expected, abs=2)
    assert ans["uniform_biaxial_mpa"] == pytest.approx(expected, abs=3)
    assert "magnification" in ans["notes"][0] and "thermal" in ans["notes"][0]


def test_two_parts_keep_independent_signed_displacements_and_strain_near_gap():
    trial = SpeckleTrial(240)

    def shape(x, y):
        return (np.abs(y) > 3) & (np.abs(y) < 95) & (np.abs(x) < 95)

    def move(x, y):
        side = np.sign(y)
        return 0.001 * x + 0.8 * side, -0.00033 * y + 0.5 * side

    a, b, part, target = trial.pair(move, shape)
    d = fs.dic_displacement(a, b, region=part, next_region=target)
    s = _estimate(d, part)
    for sign in (-1, 1):
        gap = part & (sign * trial.y < 23) & (sign * trial.y > 5) & (np.abs(trial.x) < 60)
        good = gap & s["valid"]
        assert good.sum() > 0.95 * gap.sum() > 1000
        assert np.median(d["u"][good]) == pytest.approx(sign * 0.8, abs=0.02)
        assert np.median(d["v"][good]) == pytest.approx(sign * 0.5, abs=0.02)
        assert np.mean(s["sx"][good]) / 1e6 == pytest.approx(70, abs=8)
        assert np.mean(s["sy"][good]) / 1e6 == pytest.approx(0, abs=8)


@pytest.mark.parametrize("width, flow_valid", [(16, False), (30, True)])
def test_too_narrow_for_displacement_or_strain_window(width, flow_valid):
    trial = SpeckleTrial(160)
    a, b, part, target = trial.pair(_zero, lambda x, y: np.abs(y) < width / 2)
    assert part.sum() == width * 160
    d = fs.dic_displacement(a, b, region=part, next_region=target)
    assert bool(d["valid"].any()) is flow_valid
    if not flow_valid:
        assert np.isnan(d["u"][part]).all() and "too narrow" in d["notes"][0]
    assert np.isnan(_estimate(d, part)["sx"][part]).all()


def test_bad_match_and_iteration_limit_return_nan():
    trial = SpeckleTrial(160)
    a, b, part, target = trial.pair(lambda x, y: (0.007 * x, 0.007 * y),
                                    lambda x, y: np.ones(x.shape, bool))
    budget = fs.dic_displacement(a, b, max_passes=1, motion_tolerance_px=0.001)
    tested = budget["remaining_px"] > 0.001
    assert tested.sum() > 1000
    assert np.isnan(budget["u"][tested]).all() and not budget["valid"][tested].any()
    rng = np.random.default_rng(51)
    b[45:115, 45:115] = rng.random((70, 70))
    result = fs.dic_displacement(a, b, region=part, next_region=target)
    failed = np.s_[60:100, 60:100]
    assert np.isfinite(result["residual"][failed]).sum() > 1000
    assert np.isnan(result["u"][failed]).all() and np.isnan(result["v"][failed]).all()
    assert not result["valid"][failed].any() and "brightness residual" in result["notes"][-1]


@pytest.mark.parametrize("shape", ["plate", "beam"])
def test_loaded_specimen_accuracy_is_retained_with_rotation_and_translation(shape):
    trial = SpeckleTrial(480)
    x, y = trial.x, trial.y
    radius, load = 65, 100e6
    half_height = 65
    k = 110e6 / (YOUNG_PA * half_height)
    r = np.hypot(x, y)
    if shape == "plate":
        def silhouette(x, y):
            return np.hypot(x, y) >= radius

        def displacement(x, y):
            return kirsch_displacement(x, y, radius, load)

        part = silhouette(x, y)
        t = kirsch_plate_stress(1.0, load, 0.0, x=np.where(part, x / radius, 1),
                                y=np.where(part, y / radius, 0))
        sx, sy, txy = (t[k] for k in ("sxx", "syy", "txy"))
        bands = ((r > radius + 10) & (r < radius + 31),
                 (r >= radius + 31) & (np.maximum(np.abs(x), np.abs(y)) < 185))
    else:
        def silhouette(x, y):
            return np.abs(y) <= half_height

        def displacement(x, y):
            return -k * x * y, k * (x**2 + POISSON * y**2) / 2

        sx, sy, txy = -YOUNG_PA * k * y, np.zeros_like(x), np.zeros_like(x)
        bands = ((np.abs(y) > half_height - 10) & silhouette(x, y) & (np.abs(x) < 180),
                 (np.abs(y) < half_height - 31) & (np.abs(x) < 180))

    vm = np.sqrt(sx**2 - sx*sy + sy**2 + 3*txy**2) / 1e6
    still = measure(trial.pair(displacement, silhouette), 1, 0.01)
    moved = measure(trial.pair(displacement, silhouette, angle=1, shift=(3, -4)), 1, 0.01)
    for band in bands:
        errors = []
        for stress in (still, moved):
            good = band & stress["valid"]
            assert good.sum() > 0.88 * band.sum() > 1000
            signed = (stress["sx"][good] - sx[good]) / 1e6
            error = stress["von_mises"][good] / 1e6 - vm[good]
            assert -10 < signed.mean() < 10
            errors.append(np.mean(np.abs(error)))
        assert errors[0] < 20 and errors[1] < 1.25 * errors[0] + 1


def test_no_load_widths_cover_held_out_interior_better_than_edge():
    widths, coverage, bias, support = coverage_trial(angle=1, shift=(3, -4))
    assert widths.shape == (3,) and np.isfinite(widths).all() and widths.min() > 0
    assert support > 0.99 and np.max(np.abs(bias)) < 10
    assert coverage[0].min() > 0.88
    assert coverage[1].mean() < coverage[0].mean() - 0.15


def test_limits_only_decide_where_a_value_is_given():
    """受け入れの限りは値を変えず、出す点だけを変える / Acceptance limits select points and leave the values alone."""
    rng = np.random.default_rng(4)
    a = ndi.gaussian_filter(rng.standard_normal((90, 100)), 1.6)
    a = 0.5 + 0.2 * a / a.std()
    b = ndi.shift(a, (0.3, -0.4), order=5, mode="mirror") + 0.04 * rng.standard_normal(a.shape)
    region = np.ones(a.shape, dtype=bool)
    for name, tight, loose in (("residual_limit", 0.27, 0.9), ("motion_tolerance_px", 0.004, 0.5)):
        few, many = (fs.dic_displacement(a, b, region=region, **{name: v}) for v in (tight, loose))
        assert 0 < few["valid"].sum() < many["valid"].sum()
        both = few["valid"] & many["valid"]
        assert both.sum() > 100
        np.testing.assert_allclose(few["u"][both], many["u"][both], atol=0.02)
    y, x = np.mgrid[:60, :60].astype(float)
    u = 0.001 * x
    u[(x.astype(int) % 3 > 0) & (y > 20)] = np.nan
    given = [np.isfinite(fs.strain_from_displacement(u, 0 * u, 15, "green", region=np.ones(u.shape, bool), min_fraction=q)[0]).sum() for q in (0.1, 0.6)]
    assert given[0] > given[1] > 0
