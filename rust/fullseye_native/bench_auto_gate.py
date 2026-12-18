"""Build the measured native auto-route ledger / native 自動経路の実測台帳を作る。

The decisive boundary matches VSPD1: a direct Python/NumPy/SciPy core and a
direct Rust core both return the public output type. Resolver, validation,
and route-ledger overhead are outside both sides of the comparison.
判定境界は VSPD1 と同じで、Python/NumPy/SciPy の核と Rust の核を直接呼び、
どちらも公開出力型まで含める。名前解決・入口検査・台帳参照は両側から外す。
"""

from __future__ import annotations

import argparse
import gc
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Thread limits must be fixed before importing NumPy, SciPy, or the Rust wheel.
# 数値 library と Rayon の thread 数は、それらを import する前に固定する。
THREAD_ENV = (
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMBA_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "RAYON_NUM_THREADS",
)
ALL_DEFAULT_PROFILE = "--all-default-profile" in sys.argv
for _thread_name in THREAD_ENV:
    if ALL_DEFAULT_PROFILE:
        os.environ.pop(_thread_name, None)
    else:
        os.environ[_thread_name] = "1"

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import featmatch as fm
import fullseye_native
import ops
from native_gate import (
    BUCKET_SPECS,
    NATIVE_RATIO_LIMIT,
    REPRESENTATIVE_BUCKETS,
)


FILTERS = (
    "median",
    "gdilate",
    "gerode",
    "gopen",
    "gclose",
    "bothat",
    "tophat",
    "mean_box",
    "gauss_filter",
    "bilateral",
    "unsharp",
)
FEATURES = ("features_sift", "features_orb", "features_match")
FILTER_A, FILTER_B = 0.6, 0.4
EXPLICIT_FLOAT_ATOL = 1e-9
RAW_FILTER_FN = {
    "median": ops._median,
    "gdilate": ops._dilate_g,
    "gerode": ops._erode_g,
    "gopen": ops._open_g,
    "gclose": ops._close_g,
    "bothat": ops._bothat,
    "tophat": ops._tophat,
    "mean_box": ops._mean_box,
    "gauss_filter": ops._gaussian,
    "bilateral": ops._bilateral,
    "unsharp": ops._unsharp,
}


def stats(values: list[float]) -> dict[str, float | int | list[float]]:
    """Summarize per-call samples / 1 呼び出し当たりの標本を要約する。"""
    samples = np.asarray(values, dtype=np.float64)
    q1 = float(np.percentile(samples, 25))
    q3 = float(np.percentile(samples, 75))
    return {
        "n": int(samples.size),
        "min_s": float(np.min(samples)),
        "q1_s": q1,
        "median_s": float(np.median(samples)),
        "q3_s": q3,
        "iqr_s": q3 - q1,
        "max_s": float(np.max(samples)),
        "samples_s": [float(value) for value in samples],
    }


def _calibrate(fn, target_s: float, max_repeat: int) -> int:
    """Choose a bounded repeat count / 上限つきの反復回数を決める。"""
    started = time.perf_counter()
    fn()
    elapsed = max(time.perf_counter() - started, 1e-9)
    repeat = 1
    while elapsed * repeat < target_s and repeat < max_repeat:
        repeat *= 2
    return min(repeat, max_repeat)


def alternating(functions: dict[str, object], rounds: int, *, target_s: float,
                max_repeat: int, warmups: int = 2) -> dict[str, dict]:
    """Measure routes in rotating order / 同一 process で順序を回転して測る。

    Two routes run AB, BA, AB, ...; more routes use the same Latin rotation.
    Each stored sample is seconds per invocation after independent calibration.
    2 経路なら AB, BA, AB, ... とし、各標本は 1 呼び出し当たりの秒数に直す。
    """
    if rounds < 9:
        raise ValueError("--rounds must be at least 9")
    names = list(functions)
    if len(names) < 2:
        raise ValueError("alternating measurement needs at least two routes")
    for _ in range(warmups):
        for name in names:
            functions[name]()
    repeats = {
        name: _calibrate(functions[name], target_s, max_repeat)
        for name in names
    }
    samples = {name: [] for name in names}
    orders = []
    for round_index in range(rounds):
        offset = round_index % len(names)
        order = names[offset:] + names[:offset]
        orders.append(order)
        for name in order:
            started = time.perf_counter()
            for _ in range(repeats[name]):
                functions[name]()
            samples[name].append((time.perf_counter() - started) / repeats[name])
    return {
        name: {"repeat": repeats[name], **stats(samples[name])}
        for name in names
    } | {"_orders": orders}


