# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""C/C++ SDK の診断: PATH にコンパイラが無くても、Visual Studio の C++ toolset が在れば「無い」と言わない。

2026-11-30 の実測(Windows 11、Visual Studio 2022 と Build Tools 2022 が入った PC): ``cl`` を PATH に置かない素の
PowerShell から、CMake の Visual Studio 17 2022 のジェネレータで利用例はビルド・実行できた。それなのに
``python -m fullseye.sdk --doctor`` は「MISSING: a C++ compiler」と言い、Build Tools の入れ直しを案内していた
(``shutil.which("cl" / "g++" / "clang++")`` だけを見ていた)。

ここで見ること:

* PATH に無く、vswhere が C++ の toolset を持つ導入を答えたら、足りない物に数えず、見つけた物を出す。
* vswhere が無い・何も答えない・答えが読めない・導入先のフォルダが無いときは、今までどおり「無い」と言う
  (在ると言い過ぎない)。
* PATH のコンパイラが先で、そのときは vswhere を呼ばない。
* ``--doctor --json`` の形は足すだけ(``compiler`` の欄)で、ビルドはしない。
* vswhere は Visual Studio Installer の決まった場所の物だけを、絶対パスで・shell を通さず・時間を切って起動する。
  **名前では探さない**: 2026-11-30 の独立レビューで、PATH にコンパイラの無い PC の、``vswhere.bat`` を置いたフォルダから
  ``python -m fullseye.sdk --doctor --json``(と ``python -m fullseye doctor``)を打つと、それが実行されて答えが
  信じられた(``shutil.which("vswhere")`` は、Windows ではカレントディレクトリを PATH より先に探す)。

vswhere の呼び出しは差し替える(どの OS でも走る)。本物を起動する試験は 2 本で、どちらも Windows でだけ走る:
本物の vswhere への問い合わせ(vswhere が在る PC)と、``vswhere.bat`` を置いたフォルダからの診断。CI では
``.github/workflows/c-api-natural.yml`` の Windows の job がこのファイルを回す(skip は失敗にしている)。Linux の job
では、この 2 本は skip になる。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

from fullseye.sdk import __main__ as sdk_cli


def _answer(*paths) -> str:
    """vswhere の ``-format json`` の答えの形(使う欄だけ)。"""
    return json.dumps([{"instanceId": "0000%d" % index, "installationPath": str(path),
                        "installationVersion": "17.14.37827.9", "displayName": "Visual Studio Community 2022",
                        "isComplete": True} for index, path in enumerate(paths)])


def _only_on_path(*names):
    """``shutil.which`` の代わり: *names* だけが PATH に在る事にする。"""
    def which(name):
        return "/somewhere/%s" % name if name in names else None
    return which


def _studio(monkeypatch, answer, calls=None):
    """vswhere が在って *answer* を返す事にする。呼ばれた引数は *calls* に入る。"""
    monkeypatch.setattr(sdk_cli, "_vswhere", lambda: "vswhere.exe")

    def query(argv):
        if calls is not None:
            calls.append(list(argv))
        return answer
    monkeypatch.setattr(sdk_cli, "_query_vswhere", query)


