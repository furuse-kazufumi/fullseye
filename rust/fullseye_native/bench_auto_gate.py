"""Build the measured auto-route ledger / 実測した auto 経路台帳を作る。"""

from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import featmatch as fm
import fullseye
import native_filters
from native_gate import BUCKET_SPECS, NATIVE_RATIO_LIMIT, bucket_for_shape


FILTERS = (
    "median", "gdilate", "gerode", "gopen", "gclose", "bothat", "gray_tophat",
    "mean_box", "gauss_filter", "bilateral", "unsharp",
)
FEATURES = ("features_sift", "features_orb", "features_match")
# Keep the filter bake-off on the same square/reflect default path as
# ``tools/bench_spd7.py``.  ``b=0.8`` selects disc/constant-style branches and
# measures a different contract, which made SPD6f's ledger reject the fast
# SPD7b kernels as though they had regressed.
FILTER_A, FILTER_B = 0.6, 0.4


def stats(values: list[float]) -> dict[str, float | int]:
    values = np.asarray(values, dtype=np.float64)
    return {
        "n": int(values.size), "min_s": float(np.min(values)),
        "q1_s": float(np.quantile(values, 0.25)), "median_s": float(np.median(values)),
        "q3_s": float(np.quantile(values, 0.75)), "max_s": float(np.max(values)),
        "samples_s": [float(value) for value in values],
    }


def alternating(left, right, rounds: int) -> tuple[dict, dict]:
    """Time A/B calls in one process / 同一プロセスで A/B を交互に測る。"""
    left()
    right()
    left_times, right_times = [], []
    for _ in range(rounds):
        started = time.perf_counter()
        left()
        left_times.append(time.perf_counter() - started)
        started = time.perf_counter()
        right()
        right_times.append(time.perf_counter() - started)
    return stats(left_times), stats(right_times)


def machine_info() -> dict:
    info = {
        "platform": platform.platform(), "machine": platform.machine(),
        "processor": platform.processor(), "cpu_count": os.cpu_count(),
        "rayon_num_threads": os.environ.get("RAYON_NUM_THREADS", "default"),
        "omp_num_threads": os.environ.get("OMP_NUM_THREADS"),
        "mkl_num_threads": os.environ.get("MKL_NUM_THREADS"),
        "numba_num_threads": os.environ.get("NUMBA_NUM_THREADS"),
        "openblas_num_threads": os.environ.get("OPENBLAS_NUM_THREADS"),
    }
    try:
        import psutil
        info["cpu_percent_at_start"] = psutil.cpu_percent(interval=None)
        info["load_percent_at_start"] = psutil.getloadavg() if hasattr(psutil, "getloadavg") else None
    except Exception:  # noqa: BLE001 - psutil is optional measurement metadata.
        info["cpu_percent_at_start"] = None
        info["load_percent_at_start"] = None
    return info


def parity_arrays(left, right) -> dict:
    a, b = np.asarray(left), np.asarray(right)
    same_shape = a.shape == b.shape
    if not same_shape:
        return {"ok": False, "shape_a": list(a.shape), "shape_b": list(b.shape), "max_abs": None,
                "nonzero": None}
    delta = np.abs(a.astype(np.float64) - b.astype(np.float64)) if a.size else np.zeros(1)
    return {"ok": bool(np.allclose(a, b, rtol=0.0, atol=2e-9)), "shape_a": list(a.shape),
            "shape_b": list(b.shape), "max_abs": float(np.max(delta)),
            "nonzero": int(np.count_nonzero(delta))}


def feature_parity(left: dict, right: dict) -> dict:
    fields = ("xy", "scale", "angle", "response", "octave", "descriptors")
    checks = {field: parity_arrays(left[field], right[field]) for field in fields}
    return {"ok": bool(len(left["xy"]) > 0 and len(right["xy"]) > 0 and
                        len(left["xy"]) == len(right["xy"]) and
                        all(row["ok"] for row in checks.values())),
            "n_left": int(len(left["xy"])), "n_right": int(len(right["xy"])), "fields": checks}


def match_parity(left: dict, right: dict) -> dict:
    checks = {
        "idx": parity_arrays(left["idx"], right["idx"]),
        "distance": parity_arrays(left["distance"], right["distance"]),
        "ratio_value": parity_arrays(left["ratio_value"], right["ratio_value"]),
    }
    return {"ok": bool(left["idx"].shape == right["idx"].shape and all(row["ok"] for row in checks.values())),
            "n_left": int(len(left["idx"])), "n_right": int(len(right["idx"])), "fields": checks}


def filter_pair(image, op):
    def python():
        os.environ["FULLSEYE_FILTERS_BACKEND"] = "python"
        return fullseye.apply(image, op, FILTER_A, FILTER_B)

    def native():
        os.environ["FULLSEYE_FILTERS_BACKEND"] = "native"
        used, output = native_filters.try_apply(op, image, FILTER_A, FILTER_B)
        if not used:
            raise RuntimeError(f"native benchmark route was not used for {op}")
        return output

    py = python()
    na = native()
    return python, native, {"ok": bool(np.allclose(py, na, rtol=0.0, atol=2e-12)),
                            "max_abs": float(np.max(np.abs(np.asarray(py) - np.asarray(na))))}


