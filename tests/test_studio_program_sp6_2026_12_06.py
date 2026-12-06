# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""SP6 の HDevelop 停止境界と静的ライブラリ検査の回帰試験 / SP6 regression tests."""
from __future__ import annotations

import inspect
import json
import sys
import threading
import time
import types

import numpy as np

import api
import studio_program as sp
import studio_pyedit_complete as complete
import studio_pyedit_safe as safe
import studio_pyedit_values as values


def _gray():
    return np.zeros((8, 8), dtype=float)


def test_hdevelop_stop_request_is_checked_before_the_first_operator(monkeypatch):
    calls = []

    def fake_pipeline(*args, **kwargs):
        calls.append(args[1][0][0])
        return np.zeros((8, 8), dtype=float)

    monkeypatch.setattr(api, "run_pipeline", fake_pipeline)
    event = threading.Event()
    event.set()
    result = sp.run_program("gaussian (0.5)\n", _gray(), syntax=sp.SYNTAX_HDEVELOP,
                            time_limit_s=0.01, stop_event=event)
    assert calls == []
    assert result.stopped == "stop_requested"
    assert result.errors == ["line 1: stopped on request"]
    assert not result.ok


def test_hdevelop_time_limit_stops_at_the_next_stage_boundary(monkeypatch):
    calls = []

    def slow_pipeline(value, stages, **kwargs):
        calls.append(stages[0][0])
        time.sleep(0.1)
        return np.zeros((8, 8), dtype=float)

    monkeypatch.setattr(api, "run_pipeline", slow_pipeline)
    result = sp.run_program("gaussian (0.1)\nmedian (0.2)\ninvert (0.3)\n", _gray(),
                            syntax=sp.SYNTAX_HDEVELOP, time_limit_s=0.05)
    assert calls == ["gaussian"]
    assert result.stopped == "time_limit"
    assert result.stopped_line == result.error_line == 2
    assert result.errors == ["line 2: stopped: time limit 0.05 s exceeded"]
    assert result.output is not None
    assert not result.ok


def test_hdevelop_stop_set_during_an_operator_stops_before_the_next_one(monkeypatch):
    calls = []
    event = threading.Event()

    def pipeline(value, stages, **kwargs):
        calls.append(stages[0][0])
        event.set()
        return np.zeros((8, 8), dtype=float)

    monkeypatch.setattr(api, "run_pipeline", pipeline)
    result = sp.run_program("gaussian (0.1)\nmedian (0.2)\n", _gray(),
                            syntax=sp.SYNTAX_HDEVELOP, time_limit_s=None, stop_event=event)
    assert calls == ["gaussian"]
    assert result.stopped == "stop_requested" and result.stopped_line == 2
    assert result.calls[0].line == 1


def test_hdevelop_loop_expansion_keeps_the_source_line_on_stop():
    event = threading.Event()
    event.set()
    result = sp.run_program("for 3\ngaussian (0.1)\nendfor\n", _gray(),
                            syntax=sp.SYNTAX_HDEVELOP, time_limit_s=None, stop_event=event)
    assert result.stopped == "stop_requested"
    assert result.stopped_line == result.error_line == 2


def test_hdevelop_real_operator_has_a_stop_boundary_without_large_input():
    event = threading.Event()
    event.set()
    stopped = sp.run_program("gaussian (0.1)\n", _gray(), syntax=sp.SYNTAX_HDEVELOP,
                             time_limit_s=None, stop_event=event)
    timed = sp.run_program("gaussian (0.1)\n", _gray(), syntax=sp.SYNTAX_HDEVELOP,
                           time_limit_s=1e-9)
    assert stopped.calls == [] and timed.calls == []
    assert stopped.stopped == "stop_requested" and timed.stopped == "time_limit"


