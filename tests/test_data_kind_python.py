"""Python data-kind compatibility and 1.3 files / Python のデータ種名と旧ファイルの互換性。"""

import copy
import dataclasses
import inspect
import json
import pickle
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import _data_kind
import algo
import fslib
import fullseye as fs
import fullseye_view as view
import fullseye_view3d as view3d
import fullseye_view_kinds as view_kinds
import imgops_nary
import opassist
import ops
import ops3d
from engine import pipeline_interface
from fullseye import jsonio, opsearch, recipebook, recipesearch
from fullseye.c_api_bridge import find_ops as c_find_ops
from fullseye.mcp import server
from fullseye.mcp.catalog import Catalog, Entry, Variant
from fullseye.mcp.handles import HandleStore


@pytest.fixture(autouse=True)
def fresh_warnings(monkeypatch):
    monkeypatch.setattr(_data_kind, "_seen", set())


def _aliases(run, pairs, expected):
    """Compare all spellings and reject each conflict / 各旧名と新名を照合し、衝突を断る。"""
    old = {legacy: value for legacy, _, value, _ in pairs}
    new = {preferred: value for _, preferred, value, _ in pairs}
    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always", DeprecationWarning)
        assert run(**new) == expected
        assert not [w for w in recorded if "is deprecated. Use" in str(w.message)]
        assert run(**old) == expected
        assert run(**old, **new) == expected
        for legacy, preferred, _, other in pairs:
            with pytest.raises(ValueError, match=f"conflicting values.*{legacy}.*{preferred}"):
                run(**{**old, **new, legacy: other})
    messages = [str(w.message) for w in recorded if "is deprecated. Use" in str(w.message)]
    assert len(messages) == len(pairs)
    for legacy, preferred, _, _ in pairs:
        assert f"{legacy!r} is deprecated. Use {preferred!r}." in messages


_SCALAR = [("sort", "data_kind", "scalar", "region")]
_IO = [("in_sort", "in_kind", "image", "points"), ("out_sort", "out_kind", "region", "image")]
_ROUTE = [("start_sort", "start_kind", "image", "volume"), ("goal_sort", "goal_kind", "region", "color")]


@pytest.mark.parametrize("name", ["to_jsonable", "to_json", "save_json", "to_markdown", "json_block"])
def test_signed_typed_value_keywords(name, tmp_path):
    fn = getattr(fs, name)
    path = tmp_path / "value.json"
    def run(**kwargs):
        if name == "to_markdown":
            return fn(-3.5, **kwargs)
        if name == "save_json":
            assert fn(-3.5, path=path, **kwargs) == path
            result = fs.load_json(path)
            assert json.loads(path.read_text(encoding="utf-8"))["fullseye_sort"] == "scalar"
            return result
        result = fn(-3.5, **kwargs)
        if name == "json_block":
            return fs.extract_json(result)[0]
        return fs.from_json(result) if name == "to_json" else fs.from_jsonable(result)
    _aliases(run, _SCALAR, "`-3.5`" if name == "to_markdown" else (-3.5, "scalar"))


def test_positional_slots_and_omission(tmp_path):
    path = tmp_path / "value.json"
    assert fs.save_json(-3.5, "scalar", path) == path
    assert fs.from_json(fs.to_json(-3.5, "scalar", True, 1)) == (-3.5, "scalar")
    assert fs.from_json(fs.to_json(-3.5, "scalar", data_kind="scalar")) == (-3.5, "scalar")
    with pytest.raises(ValueError, match="conflicting values"):
        fs.to_json(-3.5, "scalar", data_kind="feature")
    with pytest.raises(TypeError, match="data_kind"):
        fs.to_json(-3.5)
    with pytest.raises(ValueError, match="conflicting values"):
        fs.list_ops(data_kind=None, sort="image")


def test_envelope_tags_and_application_keys():
    value = {"sort": [-3, 5], "out_sort": "my column"}
    old = fs.to_jsonable(value, "table")
    new = {k: v for k, v in old.items() if k != "fullseye_sort"}
    new["fullseye_data_kind"] = "table"
    for env in (old, new, old | new):
        assert fs.is_envelope(env) and fs.is_envelope(json.dumps(env))
        assert fs.from_jsonable(env) == (value, "table")
        assert fs.extract_json("```json\n" + json.dumps(env) + "\n```") == [(value, "table")]
    with pytest.raises(ValueError, match="conflicting values"):
        fs.from_jsonable(old | dict(new, fullseye_data_kind="scalar"))


