# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Studio と表示ウィンドウで共有する 3-D カメラと操作。 / 3-D camera and controls shared by Studio and the viewer."""
import os

import numpy as np

from fullseye_view_paint import _grab_picture, _guard_paint
from studio_theme import colour


# --------------------------------------------------------------------------- #
# Interactive 3-D viewer — headless camera math + software rasteriser.
#
# Method choice (measured 2026-08-30, RTX 5090 / GL 4.6 available): a QOpenGLWidget
# path (plan A) renders fastest but is dead under QT_QPA_PLATFORM=offscreen (CI)
# and fragile over Remote Desktop; Q3DScatter (plan B) has no mesh support and
# slow per-item proxies >50k points. The software rasteriser below measures
# (steady-state median, size=480, re-measured 2026-08-30) 66 ms/frame at 200k
# points (≈15 fps) and ~350 ms at 1M. Honest reading: comfortably interactive
# at this repo's data sizes (Itokawa ≈ 25k vertices), usable at 200k, and NOT
# interactive at 1M full resolution — which is why the viewer decimates to
# DRAG_BUDGET points during drags/wheel zooms and re-renders full on release.
# The SAME code path runs in tests, offscreen and over RDP. So the viewer is
# software-rendered with the camera math kept headless; a GL backend can be
# swapped in later without touching the interaction model.
# --------------------------------------------------------------------------- #
def viewer3d_camera(yaw_deg, pitch_deg):
    """Turntable orbit camera -> world-to-view rotation (3, 3).

    Rows are the view axes in world coordinates: right, down (screen y) and
    forward. yaw spins about the world z axis, pitch tilts toward it; both in
    degrees. ``yaw=0, pitch=0`` looks along +y with +z up on screen. Headless.
    """
    ya, pa = np.radians(float(yaw_deg)), np.radians(float(pitch_deg))
    cy, sy = np.cos(ya), np.sin(ya)
    cp, sp = np.cos(pa), np.sin(pa)
    rz = np.array([[cy, -sy, 0.0], [sy, cy, 0.0], [0.0, 0.0, 1.0]])
    rx = np.array([[1.0, 0.0, 0.0], [0.0, sp, -cp], [0.0, cp, sp]])
    return rx @ rz


def viewer3d_project(points, cam, center, radius, zoom, pan, size):
    """Project world points through the orbit camera -> ``(xy (n, 2), depth (n,))``.

    Orthographic: view = cam @ (P - center); screen xy maps the +/-radius view
    box into *size* pixels scaled by *zoom* and shifted by *pan* (pixels);
    depth is the view-space forward coordinate (larger = FARTHER from the
    camera — the camera sits on the negative forward side looking along +forward).
    Headless — the unit tests pin known vertices to known screen positions.
    """
    P = np.asarray(points, np.float64).reshape(-1, 3)
    V = (P - np.asarray(center, np.float64)) @ np.asarray(cam, np.float64).T
    s = 0.45 * float(size) * float(zoom) / max(float(radius), 1e-12)
    xy = V[:, :2] * s
    xy[:, 0] += size / 2.0 + float(pan[0])
    xy[:, 1] += size / 2.0 + float(pan[1])
    return xy, V[:, 2]


