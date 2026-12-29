# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A call that will raise in 2.0.0 says so in today's warning and keeps its answer / 2.0.0 で例外になる呼び出しの予告."""
from __future__ import annotations

import warnings

import numpy as np
import pytest

import fullseye as fs

GRAY = np.random.default_rng(0).random((24, 24))
NEEDS_COLOUR = "access_channel"                                  # a colour operator: a gray picture makes it fall back
ANNOUNCED = "2.0.0 will raise"


def warned(call):
    fs.clear_fallbacks(reset_warnings=True)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        out = [call(), call()][0]
    return out, [w for w in seen if issubclass(w.category, fs.FullseyeFallbackWarning)]


@pytest.fixture(autouse=True)
def plain_policy(monkeypatch):
    monkeypatch.delenv("FULLSEYE_ON_ERROR", raising=False)
    yield
    fs.clear_fallbacks(reset_warnings=True)


@pytest.mark.parametrize("call", [lambda **k: fs.apply(GRAY, NEEDS_COLOUR, **k),
                                  lambda **k: fs.run_pipeline(GRAY, [NEEDS_COLOUR], **k),
                                  lambda **k: fs.apply(GRAY, "gaussian", a=1.5, **k)])
def test_one_warning_with_the_announcement_and_the_same_answer(call):
    kept, chosen = warned(lambda: call(on_error="fallback"))
    out, seen = warned(call)
    assert len(seen) == len(chosen) == 1                         # once per operator, as before
    assert str(seen[0].message).startswith(str(chosen[0].message)) and ANNOUNCED not in str(chosen[0].message)
    assert ANNOUNCED in str(seen[0].message) and "on_error='fallback'" in str(seen[0].message)
    assert seen[0].filename == __file__                          # it points at the caller, not into the library
    np.testing.assert_array_equal(out, kept)
    with pytest.raises(Exception):                               # what is announced is what "raise" does today
        call(on_error="raise")


def test_a_colour_picture_and_an_integer_picture_get_no_announcement():
    for picture in (np.dstack([GRAY] * 3), (255 * GRAY).astype(np.uint8)):
        seen = warned(lambda: fs.apply(picture, "gaussian"))[1]
        assert len(seen) == 1 and ANNOUNCED not in str(seen[0].message)


def test_two_operators_in_one_call_give_one_warning():
    seen = warned(lambda: fs.run_pipeline(GRAY, [("gaussian", 1.5, 0.5), ("median", 1.5, 0.5)]))[1]
    assert len(seen) == 1 and "gaussian" in str(seen[0].message) and "median" in str(seen[0].message)


def test_a_policy_from_the_environment_counts_as_chosen(monkeypatch):
    monkeypatch.setenv("FULLSEYE_ON_ERROR", "fallback")
    assert ANNOUNCED not in str(warned(lambda: fs.apply(GRAY, NEEDS_COLOUR))[1][0].message)
