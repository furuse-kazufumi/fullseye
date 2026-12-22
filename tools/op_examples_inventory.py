# -*- coding: utf-8 -*-
"""全 op の「例の頁」の棚卸し(2026-12-22)/ Inventory of the per-op example pages.

作者の決定: 1.5.0 は、例の頁(``fullseye/op_examples/<op>.md``)が無い op が 0 になるまで出さない。
この台本はその門と計画の数を作る。op のコードは import しない(帳簿と生成済みのノートを読むだけ)。

Author's decision: 1.5.0 does not ship until every op has an example page
(``fullseye/op_examples/<op>.md``). This script produces the counts for that gate and for the plan.
It never imports operator code; it reads the ledgers and the generated op notes only.

族の分け方 / How ops are grouped into families
---------------------------------------------
* 族 = ``docs/ops/<dim>/<category>/<op>.md`` の ``dim``(front matter の ``dim:``)。小分け = ``category``。
  これは ``tools/opdocs.py`` が各 op の登録先(2-D 登録表・3-D 目録・各台帳)から作る、利用者に見せている
  分け方そのもの。モジュール名で分けないのは、OP_INDEX の 2906 op(2026-12-22)が ``module`` を持たず
  (台帳 op)、名前の接頭辞は ``drive`` の条文 op のように族を表さないものが多いため。
  Family = the ``dim`` of the op's generated note, sub-family = ``category``. This is the grouping
  ``tools/opdocs.py`` derives from each op's registry and the one users already see. Module names are not
  used because 2906 ops (2026-12-22) carry no ``module`` in OP_INDEX, and name prefixes often do not denote a family.
* 1 つの名前にノートが 2 枚ある op(例: ``lowpass`` は oned と 2d)は、カードの ``in_sort`` とノートの
  ``in:`` が合うほうを採り、合わなければ並べた最初のほう。
  When a name has two notes, the one whose ``in:`` matches the card's ``in_sort`` wins, else the first.
* 数える単位は OP_CARDS の行(3859 行、名前は 3853 種、2026-12-22)。同じ名前が 2 行ある 6 op は、例の頁が
  名前で 1 枚なので、頁を 1 枚書くと 2 行とも「頁あり」になる(頁には両方の入力の例を載せる約束)。
  The unit is an OP_CARDS row; a page is keyed by name, so one page covers both rows of the 6 shared names.

材料の数え方 / What counts as material
--------------------------------------
* ``poc``: ``examples/`` と ``examples_3d/`` の台本が op を**呼んでいる**(``tools/op_example_index._called``、
  コメントと docstring を落としてから ``name(`` ``.name(`` ``"name"`` を探す。数え過ぎる側に倒した検出)。
* ``test``: ``tests/test_*.py`` のどれかの関数が同じ検出で op を呼んでいる。
* ``test_assert``: 呼んでいる試験関数のうち、``assert``(か ``pytest.raises``)を持ち、引数が無いか
  ``tmp_path`` だけで、飾り(parametrize など)が無く、呼ぶ op が ``FOCUSED_MAX`` 個以下のもの
  (= 関数を切り出せばそのまま走る見込みの高い材料)が 1 本以上ある。
* ``doc``: op ノートの「使い方」(実装の docstring)に ``>>>`` がある。
* 検出は文字列の照合なので、短い名前(``median`` など)は他の物の呼び出しを拾うことがある。数は上限寄り。
  Detection is textual and errs on over-counting; treat the material counts as upper bounds.

使い方 / Usage::

    python tools/op_examples_inventory.py                 # 族ごとの表 / table per family
    python tools/op_examples_inventory.py --json out.json # 行ごとの結果も書く / per-op rows too
    python tools/op_examples_inventory.py --family optics # 族の中の小分けごと / per category of one family
    python tools/op_examples_inventory.py --check         # 例の頁の無い op の数 / ops without a page
    python tools/op_examples_inventory.py --check --max 3849  # それより増えたら終了コード 1
"""
from __future__ import annotations

import argparse
import ast
import collections
import json
import os
import re
import sys
import textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

CARDS = os.path.join(ROOT, "fullseye", "data", "OP_CARDS.json")
PAGES = os.path.join(ROOT, "fullseye", "op_examples")
NOTES = os.path.join(ROOT, "docs", "ops")

#: 光学を最優先にする族の順 / families worked first, optics first (author's priority).
OPTICS_FIRST = ("optics",)
#: 光学に隣る族(計画の第 2 群。分け方はこの台本の判断で、作者の決定ではない)。
#: Optics-adjacent families (the plan's second group; this grouping is this script's judgement).
OPTICS_ADJACENT = ("interferometry", "lightfield", "photon", "specular", "colortransport", "geocam",
                   "calib", "tomography")

_FM = re.compile(r"\A---\r?\n(.*?)\r?\n---", re.S)
_IMPL = re.compile(r"実装を直接呼ぶなら `import ([\w.]+);")
_PAGE_OP = re.compile(r"^op: `([\w.]+)`", re.M)


