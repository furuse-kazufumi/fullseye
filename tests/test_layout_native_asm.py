# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Linux regression gate for unsafe MinGW AVX fixed-stack moves.

MinGW の危険な AVX 固定 stack move に対する Linux regression gate。
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import shutil

import pytest


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = ROOT / "tests" / "fixtures" / "layout_native_asm"
PRE_FIX_LAYOUT_HEADER = FIXTURE_DIR / "rr_layout_kern.h"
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


def test_gate_is_red_for_the_fixture_pre_fix_layout_source(tmp_path: Path) -> None:
    """The 19f094bbdc source is the negative control: this gate must find its unsafe moves.

    19f094bbdc source は負の対照で、この gate は危険な move を見つけなければならない。
    """
    fixture_root = tmp_path / "pre_fix"
    fixture_csrc = fixture_root / "realrun" / "csrc"
    fixture_csrc.mkdir(parents=True)
    for name in ("realrun_fast.c", "rr_layouts.c"):
        shutil.copy2(ROOT / "realrun" / "csrc" / name, fixture_csrc / name)
    shutil.copy2(PRE_FIX_LAYOUT_HEADER, fixture_csrc / PRE_FIX_LAYOUT_HEADER.name)
    report = ASM.check(CROSS_COMPILER, ASM.native_sources(fixture_root))
    assert report["source_files"] >= ASM.MIN_SOURCE_FILES
    assert report["functions"] >= ASM.MIN_FUNCTIONS
    assert len(report["findings"]) >= 1, "the pre-fix fixture must make this assembly gate red"
