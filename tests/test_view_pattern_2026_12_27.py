"""Choose regions by what they lie over: some of the regions, a rectangle, a circle, a drawn outline. The truth is counted pixel by pixel here."""
import numpy as np
import pytest
from PySide6 import QtCore, QtGui, QtWidgets

import fullseye_view_pattern as pattern
import fullseye_view_spoken as spoken
from _view_features import app, pane, pane_type, scene  # noqa: F401
from fullseye_view_features_model import FeatureModel

Qt = QtCore.Qt


def overlapping(count=40, size=(120, 160), seed=0):
    """Masks that lie over each other in many ways."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[:size[0], :size[1]]
    return np.stack([(xx - rng.integers(0, size[1])) ** 2 + (yy - rng.integers(0, size[0])) ** 2 <= rng.integers(2, 25) ** 2 for _ in range(count)])


def make(masks, **options):
    return FeatureModel.from_labels(masks, **options)


def kept(model):
    return set(model.numbers[model.passing].tolist())


def truth(masks, area):
    """The three answers, straight from the definition; the regions are numbered from 1."""
    common, whole = (masks & area).sum((1, 2)), masks.sum((1, 2))
    return {"overlap": set((np.flatnonzero(common > 0) + 1).tolist()), "inside": set((np.flatnonzero(common == whole) + 1).tolist()),
            "apart": set((np.flatnonzero(common == 0) + 1).tolist())}


# -- the shapes ------------------------------------------------------------------------------------------------ #
def test_the_pixels_of_the_shapes():
    yy, xx = np.mgrid[:60, :80]
    rows = {"rect 10,20,30,5": (xx >= 10) & (xx < 40) & (yy >= 20) & (yy < 25), "circle 30.5,20,12.3": (xx - 30.5) ** 2 + (yy - 20) ** 2 <= 12.3 ** 2,
            "rect -5,-5,10,10": (xx < 5) & (yy < 5), "circle 0,0,3; rect 70,50,100,100": (xx ** 2 + yy ** 2 <= 9) | (xx >= 70) & (yy >= 50),
            "polygon 10.5,10.5 50.5,10.5 10.5,50.5": (xx > 10.5) & (yy > 10.5) & (xx + yy < 61)}
    for text, meant in rows.items():
        assert np.array_equal(pattern.mask_of(pattern.read(text), (60, 80)), meant), text
        assert pattern.read(pattern.text_of(pattern.read(text))) == pattern.read(text)


def test_a_concave_outline_and_one_that_crosses_itself():
    path = pytest.importorskip("matplotlib.path")
    rng = np.random.default_rng(1)
    yy, xx = np.mgrid[:60, :80]
    for _ in range(20):
        turn = np.sort(rng.uniform(0, 2 * np.pi, 12))
        far = rng.uniform(5, 28, 12)
        points = np.c_[40 + far * np.cos(turn), 30 + far * np.sin(turn)]
        meant = path.Path(np.r_[points, points[:1]], closed=True).contains_points(np.c_[xx.ravel(), yy.ravel()]).reshape(60, 80)
        found = pattern.mask_of([("polygon", tuple(points.ravel()))], (60, 80))
        assert np.array_equal(found, meant)


@pytest.mark.parametrize("text, words", [
    ("", "empty"), ("rect 1,2,3", "not complete"), ("rect 1,2,0,5", "above 0"), ("circle 1,2", "not complete"), ("circle 1,2,-3", "above 0"), ("blob 3", "unknown area"),
    ("polygon 1,1 2,2 3", "not complete"), ("polygon 1,1 2,2 3,3 4", "pairs"), ("regions x", "not complete"), ("regions 1.5", "numbers of regions"), ("rect nan,1,2,3", "not complete"),
])
def test_refused_with_a_reason(text, words):
    with pytest.raises(ValueError, match=words):
        pattern.read(text)


# -- the answers -------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("seed", range(4))
def test_regions_that_lie_over_each_other(seed):
    masks = overlapping(seed=seed)
    model = make(masks)
    assert model.layers is not None                              # they do lie over each other
    yy, xx = np.mgrid[:120, :160]
    areas = {"rect 30,20,60,50": (xx >= 30) & (xx < 90) & (yy >= 20) & (yy < 70), "circle 80,60,30": (xx - 80) ** 2 + (yy - 60) ** 2 <= 900,
             "regions 5": masks[4], "regions 2,9,17": masks[1] | masks[8] | masks[16]}
    for text, area in areas.items():
        meant = truth(masks, area)
        for way in ("overlap", "inside", "apart"):
            model.run("pattern %s %s" % (text, way))
            assert kept(model) == meant[way], (text, way)
        assert np.array_equal(model.value("pattern_overlap"), (masks & area).sum((1, 2)))
        assert np.array_equal(model.value("pattern_overlap_share"), (masks & area).sum((1, 2)) / masks.sum((1, 2)))


def test_the_same_as_object_select(scene):
    import objtable
    labels = scene[0]
    model = FeatureModel.from_labels(labels, scale=0.1, unit="mm")
    text = "circle 40,30,25"
    for way in ("overlap", "inside", "apart"):
        model.run("pattern %s %s" % (text, way))
        found = objtable.object_select(labels, str(model.condition), pattern=pattern.mask_of(pattern.read(text), labels.shape))
        assert set(np.unique(found["regions"])) - {0} == kept(model) if "regions" in found else set(found["labels"].tolist()) == kept(model)


def test_the_rest_of_the_condition_stays(scene):
    model = FeatureModel.from_labels(scene[0])
    model.where("area > 100")
    everything = "rect 0,0,%d,%d" % (scene[0].shape[1], scene[0].shape[0])
    model.run("pattern %s inside" % everything)
    assert str(model.condition) == "area > 100 and pattern_overlap_share == 1" and model.columns[-2:] == list(pattern.KEYS)
    model.run("pattern overlap")                                 # the area stays, the question changes
    assert str(model.condition) == "area > 100 and pattern_overlap > 0"
    model.run("pattern off")
    assert str(model.condition) == "area > 100" and model.pattern is None and not set(pattern.KEYS) & set(model.columns)
    with pytest.raises(ValueError, match="reference area"):
        model.where("pattern_overlap > 0")
    with pytest.raises(ValueError, match="reference area"):
        model.run("pattern inside")


def test_what_cannot_be_done_changes_nothing(scene):
    model = FeatureModel.from_labels(scene[0])
    model.run("pattern rect 0,0,50,50 overlap")
    model.where("pattern_overlap > 0 or area > 1000")
    state = str(model.condition), model.pattern["text"], list(model.columns), kept(model)
    for text in ("pattern circle 9,9,5 inside", "pattern off", "pattern rect 900,900,5,5", "pattern regions 99", "pattern circle 1"):
        with pytest.raises(ValueError):
            model.run(text)
        assert (str(model.condition), model.pattern["text"], list(model.columns), kept(model)) == state, text


def test_the_next_picture_and_the_command_to_repeat(scene):
    labels = scene[0]
    model = FeatureModel.from_labels(labels, pattern="rect 0,0,60,60", where="pattern_overlap > 0")
    first = kept(model)
    assert 'pattern=rect 0,0,60,60' in model.repeat() and "'pattern': 'rect 0,0,60,60'" in model.repeat("python")
    again = FeatureModel(FeatureModel.from_labels(labels)._item, model) if hasattr(model, "_item") else None
    assert again is None or kept(again) == first
    assert "reference area: rect 0,0,60,60 (3600 pixels)" in model.sentence()


def test_plain_words(scene):
    model = FeatureModel.from_labels(scene[0])
    assert spoken.read(model, "枠に重なる物", "ja").problems[0][0] == "ask area"
    model.set_pattern("rect 0,0,50,50")
    for text, meant in (("枠に重なる物", "pattern_overlap > 0"), ("枠の中だけ", "pattern_overlap_share == 1"), ("枠に重ならない物", "pattern_overlap == 0"), ("枠の外", "pattern_overlap == 0"),
                        ("枠に重なる物を外す", "not pattern_overlap > 0"), ("面積が200以上で枠の中", "area >= 200 and pattern_overlap_share == 1"), ("枠の中の物を外す", ""),
                        ("範囲に重なっている物", "pattern_overlap > 0"), ("穴が無くて枠に重なる物", "holes == 0 and pattern_overlap > 0")):
        assert spoken.read(model, text, "ja").where == meant, text
    assert spoken.read(model, "inside the area and area at least 200", "en").where == "pattern_overlap_share == 1 and area >= 200"
    assert len(spoken.read(model, "枠の中の物を外す", "ja").choices) == 2


# -- with the mouse --------------------------------------------------------------------------------------------------- #
def send(widget, kind, x, y, held=True):
    E = QtCore.QEvent.Type
    point = QtCore.QPointF(x, y)
    button = Qt.MouseButton.LeftButton
    QtWidgets.QApplication.sendEvent(widget, QtGui.QMouseEvent(kind, point, QtCore.QPointF(widget.mapToGlobal(point)), Qt.MouseButton.NoButton if kind == E.MouseMove else button,
                                                              button if held else Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))


def drag(canvas, *points):
    E = QtCore.QEvent.Type
    places = [canvas.to_widget(*p) for p in points]
    send(canvas, E.MouseButtonPress, *places[0])
    for place in places[1:]:
        send(canvas, E.MouseMove, *place)
    send(canvas, E.MouseButtonRelease, *places[-1], held=False)


def test_drawn_with_the_mouse(pane):
    before = pane.model.selected.copy()
    for kind, points, words in (("rect", [(5, 5), (40, 40)], "rect"), ("circle", [(40, 40), (60, 40)], "circle"), ("free", [(5, 5), (60, 5), (60, 50), (5, 50)], "polygon")):
        pane.draw_pattern(kind)
        drag(pane.canvas, *points)
        assert pane.model.pattern["text"].startswith(words) and pane.canvas.sketch is None
        assert [a.isEnabled() for a in pane.asked.actions()] == [True] * 3
        pane.asked.actions()[0].trigger()
        assert "pattern_overlap > 0" in pane.field.text() and kept(pane.model) == set(pane.model.numbers[pane.model.value("pattern_overlap") > 0].tolist())
        pane.asked.close()
    assert np.array_equal(pane.model.selected, before)           # drawing does not select


def test_esc_and_a_click_draw_nothing(pane):
    pane.draw_pattern("rect")
    drag(pane.canvas, (5, 5), (5, 5))
    assert pane.model.pattern is None and pane.canvas.sketch == "rect"
    E = QtCore.QEvent.Type
    send(pane.canvas, E.MouseButtonPress, 20, 20)
    send(pane.canvas, E.MouseMove, 60, 60)
    QtWidgets.QApplication.sendEvent(pane.canvas, QtGui.QKeyEvent(E.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
    send(pane.canvas, E.MouseButtonRelease, 60, 60, held=False)
    assert pane.model.pattern is None and pane.canvas.sketch is None


def test_the_menu_with_selected_regions(pane):
    def items():
        return next(a for a in pane.menu_actions() if a is not None and a.menu() and "verlap" in a.text() or a is not None and a.menu() and "重なり" in a.text()).menu()
    pane.model.select([])
    without = len(items().actions())
    pane.model.select([3, 7])
    menu = items()
    assert len(menu.actions()) == without + 1
    menu.actions()[0].menu().actions()[0].trigger()
    assert pane.model.pattern["text"] == "regions 3,7" and kept(pane.model) == {3, 7}
    pane.command("pattern off")
    assert pane.field.text() == ""
