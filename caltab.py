"""校正ターゲット(caltab)生成・検出とワールド平面マップ(HALCON "Calibration" genuine, numpy).

円マーク格子の校正板を生成・シミュレート・画像から検出し、ワールド平面写像を作る。
image = 2D float64。マーク座標は (row, col)。

座標規約: ``create_caltab`` の ``points`` は **板の中心を原点**にした (y, x) [mm]
(HALCON の caltab と同じく板中心が世界原点)。``sim_caltab`` と ``find_marks_and_pose``
はこの ``points`` をそのまま world (x, y, 0) として使うので、シミュレートに渡した
``pose`` と復元される ``pose`` は同じ座標系で直接比較できる(2026-09-02 以前は
sim 側だけが中心化していて t が R·(30,30,0) だけずれていた)。
``caltab_points`` は生の格子(原点=最初のマーク)を返す低レベル関数のまま。
"""
from __future__ import annotations

import numpy as np

from arrayform import distant_origin
from calib import _finite_array, _finite_scalar


def _grid(rows, cols, op, minimum=1):
    """格子の行数・列数(``minimum`` 以上の整数)。"""
    out = []
    for name, v in (("rows", rows), ("cols", cols)):
        if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) or int(v) < minimum:
            raise ValueError("%s: %s must be an integer >= %d, got %r" % (op, name, minimum, v))
        out.append(int(v))
    return out


def _image_size(v, op, minimum=8):
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) or int(v) < minimum:
        raise ValueError("%s: image_size must be an integer >= %d, got %r" % (op, minimum, v))
    return int(v)


def caltab_points(rows=7, cols=7, spacing=1.0):
    """校正板の理想マーク座標(ワールド, mm; 原点=最初のマーク)を (y, x) で返す(caltab_points)。"""
    op = "caltab_points"
    rows, cols = _grid(rows, cols, op)
    spacing = _finite_scalar(spacing, "spacing", op, positive=True)
    r, c = np.mgrid[0:rows, 0:cols]
    x = c.ravel() * spacing; y = r.ravel() * spacing
    return np.column_stack([y, x]).astype(np.float64)


def gen_caltab(rows=7, cols=7, spacing=1.0, radius=0.3, image_size=256):
    """円マーク格子の校正板画像を生成(gen_caltab)。

    返りは ``image``(板の絵)・``centers``(絵の上のマーク中心 (row, col) [px])に加えて、
    ``create_caltab`` と同じ板の記述(``points`` = 板中心を原点にした (y, x) [mm]、``spacing``)
    を持つ —— この dict はそのまま ``sim_caltab`` / ``find_marks_and_pose`` の板として使える。
    ★2026-10-23 まで ``spacing`` は受け取るだけで返りのどこにも効いていなかった(台帳の
    探針が「効かないつまみ」として検出)。絵の配置は ``image_size`` で決まり、実寸は
    ``points`` に載る。
    """
    op = "gen_caltab"
    rows, cols = _grid(rows, cols, op, minimum=2)        # 1x1 だとマーク間隔が 0 で割り算になる
    _finite_scalar(spacing, "spacing", op, positive=True)
    radius = _finite_scalar(radius, "radius", op, positive=True)
    image_size = _image_size(image_size, op)
    img = np.zeros((image_size, image_size))
    margin = image_size * 0.1
    step = (image_size - 2 * margin) / max(rows - 1, cols - 1)
    yy, xx = np.mgrid[0:image_size, 0:image_size]
    centers = []
    for i in range(rows):
        for j in range(cols):
            cy = margin + i * step; cx = margin + j * step
            img[(yy - cy) ** 2 + (xx - cx) ** 2 <= (radius * step) ** 2] = 1.0
            centers.append([cy, cx])
    desc = create_caltab(rows, cols, spacing)
    return {"image": img, "centers": np.asarray(centers), "rows": rows, "cols": cols,
            "points": desc["points"], "spacing": desc["spacing"], "origin": desc["origin"]}


def create_caltab(rows=7, cols=7, spacing=1.0):
    """校正板の記述(理想点、板中心が原点)を作る(create_caltab)。"""
    pts = caltab_points(rows, cols, spacing)
    pts = pts - pts.mean(0)
    return {"points": pts, "rows": rows, "cols": cols, "spacing": float(spacing),
            "origin": "center"}


