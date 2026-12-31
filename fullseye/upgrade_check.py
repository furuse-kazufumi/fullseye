"""利用者のコードを実行しない移行検査。Inspect migration uses without running user code."""

import argparse
import ast
from bisect import bisect_right
from collections import Counter
from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import stat

from json_safety import MAX_JSON_DEPTH
from json_strict import DEFAULT_MAX_JSON_BYTES, loads_untrusted, read_untrusted

_TARGET = "2.0.0"
_MAX_TOTAL_BYTES = 16 * DEFAULT_MAX_JSON_BYTES
_MAX_ENTRIES = 8192
_MAX_DIRECTORY_DEPTH = 16
_MAX_AST_NODES = 100_000
_LEDGER_PATH = Path(__file__).with_name("data") / "changes_2_0.json"
_SUFFIXES = frozenset({".py", ".pyw", ".json"})
_LIMITATIONS = (
    "Checks direct Python imports, single assignments, supported string expressions and partial apply calls, "
    "plus saved linear pipelines and graphs. It assumes ordinary 1.x defaults. Runtime dispatch and arguments "
    "at recognized calls may require manual review. Re-exports, wildcard imports, mutation through other calls "
    "and control flow limit resolution.",
    "It does not compare results on images or signals, including clipping, borders, folding, distance corrections, "
    "or data-dependent fallbacks. Runtime routes, external files, notebooks, bundles, genomes, shell source "
    "and ledger changes outside the listed rules are also out of scope.",
    "Directory scans skip hidden entries, bytecode caches and unrelated JSON. Links and files above the scan limits "
    "are not read.",
)

_SORT_KEYWORDS = {
    "fullseye": {
        "data_kind": {"list_ops", "read_image", "show", "to_jsonable", "to_json",
                      "save_json", "to_markdown", "json_block", "inspect_batch", "inspection_fixture",
                      "op_producers", "op_consumers"},
        "in_kind": {"search_ops"},
        "out_kind": {"search_ops"},
        "from_kind": {"op_path"},
        "to_kind": {"op_path"},
    },
    "fullseye.jsonio": {"data_kind": {"to_jsonable", "to_json", "save_json"}},
    "fullseye.opsearch": {
        "data_kind": {"data_kind_guide"},
        "in_kind": {"search_ops", "mcp_unavailable"},
        "out_kind": {"search_ops", "mcp_unavailable"},
        "start_kind": {"plan_chain", "pattern_skeleton"},
        "goal_kind": {"plan_chain", "pattern_skeleton", "required_inputs"},
    },
    "fullseye.recipesearch": {"in_kind": {"find_recipes"}, "out_kind": {"find_recipes"}},
    "fullseye.mcp.server": {"start_kind": {"validate_pipeline"}},
    "api": {"data_kind": {"read_image", "list_ops"}},
    "ops": {"data_kind": {"Stage"}, "in_kind": {"Op"}, "out_kind": {"Op"}},
    "algo": {"in_kind": {"AlgoOp"}, "out_kind": {"AlgoOp"}},
    "imgops_nary": {"in_kinds": {"NaryOp"}, "out_kind": {"NaryOp"}},
    "problems.Problem": {"in_kind": {"from_pairs"}},
    "fullseye.Problem": {"in_kind": {"from_pairs"}},
    "opassist": {"data_kind": {"producers", "consumers"}, "from_kind": {"path"}, "to_kind": {"path"}},
    "fullseye_view": {"data_kind": {"show"}},
}
_SORT_NAMES = {
    "fullseye.JSON_SORTS": "fullseye.JSON_DATA_KINDS",
    "fullseye.op_sorts": "fullseye.op_data_kinds",
    "fullseye.jsonio.JSON_SORTS": "fullseye.jsonio.JSON_DATA_KINDS",
    "fullseye.opsearch.sort_guide": "fullseye.opsearch.data_kind_guide",
    "fullseye.opsearch.known_sorts": "fullseye.opsearch.known_data_kinds",
    "fullseye.opsearch.normalize_sort": "fullseye.opsearch.normalize_data_kind",
    "fullseye.opsearch.sort_aliases": "fullseye.opsearch.data_kind_aliases",
    "fullseye.recipebook.norm_sort": "fullseye.recipebook.normalize_data_kind",
    "fullseye.recipebook.output_sort": "fullseye.recipebook.output_kind",
    "fslib.SORTS": "fslib.DATA_KINDS",
    "fslib.sort_of": "fslib.data_kind_of",
    "opassist.op_sorts": "opassist.op_data_kinds",
    "opassist.known_sorts": "opassist.known_data_kinds",
    "opassist.accepted_sorts": "opassist.accepted_data_kinds",
    "engine.FullseyeEngine.input_sort": "engine.FullseyeEngine.input_kind",
    "engine.FullseyeEngine.output_sort": "engine.FullseyeEngine.output_kind",
    "fullseye.FullseyeEngine.input_sort": "fullseye.FullseyeEngine.input_kind",
    "fullseye.FullseyeEngine.output_sort": "fullseye.FullseyeEngine.output_kind",
}
_ALGO_LOOKUPS = frozenset({"algo.run_algo", "algo.find_algo", "algo.py_fn", "fullseye.run_algo",
                           "fullseye.find_algo", "fullseye.algo_to_c", "fullseye.algo_to_python",
                           "api.run_algo", "api.find_algo", "api.algo_to_c", "api.algo_to_python"})
_CLI_FLAGS = {("fullseye", "ops"): {"--sort": "--data-kind"},
              ("fullseye-rag", "search"): {"--in-sort": "--in-kind", "--out-sort": "--out-kind"}}
_MOMENTS = "moments_region_2nd_invar"
_CONVERSION = frozenset({"convert_image_type", "it_convert_image_type"})
_ENGINE_TYPES = frozenset({"fullseye.FullseyeEngine", "engine.FullseyeEngine"})
_GRAPH_TYPES = frozenset({"fullseye.FullseyeGraph", "graphengine.FullseyeGraph"})
_KINDS = {
    "rle_region": ("d1_volume_labels_points", "volregion"),
    "pointcloud": ("d1_volume_labels_points", "points"),
    "video": ("d1_image_sets", "image_set"),
    "seq<image>": ("d1_image_sets", "image_set"),
    "images": ("d1_image_sets", "image_set"),
    "rgbvideo": ("d1_image_sets", "colorimage_set"),
}
_REALRUN_NOTES = {
    "realrun_positions_out": {"features", "convex_hull", "convex_hull3", "contours", "pixel_contour", "iso_surface",
                              "diameter", "inner_circle", "smallest_circle", "smallest_rectangle2", "inner_rectangle1"},
    "realrun_positions_in": {"contains", "select_point", "point_distance", "scan_fill", "mirror", "translate", "translate_each"},
    "realrun_bbox": {"clip", "extent", "rectangle", "to_dense"},
    "realrun_winding": {"convex_hull", "convex_hull3", "contours", "pixel_contour", "iso_surface"},
    "realrun_positive_zero": {"moments", "pattern_spectrum"},
    "realrun_measure_units": {"moments", "area", "diameter", "perimeter_crofton", "inner_circle", "boundary_measure",
                              "hull_area", "hull_volume", "surface_area", "surface_area_crofton", "pattern_spectrum"},
    "realrun_distance": {"distance_transform", "signed_distance", "hausdorff_distance", "min_distance",
                         "nearest_element", "inner_circle", "split_touching", "medial_axis"},
    "realrun_region_carrier": {"from_dense", "from_volrle", "from_labels", "from_region_tuples", "to_dense",
                               "to_volrle", "to_labels", "to_region_tuples", "smallest_circle"},
}
_ZERO_CROSSING = frozenset({"zero_crossing", "zero_crossing_funct_1d", "zero_crossing_sub_pix",
                           "zero_crossing_sub_pix_xld", "zero_crossings_funct_1d"})
