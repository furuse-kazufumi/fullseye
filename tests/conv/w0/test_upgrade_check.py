"""移行検査の対象と境界。Upgrade checker coverage and untrusted input boundaries."""

import json
from pathlib import Path
import sys

import pytest

import imgevolve
from fullseye import upgrade_check
from json_strict import DEFAULT_MAX_JSON_BYTES


_PYTHON_CASES = {
    "sort_names": ("import fullseye as fs\nfs.to_jsonable(-2, sort='feature')\n", "data_kind="),
    "algo_aliases": ("from fullseye import run_algo as run\nrun('graph_components', edges)\n", "graph_component_count"),
    "region_moments_alias": ("from fullseye import apply\napply(mask, 'moments_region_2nd_invar')\n", "moments_region_2nd"),
    "signed_xld_chain": ("import fullseye as fs\nfs.run_pipeline(im, [('derivate_gauss', 0.25)])\n", "hypot"),
    "image_conversion_split": ("import fullseye as fs\nfs.op.convert_image_type(im, 0.25)\n", "quantize_levels"),
    "strict_empty_fallback": ("from fullseye import apply\napply(im, 'threshold', a=-0.25)\n", "a=0"),
    "whole_image_tiling": ("import ops as O\nfrom scale import process_tiled as tile\ntile(O.RT['sobel_amp'], im)\n",
                           "fullseye.run_tiled"),
    "realrun_centroid_empty": ("import realrun as R\nR.centroid(R.RunSet.empty(ndim=2))\n", "np.isnan"),
    "realrun_positions_out": ("import realrun as R\nR.centroid(R.RunSet.full(((0, 2), (0, 3))))\n", "to_run"),
    "realrun_bbox": ("import realrun as R\nR.bbox(R.RunSet.full(((0, 2), (0, 3))))\n", "bbox_index"),
    "realrun_ellipsoid": ("import realrun as R\nR.moments(R.RunSet.full(((0, 2), (0, 3), (0, 4))))\n", "refit limits"),
    "order_antialiasing": ("from acoustics import order_spectrum\norder_spectrum(x, 128, 60, samples_per_rev=32)\n",
                          "antialias"),
    "read_image_grey_rounding": ("from fullseye import read_image\nread_image('a.png')\n", "method='bt601'"),
    "unsafe_axes": ("import fullseye as fs\nimport numpy as np\nfs.apply(np.zeros((7, 11, 3)), 'sobel_amp')\n",
                    "channel_mode"),
    "d4_locate_empty": ("import fullseye as fs\nfs.apply(im, 'ncc_locate')\n", "template="),
    "d1_image_sets": ("import fullseye as fs\nfs.list_ops(data_kind='video')\n", "image_set"),
    "d1_volume_labels_points": ("import fullseye as fs\nfs.list_ops(data_kind='pointcloud')\n", "points"),
    "realrun_positions_in": ("import realrun as R\nR.contains(R.RunSet.full(((0, 2), (0, 3))), (-0.2, 0))\n",
                             "to_physical"),
    "realrun_records_validation": ("import realrun as R\nR.select(F, [-1, 0])\n", "nonnegative"),
    "zero_quaternion_rotation": ("from fullseye import quat_rotate_point_3d\nquat_rotate_point_3d([0, 0, 0, 0], 1, 2, 3)\n",
                                 "return the origin explicitly"),
}


@pytest.mark.parametrize("rule", _PYTHON_CASES)
def test_python_example_for_each_claimed_rule(tmp_path, rule):
    script, replacement = _PYTHON_CASES[rule]
    path = tmp_path / "inspection.py"
    path.write_text(script, encoding="utf-8")
    report = upgrade_check._scan(path)
    assert report["files_checked"] == 1 and not report["errors"]
    hits = [finding for finding in report["findings"] if finding["change"] == rule]
    [hit] = hits
    assert hit["file"] == str(path) and hit["line"] == len(script.splitlines()) and hit["column"] > 0
    assert replacement in hit["replacement"] and hit["reason"]


