# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""トップページ(docs/README*.md、6 言語)の「C / C++ から使う」の節と、docs/C_API.md の「対応コンパイラと確認の状況」。

作者(2026-11-30): 「C/C++関連の説明がちょっと少ないな」「msvcとgccの両方から呼べるはずだよね」
「C/C++SDKの使い方とかも載ってると良いね」。それまでサイト上の説明は、ViEW の表紙の 1 文と文書地図の表の 3 行だけで、
対応コンパイラ・最小例・ビルド手順への入口がトップページに無かった。

書く事実の正本は、同じ日の実測(Windows 11 x64 の 1 台で、MSVC 19.38 / 19.44 と MinGW-w64 gcc 16.1.0 からビルド・実行し、
Python と照合した)。その報告には「公開サイトに書いてよいこと・いけないこと」の一覧が在る。ここで見ること:

* 6 言語のトップページに節が 1 つずつ在り、「オペレータを探す」の節の直後に置かれ、生成器の出力と同じ。
* 最小の C の例は ``examples/c_api/hello_c/hello.c`` の実物と 1 字も違わない(この試験が自分でファイルを読む)。
* C から呼べる op の数は、C SDK の台帳(``fullseye/data/C_API_OPS.json``)の行から数え直した数と同じ。
* リンクの先が実在する(文書・錨・例の置き場)。
* 確認済みのコンパイラの表は、Windows の行に版と日付を持ち、「CI」と書かない。版と日付は docs/C_API.md に在る物と同じ。
* 書いてはいけない事を書いていない: 確かめていない環境(MSYS2・MSVCRT・ARM64・Visual Studio 2019・Python 3.12 など)を
  確認済みの側に並べない、「CMake 3.21 以上」と書かない、Python が要らないと読める書き方をしない、``--doctor`` を無条件に
  勧めない。
* 本文は素の Markdown だけ(このページは GitHub 上でも表示され、Jekyll は Liquid として読む)。

