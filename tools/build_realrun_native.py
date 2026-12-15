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

OpenMP: the script first compiles a tiny OpenMP program with the chosen compiler and the
``--cflags``.  If that fails, the library is built single-threaded and the probe's error is
shown, with the reason: when the probe also fails without the ``--cflags``, the compiler has
no usable OpenMP; when it builds without them, the ``--cflags`` are the cause.  If the probe works, a failure of the real build is a real compile
error: it is reported as such, with the compiler output, and nothing is retried.

MinGW-w64: the library links libgcc statically.  The script then reads the DLL names the
built library imports (its PE import table), and those of each DLL it finds, and copies every
one found in the compiler's runtime directories (its ``bin`` directory and the directories
``gcc -print-file-name`` gives, e.g. ``libgomp-1.dll``, ``libwinpthread-1.dll``,
``libgcc_s_seh-1.dll``, ``libdl.dll``) next to the library, so it loads without the MinGW
``bin`` directory on ``PATH``.  An imported ``lib*.dll`` found nowhere is reported on stderr;
other names are taken to be Windows system DLLs.  ``--static-runtime`` links the runtime into
the DLL instead.

Compiler output is decoded as UTF-8, else in the console / ANSI code page (e.g. cp932 for a
Japanese ``cl``), so the messages are shown whatever language the compiler speaks.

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
import struct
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

#: MinGW runtime DLLs whose directories are searched besides the compiler's own ``bin``
MINGW_RUNTIME_DLLS = ("libgomp-1.dll", "libwinpthread-1.dll", "libgcc_s_seh-1.dll")

# GNU as 2.38 added this switch.  It changes aligned vector moves into their unaligned
# equivalents, which avoids a Windows x64 stack-alignment fault in affected MinGW builds.
# GNU as 2.38 で加わった switch。整列 vector move を非整列版に替え、影響を受ける
# MinGW build で Windows x64 の stack alignment fault を避ける。
MINGW_UNALIGNED_VECTOR_MOVE = "-Wa,-muse-unaligned-vector-move"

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


# This deliberately has no vector code: the question is whether the assembler accepts the
# option, not whether a particular optimizer happened to vectorize the probe.
# 意図的に vector code を置かない。調べるのは optimizer の都合ではなく、assembler が
# option を受け付けるかどうかである。
MINGW_UNALIGNED_VECTOR_MOVE_PROBE = r"""
int rr_unaligned_vector_move_probe(int value)
{
	return value + 1;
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
        # no contraction into FMA: the C and numpy engines must agree bit for bit
        cmd = [cc, "/nologo", "/O2", "/fp:precise", "/W3", "/LD",
               "/D_CRT_SECURE_NO_WARNINGS"]
        if native:
            cmd.append("/arch:AVX2")
        if openmp:
            cmd.append("/openmp")
        else:
            cmd.append("/wd4068")          # unknown pragma
        cmd += ["/D" + d for d in defs] + list(cflags)
        return cmd + [src, "/Fe:" + out]
    cmd = [cc, "-O3", "-std=c99", "-ffp-contract=off", "-Wall", "-Wextra", "-shared"]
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


def _code_pages():
    """Encodings to try after UTF-8 for compiler output: the console (OEM) and ANSI code
    pages on Windows, then the locale's."""
    pages = []
    if WINDOWS:
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            pages += ["cp%d" % k32.GetConsoleOutputCP(), "cp%d" % k32.GetOEMCP(),
                      "cp%d" % k32.GetACP()]
        except Exception:          # pragma: no cover - no console / not Windows
            pass
    import locale
    pages.append(locale.getpreferredencoding(False))
    return [p for p in pages if p and p != "cp0"]


def _decode(data, pages=None):
    """Compiler output as text: strict UTF-8, else the first code page that decodes it
    (``cl`` writes in the console code page, e.g. cp932), else UTF-8 with U+FFFD for the
    bytes it cannot read -- never an exception, so the output is always shown."""
    if data is None:
        return ""
    if isinstance(data, str):
        return data
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    for enc in (_code_pages() if pages is None else pages):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def _run(cmd, cwd=None):
    try:
        r = subprocess.run(cmd, capture_output=True, cwd=cwd)
    except OSError as exc:
        raise BuildError("cannot run %s: %s" % (cmd[0], exc)) from exc
    r.stdout = _decode(r.stdout)
    r.stderr = _decode(r.stderr)
    return r


