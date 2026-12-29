"""名前付きの演算結果。Named operator results."""

from dataclasses import dataclass, fields
from math import isfinite, isnan
from typing import ClassVar


@dataclass(frozen=True)
class Record:
    """属性で読む不変の結果。Immutable result with explicit positional conversion."""

    found: bool
    nan_fields: ClassVar[frozenset[str]] = frozenset()

    def to_tuple(self) -> tuple:
        """宣言順の値を返す。Return values in declared order."""
        return tuple(getattr(self, field.name) for field in fields(self))

    def to_dict(self) -> dict:
        """欄名から値を引ける辞書を返す。Return a shallow field-to-value dictionary."""
        return {field.name: getattr(self, field.name) for field in fields(self)}


@dataclass(frozen=True)
class MatchResult(Record):
    """照合結果。空の時の値は NaN。Match result with NaN values for an empty search."""

    row: float
    col: float
    score: float
    nan_fields: ClassVar[frozenset[str]] = frozenset(("row", "col", "score"))

    def __post_init__(self):
        if type(self.found) is not bool:
            raise TypeError("found must be a bool")
        if not (isfinite(self.score) or not self.found and isnan(self.score)):
            raise ValueError("match score must be finite or NaN for a missing match")
        if self.found and not (isfinite(self.row) and isfinite(self.col)):
            raise ValueError("a found match must have finite coordinates")
        if not self.found and not (isnan(self.row) and isnan(self.col)):
            raise ValueError("a missing match must have NaN coordinates")
