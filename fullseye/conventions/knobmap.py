"""つまみから物理量への表。Table mapping unit-interval knobs to physical parameters."""

from dataclasses import dataclass
from math import floor, isfinite
from numbers import Real
from types import MappingProxyType
from typing import Literal

from json_strict import read_untrusted

from .decl import check_op_id


@dataclass(frozen=True)
class KnobMapping:
    """旧式の起点・倍率・丸め。Legacy offset, scale, and rounding stage and method."""

    knob: Literal["a", "b"]
    parameter: str
    start: float
    span: float
    rounding: Literal["float", "round", "floor", "reject", "int_round", "half_up"]
    rounding_at: Literal["scaled", "total"] = "total"

    def __post_init__(self):
        if self.knob not in ("a", "b") or not isinstance(self.parameter, str) or not self.parameter.isidentifier():
            raise ValueError("knob mapping requires knob a or b and a parameter name")
        if self.rounding not in ("float", "round", "floor", "reject", "int_round", "half_up"):
            raise ValueError("unknown knob rounding rule")
        if self.rounding_at not in ("scaled", "total"):
            raise ValueError("unknown knob rounding stage")
        if any(isinstance(x, bool) or not isinstance(x, Real) or not isfinite(x)
               for x in (self.start, self.span)):
            raise ValueError("knob offset and span must be finite numbers")

    def value(self, position: float) -> float | int:
        """つまみの値を変換する。Map a position in [0,1] to the declared parameter."""
        if isinstance(position, bool) or not isinstance(position, Real) or not 0 <= position <= 1:
            raise ValueError("knob position must be a number between 0 and 1")
        scaled = position * self.span
        if self.rounding_at == "scaled":
            return self.start + self._round(scaled)
        return self._round(self.start + scaled)

    def _round(self, mapped: float) -> float | int:
        if self.rounding == "float":
            return float(mapped)
        if self.rounding == "round":
            return round(mapped)
        if self.rounding == "int_round":
            return int(round(mapped))
        if self.rounding == "half_up":
            return floor(mapped + 0.5)
        if self.rounding == "floor":
            return floor(mapped)
        if mapped != floor(mapped):
            raise ValueError(f"{self.parameter} must map to an integer")
        return int(mapped)


KNOBMAP = MappingProxyType({})


def load_knobmap(path) -> dict[str, tuple[KnobMapping, ...]]:
    """演算子 ID ごとの JSON を検査して読む。Read a validated per-operator JSON table."""
    data = read_untrusted(path)
    if not isinstance(data, dict):
        raise ValueError("knob table must be an object")
    table = {}
    keys = set(KnobMapping.__dataclass_fields__)
    for op_id, rows in data.items():
        check_op_id(op_id)
        if not isinstance(rows, list) or any(not isinstance(row, dict) or row.keys() != keys for row in rows):
            raise ValueError(f"{op_id}: invalid knob mapping row")
        mappings = tuple(KnobMapping(**row) for row in rows)
        if len({row.parameter for row in mappings}) != len(mappings):
            raise ValueError(f"{op_id}: duplicate knob parameter")
        table[op_id] = mappings
    return table
