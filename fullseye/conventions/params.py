"""引数名と単位の共通規約。Parameter name and unit conventions."""

from numbers import Integral
from types import MappingProxyType
import warnings

from .errors import ParamError

UNIT_SUFFIXES = MappingProxyType({
    "pixel": "_px", "voxel": "_vx", "radian": "_rad", "degree": "_deg",
    "millimetre": "_mm", "micrometre": "_um", "nanometre": "_nm", "metre": "_m",
    "second": "_s", "millisecond": "_ms", "hertz": "_hz",
    "cycles_per_pixel": "_cpx", "fraction": "_frac", "count": "",
})
_UNSET = object()


def deprecated_param(old_name: str, new_name: str, *, old=_UNSET, new=_UNSET, default=_UNSET):
    """旧名と新名を解決する。Resolve old and new spellings and reject simultaneous use."""
    if old is not _UNSET:
        if new is not _UNSET:
            raise ParamError(f"use only {new_name!r}; both {old_name!r} and {new_name!r} were supplied")
        warnings.warn(f"{old_name!r} is deprecated; use {new_name!r}", FutureWarning, stacklevel=2)
        return old
    if new is not _UNSET:
        return new
    if default is _UNSET:
        raise ParamError(f"missing required keyword {new_name!r}")
    return default


def reject_unknown_kwargs(kwargs, allowed=()) -> None:
    """未宣言のキーワードを断る。Reject keywords outside the declared set."""
    unknown = sorted(set(kwargs).difference(allowed))
    if unknown:
        raise ParamError(f"unknown keyword argument(s): {', '.join(unknown)}")


def connectivity(value) -> int:
    """整数の 4・8 近傍だけを受ける。Accept integral 4- and 8-neighbour connectivity."""
    if isinstance(value, bool) or not isinstance(value, Integral) or value not in (4, 8):
        raise ParamError("connectivity must be the integer 4 or 8")
    return int(value)
