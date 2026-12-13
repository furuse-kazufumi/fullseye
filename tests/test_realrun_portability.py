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


# ------------------------------------------------------------------ build script ---
import importlib.util  # noqa: E402
import shutil  # noqa: E402
import stat  # noqa: E402
import sys  # noqa: E402

import pytest  # noqa: E402

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tool(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_ROOT, *path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


B = _tool("build_realrun_native_t", ("tools", "build_realrun_native.py"))


def test_compiler_kind():
    assert B.compiler_kind("gcc") == "gnu"
    assert B.compiler_kind("/usr/bin/x86_64-w64-mingw32-gcc") == "gnu"
    assert B.compiler_kind("C:\\BuildTools\\bin\\cl.exe") == "msvc"
    assert B.compiler_kind("clang-cl") == "msvc"
    assert B.compiler_kind("clang") == "gnu"


def test_command_lines():
    lin = B.command("gcc", "a.c", "o.so", openmp=True, windows=False)
    assert "-fopenmp" in lin and "-fPIC" in lin and lin[-3:] == ["o.so", "a.c", "-lm"]
    win = B.command("gcc", "a.c", "o.dll", openmp=True, windows=True)
    assert "-fPIC" not in win and "-static-libgcc" in win and "-static" not in win
    assert "-static" in B.command("gcc", "a.c", "o.dll", windows=True, static_runtime=True)
    noomp = B.command("gcc", "a.c", "o.so", openmp=False, windows=False,
                      defines=["RR_FORCE_PORTABLE_ALLOC"])
    assert "-fopenmp" not in noomp and "-Wno-unknown-pragmas" in noomp
    assert "-DRR_FORCE_PORTABLE_ALLOC" in noomp
    msvc = B.command("cl", "a.c", "o.dll", native=True, openmp=True, windows=True)
    assert "/LD" in msvc and "/openmp" in msvc and "/arch:AVX2" in msvc
    assert msvc[-1] == "/Fe:o.dll"


def test_find_compiler_order():
    which = {"cc": "/bin/cc", "cl": "C:/cl.exe"}.get
    assert B.find_compiler("mycc", env={}, which=which) == "mycc"
    assert B.find_compiler(None, env={"CC": "envcc"}, which=which) == "envcc"
    assert B.find_compiler(None, env={}, which=which, windows=False) == "/bin/cc"
    assert B.find_compiler(None, env={}, which={"cl": "C:/cl.exe"}.get,
                           windows=True) == "C:/cl.exe"
    with pytest.raises(B.BuildError):
        B.find_compiler(None, env={}, which=lambda n: None, windows=False)


_GCC = shutil.which("gcc")
needs_gcc = pytest.mark.skipif(_GCC is None or os.name == "nt", reason="needs gcc (POSIX)")


def _fake_cc(tmp_path, reject):
    """A compiler wrapper that fails on any argument in ``reject`` and runs gcc otherwise."""
    p = tmp_path / "fakecc"
    p.write_text("#!/bin/sh\nfor a in \"$@\"; do case \"$a\" in %s) echo \"fakecc: "
                 "unsupported option $a\" >&2; exit 1;; esac; done\nexec %s \"$@\"\n"
                 % ("|".join(reject), _GCC))
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p)


@needs_gcc
def test_build_without_openmp_support_falls_back(tmp_path, capsys):
    src = tmp_path / "ok.c"
    src.write_text("int f(void)\n{\n\treturn 1;\n}\n")
    out = B.build(str(tmp_path / "libok.so"), cc=_fake_cc(tmp_path, ["-fopenmp"]),
                  src=str(src), windows=False)
    assert os.path.isfile(out)
    msg = capsys.readouterr().out
    assert "OpenMP is not available" in msg and "unsupported option -fopenmp" in msg


@needs_gcc
def test_build_reports_real_compile_errors(tmp_path, capsys):
    src = tmp_path / "bad.c"
    src.write_text("int f(void)\n{\n\treturn undeclared_name;\n}\n")
    with pytest.raises(B.BuildError) as ei:
        B.build(str(tmp_path / "libbad.so"), cc=_GCC, src=str(src), windows=False)
    assert "undeclared_name" in str(ei.value)
    assert "-fopenmp" in str(ei.value)          # the OpenMP build was the one that failed
    assert "OpenMP is not available" not in capsys.readouterr().out


@needs_gcc
def test_main_exit_status_on_compile_error(tmp_path, monkeypatch, capsys):
    src = tmp_path / "bad.c"
    src.write_text("this is not C\n")
    monkeypatch.setattr(B, "SRC", str(src))
    monkeypatch.setattr(sys, "argv", ["x"])
    real_build = B.build

    def build(*a, **k):
        k["src"] = str(src)
        return real_build(*a, **k)

    monkeypatch.setattr(B, "build", build)
    assert B.main(["--out", str(tmp_path / "x.so"), "--cc", _GCC]) == 2
    assert "compile failed" in capsys.readouterr().err
