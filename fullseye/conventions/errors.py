"""演算子の例外階層。Operator exception hierarchy."""

from functools import cache
from types import GetSetDescriptorType, MemberDescriptorType
from typing import NoReturn

from fullseye.parambundle import ParamError as PublicParamError


class FullseyeError(Exception):
    """Fullseye の例外の根。Base exception for Fullseye errors."""


class ContractError(FullseyeError, ValueError):
    """入力の契約違反。Input contract violation."""


class KindError(ContractError, TypeError):
    """入力の型・kind の違反。Input type or kind violation."""


class ColorInputError(ContractError):
    """色入力の契約違反。Color input contract violation."""


class ParamError(FullseyeError, TypeError, PublicParamError):
    """引数の契約違反。Parameter contract violation."""


class BackendUnavailable(FullseyeError, ImportError):
    """任意依存が使えない。An optional backend is unavailable."""


class FsInternalError(FullseyeError, RuntimeError):
    """演算子内の予期しない例外。Unexpected internal operator error."""


def _slot_state(original, exc):
    # 組み込み例外の欄は __dict__ の外にある。Built-in exception fields live outside __dict__.
    for cls in original.__mro__:
        if cls is BaseException:
            break
        for name, descriptor in vars(cls).items():
            if name in ("__dict__", "__weakref__"):
                continue
            if isinstance(descriptor, (GetSetDescriptorType, MemberDescriptorType)):
                try:
                    value = descriptor.__get__(exc, original)
                except AttributeError:
                    continue
                yield cls, name, value


def _restore_exception(cls, args, slots):
    exc = cls(*args)
    if type(exc) is not cls:
        raise TypeError("exception constructor returned a different type")
    exc.args = args
    for owner, name, value in slots:
        vars(owner)[name].__set__(exc, value)
    return exc


@cache
def _wrapper(original: type[Exception]) -> type[FsInternalError]:
    def reduce_for_pickle(self, protocol):
        # 受信側では元の型を作る。Rebuild the original type on the receiving side.
        return (_restore_exception, (original, self.args, tuple(_slot_state(original, self))), vars(self))

    return type("FsInternal" + original.__name__, (FsInternalError, original),
                {"__module__": __name__, "__reduce_ex__": reduce_for_pickle})


def wrap_internal(exc: BaseException, op: str) -> NoReturn:
    """原因と型を保って投げる。Raise with the original cause and catch types.

    コピーできない型や制御用の例外は、元の例外に注記する。
    Annotate the original for types that cannot be copied and control-flow exceptions.
    """
    note = f"Fullseye operator: {op}"
    if not isinstance(exc, Exception):
        exc.add_note(note)
        raise exc
    try:
        wrapper = _wrapper(type(exc))
        wrapped = _restore_exception(wrapper, exc.args, _slot_state(type(exc), exc))
        wrapped.__dict__.update(vars(exc))
        if hasattr(exc, "__notes__"):
            wrapped.__notes__ = list(exc.__notes__)
        if str(wrapped) != str(exc):
            raise ValueError("exception copy changed the message")
    except Exception:  # noqa: BLE001
        exc.add_note(note)
    else:
        wrapped.add_note(note)
        raise wrapped from exc
    raise exc
