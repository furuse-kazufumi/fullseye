# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""C/C++ SDK の利用側の CI(.github/workflows/c-api-natural.yml)の形と、文書がその CI について書く文。

2026-11-30 の独立レビューで見つかった事:

* 足した Windows の job は ``windows-latest`` と ``Visual Studio 17 2022`` のジェネレータの組だった。そのときの
  windows-latest のイメージ(windows-2025-vs2026)には Visual Studio 2026 しか無く、configure できない見込みだった。
* 通ったとしても、ランナーの CMake が 4 系だけなら、直した不具合(4.0 より前の CMake が ``\\`` 区切りのパスで止まる)を
  1 度も踏まない。直しを消しても緑になる。
* 文面を数えるだけの門は、次の写しをどれも通した: job に ``if: false`` と ``continue-on-error: true`` を足した物、
  skip を見つけた後の ``exit 1`` を ``exit 0`` にした物、Linux の job を ``--co``(収集だけ)にして試験ファイルの名前を
  コメントに残した物。
* 本物の vswhere に問い合わせる試験は Linux では skip になり、Windows の job は診断の試験ファイルを回していなかった
  (どの CI でも走らないまま緑)。

ここでは workflow を YAML として読んで形を確かめ(``check_workflow``)、その門が上の壊し方を断ることも確かめる。
文書(docs/C_API.md・CHANGELOG.md)がこの CI について書く文は、job の定義と突き合わせる。

**この試験が見ない事**: job が GitHub の上で実際に緑になるかどうか。見るのは、定義の形と、文書との一致だけ。
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "c-api-natural.yml"
LINUX, WINDOWS = "c-api-natural-consumer", "c-api-natural-consumer-windows"
RUNNER = "windows-2022"
LOG = "pytest-c-api-natural.log"
#: Windows の job が回す試験ファイル。OS によって skip になる試験を持つ 2 つ(利用側のビルド・診断)が入っていること。
WINDOWS_TESTS = ["tests/test_c_api_sdk_static.py", "tests/test_c_api_natural_sdk.py",
                 "tests/test_sdk_doctor_visual_studio_2026_11_30.py"]
PYTEST_LINUX = "python -m pytest tests/test_c_api_sdk_static.py tests/test_c_api_natural_sdk.py -q"
PYTEST_WINDOWS = ('& "$env:RUNNER_TEMP\\fullseye-venv\\Scripts\\python.exe" -m pytest %s -q -rs -s | Tee-Object -FilePath %s'
                  % (" ".join(WINDOWS_TESTS), LOG))
#: Windows の job の log に無ければ失敗にする行(試験が ``print`` する。-s で log に残る)。
MUST_BE_IN_THE_LOG = ["fullseye consumer compiler: ${{ matrix.compiler_id }} ",
                      "fullseye backslash-shim cmake (path): 3.",
                      "fullseye backslash-shim cmake (visual-studio): 3."]
MATRIX = [{"toolchain": "msvc", "generator": "Visual Studio 17 2022", "compiler_id": "MSVC"},
          {"toolchain": "mingw-gcc", "generator": "MinGW Makefiles", "compiler_id": "GNU"}]
#: 中身を見せるだけの塊(MinGW の脚でだけ gcc の版を出す)。これ以外の ``if (…) {`` は、失敗で終わること。
DISPLAY_ONLY = "'${{ matrix.toolchain }}' -eq 'mingw-gcc'"


def _keys(node, where: str = ""):
    """YAML の木の中の (場所, キー) を全部返す。"""
    if isinstance(node, dict):
        for key, value in node.items():
            yield where, key
            yield from _keys(value, "%s/%s" % (where, key))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _keys(value, "%s[%d]" % (where, index))


def _lines(script: str) -> list[str]:
    return [line.strip() for line in script.splitlines() if line.strip()]


def _guards(lines: list[str]) -> tuple[list[tuple[str, list[str]]], list[str]]:
    """PowerShell の ``if (条件) {`` … ``}`` の塊を (条件, 中の行) で返す。2 つ目は、塊の外の行。"""
    found: list[tuple[str, list[str]]] = []
    outside: list[str] = []
    index = 0
    while index < len(lines):
        opened = re.fullmatch(r"if \((.*)\) \{", lines[index])
        if opened:
            assert "}" in lines[index:], "an if block is never closed: %s" % lines[index]
            end = lines.index("}", index)
            found.append((opened.group(1), lines[index + 1:end]))
            index = end
        else:
            outside.append(lines[index])
        index += 1
    return found, outside


