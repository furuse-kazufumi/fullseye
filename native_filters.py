"""Optional Rust routes for gated 2-D image filters / gate 付き 2-D 画像フィルタ用 Rust 経路。

The NumPy/SciPy implementations remain the reference and are used when the
wheel is unavailable, disabled, or raises.  Every attempted call is recorded
so an optional backend cannot become a silent fallback.
"""

from __future__ import annotations

import os

import numpy as np

import native_gate

_NATIVE_ROUTES: list[dict[str, str]] = []
_SUPPORTED = (
    "median", "gdilate", "gerode", "gopen", "gclose", "bothat", "tophat",
    "mean_box", "gauss_filter", "bilateral", "unsharp",
)

def _record(op: str, route: str, reason: str) -> None:
    _NATIVE_ROUTES.append({"op": op, "route": route, "reason": str(reason)})
    del _NATIVE_ROUTES[:-256]


def native_route_status() -> dict[str, object]:
    """Return backend availability and gate state / 可用性と gate 状態を返す。"""
    return {
        **native_gate._native_status(),
        "operators": list(_SUPPORTED),
        "default": "Python unless the operator passes the measured speed gate",
        "auto_native_operators": native_gate.ledger_native_operators(),
        "auto_gate_ledger": str(native_gate.LEDGER_PATH),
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


def _try_apply(op: str, image, a: float, b: float):
    """Try one gated Rust filter and return ``(used, output)`` / gate 付き Rust 経路を試す。

    ``used=False`` means the caller must run its normal implementation.  An
    explicit ``FULLSEYE_FILTERS_BACKEND=native`` request raises on an absent or
    failed backend; the default ``auto`` mode records the reason and falls back.
    """
    if op not in _SUPPORTED:
        return False, None
    mode = os.environ.get("FULLSEYE_FILTERS_BACKEND", "auto").strip().lower()
    if mode not in {"auto", "python", "native"}:
        raise native_gate._configuration_error(
            ValueError("FULLSEYE_FILTERS_BACKEND must be 'auto', 'python', or 'native'")
        )
    if mode == "python":
        _record(op, "python", "explicit Python backend")
        return False, None
    if mode == "auto" and not native_gate._native_candidate():
        _record(op, "python", native_gate._unavailable_reason())
        return False, None
    image_array = np.asarray(image)
    if image_array.ndim != 2:
        reason = "native filters require a 2-D image, got shape %s" % (image_array.shape,)
        _record(op, "python", reason)
        if mode == "native":
            raise ValueError(reason)
        return False, None
    if mode == "auto":
        allowed, gate_reason = native_gate.native_allowed(op, image_array.shape)
        if not allowed:
            _record(op, "python", gate_reason)
            return False, None
        native, reason = native_gate._load_native()
    else:
        native, reason = native_gate._explicit_native()
    if native is None:
        _record(op, "python", reason)
        if mode == "native":
            raise native_gate._configuration_error(
                RuntimeError("native filter backend requested but %s" % reason)
            )
        return False, None

    native_op = op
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
        result = None
        if op == "median" and hasattr(native, "rank_network_f64"):
            from rank_window import select

            selected = select(image_array, (size, size), (size * size // 2,), mode=border,
                              native=native, native_only=mode == "native")
            if selected is not None:
                result = selected.images[0]
                if selected.kernel in {"numpy", "constant"}:
                    _record(op, "python", f"exact rank window ({selected.kernel})")
                    return True, result
        if result is None:
            result = native.filters_f64(
                np.asarray(image, dtype=np.float64), native_op, size, border, shape,
                sigma, sigma_color, sigma_space,
            )
    except Exception as error:  # noqa: BLE001 - optional backend degradation is recorded
        reason = "%s: %s" % (type(error).__name__, error)
        _record(op, "python", "native failed; %s" % reason)
        if mode == "native":
            raise RuntimeError("native filter backend failed for %s: %s" % (op, error)) from error
        return False, None
    route_reason = "explicit Rust filter with documented parity budget"
    if mode == "auto":
        route_reason = "bit-exact Rust filter; " + gate_reason
    _record(op, "native", route_reason)
    return True, np.asarray(result, dtype=np.float64)


def _try_native_filter(op, image, a, b):
    """Return the selected native result or None / 経路を使う場合だけ結果を返す。"""
    used, output = _try_apply(op, image, a, b)
    return output if used else None


__all__ = ["native_route_status", "native_routes", "clear_native_routes"]
