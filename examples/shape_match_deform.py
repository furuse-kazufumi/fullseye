# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""曲がった穴あきラベルを探す / Locate a bent, perforated label with analytic ground truth."""
from __future__ import annotations

import argparse
from time import perf_counter

import numpy as np
from scipy.interpolate import RegularGridInterpolator
from scipy.ndimage import gaussian_filter

import fullseye as fs
from shapematch import create_shape_model, find_shape_model


TEMPLATE_SHAPE = (101, 233)
SCENE_SHAPE = (194, 306)
TEMPLATE_CENTER = (50, 116)
SCENE_CENTER = (95, 154)


def rotation(angle):
    """行・列での反時計回り回転 / Counterclockwise rotation in row, column coordinates."""
    c, s = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
    return np.array([[c, -s], [s, c]])


def render(shape, center, *, bend=0, stretch=0, angle=0, hidden=0, clutter=False,
           noise=0, contrast=0.65, present=True, decoy=False, blur=0.8, seed=0):
    """解析形状を画素ごとに面積積分 / Integrate the analytic silhouette on a 16×16 subpixel grid."""
    rng = np.random.default_rng(seed)
    flecks = []
    if clutter:
        for cy, cx, radius, level in rng.uniform([0, 0, 3, 0.16], [*shape, 13, 0.76], size=(18, 4)):
            ry, rx = int(cy), int(cx)
            half = int(np.ceil(radius)) + 1
            rs = slice(max(0, ry - half), ry + half + 1)
            cs = slice(max(0, rx - half), rx + half + 1)
            flecks.append((cy, cx, radius, level, rs, cs))
    c, s = rotation(angle)[0] * [1, -1]
    row = np.arange(shape[0])[:, None] - center[0]
    col = np.arange(shape[1])[None, :] - center[1]
    sub = (np.arange(16) + 0.5) / 16 - 0.5
    image = np.zeros(shape)
    for dy in sub:
        for dx in sub:
            y, x = row + dy, col + dx
            sample = np.full(shape, 0.16)
            if present or decoy:
                u = (-s * y + c * x) / (1 + stretch)
                v = c * y + s * x - bend * (1 - (u / 100) ** 2)
                # ゆるいテーパーと丸い端、非対称の穴 / Taper, rounded ends and asymmetric holes.
                cap = np.maximum(np.abs(u) - 75, 0) / 25
                part = cap**2 + ((v - 0.04 * u) / (24 + 0.02 * u)) ** 2 <= 1
                if present:
                    for hy, hx, radius in [(-6, -62, 8), (4, -15, 7), (-7, 31, 9), (9, 64, 6)]:
                        part &= (v - hy)**2 + (u - hx)**2 > radius**2
                if hidden:
                    part &= u < 100 - 200 * hidden
                sample[part] += contrast
            # 遮蔽物の重なりも副画素で描く / Composite overlapping clutter before averaging.
            for cy, cx, radius, level, rs, cs in flecks:
                yy, xx = y[rs] + center[0] - cy, x[:, cs] + center[1] - cx
                patch = sample[rs, cs]
                patch[yy**2 + xx**2 <= radius**2] = level
            image += sample
    image /= len(sub)**2
    return np.clip(gaussian_filter(image, blur) + rng.normal(0, noise / 255, shape), 0, 1)


def field_truth(result, center, bend, stretch, angle):
    """返された格子で剛体からの残差を計算 / Compute the analytic residual on the returned grid."""
    row, col = np.meshgrid(result["grid_rows"], result["grid_cols"], indexing="ij")
    local = np.stack([row, col], axis=-1) - TEMPLATE_CENTER
    delta = np.stack([bend * (1 - (local[..., 1] / 100)**2), stretch * local[..., 1]], axis=-1)
    rigid = local @ rotation(result.get("pose_angle", result["angle"])).T + [result["row"], result["col"]]
    return (local + delta) @ rotation(angle).T + center - rigid


