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

from fullseye._name_upgrades import Route, load, routes

_NEWLINE = re.compile(r"\r\n|\r|\n")
_STRING = re.compile(r"(?i)[ru]?('''|\"\"\"|'|\")(.*)\1", re.DOTALL)
_SUFFIXES = {".py", ".ipynb", ".json"}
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
    reason = route.steps[0].reason
    if reason:
        return f"{reason} Review manually"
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

    def __init__(self, text, table):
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
        self.rebound = set()
        self.unsafe = set()
        self.wildcard = False
        self._bindings()
        # モックなどの文字列による差し替えも編集対象外。 / Exclude string-addressed patches.
        if any((_literal(node) or "").startswith("fullseye.apply") for node in self.nodes):
            self.unsafe.update(self.modules)
            self.unsafe.update(self.direct)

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
        self.rebound = set(counts)
        module_bindings = set()
        for node, alias, binding in imports:
            stable = not dynamic and counts[binding] == 1 and node in self.tree.body
            if isinstance(node, ast.Import):
                if alias.name == "fullseye":
                    module_bindings.add(binding)
                    if stable:
                        self.modules[binding] = node
                    else:
                        self.unsafe.add(binding)
            elif node.module == "fullseye" and not node.level:
                self.wildcard |= alias.name == "*"
                if stable:
                    self.direct[binding] = (node, alias)
                else:
                    self.unsafe.add(binding)
                    if alias.name in self.table:
                        self._review(alias, f"{alias.name}: import is conditional, shadowed or dynamically accessible")
        direct_apply = {binding for binding, (_, alias) in self.direct.items() if alias.name == "apply"}
        for name in self.nodes:
            if not isinstance(name, ast.Name) or not isinstance(name.ctx, ast.Load):
                continue
            parent = self.parents[name]
            if name.id in self.modules:
                owner = self.parents.get(parent)
                if (isinstance(parent, ast.Attribute) and isinstance(owner, ast.Call)
                        and owner.func is parent):
                    continue
                self.unsafe.add(name.id)
            elif name.id in direct_apply and not (isinstance(parent, ast.Call) and parent.func is name):
                self.unsafe.add(name.id)
        if module_bindings & self.unsafe:
            # 同じモジュールへの別名経由の変更もあり得る。
            # An uncertain module binding may modify the shared Fullseye module.
            self.unsafe.update(self.modules)
            self.unsafe.update(self.direct)

    def _apply_binding(self, node):
        if isinstance(node, ast.Name) and node.id in self.direct and node.id not in self.unsafe:
            statement, alias = self.direct[node.id]
            return alias.name == "apply" and node.lineno > statement.end_lineno
        if (isinstance(node, ast.Attribute) and node.attr == "apply"
                and isinstance(node.value, ast.Name) and node.value.id in self.modules
                and node.value.id not in self.unsafe):
            return node.lineno > self.modules[node.value.id].end_lineno
        return False

    def _literal_edit(self, call, node, name, route):
        if name in self.rebound or not route.rewriteable:
            return False
        start, end = self._span(node)
        match = _STRING.fullmatch(self.text[start:end])
        if not match or match[2] != name:
            return False
        knobs = self._knob_call(call, 2) if route.swap else []
        if knobs is None:
            return False
        start += match.start(2)
        self.edits.extend([Edit(start, start + len(name), route.keep), *knobs])
        return True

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

    def _ancestors(self, node):
        while node in self.parents:
            node = self.parents[node]
            yield node

    def scan(self):
        edited = set()
        for node in self.nodes:
            if (not isinstance(node, ast.Call) or not self._apply_binding(node.func)
                    or any(isinstance(parent, ast.JoinedStr) for parent in self._ancestors(node))):
                continue
            literal = _item(node, 1, "name")
            name = _literal(literal)
            if name is None:
                self._review(node, "Computed operator name. Review manually")
            elif name in self.table and not _expanded(node):
                if self._literal_edit(node, literal, name, self.table[name]):
                    edited.add(literal)
        for node in self.nodes:
            name = (_literal(node) or "").strip()
            if isinstance(node, ast.Attribute):
                name = node.attr
            elif isinstance(node, ast.alias):
                name = node.name
            elif isinstance(node, ast.Name) and self.wildcard:
                name = node.id
            names = {part.strip() for part in name.split(",")}
            for old in sorted(names & self.table.keys()):
                if node not in edited:
                    route = self.table[old]
                    reason = (_review_route(route) if not route.rewriteable
                              else "only a directly supplied Fullseye name literal can be updated safely")
                    self._review(node, f"{old}: {reason}")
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
            edits, reviews = _Python(code, self.table).scan()
            compile(_replace(code, edits), f"<cell {number}>", "exec")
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

    def _list_candidates(self, start):
        value, _ = self.decoder.raw_decode(self.text, start)
        if isinstance(value, (dict, list)):
            for _, _, child, _, _ in self._items(start):
                self._list_candidates(child)
        elif isinstance(value, str) and value in self.table:
            self.reviews.add((self._line(start), f"{value}: review this occurrence manually"))

    def scan(self, *, notebook=False):
        start = self._skip(0)
        doc = self.decoder.decode(self.text[start:])
        if not isinstance(doc, dict):
            self._list_candidates(start)
            return [], self.reviews
        fields = self._fields(start)
        if notebook:
            if doc.get("nbformat") != 4 or not isinstance(doc.get("cells"), list):
                raise ValueError("Expected a version 4 Jupyter notebook")
            code = [(number, offset) for number, (_, cell, offset, _, _) in
                    enumerate(self._items(fields["cells"][2]), 1)
                    if isinstance(cell, dict) and cell.get("cell_type") == "code"]
            for number, offset in code:
                source = self._fields(offset).get("source")
                if source is None:
                    raise ValueError("Notebook code cell is missing source")
                edits = list(self._cell(source, number))
                if len(code) == 1 and not any("crosses JSON source strings" in msg for _, msg in self.reviews):
                    self.edits.extend(edits)
                elif edits:
                    self.reviews.add((self._line(offset), f"Cell {number}: bindings may cross cells. Review manually"))
        else:
            kind = doc.get("fullseye_kind")
            graph = "fullseye_graph" in doc
            recipe = kind == "recipe"
            if graph or recipe or kind == "pipeline" or "fullseye_pipeline" in doc:
                field = "nodes" if graph else "stages"
                if not isinstance(doc.get(field), list):
                    raise ValueError("Saved Fullseye program needs a list of stages or nodes")
                for item in self._items(fields[field][2]):
                    self._stage(item, graph=graph, recipe=recipe)
                if self.edits:
                    try:
                        was_mcp = _check_saved_program(self.text)
                        updated = _replace(self.text, self.edits)
                        is_mcp = _check_saved_program(updated)
                        if was_mcp and not is_mcp:
                            raise ValueError("Updated recipe loses MCP eligibility")
                    except (KeyError, TypeError, ValueError) as exc:
                        self.edits.clear()
                        self.reviews.add((1, f"Saved program requires review: {exc}"))
            else:
                self._list_candidates(start)
        return self.edits, self.reviews


