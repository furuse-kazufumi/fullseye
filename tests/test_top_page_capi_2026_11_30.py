# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""トップページ(docs/README*.md、6 言語)の「C / C++ から使う」の節と、docs/C_API.md の「対応コンパイラと確認の状況」。

作者(2026-11-30): 「C/C++関連の説明がちょっと少ないな」「msvcとgccの両方から呼べるはずだよね」
「C/C++SDKの使い方とかも載ってると良いね」。それまでサイト上の説明は、ViEW の表紙の 1 文と文書地図の表の 3 行だけで、
対応コンパイラ・最小例・ビルド手順への入口がトップページに無かった。

書く事実の正本は、同じ日の実測(Windows 11 x64 の 1 台で、MSVC 19.38 / 19.44 と MinGW-w64 gcc 16.1.0 からビルド・実行し、
Python と照合した)。その報告には「公開サイトに書いてよいこと・いけないこと」の一覧が在る。ここで見ること:

* 6 言語のトップページに節が 1 つずつ在り、「オペレータを探す」の節の直後に置かれ、生成器の出力と同じ。
* 節の最初の文が「開発用のプレビュー SDK」と位置づける(ViEW の表紙・docs/C_API.md の冒頭と同じ)。
* 最小の C の例は ``examples/c_api/hello_c/hello.c`` の実物と 1 字も違わない(この試験が自分でファイルを読む)。
  例は折り畳み(``<details markdown="1">``)の中に在り、見えている所は説明 3 文・ビルドの 3 行・表と条件・リンク。
