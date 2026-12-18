# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""NumPy 2 integration-spelling entry point / NumPy 2 の共通入口の回帰試験。"""
from __future__ import annotations

from types import SimpleNamespace

import numpy_compat as NC


def test_trapezoid_uses_numpy2_spelling_without_accessing_removed_trapz(monkeypatch):
    """Call only the supported NumPy 2 spelling / NumPy 2 の綴りだけを呼ぶ。"""
    calls = []

    def modern(y, *, x, dx, axis):
        calls.append((y, x, dx, axis))
        return "numpy2"

    monkeypatch.setattr(NC, "np", SimpleNamespace(trapezoid=modern))
    assert NC.trapezoid([1, 2], x=[0, 1], dx=0.25, axis=0) == "numpy2"
    assert calls == [([1, 2], [0, 1], 0.25, 0)]
