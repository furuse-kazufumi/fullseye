# -*- coding: utf-8 -*-
"""Studio の「?」(AI に聞く、2026-11-30)。公開サイト https://furuse.work/ の「?」と同じ考え方を Studio に入れた便。

作者の言葉(2026-11-29):「この「?機能」は Studio にもあると良いかもね」。

守る事(ここで確かめる事):

1. 論理(``studio_ask``。Qt なし): 4 つの文脈 × UI の全言語で、相談文に Fullseye の名乗り・貼った文・質問が入る /
   利用者の文の中の波括弧や ``%`` が壊れない / **手元のパスはファイル名だけになる**(Web の URL・割り算・op の引数は
   壊さない)/ 質問つきの URL は相談文の全文を載せるか、載せないか(切って載せない。上限は OS ごと)/ サロゲートの
   片割れ・制御文字を残さない / 知らない文脈・サービスは例外 / 表は公開サイトと同じ。
2. 窓(``studio_ask_qt``。offscreen): **開いただけ・文脈を変えただけ・質問を打っただけでは、外へは何も出ない**
   (URL を開く口もクリップボードも呼ばれない)/ **下見に出ている文と、コピー・「開く」で渡る文は、常に同じ**(窓が
   前に来ただけでは入れ替わらない。読み直すのは「読み直す」)/ リンクに入り切らない文は、コピーして入口だけを開く /
   Program 欄の文面は、その文脈を選んだ時にだけ相談文に入る / 日本語の UI に英語が残らない。
3. 入口: Help のアクション・上の帯の「?」・op の一覧と Problems 欄の右クリック。「いまのエラー」は、いちばん新しい失敗。

URL を開く口は ``studio_ask_qt.OPEN_URL_HOOK`` に差し替える(ブラウザは開かない・外へ通信しない)。

2026-11-30 公開前の独立レビュー(S1・S2・M1〜M7)の直しの門も、ここに在る。
"""
import ast
import importlib.util
import json
import os
import random
import re
import time
from urllib.parse import unquote

import pytest

import studio
import studio_ask as ask
from clockkit import rounds_until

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
BS = "\\"
#: 手元のパスの見本(実在しない)。利用者名とフォルダ名は、相談文のどこにも出てはいけない。
WIN_SECRET = r"C:\Users\taro.yamada\Documents\secret project\no_such_image.png"
NIX_SECRET = "/home/taro.yamada/Documents/secret project/no_such_image.png"
SECRETS = ("taro.yamada", "secret project", "Documents", "Users", "home/")


def _block(text, fence="---"):
    """相談文の、区切りの行の間(貼った文)。"""
    mark = "\n%s\n" % fence
    first = text.index(mark) + len(mark)
    return text[first:text.rindex(mark)]


def _no_secret(text):
    return [s for s in SECRETS if s in text]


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
    assert mods == {"__future__", "html", "re", "sys", "urllib"}, mods      # Qt も、通信する部品も import しない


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
    assert p.paths_hidden == 0 and ask.PATH_MARK not in p         # パスが無ければ、落とした、とも書かない
    if kind == "general":
        assert p.pasted == "" and "\n---\n" not in p
    else:
        assert p.fence == "---" and p.count("\n---\n") == 2
        assert _block(p) == PASTED[kind] == p.pasted              # 貼った文は区切りの行の間に、そのまま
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
    assert ask.hide_local_paths(p) == p                           # 決まった文(名乗り・索引の URL)は、落とす処理に掛からない


def test_a_language_the_table_does_not_know_gets_the_english_prompt():
    p = ask.build_prompt("op", "fr", "", op="median", op_help=HELP)
    assert "Answer in English." in p and ask.SITE + "ops/INDEX.en.html" in p


