"""演算子名移行の試験。 / Exercise operator-name upgrades and their compatibility contract."""
import json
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
    return dict(old=old, keep=keep, arguments=arguments, same_answer=same_answer, since="1.4.4", status=status)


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


# 各例でソースの期待値と実行結果を独立に照合する。 / Check exact edits and executed values for each program.
_CASES = [
    ("import fullseye as fs\nresult = fs.apply(x, 'old_identity')",
     "import fullseye as fs\nresult = fs.apply(x, 'identity')", False),
    ("from fullseye import apply as run\nresult = run(x, name=r'old_identity')",
     "from fullseye import apply as run\nresult = run(x, name=r'identity')", False),
    ("import fullseye as fs\nresult = fs.apply(x, 'old_scale', (a), b)",
     "import fullseye as fs\nresult = fs.apply(x, 'scale_clip', b=(a), a=b)", False),
    ("import fullseye as fs\n# café\nresult = fs.apply(x, 'old_identity')",
     "import fullseye as fs\n# café\nresult = fs.apply(x, 'identity')", False),
    ("import fullseye as fs\nresult = fs.apply(x, 'threshold', a, b)", None, True),
    ("import fullseye as fs\nresult = fs.op.old_identity(x)", None, True),
    ("from fullseye import old_identity\nresult = old_identity(x)", None, True),
    ("from fullseye import old_scale\nresult = old_scale(x, a, b)", None, True),
    ("import fullseye as fs\nresult = fs.run_pipeline(x, ' old_invert, old_chain ')", None, True),
    ("import fullseye as fs\nresult = fs.run_pipeline(x, [('old_scale', 0.1, 0.8)])", None, True),
    ("import fullseye as fs\nresult = getattr(fs, 'old_identity')(x)", None, True),
    ("import fullseye as fs\nresult = f'{fs.apply(x, \"old_identity\")}'", None, True),
    ("import fullseye as fs\n# fs.op.old_identity(x)\nresult = 7", None, False),
    ("import fullseye as fs\ndef f(fs):\n    return fs.old_identity(x)\nresult = f(other)", None, True),
    ("import fullseye as fs\nresult = fs.apply(x, runtime_name)", None, True),
    ("import fullseye as fs\nresult = fs.apply(x, 'old_identity', **{'a':a})", None, True),
    ("import fullseye as fs\nold_identity = 4\nresult = fs.apply(x, 'old_identity')", None, True),
    ("import fullseye as fs\nfrom unittest.mock import patch\n"
     "with patch.object(type(fs.op), 'old_identity', lambda self, x: -x, create=True):\n"
     "    result = fs.op.old_identity(x)", None, True),
    ("from fullseye import apply as run\nrun = lambda x, name: -x\nresult = run(x, 'old_identity')", None, True),
]


def test_upgrade_reports_indirect_rebindings(table):
    sources = (
        "import fullseye as first\nimport fullseye as fs\nfirst.apply = replacement\n"
        "first = other\nresult = fs.apply(x, 'old_identity')",
        "from fullseye import apply\napply.__code__ = replacement\nresult = apply(x, 'old_identity')",
    )
    for source in sources:
        body = source.encode()
        actual, review = upgrade.rewrite(body, ".py", table)
        assert actual == body and any("old_identity" in message for _, message in review)


@pytest.mark.parametrize("case", _CASES)
@pytest.mark.parametrize("encoding,newline,a,b", [("utf-8-sig", "\n", 0.2, 0.7), ("cp1252", "\r\n", 0.8, 0.1)])
def test_python_programs(case, encoding, newline, a, b, table):
    original, expected, review = case
    header = "# coding: cp1252\n" if encoding == "cp1252" else ""
    before = (header + original + "\n").replace("\n", newline).encode(encoding)
    expected_bytes = (header + (expected or original) + "\n").replace("\n", newline).encode(encoding)
    after, findings = upgrade.rewrite(before, ".py", table)
    assert after == expected_bytes
    assert bool(findings) is review
    assert all(line > 0 and message for line, message in findings)
    x = np.arange(24, dtype=float).reshape(4, 6) / 23

    class Other:
        @staticmethod
        def old_identity(value):
            return -value

    scope = dict(x=x, a=a, b=b, np=np, other=Other(), runtime_name="old_identity")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        values = []
        for program in (before, after):
            namespace = dict(scope)
            exec(compile(program, "<trial>", "exec"), namespace)
            values.append(namespace["result"])
    np.testing.assert_array_equal(*values)


