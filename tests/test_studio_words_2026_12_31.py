# -*- coding: utf-8 -*-
"""英語でない画面に英語のまま残っていた文(1.4.4): 特徴量の検査・数だけの結果の文・つまみの説明・変数の欄。

画面に出ている文字を起動した窓から読む(表に行があるかではなく、実際に訳が出るか)。"""
import re
import time

import pytest

pytest.importorskip("PySide6")

import studio  # noqa: E402

LANGS = ("ja", "zh", "tw", "ko", "de")
#: 英語のまま残っていた語。データ種の名前(image / region / feature)はどの言語でも同じ綴りなので入れない
_ENGLISH = re.compile(r"\b(the|this|from|result|current|regions|row|click|value|area|mean|gray|height|width|expression|"
                      r"iconic|control|pending|input|threshold level|kind|shape|run|step|cloud|points|select|load|labeling)\b", re.I)


def _pump(seconds=0.2):
    from PySide6 import QtWidgets
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


@pytest.fixture(params=LANGS)
def win(request, monkeypatch, tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    old = studio._UI_LANG["code"]
    studio._UI_LANG["code"] = "en"
    model = studio.PipelineModel(studio.demo_image(64))
    w, model = studio.build_window(model)
    for op in ("threshold", "count_obj"):
        model.add_stage(op)
    w.show()
    w._apply_language(request.param)
    _pump()
    yield w
    w._apply_language(old)
    w.close_guard = lambda: True
    w.quiesce()
    w.close()
    app.processEvents()


def _clean(text):
    hit = _ENGLISH.search(text)
    assert hit is None, "%r in %r" % (hit.group(0), text)


def test_feature_inspection_is_in_the_language_of_the_window(win):
    win._stage_list.setCurrentRow(0)
    _pump()
    dlg = win._feature_inspection["open"]()
    _pump()
    parts = dlg._feat
    table, checks = parts["table"], parts["checks"]
    assert table.rowCount() >= 1
    for c in range(table.columnCount()):
        _clean(table.horizontalHeaderItem(c).text())
    assert [checks.item(i).data(0x0100) for i in range(checks.count())] == list(studio.REGION_FEATURES)
    for i in range(checks.count()):
        _clean(checks.item(i).text())
    from PySide6 import QtCore, QtWidgets
    for label in dlg.findChildren(QtWidgets.QLabel):
        _clean(label.text())
    for button in dlg.findChildren(QtWidgets.QPushButton):
        _clean(button.text().replace("&", ""))
    # つまみの付け外しは、画面の文字でなくプログラムの名前で表に届く。CSV の見出しもその名前のまま
    checks.item(0).setCheckState(QtCore.Qt.Unchecked)
    assert "area" not in parts["state"]["headers"] and "row" in parts["state"]["headers"]
    parts["set_cloud"](studio.demo_cluster_cloud()[0])
    _pump()
    head = parts["table3"]
    assert head.rowCount() >= 1
    for c in range(head.columnCount()):
        _clean(head.horizontalHeaderItem(c).text())
    dlg.close()


def test_number_result_variables_and_knob_text_are_in_the_language_of_the_window(win):
    shown = []
    keep = studio.tr("Result is a scalar feature\n\nvalue = %s\n\n(see the Inspector below)")
    for row in (1, 0):
        win._stage_list.setCurrentRow(row)
        _pump()
        shown.append(win._inspector.toPlainText())
    _clean(keep)
    names = win._variables["list"]
    win._variables["refresh"]()
    for i in range(names.count()):
        _clean(re.sub(r"\d+: \w+", "", names.item(i).text()))
    for text in shown:
        for line in text.splitlines():
            if re.match(r"[^:\[]+: ", line):
                _clean(line.split(":")[0])
    table = win._watch["table"]
    for c in (0, 1):
        _clean(table.horizontalHeaderItem(c).text())
    from PySide6 import QtWidgets
    knob = [w.text() for w in win.findChildren(QtWidgets.QLabel) if "0.5" in w.text() and "a ·" in w.text()]
    assert knob, "つまみの名前が見つからない"
    for text in knob:
        _clean(text)


def test_every_new_word_has_all_languages():
    groups = [("feature", n) for n in studio.REGION_FEATURES + studio.CLUSTER_FEATURES]
    groups += [("variables", n) for n in ("input", "iconic", "control", "pending", "expression", "value")]
    for group, name in groups:
        row = studio.STRINGS_I18N["%s: %s" % (group, name)]
        assert all(row.get(code) for code in LANGS + ("hi",)), (group, name)
        assert studio._named_text(group, name) == name or studio._UI_LANG["code"] != "en"
