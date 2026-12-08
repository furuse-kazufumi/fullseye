# -*- coding: utf-8 -*-
"""「2 枚の絵がどれだけ違うか」を測る op の検査。

この族を選んだ理由が **答え合わせが外からできること**なので、テストも
「自分の実装が自分と一致する」ではなく **外部の基準・解析的な既知値**に
突き合わせる形にしてある:

* CIEDE2000 — Sharma, Wu & Dalal (2005) の公開検証表 34 組
* SSIM / PSNR — 同一画像や既知の一定差など、閉じた形で答えが出る場面
* 相互情報量 — ``I(X;X) = H(X)`` の恒等式
* CIE L*a*b* — 白色点の定義から出る値(白 → L=100)

加えて、**黙って間違う場所を「そういう結果になる」テストとして残す**
(``data_range`` の取り違えで何 dB ずれるか、NCD の下駄が何ぼか等)。
"""
from __future__ import annotations

import numpy as np
import pytest

import imgmetrics as M


# =========================================================================
# CIEDE2000 —— 外部の公開検証表との照合(この族の中心)
# =========================================================================

def test_ciede2000_matches_all_published_reference_pairs():
    """Sharma et al. (2005) の 34 組すべてと、表の桁数(小数 4 桁)で一致すること。

    実装が踏み外しやすい 3 か所(色相角の平均、275°の項、無彩色近傍)を
    狙って選ばれた対なので、ここが通れば実装の主要な分岐は押さえられている。
    """
    worst = 0.0
    for L1, a1, b1, L2, a2, b2, want in M.CIEDE2000_TEST_PAIRS:
        got = float(M.delta_e_2000((L1, a1, b1), (L2, a2, b2)))
        worst = max(worst, abs(got - want))
    assert len(M.CIEDE2000_TEST_PAIRS) == 34
    assert worst < 5e-5, f"最大誤差 {worst:.3e}(表は小数 4 桁なので 5e-5 が丸めの上限)"


def test_ciede2000_is_symmetric():
    """対 7 と 8 は同じ 2 色を入れ替えたもので、期待値も同じ 2.3669。"""
    p7, p8 = M.CIEDE2000_TEST_PAIRS[6], M.CIEDE2000_TEST_PAIRS[7]
    assert p7[6] == p8[6] == 2.3669
    assert M.delta_e_2000(p7[:3], p7[3:6]) == pytest.approx(M.delta_e_2000(p8[:3], p8[3:6]))


def test_ciede2000_is_vectorised_and_agrees_with_the_scalar_path():
    lab1 = np.array([p[:3] for p in M.CIEDE2000_TEST_PAIRS])
    lab2 = np.array([p[3:6] for p in M.CIEDE2000_TEST_PAIRS])
    want = np.array([p[6] for p in M.CIEDE2000_TEST_PAIRS])
    assert M.delta_e_2000(lab1, lab2).shape == (34,)
    assert np.allclose(M.delta_e_2000(lab1, lab2), want, atol=5e-5)


def test_ciede2000_differs_from_cie76_where_it_is_supposed_to():
    """CIE76 が知覚と合わない典型(彩度の高い青)で、両者が実際に食い違うこと。

    対 1 の実測: **CIE76 = 4.0011 / ΔE00 = 2.0425 で比は 1.959**。
    「色差」と一言で書いて別の定義を混ぜると、この比率ぶん静かにずれる。
    """
    L1, a1, b1, L2, a2, b2, want = M.CIEDE2000_TEST_PAIRS[0]
    d76 = float(M.delta_e_76((L1, a1, b1), (L2, a2, b2)))
    assert d76 == pytest.approx(4.0011, abs=1e-4)
    assert float(M.delta_e_2000((L1, a1, b1), (L2, a2, b2))) == pytest.approx(want, abs=5e-5)
    assert d76 / want == pytest.approx(1.959, abs=1e-3)


def test_kL_kC_kH_must_be_positive():
    for kw in ({"kL": 0.0}, {"kC": -1.0}, {"kH": float("nan")}):
        with pytest.raises(ValueError, match="positive finite"):
            M.delta_e_2000((50, 0, 0), (50, 1, 1), **kw)


# =========================================================================
# 色空間 —— 定義から出る既知値
# =========================================================================

