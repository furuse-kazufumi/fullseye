"""SPD6b parity and timing runner / SPD6b の一致・速度測定台本。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np

import featmatch as fm

try:
    import cv2
except Exception:  # noqa: BLE001 - OpenCV is an optional comparison backend.
    cv2 = None


REPS = 7
MAX_FEATURES = 2000


def stats(values):
    values = np.asarray(values, dtype=float)
    return {"n": int(values.size), "median_s": float(np.median(values)),
            "min_s": float(np.min(values)), "q1_s": float(np.quantile(values, 0.25)),
            "q3_s": float(np.quantile(values, 0.75))}


def timed_alternating(left, right, reps=REPS):
    left()
    right()
    a, b = [], []
    for _ in range(reps):
        t = time.perf_counter(); left(); a.append(time.perf_counter() - t)
        t = time.perf_counter(); right(); b.append(time.perf_counter() - t)
    return stats(a), stats(b)


def feature_call(detector, native, image):
    if detector == "sift":
        fn = fm.features_sift_fast if native else fm._features_sift_python
        return fn(image, max_features=MAX_FEATURES)
    fn = fm.features_orb_fast if native else fm._features_orb_python
    return fn(image, n_features=MAX_FEATURES)


def array_stats(a, b):
    a = np.asarray(a)
    b = np.asarray(b)
    n = min(len(a), len(b)) if a.ndim else 0
    if n == 0:
        return {"shape_a": list(a.shape), "shape_b": list(b.shape), "paired": 0,
                "max_abs": None, "nonzero": 0}
    aa = a[:n].astype(np.float64)
    bb = b[:n].astype(np.float64)
    delta = np.abs(aa - bb)
    return {"shape_a": list(a.shape), "shape_b": list(b.shape), "paired": int(n),
            "max_abs": float(delta.max()), "nonzero": int(np.count_nonzero(delta))}


def feature_parity(a, b):
    n = min(len(a["xy"]), len(b["xy"]))
    # Both implementations sort by response.  Prefix pairing is therefore a
    # useful signed diagnostic, while the count and descriptor-entry counts
    # prevent a vacuous empty-vs-empty gate.
    return {"n_a": int(len(a["xy"])), "n_b": int(len(b["xy"])),
            "xy": array_stats(a["xy"], b["xy"]),
            "scale": array_stats(a["scale"], b["scale"]),
            "angle": array_stats(a["angle"], b["angle"]),
            "response": array_stats(a["response"], b["response"]),
            "descriptor": array_stats(a["descriptors"], b["descriptors"]),
            "nonempty": bool(len(a["xy"]) and len(b["xy"]))}


def match_parity(strict_a, strict_b):
    py = fm._features_match_python(strict_a, strict_b)
    # Feed identical descriptors to both matchers; detector differences belong
    # to the feature gate, not to the distance-core gate.
    na = fm.features_match_fast(strict_a, strict_b)
    i1, i2 = py["idx"], na["idx"]
    idx_equal = bool(np.array_equal(i1, i2))
    return {"python_n": int(len(i1)), "native_n": int(len(i2)), "idx_equal": idx_equal,
            "idx_diff_entries": int(np.count_nonzero(i1[:min(len(i1), len(i2))] != i2[:min(len(i1), len(i2))]))
            if min(len(i1), len(i2)) else 0,
            "distance_max_abs": float(np.max(np.abs(py["distance"][:min(len(py["distance"]), len(na["distance"]))] -
                                               na["distance"][:min(len(py["distance"]), len(na["distance"]))])))
            if min(len(py["distance"]), len(na["distance"])) else None,
            "ratio_max_abs": float(np.max(np.abs(py["ratio_value"][:min(len(py["ratio_value"]), len(na["ratio_value"]))] -
                                             na["ratio_value"][:min(len(py["ratio_value"]), len(na["ratio_value"]))])))
            if min(len(py["ratio_value"]), len(na["ratio_value"])) else None,
            "nonempty": bool(len(i1) and len(i2))}


def native_hash(feature):
    h = hashlib.sha256()
    for key in ("xy", "scale", "angle", "response", "octave", "descriptors"):
        h.update(np.ascontiguousarray(feature[key]).tobytes())
    return h.hexdigest()


def cv_call(detector, image):
    if cv2 is None:
        return None
    u8 = np.clip(np.rint(image * 255.0), 0, 255).astype(np.uint8)
    obj = cv2.SIFT_create(nfeatures=MAX_FEATURES) if detector == "sift" else cv2.ORB_create(nfeatures=MAX_FEATURES)
    return obj.detectAndCompute(u8, None)


def main(output):
    rows = []
    scene = fm.synthetic_scene((256, 256), seed=4)
    for detector in ("sift", "orb"):
        strict_a = feature_call(detector, False, scene)
        native_a = feature_call(detector, True, scene)
        strict_b = feature_call(detector, False, np.rot90(scene).copy())
        native_b = feature_call(detector, True, np.rot90(scene).copy())
        rows.append({"kind": "parity", "detector": detector, "condition": "identity",
                     "features": feature_parity(strict_a, native_a),
                     "matches": match_parity(strict_a, strict_a)})
        rows.append({"kind": "parity", "detector": detector, "condition": "rotate_90",
                     "features": feature_parity(strict_b, native_b),
                     "matches": match_parity(strict_a, strict_b)})
        for name, spec in fm.DEFAULT_CONDITIONS:
            img2, _ = fm._synth_pair(scene, spec, 4)
            sa = feature_call(detector, False, img2)
            na = feature_call(detector, True, img2)
            rows.append({"kind": "parity", "detector": detector, "condition": name,
                         "features": feature_parity(sa, na),
                         "matches": match_parity(strict_a, sa)})
        for size in (256, 1024):
            image = fm.synthetic_scene((size, size), seed=13)
            py_stats, native_stats = timed_alternating(
                lambda: feature_call(detector, False, image),
                lambda: feature_call(detector, True, image),
            )
            row = {"kind": "timing", "detector": detector, "size": size,
                   "args": {"max_features": MAX_FEATURES}, "python": py_stats,
                   "native": native_stats, "native_over_python": native_stats["median_s"] / py_stats["median_s"]}
            if cv2 is not None:
                _, cv_stats = timed_alternating(lambda: feature_call(detector, True, image),
                                                lambda: cv_call(detector, image))
                row["opencv"] = cv_stats
                row["native_over_opencv"] = native_stats["median_s"] / cv_stats["median_s"]
            else:
                row["opencv"] = None
            rows.append(row)
        one = feature_call(detector, True, scene)
        os.environ["RAYON_NUM_THREADS"] = "2"
        two = feature_call(detector, True, scene)
        rows.append({"kind": "determinism", "detector": detector, "hash_one": native_hash(one),
                     "hash_two": native_hash(two), "equal": native_hash(one) == native_hash(two),
                     "n_one": len(one["xy"]), "n_two": len(two["xy"])})
    output.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "opencv": cv2 is not None, "output": str(output)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True,
                        help="JSONL output path; no machine-specific default is used")
    target = parser.parse_args().output
    target.parent.mkdir(parents=True, exist_ok=True)
    main(target)
