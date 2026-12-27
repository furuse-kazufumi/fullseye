# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The probe that decides which operators run isolated over MCP: its check for file parameters, and its samples."""
import pathlib
import sys

import numpy as np
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import mcp_isolated_probe as probe  # noqa: E402


def _entry(annotation):
    def func(a, given=None):
        return a
    func.__annotations__ = {"given": annotation}
    return {"func": func}


@pytest.mark.parametrize("annotation", ["IO", "IO[str]", "TextIO", "typing.BinaryIO | None", "Path", "os.PathLike", "Union[str, PathLike]",
                                        "Callable", "Optional[Callable[[float], float]]", "URL", "Optional[IO[bytes]]"])
def test_a_file_an_address_or_code_is_unsafe(annotation):
    assert probe._unsafe_params(_entry(annotation), op="x") == ["given"]


@pytest.mark.parametrize("annotation", ["Optional[float]", "Union[str, Iterable[str], None]", "Dict[str, Any]", "float | None", "Ratio"])
def test_a_number_or_a_name_that_may_be_left_out_is_not_a_file(annotation):
    assert probe._unsafe_params(_entry(annotation), op="x") == []


def test_every_named_operator_has_a_sample_that_runs_in_this_process():
    import opassist
    names = sorted(probe.FROM_FUZZ)
    assert len(names) > 60
    made = [n for n in names if n not in probe.EXAMPLES and probe._example(n)]
    assert len(made) > 40
    for name in made:
        sample = probe._example(name)
        data = [sp for sp in opassist.param_spec(name) if sp["kind"] == "data"]
        assert len(sample["args"]) == len(data), name


def test_lists_become_the_arrays_that_a_stage_hands_on():
    got = probe._as_array({"points": [[0, 1, 2], [3, 4, 5]], "names": ["a", "b"], "one": 3})
    assert got["points"].shape == (2, 3) and got["names"] == ["a", "b"] and got["one"] == 3
    assert isinstance(probe._as_array([1.0, 2.0]), np.ndarray)


def test_a_sample_must_be_plain_json():
    assert probe._is_json([{"where": {"low_mm": (40, None, None)}, "force_n": (4000, 0.0, 0)}])
    for bad in ([{"a": float("nan")}], {1: "a"}, {"a": object()}, {"f": len}):
        assert not probe._is_json(bad)
    assert probe._plain([{"at": (1, None), "x": np.arange(2)}]) == [{"at": [1, None], "x": [0, 1]}]
