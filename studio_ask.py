# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""studio_ask — Fullseye Studio の「?」(AI に聞く)の論理(Qt を使わない)。

公開サイト https://furuse.work/ の「?」と同じ考え方を Studio に入れる(作者 2026-11-29:「この「?機能」は Studio にも
あると良いかもね」)。**サーバーは無い**。ここで作るのは 2 つだけ:

* 相談文(:func:`build_prompt`): 利用者が自分の AI(Perplexity / ChatGPT / Claude)に渡す文。AI に推測させない
  ために、Studio が手元に持っている確かな文(op の説明・出たエラーの文・Program 欄の文面)を ``---`` で挟んで貼り、
  「貼った文だけを根拠に。書いていないことは、書いていないと答える。数字や op の名前を作らない」と頼む。
* 質問つきの URL(:func:`ask_url`): ``https://www.perplexity.ai/search?q=<相談文>`` など。

**このモジュールは何も送らない**(通信もブラウザも呼ばない。文字列を返すだけ)。外へ出るのは、利用者が窓の
「<AI> で開く」を押して、利用者のブラウザがその URL を開いたとき(``studio_ask_qt``)。

決めた事
--------
* **サービスの表・名乗り・索引の URL は公開サイトと同じ**(``tools/gen_view2026_pages.py`` の ``ASK_SERVICES`` /
  ``ASK_IDENT`` / ``ASK_DOCS``。試験が突き合わせる)。Fullseye は新しい名前で、AI が元から知っている見込みは低いので、
  公式サイト・GitHub のリポジトリ名・PyPI の名前を先頭に書く。
* **言語**: ひな形は ja と en。Studio のほかの UI の言語(zh / tw / ko / de / hi)は en のひな形に「その言語で答えて
  ください」を足す。表に無い言語コードは en(言語は ``studio_assets/i18n.json`` に足すだけで増える約束なので、例外に
  しない)。
* **利用者の文を書式に通さない**: 質問・貼る文の中の ``{q}`` や ``%s`` はそのまま残る(ひな形の穴を 1 回の走査で
  埋め、埋めた中身は読み直さない)。
* **URL は全体で 6,000 字未満**(:data:`URL_MAX`)。収まらないときは、**貼った文を先頭から入る分だけ**にして
  (文か行の切れ目まで戻す)、切った事を相談文に書く。質問は残す(URL では :data:`URL_QUESTION_MAX` 字まで)。
  コピーする相談文は全文(貼る文そのものの上限は :data:`PASTE_MAX`。超えた分は同じく切った事を書く)。
* **サロゲートの片割れを残さない**: 受け取った文は最初に整える(対になっている物は 1 文字に、片割れは落とす)。
  切るのは整えた後の符号位置の単位なので、切り口に片割れはできない。
