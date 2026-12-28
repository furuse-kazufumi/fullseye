"""Ground-truth tests for the stereo depth building blocks.

The disparity is known by construction (the right image is the left image shifted
by a fixed number of columns), so the recovered disparity/depth can be checked
against an exact answer, not merely for plausibility."""
import numpy as np
import pytest

import stereo


@pytest.mark.parametrize("seed,shift,row", [(611, 6, 1), (612, 5, 5)])
def test_sgm_keeps_visible_border_matches_beside_missing_pixels(seed, shift, row):
    left, right = np.random.default_rng(seed).integers(0, 2048, (2, 21, 54)).astype(float) / 2048
    right[:, :-shift] = left[:, shift:]
    right[3:17, 3:5] = np.nan
    disparity = stereo.disparity_sgm(left, right, max_disp=shift + 6, paths=2)
    assert disparity[row, shift] == shift
    assert np.nanmax(disparity - np.arange(left.shape[1])) <= 0


@pytest.mark.parametrize("edge,remaining", [(5, 0.47), (8, 0.485)])
def test_subpixel_refines_inward_at_last_image_candidate(edge, remaining):
    r, c = np.indices((11, 42))
    shift = edge - remaining
    left, right = (c + r / 8) / 64, (c + r / 8 + shift) / 64
    disparity = stereo.disparity_subpixel(left, right, max_disp=edge + 5, block=3)
    assert disparity[5, edge] == pytest.approx(shift, abs=0.03)
    assert 0 < edge - disparity[5, edge] < 0.5
    assert disparity[5, edge + 4] == pytest.approx(shift, abs=1e-12)


@pytest.mark.parametrize("seed,shift", [(157, 3), (277, 7)])
def test_stereo_confidence_has_no_evidence_at_occluded_first_column(seed, shift):
    left = np.random.default_rng(seed).random((13, 42))
    right = _shift_left_by(left, shift)
    assert np.all(left[:, 0] != right[:, 0])
    confidence = stereo.disparity_confidence(left, right, max_disp=shift + 4, block=1)
    np.testing.assert_array_equal(confidence[:, 0], 0.0)
    assert np.median(confidence[:, shift + 6]) > 0.95


@pytest.mark.parametrize("paths,shift,seed", [(2, 5, 18), (4, 9, 42)])
@pytest.mark.parametrize("method", ["sgm", "census", "map", "subpixel", "confidence", "right"])
def test_disparities_check_the_correspondence_bounds_and_selected_pixel(paths, shift, seed, method):
    left = np.random.default_rng(seed).random((25, 71))
    right = _shift_left_by(left, shift)
    right[13, 31] = np.nan
    left[13, 31 + shift] = np.nanmean(right)
    kw = {"max_disp": shift + 5}
    if method == "right":
        method, kw["reference"] = "map", "right"
        left, right = right[:, ::-1].copy(), left[:, ::-1].copy()
        d = stereo.disparity_map(left, right, **kw)[:, ::-1]
    else:
        if method == "sgm":
            kw["paths"] = paths
        d = getattr(stereo, f"disparity_{method}")(left, right, **kw)
    if method == "confidence":
        print(d[13, 31 + shift], d[8, 45])
        assert d[13, 31 + shift] == 0 and d[8, 45] > 0.5
    else:
        bad = np.count_nonzero(d > np.arange(d.shape[1]))
        print(bad, d[13, 31 + shift], d[8, 45])
        assert bad == 0
        assert np.isnan(d[13, 31]) and np.isnan(d[13, 31 + shift])
        assert abs(d[8, 45] - shift) < 0.1


def _textured(h=96, w=128, seed=0):
    rng = np.random.default_rng(seed)
    # smooth random texture -> locally unique matches, still band-limited
    from scipy import ndimage
    return np.clip(ndimage.gaussian_filter(rng.random((h, w)), 1.2), 0, 1)


def _shift_left_by(img, d0):
    """right[y, x] = left[y, x + d0]  (a feature at left col c appears at right c-d0)."""
    r = np.empty_like(img)
    r[:, : img.shape[1] - d0] = img[:, d0:]
    r[:, img.shape[1] - d0 :] = img[:, -1:]
    return r


@pytest.mark.parametrize("method", ["sad", "ssd", "ncc"])
def test_disparity_recovers_known_constant_shift(method):
    d0 = 6
    left = _textured()
    right = _shift_left_by(left, d0)
    disp = stereo.disparity_map(left, right, max_disp=16, block=9, method=method)
    # check the interior (away from the left search border and image edges)
    core = disp[20:-20, 30:-10]
    assert np.median(core) == d0, f"{method}: median disparity {np.median(core)} != {d0}"
    assert (np.abs(core - d0) <= 1).mean() > 0.9, f"{method}: <90% of interior within 1px of {d0}"


