"""Review 087 SEARCH-ONE: op_find falls back to the meaning search of search_ops / fullseye_find_ops."""
import pytest

import fullseye as fs


@pytest.mark.parametrize("query", ["ボケた画像を鮮明にしたい", "照明のムラを消す", "边缘检测", "Löcher im Bild schließen"])
def test_everyday_questions_do_not_come_back_empty(query):
    rows = fs.op_find(query, limit=5)
    assert rows
    meaning = [r["op"] for r in rows if r["match"] == "meaning"]
    assert meaning == [o["name"] for o in fs.search_ops(query, k=5)["ops"]][:len(meaning)]


def test_a_name_match_is_not_replaced():
    rows = fs.op_find("median_image", limit=5)
    assert rows[0]["op"] == "median_image" and rows[0]["match"] == "exact"
    assert not [r for r in rows if r["match"] == "meaning"]


def test_meaning_rows_say_how_to_call():
    for r in fs.op_find("照明のムラを消す", limit=5):
        if r["match"] == "meaning":
            assert r["call"] in ("apply", "run") or r["call"].startswith("fullseye.")


def test_rows_carry_a_one_line_python_call():
    rows = fs.op_find("median_image", limit=3)
    assert rows[0]["next_call"] == "fullseye.apply(img, 'median_image')"
    for r in fs.op_find("照明のムラを消す", limit=5):
        assert r["next_call"].startswith("fullseye.") and "\n" not in r["next_call"]
    assert [o["next_call"] for o in fs.search_ops("median_image", k=1)["ops"]][0] == rows[0]["next_call"]


def test_a_name_query_does_not_load_the_search_index(monkeypatch):
    """The skeleton comes from the graph and cards; loading the index cost 2 s on the first call."""
    from fullseye import opsearch
    monkeypatch.setattr(opsearch, "load_index", lambda *a, **k: (_ for _ in ()).throw(AssertionError("index loaded")))
    rows = fs.op_find("median_image", limit=3)
    assert rows[0]["next_call"] == "fullseye.apply(img, 'median_image')"
