# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""FIXBH14 の Studio Program と Value Inspector の回帰試験 / FIXBH14 Studio regressions."""
from __future__ import annotations

import threading
import time

import numpy as np
import pytest
from PySide6 import QtCore, QtWidgets

import api
import studio_program as sp
import studio_pyedit_values as values
import studio_pyedit_vars_qt as vars_qt


def _gray():
    return np.zeros((2, 2), dtype=np.float64)


@pytest.mark.parametrize(
    ("program", "target", "expected_calls", "expected_line"),
    [
        ("gaussian (0.1)\n", "gaussian", ["gaussian"], 1),
        ("gaussian (0.1)\nmedian (0.2)\n", "median", ["gaussian", "median"], 2),
        ("gaussian (0.1)\nmedian (0.2)\ninvert (0.3)\n", "median", ["gaussian", "median"], 2),
    ],
    ids=("only-stage", "last-stage", "middle-stage"),
)
@pytest.mark.parametrize("reason", ("time_limit", "stop_requested"))
def test_hdevelop_checks_stop_after_every_completed_stage(
        monkeypatch, program, target, expected_calls, expected_line, reason):
    """完了した段と出力を残して現在行で止める / Keep the completed stage and stop on its line."""
    calls = []
    stop_event = threading.Event()

    def pipeline(value, stages, **_kwargs):
        name = stages[0][0]
        calls.append(name)
        if name == target:
            if reason == "time_limit":
                time.sleep(0.02)
            else:
                stop_event.set()
        return np.full_like(value, len(calls), dtype=np.float64)

    monkeypatch.setattr(api, "run_pipeline", pipeline)
    limit = 0.005 if reason == "time_limit" else None
    result = sp.run_program(
        program,
        _gray(),
        syntax=sp.SYNTAX_HDEVELOP,
        time_limit_s=limit,
        stop_event=stop_event,
    )

    assert calls == expected_calls
    assert [call.op for call in result.calls] == expected_calls
    assert result.calls[-1].line == expected_line
    np.testing.assert_array_equal(result.calls[-1].value, np.full((2, 2), len(expected_calls)))
    np.testing.assert_array_equal(result.output, result.calls[-1].value)
    assert result.output_source == "last op line %d" % expected_line
    assert result.stopped == reason
    assert result.stopped_line == result.error_line == expected_line
    expected_error = (
        "line %d: stopped: time limit 0.005 s exceeded" % expected_line
        if reason == "time_limit"
        else "line %d: stopped on request" % expected_line
    )
    assert result.errors == [expected_error]
    assert not result.ok


def test_hdevelop_stage_that_finishes_within_limit_still_succeeds(monkeypatch):
    """上限内の段は成功のまま / A stage completed within its limit remains successful."""
    calls = []

    def pipeline(value, stages, **_kwargs):
        calls.append(stages[0][0])
        return value + 1

    monkeypatch.setattr(api, "run_pipeline", pipeline)
    result = sp.run_program(
        "gaussian (0.1)\nmedian (0.2)\ninvert (0.3)\n",
        _gray(),
        syntax=sp.SYNTAX_HDEVELOP,
        time_limit_s=1.0,
    )

    assert calls == ["gaussian", "median", "invert"]
    assert result.ok and result.stopped is None and result.errors == []
    np.testing.assert_array_equal(result.output, np.full((2, 2), 3.0))


def test_python_release_checks_the_limit_after_the_final_call():
    """Release の最後の呼び出し後にも上限を確認する / Check the Release deadline after the final call."""
    result = sp.run_program(
        "import time\ntime.sleep(0.01)\n",
        _gray(),
        config="release",
        time_limit_s=0.001,
    )

    assert result.stopped == "time_limit"
    assert result.stopped_line == result.error_line == 2
    assert result.errors == ["line 2: stopped: time limit 0.001 s exceeded"]
    assert not result.ok


def test_python_release_checks_a_stop_request_after_the_final_operator(monkeypatch):
    """Release の最後の op 後にも停止要求を確認する / Check a stop request after the final Release op."""
    stop_event = threading.Event()

    def compute(_recorder, _name, inputs, _a, _b, _info):
        stop_event.set()
        return inputs[0]

    monkeypatch.setattr(sp.Recorder, "_compute", compute)
    result = sp.run_program(
        "img = gaussian(img, 0.1)\nafter_stop = True\n",
        _gray(),
        config="release",
        time_limit_s=None,
        stop_event=stop_event,
    )

    assert len(result.calls) == 1 and result.calls[0].line == 1
    assert result.stopped == "stop_requested"
    assert result.stopped_line == result.error_line == 1
    assert result.errors == ["line 1: stopped on request"]
    assert "after_stop" not in result.values
    assert not result.ok


def test_selected_lines_check_the_limit_after_the_final_call():
    """選んだ行の最後にも共通の後置関門を通す / Use the shared post-call gate for selected lines."""
    result = sp.evaluate("time.sleep(0.01)", {"time": time}, time_limit_s=0.001)

    assert result["value"] is None
    assert result["error"] == "stopped: time limit"