_OP_CHANGES = {
    _MOMENTS: ("region_moments_alias", "The region moments alias remains available.", "moments_region_2nd"),
    "derivate_gauss": (
        "signed_xld_chain", "The normalized gradient magnitude becomes signed derivative components.",
        "Read the signed components, or explicitly compute hypot and the legacy normalization to keep the magnitude.",
    ),
    "it_convert_image_type": (
        "image_conversion_split", "The legacy conversion knobs select quantization levels. The new converter takes a type.",
        "Use the planned quantize_levels(image, levels=...) with levels = round(2 + 254 * a) for finite a in [0, 1].",
    ),
}
_RULES = frozenset({"sort_names", "algo_aliases", "strict_empty_fallback", "whole_image_tiling",
                    "realrun_centroid_empty", "realrun_positions_out", "realrun_bbox", "realrun_ellipsoid",
                    "order_antialiasing", "unsafe_axes", "realrun_positions_in", "d4_locate_empty",
                    "realrun_records_validation", "read_image_grey_rounding", "zero_quaternion_rotation",
                    *{rule for rule, _ in _KINDS.values()},
                    *(rule for rule, _, _ in _OP_CHANGES.values())})


@dataclass(frozen=True, order=True)
class _Finding:
    file: str
    line: int
    column: int
    change: str
    use: str
    reason: str
    replacement: str


@dataclass(eq=False)
class _Scope:
    kind: str
    names: dict


def _how_announced():
    """Row id -> how its change is made known in advance / 行の id → 前もっての知らせ方。"""
    path = _LEDGER_PATH if _LEDGER_PATH.is_file() else Path(__file__).resolve().parents[1] / "docs/changes_2_0.json"
    return {row["id"]: row["announced"] for row in read_untrusted(path, label="2.0 change ledger")["changes"]}


def _ledger_rows():
    path = _LEDGER_PATH if _LEDGER_PATH.is_file() else Path(__file__).resolve().parents[1] / "docs/changes_2_0.json"
    ledger = read_untrusted(path, label="2.0 change ledger")
    rows = {row["id"]: row["item"] for row in ledger["changes"]}
    if ledger["target"] != _TARGET or len(rows) != len(ledger["changes"]) or not _RULES <= rows.keys():
        raise ValueError("The upgrade checker rules and 2.0 change ledger disagree")
    return rows


def _qualified(path):
    if path.startswith("fullseye.algo."):
        return path.removeprefix("fullseye.")
    return path


def _outer_children(node):
    for field, value in ast.iter_fields(node):
        if field == "body":
            continue
        if isinstance(value, ast.AST):
            yield value
        elif isinstance(value, list):
            yield from (item for item in value if isinstance(item, ast.AST))