@pytest.fixture
def images(tmp_path):
    good, bad = tmp_path / "ok.pgm", tmp_path / "ng.pgm"
    good.write_bytes(b"P5\n2 2\n255\n" + bytes([255, 0, 0, 255]))
    bad.write_bytes(b"P5\n2 2\n255\n" + bytes([0, 0, 0, 255]))
    return good, bad


def test_read_image_keywords(images):
    good, _ = images
    _aliases(lambda **kw: fs.read_image(good, **kw).tolist(), [("sort", "data_kind", "region", "color")],
             [[1.0, 0.0], [0.0, 1.0]])
    np.testing.assert_array_equal(fs.read_image(good, "region"), [[1., 0.], [0., 1.]])


@pytest.mark.parametrize("fixture", [False, True])
def test_inspection_keywords(images, fixture):
    good, bad = images
    def measure(region):
        return {"bright": float(region.sum())}
    spec = {"bright": {"min": 2.0}}
    def run(**kw):
        if fixture:
            return fs.inspection_fixture([good], [bad], measure=measure, spec=spec, **kw)["confusion"]
        result = fs.inspect_batch([good, bad], measure=measure, spec=spec, **kw)
        return [(row["measurements"]["bright"], row["verdict"]["status"]) for row in result["rows"]]
    expected = {"good": {"ok": 1, "ng": 0, "error": 0}, "bad": {"ok": 0, "ng": 1, "error": 0}} if fixture else [
        (2.0, "ok"), (1.0, "ng")]
    _aliases(run, [("sort", "data_kind", "region", "color")], expected)


def test_list_ops_keywords_and_registry_rows():
    def row(**kw):
        return next(r for r in fs.list_ops(search="otsu", **kw) if r["name"] == "otsu")
    canonical = row(data_kind="image")
    assert canonical["in_kind"] == canonical["in_sort"] == "image"
    assert canonical["out_kind"] == canonical["out_sort"] == "region"
    _aliases(row, [("sort", "data_kind", "image", "region")], canonical)
    rows = {r["name"]: r for r in fs.list_ops(include_algo=True, include_ledger=True)}
    assert rows["add_image"]["in_kinds"] == rows["add_image"]["in_sorts"] == ["image", "image"]
    assert rows["quicksort"]["in_kind"] == rows["quicksort"]["out_kind"] == "seq"
    assert any(r["tier"] == "ledger" and r["in_kinds"] == r["in_sorts"] for r in rows.values())


@pytest.mark.parametrize("fn", [fs.op_producers, fs.op_consumers])
def test_discovery_type_argument(fn):
    expected = fn("normalmap")
    assert expected
    _aliases(fn, [("sort", "data_kind", "normalmap", "image")], expected)


def test_discovery_path_slots():
    expected = fs.op_path("normalmap", "rgbimage", 1)
    assert ["finish_shade"] in expected
    _aliases(lambda **kw: fs.op_path(max_len=1, **kw),
             [("from_sort", "from_kind", "normalmap", "points"), ("to_sort", "to_kind", "rgbimage", "region")], expected)


@pytest.mark.parametrize("name", ["search_ops", "find_recipes", "plan_chain", "required_inputs", "pattern_skeleton",
                                  "data_kind_guide", "mcp_unavailable", "validate_pipeline"])
