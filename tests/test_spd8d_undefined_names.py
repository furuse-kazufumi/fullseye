"""Exercise the names restored by SPD8d.

SPD8d で戻した遅延 SciPy 名を、公開 operator の実行時に解決できることを確認する。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _run_in_clean_process(code: str) -> None:
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env={**__import__("os").environ, "PYTHONPATH": str(ROOT)},
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr or result.stdout


def test_fullseye_import_keeps_scipy_ndimage_lazy():
    """The public import does not load scipy.ndimage / 公開 import は遅延を保つ。

    The first import with an empty ``FULLSEYE_CACHE_DIR`` (as the session conftest
    gives) gates the composite recipes in ``backends_r3`` by running them once,
    which loads scipy.ndimage, and caches the result. The laziness claim is about
    the warm import, so prime the cache in one process and check a second one.
    キャッシュが空の初回は backends_r3 がレシピを 1 度走らせて ndimage を読む
    (結果はキャッシュ)。遅延の主張は 2 回目以降の import についてなので、先に 1 度 import する。
    """
    _run_in_clean_process("import fullseye")
    _run_in_clean_process(
        """
import sys
import fullseye
assert 'scipy.ndimage' not in sys.modules
"""
    )


def test_spd8d_public_paths_resolve_all_restored_names():
    """Call each affected public path once / 影響を受けた公開経路を各一回呼ぶ。"""
    _run_in_clean_process(
        """
import numpy as np
import fullseye

image = np.zeros((32, 32), dtype=float)
image[8:24, 8:24] = 1.0
volume = np.zeros((16, 16, 16), dtype=float)
volume[4:12, 4:12, 4:12] = 1.0

import backends_measure1d as bm
bm.m1_measure_projection(image, 0.0, 0.5)
bm.m1_measure_pos(image, 0.0, 0.1)
bm.m1_measure_thresh(image, 0.0, 0.5)
bm.m1_measure_pairs(image, 0.0, 0.1)
bm.m1_fuzzy_measure_pos(image, 0.0, 0.1)

import backends_filters2 as filters2
inside = filters2.f2_gray_inside(image, 0.5, 0.5)
assert inside.shape == image.shape

import edges3d as e3
gmag, gvec = e3.gradient3d(volume, 1.0)
e3.canny3d(volume, 0.01, 0.02, 1.0)
e3.log_zero_crossings(volume, 1.5)
edge_mask = gmag > 0.01
e3.link_edges(edge_mask)
e3.edge_points(edge_mask)

import imagemorph as morph
points = np.array([[0, 0], [31, 0], [0, 31], [31, 31]], dtype=float)
morph.warp_piecewise_affine(image, points, points)
morph.warp_tps_image(image, points, points)

import measuring1d as m1
measure = m1.gen_measure_rectangle2(16, 16, 0.0, 12.0, 0.0, image.shape)
m1.measure_pos(image, measure)
m1.measure_pairs(image, measure)
m1.fuzzy_measure_pairing(image, measure)

import medial
ridge, edt = medial.distance_ridge(volume > 0)
medial.skeletonize_vol(volume > 0)
skel = np.zeros_like(volume, dtype=bool)
skel[:, 8, 8] = True
medial.medial_axis_points(volume > 0)
medial.topology_signature(skel)
medial.medial_match(volume > 0, volume > 0)
medial.skeleton_junctions3d(skel)
medial.skeleton_endpoints3d(skel)
medial.skeleton_prune3d(skel)
medial.skeleton_branches3d(skel)
medial.skeleton_graph3d(skel, distance=edt)

import metrology
model = metrology.create_metrology_model()
metrology.add_metrology_object_line_measure(model, 16, 8, 16, 24, n=8)
metrology.add_metrology_object_circle_measure(model, 16, 16, 8, n=8)
metrology.add_metrology_object_rectangle2_measure(model, 16, 16, 0.0, 8, 4, n=8)
metrology.add_metrology_object_ellipse_measure(model, 16, 16, 0.0, 8, 4, n=8)
metrology.add_metrology_object_generic(model, 'line', (8, 8, 24, 24), n=8)
metrology.apply_metrology_model(model, image, measure_length=4.0)
metrology.align_metrology_model(model, 1.0, 1.0)

import omni360
panorama = np.linspace(0.0, 1.0, 32 * 64).reshape(32, 64)
cube = omni360.cubemap_from_equirect(panorama, 8)
omni360.equirect_from_cubemap(cube, (8, 16))
omni360.viewport_from_equirect(panorama, size=(8, 8))
omni360.equirect_filter_gaussian(panorama, 1.0)

import recon3d
points3d = np.array([
    [0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1],
    [1, 1, 0], [1, 0, 1], [0, 1, 1], [1, 1, 1],
], dtype=float)
recon3d.poisson_lite(points3d, size=16, sigma=1.0)
recon3d.alpha_shape_boundary(points3d, 1.0)
recon3d.alpha_shape_mesh(points3d, 1.0)
recon3d.estimate_alpha(points3d)

import symmetry2d as sym
sym_model = sym.center_from_symmetric_edges(image, threshold=0.05, min_span=4.0)
axis = sym.reflection_axis(image, angle_step=10.0, offset_search=2.0)
sym.rotational_symmetry(image, max_order=4, angular_samples=180)
sym.symmetry_difference_map(image, axis)
sym.symmetry_score(image, axis)

import volprobe
prepared = volprobe.prepare_vol_probe(volume, spline_orders=(2,))
volprobe.vol_profile_line(prepared, (0, 8, 8), (15, 8, 8), n=16, order=2)
volprobe.vol_edge_probe(volume, (0, 8, 8), (15, 8, 8), threshold=0.01)
volprobe.vol_wall_thickness(volume, (0, 8, 8), (15, 8, 8), threshold=0.01)
"""
    )


def test_f2_gray_inside_without_skimage_fails_closed():
    """Missing skimage is explicit / skimage 無しは明示的に失敗する。"""
    _run_in_clean_process(
        """
import sys
import numpy as np
import lazy_optional

available = lazy_optional.module_available
lazy_optional.module_available = lambda name: False if name == 'skimage' else available(name)
sys.modules.pop('backends_filters2', None)
import backends_filters2 as filters2

image = np.zeros((32, 32), dtype=float)
image[7:25, 7:25] = 0.8
image[12:20, 12:20] = 0.1
try:
    filters2.f2_gray_inside(image, 0.5, 0.5)
except ImportError as exc:
    assert 'scikit-image' in str(exc)
else:
    raise AssertionError('f2_gray_inside accepted a missing scikit-image dependency')

skeleton = filters2.f2_gray_skeleton(image, 0.5, 0.5)
assert skeleton.shape == image.shape
"""
    )