def machine_info() -> dict:
    """Capture the measurement environment / 測定環境を記録する。"""
    info = {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "python": sys.version,
        "executable": sys.executable,
        "numpy": np.__version__,
        "fullseye_native": importlib.metadata.version("fullseye-native"),
        "rayon_num_threads": os.environ.get("RAYON_NUM_THREADS", "default"),
        "omp_num_threads": os.environ.get("OMP_NUM_THREADS"),
        "mkl_num_threads": os.environ.get("MKL_NUM_THREADS"),
        "numba_num_threads": os.environ.get("NUMBA_NUM_THREADS"),
        "openblas_num_threads": os.environ.get("OPENBLAS_NUM_THREADS"),
    }
    try:
        import scipy

        info["scipy"] = scipy.__version__
    except Exception as error:  # pragma: no cover - diagnostic metadata only
        info["scipy"] = f"{type(error).__name__}: {error}"
    return info


def source_commit() -> str:
    """Return the measured checkout revision / 測定した checkout の revision を返す。"""
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, timeout=5
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return "not recorded"


def parity_arrays(left, right, *, atol: float = 0.0) -> dict:
    """Count exact and tolerated differences / 厳密差と許容差を数える。"""
    a, b = np.asarray(left), np.asarray(right)
    if a.shape != b.shape:
        return {
            "ok": False,
            "strict_exact": False,
            "within_tolerance": False,
            "shape_a": list(a.shape),
            "shape_b": list(b.shape),
        }
    if a.size:
        delta = np.abs(a.astype(np.float64) - b.astype(np.float64))
        max_abs = float(np.max(delta))
        different = int(np.count_nonzero(delta))
    else:
        max_abs = 0.0
        different = 0
    strict_exact = bool(a.dtype == b.dtype and np.array_equal(a, b))
    within_tolerance = bool(np.allclose(a, b, rtol=0.0, atol=atol))
    return {
        "ok": strict_exact,
        "strict_exact": strict_exact,
        "within_tolerance": within_tolerance,
        "atol": float(atol),
        "shape_a": list(a.shape),
        "shape_b": list(b.shape),
        "dtype_a": str(a.dtype),
        "dtype_b": str(b.dtype),
        "max_abs": max_abs,
        "nonzero": different,
    }


def feature_parity(left: dict, right: dict) -> dict:
    """Check every public feature-table field / 公開 feature 表の全 field を調べる。"""
    fields = ("xy", "scale", "angle", "response", "octave", "descriptors")
    checks = {}
    for field in fields:
        value = np.asarray(left[field])
        atol = EXPLICIT_FLOAT_ATOL if value.dtype.kind == "f" else 0.0
        checks[field] = parity_arrays(value, right[field], atol=atol)
    nonempty = len(left["xy"]) > 0 and len(right["xy"]) > 0
    strict_exact = bool(nonempty and len(left["xy"]) == len(right["xy"]) and
                        all(row["strict_exact"] for row in checks.values()))
    within_tolerance = bool(nonempty and len(left["xy"]) == len(right["xy"]) and
                            all(row["within_tolerance"] for row in checks.values()))
    return {
        "ok": strict_exact,
        "strict_exact": strict_exact,
        "within_tolerance": within_tolerance,
        "tolerance_budget": "absolute 1e-9 for floating fields; exact for integer/descriptors",
        "n_left": int(len(left["xy"])),
        "n_right": int(len(right["xy"])),
        "fields": checks,
    }


def match_parity(left: dict, right: dict) -> dict:
    """Check public match arrays / 公開 match 配列を全て調べる。"""
    checks = {
        field: parity_arrays(left[field], right[field], atol=0.0)
        for field in ("idx", "distance", "ratio_value")
    }
    strict_exact = bool(left["idx"].shape == right["idx"].shape and
                        all(row["strict_exact"] for row in checks.values()))
    return {
        "ok": strict_exact,
        "strict_exact": strict_exact,
        "within_tolerance": strict_exact,
        "n_left": int(len(left["idx"])),
        "n_right": int(len(right["idx"])),
        "fields": checks,
    }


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