def test_notebook_cells_keep_metadata_and_raw_escapes(table):
    body = (b'{"nbformat":4, "metadata":{"name":"old_identity"}, "cells": [\r\n'
            b'{"cell_type":"markdown", "source":["old_identity"]},\r\n'
            b'{"cell_type":"code", "source":["import fullseye as fs\\n",'
            b'"# \\u00e9\\n","result = fs.apply(x, \'old_identity\')"], "outputs":[]},\r\n'
            b'{"cell_type":"markdown","source":"old_identity"}]}')
    changed, reviews = upgrade.rewrite(body, ".ipynb", table)
    assert changed == body.replace(b"'old_identity'", b"'identity'")
    assert not reviews


@pytest.mark.parametrize("before,expected", [
    ('{"fullseye_pipeline":1, "name":"old_scale", "stages":[["old_scale", 0.11, 0.83, false], "old_chain"]}',
     '{"fullseye_pipeline":1, "name":"old_scale", "stages":[["scale_clip", 0.83, 0.11, false], "identity"]}'),
    ('{"fullseye_pipeline":1,"stages":[{"name":"old_scale","b":0.71,"bypass":false}]}',
     '{"fullseye_pipeline":1,"stages":[{"name":"scale_clip","a":0.71,"bypass":false}]}'),
    ('{"fullseye_pipeline":1,"stages":[["old_scale", 0.11]]}', '{"fullseye_pipeline":1,"stages":[["scale_clip", 0.5, 0.11]]}'),
])
def test_saved_pipeline(before, expected, table):
    changed, reviews = upgrade.rewrite(before.encode(), ".json", table)
    assert changed == expected.encode() and not reviews
    x = np.arange(24, dtype=float).reshape(4, 6) / 23
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        np.testing.assert_array_equal(load_pipeline_text(before)(x), load_pipeline_text(expected)(x))


def test_saved_recipe_graph_and_unrelated_json(table):
    from fullseye.recipebook import run
    from graphengine import FullseyeGraph

    recipe = (b'{"fullseye_kind":"recipe","name":"recipe","family":"2d","input_sort":"image",'
              b'"stages":[{"op":"old_scale","a":0.2},{"op":"threshold"}],"note":"old_scale"}')
    graph = b'{"fullseye_graph":1,"nodes":[{"id":"old_scale","op":"old_scale","inputs":["$in"],"b":0.8}]}'
    updated, reviews = upgrade.rewrite(recipe, ".json", table)
    assert updated == recipe.replace(b'"op":"old_scale","a"', b'"op":"scale_clip","b"')
    assert reviews == [(1, "threshold: changing to identity changes results")]
    rewritten_graph, graph_reviews = upgrade.rewrite(graph, ".json", table)
    assert (rewritten_graph, graph_reviews) == (
        graph.replace(b'"op":"old_scale"', b'"op":"scale_clip"').replace(b'"b"', b'"a"'), [])
    x = np.arange(24, dtype=float).reshape(4, 6) / 23
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        np.testing.assert_array_equal(run(json.loads(recipe), x)[0], run(json.loads(updated), x)[0])
        before = FullseyeGraph.from_dict(json.loads(graph)).run(x, terminal="old_scale")
        after = FullseyeGraph.from_dict(json.loads(rewritten_graph)).run(x, terminal="old_scale")
        np.testing.assert_array_equal(before, after)
    unrelated = b'{"label":"old_scale","stages":[{"op":"old_scale"}]}'
    assert upgrade.rewrite(unrelated, ".json", table)[0] == unrelated
    assert any("old_scale" in message for _, message in upgrade.rewrite(unrelated, ".json", table)[1])
    with pytest.raises(ValueError, match="Duplicate JSON"):
        upgrade.rewrite(b'{"stages":[{"op":"old_scale","op":"threshold"}]}', ".json", table)


