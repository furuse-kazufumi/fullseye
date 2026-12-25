# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""非共軸のリリース回帰 / Release regressions for non-coaxial tracing."""

import math

import numpy as np
import pytest

import raytrace as RT
import raytrace3d as R3


def _lens(ap=8.0, image=None):
    return [{"R": 51.68, "t": 5.0, "n": "BK7", "ap": ap, "label": "L1"},
            {"R": math.inf, "t": image, "n": 1.0}]


def _fold(gap, ap=300.0):
    return {"type": "fold_mirror", "ap": ap, "t": gap}


def _check_folded_spot(prefix, lens):
    unfolded = R3.noncoaxial_spot(R3.noncoaxial_system(lens, stop="L1"), rings=3)
    folded = R3.noncoaxial_spot(R3.noncoaxial_system(prefix + lens, stop="L1"), rings=3)
    assert (folded["n_rays"], folded["n_vignetted"]) == (37, 0)
    assert folded["rms_radius"] == pytest.approx(unfolded["rms_radius"], abs=1e-9, rel=0)
    return folded, unfolded


@pytest.mark.parametrize("gap,ap", [(5.0, 4.0), (30.0, 8.0), (50.0, 8.0), (60.0, 8.0), (100.0, 8.0)])
def test_nc1_lens_stop_after_fold(gap, ap):
    folded, unfolded = _check_folded_spot([_fold(gap)], _lens(ap))
    assert folded["image_mm"] == pytest.approx(unfolded["image_mm"], abs=1e-6, rel=0)


@pytest.mark.parametrize("gap", [5.0, 15.0, 40.0])
@pytest.mark.parametrize("radius", [math.inf, -80.0])
def test_nc1_plane_and_concave_stop_after_fold(gap, radius):
    stop = [dict(_lens(ap=3.0)[0], R=radius, n=1.0, t=20.0)]
    _check_folded_spot([_fold(gap)], stop)


def test_nc1_stop_after_reflecting_beamsplitter():
    plate = {"type": "plate", "branch": "reflect", "beamsplitter": 0.5, "ap": 300.0, "t": 100.0}
    _check_folded_spot([plate], _lens())


@pytest.mark.parametrize(
    "gap,image,rms",
    [(None, 96.70356550460947, 0.04066488295327206),
     (30.0, 96.70356550461031, 0.04066488295331518),
     (50.0, 96.70356550461015, 0.04066488295330533)],
)
def test_nc1_previously_working_focus(gap, image, rms):
    elements = _lens() if gap is None else [_fold(gap)] + _lens()
    spot = R3.noncoaxial_spot(R3.noncoaxial_system(elements, stop="L1"), rings=3)
    assert (spot["n_rays"], spot["n_vignetted"]) == (37, 0)
    # 焦点推定の丸め差を許容する / Allow roundoff in the fitted focus across NumPy builds.
    assert spot["image_mm"] == pytest.approx(image, abs=1e-7, rel=0)  # Linux differs by about 7e-10 mm
    assert spot["rms_radius"] == pytest.approx(rms, abs=1e-9, rel=0)


@pytest.mark.parametrize("object_mm,ap", [(320.0, 20.0), (200.0, 15.0), (320.0, 8.0), (200.0, 20.0)])
def test_finite_object_aims_at_spherical_stop_rim(object_mm, ap):
    elements = _lens(ap)
    system = R3.noncoaxial_system(elements, stop="L1", object_mm=object_mm)
    x, y = np.asarray(R3._pupil(3)) * ap
    radius = elements[0]["R"]
    sag = radius - np.sqrt(radius**2 - x*x - y*y)
    origin = np.broadcast_to([0.0, 0.0, -object_mm], (len(x), 3))
    directions = np.column_stack((x, y, sag)) - origin
    hand = R3._trace(system, origin, directions)
    assert hand["valid"].sum() == 37
    xy = hand["image_local"][:, :2]
    rms = np.sqrt(np.mean(np.sum((xy - xy.mean(axis=0))**2, axis=1)))

    spot = R3.noncoaxial_spot(system, rings=3)
    assert (spot["n_rays"], spot["n_vignetted"]) == (37, 0)
    assert spot["rms_radius"] == pytest.approx(rms, abs=1e-9, rel=0)
    rays = R3.noncoaxial_trace(system, rings=3)["fields"][0]
    np.testing.assert_allclose(rays["image_xy"], xy, atol=1e-9, rtol=0)
    folded = R3.noncoaxial_system([_fold(20.0)] + elements, stop="L1", object_mm=object_mm - 20.0,
                                 image_mm=system["image_mm"])
    folded_spot = R3.noncoaxial_spot(folded, rings=3)
    assert (folded_spot["n_rays"], folded_spot["n_vignetted"]) == (37, 0)
    assert folded_spot["rms_radius"] == pytest.approx(rms, abs=1e-9, rel=0)


