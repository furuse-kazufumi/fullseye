"""State, conditions, input and files, without Qt."""
import csv
import io
import json
import subprocess
import sys

import numpy as np
import pytest
from PIL import Image

import fullseye_view_features_model as F
from fullseye_view_features_words import REVIEWED, WORDS
from _view_features import scene  # noqa: F401


@pytest.fixture
def model(scene):
    return F.FeatureModel.from_labels(scene[0], scene[1])


def test_no_qt_is_loaded(scene):
    code = "import sys; sys.path[:0]=%r; import fullseye_view_features_model as F; F.FeatureModel.from_labels([[0,1],[0,1]]); print([m for m in sys.modules if 'PySide' in m])"
    assert subprocess.run([sys.executable, "-c", code % (sys.path[:3],)], capture_output=True, text=True).stdout.strip() == "[]"


def test_numbers_of_the_label_image_stay(model, scene):
    assert model.numbers.tolist() == [3, 7, 9, 12]
    np.testing.assert_array_equal(model.labels(), scene[0])


def test_mask_is_split_into_parts():
    mask = np.zeros((20, 20), bool)
    mask[2:5, 2:5] = mask[10:15, 10:15] = True
    assert F.FeatureModel.from_labels(mask).value("area").tolist() == [9, 25]
    assert F.FeatureModel.from_labels(mask.astype(np.uint8) * 255).count == 2


@pytest.mark.parametrize("text, passing", [
    ("area > 200 and circularity > 0.5", [7, 12]), ("area >= 200", [3, 7, 12]), ("16 < area < 300", [3]), ("not area > 200", [3, 9]),
    ("rect_length / rect_width > 1.5", [3, 7]), ("holes == 1 or area < 20", [9, 12]), ("abs(orientation_deg) > 45", [7]), ("面積 ≥ 300", [7, 12]), ("number > 7", [9, 12]), ("", [3, 7, 9, 12])])
def test_conditions(model, text, passing):
    model.where(text)
    assert model.numbers[model.passing].tolist() == passing


@pytest.mark.parametrize("text", ["area >", "aera > 3", "area", "__import__('os')", "area.real > 1", "area > 'x'", "area > 1; 2", "(" * 300 + "area", "area > 10 ** 10 ** 10", "lambda: 1"])
def test_wrong_conditions_change_nothing(model, text):
    model.where("area > 100")
    with pytest.raises(ValueError) as told:
        model.where(text)
    assert len(str(told.value)) > 10 and str(model.condition) == "area > 100" and model.counts()["passing"] == 3


def test_unknown_column_is_guessed(model):
    with pytest.raises(ValueError, match="did you mean area"):
        model.where("aera > 3")


def test_nan_never_passes(model):
    model._pixels["area"] = np.array([np.nan, 300, 16, 1])
    for text in ("area > 0", "not area > 0", "area != 5"):
        model.where(text)
        assert not model.passing[0]


def test_range_edits_only_its_column(model):
    model.where("circularity > 0.1 and area > 5")
    model.set_range("area", 100, 400)
    assert model.condition.span("area") == (100, 400) and "circularity > 0.1" in str(model.condition)
    model.set_range("area")
    assert str(model.condition) == "circularity > 0.1"


def test_limits_pass_and_fail(model):
    model.set_limits("area 100..350, mean ..160")
    assert model.good.tolist() == [True, True, False, False]
    assert model.counts()["failed_limits"] == 2
    assert "2 pass and 2 fail" in model.sentence()
    with pytest.raises(ValueError):
        model.set_limits("area big")


def test_statistics_only_of_those_that_pass(model):
    model.where("area < 1000")
    facts = model.statistics("area")
    assert (facts["n"], facts["min"], facts["max"]) == (3, 16, 300)
    assert facts["mean"] == pytest.approx(172) and facts["deviation"] == pytest.approx(np.std([200, 300, 16]))


def test_histogram_counts(model):
    model.where("area < 1000")
    facts = model.histogram("area")
    assert facts["all"].sum() == 4 and facts["passing"].sum() == 3
    for part in (0.2, 0.7):
        assert model.part_of("area", model.value_at("area", part)) == pytest.approx(part, abs=0.02)


def test_units_and_scale(scene):
    model = F.FeatureModel.from_labels(scene[0], scale="0.5", unit="mm")
    assert model.value("area")[0] == 50 and model.value("rect_length")[0] == 10 and model.value("circularity")[0] <= 1
    assert model.unit_of("area") == "mm²" and "area [mm²]" in model.to_text().splitlines()[0]


def test_run_does_what_the_mouse_does(model):
    for text, check in (("select 3, 7", lambda: model.selected.sum() == 2), ("select + 9", lambda: model.selected.sum() == 3), ("select - 3", lambda: model.selected.sum() == 2),
                        ("select area 0,0,40,30", lambda: model.numbers[model.selected].tolist() == [3]), ("sort area desc", lambda: model.numbers[model.order].tolist()[1:] == [7, 3, 9]),
                        ("columns shape", lambda: model.columns == [k for k in F.SETS["shape"] if k in model.keys]), ("columns area, mean", lambda: model.columns == ["area", "mean"]),
                        ("columns + holes", lambda: model.columns[-1] == "holes"), ("columns - mean", lambda: "mean" not in model.columns),
                        ("range area 100 350", lambda: model.counts()["passing"] == 2), ("only on", lambda: len(model.order) == 2), ("numbers off", lambda: model.show_numbers == "off"),
                        ("limits area 250..", lambda: model.good.sum() == 2), ("layout below", lambda: model.layout == "below"), ("look 7", lambda: model.numbers[model.anchor] == 7),
                        ("zoom 4 120,80", lambda: model.wanted_view == ("4", (120, 80)))):
        assert model.run(text).endswith("."), text
        assert check(), text