"""
from __future__ import annotations

import html as _html
import re
from urllib.parse import quote

__all__ = ["SERVICES", "KINDS", "SITE", "IDENT", "DOCS", "QUESTION_MAX", "URL_QUESTION_MAX", "URL_MAX", "PASTE_MAX",
           "AskError", "Prompt", "build_prompt", "default_question", "url_text", "ask_url", "plain_help"]

SITE = "https://furuse.work/"
#: 相談文の先頭の名乗り(公開サイトの ``ASK_IDENT`` と同じ文)。
IDENT = SITE + " · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye"
#: UI の言語 → (用途別の索引, op の索引)。公開サイトの ``ASK_DOCS`` と同じ(訳の無い言語は英語版)。
DOCS = {
    "ja": ("CAPABILITIES.html", "ops/INDEX.html"),
    "en": ("CAPABILITIES.en.html", "ops/INDEX.en.html"),
    "zh": ("CAPABILITIES.en.html", "ops/INDEX.zh.html"),
    "tw": ("CAPABILITIES.en.html", "ops/INDEX.tw.html"),
    "ko": ("CAPABILITIES.en.html", "ops/INDEX.ko.html"),
    "de": ("CAPABILITIES.en.html", "ops/INDEX.de.html"),
    "hi": ("CAPABILITIES.en.html", "ops/INDEX.hi.html"),
}
#: (鍵, 表示名, 入口, 質問つきで開く URL の頭)。公開サイトの ``ASK_SERVICES`` と同じ 3 つ。どれも非公式の入口なので、
#: 効かなくなっても「相談文をコピー」して貼れば使える。
SERVICES = (
    ("pplx", "Perplexity", "https://www.perplexity.ai/", "https://www.perplexity.ai/search?q="),
    ("gpt", "ChatGPT", "https://chatgpt.com/", "https://chatgpt.com/?q="),
    ("claude", "Claude", "https://claude.ai/new", "https://claude.ai/new?q="),
)
#: 何について聞くか: 課題から / 選んでいる op / いまのエラー / Program 欄の文面。
KINDS = ("general", "op", "error", "program")
#: 質問の字数の上限(窓の欄もこの字数まで)。
QUESTION_MAX = 300
#: URL に載せる質問の字数(超えた分は「…」。コピーする相談文は全文)。公開サイトの ``ASK_URL_QUESTION_MAX`` と同じ。
URL_QUESTION_MAX = 150
#: 質問つきの URL の長さ(入口の頭 + URL エンコードした相談文)は、これ未満。
URL_MAX = 6000
#: 貼る文そのものの字数の上限(コピーする相談文でも。長い物は先頭から)。
PASTE_MAX = {"op": 8000, "error": 4000, "program": 16000}

_ANSWER = {
    "ja": "日本語で答えてください。",
    "en": "Answer in English.",
    "zh": "Answer in Simplified Chinese (简体中文).",
    "tw": "Answer in Traditional Chinese (繁體中文).",
    "ko": "Answer in Korean (한국어).",
    "de": "Answer in German (Deutsch).",
    "hi": "Answer in Hindi (हिन्दी).",
}

_TEXT = {
    "ja": {
        "general": ("画像処理ライブラリ Fullseye({ident})で、次の課題にどう取り組めるかを教えてください。\n課題: {q}\n\n"
                    "用途別の索引 {cap} と op の索引 {ops} を読み、そこに書かれている内容だけを根拠に、"
                    "(1) 使う op の組み合わせと順番、(2) 限界と注意、(3) 参考にしたページの URL を答えてください。"
                    "文書に無いことは「文書に無い」と答え、数字や op の名前を推測で作らないでください。"
                    "ページを読めない場合は、推測で答えずに「ページを読めない」と答えてください。{answer}"),
        "op": ("画像処理ライブラリ Fullseye({ident})の op「{op}」について教えてください。\n質問: {q}\n\n"
               "Fullseye の GUI「Fullseye Studio」が手元に持っている、この op の説明を下に貼ります。\n"
               "---\n{pasted}\n---\n{rule}"),
        "error": ("画像処理ライブラリ Fullseye({ident})の GUI「Fullseye Studio」で、エラーが出ました。\n質問: {q}\n\n"
                  "出たエラーの文を下に貼ります{where}。\n---\n{pasted}\n---\n{rule}"),
        "program": ("画像処理ライブラリ Fullseye({ident})の GUI「Fullseye Studio」の Program 欄に書いた文面について"
                    "教えてください。\n質問: {q}\n\nProgram 欄の文面を下に貼ります{syntax}。\n---\n{pasted}\n---\n{rule}"),
        "rule": ("上に貼った文だけを根拠に答えてください。そこに書いていないことは「書いていない」と答え、"
                 "数字や op の名前を推測で作らないでください。ほかの op を挙げるときは、op の索引 {ops} か"
                 "用途別の索引 {cap} に載っている名前だけにし、読めない場合は挙げないでください。{answer}"),
        "where": "(Program 欄の {line} 行目)",
        "syntax_pipeline": ("(Fullseye Studio のパイプラインの書き方。ふつう 1 行に op 1 つで、"
                            "かっこの中の 2 つの数は、その op のつまみ a・b の値 0〜1)"),
        "syntax_python": "(Python)",
        "q_op": "この op は何をするもので、どう使いますか。つまみ(引数)の意味と注意点も教えてください。",
        "q_error": "このエラーの原因と直し方を教えてください。",
        "q_program": "この文面は何をしていますか。概要と、直したほうがよい所を教えてください。",
        "no_help": "(Studio の手元に、この op の説明の文がありません)",
        "cut": "(長いので、ここで切りました。この先は貼っていません。続きを推測しないでください)",
        "cut_url": "(リンクに収まる長さにするため、ここで切りました。この先は貼っていません。続きを推測しないでください)",
    },
    "en": {
        "general": ("How can I approach the following task with Fullseye, an image-processing library ({ident})?\n"
                    "Task: {q}\n\n"
                    "Read the capability index {cap} and the operator index {ops}, and answer only from what they say: "
                    "(1) which operators to chain, in order, (2) limits and caveats, (3) the URLs of the pages you used. "
                    "If the docs do not cover it, say so; do not invent numbers or operator names. "
                    "If you cannot open these pages, say that you cannot read them instead of guessing. {answer}"),
        "op": ("I have a question about the operator \"{op}\" of Fullseye, an image-processing library ({ident}).\n"
               "Question: {q}\n\n"
               "Below is the description of this operator that Fullseye Studio (the GUI of Fullseye) has on this "
               "machine.\n---\n{pasted}\n---\n{rule}"),
        "error": ("Fullseye Studio, the GUI of the image-processing library Fullseye ({ident}), reported an error.\n"
                  "Question: {q}\n\nBelow is the text of the error{where}.\n---\n{pasted}\n---\n{rule}"),
        "program": ("I have a question about the text in the Program panel of Fullseye Studio, the GUI of the "
                    "image-processing library Fullseye ({ident}).\nQuestion: {q}\n\n"
                    "Below is the text of the Program{syntax}.\n---\n{pasted}\n---\n{rule}"),
        "rule": ("Answer only from the text pasted above. If something is not written there, say that it is not "
                 "written; do not invent numbers or operator names. If you name other operators, use only names "
                 "listed in the operator index {ops} or the capability index {cap}, and name none if you cannot "
                 "open them. {answer}"),
        "where": " (line {line} of the Program)",
        "syntax_pipeline": (" (the pipeline syntax of Fullseye Studio: usually one operator per line, and the two "
                            "numbers in brackets are the values, 0 to 1, of its knobs a and b)"),
        "syntax_python": " (Python)",
        "q_op": ("What does this operator do and how do I use it? "
                 "Please also explain its knobs (arguments) and caveats."),
        "q_error": "What causes this error and how do I fix it?",
        "q_program": "What does this program do? Give an overview and point out anything that should be fixed.",
        "no_help": "(Studio has no description of this operator on this machine.)",
        "cut": "(Cut here because of its length. The rest is not pasted; do not guess it.)",
        "cut_url": "(Cut here to fit in a link. The rest is not pasted; do not guess it.)",
    },
}

_HOLE = re.compile(r"\{([a-z_]+)\}")
_SURROGATE = re.compile("[\ud800-\udfff]")
_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SPACES = re.compile(r"\s+")
#: これより手前に文・行の切れ目が無ければ、切れ目まで戻さない(戻すと貼る文がほとんど残らない)。
_BOUNDARY_FLOOR = 60


class AskError(ValueError):
    """相談文・URL を作れない理由。``code`` は ``kind`` / ``service``(知らない値)、``question`` / ``op`` /
    ``error`` / ``program``(その文脈に要る中身が空)。窓は ``code`` で案内の文を選ぶ。"""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def _clean(text) -> str:
    """受け取った文を整える: 改行は ``\\n``、制御文字(改行とタブ以外)は落とす、サロゲートは対なら 1 文字に・
    片割れなら落とす(片割れが残ると URL にも UTF-8 にもできない)。"""
    s = "" if text is None else str(text)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    if _SURROGATE.search(s):
        s = s.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "ignore")
        s = _SURROGATE.sub("", s)
    return _CONTROL.sub("", s)


def _one_line(text) -> str:
    return _SPACES.sub(" ", _clean(text)).strip()


def _fill(template: str, values: dict) -> str:
    """ひな形の ``{名前}`` を 1 回の走査で埋める。埋めた中身は読み直さない(利用者の文の中の ``{q}`` はそのまま)。"""
    return _HOLE.sub(lambda m: values[m.group(1)], template)


def _lang_text(lang) -> dict:
    return _TEXT["ja" if lang == "ja" else "en"]


def _cut_at_boundary(text: str, n: int) -> str:
    """*text* の先頭 *n* 文字を、文か行の切れ目まで戻した物(文の途中で切ると、否定や数字の半分が落ちて意味が変わる)。"""
    part = text[:max(0, n)]
    at = max(part.rfind("。"), part.rfind("\n"), part.rfind(". "))
    if at > _BOUNDARY_FLOOR:
        part = part[:at + 1]
    return part.rstrip()


def _size(text: str) -> int:
    """URL エンコードした後の長さ(日本語は 1 字 9 字ぶん)。"""
    return len(quote(text, safe=""))


def _service(key) -> tuple:
    for row in SERVICES:
        if row[0] == key:
            return row
    raise AskError("service", "unknown AI service: %r (one of %s)" % (key, ", ".join(r[0] for r in SERVICES)))


def default_question(kind: str, lang: str = "en") -> str:
    """質問を空のままにしたときの質問(op・エラー・文面のとき。「概要と直し方を教えて」に当たる文)。課題からの
    ときは既定の質問が無いので空文字。"""
    if kind not in KINDS:
        raise AskError("kind", "unknown kind: %r (one of %s)" % (kind, ", ".join(KINDS)))
    return _lang_text(lang).get("q_" + kind, "")


class Prompt(str):
    """相談文(``str`` そのもの)。組み立てた部品を覚えていて、URL 用に貼った文だけを短くできる。

    ``kind`` / ``lang`` / ``question``(整えた後の質問。空だった時は既定の質問)/ ``pasted``(``---`` の間に貼った文。
    課題からの時は空)/ ``cut``(貼る文を :data:`PASTE_MAX` で切ったか)。"""

    def __new__(cls, text, *, kind, lang, question, pasted, cut, render):
        self = super().__new__(cls, text)
        self.kind, self.lang, self.question, self.pasted, self.cut = kind, lang, question, pasted, cut
        self._render = render
        return self


def build_prompt(kind, lang, question, *, op=None, op_help=None, error=None, program=None, line=None,
                 syntax=None) -> Prompt:
    """相談文を作る。*kind*: ``general``(課題から)/ ``op``(選んでいる op)/ ``error``(いまのエラー)/
    ``program``(Program 欄の文面)。*lang* は Studio の UI の言語。

    * ``general``: *question* が要る(空なら :class:`AskError` ``question``)。貼る文は無く、公開サイトの索引を読ませる。
    * ``op``: *op*(名前)が要る。*op_help* は Studio が手元に持つ説明の文(HTML を落とした文。空なら「説明の文が
      ありません」と書く)。
    * ``error``: *error*(エラーの文)が要る。*line* は Program 欄の行番号(分かるときだけ)。
    * ``program``: *program*(文面)が要る。*syntax* は ``"python"`` / ``"pipeline"``(分かるときだけ)。

    質問が空なら :func:`default_question`。質問は 1 行にして :data:`QUESTION_MAX` 字まで。貼る文は、その *kind* の
    物だけが入る(Program 欄の文面は ``program`` の時にだけ入る)。"""
    if kind not in KINDS:
        raise AskError("kind", "unknown kind: %r (one of %s)" % (kind, ", ".join(KINDS)))
    lang = str(lang or "en")
    t = _lang_text(lang)
    q = _one_line(question)
    if len(q) > QUESTION_MAX:
        q = q[:QUESTION_MAX].rstrip() + "…"
    q = q or t.get("q_" + kind, "")
    name, where, how, pasted = "", "", "", ""
    if kind == "general":
        if not q:
            raise AskError("question", "a task needs a question")
    elif kind == "op":
        name = _one_line(op)
        if not name:
            raise AskError("op", "no operator is given")
        pasted = _clean(op_help).strip() or t["no_help"]
    elif kind == "error":
        pasted = _clean(error).strip()
        if not pasted:
            raise AskError("error", "no error text is given")
        if isinstance(line, int) and not isinstance(line, bool) and line > 0:
            where = t["where"].replace("{line}", str(line))
    else:
        pasted = _clean(program).strip("\n").rstrip()
        if not pasted.strip():
            raise AskError("program", "the Program text is empty")
        how = t.get("syntax_" + str(syntax), "")
    cut = False
    if pasted and len(pasted) > PASTE_MAX[kind]:
        pasted = _cut_at_boundary(pasted, PASTE_MAX[kind]) + "\n" + t["cut"]
        cut = True
    cap, ops = DOCS.get(lang, DOCS["en"])
    fixed = {"ident": IDENT, "cap": SITE + cap, "ops": SITE + ops, "answer": _ANSWER.get(lang, _ANSWER["en"])}
    rule = _fill(t["rule"], fixed)

    def render(q_text: str, pasted_text: str) -> str:
        return _fill(t[kind], dict(fixed, q=q_text, op=name, pasted=pasted_text, where=where, syntax=how, rule=rule))

    return Prompt(render(q, pasted), kind=kind, lang=lang, question=q, pasted=pasted, cut=cut, render=render)


def url_text(prompt, service=None) -> str:
    """質問つきの URL に載せる相談文。収まるなら *prompt* そのまま。収まらなければ、質問を :data:`URL_QUESTION_MAX` 字に
    して、**貼った文を先頭から入る分だけ**にし(文か行の切れ目まで戻す)、切った事を書く。*service* を渡すと、
    そのサービスの頭の長さで測る(渡さなければ、一番長い頭で測る = どのサービスでも収まる)。"""
    room = URL_MAX - 1 - (len(_service(service)[3]) if service is not None else max(len(r[3]) for r in SERVICES))
    if not isinstance(prompt, Prompt):                       # 部品の分からない文: 収まる所まで + 切った事
        text = _clean(prompt)
        if _size(text) <= room:
            return text
        return _fit_tail(text, "\n" + _TEXT["en"]["cut_url"], room)
    q = prompt.question
    if len(q) > URL_QUESTION_MAX:
        q = q[:URL_QUESTION_MAX].rstrip() + "…"
    full = prompt._render(q, prompt.pasted)
    if _size(full) <= room:
        return full
    note = "\n" + _lang_text(prompt.lang)["cut_url"]
    pasted = prompt.pasted
    if not pasted:                                           # 貼る文が無いのに収まらない(今の上限では起きない)
        return _fit_tail(full, note, room)
    lo, hi = 0, len(pasted)
    while lo < hi:                                           # 収まる最大の字数
        mid = (lo + hi + 1) // 2
        if _size(prompt._render(q, pasted[:mid].rstrip() + note)) <= room:
            lo = mid
        else:
            hi = mid - 1
    text = prompt._render(q, (_cut_at_boundary(pasted, lo) + note).lstrip("\n"))
    return text if _size(text) <= room else _fit_tail(text, note, room)


def _fit_tail(text: str, note: str, room: int) -> str:
    """最後の砦: *text* の後ろを落として *note* を付け、*room* に収める(必ず収まる長さを返す)。"""
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _size(text[:mid].rstrip() + note) <= room:
            lo = mid
        else:
            hi = mid - 1
    out = text[:lo].rstrip() + note
    return out if _size(out) <= room else text[:lo].rstrip()


def ask_url(service, prompt) -> str:
    """質問つきの URL(*service* は :data:`SERVICES` の鍵。知らない値は :class:`AskError` ``service``)。全体は
    :data:`URL_MAX` 字未満で、ASCII だけ。載せる相談文は :func:`url_text`。"""
    row = _service(service)
    return row[3] + quote(url_text(prompt, row[0]), safe="")


# --------------------------------------------------------------------------- #
# op のヘルプ(HTML)→ 貼る文
# --------------------------------------------------------------------------- #
_DROP = re.compile(r"<!--.*?-->|<(script|style)\b.*?</\1\s*>", re.S | re.I)
_PRE = re.compile(r"<pre\b[^>]*>(.*?)</pre\s*>", re.S | re.I)
_LINK = re.compile(r"<a\b[^>]*?\bhref\s*=\s*([\"'])(.*?)\1[^>]*>(.*?)</a\s*>", re.S | re.I)
_BREAK = re.compile(r"<br\s*/?>|<hr\b[^>]*>|</(?:p|div|h[1-6]|li|tr|table|ul|ol|blockquote|dd|dt)\s*>", re.I)
_CELL = re.compile(r"</t[dh]\s*>", re.I)
_ITEM = re.compile(r"<li\b[^>]*>", re.I)
_TAG = re.compile(r"<[^>]+>")
_LOCAL = re.compile(r"\bfile:/+\S*", re.I)


def plain_help(html_text) -> str:
    """op のヘルプの HTML を、相談文に貼る文にする。

    * 絵(``<img>``)と、手元のファイルを指す物(``file:///…``)は落とす(**手元のパスを外へ出さない**)。
    * リンクは、Web の物(``http(s)://``。docs サイトの図など)だけ「文字 (URL)」にして残す。Studio の中だけで効く
      リンク(``op:`` ``sample:`` ``run:`` ``lang:``)は文字だけ。
    * ``<pre>`` の中(コードの例)は字下げを保つ。ほかは行ごとに空白を詰め、空行は 1 つまで。"""
    text = _DROP.sub("", _clean(html_text))
    keep = []

    def _pre(m):
        keep.append(_html.unescape(_TAG.sub("", m.group(1))).strip("\n"))
        return "\n\x00%d\x00\n" % (len(keep) - 1)

    def _link(m):
        href, words = _html.unescape(m.group(2)).strip(), m.group(3)
        return "%s (%s)" % (words, href) if re.match(r"https?://", href, re.I) else words

    text = _PRE.sub(_pre, text.replace("\x00", ""))
    text = re.sub(r"<img\b[^>]*>", "", text, flags=re.I)
    text = _LINK.sub(_link, text)
    text = _CELL.sub(" | ", _BREAK.sub("\n", text))
    text = _html.unescape(_TAG.sub("", _ITEM.sub("- ", text)))
    out, blank = [], True
    for raw in text.split("\n"):
        m = re.fullmatch(r"\x00(\d+)\x00", raw.strip())
        if m:
            out.extend(ln.rstrip() for ln in keep[int(m.group(1))].split("\n"))
            blank = False
            continue
        ln = re.sub(r"(?:\s*\|)+\s*$", "", re.sub(r"[ \t 　]+", " ", raw).strip())
        if ln or not blank:
            out.append(ln)
        blank = not ln
    return _LOCAL.sub("", "\n".join(out)).replace("\x00", "").strip()
