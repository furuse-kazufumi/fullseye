# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Review of 1.3.6: camview, planeconv, solidconv. Truth: closed forms, numeric derivatives, cv2, random cameras."""
import numpy as np
import pytest

import camview as cv
import planeconv as pc
import solidconv as sc

REL = 2.3e-10


def random_camera(rng, dist=None, size=(64, 48)):
    q, r = np.linalg.qr(rng.normal(size=(3, 3)))
    q = q * np.sign(np.diag(r))
    q[:, 0] *= np.linalg.det(q)
    K = [[rng.uniform(40, 400), rng.uniform(-30, 30), rng.uniform(10, 50)], [0, rng.uniform(40, 400), rng.uniform(10, 40)], [0, 0, 1]]
    return cv.camera_model(K, size, (q, rng.uniform(-2, 2, 3)), axes="opencv", direction="world_to_camera", dist=dist)


# ---- 1: the surface at the seed ------------------------------------------- #
def scene(faces, shape=(48, 64), back=20.0):
    """depth from planes 1/z = a x + b y + c on pixel boxes (row0, row1, col0, col1); -> camera, depth, label"""
    cam = cv.camera_model([[80, 0, 31.5], [0, 80, 23.5], [0, 0, 1]], shape[::-1])
    v, u = np.mgrid[:shape[0], :shape[1]]
    z, lab = np.full(shape, back), np.zeros(shape, int)
    for i, (r0, r1, c0, c1, a, b, c) in enumerate(faces, 1):
        z[r0:r1, c0:c1] = (1 / (a * (u - 31.5) / 80 + b * (v - 23.5) / 80 + c))[r0:r1, c0:c1]
        lab[r0:r1, c0:c1] = i
    return cam, z, lab


FACES = [(4, 30, 5, 30, 0.02, 0.01, 0.2), (10, 16, 40, 46, 0, 0, 0.1), (20, 24, 40, 44, 0.03, -0.02, 0.125), (34, 36, 50, 52, 0, 0, 0.25),
         (32, 44, 10, 40, -0.05, 0.03, 0.15), (24, 28, 40, 44, 0, 0, 0.09)]


def picked(cam, z, at, **kw):
    r = cv.view_region_to_points(cam, z, mask=np.ones(z.shape, bool), one_surface=True, at_xy=at, **kw)
    m = np.zeros(z.shape, bool)
    m[r["uv"][:, 1].astype(int), r["uv"][:, 0].astype(int)] = True
    return m, r


@pytest.mark.parametrize("face", range(7))
def test_the_surface_at_the_seed_large_or_small_middle_or_edge(face):
    cam, z, lab = scene(FACES)
    rr, cc = np.nonzero(lab == face)
    k = np.unique(np.linspace(0, len(rr) - 1, 9).astype(int))                # with the first and the last pixel: corners
    assert len(k) >= 4
    for kw in ({}, {"depth_sd": 0}):
        for i in k:
            m, r = picked(cam, z, (cc[i], rr[i]), **kw)
            assert np.array_equal(m, lab == face) and r["reason"] == "", (rr[i], cc[i])


def test_the_surface_at_the_seed_with_noise():
    cam, z, lab = scene(FACES)
    for seed in range(5):
        d = z + np.random.default_rng(seed).normal(0, 0.01, z.shape)
        for face, at in ((2, (42, 12)), (2, (40, 10)), (1, (5, 4)), (5, (39, 43))):
            m, r = picked(cam, d, at, depth_sd=0.01)
            T = lab == face
            assert m[at[1], at[0]] and (m & T).sum() > 0.75 * T.sum() and (m & ~T).sum() < 0.1 * T.sum()


def test_a_seed_without_a_depth_or_without_a_surface():
    cam, z, lab = scene(FACES)
    d = z.copy()
    d[12, 42] = np.nan
    d[10, 40] = 0                                                              # the corner of the small face
    m, _ = picked(cam, d, (42, 12))
    assert np.array_equal(m, (lab == 2) & (d > 0))
    e = z.copy()
    e[15, 15] = 9.0                                                            # one flying pixel on the big face
    m, r = picked(cam, e, (15, 15))
    assert (m & (lab == 1)).sum() == (lab == 1).sum() - 1 and not m[15, 15] and "stands alone" in r["reason"]
    e[8:40, 60] = 6.0                                                          # one pixel wide: its plane is not known
    m, r = picked(cam, e, (60, 20))
    assert not m.any() and "too narrow" in r["reason"] and r["frame"] is None


