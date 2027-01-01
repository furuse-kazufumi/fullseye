"""統合した名前は、どの入口から呼んでも 1.4.4 と同じ答え。 / A merged name gives the answer of 1.4.4 from every entrance.

op を 1 つずつ ``apply`` で比べるだけでは、入口の側の壊れ(1.4.5 の途中で、``params`` を持つ段が
``run_pipeline`` だけで TypeError になった)が見えない。統合した名前の全部を、旧名と新名で、入口ごとに呼ぶ。
1.4.4 の答えは ``tests/data/merged_names_answers_1_4_4.json``(1.4.4 の木でこのファイルを実行して作った)。
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

import fullseye as fs

ANSWERS = Path(__file__).parent / "data" / "merged_names_answers_1_4_4.json"
A, B = 0.4, 0.6


def _inputs() -> dict:
    y, x = np.mgrid[0:24, 0:32]
    grey = np.clip(0.5 + 0.3 * np.sin(x / 3.1) * np.cos(y / 2.3) + 0.15 * ((x * 7 + y * 13) % 11) / 11, 0, 1)
    region = np.zeros((24, 32))
    region[3:15, 4:20] = 1
    region[7:10, 8:12] = 0
    region[18:22, 24:29] = 1
    t = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    contour = {"shape": (24, 32), "cs": [np.c_[12 + 6 * np.sin(t), 15 + 9 * np.cos(t)]]}
    return {"image": grey, "region": region, "contour": contour, "color": np.stack([grey, grey[::-1], grey[:, ::-1]], -1)}


def _leaves(value) -> list:
    if isinstance(value, dict):
        return [leaf for key in sorted(value) for leaf in _leaves(value[key])]
    if isinstance(value, (list, tuple)) and any(isinstance(v, (dict, list, tuple, np.ndarray)) for v in value):
        return [leaf for v in value for leaf in _leaves(v)]
    return [np.asarray(value)]


def _summary(value) -> list:
    return [[str(v.dtype), list(v.shape), float(np.mean(v)) if v.size else 0.0, float(np.std(v)) if v.size else 0.0]
            for v in _leaves(value)]


def _record(names) -> dict:
    """旧名を 1.4.4 で呼んだ答えの要約。 / Summaries of what the old names answer."""
    values, out = _inputs(), {}
    for name in names:
        op = fs.find_op(name)
        out[name] = {"input": op.in_sort, "answer": _summary(fs.apply(values[op.in_sort], name, A, B))}
    return out


def _pairs() -> list:
    from fullseye._name_upgrades import routes
    return [(old, route.keep) for old, route in sorted(routes().items()) if route.same_answer and old != route.keep]


def _same(got, want, where) -> None:
    got, want = _leaves(got), _leaves(want)
    assert want, where
    assert len(got) == len(want), where
    for g, w in zip(got, want, strict=True):
        assert g.dtype == w.dtype and np.array_equal(g, w, equal_nan=w.dtype.kind == "f"), where


@pytest.fixture(scope="module")
def merged() -> list:
    recorded = json.loads(ANSWERS.read_text(encoding="utf-8"))
    pairs = _pairs()
    assert len(pairs) >= 40 and {old for old, _ in pairs} <= set(recorded)
    values = _inputs()
    return [(old, keep, recorded[old], values[recorded[old]["input"]]) for old, keep in pairs if fs.find_op(old) is not None]


@pytest.fixture(autouse=True)
def _quiet():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        yield


def test_old_and_new_names_answer_as_1_4_4(merged):
    assert merged
    for old, keep, recorded, value in merged:
        for name in (old, keep):
            got = _summary(fs.apply(value, name, A, B))
            assert got, name
            assert [g[:2] for g in got] == [w[:2] for w in recorded["answer"]], name
            for g, w in zip(got, recorded["answer"], strict=True):
                assert g[2:] == pytest.approx(w[2:], rel=1e-6, abs=1e-9), name


def test_calls_and_pipelines_from_python(merged):
    assert merged
    for old, keep, _, value in merged:
        want, default = fs.apply(value, old, A, B), fs.apply(value, old)
        for name in (old, keep):
            _same(fs.op[name](value, a=A, b=B), want, ("fs.op", name))
            for stage in ((name, A, B), (name, {"a": A, "b": B}), {"op": name, "a": A, "b": B}, (name, A, B, {})[:3]):
                _same(fs.run_pipeline(value, [stage]), want, ("run_pipeline", stage))
            _same(fs.run_pipeline(value, name), default, ("run_pipeline text", name))


def test_named_options_reach_every_pipeline_form(merged):
    """``params`` を持つ段は 4 つ組になる。名前の読み替えがそれを落とさない事。"""
    import operator_options
    seen = 0
    for old, keep, _, value in merged:
        options = operator_options.schema(old) if fs.find_op(old) else {}
        for key, spec in options.items():
            if spec["kind"] == "bool":
                params = {key: True}
            elif spec.get("choices"):
                params = {key: spec["choices"][1]}
            else:
                continue                                  # 別の引数と組で使う(weights は method="custom" の時だけ)
            want = fs.apply(value, old, A, B, params=params)
            for name in (old, keep):
                seen += 1
                _same(fs.apply(value, name, A, B, params=params), want, ("apply", name, params))
                for stage in ({"op": name, "a": A, "b": B, "params": params}, (name, A, B, params), (name, {"a": A, "b": B, "params": params})):
                    _same(fs.run_pipeline(value, [stage]), want, ("run_pipeline", stage))
    assert seen >= 2


def test_recipe_files_and_studio_stages(merged, tmp_path):
    pytest.importorskip("PySide6")
    from engine import load_pipeline
    from studio import PipelineModel
    done = 0
    for old, keep, recorded, value in merged:
        if recorded["input"] == "contour":
            continue
        want = fs.apply(value, old, A, B)
        for name in (old, keep):
            recipe = {"stages": [{"op": name, "a": A, "b": B}]}
            path = tmp_path / "recipe.json"
            path.write_text(json.dumps(recipe), encoding="utf-8")
            _same(load_pipeline(path).run(value), want, ("recipe", name))
            model = PipelineModel()
            model.image = value
            model.load_dict(recipe)
            _same(model.output(), want, ("Studio", name))
            done += 1
    assert done >= 60


def test_mcp_tools(merged, tmp_path):
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import call_tool
    catalog, store = Catalog.load(), HandleStore(roots=[str(tmp_path)], thumb_dir=None)
    assert merged
    for old, keep, recorded, value in merged:
        want = fs.apply(value, old, A, B)
        handle = store.put(value, data_kind=recorded["input"], provenance=[])["handle"]
        text: dict = {}                                   # 輪郭は handle でなく JSON で返る: 旧名と新名を比べる
        for name in (old, keep):
            for tool, request in (("fullseye_apply", {"op": name, "handle": handle, "a": A, "b": B}),
                                  ("fullseye_pipeline", {"handle": handle, "stages": [{"op": name, "a": A, "b": B}]})):
                answer = call_tool(tool, {**request, "vision": "none"}, catalog, store)
                assert not answer.get("isError"), (tool, name, str(answer)[:300])
                row = answer["structuredContent"]
                row = row["stages"][-1] if "stages" in row else row
                made = row.get("handle") or row.get("value_handle")
                if not made and "value" not in row:
                    assert row["contour"]
                    assert text.setdefault(tool, row["contour"]) == row["contour"], (tool, name)
                    continue
                _same(store.get(made)[1] if made else row["value"], want, (tool, name))


def test_command_line(merged, tmp_path, monkeypatch, capsys):
    """CLI は 1 回が重いので、入力が画像の統合から代表だけ。"""
    import imgevolve
    import imgio
    source = tmp_path / "in.png"
    imgio.save(source, _inputs()["image"])
    picks = [row for row in merged if row[2]["input"] == "image"][::6]
    assert len(picks) >= 4
    written: list = []
    monkeypatch.setattr(imgevolve, "_imwrite", lambda _, result, *more, **options: written.append(result))
    for old, keep, _, _value in picks:
        for command in ("apply", "pipeline"):
            outs = []
            for name in (old, keep):
                written.clear()
                monkeypatch.setattr(sys, "argv", ["fullseye", command, *([name] if command == "apply" else []), str(source), str(tmp_path / "out.png"),
                                                  *([] if command == "apply" else ["--ops", name]), "--a", str(A), "--b", str(B)])
                assert imgevolve.main() == 0, (command, name, capsys.readouterr().err[-300:])
                outs.append(written[0] if written else capsys.readouterr().out.replace(name, "NAME"))
            _same(outs[1], outs[0], (command, old, keep))


def test_c_interface(merged):
    """C ABI が呼ぶ Python 側の橋。旧名と新名が同じ答え・同じ断り。 / The Python side of the C ABI."""
    from fullseye import c_api_bridge
    done = 0
    for old, keep, recorded, value in merged:
        if recorded["input"] not in ("image", "color"):
            continue
        given = {"kind": recorded["input"], "array": value, "lo": 0.0, "hi": 1.0}
        answers = [c_api_bridge.call("registry:" + name, [dict(given)], json.dumps({"a": A, "b": B})) for name in (old, keep)]
        assert answers[0]["status"] == answers[1]["status"], (old, keep, answers[0]["message"], answers[1]["message"])
        if answers[0]["status"] == 0:
            _same(answers[1]["outputs"], answers[0]["outputs"], ("C", old, keep))
            done += 1
    assert done >= 15


if __name__ == "__main__":                       # 1.4.4 の木で: python <このファイル> <旧名の JSON> <書き先>
    Path(sys.argv[2]).write_text(json.dumps(_record(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))), indent=1) + "\n", encoding="utf-8", newline="\n")