def test_checked_rules_have_ledger_rows_and_examples():
    root = Path(__file__).resolve().parents[3]
    ledger = json.loads((root / "docs/changes_2_0.json").read_text(encoding="utf-8"))
    rows = {row["id"]: row for row in ledger["changes"]}
    assert len(rows) == len(ledger["changes"]) and ledger["target"] == upgrade_check._TARGET
    assert upgrade_check._RULES == _PYTHON_CASES.keys() <= rows.keys()
    assert all(rows[rule]["replacement"] and rows[rule]["warn_in"] for rule in upgrade_check._RULES)
    assert all(row["warn_in"] or "Undated" in row["notice"] for row in rows.values())
    assert rows["order_antialiasing"]["warn_in"] == "1.4.1"
    assert rows["whole_image_tiling"]["warn_in"] == "1.4.0"


def test_cli_clean_folder_then_changed_source_without_running(tmp_path, monkeypatch, capsys):
    project = tmp_path / "inspection project"
    project.mkdir()
    script = project / "inspect.py"
    script.write_text(
        "import fullseye as fs\nfrom scale import process_tiled\nfrom ops import RT\n"
        "raise AssertionError('The checker must not run this project')\n"
        "fs.to_jsonable(-2, data_kind='feature')\n"
        "fs.apply(im, 'threshold', a=0.5)\n"
        "fs.apply(im, 'threshold', b=5, on_error='fallback')\n"
        "fs.run_algo('convex_hull_2d', points)\n"
        "process_tiled(RT['gaussian'], image)\n"
        "['moments_region_2nd_invar', 'sort']\n"
        "records.sort()\n"
        "def f(fs):\n    fs.to_jsonable(-2, sort='unrelated API')\n"
        "def g():\n    from another_library import apply\n    apply(im, 'moments_region_2nd_invar')\n"
        "class C:\n    fs = instance\n    fs.to_jsonable(-2, sort='another API')\n",
        encoding="utf-8",
    )
    (project / "settings.json").write_text('{"format":"unrelated","stages":["moments_region_2nd_invar"]}',
                                          encoding="utf-8")
    (project / "valid.json").write_text('{"fullseye_pipeline":1,"stages":[["threshold",0.5,0.5]]}', encoding="utf-8")

    def forbidden(*args, **kwargs):
        pytest.fail("Upgrade inspection must never run programs or register desktop shortcuts")

    monkeypatch.setattr(imgevolve, "_auto_register_studio_shortcut", forbidden)
    monkeypatch.setattr("engine.FullseyeEngine.run", forbidden)
    monkeypatch.setattr(sys, "argv", ["fullseye", "upgrade-check", str(project), "--json"])
    assert imgevolve.main() == 3
    stdout, stderr = capsys.readouterr()
    clean = json.loads(stdout)
    assert not stderr and clean["files_checked"] == 2 and clean["findings"] == clean["errors"] == []
    assert clean["unchecked_rule_count"] == len(clean["unchecked_rules"]) and "viewer_default" in clean["unchecked_rules"]
    assert clean["scan_limits"]["file_bytes"] == DEFAULT_MAX_JSON_BYTES
    assert clean["skipped_entries"] == {"unrelated_json": 1} and clean["exit_code"] == 3
    assert any("does not compare results" in item for item in clean["limitations"])

    lines = script.read_text(encoding="utf-8").splitlines()
    script.write_text("\n".join([*lines, "fs.apply(im, 'moments_region_2nd_invar')", ""]), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["fullseye", "upgrade-check", str(project)])
    assert imgevolve.main() == 1
    stdout, stderr = capsys.readouterr()
    assert not stderr and f"{script}:{len(lines) + 1}:" in stdout
    assert "[region_moments_alias]" in stdout and "Use moments_region_2nd." in stdout


