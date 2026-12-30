"""3D マッチング(shape/surface モデル)と 2D descriptor マッチング
(HALCON "3D Matching"/"Matching" chapter genuine, numpy).

既存 ppf(PPF surface matching)・registration(ICP)・reconstruction を再利用し、
統一 I/F の設定オブジェクト(handle=dict)として create/find/refine を提供する。
点群 = (N,3)。image = 2D float64。
"""
from __future__ import annotations

import numpy as np


# ── 3D surface モデル(PPF + ICP refine)──────────────────────────────────────── #
def create_deformable_surface_model(points, normals=None, dist_step=None):
    """変形 surface モデルを作る(PPF ベース)(create_deformable_surface_model)。"""
    from ppf import ppf_model
    model = ppf_model(np.asarray(points, float), normals, dist_step=dist_step)
    return {"ppf": model, "points": np.asarray(points, float), "deformable": True}


def find_deformable_surface_model(model, scene_points, scene_normals=None, min_score=0.2):
    """[部分対応] 剛体の PPF 照合で surface モデルをシーン点群から探す(find_deformable_surface_model)。

    する: ``ppf.surface_match``(点対特徴 PPF の投票 + ICP の精密化)で、モデルを**剛体として**照合する。
    しない: 変形は扱わない(HALCON の同名 operator は変形した物体を照合する)。変形した物体には剛体の最良の
    当てはまりが返るだけ。HALCON 対応の数え方では「部分対応」で、対応済みには数えない
    (``halcon_coverage.PARTIAL``)。

    ``found`` は ``inlier_fraction >= min_score``(モデルの点のうちシーンに重なった割合)。``found`` が False でも
    最良の姿勢を返す(``find_shape_model_3d`` と同じ約束)ので、姿勢を使う前に ``found`` を見ること。

    [Partial HALCON analogue] Rigid PPF surface matching only; deformation is not modelled.
    """
    from ppf import surface_match
    res = surface_match(model["ppf"], np.asarray(scene_points, float), scene_normals)
    res["found"] = bool(res["inlier_fraction"] >= min_score)
    return res


def refine_surface_model_pose(model_points, scene_points, init_R=None, init_t=None):
    """初期姿勢から ICP で surface モデル姿勢を精緻化(refine_surface_model_pose)。

    返す ``R, t`` は初期姿勢を含む全体の姿勢で、``R @ model + t`` がシーンに重なる。
    ``init_R`` / ``init_t`` は片方だけでもよい(無い方は単位行列 / 0)。
    """
    from registration import icp
    init = None
    if init_R is not None or init_t is not None:
        # 初期姿勢は icp に渡す。点へ先に掛けると、返りは残りの補正だけになり初期姿勢が抜け落ちる。
        init = (np.eye(3) if init_R is None else np.asarray(init_R, float),
                np.zeros(3) if init_t is None else np.asarray(init_t, float).reshape(3))
    R, t, *_ = _icp_compat(icp(np.asarray(model_points, float), np.asarray(scene_points, float),
                               init=init))
    return {"R": R, "t": t}


def _icp_compat(ret):
    """icp() の戻り(dict or tuple)を (R,t,...) へ正規化。"""
    if isinstance(ret, dict):
        return ret.get("R", np.eye(3)), ret.get("t", np.zeros(3)), ret
    if isinstance(ret, tuple):
        return ret[0], ret[1], ret
    return np.eye(3), np.zeros(3), ret


def refine_deformable_surface_model(model, scene_points, scene_normals=None):
    """変形 surface モデルを検出 → ICP で精緻化(refine_deformable_surface_model)。"""
    from registration import register
    src = model["points"]; dst = np.asarray(scene_points, float)
    reg = register(src, dst)
    R, t, _ = _icp_compat(reg)
    return {"R": R, "t": t}


