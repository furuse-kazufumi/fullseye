"""Run SPD7 correctness gates and print measured JSON / SPD7 の正しさゲートを測る。"""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy import ndimage

import fullseye
import fullseye_native


OPS = (
    "median", "gdilate", "gerode", "gopen", "gclose", "bothat",
    "gray_tophat", "mean_box", "gauss_filter", "bilateral", "unsharp",
)
WINDOW_OPS = ("median", "gdilate", "gerode", "gopen", "gclose", "bothat", "gray_tophat", "mean_box")
WINDOW_SIZES = (3, 5, 9, 15)


def _window_reference(image: np.ndarray, name: str, size: int) -> np.ndarray:
    """Build the square/reflection oracle / 正方形・reflect 境界の基準値を作る。"""
    if name == "median":
        return ndimage.median_filter(image, size, mode="reflect")
    if name == "mean_box":
        return ndimage.uniform_filter(image, size, mode="reflect")
    if name == "gdilate":
        return ndimage.maximum_filter(image, size, mode="reflect")
    if name == "gerode":
        return ndimage.minimum_filter(image, size, mode="reflect")
    if name == "gopen":
        return ndimage.grey_dilation(
            ndimage.grey_erosion(image, size=size, mode="reflect"), size=size, mode="reflect"
        )
    if name == "gclose":
        return ndimage.grey_erosion(
            ndimage.grey_dilation(image, size=size, mode="reflect"), size=size, mode="reflect"
        )
    if name == "gray_tophat":
        value = image - ndimage.grey_dilation(
            ndimage.grey_erosion(image, size=size, mode="reflect"), size=size, mode="reflect"
        )
    elif name == "bothat":
        value = ndimage.grey_erosion(
            ndimage.grey_dilation(image, size=size, mode="reflect"), size=size, mode="reflect"
        ) - image
    else:
        raise KeyError(name)
    maximum = float(np.max(np.abs(value)))
    return value / maximum if maximum > 1e-8 else value


def main() -> None:
    os.environ["FULLSEYE_FILTERS_BACKEND"] = "python"
    rng = np.random.default_rng(1208)
    result = {"seed": 1208, "float64": {}, "uint8": {}, "thread_equal": {}, "invalid": {}}
    for side in (256, 1024):
        image = rng.random((side, side), dtype=np.float64)
        result["float64"][str(side)] = {}
        for name in OPS:
            reference = np.asarray(fullseye.apply(image, name, 0.6, 0.8))
            os.environ["FULLSEYE_FILTERS_BACKEND"] = "native"
            native = np.asarray(fullseye.apply(image, name, 0.6, 0.8))
            result["float64"][str(side)][name] = {
                "max_abs": float(np.max(np.abs(native - reference))),
                "exact_count": int(np.count_nonzero(native == reference)),
                "pixels": int(native.size),
                "dtype": str(native.dtype),
            }
            os.environ["FULLSEYE_FILTERS_BACKEND"] = "python"

        result["float64"][str(side)]["window_sizes"] = {}
        for size in WINDOW_SIZES:
            for name in WINDOW_OPS:
                native_op = "tophat" if name == "gray_tophat" else name
                native = np.asarray(fullseye_native.filters_f64(
                    image, native_op, size, "reflect", "square", 1.0, 1.0, 1.0,
                ))
                reference = _window_reference(image, name, size)
                result["float64"][str(side)]["window_sizes"][f"{name}/{size}"] = {
                    "max_abs": float(np.max(np.abs(native - reference))),
                    "exact_count": int(np.count_nonzero(native == reference)),
                    "pixels": int(native.size),
                }

    image = rng.integers(0, 256, (33, 35), dtype=np.uint8)
    for size in WINDOW_SIZES:
        result["uint8"][str(size)] = {
            "median_max": int(np.max(np.abs(
                fullseye_native.median_u8(image, size).astype(np.int16)
                - ndimage.median_filter(image, size, mode="reflect").astype(np.int16)
            ))),
            "erode_exact": bool(np.array_equal(
                fullseye_native.erode_u8(image, size),
                ndimage.minimum_filter(image, size, mode="reflect"),
            )),
            "dilate_exact": bool(np.array_equal(
                fullseye_native.dilate_u8(image, size),
                ndimage.maximum_filter(image, size, mode="reflect"),
            )),
        }

    sparse = np.zeros((17, 19), dtype=np.float64)
    sparse[8, 9] = 0.75
    result["sparse"] = {}
    for name in OPS:
        os.environ["FULLSEYE_FILTERS_BACKEND"] = "python"
        reference = np.asarray(fullseye.apply(sparse, name, 0.6, 0.8))
        os.environ["FULLSEYE_FILTERS_BACKEND"] = "native"
        native = np.asarray(fullseye.apply(sparse, name, 0.6, 0.8))
        result["sparse"][name] = {
            "max_abs": float(np.max(np.abs(native - reference))),
            "reference_nonzero": int(np.count_nonzero(reference)),
            "native_nonzero": int(np.count_nonzero(native)),
        }

    os.environ["FULLSEYE_FILTERS_BACKEND"] = "native"
    small = np.full((1, 1), 0.37, dtype=np.float64)
    result["constant_1x1"] = {name: float(fullseye.apply(small, name, 0.5, 0.5)[0, 0]) for name in OPS}
    with ThreadPoolExecutor(max_workers=4) as pool:
        calls = list(pool.map(lambda _: fullseye.apply(small, "bilateral", 0.7, 0.3), range(8)))
    result["thread_equal"] = {"bilateral_1x1": bool(all(np.array_equal(calls[0], item) for item in calls[1:]))}
    try:
        fullseye_native.filters_f64(np.array([[np.nan]], dtype=np.float64), "median", 3,
                                    "reflect", "square", 1.0, 1.0, 1.0)
    except (TypeError, ValueError) as error:
        result["invalid"] = {"nan_rejected": True, "message": str(error)}
    else:
        result["invalid"] = {"nan_rejected": False}
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