def test_white_maps_to_lightness_100_and_black_to_zero():
    """D65 白色点の定義から、sRGB の白は L*=100・a*=b*=0。

    ただし **厳密には 100 にならない**(実測 100.0000038667)。公表されている
    2 つの定数が 7 桁目で食い違っているため ―― IEC 61966-2-1 の sRGB→XYZ 行列の
    Y 行の和は **1.0000001** で、D65 白色点の Y=1 より **1e-7** 大きい。
    これは丸め方の違いであって実装の誤りではない(:func:`test_the_published_
    srgb_matrix_and_white_point_disagree_in_the_seventh_digit` が出所を特定する)。
    """
    white = M.rgb_to_lab(np.array([1.0, 1.0, 1.0]))
    assert white[0] == pytest.approx(100.0, abs=1e-5)
    assert white[1] == pytest.approx(0.0, abs=1e-3)
    assert white[2] == pytest.approx(0.0, abs=1e-3)
    black = M.rgb_to_lab(np.array([0.0, 0.0, 0.0]))
    assert np.allclose(black, [0.0, 0.0, 0.0], atol=1e-12)


def test_the_published_srgb_matrix_and_white_point_disagree_in_the_seventh_digit():
    """白が L*=100 ちょうどにならない理由を、増幅率まで含めて特定しておく。

    * 行列の Y 行の和 = 1.0000001、D65 の Yn = 1 ―― 差は **1e-7**。
    * L* は Y の立方根を通るので、Y=1 の近傍では ``dL*/dY = 116/3 = 38.667``。
    * よって L* のずれは ``1e-7 * 38.667 = 3.867e-6`` と予測でき、
      **実測 3.8667e-6 と一致する**。

    どちらの定数を丸め直せば消せるが、公表値をそのまま持つ方を選んだ ――
    片方を書き換えると「どこの数字を自分で変えたか」が後から分からなくなる。
    """
    row_sums = M._M_RGB2XYZ.sum(axis=1)
    assert row_sums[1] == pytest.approx(1.0000001, abs=1e-12)
    excess_y = row_sums[1] - M.D65_WHITE[1]
    assert excess_y == pytest.approx(1e-7, abs=1e-12)

    predicted = excess_y * (116.0 / 3.0)
    measured = float(M.rgb_to_lab(np.array([1.0, 1.0, 1.0]))[0]) - 100.0
    assert measured == pytest.approx(predicted, rel=1e-3), (measured, predicted)
    assert measured == pytest.approx(3.8667e-6, abs=1e-9)


def test_lab_roundtrip_is_exact_inside_the_gamut():
    rng = np.random.default_rng(0)
    rgb = rng.random((64, 3))
    back = M.lab_to_rgb(M.rgb_to_lab(rgb))
    assert np.max(np.abs(back - rgb)) < 1e-10


def test_lab_roundtrip_is_not_exact_outside_the_gamut():
    """色域外は切り詰められる ―― 往復が一致しないことを欠陥として隠さない。"""
    out_of_gamut = np.array([[60.0, 120.0, -120.0]])
    back = M.rgb_to_lab(M.lab_to_rgb(out_of_gamut))
    assert np.max(np.abs(back - out_of_gamut)) > 10.0


def test_uint8_is_accepted_and_matches_the_float_path():
    u8 = np.array([[0, 128, 255]], dtype=np.uint8)
    assert np.allclose(M.rgb_to_lab(u8), M.rgb_to_lab(u8 / 255.0))


def test_the_transfer_function_is_not_duplicated():
    """伝達関数の実体は gfx2d に一本化されている(2 つ持つと片方だけ直る)。"""
    gfx2d = pytest.importorskip("gfx2d")
    x = np.linspace(0.0, 1.0, 257).reshape(-1, 1).repeat(3, axis=1)
    assert np.array_equal(M.srgb_to_linear(x), gfx2d.srgb_to_linear(x))


def test_rgb_inputs_must_have_three_channels():
    with pytest.raises(ValueError, match="3 channels"):
        M.rgb_to_xyz(np.zeros((4, 4)))
    with pytest.raises(ValueError, match="3 channels"):
        M.delta_e_2000(np.zeros((4, 2)), np.zeros((4, 2)))


def test_xyz_to_lab_rejects_nonfinite_xyz_and_white_point():
    with pytest.raises(M.MetricContractError, match="finite"):
        M.xyz_to_lab(np.array([[np.nan, 1.0, 1.0]]))
    with pytest.raises(M.MetricContractError, match="finite"):
        M.xyz_to_lab(np.array([[1.0, 1.0, 1.0]]), white=np.array([np.inf, 1.0, 1.0]))


# =========================================================================
# data_range —— この族で最も黙って間違う場所
# =========================================================================