* C から呼べる op の数は、C SDK の台帳(``fullseye/data/C_API_OPS.json``)の行から数え直した数と同じ。
* リンクの先が実在する(文書・錨・例の置き場)。
* 確認済みのコンパイラの表は、Windows 11 x64 の行(手元 1 台の実測)に版と日付を持ち、「CI」と書かない。版と日付は
  docs/C_API.md に在る物と同じ。CI の Windows の行(windows-2022)は版を書かず、確かめ方は Linux の行と同じ文
  (2026-12-01、作者:「それはアピールできる要素なのよ」。PR #384 で windows-2022 の job が push と PR のたびに走る)。
* 書いてはいけない事を書いていない: 確かめていない環境(MSYS2・MSVCRT・ARM64・Visual Studio 2019・Python 3.12 など)を
  確認済みの側に並べない、「CMake 3.21 以上」と書かない、Python が要らないと読める書き方をしない、``--doctor`` を無条件に
  勧めない。
* 本文は、折り畳みの 3 つのタグのほかは素の Markdown だけ(このページは GitHub 上でも表示され、Jekyll は Liquid として
  読む)。
* 文言は「読んで確かめた物」に固定する(2026-11-30 の独立レビュー: 禁句の一覧は、一覧に無い言い方 —— 「Python 3.13 と
  3.14 でも動きます」「Arm PCs, on a Mac, with older Visual Studio releases」「verified by automated builds on every push」
  —— を通した)。版らしい数と西暦は許可した物だけ、表の「確かめ方」は言語ごとの文そのもの、節の地の文は指紋で固定。

CI の workflow の形と、文書がその CI について書く文は、tests/test_c_api_ci_workflow_2026_11_30.py が見る。

期待値は、生成器(tools/gen_docs_index_ops.py)の表を写さずにここへ書く(節題・言い回し・版)。生成器と同じかどうかは
最初の試験 1 本だけが見て、残りは生成器を読まない —— 生成器の文言を書き換えて作り直しても、残りの試験が落とす。
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import gen_docs_index_ops as G  # noqa: E402

LANGS = ("", "en", "zh", "tw", "ko", "de")          # README の言語コード("" = ja)
START, END = "<!-- capi:start -->", "<!-- capi:end -->"
OPS_END = "<!-- ops-index:end -->"
_KANA = re.compile(r"[぀-ヿ]")
GITHUB = "https://github.com/furuse-kazufumi/fullseye/"

#: 節題(生成器の表を写さない)。
HEADING = {"": "C / C++ から使う", "en": "Use it from C / C++", "zh": "从 C / C++ 调用", "tw": "從 C / C++ 呼叫",
           "ko": "C / C++에서 사용하기", "de": "Aus C / C++ verwenden"}
#: 「実行にも Python が要る」の言い回し(純 C で Python が要らない、と読める節にしない)。
NEEDS_PYTHON = {"": "Python 無しでは動きません", "en": "does not run without Python", "zh": "没有 Python 无法运行",
                "tw": "沒有 Python 無法執行", "ko": "Python 없이는 동작하지 않습니다", "de": "ohne Python läuft es nicht"}
#: 実測の版と日付(2026-11-30 の報告の値)。トップページの表と docs/C_API.md の両方に、この値で在る。
FACTS = {"date": "2026-11-30", "msvc0": "19.38", "msvc1": "19.44", "gcc": "16.1.0", "python": "3.11.9",
         "pybind11": "2.13.6", "cmake": "4.4.1", "release": "1.4.6", "fix_release": "1.2.1",
         "old_release": "1.2.0", "bad_cmake": "3.31"}
#: 確かめていない環境と、確かめていない事を勧める言い回し。トップページの節には 1 つも書かない(一覧は C_API.md に在る)。
NOT_ON_THE_TOP_PAGE = ("MSYS2", "MSVCRT", "ARM64", "Visual Studio 2019", "3.12", "3.21", "clang", "macOS", "--doctor",
                       "thread", "スレッド", "純 C", "pure C", "32 bit", "32-bit", "Win32")
BUILD_LINES = ["pip install fullseye",
               'cmake -S . -B build -Dfullseye_DIR="$(python -m fullseye.sdk --cmakedir)"',
               "cmake --build build"]
#: 「開発用のプレビュー SDK」の位置づけ。ViEW の表紙(「C/C++ からも呼べます(プレビュー)… 開発用 SDK」)と docs/C_API.md の
#: 冒頭("It is a development SDK")と同じ条件を、節の最初の文に書く。
PREVIEW = {"": ("プレビュー", "開発用"), "en": ("preview", "development SDK"), "zh": ("预览", "开发用"),
           "tw": ("預覽", "開發用"), "ko": ("프리뷰", "개발용"), "de": ("Vorschau", "Entwicklungs-SDK")}
#: 表の「確かめ方」の欄(Linux・MSVC・MinGW の順)。読んで確かめた文そのもの。Windows の行に「毎回」「自動で」のような
#: 言い足しをすると、CI の語を使っていなくても、ここで落ちる。
HOW_CHECKED = {
    "": ("CI が push と PR のたびにビルド・実行し、Python と照合",
         "2026-11-30 に 1 台で実測: ビルド・実行し、出力が Python と一致", "同上"),
    "en": ("CI builds, runs and compares with Python on every push and pull request",
           "measured on one PC on 2026-11-30: built, run, output identical to Python", "same"),
    "zh": ("CI 在每次 push 和 PR 时构建、运行并与 Python 比对",
           "2026-11-30 在一台 PC 上实测：构建、运行，输出与 Python 一致", "同上"),
    "tw": ("CI 在每次 push 與 PR 時建置、執行並與 Python 比對",
           "2026-11-30 在一台 PC 上實測：建置、執行，輸出與 Python 一致", "同上"),
    "ko": ("CI가 push와 PR마다 빌드·실행하고 Python과 대조",
           "2026-11-30에 PC 1대에서 실측: 빌드·실행하고 출력이 Python과 일치", "위와 같음"),
    "de": ("CI baut, startet und vergleicht mit Python bei jedem Push und Pull Request",
           "am 2026-11-30 auf einem PC gemessen: gebaut, ausgeführt, Ausgabe identisch mit Python", "wie oben"),
}
#: 節の地の文に書いてよい「版らしい数」(点で区切った数): 実測の版(FACTS)と、CPython / Python の 3.11 だけ。
VERSIONS_ON_THE_TOP_PAGE = {value for key, value in FACTS.items() if key != "date"} | {"3.11"}
#: 節の地の文に書いてよい西暦らしい 4 桁: 実測の年と、Visual Studio 2022 / Build Tools 2022 の 2022。
YEARS_ON_THE_TOP_PAGE = {"2026", "2022"}
#: 節の地の文に在ってよい HTML は、例の折り畳みの 4 つだけ(この順)。
FOLD = ['<details markdown="1">', "<summary>", "</summary>", "</details>"]
#: 節の地の文の指紋(``_reviewed_text`` の SHA-256 の先頭 16 桁)。文言を 1 字でも変えると落ちる。
#: 落ちたら: 変えた文を、実測の報告の「書いてはいけないこと」(確かめていない環境・版を「動く」と書かない、Windows 11 x64 の
#: 実測の行に CI と書かない・CI の Windows の行に版を書かない、版を書かずに「MSVC で動く」と書かない、Python が要らないと読める書き方をしない、
#: ``--doctor`` を無条件に勧めない、など)に照らして読み直し、それから新しい指紋(失敗の文に出る)に打ち直す。
REVIEWED = {"": "393a21e802373177", "en": "e7a040f4351c1183", "zh": "ec341c9f5f7dfcf4", "tw": "fee73633a106fbc7",
            "ko": "9f984262defee12a", "de": "bc5382a71fe12cfb"}  # 1.2.10: measured after the 1.2.9 merge
#: docs/C_API.md の「対応コンパイラと確認の状況」に書いてよい「版らしい数」。確かめた版・条件の版・止まる版(3.31.6 と
#: 「3.31 系」)・境の版(4.0)・ABI(0.3)と、「確かめていない物」に名前が出る 3.12。1.8 は版でなく、例の出力
#: (``output_sum=1.8``)。ここに無い版を足すと落ちる。
VERSIONS_IN_THE_GUIDE = {"3.11", "3.11.9", "19.38.33145", "17.14", "14.38", "19.44.35228", "14.44", "16.1.0", "22.1.8",
                         "4.4.1", "1.2.0", "1.2.1", "0.3", "2.13.6", "2.4.6", "3.31.6", "3.31", "4.0", "3.12", "1.8"}

VERSIONS_IN_THE_GUIDE.add("1.2.3")
VERSIONS_IN_THE_GUIDE.add("1.2.8")
VERSIONS_IN_THE_GUIDE.add("1.2.9")
VERSIONS_IN_THE_GUIDE.add("1.2.10")
VERSIONS_IN_THE_GUIDE.add("1.2.11")
VERSIONS_IN_THE_GUIDE.add("1.3.0")
VERSIONS_IN_THE_GUIDE.add("1.3.1")
VERSIONS_IN_THE_GUIDE.add("1.3.2")
VERSIONS_IN_THE_GUIDE.add("1.3.3")
VERSIONS_IN_THE_GUIDE.add("1.3.4")
VERSIONS_IN_THE_GUIDE.add("1.3.5")
VERSIONS_IN_THE_GUIDE.add("1.3.6")
VERSIONS_IN_THE_GUIDE.add("1.3.7")
VERSIONS_IN_THE_GUIDE.add("1.3.8")
VERSIONS_IN_THE_GUIDE.add("1.3.9")
VERSIONS_IN_THE_GUIDE.add("1.3.10")
VERSIONS_IN_THE_GUIDE.add("1.3.11")
VERSIONS_IN_THE_GUIDE.add("1.3.12")
VERSIONS_IN_THE_GUIDE.add("1.4.0")
VERSIONS_IN_THE_GUIDE.add("1.4.1")
VERSIONS_IN_THE_GUIDE.add("1.4.2")
VERSIONS_IN_THE_GUIDE.add("1.4.3")
VERSIONS_IN_THE_GUIDE.add("1.4.4")
VERSIONS_IN_THE_GUIDE.add("1.4.5")
VERSIONS_IN_THE_GUIDE.add("1.4.6")
FIX_RELEASE = "1.2.3"

def _name(lang: str) -> str:
    return "README.md" if not lang else "README.%s.md" % lang


def _readme(lang: str) -> str:
    return (DOCS / _name(lang)).read_text(encoding="utf-8")


def _block(lang: str) -> str:
    text = _readme(lang)
    assert text.count(START) == 1 and text.count(END) == 1, (_name(lang), text.count(START), text.count(END))
    return text.split(START, 1)[1].split(END, 1)[0]


def _fences(block: str) -> list[tuple[str, str]]:
    """節の中のコードの囲みを (言語, 中身) で返す。"""
    return re.findall(r"^```([a-z]*)\n(.*?)\n```$", block, flags=re.S | re.M)


def _prose(block: str) -> str:
    """コードの囲みを除いた地の文。"""
    return re.sub(r"^```[a-z]*\n.*?\n```$", "", block, flags=re.S | re.M)


def _rows(block: str) -> list[list[str]]:
    """節の表の行(見出しと区切りの行を除く)。"""
    lines = [line for line in _prose(block).split("\n") if line.startswith("|")]
    assert len(lines) >= 3 and set(lines[1]) <= set("|-: "), lines[:2]   # 見出し・区切りの後ろが行
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]