def test_nc1_short_gap_keeps_wrong_side_of_mirror_invalid():
    gap, ap, radius = 5.0, 8.0, 51.68
    system = R3.noncoaxial_system([_fold(gap)] + _lens(ap), stop="L1")
    rays = R3.noncoaxial_trace(system, rings=3)["fields"][0]
    x, y = np.asarray(R3._pupil(3)) * ap
    # 絞りの y は入射側で -y / Stop-local y maps to -y on the incoming beam.
    sag = radius - np.sqrt(radius**2 - x**2 - y**2)
    ref = gap + sag >= -y
    assert (rays["n_rays"], rays["n_vignetted"]) == (32, 5)
    np.testing.assert_array_equal(rays["valid"], ref)


def test_nc1_physical_mirror_aperture_still_clips():
    system = R3.noncoaxial_system([_fold(100.0, ap=4.0)] + _lens(image=96.0), stop="L1")
    rays = R3.noncoaxial_trace(system, rings=3)["fields"][0]
    x, y = np.asarray(R3._pupil(3)) * 8.0
    # 鏡面上では y 成分が伸びる / The mirror-plane y coordinate is stretched by 1/cos(45°).
    np.testing.assert_array_equal(rays["valid"], x*x + 2*y*y <= 4.0**2)
    assert 0 < rays["n_vignetted"] < len(x)


@pytest.mark.parametrize(
    "ap,unfolded_rms",
    [(9.9, 0.028704939578048698), (10.5, 0.03949553992237692),
     (12.5, 0.09235657878451468), (20.0, 0.5881277408658656)],
)
def test_nc2_wide_collimated_beam_at_tilted_mirror(ap, unfolded_rms):
    folded, unfolded = _check_folded_spot([_fold(30.0)], _lens(ap, image=96.0))
    assert unfolded["rms_radius"] == pytest.approx(unfolded_rms, abs=1e-12, rel=0)
    if ap == 9.9:
        assert folded["rms_radius"] == pytest.approx(0.028704939578042068, abs=1e-12, rel=0)
        elements = [_fold(30.0)] + _lens(ap, image=96.0)
        rays = R3.noncoaxial_trace(R3.noncoaxial_system(elements, stop="L1"), rings=3)["fields"][0]
        np.testing.assert_array_equal(rays["points"][:, 0, 2], -10.0)


def test_nc2_wide_mirror_is_the_stop():
    ap = 16.0
    system = R3.noncoaxial_system([_fold(50.0, ap=ap)], stop=1)
    spot = R3.noncoaxial_spot(system, rings=3)
    assert (spot["n_rays"], spot["n_vignetted"]) == (37, 0)
    x, y = np.asarray(R3._pupil(3)) * ap
    # 反射束への投影で y が縮む / Projection onto the reflected beam contracts the mirror-local y.
    rms = np.sqrt(np.mean(x*x + (y * math.cos(math.pi / 4.0))**2))
    assert spot["rms_radius"] == pytest.approx(rms, abs=1e-9, rel=0)


def test_nc2_first_surface_sag_extends_upstream():
    ap = 15.9
    stop = {"R": -16.0, "n": 1.0, "ap": ap, "t": 20.0}
    system = R3.noncoaxial_system([stop], stop=0)
    ray = R3.noncoaxial_trace(system, rings=3)["fields"][0]
    assert (ray["n_rays"], ray["n_vignetted"]) == (37, 0)
    np.testing.assert_allclose(ray["image_xy"], np.asarray(R3._pupil(3)).T * ap, atol=1e-9, rtol=0)


