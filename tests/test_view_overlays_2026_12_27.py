"""What a window lays over its content can be hidden by kind, all at once, and for a screenshot; no number and no original picture changes.

Nothing appears on a screen, and the clipboard is that of the platform "offscreen"."""
import hashlib
import importlib
import json

import numpy as np
import pytest

import fullseye_view as view
import fullseye_view_overlays as overlays
from fullseye_view_kinds import KINDS

pytest.importorskip("PySide6")
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

import _demo_diagram as drawings  # noqa: E402
from _view_desk import empty_clipboard  # noqa: E402,F401
from _view_time import made  # noqa: E402
from test_windows_134_2026_12_25 import Person, person  # noqa: E402,F401

GREY = np.tile(np.arange(64, dtype=np.uint8) * 3, (48, 1))
HEIGHT = np.hypot(*np.mgrid[-24:24, -32:32]).astype(np.float32)
TWO = np.zeros((60, 80), np.uint8)
TWO[10:30, 8:30], TWO[35:55, 40:75] = 1, 2


# --------------------------------------------------------------------------- #
# the words
# --------------------------------------------------------------------------- #
def test_the_words_say_what_is_hidden():
    everything = overlays.ALL
    assert overlays.read("none") == everything and overlays.read("all", everything) == frozenset() == overlays.read("on")
    assert overlays.read("legend scale") == everything - {"legend", "scale"}
    assert overlays.read("legend off", {"mark"}) == {"mark", "legend"} and overlays.read("-legend +mark", {"mark"}) == {"legend"}
    assert overlays.read("colour bar off, scale bar on", {"scale"}) == {"colours"}
    assert overlays.read(["back"]) == "back" and overlays.read("screenshot") == "tidy"
    for wrong in ("", "legnd", "off legend", "-none"):
        with pytest.raises(ValueError, match="legend"):
            overlays.read(wrong)


def test_every_word_has_six_languages():
    from fullseye_view_widget import _WORDS
    for text in (*overlays.NAMES.values(), "Laid over the content", "Hide all that is laid over the content", "Show it again", "Nothing is laid over this content",
                 "Tidy for a screenshot", "Bring everything back (Esc)", "Esc or the right mouse button brings everything back", "without: %s",
                 "the mark is set, but marks are hidden", "Copy only the original picture", "Copy as seen in the window", "Save only the original picture…",
                 "Save as seen in the window…"):
        assert len(_WORDS[text]) == 6 and all(_WORDS[text]), text


# --------------------------------------------------------------------------- #
# every kind of window
# --------------------------------------------------------------------------- #
def film():
    from fullseye_view_video_model import pack
    return pack(np.stack([np.roll(GREY, i, 1) for i in range(6)]), rate=10)


def lens():
    from fullseye_view_lens_model import LensModel, pack
    return pack(LensModel())


CASES = {
    "picture": (lambda: view.pack(HEIGHT, lut="viridis"), {"mark", "colours"}),
    "features": (lambda: view.pack(TWO, "features"), {"regions", "numbers", "selection"}),
    "3d": (lambda: view.pack(HEIGHT, "height"), {"mark", "axes", "scale", "colours"}),
    "lens": (lens, {"names", "dimensions", "scale", "selection"}),
    "diagram": (lambda: view.pack(drawings.spi()), {"selection", "time"}),
    "video": (film, {"mark", "captions"}),
    "graph": (lambda: view.pack({"series": {"a": [1, 3, 2], "b": [2, 1, 3]}, "limits": [None, 2.5]}, "graph"), {"legend", "limits"}),
    "timing": (lambda: view.pack(made(limit=200.0)), {"legend", "limits"}),
    "text": (lambda: view.pack("words", "text"), set()),
    "number": (lambda: view.pack(3.5, "number"), set()),
}


def settle(seconds=0.12):
    QTest.qWait(int(seconds * 1000))


def person_marks(kind, pane):
    """The person clicks, as far as this makes something appear over the content."""
    if kind in ("picture", "video", "3d"):
        target = pane if kind == "3d" else pane.canvas.viewport() if kind == "picture" else pane.canvas
        QTest.mouseClick(target, QtCore.Qt.MouseButton.LeftButton, pos=target.rect().center())
    elif kind == "features":
        pane.command("select 1")
    elif kind == "lens":
        pane.command("select S2")
    elif kind == "diagram":
        pane.command("select " + pane.model.elements[1].id)
        pane.command("cursor 9.5 25")
    elif kind == "timing":
        pane.chart.plot = "cycles"