@pytest.mark.parametrize("kind", ask.KINDS)
def test_braces_and_percent_signs_of_the_user_survive(kind):
    q = "100% of {q} and {pasted} and {rule} and {fence} and {masked} with %s %d {0} {} }{"
    payload = {"op": {"op": "o{p}", "op_help": "help {q} {rule} {fence} 50%s %(x)d {"},
               "error": {"error": "KeyError: '{q}' at 5% {rule} {masked}"},
               "program": {"program": "x = '{q} %s' % {'a': 1}\nprint(f'{x}')  # {rule} {pasted} {fence}"},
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
    for call in (lambda: ask.ask_url("bing", p), lambda: ask.link_for("bing", p), lambda: ask.ask_url(None, p)):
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


def test_control_characters_are_dropped_and_tabs_and_newlines_stay():
    """ESC・NUL・BEL などは、相談文のどこにも残さない(下見の見た目と、渡る文が食い違う)。タブと改行は残す。"""
    p = ask.build_prompt("error", "en", "why \x1b[31mred\x00\x07?", error="line 1\x1b[0m\x00\n\tindented\x7f end\r\nnext")
    assert not re.search("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", p)
    assert p.question == "why [31mred?" and _block(p) == "line 1[0m\n\tindented end\nnext"
    q = ask.build_prompt("program", "en", "", program="a\x00b\x1b\n\tc\x08")
    assert _block(q) == "ab\n\tc" and "\r" not in q


def test_a_very_long_paste_is_cut_from_its_end_and_says_so():
    lines = ["line %05d of the help." % i for i in range(2000)]      # 22 字 × 2000 行
    p = ask.build_prompt("op", "en", "", op="median", op_help="\n".join(lines))
    body = _block(p).split("\n")
    assert p.cut and body[-1] == ("(Cut here because of its length: only the first 8000 characters are pasted. "
                                  "The rest is not pasted; do not guess it.)")
    kept = body[:-1]
    assert 300 < len(kept) < 2000 and kept == lines[:len(kept)]     # 先頭から、行の切れ目で
    assert ask.PASTE_MAX["op"] - 30 < len("\n".join(kept)) <= ask.PASTE_MAX["op"]
    short = ask.build_prompt("op", "en", "", op="median", op_help=HELP)
    assert not short.cut
    ja = ask.build_prompt("error", "ja", "", error="あ" * 5000)
    assert ja.cut and "先頭の 4000 字までで切りました" in _block(ja).split("\n")[-1]


def test_a_cut_does_not_go_back_to_a_boundary_that_is_far_away():
    """短い 1 行の後に長い 1 行が続く文: 行の切れ目まで戻ると、ほとんど残らない。戻るのは、失うのが 1 割までの時だけ。"""
    text = "x = 1  # a short first line that is long enough to pass the floor of sixty characters.\n" + "y" * 30000
    p = ask.build_prompt("program", "en", "", program=text, syntax="python")
    kept = _block(p).rsplit("\n", 1)[0]
    assert p.cut and len(kept) == ask.PASTE_MAX["program"] and kept == text[:len(kept)]
    # 近くに行の切れ目が在れば、そこで切る(行の途中で切らない)
    lines = ["v_%05d = %d" % (i, i) for i in range(3000)]
    p = ask.build_prompt("program", "en", "", program="\n".join(lines), syntax="python")
    kept = _block(p).split("\n")[:-1]
    assert p.cut and kept == lines[:len(kept)] and len("\n".join(kept)) > ask.PASTE_MAX["program"] - 20
    # Program の文面は、行の切れ目だけを見る(「. 」や「。」では切らない)。説明の文は、文の切れ目でも切る
    one = "x" * 15000 + ". " + "y" * 5000 + "。" + "z" * 5000
    p = ask.build_prompt("program", "en", "", program=one)
    assert p.cut and _block(p).rsplit("\n", 1)[0] == one[:ask.PASTE_MAX["program"]]
    text = "x" * 7500 + ". " + "y" * 5000
    p = ask.build_prompt("op", "en", "", op="median", op_help=text)
    assert p.cut and _block(p).rsplit("\n", 1)[0] == "x" * 7500 + "."


def test_the_fence_is_a_line_the_pasted_text_does_not_have():
    """区切りの行: ふつうは ---。貼る文に「- だけの行」が在れば、それより長くする(どこまでが貼った文かが分かる)。"""
    plain = ask.build_prompt("program", "en", "", program="a = 1\nb = a - - 1  # ---\n|---|---|")
    assert plain.fence == "---"
    p = ask.build_prompt("program", "en", "", program="a = 1\n---\nb = 2\n  -----  \nc = 3")
    assert p.fence == "------"
    assert len([ln for ln in p.split("\n") if ln == p.fence]) == 2          # 区切りの行は、前と後ろの 2 本だけ
    assert _block(p, p.fence) == "a = 1\n---\nb = 2\n  -----  \nc = 3" == p.pasted
    for kind in ("op", "error"):
        key = {"op": "op_help", "error": "error"}[kind]
        q = ask.build_prompt(kind, "ja", "", **dict(CASES[kind], **{key: "x\n----\ny"}))
        assert q.fence == "-----" and _block(q, q.fence) == "x\n----\ny"


# ---- 手元のパスを落とす(公開前の独立レビュー S1) ----
HIDDEN = [
    # Windows のドライブつき(文字列の表記で \ が 2 つずつ・引用符つき・空白入り)
    (r"load: no such image file: 'C:\\dev\\data\\Users\\taro.yamada\\Documents\\secret project\\no_such_image.png'",
     "load: no such image file: '<…>/no_such_image.png'"),
    (WIN_SECRET, "<…>/no_such_image.png"),
    ("An error occurred while running: " + WIN_SECRET, "An error occurred while running: <…>/no_such_image.png"),
    (r"[Errno 2] No such file or directory: 'C:/Users/John Smith/My Pictures/photo 1.png'",
     "[Errno 2] No such file or directory: '<…>/photo 1.png'"),
    (r'  File "C:\Users\taro\proj\main.py", line 3, in <module>', '  File "<…>/main.py", line 3, in <module>'),
    (r"boom: cannot read C:\Users\taro.yamada\calib\lens.json (shape (3, 4) != (4, 4))",
     "boom: cannot read <…>/lens.json (shape (3, 4) != (4, 4))"),
    (r"configured interpreter not found: C:\Program Files\Python311\python.exe",
     "configured interpreter not found: <…>/python.exe"),
    (r"open(r'C:\Users\taro\data\x.png', 'rb')", "open(r'<…>/x.png', 'rb')"),
    (r"path = 'C:\Users\O'Brien\Documents\x.png'", "path = '<…>/x.png'"),
    (r"d:\work\taro\x.npy と D:/work/taro/y.npy", "<…>/x.npy と <…>/y.npy"),
    (r"OpenCV(4.9) D:\a\opencv-python\opencv\modules\imgproc\src\color.cpp:196: error: (-215) !_src.empty()",
     "OpenCV(4.9) <…>/color.cpp:196: error: (-215) !_src.empty()"),
    # 日本語のフォルダ名・1 つの文にパスが 2 回
    (r"C:\ユーザー\山田 太郎\ドキュメント\秘密の計画\画像.png を開けません", "<…>/画像.png を開けません"),
    (r"copy C:\a b\c.txt to D:\d e\f.txt failed", "copy <…>/c.txt to <…>/f.txt failed"),
    (r"mixed C:/Users/taro\file.txt and /mnt/data/run 7/out.csv, then /tmp/x.log",
     "mixed <…>/file.txt and <…>/out.csv, then <…>/x.log"),
    # UNC・長いパスの頭
    (r"\\fileserver\projects$\team a\calib.json could not be read", "<…>/calib.json could not be read"),
    (r"'\\\\fileserver\\share\\secret\\calib.json'", "'<…>/calib.json'"),
    (r"\\?\C:\Users\taro\very long\path.txt", "<…>/path.txt"),
    ("see //fileserver/share/secret/calib.json", "see <…>/calib.json"),
    # file: の URL
    ("see file:///C:/Users/somebody/notes.txt", "see <…>/notes.txt"),
    ("see file:///C:/Users/John Smith/my notes.txt for details", "see <…>/my notes.txt for details"),
    ("src=file:///home/taro/site-packages/x.png", "src=<…>/x.png"),
    (r"file:C:\Users\taro\x.png", "<…>/x.png"),
    # POSIX の絶対パス・~ 始まり
    ("FileNotFoundError: " + NIX_SECRET, "FileNotFoundError: <…>/no_such_image.png"),
    ("cannot open /Users/taro/Pictures/a.png: permission denied (1/3 of the bytes)",
     "cannot open <…>/a.png: permission denied (1/3 of the bytes)"),
    ("ファイルが見つかりません:/home/taro/x.png", "ファイルが見つかりません:<…>/x.png"),
    ("ファイル/home/taro/x.png が在りません", "ファイル<…>/x.png が在りません"),
    ("cache at ~/.cache/fullseye/tmp.bin is stale", "cache at <…>/tmp.bin is stale"),
    ("open('~taro/data/x.npy')", "open('<…>/x.npy')"),
    (r"~\Documents\secret\x.png", "<…>/x.png"),
    ("--out=/mnt/c/Users/taro/out dir/result.csv", "--out=<…>/result.csv"),
    # パスの最後が利用者名: ファイル名としても残さない
    (r"C:\Users\taro.yamada is not accessible", "<…> is not accessible"),
    ("/home/taro: permission denied", "<…>: permission denied"),
    (r"cd 'C:\Users\Taro Yamada'", "cd '<…>'"),
    # パスの後ろに URL・割り算が続いても、そこは食べない
    ("C:/Users/taro/x.png see https://furuse.work/ops/INDEX.html and a/b",
     "<…>/x.png see https://furuse.work/ops/INDEX.html and a/b"),
    ("/tmp/work/x.png: expected ratio 3/4 or a/b", "<…>/x.png: expected ratio 3/4 or a/b"),
]

KEPT = [
    "see https://furuse.work/ops/_fig/median.a.jpg and http://example.com/a/b/c?x=1",
    "see https://example.com/view?path=/home/demo/a.png&x=1 (a Web URL is kept whole)",
    "ftp://host/a/b and s3://bucket/key/part and op://x/y/z",
    "ratio a/b and c / d, 1/2/3, 2026/11/30, km/h/s, and/or, n/a, ~1/N",
    "gaussian (0.4, 0.5)",
    "fullseye.apply(img, 'median', a=0.5)",
    "tb_range_profile: 段階の図, profile:/x",
    "幅/高さ/奥行き、入力/出力/型、有限/非有限",
    "हिस्से/edge/corner में भेद",
    "median   [image → image]  knob a — kernel size (1/3 of the range)",
    "Could not open file: x.png (no such image file: x.png)",
    "y = x // 2 + a/b  # floor division",
    'print("x:\\n", x); print("w:\\t", w)',
    're.sub("\\\\bfoo\\\\b", "\\\\d+\\\\s", text)',
    "https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye",
    "data\\x.png and ..\\up\\y.png and sub/dir/z.png (relative paths stay)",
    "<…>/no_such_image.png",
    "C: and D:, a:b, 12:30, x:/",
    "",
]


@pytest.mark.parametrize("text, want", HIDDEN, ids=[str(i) for i in range(len(HIDDEN))])
def test_a_local_path_keeps_only_its_file_name(text, want):
    got = ask.hide_local_paths(text)
    assert got == want
    assert ask.hide_local_paths(got) == got                         # 2 回通しても同じ
    for word in ("taro", "Taro", "John", "Smith", "somebody", "山田", "秘密", "fileserver", "O'Brien", "Program Files"):
        assert word not in got, word


@pytest.mark.parametrize("text", KEPT, ids=[str(i) for i in range(len(KEPT))])
def test_what_is_not_a_local_path_is_left_alone(text):
    """Web の URL・割り算・op の引数・書式の文字列・相対パス・語の並びは、そのまま。"""
    assert ask.hide_local_paths(text) == text


def test_hide_local_paths_takes_any_input_and_works_line_by_line():
    assert ask.hide_local_paths(None) == "" and ask.hide_local_paths(12) == "12"
    text = "first %s\r\nsecond line a/b\n  %s\n" % (WIN_SECRET, NIX_SECRET)
    assert ask.hide_local_paths(text) == "first <…>/no_such_image.png\nsecond line a/b\n  <…>/no_such_image.png\n"
    assert ask.PATH_MARK == "<…>"


def test_generated_paths_never_keep_a_folder_or_a_user_name():
    """作ったパス 3,000 本(頭 × フォルダ名 × 区切り × 文の中での置かれ方): フォルダ名・利用者名が残らず、ファイル名は残る。"""
    rng = random.Random(20261130)
    roots = [("C:" + BS, BS), ("d:/", "/"), ("C:" + BS * 2, BS * 2), (BS * 2 + "srv01" + BS + "share$" + BS, BS),
             ("/home/", "/"), ("/Users/", "/"), ("/mnt/", "/"), ("/tmp/", "/"), ("/var/", "/"), ("~/", "/"),
             ("~" + BS, BS), ("file:///C:/", "/"), ("file:///home/", "/"), (BS * 2 + "?" + BS + "C:" + BS, BS)]
    folders = ["SECRETa", "SECRET b", "SECRET.c", "秘密SECRET", "SECRET d e", "SECRET-f_1", "SECRETg (x86)"]
    names = ["image.png", "data 1.npy", "図.tif", "archive.tar.gz", "notes", "calib.json"]
    frames = ["%s", "error: %s", "'%s'", '"%s"', "「%s」", "could not read %s", "%s could not be read",
              "open(r'%s', 'rb') failed", "load %s (shape (3, 4))", "原因:%s", "%s: permission denied, see a/b"]
    checked = 0
    for _ in range(3000):
        root, sep = rng.choice(roots)
        dirs = [rng.choice(folders) for _ in range(rng.randint(1, 4))]
        name = rng.choice(names)
        frame = rng.choice(frames)
        quoted = frame[frame.index("%s") - 1:frame.index("%s")] in ("'", '"', "「")
        if not quoted and " " in name and frame.index("%s") + 2 < len(frame):
            name = name.replace(" ", "_")                           # 引用符なしで、後ろに文が続く: 名前の空白は文と区別できない
        path = root + sep.join(dirs + [name])
        text = frame % path
        got = ask.hide_local_paths(text)
        assert "SECRET" not in got and "srv01" not in got and "share$" not in got, (text, got)
        assert name in got and ask.PATH_MARK + "/" + name in got, (text, got)
        assert got == frame % (ask.PATH_MARK + "/" + name), (text, got)
        assert ask.hide_local_paths(got) == got
        checked += 1
    assert checked == 3000


def test_redaction_removes_parent_context_from_mixed_path_spellings():
    text = "C:/Users/alice/private/x.png; file:///home/alice/private/x.png; //server/private/x.png"
    clean = ask.hide_local_paths(text)
    assert "alice" not in clean and "private" not in clean and "server" not in clean
    assert clean.count("x.png") == 3 and clean.count(ask.PATH_MARK + "/x.png") == 3
    assert ask.hide_local_paths(clean) == clean


@pytest.mark.parametrize("lang", ("en", "ja", "de"))
def test_every_text_that_goes_into_a_prompt_has_its_local_paths_hidden(lang):
    """質問・op の名前・貼る文(op の説明・エラーの文・Program 欄の文面)のどれに入っていても、パスは落ちる。落とした
    事は相談文に 1 行書く。落としていなければ書かない。"""
    two = "%s\n\nload: no such image file: %r\nand %s too" % (WIN_SECRET, WIN_SECRET, NIX_SECRET)
    seen = {
        "general": ask.build_prompt("general", lang, "why can I not open %s ?" % WIN_SECRET),
        "op": ask.build_prompt("op", lang, "", op="median", op_help="see %s\n%s" % (NIX_SECRET, HELP)),
        "error": ask.build_prompt("error", lang, "", error=two, line=2, names=True),
        "program": ask.build_prompt("program", lang, "about " + NIX_SECRET,
                                    program="img = load(r'%s')\nout = save('%s')" % (WIN_SECRET, NIX_SECRET)),
    }
    counts = {"general": 1, "op": 1, "error": 3, "program": 3}
    note = "フォルダ名を伏せて「<…>/ファイル名」" if lang == "ja" else "written as <…>/name"
    for kind, p in seen.items():
        assert _no_secret(p) == [], (kind, p)
        assert p.paths_hidden == counts[kind], kind
        assert p.count("<…>/no_such_image.png") == counts[kind], kind
        assert p.count(note) == 1, kind                             # 落とした事を、相談文に 1 行
        assert ask.hide_local_paths(p) == p
        for service, _name, _home, head in ask.SERVICES:            # URL にも載らない
            assert _no_secret(unquote(ask.ask_url(service, p))) == [], (kind, service)
    assert _block(seen["error"]) == ("<…>/no_such_image.png\n\nload: no such image file: '<…>/no_such_image.png'\n"
                                     "and <…>/no_such_image.png too")
    clean = ask.build_prompt("error", lang, QUESTION, error=ERROR)
    assert note not in clean and clean.paths_hidden == 0
    named = ask.build_prompt("op", lang, "", op=WIN_SECRET, op_help="x")       # op の名前の位置に入っていても
    assert _no_secret(named) == [] and named.paths_hidden == 1 and "<…>/no_such_image.png" in named.split("\n")[0]


def test_local_paths_are_hidden_before_the_text_is_cut():
    """切り口にパスの半分を残さない: 落としてから切る。"""
    filler = "x" * (ask.PASTE_MAX["error"] - 30)
    p = ask.build_prompt("error", "en", "", error="%s %s tail" % (filler, WIN_SECRET), names=True)
    assert _no_secret(p) == [] and "C:" not in _block(p)
    assert "<…>/no_such_image.png" in p and not p.cut              # 落とした後は上限に収まる(切らない)
    q = ask.build_prompt("error", "en", "", error="%s %s %s" % (filler, WIN_SECRET, "y" * 200))
    assert q.cut and _no_secret(q) == [] and "C:" not in _block(q)


# ---- 「開く」で開く URL(公開前の独立レビュー S2・M3) ----
def test_services_are_the_three_of_the_public_site():
    assert [(k, n) for k, n, _h, _q in ask.SERVICES] == [("pplx", "Perplexity"), ("gpt", "ChatGPT"),
                                                         ("claude", "Claude")]
    heads = {"pplx": "https://www.perplexity.ai/search?q=", "gpt": "https://chatgpt.com/?q=",
             "claude": "https://claude.ai/new?q="}
    p = ask.build_prompt("general", "ja", "傷を見つけたい")
    for key, _name, home, query in ask.SERVICES:
        assert query == heads[key] and query.startswith(home.rstrip("/")[:20])
        assert "?" not in home and "q=" not in home                 # 入口は、質問を運ばない URL
        u = ask.ask_url(key, p)
        assert u.startswith(heads[key]) and u.isascii() and " " not in u
        assert unquote(u[len(heads[key]):]) == p                 # 相談文の全文が、そのまま載る


def test_the_tables_are_the_ones_the_public_site_uses():
    spec = importlib.util.spec_from_file_location("gen_view2026_pages_studio_ask",
                                                  os.path.join(ROOT, "tools", "gen_view2026_pages.py"))
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    assert tuple(gen.ASK_SERVICES) == ask.SERVICES
    assert gen.ASK_IDENT == ask.IDENT and gen.ASK_SITE == ask.SITE
    assert {lang: gen.ASK_DOCS[lang] for lang in LANGS} == ask.DOCS
    assert gen.ASK_QUESTION_MAX == ask.QUESTION_MAX
    # 公開サイトは URL に載せる質問を 150 字で切る(静的なページは長さを測れない)。Studio は切らない: 全文が載るか、
    # 載せないかのどちらか。だから、その定数は Studio に無い。
    assert not hasattr(ask, "URL_QUESTION_MAX") and not hasattr(ask, "url_text")


def test_the_url_limit_depends_on_the_platform(monkeypatch):
    assert ask.URL_MAX_WINDOWS == 2000 and ask.URL_MAX_OTHER == 6000
    for name, want in (("win32", 2000), ("cygwin", 2000), ("msys", 2000), ("Win32", 2000),
                       ("linux", 6000), ("darwin", 6000), ("freebsd14", 6000), ("", 6000)):
        assert ask.url_max(name) == want, name
    monkeypatch.setattr(ask, "_platform", lambda: "win32")
    assert ask.url_max() == 2000
    monkeypatch.setattr(ask, "_platform", lambda: "linux")
    assert ask.url_max() == 6000


def _program_prompt_with_url_length(service, length):
    """質問つきの URL が、ちょうど *length* 字になる相談文(Program 欄の文面を ASCII の字で伸ばす)。"""
    base = len(ask.ask_url(service, ask.build_prompt("program", "en", "q", program="x")))
    p = ask.build_prompt("program", "en", "q", program="x" * (length - base + 1))
    assert len(ask.ask_url(service, p)) == length
    return p


@pytest.mark.parametrize("platform, limit", [("win32", 2000), ("linux", 6000), ("darwin", 6000)])
@pytest.mark.parametrize("service", [row[0] for row in ask.SERVICES])
def test_a_text_goes_into_the_link_whole_or_not_at_all(monkeypatch, service, platform, limit):
    """境界: URL が上限より 1 字短ければ全文つき、上限ちょうどなら入口だけ。切った相談文は、どちらの側にも載らない。"""
    monkeypatch.setattr(ask, "_platform", lambda: platform)
    _key, _name, home, head = [row for row in ask.SERVICES if row[0] == service][0]
    fits = _program_prompt_with_url_length(service, limit - 1)
    url, whole = ask.link_for(service, fits)
    assert whole is True and len(url) == limit - 1 and url.startswith(head) and url.isascii()
    assert unquote(url[len(head):]) == fits                         # 全文(切っていない)
    over = _program_prompt_with_url_length(service, limit)
    url, whole = ask.link_for(service, over)
    assert whole is False and url == home                           # 入口だけ。質問も、相談文のかけらも載らない
    assert ask.link_for(service, over, platform) == (home, False)   # 引数で渡しても同じ
    other = "linux" if platform == "win32" else "win32"
    assert ask.link_for(service, fits, other)[1] is (other == "linux")


def test_the_shortest_japanese_prompt_is_pasted_on_windows_and_linked_elsewhere():
    """日本語は 1 字が 9 字ぶんになる: 最短の相談文でも、Windows の上限(2,000 字)を超える。"""
    ja = ask.build_prompt("general", "ja", "傷")
    en = ask.build_prompt("general", "en", "scratches")
    for service, _name, home, head in ask.SERVICES:
        assert 2000 < len(ask.ask_url(service, ja)) < 6000
        assert ask.link_for(service, ja, "win32") == (home, False)
        url, whole = ask.link_for(service, ja, "linux")
        assert whole and unquote(url[len(head):]) == ja
        assert len(ask.ask_url(service, en)) < 2000 and ask.link_for(service, en, "win32")[1] is True
    for kind in ("op", "error", "program"):                         # 貼る文つきの日本語は、もちろん超える
        p = ask.build_prompt(kind, "ja", "", **CASES[kind])
        assert ask.link_for("claude", p, "win32")[1] is False


def test_the_question_is_never_cut_for_the_link():
    """質問を 150 字で黙って切る、という動きは無い(M3): リンクに載るなら、質問の全文が載る。"""
    q = ("I photograph anodised aluminium housings under a dome light and need to find scratches while ignoring "
         "the brushed texture; the parts move, so exposure is short and noise is high. "
         "Which operators should I chain, and what must I NOT do with the threshold?")
    assert 150 < len(q) < ask.QUESTION_MAX
    p = ask.build_prompt("general", "en", q)
    for platform in ("win32", "linux"):
        url, whole = ask.link_for("pplx", p, platform)
        assert whole and q in unquote(url) and "…" not in unquote(url)
    long_ja = "あ" * 200
    p = ask.build_prompt("error", "ja", long_ja, error=ERROR)
    url, whole = ask.link_for("claude", p, "linux")
    assert whole and long_ja in unquote(url) and unquote(url[len("https://claude.ai/new?q="):]) == p


def test_ampersand_hash_plus_and_spaces_are_percent_encoded():
    """質問の & # + が生のまま URL に載ると、そこで質問が切れる(& は次の引数、# は断片、+ は空白)。"""
    q = "A & B #1 + C = 100%? x/y ~z 'q' \"r\""
    p = ask.build_prompt("general", "en", q)
    for service, _name, _home, head in ask.SERVICES:
        url = ask.ask_url(service, p)
        tail = url[len(head):]
        assert not re.search(r"[&#+ =?/'\"]", tail), tail[:80]
        assert re.fullmatch(r"(?:[A-Za-z0-9._~-]|%[0-9A-F]{2})+", tail)
        for code in ("%26", "%23", "%2B", "%20", "%3D", "%3F", "%2F"):
            assert code in tail, code
        assert unquote(tail) == p and q in unquote(tail)


def test_no_half_of_a_surrogate_pair_is_left_anywhere():
    lone_q = "why \ud83d here"
    pair = "\ud83d\ude00"                                          # 2 つに分かれて届いた 1 文字
    p = ask.build_prompt("op", "en", lone_q, op="median", op_help="smile " + pair + " and \udc00 alone")
    assert not _SURROGATE.search(p)
    assert "why here" in p and "smile \U0001F600 and alone" in _block(p).replace("  ", " ")
    p.encode("utf-8")                                              # 片割れが残っていれば UnicodeEncodeError
    # 切り口: 絵文字だけの長い文を、貼る文の上限で切る(切った所に片割れができない)
    p = ask.build_prompt("program", "en", "", program="\U0001F600" * 30000)
    assert p.cut and not _SURROGATE.search(p)
    kept = _block(p).split("\n")[0]
    assert len(kept) == ask.PASTE_MAX["program"] and set(kept) == {"\U0001F600"}
    for service, _name, home, head in ask.SERVICES:
        url = ask.ask_url(service, p)
        assert url.isascii() and unquote(url[len(head):], errors="strict") == p
        assert ask.link_for(service, p, "linux") == (home, False)
    # 部品の分からない文(ただの str)でも、URL にできる
    plain = ask.ask_url("pplx", "\ud83d" + "x" * 50)
    assert unquote(plain[len("https://www.perplexity.ai/search?q="):]) == "x" * 50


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
            '<p>see file:///C:/Users/somebody/notes.txt</p>'
            '<p>or file:///C:/Users/John Smith/my notes.txt and C:\\Users\\somebody\\data\\x.png '
            'and \\\\server01\\share\\somebody\\y.png</p>')
    text = ask.plain_help(html)
    assert "<" not in text.replace("y < 3", "").replace(ask.PATH_MARK, "") and "color" not in text
    assert "generated" not in text
    assert "file:" not in text and "somebody" not in text          # 手元のパスは外へ出さない
    assert "Smith" not in text and "server01" not in text and "C:" not in text    # 空白入り・file: 以外の形も
    assert "see <…>/notes.txt" in text and "or <…>/my notes.txt and <…>/x.png and <…>/y.png" in text
    assert ask.plain_help("<p>tb_range_profile: 段階の図, profile:/x</p>") == "tb_range_profile: 段階の図, profile:/x"
    assert "median — 2D rank op" in text and 'fullseye.apply(img, "median", a=0.5)' in text
    assert "knob a (https://furuse.work/ops/_fig/median.a.jpg)" in text   # Web のリンクは URL つきで残す
    assert "gaussian or try it" in text and "op:" not in text and "sample:" not in text
    assert "for y in rows:\n    if y < 3:\n        keep(y)" in text        # コードの字下げは保つ
    assert "knob | role\na | size" in text
    assert ask.plain_help("") == "" and ask.plain_help(None) == ""


