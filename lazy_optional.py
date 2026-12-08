"""Lazy proxies for optional backend modules.

Optional dependencies are checked without importing them during package startup.
オプション依存は起動時に import せず、利用時の属性参照で解決する。
"""
from __future__ import annotations

import importlib
import importlib.util
from types import ModuleType


def module_available(name: str) -> bool:
    """Return whether *name* can be found without importing it.

    *name* を import せずに見つけられるか返す。
    """
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ModuleNotFoundError, AttributeError, ValueError):
        return False


class LazyOptionalModule:
    """Resolve an optional module only when an attribute is requested.

    オプション module は属性参照時だけ実体化する。
    """

    def __init__(self, name: str):
        self._name = name
        self._module: ModuleType | None = None

    def _resolve(self) -> ModuleType:
        if self._module is None:
            self._module = importlib.import_module(self._name)
        return self._module

    def __getattr__(self, attr: str):
        return getattr(self._resolve(), attr)


class LazyOptionalAttribute:
    """Proxy one attribute while supporting calls and class attributes.

    callable と class method の両方を遅延解決する。
    """

    def __init__(self, module: LazyOptionalModule, attribute: str):
        self._module = module
        self._attribute = attribute

    def _resolve(self):
        return getattr(self._module, self._attribute)

    def __call__(self, *args, **kwargs):
        return self._resolve()(*args, **kwargs)

    def __getattr__(self, attr: str):
        return getattr(self._resolve(), attr)


def lazy_module(name: str) -> LazyOptionalModule:
    """Create a lazy proxy for an already-checked optional module.

    事前に :func:`module_available` で存在確認した module の遅延 proxy を作る。
    """
    return LazyOptionalModule(name)


def lazy_attribute(module_name: str, attribute: str):
    """Resolve one optional module attribute when the returned callable runs.

    オプション module の単一 callable 属性を呼び出し時に解決する。
    """
    return LazyOptionalAttribute(lazy_module(module_name), attribute)
