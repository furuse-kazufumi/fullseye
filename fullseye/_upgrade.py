# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""確実な演算子名だけを元の位置で更新する。 / Upgrade statically known operator names in place."""
from __future__ import annotations

import argparse
import ast
import difflib
import io
import json
import os
import re
import stat
import tempfile
import tokenize
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from shutil import copymode

from fullseye._name_upgrades import routes

_NEWLINE = re.compile(r"\r\n|\r|\n")
_STRING = re.compile(r"(?i)[ru]?('''|\"\"\"|'|\")(.*)\1", re.DOTALL)
_SUFFIXES = {".py", ".ipynb", ".json"}
_PIPELINE_KEYS = {"fullseye_pipeline", "fullseye_kind", "version", "created_by", "name",
                  "stages", "directives", "input", "pinned"}
_FLIP = {"a": "b", "b": "a"}
_JSON_CHAR = re.compile(r"\\[uU][dD][89aAbB][0-9a-fA-F]{2}\\[uU][dD][c-fC-F][0-9a-fA-F]{2}|\\(?:u[0-9a-fA-F]{4}|.)|[^\\]")


@dataclass(frozen=True, order=True)
class Edit:
    """文字位置での変更。 / An edit addressed by character offset."""

    start: int
    end: int
    value: str


def _replace(text, edits):
    cursor = 0
    pieces = []
    for edit in sorted(set(edits)):
        if edit.start < cursor:
            raise ValueError("Overlapping operator-name edits")
        pieces.extend((text[cursor:edit.start], edit.value))
        cursor = edit.end
    return "".join((*pieces, text[cursor:]))


