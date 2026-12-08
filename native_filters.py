"""Optional Rust routes for exact-contract 2-D image filters / 厳密契約の 2-D 画像フィルタ用 Rust 経路。

The NumPy/SciPy implementations remain the reference and are used when the
wheel is unavailable, disabled, or raises.  Every attempted call is recorded
so an optional backend cannot become a silent fallback.
"""

from __future__ import annotations

import os
from importlib import metadata
from pathlib import Path

import numpy as np

try:  # Optional wheel; importing Fullseye must not require Rust.
    import fullseye_native as _native
    _NATIVE_IMPORT_ERROR = None
except Exception as _native_error:  # noqa: BLE001
    _native = None
    _NATIVE_IMPORT_ERROR = "%s: %s" % (type(_native_error).__name__, _native_error)


_NATIVE_ROUTES: list[dict[str, str]] = []
_SUPPORTED = (
    "median", "gdilate", "gerode", "gopen", "gclose", "bothat", "tophat", "gray_tophat",
    "mean_box", "gauss_filter", "bilateral", "unsharp",
)

# SPD6d re-applied the common speed gate with a fresh seven-round default-rayon
# run at 256² and 1024².  Only these measured winners pass both ratios: median,
# ``gdilate`` is deliberately out because its measured winner reverses by
# shape.  ``gclose`` remains out (the repeat was 0.9536 at 1024²), and the
# other kernels fail at least one required size.  Explicit ``native`` remains
# available for kernel development and diagnostics.
_AUTO_NATIVE_OPS: frozenset[str] = frozenset({"median", "bilateral"})

_CONTRACT_VERSION = "1"


def _package_version() -> str | None:
    """Resolve the checkout/distribution version without importing the package."""
    try:
        return metadata.version("fullseye")
    except metadata.PackageNotFoundError:
        try:
            import tomllib

            with (Path(__file__).with_name("pyproject.toml")).open("rb") as stream:
                return str(tomllib.load(stream)["project"]["version"])
        except (OSError, KeyError, TypeError, tomllib.TOMLDecodeError):
            return None


def _native_compatibility() -> tuple[bool, str]:
    """Check the native ABI contract and release version before routing."""
    if _native is None:
        return False, "native unavailable: %s" % _NATIVE_IMPORT_ERROR
    expected = _package_version()
    actual = getattr(_native, "__version__", None)
    contract = getattr(_native, "CONTRACT_VERSION", None)
    if expected is None or actual != expected or contract != _CONTRACT_VERSION:
        return False, (
            "version_mismatch: native package=%r contract=%r, fullseye=%r contract=%r"
            % (actual, contract, expected, _CONTRACT_VERSION)
        )
    return True, "native package and contract versions match"


def _record(op: str, route: str, reason: str) -> None:
    _NATIVE_ROUTES.append({"op": op, "route": route, "reason": str(reason)})
    del _NATIVE_ROUTES[:-256]


def native_route_status() -> dict[str, object]:
    """Return backend availability and the exact-contract gate state / 可用性と契約ゲートを返す。"""
    return {
        "available": _native_compatibility()[0],
        "import_error": _NATIVE_IMPORT_ERROR,
        "version": _package_version(),
        "native_version": getattr(_native, "__version__", None),
        "contract_version": getattr(_native, "CONTRACT_VERSION", None),
        "compatibility": _native_compatibility()[1],
        "operators": list(_SUPPORTED),
        "default": "Python unless the operator passes the measured speed gate",
        "auto_native_operators": sorted(_AUTO_NATIVE_OPS),
    }


def native_routes() -> list[dict[str, str]]:
    """Return the bounded oldest-to-newest route ledger / 経路台帳を古い順に返す。"""
    return [dict(row) for row in _NATIVE_ROUTES]


def clear_native_routes() -> None:
    """Clear the optional-backend route ledger / optional 経路台帳を消す。"""
    _NATIVE_ROUTES.clear()


def _size(a: float) -> int:
    return (3, 5, 7, 9)[min(3, int(a * 4.0))]


def _border(b: float) -> str:
    if b <= 0.5:
        return "reflect"
    return ("nearest", "constant", "wrap")[min(2, int((b - 0.5) / (0.5 / 3.0)))]


def _shape(b: float) -> str:
    if b <= 0.5:
        return "square"
    return ("cross", "disc", "line")[min(2, int((b - 0.5) / (0.5 / 3.0)))]


def try_apply(op: str, image, a: float, b: float):
    """Try one exact-contract Rust filter and return ``(used, output)`` / Rust 経路を試す。

    ``used=False`` means the caller must run its normal implementation.  An
    explicit ``FULLSEYE_FILTERS_BACKEND=native`` request raises on an absent or
    failed backend; the default ``auto`` mode records the reason and falls back.
    """
    if op not in _SUPPORTED:
        return False, None
    mode = os.environ.get("FULLSEYE_FILTERS_BACKEND", "auto").strip().lower()
    if mode not in {"auto", "python", "native"}:
        raise ValueError("FULLSEYE_FILTERS_BACKEND must be 'auto', 'python', or 'native'")
    if mode == "python":
        _record(op, "python", "explicit Python backend")
        return False, None
    if mode == "auto" and op not in _AUTO_NATIVE_OPS:
        _record(
            op,
            "python",
            "native is slower than Python at one or both required sizes; "
            "auto keeps Python until the speed gate is remeasured",
        )
        return False, None
    compatible, compatibility_reason = _native_compatibility()
    if not compatible:
        reason = compatibility_reason
        _record(op, "python", reason)
        if mode == "native":
            raise RuntimeError("native filter backend requested but %s" % reason)
        return False, None

    native_op = "tophat" if op == "gray_tophat" else op
    size = _size(a)
    border = "reflect"
    shape = "square"
    sigma = 1.0
    sigma_color = 1.0
    sigma_space = 1.0
    if op in {"median", "mean_box"}:
        border = _border(b)
    elif native_op == "gauss_filter":
        sigma = 0.3 + 2.7 * a
        border = _border(b)
    elif native_op == "bilateral":
        size = 5
        sigma_color = 0.05 + 0.4 * b
        sigma_space = 1.0 + 3.0 * a
    elif native_op == "unsharp":
        sigma = 0.5 + 1.5 * b
        sigma_color = 1.5 * a
    elif native_op in {"gerode", "gdilate", "gopen", "gclose"}:
        shape = _shape(b)

    try:
        result = _native.filters_f64(
            np.asarray(image, dtype=np.float64), native_op, size, border, shape,
            sigma, sigma_color, sigma_space,
        )
    except Exception as error:  # noqa: BLE001 - optional backend degradation is recorded
        reason = "%s: %s" % (type(error).__name__, error)
        _record(op, "python", "native failed; %s" % reason)
        if mode == "native":
            raise RuntimeError("native filter backend failed for %s: %s" % (op, error)) from error
        return False, None
    _record(op, "native", "exact-contract Rust filter")
    return True, np.asarray(result, dtype=np.float64)


__all__ = ["native_route_status", "native_routes", "clear_native_routes", "try_apply"]
