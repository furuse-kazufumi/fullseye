"""Render and bridge an *imported* 3-D object into the 2-D / volume perception
stack (numpy + scipy only).

:mod:`mesh` imports a 3-D object into plain arrays ``(V, F)``; this module makes
that object *pay rent* inside a library that otherwise speaks images and volumes.
It renders a mesh to the sorts the rest of the library already consumes and
bridges the three representations a physical-AI project juggles — surface mesh,
occupancy volume and signed-distance field:

    import fullseye as fs
    V, F = fs.read_mesh("gripper_target.stl")
    view = fs.render_mesh(V, F)                 # -> depth / silhouette / normals
    sdf, origin = fs.mesh_to_sdf(V, F, pitch=0.01)   # collision / grasp SDF
    occ, origin = fs.voxelize_solid(V, F, 0.01)      # interior-filled occupancy

Why this earns its place next to a 2-D vision suite: a robot needs to *look at*
the thing it will grasp (synthetic depth / silhouette templates for pose and
detection), and to reason about the *inside* of it (a solid occupancy grid or an
SDF for collision and grasp metrics). None of that is a 2-D operator, and all of
it is exactly what evis / onocollo / hillco reach for when they turn a MuJoCo
asset or a CAD part into perception input.

Pixel-centre convention (**one convention, library-wide — do not add 0.5**):

    The centre of pixel ``(row=r, col=c)`` **is** the continuous image coordinate
    ``(u, v) = (c, r)``, exactly. Columns are ``u = 0 .. W-1`` and rows are
    ``v = 0 .. H-1``; a pixel therefore covers ``[c-0.5, c+0.5) x [r-0.5, r+0.5)``
    and the image spans ``[-0.5, W-0.5] x [-0.5, H-0.5]``. This is the OpenCV
    convention and it is the one :func:`camera.depth_to_points` uses (its
    ``v, u = np.mgrid[0:H, 0:W]`` are pixel *centres*), the one :mod:`cadmap` and
    :mod:`visualhull` use, and the one the calibration modules use. The competing
    OpenGL convention — pixel *corners* at integers, centres at ``index + 0.5`` —
    is **not** used anywhere here. Mixing the two does not raise: it silently
    biases every depth by half a pixel, which is a systematic metrology error
    (measured on a tilted plane at ``fx = 241.4``: back-projected points sat
    3.9e-4 world units off the true plane, all on the same side).

    Consequently :func:`intrinsics_from_fov` puts the principal point at
    ``cx = (W - 1) / 2``, ``cy = (H - 1) / 2`` — the centre of that span.

Relation to :mod:`camera` (a *different* question from the pixel-centre one):
:mod:`camera` is OpenCV-handed (``+X`` right, ``+Y`` **down**, ``+Z`` forward)
while this module is OpenGL-handed (``+X`` right, ``+Y`` **up**, ``-Z`` forward).
The two share the pixel-centre convention and the intrinsics ``K``, but the
camera-space axes differ, so a camera-space point converts as::

    (x, y, z)_camera_py = (x, -y, -z)_render3d

In particular a :func:`render_mesh` ``depth`` map can be fed straight to
``camera.depth_to_points(depth, K)`` — ``depth`` is already ``-z_render3d``,
i.e. the positive ``+Z`` that :mod:`camera` expects — and the resulting cloud is
in the :mod:`camera` (y-down) frame; negate ``y`` and ``z`` to get back to
render3d camera space.

Frame / array conventions (matching the rest of the library):

  * ``depth``      float64 (H, W). The metric distance *in front of* the camera
                   along the view axis (positive), ``background`` where no
                   triangle covers the pixel. A pinhole camera looks down its
                   local ``-Z`` (OpenGL convention), so a visible point has
                   camera-space ``z < 0`` and ``depth = -z_camera > 0``. This is
                   the ``image`` data kind's grid with a metric (not [0,1]) range.
  * ``silhouette`` float64 (H, W) binary — the ``region`` data kind. 1 where a triangle
                   covers the pixel, 0 elsewhere.
  * ``normals``    float64 (H, W, 3) — per-face (flat) camera-space unit surface
                   normal oriented toward the camera; the zero vector where empty.
  * volumes        float64 / bool (D, H, W) indexed ``[z, y, x]`` — the ``volume``
                   sort (CT/MRI/depth-stack layout). ``origin`` is the float64
                   (3,) world ``(x, y, z)`` coordinate of the *corner* of cell
                   ``[0, 0, 0]``, so a world point maps to
                   ``floor((p - origin) / pitch)`` — the same convention
                   :func:`mesh.voxelize` uses.

Provenance:

  * Z-buffer hidden-surface removal — Catmull, "A Subdivision Algorithm for
    Computer Display of Curved Surfaces" (1974).
  * Barycentric / edge-function triangle rasterisation — standard (Pineda, "A
    Parallel Algorithm for Polygon Rasterization", 1988).
  * Ray–triangle intersection — Möller & Trumbore, "Fast, Minimum Storage
    Ray/Triangle Intersection" (1997), used for the inside/outside parity test.
  * ``look_at`` follows the classic ``gluLookAt`` construction.

Honest limitations — nothing here claims a capability its tests do not prove:

  * The rasteriser is a **z-buffer**: nearest opaque surface only. No
    transparency, no shading/lighting, no anti-aliasing (a pixel is in or out by
    its centre), and **no near-plane clipping** — a triangle with any vertex at
    or behind the camera is dropped whole, so a mesh that straddles the camera
    plane loses those faces. Frame the camera outside the mesh.
  * ``normals`` are **per-face flat** (one normal per triangle), not smooth /
    interpolated — a curved surface shows facets.
  * :func:`mesh_to_sdf` computes the **unsigned** distance from a *sampled*
    surface approximation (``mesh.sample_surface`` + a KD-tree), so it is an
    approximate distance whose error shrinks with the sample count; it slightly
    over-estimates near the surface. The **sign** comes from a +X ray-parity
    (even/odd crossing) test, which is only well defined for a **watertight**
    (closed, non-self-intersecting) mesh; on an open mesh the interior is
    ill-defined and the sign is unreliable.
  * :func:`voxelize_solid` likewise assumes a **watertight** mesh — a voxel is
    solid iff its centre is inside by the same odd-crossing parity. Sample points
    are nudged off the grid lattice by a sub-pitch epsilon so a ray never lands
    exactly on a shared edge / vertex (which would double-count a crossing); a
    coincidental exact hit on a non-perturbed feature can still misclassify a
    single voxel.

Fail-closed on untrusted geometry (like :mod:`mesh`): ``V`` / ``F`` shapes and
index ranges are validated, non-finite vertices are rejected, and the output size
is capped **before** allocation — ``width * height`` against ``MAX_PIXELS`` and
the voxel-grid cell count against ``MAX_VOXELS`` — so a hostile mesh or a tiny
pitch cannot allocate an unbounded buffer. Degenerate cameras / intrinsics raise
``ValueError``.
"""
from __future__ import annotations

import math

import native_kernels
import numpy as np

import mesh
from backend_safe import require_int_param, require_positive_finite

__all__ = [
    "render_mesh", "look_at", "intrinsics_from_fov", "auto_view",
    "mesh_to_sdf", "voxelize_solid", "marching_cubes",
    "MAX_PIXELS", "MAX_VOXELS",
]

#: Refuse a render larger than this many pixels (``width * height``).
MAX_PIXELS = 1 << 24            # 16,777,216 px (e.g. 4096 x 4096)
#: Refuse a voxel grid with more cells than this (guards the float64 SDF too).
MAX_VOXELS = 1 << 25            # ~33.5 M cells

_NEAR_EPS = 1e-9                # a vertex this close to / behind the camera is culled
_DET_EPS = 1e-12               # parallel ray / degenerate triangle threshold
_BARY_EPS = 1e-9               # pixel-coverage tolerance on barycentric coords
#: Distinct sub-pitch nudges keep interior-test rays off shared edges / vertices.
_EPS_P, _EPS_Q = 1.9e-4, 3.7e-4


# --------------------------------------------------------------------------- #
# validation (mirrors mesh.py's fail-closed guards)                           #
# --------------------------------------------------------------------------- #
def _mesh_arrays(V, F, allow_empty_faces: bool = False):
    """Coerce and validate ``(V, F)`` the way :mod:`mesh` does: float64 (nv, 3)
    finite vertices, int64 (nf, 3) faces with every index in range."""
    Vv = mesh._finite_points(V, "vertices", "render3d")
    Ff = np.asarray(F, np.int64)
    if Ff.size == 0:
        if not allow_empty_faces:
            raise ValueError("mesh has no faces")
        return Vv, np.zeros((0, 3), np.int64)
    if Ff.ndim != 2 or Ff.shape[1] != 3:
        raise ValueError("faces must be (M, 3) triangles, got %r" % (Ff.shape,))
    lo, hi = int(Ff.min()), int(Ff.max())
    if lo < 0 or hi >= Vv.shape[0]:
        raise ValueError("face index %d out of range for %d vertices"
                         % (hi if hi >= Vv.shape[0] else lo, Vv.shape[0]))
    return Vv, Ff


def _check_pose(pose) -> np.ndarray:
    P = np.asarray(pose, np.float64)
    if P.shape != (4, 4):
        raise ValueError("pose must be a 4x4 matrix, got %r" % (P.shape,))
    if not np.isfinite(P).all():
        raise ValueError("pose contains non-finite values")
    R = P[:3, :3]
    if abs(float(np.linalg.det(R))) < 1e-9:
        raise ValueError("pose rotation is degenerate (near-zero determinant)")
    return P


def _check_intrinsics(K) -> np.ndarray:
    M = np.asarray(K, np.float64)
    if M.shape != (3, 3):
        raise ValueError("intrinsics must be a 3x3 matrix, got %r" % (M.shape,))
    if not np.isfinite(M).all():
        raise ValueError("intrinsics contain non-finite values")
    if abs(M[0, 0]) < 1e-12 or abs(M[1, 1]) < 1e-12:
        raise ValueError("intrinsics have a zero focal length (fx or fy)")
    return M


def _check_size(width: int, height: int):
    w, h = int(width), int(height)
    if w <= 0 or h <= 0:
        raise ValueError("width and height must be positive, got %dx%d" % (w, h))
    if float(w) * float(h) > MAX_PIXELS:
        raise ValueError("%dx%d = %.3g pixels, over the %d cap (render3d.MAX_PIXELS)"
                         % (w, h, float(w) * float(h), MAX_PIXELS))
    return w, h


# --------------------------------------------------------------------------- #
# camera helpers                                                              #
# --------------------------------------------------------------------------- #
def look_at(eye, target, up=(0.0, 0.0, 1.0)) -> np.ndarray:
    """Build a 4x4 world->camera pose for a camera at *eye* looking at *target*.

    Follows the ``gluLookAt`` construction: the camera looks down its local
    ``-Z``, with local ``+X`` right and ``+Y`` up. Returns float64 (4, 4). Raises
    ``ValueError`` if *eye* and *target* coincide or *up* is parallel to the view
    direction (the frame would be degenerate).

    ★**空間彫刻には渡さないこと**。``carve`` / ``synthesize_silhouette`` は OpenCV
    規約(``X_cam = R X + t``、**+Z 前方**)なので、ここが返す 4x4 を ``M[:3,:3]``,
    ``M[:3,3]`` と割って渡すと全点がカメラ後方に落ち、**例外なく空のシルエット**が
    返る。あちらには :func:`visualhull.carve_look_at`(= ``fs.ledger.carve_look_at``)
    を使う。"""
    e = np.asarray(eye, np.float64).reshape(3)
    t = np.asarray(target, np.float64).reshape(3)
    u = np.asarray(up, np.float64).reshape(3)
    f = t - e
    fn = np.linalg.norm(f)
    # 一致・平行の判定は相対量(2026-11-05 敵対的検証 N7 の兄弟): 以前は fn < 1e-12 の絶対量で
    # 1e-13 離れた正しい視点を拒み、up を正規化せずに sn < 1e-9 と比べていた(|up| = 1e-12 の
    # up は直交でも「平行」)。
    ref = max(float(np.linalg.norm(e)), float(np.linalg.norm(t)))
    if not np.isfinite(fn) or fn == 0.0 or fn <= 4.0 * np.finfo(float).eps * ref:
        raise ValueError("look_at: eye and target coincide")
    f = f / fn
    un = np.linalg.norm(u)
    if not np.isfinite(un) or un == 0.0:
        raise ValueError("look_at: 'up' must be a finite non-zero vector")
    s = np.cross(f, u / un)
    sn = np.linalg.norm(s)
    if sn < 1e-9:
        raise ValueError("look_at: 'up' is parallel to the view direction")
    s = s / sn
    u2 = np.cross(s, f)
    R = np.stack([s, u2, -f], axis=0)             # rows: right, up, -forward
    pose = np.eye(4, dtype=np.float64)
    pose[:3, :3] = R
    pose[:3, 3] = -R @ e
    return pose


def intrinsics_from_fov(fov_deg: float, width: int, height: int) -> np.ndarray:
    """Pinhole intrinsics ``K`` (3x3) for a **vertical** field of view *fov_deg*.

    Square pixels (``fx == fy``). The principal point sits at the image centre
    **expressed in this library's pixel-centre convention**: the centre of pixel
    ``(row=r, col=c)`` is the continuous coordinate ``(u, v) = (c, r)``, so the
    columns run ``0 .. w-1`` and their midpoint — the image centre — is
    ``cx = (w - 1) / 2`` (likewise ``cy = (h - 1) / 2``), *not* ``w / 2``.
    ``w / 2`` would be the centre only under the OpenGL "pixel corners are
    integers" convention, which this library does not use; using it here puts the
    optical axis half a pixel off centre, and a mirrored scene then no longer
    renders to a mirrored image (measured: 54 of 4096 silhouette pixels disagree,
    depth off by up to 0.15 world units, on a 64x64 tilted quad). Matches
    OpenCV's ``initCameraMatrix2D``, which also uses ``(size - 1) * 0.5``, and
    :mod:`calibration3d`, which already takes ``((w-1)/2, (h-1)/2)`` as the image
    centre.

    Returns float64 (3, 3). Raises ``ValueError`` for a non-positive size or a
    field of view outside ``(0, 180)`` degrees."""
    w, h = int(width), int(height)
    if w <= 0 or h <= 0:
        raise ValueError("width and height must be positive, got %dx%d" % (w, h))
    fov = float(fov_deg)
    if not np.isfinite(fov) or fov <= 0.0 or fov >= 180.0:
        raise ValueError("fov_deg must be in (0, 180), got %r" % (fov_deg,))
    f = (h * 0.5) / np.tan(np.deg2rad(fov) * 0.5)
    K = np.array([[f, 0.0, (w - 1) * 0.5],
                  [0.0, f, (h - 1) * 0.5],
                  [0.0, 0.0, 1.0]], np.float64)
    return K


def auto_view(V, margin: float = 1.2, width: int = 256, height: int = 256):
    """Frame the mesh's bounding sphere -> ``(pose, K)``.

    Places the camera on ``+Z`` from the vertex centroid looking back down ``-Z``
    at a distance where the bounding sphere (grown by *margin*) fits the smaller
    image dimension, using a 45 deg vertical field of view. This is the default
    view :func:`render_mesh` uses when *pose* / *intrinsics* are not given.
    Returns ``(pose (4,4), K (3,3))``."""
    P = mesh._finite_points(V, "vertices", "auto_view")
    if P.shape[0] == 0:
        raise ValueError("auto_view needs at least one vertex")
    w, h = int(width), int(height)
    lo, hi = P.min(axis=0), P.max(axis=0)
    center = 0.5 * (lo + hi)
    radius = float(np.linalg.norm(P - center, axis=1).max())
    if not np.isfinite(radius) or radius <= 0.0:
        radius = 1.0                                # a single point: pick a scale
    m = max(float(margin), 1e-3)
    K = intrinsics_from_fov(45.0, w, h)
    f = float(K[1, 1])
    half_min = 0.5 * min(w, h)
    dist = m * f * radius / max(half_min, 1e-9)     # screen radius f*r/dist <= half_min/m
    dist = max(dist, radius * 1e-3 + 1e-6)
    eye = center + np.array([0.0, 0.0, dist], np.float64)
    pose = look_at(eye, center, up=(0.0, 1.0, 0.0))
    return pose, K


def _default_view(V, width, height):
    return auto_view(V, margin=1.2, width=width, height=height)