class _Bindings(ast.NodeVisitor):
    """スコープ内の単一の明示 import を解決する。Keep only uncontested, direct imports in a scope."""

    def __init__(self, body, args=None):
        self.direct = set(body)
        self.names = {}
        for node in body:
            self.visit(node)
        if args is not None:
            for arg in ast.iter_child_nodes(args):
                if isinstance(arg, ast.arg):
                    self.bind(arg.arg)

    def bind(self, name, target=None):
        self.names[name] = None if name in self.names else target

    def visit_Import(self, node):
        for alias in node.names:
            root = alias.name.split(".")[0]
            self.bind(alias.asname or root, (alias.name if alias.asname else root) if node in self.direct else None)

    def visit_ImportFrom(self, node):
        for alias in node.names:
            target = f"{node.module}.{alias.name}" if node in self.direct and not node.level else None
            self.bind(alias.asname or alias.name, target)

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.bind(node.id)

    def visit_Attribute(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            base = node.value
            while isinstance(base, (ast.Subscript, ast.Attribute)):
                base = base.value
            if isinstance(base, ast.Name):
                self.bind(base.id)
        self.generic_visit(node)

    visit_Subscript = visit_Attribute

    def visit_Assign(self, node):
        if node in self.direct and all(isinstance(target, ast.Name) for target in node.targets):
            for target in node.targets:
                self.bind(target.id, node.value)
            self.visit(node.value)
        else:
            self.generic_visit(node)

    def visit_AnnAssign(self, node):
        if node in self.direct and isinstance(node.target, ast.Name) and node.value is not None:
            self.bind(node.target.id, node.value)
            self.visit(node.annotation)
            self.visit(node.value)
        else:
            self.generic_visit(node)

    def visit_ExceptHandler(self, node):
        if node.name:
            self.bind(node.name)
        self.generic_visit(node)

    def visit_MatchAs(self, node):
        if node.name:
            self.bind(node.name)
        self.generic_visit(node)

    visit_MatchStar = visit_MatchAs

    def visit_MatchMapping(self, node):
        if node.rest:
            self.bind(node.rest)
        self.generic_visit(node)

    def visit_Global(self, node):
        for name in node.names:
            self.bind(name)

    visit_Nonlocal = visit_Global

    def visit_FunctionDef(self, node):
        self.bind(node.name)
        for child in _outer_children(node):
            self.visit(child)

    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def visit_Lambda(self, node):
        self.visit(node.args)

    def visit_comprehension(self, node):
        # 反復変数の束縛は内側だけ。Iteration targets belong to the comprehension.
        self.visit(node.iter)
        for test in node.ifs:
            self.visit(test)


def _value(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        child = node.operand
        if isinstance(child, ast.Constant) and type(child.value) in (int, float):
            return -child.value if isinstance(node.op, ast.USub) else child.value
    return None


def _numeric(value):
    return type(value) in (int, float) and abs(value) < math.inf


def _literal_array(node):
    """小さなリテラル配列の形状と空値を調べる。Infer rectangular shape and all-zero state from literals."""
    if isinstance(node, (ast.List, ast.Tuple)):
        if not node.elts:
            return (0,), True
        children = [_literal_array(child) for child in node.elts]
        if any(child is None or child[0] != children[0][0] for child in children):
            return None
        return (len(children), *children[0][0]), all(child[1] for child in children)
    value = _value(node)
    return ((), not value) if _numeric(value) or type(value) is bool else None


def _argument(node, index, keyword):
    if any(isinstance(arg, ast.Starred) for arg in node.args) or any(kw.arg is None for kw in node.keywords):
        return None
    named = next((kw.value for kw in node.keywords if kw.arg == keyword), None)
    if index >= len(node.args):
        return named
    return node.args[index] if named is None else None


def _stage_nodes(stages):
    if isinstance(stages, (ast.List, ast.Tuple)):
        for stage in stages.elts:
            if isinstance(stage, (ast.List, ast.Tuple)) and 1 <= len(stage.elts) <= 3:
                yield stage.elts[0]
            elif isinstance(stage, ast.Dict):
                fields = {_value(key): value for key, value in zip(stage.keys, stage.values)}
                if fields.keys() <= {"op", "name", "a", "b"} and (
                    not {"op", "name"} <= fields.keys() or _value(fields["op"]) == _value(fields["name"])
                ):
                    yield fields.get("op", fields.get("name"))
            else:
                yield stage


def _op_change(name):
    return _OP_CHANGES.get("it_convert_image_type" if name in _CONVERSION else name)


class _PythonScan(ast.NodeVisitor):
    """直接 import した入口とリテラル呼び出しをたどる。Resolve direct imports and literal call sites."""

    def __init__(self, file):
        self.file = file
        self.findings = set()
        self.notes = set()
        self.scopes = []
        self.origins = {}
        self.literals = {}

    def _add(self, node, use, rule, reason, replacement):
        self.findings.add(_Finding(self.file, node.lineno, node.col_offset + 1, rule, use, reason, replacement))

    def _look(self, node, use, rule, reason):
        self.notes.add(_Finding(self.file, node.lineno, node.col_offset + 1, rule, use, reason, ""))

    def _binding(self, name, scopes):
        for index in reversed(range(len(scopes))):
            names = scopes[index].names
            if "*" in names or name in names:
                return names.get(name), scopes[:index + 1]
        return None, ()

    def _expression(self, node, scopes=None):
        scopes = self.origins.get(node, self.scopes) if scopes is None else scopes
        while isinstance(node, ast.Name):
            target, owner = self._binding(node.id, scopes)
            if (not isinstance(target, ast.expr)
                    or (target.end_lineno, target.end_col_offset) > (node.lineno, node.col_offset)):
                return target if isinstance(target, str) else node, owner or scopes
            node, scopes = target, owner
        return node, scopes

    def _name(self, node, scopes=None, depth=0):
        if depth >= MAX_JSON_DEPTH:
            return ""
        node, scopes = self._expression(node, scopes)
        if isinstance(node, str):
            return _qualified(node)
        if isinstance(node, ast.Attribute):
            base = self._name(node.value, scopes, depth + 1)
            return _qualified(f"{base}.{node.attr}") if base else ""
        if isinstance(node, ast.Subscript) and self._name(node.value, scopes, depth + 1) == "fullseye.op":
            name = self._literal(node.slice, scopes)
            return f"fullseye.op.{name}" if isinstance(name, str) else ""
        if isinstance(node, ast.Call):
            if self._is_getattr(node, scopes):
                base = self._name(node.args[0], scopes, depth + 1)
                name = self._literal(node.args[1], scopes)
                return _qualified(f"{base}.{name}") if base and isinstance(name, str) and name.isidentifier() else ""
            cls = self._name(node.func, scopes, depth + 1)
            if cls in _ENGINE_TYPES | _GRAPH_TYPES:
                return cls
            owner, _, method = cls.rpartition(".")
            if owner in _ENGINE_TYPES | _GRAPH_TYPES and method in {"from_ops", "from_dict", "load"}:
                return owner
        return ""

    def _is_getattr(self, node, scopes):
        return (isinstance(node.func, ast.Name) and node.func.id == "getattr"
                and not self._binding("getattr", scopes)[1] and len(node.args) in (2, 3) and not node.keywords)

    def _literal(self, node, scopes=None, depth=0):
        if depth >= MAX_JSON_DEPTH:
            return None
        node, scopes = self._expression(node, scopes)
        if not isinstance(node, (ast.BinOp, ast.JoinedStr, ast.Call, ast.UnaryOp)):
            return _value(node)
        key = (node, tuple(scopes), depth)
        if key not in self.literals:
            self.literals[key] = self._computed_literal(node, scopes, depth)
        return self.literals[key]

    def _computed_literal(self, node, scopes, depth):
        def part(child):
            return self._literal(child, scopes, depth + 1)

        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = part(node.operand)
            if type(value) in (int, float):
                return -value if isinstance(node.op, ast.USub) else value
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = part(node.left), part(node.right)
            if type(left) is type(right) is str and len(left) + len(right) <= _MAX_AST_NODES:
                return left + right
        elif isinstance(node, ast.JoinedStr):
            parts, length = [], 0
            for piece in node.values:
                if isinstance(piece, ast.FormattedValue):
                    value = part(piece.value)
                    if type(value) not in (str, int, float, bool) or piece.format_spec is not None:
                        return None
                    convert = {ord("r"): repr, ord("a"): ascii}.get(piece.conversion, str)
                    value = convert(value)
                else:
                    value = part(piece)
                if type(value) is not str or (length := length + len(value)) > _MAX_AST_NODES:
                    return None
                parts.append(value)
            return "".join(parts)
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "join"
              and len(node.args) == 1 and not node.keywords):
            separator = part(node.func.value)
            items, owner = self._expression(node.args[0], scopes)
            if type(separator) is str and isinstance(items, (ast.List, ast.Tuple)):
                chunks = [self._literal(item, owner, depth + 1) for item in items.elts]
                if (all(type(chunk) is str for chunk in chunks)
                        and sum(map(len, chunks)) + len(separator) * max(0, len(chunks) - 1) <= _MAX_AST_NODES):
                    return separator.join(chunks)
        return None

    def _is_none(self, node):
        value, _ = self._expression(node)
        return isinstance(value, ast.Constant) and value.value is None

    def _array(self, node, scopes=None, depth=0):
        if depth >= MAX_JSON_DEPTH:
            return None
        node, scopes = self._expression(node, scopes)
        if not isinstance(node, ast.Call):
            return _literal_array(node)
        constructor = self._name(node.func, scopes)
        if constructor in {"numpy.array", "numpy.asarray"}:
            return _literal_array(_argument(node, 0, "object"))
        if constructor in {"numpy.zeros_like", "numpy.ones_like"}:
            reference = self._array(_argument(node, 0, "a"), scopes, depth + 1)
            if reference and all(kw.arg not in (None, "shape") for kw in node.keywords):
                return reference[0], constructor == "numpy.zeros_like" or 0 in reference[0]
        if constructor in {"numpy.zeros", "numpy.ones", "numpy.empty", "numpy.full"}:
            shape = _argument(node, 0, "shape")
            shape, owner = self._expression(shape, scopes)
            dims = tuple(self._literal(dim, owner) for dim in shape.elts) if isinstance(shape, (ast.List, ast.Tuple)) else (
                self._literal(shape, owner),)
            if not dims or any(type(size) is not int or not 0 <= size <= 2**31-1 for size in dims):
                return None
            zero = constructor == "numpy.zeros" or 0 in dims
            fill = self._literal(_argument(node, 1, "fill_value"), scopes)
            if constructor == "numpy.full" and _numeric(fill):
                zero = fill == 0 or 0 in dims
            if constructor in {"numpy.zeros", "numpy.ones"} or zero:
                return dims, zero
            return dims, None
        return None

    def _scope(self, body, args=None, *, kind, bindings=None):
        previous = self.scopes
        # 関数と内側のクラスは、クラス属性を外側のローカル変数として読まない。
        # A class namespace does not supply lexical locals to nested scopes.
        self.scopes = [scope for scope in previous if scope.kind != "class"]
        self.scopes.append(_Scope(kind, _Bindings(body, args).names if bindings is None else bindings))
        for stmt in body:
            self.visit(stmt)
        self.scopes = previous

    def visit_Module(self, node):
        self._scope(node.body, kind="module")

    def visit_FunctionDef(self, node):
        for child in _outer_children(node):
            self.visit(child)
        self._scope(node.body, node.args, kind="function")

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        for child in _outer_children(node):
            self.visit(child)
        self._scope(node.body, kind="class")

    def visit_Lambda(self, node):
        self.visit(node.args)
        self._scope([node.body], node.args, kind="function")

    def visit_ListComp(self, node):
        first, *rest = node.generators
        self.visit(first.iter)
        body = list(first.ifs)
        for generator in rest:
            body.extend([generator.iter, *generator.ifs])
        body.extend((node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,))
        self._scope(body, kind="comprehension", bindings=_Bindings([gen.target for gen in node.generators]).names)

    visit_SetComp = visit_DictComp = visit_GeneratorExp = visit_ListComp

    def _sort_name(self, node, path):
        if replacement := _SORT_NAMES.get(path):
            self._add(node, path, "sort_names", "The legacy data-kind name is removed.", f"Use {replacement}.")

    def visit_ImportFrom(self, node):
        if not node.level:
            for alias in node.names:
                self._sort_name(alias, f"{node.module}.{alias.name}")

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load):
            self._sort_name(node, self._name(node))
        self.generic_visit(node)

    def _algorithm(self, node, *, use=None):
        from algo import _DEPRECATED_ALGO_NAMES

        name = self._literal(node)
        if isinstance(name, str) and (replacement := _DEPRECATED_ALGO_NAMES.get(name)):
            self._add(node, name, "algo_aliases", "The algorithm alias remains available.",
                      f"Use algo.run_algo({replacement!r}, seq).")
        elif not isinstance(name, str):
            self._look(use or node, "algorithm", "algo_aliases", "Check the runtime algorithm name for compatibility aliases.")

    def visit_Subscript(self, node):
        if isinstance(node.ctx, ast.Load):
            path = self._name(node.value)
            if path == "algo.ALGO_BY_NAME":
                self._algorithm(node.slice)
            elif path == "fullseye.op":
                self._operator(node.slice)
        self.generic_visit(node)

    def _operator(self, node, *, named=None, use=None, scopes=None):
        name = named if named is not None else self._literal(node, scopes)
        source = use or node
        if isinstance(name, str) and (change := _op_change(name)):
            rule, reason, replacement = change
            self._add(source, name, rule, reason, f"Use {replacement}." if rule == "region_moments_alias" else replacement)
        elif isinstance(name, str) and name in _ZERO_CROSSING:
            self._look(source, name, "signed_xld_chain", "Compare the legacy internal LoG to the planned direct crossing.")
        elif not isinstance(name, str) and source is not None:
            self._look(source, "operator", "d6_names_and_ids", "Check the runtime operator name in the migration ledger.")

    def _sort_keywords(self, node, path):
        module, _, name = path.rpartition(".")
        fields = _SORT_KEYWORDS.get(module, {})
        for keyword in node.keywords:
            old = keyword.arg
            if old is None:
                continue
            if old in fields and name in fields[old]:
                self._kind(keyword.value)
                continue
            if old == "sort":
                new = "data_kind"
            elif old == "in_sorts":
                new = "in_kinds"
            elif old.endswith("_sort"):
                new = old.removesuffix("_sort") + "_kind"
            else:
                continue
            if new in fields and name in fields[new]:
                self._add(keyword, f"{name}({old}=…)", "sort_names", "The legacy data-kind keyword is removed.",
                          f"Use {new}= instead of {old}=.")
                self._kind(keyword.value)

        if path in {"fullseye.from_jsonable", "fullseye.jsonio.from_jsonable"}:
            env, _ = self._expression(_argument(node, 0, "env"))
            if isinstance(env, ast.Dict) and {"version", "payload"} <= {_value(key) for key in env.keys}:
                for key, field in zip(env.keys, env.values):
                    if _value(key) == "fullseye_sort":
                        self._add(key, "fullseye_sort", "sort_names", "The legacy envelope tag retires.",
                                  "Use the fullseye_data_kind envelope tag.")
                    if _value(key) in {"fullseye_sort", "fullseye_data_kind"}:
                        self._kind(field)

    def _kind(self, node):
        kind = self._literal(node)
        if isinstance(kind, str) and kind in _KINDS:
            rule, replacement = _KINDS[kind]
            self._add(node, kind, rule, "This legacy data-kind spelling is scheduled to change.",
                      f"Use the planned {replacement!r} data kind with its corresponding shape.")
        elif isinstance(kind, str) and kind in {"scalar", "cscalar", "feature", "cfeature"}:
            self._look(node, kind, "d1_scalar_kinds", "Check the planned scalar kind, units and scalar serialization.")
        elif isinstance(kind, str) and kind in {"color", "rgb", "rgbimage", "colorimage", "srgbimage"}:
            self._look(node, kind, "d1_colour_kinds", "Check the actual colour encoding and its declared kind.")
        elif isinstance(kind, str) and kind in {"volume", "voxel", "fvolume", "label", "labels"}:
            self._look(node, kind, "d1_volume_labels_points", "Check the rank and dtype used to choose the new kind.")
        elif not isinstance(kind, str):
            self._look(node, "data kind", "d6_names_and_ids", "Check the runtime data-kind declaration.")

    def _stages(self, node, *, names_only=False):
        stages, scopes = self._expression(node)
        if isinstance(value := self._literal(stages, scopes), str):
            for name in (part.strip() for part in value.split(",")):
                self._operator(node, named=name)
        elif names_only and isinstance(stages, (ast.List, ast.Tuple)):
            for name in stages.elts:
                self._operator(name, scopes=scopes)
        else:
            for name in _stage_nodes(stages):
                self._operator(name, scopes=scopes)
            if node is not None and not isinstance(stages, (ast.List, ast.Tuple)):
                self._look(node, "stages", "d6_names_and_ids", "Check the runtime stage names in the migration ledger.")

    def _cli_flags(self, node):
        command, _ = self._expression(_argument(node, 0, "args"))
        if not isinstance(command, (ast.List, ast.Tuple)) or len(command.elts) < 2:
            return
        executable, subcommand = map(self._literal, command.elts[:2])
        flags = _CLI_FLAGS.get((executable, subcommand), {})
        for arg in command.elts[2:]:
            value = self._literal(arg)
            if value == "--" or isinstance(arg, ast.Starred):
                break
            if isinstance(value, str):
                flag, _, _ = value.partition("=")
                if replacement := flags.get(flag):
                    self._add(arg, flag, "sort_names", "The legacy data-kind CLI flag is removed.",
                              f"Use {replacement} in the {executable} {subcommand} command.")

    def _apply(self, call, path, *, partial_call=False):
        namespace = path.startswith("fullseye.op.")
        if namespace:
            name = path.removeprefix("fullseye.op.")
            if not isinstance(call.func, ast.Subscript):
                self._operator(call.func, named=name)
            first_knob = 1
        else:
            op = _argument(call, 1, "name")
            name = self._literal(op)
            self._operator(op, use=call if partial_call else op)
            first_knob = 2
            if op is None and not partial_call:
                self._operator(None, use=call)
        if not isinstance(name, str) or any(
            kw.arg in (None, "audit_sink", "execution_context") or (
                kw.arg == "on_error" and not self._is_none(kw.value)
            ) for kw in call.keywords
        ) or not namespace and len(call.args) > 6:
            if isinstance(name, str):
                self._application_notes(call, name, namespace)
            return
        for index, key in enumerate(("a", "b"), first_knob):
            arg = _argument(call, index, key)
            value = self._literal(arg)
            if (type(value) is float and math.isfinite(value) or type(value) is int) and not 0 <= value <= 1:
                from api import find_op

                if find_op(name) is not None:
                    self._add(call if partial_call else arg, f"{name}({key}=…)", "strict_empty_fallback",
                              "An out-of-range legacy knob is clamped by the implicit 1.x fallback. "
                              "The new default refuses it.",
                              f"Pass {key}={int(value > 1)} to preserve the clamped knob, or choose on_error='fallback'.")
        self._application_notes(call, name, namespace)

    def _application_notes(self, call, name, namespace):
        from api import (_CHANNEL_REFUSED_BY_RAISE, _CHANNEL_UNSAFE_OPS, _IMAGE_LAST_AXIS_OK,
                         _REAL_RASTER_SORTS, _STACK_POINTWISE_2D_OPS, find_op)

        op = find_op(name)
        if op is None:
            return
        keywords = {kw.arg: kw.value for kw in call.keywords}
        data = _argument(call, 0, "image")
        if op.name in {"ncc_locate", "shape_locate"} and None not in keywords and (
                "template" not in keywords or self._is_none(keywords["template"])):
            self._add(call, name, "d4_locate_empty", "The planned locate call requires an explicit template.",
                      "Pass template= and review the no-match result and score threshold.")
        if {"a", "b"} & keywords.keys() or len(call.args) > (1 if namespace else 2):
            self._look(call, name, "d5_parameters", "Check the effective legacy knob mapping and units for this operator.")
        if {"fast", "device"} & keywords.keys():
            self._look(call, name, "reference_routes", "Check whether the selected route or fallback changes.")
        if "seed" in keywords:
            self._look(call, name, "seeds_and_determinism", "Check the selected seed and random stream.")
        literal, scope = self._expression(data)
        if isinstance(literal, ast.Call) and self._name(literal.func, scope).startswith("numpy."):
            dtype = next((kw.value for kw in literal.keywords if kw.arg == "dtype"), None)
            name_dtype = self._name(dtype, scope).removeprefix("numpy.") or self._literal(dtype, scope)
            if isinstance(name_dtype, str) and name_dtype.startswith(("uint", "int", "bool")):
                self._look(call, name, "d8_integer_results", "Check the planned integer input and output policy.")
            if isinstance(name_dtype, str) and name_dtype in {"float32", "float64"}:
                self._look(call, name, "d2_fimage_domain", "Check the planned fimage precision and Domain contract.")
        if shape := self._array(data):
            dims, _ = shape
            if (0 in dims and op.in_kind in _REAL_RASTER_SORTS and None not in keywords
                    and "execution_context" not in keywords and "audit_sink" not in keywords
                    and ("on_error" not in keywords or self._is_none(keywords["on_error"]))):
                self._add(call, name, "strict_empty_fallback", "An empty raster reaches the implicit 1.x fallback.",
                          "Guard empty input or request an explicit fallback if supported.")
            if len(dims) != 3 or not all(dims):
                return
            if dims[-1] in (3, 4):
                self._look(call, name, "d3_colour_policy", "Check the planned colour and channel result contract.")
            channel = self._literal(keywords.get("channel_mode"))
            policy = self._literal(keywords.get("on_error"))
            volume = (op.in_kind in {"image", "region"} and op.name not in _STACK_POINTWISE_2D_OPS
                      and dims[-1] not in _IMAGE_LAST_AXIS_OK)
            rgb = dims[-1] in (3, 4) and op.name in _CHANNEL_UNSAFE_OPS
            implicit = "channel_mode" not in keywords or channel is not None or self._is_none(keywords["channel_mode"])
            known_policy = "on_error" not in keywords or policy is not None or self._is_none(keywords["on_error"])
            if (None not in keywords and implicit and known_policy and channel in (None, "legacy")
                    and "execution_context" not in keywords
                    and (volume and policy != "raise" or rgb and (policy != "raise" or op.name not in _CHANNEL_REFUSED_BY_RAISE))):
                self._add(call, name, "unsafe_axes", "The legacy implicit axis interpretation is scheduled for refusal.",
                          "Select a volume operator, convert to grey, or use a supported channel_mode='split' call.")
        elif op.name in _CHANNEL_UNSAFE_OPS:
            self._look(call, name, "unsafe_axes", "Check the runtime shape and channel routing.")

    def _order(self, node, name):
        keywords = {kw.arg for kw in node.keywords}
        if "antialias" in keywords:
            return
        rate = self._literal(_argument(node, 1, "rate"))
        rpm = self._literal(_argument(node, 2, "rpm"))
        samples = _argument(node, 3, "samples_per_rev")
        bins = 64 if samples is None and None not in keywords else self._literal(samples)
        if _numeric(rate) and _numeric(rpm) and type(bins) is int and 2 <= bins <= 65536:
            if 0 < rpm / 60 * bins < rate:
                self._add(node, name, "order_antialiasing", "This call leaves the angular downsampling policy implicit.",
                          "Select antialias explicitly when available and check spectra or thresholds for folding.")
        else:
            self._look(node, name, "order_antialiasing", "Check whether angular downsampling can fold signal content.")

    def _tiling(self, node):
        fn = _argument(node, 0, "fn")
        ref, scopes = self._expression(fn)
        if not isinstance(ref, ast.Subscript) or self._name(ref.value, scopes) != "ops.RT":
            return
        name = self._literal(ref.slice, scopes)
        if not isinstance(name, str):
            self._look(fn, "process_tiled", "whole_image_tiling", "Check whether the selected operator can be tiled.")
            return
        from api import find_op
        from ops import RT
        from scale import _scale_info
        from tile_data import REASONS

        op = find_op(name)
        if op is not None and RT.get(name) is op.fn:
            info, _, reason = _scale_info(op)
            if reason and info["reason"] != REASONS["unmeasured"]:
                self._add(fn, name, "whole_image_tiling", f"The simple tiler will refuse this operator. {reason.rstrip('.')}.",
                          "Use fullseye.run_tiled for a supported plan, or fullseye.run_pipeline on the whole image.")

    def _realrun(self, node, name):
        region, scope = self._expression(_argument(node, 0, "X"))
        if name == "select":
            index = _argument(node, 1, "index")
            value, _ = self._expression(index)
            values = [self._literal(item) for item in value.elts] if isinstance(value, (ast.List, ast.Tuple)) else [
                _value(value)]
            if any(type(item) is int and item < 0 for item in values):
                self._add(index, name, "realrun_records_validation", "The planned selector refuses negative indices.",
                          "Resolve the intended element to a nonnegative index.")
        if name in {"select_shape", "select_runs"}:
            first = 2 if name == "select_shape" else 1
            for j, key in enumerate(("lo", "hi"), first):
                arg, owner = self._expression(_argument(node, j, key))
                if ((isinstance(arg, ast.Call) and (
                        self._name(arg.func, owner) == "builtins.float" or isinstance(arg.func, ast.Name)
                        and arg.func.id == "float" and not self._binding("float", owner)[1])
                     and len(arg.args) == 1 and not arg.keywords and str(_value(arg.args[0])).lower() == "nan")
                        or self._name(arg, owner) in {"numpy.nan", "math.nan"}):
                    self._add(node, name, "realrun_records_validation", "The planned selector refuses NaN bounds.",
                              "Use an explicit finite or unbounded range.")
                    break
        for rule, names in _REALRUN_NOTES.items():
            if name in names:
                self._look(node, name, rule, "Check this call with its actual frame, region and result consumer.")
        if not isinstance(region, ast.Call):
            if name in {"bbox", "centroid", "moments"}:
                rule = "realrun_bbox" if name == "bbox" else "realrun_positions_out"
                self._look(node, name, rule, "Check the actual frame and whether this call receives an empty region.")
                if name == "centroid":
                    self._look(node, name, "realrun_centroid_empty", "Check any consumer of the empty scalar result.")
            return
        if name != "contains" and len(node.args) > 1:
            return
        ctor = self._name(region.func, scope).replace("realrun.runset.", "realrun.", 1)
        extent, shape, empty = self._runset(region, ctor, scope)
        family = _argument(node, 1, "family")
        if name == "centroid" and empty and (family is None or self._is_none(family)):
            self._add(node, name, "realrun_centroid_empty", "The empty scalar centroid becomes NaN coordinates.",
                      "Use np.isnan(center).all() after migration.")
        if name == "contains" and extent:
            point, _ = self._expression(_argument(node, 1, "point"))
            if isinstance(point, (ast.List, ast.Tuple)) and len(point.elts) == len(extent):
                values = tuple(map(self._literal, point.elts))
                if all(_numeric(value) for value in values):
                    old = all(lo <= value < hi for (lo, hi), value in zip(extent, values))
                    new = all(lo <= value + 0.5 < hi for (lo, hi), value in zip(extent, values))
                    if old != new:
                        self._add(node, name, "realrun_positions_in", "The default-frame point selects a different pixel.",
                                  "Convert the old point with X.frame.to_physical(point) before passing it.")
        if not shape or empty is not False or name not in {"bbox", "centroid", "moments"}:
            return
        if (ctor == "realrun.RunSet.from_dense" and any(kw.arg in {None, "frame", "quantum"} for kw in region.keywords)
                or ctor != "realrun.RunSet.from_dense" and len(region.args) + len(region.keywords) != 1):
            rule = "realrun_bbox" if name == "bbox" else "realrun_positions_out"
            self._look(node, name, rule, "Check the returned coordinates under this frame.")
            return
        if name == "bbox":
            self._add(node, name, "realrun_bbox", "The nonempty default-frame box edges move to frame coordinates.",
                      "Use the planned realrun.bbox_index for integer pixel bounds.")
        else:
            self._add(node, name, "realrun_positions_out", "The default-frame result moves from run to frame coordinates.",
                      "Read the frame coordinates directly, or use X.frame.to_run(position) to keep run coordinates.")
        if name == "moments" and len(shape) == 3:
            self._add(node, name, "realrun_ellipsoid", "The 3-D radii use the corrected covariance formula.",
                      "Use the corrected radii and refit limits derived from the legacy radii.")

    def _runset(self, node, ctor, scopes):
        if ctor == "realrun.RunSet.empty":
            dims = self._literal(_argument(node, 0, "ndim"), scopes)
            if type(dims) is int and 1 <= dims <= 3:
                return (), (0,) * dims, True
        if ctor == "realrun.RunSet.from_dense":
            info = self._array(_argument(node, 0, "mask"), scopes)
            if info is not None and 1 <= len(info[0]) <= 3:
                return (), *info
        if ctor == "realrun.RunSet.full":
            value, owner = self._expression(_argument(node, 0, "extent"), scopes)
            if isinstance(value, (ast.List, ast.Tuple)) and 1 <= len(value.elts) <= 3:
                extent = []
                for edge in value.elts:
                    if not isinstance(edge, (ast.List, ast.Tuple)) or len(edge.elts) != 2:
                        break
                    lo, hi = (self._literal(item, owner) for item in edge.elts)
                    if type(lo) is not int or type(hi) is not int or not -2**31 <= lo < hi < 2**31:
                        break
                    extent.append((lo, hi))
                else:
                    shape = tuple(hi - lo for lo, hi in extent)
                    return extent if len(node.args) + len(node.keywords) == 1 else (), shape, False
        return (), (), None

    def _call_notes(self, node, path):
        module, _, name = path.rpartition(".")
        if path in {"fullseye.read_image", "api.read_image", "imgio.load"}:
            is_load = path == "imgio.load"
            kind = _argument(node, 1, "color" if is_load else "data_kind")
            choice = self._literal(kind)
            explicit = any(kw.arg in {"method", "weights"} and not self._is_none(kw.value) for kw in node.keywords)
            if not explicit and choice not in (("color",) if not is_load else (True,)):
                self._add(node, name, "read_image_grey_rounding",
                          "The default colour-to-grey conversion may depend on the installed decoder, including JPEG's luma path.",
                          "Pass method='bt601' for floating-point RGB conversion on both decoders.")
        if name == "quat_rotate_point_3d" and module in {"pose_quat", "fullseye", "api"}:
            quaternion = self._array(_argument(node, 0, "q"))
            if quaternion == ((4,), True):
                self._add(node, name, "zero_quaternion_rotation", "A zero quaternion will raise ValueError in 2.0.0.",
                          "Pass a unit quaternion for rotation, or return the origin explicitly.")
            elif quaternion is None or quaternion[1] is None:
                self._look(node, name, "zero_quaternion_rotation", "Check whether the quaternion can be zero at runtime.")
        if path in {"fullseye.show", "fullseye_view.show", "imgevolve.show"}:
            self._look(node, name, "viewer_default", "Check the visible behavior of the planned default viewer.")
        if path in {"fullseye.search_ops", "fullseye.op_find", "fullseye.list_ops", "api.list_ops",
                    "fullseye.opsearch.search_ops", "opassist.search"}:
            self._look(node, name, "hide_typed_bridges", "Check whether discovery relies on typed bridge entries.")
        if module in _ENGINE_TYPES | _GRAPH_TYPES and name in {
                "load", "save", "from_dict", "to_dict", "save_bundle", "load_bundle"}:
            self._look(node, name, "saved_v2", "Check the file version and the readers of this saved program.")
        if path in {"fullseye.run_pipeline", "api.run_pipeline"}:
            self._look(node, name, "d1_chain_declarations", "Check runtime kinds and connections between stages.")
            self._look(node, name, "output_range", "Check observable clipping, normalization and result dtypes.")
        if module == "acoustics" or module in {"fullseye", "fullseye.ledger"}:
            if name in {"order_spectrum", "angular_resample"}:
                self._order(node, name)
        if module.startswith("fullseye.ledger") and name in _ZERO_CROSSING:
            self._operator(node.func, named=name)

    def _dynamic_dispatch(self, node, scopes=None):
        node, scopes = self._expression(node, scopes)
        if isinstance(node, ast.Subscript):
            return self._name(node.value, scopes) == "fullseye.op"
        if isinstance(node, ast.Call) and self._is_getattr(node, scopes):
            return self._name(node.args[0], scopes) in {
                "fullseye", "api", "algo", "fullseye.op", "fullseye.ledger",
            } and not self._name(node, scopes)
        return False

    def _partial_apply(self, node, scopes=None, depth=0):
        if depth >= MAX_JSON_DEPTH:
            return None
        node, scopes = self._expression(node, scopes)
        if not isinstance(node, ast.Call) or not node.args or self._name(node.func, scopes) != "functools.partial":
            return None
        fn, *args = node.args
        path = self._name(fn, scopes)
        if path in {"fullseye.apply", "api.apply"} or path.startswith("fullseye.op."):
            previous, keywords = [], {}
        elif inherited := self._partial_apply(fn, scopes, depth + 1):
            path, previous, keywords = inherited
        elif self._dynamic_dispatch(fn, scopes):
            return "", None, {}
        else:
            return None
        if previous is None or any(isinstance(arg, ast.Starred) for arg in args) or any(
                kw.arg is None for kw in node.keywords):
            return path, None, {}
        # 部分適用の引数は定義元のスコープで評価する。Bound arguments use their definition scope.
        self.origins.update((arg, scopes) for arg in args)
        self.origins.update((kw.value, scopes) for kw in node.keywords)
        return path, [*previous, *args], keywords | {kw.arg: kw for kw in node.keywords}

    def visit_Call(self, node):
        path = self._name(node.func)
        if not path:
            if partial := self._partial_apply(node.func):
                target, args, keywords = partial
                if args is None:
                    self._operator(None, use=node)
                else:
                    merged = keywords | {kw.arg: kw for kw in node.keywords}
                    effective = ast.copy_location(ast.Call(func=node.func, args=[*args, *node.args],
                                                          keywords=list(merged.values())), node)
                    self._apply(effective, target, partial_call=True)
            elif not isinstance(node.func, ast.Subscript) and self._dynamic_dispatch(node.func):
                self._operator(None, use=node)
        if path:
            self._sort_keywords(node, path)
            self._call_notes(node, path)
        if isinstance(node.func, ast.Name) and node.func.id == "getattr":
            self._sort_name(node, self._name(node))
        if path in _ALGO_LOOKUPS or path == "algo.ALGO_BY_NAME.get":
            self._algorithm(_argument(node, 0, "name"), use=node)
        elif path in {"subprocess.run", "subprocess.call", "subprocess.check_call", "subprocess.check_output",
                       "subprocess.Popen"}:
            self._cli_flags(node)
        elif path in {"fullseye.apply", "api.apply"} or path.startswith("fullseye.op."):
            self._apply(node, path)
        elif path in {"fullseye.run_pipeline", "api.run_pipeline"}:
            self._stages(_argument(node, 1, "stages"))
        elif path in {f"{cls}.from_ops" for cls in _ENGINE_TYPES}:
            self._stages(_argument(node, 0, "ops"), names_only=True)
        elif path in _ENGINE_TYPES:
            self._stages(_argument(node, 0, "stages"))
        elif path in {f"{cls}.from_dict" for cls in _ENGINE_TYPES}:
            doc, _ = self._expression(_argument(node, 0, "d"))
            if isinstance(doc, ast.Dict):
                for key, stages in zip(doc.keys, doc.values):
                    if _value(key) == "stages":
                        self._stages(stages)
        elif path in {f"{cls}.from_dict" for cls in _GRAPH_TYPES}:
            doc, _ = self._expression(_argument(node, 0, "d"))
            if isinstance(doc, ast.Dict):
                for key, nodes in zip(doc.keys, doc.values):
                    if _value(key) == "nodes" and isinstance(nodes, (ast.List, ast.Tuple)):
                        for saved in nodes.elts:
                            if isinstance(saved, ast.Dict):
                                for field, op in zip(saved.keys, saved.values):
                                    if _value(field) == "op":
                                        self._operator(op)
        elif path == "backends_imgtools.it_convert_image_type":
            self._operator(node.func, named=path.rsplit(".", 1)[-1])
        elif path in {"scale.process_tiled", "scale.process_tiled_mt", "scale.process_tiled_memmap"}:
            self._tiling(node)
        elif path.startswith("realrun."):
            name = path.rpartition(".")[2]
            self._realrun(node, name)
        self.generic_visit(node)