def test_plain_help_of_every_shipped_2d_page_is_text_without_a_local_path():
    """配布している説明の全部 × UI の全言語: 手元のパスが無く、パスを落とす処理が本物の説明の文を 1 字も変えない
    (``~1/N`` や ``हिस्से/edge/corner`` を、パスと見誤らない)。"""
    import api
    names = [r["name"] for r in api.list_ops()]
    assert len(names) >= 900
    here = os.path.dirname(os.path.abspath(studio.__file__)).replace(os.sep, "/")
    checked = 0
    for name in names:
        if not studio.help_langs_available(name, "2d", "op"):
            continue
        for lang in LANGS:
            text = ask.plain_help(studio.op_help_html(name, lang, None))
            checked += 1
            assert len(text) > 80 and name in text, (name, lang)
            assert "file:/" not in text and here not in text, (name, lang)      # 「…_profile: 」は op の名前
            assert ask.PATH_MARK not in text, (name, lang, text[max(0, text.index(ask.PATH_MARK) - 60):][:160])
            assert not _TAG_LEFT.search(text), (name, lang, _TAG_LEFT.search(text).group(0))
    assert checked >= 6300, checked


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
    assert len(texts) == len(set(texts)) >= 49
    module_strings = {v for k, v in vars(studio_ask_qt).items() if k.startswith("S_") and isinstance(v, str)}
    assert module_strings == set(studio_ask_qt.UI_STRINGS)         # 窓の文は、全部が一覧に載っている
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
    # この便が外した文(切って載せる・「この機械の外へは何も出ません」)は、表にも残さない
    for gone in ("The current error", "Put the text above on the clipboard. Nothing leaves this machine",
                 "The text of the Program is included exactly as it is."):
        assert gone not in strings, gone
    assert not [k for k in strings if k.startswith("A link cannot hold all of this text")]
    for en in (studio_ask_qt.S_COPY_TIP,):                         # クリップボードに載る事を、「外へ出ない」と言わない
        assert "leaves" not in en and "この機械の外へは何も出ません" not in strings[en]["ja"]


# --------------------------------------------------------------------------- #
# 3. 窓(offscreen)                                                              #
# --------------------------------------------------------------------------- #
SENTINEL = "clipboard-sentinel-of-test_studio_ask"


def _pump(sec=0.15):
    from PySide6 import QtWidgets
    end = time.monotonic() + sec
    for _ in rounds_until(end):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def _clip():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.clipboard().text()


@pytest.fixture()
def launch(monkeypatch, tmp_path):
    """``launch(start_mode="pipeline")`` -> (win, opened)。URL を開く口は ``opened`` に記録するだけ(ブラウザは開かない)。
    URL の長さの上限は、どの OS で走らせても同じになるよう Linux の値(6,000 字)にしておく(Windows の値を見る試験は、
    自分で差し替える)。"""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "ask.ini"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import studio_ask_qt
    opened, wins = [], []
    monkeypatch.setattr(studio_ask_qt, "OPEN_URL_HOOK", lambda url: opened.append(url) or True)
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda parent, title, text: None)
    monkeypatch.setattr(ask, "_platform", lambda: "linux")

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


def _label(dlg, kind):
    return dlg.kind_box.itemText(dlg.kind_box.findData(kind))


def _activate(dlg):
    """窓が前に来た、の合図(ブラウザから戻った・本体の題を押して戻った)。"""
    from PySide6 import QtCore, QtWidgets
    QtWidgets.QApplication.sendEvent(dlg, QtCore.QEvent(QtCore.QEvent.WindowActivate)); _pump(0.05)


