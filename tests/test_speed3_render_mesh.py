from unittest.mock import patch

import numpy as np

import fullseye as fs
import render3d
from render3d import _BARY_EPS, _DET_EPS, _NEAR_EPS, _RASTER_PAIR_CHUNK
from speed3_support import assert_same, outcome


def old_impl(Ff, su, sv, depth_v, fnorm, w, h, zbuf, sil, normals,
                face, bary, want_attr) -> None:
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
    while base < total_pairs:
        stop = min(base + _RASTER_PAIR_CHUNK, total_pairs)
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


def mesh_case(w, h, count, seed, mode="hidden", attributes=True):
    rng = np.random.default_rng(seed)
    panel = np.array([[-.2, -.2], [1.2, -.2], [-.2, 1.2], [1.2, 1.2]])
    front = panel[[[0, 1, 2], [1, 3, 2], [0, 1, 2], [0, 1, 2]]]
    patches = rng.uniform(.07, .92, (count, 3, 2))
    z = rng.uniform(2, 3.8, (count, 1)) * rng.uniform(.92, 1.08, (count, 3))
    if mode == "unoccluded":
        uv = rng.uniform(.05, .95, (count, 1, 2)) + rng.uniform(-.025, .025, (count, 3, 2))
    else:
        uv = np.concatenate([front, patches])
        z = np.vstack([np.ones((4, 3)), z])
        if mode == "ties":
            z[8::4] = 1.0
        elif mode == "extreme_depth":
            z[8::4, 1] *= 20.0
        elif mode == "near_plane":
            z[8::4, 2] = -1.0
        elif mode == "degenerate":
            uv[8::4, 1] = uv[8::4, 2]
        elif mode == "front_last":
            uv, z = np.roll(uv, -4, axis=0), np.roll(z, -4, axis=0)
        elif mode == "partial_tiles":
            uv[1, 1, :] -= .45
        elif mode == "interleaved":
            z[8::4] = .8
    f = float(max(w, h))
    u, v = uv[..., 0] * w, uv[..., 1] * h
    vertices = np.stack([(u - w / 2) * z / f, (h / 2 - v) * z / f, -z], axis=-1).reshape(-1, 3)
    faces = np.arange(len(vertices), dtype=np.int64).reshape(-1, 3)
    K = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1.0]])
    kw = dict(width=w, height=h, background=np.nan, attributes=attributes)
    return (vertices, faces, np.eye(4), K), kw


def test_render_mesh_matches_original(monkeypatch):
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
    modes = ("hidden", "ties", "extreme_depth", "near_plane", "degenerate", "front_last",
             "partial_tiles", "interleaved", "unoccluded")
    for i in range(224):
        w, h = (64 + i % 19, 65 + i % 31) if i < 144 else (2 + i % 37, 3 + i % 41)
        args, kwargs = mesh_case(w, h, 38 + i % 25, 9120 + i, modes[i % len(modes)], i % 3 != 0)
        with patch.object(render3d, "_raster_all", old_impl):
            expected = outcome(fs.render_mesh, *args, **kwargs)
        assert_same(outcome(fs.render_mesh, *args, **kwargs), expected, i)

    (vertices, faces, pose, K), kwargs = mesh_case(64, 64, 50, 9812)
    bad_K = K.copy()
    bad_K[0, 0] = 0
    for i, args in enumerate(((vertices, faces[:0], pose, K), (vertices, faces - 1, pose, K),
                              (vertices, faces[:, :2], pose, K), (vertices * np.nan, faces, pose, K),
                              (vertices, faces, pose[:3], K), (vertices, faces, pose, bad_K))):
        with patch.object(render3d, "_raster_all", old_impl):
            expected = outcome(fs.render_mesh, *args, **kwargs)
        assert_same(outcome(fs.render_mesh, *args, **kwargs), expected, ("invalid/empty", i))


def test_render_mesh_rejects_hidden_candidates(monkeypatch):
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
    args, kwargs = mesh_case(91, 79, 75, 99413, "ties")
    with patch.object(render3d, "_raster_all", old_impl):
        expected = fs.render_mesh(*args, **kwargs)
    original = render3d._visible_after_seed
    rejected = []

    def observe(*args):
        visible = original(*args)
        rejected.append(np.count_nonzero(~visible))
        return visible

    monkeypatch.setattr(render3d, "_visible_after_seed", observe)
    assert_same(fs.render_mesh(*args, **kwargs), expected, "depth ties")
    assert rejected and rejected[0] > 0


def test_render_mesh_keeps_tolerated_edge_in_front_of_its_vertex_depth(monkeypatch):
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
    args, kwargs = mesh_case(95, 79, 75, 9932)
    vertices, faces, _, K = args
    row, col = 30, 32
    uv = np.array([[8, 59], [9, row + 1e-8], [73, row + 1e-8]])
    z = np.array([1.5, 1.0 + 1e-11, 1.0 + 1e-11])
    face_id = 8
    vertices[faces[face_id]] = np.column_stack([
        (uv[:, 0] - K[0, 2]) * z / K[0, 0],
        (K[1, 2] - uv[:, 1]) * z / K[1, 1],
        -z,
    ])
    with patch.object(render3d, "_raster_all", old_impl):
        expected = fs.render_mesh(*args, **kwargs)
    assert expected["face"][row, col] == face_id
    assert expected["depth"][row, col] < 1.0
    assert_same(fs.render_mesh(*args, **kwargs), expected, "barycentric edge tolerance")