def test_selected_lines_keep_the_specific_error_that_ends_a_late_call():
    """期限後に具体的な誤りで終われば保つ / Preserve a specific error that ends a late call."""
    def late_error():
        time.sleep(0.01)
        raise RuntimeError("specific failure")

    result = sp.evaluate("late_error()", {"late_error": late_error}, time_limit_s=0.001)

    assert result["value"] is None
    assert result["error"] == "line 1: RuntimeError: specific failure"


class _HostileKey:
    def __init__(self, calls):
        self.calls = calls

    def __repr__(self):
        self.calls.append("repr")
        return "side_effect_key"

    def __str__(self):
        self.calls.append("str")
        return "side_effect_key"

    def __format__(self, _spec):
        self.calls.append("format")
        return "side_effect_key"

    def __hash__(self):
        self.calls.append("hash")
        return 7

    def __eq__(self, other):
        self.calls.append("eq")
        return self is other


def _hostile_path(value):
    calls = []
    key = _HostileKey(calls)
    table = {key: value}
    calls.clear()  # 辞書へ入れる時の 1 回は GUI の追加呼び出しに数えない。
    path = (("name", "table"), ("item", key))
    return calls, key, {"table": table}, path


@pytest.fixture(scope="module")
def qapp():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _hostile_child(qapp, namespace):
    panel = vars_qt.VariablesPanel(values.DictSource(namespace))
    panel.refresh()
    root = panel.tree.topLevelItem(0)
    root.setExpanded(True)
    qapp.processEvents()
    child = root.child(0)
    return panel, panel.tree.node_of(child), child


def test_unsafe_key_disables_expression_actions_without_special_method_calls(qapp, monkeypatch):
    """右クリックの式操作を無効にする / Disable expression actions for an unsafe key."""
    calls, _key, namespace, path = _hostile_path(7)
    panel, node, child = _hostile_child(qapp, namespace)
    actions = {}

    class Action:
        def __init__(self, label):
            self.label = label
            self.enabled = True
            self._data = None

        def setEnabled(self, enabled):
            self.enabled = bool(enabled)

        def setData(self, data):
            self._data = data
            return self

        def data(self):
            return self._data

    class Menu:
        def __init__(self, *_args):
            pass

        def addAction(self, label):
            action = actions.setdefault(label, Action(label))
            return action

        def addSeparator(self):
            return None

        def addMenu(self, _label):
            return self

        def exec(self, *_args):
            return None

    monkeypatch.setattr(vars_qt.QtWidgets, "QMenu", Menu)
    panel.tree.itemAt = lambda _pos: child
    panel.tree._menu(QtCore.QPoint(1, 1))

    assert values.path_to_expression(path) is None
    assert values.path_to_display(path) == "table[<_HostileKey>]"
    assert not actions["Copy as expression"].enabled
    assert not actions["Add to watch"].enabled
    QtWidgets.QApplication.clipboard().setText("unchanged")
    watched = []
    panel.tree.watchRequested.connect(watched.append)
    panel.tree._do("copy_expr", node)
    panel.tree._do("watch", node)
    assert QtWidgets.QApplication.clipboard().text() == "unchanged"
    assert watched == []
    assert calls == []


def test_unsafe_key_image_preview_uses_a_safe_type_label(qapp):
    """画像プレビューは安全な型札を使う / Use a safe type tag for an image preview name."""
    calls, _key, namespace, _path = _hostile_path(np.ones((8, 8), dtype=np.float64))
    panel, node, _child = _hostile_child(qapp, namespace)
    panel._on_node(node)

    assert panel._current_image is not None
    assert panel._current_image[0] == "table[<_HostileKey>]"
    assert panel._current_image[1] is node.value
    assert calls == []


def test_unsafe_key_inspector_uses_a_safe_type_label(qapp):
    """Inspector の見出しは安全な型札を使う / Use a safe type tag in the Inspector heading."""
    calls, _key, namespace, path = _hostile_path(7)
    inspector = vars_qt.ValueInspector(values.DictSource(namespace), path)
    try:
        assert inspector.name == "table[<_HostileKey>]"
        assert "table[&lt;_HostileKey&gt;]" in inspector.header.text()
        assert "side_effect_key" not in inspector.header.text()
        assert calls == []
    finally:
        inspector.deleteLater()
        qapp.processEvents()


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("name", "table['name']"),
        (7, "table[7]"),
        ((None, True, 3, 1.25, "x", (2,)), "table[(None, True, 3, 1.25, 'x', (2,))]"),
    ],
)
def test_safe_dictionary_key_expressions_and_labels_remain_compatible(key, expected):
    """1.2.9 の安全な鍵の式と表示を保つ / Preserve 1.2.9 expressions and labels for safe keys."""
    path = (("name", "table"), ("item", key))
    assert values.path_to_expression(path) == expected
    assert values.path_to_display(path) == expected


@pytest.mark.parametrize("key", (float("inf"), float("-inf"), float("nan")))
def test_nonfinite_float_keys_are_not_rendered_as_expressions(key):
    path = (("name", "table"), ("item", key))
    assert values.path_to_expression(path) is None
    assert values.path_to_display(path) == "table[<float>]"