def test_help_action_and_the_question_mark_button_open_one_modeless_window(launch):
    from PySide6 import QtWidgets
    win, opened = launch()
    act = win._actions["ask_ai"]
    assert act in win._menus["help"].actions() and act.text() == "Ask an AI…"
    assert act.shortcut().isEmpty()                                # 既定のキーは無い(利用者の割り当てを落とさない)
    assert getattr(win, "_ask_dlg", None) is None                  # 起動しただけでは作らない
    act.trigger(); _pump()
    dlg = win._ask_dlg
    assert dlg.isVisible() and not dlg.isModal() and dlg.windowTitle() == "Ask an AI"
    assert dlg.kind() == "general" and dlg.prompt() is None and dlg.link() is None
    assert dlg.preview.isReadOnly() and dlg.preview.toPlainText() == "Write your question first."
    assert not dlg.btn_copy.isEnabled() and not dlg.btn_open.isEnabled()
    assert "Studio itself sends nothing" in dlg.note.text() and dlg.note.isVisible()
    assert not dlg.is_stale() and not dlg.stale.isVisible()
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


def test_operator_help_read_failure_is_not_presented_as_missing_description(launch):
    win, _opened = launch()
    _select_op(win, "median")
    dlg = win._open_ask("op")
    _pump()

    def broken_help(_name):
        raise RuntimeError("help backend failed")

    dlg._ctx["op_help"] = broken_help
    dlg.refresh()
    _pump()
    preview = dlg.preview.toPlainText()
    assert dlg.prompt() is None
    assert "help backend failed" in preview
    assert "no description" not in preview.lower()
    assert not dlg.btn_copy.isEnabled() and not dlg.btn_open.isEnabled()


def test_opening_changing_the_context_and_typing_send_nothing(launch):
    """相談文が在る状態で: 開く・閉じる・開き直す・文脈を変える・打つ・AI を替える・読み直す・窓が前に来る・後ろへ行く・
    言語を替える、のどれでも、口もクリップボードも呼ばれない。"""
    from PySide6 import QtCore, QtWidgets
    from PySide6.QtTest import QTest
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
        # 相談文が在るまま: 閉じる → 4 つの入口のどれかで開き直す → 前に来る → 後ろへ行く → 読み直す → 1 字ずつ打つ
        dlg.close(); _pump(0.05)
        win._open_ask(kind); _pump(0.05)
        assert dlg.prompt() is not None and dlg.kind() == kind
        _activate(dlg)
        QtWidgets.QApplication.sendEvent(dlg, QtCore.QEvent(QtCore.QEvent.WindowDeactivate))
        dlg.btn_reread.click(); _pump(0.05)
        QTest.keyClicks(dlg.question, " ok?!"); _pump(0.05)
        assert dlg.prompt() is not None and dlg.question.text().endswith("?!")
        assert opened == [] and _clip() == SENTINEL, kind
    for b in dlg.service_buttons.values():
        b.setChecked(True); _pump(0.02)
    dlg.refresh(); win._apply_language("ja"); _pump(0.1); win._apply_language("en"); _pump(0.1)
    win._actions["ask_ai"].trigger(); _pump(0.05); win._ask_button.click(); _pump(0.05)
    dlg.reject(); _pump(0.05)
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
    assert _label(dlg, "op") == "The selected operator: median"
    _choose(dlg, "op")
    win._op_list.setCurrentRow(-1)                                  # 選択を外して読み直すと、選べなくなり、課題からに戻る
    dlg.refresh()
    assert not dlg.kind_enabled("op") and dlg.kind() == "general"
    _make_error(win)
    dlg.refresh()
    assert dlg.kind_enabled("error")
    assert _label(dlg, "error") == "The current error: line 2: unknown op 'not_an_op'"     # どのエラーの事かが見える
    _choose(dlg, "error")
    _make_error(win, "gaussian (0.5, 0.5)\n")                      # 直して読み直すと、エラーの文脈も消える
    dlg.refresh()
    assert not dlg.kind_enabled("error") and dlg.kind() == "general"


def test_copy_puts_the_previewed_text_on_the_clipboard_and_opens_nothing(launch):
    win, opened = launch()
    _select_op(win, "median")
    dlg = win._open_ask("op"); _pump()
    assert dlg.kind() == "op" and dlg.btn_copy.isEnabled() and dlg.btn_copy.text() == "Copy the question"
    assert "Studio sends it nowhere" in dlg.btn_copy.toolTip()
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
    assert dlg.link()[1] is True and "does not fit in a link" not in dlg.note.text()
    dlg.btn_open.click(); _pump()
    assert len(opened) == 1 and opened[0].startswith("https://www.perplexity.ai/search?q=")
    assert opened[0] == dlg.link()[0]
    assert unquote(opened[0][len("https://www.perplexity.ai/search?q="):]) == shown    # 下見の文そのもの
    assert "Perplexity" in dlg.status.text() and "If the question is not there" in dlg.status.text()
    assert _clip() == SENTINEL                                     # リンクに収まる時、「開く」はクリップボードに触らない
    # 別の AI を選ぶと、ボタンの名前と行き先が変わる
    dlg.service_buttons["gpt"].setChecked(True); _pump(0.05)
    assert dlg.btn_open.text() == "Open in ChatGPT" and "Open in ChatGPT" in dlg.note.text()
    assert "chatgpt.com" in dlg.btn_open.toolTip() and dlg.btn_open.isEnabled()
    dlg.btn_open.click(); _pump()
    assert len(opened) == 2 and opened[1].startswith("https://chatgpt.com/?q=")
    assert unquote(opened[1][len("https://chatgpt.com/?q="):]) == shown and _clip() == SENTINEL
    assert studio._settings().value("ask/service") == "gpt"        # 次に開く時の既定


def test_a_text_too_long_for_a_link_is_copied_and_only_the_entrance_is_opened(launch, monkeypatch):
    """S2: 相談文の全文が URL に収まらないとき。押す前に注記とボタンで分かり、押すと、下見の文の全文がクリップボードへ
    写り、口へ渡る URL は入口だけ(質問なし)。切った相談文は、どこにも渡らない。"""
    monkeypatch.setattr(ask, "_platform", lambda: "win32")         # 上限 2,000 字
    win, opened = launch()
    _select_op(win, "median")
    dlg = win._open_ask("op"); _pump()
    dlg.service_buttons["gpt"].setChecked(True); _pump(0.05)
    shown = dlg.preview.toPlainText()
    assert len(ask.ask_url("gpt", dlg.prompt())) >= 2000 and dlg.link() == ("https://chatgpt.com/", False)
    # 押す前に分かる
    assert dlg.btn_open.text() == "Copy and open ChatGPT" and dlg.btn_open.isEnabled()
    note = dlg.note.text()
    assert "This text does not fit in a link" in note and "Copy and open ChatGPT puts the text on the clipboard" in note
    assert "entrance of ChatGPT" in note and "Paste it into the page that opens" in note
    assert "Pressing Open in" not in note
    assert "too long for a link" in dlg.btn_open.toolTip() and "https://chatgpt.com/" in dlg.btn_open.toolTip()
    assert opened == [] and _clip() == SENTINEL                    # まだ何も起きていない
    dlg.btn_open.click(); _pump()
    assert opened == ["https://chatgpt.com/"]                      # 入口だけ。? も q= も、相談文のかけらも無い
    assert _clip() == shown == str(dlg.prompt())                   # クリップボードは、下見と同じ全文
    assert "Paste it into the page that opens" in dlg.status.text() and "ChatGPT" in dlg.status.text()
    # ブラウザを開けなかった時も、文はクリップボードに在る、と言う
    monkeypatch.setattr("studio_ask_qt.OPEN_URL_HOOK", lambda url: False)
    dlg.question.setText("and one more thing"); _pump(0.05)
    assert dlg.open_in_service() is False
    assert "The question is on the clipboard: open ChatGPT yourself" in dlg.status.text()
    assert _clip() == dlg.preview.toPlainText() != shown


def test_the_platform_decides_whether_the_same_text_is_linked_or_pasted(launch, monkeypatch):
    """同じ相談文(URL にすると 2,000〜6,000 字)が、Windows では貼り付け、ほかではリンクになる。"""
    win, opened = launch()
    win._program["edit"].setPlainText("\n".join("gaussian (0.%d, 0.5)" % (i % 9 + 1) for i in range(60)))
    dlg = win._open_ask("program"); _pump()
    size = len(ask.ask_url("pplx", dlg.prompt()))
    assert 2000 <= size < 6000, size
    assert dlg.link()[1] is True and dlg.btn_open.text() == "Open in Perplexity"
    monkeypatch.setattr(ask, "_platform", lambda: "win32")
    dlg.refresh(); _pump(0.05)
    assert dlg.link() == ("https://www.perplexity.ai/", False) and dlg.btn_open.text() == "Copy and open Perplexity"
    monkeypatch.setattr(ask, "_platform", lambda: "darwin")
    dlg.question.setText("why?"); _pump(0.05)                      # 打つたびに、下見と一緒に決め直す
    assert dlg.link()[1] is True and dlg.btn_open.text() == "Open in Perplexity"
    dlg.btn_open.click(); _pump()
    assert len(opened) == 1 and unquote(opened[0][len("https://www.perplexity.ai/search?q="):]) == str(dlg.prompt())
    assert _clip() == SENTINEL


def test_japanese_on_windows_says_before_the_click_that_it_will_copy_and_paste(launch, monkeypatch):
    """日本語の UI・Windows: 最短の相談文でも、リンクに入り切らない。注記とボタンが、押す前にそう言う。"""
    monkeypatch.setattr(ask, "_platform", lambda: "win32")
    win, opened = launch()
    win._apply_language("ja"); _pump(0.2)
    dlg = win._open_ask(); _pump()
    dlg.question.setText("傷"); _pump(0.05)
    assert dlg.link() == ("https://www.perplexity.ai/", False)
    assert dlg.btn_open.text() == "コピーして Perplexity を開く"
    note = dlg.note.text()
    assert "この文はリンクに入り切りません" in note and "「コピーして Perplexity を開く」は、文をクリップボードに写して" in note
    assert "Perplexity の入口を開きます" in note and "開いた画面に貼り付けてください" in note
    assert "質問なしの入口" in dlg.btn_open.toolTip()
    dlg.btn_open.click(); _pump()
    assert opened == ["https://www.perplexity.ai/"] and _clip() == dlg.preview.toPlainText()
    assert dlg.status.text() == ("相談文をクリップボードに写し、ブラウザで Perplexity を開くよう頼みました。"
                                 "開いた画面に貼り付けてください(Ctrl+V)。")
    monkeypatch.setattr(ask, "_platform", lambda: "linux")         # ほかの OS では、同じ文がリンクに収まる
    dlg.question.setText("傷を"); _pump(0.05)
    assert dlg.link()[1] is True and dlg.btn_open.text() == "Perplexity で開く"
    assert "この文はリンクに入り切りません" not in dlg.note.text()


