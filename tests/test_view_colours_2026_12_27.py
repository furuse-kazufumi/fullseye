"""False colours: the numbers stay, the bar says which colour is which value, and what is outside is seen."""
import numpy as np
import pytest
from _view_desk import ai, desk, empty_clipboard, until  # noqa: F401

import fullseye_view as view
import fullseye_view_colours as C


@pytest.fixture
def height():
    y, x = np.mgrid[:120, :200]
    return np.hypot(x - 100, y - 60).astype(np.float32) / 40


def seen(rgb, protan=False):
    """CIELAB of the colours, also as somebody without green cones sees them (Machado et al. 2009, deuteranopia)."""
    if protan:
        linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
        linear = np.clip(linear @ np.array([[0.367322, 0.280085, -0.01182], [0.860646, 0.672501, 0.04294], [-0.227968, 0.047413, 0.968881]]), 0, 1)
        rgb = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)
    return C._lab(rgb)


def test_what_is_said_about_the_tables_is_true():
    for name, group in C.GROUPS.items():
        lab = seen(C.table(name))
        steps = np.linalg.norm(np.diff(lab, axis=0), axis=1)
        steps = np.convolve(steps, np.ones(16) / 16, "valid")
        rising = (np.diff(lab[:, 0]) > -1e-3).all() and (np.diff(seen(C.table(name), True)[:, 0]) > -0.05).all()
        even = steps.min() / steps.mean() > 0.9 and steps.max() / steps.mean() < 1.1
        assert (even and rising) == (group == "even"), (name, steps.min() / steps.mean(), steps.max() / steps.mean(), rising)
    zero = C._lab(C.table("coolwarm"))
    assert 124 <= zero[:, 0].argmax() <= 131                      # the lightest colour is zero
    assert np.linalg.norm(np.subtract(*C.table("twilight")[[0, -1]])) < 0.03       # the ends of the circle meet


def test_outside_and_nan_have_colours_of_their_own():
    for name in C.GROUPS:
        special = C._lab(np.array(list(C.outside(name).values())))
        others = C._lab(C.table(name))
        assert np.linalg.norm(others[None] - special[:, None], axis=2).min() > 20, name
        assert min(np.linalg.norm(special[i] - special[j]) for i, j in ((0, 1), (0, 2), (1, 2))) > 40, name
    how = C.settings(np.zeros((2, 2)) + [[0, 1], [2, 3]], "viridis", range=(1, 2))
    out = C.coloured(np.array([[0.0, 1.0, 1.5, 2.0, 3.0, np.nan, np.inf, -np.inf]]), how)[0] / 255
    special = C.outside("viridis")
    assert np.abs(out[[0, 7]] - special["under"]).max() < 0.01 and np.abs(out[[4, 6]] - special["over"]).max() < 0.01
    assert np.abs(out[5] - special["nan"]).max() < 0.01
    assert np.abs(out[1] - C.table("viridis")[0]).max() < 0.01 and np.abs(out[3] - C.table("viridis")[-1]).max() < 0.01


def test_settings(height):
    assert C.settings(height) is None
    how = C.settings(height, "turbo")
    assert (how["low"], how["high"]) == (float(height.min()), float(height.max()))
    assert C.settings(height, range="1,2")["lut"] == "viridis" and C.settings(height, range="1,2")["low"] == 1
    low, high = np.percentile(height, [2, 98])
    assert C.settings(height, "turbo", range="2%,98%")["high"] == pytest.approx(high) and low > 0
    signed = C.settings(height - 1, "auto")
    assert signed["lut"] == "coolwarm" and signed["low"] == -signed["high"]
    assert C.settings(height, "viridis_r")["reverse"] and C.settings(height, "none", old=how) is None
    assert C.settings(height, steps=5, old=how)["lut"] == "turbo"
    assert len(np.unique(C.ramp(C.settings(height, "turbo", steps=5)), axis=0)) == 5
    for wrong, words in (({"lut": "rainbow"}, "viridis"), ({"range": "2,1"}, "smaller"), ({"range": "1"}, "two numbers"), ({"range": "1,98%"}, "mixes"),
                         ({"range": "nan,1"}, "number"), ({"steps": 1}, "2 to 64")):
        with pytest.raises(ValueError, match=words):
            C.settings(height, **wrong)
    with pytest.raises(ValueError, match="one number for each pixel"):
        C.settings(np.zeros((4, 4, 3)), "turbo")


@pytest.mark.parametrize("array", [np.zeros((5, 5)), np.full((5, 5), np.nan), np.array([[-1e308, 1e308]]), np.array([[0, 65535]], np.uint16),
                                   np.array([[True, False]]), np.array([[1e-300, 2e-300]])])
def test_unusual_numbers(array):
    how = C.settings(array, "viridis")
    assert C.coloured(array, how).shape == (*array.shape, 3)
    assert C.with_bar(array, how).shape[0] >= 240


def test_ticks_are_round():
    assert C.ticks(0, 2.5, 5) == [0, 0.5, 1, 1.5, 2, 2.5]
    assert C.ticks(-3, 3, 6) == [-3, -2, -1, 0, 1, 2, 3]


def test_the_bar_is_true_to_its_ticks(height):
    how, tall = C.settings(height, "viridis", range=(0.5, 2)), 500
    covered = C.span(height, how)
    picture = C.bar_image(C.bar(how, covered, C.histogram(height, covered), tall), tall)
    assert picture.shape == (tall, C.WIDTH, 3)
    for value in (0.6, 1.0, 1.9):
        colour = picture[round(C.place(value, covered, tall)), C._LEFT + 10].astype(int)
        assert np.abs(colour - C.coloured(np.array([[value]]), how)[0, 0]).max() <= 6
    assert C.worth(C.place(1.3, covered, tall), covered, tall) == pytest.approx(1.3)