# --------------------------------------------------------------------------- #
# rasteriser (z-buffer)                                                       #
# --------------------------------------------------------------------------- #
def render_mesh(V, F, pose=None, intrinsics=None, width: int = 256,
                height: int = 256, background=np.inf, *,
                attributes: bool = False) -> dict:
    """Rasterise a triangle mesh to a depth image, silhouette and normal map.

    Returns a ``dict`` with:

      * ``depth``      float64 (H, W) — metric distance in front of the camera
                       (positive), *background* where no triangle covers the pixel.
      * ``silhouette`` float64 (H, W) binary ``region`` — 1 where covered.
      * ``normals``    float64 (H, W, 3) — per-face camera-space unit normal
                       toward the camera; zero where empty.

    *pose* is a 4x4 object->camera matrix (see :func:`look_at`); *intrinsics* is a
    3x3 pinhole ``K`` with ``fx, fy, cx, cy`` (see :func:`intrinsics_from_fov`).
    When either is ``None`` the missing one is taken from :func:`auto_view`, which
    frames the mesh. A correct barycentric **z-buffer** keeps the nearest surface
    per pixel (Catmull 1974); depth is perspective-correct (linear in ``1/z``).

    **Pixel centres are at integer coordinates**: ``depth[r, c]`` is the depth
    sampled by the ray through the continuous image point ``(u, v) = (c, r)`` —
    *not* ``(c + 0.5, r + 0.5)``. This is the library-wide convention (see the
    module docstring), so the result lines up pixel-for-pixel with
    :func:`camera.depth_to_points`, :mod:`cadmap` and :mod:`visualhull`; feeding
    ``depth`` to ``camera.depth_to_points(depth, K)`` back-projects onto the true
    surface to machine precision instead of half a pixel off it.

    Vectorised per triangle (each triangle rasterises its own screen bounding box
    with numpy) — there is no Python loop over image pixels. Empty ``F`` yields an
    all-*background* image. Raises ``ValueError`` on a bad mesh, a degenerate
    camera / intrinsics, or a ``width * height`` over ``MAX_PIXELS``."""
    w, h = _check_size(width, height)
    Vv, Ff = _mesh_arrays(V, F, allow_empty_faces=True)

    if pose is None or intrinsics is None:
        dpose, dK = _default_view(Vv, w, h)
    pose = dpose if pose is None else _check_pose(pose)
    K = dK if intrinsics is None else _check_intrinsics(intrinsics)

    fx, fy, cx, cy = float(K[0, 0]), float(K[1, 1]), float(K[0, 2]), float(K[1, 2])

    zbuf = np.full((h, w), np.inf, np.float64)      # z-test buffer (nearest wins)
    sil = np.zeros((h, w), np.float64)
    normals = np.zeros((h, w, 3), np.float64)
    # Per-pixel triangle id and perspective-correct barycentric weights. These let a
    # caller interpolate ANY per-vertex quantity exactly the way depth is interpolated
    # here, instead of guessing it from nearby vertices in 3-D. Measured 2026-09-02:
    # ``render_ao`` used inverse-distance weighting over the 3 nearest vertices, which
    # turns a coarse per-vertex field into polygonal cells — the mottling visible on
    # the ground plane of the article's hero render. Off by default because the shadow
    # pass calls this at 512x512 six times and only ever reads ``depth``.
    want_attr = bool(attributes)
    face = np.full((h, w), -1, np.int64) if want_attr else None
    bary = np.zeros((h, w, 3), np.float64) if want_attr else None

    def _pack(depth_img):
        out = {"depth": depth_img, "silhouette": sil, "normals": normals}
        if want_attr:
            out["face"] = face
            out["bary"] = bary
        return out

    if Ff.shape[0] == 0:
        depth = np.where(sil > 0, zbuf, background).astype(np.float64)
        return _pack(depth)

    R, t = pose[:3, :3], pose[:3, 3]
    Vc = Vv @ R.T + t                               # camera space (nv, 3)
    depth_v = -Vc[:, 2]                             # camera looks -Z; front is z<0
    safe = np.where(depth_v > _NEAR_EPS, depth_v, np.nan)
    su = fx * (Vc[:, 0] / safe) + cx               # screen column (x)
    sv = cy - fy * (Vc[:, 1] / safe)               # screen row (y up -> row down)

    A, B, C = Vc[Ff[:, 0]], Vc[Ff[:, 1]], Vc[Ff[:, 2]]
    fnorm = np.cross(B - A, C - A)                  # per-face normal (camera space)
    fn = np.linalg.norm(fnorm, axis=1, keepdims=True)
    fnorm = fnorm / np.maximum(fn, 1e-12)
    centroid = (A + B + C) / 3.0
    flip = np.einsum("ij,ij->i", fnorm, centroid) > 0.0   # orient toward camera
    fnorm[flip] *= -1.0

    # ---- vectorised rasterisation (2026-09-03) ---------------------------------
    # Until 2026-09-03 this was a Python ``for ti in range(M)`` loop that rasterised
    # each triangle's own screen bounding box with numpy. That is fine for 50k
    # faces (~1 s) but the Itokawa hero now subdivides the Gaskell model to
    # ~1.5 m facets (≥ 500k faces) and the loop alone cost ~40 s per pass, three
    # passes per render. The loop is replaced by a **chunked all-triangles-at-once**
    # rasteriser that evaluates *exactly the same arithmetic* (same barycentric
    # formulas, same perspective-correct ``1/z`` interpolation, same
    # ``_BARY_EPS`` / ``_DET_EPS``) over the flattened (triangle, pixel) pairs of
    # every bounding box. Tie-breaking is preserved too: the loop kept the FIRST
    # triangle that reached a pixel at a given depth (strict ``<``), so the pairs
    # are lexsorted by (pixel, depth, triangle index) before the nearest-per-pixel
    # winner is taken and compared strictly against the running z-buffer.
    # ``tests/test_render3d.py::test_vectorised_rasteriser_matches_loop`` pins the
    # bit-exact equivalence (depth / silhouette / normals / face / bary).
    import native_kernels
    if not native_kernels.try_raster_mesh(Ff, su, sv, depth_v, fnorm, zbuf, sil, normals, face, bary):
        _raster_all(Ff, su, sv, depth_v, fnorm, w, h, zbuf, sil, normals,
                    face, bary, want_attr)

    depth = np.where(sil > 0, zbuf, background).astype(np.float64)
    return _pack(depth)


#: Upper bound on flattened (triangle, pixel) pairs held in memory per chunk.
_RASTER_PAIR_CHUNK = 3_000_000
_DEPTH_TILE = 32


def _visible_after_seed(ids, d, u, v, rows, cols, npx, zbuf):
    """タイルの奥端が手前にある面を除く。 / Omit faces whose tiles are already entirely nearer."""
    tile = _DEPTH_TILE
    keep = np.ones(ids.size, dtype=bool)
    large = np.flatnonzero(npx >= tile * tile)
    if not large.size:
        return keep
    h, w = zbuf.shape
    tile_far = np.maximum.reduceat(zbuf, np.arange(0, h, tile), axis=0)
    tile_far = np.maximum.reduceat(tile_far, np.arange(0, w, tile), axis=1)
    candidates = ids[large]
    depths = d[candidates]
    near = depths.min(axis=1)
    far = depths.max(axis=1)
    # 視点近傍や極端な座標は従来どおり画素単位で処理する。 / Keep per-pixel tests for extreme coordinates and depths.
    eligible = ((near >= 0.5 * far) & (far < 1e100)
                & (np.abs(u[candidates]) < 1e100).all(axis=1) & (np.abs(v[candidates]) < 1e100).all(axis=1))
    # 許容される負の重みと丸めの分だけ深度の下限を手前に置く。
    # Move the lower depth bound forward for tolerated negative weights and rounding.
    margin = 16 * _BARY_EPS + 64 * np.finfo(np.float64).eps
    for i in np.flatnonzero(eligible):
        candidate = candidates[i]
        r0, r1 = rows[0][candidate] // tile, rows[1][candidate] // tile + 1
        c0, c1 = cols[0][candidate] // tile, cols[1][candidate] // tile + 1
        if tile_far[r0:r1, c0:c1].max() < near[i] / (1.0 + margin):
            keep[large[i]] = False
    return keep


def _raster_all(Ff, su, sv, depth_v, fnorm, w, h, zbuf, sil, normals,
                face, bary, want_attr) -> None:
    """Rasterise every triangle into the shared buffers (in place), vectorised over
    (triangle, pixel) pairs and chunked to ``_RASTER_PAIR_CHUNK`` pairs.

    Semantics are identical to the historical per-triangle loop (see the caller):
    pixel centres at integer coordinates, no near-plane clipping (a triangle with
    any vertex at depth ≤ ``_NEAR_EPS`` is dropped), degenerate screen triangles
    dropped, first-triangle-wins on exact depth ties."""
    M = Ff.shape[0]
    if M == 0:
        return
    d = depth_v[Ff]                                   # (M,3)
    u = su[Ff]
    v = sv[Ff]
    ok = np.all(d > _NEAR_EPS, axis=1)
    with np.errstate(invalid="ignore"):
        cmin = np.floor(np.nanmin(u, axis=1))
        cmax = np.ceil(np.nanmax(u, axis=1))
        rmin = np.floor(np.nanmin(v, axis=1))
        rmax = np.ceil(np.nanmax(v, axis=1))
    ok &= np.isfinite(cmin) & np.isfinite(cmax) & np.isfinite(rmin) & np.isfinite(rmax)
    cmin = np.clip(np.where(ok, cmin, 0), 0, w - 1).astype(np.int64)
    cmax = np.clip(np.where(ok, cmax, -1), -1, w - 1).astype(np.int64)
    rmin = np.clip(np.where(ok, rmin, 0), 0, h - 1).astype(np.int64)
    rmax = np.clip(np.where(ok, rmax, -1), -1, h - 1).astype(np.int64)
    ok &= (cmin <= cmax) & (rmin <= rmax)
    u0, u1, u2 = u[:, 0], u[:, 1], u[:, 2]
    v0, v1, v2 = v[:, 0], v[:, 1], v[:, 2]
    with np.errstate(invalid="ignore"):
        denom = (v1 - v2) * (u0 - u2) + (u2 - u1) * (v0 - v2)
    ok &= np.isfinite(denom) & (np.abs(denom) >= _DET_EPS)
    ids = np.nonzero(ok)[0]
    if ids.size == 0:
        return
    bw = cmax[ids] - cmin[ids] + 1
    bh = rmax[ids] - rmin[ids] + 1
    npx = bw * bh
    cum = np.cumsum(npx, dtype=np.int64)
    inv_all = np.zeros(M, np.float64)
    inv_all[ids] = 1.0 / denom[ids]
    d0, d1, d2 = d[:, 0], d[:, 1], d[:, 2]

    total_pairs = int(cum[-1])
    base = 0
    seed = 0
    # 大きく重なる面で、先頭の面が明確に手前にあるときだけ先に描画する。
    # Draw a seed only when broad, overlapping faces have nearer faces at the head.
    if (ids.size >= 12 and min(w, h) >= 2 * _DEPTH_TILE and total_pairs >= 6 * w * h
            and cum[1] >= w * h and np.abs(denom[ids[:2]] * 0.5).sum() >= w * h
            and d[ids[:2]].max() < d[ids[4:8]].min()
            and npx[2:].max() >= _DEPTH_TILE ** 2
            and all(mode in ("warn", "ignore") for mode in np.geterr().values())):
        seed = int(cum[1])
    while base < total_pairs:
        if seed and base == seed:
            seed = 0
            visible = _visible_after_seed(ids[2:], d, u, v, (rmin, rmax), (cmin, cmax), npx[2:], zbuf)
            if not visible.all():
                ids = ids[2:][visible]
                if ids.size == 0:
                    break
                # 面番号と順序を維持する。 / Preserve original face indices and submission order.
                bw = bw[2:][visible]
                cum = np.cumsum(npx[2:][visible], dtype=np.int64)
                total_pairs = int(cum[-1])
                base = 0
        stop = min(base + _RASTER_PAIR_CHUNK, total_pairs)
        if seed:
            stop = min(stop, seed)
        pair = np.arange(base, stop, dtype=np.int64)
        pos = np.searchsorted(cum, pair, side="right")
        tri = ids[pos]
        prev = np.where(pos > 0, cum[np.maximum(pos - 1, 0)], 0)
        k = pair - prev
        bw_r = bw[pos]
        # Pixel-centre convention (see the module docstring): the centre of pixel
        # ``(row=r, col=c)`` IS the continuous coordinate ``(u, v) = (c, r)`` —
        # integer, matching :func:`camera.depth_to_points`'s ``np.mgrid[0:H, 0:W]``.
        # Do NOT add 0.5 here: that is the OpenGL "pixel corners are integers"
        # convention and mixing the two silently shifts depth by half a pixel.
        pr = rmin[tri] + k // bw_r
        pc = cmin[tri] + k % bw_r
        px = pc.astype(np.float64)
        py = pr.astype(np.float64)
        inv = inv_all[tri]
        tu0, tu1, tu2 = u0[tri], u1[tri], u2[tri]
        tv0, tv1, tv2 = v0[tri], v1[tri], v2[tri]
        l0 = ((tv1 - tv2) * (px - tu2) + (tu2 - tu1) * (py - tv2)) * inv
        l1 = ((tv2 - tv0) * (px - tu2) + (tu0 - tu2) * (py - tv2)) * inv
        l2 = 1.0 - l0 - l1
        inside = (l0 >= -_BARY_EPS) & (l1 >= -_BARY_EPS) & (l2 >= -_BARY_EPS)
        td0, td1, td2 = d0[tri], d1[tri], d2[tri]
        inv_d = l0 / td0 + l1 / td1 + l2 / td2         # perspective-correct depth
        with np.errstate(divide="ignore", invalid="ignore"):
            zpix = 1.0 / inv_d
        keep = inside & np.isfinite(zpix)
        if not keep.any():
            base = stop
            continue
        tri, pr, pc, zpix = tri[keep], pr[keep], pc[keep], zpix[keep]
        l0, l1, l2 = l0[keep], l1[keep], l2[keep]
        td0, td1, td2 = td0[keep], td1[keep], td2[keep]
        pix = pr * w + pc
        # nearest per pixel, first triangle wins exact ties (= the loop's strict '<')
        order = np.lexsort((tri, zpix, pix))
        pix_s = pix[order]
        first = np.empty(pix_s.size, bool)
        first[0] = True
        first[1:] = pix_s[1:] != pix_s[:-1]
        win = order[first]
        closer = zpix[win] < zbuf.reshape(-1)[pix[win]]
        win = win[closer]
        if win.size:
            r_w, c_w = pr[win], pc[win]
            zbuf[r_w, c_w] = zpix[win]
            sil[r_w, c_w] = 1.0
            normals[r_w, c_w] = fnorm[tri[win]]
            if want_attr:
                face[r_w, c_w] = tri[win]
                # Perspective-correct vertex weights: the screen-space barycentric
                # ``l_i`` divided by that vertex's depth and renormalised by the same
                # ``1/zpix`` the depth interpolation above uses. Screen-space ``l_i``
                # alone would be affine-correct only — on the ground plane, seen at a
                # grazing angle, that is exactly where the error is largest.
                zw = zpix[win]
                bary[r_w, c_w] = np.stack(
                    [l0[win] * zw / td0[win], l1[win] * zw / td1[win],
                     l2[win] * zw / td2[win]], axis=-1)
        base = stop


# --------------------------------------------------------------------------- #
# inside / outside parity (Möller-Trumbore) — shared by SDF & solid voxels    #
# --------------------------------------------------------------------------- #
def _line_crossings(A, B, C, o, axis: int) -> np.ndarray:
    """Sorted coordinates (along world *axis*) where the infinite line through *o*
    parallel to *axis* crosses the triangles ``(A, B, C)``. Vectorised
    Möller-Trumbore; both sides of *o* are returned (it is a line, not a ray) so a
    caller can count crossings on either side for an even/odd parity test."""
    prepared = _prepare_line_crossings(A, B, C, axis)
    return _line_crossings_prepared(A, o, axis, prepared)


def _prepare_line_crossings(A, B, C, axis: int):
    """Terms that are invariant across parallel parity-test lines."""
    d = np.zeros(3, np.float64)
    d[axis] = 1.0
    e1 = B - A
    e2 = C - A
    hvec = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, hvec)
    nonpar = np.abs(det) > _DET_EPS
    inv = np.zeros_like(det)
    inv[nonpar] = 1.0 / det[nonpar]
    return e1, e2, hvec, nonpar, inv


def _line_crossings_prepared(A, o, axis: int, prepared) -> np.ndarray:
    e1, e2, hvec, nonpar, inv = prepared
    s = o[None, :] - A
    u = np.einsum("ij,ij->i", s, hvec) * inv
    q = np.cross(s, e1)
    v = q[:, axis] * inv                            # d . q  (d is a unit basis axis)
    t = np.einsum("ij,ij->i", e2, q) * inv
    valid = (nonpar & (u >= -_BARY_EPS) & (u <= 1.0 + _BARY_EPS)
             & (v >= -_BARY_EPS) & (u + v <= 1.0 + _BARY_EPS))
    coords = o[axis] + t[valid]
    coords = coords[np.isfinite(coords)]
    coords.sort()
    return coords


def _interior_mask(A, B, C, origin, dims, pitch: float, axis: int) -> np.ndarray:
    """Boolean occupancy of voxel *centres* inside a watertight mesh, by odd
    crossing parity of a line parallel to world *axis*.

    *origin* is world ``(x, y, z)``; *dims* is ``(nx, ny, nz)`` cell counts.
    Returns a world-indexed bool array ``(nx, ny, nz)`` (the caller transposes to
    the ``(D, H, W)`` volume layout). Rays are nudged off the lattice by a
    sub-pitch epsilon so they never strike a shared edge / vertex exactly."""
    n = (int(dims[0]), int(dims[1]), int(dims[2]))
    found = native_kernels.try_lists("solid_cells", [A, B, C, origin], [*n, pitch, int(axis)], n)
    if found is not None:
        return found != 0
    occ = np.zeros(n, bool)
    a = int(axis)
    p, q = [ax for ax in (0, 1, 2) if ax != a]
    centers_a = origin[a] + (np.arange(n[a]) + 0.5) * pitch
    prepared = _prepare_line_crossings(A, B, C, a)
    for ip in range(n[p]):
        cp = origin[p] + (ip + 0.5) * pitch + _EPS_P * pitch
        for iq in range(n[q]):
            cq = origin[q] + (iq + 0.5) * pitch + _EPS_Q * pitch
            o = np.zeros(3, np.float64)
            o[p], o[q] = cp, cq
            cross = _line_crossings_prepared(A, o, a, prepared)
            if cross.size == 0:
                continue
            cnt = np.searchsorted(cross, centers_a, side="left")
            inside = (cnt % 2) == 1
            if not inside.any():
                continue
            sl = [None, None, None]
            sl[p], sl[q], sl[a] = ip, iq, slice(None)
            occ[tuple(sl)] = inside
    return occ


def _grid_dims(lo, hi, pitch: float, mode: str):
    """Per-axis cell counts over ``[lo, hi]`` at *pitch*. ``mode='cover'`` matches
    :func:`mesh.voxelize` (``floor(span/pitch) + 1``); ``mode='ceil'`` rounds up
    to fully enclose a padded box. Caps the total cell count before allocation."""
    span = np.asarray(hi, np.float64) - np.asarray(lo, np.float64)
    if mode == "cover":
        dims = np.maximum(np.floor(span / pitch) + 1.0, 1.0)
    else:
        dims = np.maximum(np.ceil(span / pitch), 1.0)
    cells = float(np.prod(dims))
    if not np.isfinite(cells) or cells > MAX_VOXELS:
        raise ValueError("pitch %g gives a %s grid (%.3g cells), over the %d cap "
                         "(render3d.MAX_VOXELS) — use a larger pitch"
                         % (pitch, tuple(int(d) for d in dims), cells, MAX_VOXELS))
    return dims.astype(np.int64)