def native_filter(op: str, image: np.ndarray) -> np.ndarray:
    """Call the direct Rust filter core / Rust filter の核を直接呼ぶ。"""
    size = _size(FILTER_A)
    border = "reflect"
    shape = "square"
    sigma = 1.0
    sigma_color = 1.0
    sigma_space = 1.0
    if op in {"median", "mean_box"}:
        border = _border(FILTER_B)
    elif op == "gauss_filter":
        sigma = 0.3 + 2.7 * FILTER_A
        border = _border(FILTER_B)
    elif op == "bilateral":
        size = 5
        sigma_color = 0.05 + 0.4 * FILTER_B
        sigma_space = 1.0 + 3.0 * FILTER_A
    elif op == "unsharp":
        sigma = 0.5 + 1.5 * FILTER_B
        sigma_color = 1.5 * FILTER_A
    elif op in {"gerode", "gdilate", "gopen", "gclose"}:
        shape = _shape(FILTER_B)
    result = fullseye_native.filters_f64(
        np.asarray(image, dtype=np.float64),
        op,
        size,
        border,
        shape,
        sigma,
        sigma_color,
        sigma_space,
    )
    return np.asarray(result, dtype=np.float64)


def filter_image(height: int, width: int, seed: int) -> np.ndarray:
    """Make the VSPD1 square input and deterministic extensions / VSPD1 入力を作る。"""
    actual_seed = 130_000 + height if height == width else seed + 101 * height + width
    rng = np.random.default_rng(actual_seed)
    return np.ascontiguousarray(rng.random((height, width)), dtype=np.float64)


def feature_image(height: int, width: int, seed: int) -> np.ndarray:
    """Make the VSPD1 textured feature input / VSPD1 の texture 入力を作る。"""
    scale = min(height, width)
    actual_seed = 131_000 + height if height == width else seed + 103 * height + width
    rng = np.random.default_rng(actual_seed)
    yy, xx = np.mgrid[:height, :width]
    image = (
        0.33 * np.sin(2.0 * np.pi * xx / max(13.0, scale / 17.0))
        + 0.27 * np.cos(2.0 * np.pi * yy / max(17.0, scale / 11.0))
        + 0.18 * np.sin(2.0 * np.pi * (xx + yy) / max(19.0, scale / 8.0))
        + 0.04 * rng.standard_normal((height, width))
    )
    for _ in range(12):
        cy, cx = rng.uniform(0, height), rng.uniform(0, width)
        radius = rng.uniform(scale / 80.0, scale / 20.0)
        image += rng.uniform(-0.5, 0.5) * np.exp(
            -((yy - cy) ** 2 + (xx - cx) ** 2) / (2 * radius**2)
        )
    image -= image.min()
    image /= image.max() if image.max() else 1.0
    return np.ascontiguousarray(image, dtype=np.float64)


def make_feature_table(height: int, width: int, kind: str, seed: int) -> tuple[dict, dict]:
    """Make the non-vacuous VSPD1 matcher tables / VSPD1 の非空 matcher 表を作る。"""
    rng = np.random.default_rng(seed)
    n = 256
    if height == width:
        xy = rng.uniform(0.0, float(height), size=(n, 2))
    else:
        xy = np.column_stack((rng.uniform(0.0, width, n), rng.uniform(0.0, height, n)))
    if kind == "float":
        descriptors = rng.normal(size=(n, 128)).astype(np.float32)
        descriptors /= np.maximum(np.linalg.norm(descriptors, axis=1, keepdims=True), 1e-12)
        other = descriptors.astype(np.float64) + rng.normal(scale=2e-4, size=descriptors.shape)
        other = other.astype(np.float32)
        descriptor_kind = "float"
    else:
        descriptors = rng.integers(0, 256, size=(n, 32), dtype=np.uint8)
        other = descriptors.copy()
        other[:, :2] ^= rng.integers(0, 256, size=(n, 2), dtype=np.uint8)
        descriptor_kind = "binary"

    def table(values, points):
        return {
            "kind": "features",
            "detector": "auto_gate",
            "xy": points.astype(np.float64),
            "scale": np.ones(n, dtype=np.float64),
            "angle": np.zeros(n, dtype=np.float64),
            "response": np.linspace(1.0, 0.0, n, dtype=np.float64),
            "octave": np.zeros(n, dtype=int),
            "descriptors": values,
            "descriptor_kind": descriptor_kind,
            "image_shape": (height, width),
        }

    shifted = xy + rng.normal(scale=0.05, size=xy.shape)
    return table(descriptors, xy), table(other, shifted)


