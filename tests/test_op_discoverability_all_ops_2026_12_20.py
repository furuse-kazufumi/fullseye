# -*- coding: utf-8 -*-
"""FIND1 M6 全数の門: 全部の op が、どの入口からでも言葉で見つかる(設計 DESIGN.md 7 節・8 節 M6)。

入口の関数を実際に呼ぶ(核での代用や、``search_ops`` 1 回から入口の見え方を導く方法は使わない)。

* (a) 名前の 3 形(そのまま ``telecentric_lens``・空白 ``telecentric lens``・ハイフン ``telecentric-lens``)→
  名前の 3 つの入口で 100%。名前の段は説明の段に頼らないので、CLI は ``ops --search <q> --name-only``、
  ``list_ops`` は ``search_in="name"``、MCP ``fullseye_search_ops`` はハンドラをそのまま通し、説明の段
  (``fullseye.opdiscover.description_stage``)だけを試験の中で空を返す関数に差し替えて回す。別に、抜き取りで
  「既定の呼び方の名前の段の行 = 説明の段を省いた呼び方の行」を確かめる(差し替えが名前の段を変えていない)。
* (b) 名前の珍しい 1 語(a1)・英語の説明の珍しい 2 語(b1)・日本語の説明の珍しい 1 語(c1)→ 入口ごとの下限。
  検索語の作り方は DISC1 の ``disc1_common.py``(``name_tokens``・``en_words``・``ja_terms``・``en_text``・
  ``ja_text``・``queries_for``)を写した。DF は同梱の ``OP_INDEX.json`` の全 op と ``OP_SEARCH.json`` の先頭の行。
  入口: CLI ``ops --search``(説明の段・関数の段つき)、``fullseye.list_ops(search=)``、MCP
  ``fullseye_search_ops`` の既定(名前の段の行 + ``description_matches`` の行)、MCP ``fullseye_find_ops`` の既定
  (行と ``same_as``)、``fullseye.search_ops`` の既定(行と ``same_as``)。どれも既定の limit のまま。
* (c) 索引の外の関数(``opdiscover.facade_functions()``)の件数が下限以上で、CLI ``ops --search <関数名>`` の
  関数の段に、その関数が出る。

2 つの組:

* 毎回の組(``tools/ci_always_run.txt`` に載せる): op の名前の CRC-32 で抜き取る(op を 1 本足しても、他の op の
  当落は変わらない)。(a) は 1/``NAME_STRIDE``、(b) と ``find_ops`` の名前の 3 形は 1/``DESC_STRIDE``、(c) は
  1/``FUNC_STRIDE``。幅は、増える CPU 時間を 60 秒以内に収めるように実測で決めた(設計の始めの値 1/4・1/16 では
  約 160 秒、1/32・1/64 でも約 72 秒かかったので下げた。記録 ``BEFORE_AFTER.md``)。
* 全数の組(``FULLSEYE_DISCOVERY_FULL=1`` の時だけ): 全部の op・全部の関数(12 並列で 1 本約 6.5 分)。

下限(``FLOORS``): 100% の物は件数の一致(見つからない op の一覧を出して落ちる)。それ以外は、全数の組では
直した後の全数の実測の割合から 0.5 ポイント引いた値(小数 1 桁へ切り捨て)。ただし「前」(1.3.0 と土台 ``e53d0b4850``。
記録 ``BEFORE.md`` 2 節)の割合を下回らない。毎回の組は約 39 本の抜き取りなので割合では比べず、同じ抜き取りで
測った「見つからない本数 + 1 本」までを許す(全数で 100% の物は 0 本)。全数の下限と「前」は抜き取りと比べない
(抜き取りの割合は全数の割合と違う。「前を下回らない」は全数の組が確かめる)。
"""
from __future__ import annotations

import collections
import contextlib
import io
import json
import os
import re
import sys
import unicodedata
import warnings
import zlib

import pytest

FULL = os.environ.get("FULLSEYE_DISCOVERY_FULL") == "1"

#: 毎回の組の抜き取りの幅(全数の組では 1)
NAME_STRIDE = 64
DESC_STRIDE = 80
FUNC_STRIDE = 16
#: 既定の呼び方と、説明の段を省いた呼び方の名前の段が同じかを確かめる抜き取りの幅
SAME_STAGE_STRIDE = 128
#: 同梱の索引の op の本数の下限(1.3.1 で 3,853)
MIN_OPS = 3853
#: 索引の外の関数の本数の下限(1.3.1 で 635。op へ移った関数の分だけ減ってよい)
MIN_FUNCTIONS = 600

