# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Shared NumPy entry points / NumPy の共通入口。"""
from __future__ import annotations

import numpy as np


def trapezoid(y, x=None, dx=1.0, axis=-1):
    """Integrate through the NumPy 2 public spelling / NumPy 2 の公開名で台形積分する。"""
    return np.trapezoid(y, x=x, dx=dx, axis=axis)
