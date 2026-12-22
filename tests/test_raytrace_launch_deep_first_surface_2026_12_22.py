"""raytrace._launch starts a collimated beam in front of a deep first surface (2026-12-22).

Before: a collimated beam started on the plane ``z0 = min(ep_z, 0) - max(10, |ep_z| + 1)``. When the first
surface curves toward the object by more than that (an f/1.4 paraboloid R -200 with ap 70 has an edge sag of
-12.25 mm), the outer rays started *behind* the surface, the intersection had t < 0 and those rays were counted
as vignetted (48 of 217); ``aim="stop"`` could not converge. The workaround was a dummy flat in front.

Truths used here, none of which reads the launch plane:

* a paraboloid mirror images an axial collimated beam stigmatically (closed form: zero spot, zero OPD);
* a curved interface between two equal indices does not bend any ray, so every ray reaches the image plane at
  its own entrance-pupil height (closed form), whatever the interface's decenter or tilt;
* the same system with an air flat placed in front (the old workaround) traces the same rays, so the spot and
  the OPD must agree with it (``opl0`` refers every ray to the plane through the origin).

Pinned: systems the old launch plane already cleared keep the same start plane and the same numbers.
"""
import json
import math
import os

import numpy as np
import pytest

import raytrace as RT

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F14 = {"R": -200.0, "t": None, "n": 1.0, "k": -1.0, "ap": 70.0, "mirror": True}


def _mirror(**extra):
    s = dict(F14)
    s.update(extra)
    return RT.lens_system([s], stop=0)


def _mirror_with_dummy(**extra):
    s = dict(F14)
    s.update(extra)
    return RT.lens_system([{"R": "inf", "t": 30.0, "n": 1.0}, s], stop=1)


def _hubble(dummy):
    with open(os.path.join(ROOT, "fullseye", "optics_gallery", "hubble_ritchey_chretien_f24.json"),
              encoding="utf-8") as fh:
        ls = dict(json.load(fh)["lens_system"])
    if dummy:
        return RT.lens_system(**ls)
    srf = [dict(s) for s in ls["surfaces"]][1:]             # the primary is surface 0 (edge sag about -65 mm)
    return RT.lens_system(srf, stop=0, wavelength_um=ls["wavelength_um"], field=ls["field"])


# ---- (a) failed before the fix ------------------------------------------------------------------------------- #
@pytest.mark.parametrize("aim", ["paraxial", "stop"])
def test_deep_paraboloid_is_stigmatic_on_axis(aim):
    s = _mirror()
    st = RT.spot_stats(s, field=0.0, rings=8, aim=aim)
    assert st["n_vignetted"] == 0
    assert st["n_rays"] == 217
    assert st["rms_radius"] < 1e-9
    px, py, w, v = RT.opd_samples(s, field=0.0, size=32, aim=aim)
    assert int(v.sum()) > 700
    assert float(np.max(np.abs(w[v]))) < 1e-8


def test_launch_plane_clears_the_edge_sag():
    b = RT.ray_bundle(_mirror(), field=0.0, rings=8)
    z = b["points"][:, 0, 2]
    assert z.shape == (217,)
    edge_sag = -70.0 ** 2 / (2.0 * 200.0)                   # paraboloid: z = -r^2 / (2|R|) = -12.25 mm
    assert float(np.max(z)) <= edge_sag - 1.0 + 1e-9
    assert float(np.ptp(z)) == 0.0                           # still one plane


@pytest.mark.parametrize("extra,field", [({}, 0.0), ({}, 3.0), ({"tilt": (1.0, 0.0)}, 0.0),
                                         ({"tilt": (1.0, -0.5), "decenter": (0.5, 1.0)}, 2.0)])
@pytest.mark.parametrize("aim", ["paraxial", "stop"])
def test_matches_the_dummy_flat_workaround(extra, field, aim):
    a = RT.spot_stats(_mirror(**extra), field=field, rings=8, aim=aim)
    b = RT.spot_stats(_mirror_with_dummy(**extra), field=field, rings=8, aim=aim)
    assert a["n_vignetted"] == b["n_vignetted"]
    assert a["n_rays"] == b["n_rays"]
    for k in ("rms_radius", "centroid_x", "centroid_y", "chief_y"):
        assert a[k] == pytest.approx(b[k], rel=1e-9, abs=1e-9), k
    pa = RT.opd_samples(_mirror(**extra), field=field, size=24, aim=aim)
    pb = RT.opd_samples(_mirror_with_dummy(**extra), field=field, size=24, aim=aim)
    assert np.array_equal(pa[3], pb[3])
    assert int(pa[3].sum()) > 300
    np.testing.assert_allclose(pa[2][pa[3]], pb[2][pb[3]], rtol=0.0, atol=1e-6)    # waves