def _hello_c() -> str:
    """最小の C の例の実物(前後の空行を除く)。"""
    real = (ROOT / "examples" / "c_api" / "hello_c" / "hello.c").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert real.count("\n") >= 30 and "fs_runtime_create" in real and '"registry:gaussian"' in real
    return real.strip("\n")


#: 西暦らしい 4 桁。英数字・点・ハイフンの直後の物は数えない(リンカの ``LNK2019`` や、日付の中の数)。
_YEAR_LIKE = r"(?<![A-Za-z0-9.\-])(?:19|20)\d\d(?![\d.])"


def _version_like(text: str) -> list[str]:
    """点で区切った数(版らしい物)を全部返す。``4.x`` や日付(``2026-11-30``)は拾わない。"""
    return re.findall(r"(?<![\d.])\d+(?:\.\d+)+(?![\d])", text)


def _reviewed_text(lang: str) -> str:
    """指紋を取る文面: 節の地の文(コードの囲みを除く)で、台帳と例で変わる 3 つの数を札に替えた物。

    C から呼べる op の数・台帳の行数・例の行数は、台帳や例を直すと変わる(そのたびに指紋を打ち直させない)。
    それ以外は 1 字ずつ指紋に入る。
    """
    n, total = _ledger_counts()
    text = _prose(_block(lang))
    for label, number in (("{n}", n), ("{total}", total), ("{lines}", len(_hello_c().split("\n")))):
        pattern = r"(?<![\d.])%d(?![\d.])" % number
        assert len(re.findall(pattern, text)) == 1, "%s: %s = %d が節に %d 回(1 回のはず)" % (
            _name(lang), label, number, len(re.findall(pattern, text)))
        text = re.sub(pattern, label, text)
    return text


def _ledger_counts() -> tuple[int, int]:
    """C SDK の台帳を自分で数える: (C から呼べる op, 全行)。要約の欄(n_callable)は使わず、行から数える。"""
    ledger = json.loads((ROOT / "fullseye" / "data" / "C_API_OPS.json").read_text(encoding="utf-8"))
    rows = ledger["ops"]
    callable_rows = [row for row in rows if row["callable"] is True]
    assert len(callable_rows) >= 500 and len(rows) > len(callable_rows), (len(callable_rows), len(rows))
    assert ledger["n_callable"] == len(callable_rows) and ledger["n_ops"] == len(rows)
    return len(callable_rows), len(rows)


def _compilers_section() -> str:
    """docs/C_API.md の「対応コンパイラと確認の状況」の節(錨から、次の「5 分で動かす」の節の手前まで)。"""
    text = (DOCS / "C_API.md").read_text(encoding="utf-8")
    assert text.count('<a id="compilers"></a>') == 1 and text.count("\n## 5 分で動かす / Five-minute start\n") == 1
    section = text.split('<a id="compilers"></a>', 1)[1].split("\n## 5 分で動かす / Five-minute start\n", 1)[0]
    assert section.lstrip().startswith("## 対応コンパイラと確認の状況"), section[:80]
    return section


@pytest.mark.parametrize("lang", LANGS)
def test_each_top_page_has_one_current_section_right_after_the_operator_section(lang):
    text = _readme(lang)
    block = _block(lang)
    assert START + block + END == G.build_capi(lang), "%s の節が古い —— py -3.11 tools/gen_docs_index_ops.py" % _name(lang)
    assert G.place_capi(text, G.build_capi(lang)) == text, "入れ直しても同じ場所・同じ中身(生成を 2 回回しても動かない)"
    # 6 言語の文言が道具の中に在る(言語の過不足が無い)
    assert set(G.CAPI_L10N) == set(LANGS) == set(HEADING) == set(NEEDS_PYTHON)
    assert G.CAPI_FACTS == FACTS, "版・日付を変えたら、この試験の FACTS と docs/C_API.md も合わせること"


@pytest.mark.parametrize("lang", LANGS)
def test_the_section_sits_right_after_the_operator_section(lang):
    """置き場所: 「オペレータを探す」の節の直後(間は空行だけ)。節の後ろは、次の節の見出し。"""
    text = _readme(lang)
    assert text.count(OPS_END) == 1 and text.count(START) == 1 and text.count(END) == 1, _name(lang)
    assert text.index(OPS_END) < text.index(START) < text.index(END), "%s: 節が「オペレータを探す」より前に在る" % _name(lang)
    between = text[text.index(OPS_END) + len(OPS_END):text.index(START)]
    assert between.strip() == "", "「オペレータを探す」の節との間に何か在る: %r" % between[:80]
    after = text[text.index(END) + len(END):].lstrip("\n")
    assert after.startswith("## "), "節の後ろが次の節の見出しでない: %r" % after[:60]


