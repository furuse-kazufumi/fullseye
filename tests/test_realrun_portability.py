# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Platform-independent parts of the native layer's tooling: library naming and the DLL
search path of the loader (Windows), the build script's command lines and error
classification, and the benchmark's adapter specs and machine description."""
import os

from realrun import _native


def test_library_suffix_matches_platform():
    assert _native.LIB_SUFFIX == (".dll" if os.name == "nt" else ".so")
    assert _native.DEFAULT_LIB.endswith("librealrun_fast" + _native.LIB_SUFFIX)


def test_dll_search_dirs_env_then_gcc_dir():
    sep = os.pathsep
    env = {"REALRUN_DLL_PATH": sep.join(["d1", "", "d2", "d1"])}
    gcc = os.path.join(os.path.abspath("mingw"), "bin", "gcc")
    dirs = _native.dll_search_dirs(env=env, which=lambda name: gcc)
    assert dirs == ["d1", "d2", os.path.dirname(gcc)]
    assert _native.dll_search_dirs(env={}, which=lambda name: None) == []
