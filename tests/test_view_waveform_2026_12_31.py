# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The window for recorded waveforms, and the frequency and the sentence that waveform_edges got for it."""
import json
import os
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import analog_waveforms as A
import fullseye_view_kinds as kinds
import fullseye_view_waveform_model as M
from fullseye_view_chart_draw import Scene, to_pillow, to_svg
from fullseye_view_waveform_words import WORDS

ROOT = Path(__file__).resolve().parents[1]
RATE = 1e6


def pulse(n=4000, noise=0.02, seed=1):
    p = (np.arange(n) / RATE - 0.2e-3) % 1e-3
    y = 5 * np.interp(p, [0, 20e-6, 0.4e-3, 0.43e-3], [0, 1, 1, 0])
    y[:200] = 0
    return y + np.random.default_rng(seed).normal(0, noise, n)


def stairs(levels, n=4000):
    at = np.arange(n) * len(levels) // 1000 % len(levels)
    return np.asarray(levels, float)[at] + np.random.default_rng(3).normal(0, 0.02, n)


def table(y):
    return np.column_stack((np.arange(y.size) / RATE, y))


def scope(value, **options):
    return M.Scope(kinds.pack(value, kind="waveform", rate=RATE, **options))


# -- the operator ------------------------------------------------------------------- #
def test_frequency_is_the_reciprocal_with_the_bounds_exchanged():
    found = A.waveform_edges(table(pulse()))
    period, hz = found["period"], found["frequency"]
    assert (hz["value"], hz["lower"], hz["upper"]) == (1 / period["value"], 1 / period["upper"], 1 / period["lower"])
    assert hz["lower"] < 1000 < hz["upper"] and "frequency" not in found["unavailable"]


def test_no_period_no_frequency_and_the_same_reason():
    found = A.waveform_edges(table(np.r_[np.zeros(50), np.ones(50) * 5, np.zeros(50)]))
    assert found["period"] is None and found["frequency"] is None
    assert found["unavailable"]["frequency"] == found["unavailable"]["period"]
    zero = A._with_frequency({"period": dict(value=1e-6, lower=0.0, upper=2e-6), "unavailable": {}, "reason": ""})
    assert zero["frequency"] is None and "zero" in zero["unavailable"]["frequency"]


@pytest.mark.parametrize("levels", [(0, 1.2, 3.1, 5), (0, 1, 2.2, 3.6, 5)])
def test_four_and_five_levels_are_called_levels(levels):
    found = A.waveform_edges(table(stairs(levels)))
    assert "has %d levels" % len(levels) in found["notice"] and "shelf" not in found["notice"]


def test_new_sentences_in_every_language():
    for path in (ROOT / "fullseye" / "i18n").glob("*.json"):
        words = json.loads(path.read_text(encoding="utf-8"))
        assert "{levels}" in words["The record has {levels} levels. Read the value of each level."], path.name
        assert "The period interval includes zero, so the frequency has no upper bound. Sample faster." in words, path.name


# -- the message --------------------------------------------------------------------- #
def test_only_when_it_is_named_and_other_kinds_keep_their_options():
    assert kinds.pack(np.zeros((8, 8), np.uint8), names=["a"], kind="histogram")["kind"] == "chart"
    assert not kinds._own("waveform", {"trigger": "rising"})
    with pytest.raises(ValueError, match="samples per second"):
        kinds.pack(pulse(), kind="waveform")


