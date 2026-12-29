"""利用者のコードを実行しない移行検査。Inspect migration uses without running user code."""

import argparse
import ast
from bisect import bisect_right
from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import stat

from json_safety import MAX_JSON_DEPTH
from json_strict import DEFAULT_MAX_JSON_BYTES, loads_untrusted

_TARGET = "2.0.0"
_MAX_TOTAL_BYTES = 16 * DEFAULT_MAX_JSON_BYTES
_MAX_ENTRIES = 8192
_MAX_DIRECTORY_DEPTH = 16
_MAX_AST_NODES = 100_000
_SUFFIXES = frozenset({".py", ".pyw", ".json"})
_LIMITATIONS = (
    "Checks direct Python imports and supported literal calls, plus saved linear pipelines and graphs. "
    "It assumes ordinary 1.x defaults and does not resolve computed names, re-exports, wildcard imports, "
    "rebound names, dynamic arguments or control flow.",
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
}
_ALGO_LOOKUPS = frozenset({"algo.run_algo", "algo.find_algo", "algo.py_fn", "fullseye.run_algo",
                           "fullseye.find_algo", "fullseye.algo_to_c", "fullseye.algo_to_python",
                           "api.run_algo", "api.find_algo", "api.algo_to_c", "api.algo_to_python"})
_CLI_FLAGS = {("fullseye", "ops"): {"--sort": "--data-kind"},
              ("fullseye-rag", "search"): {"--in-sort": "--in-kind", "--out-sort": "--out-kind"}}
