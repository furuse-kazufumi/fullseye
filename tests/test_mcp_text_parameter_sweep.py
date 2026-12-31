# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""文字列を受ける台帳引数の検査 / Audit ledger parameters that accept text."""

import ast
import inspect
import json
import re
import textwrap
from functools import lru_cache
from itertools import takewhile
from pathlib import Path

import argcheck
import opassist
import pytest


_ROOT = Path(__file__).resolve().parents[1]


# 後段の数値検査で文字列を拒否 / These guards route text to rejection in a subsequent numeric check.
_INDIRECT_REJECTIONS = {
    ("arm_scene_write", "leave_out"),  # 組 (部品, 物) の並び。文字列 1 つは断るだけ / Pairs of names; one text is only refused.
    ("energy_radii", "fractions"),
    ("flat_field_correct", "dark"),
    ("itof_unwrap_error_rate", "phase_sigma_rad"),
    ("laser_line_coherent", "height_um"),
    ("pixel_shift_capture", "shifts"),
    ("thin_film_rgb", "under_layers"),  # 要素内の材料名 / Material names are nested inside layer pairs.
}


def _string_choices(node, namespace):
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return bool(node.elts) and all(
            isinstance(item, ast.Constant) and isinstance(item.value, str) for item in node.elts
        )
    if isinstance(node, ast.Name):
        values = namespace.get(node.id)
        return isinstance(values, (dict, list, tuple, set, frozenset)) and bool(values) and all(
            isinstance(item, str) for item in values
        )
    return False


def _parameter_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id == "str" and len(node.args) == 1:
            return _parameter_name(node.args[0])
        if isinstance(node.func, ast.Attribute) and node.func.attr in {"lower", "upper", "casefold", "strip"}:
            return _parameter_name(node.func.value)
    return None


_MESSAGE_ONLY = (argcheck.argument_repr, argcheck.describe_argument)


@lru_cache(maxsize=None)
def _source_evidence(fn, depth=2):
    evidence = {}
    tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
    nodes = list(ast.walk(tree))
    rejected_checks = {
        id(check) for node in nodes
        if isinstance(node, ast.If) and isinstance(node.body[0], ast.Raise)
        for term in (node.test.values if isinstance(node.test, ast.BoolOp)
                     and isinstance(node.test.op, ast.Or) else [node.test])
        for check in [term] if isinstance(check, ast.Call)
    }
    for node in nodes:
        if isinstance(node, ast.Compare):
            operands = [node.left, *node.comparators]
            for left, right, comparison in zip(operands, operands[1:], node.ops):
                if isinstance(comparison, (ast.Eq, ast.NotEq, ast.In, ast.NotIn)):
                    if _string_choices(right, fn.__globals__):
                        evidence[_parameter_name(left)] = ast.unparse(node)
                    if isinstance(comparison, (ast.Eq, ast.NotEq)) and _string_choices(left, fn.__globals__):
                        evidence[_parameter_name(right)] = ast.unparse(node)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "isinstance" and len(node.args) == 2:
                types = node.args[1].elts if isinstance(node.args[1], ast.Tuple) else [node.args[1]]
                if (id(node) not in rejected_checks
                        and any(isinstance(t, ast.Name) and t.id == "str" for t in types)):
                    evidence[_parameter_name(node.args[0])] = ast.unparse(node)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in {"lower", "upper", "casefold", "strip", "encode", "startswith", "endswith"}:
                if isinstance(node.func.value, ast.Name):
                    evidence[node.func.value.id] = ast.unparse(node)
        if depth and isinstance(node, ast.Call):
            callee = None
            if isinstance(node.func, ast.Name):
                callee = fn.__globals__.get(node.func.id)
            elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                module = fn.__globals__.get(node.func.value.id)
                if inspect.ismodule(module):
                    callee = vars(module).get(node.func.attr)
            if callee in _MESSAGE_ONLY:                       # writes the value into an error text and checks nothing
                continue
            if not inspect.isfunction(callee) or Path(callee.__code__.co_filename).resolve().parent != _ROOT:
                continue
            # 実引数を仮引数へ対応 / Match directly forwarded positional and keyword arguments.
            positional = takewhile(lambda arg: not isinstance(arg, ast.Starred), node.args)
            params = inspect.signature(callee).parameters
            positional_names = (p.name for p in params.values()
                                if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD))
            forwards = list(zip(positional_names, positional)) + [(kw.arg, kw.value) for kw in node.keywords]
            if not any(isinstance(arg, ast.Name) for _, arg in forwards):
                continue
            downstream = _source_evidence(callee, depth - 1)
            for param, arg in forwards:
                if param in params and param in downstream and isinstance(arg, ast.Name):
                    evidence.setdefault(arg.id, f"{callee.__name__}: {downstream[param]}")
    return evidence


def _documented_text(fn, name):
    doc = inspect.getdoc(fn) or ""
    entry = re.compile(r"^(?P<indent> *)(?:\:param +)?(?P<names>\w+(?: */ *\w+)*) *[:：] *(?P<body>.+)")
    lines = doc.splitlines()
    for index, line in enumerate(lines):
        match = entry.match(line)
        if match and name in re.split(r" */ *", match["names"]):
            body = [match["body"]]
            for continuation in lines[index + 1:]:
                if (not continuation.strip() or entry.match(continuation)
                        or not continuation.startswith(match["indent"] + " ")):
                    break
                body.append(continuation)
            if re.match(r"(?:list|tuple|dict)\b", body[0]):
                return False
            return bool(re.search(r"^\s*`{0,2}(?:str|string|text)\b|"
                                  r'^[{(]\s*["\x27]|\b(?:string|text|material name)\b|文字列|材料名',
                                  " ".join(body), re.I))
    return False


def _misclassified_text():
    ledger_path = _ROOT / "docs/mcp_isolated_ops.json"
    isolated = json.loads(ledger_path.read_text(encoding="utf-8"))["ops"]
    problems = []
    for op in opassist.known_ops():
        fn = opassist._ledger_entry(op)[1]["func"]
        signature = inspect.signature(fn)
        source = _source_evidence(fn, depth=0)
        isolated_kinds = {row["name"]: row["kind"] for row in isolated.get(op, {}).get("params", [])}
        for spec in opassist.param_spec(op):
            name, kind = spec["name"], spec["kind"]
            if not {kind, isolated_kinds.get(name)} & {"number", "int"}:
                continue
            if (op, name) in _INDIRECT_REJECTIONS:
                continue
            p = signature.parameters[name]
            if isinstance(p.default, str) or spec.get("choices") or kind.startswith("text"):
                reason = "default, choices or ledger kind"
            elif name in source:
                reason = source[name]
            elif spec["required"] and name in _source_evidence(fn):
                reason = _source_evidence(fn)[name]
            elif _documented_text(fn, name):
                reason = "parameter documentation"
            else:
                continue
            problems.append((op, name, reason))
    return problems


def test_no_text_parameter_is_typed_only_as_a_number():
    assert not (problems := _misclassified_text()), problems


@pytest.mark.parametrize(("op", "parameter"), [
    ("vx_remap", "interpolation"), ("qft2", "side"),
    ("underwater_inspection_image", "water_type"), ("register_cross", "dst_kind"),
    ("bend_singlet", "index"), ("kendama_params", "cd"),
])
def test_sweep_follows_text_parameters_into_helpers(op, parameter):
    fn = opassist._ledger_entry(op)[1]["func"]
    assert parameter in _source_evidence(fn)
