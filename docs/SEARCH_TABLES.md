# The everyday-word tables of the op search

The op search (`search_ops`, `op_find` and the MCP tool `fullseye_find_ops`) ranks operators by the words
of their names and descriptions. Two hand-written tables let everyday questions reach the right operator
when they share no word with it:

| Table | What it holds | How it acts |
|---|---|---|
| `fullseye/taskwords.py` (`TASKS`) | A *task*: a few concepts that must all be named, words that show another meaning, and the operators for the task, the best first | The operators of every task the question names go in front of the ranking |
| `fullseye/data/PLAIN_WORDS.json` | Everyday words in seven languages (`plain`) and the technical words they stand for (`terms`) | The technical words are added to the question before the ranking |

## When operators are added

`tests/test_op_search_tables_cover_new_ops_089_2026_12_27.py` fails when the search index holds an operator
that is not in `tools/data/op_search_reviewed_ops.json`. For each new operator:

1. Ask how a user would say what it does, in plain words and without its name, in English and Japanese at
   least. Run those questions: `python -c "import fullseye; print([o['name'] for o in fullseye.search_ops('...', k=5)['ops']])"`.
2. If it is not in the first five:
   - When the question names a task that a row of `TASKS` already covers (for example selecting regions by
     area or circularity), put the operator in that row's list, first if it is now the best one.
   - When it is a new task, add a row: the concepts as regular expressions with every word form, words
     that mean something else, and the operators.
   - When only a word is missing, add the everyday word and its technical term to `PLAIN_WORDS.json`.
     Do not put whole questions or English technical words in `plain`.
3. Add the operator to `tools/data/op_search_reviewed_ops.json`, also when no table needed a change.
   `python tools/op_search_bench.py --new-ops` lists the operators still to look at, and
   `--mark-reviewed` adds all of them at once after the review.
4. Run `python tools/op_search_bench.py` and compare with the numbers before the change. A table entry
   that helps one question and costs several others is not worth it.

Every operator named in `TASKS` must exist (`tests/test_ai_user_search_2026_12_25.py`), so an operator
goes into a row only in the change that adds it.
