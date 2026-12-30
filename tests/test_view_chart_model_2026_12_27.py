import csv
import json
import os
import subprocess
import sys

import numpy as np
import pytest

import fullseye_view_chart_draw as draw
import fullseye_view_chart_model as charts
import fullseye_view_chart_words as words
from fullseye_view_chart_model import Model


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication(["test"])

rng = np.random.default_rng(7)
GREY = rng.integers(0, 256, (90, 120), np.uint8)
DEEP = rng.integers(0, 65536, (90, 120), np.uint16)
RGB = rng.integers(0, 256, (90, 120, 3), np.uint8)
FLOAT = rng.normal(0, 3, (90, 120))


def slow_hue(image):
    """Hue in degrees and colourfulness in %, written down once more in the plain way."""
    a = image.astype(np.float64) / 255
    most, least = a.max(2), a.min(2)
    c = most - least
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    with np.errstate(all="ignore"):
        h = np.where(most == r, (g - b) / c % 6, np.where(most == g, (b - r) / c + 2, (r - g) / c + 4)) * 60
    return h, c * 100


# -- counts and selections against brute force ------------------------------------------ #
@pytest.mark.parametrize("image", [GREY, DEEP, GREY > 99, GREY.astype(np.int16) - 100], ids=["8 bit", "16 bit", "bool", "signed"])
def test_every_level_of_whole_numbers_is_counted_exactly(image):
    model = Model([image])
    codes = model.finish().picture.get("level:grey")
    values, counts = np.unique(image.astype(np.int64), return_counts=True)
    found = codes.counts[:model.levels.count]
    assert np.array_equal(found[found > 0], counts) and codes.step == 1
    assert np.array_equal([int(model.levels.low(c)) for c in np.flatnonzero(found)], values)


@pytest.mark.parametrize("image,low,high", [(GREY, 40, 90), (DEEP, 1000, 30001), (GREY, 77, 77), (GREY, 0, 255)])
def test_range_is_inclusive_and_picture_and_share_agree(image, low, high):
    model = Model([image])
    model.select_range(low, high)
    want = (image >= low) & (image <= high)
    assert np.array_equal(model.mask(), want)
    assert model.selection()["pixels"] == want.sum()
    assert model.share() == pytest.approx(want.mean())


@pytest.mark.parametrize("kind", [np.float32, np.float64])
def test_repeating_a_selection_of_real_numbers_gives_the_same_pixels(kind):
    image = FLOAT.astype(kind)
    model = Model([image])
    model.select_range(-1.2345, 2.5)
    facts = model.selection()
    assert np.array_equal((image >= facts["low"]) & (image <= facts["high"]), model.mask())
    assert np.array_equal(charts.threshold(image, facts["low"], facts["high"]), model.mask())


def test_hue_range_over_red_matches_brute_force():
    model = Model([RGB])
    model.select_hue(350, 20, 10, 100)
    h, c = slow_hue(RGB)
    sure = (np.abs(h - 350) > 0.6) & (np.abs(h - 20) > 0.6) & (np.abs(c - 10) > 1.2)           # half a degree and 1.1 % are one step
    want = ((h >= 350) | (h <= 20)) & (c >= 10)
    assert sure.mean() > 0.9 and np.array_equal(model.mask()[sure], want[sure])


def test_grey_pixels_have_no_hue():
    image = np.repeat(GREY[..., None], 3, 2)
    model = Model([image])
    model.select_hue(0, 359.5, 0, 100)
    assert model.selection()["pixels"] == 0


def test_box_of_two_features_matches_brute_force():
    model = Model([RGB])
    model.select_box(50, 120, 200, 255)
    want = (RGB[..., 0] >= 50) & (RGB[..., 0] <= 120) & (RGB[..., 1] >= 200)
    assert np.array_equal(model.mask(), want) and model.selection()["pixels"] == want.sum()


def test_gradient_is_the_slope_per_pixel():
    ramp = np.add.outer(np.arange(60) * 0, np.arange(80) * 3).astype(np.float64)
    got = Model([ramp]).picture.values("gradient", slice(None), 1)
    assert got[5:-5, 5:-5] == pytest.approx(3.0)


@pytest.mark.parametrize("seed", range(6))
def test_regions_without_scipy_are_the_same(seed):
    ndimage = pytest.importorskip("scipy.ndimage")
    mask = np.random.default_rng(seed).random((70, 91)) < 0.1 + 0.13 * seed
    assert charts._regions_numpy(mask) == ndimage.label(mask, np.ones((3, 3)))[1]


