"""``op_find`` answers a request with the meaning search first; key words are answered by shared words as before."""
import pytest

import fullseye
import opassist


@pytest.mark.parametrize("q", ["detect circles in the image", "how do I make the picture smaller", "傷の長さを測りたい", "测量圆的直径"])
def test_a_request_starts_with_the_answers_of_the_meaning_search(q):
    names = [h["op"] for h in opassist.find(q, limit=8)]
    wanted = [op["name"] for op in fullseye.search_ops(q, k=3)["ops"]]
    assert names[:3] == wanted
    assert len(names) == len(set(names))


@pytest.mark.parametrize("q", ["strain measurement", "digital correlation", "スポット 検出", "点状目標", "erosion"])
def test_key_words_start_with_the_operators_that_share_them(q):
    assert opassist.find(q, limit=8)[0]["match"] != "meaning"