def _python_findings(body, file):
    tree = ast.parse(body, filename=file)
    pending = [(tree, 0)]
    count = 0
    while pending:
        node, depth = pending.pop()
        count += 1
        if depth > MAX_JSON_DEPTH or count > _MAX_AST_NODES:
            raise _Skip("ast_limit", f"Python AST exceeds the scan depth ({MAX_JSON_DEPTH}) or node ({_MAX_AST_NODES}) limit")
        pending.extend((child, depth + 1) for child in ast.iter_child_nodes(node))
    scan = _PythonScan(file)
    scan.visit(tree)
    return scan.findings, scan.notes


def _json_items(text, offset):
    """検証済み JSON の各要素の開始位置。Yield value offsets in a validated JSON object or array."""
    is_object = text[offset] == "{"
    decode = json.JSONDecoder().raw_decode
    while True:
        offset += 1
        while text[offset] in " \t\r\n":
            offset += 1
        if text[offset] in "}]":
            return
        key = None
        if is_object:
            key, offset = decode(text, offset)
            while text[offset] in " \t\r\n:":
                offset += 1
        value, end = decode(text, offset)
        yield key, value, offset
        while text[end] in " \t\r\n":
            end += 1
        if text[end] != ",":
            return
        offset = end


def _saved_findings(body, file):
    from engine import _PIPELINE_FILE_KEYS, MAX_PROGRAM_STAGES, load_pipeline_text

    text = body.decode("utf-8")
    doc = loads_untrusted(text, label=file)
    if not isinstance(doc, dict):
        return None
    if "fullseye_graph" in doc:
        from graphengine import FullseyeGraph

        if (type(doc["fullseye_graph"]) is not int or doc["fullseye_graph"] != 1
                or "fullseye_pipeline" in doc or "fullseye_kind" in doc or "stages" in doc):
            raise ValueError("Expected an unambiguous version 1 Fullseye graph")
        nodes = doc.get("nodes")
        if not isinstance(nodes, list) or len(nodes) > MAX_PROGRAM_STAGES:
            raise ValueError(f"Expected a graph with up to {MAX_PROGRAM_STAGES} nodes")
        graph = FullseyeGraph.from_dict(doc)
        if problems := graph.validate():
            raise ValueError(problems[0]["msg"])
        field = "nodes"
        active = {index: n["op"] for index, n in enumerate(nodes)}
    elif doc.get("fullseye_kind") == "pipeline" or "fullseye_pipeline" in doc or (
        doc.keys() <= _PIPELINE_FILE_KEYS and "fullseye_kind" not in doc and isinstance(doc.get("stages"), list)
    ):
        if isinstance(doc.get("stages"), list) and len(doc["stages"]) > MAX_PROGRAM_STAGES:
            raise ValueError(f"Saved pipeline exceeds the limit of {MAX_PROGRAM_STAGES} stages")
        pipeline = load_pipeline_text(body, where=file)
        field = "stages"
        active = {index: stage[0] for index, stage in enumerate(pipeline.to_dict()[field]) if len(stage) == 3}
    else:
        return None

    seq = next(offset for key, _, offset in _json_items(text, len(text) - len(text.lstrip())) if key == field)
    newlines = [index for index, char in enumerate(text) if char == "\n"]
    findings, notes = set(), set()
    for index, (_, raw, offset) in enumerate(_json_items(text, seq)):
        name = active.get(index)
        if not name:
            continue
        change = _op_change(name)
        if not change and name not in _ZERO_CROSSING | {"ncc_locate", "shape_locate"}:
            continue
        if isinstance(raw, (list, dict)):
            _, _, offset = next(item for item in _json_items(text, offset)
                                if item[0] in (None, "op", "name"))
        line = bisect_right(newlines, offset)
        column = offset - (newlines[line - 1] if line else -1)
        if change:
            rule, reason, replacement = change
            if rule == "region_moments_alias":
                replacement = f"In the saved program, replace {_MOMENTS} with {replacement}."
            findings.add(_Finding(file, line + 1, column, rule, name, reason, replacement))
        else:
            rule, reason = ("signed_xld_chain", "Check the legacy LoG before the planned direct crossing.") if (
                name in _ZERO_CROSSING) else ("d4_locate_empty", "Check how this stage receives its template.")
            notes.add(_Finding(file, line + 1, column, rule, name, reason, ""))
    return findings, notes


