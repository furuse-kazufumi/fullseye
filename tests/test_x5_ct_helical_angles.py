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


def test_explicit_irregular_angles_partition_the_declared_arc():
    irregular = ctscan.ct_scan_geometry(
        scan="parallel", angles_deg=[0.0, 1.0, 2.0, 359.0],
        n_views=99, n_u=32, n_v=1, vol_shape=(1, 16, 16),
    )
    assert np.rad2deg(irregular["view_steps"]).tolist() == pytest.approx(
        [1.0, 1.0, 179.0, 179.0]
    )
    assert irregular["view_steps"].sum() == pytest.approx(
        np.deg2rad(irregular["arc_deg"])
    )

    regular = ctscan.ct_scan_geometry(
        scan="parallel", angles_deg=[0.0, 10.0, 20.0, 30.0],
        n_u=32, n_v=1, vol_shape=(1, 16, 16),
    )
    assert np.rad2deg(regular["view_steps"]).tolist() == pytest.approx(
        [10.0, 10.0, 10.0, 10.0]
    )


def test_irregular_angle_fdk_scale_matches_the_declared_arc():
    geometry = ctscan.ct_scan_geometry(
        scan="parallel", angles_deg=[0.0, 1.0, 2.0, 359.0],
        n_views=99, n_u=32, n_v=1, vol_shape=(1, 16, 16),
    )
    volume = np.ones((1, 16, 16), dtype=np.float64)
    projections = ctscan.ct_forward_project(volume, geometry, device="cpu")
    raw = ctscan.fdk_reconstruct(projections, geometry, device="cpu")
    reference_geometry = dict(geometry)
    reference_geometry["view_steps"] = geometry["view_steps"] * (
        np.deg2rad(geometry["arc_deg"]) / geometry["view_steps"].sum()
    )
    reference = ctscan.fdk_reconstruct(
        projections, reference_geometry, device="cpu"
    )
    assert raw.mean() / reference.mean() == pytest.approx(1.0, rel=1e-12)
