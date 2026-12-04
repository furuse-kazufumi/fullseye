import numpy as np
import pytest

import ctscan


def test_explicit_ct_angles_reject_a_duplicate_360_degree_endpoint():
    with pytest.raises(ValueError, match="360"):
        ctscan.ct_scan_geometry(
            scan="parallel",
            angles_deg=[0.0, 90.0, 180.0, 270.0, 360.0],
            n_views=99,
            n_u=8,
            n_v=4,
            vol_shape=8,
        )


def test_explicit_ct_angles_at_one_open_turn_keep_the_declared_views():
    geom = ctscan.ct_scan_geometry(
        scan="parallel",
        angles_deg=[0.0, 90.0, 180.0, 270.0],
        n_views=99,
        n_u=8,
        n_v=4,
        vol_shape=8,
    )
    assert geom["n_views"] == 4
    assert geom["arc_deg"] == pytest.approx(360.0)
    assert np.allclose(np.rad2deg(geom["angles_rad"]), [0.0, 90.0, 180.0, 270.0])