FORMS = ("plain", "space", "hyphen")
KINDS = ("a1", "b1", "c1")
NAME_ENTRIES = ("cli_name", "list_name", "mcp_search_name")
DESC_ENTRIES = ("cli", "list", "mcp_search", "mcp_find", "search_ops")

#: 入口 → 検索語の種類 → (前の割合 %, 全数の組の下限 %, 毎回の組で許す見つからない本数)。
#: 前 = BEFORE.md 2 節(土台と 1.3.0 で同じ値。``list`` の前は 1.3.0 の ``ops --search`` = ``list_ops(search=)``
#: の既定の行)。全数の下限 = 2026-12-20 の全数の実測(BEFORE_AFTER.md)− 0.5、ただし前以上。どちらも小数 1 桁へ
#: 切り捨て(四捨五入すると、前の 3066/3833 = 79.99% が 80.0 になり、前と同じ結果でも落ちる)。100.0 は件数の一致。
#: 毎回の組 = 同じ日の抜き取り(``DESC_STRIDE``、39 本)で見つからなかった本数 + 1(全数で 100% の物は 0)。
FLOORS = {
    "cli":        {"a1": (100.0, 100.0, 0), "b1": (0.0, 98.6, 1), "c1": (0.0, 83.1, 6)},
    "list":       {"a1": (25.0, 100.0, 0), "b1": (0.0, 98.6, 1), "c1": (0.0, 83.1, 6)},
    "mcp_search": {"a1": (94.2, 97.8, 2), "b1": (0.1, 98.6, 1), "c1": (0.0, 83.1, 6)},
    "mcp_find":   {"a1": (74.6, 87.3, 5), "b1": (97.8, 98.5, 1), "c1": (76.0, 82.9, 7)},
    "search_ops": {"a1": (82.6, 82.6, 8), "b1": (98.5, 98.5, 1), "c1": (79.9, 79.9, 8)},
}
#: MCP ``fullseye_find_ops`` の既定で、名前の 3 形がその op を返す(前 %, 全数の下限 %, 毎回の組で許す本数)。
#: 前 = BEFORE.md 2 節の名前の書き方の表(無作為 500 op で 3 形とも 100%)。
FIND_NAME_FLOORS = {"plain": (100.0, 100.0, 0), "space": (100.0, 100.0, 0), "hyphen": (100.0, 100.0, 0)}


# ---------------------------------------------------------------- 索引と検索語(DISC1 disc1_common.py の写し)
def _data_path(name: str) -> str:
    import fullseye
    return os.path.join(os.path.dirname(fullseye.__file__), "data", name)


def _load(name: str) -> dict:
    with open(_data_path(name), encoding="utf-8") as fh:
        return json.load(fh)


_CODE = re.compile(r"``[^`]*``|`[^`]*`|\*[^*\s]+\*")
EN_STOP = set("""this that with from into over each when which where what than then them they their there these those
such also only very more most much many some have has been being were will would could should shall must may might does
done used using uses use onto upon about above below between both either neither same other another after before while
during without within against along across around because since until unless whether return returns returned given
gives give takes take taken makes make made like just even still per via not and the for are but can its one two three
instead rather here itself""".split())
_JA_RUN = re.compile(r"[一-鿿々〆]{2,}|[ァ-ヴー]{3,}")
_HAS_JA = re.compile(r"[぀-ヿ一-鿿]")


def name_tokens(name: str) -> list[str]:
    return [t for t in name.lower().split("_") if t]


def en_words(text: str) -> list[str]:
    text = _CODE.sub(" ", text or "")
    out, seen = [], set()
    for w in re.findall(r"[a-z]{4,}", text.lower()):
        if w not in EN_STOP and w not in seen:
            seen.add(w)
            out.append(w)
    return out


