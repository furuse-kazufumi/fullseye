"""Measure SPD7 filter backends with a deterministic, same-process bake-off / 同一プロセスで測定する。

Run with the Rust venv, for example::

    py -3.11 tools/bench_spd7.py --sizes 256 1024

The benchmark alternates backend order across seven measured rounds, keeps the
input fixed, and reports median/minimum milliseconds plus a finite-output
checksum.  OpenCV is a speed comparator, not an exact-contract oracle.
"""

from __future__ import annotations

import argparse
import json
import os
import time

import cv2
import numpy as np

import fullseye


OPS = (
    "median", "gdilate", "gerode", "gopen", "gclose", "bothat",
    "gray_tophat", "mean_box", "gauss_filter", "bilateral", "unsharp",
)
A, B = 0.6, 0.4


def _size(a: float) -> int:
    return (3, 5, 7, 9)[min(3, int(a * 4))]


def _opencv(name: str, x: np.ndarray) -> np.ndarray:
    k = _size(A)
    if name == "median":
        return cv2.medianBlur(np.rint(x * 255).clip(0, 255).astype(np.uint8), k).astype(np.float64) / 255.0
    if name == "gauss_filter":
        return cv2.GaussianBlur(x, (0, 0), 0.3 + 2.7 * A)
    if name == "mean_box":
        return cv2.blur(x, (k, k))
    if name == "bilateral":
        return cv2.bilateralFilter(x.astype(np.float32), 5, 0.05 + 0.4 * B, 1.0 + 3.0 * A).astype(np.float64)
    se = np.ones((k, k), np.uint8)
    if name == "gerode":
        return cv2.erode(x, se)
    if name == "gdilate":
        return cv2.dilate(x, se)
    if name == "gopen":
        return cv2.morphologyEx(x, cv2.MORPH_OPEN, se)
    if name == "gclose":
        return cv2.morphologyEx(x, cv2.MORPH_CLOSE, se)
    if name == "gray_tophat":
        y = cv2.morphologyEx(x, cv2.MORPH_TOPHAT, se)
        m = float(np.max(np.abs(y)))
        return y / m if m > 1e-8 else y
    if name == "bothat":
        y = cv2.morphologyEx(x, cv2.MORPH_BLACKHAT, se)
        m = float(np.max(np.abs(y)))
        return y / m if m > 1e-8 else y
    if name == "unsharp":
        blur = cv2.GaussianBlur(x, (0, 0), 0.5 + 1.5 * B)
        return np.clip(x + 1.5 * A * (x - blur), 0.0, 1.0)
    raise KeyError(name)


def _call(backend: str, name: str, x: np.ndarray) -> np.ndarray:
    if backend == "opencv":
        return _opencv(name, x)
    os.environ["FULLSEYE_FILTERS_BACKEND"] = "python" if backend == "python" else "native"
    return np.asarray(fullseye.apply(x, name, A, B), dtype=np.float64)


def _measure_all(name: str, x: np.ndarray, rounds: int) -> dict[str, dict[str, object]]:
    backends = ("python", "rust", "opencv")
    for backend in backends:
        _call(backend, name, x)  # warm-up
    samples = {backend: [] for backend in backends}
    checksums = {backend: [] for backend in backends}
    for round_index in range(rounds):
        order = backends[round_index % len(backends):] + backends[:round_index % len(backends)]
        for backend in order:
            start = time.perf_counter()
            y = _call(backend, name, x)
            samples[backend].append((time.perf_counter() - start) * 1000.0)
            checksums[backend].append((float(np.sum(y)), float(np.std(y)), int(np.count_nonzero(y))))
    result = {}
    for backend in backends:
        if len(set(checksums[backend])) != 1:
            raise AssertionError("non-deterministic output: %s/%s" % (backend, name))
        result[backend] = {
            "median_ms": float(np.median(samples[backend])),
            "min_ms": float(np.min(samples[backend])),
            "q25_ms": float(np.percentile(samples[backend], 25)),
            "q75_ms": float(np.percentile(samples[backend], 75)),
            "checksum": checksums[backend][0],
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", nargs="+", type=int, default=[256, 1024])
    parser.add_argument("--rounds", type=int, default=7)
    args = parser.parse_args()
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"
    os.environ["NUMBA_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    rng = np.random.default_rng(1208)
    report = {"seed": 1208, "rounds": args.rounds, "a": A, "b": B, "sizes": {}}
    for side in args.sizes:
        x = rng.random((side, side), dtype=np.float64)
        report["sizes"][str(side)] = {}
        for name in OPS:
            report["sizes"][str(side)][name] = _measure_all(name, x, args.rounds)
    print(json.dumps(report, separators=(",", ":")))


if __name__ == "__main__":
    main()
