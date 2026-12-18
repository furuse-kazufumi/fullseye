# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Static packaging gates; never execute the installer / インストーラーを実行しない静的な門。"""
from pathlib import Path
import re
import tomllib

import pytest

from fullseye.install_components import INSTALL_COMPONENTS, SDK_LAYOUT

ROOT = Path(__file__).resolve().parents[1]


def test_native_sdk_is_standard_and_the_compatibility_extra_stays_empty():
    """1.3.0 keeps the published empty extra / 公開済みの空 extra を 1.3.0 でも保つ。"""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert "pybind11==2.13.6" in project["dependencies"]
    assert not any(item.startswith("cmake") for item in project["dependencies"])
    native = project["optional-dependencies"]["native"]
    assert native == []


def test_sdk_is_a_standard_component_with_fixed_wheel_destinations():
    sdk = INSTALL_COMPONENTS["sdk"]
    assert sdk.selectable is False and sdk.python_extra is None
    assert sdk.development_only is False
    assert "--cmakedir" in sdk.runtime_note
    assert set(SDK_LAYOUT) == {"headers", "bridge_source", "cmake_config", "runtime_abi", "sdk_cli"}
    assert set(sdk.destinations) == set(SDK_LAYOUT.values())
    assert SDK_LAYOUT["headers"] == "fullseye/sdk/include/fullseye"
    assert SDK_LAYOUT["cmake_config"] == "fullseye/sdk/cmake"
    assert SDK_LAYOUT["runtime_abi"] == "fullseye/sdk/ABI_VERSION"