def measure_pair(python, native, rounds: int, *, target_s: float,
                 max_repeat: int, warmups: int = 2) -> tuple[dict, dict, float, list]:
    """Measure direct cores and return native/Python / 核を測り native/Python を返す。"""
    measured = alternating(
        {"python": python, "native": native},
        rounds,
        target_s=target_s,
        max_repeat=max_repeat,
        warmups=warmups,
    )
    ratio = measured["native"]["median_s"] / measured["python"]["median_s"]
    return measured["python"], measured["native"], float(ratio), measured["_orders"]


def row_for(py_stats, native_stats, ratio, parity, orders) -> dict:
    """Build one measured row / 実測 row を作る。"""
    paired_ratios = [
        native / python
        for python, native in zip(py_stats["samples_s"], native_stats["samples_s"])
    ]
    return {
        "python": py_stats,
        "native": native_stats,
        "ratio": ratio,
        "ratio_orientation": "candidate/reference (native/Python)",
        "ratio_range": {
            "method": "per-round native/Python ratios from the alternating samples",
            "min": float(min(paired_ratios)),
            "max": float(max(paired_ratios)),
        },
        "parity": parity,
        "measurement_order": orders,
    }


def _apply_default_decisions(operators: dict[str, dict]) -> list[str]:
    """Apply the fixed two-size exact gate / 2 size の厳密 gate を適用する。"""
    eligible_ops = []
    for op, rows in operators.items():
        representative = [rows.get(bucket) for bucket in REPRESENTATIVE_BUCKETS]
        eligible = bool(all(
            isinstance(row, dict)
            and (row.get("parity") or {}).get("strict_exact") is True
            and float(row["ratio"]) < NATIVE_RATIO_LIMIT
            for row in representative
        ))
        if eligible:
            eligible_ops.append(op)
        for row in rows.values():
            exact_and_fast_here = bool(
                (row.get("parity") or {}).get("strict_exact") is True
                and float(row["ratio"]) < NATIVE_RATIO_LIMIT
            )
            row["default_gate"] = {
                "representative_exact_and_fast": eligible,
                "bucket_exact_and_fast": exact_and_fast_here,
            }
            row["decision"] = "native" if eligible and exact_and_fast_here else "python"
    return sorted(eligible_ops)


