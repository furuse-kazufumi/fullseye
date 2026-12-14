"""Shorten Studio timers so tests expose manual-callback races.

Studio の長い timer 定数を 50 ms に縮め、手動呼出しとの競合を露出させる
pytest plugin。The original constants are restored when pytest unloads it.
"""

from __future__ import annotations

import importlib


_INTERVAL_MS = 50
_TARGETS = (
    ("studio", "KNOB_DEBOUNCE_MS"),
    ("studio_ask_qt", "OPEN_COOLDOWN_MS"),
    ("studio_panels", "BRAND_CYCLE_MS"),
    ("studio_panels", "BRAND_DONE_MS"),
    ("studio_panels", "BRAND_SHOW_AFTER_MS"),
    ("studio_pymode", "AUTOSAVE_MS"),
)
_ORIGINALS: dict[tuple[str, str], int] = {}


def pytest_configure(config):  # noqa: ARG001 - pytest hook signature
    """Set long timer constants to 50 ms before tests build widgets / 構築前に短縮する。"""
    if _ORIGINALS:
        return
    for module_name, name in _TARGETS:
        module = importlib.import_module(module_name)
        original = int(getattr(module, name))
        _ORIGINALS[(module_name, name)] = original
        setattr(module, name, min(original, _INTERVAL_MS))


def pytest_unconfigure(config):  # noqa: ARG001 - pytest hook signature
    """Restore the timer constants / timer 定数を元へ戻す。"""
    for (module_name, name), original in _ORIGINALS.items():
        setattr(importlib.import_module(module_name), name, original)
    _ORIGINALS.clear()


def test_timer_pressure_plugin_is_loaded(pytestconfig):
    """Fail unless ``-p`` shortened timers / ``-p`` で timer を短縮したことを確かめる。"""
    plugin = pytestconfig.pluginmanager.get_plugin("tests.timer_pressure_plugin")
    assert plugin is not None, "tests.timer_pressure_plugin was not loaded with -p"
    assert set(plugin._ORIGINALS) == set(plugin._TARGETS), "timer pressure state was not installed"
    for module_name, name in plugin._TARGETS:
        assert getattr(importlib.import_module(module_name), name) <= plugin._INTERVAL_MS