# ---- 3: the fold ----------------------------------------------------------- #
def distort(d, x, y):
    k1, k2, p1, p2, k3 = d
    r2 = x * x + y * y
    g = 1 + k1 * r2 + k2 * r2 ** 2 + k3 * r2 ** 3
    return x * g + 2 * p1 * x * y + p2 * (r2 + 2 * x * x), y * g + p1 * (r2 + 2 * y * y) + 2 * p2 * x * y


def first_fold(d, t, top=3.0, n=6000):
    """along one direction: first radius where the numeric Jacobian determinant is not positive"""
    r = np.linspace(0, top, n)
    x, y, h = r * np.cos(t), r * np.sin(t), 1e-5
    a, b = distort(d, x + h, y), distort(d, x - h, y)
    e, f = distort(d, x, y + h), distort(d, x, y - h)
    det = ((a[0] - b[0]) * (e[1] - f[1]) - (a[1] - b[1]) * (e[0] - f[0])) / (4 * h * h)
    k = np.flatnonzero(det <= 0)
    return r[k[0]] if len(k) else np.inf


def test_the_fold_with_tangential_distortion():
    rng = np.random.default_rng(3)
    K = [[200, 5, 200], [0, 210, 150], [0, 0, 1]]
    folded = seen = 0
    for i in range(150):
        d = rng.normal(0, [0.25, 0.08, 0.03, 0.03, 0.02])
        if i % 5 == 0:
            d[2:4] = 0
        cam = cv.camera_model(K, (400, 300), dist=d)
        t = rng.uniform(0, 2 * np.pi, 6)
        f = np.array([first_fold(d, a) for a in t])
        folded += int(np.isfinite(f).sum())
        for s, want in ((0.998, True), (1.002, False)):
            r = np.where(np.isfinite(f), f * s, 1.0 if want else np.nan)
            g = np.isfinite(r)
            P = np.stack([r * np.cos(t), r * np.sin(t), np.ones(6)], 1)[g]
            got = cv.view_points_to_pixels(cam, P)
            assert (got["in_lens"] == want).all(), (d, f)
            if want:                                                           # and what is inside comes back to itself
                k = got["in_image"]
                seen += int(k.sum())
                q = cv.view_pixels_to_rays(cam, got["uv"][k])
                assert q["ok"].all() and np.abs(q["per_depth"] - P[k]).max(initial=0) < 1e-3
    assert folded > 300 and seen > 100


def test_a_usual_lens_reaches_as_far_as_before():
    for d in ([-0.30, 0.09, 0.001, -0.002, 0], [0.2, 0.05, 0, 0.001, 0], [-0.32, 0.11, 0.001, -0.002, -0.01]):
        cam = cv.camera_model([[600, 0, 319.5], [0, 590, 239.5], [0, 0, 1]], (640, 480), dist=d)
        r = cv.view_pixels_to_rays(cam, cv._image_uv(cam))
        back = cv.view_points_to_pixels(cam, r["per_depth"])
        assert r["ok"].all() and back["in_lens"].all() and np.abs(back["uv"] - cv._image_uv(cam)).max() < 2e-6


# ---- 13: range and depth --------------------------------------------------- #
def test_range_image_of_a_plane_with_a_thousand_cameras():
    rng = np.random.default_rng(1)
    done = 0
    for _ in range(1000):
        cam = random_camera(rng, size=(8, 6))
        n = cam.R.T @ np.append(rng.uniform(-0.5, 0.5, 2), -1)
        at = cam.center + 5 * cam.forward
        ray = cv.view_pixels_to_rays(cam, cv._image_uv(cam))
        z = ((at - cam.center) @ n) / (ray["per_depth"] @ n)
        uv = rng.uniform(0, [7, 5], (6, 2))
        one = cv.view_pixels_to_rays(cam, uv)["per_depth"]
        want = cam.center + (((at - cam.center) @ n) / (one @ n))[:, None] * one
        rng_img = (z * np.linalg.norm(ray["per_depth"], axis=1)).reshape(cam.shape)
        a = cv.view_pixels_to_points(cam, uv, rng_img, depth_kind="range", sample="plane")
        flat = cv.view_pixels_to_points(cam, uv, z.reshape(cam.shape), sample="plane")
        good = np.abs(flat["points"] - want).max(1) < 1e-9                     # the others are at an edge: nearest pixel
        assert np.abs(a["points"][good] - want[good]).max(initial=0) < 1e-9
        done += int(good.sum())
    assert done > 4000


