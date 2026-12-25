# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""絞り縁の実光線照準 / Real-ray aiming at the stop rim."""

import math

import numpy as np
import pytest

import optdraw as OD
import raytrace as RT
import raytrace3d as R3
import telecentric as TC


def _pupil_targets(ap, rings, fill):
    xy = [(0.0, 0.0)]
    for ring in range(1, rings + 1):
        radius = ap * (ring / rings) * fill
        for j in range(6 * ring):
            angle = 2.0 * math.pi * j / (6 * ring)
            xy.append((radius * math.cos(angle), radius * math.sin(angle)))
    return np.array(xy)


def _on_sphere(xy, radius):
    sag = radius - np.copysign(np.sqrt(radius**2 - np.sum(xy**2, axis=1)), radius)
    return np.column_stack((xy, sag))


def _refract(direction, normal, index_ratio):
    direction = direction / np.linalg.norm(direction, axis=1, keepdims=True)
    cos_i = -np.sum(direction * normal, axis=1, keepdims=True)
    cos_t = np.sqrt(1.0 - index_ratio**2 * (1.0 - cos_i**2))
    return index_ratio * direction + (index_ratio * cos_i - cos_t) * normal


def _front_stop_reference(targets, radius, image_mm, field, object_mm, index):
    # 前面上の厳密な点を通す / Launch through the exact points on the first surface.
    front = _on_sphere(targets, radius)
    if math.isinf(object_mm):
        tx, ty = np.tan(np.radians(field))
        incoming = np.broadcast_to([tx, ty, 1.0], front.shape)
    else:
        incoming = front - [*field, -object_mm]
    glass = _refract(incoming, (front - [0.0, 0.0, radius]) / radius, 1.0 / index)
    back = front + ((5.0 - front[:, 2]) / glass[:, 2])[:, None] * glass
    out = _refract(glass, np.broadcast_to([0.0, 0.0, -1.0], back.shape), index)
    return back[:, :2] + image_mm * out[:, :2] / out[:, 2, None]


def _back_stop_reference(targets, front_radius, back_radius, thickness, front_ap, index):
    # 軸上平行光束は子午面内にある / An axial collimated bundle stays in each ray's meridional plane.
    back = _on_sphere(targets, back_radius)
    back_height = np.linalg.norm(targets, axis=1)
    axis = targets / np.where(back_height == 0.0, 1.0, back_height)[:, None]
    low, high = np.zeros_like(back_height), np.full_like(back_height, front_ap)
    incoming = np.broadcast_to([0.0, 0.0, 1.0], back.shape)
    for _ in range(50):
        height = (low + high) / 2.0
        front = _on_sphere(height[:, None] * axis, front_radius)
        glass = _refract(incoming, (front - [0.0, 0.0, front_radius]) / front_radius, 1.0 / index)
        y = height + (thickness + back[:, 2] - front[:, 2]) * np.sum(glass[:, :2] * axis, axis=1) / glass[:, 2]
        low, high = np.where(y < back_height, height, low), np.where(y >= back_height, height, high)
    assert np.all(height < front_ap)
    np.testing.assert_allclose(y, back_height, atol=1e-12, rtol=0)
    out = _refract(glass, (back - [0.0, 0.0, back_radius]) / back_radius, index)
    return back[:, :2] + (80.0 - back[:, 2, None]) * out[:, :2] / out[:, 2, None]


def _lens(radius, ap, image_mm):
    return [{"R": radius, "t": 5.0, "n": "BK7", "ap": ap, "label": "L1"},
            {"R": math.inf, "t": image_mm, "n": 1.0}]


def _assert_spot(system, rings, fill, targets, expected, *, atol=2e-9):
    spot = R3.noncoaxial_spot(system, rings=rings, pupil_fill=fill)
    assert (spot["n_rays"], spot["n_vignetted"]) == (len(targets), 0)
    rms = np.sqrt(np.mean(np.sum((expected - expected.mean(axis=0))**2, axis=1)))
    assert spot["rms_radius"] == pytest.approx(rms, abs=atol, rel=0)
    rays = R3.noncoaxial_trace(system, rings=rings, pupil_fill=fill)["fields"][0]
    np.testing.assert_allclose(rays["image_xy"], expected, atol=atol, rtol=0)

    stop = system["stop"]
    rotation, origin = R3._layout(system)["poses"][stop]
    surface_number = sum(r["kind"] == "surface" for r in system["records"][:stop + 1])
    hits = (rays["points"][:, surface_number] - origin) @ rotation
    np.testing.assert_allclose(hits[:, :2], targets, atol=atol, rtol=0)
    ap = system["records"][stop]["ap"]
    edge = ap * (1.0 + 1e-12)
    assert np.all(np.hypot(*hits[:, :2].T) <= edge)
    if fill == 1.0:
        rim = np.abs(np.hypot(*targets.T) - ap) <= edge - ap
        error = np.linalg.norm(hits[rim, :2] - targets[rim], axis=1)
        assert np.all(error <= edge - ap)


