"""Regression gates for FIXBH13 findings 108-109. / FIXBH13 108-109 の回帰門。"""
from __future__ import annotations

import importlib.util
import json
import sys
import warnings

import numpy as np
import pytest

import backends_macro
import champion_to_macro
import codegen
import difftest
import fscript
import ops
from algo_difftest import find_c_compiler
from fslib import FImage


def _macro_entry(name: str) -> dict:
    """Return a minimal valid frozen macro. / 最小の正しい固定 macro を返す。"""
    return {
        "name": name,
        "category": "macro",
        "in_sort": "image",
        "out_sort": "image",
        "stages": [{"op": "invert", "a": 0.0, "b": 0.0}],
    }


def _build_macros(monkeypatch, entries):
    """Build an in-memory DNA list without changing its stores. / 台帳を変えず構築する。"""
    monkeypatch.setattr(backends_macro, "_load_entries", lambda: entries)
    return backends_macro.build(
        ops.Op, ops.IMAGE, ops.REGION, ops.FEATURE, ops.CONTOUR, ops._norm, ops._bin
    )


def _one_stage_genome(name: str) -> list[float]:
    """Encode one named image stage followed by identities. / 1 段だけを符号化する。"""
    genome: list[float] = []
    current_sort = ops.IMAGE
    for stage_name in (name,) + ("identity",) * (ops.N_SLOTS - 1):
        candidates = ops._candidates(current_sort)
        names = [candidate.name for candidate in candidates]
        genome.extend(((names.index(stage_name) + 0.5) / len(names), 0.5, 0.5))
        if stage_name != "identity":
            current_sort = ops._BY_NAME[stage_name].out_sort
    assert [stage.op for stage in ops.decode(genome)] == [
        name,
        *(("identity",) * (ops.N_SLOTS - 1)),
    ]
    return genome


def test_108_macro_names_cannot_replace_existing_operators(monkeypatch):
    with pytest.raises(SystemExit, match="macro name 'gaussian'.*existing operator"):
        champion_to_macro.build_entry("not-read.json", "gaussian", {})
    with pytest.raises(ValueError, match="macro name 'gaussian'.*existing operator"):
        _build_macros(monkeypatch, [_macro_entry("gaussian")])
    with pytest.raises(ValueError, match="duplicate macro name 'macro_fixbh13_unique'"):
        _build_macros(
            monkeypatch,
            [_macro_entry("macro_fixbh13_unique"), _macro_entry("macro_fixbh13_unique")],
        )

    built = _build_macros(monkeypatch, [_macro_entry("macro_fixbh13_unique")])
    assert [op.name for op in built] == ["macro_fixbh13_unique"]


def test_108_core_operator_survives_python_and_c_codegen(tmp_path, monkeypatch):
    genome = _one_stage_genome("gaussian")
    (tmp_path / "champion_edge.json").write_text(
        json.dumps(
            {
                "problem": "edge",
                "genome": genome,
                "pipeline": "gaussian",
                "config": {"n_holdout": 2, "size": 16, "seed": 108},
            }
        ),
        encoding="utf-8",
    )
    info = codegen.emit("edge", tmp_path)

    py_path = tmp_path / "gen_edge.py"
    spec = importlib.util.spec_from_file_location("gen_fixbh13", py_path)
    generated = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(generated)
    image = np.array([[0.0, 0.25], [0.75, 1.0]], dtype=np.float64)
    assert ops._BY_NAME["gaussian"].category == "smoothing"
    expected = ops._gaussian(image, 0.5, 0.5)
    np.testing.assert_allclose(generated.pipeline(image.copy()), expected, atol=0.0)

    py_source = py_path.read_text(encoding="utf-8")
    c_source = (tmp_path / "gen_edge.c").read_text(encoding="utf-8")
    assert "ops.RT['gaussian']" in py_source
    assert "gaussian(buf, w, h," in c_source
    assert info["c_fully_supported"] is True

    if find_c_compiler() is None:
        pytest.skip("no C toolchain (gcc/clang or ziglang)")
    (tmp_path / "codegen_edge.json").write_text(json.dumps(info), encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        ["difftest.py", "--problem", "edge", "--workdir", str(tmp_path)],
    )
    assert difftest.main() == 0
    result = json.loads((tmp_path / "difftest_edge.json").read_text(encoding="utf-8"))
    assert result["python_pass"] is True
    assert result["c_backend"]["status"] == "ran"
    assert result["c_backend"]["pass"] is True


def test_109_empty_images_fail_before_mean_gray_can_feed_a_branch():
    program = """Mean := mean_gray(Image)
if (Mean < 0.5)
    Verdict := 1
else
    Verdict := 0
endif
"""
    empty = np.empty((0, 3), dtype=np.float64)
    messages = []
    for image in (empty, FImage(empty)):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with pytest.raises(fscript.FScriptError, match="image is empty") as exc:
                fscript.run(program, {"Image": image})
        messages.append(str(exc.value))
        assert caught == []
    assert messages == ["image is empty; image statistics are undefined"] * 2

    env = fscript.run(program, {"Image": np.array([[0.25, 0.75]])})
    assert env.vars["Mean"] == 0.5
    assert env.vars["Verdict"] == 0


@pytest.mark.parametrize(
    ("name", "undefined"),
    [("mean_gray", "mean"), ("max_gray", "maximum"), ("min_gray", "minimum")],
)
def test_109_every_gray_statistic_names_an_empty_intermediate(
    monkeypatch, name, undefined
):
    monkeypatch.setitem(
        fscript.BUILTINS,
        "empty_image_for_test",
        lambda env: FImage(np.empty((0, 3), dtype=np.float64)),
    )
    with pytest.raises(
        fscript.FScriptError,
        match=f"{name}: image is empty; the {undefined} is undefined",
    ):
        fscript.run(f"Value := {name}(empty_image_for_test())")
