# -*- coding: utf-8 -*-
"""FIND1 の退行の表: 前の版で見つかっていた op が、同じ入口・同じ語で今も見つかる。

基準 ``tests/data/find1_baseline_2026_12_20.json`` は、1.3.0(``fa6cb67925``)と、
FIND1 の前の土台(``e53d0b4850``)の写しで、この試験の ``collect`` をそのまま走らせて作った
(``collect`` を写しの木で呼ぶ台本は記録の場所にあり、リポジトリには入れない)。決まった問いは 301 個:
DISC1 の現場の言い方 30 個とその 1 語 30 個、結果を見る前に凍結した 20 個、設計で名指しの語、
索引から等間隔に選んだ 52 op の検索語 4 種(名前の珍しい 1 語・名前を空白で・英語の説明・日本語の説明)。

比べ方(設計 DESIGN.md 7 節 / 5.1 節):

* CLI ``fullseye ops --search`` と ``fullseye.list_ops(search=)``(切り詰めの無い見え方):
  土台 ``e53d0b4850`` の名前の並びが、今の並びの**先頭**にそのまま在る(今の規則で当たる op は、
  同じ集合・同じ並びで先に出す。増える行はその後ろ)。1.3.0 の並びは今の並びの**部分列**
  (1.3.0 の CLI は画像の語彙だけを見ていた。今は全層で、台帳の行が前に並ぶ)。
* MCP ``fullseye_search_ops`` の ``limit=100``: 前の名前の集合 ⊆ 今の名前の集合。
* 順位のある入口の既定(MCP ``fullseye_search_ops`` 既定・``fullseye_find_ops`` 既定・
  ``fullseye.search_ops`` 既定・``fullseye.op_find`` 既定): 前の既定の行 ⊆ 今の既定の行。
  今の行の ``same_as``(同じ中身の別名)に出る名前も「見つかった」に数える。
  名指しの例外は 1 つだけ: MCP ``search_ops`` の既定で、名前を書いた問いの行を先頭へ上げた
  (``match == "exact"``)数だけ、前の既定の末尾の行が押し出されてよい(設計 5.1 節)。
* 前の版でその入口が例外・引数違反で答えなかった問いは比べない。前は答えたのに今は答えない問いは落とす。

時間: 前の版がその入口で何も見つけなかった問いは、失う物が無いので回さない。MCP の 3 つの入口
(``call_tool`` 1 回が 0.6〜0.8 秒)は、毎回の組では前に何か見つけた問いから等間隔に約 36 個だけを回す。
``FULLSEYE_DISCOVERY_FULL=1`` の時は全部(設計 7 節の「全数の組」)。CLI・``list_ops``・``search_ops``・
``op_find`` は毎回、前に何か見つけた問いを全部。
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import warnings

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
BASELINE = os.path.join(HERE, "data", "find1_baseline_2026_12_20.json")

#: 入口の名前 → 比べ方(prefix_e53 = 土台の並びが先頭に在る / subset = 集合の包含)
ENTRIES = ("cli", "list_default", "list_ledger", "mcp_search_100", "mcp_search_default",
           "mcp_find_default", "search_ops_default", "op_find_default")
ORDERED = ("cli", "list_default", "list_ledger")
#: 1 回が重い入口(毎回の組では約 36 問いだけ)
SLOW = ("mcp_search_100", "mcp_search_default", "mcp_find_default")
FULL = os.environ.get("FULLSEYE_DISCOVERY_FULL") == "1"
#: MCP search_ops の既定で、同じ呼び出しの中で ``match == "exact"`` だった行の名前(問い → 名前の列)
_EXACT: dict[str, list[str]] = {}


# ---------------------------------------------------------------- 入口を実際に呼ぶ(基準もこの関数で作った)
def _known_names() -> set[str]:
    import fullseye
    path = os.path.join(os.path.dirname(fullseye.__file__), "data", "OP_INDEX.json")
    with open(path, encoding="utf-8") as fh:
        return {row["name"] for row in json.load(fh)["ops"]}


def _cli_names(query: str, known: set[str]):
    """``fullseye ops --search <query>`` を同じプロセスで走らせ、印字された行の op 名を順に返す。"""
    import imgevolve
    argv, out = sys.argv, io.StringIO()
    sys.argv = ["imgevolve.py", "ops", "--search", query]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = imgevolve.main()
    except SystemExit as exc:                                  # 引数違反(2)など
        rc = exc.code
    finally:
        sys.argv = argv
    if rc not in (0, None):
        return None
    names = []
    for line in out.getvalue().splitlines():
        head = line.split(" ", 1)[0].strip()
        if head in known:
            names.append(head)
    return names


def _tool(name: str, args: dict):
    from fullseye.mcp import server as M
    from fullseye.mcp.catalog import Catalog
    cat = _tool.__dict__.setdefault("cat", Catalog.load())
    try:
        r = M.call_tool(name, args, cat)
    except Exception:                                          # noqa: BLE001  ArgError など
        return None
    if r.get("isError"):
        return None
    return r.get("structuredContent") or {}


def _rows_names(rows) -> list[str]:
    return [row["name"] for row in rows or ()]


def _rows_found(rows) -> list[str]:
    """行の名前と、``same_as`` にだけ出る別名(並びは行の順)。"""
    out = []
    for row in rows or ():
        out.append(row["name"])
        out.extend(row.get("same_as") or ())
    return out


def entry_names(entry: str, query: str, known: set[str]):
    """入口 1 つ・問い 1 つ → 見つかった op 名の列(答えなければ None)。"""
    import fullseye
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            if entry == "cli":
                return _cli_names(query, known)
            if entry == "list_default":
                return [r["name"] for r in fullseye.list_ops(search=query)]
            if entry == "list_ledger":
                return [r["name"] for r in fullseye.list_ops(search=query, include_ledger=True)]
            if entry == "mcp_search_100":
                sc = _tool("fullseye_search_ops", {"query": query, "limit": 100})
                return None if sc is None else _rows_names(sc.get("ops"))
            if entry == "mcp_search_default":
                sc = _tool("fullseye_search_ops", {"query": query})
                if sc is None:
                    return None
                _EXACT[query] = [row["name"] for row in sc.get("ops") or () if row.get("match") == "exact"]
                return _rows_names(sc.get("ops"))
            if entry == "mcp_find_default":
                sc = _tool("fullseye_find_ops", {"query": query})
                return None if sc is None else _rows_found(sc.get("ops"))
            if entry == "search_ops_default":
                return _rows_found(fullseye.search_ops(query)["ops"])
            if entry == "op_find_default":
                return [h["op"] for h in fullseye.op_find(query)]
        except (ValueError, TypeError, KeyError):
            return None
    raise KeyError(entry)


def collect(queries: list, entries=ENTRIES) -> dict[str, list]:
    """問いの列 × 入口 → 見つかった名前の列(``None`` の問いは飛ばして ``None``)。基準を作る台本もこの関数を呼ぶ。"""
    os.environ.setdefault("FULLSEYE_NO_SHORTCUTS", "1")
    known = _known_names()
    return {e: [None if q is None else entry_names(e, q, known) for q in queries] for e in entries}


SAMPLE_TARGET = 36


def sampled(entry: str, base: dict) -> list:
    """回す問い(回さない問いは ``None``)。前のどちらかの版で何か見つけた問いだけ。重い入口は毎回の組で
    その中から等間隔に約 ``SAMPLE_TARGET`` 個(``FULLSEYE_DISCOVERY_FULL=1`` なら全部)。"""
    queries = [q["q"] for q in base["queries"]]
    useful = [i for i in range(len(queries)) if any(res[entry][i] for res in base["results"].values())]
    if not FULL and entry in SLOW:
        step = max(1, len(useful) // SAMPLE_TARGET)
        useful = useful[::step]
    keep = set(useful)
    return [q if i in keep else None for i, q in enumerate(queries)]


# ---------------------------------------------------------------- 比べる
def _load_baseline() -> dict:
    with open(BASELINE, encoding="utf-8") as fh:
        base = json.load(fh)
    table = base["names"]
    for tree in base["results"].values():
        for entry, per_q in tree.items():
            tree[entry] = [None if v is None else [table[i] for i in v] for v in per_q]
    return base


def _is_subsequence(small: list[str], big: list[str]) -> bool:
    it = iter(big)
    return all(any(x == y for y in it) for x in small)


def check_entry(entry: str, base: dict, now: list, exact_now: dict | None = None,
                asked: list | None = None) -> list[str]:
    """基準の 2 つの木と今の結果を比べ、退行の説明の列を返す(空なら通る)。``asked`` で ``None`` の問いは回していない。"""
    queries = [q["q"] for q in base["queries"]]
    asked = queries if asked is None else asked
    bad = []
    for tree, res in base["results"].items():
        for i, q in enumerate(queries):
            before, after = res[entry][i], now[i]
            if before is None or asked[i] is None:
                continue
            if after is None:
                bad.append("%s %s %r: answered before, fails now" % (tree, entry, q))
                continue
            if entry in ORDERED:
                ok = (after[:len(before)] == before) if tree == "e53d0b4850" else _is_subsequence(before, after)
                if not ok:
                    lost = sorted(set(before) - set(after))
                    bad.append("%s %s %r: order/set changed (lost %s)" % (tree, entry, q, lost[:8]))
                continue
            lost = [n for n in dict.fromkeys(before) if n not in set(after)]
            if entry == "mcp_search_default" and lost:
                promoted = [n for n in (exact_now or {}).get(q, ()) if n not in set(before)]
                tail = list(dict.fromkeys(before))[-len(promoted):] if promoted else []
                if len(lost) <= len(promoted) and all(n in tail for n in lost):
                    lost = []
            if lost:
                bad.append("%s %s %r: lost %s" % (tree, entry, q, lost[:8]))
    return bad


@pytest.fixture(scope="module")
def baseline():
    base = _load_baseline()
    assert set(base["results"]) == {"fa6cb67925", "e53d0b4850"}
    assert len(base["queries"]) >= 300
    return base


def test_baseline_is_not_empty(baseline):
    """基準が空の表で素通りしないこと(どの入口も、前の版で何かを見つけた問いが十分に在る)。"""
    for tree, res in baseline["results"].items():
        for entry in ENTRIES:
            found = sum(1 for v in res[entry] if v)
            assert found >= 30, (tree, entry, found)
            names = {n for v in res[entry] if v for n in v}
            assert len(names) >= 100, (tree, entry, len(names))
    for entry in ENTRIES:                                     # 回す問いが、前に見つかった問いを十分に含む
        asked = sampled(entry, baseline)
        kept = sum(1 for i, q in enumerate(asked) if q is not None and baseline["results"]["e53d0b4850"][entry][i])
        assert kept >= (30 if entry in SLOW and not FULL else 39), (entry, kept)


@pytest.mark.parametrize("entry", ENTRIES)
def test_found_before_is_found_now(entry, baseline):
    asked = sampled(entry, baseline)
    _EXACT.clear()
    now = collect(asked, (entry,))[entry]
    bad = check_entry(entry, baseline, now, dict(_EXACT), asked)
    assert not bad, "%d regressions, first: %s" % (len(bad), "\n".join(bad[:20]))