def check_workflow(text: str) -> None:
    """workflow の形を確かめる(合わなければ AssertionError)。見ること:

    * push と PR のたびに走る(絞り込みが無い)。job は Linux と Windows の 2 つ。
    * どこにも ``if:``・``continue-on-error:``・``needs:`` が無い(走らない job、落ちても緑の job を作らない)。
    * Linux の job は ubuntu-latest で、試験を実際に回す(``run:`` の行そのものを比べる。収集だけ・絞り込みを通さない)。
    * Windows の job は windows-2022 で、MSVC と MinGW-w64 gcc の 2 脚。試験 3 ファイルを回し、pytest の失敗・skip・
      「どのコンパイラで組んだか」「どの版の CMake で ``\\`` の門を回したか」の行が無いこと、のどれでも失敗で終わる。
    * PATH の CMake が 4.0 以上なら失敗で終わる。試験にも ``FULLSEYE_EXPECT_CMAKE_BEFORE_4=1`` を渡す。
    * 終了コードは 1 か、直前のコマンドの物だけ(``exit 0`` で失敗を成功に変えない)。
    """
    data = yaml.safe_load(text)
    assert isinstance(data, dict)
    triggers = data[True] if True in data else data.get("on")       # PyYAML は裸の on を真偽値として読む
    assert triggers == {"pull_request": None, "push": None, "workflow_dispatch": None}, triggers
    jobs = data["jobs"]
    assert list(jobs) == [LINUX, WINDOWS], list(jobs)
    banned = [(where, key) for where, key in _keys(data) if key in ("if", "continue-on-error", "needs")]
    assert not banned, "the workflow must not carry these keys: %s" % banned
    assert "exit 0" not in text and "|| true" not in text and "$ErrorActionPreference" not in text

    linux, windows = jobs[LINUX], jobs[WINDOWS]
    assert set(linux) == {"runs-on", "steps"} and linux["runs-on"] == "ubuntu-latest"
    assert [step["run"].strip() for step in linux["steps"] if "run" in step] == [
        "python -m pip install -e . pytest", PYTEST_LINUX]

    assert set(windows) == {"name", "runs-on", "timeout-minutes", "strategy", "steps"}, sorted(windows)
    assert windows["runs-on"] == RUNNER, "the Windows job must run on %s, not %s" % (RUNNER, windows["runs-on"])
    assert windows["name"] == "C API natural consumer (%s, ${{ matrix.toolchain }})" % RUNNER
    assert type(windows["timeout-minutes"]) is int and 10 <= windows["timeout-minutes"] <= 60
    assert windows["strategy"] == {"fail-fast": False, "matrix": {"include": MATRIX}}, windows["strategy"]

    pinned = [step["uses"] for job in (linux, windows) for step in job["steps"] if "uses" in step]
    assert len(pinned) == 4 and not [use for use in pinned
                                     if not re.fullmatch(r"actions/(checkout|setup-python)@[0-9a-f]{40}", use)], pinned
    versions = [step["with"] for job in (linux, windows) for step in job["steps"] if "with" in step]
    assert versions == [{"python-version": "3.11"}, {"python-version": "3.11"}], versions

    steps = [step for step in windows["steps"] if "run" in step]
    assert len(steps) == 3, "install, show the tools, run the tests: %s" % [step.get("name") for step in steps]
    stray = [step.get("name") for step in windows["steps"]
             if not set(step) <= {"uses", "with", "name", "shell", "env", "run"} or ("run" in step and step["shell"] != "pwsh")]
    assert not stray, stray
    exits = sorted(set(re.findall(r"\bexit\b[ \t]*([^\s}]*)", "\n".join(step["run"] for step in steps))))
    assert exits == ["$LASTEXITCODE", "1"], "only `exit 1` and `exit $LASTEXITCODE` may end a step: %s" % exits

    install, show, test = steps
    assert "env" not in install and "env" not in show
    assert _lines(install["run"])[-1].endswith("-m pip install -e . pytest")

    # 道具の版を出す step: PATH の CMake が 4.0 以上なら失敗で終わる
    show_lines = _lines(show["run"])
    assert show_lines[:2] == ["cmake --version", "$first = (cmake --version | Select-Object -First 1)"], show_lines[:2]
    show_guards, _outside = _guards(show_lines)
    assert [condition for condition, _body in show_guards] == [
        "$first -notmatch '^cmake version ([0-9]+)\\.([0-9]+)'", "[int]$Matches[1] -ge 4", DISPLAY_ONLY]
    assert show_guards[0][1][-1] == "exit 1" and show_guards[1][1][-1] == "exit 1"
    assert "exit" not in " ".join(show_guards[2][1])

    # 試験の step
    assert test["env"] == {"CMAKE_GENERATOR": "${{ matrix.generator }}",
                           "FULLSEYE_EXPECT_CXX_COMPILER_ID": "${{ matrix.compiler_id }}",
                           "FULLSEYE_EXPECT_CMAKE_BEFORE_4": "1"}, test["env"]
    test_lines = _lines(test["run"])
    assert test_lines[0] == PYTEST_WINDOWS, test_lines[0]
    assert test_lines[1] == "if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }", "a pytest failure must end the step"
    guards, outside = _guards(test_lines[2:])
    assert outside == [], "lines outside the checks: %s" % outside
    wanted = ["Select-String -Path %s -Pattern 'SKIPPED' -SimpleMatch -Quiet" % LOG]
    wanted += ["-not (Select-String -Path %s -Pattern '%s' -SimpleMatch -Quiet)" % (LOG, line) for line in MUST_BE_IN_THE_LOG]
    assert [condition for condition, _body in guards] == wanted
    endings = [body for _condition, body in guards if len(body) != 2 or not body[0].startswith("Write-Output '")
               or body[1] != "exit 1"]
    assert len(guards) == 4 and not endings, "every check must print why and end with `exit 1`: %s" % endings