@pytest.mark.parametrize("aim", ["paraxial", "stop"])
def test_converted_deep_concave_lens_matches_element_list(aim):
    rows = [{"R": -30.0, "t": 4.0, "n": "BK7", "ap": 28.0},
            {"R": math.inf, "t": 50.0, "n": 1.0}]
    converted = R3.noncoaxial_system(RT.lens_system(rows, stop=0, aim=aim))
    direct = R3.noncoaxial_system(rows, stop=0)
    qx, qy = np.asarray(RT._pupil_grid(4)) * 28.0
    origins = np.column_stack((qx, qy, np.full_like(qx, -100.0)))
    directions = np.broadcast_to([0.0, 0.0, 1.0], origins.shape)
    hand = RT.trace_rays(RT.lens_system(rows, stop=0), origins, directions)
    assert hand["valid"].sum() == 61
    for system in (converted, direct):
        rays = R3.noncoaxial_trace(system, rings=4)["fields"][0]
        assert (rays["n_rays"], rays["n_vignetted"]) == (61, 0)
        np.testing.assert_allclose(rays["image_xy"], hand["points"][:, -1, :2], atol=1e-9, rtol=0)


@pytest.mark.parametrize("field", [0.0, -5.0, 5.0])
def test_nc3_ideal_lens_focus_and_signed_image_height(field):
    source = RT.lens_system([{"f": 50.0, "t": None, "ap": 5.0}])
    spot = R3.noncoaxial_spot(source, field=field, pupil_fill=0.9)
    assert spot["image_mm"] == 50.0
    assert spot["rms_radius"] < 1e-12
    assert spot["chief_y"] == pytest.approx(50.0 * math.tan(math.radians(field)), abs=1e-12, rel=0)
    assert spot["n_rays"] == 127


@pytest.mark.parametrize("name", ["singlet", "doublet", "cooke"])
def test_nc3_converted_glass_lenses_match_raytrace(name):
    if name == "cooke":
        from lensfile import lens_file_read
        source = lens_file_read()["system"]
    else:
        source = RT.example_system(name)
    spot = R3.noncoaxial_spot(source, field=5.0, rings=6)
    ref = RT.spot_stats(source, field=5.0, rings=6)
    assert (spot["n_rays"], spot["n_vignetted"]) == (ref["n_rays"], ref["n_vignetted"])
    assert spot["rms_radius"] == pytest.approx(ref["rms_radius"], abs=1e-12, rel=0)


@pytest.mark.parametrize("changes", [
    {"object_mm": 200.0}, {"wavelength_um": 0.45}, {"index_object": 1.33},
    {"object_mm": 200.0, "wavelength_um": 0.45, "index_object": 1.33},
])
def test_nc4_converted_prescription_honours_explicit_settings(changes):
    source = RT.example_system("doublet")
    elements = [{key: row[key] for key in ("R", "t", "n", "ap")} for row in source["surfaces"]]
    direct = R3.noncoaxial_system(elements, stop=source["stop"], **changes)
    converted = R3.noncoaxial_system(source, **changes)
    for key in changes:
        assert converted[key] == direct[key] == changes[key]
    # 要素列は実光線で焦点を外挿する / The element list extrapolates its focus from real rays.
    assert converted["image_mm"] == pytest.approx(direct["image_mm"], abs=1e-6, rel=2e-9)
    ref = RT.lens_system(source["surfaces"], stop=source["stop"], **changes)
    assert converted["image_mm"] == RT.paraxial_trace(ref)["image_mm"]
    spot = R3.noncoaxial_spot(converted, rings=6)
    assert spot["rms_radius"] == pytest.approx(RT.spot_stats(ref, rings=6)["rms_radius"], abs=1e-12, rel=0)


def test_nc4_default_arguments_keep_source_settings():
    rows = RT.example_system("doublet")["surfaces"]
    source = RT.lens_system(rows, object_mm=200.0, wavelength_um=0.45, index_object=1.33, image_mm=180.0)
    converted = R3.noncoaxial_system(source)
    assert converted["source"] is source
    for key in ("object_mm", "wavelength_um", "index_object", "image_mm"):
        assert converted[key] == source[key]
    assert R3.noncoaxial_system(source, object_mm=math.inf, wavelength_um=RT.WL_D,
                               index_object=1.0) == converted
    assert R3.noncoaxial_system(source, object_mm=250.0)["image_mm"] == source["image_mm"]