# --------------------------------------------------------------------------- #
# mesh <-> volume <-> SDF bridges                                             #
# --------------------------------------------------------------------------- #
def voxelize_solid(V, F, pitch: float, fill_axis: int = 2):
    """Solid (interior-filled) voxel occupancy of a watertight mesh -> ``(occ,
    origin)``.

    Complements :func:`mesh.voxelize` (surface only): a cell is occupied iff its
    centre lies **inside** the mesh, decided by scanline parity — the count of
    surface crossings of a line parallel to world axis *fill_axis* (0=x, 1=y,
    2=z) is odd. *occ* is a bool ``(D, H, W)`` volume indexed ``[z, y, x]`` and
    *origin* is the float64 (3,) bounding-box minimum (world ``x, y, z``), on the
    same grid :func:`mesh.voxelize` would use (``floor(span / pitch) + 1`` cells
    per axis) so the two are directly comparable.

    Assumes a **watertight** mesh — for an open or self-intersecting mesh the
    odd-crossing interior is ill-defined, and an open mesh gives a ``UserWarning``. Sample rays are nudged off the grid
    lattice so a shared edge / vertex is not double-counted, but a coincidental
    exact feature hit can still misclassify a lone voxel. Raises ``ValueError`` on
    a bad mesh, a non-positive pitch, an out-of-range *fill_axis*, or a grid over
    ``MAX_VOXELS``."""
    Vv, Ff = _mesh_arrays(V, F)
    pitch = float(pitch)
    if not np.isfinite(pitch) or pitch <= 0.0:
        raise ValueError("pitch must be > 0, got %r" % (pitch,))
    if int(fill_axis) not in (0, 1, 2):
        raise ValueError("fill_axis must be 0, 1 or 2 (x, y, z), got %r" % (fill_axis,))
    from mesh_props import _warn_if_open
    _warn_if_open(Vv, Ff, "voxelize_solid", "inside and outside are not defined and cells can be missing")
    A, B, C = Vv[Ff[:, 0]], Vv[Ff[:, 1]], Vv[Ff[:, 2]]
    lo = np.minimum(np.minimum(A.min(0), B.min(0)), C.min(0))
    hi = np.maximum(np.maximum(A.max(0), B.max(0)), C.max(0))
    dims = _grid_dims(lo, hi, pitch, "cover")
    occ_world = _interior_mask(A, B, C, lo, dims, pitch, int(fill_axis))
    occ = np.ascontiguousarray(occ_world.transpose(2, 1, 0))     # (nx,ny,nz)->(nz,ny,nx)
    return occ, lo.astype(np.float64)


def _query_sdf_grid(tree, xc, yc, zc):
    """Query grid centres in bounded z slabs, returning ``(z, y, x)`` distances."""
    nx, ny, nz = len(xc), len(yc), len(zc)
    dist = np.empty((nz, ny, nx), np.float64)
    YY, XX = np.meshgrid(yc, xc, indexing="ij")
    xy = np.stack([XX, YY], axis=-1).reshape(-1, 2)
    slab = max(1, min(nz, 1_000_000 // max(nx * ny, 1)))
    for z0 in range(0, nz, slab):
        zs = zc[z0:z0 + slab]
        centers = np.empty((zs.size, xy.shape[0], 3), np.float64)
        centers[..., :2] = xy[None]
        centers[..., 2] = zs[:, None]
        dist[z0:z0 + slab] = tree.query(centers.reshape(-1, 3))[0].reshape(
            zs.size, ny, nx)
    return dist


def mesh_to_sdf(V, F, pitch=None, grid=None, pad: float = 0.1, samples=None):
    """Signed-distance field of a watertight mesh -> ``(sdf, origin)``.

    *sdf* is a float64 ``(D, H, W)`` volume indexed ``[z, y, x]``: the (approximate)
    Euclidean distance from each voxel centre to the mesh surface, **negative
    inside** and positive outside. *origin* is the float64 (3,) world ``(x, y, z)``
    corner of cell ``[0, 0, 0]``.

    The grid pads the mesh bounding box by *pad* times its largest extent on every
    side. Give either *pitch* (world cell size) or *grid* (an int = cells across
    the largest padded span); with neither, a 32-cell grid is used.

    Method (and its honest limits): the **unsigned** distance is the nearest of a
    dense area-weighted surface sampling (``mesh.sample_surface`` + a
    ``scipy.spatial.cKDTree``) — an approximation that improves with *samples* and
    slightly over-estimates near the surface. The **sign** is a +X ray-parity
    (even/odd crossing) inside test, which requires a **watertight** mesh; on an
    open mesh the interior — and thus the sign — is undefined. Raises
    ``ValueError`` on a bad mesh, a non-positive pitch, or a grid over
    ``MAX_VOXELS``."""
    from scipy.spatial import cKDTree

    Vv, Ff = _mesh_arrays(V, F)
    A, B, C = Vv[Ff[:, 0]], Vv[Ff[:, 1]], Vv[Ff[:, 2]]
    lo = np.minimum(np.minimum(A.min(0), B.min(0)), C.min(0))
    hi = np.maximum(np.maximum(A.max(0), B.max(0)), C.max(0))
    extent = float((hi - lo).max())
    if not np.isfinite(extent) or extent <= 0.0:
        raise ValueError("degenerate mesh: zero bounding-box extent, no SDF to build")
    padw = float(pad) * extent
    lo_p, hi_p = lo - padw, hi + padw
    span = float((hi_p - lo_p).max())

    if pitch is not None:
        pitch = float(pitch)
        if not np.isfinite(pitch) or pitch <= 0.0:
            raise ValueError("pitch must be > 0, got %r" % (pitch,))
    else:
        g = int(grid) if grid is not None else 32
        if g <= 0:
            raise ValueError("grid must be > 0, got %r" % (grid,))
        pitch = span / g

    dims = _grid_dims(lo_p, hi_p, pitch, "ceil")
    nx, ny, nz = int(dims[0]), int(dims[1]), int(dims[2])

    ns = int(samples) if samples is not None else max(20000, 8 * Ff.shape[0])
    surf = mesh.sample_surface(Vv, Ff, ns, seed=0)
    tree = cKDTree(surf)

    xc = lo_p[0] + (np.arange(nx) + 0.5) * pitch
    yc = lo_p[1] + (np.arange(ny) + 0.5) * pitch
    zc = lo_p[2] + (np.arange(nz) + 0.5) * pitch
    dist = _query_sdf_grid(tree, xc, yc, zc)

    inside_world = _interior_mask(A, B, C, lo_p, dims, pitch, 0)   # +X parity
    inside = inside_world.transpose(2, 1, 0)                       # -> (D, H, W)
    dist[inside] *= -1.0
    sdf = dist
    return sdf, lo_p.astype(np.float64)


def marching_cubes(vol, level: float):
    """Extract a triangle mesh from a scalar volume at iso-value *level* ->
    ``(V, F)`` matching :mod:`mesh` (float64 (nv, 3), int64 (nf, 3)).

    **Optional** — thin wrapper over ``skimage.measure.marching_cubes`` (Lorensen
    & Cline 1987), imported lazily so :mod:`render3d`'s numpy/scipy core never
    depends on scikit-image. Turns a :func:`mesh_to_sdf` field (``level=0``) or a
    :func:`voxelize_solid` occupancy back into a surface. Raises a clear
    ``ImportError`` telling the caller to ``pip install scikit-image`` when the
    optional extra is absent. Vertices are in voxel-index space; add your grid
    ``origin`` and multiply by ``pitch`` to place them in world coordinates."""
    try:
        from skimage import measure
    except ImportError as e:                        # pragma: no cover - extra absent
        raise ImportError("marching_cubes needs scikit-image (an optional extra): "
                          "pip install scikit-image") from e
    A = np.asarray(vol, np.float64)
    if A.ndim != 3:
        raise ValueError("vol must be a 3-D volume (D, H, W), got %r" % (A.shape,))
    verts, faces, _, _ = measure.marching_cubes(A, level=float(level))
    return np.ascontiguousarray(verts, np.float64), np.ascontiguousarray(faces, np.int64)


# --------------------------------------------------------------------------- #
# Terrain relief — fBm displacement, sea/highland mask, boulder scattering     #
# --------------------------------------------------------------------------- #
# 2026-09-03: the Itokawa hero looked "like a potato". Two causes — the turntable
# mesh came from a 3000-point cloud voxelised at 72³ (no relief survives), and a
# smooth shape model has no metre-scale roughness (the Gaskell model resolves
# ~10 m facets). Real Itokawa has smooth regolith "seas" (MUSES-C Regio at the
# neck, Sagamihara) and boulder-strewn highlands with a cumulative boulder
# size–frequency N(>D) ∝ D^-3.1 for D ≳ 5 m (Michikami et al. 2008, EPS 60:13).
# These ops add that relief procedurally and deterministically (seeded), as real
# geometry so it self-shadows and casts shadows through the same ray path.

def _mesh_check(V, F):
    Vv = np.asarray(V, np.float64)
    Ff = np.asarray(F, np.int64)
    if Vv.ndim != 2 or Vv.shape[1] != 3 or Vv.shape[0] == 0:
        raise ValueError("V must be a non-empty (N,3) array, got %r" % (Vv.shape,))
    if Ff.ndim != 2 or Ff.shape[1] != 3 or Ff.shape[0] == 0:
        raise ValueError("F must be a non-empty (M,3) array, got %r" % (Ff.shape,))
    if Ff.min() < 0 or Ff.max() >= Vv.shape[0]:
        raise ValueError("face index out of range")
    if not np.all(np.isfinite(Vv)):
        raise ValueError("V contains non-finite coordinates")
    return Vv, Ff


def _vertex_normals(Vv, Ff):
    """Area-weighted outward vertex normals (unit; zero-area fallback = +Z)."""
    if Vv.dtype == np.float64 and Vv.ndim == 2 and Vv.shape[1] == 3 and Ff.ndim == 2 and Ff.shape[1] == 3:
        found = native_kernels.try_lists("vertex_normals", [Vv, Ff], [], Vv.shape, bits=False)
        if found is not None:
            return found
    tri = Vv[Ff]
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    vn = np.zeros_like(Vv)
    for k in range(3):
        np.add.at(vn, Ff[:, k], fn)
    n = np.linalg.norm(vn, axis=1, keepdims=True)
    vn = np.where(n > 1e-15, vn / np.where(n > 1e-15, n, 1.0), np.array([0.0, 0.0, 1.0]))
    return vn


def _value_noise3(p, perm):
    """Seeded lattice value noise in [-1, 1] at points ``p`` (N,3) (C1 smoothstep)."""
    p0 = np.floor(p).astype(np.int64)
    f = p - p0
    f = f * f * (3.0 - 2.0 * f)

    def lat(ix, iy, iz):
        hsh = perm[(perm[(perm[ix & 255] + iy) & 255] + iz) & 255]
        return hsh / 255.0 * 2.0 - 1.0

    x, y, z = p0[:, 0], p0[:, 1], p0[:, 2]
    c000 = lat(x, y, z); c100 = lat(x + 1, y, z)
    c010 = lat(x, y + 1, z); c110 = lat(x + 1, y + 1, z)
    c001 = lat(x, y, z + 1); c101 = lat(x + 1, y, z + 1)
    c011 = lat(x, y + 1, z + 1); c111 = lat(x + 1, y + 1, z + 1)
    fx, fy, fz = f[:, 0], f[:, 1], f[:, 2]
    x00 = c000 + (c100 - c000) * fx
    x10 = c010 + (c110 - c010) * fx
    x01 = c001 + (c101 - c001) * fx
    x11 = c011 + (c111 - c011) * fx
    y0 = x00 + (x10 - x00) * fy
    y1 = x01 + (x11 - x01) * fy
    return y0 + (y1 - y0) * fz


def fbm_noise(points, scale: float, *, octaves: int = 4, lacunarity: float = 2.0,
              gain: float = 0.5, seed: int = 0) -> np.ndarray:
    """Seeded fractional-Brownian-motion value noise in [-1, 1] at ``points`` (N,3)."""
    P = np.asarray(points, np.float64)
    if P.ndim != 2 or P.shape[1] != 3:
        raise ValueError("points must be (N,3)")
    sc = float(scale)
    if not np.isfinite(sc) or sc <= 0.0:
        raise ValueError("scale must be a positive finite length")
    oc = int(octaves)
    if oc < 1 or oc > 16:
        raise ValueError("octaves must be in [1, 16]")
    lac, gn = float(lacunarity), float(gain)
    if not (np.isfinite(lac) and lac > 0.0 and np.isfinite(gn) and 0.0 < gn <= 1.0):
        raise ValueError("lacunarity must be > 0 and gain in (0, 1]")
    rng = np.random.default_rng(int(seed))
    perm = np.tile(rng.permutation(256), 2)
    out = np.zeros(P.shape[0], np.float64)
    amp, freq, norm = 1.0, 1.0 / sc, 0.0
    offset = np.array([37.1, 17.7, 91.3])                  # keep lattice off the origin
    for o in range(oc):
        out += amp * _value_noise3(P * freq + offset * (o + 1), perm)
        norm += amp
        amp *= gn
        freq *= lac
    return out / norm


def mesh_displace_fbm(V, F, amplitude: float, *, scale=None, octaves: int = 4,
                      lacunarity: float = 2.0, gain: float = 0.5, seed: int = 0):
    """Roughen a mesh by displacing vertices along their normals with seeded fBm noise → ``(V, F)``.

    ``amplitude`` is the peak displacement **in the mesh's own units** (the Itokawa STL is in
    km, so 0.003 = 3 m); every vertex moves by at most ``amplitude`` (|fBm| ≤ 1, asserted by
    tests). ``scale`` is the base wavelength (default = bounding-box diagonal / 12);
    ``octaves``/``lacunarity``/``gain`` shape the spectrum (multifractal ridges come from the
    default 4 octaves). Deterministic for a given ``seed``; ``amplitude=0`` returns the input
    unchanged. Face normals of the displaced mesh carry the matching shading perturbation
    (no separate bump map is faked). Fail-closed on degenerate meshes / non-finite arguments.

    各頂点 ``x_i`` を面積重み付き頂点法線 ``n_i`` に沿って ``x_i + amplitude · fBm(x_i) · n_i``
    へ動かす。``fBm`` は :func:`fbm_noise`(seed 固定の格子 value noise、``octaves`` 段を
    ``lacunarity`` 倍の周波数・``gain`` 倍の振幅で重ね、振幅和で割って ``[-1, 1]``)。
    面配列 ``F`` は変えず、返り値は ``(V' (N,3) float64, F のコピー)``。

    - ``amplitude``: メッシュ単位の最大変位(0 以上)。負・非有限は ``ValueError``、0 なら
      入力のコピーをそのまま返す(ノイズ計算をしない)。
    - ``scale``: ノイズの基本波長(メッシュ単位)。``None`` = 境界箱対角 / 12。0 以下は
      ``ValueError``。
    - ``octaves`` ∈ [1, 16]、``lacunarity`` > 0、``gain`` ∈ (0, 1] の範囲外は ``ValueError``。
    - 法線は面の巻き順から作るので外向きに一貫したメッシュを仮定する。面積ゼロで法線が
      決まらない頂点は +Z へ動く(``_vertex_normals`` の代替値)。

    波長ごとに振幅を指定したい・粗いメッシュで折り返しを避けたい場合は
    ``mesh_displace_spectrum``(帯域制限あり)を使う。粗さを幾何に入れず陰影だけに載せるなら
    ``bump_normals_fbm``。"""
    Vv, Ff = _mesh_check(V, F)
    amp = float(amplitude)
    if not np.isfinite(amp) or amp < 0.0:
        raise ValueError("amplitude must be finite and >= 0")
    if amp == 0.0:
        return Vv.copy(), Ff.copy()
    diag = float(np.linalg.norm(Vv.max(axis=0) - Vv.min(axis=0)))
    sc = diag / 12.0 if scale is None else float(scale)
    noise = fbm_noise(Vv, sc, octaves=octaves, lacunarity=lacunarity, gain=gain, seed=seed)
    vn = _vertex_normals(Vv, Ff)
    return Vv + vn * (amp * noise)[:, None], Ff.copy()


def terrain_region_mask(V, F, *, smooth_fraction: float = 0.3, method: str = "neck",
                        seed: int = 0) -> np.ndarray:
    """Per-face terrain weights (M,) in [0,1]: 0 = smooth regolith "sea", 1 = rough highland.

    ``method='neck'`` (default, Itokawa-motivated): the sea is the band of faces around the
    narrowest cross-section along the principal (long) axis — MUSES-C Regio sits in the neck
    between head and body — widened until it covers ``smooth_fraction`` of the surface area.
    ``method='noise'``: low-frequency seeded fBm thresholded at the area-weighted
    ``smooth_fraction`` quantile (generic patches). ``method='slope'``: faces are ranked by
    local slope (angle between face normal and the smoothed neighbourhood normal); the
    flattest ``smooth_fraction`` of the area is sea. Deterministic; fail-closed on bad input.

    返り値は面ごとの float64 ``(M,)`` で値は 0 か 1 の二値(中間値は出ない)。手順は
    ``method`` ごとにスコアを 1 つ作り、スコアの小さい面から面積を累積して全面積の
    ``smooth_fraction`` に達するまでを「海」(0)にする。

    - ``'neck'``: 面積重み付き中心からの面重心について、重みなし SVD の主軸(第 1 成分)に沿って、主軸座標の 20〜80 %
      区間を 24 ビンに切り、各ビンの半径 90 percentile が最小のビン中心を「くびれ」とし、
      くびれ面からの距離をスコアにする。8 面未満のビンは無視。``seed`` は使わない。
    - ``'noise'``: 面重心での :func:`fbm_noise`(波長 = 境界箱対角 / 3、2 オクターブ、
      ``seed``)をスコアにする。
    - ``'slope'``: 面法線と「3 頂点の頂点法線平均」のなす角(ラジアン)をスコアにする。
      ``seed`` は使わない。

    ``smooth_fraction`` は [0, 1](範囲外・非有限は ``ValueError``)。0 なら全面 1、1 なら
    全面 0 を即返す。``method`` が上記以外なら ``ValueError``。得た重みは
    ``mesh_scatter_boulders`` / ``sample_boulders`` の ``region_weights`` に渡して海に岩を
    置かないようにする用途。"""
    Vv, Ff = _mesh_check(V, F)
    sf = float(smooth_fraction)
    if not np.isfinite(sf) or sf < 0.0 or sf > 1.0:
        raise ValueError("smooth_fraction must be in [0, 1]")
    if method not in ("neck", "noise", "slope"):
        raise ValueError("method must be neck|noise|slope, got %r" % (method,))
    tri = Vv[Ff]
    fc = tri.mean(axis=1)
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = 0.5 * np.linalg.norm(fn, axis=1)
    M = Ff.shape[0]
    if sf == 0.0:
        return np.ones(M, np.float64)
    if sf == 1.0:
        return np.zeros(M, np.float64)
    if method == "neck":
        c = fc - np.average(fc, axis=0, weights=np.maximum(area, 1e-18))
        _, _, vt = np.linalg.svd(c, full_matrices=False)
        axis = vt[0]
        s = c @ axis
        perp = np.linalg.norm(c - s[:, None] * axis[None, :], axis=1)
        # narrowest cross-section: smallest 90th-percentile radius over 24 bins of the
        # central 60 % of the long axis (ends excluded — tips are trivially narrow)
        lo, hi = np.percentile(s, 20), np.percentile(s, 80)
        edges = np.linspace(lo, hi, 25)
        best, best_s = np.inf, 0.5 * (lo + hi)
        for k in range(24):
            sel = (s >= edges[k]) & (s < edges[k + 1])
            if sel.sum() < 8:
                continue
            r90 = np.percentile(perp[sel], 90)
            if r90 < best:
                best, best_s = r90, 0.5 * (edges[k] + edges[k + 1])
        score = np.abs(s - best_s)                     # distance from the neck plane
    elif method == "noise":
        diag = float(np.linalg.norm(Vv.max(axis=0) - Vv.min(axis=0)))
        score = fbm_noise(fc, diag / 3.0, octaves=2, seed=seed)
    else:
        vn = _vertex_normals(Vv, Ff)
        smooth_n = vn[Ff].mean(axis=1)
        smooth_n /= np.maximum(np.linalg.norm(smooth_n, axis=1, keepdims=True), 1e-15)
        unit_fn = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-15)
        score = np.arccos(np.clip(np.einsum("ij,ij->i", unit_fn, smooth_n), -1.0, 1.0))
    order = np.argsort(score, kind="stable")
    cum = np.cumsum(area[order])
    n_sea = int(np.searchsorted(cum, sf * cum[-1], side="right")) + 1
    weights = np.ones(M, np.float64)
    weights[order[:n_sea]] = 0.0
    return weights


def _unit_ellipsoid(subdiv: int):
    """Icosphere (unit radius) with ``subdiv`` midpoint subdivisions → (V, F)."""
    phi = (1.0 + 5.0 ** 0.5) / 2.0
    Vs = np.array([(-1, phi, 0), (1, phi, 0), (-1, -phi, 0), (1, -phi, 0),
                   (0, -1, phi), (0, 1, phi), (0, -1, -phi), (0, 1, -phi),
                   (phi, 0, -1), (phi, 0, 1), (-phi, 0, -1), (-phi, 0, 1)], np.float64)
    Fs = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11],
                   [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
                   [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9],
                   [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]], np.int64)
    Vs /= np.linalg.norm(Vs, axis=1, keepdims=True)
    for _ in range(int(subdiv)):
        cache = {}
        vl = [tuple(v) for v in Vs]
        nf = []

        def mid(a, b):
            key = (a, b) if a < b else (b, a)
            if key in cache:
                return cache[key]
            m = (np.asarray(vl[a]) + np.asarray(vl[b])) / 2.0
            m /= np.linalg.norm(m)
            vl.append(tuple(m))
            cache[key] = len(vl) - 1
            return cache[key]

        for a, b, c in Fs:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            nf += [[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]]
        Vs = np.asarray(vl, np.float64)
        Fs = np.asarray(nf, np.int64)
    return Vs, Fs