def _literal(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _review_route(route):
    if route.keep is None:
        return "no verified name keeps today's result"
    if route.same_answer:
        return f"check the input and execution route before changing to {route.keep}"
    return f"changing to {route.keep} changes results"


def _item(call, position, key):
    return call.args[position] if len(call.args) > position else next(
        (kw.value for kw in call.keywords if kw.arg == key), None)


def _expanded(call):
    return any(isinstance(arg, ast.Starred) for arg in call.args) or any(k.arg is None for k in call.keywords)


class _Python:
    """束縛が一意な直接 import とリテラルだけを編集する。 / Edit direct imports with unique bindings and literal names."""

    def __init__(self, text, table, *, notebook=False):
        self.text = text
        self.table = table
        self.starts = [0, *(m.end() for m in _NEWLINE.finditer(text))]
        self.lines = _NEWLINE.sub("\n", text).split("\n")
        self.tree = ast.parse(text)
        self.nodes = list(ast.walk(self.tree))
        self.parents = {child: node for node in self.nodes for child in ast.iter_child_nodes(node)}
        self.edits = []
        self.reviews = set()
        self.modules = {}
        self.direct = {}
        self.unsafe = set()
        self.foreign = set()
        self.notebook = notebook
        self.wildcard = False
        self._bindings()

    def _offset(self, line, byte):
        return self.starts[line - 1] + len(self.lines[line - 1].encode("utf-8")[:byte].decode("utf-8"))

    def _span(self, node):
        return self._offset(node.lineno, node.col_offset), self._offset(node.end_lineno, node.end_col_offset)

    def _review(self, node, message):
        self.reviews.add((node.lineno, message))

    def _bindings(self):
        counts = Counter()
        imports = []
        dynamic = False
        for node in self.nodes:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    binding = alias.asname or alias.name.split(".")[0]
                    counts[binding] += 1
                    imports.append((node, alias, binding))
                    dynamic |= alias.name == "*"
            elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                counts[node.id] += 1
            elif isinstance(node, ast.arg):
                counts[node.arg] += 1
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler,
                                   ast.MatchAs, ast.MatchStar)):
                counts[node.name] += 1
            elif isinstance(node, ast.MatchMapping):
                counts[node.rest] += 1
            elif isinstance(node, (ast.Global, ast.Nonlocal)):
                counts.update(node.names)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                dynamic |= node.func.id in {"exec", "eval", "globals", "locals", "vars"}
        for node, alias, binding in imports:
            stable = not dynamic and counts[binding] == 1 and node in self.tree.body
            if isinstance(node, ast.Import):
                if alias.name == "fullseye":
                    if stable:
                        self.modules[binding] = node
                    else:
                        self.unsafe.add(binding)
                elif stable:
                    self.foreign.add(binding)
            elif node.module == "fullseye" and not node.level:
                self.wildcard |= alias.name == "*"
                if stable:
                    self.direct[binding] = (node, alias)
                else:
                    self.unsafe.add(binding)
                    if alias.name in self.table:
                        self._review(alias, f"{alias.name}: import is conditional, shadowed or dynamically accessible")
        for name in self.nodes:
            if not isinstance(name, ast.Name) or name.id not in self.modules:
                continue
            parent = self.parents[name]
            if isinstance(parent, ast.Attribute) and isinstance(parent.ctx, ast.Load) and parent.attr != "__dict__":
                continue
            # getattr は候補を報告するがモジュールを書き換えない。 / Report getattr without treating it as a write.
            if (isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name)
                    and parent.func.id in {"getattr", "hasattr"} and not counts[parent.func.id]
                    and parent.args and parent.args[0] is name):
                continue
            self.unsafe.add(name.id)
        if self.modules.keys() & self.unsafe:
            # 別の import 名でも同じモジュールが見える。 / Module mutations affect every alias.
            self.unsafe.update(self.modules)
            self.unsafe.update(self.direct)

    def _target(self, node):
        if isinstance(node, ast.Name) and node.id in self.direct and node.id not in self.unsafe:
            statement, alias = self.direct[node.id]
            if node.lineno > statement.end_lineno:
                return alias.name
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            base = node.value.id
            if base in self.modules and base not in self.unsafe and node.lineno > self.modules[base].end_lineno:
                return node.attr
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute):
            if isinstance(node.value.value, ast.Name) and self._target(node.value) == "op":
                return node.attr
        if isinstance(node, ast.Attribute) and node.attr == "from_ops" and self._target(node.value) == "FullseyeEngine":
            return "FullseyeEngine.from_ops"
        return None

    def _attribute(self, node, name, keep):
        _, end = self._span(node)
        start = end - len(name)
        return Edit(start, end, keep) if self.text[start:end] == name else None

    def _strings(self, node, *, pipeline=False, equal_defaults=True, call=None):
        name = _literal(node)
        if name is None:
            self._review(node or call, "Computed operator name or pipeline. Review manually")
            return
        start, end = self._span(node)
        match = _STRING.fullmatch(self.text[start:end])
        exact = match is not None and match[2] == name
        parts = re.finditer(r"[^,]+", name) if pipeline else re.finditer(r".+", name, re.DOTALL)
        for part in parts:
            old = part[0].strip() if pipeline else part[0]
            route = self.table.get(old)
            if not route:
                continue
            knobs = []
            if route.swap:
                knobs = self._knob_call(call, 2) if call and not pipeline else ([] if equal_defaults else None)
            if not route.rewriteable:
                self._review(node, f"{old}: {_review_route(route)}")
            elif not exact or knobs is None:
                self._review(node, f"{old}: argument conversion or literal spelling requires review")
            else:
                offset = start + match.start(2)
                if pipeline:
                    offset += part.start() + len(part[0]) - len(part[0].lstrip())
                self.edits.extend([Edit(offset, offset + len(old), route.keep), *knobs])

    def _knob_call(self, call, first):
        # 値の評価順を保つ。 / Keep expression evaluation order.
        if _expanded(call) or len(call.args) > first + 2:
            return None
        if any(kw.arg in _FLIP and first + (kw.arg == "b") < len(call.args) for kw in call.keywords):
            return None
        edits = []
        if len(call.args) > first:
            # 括弧付きの値でも引数全体の前にラベルを入れる。 / Label the complete argument, including parentheses.
            _, start = self._span(call.func)
            _, end = self._span(call)
            fragment = self.text[start:end]
            if not fragment.lstrip().startswith("("):
                return None
            starts = [0, *(m.end() for m in _NEWLINE.finditer(fragment))]
            depth = 0
            points = []
            need_arg = False
            for tok in tokenize.generate_tokens(io.StringIO(_NEWLINE.sub("\n", fragment)).readline):
                if tok.type in (tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT):
                    continue
                if need_arg and depth == 1:
                    points.append(start + starts[tok.start[0] - 1] + tok.start[1])
                    need_arg = False
                if tok.type == tokenize.OP:
                    if tok.string in "([{":
                        depth += 1
                        need_arg = depth == 1
                    elif tok.string in ")]}":
                        depth -= 1
                    elif depth == 1 and tok.string == ",":
                        need_arg = True
            # lambda の引数等のカンマを誤って数えた場合は書き換えない。 / Refuse ambiguously tokenized arguments.
            for point, node, key in zip(points[first:], call.args[first:], ("b", "a")):
                arg_start, _ = self._span(node)
                prefix = self.text[point:arg_start]
                if point > arg_start or (prefix and not all(c in "( \t\r\n" for c in prefix)):
                    return None
                edits.append(Edit(point, point, key + "="))
            if len(edits) != len(call.args[first:]):
                return None
        for kw in call.keywords:
            if kw.arg in _FLIP:
                start, _ = self._span(kw)
                if self.text[start:start + 1] != kw.arg:
                    return None
                edits.append(Edit(start, start + 1, _FLIP[kw.arg]))
        return edits

    def _stage(self, node, equal_defaults):
        if isinstance(node, (ast.List, ast.Tuple)) and node.elts:
            name, *args = node.elts
            if len(args) == 1 and isinstance(args[0], ast.Dict):
                labels = list(map(_literal, args[0].keys))
                knobs = dict(zip(labels, args[0].values))
                if not knobs.keys() <= _FLIP.keys() or len(labels) != len(knobs):
                    self._review(node, "Ambiguous pipeline stage knobs. Review manually")
                    return
                conversion = self._dict_knobs(args[0].keys, knobs, equal_defaults)
            elif len(args) > 2 or any(isinstance(arg, ast.Starred) for arg in args):
                self._review(node, "Unsupported pipeline stage arguments. Review manually")
                return
            else:
                conversion = self._positional_knobs(args, equal_defaults)
        elif isinstance(node, ast.Dict):
            fields = list(map(_literal, node.keys))
            values = dict(zip(fields, node.values))
            name = values.get("op", values.get("name"))
            if (name is None or None in fields or len(fields) != len(values)
                    or not values.keys() <= {"op", "name", "a", "b"} or {"op", "name"} <= values.keys()):
                self._review(node, "Ambiguous pipeline stage. Review manually")
                return
            conversion = self._dict_knobs(node.keys, values, equal_defaults)
        else:
            name, conversion = node, [] if equal_defaults else None
        route = self.table.get(_literal(name))
        if route and route.swap and route.rewriteable and conversion is None:
            self._review(name, f"{_literal(name)}: pipeline argument conversion requires review")
            return
        before = len(self.edits)
        self._strings(name)
        if len(self.edits) != before and route and route.swap:
            self.edits.extend(conversion)

    def _positional_knobs(self, args, equal_defaults):
        if not args:
            return [] if equal_defaults else None
        if len(args) == 2 and all(isinstance(arg, ast.Constant) and type(arg.value) in (int, float, bool) for arg in args):
            (a, a_end), (b, b_end) = map(self._span, args)
            return [Edit(a, a_end, self.text[b:b_end]), Edit(b, b_end, self.text[a:a_end])]
        return None

    def _dict_knobs(self, keys, values, equal_defaults):
        if not equal_defaults and not _FLIP.keys() <= values.keys():
            return None
        edits = []
        for key in keys:
            label = _literal(key)
            if label in _FLIP:
                start, end = self._span(key)
                match = _STRING.fullmatch(self.text[start:end])
                if not match or match[2] != label:
                    return None
                start += match.start(2)
                edits.append(Edit(start, start + 1, _FLIP[label]))
        return edits

    def _call(self, call, target):
        if target == "apply":
            # API の第 1 引数は画像で、第 2 引数が名前。 / The image comes first and the name comes second.
            if _expanded(call):
                self._review(call, "Expanded apply arguments. Review manually")
            else:
                self._strings(_item(call, 1, "name"), call=call)
        elif target in {"run_pipeline", "FullseyeEngine", "FullseyeEngine.from_ops"}:
            if _expanded(call):
                self._review(call, "Expanded pipeline arguments. Review manually")
                return
            position = 1 if target == "run_pipeline" else 0
            stages = _item(call, position, "ops" if target.endswith(".from_ops") else "stages")
            equal = target == "FullseyeEngine" or (
                _item(call, position + 1, "a") is None and _item(call, position + 2, "b") is None)
            if isinstance(stages, (ast.Tuple, ast.List)):
                for stage in stages.elts:
                    self._stage(stage, equal)
            else:
                self._strings(stages, pipeline=True, equal_defaults=equal, call=call)

    def scan(self):
        uses = {name: [] for name in self.direct}
        skipped = {child for node in self.nodes if isinstance(node, ast.JoinedStr) for child in ast.walk(node)}
        for node in self.nodes:
            if isinstance(node, ast.JoinedStr):
                candidates = {child.attr for child in ast.walk(node) if isinstance(child, ast.Attribute)}
                candidates.update(self.direct[child.id][1].name for child in ast.walk(node)
                                  if isinstance(child, ast.Name) and child.id in self.direct)
                for name in candidates & self.table.keys():
                    self._review(node, f"{name}: f-string expression requires review")
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in uses:
                uses[node.id].append(node)
            if node in skipped:
                continue
            parent = self.parents.get(node)
            if isinstance(node, ast.Call):
                self._call(node, self._target(node.func))
                if isinstance(node.func, ast.Name) and (
                        node.func.id in self.unsafe or (self.wildcard and node.func.id in self.table)):
                    self._review(node, f"{node.func.id}: Fullseye call binding is uncertain")
                if (isinstance(node.func, ast.Attribute) and node.func.attr in {"apply", "run_pipeline"}
                        and isinstance(node.func.value, ast.Name) and node.func.value.id in self.unsafe):
                    self._review(node, "Fullseye call binding is uncertain. Review manually")
                if (isinstance(node.func, ast.Name) and node.func.id in {"getattr", "hasattr"}
                        and node.args and isinstance(node.args[0], ast.Name) and node.args[0].id in self.modules):
                    if len(node.args) < 2 or _literal(node.args[1]) in self.table or _literal(node.args[1]) is None:
                        name = _literal(node.args[1]) if len(node.args) > 1 else None
                        label = f" for {name!r}" if name else ""
                        self._review(node, f"Dynamic Fullseye attribute lookup{label}. Review manually")
            if not isinstance(node, ast.Attribute) or node.attr not in self.table:
                continue
            if isinstance(node.value, ast.Name) and node.value.id in self.foreign:
                continue
            route = self.table[node.attr]
            call = parent if isinstance(parent, ast.Call) and parent.func is node else None
            if self._target(node) is None or not call or not route.rewriteable:
                reason = (_review_route(route) if not route.rewriteable
                          else "attribute binding or use is uncertain")
                self._review(node, f"{node.attr}: {reason}")
                continue
            edit = self._attribute(node, node.attr, route.keep)
            knobs = self._knob_call(call, 1) if route.swap else []
            if edit is None or knobs is None:
                self._review(node, f"{node.attr}: argument conversion or spelling requires review")
            else:
                self.edits.extend((edit, *knobs))
        for binding, (_, alias) in self.direct.items():
            route = self.table.get(alias.name)
            if route is None:
                continue
            if not route.rewriteable:
                self._review(alias, f"{alias.name}: {_review_route(route)}")
                continue
            if binding in self.unsafe or (route.swap and (self.notebook or not uses[binding] or any(
                    _literal(node) == binding for node in self.nodes))):
                self._review(alias, f"{alias.name}: argument conversion may affect calls outside this source")
                continue
            knobs = []
            for node in uses[binding]:
                parent = self.parents[node]
                if (node in skipped or self._target(node) is None
                        or not (isinstance(parent, ast.Call) and parent.func is node)):
                    self._review(node, f"{alias.name}: imported callable use requires review")
                    break
                change = self._knob_call(parent, 1) if route.swap else []
                if change is None:
                    self._review(node, f"{alias.name}: argument conversion requires review")
                    break
                knobs.extend(change)
            else:
                start, _ = self._span(alias)
                if self.text[start:start + len(alias.name)] != alias.name:
                    self._review(alias, f"{alias.name}: import spelling requires review")
                    continue
                replacement = route.keep if alias.asname else f"{route.keep} as {binding}"
                self.edits.extend([Edit(start, start + len(alias.name), replacement), *knobs])
        return self.edits, self.reviews


