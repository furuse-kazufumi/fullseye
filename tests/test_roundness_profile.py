"""Signed polar truth and coverage limits / 符号つきの極座標真値と角度被覆の限界。"""
import numpy as np
import pytest

import fullseye as fs
import measure


def _outline(theta, deviation, center=(31.5, 72.25)):
    return np.asarray(center) + (40.0 + deviation)[:, None] * np.c_[np.sin(theta), np.cos(theta)]


@pytest.mark.parametrize("lobes", [2, 3, 5])
def test_roundness_profile_signed_truth(lobes):
    theta = np.arange(360) * (np.pi / 180)
    truth = 2.5 * np.cos(lobes * theta)
    points = _outline(theta, truth)
    r = fs.ledger.roundness_profile(np.vstack([points[::-1], points[0]]), source_max_order=lobes)
    assert r["status"] == "ok"
    assert r["reference_circle"] == "geometric_least_squares"
    np.testing.assert_allclose(r["center_rc"], [31.5, 72.25], atol=1e-7)
    assert r["radius_px"] == pytest.approx(40.0, abs=1e-7)
    actual_angle = np.deg2rad(r["angle_deg"])
    signed = 2.5 * np.cos(lobes * actual_angle)
    np.testing.assert_allclose(r["deviation_px"], signed, atol=1e-7)
    np.testing.assert_allclose(r["deviation_pct"], signed * 2.5, atol=1e-7)
    assert r["peak_to_valley_px"] == pytest.approx(5.0, abs=1e-7)
    assert r["rms_px"] == pytest.approx(2.5 / np.sqrt(2.0), abs=1e-7)
    assert r["lobe_count"] == lobes
    assert r["missing_arcs_deg"].shape == (0, 2)
    assert r["waviness_resolved"] is (lobes > 3)
    np.testing.assert_allclose(r["form_px"], signed if lobes <= 3 else 0., atol=1e-7)
    np.testing.assert_allclose(r["waviness_px"], signed if lobes > 3 else 0., atol=1e-7)
    np.testing.assert_allclose(r["residual_px"], 0., atol=1e-7)


def test_roundness_profile_uneven_samples_and_noise_resolve_only_measured_waviness():
    angles = np.unique(np.r_[np.arange(0., 360., 3.), np.arange(6., 33., .15)])
    theta = np.deg2rad(angles)
    truth = 1.8 * np.sin(3 * theta) - 0.26 * np.cos(5 * theta)
    noise = np.random.default_rng(142).normal(0., 0.08, theta.size)
    r = fs.roundness_profile(_outline(theta, truth + noise), source_max_order=5)
    np.testing.assert_allclose(r["center_rc"], [31.5, 72.25], atol=0.06)
    actual = np.deg2rad(r["angle_deg"])
    np.testing.assert_allclose(r["form_px"], 1.8 * np.sin(3 * actual), atol=0.1)
    np.testing.assert_allclose(r["waviness_px"], -0.26 * np.cos(5 * actual), atol=0.08)
    assert r["lobe_count_candidate"] == 3
    assert r["lobe_count"] is None and r["waviness_resolved"] is None
    assert np.std(r["residual_px"]) == pytest.approx(0.08, abs=0.02)


