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

vswhere の呼び出しは差し替える(どの OS でも走る)。本物の vswhere への問い合わせは、vswhere が在る PC でだけ回す。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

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


def test_vswhere_is_looked_for_on_path_and_then_at_the_installer_location(monkeypatch, tmp_path):
    asked: list = []

    def which(name):
        asked.append(name)
        return None
    monkeypatch.setattr(sdk_cli.shutil, "which", which)
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path))
    assert sdk_cli._vswhere() is None
    fixed = str(tmp_path / "Microsoft Visual Studio" / "Installer" / "vswhere.exe")
    assert asked == ["vswhere", fixed]
    # 決まった場所に在れば、それを返す
    monkeypatch.setattr(sdk_cli.shutil, "which", lambda name: name if name == fixed else None)
    assert sdk_cli._vswhere() == fixed
    # PATH に在れば、そちらが先
    monkeypatch.setattr(sdk_cli.shutil, "which", lambda name: "/bin/vswhere" if name == "vswhere" else name)
    assert sdk_cli._vswhere() == "/bin/vswhere"
    # Windows 以外(ProgramFiles の環境変数が無い)では、PATH に無ければ無い
    monkeypatch.delenv("ProgramFiles(x86)")
    monkeypatch.delenv("ProgramFiles", raising=False)
    monkeypatch.setattr(sdk_cli.shutil, "which", lambda name: None)
    assert sdk_cli._vswhere() is None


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
    text = sdk_cli._query_vswhere([sdk_cli._vswhere(), "-products", "*", "-format", "json", "-utf8", "-nologo"])
    assert isinstance(json.loads(text), list), "vswhere -format json の答えが並びでない"
    # C++ の toolset を持つ導入が 1 つも無い PC では空(それは正しい答え)。数えた物は、形が揃っていて実在する
    odd = [studio for studio in sdk_cli._visual_studio_cxx()
           if set(studio) != {"name", "version", "path"} or not os.path.isdir(studio["path"]) or not studio["version"]]
    assert not odd, odd