def test_pressing_open_twice_in_a_row_opens_once(launch, monkeypatch):
    """連打で 2 回開かない: 開いた直後は、同じ文・同じ行き先のままでは「開く」を受けない。文か行き先が変われば、すぐ押せる。"""
    import studio_ask_qt
    assert studio_ask_qt.OPEN_COOLDOWN_MS == 1500                  # 既定は 1.5 秒。試験では短くする
    monkeypatch.setattr(studio_ask_qt, "OPEN_COOLDOWN_MS", 800)
    win, opened = launch()
    dlg = win._open_ask(); _pump()
    dlg.question.setText("how to find scratches?"); _pump(0.05)
    dlg.btn_open.click(); dlg.btn_open.click(); _pump(0.05)
    assert len(opened) == 1 and not dlg.btn_open.isEnabled()
    assert dlg.open_in_service() is False and len(opened) == 1     # ボタンを通さずに呼んでも同じ
    dlg.question.setText("how to find scratches? and dents"); _pump(0.05)
    assert dlg.btn_open.isEnabled()                                # 文が変わった: 連打ではない
    dlg.btn_open.click(); _pump(0.05)
    assert len(opened) == 2 and not dlg.btn_open.isEnabled()
    dlg.service_buttons["claude"].setChecked(True); _pump(0.05)
    assert dlg.btn_open.isEnabled()                                # 行き先が変わった
    dlg.service_buttons["pplx"].setChecked(True); _pump(0.05)
    assert not dlg.btn_open.isEnabled()
    _pump(1.0)                                                     # 間を置けば、同じ文でもまた押せる
    assert dlg.btn_open.isEnabled()
    dlg.btn_open.click(); _pump(0.05)
    assert len(opened) == 3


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
    """Program 欄の文面は、その文脈を選んだ時にだけ相談文に入る。エラーの文脈でも、そのエラーの行の文面は入らない
    (目印は、エラーの行そのものに置く)。"""
    win, opened = launch()
    token, on_error_line = "threshold_token_7391", "0.7391"
    win._program["edit"].setPlainText("gaussian (0.5, 0.5)\n# %s\nnot_an_op (%s, 0.5)\n" % (token, on_error_line))
    win._program["check"](); _pump(0.2)
    _select_op(win, "median")
    dlg = win._open_ask(); _pump()
    dlg.question.setText("what is wrong?")
    for kind in ("general", "op", "error"):
        _choose(dlg, kind)
        shown = dlg.preview.toPlainText()
        assert dlg.prompt() is not None and token not in shown and on_error_line not in shown, kind
        assert "Program is included" not in dlg.note.text()
        dlg.btn_open.click(); dlg.btn_copy.click(); _pump(0.05)
        assert token not in unquote(opened[-1]) and token not in _clip(), kind
        assert on_error_line not in unquote(opened[-1]) and on_error_line not in _clip(), kind
    assert len(opened) == 3
    assert "line 3: unknown op 'not_an_op'" in dlg.preview.toPlainText()      # エラーの文そのものは入っている
    _choose(dlg, "program")
    assert token in dlg.preview.toPlainText() and on_error_line in dlg.preview.toPlainText()
    assert ("The text of the Program is included. Local file paths in it are reduced to the file name."
            in dlg.note.text())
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


def test_a_long_program_says_in_the_note_and_in_the_text_that_it_was_cut(launch):
    """M6: 16,000 字を超える Program は切る。注記は「含まれます」でなく「先頭の 16000 字まで」と言い、相談文にも書く。"""
    win, _opened = launch(start_mode="python")
    body = "\n".join("x_%05d = %d  # a line of the user's program" % (i, i) for i in range(900)) + "\nLAST_LINE = 1\n"
    assert len(body) > 40000
    win._program["edit"].setPlainText(body); _pump(0.2)
    dlg = win._open_ask("program"); _pump()
    shown = dlg.preview.toPlainText()
    assert dlg.prompt().cut and "LAST_LINE" not in shown and "x_00000 = 0" in shown
    assert "only the first 16000 characters are pasted" in shown   # 相談文に
    note = dlg.note.text()
    assert "The Program is long: only its first 16000 characters are included" in note      # 注記に
    assert "The text of the Program is included." not in note and "exactly as it is" not in note
    dlg.btn_copy.click(); _pump()
    assert _clip() == shown and "LAST_LINE" not in _clip()
    win._program["edit"].setPlainText("x = 1\n"); dlg.refresh()
    assert not dlg.prompt().cut and "The text of the Program is included." in dlg.note.text()
    assert "The Program is long" not in dlg.note.text()


def test_a_long_error_text_says_in_the_note_that_it_was_cut(launch):
    win, _opened = launch()
    win._report_error("Run", RuntimeError("boom " + "detail " * 1200)); _pump()
    dlg = win._open_ask("error"); _pump()
    assert dlg.prompt().cut and "only the first 4000 characters are pasted" in dlg.preview.toPlainText()
    assert "The pasted text is long: only its first 4000 characters are included" in dlg.note.text()
    _choose(dlg, "general"); dlg.question.setText("q"); _pump(0.05)
    assert "The pasted text is long" not in dlg.note.text()


def test_an_untouched_empty_pipeline_is_an_empty_program(launch):
    win, _opened = launch()
    assert "empty pipeline" in win._program["edit"].toPlainText()   # 欄に出ている説明のコメント(利用者の文面ではない)
    dlg = win._open_ask("program"); _pump()
    assert dlg.kind() == "program" and dlg.prompt() is None
    assert dlg.preview.toPlainText() == "The Program is empty."


# ---- 下見に出ている文と、渡る文は、常に同じ(公開前の独立レビュー M2・M4・M5) ----
def test_a_change_in_studio_does_not_change_the_preview_until_read_again(launch):
    """M4: 窓を開いたまま Program を書き足す。窓が前に来ても、下見も、コピー・「開く」で渡る文も、読んだ時のまま。
    変わった事は 1 行で知らせる。「読み直す」を押すと、下見と渡る文が一緒に変わる。"""
    win, opened = launch()
    win._program["edit"].setPlainText("gaussian (0.5, 0.5)\n"); _pump(0.1)
    dlg = win._open_ask("program"); _pump()
    before = dlg.preview.toPlainText()
    assert "gaussian (0.5, 0.5)" in before and not dlg.is_stale()
    win._program["edit"].setPlainText("gaussian (0.5, 0.5)\n* api_key = ADDED_LATER\n"); _pump(0.3)
    assert dlg.preview.toPlainText() == before and not dlg.is_stale()        # 本体を触っただけ: 何も起きない
    _activate(dlg)                                                 # 窓が前に来た(ボタンを押す直前にも、これが来る)
    assert dlg.preview.toPlainText() == before == str(dlg.prompt())          # 下見は入れ替わらない
    assert dlg.is_stale() and dlg.stale.isVisible() and "Studio has changed since this text was read" in dlg.stale.text()
    dlg.btn_open.click(); dlg.btn_copy.click(); _pump()
    sent = unquote(opened[-1][len("https://www.perplexity.ai/search?q="):])
    assert sent == before == _clip() and "ADDED_LATER" not in sent           # 渡るのは、下見に出ていた文
    dlg.btn_reread.click(); _pump(0.05)                            # 読み直す: 下見と渡る文が、一緒に変わる
    after = dlg.preview.toPlainText()
    assert "ADDED_LATER" in after and after == str(dlg.prompt()) and not dlg.is_stale() and not dlg.stale.isVisible()
    dlg.btn_copy.click(); _pump()
    assert _clip() == after
    _activate(dlg)
    assert not dlg.is_stale() and dlg.preview.toPlainText() == after        # 変わっていなければ、知らせも出ない


def test_the_selected_operator_and_the_current_error_are_snapshots_too(launch):
    win, _opened = launch()
    _select_op(win, "median")
    _make_error(win)
    dlg = win._open_ask("op"); _pump()
    op_text = dlg.preview.toPlainText()
    assert _label(dlg, "op") == "The selected operator: median" and 'the operator "median"' in op_text
    _select_op(win, "gaussian"); _activate(dlg)
    assert dlg.preview.toPlainText() == op_text and _label(dlg, "op") == "The selected operator: median"
    assert dlg.is_stale()
    dlg.refresh()
    assert _label(dlg, "op") == "The selected operator: gaussian" and not dlg.is_stale()
    assert 'the operator "gaussian"' in dlg.preview.toPlainText() and "median" not in dlg.preview.toPlainText()[:200]
    _choose(dlg, "error")
    err_text = dlg.preview.toPlainText()
    assert "unknown op 'not_an_op'" in err_text and not dlg.is_stale()
    _make_error(win, "gaussian (0.5, 0.5)\n"); _activate(dlg)       # 本体でエラーを直した
    assert dlg.preview.toPlainText() == err_text and dlg.kind() == "error" and dlg.is_stale()
    dlg.btn_reread.click(); _pump(0.05)
    assert dlg.kind() == "general" and not dlg.kind_enabled("error") and not dlg.is_stale()
    # 課題からの文脈は、本体の選択と関係が無い: 古くならない
    dlg.question.setText("q"); _select_op(win, "median"); _make_error(win); _activate(dlg)
    assert not dlg.is_stale()
    # 文脈を選び直すと、その時の Studio から読む(選択肢の文も一緒に変わる)
    _choose(dlg, "op")
    assert _label(dlg, "op") == "The selected operator: median" and 'the operator "median"' in dlg.preview.toPlainText()


def test_what_was_pointed_at_with_a_right_click_stays_that_thing(launch):
    """M2: 右クリックで開いた op・エラーは、本体の選択が変わっても、その対象のまま。窓には、その名前を出す。
    次に開くか「読み直す」を押すと、本体の今の選択に替わる。"""
    win, _opened = launch()
    _select_op(win, "median")
    items = dict((label, cb) for label, cb in win._ctx["operators"]() if cb is not None)
    items["Ask an AI about this operator…"](); _pump()
    dlg = win._ask_dlg
    assert _label(dlg, "op") == "The operator you right-clicked: median"
    median_text = dlg.preview.toPlainText()
    _select_op(win, "gaussian"); _activate(dlg)
    assert _label(dlg, "op") == "The operator you right-clicked: median" and dlg.preview.toPlainText() == median_text
    assert not dlg.is_stale()                                      # 指した対象は、本体の選択に引きずられない
    _choose(dlg, "general"); _choose(dlg, "op")                    # 文脈を行き来しても、指した対象のまま
    assert dlg.preview.toPlainText() == median_text
    dlg.btn_reread.click(); _pump(0.05)                            # 読み直す: 本体の今の選択へ
    assert _label(dlg, "op") == "The selected operator: gaussian" and 'the operator "gaussian"' in dlg.preview.toPlainText()
    # エラー
    _make_error(win, "gaussian (0.5, 0.5)\nmedian (0.5, 0.5)\nnot_an_op (0.5, 0.5)\n")
    win._problems_list.setCurrentRow(0)
    dict(win._ctx["problems"]())["Ask an AI about this error…"](); _pump()
    assert dlg.kind() == "error" and _label(dlg, "error") == "The error you right-clicked: line 3: unknown op 'not_an_op'"
    err_text = dlg.preview.toPlainText()
    _make_error(win, "gaussian (0.5, 0.5)\nother_bad_op (0.1, 0.2)\n"); _activate(dlg)      # 別のエラーに変わった
    assert dlg.preview.toPlainText() == err_text and "not_an_op" in err_text and "other_bad_op" not in err_text
    assert _label(dlg, "error").startswith("The error you right-clicked: ")
    dlg.btn_copy.click(); _pump()
    assert _clip() == err_text                                     # 渡るのは、下見に出ている、指したエラー
    # Help から開き直すと、指した対象は外れる(次に開くまで、の約束)
    win._actions["ask_ai"].trigger(); _pump()
    _choose(dlg, "error")
    assert _label(dlg, "error") == "The current error: line 2: unknown op 'other_bad_op'"
    assert "other_bad_op" in dlg.preview.toPlainText() and "not_an_op" not in dlg.preview.toPlainText()
    _choose(dlg, "op")
    assert _label(dlg, "op") == "The selected operator: gaussian"


