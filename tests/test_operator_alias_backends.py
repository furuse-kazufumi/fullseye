# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""部品の有無と入口ごとに、旧名の答えと断りを 1.4.1 と比べる。 / Legacy names keep the behavior of 1.4.1 at every entry point.

``data/operator_alias_backends_1_4_1.json`` は 1.4.1 の木で operator_alias_backends_probe.py を走らせた記録。
The recorded table covers three environments: every package, no OpenCV, and no scikit-image (refusals only).
"""
import importlib.util
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import api
import operator_alias_backends_probe as probe
from fullseye._name_upgrades import routes

HERE = Path(__file__).resolve().parent
RECORDED = json.loads((HERE / "data" / "operator_alias_backends_1_4_1.json").read_text(encoding="utf-8"))
#: 1.4.1 と意図して変えた所。 / Deliberate changes: (entry point, legacy name) -> (new result, reason).
INTENDED = {
    **{(entry, old): ('"answer"', "The Otsu aliases gained the exact batch route of otsu; 1.4.1 refused them there.")
       for entry in ("accel_batch", "accel_pipeline") for old in ("auto_threshold", "bin_threshold", "binary_threshold")},
    **{(entry, old): ('"refused IndexError"', "1.4.4 put the operator and the remedy into this text; the type is unchanged.")
       for entry in ("apply_empty", "apply_nan_allowed", "apply_volume") for old in ("affine_trans_polygon_xld", "gen_region_polygon_xld")},
}
#: OpenCV が無い環境だけの変更。 / Deliberate changes only where OpenCV is missing.
INTENDED_WITHOUT_OPENCV = {
    **{(entry, "guided_filter"): ('"answer"', "1.4.3 added a path without OpenCV; 1.4.1 refused.")
       for entry in ("apply", "apply_fallback", "apply_upper", "decoded", "graph", "op", "pipeline", "recipe",
                     "mcp_apply", "mcp_pipeline", "studio_hdev_run", "studio_python", "studio_python_op")},
    ("encoded", "guided_filter"): ("[0.23, 0.78]", "1.4.3 added a path without OpenCV; 1.4.1 refused."),
    # "encoded" は変えない: OpenCV なしの genome の候補は 1.4.4 のまま。 / Genomes do not encode these without OpenCV.
    **{(entry, old): ('"answer"', "1.4.5 added a path without OpenCV; 1.4.1 refused.")
       for entry in ("apply", "apply_fallback", "apply_upper", "decoded", "graph", "op", "pipeline", "recipe",
                     "mcp_apply", "mcp_pipeline", "studio_hdev_run", "studio_python", "studio_python_op")
       for old in ("polar_trans_image_ext", "projective_trans_image_size")},
}


@pytest.fixture(scope="module")
def tables(tmp_path_factory):
    missing = [name for name in ("scipy", "skimage", "cv2") if importlib.util.find_spec(name) is None]
    if missing:
        pytest.skip("needs " + ", ".join(missing))
    folder = tmp_path_factory.mktemp("alias_backends")
    names = {old: [route.keep, api.find_op(old).in_kind] for old, route in routes().items() if route.same_answer}
    (folder / "names.json").write_text(json.dumps(names), encoding="utf-8")
    paths = [str(HERE.parent), os.environ.get("PYTHONPATH", "")]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, paths)), PYTHONUTF8="1", OMP_NUM_THREADS="1",
               QT_QPA_PLATFORM="offscreen", FULLSEYE_VIEW_OFFSCREEN="1")

    def run(mode):
        out = folder / (mode + ".json")
        done = subprocess.run([sys.executable, str(HERE / "operator_alias_backends_probe.py"), mode,
                               str(folder / "names.json"), str(out)],
                              env=env, cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=600)
        assert done.returncode == 0, done.stderr[-3000:]
        return json.loads(out.read_text(encoding="utf-8"))["table"]

    # torch ありの記録は torch のある環境で、*_notorch の記録はどの環境でも比べる。
    # The records with torch need torch; the *_notorch records are compared everywhere.
    modes = [mode for mode in RECORDED if mode.endswith("_notorch") or importlib.util.find_spec("torch") is not None]
    with ThreadPoolExecutor(2) as pool:
        return dict(zip(modes, pool.map(run, modes), strict=True))


def _expand(summary, names):
    return {(entry, old): row["except"].get(old, row["usual"]) for entry, row in summary.items() for old in names}


@pytest.mark.parametrize("mode", list(RECORDED))
def test_legacy_names_match_1_4_1(tables, mode):
    if mode not in tables:
        pytest.skip("recorded with torch; %s_notorch is compared instead" % mode)
    table = tables[mode]
    assert len(table) == 54
    before, now = _expand(RECORDED[mode], table), _expand(probe.summary(table), table)
    assert before.keys() == now.keys() and len(before) > 54 * 25
    changed = {key: (before[key], now[key]) for key in before if before[key] != now[key]}
    intended = {**INTENDED, **(INTENDED_WITHOUT_OPENCV if mode.startswith("nocv") else {})}
    if mode.endswith("_notorch"):
        # 1.4.6: torch が無い断りの文に呼んだ名前が入った。例外の型は同じ。 / The text names the operator; same exception type.
        named = {key: old.replace(" without the name", "") for key, (old, _) in changed.items()
                 if key[0] in ("accel_batch", "accel_pipeline") and key not in intended
                 and old in ('"refused NameError without the name"', '"refused KeyError without the name"')}
        assert 0 < len(named) <= 40
        intended.update({key: (new, "1.4.6 names the operator and the package.") for key, new in named.items()})
    assert {key: new for key, (_, new) in changed.items()} == {key: new for key, (new, _) in intended.items()}, changed


def test_refusals_name_the_caller(tables):
    refused = [old for old, row in tables["noski_notorch"].items() if row["apply"][0] == "refused"]
    assert len(refused) >= 8                # 8 つの旧名は scikit-image が要る。 / Eight legacy names need scikit-image.
    for old in refused:
        for entry in ("apply", "apply_upper", "op", "pipeline", "recipe", "graph", "decoded", "studio_python_op", "mcp_apply"):
            result = probe.outcome(old, tables["noski_notorch"][old][entry])
            assert str(result).startswith("refused") and "without" not in result, (old, entry, result)


def test_new_names_without_a_backend_explain_themselves(monkeypatch):
    import fullseye as fs
    import ops
    from fullseye import _name_upgrades as names

    # 登録だけを外し、名前の解決を見る。 / Drop only the registrations to watch the resolution.
    gone = {"sk_convex", "sk_skeleton"}
    monkeypatch.setattr(ops, "REGISTRY", [op for op in ops.REGISTRY if op.name not in gone])
    monkeypatch.setattr(ops, "_BY_NAME", {name: op for name, op in ops._BY_NAME.items() if name not in gone})
    for name in ("sk_convex", "sk_skeleton", "convex_fill_mask"):
        with pytest.raises(fs.MissingBackendError, match=repr(name)):
            fs.apply([[0., 1.], [1., 1.]], name, on_error="raise")
        assert names.canonical(name) == name
    assert names.visible("shape_trans") and "shape_trans" in fs.op_names()
    assert "sk_skeleton" not in names.aliases_for("skeleton")


def test_name_tables_are_built_once_and_follow_the_registry(monkeypatch):
    import fullseye as fs
    import ops
    from fullseye import _name_upgrades as names

    everything, by_name = list(ops.REGISTRY), dict(ops._BY_NAME)
    late = {"sk_convex", "sk_skeleton"}
    registry = [op for op in everything if op.name not in late]
    monkeypatch.setattr(ops, "REGISTRY", registry)
    monkeypatch.setattr(ops, "_BY_NAME", {name: op for name, op in by_name.items() if name not in late})
    before = names.environment()
    assert "shape_trans" in fs.op_names() and names.canonical("sk_skeleton") == "sk_skeleton"
    with pytest.raises(fs.MissingBackendError, match="'sk_skeleton'"):
        fs.apply([[0., 1.], [1., 1.]], "sk_skeleton", on_error="raise")
    fs.op_names().clear()                   # 返した一覧を変えても表は変わらない。 / The caller owns the returned list.
    assert "gaussian" in fs.op_names() and names.environment() is before

    # 部品が後から入った時と同じ、その場での追加。 / A backend that registers late appends in place.
    for op in everything:
        if op.name in late:
            registry.append(op)
            ops._BY_NAME[op.name] = op
    assert names.environment() is not before
    assert names.canonical("sk_skeleton") == "skeleton" and "shape_trans" in fs.op_names()
    assert "convex_fill_mask" in fs.op_names() and fs.find_op("sk_skeleton") is by_name["sk_skeleton"]
    fs.apply([[0., 1.], [1., 1.]], "sk_skeleton", on_error="raise")
    assert names.environment() is names.environment()
