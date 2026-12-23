# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""入口の記録と警告の回数。 / Input-boundary ledger and warning counts."""

import warnings

import numpy as np
import pytest

import api
import backend_safe as bs
import fssystem


@pytest.fixture
def image():
    bs.clear_fallbacks(reset_warnings=True)
    with fssystem.system(extra_checks="off"):
        yield np.linspace(0, 1, 64).reshape(8, 8)
    bs.clear_fallbacks(reset_warnings=True)


def _counts(call, n=3):
    counts = []
    for _ in range(n):
        mark = bs.mark()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", bs.FullseyeFallbackWarning)
            call()
        counts.append((sum(w.category is bs.FullseyeFallbackWarning for w in caught), len(bs.events_since(mark))))
    return counts


@pytest.mark.parametrize(("name", "input_form", "a", "error"), [
    ("gaussian", "image", 1.5, "outside 0..1"),
    ("mean_box", "uint8", 0.5, "got dtype uint8"),
    ("gauss_filter", "rgb", 0.5, "cross colour channels"),
])
@pytest.mark.parametrize("policy", [None, "warn", "raise"])
def test_apply_input_warnings_obey_policy(monkeypatch, image, name, input_form, a, error, policy):
    monkeypatch.delenv("FULLSEYE_ON_ERROR", raising=False)
    if input_form == "uint8":
        image = (image * 255).astype(np.uint8)
    elif input_form == "rgb":
        image = np.repeat(image[..., None], 3, axis=-1)

    def call():
        return api.apply(image, name, a, on_error=policy)

    if policy == "raise":
        mark = bs.mark()
        with pytest.raises(ValueError, match=error):
            call()
        assert bs.events_since(mark) == []
    elif policy == "warn":
        assert _counts(call) == [(1, 1)] * 3
    else:
        assert _counts(call) == [(1, 1), (0, 1), (0, 1)]


def test_warn_combines_input_and_runtime_events_into_one_warning(monkeypatch, image):
    assert _counts(lambda: api.apply(image, "invert_image", on_error="warn")) == [(0, 0)] * 3

    def fail(*args):
        raise RuntimeError("synthetic operation failure")

    monkeypatch.setitem(api._ops.RT, "gaussian", fail)
    assert _counts(lambda: api.apply(image, "gaussian", on_error="warn")) == [(1, 1)] * 3
    bs.clear_fallbacks(reset_warnings=True)
    assert _counts(lambda: api.apply(image, "gaussian", 1.5, on_error="warn")) == [(1, 2)] * 3
