# -*- coding: utf-8 -*-
"""Studio の「?」(AI に聞く、2026-11-30)。公開サイト https://furuse.work/ の「?」と同じ考え方を Studio に入れた便。

作者の言葉(2026-11-29):「この「?機能」は Studio にもあると良いかもね」。

守る事(ここで確かめる事):

1. 論理(``studio_ask``。Qt なし): 4 つの文脈 × UI の全言語で、相談文に Fullseye の名乗り・貼った文・質問が入る /
   利用者の文の中の波括弧や ``%`` が壊れない / URL は 6,000 字未満で、切るのは貼った文の後ろから(質問は残る)、
   切った事が書かれる / サロゲートの片割れを残さない / 知らない文脈・サービスは例外 / 表は公開サイトと同じ。
2. 窓(``studio_ask_qt``。offscreen): **開いただけ・文脈を変えただけ・質問を打っただけでは、外へは何も出ない**
   (URL を開く口もクリップボードも呼ばれない)/「コピー」は下見と同じ文をクリップボードへ / 「開く」は口を 1 回だけ、
   選んだサービスの URL で / Program 欄の文面は、その文脈を選んだ時にだけ相談文に入る / 日本語の UI に英語が残らない。
3. 入口: Help のアクション・上の帯の「?」・op の一覧と Problems 欄の右クリック。

URL を開く口は ``studio_ask_qt.OPEN_URL_HOOK`` に差し替える(ブラウザは開かない・外へ通信しない)。
"""
import ast
import importlib.util
import json
import os
import re
import time
from urllib.parse import unquote

import pytest

import studio
import studio_ask as ask

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANGS = ("en", "ja", "zh", "tw", "ko", "de", "hi")
_CJK = re.compile("[\u3040-\u30ff\u4e00-\u9fff]")
_SURROGATE = re.compile("[\ud800-\udfff]")
_TAG_LEFT = re.compile(r"</?(?:p|div|span|a|code|b|i|em|h[1-6]|img|table|tr|td|th|pre|ul|ol|li|br|hr)\b[^<>]*>")
HELP = "median   [image → image]\nknob a — kernel size\n\nA rank filter. It keeps edges better than a blur."
ERROR = "line 3: unknown op 'not_an_op'"
PROGRAM = "gaussian (0.4, 0.5)\n    otsu (0.5, 0.5)"
QUESTION = "Why does it change nothing?"
CASES = {
    "general": {},
    "op": {"op": "median", "op_help": HELP},
    "error": {"error": ERROR, "line": 3},
    "program": {"program": PROGRAM, "syntax": "pipeline"},
}
PASTED = {"op": HELP, "error": ERROR, "program": PROGRAM}


def _block(text):
    """相談文の ``---`` の間(貼った文)。"""
    first = text.index("\n---\n") + 5
    return text[first:text.rindex("\n---\n")]


