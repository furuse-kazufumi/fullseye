# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A call that will raise in 2.0.0 says so once and keeps its answer / 2.0.0 で例外になる呼び出しの予告."""
from __future__ import annotations

import warnings

import numpy as np
import pytest

import fullseye as fs

GRAY = np.random.default_rng(0).random((24, 24))
NEEDS_COLOUR = "access_channel"                                  # a colour operator: a gray picture makes it fall back


def notices(call):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        out = call()
    return out, [w for w in seen if w.category is FutureWarning and "2.0.0" in str(w.message)]


@pytest.fixture(autouse=True)
def plain_policy(monkeypatch):
    monkeypatch.delenv("FULLSEYE_ON_ERROR", raising=False)


@pytest.mark.parametrize("call", [lambda **k: fs.apply(GRAY, NEEDS_COLOUR, **k),
                                  lambda **k: fs.run_pipeline(GRAY, [NEEDS_COLOUR], **k),
                                  lambda **k: fs.apply(GRAY, "gaussian", a=1.5, **k),
                                  lambda **k: fs.apply(np.dstack([GRAY] * 3), "gaussian", **k)])
def test_one_notice_per_call_and_the_same_answer(call):
    kept, silent = notices(lambda: call(on_error="fallback"))
    assert silent == []
    for _ in range(2):
        out, seen = notices(call)
        assert len(seen) == 1 and "on_error='fallback'" in str(seen[0].message)
        assert seen[0].filename == __file__                      # it points at the caller, not into the library
        np.testing.assert_array_equal(out, kept)
    with pytest.raises(Exception):                               # what the notice announces is what "raise" does today
        call(on_error="raise")


def test_calls_that_stay_as_they_are_say_nothing():
    assert notices(lambda: fs.apply(GRAY, "gaussian"))[1] == []
    assert notices(lambda: fs.apply((255 * GRAY).astype(np.uint8), "gaussian"))[1] == []


def test_a_policy_from_the_environment_counts_as_chosen(monkeypatch):
    monkeypatch.setenv("FULLSEYE_ON_ERROR", "fallback")
    assert notices(lambda: fs.apply(GRAY, NEEDS_COLOUR))[1] == []
