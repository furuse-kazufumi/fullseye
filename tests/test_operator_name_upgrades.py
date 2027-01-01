"""演算子名移行の試験。 / Exercise operator-name upgrades and their compatibility contract."""
import json
import re
import warnings
from pathlib import Path

import numpy as np
import pytest

import api
import fullseye as fs
from engine import load_pipeline_text
from fullseye import _name_upgrades as names
from fullseye import _upgrade as upgrade


def _row(old, keep, arguments="identity", *, same_answer=True, status="approved"):
    return dict(old=old, keep=keep, arguments=arguments, same_answer=same_answer, since="1.4.5", status=status)


@pytest.fixture
def table(tmp_path, monkeypatch):
    path = tmp_path / "table.json"
    path.write_text(json.dumps([
        _row("old_identity", "identity"), _row("old_invert", "invert"),
        _row("old_scale", "scale_clip", "swap_ab"), _row("threshold", "identity", same_answer=False),
        _row("old_chain", "old_link"), _row("old_link", "identity"),
    ]), encoding="utf-8")
    _, approved = names.load(path)
    monkeypatch.setattr(names, "routes", lambda: approved)
    monkeypatch.setattr(upgrade, "routes", lambda: approved)
    monkeypatch.setattr(names, "_WARNED", set())
    for name in ("identity", "invert", "threshold", "scale_clip"):
        def direct(image, a=0.5, b=0.5, *, _name=name):
            return api.apply(image, _name, a, b, on_error="raise")

        # 試験用 facade も実際のレジストリを呼ぶ。 / The trial facade delegates to the real operators.
        def operator(fn):
            def call(image, a=0.5, b=0.5):
                return fn(image, a, b)
            return call

        monkeypatch.setattr(fs, name, operator(direct), raising=False)
    public = dict(vars(fs), __all__=[*fs.__all__, "threshold"])
    names.install_facade(public)
    for name in approved:
        monkeypatch.setattr(fs, name, public[name], raising=False)
    return approved


@pytest.mark.parametrize("code,old,keep,confidence", [
    ("import fullseye as fs\nresult = fs.apply(x, 'old_identity')", "old_identity", "identity", "sure"),
    ("from fullseye import apply as run\nresult = run(x, name=r'old_scale')", "old_scale", "scale_clip", "look yourself"),
    ("from fullseye import apply\nresult = apply(x, 'OLD-IDENTITY')", "OLD-IDENTITY", "identity", "look yourself"),
    ("import fullseye as fs\nresult = fs.apply(x, 'threshold')", "threshold", "identity", "look yourself"),
    ("import fullseye as fs\nresult = fs.op.old_identity(x)", "old_identity", "identity", "look yourself"),
    ("from fullseye import old_identity", "old_identity", "identity", "look yourself"),
    ("import sys\nimport fullseye as fs\nsys.modules['fullseye'].apply = override\n"
     "result = fs.apply(x, 'old_identity')", "old_identity", "identity", "look yourself"),
    ("import fullseye as fs\nresult = fs.apply(x, 'old_identity', allow_nonfinite=True)",
     "old_identity", "identity", "look yourself"),
    ("import fullseye as fs\ntry:\n    result = fs.apply(x, 'old_identity')\nexcept ValueError:\n    result = None",
     "old_identity", "identity", "look yourself"),
    ("import fullseye as first\nimport fullseye as fs\nfirst.apply = override\n"
     "result = fs.apply(x, 'old_identity')", "old_identity", "identity", "look yourself"),
    ("from fullseye import apply\napply.__code__ = override\nresult = apply(x, 'old_identity')",
     "old_identity", "identity", "look yourself"),
    ("import fullseye as fs\nresult = fs.apply(x, 'old_identity', **knobs)", "old_identity", "identity", "look yourself"),
])
@pytest.mark.parametrize("encoding,newline", [("utf-8-sig", "\n"), ("cp1252", "\r\n")])
def test_python_programs(code, old, keep, confidence, encoding, newline, table):
    header = "# coding: cp1252\n# caf\xe9\n" if encoding == "cp1252" else "# caf\xe9\n"
    text = header + code + "\n"
    body = text.replace("\n", newline).encode(encoding)
    line = next(i for i, line in enumerate(text.splitlines(), 1) if old in line)
    assert upgrade.scan(body, ".py", table) == [upgrade.Finding(line, old, keep, confidence)]