@pytest.mark.parametrize("lang", LANGS)
def test_the_section_has_its_own_heading_and_says_python_is_needed(lang):
    block = _block(lang)
    prose = _prose(block)
    headings = [line for line in prose.split("\n") if line.startswith("#")]
    assert headings == ["## " + HEADING[lang]], headings
    intro = prose.split("## " + HEADING[lang], 1)[1].strip().split("\n\n", 1)[0]
    # 仕組みを先に正直に書く: pybind11 で CPython 3.11 を埋め込む・実行にも Python が要る・DLL は配らない
    for word in ("pybind11", "CPython 3.11", "Python 3.11", "`pip install fullseye`", "DLL", "`fullseye.hpp`",
                 NEEDS_PYTHON[lang]):
        assert word in intro, "%s: 節の最初の段落に %r が無い" % (_name(lang), word)
    # 「一目で分かる」: 説明は 3 文まで。最初の文で「開発用のプレビュー SDK」と位置づける
    ends = [found.end() for found in re.finditer(r"。|[.](?=\s|$)", intro)]
    assert 2 <= len(ends) <= 3, "%s: 説明が %d 文" % (_name(lang), len(ends))
    first = intro[:ends[0]]
    for word in PREVIEW[lang]:
        assert word in first, "%s: 最初の文に「開発用のプレビュー SDK」の位置づけ(%r)が無い: %s" % (_name(lang), word, first)
    if lang:
        assert not _KANA.search(block), "%s: 節にかなが残っている" % _name(lang)
        assert block.count("[C_API.md](C_API.md) _(ja)_") == 1, "日本語の文書へのリンクには印を添える"
    else:
        assert "_(ja)_" not in block


@pytest.mark.parametrize("lang", LANGS)
def test_the_example_is_the_real_hello_c_and_the_build_lines_are_the_documented_ones(lang):
    fences = _fences(_block(lang))
    assert [kind for kind, _body in fences] == ["text", "c"], [kind for kind, _body in fences]
    assert fences[1][1] == _hello_c(), "%s: 例が examples/c_api/hello_c/hello.c の実物と違う" % _name(lang)
    # Jekyll は Liquid として読む。例に二重の波括弧などが入ると、公開サイトでだけ崩れる
    for mark in ("{" + "{", "{" + "%"):
        assert mark not in _block(lang), "%s: 節に Liquid の印 %r が在る" % (_name(lang), mark)
    # ビルドの 3 行は docs/C_API.md の「5 分で動かす」と同じ行
    assert fences[0][1].split("\n") == BUILD_LINES
    guide = (DOCS / "C_API.md").read_text(encoding="utf-8")
    assert "```text\n%s\n```" % "\n".join(BUILD_LINES) in guide, "C_API.md のビルドの行と食い違う"


@pytest.mark.parametrize("lang", LANGS)
def test_the_example_is_folded_and_the_visible_part_stays_short(lang):
    """最小の C の例(40 行を超える)は折り畳みの中。見えている所は、説明・ビルドの 3 行・表と条件・リンクだけ。

    作者と 2026-11-30 の独立レビュー: トップページは「一目で分かる」が方針で、節の 75 行のうち 45 行が C の例だった。
    ``<details markdown="1">`` と前後の空行は、GitHub の表示でも Jekyll(kramdown)でも中の Markdown が解釈される形
    (docs/view2026/index.md と同じ書き方)。
    """
    block = _block(lang)
    assert re.findall(r"<[^>\n]*>", _prose(block)) == FOLD, "%s: 節の地の文の HTML は折り畳みの 4 つだけ" % _name(lang)
    lines = block.split("\n")
    opening, closing = lines.index(FOLD[0]), lines.index(FOLD[3])
    summary = lines[opening + 1]
    # 見出しは素の文字だけ(<summary> の中の Markdown は GitHub では解釈されない)。実物から数えた行数を書く
    assert re.fullmatch(r"<summary>[^<>`*_\[\]&]+</summary>", summary), summary
    assert "hello.c" in summary and re.search(r"(?<!\d)%d(?!\d)" % len(_hello_c().split("\n")), summary), summary
    if lang:
        assert not _KANA.search(summary)
    assert [lines[opening - 1], lines[opening + 2], lines[closing - 1], lines[closing + 1]] == ["", "", "", ""], (
        "%s: 折り畳みのタグの前後は空行" % _name(lang))
    inside, outside = "\n".join(lines[opening:closing + 1]), "\n".join(lines[:opening] + lines[closing + 1:])
    assert [kind for kind, _body in _fences(inside)] == ["c"] and _fences(inside)[0][1] == _hello_c()
    assert [kind for kind, _body in _fences(outside)] == ["text"]
    # 折り畳みの中は、例の前の 1 文(実物へのリンクつき)と例だけ。表とリンクの箇条は外
    assert len([line for line in inside.split("\n") if line.strip()]) == 6 + len(
        [line for line in _hello_c().split("\n") if line.strip()]), "タグ 2 行・見出し・1 文・囲みの 2 行 + 例"
    assert not [line for line in _prose(inside).split("\n") if line.startswith(("|", "- ", "#"))]
    assert len([line for line in outside.split("\n") if line.startswith("|")]) == 6
    # 見えている所: 見出し 1・説明 1 段落・「ビルドは 3 行」+ 囲み 5 行・表 6 行・条件 1 段落・リンク 3 行 = 18 行
    visible = [line for line in outside.split("\n") if line.strip()]
    assert len(visible) == 18, "%s: 見えている所が %d 行" % (_name(lang), len(visible))
    assert block.index("## ") < block.index("```text") < block.index("\n|") < block.index(FOLD[0]) < block.index("\n- "), (
        "%s: 順は 説明 → ビルド → 表 → 例(折り畳み)→ リンク" % _name(lang))


