"""瞳の標本の環の数 ``rings`` を確かめる(2026-12-22)/ The pupil sample's ring count is validated.

``spot_stats`` / ``spot_diagram`` (and every op that builds its pupil with ``raytrace._pupil_grid``) took
``rings`` <= 0 and traced the chief ray alone, so a lens with spherical aberration reported an RMS spot of 0.
A fractional count (2.5) put the outermost ring at 0.8 of the pupil radius and under-reported the spot, and
``noncoaxial_spot`` / ``ghost_analysis`` truncated 0.5 to 0 rings the same way. Every such op now refuses a
count that is not a whole number >= 1 with a ``ValueError`` that names the op.

★Each refusal is paired with a test that the documented use (whole numbers >= 1, also as ``6.0`` or a NumPy
integer) returns exactly the numbers it returned before the fix.
"""
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import raytrace as RT  # noqa: E402
import raytrace3d as R3  # noqa: E402

INF = float("inf")
BAD_RINGS = [0, -1, -3, 0.5, 2.5, float("nan"), INF, True, False, np.bool_(True), "3", None, [2]]


def _singlet():
    """f = 100 mm plano-convex singlet at F/4, stop on the first surface: about 0.13 mm RMS on axis."""
    return RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 12.5},
                           {"R": INF, "t": None, "n": 1.0}], stop=0)


OPS = {
    "spot_stats": lambda s, r: RT.spot_stats(s, field=0.0, rings=r),
    "spot_diagram": lambda s, r: RT.spot_diagram(s, field=0.0, rings=r),
    "ray_bundle": lambda s, r: RT.ray_bundle(s, field=0.0, rings=r),
    "ray_aiming": lambda s, r: RT.ray_aiming(s, field=0.0, rings=r),
    "set_vignetting": lambda s, r: RT.set_vignetting(s, fields=[0.0], rings=r),
    "chromatic_shift": lambda s, r: RT.chromatic_shift(s, rings=r),
    "tolerance_analysis": lambda s, r: RT.tolerance_analysis(s, trials=1, rings=r),
    "noncoaxial_trace": lambda s, r: R3.noncoaxial_trace(s, rings=r),
    "noncoaxial_spot": lambda s, r: R3.noncoaxial_spot(s, rings=r),
    "ghost_analysis": lambda s, r: R3.ghost_analysis(s, rings=r),
    "ghost_path": lambda s, r: R3.ghost_path(s, i=0, j=1, rings=r),
    "ghost_image": lambda s, r: R3.ghost_image(s, size=16, rings=r),
}


# --------------------------------------------------------------------------- #
# (a) refused now; accepted (and wrong) before
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("rings", [0, -1, -2])
def test_spot_stats_refuses_no_ring_instead_of_a_zero_spot(rings):
    """The reported case: before the fix this returned rms_radius 0.0 from the chief ray alone."""
    with pytest.raises(ValueError, match=r"spot_stats: rings must be a whole number >= 1"):
        RT.spot_stats(_singlet(), field=0.0, rings=rings)


@pytest.mark.parametrize("rings", [0, -2])
def test_spot_diagram_refuses_no_ring_instead_of_one_point(rings):
    """Before the fix: shape (1, 2), the chief ray at (0, 0)."""
    with pytest.raises(ValueError, match=r"spot_diagram: rings must be a whole number >= 1"):
        RT.spot_diagram(_singlet(), field=0.0, rings=rings)


def test_fractional_rings_no_longer_shrink_the_pupil():
    """2.5 rings put the rings at 0.4 and 0.8 of the pupil: RMS 0.0892 mm, half of the 2-ring 0.1772 mm."""
    with pytest.raises(ValueError, match=r"spot_stats: rings must be a whole number >= 1 .*got 2\.5"):
        RT.spot_stats(_singlet(), field=0.0, rings=2.5)


@pytest.mark.parametrize("rings", BAD_RINGS, ids=repr)
@pytest.mark.parametrize("op", sorted(OPS))
def test_every_pupil_op_refuses_a_bad_ring_count_and_names_itself(op, rings):
    with pytest.raises(ValueError, match=r"^%s: rings must be a whole number >= 1" % op):
        OPS[op](_singlet(), rings)


