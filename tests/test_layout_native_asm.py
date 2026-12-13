# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Linux regression gate for unsafe MinGW AVX fixed-stack moves.

MinGW の危険な AVX 固定 stack move に対する Linux regression gate。
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "check_layout_native_asm_t", ROOT / "tools" / "check_layout_native_asm.py")
ASM = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ASM)
CROSS_COMPILER = shutil.which(ASM.CROSS_COMPILER)
pytestmark = pytest.mark.skipif(
    CROSS_COMPILER is None,
    reason="requires x86_64-w64-mingw32-gcc; install gcc-mingw-w64-x86-64")


def test_fixed_source_has_no_unsafe_mingw_fixed_stack_moves() -> None:
    """Compile every native C file and require meaningful, clean assembly coverage.

    全 native C file を compile し、意味のある assembly coverage と安全性を要求する。
    """
    report = ASM.check(CROSS_COMPILER)
    assert report["source_files"] >= ASM.MIN_SOURCE_FILES
    assert report["functions"] >= ASM.MIN_FUNCTIONS
    assert report["findings"] == []


def test_gate_is_red_for_the_pre_fix_layout_source(tmp_path: Path) -> None:
    """The 19f094bbdc source is the negative control: this gate must find its unsafe moves.

    19f094bbdc source は負の対照で、この gate は危険な move を見つけなければならない。
    """
    historic_root = tmp_path / "before"
    historic_csrc = historic_root / "realrun" / "csrc"
    historic_csrc.mkdir(parents=True)
    names = ("realrun_fast.c", "rr_layouts.c", "rr_layout_kern.h")
    for name in names:
        completed = subprocess.run(["git", "show", "19f094bbdc:realrun/csrc/" + name],
                                   cwd=ROOT, text=True, capture_output=True, check=False)
        if completed.returncode != 0:
            pytest.skip("the pre-fix negative control is unavailable in this shallow checkout")
        (historic_csrc / name).write_text(completed.stdout, encoding="utf-8")
    report = ASM.check(CROSS_COMPILER, ASM.native_sources(historic_root))
    assert report["source_files"] >= ASM.MIN_SOURCE_FILES
    assert report["functions"] >= ASM.MIN_FUNCTIONS
    assert report["findings"], "the pre-fix source must make this assembly gate red"
