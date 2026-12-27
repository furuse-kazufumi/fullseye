"""A detailed question whose own words name an operator keeps that operator first; the tables of everyday words follow it.

1.3.5 put the operators of a recognised task in front of everything, so "moment-preserving threshold" answered ``otsu``.
"""
import pytest

import fullseye
from fullseye import opsearch


@pytest.mark.parametrize("q,first", [
    ("モーメント保存法による二値化", "xsitk_moments_thresh"),
    ("局所ガウス重み付き平均によるしきい値二値化", "cv_adaptive_gauss"),
    ("Number of contributing cells: the count of upstream cells flowing into each cell", "dem_flow_accumulation"),
    ("Generate a post-spin-stop vial image sequence and per-object ground-truth trajectories", "vial_spin_stop_sequence"),
])
def test_the_operator_named_by_the_words_is_first(q, first, monkeypatch):
    names = [op["name"] for op in fullseye.search_ops(q, k=5)["ops"]]
    assert names[0] == first
    monkeypatch.setattr(opsearch, "_NAMED_SHARE", 9.0)               # without the rule a general operator is first
    assert fullseye.search_ops(q, k=5)["ops"][0]["name"] != first


@pytest.mark.parametrize("q", ["resize the image", "旋转图像", "remove noise", "画像を小さくする", "count coins that touch each other",
                               "面積と円形度で領域を選ぶ", "select regions by area and circularity", "点群を見せて"])
def test_a_short_or_everyday_question_is_answered_by_the_tables_as_before(q, monkeypatch):
    now = [op["name"] for op in fullseye.search_ops(q, k=5)["ops"]]
    monkeypatch.setattr(opsearch, "_NAMED_SHARE", 9.0)
    assert now == [op["name"] for op in fullseye.search_ops(q, k=5)["ops"]]


def test_no_answer_appears_twice_and_the_length_is_kept():
    for q in ("モーメント保存法による二値化", "Returns the area and centroid of a region as the 3-component vector"):
        names = [op["name"] for op in fullseye.search_ops(q, k=5)["ops"]]
        assert len(names) == len(set(names)) == 5
