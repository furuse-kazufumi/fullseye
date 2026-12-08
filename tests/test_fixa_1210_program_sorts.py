# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License (see LICENSE).
"""Preflight gates for HDevelop and statically known Python chains."""

import numpy as np

import studio_program as sp


def _image():
    return np.linspace(0.0, 1.0, 64 * 64, dtype=np.float64).reshape(64, 64)


def test_hdevelop_sort_mismatch_is_refused_before_the_first_stage():
    result = sp.run_program("otsu\nsobel_amp\n", _image(), config="release")
    assert not result.ran
    assert result.calls == []
    assert result.error_line == 2
    assert "line 2" in result.errors[0]
    assert "stage 2 (sobel_amp)" in result.errors[0]


def test_static_python_sort_mismatch_is_refused_before_execution():
    text = "mask = otsu(img)\nedge = sobel_amp(mask)\n"
    result = sp.run_program(text, _image(), config="release")
    assert not result.ran
    assert result.calls == []
    assert result.error_line == 2
    assert "line 2" in result.errors[0]
    assert any(p.code == "pipeline_sort_mismatch" and p.line == 2
               for p in sp.check_program(text, syntax=sp.SYNTAX_PYTHON))


def test_compatible_hdevelop_and_static_python_chains_still_run():
    hdevelop = sp.run_program("gaussian\nsobel_amp\n", _image(), config="release")
    python = sp.run_program("blur = gaussian(img)\nedge = sobel_amp(blur)\n", _image(), config="release")
    assert hdevelop.ran and not hdevelop.errors and len(hdevelop.calls) == 2
    assert python.ran and not python.errors and len(python.calls) == 2