@pytest.mark.parametrize("fill", [1.0, 1.0 - 1e-9], ids=["rim", "inside"])
@pytest.mark.parametrize("radius,ap,field,rings", [
    (51.68, 12.0, (0.0, 8.0), 3),
    (51.68, 20.0, (3.0, -5.0), 4),
    (40.0, 15.0, (3.0, -5.0), 6),
    (-60.0, 20.0, (3.0, -5.0), 3),
    (33.0, 11.0, (-2.0, 6.0), 4),
])
def test_off_axis_collimated_stop_rim(radius, ap, field, rings, fill):
    system = R3.noncoaxial_system(_lens(radius, ap, 60.0), stop="L1", field=field)
    targets = _pupil_targets(ap, rings, fill)
    expected = _front_stop_reference(targets, radius, 60.0, field, math.inf, RT.refractive_index("BK7"))
    _assert_spot(system, rings, fill, targets, expected)


@pytest.mark.parametrize("fill", [1.0, 1.0 - 1e-9], ids=["rim", "inside"])
@pytest.mark.parametrize("gap,object_mm,ap,rings", [
    (20.0, 500.0, 10.0, 3),
    (30.0, 150.0, 10.0, 3),
    (30.0, 150.0, 10.0, 6),
    (15.0, 260.0, 7.0, 5),
])
def test_finite_stop_rim_after_fold(gap, object_mm, ap, rings, fill):
    radius = 51.68
    lens = _lens(radius, ap, None)
    mirror = {"type": "fold_mirror", "tilt": (45.0, 0.0), "ap": 300.0, "t": gap}
    folded = R3.noncoaxial_system([mirror] + lens, stop="L1", object_mm=object_mm)
    unfolded = R3.noncoaxial_system(lens, stop="L1", object_mm=object_mm + gap)
    targets = _pupil_targets(ap, rings, fill)
    index = RT.refractive_index("BK7")
    # 展開した物体距離からガウス像を求める / Use the unfolded object distance to predict Gaussian focus.
    conjugate = 1.0 / ((index - 1.0) / radius - 1.0 / (object_mm + gap)) - 5.0 / index
    for system in (folded, unfolded):
        assert system["image_mm"] == pytest.approx(conjugate, abs=2e-6, rel=0)
        expected = _front_stop_reference(targets, radius, system["image_mm"], (0.0, 0.0), object_mm + gap, index)
        _assert_spot(system, rings, fill, targets, expected)
    # 追跡の 1 ulp の揺れで差は 8.8e-8 mm まで動く / One ulp of noise in the trace moves the difference by up to 8.8e-8 mm.
    assert folded["image_mm"] == pytest.approx(unfolded["image_mm"], abs=1e-6, rel=0)


@pytest.mark.parametrize("fill", [1.0, 1.0 - 1e-9], ids=["rim", "inside"])
@pytest.mark.parametrize("object_mm,field,ap", [
    (30_000.0, (0.0, 750.0), 12.0),
    (100_000.0, (1667.0, -2857.0), 12.0),
    (1_000_000.0, (0.0, 25_000.0), 12.0),
    (100_000.0, (0.0, 2500.0), 20.0),
    (1_000_000.0, (16667.0, -28571.0), 20.0),
])
def test_distant_finite_stop_rim(object_mm, field, ap, fill):
    system = R3.noncoaxial_system(_lens(51.68, ap, 90.0), stop="L1", object_mm=object_mm, field=field)
    targets = _pupil_targets(ap, 3, fill)
    expected = _front_stop_reference(targets, 51.68, 90.0, field, object_mm, RT.refractive_index("BK7"))
    # 長距離の未補正光線には球面交差の丸めが残る / Allow intersection roundoff on unretried long-distance rays.
    atol = 2e-6 if object_mm == 1_000_000.0 else 2e-8
    _assert_spot(system, 3, fill, targets, expected, atol=atol)
    # 物点から像面までの光路長 / Optical path length from the object to the image.
    bundle = R3._bundle(system, field, rings=3, pupil_fill=fill)
    origin = np.array([*field, -object_mm])
    np.testing.assert_array_equal(bundle["points"][:, 0], np.tile(origin, (len(targets), 1)))
    np.testing.assert_array_equal(bundle["opl0"], np.zeros(len(targets)))
    segment_lengths = np.linalg.norm(np.diff(bundle["points"], axis=1), axis=2)
    segment_lengths[:, 1] *= RT.refractive_index("BK7")
    np.testing.assert_allclose(bundle["opl"], segment_lengths.sum(axis=1), atol=2e-9, rtol=0)