_MOMENTS = "moments_region_2nd_invar"
_CONVERSION = frozenset({"convert_image_type", "it_convert_image_type"})
_OP_CHANGES = {
    _MOMENTS: ("region_moments_alias", "The named region moments alias is removed.", "moments_region_2nd"),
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


def _value(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        child = node.operand
        if isinstance(child, ast.Constant) and type(child.value) in (int, float):
            return -child.value if isinstance(node.op, ast.USub) else child.value
    return None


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
        self.scopes = []

    def _add(self, node, use, rule, reason, replacement):
        self.findings.add(_Finding(self.file, node.lineno, node.col_offset + 1, rule, use, reason, replacement))

    def _name(self, node):
        parts = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        if isinstance(node, ast.Name):
            for _, names in reversed(self.scopes):
                if "*" in names:
                    return ""
                if node.id in names:
                    target = names[node.id]
                    return _qualified(".".join((target, *reversed(parts)))) if target else ""
        return ""

    def _scope(self, body, args=None, *, kind):
        previous = self.scopes
        # 関数と内側のクラスは、クラス属性を外側のローカル変数として読まない。
        # A class namespace does not supply lexical locals to nested scopes.
        self.scopes = [scope for scope in previous if scope[0] != "class"]
        self.scopes.append((kind, _Bindings(body, args).names))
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

    def _algorithm(self, node):
        from algo import _DEPRECATED_ALGO_NAMES

        name = _value(node)
        if isinstance(name, str) and (replacement := _DEPRECATED_ALGO_NAMES.get(name)):
            self._add(node, name, "algo_aliases", "The legacy algorithm name is removed.", f"Use {replacement}.")

    def visit_Subscript(self, node):
        if isinstance(node.ctx, ast.Load):
            path = self._name(node.value)
            if path == "algo.ALGO_BY_NAME":
                self._algorithm(node.slice)
            elif path == "fullseye.op":
                self._operator(node.slice)
        self.generic_visit(node)

    def _operator(self, node, *, named=None):
        name = named if named is not None else _value(node)
        if isinstance(name, str) and (change := _op_change(name)):
            rule, reason, replacement = change
            self._add(node, name, rule, reason, f"Use {replacement}." if rule == "region_moments_alias" else replacement)

    def _sort_keywords(self, node, path):
        module, _, name = path.rpartition(".")
        fields = _SORT_KEYWORDS.get(module, {})
        for keyword in node.keywords:
            old = keyword.arg
            if old is None:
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

        if path in {"fullseye.from_jsonable", "fullseye.jsonio.from_jsonable"}:
            env = _argument(node, 0, "env")
            if isinstance(env, ast.Dict) and {"version", "payload"} <= {_value(key) for key in env.keys}:
                for key in env.keys:
                    if _value(key) == "fullseye_sort":
                        self._add(key, "fullseye_sort", "sort_names", "The legacy envelope tag retires.",
                                  "Use the fullseye_data_kind envelope tag.")

    def _cli_flags(self, node):
        command = _argument(node, 0, "args")
        if not isinstance(command, (ast.List, ast.Tuple)) or len(command.elts) < 2:
            return
        executable, subcommand = map(_value, command.elts[:2])
        flags = _CLI_FLAGS.get((executable, subcommand), {})
        for arg in command.elts[2:]:
            value = _value(arg)
            if value == "--" or isinstance(arg, ast.Starred):
                break
            if isinstance(value, str):
                flag, _, _ = value.partition("=")
                if replacement := flags.get(flag):
                    self._add(arg, flag, "sort_names", "The legacy data-kind CLI flag is removed.",
                              f"Use {replacement} in the {executable} {subcommand} command.")

    def _apply(self, call, path):
        if path.startswith("fullseye.op."):
            name = path.removeprefix("fullseye.op.")
            self._operator(call.func, named=name)
            first_knob = 1
        else:
            op = _argument(call, 1, "name")
            name = _value(op)
            self._operator(op)
            first_knob = 2
        if not isinstance(name, str) or any(
            kw.arg in (None, "audit_sink", "execution_context") or (
                kw.arg == "on_error" and not (isinstance(kw.value, ast.Constant) and kw.value.value is None)
            ) for kw in call.keywords
        ) or first_knob == 2 and len(call.args) > 6:
            return
        for index, key in enumerate(("a", "b"), first_knob):
            arg = _argument(call, index, key)
            value = _value(arg)
            if (type(value) is float and math.isfinite(value) or type(value) is int) and not 0 <= value <= 1:
                from api import find_op

                if find_op(name) is not None:
                    self._add(arg, f"{name}({key}=…)", "strict_empty_fallback",
                              "An out-of-range legacy knob is clamped by the implicit 1.x fallback. "
                              "The new default refuses it.",
                              f"Pass {key}={int(value > 1)} to preserve the clamped knob, or choose on_error='fallback'.")

    def _tiling(self, node):
        fn = _argument(node, 0, "fn")
        if not isinstance(fn, ast.Subscript) or self._name(fn.value) != "ops.RT":
            return
        name = _value(fn.slice)
        if not isinstance(name, str):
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
        region = _argument(node, 0, "X")
        if not isinstance(region, ast.Call) or len(node.args) > 1:
            return
        ctor = self._name(region.func).replace("realrun.runset.", "realrun.", 1)
        if name == "centroid" and ctor == "realrun.RunSet.empty" and len(region.args) + len(region.keywords) == 1:
            dims = _value(_argument(region, 0, "ndim"))
            if type(dims) is int and 1 <= dims <= 3:
                self._add(node, name, "realrun_centroid_empty", "The empty scalar centroid becomes NaN coordinates.",
                          "Use np.isnan(center).all() after migration.")
        if ctor != "realrun.RunSet.full" or len(region.args) + len(region.keywords) != 1:
            return
        value = _argument(region, 0, "extent")
        if not isinstance(value, (ast.List, ast.Tuple)) or not 1 <= len(value.elts) <= 3:
            return
        for edge in value.elts:
            if not isinstance(edge, (ast.List, ast.Tuple)) or len(edge.elts) != 2:
                return
            lo, hi = map(_value, edge.elts)
            if type(lo) is not int or type(hi) is not int or lo >= hi:
                return
        if name == "bbox":
            self._add(node, name, "realrun_bbox", "The nonempty default-frame box edges move to frame coordinates.",
                      "Use the planned realrun.bbox_index for integer pixel bounds.")
        else:
            self._add(node, name, "realrun_positions_out", "The default-frame result moves from run to frame coordinates.",
                      "Read the frame coordinates directly, or use X.frame.to_run(position) to keep run coordinates.")
        if name == "moments" and len(value.elts) == 3:
            self._add(node, name, "realrun_ellipsoid", "The 3-D radii use the corrected covariance formula.",
                      "Use the corrected radii and refit limits derived from the legacy radii.")

    def visit_Call(self, node):
        path = self._name(node.func)
        if path:
            self._sort_keywords(node, path)
        if path in _ALGO_LOOKUPS or path == "algo.ALGO_BY_NAME.get":
            self._algorithm(_argument(node, 0, "name"))
        elif path in {"subprocess.run", "subprocess.call", "subprocess.check_call", "subprocess.check_output",
                       "subprocess.Popen"}:
            self._cli_flags(node)
        elif path in {"fullseye.apply", "api.apply"} or path.startswith("fullseye.op."):
            self._apply(node, path)
        elif path in {"fullseye.run_pipeline", "api.run_pipeline"}:
            stages = _argument(node, 1, "stages")
            if isinstance(value := _value(stages), str):
                for name in (part.strip() for part in value.split(",")):
                    self._operator(stages, named=name)
            else:
                for op in _stage_nodes(stages):
                    self._operator(op)
        elif path == "backends_imgtools.it_convert_image_type":
            self._operator(node.func, named=path.rsplit(".", 1)[-1])
        elif path in {"scale.process_tiled", "scale.process_tiled_mt", "scale.process_tiled_memmap"}:
            self._tiling(node)
        elif path.rpartition(".")[0] in {"realrun", "realrun.family", "realrun.region"}:
            name = path.rpartition(".")[2]
            if name in {"bbox", "centroid", "moments"}:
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
            raise ValueError(f"Python AST exceeds the scan depth ({MAX_JSON_DEPTH}) or node ({_MAX_AST_NODES}) limit")
        pending.extend((child, depth + 1) for child in ast.iter_child_nodes(node))
    scan = _PythonScan(file)
    scan.visit(tree)
    return scan.findings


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

    if not any(_op_change(name) for name in active.values()):
        return set()
    seq = next(offset for key, _, offset in _json_items(text, len(text) - len(text.lstrip())) if key == field)
    newlines = [index for index, char in enumerate(text) if char == "\n"]
    findings = set()
    for index, (_, raw, offset) in enumerate(_json_items(text, seq)):
        name = active.get(index)
        if not name or not (change := _op_change(name)):
            continue
        if isinstance(raw, (list, dict)):
            _, _, offset = next(item for item in _json_items(text, offset)
                                if item[0] in (None, "op", "name"))
        line = bisect_right(newlines, offset)
        column = offset - (newlines[line - 1] if line else -1)
        rule, reason, replacement = change
        if rule == "region_moments_alias":
            replacement = f"In the saved program, replace {_MOMENTS} with {replacement}."
        findings.add(_Finding(file, line + 1, column, rule, name, reason, replacement))
    return findings


def _is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _read_file(path, info, remaining):
    limit = min(DEFAULT_MAX_JSON_BYTES, remaining)
    if info.st_size > limit:
        raise ValueError(f"File exceeds the scan limit of {limit} bytes")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as source:
        opened = os.fstat(source.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(opened, info):
            raise ValueError("File changed before it could be read")
        data = source.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"File exceeds the scan limit of {limit} bytes")
    return data


def _scan(target):
    report = {"target_version": _TARGET, "checked_rules": sorted(_RULES), "files_checked": 0,
              "findings": [], "errors": [], "limitations": list(_LIMITATIONS)}
    findings = set()
    errors = report["errors"]

    def problem(file, exc):
        errors.append({"file": str(file), "line": getattr(exc, "lineno", None),
                       "reason": getattr(exc, "msg", str(exc))})

    try:
        root = Path(os.path.abspath(target))
        if root.drive.startswith("\\\\"):
            raise ValueError("Choose a local path for upgrade-check")
        cwd = Path.cwd()
        # 作業ディレクトリより上は既に OS が解決済み。 / The OS has already resolved the working directory.
        parents = [path for path in root.parents if not root.is_relative_to(cwd) or path.is_relative_to(cwd)]
        for path in (*reversed(parents), root):
            info = path.lstat()
            if _is_link(info):
                raise ValueError(f"Cannot scan through a symbolic link or reparse point: {path}")
    except (OSError, ValueError) as exc:
        problem(target, exc)
        return report

    pending = [(root, info, 0)]
    remaining = _MAX_TOTAL_BYTES
    entries_left = _MAX_ENTRIES
    while pending:
        path, info, depth = pending.pop()
        try:
            if _is_link(info):
                raise ValueError("Symbolic links and reparse points are skipped")
            if stat.S_ISDIR(info.st_mode):
                if depth >= _MAX_DIRECTORY_DEPTH:
                    raise ValueError(f"Directory exceeds the scan depth limit of {_MAX_DIRECTORY_DEPTH}")
                children = []
                with os.scandir(path) as directory:
                    for entry in directory:
                        entries_left -= 1
                        if entries_left < 0:
                            break
                        if not entry.name.startswith(".") and entry.name != "__pycache__":
                            child = Path(entry.path)
                            try:
                                children.append((child, child.lstat(), depth + 1))
                            except OSError as exc:
                                problem(child, exc)
                if entries_left < 0:
                    problem(path, ValueError(f"Directory scan exceeds the limit of {_MAX_ENTRIES} entries"))
                    break
                pending.extend(sorted(children, key=lambda item: item[0].name, reverse=True))
                continue
            suffix = path.suffix.lower()
            if suffix not in _SUFFIXES:
                if depth == 0:
                    raise ValueError("Expected a Python script, a saved Fullseye JSON program or a directory")
                continue
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("Only regular files can be inspected")
            if remaining <= 0 or (info.st_size <= DEFAULT_MAX_JSON_BYTES and info.st_size > remaining):
                problem(path, ValueError(f"Project scan exceeds the total limit of {_MAX_TOTAL_BYTES} bytes"))
                break
            body = _read_file(path, info, remaining)
            remaining -= len(body)
            result = _saved_findings(body, str(path)) if suffix == ".json" else _python_findings(body, str(path))
            if result is None:
                if depth == 0:
                    raise ValueError("JSON file is not a supported Fullseye pipeline or graph")
                continue
            findings.update(result)
            report["files_checked"] += 1
        except (OSError, SyntaxError, ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
            problem(path, exc)

    report["findings"] = [asdict(finding) for finding in sorted(findings)]
    return report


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
        for row in report["errors"]:
            line = f":{row['line']}" if row["line"] is not None else ""
            print(f"{_printable(row['file'])}{line}: scan incomplete. {_printable(row['reason'])}")
        if not report["findings"]:
            print("No migration findings in the inspected files.")
        print("Rules checked include " + ", ".join(report["checked_rules"]) + ".")
        for limitation in report["limitations"]:
            print(limitation)
    return int(bool(report["findings"] or report["errors"]))


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage()
        self.exit(1, f"{self.prog}: {message}\n")


def _cli(argv):
    parser = _add_arguments(_Parser(prog="fullseye upgrade-check",
                                    description="Inspect migration uses without running user code."))
    return _main(parser.parse_args(argv))
