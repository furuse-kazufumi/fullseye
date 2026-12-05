"""SP4 回帰試験 / SP4 regression tests for Studio program safety."""

import threading

import numpy as np

import studio_program as sp
import studio_pyedit_complete as complete
import studio_pyedit_values as values


def test_completion_does_not_execute_a_user_module_getattr():
    """補完は利用者モジュールの ``__getattr__`` を呼ばない / Completion must not execute it."""
    import sys
    import types

    name = "bughunt_hostile_module_sp4"
    module = types.ModuleType(name)
    calls = []

    def hostile_getattr(attr):
        calls.append(attr)
        raise RuntimeError("module __getattr__ executed")

    module.__getattr__ = hostile_getattr
    old = sys.modules.get(name)
    sys.modules[name] = module
    try:
        provider = complete.FallbackProvider(catalog=None)
        result = provider.complete(f"import {name}.", 0, len(f"import {name}."))
        assert result == []
        assert calls == []
    finally:
        if old is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = old


def test_user_thread_named_like_studio_thread_is_reported():
    """残留判定は名前でなく実体を見る / A user thread cannot hide behind a Studio name."""
    assert not sp.program_threads()
    source = """# python
import threading
_sp4_gate = threading.Event()
threading.Thread(target=_sp4_gate.wait, name="studio-user", daemon=True).start()
"""
    result = sp.run_program(source, np.zeros((4, 4)), time_limit_s=1.0)
    try:
        assert result.ok
        assert sp.program_threads() == ["studio-user"]
    finally:
        gate = result.namespace.get("_sp4_gate") if result.namespace else None
        if gate is not None:
            gate.set()
        for thread in list(threading.enumerate()):
            if thread.name == "studio-user" and thread is not threading.current_thread():
                thread.join(timeout=2.0)
        assert not [thread for thread in threading.enumerate()
                    if thread.name == "studio-user" and thread.is_alive()]
        assert not sp.program_threads()


def test_tuple_expansion_does_not_execute_a_user_metaclass():
    """tuple 展開は利用者メタクラスを呼ばない / Tuple expansion must stay static."""
    calls = []

    class HostileMeta(type):
        def __getattribute__(cls, name):
            if name == "_fields":
                calls.append(name)
                raise RuntimeError("metaclass touched")
            return super().__getattribute__(name)

    class HostileTuple(tuple, metaclass=HostileMeta):
        pass

    result = values.children(HostileTuple((1, 2)))
    assert [child.value for child in result] == [1, 2]
    assert calls == []