@pytest.mark.parametrize("name,mode,factors", [
    ("doublet", "stop", None), ("singlet", "stop", None),
    ("doublet", "paraxial", [{"field": 5.0, "vdx": 0.06, "vdy": -0.08, "vcx": 0.2, "vcy": 0.25, "van": 12.0}]),
])
def test_nc5_converted_bundle_and_chief_match_raytrace(name, mode, factors):
    source = RT.with_aiming(RT.example_system(name), mode, vignetting=factors)
    system = R3.noncoaxial_system(source)
    ref = RT.ray_bundle(source, field=5.0, rings=6)
    want = RT.spot_stats(source, field=5.0, rings=6)
    rays = R3.noncoaxial_trace(system, fields=5.0, rings=6)["fields"][0]
    spot = R3.noncoaxial_spot(system, field=5.0, rings=6)
    assert (spot["n_rays"], spot["n_vignetted"]) == (want["n_rays"], want["n_vignetted"])
    assert spot["rms_radius"] == pytest.approx(want["rms_radius"], abs=1e-12, rel=0)
    np.testing.assert_array_equal(rays["valid"], ref["valid"])
    np.testing.assert_allclose(rays["image_xy"], ref["image_xy"], atol=1e-12, rtol=0)
    np.testing.assert_allclose(rays["chief"]["image_xy"], ref["chief_xy"], atol=1e-12, rtol=0)
    chief = RT.chief_ray(source, field=5.0)
    np.testing.assert_allclose(rays["chief"]["points"], chief["points"], atol=1e-12, rtol=0)
    np.testing.assert_allclose(R3._chief(system, (0.0, 5.0))["points"][0], chief["points"], atol=1e-12, rtol=0)


@pytest.mark.parametrize("name,rms", [("doublet", 0.12606181257459986), ("singlet", 0.19487219624260857)])
def test_nc5_unvignetted_paraxial_aim_is_unchanged(name, rms):
    spot = R3.noncoaxial_spot(RT.example_system(name), field=5.0, rings=6)
    assert (spot["n_rays"], spot["n_vignetted"]) == (108, 19)
    assert spot["rms_radius"] == pytest.approx(rms, abs=1e-12, rel=0)


def _splitter(branch):
    return [{"type": "plate", "thickness": 3.0, "tilt": (30.0, 0.0), "ap": 30.0,
             "beamsplitter": 0.5, "branch": branch, "t": 15.0, "label": "BS"},
            {"R": math.inf, "t": 20.0, "n": 1.0, "ap": 3.0, "label": "A"},
            {"R": math.inf, "t": 20.0, "n": 1.0, "ap": 6.0, "label": "B"}]


@pytest.mark.parametrize("stop", [4, "A"])
def test_nc6_branch_override_retains_stop(stop):
    transmit = R3.noncoaxial_system(_splitter("transmit"), stop=stop)
    direct = R3.noncoaxial_system(_splitter("reflect"), stop="A")
    rays = R3.noncoaxial_trace(transmit, branch="reflect", rings=3)
    ref = R3.noncoaxial_trace(direct, rings=3)
    f, want = rays["fields"][0], ref["fields"][0]
    assert (f["n_rays"], f["n_vignetted"]) == (37, 0)
    assert rays["stop"] == ref["stop"]
    np.testing.assert_array_equal(f["image_xy"], want["image_xy"])
    x, y = f["image_xy"].T
    assert np.hypot(x, y).max() == pytest.approx(3.0, abs=1e-12, rel=0)
    labelled = R3.noncoaxial_system(_splitter("transmit"), stop="A")
    assert R3.beamsplitter_branches(transmit) == R3.beamsplitter_branches(labelled)


def test_nc6_reverse_switch_retains_unlabelled_stop():
    elements = _splitter("reflect")
    del elements[1]["label"]
    reflect = R3.noncoaxial_system(elements, stop=3)
    elements[0]["branch"] = "transmit"
    transmit = R3.noncoaxial_system(elements, stop=4)
    rays = R3.noncoaxial_trace(reflect, branch="transmit", rings=3, pupil_fill=0.9)
    ref = R3.noncoaxial_trace(transmit, rings=3, pupil_fill=0.9)
    assert rays["stop"] == ref["stop"]
    assert ref["fields"][0]["n_rays"] == 37
    np.testing.assert_array_equal(rays["fields"][0]["image_xy"], ref["fields"][0]["image_xy"])


def test_nc6_removed_back_face_is_not_substituted():
    transmit = R3.noncoaxial_system(_splitter("transmit"), stop=2)
    with pytest.raises(ValueError, match=r"stop record 2.*reflect"):
        R3.noncoaxial_trace(transmit, branch="reflect")