def test_cmake_exports_cxx_target_and_installs_all_headers():
    text = (ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "add_library(Fullseye::CXX ALIAS fullseye_cxx)" in text
    assert "fullseye.h fullseye.hpp fullseye_opencv.hpp fullseye_abi.h" in text
    config = ROOT / "fullseye" / "sdk" / "cmake" / "fullseyeConfig.cmake"
    assert config.is_file()
    text = config.read_text(encoding="utf-8")
    assert "fullseye::fullseye" in text and "fullseye_deploy_runtime" in text
    assert "FULLSEYE_DEFAULT_RUNTIME_ROOT" not in text
    assert "sdk_abi_version" in text and "copy_if_different" in text


CONFIG = ROOT / "fullseye" / "sdk" / "cmake" / "fullseyeConfig.cmake"
_SOURCE, _INCLUDE = "fullseye_SDK_SOURCE_FILE", "fullseye_SDK_INCLUDE_DIR"
#: Config の「\ を / に直す」所の命令。この 4 行が、この順で、最上位に 1 回だけ在ること。
_CONVERSION = ["if(CMAKE_HOST_WIN32)",
               'string(REPLACE "\\\\" "/" %s "${%s}")' % (_SOURCE, _SOURCE),
               'string(REPLACE "\\\\" "/" %s "${%s}")' % (_INCLUDE, _INCLUDE),
               "endif()"]
_OPENERS = ("if", "foreach", "while", "function", "macro", "block")


def _config_code(text: str) -> list[str]:
    """Config の命令の行(空行と注記の行を除く。コメントにしただけの「直し」を数えない)。"""
    return [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]


def _depth_before(code: list[str], index: int) -> int:
    """*index* 行目の手前で開いたままの if / foreach / while / function / macro / block の数。"""
    depth = 0
    for line in code[:index]:
        word = re.match(r"([A-Za-z_]+)\s*\(", line)
        name = word.group(1).lower() if word else ""
        if name in _OPENERS:
            depth += 1
        elif name.startswith("end") and name[3:] in _OPENERS:
            depth -= 1
    return depth


def check_config_path_conversion(text: str) -> None:
    """Config の文面が「ビルドの入力 2 つを、Windows のホストでだけ、target の前に / 区切りへ直す」形であること。

    合わなければ AssertionError。見ること:

    * 変換の 4 行(``_CONVERSION``)が 1 回だけ、この綴りで在る。条件は ``CMAKE_HOST_WIN32`` だけ
      (``WIN32`` は Linux から Windows 向けに組むときにも真になる。CMake の版では分けない —— 止まるのは 4.0 より前で、
      4 系だけで実行される直しは何も直さない)。
    * その 4 行は最上位に在る(``if(FALSE)``・呼ばれない ``function()`` などの中に入れただけの直しを通さない)。
    * 最初の target の命令より前に在り、手前に最上位の ``return()`` が無い。
    * 変換の後で、2 つの変数に書く命令が無い(直後に ``\\`` へ戻す・``file(TO_NATIVE_PATH)`` などを通さない):
      変換より後ろでは、変数の名前は ``${名前}`` の形(読むだけ)でしか現れない。
    * ``file(TO_CMAKE_PATH)`` を使わない(Windows 以外で導入先の ``:`` を区切りとして割る)。
    * runtime manifest に書く 3 つの値は元の綴りのまま(名前が裸で現れるのは、先頭の「必須の変数」の一覧だけ)。
    """
    code = _config_code(text)
    targets = [index for index, line in enumerate(code)
               if line.startswith(("add_library(", "add_executable(", "target_", "add_custom_command("))]
    assert targets and code[targets[0]] == 'add_library(fullseye_source_bridge SHARED "${%s}")' % _SOURCE
    assert code.count('target_include_directories(fullseye_source_bridge PUBLIC "${%s}")' % _INCLUDE) == 1
    host = [index for index, line in enumerate(code) if "CMAKE_HOST_WIN32" in line]
    assert len(host) == 1, "CMAKE_HOST_WIN32 must be read by exactly one line and never set: %s" % [code[i] for i in host]
    at = host[0]
    assert code[at:at + len(_CONVERSION)] == _CONVERSION, "the conversion block is not the expected four lines: %s" % (
        code[at:at + len(_CONVERSION)])
    assert _depth_before(code, at) == 0, "the conversion sits inside another block, so it may never run"
    early = [index for index, line in enumerate(code[:at]) if line.startswith("return(") and _depth_before(code, index) == 0]
    assert not early, "a top-level return() comes before the conversion"
    end = at + len(_CONVERSION)
    assert end <= targets[0], "the paths are converted after the first target command"
    joined = "\n".join(code)
    assert "TO_CMAKE_PATH" not in joined, "file(TO_CMAKE_PATH) splits a path at ':' off Windows; replace characters instead"
    for name in (_SOURCE, _INCLUDE):
        read = "${%s}" % name
        assert not [line for line in code[:at] if read in line], "%s is read before it is converted" % name
        assert [line for line in code[end:] if read in line], "%s is never used after the conversion" % name
        rewritten = [line for line in code[end:] if name in line.replace(read, "")]
        assert not rewritten, "%s is written again after the conversion: %s" % (name, rewritten)
    for name in ("fullseye_PYTHON_EXECUTABLE", "fullseye_PYTHON_HOME", "fullseye_PYTHON_RUNTIME_ROOT"):
        bare = [index for index, line in enumerate(code) if name in line.replace("${%s}" % name, "")]
        assert bare and max(bare) < at and len(bare) == 1, "%s must keep its native spelling: %s" % (
            name, [code[index] for index in bare])


def test_the_config_converts_both_build_inputs_on_a_windows_host_before_any_target():
    """ソースとインクルードのパスの ``\\`` を、Windows のホストでだけ、target を作る前に ``/`` へ直す。

    2026-11-30 の実測: shim は Windows では ``\\`` 区切りのパスを記録する。4.0 より前の CMake(Visual Studio 2022 に
    同梱の 3.31.6)は、それを ``add_library()`` のソースとして受けると「Invalid character escape」で止まった。
    Linux のパスには ``\\`` が無いので、Linux の CI はこの直しが消えても緑のまま —— だから文面をどの OS でも見る。

    同じ日の独立レビュー: 最初の直しは ``file(TO_CMAKE_PATH)`` だった。この命令は入力を探索パスとして読み、
    Windows 以外では ``:`` で割る(CMake 3.31.6 の cmFileCommand.cxx)。Windows だけの直しが、ほかの OS で ``:`` を
    含む導入先を「payload is missing」にする。だから Windows のホストでだけ、文字の置換で直す。

    命令を実際に CMake に実行させる門は tests/test_c_api_natural_sdk.py に在る: 変換の命令だけを script mode で回す門
    (どの OS でも走る)と、``\\`` 区切りの shim から configure する門(Windows。止まるのはソースの行で、インクルードの
    行は同じ綴りに揃えるための物なので、あちらの門はインクルードの行を外しても落ちない。その行を守るのはこの試験)。
    """
    check_config_path_conversion(CONFIG.read_text(encoding="utf-8"))


_BLOCK = "\n".join([_CONVERSION[0], "  " + _CONVERSION[1], "  " + _CONVERSION[2], _CONVERSION[3]]) + "\n"
_TARGET = "add_library(fullseye::fullseye ALIAS fullseye_source_bridge)\n"
#: 文面を残したまま直しを効かなくする書き換え(札, 元の文, 書き換えた文)。上の門がどれも断ること。
#: 2026-11-30 の独立レビューで、最初の門は「実行されない所へ入れる」「直後に戻す」の 4 通りを通していた。
_UNDONE = [
    ("both lines removed", _BLOCK, ""),
    ("source line removed", "  " + _CONVERSION[1] + "\n", ""),
    ("include line removed", "  " + _CONVERSION[2] + "\n", ""),
    ("only a comment", _BLOCK, "".join("# " + line + "\n" for line in _BLOCK.splitlines())),
    ("dead branch", _BLOCK, "if(FALSE)\n" + _BLOCK + "endif()\n"),
    ("only CMake 4 or newer", _BLOCK, "if(CMAKE_VERSION VERSION_GREATER_EQUAL 4.0)\n" + _BLOCK + "endif()\n"),
    ("never-called function", _BLOCK, "function(_fullseye_unused)\n" + _BLOCK + "endfunction()\n"),
    ("turned back right after", _BLOCK, _BLOCK + 'string(REPLACE "/" "\\\\" %s "${%s}")\n' % (_SOURCE, _SOURCE)),
    ("made native again", _BLOCK, _BLOCK + 'file(TO_NATIVE_PATH "${%s}" %s)\n' % (_INCLUDE, _INCLUDE)),
    ("set again from the shim value", "set(Python_EXECUTABLE ",
     'set(%s "${_fullseye_saved}")\nset(Python_EXECUTABLE ' % _SOURCE),
    ("moved after the first target", (_BLOCK, _TARGET), ("", _TARGET + _BLOCK)),
    ("file(TO_CMAKE_PATH) again", _BLOCK, 'file(TO_CMAKE_PATH "${%s}" %s)\nfile(TO_CMAKE_PATH "${%s}" %s)\n' % (
        _SOURCE, _SOURCE, _INCLUDE, _INCLUDE)),
    ("TO_CMAKE_PATH inside the host branch", "  " + _CONVERSION[1] + "\n",
     '  file(TO_CMAKE_PATH "${%s}" %s)\n' % (_SOURCE, _SOURCE)),
    ("WIN32 instead of the host", "if(CMAKE_HOST_WIN32)\n", "if(WIN32)\n"),
    ("condition narrowed", "if(CMAKE_HOST_WIN32)\n", "if(CMAKE_HOST_WIN32 AND CMAKE_VERSION VERSION_GREATER_EQUAL 4.0)\n"),
    ("host variable overwritten", _BLOCK, "set(CMAKE_HOST_WIN32 0)\n" + _BLOCK),
    ("early return", _BLOCK, "return()\n" + _BLOCK),
    ("replacement reversed", '"\\\\" "/" %s' % _SOURCE, '"/" "\\\\" %s' % _SOURCE),
    ("a manifest value converted too", _BLOCK,
     _BLOCK + 'string(REPLACE "\\\\" "/" fullseye_PYTHON_HOME "${fullseye_PYTHON_HOME}")\n'),
]


@pytest.mark.parametrize("label, old, new", _UNDONE, ids=[row[0] for row in _UNDONE])
def test_the_gate_rejects_each_known_way_of_keeping_the_text_and_losing_the_fix(label, old, new):
    text = CONFIG.read_text(encoding="utf-8")
    check_config_path_conversion(text)          # 元の文面は通る(下の「断る」が、別の理由で断っているのではない)
    olds, news = (old, new) if isinstance(old, tuple) else ((old,), (new,))
    broken = text
    for before, after in zip(olds, news, strict=True):
        assert broken.count(before) == 1, "%s: %r occurs %d times in the Config" % (label, before, broken.count(before))
        broken = broken.replace(before, after)
    assert broken != text
    with pytest.raises(AssertionError):
        check_config_path_conversion(broken)
