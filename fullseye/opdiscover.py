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
    # M3: op 1 件の説明と、探し方の説明を入口の長さで出す関数
    "DESCRIBE_KINDS", "describe_op", "how_to_find",
    # M4: the parts table behind every surface, the MCP faces and the "more" line / 部品の表・MCP の面・続きの 1 文
    "Part", "Item", "HOW_TO_FIND_ITEMS", "MCP_INTRO", "MCP_TOOL_NOTE", "MORE_TEXT", "part_shown", "render_item",
    "more_hint",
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


class Part(NamedTuple):
    """探し方の 1 項目の部品(FIND1 M4)。

    ``text`` は英日の組。``local_only`` が真の部品は CLI・Python の面(``fullseye help``・``ops --help``・0 件の
    1 行)だけに出し、MCP の面には出さない。``tool`` は部品が名を出す MCP の道具で、MCP の面ではその profile が
    広告している時だけ出す。``entries`` を持つ部品は ``text`` の ``{}`` に、その面に出る入れ子の部品を並べて
    入れる。並ぶ物が ``min_entries`` に満たなければ部品ごと出さない(「別の入口」が 1 つしか無い面など)。
    """
    text: Text
    local_only: bool = False
    tool: Optional[str] = None
    entries: tuple = ()
    min_entries: int = 1


class Item(NamedTuple):
    """探し方の 1 項目: 頭の句 + 面に出る部品を ``sep`` でつないだ物 + 末尾。最後の部品の前に ``last`` を置く。"""
    lead: Text
    parts: tuple
    sep: Text
    tail: Text
    last: Text = Text("", "")


#: 探し方の説明の唯一の元(設計 5.9 節)。入口ごとに文を書き写さない。
#: どの面の文も、この部品の表から :func:`render_item` が組む。CLI・Python の面(local)は全部の部品、
#: MCP の面は local_only でなく、名を出す道具をその profile が広告している部品だけ(5.7 節: minimal は
#: 広告しない道具の名前を書かない)。M2 は 4 項目目、M3 は 1〜3 項目目と CLI の面、M4 は部品の表と MCP の面。
HOW_TO_FIND_ITEMS: dict = {
    "where": Item(
        lead=Text("Where to search: ", "どこで探すか: "),
        parts=(
            Part(Text("CLI fullseye ops --search <words>", "CLI は fullseye ops --search <言葉>"), local_only=True),
            Part(Text("Python fullseye.search_ops(\"<words>\")", "Python は fullseye.search_ops(\"<言葉>\")"),
                 local_only=True),
            Part(Text("MCP fullseye_find_ops (describe the task)", "MCP は fullseye_find_ops(やりたい事を言葉で)"),
                 tool="fullseye_find_ops"),
            Part(Text("MCP fullseye_search_ops (part of a name)", "MCP は fullseye_search_ops(名前の一部)"),
                 tool="fullseye_search_ops"),
        ),
        sep=Text(", ", "、"), tail=Text(".", "。")),
    "words": Item(
        lead=Text("What words: ", "何語で、どんな言葉で: "),
        parts=(
            Part(Text("Japanese or English, the words of the shop floor, e.g. \"テレセントリックレンズの歪みを測る\" "
                      "or \"measure surface roughness\"",
                      "日本語でも英語でも、現場の言い方でよい。例「テレセントリックレンズの歪みを測る」"
                      "「measure surface roughness」")),
            Part(Text("A name may be written with spaces or hyphens", "名前は空白やハイフンで書いてもよい")),
        ),
        sep=Text(". ", "。"), tail=Text(".", "。")),
    "then": Item(
        lead=Text("Then: ", "見つけた後: "),
        parts=(
            Part(Text("read one op with fullseye help <op>", "fullseye help <op> で説明を読む"), local_only=True),
            Part(Text("read one op with MCP fullseye_op_help", "MCP fullseye_op_help で説明を読む"),
                 tool="fullseye_op_help"),
            Part(Text("read its card with MCP fullseye_op_cards", "MCP fullseye_op_cards でカードを読む"),
                 tool="fullseye_op_cards"),
            Part(Text("try it with fullseye.op_run('<op>') or fullseye.apply(img, '<op>')",
                      "fullseye.op_run('<op>') か fullseye.apply(img, '<op>') で試す"), local_only=True),
            Part(Text("try it with MCP fullseye_pipeline", "MCP fullseye_pipeline で試す"),
                 tool="fullseye_pipeline"),
        ),
        sep=Text("; ", "・"), tail=Text(".", "。")),
    "zero": Item(
        lead=Text("Zero hits does not mean the op is absent: ", "0 件は op が無いという意味ではない。"),
        parts=(
            Part(Text("reword the query or put it in English", "言い換える・英語にする")),
            Part(Text("search for part of the name", "名前の一部で探す")),
            Part(Text("try another entry ({})", "別の入口({})を使う"), min_entries=2, entries=(
                Part(Text("fullseye ops --search", "fullseye ops --search"), local_only=True),
                Part(Text("fullseye.search_ops", "fullseye.search_ops"), local_only=True),
                Part(Text("MCP fullseye_find_ops", "MCP fullseye_find_ops"), tool="fullseye_find_ops"),
                Part(Text("MCP fullseye_search_ops", "MCP fullseye_search_ops"), tool="fullseye_search_ops"),
            )),
            Part(Text("raise the limit", "limit を上げる")),
        ),
        sep=Text(", ", "・"), tail=Text(".", "。"), last=Text("or ", "")),
}