@pytest.fixture
def open_pane():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["tests"])
    panes = []

    def make(kind):
        module = importlib.import_module(KINDS[kind][1])
        pane = (getattr(module, kind + "_pane", None) or module.pane_class)(QtWidgets, QtGui, QtCore)()
        panes.append(pane)
        pane.resize(2400 if kind == "timing" else 900, 640)     # the legend of the timing has no room in a narrow window
        pane.set_content(CASES[kind][0](), 1)
        pane.show()
        settle()
        person_marks(kind, pane)
        settle(0.3)
        return pane
    yield make
    for pane in panes:
        pane.release()
        pane.close()
        pane.deleteLater()
    app.processEvents()


def shot(pane):
    settle()
    image = pane.grab().toImage().convertToFormat(QtGui.QImage.Format.Format_RGB32)
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())[:, :image.width() * 4].copy()


def plain(value):
    """The content as bytes, to compare."""
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    return (value.shape, str(value.dtype), hashlib.sha256(value.tobytes()).hexdigest()) if isinstance(value, np.ndarray) else repr(value)


def the_data(pane):
    try:
        return plain(pane.data())
    except ValueError as exc:                                    # a text holds no numbers
        return str(exc)


@pytest.mark.parametrize("kind", CASES)
def test_every_overlay_hides_alone_and_comes_back_exactly(open_pane, kind):
    pane = open_pane(kind)
    there = pane.overlays()
    assert set(there) >= CASES[kind][1] and all(there.values()), there
    before, content = shot(pane), the_data(pane)
    while (before != (later := shot(pane))).any():               # a film: its small pictures and its curve come one after the other
        before = later
    seen = {}
    for name in there:
        pane.hidden = {name}
        seen[name] = shot(pane)
        assert (seen[name] != before).any(), "%s: %s still there" % (kind, name)
        assert pane.overlays()[name] is False and the_data(pane) == content
        pane.hidden = ()
        assert (shot(pane) == before).all(), "%s: %s does not come back as it was" % (kind, name)
    pane.hidden = overlays.ALL
    assert not any(pane.overlays().values()) and set(pane.overlays()) == set(there) and the_data(pane) == content


def clip():
    image = QtGui.QGuiApplication.clipboard().image().convertToFormat(QtGui.QImage.Format.Format_RGB32)
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), -1, 4)[:, :, 2::-1].copy()


def test_the_original_picture_is_the_same_whatever_is_shown(open_pane, tmp_path):
    from fullseye_view_widget import eight_bit
    pane = open_pane("picture")
    name = str(tmp_path / "%s.png")
    originals, files = [], []
    for i, hidden in enumerate(((), overlays.ALL)):
        pane.hidden = hidden
        pane.copy("original")
        originals.append(clip())
        pane.save(name % i)
        files.append((tmp_path / ("%d.png" % i)).read_bytes())
        assert plain(pane.data()) == plain([HEIGHT])
    assert (originals[0] == originals[1]).all() and files[0] == files[1]
    assert originals[0].shape[:2] == HEIGHT.shape and np.ptp(eight_bit(HEIGHT, {})) > 0


def test_a_copy_as_seen_has_what_is_shown_and_says_what_is_missing(open_pane, tmp_path):
    pane = open_pane("picture")
    note, whole = pane.copy("visible"), clip()
    assert "without" not in note
    pane.hidden = {"mark"}
    pane.copy("visible")
    assert clip().shape == whole.shape and (clip() != whole).any()
    pane.hidden = {"colours"}
    assert "without: Colour bar" in pane.copy("visible")
    pane.save(str(tmp_path / "a.seen.png"))
    assert (tmp_path / "a.seen.png").stat().st_size > 500


@pytest.mark.parametrize("kind, copy, name", [("3d", None, "Scale bar"), ("lens", "picture", "Scale bar"), ("graph", "picture", "Legend"), ("timing", "picture", "Legend")])
def test_a_copy_without_a_scale_or_legend_goes_on_and_says_so(open_pane, kind, copy, name):
    pane = open_pane(kind)
    assert "without" not in pane.copy(copy)
    with_it = clip()
    pane.hidden = overlays.ALL
    assert "without:" in (note := pane.copy(copy)) and name in note and "\n" not in note
    assert clip().shape != with_it.shape or (clip() != with_it).any()


