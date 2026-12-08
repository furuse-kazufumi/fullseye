"""Lazy access to mandatory SciPy namespaces used by operator modules.

SciPy is a required dependency, but importing ``scipy.ndimage`` also imports
SciPy's array-API support and, in current SciPy releases, `
umpy.testing``.
Keep that startup-only cost behind the first ndimage operation.

SciPy は必須依存ですが、``scipy.ndimage`` の import は array-API 対応を
経由して `
umpy.testing`` まで読み込むことがあります。起動時は proxy
だけを作り、最初の ndimage 操作で実体を読み込みます。
"""
from __future__ import annotations

from lazy_optional import lazy_attribute, lazy_module


ndimage = lazy_module("scipy.ndimage")
sparse = lazy_module("scipy.sparse")
fft = lazy_module("scipy.fft")
special = lazy_module("scipy.special")
linalg = lazy_module("scipy.linalg")
