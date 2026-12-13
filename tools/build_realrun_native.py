#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Build the optional native layer of ``realrun`` from ``realrun/csrc/realrun_fast.c``.

    python3 tools/build_realrun_native.py            # portable build (any x86-64 / arm64)
    python3 tools/build_realrun_native.py --native   # tuned for this CPU (-march=native)
    python3 tools/build_realrun_native.py --no-openmp --out some/dir/librealrun_fast.so
    python  tools\\build_realrun_native.py --cc gcc   # Windows, MinGW-w64 (e.g. WinLibs)
    python  tools\\build_realrun_native.py --cc cl    # Windows, MSVC (Developer prompt)

Output: ``build/realrun_native/librealrun_fast.so`` (``.dll`` on Windows; git-ignored,
binaries are never committed).  ``realrun`` loads it on first use and checks it against the
numpy reference; ``$REALRUN_NATIVE_LIB`` points the loader to another file.

Compiler: ``--cc``, else ``$CC``, else ``gcc``, ``cc``, ``clang`` from ``PATH`` (and ``cl`` on
Windows).  ``cl`` / ``clang-cl`` get MSVC-style flags.

OpenMP: the script first compiles a tiny OpenMP program with the chosen compiler.  If that
fails, the compiler has no usable OpenMP and the library is built single-threaded (the
probe's error is shown).  If the probe works, a failure of the real build is a real compile
error: it is reported as such, with the compiler output, and nothing is retried.

MinGW-w64: the library links libgcc statically and the OpenMP runtime DLLs
(``libgomp-1.dll``, ``libwinpthread-1.dll``) are copied next to it, so it loads without the
MinGW ``bin`` directory on ``PATH``; ``--static-runtime`` links them into the DLL instead.

Portable vs ``--native``: the portable build uses baseline instructions (SSE2 on x86-64),
except that with gcc / clang on x86 the hot row kernels (distance passes, dense <-> runs,
bit rows) also get an AVX2 + popcnt copy, picked at run time when the CPU has AVX2
(``status()['simd']``; ``$REALRUN_NATIVE_SIMD=baseline`` forces the baseline copy).  MSVC
builds use the baseline copy.  ``--native`` lets the compiler use the CPU's vector
extensions everywhere (AVX2 / AVX-512BW).  The library built with ``--native`` may not run
on another CPU.

Test switches: ``-D RR_FORCE_PORTABLE_ALLOC -D RR_NO_BUILTINS`` build the allocation and
bit-count code that Windows uses (testable on Linux); ``--cflags`` adds compiler flags
(e.g. sanitizers).
"""
from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOWS = os.name == "nt"
LIB_SUFFIX = ".dll" if WINDOWS else ".so"
SRC = os.path.join(ROOT, "realrun", "csrc", "realrun_fast.c")
OUT = os.path.join(ROOT, "build", "realrun_native", "librealrun_fast" + LIB_SUFFIX)
LAYOUT_SRC = os.path.join(ROOT, "realrun", "csrc", "rr_layouts.c")
LAYOUT_LIB = "librr_layouts" + LIB_SUFFIX

#: MinGW OpenMP runtime DLLs copied next to the library (when not linked statically)
MINGW_RUNTIME_DLLS = ("libgomp-1.dll", "libwinpthread-1.dll")

# The second function has the loop shape of the library: a 64-bit loop variable declared
# before ``#pragma omp ... for`` (MSVC's OpenMP 2.0 rejects a declaration in the for-init,
# C3015) and the clauses the library uses.  A compiler that fails here would fail there.
OPENMP_PROBE = r"""
#include <stdint.h>
#include <omp.h>
int rr_probe(void)
{
	int n = 0;
#pragma omp parallel reduction(+:n)
	n += 1;
	return n + omp_get_max_threads();
}
int64_t rr_probe_loop(int64_t m, int nt)
{
	int64_t i, n = 0;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt) reduction(+:n)
	for (i = 0; i < m; i++)
		n += i;
	return n;
}
"""


class BuildError(RuntimeError):
    """A compile or link step failed; ``str()`` holds the command and the compiler output."""


def compiler_kind(cc: str) -> str:
    """``'msvc'`` for ``cl`` / ``clang-cl`` (MSVC-style flags), else ``'gnu'``."""
    base = os.path.basename(cc.replace("\\", "/")).lower()
    if base.endswith(".exe"):
        base = base[:-4]
    return "msvc" if base in ("cl", "clang-cl") else "gnu"


def find_compiler(cc=None, env=None, which=shutil.which, windows=WINDOWS):
    env = os.environ if env is None else env
    if cc:
        return cc
    if env.get("CC"):
        return env["CC"]
    names = ["gcc", "cc", "clang"] + (["cl"] if windows else [])
    for name in names:
        path = which(name)
        if path:
            return path
    raise BuildError("no C compiler found (install gcc, e.g. MinGW-w64 / WinLibs on Windows, "
                     "or pass --cc / set CC)")


def command(cc, src, out, native=False, openmp=True, defines=(), cflags=(), windows=WINDOWS,
            static_runtime=False):
    """Compiler command line (list) for one shared library."""
    kind = compiler_kind(cc)
    defs = list(defines)
    if kind == "msvc":
        cmd = [cc, "/nologo", "/O2", "/W3", "/LD", "/D_CRT_SECURE_NO_WARNINGS"]
        if native:
            cmd.append("/arch:AVX2")
        if openmp:
            cmd.append("/openmp")
        else:
            cmd.append("/wd4068")          # unknown pragma
        cmd += ["/D" + d for d in defs] + list(cflags)
        return cmd + [src, "/Fe:" + out]
    cmd = [cc, "-O3", "-std=c99", "-Wall", "-Wextra", "-shared"]
    if not windows:
        cmd.append("-fPIC")
    if native:
        cmd.append("-march=native")
    if openmp:
        cmd.append("-fopenmp")
    else:
        # the thread counts only feed OpenMP clauses: quiet the warnings they cause
        cmd += ["-Wno-unknown-pragmas", "-Wno-unused-variable", "-Wno-unused-parameter",
                "-Wno-unused-but-set-variable"]
    if windows:
        cmd.append("-static" if static_runtime else "-static-libgcc")
    cmd += ["-D" + d for d in defs] + list(cflags)
    return cmd + ["-o", out, src, "-lm"]


def _run(cmd, cwd=None):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    except OSError as exc:
        raise BuildError("cannot run %s: %s" % (cmd[0], exc)) from exc


def _output(r):
    return "\n".join(x for x in (r.stdout.strip(), r.stderr.strip()) if x)


def probe_openmp(cc, cflags=(), windows=WINDOWS):
    """``(True, '')`` when ``cc`` builds a small OpenMP shared library, else
    ``(False, compiler output)``."""
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "omp_probe.c")
        with open(src, "w") as fh:
            fh.write(OPENMP_PROBE)
        out = os.path.join(tmp, "omp_probe" + (".dll" if windows else ".so"))
        r = _run(command(cc, src, out, openmp=True, cflags=cflags, windows=windows),
                 cwd=tmp)
        if r.returncode == 0 and os.path.isfile(out):
            return True, ""
        return False, _output(r) or "exit status %d" % r.returncode


def copy_mingw_runtime(cc, out_dir, verbose=True):
    """Copy the MinGW OpenMP runtime DLLs next to the library (names the compiler knows)."""
    copied = []
    for name in MINGW_RUNTIME_DLLS:
        r = _run([cc, "-print-file-name=" + name])
        path = r.stdout.strip()
        if r.returncode != 0 or not path or not os.path.isabs(path) or not os.path.isfile(path):
            continue
        shutil.copy2(path, os.path.join(out_dir, name))
        copied.append(name)
    if verbose and copied:
        print("copied", ", ".join(copied), "to", out_dir)
    return copied


def build(out=OUT, native=False, openmp=True, cc=None, verbose=True, src=SRC, defines=(),
          cflags=(), static_runtime=False, windows=WINDOWS):
    """Compile the library; returns the output path.  Raises :class:`BuildError` (a
    ``RuntimeError``) when the compiler fails."""
    cc = find_compiler(cc, windows=windows)
    kind = compiler_kind(cc)
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if openmp:
        ok, err = probe_openmp(cc, cflags, windows=windows)
        if not ok:
            if verbose:
                print("OpenMP is not available with %s; building single-threaded.\n"
                      "OpenMP probe output:\n%s" % (cc, err))
            openmp = False
    cmd = command(cc, src, out, native, openmp, defines, cflags, windows, static_runtime)
    if verbose:
        print(" ".join(shlex.quote(c) for c in cmd))
    with tempfile.TemporaryDirectory() as tmp:
        # MSVC writes .obj / .lib / .exp into the working directory
        r = _run(cmd, cwd=tmp if kind == "msvc" else None)
    if r.returncode != 0:
        raise BuildError("compile failed (%s, exit status %d):\n%s\n%s"
                         % (os.path.basename(cc), r.returncode, " ".join(cmd), _output(r)))
    if verbose and r.stderr.strip():
        print(r.stderr.strip())
    if windows and kind == "gnu" and openmp and not static_runtime:
        copy_mingw_runtime(cc, os.path.dirname(out), verbose)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--native", action="store_true",
                    help="tune for this CPU (-march=native, /arch:AVX2); not portable")
    ap.add_argument("--no-openmp", action="store_true", help="single-threaded build")
    ap.add_argument("--out", default=OUT, help="output path (default: %(default)s)")
    ap.add_argument("--cc", default=None,
                    help="C compiler (default: $CC, else gcc, cc, clang%s from PATH)"
                    % (", cl" if WINDOWS else ""))
    ap.add_argument("-D", "--define", action="append", default=[], metavar="MACRO[=V]",
                    help="preprocessor definition (repeatable), e.g. RR_FORCE_PORTABLE_ALLOC")
    ap.add_argument("--cflags", default="",
                    help="extra compiler flags, one string (e.g. '-fsanitize=address')")
    ap.add_argument("--static-runtime", action="store_true",
                    help="MinGW: link libgomp / winpthread into the DLL (default: copy their "
                         "DLLs next to it)")
    ap.add_argument("--layouts", action="store_true",
                    help="also build the layout comparison library (%s, next to the main "
                         "one; used by the benchmark's layout_lab adapter)" % LAYOUT_LIB)
    ap.add_argument("--check", action="store_true",
                    help="load the result and run the self-check against numpy")
    a = ap.parse_args(argv)
    cflags = shlex.split(a.cflags, posix=not WINDOWS)
    try:
        out = build(a.out, a.native, not a.no_openmp, a.cc, defines=a.define, cflags=cflags,
                    static_runtime=a.static_runtime)
        print("built", out)
        if a.layouts:
            lo = build(os.path.join(os.path.dirname(out), LAYOUT_LIB), a.native,
                       not a.no_openmp, a.cc, src=LAYOUT_SRC, defines=a.define, cflags=cflags,
                       static_runtime=a.static_runtime)
            print("built", lo)
    except BuildError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if a.check:
        os.environ["REALRUN_NATIVE_LIB"] = out
        sys.path.insert(0, ROOT)
        from realrun import _native
        _native.reset()
        st = _native.status()
        print("self-check:", st["reason"], "| threads", st.get("threads"),
              "| openmp", st.get("openmp"), "| simd", st.get("simd"))
        if not st["ok"]:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