def test_the_workflow_builds_on_linux_and_on_windows_2022_and_cannot_pass_without_running():
    check_workflow(WORKFLOW.read_text(encoding="utf-8"))


_SKIP_CHECK = "Write-Output 'the Windows consumer gates must not skip'\n            exit 1"
_PYTEST_EXIT = LOG + "\n          if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\n"
_MINGW_LEG = ("          - toolchain: mingw-gcc\n            generator: MinGW Makefiles\n"
              "            compiler_id: GNU\n")
#: 緑のまま役に立たなくする書き換え(札, 元の文, 書き換えた文)。上の門がどれも断ること。
_TOOTHLESS = [
    ("the Windows job never runs", "    runs-on: windows-2022\n", "    runs-on: windows-2022\n    if: false\n"),
    ("the Windows job cannot fail the workflow", "    runs-on: windows-2022\n",
     "    runs-on: windows-2022\n    continue-on-error: true\n"),
    ("a failing test step is forgiven", "        env:\n          CMAKE_GENERATOR:",
     "        continue-on-error: true\n        env:\n          CMAKE_GENERATOR:"),
    ("the test step is conditional", "        env:\n          CMAKE_GENERATOR:",
     "        if: matrix.toolchain == 'never'\n        env:\n          CMAKE_GENERATOR:"),
    ("the Linux job waits for a job that is skipped", "    runs-on: ubuntu-latest\n",
     "    runs-on: ubuntu-latest\n    needs: nothing\n"),
    ("a skip ends with success", _SKIP_CHECK, _SKIP_CHECK.replace("exit 1", "exit 0")),
    ("a skip only prints", _SKIP_CHECK, _SKIP_CHECK.replace("\n            exit 1", "")),
    ("the skip check is gone", "'SKIPPED' -SimpleMatch -Quiet) {", "'SKIPPED-NEVER' -SimpleMatch -Quiet) {"),
    ("a pytest failure is ignored", _PYTEST_EXIT, LOG + "\n"),
    ("the Linux job only collects", "run: " + PYTEST_LINUX + "\n",
     "run: python -m pytest tests/test_c_api_sdk_static.py -q --co  # tests/test_c_api_natural_sdk.py\n"),
    ("the Linux job selects by keyword", "run: " + PYTEST_LINUX + "\n", "run: " + PYTEST_LINUX + " -k static\n"),
    ("the Windows job selects by keyword", " -q -rs -s | Tee-Object", " -q -rs -s -k static | Tee-Object"),
    ("the Windows job drops the doctor tests", " tests/test_sdk_doctor_visual_studio_2026_11_30.py -q", " -q"),
    ("the Windows job drops the consumer tests", " tests/test_c_api_natural_sdk.py tests/test_sdk_doctor", " tests/test_sdk_doctor"),
    ("back on windows-latest", "    runs-on: windows-2022\n", "    runs-on: windows-latest\n"),
    ("the MinGW leg is gone", _MINGW_LEG, ""),
    ("the MSVC leg builds with another generator", "generator: Visual Studio 17 2022\n", "generator: Ninja\n"),
    ("the compiler is not checked", "          FULLSEYE_EXPECT_CXX_COMPILER_ID: ${{ matrix.compiler_id }}\n", ""),
    ("the CMake expectation is not passed", "          FULLSEYE_EXPECT_CMAKE_BEFORE_4: '1'\n", ""),
    ("the CMake expectation is switched off", "FULLSEYE_EXPECT_CMAKE_BEFORE_4: '1'", "FULLSEYE_EXPECT_CMAKE_BEFORE_4: '0'"),
    ("CMake 4 is accepted on PATH", "if ([int]$Matches[1] -ge 4) {", "if ([int]$Matches[1] -ge 5) {"),
    ("a CMake 4 only prints", "must build with a CMake older than 4.0\"\n            exit 1",
     "must build with a CMake older than 4.0\""),
    ("the CMake version line may be any", "'fullseye backslash-shim cmake (path): 3.'", "'fullseye backslash-shim cmake (path): '"),
    ("push runs are filtered by path", "  push:\n", "  push:\n    paths: ['native/**']\n"),
    ("pull requests do not run it", "  pull_request:\n", ""),
]