def test_nc6_default_epi_example_and_system_with_no_splitter():
    branches = R3.beamsplitter_branches(R3.noncoaxial_example("epi_beamsplitter"))
    for branch, rms, image in [("transmit", 0.041820832321248294, 204.4144678983107),
                               ("reflect", 0.039001064171643895, 202.56235161341675)]:
        # 追跡の最後の 1 桁(1 ulp)の揺れだけで、焦点は 4.3e-8 mm、RMS は 9.8e-10 mm まで動く(乱数 60 通り)。
        # Noise of one ulp in the trace moves the focus by up to 4.3e-8 mm and the RMS by up to 9.8e-10 mm (60 seeds).
        assert branches[branch]["rms_spot"] == pytest.approx(rms, abs=1e-8, rel=0)
        assert branches[branch]["image_mm"] == pytest.approx(image, abs=1e-6, rel=0)
    # 像の位置の丸めが 1e-9 mm 動くと RMS は 6.2e-11 mm 動く(Linux との差 4.4e-11 mm)。
    # 1e-9 mm of rounding in the image distance moves the RMS by 6.2e-11 mm (Linux differs by 4.4e-11 mm).
    lens = R3.noncoaxial_system(_lens(), stop=0)
    assert R3.noncoaxial_spot(lens, rings=3)["rms_radius"] == pytest.approx(
        0.04066488295327206, abs=1e-9, rel=0)
    with pytest.raises(ValueError, match="has no beamsplitter"):
        R3.noncoaxial_trace(lens, branch="reflect")


_ASTIGMATIC = {"R": 80.0, "t": 5.0, "n": 1.5168, "ap": 12.0, "zernike_sag": (0.004, 0.0031)}
_PLANE = {"R": math.inf, "t": None, "n": 1.0}
_MIRROR = {"R": -400.0, "k": -1.0, "t": 60.0, "n": 1, "mirror": True, "ap": 40.0}


@pytest.mark.parametrize("aim", ["paraxial", "stop"])
@pytest.mark.parametrize("object_mm,field", [(math.inf, 1.5), (5000.0, 100.0)], ids=["infinity", "5m"])
@pytest.mark.parametrize("rows,stop", [([_ASTIGMATIC, _PLANE], 0), ([_MIRROR, _ASTIGMATIC, _PLANE], 0),
                                       ([_MIRROR, _ASTIGMATIC, _PLANE], 1)], ids=["lens", "mirror-stop", "lens-stop"])
def test_converted_prescription_keeps_the_astigmatic_sag(rows, stop, object_mm, field, aim):
    """鏡の後で局所の y が反転しても、非点の 2 項の向きは変わらない / Both terms keep their direction behind a mirror."""
    source = RT.lens_system(rows, stop=stop, object_mm=object_mm, field=field, aim=aim)
    want = RT.spot_stats(source, rings=6)
    spot = R3.noncoaxial_spot(source, rings=6)
    assert (spot["n_rays"], spot["n_vignetted"]) == (want["n_rays"], want["n_vignetted"])
    assert spot["rms_radius"] == pytest.approx(want["rms_radius"], abs=1e-10, rel=0)
    plain = [{key: value for key, value in row.items() if key != "zernike_sag"} for row in rows]
    without = R3.noncoaxial_spot(RT.lens_system(plain, stop=stop, object_mm=object_mm, field=field, aim=aim), rings=6)
    assert abs(without["rms_radius"] - spot["rms_radius"]) > 1e-3


def test_an_astigmatic_paraboloid_has_the_ray_fan_of_its_sag():
    """放物面鏡では横収差が非点の傾きだけから決まる / On a paraboloid the ray error follows from the slope of the term alone."""
    a0, ap, focal = 1e-4, 20.0, 100.0
    source = RT.lens_system([{"R": -2.0 * focal, "k": -1.0, "t": None, "n": 1, "mirror": True, "ap": ap,
                              "zernike_sag": (a0, 0.0)}])
    rays = R3.noncoaxial_trace(source, fields=0.0, rings=4)["fields"][0]
    # 傾き 2 a0 x / ap^2 は反射光を 2 倍だけ振る / The slope 2 a0 x / ap^2 turns the reflected ray by twice as much.
    error = 4.0 * a0 * focal / ap
    assert np.abs(rays["image_xy"]).max() == pytest.approx(error, rel=0.03)


