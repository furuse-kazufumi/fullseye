"""版をまたぐ明示の変換。Explicit conversions between releases."""

from .conventions.results import Record


def as_tuple(x: Record | tuple) -> tuple:
    """既存のタプルを保ち、名前付き結果を明示変換する。Preserve tuples and convert records."""
    if isinstance(x, tuple):
        return x
    if isinstance(x, Record):
        return x.to_tuple()
    raise TypeError("as_tuple expects a tuple or a Record")
