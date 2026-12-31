# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""演算子名の候補を読み取り専用で探す。 / Report operator-name candidates without editing files."""
from __future__ import annotations

import argparse
import ast
import io
import json
import os
import re
import stat
import sys
import tokenize
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

from fullseye._name_upgrades import Route, normalize, routes, shipped

_NEWLINE = re.compile(r"\r\n|\r|\n")
_SUFFIXES = {".py", ".ipynb", ".json"}


@dataclass(frozen=True, order=True)
class Finding:
    """報告する位置と名前。 / A name and its location in the report."""

    line: int
    old: str
    keep: str
    confidence: str


def _finding(table, spelling, line, *, direct=False):
    key = normalize(spelling)
    route = table.get(key)
    if route is None:
        return None
    sure = direct and spelling == key and route.rewriteable and not route.swap and not route.future and all(
        step.status == "approved" for step in route.steps
    )
    return Finding(line, spelling, route.keep or "-", "sure" if sure else "look yourself")


def _python(text, table, *, permit_sure=True):
    tree = ast.parse(text)
    nodes = list(ast.walk(tree))
    # 間接参照や例外処理を含むファイルでは確定扱いしない。
    # Treat indirect module access and error handling as uncertain.
    permit_sure &= not any(
        isinstance(node, (ast.Try, ast.TryStar, ast.JoinedStr, ast.Global, ast.Nonlocal))
        or isinstance(node, ast.Attribute) and node.attr in {"modules", "__dict__"}
        or isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del))
        or isinstance(node, ast.Name) and node.id in {
            "exec", "eval", "globals", "locals", "vars", "setattr", "delattr", "__import__"
        }
        or isinstance(node, ast.alias) and node.name == "*"
        for node in nodes
    )
    bindings = {}
    for statement in tree.body:
        if isinstance(statement, ast.Import):
            bindings.update((alias.asname or alias.name, (alias, "module")) for alias in statement.names
                            if alias.name == "fullseye")
        elif isinstance(statement, ast.ImportFrom) and statement.module == "fullseye" and not statement.level:
            bindings.update((alias.asname or alias.name, (alias, "apply")) for alias in statement.names
                            if alias.name == "apply")
    parents = {child: parent for parent in nodes for child in ast.iter_child_nodes(parent)}
    safe_calls = set()
    for binding, (original, kind) in bindings.items():
        uses = []
        for node in nodes:
            if isinstance(node, ast.alias) and node is not original and (node.asname or node.name.split(".")[0]) == binding:
                break
            if isinstance(node, (ast.arg, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                                 ast.ExceptHandler, ast.MatchAs, ast.MatchStar, ast.MatchMapping)):
                if binding in (getattr(node, "name", None), getattr(node, "arg", None), getattr(node, "rest", None)):
                    break
            if not isinstance(node, ast.Name) or node.id != binding:
                continue
            function = node
            if kind == "module":
                function = parents.get(node)
                if not isinstance(function, ast.Attribute) or function.attr != "apply":
                    break
            call = parents.get(function)
            if not isinstance(call, ast.Call) or call.func is not function or node.lineno <= original.end_lineno:
                break
            uses.append(call)
        else:
            safe_calls.update(uses)
    direct_literals = set()
    if permit_sure:
        for call in safe_calls:
            if len(call.args) > 4 or any(isinstance(arg, ast.Starred) for arg in call.args):
                continue
            if any(kw.arg not in {"name", "image", "a", "b"} for kw in call.keywords):
                continue
            literal = call.args[1] if len(call.args) > 1 else next(
                (kw.value for kw in call.keywords if kw.arg == "name"), None)
            if isinstance(literal, ast.Constant) and isinstance(literal.value, str):
                direct_literals.add(literal)
    for node in nodes:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            spellings = [part.strip() for part in node.value.split(",")]
        elif isinstance(node, ast.Attribute):
            spellings = [node.attr]
        elif isinstance(node, ast.alias):
            spellings = [node.name]
        elif isinstance(node, ast.Name):
            spellings = [node.id]
        else:
            continue
        for spelling in spellings:
            hit = _finding(table, spelling, node.lineno,
                           direct=node in direct_literals and spelling == node.value)
            if hit:
                yield hit