# --------------------------------------------------------------------------- #
# 1. 論理(Qt なし)                                                              #
# --------------------------------------------------------------------------- #
def test_the_logic_module_imports_nothing_but_the_standard_library():
    with open(os.path.join(ROOT, "studio_ask.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            mods.add((node.module or "").split(".")[0])
    assert mods == {"__future__", "html", "re", "urllib"}, mods      # Qt も、通信する部品も import しない


def test_the_languages_are_the_ui_languages_of_studio():
    assert sorted(studio.LANGUAGES) == sorted(LANGS)
    assert sorted(ask.DOCS) == sorted(LANGS)
    assert ask.KINDS == ("general", "op", "error", "program")


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("kind", ask.KINDS)
def test_prompt_names_fullseye_and_carries_the_pasted_text_and_the_question(kind, lang):
    p = ask.build_prompt(kind, lang, QUESTION, **CASES[kind])
    assert isinstance(p, str) and p.kind == kind and p.lang == lang
    first = p.split("\n")[0]
    assert "Fullseye" in first and ask.IDENT in first             # 先頭で名乗る(サイト・GitHub・PyPI)
    assert "https://furuse.work/" in p and "GitHub: furuse-kazufumi/fullseye" in p and "PyPI: fullseye" in p
    assert p.count(QUESTION) == 1 and p.question == QUESTION
    cap, ops = ask.DOCS[lang]
    assert ask.SITE + cap in p and ask.SITE + ops in p            # 公開サイトの索引(用途別・op の一覧)
    if kind == "general":
        assert p.pasted == "" and "\n---\n" not in p
    else:
        assert _block(p) == PASTED[kind] == p.pasted              # 貼った文は ``---`` の間に、そのまま
        rule = p[p.rindex("\n---\n"):]
        assert ("書いていない" in rule) if lang == "ja" else ("not written" in rule and "do not invent" in rule)
    if kind == "op":
        assert "median" in first
    if kind == "error":
        assert ("3 行目" in p) if lang == "ja" else ("line 3 of the Program" in p)
    # 言語: ひな形は ja と en。ほかの言語は en のひな形に「その言語で答えてください」
    assert bool(_CJK.search(first)) == (lang == "ja")
    want = {"ja": "日本語で答えてください。", "en": "Answer in English.", "zh": "Answer in Simplified Chinese",
            "tw": "Answer in Traditional Chinese", "ko": "Answer in Korean", "de": "Answer in German",
            "hi": "Answer in Hindi"}[lang]
    assert want in p.split("\n")[-1]


def test_a_language_the_table_does_not_know_gets_the_english_prompt():
    p = ask.build_prompt("op", "fr", "", op="median", op_help=HELP)
    assert "Answer in English." in p and ask.SITE + "ops/INDEX.en.html" in p


@pytest.mark.parametrize("kind", ask.KINDS)
def test_braces_and_percent_signs_of_the_user_survive(kind):
    q = "100% of {q} and {pasted} and {rule} with %s %d {0} {} }{"
    payload = {"op": {"op": "o{p}", "op_help": "help {q} {rule} 50%s %(x)d {"},
               "error": {"error": "KeyError: '{q}' at 5% {rule}"},
               "program": {"program": "x = '{q} %s' % {'a': 1}\nprint(f'{x}')  # {rule} {pasted}"},
               "general": {}}[kind]
    p = ask.build_prompt(kind, "en", q, **payload)
    assert p.count(q) == 1
    for value in payload.values():
        assert p.count(value) == 1, value
    assert "Answer in English." in p                               # ひな形の穴は埋まっている
    assert not re.search(r"\{(ident|cap|ops|answer|where|syntax)\}", p)
    u = ask.ask_url("gpt", p)
    assert unquote(u[len("https://chatgpt.com/?q="):]) == p


def test_only_the_payload_of_the_chosen_kind_goes_in():
    everything = {"op": "median", "op_help": "HELP-TOKEN", "error": "ERROR-TOKEN", "line": 7,
                  "program": "PROGRAM-TOKEN", "syntax": "python"}
    seen = {kind: ask.build_prompt(kind, "en", "q?", **everything) for kind in ask.KINDS}
    own = {"general": (), "op": ("HELP-TOKEN",), "error": ("ERROR-TOKEN",), "program": ("PROGRAM-TOKEN",)}
    for kind, p in seen.items():
        for token in ("HELP-TOKEN", "ERROR-TOKEN", "PROGRAM-TOKEN"):
            assert (token in p) == (token in own[kind]), (kind, token)
    assert "(Python)" in seen["program"] and "(Python)" not in seen["op"]


def test_an_empty_question_asks_for_an_overview_and_a_fix_except_for_a_task():
    for lang in ("ja", "en"):
        for kind in ("op", "error", "program"):
            default = ask.default_question(kind, lang)
            assert len(default) > 10
            p = ask.build_prompt(kind, lang, "  \n ", **CASES[kind])
            assert p.question == default and p.count(default) == 1
        assert ask.default_question("general", lang) == ""
    assert "直し方" in ask.default_question("error", "ja") and "fix" in ask.default_question("error", "en")
    assert _CJK.search(ask.default_question("op", "ja")) and not _CJK.search(ask.default_question("op", "de"))


@pytest.mark.parametrize("kind, kw, code", [
    ("general", {}, "question"),
    ("op", {"op": "  ", "op_help": HELP}, "op"),
    ("error", {"error": " \n"}, "error"),
    ("program", {"program": "\n\n   \n"}, "program"),
])
def test_what_is_missing_is_refused_with_its_name(kind, kw, code):
    with pytest.raises(ask.AskError) as e:
        ask.build_prompt(kind, "en", "", **kw)
    assert e.value.code == code and isinstance(e.value, ValueError)


def test_unknown_kind_and_service_are_refused():
    for call in (lambda: ask.build_prompt("exhibit", "en", "q"), lambda: ask.default_question("x")):
        with pytest.raises(ask.AskError) as e:
            call()
        assert e.value.code == "kind"
    p = ask.build_prompt("general", "en", "q")
    for call in (lambda: ask.ask_url("bing", p), lambda: ask.url_text(p, "bing"), lambda: ask.ask_url(None, p)):
        with pytest.raises(ask.AskError) as e:
            call()
        assert e.value.code == "service"


def test_an_operator_without_a_description_says_so_instead_of_leaving_a_hole():
    for lang, word in (("ja", "説明の文がありません"), ("en", "no description")):
        p = ask.build_prompt("op", lang, "", op="mystery", op_help="  ")
        assert word in _block(p)


def test_the_question_is_one_line_of_at_most_300_characters():
    p = ask.build_prompt("general", "en", "  first\n\nsecond\tthird  ")
    assert p.question == "first second third"
    long = "x" * 299 + "yz" + "w" * 50
    p = ask.build_prompt("general", "en", long)
    assert p.question == "x" * 299 + "y" + "…" and len(p.question) == ask.QUESTION_MAX + 1


def test_a_very_long_paste_is_cut_from_its_end_and_says_so():
    lines = ["line %05d of the help." % i for i in range(2000)]      # 22 字 × 2000 行
    p = ask.build_prompt("op", "en", "", op="median", op_help="\n".join(lines))
    body = _block(p).split("\n")
    assert p.cut and body[-1] == "(Cut here because of its length. The rest is not pasted; do not guess it.)"
    kept = body[:-1]
    assert 300 < len(kept) < 2000 and kept == lines[:len(kept)]     # 先頭から、行の切れ目で
    assert len("\n".join(kept)) <= ask.PASTE_MAX["op"]
    short = ask.build_prompt("op", "en", "", op="median", op_help=HELP)
    assert not short.cut


# ---- URL ----
def test_services_are_the_three_of_the_public_site():
    assert [(k, n) for k, n, _h, _q in ask.SERVICES] == [("pplx", "Perplexity"), ("gpt", "ChatGPT"),
                                                         ("claude", "Claude")]
    heads = {"pplx": "https://www.perplexity.ai/search?q=", "gpt": "https://chatgpt.com/?q=",
             "claude": "https://claude.ai/new?q="}
    p = ask.build_prompt("general", "ja", "傷を見つけたい")
    for key, _name, home, query in ask.SERVICES:
        assert query == heads[key] and query.startswith(home.rstrip("/")[:20])
        u = ask.ask_url(key, p)
        assert u.startswith(heads[key]) and u.isascii() and " " not in u
        assert unquote(u[len(heads[key]):]) == p                 # 収まる文は、そのまま載る


def test_the_tables_are_the_ones_the_public_site_uses():
    spec = importlib.util.spec_from_file_location("gen_view2026_pages_studio_ask",
                                                  os.path.join(ROOT, "tools", "gen_view2026_pages.py"))
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    assert tuple(gen.ASK_SERVICES) == ask.SERVICES
    assert gen.ASK_IDENT == ask.IDENT and gen.ASK_SITE == ask.SITE
    assert {lang: gen.ASK_DOCS[lang] for lang in LANGS} == ask.DOCS
    assert gen.ASK_QUESTION_MAX == ask.QUESTION_MAX and gen.ASK_URL_QUESTION_MAX == ask.URL_QUESTION_MAX


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("kind", ("op", "error", "program"))
def test_a_long_paste_is_cut_from_its_end_in_the_link_and_the_question_stays(kind, lang):
    sentence = "これは貼る文の 1 文です。" if lang == "ja" else "This is one sentence of the pasted text. "
    count = 3900 // (len(sentence) + 6)                              # どの文脈の貼る文の上限(PASTE_MAX)よりも短く
    long = "".join("%s[%04d]" % (sentence, i) for i in range(count))
    assert 3500 < len(long) < min(ask.PASTE_MAX.values())
    key = {"op": "op_help", "error": "error", "program": "program"}[kind]
    p = ask.build_prompt(kind, lang, QUESTION, **dict(CASES[kind], **{key: long}))
    assert not p.cut and _block(p) == long                         # コピーする相談文は全文
    for service, _name, _home, head in ask.SERVICES:
        u = ask.ask_url(service, p)
        assert len(u) < ask.URL_MAX and u.startswith(head) and u.isascii()
        text = unquote(u[len(head):], errors="strict")
        assert text == ask.url_text(p, service) != p
        assert text.count(QUESTION) == 1                           # 質問は残る
        body = _block(text).split("\n")
        note = body[-1]
        assert ("リンクに収まる長さ" in note) if lang == "ja" else ("Cut here to fit in a link" in note)
        part = "\n".join(body[:-1])
        assert len(part) > 200 and long.startswith(part)           # 切るのは後ろから(先頭はそのまま)
        assert text.startswith(p[:p.index("\n---\n") + 5])           # 貼る文より前(名乗り・質問)は同じ
        assert text.endswith(p[p.rindex("\n---\n"):])              # 貼る文より後ろ(頼み方)も残る
        assert len(ask.ask_url(service, p)) > ask.URL_MAX - 700    # 入る分だけ載せている(切りすぎない)


def test_the_link_keeps_150_characters_of_the_question_and_the_copy_keeps_all():
    q = "あ" * 200
    p = ask.build_prompt("error", "ja", q, error=ERROR)
    assert q in p
    text = ask.url_text(p, "claude")
    assert "あ" * ask.URL_QUESTION_MAX + "…" in text and "あ" * (ask.URL_QUESTION_MAX + 1) not in text
    assert ERROR in text and len(ask.ask_url("claude", p)) < ask.URL_MAX


def test_no_half_of_a_surrogate_pair_is_left_anywhere():
    lone_q = "why \ud83d here"
    pair = "\ud83d\ude00"                                          # 2 つに分かれて届いた 1 文字
    p = ask.build_prompt("op", "en", lone_q, op="median", op_help="smile " + pair + " and \udc00 alone")
    assert not _SURROGATE.search(p)
    assert "why here" in p and "smile \U0001F600 and alone" in _block(p).replace("  ", " ")
    p.encode("utf-8")                                              # 片割れが残っていれば UnicodeEncodeError
    # 切り口: 絵文字だけの長い文を URL に収める(切った所に片割れができない)
    p = ask.build_prompt("program", "en", "", program="\U0001F600" * 3000)
    for service, _name, _home, head in ask.SERVICES:
        u = ask.ask_url(service, p)
        text = unquote(u[len(head):], errors="strict")
        assert len(u) < ask.URL_MAX and not _SURROGATE.search(text)
        kept = _block(text).split("\n")[0]
        assert len(kept) > 100 and set(kept) == {"\U0001F600"}
    # 部品の分からない文(ただの str)でも、収めて、切った事を書く
    plain = ask.url_text("\ud83d" + "x" * 9000)
    assert not _SURROGATE.search(plain) and plain.endswith("do not guess it.)")
    assert len(ask.ask_url("pplx", "y" * 9000)) < ask.URL_MAX


# ---- op のヘルプ(HTML)→ 貼る文 ----
def test_plain_help_drops_pictures_local_paths_and_in_app_links():
    html = ('<!-- generated --><style>p{color:red}</style>'
            '<h2 style="color:#f5a524">median &mdash; 2D <code>rank</code> op</h2>'
            '<p>• <b>Call</b>: <code>fullseye.apply(img, &quot;median&quot;, a=0.5)</code></p>'
            '<p><img src="file:///C:/Users/somebody/site-packages/studio_assets/op_help/fig/median.png" alt="x"></p>'
            '<p>▸ <a style="color:#17b8a6" href="https://furuse.work/ops/_fig/median.a.jpg">knob a</a> '
            'and <a href="op:gaussian">gaussian</a> or <a href="sample:median%280.5%29">try it</a></p>'
            '<pre>for y in rows:\n    if y &lt; 3:\n        keep(y)</pre>'
            '<table><tr><th>knob</th><th>role</th></tr><tr><td>a</td><td>size</td></tr></table>'
            '<p>see file:///C:/Users/somebody/notes.txt</p>')
    text = ask.plain_help(html)
    assert "<" not in text.replace("y < 3", "") and "color" not in text and "generated" not in text
    assert "file:" not in text and "somebody" not in text          # 手元のパスは外へ出さない
    assert ask.plain_help("<p>tb_range_profile: 段階の図, profile:/x</p>") == "tb_range_profile: 段階の図, profile:/x"
    assert "median — 2D rank op" in text and 'fullseye.apply(img, "median", a=0.5)' in text
    assert "knob a (https://furuse.work/ops/_fig/median.a.jpg)" in text   # Web のリンクは URL つきで残す
    assert "gaussian or try it" in text and "op:" not in text and "sample:" not in text
    assert "for y in rows:\n    if y < 3:\n        keep(y)" in text        # コードの字下げは保つ
    assert "knob | role\na | size" in text
    assert ask.plain_help("") == "" and ask.plain_help(None) == ""


def test_plain_help_of_every_shipped_2d_page_is_text_without_a_local_path():
    import api
    names = [r["name"] for r in api.list_ops()]
    assert len(names) >= 900
    here = os.path.dirname(os.path.abspath(studio.__file__)).replace(os.sep, "/")
    checked = 0
    for name in names:
        for lang in ("ja", "en"):
            if not studio.help_langs_available(name, "2d", "op"):
                continue
            text = ask.plain_help(studio.op_help_html(name, lang, None))
            checked += 1
            assert len(text) > 80 and name in text, (name, lang)
            assert "file:/" not in text and here not in text, (name, lang)      # 「…_profile: 」は op の名前
            assert not _TAG_LEFT.search(text), (name, lang, _TAG_LEFT.search(text).group(0))
    assert checked >= 1800, checked


# --------------------------------------------------------------------------- #
# 2. 対訳(UI の全言語)                                                           #
# --------------------------------------------------------------------------- #
#: studio.py が ``tr()`` に通す入口の文(窓の中の文は studio_ask_qt.UI_STRINGS)。
ENTRY_STRINGS = (
    "Ask an AI…",
    "Hand a question about a task, an operator, an error or the Program to your own AI assistant "
    "(Studio itself sends nothing)",
    "Ask an AI — hand a question about a task, an operator, an error or the Program to your own AI assistant",
    "Ask an AI about this operator…",
    "Ask an AI about this error…",
)


def test_every_text_of_the_feature_is_translated_into_every_ui_language():
    import studio_ask_qt
    with open(os.path.join(ROOT, "studio_assets", "i18n.json"), encoding="utf-8") as f:
        table = json.load(f)
    strings, pending = table["strings"], table["pending_translation"]
    texts = tuple(studio_ask_qt.UI_STRINGS) + ENTRY_STRINGS
    assert len(texts) == len(set(texts)) >= 36
    holes = re.compile(r"%[sd]")
    for en in texts:
        assert en not in pending, en                               # 日本語だけの行にしない
        row = strings[en]
        assert sorted(row) == sorted(lang for lang in LANGS if lang != "en"), en
        for lang, text in row.items():
            assert text and text != en, (en, lang)                 # 英語と同じ文のままにしない
            assert sorted(holes.findall(text)) == sorted(holes.findall(en)), (en, lang)
        assert _CJK.search(row["ja"]), en
    with open(os.path.join(ROOT, "studio.py"), encoding="utf-8") as f:
        literals = {n.value for n in ast.walk(ast.parse(f.read()))
                    if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert len(literals) > 3000
    for en in ENTRY_STRINGS:
        assert en in literals, en                                  # 表の鍵は、本体が実際に書いている文


# --------------------------------------------------------------------------- #
# 3. 窓(offscreen)                                                              #
# --------------------------------------------------------------------------- #
SENTINEL = "clipboard-sentinel-of-test_studio_ask"


def _pump(sec=0.15):
    from PySide6 import QtWidgets
    end = time.monotonic() + sec
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def _clip():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.clipboard().text()


@pytest.fixture()
def launch(monkeypatch, tmp_path):
    """``launch(start_mode="pipeline")`` -> (win, opened)。URL を開く口は ``opened`` に記録するだけ(ブラウザは開かない)。"""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "ask.ini"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import studio_ask_qt
    opened, wins = [], []
    monkeypatch.setattr(studio_ask_qt, "OPEN_URL_HOOK", lambda url: opened.append(url) or True)
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda parent, title, text: None)

    def _launch(start_mode="pipeline"):
        win, _model = studio.build_window(start_mode=start_mode)
        win.show(); _pump(0.3)
        QtWidgets.QApplication.clipboard().setText(SENTINEL)
        wins.append(win)
        return win, opened

    yield _launch
    studio._UI_LANG["code"] = "en"
    for win in wins:
        win.close_guard = lambda: True
        win.quiesce(); win.close()
    _pump(0.05)


def _select_op(win, name):
    from PySide6 import QtCore
    lst = win._op_list
    rows = [i for i in range(lst.count()) if lst.item(i).data(QtCore.Qt.UserRole) == name]
    assert rows, name
    lst.setCurrentRow(rows[0])


def _make_error(win, text="gaussian (0.5, 0.5)\nnot_an_op (0.5, 0.5)\n"):
    win._program["edit"].setPlainText(text)
    win._program["check"](); _pump(0.2)


def _choose(dlg, kind):
    assert dlg.kind_enabled(kind), kind
    dlg.kind_box.setCurrentIndex(dlg.kind_box.findData(kind)); _pump(0.05)
    assert dlg.kind() == kind


def test_help_action_and_the_question_mark_button_open_one_modeless_window(launch):
    from PySide6 import QtWidgets
    win, opened = launch()
    act = win._actions["ask_ai"]
    assert act in win._menus["help"].actions() and act.text() == "Ask an AI…"
    assert act.shortcut().toString() == "Ctrl+Shift+F1"
    assert getattr(win, "_ask_dlg", None) is None                  # 起動しただけでは作らない
    act.trigger(); _pump()
    dlg = win._ask_dlg
    assert dlg.isVisible() and not dlg.isModal() and dlg.windowTitle() == "Ask an AI"
    assert dlg.kind() == "general" and dlg.prompt() is None
    assert dlg.preview.isReadOnly() and dlg.preview.toPlainText() == "Write your question first."
    assert not dlg.btn_copy.isEnabled() and not dlg.btn_open.isEnabled()
    assert "Studio itself sends nothing" in dlg.note.text() and dlg.note.isVisible()
    # 上の帯の「?」: ヘルプの入口(⋮)の隣の、絵だけの小さなボタン。同じ窓を出す
    b = win._ask_button
    bar = [t for t in win.findChildren(QtWidgets.QToolBar) if t.objectName() == "main_tools"][0]
    assert b.parentWidget() is bar and b.isVisible() and not b.icon().isNull() and not b.text()
    assert b.toolTip().startswith("Ask an AI — ") and b.accessibleName() == b.toolTip()
    assert b.width() <= 32 and b.height() <= 32
    dlg.close(); _pump()
    assert not dlg.isVisible()
    b.click(); _pump()
    assert win._ask_dlg is dlg and dlg.isVisible()
    assert opened == [] and _clip() == SENTINEL


def test_opening_changing_the_context_and_typing_send_nothing(launch):
    win, opened = launch()
    _select_op(win, "median")
    _make_error(win)
    dlg = win._open_ask(); _pump()
    seen = {}
    for kind in ask.KINDS:
        _choose(dlg, kind)
        dlg.question.setText("why? (%s)" % kind); _pump(0.05)
        seen[kind] = dlg.preview.toPlainText()
        assert dlg.prompt() is not None and seen[kind] == str(dlg.prompt())
    for b in dlg.service_buttons.values():
        b.setChecked(True); _pump(0.02)
    dlg.refresh(); win._apply_language("ja"); _pump(0.1); win._apply_language("en"); _pump(0.1)
    assert len(set(seen.values())) == 4                            # 文脈を変えると下見が変わる
    assert "Task: why? (general)" in seen["general"]
    assert 'the operator "median"' in seen["op"] and "knob a — " in seen["op"] and "HALCON" in seen["op"]
    assert "unknown op 'not_an_op'" in seen["error"] and "line 2 of the Program" in seen["error"]
    assert "gaussian (0.5, 0.5)\nnot_an_op (0.5, 0.5)" in seen["program"]
    assert opened == [] and _clip() == SENTINEL                    # 口もクリップボードも呼ばれていない


def test_operator_and_error_can_be_chosen_only_while_there_is_one(launch):
    win, _opened = launch()
    dlg = win._open_ask(); _pump()
    assert [dlg.kind_enabled(k) for k in ask.KINDS] == [True, False, False, True]
    labels = {dlg.kind_box.itemData(i): dlg.kind_box.itemText(i) for i in range(dlg.kind_box.count())}
    assert "none is selected" in labels["op"] and "there is none" in labels["error"]
    _select_op(win, "median")
    dlg.refresh()
    assert dlg.kind_enabled("op") and not dlg.kind_enabled("error")
    assert dlg.kind_box.itemText(dlg.kind_box.findData("op")) == "The selected operator: median"
    _choose(dlg, "op")
    win._op_list.setCurrentRow(-1)                                  # 選択を外すと、選べなくなり、課題からに戻る
    dlg.refresh()
    assert not dlg.kind_enabled("op") and dlg.kind() == "general"
    _make_error(win)
    dlg.refresh()
    assert dlg.kind_enabled("error")
    _choose(dlg, "error")
    _make_error(win, "gaussian (0.5, 0.5)\n")                      # 直すと、エラーの文脈も消える
    dlg.refresh()
    assert not dlg.kind_enabled("error") and dlg.kind() == "general"


def test_copy_puts_the_previewed_text_on_the_clipboard_and_opens_nothing(launch):
    win, opened = launch()
    _select_op(win, "median")
    dlg = win._open_ask("op"); _pump()
    assert dlg.kind() == "op" and dlg.btn_copy.isEnabled() and dlg.btn_copy.text() == "Copy the question"
    shown = dlg.preview.toPlainText()
    assert len(shown) > 2000 and "\n---\n" in shown                # op のヘルプの文が貼ってある
    dlg.btn_copy.click(); _pump()
    assert _clip() == shown == str(dlg.prompt())
    assert opened == []
    assert dlg.status.isVisible() and "clipboard" in dlg.status.text()


def test_open_calls_the_hook_once_with_the_url_of_the_chosen_service(launch):
    win, opened = launch()
    dlg = win._open_ask(); _pump()
    dlg.question.setText("find fine scratches on a glossy metal part"); _pump(0.05)
    shown = dlg.preview.toPlainText()
    assert dlg.btn_open.text() == "Open in Perplexity" and dlg.service() == "pplx"
    dlg.btn_open.click(); _pump()
    assert len(opened) == 1 and opened[0].startswith("https://www.perplexity.ai/search?q=")
    assert unquote(opened[0][len("https://www.perplexity.ai/search?q="):]) == shown    # 下見の文そのもの
    assert "Perplexity" in dlg.status.text()
    assert _clip() == SENTINEL                                     # 「開く」はクリップボードに触らない
    # 別の AI を選ぶと、ボタンの名前と行き先が変わる。長い文は、切った旨つきで載る
    dlg.service_buttons["gpt"].setChecked(True); _pump(0.05)
    assert dlg.btn_open.text() == "Open in ChatGPT" and "Open in ChatGPT" in dlg.note.text()
    assert "chatgpt.com" in dlg.btn_open.toolTip()
    _select_op(win, "median"); dlg.refresh(); _choose(dlg, "op")
    shown = dlg.preview.toPlainText()
    assert "A link cannot hold all of this text" in dlg.note.text()
    dlg.btn_open.click(); _pump()
    assert len(opened) == 2 and opened[1].startswith("https://chatgpt.com/?q=") and len(opened[1]) < ask.URL_MAX
    sent = unquote(opened[1][len("https://chatgpt.com/?q="):])
    assert sent != shown and sent == ask.url_text(dlg.prompt(), "gpt")
    assert "Cut here to fit in a link" in sent and sent.split("\n---\n")[0] == shown.split("\n---\n")[0]
    assert studio._settings().value("ask/service") == "gpt"        # 次に開く時の既定


def test_enter_in_the_question_field_presses_no_button(launch):
    from PySide6 import QtCore
    from PySide6.QtTest import QTest
    win, opened = launch()
    dlg = win._open_ask(); _pump()
    dlg.question.setFocus()
    QTest.keyClicks(dlg.question, "why")
    QTest.keyClick(dlg.question, QtCore.Qt.Key_Return); QTest.keyClick(dlg.question, QtCore.Qt.Key_Enter); _pump()
    assert dlg.isVisible() and dlg.question.text() == "why" and dlg.btn_open.isEnabled()
    assert opened == [] and _clip() == SENTINEL
    assert dlg.question.maxLength() == ask.QUESTION_MAX


def test_the_program_text_goes_in_only_when_that_context_is_chosen(launch):
    win, opened = launch()
    token = "threshold_token_7391"
    win._program["edit"].setPlainText("gaussian (0.5, 0.5)\n# %s\nnot_an_op (0.5, 0.5)\n" % token)
    win._program["check"](); _pump(0.2)
    _select_op(win, "median")
    dlg = win._open_ask(); _pump()
    dlg.question.setText("what is wrong?")
    for kind in ("general", "op", "error"):
        _choose(dlg, kind)
        assert dlg.prompt() is not None and token not in dlg.preview.toPlainText(), kind
        assert "Program is included" not in dlg.note.text()
        dlg.btn_open.click(); dlg.btn_copy.click(); _pump(0.05)
        assert token not in unquote(opened[-1]) and token not in _clip(), kind
    assert len(opened) == 3
    _choose(dlg, "program")
    assert token in dlg.preview.toPlainText()
    assert "The text of the Program is included exactly as it is." in dlg.note.text()
    assert "pipeline syntax of Fullseye Studio" in dlg.preview.toPlainText()


def test_the_program_context_knows_python_mode_and_an_empty_program(launch):
    win, _opened = launch(start_mode="python")
    assert win._pymode.active
    win._program["edit"].setPlainText("import fullseye as fs\nout = fs.apply(img, 'median')\n")
    dlg = win._open_ask("program"); _pump()
    assert dlg.kind() == "program"
    text = dlg.preview.toPlainText()
    assert "Below is the text of the Program (Python)." in text and "out = fs.apply(img, 'median')" in text
    win._program["edit"].setPlainText("\n\n")
    dlg.refresh()
    assert dlg.prompt() is None and dlg.preview.toPlainText() == "The Program is empty."
    assert not dlg.btn_open.isEnabled() and not dlg.btn_copy.isEnabled()


def test_an_untouched_empty_pipeline_is_an_empty_program(launch):
    win, _opened = launch()
    assert "empty pipeline" in win._program["edit"].toPlainText()   # 欄に出ている説明のコメント(利用者の文面ではない)
    dlg = win._open_ask("program"); _pump()
    assert dlg.kind() == "program" and dlg.prompt() is None
    assert dlg.preview.toPlainText() == "The Program is empty."


def test_right_click_entries_open_the_window_on_their_context(launch):
    from PySide6 import QtCore
    win, opened = launch()
    # op の一覧
    _select_op(win, "median")
    items = dict((label, cb) for label, cb in win._ctx["operators"]() if cb is not None)
    assert "Ask an AI about this operator…" in items and "Operator help…" in items
    items["Ask an AI about this operator…"](); _pump()
    dlg = win._ask_dlg
    assert dlg.isVisible() and dlg.kind() == "op" and 'the operator "median"' in dlg.preview.toPlainText()
    # Problems 欄: エラーの行
    assert win._problems_list.contextMenuPolicy() == QtCore.Qt.CustomContextMenu
    win._problems_list.setCurrentRow(0)
    assert win._ctx["problems"]() == []                             # 「問題はありません」の行には出さない
    _make_error(win, "gaussian (0.5, 0.5)\nmedian (0.5, 0.5)\nnot_an_op (0.5, 0.5)\n")
    rows = [win._problems_list.item(i).text() for i in range(win._problems_list.count())]
    assert rows and rows[0].startswith("✕") and "not_an_op" in rows[0]
    win._problems_list.setCurrentRow(0)
    items = dict(win._ctx["problems"]())
    assert list(items) == ["Ask an AI about this error…"]
    dlg.close(); _pump()
    items["Ask an AI about this error…"](); _pump()
    assert dlg.isVisible() and dlg.kind() == "error"
    text = dlg.preview.toPlainText()
    assert "unknown op 'not_an_op'" in text and "line 3 of the Program" in text and "✕" not in text
    assert opened == [] and _clip() == SENTINEL


def test_the_right_click_menus_really_show_the_entry(launch):
    """本物の右クリックの経路(customContextMenuRequested)で、出たメニューの字を読む。"""
    from PySide6 import QtCore, QtWidgets
    win, _opened = launch()
    _make_error(win)
    shown = []

    def _catch():
        m = QtWidgets.QApplication.activePopupWidget()
        if isinstance(m, QtWidgets.QMenu):
            shown.append([a.text() for a in m.actions() if not a.isSeparator()]); m.close()
    lst = win._problems_list
    QtCore.QTimer.singleShot(300, _catch)
    lst.customContextMenuRequested.emit(lst.visualItemRect(lst.item(0)).center()); _pump(0.5)
    ops = win._op_list
    QtCore.QTimer.singleShot(300, _catch)
    ops.customContextMenuRequested.emit(ops.visualItemRect(ops.item(1)).center()); _pump(0.5)
    assert len(shown) == 2, shown
    assert shown[0] == ["Ask an AI about this error…"]
    assert shown[1][-1] == "Ask an AI about this operator…" and "Operator help…" in shown[1]


def test_every_control_of_the_window_explains_itself(launch):
    from PySide6 import QtWidgets as W
    win, _opened = launch()
    dlg = win._open_ask(); _pump()
    controls = [x for cls in (W.QPushButton, W.QComboBox, W.QRadioButton, W.QLineEdit, W.QPlainTextEdit)
                for x in dlg.findChildren(cls)
                if not x.objectName().startswith("qt_") and not isinstance(x.parentWidget(), W.QComboBox)]
    assert len(controls) == 9, [type(x).__name__ for x in controls]   # 3 ボタン・選択・3 つの AI・質問・下見
    for x in controls:
        tip = x.toolTip().strip()
        assert tip and tip.lower() != (x.text() if hasattr(x, "text") else "").strip().lower(), type(x).__name__
    assert dlg.question.placeholderText()
    assert not [b for b in dlg.findChildren(W.QPushButton) if b.autoDefault() or b.isDefault()]


def _window_texts(dlg):
    """窓が出している文の全部(題・ラベル・ボタン・選択肢・案内・ツールヒント・注記)。AI の名前のボタンは除く。"""
    from PySide6 import QtWidgets as W
    out = [dlg.windowTitle(), dlg.question.placeholderText()]
    out += [x.text() for x in dlg.findChildren(W.QLabel) if x.text()]
    out += [x.text() for x in dlg.findChildren(W.QPushButton)]
    out += [dlg.kind_box.itemText(i) for i in range(dlg.kind_box.count())]
    out += [x.toolTip() for x in dlg.findChildren(W.QWidget) if x.toolTip()]
    return out


def test_japanese_ui_leaves_no_english_text_in_the_window(launch):
    win, opened = launch()
    win._apply_language("ja"); _pump(0.2)
    assert win._actions["ask_ai"].text() == "AI に聞く…" and _CJK.search(win._actions["ask_ai"].toolTip())
    assert win._ask_button.toolTip().startswith("AI に聞く — ")
    _select_op(win, "median")
    _make_error(win)
    assert [label for label, _cb in win._ctx["operators"]()][-1] == "この op を AI に聞く…"
    win._problems_list.setCurrentRow(0)
    assert [label for label, _cb in win._ctx["problems"]()] == ["このエラーを AI に聞く…"]
    dlg = win._open_ask(); _pump()
    assert dlg.windowTitle() == "AI に聞く" and dlg.preview.toPlainText() == "先に、質問を書いてください。"
    for kind in ask.KINDS:
        _choose(dlg, kind)
        texts = _window_texts(dlg)
        assert len(texts) >= 24, len(texts)
        english = [t for t in texts if not _CJK.search(t)]
        assert english == [], (kind, english)
    assert dlg.btn_open.text() == "Perplexity で開く" and dlg.btn_copy.text() == "相談文をコピー"
    assert "Studio 自身は何も送りません" in dlg.note.text() and "Program 欄の文面が、そのまま含まれます" in dlg.note.text()
    _choose(dlg, "op")
    text = dlg.preview.toPlainText()
    assert text.startswith("画像処理ライブラリ Fullseye(") and "op「median」" in text
    assert "日本語で答えてください。" in text and "つまみ a — " in text
    dlg.btn_copy.click(); _pump()
    assert dlg.status.text() == "相談文をクリップボードに写しました。" and _clip() == text and opened == []


@pytest.mark.parametrize("lang", [lang for lang in LANGS if lang not in ("en", "ja")])
def test_the_other_languages_translate_the_window_and_ask_for_their_language(launch, lang):
    win, _opened = launch()
    dlg = win._open_ask(); _pump()
    english = {t for t in _window_texts(dlg)}
    assert len(english) >= 20
    win._apply_language(lang); _pump(0.2)                          # 開いたまま言語を切り替える
    assert win._actions["ask_ai"].text() != "Ask an AI…"
    now = _window_texts(dlg)
    assert len(now) >= 24 and not [t for t in now if t in english], [t for t in now if t in english]
    _select_op(win, "median"); dlg.refresh(); _choose(dlg, "op")
    text = dlg.preview.toPlainText()
    name = {"zh": "Simplified Chinese", "tw": "Traditional Chinese", "ko": "Korean", "de": "German",
            "hi": "Hindi"}[lang]
    assert text.startswith('I have a question about the operator "median"') and "Answer in %s" % name in text


def test_without_a_hook_a_headless_run_never_starts_a_browser(monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6 import QtGui
    import studio_ask_qt
    calls = []
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", lambda url: calls.append(url) or True)
    monkeypatch.setattr(studio_ask_qt, "OPEN_URL_HOOK", None)
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    assert studio_ask_qt._open_url("https://example.invalid/?q=x") is False and calls == []
    monkeypatch.setenv("QT_QPA_PLATFORM", "windows")               # 画面の在る実行: 既定の口が、渡した URL を 1 回だけ開く
    url = ask.ask_url("claude", ask.build_prompt("general", "ja", "傷を見つけたい"))
    assert studio_ask_qt._open_url(url) is True and len(calls) == 1
    sent = bytes(calls[0].toEncoded()).decode("ascii")             # ブラウザへ渡る字(ASCII だけ)
    head = "https://claude.ai/new?q="
    assert sent.startswith(head) and "%E5%82%B7" in sent           # 日本語は UTF-8 の %XX のまま
    assert unquote(sent[len(head):]) == unquote(url[len(head):]) == ask.build_prompt("general", "ja", "傷を見つけたい")


def test_the_window_leaves_no_wrapper_of_a_layout_item_qt_made(launch):
    """2026-11-23 の決まり(tests/test_studio_layout_item_wrappers_2026_11_23.py): Qt が作った配置の項目の wrapper を
    残さない(残ると、消えた項目の番地に後から来た物が消える時に落ちる)。窓を作る・文脈を変える・言語を変える、の後で数える。"""
    from PySide6 import QtCore, QtWidgets
    import shiboken6

    def made_by_qt():
        return {id(w) for w in shiboken6.getAllValidWrappers()
                if isinstance(w, QtWidgets.QLayoutItem) and not isinstance(w, QtCore.QObject)
                and not shiboken6.createdByPython(w)}
    win, _opened = launch()
    _select_op(win, "median")
    before = made_by_qt()
    dlg = win._open_ask(); _pump()
    assert dlg.layout().count() >= 6                               # 窓の配置は実際に組まれている
    assert made_by_qt() - before == set()
    for kind in ("op", "program", "general"):
        _choose(dlg, kind)
    win._apply_language("ja"); _pump(0.2); win._apply_language("en"); _pump(0.2)
    assert made_by_qt() - before == set()


def test_a_browser_that_does_not_start_is_said_and_the_window_stays(launch, monkeypatch):
    import studio_ask_qt
    win, opened = launch()

    def _broken(url):
        raise OSError("no browser")
    dlg = win._open_ask(); _pump()
    dlg.question.setText("why?")
    monkeypatch.setattr(studio_ask_qt, "OPEN_URL_HOOK", _broken)
    assert dlg.open_in_service() is False
    assert dlg.isVisible() and "Could not start the browser" in dlg.status.text()
    monkeypatch.setattr(studio_ask_qt, "OPEN_URL_HOOK", lambda url: False)
    assert dlg.open_in_service() is False and "Could not start the browser" in dlg.status.text()
    assert opened == []


def test_the_command_is_in_the_palette_and_the_key_table(launch):
    import studio_keymap as km
    win, _opened = launch()
    assert km.BY_ID["ask_ai"].keys == ("Ctrl+Shift+F1",) and km.BY_ID["ask_ai"].scope == "window"
    assert win._actions["ask_ai"].objectName() == "keymap:ask_ai"
    assert "ask_ai" in studio.PALETTE_WORDS and "質問" in studio.PALETTE_WORDS["ask_ai"]
    labels = ["▸ " + win._actions[k].text() + " " + studio.PALETTE_WORDS.get(k, "") for k in win._actions]
    best = [labels[i] for i in studio.palette_filter(labels, "chatgpt")]
    assert best and best[0].startswith("▸ Ask an AI…")