def _output(r):
    return "\n".join(x for x in (r.stdout.strip(), r.stderr.strip()) if x)


def is_mingw_gcc(cc, run=None):
    """True only for GNU GCC that targets MinGW; clang, MSVC, and other GNU-style drivers
    return False.

    MinGW 向けの GNU GCC だけで True。clang、MSVC、その他の GNU 風 driver は False にする。
    """
    if compiler_kind(cc) != "gnu":
        return False
    run = _run if run is None else run
    try:
        version = run([cc, "--version"])
        target = run([cc, "-dumpmachine"])
    except BuildError:
        return False
    identity = (version.stdout + "\n" + version.stderr).lower()
    machine = (target.stdout + "\n" + target.stderr).lower()
    return (version.returncode == 0 and target.returncode == 0 and "gcc" in identity
            and "clang" not in identity and "mingw" in machine)


def probe_mingw_unaligned_vector_move(cc, cflags=(), windows=WINDOWS):
    """``(True, '')`` when a tiny MinGW build accepts the unaligned-vector-move assembler
    switch; otherwise return the compiler output without changing the real build.

    小さな MinGW build が unaligned-vector-move assembler switch を受け付ければ
    ``(True, '')`` を返す。受け付けないときは実 build を変えず compiler output を返す。
    """
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "unaligned_vector_move_probe.c")
        with open(src, "w") as fh:
            fh.write(MINGW_UNALIGNED_VECTOR_MOVE_PROBE)
        out = os.path.join(tmp, "unaligned_vector_move_probe" + (".dll" if windows else ".so"))
        r = _run(command(cc, src, out, openmp=False,
                         cflags=tuple(cflags) + (MINGW_UNALIGNED_VECTOR_MOVE,), windows=windows),
                 cwd=tmp)
        if r.returncode == 0 and os.path.isfile(out):
            return True, ""
        return False, _output(r) or "exit status %d" % r.returncode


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


def openmp_check(cc, cflags=(), windows=WINDOWS, probe=None):
    """``(True, '')`` when the OpenMP probe builds with ``cc`` and ``cflags``, else
    ``(False, message)``: the message says whether the compiler has no usable OpenMP (the
    probe fails without ``cflags`` too) or the ``cflags`` broke the probe, then gives the
    probe's output."""
    probe = probe_openmp if probe is None else probe
    ok, err = probe(cc, cflags, windows=windows)
    if ok:
        return True, ""
    name = os.path.basename(cc)
    if cflags and probe(cc, (), windows=windows)[0]:
        head = ("OpenMP probe failed with %s and --cflags %s; it builds without those flags, "
                "so the flags are the cause; building single-threaded."
                % (name, " ".join(shlex.quote(c) for c in cflags)))
    else:
        head = ("OpenMP probe failed with %s%s: this compiler has no usable OpenMP; building "
                "single-threaded." % (name, " (also without --cflags)" if cflags else ""))
    return False, "%s\nOpenMP probe output:\n%s" % (head, err)


def pe_imports(path):
    """Names of the DLLs a PE file (``.dll`` / ``.exe``) imports, in table order; ``[]`` when
    the file is not a PE image.  Reads the import directory only (no delay-load table)."""
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) < 0x40 or data[:2] != b"MZ":
        return []
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if pe + 24 > len(data) or data[pe:pe + 4] != b"PE\0\0":
        return []
    nsec, = struct.unpack_from("<H", data, pe + 6)
    opt_size, = struct.unpack_from("<H", data, pe + 20)
    opt = pe + 24
    magic, = struct.unpack_from("<H", data, opt)
    if magic == 0x10B:             # PE32
        ndir_off, dir_off = opt + 92, opt + 96
    elif magic == 0x20B:           # PE32+
        ndir_off, dir_off = opt + 108, opt + 112
    else:
        return []
    ndir, = struct.unpack_from("<I", data, ndir_off)
    if ndir < 2:
        return []
    imp_rva, imp_size = struct.unpack_from("<II", data, dir_off + 8)
    if not imp_rva:
        return []
    sections = []
    sec = opt + opt_size
    for k in range(nsec):
        vsize, vaddr, rsize, raddr = struct.unpack_from("<IIII", data, sec + 40 * k + 8)
        sections.append((vaddr, max(vsize, rsize), raddr))

    def off(rva):
        for vaddr, size, raddr in sections:
            if vaddr <= rva < vaddr + size:
                return rva - vaddr + raddr
        raise ValueError("rva %#x outside every section" % rva)

    names = []
    try:
        d = off(imp_rva)
        while d + 20 <= len(data):
            name_rva = struct.unpack_from("<5I", data, d)[3]
            if not name_rva:
                break
            o = off(name_rva)
            end = data.index(b"\0", o)
            names.append(data[o:end].decode("ascii", "replace"))
            d += 20
    except (ValueError, struct.error):
        pass
    return names


