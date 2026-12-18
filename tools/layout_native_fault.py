#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Stress the native layout DLL in fresh processes and compare every result with NumPy.

native layout DLL を fresh process で stress し、全結果を NumPy と比較する。
"""
from __future__ import annotations

import argparse
import gc
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LAYOUTS = ("keys64", "csr64", "csr32", "csr16", "aos32", "aos64", "aosrow32",
           "coo32", "runimg32", "runimg16")
OPS = ("union", "difference", "dilate", "erode", "opening", "closing")


def masks(shape: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """Return non-empty structured masks for every morphology result.

    全ての形態演算結果が空にならない、構造を持つ二枚の mask を返す。
    """
    height, width = shape
    a = np.zeros(shape, dtype=bool)
    b = np.zeros(shape, dtype=bool)
    margin = max(8, min(height, width) // 16)
    a[margin:height - margin, margin:width * 3 // 5] = True
    a[height // 4:height * 3 // 4, width * 2 // 3:width - margin] = True
    b[margin * 2:height - margin, width // 5:width * 4 // 5] = True
    b[height // 3:height * 2 // 3, margin:width // 3] = True
    return a, b


def numpy_reference(mask_a: np.ndarray, mask_b: np.ndarray) -> dict[str, np.ndarray]:
    """Calculate the established NumPy-path reference, never a hand-written expected image.

    手書きの期待画像ではなく、確立済み NumPy 経路で reference を計算する。
    """
    from realrun import RunSet, closing, difference, dilate, disc, erode, opening, union

    se = disc(3, exact=True)
    a = RunSet.from_dense(mask_a, quantum=1.0 / 256.0, native="off")
    b = RunSet.from_dense(mask_b, quantum=1.0 / 256.0, native="off")
    return {
        "union": union(a, b, native="off").to_dense(native="off"),
        "difference": difference(a, b, native="off").to_dense(native="off"),
        "dilate": dilate(a, se, native="off").to_dense(native="off"),
        "erode": erode(a, se, native="off").to_dense(native="off"),
        "opening": opening(a, se, native="off").to_dense(native="off"),
        "closing": closing(a, se, native="off").to_dense(native="off"),
    }


def layout_outputs(mask_a: np.ndarray, mask_b: np.ndarray, layout: str) -> dict[str, np.ndarray]:
    """Run all layout operations for one storage form and return dense output arrays.

    一つの storage form の全 layout 演算を実行し、dense 出力配列を返す。
    """
    from realrun import _layouts, disc

    _layouts.LATTICE_UPP = 256
    a = _layouts.from_dense(mask_a, layout)
    b = _layouts.from_dense(mask_b, layout)
    program, pad = _layouts.program(disc(3, exact=True), a.upp, 1)
    out = {
        "union": _layouts.setop(a, b, 0),
        "difference": _layouts.setop(a, b, 2),
        "dilate": _layouts.morph(a, program, pad, False),
        "erode": _layouts.morph(a, program, pad, True),
    }
    opened = _layouts.morph(a, program, pad, True)
    out["opening"] = _layouts.morph(opened, program, pad, False)
    closed = _layouts.morph(a, program, pad, False)
    out["closing"] = _layouts.morph(closed, program, pad, True)
    return {operation: _layouts.to_dense(value) for operation, value in out.items()}


def check_once(shape: tuple[int, int]) -> dict[str, int]:
    """Assert bit-exact agreement for all layouts and operations.

    全 layout・全演算で bit 完全一致を assert する。
    """
    mask_a, mask_b = masks(shape)
    reference = numpy_reference(mask_a, mask_b)
    counts: dict[str, int] = {operation: 0 for operation in OPS}
    for layout in LAYOUTS:
        actual = layout_outputs(mask_a, mask_b, layout)
        for operation in OPS:
            mismatch = int(np.count_nonzero(actual[operation] != reference[operation]))
            if mismatch:
                raise AssertionError(f"{layout} {operation}: {mismatch} mismatched pixels")
            counts[operation] += 1
    return counts


def child(shape: tuple[int, int]) -> int:
    """Execute one checked child trial and emit a machine-readable result.

    一回の検証済み child trial を実行し、機械可読結果を出力する。
    """
    counts = check_once(shape)
    print(json.dumps({"ok": True, "shape": list(shape), "layouts": len(LAYOUTS),
                      "checks": counts}, sort_keys=True))
    return 0


def classify(returncode: int, output: str) -> str:
    """Classify a failed child without treating a fault as a numerical mismatch.

    fault を数値不一致として混同しないよう、失敗 child を分類する。
    """
    lower = output.lower()
    if "access violation" in lower or returncode in (-1073741819, 3221225477):
        return "access_violation"
    if "mismatched pixels" in lower or "assertionerror" in lower:
        return "wrong_result"
    if returncode == -1:
        return "timeout"
    return "other_failure"


def fresh_processes(library: Path, trials: int, threads: int, shape: tuple[int, int],
                    timeout: float) -> int:
    """Run checked trials in independent processes and print their complete classification.

    独立 process で検証 trial を走らせ、完全な分類結果を出力する。
    """
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    env["FULLSEYE_NO_SHORTCUTS"] = "1"
    env["REALRUN_LAYOUTS_LIB"] = str(library)
    for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMBA_NUM_THREADS",
                 "OPENBLAS_NUM_THREADS"):
        env[name] = str(threads)
    command = [sys.executable, "-P", "-B", str(Path(__file__).resolve()), "--child",
               "--shape", f"{shape[0]},{shape[1]}"]
    records: list[dict[str, Any]] = []
    for trial in range(1, trials + 1):
        try:
            run = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True,
                                 timeout=timeout, check=False)
            combined = (run.stdout + "\n" + run.stderr).strip()
            ok = run.returncode == 0 and '"ok": true' in run.stdout.lower()
            records.append({"trial": trial, "returncode": run.returncode, "ok": ok,
                            "kind": "ok" if ok else classify(run.returncode, combined),
                            "output": combined[-2000:]})
        except subprocess.TimeoutExpired as exc:
            text = ((exc.stdout or "") + "\n" + (exc.stderr or ""))
            records.append({"trial": trial, "returncode": -1, "ok": False,
                            "kind": "timeout", "output": text[-2000:]})
    summary: dict[str, Any] = {"library": str(library), "threads_env": threads,
                               "trials": trials, "shape": list(shape), "records": records}
    summary["successes"] = sum(record["ok"] for record in records)
    summary["failures"] = trials - summary["successes"]
    summary["kinds"] = {kind: sum(record["kind"] == kind for record in records)
                        for kind in ("ok", "access_violation", "wrong_result", "timeout",
                                     "other_failure")}
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if not summary["failures"] else 1


def activate_library(path: Path) -> None:
    """Switch the process-local ctypes handle to a specific layout DLL.

    process 内の ctypes handle を指定した layout DLL へ切り替える。
    """
    from realrun import _layouts

    gc.collect()
    _layouts._LIB.clear()
    os.environ["REALRUN_LAYOUTS_LIB"] = str(path)
    _layouts.set_threads(1)


def speed(native: Path, portable: Path, repeats: int) -> int:
    """Alternate both DLLs in one process and compare seven-run timing distributions.

    同一 process で二つの DLL を交互に走らせ、seven-run の時間分布を比較する。
    """
    result: dict[str, Any] = {"repeats": repeats, "order": "alternating native/portable"}
    for size in (256, 1024):
        mask_a, mask_b = masks((size, size))
        reference = numpy_reference(mask_a, mask_b)
        timings: dict[str, list[float]] = {"native": [], "portable": []}
        libraries = {"native": native, "portable": portable}
        for round_index in range(repeats):
            order = ("native", "portable") if round_index % 2 == 0 else ("portable", "native")
            for variant in order:
                activate_library(libraries[variant])
                started = time.perf_counter_ns()
                actual = layout_outputs(mask_a, mask_b, "keys64")
                elapsed_ms = (time.perf_counter_ns() - started) / 1_000_000.0
                for operation in OPS:
                    if not np.array_equal(actual[operation], reference[operation]):
                        raise AssertionError(f"{size} {variant} {operation} mismatch")
                timings[variant].append(elapsed_ms)
        native_median = statistics.median(timings["native"])
        portable_median = statistics.median(timings["portable"])
        result[str(size)] = {"checks": list(OPS), "native_ms": timings["native"],
                             "portable_ms": timings["portable"],
                             "native_median_ms": native_median,
                             "portable_median_ms": portable_median,
                             "native_over_portable": native_median / portable_median}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


def parse_shape(value: str) -> tuple[int, int]:
    """Parse ``HEIGHT,WIDTH`` and reject invalid dimensions.

    ``HEIGHT,WIDTH`` を parse し、不正な dimension を拒否する。
    """
    try:
        height, width = (int(part) for part in value.split(",", 1))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("shape must be HEIGHT,WIDTH") from exc
    if height < 16 or width < 16:
        raise argparse.ArgumentTypeError("shape dimensions must be at least 16")
    return height, width


def main(argv: list[str] | None = None) -> int:
    """Run the selected child, fresh-process, or same-process speed mode.

    指定された child、fresh-process、または同一 process speed mode を実行する。
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--library", type=Path, help="native layout DLL for fresh-process trials")
    parser.add_argument("--portable-library", type=Path,
                        help="portable layout DLL for --speed")
    parser.add_argument("--trials", type=int, default=10)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--shape", type=parse_shape, default=(128, 256))
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--child", action="store_true")
    parser.add_argument("--speed", action="store_true")
    args = parser.parse_args(argv)
    if args.trials < 1 or args.threads < 1 or args.timeout <= 0:
        parser.error("--trials, --threads, and --timeout must be positive")
    if args.child:
        return child(args.shape)
    if args.speed:
        if not args.library or not args.portable_library:
            parser.error("--speed needs --library and --portable-library")
        return speed(args.library.resolve(), args.portable_library.resolve(), args.trials)
    if not args.library:
        parser.error("--library is required unless --child is used")
    return fresh_processes(args.library.resolve(), args.trials, args.threads, args.shape, args.timeout)


if __name__ == "__main__":
    raise SystemExit(main())