@pytest.mark.parametrize("scale", [1e-110, 1., 1e110])
def test_roundness_profile_reports_stray_input_rows_and_preserves_raw_span(scale):
    theta = (np.arange(360) + 0.3) * (2 * np.pi / 360)
    truth = -1.7 * np.sin(5 * theta)
    contaminated = truth.copy()
    contaminated[[47, 248]] += [12., -9.]
    points = _outline(theta, contaminated)
    permutation = np.random.default_rng(713).permutation(len(theta))
    supplied = np.ma.array(np.vstack([points[permutation], points[248], [np.inf, 1.]]) * scale)
    supplied[-1, 1] = np.ma.masked
    result = fs.roundness_profile(supplied, source_max_order=5)
    expected_rows = np.r_[np.flatnonzero(np.isin(permutation, [47, 248])), 360]
    np.testing.assert_array_equal(result["stray_indices"], expected_rows)
    assert result["status"] == "stray_points" and result["coverage_status"] == "ok"
    assert result["roundness_confirmed"] is False
    np.testing.assert_allclose(result["center_rc"] / scale, [31.5, 72.25], atol=1e-7)
    assert result["radius_px"] / scale == pytest.approx(40., abs=1e-7)
    raw_radial = np.linalg.norm(points - result["center_rc"] / scale, axis=1)
    assert result["peak_to_valley_px"] / scale == pytest.approx(np.ptp(raw_radial), abs=1e-10)
    assert result["peak_to_valley_px"] / scale == pytest.approx(np.ptp(contaminated), abs=3e-6)
    assert result["inlier_peak_to_valley_px"] / scale == pytest.approx(3.4, abs=.002)
    actual = np.deg2rad(result["angle_deg"])
    assert len(actual) == 358
    np.testing.assert_allclose(result["waviness_px"] / scale, -1.7 * np.sin(5 * actual), atol=3e-6)
    assert result["fitted_peak_to_valley_px"] / scale == pytest.approx(3.4, abs=.002)


def test_roundness_profile_corrects_circle_after_a_cluster_crosses_the_seam():
    theta = np.deg2rad(np.arange(360.))
    contaminated = (np.arange(360) < 18) | (np.arange(360) >= 342)
    noise = np.random.default_rng(142).normal(0., .04, len(theta))
    radial = 1.2 * np.sin(11 * theta + .3) + noise - 14.0 * contaminated
    result = fs.roundness_profile(_outline(theta, radial), max_order=12, source_max_order=11)
    np.testing.assert_array_equal(result["stray_indices"], np.flatnonzero(contaminated))
    assert result["status"] == "stray_points"
    assert result["coverage_status"] == "partial_outline"
    np.testing.assert_allclose(result["missing_arcs_deg"], [[341., 378.]], atol=.1)
    np.testing.assert_allclose(result["center_rc"], [31.5, 72.25], atol=.06)
    assert result["radius_px"] == pytest.approx(40., abs=.05)
    assert result["roundness_confirmed"] is False and result["lobe_count"] is None


@pytest.mark.parametrize(("sigma", "confirmed"), [(.08, True), (2.3, False)])
def test_roundness_profile_separates_fitted_span_from_noise(sigma, confirmed):
    theta = np.deg2rad(np.arange(540.) * 2 / 3)
    noise = np.random.default_rng(5819).normal(0., sigma, len(theta))
    truth = 1.1 * np.sin(7 * theta)
    result = fs.roundness_profile(_outline(theta, truth + noise), source_max_order=7)
    assert result["status"] == "ok" and result["stray_indices"].size == 0
    assert result["noise_px"] == pytest.approx(sigma, rel=.14)
    assert result["peak_to_valley_px"] == result["inlier_peak_to_valley_px"]
    fitted = result["fitted_peak_to_valley_px"]
    uncertainty = result["peak_to_valley_uncertainty_px"]
    assert abs(fitted - 2.2) <= uncertainty
    assert result["roundness_confirmed"] is confirmed
    assert bool(fitted > uncertainty) is confirmed
    if not confirmed:
        assert result["peak_to_valley_px"] > 3 * fitted