@pytest.mark.parametrize("lang", LANGS)
def test_the_operator_count_comes_from_the_c_sdk_ledger(lang):
    n, total = _ledger_counts()
    prose = _prose(_block(lang))
    intro = prose.split("## " + HEADING[lang], 1)[1].strip().split("\n\n", 1)[0]
    bold_numbers = re.findall(r"\*\*(\d[\d,]*)\*\*", prose)
    assert bold_numbers == [str(n)], "%s: C から呼べる op の数が台帳(%d)と違う: %s" % (_name(lang), n, bold_numbers)
    assert re.search(r"(?<![\d.])%d(?![\d.])" % total, intro), "%s: 台帳の行数 %d が無い" % (_name(lang), total)
    # ほかに 3 桁以上の数を書いていない(手で書いた数が紛れない)。版(19.38 など)と日付は別に見る
    loose = [m for m in re.findall(r"(?<![\d.\-])\d{3,}(?![\d.\-])", intro) if m not in (str(n), str(total))]
    assert not loose, "%s: 台帳に無い数: %s" % (_name(lang), loose)


@pytest.mark.parametrize("lang", LANGS)
def test_every_link_points_at_a_real_thing(lang):
    block = _block(lang)
    links = re.findall(r"\[([^\]]+)\]\(([^)\s]+)\)", _prose(block))
    targets = [target for _label, target in links]
    assert len(targets) >= 9, targets
    for target in targets:
        if target.startswith(GITHUB):
            kind, _, path = target[len(GITHUB):].partition("/master/")
            assert kind in ("blob", "tree") and path, target
            there = ROOT / path
            assert there.is_file() if kind == "blob" else there.is_dir(), "%s: リンクの先が無い %s" % (_name(lang), target)
        else:
            assert not re.match(r"[a-z]+:", target), "%s: 想定していない外部リンク %s" % (_name(lang), target)
            name, _, anchor = target.partition("#")
            assert (DOCS / name).is_file(), "%s: リンクの先が無い %s" % (_name(lang), target)
            if anchor:
                assert (DOCS / name).read_text(encoding="utf-8").count('<a id="%s"></a>' % anchor) == 1, target
    # 入口が揃っている: 使い方の全文・対応コンパイラの節・呼べる op の一覧・例の置き場・C / C++ / パイプラインの例・例の 2 ファイル
    tree, blob = GITHUB + "tree/master/examples/c_api", GITHUB + "blob/master/examples/c_api"
    wanted = ["C_API.md", "C_API.md#compilers", "C_API_OPS.md", tree, tree + "/hello_c", tree + "/hello_cpp",
              tree + "/hello_pipeline", blob + "/hello_c/hello.c", blob + "/hello_c/CMakeLists.txt"]
    assert sorted(targets) == sorted(wanted), sorted(set(targets) ^ set(wanted))


@pytest.mark.parametrize("lang", LANGS)
def test_the_compiler_table_names_versions_and_how_each_was_checked(lang):
    block = _block(lang)
    rows = _rows(block)
    assert len(rows) == 4 and all(len(row) == 3 for row in rows), rows
    linux, windows_ci, msvc, mingw = rows
    assert linux[0] == "Linux" and linux[1] == "GCC" and "CI" in linux[2] and "Python" in linux[2]
    # CI の Windows の行: windows-2022 のランナーで、MSVC と MinGW-w64 gcc。版は書かない(ランナーの版)。確かめ方は
    # Linux の行と同じ文(push と PR のたびに)
    assert windows_ci[0].startswith("Windows") and "CI" in windows_ci[0] and "windows-2022" in windows_ci[0], windows_ci
    assert windows_ci[1].startswith("MSVC") and "Visual Studio 2022" in windows_ci[1] and "MinGW-w64 gcc" in windows_ci[1]
    assert not _version_like(windows_ci[1]), "CI の行に版を書いている(job が見るのはランナーの版): %s" % windows_ci[1]
    assert windows_ci[2] == linux[2], "CI の Windows の行の確かめ方は、Linux の行と同じ文"
    # Windows 11 x64 の行: 版つき。確かめ方は「いつ・1 台の実測」で、CI とは書かない
    for row in (msvc, mingw):
        assert row[0] == "Windows 11 x64", row
        assert re.search(r"\d+\.\d+", row[1]), "%s: 版を書かずにコンパイラの名前だけを書いている: %s" % (_name(lang), row[1])
        assert "CI" not in " ".join(row), "%s: Windows の行に CI と書いている: %s" % (_name(lang), row)
    assert msvc[1].startswith("MSVC ") and FACTS["msvc0"] in msvc[1] and FACTS["msvc1"] in msvc[1]
    assert "Visual Studio 2022" in msvc[1] and "Build Tools 2022" in msvc[1] and "Release" in msvc[1] and "Debug" in msvc[1]
    assert FACTS["date"] in msvc[2] and "Python" in msvc[2] and re.search(r"\b1\b|PC", msvc[2]), msvc[2]
    assert mingw[1].startswith("MinGW-w64 gcc " + FACTS["gcc"]) and "WinLibs" in mingw[1] and "UCRT" in mingw[1]
    # 「確かめ方」は、読んで確かめた文そのもの(言い足し・言い換えを通さない)
    assert (linux[2], msvc[2], mingw[2]) == HOW_CHECKED[lang], "%s: 「確かめ方」の欄が変わった" % _name(lang)
    # 表の後ろに、実測の条件と、1.2.1 からは同梱の CMake でもよいこと・1.2.0 を Windows で使うときの CMake の注意
    after = _prose(block).split("\n|")[-1].split("\n", 1)[1]
    cond = after.strip().split("\n\n", 1)[0]
    assert cond.index(FACTS["fix_release"]) < cond.index(FACTS["old_release"]) < cond.index("**CMake 4"), cond
    for key in ("python", "pybind11", "cmake", "fix_release", "old_release", "bad_cmake"):
        assert FACTS[key] in cond, "%s: 条件の文に %s(%s)が無い" % (_name(lang), key, FACTS[key])
    assert "**CMake 4" in cond and "Visual Studio 2022" in cond and "(C_API.md#compilers)" in cond, cond