def mingw_runtime_dirs(cc, which=shutil.which):
    """Directories that hold the MinGW runtime DLLs: the compiler's own directory, then those
    of the absolute paths ``cc -print-file-name=<dll>`` gives."""
    dirs = []
    path = cc if os.path.isabs(cc) else which(cc)
    if path:
        dirs.append(os.path.dirname(os.path.abspath(path)))
    for name in MINGW_RUNTIME_DLLS:
        try:
            r = _run([cc, "-print-file-name=" + name])
        except BuildError:
            break
        p = r.stdout.strip()
        if r.returncode == 0 and p and os.path.isabs(p) and os.path.isfile(p):
            dirs.append(os.path.dirname(p))
    out = []
    for d in dirs:
        if d not in out:
            out.append(d)
    return out


def _find_in(dirs, name):
    low = name.lower()
    for d in dirs:
        try:
            for f in os.listdir(d):
                if f.lower() == low:
                    return os.path.join(d, f)
        except OSError:
            continue
    return None


def copy_runtime_dlls(lib, dirs):
    """Copy the DLLs ``lib`` needs from ``dirs`` next to it, following the imports of every
    DLL copied.  Returns ``(copied, missing)``: the names copied, and the imported
    ``lib*.dll`` names found in none of ``dirs`` (other names are Windows system DLLs)."""
    out_dir = os.path.dirname(os.path.abspath(lib))
    copied, missing, seen = [], [], set()
    todo = [os.path.abspath(lib)]
    while todo:
        for name in pe_imports(todo.pop()):
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            src = _find_in(dirs, name)
            if src is None:
                if key.startswith("lib"):
                    missing.append(name)
                continue
            dst = os.path.join(out_dir, os.path.basename(src))
            if os.path.abspath(src) != os.path.abspath(dst):
                shutil.copy2(src, dst)
            copied.append(os.path.basename(src))
            todo.append(dst)
    return copied, missing


def copy_mingw_runtime(cc, lib, verbose=True):
    """Copy the MinGW runtime DLLs the built library ``lib`` imports next to it."""
    copied, missing = copy_runtime_dlls(lib, mingw_runtime_dirs(cc))
    if verbose and copied:
        print("copied", ", ".join(copied), "to", os.path.dirname(os.path.abspath(lib)))
    if missing:
        print("warning: %s imports %s, not found next to %s; the library may not load "
              "(rebuild with --static-runtime, or set REALRUN_DLL_PATH to the directory that "
              "holds them)" % (os.path.basename(lib), ", ".join(missing), cc),
              file=sys.stderr)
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
        ok, why = openmp_check(cc, cflags, windows=windows)
        if not ok:
            if verbose:
                print(why)
            openmp = False
    build_cflags = tuple(cflags)
    if windows and is_mingw_gcc(cc):
        ok, why = probe_mingw_unaligned_vector_move(cc, build_cflags, windows=windows)
        if ok:
            build_cflags += (MINGW_UNALIGNED_VECTOR_MOVE,)
        elif verbose:
            print("MinGW assembler does not support %s; building without the workaround.\n"
                  "Probe output:\n%s" % (MINGW_UNALIGNED_VECTOR_MOVE, why))
    cmd = command(cc, src, out, native, openmp, defines, build_cflags, windows, static_runtime)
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
        copy_mingw_runtime(cc, out, verbose)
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
                    help="MinGW: link the runtime (libgomp, winpthread, libgcc) into the DLL "
                         "(default: copy the runtime DLLs it imports next to it)")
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