@pytest.mark.parametrize("field", [0.0, 0.1])
def test_hubble_without_the_dummy_flat(field):
    a = RT.spot_stats(_hubble(False), field=field, rings=8)
    b = RT.spot_stats(_hubble(True), field=field, rings=8)
    assert a["n_vignetted"] == b["n_vignetted"]
    assert a["rms_radius"] == pytest.approx(b["rms_radius"], rel=1e-9)
    assert a["centroid_y"] == pytest.approx(b["centroid_y"], rel=1e-9, abs=1e-9)


@pytest.mark.parametrize("extra", [{}, {"decenter": (3.0, -2.0)}, {"tilt": (2.0, -1.0)},
                                   {"asph": (-1e-6,)}])
@pytest.mark.parametrize("field", [0.0, 3.0])
def test_no_aperture_on_a_deep_first_surface(extra, field):
    # an interface between two equal indices (sag -12.5 mm at r = 50) and no ap of its own: rays pass straight
    s0 = {"R": -100.0, "t": 5.0, "n": 1.0, "k": -1.0}
    s0.update(extra)
    s = RT.lens_system([s0, {"R": "inf", "t": 50.0, "n": 1.0, "ap": 50.0}], stop=1)
    b = RT.ray_bundle(s, field=field, rings=8)
    assert int(b["valid"].sum()) == 217
    th = math.radians(field)
    ep_z = RT.paraxial_trace(s)["ep_position"]
    want_x = b["pupil"][:, 0] * 50.0
    want_y = b["pupil"][:, 1] * 50.0 + (5.0 + 50.0 - ep_z) * math.tan(th)
    np.testing.assert_allclose(b["image_xy"][:, 0], want_x, rtol=0.0, atol=1e-9)
    np.testing.assert_allclose(b["image_xy"][:, 1], want_y, rtol=0.0, atol=1e-9)


# ---- (b) systems the old launch plane already cleared: same plane, same numbers ------------------------------ #
def _stop_later():
    return RT.lens_system([{"R": 50.0, "t": 5.0, "n": 1.5}, {"R": "inf", "t": 20.0, "n": 1.0, "ap": 5.0},
                           {"R": 40.0, "t": 4.0, "n": 1.6}, {"R": -80.0, "t": None, "n": 1.0}], stop=1)


@pytest.mark.parametrize("make,field,aim,z0,rms,cy,chief_y,n_vig", [
    (lambda: RT.example_system("paraboloid"), 0.5, "paraxial", -10.0,
     0.011466576612893572, 0.8864525296068465, 0.8726867790758789, 25),
    (lambda: RT.example_system("doublet"), 1.0, "paraxial", -10.0,
     0.03660372424263163, 1.6939482761423523, 1.686587107534995, 25),
    (lambda: RT.example_system("doublet"), 1.0, "stop", -10.0,
     0.04112987386686908, 1.6887854376375913, 1.686587107534995, 0),
    (lambda: RT.lens_system([dict(F14, ap=60.0)], stop=0), 0.0, "paraxial", -10.0,    # edge sag -9 mm: cleared
     8.221103617131151e-15, -1.514405600410352e-16, 0.0, 0),
    (_stop_later, 2.0, "paraxial", -10.0,
     0.022858807945394955, 1.301791776749153, 1.2999945672162334, 48),
    (lambda: _hubble(True), 0.1, "paraxial", -4907.071,
     0.1138806607695903, 100.52082996332992, 100.5342873974725, 25),
])
def test_cleared_systems_keep_their_values(make, field, aim, z0, rms, cy, chief_y, n_vig):
    s = make()
    b = RT.ray_bundle(s, field=field, rings=8, aim=aim)
    z = b["points"][:, 0, 2]
    assert z.shape == (217,)
    assert float(np.min(z)) == float(np.max(z)) == z0
    st = RT.spot_stats(s, field=field, rings=8, aim=aim)
    assert st["n_vignetted"] == n_vig
    assert st["rms_radius"] == pytest.approx(rms, rel=1e-12, abs=1e-15)
    assert st["centroid_y"] == pytest.approx(cy, rel=1e-12, abs=1e-15)
    assert st["chief_y"] == pytest.approx(chief_y, rel=1e-12, abs=1e-15)
