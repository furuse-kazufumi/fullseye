"""真円度と欠測・外れ点を示す / Measure roundness and flag missing and stray samples.

Run with ``py -3.11 examples/roundness_profile.py``.
"""
from __future__ import annotations

import numpy as np

import fullseye as fs


def main():
    angles = np.arange(360.)
    theta = np.deg2rad(angles)
    center = (51.5, 77.25)
    radius = 60.
    form = 2.1 * np.cos(2. * theta)
    wave = -1.1 * np.cos(5. * theta)
    points = np.column_stack((
        center[0] + (radius + form + wave) * np.sin(theta),
        center[1] + (radius + form + wave) * np.cos(theta),
    ))
    result = fs.ledger.roundness_profile(points, source_max_order=5)
    measured_angle = np.deg2rad(result["angle_deg"])
    np.testing.assert_allclose(result["center_rc"], center, atol=0.02)
    np.testing.assert_allclose(result["radius_px"], radius, atol=0.02)
    np.testing.assert_allclose(result["form_px"], 2.1 * np.cos(2. * measured_angle), atol=0.03)
    np.testing.assert_allclose(result["waviness_px"], -1.1 * np.cos(5. * measured_angle), atol=0.03)
    assert result["lobe_count"] == 2 and result["waviness_resolved"]

    gap = fs.roundness_profile(points[(angles >= 25.) & (angles <= 330.)], source_max_order=5)
    assert gap["status"] == "partial_outline"
    np.testing.assert_allclose(gap["missing_arcs_deg"], [[330., 385.]], atol=1.0)
    assert gap["highest_resolved_order"] == 3
    assert gap["lobe_count_candidate"] == 2 and gap["lobe_count"] is None
    assert gap["waviness_resolved"] is None

    burr = points.copy()
    burr[73] += 12. * np.array([np.sin(theta[73]), np.cos(theta[73])])
    screened = fs.roundness_profile(burr, source_max_order=5)
    np.testing.assert_array_equal(screened["stray_indices"], [73])
    raw = form + wave
    expected = raw.copy()
    expected[73] += 12.
    assert screened["status"] == "stray_points" and screened["roundness_confirmed"] is False
    np.testing.assert_allclose(screened["peak_to_valley_px"], np.ptp(expected), atol=.03)
    np.testing.assert_allclose(screened["inlier_peak_to_valley_px"], np.ptp(raw), atol=.03)

    print(f"Reference {result['reference_circle']}, radius {result['radius_px']:.3f} px")
    print(f"Peak to valley {result['peak_to_valley_px']:.3f} px, RMS {result['rms_px']:.3f} px")
    print(f"Dominant lobes {result['lobe_count']}, missing arc {gap['missing_arcs_deg'][0]}, "
          f"gapped sampling resolves through order {gap['highest_resolved_order']}")
    print(f"Burr at input row {screened['stray_indices'][0]}, "
          f"all-point span {screened['peak_to_valley_px']:.3f} px, "
          f"retained span {screened['inlier_peak_to_valley_px']:.3f} px")


if __name__ == "__main__":
    main()
