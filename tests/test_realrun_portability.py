# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Portability of the native layer and its tools: library naming and the DLL search path
of the loader (Windows), the build script's command lines and error classification, the
benchmark's adapter specs and machine description, and the baseline / AVX2 copies of the
row kernels (same results)."""
import os
from types import SimpleNamespace

import numpy as np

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


def test_command_lines_keep_floating_point_uncontracted():
    # the C and numpy engines must agree bit for bit (no FMA contraction)
    assert "-ffp-contract=off" in B.command("gcc", "a.c", "o.so", windows=False)
    assert "-ffp-contract=off" in B.command("gcc", "a.c", "o.dll", windows=True)
    assert "/fp:precise" in B.command("cl", "a.c", "o.dll", windows=True)


def test_mingw_gcc_identity_rejects_clang_and_non_mingw_targets():
    """The assembler workaround is limited to GNU GCC targeting MinGW.

    assembler workaround は MinGW 向け GNU GCC だけに限る。
    """
    def run_gcc(cmd):
        text = "x86_64-w64-mingw32-gcc (GCC) 15.1.0" if cmd[-1] == "--version" else "x86_64-w64-mingw32"
        return SimpleNamespace(returncode=0, stdout=text, stderr="")

    def run_clang(cmd):
        text = "clang version 20.0.0" if cmd[-1] == "--version" else "x86_64-w64-mingw32"
        return SimpleNamespace(returncode=0, stdout=text, stderr="")

    def run_linux(cmd):
        text = "gcc (GCC) 15.1.0" if cmd[-1] == "--version" else "x86_64-pc-linux-gnu"
        return SimpleNamespace(returncode=0, stdout=text, stderr="")

    assert B.is_mingw_gcc("x86_64-w64-mingw32-gcc", run=run_gcc)
    assert not B.is_mingw_gcc("clang", run=run_clang)
    assert not B.is_mingw_gcc("gcc", run=run_linux)


def test_mingw_unaligned_vector_move_is_probed_before_the_real_build(monkeypatch, tmp_path, capsys):
    """Supported MinGW receives the workaround; every other build mode is untouched.

    対応する MinGW だけが workaround を受け、他の build mode は変えない。
    """
    calls = []
    real_command = B.command

    def command(*args, **kwargs):
        calls.append(tuple(args[6]))
        return real_command(*args, **kwargs)

    monkeypatch.setattr(B, "command", command)
    monkeypatch.setattr(B, "_run", lambda *args, **kwargs:
                        SimpleNamespace(returncode=0, stdout="", stderr=""))
    monkeypatch.setattr(B, "is_mingw_gcc", lambda cc: cc == "mingw-gcc")

    probed = []

    def probe(cc, cflags, windows):
        probed.append((cc, tuple(cflags), windows))
        return cc != "old-mingw-gcc", "GNU as: unknown option"

    monkeypatch.setattr(B, "probe_mingw_unaligned_vector_move", probe)
    src = tmp_path / "ok.c"
    src.write_text("int f(void) { return 1; }\n")

    B.build(str(tmp_path / "mingw.dll"), cc="mingw-gcc", src=str(src), openmp=False,
            windows=True, verbose=False, cflags=("-DTEST=1",))
    assert calls[-1] == ("-DTEST=1", B.MINGW_UNALIGNED_VECTOR_MOVE)
    assert probed[-1] == ("mingw-gcc", ("-DTEST=1",), True)

    monkeypatch.setattr(B, "is_mingw_gcc", lambda cc: cc == "old-mingw-gcc")
    B.build(str(tmp_path / "old.dll"), cc="old-mingw-gcc", src=str(src), openmp=False,
            windows=True, cflags=("-DTEST=1",))
    assert calls[-1] == ("-DTEST=1",)
    assert "does not support" in capsys.readouterr().out

    B.build(str(tmp_path / "linux.so"), cc="gcc", src=str(src), openmp=False,
            windows=False, verbose=False)
    B.build(str(tmp_path / "clang.dll"), cc="clang", src=str(src), openmp=False,
            windows=True, verbose=False)
    assert calls[-2:] == [(), ()]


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
needs_gcc = pytest.mark.skipif(_GCC is None, reason="needs gcc on PATH")


def _fake_cc(tmp_path, reject):
    """A compiler wrapper that fails on any argument in ``reject`` and runs gcc otherwise.
    The logic is a Python script, started by ``/bin/sh`` on POSIX and by a ``.cmd`` file on
    Windows, so the test runs on both."""
    script = tmp_path / "fakecc.py"
    script.write_text(
        "import subprocess, sys\n"
        "for a in sys.argv[1:]:\n"
        "    if a in %r:\n"
        "        sys.stderr.write('fakecc: unsupported option %%s\\n' %% a)\n"
        "        sys.exit(1)\n"
        "sys.exit(subprocess.call([%r] + sys.argv[1:]))\n" % (list(reject), _GCC))
    if os.name == "nt":
        p = tmp_path / "fakecc.cmd"
        p.write_text('@"%s" "%s" %%*\r\n' % (sys.executable, script))
    else:
        p = tmp_path / "fakecc"
        p.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, script))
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
    assert "no usable OpenMP" in msg and "unsupported option -fopenmp" in msg


def test_openmp_check_names_the_reason():
    calls = []

    def probe(flags_ok, omp_ok):
        def run(cc, cflags, windows=False):
            calls.append(tuple(cflags))
            if not omp_ok:
                return False, "no omp.h"
            if cflags and not flags_ok:
                return False, "bad flag"
            return True, ""
        return run

    assert B.openmp_check("gcc", ("-O1",), probe=probe(True, True)) == (True, "")
    ok, msg = B.openmp_check("/usr/bin/gcc", ("-fbad", "-x y"), probe=probe(False, True))
    assert not ok and "--cflags -fbad '-x y'" in msg and "the flags are the cause" in msg
    assert "bad flag" in msg and "no usable OpenMP" not in msg
    ok, msg = B.openmp_check("gcc", ("-O1",), probe=probe(True, False))
    assert not ok and "no usable OpenMP" in msg and "also without --cflags" in msg
    calls.clear()
    ok, msg = B.openmp_check("cl", (), probe=probe(True, False))
    assert not ok and "with cl: this compiler has no usable OpenMP" in msg
    assert "also without" not in msg and calls == [()]      # no second probe without flags


@needs_gcc
def test_build_reports_real_compile_errors(tmp_path, capsys):
    src = tmp_path / "bad.c"
    src.write_text("int f(void)\n{\n\treturn undeclared_name;\n}\n")
    with pytest.raises(B.BuildError) as ei:
        B.build(str(tmp_path / "libbad.so"), cc=_GCC, src=str(src), windows=False)
    assert "undeclared_name" in str(ei.value)
    assert "-fopenmp" in str(ei.value)          # the OpenMP build was the one that failed
    assert "OpenMP probe failed" not in capsys.readouterr().out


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


def _make_pe(path, imports, pe32=False):
    """A minimal PE image whose import directory names ``imports`` (enough for
    :func:`pe_imports`; it does not run)."""
    import struct
    sec_rva, sec_raw = 0x1000, 0x200
    desc = b""
    names = b""
    base = 20 * (len(imports) + 1)
    for n in imports:
        desc += struct.pack("<5I", 0, 0, 0, sec_rva + base + len(names), 0)
        names += n.encode("ascii") + b"\0"
    body = desc + b"\0" * 20 + names
    opt_size = (96 if pe32 else 112) + 16 * 8
    hdr = bytearray(sec_raw)
    hdr[0:2] = b"MZ"
    struct.pack_into("<I", hdr, 0x3C, 0x40)
    hdr[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", hdr, 0x44, 0x8664, 1, 0, 0, 0, opt_size, 0x2022)
    opt = 0x58
    struct.pack_into("<H", hdr, opt, 0x10B if pe32 else 0x20B)
    ndir_off = opt + (92 if pe32 else 108)
    struct.pack_into("<I", hdr, ndir_off, 16)
    struct.pack_into("<II", hdr, ndir_off + 4 + 8, sec_rva, len(body))
    sec = opt + opt_size
    hdr[sec:sec + 8] = b".idata\0\0"
    struct.pack_into("<IIII", hdr, sec + 8, len(body), sec_rva, len(body), sec_raw)
    with open(path, "wb") as fh:
        fh.write(bytes(hdr) + body)


def test_pe_imports_reads_the_import_table(tmp_path):
    for pe32 in (False, True):
        f = tmp_path / ("a32.dll" if pe32 else "a64.dll")
        _make_pe(str(f), ["libgomp-1.dll", "KERNEL32.dll", "msvcrt.dll"], pe32=pe32)
        assert B.pe_imports(str(f)) == ["libgomp-1.dll", "KERNEL32.dll", "msvcrt.dll"]
    junk = tmp_path / "junk.so"
    junk.write_bytes(b"\x7fELF" + b"\0" * 100)
    assert B.pe_imports(str(junk)) == []


def test_copy_runtime_dlls_follows_dependencies(tmp_path):
    rt = tmp_path / "mingw" / "bin"
    rt.mkdir(parents=True)
    _make_pe(str(rt / "libgomp-1.dll"), ["libwinpthread-1.dll", "libgcc_s_seh-1.dll",
                                         "KERNEL32.dll"])
    _make_pe(str(rt / "libwinpthread-1.dll"), ["KERNEL32.dll"])
    _make_pe(str(rt / "libgcc_s_seh-1.dll"), ["libwinpthread-1.dll"])
    _make_pe(str(rt / "LIBDL.DLL"), ["KERNEL32.dll"])
    out = tmp_path / "out"
    out.mkdir()
    lib = out / "librealrun_fast.dll"
    _make_pe(str(lib), ["libgomp-1.dll", "libdl.dll", "libmissing-9.dll", "USER32.dll"])
    copied, missing = B.copy_runtime_dlls(str(lib), [str(tmp_path / "nowhere"), str(rt)])
    assert sorted(c.lower() for c in copied) == ["libdl.dll", "libgcc_s_seh-1.dll",
                                                 "libgomp-1.dll", "libwinpthread-1.dll"]
    assert missing == ["libmissing-9.dll"]          # system DLLs are not reported
    for c in copied:
        assert (out / c).is_file()


def test_compiler_output_decoding():
    msg = "エラー C3015: OpenMP 'for' ステートメントの初期化"
    assert B._decode(msg.encode("utf-8"), pages=[]) == msg
    assert B._decode(msg.encode("cp932"), pages=["cp932"]) == msg
    text = B._decode(msg.encode("cp932"), pages=["ascii"])    # nothing fits: still shown
    assert "C3015" in text and "\ufffd" in text
    assert B._decode(None) == "" and B._decode("x") == "x"


def test_openmp_probe_has_the_library_loop_shape():
    assert "int64_t i, n = 0;" in B.OPENMP_PROBE
    assert "schedule(dynamic, 1) num_threads(nt) reduction(+:n)" in B.OPENMP_PROBE
    assert "for (i = 0;" in B.OPENMP_PROBE


def test_no_declarations_in_openmp_for_init():
    """MSVC's OpenMP 2.0 rejects ``for (int64_t i = ...`` under ``#pragma omp ... for``
    (C3015): every such loop declares its variable before the pragma."""
    import re
    bad = []
    for name in ("realrun_fast.c", "rr_layout_kern.h", "rr_layouts.c"):
        path = os.path.join(_ROOT, "realrun", "csrc", name)
        if not os.path.isfile(path):
            continue
        with open(path) as fh:
            lines = fh.read().splitlines()
        for k, line in enumerate(lines):
            if not re.match(r"\s*#\s*pragma\s+omp\b.*\bfor\b", line):
                continue
            j = k
            while j < len(lines) and lines[j].rstrip().endswith("\\"):
                j += 1                  # a pragma continued over several lines
            j += 1
            nxt = lines[j].strip() if j < len(lines) else ""
            if re.match(r"for\s*\(\s*[A-Za-z_][\w\s\*]*\s+[A-Za-z_]\w*\s*=", nxt):
                bad.append("%s:%d" % (name, j + 1))
    assert not bad, "declaration in an OpenMP for-init: " + ", ".join(bad)


# ------------------------------------------------------------------- benchmark ---
_BENCH = os.path.join(_ROOT, "tools", "realrun_bench")


@pytest.fixture(scope="module")
def rrbench():
    sys.path.insert(0, _BENCH)
    try:
        yield _tool("rrbench_t", ("tools", "realrun_bench", "rrbench.py"))
    finally:
        sys.path.remove(_BENCH)


@pytest.mark.parametrize("spec, path, opts", [
    ("dense_numpy", "dense_numpy", {}),
    ("dense_numpy:", "dense_numpy", {}),
    ("fullseye:native=off", "fullseye", {"native": "off"}),
    ("fullseye:root=/src/fs,lib=/b/lib.so", "fullseye", {"root": "/src/fs", "lib": "/b/lib.so"}),
    ("/opt/bench/my_adapter.py:variant=simd,x=1", "/opt/bench/my_adapter.py",
     {"variant": "simd", "x": "1"}),
    ("rel/dir/a.py", "rel/dir/a.py", {}),
    ("C:\\bench\\my_adapter.py", "C:\\bench\\my_adapter.py", {}),
    ("C:\\bench\\my_adapter.py:variant=simd", "C:\\bench\\my_adapter.py", {"variant": "simd"}),
    ("C:/bench/my_adapter.py:variant=simd", "C:/bench/my_adapter.py", {"variant": "simd"}),
    ("fullseye:root=C:\\src\\fs,lib=D:\\b\\librealrun_fast.dll", "fullseye",
     {"root": "C:\\src\\fs", "lib": "D:\\b\\librealrun_fast.dll"}),
    ("\\\\server\\share\\a.py:k=v", "\\\\server\\share\\a.py", {"k": "v"}),
])
def test_impl_spec_parsing(rrbench, spec, path, opts):
    assert rrbench.parse_impl_spec(spec) == (path, opts)


def test_impl_spec_existing_file_wins(rrbench, tmp_path):
    p = tmp_path / "odd:name=x.py"
    try:
        p.write_text("")
    except OSError:                   # ':' is not allowed in Windows file names
        pytest.skip("file system rejects ':'")
    assert rrbench.parse_impl_spec(str(p)) == (str(p), {})


def test_impl_spec_rejects_option_without_value(rrbench):
    with pytest.raises(SystemExit):
        rrbench.parse_impl_spec("fullseye:native=off,oops")


def test_machine_info_fallbacks(rrbench, tmp_path):
    cpu, flags = rrbench._cpu_linux(str(tmp_path / "missing"))
    assert cpu is None and flags == set()
    f = tmp_path / "cpuinfo"
    f.write_text("processor\t: 0\nmodel name\t: Test CPU\nflags\t\t: fpu sse4_2 avx2\n"
                 "processor\t: 1\nmodel name\t: Other\n")
    assert rrbench._cpu_linux(str(f)) == ("Test CPU", {"fpu", "sse4_2", "avx2"})
    if os.name != "nt":
        cpu, flags = rrbench._cpu_windows(env={"PROCESSOR_IDENTIFIER": "Intel64 Family 6"})
        assert cpu == "Intel64 Family 6" and flags == set()
    info = rrbench.machine_info(system="Windows")
    assert info["cpu"] and info["usable_cores"] >= 1 and len(info["machine_id"]) == 12


def test_subprocess_adapter_command_split():
    sys.path.insert(0, _BENCH)
    try:
        ex = _tool("rrb_example_subprocess_t",
                   ("tools", "realrun_bench", "adapters", "example_subprocess.py"))
    finally:
        sys.path.remove(_BENCH)
    assert ex.split_command('C:\\Py\\python.exe "C:\\My Dir\\x.py" -v', windows=True) == \
        ["C:\\Py\\python.exe", "C:\\My Dir\\x.py", "-v"]
    assert ex.split_command("python3 /a/b.py 'x y'", windows=False) == \
        ["python3", "/a/b.py", "x y"]


# --------------------------------------------------- baseline vs AVX2 row kernels ---
def _dispatching():
    if not _native.available():
        return False
    return _native.status()["simd"].startswith("avx2 (runtime")


@pytest.mark.skipif(not _dispatching(), reason="needs a portable x86 build on an AVX2 CPU")
@pytest.mark.parametrize("W", [1, 63, 64, 65, 127, 200, 333])
def test_baseline_and_avx2_copies_agree(W):
    from realrun import morph as M, se as S
    from realrun.runset import RunSet

    rng = np.random.default_rng(W)
    masks = [rng.random((37, W)) < p for p in (0.1, 0.5, 0.9)]
    masks.append(np.zeros((5, W), bool))
    masks.append(np.ones((5, W), bool))
    alt = np.zeros((6, W), bool)        # > W / 3 runs per row: the boundary-bit painter
    alt[:, ::2] = True
    alt[1:3] ^= rng.random((2, W)) < 0.1
    masks.append(alt)
    v = rng.random((9, 11, W)) < 0.4
    masks.append(v)
    els = {2: [S.disc(3, exact=True), S.disc(7, exact=True), S.box((1, 2))],
           3: [S.sphere(3, 2, exact=True), S.box((1, 1, 1))]}
    results = {}
    try:
        for level in (0, 1):
            assert _native.set_simd(level) == level
            out = []
            for m in masks:
                mu8 = (m * rng.integers(1, 255, m.shape)).astype(np.uint8)  # any non-zero
                A = RunSet.from_dense(m)
                out.append((A.row_ptr.copy(), A.ustarts.copy(), A.uends.copy()))
                B = RunSet.from_dense(mu8)
                assert B.equals(A)
                out.append(A.to_dense().copy())
                for el in els[m.ndim]:
                    for engine in ("native-dist", "native-bits"):
                        if engine == "native-dist" and _native.sphere_r2(el) is None:
                            continue
                        for erode in (False, True):
                            got, _ = M._apply(A, el, erode, engine, "auto")
                            out.append(got.to_dense().copy())
            results[level] = out
    finally:
        _native.set_simd(-1)
    assert len(results[0]) == len(results[1])
    for a, b in zip(results[0], results[1]):
        if isinstance(a, tuple):
            for x, y in zip(a, b):
                np.testing.assert_array_equal(x, y)
        else:
            np.testing.assert_array_equal(a, b)


# ------------------------------------------------------------ dense conversions ---
def test_byte_masks_need_no_bool_copy():
    from realrun.runset import RunSet

    rng = np.random.default_rng(3)
    m = rng.random((40, 130)) < 0.4
    for dt, vals in ((np.uint8, (1, 7, 128, 255)), (np.int8, (1, -1, -128, 127))):
        raw = np.zeros(m.shape, dt)
        raw[m] = rng.choice(np.array(vals, dt), int(m.sum()))
        ref = RunSet.from_dense(m, native="off")
        assert RunSet.from_dense(raw, native="off").equals(ref)
        assert RunSet.from_dense(raw).equals(ref)
        assert RunSet.from_dense(raw[:, ::2]).equals(RunSet.from_dense(m[:, ::2]))


def test_dense_result_from_library_cache(monkeypatch):
    from realrun.runset import RunSet

    monkeypatch.setattr(_native, "EMPTY_FROM_CACHE_MIN", 1 << 18)   # the Windows threshold
    rng = np.random.default_rng(4)
    m = rng.random((64, 64, 80)) < 0.3          # 327680 bytes: above the cache threshold
    A = RunSet.from_dense(m)
    for _ in range(3):
        d = A.to_dense()
        assert d.dtype == bool and d.shape == m.shape and d.flags.c_contiguous
        assert d.flags.writeable
        np.testing.assert_array_equal(d, m)
        if _native.available():
            assert d.base is not None             # a block of the library's cache
        d[0, 0, 0] = not d[0, 0, 0]              # writable, independent of A
    np.testing.assert_array_equal(A.to_dense(), m)
    small = _native.empty_bool((3, 5))
    assert small.shape == (3, 5) and small.dtype == bool


def test_dense_breakdown_tool_runs(tmp_path):
    if not _native.available():
        pytest.skip("native layer unavailable")
    T = _tool("realrun_dense_breakdown_t", ("tools", "realrun_dense_breakdown.py"))
    out = tmp_path / "b.jsonl"
    assert T.main(["--input", "2d512_speckle50", "--repeat", "1", "--json", str(out)]) == 0
    import json
    lines = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert lines[0]["kind"] == "machine"
    row = lines[1]
    assert row["input"] == "2d512_speckle50" and row["rows"] == 512 and row["W"] == 512
    assert row["rows_empty"] + row["rows_memset"] + row["rows_bits"] == row["rows"]
    for k in ("total", "first_touch", "kernel_warm", "kernel_1t", "kernel_noruns"):
        assert row[k] >= 0