def test_notebook_cells_report_source_only(table):
    body = (b'{"nbformat":4, "metadata":{"name":"old_identity"}, "cells": [\r\n'
            b'{"cell_type":"markdown", "source":["old_identity"]},\r\n'
            b'{"cell_type":"code", "source":["import fullseye as fs\\n",\r\n'
            b'"result = fs.apply(x, \'old_identity\')"], "outputs":[]},\r\n'
            b'{"cell_type":"markdown","source":"old_identity"}]}')
    assert upgrade.scan(body, ".ipynb", table) == [
        upgrade.Finding(4, "old_identity", "identity", "look yourself")]


@pytest.mark.parametrize("body,line,old,keep", [
    (b'{"fullseye_pipeline":1,"stages":[\n["old_scale",0.11,0.83,false]]}', 2, "old_scale", "scale_clip"),
    (b'{"fullseye_graph":1,"nodes":[{"id":"out","op":"old_chain","inputs":["$in"]}]}', 1, "old_chain", "identity"),
    (b'{"fullseye_kind":"recipe","stages":[{"op":"old_invert"}]}', 1, "old_invert", "invert"),
    (b'{"label":"old_scale"}', 1, "old_scale", "scale_clip"),
])
def test_saved_json(body, line, old, keep, table):
    assert upgrade.scan(body, ".json", table) == [upgrade.Finding(line, old, keep, "look yourself")]


def test_duplicate_json_key_is_an_error(table):
    with pytest.raises(ValueError, match="Duplicate JSON"):
        upgrade.scan(b'{"stages":[{"op":"old_scale","op":"threshold"}]}', ".json", table)


def test_upgrade_lists_without_writing(tmp_path, capsys, table):
    script = tmp_path / "script.py"
    original = b"import fullseye as fs\r\nfs.apply(x, 'old_chain')\r\n"
    script.write_bytes(original)
    before = {file.name: file.read_bytes() for file in tmp_path.iterdir()}
    assert upgrade.main([str(script)]) == 0
    assert capsys.readouterr().out.splitlines() == [f"{script}:2: old_chain -> identity (sure)"]
    with pytest.raises(SystemExit) as rejected:
        upgrade.main([str(script), "--write"])
    assert rejected.value.code == 2
    assert "unrecognized arguments: --write" in capsys.readouterr().err
    assert {file.name: file.read_bytes() for file in tmp_path.iterdir()} == before


def test_table_driven_facade_and_notice(table):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        x = np.arange(6, dtype=float).reshape(2, 3) / 5
        np.testing.assert_array_equal(fs.old_chain(x), x)
        np.testing.assert_array_equal(fs.apply(x, "old_chain", on_error="raise"), x)
        np.testing.assert_array_equal(fs.run_pipeline(x, ["old_chain"], on_error="raise"), x)
        np.testing.assert_array_equal(fs.apply(x, "threshold", a=0.1, b=0.8, on_error="raise"),
                                      fs.threshold(x, a=0.1, b=0.8))
    assert len(seen) == 1
    assert seen[0].category is FutureWarning and "changes results" in str(seen[0].message)


def test_proposals_and_invalid_routes(tmp_path):
    path = tmp_path / "table.json"
    for rows, error in (
        ([_row("foo", "bar"), _row("bar", "foo")], "Cycle"),
        ([_row("foo", "bar"), _row("bar", "baz", status="proposed")], "points through a proposal"),
        ([_row("foo", "bar"), _row("foo", "baz")], "Invalid"),
        ([_row("foo", "bar", "invented_conversion")], "Invalid"),
    ):
        path.write_text(json.dumps(rows), encoding="utf-8")
        with pytest.raises(ValueError, match=error):
            names.load(path)
    path.write_text(json.dumps([_row("foo", "bar", status="proposed")]), encoding="utf-8")
    rows, approved = names.load(path)
    assert rows[0].status == "proposed" and not approved
    assert upgrade.scan(b"from fullseye import foo\n", ".py", approved) == []


def test_wildcard_import_requires_review(table):
    script = b"from fullseye import *\nresult = old_identity(x)\n"
    assert upgrade.scan(script, ".py", table) == [
        upgrade.Finding(2, "old_identity", "identity", "look yourself")]