def _ideal_points(caltab, op="caltab"):
    """板の記述 dict(``points`` を持つ)から理想点 (N, 2) を取り出す。

    以前は ``points`` の無い入力を黙って既定の 7x7 板にすり替えていた —— 渡した板と
    違う板で姿勢が解かれ、例外なしに間違った距離が返る。いまは拒否する。
    """
    if not isinstance(caltab, dict) or "points" not in caltab:
        raise ValueError("%s: caltab must be a plate description with 'points' "
                         "(see create_caltab), got %r" % (op, type(caltab).__name__))
    return _finite_array(caltab["points"], "caltab['points']", op, cols=2)


def sim_caltab(caltab, cam_par, pose, image_size=256, mark_radius=3.0):
    """校正板を指定カメラ姿勢で投影した画像をシミュレート(sim_caltab)。

    world = (x, y, 0) with (y, x) = ``caltab["points"]`` そのまま(中心化しない)。"""
    from calib import project_3d_point
    op = "sim_caltab"
    pts = _ideal_points(caltab, op)
    image_size = _image_size(image_size, op)
    mark_radius = _finite_scalar(mark_radius, "mark_radius", op, positive=True)
    world = np.column_stack([pts[:, 1], pts[:, 0], np.zeros(len(pts))])
    px = project_3d_point(world, cam_par, pose)
    img = np.zeros((image_size, image_size)); yy, xx = np.mgrid[0:image_size, 0:image_size]
    for row, col in px:
        if 0 <= row < image_size and 0 <= col < image_size:
            img[(yy - row) ** 2 + (xx - col) ** 2 <= mark_radius ** 2] = 1.0
    return {"image": img, "marks": px}


def disp_caltab(caltab):
    """校正板画像を返す(表示用)(disp_caltab)。

    ``gen_caltab`` / ``sim_caltab`` の返り(``image`` を持つ dict)か、2-D の画像そのもの。
    画像を持たない dict や非有限の画像は ``ValueError``(以前は dict をそのまま返していた)。
    """
    op = "disp_caltab"
    img = caltab["image"] if isinstance(caltab, dict) and "image" in caltab else caltab
    if isinstance(img, dict):
        raise ValueError("%s: the plate description has no 'image' (create_caltab only describes "
                         "the points; use gen_caltab or sim_caltab to draw it)" % op)
    img = _finite_array(img, "image", op)
    if img.ndim != 2:
        raise ValueError("%s: image must be 2-D, got shape %r" % (op, img.shape))
    return img


def find_caltab(image, thresh=0.5):
    """画像から校正板の円マーク中心を検出(連結成分の重心)(find_caltab)。

    ``image > thresh`` で 2 値化した連結成分の、**画素数の** 重心(画素の明るさは使わない)。
    縁の画素が入るか入らないかで中心が動くので、雑音の無い円でも誤差が残る(半径 2 / 3 / 5 / 8 px で
    最大 0.25 / 0.29 / 0.26 / 0.12 px、rms 0.05〜0.10 px、一定の偏りは無い)。精度が要るときは、返った
    中心のまわりの窓で背景を引いた明るさの重心を取り直す(同じ画像で 0.01 px 以下)か、マークを大きく写す。
    ``find_calib_object`` / ``find_marks_and_pose`` もこの中心を使う。
    Centres are centroids of the binary components; grey values are not used."""
    from scipy import ndimage
    op = "find_caltab"
    img = _finite_array(image, "image", op)
    if img.ndim != 2:
        raise ValueError("%s: image must be 2-D, got shape %r" % (op, img.shape))
    thresh = _finite_scalar(thresh, "thresh", op)
    m = img > thresh
    lab, n = ndimage.label(m)
    if n == 0:
        return np.zeros((0, 2))
    centers = ndimage.center_of_mass(m, lab, range(1, n + 1))
    return np.asarray(centers)


def find_calib_object(image, thresh=0.5):
    """校正オブジェクト(マーク)を検出(find_calib_object)。find_caltab の別名。"""
    return {"marks": find_caltab(image, thresh)}