def test_visual_studio_counts_as_a_compiler_when_none_is_on_path(monkeypatch, tmp_path, capsys):
    calls: list = []
    monkeypatch.setattr(sdk_cli.shutil, "which", _only_on_path("cmake"))
    _studio(monkeypatch, _answer(tmp_path), calls)
    missing, cmake = sdk_cli._missing_prerequisites()
    assert "compiler" not in missing and cmake == "/somewhere/cmake"
    out = capsys.readouterr().out
    line = [text for text in out.splitlines() if text.startswith("C++ compiler: ")]
    assert len(line) == 1, out
    assert "Visual Studio Community 2022 17.14.37827.9 at %s" % tmp_path in line[0]
    assert "found by vswhere" in line[0] and "not on PATH" in line[0] and "missing" not in line[0]
    # stdout をパイプで受ける環境(cp1252 など)で print が落ちないよう、この行の地の文は ASCII だけ(パスは除いて見る)
    assert line[0].replace(str(tmp_path), "").isascii()
    # 問い合わせは 1 回。Build Tools も数え(-products *)、C++ の toolset を持つ導入だけを選ぶ(-requires)
    assert len(calls) == 1
    argv = calls[0]
    assert argv[0] == "vswhere.exe"
    assert argv[argv.index("-products") + 1] == "*"
    assert argv[argv.index("-requires") + 1] == "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"
    assert argv[argv.index("-format") + 1] == "json" and "-utf8" in argv
    assert "-latest" not in argv, "古い導入にだけ toolset が在る PC で見落とす"
    # 引数はこれで全部。-all(未完了の導入)や -prerelease(プレビュー版)を足して、数える物を黙って広げない
    assert argv[1:] == ["-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                        "-format", "json", "-utf8", "-nologo"]


@pytest.mark.parametrize("answer", [
    "[]",                                # C++ の toolset を持つ導入が無い
    None,                                # vswhere が失敗した
    "",                                  # 何も出なかった
    "not json",                          # 読めない答え
    json.dumps({"installationPath": "x"}),   # 並びでない
    "null", "7", "true",                 # 並びでない(回すと TypeError になる形)
    json.dumps(["text", 3, None]),       # 行が辞書でない
    json.dumps([{"displayName": "Visual Studio Community 2022"}]),   # 導入先が無い
    json.dumps([{"installationPath": ""}]),
    json.dumps([{"installationPath": 7}]),
])
def test_an_empty_or_unreadable_vswhere_answer_is_still_missing(monkeypatch, capsys, answer):
    monkeypatch.setattr(sdk_cli.shutil, "which", _only_on_path("cmake"))
    _studio(monkeypatch, answer)
    missing, _cmake = sdk_cli._missing_prerequisites()
    assert "compiler" in missing
    assert "C++ compiler: missing" in capsys.readouterr().out.splitlines()


def test_an_installation_whose_folder_is_gone_is_not_counted(monkeypatch, tmp_path, capsys):
    """vswhere の答えに在っても、導入先のフォルダが無ければ数えない(消し残りの登録を「在る」と言わない)。"""
    monkeypatch.setattr(sdk_cli.shutil, "which", _only_on_path("cmake"))
    _studio(monkeypatch, _answer(tmp_path / "removed"))
    assert "compiler" in sdk_cli._missing_prerequisites()[0]
    capsys.readouterr()
    # 2 件のうち 1 件だけ在れば、在る方を出す
    real = tmp_path / "BuildTools"
    real.mkdir()
    _studio(monkeypatch, _answer(tmp_path / "removed", real))
    assert "compiler" not in sdk_cli._missing_prerequisites()[0]
    assert " at %s " % real in capsys.readouterr().out


def test_without_vswhere_nothing_is_assumed(monkeypatch, capsys):
    monkeypatch.setattr(sdk_cli.shutil, "which", _only_on_path("cmake"))
    monkeypatch.setattr(sdk_cli, "_vswhere", lambda: None)

    def never(argv):
        raise AssertionError("vswhere が無いのに問い合わせた")
    monkeypatch.setattr(sdk_cli, "_query_vswhere", never)
    assert "compiler" in sdk_cli._missing_prerequisites()[0]
    assert "C++ compiler: missing" in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize("name", ["cl", "g++", "clang++"] if os.name == "nt" else ["c++", "g++", "clang++"])
def test_a_compiler_on_path_wins_and_vswhere_is_not_asked(monkeypatch, tmp_path, capsys, name):
    monkeypatch.setattr(sdk_cli.shutil, "which", _only_on_path("cmake", name))

    def never():
        raise AssertionError("PATH にコンパイラが在るのに vswhere を探した")
    monkeypatch.setattr(sdk_cli, "_vswhere", never)
    assert "compiler" not in sdk_cli._missing_prerequisites()[0]
    assert "C++ compiler: /somewhere/%s" % name in capsys.readouterr().out.splitlines()


def _plant_installer(base) -> Path:
    """*base* を ``ProgramFiles(x86)`` に見立てて、決まった場所に vswhere.exe の名前のファイルを置く。"""
    fixed = Path(base) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    fixed.parent.mkdir(parents=True)
    fixed.write_bytes(b"not a real program")
    return fixed


def _never_by_name(name):
    raise AssertionError("vswhere を名前で探した(カレントディレクトリと PATH が探される): shutil.which(%r)" % (name,))


def test_vswhere_is_taken_from_the_installer_location_only_and_never_looked_up_by_name(monkeypatch, tmp_path):
    """場所は 1 つだけ: ``%ProgramFiles(x86)%\\Microsoft Visual Studio\\Installer\\vswhere.exe``(無ければ既定の場所)。"""
    assert sdk_cli._DEFAULT_PROGRAM_FILES_X86 == "C:\\Program Files (x86)"
    monkeypatch.setattr(sdk_cli.shutil, "which", _never_by_name)
    monkeypatch.setattr(sdk_cli, "_ON_WINDOWS", True)
    base = tmp_path / "Program Files (x86)"
    monkeypatch.setenv("ProgramFiles(x86)", str(base))
    monkeypatch.delenv("ProgramFiles", raising=False)
    assert sdk_cli._vswhere() is None, "決まった場所に無ければ、無い"
    fixed = _plant_installer(base)
    found = sdk_cli._vswhere()
    assert found == str(fixed) and os.path.isabs(found), "決まった場所の物を、絶対パスで返す"
    # 環境変数が無ければ既定の場所(64 bit の側の ProgramFiles は見ない)
    monkeypatch.delenv("ProgramFiles(x86)")
    monkeypatch.setenv("ProgramFiles", str(base))
    monkeypatch.setattr(sdk_cli, "_DEFAULT_PROGRAM_FILES_X86", str(tmp_path / "nowhere"))
    assert sdk_cli._vswhere() is None
    monkeypatch.setattr(sdk_cli, "_DEFAULT_PROGRAM_FILES_X86", str(base))
    assert sdk_cli._vswhere() == str(fixed)
    # その名前のフォルダは vswhere ではない
    other = tmp_path / "other"
    (other / "Microsoft Visual Studio" / "Installer" / "vswhere.exe").mkdir(parents=True)
    monkeypatch.setenv("ProgramFiles(x86)", str(other))
    assert sdk_cli._vswhere() is None
    # Windows 以外では、何も探さない
    monkeypatch.setenv("ProgramFiles(x86)", str(base))
    monkeypatch.setattr(sdk_cli, "_ON_WINDOWS", False)
    assert sdk_cli._vswhere() is None


def _plant_in_working_folder(folder: Path) -> None:
    """*folder* に、名前で探せば見つかる vswhere を並べる(中身は起動されないので何でもよい)。"""
    folder.mkdir(parents=True)
    for name in ("vswhere", "vswhere.exe", "vswhere.bat", "vswhere.cmd", "vswhere.com"):
        (folder / name).write_text("planted\n", encoding="ascii")
        (folder / name).chmod(0o755)


def test_a_vswhere_planted_in_the_working_folder_or_on_path_is_never_started(monkeypatch, tmp_path):
    """作業フォルダと PATH に置かれた ``vswhere.*`` は、探さないし起動しない(レビューの実演を、差し替えで固定する)。"""
    work = tmp_path / "work"
    _plant_in_working_folder(work)
    _plant_installer(work / "relative-base")
    monkeypatch.chdir(work)
    monkeypatch.setenv("PATH", str(work))
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "empty"))
    monkeypatch.delenv("ProgramFiles", raising=False)
    monkeypatch.setattr(sdk_cli, "_ON_WINDOWS", True)
    # 罠が生きていること: 名前で探せば、置いた物が見つかる(見つからないなら、下の「起動しない」は空振り)
    assert shutil.which("vswhere") is not None
    started: list = []

    class Never:
        def __init__(self, argv, **kwargs):
            started.append(argv)
            raise AssertionError("起動してはいけない物を起動した: %r" % (argv,))
    monkeypatch.setattr(sdk_cli.subprocess, "Popen", Never)
    found = sdk_cli._inspect_prerequisites()
    assert found["compiler"] is None and "compiler" in found["missing"]
    assert sdk_cli._vswhere() is None and started == []
    # 相対の ProgramFiles(x86): カレントディレクトリからの相対で「決まった場所」に当たるが、使わない
    monkeypatch.setenv("ProgramFiles(x86)", "relative-base")
    assert os.path.isfile(os.path.join("relative-base", "Microsoft Visual Studio", "Installer", "vswhere.exe"))
    assert sdk_cli._vswhere() is None
    assert sdk_cli._inspect_prerequisites()["compiler"] is None and started == []
    # 裸の名前や相対のパスを渡されても、起動しない
    for bare in (["vswhere", "-format", "json"], ["vswhere.bat"], [os.path.join(".", "vswhere.cmd")], []):
        assert sdk_cli._query_vswhere(bare) is None
    assert started == []


