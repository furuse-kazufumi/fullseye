# -*- coding: utf-8 -*-
"""Studio の窓で文字が切れる所(1.4.4、2026-12-31)。フォントの有る PC でも無い CI でも同じ見方で確かめる。"""
import time

import numpy as np
import pytest

import studio


def _pump(sec=0.3):
    from PySide6 import QtWidgets
    end = time.monotonic() + sec
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents(); time.sleep(0.005)


@pytest.fixture()
def launch(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.processEvents()
    made = []

    def make(lang="ja", size=(1200, 900), stages=("gaussian", "otsu")):
        model = studio.PipelineModel(studio.demo_image(96))
        for name in stages:
            model.add_stage(name)
        studio._UI_LANG["code"] = "en"
        w, _m = studio.build_window(model)
        w._apply_language(lang)
        w.resize(*size); w.show(); _pump()
        made.append(w)
        return w
    yield make
    studio._UI_LANG["code"] = "en"
    for w in made:
        w._knob_timer.stop()
        w.close_guard = lambda: True
        w.quiesce(); w.close()


def _outdated_result(w):
    w._start_run_async()
    end = time.monotonic() + 20
    while w._run_controller.running and time.monotonic() < end:
        _pump(0.05)
    _pump()
    w._stage_list.setCurrentRow(0)
    w._knob_sliders[0].setValue(70)
    _pump()


def test_status_bar_notice_and_buttons_are_readable_at_1200(launch):
    w = launch("ja")
    _outdated_result(w)
    ui = w._run_ui
    assert ui["banner"].isVisible() and ui["banner"].drawn_text() == ui["banner"].text()
    assert ui["banner"].toolTip() == ui["banner"].text()
    for key in ("show_result", "run_current"):
        b = ui[key]
        assert b.isVisible() and b.width() >= b.sizeHint().width()
        assert b.height() >= b.fontMetrics().height(), "ボタンが %d px につぶれている" % b.height()


def test_picture_shape_steps_aside_for_the_notice_and_comes_back(launch):
    w = launch("ja", (700, 700))
    _pump()
    assert w._img_info.isVisible()
    _outdated_result(w)
    if w.width() < 1000:                        # パネルの最小幅で窓が広がる環境では、譲る必要が無い
        assert not w._img_info.isVisible()
    w._run_ui["show_result"].click(); _pump()
    w._run_ui["banner"].hide(); _pump()
    assert w._img_info.isVisible()


def test_time_and_memory_of_a_stage_are_in_sight_in_a_narrow_panel(launch):
    from PySide6 import QtWidgets
    w = launch("ja", (1200, 900), ("gaussian", "otsu", "count_obj"))
    w._docks["program"].hide(); w._docks["pipeline"].show(); w._docks["pipeline"].raise_()
    w._start_run_async()
    end = time.monotonic() + 20
    while w._run_controller.running and time.monotonic() < end:
        _pump(0.05)
    _pump()
    rows = w._stage_list
    assert rows.horizontalScrollBar().maximum() == 0                       # 横に送らなくてよい
    metrics = rows.fontMetrics()
    for i in range(rows.count()):
        text, tail = rows.item(i).text(), rows.item(i).data(studio.STAGE_TAIL_ROLE)
        assert " ms" in tail and " MB" in tail and text.endswith(tail)
        index = rows.model().index(i, 0)
        draw = rows.itemDelegate().drawn_text
        assert draw(index, metrics, 10 ** 6) == text                       # 広ければ行の全文
        name = text.split(" (")[0]
        room = metrics.horizontalAdvance(name + "  ->  " + tail) + 40
        seen = draw(index, metrics, room)
        assert seen.startswith(name) and seen.endswith(tail) and metrics.horizontalAdvance(seen) <= room
        opt = QtWidgets.QStyleOptionViewItem()
        rows.initViewItemOption(opt); opt.rect = rows.visualItemRect(rows.item(i))
        rows.itemDelegate().initStyleOption(opt, index)
        if opt.rect.width() > metrics.horizontalAdvance(name + "…" + tail) + 80:
            assert opt.text.endswith(tail)


@pytest.mark.parametrize("lang", ("ja", "en", "zh", "tw", "ko", "de"))
def test_notice_is_whole_with_and_without_a_message_on_the_left(launch, lang):
    w = launch(lang)
    _outdated_result(w)
    ui, status = w._run_ui, w.statusBar()
    # フォントの無い CI では英字も全角の幅(1 字 12 px)になり、知らせとボタンだけで 1200 を超える。同じ字数が入る幅に直す
    wider = max(1.0, status.fontMetrics().horizontalAdvance("abcdefghij") / 70.0)
    for width in (1200, 1400):
        w.resize(round(width * wider), 900); _pump()
        for message in ("a message on the left", ""):
            status.showMessage(message) if message else status.clearMessage()
            _pump()
            where = (lang, w.width(), message)
            assert ui["banner"].isVisible() and ui["banner"].drawn_text() == ui["banner"].text(), where
            for key in ("show_result", "run_current"):
                assert ui[key].width() >= ui[key].sizeHint().width(), (where, key)
    for part in ("banner", "show_result", "run_current"):
        ui[part].hide()
    _pump()
    assert w._img_info.isVisible() and w._mode_status.isVisible() and w._current_label.isVisible()   # 譲った物は戻る
    assert w._readout.maximumWidth() > 10000


def test_changing_the_language_leaves_the_picture_and_the_generation_alone(launch, monkeypatch):
    w = launch("en", (1200, 900), ("gaussian", "otsu"))
    w._start_run_async()
    end = time.monotonic() + 20
    while w._run_controller.running and time.monotonic() < end:
        _pump(0.05)
    _pump()
    names = w._variables["list"]
    w._variables["refresh"]()
    names.setCurrentRow(0)
    w._variables["display"]("main")
    _pump()
    seen = w._main_view._item.pixmap().cacheKey()
    said = w._run_ui["attribution"].text()
    assert "1" in said, said
    counted = []
    real = studio.inspect_result
    monkeypatch.setattr(studio, "inspect_result", lambda v: counted.append(1) or real(v))
    monkeypatch.setattr(studio, "apply_display", lambda *a, **k: pytest.fail("a picture was drawn again"))
    head = w._inspector.toPlainText()
    for lang in ("ja", "de"):
        w._apply_language(lang); _pump()
        assert w._main_view._item.pixmap().cacheKey() == seen
        assert "1" in w._run_ui["attribution"].text()
        assert len(counted) <= 4                              # 段の行 2 つの作り直しが 2 回だけ(1.4.3 と同じ)。絵と変数は測り直さない
        counted.clear()
    assert head.startswith("kind: region") and w._inspector.toPlainText().startswith("Art: region")
    assert names.item(0).text().startswith("Eingabe")
    w._apply_language("en"); _pump()
    assert w._inspector.toPlainText() == head


def test_the_text_of_a_number_follows_the_language(launch):
    w = launch("en", (1200, 900), ("otsu", "count_obj"))
    w._stage_list.setCurrentRow(1); _pump()
    view = w._main_view
    assert view.shown_message().startswith("Result is a scalar feature")
    w._apply_language("ja"); _pump()
    assert view.shown_message().startswith("結果は 1 つの数値です")


def test_korean_word_for_a_later_stage():
    assert "이전" not in studio.STRINGS_I18N["variables: pending"]["ko"]          # 이전 = 前の
