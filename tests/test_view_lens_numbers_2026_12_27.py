"""The numbers against hand calculations, published tables and the other ray tracers of the package."""
import math

import numpy as np
import pytest
import raytrace as RT

import _lens_tables as T
from fullseye_view_lens_model import LensModel

INF = math.inf


def singlet(r1, r2, t, n, ap=2.0, **more):
    return LensModel({"surfaces": [{"R": r1, "t": t, "n": n, "ap": ap}, {"R": r2, "t": None, "n": 1.0}], "stop": 0, "fields": [0.0], "wavelengths": [0.5876], **more})


# -- by hand ------------------------------------------------------------------------- #
def test_thin_lens_makers_formula():
    # 1/f = (n - 1)(1/R1 - 1/R2) = 0.5 * (1/50 + 1/50) = 0.02
    a = singlet(50.0, -50.0, 0.0, 1.5, ap=0.5).numbers()
    assert a["focal_length"] == pytest.approx(50.0, abs=1e-9)
    assert a["back_focus"] == pytest.approx(50.0, abs=1e-9)


@pytest.mark.parametrize("r1, r2, t, n", [(50.0, -50.0, 10.0, 1.5), (30.0, 80.0, 6.0, 1.7), (-40.0, 60.0, 3.0, 1.6)])
def test_thick_lens_by_hand(r1, r2, t, n):
    power = (n - 1) * (1 / r1 - 1 / r2 + (n - 1) * t / (n * r1 * r2))
    f = 1 / power
    a = singlet(r1, r2, t, n).numbers()
    assert a["focal_length"] == pytest.approx(f, rel=1e-12)
    assert a["back_focus"] == pytest.approx(f * (1 - (n - 1) * t / (n * r1)), rel=1e-12)


def test_ball_lens():
    # f = n D / (4 (n - 1)) from the centre: n = 1.5, D = 10 -> 7.5; back focus 7.5 - 5 = 2.5
    a = singlet(5.0, -5.0, 10.0, 1.5, ap=0.5).numbers()
    assert a["focal_length"] == pytest.approx(7.5)
    assert a["back_focus"] == pytest.approx(2.5)


def test_two_thin_lenses():
    # 1/f = 1/f1 + 1/f2 - d/(f1 f2) with f1 = 100, f2 = 50, d = 20 -> f = 38.4615, back focus = f (1 - d / f1) = 30.7692
    m = LensModel({"surfaces": [{"R": 100.0, "t": 0.0, "n": 1.5, "ap": 2.0}, {"R": -100.0, "t": 20.0, "n": 1.0}, {"R": 50.0, "t": 0.0, "n": 1.5}, {"R": -50.0, "t": None, "n": 1.0}],
                   "stop": 0, "fields": [0.0], "wavelengths": [0.5876]})
    assert m.numbers()["focal_length"] == pytest.approx(5000 / 130, rel=1e-12)
    assert m.numbers()["back_focus"] == pytest.approx(5000 / 130 * 0.8, rel=1e-12)


def test_finite_object():
    # 1/s' = 1/f - 1/s: f = 50, s = 150 -> s' = 75, magnification -0.5
    m = singlet(50.0, -50.0, 0.0, 1.5, ap=0.5)
    m.set_object(150)
    a = m.numbers()
    assert a["image_distance"] == pytest.approx(75.0)
    assert a["magnification"] == pytest.approx(-0.5)
    m.set_object(25)                                             # inside the focal length: virtual, 50 mm in front, twice as large
    assert m.numbers()["image_distance"] == pytest.approx(-50.0)
    assert m.numbers()["magnification"] == pytest.approx(2.0)
    assert m.result.virtual


def test_f_number():
    m = singlet(50.0, -50.0, 0.0, 1.5, ap=5.0)                   # f / (2 * 5)
    assert m.numbers()["f_number"] == pytest.approx(5.0)
    m.set(1, "diameter", 20)
    assert m.numbers()["f_number"] == pytest.approx(2.5)


def test_snell_at_the_first_surface():
    m = singlet(20.0, INF, 5.0, 1.5, ap=5.0)
    s = m.surface_info(1)["marginal"]                            # height 5 on R = 20: sin i = 0.25, sin i' = 0.25 / 1.5
    i, j = math.degrees(math.asin(0.25)), math.degrees(math.asin(0.25 / 1.5))
    assert s["height"] == pytest.approx(5.0)
    assert s["incidence"] == pytest.approx(i)
    assert s["refraction"] == pytest.approx(j)
    assert s["angle_after"] == pytest.approx(-(i - j))
    flat = m.surface_info(2)["marginal"]                         # the flat rear: n sin u = sin u'
    assert flat["angle_after"] == pytest.approx(-math.degrees(math.asin(1.5 * math.sin(math.radians(i - j)))))