def _front_matter(text: str) -> dict:
    m = _FM.match(text)
    out = {}
    if not m:
        return out
    for line in m.group(1).splitlines():
        k, sep, v = line.partition(":")
        if sep:
            out[k.strip()] = v.split("#", 1)[0].strip()
    return out


def load_notes() -> dict:
    """op 名 -> [ノートの情報] / op name -> list of generated-note records."""
    notes = collections.defaultdict(list)
    for dirpath, _dirs, files in os.walk(NOTES):
        for f in sorted(files):
            if not f.endswith(".md"):
                continue
            path = os.path.join(dirpath, f)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            fm = _front_matter(text)
            if "op" not in fm:
                continue
            usage = text.split("## 使い方", 1)[1] if "## 使い方" in text else ""
            usage = usage.split("\n## ", 1)[0]
            impl = _IMPL.search(text)
            notes[fm["op"]].append({
                "path": os.path.relpath(path, ROOT).replace(os.sep, "/"),
                "dim": fm.get("dim", ""), "category": fm.get("category", ""), "in": fm.get("in", ""),
                "impl": impl.group(1) if impl else "",
                "doc_example": ">>>" in usage,
            })
    for v in notes.values():
        v.sort(key=lambda r: r["path"])
    return notes


def load_pages() -> dict:
    """例の頁: op 名 -> 頁の例の本数 / example pages: op name -> number of examples on the page."""
    out = {}
    if not os.path.isdir(PAGES):
        return out
    for f in sorted(os.listdir(PAGES)):
        if not f.endswith(".md") or f == "README.md":
            continue
        with open(os.path.join(PAGES, f), encoding="utf-8") as fh:
            text = fh.read()
        m = _PAGE_OP.search(text)
        name = m.group(1).rsplit(".", 1)[-1] if m else f[:-3]
        out[name] = len(re.findall(r"^```python", text, re.M))
    return out


def _test_functions():
    """tests/test_*.py の関数ごとに (ファイル, 関数名, 散文を落としたソース, assert の有無, 自立か)。"""
    from op_example_index import _strip_prose
    tdir = os.path.join(ROOT, "tests")
    for f in sorted(os.listdir(tdir)):
        if not (f.startswith("test_") and f.endswith(".py")):
            continue
        with open(os.path.join(tdir, f), encoding="utf-8", errors="replace") as fh:
            src = fh.read()
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not node.name.startswith("test"):
                continue
            seg = ast.get_source_segment(src, node) or ""
            body = _strip_prose(textwrap.dedent(seg))
            has_assert = any(isinstance(n, ast.Assert) for n in ast.walk(node)) or "pytest.raises" in body
            args = [a.arg for a in node.args.args]
            standalone = all(a in ("tmp_path", "self") for a in args) and not node.decorator_list
            yield f, node.name, body, has_assert, standalone


_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
#: 1 つの試験関数が呼ぶ op がこれより多ければ、名前を並べて回す一覧の試験(型の契約・探針の掃引など)と見て
#: 段 A の材料に数えない。値は判断(8 = 処方 → 追跡 → 評価の 1 本の流れに収まる数)。
#: A test function calling more ops than this is a sweep over a name list, not extractable material for tier A.
FOCUSED_MAX = 8


def scan_material(names) -> dict:
    """op 名 -> {"poc": [...], "test": n, "test_assert": n}。"""
    from op_example_index import _called, _sources
    names = set(names)
    mat = {n: {"poc": [], "test": 0, "test_assert": 0, "test_files": set()} for n in names}
    for subdir in ("examples", "examples_3d"):
        for ex, src in _sources(subdir).items():
            for n in names.intersection(_WORD.findall(src)):
                if _called(n, src):
                    mat[n]["poc"].append("%s/%s" % (subdir, ex))
    for f, _fn, body, has_assert, standalone in _test_functions():
        hits = [n for n in names.intersection(_WORD.findall(body)) if _called(n, body)]
        focused = len(hits) <= FOCUSED_MAX
        for n in hits:
            mat[n]["test"] += 1
            mat[n]["test_files"].add(f)
            if has_assert and standalone and focused:
                mat[n]["test_assert"] += 1
    for v in mat.values():
        v["test_files"] = sorted(v["test_files"])
    return mat


def build_rows(material: bool = True):
    with open(CARDS, encoding="utf-8") as fh:
        cards = json.load(fh)["ops"]
    notes = load_notes()
    pages = load_pages()
    names = {c["name"] for c in cards}
    # --check は頁の有無だけを見る(材料の走査は 1〜2 分かかるので省く)/ --check skips the slow scan
    mat = scan_material(names) if material else {n: {"poc": [], "test": 0, "test_assert": 0,
                                                     "test_files": []} for n in names}
    rows = []
    for c in cards:
        cand = notes.get(c["name"], [])
        note = next((r for r in cand if r["in"] and r["in"] == c["in_sort"]), cand[0] if cand else None)
        m = mat[c["name"]]
        rows.append({
            "name": c["name"], "entry": c["entry"], "in_sort": c["in_sort"], "out_sort": c["out_sort"],
            "family": note["dim"] if note else "(no note)", "category": note["category"] if note else "",
            "note": note["path"] if note else "", "impl": note["impl"] if note else "",
            "page": c["name"] in pages, "page_examples": pages.get(c["name"], 0),
            "poc": m["poc"], "tests": m["test"], "tests_standalone_assert": m["test_assert"],
            "test_files": m["test_files"], "doc_example": bool(note and note["doc_example"]),
        })
    return rows, pages


