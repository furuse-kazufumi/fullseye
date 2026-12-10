# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License (see LICENSE).
"""Compatibility warning gates for HDevelop-style dynamic ``if``."""

import numpy as np

import studio
import studio_program as sp


def _image():
    return np.linspace(0.0, 1.0, 64 * 64, dtype=np.float64).reshape(64, 64)


def test_non_constant_if_warns_once_and_keeps_running_then_branch():
    text = "if foo\ngaussian\nendif\n"
    problems = sp.check_program(text)
    warnings = [p for p in problems if p.code == "non_constant_if"]
    assert len(warnings) == 1
    assert warnings[0].line == 1
    assert "1.2.5" in warnings[0].message
    result = sp.run_program(text, _image())
    assert result.ran and not result.errors
    assert [call.op for call in result.calls] == ["gaussian"]


def test_constant_if_has_no_compatibility_warning_and_selects_its_branch():
    text = "if 0\ngaussian\nelse\nsobel_amp\nendif\n"
    assert not [p for p in sp.check_program(text) if p.code == "non_constant_if"]
    result = sp.run_program(text, _image())
    assert result.ran and not result.errors
    assert [call.op for call in result.calls] == ["sobel_amp"]


def test_non_constant_if_uses_the_existing_japanese_ui_translation():
    key = "line %d: non-constant if is kept for 1.2.5 compatibility; the then branch always runs"
    previous = studio._UI_LANG["code"]
    try:
        studio._UI_LANG["code"] = "ja"
        assert "定数でない if" in studio.tr(key) % 1
    finally:
        studio._UI_LANG["code"] = previous
