"""One-command Rust/Fullseye/OpenCV bake-off.

The parent process runs one child with one rayon worker and one child with the
default rayon pool.  Within each child, native, strict-reference and OpenCV
calls are timed alternately in the same process.  Raw CSV is deliberately
written outside the checkout, as required by NK_COMMON.md.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time

import cv2
import numpy as np
from scipy import ndimage

import fullseye_native as native


ROOT = Path(__file__).resolve().parents[2]
CSV_DIR = Path(r"C:/dev/data/fullseye_improve/native_bakeoff/rust/round2")
CSV_PATH = CSV_DIR / "nkrust_bakeoff_round2.csv"


def scene(height: int, width: int) -> np.ndarray:
    """Deterministic structured image used by every implementation."""
    rng = np.random.default_rng(20261205 + height + width)
    y, x = np.mgrid[:height, :width]
    yy = y / max(1, height - 1)
    xx = x / max(1, width - 1)
    image = 0.12 + 0.28 * xx + 0.18 * yy
    image += 0.27 * np.exp(-((xx - 0.30) ** 2 + (yy - 0.38) ** 2) / 0.018)
    image += 0.20 * (((x // max(1, width // 17) + 2 * (y // max(1, height // 13))) % 2) == 0)
    image += 0.025 * rng.standard_normal((height, width))
    image[: max(1, height // 19), : max(1, width // 23)] = 0.0
    image[-max(1, height // 21):, -max(1, width // 29):] = 1.0
    return np.clip(image, 0.0, 1.0).astype(np.float32)


def _bilateral_reference(x: np.ndarray, diameter: int = 5, sigma_color: float = 0.25,
                         sigma_space: float = 3.01) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    radius = diameter // 2
    output = np.zeros_like(x)
    weights = np.zeros_like(x)
    for dy in range(-radius, radius + 1):
        rows = np.clip(np.arange(x.shape[0]) + dy, 0, x.shape[0] - 1)
        for dx in range(-radius, radius + 1):
            cols = np.clip(np.arange(x.shape[1]) + dx, 0, x.shape[1] - 1)
            shifted = x[np.ix_(rows, cols)]
            spatial = np.exp(-(dx * dx + dy * dy) / (2.0 * sigma_space * sigma_space))
            weight = spatial * np.exp(-((shifted - x) ** 2) / (2.0 * sigma_color * sigma_color))
            output += weight * shifted
            weights += weight
    return output / weights


def _warp_reference(x: np.ndarray, matrix: np.ndarray, order: int) -> np.ndarray:
    matrix = np.asarray(matrix, dtype=np.float64).reshape(-1)
    scipy_matrix = np.array([[matrix[4], matrix[3]], [matrix[1], matrix[0]]])
    offset = np.array([matrix[5], matrix[2]])
    return ndimage.affine_transform(x, scipy_matrix, offset=offset, order=order, mode="reflect")


def strict(op: str, x: np.ndarray, size: int, sigma: float, matrix: np.ndarray) -> np.ndarray:
    """Reference formulas copied from the measured Fullseye contracts."""
    x64 = x.astype(np.float64) / (255.0 if x.dtype == np.uint8 else 1.0)
    if op == "gaussian":
        out = ndimage.gaussian_filter(x64, sigma, mode="reflect")
    elif op == "median":
        out = ndimage.median_filter(x, size, mode="reflect")
        return out.astype(np.uint8)
    elif op == "bilateral":
        out = _bilateral_reference(x64)
    elif op == "erode":
        out = ndimage.minimum_filter(x, size, mode="reflect")
        return out.astype(x.dtype)
    elif op == "dilate":
        out = ndimage.maximum_filter(x, size, mode="reflect")
        return out.astype(x.dtype)
    elif op == "warp_affine":
        out = _warp_reference(x64, matrix, order=3)
    elif op == "warp_affine_fast":
        out = _warp_reference(x64, matrix, order=1)
    elif op == "sobel_mag":
        gx = ndimage.sobel(x64, axis=1, mode="reflect")
        gy = ndimage.sobel(x64, axis=0, mode="reflect")
        out = np.hypot(gx, gy)
        maximum = float(out.max())
        if maximum > 1.0e-8:
            out /= maximum
    else:
        raise ValueError(op)
    if op in {"gaussian", "bilateral", "warp_affine", "warp_affine_fast"} and x.dtype == np.uint8:
        return np.rint(out * 255.0).clip(0, 255).astype(np.uint8)
    return out.astype(np.float32)


def op_calls(op: str, x: np.ndarray, size: int, sigma: float, matrix: np.ndarray):
    is_u8 = x.dtype == np.uint8
    if op == "gaussian":
        native_call = lambda: (native.gaussian_u8(x, sigma) if is_u8 else native.gaussian_f32(x, sigma))
        cv_call = lambda: cv2.GaussianBlur(x, (0, 0), sigmaX=sigma, sigmaY=sigma,
                                           borderType=cv2.BORDER_REFLECT)
    elif op == "median":
        native_call = lambda: native.median_u8(x, size)
        cv_call = lambda: cv2.medianBlur(x, size)
    elif op == "bilateral":
        native_call = lambda: (native.bilateral_u8(x, 5, 0.25, 3.01) if is_u8
                               else native.bilateral_f32(x, 5, 0.25, 3.01))
        cv_call = lambda: cv2.bilateralFilter(x, 5, 25.0 if is_u8 else 0.25, 3.0,
                                              borderType=cv2.BORDER_REPLICATE)
    elif op == "erode":
        native_call = lambda: (native.erode_u8(x, size) if is_u8 else native.erode_f32(x, size))
        cv_call = lambda: cv2.erode(x, np.ones((size, size), np.uint8), borderType=cv2.BORDER_REFLECT)
    elif op == "dilate":
        native_call = lambda: (native.dilate_u8(x, size) if is_u8 else native.dilate_f32(x, size))
        cv_call = lambda: cv2.dilate(x, np.ones((size, size), np.uint8), borderType=cv2.BORDER_REFLECT)
    elif op == "warp_affine":
        native_call = lambda: (native.warp_affine_u8(x, matrix) if is_u8
                               else native.warp_affine_f32(x, matrix))
        cv_call = lambda: cv2.warpAffine(x, matrix.astype(np.float64), (x.shape[1], x.shape[0]),
                                         flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    elif op == "warp_affine_fast":
        native_call = lambda: (native.warp_affine_u8_fast(x, matrix) if is_u8
                               else native.warp_affine_f32_fast(x, matrix))
        cv_call = lambda: cv2.warpAffine(x, matrix.astype(np.float64), (x.shape[1], x.shape[0]),
                                         flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    elif op == "sobel_mag":
        native_call = lambda: native.sobel_mag_u8(x) if is_u8 else native.sobel_mag_f32(x)

        def cv_sobel():
            gx = cv2.Sobel(x, cv2.CV_32F, 1, 0, ksize=3, borderType=cv2.BORDER_REFLECT)
            gy = cv2.Sobel(x, cv2.CV_32F, 0, 1, ksize=3, borderType=cv2.BORDER_REFLECT)
            out = cv2.magnitude(gx, gy)
            maximum = float(out.max())
            return out / maximum if maximum > 1.0e-8 else out

        cv_call = cv_sobel
    else:
        raise ValueError(op)
    return native_call, lambda: strict(op, x, size, sigma, matrix), cv_call


def stats(samples: list[float]) -> tuple[float, float, float, float]:
    values = np.asarray(samples, dtype=np.float64) * 1000.0
    return tuple(float(np.percentile(values, p)) for p in (25, 50, 75, 99))


def measure(op: str, x: np.ndarray, size: int, sigma: float, matrix: np.ndarray,
            repeat: int, mode: str) -> dict[str, object]:
    native_call, strict_call, cv_call = op_calls(op, x, size, sigma, matrix)
    first: list[float] = []
    for call in (native_call, strict_call, cv_call):
        started = time.perf_counter()
        result = call()
        first.append((time.perf_counter() - started) * 1000.0)
        if result.shape != x.shape:
            raise AssertionError(f"{op}: output shape changed from {x.shape} to {result.shape}")
    for _ in range(1):
        native_call(); strict_call(); cv_call()
    native_times: list[float] = []
    strict_times: list[float] = []
    cv_times: list[float] = []
    native_output = strict_output = cv_output = None
    for _ in range(repeat):
        started = time.perf_counter(); native_output = native_call(); native_times.append(time.perf_counter() - started)
        started = time.perf_counter(); strict_output = strict_call(); strict_times.append(time.perf_counter() - started)
        started = time.perf_counter(); cv_output = cv_call(); cv_times.append(time.perf_counter() - started)
    n25, n50, n75, n99 = stats(native_times)
    s25, s50, s75, s99 = stats(strict_times)
    c25, c50, c75, c99 = stats(cv_times)
    native_arr = np.asarray(native_output, dtype=np.float64)
    strict_arr = np.asarray(strict_output, dtype=np.float64)
    cv_arr = np.asarray(cv_output, dtype=np.float64)
    exact_diff = float(np.max(np.abs(native_arr - strict_arr)))
    if x.dtype == np.uint8 and op not in {"sobel_mag"}:
        exact_status = "pass" if exact_diff <= 1.0 else "fail"
    else:
        exact_status = "pass" if exact_diff <= 1.0e-5 else "fail"
    return {
        "mode": mode,
        "rayon_threads": "1" if mode == "single" else "default",
        "op": op,
        "parameter": (f"sigma={sigma:g}" if op == "gaussian" else
                       f"size={size}" if op in {"median", "erode", "dilate"} else
                       "d=5,sc=0.25,ss=3.01" if op == "bilateral" else
                       "cubic/reflect" if op == "warp_affine" else
                       "bilinear/reflect" if op == "warp_affine_fast" else "normalized"),
        "dtype": str(x.dtype),
        "size": f"{x.shape[1]}x{x.shape[0]}",
        "native_first_ms": first[0], "strict_first_ms": first[1], "opencv_first_ms": first[2],
        "native_p25_ms": n25, "native_p50_ms": n50, "native_p75_ms": n75, "native_p99_ms": n99,
        "strict_p25_ms": s25, "strict_p50_ms": s50, "strict_p75_ms": s75, "strict_p99_ms": s99,
        "opencv_p25_ms": c25, "opencv_p50_ms": c50, "opencv_p75_ms": c75, "opencv_p99_ms": c99,
        "native_over_strict_p50": n50 / s50 if s50 else "",
        "native_over_opencv_p50": n50 / c50 if c50 else "",
        "native_over_strict_q1": n25 / s25 if s25 else "",
        "native_over_strict_q3": n75 / s75 if s75 else "",
        "native_over_opencv_q1": n25 / c25 if c25 else "",
        "native_over_opencv_q3": n75 / c75 if c75 else "",
        "max_abs_native_strict": exact_diff,
        "native_sha256": hashlib.sha256(np.asarray(native_output).tobytes()).hexdigest(),
        "exact_status": exact_status,
    }


def run_child(mode: str, repeat: int) -> list[dict[str, object]]:
    if mode == "single":
        os.environ["RAYON_NUM_THREADS"] = "1"
        cv2.setNumThreads(1)
    else:
        os.environ.pop("RAYON_NUM_THREADS", None)
    rows: list[dict[str, object]] = []
    for height, width in ((480, 640), (1080, 1920)):
        f32 = scene(height, width)
        u8 = np.rint(f32 * 255.0).astype(np.uint8)
        matrix = np.array([[0.98, 0.10, -0.7], [-0.08, 1.02, 0.45]], dtype=np.float64)
        cases = [
            ("gaussian", u8, 3, 1.0), ("gaussian", f32, 3, 1.0),
            ("gaussian", u8, 3, 3.0), ("gaussian", f32, 3, 3.0),
            ("median", u8, 3, 1.0), ("median", u8, 5, 1.0),
            ("bilateral", u8, 5, 1.0), ("bilateral", f32, 5, 1.0),
            ("erode", u8, 3, 1.0), ("erode", u8, 7, 1.0), ("erode", u8, 15, 1.0),
            ("dilate", u8, 3, 1.0), ("dilate", u8, 7, 1.0), ("dilate", u8, 15, 1.0),
            ("warp_affine", u8, 3, 1.0), ("warp_affine", f32, 3, 1.0),
            ("warp_affine_fast", u8, 3, 1.0), ("warp_affine_fast", f32, 3, 1.0),
            ("sobel_mag", u8, 3, 1.0),
        ]
        for op, image, size, sigma in cases:
            print(f"{mode} {op} {image.dtype} {width}x{height}", flush=True)
            rows.append(measure(op, image, size, sigma, matrix, repeat, mode))
    return rows


def write_csv(rows: list[dict[str, object]]) -> None:
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    keys = sorted({key for row in rows for key in row})
    with CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {CSV_PATH}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--child", choices=("single", "default"))
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    if args.child:
        rows = run_child(args.child, args.repeat)
        # A child writes a temporary CSV; the parent combines both measured runs.
        temp = CSV_DIR / f"nkrust_bakeoff_{args.child}.csv"
        CSV_DIR.mkdir(parents=True, exist_ok=True)
        keys = sorted({key for row in rows for key in row})
        with temp.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=keys)
            writer.writeheader(); writer.writerows(rows)
        return 0
    all_rows: list[dict[str, object]] = []
    for mode in ("single", "default"):
        env = os.environ.copy()
        if mode == "single":
            env["RAYON_NUM_THREADS"] = "1"
            env["OMP_NUM_THREADS"] = "1"
            env["MKL_NUM_THREADS"] = "1"
            env["NUMBA_NUM_THREADS"] = "1"
        else:
            env.pop("RAYON_NUM_THREADS", None)
        command = [sys.executable, str(Path(__file__).resolve()), "--child", mode,
                   "--repeat", str(args.repeat)]
        completed = subprocess.run(command, cwd=ROOT, env=env, check=False)
        if completed.returncode:
            return completed.returncode
        child_path = CSV_DIR / f"nkrust_bakeoff_{mode}.csv"
        with child_path.open(newline="", encoding="utf-8") as handle:
            all_rows.extend(csv.DictReader(handle))
    write_csv(all_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