@pytest.mark.parametrize("text", ["", "dance", "select x", "select 99", "sort", "sort aera", "columns nothing", "only maybe", "layout up", "zoom", "zoom -2", "zoom 4 999,1", "range", "limits area"])
def test_run_refuses_with_a_reason(model, text):
    with pytest.raises(ValueError):
        model.run(text)


def test_repeat_gives_the_same_on_the_next_picture(model, scene):
    model.where("area > 100 and mean < 200")
    model.set_limits("rect_length ..25")
    space = {}
    exec(model.repeat("python").replace("fullseye.show", "show"), {"labels": scene[0], "picture": scene[1], "show": lambda x, kind, options: space.update(x=x, **options)})
    again = F.FeatureModel.from_labels(space.pop("x"), **space)
    assert (again.passing == model.passing).all() and (again.good == model.good).all()
    assert '--set "where=area > 100 and mean < 200"' in model.repeat()


def test_new_data_keeps_what_makes_sense(model, scene):
    model.where("area > 100")
    model.select([7, 9])
    model.sort("area", True)
    labels = np.where(scene[0] == 9, 0, scene[0])
    new = F.FeatureModel(F.make_item(labels), model)             # region 9 has gone, and so has the picture
    assert new.numbers[new.selected].tolist() == [7] and new.sorting == ("area", True) and str(new.condition) == "area > 100"
    assert "mean" not in new.columns
    model.where("mean > 100")
    assert "condition was removed" in F.FeatureModel(F.make_item(labels), model).sentence()


@pytest.mark.parametrize("value, told", [
    (np.random.default_rng(0).random((5, 5)), "fractions"), (np.full((5, 5), np.nan), "NaN"), (-np.ones((5, 5), int), "larger"), (np.zeros((0, 5)), "height and width"),
    (np.arange(256, dtype=np.uint8).reshape(16, 16) // 2 * 2, "grey picture"), ("no_such_file.png", "no_such_file"), ([["a", "b"]], "numbers"), (np.zeros((3, 4, 5, 6)), "height and width")])
def test_wrong_input(value, told):
    with pytest.raises((ValueError, OSError), match=told):
        F.make_item(value)


def test_too_much_and_wrong_options(scene):
    with pytest.raises(ValueError, match="too many"):
        F.make_item(np.broadcast_to(np.uint8(0), (20000, 20000)))
    with pytest.raises(ValueError, match="same size"):
        F.make_item(scene[0], image=np.zeros((5, 5)))
    with pytest.raises(ValueError, match="scale"):
        F.make_item(scene[0], scale=-1)
    with pytest.raises(ValueError, match="needs a scale"):
        F.make_item(scene[0], unit="mm")
    with pytest.raises(ValueError, match="unknown option"):
        F.make_item(scene[0], wher="area > 2")
    with pytest.raises(ValueError):
        F.make_item(scene[0], where="aera > 2")


def test_empty_picture_and_huge_labels():
    empty = F.FeatureModel.from_labels(np.zeros((10, 10), np.uint8))
    assert empty.count == 0 and "no regions" in empty.sentence() and empty.to_image().size[0] >= 10
    json.loads(empty.to_json())
    labels = np.zeros((10, 10), np.int64)
    labels[3:5, 3:5] = 2 ** 40
    assert F.FeatureModel.from_labels(labels).numbers.tolist() == [2 ** 40]


def test_picture_with_nan_and_infinity(scene):
    picture = scene[1].astype(float)
    picture[12, 12], picture[50, 12] = np.nan, np.inf
    model = F.FeatureModel.from_labels(scene[0], picture)
    model.where("mean > 0")
    model.set_columns("all")
    json.loads(model.to_json("all"))
    assert model.count == 4 and model.sentence()


def test_files(model, tmp_path):
    model.where("area >= 200")
    model.set_limits("area ..250")
    for ending in ("csv", "tsv", "json", "png"):
        model.save(tmp_path / ("t." + ending))
    rows = list(csv.reader(io.StringIO((tmp_path / "t.csv").read_text("utf-8-sig"))))
    assert rows[0][:3] == ["number", "result", "area [px²]"] and [r[:3] for r in rows[1:3]] == [["3", "pass", "200"], ["7", "fail", "300"]]
    data = json.loads((tmp_path / "t.json").read_text("utf-8"))
    assert [r["number"] for r in data["regions"]] == [3, 7, 12] and data["where"] == "area >= 200"
    assert Image.open(tmp_path / "t.png").size[0] >= 140
    with pytest.raises(ValueError, match=".csv"):
        model.save(tmp_path / "t.xlsx")


def test_marked_and_kept(model):
    assert model.marked() is None
    model.select([3])
    assert model.marked()["value"].startswith("region 3: area 200 px²")
    model.where("area > 250")
    assert set(np.unique(model.kept())) == {0, 7, 12}


def test_every_word_in_every_language():
    size = {len(row) for row in WORDS.values()}
    assert size == {7} and all(all(row) for row in WORDS.values())
    for key, row in WORDS.items():
        assert len({text.count("%") for text in row}) == 1, key
    assert not all(REVIEWED.values() if isinstance(REVIEWED, dict) else REVIEWED)