def ja_terms(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", _CODE.sub(" ", text or ""))
    out, seen = [], set()
    for w in _JA_RUN.findall(text):
        if 2 <= len(w) <= 8 and w not in seen:
            seen.add(w)
            out.append(w)
    return out


class Corpus:
    """同梱の索引から作る、op の名前の列と検索語の表。"""

    def __init__(self) -> None:
        self.names = sorted({row["name"] for row in _load("OP_INDEX.json")["ops"]})
        self.srow: dict = {}
        for r in _load("OP_SEARCH.json")["ops"]:
            self.srow.setdefault(r["n"], r)                   # 同名の行は先頭の行
        self.name_df = collections.Counter()
        self.en_df = collections.Counter()
        self.ja_df = collections.Counter()
        for n in self.names:
            self.name_df.update(set(name_tokens(n)))
            self.en_df.update(set(en_words(self.en_text(n))))
            self.ja_df.update(set(ja_terms(self.ja_text(n))))

    def en_text(self, name: str) -> str:
        """英語の説明: 要約の en。無ければ、原文(ja の欄)が英語で書かれている時のその文。"""
        s = (self.srow.get(name) or {}).get("s") or {}
        en = (s.get("en") or "").strip()
        if en:
            return en
        ja = s.get("ja") or ""
        return "" if _HAS_JA.search(ja) else ja

    def ja_text(self, name: str) -> str:
        """日本語の説明: 日本語の検索層が索引する 1 行(ja_summary)。日本語でなければ要約の ja。"""
        row = self.srow.get(name) or {}
        for txt in (row.get("ja_summary") or "", (row.get("s") or {}).get("ja") or ""):
            if _HAS_JA.search(txt):
                return txt
        return ""

    def queries(self, name: str) -> dict:
        """a1 名前の最も珍しい 1 語 / b1 英語の説明の、名前に無い最も珍しい 2 語 / c1 日本語の最も珍しい 1 語
        (作れない種類は None)。"""
        toks = name_tokens(name)
        cand = ([t for t in toks if len(t) >= 3 and not t.isdigit()] or [t for t in toks if len(t) >= 2]
                or [name.lower()])
        a1 = min(cand, key=lambda t: (self.name_df[t], -len(t)))
        ew = en_words(self.en_text(name))
        ew_desc = [w for w in ew if w not in set(toks)]
        rare = sorted(ew_desc, key=lambda w: (self.en_df[w], ew_desc.index(w)))[:2]
        b1 = " ".join(sorted(rare, key=ew_desc.index)) or None
        jt = ja_terms(self.ja_text(name))
        rj = sorted(jt, key=lambda w: (self.ja_df[w], jt.index(w)))
        c1 = rj[0] if rj else None
        return {"a1": a1, "b1": b1, "c1": c1}


def name_forms(name: str) -> dict:
    return {"plain": name, "space": name.replace("_", " "), "hyphen": name.replace("_", "-")}


def stride(seq: list, step: int, *, full: bool | None = None) -> list:
    """抜き取り(全数の組では全部)。名前の CRC-32 で選ぶので、op を 1 本足しても他の op の当落は変わらない
    (名前順の等間隔だと、1 本足すと後ろの抜き取りが全部ずれる)。"""
    full = FULL if full is None else full
    if full or step <= 1:
        return list(seq)
    return [n for n in seq if zlib.crc32(n.encode("utf-8")) % step == 0]


# ---------------------------------------------------------------- 入口を実際に呼ぶ
def _cli(args: list) -> str | None:
    import imgevolve
    argv, out = sys.argv, io.StringIO()
    sys.argv = ["imgevolve.py", "ops"] + list(args)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = imgevolve.main()
    except SystemExit as exc:                                  # 引数違反(2)など
        rc = exc.code
    finally:
        sys.argv = argv
    return out.getvalue() if rc in (0, None) else None


def _cli_ops(text: str | None, known: frozenset) -> list[str]:
    if text is None:
        return []
    return [h for h in (line.split(" ", 1)[0].strip() for line in text.splitlines()) if h in known]


_FN_LINE = re.compile(r"^(\S+)\s+function\s+fullseye\.")


def _cli_functions(text: str | None) -> list[str]:
    out = []
    for line in (text or "").splitlines():
        m = _FN_LINE.match(line)
        if m:
            out.append(m.group(1))
    return out


_CAT: dict = {}


def _tool(name: str, args: dict) -> dict:
    from fullseye.mcp import server as M
    from fullseye.mcp.catalog import Catalog
    if "cat" not in _CAT:
        _CAT["cat"] = Catalog.load()
    r = M.call_tool(name, args, _CAT["cat"])
    assert not r.get("isError"), (name, args, r)
    return r.get("structuredContent") or {}


def _found(rows) -> list[str]:
    out = []
    for row in rows or ():
        out.append(row["name"])
        out.extend(row.get("same_as") or ())
    return out


@contextlib.contextmanager
def no_description_stage():
    """MCP ``search_ops`` の説明の段だけを空にする(ハンドラの他の部分はそのまま通す)。"""
    from fullseye import opdiscover as od
    real = od.description_stage

    def _empty(*_a, **_k):
        return {"ops": [], "total": 0, "returned": 0, "truncated": False, "error": None, "ran": False}
    od.description_stage = _empty
    try:
        yield
    finally:
        od.description_stage = real


def found_by(entry: str, query: str, known: frozenset) -> list[str]:
    """入口 1 つ・問い 1 つ → 見つかった op 名の列。"""
    import fullseye
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if entry == "cli_name":
            return _cli_ops(_cli(["--search", query, "--name-only"]), known)
        if entry == "cli":
            return _cli_ops(_cli(["--search", query]), known)
        if entry == "list_name":
            return [r["name"] for r in fullseye.list_ops(search=query, search_in="name")]
        if entry == "list":
            return [r["name"] for r in fullseye.list_ops(search=query)]
        if entry == "mcp_search_name":
            with no_description_stage():
                return [r["name"] for r in _tool("fullseye_search_ops", {"query": query}).get("ops") or ()]
        if entry == "mcp_search":
            sc = _tool("fullseye_search_ops", {"query": query})
            desc = (sc.get("description_matches") or {}).get("ops") or ()
            return [r["name"] for r in sc.get("ops") or ()] + [r["name"] for r in desc]
        if entry == "mcp_find":
            return _found(_tool("fullseye_find_ops", {"query": query}).get("ops"))
        if entry == "search_ops":
            return _found(fullseye.search_ops(query)["ops"])
    raise KeyError(entry)


# ---------------------------------------------------------------- 測る(試験と、記録を作る台本の両方が呼ぶ)
def measure_names(names: list, entries=NAME_ENTRIES) -> dict:
    """(a) → ``{entry: {form: {"n", "hit", "miss": [名前]}}}``。"""
    from fullseye import opdiscover as od
    known = od.index_names()
    out = {e: {f: {"n": 0, "hit": 0, "miss": []} for f in FORMS} for e in entries}
    for name in names:
        for form, q in name_forms(name).items():
            for e in entries:
                cell = out[e][form]
                cell["n"] += 1
                if name in found_by(e, q, known):
                    cell["hit"] += 1
                else:
                    cell["miss"].append(name)
    return out


def measure_descriptions(corpus: Corpus, names: list, entries=DESC_ENTRIES) -> dict:
    """(b) → ``{entry: {kind: {"n", "hit", "miss": [[名前, 問い]]}}}``(作れない検索語は数えない)。"""
    from fullseye import opdiscover as od
    known = od.index_names()
    out = {e: {k: {"n": 0, "hit": 0, "miss": []} for k in KINDS} for e in entries}
    for name in names:
        qs = corpus.queries(name)
        for kind in KINDS:
            q = qs[kind]
            if q is None:
                continue
            for e in entries:
                cell = out[e][kind]
                cell["n"] += 1
                if name in found_by(e, q, known):
                    cell["hit"] += 1
                else:
                    cell["miss"].append([name, q])
    return out


def measure_functions(functions: list) -> dict:
    """(c) → ``{"n", "hit", "miss": [名前]}``。CLI ``ops --search <関数名>`` の関数の段に出るか。"""
    out = {"n": 0, "hit": 0, "miss": []}
    for fn in functions:
        out["n"] += 1
        if fn in _cli_functions(_cli(["--search", fn])):
            out["hit"] += 1
        else:
            out["miss"].append(fn)
    return out


def pct(cell: dict) -> float:
    return 100.0 * cell["hit"] / cell["n"] if cell["n"] else 100.0


def check_cell(label: tuple, cell: dict, table: dict, entry: str, kind: str, full: bool) -> None:
    """全数の組は割合と下限(100.0 は件数の一致)、毎回の組は見つからない本数と許す本数で比べる。"""
    before, full_floor, sample_miss = table[entry][kind]
    missed = cell["n"] - cell["hit"]
    if not full:
        assert missed <= sample_miss, (label, missed, sample_miss, cell["miss"][:20])
    elif full_floor >= 100.0:
        assert missed == 0, (label, missed, cell["miss"][:20])
    else:
        assert pct(cell) >= full_floor, (label, round(pct(cell), 2), full_floor, cell["miss"][:20])


# ---------------------------------------------------------------- 試験
@pytest.fixture(scope="module")
def corpus():
    os.environ.setdefault("FULLSEYE_NO_SHORTCUTS", "1")
    c = Corpus()
    assert len(c.names) >= MIN_OPS, len(c.names)
    return c


def test_op_count_matches_index(corpus):
    from fullseye import opdiscover as od
    assert len(corpus.names) >= MIN_OPS
    assert od.op_count() == len(corpus.names)


@pytest.mark.parametrize("entry", NAME_ENTRIES)
def test_every_name_form_finds_the_op(corpus, entry):
    """(a) 名前そのまま・空白・ハイフンで、名前の入口がその op を返す(100%。件数の一致)。"""
    names = stride(corpus.names, NAME_STRIDE)
    assert len(names) >= MIN_OPS // NAME_STRIDE // 2, len(names)
    res = measure_names(names, (entry,))[entry]
    for form in FORMS:
        cell = res[form]
        assert cell["n"] == len(names)
        assert cell["hit"] == cell["n"], (entry, form, cell["n"] - cell["hit"], cell["miss"][:20])


def test_name_stage_is_the_same_with_and_without_the_description_stage(corpus):
    """MCP ``search_ops`` の既定の呼び方の名前の段(``ops``)は、説明の段を省いた呼び方の ``ops`` と同じ。"""
    names = stride(corpus.names, SAME_STAGE_STRIDE, full=False)
    assert names
    for name in names:
        for q in name_forms(name).values():
            full = [r["name"] for r in _tool("fullseye_search_ops", {"query": q}).get("ops") or ()]
            with no_description_stage():
                bare = [r["name"] for r in _tool("fullseye_search_ops", {"query": q}).get("ops") or ()]
            assert full == bare, (q, full, bare)


@pytest.mark.parametrize("entry", DESC_ENTRIES)
def test_words_find_the_op_at_least_the_floor(corpus, entry):
    """(b) 名前の珍しい 1 語・英語の説明の語・日本語の語で見つかる割合が、入口ごとの下限以上。"""
    names = stride(corpus.names, DESC_STRIDE)
    assert len(names) >= MIN_OPS // DESC_STRIDE // 2, len(names)
    res = measure_descriptions(corpus, names, (entry,))[entry]
    for kind in KINDS:
        cell = res[kind]
        assert cell["n"] >= len(names) // 2, (entry, kind, cell["n"])
        check_cell((entry, kind), cell, FLOORS, entry, kind, FULL)


def test_find_ops_default_finds_every_name_form(corpus):
    """MCP ``fullseye_find_ops`` の既定(説明の検索)でも、名前の 3 形がその op を返す。"""
    names = stride(corpus.names, DESC_STRIDE)
    res = measure_names(names, ("mcp_find",))["mcp_find"]
    for form in FORMS:
        assert res[form]["n"] == len(names)
        check_cell(("mcp_find", form), res[form], {"f": FIND_NAME_FLOORS}, "f", form, FULL)


def test_floors_are_not_below_before():
    """全数の組の下限は「前」を下回らない。表の値は 0〜100。"""
    for table in (FLOORS, {"mcp_find_names": FIND_NAME_FLOORS}):
        for entry, kinds in table.items():
            for kind, (before, full_floor, sample_miss) in kinds.items():
                assert 0.0 <= before <= full_floor <= 100.0, (entry, kind, before, full_floor)
                assert isinstance(sample_miss, int) and sample_miss >= 0, (entry, kind)
                assert full_floor < 100.0 or sample_miss == 0, (entry, kind)


def test_sampling_is_stable_and_large_enough(corpus):
    """抜き取りは名前の CRC-32 で決まる(op を 1 本足しても他の op の当落は変わらない)。全数の組では全部。"""
    names = corpus.names
    picked = stride(names, DESC_STRIDE, full=False)
    assert len(picked) >= len(names) // DESC_STRIDE // 2
    extra = sorted(names + ["zz_find1_probe_op"])
    assert [n for n in stride(extra, DESC_STRIDE, full=False) if n != "zz_find1_probe_op"] == picked
    assert stride(names, DESC_STRIDE, full=True) == list(names)


def test_every_facade_function_is_found_by_name(corpus):
    """(c) 索引の外の関数の件数が下限以上で、CLI ``ops --search <関数名>`` の関数の段に、その関数が出る。"""
    from fullseye import opdiscover as od
    fns = sorted(f["name"] for f in od.facade_functions())
    assert len(fns) >= MIN_FUNCTIONS, len(fns)
    assert not set(fns) & set(corpus.names)
    picked = stride(fns, FUNC_STRIDE)
    assert len(picked) >= len(fns) // FUNC_STRIDE // 2
    res = measure_functions(picked)
    assert res["n"] == len(picked)
    assert res["hit"] == res["n"], res["miss"][:20]