def test_search_and_planning_keywords(name):
    if name == "search_ops":
        run = lambda **kw: fs.search_ops("otsu", 1, **kw)["ops"][0]["name"]
        pairs, expected = _IO, "otsu"
    elif name == "find_recipes":
        index = {"recipes": [{"input_sort": "image", "output_sort": "region", "name": "edge_recipe",
                              "index_text": {"en": "edges"}}]}
        run = lambda **kw: recipesearch.find_recipes("edges", index=index, **kw)[0]["name"]
        pairs, expected = _IO, "edge_recipe"
    elif name == "plan_chain":
        run = lambda **kw: opsearch.plan_chain("otsu", max_depth=1, **kw)["found"]
        pairs, expected = _ROUTE, True
    elif name == "required_inputs":
        run = lambda **kw: opsearch.required_inputs(max_depth=0, **kw)["solutions"][0]["path"]
        pairs, expected = [("goal_sort", "goal_kind", "image", "region")], ["acquire:image"]
    elif name == "pattern_skeleton":
        run = lambda **kw: tuple(opsearch.pattern_skeleton("threshold", **kw)[k] for k in ("start_sort", "goal_sort"))
        pairs, expected = _ROUTE, ("image", "region")
    elif name == "data_kind_guide":
        run = lambda **kw: opsearch.data_kind_guide(**kw)["sort"]["sort"]
        pairs, expected = [("sort", "data_kind", "image", "region")], "image"
    elif name == "mcp_unavailable":
        run = lambda **kw: opsearch.mcp_unavailable("identity", **kw)
        pairs, expected = _IO, None
    else:
        run = lambda **kw: server.validate_pipeline([{"op": "otsu"}], cat=Catalog({}, ["image", "region"]), **kw)["out_sort"]
        pairs, expected = [_ROUTE[0]], "region"
    _aliases(run, pairs, expected)


def test_catalog_and_handle_keywords(tmp_path):
    cat = Catalog({}, data_kinds=["image", "region"])
    e = cat.entries["otsu"] = Entry("otsu")
    e.add_variant(source="ledger", in_kind="image", out_kind="region")
    assert cat.search(in_kind="image", out_kind="region")["ops"][0]["name"] == "otsu"
    _aliases(lambda **kw: cat.search(**kw)["ops"][0]["name"], _IO, "otsu")
    _data_kind._seen.clear()
    _aliases(lambda **kw: e.variant(**kw).key(), _IO, ("image", "region"))
    _data_kind._seen.clear()
    _aliases(lambda **kw: cat.help("otsu", **kw)["in_sort"], _IO, "image")
    store = HandleStore(roots=[], thumb_dir=tmp_path)
    data = np.array([[0., 1.]])
    first = store.put(data, data_kind="image", provenance=[])
    _aliases(lambda **kw: store.put(data, provenance=[], **kw)["handle"],
             [("sort", "data_kind", "image", "region")], first["handle"])
    np.testing.assert_array_equal(store.get(first["handle"])[1], data)


@pytest.mark.parametrize("name", ["stage", "registry", "nary", "algo", "variant"])
def test_constructor_keywords_and_legacy_storage(name):
    fn = np.abs
    if name == "stage":
        make = lambda **kw: ops.Stage("abs_image", 0.5, 0.5, **kw)
        pairs = [("sort", "data_kind", "image", "region")]
    elif name == "registry":
        make = lambda **kw: ops.Op("abs_image", "arith", "", fn=fn, **kw)
        pairs = _IO
    elif name == "nary":
        make = lambda **kw: imgops_nary.NaryOp("add_image", "", 2, fn=fn, **kw)
        pairs = [("in_sorts", "in_kinds", ("image", "image"), ("image", "region")), _IO[1]]
    elif name == "algo":
        rest = {key: value for key, value in vars(algo.ALGO_REGISTRY[0]).items() if key not in {"in_sort", "out_sort"}}
        make = lambda **kw: algo.AlgoOp(**rest, **kw)
        pairs = [("in_sort", "in_kind", "seq", "scalar"), ("out_sort", "out_kind", "seq", "scalar")]
    else:
        make, pairs = Variant, _IO
    truth = tuple(item[2] for item in pairs)
    _aliases(lambda **kw: tuple(getattr(make(**kw), new) for _, new, _, _ in pairs), pairs, truth)
    obj = make(**{new: val for _, new, val, _ in pairs})
    assert tuple(vars(obj)[old] for old, _, _, _ in pairs) == truth
    assert tuple(getattr(obj, old) for old, _, _, _ in pairs) == truth


