"""Review 087 SEARCH-BENCH: the everyday-language question file is well formed and the scorer counts right."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import op_search_bench as B                                   # noqa: E402


def test_open_questions_name_only_indexed_ops():
    qs = B.load_questions(B.OPEN)
    with open(os.path.join(ROOT, "fullseye", "data", "OP_SEARCH.json"), encoding="utf-8") as fh:
        text = fh.read()
    assert len(qs) >= 100
    assert len({q["lang"] for q in qs}) == 7
    for q in qs:
        for g in q["gold"]:
            assert '"%s"' % g in text, (q["id"], g)


def test_scorer_counts_ranks_and_empty_answers():
    qs = [{"id": 1, "lang": "ja", "q": "a", "gold": ["x"]}, {"id": 2, "lang": "en", "q": "b", "gold": ["y"]},
          {"id": 3, "lang": "en", "q": "c", "gold": ["z"]}]
    answers = {"a": ["x", "p"], "b": ["p", "q", "r", "y"], "c": []}
    res, rows = B.score(qs, {"fake": lambda q: (answers[q], 10)})
    a = res["fake"]["by"]["all"]
    assert (a["n"], a["top1"], a["top3"], a["top5"], a["zero"]) == (3, 1, 1, 2, 1)
    assert [r["rank"] for r in rows] == [1, 4, None]
    assert res["fake"]["mean_chars"] == 10
