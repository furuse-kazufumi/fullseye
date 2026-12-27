"""Find a known part in a depth-camera cloud that shows only one side of it.

A plate with a pin lies above a floor, next to a box; a card hides 40 % of what the camera could see of it.
``find_surface_pose`` gets the model cloud, the scene cloud and the position of the camera. The second scene has
no plate at all: look at ``found`` before you use the pose. Synthetic data, no files.

    py -3.11 examples/find_pose_partial_view.py [--save pose.png]
"""
from __future__ import annotations

import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fullseye as fs

PART = [((0, 0, 0), (60, 40, 20)), ((42, 24, 20), (54, 36, 45))]       # two boxes, in mm


def model_cloud(boxes, n=2000):
    """Points on the outside of a union of boxes."""
    rng, out = np.random.default_rng(0), []
    for lo, hi in np.asarray(boxes, float):
        d = hi - lo
        face = np.array([d[1] * d[2], d[0] * d[2], d[0] * d[1]])
        m = int(n * face.sum() / 1500)
        axis = rng.choice(3, m, p=face / face.sum())
        p = rng.random((m, 3))
        p[np.arange(m), axis] = rng.integers(0, 2, m)
        out.append(lo + p * d)
    p = np.vstack(out)
    for lo, hi in np.asarray(boxes, float):
        p = p[~((p > lo + 1e-9) & (p < hi - 1e-9)).all(axis=1)]
    return p[rng.choice(len(p), n, replace=False)]


def cast(boxes, origin, rays):
    """Distance along each ray to the first box (inf where it misses)."""
    best = np.full(len(rays), np.inf)
    for lo, hi in np.asarray(boxes, float):
        a, b = (lo - origin) / rays, (hi - origin) / rays
        near, far = np.minimum(a, b).max(axis=1), np.maximum(a, b).min(axis=1)
        best = np.minimum(best, np.where(near <= far, near, np.inf))
    return best


def take_scene(model, with_part=True):
    """One view from a depth camera: (points, R, t, camera position)."""
    a, b = np.radians(25), np.radians(70)
    R = (np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
         @ np.array([[np.cos(b), -np.sin(b), 0], [np.sin(b), np.cos(b), 0], [0, 0, 1]]))
    t = np.array([120.0, -40.0, 15.0])
    X = model @ R.T + t
    centre, floor = X.mean(axis=0), X[:, 2].min() - 0.5
    look = np.array([0.45, 0.35, 0.82])
    look /= np.linalg.norm(look)
    camera = centre + 450.0 * look
    side = np.cross(look, [0.0, 0.0, 1.0])
    side /= np.linalg.norm(side)
    u, w = (g.ravel() for g in np.meshgrid(np.linspace(-80, 80, 85), np.linspace(-80, 80, 85)))
    rays = centre + u[:, None] * side + w[:, None] * np.cross(side, look) - camera
    rays /= np.linalg.norm(rays, axis=1)[:, None]
    depth = (floor - camera[2]) / rays[:, 2]
    depth = np.minimum(depth, cast([((0, 0, 0), (30, 22, 26))], camera - [centre[0] + 45, centre[1] - 60, floor], rays))
    if with_part:
        part = cast(PART, (camera - t) @ R, rays @ R)
        depth = np.minimum(depth, part)
        hidden = (u > np.quantile(u[np.isfinite(part)], 0.6)) & (np.hypot(u, w) < 45)
        depth[hidden] = 370.0
    depth = depth + np.random.default_rng(1).normal(0.0, 0.12, len(depth))
    return camera + depth[:, None] * rays, R, t, camera


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--save", help="write a picture of the scene and the found part (needs matplotlib)")
    args = ap.parse_args(argv)
    model = model_cloud(PART)
    scene, R, t, camera = take_scene(model)
    out = fs.find_surface_pose(model, scene, viewpoint=camera)
    off = np.linalg.norm(model @ (out["R"] - R).T + out["t"] - t, axis=1).mean()
    print("part in the scene : found %s, score %.2f, visible %.0f %%, mean error %.2f mm"
          % (out["found"], out["score"], 100 * out["visible_fraction"], off))
    empty, _, _, camera2 = take_scene(model, with_part=False)
    none = fs.find_surface_pose(model, empty, viewpoint=camera2)
    print("no part           : found %s, score %.2f, because %s" % (none["found"], none["score"], none["reason"] or "-"))
    if args.save:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig = plt.figure(figsize=(7, 6))
        ax = fig.add_subplot(projection="3d")
        ax.scatter(*scene.T, s=1, c="0.6")
        ax.scatter(*(model @ out["R"].T + out["t"]).T, s=2, c="tab:orange")
        ax.set_box_aspect(np.ptp(scene, axis=0))
        ax.view_init(50, 38)
        ax.set_title("grey: scene from one camera, orange: model at the found pose")
        fig.savefig(args.save, dpi=110)
        plt.close(fig)
    return out, none, off


if __name__ == "__main__":
    main()