@pytest.mark.parametrize("lang", LANGS)
def test_the_section_does_not_claim_what_was_not_measured(lang):
    block = _block(lang)
    prose = _prose(block)
    low = prose.lower()
    found = [word for word in NOT_ON_THE_TOP_PAGE if word.lower() in low]
    assert not found, "%s: 確かめていない事・勧めない事が節に在る: %s" % (_name(lang), found)
    # 折り畳みの 4 つのタグのほかは素の Markdown(例の #include <...> はコードの囲みの中)
    assert re.findall(r"<[^>\n]*>", prose) == FOLD, "%s: 節の地の文に、折り畳みのほかの HTML が在る" % _name(lang)
    assert block.count("```") == 4, "コードの囲みは 2 つ(ビルドの 3 行と C の例)"
    # 版らしい数と西暦は、許可した物だけ(禁句の一覧に無い「Python 3.13」「CMake 3.16」「Visual Studio 2017」も通さない)
    versions = _version_like(prose)
    assert len(versions) >= 9 and not set(versions) - VERSIONS_ON_THE_TOP_PAGE, (
        "%s: 確かめていない版が節に在る: %s" % (_name(lang), sorted(set(versions) - VERSIONS_ON_THE_TOP_PAGE)))
    years = re.findall(_YEAR_LIKE, prose)
    assert len(years) >= 4 and not set(years) - YEARS_ON_THE_TOP_PAGE, (
        "%s: 実測の年と Visual Studio 2022 のほかの西暦が節に在る: %s" % (_name(lang), sorted(set(years) - YEARS_ON_THE_TOP_PAGE)))


@pytest.mark.parametrize("lang", LANGS)
def test_the_wording_of_the_section_is_the_one_that_was_read_against_the_report(lang):
    """節の地の文は、読んで確かめた文面のまま(指紋)。

    版や環境の名前の許可リストは、数も固有名も使わない言い足し(「古い Visual Studio でも」「どの PC でも」)を通す。
    だから文面そのものを固定する。指紋が合わないのは、文を変えたとき —— 変えた文を読み直す合図。
    """
    got = hashlib.sha256(_reviewed_text(lang).encode("utf-8")).hexdigest()[:16]
    assert got == REVIEWED[lang], (
        "%s: 節の文言が、読んで確かめた物と違う。実測の報告の「書いてはいけないこと」に照らして読み直してから、"
        "REVIEWED[%r] を %r に打ち直す" % (_name(lang), lang, got))


def test_the_release_the_pages_call_current_is_still_the_one_in_pyproject():
    """文書は「1.2.1 からは、同梱の CMake 3.31.6 でも使える」「1.2.0 は CMake 4 系で」と書く。版を上げたら、その文を
    読み直す合図(2026-12-01 に 1.2.1 で読み直した。1.2.0 の時は「1.2.0(いまの PyPI の版)」「1.2.0 の次の版に入る」)。

    2026-11-30 の独立レビュー: 文面を固定する試験は、版を上げても落ちない。次のリリースで「いまの版」は古くなり、
    「次の版に入る」直しは「入った」になる。pyproject の版が変わったら、ここで落として書き直しを促す。
    """
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert version == FACTS["release"], (
        "pyproject.toml の版が %s になった。トップページの節(tools/gen_docs_index_ops.py の CAPI_FACTS と文言)・"
        "docs/C_API.md の「CMake の版」「venv に入れたとき」の文を、新しい版での事実に読み直してから、"
        "この試験の FACTS['release'] を合わせること" % version)
    guide = (DOCS / "C_API.md").read_text(encoding="utf-8")
    assert "**%s からは、Visual Studio 2022 に同梱の CMake 3.31.6 でも使える。**" % FACTS["fix_release"] in guide
    assert "**%s は、Windows では CMake 4 系で使う。**" % FACTS["old_release"] in guide
    # 直しが最初に公開された版は 1.2.3(1.2.2 は未公開)。版を上げても「入った版」は変わらないので、release とは別に持つ。
    assert "直しは %s に入った" % FIX_RELEASE in guide
    assert "いまの PyPI の版" not in guide and "の次の版" not in guide, "1.2.0 の時の言い方が残っている"
    # 現在の版は CHANGELOG の先頭に在り、公開前は「未リリース」、公開後は日付つきの節になる。
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(r"^## %s — (?:未リリース|\d{4}-\d{2}-\d{2})$" % re.escape(FACTS["release"]), changelog, flags=re.M), (
        "CHANGELOG の先頭に現在版 %s の節が無い" % FACTS["release"])


def test_the_versions_on_the_top_page_are_the_ones_c_api_md_records():
    section = _compilers_section()
    for key, value in FACTS.items():
        assert value in section, "docs/C_API.md の「対応コンパイラと確認の状況」に %s(%s)が無い" % (key, value)
    table = [line for line in section.split("\n") if line.startswith("| ")]
    assert len(table) == 8, "見出し・区切り + Linux(CI)・Windows(CI)・MSVC 2 行・MinGW・clang(参考)"
    body = table[2:]
    assert "ubuntu-latest" in body[0] and "GCC" in body[0] and "CI" in body[0] and "c-api-natural.yml" in body[0]
    # CI の Windows の行: ランナーの名前と 2 つのジェネレータ。版は書かない(4.0 は「より前」の境)
    assert "`windows-2022`" in body[1] and "**CI**" in body[1] and "push と PR のたびに" in body[1], body[1][:160]
    assert "`Visual Studio 17 2022`" in body[1] and "`MinGW Makefiles`" in body[1] and "Python と照合" in body[1]
    assert set(_version_like(body[1])) == {"4.0"}, _version_like(body[1])
    measured = body[2:]
    for row, version in zip(measured, ("MSVC 19.38.33145", "MSVC 19.44.35228", "MinGW-w64 gcc 16.1.0", "22.1.8")):
        assert "Windows 11 x64" in row and version in row and "CMake 4.4.1" in row, row[:120]
    assert "2026-11-30" in measured[0] and "1 台" in measured[0], "実測の行は、いつ・何台かを書く"
    assert "参考" in measured[3] and "clang" in measured[3], "clang は参考の行"
    for row in measured:
        assert "CI" not in row, "版つきの Windows の行は実測。CI とは書かない: %s" % row[:80]