# ── 対応づけ(ホモグラフィ誘導)────────────────────────────────────────────── #
def _validate_plate_geometry(points, op):
    """Reject a plate whose centered points have no two-dimensional span."""
    centered = np.asarray(points, dtype=float)
    if centered.ndim != 2 or centered.shape[1] != 2:
        raise ValueError(f"{op}: plate points must have shape (N, 2)")
    centered = centered - centered.mean(axis=0)
    singular = np.linalg.svd(centered, compute_uv=False)
    if (not np.isfinite(singular).all() or singular[0] <= 0.0
            or singular[1] <= 1e-9 * singular[0]):
        raise ValueError(f"{op}: plate points are collinear - a planar homography is not determined")


def _dlt_normalized(src, dst):
    """Hartley 正規化つき DLT: dst ~ H src(両方 (x, y))。"""
    src = np.asarray(src, float); dst = np.asarray(dst, float)
    if (src.ndim != 2 or dst.ndim != 2 or src.shape[1:] != (2,)
            or dst.shape[1:] != (2,) or src.shape != dst.shape
            or len(src) < 4 or not np.isfinite(src).all()
            or not np.isfinite(dst).all()):
        raise ValueError("find_marks_and_pose: degenerate correspondences - the homography is not determined")

    def norm_T(p):
        c = p.mean(0)
        s = np.sqrt(2.0) / (np.mean(np.linalg.norm(p - c, axis=1)) + 1e-12)
        return np.array([[s, 0, -s * c[0]], [0, s, -s * c[1]], [0, 0, 1.0]])
    Ts, Td = norm_T(src), norm_T(dst)
    sh = np.column_stack([src, np.ones(len(src))]) @ Ts.T
    dh = np.column_stack([dst, np.ones(len(dst))]) @ Td.T
    A = []
    for (x, y, _), (u, v, _) in zip(sh, dh):
        A.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        A.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    A = np.asarray(A)
    try:
        _, _, Vt = np.linalg.svd(A, full_matrices=A.shape[0] < A.shape[1])
    except np.linalg.LinAlgError:
        raise ValueError("find_marks_and_pose: degenerate correspondences - the homography is not determined") from None
    Hn = Vt[-1].reshape(3, 3)
    H = np.linalg.inv(Td) @ Hn @ Ts
    scale = float(H[2, 2])
    floor = 1e-12 * float(np.linalg.norm(Hn[2]) * np.linalg.norm(Ts[:, 2]))
    if (not np.isfinite(H).all() or not np.isfinite(scale)
            or not np.isfinite(floor) or abs(scale) <= floor):
        raise ValueError("find_marks_and_pose: degenerate correspondences - the homography is not determined")
    with np.errstate(divide="ignore", invalid="ignore"):
        H = H / scale
    if not np.isfinite(H).all():
        raise ValueError("find_marks_and_pose: degenerate correspondences - the homography is not determined")
    return H


def _apply_h(H, p):
    with np.errstate(divide="ignore", invalid="ignore"):
        h = np.column_stack([p, np.ones(len(p))]) @ H.T
        result = h[:, :2] / h[:, 2:3]
    if not np.isfinite(result).all():
        raise ValueError("find_marks_and_pose: degenerate correspondences - the homography is not determined")
    return result


def _corners(p):
    """(N,2) 点集合の 4 隅(左上/右上/左下/右下 = a+b, a-b の極値)の index。"""
    s, d = p[:, 0] + p[:, 1], p[:, 0] - p[:, 1]
    return np.array([int(np.argmin(s)), int(np.argmin(d)), int(np.argmax(d)), int(np.argmax(s))])


def _assign(proj, marks, max_dist):
    """投影理想点 → 最近傍マーク(距離 < max_dist、1 対 1)。(ideal_idx, mark_idx) を返す。"""
    dmat = np.linalg.norm(proj[:, None, :] - marks[None, :, :], axis=2)
    pairs = []
    used = set()
    order = np.argsort(dmat, axis=None)
    for flat in order:
        i, j = divmod(int(flat), dmat.shape[1])
        if dmat[i, j] > max_dist:
            break
        if j in used or any(i == a for a, _ in pairs):
            continue
        pairs.append((i, j)); used.add(j)
    if not pairs:
        return np.zeros(0, int), np.zeros(0, int)
    pairs.sort()
    a = np.array(pairs)
    return a[:, 0], a[:, 1]