@pytest.mark.parametrize("label, old, new", _TOOTHLESS, ids=[row[0] for row in _TOOTHLESS])
def test_the_gate_rejects_each_known_way_of_keeping_the_workflow_green_without_checking(label, old, new):
    text = WORKFLOW.read_text(encoding="utf-8")
    check_workflow(text)                        # 元の文面は通る(下の「断る」が、別の理由で断っているのではない)
    assert text.count(old) == 1, "%s: %r occurs %d times in the workflow" % (label, old, text.count(old))
    broken = text.replace(old, new)
    yaml.safe_load(broken)                      # 壊した写しも YAML として読める(読めないから断られた、ではない)
    with pytest.raises(AssertionError):
        check_workflow(broken)


def test_the_lines_the_windows_job_looks_for_are_the_ones_the_tests_print():
    """job が log に探す行と、試験が出す行・読む環境変数が同じ綴りであること(片方だけ変えると job は必ず落ちる)。"""
    natural = (ROOT / "tests" / "test_c_api_natural_sdk.py").read_text(encoding="utf-8")
    for phrase in ('print("fullseye consumer compiler: %s %s" % ',
                   'print("fullseye backslash-shim cmake (%s): %s at %s" % ',
                   '@pytest.mark.parametrize("which", ("path", "visual-studio"))',
                   'os.environ.get("FULLSEYE_EXPECT_CXX_COMPILER_ID")',
                   'os.environ.get("FULLSEYE_EXPECT_CMAKE_BEFORE_4") == "1"',
                   "assert version < (4, 0), ("):
        assert natural.count(phrase) == 1, "tests/test_c_api_natural_sdk.py: %r occurs %d times" % (
            phrase, natural.count(phrase))
    missing = [name for name in WINDOWS_TESTS if not (ROOT / name).is_file()]
    assert not missing, missing


def test_every_sdk_test_that_skips_off_windows_is_run_by_the_windows_job():
    """Windows でだけ走る試験を持つ SDK の試験ファイルは、Windows の job の pytest の行に入っている。

    Linux の job と全体のスイート(Linux)では、その試験は skip になる。Windows の job が回さなければ、どの CI でも
    走らないまま緑になる(2026-11-30 の独立レビュー: 本物の vswhere に問い合わせる試験がそうだった)。
    """
    candidates = sorted(path for path in (ROOT / "tests").glob("test_*.py")
                        if re.search(r"test_(c_api|sdk)_", path.name))
    assert len(candidates) >= 4, [path.name for path in candidates]
    windows_only = ["tests/" + path.name for path in candidates
                    if re.search(r'skipif\(sys\.platform != "win32"|pytest\.skip\("vswhere is not installed',
                                 path.read_text(encoding="utf-8"))]
    assert "tests/test_c_api_natural_sdk.py" in windows_only and \
        "tests/test_sdk_doctor_visual_studio_2026_11_30.py" in windows_only, windows_only
    # ここに無い SDK の試験ファイルは、OS で skip にならない(増えたら下で落ちて分かる)
    not_run = [name for name in windows_only if name not in WINDOWS_TESTS]
    assert not not_run, "these SDK tests skip off Windows and no Windows job runs them: %s" % not_run


def _squash(text: str) -> str:
    """折り返しと字下げを無視して比べるための形(空白を全部落とす)。"""
    return re.sub(r"\s+", "", text)