@pytest.mark.parametrize("kind", ["video", "diagram", "picture"])
def test_the_cross_of_the_mouse_is_never_in_a_copy(open_pane, kind):
    pane = open_pane(kind)
    target = pane.canvas.viewport() if hasattr(pane.canvas, "viewport") else pane.canvas
    pane.copy("visible")
    without = clip()
    QTest.mouseMove(target, target.rect().center() + QtCore.QPoint(30, 20))
    settle()
    pane.copy("visible")
    assert (clip() == without).all()


def test_the_numbers_switch_of_the_regions_is_the_same_state(open_pane):
    pane = open_pane("features")
    pane.command("numbers off")
    assert pane.overlays()["numbers"] is False and "numbers" in pane.hidden
    pane.hidden = pane.hidden - {"numbers"}
    assert pane.overlays()["numbers"] and pane.model.show_numbers != "off"
    pane.command("numbers on")
    pane.hidden = overlays.ALL
    assert pane.model.show_numbers == "off"
    pane.hidden = ()
    assert pane.model.show_numbers == "on"


# --------------------------------------------------------------------------- #
# in the window
# --------------------------------------------------------------------------- #
WAIT = "QtTest.QTest.qWait(60)"


def there(person):  # noqa: F811
    return person.does("[%s, windows[1].pane.overlays()][1]" % WAIT)


def do(person, *code):  # noqa: F811
    person.does("[%s, %s] and None" % (", ".join(code), WAIT))


def mark(person):  # noqa: F811
    do(person, "QtTest.QTest.mouseClick(windows[1].pane.canvas.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=windows[1].pane.canvas.viewport().rect().center())",
       "QtTest.QTest.qWait(400)")


def tick(person, name):  # noqa: F811
    do(person, "windows[1].overlay_actions()", "windows[1].layers[%r].trigger()" % name)


EYE = "[%s, windows[1].veil.isEnabled(), windows[1].veil.text()][1:]" % WAIT


def test_the_eye_hides_all_and_brings_back_the_same_combination(person):  # noqa: F811
    view.show(GREY, place=(0, 0, 700, 560))
    assert person.does(EYE) == [False, "Hide all that is laid over the content"]
    view.show(HEIGHT, lut="viridis")
    mark(person)
    assert there(person) == {"mark": True, "colours": True}
    tick(person, "colours")
    assert there(person) == {"mark": True, "colours": False}
    do(person, "click(1, 'veil')")
    assert not any(there(person).values()) and person.does(EYE) == [True, "Show it again"]
    do(person, "click(1, 'veil')")
    assert there(person) == {"mark": True, "colours": False}
    side = person.does("[windows[1].resize(640, 520), %s, windows[1].side][-1]" % WAIT)
    do(person, "windows[1].veil.trigger()")
    assert person.does("windows[1].side") == side                # the buttons do not move away from the mouse
    do(person, "windows[1].veil.trigger()")
    facts = view.windows("list", "W1")["windows"][0]
    assert facts["overlays"] == ["mark"] and facts["hidden"] == ["colours"] and "\nW1.hidden=colours" in str(view.windows())
    view.show(HEIGHT + 1, lut="viridis")                         # the next result keeps the choice
    assert there(person)["colours"] is False
    assert np.array_equal(view.windows("W1"), HEIGHT + 1)


def test_the_small_windows_one_by_one_are_below_their_line(person):  # noqa: F811
    view.show(HEIGHT, insets=[{"title": "a", "blocks": [{"text": "x"}]}, {"title": "b", "blocks": [{"text": "y"}]}], place=(0, 0, 700, 560))
    texts = person.does("[a.text() for a in windows[1].overlay_actions()]")
    at = texts.index("Small windows")
    assert texts[at + 1] == "Each small window"
    listed = "[(a.text(), a.isChecked()) for a in windows[1].pane.each_inset().actions() if a.isCheckable()]"
    assert [tuple(v) for v in person.does(listed)] == [("1  a", True), ("2  b", True)]
    do(person, "[a for a in windows[1].pane.each_inset().actions() if a.isCheckable()][0].trigger()")
    assert [tuple(v) for v in person.does(listed)] == [("1  a", False), ("2  b", True)]
    do(person, "windows[1].veil.trigger()")                      # the eye hides all and brings back what was seen before
    assert not person.does("windows[1].pane.each_inset().isEnabled()")
    do(person, "windows[1].veil.trigger()")
    assert view.windows("list", "W1")["windows"][0]["insets_hidden"] == [1]