@pytest.mark.parametrize("make,field,kind", [
    (lambda: ops.Stage("otsu", .5, .5, "image"), "sort", "image"),
    (lambda: ops.Stage("otsu", .5, .5, data_kind="image"), "sort", "image"),
    (lambda: Variant(in_kind="image", out_kind="region"), "out_sort", "region"),
    (lambda: Entry("otsu", out_kind="region"), "out_sort", "region"),
    (lambda: fs.find_op("otsu"), "out_sort", "region"),
    (lambda: next(op for op in imgops_nary.build_nary() if op.name == "add_image"), "out_sort", "image"),
    (lambda: algo.ALGO_REGISTRY[0], "out_sort", "seq"),
])
def test_dataclass_operations_do_not_emit_legacy_notices(make, field, kind):
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        obj = make()
        assert dataclasses.asdict(obj)[field] == kind
        assert dataclasses.replace(obj) == obj
        assert copy.copy(obj) == copy.deepcopy(obj) == obj
        assert pickle.loads(pickle.dumps(obj)) == obj
        assert f"{field}={kind!r}" in repr(obj)


def test_dataclass_subclass_redeclared_port_defaults():
    @dataclasses.dataclass
    class CustomVariant(Variant):
        in_sort: str | None
        out_sort: str | None = "table"

    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        variant = CustomVariant()
        assert variant.key() == (None, "table")
        assert dataclasses.replace(variant, in_sort="points").key() == ("points", "table")


def test_pipeline_interface_honors_legacy_method_overrides():
    class CustomEngine(fs.FullseyeEngine):
        def input_sort(self):
            return "region"

        def output_sort(self):
            return "table"

    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        pipe = CustomEngine.from_ops("abs_image")
        assert pipeline_interface(pipe) == {
            "inputs": [{"name": "image", "sort": "region"}],
            "outputs": [{"name": "result", "sort": "table"}],
        }


def test_stage_signature_binds_the_preferred_keyword():
    bound = inspect.signature(ops.Stage).bind("otsu", .5, .5, data_kind="image")
    assert ops.Stage(*bound.args, **bound.kwargs).data_kind == "image"
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        stage = ops.Stage("otsu", .5, .5, data_kind="image")
        update = dataclasses.replace(stage, op="abs_image")
        assert update.op == "abs_image" and update.data_kind == "image"
        with pytest.raises(DeprecationWarning, match="data_kind"):
            ops.Stage("otsu", .5, .5, sort="image")


def test_deprecated_callable_constant_and_value_names():
    pairs = [(fs.op_sorts, fs.op_data_kinds), (opassist.known_sorts, opassist.known_data_kinds),
             (opsearch.known_sorts, opsearch.known_data_kinds), (opsearch.sort_aliases, opsearch.data_kind_aliases),
             (lambda: opsearch.normalize_sort("image"), lambda: opsearch.normalize_data_kind("image")),
             (lambda: recipebook.norm_sort("image"), lambda: recipebook.normalize_data_kind("image")),
             (lambda: fslib.sort_of(fslib.Scalar.of(-2)), lambda: fslib.data_kind_of(fslib.Scalar.of(-2))),
             (lambda: opsearch.sort_guide("region"), lambda: opsearch.data_kind_guide("region")),
             (lambda: opsearch.describe("sort", "image"), lambda: opsearch.describe("data_kind", "image"))]
    for old, new in pairs:
        _data_kind._seen.clear()
        with pytest.warns(DeprecationWarning, match="is deprecated"):
            assert old() == new()
    with pytest.warns(DeprecationWarning, match="JSON_DATA_KINDS"):
        assert fs.JSON_SORTS is jsonio.JSON_SORTS is fs.JSON_DATA_KINDS
    with pytest.warns(DeprecationWarning, match="DATA_KINDS"):
        assert fslib.SORTS is fslib.DATA_KINDS
    values = [fslib.FImage(np.zeros((2, 2))), fslib.Region(np.zeros((2, 2), dtype=bool)),
              fslib.Seq.of([-3, 5]), fslib.Scalar.of(-3.5)]
    assert [v.sort for v in values] == [v.data_kind for v in values] == ["image", "region", "seq", "scalar"]
    assert float(values[-1]) == -3.5


def test_viewer_aliases_without_display(monkeypatch):
    points = np.array([[-1., 0., 1.], [2., 3., 4.], [0., 1., 2.]])
    monkeypatch.setattr(view, "why_not", lambda: "display disabled for test")
    for run, expected in ((lambda **kw: fs.show(points, **kw)["shown"], False),
                          (lambda **kw: view.pack(points, **kw)["kind"], "3d"),
                          (lambda **kw: view3d.pack(points, **kw)["kind"], "3d"),
                          (lambda **kw: view3d.wanted(points, **kw), "points"),
                          (lambda **kw: view.picture_rank(points, **kw), 2)):
        _data_kind._seen.clear()
        _aliases(run, [("sort", "data_kind", "points", "region")], expected)
    monkeypatch.setattr(view, "window_data", lambda *args, **kw: (np.ones((2, 2)), {}))
    _data_kind._seen.clear()
    _aliases(lambda **kw: view.window_image("test", **kw)[0].tolist(),
             [("sort", "data_kind", "region", "color")], [[1.0, 1.0], [1.0, 1.0]])


