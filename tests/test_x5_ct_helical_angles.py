import numpy as np
import pytest

import ctscan


def test_helical_geometry_uses_explicit_angles_for_views_and_table_positions():
    requested = np.array([0.0, 10.0, 40.0])
    geom = ctscan.ct_scan_geometry(
        scan="helical",
        angles_deg=requested,
        n_views=7,
        n_u=16,
        n_v=8,
        vol_shape=(8, 16, 16),
        pitch=0.5,
    )
    assert geom["n_views"] == requested.size
    assert np.allclose(np.rad2deg(geom["angles_rad"]), requested)
    assert np.allclose(np.rad2deg(geom["view_steps"]), [10.0, 20.0, 30.0])
    assert np.allclose(geom["source"][:, 2], geom["det_center"][:, 2])
    assert np.allclose(np.diff(geom["source"][:, 2]),
                       np.diff(geom["angles_rad"]) * np.ptp(geom["source"][:, 2])
                       / np.ptp(geom["angles_rad"]))


def test_helical_turns_cannot_be_silently_ignored_with_explicit_angles():
    with pytest.raises(ValueError, match="turns"):
        ctscan.ct_scan_geometry(
            scan="helical",
            angles_deg=[0.0, 10.0, 40.0],
            turns=2.0,
            n_u=16,
            n_v=8,
            vol_shape=(8, 16, 16),
        )