def volume_to_shell_points(vol, spacing=(1.0, 1.0, 1.0), max_points=2_000_000):
    """A (D, H, W) volume -> walkable boundary-shell point cloud. Headless.

    The bridge that lets the 3-D viewer (and the first-person walkthrough) open
    a CT/MRI volume directly: Otsu-threshold the volume, keep only the
    *boundary shell* of the foreground (volops.vol_boundary — the memory-frugal
    surface representation), and return the shell voxels as physical **world
    ``(x, y, z)``** points plus per-point grayscale colors from the original
    intensities. An over-large volume is mean-pooled down (factor-of-2 steps)
    until the shell fits *max_points* — decimation is reported in the returned
    info dict, never silent. Downsampling stops once the smallest axis reaches
    8 voxels (further pooling would destroy the surface), so with an extreme
    *max_points* the returned cloud can still exceed the budget — check
    ``info["n_points"]``.

    **Axis order (2026-09-02).** The points come out in the *viewer's* world
    order ``(x, y, z)``, not the volume's array order ``(z, y, x)``: every
    consumer of this cloud — :func:`viewer3d_project`,
    :func:`viewer3d_project_persp`, :func:`render_points_frame` (whose default
    height ramp reads ``P[:, 2]``), :func:`viewer3d_fp_axes` (world up is
    ``+z``) and the point files ``mesh.read_points`` loads alongside it — treat
    the **third** component as world up. Returning ``(z, y, x)`` therefore laid
    the volume's slice axis across the screen and a tall CT stack displayed on
    its side; the height ramp coloured by the x index. The array-order
    primitive is still available as :func:`volops.vol_boundary_points`, which
    stays ``(z, y, x)`` on purpose (it feeds the ``(depth, row, col)``
    measurement stack). This function is the voxel-world → viewer-world
    boundary, so the flip happens exactly here.

    *spacing* is unchanged: ``(sz, sy, sx)``, matching the ``(D, H, W)`` array
    axes and :class:`volio.VolumeMeta.spacing_mm`, so ``meta.spacing_mm`` can
    still be passed straight through. It is reversed together with the indices.

    Returns ``(P, C, info)``: points (N, 3) float64 in physical units, colors
    (N, 3) in [0, 1], and ``info = {"shape", "downsampled_by", "threshold",
    "n_points", "axis_order"}`` (``axis_order`` is the literal ``"xyz"`` — an
    assertable marker of the convention above). Raises ``ValueError`` on a
    non-3-D or constant volume (no surface exists to walk around), or on a
    *spacing* that is not three finite positive numbers."""
    import volops                                 # lazy: keep studio import light
    v = np.ascontiguousarray(vol, dtype=np.float64)
    if v.ndim != 3:
        raise ValueError("volume must be 3-D (D, H, W), got %d-D" % (v.ndim,))
    if not np.isfinite(v).all():
        raise ValueError("volume has non-finite voxels (NaN/Inf) — refusing")
    if float(v.max()) == float(v.min()):
        raise ValueError("volume is constant — no surface to display")
    try:
        sp = np.asarray([float(s) for s in spacing], dtype=np.float64)
    except (TypeError, ValueError):
        raise ValueError("spacing must be a length-3 (sz, sy, sx) sequence of "
                         "numbers, got %r" % (spacing,)) from None
    # the (z,y,x) -> (x,y,z) flip below multiplies index by spacing axis-for-axis,
    # so a wrong-length or non-positive spacing must not broadcast silently.
    if sp.shape != (3,):
        raise ValueError("spacing must have length 3 (sz, sy, sx), got %r" % (spacing,))
    if not np.isfinite(sp).all() or np.any(sp <= 0.0):
        raise ValueError("spacing must be finite and positive, got %r" % (spacing,))
    orig_shape = v.shape                          # BEFORE any downsampling
    factor = 1
    while True:
        # Otsu threshold via histogram (float64 accumulation, 256 bins)
        hist, edges = np.histogram(v.ravel(), bins=256)
        w = hist.astype(np.float64)
        centers = (edges[:-1] + edges[1:]) / 2.0
        w0 = np.cumsum(w)
        w1 = w0[-1] - w0
        m0 = np.cumsum(w * centers)
        mu0 = np.divide(m0, w0, out=np.zeros_like(m0), where=w0 > 0)
        mu1 = np.divide(m0[-1] - m0, w1, out=np.zeros_like(m0), where=w1 > 0)
        between = w0 * w1 * (mu0 - mu1) ** 2
        thr = float(centers[int(np.argmax(between))])
        mask = (v > thr).astype(np.float64)
        if not mask.any() or mask.all():          # degenerate split: fall back to mean
            thr = float(v.mean())
            mask = (v > thr).astype(np.float64)
        shell = volops.vol_boundary(mask, connectivity=6)
        n = int(shell.sum())
        if n <= max_points or min(v.shape) <= 8:
            break
        v = volops.volume_downsample(v, 2, mode="mean")
        sp = sp * 2.0
        factor *= 2
    idx = np.argwhere(shell > 0.5)
    if not len(idx):
        raise ValueError("no boundary voxels above the Otsu threshold %.4g" % thr)
    # (z, y, x) voxel indices * (sz, sy, sx) -> physical, then reversed to the
    # viewer's world (x, y, z). Index and spacing are reversed TOGETHER, so an
    # anisotropic volume keeps sz on the world-up axis.
    P = np.ascontiguousarray((idx.astype(np.float64) * sp)[:, ::-1])
    vals = v[idx[:, 0], idx[:, 1], idx[:, 2]]
    lo, hi = float(vals.min()), float(vals.max())
    g = (vals - lo) / (hi - lo) if hi > lo else np.full(len(vals), 0.7)
    C = np.repeat((0.25 + 0.75 * g)[:, None], 3, axis=1)   # dark-to-light gray
    # orig_shape, not v.shape: v has been reassigned by downsampling, so for a
    # list-like input `v.shape` here would misreport the DOWNSAMPLED shape
    info = {"shape": tuple(int(s) for s in orig_shape),
            "downsampled_by": factor, "threshold": thr,
            "n_points": len(P), "axis_order": "xyz"}
    return P, C, info


def viewer3d_camera_fp(yaw_deg, pitch_deg):
    """First-person camera -> world-to-view rotation (3, 3).

    Same row convention as :func:`viewer3d_camera` (right, down-screen,
    forward) and — deliberately — the same rotation math: yaw spins about the
    world z axis, positive pitch tilts the LOOK direction up toward +z.
    ``yaw=0, pitch=0`` looks along +y with +z up on screen. The eye position is
    NOT part of the rotation; :func:`viewer3d_project_persp` subtracts it.
    Headless."""
    return viewer3d_camera(yaw_deg, pitch_deg)


def viewer3d_fp_axes(yaw_deg, pitch_deg):
    """WASD movement basis for the first-person camera -> (forward, right, up).

    forward is the full look direction (fly-style, pitch included — a museum
    walkthrough wants to glide toward whatever is being looked at), right is
    the horizontal strafe axis (independent of pitch by construction: the
    camera's right row never leaves the ground plane), up is world +z.
    Headless — unit tested against known yaw/pitch."""
    cam = viewer3d_camera_fp(yaw_deg, pitch_deg)
    return cam[2].copy(), cam[0].copy(), np.array([0.0, 0.0, 1.0])


#: first-person movement keys -> direction in the (forward, right, up) basis of
#: :func:`viewer3d_fp_axes` (module-level so the headless math is testable).
FP_MOVES = {"W": (1, 0, 0), "S": (-1, 0, 0), "A": (0, -1, 0), "D": (0, 1, 0),
            "E": (0, 0, 1), "Q": (0, 0, -1), "Space": (0, 0, 1)}

#: first-person vertical field of view (degrees): bounds, entrance default and
#: the per-keypress step for the +/- (or [ ]) keys.
FP_FOV_MIN, FP_FOV_MAX = 40.0, 100.0
FP_FOV_DEFAULT, FP_FOV_STEP = 70.0, 5.0


def fp_fov_adjust(fov_deg, delta_deg):
    """One +/- keypress on the first-person FOV: add *delta_deg* and clamp into
    ``[FP_FOV_MIN, FP_FOV_MAX]``. Headless — unit tested at both bounds."""
    return float(np.clip(float(fov_deg) + float(delta_deg), FP_FOV_MIN, FP_FOV_MAX))


def fp_move_vector(pressed, yaw_deg, pitch_deg):
    """World-space walk direction for a SET of held movement keys -> (3,) float.

    Sums the :data:`FP_MOVES` entries over *pressed* (unknown names are
    ignored) in the (forward, right, up) basis of :func:`viewer3d_fp_axes` —
    W+S cancels to zero, W+D walks the diagonal. The smooth-walk timer calls
    this every tick and multiplies by the per-tick step, replacing the old
    reliance on the OS key auto-repeat. Headless."""
    fwd, right, up = viewer3d_fp_axes(yaw_deg, pitch_deg)
    v = np.zeros(3)
    for name in pressed:
        d = FP_MOVES.get(name)
        if d is not None:
            v = v + fwd * d[0] + right * d[1] + up * d[2]
    return v