def test_the_operator_of_the_stage_list_does_not_flip_when_the_window_takes_focus(launch):
    """M5: 段の一覧で選んで「?」を開く。窓に焦点が移っても・読み直しても、op の一覧の別の op に入れ替わらない
    (焦点でなく、最後に触った一覧で決める)。"""
    win, _opened = launch()
    win._program["edit"].setPlainText("gaussian (0.5, 0.5)\notsu (0.5, 0.5)\n")
    win._program["check"](); win._program["apply"](); _pump(0.5)
    _select_op(win, "median")
    stages = win._stage_list
    assert stages.count() == 2
    win.activateWindow(); _pump(0.2)
    stages.setCurrentRow(1); stages.setFocus(); _pump(0.2)
    assert stages.hasFocus(), "the stage list could not take focus in this run"
    win._actions["ask_ai"].trigger(); _pump(0.3)
    dlg = win._ask_dlg
    assert _label(dlg, "op") == "The selected operator: otsu"
    assert not stages.hasFocus()                                   # 焦点は、もう窓の側に在る
    _activate(dlg); _activate(dlg)
    assert _label(dlg, "op") == "The selected operator: otsu" and not dlg.is_stale()
    dlg.btn_reread.click(); _pump(0.05)
    assert _label(dlg, "op") == "The selected operator: otsu"
    _choose(dlg, "op")
    assert 'the operator "otsu"' in dlg.preview.toPlainText()
    win.activateWindow(); _pump(0.2)                               # op の一覧を触ると、そちらの op になる
    win._op_list.setFocus(); _pump(0.2)
    assert win._op_list.hasFocus()
    dlg.refresh()
    assert _label(dlg, "op") == "The selected operator: median"


# ---- いまのエラー(公開前の独立レビュー M1) ----
def test_the_current_error_is_the_newest_failure_not_the_first_of_the_session(launch):
    win, _opened = launch()
    win._report_error("First failure", RuntimeError("FIRST-TOKEN happened long ago")); _pump()
    win._report_error("Second failure", RuntimeError("SECOND-TOKEN is the latest")); _pump()
    dlg = win._open_ask("error"); _pump()
    shown = dlg.preview.toPlainText()
    assert "SECOND-TOKEN" in shown and "FIRST-TOKEN" not in shown
    assert _block(shown).startswith("Second failure\n")            # 題は、何をしようとして失敗したか
    assert "The step could not run" not in shown
    assert _label(dlg, "error") == "The current error: Second failure"
    # Program 欄のエラーが後から出れば、それがいちばん新しい。その後で別の失敗を知らせれば、またそちら
    _make_error(win); dlg.refresh()
    assert "unknown op 'not_an_op'" in dlg.preview.toPlainText() and "SECOND-TOKEN" not in dlg.preview.toPlainText()
    win._report_error("Third failure", RuntimeError("THIRD-TOKEN")); _pump(); dlg.refresh()
    assert "THIRD-TOKEN" in dlg.preview.toPlainText() and "not_an_op" not in dlg.preview.toPlainText()
    # Problems 欄には全部が残っている(右クリックで、古い失敗も聞ける)
    rows = [win._problems_list.item(i).text() for i in range(win._problems_list.count())]
    assert sum("FIRST-TOKEN" in r for r in rows) == 1 and sum("THIRD-TOKEN" in r for r in rows) == 1


def test_a_failure_is_not_the_current_error_any_more_after_a_clean_run(launch):
    """保存に 1 回失敗 → その後、正しいパイプラインを適用して実行(エラーなし)。「いまのエラー」は、もう無い。"""
    win, _opened = launch()
    dlg = win._open_ask(); _pump()
    assert not dlg.kind_enabled("error")
    win._report_error("Could not save", RuntimeError("disk full at 10:00")); _pump()
    dlg.refresh()
    assert dlg.kind_enabled("error")
    _choose(dlg, "error")
    assert "disk full at 10:00" in dlg.preview.toPlainText()
    win._program["edit"].setPlainText("gaussian (0.5, 0.5)\notsu (0.5, 0.5)\n"); win._program["check"](); _pump(0.1)
    win._program["apply"](); _pump(0.5)
    dlg.refresh()
    assert not dlg.kind_enabled("error") and dlg.kind() == "general"
    assert _label(dlg, "error") == "The current error (there is none)"
    win._program["run"](True); _pump(0.5)
    dlg.refresh()
    assert not dlg.kind_enabled("error")
    rows = [win._problems_list.item(i).text() for i in range(win._problems_list.count())]
    assert any("disk full at 10:00" in r for r in rows)            # Problems 欄の行は残る(消すのは「いまのエラー」だけ)
    # 実行の失敗は、次の実行を始めるまで「いまのエラー」
    real = studio.api.run_pipeline

    def _boom(v, stages, **kw):
        if len(stages) == 1 and stages[0][0] == "otsu":
            raise RuntimeError("otsu exploded on purpose")
        return real(v, stages, **kw)
    studio.api.run_pipeline = _boom
    try:
        win._program["run"](True); _pump(0.3)
    finally:
        studio.api.run_pipeline = real
    dlg.refresh(); _choose(dlg, "error")
    shown = dlg.preview.toPlainText()
    assert "otsu exploded on purpose" in shown and "line 2 of the Program" in shown
    assert _block(shown).startswith("The step could not run\n")    # 段の実行の失敗: 題は元から正しい
    win._program["run"](True); _pump(0.5)                          # 直して(元に戻して)もう一度走らせる
    dlg.refresh()
    assert not dlg.kind_enabled("error")


@pytest.mark.parametrize("action", ["run", "step", "continue", "run_selection", "run_all", "run_all_async"])
def test_starting_a_run_of_the_program_ends_an_earlier_failure(launch, action):
    """Program の実行・1 段進む・続き・選んだ行の実行・全体の実行、のどれを始めても、前に知らせた失敗は「いまのエラー」で
    なくなる。"""
    win, _opened = launch()
    win._program["edit"].setPlainText("gaussian (0.5, 0.5)\notsu (0.5, 0.5)\n"); win._program["check"](); _pump(0.1)
    win._program["apply"](); _pump(0.5)
    win._report_error("Could not save", RuntimeError("disk full at 10:00")); _pump()
    dlg = win._open_ask("error"); _pump()
    assert dlg.kind() == "error" and "disk full at 10:00" in dlg.preview.toPlainText()
    if action == "run":
        win._program["run"](True)
    elif action == "run_all":
        win._do_run_all()
    elif action == "run_all_async":
        win._do_run_all_async()
    else:
        win._program[action]()
    _pump(1.0 if action == "run_all_async" else 0.4)
    assert win._state.get("program_error") is None                 # 実行そのものは、失敗していない
    dlg.refresh()
    assert not dlg.kind_enabled("error") and dlg.kind() == "general"


def test_a_failure_reported_while_applying_the_program_stays_the_current_error(launch):
    """適用の途中で知らせた失敗(受け付けなかった set_system の行)は、その適用が始めた実行に消されない。"""
    win, _opened = launch()
    win._report_error("Could not save", RuntimeError("an older failure")); _pump()
    win._program["edit"].setPlainText("set_system ('no_such_parameter', 3)\ngaussian (0.5, 0.5)\n")
    win._program["check"](); _pump(0.1)
    reported = len(win._state["structured_errors"])
    win._program["apply"](); _pump(0.8)
    assert len(win._state["structured_errors"]) == reported + 1    # その行は、実際に受け付けられなかった
    dlg = win._open_ask("error"); _pump()
    shown = dlg.preview.toPlainText()
    assert dlg.kind() == "error" and "no_such_parameter" in shown and "an older failure" not in shown


def test_replacing_the_input_image_ends_an_earlier_failure(launch):
    import sample_images
    win, _opened = launch()
    win._report_error("Could not open image", RuntimeError("that file was broken")); _pump()
    dlg = win._open_ask("error"); _pump()
    assert dlg.kind() == "error" and "that file was broken" in dlg.preview.toPlainText()
    name = sample_images.names()[0]
    win._load_sample_image(name); _pump(0.4)
    assert win._state.get("input_sample") == name
    dlg.refresh()
    assert not dlg.kind_enabled("error") and dlg.kind() == "general"


def test_saving_a_file_successfully_ends_an_earlier_failure(launch, tmp_path, monkeypatch):
    """保存に失敗 → 場所を変えて保存できた。前の失敗は、もう「いまのエラー」ではない(入力の画像は同じまま)。"""
    from PySide6 import QtWidgets
    win, _opened = launch()
    win._program["edit"].setPlainText("gaussian (0.5, 0.5)\n"); win._program["check"](); _pump(0.1)
    win._program["apply"](); _pump(0.5)
    win._report_error("Could not save pipeline", "%s\n\n%s" % (WIN_SECRET, "access denied")); _pump()
    dlg = win._open_ask("error"); _pump()
    assert dlg.kind() == "error" and "access denied" in dlg.preview.toPlainText()
    out = str(tmp_path / "saved_pipeline.json")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a, **k: (out, "JSON (*.json)"))
    assert win._buttons["save_pipeline"].isEnabled()
    win._buttons["save_pipeline"].click(); _pump(0.3)
    assert os.path.exists(out) and win._state.get("pipe_path") == os.path.abspath(out)
    dlg.refresh()
    assert not dlg.kind_enabled("error") and dlg.kind() == "general"


def test_opening_a_file_successfully_ends_an_earlier_failure(launch, tmp_path):
    import imgio
    win, _opened = launch()
    assert win._load_image_path(WIN_SECRET) is False; _pump()
    dlg = win._open_ask("error"); _pump()
    shown = dlg.preview.toPlainText()
    assert dlg.kind() == "error" and _block(shown).startswith("Could not open image: ")
    assert "The file does not exist" in shown
    good = str(tmp_path / "good.png")
    imgio.save(good, studio.demo_image(32))
    assert win._load_image_path(good) is True; _pump(0.3)
    dlg.refresh()
    assert not dlg.kind_enabled("error") and dlg.kind() == "general"


# ---- エラーの文に、手元のパスを入れない(公開前の独立レビュー S1) ----
def _assert_no_secret_anywhere(dlg, opened, name, *, name_only=False):
    """いまの下見・選択肢の文・注記・「開く」で渡る URL・クリップボードのどこにも、利用者名・フォルダ名が無い。"""
    dlg.with_names.setChecked(True)                           # 名前も渡すと選んだ時でも、フォルダ名と利用者名は出ない
    shown = dlg.preview.toPlainText()
    assert dlg.kind() == "error" and dlg.prompt() is not None
    assert _no_secret(shown) == [], shown
    if name_only:
        assert name in shown and dlg.prompt().paths_hidden == 0
    else:
        assert "<…>/" + name in shown and dlg.prompt().paths_hidden >= 1
        assert "written as <…>/name" in shown                      # 落とした事を、相談文に書く
    assert _no_secret(_label(dlg, "error")) == [] and "C:" not in _label(dlg, "error")
    if not name_only:
        assert "Local file paths were reduced to the file name" in dlg.note.text()
    before = len(opened)
    dlg.question.setText("q %d" % before); _pump(0.03)             # 連打の間を置く決まりに掛からないよう、文を変える
    dlg.btn_open.click(); dlg.btn_copy.click(); _pump(0.05)
    assert len(opened) == before + 1
    assert _no_secret(unquote(opened[-1])) == [] and _no_secret(_clip()) == []
    assert _clip() == dlg.preview.toPlainText()


def test_a_missing_image_puts_no_folder_or_user_name_into_the_question(launch):
    """存在しない画像を開く →「いまのエラー」。フルパスは、ファイル名だけになる(Windows の形・POSIX の形)。"""
    win, opened = launch()
    dlg = None
    for path in (WIN_SECRET, NIX_SECRET, "file:///C:/Users/taro.yamada/Documents/secret project/no_such_image.png"):
        assert win._load_image_path(path) is False; _pump()
        dlg = win._open_ask("error"); _pump()
        _assert_no_secret_anywhere(dlg, opened, "no_such_image.png")
        assert _block(dlg.preview.toPlainText()).startswith("Could not open image: ")
    assert "Detail" in dlg.preview.toPlainText()                   # Detail の行も貼ってある(そこのパスも落ちている)


