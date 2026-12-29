"""CLI and MCP data kinds at the wire boundary / CLI と MCP のデータ種名の互換性。"""

import io
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

import _data_kind
import algo
import fullseye
import fullseye_view
import imgevolve
from fullseye import rag_setup
from fullseye.mcp import server
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.handles import HandleStore


@pytest.fixture(autouse=True)
def fresh_warnings(monkeypatch):
    monkeypatch.setattr(_data_kind, "_seen", set())
    monkeypatch.setenv("FULLSEYE_NO_SHORTCUTS", "1")
    monkeypatch.setenv("FULLSEYE_MCP_PROFILE", "full")
    monkeypatch.setenv("FULLSEYE_SHOW", "0")


def _cli(entry, args, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", [entry.__module__, *args])
    try:
        code = entry()
    except SystemExit as exc:
        code = exc.code
    out, stderr = capsys.readouterr()
    return code, out, stderr


@pytest.mark.parametrize("entry,args,old,new,kind,other", [
    (imgevolve.main, ("ops", "--search", "otsu"), "--sort", "--data-kind", "image", "region"),
    (rag_setup.main, ("search", "otsu", "--json", "-k", "1"), "--in-sort", "--in-kind", "image", "region"),
    (rag_setup.main, ("search", "otsu", "--json", "-k", "1"), "--out-sort", "--out-kind", "region", "image"),
])
def test_type_flags_keep_stdout_and_refuse_conflicts(entry, args, old, new, kind, other, monkeypatch, capsys):
    call = lambda *suffix: _cli(entry, [*args, *suffix], monkeypatch, capsys)
    code, expected, stderr = call(new, kind)
    assert code == 0 and "otsu" in expected and not stderr
    if "--json" in args:
        assert json.loads(expected)["ops"][0]["name"] == "otsu"
    assert call(old, kind) == (0, expected, f"{old!r} is deprecated. Use {new!r}.\n")
    assert call(new, kind, old, kind) == (0, expected, "")
    code, stdout, error = call(old, other, new, kind)
    assert code == 2 and not stdout and "conflicting values" in error and old in error and new in error
    code, help_text, error = _cli(entry, [args[0], "--help"], monkeypatch, capsys)
    assert code == 0 and new in help_text and not error


def test_ordering_flags_and_algorithms_keep_their_meaning(monkeypatch, capsys):
    parser = imgevolve._argument_parser("index")
    assert parser.parse_args(["objects", "labels.png", "--sort=-area"]).sort == "-area"
    assert fullseye_view.show_parser().parse_args(["labels.png", "--sort", "area:desc"]).sort == "area:desc"
    assert algo.run_algo("quicksort", [3, -4, 1]) == [-4, 1, 3]
    prefix = ("search", "otsu", "--json", "-k", "1")
    current = _cli(rag_setup.main, (*prefix, "--in-kind", "image", "--out-kind", "region"), monkeypatch, capsys)
    assert current[0] == 0
    for in_flag, out_flag in (("--i", "--o"), ("--in", "--out"), ("--in-", "--out-")):
        old = _cli(rag_setup.main, (*prefix, in_flag, "image", out_flag, "region"), monkeypatch, capsys)
        assert old[:2] == current[:2]


def test_cli_and_guides_explain_data_kinds(monkeypatch, capsys):
    from fullseye.first_run import DATA_KIND_HELP, guide

    code, help_text, stderr = _cli(imgevolve.main, ["ops", "--help"], monkeypatch, capsys)
    assert code == 0 and not stderr
    assert DATA_KIND_HELP.en in " ".join(help_text.split())
    package = Path(fullseye.__file__).parent
    readme = (package.parent / "README.md").read_text(encoding="utf-8")
    assert DATA_KIND_HELP.en in " ".join(readme.replace("**", "").split())
    llms = (package / "llms.txt").read_text(encoding="utf-8")
    assert llms == guide("en", for_llm=True)
    assert DATA_KIND_HELP.en in llms and "start_kind" in llms and "start_sort" not in llms
    skill = (package / "skill_template" / "SKILL.md").read_text(encoding="utf-8")
    assert 'list_ops(data_kind="region"' in skill and "type (sort)" not in skill


@pytest.mark.parametrize("lang", ["ja", "en", "de", "hi", "ko", "zh", "tw"])
def test_studio_operator_help_uses_data_kind_wording(lang):
    import studio

    html = studio.op_help_html("quat_color_filter", lang, dim="quat")
    for kind in ("rgbimage", "qimage"):
        assert f"{kind}</code> data kind" in html
        assert f"{kind}</code> sort" not in html


def test_index_keeps_its_default_shape(tmp_path):
    entry = Path(imgevolve.__file__).resolve()
    command = [sys.executable, str(entry), "index"]
    options = dict(cwd=entry.parent, capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    legacy_file = tmp_path / "index.json"
    subprocess.run([*command, "--out", str(legacy_file)], **options)
    legacy = json.loads(legacy_file.read_text(encoding="utf-8"))
    reply = subprocess.run([*command, "--data-kind-keys"], **options)
    assert not reply.stderr
    current = json.loads(reply.stdout)
    assert current.pop("data_kinds") == legacy["sorts"]
    rows = current["ops"]
    assert rows and all(row.pop("in_kind") == row["in_sort"] for row in rows)
    assert all(row.pop("out_kind") == row["out_sort"] for row in rows)
    assert any("in_kinds" in row for row in rows)
    for row in rows:
        if "in_sorts" in row:
            assert row.pop("in_kinds") == row["in_sorts"]
    assert current == legacy


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load()


def _request(name, arguments, *, modern=False, all_keys=False, request_id=1):
    params = {"name": "fullseye_" + name, "arguments": arguments}
    if modern:
        params["_meta"] = {server.PROTOCOL_VERSION_META: server.MODERN_VERSIONS[0], server.CLIENT_CAPABILITIES_META: {}}
    if all_keys:
        params.setdefault("_meta", {})[server.DATA_KIND_KEYS_META] = True
    return {"jsonrpc": "2.0", "method": "tools/call", "id": request_id, "params": params}


def _notices(reply):
    return reply.get("result", reply).get("_meta", {}).get("fullseye", {}).get("deprecations", [])


_PORTS = [("in_sort", "in_kind", "image", "region"), ("out_sort", "out_kind", "region", "image")]
_START = ("start_sort", "start_kind", "image", "region")


@pytest.mark.parametrize("tool,args,fields", [
    ("search_ops", {"query": "otsu", "limit": 1}, _PORTS),
    ("find_ops", {"query": "otsu", "limit": 1}, _PORTS),
    ("suggest_pipeline", {"query": "otsu"}, [_START, ("goal_sort", "goal_kind", "region", "image")]),
    ("validate_pipeline", {"stages": [{"op": "otsu"}]}, [_START]),
    ("load_stack", {}, [("sort", "data_kind", "images", "polsweep")]),
])
def test_each_mcp_typed_slot_keeps_results_and_accepts_equal_duplicates(catalog, tmp_path, tool, args, fields):
    args = dict(args)
    if tool == "load_stack":
        files = [tmp_path / (str(i) + ".npy") for i in range(2)]
        for i, path in enumerate(files):
            np.save(path, np.full((3, 4), i, dtype=np.float64))
        args["paths"] = [str(path) for path in files]
    legacy = {old: value for old, _, value, _ in fields}
    current = {new: value for _, new, value, _ in fields}
    def call(arguments, **meta):
        store = HandleStore(roots=[tmp_path], thumb_dir=tmp_path)
        return server.dispatch(_request(tool, args | arguments, **meta), catalog, store)
    old = call(legacy)
    assert {notice["old"] for notice in _notices(old)} == legacy.keys()
    assert all(notice["code"] == "deprecated_data_kind_name" for notice in _notices(old))
    assert "deprecations" not in old["result"]["structuredContent"]
    assert "deprecated" not in old["result"]["content"][0]["text"]
    new = call(current)
    assert not _notices(new)
    body = new["result"]["structuredContent"]
    assert call(legacy | current)["result"]["structuredContent"] == body
    assert not _notices(call(legacy))
    assert call(legacy, all_keys=True)["result"]["structuredContent"] == body
    assert all(new not in old["result"]["structuredContent"] for _, new, _, _ in fields)
    if tool in {"search_ops", "find_ops"}:
        assert body["ops"][0]["name"] == "otsu" and body["ops"][0]["out_kind"] == "region"
    elif tool in {"suggest_pipeline", "validate_pipeline"}:
        checked = body.get("validation", body)
        assert checked["valid"] and checked["out_kind"] == checked["out_sort"] == "region"
        assert checked["stages"][0]["in_kinds"] == ["image"]
    else:
        assert body["data_kind"] == body["sort"] == "seq<image>"
        assert body["shape"] == [2, 3, 4] and body["handle"] == old["result"]["structuredContent"]["handle"]
    for old_key, new_key, _, other in fields:
        refused = call(legacy | current | {old_key: other})
        assert refused["error"]["code"] == -32602 and not _notices(refused)
        assert old_key in refused["error"]["message"] and new_key in refused["error"]["message"]


def test_advertised_schemas_and_describe_enum(catalog, tmp_path):
    tools = {row["name"]: row["inputSchema"] for row in server.handle_tools_list({"profile": "full"})["tools"]}
    minimal = {row["name"]: row["inputSchema"] for row in server.handle_tools_list({"profile": "minimal"})["tools"]}
    assert set(tools["fullseye_describe"]["properties"]["kind"]["enum"]) == {"sort", "data_kind", "op", "family"}
    assert set(minimal["fullseye_describe"]["properties"]["kind"]["enum"]) == {"data_kind", "op", "family"}
    stack = tools["fullseye_load_stack"]
    assert stack["properties"]["sort"]["deprecated"] is True
    assert stack["required"] == ["paths"]
    assert stack["allOf"] == [{"anyOf": [{"required": ["data_kind"]}, {"required": ["sort"]}]}]
    assert "sort" not in minimal["fullseye_load_stack"]["properties"]
    store = HandleStore(roots=[], thumb_dir=tmp_path)
    old = server.dispatch(_request("describe", {"kind": "sort", "name": "region"}, all_keys=True), catalog, store)
    new = server.dispatch(_request("describe", {"kind": "data_kind", "name": "region"}), catalog, store)
    assert [notice["old"] for notice in _notices(old)] == ["sort"]
    assert new["result"]["structuredContent"] == old["result"]["structuredContent"]
    assert new["result"]["structuredContent"]["description"]["data_kind"]["data_kind"] == "region"


@pytest.mark.parametrize("modern", [False, True])
@pytest.mark.parametrize("preferred", [False, True])
def test_suggested_pipeline_matches_both_advertised_validation_schemas(
    catalog, tmp_path, monkeypatch, modern, preferred
):
    store = HandleStore(roots=[], thumb_dir=tmp_path)
    args = {"query": "otsu"}
    args.update({"start_kind": "image", "goal_kind": "region"} if preferred else
                {"start_sort": "image", "goal_sort": "region"})
    suggestion = server.dispatch(_request("suggest_pipeline", args, modern=modern), catalog, store)
    pipeline = suggestion["result"]["structuredContent"]["pipeline"]
    assert pipeline["start_kind" if preferred else "start_sort"] == "image"
    for profile in ("full", "minimal"):
        monkeypatch.setenv("FULLSEYE_MCP_PROFILE", profile)
        advertised = server.handle_tools_list({})
        schema = next(row["inputSchema"] for row in advertised["tools"]
                      if row["name"] == "fullseye_validate_pipeline")
        server._validate(schema, pipeline)
        checked = server.dispatch(_request("validate_pipeline", pipeline, modern=modern), catalog, store)
        assert checked["result"]["structuredContent"]["valid"]
        assert checked["result"]["structuredContent"]["out_sort"] == "region"


def test_mcp_metadata_aliases_keep_diagnostic_codes(catalog, tmp_path):
    store = HandleStore(roots=[], thumb_dir=tmp_path)
    no_input = {"start_kind": "image", "stages": [{"op": "gaussian", "inputs": []}]}
    checked = server.dispatch(_request("validate_pipeline", no_input), catalog, store)["result"]
    assert checked["isError"]
    rows = checked["structuredContent"]["errors"]
    arity = next(row for row in rows if row["reason"] == "input_arity_mismatch")
    assert arity["expected_kinds"] == arity["expected_sorts"] == ["image"]

    wrong_kind = {"start_kind": "points", "stages": [{"op": "otsu"}]}
    checked = server.dispatch(_request("validate_pipeline", wrong_kind), catalog, store)["result"]
    assert checked["isError"]
    assert any(row["reason"] == "sort_mismatch" for row in checked["structuredContent"]["errors"])

    cards = server.dispatch(_request("op_cards", {"names": ["otsu"]}, all_keys=True), catalog, store)["result"]
    card = cards["structuredContent"]["cards"][0]
    assert card["in_kind"] == card["in_sort"] == "image"
    assert card["out_kind"] == card["out_sort"] == "region"

    value = np.array([-0.75, 0.25, 1.5])
    handle = store.put(value, data_kind="signal", provenance=[])["handle"]
    inspected = server.dispatch(_request("inspect", {"handle": handle, "vision": "none"}, all_keys=True),
                                catalog, store)["result"]
    envelope = inspected["structuredContent"]["json"]
    assert envelope["fullseye_data_kind"] == envelope["fullseye_sort"] == "signal"
    np.testing.assert_array_equal(fullseye.from_jsonable(envelope)[0], value)


def test_mcp_operator_help_uses_data_kind_wording(catalog):
    body = catalog.help("quat_color_filter")["body"]
    assert "``rgbimage`` data kind" in body
    assert "``qimage`` data kind" in body


@pytest.mark.parametrize("as_json", [False, True])
def test_json_import_accepts_both_tags_and_preserves_user_columns(catalog, tmp_path, as_json):
    raw = {"sort": [2, -3], "in_sort": ["my own column"]}
    old = fullseye.to_jsonable(raw, data_kind="table")
    new = {k: v for k, v in old.items() if k != "fullseye_sort"} | {"fullseye_data_kind": "table"}
    store = HandleStore(roots=[], thumb_dir=tmp_path)
    def call(env):
        args = {"json": json.dumps(env)} if as_json else {"envelope": env}
        return server.dispatch(_request("import_json", args), catalog, store)
    response = call(old)
    assert [notice["old"] for notice in _notices(response)] == ["fullseye_sort"]
    previous = response["result"]["structuredContent"]
    assert previous["value"]["payload"] == raw and "fullseye_data_kind" not in previous["value"]
    for env in (new, old | new):
        result = call(env)
        assert not _notices(result)
        body = result["result"]["structuredContent"]
        assert body["value"]["fullseye_data_kind"] == body["value"]["fullseye_sort"] == "table"
        assert fullseye.from_jsonable(body["value"]) == (raw, "table")
    refused = call(old | dict(new, fullseye_data_kind="scalar"))
    assert refused["error"]["code"] == -32602 and "conflicting values" in refused["error"]["message"]


@pytest.mark.parametrize("modern", [False, True])
def test_stdio_keeps_notices_out_of_payloads_in_both_protocols(catalog, tmp_path, modern):
    calls = [_request("validate_pipeline", {"start_sort": "region", "start_kind": "image",
                                            "stages": [{"op": "otsu"}]}, modern=modern, request_id=1),
             _request("validate_pipeline", {"start_sort": "image", "stages": [{"op": "otsu"}]},
                      modern=modern, all_keys=True, request_id=2)]
    payload = b"".join(json.dumps(msg).encode("utf-8") + b"\n" for msg in calls)
    stdout = io.BytesIO()
    store = HandleStore(roots=[], thumb_dir=tmp_path)
    assert server.run_stdio_server(io.BytesIO(payload), stdout, catalog=catalog, store=store) == 0
    conflict, valid = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert [notice["old"] for notice in _notices(conflict)] == ["start_sort"]
    if modern:
        assert conflict["result"]["isError"]
        assert conflict["result"]["structuredContent"] == {"error": "invalid_arguments", "field": "start_kind",
                                                         "legacy_field": "start_sort"}
    else:
        assert conflict["error"]["code"] == -32602
        assert "deprecations" not in conflict["error"]["data"]
    assert not _notices(valid)
    result = valid["result"]["structuredContent"]
    assert result["valid"] and result["start_kind"] == result["start_sort"] == "image"