def sample_boulders(V, F, *, density: float, d_min: float, d_max=None,
                    exponent: float = 3.1, seed: int = 0, region_weights=None,
                    max_count=None, burial=(0.3, 0.6)):
    """Poisson-process boulder sample on a mesh → ``dict(centre (n,3), normal (n,3), diameter (n,),
    face (n,), burial (n,), expected, d_min_effective)``.

    The expected count is ``density × Σ(face area × region weight)`` (``density`` = boulders
    with D ≥ ``d_min`` per unit area, mesh units²); the actual count is Poisson. Positions are
    area-weighted (times ``region_weights`` per face, e.g. :func:`terrain_region_mask`) and
    uniform inside the chosen triangle. Diameters follow the truncated power law
    N(>D) ∝ D^-exponent on [d_min, d_max] (Michikami et al. 2008: exponent 3.1 for Itokawa;
    ``d_max`` default 10·d_min).

    ``max_count`` caps the expected count **without bending the law**: if the expectation
    exceeds it, ``d_min`` is raised to ``d_min·(expected/max_count)^(1/exponent)`` (the
    diameter at which the same power law predicts exactly ``max_count`` boulders) and reported
    as ``d_min_effective`` — the count follows from the law, not from truncating a list.
    ``burial=(lo, hi)`` gives each boulder a buried fraction of its height: ``hi`` for the
    smallest (``d_min``) falling log-linearly to ``lo`` for the largest (``d_max``), plus a
    seeded jitter of ±(hi−lo)/4, clipped to [lo, hi] (small blocks sink deeper into the
    regolith; used by :func:`mesh_scatter_boulders`). Deterministic under ``seed``. Fail-closed."""
    Vv, Ff = _mesh_check(V, F)
    dens, dmin, ex = float(density), float(d_min), float(exponent)
    dmax = 10.0 * dmin if d_max is None else float(d_max)
    if not np.isfinite(dens) or dens < 0.0:
        raise ValueError("density must be finite and >= 0")
    if not np.isfinite(dmin) or dmin <= 0.0 or not np.isfinite(dmax) or dmax <= dmin:
        raise ValueError("need 0 < d_min < d_max")
    if not np.isfinite(ex) or ex <= 0.0:
        raise ValueError("exponent must be > 0")
    blo, bhi = (float(burial[0]), float(burial[1])) if burial is not None else (0.0, 0.0)
    if not (np.isfinite(blo) and np.isfinite(bhi) and 0.0 <= blo <= bhi <= 1.0):
        raise ValueError("burial must be (lo, hi) with 0 <= lo <= hi <= 1")
    tri = Vv[Ff]
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = 0.5 * np.linalg.norm(fn, axis=1)
    if region_weights is None:
        wgt = np.ones(Ff.shape[0], np.float64)
    else:
        wgt = np.asarray(region_weights, np.float64).reshape(-1)
        if wgt.shape[0] != Ff.shape[0] or not np.all(np.isfinite(wgt)) or np.any(wgt < 0.0):
            raise ValueError("region_weights must be a finite non-negative (M,) array")
    eff = area * wgt
    lam = dens * float(eff.sum())
    if max_count is not None:
        mc = int(max_count)
        if mc < 1:
            raise ValueError("max_count must be >= 1")
        if lam > mc:
            dmin = dmin * (lam / mc) ** (1.0 / ex)
            if dmin >= dmax:
                raise ValueError("max_count too small: the effective d_min would exceed d_max")
            lam = float(mc)
    rng = np.random.default_rng(int(seed))
    n = int(rng.poisson(lam)) if lam > 0.0 else 0
    if n == 0 or eff.sum() <= 0.0:
        return {"centre": np.zeros((0, 3)), "normal": np.zeros((0, 3)),
                "diameter": np.zeros(0), "expected": lam, "face": np.zeros(0, np.int64),
                "burial": np.zeros(0), "d_min_effective": dmin}
    faces = rng.choice(Ff.shape[0], size=n, p=eff / eff.sum())
    r1, r2 = rng.random(n), rng.random(n)
    s1 = np.sqrt(r1)
    b = np.stack([1.0 - s1, s1 * (1.0 - r2), s1 * r2], 1)
    centre = np.einsum("ij,ijk->ik", b, tri[faces])
    nrm = fn[faces] / np.maximum(np.linalg.norm(fn[faces], axis=1, keepdims=True), 1e-15)
    u = rng.random(n)
    ratio = (dmax / dmin) ** (-ex)
    diam = dmin * np.power(1.0 - u * (1.0 - ratio), -1.0 / ex)
    frac = np.log(diam / dmin) / np.log(dmax / dmin)              # 0 = smallest, 1 = largest
    jit = (rng.random(n) * 2.0 - 1.0) * 0.25 * (bhi - blo)
    bur = np.clip(bhi - (bhi - blo) * frac + jit, blo, bhi)
    return {"centre": centre, "normal": nrm, "diameter": diam, "expected": lam,
            "face": faces, "burial": bur, "d_min_effective": dmin}


def _random_rotation(rng) -> np.ndarray:
    """Uniform random rotation (Haar) from a seeded generator, via a unit quaternion."""
    q = rng.normal(size=4)
    q /= np.linalg.norm(q)
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _hull_boulder(rng, semi: np.ndarray, n_pts: int):
    """Angular block: convex hull of ``n_pts`` seeded random points on (and slightly inside)
    an ellipsoid with semi-axes ``semi`` → ``(V (k,3), F (t,3))`` with outward winding."""
    from scipy.spatial import ConvexHull
    d = rng.normal(size=(n_pts, 3))
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-15)
    rad = 0.8 + 0.2 * rng.random(n_pts)                    # radial jitter → flat facets, edges
    P = d * semi[None, :] * rad[:, None]
    hull = ConvexHull(P)
    Fh = hull.simplices.astype(np.int64)
    # orient outward: face normal · equation normal > 0
    T = P[Fh]
    fnrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    flip = np.einsum("ij,ij->i", fnrm, hull.equations[:, :3]) < 0.0
    Fh[flip] = Fh[flip][:, [0, 2, 1]]
    used = np.unique(Fh)
    remap = -np.ones(P.shape[0], np.int64)
    remap[used] = np.arange(used.size)
    return P[used], remap[Fh]


