# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The MCP help tool answers for every operator name, also in the layout of the wheel.

A wheel has the references of the notes but not their files. There the help tool ended in a KeyError for 888 of 3,854 names, while a
checkout showed 6. The catalog of the wheel is built here by emptying ``note_paths``.
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from fullseye.mcp import server
from fullseye.mcp.catalog import Catalog

ROOT = Path(__file__).resolve().parents[1]
NAMES = [row["name"] for row in json.loads((ROOT / "fullseye" / "data" / "OP_INDEX.json").read_text("utf-8"))["ops"]]


@pytest.fixture(scope="module", params=["checkout", "wheel"])
def catalog(request):
    catalog = Catalog.load()
    if request.param == "wheel":
        entries = catalog.entries
        items = entries.items() if isinstance(entries, dict) else enumerate(entries)
        for key, entry in list(items):
            if isinstance(entry, list):
                entries[key] = [dataclasses.replace(e, note_paths=type(e.note_paths)()) for e in entry]
            else:
                entries[key] = dataclasses.replace(entry, note_paths=type(entry.note_paths)())
    return catalog


def test_every_operator_has_an_answer(catalog):
    assert len(NAMES) > 3000
    refused = [n for n in NAMES if server.call_tool("fullseye_op_help", {"name": n}, catalog).get("isError")]
    assert refused == []


def test_a_name_with_several_types_shows_each_of_them(catalog):
    answer = server.call_tool("fullseye_op_help", {"name": "fill_holes"}, catalog)
    assert len(answer["structuredContent"]["variants"]) >= 2


def test_a_python_function_is_explained_and_an_unknown_name_is_refused(catalog):
    answer = server.call_tool("fullseye_op_help", {"name": "inspect_batch"}, catalog)
    assert not answer.get("isError") and "fullseye.inspect_batch(" in answer["content"][0]["text"]
    assert server.call_tool("fullseye_op_help", {"name": "no_such_operator_x"}, catalog)["isError"]
