# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The lens window: findings 1, 9 and 25-28 of the second review of 1.3.6. The rays are compared with Snell's law written out here."""
import csv
import io
import json
import math
import os

import numpy as np
import pytest

import fullseye_view_lens_model as lens
import fullseye_view_lens_draw as draw
import lensfile
import raytrace as rt

INF = math.inf
WAVES = [0.4861327, 0.5875618, 0.6562725]


def bk7(um):
    b, c = (1.03961212, 0.231792344, 1.01046945), (0.00600069867, 0.0200179144, 103.560653)
    return math.sqrt(1 + sum(bi * um ** 2 / (um ** 2 - ci) for bi, ci in zip(b, c)))


def follow(point, direction, surfaces, indices):
    """An own ray trace: spheres ``(z, R, x of the centre line)``, one after the other; vector form of Snell's law. Returns the points."""
    p, d, points = np.array(point, float), np.array(direction, float) / np.linalg.norm(direction), []
    for (z, radius, dx), n1, n2 in zip(surfaces, indices, indices[1:]):
        if math.isinf(radius):
            p = p + (z - p[2]) / d[2] * d
            normal = np.array([0.0, 0.0, 1.0])
        else:
            centre = np.array([dx, 0.0, z + radius])
            q = p - centre
            half, rest = q @ d, q @ q - radius ** 2
            roots = [-half - math.sqrt(half ** 2 - rest), -half + math.sqrt(half ** 2 - rest)]
            p = min((p + t * d for t in roots), key=lambda one: abs(one[2] - z))
            normal = (p - centre) / radius
            normal = normal * math.copysign(1.0, normal[2])
        points.append(p)
        across = n1 / n2 * (d - (d @ normal) * normal)
        d = across + math.sqrt(1 - across @ across) * normal
    return points, d


def message(value, serial=1, **more):
    """As it arrives in the viewer: through JSON."""
    item = lens.pack(value, **more)
    return {**item, "meta": json.loads(json.dumps(item["meta"]))}


@pytest.fixture(scope="module")
def pane_class():
    qt = pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtCore, QtGui
    import fullseye_view_lens_pane as window
    pane_class.app = qt.QApplication.instance() or qt.QApplication([])
    return window.pane_class(qt, QtGui, QtCore)


# -- 1: two files with the same content ------------------------------------------- #
def test_an_equal_file_from_another_folder_is_another_lens(tmp_path, pane_class):
    a, b = (tmp_path / name / "same.lens.json" for name in "ab")
    for path in (a, b):
        path.parent.mkdir()
    lens.LensModel(rt.lens_system([(50, 4, 1.5, 0, 2), (-50, 10, 1, 0, 2)])).save(a)
    b.write_bytes(a.read_bytes())
    original, pane = a.read_bytes(), pane_class()
    pane.set_content(message(a), 1)
    pane.command("set S1 radius 40")
    pane.set_content(message(a), 2)                              # the same file again, as from a script that runs twice: the edit stays
    assert pane.model.surface_info(1)["radius"] == 40 and pane.model.can_undo()
    pane.set_content(message(b), 3)
    assert pane.model.surface_info(1)["radius"] == 50 and pane.model.source == str(b) and not pane.model.changed
    pane.command("set S1 radius 33")
    with pytest.raises(ValueError, match="original stays"):
        pane.save(b)
    assert a.read_bytes() == b.read_bytes() == original


def test_a_table_and_a_file_with_the_same_numbers_are_two_lenses(tmp_path, pane_class):
    path, pane = tmp_path / "x.lens.json", pane_class()
    model = lens.LensModel(rt.lens_system([(50, 4, 1.5, 0, 2), (-50, 10, 1, 0, 2)]))
    model.name = "x.lens.json"
    model.save(path)
    one, two = message(model), message(path)
    two["meta"]["lens"]["name"] = one["meta"]["lens"]["name"]
    pane.set_content(one, 1)
    pane.command("set S1 radius 40")
    pane.set_content(two, 2)
    assert pane.model.surface_info(1)["radius"] == 50
    with pytest.raises(ValueError, match="original stays"):
        pane.save(path)