def fp_visible_edge_mask(edges, visible):
    """Near-plane clip for the first-person wireframe: keep only edges whose
    BOTH endpoints are visible. A segment with one endpoint at/behind the eye
    must be dropped whole — that endpoint's projected xy is meaningless (a
    negative view z would mirror it across the frame centre), so drawing the
    segment would smear a line through the view. edges (E, 2) int indices,
    visible (n,) bool -> (E,) bool mask. Headless."""
    E = np.asarray(edges, int)
    vis = np.asarray(visible, bool)
    if E.size == 0:
        return np.zeros((0,), bool)
    return vis[E[:, 0]] & vis[E[:, 1]]


def viewer3d_project_persp(points, cam, eye, fov_deg, size, near=1e-6):
    """Perspective projection through a first-person camera ->
    ``(xy (n, 2), depth (n,), visible (n,) bool)``.

    view = cam @ (P - eye); the vertical field of view *fov_deg* sets the focal
    length ``f = (size/2) / tan(fov/2)`` and screen xy is the classic
    ``view.xy * f / view.z`` about the frame centre. depth is the view-space
    forward coordinate; *visible* is the near-plane clip ``depth > near`` —
    points at or behind the eye MUST be dropped (their xy is meaningless and a
    negative z would mirror them across the centre). Headless — the unit tests
    pin forward points to the frame centre and reject points behind the eye."""
    P = np.asarray(points, np.float64).reshape(-1, 3)
    V = (P - np.asarray(eye, np.float64)) @ np.asarray(cam, np.float64).T
    z = V[:, 2]
    visible = z > float(near)
    f = 0.5 * float(size) / np.tan(np.radians(float(fov_deg)) / 2.0)
    zs = np.where(visible, z, 1.0)                # dummy divisor for clipped points
    xy = V[:, :2] * (f / zs)[:, None]
    xy += float(size) / 2.0
    return xy, z, visible


def render_points_frame(points, colors=None, yaw=35.0, pitch=25.0, zoom=1.0,
                        pan=(0.0, 0.0), size=480, point_px=2,
                        center=None, radius=None, background=(0.070, 0.078, 0.106)):
    """Software-rasterise a point cloud -> RGB float (size, size, 3) in [0, 1].

    Depth-sorted splats (far painted first) of *point_px* square pixels; *colors*
    is (n, 3) in [0, 1] or None for a height (world z) viridis ramp via
    imgio.apply_cmap. This single function is the render core of the interactive
    viewer, the cluster preview AND the tests/screenshots — one code path, no
    drift. Headless (numpy only).
    """
    P = np.asarray(points, np.float64).reshape(-1, 3)
    size = int(size)
    img = np.empty((size, size, 3), np.float64)
    img[:] = np.asarray(background, np.float64)
    if P.shape[0] == 0:
        return img
    # drop non-finite vertices up front: NaN/inf points cannot be splatted and
    # would otherwise emit a RuntimeWarning per frame from the float->int cast
    # (and poison the auto center/radius). Colors follow their points.
    finite = np.isfinite(P).all(axis=1)
    if not finite.all():
        P = P[finite]
        if colors is not None:
            ca = np.asarray(colors, np.float64).reshape(-1, 3)
            colors = ca[finite] if ca.shape[0] == finite.shape[0] else ca
        if P.shape[0] == 0:
            return img
    if center is None:
        center = 0.5 * (P.min(axis=0) + P.max(axis=0))
    if radius is None:
        radius = float(np.linalg.norm(P - center, axis=1).max()) or 1.0
    if colors is None:
        z = P[:, 2]
        span = float(z.max() - z.min())
        t = (z - z.min()) / span if span > 0 else np.zeros_like(z)
        from imgio import apply_cmap

        colors = apply_cmap(t.reshape(1, -1), name="viridis")[0]
    C = np.clip(np.asarray(colors, np.float64).reshape(-1, 3), 0.0, 1.0)
    if C.shape[0] != P.shape[0]:
        C = np.broadcast_to(C[:1], (P.shape[0], 3)).copy()
    xy, depth = viewer3d_project(P, viewer3d_camera(yaw, pitch), center, radius, zoom, pan, size)
    # painter's algorithm: paint far first so NEAR splats win. depth is the view
    # forward coordinate (larger = farther), so descending depth = far -> near.
    # NOTE(2026-08-31): two "faster splat" variants (pre-filter + padded canvas;
    # clip-into-discard-margin) were measured against this loop at 100k/250k pts
    # in the REAL frame path and were a wash for orbit and 20% SLOWER for the
    # walkthrough (the extra full-canvas copies / unconditional writes eat the
    # per-offset mask savings, and the masks auto-adapt when most points are
    # off-canvas at high zoom). The naive loop stays on purpose.
    order = np.argsort(depth)[::-1]
    xi = np.floor(xy[order, 0]).astype(int)
    yi = np.floor(xy[order, 1]).astype(int)
    Co = C[order]
    px = max(1, int(point_px))
    for dy in range(px):
        for dx in range(px):
            xs, ys = xi + dx, yi + dy
            ok = (xs >= 0) & (xs < size) & (ys >= 0) & (ys < size)
            img[ys[ok], xs[ok]] = Co[ok]
    return img