def test_the_name_of_the_error_in_the_window_never_shows_a_folder(launch):
    """「何について聞くか」の選択肢には、エラーの文の先頭を出す。そこにもパスを出さない。"""
    win, opened = launch()
    dlg = win._open_ask("error", error={"text": "%s\n\nboom" % WIN_SECRET, "line": None}); _pump()
    assert _label(dlg, "error") == "The error you right-clicked: <…>/no_such_image.png"
    _assert_no_secret_anywhere(dlg, opened, "no_such_image.png")
    long = {"text": "could not read %s because the header is damaged and the rest is long" % NIX_SECRET}
    dlg = win._open_ask("error", error=long); _pump()
    label = _label(dlg, "error")
    assert label.startswith("The error you right-clicked: could not read <…>/no_such_image.png") and label.endswith("…")
    assert _no_secret(label) == [] and len(label) == len("The error you right-clicked: ") + 49


def test_a_broken_pipeline_file_puts_no_folder_or_user_name_into_the_question(launch, tmp_path):
    """壊れたパイプライン JSON を開く: パスは 2 回入る(原因の行と Detail の行)。どちらも落ちる。"""
    win, opened = launch()
    folder = tmp_path / "Users" / "taro.yamada" / "Documents" / "secret project"
    folder.mkdir(parents=True)
    bad = folder / "broken_pipeline.json"
    bad.write_text("{ this is not json", encoding="utf-8")
    win._open_pipe_path(str(bad)); _pump()
    rows = [i for i in range(win._problems_list.count()) if "broken_pipeline.json" in win._problems_list.item(i).text()]
    assert rows
    win._problems_list.setCurrentRow(rows[0])
    from PySide6 import QtGui, QtWidgets
    menu = QtWidgets.QMenu(win)
    label = "Ask an AI about this error…"
    callback = dict(win._ctx["problems"]())[label]
    action = QtGui.QAction(label, menu)
    action.triggered.connect(callback)
    menu.addAction(action)
    action.trigger()                                           # Problems の本物の QAction 入口
    _pump()
    dlg = win._ask_dlg
    _assert_no_secret_anywhere(dlg, opened, "broken_pipeline.json", name_only=True)
    shown = dlg.preview.toPlainText()
    assert shown.count("broken_pipeline.json") >= 2 and dlg.prompt().paths_hidden == 0
    assert str(tmp_path) not in shown and tmp_path.as_posix() not in shown and tmp_path.name not in shown
    assert _block(shown).startswith("Could not open pipeline: ") and "The step could not run" not in shown
    # Problems 欄のその行の右クリックでも同じ
    rows = [i for i in range(win._problems_list.count()) if "broken_pipeline.json" in win._problems_list.item(i).text()]
    assert rows
    win._problems_list.setCurrentRow(rows[0])
    dict(win._ctx["problems"]())["Ask an AI about this error…"](); _pump()
    assert _label(dlg, "error").startswith("The error you right-clicked: Could not open pipeline")
    _assert_no_secret_anywhere(dlg, opened, "broken_pipeline.json", name_only=True)