def _depth_image_cloud(depth_image, focal, baseline, cx, cy, op):
    """深度画像 → 点群。主点 ``cx, cy`` が無ければ画素 (0, 0) とし、そう仮定したことを警告する。"""
    from reconstruction import reconstruct_surface_stereo
    if cx is None or cy is None:
        import warnings
        warnings.warn("%s: cx / cy not given — the principal point is taken as pixel (0, 0). For a "
                      "normal camera image this shears the cloud and the pose is wrong; pass cx and cy "
                      "(often the image centre)" % op, UserWarning, stacklevel=3)
        cx, cy = 0.0 if cx is None else cx, 0.0 if cy is None else cy
    d = np.asarray(depth_image, float)
    # depth を disparity とみなし点群化
    seen = d > 1e-6                                           # 0 = 測れなかった画素(0 で割る警告を出さない)
    disparity = np.divide(focal * baseline, d, out=np.zeros_like(d), where=seen)
    return reconstruct_surface_stereo(disparity, focal, baseline, cx, cy)


def find_surface_model_image(model, depth_image, focal=500.0, baseline=0.1, min_score=0.2,
                             cx=None, cy=None):
    """深度画像を点群化して surface モデルを検出(find_surface_model_image)。"""
    cloud = _depth_image_cloud(depth_image, focal, baseline, cx, cy, "find_surface_model_image")
    return find_deformable_surface_model(model, cloud, None, min_score)


def refine_surface_model_pose_image(model_points, depth_image, focal=500.0, baseline=0.1,
                                    cx=None, cy=None):
    """深度画像から点群化し ICP で姿勢精緻化(refine_surface_model_pose_image)。

    ``cx, cy`` は主点(列, 行)。省くと画素 (0, 0) とみなし ``UserWarning`` を出す。"""
    cloud = _depth_image_cloud(depth_image, focal, baseline, cx, cy,
                               "refine_surface_model_pose_image")
    return refine_surface_model_pose(model_points, cloud)


# ── 3D shape モデル(シルエット/エッジベース)────────────────────────────────── #
def create_shape_model_3d(points, cam_par, n_views=8):
    """[部分対応] 3D 点群・カメラのパラメータ・視点の数を入れるだけ(create_shape_model_3d)。

    する: ``{"points", "cam_par", "n_views"}`` を返す。投影は探す側(``find_shape_model_3d``)が毎回行う。
    しない: 視点を前もって作らない(視点球も、視点ごとの 2-D 形状モデルも無い)。HALCON 対応の数え方では
    「部分対応」で、対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] Stores points, camera and view count only; no precomputed views.
    """
    return {"points": np.asarray(points, float), "cam_par": cam_par, "n_views": int(n_views)}