期待値は、生成器(tools/gen_docs_index_ops.py)の表を写さずにここへ書く(節題・言い回し・版)。生成器と同じかどうかは
最初の試験 1 本だけが見て、残りは生成器を読まない —— 生成器の文言を書き換えて作り直しても、残りの試験が落とす。
"""
from __future__ import annotations

import json
import re
import sys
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
         "pybind11": "2.13.6", "cmake": "4.4.1", "release": "1.2.0", "bad_cmake": "3.31"}
#: 確かめていない環境と、確かめていない事を勧める言い回し。トップページの節には 1 つも書かない(一覧は C_API.md に在る)。
NOT_ON_THE_TOP_PAGE = ("MSYS2", "MSVCRT", "ARM64", "Visual Studio 2019", "3.12", "3.21", "clang", "macOS", "--doctor",
                       "thread", "スレッド", "純 C", "pure C", "32 bit", "32-bit", "Win32")
BUILD_LINES = ["pip install fullseye",
               'cmake -S . -B build -Dfullseye_DIR="$(python -m fullseye.sdk --cmakedir)"',
               "cmake --build build"]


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
    assert len(lines) >= 3 and set(lines[1]) <= set("|-: "), lines[:2]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]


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
    if lang:
        assert not _KANA.search(block), "%s: 節にかなが残っている" % _name(lang)
        assert block.count("[C_API.md](C_API.md) _(ja)_") == 1, "日本語の文書へのリンクには印を添える"
    else:
        assert "_(ja)_" not in block


@pytest.mark.parametrize("lang", LANGS)
def test_the_example_is_the_real_hello_c_and_the_build_lines_are_the_documented_ones(lang):
    fences = _fences(_block(lang))
    assert [kind for kind, _body in fences] == ["text", "c"], [kind for kind, _body in fences]
    real = (ROOT / "examples" / "c_api" / "hello_c" / "hello.c").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert real.count("\n") >= 30 and "fs_runtime_create" in real and '"registry:gaussian"' in real
    assert fences[1][1] == real.strip("\n"), "%s: 例が examples/c_api/hello_c/hello.c の実物と違う" % _name(lang)
    # Jekyll は Liquid として読む。例に二重の波括弧などが入ると、公開サイトでだけ崩れる
    for mark in ("{" + "{", "{" + "%"):
        assert mark not in _block(lang), "%s: 節に Liquid の印 %r が在る" % (_name(lang), mark)
    # ビルドの 3 行は docs/C_API.md の「5 分で動かす」と同じ行
    assert fences[0][1].split("\n") == BUILD_LINES
    guide = (DOCS / "C_API.md").read_text(encoding="utf-8")
    assert "```text\n%s\n```" % "\n".join(BUILD_LINES) in guide, "C_API.md のビルドの行と食い違う"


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
    assert len(rows) == 3 and all(len(row) == 3 for row in rows), rows
    linux, msvc, mingw = rows
    assert linux[0] == "Linux" and linux[1] == "GCC" and "CI" in linux[2] and "Python" in linux[2]
    # Windows の行: 版つき。確かめ方は「いつ・1 台の実測」で、CI とは書かない(CI の job が見るのはランナーの版)
    for row in (msvc, mingw):
        assert row[0] == "Windows 11 x64", row
        assert re.search(r"\d+\.\d+", row[1]), "%s: 版を書かずにコンパイラの名前だけを書いている: %s" % (_name(lang), row[1])
        assert "CI" not in " ".join(row), "%s: Windows の行に CI と書いている: %s" % (_name(lang), row)
    assert msvc[1].startswith("MSVC ") and FACTS["msvc0"] in msvc[1] and FACTS["msvc1"] in msvc[1]
    assert "Visual Studio 2022" in msvc[1] and "Build Tools 2022" in msvc[1] and "Release" in msvc[1] and "Debug" in msvc[1]
    assert FACTS["date"] in msvc[2] and "Python" in msvc[2] and re.search(r"\b1\b|PC", msvc[2]), msvc[2]
    assert mingw[1].startswith("MinGW-w64 gcc " + FACTS["gcc"]) and "WinLibs" in mingw[1] and "UCRT" in mingw[1]
    # 表の後ろに、実測の条件と、1.2.0 を Windows で使うときの CMake の注意
    after = _prose(block).split("\n|")[-1].split("\n", 1)[1]
    cond = after.strip().split("\n\n", 1)[0]
    for key in ("python", "pybind11", "cmake", "release", "bad_cmake"):
        assert FACTS[key] in cond, "%s: 条件の文に %s(%s)が無い" % (_name(lang), key, FACTS[key])
    assert "**CMake 4" in cond and "Visual Studio 2022" in cond and "(C_API.md#compilers)" in cond, cond


@pytest.mark.parametrize("lang", LANGS)
def test_the_section_does_not_claim_what_was_not_measured(lang):
    block = _block(lang)
    prose = _prose(block)
    low = prose.lower()
    found = [word for word in NOT_ON_THE_TOP_PAGE if word.lower() in low]
    assert not found, "%s: 確かめていない事・勧めない事が節に在る: %s" % (_name(lang), found)
    # 素の Markdown だけ(地の文に HTML のタグを書かない。例の #include <...> はコードの囲みの中)
    assert not re.search(r"<[A-Za-z/!]", prose), "%s: 節の地の文に HTML が在る" % _name(lang)
    assert block.count("```") == 4, "コードの囲みは 2 つ(ビルドの 3 行と C の例)"


def test_the_versions_on_the_top_page_are_the_ones_c_api_md_records():
    section = _compilers_section()
    for key, value in FACTS.items():
        assert value in section, "docs/C_API.md の「対応コンパイラと確認の状況」に %s(%s)が無い" % (key, value)
    table = [line for line in section.split("\n") if line.startswith("| ")]
    assert len(table) == 7, "見出し・区切り + Linux・MSVC 2 行・MinGW・clang(参考)"
    body = table[2:]
    assert "ubuntu-latest" in body[0] and "GCC" in body[0] and "CI" in body[0] and "c-api-natural.yml" in body[0]
    for row, version in zip(body[1:], ("MSVC 19.38.33145", "MSVC 19.44.35228", "MinGW-w64 gcc 16.1.0", "22.1.8")):
        assert "Windows 11 x64" in row and version in row and "CMake 4.4.1" in row, row[:120]
    assert "2026-11-30" in body[1] and "1 台" in body[1], "実測の行は、いつ・何台かを書く"
    assert "参考" in body[4] and "clang" in body[4], "clang は参考の行"
    for row in body[1:]:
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
    whole = (DOCS / "C_API.md").read_text(encoding="utf-8")
    # 「CMake 3.21 以上で動く」とは書かない(Windows の 3.31.6 は 1.2.0 で止まる。確かめた版だけを書く)
    assert "3.21" not in whole
    # 1.2.0 と CMake の版の注意、実行にも Python が要ること、Debug の成果物の注意
    for phrase in ("**1.2.0(いまの PyPI の版)は、Windows では CMake 4 系で使う。**", "3.31.6", "1.2.0 の次の版",
                   "純 C の実装ではない", "Debug 用のランタイム(`MSVCP140D.dll`・`ucrtbased.dll` など)を読む",
                   "ほかの PC へ持って行くと起動しない", "`python311.dll`",
                   "Kitware の配布物では測っていない", "`pip install` の行そのものは\n測っていない"):
        assert phrase in section, "docs/C_API.md の節に %r が無い" % phrase
    # 手順は、実測で通った 2 つ(MSVC と MinGW)。どちらも 1.2.0 では CMake 4 系が前提
    assert section.count("```powershell\n") == 2
    assert '-G "Visual Studio 17 2022" -A x64 "-Dfullseye_DIR=$(py -3.11 -m fullseye.sdk --cmakedir)"' in section
    assert '-G "MinGW Makefiles" -DCMAKE_BUILD_TYPE=Release "-Dfullseye_DIR=$(py -3.11 -m fullseye.sdk --cmakedir)"' in section


def test_the_ci_the_documents_point_at_really_builds_on_linux_and_on_windows():
    """文書は「CI が push と PR のたびに」「windows-latest の job を足した」と書く。workflow が実際にそうなっていること。"""
    workflow = (ROOT / ".github" / "workflows" / "c-api-natural.yml").read_text(encoding="utf-8")
    assert re.search(r"^on:\n  pull_request:\n  push:\n", workflow, flags=re.M), "push と PR の両方で走る"
    assert workflow.count("runs-on: ubuntu-latest") == 1 and workflow.count("runs-on: windows-latest") == 1
    assert workflow.count("tests/test_c_api_natural_sdk.py") == 2, "Linux と Windows の両方が同じ試験を回す"
    for generator, compiler in (("Visual Studio 17 2022", "MSVC"), ("MinGW Makefiles", "GNU")):
        assert "generator: %s\n            compiler_id: %s\n" % (generator, compiler) in workflow, generator
    # どのコンパイラで組んだかを試験に確かめさせ、skip を成功にしない
    assert "FULLSEYE_EXPECT_CXX_COMPILER_ID: ${{ matrix.compiler_id }}" in workflow
    assert "CMAKE_GENERATOR: ${{ matrix.generator }}" in workflow and "'SKIPPED'" in workflow
    section = _compilers_section()
    assert "windows-latest" in section and "`MinGW Makefiles`" in section
    assert "ランナーに入っている版で、上の表の版では\n  ない" in section, "CI が見る版と実測の版を混ぜない"


def test_the_troubleshooting_entry_for_the_cmake_stop_exists_and_is_reachable():
    text = (DOCS / "C_API.md").read_text(encoding="utf-8")
    assert text.count('<a id="troubleshooting"></a>') == 1
    assert text.index('<a id="compilers"></a>') < text.index("](#troubleshooting)") < text.index('<a id="troubleshooting"></a>')
    trouble = text.split('<a id="troubleshooting"></a>', 1)[1]
    assert trouble.lstrip().startswith("## うまく動かないとき / Troubleshooting")
    assert trouble.count("### `Invalid character escape` で configure が止まる(Windows)") == 1
    entry = trouble.split("### `Invalid character escape` で configure が止まる(Windows)", 1)[1].split("\n## ", 1)[0]
    for phrase in ("Invalid character escape '", "Fullseye 1.2.0", "4.0 より前の CMake", "3.31.6", "CMake 4 系",
                   "1.2.0 の次の版", "-Dfullseye_DIR=$PWD", "fullseye_SDK_(SOURCE_FILE|INCLUDE_DIR)"):
        assert phrase in entry, "うまく動かないときの項に %r が無い" % phrase
    # 診断の注記: 1.2.0 の --doctor を無条件には勧めない
    sdk_cli = text.split("\n## SDK CLI\n", 1)[1].split("\n## ", 1)[0]
    assert "MISSING: a C++ compiler" in sdk_cli and "vswhere" in sdk_cli and "1.2.0 の次の版" in sdk_cli


def test_the_github_cover_names_the_checked_compilers_with_versions():
    """ルートの README.md(GitHub の表紙・PyPI の説明)の C / C++ の行: 確認済みのコンパイラを、版と確かめ方つきで。"""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = [line for line in text.split("\n") if line.startswith("| **From C / C++ (native SDK)** |")]
    assert len(rows) == 1, len(rows)
    row = rows[0]
    for word in ("embeds CPython 3.11", "Python is needed at run time too", "GCC on Linux by CI on every push",
                 "on Windows 11 x64, MSVC %s / %s and MinGW-w64 gcc %s" % (FACTS["msvc0"], FACTS["msvc1"], FACTS["gcc"]),
                 "measured on one PC on " + FACTS["date"], "CMake " + FACTS["cmake"],
                 "with the %s release on Windows use CMake 4.x" % FACTS["release"],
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