def test_integer_dtypes_fix_the_range_without_being_told():
    assert M.data_range_of(np.zeros((2, 2), np.uint8)) == 255.0
    assert M.data_range_of(np.zeros((2, 2), np.uint16)) == 65535.0
    # 符号付きは dtype の取りうる幅 iinfo.max - iinfo.min(skimage の data_range と同じ)。
    # 2026-09-07〜2026-10-11 は最大値(127 / 32767)にしていて skimage と 6.02 dB ずれていた。
    assert M.data_range_of(np.zeros((2, 2), np.int8)) == 255.0
    assert M.data_range_of(np.zeros((2, 2), np.int16)) == 65535.0
    assert M.data_range_of(np.zeros((2, 2), bool)) == 1.0


def test_unit_float_is_accepted_but_anything_wider_demands_an_explicit_range():
    assert M.data_range_of(np.linspace(0, 1, 9)) == 1.0
    with pytest.raises(ValueError, match=r"48\.13 dB"):
        M.data_range_of(np.linspace(0, 255, 9))
    with pytest.raises(ValueError, match="negative values"):
        M.data_range_of(np.linspace(-1, 1, 9))


def test_mixed_dtypes_are_refused_rather_than_guessed():
    with pytest.raises(ValueError, match="mixed dtypes"):
        M.data_range_of(np.zeros(4, np.uint8), np.zeros(4, np.float64))


def test_a_wrong_data_range_shifts_psnr_by_exactly_the_documented_amount():
    """[0,1] の float を 255 だと思って測ると 20*log10(255) = 48.1308 dB ずれる。

    例外は出ず、それらしい数値が出る ―― これが :func:`data_range_of` が
    推測を拒む理由。ずれ幅が理屈どおりであることを数値で残す。
    """
    rng = np.random.default_rng(1)
    a = rng.random((32, 32))
    b = a + 0.01 * rng.standard_normal((32, 32))
    shift = M.psnr(a, b, data_range=255.0) - M.psnr(a, b, data_range=1.0)
    assert shift == pytest.approx(20.0 * np.log10(255.0), abs=1e-9)
    assert shift == pytest.approx(48.1308, abs=1e-4)


def test_data_range_must_be_positive_and_finite():
    for bad in (0.0, -1.0, float("inf"), float("nan")):
        with pytest.raises(ValueError, match="positive finite"):
            M.data_range_of(np.zeros(4), data_range=bad)


# =========================================================================
# PSNR / MSE —— 閉じた形の既知値
# =========================================================================

def test_psnr_of_a_known_constant_difference_matches_the_closed_form():
    a = np.zeros((16, 16))
    b = np.full((16, 16), 0.1)
    assert M.mse(a, b) == pytest.approx(0.01)
    assert M.rmse(a, b) == pytest.approx(0.1)
    assert M.psnr(a, b, data_range=1.0) == pytest.approx(20.0, abs=1e-12)   # 10*log10(1/0.01)


def test_identical_images_give_infinite_psnr_rather_than_a_padded_number():
    """0 除算を小さな値で黙って避けると「非常に良い一致」が有限値に化ける。"""
    a = np.linspace(0, 1, 64).reshape(8, 8)
    assert M.psnr(a, a.copy()) == float("inf")