#: 入れ子の部品(``entries``)をつなぐ句。
_ENTRY_SEP = Text(", ", "、")

#: MCP の ``instructions`` の頭の 1 文(``{n}`` は ``OP_INDEX.json`` の名前の数。道具の名前を書かない)。
MCP_INTRO = Text("Fullseye has {n} typed operators (image processing, 3-D, optics, metrology). "
                 "No tool lists them all: search for them.",
                 "Fullseye には型つきの op が {n} 本ある(画像処理・3-D・光学・計測)。全部を並べる道具は無いので、"
                 "検索で探す。")
#: 道具の説明の末尾の 1 文(``mcp_tool`` の面)。``{zero}`` は 0 件の項目の頭の句から作る。
MCP_TOOL_NOTE = Text("Fullseye has {n} ops and no tool lists them all; {zero}.",
                     "Fullseye の op は {n} 本で、全部を並べる道具は無い。{zero}。")
#: 返した行の後ろに続きがある時の 1 文(``more``)。``{param}`` は行数の引数の名前、``{cap}`` は上限の句。
MORE_TEXT = Text("More ops match: raise {param}{cap} or narrow the query.",
                 "続きがある: {param} を上げる{cap}か、問いを絞る。")

FACES = ("local", "mcp")


def part_shown(part: Part, face: str, tools: Iterable[str] = ()) -> bool:
    """部品 *part* が面 *face*(``"local"``・``"mcp"``)に出るか。*tools* は MCP の面で広告している道具の名前。"""
    if face not in FACES:
        raise ValueError("part_shown: face must be local or mcp, got %r" % (face,))
    if face == "local":
        return True
    return not part.local_only and (part.tool is None or part.tool in set(tools))


def _render_part(part: Part, face: str, tools: frozenset, lang: str) -> Optional[str]:
    if not part_shown(part, face, tools):
        return None
    text = part.text.in_lang(lang)
    if not part.entries:
        return text
    shown = [e.text.in_lang(lang) for e in part.entries if part_shown(e, face, tools)]
    if len(shown) < part.min_entries:
        return None
    return text.format(_ENTRY_SEP.in_lang(lang).join(shown))


def render_item(key: str, face: str = "local", *, tools: Iterable[str] = (), lang: str = "en") -> str:
    """項目 *key* を面 *face* の文にする。出る部品が 1 つも無ければ空の文字列。"""
    item = HOW_TO_FIND_ITEMS[key]
    tools = frozenset(tools)
    parts = [t for t in (_render_part(p, face, tools, lang) for p in item.parts) if t is not None]
    if not parts:
        return ""
    if len(parts) > 1:
        sep = item.sep.in_lang(lang)
        body = sep.join(parts[:-1]) + sep + item.last.in_lang(lang) + parts[-1]
    else:
        body = parts[0]
    return item.lead.in_lang(lang) + body + item.tail.in_lang(lang)


