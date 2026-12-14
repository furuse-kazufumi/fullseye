"""Add seven coherent test operators to expose registry-order assumptions.

登録面を同じ内容で七件だけ増やし、試験に残った順番依存を露出させる pytest plugin。
The original objects and ordering are restored when pytest unloads the plugin.
"""

from __future__ import annotations

from typing import Any


_STATE: dict[str, Any] | None = None
_NAMES = tuple(f"_test_registry_pollution_{index}" for index in range(7))


def _identity(value, _a, _b):
    """Return the input unchanged / 入力をそのまま返す。"""
    return value


def pytest_configure(config):  # noqa: ARG001 - pytest hook signature
    """Append coherent operators before test modules run / collection 前に登録面を増やす。"""
    global _STATE
    if _STATE is not None:
        return

    import ops

    _STATE = {
        "registry": list(ops.REGISTRY),
        "rt": dict(ops.RT),
        "by_name": dict(ops._BY_NAME),
        "ops": ops.OPS,
        "n_ops": ops.N_OPS,
        "slots": dict(ops.SLOTS),
        "op_module": dict(ops.OP_MODULE),
        "availability": dict(ops._OP_AVAILABILITY_CACHE),
    }
    op_type = type(ops.REGISTRY[0])
    for name in _NAMES:
        op = op_type(name, "test_pollution", "", ops.IMAGE, ops.IMAGE, _identity)
        ops.REGISTRY.append(op)
        ops.RT[name] = _identity
        ops._BY_NAME[name] = op
        ops.OP_MODULE[name] = "ops"
    ops.OPS = tuple((op.name, op.fn) for op in ops.REGISTRY)
    ops.N_OPS = len(ops.REGISTRY)
    ops.SLOTS = {op.name: index for index, op in enumerate(ops.REGISTRY)}


def pytest_unconfigure(config):  # noqa: ARG001 - pytest hook signature
    """Restore every mutated registry surface / 変更した登録面をすべて元へ戻す。"""
    global _STATE
    if _STATE is None:
        return

    import ops

    ops.REGISTRY[:] = _STATE["registry"]
    ops.RT.clear()
    ops.RT.update(_STATE["rt"])
    ops._BY_NAME.clear()
    ops._BY_NAME.update(_STATE["by_name"])
    ops.OPS = _STATE["ops"]
    ops.N_OPS = _STATE["n_ops"]
    ops.SLOTS = _STATE["slots"]
    ops.OP_MODULE.clear()
    ops.OP_MODULE.update(_STATE["op_module"])
    ops._OP_AVAILABILITY_CACHE.clear()
    ops._OP_AVAILABILITY_CACHE.update(_STATE["availability"])
    _STATE = None


def test_registry_pressure_plugin_is_loaded(pytestconfig):
    """Fail unless ``-p`` applied this plugin / ``-p`` で圧力を掛けたことを確かめる。"""
    import ops

    plugin = pytestconfig.pluginmanager.get_plugin("tests.registry_pollution_plugin")
    assert plugin is not None, "tests.registry_pollution_plugin was not loaded with -p"
    assert plugin._STATE is not None, "registry pressure state was not installed"
    assert set(plugin._NAMES) <= set(ops._BY_NAME), "registry pressure operators were not installed"