def test_regions_of_a_known_picture():
    image = np.zeros((20, 20), np.uint8)
    image[2:5, 2:5] = image[5, 5] = image[10:12, 3:9] = 200     # the first two touch at a corner: one region
    model = Model([image])
    model.select_range(100, 255)
    assert model.count() == 2 and model.selection()["pixels"] == 22


def test_otsu_separates_two_groups():
    image = np.where(rng.random((80, 80)) < 0.4, 50, 180).astype(np.uint8) + rng.integers(0, 10, (80, 80), np.uint8)
    model = Model([image])
    model.start_threshold()
    assert 59 < model.selected_values()[0] <= 180
    assert np.array_equal(model.mask(), image >= 100)


def test_statistics_match_numpy():
    facts = Model([DEEP]).statistics()
    assert facts["mean"] == pytest.approx(DEEP.mean()) and facts["std"] == pytest.approx(DEEP.std())
    assert (facts["min"], facts["max"], facts["count"]) == (DEEP.min(), DEEP.max(), DEEP.size)
    assert abs(facts["median"] - np.median(DEEP)) <= 1


def test_large_picture_first_look_is_marked_and_then_exact():
    image = np.zeros((2000, 2400), np.float32)
    image[:, 1201:] = 1.0
    model = Model([image], view="joint")
    model.draw(480, 360)
    rough = model.wanted()
    model.finish()
    assert rough and not model.wanted()
    model.set(view="histogram")
    model.finish()
    model.select_range(0.5, 1.0)
    assert model.selection()["pixels"] == 2000 * 1199 and model.selection()["exact"]