#: CLI・Python の面(local)の文。:func:`zero_hint`・:func:`how_to_find` の CLI の面はここを読む。
HOW_TO_FIND: dict = {k: Text(render_item(k, "local", lang="en"), render_item(k, "local", lang="ja"))
                     for k in HOW_TO_FIND_ITEMS}


def more_hint(param: str = "limit", maximum: Optional[int] = None, lang: Optional[str] = None) -> str:
    """続きがある時の 1 文(``more``)。*lang* が ``None`` なら英語と日本語を `` / `` でつなぐ。"""
    en = MORE_TEXT.en.format(param=param, cap=(" (max %d)" % maximum) if maximum else "")
    ja = MORE_TEXT.ja.format(param=param, cap=("(最大 %d)" % maximum) if maximum else "")
    if lang == "en":
        return en
    if lang == "ja":
        return ja
    return en + " / " + ja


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


# ================================================================ op 1 件の説明(FIND1 M3、F6)
#: ``describe_op`` の ``kind``。``op``・``alias``・``algo`` は呼べる物(CLI の終了コード 0)、
#: ``reference_only``・``unknown`` は呼べる op が無い(終了コード 1)。
DESCRIBE_KINDS = ("op", "alias", "algo", "reference_only", "unknown")


def _profile_tools(profile: Optional[str]) -> frozenset:
    """MCP の profile が広告する道具の名前。知らない profile は空(道具の名前を書かない文になる。例外にしない)。"""
    if profile is None:
        profile = os.environ.get("FULLSEYE_MCP_PROFILE", "full")
    try:
        from fullseye.mcp.server import _profile_tool_names
        return frozenset(_profile_tool_names(profile))
    except Exception:                                   # noqa: BLE001 - 知らない profile(ArgError)など
        return frozenset()


def _op_count_text() -> Optional[str]:
    try:
        return "{:,}".format(op_count())
    except Exception:                                   # noqa: BLE001 - 索引が読めなくても説明は出す
        return None


def how_to_find(surface: str, lang: Optional[str] = None, *, profile: Optional[str] = None,
                tools: Optional[Iterable[str]] = None) -> str:
    """探し方の説明(:data:`HOW_TO_FIND_ITEMS` の部品)を入口の長さに切って返す(設計 5.9 節)。

    *surface*:

    * ``"cli_help"``(引数なしの ``fullseye help``)— 4 項目全部。
    * ``"cli_epilog"``(``ops --help`` の後ろ)— 1〜3 項目。
    * ``"zero"``(0 件の時)— 4 項目目だけ。
    * ``"mcp_instructions"``(``initialize``・``server/discover`` の ``instructions``)— 頭の 1 文(op の本数)と
      4 項目。英語と日本語の両方(*lang* で片方)。
    * ``"mcp_tool"``(道具の説明の末尾)— op の本数と「0 件は無いではない」の 1 文。道具の名前を書かない。

    MCP の面は、*tools*(広告している道具の名前)か、無ければ *profile*(``None`` はサーバの既定
    ``FULLSEYE_MCP_PROFILE``、無ければ ``full``)が広告する道具の部品だけで組む。知らない profile は道具なしの
    扱いで、例外にしない。知らない *surface* は ``ValueError``。*lang* が ``"ja"`` なら日本語、``"en"`` なら英語、
    ``None`` なら英語と日本語の両方。
    """
    keys = {"cli_help": ("where", "words", "then", "zero"),
            "cli_epilog": ("where", "words", "then"),
            "zero": ("zero",),
            "mcp_instructions": ("where", "words", "then", "zero"),
            "mcp_tool": ()}.get(surface)
    if keys is None:
        raise ValueError("how_to_find: surface must be one of cli_help, cli_epilog, zero, mcp_instructions, "
                         "mcp_tool; got %r" % (surface,))
    langs = (lang,) if lang in ("en", "ja") else ("en", "ja")
    if surface in ("cli_help", "cli_epilog", "zero"):
        blocks = ["\n".join(HOW_TO_FIND[k].in_lang(lg) for k in keys) for lg in langs]
        return "\n\n".join(blocks)
    tool_set = frozenset(tools) if tools is not None else _profile_tools(profile)
    n = _op_count_text()
    if surface == "mcp_tool":
        out = []
        for lg in langs:
            zero = HOW_TO_FIND_ITEMS["zero"].lead.in_lang(lg).strip().rstrip(":。")
            if lg == "en":
                zero = zero[:1].lower() + zero[1:]
            note = MCP_TOOL_NOTE.in_lang(lg).format(n=n or ("many" if lg == "en" else "多数"), zero=zero)
            out.append(note)
        return " ".join(out)
    blocks = []
    for lg in langs:
        lines = [MCP_INTRO.in_lang(lg).format(n=n or ("many" if lg == "en" else "多数"))]
        number = 0
        for k in keys:
            text = render_item(k, "mcp", tools=tool_set, lang=lg)
            if not text:
                continue
            if k == "zero":
                lines.append(text)
            else:
                number += 1
                lines.append("(%d) %s" % (number, text))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _repo_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _registered_names() -> frozenset:
    """この環境で 2-D の registry に登録された op 名(optional の依存が無い op は入らない)。

    試験はこの関数を差し替えて「この環境では使えない op」を作る。
    """
    import ops as _ops
    return frozenset(o.name for o in _ops.REGISTRY)


