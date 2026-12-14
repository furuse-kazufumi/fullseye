# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
import sys
import types
import wave

import numpy as np
import pytest
import shiboken6
from PySide6 import QtCore, QtWidgets

import studio
import studio_pyedit_values as values
import studio_pyedit_vars_qt as values_qt
import studio_project
import studio_program as sp
import studio_roundtrip as roundtrip


def test_false_breakpoint_condition_cannot_run_line_after_deadline():
    image = np.zeros((2, 2), dtype=float)
    result = sp.run_program(
        "ran_after_deadline = True\n",
        image,
        time_limit_s=0.05,
        breakpoints=[1],
        conditions={1: "__import__('time').sleep(0.12) or False"},
    )

    assert result.stopped == "time_limit"
    assert result.stopped_line == 1
    assert "ran_after_deadline" not in result.values


def test_true_breakpoint_condition_still_stops_before_target_line():
    image = np.zeros((2, 2), dtype=float)
    result = sp.run_program(
        "value = 0\nvalue = 1\n",
        image,
        time_limit_s=1.0,
        breakpoints=[2],
        conditions={2: "value == 0"},
    )

    assert result.stopped == "breakpoint"
    assert result.stopped_line == 2
    assert result.values["value"] == 0


def test_complex_roundtrip_checks_finite_component_beside_nan():
    gui = np.array([complex(float("nan"), 1.0)], dtype=np.complex128)
    exported = np.array([complex(float("nan"), 2.0)], dtype=np.complex128)

    report = roundtrip.compare_results(
        {0: gui}, {0: exported}, atol=0.0, rtol=0.0, nan_policy="same_positions",
    )
    stage = report.stages[0]

    assert not report.ok
    assert stage.nan_ok and stage.finite_ok
    assert not stage.values_ok
    assert stage.max_abs_error == 1.0


def test_matching_real_and_complex_roundtrips_remain_valid():
    gui = {
        0: np.array([1.0, 2.0], dtype=np.float64),
        1: np.array([complex(float("nan"), 3.0), 4.0 + 5.0j], dtype=np.complex128),
    }
    exported = {
        0: np.array([1.0, 2.0], dtype=np.float64),
        1: np.array([complex(float("nan"), 3.0), 4.0 + 5.0j], dtype=np.complex128),
    }

    report = roundtrip.compare_results(
        gui, exported, atol=0.0, rtol=0.0, nan_policy="same_positions",
    )

    assert report.ok
    stages = report.stages
    assert stages
    assert all(stage.nan_ok and stage.finite_ok and stage.values_ok for stage in stages)


def test_value_paths_do_not_call_overridden_container_accessors():
    calls = []

    class HostileDict(dict):
        def __getitem__(self, key):
            calls.append(("dict", key))
            return super().__getitem__(key)

        def __missing__(self, key):
            calls.append(("missing", key))
            return 99

    class HostileList(list):
        def __getitem__(self, key):
            calls.append(("list", key))
            return super().__getitem__(key)

    class HostileSet(set):
        def __iter__(self):
            calls.append(("set", None))
            return super().__iter__()

    class HostileArray(np.ndarray):
        def __getitem__(self, key):
            calls.append(("array", key))
            return super().__getitem__(key)

    hostile_array = np.array([(5,)], dtype=[("field", np.int64)]).view(HostileArray)
    namespace = {
        "mapping": HostileDict({"cell": 7}),
        "sequence": HostileList([8]),
        "members": HostileSet({9}),
        "array": hostile_array,
    }

    assert values.resolve_path(namespace, (("name", "mapping"), ("item", "cell"))) == 7
    assert values.resolve_path(namespace, (("name", "sequence"), ("item", 0))) == 8
    assert values.resolve_path(namespace, (("name", "members"), ("elem", 0))) == 9
    with pytest.raises(KeyError):
        values.resolve_path(namespace, (("name", "mapping"), ("item", "missing")))
    with pytest.raises(KeyError):
        values.resolve_path(namespace, (("name", "array"), ("field", "field")))
    assert calls == []


def test_builtin_dict_and_list_value_inspectors_still_resolve():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    source = values.DictSource({"mapping": {"cell": 7}, "sequence": [8]})
    inspectors = [
        values_qt.ValueInspector(source, (("name", "mapping"), ("item", "cell"))),
        values_qt.ValueInspector(source, (("name", "sequence"), ("item", 0))),
    ]
    try:
        assert [inspector.current_value() for inspector in inspectors] == [(7, True), (8, True)]
        assert all("no longer exists" not in inspector.header.text() for inspector in inspectors)
    finally:
        for inspector in inspectors:
            inspector.deleteLater()
        app.processEvents()


