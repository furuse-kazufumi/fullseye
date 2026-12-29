"""Keep type names on the data-kind vocabulary / 新しい公開名でデータ種を sort と呼ばないための門。"""

import ast
import inspect
import re
from pathlib import Path

import pytest

import algo
import api
import fslib
import fullseye
import fullseye_view
import fullseye_view3d
import fullseye_view_kinds
import fullseye_view_text
import imgops_nary
import opassist
import ops
import ops3d
from fullseye import jsonio, mdio, opsearch, recipebook, recipesearch
from fullseye.mcp import server
from fullseye.mcp.catalog import Catalog, Entry, Variant
from fullseye.mcp.handles import HandleStore


ROOT = Path(__file__).resolve().parents[1]
_SORT_WORD = re.compile(r"(?:^|[_-])[sS][oO][rR][tT][sS]?(?:$|[_-])|[a-z]Sorts?(?:$|[A-Z])")

# Exact legacy names and the parameters that order rows. / 互換用の旧名と行の並べ替えを指定する引数。
_PYTHON_EXCEPTIONS = {
    "fullseye.JSON_SORTS", "fullseye.op_sorts", "api.op_sorts", "fslib.SORTS", "fslib.sort_of",
    "fullseye.jsonio.JSON_SORTS", "opassist.op_sorts", "opassist.known_sorts", "opassist.accepted_sorts",
    "fullseye.opsearch.sort_guide", "fullseye.opsearch.normalize_sort", "fullseye.opsearch.sort_aliases",
    "fullseye.opsearch.known_sorts", "fullseye.recipebook.output_sort", "fullseye.recipebook.norm_sort",
    "api.object_table:sort", "api.object_select:sort", "fullseye.object_table:sort", "fullseye.object_select:sort",
    "engine.FullseyeEngine.input_sort", "engine.FullseyeEngine.output_sort",
    "ops.Op.in_sort", "ops.Op.out_sort", "ops.Op:in_sort", "ops.Op:out_sort", "ops.Stage.sort", "ops.Stage:sort",
    "imgops_nary.NaryOp.in_sorts", "imgops_nary.NaryOp.out_sort", "imgops_nary.NaryOp:in_sorts", "imgops_nary.NaryOp:out_sort",
    "algo.AlgoOp.in_sort", "algo.AlgoOp.out_sort", "algo.AlgoOp:in_sort", "algo.AlgoOp:out_sort",
    "fullseye.mcp.catalog.Catalog.sorts", "fullseye.mcp.catalog.Entry.in_sort", "fullseye.mcp.catalog.Entry.out_sort",
    "fullseye.mcp.catalog.Variant.in_sort", "fullseye.mcp.catalog.Variant.out_sort",
    "fullseye.mcp.catalog.Entry:in_sort", "fullseye.mcp.catalog.Entry:out_sort",
    "fullseye.mcp.catalog.Variant:in_sort", "fullseye.mcp.catalog.Variant:out_sort",
    "fullseye_view3d.SORTS",
    *(f"fslib.{name}.sort" for name in ("FImage", "Region", "ObjectSet", "Seq", "Scalar")),
}


def _sort_parameters(value):
    if not (inspect.isroutine(value) or inspect.isclass(value)):
        return ()
    try:
        return tuple(key for key in inspect.signature(value).parameters if _SORT_WORD.search(key))
    except (ValueError, TypeError):
        return ()


def _python_names():
    modules = (fullseye, api, fslib, jsonio, mdio, opsearch, opassist, recipebook, recipesearch,
               fullseye_view, fullseye_view3d, fullseye_view_kinds, fullseye_view_text)
    classes = {ops.Op, ops.Stage, imgops_nary.NaryOp, algo.AlgoOp, Catalog, Entry, Variant, HandleStore}
    for module in modules:
        namespace = vars(module)
        names = namespace.get("__all__")
        if names is None:
            names = [key for key, value in namespace.items() if getattr(value, "__module__", None) == module.__name__]
        for name in names:
            if name.startswith("_"):
                continue
            qualified = f"{module.__name__}.{name}"
            value = namespace.get(name)
            if _SORT_WORD.search(name):
                yield qualified
            if inspect.isclass(value):
                classes.add(value)
            else:
                yield from (f"{qualified}:{key}" for key in _sort_parameters(value))
    for cls in classes:
        qualified = f"{cls.__module__}.{cls.__qualname__}"
        yield from (f"{qualified}:{key}" for key in _sort_parameters(cls))
        for name, value in vars(cls).items():
            if name.startswith("_"):
                continue
            if _SORT_WORD.search(name):
                yield f"{qualified}.{name}"
            yield from (f"{qualified}.{name}:{key}" for key in _sort_parameters(value))


def _assert_python_data_kind_names():
    found = sorted(set(_python_names()) - _PYTHON_EXCEPTIONS)
    assert not found, f"Use data_kind or a named kind at these public Python surfaces: {found}"


def test_new_python_sort_names_are_refused():
    _assert_python_data_kind_names()


def test_python_gate_catches_a_new_type_parameter(monkeypatch):
    def inspect_result(input_sort):
        return input_sort
    monkeypatch.setattr(fullseye, "inspect_result", inspect_result, raising=False)
    monkeypatch.setattr(fullseye, "__all__", [*fullseye.__all__, "inspect_result"])
    with pytest.raises(AssertionError, match="fullseye.inspect_result:input_sort"):
        _assert_python_data_kind_names()


def test_registered_operator_names_only_use_sort_for_ordering():
    ordering = {"r2_sort_region", "hx_sort_contours"}
    names = [op.name for op in ops.REGISTRY] + ops3d.list_ops()
    assert {name for name in names if _SORT_WORD.search(name)} <= ordering


def test_cli_advertises_no_new_type_sort_flags():
    ordering = {("fullseye/objectcmd.py", "--sort"), ("fullseye_view.py", "--sort")}
    flags = set()
    for name in ("imgevolve.py", "fullseye/opsearch.py", "fullseye/objectcmd.py", "fullseye_view.py"):
        tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument":
                args = node.args
            elif isinstance(node.func, ast.Name) and node.func.id.lstrip("_") == "add_kind_flag":
                args = node.args[2:3]
            else:
                continue
            flags.update((name, arg.value) for arg in args if isinstance(arg, ast.Constant)
                         and isinstance(arg.value, str) and arg.value.startswith("--") and _SORT_WORD.search(arg.value))
    assert flags == ordering


def _mcp_names(schema):
    if isinstance(schema, dict):
        yield from schema.get("properties", {})
        for value in schema.values():
            yield from _mcp_names(value)
    elif isinstance(schema, list):
        for value in schema:
            yield from _mcp_names(value)


def test_mcp_canonical_schemas_use_data_kind_names():
    offending = []
    for name, tool in server.TOOLS.items():
        schema = tool["inputSchema"]
        offending.extend(f"{name}.{key}" for key in _mcp_names(schema) if _SORT_WORD.search(key))
        if _SORT_WORD.search(name):
            offending.append(name)
        kind = schema.get("properties", {}).get("kind", {})
        offending.extend(f"{name}.kind:{value}" for value in kind.get("enum", ())
                         if isinstance(value, str) and _SORT_WORD.search(value))
    assert not offending, offending
