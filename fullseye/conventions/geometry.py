"""画面の角度と座標の共通規約。Common screen angle and coordinate conventions."""

from dataclasses import dataclass
from math import atan2, isfinite, pi, tau
from numbers import Integral
import re
from typing import Literal

import numpy as np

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


@dataclass(frozen=True)
class LegacyAngle:
    """旧の単位・向き・範囲と切替版。Legacy unit, direction, interval and switch release."""

    changed_in: tuple[int, int, int]
    unit: Literal["rad", "deg", "normalized"]
    clockwise: bool
    lower: float
    upper: float
    normalization_rad: float = tau
    upper_closed: bool = False

    def __post_init__(self):
        if self.unit not in ("rad", "deg", "normalized"):
            raise ValueError("unknown legacy angle unit")
        if not isfinite(self.upper - self.lower) or self.upper <= self.lower:
            raise ValueError("legacy angle interval must be finite and increasing")
        if not isfinite(self.normalization_rad) or self.normalization_rad <= 0:
            raise ValueError("legacy angle normalization must be finite and positive")


_LEGACY_ANGLES: dict[str, LegacyAngle] = {}


def angle_1x(value: float | np.ndarray, op: str) -> float | np.ndarray:
    """演算子ごとの旧規約を復元する。Restore the operator's historical angle convention.

    切替版以降は画面反時計回りラジアンから換算する。切替前は入力をそのまま返す。
    On and after the switch release, convert from screen CCW radians. Earlier releases return the input.
    """
    from fullseye import __version__

    if op not in _LEGACY_ANGLES:
        raise ValueError(f"{op}: no legacy angle convention is registered")
    row = _LEGACY_ANGLES[op]
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)(?:$|[a-z+.-])", __version__)
    if match is None:
        raise ValueError(f"unsupported Fullseye release: {__version__!r}")
    release = tuple(map(int, match.groups()))
    if release < row.changed_in:
        return value
    angle = np.asarray(value)
    if angle.dtype.kind not in "iuf" or np.any(np.isinf(angle)):
        raise ValueError("angle must contain real radians or NaN")
    angle = angle.astype(np.result_type(angle.dtype, np.float64), copy=False)
    if row.clockwise:
        angle = -angle
    if row.unit == "deg":
        angle = np.rad2deg(angle)
    elif row.unit == "normalized":
        angle = angle / row.normalization_rad
    period = row.upper - row.lower
    if row.upper_closed:
        wrapped = row.upper - np.remainder(row.upper - angle, period)
        wrapped = np.maximum(wrapped, np.nextafter(row.lower, row.upper))
        outside = (angle <= row.lower) | (angle > row.upper)
    else:
        wrapped = row.lower + np.remainder(angle - row.lower, period)
        wrapped = np.minimum(wrapped, np.nextafter(row.upper, row.lower))
        outside = (angle < row.lower) | (angle >= row.upper)
    restored = np.where(outside, wrapped, angle)
    return restored if isinstance(value, np.ndarray) else float(restored)