def _fit_grid(world_xy, marks_xy, seed):
    """格子を投影し、対応を更新する。 / Project the grid and update its correspondences."""
    H = seed
    for _ in range(3):
        proj = _apply_h(H, world_xy)
        dd = np.linalg.norm(proj[:, None] - proj[None, :], axis=2)
        np.fill_diagonal(dd, np.inf)
        pitch = float(np.median(dd.min(1)))
        ii, jj = _assign(proj, marks_xy, 0.45 * pitch)
        if len(ii) < 4:
            raise ValueError(f"find_marks_and_pose: only {len(ii)} ideal/detected correspondences "
                             "within half a pitch")
        H = _dlt_normalized(world_xy[ii], marks_xy[jj])
    return H, ii, jj


def _hull_corners(points):
    """凸包のほぼ直線の頂点を除く。 / Drop nearly straight hull vertices to get four corners."""
    from scipy.spatial import ConvexHull, QhullError

    try:
        corners = ConvexHull(points).vertices
    except QhullError:
        raise ValueError("find_marks_and_pose: could not identify 4 distinct plate corners") from None
    if len(corners) < 4:
        raise ValueError("find_marks_and_pose: could not identify 4 distinct plate corners")
    while len(corners) > 4:
        p = points[corners]
        a, b = p - np.roll(p, 1, axis=0), np.roll(p, -1, axis=0) - p
        area = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
        corners = np.delete(corners, np.argmin(area))
    return corners


def _hull_grid(world_xy, marks_xy, best):
    """隅の巡回対応を格子全体で検証する。 / Check cyclic corner seeds against the whole grid."""
    ci, cm = _hull_corners(world_xy), _hull_corners(marks_xy)
    source = world_xy[ci]

    def directions(p):
        edge = np.roll(p, -1, axis=0) - p
        return edge / np.linalg.norm(edge, axis=1)[:, None]

    src_dirs = directions(source)
    corners = [marks_xy[np.roll(cm, shift)] for shift in range(len(cm))]
    # 対称な格子なら、画像の軸に最も近い巡回を優先する。 / Prefer the closest orientation for symmetric grids.
    corners.sort(key=lambda p: -float(np.sum(src_dirs * directions(p))))
    for target in corners:
        try:
            result = _fit_grid(world_xy, marks_xy, _dlt_normalized(source, target))
        except ValueError:
            continue
        if best is None or len(result[1]) > len(best[1]):
            best = result
        if len(best[1]) == min(len(world_xy), len(marks_xy)):
            break
    if best is None:
        raise ValueError("find_marks_and_pose: could not identify 4 distinct plate corners and match the grid")
    return best


