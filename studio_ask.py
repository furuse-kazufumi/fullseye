# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""studio_ask — Fullseye Studio の「?」(AI に聞く)の論理(Qt を使わない)。

公開サイト https://furuse.work/ の「?」と同じ考え方を Studio に入れる(作者 2026-11-29:「この「?機能」は Studio にも
あると良いかもね」)。**サーバーは無い**。ここで作るのは 3 つだけ:

* 相談文(:func:`build_prompt`): 利用者が自分の AI(Perplexity / ChatGPT / Claude)に渡す文。AI に推測させない
  ために、Studio が手元に持っている確かな文(op の説明・出たエラーの文・Program 欄の文面)を区切りの行で挟んで貼り、
  「貼った文だけを根拠に。書いていないことは、書いていないと答える。数字や op の名前を作らない」と頼む。
* 手元のパスを落とす処理(:func:`hide_local_paths`): 相談文に入る文は、全部ここを通す。
* 「開く」で開く URL(:func:`link_for`): 相談文の全文が URL に収まるなら質問つきの URL、収まらないならサービスの入口。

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
* **手元のパスは、ファイル名だけにする**(2026-11-30、公開前の独立レビュー S1): エラーの文には、開こうとした
  ファイルのフルパス(利用者名・フォルダ名を含む)が入る。質問・op の名前・貼る文(op の説明・エラーの文・Program 欄の
  文面)のどれも、相談文に入る前に :func:`hide_local_paths` を通す。パスは ``<…>/ファイル名`` になり、落とした事を
  相談文にも書く。Web の URL(``https://…``)は落とさない。
* **切った相談文を URL に載せない**(同 S2・M3): 質問つきの URL の長さには OS ごとの上限が在る(:func:`url_max`)。
  相談文の全文が収まらないとき、:func:`link_for` は質問の無い入口の URL を返す(窓は相談文をクリップボードへ写して、
  貼り付けを頼む)。以前の「貼った文を入る所まで載せる・質問を 150 字に切る」は止めた: 切れた説明で AI に答えさせない。
* **貼る文そのものの上限**(:data:`PASTE_MAX`)を超えた分は切り、切った事と字数を相談文に書く(窓の注記にも出る)。
  切れ目(行・文の終わり)まで戻るのは、失うのが 1 割までのときだけ(短い 1 行 + 長い 1 行で、ほとんど残らない事が
  無いように)。
* **区切りの行は、貼る文に無い物にする**: ふつうは ``---``。貼る文に「- だけの行」が在れば、それより長くする。
* **サロゲートの片割れを残さない**: 受け取った文は最初に整える(対になっている物は 1 文字に、片割れは落とす)。
  切るのは整えた後の符号位置の単位なので、切り口に片割れはできない。
"""
from __future__ import annotations

import html as _html
import re
import sys
from urllib.parse import quote

__all__ = ["SERVICES", "KINDS", "SITE", "IDENT", "DOCS", "QUESTION_MAX", "URL_MAX_WINDOWS", "URL_MAX_OTHER",
           "PASTE_MAX", "PATH_MARK", "AskError", "Prompt", "build_prompt", "default_question", "hide_local_paths",
           "url_max", "ask_url", "link_for", "plain_help"]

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
#: 結果の窓(``fullseye_view``)から聞くときの文脈。Studio の窓の選択肢には出ない。
WINDOW = "window"
#: 質問の字数の上限(窓の欄もこの字数まで)。
QUESTION_MAX = 300
#: Windows で「開く」に渡す URL の長さの上限(入口の頭 + URL エンコードした相談文。これ未満)。
#: Windows の ``QDesktopServices.openUrl`` は ShellExecute に URL を渡す。そこで扱える URL は約 2,083 字
#: (INTERNET_MAX_URL_LENGTH)までと広く言われていて、超えると開けないか、黙って切れる。この機械では確かめていない
#: (確かめるには本物のブラウザを開く事になる)。実機の上限に頼らないよう、余裕を見た 2,000 字にする。日本語は
#: 1 字が 9 字ぶんになるので、日本語の相談文はほぼ全部がこの上限を超える(= コピーして貼る流れになる)。
URL_MAX_WINDOWS = 2000
#: Windows 以外(macOS / Linux)での上限(これ未満)。URL はコマンドの引数として既定のブラウザへ渡るので、効くのは
#: ブラウザと行き先のサービスが受ける長さ。公開サイトの「?」が使っている値と同じ 6,000 字。
URL_MAX_OTHER = 6000
#: 貼る文そのものの字数の上限(長い物は先頭から。切った事と字数は相談文と窓の注記に出る)。相談文は利用者が AI の
#: 入力欄に貼る物なので、欄が受ける長さに収める(op の説明の実物は最長で 7,300 字ほど。Program は 16,000 字 = 400 行ほど)。
PASTE_MAX = {"op": 8000, "error": 4000, "program": 16000, WINDOW: 8000}
#: 手元のパスを置き換えた印。パスは「印 + ``/`` + ファイル名」になる(フォルダ名・利用者名は残さない)。
PATH_MARK = "<…>"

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
        "general": ("画像処理ライブラリ Fullseye({ident})で、次の課題にどう取り組めるかを教えてください。\n課題: {q}{masked}\n\n"
                    "用途別の索引 {cap} と op の索引 {ops} を読み、そこに書かれている内容だけを根拠に、"
                    "(1) 使う op の組み合わせと順番、(2) 限界と注意、(3) 参考にしたページの URL を答えてください。"
                    "文書に無いことは「文書に無い」と答え、数字や op の名前を推測で作らないでください。"
                    "ページを読めない場合は、推測で答えずに「ページを読めない」と答えてください。{answer}"),
        "op": ("画像処理ライブラリ Fullseye({ident})の op「{op}」について教えてください。\n質問: {q}{masked}\n\n"
               "Fullseye の GUI「Fullseye Studio」が手元に持っている、この op の説明を下に貼ります。\n"
               "{fence}\n{pasted}\n{fence}\n{rule}"),
        "error": ("画像処理ライブラリ Fullseye({ident})の GUI「Fullseye Studio」で、エラーが出ました。\n"
                  "質問: {q}{masked}\n\n出たエラーの文を下に貼ります{where}。\n{fence}\n{pasted}\n{fence}\n{rule}"),
        "program": ("画像処理ライブラリ Fullseye({ident})の GUI「Fullseye Studio」の Program 欄に書いた文面について"
                    "教えてください。\n質問: {q}{masked}\n\nProgram 欄の文面を下に貼ります{syntax}。\n"
                    "{fence}\n{pasted}\n{fence}\n{rule}"),
        "rule": ("上に貼った文だけを根拠に答えてください。そこに書いていないことは「書いていない」と答え、"
                 "数字や op の名前を推測で作らないでください。ほかの op を挙げるときは、op の索引 {ops} か"
                 "用途別の索引 {cap} に載っている名前だけにし、読めない場合は挙げないでください。{answer}"),
        "window": ("画像処理ライブラリ Fullseye({ident})の、結果を見る窓について教えてください。\n質問: {q}{masked}\n\n"
                   "この窓について Fullseye が手元で知っている事を下に貼ります。\n{fence}\n{pasted}\n{fence}\n{rule}"),
        "where": "(Program 欄の {line} 行目)",
        "syntax_pipeline": ("(Fullseye Studio のパイプラインの書き方。ふつう 1 行に op 1 つで、"
                            "かっこの中の 2 つの数は、その op のつまみ a・b の値 0〜1)"),
        "syntax_python": "(Python)",
        "q_op": "この op は何をするもので、どう使いますか。つまみ(引数)の意味と注意点も教えてください。",
        "q_error": "このエラーの原因と直し方を教えてください。",
        "q_window": "この窓で何ができますか。次に何を見ればよいかも教えてください。",
        "q_program": "この文面は何をしていますか。概要と、直したほうがよい所を教えてください。",
        "no_help": "(Studio の手元に、この op の説明の文がありません)",
        "cut": "(長いので、先頭の {n} 字までで切りました。この先は貼っていません。続きを推測しないでください)",
        "file": "ファイル",
        "unnamed": "\n(この文の中の手元のファイルは、フォルダ名とファイル名を伏せて「<…>/ファイル」と書いてあります)",
        "masked": "\n(この文の中の手元のファイルのパスは、フォルダ名を伏せて「<…>/ファイル名」と書いてあります)",
    },
    "en": {
        "general": ("How can I approach the following task with Fullseye, an image-processing library ({ident})?\n"
                    "Task: {q}{masked}\n\n"
                    "Read the capability index {cap} and the operator index {ops}, and answer only from what they say: "
                    "(1) which operators to chain, in order, (2) limits and caveats, (3) the URLs of the pages you used. "
                    "If the docs do not cover it, say so; do not invent numbers or operator names. "
                    "If you cannot open these pages, say that you cannot read them instead of guessing. {answer}"),
        "op": ("I have a question about the operator \"{op}\" of Fullseye, an image-processing library ({ident}).\n"
               "Question: {q}{masked}\n\n"
               "Below is the description of this operator that Fullseye Studio (the GUI of Fullseye) has on this "
               "machine.\n{fence}\n{pasted}\n{fence}\n{rule}"),
        "error": ("Fullseye Studio, the GUI of the image-processing library Fullseye ({ident}), reported an error.\n"
                  "Question: {q}{masked}\n\nBelow is the text of the error{where}.\n{fence}\n{pasted}\n{fence}\n{rule}"),
        "program": ("I have a question about the text in the Program panel of Fullseye Studio, the GUI of the "
                    "image-processing library Fullseye ({ident}).\nQuestion: {q}{masked}\n\n"
                    "Below is the text of the Program{syntax}.\n{fence}\n{pasted}\n{fence}\n{rule}"),
        "rule": ("Answer only from the text pasted above. If something is not written there, say that it is not "
                 "written; do not invent numbers or operator names. If you name other operators, use only names "
                 "listed in the operator index {ops} or the capability index {cap}, and name none if you cannot "
                 "open them. {answer}"),
        "window": ("I have a question about a window that shows a result of Fullseye, an image-processing library "
                   "({ident}).\nQuestion: {q}{masked}\n\nBelow is what Fullseye knows about this window on this machine.\n"
                   "{fence}\n{pasted}\n{fence}\n{rule}"),
        "where": " (line {line} of the Program)",
        "syntax_pipeline": (" (the pipeline syntax of Fullseye Studio: usually one operator per line, and the two "
                            "numbers in brackets are the values, 0 to 1, of its knobs a and b)"),
        "syntax_python": " (Python)",
        "q_op": ("What does this operator do and how do I use it? "
                 "Please also explain its knobs (arguments) and caveats."),
        "q_error": "What causes this error and how do I fix it?",
        "q_window": "What can I do in this window, and what should I look at next?",
        "q_program": "What does this program do? Give an overview and point out anything that should be fixed.",
        "no_help": "(Studio has no description of this operator on this machine.)",
        "cut": ("(Cut here because of its length: only the first {n} characters are pasted. "
                "The rest is not pasted; do not guess it.)"),
        "file": "file",
        "unnamed": "\n(Local files in this message are written as <…>/file: folder names and file names were removed on purpose.)",
        "masked": ("\n(Local file paths in this message are written as <…>/name: "
                   "the folder names were removed on purpose.)"),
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


def _cut_at_boundary(text: str, n: int, lines_only: bool = False) -> str:
    """*text* の先頭 *n* 文字。近くに文か行の切れ目が在れば、そこまで戻す(文の途中で切ると、否定や数字の半分が落ちて
    意味が変わる)。戻るのは、失うのが 1 割(少なくとも 200 字)までのときだけ —— 短い 1 行の後に長い 1 行が続く文で、
    切れ目まで戻って数百字しか残らない、という事をしない。*lines_only*(Program 欄の文面)は行の切れ目だけを見る。"""
    part = text[:max(0, n)]
    at = max(part.rfind(mark) for mark in (("\n",) if lines_only else ("。", "\n", ". ")))
    if at > _BOUNDARY_FLOOR and len(part) - at <= max(200, n // 10):
        part = part[:at + 1]
    return part.rstrip()


def _fence(pasted: str) -> str:
    """貼る文を挟む区切りの行。貼る文の中に同じ行が在ると、どこまでが貼った文かが分からなくなるので、貼る文の中の
    「- だけの行」のどれよりも長くする(ふつうは ``---``)。"""
    longest = 0
    for ln in pasted.split("\n"):
        ln = ln.strip()
        if ln and not ln.strip("-"):
            longest = max(longest, len(ln))
    return "-" * max(3, longest + 1)


def _service(key) -> tuple:
    for row in SERVICES:
        if row[0] == key:
            return row
    raise AskError("service", "unknown AI service: %r (one of %s)" % (key, ", ".join(r[0] for r in SERVICES)))


# --------------------------------------------------------------------------- #
# 手元のパスを落とす
# --------------------------------------------------------------------------- #
#: 落とさない物: Web の URL(``https://…`` など。``file:`` は手元のパスなので、ここには入れない)。
_WEB_URL = re.compile(r"(?<![A-Za-z0-9+.\-])(?!file:)[A-Za-z][A-Za-z0-9+.\-]+://[^\s<>\"'`]+", re.I)
#: 利用者名のフォルダの親(小文字)。この直後の名前は、ファイル名の位置に在っても残さない。
_USER_ROOTS = ("users", "home", "documents and settings")
#: 字の後ろに続く「/」は割り算・URL の途中・相対パスの途中・語の並び(``a/b``、``幅/高さ/奥行き``)。パスの頭には
#: しない(ASCII でない字は、結合文字も含めて全部「字」に数える。その後ろの「/」は、下の決まった頭の時だけパス)。
_NOT_BEFORE = r"(?<![\w.~/\\)\]}>%*+\-\u0080-\U0010ffff])"
#: パスの頭。前から順に: ``file:`` の URL / 長いパスの頭 / UNC(逆斜線。頭の逆斜線は、続く区切りの 2 倍の数: 正規表現の
#: ``\\bfoo\\b`` を UNC と見ない)/ UNC(斜線)/ ドライブつき / ``~`` 始まり / POSIX の絶対パス(字の後ろは、決まった頭だけ)。
_START = re.compile(
    r"(?P<file>(?<![A-Za-z0-9])file:(?:[\\/]+|(?=[A-Za-z]:[\\/])))"
    r"|(?P<dev>(?<![\w\\/])(?:\\\\[?.]\\(?!\\)|\\\\\\\\[?.]\\\\(?!\\)))"
    r"|(?P<unc>(?<![\w\\/.~\-])(?:\\\\(?=[A-Za-z0-9][\w.$\-]+\\(?![\\\s]))"
    r"|\\\\\\\\(?=[A-Za-z0-9][\w.$\-]+\\\\(?![\\\s]))))"
    r"|(?P<unc_slash>(?<![\w\\/.~:\-])//(?=[A-Za-z0-9][\w.$\-]+/[^\s/]+/))"
    r"|(?P<drive>(?<![A-Za-z0-9_%])[A-Za-z]:[\\/]+(?=[^\s\\/\"<>|*?]))"
    r"|(?P<home>(?<![\w.~/\\\-])~(?:[A-Za-z_][\w.\-]*)?[\\/]+(?=[^\s\\/]))"
    r"|(?P<posix>" + _NOT_BEFORE + r"/(?=[A-Za-z._][\w.\-]*/))"
    r"|(?P<posix_cjk>(?<=[^\x00-\x7f])/(?=(?:home|Users|mnt|tmp|var|etc|usr|opt|root|srv|media|Volumes|private|run)/))",
    re.I)
_DRIVE_AT = re.compile(r"[A-Za-z]:[\\/]+")
_FIRST_SEGMENT = re.compile(r"[^\s\\/\"<>|*?']*")
#: 引用符で囲まれていないパスは、ここで終わる(Windows のファイル名に使えない字と、タブ)。
_TERMINATOR = re.compile(r"[\"<>|*?\t]")
#: 開く引用符 → 閉じる引用符。パスの直前に在れば、閉じる引用符までがパス(空白を含んでいてよい)。
_QUOTES = {"'": "'", '"': '"', "`": "`", "「": "」", "『": "』", "“": "”", "‘": "’", "«": "»"}
_EXT_THEN_TEXT = re.compile(r"\.[A-Za-z0-9_]{1,10}(?=[\s:;,)\]}'\"])")
_CLAUSE = re.compile(r"[:;,]\s")
_NAME_END = re.compile(r"[\s:;,)\]}'\"]|$")


def _looks_like_a_folder(segment: str) -> bool:
    """「/」の前の *segment* が、フォルダ名らしいか。らしくなければ、パスはその前で終わっていて、後ろは文の続き
    (``x.png: expected a/b`` の ``a/b`` を、パスの続きとして食べない)。"""
    if not segment:
        return True                                          # 「//」: 区切りが重なっているだけ
    if segment != segment.lstrip():
        return False                                         # 区切りの直後が空白: 文が始まっている
    if _EXT_THEN_TEXT.search(segment) or _CLAUSE.search(segment):
        return False                                         # 「x.png could not …」「x: see a」: 名前の後に文が続いている
    return len(segment.split()) <= 3                         # 語が 4 つ以上並ぶ: 文


def _parent_name(line: str, start: int, end: int, before: str = "") -> str:
    """``line[start:end]`` の、最後の名前(小文字)。名前が無ければ *before*。後ろから 1 つだけ読む。"""
    while end > start and line[end - 1] in "\\/":
        end -= 1
    first = end
    while first > start and line[first - 1] not in "\\/":
        first -= 1
    return line[first:end].lower() if first < end else before


def _closing_quote(line: str, start: int, close: str) -> int:
    """*start* 以降で、閉じる引用符の位置(無ければ -1)。直後が名前の続きらしい字なら、名前の中のアポストロフィ。"""
    at = line.find(close, start)
    while at >= 0:
        nxt = line[at + 1:at + 2]
        if not (nxt.isalnum() or nxt in ("_", "\\", "/", "-")) or close not in ("'", "’"):
            return at
        at = line.find(close, at + 1)
    return -1


def _hide_in_line(line: str) -> tuple:
    """1 行の中の手元のパスを ``<…>/ファイル名`` にする。返すのは ``(行, 落としたパスの数)``。"""
    if "/" not in line and "\\" not in line:
        return line, 0
    urls = [m.span() for m in _WEB_URL.finditer(line)]
    starts, k = [], 0
    for m in _START.finditer(line):                          # どちらも前から順に並ぶ
        while k < len(urls) and urls[k][1] <= m.start():
            k += 1
        if k == len(urls) or m.start() < urls[k][0]:
            starts.append(m)
    if not starts:
        return line, 0
    out, pos, count, k = [], 0, 0, 0
    closing, stops = {}, (0, -1)                             # 前に探した所と、見つけた所。その間は探し直さない(長い行で 2 乗の時間になる)
    for i, m in enumerate(starts):
        if m.start() < pos:
            continue                                         # 前のパスの中だった
        root_end = m.end()
        windows = m.lastgroup in ("drive", "dev") or "\\" in m.group(0)
        if m.lastgroup in ("file", "dev"):                   # file: の URL・長いパスの頭: 続くドライブまでが頭
            drive = _DRIVE_AT.match(line, root_end)
            if drive:
                root_end, windows = drive.end(), True
        elif m.lastgroup == "drive":
            # 書式の文字列("x:" + 改行の表記 など)を、できるだけパスと見ない: 最初の名前が 1 字で、そこで文字列が終わる
            first = _FIRST_SEGMENT.match(line, root_end)
            if len(first.group(0)) <= 1 and line[first.end():first.end() + 1] in ("", "'", '"', "`"):
                continue
        close = _QUOTES.get(line[m.start() - 1:m.start()]) if m.start() > 0 else None
        quoted_end = -1
        if close:
            since, quoted_end = closing.get(close, (len(line) + 1, -1))
            if root_end < since or 0 <= quoted_end < root_end:
                quoted_end = _closing_quote(line, root_end, close)
                closing[close] = root_end, quoted_end
        if quoted_end >= 0:                                  # 引用符の中: 閉じる引用符までがパス
            limit = quoted_end
            body = line[root_end:limit]
            last = max(body.rfind("\\"), body.rfind("/"))
            dirs_end = root_end + last + 1
        else:
            limit = len(line)
            if not stops[0] <= root_end <= stops[1]:
                stop = _TERMINATOR.search(line, root_end)
                stops = root_end, stop.start() if stop else len(line)
            limit = stops[1]
            for j in range(i + 1, len(starts)):              # 同じ行の次のパス
                if starts[j].start() > root_end:
                    limit = min(limit, starts[j].start())
                    break
            while k < len(urls) and urls[k][0] <= root_end:  # 同じ行の後ろの URL
                k += 1
            if k < len(urls):
                limit = min(limit, urls[k][0])
            body = line[root_end:limit]
            # Windows のパス: 逆斜線は、行の中に在るかぎりパスの区切り(そこまで全部を落とす)。文の中に、パスでない
            # 逆斜線はまず無い。POSIX のパス(/ や ~/ で始まる)では、逆斜線を区切りに数えない。
            at = body.rfind("\\") + 1 if windows else 0
            parent = _parent_name(line, m.start(), root_end + at)
            while True:                                      # 「/」は、前がフォルダ名らしい間だけ
                nxt = body.find("/", at)
                if nxt < 0:
                    break
                if parent not in _USER_ROOTS and not _looks_like_a_folder(body[at:nxt]):
                    break                                    # 利用者名の位置は、文らしく見えても落とす(残さない側へ倒す)
                parent = _parent_name(body, at, nxt, parent)
                at = nxt + 1
            dirs_end = root_end + at
        rest = line[dirs_end:limit]
        end = dirs_end
        if (_parent_name(line, m.start(), dirs_end) if quoted_end >= 0 else parent) in _USER_ROOTS:
            # パスの最後が利用者名(…/Users/<名前>): ファイル名として残さない
            end = limit if quoted_end >= 0 else dirs_end + _NAME_END.search(rest).start()
            mark = PATH_MARK
        elif rest and not rest[0].isspace():
            mark = PATH_MARK + "/"
        else:
            mark = PATH_MARK
        out.append(line[pos:m.start()])
        out.append(mark)
        pos = end
        count += 1
    out.append(line[pos:])
    return "".join(out), count


def _hide(text: str) -> tuple:
    """``(手元のパスを落とした文, 落とした数)``。*text* は整えた後の文(改行は ``\\n``)。"""
    if "/" not in text and "\\" not in text:
        return text, 0
    lines, total = [], 0
    for line in text.split("\n"):
        line, n = _hide_in_line(line)
        lines.append(line)
        total += n
    return "\n".join(lines), total


def hide_local_paths(text) -> str:
    """*text* の中の、手元のファイルのパスを ``<…>/ファイル名`` にする(フォルダ名・利用者名を外へ出さない)。

    落とす物: ドライブつきのパス(``X:`` + ``\\`` か ``/``)、UNC(``\\\\server\\share\\…``)、``file:`` の URL、
    POSIX の絶対パス(``/home/…`` ``/Users/…`` ``/mnt/…`` ``/tmp/…`` など、区切りが 2 つ以上の物)、``~`` 始まり。
    文字列の表記で ``\\`` が 2 つずつになっている形も同じ。残すのはファイル名(最後の区切りの後ろ)だけ。パスの最後が
    利用者名のフォルダ(``…/Users/<名前>``)なら、それも残さない。

    落とさない物: Web の URL(``https://…``)、``a/b`` のような割り算、相対パス、op の引数。

    決め方(1 行ずつ):

    * 引用符(``'`` ``"`` `````` ``「」`` など)の直後から始まるパスは、閉じる引用符まで(空白を含んでいてよい)。
    * 引用符の無いパスは、``\\`` が行の中に在るかぎり全部がパスの区切り。``/`` は、その前がフォルダ名らしい間だけ
      (``x.png: expected a/b`` の ``a/b`` は食べない)。同じ行の次のパス・URL の手前で終わる。
    * 迷ったら落とす側へ倒す(``"x:\\t"`` のような書式の文字列がパスに見える事がある。利用者名の位置の名前は、文らしく
      見えても落とす)。相対パス(``data\\x.png``)は落とさない。"""
    return _hide(_clean(text))[0]


# --------------------------------------------------------------------------- #
# 相談文
# --------------------------------------------------------------------------- #
_FILE_TYPES = ("png|jpe?g|jpe|jp2|bmp|dib|tiff?|gif|webp|pgm|ppm|pnm|pbm|pfm|exr|hdr|raw|dng|dcm|dicom|nii|gz|npy|npz|mat|h5|hdf5|csv|tsv|txt|log|json|ya?ml|xml|toml|ini|py|"
               "ipynb|hdev|hobj|tup|reg|ply|pcd|obj|stl|off|las|laz|xyz|mp4|avi|mov|mkv|webm|mpe?g|wav|flac|mp3|pdf|docx?|xlsx?|pptx?|zip|onnx|pth?|fsp|html?|svg")
_PATH_NAME = re.compile(re.escape(PATH_MARK) + r"/(?:[^\n\"'`<>|:;,」』”’»]*?\.[A-Za-z0-9_]{1,10}(?=[\s:;,)\]}\"'`」』”’»。、]|\.?$)"
                        r"|[^\n\"'`<>|:;,」』”’»。、]+)", re.M)
_QUOTED_NAME = re.compile(r"([\"'`「『“‘«])([^\n\"'`「」『』“”‘’«»/\\]*\.(?:%s))(?=[\"'`」』”’»])" % _FILE_TYPES, re.I)
#: 空白の無い、名前になり得る字の並び(次の 1 字まで)と、その中の拡張子。並びの頭からしか名前は始まらないので、並びごとに 1 度だけ見る
#: (1 つの式で書くと、並びの 1 字ごとに終わりまで読み直し、長い並びで長さの 2 乗の時間がかかる)。
_BARE_RUN = re.compile(r"[^\s\"'`「」『』“”‘’«»/\\:;,()\[\]{}<>|=]+")
_BARE_END = re.compile(r"\.(?:%s)(?![A-Za-z0-9_(])" % _FILE_TYPES, re.I)


def _hide_bare_names(text: str, mark: str) -> tuple:
    """知られた拡張子の付いた語を *mark* にする。``(文, 数)``。"""
    count = 0

    def change(run):
        nonlocal count
        ends = [m.end() for m in _BARE_END.finditer(text[run.start():run.end() + 1]) if m.start() > 0]
        if not ends:
            return run.group(0)
        count += 1
        return mark + run.group(0)[ends[-1]:]
    return _BARE_RUN.sub(change, text), count


def _hide_file_names(text: str, file: str) -> tuple:
    """``(ファイル名も伏せた文, 伏せた数)``。*text* は :func:`_hide` を通した文、*file* は名前の代わりに書く語。

    伏せる物: ``<…>/`` の後ろの名前、引用符の中のファイル名(空白を含んでいてよい)、知られた拡張子の付いた語。引用符も
    フォルダも無い、空白を含む名前(``Yamada Taro.png``)は、どこから名前か決められないので、最後の語だけになる。"""
    mark = PATH_MARK + "/" + file
    text, a = _PATH_NAME.subn(lambda _m: "\0", text)
    text, b = _QUOTED_NAME.subn(lambda m: m.group(1) + "\0", text)
    text, c = _hide_bare_names(text, "\0")
    return text.replace("\0", mark), a + b + c


def default_question(kind: str, lang: str = "en") -> str:
    """質問を空のままにしたときの質問(op・エラー・文面のとき。「概要と直し方を教えて」に当たる文)。課題からの
    ときは既定の質問が無いので空文字。"""
    if kind not in KINDS + (WINDOW,):
        raise AskError("kind", "unknown kind: %r (one of %s)" % (kind, ", ".join(KINDS)))
    return _lang_text(lang).get("q_" + kind, "")


class Prompt(str):
    """相談文(``str`` そのもの)。組み立てた部品を覚えている。

    ``kind`` / ``lang`` / ``question``(整えた後の質問。空だった時は既定の質問)/ ``pasted``(区切りの行の間に貼った文。
    課題からの時は空)/ ``fence``(その区切りの行)/ ``cut``(貼る文を :data:`PASTE_MAX` で切ったか)/
    ``paths_hidden``(``<…>/ファイル名`` に置き換えた手元のパスの数)/ ``names_hidden``(伏せたファイル名の数)。"""

    def __new__(cls, text, *, kind, lang, question, pasted, fence, cut, paths_hidden, names_hidden=0):
        self = super().__new__(cls, text)
        self.kind, self.lang, self.question, self.pasted = kind, lang, question, pasted
        self.fence, self.cut, self.paths_hidden, self.names_hidden = fence, cut, paths_hidden, names_hidden
        return self


def build_prompt(kind, lang, question, *, op=None, op_help=None, error=None, program=None, line=None,
                 syntax=None, window=None, names=False) -> Prompt:
    """相談文を作る。*kind*: ``general``(課題から)/ ``op``(選んでいる op)/ ``error``(いまのエラー)/
    ``program``(Program 欄の文面)。*lang* は Studio の UI の言語。

    * ``general``: *question* が要る(空なら :class:`AskError` ``question``)。貼る文は無く、公開サイトの索引を読ませる。
    * ``op``: *op*(名前)が要る。*op_help* は Studio が手元に持つ説明の文(HTML を落とした文。空なら「説明の文が
      ありません」と書く)。
    * ``error``: *error*(エラーの文)が要る。*line* は Program 欄の行番号(分かるときだけ)。
    * ``program``: *program*(文面)が要る。*syntax* は ``"python"`` / ``"pipeline"``(分かるときだけ)。

    * *names*: エラーの文の中のファイル名も渡すか。既定では伏せる(人や取引先の名前が入っている事がある)。Program 欄の文面は
      人が自分で選んで渡す物なので、名前は伏せない(窓がそう書く)。
    * ``window``: *window*(結果の窓について知っている事の文)が要る。

    質問が空なら :func:`default_question`。質問は 1 行にして :data:`QUESTION_MAX` 字まで。貼る文は、その *kind* の
    物だけが入る(Program 欄の文面は ``program`` の時にだけ入る)。

    **入る文は全部、手元のパスを落としてから入る**(:func:`hide_local_paths`。質問・op の名前・貼る文)。落とした
    数は ``paths_hidden``。1 つでも落としたら、その事を相談文に 1 行書く。"""
    if kind not in KINDS + (WINDOW,):
        raise AskError("kind", "unknown kind: %r (one of %s)" % (kind, ", ".join(KINDS)))
    lang = str(lang or "en")
    t = _lang_text(lang)
    q, hidden = _hide(_one_line(question))
    if len(q) > QUESTION_MAX:
        q = q[:QUESTION_MAX].rstrip() + "…"
    q = q or t.get("q_" + kind, "")
    name, where, how, pasted = "", "", "", ""
    if kind == "general":
        if not q:
            raise AskError("question", "a task needs a question")
    elif kind == "op":
        name, n = _hide(_one_line(op))
        hidden += n
        if not name:
            raise AskError("op", "no operator is given")
        pasted = _clean(op_help).strip() or t["no_help"]
    elif kind == "error":
        pasted = _clean(error).strip()
        if not pasted:
            raise AskError("error", "no error text is given")
        if isinstance(line, int) and not isinstance(line, bool) and line > 0:
            where = t["where"].replace("{line}", str(line))
    elif kind == WINDOW:
        pasted = _clean(window).strip()
        if not pasted:
            raise AskError("window", "nothing is known about the window")
    else:
        pasted = _clean(program).strip("\n").rstrip()
        if not pasted.strip():
            raise AskError("program", "the Program text is empty")
        how = t.get("syntax_" + str(syntax), "")
    cut, unnamed = False, 0
    if pasted:
        pasted, n = _hide(pasted)                            # 切る前に落とす(切り口にパスの半分を残さない)
        hidden += n
        if kind == "error" and not names:
            pasted, unnamed = _hide_file_names(pasted, t["file"])
        limit = PASTE_MAX[kind]
        if len(pasted) > limit:
            pasted = (_cut_at_boundary(pasted, limit, lines_only=(kind == "program")) + "\n"
                      + t["cut"].replace("{n}", str(limit)))
            cut = True
    fence = _fence(pasted)
    cap, ops = DOCS.get(lang, DOCS["en"])
    fixed = {"ident": IDENT, "cap": SITE + cap, "ops": SITE + ops, "answer": _ANSWER.get(lang, _ANSWER["en"])}
    values = dict(fixed, q=q, op=name, pasted=pasted, fence=fence, where=where, syntax=how,
                  masked=t["unnamed"] if unnamed else t["masked"] if hidden else "", rule=_fill(t["rule"], fixed))
    return Prompt(_fill(t[kind], values), kind=kind, lang=lang, question=q, pasted=pasted, fence=fence, cut=cut,
                  paths_hidden=hidden, names_hidden=unnamed)


# --------------------------------------------------------------------------- #
# 「開く」で開く URL
# --------------------------------------------------------------------------- #
def _platform() -> str:
    """いまの OS(``sys.platform``)。試験はここを差し替える。"""
    return sys.platform


def url_max(platform=None) -> int:
    """「開く」に渡せる URL の長さの上限(これ未満)。*platform* は ``sys.platform`` の値(渡さなければ、いまの OS)。
    Windows は :data:`URL_MAX_WINDOWS`、ほかは :data:`URL_MAX_OTHER`。"""
    name = str(platform if platform is not None else _platform()).lower()
    return URL_MAX_WINDOWS if name.startswith(("win", "cygwin", "msys")) else URL_MAX_OTHER


def ask_url(service, prompt) -> str:
    """質問つきの URL(*service* は :data:`SERVICES` の鍵。知らない値は :class:`AskError` ``service``)。載せるのは
    相談文の全文で、**切らない**。ASCII だけ(``&`` ``#`` ``+`` も ``%XX`` にする: 生のままだと、そこで質問が切れる)。
    長さは見ない —— 開ける長さかどうかは :func:`link_for` が決める。"""
    row = _service(service)
    return row[3] + quote(_clean(prompt), safe="")


def link_for(service, prompt, platform=None) -> tuple:
    """「開く」で開く URL と、相談文の全文がそこに載っているか: ``(url, whole)``。

    * 全文つきの URL が上限(:func:`url_max`)未満なら ``(質問つきの URL, True)``。
    * 収まらなければ ``(サービスの入口の URL, False)``。質問は URL に載らない: 窓は相談文の全文をクリップボードへ
      写して、開いた画面に貼り付けてもらう。**切った相談文を URL に載せる事はしない**(切れた説明で AI に答えさせない)。"""
    row = _service(service)
    url = ask_url(row[0], prompt)
    if len(url) < url_max(platform):
        return url, True
    return row[2], False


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


def plain_help(html_text) -> str:
    """op のヘルプの HTML を、相談文に貼る文にする。

    * 絵(``<img>``)は落とす。手元のファイルを指す物(``file:///…`` や、文の中のフルパス)は、最後に
      :func:`hide_local_paths` でファイル名だけにする(**手元のパスを外へ出さない**)。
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
    return _hide("\n".join(out).replace("\x00", ""))[0].strip()