def test_preview_write_backup_and_notice(tmp_path, capsys, table):
    script = tmp_path / "script.py"
    script.write_bytes(b"import fullseye as fs\r\nfs.apply(x, 'old_chain')\r\n")
    original = script.read_bytes()
    backup = script.with_suffix(".py.bak")
    assert upgrade.main([str(script)]) == 0
    assert "+fs.apply(x, 'identity')" in capsys.readouterr().out
    assert script.read_bytes() == original and not backup.exists()
    assert upgrade.main([str(script), "--write"]) == 0
    assert backup.read_bytes() == original
    assert script.read_bytes() == original.replace(b"old_chain", b"identity")
    script.write_bytes(original)
    assert upgrade.main([str(script), "--write"]) == 1
    assert script.read_bytes() == original and backup.read_bytes() == original
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        x = np.arange(6, dtype=float).reshape(2, 3) / 5
        np.testing.assert_array_equal(fs.old_chain(x), x)
        np.testing.assert_array_equal(fs.apply(x, "old_chain", on_error="raise"), x)
        np.testing.assert_array_equal(fs.run_pipeline(x, ["old_chain"], on_error="raise"), x)
        np.testing.assert_array_equal(fs.apply(x, "threshold", a=0.1, b=0.8, on_error="raise"),
                                      fs.threshold(x, a=0.1, b=0.8))
    assert all("old_chain" not in str(w.message) for w in seen)
    assert sum("replacement changes results" in str(w.message) for w in seen) == 1
    assert all(w.category is FutureWarning for w in seen)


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
    assert upgrade.rewrite(b"from fullseye import foo\n", ".py", approved) == (b"from fullseye import foo\n", [])


def test_wildcard_import_requires_review(table):
    script = b"from fullseye import *\nresult = old_identity(x)\n"
    assert upgrade.rewrite(script, ".py", table) == (
        script, [(2, "old_identity: only a directly supplied Fullseye name literal can be updated safely")])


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
        assert (old in current) == names.visible(old)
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
        changed, review = upgrade.rewrite(program, ".py", approved)
        assert (changed != program) is route.rewriteable
        assert bool(review) is not route.rewriteable


def test_shipped_alias_and_behavior_notices(monkeypatch):
    from fullseye.mcp.catalog import Catalog
    from fullseye.opsearch import op_cards
    from studio_search import search_grouped

    monkeypatch.setattr(names, "_WARNED", set())
    x = np.random.default_rng(31).random((12, 19))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for old in ("binary_threshold", "auto_threshold", "bin_threshold"):
            np.testing.assert_array_equal(fs.op.otsu(x), fs.op.__getattr__(old)(x))
        for old, keep in (("guided_filter", "bilateral_filter"), ("phase_deg", "fft_phase_display"),
                          ("coherence_enhancing_diff", "anisotropic_diffusion")):
            expected = fs.apply(x, keep, a=.2, b=.7, on_error="raise")
            np.testing.assert_array_equal(expected, fs.apply(x, old, a=.2, b=.7, on_error="raise"))
            np.testing.assert_array_equal(expected, fs.run_pipeline(x, [(old, .2, .7)], on_error="raise"))
        fs.op.texture_laws(x)
        fs.op.texture_laws(x)
    messages = [str(w.message) for w in caught if w.category is FutureWarning]
    assert len(messages) == 4
    for old, keep in (("guided_filter", "bilateral_filter"), ("phase_deg", "fft_phase_display"),
                      ("coherence_enhancing_diff", "anisotropic_diffusion")):
        assert sum(old in msg and keep in msg and "2.0.0" in msg for msg in messages) == 1
    assert sum("texture_laws" in msg and "no verified name" in msg for msg in messages) == 1

    cat = Catalog.load()
    hit = cat.search("binary_threshold", limit=1)["ops"][0]
    assert hit["name"] == "otsu" and "also known as" in hit["alias_note"]
    assert "fullseye.apply" in fs.search_ops("fast_threshold", k=1)["ops"][0]["next_call"]
    assert op_cards(["band_threshold"])["cards"][0]["name"] == "band_threshold"
    assert fs.search_ops("fill_holes", k=1, dim="3d")["ops"][0]["name"] == "fill_holes"
    groups = search_grouped("binary_threshold", current_sort="image", k=1, lang="en")
    hit = groups["applicable"][0]
    assert hit["name"] == "otsu" and "also known as" in hit["alias_note"]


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