def test_the_original_is_protected_under_its_other_name(tmp_path):
    path, other = tmp_path / "a.lens.json", tmp_path / "b.lens.json"
    lens.LensModel(rt.lens_system([(50, 4, 1.5, 0, 2), (-50, 10, 1, 0, 2)])).save(path)
    try:
        os.link(path, other)
    except OSError:
        pytest.skip("no hard links here")
    with pytest.raises(ValueError, match="original stays"):
        lens.LensModel(path).save(other)


# -- 9: weights -------------------------------------------------------------------- #
def weighted(tmp_path, waves, fields=((0.0, 1.0), (7.0, 0.3)), primary=1):
    table = rt.lens_system([(INF, 4, "N-BK7", 0, 1.5), (INF, 10, 1, 0, 5)], stop=0, wavelength_um=waves[primary][0])
    p = lensfile._prescription_from_system(table)
    p["wavelengths"] = [{"um": um, "weight": weight} for um, weight in waves]
    p["primary"] = primary
    p["fields"] = [{**p["fields"][0], "y": y, "field": y, "weight": weight} for y, weight in fields]
    text = lensfile.lens_file_write(p, system=table)["text"].replace("SURF 1\n", "SURF 1\n  COMM front\n")
    path = tmp_path / "in.zmx"
    path.write_text(text, encoding="ascii")
    return path


def records(path):
    p = lensfile.lens_file_read(str(path))
    return [(w["um"], w["weight"]) for w in p["wavelengths"]], [(f["field"], f["weight"]) for f in p["fields"]], p["primary"], p["surfaces"][1]["comment"]


WEIGHTED = [(0.4861, 0.2), (0.5876, 1.0), (0.6563, 0.4)]


@pytest.mark.parametrize("way", ["direct", "window", "copy", "json"])
def test_weights_survive_an_untouched_save(tmp_path, way):
    path, out = weighted(tmp_path, WEIGHTED), tmp_path / "out.zmx"
    before = records(path)
    assert before == (WEIGHTED, [(0.0, 1.0), (7.0, 0.3)], 1, "front")
    if way == "window":
        model = lens.unpack(message(path))
    elif way == "copy":
        model = lens.unpack(message(lens.LensModel(lens.LensModel(path))))
    elif way == "json":
        lens.LensModel(path).save(tmp_path / "between.lens.json")
        model = lens.LensModel(tmp_path / "between.lens.json")
    else:
        model = lens.LensModel(path)
    model.save(out)
    assert records(out) == before


def test_weights_of_what_stays_after_an_edit(tmp_path):
    model, out = lens.unpack(message(weighted(tmp_path, WEIGHTED))), tmp_path / "out.zmx"
    model.set("S1", "thickness", 5)
    model.set_wavelengths(0.4861, 0.55, 0.6563, primary=3)
    model.set_fields(0, 5, 7)
    model.save(out)
    waves, fields, primary, _ = records(out)
    assert waves == [(0.4861, 0.2), (0.55, 1.0), (0.6563, 0.4)] and primary == 2
    assert fields == [(0.0, 1.0), (5.0, 1.0), (7.0, 0.3)]


def test_field_weights_go_with_the_object(tmp_path):
    model, out = lens.LensModel(weighted(tmp_path, WEIGHTED)), tmp_path / "out.zmx"
    model.set_object(200)
    model.save(out)
    waves, fields, primary, _ = records(out)
    assert waves == WEIGHTED and primary == 1 and [w for _f, w in fields] == [1.0, 0.3]


def test_wavelengths_that_the_window_does_not_show_are_not_lost(tmp_path):
    many = [(round(0.45 + 0.02 * i, 3), round(0.1 + 0.05 * i, 3)) for i in range(12)]
    path, out = weighted(tmp_path, many, primary=5), tmp_path / "out.zmx"
    model = lens.LensModel(path)
    assert len(model.now["waves"]) == 9
    model.save(out)
    assert records(out)[0] == many and records(out)[2] == 5
    model.set_wavelengths(*model.now["waves"], primary=1)        # the same ones, another main one
    model.save(tmp_path / "main.zmx")
    assert records(tmp_path / "main.zmx")[0] == many and records(tmp_path / "main.zmx")[2] == 0