@pytest.mark.parametrize("rows,stop,ap", [([_ASTIGMATIC, _PLANE], 0, 12.0), ([_MIRROR, _ASTIGMATIC, _PLANE], 1, 12.0)])
def test_stop_aiming_works_on_a_surface_with_an_astigmatic_sag(rows, stop, ap):
    bundle = RT.ray_bundle(RT.lens_system(rows, stop=stop, field=1.5, aim="stop"), rings=4)
    assert bundle["valid"].all()
    np.testing.assert_allclose(bundle["stop_xy"], ap * bundle["pupil"], atol=1e-10, rtol=0)


@pytest.mark.parametrize("stop", [0, 1, 2])
def test_a_start_near_the_lens_keeps_the_pupil_upright_behind_mirrors(monkeypatch, stop):
    """上下非対称の瞳で、奇数枚の鏡の後の向きを確かめる / A pupil that is not symmetric shows the direction of y."""
    rows = [_MIRROR | {"t": 150.0}, {"R": -120.0, "t": 60.0, "n": 1, "mirror": True, "ap": 12.0},
            {"R": 80.0, "t": 5.0, "n": 1.5168, "ap": 30.0}, _PLANE]
    source = RT.lens_system(rows, stop=stop, object_mm=2e5, field=3000.0, aim="stop",
                            vignetting=[{"field": 3000.0, "vcy": 0.3, "vdy": -0.2}])
    want = RT.ray_bundle(source, rings=6)
    system = R3.noncoaxial_system(source)

    def refuse(*args, **kwargs):
        raise ValueError("real-ray aiming did not converge")

    monkeypatch.setattr(RT, "_launch_pupil", refuse)
    got = R3.noncoaxial_trace(system, rings=6)["fields"][0]
    np.testing.assert_array_equal(got["valid"], want["valid"])
    np.testing.assert_allclose(got["image_xy"], want["image_xy"], atol=1e-8, rtol=0)


def test_the_refusal_of_an_unreachable_stop_is_kept():
    """絞りに届かない光線は、始点を移しても元の理由で断る / A stop out of reach is still refused with raytrace's reason."""
    rows = [{"R": 30.0, "t": 4.0, "n": 1.9, "ap": 20.0}, {"R": -30.0, "t": 15.0, "n": 1.0, "ap": 20.0},
            {"R": math.inf, "t": 20.0, "n": 1.0, "ap": 40.0}]
    source = RT.lens_system(rows, stop=2, object_mm=5000.0, field=0.0, aim="stop")
    with pytest.raises(ValueError, match="real-ray aiming did not converge"):
        RT.spot_stats(source, rings=6)
    with pytest.raises(ValueError, match="real-ray aiming did not converge"):
        R3.noncoaxial_spot(source, rings=6)


@pytest.mark.parametrize("fy", [0.0, 1.0])
@pytest.mark.parametrize("kind,focal,mag,na", [("object", 50.0, -0.2, 0.02), ("bi", 50.0, -1.0, 0.01)])
def test_ghosts_of_an_object_side_telecentric_lens(kind, focal, mag, na, fy):
    """x = 0 の視野は、ごく小さい x の極限と同じ / A field with x = 0 gives the limit of a tiny x."""
    from telecentric import telecentric_lens

    system = R3.noncoaxial_system(telecentric_lens(kind, focal_mm=focal, magnification=mag, na_object=na))
    exact, limit = (R3.ghost_analysis(system, field=(fx, fy))["ghosts"] for fx in (0.0, 1e-9))
    pairs = [(g["i"], g["j"]) for g in exact]
    assert pairs and sorted(pairs) == sorted((g["i"], g["j"]) for g in limit)
    limit = {(g["i"], g["j"]): g for g in limit}
    for ghost in exact:
        other = limit[ghost["i"], ghost["j"]]
        assert ghost["energy_ratio"] == pytest.approx(other["energy_ratio"], rel=1e-6)
        assert ghost["radius_mm"] == pytest.approx(other["radius_mm"], rel=1e-6, nan_ok=True)
    assert np.isfinite(R3.ghost_path(system, field=(0.0, fy))["points"][:, 0]).all()
    assert R3.ghost_image(system, field=(0.0, fy), size=32).shape == (32, 32)
