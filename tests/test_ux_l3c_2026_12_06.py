"""UX-L3c regression coverage / UX-L3c の回帰テスト。"""

from __future__ import annotations

import time

import numpy as np

import api
import fullseye as fs
import studio_program as sp
from fullseye.mcp import server
from fullseye.mcp.catalog import Catalog


def test_retry_suggestion_keeps_the_legacy_non_error_wire_shape():
    """A retry candidate is advice, so its ambiguous result stays non-error.

    再試行候補は助言なので、候補が一意でなくても旧来の wire shape を保つ。
    """
    result = server.call_tool(
        "fullseye_suggest_pipeline",
        {"query": "add two images", "start_sort": "mesh", "goal_sort": "image"},
        Catalog.load(),
    )
    assert result["isError"] is False
    assert result["structuredContent"]["reason"] == "candidate_not_unique"
    assert [row["name"] for row in result["structuredContent"]["candidates"]] == [
        "ambient_occlusion", "supersample_mesh"
    ]


def test_japanese_schema_messages_do_not_insert_english_spacing(monkeypatch):
    """Japanese bounded/type diagnostics keep natural placeholder spacing.

    上限値と型名の後ろに、日本語として不要な英語由来の空白を入れない。
    """
    monkeypatch.setenv("FULLSEYE_LANG", "ja")
    assert server._schema_message(
        server._SCHEMA_MAX_ITEMS, path="items", received=101, unit="個", maximum=100
    ) == "items は 101個ですが、上限は 100個です"
    assert server._schema_message(
        server._SCHEMA_TYPE, path="value", expected="オブジェクト", received="文字列"
    ) == "value の型は オブジェクトでなければなりません(受け取った値: 文字列)"


def test_missing_namespace_lookup_is_lazy_but_rendering_still_has_a_hint():
    """hasattr/getattr(default) must not compute difflib suggestions.

    属性参照では候補計算を遅延し、例外を表示するときだけ候補を作る。
    """
    missing = "definitely_not_an_operator_l3c"
    sentinel = object()
    # Warm imports and the ordinary namespace lookup before measuring probes.
    assert getattr(fs.op, missing, sentinel) is sentinel
    started = time.perf_counter()
    for _ in range(20):
        assert not hasattr(fs.op, missing)
        assert getattr(fs.op, missing, sentinel) is sentinel
    elapsed = time.perf_counter() - started
    assert elapsed < 0.2, elapsed

    with_error = "gausian_l3c"
    try:
        getattr(fs.op, with_error)
    except AttributeError as exc:
        assert "did you mean" in str(exc)
        assert "gaussian" in str(exc)
    else:  # pragma: no cover - the assertion documents the required failure mode
        raise AssertionError("a missing operator must raise AttributeError")


def test_studio_pipeline_routes_preserve_one_based_stage_numbers(monkeypatch):
    """Both Studio pipeline routes pass their real one-based stage number.

    Studio の直接 Pipeline と HDevelop 実行経路が 0 始まりへ戻らないことを確認する。
    """
    offsets = []

    def fake_run_pipeline(image, stages, **kwargs):
        offsets.append(kwargs["_stage_offset"])
        return np.asarray(image) + 1

    monkeypatch.setattr(api, "run_pipeline", fake_run_pipeline)
    image = np.zeros((8, 8), dtype=np.float64)
    sp.Pipeline([("gaussian", 0.4, 0.5)] * 3).run(image)
    result = sp.ProgramResult(syntax="hdevelop")
    sp._hdev_run("gaussian (0.4)\nmedian (0.4)\ngaussian (0.4)", image,
                 None, result, [])
    assert offsets == [0, 1, 2, 0, 1, 2]


def test_ledger_search_enter_selects_the_first_visible_fuzzy_result():
    """The real runner window selects the first fuzzy hit on Return.

    実際の Qt ウィンドウで、検索語を入力して Enter を押すと先頭行を選択する。
    """
    import os

    import pytest

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtCore = pytest.importorskip("PySide6.QtCore")
    QtTest = pytest.importorskip("PySide6.QtTest")
    from PySide6 import QtWidgets

    import studio

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, _ = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    win._act_ledger_run.trigger()
    app.processEvents()
    dlg = win._last_ledger_runner
    dlg._search.setText("piv_qiuver")
    app.processEvents()
    assert dlg._op_list.count() >= 1
    assert dlg._op_list.currentRow() == -1
    first_name = dlg._op_list.item(0).text()
    QtTest.QTest.keyClick(dlg._search, QtCore.Qt.Key_Return)
    app.processEvents()
    assert dlg._op_list.currentRow() == 0
    assert dlg._op_list.currentItem().text() == first_name
    assert dlg._state["op"] == first_name
    dlg.close()
    win.close()
