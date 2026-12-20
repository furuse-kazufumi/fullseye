# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Find an op by its name, however the name is written -> the one core the name entries share.

op を名前で探す核。CLI ``fullseye ops --search``・``fullseye.list_ops(search=...)``・
MCP ``fullseye_search_ops`` の 3 つの入口が、ここの同じ関数を呼ぶ。

なぜ核を 1 つにするか(FIND1、2026-12-20)
----------------------------------------
3 つの入口は、名前の照合の式がそれぞれ違っていた。

* CLI と ``list_ops``: 畳んだ問い全体が「名前 HALCON 名 分類」の部分文字列。
  ``"telecentric lens"`` は 0 件(``telecentric_lens`` は在るのに。REVIEW 131 の A-6)。
* MCP: 空白とコンマで割った語が全部「名前 HALCON 名 分類 次元 層」の部分文字列。
  空白で書いた名前は語の AND で多数に当たり、既定の 20 行から落ちていた(3,851/3,853)。

どの入口も ``gauss filter``・``gauss-filter``・``GaussFilter``・``gaussfilter``・``fill holes``
のような書き方を、名前の書き方の違いとして扱えなかった。

この核の約束
------------
* **今の規則で当たる op は、今と同じに当たる。** 入口ごとの今の式は、そのまま関数にして
  ``legacy`` として渡す(:func:`legacy_substring`・:func:`legacy_mcp`)。新しい照合は、
  今の規則で当たらなかった op を**足すだけ**で、今の当たりを消さない。
* **新しい照合は名前と HALCON 名にだけ当てる**(分類・次元・層には当てない)。
* 語の区切りの規則(:func:`query_words`)は**名前の照合だけ**に使う。``api._fold`` と同じ
  畳み方は濁点・半濁点も落とす(``バーコード`` → ``ハーコート``)ので、説明の検索へは渡さない。

説明の段・関数の段・0 件の 1 行(FIND1 M2)
------------------------------------------
* 名前の段の後ろに、説明で当たる op(:func:`description_stage`、``search_ops`` の順位のまま)と、
  索引の外の「``import fullseye`` で呼べる関数」(:func:`function_stage`)を、区別できる形で足す。
  :func:`discover` が 3 つの段をまとめる。
* 説明の段へ渡す問いは :func:`desc_query`(ラテン文字のアクセントだけを落とす。仮名の濁点は触らない)。
* どの段にも当たらない時は :func:`zero_hint` の 1 行(効いている絞り込みを書き、「無い」とは言わない)。
  説明の検索が走らなかった時は、その理由を言い、「説明で 0 件」とは言わない。

