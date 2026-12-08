"""Measure SIFT/ORB parity one stage at a time.

The reference stages are called directly from ``featmatch``; no Python
intermediate-return hook is added to the production operator.  Native-only
stage helpers are deliberately named ``feature_*`` and are used only by this
harness.  Results are JSONL so the measured values can be copied into the
SPD6c report without inventing quantities.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path

import numpy as np

import featmatch as fm

try:
    import fullseye_native as native
except Exception as exc:  # pragma: no cover - environment gate
    raise SystemExit(f"fullseye_native is required: {type(exc).__name__}: {exc}") from exc


def stats(left, right):
    a, b = np.asarray(left), np.asarray(right)
    if a.shape != b.shape:
        return {"shape_a": list(a.shape), "shape_b": list(b.shape), "bit_equal": False}
    delta = np.abs(a.astype(np.float64) - b.astype(np.float64))
    return {
        "shape": list(a.shape),
        "bit_equal": bool(np.array_equal(a, b)),
        "max_abs": float(delta.max()) if delta.size else 0.0,
        "nonzero": int(np.count_nonzero(a != b)),
    }


def sift_stages(image):
    img = fm._image(image, "image", "stage_parity")
    s, sigma0 = 3, 1.6
    base = fm._upsample2(img)
    base_sigma = math.sqrt(sigma0**2 - 1.0**2)
    base = fm.ndimage.gaussian_filter(base, base_sigma, mode="nearest")
    native_base = native.feature_gaussian_f64(fm._upsample2(img), base_sigma, False)
    gauss, dogs = fm._gaussian_octaves(base, 1, s, sigma0)
    rows = [{"kind": "stage", "detector": "sift", "stage": "initial_blur",
             "value": stats(fm.ndimage.gaussian_filter(base, base_sigma, mode="nearest"), native_base)}]
    prev = native_base
    for layer in range(1, s + 3):
        prev = native.feature_gaussian_f64(prev, math.sqrt((sigma0 * (2 ** ((layer - 1) / s + 1 / s))) ** 2
                                                           - (sigma0 * 2 ** ((layer - 1) / s)) ** 2), False)
        rows.append({"kind": "stage", "detector": "sift", "stage": f"gaussian_{layer}",
                     "value": stats(gauss[0][layer], prev)})
    D = dogs[0]
    mx = fm.ndimage.maximum_filter(D, size=3, mode="nearest")
    mn = fm.ndimage.minimum_filter(D, size=3, mode="nearest")
    ext = ((D == mx) | (D == mn)) & (np.abs(D) > 0.5 * 0.04 / s)
    ext[0] = ext[-1] = False
    ext[:, :5] = ext[:, -5:] = False
    ext[:, :, :5] = ext[:, :, -5:] = False
    cand = np.nonzero(ext)
    pts, resp = fm._refine_extrema(D, cand, s, 0.04, 10.0)
    rows.extend([
        {"kind": "stage", "detector": "sift", "stage": "dog_extrema", "value": {"count": int(cand[0].size)}},
        {"kind": "stage", "detector": "sift", "stage": "refined", "value": {"count": int(len(pts))}},
    ])
    orientation_rows = []
    descriptor_rows = []
    for lay_f, yf, xf, lay_i in pts[:16]:
        sig = sigma0 * 2 ** (lay_f / s)
        yi, xi = int(round(yf)), int(round(xf))
        py_angles = fm._orientations(gauss[0][int(lay_i)], yi, xi, sig)
        native_angles = native.feature_orientation_f64(gauss[0][int(lay_i)], yi, xi, sig)
        orientation_rows.append(stats(py_angles, native_angles))
        for angle in py_angles:
            py_desc = fm._sift_descriptor(gauss[0][int(lay_i)], yi, xi, angle, sig)
            native_desc = native.feature_sift_descriptor_f64(gauss[0][int(lay_i)], yi, xi, angle, sig)
            descriptor_rows.append(stats(py_desc, native_desc))
    rows.append({"kind": "stage", "detector": "sift", "stage": "orientation",
                 "value": {"samples": len(orientation_rows), "all": orientation_rows}})
    rows.append({"kind": "stage", "detector": "sift", "stage": "descriptor",
                 "value": {"samples": len(descriptor_rows), "all": descriptor_rows}})
    py = fm._features_sift_python(img, max_features=2000)
    got = fm.features_sift_fast(img, max_features=2000)
    rows.append({"kind": "final", "detector": "sift", "condition": "identity",
                 "value": {key: stats(py[key], got[key]) for key in ("xy", "scale", "angle", "response", "descriptors")},
                 "n_python": len(py["xy"]), "n_native": len(got["xy"])})
    return rows


def orb_stages(image):
    img = fm._image(image, "image", "stage_parity")
    rows = []
    for level in range(8):
        scale = 1.2**level
        if level == 0:
            continue
        sm = fm.ndimage.gaussian_filter(img, 0.5 * math.sqrt(scale * scale - 1.0), mode="nearest")
        got = native.feature_gaussian_f64(img, 0.5 * math.sqrt(scale * scale - 1.0), False)
        rows.append({"kind": "stage", "detector": "orb", "stage": f"pyramid_blur_{level}",
                     "value": stats(sm, got)})
    py = fm._features_orb_python(img, n_features=2000)
    got = fm.features_orb_fast(img, n_features=2000)
    rows.append({"kind": "stage", "detector": "orb", "stage": "fast_harris_select",
                 "value": {"python_count": len(py["xy"]), "native_count": len(got["xy"]),
                            "xy": stats(py["xy"], got["xy"]),
                            "response": stats(py["response"], got["response"])}})
    rows.append({"kind": "stage", "detector": "orb", "stage": "brief_rotation",
                 "value": {"descriptors": stats(py["descriptors"], got["descriptors"]),
                            "angles": stats(py["angle"], got["angle"])}})
    return rows


def main(output):
    scene = fm.synthetic_scene((256, 256), seed=4)
    rows = sift_stages(scene) + orb_stages(scene)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "output": str(output)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True,
                        help="JSONL output path; no machine-specific default is used")
    target = parser.parse_args().output
    main(target)