def test_approved_discovery_and_localized_help(table, monkeypatch):
    from fullseye import opsearch
    from fullseye.mcp.catalog import Catalog
    from tools import opdocs

    monkeypatch.setattr(opsearch, "_CACHE", {})
    assert [row["name"] for row in fs.list_ops(search="old_chain")] == ["identity"]
    assert fs.op_find("old_chain", limit=1)[0]["op"] == "identity"
    assert fs.search_ops("old_chain", k=1)["ops"][0]["name"] == "identity"
    catalog = Catalog.load()
    assert catalog.search("old_chain")["ops"][0]["name"] == "identity"
    assert catalog.help("old_chain")["name_upgrades"] == names.notes("identity", mark="")
    records = {(row["dim"], row["name"]): row for row in opdocs._records()[0]}
    record = records["2d", "identity"]
    for lang in opdocs.LANGS:
        text = opdocs._op_md(record, opdocs._op_path(record), records, lang=lang)
        text = re.sub(r"\[(`\w+`)\]\([^)]*\)", r"\1", text)          # 旧名は旧名の頁への link / old names link to their pages
        assert all(note in text for note in names.notes("identity", lang))
    assert all(note in fs.op.old_chain.__doc__ for note in names.notes("old_chain", "en", mark=""))


def test_shipped_table_gate():
    path = Path(fs.__file__).with_name("data") / "OP_NAME_UPGRADES.json"
    _, approved = names.load(path)
    assert approved == names.routes()
    if not approved:
        return
    from studio import parse_hdev_program
    from tools import opdocs

    current = {row["name"] for row in fs.list_ops()}
    for old, route in approved.items():
        assert callable(getattr(fs.op, old))
        shown = names.canonical(old)
        assert shown in current
        assert old in current                             # 1.x の一覧は旧名を全部残す / listings of 1.x keep it
        for spelling in (old, route.keep):
            if spelling:
                stages, errors = parse_hdev_program(f"{spelling} (.2, .7)", current)
                assert not errors and stages == [(spelling, .2, .7)]
        assert any(row["name"] == shown for row in fs.list_ops(search=old))
        hit = fs.search_ops(old, k=1)["ops"][0]
        assert hit["name"] == shown, (old, hit)
        if not names.visible(old):
            assert "also known as" in hit["alias_note"] and old in hit["alias_note"]
        if route.keep:
            assert callable(getattr(fs.op, route.keep))
        assert all(names.notes(old, lang) and lang in names._POLICY for lang in opdocs.LANGS)
        program = f"import fullseye as fs\nfs.apply(x, {old!r})\n".encode()
        assert upgrade.scan(program, ".py", approved) == [
            upgrade.Finding(2, old, route.keep or "-", "sure" if route.rewriteable else "look yourself")]


def test_permanent_alias_keeps_the_callers_diagnostics():
    import ops
    from fullseye.mcp.catalog import Catalog

    public = {row["name"] for row in fs.list_ops()}
    assert {"boundary", "region_boundary"} <= public
    assert Catalog.load().help("region_boundary")["name"] == "boundary"
    assert ops.RT["region_boundary"].__wrapped__ is ops.RT["boundary"].__wrapped__
    assert "fullseye.apply(image, 'boundary')" in fs.op.region_boundary.__doc__

    empty = np.empty((0, 4))
    for name in ("region_boundary", "boundary"):
        with pytest.raises(ValueError, match=rf"op '{name}': empty input"):
            fs.apply(empty, name, on_error="raise")

    with pytest.raises(ValueError, match="op 'band_threshold'.*got dtype uint16"):
        fs.apply(np.ones((4, 4), dtype=np.uint16), "band_threshold", on_error="raise")


