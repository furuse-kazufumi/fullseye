"""A round shape shows no direction in the windows and their files; every other shape keeps its angle."""
import csv
import io
import json

import numpy as np
import pytest

import fullseye_view_features_model as F
from fullseye_view_features_measure import has_direction, measure


def _turned(size, half, angle, middle, kind):
    y, x = np.mgrid[:size, :size]
    y, x, t = y - middle[0], x - middle[1], np.radians(angle)
    u, v = x * np.cos(t) - y * np.sin(t), x * np.sin(t) + y * np.cos(t)
    return (u / half[0]) ** 2 + (v / half[1]) ** 2 <= 1 if kind == "ellipse" else (abs(u) <= half[0]) & (abs(v) <= half[1])


def _shows(mask):
    found = measure(mask.astype(np.int32), 1)
    return np.isfinite(found["orientation_deg"]) & has_direction(found["major"], found["minor"], found["area"])


def _holes():
    """Nine round holes of different places on the pixels, as in a drilled plate, and one slot."""
    labels, rng = np.zeros((400, 520), np.int32), np.random.default_rng(3)
    y, x = np.mgrid[:400, :520]
    for i in range(9):
        cy, cx = 60 + 130 * (i // 3) + rng.random(), 70 + 130 * (i % 3) + rng.random()
        labels[(y - cy) ** 2 + (x - cx) ** 2 <= (15 + 4 * i + rng.random()) ** 2] = i + 1
    labels[60:340, 470:490] = 10
    return labels


def test_all_round_holes_show_a_dash_and_the_slot_its_angle():
    model = F.FeatureModel.from_labels(_holes(), columns="area, orientation_deg", order="orientation_deg")
    texts = [model.text("orientation_deg", r["orientation_deg"]) for r in model.rows()]
    assert np.isfinite(model.value("orientation_deg")[:9]).sum() >= 5        # the measured numbers are as before
    assert texts[0] == "90.00" and texts[1:] == ["–"] * 9                    # what has no direction is last
    assert model.statistics("orientation_deg")["n"] == 1 and model.statistics("orientation_deg")["mean"] == 90
    assert sum(model.histogram("orientation_deg")["all"]) == 1


def test_the_files_say_the_same_as_the_window():
    model = F.FeatureModel.from_labels(_holes(), columns="area, orientation_deg")
    for separator in ",\t":
        rows = list(csv.reader(io.StringIO(model.to_text(separator)), delimiter=separator))[1:]
        assert [r[2] for r in rows] == [""] * 9 + ["90"]
    facts = json.loads(model.to_json())
    assert [r["orientation_deg"] for r in facts["regions"]] == [None] * 9 + [90]


def test_a_condition_goes_on_with_the_measured_number():
    labels = _holes()
    angle = F.FeatureModel.from_labels(labels).value("orientation_deg")
    model = F.FeatureModel.from_labels(labels, where="orientation_deg > 0")
    assert model.passing.tolist() == (angle > 0).tolist()


@pytest.mark.parametrize("d", [9, 15, 24, 40, 80, 184])
def test_a_disc_anywhere_on_the_pixels_has_no_direction(d):
    rng, size = np.random.default_rng(d), int(d) + 8
    seen = [bool(_shows(_turned(size, (d / 2, d / 2), 0, size / 2 + rng.random(2), "ellipse"))[0]) for _ in range(60)]
    assert not any(seen)


@pytest.mark.parametrize("d, more", [(12, 3), (30, 2), (100, 1.5), (184, 1)])
def test_an_ellipse_that_is_longer_keeps_its_angle(d, more):
    rng, size = np.random.default_rng(d), int(d * 1.2) + 10
    for angle in (0, 20, 45, 70, 90, 130):
        assert _shows(_turned(size, ((d + more) / 2, d / 2), angle, size / 2 + rng.random(2), "ellipse"))[0]


@pytest.mark.parametrize("size", [(2, 1), (3, 1), (3, 2), (4, 3), (6, 5), (21, 20), (101, 100)])
def test_an_upright_rectangle_keeps_its_angle_from_one_pixel_on(size):
    for shape, angle in ((size, 90), (size[::-1], 0)):
        mask = np.ones(shape, bool)
        model = F.FeatureModel.from_labels(np.pad(mask, 2).astype(np.int32))
        want = [angle] if mask.sum() >= 3 else [None]
        assert [r["orientation_deg"] for r in model.rows(columns="orientation_deg")] == want


def test_a_square_has_none_and_small_shapes_stay():
    assert not _shows(np.pad(np.ones((20, 20), bool), 2))[0]
    for bits in range(1, 512):                                   # every shape in 3 x 3 pixels: as measured
        mask = np.pad((bits >> np.arange(9) & 1).reshape(3, 3).astype(bool), 1)
        assert _shows(mask)[0] == np.isfinite(measure(mask.astype(np.int32), 1)["orientation_deg"])[0]


def test_the_region_table_of_the_studio_and_its_csv():
    pytest.importorskip("PySide6")
    import studio
    objs, _ = studio.region_feature_objects((_holes() > 0).astype(float))
    before = [o["orientation"] for o in objs]
    headers, rows = studio.region_feature_table(objs, ["area", "orientation_deg"])
    slot = [r for r in rows if np.isfinite(r[2])]
    assert len(rows) == 10 and len(slot) == 1 and slot[0][1] == 5600
    lines = studio.feature_table_csv(headers, rows).splitlines()[1:]
    assert sum(line.endswith(",") for line in lines) == 9 and "nan" not in "".join(lines)
    assert [o["orientation"] for o in objs] == before            # the records of the function are not touched


def test_an_angle_of_zero_is_not_written_with_an_exponent():
    mask = np.zeros((60, 200), np.int32)
    mask[20:33, 11:170] = 1
    model = F.FeatureModel.from_labels(mask, columns="orientation_deg")
    for angle in (0.0, 2e-16, -8e-16):
        model._units.clear(); model._hist.clear()
        model._pixels["orientation_deg"] = np.array([angle])
        assert model.text("orientation_deg", angle) == "0.00"