def test_saved_program_uses_loader_and_reports_exact_stage_lines(tmp_path, monkeypatch):
    import engine

    path = tmp_path / "stages.json"
    path.write_text(
        '{\n'
        ' "fullseye_kind": "pipeline", "version": 1,\n'
        ' "stages": [\n'
        '   ["moments_region_2nd_invar", 0.5, 0.5, true],\n'
        '   {"a": 0.5,\n'
        '    "op": "convert_image_type"},\n'
        '   ["threshold", 0.5, 0.5],\n'
        '   [\n'
        '     "moments_region_2nd_invar", 0.5, 0.5]\n'
        ' ]\n'
        '}\n', encoding="utf-8",
    )
    seen = []
    existing = engine.load_pipeline_text

    def load(body, *, where):
        seen.append(where)
        return existing(body, where=where)

    monkeypatch.setattr(engine, "load_pipeline_text", load)
    report = upgrade_check._scan(path)
    assert seen == [str(path)] and report["errors"] == []
    assert [(row["line"], row["column"], row["change"]) for row in report["findings"]] == [
        (6, 11, "image_conversion_split"), (9, 6, "region_moments_alias"),
    ]
    assert "In the saved program" in report["findings"][1]["replacement"]


def test_saved_graph_never_runs_nodes(tmp_path, monkeypatch):
    path = tmp_path / "graph.json"
    path.write_text(
        '{"fullseye_graph":1, "nodes":[\n'
        '  {"id":"measure", "inputs":"$in",\n'
        '   "op":"moments_region_2nd_invar"}\n'
        ']}\n', encoding="utf-8",
    )
    monkeypatch.setattr("graphengine.FullseyeGraph.run", lambda *args, **kw: pytest.fail("ran the graph"))
    report = upgrade_check._scan(path)
    assert not report["errors"]
    [finding] = report["findings"]
    assert finding["line"] == 3 and finding["change"] == "region_moments_alias"


def test_imports_and_use_sites_are_resolved_lexically(tmp_path):
    path = tmp_path / "aliases.py"
    path.write_text(
        "from fullseye import op_sorts as kinds\n"
        "import fullseye as fs\n"
        "def first():\n"
        "    import algo as a\n"
        "    return a.ALGO_BY_NAME['convex_hull']\n"
        "def second(a):\n"
        "    return a.ALGO_BY_NAME['convex_hull']\n"
        "def third():\n"
        "    import fullseye as local\n"
        "    local = another_api\n"
        "    return local.list_ops(sort='region')\n"
        "fs.from_jsonable({'fullseye_sort': 'scalar', 'version': 1, 'payload': {'value': -2}})\n"
        "fs.op['moments_region_2nd_invar'](mask)\n"
        "fs.run_pipeline(im, 'invert,derivate_gauss,threshold')\n"
        "kinds()\n", encoding="utf-8",
    )
    report = upgrade_check._scan(path)
    assert not report["errors"]
    assert [(row["line"], row["change"]) for row in report["findings"]] == [
        (1, "sort_names"), (5, "algo_aliases"), (12, "sort_names"),
        (13, "region_moments_alias"), (14, "signed_xld_chain"),
    ]


def test_only_data_kind_cli_flags_are_reported_in_literal_argv(tmp_path):
    path = tmp_path / "orchestration.py"
    path.write_text(
        "from subprocess import run\n"
        "run(['fullseye', 'ops', '--sort=region'])\n"
        "run(['fullseye-rag', 'search', 'gaussian', '--in-sort', 'image'])\n"
        "run(['fullseye', 'objects', 'labels.png', '--sort=-area'])\n"
        "run(['fullseye', 'show', 'labels.png', '--sort', 'area:desc'])\n",
        encoding="utf-8",
    )
    report = upgrade_check._scan(path)
    assert not report["errors"]
    assert [(row["line"], row["use"], row["replacement"]) for row in report["findings"]] == [
        (2, "--sort", "Use --data-kind in the fullseye ops command."),
        (3, "--in-sort", "Use --in-kind in the fullseye-rag search command."),
    ]