def _describe_tables() -> dict:
    """``describe_op`` が引く表(索引・カード・検索の行・HALCON 別名)。元の表が同じ間は覚えた値を使う。"""
    from fullseye import opsearch as S
    cards = S._load_data(S.PKG_CARDS)
    search = S._load_data(S.PKG_SEARCH)
    path = _index_path()
    st = os.stat(path)

    def build() -> dict:
        with open(path, encoding="utf-8") as fh:
            index = {row["name"]: row for row in json.load(fh)["ops"] if isinstance(row, dict) and row.get("name")}
        by_card: dict = {}
        for row in cards["ops"]:
            by_card.setdefault(row["name"], []).append(row)
        by_search: dict = {}
        for row in search["ops"]:
            by_search.setdefault(row["n"], []).append(row)
        by_halcon: dict = {}
        for row in index.values():
            if row.get("halcon"):
                by_halcon.setdefault(row["halcon"], []).append(row["name"])
        folded = {name.lower().replace("-", "_"): name for name in index}
        folded_halcon = {}
        for alias in by_halcon:
            folded_halcon.setdefault(alias.lower().replace("-", "_"), alias)
        return {"index": index, "cards": by_card, "search": by_search, "halcon": by_halcon,
                "folded": folded, "folded_halcon": folded_halcon}
    return S._memo("describe_op:%s:%d:%d" % (path, st.st_mtime_ns, st.st_size), (cards, search), build)


def _search_row_for(tables: dict, name: str, in_sort: Optional[str], out_sort: Optional[str]) -> dict:
    from fullseye import opsearch as S
    rows = tables["search"].get(name) or []
    want = (S.normalize_sort(in_sort), S.normalize_sort(out_sort))
    for row in rows:
        if (S.normalize_sort(row.get("i")), S.normalize_sort(row.get("o"))) == want:
            return row
    return rows[0] if rows else {}