def test_total_reflection_begins_at_r_over_n():
    m = LensModel(T.REFLECTING)
    r, limit = m.result, 10.0 / 1.8
    for k, q in enumerate(r.q):
        lost = r.why[0, 0, k] != 0
        assert lost == (abs(q) * 7.4 > limit)
    ray = m.ray_info(1, 1, 20)
    assert ray["critical_angle"] == pytest.approx(math.degrees(math.asin(1 / 1.8)))
    assert ray["loss"]["reason"] == "total reflection at S3"
    assert ray["surfaces"][-1]["incidence"] == pytest.approx(math.degrees(math.asin(6.66 / 10)))
    at = 19
    y, z = r.rays.stub[0, at], r.rays.stub[1, at]                # reflected: turned by 180 - 2 i towards the axis
    assert math.degrees(math.atan2(y, z)) == pytest.approx(-(180 - 2 * math.degrees(math.asin(0.666))))


def test_plane_plate_path_and_shift():
    # t = 10, n = 1.5, 30 degrees: path inside t / cos i' ; the image of a converging bundle moves by t (1 - 1/n) near the axis
    m = LensModel({"surfaces": [{"R": INF, "t": 10.0, "n": 1.5, "ap": 1.0}, {"R": INF, "t": 5.0, "n": 1.0}], "stop": 0, "fields": [30.0], "wavelengths": [0.5876]})
    ray, inner = m.ray_info(1, 1, 11), math.asin(0.5 / 1.5)
    got = m.result.rays
    at = m.result.middle
    assert math.hypot(got.y[2, at] - got.y[1, at], got.z[2, at] - got.z[1, at]) == pytest.approx(10 / math.cos(inner))
    assert ray["surfaces"][1]["angle_after"] == pytest.approx(30.0)
    assert ray["surfaces"][1]["height"] == pytest.approx(10 * math.tan(inner))


def test_total_path_of_an_axial_ray():
    m = singlet(50.0, -50.0, 10.0, 1.5)
    ray = m.ray_info(1, 1, 11)
    assert ray["path"] == pytest.approx(10 + m.numbers()["back_focus"])
    assert ray["optical_path"] == pytest.approx(15 + m.numbers()["back_focus"])


def test_optical_paths_to_a_perfect_image_are_equal():
    # an ellipse with k = -1/n^2 brings parallel light in glass to one point
    n, r = 1.5, 20.0
    m = LensModel({"surfaces": [{"R": r, "t": 60.0, "n": n, "k": -1 / n ** 2, "ap": 8.0}, {"R": INF, "t": 0.0, "n": n}], "stop": 0, "fields": [0.0], "wavelengths": [0.5876]})
    assert max(m.result.rms) < 1e-9                              # f' = n R / (n - 1) = 60
    paths = [m.ray_info(1, 1, k)["optical_path"] for k in range(1, 22)]
    assert np.ptp(paths) < 1e-9


# -- published tables ------------------------------------------------------------------ #
def test_patent_double_gauss():
    a = LensModel(T.GAUSS_1).numbers()
    assert a["focal_length"] == pytest.approx(100.0, abs=0.05)
    assert a["back_focus"] == pytest.approx(75.0, abs=0.05)
    assert a["total_length"] == pytest.approx(130.3, abs=0.06)
    assert a["f_number"] == pytest.approx(1.8, abs=0.01)


def test_patent_marginal_heights():
    m = LensModel(T.GAUSS_2)
    assert m.numbers()["focal_length"] == pytest.approx(100.0, abs=0.05)
    heights = np.array(m.result.para["marginal"]["y"])
    assert np.abs(heights / heights[0] - T.GAUSS_2_HEIGHTS).max() < 0.0105


def test_catalogue_doublet():
    a = LensModel(T.DOUBLET).numbers()
    assert a["focal_length"] == pytest.approx(100.1, abs=0.1)
    assert a["back_focus"] == pytest.approx(97.1, abs=0.2)
    assert max(a["spot_rms"][:1]) < 15


def test_doublet_is_achromatic():
    m = LensModel(T.DOUBLET)
    f = []
    for w in m.now["waves"]:
        other = LensModel({**T.DOUBLET, "wavelengths": [w], "primary": 0, "fields": [0.0]})
        f.append(other.numbers()["back_focus"])
    assert max(f) - min(f) < 0.2                                 # a single lens of N-BK7 would have 100 / 64 = 1.6 mm