def test_viewer_pack_callback_can_still_declare_sort(monkeypatch):
    def pack(value, kind=None, sort=None, labels=False, append=False, title=""):
        return {"kind": kind, "meta": {"value": value, "type": sort}, "arrays": []}
    monkeypatch.setitem(view_kinds.KINDS, "test_view", view_kinds.Kind("test_view_data", "test_pane"))
    monkeypatch.setitem(sys.modules, "test_view_data", SimpleNamespace(pack=pack))
    assert view_kinds.pack(-2.0, kind="test_view", data_kind="scalar")["meta"] == {"value": -2.0, "type": "scalar"}


@pytest.mark.parametrize("method", ["add", "now"])
def test_viewer_step_helpers_keep_type_hints(method, monkeypatch):
    shown = []
    def capture(self, value, text, options):
        shown.append((value.tolist(), options["data_kind"]))
    monkeypatch.setattr(view.Steps, "_show", capture)
    points = np.array([[-1., 0., 1.], [2., 3., 4.]])
    def run(**kw):
        step = view.Steps("steps" if method == "add" else "result")
        getattr(step, method)(points, "stage", **kw)
        return shown[-1]
    _aliases(run, [("sort", "data_kind", "points", "region")], (points.tolist(), "points"))


def test_studio_program_runs_existing_python_keyword(tmp_path):
    from studio_program import run_program

    path = tmp_path / "measurement.py"
    image = np.zeros((2, 2))
    code = "import fullseye\nanswer = fullseye.to_jsonable(-3.5, %s)\n"
    for keywords in ('sort="scalar"', 'data_kind="scalar"', 'sort="scalar", data_kind="scalar"'):
        path.write_text(code % keywords, encoding="utf-8")
        result = run_program(path.read_text(encoding="utf-8"), image, filename=str(path), syntax="python")
        assert result.ok, result.errors
        assert fs.from_jsonable(result.namespace["answer"]) == (-3.5, "scalar")
    path.write_text(code % 'sort="scalar", data_kind="region"', encoding="utf-8")
    result = run_program(path.read_text(encoding="utf-8"), image, filename=str(path), syntax="python")
    assert not result.ok and any("conflicting values" in str(error) for error in result.errors)


def test_legacy_pipeline_and_graph_load_with_signed_input(tmp_path):
    # Files emitted by the 1.3.11 serializers at db576828e4 / 同版の書き出しで作った保存例。
    files = Path(__file__).with_name("data") / "data_kind_1_3"
    signed = np.array([[-0.75, 0.25], [-0.5, 0.0]])
    assert json.loads((files / "pipeline.json").read_text(encoding="utf-8"))["created_by"] == "fullseye 1.3.11"
    pipe = fs.load_pipeline(files / "pipeline.json")
    assert pipe.op_names() == ["abs_image", "identity"]
    with pytest.warns(DeprecationWarning, match="input_kind"):
        assert pipe.input_sort() == pipe.input_kind() == "image"
    with pytest.warns(DeprecationWarning, match="output_kind"):
        assert pipe.output_sort() == pipe.output_kind() == "image"
    assert pipe.describe()[0]["in_kind"] == pipe.describe()[0]["in_sort"] == "image"
    np.testing.assert_array_equal(pipe(signed), [[0.75, 0.25], [0.5, 0.]])
    path = tmp_path / "saved.json"
    pipe.save(path)
    assert json.loads(path.read_text(encoding="utf-8"))["stages"] == pipe.to_dict()["stages"]
    definition = json.loads((files / "graph.json").read_text(encoding="utf-8"))
    graph = fs.FullseyeGraph.from_dict(definition)
    assert graph.to_dict() == definition
    results = graph.run(signed)
    np.testing.assert_array_equal(results["copy"], [[0.75, 0.25], [0.5, 0.]])
    np.testing.assert_array_equal(results["difference"], np.zeros((2, 2)))