@pytest.mark.parametrize(("file", "body", "reason"), [
    ("bad.py", b"start =\n", "invalid syntax"),
    ("deep.py", b"[" * 120 + b"0" + b"]" * 120, "AST exceeds"),
    ("deep.json", b"[" * 120 + b"0" + b"]" * 120, "nesting"),
    ("duplicate.json", b'{"stages": [], "stages": []}', "duplicate"),
    ("wrong.json", b'{"fullseye_pipeline": 1, "stages": ["no_such_op"]}', "unknown operator"),
    ("unrelated.json", b'{"sort": "whatever"}', "not a supported"),
])
def test_bad_inputs_fail_closed(tmp_path, file, body, reason):
    path = tmp_path / file
    path.write_bytes(body)
    report = upgrade_check._scan(path)
    assert report["files_checked"] == 0 and not report["findings"]
    [problem] = report["errors"]
    assert problem["file"] == str(path)
    assert reason.lower() in problem["reason"].lower()


def test_scan_limits_and_error_exit(tmp_path, monkeypatch, capsys):
    path = tmp_path / "large.py"
    with path.open("wb") as file:
        file.truncate(DEFAULT_MAX_JSON_BYTES + 1)
    assert upgrade_check._cli([str(path), "--format", "json"]) == 3
    assert "scan limit" in json.loads(capsys.readouterr().out)["errors"][0]["reason"]

    folder = tmp_path / "tree"
    folder.mkdir()
    nested = folder / "second"
    nested.mkdir()
    (nested / "do_not_open.py").write_text("import fullseye as fs\nfs.list_ops(sort='image')\n", encoding="utf-8")
    monkeypatch.setattr(upgrade_check, "_MAX_DIRECTORY_DEPTH", 1)
    report = upgrade_check._scan(folder)
    assert "depth limit" in report["errors"][0]["reason"] and not report["findings"]
    (folder / "as_first.py").write_text("print('one')\n", encoding="utf-8")
    monkeypatch.setattr(upgrade_check, "_MAX_TOTAL_BYTES", 10)
    report = upgrade_check._scan(folder)
    assert "total limit" in report["errors"][0]["reason"] and report["files_checked"] == 0
    monkeypatch.setattr(upgrade_check, "_MAX_ENTRIES", 1)
    report = upgrade_check._scan(folder)
    assert "limit of 1 entries" in report["errors"][0]["reason"]


def test_links_and_linked_parents_are_not_opened(tmp_path):
    target = tmp_path / "local"
    target.mkdir()
    (target / "source.py").write_text("import fullseye as fs\nfs.list_ops(sort='image')\n", encoding="utf-8")
    link = tmp_path / "alias"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Symbolic link creation unavailable: {exc}")
    for path in (link, link / "source.py"):
        report = upgrade_check._scan(path)
        assert "symbolic link" in report["errors"][0]["reason"] and not report["findings"]


def test_literal_dispatch_alias_and_constructors(tmp_path):
    path = tmp_path / "script.py"
    path.write_text(
        "import fullseye as fs\nimport realrun as rr\nimport numpy as np\nfrom problems import Problem as P\n"
        "from engine import FullseyeEngine as Engine\n"
        "getattr(fs, 'apply')(im, 'moments_region_2nd_invar')\n"
        "run = fs.apply\n"
        "run(im, 'threshold', b=1.25)\n"
        "Engine.from_ops(ops='invert,derivate_gauss')\n"
        "P.from_pairs([im], [target], in_sort='image')\n"
        "mask = np.zeros((5, 7), dtype=bool)\n"
        "r = rr.RunSet.from_dense(mask)\n"
        "rr.centroid(r)\n"
        "def shadow(getattr):\n"
        "    return getattr(fs, 'apply')(im, 'moments_region_2nd_invar')\n"
        "def other():\n"
        "    run = fs.apply\n"
        "    run = something_else\n"
        "    return run(im, 'moments_region_2nd_invar')\n",
        encoding="utf-8",
    )
    report = upgrade_check._scan(path)
    assert not report["errors"]
    assert [(finding["line"], finding["change"]) for finding in report["findings"]] == [
        (6, "region_moments_alias"), (8, "strict_empty_fallback"), (9, "signed_xld_chain"),
        (10, "sort_names"), (13, "realrun_centroid_empty"),
    ]


