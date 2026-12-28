# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A result table with NaN / inf can be saved and read back (it was refused up to 1.3.8)."""
import json
import math
from pathlib import PurePosixPath

import numpy as np
import pytest

import fullseye


def test_nan_and_inf_come_back(tmp_path):
    table = {"sd": math.nan, "limits": [1.5, -math.inf], "dev": np.array([[0.1, np.nan], [np.inf, 2.0]]), "n": 3,
             "f32": np.float32("nan"), "ok": True, "none": None}
    path = str(tmp_path / "t.json")
    fullseye.save_json(table, "table", path)
    back = fullseye.load_json(path)
    back = back[0] if isinstance(back, tuple) else back
    assert math.isnan(back["sd"]) and math.isnan(back["f32"])
    assert back["limits"] == [1.5, -math.inf] and back["n"] == 3 and back["ok"] is True and back["none"] is None
    assert np.array_equal(np.array(back["dev"]), table["dev"], equal_nan=True)
    with open(path, encoding="utf-8") as f:                          # strict JSON: no bare NaN token
        json.load(f, parse_constant=lambda c: pytest.fail(c))


def test_a_finite_table_is_unchanged_and_an_old_reader_refuses_the_tag():
    env = fullseye.to_jsonable({"a": 1.0, "$nonfinite": "nan"}, "table")
    assert env["version"] == 1 and "nonfinite" not in env
    assert fullseye.from_jsonable(env)[0] == {"a": 1.0, "$nonfinite": "nan"}
    assert fullseye.to_jsonable({"a": math.nan}, "table")["version"] == 2


@pytest.mark.parametrize("payload", [{"$nonfinite": "NaN"}, {"$nonfinite": 1}, {"$nonfinite": "nan", "b": 1}, {"$nonfinite": ["nan"]}])
def test_malformed_tags_are_refused(payload):
    with pytest.raises(ValueError):
        fullseye.from_jsonable({"fullseye_sort": "table", "version": 2, "payload": [payload]})


@pytest.mark.parametrize("key,metadata", [("$nonfinite", {"$nonfinite": "inf"}),
                                           (PurePosixPath("$nonfinite"), ["nan", {"a": 5}])])
def test_user_tag_round_trips_with_nonfinite_readings(key, metadata):
    table = {"measure": math.nan, "metadata": {key: metadata, "units": "mm"}}
    encoded = fullseye.to_json(table, "table")
    value, kind = fullseye.from_json(encoded)
    assert kind == "table" and math.isnan(value["measure"])
    assert value["metadata"] == {"$nonfinite": metadata, "units": "mm"}
    assert json.loads(encoded)["version"] == 3
    finite = fullseye.to_json({"metadata": table["metadata"]}, "table")
    assert finite == json.dumps({"fullseye_sort": "table", "version": 1, "payload": {"metadata": value["metadata"]}})


def test_table_only_version_is_refused_on_scalars():
    with pytest.raises(ValueError):
        fullseye.from_jsonable({"fullseye_sort": "scalar", "version": 2, "payload": {"value": 1.0}})


def test_the_line_report_of_a_batch_keeps_nan(tmp_path):
    from fullseye.inspect_batch import inspect_batch
    from fullseye.jsonio import from_json_lines
    np.save(tmp_path / "one.npy", np.zeros((4, 4)))
    path = tmp_path / "report.jsonl"
    inspect_batch(tmp_path, measure=lambda image: {"width": np.nan}, report_path=path)
    rows = from_json_lines(path.read_text(encoding="utf-8"))
    assert len(rows) == 1 and "nan" in repr(rows[0]).lower()