def test_3d_and_c_discovery_projections():
    key = "voxel_grid_downsample"
    info = ops3d.info(key)
    assert info["in_kind"] == info["in"] and info["out_kind"] == info["out"] == "points"
    assert "in_kind" not in ops3d.OPS3D[key]
    legacy = json.loads(c_find_ops('{"query":"otsu","limit":1}'))
    newer = json.loads(c_find_ops('{"query":"otsu","limit":1,"data_kind_keys":true}'))
    assert "in_kind" not in legacy["ops"][0]
    assert newer["ops"][0]["out_kind"] == legacy["ops"][0]["out_sort"] == "region"


def test_a_note_is_shown_as_it_is_written(monkeypatch, tmp_path):
    """Studio・MCP・生成物は説明の文を書き換えない: 並べ替えの sort・例のコード・リンク先はそのまま。"""
    from fullseye.mcp import catalog
    body = '# x\n\ntable sort by age\n\n```python\nprint("table sort")\n```\n\n[file](table sort.csv)\n'
    assert not hasattr(_data_kind, "_data_kind_prose")
    note = tmp_path / "gaussian.md"
    note.write_text(body, encoding="utf-8")
    monkeypatch.setattr(catalog, "ROOT", str(tmp_path))
    found = catalog.Catalog.load(with_facade=False)
    entry = next(e for e in found.entries.values() if len(e.variants) == 1)
    entry.note_paths = entry.variants[0].note_paths = [str(note)]
    assert found.help(entry.name)["body"] == body


def test_the_descriptions_of_the_operators_say_data_kind():
    """7 言語の説明に、データ種の意味の「sort」が残っていない(並べ替えの sort と引数名は別)。"""
    import os
    import re
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(root, "tools"))
    try:
        import opdocs
    finally:
        sys.path.pop(0)
    records = opdocs._records()[0]
    kinds = "|".join(sorted({re.escape(str(r[k])) for r in records for k in ("in", "out") if r.get(k) and str(r[k]).isidentifier()} | {
        "image", "region", "feature", "match", "table", "points", "mesh", "qimage", "rgbimage", "matrix", "keypoints", "measurement"},
        key=len, reverse=True))
    old = re.compile(r"(?:``(?:%s)``|\b(?:image|feature|region|data|declared|input|output))[ -][Ss]orts?(?![A-Za-z_])|"
                     r"[Ss]ort ``(?:%s)``|``(?:%s)`` ?ソート" % (kinds, kinds, kinds))
    texts = [(r["name"], "source", r.get("doc") or "") for r in records]
    for table in (opdocs.summary_i18n(), opdocs.rest_i18n()):
        texts += [(key, lang, text) for key, entry in table.items() for lang, text in entry.items() if isinstance(text, str)]
    assert len(texts) > 10000
    left = [(name, lang, old.search(text)[0]) for name, lang, text in texts if old.search(text)]
    assert not left, left[:10]


def test_a_method_set_on_one_engine_is_used():
    """1 つのエンジンに直接置いた ``input_sort`` / ``output_sort`` も尊重する。"""
    from engine import FullseyeEngine, pipeline_interface
    e = FullseyeEngine.from_ops("abs_image")
    assert pipeline_interface(e)["inputs"][0]["sort"] == "image"
    e.input_sort = lambda: "region"
    e.output_sort = lambda: "feature"
    found = pipeline_interface(e)
    assert (found["inputs"][0]["sort"], found["outputs"][0]["sort"]) == ("region", "feature")


def test_a_callback_of_the_viewer_is_inspected_once(monkeypatch):
    """値を見せるたびに関数を調べない。古い ``sort=`` の拡張にも渡る。"""
    import fullseye_view_kinds as kinds
    seen = []
    real = kinds.signature
    monkeypatch.setattr(kinds, "signature", lambda fn: seen.append(fn) or real(fn))
    kinds._data_kind_word.cache_clear()
    value = np.zeros((3, 3))
    for _ in range(4):
        kinds.pack(value)
    assert seen and len(seen) == len(set(seen))
    assert kinds._data_kind_word(lambda value, kind=None, sort=None: None) == "sort"
    assert kinds._data_kind_word(lambda value, kind=None, data_kind=None: None) == "data_kind"