def test_disparity_is_discriminative_two_planes():
    # left region shifted by 4, right region by 10 -> a disparity edge in the middle
    left = _textured(seed=1)
    H, W = left.shape
    right = np.empty_like(left)
    right[:, : W // 2] = _shift_left_by(left, 4)[:, : W // 2]
    right[:, W // 2 :] = _shift_left_by(left, 10)[:, W // 2 :]
    disp = stereo.disparity_map(left, right, max_disp=16, block=9)
    near = np.median(disp[20:-20, 30 : W // 2 - 10])
    far = np.median(disp[20:-20, W // 2 + 10 : -10])
    assert near == 4 and far == 10


def test_depth_from_disparity_is_inverse_law():
    disp = np.array([[2.0, 4.0], [8.0, 0.0]])
    z = stereo.depth_from_disparity(disp, focal=100.0, baseline=0.5)
    assert np.isclose(z[0, 0], 100.0 * 0.5 / 2.0)     # 25
    assert np.isclose(z[0, 1], 100.0 * 0.5 / 4.0)     # 12.5
    assert np.isclose(z[1, 0], 100.0 * 0.5 / 8.0)     # 6.25
    assert np.isinf(z[1, 1])                           # zero disparity -> unknown/far


def test_reproject_to_points_shape_and_finiteness():
    depth = np.full((10, 12), 5.0)
    depth[0, 0] = np.inf                               # one unmatched pixel dropped
    pts = stereo.reproject_to_points(depth, fx=50.0, fy=50.0)
    assert pts.shape == (10 * 12 - 1, 3)
    assert np.all(np.isfinite(pts))
    assert np.allclose(pts[:, 2], 5.0)                 # all at the constant plane depth


def _shift_subpixel(img, d0):
    """Fractional-disparity right image: right[y, x] = left[y, x + d0]."""
    from scipy import ndimage
    return ndimage.shift(img, (0.0, -d0), order=1, mode="nearest")


def test_subpixel_recovers_fractional_disparity():
    d0 = 5.4
    left = _textured(seed=7)
    right = _shift_subpixel(left, d0)
    sub = stereo.disparity_subpixel(left, right, max_disp=16, block=9, method="ssd")
    core = sub[20:-20, 30:-10]
    assert abs(np.median(core) - d0) < 0.3, f"subpixel median {np.median(core)} != {d0}"
    # and it beats the integer matcher's rounding error on this fractional shift
    integer = stereo.disparity_map(left, right, max_disp=16, block=9, method="ssd")
    err_sub = abs(np.median(core) - d0)
    err_int = abs(np.median(integer[20:-20, 30:-10]) - d0)
    assert err_sub <= err_int + 1e-9


def test_lr_consistency_accepts_clean_and_flags_corruption():
    d0 = 6
    left = _textured(seed=8)
    right = _shift_left_by(left, d0)
    dL = stereo.disparity_map(left, right, max_disp=16, block=9, reference="left")
    dR = stereo.disparity_map(left, right, max_disp=16, block=9, reference="right")
    ok = stereo.lr_consistency(dL, dR, max_diff=1.0)
    assert ok[20:-20, 30:-10].mean() > 0.9            # clean interior is consistent
    # corrupt a block of the right map -> those left pixels become inconsistent
    dR_bad = dR.copy()
    dR_bad[40:60, 40:60] = 0.0
    ok_bad = stereo.lr_consistency(dL, dR_bad, max_diff=1.0)
    assert ok_bad[45:55, 50:60].mean() < 0.5


def test_lr_consistency_rejects_no_overlap_margin():
    # left columns whose match falls at x - dL < 0 have no right correspondence and
    # must be marked untrustworthy, not clamped to column 0 and fabricated as valid
    ok = stereo.lr_consistency(np.full((1, 10), 6.0), np.full((1, 10), 6.0), max_diff=1.0)
    assert not ok[0, :6].any()          # columns 0..5 map to right cols -6..-1 -> invalid
    assert ok[0, 6:].all()              # columns 6..9 have real matches at cols 0..3


# --- census / SGM / post-processing ----------------------------------------- #
def test_census_is_illumination_invariant():
    img = _textured(seed=11)
    a = stereo.census_transform(img, window=5)
    b = stereo.census_transform(2.0 * img + 0.3, window=5)   # monotonic gain+offset
    assert np.array_equal(a, b)                              # ordering preserved -> same code


def test_census_disparity_robust_to_gain():
    d0 = 6
    left = _textured(seed=12)
    right = _shift_left_by(1.7 * left + 0.15, d0)            # brightened + shifted
    disp = stereo.disparity_census(left, right, max_disp=16, window=5)
    core = disp[20:-20, 30:-10]
    assert np.median(core) == d0
    assert (np.abs(core - d0) <= 1).mean() > 0.9


def test_sgm_recovers_shift_and_is_smoother():
    d0 = 7
    rng = np.random.default_rng(13)
    left = _textured(seed=13)
    right = _shift_left_by(left, d0) + rng.normal(0, 0.05, left.shape)   # noisy right
    wta = stereo.disparity_census(left, right, max_disp=16, window=5)
    sgm = stereo.disparity_sgm(left, right, max_disp=16, window=5, paths=4)
    assert np.median(sgm[20:-20, 30:-10]) == d0
    wta[~np.isfinite(sgm)] = np.nan

    def tv(a):
        return np.nanmean(np.abs(np.diff(a, axis=0))) + np.nanmean(np.abs(np.diff(a, axis=1)))

    assert tv(sgm) < tv(wta)                                 # smoothness prior -> fewer specks


def test_speckle_filter_removes_small_blob():
    disp = np.full((60, 60), 6.0)
    disp[10:13, 10:13] = 0.0                                 # 9-px speckle, differs by 6
    clean, valid = stereo.speckle_filter(disp, max_diff=1.0, min_size=50)
    assert np.isnan(clean[10:13, 10:13]).all()               # small region invalidated
    assert valid[10:13, 10:13].sum() == 0
    assert np.isfinite(clean[30:, 30:]).all()                # large region kept


def test_fill_disparity_background_bias():
    disp = np.array([[5.0, 5.0, np.nan, np.nan, 3.0, 3.0],
                     [4.0, np.nan, np.nan, np.nan, np.nan, 4.0]])
    filled = stereo.fill_disparity(disp)
    assert filled[0, 2] == 3.0 and filled[0, 3] == 3.0       # min(left 5, right 3) = 3
    assert np.allclose(filled[1], 4.0)                        # both neighbours 4
    assert filled[0, 0] == 5.0                                # valid pixels untouched


def test_fill_disparity_keeps_measured_zero():
    # a legitimately-measured 0 disparity (far background) must NOT be treated as a
    # hole and overwritten; only NaN is a hole under the default mask.
    disp = np.array([[0.0, 5.0, np.nan, 5.0]])
    filled = stereo.fill_disparity(disp)
    assert filled[0, 0] == 0.0                          # measured zero preserved
    assert filled[0, 2] == 5.0                          # the NaN hole is filled


def test_confidence_high_on_texture_low_on_flat():
    d0 = 5
    left = _textured(seed=14)
    left[:, :40] = 0.5                                        # left block: flat / ambiguous
    right = _shift_left_by(left, d0)
    conf = stereo.disparity_confidence(left, right, max_disp=16, block=9, method="ssd")
    flat = conf[20:-20, 10:30].mean()
    textured = conf[20:-20, 60:-10].mean()
    assert textured > flat + 0.2                             # texture is more trustworthy


def test_depth_from_disparity_honours_the_principal_point_offset():
    """★doffs は「効かせても効かせなくても近い」ではない —— 形が反り返る。

    2026-09-08、実写(Middlebury 2014 motorcycle)を通して見つけた穴。
    ``depth_from_disparity`` は ``Z = f*B/d`` しか持っておらず、実写の
    rectified データが必ず配る主点オフセット ``doffs = cx_right - cx_left``
    を受け取れなかった。無視すると**距離が視差ごとに違う倍率でずれる**ので、
    後から 1 つの係数を掛けても直らない。ここではその 2 つを固定する:

    * ``doffs`` を渡した結果は閉形式 ``f*B/(d+doffs)`` と厳密一致
    * ``doffs`` を落とした結果は**単一のスケールでは真値に戻らない**
      (最良の係数を当てはめても残差が残る = 単なる拡大縮小ではない)
    """
    focal, baseline, doffs = 994.978, 193.001, 31.086     # 実写の校正値
    disp = np.array([[7.33, 20.0, 42.55, 59.91]])

    z_fix = stereo.depth_from_disparity(disp, focal=focal, baseline=baseline,
                                        doffs=doffs)
    z_ref = focal * baseline / (disp + doffs)
    assert np.allclose(z_fix, z_ref, rtol=0, atol=0)

    # 既定は従来どおり(後方互換)
    z_no = stereo.depth_from_disparity(disp, focal=focal, baseline=baseline)
    assert np.allclose(z_no, focal * baseline / disp)

    # 単一のスケールでは直らない: 最良の係数を当てても残差が残る
    a, b = z_no.ravel(), z_ref.ravel()
    scale = float((a * b).sum() / (a * a).sum())
    resid = np.abs(scale * a - b)
    span = float(b.max() - b.min())
    assert resid.max() > 0.1 * span, (scale, resid, span)
    # しかも符号が入れ替わる(遠い側は押し出され、近い側は引き込まれる)
    signed = scale * a - b
    assert signed[0] > 0.0 > signed[-1], signed


def test_census_window_is_capped_by_the_64_bit_packing():
    """census の窓が 7 で頭打ちなのは**実装の天井**で、黙って劣化はしない。

    実写では 3/5/7 と窓を広げるほど良くなり続ける(75.27 / 48.62 / 35.44 %
    bad2、``examples/poc_real_stereo_depth.py``)。9x9 は 80 近傍で 64 bit に
    入らないので **ValueError で断る** —— 勝手に切り詰めて静かに悪い答えを
    返さないこと、をここで固定する。
    """
    left = _textured(seed=3)
    right = _shift_left_by(left, 4)
    stereo.disparity_census(left, right, max_disp=8, window=7)   # 通る
    with pytest.raises(ValueError, match="64 bits"):
        stereo.disparity_census(left, right, max_disp=8, window=9)