def mesh_scatter_boulders(V, F, *, density: float, d_min: float, d_max=None,
                          exponent: float = 3.1, seed: int = 0, region_weights=None,
                          aspect=(1.0, 0.7, 0.5), embed: float = 0.35, subdiv: int = 1,
                          shape: str = "ellipsoid", orientation: str = "normal",
                          burial=(0.3, 0.6), max_count=None, hull_points=None,
                          return_info: bool = False):
    """Scatter partly-buried boulders on a mesh (power-law sizes, seeded) → ``(V, F)``
    (or ``(V, F, info)`` with ``return_info=True``).

    ``shape='ellipsoid'`` (default, unchanged behaviour): icosphere ellipsoids with semi-axes
    ``D/2 × aspect`` (1 : 0.7 : 0.5, shortest axis along the local surface normal), spun about
    the normal and sunk by ``embed`` (0 = resting, 1 = centre on the surface).
    ``shape='hull'``: **angular blocks** — the convex hull of seeded random points on an
    ellipsoid of the same aspect with 20 % radial jitter (flat facets, sharp edges, the
    look of Itokawa's boulders), ``hull_points`` per block (default size-dependent:
    ``10 + 8·log2(D/d_min)``, 10..40). ``orientation='random'`` gives each block a uniform
    random rotation instead of aligning its short axis with the normal. For hulls the sink
    is the size-dependent ``burial`` fraction from :func:`sample_boulders` (30–60 % of the
    block's height below the surface by default; ``embed`` is ignored). ``max_count`` caps
    the expected number by raising ``d_min`` along the same law (see
    :func:`sample_boulders`; ``info['d_min_effective']`` reports it).

    Placement and sizes come from :func:`sample_boulders` (Poisson process,
    N(>D) ∝ D^-exponent); boulders sit on the mesh *as passed* — pass the displaced /
    subdivided terrain so they rest on the final surface. ``region_weights`` from
    :func:`terrain_region_mask` keeps the seas smooth. The boulders are appended as real
    geometry, so they self-shadow, cast shadows and occlude through the same rasteriser /
    ray-cast path as the terrain. ``info`` = the sample dict plus ``faces_per_boulder``
    and ``n_boulders``. Deterministic under ``seed``. Fail-closed.

    手順: :func:`sample_boulders` で位置(面上の一様点)・面法線・直径 ``D`` を引き、岩ごとに
    小さなメッシュを作って入力メッシュの後ろに連結する(頂点は末尾に追加、面 index は
    オフセット済み)。入力の頂点・面はそのまま残るので、``info['faces_per_boulder']`` と
    元の面数から岩の面だけを切り出せる。

    - ``density``: 単位面積(メッシュ単位²)あたりの ``D ≥ d_min`` の岩の期待個数。
      実個数はポアソン分布で決まり 0 個もあり得る(そのときは入力のコピーを返す)。
    - ``d_min`` < ``d_max``(``None`` = 10·d_min)、``exponent`` > 0、``aspect`` は正の 3 要素、
      ``embed`` ∈ [0, 1]、``subdiv`` ∈ [0, 3](楕円体の icosphere 細分)、``hull_points`` は
      [6, 200]。いずれも範囲外は ``ValueError``。
    - ``shape='ellipsoid'``: 半軸 ``D/2·aspect`` の楕円体を最短軸が法線に沿う向きで置き、
      中心を法線方向に ``semi_z·(1 − embed)`` 浮かせる。
    - ``shape='hull'``: 楕円体上の乱数点の凸包。法線方向の高さ範囲のうち ``burial``
      (0.3〜0.6 既定、小さい岩ほど深い)の割合が面の下に沈む。``embed`` は無視。
    - ``orientation='random'`` は一様ランダム回転(4 元数)。``'normal'`` は法線まわりに
      ランダム回転。回転の乱数は ``seed + 1`` の generator を使う。

    岩は実ジオメトリなので ``ambient_occlusion`` / ``cast_shadow`` / ``shadow_raycast`` の
    レイに普通に当たる。置く面は渡したメッシュそのものなので、``mesh_displace_spectrum`` や
    ``mesh_subdivide`` の **後** に呼ぶこと(先に呼ぶと岩が地面から浮く/埋まる)。"""
    Vv, Ff = _mesh_check(V, F)
    asp = np.asarray(aspect, np.float64).reshape(-1)
    if asp.shape != (3,) or not np.all(np.isfinite(asp)) or np.any(asp <= 0.0):
        raise ValueError("aspect must be three positive numbers")
    em = float(embed)
    if not np.isfinite(em) or em < 0.0 or em > 1.0:
        raise ValueError("embed must be in [0, 1]")
    sd = int(subdiv)
    if sd < 0 or sd > 3:
        raise ValueError("subdiv must be in [0, 3]")
    if shape not in ("ellipsoid", "hull"):
        raise ValueError("shape must be 'ellipsoid' or 'hull', got %r" % (shape,))
    if orientation not in ("normal", "random"):
        raise ValueError("orientation must be 'normal' or 'random', got %r" % (orientation,))
    if hull_points is not None and (int(hull_points) < 6 or int(hull_points) > 200):
        raise ValueError("hull_points must be in [6, 200]")
    smp = sample_boulders(Vv, Ff, density=density, d_min=d_min, d_max=d_max,
                          exponent=exponent, seed=seed, region_weights=region_weights,
                          max_count=max_count, burial=burial)
    n = smp["diameter"].shape[0]
    info = dict(smp)
    info["n_boulders"] = n
    info["faces_per_boulder"] = np.zeros(0, np.int64)
    if n == 0:
        return (Vv.copy(), Ff.copy(), info) if return_info else (Vv.copy(), Ff.copy())
    rng = np.random.default_rng(int(seed) + 1)
    Vu, Fu = _unit_ellipsoid(sd)
    parts_v, parts_f = [Vv], [Ff]
    off = Vv.shape[0]
    fpb = np.zeros(n, np.int64)
    dmin_eff = float(smp["d_min_effective"])
    for k in range(n):
        nrm = smp["normal"][k]
        D = float(smp["diameter"][k])
        semi = 0.5 * D * asp
        if orientation == "normal":
            a = np.array([1.0, 0.0, 0.0]) if abs(nrm[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
            t1 = np.cross(nrm, a)
            t1 /= np.linalg.norm(t1)
            t2 = np.cross(nrm, t1)
            ang = rng.random() * 2.0 * np.pi
            ax1 = np.cos(ang) * t1 + np.sin(ang) * t2
            ax2 = np.cross(nrm, ax1)
            Rm = np.stack([ax1, ax2, nrm], axis=0)           # rows = local axes in world
        else:
            Rm = _random_rotation(rng)
        if shape == "ellipsoid":
            local = Vu * semi[None, :]
            Fb = Fu
            ctr = smp["centre"][k] + nrm * semi[2] * (1.0 - em)
            parts_v.append(local @ Rm + ctr)
        else:
            npts = int(hull_points) if hull_points is not None else int(
                np.clip(10 + 8 * np.log2(max(D / dmin_eff, 1.0)), 10, 40))
            Vh, Fb = _hull_boulder(rng, semi, npts)
            Vw = Vh @ Rm                                     # rotated, centred at origin
            hgt = Vw @ nrm
            zmin, zmax = float(hgt.min()), float(hgt.max())
            shift = -(zmin + float(smp["burial"][k]) * (zmax - zmin))
            parts_v.append(Vw + smp["centre"][k] + nrm * shift)
        parts_f.append(Fb + off)
        off += parts_v[-1].shape[0]
        fpb[k] = Fb.shape[0]
    info["faces_per_boulder"] = fpb
    Vo, Fo = np.vstack(parts_v), np.vstack(parts_f)
    return (Vo, Fo, info) if return_info else (Vo, Fo)


# --------------------------------------------------------------------------- #
# mesh resolution: local edge length / adaptive midpoint subdivision            #
# --------------------------------------------------------------------------- #
# The Gaskell Itokawa model (itokawa_f0049152.stl) is NOT uniform: edge length
# p5 2.6 m / median 4.7 m / p95 7.2 m / max 14.1 m (measured 2026-09-03). Any
# synthetic detail added uniformly in *noise space* therefore resolves in the
# dense regions and aliases into facet noise in the coarse ones. The ops below
# make the facet size uniform in metres first (adaptive midpoint subdivision:
# geometry is unchanged, only refined — never decimated) and expose the local
# edge length so the displacement can be band-limited per vertex.

def _unique_edges(Ff):
    """Sorted unique undirected edges ``(E,2)`` and per-face edge ids ``(M,3)``
    (face edge ``j`` = ``(v_j, v_{j+1 mod 3})``)."""
    e = np.stack([Ff[:, [0, 1]], Ff[:, [1, 2]], Ff[:, [2, 0]]], axis=1)   # (M,3,2)
    e = np.sort(e, axis=2).reshape(-1, 2)
    uniq, inv = np.unique(e, axis=0, return_inverse=True)
    return uniq, np.asarray(inv).reshape(-1, 3)


def mesh_edge_lengths(V, F, *, per: str = "vertex") -> np.ndarray:
    """Local edge length of a triangle mesh, per vertex, per face or per unique edge.
    Returns ``(N,)`` per vertex (mean of incident edges), ``(M,)`` per face (mean of its
    3 edges) or ``(E,)`` per unique edge.

    This is the resolution map of the mesh in its own units: the shortest wavelength a
    region can carry as *geometry* is about twice the local edge (Nyquist), which is what
    :func:`mesh_subdivide` (``target_edge``) and :func:`displacement_band_weights` use.
    Deterministic; fail-closed on degenerate meshes / unknown ``per``.

    無向の一意な辺 ``(E,2)`` を取り、各辺の長さ(メッシュ単位、float64)を集計する。

    - ``per='vertex'``: 頂点に接する辺長の平均 ``(N,)``。どの面にも属さない孤立頂点は
      辺を持たないので、無言で **全辺の平均値** が入る(ゼロにはならない)。
    - ``per='face'``: 面の 3 辺の平均 ``(M,)``。
    - ``per='edge'``: 一意辺そのものの長さ ``(E,)``。辺の並びは ``np.unique`` の辞書順
      (頂点 index の小さい順)で、``F`` の順とは対応しない。

    ``per`` が上記 3 つ以外、頂点/面が空、face index 範囲外、非有限座標は ``ValueError``。
    ``displacement_band_weights`` の ``local_edge`` や ``mesh_subdivide`` の
    ``target_edge`` を決める(例: 中央値の半分)ために使う。"""
    Vv, Ff = _mesh_check(V, F)
    if per not in ("vertex", "face", "edge"):
        raise ValueError("per must be vertex|face|edge, got %r" % (per,))
    E, fe = _unique_edges(Ff)
    el = np.linalg.norm(Vv[E[:, 0]] - Vv[E[:, 1]], axis=1)
    if per == "edge":
        return el
    if per == "face":
        return el[fe].mean(axis=1)
    acc = np.zeros(Vv.shape[0], np.float64)
    cnt = np.zeros(Vv.shape[0], np.float64)
    for k in range(2):
        np.add.at(acc, E[:, k], el)
        np.add.at(cnt, E[:, k], 1.0)
    out = np.divide(acc, cnt, out=np.zeros_like(acc), where=cnt > 0)
    if np.any(cnt == 0):                                    # isolated vertices: global mean
        out[cnt == 0] = float(el.mean())
    return out


def _subdivide_once(Vv, Ff, split_edge, edges=None):
    """One conforming midpoint pass: edges flagged in ``split_edge`` (E,) get a midpoint;
    faces are split by their 1 / 2 / 3-edge pattern (2 / 3 / 4 triangles, winding kept)."""
    E, fe = _unique_edges(Ff) if edges is None else edges
    if split_edge.shape[0] != E.shape[0]:
        raise ValueError("split mask does not match the edge count")
    n0 = Vv.shape[0]
    mid_id = np.full(E.shape[0], -1, np.int64)
    sel = np.nonzero(split_edge)[0]
    mid_id[sel] = n0 + np.arange(sel.size)
    Vm = 0.5 * (Vv[E[sel, 0]] + Vv[E[sel, 1]])
    Vout = np.vstack([Vv, Vm]) if sel.size else Vv.copy()
    fsplit = split_edge[fe]                                 # (M,3) bool
    s = fsplit.sum(axis=1)
    parts = [Ff[s == 0]]
    # --- 3 edges: 4 triangles ------------------------------------------------
    f3 = np.nonzero(s == 3)[0]
    if f3.size:
        a, b, c = Ff[f3, 0], Ff[f3, 1], Ff[f3, 2]
        m01, m12, m20 = mid_id[fe[f3, 0]], mid_id[fe[f3, 1]], mid_id[fe[f3, 2]]
        parts += [np.stack([a, m01, m20], 1), np.stack([b, m12, m01], 1),
                  np.stack([c, m20, m12], 1), np.stack([m01, m12, m20], 1)]
    # --- 1 edge: rotate so the split edge is edge 0 → 2 triangles --------------
    f1 = np.nonzero(s == 1)[0]
    if f1.size:
        k = np.argmax(fsplit[f1], axis=1)                   # index of the split edge
        rot = (np.arange(3)[None, :] + k[:, None]) % 3
        Fr = np.take_along_axis(Ff[f1], rot, axis=1)
        er = np.take_along_axis(fe[f1], rot, axis=1)
        a, b, c = Fr[:, 0], Fr[:, 1], Fr[:, 2]
        m = mid_id[er[:, 0]]
        parts += [np.stack([a, m, c], 1), np.stack([m, b, c], 1)]
    # --- 2 edges: rotate so the UNsplit edge is edge 2 → 3 triangles ----------
    f2 = np.nonzero(s == 2)[0]
    if f2.size:
        k = np.argmin(fsplit[f2], axis=1)                   # index of the unsplit edge
        rot = (np.arange(3)[None, :] + ((k + 1) % 3)[:, None]) % 3
        Fr = np.take_along_axis(Ff[f2], rot, axis=1)
        er = np.take_along_axis(fe[f2], rot, axis=1)
        a, b, c = Fr[:, 0], Fr[:, 1], Fr[:, 2]
        m01, m12 = mid_id[er[:, 0]], mid_id[er[:, 1]]
        parts.append(np.stack([b, m12, m01], 1))
        # quad (a, m01, m12, c): cut along the shorter diagonal (fewer slivers)
        d1 = np.linalg.norm(Vout[m01] - Vout[c], axis=1)
        d2 = np.linalg.norm(Vout[a] - Vout[m12], axis=1)
        use1 = d1 <= d2
        parts += [np.where(use1[:, None], np.stack([a, m01, c], 1), np.stack([a, m01, m12], 1)),
                  np.where(use1[:, None], np.stack([m01, m12, c], 1), np.stack([a, m12, c], 1))]
    Fout = np.vstack([p_ for p_ in parts if p_.size]).astype(np.int64)
    return Vout, Fout


#: Hard cap on the number of faces a subdivision may produce (memory guard).
MAX_SUBDIVIDE_FACES = 4_000_000
#: Adaptive tessellation: an edge is cut into at most this many segments per call.
_MAX_SEGMENTS = 64


def _zipper(a: int, b: int):
    """Triangle strip between two parallel point sequences of ``a`` (outer) and ``b`` (inner)
    points, as (i, j, advance_outer) steps — purely parametric (geometry-independent)."""
    steps = []
    i = j = 0
    while i < a - 1 or j < b - 1:
        if j == b - 1:
            adv = True
        elif i == a - 1:
            adv = False
        else:
            ui1 = (i + 1) / (a - 1)
            vj = j / (b - 1)
            ui = i / (a - 1)
            vj1 = (j + 1) / (b - 1)
            adv = abs(ui1 - vj) <= abs(ui - vj1)
        steps.append((i, j, adv))
        if adv:
            i += 1
        else:
            j += 1
    return steps


def _tess_pattern(n0: int, n1: int, n2: int):
    """Conforming tessellation of one triangle whose edges carry ``n0, n1, n2`` segments
    (edge ``i`` = corner ``i`` → corner ``i+1``): returns ``(bary (P,3), tris (T,3),
    n_boundary)`` in a local numbering — corners 0..2, then the interior points of edge 0,
    1, 2 in traversal order, then interior points. Rings are the concentric triangles of
    the barycentric lattice of level ``m = round(mean n)``: ring ``r`` sits at barycentric
    inset ``r/m`` with ``m − 3r`` segments per side (segment ``L_i/m`` along each side, row
    spacing ``h_i/m`` — for an equilateral face this IS the regular lattice); neighbouring
    rings are joined by :func:`_zipper`, the outer ring carrying the per-edge counts.
    All points lie inside the triangle (positions are barycentric combinations of its
    corners), so the refined surface is *identical* to the original facet."""
    corners = np.eye(3)
    pts = [corners[0], corners[1], corners[2]]
    edge_ids = []
    for i, n in enumerate((n0, n1, n2)):
        c0, c1 = corners[i], corners[(i + 1) % 3]
        ids = []
        for k in range(1, n):
            pts.append(c0 + (c1 - c0) * (k / n))
            ids.append(len(pts) - 1)
        edge_ids.append(ids)
    n_boundary = len(pts)
    ring = [[i] + edge_ids[i] + [(i + 1) % 3] for i in range(3)]   # 3 sides, each a point list
    tris = []
    m = max(1, int(round((n0 + n1 + n2) / 3.0)))
    if m == 1 and n0 == 1 and n1 == 1 and n2 == 1:
        return np.asarray(pts), np.array([[0, 1, 2]], np.int64), n_boundary
    r = 1
    while True:
        mr = m - 3 * r
        if mr <= 0:
            pts.append(np.full(3, 1.0 / 3.0))
            c = len(pts) - 1
            for i in range(3):
                A = ring[i]
                for k in range(len(A) - 1):
                    tris.append([A[k], A[k + 1], c])
            break
        d = r / float(m)
        cc = [np.array([1 - 2 * d, d, d]), np.array([d, 1 - 2 * d, d]), np.array([d, d, 1 - 2 * d])]
        cid = []
        for i in range(3):
            pts.append(cc[i])
            cid.append(len(pts) - 1)
        new_ring = []
        for i in range(3):
            c0, c1 = cc[i], cc[(i + 1) % 3]
            side = [cid[i]]
            for k in range(1, mr):
                pts.append(c0 + (c1 - c0) * (k / mr))
                side.append(len(pts) - 1)
            side.append(cid[(i + 1) % 3])
            new_ring.append(side)
        for i in range(3):
            A, B = ring[i], new_ring[i]
            for (ii, jj, adv) in _zipper(len(A), len(B)):
                if adv:
                    tris.append([A[ii], A[ii + 1], B[jj]])
                else:
                    tris.append([A[ii], B[jj + 1], B[jj]])
        ring = new_ring
        if mr == 1:
            tris.append([cid[0], cid[1], cid[2]])
            break
        r += 1
    return np.asarray(pts), np.asarray(tris, np.int64), n_boundary


_TESS_CACHE: dict = {}


def _hex_lattice_inside(P2, spacing: float, margin: float) -> np.ndarray:
    """Hexagonal lattice points (spacing ``spacing``) strictly inside the 2-D triangle ``P2``
    (3,2), at least ``margin`` away from every edge → ``(n,2)`` (may be empty). The lattice
    is anchored at the triangle's first corner, so the result is deterministic."""
    lo = P2.min(axis=0)
    hi = P2.max(axis=0)
    dy = spacing * np.sqrt(3.0) / 2.0
    ny = int(np.floor((hi[1] - lo[1]) / dy)) + 1
    nx = int(np.floor((hi[0] - lo[0]) / spacing)) + 2
    if nx <= 0 or ny <= 0:
        return np.zeros((0, 2))
    j = np.arange(ny)
    i = np.arange(nx)
    X = lo[0] + i[None, :] * spacing + (j[:, None] % 2) * 0.5 * spacing
    Y = lo[1] + j[:, None] * dy + 0.0 * i[None, :]
    Q = np.stack([X.ravel(), Y.ravel()], axis=1)
    # signed distance to each edge (positive inside for a CCW triangle)
    d = np.empty((Q.shape[0], 3))
    for k in range(3):
        e0, e1 = P2[k], P2[(k + 1) % 3]
        t = e1 - e0
        ln = np.linalg.norm(t)
        if ln <= 0.0:
            return np.zeros((0, 2))
        nrm = np.array([-t[1], t[0]]) / ln                  # left normal
        d[:, k] = (Q - e0) @ nrm
    keep = np.all(d >= margin, axis=1)
    return Q[keep]


def _tessellate(Vv, Ff, n_seg, target: float):
    """Apply per-edge segment counts ``n_seg`` (E,) with a conforming fill of every face:
    shared edge points (so neighbours agree), a hexagonal interior lattice at spacing
    ``target`` in the face plane, and a 2-D Delaunay triangulation per face (scipy /
    Qhull, deterministic for identical input). Faces whose three edges keep 1 segment
    are copied unchanged. Fail-closed: the sub-triangles of a face must add up to the
    face area (relative 1e-9) or ``ValueError`` is raised."""
    from scipy.spatial import Delaunay
    E, fe = _unique_edges(Ff)
    n0 = Vv.shape[0]
    n_in = n_seg - 1
    off = np.cumsum(n_in, dtype=np.int64) - n_in + n0       # first point id per edge
    tot = int(np.sum(n_in, dtype=np.int64))
    ke = np.repeat(np.arange(E.shape[0]), n_in)
    kk = np.arange(tot) - np.repeat(off - n0, n_in) + 1
    t = kk / n_seg[ke]
    Vedge = Vv[E[ke, 0]] + (Vv[E[ke, 1]] - Vv[E[ke, 0]]) * t[:, None]
    Vall = [Vv, Vedge]
    n_cur = n0 + tot
    fwd = Ff == E[fe][:, :, 0]                              # (M,3) traversal = sorted dir
    fn = n_seg[fe]                                          # (M,3)
    keep = np.all(fn == 1, axis=1)
    faces_out = [Ff[keep]]
    todo = np.nonzero(~keep)[0]
    tri_all = Vv[Ff]
    fnorm = np.cross(tri_all[:, 1] - tri_all[:, 0], tri_all[:, 2] - tri_all[:, 0])
    area2 = np.linalg.norm(fnorm, axis=1)
    int_pts = []
    margin = 0.45 * target
    for f in todo:
        P = tri_all[f]
        nrm = fnorm[f] / max(area2[f], 1e-300)
        u = P[1] - P[0]
        u /= max(np.linalg.norm(u), 1e-300)
        v = np.cross(nrm, u)
        P2 = (P - P[0]) @ np.stack([u, v], axis=1)          # (3,2), CCW by construction
        ids = [int(Ff[f, 0]), int(Ff[f, 1]), int(Ff[f, 2])]
        pts2 = [P2[0], P2[1], P2[2]]
        for j in range(3):
            n = int(fn[f, j])
            if n > 1:
                e = fe[f, j]
                base = int(off[e])
                order = np.arange(n - 1) if fwd[f, j] else np.arange(n - 2, -1, -1)
                ids.extend((base + order).tolist())
                c0, c1 = P2[j], P2[(j + 1) % 3]
                for k in range(1, n):
                    pts2.append(c0 + (c1 - c0) * (k / n))
        Q = _hex_lattice_inside(P2, target, margin)
        if Q.shape[0]:
            ids.extend(range(n_cur, n_cur + Q.shape[0]))
            int_pts.append(P[0] + Q[:, 0:1] * u + Q[:, 1:2] * v)
            n_cur += Q.shape[0]
            pts2.extend(Q)
        A2 = np.asarray(pts2)
        simp = Delaunay(A2).simplices
        T = A2[simp]
        sa = 0.5 * ((T[:, 1, 0] - T[:, 0, 0]) * (T[:, 2, 1] - T[:, 0, 1])
                    - (T[:, 2, 0] - T[:, 0, 0]) * (T[:, 1, 1] - T[:, 0, 1]))
        flip = sa < 0.0
        simp[flip] = simp[flip][:, [0, 2, 1]]
        sa = np.abs(sa)
        good = sa > 1e-12 * area2[f]
        simp = simp[good]
        if abs(float(sa[good].sum()) - 0.5 * float(area2[f])) > 1e-9 * 0.5 * float(area2[f]):
            raise ValueError("tessellation of face %d does not cover it (Delaunay dropped points)" % f)
        gid = np.asarray(ids, np.int64)
        faces_out.append(gid[simp])
    if int_pts:
        Vall.append(np.vstack(int_pts))
    return np.vstack(Vall), np.vstack(faces_out).astype(np.int64)


def mesh_subdivide(V, F, *, levels: int = 1, target_edge=None,
                   max_faces: int = MAX_SUBDIVIDE_FACES):
    """Refine a triangle mesh → ``(V, F)`` by midpoint subdivision or adaptive tessellation.
    Either uniform midpoint subdivision (``levels`` passes, ×4 faces each) or **adaptive tessellation to a target edge length** (``target_edge``:
    median edge = target, edge segments ≤ 1.5×target, in-face Delaunay edges < 2×target).

    The geometry is *unchanged* — every new vertex lies on an old facet, so surface area
    and enclosed volume are preserved exactly (tests pin this) and nothing is ever
    decimated; only the facet size changes, so a later :func:`mesh_displace_spectrum` can
    carry short wavelengths without aliasing.

    Adaptive mode cuts each edge into ``n = round(length / target_edge)`` (≥ 1) segments
    — a per-*edge* count, hence conforming across neighbours (no T-junctions) — and fills
    each face with a **hexagonal lattice at spacing ``target_edge`` in the face plane**,
    triangulated by a per-face 2-D Delaunay (Qhull). The interior therefore has edges
    ≈ ``target_edge`` *whatever the shape of the source face* (the Gaskell Itokawa faces
    have a median longest/shortest edge ratio of 1.83, so a per-face lattice pattern
    inherits that anisotropy; repeated midpoint bisection additionally leaves a factor-2
    spread ``(target/2, target]``). Measured on the Itokawa model (edge p5/median/p95 =
    2.6/4.7/7.2 m, target 1.5 m): see ``examples_3d/itokawa_regolith_hero.py`` — the test
    pins p95/p5 ≤ 1.5 on a graded plane. ``max_faces`` (default
    ``MAX_SUBDIVIDE_FACES``) is a memory guard: if the plan would exceed it the call
    raises ``ValueError`` (fail-closed) rather than silently under-refining.
    Deterministic. Fail-closed: degenerate mesh, ``levels < 0``, non-positive
    ``target_edge`` / caps → ``ValueError``.

    2 つのモードがあり、``target_edge`` の有無で切り替わる。

    - ``target_edge=None``(一様): 全辺を中点で割る細分を ``levels`` 回繰り返す(面数は
      1 回ごとに 4 倍)。``levels=0`` は入力をそのまま返す。各回の前に ``面数×4 > max_faces``
      なら ``ValueError``。
    - ``target_edge`` 指定(適応): 辺ごとに分割数 ``n = round(長さ / target_edge)``
      (最小 1)を決め、隣接面で共有するので T 字接合は出ない。分割数は内部上限 64 に
      **無言でクランプ** されるため、``target_edge`` の 64 倍を超える長さの辺は目標に届かない。
      どの辺も分割不要なら入力のコピーを返す。面数の見積り
      ``Σ(3 辺の分割数の和 + 平均分割数²)`` が ``max_faces`` を超えると計算前に
      ``ValueError``。``levels`` はこのモードでは使わない。

    返り値 ``(V (N',3) float64, F (M',3) int64)``。新頂点は必ず元の面の上に置くので面積と
    体積は変わらない(平滑化ではない)。適応モードは面ごとに 2-D Delaunay(scipy Qhull)を
    使うので、極端に細長い面では品質が落ちる。細分後に ``mesh_edge_lengths`` で辺長分布を
    確かめ、``mesh_displace_spectrum`` へ渡す。"""
    Vv, Ff = _mesh_check(V, F)
    lv = int(levels)
    if lv < 0:
        raise ValueError("levels must be >= 0")
    mf = int(max_faces)
    if mf < 1:
        raise ValueError("max_faces must be >= 1")
    if target_edge is None:
        for _ in range(lv):
            if Ff.shape[0] * 4 > mf:
                raise ValueError("uniform subdivision would exceed max_faces=%d" % mf)
            E, fe = _unique_edges(Ff)
            Vv, Ff = _subdivide_once(Vv, Ff, np.ones(E.shape[0], bool), (E, fe))
        return Vv, Ff
    te = float(target_edge)
    if not np.isfinite(te) or te <= 0.0:
        raise ValueError("target_edge must be a positive finite length")
    E, fe = _unique_edges(Ff)
    el = np.linalg.norm(Vv[E[:, 0]] - Vv[E[:, 1]], axis=1)
    n_seg = np.clip(np.rint(el / te).astype(np.int64), 1, _MAX_SEGMENTS)
    if not np.any(n_seg > 1):
        return Vv.copy(), Ff.copy()
    fn = n_seg[fe]
    m = np.maximum(1, np.rint(fn.mean(axis=1)).astype(np.int64))
    est = int(np.sum(np.sum(fn, axis=1, dtype=np.int64) + m * m,
                     dtype=np.int64))                                 # upper-ish bound
    if est > mf:
        raise ValueError("adaptive tessellation would produce ~%d faces > max_faces=%d "
                         "(raise max_faces or target_edge)" % (est, mf))
    return _tessellate(Vv, Ff, n_seg, te)


# --------------------------------------------------------------------------- #
# band-limited multi-octave displacement + sub-facet bump normals               #
# --------------------------------------------------------------------------- #
def _octave_noise(P, wavelength: float, perm, k: int) -> np.ndarray:
    """One value-noise octave in [-1, 1] at wavelength ``wavelength`` (lattice offset per octave)."""
    offset = np.array([37.1, 17.7, 91.3]) * (k + 1)
    return _value_noise3(P / float(wavelength) + offset, perm)


def _check_spectrum(wavelengths, amplitudes):
    lam = np.asarray(wavelengths, np.float64).reshape(-1)
    if lam.size == 0 or lam.size > 32:
        raise ValueError("wavelengths must hold 1..32 values")
    if not np.all(np.isfinite(lam)) or np.any(lam <= 0.0):
        raise ValueError("wavelengths must be positive finite lengths")
    if amplitudes is None:
        raise ValueError("amplitudes are required (one per wavelength, mesh units)")
    amp = np.asarray(amplitudes, np.float64).reshape(-1)
    if amp.shape != lam.shape:
        raise ValueError("amplitudes must have one entry per wavelength")
    if not np.all(np.isfinite(amp)) or np.any(amp < 0.0):
        raise ValueError("amplitudes must be finite and >= 0")
    return lam, amp


def displacement_band_weights(V, F, wavelengths=(0.06, 0.03, 0.015, 0.0075, 0.00375), *,
                              nyquist: float = 2.0, fade: float = 1.0,
                              local_edge=None) -> np.ndarray:
    """Per-octave, per-vertex band gate ``(K, N)`` in [0,1].
    It is 1 where the mesh can carry the wavelength as geometry, 0 where it would alias.

    A vertex with local edge length ``e`` (mean incident edge, :func:`mesh_edge_lengths`,
    or ``local_edge`` (N,) if given) carries wavelength ``λ`` only when ``λ ≥ nyquist·e``;
    the gate rises linearly from 0 at ``λ = nyquist·e`` to 1 at ``λ = (nyquist+fade)·e``
    (``fade=0`` → hard cut). Used two ways by the Itokawa pipeline: (i) on the *rendered*
    mesh to decide which octaves may be displaced (the rest go to bump normals); (ii) on
    the *source* model to measure which wavelengths the real data already carries — the
    complement ``1 − gate`` is the synthetic-relief weight (0 where the data are fine,
    1 where they are coarse), so dense regions are not double-textured. Deterministic.

    計算は ``ratio = λ_k / e_i`` に対し、``fade == 0`` なら ``gate = (ratio ≥ nyquist)`` の
    二値、それ以外は ``gate = clip((ratio − nyquist) / fade, 0, 1)``。返り値は float64
    ``(K, N)``(K = 波長数、N = 頂点数)。

    - ``wavelengths``: メッシュ単位の波長列(空・非正・非有限は ``ValueError``)。
      ``mesh_displace_spectrum`` と同じ列を渡す。
    - ``nyquist``: 「幾何として担える」と見なす波長/辺長比の下限(既定 2 = 1 波長に
      2 辺)。0 以下は ``ValueError``。
    - ``fade``: 遷移幅(辺長の倍数)。0 で硬い閾値。負は ``ValueError``。
    - ``local_edge``: 頂点ごとの辺長 ``(N,)`` を自分で与える場合(``mesh_edge_lengths`` の
      ``per='vertex'`` 相当)。長さ不一致・非正・非有限は ``ValueError``。``None`` なら
      内部で :func:`mesh_edge_lengths` を呼ぶ。

    ``mesh_displace_spectrum`` は内部でこの関数を呼ぶので、通常は直接呼ぶ必要はない。直接
    使うのは、元データが既に担っている波長を測って ``1 − gate`` を ``weights`` として渡す
    (細かい所に合成起伏を二重に載せない)ときと、``bump_normals_fbm`` へ回す残りを
    決めるとき。"""
    Vv, Ff = _mesh_check(V, F)
    lam = np.asarray(wavelengths, np.float64).reshape(-1)
    if lam.size == 0 or not np.all(np.isfinite(lam)) or np.any(lam <= 0.0):
        raise ValueError("wavelengths must be positive finite lengths")
    ny, fd = float(nyquist), float(fade)
    if not np.isfinite(ny) or ny <= 0.0 or not np.isfinite(fd) or fd < 0.0:
        raise ValueError("nyquist must be > 0 and fade >= 0")
    if local_edge is None:
        e = mesh_edge_lengths(Vv, Ff, per="vertex")
    else:
        e = np.asarray(local_edge, np.float64).reshape(-1)
        if e.shape[0] != Vv.shape[0] or not np.all(np.isfinite(e)) or np.any(e <= 0.0):
            raise ValueError("local_edge must be a positive finite (N,) array")
    ratio = lam[:, None] / e[None, :]                       # (K,N)
    if fd == 0.0:
        return (ratio >= ny).astype(np.float64)
    return np.clip((ratio - ny) / fd, 0.0, 1.0)


def mesh_displace_spectrum(V, F, wavelengths=(0.06, 0.03, 0.015, 0.0075, 0.00375),
                           amplitudes=(0.003, 0.00176, 0.00103, 0.0006, 0.00035), *,
                           seed: int = 0, nyquist: float = 2.0, fade: float = 1.0,
                           weights=None, local_edge=None):
    """Displace vertices along their normals with a **stated amplitude spectrum**, band-limited.
    The band limit is per vertex; returns ``(V, F)``.

    ``displacement_i = Σ_k A_k · n_k(x_i) · gate_k(i) · w_k(i)`` with one seeded value-noise
    octave ``n_k ∈ [−1, 1]`` per ``(wavelength_k, amplitude_k)`` pair (mesh units — the
    Itokawa STL is in km, so the default is 3 m at 60 m falling as ``A ∝ λ^0.77`` to
    0.35 m at 3.75 m), ``gate`` = :func:`displacement_band_weights` on *this* mesh
    (an octave shorter than ``nyquist × local edge`` is not applied — it would alias into
    facet noise; route it to :func:`bump_normals_fbm` instead) and ``weights`` = optional
    ``(N,)`` per-vertex or ``(K, N)`` per-octave-per-vertex factor in [0,1] (e.g. the
    synthetic-relief weight ``1 − gate`` of the source model). The peak displacement at a
    vertex is at most ``Σ_k A_k`` (tests pin it). Unlike :func:`mesh_displace_fbm` (one
    amplitude, octave ratio 2, no band limit) every octave's amplitude is explicit.
    Deterministic under ``seed``. Fail-closed on shapes / non-finite / negative values.

    手順: (1) :func:`displacement_band_weights` で ``gate (K,N)`` を作る、(2) ``weights`` が
    あれば掛ける、(3) オクターブ ``k`` ごとに seed 固定の value noise
    ``n_k(x) ∈ [-1,1]``(波長 ``λ_k``、格子オフセットはオクターブ番号で変える)を評価し
    ``Σ_k A_k · gate_k · n_k`` を法線方向の変位にする、(4) 面積重み付き頂点法線に沿って
    頂点を動かす。返り値 ``(V' (N,3) float64, F のコピー)``。

    - ``wavelengths`` / ``amplitudes``: 同じ長さ(1〜32 個)の正の列。メッシュ単位。
      個数不一致・空・33 個以上・負の振幅・``amplitudes=None`` は ``ValueError``。振幅 0 の
      オクターブは評価を飛ばす。
    - ``nyquist`` / ``fade`` / ``local_edge``: 帯域ゲートの設定(``displacement_band_weights``
      と同じ)。
    - ``weights``: ``(N,)`` なら全オクターブ共通、``(K,N)`` ならオクターブ別の係数。値は
      [0, 1] に限り、範囲外・形不一致は ``ValueError``。
    - ``seed``: 同じ seed なら ``bump_normals_fbm`` と同じ格子を共有する(幾何で担えない
      オクターブを陰影側へ連続して渡せる)。

    ``mesh_displace_fbm`` との違いは、振幅をオクターブごとに明示すること、頂点ごとに
    辺長で帯域を切ること。粗いメッシュに短波長を与えても折り返さず、単に無視される。"""
    Vv, Ff = _mesh_check(V, F)
    lam, amp = _check_spectrum(wavelengths, amplitudes)
    gate = displacement_band_weights(Vv, Ff, lam, nyquist=nyquist, fade=fade,
                                     local_edge=local_edge)          # (K,N)
    if weights is not None:
        w = np.asarray(weights, np.float64)
        if w.ndim == 1:
            w = np.broadcast_to(w[None, :], gate.shape)
        if w.shape != gate.shape or not np.all(np.isfinite(w)) or np.any(w < 0.0) or np.any(w > 1.0):
            raise ValueError("weights must be (N,) or (K,N) in [0,1], got %r" % (w.shape,))
        gate = gate * w
    rng = np.random.default_rng(int(seed))
    perm = np.tile(rng.permutation(256), 2)
    disp = np.zeros(Vv.shape[0], np.float64)
    for k in range(lam.size):
        if amp[k] == 0.0 or not np.any(gate[k]):
            continue
        disp += amp[k] * gate[k] * _octave_noise(Vv, lam[k], perm, k)
    if not np.any(disp):
        return Vv.copy(), Ff.copy()
    vn = _vertex_normals(Vv, Ff)
    return Vv + vn * disp[:, None], Ff.copy()


def bump_normals_fbm(normals, positions, wavelengths=(0.002, 0.001),
                     amplitudes=(0.0002, 0.00012), *, seed: int = 0,
                     rotation=None, step=None, local_edge=None, nyquist: float = 2.0,
                     fade: float = 1.0) -> np.ndarray:
    """Perturb a normal map with the *gradient* of a seeded multi-octave height field.
    This is sub-facet relief the geometry cannot afford to displace → unit normals ``(H, W, 3)``.

    ``h(x) = Σ_k A_k n_k(x)`` is the same value-noise field :func:`mesh_displace_spectrum`
    would displace with (same ``seed`` ⇒ same lattice), so passing the octaves that the
    displacement's band gate rejected makes the shading continue the *same* amplitude
    spectrum below the facet size (no fake sandpaper: an octave of amplitude ``A`` at
    wavelength ``λ`` tilts the normal by about ``2πA/λ`` at most). The bumped normal is
    ``normalize(n − ∇_t h)`` (first-order shading normal of a height field over the
    surface; ``∇_t`` = tangential gradient by central differences with ``step`` =
    ``min(λ)/64``). ``positions`` are world coordinates ``(H, W, 3)`` (NaN = background,
    left untouched); if ``rotation`` (3×3, world → normal frame, e.g. ``pose[:3,:3]``)
    is given the normals are taken in that frame.

    ``local_edge`` (optional ``(H, W)`` map of the mesh's local edge length under each
    pixel) makes the bump the exact **complement** of the displacement's band gate: octave
    ``k`` is bumped with weight ``1 − gate_k`` where ``gate_k`` is
    :func:`displacement_band_weights`'s rule with the same ``nyquist`` / ``fade`` — so an
    octave the geometry carried at a pixel is not added twice, and one it could not carry
    is fully supplied by the bump. Without it every octave is bumped at full amplitude.
    Deterministic; fail-closed.

    入出力はともに ``(H, W, 3)`` 画像。``positions`` に NaN を含む画素、または法線の長さが
    ``1e-12`` 以下の画素は背景として **元の値のまま** 残す(``render3d.render_mesh`` の空画素)。
    有効画素が一つも無ければ入力のコピーを返す。

    - ``wavelengths`` / ``amplitudes``: メッシュ(= ``positions``)の単位で同じ長さ(1〜32)の
      正の列。不一致・負は ``ValueError``。
    - ``rotation``: 3×3(world → 法線の座標系)。与えると法線を ``N @ R`` で world に戻して
      勾配を取り、``@ R.T`` で元の系に戻す。``render_mesh`` の法線はカメラ空間なので
      ``pose[:3,:3]`` を渡す。非有限・形不正は ``ValueError``。
    - ``step``: 中心差分の刻み(既定 ``min(wavelengths)/64``)。0 以下は ``ValueError``。
    - ``local_edge``: ``(H, W)`` の辺長マップ。形が法線と違う、または有効画素の下に非正・
      非有限があると ``ValueError``。

    高さ場を 3 軸の中心差分で微分するので評価は 1 画素あたり 6 回。法線の傾きは
    ``max |∇h| ≈ 2π A_k / λ_k`` 程度なので、振幅が波長に近づくほど法線が大きく寝る
    (既定は A/λ = 0.1 前後)。結果は ``phong_shade`` / ``brdf_hapke`` 等の
    法線マップ入力へそのまま渡せる。"""
    N = np.asarray(normals, np.float64)
    P = np.asarray(positions, np.float64)
    if N.ndim != 3 or N.shape[2] != 3 or P.shape != N.shape:
        raise ValueError("normals and positions must both be (H, W, 3)")
    lam, amp = _check_spectrum(wavelengths, amplitudes)
    if rotation is None:
        R = np.eye(3)
    else:
        R = np.asarray(rotation, np.float64)
        if R.shape != (3, 3) or not np.all(np.isfinite(R)):
            raise ValueError("rotation must be a finite 3x3 matrix")
    hstep = float(lam.min()) / 64.0 if step is None else float(step)
    if not np.isfinite(hstep) or hstep <= 0.0:
        raise ValueError("step must be a positive finite length")
    ny, fd = float(nyquist), float(fade)
    if not np.isfinite(ny) or ny <= 0.0 or not np.isfinite(fd) or fd < 0.0:
        raise ValueError("nyquist must be > 0 and fade >= 0")
    mask = np.all(np.isfinite(P), axis=-1) & (np.linalg.norm(N, axis=-1) > 1e-12)
    out = N.copy()
    if not mask.any():
        return out
    pts = P[mask]
    n_w = N[mask] @ R                                       # frame → world (R^T applied)
    if local_edge is None:
        wk = np.ones((lam.size, pts.shape[0]))
    else:
        em = np.asarray(local_edge, np.float64)
        if em.shape != N.shape[:2]:
            raise ValueError("local_edge must be an (H, W) map matching the normals")
        e = em[mask]
        if not np.all(np.isfinite(e)) or np.any(e <= 0.0):
            raise ValueError("local_edge must be positive and finite under every surface pixel")
        ratio = lam[:, None] / e[None, :]
        gate = (ratio >= ny).astype(np.float64) if fd == 0.0 else np.clip((ratio - ny) / fd, 0.0, 1.0)
        wk = 1.0 - gate
    rng = np.random.default_rng(int(seed))
    perm = np.tile(rng.permutation(256), 2)

    def height(q):
        h = np.zeros(q.shape[0], np.float64)
        for k in range(lam.size):
            if amp[k] > 0.0:
                h += (amp[k] * wk[k]) * _octave_noise(q, lam[k], perm, k)
        return h

    grad = np.zeros_like(pts)
    for ax in range(3):
        dv = np.zeros(3)
        dv[ax] = hstep
        grad[:, ax] = (height(pts + dv) - height(pts - dv)) / (2.0 * hstep)
    gt = grad - np.einsum("ij,ij->i", grad, n_w)[:, None] * n_w   # tangential part
    nb = n_w - gt
    nb /= np.maximum(np.linalg.norm(nb, axis=1, keepdims=True), 1e-15)
    out[mask] = nb @ R.T                                    # back to the normals' frame
    return out


__all__ += ["fbm_noise", "mesh_displace_fbm", "terrain_region_mask", "sample_boulders",
            "mesh_scatter_boulders", "mesh_edge_lengths", "mesh_subdivide",
            "displacement_band_weights", "mesh_displace_spectrum", "bump_normals_fbm",
            "MAX_SUBDIVIDE_FACES"]


# ------------------------------------------------------------------------- #
# 測地ドーム(2026-09-23)—— オイラーの公式が門になる
#
# 正二十面体を細分して球に射影する。どれだけ細分しても **次数 5 の頂点は
# ちょうど 12 個**で、これは V - E + F = 2 から出る帰結であって実装の都合
# ではない(5 角形が 11 個でも 13 個でも球にならない)。既存の
# `mesh_subdivide` は任意メッシュの細分で、正多面体からの構成は持たない。
# ------------------------------------------------------------------------- #

#: 測地ドームの頂点数の上限。frequency f で V = 10 f^2 + 2 なので、
#: f = 100 で 100,002 頂点。ここを超える要求は**黙って巨大な配列を作らず**
#: ValueError で止める(fail-closed)。
_DOME_MAX_VERTICES = 2_000_000


def geodesic_dome(frequency=3, radius=1.0, hemisphere=False):
    """Geodesic sphere from a subdivided icosahedron — Euler decides the shape.

    Each icosahedron face is cut into ``frequency**2`` triangles and every vertex
    is pushed out to the sphere. The counts are then **forced**, not chosen:
    ``F = 20*f**2``, ``E = 30*f**2``, ``V = 10*f**2 + 2``, and Euler's formula
    ``V - E + F == 2`` holds exactly.

    ★**Why this earns its place**: Euler also forces the *irregularity*. If every
    vertex had degree 6 then ``2E = 6V``, which contradicts ``V - E + F = 2``;
    counting degrees gives ``sum(6 - deg(v)) == 12`` over all vertices, so a
    triangulated sphere built from hexagons must contain **exactly twelve**
    pentagons — no more, no fewer, at any frequency. That is why a football has
    twelve black patches, and it is an integer this operator must reproduce
    exactly. Nothing about the drawing can be "close enough".

    Returns a ``mesh`` ``(V, F)``: ``V`` is ``(n, 3)`` float, ``F`` is ``(m, 3)``
    int. With ``hemisphere=True`` the vertices below ``z = 0`` and the faces
    touching them are dropped (then Euler no longer gives 2, and the
    twelve-pentagon count applies to the full sphere only — said here rather
    than letting the gate quietly change meaning).

    **Raises** ``ValueError``: ``frequency < 1``; ``radius <= 0``; the mesh would
    exceed the cap.

    HALCON: no operator (``gen_sphere_object_model_3d`` makes a UV sphere, whose
    poles are degenerate — a different object).
    """
    op = "geodesic_dome"
    f = require_int_param(frequency, "frequency", op, minimum=1)
    r = require_positive_finite(radius, "radius", op)
    if 10 * f * f + 2 > _DOME_MAX_VERTICES:
        raise ValueError("%s: frequency %d would make %d vertices, over the %d cap"
                         % (op, f, 10 * f * f + 2, _DOME_MAX_VERTICES))

    t = (1.0 + np.sqrt(5.0)) / 2.0
    base = np.array([[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0],
                     [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
                     [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]], dtype=np.float64)
    faces = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11],
                      [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
                      [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9],
                      [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]],
                     dtype=np.int64)

    verts = {}
    out_v, out_f = [], []

    def add(p):
        key = (round(p[0], 10), round(p[1], 10), round(p[2], 10))
        if key not in verts:
            verts[key] = len(out_v)
            out_v.append(p)
        return verts[key]

    for tri in faces:
        a, b, c = base[tri[0]], base[tri[1]], base[tri[2]]
        grid = {}
        for i in range(f + 1):
            for j in range(f + 1 - i):
                kk = f - i - j
                grid[(i, j)] = add((a * i + b * j + c * kk) / float(f))
        for i in range(f):
            for j in range(f - i):
                out_f.append([grid[(i, j)], grid[(i + 1, j)], grid[(i, j + 1)]])
                if i + j < f - 1:
                    out_f.append([grid[(i + 1, j)], grid[(i + 1, j + 1)],
                                  grid[(i, j + 1)]])

    V = np.asarray(out_v, dtype=np.float64)
    V = r * V / np.linalg.norm(V, axis=1, keepdims=True)
    F = np.asarray(out_f, dtype=np.int64)
    if hemisphere:
        keep = V[:, 2] >= -1e-12
        idx = -np.ones(V.shape[0], dtype=np.int64)
        idx[keep] = np.arange(int(np.sum(keep, dtype=np.int64)))
        good = keep[F].all(axis=1)
        V, F = V[keep], idx[F[good]]
    return V, F


# ------------------------------------------------------------------------- #
# 極小曲面 —— 定義そのものが門(2026-09-23)
#
# ★極小曲面は**平均曲率 H が至るところ 0** の曲面。既存 `vertex_curvature` が
#   まさにそれを測るので、「これは極小曲面だ」という主張を、作り方を知らない op
#   が採点する。★カテノイドとヘリコイドは等長なのでガウス曲率 K が一致するが、
#   それは**必要条件にすぎない** —— 門にするのは H のほう。
# ------------------------------------------------------------------------- #

MINIMAL_SURFACES = ("catenoid", "helicoid", "enneper", "scherk")

_SURF_MAX_VERTS = 2_000_000

def _surf_grid_faces(nu, nv, wrap_u=False, wrap_v=False):
    """(nu, nv) の格子から三角形の面を作る。端を巻くかどうかは曲面ごと。"""
    iu = np.arange(nu if wrap_u else nu - 1)
    iv = np.arange(nv if wrap_v else nv - 1)
    U, V = np.meshgrid(iu, iv, indexing="ij")
    u0, v0 = U.ravel(), V.ravel()
    u1, v1 = (u0 + 1) % nu, (v0 + 1) % nv
    a = u0 * nv + v0
    b = u1 * nv + v0
    c = u1 * nv + v1
    d = u0 * nv + v1
    return np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)]).astype(np.int64)