# ---- 20: uncertainty ------------------------------------------------------- #
@pytest.mark.parametrize("lens", [False, True])
def test_every_source_against_numeric_derivatives(lens):
    """1000 cameras with skew: the covariance of focal length, image centre and pixel from finite differences."""
    rng = np.random.default_rng(7)
    done = 0
    for _ in range(1000):
        d = rng.normal(0, [0.1, 0.02, 0.005, 0.005, 0.002]) if lens else None
        cam = random_camera(rng, d)
        uv, z = rng.uniform(0, [63, 47], (1, 2)), rng.uniform(1, 9)

        def point(K, q):
            c = cv.CameraModel(K, cam.width, cam.height, cam.R, cam.t, cam.dist)
            return cv.view_pixels_to_points(c, q, z)["points"][0]

        h = 1e-3
        F, U, V = np.zeros((3, 3)), np.zeros((3, 3)), np.zeros((3, 3))
        F[0, 0] = F[1, 1] = U[0, 2] = V[1, 2] = h
        for kw, steps in (({"focal_sd": 1.0}, (F,)), ({"center_sd": 1.0}, (U, V))):
            r = cv.view_point_uncertainty(cam, uv, z, **kw)
            J = np.stack([(point(cam.K + s, uv) - point(cam.K - s, uv)) / (2 * h) for s in steps], 1)
            if not r["ok"][0] or not np.isfinite(J).all():
                continue
            C = J @ J.T
            assert np.abs(r["cov"][0] - C).max() < 1e-5 * np.abs(C).max()
            done += 1
    assert done > 1500


# ---- 19, 22: points -------------------------------------------------------- #
def test_the_radius_of_a_point():
    cam = cv.camera_model(np.eye(3), (12, 12))
    rng = np.random.default_rng(2)
    v, u = np.mgrid[:12, :12]
    for R in (0.2, 0.5, 0.6, 0.75, 1.0, 1.5, 2.6):
        for _ in range(40):
            p = rng.uniform(3, 8, 2)
            obj = [{"points": [[*p, 1]], "radius_px": R, "id": 7}]
            want = np.hypot(u - p[0], v - p[1]) <= R
            assert np.array_equal(cv.view_render(cam, obj)["object_id"] == 7, want)
            assert np.array_equal(cv.view_ray_hits(cam, cv._image_uv(cam), obj)["n_hits"].reshape(12, 12) == 1, want)
    zero = [{"points": [[3.4, 4.3, 1]], "radius_px": 0, "id": 7}]
    assert np.argwhere(cv.view_render(cam, zero)["object_id"]).tolist() == [[4, 3]]
    assert cv.view_ray_hits(cam, [[3, 4], [4, 4]], zero)["n_hits"].tolist() == [1, 0]


def test_points_on_the_border_of_two_pixels_are_seen_whole():
    for K, z in ((np.eye(3), 1.0), (np.array([[300.0, 0, 7.5], [0, 290, 5.5], [0, 0, 1]]), 3.0)):
        cam = cv.camera_model(K, (16, 12))
        for u in np.arange(0, 15) + 0.5:
            for R in (0, 1.5):
                P = [[(u - K[0, 2]) / K[0, 0] * z, (4.5 - K[1, 2]) / K[1, 1] * z, z]]
                wall = {"plane": {"point": [0, 0, 9], "normal": [0, 0, 1]}, "id": 3}
                for obj in ([{"points": P, "radius_px": R, "id": 7}], [{"points": P, "radius_px": R, "id": 7}, wall]):
                    o = cv.view_visible_share(cam, obj)["objects"][0]
                    assert o["hidden"] == 0 and o["hidden_by"] == {} and o["visible"] > 0
                    assert o["total"] == o["visible"] + o["outside"] and (R or o["total"] == 1)


# ---- 4, 31, 32 and far away things ----------------------------------------- #
@pytest.mark.parametrize("move", [(0, 0, 0), (2.0 ** 30, 0, 0), (0, -(2.0 ** 30), 0), (2.0 ** 30, 2.0 ** 29, 0), (0, 0, 2.0 ** 30), (2.0 ** 34, 0, 5)])
def test_a_section_does_not_depend_on_the_place(move):
    V, F = sc.mesh_from_shape({"box": {"center": [0, 0, 0], "size": [2, 4, 2.0 ** -13]}})
    for side, z, area in (("above", 0, 8), ("below", 0, 8), ("above", -(2.0 ** -14), 8), ("below", -(2.0 ** -14), 0), ("above", 2.0 ** -14, 0)):
        r = sc.mesh_cut_by_plane((V + move, F), pc.plane_frame(point=np.add(move, [0, 0, z]), normal=[0, 0, 1]), side=side)
        assert r["area"] == area and len(r["rings"]) == (area > 0) and r["lines"] == []


