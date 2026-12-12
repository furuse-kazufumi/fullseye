#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Build the optional native layer of ``realrun`` from ``realrun/csrc/realrun_fast.c``.

    python3 tools/build_realrun_native.py            # portable build (any x86-64 / arm64)
    python3 tools/build_realrun_native.py --native   # tuned for this CPU (-march=native)
    python3 tools/build_realrun_native.py --no-openmp --out some/dir/librealrun_fast.so

Output: ``build/realrun_native/librealrun_fast.so`` (git-ignored; binaries are never
committed).  ``realrun`` loads it on first use and checks it against the numpy reference;
``$REALRUN_NATIVE_LIB`` points the loader to another file.

Portable vs ``--native``: the portable build uses only baseline instructions (SSE2 on
x86-64).  ``--native`` lets the compiler use the CPU's vector extensions (AVX2 /
AVX-512BW), which the source uses explicitly for byte <-> bit packing and the 16-bit
distance compare.  The library built with ``--native`` may not run on another CPU.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "realrun", "csrc", "realrun_fast.c")
OUT = os.path.join(ROOT, "build", "realrun_native", "librealrun_fast.so")
LAYOUT_SRC = os.path.join(ROOT, "realrun", "csrc", "rr_layouts.c")
LAYOUT_LIB = "librr_layouts.so"

BASE_FLAGS = ["-O3", "-std=c99", "-Wall", "-Wextra", "-shared", "-fPIC"]


def flags(native: bool, openmp: bool):
    f = list(BASE_FLAGS)
    if native:
        f.append("-march=native")
    if openmp:
        f.append("-fopenmp")
    return f


def build(out=OUT, native=False, openmp=True, cc=None, verbose=True, src=SRC):
    """Compile the library; returns the output path.  Raises ``RuntimeError`` on failure."""
    cc = cc or os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise RuntimeError("no C compiler found (set CC)")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    cmd = [cc] + flags(native, openmp) + ["-o", out, src, "-lm"]
    if verbose:
        print(" ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 and openmp:
        # compilers without OpenMP: build single-threaded
        if verbose:
            print("OpenMP build failed, retrying without OpenMP:\n" + r.stderr.strip())
        return build(out, native, False, cc, verbose, src)
    if r.returncode != 0:
        raise RuntimeError("compile failed:\n" + r.stderr)
    if r.stderr.strip() and verbose:
        print(r.stderr.strip())
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--native", action="store_true",
                    help="tune for this CPU (-march=native); not portable")
    ap.add_argument("--no-openmp", action="store_true", help="single-threaded build")
    ap.add_argument("--out", default=OUT, help="output path (default: %(default)s)")
    ap.add_argument("--cc", default=None, help="C compiler (default: $CC, gcc or cc)")
    ap.add_argument("--layouts", action="store_true",
                    help="also build the layout comparison library (librr_layouts.so, next "
                         "to the main one; used by the benchmark's layout_lab adapter)")
    ap.add_argument("--check", action="store_true",
                    help="load the result and run the self-check against numpy")
    a = ap.parse_args(argv)
    out = build(a.out, a.native, not a.no_openmp, a.cc)
    print("built", os.path.relpath(out, ROOT))
    if a.layouts:
        lo = build(os.path.join(os.path.dirname(os.path.abspath(out)), LAYOUT_LIB), a.native,
                   not a.no_openmp, a.cc, src=LAYOUT_SRC)
        print("built", os.path.relpath(lo, ROOT))
    if a.check:
        os.environ["REALRUN_NATIVE_LIB"] = os.path.abspath(out)
        sys.path.insert(0, ROOT)
        from realrun import _native
        _native.reset()
        st = _native.status()
        print("self-check:", st["reason"], "| threads", st.get("threads"),
              "| openmp", st.get("openmp"))
        if not st["ok"]:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