def main(output: Path, rounds: int, include_4096: bool, seed: int,
         representative_only: bool = False) -> None:
    """Run and write the deterministic benchmark structure / 実測台帳を書く。"""
    if rounds < 9:
        raise ValueError("--rounds must be at least 9")
    os.environ["FULLSEYE_FAST"] = "0"
    specs = [spec for spec in BUCKET_SPECS if include_4096 or spec[0] != "4096x4096"]
    if representative_only:
        specs = [spec for spec in specs if spec[0] in REPRESENTATIVE_BUCKETS]
    operators = {op: {} for op in (*FILTERS, *FEATURES)}

    saved_try = ops._try_native_filter
    ops._try_native_filter = lambda name, value, a, b: None
    try:
        for bucket, height, width in specs:
            image = filter_image(height, width, seed)
            for op in FILTERS:
                python = lambda op=op, image=image: RAW_FILTER_FN[op](image, FILTER_A, FILTER_B)
                native = lambda op=op, image=image: native_filter(op, image)
                parity = parity_arrays(python(), native(), atol=EXPLICIT_FLOAT_ATOL)
                py_stats, native_stats, ratio, orders = measure_pair(
                    python, native, rounds, target_s=0.0035, max_repeat=64
                )
                operators[op][bucket] = row_for(py_stats, native_stats, ratio, parity, orders)

            fimage = feature_image(height, width, seed)
            for detector, python_fn, native_fn in (
                ("features_sift", fm._features_sift_python, fm._features_sift_native),
                ("features_orb", fm._features_orb_python, fm._features_orb_native),
            ):
                python = lambda fn=python_fn, image=fimage: fn(image)
                native = lambda fn=native_fn, image=fimage: fn(image)
                parity = feature_parity(python(), native())
                py_stats, native_stats, ratio, orders = measure_pair(
                    python, native, rounds, target_s=0.001, max_repeat=1, warmups=1
                )
                operators[detector][bucket] = row_for(
                    py_stats, native_stats, ratio, parity, orders
                )

            match_python, match_native, match_cases = [], [], {}
            for case_index, kind in enumerate(("float", "binary")):
                match_seed = (
                    132_000 + height + case_index
                    if height == width
                    else 132_000 + 101 * height + width + case_index
                )
                first, second = make_feature_table(height, width, kind, seed=match_seed)
                python = lambda first=first, second=second: fm._features_match_python(
                    first, second, ratio=0.8, mutual=True
                )
                native = lambda first=first, second=second: fm._features_match_native(
                    first, second, ratio=0.8, mutual=True
                )
                parity = match_parity(python(), native())
                py_stats, native_stats, ratio, orders = measure_pair(
                    python, native, rounds, target_s=0.0035, max_repeat=32
                )
                match_python.extend(py_stats["samples_s"])
                match_native.extend(native_stats["samples_s"])
                match_cases[kind] = row_for(py_stats, native_stats, ratio, parity, orders)
            parity = {
                "ok": all(case["parity"]["strict_exact"] for case in match_cases.values()),
                "strict_exact": all(
                    case["parity"]["strict_exact"] for case in match_cases.values()
                ),
                "within_tolerance": all(
                    case["parity"]["within_tolerance"] for case in match_cases.values()
                ),
                "cases": {kind: case["parity"] for kind, case in match_cases.items()},
            }
            combined_python = stats(match_python)
            combined_native = stats(match_native)
            ratio = float(np.median([case["ratio"] for case in match_cases.values()]))
            operators["features_match"][bucket] = {
                **row_for(combined_python, combined_native, ratio, parity, []),
                "cases": match_cases,
                "public_parameters": {"ratio": 0.8, "mutual": True, "max_distance": None},
            }
            print(f"completed {bucket}", flush=True)
            del image, fimage
            gc.collect()
    finally:
        ops._try_native_filter = saved_try

    default_auto = _apply_default_decisions(operators)
    ledger = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_commit": source_commit(),
        "profile_id": "all_default" if ALL_DEFAULT_PROFILE else "numerical_1_rayon_1",
        "policy": {
            "ratio_orientation": "candidate/reference (native/Python)",
            "native_ratio_lt": NATIVE_RATIO_LIMIT,
            "minimum_rounds": rounds,
            "order": "rotating order in one process",
            "exactness": "same shape and dtype, with bit-for-bit element equality",
            "representative_buckets": list(REPRESENTATIVE_BUCKETS),
            "default_auto": "bit exact and median native/Python ratio < 0.9 at both representative buckets",
            "explicit_tolerance": "absolute 1e-9 for floating feature fields and filter outputs; exact integer/descriptor fields",
            "bucket_function": "native_gate.bucket_for_shape",
            "4096_square_measured": include_4096,
            "filter_parameters": {"a": FILTER_A, "b": FILTER_B},
            "thread_profile": {
                name: "default" if ALL_DEFAULT_PROFILE else 1
                for name in THREAD_ENV
            },
        },
        "machine": machine_info(),
        "buckets": [
            {
                "id": bucket,
                "height": height,
                "width": width,
                "pixels": height * width,
                "aspect_ratio": max(height, width) / min(height, width),
            }
            for bucket, height, width in specs
        ],
        "default_auto_operators": default_auto,
        "operators": operators,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(output),
        "operators": len(operators),
        "buckets": len(specs),
        "rounds": rounds,
        "default_auto_operators": default_auto,
    }, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output", type=Path, default=ROOT / "rust" / "fullseye_native" / "auto_gate.json"
    )
    parser.add_argument("--rounds", type=int, default=9)
    parser.add_argument("--include-4096", action="store_true")
    parser.add_argument(
        "--representative-only",
        action="store_true",
        help="measure only the decisive 256x256 and 1024x1024 buckets",
    )
    parser.add_argument(
        "--all-default-profile",
        action="store_true",
        help="remove all numerical-library and Rayon thread limits before imports",
    )
    parser.add_argument("--seed", type=int, default=1208)
    args = parser.parse_args()
    main(
        args.output,
        args.rounds,
        args.include_4096,
        args.seed,
        representative_only=args.representative_only,
    )