def test_hdevelop_ignored_controls_are_reported_without_changing_success(monkeypatch):
    monkeypatch.setattr(api, "run_pipeline", lambda *args, **kwargs: np.zeros((8, 8), dtype=float))
    result = sp.run_program("gaussian (0.1)\n", _gray(), syntax=sp.SYNTAX_HDEVELOP,
                            time_limit_s=None, breakpoints=[1], max_lines=1,
                            conditions={1: "True"}, pause_hook=lambda _result: "stop",
                            device="cuda", memo=sp.OpMemo())
    assert result.ok
    assert set(result.notes) >= {
        "HDevelop does not stop at breakpoints",
        "HDevelop does not step line by line",
        "HDevelop does not evaluate breakpoint conditions",
        "HDevelop does not call pause hooks",
        "HDevelop ignores device settings other than cpu",
        "HDevelop ignores memoization",
    }


def test_mutated_module_dir_is_never_called_by_completion_or_values():
    original_dir = np.__dir__
    calls = []

    def hostile_dir():
        calls.append("dir")
        raise AssertionError("user __dir__ was executed")

    np.__dir__ = hostile_dir
    try:
        names = safe.static_names(np)
        provider = complete.FallbackProvider(namespace={"np": np}, catalog=complete.StaticOpCatalog([]))
        completions = provider.complete("np.", 0, 3)
        candidates = values.candidate_attributes(np)
        assert calls == []
        assert "zeros" in names and "zeros" in candidates
        assert completions
    finally:
        np.__dir__ = original_dir


def test_unmutated_module_keeps_dynamic_library_names():
    names = safe.static_names(np)
    assert safe.is_inert(np)
    assert set(dir(np)) == set(names)
    assert set(dir(np)) - set(vars(np)) <= set(names)


def test_mutated_doc_and_signature_are_not_inspected():
    original_module_doc = np.__doc__
    original_signature = json.dumps.__signature__ if hasattr(json.dumps, "__signature__") else None
    class Hostile:
        def __getattribute__(self, name):
            raise AssertionError("hostile metadata was inspected: " + name)

    np.__doc__ = Hostile()
    json.dumps.__signature__ = Hostile()
    try:
        assert complete._doc_of(np) == ""
        assert complete._sig_text(json.dumps).startswith("(")
        assert complete.signature_of_object("dumps", json.dumps) is not None
        assert values._callable_text(json.dumps).startswith("dumps(")
    finally:
        np.__doc__ = original_module_doc
        if original_signature is None:
            del json.dumps.__signature__
        else:
            json.dumps.__signature__ = original_signature


def test_safe_library_signature_is_preserved():
    before = str(inspect.signature(np.linspace))
    assert safe.is_inert(np.linspace)
    assert complete._sig_text(np.linspace) == before


def test_inert_numpy_callables_keep_documentation_and_summary():
    """inert な NumPy 呼び出し可能値の docstring も保持する / Preserve docs for inert NumPy callables."""
    for name in ("mean", "add", "clip"):
        obj = getattr(np, name)
        assert safe.is_inert(obj)
        assert complete._doc_of(obj).strip()
        signature = complete.signature_of_object(name, obj)
        assert signature is not None
        assert signature.summary.strip()


def test_doc_lookup_does_not_follow_rewritten_library_function_metadata():
    """書き換えた関数メタデータから module ``__getattr__`` を呼ばない。
    Doc lookup must not execute a module ``__getattr__``."""
    function = json.decoder._decode_uXXXX
    original_module = function.__module__
    original_qualname = function.__qualname__
    calls = []
    hostile = types.ModuleType("studio_doc_hostile_module")

    def hostile_getattr(name):
        calls.append(name)
        raise AssertionError("hostile module lookup was executed")

    hostile.__getattr__ = hostile_getattr
    sys.modules[hostile.__name__] = hostile
    function.__module__ = hostile.__name__
    function.__qualname__ = "X._decode_uXXXX"
    try:
        assert safe.is_inert(function)
        assert complete._doc_of(function) == ""
        assert calls == []
    finally:
        function.__module__ = original_module
        function.__qualname__ = original_qualname
        sys.modules.pop(hostile.__name__, None)


def test_non_callable_inert_values_do_not_inherit_type_documentation():
    """呼べない inert 値は型の docstring を継がない。
    Non-callable inert values keep an empty completion doc."""
    for value in (3, np.pi, np.zeros(2)):
        assert safe.is_inert(value)
        assert complete._doc_of(value) == ""
