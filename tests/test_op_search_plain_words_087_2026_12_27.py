"""Review 087 SEARCH-PLAIN: everyday words reach the technical ops through data/PLAIN_WORDS.json."""
import json
import os

import pytest

from fullseye import opsearch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _table():
    with open(os.path.join(ROOT, "fullseye", "data", "PLAIN_WORDS.json"), encoding="utf-8") as fh:
        return json.load(fh)["entries"]


def test_the_table_holds_words_not_the_bench_questions():
    """A one-word question (バーコード) may be a word of the table; a longer question may not."""
    with open(os.path.join(ROOT, "tools", "data", "op_search_bench_open.json"), encoding="utf-8") as fh:
        questions = {opsearch._fold(q["q"]) for q in json.load(fh)["questions"] if len(q["q"]) > 6}
    table = _table()
    assert len(table) > 40 and len(questions) > 80
    assert [e for e in table if not (e["plain"] and e["terms"])] == []
    words = [w for e in table for w in e["plain"]]
    assert len(words) > 200
    assert [w for w in words if opsearch._fold(w) in questions] == []


@pytest.mark.parametrize("query,gold", [
    ("ボケた画像を鮮明にしたい", {"iv_wiener_deconv_spatial", "iv_unsharp_deblur", "iv_motion_deblur", "xsk2_wiener",
                               "xsp_wiener", "unsharp", "cv_sharpen", "xpil_unsharp_mask", "xkor_unsharp"}),
    ("照明のムラを消す", {"flat_field_correct", "background_flatten", "lens_shading_correct"}),
    ("ネジが何本あるか数える", {"blob_count", "count_obj", "blob_count_interval", "cv_cc_count"}),
    ("Löcher im Bild schließen", {"fill_up", "fill_holes", "fill_up_shape"}),
])
def test_everyday_words_reach_the_ops(query, gold):
    names = [o["name"] for o in opsearch.search_ops(query, k=5)["ops"]]
    assert gold & set(names), names


def test_a_question_without_table_words_is_unchanged():
    assert opsearch._plain_word_tokens("gauss filter sigma", set()) == []