def minimal_surface(kind="catenoid", nu=80, nv=120, extent=1.5, scale=1.0):
    """A classical minimal surface, from its exact parametrisation.

    ``catenoid`` ``(c cosh(u/c) cos v, c cosh(u/c) sin v, u)``, ``helicoid``
    ``(u cos v, u sin v, c v)``, ``enneper``
    ``(u - u^3/3 + u v^2, v - v^3/3 + v u^2, u^2 - v^2)`` and ``scherk``
    ``z = log(cos y / cos x)`` (the doubly periodic surface, over one cell).

    ★★**Why this earns its place — the definition is the gate.** A minimal surface
    is one whose **mean curvature vanishes everywhere**, and the existing
    ``vertex_curvature`` op measures exactly that. So the claim "this is a minimal
    surface" is checked by an op that knows nothing about how the surface was
    built. ★A trap worth naming: the catenoid and the helicoid are *isometric*, so
    their **Gaussian** curvatures agree pointwise — but that is a **necessary, not
    sufficient** condition for minimality (a sphere and a plane differ in K, yet
    matching K would not make either minimal). Grade on H.

    Parameters
    ----------
    kind : str
        One of ``MINIMAL_SURFACES``.
    nu, nv : int
        Grid resolution along the two parameters.
    extent : float
        Half-range of the first parameter (how much of the surface to take).
    scale : float
        The surface's own scale parameter (``c`` for catenoid and helicoid).

    Returns a ``mesh``: ``(vertices, faces)``.

    **Raises** ``ValueError``: unknown kind; a grid below 4x4 or over the cap;
    non-positive scale; an extent that reaches the singularity (Scherk's surface
    is only defined where ``cos x`` and ``cos y`` share a sign, so an extent at or
    beyond ``pi/2`` is refused rather than silently clipped to infinity).

    HALCON: no operator.
    """
    op = "minimal_surface"
    if kind not in MINIMAL_SURFACES:
        raise ValueError("%s: kind must be one of %s, got %r"
                         % (op, MINIMAL_SURFACES, kind))
    a, b = int(nu), int(nv)
    if a < 4 or b < 4 or a * b > _SURF_MAX_VERTS:
        raise ValueError("%s: grid %dx%d outside 4x4 .. %d vertices"
                         % (op, a, b, _SURF_MAX_VERTS))
    c = float(scale)
    if not np.isfinite(c) or c <= 0:
        raise ValueError("%s: scale must be finite and > 0, got %r" % (op, scale))
    e = float(extent)
    if not np.isfinite(e) or e <= 0:
        raise ValueError("%s: extent must be finite and > 0, got %r" % (op, extent))

    if kind == "catenoid":
        u = np.linspace(-e, e, a)[:, None]
        v = np.linspace(0.0, 2.0 * np.pi, b, endpoint=False)[None, :]
        r = c * np.cosh(u / c)
        V = np.stack([(r * np.cos(v)).ravel(), (r * np.sin(v)).ravel(),
                      np.broadcast_to(u, (a, b)).ravel()], axis=1)
        F = _surf_grid_faces(a, b, wrap_v=True)
    elif kind == "helicoid":
        u = np.linspace(-e, e, a)[:, None]
        v = np.linspace(-np.pi, np.pi, b)[None, :]
        V = np.stack([(u * np.cos(v)).ravel(), (u * np.sin(v)).ravel(),
                      (c * np.broadcast_to(v, (a, b))).ravel()], axis=1)
        F = _surf_grid_faces(a, b)
    elif kind == "enneper":
        u = np.linspace(-e, e, a)[:, None]
        v = np.linspace(-e, e, b)[None, :]
        x = u - u ** 3 / 3.0 + u * v ** 2
        y = v - v ** 3 / 3.0 + v * u ** 2
        z = u ** 2 - v ** 2
        V = np.stack([np.broadcast_to(x, (a, b)).ravel(),
                      np.broadcast_to(y, (a, b)).ravel(),
                      np.broadcast_to(z, (a, b)).ravel()], axis=1) * c
        F = _surf_grid_faces(a, b)
    else:                                                   # scherk
        if e >= np.pi / 2.0 - 1e-3:
            raise ValueError("%s: Scherk's surface blows up at |x| = pi/2; extent must "
                             "stay below %.5f, got %r" % (op, np.pi / 2.0 - 1e-3, extent))
        u = np.linspace(-e, e, a)[:, None]
        v = np.linspace(-e, e, b)[None, :]
        z = np.log(np.cos(v) / np.cos(u))
        V = np.stack([np.broadcast_to(u, (a, b)).ravel(),
                      np.broadcast_to(v, (a, b)).ravel(),
                      z.ravel()], axis=1) * c
        F = _surf_grid_faces(a, b)
    return V, F