def render_points_frame_fp(points, colors=None, eye=(0.0, 0.0, 0.0), yaw=0.0,
                           pitch=0.0, fov_deg=70.0, size=480, point_px=2,
                           radius=None, background=(0.070, 0.078, 0.106)):
    """First-person software-rasterise -> RGB float (size, size, 3) in [0, 1].

    The walkthrough twin of :func:`render_points_frame`: same splat approach,
    but through :func:`viewer3d_project_persp` (perspective is the whole point
    of the mode — parallax and size-with-distance are what make a cloud feel
    like a place instead of a chart). Two cheap depth cues on top:

    * brightness fades with distance (linear toward ``4 * radius``, floored so
      far geometry stays legible against the navy background);
    * points nearer than ``0.8 * radius`` splat one pixel larger — painted as a
      second pass AFTER all farther points, which keeps the painter's algorithm
      globally correct (every near point is in front of every far point).

    *radius* is the scene scale for the cues (auto from the data if None).
    Headless (numpy only) — the same code path runs in tests and in the widget.
    """
    P = np.asarray(points, np.float64).reshape(-1, 3)
    size = int(size)
    img = np.empty((size, size, 3), np.float64)
    img[:] = np.asarray(background, np.float64)
    if P.shape[0] == 0:
        return img
    finite = np.isfinite(P).all(axis=1)           # same NaN policy as the orbit path
    if not finite.all():
        P = P[finite]
        if colors is not None:
            ca = np.asarray(colors, np.float64).reshape(-1, 3)
            colors = ca[finite] if ca.shape[0] == finite.shape[0] else ca
        if P.shape[0] == 0:
            return img
    if radius is None:
        c = 0.5 * (P.min(axis=0) + P.max(axis=0))
        radius = float(np.linalg.norm(P - c, axis=1).max()) or 1.0
    radius = max(float(radius), 1e-12)
    if colors is None:
        z = P[:, 2]
        span = float(z.max() - z.min())
        t = (z - z.min()) / span if span > 0 else np.zeros_like(z)
        from imgio import apply_cmap

        colors = apply_cmap(t.reshape(1, -1), name="viridis")[0]
    C = np.clip(np.asarray(colors, np.float64).reshape(-1, 3), 0.0, 1.0)
    if C.shape[0] != P.shape[0]:
        C = np.broadcast_to(C[:1], (P.shape[0], 3)).copy()
    # near plane scales with the scene (radius is floored at 1e-12 above, so
    # this is always > 0). It must NOT have an absolute floor: a cloud of
    # extent < ~1e-9 world units would then be entirely near-clipped (the eye
    # stands 1.5 * radius out, so max depth is ~2.5 * radius) and the FP view
    # would go permanently blank while the scale-free orbit view shows it fine.
    xy, depth, visible = viewer3d_project_persp(
        P, viewer3d_camera_fp(yaw, pitch), eye, fov_deg, size,
        near=1e-3 * radius)
    if not visible.any():
        return img
    xy, depth, C = xy[visible], depth[visible], C[visible]
    # depth cue 1: brightness attenuation with distance
    C = C * np.clip(1.0 - depth / (4.0 * radius), 0.30, 1.0)[:, None]
    px = max(1, int(point_px))
    near_thr = 0.8 * radius
    # far pass (base size) then near pass (base+1): each pass sorted far->near,
    # and the passes themselves are ordered far->near by the fixed threshold.
    for sel, p in ((depth >= near_thr, px), (depth < near_thr, px + 1)):
        if not sel.any():
            continue
        order = np.argsort(depth[sel])[::-1]
        xi = np.floor(xy[sel][order, 0]).astype(int)
        yi = np.floor(xy[sel][order, 1]).astype(int)
        Co = C[sel][order]
        for dy in range(p):
            for dx in range(p):
                xs, ys = xi + dx, yi + dy
                ok = (xs >= 0) & (xs < size) & (ys >= 0) & (ys < size)
                img[ys[ok], xs[ok]] = Co[ok]
    return img


def cluster_colors(n_points, clusters, selected=None):
    """Per-point colors for a clustered cloud -> (n_points, 3) float.

    Unclustered points are dark gray; clusters cycle a categorical palette.
    With *selected* set, that cluster gets the amber accent and every other
    point is dimmed — the viewer-side half of table-row -> cluster highlight.
    Headless."""
    palette = np.array([[0.09, 0.72, 0.65], [0.38, 0.55, 0.91], [0.61, 0.44, 0.86],
                        [0.30, 0.75, 0.42], [0.85, 0.42, 0.55], [0.80, 0.72, 0.35]])
    C = np.full((int(n_points), 3), 0.32, np.float64)
    for i, idx in enumerate(clusters):
        C[np.asarray(idx, int)] = palette[i % len(palette)]
    if selected is not None and 0 <= int(selected) < len(clusters):
        C *= 0.28                                    # dim everything ...
        C[np.asarray(clusters[int(selected)], int)] = [0.96, 0.65, 0.14]   # ... except the pick
    return C


def mesh_vertex_normals(V, F):
    """Area-weighted vertex normals (n, 3), unit length, for lambert shading.

    Face normals accumulated onto their vertices — the standard construction
    (same math as render3d's face normals, aggregated per vertex). Headless."""
    V = np.asarray(V, np.float64); F = np.asarray(F, int)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, F[:, k], fn)
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    return N / np.where(ln > 1e-12, ln, 1.0)


def validate_mesh_faces(V, F):
    """Fail-closed sanity check for a loaded triangle mesh: faces must be (m, 3)
    integer indices inside ``[0, len(V))``. Returns ``(V, F)`` as float64/int
    arrays; raises ValueError on a corrupt mesh (out-of-range or negative
    indices, wrong shape) so callers can log+flash instead of crashing later
    inside the renderer. Headless."""
    V = np.asarray(V, np.float64).reshape(-1, 3)
    F = np.asarray(F, int)
    if F.size:
        if F.ndim != 2 or F.shape[1] != 3:
            raise ValueError("mesh faces must be (m, 3), got shape %s" % (F.shape,))
        lo, hi = int(F.min()), int(F.max())
        if lo < 0 or hi >= V.shape[0]:
            raise ValueError("corrupt mesh: face index %d out of range for %d vertices"
                             % (lo if lo < 0 else hi, V.shape[0]))
    return V, F


def mesh_edges(F, cap=60000):
    """Unique undirected edges (E, 2) of a triangle mesh, or None when the count
    exceeds *cap* (the wireframe overlay skips itself rather than crawl)."""
    F = np.asarray(F, int)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    e = np.unique(np.sort(e, axis=1), axis=0)
    return None if e.shape[0] > int(cap) else e


def _to_qimage(arr, QtGui):
    import imgio

    a = np.asarray(arr)
    if a.ndim == 2:
        u8 = np.ascontiguousarray(imgio.to_uint8(np.clip(a, 0, 1)))
        h, w = u8.shape
        return QtGui.QImage(u8.data, w, h, w, QtGui.QImage.Format_Grayscale8).copy()
    if a.ndim == 3 and a.shape[2] == 3:
        u8 = np.ascontiguousarray(imgio.to_uint8(np.clip(a, 0, 1)))
        h, w, _ = u8.shape
        return QtGui.QImage(u8.data, w, h, 3 * w, QtGui.QImage.Format_RGB888).copy()
    return None