def find_marks_and_pose(image, cam_par, caltab, thresh=0.5, max_reproj_rms=3.0):
    """マーク検出 + 校正板の姿勢推定(平面ホモグラフィ → pose)(find_marks_and_pose)。

    対応づけは行優先ソートではなく **ホモグラフィ誘導**: 検出マークと理想格子の 4 隅
    (row±col の極値)から初期 H を作り、理想点を投影して最近傍マークを 1 対 1 に
    割り当て、全対応で H を再推定。極値で格子が埋まらなければ、凸包の隅を巡回して調べる。
    If image extrema do not seed the full grid, check distinct convex-hull corners against the grid.
    Symmetric grids are oriented by their sides in the image.

    fail-closed: マークが 4 個未満/対応が 4 組未満/再投影 RMS が
    ``max_reproj_rms`` [px] を超えるときは ``ValueError``(``None`` で無効化可)。
    Raises ``ValueError`` for collinear plate points or non-finite and
    otherwise undetermined homography correspondences.
    戻り値: ``marks`` (M,2) 対応づいた検出マーク(``ideal_index`` の順)、``pose`` 4x4、
    ``homography`` (x,y)→(col,row)、``reproj_rms`` [px]、``residuals`` (M,)、``n_marks``、
    ``reproj_margin``(``max_reproj_rms - reproj_rms`` [px]。拒否の線までの余裕で、小さいほど
    「かろうじて通った」。``max_reproj_rms=None`` なら ``None``)。
    world は ``caltab["points"]`` の (y, x) をそのまま (x, y, 0) とする。
    遠い板原点では局所座標で解き、姿勢と H を板座標へ戻す。
    Poses and homographies use the supplied board coordinates. The residuals and gate
    measure the returned pose, including the rounding of its translation at a distant datum.
    再投影誤差には遠い板原点へ戻す際の丸めも含む。
    """
    from calib import _K
    from transforms import proj_hom_mat2d_to_pose
    marks = find_caltab(image, thresh)
    ideal = _ideal_points(caltab, "find_marks_and_pose")
    K = _K(cam_par, "find_marks_and_pose")
    if len(marks) < 4 or len(ideal) < 4:
        raise ValueError(f"find_marks_and_pose: need >= 4 marks (detected {len(marks)}, "
                         f"ideal {len(ideal)})")
    world_xy = ideal[:, ::-1]                               # (y,x) -> (x,y)
    marks_xy = marks[:, ::-1]                               # (row,col) -> (x,y)
    origin, _ = distant_origin(world_xy)
    if origin is not None:
        world_xy = world_xy - origin
        ideal = world_xy[:, ::-1]
    ci, cm = _corners(ideal), _corners(marks)
    if (len(set(ci.tolist())) < 4 and isinstance(caltab, dict)
            and caltab.get("rows") == 1):
        raise ValueError("find_marks_and_pose: could not identify 4 distinct plate corners")
    _validate_plate_geometry(world_xy, "find_marks_and_pose")
    best = None
    first_error = None
    if len(set(ci.tolist())) == 4 and len(set(cm.tolist())) == 4:
        try:
            best = _fit_grid(world_xy, marks_xy, _dlt_normalized(world_xy[ci], marks_xy[cm]))
        except ValueError as exc:
            first_error = exc
    if best is None or len(best[1]) < min(len(world_xy), len(marks_xy)):
        try:
            best = _hull_grid(world_xy, marks_xy, best)
        except ValueError:
            if best is None:
                if first_error is not None:
                    raise first_error from None
                raise
    H, ii, jj = best
    pose = proj_hom_mat2d_to_pose(H, K)
    if pose[2, 3] < 0:                                      # 板はカメラの前にある
        pose = proj_hom_mat2d_to_pose(-H, K)
    # ホモグラフィ分解は初期値。再投影誤差を姿勢 6 自由度で非線形最小化して仕上げる。
    world3 = np.column_stack([world_xy[ii], np.zeros(len(ii))])
    pose, residuals = _refine_pose(world3, marks[jj], K, pose)
    if origin is not None:
        from fractions import Fraction

        from calib import project_3d_point

        # 大きな項の相殺を正確に計算してから、返す平行移動を一度だけ丸める。
        # Cancel the large terms exactly and round the exported translation once.
        ox, oy = map(Fraction, origin)
        shift = [Fraction(row[0]) * ox + Fraction(row[1]) * oy for row in pose[:3]]
        pose[:3, 3] = [float(Fraction(t) - s) for t, s in zip(pose[:3, 3], shift)]
        H[:, 2] -= H[:, :2] @ origin
        local_pose = pose.copy()
        local_pose[:3, 3] = [float(Fraction(t) + s) for t, s in zip(pose[:3, 3], shift)]
        if np.any(world3 @ local_pose[2, :3] + local_pose[2, 3] <= 0):
            raise ValueError("find_marks_and_pose: returned pose puts plate marks at or behind the camera "
                             "at the supplied datum; use a local plate datum")
        residuals = np.linalg.norm(project_3d_point(world3, K, local_pose) - marks[jj], axis=1)
    rms = float(np.sqrt(np.mean(residuals ** 2)))
    # ★このゲートが**捕まえないもの**: 一枚の平面ターゲットに対する内部パラメータの
    # 誤り(特に fx/fy の比)。平面 1 枚の homography は内部パラメータに 2 つしか
    # 拘束を与えない(Zhang 2000)ので、誤った fy はここで解いている姿勢 6 自由度に
    # ほとんど吸収され、残差はしきい値の下に留まりうる。
    # 実測 2026-09-05: fy を 500 → 300 と誤らせても Linux/scipy 1.18 では RMS 0.90 px
    # (正しい K なら 0.14 px)。同じ入力が Windows/旧 scipy では 6.39 px になり、
    # **最適化の収束先の違いだけで「検出できたりできなかったり」する**。
    # 内部パラメータを検証したいなら、視点を 3 枚以上取るか非平面のターゲットを使う。
    # ここが効くのは「姿勢では吸収できない」不整合(対応付けの誤り、非平面の板)。
    if max_reproj_rms is not None:
        max_reproj_rms = _finite_scalar(max_reproj_rms, "max_reproj_rms", "find_marks_and_pose",
                                        positive=True)
    if max_reproj_rms is not None and rms > max_reproj_rms:
        if origin is not None:
            raise ValueError(f"find_marks_and_pose: returned pose reprojection RMS {rms:.2f} px > "
                             f"{max_reproj_rms} px at the supplied plate datum; use a local plate datum "
                             "and check correspondence and calibration")
        raise ValueError(f"find_marks_and_pose: pose reprojection RMS {rms:.2f} px > "
                         f"{max_reproj_rms} px — correspondence or calibration is wrong")
    return {"marks": marks[jj], "ideal_index": ii, "pose": pose, "homography": H,
            "reproj_rms": rms, "residuals": residuals, "n_marks": int(len(marks)),
            "reproj_margin": None if max_reproj_rms is None else float(max_reproj_rms) - rms}