def test_reviewed_names_keep_their_own_entries():
    from fullseye.mcp.catalog import Catalog
    from fullseye.opsearch import op_cards

    rows, _ = names.shipped()
    retained = {row["name"] for row in fs.list_ops()}
    for old in ("blob_count", "cv_cc_count", "dist_transform", "select_shape_std", "cv_bilateral",
                "moments_region_2nd_invar", "pow_image", "std_filter", "dilation_golay",
                "coherence_enhancing_diff", "highpass", "roberts_mag"):
        assert names.canonical(old) == old
        assert next(row for row in rows if row.old == old).status == "proposed"
        if api._find_original_op(old):
            assert old in retained
    assert Catalog.load().search("binary_threshold", limit=1)["ops"][0]["name"] == "otsu"
    assert op_cards(["band_threshold"])["cards"][0]["name"] == "band_threshold"
    assert fs.search_ops("fill_holes", k=1, dim="3d")["ops"][0]["name"] == "fill_holes"

    x = np.random.default_rng(31).random((12, 19))
    with pytest.warns(DeprecationWarning, match="moments_region_2nd_invar"):
        actual = fs.apply(x > .5, "moments_region_2nd_invar", on_error="raise")
    assert actual == fs.apply(x > .5, "moments_region_2nd", on_error="raise")


def test_new_preferred_name_runs_in_mcp(tmp_path):
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import call_tool

    picture = np.linspace(0, 1, 120).reshape(10, 12)
    expected = fs.op.fast_threshold(picture)
    store = HandleStore(roots=[str(tmp_path)], thumb_dir=str(tmp_path / "thumbs"))
    handle = store.put(picture, data_kind="image", provenance=[])["handle"]
    catalog = Catalog.load()
    for tool, args in (
        ("fullseye_apply", {"op": "band_threshold"}),
        ("fullseye_pipeline", {"stages": [{"op": "band_threshold"}]}),
    ):
        result = call_tool(tool, dict(args, handle=handle, vision="none"), catalog, store)
        assert not result["isError"], result["content"][0]["text"]
        _, out = store.get(result["structuredContent"]["handle"])
        np.testing.assert_array_equal(out, expected)

@pytest.mark.parametrize("old,keep", [
    ("fast_threshold", "band_threshold"),
    ("sk_convex", "convex_fill_mask"),
    ("fft_generic", "fft_log_magnitude"),
    ("phase_deg", "fft_phase_display"),
    ("sk_meijering", "meijering"),
    ("power_real", "fft_real_magnitude"),
    ("mean_sp", "percentile_midpoint"),
    ("add_noise_distribution", "add_gaussian_noise"),
])
def test_names_in_program_graph_and_recipe(old, keep, monkeypatch):
    from fullseye import recipebook
    from studio import parse_hdev_program

    # 乱数を使う段も同じ開始状態で比較する。 / Compare stochastic stages from the same seed.
    monkeypatch.setattr(names, "_WARNED", set())
    kind = api.find_op(old).in_kind
    x = np.linspace(0, 1, 120).reshape(10, 12)
    if kind == "region":
        x = (x > .5).astype(float)
    choices = {row["name"] for row in fs.list_ops()}
    results = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for spelling in (old, keep):
            stages, errors = parse_hdev_program(f"{spelling} (.23, .78)", choices)
            assert not errors and stages == [(spelling, .23, .78)]
            graph = fs.FullseyeGraph().add("out", spelling, "$in", .23, .78)
            recipe = {"name": "migration", "input_sort": kind, "stages": [{"op": spelling, "a": .23, "b": .78}]}
            np.random.seed(21)
            program_value = fs.run_pipeline(x, stages, on_error="raise")
            np.random.seed(21)
            graph_value = graph.run(x, terminal="out", on_error="raise")
            np.random.seed(21)
            recipe_value, _ = recipebook.run(recipe, x)
            results[spelling] = (program_value, graph_value, recipe_value,
                                 recipebook.connections(recipe), recipebook.is_mcp_runnable(recipe))
    for pair in zip(results[old][:3], results[keep][:3]):
        np.testing.assert_array_equal(*pair)
    assert results[old][3:] == results[keep][3:]


@pytest.mark.parametrize("name", [
    "gauss_filter", "median_image", "mean_image", "gray_opening_rect", "gray_closing_rect",
])
def test_accel_batch_preserves_cpu_core(name):
    import accel
    import ops
    from test_operator_alias_parity import pictures

    x = pictures()["gray"]
    a, b = .17, .89
    core = ops.RT[accel.ACCEL[name][1]]
    expected = np.clip(core(x.copy(), a, b), 0., 1.)
    np.testing.assert_array_equal(accel.run_batch(name, [x], a, b)[0], expected)


