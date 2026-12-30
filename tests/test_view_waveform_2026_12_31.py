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
        assert "{levels}" in words["The record has {levels} levels. Use the reported levels and signed edges."], path.name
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
    assert s.sweeps() == [] and "no crossing" in s.foot("en")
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
    assert note == "" and [r[0] for r in rows][:2] == ["Period", "Frequency"] and rows[0][1].endswith("µs")


def test_only_the_visible_levels_and_the_count_of_the_rest():
    y = stairs((0, 1.2, 3.1, 5))
    s = scope(y, unit="V")
    s.found[0] = M.measure(y, RATE)
    rows, note = s.rows()
    assert len(rows) == 16 and "has 4 levels" in note
    s.show_span(0.3e-3, 0.7e-3)
    assert [r[0] for r in s.rows()[0]] == ["Level 2", "Level 3"]
    s.fit()
    short = s.rows("en", room=5)[0]
    assert len(short) == 5 and short[-1][0] == "12 more levels"


def test_refusals_of_the_operator_are_shown_as_they_are():
    s = scope(np.ones(500))
    s.found[0] = M.measure(np.ones(500), RATE)
    with pytest.raises(ValueError) as exc:
        A.waveform_edges(table(np.ones(500)))
    assert s.rows() == ([], str(exc.value))


def test_plus_minus_only_when_both_sides_are_the_same():
    assert M.quantity_text(dict(value=5, lower=4.9, upper=5.1), "V") == ("5.00 V", "± 0.10")
    assert M.quantity_text(dict(value=5, lower=4.9, upper=5.4), "V") == ("5.00 V", "4.90 – 5.40")
    assert M.quantity_text(dict(value=2e-3, lower=0, upper=3e-3), "s", "de") == ("2,0 ms", "0,0 – 3,0")
    assert M.quantity_text(dict(value=0.0, lower=0.0, upper=0.0), "") == ("0", "")
    assert M.quantity_text(dict(value=-1e-9, lower=-0.1, upper=0.1), "V")[0] == "0.00 V"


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