# -- against the other ray tracers of the package ----------------------------------------- #
def test_same_rays_as_trace_rays():
    m = LensModel(T.GAUSS_1)
    r, count = m.result, 0
    for f, field in enumerate(r.fields):
        for w, wave in enumerate(r.waves):
            first = (w * 3 + f) * r.each
            start = np.stack([r.rays.x[0], r.rays.y[0], r.rays.z[0]], 1)[first:first + r.fan]
            slope = math.radians(field)
            system = RT.lens_system(m.now["system"]["surfaces"], stop=6, wavelength_um=wave, image_mm=r.image_mm)
            out = RT.trace_rays(system, start, np.tile([0.0, math.sin(slope), math.cos(slope)], (r.fan, 1)), wavelength_um=wave)
            good = r.why[w, f] == 0
            assert (np.asarray(out["valid"], bool) == good).all()
            ours = np.stack([r.rays.x, r.rays.y, r.rays.z], 2)[:, first:first + r.fan].transpose(1, 0, 2)
            assert np.abs(out["points"][good] - ours[good]).max() < 1e-10
            assert np.abs(out["opl"][good] - r.rays.opl[first:first + r.fan][good]).max() < 1e-9
            count += int(good.sum())
    assert count > 100


@pytest.mark.parametrize("field", [0.0, 14.0])
def test_same_chief_ray_as_raytrace3d(field):
    import raytrace3d as R3
    m = LensModel(T.GAUSS_1)
    system = RT.lens_system(m.now["system"]["surfaces"], stop=6, wavelength_um=0.5876, image_mm=m.result.image_mm, field=field, aim="stop")
    out = R3.noncoaxial_trace(R3.noncoaxial_system(system), rings=2, pupil_fill=0.5)       # a narrow bundle: only its middle ray is compared
    out = out["fields"][0] if "fields" in out and isinstance(out["fields"], list) and isinstance(out["fields"][0], dict) else out
    points = np.asarray(out["chief"]["points"] if isinstance(out["chief"], dict) else out["chief"][0])
    f = m.result.fields.index(field) if isinstance(m.result.fields, list) else int(np.argmin(np.abs(np.asarray(m.result.fields) - field)))
    at = (m.result.primary * 3 + f) * m.result.each + m.result.middle
    assert np.abs(points[1:, 1] - m.result.rays.y[1:, at]).max() < 1e-6


def test_path_ends_at_the_last_surface_when_the_image_is_virtual():
    m = singlet(-50.0, 50.0, 3.0, 1.5)
    assert m.result.virtual
    ray = m.ray_info(1, 1, 11)
    assert ray["path"] == pytest.approx(3.0) and ray["optical_path"] == pytest.approx(4.5) and not ray["path_to_image"]


def test_axis_spot_as_in_the_package():
    m = LensModel()
    assert m.numbers()["spot_rms"][0] == pytest.approx(4.64, abs=0.02)


def test_chief_ray_goes_through_the_middle_of_the_stop():
    m = LensModel(T.GAUSS_1)
    r = m.result
    for f in range(3):
        for w in range(3):
            assert abs(r.rays.y[7, (w * 3 + f) * r.each + r.middle]) < 1e-7


def test_light_from_the_image_side_goes_the_same_way_back():
    m = LensModel(T.DOUBLET)
    m.command("object 180; fields 0 6")
    there = m.ray_info(2, 1, 11)
    m.set_side("image")
    back = m.ray_info(2, 1, 11)
    heights = {s["surface"]: s["height"] for s in there["surfaces"]}
    assert len(back["surfaces"]) == len(there["surfaces"]) == 3
    for s in back["surfaces"]:
        assert s["height"] == pytest.approx(heights[s["surface"]], abs=2e-2)        # another colour of the chief ray would be a little beside
    main_there = LensModel(m).ray_info(2, 2, 11)
    main_back = m.ray_info(2, 2, 11)
    assert main_back["path"] == pytest.approx(main_there["path"], abs=1e-8)
    assert len(main_there["surfaces"]) == len(main_back["surfaces"]) == 3
    for a, b in zip(main_there["surfaces"], reversed(main_back["surfaces"])):
        assert a["surface"] == b["surface"] and a["height"] == pytest.approx(b["height"], abs=1e-8)
    assert main_back["image_height"] == pytest.approx(6.0, abs=1e-7)


def test_paraxial_height_is_the_limit_of_the_real_one():
    m = LensModel({**T.DOUBLET, "surfaces": [{**s, "ap": 0.05} for s in T.DOUBLET["surfaces"]], "fields": [0.0, 0.01]})
    for i in (1, 2, 3):
        s = m.surface_info(i)
        assert s["marginal"]["height"] == pytest.approx(s["marginal"]["paraxial_height"], rel=1e-5)
        assert s["chief"]["height"] == pytest.approx(s["chief"]["paraxial_height"], abs=1e-7)