def minimal_surface_bend(t=0.0, nu=80, nv=120, extent=1.5, scale=1.0):
    """The catenoid-helicoid bend — every member of the family is still minimal.

    The *associate family* ``cos(t) * helicoid + sin(t) * catenoid`` (in the
    Weierstrass sense) deforms one into the other **without stretching**: the
    surfaces are isometric at every ``t``, and every one of them is minimal.
    ``t = 0`` is the helicoid, ``t = pi/2`` the catenoid.

    ★**Why this earns its place**: it turns "minimal" from a property of two
    named surfaces into a **one-parameter claim that must hold throughout**. If
    an implementation is only accidentally right at the endpoints, the middle of
    the family exposes it — and the intrinsic geometry (first fundamental form)
    must not change along the way, which is a second, independent check.

    Returns a ``mesh``.

    **Raises** ``ValueError``: the same shape/scale contracts as
    :func:`minimal_surface`; a non-finite ``t``.
    """
    op = "minimal_surface_bend"
    tt = float(t)
    if not np.isfinite(tt):
        raise ValueError("%s: t must be finite, got %r" % (op, t))
    a, b = int(nu), int(nv)
    if a < 4 or b < 4 or a * b > _SURF_MAX_VERTS:
        raise ValueError("%s: grid %dx%d outside 4x4 .. %d vertices"
                         % (op, a, b, _SURF_MAX_VERTS))
    c = float(scale)
    if not np.isfinite(c) or c <= 0:
        raise ValueError("%s: scale must be finite and > 0, got %r" % (op, scale))
    e = float(extent)
    if not np.isfinite(e) or e <= 0:
        raise ValueError("%s: extent must be finite and > 0, got %r" % (op, extent))
    u = np.linspace(-e, e, a)[:, None]
    v = np.linspace(-np.pi, np.pi, b)[None, :]
    # 標準的な associate family(u は双曲線側の助変数)
    x = np.cos(tt) * np.sinh(u) * np.sin(v) + np.sin(tt) * np.cosh(u) * np.cos(v)
    y = -np.cos(tt) * np.sinh(u) * np.cos(v) + np.sin(tt) * np.cosh(u) * np.sin(v)
    z = np.cos(tt) * np.broadcast_to(v, (a, b)) + np.sin(tt) * np.broadcast_to(u, (a, b))
    V = np.stack([np.broadcast_to(x, (a, b)).ravel(),
                  np.broadcast_to(y, (a, b)).ravel(),
                  np.asarray(z).ravel()], axis=1) * c
    return V, _surf_grid_faces(a, b)

def gyroid_isosurface(shape=(64, 64, 64), level=0.0, periods=1.0):
    """The gyroid — a triply periodic surface from its nodal approximation.

    Samples ``sin x cos y + sin y cos z + sin z cos x`` over ``periods`` unit
    cells and extracts the level set. At ``level = 0`` the field is **odd under
    the body-centred inversion**, so the two sides have exactly equal volume —
    a symmetry fact, independent of the meshing, that the existing
    ``mesh_volume`` can be pointed at.

    ★**Honest limit, stated in the contract**: this is the *nodal approximation*
    to the gyroid, not the exact triply periodic minimal surface. Schoen's gyroid
    has ``H = 0`` everywhere; the nodal surface has a residual mean curvature
    (measured, not hidden) of about **12 % of the principal-curvature scale** at a
    64³ grid —— compare the exact families in :func:`minimal_surface`, whose
    ``|H|`` median is 1e-4 against a curvature scale of order 1. Use the gyroid as
    a scaffold and a picture, not as a claim of minimality.

    Parameters
    ----------
    shape : (nz, ny, nx)
    level : float
        Iso value. 0 gives the balanced surface; non-zero splits the volume.
    periods : float
        Unit cells along each axis.
    Returns a ``mesh`` (vertices, faces).

    ★The thickened **solid** form lives in :func:`gyroid_solid_mask`, not behind
    a keyword here —— one function that returns a mesh or a volume depending on an
    argument cannot be given a single declared output type, and a ledger row that
    lies about its output is the defect class this library keeps catching
    (``indices_to_labels``: one word covering a 1-D mask and a 3-D volume).

    **Raises** ``ValueError``: a grid below 8 per axis or over the cap;
    non-positive periods; or a level outside the field's range (no surface
    exists there — reported rather than returning an empty mesh).
    """
    op = "gyroid_isosurface"
    lv = float(level)
    if not np.isfinite(lv):
        raise ValueError("%s: level must be finite, got %r" % (op, level))
    f = _gyroid_field(op, shape, periods)
    if not (f.min() < lv < f.max()):
        raise ValueError("%s: level %g lies outside the field range [%g, %g] — there is "
                         "no surface there" % (op, lv, f.min(), f.max()))
    try:
        from skimage.measure import marching_cubes
    except Exception:                                       # noqa: BLE001
        raise ValueError("%s: the mesh form needs scikit-image (marching cubes); "
                         "pass thickness=... for the mask form" % op)
    verts, faces, _, _ = marching_cubes(f, level=lv)
    verts = np.asarray(verts, dtype=np.float64)
    faces = np.asarray(faces, dtype=np.int64)
    # ★marching cubes は**面積 0 の三角形**を出す(格子点をちょうど通る等値面で、
    #   2 頂点が同じ位置に来る)。曲率 op はそれを正しく拒否するので、ここで落とす ——
    #   黙って渡すと「曲率が定義できない」と下流で落ち、原因がここだと分からない。
    e1 = verts[faces[:, 1]] - verts[faces[:, 0]]
    e2 = verts[faces[:, 2]] - verts[faces[:, 0]]
    area2 = np.linalg.norm(np.cross(e1, e2), axis=1)
    keep = area2 > 1e-12
    if not keep.any():
        raise ValueError("%s: every triangle is degenerate at level %g" % (op, lv))
    faces = faces[keep]
    used = np.unique(faces)
    remap = np.full(verts.shape[0], -1, dtype=np.int64)
    remap[used] = np.arange(used.size)
    return verts[used], remap[faces]

def _gyroid_field(op, shape, periods):
    """ジャイロイドの節関数を格子で標本化する(メッシュ形と固体形で共有)。"""
    sh = tuple(int(s) for s in shape)
    if len(sh) != 3 or min(sh) < 8 or math.prod(sh) > _SURF_MAX_VERTS * 4:
        raise ValueError("%s: shape %r must be 3-D with at least 8 per axis and under "
                         "the cap" % (op, shape))
    p = float(periods)
    if not np.isfinite(p) or p <= 0:
        raise ValueError("%s: periods must be finite and > 0, got %r" % (op, periods))
    z, y, x = np.meshgrid(*[np.linspace(0.0, 2.0 * np.pi * p, n, endpoint=False)
                            for n in sh], indexing="ij")
    return np.sin(x) * np.cos(y) + np.sin(y) * np.cos(z) + np.sin(z) * np.cos(x)


def gyroid_solid_mask(shape=(64, 64, 64), level=0.0, periods=1.0, thickness=0.3):
    """The gyroid as a printable **solid**: the shell within ±*thickness* of the level set.

    Returns a ``volume`` (float 0/1), so it feeds the existing voxel ops
    (``vol_label`` / ``skeletonize_vol`` / ``mesh_slice_stack``) directly and needs
    no marching cubes —— this form works on bare numpy, while
    :func:`gyroid_isosurface` needs scikit-image.

    ★**Why this earns its place**: at ``level = 0`` the field is odd under the
    body-centred inversion, so the solid fraction of the two sides is *exactly*
    equal —— a symmetry fact the mask can be checked against (the measured
    fraction above 0 converges on 0.5 as the grid refines), and the shell volume
    grows linearly in *thickness* for small *thickness* because the level set has
    finite area. Both are independent of how the field was sampled.

    **Raises** ``ValueError``: a grid below 8 per axis or over the cap;
    non-positive periods; a non-finite level; a negative thickness.
    """
    op = "gyroid_solid_mask"
    lv = float(level)
    if not np.isfinite(lv):
        raise ValueError("%s: level must be finite, got %r" % (op, level))
    th = float(thickness)
    if not np.isfinite(th) or th < 0:
        raise ValueError("%s: thickness must be finite and >= 0, got %r" % (op, thickness))
    f = _gyroid_field(op, shape, periods)
    return (np.abs(f - lv) <= th).astype(np.float64)



# ------------------------------------------------------------------------- #
# 軌道を管メッシュに(MATLAB の tubeplot 相当、2026-09-23)
#
# ★平行移動フレームで掃く(フレネ枠を使わない —— 直線部で法線が定義できず、
#   変曲点で従法線が反転して管がねじれる)。真値は、円を中心線にすると
#   トーラスになり体積 2 pi^2 R r^2・表面積 4 pi^2 R r が解析解であること。
# ------------------------------------------------------------------------- #