#: docs/C_API.md が Windows の CI の job について書く文(日本語の箇条と、英語の要約の 1 文)。job の定義の言い換え。
#: 2026-12-01: job が PR #384 と master で走って緑になったので、「push と PR のたびに」「Python と照合」を書く
#: (作者:「それはアピールできる要素なのよ」)。「確認済み」「一致」とは書かない —— 版つきの確認は表の実測で、
#: job が見るのはランナーの版。
GUIDE_JA = ("- **Windows の CI の job**: 同じ workflow が、push と PR のたびに `windows-2022` のランナーでも同じ利用側の"
            "試験を回し、ビルド・実行して Python と照合する(2026-11-30 に追加。MSVC = `Visual Studio 17 2022` の"
            "ジェネレータ、ランナーに入っている MinGW-w64 の gcc = `MinGW Makefiles`。Fullseye は venv に入れる)。"
            "この job が見るのはランナーに入っている版で、上の表の版ではない(版は job のログに出る)。"
            "下の「CMake の版」の不具合が出る条件で回すために、ランナーの CMake が 4.0 より前であることも確かめる"
            "(4 系に上がると、job は落ちて知らせる)。")
GUIDE_EN = ("On every push and pull request, the same workflow also runs these consumer tests on a windows-2022 runner "
            "(added on 2026-11-30), with MSVC (the `Visual Studio 17 2022` generator) and with the runner's MinGW-w64 gcc "
            "(`MinGW Makefiles`), and compares the output with Python; it sees the versions installed on the runner, not "
            "the ones in the table, and it fails when the runner's CMake is 4.0 or newer, so that the fix described below "
            "stays exercised.")


def test_the_guide_describes_the_windows_job_as_it_is_defined_and_does_not_say_more():
    guide = (ROOT / "docs" / "C_API.md").read_text(encoding="utf-8")
    squashed = _squash(guide)
    assert squashed.count(_squash(GUIDE_JA)) == 1, "docs/C_API.md: the Japanese sentence about the Windows job changed"
    assert squashed.count(_squash(GUIDE_EN)) == 1, "docs/C_API.md: the English sentence about the Windows job changed"
    # ランナーの名前が出るのは、その 2 文と、表の CI の Windows の行だけ。古い名前は残っていない
    assert guide.count(RUNNER) == 3 and "windows-latest" not in guide and "windows-2025" not in guide
    ci_rows = [line for line in guide.split("\n") if line.startswith("| Windows Server 2022(`%s` のランナー)" % RUNNER)]
    assert len(ci_rows) == 1, "表に CI の Windows の行が無い"
    # job は on: push と pull_request で、パスの絞り込みが無い(「push と PR のたびに」と書ける条件)
    on = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))[True]
    assert set(on) >= {"push", "pull_request"} and not (on.get("push") or {}) and not (on.get("pull_request") or {}), on
    # 文は job の定義と合っている
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    job = data["jobs"][WINDOWS]
    assert job["runs-on"] == RUNNER and RUNNER in GUIDE_JA and RUNNER in GUIDE_EN
    for leg in job["strategy"]["matrix"]["include"]:
        assert "`%s`" % leg["generator"] in GUIDE_JA and "`%s`" % leg["generator"] in GUIDE_EN, leg
    # Linux の行: push と PR のたびに、ubuntu-latest で
    assert data["jobs"][LINUX]["runs-on"] == "ubuntu-latest"
    rows = [line for line in guide.split("\n") if line.startswith("| Linux(ubuntu-latest) | GCC")]
    assert len(rows) == 1 and "**CI**(`.github/workflows/c-api-natural.yml`)が push と PR のたびに" in rows[0]
    # Windows の job の文は、job が何をするかだけを書く(結果の言い切りは表の実測の側)
    for sentence in (GUIDE_JA, GUIDE_EN):
        claims = [word for word in ("通って", "通った", "通る", "緑", "確認済み", "一致", "passes", "passed", "green",
                                    "verified", "identical")
                  if word in sentence]
        assert not claims, "the sentence about the Windows job claims a result: %s" % claims


def test_the_changelog_names_the_runner_the_job_really_uses():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entry = changelog.split("### 直し — C/C++ SDK: Windows の MSVC と MinGW-w64 gcc での実測", 1)[1].split("\n## ", 1)[0]
    assert entry.count("- **CI**: `c-api-natural.yml` に %s の job を足した" % RUNNER) == 1
    assert "windows-latest" not in entry
    assert "`tests/test_c_api_ci_workflow_2026_11_30.py`" in entry and Path(__file__).name in entry