def _is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


class _Skip(ValueError):
    """走査できない項目の理由コード。Record a reason code for a skipped entry."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _read_file(path, info, remaining):
    limit = min(DEFAULT_MAX_JSON_BYTES, remaining)
    if info.st_size > limit:
        raise _Skip("file_bytes_limit", f"File exceeds the scan limit of {limit} bytes")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as source:
        opened = os.fstat(source.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(opened, info):
            raise _Skip("changed_during_scan", "File changed before it could be read")
        data = source.read(limit + 1)
    if len(data) > limit:
        raise _Skip("file_bytes_limit", f"File exceeds the scan limit of {limit} bytes")
    return data


def _scan(target):
    from engine import MAX_PROGRAM_STAGES

    limits = dict(file_bytes=DEFAULT_MAX_JSON_BYTES, total_bytes=_MAX_TOTAL_BYTES, directory_entries=_MAX_ENTRIES,
                  directory_depth=_MAX_DIRECTORY_DEPTH, ast_nodes=_MAX_AST_NODES,
                  ast_depth=MAX_JSON_DEPTH, json_depth=MAX_JSON_DEPTH, saved_program_stages=MAX_PROGRAM_STAGES)
    report = {"target_version": _TARGET, "checked_rules": sorted(_RULES), "files_checked": 0,
              "findings": [], "notes": [], "errors": [], "limitations": list(_LIMITATIONS), "scan_limits": limits,
              "unchecked_rules": [], "unchecked_rule_count": None, "unchecked_ledger_rows": [], "skipped_entries": {}}
    findings, notes, skips = set(), set(), Counter()
    errors = report["errors"]

    def problem(file, exc, reason):
        skips[reason] += 1
        errors.append({"file": str(file), "line": getattr(exc, "lineno", None),
                       "reason": getattr(exc, "msg", str(exc)), "code": reason})

    def finish():
        report["findings"] = [asdict(finding) for finding in sorted(findings)]
        reported = {(row.file, row.line, row.change) for row in findings}
        report["notes"] = [asdict(note) for note in sorted(notes)
                           if (note.file, note.line, note.change) not in reported]
        report["skipped_entries"] = dict(sorted(skips.items()))
        report["complete"] = report["unchecked_rule_count"] == 0 and not (errors or skips or report["notes"])
        report["exit_code"] = 1 if findings else 0 if report["complete"] else 3
        return report

    try:
        rows = _ledger_rows()
        report["unchecked_rules"] = sorted(rows.keys() - _RULES)
        how = _how_announced()
        report["unchecked_ledger_rows"] = [{"id": key, "item": rows[key], "announced": how.get(key)}
                                           for key in report["unchecked_rules"]]
        report["unchecked_rule_count"] = len(report["unchecked_rules"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        problem("2.0 change ledger", exc, "ledger_unavailable")
        return finish()

    try:
        root = Path(os.path.abspath(target))
        if root.drive.startswith("\\\\"):
            raise _Skip("nonlocal_path", "Choose a local path for upgrade-check")
        cwd = Path.cwd()
        # 作業ディレクトリより上は既に OS が解決済み。 / The OS has already resolved the working directory.
        parents = [path for path in root.parents if not root.is_relative_to(cwd) or path.is_relative_to(cwd)]
        for path in (*reversed(parents), root):
            info = path.lstat()
            if _is_link(info):
                raise _Skip("link", f"Cannot scan through a symbolic link or reparse point: {path}")
    except (OSError, ValueError) as exc:
        problem(target, exc, exc.code if isinstance(exc, _Skip) else "unreadable_path")
        return finish()

    pending = [(root, info, 0)]
    remaining = _MAX_TOTAL_BYTES
    entries_left = _MAX_ENTRIES
    while pending:
        path, info, depth = pending.pop()
        try:
            if _is_link(info):
                raise _Skip("link", "Symbolic links and reparse points are skipped")
            if stat.S_ISDIR(info.st_mode):
                if depth >= _MAX_DIRECTORY_DEPTH:
                    raise _Skip("directory_depth_limit", f"Directory exceeds the scan depth limit of {_MAX_DIRECTORY_DEPTH}")
                children = []
                with os.scandir(path) as directory:
                    for entry in directory:
                        entries_left -= 1
                        if entries_left < 0:
                            break
                        if entry.name.startswith("."):
                            skips["hidden"] += 1
                        elif entry.name == "__pycache__" or Path(entry.name).suffix.lower() in {".pyc", ".pyo"}:
                            skips["bytecode_cache"] += 1
                        else:
                            child = Path(entry.path)
                            try:
                                children.append((child, child.lstat(), depth + 1))
                            except OSError as exc:
                                problem(child, exc, "unreadable_path")
                if entries_left < 0:
                    problem(path, ValueError(f"Directory scan exceeds the limit of {_MAX_ENTRIES} entries"),
                            "directory_entries_limit")
                    if pending or children:
                        skips["entry_budget_pending"] += len(pending) + len(children)
                    break
                pending.extend(sorted(children, key=lambda item: item[0].name, reverse=True))
                continue
            suffix = path.suffix.lower()
            if suffix not in _SUFFIXES:
                if depth == 0:
                    raise _Skip("unsupported_suffix", "Expected a Python script, a saved Fullseye JSON program or a directory")
                skips["unsupported_suffix"] += 1
                continue
            if not stat.S_ISREG(info.st_mode):
                raise _Skip("not_regular", "Only regular files can be inspected")
            if remaining <= 0 or (info.st_size <= DEFAULT_MAX_JSON_BYTES and info.st_size > remaining):
                problem(path, ValueError(f"Project scan exceeds the total limit of {_MAX_TOTAL_BYTES} bytes"),
                        "total_bytes_limit")
                if pending:
                    skips["byte_budget_pending"] += len(pending)
                break
            body = _read_file(path, info, remaining)
            remaining -= len(body)
            if suffix == ".json":
                result = _saved_findings(body, str(path))
                if result is None:
                    if depth == 0:
                        raise _Skip("unrelated_json", "JSON file is not a supported Fullseye pipeline or graph")
                    skips["unrelated_json"] += 1
                    continue
                found, review = result
                findings.update(found)
                notes.update(review)
            else:
                result, review = _python_findings(body, str(path))
                findings.update(result)
                notes.update(review)
            report["files_checked"] += 1
        except (OSError, SyntaxError, ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
            if isinstance(exc, _Skip):
                reason = exc.code
            elif isinstance(exc, OSError):
                reason = "unreadable_path"
            else:
                reason = "invalid_json" if path.suffix.lower() == ".json" else "invalid_python"
            problem(path, exc, reason)
    return finish()


def _add_arguments(parser):
    parser.add_argument("path", help="Python script, project directory or saved Fullseye JSON program")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--format", choices=("text", "json"), default="text", help="output format")
    output.add_argument("--json", dest="format", action="store_const", const="json", help="emit JSON")
    return parser


def _printable(text):
    return text if text.isprintable() else repr(text)


def _main(args):
    report = _scan(args.path)
    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        print(f"Fullseye {_TARGET} upgrade check inspected {report['files_checked']} file(s).")
        for row in report["findings"]:
            print(f"{_printable(row['file'])}:{row['line']}:{row['column']} [{row['change']}] {_printable(row['use'])}")
            print(f"  {_printable(row['reason'])} {_printable(row['replacement'])}")
        how = {row["id"]: row["announced"] for row in report["unchecked_ledger_rows"]}
        later = {key for key, way in how.items() if way in ("needs_another_way", "additive")}
        for title, rows in (("Look here (manual review):", [row for row in report["notes"] if row["change"] not in later]),
                            ("Not part of 2.0.0. Nothing to change here now:",
                             [row for row in report["notes"] if row["change"] in later])):
            if rows:
                print(title)
            for row in rows:
                print(f"{_printable(row['file'])}:{row['line']}:{row['column']} [{row['change']}] {_printable(row['use'])}")
                print(f"  {_printable(row['reason'])}")
        for row in report["errors"]:
            line = f":{row['line']}" if row["line"] is not None else ""
            print(f"{_printable(row['file'])}{line}: scan incomplete. {_printable(row['reason'])}")
        if not report["findings"]:
            scope = "with complete rule coverage" if report["complete"] else "among the checks run. Coverage is incomplete"
            print(f"No migration findings {scope}.")
        print("Rules checked include " + ", ".join(report["checked_rules"]) + ".")
        if report["unchecked_rule_count"] is None:
            print("Unchecked ledger rows could not be determined.")
        else:
            print(f"Unchecked ledger rows ({report['unchecked_rule_count']}).")
            for title, way in (("A warning at run time tells of these", "runtime_warning"),
                               ("Not decided, so not part of 2.0.0", "needs_another_way"),
                               ("Additions, which change no existing use", "additive")):
                rows = [row for row in report["unchecked_ledger_rows"] if row["announced"] == way]
                if rows:
                    print(f"{title} ({len(rows)}).")
                for row in rows:
                    print(f"  {row['id']} ({row['item']})")
        print("Scan limits: " + ", ".join(f"{key}={value}" for key, value in report["scan_limits"].items()) + ".")
        print("Skipped entries: " + (", ".join(f"{key}={count}" for key, count in report["skipped_entries"].items())
                                     or "none") + ".")
        for limitation in report["limitations"]:
            print(limitation)
    return report["exit_code"]


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage()
        self.exit(3, f"{self.prog}: {message}\n")


def _cli(argv):
    parser = _add_arguments(_Parser(prog="fullseye upgrade-check",
                                    description="Inspect migration uses without running user code.",
                                    epilog="Exit 0 means a complete scan with no findings, 1 means findings, "
                                           "and 3 means incomplete coverage with no findings."))
    return _main(parser.parse_args(argv))
