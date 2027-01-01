# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The search answers everyday requests whatever the form of the word, and finds public functions by name, at every entrance."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import fullseye
import imgevolve
import studio_search
from fullseye import taskwords
from fullseye.mcp import server
from fullseye.mcp.catalog import Catalog

ROOT = Path(__file__).resolve().parents[1]
INDEX = {row["name"] for row in json.loads((ROOT / "fullseye" / "data" / "OP_INDEX.json").read_text("utf-8"))["ops"]}

#: request -> the operators of which one must be among the first five. The first three differ only in the form of "touch".
REQUESTS = [
    ("separate touching coins and count them", {"blob_count_interval"}),
    ("count coins that touch each other", {"blob_count_interval"}),
    ("split coins that touch", {"blob_count_interval"}),
    ("くっついた部品を分けて数えたい", {"blob_count_interval"}),
    ("くっついている部品を数える", {"blob_count_interval"}),
    ("remove the noise from my photo", {"median_image"}),
    ("写真がざらざらしているのをきれいにしたい", {"median_image"}),
    ("make the picture smaller", {"zoom_image_factor"}),
    ("画像を小さくしたい", {"zoom_image_factor"}),
    ("find scratches on metal", {"bothat", "tophat"}),
    ("金属の傷を見つけたい", {"bothat", "tophat"}),
    ("straighten a crooked scan", {"deskew"}),
    ("傾いたスキャンをまっすぐにしたい", {"deskew"}),
    ("process a whole folder of images", {"inspect_batch"}),
    ("フォルダの画像をまとめて処理したい", {"inspect_batch"}),
    ("why is my result wrong", {"diagnose_stages"}),
    ("which lens do I need", {"system_feasibility"}),
]


@pytest.mark.parametrize("request_, wanted", REQUESTS)
def test_an_everyday_request_finds_a_suitable_operator(request_, wanted):
    assert wanted & {row["name"] for row in fullseye.search_ops(request_, k=5)["ops"]}
    answer = server.call_tool("fullseye_find_ops", {"query": request_, "limit": 8}, Catalog.load())
    assert wanted & {row["name"] for row in answer["structuredContent"]["ops"]}


def test_every_name_in_the_task_table_exists():
    named = {op for _needs, _refused, ops in taskwords.TASKS for op in ops}
    assert len(named) > 40
    # the index keeps the older spellings; merged operators answer under their new name / 索引は旧名で持ち、統合した op は新しい名前で返る
    assert named - INDEX - set(fullseye.op_names()) <= set(taskwords.FUNCTIONS)
    for name in taskwords.FUNCTIONS:
        assert callable(getattr(fullseye, name)) and name not in INDEX


@pytest.mark.parametrize("name", ["inspect_batch", "diagnose_stages", "system_feasibility", "explain_pipeline"])
def test_a_public_function_is_found_by_its_name_at_every_entrance(name, capsys, monkeypatch):
    assert fullseye.search_ops(name, k=5)["ops"][0]["name"] == name
    assert name in [row["name"] for row in
                    server.call_tool("fullseye_find_ops", {"query": name}, Catalog.load())["structuredContent"]["ops"]]
    assert name in [row["op"] for row in fullseye.op_find(name)]
    rows = studio_search.search_grouped(name)["other"]
    assert rows[0]["name"] == name and rows[0]["label"].startswith("Python only")
    monkeypatch.setattr("sys.argv", ["fullseye", "has", name])
    assert imgevolve.main() == 0
    assert "fullseye.%s(" % name in capsys.readouterr().out


@pytest.mark.parametrize("query", ["gaussian", "otsu", "median_image", "sobel", "ガウス", "cv2.Canny", "relative pose of two wrist cameras",
                                   "粉の流れやすさ", "lens distortion grid harmonic"])
def test_a_name_or_a_special_subject_is_no_everyday_task(query):
    assert taskwords.ops_for(query) == []


def test_every_public_function_is_found_by_its_name():
    import inspect
    names = sorted({n for n in set(dir(fullseye)) | set(fullseye.__all__) if not n.startswith("_")
                    and inspect.isfunction(getattr(fullseye, n, None))} - INDEX)
    assert len(names) > 500
    known = {name for name in names if taskwords.function_row(name) is not None}
    assert set(names) - known == set()
    for name in names[::25]:
        assert fullseye.search_ops(name, k=5)["ops"][0]["name"] == name
        assert name in [row["op"] for row in fullseye.op_find(name)]


def test_a_type_filter_keeps_functions_out():
    rows = fullseye.search_ops("process a whole folder of images", k=5, in_sort="image")["ops"]
    assert all(row.get("kind") != "function" for row in rows)