標準ライブラリだけで書く(``fullseye`` の import の重さを増やさない。``fullseye`` と ``opsearch`` は関数の中で
遅延 import する)。
"""
from __future__ import annotations

import functools
import inspect
import json
import os
import re
import unicodedata
from typing import Any, Callable, Iterable, NamedTuple, Optional

__all__ = [
    "MATCH_KINDS", "NameQuery", "NameHit", "fold", "query_words", "word_forms", "name_match",
    "name_stage", "legacy_substring", "legacy_mcp", "mcp_haystack", "op_count", "index_names", "is_facade_function",
    # M2: the description stage, the function stage and the zero-hit line / 説明の段・関数の段・0 件の 1 行
    "Text", "HOW_TO_FIND", "DESC_LIMIT", "FUNCTION_LIMIT", "FUNCTION_NOTE", "NoOpMatchWarning", "desc_query",
    "zero_hint", "description_stage", "facade_functions", "function_stage", "discover",
]

#: ``name_match`` の返りの値(優先の順)。
#: ``exact``  = 語を ``_`` でつないだ物が名前そのもの(``gauss filter`` → ``gauss_filter``)。
#: ``legacy`` = その入口の今の規則で当たる。
#: ``words``  = 全部の語が、元の形か単数形で、名前か HALCON 名の部分文字列。
#: ``joined`` = 区切りを全部除いた 1 語が、``_`` を除いた名前の部分文字列(6 字未満は名前全体と一致する時だけ)。
MATCH_KINDS = ("exact", "legacy", "words", "joined")

#: 語の区切り(名前の照合だけ)。空白と ``_ - . / , : ( )``。
_SEPARATORS = re.compile(r"[\s_\-./,:()]+")

#: ``joined`` の照合で、問いが名前全体と一致しなくても部分文字列で当ててよい最小の長さ。
#: 短い詰めた語(``edge``・``mean``)を部分文字列で当てると、名前の段が数百行になる。
JOINED_MIN_LEN = 6

#: 単数形を作らない語(英語の単語として s で終わる物)。``ss``・``us``・``is`` で終わる語は表に無くても割らない。
_NO_SINGULAR = frozenset({
    "alias", "atlas", "bias", "bonus", "canvas", "census", "chaos", "gas", "lens", "minus", "news",
    "plus", "series", "species", "thus", "always", "perhaps", "whereas", "towards", "afterwards",
})


def fold(text: Any) -> str:
    """大小とアクセントを畳む(``api._fold`` と同じ規則: NFKD → 結合文字を落とす → casefold)。

    ``api`` を import せずに同じ値を出すため、式をここに写してある。同じであることは
    ``tests/test_opdiscover_words_2026_12_20.py`` が見本の文字列で確かめる。
    """
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(text))
                   if not unicodedata.combining(ch)).casefold()


def _split_camel(text: str) -> str:
    """CamelCase の境目に空白を入れる(小文字化の前に行う)。

    境目は「小文字 → 大文字」と「大文字の連なりの最後の 1 字 → 小文字」の 2 つ
    (``GaussFilter`` → ``Gauss Filter``、``HTTPServer`` → ``HTTP Server``)。
    数字の前後では割らない(``Gauss3D`` は 1 語。``joined`` の照合が ``gauss_3d`` へ届く)。
    全部が大文字の語(``ÖTSU``)は割らない。
    """
    out = []
    n = len(text)
    for i, ch in enumerate(text):
        if i and ch.isupper():
            prev = text[i - 1]
            nxt = text[i + 1] if i + 1 < n else ""
            if prev.islower() or (prev.isupper() and nxt.islower()):
                out.append(" ")
        out.append(ch)
    return "".join(out)


def query_words(text: Any) -> list[str]:
    """名前の照合に使う語の列。NFKC → CamelCase の境目で割る → :func:`fold` → 区切りで割る。

    >>> query_words("  Gauss-Filter ")
    ['gauss', 'filter']
    >>> query_words("ÖTSU")
    ['otsu']
    """
    if text is None:
        return []
    s = unicodedata.normalize("NFKC", str(text)).strip()
    s = fold(_split_camel(s))
    return [w for w in _SEPARATORS.split(s) if w]


def word_forms(word: str) -> tuple[str, ...]:
    """ラテン文字の語の、元の形と単数形(元の形が先頭)。

    ``holes`` → ``hole``、``boxes`` → ``box``、``patches`` → ``patch``、``filters`` → ``filter``、
    ``ies`` → ``y``。``ses`` で終わる語は 2 つの形(``lenses`` → ``lense``・``lens``)。
    ``ss``・``us``・``is`` で終わる語、例外の表の語(``lens``・``series`` など)、4 字未満の語、
    ラテン文字だけでできていない語は割らない。
    """
    w = word
    if len(w) < 4 or not (w.isascii() and w.isalpha()) or w in _NO_SINGULAR:
        return (w,)
    if w.endswith(("ss", "us", "is")):
        return (w,)
    if w.endswith("ies") and len(w) > 4:
        return (w, w[:-3] + "y")
    if w.endswith(("sses", "shes", "ches", "xes", "zes")):
        return (w, w[:-2])
    if w.endswith("ses"):
        return (w, w[:-1], w[:-2])
    if w.endswith("s"):
        return (w, w[:-1])
    return (w,)


class NameQuery:
    """1 つの問いを 1 回だけ解いた物(全部の行に同じ問いを当てる時に使う)。"""

    __slots__ = ("text", "words", "forms", "exact", "joined")

    def __init__(self, text: Any) -> None:
        self.text = "" if text is None else str(text)
        self.words: list[str] = query_words(self.text)
        self.forms: list[tuple[str, ...]] = [word_forms(w) for w in self.words]
        self.exact: str = "_".join(self.words)
        self.joined: str = "".join(self.words)

    def __bool__(self) -> bool:                       # 語が 1 つも無い問い(空・空白・区切りだけ)は偽
        return bool(self.words)

    def match(self, name: str, halcon: Optional[str] = "", *, legacy: bool) -> Optional[str]:
        """:func:`name_match` と同じ(問いを解き直さない)。"""
        if not self.words:
            return "legacy" if legacy else None
        name_f = _fold_cached(name or "")
        if name_f == self.exact:
            return "exact"
        if legacy:
            return "legacy"
        halcon_f = _fold_cached(halcon or "")
        if all(any(f in name_f or (halcon_f and f in halcon_f) for f in forms) for forms in self.forms):
            return "words"
        bare = name_f.replace("_", "")
        if self.joined and (self.joined == bare or (len(self.joined) >= JOINED_MIN_LEN and self.joined in bare)):
            return "joined"
        return None


@functools.lru_cache(maxsize=16384)
def _fold_cached(text: str) -> str:
    return fold(text)


def name_match(query: Any, name: str, halcon: Optional[str] = "", *, legacy: bool) -> Optional[str]:
    """名前 1 つと問い 1 つ → ``"exact"``・``"legacy"``・``"words"``・``"joined"``・``None``。

    *legacy* はその入口の今の規則の式の値(真なら、新しい照合が当たらなくても ``"legacy"``)。
    語が 1 つも無い問い(空・空白だけ)は今の規則だけで決める。新しい照合(``exact``・``words``・
    ``joined``)は名前と HALCON 名にだけ当て、分類・次元・層には当てない。
    """
    return NameQuery(query).match(name, halcon, legacy=legacy)


class NameHit(NamedTuple):
    """名前の段の 1 行。``legacy`` は今の規則でも当たるか(並べ方を入口が決めるのに使う)。"""
    row: Any
    match: str
    legacy: bool


def name_stage(query: Any, rows: Iterable[Any], *, legacy: Callable[[Any], bool],
               fields: Optional[Callable[[Any], tuple]] = None,
               keep: Optional[Callable[[Any], bool]] = None) -> list[NameHit]:
    """名前の段: *rows* のうち問いに当たる行を、入力の順のまま返す。

    *legacy(row)* はその入口の今の規則。*fields(row)* は ``(名前, HALCON 名)``(省略時は
    ``row["name"]``・``row["halcon"]``)。*keep(row)* は入口の絞り込み(型・層など)で、
    今の規則の当たりにも新しい当たりにも同じく当てる。並べ方は入口が決める(CLI と ``list_ops`` は
    今の当たりを今の並びで先に、MCP は ``exact`` を先頭へ)。
    """
    q = NameQuery(query)
    get = fields or (lambda r: (r["name"], r.get("halcon")))
    out: list[NameHit] = []
    for row in rows:
        if keep is not None and not keep(row):
            continue
        was = bool(legacy(row))
        name, halcon = get(row)
        kind = q.match(name, halcon, legacy=was)
        if kind is not None:
            out.append(NameHit(row, kind, was))
    return out


# ---------------------------------------------------------------- 入口ごとの今の規則(式はそのまま写す)
@functools.lru_cache(maxsize=16384)
def _substring_haystack(name: str, halcon: str, category: str) -> str:
    return fold(name + " " + halcon + " " + category)


def legacy_substring(query: Any) -> Callable[[dict], bool]:
    """CLI ``ops --search`` と ``list_ops(search=)`` の今の規則(1.3.1 まで)。

    畳んだ問い全体(前後の空白も切らない)が、畳んだ「名前 HALCON 名 分類」の部分文字列。
    空の問いは全部に当たる。干し草を畳んだ値は覚える(行ごとに毎回畳み直していた。照合の値は同じ)。
    """
    kw = fold(query or "")

    def hit(row: dict) -> bool:
        if not kw:
            return True
        return kw in _substring_haystack(row["name"], row.get("halcon") or "", row.get("category") or "")
    return hit


def mcp_haystack(name: str, halcon: Optional[str], category: Optional[str], dim: Optional[str],
                 tier: Optional[str]) -> str:
    """MCP ``Catalog.search`` の干し草(今の式: 空でない欄を空白でつないで小文字に)。"""
    return " ".join(x for x in (name, halcon, category, dim, tier) if x).lower()


def legacy_mcp(query: Any) -> Callable[[str], bool]:
    """MCP ``fullseye_search_ops`` の今の規則: 空白とコンマで割った語が全部、干し草の部分文字列。

    返る関数は :func:`mcp_haystack` の値を受ける。語が無い問いは全部に当たる。
    """
    q = ("" if query is None else str(query)).strip().lower()
    toks = [t for t in re.split(r"[\s,]+", q) if t]

    def hit(hay: str) -> bool:
        return not toks or all(t in hay for t in toks)
    return hit


# ---------------------------------------------------------------- op の本数・関数の判定
def _index_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "OP_INDEX.json")


@functools.lru_cache(maxsize=4)
def _index_names(path: str, mtime_ns: int, size: int) -> frozenset:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    rows = data.get("ops") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ValueError("%s: no 'ops' list" % os.path.basename(path))
    return frozenset(row["name"] for row in rows if isinstance(row, dict) and row.get("name"))


def index_names() -> frozenset:
    """同梱の ``OP_INDEX.json`` の op 名の集合(:func:`op_count` と関数の段が使う)。"""
    path = _index_path()
    st = os.stat(path)
    return _index_names(path, st.st_mtime_ns, st.st_size)


def op_count() -> int:
    """同梱の ``OP_INDEX.json`` の op 名の数(手で書いた数を置かない)。

    ファイルが無い・壊れている時は例外をそのまま上げる(手で書いた数へ落とさない)。
    """
    return len(index_names())


def is_facade_function(obj: Any) -> bool:
    """``import fullseye`` で呼べる「関数」か(生の関数・builtin・``functools.partial`` など)。

    クラスとモジュールは型・器であって op ではない(2026-09-20 GenSpark 第 41 報 N141)。
    ``fullseye.mcp.catalog.Catalog.load`` の facade の層は、この関数で判定する。
    """
    return callable(obj) and not inspect.isclass(obj) and not inspect.ismodule(obj)


# ================================================================ 説明の段・関数の段・0 件の 1 行(FIND1 M2)
class Text(NamedTuple):
    """英日の組(G1 の ``fullseye.first_run.Text`` と同じ欄と ``in_lang``)。

    G1(``feat/first-run-guide``)がまだ土台に無いので、同じ形の小さな型をここに置く。合流の時は
    ``from fullseye.first_run import Text`` に差し替えるだけでよい。
    """
    en: str
    ja: str

    def in_lang(self, lang: Optional[str]) -> str:
        return self.ja if lang == "ja" else self.en


#: 探し方の説明の唯一の元(設計 5.9 節)。入口ごとに文を書き写さない。
#: M2 は 4 項目目「0 件の時に次に試す事」(``"zero"``)だけを置く。1〜3 項目目と ``how_to_find`` は M4 が足す。
HOW_TO_FIND: dict = {
    "zero": Text(
        "Zero hits does not mean the op is absent: reword the query or put it in English, search for part of "
        "the name, try another entry (fullseye ops --search, fullseye.search_ops, MCP fullseye_find_ops), "
        "or raise the limit.",
        "0 件は op が無いという意味ではない。言い換える・英語にする・名前の一部で探す・別の入口"
        "(fullseye ops --search、fullseye.search_ops、MCP fullseye_find_ops)を使う・limit を上げる。"),
}

#: 説明の段の既定の行数(CLI ``--limit``・``list_ops``・MCP ``search_ops`` の ``description_matches``)。
DESC_LIMIT = 10
#: 説明の段で ``search_ops`` から引く行の上限。名前の段の行と絞り込みで落ちる分を見込んで多めに引く。
DESC_POOL_MAX = 110
#: 関数の段の既定の行数。
FUNCTION_LIMIT = 5
#: 関数の段の行に必ず付ける印(op ではない・パイプラインに置けない・``fullseye.<名前>(...)`` で呼ぶ)。
FUNCTION_NOTE = "not an op: call it as fullseye.<name>(...); it does not go in a pipeline"


class NoOpMatchWarning(UserWarning):
    """``fullseye.list_ops(search=...)`` が 1 行も返さない時の警告(0 件は「無い」ではない)。

    止め方: ``warnings.filterwarnings("ignore", category=fullseye.opdiscover.NoOpMatchWarning)``。
    ``fullseye.__all__`` には入れない(``fullseye.opdiscover`` から取る)。
    """


def _is_latin(ch: str) -> bool:
    return unicodedata.name(ch, "").startswith("LATIN")


def desc_query(text: Any) -> str:
    """説明の段(``search_ops``)へ渡す問い。前後の空白を切り、**ラテン文字の結合文字だけ**を落とす。

    ``ötsu`` → ``otsu``、``ÖTSU`` → ``OTSU``。仮名・漢字・濁点・半濁点は触らない(``バーコード`` のまま。
    ``api._fold`` は濁点も落とすので、説明の段へは渡さない)。大小は ``search_ops`` に任せる。
    """
    if text is None:
        return ""
    out: list[str] = []
    base_latin = False
    for ch in unicodedata.normalize("NFD", str(text).strip()):
        if unicodedata.combining(ch):
            if base_latin:
                continue
        else:
            base_latin = _is_latin(ch)
        out.append(ch)
    return unicodedata.normalize("NFC", "".join(out))


def _quote(query: Any) -> str:
    return json.dumps("" if query is None else str(query).strip(), ensure_ascii=False)


def zero_hint(query: Any, surface: str, *, filters: Iterable[str] = (), name_only: bool = False,
              description_error: Optional[str] = None, near: Iterable[str] = (), lang: Optional[str] = None) -> str:
    """0 件の時の 1 行(CLI・MCP・Python が同じ関数を呼ぶ)。

    効いている絞り込み(*filters*、入口の書き方のまま)を必ず書き、全 op について「無い」とは言わない。
    *name_only* は説明の検索をしなかった時、*description_error* は説明の検索が走らなかった時(その理由)。
    どちらの時も「説明で 0 件」とは書かない。後半は ``HOW_TO_FIND["zero"]``。*lang* が ``"en"``・``"ja"`` なら
    その言語だけ、``None`` なら英語と日本語を `` / `` でつなぐ。*surface* は ``"cli"``・``"mcp"``・``"python"``。
    """
    if surface not in ("cli", "mcp", "python"):
        raise ValueError("zero_hint: surface must be cli, mcp or python, got %r" % (surface,))
    filters = [str(f) for f in filters if f]
    q = _quote(query)
    zero = HOW_TO_FIND["zero"]
    near = [str(n) for n in near if n]
    if not str(query or "").strip():
        en = "no op matched the filters %s. %s" % (", ".join(filters) or "(none)", zero.en)
        ja = "絞り込み %s に当たる op は無かった。%s" % ("、".join(filters) or "(なし)", zero.ja)
    elif description_error:
        en = "no op name matched %s%s; the description search did not run (%s). %s" % (
            q, (" with " + ", ".join(filters)) if filters else "", description_error, zero.en)
        ja = "%s に当たる op の名前は無かった%s。説明の検索は走らなかった(%s)。%s" % (
            q, ("(絞り込み " + "、".join(filters) + ")") if filters else "", description_error, zero.ja)
    elif name_only:
        en = "no op name matched %s%s (descriptions were not searched). %s" % (
            q, (" with " + ", ".join(filters)) if filters else "", zero.en)
        ja = "%s に当たる op の名前は無かった%s(説明は探していない)。%s" % (
            q, ("(絞り込み " + "、".join(filters) + ")") if filters else "", zero.ja)
    else:
        en = "no op name or description matched %s%s. %s" % (
            q, (" with " + ", ".join(filters)) if filters else "", zero.en)
        ja = "%s に当たる op の名前・説明は無かった%s。%s" % (
            q, ("(絞り込み " + "、".join(filters) + ")") if filters else "", zero.ja)
    if near:
        en += " Near names: %s." % ", ".join(near)
        ja += "近い名前: %s。" % "、".join(near)
    if lang == "en":
        return en
    if lang == "ja":
        return ja
    return en + " / " + ja


def description_stage(query: Any, *, exclude: Iterable[str] = (), keep: Optional[Callable[[dict], bool]] = None,
                      limit: int = DESC_LIMIT, raise_errors: bool = False) -> dict:
    """説明の段: ``search_ops(desc_query(query))`` の順位のまま、*exclude* の名前(名前の段の行)を除き、
    *keep(row)* を通った上から *limit* 行。

    返り: ``{"ops", "total", "returned", "truncated", "error", "ran"}``。``ops`` の行は ``search_ops`` の行
    (``name``・``summary``・``score`` など)。``total`` は索引で問いの語が 1 つでも当たった行の数(名前の段の
    行と絞り込みで落ちる行を除く前。``search_ops`` の ``total``)。``truncated`` は返した後ろに続きがあり得るか。
    空の問いでは走らない(``ran`` が偽、``error`` は None)。``search_ops`` が例外を出した時は、
    *raise_errors* が真ならそのまま上げ、偽なら ``ops`` を空・``ran`` を偽にして ``error`` に理由を入れる
    (「説明で 0 件」と区別できるように)。
    """
    if not (isinstance(limit, int) and not isinstance(limit, bool) and limit >= 1):
        raise ValueError("description_stage: limit must be a positive int, got %r" % (limit,))
    q = desc_query(query)
    empty = {"ops": [], "total": 0, "returned": 0, "truncated": False, "error": None, "ran": False}
    if not q:
        return empty
    excl = set(exclude)
    # Pull more when a filter may drop rows (a tier or a sort): the top rows may all be in another tier.
    # / 絞り込みがある時は上限まで引く(上位の行が全部、別の層のこともある)。
    pool = max(limit, DESC_POOL_MAX if keep is not None else min(DESC_POOL_MAX, limit * 4 + len(excl)))
    try:
        from fullseye import opsearch as _opsearch
        res = _opsearch.search_ops(q, pool, _rescue=False)
    except Exception as exc:  # noqa: BLE001 - reported, not hidden: the caller says "did not run" / 黙らずに理由を返す
        if raise_errors:
            raise
        return dict(empty, error="%s: %s" % (type(exc).__name__, exc))
    got = list(res.get("ops") or ())
    kept = [row for row in got if row.get("name") not in excl and (keep is None or keep(row))]
    ops = kept[:limit]
    more_in_index = len(got) >= pool and int(res.get("total") or 0) > len(got)
    return {"ops": ops, "total": int(res.get("total") or 0), "returned": len(ops),
            "truncated": len(kept) > limit or more_in_index, "error": None, "ran": True}


# ---------------------------------------------------------------- 索引の外の関数(関数の段)
@functools.lru_cache(maxsize=1)
def _facade_function_table() -> tuple:
    import fullseye                                   # 遅延 import(この核は標準ライブラリだけで import できる)
    in_index = index_names()
    out = []
    for n in getattr(fullseye, "__all__", ()):
        if n in in_index:
            continue
        obj = getattr(fullseye, n, None)
        if not is_facade_function(obj):
            continue
        doc = (inspect.getdoc(obj) or "").strip().splitlines()
        out.append((n, doc[0].strip() if doc else ""))
    return tuple(sorted(set(out)))


def _function_row(name: str, doc: str) -> dict:
    return {"name": name, "doc": doc, "call": "fullseye.%s(...)" % name, "kind": "function",
            "executable": False, "note": FUNCTION_NOTE}


def facade_functions() -> list:
    """索引(``OP_INDEX.json``)の外の「``import fullseye`` で呼べる関数」の一覧(1.3.1 で 635 個)。

    1 件は ``{"name", "doc"(docstring の 1 行目), "call", "kind": "function", "executable": False, "note"}``。
    op ではない(パイプラインに置けない)ので op の本数には数えない。選り分けはしない(``apply`` のような物も入る)。
    """
    return [_function_row(n, d) for n, d in _facade_function_table()]


def function_stage(query: Any, *, limit: int = FUNCTION_LIMIT) -> dict:
    """関数の段: 名前(:class:`NameQuery` の照合と、畳んだ問いの部分文字列)か docstring の 1 行目の語で当たる関数。

    並び: 名前そのもの → 名前で当たる → docstring だけで当たる(それぞれ名前の順)。返り:
    ``{"total", "returned", "truncated", "functions"}``。行には ``match``(``exact``・``legacy``・``words``・
    ``joined``・``doc``)が付く。
    """
    q = NameQuery(query)
    if not q:
        return {"total": 0, "returned": 0, "truncated": False, "functions": []}
    whole = fold(str(query).strip())
    hits = []
    for name, doc in _facade_function_table():
        kind = q.match(name, "", legacy=bool(whole) and whole in _fold_cached(name))
        if kind is not None:
            hits.append((0 if kind == "exact" else 1, name, doc, kind))
            continue
        doc_f = _fold_cached(doc)
        if doc_f and all(any(f in doc_f for f in forms) for forms in q.forms):
            hits.append((2, name, doc, "doc"))
    hits.sort(key=lambda t: (t[0], t[1]))
    rows = [dict(_function_row(n, d), match=kind) for _, n, d, kind in hits[:limit]]
    return {"total": len(hits), "returned": len(rows), "truncated": len(hits) > len(rows), "functions": rows}


# ---------------------------------------------------------------- 3 つの段をまとめる
def discover(query: Any, rows: Iterable[Any], *, legacy: Callable[[Any], bool],
             fields: Optional[Callable[[Any], tuple]] = None, keep: Optional[Callable[[Any], bool]] = None,
             limit: int = DESC_LIMIT, name_only: bool = False, filters: Iterable[str] = (),
             surface: str = "python", lang: Optional[str] = None, function_limit: int = FUNCTION_LIMIT) -> dict:
    """名前の段 → 説明の段 → 関数の段をまとめる(CLI ``ops --search`` と ``list_ops(search=)`` が呼ぶ)。

    返り: ``name_matches``(:func:`name_stage` の :class:`NameHit` の列。入力の順のまま。並べ方は入口が決める)、
    ``description_matches``(``{"ops": [{"row", "summary", "score"}], "total", "returned", "truncated"}``。
    *name_only* か空の問いなら ``None``)、``description_error``、``functions``(:func:`function_stage` の返り、
    同じ条件で ``None``)、``n_ops``(:func:`op_count`)、``hint``(どの段も 0 件の時の :func:`zero_hint`)。

    説明の段の行は *rows* の行に名前で引き当て(引き当てられない行は出さない)、*keep* を名前の段と同じく当てる
    (型の絞り込みは ``search_ops`` に渡さず、ここで後から当てる)。*surface* が ``"python"`` の時は、説明の
    検索の例外をそのまま上げる(6 節)。CLI と MCP は理由を ``description_error`` に入れる。
    """
    rows = list(rows)
    filters = [str(f) for f in filters if f]
    get = fields or (lambda r: (r["name"], r.get("halcon")))
    names = name_stage(query, rows, legacy=legacy, fields=fields, keep=keep)
    text = "" if query is None else str(query)
    run_more = bool(text.strip()) and not name_only
    desc = None
    error = None
    functions = None
    if run_more:
        by_name: dict = {}
        for r in rows:
            by_name.setdefault(get(r)[0], r)
        taken = {get(h.row)[0] for h in names}

        def _keep(srow: dict) -> bool:
            r = by_name.get(srow.get("name"))
            return r is not None and (keep is None or bool(keep(r)))
        stage = description_stage(text, exclude=taken, keep=_keep, limit=limit,
                                  raise_errors=(surface == "python"))
        if stage["error"]:
            error = stage["error"]
        else:
            desc = {"ops": [{"row": by_name[s["name"]], "summary": s.get("summary") or "", "score": s.get("score")}
                            for s in stage["ops"]],
                    "total": stage["total"], "returned": stage["returned"], "truncated": stage["truncated"]}
        functions = function_stage(text, limit=function_limit)
    found = len(names) + (len(desc["ops"]) if desc else 0) + (len(functions["functions"]) if functions else 0)
    hint = None
    if not found and (text.strip() or filters):
        hint = zero_hint(text, "cli" if surface == "cli" else ("mcp" if surface == "mcp" else "python"),
                         filters=filters, name_only=name_only, description_error=error, lang=lang)
    return {"name_matches": names, "description_matches": desc, "description_error": error,
            "functions": functions, "n_ops": op_count(), "hint": hint}
