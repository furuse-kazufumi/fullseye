"""Measure the SPD6d feature bake-off / SPD6d の特徴抽出を同一条件で測る。"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path


def _configure(args: argparse.Namespace) -> None:
    if args.rayon == "1":
        os.environ["RAYON_NUM_THREADS"] = "1"
    else:
        os.environ.pop("RAYON_NUM_THREADS", None)


def _stats(values: list[float]) -> dict[str, float | int]:
    import numpy as np

    values = np.asarray(values, dtype=float)
    return {
        "n": int(values.size),
        "median_s": float(np.median(values)),
        "min_s": float(np.min(values)),
        "q1_s": float(np.quantile(values, 0.25)),
        "q3_s": float(np.quantile(values, 0.75)),
    }


def _alternating(left, right, reps: int = 7) -> tuple[dict, dict]:
    left()
    right()
    left_times: list[float] = []
    right_times: list[float] = []
    for _ in range(reps):
        started = time.perf_counter()
        left()
        left_times.append(time.perf_counter() - started)
        started = time.perf_counter()
        right()
        right_times.append(time.perf_counter() - started)
    return _stats(left_times), _stats(right_times)


def _feature_call(fm, detector: str, native: bool, image):
    if detector == "sift":
        fn = fm.features_sift_fast if native else fm._features_sift_python
        return fn(image, max_features=2000)
    fn = fm.features_orb_fast if native else fm._features_orb_python
    return fn(image, n_features=2000)


def _opencv_call(cv2, detector: str, image):
    import numpy as np

    u8 = np.clip(np.rint(image * 255.0), 0, 255).astype(np.uint8)
    extractor = (cv2.SIFT_create(nfeatures=2000) if detector == "sift"
                 else cv2.ORB_create(nfeatures=2000))
    return extractor.detectAndCompute(u8, None)


def main(args: argparse.Namespace) -> None:
    _configure(args)
    import featmatch as fm

    try:
        import cv2
    except Exception:  # noqa: BLE001 - OpenCV is an optional comparison backend.
        cv2 = None
    if cv2 is not None and args.opencv == "1":
        cv2.setNumThreads(1)

    rows = []
    for detector in ("sift", "orb"):
        for size in (256, 512, 1024, 2048):
            image = fm.synthetic_scene((size, size), seed=13)
            python_stats, native_stats = _alternating(
                lambda: _feature_call(fm, detector, False, image),
                lambda: _feature_call(fm, detector, True, image),
            )
            row = {
                "detector": detector,
                "size": size,
                "rayon_threads": args.rayon,
                "opencv_threads": args.opencv,
                "python": python_stats,
                "native": native_stats,
                "native_over_python": native_stats["median_s"] / python_stats["median_s"],
            }
            if cv2 is not None:
                native_for_cv, opencv_stats = _alternating(
                    lambda: _feature_call(fm, detector, True, image),
                    lambda: _opencv_call(cv2, detector, image),
                )
                row["native_for_opencv"] = native_for_cv
                row["opencv"] = opencv_stats
                row["native_over_opencv"] = native_for_cv["median_s"] / opencv_stats["median_s"]
            else:
                row["native_for_opencv"] = None
                row["opencv"] = None
                row["native_over_opencv"] = None
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rayon", choices=("1", "default"), required=True)
    parser.add_argument("--opencv", choices=("1", "default"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    main(parser.parse_args())