def _check_saved_program(text):
    from json_strict import loads_untrusted

    doc = loads_untrusted(text, label="operator upgrade")
    if "fullseye_graph" in doc:
        from graphengine import FullseyeGraph

        if (type(doc["fullseye_graph"]) is not int or doc["fullseye_graph"] != 1
                or doc.keys() - {"fullseye_graph", "name", "nodes"}
                or any(not isinstance(node, dict) or node.keys() - {"id", "op", "inputs", "a", "b"}
                       for node in doc["nodes"])):
            raise ValueError("Expected a version 1 Fullseye graph")
        if problems := FullseyeGraph.from_dict(doc).validate():
            raise ValueError(problems[0]["msg"])
    elif doc.get("fullseye_kind") == "recipe":
        from fullseye.recipebook import is_mcp_runnable, validate_registry_program

        validate_registry_program(doc)
        return is_mcp_runnable(doc)
    else:
        from engine import load_pipeline_text

        load_pipeline_text(text, where="operator upgrade")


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
        compile(body, "<original source>", "exec")
        compile(updated, "<updated source>", "exec")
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
            if path.suffix.lower() == ".py":
                saved = _read(path, path.lstat())
                if saved != after:
                    raise ValueError("File changed during verification")
                try:
                    compile(saved, str(path), "exec")
                except (SyntaxError, ValueError):
                    if _read(path, path.lstat()) == after:
                        os.replace(backup, path)
                    raise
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
        rows, _ = load(Path(__file__).with_name("data") / "OP_NAME_UPGRADES.json")
        table = {**{row.old: Route((row,)) for row in rows if row.status == "proposed"}, **routes()}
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