def test_forms_of_the_input(tmp_path):
    y = pulse(500)
    for value, count in ((y, 1), ([y, y[:300]], 2), (np.array([y, y, y]), 3), (np.array([y, y]).T, 2), ({"a": y, "b": y}, 2), (y > 2, 1), (y.astype(np.int16), 1),
                         (y.astype(np.float16), 1), (y.tolist(), 1)):
        assert len(kinds.pack(value, kind="waveform", rate=RATE)["arrays"]) == count
    np.save(tmp_path / "y.npy", y)
    assert np.array_equal(kinds.pack(str(tmp_path / "y.npy"), kind="waveform", rate=RATE)["arrays"][0], y)
    from dsp import read_wav_channels, write_wav
    write_wav(str(tmp_path / "y.wav"), y / 10, 8000)
    for value in (str(tmp_path / "y.wav"), read_wav_channels(str(tmp_path / "y.wav"))):
        item = kinds.pack(value, kind="waveform")
        assert item["meta"]["rate"] == 8000 and item["meta"]["units"] == ["FS"]


@pytest.mark.parametrize("value, options", [
    (np.zeros((5, 9)), {}), (np.zeros((2, 3, 4)), {}), (np.ones(9) * 1j, {}), (np.array(["a", "b"]), {}), (np.zeros(1), {}), (np.zeros(9), {"rate": 0}),
    (np.zeros(9), {"rate": float("nan")}), (np.zeros(9), {"rate": True}), (np.zeros(9), {"trigger": "up"}), (np.zeros(9), {"level": 2}),
    (np.zeros((2, 9)), {"unit": ["V"]}), (np.zeros((2, 9)), {"names": ["a", "a"]}), (np.zeros(9), {"start": float("inf")}), ("notes.txt", {})])
def test_what_is_refused(value, options):
    with pytest.raises(ValueError):
        kinds.pack(value, kind="waveform", **{"rate": RATE, **options})


# -- the lines ------------------------------------------------------------------------ #
@pytest.mark.parametrize("size, wide", [(1000, 700), (5000, 700), (300_000, 700), (1_000_001, 333)])
@pytest.mark.parametrize("place", [0.0, 0.4567, 1.0])
def test_a_peak_of_one_sample_stays_in_its_column(size, wide, place):
    y = np.random.default_rng(0).normal(size=size)
    at = int(place * (size - 1))
    y[at] = 99
    step = (size - 1) / wide
    lows, highs = M.Trace(y).columns(0, step, wide)
    assert np.nanmax(highs) == pytest.approx(99) and abs(int(np.nanargmax(highs)) - at / step) <= 1.3
    assert not np.isnan(lows).any() and np.nanmin(lows) == pytest.approx(y.min())


def test_columns_are_the_extremes_of_the_joined_samples():
    y = np.random.default_rng(1).normal(size=900)
    lows, highs = M.Trace(y).columns(10.25, 3.7, 200)
    for c in (0, 57, 199):
        x = np.unique(np.r_[10.25 + 3.7 * c, 10.25 + 3.7 * (c + 1), np.arange(np.ceil(10.25 + 3.7 * c), 10.25 + 3.7 * (c + 1))])
        line = np.interp(x, np.arange(900), y)
        assert (lows[c], highs[c]) == pytest.approx((line.min(), line.max()))
    outside = M.Trace(y).columns(-500, 1, 400)
    assert np.isnan(outside[0]).all() and np.isnan(outside[1]).all()


def test_missing_values_leave_a_gap():
    y = np.sin(np.arange(20_000) / 900)
    y[5000:9000] = np.nan
    y[12_000:14_000] = np.inf
    lows, _highs = M.Trace(y).columns(0, 100, 199)
    assert np.isnan(lows[52:88]).all() and np.isnan(lows[122:138]).all() and not np.isnan(lows[:48]).any()
    pieces = M.cut(np.arange(9.0), np.array([0, 1, 2, np.nan, 2, 1, 5, 1, 0]), (0, 0, 8, 100), 0, 3)
    assert len(pieces) == 3 and all(np.isfinite(p).all() and (p[:, 1] >= -1e-9).all() for p in pieces)