def test_reduced_mask_loses_no_single_pixel():
    image = np.zeros((300, 400), np.uint8)
    image[123, 257] = 255
    model = Model([image])
    model.select_range(200, 255)
    small = model.mask(step=8, thick=True)
    assert small.shape == (38, 50) and small.sum() == 1 and small[123 // 8, 257 // 8]


def test_coloured_mask_shows_the_same_pixels():
    model = Model([GREY])
    model.select_range(100, 200)
    assert np.array_equal(model.mask(step=2, ink=0x80402010) == 0x80402010, model.mask(step=2))


# -- profile ------------------------------------------------------------------------------ #
def test_profile_follows_the_line_between_the_pixels():
    plane = np.add.outer(np.arange(50) * 10.0, np.arange(60) * 1.0)
    model = Model([plane])
    model.set_line(1, 2, 41, 32)
    curve = model.profile()
    x, y = np.linspace(1, 41, curve["curves"][0]["values"].size), np.linspace(2, 32, curve["curves"][0]["values"].size)
    assert curve["length"] == 50 and curve["curves"][0]["values"] == pytest.approx(10 * y + x)


def test_edges_are_found_between_the_pixels_with_their_distance():
    x = np.arange(200.0)
    from math import erf
    row = np.array([100 + 80 * (erf((v - 50.3) / 2) - erf((v - 120.8) / 2)) / 2 for v in x])
    model = Model([np.tile(row, (20, 1))], units={"length": "mm", "per_pixel": 0.5})
    model.set_line(0, 10, 199, 10)
    edges = model.profile()["edges"]
    assert [e["rise"] for e in edges] == [True, False]
    assert edges[0]["at"] == pytest.approx(50.3 * 0.5, abs=0.05)
    assert edges[0]["next"] == pytest.approx(70.5 * 0.5, abs=0.05)
    assert model.profile()["unit"] == "mm"


def test_flat_line_has_no_edges_and_width_averages():
    noisy = 100 + rng.normal(0, 5, (100, 300))
    assert Model([np.full((9, 90), 7.0)]).profile()["edges"] == []
    model = Model([noisy])
    model.set_line(5, 50, 295, 50)
    one = model.profile()["curves"][0]["values"].std()
    model.set(line_width=25)
    assert model.profile()["curves"][0]["values"].std() < one / 3


def test_measure_marks_a_part_of_the_line():
    model = Model([GREY])
    model.do("line 0 10 100 10")
    text = model.do("measure 20 60")
    assert model.along == (20, 60) and model.selection()["length"] == 40 and "40" in text


# -- commands that repeat the choice ------------------------------------------------------- #
@pytest.fixture
def files(tmp_path):
    from PIL import Image
    Image.fromarray(GREY).save(tmp_path / "grey.png")
    Image.fromarray(RGB).save(tmp_path / "colour.png")
    return tmp_path


def run(command, folder):
    env = dict(os.environ, PYTHONPATH=os.path.dirname(charts.__file__), PYTHONIOENCODING="utf-8")
    words_ = command.replace("OUT.png", "out.png").split()
    start = [sys.executable, "-m", "imgevolve"] if words_[1] == "apply" else [sys.executable, "-m", "fullseye_view_chart_model"]
    result = subprocess.run(start + words_[1 if words_[1] == "apply" else 2:], cwd=folder, env=env, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    from PIL import Image
    return np.asarray(Image.open(folder / "out.png").convert("L")) > 127


@pytest.mark.parametrize("name,text", [("grey.png", "range 101 200"), ("colour.png", "hue 350 20 15 90"), ("colour.png", "box 20 90 100 250")])
def test_own_commands_repeat_the_choice_exactly(files, name, text):
    model = Model([RGB if name == "colour.png" else GREY], paths=[str(files / name)])
    model.do(text)
    command = model.command()
    assert command.startswith("fullseye chart ")
    assert np.array_equal(run(command, files), model.mask())


@pytest.mark.parametrize("low", [1, 125, 200, 255])
def test_threshold_of_fullseye_1_3_2_repeats_the_choice_exactly(files, low):
    pytest.importorskip("imgevolve")
    model = Model([GREY], paths=[str(files / "grey.png")])
    model.select_range(low, 255)
    command = model.command()
    assert command.startswith("fullseye apply threshold ")
    assert np.array_equal(run(command, files), model.mask())


def test_python_command_runs_as_it_is(files):
    model = Model([RGB])
    model.do("hue 100 220")
    space = {"fullseye_view_chart_model": charts, "image": RGB}
    assert np.array_equal(eval(model.commands()["python"], space), model.mask())


# -- state --------------------------------------------------------------------------------- #
def test_replacing_keeps_selection_zoom_and_line_where_they_make_sense():
    model = Model([GREY])
    model.do("line 3 4 50 60")
    model.do("view histogram")
    model.do("range 30 60")
    model.zoom_to(10, 100)
    before = model.visible()
    model.replace([GREY[::-1]], keep=True)
    assert model.selected_values()[:2] == (30, 60) and model.visible() == before and model.line == ((3, 4), (50, 60))
    model.replace([GREY[:20, :20]], keep=True)                    # the line does not fit any more, the range does
    assert model.selected_values()[:2] == (30, 60) and not model.own_line
    model.replace([GREY], keep=False)
    assert model.selection() is None


def test_range_goes_over_to_a_picture_with_more_bits_by_its_values():
    model = Model([GREY])
    model.select_range(30, 60)
    model.replace([DEEP], keep=True)
    assert model.selected_values()[:2] == (30, 60)


def test_several_pictures_have_one_axis_and_their_own_share():
    model = Model([GREY, (GREY // 2).astype(np.uint8)], ["a", "b"])
    model.select_range(0, 63)
    assert model.share(model.pictures[1]) == pytest.approx((GREY // 2 <= 63).mean())
    assert len(model.numbers()["pictures"]) == 2


def test_everything_can_be_said_as_text():
    model = Model([RGB])
    for text in ("view wheel", "hue 10 50", "features red blue", "box 0 50 0 50", "line 1 1 50 50", "width 3", "edges 0.5", "measure 5 20", "view histogram", "channel red",
                 "range 5 90", "threshold auto", "channels on", "log on", "cumulative on", "zoom 10 90", "zoom fit", "numbers", "clear", "view scatter"):
        assert model.do(text).endswith("."), text
    assert model.do("point 3 4") == "x=3, y=4: (%d, %d, %d)" % tuple(RGB[4, 3])


def test_sentence_and_numbers_are_plain_json():
    model = Model([RGB], ["part 7"])
    model.do("hue 350 20")
    json.dumps(model.numbers(), allow_nan=False)
    assert "part 7" in model.sentence() and "350 to 20 degrees" in model.sentence()


# -- wrong and strange input ----------------------------------------------------------------- #
@pytest.mark.parametrize("image,part", [(np.zeros((0, 4)), "empty"), (np.zeros(5), "height, width"), (np.zeros((3, 3), complex), "numbers"),
                                        (np.array([["a"]]), "numbers"), (np.zeros((2, 2, 2, 2)), "height, width")])
def test_wrong_pictures_are_refused_with_what_was_expected(image, part):
    with pytest.raises(ValueError, match=part):
        Model([image])


@pytest.mark.parametrize("image", [np.full((8, 9), np.nan), np.full((8, 9, 3), np.nan), np.full((8, 9), np.inf, np.float32)], ids=["grey", "colour", "inf"])
@pytest.mark.parametrize("view", ["histogram", "profile", "joint", "scatter"])
def test_a_picture_without_a_finite_number_has_nothing_to_zoom(image, view):
    model = charts.from_item(charts._packed(image, "x", view=view))
    with pytest.raises(ValueError, match="no finite number"):
        model.visible()
    if view in ("joint", "scatter"):
        with pytest.raises(ValueError, match="no finite number"):
            charts.from_item(charts._packed(image, "x", view=view, zoom=(0, 1)))
    with pytest.raises(ValueError, match="no finite number"):
        model.picture.get("level:grey")


@pytest.mark.parametrize("text", ["", "foo", "range", "range a b", "range nan 3", "hue 1", "box 1 2", "line 0 0 0 0", "view x", "channel pink", "log maybe", "zoom 5 5"])
def test_wrong_words_are_refused_and_change_nothing(text):
    model = Model([RGB])
    model.do("range 5 90")
    before = json.dumps(model.numbers())
    with pytest.raises(ValueError, match="expected|unknown"):
        model.do(text)
    assert json.dumps(model.numbers()) == before


def _strange():
    holes = FLOAT.copy()
    holes[3:9], holes[0, 0], holes[1, 1] = np.nan, np.inf, -np.inf
    return {"nan": holes, "all nan": np.full((4, 4), np.nan), "1e300": np.array([[1e300, -1e300], [0, 1]]), "limit": np.array([[1.7e308, -1.7e308]]),
            "1e-310": np.abs(FLOAT) * 1e-310, "constant": np.full((5, 5), 7.0), "one pixel": np.array([[3]], np.uint8), "column": np.arange(9)[:, None],
            "int64": np.array([[-2 ** 63, 2 ** 63 - 1]]), "uint64": np.array([[0, 2 ** 64 - 1]], np.uint64), "half": FLOAT.astype(np.float16),
            "colour nan": np.where(RGB > 200, np.nan, RGB / 1.0), "alpha": np.dstack([RGB, GREY])}


@pytest.mark.parametrize("name", list(_strange()))
@pytest.mark.parametrize("view", charts.VIEWS)
def test_strange_numbers_never_break_the_chart(name, view):
    model = Model([_strange()[name]], view=view)
    for size in ((480, 360), (60, 40), (3, 2), (1900, 1000)):
        model.draw(*size)
    model.draw(480, 360)
    try:
        model.press(150, 150)
        model.drag(320, 220)
        model.release()
        model.move(200, 200)
        model.draw_over()
        model.hover_text()
        model.zoom_by(2, 200, 150)
        model.draw(480, 360)
        json.dumps(model.numbers(), allow_nan=False)
        model.sentence()
    except ValueError as exc:                                    # a sentence for the person, nothing else
        assert len(str(exc)) > 15


def test_missing_numbers_are_told_and_never_selected():
    image = FLOAT.copy()
    image[:3] = np.nan
    model = Model([image])
    model.select_range(-100, 100)
    assert not model.mask()[:3].any() and model.mask()[3:].all() and model.statistics()["left_out"] == 360


# -- files, words, drawings of others ----------------------------------------------------------- #
@pytest.mark.parametrize("view", charts.VIEWS)
def test_files_png_svg_csv(tmp_path, view):
    from xml.etree import ElementTree
    from PIL import Image
    model = Model([RGB], ["<a & b>"], view=view)
    model.save(str(tmp_path / "a.png"), 480, 360, scale=2)
    assert Image.open(tmp_path / "a.png").size == (960, 720)
    model.save(str(tmp_path / "a.svg"))
    assert ElementTree.parse(tmp_path / "a.svg").getroot().tag.endswith("svg")
    model.save(str(tmp_path / "a.csv"))
    with open(tmp_path / "a.csv", encoding="utf-8-sig", newline="") as f:
        assert len(list(csv.reader(f))) > 10


def test_csv_holds_the_exact_counts_and_no_formulas(tmp_path):
    model = Model([GREY], ["=1+1"])
    model.save(str(tmp_path / "a.csv"))
    with open(tmp_path / "a.csv", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    cells = [cell for row in rows for cell in row]
    assert len(cells) > 400
    assert not any(cell.startswith("=") for cell in cells)
    counts = {int(float(r[0])): int(float(r[-1])) for r in rows if len(r) >= 2 and r[0].isdigit() and r[-1].isdigit()}
    assert all(counts.get(v, 0) == n for v, n in zip(*np.unique(GREY, return_counts=True)))


def test_wrong_file_type_is_refused(tmp_path):
    with pytest.raises(ValueError, match="png"):
        Model([GREY]).save(str(tmp_path / "a.xyz"))


def test_words_are_complete_in_seven_languages():
    assert tuple(words.LANGUAGES) == ("en", "ja", "zh", "tw", "ko", "de", "fr")
    for key in words.WORDS:
        texts = [words.word(key, lang) for lang in words.LANGUAGES]
        assert all(texts) and len({t.count("%s") for t in texts}) == 1, key
    assert not any(words.REVIEWED[lang] for lang in words.LANGUAGES if lang != "en")


def test_drawing_of_another_module(tmp_path, monkeypatch):
    monkeypatch.setattr(charts, "DRAWINGS", {})
    seen = {}

    def mine(data, width, height, dark, lang):
        seen.update(data)
        return np.full((int(height), int(width), 3), 90, np.uint8)
    charts.register_drawing("mine", mine, {"en": "Mine"})
    model = Model([GREY], view="mine")
    model.save(str(tmp_path / "m.png"))
    assert np.array_equal(seen["images"][0], GREY)

    def broken(*_a):
        raise RuntimeError("no such thing")
    with pytest.raises(ValueError):
        charts.register_drawing("hue", mine)
    charts.register_drawing("scene", lambda data, w, h, dark, lang: draw.Scene(w, h, "#ffffff"))
    Model([GREY], view="scene").draw(480, 360)


def test_failing_foreign_drawing_becomes_a_message(monkeypatch):
    monkeypatch.setattr(charts, "DRAWINGS", {})
    for name, function in (("bad", lambda *a: 1 / 0), ("run", lambda *a: (_ for _ in ()).throw(RuntimeError("out of paper"))), ("none", lambda *a: None), ("gone", "no_module_x:f")):
        charts.register_drawing(name, function)
        texts = [s for s in Model([GREY], view=name).draw(480, 360) if s[0] == "text"]
        assert texts, name


def test_model_does_not_load_qt():
    code = "import sys, fullseye_view_chart_model as m, numpy as np; m.Model([np.eye(9)]).draw(480, 360); assert not [n for n in sys.modules if 'PySide' in n]"
    env = dict(os.environ, PYTHONPATH=os.path.dirname(charts.__file__))
    assert subprocess.run([sys.executable, "-c", code], env=env).returncode == 0


@pytest.mark.parametrize("low,high,most", [(0, 255, 8), (0, 65535, 10), (-1e-9, 3e-9, 5), (1e300, 2e300, 6), (0.1, 0.3, 4)])
def test_ticks_are_round_inside_and_not_too_many(low, high, most):
    marks = np.asarray(draw.ticks(low, high, most))
    assert 2 <= len(marks) <= most + 1 and marks.min() >= low - abs(low) * 1e-9 and marks.max() <= high * (1 + 1e-9)
    assert np.allclose(np.diff(marks), np.diff(marks)[0])


@pytest.mark.parametrize("pair,box", [(("hue", "chroma"), (6, 61.5, 15.5, 67.8)), (("grey", "gradient"), (20, 80, 3.3, 41)), (("brightness", "chroma"), (30.1, 88, 10, 90))])
def test_command_of_a_box_is_short_and_exact(pair, box):
    for image in (RGB, RGB.astype(np.float32) / 255):
        model = Model([image], view="joint", features=pair)
        if image is not RGB:                                     # other numbers, other steps: a tenth to three quarters of each axis
            axes = model.finish().picture.get(model._key()).axes
            box = [v for a in axes for v in (a.low(a.count // 10), a.high(a.count * 3 // 4))]
        model.select_box(*box)
        python = model.commands()["python"]
        assert len(python) < 110, python
        assert np.array_equal(eval(python, {"fullseye_view_chart_model": charts, "image": image}), model.mask())


def test_no_command_is_promised_where_the_axes_come_from_several_pictures():
    model = Model([FLOAT, FLOAT * 5], view="joint")
    model.select_box(-1, 1, 0, 3)
    assert model.commands() == {} and model.selection()["pixels"] > 0
