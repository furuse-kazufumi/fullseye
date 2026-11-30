# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Static packaging gates; never execute the installer / インストーラーを実行しない静的な門。"""
from pathlib import Path
import re
import tomllib

from fullseye.install_components import INSTALL_COMPONENTS, SDK_LAYOUT

ROOT = Path(__file__).resolve().parents[1]


def test_native_sdk_is_standard_and_pybind11_is_pinned_without_a_build_tool():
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


def test_the_config_gives_both_build_inputs_the_cmake_path_form_before_any_target():
    """ソースとインクルードのパスを、target を作る前に CMake の形(/ 区切り)へ直す / paths are converted first.

    2026-11-30 の実測: shim は Windows では ``\\`` 区切りのパスを記録する。4.0 より前の CMake(Visual Studio 2022 に
    同梱の 3.31.6)は、それを ``add_library()`` のソースとして受けると「Invalid character escape」で止まった。
    Linux のパスには ``\\`` が無いので、Linux の CI はこの直しが消えても緑のまま —— だから文面をどの OS でも見る。
    実際に CMake を回す門は tests/test_c_api_natural_sdk.py(Windows。止まるのはソースの行で、インクルードの行は
    同じ綴りに揃えるための物なので、あちらの門はインクルードの行を外しても落ちない。その行を守るのはこの試験)。
    """
    config = (ROOT / "fullseye" / "sdk" / "cmake" / "fullseyeConfig.cmake").read_text(encoding="utf-8")
    # 注記の行は数えない(コメントにしただけの「直し」を通さない)
    code = [line.strip() for line in config.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    targets = [index for index, line in enumerate(code)
               if line.startswith(("add_library(", "add_executable(", "target_", "add_custom_command("))]
    assert targets and code[targets[0]] == 'add_library(fullseye_source_bridge SHARED "${fullseye_SDK_SOURCE_FILE}")'
    assert code.count('target_include_directories(fullseye_source_bridge PUBLIC "${fullseye_SDK_INCLUDE_DIR}")') == 1
    for name in ("fullseye_SDK_SOURCE_FILE", "fullseye_SDK_INCLUDE_DIR"):
        convert = 'file(TO_CMAKE_PATH "${%s}" %s)' % (name, name)
        at = [index for index, line in enumerate(code) if line == convert]
        assert len(at) == 1, "%s: expected exactly one line %r, found %d" % (name, convert, len(at))
        assert at[0] < targets[0], "%s is converted after the first target command" % name
        uses = [index for index, line in enumerate(code) if "${%s}" % name in line and index != at[0]]
        assert uses and min(uses) > at[0], "%s is read before it is converted" % name
        later = [line for line in code[at[0] + 1:]
                 if re.match(r"(set|unset)\(\s*%s\b" % name, line)
                 or re.search(r"(TO_NATIVE_PATH|NATIVE_PATH).*\b%s\b" % name, line)]
        assert not later, "%s is changed again after the conversion: %s" % (name, later)
    # runtime manifest に書く 3 つの値は元の綴りのまま(tests/test_c_api_natural_sdk.py が runtime_root の一致を見る)
    for name in ("fullseye_PYTHON_EXECUTABLE", "fullseye_PYTHON_HOME", "fullseye_PYTHON_RUNTIME_ROOT"):
        assert not [line for line in code if "TO_CMAKE_PATH" in line and name in line], name