def test_project_folder_collision_fails_before_creating_siblings(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    blocked = root / "results"
    blocked.write_text("KEEP\n", encoding="utf-8")

    with pytest.raises(ValueError, match="results exists and is not a folder"):
        studio_project.create_project(str(tmp_path), root.name)

    assert [(entry.name, entry.is_dir()) for entry in root.iterdir()] == [("results", False)]
    assert blocked.read_text(encoding="utf-8") == "KEEP\n"


def test_empty_root_and_existing_project_remain_supported(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    empty_info = studio_project.create_project(str(tmp_path), empty.name)
    assert empty_info["created"] == list(studio_project.STANDARD_FOLDER_NAMES)
    assert not empty_info["existing"] and not empty_info["had_content"]

    existing = tmp_path / "existing"
    for folder in studio_project.STANDARD_FOLDER_NAMES:
        (existing / folder).mkdir(parents=True, exist_ok=True)
    keep = existing / "pipelines" / "mine.json"
    keep.write_text("KEEP\n", encoding="utf-8")

    existing_info = studio_project.create_project(str(tmp_path), existing.name)
    assert not existing_info["created"]
    assert existing_info["existing"] == list(studio_project.STANDARD_FOLDER_NAMES)
    assert existing_info["had_content"]
    assert keep.read_text(encoding="utf-8") == "KEEP\n"


def _flush_deferred_deletes(app):
    for _ in range(8):
        app.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def test_one_shot_modeless_viewers_release_objects_and_references(tmp_path, monkeypatch):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, _model = studio.build_window(studio.PipelineModel(studio.demo_image(16)))

    win._report_error(
        "stereo",
        ValueError("left/right must be equal-shape 2-D arrays"),
        op_name="disparity_map",
        stage_index=0,
        inputs={"left": np.zeros((2, 2)), "right": np.zeros((3, 3))},
    )
    problem = win._problems_list.item(win._problems_list.count() - 1)
    log_button = next(
        button for button in win._problem_buttons(problem)
        if button.property("action_kind") == "open_log"
    )
    baseline_labels = len(win._label_en)
    baseline_tooltips = len(win._tt_en)
    log_button.click()
    log_dialog = win._last_error_log_dialog
    assert "equal-shape" in win._last_error_log.toPlainText()

    wav_path = tmp_path / "tone.wav"
    with wave.open(str(wav_path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(8000)
        output.writeframes(b"\x00\x00" * 800)
    audio_dialog = win._show_audio_viewer(str(wav_path))
    assert audio_dialog._data["info"]["rate"] == "8000 Hz"

    document_path = tmp_path / "note.md"
    document_path.write_text("# One-shot document\n", encoding="utf-8")
    document_dialog = win._show_document_viewer(str(document_path))
    assert "One-shot document" in document_dialog._browser.toPlainText()

    formats_dialog = win._show_drop_formats()
    assert ".png" in formats_dialog._browser.toPlainText()

    ledger_dialog = win._open_ledger_runner()
    assert ledger_dialog._op_list.count() > 0

    class FakeSource:
        def __init__(self, _model):
            self._m = types.SimpleNamespace(nq=1)

        def scene_mesh(self, _qpos):
            return np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]), np.array([[0, 1, 2]])

        def close(self):
            return None

    fake_mujoco = types.SimpleNamespace(
        MjModel=types.SimpleNamespace(from_xml_path=lambda _path: object()),
    )
    monkeypatch.setitem(sys.modules, "mujoco", fake_mujoco)
    monkeypatch.setitem(sys.modules, "sim_source", types.SimpleNamespace(MuJoCo=FakeSource))
    robot_dialog = win._show_robot_player(str(tmp_path / "robot.xml"), np.zeros((2, 1)))
    assert robot_dialog._slider.maximum() == 1

    dialogs = [
        log_dialog,
        audio_dialog,
        document_dialog,
        formats_dialog,
        ledger_dialog,
        robot_dialog,
    ]
    assert all(dialog.isVisible() for dialog in dialogs)
    for dialog in dialogs:
        dialog.close()
    _flush_deferred_deletes(app)

    assert all(not shiboken6.isValid(dialog) for dialog in dialogs)
    for name in (
        "_last_error_log", "_last_error_log_dialog", "_last_audio", "_last_document",
        "_last_formats_help", "_last_ledger_runner", "_last_robot_player",
    ):
        assert getattr(win, name) is None
    assert len(win._label_en) == baseline_labels
    assert len(win._tt_en) == baseline_tooltips

    win.close_guard = lambda: True
    win.close()
    _flush_deferred_deletes(app)


def test_audio_viewer_is_usable_before_one_shot_close(tmp_path):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    win, model = studio.build_window(studio.PipelineModel(studio.demo_image(16)))
    wav_path = tmp_path / "usable.wav"
    with wave.open(str(wav_path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(8000)
        output.writeframes(b"\x00\x00" * 800)

    dialog = win._show_audio_viewer(str(wav_path))
    dialog._use()
    assert model.image.shape == dialog._data["spec_db"].shape
    dialog.close()
    _flush_deferred_deletes(app)
    win.close_guard = lambda: True
    win.close()
    _flush_deferred_deletes(app)
