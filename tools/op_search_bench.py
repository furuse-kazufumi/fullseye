"""Score the op search entry points on everyday-language questions (Review 087 SEARCH-BENCH).

Usage::

    python tools/op_search_bench.py                       # the open questions
    python tools/op_search_bench.py --file other.json     # another question file (for example a held-out half)
    python tools/op_search_bench.py --json out.json       # also write every answer
    python tools/op_search_bench.py --new-ops             # operators not yet looked at for the tables
    python tools/op_search_bench.py --mark-reviewed       # record them as looked at (docs/SEARCH_TABLES.md)

A question file is JSON: ``{"questions": [{"id", "task", "lang", "q", "gold": [op names]}]}``. A question is
answered at rank k when any of its gold names is among the first k names an entry point returns. For each entry
point the tool prints the share answered at rank 1, 3 and 5, the share that returned nothing, and the same by
language, plus the mean time and the mean size of the answer in characters.

Entry points: ``op_find`` (``fullseye.op_find``), ``search_ops`` (``fullseye.search_ops``) and ``find_ops``
(the MCP tool ``fullseye_find_ops`` through ``fullseye.mcp.server.call_tool``). The questions are not used to
tune anything; keep a held-out half and score it once, at the end.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
OPEN = os.path.join(HERE, "data", "op_search_bench_open.json")
REVIEWED = os.path.join(HERE, "data", "op_search_reviewed_ops.json")
RANKS = (1, 3, 5)


def load_questions(path):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    qs = doc["questions"] if isinstance(doc, dict) else doc
    for q in qs:
        if not q.get("q") or not q.get("gold"):
            raise ValueError("question %r needs q and gold" % (q.get("id"),))
    return qs


def _names(rows, key):
    return [r.get(key) for r in rows if isinstance(r, dict) and r.get(key)]


def entry_points():
    """``{name: fn(query) -> (names, answer_size_in_characters)}``. An entry point that cannot load is left out."""
    import fullseye as fs
    out = {
        "op_find": lambda q: (lambda r: (_names(r, "op"), len(json.dumps(r, ensure_ascii=False, default=str))))(
            fs.op_find(q, limit=5)),
        "search_ops": lambda q: (lambda r: (_names(r.get("ops", []), "name"),
                                            len(json.dumps(r, ensure_ascii=False, default=str))))(
            fs.search_ops(q, k=5)),
    }
    try:
        from fullseye.mcp import server as S
        from fullseye.mcp.catalog import Catalog
        from fullseye.mcp.handles import HandleStore
        cat = Catalog.load()
        store = HandleStore(thumb_dir=tempfile.mkdtemp(prefix="opbench-"))

        def find_ops(q):
            r = S.call_tool("fullseye_find_ops", {"query": q, "limit": 5}, cat, store)
            sc = r.get("structuredContent") or {}
            text = "".join(c.get("text", "") for c in r.get("content", []) if isinstance(c, dict))
            return _names(sc.get("ops", []), "name"), len(text) + len(json.dumps(sc, ensure_ascii=False, default=str))
        out["find_ops"] = find_ops
    except Exception as exc:                          # noqa: BLE001 — report and score the others
        print("find_ops left out: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
    return out


def score(questions, fns):
    """``{entry: {"all": stats, "by_lang": {lang: stats}}, ...}`` and the answers."""
    res, answers = {}, []
    for name, fn in fns.items():
        acc = defaultdict(lambda: {"n": 0, "zero": 0, **{"top%d" % k: 0 for k in RANKS}})
        t_sum = size_sum = 0.0
        for q in questions:
            t0 = time.perf_counter()
            got, size = fn(q["q"])
            t_sum += time.perf_counter() - t0
            size_sum += size
            gold = set(q["gold"])
            first = next((i + 1 for i, n in enumerate(got) if n in gold), None)
            answers.append({"entry": name, "id": q.get("id"), "q": q["q"], "got": got[:5], "rank": first})
            for key in ("all", q.get("lang", "?")):
                a = acc[key]
                a["n"] += 1
                a["zero"] += not got
                for k in RANKS:
                    a["top%d" % k] += first is not None and first <= k
        n = max(1, len(questions))
        res[name] = {"by": {k: dict(v) for k, v in acc.items()}, "mean_s": t_sum / n, "mean_chars": size_sum / n}
    return res, answers


def _row(label, a):
    n = max(1, a["n"])
    return "%-10s n=%3d  top1 %5.1f %%  top3 %5.1f %%  top5 %5.1f %%  zero %5.1f %%" % (
        label, a["n"], 100.0 * a["top1"] / n, 100.0 * a["top3"] / n, 100.0 * a["top5"] / n, 100.0 * a["zero"] / n)


def index_ops():
    """The operator names of the search index."""
    from fullseye import opsearch
    return sorted({row["n"] for row in opsearch.load_index()["rows"]})


def new_ops(path=REVIEWED):
    """Operators of the index that ``path`` does not list (R087 SEARCH-TABLES)."""
    with open(path, encoding="utf-8") as fh:
        seen = set(json.load(fh)["ops"])
    return [name for name in index_ops() if name not in seen]


def mark_reviewed(path=REVIEWED):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc["ops"] = sorted(set(doc["ops"]) | set(index_ops()))
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, indent=0) + "\n")
    return doc["ops"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--file", default=OPEN)
    ap.add_argument("--json", default=None)
    ap.add_argument("--only", default=None, help="comma-separated entry points")
    ap.add_argument("--new-ops", action="store_true", help="list operators not yet looked at for the tables")
    ap.add_argument("--mark-reviewed", action="store_true", help="record every operator of the index as looked at")
    args = ap.parse_args(argv)
    if args.new_ops:
        for name in new_ops():
            print(name)
        return 0
    if args.mark_reviewed:
        print("%d operators recorded in %s" % (len(mark_reviewed()), os.path.relpath(REVIEWED, ROOT)))
        return 0
    qs = load_questions(args.file)
    fns = entry_points()
    if args.only:
        fns = {k: v for k, v in fns.items() if k in args.only.split(",")}
    res, answers = score(qs, fns)
    for name, r in res.items():
        print("== %s  (%.3f s and %.0f characters per question)" % (name, r["mean_s"], r["mean_chars"]))
        print(_row("all", r["by"]["all"]))
        for lang in sorted(k for k in r["by"] if k != "all"):
            print(_row(lang, r["by"][lang]))
    if args.json:
        with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"scores": res, "answers": answers}, fh, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