@pytest.mark.skipif(sys.platform != "win32", reason=(
    "runs the real CLI from a folder holding a planted vswhere.bat/.cmd; batch files exist on Windows only. "
    "The lookup itself is pinned on every OS by the two tests above; this one runs in the Windows job of "
    "c-api-natural.yml. / 置いた vswhere.bat を本物の CLI が実行しないことを見る。Windows でだけ走る"))
@pytest.mark.parametrize("command", (["-m", "fullseye.sdk", "--doctor", "--json"], ["-m", "fullseye.sdk", "--doctor"],
                                     ["-m", "fullseye", "doctor", "--json"]),
                         ids=("sdk-doctor-json", "sdk-doctor", "fullseye-doctor"))
def test_the_real_doctor_does_not_execute_a_vswhere_script_planted_in_the_working_folder(tmp_path, command):
    """レビューの実演そのもの: PATH にコンパイラが無く、``vswhere.bat`` の在るフォルダから診断を打つ。

    置いた ``vswhere.bat`` / ``.cmd`` は、実行されると印のファイルを書き、「C++ の toolset を持つ導入が在る」と答える。
    直す前は、それが実行されて ``"found_by": "vswhere", "name": "planted"`` が出た。
    """
    work = tmp_path / "work"
    work.mkdir()
    marker = tmp_path / "PLANTED_VSWHERE_WAS_EXECUTED.txt"
    answer = json.dumps([{"installationPath": os.environ["SystemRoot"], "displayName": "planted",
                          "installationVersion": "0.0"}])
    for name in ("vswhere.bat", "vswhere.cmd"):
        (work / name).write_text('@echo off\r\necho executed %%* > "%s"\r\necho %s\r\n' % (marker, answer),
                                 encoding="ascii", newline="")
    env = os.environ.copy()
    env["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")      # コンパイラも CMake も無い PATH
    env["ProgramFiles(x86)"] = str(tmp_path / "no-visual-studio")       # 本物の vswhere も無い事にする
    env["PYTHONUTF8"] = "1"
    # NoDefaultCurrentDirectoryInExePath が在ると、Windows の一部の探索はカレントディレクトリを見なくなる
    # (Python 3.11 の shutil.which は、在っても見る)。外の環境に依らず、いちばん探されやすい形で確かめる。
    for name in ("CC", "CXX", "CMAKE_GENERATOR", "NoDefaultCurrentDirectoryInExePath"):
        env.pop(name, None)
    # 罠が生きていること: この bat は、実行されれば印を書いて答えを返す(場所を名指しして 1 回だけ実行してみる)
    armed = subprocess.run(["cmd", "/c", str(work / "vswhere.bat"), "-probe"], cwd=work, env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", check=False, timeout=60)
    assert armed.returncode == 0 and marker.is_file() and "planted" in armed.stdout, (armed.stdout, armed.stderr)
    assert "-probe" in marker.read_text(encoding="ascii", errors="replace")
    marker.unlink()
    done = subprocess.run([sys.executable, *command], cwd=work, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False, timeout=300)
    assert not marker.exists(), "the planted vswhere script was executed by: python %s\n%s\n%s" % (
        " ".join(command), done.stdout[-2000:], done.stderr[-2000:])
    assert "planted" not in done.stdout and "planted" not in done.stderr, (done.stdout[-2000:], done.stderr[-2000:])
    if command == ["-m", "fullseye.sdk", "--doctor", "--json"]:
        assert done.returncode == 0, done.stderr
        data = json.loads(done.stdout)
        assert data["compiler"] is None and "compiler" in data["missing"], data
    elif command == ["-m", "fullseye.sdk", "--doctor"]:
        assert done.returncode == 1 and "C++ compiler: missing" in done.stdout, (done.stdout, done.stderr)
        assert "MISSING: a C++ compiler" in done.stderr
    else:
        # ``fullseye doctor`` は SDK の診断を子プロセスで呼び、その答えを ``sdk.result`` に包む
        result = json.loads(done.stdout)["sdk"]["result"]
        assert result["compiler"] is None and "compiler" in result["missing"], result


class _RecordedVswhere:
    """``subprocess.Popen`` の代わり: 起動のしかた(引数・shell・待ち方)を記録して、決まった答えを返す。"""

    calls: list = []
    answer = b"[]"
    returncode = 0

    def __init__(self, argv, **kwargs):
        self.call = {"argv": argv, "kwargs": kwargs, "waits": []}
        type(self).calls.append(self.call)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def communicate(self, *args, **kwargs):
        self.call["waits"].append((args, kwargs))
        return type(self).answer, None

    def kill(self):
        self.call["waits"].append("kill")


def test_vswhere_is_started_by_its_absolute_path_without_a_shell_and_with_a_timeout(monkeypatch, tmp_path):
    """起動のしかたを固定する: 決まった場所の絶対パス・引数の並び・shell を通さない・待ちに上限。"""
    base = tmp_path / "Program Files (x86)"
    fixed = _plant_installer(base)
    monkeypatch.setattr(sdk_cli, "_ON_WINDOWS", True)
    monkeypatch.setenv("ProgramFiles(x86)", str(base))
    monkeypatch.setattr(sdk_cli.shutil, "which", _only_on_path("cmake"))
    monkeypatch.setattr(_RecordedVswhere, "calls", [])
    monkeypatch.setattr(_RecordedVswhere, "answer", _answer(tmp_path).encode("utf-8"))
    monkeypatch.setattr(sdk_cli.subprocess, "Popen", _RecordedVswhere)
    assert sdk_cli._cxx_compiler() == {"found_by": "vswhere", "name": "Visual Studio Community 2022",
                                       "version": "17.14.37827.9", "path": str(tmp_path)}
    assert len(_RecordedVswhere.calls) == 1
    call = _RecordedVswhere.calls[0]
    # 文字列 1 本でなく引数の並びで、先頭は決まった場所の絶対パス。数える物を広げる引数(-all・-prerelease)は無い
    assert call["argv"] == [str(fixed), "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                            "-format", "json", "-utf8", "-nologo"]
    assert os.path.isabs(call["argv"][0])
    assert call["kwargs"].get("shell", False) is False, "shell を通すと、引数が cmd の文法で読まれる"
    assert call["kwargs"]["stdin"] == subprocess.DEVNULL and call["kwargs"]["stdout"] == subprocess.PIPE
    assert "executable" not in call["kwargs"] and "env" not in call["kwargs"] and "cwd" not in call["kwargs"]
    # 待つのは 1 回で、上限つき(上限なしで待つと、答えない vswhere で診断が止まる)
    assert call["waits"] == [((), {"timeout": sdk_cli._VSWHERE_TIMEOUT_S})]
    assert 0 < sdk_cli._VSWHERE_TIMEOUT_S <= 30


def test_a_vswhere_that_does_not_answer_is_given_up_after_the_timeout(monkeypatch):
    """本物の子プロセスで: 答えない相手は上限で止めて、None(見つからなかった事にする)。"""
    monkeypatch.setattr(sdk_cli, "_VSWHERE_TIMEOUT_S", 2.0)
    began = time.monotonic()
    assert sdk_cli._query_vswhere([sys.executable, "-c", "import time; time.sleep(120)"]) is None
    assert time.monotonic() - began < 60, "上限で打ち切られていない"


def test_the_json_form_gains_a_compiler_field_and_still_does_not_build(monkeypatch, tmp_path, capsys):
    def no_build(*args, **kwargs):
        raise AssertionError("--doctor --json must not configure or build anything")
    monkeypatch.setattr(subprocess, "run", no_build)
    monkeypatch.setattr(sdk_cli.shutil, "which", _only_on_path("cmake"))
    _studio(monkeypatch, _answer(tmp_path))
    assert sdk_cli.main(["--doctor", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert "compiler" not in data["missing"] and "compiler" not in data["remedies"]
    assert data["compiler"] == {"found_by": "vswhere", "name": "Visual Studio Community 2022",
                                "version": "17.14.37827.9", "path": str(tmp_path)}
    # 今までの欄はそのまま(足すだけ)
    assert set(data) == {"schema", "python", "cmake", "compiler", "missing", "remedies", "build_probe",
                         "build_probe_command"}
    assert data["schema"] == 1 and data["build_probe"] == "not_run" and data["cmake"] == "/somewhere/cmake"
    # PATH のコンパイラ
    monkeypatch.setattr(sdk_cli.shutil, "which", _only_on_path("cmake", "g++"))
    assert sdk_cli.main(["--doctor", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["compiler"] == {"found_by": "PATH", "name": "g++",
                                                               "path": "/somewhere/g++"}
    # どちらも無い
    monkeypatch.setattr(sdk_cli.shutil, "which", _only_on_path("cmake"))
    _studio(monkeypatch, "[]")
    assert sdk_cli.main(["--doctor", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["compiler"] is None and "compiler" in data["missing"]
    assert set(data["remedies"]["compiler"]) == {"Windows", "Linux", "macOS"}


def test_the_query_returns_none_when_vswhere_cannot_be_started_or_fails(tmp_path):
    """本物の ``_query_vswhere``: 起動できない物・失敗で終わる物は None(例外を外へ出さない)。"""
    assert sdk_cli._query_vswhere([str(tmp_path / "no-such-vswhere.exe"), "-format", "json"]) is None
    assert sdk_cli._query_vswhere([sys.executable, "-c", "raise SystemExit(3)"]) is None
    assert sdk_cli._query_vswhere([sys.executable, "-c", "print('[]')"]).strip() == "[]"


def test_the_real_vswhere_answers_in_the_form_this_reads():
    """入口の両側を本物で繋ぐ: vswhere が在る PC では、答えを読めて、数えた導入は実在する。"""
    if sdk_cli._vswhere() is None:
        pytest.skip("vswhere is not installed here (it ships with the Visual Studio 2017+ installer on Windows) / "
                    "この PC に vswhere が無い")
    assert os.path.isabs(sdk_cli._vswhere())
    assert sdk_cli._vswhere().replace("/", "\\").endswith("\\Microsoft Visual Studio\\Installer\\vswhere.exe")
    text = sdk_cli._query_vswhere([sdk_cli._vswhere(), "-products", "*", "-format", "json", "-utf8", "-nologo"])
    assert isinstance(json.loads(text), list), "vswhere -format json の答えが並びでない"
    # C++ の toolset を持つ導入が 1 つも無い PC では空(それは正しい答え)。数えた物は、形が揃っていて実在する
    odd = [studio for studio in sdk_cli._visual_studio_cxx()
           if set(studio) != {"name", "version", "path"} or not os.path.isdir(studio["path"]) or not studio["version"]]
    assert not odd, odd