def test_c_api_md_lists_what_is_not_verified_and_keeps_it_out_of_the_table():
    section = _compilers_section()
    assert section.count("**確かめていない物 / Not verified**") == 1 and section.count("**対応していない物 / Not supported**") == 1
    table = "\n".join(line for line in section.split("\n") if line.startswith("| "))
    unverified = section.split("**確かめていない物 / Not verified**", 1)[1].split("**対応していない物 / Not supported**", 1)[0]
    unsupported = section.split("**対応していない物 / Not supported**", 1)[1].split("\n### ", 1)[0]
    for word in ("MSYS2", "MSVCRT", "Visual Studio 2019", "ARM64", "macOS", "Python 3.12"):
        assert word in unverified, "確かめていない物の一覧に %s が無い" % word
        assert word not in table, "確かめていない %s が、確認の表に在る" % word
    assert "32 bit" in unsupported and "Win32" in unsupported and "LNK2019" in unsupported
    # 版らしい数は許可した物だけ。3.12 が出るのは「確かめていない物」(日本語の一覧と英語の要約)の 2 か所だけ
    versions = _version_like(section)
    assert len(versions) >= 40 and not set(versions) - VERSIONS_IN_THE_GUIDE, sorted(set(versions) - VERSIONS_IN_THE_GUIDE)
    assert not VERSIONS_IN_THE_GUIDE - set(versions), "許可リストに、もう使っていない版が残っている"
    assert len(re.findall(r"(?<![\d.])3\.12(?!\d)", section)) == 2 and "Python 3.12 以降 —— Config は Python 3.11 を `EXACT` で求める" in unverified
    assert "Clang on Linux, Python 3.12 or newer. Not supported:" in section
    years = re.findall(_YEAR_LIKE, section)
    assert set(years) == {"2026", "2022", "2019"} and years.count("2019") == 2, years   # 2019 = 「Visual Studio 2019 以前」
    assert "Visual Studio 2019 以前" in unverified and "Visual\nStudio 2019 or older" in section
    # 既知の制約: ASCII 以外を含む置き場 + MinGW Makefiles(表は確認済みの組として MinGW Makefiles を載せている)
    assert section.count("**既知の制約 / Known limitation**") == 1
    known = section.split("**既知の制約 / Known limitation**", 1)[1].split("\n### ", 1)[0]
    for phrase in ("ASCII 以外の文字が在ると、`MinGW Makefiles` はビルドで止まる", "Illegal byte sequence",
                   "Visual Studio のジェネレータはビルド・実行できた", "Ninja は字による", "直す前の\nConfig でも同じ所で止まる",
                   "(#troubleshooting)"):
        assert phrase in known, "既知の制約に %r が無い" % phrase
    assert "Known limitation: when the SDK sources sit under a path with non-ASCII" in section
    whole = (DOCS / "C_API.md").read_text(encoding="utf-8")
    # 「CMake 3.21 以上で動く」とは書かない(Windows の 3.31.6 は 1.2.0 で止まる。確かめた版だけを書く)
    assert "3.21" not in whole
    # 1.2.0 と CMake の版の注意、実行にも Python が要ること、Debug の成果物の注意
    for phrase in ("**1.2.0 は、Windows では CMake 4 系で使う。**", "3.31.6",
                   "**1.2.1 からは、Visual Studio 2022 に同梱の CMake 3.31.6 でも使える。**",
                   "純 C の実装ではない", "Debug 用のランタイム(`MSVCP140D.dll`・`ucrtbased.dll` など)を読む",
                   "ほかの PC へ持って行くと起動しない", "`python311.dll`",
                   "Kitware の配布物では測っていない", "`pip install` の行そのものは\n測っていない"):
        assert phrase in section, "docs/C_API.md の節に %r が無い" % phrase
    # 手順は、実測で通った 2 つ(MSVC と MinGW)。どちらも 1.2.0 では CMake 4 系が前提
    assert section.count("```powershell\n") == 2
    assert '-G "Visual Studio 17 2022" -A x64 "-Dfullseye_DIR=$(py -3.11 -m fullseye.sdk --cmakedir)"' in section
    assert '-G "MinGW Makefiles" -DCMAKE_BUILD_TYPE=Release "-Dfullseye_DIR=$(py -3.11 -m fullseye.sdk --cmakedir)"' in section