def test_uncertain_result_and_skip_counts(tmp_path, monkeypatch, capsys):
    script = tmp_path / "orders.py"
    script.write_text("from acoustics import order_spectrum\norder_spectrum(x, rate, rpm)\n", encoding="utf-8")
    (tmp_path / ".hidden.py").touch()
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "metadata.json").write_text("{}", encoding="utf-8")
    (tmp_path / "readme.txt").touch()
    report = upgrade_check._scan(tmp_path)
    assert report["findings"] == [] and report["exit_code"] == 3
    [note] = report["notes"]
    assert (note["line"], note["change"]) == (2, "order_antialiasing")
    assert report["skipped_entries"] == {"bytecode_cache": 1, "hidden": 1, "unrelated_json": 1, "unsupported_suffix": 1}
    assert upgrade_check._cli([str(tmp_path)]) == 3
    text = capsys.readouterr().out
    assert "Look here" in text and "Coverage is incomplete" in text
    assert "Unchecked ledger rows (" in text and "viewer_default" in text and "total_bytes=" in text
    monkeypatch.setattr(upgrade_check, "_ledger_rows", lambda: dict.fromkeys(upgrade_check._RULES))
    script.write_text("x = 1\n", encoding="utf-8")
    assert upgrade_check._cli([str(script)]) == 0


def test_computed_names_and_once_assigned_values_in_nested_calls():
    findings, notes = upgrade_check._python_findings(
        "import fullseye as fs\n"
        "import numpy as np\n"
        "prefix = 'moments_region_'\n"
        "suffix = '2nd_invar'\n"
        "op = f'{prefix}{suffix}'\n"
        "limit: float = -0.25\n"
        "dims = (3, 5, 3)\n"
        "data = np.zeros(dims)\n"
        "[getattr(fs, 'app' + 'ly')(im, op) for im in images]\n"
        "(lambda im: fs.apply(im, 'thresh' + 'old', a=limit))\n"
        "{im: fs.op[''.join((prefix, suffix))](im) for im in images}\n"
        "fs.apply(data, 'sobel_amp')\n"
        "[fs.apply(im, op) for op in supplied]\n"
        "fs.apply(im, name_from_config())\n"
        "fs.op[name_from_config()](im)\n"
        "getattr(fs, method_from_config())(im, op)\n"
        "[fs.apply(im, op) for fs in other_libraries]\n"
        "fs.apply(im, op)\n",
        "ops.py",
    )
    assert sorted((finding.line, finding.change) for finding in findings) == [
        (9, "region_moments_alias"), (10, "strict_empty_fallback"), (11, "region_moments_alias"),
        (12, "unsafe_axes"), (18, "region_moments_alias"),
    ]
    assert sorted(note.line for note in notes if note.change == "d6_names_and_ids") == [13, 14, 15, 16]


def test_partial_apply_uses_bound_values_and_call_overrides():
    findings, notes = upgrade_check._python_findings(
        "from functools import partial as bind\n"
        "from fullseye import apply as fs_apply\n"
        "import functools as ft\n"
        "old = 'moments_region_' + '2nd_invar'\n"
        "bad = 1.5\n"
        "p = bind(fs_apply, name=old)\n"
        "q = ft.partial(bind(fs_apply, img), 'threshold', a=bad)\n"
        "def use(old, bad):\n"
        "    p(mask)\n"
        "    q()\n"
        "    q(a=0.5)\n"
        "    p(mask, name='invert')\n"
        "    bind(fs_apply, **settings)(mask)\n"
        "    bind(fs_apply, img, 'threshold')(b=bad)\n",
        "partial_ops.py",
    )
    assert sorted((finding.line, finding.change) for finding in findings) == [
        (9, "region_moments_alias"), (10, "strict_empty_fallback"),
    ]
    assert any(note.line == 13 and note.change == "d6_names_and_ids" for note in notes)
    assert any(note.line == 14 and note.change == "d5_parameters" for note in notes)