def test_non_finite_input_is_refused():
    a = np.zeros((4, 4))
    b = a.copy()
    b[0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        M.mse(a, b)


def test_shape_mismatch_is_refused_rather_than_broadcast():
    with pytest.raises(ValueError, match="same shape"):
        M.mse(np.zeros((4, 4)), np.zeros((4, 1)))


# =========================================================================
# SSIM / MS-SSIM
# =========================================================================

def test_ssim_of_an_image_with_itself_is_one():
    rng = np.random.default_rng(2)
    a = rng.random((64, 64))
    assert M.ssim(a, a.copy()) == pytest.approx(1.0, abs=1e-12)


def _structured_image(n=96):
    """なだらかな勾配 + 矩形 + 円。**構造のある絵**。

    純粋な一様乱数に雑音を足しても SSIM はあまり落ちない(構造が最初から
    無いので「構造の類似」が壊れない)。実測では σ=0.2 の雑音でも 0.83 に
    留まる ―― SSIM は雑音の量ではなく**構造**を測る指標なので、これは
    指標の性質であってバグではない。だから雑音耐性を見る絵は構造を持たせる。
    """
    y, x = np.mgrid[0:n, 0:n] / (n - 1.0)
    img = 0.25 + 0.5 * x
    img[n // 5: n // 2, n // 5: n // 2] = 0.95
    img[(y - 0.7) ** 2 + (x - 0.7) ** 2 < 0.02] = 0.05
    return img


def test_ssim_falls_as_noise_grows():
    rng = np.random.default_rng(3)
    a = _structured_image()
    vals = [M.ssim(a, np.clip(a + s * rng.standard_normal(a.shape), 0, 1), data_range=1.0)
            for s in (0.01, 0.05, 0.2)]
    assert vals[0] > vals[1] > vals[2], vals
    assert vals[0] > 0.9 and vals[2] < 0.3, vals


def test_ssim_measures_structure_not_noise_amplitude():
    """同じ雑音でも、構造のある絵は大きく落ち、雑音そのものは落ちない。

    SSIM を「雑音の量」と読み違えると、雑音だらけの絵で高い値が出たときに
    「よく復元できた」と誤読する。その差を数値で残しておく。
    """
    rng = np.random.default_rng(31)
    noise_sigma = 0.2
    structured = _structured_image()
    pure_noise = rng.random((96, 96))
    s_struct = M.ssim(structured,
                      np.clip(structured + noise_sigma * rng.standard_normal((96, 96)), 0, 1),
                      data_range=1.0)
    s_noise = M.ssim(pure_noise,
                     np.clip(pure_noise + noise_sigma * rng.standard_normal((96, 96)), 0, 1),
                     data_range=1.0)
    assert s_noise > s_struct + 0.3, (s_noise, s_struct)


def test_ssim_agrees_with_an_independent_implementation():
    """scikit-image があるときだけ突き合わせる(外部基準での確認)。

    比較は原論文の設定に揃える ―― ガウシアン窓 σ=1.5、母分散
    (``use_sample_covariance=False``)。片方だけ標本分散にすると値が変わる。

    実測(2026-09-02、scikit-image インストール済みの環境)では
    ``0.98535447`` 対 ``0.98535447`` で **差は厳密に 0.0**(窓の切り詰め方まで
    一致している)。許容を 1e-9 にしてあるのは版差の余地だけを残すため。
    """
    ski = pytest.importorskip("skimage.metrics")
    rng = np.random.default_rng(4)
    a = rng.random((96, 96))
    b = np.clip(a + 0.05 * rng.standard_normal(a.shape), 0, 1)
    mine = M.ssim(a, b, data_range=1.0)
    theirs = ski.structural_similarity(a, b, data_range=1.0, gaussian_weights=True,
                                       sigma=1.5, use_sample_covariance=False)
    assert mine == pytest.approx(theirs, abs=1e-9), f"mine={mine!r} theirs={theirs!r}"


def test_cropping_the_border_changes_the_number_so_the_setting_must_travel():
    """縁を落とすかどうかで値が変わる ―― 図注に数値だけ写すと条件が消える。"""
    rng = np.random.default_rng(5)
    a = rng.random((32, 32))
    b = np.clip(a + 0.05 * rng.standard_normal(a.shape), 0, 1)
    cropped = M.ssim(a, b, crop_border=True)
    kept = M.ssim(a, b, crop_border=False)
    assert abs(cropped - kept) > 1e-4, f"cropped={cropped!r} kept={kept!r}"


def test_ssim_map_shows_where_the_difference_is():
    a = np.zeros((64, 64))
    a[20:44, 20:44] = 1.0
    b = a.copy()
    b[28:36, 28:36] = 0.0                      # 真ん中に穴を開ける
    smap = M.ssim_map(a, b, data_range=1.0)
    assert smap.shape == (54, 54)               # 11 窓の縁 5 px を落とした形
    cy = cx = 32 - 5
    assert smap[cy, cx] < 0.5                   # 穴のところは似ていない
    assert smap[2, 2] > 0.99                    # 触っていない隅はそのまま


def test_ssim_refuses_an_image_smaller_than_the_window():
    with pytest.raises(ValueError, match="at least win_size"):
        M.ssim(np.zeros((7, 7)), np.zeros((7, 7)))


def test_ssim_window_must_be_odd_and_at_least_three():
    for bad in (2, 10, 1):
        with pytest.raises(ValueError, match="odd integer"):
            M.ssim(np.zeros((32, 32)), np.zeros((32, 32)), win_size=bad)


def test_ssim_accepts_legacy_zero_stabilisation_constants():
    """1.2.5-compatible zero constants remain usable / zero K1 and K2 are measured."""
    a = np.random.default_rng(9).random((32, 32))
    for name in ("K1", "K2"):
        assert M.ssim(a, a, data_range=1.0, **{name: 0.0}) == pytest.approx(1.0, abs=1e-12)


def test_ssim_handles_colour_through_channel_axis():
    rng = np.random.default_rng(6)
    a = rng.random((48, 48, 3))
    assert M.ssim(a, a.copy(), channel_axis=-1) == pytest.approx(1.0, abs=1e-12)


def test_ms_ssim_of_an_image_with_itself_is_one():
    rng = np.random.default_rng(7)
    a = rng.random((256, 256))
    assert M.ms_ssim(a, a.copy()) == pytest.approx(1.0, abs=1e-9)


def test_ms_ssim_refuses_to_silently_drop_a_scale():
    """段数の違う MS-SSIM は別の指標。足りない絵は黙って縮めず例外にする。"""
    rng = np.random.default_rng(8)
    a = rng.random((64, 64))
    with pytest.raises(ValueError, match="needs every axis to be at least"):
        M.ms_ssim(a, a.copy())
    # 段数を減らすと成立する(それは呼び手の明示的な選択)
    assert M.ms_ssim(a, a.copy(), weights=(0.5, 0.5)) == pytest.approx(1.0, abs=1e-9)


def test_ms_ssim_keeps_window_contract_and_legacy_zero_constant():
    """段数の大きさの検査順を保ちつつK1=0を受ける / preserve order and legacy K1=0."""
    small = np.random.default_rng(10).random((16, 16))
    for kwargs, match in (({"win_size": 4}, "odd integer"),
                          ({"win_size": 1}, "odd integer"),
                          ({"sigma": 0.0}, "positive finite")):
        with pytest.raises(ValueError, match=match):
            M.ms_ssim(small, small, data_range=1.0, weights=(0.5, 0.5), **kwargs)
    with pytest.raises(ValueError, match="needs every axis to be at least"):
        M.ms_ssim(small, small, data_range=1.0, weights=(0.5, 0.5), K1=0.0)
    large = np.random.default_rng(10).random((64, 64))
    assert M.ms_ssim(large, large, data_range=1.0, weights=(0.5, 0.5), K1=0.0) == pytest.approx(1.0)


def test_the_published_ms_ssim_weights_do_not_sum_to_one():
    """原論文の公表値の和は **1.0001**。黙って正規化していないことを固定する。

    正規化する実装としない実装で 1e-4 の差が出る ―― 微差の出所が分からなく
    なるより、和がずれていることを表に出しておく方が良い。
    """
    assert sum(M.MS_SSIM_WEIGHTS) == 1.0001
    assert len(M.MS_SSIM_WEIGHTS) == 5


def test_ms_ssim_weights_must_be_a_normalised_distribution():
    rng = np.random.default_rng(9)
    a = rng.random((256, 256))
    for bad in ((0.5, 0.4), (-0.5, 1.5), (1.0,)):
        with pytest.raises(ValueError, match="summing to 1|1-D non-negative"):
            M.ms_ssim(a, a.copy(), weights=bad)


def test_ms_ssim_is_grayscale_only():
    with pytest.raises(ValueError, match="2-D grayscale"):
        M.ms_ssim(np.zeros((256, 256, 3)), np.zeros((256, 256, 3)))


# =========================================================================
# 情報量 —— 恒等式で答え合わせ
# =========================================================================

def test_self_information_equals_entropy_exactly():
    """I(X; X) = H(X) は定義から厳密に成り立つ ―― 同じビン割りで出す限り。"""
    rng = np.random.default_rng(10)
    a = rng.random((64, 64))
    assert M.mutual_information(a, a.copy()) == pytest.approx(M.image_entropy(a), abs=1e-12)


def test_normalised_mutual_information_is_one_for_identical_images():
    rng = np.random.default_rng(11)
    a = rng.random((64, 64))
    assert M.normalized_mutual_information(a, a.copy()) == pytest.approx(1.0, abs=1e-12)


def test_independent_noise_has_small_but_non_zero_mutual_information():
    """標本が有限なので厳密に 0 にはならない ―― 上振れ幅を数値で残す。"""
    rng = np.random.default_rng(12)
    a = rng.random((128, 128))
    b = rng.random((128, 128))
    mi = M.mutual_information(a, b, bins=64)
    assert 0.0 < mi < 0.35, f"独立な 2 枚の相互情報量 {mi:.4f} bit(64 ビン・16384 標本)"


def test_more_bins_inflate_mutual_information_on_independent_images():
    """ビンを増やすほど上振れする ―― bins を既定任せにしてはいけない理由。"""
    rng = np.random.default_rng(13)
    a = rng.random((128, 128))
    b = rng.random((128, 128))
    assert M.mutual_information(a, b, bins=16) < M.mutual_information(a, b, bins=128)


def test_joint_entropy_is_bounded_by_the_sum_of_marginals():
    rng = np.random.default_rng(14)
    a = rng.random((64, 64))
    b = np.clip(a + 0.1 * rng.standard_normal(a.shape), 0, 1)
    assert M.joint_entropy(a, b) <= M.image_entropy(a) + M.image_entropy(b) + 1e-12


def test_two_constant_images_make_the_normalising_bound_zero():
    """H(A)=H(B)=0 では比が定義できない。0 や 1 を返すのは推測なので拒否する。"""
    a = np.full((16, 16), 0.5)
    assert M.mutual_information(a, a.copy()) == pytest.approx(0.0, abs=1e-12)
    with pytest.raises(ValueError, match="undefined"):
        M.normalized_mutual_information(a, a.copy())


def test_bins_must_be_at_least_two():
    with pytest.raises(ValueError, match="bins must be"):
        M.mutual_information(np.zeros((8, 8)), np.zeros((8, 8)), bins=1)


# =========================================================================
# 圧縮距離
# =========================================================================

def test_ncd_of_an_array_with_itself_is_small_but_not_zero():
    """実際の圧縮器は理想的な複雑度ではないので下駄がある ―― 実測値を残す。"""
    rng = np.random.default_rng(15)
    a = (rng.random((64, 64)) * 255).astype(np.uint8)
    d = M.ncd(a, a.copy())
    assert 0.0 < d < 0.15, f"同一入力の NCD = {d:.4f}(lzma のヘッダぶんの下駄)"


def test_ncd_separates_related_from_unrelated_data():
    rng = np.random.default_rng(16)
    base = (rng.random((64, 64)) * 255).astype(np.uint8)
    near = base.copy()
    near[0, :] = 0
    far = (rng.random((64, 64)) * 255).astype(np.uint8)
    assert M.ncd(base, near) < M.ncd(base, far)


def test_ncd_compares_like_with_like():
    a = np.zeros((8, 8), np.uint8)
    with pytest.raises(ValueError, match="like with like"):
        M.ncd(a, np.zeros((8, 8), np.float64))
    with pytest.raises(ValueError, match="like with like"):
        M.ncd(a, np.zeros((4, 4), np.uint8))


def test_ncd_on_raw_float_would_give_the_opposite_answer_and_is_refused():
    """float のまま測ると「よく似た 2 枚」が「無関係」と出る ―― 例外なしで。

    圧縮器はバイト列の繰り返しを見るので、値がわずかに違うだけで float の
    仮数部が総取っ替えになり、共通のバイト列が消える。実測:

    * ``float64`` のまま:8 バイト語の共有 **0.02 %** → NCD **1.0959**(1 超え)
    * 256 段に量子化:NCD **0.1290**
    * 本当に無関係な 2 枚(量子化後):NCD **0.9981**

    量子化した「似ている」0.1290 と「無関係」0.9981 は明確に分かれるのに、
    float のままだと 1.0959 で後者より**さらに遠い**。逆の結論になる。
    """
    a = np.linspace(0, 1, 4096).reshape(64, 64)
    b = np.clip(a + 0.02, 0, 1)
    assert M.psnr(a, b, data_range=1.0) == pytest.approx(34.04, abs=0.05)   # よく似ている

    with pytest.raises(ValueError, match="meaningless"):
        M.ncd(a, b)

    similar = M.ncd(a, b, levels=256)
    unrelated = M.ncd(a, np.random.default_rng(0).random((64, 64)), levels=256)
    assert similar == pytest.approx(0.1290, abs=5e-3), similar
    assert unrelated == pytest.approx(0.9981, abs=5e-3), unrelated
    assert similar < unrelated


def test_levels_is_refused_on_data_that_is_already_quantised():
    with pytest.raises(ValueError, match="only applies to float"):
        M.ncd(np.zeros((8, 8), np.uint8), np.zeros((8, 8), np.uint8), levels=256)


def test_levels_must_be_a_sane_number_of_steps():
    a = np.linspace(0, 1, 256).reshape(16, 16)
    for bad in (1, 0, -8, 70000, 2.5):
        with pytest.raises(ValueError, match=r"levels must be"):
            M.ncd(a, a.copy(), levels=bad)


def test_compare_images_quantises_before_ncd_and_says_so():
    """まとめ op が float を黙って生のまま NCD に流さないこと。"""
    a = np.linspace(0, 1, 4096).reshape(64, 64)
    b = np.clip(a + 0.02, 0, 1)
    rep = M.compare_images(a, b)
    assert rep["contract"]["ncd_levels"] == 256
    assert rep["ncd"] < 0.2, rep["ncd"]        # 生の float なら 1.0959 になっていた

    u8 = (a * 255).astype(np.uint8)
    assert M.compare_images(u8, u8.copy())["contract"]["ncd_levels"] is None


def test_unknown_compressor_is_refused():
    with pytest.raises(ValueError, match="compressor must be"):
        M.compressed_size(np.zeros(8), compressor="brotli")


# =========================================================================
# まとめ op —— 数値と一緒に条件を返す
# =========================================================================

def test_compare_images_reports_the_conditions_alongside_the_numbers():
    """数値だけを図注に写して条件が消えるのを防ぐのが contract の役目。"""
    rng = np.random.default_rng(17)
    a = rng.random((64, 64))
    b = np.clip(a + 0.03 * rng.standard_normal(a.shape), 0, 1)
    rep = M.compare_images(a, b)
    for k in ("mse", "rmse", "psnr", "ssim", "mutual_information", "ncd", "contract"):
        assert k in rep
    assert rep["contract"]["data_range"] == 1.0
    assert rep["contract"]["ssim_win_size"] == 11
    assert rep["contract"]["ssim_crop_border"] is True
    assert rep["psnr"] > 20.0 and 0.0 < rep["ssim"] < 1.0


def test_compare_images_adds_colour_difference_for_rgb():
    rng = np.random.default_rng(18)
    a = rng.random((48, 48, 3))
    b = np.clip(a + 0.02 * rng.standard_normal(a.shape), 0, 1)
    rep = M.compare_images(a, b, channel_axis=-1)
    assert rep["delta_e_2000_mean"] > 0.0
    assert rep["delta_e_2000_mean"] == pytest.approx(float(np.mean(M.delta_e_map(a, b))))


def test_compare_images_survives_two_constant_images():
    """NMI が定義できない場合に落ちず、None で「測れなかった」と言うこと。"""
    a = np.full((32, 32), 0.25)
    rep = M.compare_images(a, a.copy())
    assert rep["normalized_mutual_information"] is None
    assert rep["psnr"] == float("inf")


def test_delta_e_map_needs_rgb_images():
    with pytest.raises(ValueError, match="RGB images"):
        M.delta_e_map(np.zeros((8, 8)), np.zeros((8, 8)))
    with pytest.raises(ValueError, match="same shape"):
        M.delta_e_map(np.zeros((8, 8, 3)), np.zeros((4, 4, 3)))


def test_delta_e_map_kind_is_checked():
    with pytest.raises(ValueError, match="kind must be"):
        M.delta_e_map(np.zeros((8, 8, 3)), np.zeros((8, 8, 3)), kind="1994")


# =========================================================================
# TRIZ による点検で見つかった欠陥(2026-09-02)
# =========================================================================

def test_ncd_is_symmetric_because_a_distance_must_be():
    """**乱数で試している限り気づけない**種類の欠陥。

    圧縮器は前から順に辞書を作るので ``C(xy) != C(yx)``。素朴に実装すると
    「距離」を名乗りながら引数の順で値が変わる。実測(64x64 の縦縞と横縞):

    * 対称化なし: lzma **0.571429 対 0.595238**(相対 4 %)/ zlib 0.854839 対 0.862903
    * 一様乱数どうし: 差 **0.000e+00** ―― どちらも圧縮できないので順序が効かない

    つまり乱数のテストは全部通ってしまい、構造のある実データで初めて破れる。
    """
    s = np.tile(np.arange(64, dtype=np.uint8), (64, 1))          # 縦縞
    t = np.repeat(np.arange(64, dtype=np.uint8), 64).reshape(64, 64)   # 横縞

    for comp in ("lzma", "zlib"):
        raw_ab = M.ncd(s, t, compressor=comp, symmetric=False)
        raw_ba = M.ncd(t, s, compressor=comp, symmetric=False)
        assert raw_ab != raw_ba, comp                            # 素朴版は非対称
        assert M.ncd(s, t, compressor=comp) == M.ncd(t, s, compressor=comp), comp

    assert M.ncd(s, t, compressor="lzma", symmetric=False) == pytest.approx(0.571429, abs=1e-5)
    assert M.ncd(t, s, compressor="lzma", symmetric=False) == pytest.approx(0.595238, abs=1e-5)


def test_random_data_hides_the_asymmetry():
    """乱数だと対称に見えることを、欠陥の見つけにくさとして記録しておく。"""
    rng = np.random.default_rng(0)
    a = (rng.random((64, 64)) * 255).astype(np.uint8)
    b = (rng.random((64, 64)) * 255).astype(np.uint8)
    assert M.ncd(a, b, symmetric=False) == M.ncd(b, a, symmetric=False)


def test_measure_with_reuses_the_recorded_conditions_exactly():
    """条件を持ち回れば、比べてはいけない 2 つの数値を並べられなくなる。"""
    a = np.linspace(0, 1, 4096).reshape(64, 64)
    b = np.clip(a + 0.02, 0, 1)
    first = M.compare_images(a, b)
    again = M.measure_with(first, a, b)
    assert again["psnr"] == first["psnr"]
    assert again["ssim"] == first["ssim"]
    assert again["contract"] == first["contract"]


def test_measure_with_refuses_a_pair_the_contract_does_not_fit():
    """float の契約で測った表に、整数の対を足せない(NCD が比較不能になる)。"""
    a = np.linspace(0, 1, 4096).reshape(64, 64)
    report = M.compare_images(a, np.clip(a + 0.02, 0, 1))
    u8 = (a * 255).astype(np.uint8)
    with pytest.raises(ValueError, match="would not be comparable"):
        M.measure_with(report, u8, u8.copy())


def test_measure_with_rejects_something_that_is_not_a_report():
    with pytest.raises(ValueError, match="compare_images"):
        M.measure_with({"psnr": 30.0}, np.zeros((8, 8)), np.zeros((8, 8)))


def test_metrics_table_always_carries_the_conditions():
    """数値だけの表を作れないようにするのが、この op の唯一の目的。"""
    a = np.linspace(0, 1, 1024).reshape(32, 32)
    rows = M.metrics_table(M.compare_images(a, np.clip(a + 0.05, 0, 1)))
    names = [n for n, _ in rows]
    assert "psnr" in names
    assert any(n.startswith("条件: ") for n in names)
    assert "条件: data_range" in names


# =========================================================================
# 台帳の型 —— XYZ を rgbimage と宣言すると二重変換が型検査を素通りする
# =========================================================================

def test_xyz_is_not_declared_as_rgbimage_so_the_double_conversion_chain_is_refused():
    """``rgb_to_lab(rgb_to_xyz(x))`` は例外を出さず、暗い L* を静かに返す。

    2026-09-02 まで台帳が ``rgb_to_xyz`` の出力を ``rgbimage`` と宣言していた
    ため、この連鎖が型検査を通っていた(灰色 0.3 で正解 L* = 32.53 のところ
    5.72)。宣言を直したので、rgbimage を食う op は XYZ を受け取らない。
    正解の側は**独立な式**で出す: sRGB 0.3 → 線形 ((0.3+0.055)/1.055)^2.4、
    灰色なので Y はその線形値、L* = 116 cbrt(Y) − 16。
    """
    import opsimgmetrics
    xyz_out = opsimgmetrics.OPSIMGMETRICS["rgb_to_xyz"]["out"]
    assert xyz_out != "rgbimage"
    assert xyz_out not in opsimgmetrics.OPSIMGMETRICS["rgb_to_lab"]["in"]
    assert xyz_out not in opsimgmetrics.OPSIMGMETRICS["delta_e_map"]["in"]
    # 産んだ XYZ を食える op は xyz_to_lab だけ(連鎖が切れていないこと)
    assert opsimgmetrics.OPSIMGMETRICS["xyz_to_lab"]["in"] == [xyz_out]
    assert "rgb" in opsimgmetrics.NEW_SORTS

    gray = np.full((3, 3, 3), 0.3)
    y_lin = ((0.3 + 0.055) / 1.055) ** 2.4
    expected = 116.0 * np.cbrt(y_lin) - 16.0
    assert abs(expected - 32.53) < 0.01                    # レビュアーの参照値
    good = M.rgb_to_lab(gray)[..., 0]
    assert np.allclose(good, expected, atol=1e-4)
    # 黙って間違う値は「そうなる」として固定する(型で防ぐ理由の記録)
    bad = M.rgb_to_lab(M.rgb_to_xyz(gray))[..., 0]
    assert abs(float(bad[0, 0]) - 5.72) < 0.05
    assert float(bad[0, 0]) < expected - 20.0