def feature_pair(image, detector):
    if detector == "features_sift":
        python = lambda: fm._features_sift_python(image, max_features=2000)
        native = lambda: fm.features_sift_fast(image, max_features=2000)
    else:
        python = lambda: fm._features_orb_python(image, n_features=1000)
        native = lambda: fm.features_orb_fast(image, n_features=1000)
    py, na = python(), native()
    return python, native, feature_parity(py, na)


def match_pair(image):
    sift = fm._features_sift_python(image, max_features=512)
    orb = fm._features_orb_python(image, n_features=512)
    cases = []
    for label, table in (("float", sift), ("binary", orb)):
        # Keep the benchmark bounded while preserving real detector descriptors.
        table = dict(table)
        table.update({key: value[:256] for key, value in table.items()
                      if isinstance(value, np.ndarray) and value.ndim > 0 and len(value) >= 256})
        other = dict(table)
        if len(table["descriptors"]):
            other["descriptors"] = np.roll(table["descriptors"], 1, axis=0)
        def python(table=table, other=other):
            return fm._features_match_python(table, other, ratio=0.8, mutual=False)
        def native(table=table, other=other):
            return fm._features_match_native(table, other, ratio=0.8, mutual=False)
        cases.append((label, python, native, match_parity(python(), native())))
    return cases


def measure_pair(python, native, rounds):
    py_stats, native_stats = alternating(python, native, rounds)
    ratio = native_stats["median_s"] / py_stats["median_s"]
    return py_stats, native_stats, float(ratio)


def row_for(py_stats, native_stats, ratio, parity):
    return {"python": py_stats, "native": native_stats, "ratio": ratio,
            "decision": "native" if ratio < NATIVE_RATIO_LIMIT and parity["ok"] else "python",
            "parity": parity}


def main(output: Path, rounds: int, include_4096: bool, seed: int) -> None:
    if rounds < 7:
        raise ValueError("--rounds must be at least 7")
    for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMBA_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ[name] = "1"
    # The checked-in ledger is the default Rayon route.  Do not let a caller's
    # single-thread diagnostic setting masquerade as that default measurement.
    os.environ.pop("RAYON_NUM_THREADS", None)
    os.environ["FULLSEYE_FAST"] = "0"
    specs = [spec for spec in BUCKET_SPECS if include_4096 or spec[0] != "4096x4096"]
    operators = {op: {} for op in (*FILTERS, *FEATURES)}
    for bucket, height, width in specs:
        image = np.random.default_rng(seed + height + width).random((height, width), dtype=np.float64)
        for op in FILTERS:
            python, native, parity = filter_pair(image, op)
            py_stats, native_stats, ratio = measure_pair(python, native, rounds)
            operators[op][bucket] = row_for(py_stats, native_stats, ratio, parity)
        for detector in ("features_sift", "features_orb"):
            python, native, parity = feature_pair(fm.synthetic_scene((height, width), seed=seed), detector)
            py_stats, native_stats, ratio = measure_pair(python, native, rounds)
            operators[detector][bucket] = row_for(py_stats, native_stats, ratio, parity)
        match_python, match_native, match_parities = [], [], []
        match_cases = {}
        for label, python, native, parity in match_pair(fm.synthetic_scene((height, width), seed=seed + 1)):
            py_stats, native_stats, ratio = measure_pair(python, native, rounds)
            match_python.extend(py_stats["samples_s"])
            match_native.extend(native_stats["samples_s"])
            match_parities.append(parity)
            match_cases[label] = row_for(py_stats, native_stats, ratio, parity)
        py_stats = stats(match_python)
        native_stats = stats(match_native)
        ratio = native_stats["median_s"] / py_stats["median_s"]
        parity = {"ok": all(row["ok"] for row in match_parities), "cases": match_parities}
        operators["features_match"][bucket] = {**row_for(py_stats, native_stats, ratio, parity), "cases": match_cases}
        del image
        gc.collect()
    ledger = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "policy": {"native_ratio_lt": NATIVE_RATIO_LIMIT, "minimum_rounds": rounds,
                   "bucket_function": "native_gate.bucket_for_shape", "4096_square_measured": include_4096,
                   "filter_parameters": {"a": FILTER_A, "b": FILTER_B}},
        "machine": machine_info(),
        "buckets": [{"id": bucket, "height": height, "width": width,
                     "pixels": height * width, "aspect_ratio": max(height, width) / min(height, width)}
                    for bucket, height, width in specs],
        "operators": operators,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "operators": len(operators),
                      "buckets": len(specs), "rounds": rounds}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "rust" / "fullseye_native" / "auto_gate.json")
    parser.add_argument("--rounds", type=int, default=7)
    parser.add_argument("--include-4096", action="store_true")
    parser.add_argument("--seed", type=int, default=1208)
    args = parser.parse_args()
    main(args.output, args.rounds, args.include_4096, args.seed)
