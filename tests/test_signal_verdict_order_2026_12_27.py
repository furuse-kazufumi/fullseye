# -*- coding: utf-8 -*-
"""signal_verdict: at no moment between two writes does a PLC see two verdicts at once."""
import itertools

import pytest

import device


@pytest.mark.parametrize("before, after", list(itertools.product(("ok", "ng", "error", "timeout"), repeat=2)))
def test_never_two_coils_high(before, after):
    state, seen = {}, []

    class Line:
        def set(self, pin, value):
            state[pin] = bool(value)
            seen.append({p for p, v in state.items() if v})
    device.signal_verdict(Line(), before)
    seen.clear()
    device.signal_verdict(Line(), after)
    pin = {"ok": 0, "ng": 1, "error": 2, "timeout": 3}
    assert all(len(s) <= 1 for s in seen)
    assert seen[-1] == {pin[after]}
    if before == after:
        assert all(s == {pin[after]} for s in seen)              # the same verdict again does not flicker