def test_several_passes_become_pieces_that_do_not_hide_a_peak():
    lows, highs = np.array([[0.0, 0.0], [0.5, np.nan], [8.0, 0.0]]), np.array([[1.0, 1.0], [2.0, np.nan], [9.0, 7.0]])
    column, upper, lower = M.bands(lows, highs, (0, 0, 2, 100), 0, 10, 1.0)
    assert sorted(zip(column.tolist(), upper.tolist(), lower.tolist())) == [(0, 10, 20), (0, 80, 100), (1, 30, 100)]


def test_the_faintest_line_is_easy_to_see():
    look = M.dark_look()
    for colour in look.curves[:M.MOST]:
        assert M.contrast(M.pale(colour, look.ground), look.ground) >= 4.5
        assert M.pale(colour, look.ground) != colour


@pytest.mark.parametrize("fine", [1.0, 1.5, 2.0])
def test_a_peak_in_one_earlier_pass_is_easy_to_see_in_the_picture(fine):
    y = np.zeros(40_000) + np.random.default_rng(0).normal(0, 0.01, 40_000)
    y[1000::4000] += 1
    y[9500] = 5
    s = scope(y, trigger="rising", level=0.5)
    s.show_span(-1e-3, 3e-3)
    look = M.dark_look()
    scene = s.draw(900, 500, look, panel=False, fine=fine)
    left, top, wide, _h = s.boxes[0]
    row = np.asarray(to_pillow(scene, fine))[round((s._y(3, 0)) * fine), round(left * fine) + 3:round((left + wide) * fine) - 3]
    best = max(M.contrast("#%02x%02x%02x" % tuple(int(v) for v in p[:3]), look.ground) for p in np.unique(row, axis=0))
    assert best >= 4


# -- trigger, view, cursors ------------------------------------------------------------ #
def test_trigger_finds_every_pulse_once():
    s = scope(pulse(noise=0.1), unit="V")
    s.set_trigger("rising", 2.5)
    assert s.events() == pytest.approx([0.21e-3, 1.21e-3, 2.21e-3, 3.21e-3], abs=2e-6)
    s.set_trigger("falling", 2.5)
    assert s.events() == pytest.approx([0.615e-3, 1.615e-3, 2.615e-3, 3.615e-3], abs=2e-6)
    s.set_trigger("rising", 50)
    assert s.sweeps() == [0.0] and "not aligned" in s.foot("en") and s.span[0] >= 0
    s.draw(900, 500, M.dark_look())
    s.set_trigger(None)
    assert s.span[0] >= 0


def test_the_view_stays_inside_and_a_click_chooses():
    s = scope([pulse(), pulse()])
    s.zoom(1e9)
    assert s.span[1] - s.span[0] == pytest.approx(4 / RATE)
    s.show_span(-5, -4.999)
    assert s.span[0] == 0
    s.fit()
    s.draw(900, 500, M.dark_look())
    x, y, w, h = s.boxes[1]
    s.press(x + w / 2, y + h / 2)
    assert s.release() and s.chosen == 1
    s.zoom(4)
    before = s.span
    s.press(x + w / 2, y + h / 2)
    assert s.drag(x + w / 2 + 50, y + h / 2) and s.span[0] < before[0]
    assert not s.release()


def test_cursors_are_taken_by_the_hand():
    s = scope(pulse(), unit="V")
    s.set_times(1e-3, 2e-3)
    s.set_levels(0, 5)
    s.draw(900, 500, M.dark_look())
    x, y, w, h = s.boxes[0]
    at = x + w * 1e-3 / s.span[1]
    s.press(at, y + h / 3)
    assert s.drag(at + 60, y + h / 3) is False                   # the lines need not be drawn again
    assert s.times[0] > 1e-3 and s.times[1] == 2e-3
    s.release()
    assert dict(s.cursor_rows())["2 − 1"].startswith("5.0")