@pytest.mark.parametrize("radius,ap,object_mm,field", [
    (51.68, 10.0, 20_000.0, (0.0, 600.0)),
    (40.0, 6.0, 15_000.0, (0.0, -400.0)),
    (51.68, 10.0, 2_000.0, (0.0, 60.0)),
])
def test_finite_trace_and_drawing_start_at_object(radius, ap, object_mm, field):
    system = R3.noncoaxial_system(_lens(radius, ap, 90.0), stop="L1", object_mm=object_mm, field=field)
    origin = np.array([*field, -object_mm])
    targets = np.array([[0.0, -ap], [0.0, ap]])
    start, _, opl0, aimed = R3._aim(system, targets, field)
    assert aimed.all()
    np.testing.assert_array_equal(start, np.tile(origin, (len(targets), 1)))
    np.testing.assert_array_equal(opl0, np.zeros(len(targets)))

    bundle = R3.noncoaxial_trace(system, rings=3)["fields"][0]
    assert bundle["n_rays"] == len(_pupil_targets(ap, 3, 1.0))
    np.testing.assert_array_equal(bundle["points"][:, 0], np.tile(origin, (bundle["n_rays"], 1)))

    main = R3.noncoaxial_system(_lens(51.68, 10.0, None), stop="L1", object_mm=300.0)
    drawing = OD.noncoaxial_drawing(main, overlays=[system], rays=len(targets))
    projected = origin[[2, 1]]
    marker, = [e for e in drawing["entities"] if e.get("tag") == "overlay-source:0"]
    np.testing.assert_array_equal(marker["center"], projected)
    rays = [e for e in drawing["entities"] if e.get("tag", "").startswith("overlay:0:")]
    assert len(rays) == len(targets)
    np.testing.assert_array_equal([ray["points"][0] for ray in rays], np.tile(projected, (len(rays), 1)))
    expected = _front_stop_reference(targets, radius, 90.0, field, object_mm, RT.refractive_index("BK7"))
    np.testing.assert_allclose([ray["points"][-1][1] for ray in rays], expected[:, 1], atol=1e-9, rtol=0)


@pytest.mark.parametrize("fill", [1.0, 1.0 - 1e-9, 0.999], ids=["rim", "near-rim", "inside"])
@pytest.mark.parametrize("focal,mag,na_scale,field_y,rings", [
    (100.0, -0.005, 0.3, 3.0, 3),
    (50.0, -0.004, 0.7, 2.5, 6),
    (90.0, -0.003, 0.45, -1.5, 5),
    (120.0, -0.02, 0.2, -4.0, 4),
    (50.0, -0.2, 0.7, 2.5, 4),
    (200.0, -0.001, 0.7, 2.5, 4),
])
def test_converted_telecentric_trace_starts_at_object(focal, mag, na_scale, field_y, rings, fill):
    na = na_scale * 12.5 / (focal * (1.0 + 1.0 / abs(mag)))
    lens = TC.telecentric_lens("object", focal_mm=focal, magnification=mag, na_object=na)
    system = R3.noncoaxial_system(lens)
    rays = R3.noncoaxial_trace(system, fields=[(0.0, field_y)], rings=rings, pupil_fill=fill)["fields"][0]
    valid = rays["valid"]
    assert rays["n_rays"] > 0

    # 処方の物体距離と視野から物点を求める / The prescription and field give the physical object point.
    origin = [0.0, field_y, -lens["object_mm"]]
    np.testing.assert_array_equal(rays["points"][valid, 0], np.tile(origin, (rays["n_rays"], 1)))
    np.testing.assert_array_equal(rays["chief"]["points"][0], origin)

    # 共軸追跡との互換性 / Preserve the coaxial validity mask and the traced vertices of valid rays.
    coaxial = RT.ray_bundle(lens, field=field_y, rings=rings, pupil_fill=fill)
    np.testing.assert_array_equal(valid, coaxial["valid"])
    np.testing.assert_array_equal(rays["points"][valid, 1:], coaxial["points"][valid, 1:])
    np.testing.assert_array_equal(rays["image_xy"], coaxial["image_xy"])

    # 共軸の追跡も、レンズの近くから打ち出した光線を物点から報告する。
    # The coaxial trace reports rays launched near the lens from the object point too.
    np.testing.assert_array_equal(coaxial["points"][valid, 0], np.tile(origin, (rays["n_rays"], 1)))
    np.testing.assert_array_equal(coaxial["opl0"][valid], np.zeros(rays["n_rays"]))
    legs = np.linalg.norm(np.diff(coaxial["points"][valid], axis=1), axis=2)
    before = np.array([1.0] + [s["n_value"] for s in lens["surfaces"]])
    np.testing.assert_allclose(coaxial["opl"][valid], legs @ before, atol=1e-8, rtol=1e-14)
    np.testing.assert_array_equal(RT.chief_ray(lens, field=field_y)["points"][0], origin)

    # ゴーストの折れ線も物点から始まり、反射までは結像の光線と同じ点を通る。
    # Ghost polylines start at the object point too and share the imaging ray's vertices up to the first reflection.
    ghost = R3.ghost_path(system, 0, 1, field=(0.0, field_y), rings=rings, pupil_fill=fill)
    np.testing.assert_array_equal(ghost["points"][:, 0], np.tile(origin, (rays["n_rays"], 1)))
    np.testing.assert_allclose(ghost["points"][:, 1:3], rays["points"][valid, 1:3], atol=1e-12, rtol=0)


