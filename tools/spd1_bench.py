"""SPD1 before/after parity and alternating benchmark driver.

The baseline is loaded from ``HEAD:featmatch.py`` in this checkout, so every
before/after pair runs in one process on the same arrays and thread settings.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import time
import types

import numpy as np

import featmatch as after


def _baseline():
    current_features = sys.modules["features"]
    old_features = types.ModuleType("features_before")
    old_features.__file__ = "features.py@HEAD"
    feature_source = subprocess.check_output(["git", "show", "HEAD:features.py"])
    exec(compile(feature_source.decode("utf-8"), old_features.__file__, "exec"), old_features.__dict__)
    source = subprocess.check_output(["git", "show", "HEAD:featmatch.py"])
    module = types.ModuleType("featmatch_before")
    module.__file__ = "featmatch.py@HEAD"
    sys.modules["features"] = old_features
    try:
        exec(compile(source.decode("utf-8"), module.__file__, "exec"), module.__dict__)
    finally:
        sys.modules["features"] = current_features
    return module


def _stats(values):
    a = np.asarray(values, dtype=float)
    return {"median_s": float(np.median(a)), "min_s": float(a.min()),
            "iqr_s": float(np.percentile(a, 75) - np.percentile(a, 25))}


def _alternate(before_fn, after_fn, reps=7):
    before_times, after_times = [], []
    for _ in range(reps):
        t0 = time.perf_counter()
        before_value = before_fn()
        before_times.append(time.perf_counter() - t0)
        t0 = time.perf_counter()
        after_value = after_fn()
        after_times.append(time.perf_counter() - t0)
    return before_value, after_value, _stats(before_times), _stats(after_times)


def _array_digest(a):
    a = np.asarray(a)
    h = hashlib.sha256()
    h.update(str(a.dtype).encode())
    h.update(repr(a.shape).encode())
    h.update(np.ascontiguousarray(a).tobytes())
    return h.hexdigest()


def _feature_parity(before_value, after_value):
    fields = ["xy", "scale", "angle", "response", "octave", "descriptors"]
    out = {"n_before": int(len(before_value["xy"])), "n_after": int(len(after_value["xy"])),
           "fields": {}}
    for name in fields:
        a, b = np.asarray(before_value[name]), np.asarray(after_value[name])
        same = a.shape == b.shape and np.array_equal(a, b)
        item = {"shape_before": list(a.shape), "shape_after": list(b.shape), "exact": bool(same),
                "digest_before": _array_digest(a), "digest_after": _array_digest(b)}
        if a.shape == b.shape and a.size and np.issubdtype(a.dtype, np.number):
            item["max_abs_diff"] = float(np.max(np.abs(a.astype(np.float64) - b.astype(np.float64))))
            item["nonzero_diff"] = int(np.count_nonzero(a != b))
        out["fields"][name] = item
    return out


def _feature_table(shape, seed, kind, n):
    rng = np.random.default_rng(seed)
    dim, dtype = (128, np.float32) if kind == "float" else (32, np.uint8)
    d = rng.random((n, dim), dtype=np.float32) if kind == "float" else rng.integers(0, 256, (n, dim), dtype=np.uint8)
    xy = rng.random((n, 2)) * np.array([shape[1], shape[0]])
    return {"kind": "features", "xy": xy, "descriptors": d, "descriptor_kind": kind,
            "image_shape": shape}


def _matches(shape, seed=7, n=500):
    rng = np.random.default_rng(seed)
    p1 = rng.uniform([0, 0], [shape[1], shape[0]], (n, 2))
    p2 = p1 + rng.normal(0, 0.2, (n, 2))
    return {"kind": "feature_matches", "idx": np.c_[np.arange(n), np.arange(n)],
            "pts1": p1, "pts2": p2, "distance": np.zeros(n), "ratio_value": np.zeros(n),
            "metric": "l2", "n1": n, "n2": n, "image_shape1": shape, "image_shape2": shape}


def main():
    before = _baseline()
    out = {"reps": 7, "thread_env": {k: __import__("os").environ.get(k) for k in
                                        ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMBA_NUM_THREADS", "OPENBLAS_NUM_THREADS")},
           "features": {}, "corners": {}, "matching": {}, "ransac": {}, "parity": {}}
    for side in (256, 1024):
        image = after.synthetic_scene((side, side), seed=13)
        cv, av, cs, c_s = _alternate(lambda: before._features.fast_corners(image, thresh=0.08,
                                                                            min_distance=2, max_n=None, n_contig=9),
                                     lambda: after._features.fast_corners(image, thresh=0.08,
                                                                          min_distance=2, max_n=None, n_contig=9))
        key = f"{side}x{side}"
        out["corners"][key] = {"before": cs, "after": c_s, "speedup": cs["median_s"] / c_s["median_s"],
                                "shape": [list(cv.shape), list(av.shape)], "exact": bool(np.array_equal(cv, av)),
                                "max_abs_diff": float(np.max(np.abs(cv.astype(float) - av.astype(float)))) if cv.size else 0.0}
        for name, bf, af in (("sift", before.features_sift, after.features_sift),
                             ("orb", before.features_orb, after.features_orb)):
            bv, av, bs, a_s = _alternate(lambda: bf(image), lambda: af(image))
            key = f"{side}x{side}_{name}"
            out["features"][key] = {"before": bs, "after": a_s,
                                    "speedup": bs["median_s"] / a_s["median_s"]}
            out["parity"][key] = _feature_parity(bv, av)

    for kind in ("float", "binary"):
        a = _feature_table((1024, 1024), 11, kind, 5000)
        b = _feature_table((1024, 1024), 12, kind, 5000)
        # Keep the match gate non-vacuous: 100 deterministic descriptors are
        # shared, while the remaining 4,900 are independent distractors.
        b["descriptors"][:100] = a["descriptors"][:100]
        bv, av, bs, a_s = _alternate(lambda: before.features_match(a, b), lambda: after.features_match(a, b))
        key = f"5000_{kind}"
        out["matching"][key] = {"before": bs, "after": a_s, "speedup": bs["median_s"] / a_s["median_s"],
                                "n_matches": [int(len(bv["idx"])), int(len(av["idx"]))],
                                "idx_equal": bool(np.array_equal(bv["idx"], av["idx"])),
                                "distance_max_abs": float(np.max(np.abs(bv["distance"] - av["distance"]))) if len(bv["distance"]) else 0.0}

    m = _matches((256, 256), n=500)
    bv, av, bs, a_s = _alternate(lambda: before.ransac_homography(m, max_iters=2000),
                                  lambda: after.ransac_homography(m, max_iters=2000))
    out["ransac"]["homography_500"] = {"before": bs, "after": a_s, "speedup": bs["median_s"] / a_s["median_s"],
                                        "iterations": [int(bv["iterations"]), int(av["iterations"])],
                                        "inliers": [int(bv["n_inliers"]), int(av["n_inliers"])],
                                        "H_max_abs": float(np.max(np.abs(bv["H"] - av["H"]))),
                                        "inlier_equal": bool(np.array_equal(bv["inliers"], av["inliers"]))}
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