def test_a_damaged_template_is_refused_with_a_sentence(tmp_path):
    lens.LensModel(weighted(tmp_path, WEIGHTED)).save(tmp_path / "x.lens.json")
    good = json.loads((tmp_path / "x.lens.json").read_text(encoding="utf-8"))
    for spoil in ({"wavelengths": [{"um": "red", "weight": 1}]}, {"fields": 3}, {"surfaces": [5]}, {"wavelengths": []}):
        bad = {**good, "template": {**good["template"], **spoil}}
        with pytest.raises(ValueError, match="damaged"):
            lens.LensModel(lens.from_json(bad))


# -- 25: the light comes through glass ---------------------------------------------- #
def test_each_wavelength_has_its_own_index_in_front_of_the_lens(tmp_path):
    system = rt.lens_system([(INF, 30, 1, 0, 2)], index_object="N-BK7", stop=0, wavelength_um=WAVES[1])
    expected = [30 * math.tan(math.asin(bk7(w) * math.sin(math.radians(20)))) for w in WAVES]
    first = lens.LensModel(system, fields=[20], wavelengths=WAVES)
    first.save(tmp_path / "x.lens.json")
    for model in (first, lens.LensModel(first), lens.unpack(message(first)), lens.LensModel(tmp_path / "x.lens.json")):
        assert [model.ray_info(1, w, 11)["image_height"] for w in (1, 2, 3)] == pytest.approx(expected, rel=2.3e-10)
        assert model.surface_table()[1][0][3][0] == "N-BK7"
        model.set("S1", "thickness", 60)                         # an edit builds the table anew
        assert [model.ray_info(1, w, 11)["image_height"] for w in (1, 2, 3)] == pytest.approx([2 * v for v in expected], rel=2.3e-10)
        model.set_wavelengths(0.5, 0.7)
        assert model.ray_info(1, 1, 11)["image_height"] == pytest.approx(60 * math.tan(math.asin(bk7(0.5) * math.sin(math.radians(20)))), rel=2.3e-10)
    assert lens.LensModel(system).now["waves"] == WAVES          # glass anywhere: three colours are shown


def test_a_near_object_in_a_dispersive_medium_against_an_own_trace():
    system = rt.lens_system([(30, 5, "N-BK7", 0, 6), (-40, 25, 1, 0, 8)], stop=0, object_mm=80, index_object=(1.38, 40.0), wavelength_um=WAVES[1])
    model = lens.LensModel(system, fields=[0, 4], wavelengths=WAVES)
    heights = []
    for w, um in enumerate(WAVES, 1):
        ray = model.ray_info(2, w, 18)
        n = [rt.refractive_index((1.38, 40.0), um), bk7(um), 1.0, 1.0]
        start = np.array([0.0, 4.0, -80.0])
        hit = np.array([0.0, ray["surfaces"][0]["height"], ray["surfaces"][0]["z"]])
        points, _ = follow(start, hit - start, [(0, 30, 0), (5, -40, 0), (30, INF, 0)], n)
        assert ray["surfaces"][1]["height"] == pytest.approx(points[1][1], rel=1e-9)
        assert ray["image_height"] == pytest.approx(points[2][1], rel=1e-9)
        legs = np.linalg.norm(np.diff([start, *points], axis=0), axis=1)
        assert ray["optical_path"] == pytest.approx(float(legs @ n[:3]), rel=1e-9)
        heights.append(ray["image_height"])
    assert len({round(h, 6) for h in heights}) == 3


def test_a_wavelength_outside_the_glass_in_front_is_refused():
    system = rt.lens_system([(INF, 30, 1, 0, 2)], index_object="N-BK7", stop=0)
    with pytest.raises(ValueError, match="object, glass N-BK7 at 19 um"):
        lens.LensModel(system).set_wavelengths(0.5, 19, primary=1)


