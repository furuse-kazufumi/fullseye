"""画素型とメタデータの共通規約。Pixel dtype and metadata conventions."""

import numpy as np

SOURCE_TYPE = "source_type"


def is_integer(dtype) -> bool:
    """符号あり・なし整数型を判定する。Check for a signed or unsigned integer dtype."""
    return np.dtype(dtype).kind in "iu"


def is_bool(dtype) -> bool:
    """真偽値型を判定する。Check for a boolean dtype."""
    return np.dtype(dtype).kind == "b"


def is_float(dtype) -> bool:
    """実数の浮動小数点型を判定する。Check for a real floating dtype."""
    return np.dtype(dtype).kind == "f"


def fimage_dtype(dtype=None) -> np.dtype:
    """既定は float64、明示の float32 を許す。Default to float64, allow explicit float32."""
    chosen = np.dtype(np.float64 if dtype is None else dtype)
    if chosen.type not in (np.float32, np.float64):
        raise TypeError("fimage storage dtype must be float64 or float32")
    return chosen
