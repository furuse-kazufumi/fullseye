"""演算子の例外階層。Operator exception hierarchy."""

from functools import cache
from typing import NoReturn


class FullseyeError(Exception):
    """Fullseye の例外の根。Base exception for Fullseye errors."""


class ContractError(FullseyeError, ValueError):
    """入力の契約違反。Input contract violation."""


class KindError(ContractError, TypeError):
    """入力の型・kind の違反。Input type or kind violation."""


class ColorInputError(ContractError):
    """色入力の契約違反。Color input contract violation."""


class ParamError(FullseyeError, TypeError, ValueError):
    """引数の契約違反。Parameter contract violation."""


class BackendUnavailable(FullseyeError, ImportError):
    """任意依存が使えない。An optional backend is unavailable."""


class FsInternalError(FullseyeError, RuntimeError):
    """演算子内の予期しない例外。Unexpected internal operator error."""


@cache
def _wrapper(original: type[Exception]) -> type[FsInternalError]:
    return type("FsInternal" + original.__name__, (FsInternalError, original),
                {"__module__": __name__})


def wrap_internal(exc: Exception, op: str) -> NoReturn:
    """原因と型を保って投げる。Raise with the original cause and catch types.

    型の配置が衝突する場合は元の例外に注記する。
    When layouts conflict, annotate and re-raise the original exception.
    """
    message = f"{op}: {exc}"
    try:
        wrapper = _wrapper(type(exc))
        wrapped = Exception.__new__(wrapper)
        Exception.__init__(wrapped, message)
        wrapped.__dict__.update(vars(exc))
        if hasattr(exc, "__notes__"):
            wrapped.__notes__ = list(exc.__notes__)
    except TypeError:
        exc.add_note(f"Fullseye operator: {op}")
    else:
        raise wrapped from exc
    raise exc