def test_the_glass_in_front_is_written_to_the_file(tmp_path):
    system = rt.lens_system([(30, 5, 1.7, 0, 2), (-30, 30, 1, 0, 3)], index_object="N-BK7", stop=0, object_mm=50, wavelength_um=0.4861327)
    lens.LensModel(system, fields=[0], wavelengths=WAVES).save(tmp_path / "x.zmx")
    text = (tmp_path / "x.zmx").read_text(encoding="ascii")
    assert "GLAS N-BK7" in text.split("SURF 1")[0]


# -- 26: the sensor stands where it stands ------------------------------------------ #
@pytest.mark.parametrize("focal, sensor, half", [(1000, 1000, 0.02), (1000, 900, 0.02), (300, 5000, 0.05)])
def test_a_given_sensor_is_not_at_infinity(focal, sensor, half):
    model = lens.LensModel(rt.lens_system([{"f": focal, "t": sensor, "ap": half}]), fields=[0, 1])
    numbers, slope = model.numbers(), math.tan(math.radians(1))
    assert numbers["image_distance"] == sensor and numbers["spot_unit"] == "um" and numbers["total_length"] == sensor
    chief, rim = model.ray_info(2, 1, 11), model.ray_info(2, 1, 21)
    assert chief["path_to_image"] and chief["image_height"] == pytest.approx(sensor * slope, rel=2.3e-10)
    assert rim["image_height"] == pytest.approx(half + sensor * (slope - half / focal), rel=1e-9)
    assert chief["path"] == pytest.approx(sensor / math.cos(math.radians(1)), rel=2.3e-10)
    points = np.array([(x, y) for x, y in zip(model.result.spot_x[0, 0], model.result.spot_y[0, 0])])
    assert np.hypot(*points.T).max() == pytest.approx(half * abs(1 - sensor / focal), abs=1e-12)
    assert model.result.end_z < 1                                # the drawing still shows the lens
    ops = draw.report(model, 1280, 800)
    assert len(ops) > 10
    assert any(op[0] == "text" and "%d mm" % sensor in str(op[3]) for op in ops)
    assert "image at infinity" not in [str(op[3]) for op in ops if op[0] == "text"]


def test_a_far_curved_image_surface():
    system = rt.lens_system([{"f": 1000, "t": 1000, "ap": 0.02}], image_R=-400)
    ray, slope = lens.LensModel(system, fields=[0, 5]).ray_info(2, 1, 11), math.tan(math.radians(5))
    # y = slope z; the sphere of radius 400 through z = 1000 bends towards the lens: (z - 600)^2 + y^2 = 400^2
    a, b, c = 1 + slope ** 2, -1200, 600 ** 2 - 400 ** 2
    z = (-b + math.sqrt(b * b - 4 * a * c)) / (2 * a)
    assert ray["image_height"] == pytest.approx(slope * z, rel=1e-9)
    assert ray["path"] == pytest.approx(math.hypot(z, slope * z), rel=1e-9)


def test_a_focus_that_is_found_is_infinite_only_when_it_is():
    far = lens.LensModel(rt.lens_system([{"f": 1000, "t": None, "ap": 0.02}]), fields=[0, 1]).numbers()
    assert far["image_distance"] == pytest.approx(1000) and far["spot_unit"] == "um"
    telescope = lens.LensModel(rt.lens_system([{"f": 100, "t": 150, "ap": 5}, {"f": 50, "t": None, "ap": 5}]), fields=[0]).numbers()
    assert telescope["image_distance"] == INF and telescope["spot_unit"] == "arcmin"