def _rotvec_to_mat(v):
    from calib import _axis_to_rot
    return _axis_to_rot(np.asarray(v, float))


def _mat_to_rotvec(R):
    from calib import _rot_to_axis
    return _rot_to_axis(np.asarray(R, float))


def _refine_pose(world3, marks_rc, K, pose0):
    """world (N,3) ↔ 画素 (row,col) の再投影誤差を (回転ベクトル, t) の 6 自由度で
    最小化(Levenberg-Marquardt, scipy)。(pose 4x4, 各点の残差ノルム) を返す。"""
    from scipy.optimize import least_squares
    from calib import project_3d_point
    p0 = np.concatenate([_mat_to_rotvec(pose0[:3, :3]), pose0[:3, 3]])

    def make_pose(p):
        T = np.eye(4); T[:3, :3] = _rotvec_to_mat(p[:3]); T[:3, 3] = p[3:]
        return T

    def resid(p):
        return (project_3d_point(world3, K, make_pose(p)) - marks_rc).ravel()
    sol = least_squares(resid, p0, method="lm", xtol=1e-12, ftol=1e-12, max_nfev=200)
    pose = make_pose(sol.x)
    r = resid(sol.x).reshape(-1, 2)
    return pose, np.linalg.norm(r, axis=1)


def gen_image_to_world_plane_map(cam_par, pose, shape, scale=1.0):
    """画像→ワールド平面(z=0)の写像テーブルを生成(gen_image_to_world_plane_map)。"""
    from calib import image_points_to_world_plane
    H, W = shape
    rr, cc = np.mgrid[0:H, 0:W]
    px = np.column_stack([rr.ravel(), cc.ravel()])
    world = image_points_to_world_plane(cam_par, pose, px, scale)
    return {"x_map": world[:, 0].reshape(H, W), "y_map": world[:, 1].reshape(H, W)}


def binocular_calibration(object_points, image_points_left, image_points_right):
    """[部分対応] 左右のカメラを Zhang で別々に校正する(binocular_calibration)。
    引数規約は ``calib.camera_calibration`` と同じ(object (x,y) / image (row,col))。

    する: 左右それぞれの ``camera_calibration`` の結果を ``{"left", "right"}`` で返す。
    しない: 2 台の相対姿勢を同時に推定しない(``"note"`` は説明の文字列で、相対姿勢の値ではない)。
    HALCON 対応の数え方では「部分対応」で、対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] Two independent Zhang calibrations; no joint relative pose.
    """
    from calib import camera_calibration
    cl = camera_calibration(object_points, image_points_left)
    cr = camera_calibration(object_points, image_points_right)
    return {"left": cl, "right": cr,
            "note": "相対姿勢は各視点の外部パラメータ差から算出(簡易)"}
