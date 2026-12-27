# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Times: findings 2, 14, 15 and 44-47 of the second review of 1.3.6."""
import json
import os
import sys

import numpy as np
import pytest

import fullseye_time as times
import fullseye_time_pane as view
import imgevolve


@pytest.fixture
def now(monkeypatch):
    clock = [0]
    monkeypatch.setattr(times, "_ns", lambda: clock[0])

    def later(ns):
        clock[0] += ns
    return later


def measured(later, runs, **options):
    clock = times.Clock()
    for clock.run, steps in enumerate(runs):
        for name, duration, gap in steps:
            with clock.step(name):
                later(duration)
            later(gap)
    return clock.report(first=True, **options)


def bench(later, *ns, **options):
    return measured(later, [[("bench", n, 0)] for n in ns], **options)


# -- 14: saved and read again ------------------------------------------------------- #
@pytest.mark.parametrize("ns, limit", [((5_000_000, 1_000_040, 1_000_040), 1), ((9_000_000, 20_000_001, 19_000_000), 20), ((50, 31, 29), 0.00003)])
def test_a_saved_report_is_judged_like_the_first_one(now, tmp_path, ns, limit):
    report = bench(now, *ns, limit=limit)
    path = tmp_path / "x.timing.json"
    report.save(path)
    again = times.Report.load(path)
    assert not report.data["limit"]["pass"]
    assert again.samples == report.samples and again.trace == report.trace
    for rule in times.RULES:
        assert again.judged(limit, rule).data["limit"] == report.judged(limit, rule).data["limit"]
    assert again.data["limit"] == report.data["limit"] and again.data["compute"] == report.data["compute"]
    compact = times.Report.load(json.loads(json.dumps(report.as_dict())))
    assert compact.data["limit"] == report.data["limit"]
    assert not compact.judged(limit).data["limit"]["pass"] and not compact.judged(limit, "every").data["limit"]["pass"]


def test_the_window_saves_what_it_got(now, tmp_path):
    qt = pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtCore, QtGui
    app = qt.QApplication.instance() or qt.QApplication([])
    report = bench(now, 5_000_000, 1_000_040, 1_000_041, 1_000_043)
    pane = view.pane_class(qt, QtGui, QtCore)()
    item = times.pack(report)
    pane.set_content({**item, "meta": json.loads(json.dumps(item["meta"]))}, 1)
    pane.save(tmp_path / "x.timing.json")
    again = times.Report.load(tmp_path / "x.timing.json")
    assert again.samples == report.samples and again.data["compute"] == report.data["compute"]
    assert not again.judged(1).data["limit"]["pass"]
    assert app is not None


def test_a_failed_save_leaves_the_old_file(now, tmp_path, monkeypatch):
    path = tmp_path / "x.timing.json"
    path.write_text("before", encoding="utf-8")
    monkeypatch.setattr(os, "replace", lambda *_: (_ for _ in ()).throw(PermissionError("in use")))
    with pytest.raises(PermissionError):
        bench(now, 5, 6).save(path)
    assert path.read_text(encoding="utf-8") == "before" and os.listdir(tmp_path) == [path.name]


# -- 15: a report without its single runs --------------------------------------------- #
def test_a_compact_report_is_judged_by_the_number_of_the_rule(now):
    report = bench(now, *(ms * 10 ** 6 for ms in (40, 1, 2, 10)))
    compact = times.Report.load(report.as_dict())
    assert not compact.samples
    for limit in (0.5, 1, 2, 5, 9.99, 10, 11, 50):
        for rule in times.RULES:
            full, short = (one.judged(limit, rule).data["limit"] for one in (report, compact))
            assert {**short, "over": None} == {**full, "over": None}
            assert short["over"] in (None, full["over"])
    assert compact.judged(5, "every").data["limit"]["over"] is None                 # 1 of 3, but nobody knows any more
    assert compact.judged(10, "every").data["limit"]["over"] == 0 and compact.judged(0.5).data["limit"]["over"] == 3
    assert " over" not in compact.judged(5, "every").line()
    assert times.Report.load(compact.judged(5, "every").as_dict()).data["limit"]["over"] is None


def test_the_two_rules_differ_with_many_runs(now):
    report = bench(now, 7, *[1_000_000] * 199, 90_000_000)
    compact = times.Report.load(report.as_dict())
    assert compact.judged(5, "p99").data["limit"]["pass"] and not compact.judged(5, "every").data["limit"]["pass"]


def test_a_compact_report_of_cycles_and_of_a_first_run(now):
    cycles = times.Cycles()
    for ms in (0, 10, 30, 10):
        now(ms * 10 ** 6)
        cycles.tick()
    found = times.Report.load(cycles.report().as_dict()).judged(20, "every").data["limit"]
    assert (found["pass"], found["value"], found["runs"], found["of"]) == (False, 30, 3, "cycle")
    cold = times.Report.load(bench(now, 40_000_000).as_dict()).judged(20).data["limit"]
    assert (cold["pass"], cold["value"], cold["runs"], cold["over"], cold["of"]) == (False, 40, 1, 1, "first run")


