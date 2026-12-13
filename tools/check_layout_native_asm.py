#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Fail when MinGW assembly for every native realrun C source spills an AVX register with
an unsafe fixed ``%rsp`` offset.

MinGW で全 realrun native C source を assembly にし、AVX register を危険な固定 ``%rsp``
offset へ spill したら失敗する。

Run this Linux CI gate after installing ``gcc-mingw-w64-x86-64``::

    python tools/check_layout_native_asm.py
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
NATIVE_SOURCE_DIR = ROOT / "realrun" / "csrc"
CROSS_COMPILER = "x86_64-w64-mingw32-gcc"
COMPILE_FLAGS = ("-O3", "-march=x86-64-v3", "-fopenmp", "-S")

# AVX/AVX-512 moves whose fixed-stack form must not rely on the Windows x64 ABI's
# 16-byte stack alignment.  ``vmovdqu64`` is included deliberately: retain it in the
# inspection set should a compiler use that spelling for an otherwise risky sequence.
# Windows x64 ABI が保証する stack alignment は 16 byte だけなので、固定 stack 上の
# AVX/AVX-512 move はこの集合に残してはならない。compiler が危険な列にその表記を使う
# 場合に備え、``vmovdqu64`` も意図的に検査集合へ入れる。
STACK_MOVE_OPCODES = ("vmovaps", "vmovapd", "vmovdqa", "vmovdqa32", "vmovdqa64",
                      "vmovdqu64")
_OPCODE = re.compile(r"^\s*(%s)\b(?P<operands>.*)$" % "|".join(STACK_MOVE_OPCODES), re.I)
_VECTOR_REGISTER = re.compile(r"%(?:ymm|zmm)\d+\b", re.I)
_RSP_OFFSET = re.compile(r"(?:[-+](?:0x[0-9a-f]+|\d+)|(?:0x[0-9a-f]+|\d+))?\(%rsp\)", re.I)
_FUNCTION = re.compile(r"^\s*\.seh_proc\s+(?P<name>\S+)")

# Both translation units and a substantial number of emitted functions must be present.
# This prevents a broken source discovery or an empty compiler result from passing vacuously.
# source discovery や compiler 出力が空になっても通らないよう、両方の翻訳単位と十分な
# function 数を必ず要求する。
MIN_SOURCE_FILES = 2
MIN_FUNCTIONS = 100


class AssemblyCheckError(RuntimeError):
    """The cross compilation or its assembly inspection could not be completed.

    cross compilation または assembly inspection を完了できなかった。
    """


def native_sources(root: Path = ROOT) -> tuple[Path, ...]:
    """Every native C translation unit, in stable path order.

    全 native C translation unit を path 順で返す。
    """
    return tuple(sorted((root / "realrun" / "csrc").glob("*.c")))


def _compile(cc: str, source: Path, assembly: Path) -> None:
    command = [cc, *COMPILE_FLAGS, "-o", str(assembly), str(source)]
    completed = subprocess.run(command, cwd=source.parent, text=True, capture_output=True,
                               check=False)
    if completed.returncode != 0 or not assembly.is_file():
        output = "\n".join(x for x in (completed.stdout.strip(), completed.stderr.strip()) if x)
        raise AssemblyCheckError("cross compilation failed for %s (exit status %d):\n%s"
                                 % (source, completed.returncode, output))


def scan_assembly(assembly: Path) -> tuple[list[dict[str, object]], int]:
    """Return unsafe fixed-stack vector moves and the number of inspected functions.

    危険な固定 stack vector move と inspection した function 数を返す。
    """
    findings: list[dict[str, object]] = []
    functions = 0
    function = "<outside a function>"
    for number, line in enumerate(assembly.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        match = _FUNCTION.match(line)
        if match:
            function = match.group("name")
            functions += 1
        instruction = _OPCODE.match(line)
        if instruction and _VECTOR_REGISTER.search(line) and _RSP_OFFSET.search(line):
            findings.append({"assembly": str(assembly), "function": function, "line": number,
                             "instruction": line.strip()})
    return findings, functions


def inspect_sources(cc: str, sources: tuple[Path, ...], workdir: Path) -> dict[str, object]:
    """Compile and inspect every supplied native source; reject empty or partial coverage.

    与えた全 native source を compile して inspection し、空または部分的な coverage を拒む。
    """
    if len(sources) < MIN_SOURCE_FILES:
        raise AssemblyCheckError("expected at least %d native C sources, found %d"
                                 % (MIN_SOURCE_FILES, len(sources)))
    workdir.mkdir(parents=True, exist_ok=True)
    all_findings: list[dict[str, object]] = []
    compiled = []
    functions = 0
    for ordinal, source in enumerate(sources):
        assembly = workdir / ("%02d_%s.s" % (ordinal, source.stem))
        _compile(cc, source, assembly)
        findings, function_count = scan_assembly(assembly)
        all_findings.extend(findings)
        functions += function_count
        compiled.append({"source": str(source), "assembly": str(assembly),
                         "functions": function_count})
    if functions < MIN_FUNCTIONS:
        raise AssemblyCheckError("inspected only %d functions across %d native C sources; expected at least %d"
                                 % (functions, len(compiled), MIN_FUNCTIONS))
    return {"compiler": cc, "source_files": len(compiled), "functions": functions,
            "compiled": compiled, "findings": all_findings}


def check(cc: str, sources: tuple[Path, ...] | None = None) -> dict[str, object]:
    """Inspect the native source set in a temporary directory and return its measured report.

    temporary directory で native source set を inspection し、実測 report を返す。
    """
    sources = native_sources() if sources is None else sources
    with tempfile.TemporaryDirectory(prefix="fullseye-layout-asm-") as raw_workdir:
        return inspect_sources(cc, sources, Path(raw_workdir))


def main(argv: list[str] | None = None) -> int:
    """Run the static gate and print a machine-readable report on demand.

    static gate を実行し、必要なら機械可読 report を表示する。
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cc", default=shutil.which(CROSS_COMPILER),
                        help="MinGW cross compiler (default: %(default)s)")
    parser.add_argument("--json", action="store_true", help="print the inspection report as JSON")
    args = parser.parse_args(argv)
    if not args.cc:
        print("MinGW cross compiler %s was not found; install gcc-mingw-w64-x86-64."
              % CROSS_COMPILER, file=sys.stderr)
        return 2
    try:
        report = check(args.cc)
    except AssemblyCheckError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("inspected %d native C sources and %d functions; unsafe fixed-stack moves: %d"
              % (report["source_files"], report["functions"], len(report["findings"])))
    if report["findings"]:
        for finding in report["findings"]:
            print("%(assembly)s:%(line)s:%(function)s: %(instruction)s" % finding, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
