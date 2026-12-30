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


def test_a_template_left_by_set_match_template_is_announced_once_and_the_new_call_gives_the_same():
    template = GRAY[6:14, 8:16]
    fs.clear_fallbacks(reset_warnings=True)
    fs.set_match_template(template)
    try:
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            old = [fs.apply(GRAY, "ncc_locate") for _ in range(2)][0]
    finally:
        fs.set_match_template(None)
    seen = [w for w in seen if w.category is FutureWarning]
    assert len(seen) == 1 and "template=" in str(seen[0].message) and seen[0].filename == __file__
    with warnings.catch_warnings():
        warnings.simplefilter("error", FutureWarning)
        np.testing.assert_array_equal(fs.apply(GRAY, "ncc_locate", template=template), old)


def test_the_old_moments_name_is_announced_on_the_gpu_route_too(monkeypatch):
    pytest.importorskip("torch")          # the table of GPU routes needs it / GPU の経路の表に要る
    import accel
    import api
    monkeypatch.setattr(accel, "run_batch", lambda name, batch, a, b, device: [0.5])
    monkeypatch.setattr(accel, "_HAS_TORCH", False, raising=False)
    mask = (GRAY > 0.5).astype(float)
    for name, expected in (("moments_region_2nd_invar", 1), ("moments_region_2nd", 0)):
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            assert api._try_accel(fs.find_op(name), mask, 0.5, 0.5, "cuda") == 0.5
        assert len([w for w in seen if w.category is DeprecationWarning]) == expected