# -- 44, 45: the work inside the cycles ------------------------------------------------ #
def test_work_counts_when_its_cycle_is_complete(now, tmp_path):
    cycles = times.Cycles(keep=3)
    with cycles.work():
        now(90_000_000)                                          # before the first tick: of no whole cycle
    cycles.tick()
    for ms in (3, 5):
        with cycles.work():
            now(ms * 10 ** 6)
        now((10 - ms) * 10 ** 6)
        cycles.tick()
    before = cycles.numbers()
    assert before["work"] == {"median": 4, "max": 5, "runs": 2}
    with cycles.work():
        now(29_000_000)
    assert cycles.numbers() == before and cycles.wire()["ms"] == 4
    with cycles.work():                                          # two pieces of one cycle
        now(1_000_000)
    cycles.tick()
    assert cycles.numbers()["work"] == {"median": 5, "max": 30, "runs": 3}
    for _ in range(3):                                           # cycles without work: the old ones leave together with their work
        now(10_000_000)
        cycles.tick()
    assert cycles.numbers()["work"] is None and cycles.wire()["ms"] is None
    assert not cycles.wire()["cycle"]["mean"] == 0


def test_the_work_is_in_the_file(now, tmp_path):
    cycles = times.Cycles()
    cycles.tick()
    for ms in (3, 29):
        with cycles.work():
            now(ms * 10 ** 6)
        now(10 ** 6)
        cycles.tick()
    report = cycles.report()
    report.save(tmp_path / "c.timing.json")
    assert times.Report.load(tmp_path / "c.timing.json").data["cycles"] == {**report.data["cycles"], "first": None}
    assert times.Report.load(report.as_dict()).data["cycles"]["work"] == {"median": 16, "max": 29, "runs": 2}
    damaged = report.as_dict()
    damaged["cycles"]["work"] = {"median": "x"}
    assert times.Report.load(damaged).data["cycles"]["work"] is None


# -- 46: the run that stands for the others --------------------------------------------- #
def test_the_typical_run_is_chosen_by_its_computing_time(now):
    report = measured(now, [[("a", 10_000_000, 0), ("b", 10_000_000, 0)], [("a", 1_000_000, 0), ("b", 1_000_000, 0)],
                            [("a", 2_000_000, 10_000_000), ("b", 3_000_000, 0)], [("a", 4_000_000, 0), ("b", 5_000_000, 0)]])
    begin, end, run = view.typical_run({k: np.array(report.trace[k]) for k in ("run", "start", "end")}, report.data)
    assert run == 2 and end - begin == pytest.approx(15)


def test_steps_at_the_same_time_count_once():
    # run 1: 4 ms, covered twice; run 2: 8 ms; run 3: 6 ms with a step inside a step
    part = {"run": np.array([1, 1, 2, 3, 3, 3]), "start": np.array([0.0, 0, 10, 30, 31, 35]), "end": np.array([4.0, 4, 18, 35, 32, 36])}
    data = {"compute": {"median": 6.0, "first": None}}
    assert view.typical_run(part, data)[2] == 3
    data["compute"]["median"] = 4.0
    assert view.typical_run(part, data)[2] == 1


# -- 2, 47: the command ------------------------------------------------------------------ #
@pytest.fixture
def picture(tmp_path):
    from PIL import Image
    path = tmp_path / "in.png"
    Image.fromarray((np.indices((60, 80)).sum(0) % 7 * 40).astype(np.uint8)).save(path)
    return path


def command(monkeypatch, *words):
    monkeypatch.setattr(sys, "argv", ["fullseye", *map(str, words)])
    monkeypatch.delenv("FULLSEYE_TIME", raising=False)
    try:
        return imgevolve.main() or 0
    except SystemExit as exc:
        return exc.code


@pytest.mark.parametrize("how", ["output", "input", "spelled", "compare", "folder"])
def test_the_times_never_take_the_place_of_a_picture(monkeypatch, tmp_path, picture, capsys, how):
    out, before = tmp_path / "out.png", picture.read_bytes()
    out.write_bytes(b"old")
    spelled = os.path.join(str(tmp_path), ".", "x", "..", "out.png") if os.name == "nt" else os.path.join(str(tmp_path), ".", "out.png")
    old = tmp_path / "old.timing.json"
    old.write_text("{}", encoding="utf-8")
    words = {"output": ["--timing", out], "input": ["--timing", picture], "spelled": ["--timing", spelled],
             "compare": ["--compare", out], "folder": ["--timing", tmp_path / "none" / "x.timing.json"]}[how]
    for start in (["apply", "gaussian", picture, out], ["pipeline", picture, out, "--ops", "gaussian,otsu"]):
        assert command(monkeypatch, *start, *words) not in (0, 4)
        assert "--timing" in capsys.readouterr().err or how == "compare"
        assert out.read_bytes() == b"old" and picture.read_bytes() == before


@pytest.mark.parametrize("start", [["apply", "gaussian"], ["pipeline"]])
def test_writing_is_a_phase_of_its_own(monkeypatch, tmp_path, picture, start):
    out, report, plain = tmp_path / "out.png", tmp_path / "run.timing.json", tmp_path / "plain.png"
    ops = ["--ops", "gaussian,otsu"] if start == ["pipeline"] else []
    assert command(monkeypatch, *start, picture, plain, *ops) == 0
    assert command(monkeypatch, *start, picture, out, *ops, "--timing", report) == 0
    assert plain.read_bytes() == out.read_bytes()
    phases = json.loads(report.read_text(encoding="utf-8"))["phases"]
    assert phases["write"] > 0 and phases["read"] > 0
    assert phases["whole"] >= phases["read"] + phases["write"] + phases["compute"]
    # the same file as before and after: compared first, then replaced
    assert command(monkeypatch, *start, picture, out, *ops, "--timing", report, "--compare", report) == 0
    assert times.Report.load(report).data["compute"]["first"] > 0