# -- values --------------------------------------------------------------------------- #
def test_the_panel_shows_what_the_operator_says():
    y = pulse()
    s = scope(y, unit="V")
    assert s.rows() == ([], "")
    s.found[0] = M.measure(y, RATE)
    direct = A.waveform_edges(table(y))
    for name, value, lower, upper, _unit in s.table():
        assert (value, lower, upper) == tuple(direct[name][k] for k in ("value", "lower", "upper"))
    rows, note = s.rows()
    assert note == "" and [r[0] for r in rows][:2] == ["Period", "Frequency"] and rows[0][1] == "0.99999 ms"


def test_only_the_visible_levels_and_the_count_of_the_rest():
    y = stairs((0, 1.2, 3.1, 5))
    s = scope(y, unit="V")
    s.found[0] = M.measure(y, RATE)
    rows, note = s.rows()
    assert len(rows) == 16 and "has 4 levels" in note
    s.show_span(0.3e-3, 0.7e-3)
    assert [r[0] for r in s.rows()[0]] == ["Level 2 from 249 µs", "Level 3 from 499 µs"]
    s.fit()
    short = s.rows("en", room=5)[0]
    assert len(short) == 5 and short[-1][0] == "12 more levels"


def test_refusals_of_the_operator_are_said_in_the_words_of_the_window():
    s = scope(np.ones(500))
    s.found[0] = M.measure(np.ones(500), RATE)
    with pytest.raises(ValueError) as exc:
        A.waveform_edges(table(np.ones(500)))
    assert s.rows() == ([], "Not measured: the value does not change.") and s.found[0]["refused"] == str(exc.value)


def test_plus_minus_only_when_both_sides_are_the_same():
    assert M.quantity_text(dict(value=5, lower=4.9, upper=5.1), "V") == ("5.00 V", "± 0.10")
    assert M.quantity_text(dict(value=5, lower=4.9, upper=5.4), "V") == ("5.00 V", "4.90 – 5.40")
    assert M.quantity_text(dict(value=2e-3, lower=0, upper=3e-3), "s", "de") == ("2,0 ms", "0,0 – 3,0")
    assert M.quantity_text(dict(value=0.0, lower=0.0, upper=0.0), "") == ("0", "")
    assert M.quantity_text(dict(value=-1e-9, lower=-0.1, upper=0.1), "V") == ("0 mV", "± 100")


# -- drawing --------------------------------------------------------------------------- #
@pytest.mark.parametrize("lang", ["en", "ja", "zh", "tw", "ko", "de"])
def test_png_and_svg_in_every_language(lang):
    s = scope([pulse(), pulse(seed=2)], unit=["V", None], trigger="rising")
    s.found[0] = M.measure(pulse(), RATE, lang=lang)
    s.set_times()
    scene = s.scene(1000, 560, M.dark_look(lang))
    texts = [shape[3] for shape in scene if shape[0] == "text"]
    assert WORDS["period"][lang] in texts and texts.count("V") == 1        # no unit was given for the second line
    assert to_pillow(scene, 1.0, lang).size == (1000, 560)
    assert WORDS["frequency"][lang] in to_svg(scene, lang)


def test_columns_in_every_way_out():
    s = Scene(20, 20, "#000000")
    s.columns([4, 5], 1, [2, 10], [18, 18], "#ffffff")
    assert np.asarray(to_pillow(s).convert("L"))[4, 3:7].tolist() == [0, 255, 0, 0]
    assert 'd="M4 2h1V18h-1zM5 10h1V18h-1z"' in to_svg(s)
    assert len(s.to_drawing().elements) == 3


def test_words_of_the_command():
    s = scope([pulse(), pulse()])
    s.do("trigger falling 1.5")
    assert (s.trigger, s.level) == ("falling", 1.5)
    s.do("trigger off")
    s.do("view 0.001 0.002")
    assert s.span == pytest.approx((0.001, 0.002))
    s.do("cursors 0.001 0.002")
    s.do("levels off")
    s.do("channel 2")
    assert s.chosen == 1 and s.times == [0.001, 0.002] and s.levels is None
    for wrong in ("channel 3", "view 2 1", "trigger sideways", "cursors 1", "dance", "levels nan 1"):
        with pytest.raises(ValueError):
            s.do(wrong)


