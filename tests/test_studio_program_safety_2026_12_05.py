"""SP4 回帰試験 / SP4 regression tests for Studio program safety."""

import threading
import time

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


def test_completion_dotted_import_keeps_real_package_submodules():
    """実在パッケージの補完は残す / Dotted completion must keep real submodules."""
    import xml

    provider = complete.FallbackProvider(catalog=None)
    result = provider.complete("import xml.", 0, len("import xml."))

    assert "dom" in {item.name for item in result}


def test_completion_rejects_user_package_paths_without_iterating_them():
    """危険な __path__ を GUI で反復しない / User package paths must not be iterated on the GUI thread."""
    import sys
    import types

    calls = []

    class HostilePath:
        def __iter__(self):
            calls.append("path.__iter__")
            raise RuntimeError("path iterated")

    class HostileList(list):
        def __iter__(self):
            calls.append("list.__iter__")
            raise RuntimeError("list iterated")

    class HostileStr(str):
        def __hash__(self):
            calls.append("str.__hash__")
            raise RuntimeError("path item hashed")

    provider = complete.FallbackProvider(catalog=None)
    for n, path in (("sp5_hostile_path", HostilePath()),
                    ("sp5_hostile_list", HostileList(["."])),
                    ("sp5_hostile_item", [HostileStr(".")])):
        module = types.ModuleType(n)
        module.__path__ = path
        old = sys.modules.get(n)
        sys.modules[n] = module
        try:
            assert provider.complete("import %s." % n, 0, len("import %s." % n)) == []
        finally:
            if old is None:
                sys.modules.pop(n, None)
            else:
                sys.modules[n] = old
    assert calls == []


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


def test_studio_internal_threads_are_not_reported_as_program_threads():
    """内部スレッドは残留報告から除く / Studio-created workers are not user program threads."""
    assert not values.stray_threads()
    released = threading.Event()
    result_box = {}

    def run():
        result_box["result"] = sp.run_program("import time\ntime.sleep(0.25)\n", np.zeros((4, 4)),
                                              time_limit_s=1.0)

    runner = threading.Thread(target=run, name="sp5-runner")
    runner.start()
    time.sleep(0.05)

    def stubborn():
        try:
            while not released.wait(0.01):
                pass
        except BaseException:
            while not released.wait(0.01):
                pass

    status, _value = values.run_with_timeout(stubborn, 0.02)
    try:
        assert status == "timeout"
        runner.join(timeout=2.0)
        assert not runner.is_alive()
        result = result_box["result"]
        assert result.ok
        assert not any("started" in note for note in result.notes)
        assert sp.program_threads() == []
    finally:
        released.set()
        for thread in list(threading.enumerate()):
            if thread.name in ("pyedit-eval", "pyedit-reaper"):
                thread.join(timeout=2.0)
        values.stray_threads()
