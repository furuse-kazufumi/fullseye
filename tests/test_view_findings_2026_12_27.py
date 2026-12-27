"""What got in the way when the windows were used with photographs: conditions that stay for other things, outlines lost in the colours, numbers over
small regions, neon colours, 1.28e+04 %, and a wrong number of seconds."""
import time

import numpy as np
import pytest

import fullseye_view
import fullseye_view_colours
import fullseye_view_features_model as features
from _view_features import app, pane, pane_type, scene  # noqa: F401
from fullseye_view_features_model import FeatureModel, pack
from fullseye_view_features_pane import percent
from test_windows_134_2026_12_25 import Person, person  # noqa: F401


def show(pane, labels, serial, called, image=None):
    pane.called = called
    pane.set_content(pack(labels, image=image), serial)


@pytest.fixture
def two(scene):
    labels = scene[0]
    return labels, labels[:, ::-1].copy()


def test_other_things_lose_the_condition_and_say_so(pane, two):
    show(pane, two[0], 100, "screws")
    pane.command("where area > 100")
    pane.command("sort area desc")
    pane.command("select 3")
    heard = []
    pane.status.connect(heard.append)
    show(pane, two[1], 101, "pills")
    model = pane.model
    assert (str(model.condition), model.sorting, model.selected.any(), pane.field.text()) == ("", ("number", False), False, "")
    assert model.set_aside == ("screws", ["condition", "selection", "order"]) and any("screws" in line for line in heard)
    pane.command("where holes > 0")
    show(pane, two[0], 100, "screws")                            # back: what was chosen for the screws is there again
    assert (str(pane.model.condition), pane.model.sorting, pane.model.numbers[pane.model.selected].tolist()) == ("area > 100", ("area", True), [3])
    show(pane, two[1], 101, "pills")
    assert str(pane.model.condition) == "holes > 0"


def test_the_next_part_and_a_held_condition_keep_it(pane, two):
    show(pane, two[0], 100, "part_01")
    pane.command("where area > 100")
    show(pane, two[1], 101, "part_02")
    assert str(pane.model.condition) == "area > 100" and pane.model.set_aside is None
    pane.command("hold on")
    show(pane, two[0], 102, "bolts")
    assert str(pane.model.condition) == "area > 100" and pane.model.hold
    pane.command("hold off")
    show(pane, two[1], 103, "nuts")
    assert str(pane.model.condition) == ""


def test_another_step_over_the_same_picture_keeps_it(pane, two):
    image = (two[0] > 0).astype(np.uint8) * 200
    show(pane, two[0], 100, "labels", image)
    pane.command("where area > 100")
    show(pane, two[0], 101, "opened", image)
    assert str(pane.model.condition) == "area > 100"


def test_the_outline_keeps_away_from_the_colours_of_the_picture():
    flat = lambda *c: np.full((50, 50, 3), c, np.uint8)  # noqa: E731
    assert features.mark_for(None) == features.mark_for(np.zeros((9, 9), np.uint8)) == features.MARKS[0]
    for colour in features.MARKS:                                # a picture full of one of them gets another one
        assert features.mark_for(flat(*colour)) != colour
    pills = np.concatenate([flat(250, 250, 250), flat(110, 190, 235), flat(20, 20, 22)])
    chosen = features.mark_for(pills)
    distance = lambda c: np.linalg.norm(features._lab(pills[::50, 0].astype(float)) - features._lab(np.array(c, float)), axis=1).min()  # noqa: E731
    assert chosen != features.MARKS[0] and distance(chosen) > 2 * distance(features.MARKS[0])
    assert features.mark_for(pills / 255.0) == chosen


def test_a_number_does_not_cover_a_small_region(pane):
    labels = np.zeros((1600, 1600), np.int32)
    for i in range(16):                                          # thin rings and bars: a large box, few pixels
        y, x = 50 + 390 * (i // 4), 50 + 390 * (i % 4)
        labels[y:y + 250, x:x + 8] = i + 1
        labels[y:y + 8, x:x + 250] = i + 1
    show(pane, labels, 100, "")
    pane.grab()
    canvas = pane.canvas
    sample, taken = canvas._regions(), np.zeros((canvas.height() // 4 + 2, canvas.width() // 4 + 2), bool)
    for row in range(16):
        tag = canvas._tag(row, taken, np.zeros_like(taken), False, True)
        assert sample is not None and (tag is None or tag[5] is not None), row     # beside, with a line


def test_percent():
    assert [percent(v) for v in (128, 0.5312, 1, 16, 9.999)] == ["12800 %", "53.12 %", "100 %", "1600 %", "999.9 %"]


def test_quiet_colours_outside_of_the_grey_range():
    colours = np.array(list(fullseye_view_colours.outside("gray").values()))
    assert (colours.max(1) - colours.min(1)).max() < 0.75        # neon: near 1


def test_a_colour_picture_says_what_can_be_done():
    with pytest.raises(ValueError, match="brightness"):
        fullseye_view_colours.settings(np.zeros((4, 4, 3), np.uint8), "viridis")


def test_a_viewer_that_ends_at_once_is_not_said_to_have_been_silent(monkeypatch):
    class Ended:
        @staticmethod
        def poll():
            return 7

    def opener(_name):
        raise OSError

    monkeypatch.setattr(fullseye_view, "_start", lambda name: Ended())
    begun = time.monotonic()
    with pytest.raises(fullseye_view.ViewError) as told:
        fullseye_view._started("nowhere", opener)
    assert "60 seconds" not in str(told.value) and "exit code 7" in str(told.value) and time.monotonic() - begun < 25


def test_the_arrow_sticks_in_the_target(app):
    from PySide6 import QtCore, QtGui

    import fullseye_view_arrow
    plain = QtGui.QPixmap(256, 256)
    plain.fill(QtGui.QColor(20, 184, 166))
    icon = fullseye_view_arrow.pinned_icon(QtGui, QtCore, QtGui.QIcon(plain))
    red = QtGui.QColor(fullseye_view_arrow.ARROW)
    for size in fullseye_view_arrow.SIZES:
        image = icon.pixmap(QtCore.QSize(size, size), 1.0).toImage()
        assert image.width() == size
        near = [(x, y) for y in range(size) for x in range(size) if image.pixelColor(x, y).red() > 220 and image.pixelColor(x, y).green() < 110]
        assert 0.03 < len(near) / size ** 2 < 0.3 and min(x for x, _ in near) >= size * 0.35 and max(y for _, y in near) <= size * 0.65, size
        assert image.pixelColor(1, size - 2) == QtGui.QColor(20, 184, 166)     # the rest of the target is as it was
    assert red.name() == "#ff2d2d"


def test_pinned_and_released(person):  # noqa: F811
    fullseye_view.show(np.zeros((40, 60), np.uint8))
    at = "windows[1].windowIcon().pixmap(QtCore.QSize(32, 32), 1.0).toImage().pixelColor(24, 7).name()"
    before = person.does(at)
    person.does("windows[1].pin.setChecked(True)")
    assert person.does(at) == "#ff2d2d" != before
    person.does("windows[1].pin.setChecked(False)")
    assert person.does(at) == before
