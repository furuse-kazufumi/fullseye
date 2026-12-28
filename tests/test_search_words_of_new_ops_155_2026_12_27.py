"""The operators of 1.3.6 to 1.3.9 answer a request in everyday words, and a question about 3-D files does not fail."""
import json
import os

import pytest

import fullseye
import fullseye_view_words

ASKED = []
for _name in ("search_words_new_ops_136.json", "search_words_new_ops_137.json", "search_words_new_ops_138.json",
              "search_words_new_ops_139.json"):
    with open(os.path.join(os.path.dirname(__file__), "data", _name), encoding="utf-8") as _fh:
        ASKED += json.load(_fh)["asked"]


@pytest.mark.parametrize("row", ASKED, ids=lambda row: "%s-%s" % (row["lang"], row["ops"][0]))
def test_the_request_reaches_the_operator(row):
    names = [op["name"] for op in fullseye.search_ops(row["q"], k=5)["ops"]]
    assert set(row["ops"]) & set(names), names


@pytest.mark.parametrize("q", ["面積と円形度で領域を選ぶ", "select regions by area and circularity", "按面积和圆度选择区域", "按面積和圓度選擇區域",
                               "면적과 원형도로 영역 고르기", "Bereiche nach Fläche und Rundheit auswählen"])
def test_the_choice_by_features_puts_object_select_first(q):
    names = [op["name"] for op in fullseye.search_ops(q, k=5)["ops"]]
    assert names[0] == "object_select" and "select_shape" in names[:3]


@pytest.mark.parametrize("q", ["open a ply point cloud file", "show the point cloud", "点群を見せて"])
def test_a_request_to_show_3d_data_names_the_tool(q):
    """1.3.5 raised ``KeyError: 'show 3d'``."""
    answer = fullseye.search_ops(q, k=5)
    assert answer["ops"][0]["name"] == "show 3d" and answer["next_tool"] == "fullseye_show"


def test_every_door_of_the_windows_has_a_next_tool(monkeypatch):
    from fullseye import opsearch
    for name in fullseye_view_words.ABOUT:
        monkeypatch.setattr(opsearch, "_everyday_rows", lambda *a, _n=name, **k: [
            {"name": _n, "dim": None, "category": "window", "in_sort": None, "out_sort": None, "score": 1.0, "summary": "", "next_call": ""}])
        assert opsearch.search_ops("show it", k=3)["next_tool"].startswith("fullseye_"), name


@pytest.mark.parametrize("q", ["blur the image with a gaussian filter", "画像をぼかす", "scan a barcode", "rotate the image by 90 degrees",
                               "find the joint between two plates", "place a robot camera", "良品の画像と比べて違いを見つける", "写真の文字の線の太さ", "不良品を数える",
                               "detect edges", "エッジを検出する", "remove noise", "画像のノイズを取りたい", "find circles", "stereo depth"])
def test_general_requests_name_no_task_of_the_new_data(q):
    from fullseye import taskwords
    new = {op for _, _, ops in taskwords._TASKS_NAMED_DATA for op in ops}
    assert not new & set(taskwords.ops_for(q))


def test_the_call_of_a_function_is_a_function_that_exists():
    """A function that is no operator was given the call ``fullseye.ledger.<name>(...)``, which does not exist."""
    for q in ("process a folder of images", "点群を見せて", "ModbusTcpServer"):
        for row in fullseye.op_find(q, limit=5):
            if row["call"] not in ("apply", "run"):
                assert row["next_call"] == row["call"]
                assert hasattr(fullseye, row["next_call"].removeprefix("fullseye.").split("(")[0]), row