@pytest.fixture
def pane(height):
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtCore, QtGui, QtWidgets

    import fullseye_view_widget
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["tests"])
    one = fullseye_view_widget.pane_class(QtWidgets, QtGui, QtCore)()
    one.resize(500, 400)
    one.show()
    one.set_content(view.pack(height, lut="turbo", unit="mm"), 1)
    app.processEvents()
    yield one
    one.close()


def test_the_picture_follows_while_the_strip_is_still_moving(pane):
    """Movements that come faster than the timer must not put the drawing off until the hand stops."""
    from PySide6.QtTest import QTest
    seen = set()
    for step in range(100):
        pane._recolour(range=(0, 1.5 + step / 100))
        QTest.qWait(4)
        seen.add(id(pane.canvas.picture))
    assert len(seen) > 5


def test_the_strip_beside_the_picture(pane, height):
    from PySide6 import QtCore
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    assert pane.strip.isVisible() and not pane.strip.geometry().intersects(pane.canvas.geometry()) and pane.strip.geometry().right() == 499
    strip, tall = pane.strip, pane.strip.height()
    start = QtCore.QPoint(40, round(C.place(strip.how["high"], strip.covered, tall)))
    goal = QtCore.QPoint(40, round(C.place(1.5, strip.covered, tall)))
    QTest.mousePress(strip, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    QTest.mouseMove(strip, goal)
    QTest.mouseRelease(strip, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, goal)
    how = pane.canvas.picture.meta["colours"]
    assert how["high"] == pytest.approx(1.5, abs=0.02) and how["low"] == 0

    def over():                                                  # the picture follows the bar by a timer
        return np.allclose(pane.canvas.picture.levels[0].pixelColor(0, 0).getRgbF()[:3], C.outside("turbo")["over"], atol=0.01)
    assert until(over)
    assert pane.data()[0] is pane.canvas.picture.array and np.array_equal(pane.data()[0], height)
    QTest.mouseDClick(strip, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, goal)
    assert pane.canvas.picture.meta["colours"]["high"] == float(height.max())
    pane.grab()


def test_menu_commands_copy_and_save(pane, height, tmp_path):
    from PIL import Image
    from PySide6 import QtGui
    pane.colour_menu.aboutToShow.emit()
    names = {a.text(): a for a in pane.colour_menu.actions()}
    assert set(C.GROUPS) <= set(names) and names["turbo"].isChecked() and pane.actions_by_name["colours"] in pane.menu_actions()
    names["cividis"].trigger()
    assert "cividis" in pane.title_note() and "cividis" in pane.command("state")
    assert "4 steps" in pane.command("steps 4; range 0,2")
    with pytest.raises(ValueError, match="no command"):
        pane.command("save x.png")
    pane.copy("picture")
    assert QtGui.QGuiApplication.clipboard().image().width() > 200 + 60      # with the bar
    pane.save(tmp_path / "a.npy"), pane.save(tmp_path / "a.png"), pane.save(tmp_path / "a.shown.png")
    assert np.array_equal(np.load(tmp_path / "a.npy"), height)
    assert Image.open(tmp_path / "a.png").mode == "L" and Image.open(tmp_path / "a.shown.png").mode == "RGB"
    pane.set_content(view.pack(height + 1), 2)
    assert pane.canvas.picture.meta["colours"]["lut"] == "cividis"           # chosen in this window: it stays for the next picture
    pane.command("lut none")
    assert not pane.strip.isVisible() and pane.title_note() == ""


def test_through_the_service(desk, height, tmp_path):
    np.save(tmp_path / "height.npy", height)
    assert view.cli_show([str(tmp_path / "height.npy"), "--lut", "turbo", "--range", "0,2", "--window", "height"]) == 0
    look = desk.look("height")[0]
    assert len(np.unique(look.reshape(-1, 3), axis=0)) > 100
    assert "from 0 to 1" in str(view.windows("do", "height", what="range 0,1"))
    assert np.array_equal(np.asarray(view.source_data("height")) if hasattr(view, "source_data") else view.window_data("height")[0], height)
    steps = view.Steps("steps", window="steps", colours={"lut": "viridis"})
    steps.add(np.zeros((20, 20, 3)), "input"), steps.add(height, "gaussian")
    assert "no picture" not in str(steps.done())


def test_the_ai_gives_colours(ai, height):
    np.save(ai.root / "h.npy", height)
    handle = ai.call("fullseye_load_image", path="h.npy")[0]["structuredContent"]["handle"]
    result, text = ai.call("fullseye_apply", handle=handle, op="gaussian", lut="turbo", range="2%,98%")
    assert not result["isError"], text
    assert "turbo" in ai.call("fullseye_windows", action="do", window="main", what="state")[1]
    result, text = ai.call("fullseye_show", handle=handle, window="own", options={"lut": "coolwarm", "unit": "mm"})
    assert not result.get("isError"), text


def test_a_height_map_in_3d_takes_the_same_words(height):
    item = view.pack(height, kind="height", lut="turbo", range="0,2")
    assert item["kind"] == "3d" and item["meta"]["cmap"] == "turbo" and list(item["meta"]["limits"]) == [0, 2]