@pytest.mark.parametrize("old,keep", [
    ("gauss_image", "gauss_filter"),
    ("auto_threshold", "otsu"),
    ("eliminate_min_max", "median_image"),
    ("median_separate", "median_image"),
    ("median_weighted", "median_image"),
    ("simulate_defocus", "mean_image"),
    ("gray_opening", "gray_opening_rect"),
    ("gray_closing", "gray_closing_rect"),
])
def test_accel_batch_aliases_preserve_borders(old, keep, monkeypatch):
    import accel
    from test_operator_alias_parity import pictures

    if not accel._HAS_TORCH:
        pytest.skip("Torch unavailable")
    monkeypatch.setattr(names, "_WARNED", set())
    x = pictures()["gray"]
    np.testing.assert_array_equal(accel.run_batch(old, [x], .23, .78),
                                  accel.run_batch(keep, [x], .23, .78))


def test_program_typo_suggests_the_kept_spelling():
    from studio import parse_hdev_program

    stages, errors = parse_hdev_program("auto_thresholdq (.23, .78)", {"otsu", "threshold"})
    assert not stages and "otsu" in errors[0]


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
        if old == "gen_gabor":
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
    for document, suffix in ((doc, ".ipynb"), (graph, ".json")):
        source = json.dumps(document).encode()
        after, review = upgrade.rewrite(source, suffix, names.routes())
        assert after == source and review


def test_meijering_help_and_connection_discovery(capsys):
    from fullseye.mcp.catalog import Catalog
    from imgevolve import cmd_has
    from types import SimpleNamespace

    assert cmd_has(SimpleNamespace(op="sk_meijering")) == 0
    help_text = capsys.readouterr().out
    assert "apply meijering" in help_text and "apply lines_gauss" not in help_text
    assert any(row["name"] == "blob_label" for row in fs.list_ops(search="connection", include_ledger=True))
    assert Catalog.load().search("connection", limit=1)["ops"][0]["name"] == "blob_label"


def test_upgrade_restores_after_failed_post_write_compile(tmp_path, capsys, monkeypatch):
    script = tmp_path / "script.py"
    original = b"import fullseye\nfullseye.apply(x, 'auto_threshold')\n"
    script.write_bytes(original)

    def verify(source, filename, mode):
        if filename == str(script):
            assert b"'otsu'" in script.read_bytes()
            raise SyntaxError("Post-write compile failed")
        return compile(source, filename, mode)

    monkeypatch.setattr(upgrade, "compile", verify, raising=False)
    assert upgrade.main([str(script), "--write"]) == 1
    assert script.read_bytes() == original
    assert "Post-write compile failed" in capsys.readouterr().out


def test_python_studio_binds_both_spellings():
    from studio_program import run_program

    x = np.arange(24, dtype=float).reshape(4, 6) / 23
    expected = np.asarray(fs.apply(x, "otsu", on_error="raise"))
    for program in ("out = auto_threshold(img)", "out = otsu(img)", "out = op('AUTO-THRESHOLD', img)"):
        result = run_program(program, x, syntax="python")
        assert result.ok, result.errors
        np.testing.assert_array_equal(result.output, expected)