def _unique_pairs(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate JSON key. Review manually")
    return dict(pairs)


def _invalid_constant(value):
    raise ValueError(f"Invalid JSON constant {value}")


class _Saved:
    """JSON の値と文字位置を対応させる。 / Track JSON value offsets without reserializing the file."""

    def __init__(self, text, table):
        self.text = text
        self.table = table
        self.decoder = json.JSONDecoder(object_pairs_hook=_unique_pairs, parse_constant=_invalid_constant)
        self.starts = [m.end() for m in _NEWLINE.finditer(text)]
        self.edits = []
        self.reviews = set()

    def _skip(self, offset):
        while self.text[offset:offset + 1] in (" ", "\r", "\n", "\t"):
            offset += 1
        return offset

    def _items(self, start):
        is_object = self.text[start] == "{"
        offset = self._skip(start + 1)
        while self.text[offset] not in "}]":
            key = None
            key_offset = offset
            if is_object:
                key, end = self.decoder.raw_decode(self.text, offset)
                offset = self._skip(self._skip(end) + 1)
            value, end = self.decoder.raw_decode(self.text, offset)
            yield key, value, offset, end, key_offset
            offset = self._skip(end)
            if self.text[offset] != ",":
                break
            offset = self._skip(offset + 1)

    def _fields(self, start):
        return {item[0]: item for item in self._items(start)}

    def _line(self, offset):
        return bisect_right(self.starts, offset) + 1

    def _json_edit(self, start, end, replacement):
        return Edit(start, end, json.dumps(replacement, ensure_ascii=False)[1:-1])

    def _stage(self, item, *, graph=False, recipe=False):
        _, stage, offset, _, _ = item
        knobs = []
        if isinstance(stage, dict):
            entries = self._fields(offset)
            if ("op" in entries) == ("name" in entries):
                if entries.keys() & {"op", "name"}:
                    self.reviews.add((self._line(offset), "Ambiguous saved stage. Review manually"))
                return
            name = entries.get("op", entries.get("name"))
            keys = {"id", "inputs"} if graph else {"bypass"}
            if recipe:
                keys.update(("args", "kw", "call"))
            valid = entries.keys() <= ({"op", "name", "a", "b"} | keys)
            valid &= all(type(stage[key]) in (int, float, bool) for key in _FLIP.keys() & entries.keys())
            valid &= type(stage.get("bypass", False)) is bool
            for key in _FLIP.keys() & entries.keys():
                key_start = entries[key][4]
                _, key_end = self.decoder.raw_decode(self.text, key_start)
                knobs.append(self._json_edit(key_start + 1, key_end - 1, _FLIP[key]))
        elif isinstance(stage, list) and stage:
            name, *args = self._items(offset)
            valid = len(args) <= 3 and (len(args) != 3 or type(args[-1][1]) is bool)
            if len(args) >= 2:
                (_, a, a0, a1, _), (_, b, b0, b1, _) = args[:2]
                valid &= type(a) in (int, float, bool) and type(b) in (int, float, bool)
                knobs = [Edit(a0, a1, self.text[b0:b1]), Edit(b0, b1, self.text[a0:a1])]
            elif args and isinstance(args[0][1], dict):
                # 保存形式の位置引数 dict も同じキーを持つ。 / Positional knob objects have the same keys.
                values = self._fields(args[0][2])
                valid &= values.keys() <= _FLIP.keys()
                for key, _, _, _, key_start in values.values():
                    _, key_end = self.decoder.raw_decode(self.text, key_start)
                    knobs.append(self._json_edit(key_start + 1, key_end - 1, _FLIP[key]))
            elif args:
                valid &= type(args[0][1]) in (int, float, bool)
                knobs = [Edit(args[0][2], args[0][2], "0.5, ")]
        elif isinstance(stage, str):
            name, valid = item, True
        else:
            self.reviews.add((self._line(offset), "Unsupported saved stage. Review manually"))
            return
        _, old, start, end, _ = name
        route = self.table.get(old) if isinstance(old, str) else None
        if route is None:
            return
        if recipe and route.swap and isinstance(stage, dict) and stage.keys() & {"kw", "call"}:
            valid = False
        if not route.rewriteable:
            self.reviews.add((self._line(start), f"{old}: {_review_route(route)}"))
        elif not valid:
            self.reviews.add((self._line(start), f"{old}: unsupported saved stage. Review manually"))
        else:
            self.edits.extend([self._json_edit(start + 1, end - 1, route.keep), *(knobs if route.swap else [])])

    def _cell(self, item, number):
        _, src, start, _, _ = item
        chunks = list(self._items(start)) if isinstance(src, list) else [item]
        if any(not isinstance(chunk[1], str) for chunk in chunks):
            raise ValueError("Notebook code source must be a string or list of strings")
        code = "".join(chunk[1] for chunk in chunks)
        try:
            edits, reviews = _Python(code, self.table, notebook=True).scan()
            ast.parse(_replace(code, edits))
        except (SyntaxError, tokenize.TokenError) as exc:
            self.reviews.add((self._line(start), f"Cell {number}: {exc}. Review manually"))
            return
        self.reviews.update((self._line(start), f"Cell {number}, code line {line}: {msg}") for line, msg in reviews)
        offset = 0
        pending = sorted(edits, reverse=True)
        for _, chunk, a, b, _ in chunks:
            positions = [a + 1, *(a + 1 + m.end() for m in _JSON_CHAR.finditer(self.text[a + 1:b - 1]))]
            if len(positions) != len(chunk) + 1:
                raise ValueError("Cannot map notebook source positions")
            while pending and pending[-1].start < offset + len(chunk):
                edit = pending.pop()
                if edit.end > offset + len(chunk):
                    self.reviews.add((self._line(a), f"Cell {number}: edit crosses JSON source strings. Review manually"))
                    return
                yield self._json_edit(positions[edit.start - offset], positions[edit.end - offset], edit.value)
            offset += len(chunk)
        if pending:
            raise ValueError("Cannot map notebook edits to source strings")

    def scan(self, *, notebook=False):
        doc = self.decoder.decode(self.text.lstrip())
        if not isinstance(doc, dict):
            return [], set()
        fields = self._fields(self._skip(0))
        if notebook:
            if doc.get("nbformat") != 4 or not isinstance(doc.get("cells"), list):
                raise ValueError("Expected a version 4 Jupyter notebook")
            for number, (_, cell, start, _, _) in enumerate(self._items(fields["cells"][2]), 1):
                if not isinstance(cell, dict) or cell.get("cell_type") != "code":
                    continue
                cell_fields = self._fields(start)
                if "source" not in cell_fields:
                    raise ValueError("Notebook code cell is missing source")
                # 段をまたぐ編集はセル全体を保留する。 / Keep each cell's edits atomic.
                reviews_before = set(self.reviews)
                cell_edits = list(self._cell(cell_fields["source"], number))
                if not any("crosses JSON source strings" in msg for _, msg in self.reviews - reviews_before):
                    self.edits.extend(cell_edits)
        else:
            kind = doc.get("fullseye_kind")
            is_graph = "fullseye_graph" in doc
            recipe = kind == "recipe" or (kind is None and "fullseye_pipeline" not in doc
                                          and {"name", "family", "input_sort", "stages"} <= doc.keys())
            if is_graph or recipe or kind == "pipeline" or doc.keys() <= _PIPELINE_KEYS and "stages" in doc:
                field = "nodes" if is_graph else "stages"
                version = doc.get("fullseye_graph" if is_graph else "fullseye_pipeline", 1)
                if (not isinstance(doc.get(field), list) or type(version) is not int or version != 1
                        or (is_graph and (kind or "stages" in doc or "fullseye_pipeline" in doc))
                        or (not is_graph and kind not in (None, "recipe", "pipeline"))):
                    raise ValueError("Unsupported or ambiguous saved Fullseye program")
                for item in self._items(fields[field][2]):
                    self._stage(item, graph=is_graph, recipe=recipe)
        return self.edits, self.reviews


def rewrite(body, suffix, table):
    """バイト列を検査して差分と確認の要る行を返す。 / Return byte-preserving edits and review locations."""
    if not table:
        return body, []
    if suffix == ".py":
        encoding, _ = tokenize.detect_encoding(io.BytesIO(re.sub(rb"\r\n?", b"\n", body)).readline)
    else:
        encoding = "utf-8-sig" if body.startswith(b"\xef\xbb\xbf") else "utf-8"
    text = body.decode(encoding)
    if text.encode(encoding) != body:
        raise ValueError("Source encoding cannot be round-tripped")
    if suffix == ".py":
        edits, reviews = _Python(text, table).scan()
        updated = _replace(text, edits)
        ast.parse(updated)
    else:
        edits, reviews = _Saved(text, table).scan(notebook=suffix == ".ipynb")
        updated = _replace(text, edits)
    return updated.encode(encoding), sorted(reviews)


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _files(path):
    info = path.lstat()
    if _linked(info):
        raise ValueError(f"Symbolic links and reparse points require review: {path}")
    if stat.S_ISDIR(info.st_mode):
        for child in sorted(path.iterdir()):
            if child.name.startswith(".") or child.name == "__pycache__":
                continue
            try:
                yield from _files(child)
            except (OSError, ValueError) as exc:
                yield child, exc
    elif path.suffix.lower() in _SUFFIXES and stat.S_ISREG(info.st_mode):
        yield path, info


def _backup_and_write(path, info, before, after):
    if _read(path, info) != before:
        raise ValueError("File changed during the scan")
    backup = path.with_name(path.name + ".bak")
    with backup.open("xb") as stream:
        stream.write(before)
    copymode(path, backup)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(after)
            stream.close()
            copymode(path, temp)
            if _read(path, info) != before:
                raise ValueError("File changed during the scan")
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def _read(path, info):
    current = path.lstat()
    if _linked(current) or not os.path.samestat(info, current):
        raise ValueError("File changed during the scan")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(info, opened):
            raise ValueError("File changed during the scan")
        return stream.read()


def main(argv=None):
    """CLI で差分を表示し、指定時だけバックアップ付きで保存する。 / Preview edits or write them with backups."""
    parser = argparse.ArgumentParser(prog="fullseye upgrade", description="Preview approved operator-name upgrades.")
    parser.add_argument("path", type=Path, help="Python file, notebook, saved Fullseye JSON, or directory")
    parser.add_argument("--write", action="store_true", help="write changes and keep a sibling .bak copy")
    args = parser.parse_args(argv)
    count = changed = review_count = errors = 0
    try:
        path = Path(os.path.abspath(args.path))
        if path.drive.startswith("\\\\"):
            raise ValueError("Choose a local path")
        for parent in reversed(path.parents):
            if _linked(parent.lstat()):
                raise ValueError(f"Symbolic links and reparse points require review: {parent}")
        if stat.S_ISREG(path.lstat().st_mode) and path.suffix.lower() not in _SUFFIXES:
            raise ValueError("Expected a Python file, notebook or saved Fullseye JSON")
        table = routes()
        for file, info in _files(path):
            try:
                if isinstance(info, Exception):
                    raise info
                before = _read(file, info)
                after, reviews = rewrite(before, file.suffix.lower(), table)
                count += 1
                review_count += len(reviews)
                for line, explanation in reviews:
                    print(f"{file}:{line}: {explanation}")
                if before == after:
                    continue
                encoding, _ = (tokenize.detect_encoding(io.BytesIO(re.sub(rb"\r\n?", b"\n", before)).readline)
                               if file.suffix.lower() == ".py" else ("utf-8-sig", []))
                diff = difflib.unified_diff(before.decode(encoding).splitlines(), after.decode(encoding).splitlines(),
                                            str(file), str(file), lineterm="")
                for line in diff:
                    print(line)
                if args.write:
                    _backup_and_write(file, info, before, after)
                changed += 1
            except (OSError, ValueError, SyntaxError, RecursionError, tokenize.TokenError) as exc:
                errors += 1
                print(f"{file}:{getattr(exc, 'lineno', None) or 1}: {exc}")
    except (OSError, ValueError) as exc:
        errors += 1
        print(f"{args.path}:1: {exc}")
    print(f"Scanned {count} files. {'Updated' if args.write else 'Would update'} {changed}. "
          f"{review_count} items to review. {errors} errors.")
    return 1 if errors else 0