def test_the_menus_list_only_what_there_is(person):  # noqa: F811
    view.show(HEIGHT, lut="viridis", place=(0, 0, 700, 560))
    names = "[a.objectName() for a in windows[1].overlay_actions() if a.objectName()]"
    assert person.does(names) == ["veil", "overlay_colours", "tidy"]
    mark(person)
    assert person.does(names) == ["veil", "overlay_mark", "overlay_colours", "tidy"]
    view_part = person.does("[a.objectName() for a in dict(windows[1].sections())['View'] if a is not None]")
    assert view_part.index("veil") < view_part.index("overlay_mark") < view_part.index("tidy")


STATE = "[%s, windows[1].tidy, windows[1].bar.isVisible(), windows[1].signs.isVisible(), any(windows[1].pane.overlays().values())][1:]" % WAIT


@pytest.mark.parametrize("way", ["QtTest.QTest.keyClick(windows[1].pane.canvas, QtCore.Qt.Key.Key_Escape)", "windows[1].veil.trigger()", "windows[1].tidy_action.trigger()"])
def test_tidy_leaves_only_the_content_and_every_way_brings_all_back(person, way):  # noqa: F811
    view.show(HEIGHT, lut="viridis", place=(0, 0, 700, 560))
    mark(person)
    before = person.does(STATE)
    assert before == [False, True, before[2], True]
    do(person, "windows[1].tidy_action.trigger()")
    assert person.does(STATE) == [True, False, False, False]
    do(person, way)
    assert person.does(STATE) == before and there(person) == {"mark": True, "colours": True}


def test_tidy_takes_the_buttons_inside_a_pane_away_and_keeps_new_results_tidy(person):  # noqa: F811
    seen = "[%s, windows[1].tidy, windows[1].pane.kind, windows[1].pane.bar.isVisible()][1:]" % WAIT
    view.show(TWO, kind="features", window="main", place=(0, 0, 700, 560))
    assert person.does(seen) == [False, "features", True]
    view.windows("overlays", "main", what="tidy")
    assert person.does(seen) == [True, "features", False]
    view.show(drawings.spi(), window="main")                     # another kind while the window is tidy
    assert person.does(seen) == [True, "diagram", False]
    view.windows("overlays", "main", what="back")
    assert person.does(seen) == [False, "diagram", True]


def test_the_calls_say_the_same(person):  # noqa: F811
    answer = view.show(HEIGHT, lut="viridis", overlays="none", place=(0, 0, 700, 560))
    assert answer["window"] == "W1" and there(person) == {"colours": False}
    answer = view.windows("copy", "W1", what="visible")
    assert "without the colour bar" in str(answer)
    answer = view.windows("overlays", "W1", what="colours")
    assert "shown: colours" in str(answer) and there(person) == {"colours": True}
    assert "tidy" in str(view.windows("overlays", "W1", what="tidy")) and view.windows("list", "W1")["windows"][0]["tidy"] is True
    view.windows("overlays", "W1", what="back")
    assert there(person) == {"colours": True} and "tidy" not in view.windows("list", "W1")["windows"][0]
    for call in (lambda: view.windows("overlays", "W1", what="legnd"), lambda: view.show(GREY, overlays="legnd")):
        with pytest.raises(ValueError, match="legend"):
            call()
    assert json.dumps(there(person)) == '{"colours": true}'


def test_the_eye_goes_first_in_a_narrow_window(person):  # noqa: F811
    view.show(HEIGHT, lut="viridis", place=(0, 0, 700, 560))
    seen = "[windows[1].resize(%d, 420), %s, windows[1].eye.isVisible(), windows[1].switches.isVisible(), %s][2:]"
    apart = ("(lambda w: not w.eye.isVisible() or all(b.mapTo(w, QtCore.QPoint(b.width(), 0)).x() <= w.eye.mapTo(w, QtCore.QPoint(0, 0)).x() "
             "for b in w.tools.findChildren(QtWidgets.QToolButton) if b.isVisible()))(windows[1])")
    person.does("windows[1].choices['buttons', 'top'].trigger()")
    states = [person.does(seen % (width, WAIT, apart)) for width in (900, 700, 520, 420, 360, 320, 280)]
    assert states[0] == [True, True, True] and all(s[2] for s in states) and [s[0] for s in states] == sorted((s[0] for s in states), reverse=True)
    assert all(switches for _eye, switches, _apart in states[:3])