def main():
    """符号つきの曲げ・伸びを検査する / Check signed bend and stretch against the analytic warp."""
    model = create_shape_model(render(TEMPLATE_SHAPE, TEMPLATE_CENTER))
    scene = render(SCENE_SHAPE, SCENE_CENTER, bend=9, stretch=0.04, angle=10, noise=2)
    result = fs.ledger.find_deformable_shape_model(model, scene, angles=(0, 10, 20))
    assert result["found"]
    truth = field_truth(result, SCENE_CENTER, 9, 0.04, 10)
    error = np.linalg.norm(result["displacement"] - truth, axis=-1)
    assert np.sqrt(np.mean(error**2)) < 4.0
    print(f"PASS: score {result['score']:.3f}, explained {result['explained_fraction']:.3f}, "
          f"field RMS {np.sqrt(np.mean(error**2)):.2f} px")


def measure(group):
    """再現可能な条件別の比較 / Run one reproducible batch of the rigid/deformable comparison."""
    groups = {
        "bend": [(f"Bend {b} px", dict(bend=b)) for b in (0, 3, 6, 9, 12)],
        "stress": [
            ("Stretch 4%", dict(stretch=0.04)),
            ("Bend 12 + stretch 4%", dict(bend=12, stretch=0.04)),
            ("Bend 12 + 30% hidden", dict(bend=12, hidden=0.30)),
            ("Bend 12 + clutter", dict(bend=12, clutter=True)),
            ("Bend 12 + all stressors", dict(bend=12, stretch=0.04, hidden=0.30, clutter=True)),
        ],
        "noise": [(f"Bend 12 + SD {sd}", dict(bend=12, noise=sd)) for sd in (0, 2, 8)],
        "absent": [
            ("Noise only", dict(present=False)),
            ("Clutter only", dict(present=False, clutter=True)),
            ("Unperforated decoy", dict(present=False, decoy=True)),
        ],
        "limits": [
            ("Bend 28 px", dict(bend=28)),
            ("55% hidden", dict(bend=12, hidden=0.55)),
            ("Contrast 0.05", dict(bend=12, contrast=0.05)),
        ],
    }
    angles = (-12, -6, 0, 6, 12)
    model = create_shape_model(render(TEMPLATE_SHAPE, TEMPLATE_CENTER))
    grid = dict(grid_rows=np.linspace(27, 73, 4), grid_cols=np.linspace(19, 213, 8))
    nodes = np.stack(np.meshgrid(*grid.values(), indexing="ij"), axis=-1)
    for name, condition in groups[group]:
        errors = [[], []]
        times = [[], []]
        found = [0, 0]
        false = [0, 0]
        for i in range(12):
            rng = np.random.default_rng(4300 + i)
            angle = angles[i % len(angles)]
            center = np.array(SCENE_CENTER) + rng.uniform(-4, 4, 2)
            settings = dict(angle=angle, noise=(0, 2, 8)[i % 3], contrast=(0.27, 0.46, 0.68)[i // 4],
                            blur=(0.7, 1.0)[i % 2], seed=730 + i) | condition
            if i % 2 and "bend" in settings:
                settings["bend"] *= -1
            scene = render(SCENE_SHAPE, center, **settings)
            for method, matcher in enumerate((find_shape_model, fs.ledger.find_deformable_shape_model)):
                start = perf_counter()
                result = matcher(model, scene, angles=angles)
                times[method].append(1000 * (perf_counter() - start))
                if not result["found"]:
                    continue
                center_error = np.linalg.norm(np.array([result["row"], result["col"]]) - center)
                if not settings.get("present", True) or center_error > 16 or abs(result["angle"] - angle) > 6:
                    false[method] += 1
                    continue
                found[method] += 1
                truth_args = (center, settings.get("bend", 0), settings.get("stretch", 0), angle)
                if method == 1:
                    estimated = RegularGridInterpolator((result["grid_rows"], result["grid_cols"]),
                                                         result["displacement"])(nodes)
                else:
                    estimated = 0
                truth = field_truth(result | grid, *truth_args)
                errors[method].extend(np.sum((estimated - truth)**2, axis=-1).ravel())
        rms = [f"{np.sqrt(np.mean(e)):.2f}" if e else "—" for e in errors]
        ms = [f"{np.median(t):.1f}" for t in times]
        print(f"| {name} | {found[0]}/{found[1]} | {false[0]}/{false[1]} | "
              f"{' / '.join(rms)} | {' / '.join(ms)} |", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measure", choices=("bend", "stress", "noise", "absent", "limits"))
    args = parser.parse_args()
    if args.measure:
        measure(args.measure)
    else:
        main()