def _viewer3d_class(QtWidgets, QtGui, QtCore, tr, error):
    """The interactive 3-D viewer widget (point clouds + meshes).

    Software-rasterised on purpose — see the method-choice note above
    :func:`viewer3d_camera`: the same numpy render path runs on GL-less
    platforms (offscreen CI, thin Remote Desktop) and is fully unit-testable,
    at measured interactive rates for this repo's data sizes. Interaction:
    left-drag orbits (turntable), wheel zooms at the view centre, middle- or
    Shift-drag pans, ``R`` resets the home view, ``W`` toggles the mesh
    wireframe overlay. ``F`` toggles a first-person walkthrough mode
    (museum-style): WASD moves (fly along the look direction), Q/E/Space move
    down/up, Shift quadruples the step, left-drag looks around (mouse-look —
    pointer lock is fragile in Qt, drag-look is not), middle-/Shift-drag
    strafes in the view plane, the wheel adjusts the walk speed, ``+``/``-``
    (or ``]``/``[``) widen/narrow the field of view (40°–100°, shown in the
    HUD) and ``R`` returns to the walkthrough entrance and the default FOV;
    orbit state is untouched while walking, so ``F`` again resumes the orbit
    view exactly where it was. Movement is driven by a ~30 ms QTimer over the
    SET of held keys (auto-repeat events are ignored), so walking is smooth
    and diagonal (W+D) instead of at the mercy of the OS key auto-repeat; the
    mesh wireframe overlay also draws in first-person (perspective-projected,
    with segments touching the near plane clipped whole).
    Meshes draw as lambert-shaded vertex splats (vertex
    normals x view-direction light) plus an optional QPainter wireframe; very
    large clouds decimate uniformly to ``DRAG_BUDGET`` points during a drag or
    a wheel-zoom burst (the HUD then shows the honest "preview N pts" count)
    and re-render at full resolution on release / shortly after the last tick.
    """
    class Viewer3D(QtWidgets.QWidget):
        DRAG_BUDGET = 250000                   # points rendered per frame while interacting

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setMinimumSize(320, 300)
            self.setFocusPolicy(QtCore.Qt.StrongFocus)
            self.setMouseTracking(False)
            self._P = np.zeros((0, 3))          # displayed points (mesh: its vertices)
            self._colors = None                 # explicit per-point colors, or None
            self._ramp = None                   # cached height-ramp colors (per cloud)
            self._F = None                      # mesh faces, or None for a cloud
            self._V = None                      # mesh vertices proper (wireframe)
            self._VN = None                     # normals for the splat cloud
            self._edges = None                  # mesh wireframe edges (or None)
            self._wire = False
            self._clusters = []                 # index arrays for highlight mode
            self._selected = None               # highlighted cluster index
            self._center = np.zeros(3); self._radius = 1.0
            self._yaw, self._pitch, self._zoom = 35.0, 25.0, 1.0
            self._pan = [0.0, 0.0]
            self._fp = False                    # first-person walkthrough mode (F key)
            self._fp_yaw, self._fp_pitch = 0.0, 0.0
            self._eye = np.zeros(3)             # first-person camera position (world)
            self._fp_speed = 1.0                # walk-speed multiplier (wheel)
            self._fp_fov = FP_FOV_DEFAULT       # vertical FOV in degrees (+/- keys)
            self._fp_keys = set()               # currently held movement key names
            self._fp_mods = QtCore.Qt.NoModifier   # modifiers seen on the last key event
            self._move_timer = QtCore.QTimer(self)  # smooth continuous walk (~33 Hz)
            self._move_timer.setInterval(30)
            self._move_timer.timeout.connect(self._move_tick)
            self._drag = None                   # (mode, last QPoint) while a button is down
            self._frame = None                  # last rendered numpy frame (tests/screenshots)
            self._n_drawn = 0                   # points actually splatted last frame (HUD honesty)
            self._wheeling = False              # True during a wheel-zoom burst (decimated preview)
            self._wheel_timer = QtCore.QTimer(self)
            self._wheel_timer.setSingleShot(True)
            self._wheel_timer.setInterval(180)  # full re-render shortly after the last tick
            self._wheel_timer.timeout.connect(self._end_wheel)
            self.info = {"kind": "empty", "n_points": 0}
            self._last_context_menu = None
            self.screenshot_cb = None           # optional (viewer) -> None for tests / host
            self._build_actions()

        # ---- actions + right-click menu (the keys R / F / W and a screenshot) --- #
        CONTEXT_MENU_EXEC = True

        def _build_actions(self):
            def _a(text, tip, cb, checkable=False):
                act = QtGui.QAction(text, self)
                act.setToolTip(tip); act.setStatusTip(tip)
                act.setCheckable(checkable)
                act.triggered.connect(lambda _=False: cb())
                return act
            self.actions = {
                "reset_view": _a("Reset view\tR", "Home the orbit camera (yaw 35°, pitch 25°, zoom 1)",
                                 self.reset_view),
                "first_person": _a("First-person walkthrough (perspective)\tF",
                                   "Toggle orbit (orthographic) <-> first-person perspective camera",
                                   self.toggle_first_person, checkable=True),
                "wireframe": _a("Wireframe\tW", "Draw the mesh edges over the shaded splats",
                                self.toggle_wireframe, checkable=True),
                "screenshot": _a("Save screenshot…", "Save the rendered 3-D view as a PNG",
                                 self.save_screenshot),
            }
            self.actions["wireframe"].setEnabled(False)   # until a mesh with edges is shown

        def toggle_wireframe(self):
            if self._edges is None:
                return
            self._wire = not self._wire
            self._repaint()

        def _sync_actions(self):
            try:
                self.actions["wireframe"].setEnabled(self._edges is not None)
                self.actions["wireframe"].setChecked(bool(self._wire))
                self.actions["first_person"].setChecked(bool(self._fp))
            except (AttributeError, KeyError, RuntimeError):
                pass

        def save_screenshot(self):
            if self.screenshot_cb is not None:
                self.screenshot_cb(self)
                return
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, tr("Save 3-D screenshot"),
                                                            "view3d.png", "PNG (*.png);;All files (*)")
            if not path:
                return
            try:
                pixmap = _grab_picture(self)
                def write(temporary):
                    if not pixmap.save(temporary):
                        raise OSError("could not write %s" % path)
                from defs_io import atomic_write

                atomic_write(path, write, suffix=os.path.splitext(path)[1] or ".tmp")
            except Exception as e:
                error(self, "Could not save screenshot", "%s\n\n%s" % (path, e))

        def build_context_menu(self):
            self._sync_actions()
            menu = QtWidgets.QMenu(self)
            menu.addAction(self.actions["reset_view"])
            menu.addAction(self.actions["first_person"])
            menu.addAction(self.actions["wireframe"])
            menu.addSeparator()
            menu.addAction(self.actions["screenshot"])
            self._last_context_menu = menu
            return menu

        def contextMenuEvent(self, e):
            menu = self.build_context_menu()
            e.accept()
            if self.CONTEXT_MENU_EXEC:
                menu.exec(e.globalPos())

        # ---- data ----------------------------------------------------------- #
        def set_points(self, points, colors=None):
            """Show a point cloud (n, 3); *colors* (n, 3) in [0, 1] or None for a
            height ramp. Resets clusters/mesh state, keeps the camera."""
            self._P = np.asarray(points, np.float64).reshape(-1, 3)
            self._colors = None if colors is None else np.asarray(colors, np.float64)
            self._ramp = None                   # height ramp is per-cloud: recompute
            self._F = self._VN = self._edges = self._V = None
            self._clusters, self._selected = [], None
            self._refit(); self.info = {"kind": "points", "n_points": int(self._P.shape[0])}
            self._repaint()

        def set_mesh(self, V, F):
            """Show a triangle mesh: lambert-shaded splats + optional wireframe.

            The splat cloud is the vertices PLUS the face centroids (with face
            normals), which roughly doubles the surface sample density — a
            24.5k-vertex Itokawa reads as a surface instead of a dot sprinkle,
            still well inside the measured software-render budget."""
            Va = np.asarray(V, np.float64).reshape(-1, 3)
            self._F = np.asarray(F, int)
            fc = Va[self._F].mean(axis=1)                 # face centroids
            fn = np.cross(Va[self._F[:, 1]] - Va[self._F[:, 0]],
                          Va[self._F[:, 2]] - Va[self._F[:, 0]])
            ln = np.linalg.norm(fn, axis=1, keepdims=True)
            fn = fn / np.where(ln > 1e-12, ln, 1.0)
            self._V = Va                                  # true vertices (wireframe)
            self._P = np.concatenate([Va, fc])
            self._VN = np.concatenate([mesh_vertex_normals(Va, self._F), fn])
            self._edges = mesh_edges(self._F)
            self._colors = None
            self._ramp = None
            self._clusters, self._selected = [], None
            self._refit()
            self.info = {"kind": "mesh", "n_points": int(Va.shape[0]),
                         "n_faces": int(self._F.shape[0]),
                         "wireframe_available": self._edges is not None}
            self._repaint()

        def set_clusters(self, clusters, selected=None):
            """Color the current cloud by cluster membership (3-D feature
            inspection); *selected* highlights one cluster and dims the rest."""
            self._clusters = list(clusters)
            self._selected = selected
            self._repaint()

        def set_selected_cluster(self, i):
            self._selected = i
            self._repaint()

        def _refit(self):
            P = self._P[np.isfinite(self._P).all(axis=1)] if self._P.size else self._P
            if P.shape[0]:
                self._center = 0.5 * (P.min(axis=0) + P.max(axis=0))
                self._radius = float(np.linalg.norm(P - self._center, axis=1).max()) or 1.0
            else:
                self._center = np.zeros(3); self._radius = 1.0

        # ---- rendering ------------------------------------------------------ #
        def _point_colors(self, idx=None):
            """Per-point colors; *idx* restricts the computation to that index
            subset so the interaction-decimated path never does O(N) lighting."""
            if self._clusters:
                C = cluster_colors(self._P.shape[0], self._clusters, self._selected)
                return C if idx is None else C[idx]
            if self._VN is not None:
                VN = self._VN if idx is None else self._VN[idx]
                cam = (viewer3d_camera_fp(self._fp_yaw, self._fp_pitch) if self._fp
                       else viewer3d_camera(self._yaw, self._pitch))
                lam = np.clip(VN @ -cam[2], 0.0, 1.0) * 0.82 + 0.16
                return lam[:, None] * np.array([0.78, 0.82, 0.88])
            if self._colors is None:
                # Height-ramp cloud (set_points with no colors): the viridis
                # ramp depends only on the CLOUD's z extent, never the camera,
                # yet letting the renderer recompute it cost a measured
                # 7.4 ms/frame at 100k pts (26.8 -> 19.4 ms, -28%). Computed
                # once per cloud here instead. Full-resolution frames are
                # bit-identical to the in-render ramp (same math over the
                # same finite points); decimated interaction previews now KEEP
                # the full-cloud normalization instead of re-normalizing the
                # picked subset, so colors no longer shift while dragging.
                if self._ramp is None and self._P.shape[0]:
                    z = self._P[:, 2]
                    zf = z[np.isfinite(z)]
                    if zf.size:
                        lo = float(zf.min()); span = float(zf.max()) - lo
                        t = (z - lo) / span if span > 0 else np.zeros_like(z)
                        # non-finite rows are dropped by the renderer anyway —
                        # feed the cmap a real number, not NaN
                        t = np.where(np.isfinite(t), t, 0.0)
                        from imgio import apply_cmap

                        self._ramp = apply_cmap(t.reshape(1, -1), name="viridis")[0]
                if self._ramp is None:
                    return None
                return self._ramp if idx is None else self._ramp[idx]
            if idx is None:
                return self._colors
            return self._colors[idx] if self._colors.shape[0] == self._P.shape[0] \
                else self._colors

        def frame_rgb(self):
            """Render the current view -> RGB float array (the paintEvent core,
            exposed headless-style for tests and screenshots)."""
            size = max(64, min(self.width(), self.height()) or 480)
            P = self._P
            idx = None
            if ((self._drag is not None or self._wheeling)
                    and P.shape[0] > self.DRAG_BUDGET):
                # Uniform pick of exactly DRAG_BUDGET indices, chosen BEFORE the
                # color/lighting pass (no O(N) per-frame work while interacting).
                # A plain stride [::ceil(N/budget)] can undershoot the budget
                # badly (500,001 pts -> stride 3 -> 166,667 drawn); linspace
                # keeps the count honest at the advertised budget.
                idx = np.linspace(0, P.shape[0] - 1, self.DRAG_BUDGET).astype(np.intp)
                P = P[idx]
            C = self._point_colors(idx)
            self._n_drawn = int(P.shape[0])
            if self._fp:
                return render_points_frame_fp(
                    P, colors=C, eye=self._eye, yaw=self._fp_yaw,
                    pitch=self._fp_pitch, fov_deg=self._fp_fov, size=size,
                    point_px=2, radius=self._radius)
            return render_points_frame(
                P, colors=C, yaw=self._yaw, pitch=self._pitch, zoom=self._zoom,
                pan=self._pan, size=size, point_px=2,
                center=self._center, radius=self._radius)

        def _repaint(self):
            self._frame = None
            self.update()

        @_guard_paint
        def paintEvent(self, ev):
            if self._frame is None:
                self._frame = self.frame_rgb()
            qi = _to_qimage(self._frame, QtGui)
            with QtGui.QPainter(self) as p:
                p.fillRect(self.rect(), QtGui.QColor(colour("bg0")))
                if qi is not None:
                    # centred, unscaled (frame is already sized to the short side)
                    x0 = (self.width() - qi.width()) // 2
                    y0 = (self.height() - qi.height()) // 2
                    p.drawImage(x0, y0, qi)
                    if (self._wire and self._edges is not None and self._drag is None
                            and not self._fp_keys):   # skip while walking, like drags
                        # project only the true vertices (self._V): edges never
                        # reference the appended face centroids, and _P[:len(V)]
                        # is exactly _V — identical output, half the projection.
                        size = qi.width()
                        if self._fp:                  # perspective wire (walkthrough)
                            xy, _, vis = viewer3d_project_persp(
                                self._V, viewer3d_camera_fp(self._fp_yaw, self._fp_pitch),
                                self._eye, self._fp_fov, size, near=1e-3 * self._radius)
                            edges = self._edges[fp_visible_edge_mask(self._edges, vis)]
                        else:                         # orthographic wire (orbit)
                            xy, _ = viewer3d_project(
                                self._V, viewer3d_camera(self._yaw, self._pitch),
                                self._center, self._radius, self._zoom, self._pan, size)
                            edges = self._edges
                        pen = QtGui.QPen(QtGui.QColor(23, 184, 166, 90)); pen.setWidthF(1.0)
                        p.setPen(pen)
                        for a, b in edges:
                            p.drawLine(QtCore.QPointF(x0 + xy[a, 0], y0 + xy[a, 1]),
                                       QtCore.QPointF(x0 + xy[b, 0], y0 + xy[b, 1]))
                dec = (" · preview %d pts" % self._n_drawn
                       if 0 < self._n_drawn < self._P.shape[0] else "")
                head = ("%s · %d pts%s%s"
                        % (self.info.get("kind"), self.info.get("n_points", self._P.shape[0]),
                           (" · %d faces" % self.info["n_faces"]) if self._F is not None else "",
                           dec))
                if self._fp:
                    hint = (head + " · walk x%.2g · fov %.0f°   WASD=move · Q/E/Space=down/up"
                            " · Shift=fast · +/-=fov · drag=look · wheel=speed"
                            " · R=entrance · F=orbit"
                            % (self._fp_speed, self._fp_fov))
                else:
                    hint = (head + "   drag=orbit · wheel=zoom · shift/middle-drag=pan"
                            " · R=reset · F=walk%s"
                            % (" · W=wire" if self._edges is not None else ""))
                p.setPen(QtGui.QColor(colour("muted")))
                p.drawText(8, self.height() - 8, hint)

        # ---- interaction ---------------------------------------------------- #
        def reset_view(self):
            self._yaw, self._pitch, self._zoom = 35.0, 25.0, 1.0
            self._pan = [0.0, 0.0]
            self._repaint()

        def toggle_first_person(self):
            """F key: orbit <-> first-person walkthrough. Entering places the
            eye at the walkthrough entrance; leaving resumes the orbit camera
            untouched (its yaw/pitch/zoom/pan are never written while walking)
            and releases any still-held movement keys."""
            self._fp = not self._fp
            if self._fp:
                self._fp_home()
            else:
                self._fp_keys.clear()
                self._move_timer.stop()
            self._repaint()

        def _fp_home(self):
            """Walkthrough entrance: continue the current orbit line of sight —
            same yaw/pitch, eye on the scene perimeter at ``1.5 * radius`` from
            the centre, looking at the centre (the toggle reads as 'step into
            the view you were orbiting', not a camera jump). Walk speed and
            FOV reset to their defaults (R = 'take me back to the start')."""
            self._fp_yaw, self._fp_pitch = self._yaw, self._pitch
            cam = viewer3d_camera_fp(self._fp_yaw, self._fp_pitch)
            self._eye = self._center - cam[2] * (1.5 * self._radius)
            self._fp_speed = 1.0
            self._fp_fov = FP_FOV_DEFAULT

        def _fp_step(self, modifiers):
            """Per-keypress walk distance: scene-proportional (radius/50) times
            the wheel speed multiplier, x4 with Shift held."""
            boost = 4.0 if modifiers & QtCore.Qt.ShiftModifier else 1.0
            return self._radius / 50.0 * self._fp_speed * boost

        def mousePressEvent(self, e):
            if e.button() == QtCore.Qt.RightButton:
                self._drag = None                 # right button = context menu, not a drag
                return
            mode = ("pan" if (e.button() == QtCore.Qt.MiddleButton
                              or e.modifiers() & QtCore.Qt.ShiftModifier) else "orbit")
            self._drag = (mode, e.position().toPoint())

        def mouseMoveEvent(self, e):
            if self._drag is None:
                return
            mode, last = self._drag
            pos = e.position().toPoint()
            dx, dy = pos.x() - last.x(), pos.y() - last.y()
            if self._fp:
                if mode == "orbit":               # mouse-look: drag right turns right,
                    self._fp_yaw = (self._fp_yaw + 0.35 * dx) % 360.0      # drag up looks up
                    self._fp_pitch = float(np.clip(self._fp_pitch - 0.35 * dy, -89.0, 89.0))
                else:                             # strafe in the view plane (grab-the-world)
                    _fwd, right, up = viewer3d_fp_axes(self._fp_yaw, self._fp_pitch)
                    s = self._radius / 300.0
                    self._eye = self._eye - right * (dx * s) + up * (dy * s)
            elif mode == "orbit":
                self._yaw = (self._yaw + 0.5 * dx) % 360.0
                self._pitch = float(np.clip(self._pitch + 0.5 * dy, -89.0, 89.0))
            else:
                self._pan[0] += dx; self._pan[1] += dy
            self._drag = (mode, pos)
            self._repaint()

        def mouseReleaseEvent(self, e):
            self._drag = None
            self._repaint()                       # full-resolution re-render after a drag

        def wheelEvent(self, e):
            f = 1.25 if e.angleDelta().y() > 0 else 0.8
            if self._fp:
                # walking: the wheel tunes the WASD step size (HUD shows the
                # multiplier) — the view itself does not change, no re-render race
                self._fp_speed = float(np.clip(self._fp_speed * f, 0.05, 50.0))
                self._repaint()
                return
            self._zoom = float(np.clip(self._zoom * f, 0.02, 500.0))
            if self._P.shape[0] > self.DRAG_BUDGET:
                # same decimated preview as a drag; a short timer restores the
                # full-resolution render once the wheel burst ends
                self._wheeling = True
                self._wheel_timer.start()
            self._repaint()

        def _end_wheel(self):
            self._wheeling = False
            self._repaint()                       # full-resolution re-render after zooming

        def resizeEvent(self, e):
            super().resizeEvent(e)
            self._repaint()                       # frame is sized to the widget: re-render

        #: first-person movement keys -> direction in the (forward, right, up)
        #: basis of :func:`viewer3d_fp_axes` (module-level FP_MOVES; kept as a
        #: class attribute so tests and callers can read it off the widget)
        FP_MOVES = FP_MOVES

        #: Qt key -> movement-key name (shared by press and release handlers)
        FP_KEYNAMES = {QtCore.Qt.Key_W: "W", QtCore.Qt.Key_S: "S",
                       QtCore.Qt.Key_A: "A", QtCore.Qt.Key_D: "D",
                       QtCore.Qt.Key_E: "E", QtCore.Qt.Key_Q: "Q",
                       QtCore.Qt.Key_Space: "Space"}

        def _apply_fp_move(self, keys):
            """Advance the eye one step along the combined direction of *keys*
            (a set of FP_MOVES names) — the shared core of the immediate
            on-press step and the smooth-walk timer tick."""
            v = fp_move_vector(keys, self._fp_yaw, self._fp_pitch)
            if not v.any():
                return
            self._eye = self._eye + v * self._fp_step(self._fp_mods)
            if self._P.shape[0] > self.DRAG_BUDGET:
                # walking burst = same decimated preview as a wheel-zoom
                # burst; full re-render shortly after the last step
                self._wheeling = True
                self._wheel_timer.start()
            self._repaint()

        def _move_tick(self):
            """~30 ms continuous-walk tick while movement keys are held. The
            timer replaces the OS key auto-repeat (jerky, rate-dependent, no
            diagonals): press events only edit the held-key SET, this tick
            does the moving. Step per tick stays radius/50 * speed (* 4 with
            Shift) — the same feel as one auto-repeat used to give."""
            if not self._fp or not self._fp_keys:
                self._move_timer.stop()
                return
            self._apply_fp_move(self._fp_keys)

        def keyPressEvent(self, e):
            if e.key() == QtCore.Qt.Key_F:
                if not e.isAutoRepeat():          # holding F must not flicker modes
                    self.toggle_first_person()
                return
            if self._fp:
                self._fp_mods = e.modifiers()     # Shift boost read at each tick
                name = self.FP_KEYNAMES.get(e.key())
                if name is not None:
                    if not e.isAutoRepeat():      # auto-repeat is the timer's job now
                        self._fp_keys.add(name)
                        self._apply_fp_move({name})   # immediate step: stays responsive
                        self._move_timer.start()
                elif e.key() in (QtCore.Qt.Key_Plus, QtCore.Qt.Key_Equal,
                                 QtCore.Qt.Key_BracketRight):
                    self._fp_fov = fp_fov_adjust(self._fp_fov, FP_FOV_STEP)
                    self._repaint()
                elif e.key() in (QtCore.Qt.Key_Minus, QtCore.Qt.Key_BracketLeft):
                    self._fp_fov = fp_fov_adjust(self._fp_fov, -FP_FOV_STEP)
                    self._repaint()
                elif e.key() == QtCore.Qt.Key_R:
                    self._fp_home()
                    self._repaint()
                else:
                    super().keyPressEvent(e)
                return
            if e.key() == QtCore.Qt.Key_R:
                self.reset_view()
            elif e.key() == QtCore.Qt.Key_W and self._edges is not None:
                self.toggle_wireframe()
            else:
                super().keyPressEvent(e)

        def keyReleaseEvent(self, e):
            if self._fp and not e.isAutoRepeat():
                self._fp_mods = e.modifiers()
                name = self.FP_KEYNAMES.get(e.key())
                if name is not None:
                    self._fp_keys.discard(name)
                    if not self._fp_keys:
                        self._move_timer.stop()
                        self._repaint()           # full-res re-render after the walk
                    return
            super().keyReleaseEvent(e)

        def focusOutEvent(self, e):
            # focus loss eats the key-release events — a key must never stay
            # 'held' (endless walk) because the user Alt-Tabbed mid-step
            self._fp_keys.clear()
            self._move_timer.stop()
            super().focusOutEvent(e)
    return Viewer3D
