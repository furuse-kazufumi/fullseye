"""FIXBH4 Studio regressions / Studio の入出力・実行・画面の回帰試験。"""
from __future__ import annotations

import csv
import math
from types import SimpleNamespace

import numpy as np
import pytest

from fullseye.parambundle import Quantity
import studio_batch
import studio_params_model
import studio_program
import studio_pymode
import studio_roundtrip


@pytest.mark.parametrize("dtype, left, right, difference", [
    (np.int64, 2**53 + 1, 2**53, 1),
    (np.int64, np.iinfo(np.int64).max, np.iinfo(np.int64).max - 1, 1),
    (np.uint64, np.iinfo(np.uint64).max, np.iinfo(np.uint64).max - 1, 1),
    (np.int64, np.iinfo(np.int64).min, np.iinfo(np.int64).max, 2**64 - 1),
])
def test_roundtrip_integer_comparisons_are_exact(dtype, left, right, difference):
    report = studio_roundtrip.compare_results(
        {0: np.array([left], dtype=dtype)}, {0: np.array([right], dtype=dtype)},
        atol=1e20, rtol=1e20,
    )
    assert not report.ok
    assert report.stages[0].values_ok is False
    assert report.stages[0].max_abs_error == difference

    valid = studio_roundtrip.compare_results(
        {0: np.array([left], dtype=dtype)}, {0: np.array([left], dtype=dtype)})
    assert valid.ok and valid.stages[0].max_abs_error == 0


def test_roundtrip_mixed_integer_dtypes_remain_distinct_and_floats_keep_tolerance():
    mixed = studio_roundtrip.compare_results(
        {0: np.array([2**63], dtype=np.uint64)},
        {0: np.array([2**63 - 1], dtype=np.int64)},
    )
    assert not mixed.ok and not mixed.stages[0].dtype_ok and not mixed.stages[0].values_ok
    floats = studio_roundtrip.compare_results(
        {0: np.array([1.05])}, {0: np.array([1.0])}, atol=0.1)
    assert floats.ok


def test_batch_summary_preserves_structural_and_colliding_numeric_fields(tmp_path):
    source = tmp_path / "input.png"
    source.write_bytes(b"input")
    plan = studio_batch.BatchPlan(
        [source], tmp_path / "output", what_to_save={"final_image": False, "numeric_csv": True},
        folder=tmp_path,
    )
    result = studio_batch.run_batch(
        plan,
        lambda _path: {"numeric": {
            "file": 10, "status": 11, "ms": 12, "error": 13,
            "numeric_status": 14, "regions": 15,
        }},
        should_stop=lambda: False, on_progress=lambda *_args: None,
    )
    with result.summary_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        row = next(reader)
        fields = reader.fieldnames
    assert fields is not None and len(fields) == len(set(fields))
    assert row["file"] == str(source.resolve()) and row["status"] == "ok" and row["error"] == ""
    assert row["numeric_file"] == "10" and row["numeric_status"] == "11"
    assert row["numeric_ms"] == "12" and row["numeric_error"] == "13"
    assert row["numeric_numeric_status"] == "14" and row["regions"] == "15"


def test_quantity_round_trips_with_the_same_type_and_value_in_all_formats(tmp_path):
    leaves = {"lens.focal": "5.25 mm", "gain": 2}
    values = []
    for suffix in (".json", ".yaml", ".xml"):
        path = tmp_path / ("params" + suffix)
        studio_params_model.write_bundle_atomic(leaves, path)
        bundle = studio_params_model.read_bundle(path)
        value = bundle["lens.focal"]
        assert isinstance(value, Quantity)
        assert value.value == 5.25 and value.unit == "mm" and value.text == "5.25"
        assert bundle["gain"] == 2
        values.append(value)
    assert all(type(value) is type(values[0]) and str(value) == str(values[0]) for value in values)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), -1.0, 0.0, True])