def test_new_c_export_spelling_uses_registered_encoding():
    import ops

    a, b = .19, .83
    expected = ops.genome_for_names([("h_threshold", a, b)])
    assert expected is not None
    np.testing.assert_array_equal(ops.genome_for_names([("band_threshold", a, b)]), expected)
    assert ops.decode_by_names([("band_threshold", a, b)]) == ops.decode_by_names([("h_threshold", a, b)])


@pytest.mark.parametrize("style", [str.upper, lambda s: s.replace("_", "-")])
def test_all_future_notices_normalize_call_spellings(style, monkeypatch):
    from test_operator_alias_parity import pictures

    samples = pictures()
    for old, route in names.routes().items():
        if not route.future:
            continue
        monkeypatch.setattr(names, "_WARNED", set())
        op = api.find_op(old)
        key = {"region": "mask", "color": "rgb", "contour": "xld", "labels": "labels"}.get(op.in_kind, "gray")
        with warnings.catch_warnings(record=True) as recorded:
            warnings.simplefilter("always")
            fs.apply(samples[key], style(old), .23, .78, on_error="raise")
            fs.apply(samples[key], old, .23, .78, on_error="raise")
        notices = [str(w.message) for w in recorded if str(w.message).startswith("Fullseye operator ")]
        assert len(notices) == 1 and repr(old) in notices[0]
        assert "no verified name" in notices[0]


def test_kept_fft_programs_are_silent_and_gabor_remains_distinct(monkeypatch):
    from test_operator_alias_parity import pictures

    monkeypatch.setattr(names, "_WARNED", set())
    x = pictures()["signed"]
    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always")
        for name in ("fft_log_magnitude", "fft_phase_display", "fft_real_magnitude"):
            loaded = load_pipeline_text(json.dumps({"fullseye_pipeline": 1, "stages": [name]}))
            np.testing.assert_array_equal(loaded.run(x), fs.apply(x, name, on_error="raise"))
        assert not any(str(w.message).startswith("Fullseye operator ") for w in recorded)
    with pytest.warns(FutureWarning, match="no verified name"):
        old = fs.apply(x, "gen_gabor", 0., 0., on_error="raise")
    kept = fs.apply(x, "gabor", 0., 0., on_error="raise")
    assert not np.array_equal(old, kept)


def test_upgrade_leaves_cross_cell_and_invalid_saved_programs_alone():
    doc = {"nbformat": 4, "cells": [
        {"cell_type": "code", "source": "fs = patched_module"},
        {"cell_type": "code", "source": "import fullseye as fs\nfs.apply(x, 'auto_threshold')"},
    ]}
    graph = {"fullseye_graph": 1, "nodes": [
        {"id": "out", "op": "fast_threshold", "inputs": ["out"]},
    ]}
    rows, approved = names.shipped()
    table = {**{row.old: names.Route((row,)) for row in rows}, **approved}
    for document, suffix, old in ((doc, ".ipynb", "auto_threshold"), (graph, ".json", "fast_threshold")):
        findings = upgrade.scan(json.dumps(document).encode(), suffix, table)
        assert len(findings) == 1 and findings[0].old == old and findings[0].confidence == "look yourself"


def test_meijering_help_and_connection_discovery(capsys):
    from fullseye.mcp.catalog import Catalog
    from imgevolve import cmd_has
    from types import SimpleNamespace

    assert cmd_has(SimpleNamespace(op="sk_meijering")) == 0
    help_text = capsys.readouterr().out
    assert "apply meijering" in help_text and "apply sk_meijering" not in help_text
    assert not fs.list_ops(search="connection")
    assert any(row["name"] == "blob_label" for row in fs.list_ops(search="connection", include_ledger=True))
    assert Catalog.load().search("connection", limit=1)["ops"][0]["name"] == "blob_label"


def test_python_studio_binds_both_spellings():
    from studio_program import run_program

    x = np.arange(24, dtype=float).reshape(4, 6) / 23
    expected = np.asarray(fs.apply(x, "otsu", on_error="raise"))
    for program in ("out = auto_threshold(img)", "out = otsu(img)", "out = op('AUTO-THRESHOLD', img)"):
        result = run_program(program, x, syntax="python")
        assert result.ok, result.errors
        np.testing.assert_array_equal(result.output, expected)