def test_the_troubleshooting_entry_for_the_cmake_stop_exists_and_is_reachable():
    text = (DOCS / "C_API.md").read_text(encoding="utf-8")
    assert text.count('<a id="troubleshooting"></a>') == 1
    assert text.index('<a id="compilers"></a>') < text.index("](#troubleshooting)") < text.index('<a id="troubleshooting"></a>')
    trouble = text.split('<a id="troubleshooting"></a>', 1)[1]
    assert trouble.lstrip().startswith("## うまく動かないとき / Troubleshooting")
    assert trouble.count("### `Invalid character escape` で configure が止まる(Windows)") == 1
    entry = trouble.split("### `Invalid character escape` で configure が止まる(Windows)", 1)[1].split("\n## ", 1)[0]
    for phrase in ("Invalid character escape '", "Fullseye 1.2.0", "4.0 より前の CMake", "3.31.6", "CMake 4 系",
                   "Fullseye 1.2.1 以降を使う", "-Dfullseye_DIR=$PWD", "fullseye_SDK_(SOURCE_FILE|INCLUDE_DIR)"):
        assert phrase in entry, "うまく動かないときの項に %r が無い" % phrase
    # 診断の注記: 1.2.0 の --doctor を無条件には勧めない
    sdk_cli = text.split("\n## SDK CLI\n", 1)[1].split("\n## ", 1)[0]
    assert "MISSING: a C++ compiler" in sdk_cli and "vswhere" in sdk_cli and "1.2.1 からは" in sdk_cli
    assert "決まった場所" in sdk_cli and "PATH や作業フォルダに在る\n`vswhere` は実行しない" in sdk_cli
    # --doctor を地の文に書く段落は、SDK CLI の節(上の注記が在る)の中か、その段落自身が 1.2.0 の条件を書く。
    # 2026-11-30 の独立レビュー: 「うまく動かないとき」が、1.2.0 の診断を条件なしで勧めていた
    prose = re.sub(r"^```[a-z]*\n.*?\n```$", "", text, flags=re.S | re.M)
    mentions = [paragraph for paragraph in prose.split("\n\n") if "--doctor" in paragraph]
    assert len(mentions) >= 3, len(mentions)
    bare = [paragraph[:80] for paragraph in mentions if paragraph not in sdk_cli and "1.2.0" not in paragraph]
    assert not bare, "1.2.0 の条件を書かずに --doctor を勧めている: %s" % bare
    advice = [paragraph for paragraph in trouble.split("\n### ", 1)[0].split("\n\n") if "--doctor" in paragraph]
    assert len(advice) == 1
    for phrase in ("**1.2.0 の `--doctor` は、PATH にコンパイラ", "「MISSING: a C++ compiler」と言う**",
                   "Build Tools を入れ直さず", "1.2.1 からは", "「SDK CLI」"):
        assert phrase in advice[0], "診断を勧める段落に %r が無い" % phrase
    # 導入先のパスに ASCII 以外が在るときの項
    title = "### 導入先のパスに日本語などが在ると `MinGW Makefiles` のビルドが止まる(Windows)"
    assert trouble.count(title) == 1
    entry = trouble.split(title, 1)[1].split("\n## ", 1)[0]
    for phrase in ("mingw32-make: stat: …: Illegal byte sequence", "ASCII 以外の文字", '-G "Visual Studio 17 2022" -A x64',
                   "ASCII の文字だけのパス", "Ninja に替えるだけでは足りない"):
        assert phrase in entry, "導入先のパスの項に %r が無い" % phrase


def test_the_github_cover_names_the_checked_compilers_with_versions():
    """ルートの README.md(GitHub の表紙・PyPI の説明)の C / C++ の行: 確認済みのコンパイラを、版と確かめ方つきで。"""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = [line for line in text.split("\n") if line.startswith("| **From C / C++ (native SDK)** |")]
    assert len(rows) == 1, len(rows)
    row = rows[0]
    assert "| Preview: a development SDK. " in row, "README.md の C / C++ の行に、プレビューの位置づけが無い"
    for word in ("embeds CPython 3.11", "Python is needed at run time too", "GCC on Linux by CI on every push",
                 "MSVC and MinGW-w64 gcc on a windows-2022 runner by CI on every push and pull request",
                 "on Windows 11 x64, MSVC %s / %s and MinGW-w64 gcc %s" % (FACTS["msvc0"], FACTS["msvc1"], FACTS["gcc"]),
                 "measured on one PC on " + FACTS["date"], "CMake " + FACTS["cmake"],
                 "GCC on Linux by CI on every push and pull request",
                 "from %s the CMake bundled with Visual Studio 2022 configures too; with %s on Windows use CMake 4.x" % (
                     FACTS["fix_release"], FACTS["old_release"]),
                 "(https://github.com/furuse-kazufumi/fullseye/blob/master/docs/C_API.md#compilers)",
                 "(https://github.com/furuse-kazufumi/fullseye/blob/master/docs/C_API.md)"):
        assert word in row, "README.md の C / C++ の行に %r が無い" % word
    # Windows の確認は実測(CI とは書かない)。確かめていない環境を並べない
    assert "CI" not in row.split("on Windows 11 x64", 1)[1]
    found = [word for word in NOT_ON_THE_TOP_PAGE if word.lower() in row.lower()]
    assert not found, found


GETTING_STARTED_LANGS = ("", "en", "zh", "tw", "ko", "de", "hi")


@pytest.mark.parametrize("lang", GETTING_STARTED_LANGS)
def test_getting_started_points_c_and_cpp_users_at_the_guide(lang):
    """はじめかた(7 言語)の「次に読む」に、C / C++ から使う人への入口が 1 行在る。"""
    name = "GETTING_STARTED.md" if not lang else "GETTING_STARTED.%s.md" % lang
    on_disk = sorted(path.name for path in DOCS.glob("GETTING_STARTED*.md"))
    assert on_disk == sorted("GETTING_STARTED.md" if not x else "GETTING_STARTED.%s.md" % x for x in GETTING_STARTED_LANGS), (
        "はじめかたの言語が増減した(入口の行も合わせること): %s" % on_disk)
    text = (DOCS / name).read_text(encoding="utf-8")
    lines = [line for line in text.split("\n") if "(C_API.md)" in line]
    assert len(lines) == 1, "%s: C_API.md への入口が %d 行" % (name, len(lines))
    line = lines[0]
    assert line.startswith("- **[C_API.md](C_API.md)** — ") and "C / C++" in line and "Windows" in line, line
    assert line in text.rsplit("\n## ", 1)[1], "%s: 入口が最後の節(次に読む)に無い" % name
    assert (DOCS / "C_API.md").is_file()
    if lang:
        assert line.endswith(" _(ja)_") and not _KANA.search(line), "%s: 日本語の文書への入口には印を添える" % name
    else:
        assert "_(ja)_" not in line