def _variant(tables: dict, name: str, card: dict, runnable: frozenset) -> dict:
    """1 つの版の説明(カード・要約・MCP で走るか・引数・ノートの場所)。"""
    from fullseye import opsearch as S
    row = tables["index"].get(name) or {}
    in_sort, out_sort = card.get("in_sort"), card.get("out_sort")
    srow = _search_row_for(tables, name, in_sort, out_sort)
    en = S._display_summary(srow, "en") if srow else ""
    ja = S._display_summary(srow, "ja") if srow else ""
    summary_en = en or card.get("summary") or ""
    summary_ja = ja if S._CJK.search(ja or "") else ""
    mcp = S.mcp_row_runnable({"name": name, "in_sort": in_sort, "out_sort": out_sort}, runnable)
    mcp_reason = None
    if not mcp:
        info = S.mcp_unavailable(name, in_sort=in_sort, out_sort=out_sort) or {}
        mcp_reason = info.get("why") or info.get("reason") or "no verified MCP execution edge for this variant"
    edge = S._graph_edge_for_card(name, in_sort, out_sort) or {}
    params = []
    for p in edge.get("parameter_schema") or ():
        unit = p.get("unit")
        params.append({"name": p.get("name"), "default": p.get("default"), "kind": p.get("kind"),
                       "unit": None if unit in (None, "", "undocumented") else unit})
    if not params and isinstance(card.get("knobs"), dict):
        params = [{"name": k, "default": 0.5, "kind": "number", "unit": None, "doc": v}
                  for k, v in card["knobs"].items()]
    note = srow.get("p") if srow else None
    if note and not os.path.exists(os.path.join(_repo_root(), note)):
        note = None                                  # wheel には docs/ops が入らない。在る時だけ書く
    return {"in_sort": in_sort, "out_sort": out_sort, "tier": row.get("tier"), "halcon": row.get("halcon") or None,
            "ledger": row.get("ledger"), "module": row.get("module"), "category": row.get("category"),
            "dim": row.get("dim"), "summary_en": summary_en, "summary_ja": summary_ja,
            "call": card.get("call"), "entry": card.get("entry"), "cautions": list(card.get("cautions") or ()),
            "mcp_executable": bool(mcp), "mcp_reason": mcp_reason, "parameters": params, "note": note}


def _availability(tables: dict, name: str) -> Optional[str]:
    """この環境で使えない時、その理由と入れる extra の 1 文(使える時は ``None``)。"""
    row = tables["index"].get(name) or {}
    tier = row.get("tier")
    if tier == "registry":
        if name in _registered_names():
            return None
        try:
            import api as _api
            return _api._explain_unregistered(name) or "operator %r is not registered in this environment" % name
        except Exception as exc:  # noqa: BLE001 - 案内の失敗で説明を止めない
            return "operator %r is not registered in this environment (%s)" % (name, type(exc).__name__)
    if tier == "ledger":
        try:
            import opassist as _opassist
            if _opassist._ledger_entry(name)[1] is not None:
                return None
        except Exception:  # noqa: BLE001
            pass
        return ("ledger op %r is in the shipped index, but its ledger module %r did not load here "
                "(an optional dependency may be missing; see fullseye.FAILED_BACKENDS)" % (name, row.get("ledger")))
    return None


def _near(name: str) -> list:
    try:
        import api as _api
        return list(_api.near_op_names(name))
    except Exception:  # noqa: BLE001 - 近い名前は手がかり。無くても答えは返す
        return []