def test_every_program_entry_rejects_invalid_time_limits_before_running(bad):
    image = np.zeros((3, 3), dtype=float)
    with pytest.raises(ValueError, match="time_limit_s"):
        studio_program.run_program("# python\nimg = img", image, time_limit_s=bad)
    with pytest.raises(ValueError, match="time_limit_s"):
        studio_program.run_program("* empty", image, syntax=studio_program.SYNTAX_HDEVELOP,
                                   time_limit_s=bad)
    with pytest.raises(ValueError, match="time_limit_s"):
        studio_program.evaluate("1 + 1", {}, time_limit_s=bad)
    called = []
    with pytest.raises(ValueError, match="time_limit_s"):
        studio_program._guarded_user_call(
            lambda: called.append(True), "1 + 1", recorder=studio_program.Recorder(),
            outcome={}, time_limit_s=bad,
        )
    assert called == []


def test_valid_time_limits_and_settings_default_remain_supported():
    image = np.zeros((3, 3), dtype=float)
    result = studio_program.run_program("# python\nimg = img", image, time_limit_s=1.0)
    assert not result.errors
    assert studio_program.evaluate("1 + 1", result, time_limit_s=None)["value"] == 2
    for bad in (float("nan"), float("inf"), -1.0, 0.0):
        stub = SimpleNamespace(_get=lambda *_args, value=bad: value)
        assert studio_pymode.PyModeController.time_limit_s(stub) == studio_program.DEFAULT_TIME_LIMIT_S
    stub = SimpleNamespace(_get=lambda *_args: 1.25)
    assert studio_pymode.PyModeController.time_limit_s(stub) == 1.25


def test_user_values_never_dereference_a_user_supplied_recorder_property(monkeypatch):
    class HostileRecorder:
        @property
        def input(self):
            raise AssertionError("user property executed")

    image = object()
    stub = SimpleNamespace(_prelude_keys=set())
    values = studio_pymode.PyModeController._user_values(stub, {
        "__studio_recorder__": HostileRecorder(), "img": object(), "image": image, "answer": 42,
    })
    assert values["image"] is image and values["answer"] == 42

    recorder = studio_program.Recorder()
    real_input = recorder.set_input(np.zeros((2, 2)))
    values = studio_pymode.PyModeController._user_values(stub, {
        "__studio_recorder__": recorder, "img": real_input, "image": recorder.input, "answer": 42,
    })
    assert "image" not in values and values["answer"] == 42

    def hostile_input(_self):
        raise AssertionError("replaced Recorder property executed")

    monkeypatch.setattr(studio_program.Recorder, "input", property(hostile_input), raising=False)
    values = studio_pymode.PyModeController._user_values(stub, {
        "__studio_recorder__": recorder, "img": object(), "image": real_input, "answer": 42,
    })
    assert values["image"] is real_input and values["answer"] == 42


@pytest.mark.parametrize("source", [
    "# python\nimg = gaussian(img, 1e309)",
    "# python\nimg = gaussian(img, -1e309)",
    "# python\nimg = gaussian(img, a=1e309)",
    "# python\nimg = gaussian(img, b=-1e309)",
])
def test_python_to_hdevelop_rejects_nonfinite_knobs(source):
    converted, errors = studio_program.python_to_hdev(source)
    assert converted == ""
    assert errors and "finite" in errors[0]


@pytest.mark.parametrize("source", [
    "# python\nimg = gaussian(img, 0.25)",
    "# python\nimg = gaussian(img, a=0.25, b=0.75)",
])
def test_every_successful_converter_result_passes_runner_validation(source):
    converted, errors = studio_program.python_to_hdev(source)
    assert not errors and converted
    result = studio_program.run_program(
        converted, np.zeros((8, 8), dtype=float), syntax=studio_program.SYNTAX_HDEVELOP,
        time_limit_s=5.0,
    )
    assert not result.errors