@pytest.mark.parametrize("kind", ["hexapolar", "grid"])
@pytest.mark.parametrize("rings", [0, -1, 1.5])
def test_the_pupil_grid_itself_refuses_so_other_callers_fail_closed(kind, rings):
    """``lens_gpu`` / ``lensmerit`` / ``lensopt`` / ``lensimage`` build their pupil with ``_pupil_grid`` too."""
    with pytest.raises(ValueError, match=r"rings must be a whole number >= 1"):
        RT._pupil_grid(rings, kind)


def test_op_run_refuses_with_the_reason():
    """The ledger entry (``op_run``, which the MCP server's graph runner reaches) gets the same ValueError."""
    import opassist
    with pytest.raises(ValueError, match=r"spot_stats: rings must be a whole number >= 1 .*got 0"):
        opassist.run("spot_stats", _singlet(), field=0.0, rings=0)


# --------------------------------------------------------------------------- #
# (b) the documented use returns the same numbers as before the fix
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("rings, rms, n_rays", [
    (1, 0.2057218912511338, 7),
    (2, 0.17723345532611537, 19),
    (3, 0.15926736141097775, 37),
    (8, 0.13035932577693105, 217),
    (60, 0.11288900205734263, 10981),
    (6.0, 0.13667164230325834, 127),
    (np.int64(4), 0.1485236254299593, 61),
    (np.float64(2.0), 0.17723345532611537, 19),
])
def test_spot_stats_whole_ring_counts_are_unchanged(rings, rms, n_rays):
    st = RT.spot_stats(_singlet(), field=0.0, rings=rings)
    assert st["n_rays"] == n_rays == 3 * int(rings) * (int(rings) + 1) + 1
    assert st["rms_radius"] == pytest.approx(rms, rel=1e-12)
    assert st["geo_radius"] == pytest.approx(0.22220503886411, rel=1e-12)


def test_spot_stats_default_off_axis_is_unchanged():
    st = RT.spot_stats(_singlet(), field=5.0)
    assert st["n_rays"] == 192
    assert st["rms_radius"] == pytest.approx(0.19631293232874034, rel=1e-12)
    assert st["geo_radius"] == pytest.approx(0.36159512861320986, rel=1e-12)


def test_spot_diagram_and_bundles_are_unchanged():
    s = _singlet()
    xy = RT.spot_diagram(s, field=5.0, rings=3)
    assert xy.shape == (27, 2)
    assert float(np.abs(xy).sum()) == pytest.approx(5.839355916775783, rel=1e-12)
    assert RT.spot_diagram(s, field=0.0, rings=1.0).shape == (7, 2)
    assert RT.ray_bundle(s, field=0.0, rings=2, kind="grid")["image_xy"].shape == (13, 2)
    assert RT.ray_aiming(s, field=0.0)["n_rays"] == 217


def test_other_pupil_ops_are_unchanged():
    s = _singlet()
    assert RT.chromatic_shift(s, rings=4)["rms_polychromatic"] == pytest.approx(0.14852362542995934, rel=1e-12)
    assert RT.tolerance_analysis(s, trials=3, rings=3)["nominal"]["rms_spot"] == \
        pytest.approx(0.15439740092142085, rel=1e-12)
    vs = RT.set_vignetting(s, fields=[0.0], rings=3)["vignetting_set"]
    assert (vs["rings"], vs["n_checked"]) == (3, 4)
    assert R3.noncoaxial_spot(s, rings=6)["rms_radius"] == pytest.approx(0.13667164230325834, rel=1e-12)
    assert R3.noncoaxial_spot(s, rings=6.0)["rms_radius"] == pytest.approx(0.13667164230325834, rel=1e-12)
    assert len(R3.noncoaxial_trace(s, rings=4)["fields"]) == 1
    g = R3.ghost_analysis(s, rings=6)["ghosts"][0]
    assert g["radius_mm"] == pytest.approx(74.47602486410047, rel=1e-12)
    assert R3.ghost_analysis(s, rings=3)["ghosts"][0]["radius_mm"] == pytest.approx(82.88310070277433, rel=1e-12)


def test_noncoaxial_trace_keeps_its_upper_limit():
    with pytest.raises(ValueError, match=r"noncoaxial_trace: rings must be <= 40"):
        R3.noncoaxial_trace(_singlet(), rings=41)