def _disposition(name: str) -> Optional[dict]:
    """checkout の ``docs/OP_DISPOSITION.json``(HALCON の参照 op の扱い)。wheel には無い(``None``)。"""
    path = os.path.join(_repo_root(), "docs", "OP_DISPOSITION.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return (json.load(fh).get("dispositions") or {}).get(name)


def _alias_target(tables: dict, query: str) -> tuple[Optional[str], list, Optional[str]]:
    """別名 → (先に出す op, 同じ別名を名乗る他の op, 別名の種類 ``canonical``・``halcon``)。

    別名でなければ ``(None, [], None)``。"""
    import opnames as _opnames
    target = _opnames.REGISTRY_ALIASES.get(query)
    if target in tables["index"]:
        return target, [], "canonical"
    ledger = _opnames.LEDGER_ALIASES.get(query)
    if ledger is not None and ledger[1] in tables["index"]:
        return ledger[1], [], "canonical"
    alias = query if query in tables["halcon"] else tables["folded_halcon"].get(query.lower().replace("-", "_"))
    if alias is None:
        return None, [], None
    names = sorted(tables["halcon"][alias])
    first = None
    try:
        import api as _api
        op = _api.find_op(alias)
        first = op.name if op is not None and op.name in names else None
    except Exception:  # noqa: BLE001
        first = None
    if first is None:
        first = alias if alias in names else names[0]
    return first, [n for n in names if n != first], "halcon"


def describe_op(name: Any, *, lang: Optional[str] = None) -> dict:
    """op 1 件の説明(``fullseye help``・``has`` の要約の行・``op_assist`` の台帳の外の層が共有する)。

    同梱の索引(``OP_INDEX.json``)とカード(``OP_CARDS.json``)・検索の行(``OP_SEARCH.json``)から作る。
    実装のモジュールを import しないので、optional の依存が無い環境でも説明は出る(使えるかどうかは
    ``available``・``unavailable`` に書く)。引く順(設計 5.6 節):

    1. 索引の op 名そのもの(大小とハイフンの違いは畳む)→ ``kind="op"``。同名で型違いは全部の版。
       同じ名前を HALCON 名に名乗る他の op は ``also_halcon_of``。
    2. 別名(``opnames`` の正規の別名・HALCON 名)→ ``kind="alias"``。``api.find_op`` が選ぶ op を先に、
       同じ別名を名乗る他の op を ``shared_alias`` に。
    3. 汎用アルゴリズムの層 → ``kind="algo"``。
    4. 呼べる op が無い HALCON の参照の名前(checkout の ``OP_DISPOSITION``)→ ``kind="reference_only"``。
    5. どれにも無い → ``kind="unknown"`` と ``near``(近い名前)。推測で別の op の説明を出さない。

    *lang* は ``variants[*].summary`` に入れる言語(``"ja"`` なら日本語の要約があればそれ、他は英語)。
    英語と日本語の両方は ``summary_en``・``summary_ja`` にいつも入る。
    """
    from fullseye import opsearch as S
    query = "" if name is None else str(name).strip()
    out: dict = {"query": query, "found": False, "kind": "unknown", "name": None, "variants": [],
                 "available": None, "unavailable": None, "alias": None, "shared_alias": [], "also_halcon_of": [],
                 "near": [], "reason": None, "algo": None, "n_ops": None}
    if not query:
        out["reason"] = "empty name"
        return out
    tables = _describe_tables()
    out["n_ops"] = len(tables["index"])
    target = query if query in tables["index"] else tables["folded"].get(query.lower().replace("-", "_"))
    kind = "op" if target is not None else None
    if target is None:
        target, shared, alias_kind = _alias_target(tables, query)
        if target is not None:
            kind = "alias"
            out["alias"] = query
            out["alias_kind"] = alias_kind
            out["shared_alias"] = shared
    if target is not None:
        runnable = S.mcp_runnable_keys()
        cards = tables["cards"].get(target) or [{"name": target, "in_sort": tables["index"][target].get("in_sort"),
                                                 "out_sort": tables["index"][target].get("out_sort")}]
        variants = [_variant(tables, target, card, runnable) for card in cards]
        for v in variants:
            v["summary"] = (v["summary_ja"] or v["summary_en"]) if lang == "ja" else (v["summary_en"] or v["summary_ja"])
        unavailable = _availability(tables, target)
        out.update(found=True, kind=kind, name=target, variants=variants, available=unavailable is None,
                   unavailable=unavailable)
        if kind == "op":
            out["also_halcon_of"] = sorted(n for n in tables["halcon"].get(target, ()) if n != target)
        return out
    try:
        import algo as _algo
        aop = _algo.find_algo(query)
    except Exception:  # noqa: BLE001 - algo tier optional
        aop = None
    if aop is not None:
        out.update(found=True, kind="algo", name=aop.name, available=True,
                   algo={"in_sort": aop.in_sort, "out_sort": aop.out_sort, "category": aop.category,
                         "doc": aop.doc, "provenance": getattr(aop, "provenance", None)})
        return out
    disp = _disposition(query)
    if disp and disp.get("status") != "implemented":
        out.update(kind="reference_only", reason=disp.get("reason"), disposition=disp, near=_near(query))
        return out
    out["near"] = _near(query)
    return out