@pytest.mark.parametrize("fill", [1.0, 1.0 - 1e-9], ids=["rim", "inside"])
@pytest.mark.parametrize("rings", [3, 4, 6])
@pytest.mark.parametrize("front_r,back_r,thickness,front_ap,back_ap", [
    (60.0, -45.0, 5.0, 14.0, 10.0),
    (100.0, -100.0, 8.0, 26.0, 24.0),
])
def test_axial_collimated_back_stop_rim(front_r, back_r, thickness, front_ap, back_ap, rings, fill):
    rows = [{"R": front_r, "t": thickness, "n": "BK7", "ap": front_ap},
            {"R": back_r, "t": 80.0, "n": 1.0, "ap": back_ap, "label": "S"}]
    system = R3.noncoaxial_system(rows, stop="S")
    targets = _pupil_targets(back_ap, rings, fill)
    expected = _back_stop_reference(targets, front_r, back_r, thickness, front_ap, RT.refractive_index("BK7"))
    _assert_spot(system, rings, fill, targets, expected)


@pytest.mark.parametrize("gap,object_mm,field", [
    (None, 3e6, (0.0, 7.5e4)), (None, 1e8, (1.7e6, -2.9e6)), (None, 1e9, (0.0, 2.5e7)),
    (None, 1e12, (1.7e10, -2.9e10)), (80.0, 3e5, (0.0, 0.0)), (80.0, 1e8, (0.0, 0.0)), (80.0, 1e12, (0.0, 0.0)),
])
def test_a_very_distant_object_keeps_every_rim_ray(gap, object_mm, field):
    """遠い物点からの丸めで縁の光線も像の位置も失わない / Neither the rim rays nor the image points suffer from the distance."""
    ap, rings = 10.0, 6
    mirror = [] if gap is None else [{"type": "fold_mirror", "tilt": (45.0, 0.0), "ap": 300.0, "t": gap}]
    system = R3.noncoaxial_system(mirror + _lens(51.68, ap, 90.0), stop="L1", object_mm=object_mm - (gap or 0.0),
                                  field=field)
    targets = _pupil_targets(ap, rings, 1.0)
    expected = _front_stop_reference(targets, 51.68, 90.0, field, object_mm, RT.refractive_index("BK7"))
    _assert_spot(system, rings, 1.0, targets, expected)


@pytest.mark.parametrize("radius,ap,image_mm,object_mm,field", [
    (20.0, 2.5, 35.4, 5e3, 1000.0), (51.68, 6.25, 96.7, 5e4, 1e4), (51.68, 10.0, 96.7, 1e6, 1e5),
    (51.68, 10.0, 96.7, 1e9, 2e7), (51.68, 10.0, 96.7, 1e12, 2e10),
])
def test_converted_stop_aiming_reaches_the_rim_for_a_distant_object(radius, ap, image_mm, object_mm, field):
    """``aim="stop"`` の処方も、遠い有限物体で全光線が届く / A prescription with ``aim="stop"`` keeps every ray."""
    rows = [{"R": radius, "t": 5.0, "n": "BK7", "ap": ap}, {"R": math.inf, "t": image_mm, "n": 1.0}]
    system = R3.noncoaxial_system(RT.lens_system(rows, object_mm=object_mm, field=field, aim="stop"))
    targets = _pupil_targets(ap, 6, 1.0)
    expected = _front_stop_reference(targets, radius, image_mm, (0.0, field), object_mm, RT.refractive_index("BK7"))
    _assert_spot(system, 6, 1.0, targets, expected)
    ghosts = R3.ghost_analysis(system)["ghosts"]
    assert [(g["i"], g["j"]) for g in ghosts] == [(0, 1)]
    r = ((RT.refractive_index("BK7") - 1.0) / (RT.refractive_index("BK7") + 1.0)) ** 2
    assert ghosts[0]["energy_ratio"] == pytest.approx(r * r, rel=0.02)        # 垂直入射の値に近い / Near normal incidence.
    assert np.isfinite(R3.ghost_path(system)["points"][:, 0]).all()