def find_shape_model_3d(model, image, min_score=0.5):
    """[部分対応] 1 軸まわりの回転で投影したシルエットと NCC で 3D shape モデルを探す(find_shape_model_3d)。

    する: ``n_views`` 個の回転(y 軸まわり 0〜π)で投影し、NCC が最大の位置と角度を返す。
    しない: 視点球の探索・6 自由度の姿勢・エッジによる 3-D 形状照合。HALCON 対応の数え方では
    「部分対応」で、対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] One-axis view sweep with NCC; no view sphere, no full 6-DoF pose.

    投影テンプレートの寸法を使う。 / Use the projected template dimensions.
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    """
    from objmodel3d import project_shape_model_3d
    from matching import _ncc_map
    best = None
    for phi in np.linspace(0, np.pi, model["n_views"]):
        R = np.array([[np.cos(phi), 0, np.sin(phi)], [0, 1, 0], [-np.sin(phi), 0, np.cos(phi)]])
        pose = np.eye(4); pose[:3, :3] = R; pose[:3, 3] = [0, 0, 5]
        proj = project_shape_model_3d(model["points"], model["cam_par"], pose, np.asarray(image).shape)
        tmpl = proj["image"]
        if tmpl.sum() == 0:
            continue
        nccm = _ncc_map(tmpl, np.asarray(image, float))
        s = nccm.max()
        if best is None or s > best["score"]:
            idx = np.unravel_index(np.argmax(nccm), nccm.shape)
            best = {"score": float(s), "phi": float(phi), "found": True,
                    "row": int(idx[0]) + tmpl.shape[0] // 2,
                    "column": int(idx[1]) + tmpl.shape[1] // 2,
                    "col": int(idx[1]) + tmpl.shape[1] // 2}
    # 見つからない時も同じ鍵を返す(以前は {"found": False} だけで KeyError の元)。
    if best is None:
        return {"row": -1, "col": -1, "column": -1, "score": 0.0,
                "phi": 0.0, "found": False}
    best["found"] = best["score"] >= min_score
    return best


# ── 2D descriptor マッチング(Harris keypoints + patch descriptor)────────────── #
def _harris_keypoints(img, k=0.04, thresh_rel=0.002, max_pts=400):
    from scipy.ndimage import gaussian_filter, maximum_filter
    gy, gx = np.gradient(img)
    Ixx = gaussian_filter(gx * gx, 1.5); Iyy = gaussian_filter(gy * gy, 1.5)
    Ixy = gaussian_filter(gx * gy, 1.5)
    R = (Ixx * Iyy - Ixy ** 2) - k * (Ixx + Iyy) ** 2
    mx = maximum_filter(R, 3)
    peaks = (R == mx) & (R > thresh_rel * R.max())
    ys, xs = np.where(peaks)
    order = np.argsort(R[ys, xs])[::-1][:max_pts]
    return np.column_stack([ys[order], xs[order]])


def _descriptors(img, kps, patch=7):
    import native_kernels
    side, places = patch // 2 * 2 + 1, np.asarray(kps)
    # the kernel looks at the whole picture first: not worth it for a few points
    if 4 * len(places) * side * side >= img.size and img.dtype == np.float64 and places.ndim == 2 and places.shape[1] == 2 and places.dtype.kind == "i":
        done = native_kernels.try_lists("patches", [img, places], (*img.shape, patch), 1 + len(places) * side * side, bits=False)
        if done is not None and done[0]:
            kept = np.all((places >= side // 2) & (places < np.array(img.shape) - side // 2), axis=1)
            return done[1:1 + int(done[0]) * side * side].reshape(-1, side * side).copy(), places[kept]
    h = patch // 2; desc = []; valid = []
    for r, c in kps:
        if h <= r < img.shape[0] - h and h <= c < img.shape[1] - h:
            p = img[r - h:r + h + 1, c - h:c + h + 1].ravel()
            p = (p - p.mean()) / (p.std() + 1e-9)
            desc.append(p); valid.append((r, c))
    return np.asarray(desc), np.asarray(valid)


def create_uncalib_descriptor_model(template):
    """未校正 descriptor モデル(Harris keypoint + 正規化パッチ)(create_uncalib_descriptor_model)。"""
    t = np.asarray(template, float)
    kps = _harris_keypoints(t)
    desc, pts = _descriptors(t, kps)
    return {"descriptors": desc, "points": pts, "template": t}


def find_uncalib_descriptor_model(model, image, ratio=0.8):
    """descriptor モデルを画像から検出(比率テスト + RANSAC ホモグラフィ)
    (find_uncalib_descriptor_model)。"""
    img = np.asarray(image, float)
    kps = _harris_keypoints(img)
    desc2, pts2 = _descriptors(img, kps)
    d1 = model["descriptors"]; p1 = model["points"]
    if len(d1) == 0 or len(desc2) == 0:
        return {"num_matches": 0, "H": np.eye(3)}
    matches = []
    for i, d in enumerate(d1):
        dists = np.linalg.norm(desc2 - d, axis=1)
        order = np.argsort(dists)
        if len(order) >= 2 and dists[order[0]] < ratio * dists[order[1]]:
            matches.append((p1[i], pts2[order[0]]))
    if len(matches) < 4:
        return {"num_matches": len(matches), "H": np.eye(3),
                "matches": matches}
    from mosaic import proj_match_points_ransac
    src = np.array([m[0] for m in matches], float)
    dst = np.array([m[1] for m in matches], float)
    r = proj_match_points_ransac(src, dst, thresh=3.0)
    return {"num_matches": len(matches), "H": r["H"], "num_inliers": r["num_inliers"],
            "matches": matches}


def create_calib_descriptor_model(template, cam_par):
    """校正済 descriptor モデル(create_calib_descriptor_model)。"""
    m = create_uncalib_descriptor_model(template); m["cam_par"] = cam_par
    return m


def find_calib_descriptor_model(model, image, ratio=0.8):
    """校正済 descriptor モデルの検出 → 平面姿勢(find_calib_descriptor_model)。"""
    r = find_uncalib_descriptor_model(model, image, ratio)
    if "cam_par" in model and r.get("num_inliers", 0) >= 4:
        from transforms import proj_hom_mat2d_to_pose
        from calib import _K
        r["pose"] = proj_hom_mat2d_to_pose(r["H"], _K(model["cam_par"]))
    return r