# -- 27: the way back is as long as the way there ------------------------------------ #
@pytest.mark.parametrize("distance, focal", [(100, 10), (250, 40), (30, 20), (5000, 25)])
def test_the_way_from_the_image_side_ends_at_the_object(distance, focal):
    model = lens.LensModel(rt.lens_system([{"f": focal, "t": None, "ap": 1}], object_mm=distance), fields=[0, 3])
    image, there = 1 / (1 / focal - 1 / distance), [model.ray_info(f, 1, 11) for f in (1, 2)]
    model.set_side("image")
    back = [model.ray_info(f, 1, 11) for f in (1, 2)]
    assert there[0]["path"] == pytest.approx(distance + image, rel=1e-9)
    assert len(there) == len(back) == 2
    for height, one, two in zip((0, 3), there, back):
        assert two["loss"] is None and two["path_to_image"] and two["image_height"] == pytest.approx(height, abs=1e-9)
        assert two["path"] == pytest.approx(math.hypot(1, height / distance) * (distance + image), rel=1e-9)
        assert two["path"] == pytest.approx(one["path"], rel=1e-9) and two["optical_path"] == pytest.approx(one["optical_path"], rel=1e-9)
    rim = model.ray_info(2, 1, 21)                               # a sharp image: every ray comes back to the point
    assert rim["image_height"] == pytest.approx(3, abs=1e-6)
    assert "3" in " ".join(str(c) for row in [r for r in model._ray_values(1, 0, 10)["rows"]] for c in row)


def test_the_way_back_through_real_glass():
    system = rt.lens_system([(60, 6, "N-BK7", 0, 4), (-60, None, 1, 0, 6)], object_mm=400, wavelength_um=WAVES[1])
    model = lens.LensModel(system, fields=[0, 10], wavelengths=[WAVES[1]])
    there = model.ray_info(2, 1, 11)
    model.set_side("image")
    back = model.ray_info(2, 1, 11)
    assert back["image_height"] == pytest.approx(10, abs=1e-6)
    assert back["path"] == pytest.approx(there["path"], rel=1e-8) and back["optical_path"] == pytest.approx(there["optical_path"], rel=1e-8)


def test_the_way_back_from_a_far_sensor():
    model = lens.LensModel(rt.lens_system([{"f": 50, "t": 1000, "ap": 0.02}], object_mm=1 / (1 / 50 - 1 / 1000)), fields=[0, 0.5])
    model.set_side("image")
    back = model.ray_info(2, 1, 11)
    assert back["image_height"] == pytest.approx(0.5, abs=1e-9)
    assert back["path"] == pytest.approx(math.hypot(1, 0.5 / (1000 / 19)) * (1000 + 1000 / 19), rel=1e-9)


# -- 28: everything is measured from the chief ray ----------------------------------- #
@pytest.mark.parametrize("shift", [2, -0.7])
def test_a_stop_beside_the_axis(shift):
    model = lens.LensModel(rt.lens_system([{"R": INF, "t": 10, "ap": 1, "n": 1, "decenter": (shift, 0)}]), fields=[0])
    spot = next(csv.DictReader(io.StringIO(model.csv("spots"))))
    assert float(spot["dx_mm"]) == pytest.approx(0, abs=1e-9) and float(spot["dy_mm"]) == 0
    curves = [row for row in csv.DictReader(io.StringIO(model.csv("curves"))) if row["plane"] == "sagittal"]
    assert [float(row["aberration_mm"]) for row in curves] == pytest.approx([float(row["pupil"]) for row in curves], abs=1e-9)


def test_a_decentred_glass_lens_against_an_own_trace():
    rows = [{"R": INF, "t": 5, "ap": 2, "n": 1}, {"R": 40, "t": 4, "n": "N-BK7", "ap": 8, "decenter": (0.5, 0)},
            {"R": -40, "t": 30, "n": 1, "ap": 8, "decenter": (0.5, 0)}]
    model = lens.LensModel(rt.lens_system(rows, stop=0, wavelength_um=WAVES[1]), fields=[0, 6], wavelengths=WAVES)
    r = model.result
    for f, angle in enumerate((0, math.radians(6))):
        def land(x, y, w):
            points, _ = follow((x, y, 0), (0, math.sin(angle), math.cos(angle)), [(5, 40, 0.5), (9, -40, 0.5), (39, INF, 0)], [1, bk7(WAVES[w]), 1, 1])
            return points[-1]
        chief = land(0, 0, 1)
        assert abs(chief[0]) > 0.1
        for w in range(3):
            for k in (0, 7, 20):
                assert r.dev_x[w, f, k] == pytest.approx(land(2 * r.qx[k], 0, w)[0] - chief[0], abs=1e-7)
                assert r.dev_y[w, f, k] == pytest.approx(land(0, 2 * r.q[k], w)[1] - chief[1], abs=1e-7)