def test_the_pane(tmp_path):
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    import time
    from PySide6 import QtCore, QtGui
    from fullseye_view_waveform_pane import pane_class
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    pane = pane_class(QtWidgets, QtGui, QtCore)()
    pane.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
    pane.resize(900, 500)
    pane.show()
    y = pulse()
    item = kinds.pack([y, y], kind="waveform", rate=RATE, unit="V")
    pane.set_content(item, 1)
    until = time.time() + 60
    while 0 not in pane.scope.found and time.time() < until:
        app.processEvents()
        time.sleep(0.01)
    assert pane.scope.found[0]["within_contract"]
    pane.command("cursors 0.001 0.002")
    app.processEvents()
    same = QtGui.QImage.Format.Format_RGB32
    assert pane.canvas.grab().toImage().convertToFormat(same) == pane.image(pane.devicePixelRatioF()).convertToFormat(same)      # the file is what is seen
    for name in ("a.png", "a.svg", "a.csv"):
        pane.save(str(tmp_path / name))
        assert (tmp_path / name).stat().st_size > 100
    with pytest.raises(ValueError):
        pane.save(str(tmp_path / "a.docx"))
    pane.set_view(area="0.001,0.002")
    pane.set_content(item, 2)
    assert pane.scope.span == pytest.approx((0.001, 0.002)) and pane.marked()["times"] == [0.001, 0.002]
    assert pane.thumbnail(item, 80, 50).width() == 160
    pane.release()
    pane.close()


# -- after the independent review ------------------------------------------------------- #
T = np.arange(20_000)


def square(period=1000, duty=0.4, noise=0.02, seed=2):
    return 5 * np.interp(T % period, [0, 2, duty * period, duty * period + 2], [0, 1, 1, 0]) + np.random.default_rng(seed).normal(0, noise, T.size)


def with_peak():
    y = square()
    y[4321] = 60
    return y


def ringing():
    p = T % 1000
    return square() + 1.2 * np.exp(-p / 40) * np.sin(2 * np.pi * p / 17) * (p < 400)


def sine(noise):
    return 2.5 + 2.5 * np.sin(2 * np.pi * (T - 200) / 1000) + np.random.default_rng(9).normal(0, noise, T.size)


@pytest.mark.parametrize("y, level, falling, count", [
    (with_peak(), 2.5, False, 19), (with_peak(), 2.5, True, 20), (with_peak(), 0.2, False, 19), (with_peak(), 4.8, True, 20), (ringing(), 2.5, False, 19),
    (square() + 0.8 * np.sin(2 * np.pi * T / 15_000), 2.5, False, 19), (square(200, 0.02), 2.5, False, 99), (square(200, 0.98), 2.5, False, 99),
    (sine(0), 2.5, False, 20), (sine(0.3), 2.5, False, 20), (sine(0.3), 2.5, True, 20), (sine(0.5), 2.5, False, 20), (np.round(sine(0.01) * 51) / 51, 2.5, False, 20),
    (np.sin(2 * np.pi * T / 4.1 - 1), 0, False, 4878)])
def test_the_trigger_counts_what_passes(y, level, falling, count):
    assert abs(M.Trace(y).crossings(level, falling).size - count) <= 1


@pytest.mark.parametrize("seed", range(30))
def test_never_none_when_the_line_passes(seed):
    r = np.random.default_rng(seed)
    y = np.cumsum(r.normal(size=300)) if seed % 2 else r.normal(size=300) ** 3
    for level in np.r_[np.quantile(y, [0.01, 0.3, 0.7, 0.99]), (y.min() + y.max()) / 2]:
        for falling in (False, True):
            passes = ((y[:-1] > level) & (y[1:] <= level)) if falling else ((y[:-1] < level) & (y[1:] >= level))
            assert (M.Trace(y).crossings(level, falling).size > 0) == passes.any()


