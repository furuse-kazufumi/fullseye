"""R087 SEARCH-TABLES: a new operator is looked at for the everyday-word tables before it ships.

The tables of fullseye/taskwords.py and fullseye/data/PLAIN_WORDS.json are written by hand, so an operator
added later is found only by the words of its own name and description. tools/data/op_search_reviewed_ops.json
lists the operators that have been looked at; docs/SEARCH_TABLES.md says what to do for a new one.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import op_search_bench as B  # noqa: E402


def test_every_operator_of_the_index_has_been_looked_at_for_the_tables():
    missing = B.new_ops()
    assert not missing, ("%d operator(s) not yet looked at for the everyday-word tables: %s. Follow docs/SEARCH_TABLES.md, "
                         "then run python tools/op_search_bench.py --mark-reviewed" % (len(missing), ", ".join(missing[:20])))


def test_the_reviewed_list_is_sorted_and_has_no_duplicates():
    with open(B.REVIEWED, encoding="utf-8") as fh:
        ops = json.load(fh)["ops"]
    assert ops == sorted(set(ops))


def test_a_new_operator_is_reported(tmp_path):
    path = tmp_path / "reviewed.json"
    ops = B.index_ops()
    path.write_text(json.dumps({"ops": ops[1:]}), encoding="utf-8")
    assert B.new_ops(str(path)) == [ops[0]]
