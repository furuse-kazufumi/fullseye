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

標準ライブラリだけで書く(``fullseye`` の import の重さを増やさない)。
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
    "name_stage", "legacy_substring", "legacy_mcp", "mcp_haystack", "op_count", "is_facade_function",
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
def _count_names(path: str, mtime_ns: int, size: int) -> int:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    rows = data.get("ops") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ValueError("%s: no 'ops' list" % os.path.basename(path))
    return len({row["name"] for row in rows if isinstance(row, dict) and row.get("name")})


def op_count() -> int:
    """同梱の ``OP_INDEX.json`` の op 名の数(手で書いた数を置かない)。

    ファイルが無い・壊れている時は例外をそのまま上げる(手で書いた数へ落とさない)。
    """
    path = _index_path()
    st = os.stat(path)
    return _count_names(path, st.st_mtime_ns, st.st_size)


def is_facade_function(obj: Any) -> bool:
    """``import fullseye`` で呼べる「関数」か(生の関数・builtin・``functools.partial`` など)。

    クラスとモジュールは型・器であって op ではない(2026-09-20 GenSpark 第 41 報 N141)。
    ``fullseye.mcp.catalog.Catalog.load`` の facade の層は、この関数で判定する。
    """
    return callable(obj) and not inspect.isclass(obj) and not inspect.ismodule(obj)