def test_without_a_trigger_place_the_line_stays_and_comes_back():
    s = scope(square(), unit="V", trigger="rising", level=50)
    assert not s.aligned and s.span == (s.start, s.end)
    assert any(shape[0] in ("columns", "line") and shape[-1 if shape[0] == "columns" else 2] == M.dark_look().curves[0] for shape in s.draw(900, 500, M.dark_look()))
    s.set_times(0.005, 0.006)
    s.set_level(2.5)
    assert s.aligned and s.times[1] - s.times[0] == pytest.approx(0.001)
    s.set_level(50)
    assert s.times == pytest.approx([0.005, 0.006])


@pytest.mark.parametrize("size", [20_000, 20_001, 20_015, 100_007])
def test_a_peak_at_every_place_near_the_ends(size):
    for at in [*range(40), *range(size - 40, size)]:
        y = np.zeros(size)
        y[at] = 9
        for wide in (905, 200):
            highs = M.Trace(y).columns(0, (size - 1) / wide, wide)[1]
            assert np.nanmax(highs) == pytest.approx(9) and abs(int(np.nanargmax(highs)) - at / ((size - 1) / wide)) <= 1.3
    y = np.zeros(size)
    y[size // 2] = 9                                             # the last sample of a part, too
    assert np.nanmax(M.Trace(y).columns(size // 2 - 15_000 if size > 40_000 else 0, (15_000 if size > 40_000 else size // 2) / 200, 200)[1]) == pytest.approx(9)


def test_another_record_comes_into_view():
    old = scope(pulse())
    near, far = scope(pulse() * 1.05), scope(pulse() * 50 + 100)
    for new in (near, far):
        new.take_over(old)
    assert near.heights == old.heights and far.heights != old.heights and far.heights[0][0] < 100 < far.heights[0][1]
    old.zoom_height(3, 0, 5)
    near, far = scope(pulse() * 1.05), scope(pulse() * 50 + 100)
    for new in (near, far):
        new.take_over(old)
    assert near.heights == old.heights and far.heights[0][1] > 350


def test_units_get_a_prefix_and_digits_follow_the_range():
    assert M.quantity_text(dict(value=5e-9, lower=4.9e-9, upper=5.1e-9), "A") == ("5.00 nA", "± 0.10")
    assert M.quantity_text(dict(value=5e-9, lower=4.9e-9, upper=5.1e-9), "") == ("5.00e-09", "± 1.0e-10")
    assert M.quantity_text(dict(value=5e-9, lower=4.9e-9, upper=5.1e-9), "furlong")[0] == "5.00e-09 furlong"
    assert M.quantity_text(dict(value=12e3, lower=11.9e3, upper=12.1e3), "V")[0] == "12.00 kV"
    assert M.quantity_text(dict(value=2.0, lower=1.9, upper=2.1), "mV")[0] == "2.00 mV"
    assert M.quantity_text(dict(value=999.9996e-6, lower=999.9e-6, upper=1000.0992e-6), "s")[0] == "1.000000 ms"
    s = scope(pulse() * 1e-9, unit="A")
    texts = [shape[3] for shape in s.draw(1000, 500, M.dark_look()) if shape[0] == "text"]
    assert "nA" in texts and "5" in texts


def test_the_latest_are_shown_and_an_earlier_peak_is_told():
    y = with_peak()
    s = scope([y, square(seed=5)], unit="V", trigger="rising", level=2.5)
    assert "the latest 8 shown (of 20)" in s.foot("en")
    told = s.earlier("en")
    assert list(told) == [0] and "60" in told[0] and "4.3" in told[0]
    y = square()
    y[19_100] = 60                                               # in a pass that is drawn
    assert scope(y, trigger="rising", level=2.5).earlier() == {}
    for calm in (square(), sine(0.3), ringing(), square() + 0.2 * np.sin(2 * np.pi * T / 1500)):
        assert scope(calm, trigger="rising", level=2.5).earlier() == {}


@pytest.mark.parametrize("size", [(800, 500), (800, 360), (1280, 720), (700, 300), (2560, 1440)])
@pytest.mark.parametrize("lang", ["ja", "de"])
def test_no_text_leaves_its_place(size, lang):
    ys = [stairs((0, 1.2, 3.1, 5)), pulse(), pulse(), pulse()]
    s = scope(ys, unit=["millivolts per square root hertz", "V", "V", "V"], names=["a very long name for a line that says much", "b", "c", "d"], trigger="rising")
    s.set_times()
    s.set_levels()
    look = M.dark_look(lang)
    for channel in (0, 1):
        s.found[channel] = M.measure(ys[channel], RATE, lang=lang)
        s.choose(channel)
        for shape in s.scene(*size, look):
            if shape[0] == "text":
                _k, x, y, text, _c, em, align, _b, _t = shape
                wide = look.measure(text, em)
                left = x - {"left": 0, "center": 0.5, "right": 1}[align] * wide
                assert left >= -1 and left + wide <= size[0] + 1.2 * em and em / 2 <= y <= size[1] - em / 2, (text, x, y)
        for i, (_l, top, _w, tall) in enumerate(s.boxes):
            name = next(shape for shape in s.draw(*size, look) if shape[0] == "text" and shape[4] == look.curves[i] and shape[7] and shape[1] < 300 and shape[2] < top)
            assert name[2] + 0.5 * name[5] <= top                # above the box, never on the line


def test_equal_heights_have_equal_numbers_and_say_when_they_begin():
    y = stairs((0, 3.1, 1.2, 5))
    s = scope(y)
    s.found[0] = M.measure(y, RATE)
    parts = M.levels_in_order(s.found[0])
    assert [k for _a, _b, k, _q in parts][:8] == [1, 3, 2, 4, 1, 3, 2, 4]
    heights = {k: {round(q["value"], 1) for _a, _b, n, q in parts if n == k} for k in range(1, 5)}
    assert heights == {1: {0.0}, 2: {1.2}, 3: {3.1}, 4: {5.0}} or heights[1] <= {0.0, -0.0}


def test_a_lone_sample_is_a_point():
    y = np.full(200, np.nan)
    y[100] = 1.0
    y[10:20] = 0
    s = scope(y)
    lines = [shape for shape in s.draw(900, 500, M.dark_look()) if shape[0] == "line" and shape[2] == M.dark_look().curves[0]]
    left, _t, wide, _h = s.boxes[0]
    assert any(abs(line[1][:, 0].mean() - (left + wide * 100 / 199)) < 1 for line in lines)


def test_the_largest_numbers_are_refused_with_a_sentence():
    with pytest.raises(ValueError, match="beyond 1e300"):
        scope(pulse() * 3e307)
    scope(pulse().astype(np.float32) * np.float32(6e37)).draw(900, 500, M.dark_look())


def test_the_language_of_a_measurement_stays_in_its_thread():
    import threading
    import fsi18n
    seen, going = set(), threading.Event()
    y = np.tile(pulse(), 50)
    before = fsi18n.get_language()

    def run():
        M.measure(y, RATE, lang="de")
        going.set()
    thread = threading.Thread(target=run)
    thread.start()
    while not going.is_set():
        seen.add(fsi18n.get_language())
    thread.join()
    assert seen <= {before} and "Pegel" in M.measure(stairs((0, 1.2, 3.1, 5)), RATE, lang="de")["notice"]
    assert fsi18n.get_language() == before


def test_new_words_have_six_languages():
    for path in (ROOT / "fullseye" / "i18n").glob("*.json"):
        assert "signed" not in json.loads(path.read_text(encoding="utf-8")).get("The record has three levels. Read the value of each level.", "signed"), path.name


# -- how sure the count is -------------------------------------------------------------- #
def passes(clean, level):
    return int(np.count_nonzero((clean[:-1] < level) & (clean[1:] >= level)))


@pytest.mark.parametrize("seed", range(6))
def test_a_count_that_may_be_wrong_is_marked(seed):
    r, t = np.random.default_rng(seed), np.arange(40_000)
    base = 5 * ((t - 100) % 1500 < 700)
    for clean, level in [(base + 2.5 * np.sin(2 * np.pi * t / 40_000 * r.uniform(0.5, 2)), 2.5), (base + 0.5 * np.sin(2 * np.pi * t / 7000), 2.5),
                         ((1 - 0.95 * (0.5 + 0.5 * np.sin(2 * np.pi * t / 40_000 * r.uniform(1, 4)))) * np.sin(2 * np.pi * (t - 77.3) / r.uniform(300, 1500)), 0.3)]:
        found, least, most = M.Trace(clean + r.normal(0, 0.01, t.size)).counted(level)
        assert least <= found.size <= most and (found.size == passes(clean, level) or least < most)


@pytest.mark.parametrize("y", [square(), with_peak(), square(200, 0.05), 5.0 * (T % 700 < 300)])
def test_a_clear_count_has_no_mark(y):
    found, least, most = M.Trace(y).counted(2.5)
    assert least == most == found.size
    assert "about" not in scope(y, trigger="rising", level=2.5).foot("en")


@pytest.mark.parametrize("seed", range(16))
def test_low_pulses_between_the_others_count(seed):
    r, t = np.random.default_rng(seed), np.arange(40_000)
    y = 1.0 * ((t - 100) % 1500 < 600)
    for s in r.integers(0, t.size - 40, 5):
        y[s:s + 20] += 0.8 * (1 if y[s] < 0.5 else -1)
    assert M.Trace(y + r.normal(0, 0.01, t.size)).crossings(0.5).size == passes(y, 0.5)


def test_the_foot_says_about_and_the_first_picture_does_not_wait():
    y = 5.0 * (T % 1000 < 400) + 2.5 * np.sin(2 * np.pi * T / 20_000) + np.random.default_rng(1).normal(0, 0.02, T.size)
    s = scope(y, trigger="rising", level=2.5)
    s._foot_parts("en", quick=True)
    assert s._between is None
    n, (least, most) = s.events().size, s.between()
    assert least < most and "about %d passes (%d to %d" % (n, least, most) in s.foot("en") and "約 %d 回(数え方で %d〜%d)" % (n, least, most) in s.foot("ja")


def test_the_quick_look_at_parts_is_that_of_the_whole_line():
    r = np.random.default_rng(5)
    for k in range(60):
        size = int(r.integers(4200, 9000))
        y = np.sin(np.arange(size) / r.uniform(3, 900)) + r.normal(0, r.choice([0, 0.05, 0.4]), size)
        if k % 3 == 0:
            y[r.integers(0, size, 40)] = np.nan
        trace, level, falling = M.Trace(y), r.uniform(-0.9, 0.9), bool(k % 2)
        part, index = trace._near(level, falling, 0.4, 0.05)
        for back, at in ((0, level), (0.1, level), (0.4, level), (0.2, level - 0.05 if falling else level + 0.05)):
            assert np.array_equal(trace._passages(part, at, falling, back, index, trace.y), trace._passages(trace.y, at, falling, back))


@pytest.mark.parametrize("at", [4321, 4336, 4351])
def test_the_time_of_an_earlier_peak_is_that_of_its_sample(at):
    y = square()
    y[at] = 60
    s = scope(y, trigger="rising", level=2.5)
    assert s.unseen() == [(0, 60.0, pytest.approx(s.start + at / s.rate, rel=1e-12))]