def _unique_pairs(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return dict(pairs)


def _invalid_constant(value):
    raise ValueError(f"Invalid JSON constant {value}")


class _Json:
    """JSON を読み、候補が現れる行を調べる。 / Read JSON and locate occurrences by source line."""

    def __init__(self, text, table):
        self.text = text
        self.table = table
        self.decoder = json.JSONDecoder(object_pairs_hook=_unique_pairs, parse_constant=_invalid_constant)
        self.starts = [m.end() for m in _NEWLINE.finditer(text)]

    def _line(self, offset):
        return bisect_right(self.starts, offset) + 1

    def _skip(self, offset):
        while self.text[offset:offset + 1] in (" ", "\r", "\n", "\t"):
            offset += 1
        return offset

    def _items(self, start):
        obj = self.text[start] == "{"
        offset = self._skip(start + 1)
        while self.text[offset] not in "}]":
            key = None
            if obj:
                key, end = self.decoder.raw_decode(self.text, offset)
                offset = self._skip(self._skip(end) + 1)
            value, end = self.decoder.raw_decode(self.text, offset)
            yield key, value, offset
            offset = self._skip(end)
            if self.text[offset] != ",":
                break
            offset = self._skip(offset + 1)

    def _values(self, value, start):
        if isinstance(value, (list, dict)):
            for _, child, offset in self._items(start):
                yield from self._values(child, offset)
        elif isinstance(value, str):
            hit = _finding(self.table, value, self._line(start))
            if hit:
                yield hit

    def _notebook(self, doc, start):
        if not isinstance(doc, dict) or doc.get("nbformat") != 4 or not isinstance(doc.get("cells"), list):
            raise ValueError("Expected a version 4 Jupyter notebook")
        cells = next(offset for key, _, offset in self._items(start) if key == "cells")
        for _, cell, offset in self._items(cells):
            if not isinstance(cell, dict) or cell.get("cell_type") != "code":
                continue
            source = next(((value, pos) for key, value, pos in self._items(offset) if key == "source"), None)
            if source is None:
                raise ValueError("Notebook code cell is missing source")
            value, pos = source
            chunks = list(self._items(pos)) if isinstance(value, list) else [(None, value, pos)]
            if any(not isinstance(chunk, str) for _, chunk, _ in chunks):
                raise ValueError("Notebook code source must be a string or list of strings")
            code = "".join(chunk for _, chunk, _ in chunks)
            starts = [0, *(match.end() for match in _NEWLINE.finditer(code))]
            ends = []
            end = 0
            for _, chunk, _ in chunks:
                end += len(chunk)
                ends.append(end)
            for hit in _python(code, self.table, permit_sure=False):
                index = bisect_right(ends, starts[hit.line - 1])
                yield Finding(self._line(chunks[index][2]), hit.old, hit.keep, hit.confidence)

    def scan(self, *, notebook):
        start = self._skip(0)
        doc = self.decoder.decode(self.text[start:])
        return self._notebook(doc, start) if notebook else self._values(doc, start)


def scan(body, suffix, table):
    """内容から候補を集める。 / Locate migration candidates in a file's contents."""
    if suffix == ".py":
        encoding, _ = tokenize.detect_encoding(io.BytesIO(re.sub(rb"\r\n?", b"\n", body)).readline)
        hits = _python(body.decode(encoding), table)
    else:
        hits = _Json(body.decode("utf-8-sig"), table).scan(notebook=suffix == ".ipynb")
    return sorted(set(hits))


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
    """ファイル名、行、旧名、候補、確度を表示する。 / Print file, line, old name, candidate and confidence."""
    parser = argparse.ArgumentParser(prog="fullseye upgrade", description="List operator-name migration candidates.")
    parser.add_argument("path", type=Path, help="Python file, notebook, saved Fullseye JSON, or directory")
    args = parser.parse_args(argv)
    errors = 0
    try:
        path = Path(os.path.abspath(args.path))
        if path.drive.startswith("\\\\"):
            raise ValueError("Choose a local path")
        for parent in reversed(path.parents):
            if _linked(parent.lstat()):
                raise ValueError(f"Symbolic links and reparse points require review: {parent}")
        if stat.S_ISREG(path.lstat().st_mode) and path.suffix.lower() not in _SUFFIXES:
            raise ValueError("Expected a Python file, notebook or saved Fullseye JSON")
        rows, _ = shipped()
        table = {**{row.old: Route((row,)) for row in rows if row.status == "proposed"}, **routes()}
        for file, info in _files(path):
            try:
                if isinstance(info, Exception):
                    raise info
                for hit in scan(_read(file, info), file.suffix.lower(), table):
                    print(f"{file}:{hit.line}: {hit.old} -> {hit.keep} ({hit.confidence})")
            except (OSError, ValueError, SyntaxError, RecursionError, tokenize.TokenError) as exc:
                errors += 1
                print(f"{file}:{getattr(exc, 'lineno', None) or 1}: {exc}", file=sys.stderr)
    except (OSError, ValueError) as exc:
        errors += 1
        print(f"{args.path}:1: {exc}", file=sys.stderr)
    return 1 if errors else 0
