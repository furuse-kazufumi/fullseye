import numpy as np
import pytest

import lighttransport as lt


def test_tof_transport_depth_rejects_a_completely_black_transport():
    profile = lt.groove_profile("vgroove", 8, angle_deg=90.0)
    transport = lt.transport_matrix_radiosity(profile, albedo=0.0, n_bounces=0)
    with pytest.raises(ValueError, match="no direct optical signal"):
        lt.tof_transport_depth(transport, camera_xz=(0.0, 1.0),
                               modulation_hz=20e6, n_bounces=0)


def test_tof_transport_depth_marks_only_directly_unlit_patches_invalid():
    profile = lt.groove_profile("vgroove", 8, angle_deg=90.0)
    albedo = np.full(8, 0.5)
    albedo[0] = 0.0
    transport = lt.transport_matrix_radiosity(profile, albedo=albedo, n_bounces=0)
    out = lt.tof_transport_depth(transport, camera_xz=(0.0, 1.0), n_bounces=0)
    assert np.isnan(out["depth"][0]) and np.isnan(out["bias"][0]) and np.isnan(out["ratio"][0])
    for key in ("depth", "true_depth", "bias", "direct_amplitude", "global_amplitude", "ratio"):
        assert np.isfinite(out[key][1:]).all(), key