def curve3d_tube_mesh(points, radius=0.1, segments=12, closed=False):
    """A space curve as a tube mesh — the MATLAB ``tubeplot``, with a volume you can check.

    Sweeps a circle of *radius* along the polyline using a **parallel-transport**
    frame (no Frenet frame: the normal of a straight segment is undefined and the
    binormal flips at an inflection, which twists the tube). Returns
    ``(vertices, faces)`` for the existing 3-D viewers and mesh ops.

    ★**Why this earns its place**: for a closed circular centre line the tube is a
    torus, whose volume ``2 pi^2 R r^2`` and area ``4 pi^2 R r`` are analytic —
    and the existing ``mesh_volume`` / ``mesh_area`` ops measure the result. Two
    independent implementations meeting at a closed form is a real check; "it
    looks like a tube" is not.

    **Raises** ``ValueError``: fewer than 2 points; not (N, 3); radius not
    positive; fewer than 3 segments; non-finite input; or a zero tangent from
    the finite-difference gradient. A single repeated interior pair can still have a non-zero tangent.
    """
    op = "curve3d_tube_mesh"
    p = np.asarray(points, dtype=np.float64)
    if p.ndim != 2 or p.shape[1] != 3 or p.shape[0] < 2:
        raise ValueError("%s: points must be (N, 3) with N >= 2, got %s"
                         % (op, (p.shape,)))
    if not np.all(np.isfinite(p)):
        raise ValueError("%s: points contain a non-finite value" % op)
    r = float(radius)
    if not np.isfinite(r) or r <= 0:
        raise ValueError("%s: radius must be finite and > 0, got %r" % (op, radius))
    k = int(segments)
    if k < 3:
        raise ValueError("%s: segments must be >= 3, got %r" % (op, segments))
    q = np.vstack([p, p[:1]]) if closed else p
    tang = np.gradient(q, axis=0)
    if closed:                                   # the ends are neighbours: one direction at the seam
        tang[0] = tang[-1] = 0.5 * (p[1] - p[-1])
    ln = np.linalg.norm(tang, axis=1)
    if np.any(ln <= 0):
        raise ValueError("%s: the curve repeats a point — the direction is undefined "
                         "there (drop duplicates first)" % op)
    tang = tang / ln[:, None]

    # 平行移動フレーム(Frenet を使わない理由は docstring に書いたとおり)
    ref = np.array([0.0, 0.0, 1.0])
    if abs(float(tang[0] @ ref)) > 0.9:
        ref = np.array([1.0, 0.0, 0.0])
    nrm = np.empty_like(tang)
    v = ref - tang[0] * float(tang[0] @ ref)
    nrm[0] = v / np.linalg.norm(v)
    for i in range(1, tang.shape[0]):
        v = nrm[i - 1] - tang[i] * float(tang[i] @ nrm[i - 1])
        nv = np.linalg.norm(v)
        nrm[i] = (v / nv) if nv > 1e-12 else nrm[i - 1]
    bin_ = np.cross(tang, nrm)
    if closed:                                   # carried once around, the frame comes back turned: spread it out
        turn = np.arctan2(float(nrm[-1] @ bin_[0]), float(nrm[-1] @ nrm[0]))
        way = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
        a = (-turn * way / way[-1])[:, None]
        nrm, bin_ = np.cos(a) * nrm + np.sin(a) * bin_, np.cos(a) * bin_ - np.sin(a) * nrm

    th = np.linspace(0.0, 2.0 * np.pi, k, endpoint=False)
    # ring[i, j] = cos(th_j) * normal_i + sin(th_j) * binormal_i   -> (m, k, 3)
    ring = (np.cos(th)[None, :, None] * nrm[:, None, :]
            + np.sin(th)[None, :, None] * bin_[:, None, :])
    if closed:
        ring[-1] = ring[0]                       # the same points, not equal up to rounding
    V = (q[:, None, :] + r * ring).reshape(-1, 3)

    m = q.shape[0]
    faces = []
    for i in range(m - 1):
        for j in range(k):
            a = i * k + j
            b = i * k + (j + 1) % k
            c = (i + 1) * k + j
            d = (i + 1) * k + (j + 1) % k
            faces.append((a, c, d))
            faces.append((a, d, b))
    return V, np.asarray(faces, dtype=np.int64)


# ------------------------------------------------------------------------- #
# 点群をそのまま描く(2026-10-18)—— 細胞体 12 万個の脳を、点のまま絵にする
#
# 既存の点の描画は 3 つあったが、どれも「点群を絵にする op」ではなかった:
#   * ``render_point_depth``(match3d)は 1 点 = 1 画素の z-buffer で、色も足跡も無い深度画像
#   * ``points_activity_video``(conngraph)は活動の動画の出口で、状態列 (T, n) が必須・正射影の四角
#   * ``gs_render``(gsplatnp)は 3DGS の dict(共分散・法線・不透明度)を要し、Lambert で陰影をつける
# 名刺の裏のハエの脳は、この穴を手書きの numpy で埋めていた。ここで汎用の op にする。
# ------------------------------------------------------------------------- #

#: 点 × 足跡の画素の組の上限(これを超える描画は黙って遅く走らせず拒否する)
POINTS_RENDER_MAX_PAIRS = 40_000_000
_POINTS_RENDER_FOOTPRINTS = ("gaussian", "disc", "point")
_POINTS_RENDER_COMPOSITES = ("over", "add")
_POINTS_RENDER_PROJECTIONS = ("orthographic", "perspective")


def points_render(points, colors=None, size=(256, 256), K=None, R=None, t=None,
                  projection="orthographic", radius_px=1.5, footprint="gaussian",
                  composite="over", opacity=1.0, depth_cue=0.0,
                  background=(0.0, 0.0, 0.0), margin=0.05):
    """Render an (N, 3) point cloud to an RGB image (H, W, 3): anti-aliased splats, depth-sorted, deterministic.

    カメラは ``project_points`` / ``render_point_depth`` と同じ OpenCV の規約:
    ``P_cam = R @ P + t``(+Z が前、u が右、v が下)。画素 ``(row=r, col=c)`` の中心が
    連続座標 ``(u, v) = (c, r)``(このモジュール冒頭の画素中心の規約。0.5 を足さない)。

    * ``projection="orthographic"``: ``u = fx·X + s·Y + cx``、``v = fy·Y + cy``(Z は順序だけに使う)。
      ``K`` が None なら**自動で収める**: R, t を当てた後の XY の箱が、縁 ``margin``(画像の短辺に
      対する割合)を残して画像に入る最大の等方倍率で、箱の中心を画像の中心 ``((W-1)/2, (H-1)/2)`` に置く。
    * ``projection="perspective"``: ``u = fx·X/Z + s·Y/Z + cx``、``v = fy·Y/Z + cy``。Z ≤ 0 の点
      (カメラの後ろ)は描かない。透視は距離が決まらないと収められないので ``K`` が要る(None は拒否)。

    足跡(``footprint``、半径 ``radius_px`` 画素):

    * ``"gaussian"``: 重み ``w = exp(-d²/(2σ²))``、σ = radius_px / 2(半径 = 2σ)。|Δu| か |Δv| が 4σ を
      超える画素は 0(円でなく軸ごとに切るので足跡は x と y の積に分かれ、加算の像の列の和は点の行の
      位置に依らない)。像の重心は射影位置に 1e-3 画素以内で乗る(3σ で切ると切り口の非対称で
      0.017 画素ずれた。実測)。
    * ``"disc"``: 半径 ``radius_px`` の円の画素被覆を 1 画素幅の線形ランプで近似
      ``w = clip(radius_px + 0.5 - d, 0, 1)``(縁が階段にならない)。小さな円は画素に量子化されるので、
      像の重心のずれは半径 1〜1.5 画素で最大 0.05 画素(小数画素の位置を測るなら gaussian)。
    * ``"point"``: 最寄りの 1 画素だけ(``round``、``render_point_depth`` と同じ画素)。

    d は点の射影位置(小数画素のまま)から画素中心までの距離 —— 点を画素に丸めてから
    円を置くのではないので、0.3 画素ずれた点の像は 0.3 画素ずれる。

    重ね方(``composite``):

    * ``"over"``(既定): 画素ごとに**手前から**アルファ合成 ``C = Σ c_i α_i T_i``、
      ``T_i = Π_{j が手前}(1 - α_j)``、``α_i = opacity · w_i``(足跡の重みは最大 1)、
      最後に ``(1 - Σ α_i T_i) · background``。順序は**深さ Z**で決め、入力の並びには依らない
      (Z が等しい点どうしだけ入力の番号順。丸めの屑で入れ替わらないよう Z の同点は番号で決める)。
      opacity = 1 で足跡の中心(w = 1)に来た点は、その画素で後ろを完全に隠す(z-buffer と同じ勝ち方)。
      積は log を取らずに層ごとに掛けるので、不透明な点の後ろの透過率は厳密に 0。
    * ``"add"``: 足跡を**和が 1** に正規化して足す ``C = background + Σ opacity · c_i · ŵ_i``。
      画像に収まった点については光の総量が厳密に保存される(``Σ (C - background) = Σ opacity · c_i``)。
      密度の絵で、値は 1 を超えうる(切らない。トーンは呼び手が決める)。

    ``colors``: None なら一様な明るい灰 (0.9, 0.9, 0.9)。(3,) なら全点に 1 色、(N, 3) なら点ごと。値は 0〜1。
    ``depth_cue``(0〜1): 描かれる点の Z を手前 0・奥 1 に正規化した zn で、色に ``1 - depth_cue · zn``
    を掛ける(奥ほど暗い。0 で無効)。``background``: 背景の RGB(0〜1)。``size``: ``(H, W)`` か整数(正方)。

    返り値: float64 の (H, W, 3)。``"over"`` なら 0〜1 に収まる。

    fail-closed(ValueError): 点が (N, 3) でない・有限でない、空の入力(``points`` が 0 要素)、
    色の形か値域が違う、未知の projection / footprint / composite、radius_px ≤ 0、opacity が (0, 1] の外、
    depth_cue が [0, 1] の外、margin が [0, 0.5) の外、画素数が ``MAX_PIXELS`` 超、透視で K が無い、
    K が 3×3 でない・fx か fy が 0、点 × 足跡の組が ``POINTS_RENDER_MAX_PAIRS`` を超える。
    画像に 1 点も入らないのは拒否しない(背景だけの画像が正しい答え)。

    後段: ``tonemap_reinhard`` / ``antialias``、図は imgio で保存。深度だけなら ``render_point_depth``。
    """
    op = "points_render"
    P = np.asarray(points, dtype=np.float64)
    if P.size == 0:
        raise ValueError(f"{op}: points is empty — pass at least one (x, y, z) point")
    if P.ndim != 2 or P.shape[1] != 3:
        raise ValueError(f"{op}: points must be an (N, 3) array, got shape {P.shape}")
    if not np.isfinite(P).all():
        raise ValueError(f"{op}: points contain NaN or inf — drop them before rendering")
    n = P.shape[0]
    if isinstance(size, (int, np.integer)):
        H = W = int(size)
    else:
        sz = tuple(int(s) for s in size)
        if len(sz) != 2:
            raise ValueError(f"{op}: size must be (H, W) or an int, got {size!r}")
        H, W = sz
    if H <= 0 or W <= 0:
        raise ValueError(f"{op}: size must be positive, got {H}x{W}")
    if H * W > MAX_PIXELS:
        raise ValueError(f"{op}: {H}x{W} = {H * W} pixels exceeds MAX_PIXELS={MAX_PIXELS}")
    if projection not in _POINTS_RENDER_PROJECTIONS:
        raise ValueError(f"{op}: projection must be one of {_POINTS_RENDER_PROJECTIONS}, got {projection!r}")
    if footprint not in _POINTS_RENDER_FOOTPRINTS:
        raise ValueError(f"{op}: footprint must be one of {_POINTS_RENDER_FOOTPRINTS}, got {footprint!r}")
    if composite not in _POINTS_RENDER_COMPOSITES:
        raise ValueError(f"{op}: composite must be one of {_POINTS_RENDER_COMPOSITES}, got {composite!r}")
    radius_px = float(radius_px)
    opacity = float(opacity)
    depth_cue = float(depth_cue)
    margin = float(margin)
    if not (np.isfinite(radius_px) and radius_px > 0.0):
        raise ValueError(f"{op}: radius_px must be a positive number, got {radius_px}")
    if not (np.isfinite(opacity) and 0.0 < opacity <= 1.0):
        raise ValueError(f"{op}: opacity must lie in (0, 1], got {opacity}")
    if not (np.isfinite(depth_cue) and 0.0 <= depth_cue <= 1.0):
        raise ValueError(f"{op}: depth_cue must lie in [0, 1], got {depth_cue}")
    if not (np.isfinite(margin) and 0.0 <= margin < 0.5):
        raise ValueError(f"{op}: margin must lie in [0, 0.5), got {margin}")
    bg = np.asarray(background, dtype=np.float64).reshape(-1)
    if bg.shape != (3,) or not np.isfinite(bg).all() or bg.min() < 0.0 or bg.max() > 1.0:
        raise ValueError(f"{op}: background must be 3 finite values in [0, 1], got {background!r}")
    if colors is None:
        C = np.full((n, 3), 0.9)
    else:
        C = np.asarray(colors, dtype=np.float64)
        if C.shape == (3,):
            C = np.broadcast_to(C, (n, 3))
        if C.shape != (n, 3):
            raise ValueError(f"{op}: colors must be (3,) or (N, 3) = ({n}, 3), got shape {C.shape}")
        if not np.isfinite(C).all() or C.min() < 0.0 or C.max() > 1.0:
            raise ValueError(f"{op}: colors must be finite and lie in [0, 1]")

    # --- カメラ座標へ ---
    Pc = P
    if R is not None:
        Rm = np.asarray(R, dtype=np.float64)
        if Rm.shape != (3, 3) or not np.isfinite(Rm).all():
            raise ValueError(f"{op}: R must be a finite 3x3 matrix, got shape {Rm.shape}")
        Pc = Pc @ Rm.T
    if t is not None:
        tv = np.asarray(t, dtype=np.float64).reshape(-1)
        if tv.shape != (3,) or not np.isfinite(tv).all():
            raise ValueError(f"{op}: t must be 3 finite values, got {t!r}")
        Pc = Pc + tv
    X, Y, Z = Pc[:, 0], Pc[:, 1], Pc[:, 2]

    if K is None:
        if projection == "perspective":
            raise ValueError(f"{op}: a perspective render needs K (the distance to the cloud fixes the scale)"
                             " — pass K, or use projection='orthographic' to auto-fit")
        x0, x1, y0, y1 = X.min(), X.max(), Y.min(), Y.max()
        span = max(x1 - x0, y1 - y0)
        avail = (min(H, W) - 1) * (1.0 - 2.0 * margin)
        s = avail / span if span > 0.0 else 1.0
        Km = np.array([[s, 0.0, (W - 1) / 2.0 - s * (x0 + x1) / 2.0],
                       [0.0, s, (H - 1) / 2.0 - s * (y0 + y1) / 2.0],
                       [0.0, 0.0, 1.0]])
    else:
        Km = np.asarray(K, dtype=np.float64)
        if Km.shape != (3, 3) or not np.isfinite(Km).all() or Km[0, 0] == 0.0 or Km[1, 1] == 0.0:
            raise ValueError(f"{op}: K must be a finite 3x3 intrinsic matrix with fx, fy != 0")
    if projection == "perspective":
        vis = Z > 0.0
        Zs = np.where(vis, Z, 1.0)
        u = Km[0, 0] * X / Zs + Km[0, 1] * Y / Zs + Km[0, 2]
        v = Km[1, 1] * Y / Zs + Km[1, 2]
    else:
        vis = np.ones(n, dtype=bool)
        u = Km[0, 0] * X + Km[0, 1] * Y + Km[0, 2]
        v = Km[1, 1] * Y + Km[1, 2]

    img = np.empty((H, W, 3), dtype=np.float64)
    img[:] = bg
    idx = np.flatnonzero(vis)
    if idx.size == 0:
        return img
    u, v, Z, C = u[idx], v[idx], Z[idx], C[idx]
    if depth_cue > 0.0:
        zr = float(Z.max() - Z.min())
        zn = (Z - Z.min()) / zr if zr > 0.0 else np.zeros_like(Z)
        C = C * (1.0 - depth_cue * zn)[:, None]

    # --- 足跡の窓(丸めた中心のまわりの整数オフセット) ---
    if footprint == "gaussian":
        sigma = radius_px / 2.0
        reach = 4.0 * sigma
    elif footprint == "disc":
        sigma = 0.0
        reach = radius_px + 0.5
    else:
        sigma = 0.0
        reach = 0.0
    half = int(np.ceil(reach + 0.5)) if footprint != "point" else 0
    off = np.arange(-half, half + 1)
    oy, ox = np.meshgrid(off, off, indexing="ij")
    ox, oy = ox.reshape(-1), oy.reshape(-1)
    m = idx.size
    if m * ox.size > POINTS_RENDER_MAX_PAIRS:
        raise ValueError(f"{op}: {m} points x {ox.size} footprint pixels = {m * ox.size} pairs exceeds "
                         f"POINTS_RENDER_MAX_PAIRS={POINTS_RENDER_MAX_PAIRS} — fewer points or a smaller radius_px")
    # 画像から遠く外れた点で int への変換が溢れないよう、窓の届かない点は先に落とす
    near = (u > -half - 1.0) & (u < W + half) & (v > -half - 1.0) & (v < H + half)
    sel = np.flatnonzero(near)
    if sel.size == 0:
        return img
    u, v, Z, C = u[sel], v[sel], Z[sel], C[sel]
    pid = np.arange(sel.size)
    uc = np.rint(u).astype(np.int64)
    vc = np.rint(v).astype(np.int64)
    px = (uc[:, None] + ox[None, :]).reshape(-1)
    py = (vc[:, None] + oy[None, :]).reshape(-1)
    pp = np.repeat(pid, ox.size)
    du = px - np.repeat(u, ox.size)
    dv = py - np.repeat(v, ox.size)
    d2 = du * du + dv * dv
    if footprint == "gaussian":
        w = np.exp(-d2 / (2.0 * sigma * sigma))
        w[(np.abs(du) > reach) | (np.abs(dv) > reach)] = 0.0       # 軸ごとに切る = x と y に分かれる
    elif footprint == "disc":
        w = np.clip(radius_px + 0.5 - np.sqrt(d2), 0.0, 1.0)
    else:
        w = np.ones_like(d2)
    if composite == "add":
        tot = np.bincount(pp, weights=w, minlength=sel.size)   # 窓全体での和(画像の外も含む)
        w = w / np.where(tot > 0.0, tot, 1.0)[pp]
    inside = (w > 0.0) & (px >= 0) & (px < W) & (py >= 0) & (py < H)
    px, py, pp, w = px[inside], py[inside], pp[inside], w[inside]
    if pp.size == 0:
        return img
    pix = py * W + px
    flat = img.reshape(-1, 3)
    if composite == "add":
        for k in range(3):
            flat[:, k] += np.bincount(pix, weights=opacity * w * C[pp, k], minlength=H * W)
        return img
    # over: 画素 → 深さ → 番号 の順に並べ、画素ごとの手前からの透過率を累積で出す
    order = np.lexsort((pp, Z[pp], pix))
    pix, pp, w = pix[order], pp[order], w[order]
    a = opacity * w
    starts = np.r_[0, np.flatnonzero(np.diff(pix)) + 1]
    counts = np.diff(np.r_[starts, pix.size])
    # 透過率 T は画素ごとの積を「k 番目に手前の層」ごとにそのまま掛けていく(log を取らないので
    # 丸めが積もらず、不透明 α = 1 の後ろは厳密に 0)。層 k を持つ画素は counts の降順で前詰めになる
    gord = np.argsort(-counts, kind="stable")
    cnt_sorted = counts[gord]
    T = np.empty(pix.size)
    T[starts] = 1.0
    for k in range(1, int(counts.max())):
        g = gord[:int(np.searchsorted(-cnt_sorted, -k, side="left"))]
        prev = starts[g] + k - 1
        T[prev + 1] = T[prev] * (1.0 - a[prev])
    wt = a * T
    A = np.bincount(pix, weights=wt, minlength=H * W)
    for k in range(3):
        flat[:, k] = np.bincount(pix, weights=wt * C[pp, k], minlength=H * W) + (1.0 - A) * bg[k]
    np.clip(img, 0.0, 1.0, out=img)
    return img


__all__ += ["points_render", "POINTS_RENDER_MAX_PAIRS"]
