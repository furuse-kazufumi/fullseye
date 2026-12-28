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
    r = fs.ledger.roundness_profile(np.vstack([points[::-1], points[0]]))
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
    r = fs.roundness_profile(_outline(theta, truth + noise))
    np.testing.assert_allclose(r["center_rc"], [31.5, 72.25], atol=0.06)
    actual = np.deg2rad(r["angle_deg"])
    np.testing.assert_allclose(r["form_px"], 1.8 * np.sin(3 * actual), atol=0.1)
    np.testing.assert_allclose(r["waviness_px"], -0.26 * np.cos(5 * actual), atol=0.08)
    assert r["lobe_count"] == 3 and r["waviness_resolved"] is False
    assert np.std(r["residual_px"]) == pytest.approx(0.08, abs=0.02)


def test_roundness_profile_reports_gap_across_seam_without_filling_it():
    angles = np.arange(25., 331.)
    theta = np.deg2rad(angles)
    r = fs.roundness_profile(_outline(theta, 2.0 * np.cos(5 * theta)), max_order=6)
    assert len(r["angle_deg"]) == angles.size
    assert r["angle_deg"].min() > 24. and r["angle_deg"].max() < 331.
    np.testing.assert_allclose(r["missing_arcs_deg"], [[330., 385.]], atol=0.5)
    assert r["highest_resolved_order"] == 3
    assert r["lobe_count"] is None
    assert r["lobe_count_candidate"] == 5
    assert r["harmonic_amplitude_px"][5] == pytest.approx(2.0, abs=0.03)


def test_roundness_profile_drops_rows_with_any_masked_coordinate():
    theta = (np.arange(541) + .273) * (2 * np.pi / 541)
    unit = np.c_[np.sin(theta), np.cos(theta)]
    circle = np.array([132.17, -881.29]) + 86.3 * unit
    outlier = circle.copy()
    outlier[73] += 720.0 * unit[73]
    masked = np.ma.array(outlier, mask=np.zeros_like(outlier, dtype=bool))
    masked.mask[73, 0] = True
    result = fs.roundness_profile(masked)
    expected = fs.roundness_profile(np.delete(circle, 73, axis=0))
    assert result["deviation_px"].tobytes() == expected["deviation_px"].tobytes()
    assert result["rms_px"] < 1e-12
    assert result["lobe_count"] == 0
    masked.data[73, 1] = np.inf
    assert fs.roundness_profile(masked)["rms_px"] == result["rms_px"]


def test_roundness_profile_refuses_too_few_usable_points_after_masking():
    points = np.ma.array([[0, 0], [0, 1], [1, 0]], mask=[[0, 0], [0, 0], [0, 1]])
    with pytest.raises(ValueError, match="needs >= 3 distinct usable points to fit; got 2"):
        fs.roundness_profile(points)


def test_roundness_profile_reports_sparse_alias_even_without_missing_arcs():
    theta = (np.arange(20) + .289) * (2 * np.pi / 20)
    profile = fs.roundness_profile(_outline(theta, 3.1 * np.cos(12 * theta + .54)))
    assert profile["highest_resolved_order"] == 9
    assert profile["missing_arcs_deg"].size == 0
    assert profile["harmonic_amplitude_px"][8] == pytest.approx(3.1, rel=1e-7)
    assert profile["lobe_count_candidate"] == 8
    assert profile["lobe_count"] is None


def test_roundness_profile_rms_at_tiny_scale():
    theta = (np.arange(541) + .273) * (2 * np.pi / 541)
    amplitude = 1e-164
    points = (1e-160 + amplitude * np.cos(5 * theta + .54))[:, None] * np.c_[np.sin(theta), np.cos(theta)]
    profile = fs.roundness_profile(points)
    assert profile["peak_to_valley_px"] == pytest.approx(2 * amplitude, rel=1e-4, abs=0)
    assert profile["rms_px"] == pytest.approx(amplitude / np.sqrt(2), rel=1e-10, abs=0)


def test_roundness_profile_reports_unavailable_harmonics_for_weak_coverage():
    for degrees in (np.arange(0., 360., 40.), np.arange(30., 80.)):
        theta = np.deg2rad(degrees)
        r = fs.roundness_profile(_outline(theta, np.zeros(theta.size)))
        assert r["waviness_px"] is None and r["lobe_count"] is None
        np.testing.assert_allclose(r["deviation_px"], 0., atol=1e-7)
        assert r["missing_arcs_deg"].size > 0
    theta = np.deg2rad(np.arange(360.))
    r = fs.roundness_profile(_outline(theta, np.zeros(theta.size)))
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