def _report_error_shapes():
    """studio.py のファイル操作失敗に渡す path context を AST で数える。"""
    with open(os.path.join(ROOT, "studio.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id != "report_error":
            continue
        kws = {kw.arg for kw in node.keywords}
        if "open_path" in kws or "save_path" in kws:
            out.append((node.lineno, kws))
    return out


def test_every_failure_that_reports_a_path_and_an_error_is_hidden(launch):
    """ファイル操作は path context を渡し、文字列に path と例外を連結しない。"""
    shapes = _report_error_shapes()
    assert len(shapes) >= 12, shapes
    assert all("open_path" in kws or "save_path" in kws for _line, kws in shapes)
    with open(os.path.join(ROOT, "studio.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    formatted = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "report_error" \
                and len(node.args) >= 2 and isinstance(node.args[1], ast.BinOp) \
                and isinstance(node.args[1].op, ast.Mod) and "\\n\\n%s" in ast.unparse(node.args[1]):
            formatted.append(node.lineno)
    assert formatted == []


def test_a_stage_that_fails_with_a_path_in_its_message_is_hidden_too(launch):
    win, opened = launch()
    win._program["edit"].setPlainText("gaussian (0.4, 0.5)\ninvert (0.5, 0.5)\n")
    win._program["check"](); win._program["apply"](); _pump(0.5)
    real = studio.api.run_pipeline

    def _boom(v, stages, **kw):
        if len(stages) == 1 and stages[0][0] == "invert":
            raise RuntimeError(r"cannot read C:\Users\taro.yamada\Documents\secret project\lens.json (shape (3, 4))")
        return real(v, stages, **kw)
    studio.api.run_pipeline = _boom
    try:
        win._program["run"](True); _pump(0.3)
    finally:
        studio.api.run_pipeline = real
    dlg = win._open_ask("error"); _pump()
    _assert_no_secret_anywhere(dlg, opened, "lens.json")
    assert "line 2 of the Program" in dlg.preview.toPlainText()


def test_local_paths_in_the_program_text_are_hidden_and_the_note_says_so(launch):
    """Program 欄の文面は利用者が選んで入れる物だが、中のパスは落とす(注記にそう書く)。下見に出るのは、落とした後の文。"""
    win, opened = launch(start_mode="python")
    win._program["edit"].setPlainText("import fullseye as fs\nimg = fs.load(r'%s')\nout = fs.save(\"%s\", img)\n"
                                      % (WIN_SECRET, NIX_SECRET))
    dlg = win._open_ask("program"); _pump()
    shown = dlg.preview.toPlainText()
    assert _no_secret(shown) == []
    assert "img = fs.load(r'<…>/no_such_image.png')" in shown and 'out = fs.save("<…>/no_such_image.png", img)' in shown
    assert "Local file paths in it are reduced to the file name." in dlg.note.text()
    assert "exactly as it is" not in dlg.note.text()
    dlg.btn_copy.click(); dlg.btn_open.click(); _pump()
    assert _clip() == shown and _no_secret(unquote(opened[-1])) == []
    # 質問に書いたパスも同じ
    _choose(dlg, "general")
    dlg.question.setText("why can I not open %s" % WIN_SECRET); _pump(0.05)
    assert _no_secret(dlg.preview.toPlainText()) == [] and "<…>/no_such_image.png" in dlg.preview.toPlainText()
    assert "Local file paths were reduced to the file name" in dlg.note.text()


def test_the_description_of_no_shipped_operator_is_changed_by_the_path_hiding(launch):
    """op の一覧の全部について、相談文に貼る説明(署名の欄の文 + ページの文)に、落とす処理が掛かる所が無い。"""
    win, _opened = launch()
    dlg = win._open_ask(); _pump()
    names = _all_listed_ops(win)
    assert len(names) >= 900, len(names)
    for name in names:
        text = dlg._call("op_help", name) or ""
        assert len(text) > 20, name
        assert ask.hide_local_paths(text) == text, name
        assert ask.build_prompt("op", "en", "", op=name, op_help=text).paths_hidden == 0, name


def _all_listed_ops(win):
    """op の一覧に出せる op の全部(「いまの入力に合う物だけ」の絞り込みを外して数える)。"""
    from PySide6 import QtCore
    win._ops_fit["check"].setChecked(False); _pump(0.3)
    lst = win._op_list
    return sorted({lst.item(i).data(QtCore.Qt.UserRole) for i in range(lst.count())} - {None})


def test_an_operator_without_a_page_gets_no_generated_card(launch):
    """ヘルプのページの書かれていない op(一般アルゴリズムの段の op など)に Studio が出す「生成したカード」は、相談文に
    貼らない(2-D の op の型で書いた文で、その op には当てはまらない)。貼るのは、署名の欄の文と、在ればその族のページ。"""
    win, _opened = launch()
    dlg = win._open_ask(); _pump()
    pageless = [n for n in _all_listed_ops(win) if not studio.help_langs_available(n, "2d", "op")]
    assert len(pageless) >= 30, len(pageless)
    for name in pageless:
        card = ask.plain_help(studio.op_help_html(name, "en", meta=studio._op_row(name), dim="2d"))
        heading = card.split("\n")[0]
        assert name in heading and len(card) > 100, name            # カードは実際に在る(比べる相手が空でない)
        text = dlg._call("op_help", name) or ""
        assert name in text and heading not in text, name
        assert "it has no a/b knobs" not in text, name


def test_a_long_problem_row_is_asked_with_its_full_text(launch):
    """Problems 欄の行は 200 字で切ってある。右クリックで聞く時は、Program 欄が持つ全文を使う。"""
    win, _opened = launch()
    long_name = "not_an_op_" + "x" * 240
    _make_error(win, "gaussian (0.5, 0.5)\n%s (0.5, 0.5)\n" % long_name)
    row = win._problems_list.item(0).text()
    assert row.startswith("✕") and row.endswith("…") and long_name not in row and len(row) <= 202
    win._problems_list.setCurrentRow(0)
    dict(win._ctx["problems"]())["Ask an AI about this error…"](); _pump()
    dlg = win._ask_dlg
    shown = dlg.preview.toPlainText()
    assert dlg.kind() == "error" and long_name in shown and "…" not in _block(shown)
    assert "line 2 of the Program" in shown and "✕" not in shown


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
    assert [label for label, _cb in win._ctx["problems"]()] == [
        "Copy table (TSV+HTML)"
    ]                                                               # 問題なしでも表はコピーできる
    _make_error(win, "gaussian (0.5, 0.5)\nmedian (0.5, 0.5)\nnot_an_op (0.5, 0.5)\n")
    rows = [win._problems_list.item(i).text() for i in range(win._problems_list.count())]
    assert rows and rows[0].startswith("✕") and "not_an_op" in rows[0]
    win._problems_list.setCurrentRow(0)
    items = dict(win._ctx["problems"]())
    assert list(items) == ["Copy table (TSV+HTML)", "---", "Ask an AI about this error…"]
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
    assert shown[0] == ["Copy table (TSV+HTML)", "Ask an AI about this error…"]
    assert shown[1][-1] == "Ask an AI about this operator…" and "Operator help…" in shown[1]


def test_every_control_of_the_window_explains_itself(launch):
    from PySide6 import QtWidgets as W
    win, _opened = launch()
    dlg = win._open_ask(); _pump()
    controls = [x for cls in (W.QPushButton, W.QComboBox, W.QRadioButton, W.QLineEdit, W.QPlainTextEdit)
                for x in dlg.findChildren(cls)
                if not x.objectName().startswith("qt_") and not isinstance(x.parentWidget(), W.QComboBox)]
    assert len(controls) == 10, [type(x).__name__ for x in controls]  # 4 ボタン・選択・3 つの AI・質問・下見
    for x in controls:
        tip = x.toolTip().strip()
        assert tip and tip.lower() != (x.text() if hasattr(x, "text") else "").strip().lower(), type(x).__name__
    assert dlg.question.placeholderText()
    assert dlg.btn_reread.text() == "Read again" and "from Studio again" in dlg.btn_reread.toolTip()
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


def test_japanese_ui_leaves_no_english_text_in_the_window(launch, monkeypatch):
    win, opened = launch()
    win._apply_language("ja"); _pump(0.2)
    assert win._actions["ask_ai"].text() == "AI に聞く…" and _CJK.search(win._actions["ask_ai"].toolTip())
    assert win._ask_button.toolTip().startswith("AI に聞く — ")
    _select_op(win, "median")
    _make_error(win)
    assert [label for label, _cb in win._ctx["operators"]()][-1] == "この op を AI に聞く…"
    win._problems_list.setCurrentRow(0)
    assert [label for label, _cb in win._ctx["problems"]()] == [
        "表をコピー(TSV+HTML)", "---", "このエラーを AI に聞く…"
    ]
    dlg = win._open_ask(); _pump()
    assert dlg.windowTitle() == "AI に聞く" and dlg.preview.toPlainText() == "先に、質問を書いてください。"
    for platform in ("linux", "win32"):                            # リンクに収まる時の文・収まらない時の文の両方
        monkeypatch.setattr(ask, "_platform", lambda name=platform: name)
        for kind in ask.KINDS:
            _choose(dlg, kind)
            texts = _window_texts(dlg)
            assert len(texts) >= 27, len(texts)
            english = [t for t in texts if not _CJK.search(t)]
            assert english == [], (kind, english)
    assert dlg.btn_copy.text() == "相談文をコピー" and dlg.btn_reread.text() == "読み直す"
    assert _label(dlg, "error").startswith("いまのエラー: ") and _label(dlg, "op") == "選んでいる op「median」"
    assert "Studio 自身は何も送りません" in dlg.note.text()
    assert "Program 欄の文面が含まれます。文面の中の手元のパスは、ファイル名だけにして渡します。" in dlg.note.text()
    assert "そのまま含まれます" not in dlg.note.text()
    monkeypatch.setattr(ask, "_platform", lambda: "linux")
    _choose(dlg, "general"); dlg.question.setText("傷を見つけたい"); _pump(0.05)
    assert dlg.btn_open.text() == "Perplexity で開く"
    _choose(dlg, "op")
    text = dlg.preview.toPlainText()
    assert text.startswith("画像処理ライブラリ Fullseye(") and "op「median」" in text
    assert "日本語で答えてください。" in text and "つまみ a — " in text
    dlg.btn_copy.click(); _pump()
    assert dlg.status.text() == "相談文をクリップボードに写しました。" and _clip() == text and opened == []
    win._program["edit"].setPlainText("gaussian (0.5, 0.5)\n"); _activate(dlg)
    assert not dlg.is_stale()                                      # op の文脈: Program が変わっても古くない
    _select_op(win, "gaussian"); _activate(dlg)
    assert dlg.is_stale() and dlg.stale.text().startswith("⚠ この文を読んだ後で、Studio の側が変わりました")
    # パスを落とした時の注記と、相談文の 1 行
    win._report_error("Could not open image", "%s\n\n%s" % (WIN_SECRET, "boom")); _pump()
    dlg.refresh(); _choose(dlg, "error")
    assert "手元のファイルのパスは、ファイル名だけにしました" in dlg.note.text()
    assert "フォルダ名とファイル名を伏せて「<…>/ファイル」と書いてあります" in dlg.preview.toPlainText()
    assert _no_secret(dlg.preview.toPlainText()) == []
    assert [t for t in _window_texts(dlg) if not _CJK.search(t)] == []


@pytest.mark.parametrize("lang", [lang for lang in LANGS if lang not in ("en", "ja")])
def test_the_other_languages_translate_the_window_and_ask_for_their_language(launch, lang):
    win, _opened = launch()
    _select_op(win, "median")
    _make_error(win)
    dlg = win._open_ask(); _pump()
    english = {t for t in _window_texts(dlg)}
    assert len(english) >= 27, len(english)
    win._apply_language(lang); _pump(0.2)                          # 開いたまま言語を切り替える
    assert win._actions["ask_ai"].text() != "Ask an AI…"
    now = _window_texts(dlg)
    assert len(now) >= 27 and not [t for t in now if t in english], [t for t in now if t in english]
    _choose(dlg, "op")
    text = dlg.preview.toPlainText()
    name = {"zh": "Simplified Chinese", "tw": "Traditional Chinese", "ko": "Korean", "de": "German",
            "hi": "Hindi"}[lang]
    assert text.startswith('I have a question about the operator "median"') and "Answer in %s" % name in text


def test_without_a_hook_a_headless_run_never_starts_a_browser(monkeypatch):
    """口を差し替えていない時、画面の無い実行では本物のブラウザを開かない。環境変数の形(引数つき・大文字)と、実際に
    動いているプラットフォームの名前(``-platform offscreen`` で起こした時は、環境変数が無い)の両方を見る。"""
    pytest.importorskip("PySide6")
    from PySide6 import QtGui, QtWidgets
    import studio_ask_qt
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    calls = []
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", lambda url: calls.append(url) or True)
    monkeypatch.setattr(studio_ask_qt, "OPEN_URL_HOOK", None)
    assert studio_ask_qt.HEADLESS_PLATFORMS == ("offscreen", "minimal", "minimalegl")
    monkeypatch.setattr(studio_ask_qt, "_qt_platform", lambda: "windows")     # 動いているのは画面つき、という事にする
    for value in ("offscreen", "offscreen:size=800x600", "OFFSCREEN", " Offscreen ", "minimal", "minimalegl"):
        monkeypatch.setenv("QT_QPA_PLATFORM", value)
        assert studio_ask_qt._open_url("https://example.invalid/?q=x") is False and calls == [], value
    for name in ("offscreen", "Minimal", "minimalegl"):                       # 環境変数は無い / 別の値でも、実際が画面なし
        monkeypatch.setattr(studio_ask_qt, "_qt_platform", lambda name=name: name)
        for value in (None, "", "windows", "xcb"):
            if value is None:
                monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
            else:
                monkeypatch.setenv("QT_QPA_PLATFORM", value)
            assert studio_ask_qt._open_url("https://example.invalid/?q=x") is False and calls == [], (name, value)
    monkeypatch.undo()                                             # 本物の判定: この試験の実行は画面なし
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", lambda url: calls.append(url) or True)
    monkeypatch.setattr(studio_ask_qt, "OPEN_URL_HOOK", None)
    assert studio_ask_qt._qt_platform() in studio_ask_qt.HEADLESS_PLATFORMS
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    assert studio_ask_qt._open_url("https://example.invalid/?q=x") is False and calls == []
    # 画面の在る実行: 既定の口が、渡した URL を 1 回だけ開く
    monkeypatch.setattr(studio_ask_qt, "_qt_platform", lambda: "windows")
    monkeypatch.setenv("QT_QPA_PLATFORM", "windows")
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
    assert dlg.layout().count() >= 7                               # 窓の配置は実際に組まれている
    assert made_by_qt() - before == set()
    for kind in ("op", "program", "general"):
        _choose(dlg, kind)
    dlg.btn_reread.click(); _activate(dlg)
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
    assert dlg.isVisible() and "Could not start the browser. Copy the question" in dlg.status.text()
    monkeypatch.setattr(studio_ask_qt, "OPEN_URL_HOOK", lambda url: False)
    assert dlg.open_in_service() is False and "Could not start the browser" in dlg.status.text()
    assert opened == [] and _clip() == SENTINEL                    # 開けなかった時、リンクに収まる文はコピーもしない
    assert dlg.btn_open.isEnabled()                                # 開けなかった: 間を置かずに、もう一度押せる
    monkeypatch.setattr(studio_ask_qt, "OPEN_URL_HOOK", lambda url: opened.append(url) or True)
    assert dlg.open_in_service() is True and len(opened) == 1      # (連打の間を置く決まりは、開けた時だけ)


def test_the_command_is_in_the_palette_and_has_no_default_key(launch):
    import studio_keymap as km
    win, _opened = launch()
    assert km.BY_ID["ask_ai"].keys == () and km.BY_ID["ask_ai"].scope == "window"
    assert win._actions["ask_ai"].objectName() == "keymap:ask_ai"
    assert "ask_ai" in studio.PALETTE_WORDS and "質問" in studio.PALETTE_WORDS["ask_ai"]
    labels = ["▸ " + win._actions[k].text() + " " + studio.PALETTE_WORDS.get(k, "") for k in win._actions]
    best = [labels[i] for i in studio.palette_filter(labels, "chatgpt")]
    assert best and best[0].startswith("▸ Ask an AI…")


def test_a_key_the_user_bound_in_an_earlier_version_is_not_dropped():
    """新しい命令に既定のキーを付けると、利用者が前の版で同じキーに割り当てていた命令が、設定を読む時に落ちる
    (当たった上書きの側を捨てる決まり)。だから「AI に聞く」に既定のキーは無い。利用者は自分で割り当てられる。"""
    import studio_keymap as km
    for preset in km.PRESETS:
        assert km.preset_keys(preset, "ask_ai") == ()
    saved = json.dumps({"format": km.FORMAT, "version": km.VERSION, "preset": km.DEFAULT_PRESET,
                        "bindings": {"help_here": ["Ctrl+Shift+F1"]}})
    keymap, problems = km.from_settings_text(saved)
    assert [p for p in problems if p.level == "error"] == [], problems
    assert keymap.keys("help_here") == ("Ctrl+Shift+F1",) and km.dropped_commands(problems) == []
    mine = km.Keymap()
    assert [p for p in mine.assign("ask_ai", ("Ctrl+Shift+F1",)) if p.level == "error"] == []
    assert mine.keys("ask_ai") == ("Ctrl+Shift+F1",)


# --------------------------------------------------------------------------- #
# 2026-12-28: ファイル名も、選んだ時だけ(人や取引先の名前が入っている事がある)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("text, want", [
    ("cannot read C:\\Users\\x\\clinic\\Yamada Taro.png: no such file", "cannot read <…>/file: no such file"),
    ("No such file: '/home/x/data/山田 太郎.dcm'", "No such file: '<…>/file'"),
    ("could not open part_7.PNG, retry", "could not open <…>/file, retry"),
    ("failed: '田中 一郎.tif' is empty", "failed: '<…>/file' is empty"),
    ("np.load failed at numpy.random.default_rng, a.b, 0.5.", "np.load failed at numpy.random.default_rng, a.b, 0.5."),
])
def test_file_names_in_an_error_go_in_only_when_chosen(text, want):
    done = ask.build_prompt("error", "en", "", error=text)
    assert done.pasted == want and done.names_hidden == want.count("<…>/file") and ("<…>/file:" in done.replace(want, "")) == bool(done.names_hidden)
    named = ask.build_prompt("error", "en", "", error=text, names=True)
    assert named.pasted == ask.hide_local_paths(text) and named.names_hidden == 0
    program = ask.build_prompt("program", "en", "", program="x = read('Yamada.png')  # Taro")
    assert "Yamada.png" in program and "# Taro" in program       # 人が自分で選んで渡す物


def test_the_box_for_the_names_belongs_to_the_error_and_is_off_at_every_opening(launch):
    import studio_ask_qt as qt
    win, _opened = launch()
    error = {"text": "cannot read C:\\clinic\\Yamada Taro.png: gone", "line": None}
    win._open_ask("error", error=error)
    dlg = win._ask_dlg
    assert dlg.with_names.isVisibleTo(dlg) and not dlg.with_names.isChecked()
    assert "Yamada" not in dlg.preview.toPlainText() and dlg._tr(qt.S_NOTE_NAMES) in dlg.note.text()
    dlg.with_names.setChecked(True)
    assert "<…>/Yamada Taro.png" in dlg.preview.toPlainText() and "clinic" not in dlg.preview.toPlainText()
    assert dlg.preview.toPlainText() == str(dlg.prompt()) and dlg._tr(qt.S_NOTE_NAMES) not in dlg.note.text()
    win._open_ask("error", error=error)
    assert not dlg.with_names.isChecked() and "Yamada" not in dlg.preview.toPlainText()
    dlg.kind_box.setCurrentIndex(dlg.kind_box.findData("program"))
    assert not dlg.with_names.isVisibleTo(dlg) and dlg._tr(qt.S_NOTE_PROGRAM_NAMES) in dlg.note.text()