@pytest.mark.parametrize("count", [49, 73])
def test_roundness_profile_withholds_roundness_for_localized_sparse_departures(count):
    theta = np.arange(count) * (2 * np.pi / count)
    noise = np.random.default_rng(104).normal(0., .85, count)
    contamination = (np.arange(count) >= 10) & (np.arange(count) < 10 + count // 10)
    result = fs.roundness_profile(_outline(theta, noise + 12. * contamination), source_max_order=5,
                                 max_gap_deg=45.)
    assert result["coverage_status"] == "ok"
    assert result["peak_to_valley_px"] > 10.
    assert result["roundness_confirmed"] is False


def test_roundness_profile_keeps_both_noise_indistinguishable_lobe_candidates():
    theta = np.deg2rad(np.arange(360.))
    noise = np.random.default_rng(2851).normal(0., .15, len(theta))
    result = fs.roundness_profile(_outline(theta, 2.2 * np.sin(3 * theta) - 2.13 * np.cos(7 * theta) + noise),
                                  source_max_order=7)
    assert result["status"] == "ok" and result["roundness_confirmed"] is True
    assert result["lobe_count"] is None and result["waviness_resolved"] is None
    assert set(result["lobe_count_candidates"]) == {3, 7}
    assert result["lobe_count_candidates"][0] == result["lobe_count_candidate"]


@pytest.mark.parametrize("max_order", [8, 15])
def test_roundness_profile_never_clips_a_smooth_high_order_lobe(max_order):
    theta = np.deg2rad(np.arange(180.) * 2.)
    truth = -2.2 * np.cos(15 * theta)
    result = fs.roundness_profile(_outline(theta, truth), max_order=max_order, source_max_order=15)
    assert result["status"] == "ok" and result["stray_indices"].size == 0
    assert result["deviation_px"].min() == pytest.approx(-2.2, abs=1e-7)
    assert result["deviation_px"].max() == pytest.approx(2.2, abs=1e-7)
    assert result["roundness_confirmed"] is (max_order == 15)


def test_roundness_profile_preserves_a_smooth_lobe_with_clustered_bearings():
    rng = np.random.default_rng(9)
    theta = np.r_[2 * np.pi * (np.arange(69) + rng.uniform(-.42, .42, 69)) / 69,
                  rng.uniform(0., .4, 34)]
    truth = 3. * np.cos(6 * theta + .3) + .93 * np.sin(2 * theta)
    result = fs.roundness_profile(_outline(theta, truth), source_max_order=6)
    assert result["status"] == "ok" and result["stray_indices"].size == 0
    assert len(result["angle_deg"]) == len(theta)
    assert result["harmonic_amplitude_px"][6] == pytest.approx(3., abs=.001)


def test_roundness_profile_reports_gap_across_seam_without_filling_it():
    angles = np.arange(25., 331.)
    theta = np.deg2rad(angles)
    r = fs.roundness_profile(_outline(theta, 2.0 * np.cos(5 * theta)), max_order=6,
                             source_max_order=5)
    assert r["status"] == "partial_outline"
    assert len(r["angle_deg"]) == angles.size
    assert r["angle_deg"].min() > 24. and r["angle_deg"].max() < 331.
    np.testing.assert_allclose(r["missing_arcs_deg"], [[330., 385.]], atol=0.5)
    assert r["highest_resolved_order"] == 3
    assert r["lobe_count"] is None and r["waviness_resolved"] is None
    assert r["lobe_count_candidate"] == 5
    assert r["harmonic_amplitude_px"][5] == pytest.approx(2.0, abs=0.03)
    assert r["roundness_confirmed"] is False


def test_roundness_profile_drops_rows_with_any_masked_coordinate():
    theta = (np.arange(541) + .273) * (2 * np.pi / 541)
    unit = np.c_[np.sin(theta), np.cos(theta)]
    circle = np.array([132.17, -881.29]) + 86.3 * unit
    outlier = circle.copy()
    outlier[73] += 720.0 * unit[73]
    masked = np.ma.array(outlier, mask=np.zeros_like(outlier, dtype=bool))
    masked.mask[73, 0] = True
    result = fs.roundness_profile(masked, source_max_order=0)
    expected = fs.roundness_profile(np.delete(circle, 73, axis=0), source_max_order=0)
    assert result["deviation_px"].tobytes() == expected["deviation_px"].tobytes()
    assert result["rms_px"] < 1e-12
    assert result["lobe_count_candidate"] == 0 and result["lobe_count"] is None
    masked.data[73, 1] = np.inf
    assert fs.roundness_profile(masked)["rms_px"] == result["rms_px"]


def test_roundness_profile_refuses_too_few_usable_points_after_masking():
    points = np.ma.array([[0, 0], [0, 1], [1, 0]], mask=[[0, 0], [0, 0], [0, 1]])
    with pytest.raises(ValueError, match="needs >= 3 distinct usable points to fit; got 2"):
        fs.roundness_profile(points)


@pytest.mark.parametrize(("bearings", "physical_order", "candidate"), [(20, 12, 8), (18, 15, 3)])
def test_roundness_profile_reports_sparse_alias_even_without_missing_arcs(bearings, physical_order, candidate):
    theta = (np.arange(bearings) + .289) * (2 * np.pi / bearings)
    points = _outline(theta, 3.1 * np.cos(physical_order * theta + .54))
    profile = fs.roundness_profile(points, source_max_order=physical_order)
    assert profile["highest_resolved_order"] == (bearings - 1) // 2
    assert profile["missing_arcs_deg"].size == 0
    assert profile["harmonic_amplitude_px"][candidate] == pytest.approx(3.1, rel=1e-7)
    assert profile["lobe_count_candidate"] == candidate
    assert profile["lobe_count"] is None and profile["waviness_resolved"] is None


def test_roundness_profile_needs_an_independent_band_limit_even_for_dense_bearings():
    theta = np.arange(120) * (2 * np.pi / 120)
    low = _outline(theta, 2.4 * np.cos(3 * theta - .7))
    high = _outline(theta, 2.4 * np.cos(117 * theta + .7))
    np.testing.assert_allclose(low, high, atol=2e-12, rtol=0)
    for points in (low, high):
        result = fs.roundness_profile(points)
        assert result["lobe_count_candidate"] == 3
        assert result["lobe_count"] is None and result["waviness_resolved"] is None
    assert fs.roundness_profile(low, source_max_order=3)["lobe_count"] == 3
    assert fs.roundness_profile(high, source_max_order=117)["lobe_count"] is None


def test_roundness_profile_flags_provisional_geometry_on_a_noisy_short_arc():
    theta = np.deg2rad(np.linspace(17., 17.9, 193))
    noise = np.random.default_rng(71452).normal(0., .06, len(theta))
    points = np.array([85.0625, -273.375]) + (67.0 + noise)[:, None] * np.c_[np.sin(theta), np.cos(theta)]
    result = fs.roundness_profile(points, source_max_order=0)
    assert result["status"] == "insufficient_coverage"
    assert result["lobe_count"] is None and result["waviness_resolved"] is None
    assert result["missing_arcs_deg"][0, 1] - result["missing_arcs_deg"][0, 0] > 180.0


@pytest.mark.parametrize("radius", [1e-170, 1e-160, 1e155])
def test_roundness_profile_scales_before_fitting(radius):
    theta = (np.arange(541) + .273) * (2 * np.pi / 541)
    amplitude = radius * 1e-4
    points = (radius + amplitude * np.cos(5 * theta + .54))[:, None] * np.c_[np.sin(theta), np.cos(theta)]
    profile = fs.roundness_profile(points)
    assert profile["radius_px"] == pytest.approx(radius, rel=1e-12, abs=0)
    assert profile["peak_to_valley_px"] == pytest.approx(2 * amplitude, rel=1e-4, abs=0)
    assert profile["rms_px"] == pytest.approx(amplitude / np.sqrt(2), rel=1e-10, abs=0)
    expected = amplitude * np.cos(5 * np.deg2rad(profile["angle_deg"]) + .54)
    # The deviation is a difference of two lengths of the size of the radius, and the fit stops at a finite step: its error is a part of the
    # radius (1e-13 of it was measured), not of the amplitude, which is only 1e-4 of the radius here. 1e-12 of the radius is 1e-8 of the amplitude.
    # 偏差は半径ほどの長さどうしの差で、当てはめも有限の歩みで止まる。誤差は振幅でなく半径に対して決まる(実測で半径の 1e-13)。
    np.testing.assert_allclose(profile["deviation_px"] / radius, expected / radius, atol=1e-12, rtol=0)


def test_roundness_profile_reports_unavailable_harmonics_for_weak_coverage():
    for degrees in (np.arange(0., 360., 40.), np.arange(30., 80.)):
        theta = np.deg2rad(degrees)
        r = fs.roundness_profile(_outline(theta, np.zeros(theta.size)))
        assert r["waviness_px"] is None and r["lobe_count"] is None
        assert r["noise_px"] is None and r["peak_to_valley_uncertainty_px"] is None
        assert r["roundness_confirmed"] is False
        np.testing.assert_allclose(r["deviation_px"], 0., atol=1e-7)
        assert r["missing_arcs_deg"].size > 0
    theta = np.deg2rad(np.arange(360.))
    r = fs.roundness_profile(_outline(theta, np.zeros(theta.size)), source_max_order=0)
    assert r["lobe_count"] == 0 and r["waviness_resolved"] is False


@pytest.mark.parametrize(("invalid", "options", "message"), [
    (np.zeros(3), {}, r"\(N, 2\)"),
    (np.zeros((2, 2)), {}, "needs >= 3"),
    ([[0., 0.], [1., 1.], [np.inf, 2.]], {}, "non-finite"),
    ([[0., 0.], [1., 1.], [2., 2.]], {}, "collinear"),
    (np.zeros((3, 2)), {}, "needs >= 3"),
    (np.ones((3, 2), complex), {}, "must be real"),
    (None, {"form_order": False}, "form_order"),
    (None, {"max_order": 3}, "max_order"),
    (None, {"max_order": 3.5}, "max_order"),
    (None, {"form_order": 0}, "form_order"),
    (None, {"max_gap_deg": 181}, "max_gap_deg"),
    (None, {"max_gap_deg": 0}, "max_gap_deg"),
    (None, {"max_gap_deg": np.nan}, "max_gap_deg"),
    (None, {"max_gap_deg": None}, "max_gap_deg"),
    (None, {"source_max_order": False}, "source_max_order"),
    (None, {"source_max_order": 8.5}, "source_max_order"),
    (None, {"source_max_order": -1}, "source_max_order"),
])
def test_roundness_profile_rejects_invalid_inputs(invalid, options, message):
    theta = np.deg2rad(np.arange(360.))
    good = _outline(theta, -2.0 * np.cos(2 * theta))
    with pytest.raises(ValueError, match=message):
        fs.roundness_profile(good if invalid is None else invalid, **options)
    assert fs.roundness_profile(good)["deviation_px"].min() == pytest.approx(-2.0)


def test_roundness_profile_refuses_unusable_circle_results(monkeypatch):
    theta = np.deg2rad(np.arange(360.))
    good = _outline(theta, np.zeros(theta.size), center=(0., 0.))
    assert fs.roundness_profile(good)["radius_px"] == pytest.approx(40.)
    monkeypatch.setattr(measure, "fit_circle_geometric",
                        lambda _: {"converged": False})
    with pytest.raises(ValueError, match="did not converge"):
        fs.roundness_profile(good)
    monkeypatch.setattr(measure, "fit_circle_geometric",
                        lambda _: {"converged": True, "cy": 0., "cx": 0., "r": 40.})
    monkeypatch.setattr(measure, "_refine_circle", lambda *args: {"converged": False})
    with pytest.raises(ValueError, match="did not converge"):
        fs.roundness_profile(good)
    monkeypatch.setattr(measure, "_refine_circle",
                        lambda *args: {"converged": True, "cy": 0., "cx": 0., "r": 1.})
    with pytest.raises(ValueError, match="bearing is undefined"):
        fs.roundness_profile(np.vstack([good, [0., 0.]]))
