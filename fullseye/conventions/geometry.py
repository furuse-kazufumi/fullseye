"""画面の角度と座標の共通規約。Common screen angle and coordinate conventions."""

from dataclasses import dataclass
from math import atan2, degrees, isfinite, pi
from numbers import Integral
from typing import Literal

Axes = Literal["rc", "uv", "xyz"]
AXES = frozenset(("rc", "uv", "xyz"))


@dataclass(frozen=True)
class Geometry:
    """軸順と角度の基準を宣言する。Declare the axis order and angular reference."""

    axes: Axes
    angle_ref: str

    def __post_init__(self):
        if self.axes not in AXES:
            raise ValueError(f"unknown coordinate axes: {self.axes!r}")
        if not isinstance(self.angle_ref, str) or not self.angle_ref.strip():
            raise ValueError("angle_ref must identify an angular reference")


def ccw_angle(drow: float, dcol: float, *, axial: bool = False) -> float:
    """右を原点に反時計回りのラジアンを返す。Return screen CCW radians from right.

    方向は (-π, π]、軸は (-π/2, π/2]。有限な非零ベクトルを受ける。
    Directions use (-π, π], axes (-π/2, π/2]. Requires a finite nonzero vector.
    """
    if not (isfinite(drow) and isfinite(dcol)) or (drow == 0 and dcol == 0):
        raise ValueError("angle requires a finite nonzero direction")
    angle = atan2(-drow, dcol)
    if axial:
        half = pi / 2
        if angle > half:
            return angle - pi
        if angle <= -half:
            return angle + pi
    return pi if angle == -pi else angle


def anchor(h: int, w: int) -> tuple[float, float]:
    """正の画像寸法から (row, col) の中心を返す。Center of a positive image shape."""
    if any(isinstance(n, bool) or not isinstance(n, Integral) or n <= 0 for n in (h, w)):
        raise ValueError("image dimensions must be positive integers")
    return (int(h) - 1) / 2, (int(w) - 1) / 2


def angle_1x(value: float, op: str, *, major: int | None = None,
             legacy_unit: Literal["rad", "deg"] | None = None,
             legacy_clockwise: bool = False) -> float:
    """1.x では恒等、2.x では明示の旧規約へ換算。Identity on 1.x; explicit inverse on 2.x.

    演算子別の符号・単位は移行側の呼び出し元が渡す。
    The migration caller supplies the operator's historical sign and unit.
    """
    if major is None:
        from fullseye import __version__
        major = int(__version__.split(".", 1)[0])
    if major == 1:
        return value
    if major != 2:
        raise ValueError(f"{op}: unsupported angle version {major!r}")
    if legacy_unit not in ("rad", "deg"):
        raise ValueError(f"{op}: 2.x angle conversion requires the legacy unit")
    signed = -value if legacy_clockwise else value
    return degrees(signed) if legacy_unit == "deg" else signed