def test_a_tilted_section_through_corners_far_away():
    rng = np.random.default_rng(4)
    for far in (0, 1e3, 1e6):
        for _ in range(30):
            f = pc.plane_frame(point=rng.uniform(-1, 1, 3) * far, normal=rng.normal(size=3))
            V, F = sc.mesh_extrude_polygon([[0, 0], [3, 0], [3, 2], [0, 2]], 1.5, f)      # its bottom lies on the plane
            up, down = (sc.mesh_cut_by_plane((V, F), f, side=s) for s in ("above", "below"))
            assert up["area"] == pytest.approx(6, rel=1e-6) and down["rings"] == [] and up["lines"] == down["lines"] == []


def test_every_unused_point_is_listed():
    P = [(10, 10), (0, 0), (1, 0), (0, 1), (10, 10), (1, 0), (-9, 4), (10, 10)]
    p = pc.plane_points_to_polygon(P, gap=2)
    assert p["area"] == 0.5 and p["unused"].tolist() == [0, 4, 6, 7]


def test_one_far_point_does_not_erase_the_outline():
    g = np.stack(np.meshgrid(np.arange(6.0), np.arange(5.0)), -1).reshape(-1, 2)
    p = pc.plane_points_to_polygon(np.concatenate([g, [[3e7, 2e7]]]), gap=2)
    assert p["area"] == pytest.approx(20) and p["unused"].tolist() == [30]


def test_one_far_face_does_not_erase_the_near_one():
    V = np.array([[-1, -1, 2.0], [1, -1, 2], [0, 1, 2], [-1e10, -1e10, 1e10], [1e10, -1e10, 1e10], [0, 1e10, 1e10]])
    cam = cv.camera_model([[10, 0, 8], [0, 10, 8], [0, 0, 1]], (17, 17))
    h = cv.view_ray_hits(cam, [[8, 8]], [{"mesh": (V, [[0, 1, 2], [3, 4, 5]])}])
    assert h["face_id"].tolist() == [0, 1] and h["depth"] == pytest.approx([2, 1e10], rel=REL)


def test_thin_holes():
    for w, h in ((1e6, 1.0), (1.0, 1e6), (1e8, 1e-2)):
        outer = np.array([[0, 0], [w, 0], [w, h], [0, h]])
        for hole in (np.array([[.1, .75], [.9, .75], [.9, .25], [.1, .25]]), np.array([[.1, .5], [.9, .52], [.9, .5]]), np.array([[.3, .2], [.3001, .2], [.3, .9]])):
            q = hole * [w, h]
            a = 0.5 * abs(np.sum(hole[:, 0] * np.roll(hole[:, 1], -1) - hole[:, 1] * np.roll(hole[:, 0], -1)))
            for poly in ({"rings": [outer, q], "hole": [False, True]}, [q[::-1], outer]):
                V, F = sc.mesh_extrude_polygon(poly, 2)
                vol = np.einsum("ij,ij->", V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]])) / 6
                assert vol == pytest.approx(2 * w * h * (1 - a), rel=1e-6)
    with pytest.raises(ValueError, match="hole marks"):                        # a ring beside the outline is not a hole
        sc.mesh_extrude_polygon({"rings": [[[0, 0], [1e6, 0], [1e6, 1], [0, 1]], [[0, 2], [1e5, 2], [1e5, 2.1]]], "hole": [False, True]}, 1)


def test_values_under_a_mask_are_not_read():
    cam = cv.camera_model([[10, 0, 2], [0, 10, 2], [0, 0, 1]], (5, 5))
    D = np.ma.masked_array(np.full((5, 5), 2.0), mask=np.eye(5, dtype=bool))
    r = cv.view_pixels_to_points(cam, [[1, 1], [2, 1]], D)
    assert r["ok"].tolist() == [False, True] and r["reason"][0] == "no depth at this pixel"
    P = np.ma.masked_array(np.eye(3), mask=np.eye(3, dtype=bool))
    for f in (lambda: cv.view_points_to_pixels(cam, P), lambda: pc.plane_frame(P)):
        with pytest.raises(ValueError, match="NaN"):
            f()