def tier(r) -> str:
    """下書きを機械で作れる見込みの段 / how far a draft can be made by machine.

    A: 引数なしで assert つきの試験関数がある(切り出せば走る見込みが高い)
    B: それ以外の材料がある(PoC の呼び出し・固定値に頼る試験・docstring の >>>)
    C: 材料なし(カードの ``call`` の雛形と in_sort の合成入力からしか作れない)
    """
    if r["tests_standalone_assert"]:
        return "A"
    if r["poc"] or r["tests"] or r["doc_example"]:
        return "B"
    return "C"


def family_order(fams):
    first = [f for f in OPTICS_FIRST if f in fams]
    adj = [f for f in OPTICS_ADJACENT if f in fams]
    rest = sorted((f for f in fams if f not in first and f not in adj), key=lambda f: (-fams[f], f))
    return first + adj + rest


def summarize(rows):
    fams = collections.Counter(r["family"] for r in rows)
    out = []
    for f in family_order(fams):
        rs = [r for r in rows if r["family"] == f]
        t = collections.Counter(tier(r) for r in rs)
        out.append({
            "family": f, "ops": len(rs), "with_page": sum(r["page"] for r in rs),
            "poc": sum(bool(r["poc"]) for r in rs), "tests": sum(bool(r["tests"]) for r in rs),
            "doc": sum(r["doc_example"] for r in rs),
            "material": sum(bool(r["poc"] or r["tests"] or r["doc_example"]) for r in rs),
            "A": t["A"], "B": t["B"], "C": t["C"],
            "apply": sum(r["entry"] == "apply" for r in rs), "op_run": sum(r["entry"] == "op_run" for r in rs),
        })
    return out


def _print_table(summary, rows):
    cols = ("family", "ops", "with_page", "poc", "tests", "doc", "material", "A", "B", "C", "apply", "op_run")
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    tot = collections.Counter()
    for s in summary:
        print("| " + " | ".join(str(s[c]) for c in cols) + " |")
        for c in cols[1:]:
            tot[c] += s[c]
    print("| **total** | " + " | ".join(str(tot[c]) for c in cols[1:]) + " |")
    names = {r["name"] for r in rows}
    print()
    print("rows (OP_CARDS) = %d, distinct names = %d" % (len(rows), len(names)))


def categories(rows, family):
    """1 つの族の小分け(category)ごとの数 / per-category counts inside one family."""
    rs = [r for r in rows if r["family"] == family]
    cats = collections.Counter(r["category"] for r in rs)
    out = []
    for cat, n in sorted(cats.items(), key=lambda kv: (-kv[1], kv[0])):
        cr = [r for r in rs if r["category"] == cat]
        t = collections.Counter(tier(r) for r in cr)
        out.append({"category": cat, "ops": n, "with_page": sum(r["page"] for r in cr),
                    "A": t["A"], "B": t["B"], "C": t["C"]})
    return out


def _print_categories(rows, family):
    cols = ("category", "ops", "with_page", "A", "B", "C")
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    for c in categories(rows, family):
        print("| " + " | ".join(str(c[k]) for k in cols) + " |")


def missing(rows):
    """例の頁の無い op(カードの行で数える)/ ops without an example page (card rows)."""
    return [r for r in rows if not r["page"]]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Inventory of per-op example pages (fullseye/op_examples).")
    ap.add_argument("--json", help="write per-op rows and the per-family summary to this file")
    ap.add_argument("--check", action="store_true", help="print the number of ops without an example page")
    ap.add_argument("--family", help="print the per-category counts of one family (e.g. optics, 2d)")
    ap.add_argument("--max", type=int, default=None,
                    help="with --check: exit 1 when more ops than this lack a page (a ratchet for CI)")
    args = ap.parse_args(argv)
    rows, pages = build_rows(material=not args.check)
    miss = missing(rows)
    orphan = sorted(set(pages) - {r["name"] for r in rows})
    if args.check:
        print("ops without an example page: %d of %d (pages: %d, orphan pages: %d)"
              % (len(miss), len(rows), len(pages), len(orphan)))
        for name in orphan:
            print("orphan page (no such op in OP_CARDS): %s" % name)
        if orphan:
            return 1
        if args.max is not None and len(miss) > args.max:
            print("FAIL: %d ops lack an example page, the ceiling is %d" % (len(miss), args.max))
            return 1
        return 0
    if args.family:
        _print_categories(rows, args.family)
        return 0
    summary = summarize(rows)
    _print_table(summary, rows)
    if args.json:
        with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"summary": summary, "rows": rows}, fh, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
