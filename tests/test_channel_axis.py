# -*- coding: utf-8 -*-
"""カラー画像を「3 本目の空間軸」として扱う op を見える状態に保つ門。

`api._NDIM_OK["image"] = (2, 3)` は 3-D をわざと通しています。ところが中の
実装は `ndimage.*` を素通しするので、`(H, W, 3)` は**高さ 3 の体積**として
扱われ、近傍演算が色を跨ぎます。

## どう数えたか(探針を 1 度作り直している)

最初の探針は「R にだけエッジを置き、出力の G が 0 でなければ漏れ」でした。
**これは誤り**です —— `invert` は 0 を 1 に写すので、漏れが無くても G の出力は
1.0 になります。点ごとの op と近傍演算を区別できていませんでした。

作り直した探針は**因果の形**です:

* R と G は**両方の入力で 0 と 1 を含む**よう固定する(正規化は配列全体の
  最大で割るので、min/max が動くと漏れが無くても R が動いてしまう)。
* **B の中身だけ**を `(0,1)` の内側で 2 通りに変える。
* それで **R の出力が動いたら**、色を跨いでいる。

2026-09-06 の全数計測(882 op のうち RGB の形のまま返る 472 op):

    跨がない 372 / **跨いだ 100** / 形が変わる 370 / 例外 43

跨いだ 100 の宣言入力型は image 78 / region 11 / volume 4 / color 3 /
rgbimage 2 / video 2。**volume・color・rgbimage・video は 3-D を受けるのが
仕様なので正しい**。image と region の **89 本が不具合**とされました。

## その探針の漏れ(1.3.3 で 122 本を足して 211 本)

B を変えて R を見る形では、間に G が挟まります。幅 3 のカーネルは隣の色までしか
届かないので、`sobel_amp` などの漏れは R に出ませんでした。入力も 1 種類で、
連結成分・再構成・立体の op を落とし、「形が変わる 370」は見ていませんでした。

いまの探針(`_crosses_channels`)は次の形です:

* 色を 1 本ずつ変えて、**残りの 2 本**を見る。
* 変える色は画素を**並べ替えるだけ**。min/max・平均・ヒストグラムは動かない。
  変えない領域に 0/1 の段差と市松を置き、最大の勾配も固定する。だから、配列全体の
  正規化やしきい値だけで色がつながる op は掛からない。
* 出力が (H,W,C) でない op は、灰色の平均を渡した結果と同じか、全部の値を混ぜて
  並べ替えても変わらない(=統計)なら色を空間軸として読んでいない。
* RGB と RGBA の両方で測る(`sk_blur_effect` は RGB では例外、RGBA でだけ答えを返す)。

**この掃引では見えない一覧の op が 3 本ある**: `sk_clear_border`(二値の絵とつまみの
組合せが要る)、`sk_slic`(つまみ 0.1 / 0.9 で出る)、`macro_binarize`(カラーでは例外)。
一覧から外れても `test_no_unlisted_operator_crosses_the_colour_channels` は気づかない。

## いまの扱い(既定の数値は 1 つも変えていない)

★ **カラー画像に対して正しい呼び方が現時点で存在しません**。まとめて渡すと
色が混ざり、チャネルごとに 3 回呼ぶと自己正規化する op が各チャネルを自分の
最大で割って**チャネル間の比を壊します**(灰色エッジ法の角度誤差が自前
Sobel 1.03 度 → 画像ごと 4.17 度 → ch ごと 27.86 度、ゼロ点 29.14 度)。

既定は数値を変えず、`FullseyeFallbackWarning` を op ごとに 1 回だけ出す(89 本は
劣化台帳にも記録する)。`extra_checks="on"` では入口で拒否する。`on_error="raise"` は 1.2.0 からの
89 本だけを拒否し、1.3.3 で足した 122 本(`_CHANNEL_WARN_ONLY_OPS`)は警告だけで
1.3.2 と同じ数値を返す。2.0 では既定も拒否へ切り替える予定。選択肢と測定値は
`docs/KNOWN_ISSUES.md` §34。
"""
from __future__ import annotations

import numpy as np
import pytest
import warnings

import api
import fullseye as fs
import ops
from conftest import requires_full_registry


def _color(bmid=0.40):
    """R と G は 0 と 1 を含み、B だけが内側で変わる検査画像。"""
    h = w = 16
    r = np.zeros((h, w)); r[:, w // 2:] = 1.0
    g = np.zeros((h, w)); g[:h // 2, :] = 1.0
    b = np.full((h, w), 0.40)
    if bmid != 0.40:
        b[4:12, 4:12] = bmid
    return np.dstack([r, g, b])


#: 台帳から少数を抜いて速く回す。全数の掃引は重い(882 op x 2 回)ので
#: `KNOWN_ISSUES` の数字を更新するときだけ手で回す。
_LEAKY_SAMPLE = ["gauss_filter", "mean_image", "median", "max_filter",
                 "std_filter", "dog", "sk_frangi", "bothat",
                 "sobel_amp", "laplace", "scale_select_std", "xdog"]
_CLEAN_SAMPLE = ["threshold", "sqrt_image", "abs_image", "gamma"]

#: 探針に掛かるが一覧に入れない op と、その理由。ここに足すときは理由を実測で書くこと。
_CROSSING_ON_PURPOSE = {
    # 配列全体の統計だけで色がつながる(近傍は色を跨がない)
    "sk_tv_bregman": "反復の停止判定が 3 色の合計誤差。反復回数を固定すると色はつながらない",
    "xsp_detrend_flatten": "最大値での正規化。残りの色の変化は 1 つの一次式で説明できる",
    "xsp_hilbert_env": "最大値での正規化。残りの色の変化は 1 つの一次式で説明できる",
    "cv_laplacian": "最大値での正規化。残りの色の変化は 1 つの一次式で説明できる",
    "cv_blackhat": "最大値での正規化。残りの色の変化は 1 つの一次式で説明できる",
    "hx_cooc_feature": "共起行列を色ごとの画素対から数えて合算する。対は色を跨がない",
    # 色を色として扱う
    "img_to_rgb": "色は灰色の平均に落としてから着色する",
    "sk_adapthist": "skimage が HSV に直して V だけを処理する(同じ手順の結果と一致)",
    "cv_nlmeans": "OpenCV が 3 色の距離で重みを決め、色ごとに平均する",
    "cv_canny": "OpenCV のカラー入力の処理(出力は 1 枚)",
    "cv_hough_lines": "cv_canny と同じ OpenCV のカラー入力の処理",
    "xcv2_fast_count": "OpenCV がカラーを灰色に直してから数える",
    "xcv3_agast_count": "OpenCV がカラーを灰色に直してから数える",
    "xcv3_brisk_count": "OpenCV がカラーを灰色に直してから数える",
    "xcv3_sift_count": "OpenCV がカラーを灰色に直してから数える",
    "xsk3_is_low_contrast": "skimage がカラーを灰色に直してから判定する",
    "img_to_monogenic": "灰色の平均から四元数の画像 (H,W,4) を作る。RGBA と形が同じだけ",
    # 既定のつまみでは色ごとに正しい
    "mirror_image": "a >= 0.67 のときだけ転置で色軸が動く。左右・上下の反転は色ごとに正しい",
    "mirror_region": "a >= 0.67 のときだけ転置で色軸が動く。左右・上下の反転は色ごとに正しい",
}

_PROBE_SIZE = 36
_PROBE_KNOBS = ((0.5, 0.5), (0.0, 0.0), (1.0, 1.0))


def _probe_image(kind):
    """上 12 行は全色共通の段差と市松(最大の勾配を固定)、下が色ごとに違う絵。"""
    n = _PROBE_SIZE
    rng = np.random.default_rng(7)
    channels = []
    for c in range(3):
        if kind == "noise":
            y = 0.2 + 0.6 * rng.random((n, n))
        elif kind == "smooth":
            yy, xx = np.mgrid[:n, :n]
            y = 0.5 + 0.28 * np.sin(xx / (3 + c) + c) * np.cos(yy / (4 - c * 0.5))
        elif kind == "binary":
            y = (rng.random((n, n)) > 0.6).astype(float)
        else:                                            # 灰色 / 二値の四角
            y = np.full((n, n), 0.15 if kind == "blobsgray" else 0.0)
            for _ in range(5):
                p, q = rng.integers(13, 30, 2)
                y[p:p + 5, q:q + 5] = 0.35 + 0.6 * rng.random() if kind == "blobsgray" else 1.0
        y[:12] = 0.0
        y[:12, :12] = 1.0
        y[3:9, 3:9] = 0.0
        y[2:5, 20:23] = 1.0
        y[8, 28] = 1.0
        y[:12, 32:] = np.indices((12, 4)).sum(0) % 2
        channels.append(y)
    return np.stack(channels, -1)


def _rearranged(rgb, channel, shuffle):
    """1 色の内側の画素を並べ替える。値の集合は変わらない。"""
    out = rgb.copy()
    patch = rgb[15:31, 8:26, channel]
    out[15:31, 8:26, channel] = (
        np.random.default_rng(1).permutation(patch.ravel()).reshape(patch.shape)
        if shuffle else patch[::-1, ::-1])
    return out


def _agree(x, y):
    if isinstance(x, dict) or isinstance(y, dict):
        return (isinstance(x, dict) and isinstance(y, dict) and x.keys() == y.keys()
                and all(_agree(x[k], y[k]) for k in x))
    if isinstance(x, (list, tuple)):
        return (isinstance(y, (list, tuple)) and len(x) == len(y)
                and all(_agree(p, q) for p, q in zip(x, y)))
    x, y = np.asarray(x), np.asarray(y)
    if x.shape != y.shape:
        return False
    if x.dtype.kind not in "fbiuc":
        return bool(np.all(x == y))
    return bool(np.allclose(x, y, rtol=1e-9, atol=1e-9, equal_nan=True))


def _with_alpha(rgb):
    """4 本目も中身のある (H,W,4)。赤の上下反転を使い、上の固定領域は色と同じにする。"""
    alpha = rgb[..., 0].copy()
    alpha[12:] = alpha[12:][::-1]
    return np.concatenate([rgb, alpha[..., None]], -1)


def _crosses_channels(name, kinds=("noise", "smooth", "blobsgray", "binary", "blobs")):
    """色軸が空間軸として読まれた最初の証拠を文で返す。無ければ ``None``。

    カラーを受けずに例外になる呼び出しは数えない(既定の方針が別に記録する)。
    入口の拒否は外して測る —— 外さないと、一覧にある op が「例外 = 漏れなし」に見える。
    """
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(api, "_CHANNEL_UNSAFE_OPS", frozenset())
        return _first_crossing(name, kinds)


def _first_crossing(name, kinds):
    def run(x, a, b):
        np.random.seed(0)
        return fs.apply(x.copy(), name, a, b, on_error="raise")

    for kind, alpha in ((k, w) for w in (False, True) for k in kinds):
        rgb = _with_alpha(_probe_image(kind)) if alpha else _probe_image(kind)
        kind = kind + ("/RGBA" if alpha else "/RGB")
        for a, b in _PROBE_KNOBS:
            try:
                base = run(rgb, a, b)
                if not _agree(base, run(rgb, a, b)):
                    continue                             # 乱数の op は比べられない
                if isinstance(base, np.ndarray) and base.shape == rgb.shape:
                    for c in range(rgb.shape[-1]):
                        rest = [i for i in range(rgb.shape[-1]) if i != c]
                        for shuffle in (True, False):
                            other = run(_rearranged(rgb, c, shuffle), a, b)
                            if not _agree(base[..., rest], other[..., rest]):
                                return "%s a=%g b=%g: channel %d moved the others" % (kind, a, b, c)
                    continue
                if any(_agree(base, run(g, a, b)) for g in (rgb.mean(-1), rgb[..., :3].mean(-1))):
                    continue
                order = np.random.default_rng(0).permutation(rgb.size)
                if not _agree(base, run(rgb.ravel()[order].reshape(rgb.shape), a, b)):
                    return "%s a=%g b=%g: output %s is neither gray nor a statistic" % (
                        kind, a, b, np.shape(base) if isinstance(base, np.ndarray) else type(base).__name__)
            except Exception:                            # noqa: BLE001 - see the docstring
                continue
    return None


def _unlisted_crossing(listed):
    """``listed`` にも理由つきの表にも無いのに、色を跨ぐ image / region op。"""
    found = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for op in api._ops.REGISTRY:
            if (op.in_sort in ("image", "region") and op.name not in listed
                    and op.name not in _CROSSING_ON_PURPOSE):
                why = _crosses_channels(op.name)
                if why:
                    found[op.name] = why
    return found


_COLOR_NAMES = tuple(sorted(
    op.name for op in api._ops.REGISTRY
    if op.in_sort == "color" and op.name != "count_channels"
))
_COLOR_ALL_NAMES = _COLOR_NAMES + ("count_channels",)


def _same_result(actual, expected):
    """Compare the array/scalar/contour values returned by color operators."""
    if isinstance(actual, dict) or isinstance(expected, dict):
        assert actual.keys() == expected.keys()
        for key in actual:
            _same_result(actual[key], expected[key])
        return
    if isinstance(actual, (list, tuple)) or isinstance(expected, (list, tuple)):
        assert len(actual) == len(expected)
        for a, e in zip(actual, expected):
            _same_result(a, e)
        return
    assert np.array_equal(np.asarray(actual), np.asarray(expected))


@pytest.mark.parametrize("name", _LEAKY_SAMPLE)
def test_channel_unsafe_ops_are_listed(name):
    """漏れると分かっている op が台帳に載っていること。"""
    assert name in api._CHANNEL_UNSAFE_OPS, (
        "%s は色を跨ぐのに _CHANNEL_UNSAFE_OPS に無い" % name)


@pytest.mark.parametrize("name", [n for n in _LEAKY_SAMPLE if n not in api._CHANNEL_WARN_ONLY_OPS])
def test_raise_policy_refuses_a_colour_image(name):
    """1.2.0 からの 89 本は ``on_error="raise"`` で拒否すること(fail-closed 側の出口)。"""
    with pytest.raises(ValueError, match="cross colour channels"):
        fs.apply(_color(), name, on_error="raise")


@pytest.mark.parametrize("name", _LEAKY_SAMPLE)
def test_default_policy_still_returns_and_records(name):
    """既定では従来どおり動く。89 本は台帳に残り、122 本は劣化ではないので残らない。"""
    fs.clear_fallbacks()
    out = np.asarray(fs.apply(_color(), name))
    assert out.shape[:2] == (16, 16), out.shape
    assert (name in fs.fallback_counts()) == (name not in api._CHANNEL_WARN_ONLY_OPS)


def test_default_rgb_warning_is_once_and_keeps_the_historical_numbers():
    """§34: 既定は 1 回だけ警告し、計算結果そのものは動かさない。"""
    rgb = _color()
    expected = np.asarray(ops.RT["gauss_filter"](rgb, 0.5, 0.5))
    fs.clear_fallbacks(reset_warnings=True)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        got = np.asarray(fs.apply(rgb, "gauss_filter"))
        again = np.asarray(fs.apply(rgb, "gauss_filter"))
    notices = [w for w in caught if issubclass(w.category, fs.FullseyeFallbackWarning)]
    assert len(notices) == 1
    text = str(notices[0].message)
    assert "gauss_filter" in text
    assert "Process each channel separately" in text
    assert "convert the image to grayscale" in text
    assert np.array_equal(got, expected)
    assert np.array_equal(again, expected)
    assert fs.fallback_counts()["gauss_filter"] == 2


def test_extra_checks_refuses_a_colour_image_even_under_default_policy():
    """§34 の opt-in は、既定の fail-soft 方針より優先して拒否する。"""
    with fs.system(extra_checks="on"):
        with pytest.raises(ValueError, match="cross colour channels"):
            fs.apply(_color(), "gauss_filter")


def test_color_registry_has_eleven_typed_channel_ops_and_one_generic_counter():
    """The color boundary covers the eleven typed consumers; count_channels stays generic."""
    assert len(_COLOR_NAMES) == 11
    assert "count_channels" in _COLOR_ALL_NAMES


@pytest.mark.parametrize("shape", [(16, 16, 2), (16, 16, 5), (6, 7, 31),
                                    (3, 16, 16), (8, 8, 8)])
@pytest.mark.parametrize("name", _COLOR_NAMES)
def test_typed_color_ops_reject_ambiguous_channel_shapes_in_strict_mode(name, shape):
    """Strict input rejection is shared by every typed color consumer."""
    with pytest.raises(ValueError, match=r"last axis.*%d" % shape[-1]):
        fs.apply(np.zeros(shape), name, on_error="raise")


@pytest.mark.parametrize("shape", [(16, 16, 2), (16, 16, 5)])
def test_count_channels_keeps_arbitrary_channel_counts_in_strict_mode(shape):
    assert fs.apply(np.zeros(shape), "count_channels", on_error="raise") == shape[-1]


@pytest.mark.parametrize("shape", [(16, 16, 3), (16, 16, 1), (16, 16, 4),
                                    (3, 7, 3), (4, 5, 3), (1, 1, 3),
                                    (480, 640, 3)])
@pytest.mark.parametrize("name", _COLOR_ALL_NAMES)
def test_color_ops_preserve_recorded_outputs_for_valid_channel_layouts(name, shape):
    """1.2.2 outputs remain the ground truth for default and strict calls."""
    x = np.random.default_rng(1206).random(shape)
    expected = ops.RT[name](x, 0.5, 0.5)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        actual = fs.apply(x, name)
        strict = fs.apply(x, name, on_error="raise")
    _same_result(actual, expected)
    _same_result(strict, expected)


def test_color_uint8_enters_through_the_apply_dtype_contract():
    x = (np.random.default_rng(1206).random((16, 16, 3)) * 255).astype(np.uint8)
    expected = ops.RT["linear_trans_color"](x.astype(np.float64) / 255.0, 0.5, 0.5)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        actual = fs.apply(x, "linear_trans_color")
    assert np.array_equal(actual, expected)


def test_color_outputs_chain_through_run_pipeline():
    """The image-to-color bridge and four color-to-color stages share the guard."""
    gray = np.random.default_rng(1206).random((16, 16))
    out = fs.run_pipeline(gray, ["cfa_to_rgb", "trans_from_rgb", "trans_to_rgb",
                                 "linear_trans_color", "principal_comp"],
                          on_error="raise")
    assert out.shape == (16, 16, 3)


@pytest.mark.parametrize("name", _LEAKY_SAMPLE + _CLEAN_SAMPLE)
def test_two_dimensional_input_is_never_refused(name):
    """2-D は ``raise`` でも通ること —— 門が本業を邪魔していないこと。"""
    gray = np.zeros((16, 16)); gray[:, 8:] = 1.0
    out = fs.apply(gray, name, on_error="raise")
    assert isinstance(out, np.ndarray)
    assert out.shape == gray.shape


@pytest.mark.parametrize("name", _CLEAN_SAMPLE)
def test_clean_ops_are_not_listed(name):
    """色を跨がない op を巻き込んでいないこと。"""
    assert name not in api._CHANNEL_UNSAFE_OPS
    fs.apply(_color(), name, on_error="raise")


def test_the_listed_sample_really_leaks():
    """台帳が実測に基づいていること —— サンプルで**実際に漏れる**ことを確かめる。

    台帳は全数計測(2026-09-06 と 1.3.3)の写しなので、写し間違いや実装の変化で
    実態とずれうる。少数でよいので毎回**測り直して**突き合わせる。
    """
    a, b = _color(0.40), _color(0.60)
    for name in _LEAKY_SAMPLE:
        oa = np.asarray(fs.apply(a, name), np.float64)
        ob = np.asarray(fs.apply(b, name), np.float64)
        # 隣の G を見る。幅 3 のカーネルの漏れは R まで届かない。
        d = float(np.nanmax(np.abs(np.nan_to_num(oa[..., :2] - ob[..., :2]))))
        assert d > 1e-9, (
            "%s: B の中身だけを変えたのに R も G も動かない = 漏れていない。"
            "台帳から外すこと。" % name)


def test_the_clean_sample_really_does_not_leak():
    """逆側も測る —— 台帳に無い op が本当に漏れていないこと。"""
    a, b = _color(0.40), _color(0.60)
    for name in _CLEAN_SAMPLE:
        oa = np.asarray(fs.apply(a, name), np.float64)
        ob = np.asarray(fs.apply(b, name), np.float64)
        d = float(np.nanmax(np.abs(np.nan_to_num(oa[..., :2] - ob[..., :2]))))
        assert d <= 1e-9, "%s: 漏れている。台帳に足すこと(実測 %.4g)" % (name, d)


def test_no_unlisted_operator_crosses_the_colour_channels():
    """全 op を測る。一覧にも理由つきの表にも無い op が色を跨いだら落ちる。"""
    found = _unlisted_crossing(api._CHANNEL_UNSAFE_OPS)
    assert not found, (
        "色を跨ぐのに一覧に無い。api._CHANNEL_WARN_ONLY_OPS に足すか、"
        "_CROSSING_ON_PURPOSE に理由を書くこと: %s" % found)


@pytest.mark.parametrize("name", ["sobel_amp", "gerode", "fill_holes", "r2_union1", "reg_close",
                                  "xsk_blob_log"])
def test_the_probe_sees_what_the_first_one_missed(name):
    """門の検算: 1.3.2 の一覧に無かった op が、いまの探針では見えること。"""
    if api.find_op(name) is None:
        pytest.skip("%s needs an optional backend" % name)
    assert _crosses_channels(name)


def test_the_two_groups_of_the_list():
    """89 本は raise で拒否、123 本(1.3.3 の 122 本と 1.3.4 の macro_edge)と xsk3_peak_local_max は 1.3.x では警告だけ。"""
    old = api._CHANNEL_UNSAFE_IMAGE_OPS | api._CHANNEL_UNSAFE_REGION_OPS
    assert (len(old), len(api._CHANNEL_WARN_ONLY_OPS)) == (89, 124)
    assert not old & api._CHANNEL_WARN_ONLY_OPS
    assert api._CHANNEL_REFUSED_BY_RAISE == old


@pytest.mark.parametrize("channels", [3, 4])
@pytest.mark.parametrize("name", sorted(api._CHANNEL_WARN_ONLY_OPS))
def test_later_ops_only_warn_under_raise(name, channels, monkeypatch):
    """122 本: raise でも一覧に無いときと同じ結果、警告は 1 回、拒否は extra_checks だけ。"""
    if api.find_op(name) is None:
        pytest.skip("%s needs an optional backend" % name)
    x = _probe_image("blobsgray")
    x = np.concatenate([x, x[..., :1]], -1)[..., :channels]

    def run():
        np.random.seed(0)
        try:
            return fs.apply(x.copy(), name, on_error="raise")
        except Exception as e:                           # noqa: BLE001 - compared below
            return "%s: %s" % (type(e).__name__, e)

    with monkeypatch.context() as mp, warnings.catch_warnings():
        warnings.simplefilter("ignore")
        mp.setattr(api, "_CHANNEL_UNSAFE_OPS", frozenset())
        expected = run()                                 # 1.3.2 の振る舞い
    fs.clear_fallbacks(reset_warnings=True)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for got in (run(), run()):
            if isinstance(expected, str):
                assert got == expected
            else:
                assert np.asarray(got).dtype == np.asarray(expected).dtype
                assert np.array_equal(got, expected, equal_nan=True)
    notices = [str(w.message) for w in caught if issubclass(w.category, fs.FullseyeFallbackWarning)]
    if "Not computed" in notices[0]:                      # 代わりの値(0 など)は fullseye/misfit.py の文で、毎回言う
        assert len(notices) <= 2 and all("colour picture" in n for n in notices), notices
    else:
        assert len(notices) == 1 and "cross colour channels" in notices[0], notices
    assert "2.0.0 will refuse" in notices[0]
    assert "on_error='raise'" not in notices[0]
    with fs.system(extra_checks="on"), pytest.raises(ValueError, match="cross colour channels"):
        fs.apply(x, name)


def _messages(*calls):
    """各呼び出しが出した FullseyeFallbackWarning の文。最初に警告の枠を空にする。"""
    fs.clear_fallbacks(reset_warnings=True)
    out = []
    for call in calls:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            call()
        out.append([str(w.message) for w in caught if issubclass(w.category, fs.FullseyeFallbackWarning)])
    return out


@pytest.mark.parametrize("name", ["sobel_amp", "gauss_filter"])
def test_the_colour_warning_does_not_hide_a_real_fallback(name):
    colour, broken, again = _messages(lambda: fs.apply(_color(), name),
                                      lambda: fs.apply(np.zeros(5), name),
                                      lambda: fs.apply(_color(), name))
    assert len(colour) == 1 and "cross colour channels" in colour[0]
    assert len(broken) == 1 and "degraded to a fallback" in broken[0]
    assert "cross colour" not in broken[0]
    assert again == []


@pytest.mark.parametrize("channels", [3, 4])
@pytest.mark.parametrize("name", ["sobel_amp", "gauss_filter"])
def test_uint8_colour_shows_the_colour_warning_once(name, channels):
    x = (_with_alpha(_color())[..., :channels] * 255).astype(np.uint8)
    first, second = _messages(lambda: fs.apply(x, name), lambda: fs.apply(x / 255.0, name))
    assert sum("cross colour channels" in m for m in first) == 1
    assert sum("input converted" in m for m in first) == 1
    assert second == []


def test_warn_policy_does_not_call_the_colour_notice_a_fallback():
    first, second = _messages(lambda: fs.apply(_color(), "sobel_amp", on_error="warn"),
                              lambda: fs.run_pipeline(_color(), ["sobel_amp"], on_error="warn"))
    assert len(first) == 1 and "cross colour channels" in first[0]
    assert "degraded" not in first[0]
    assert second == []


@pytest.mark.parametrize("allow", [False, True])
def test_mcp_does_not_count_the_colour_notice_as_a_degradation(allow):
    server = pytest.importorskip("fullseye.mcp.server")

    def stage():
        return server._stage(server.HandleStore(), {"sort": "image", "handle": "h", "provenance": []},
                             _color(), api.find_op("sobel_amp"), 0.5, 0.5, allow,
                             vision="none", thumb_allowed=False, tag="t")[0]

    with warnings.catch_warnings(), pytest.MonkeyPatch.context() as mp:
        warnings.simplefilter("ignore")
        got = stage()
        mp.setattr(api, "_CHANNEL_UNSAFE_OPS", frozenset())
        expected = stage()                               # 1.3.2 の応答
    assert got["degraded"] == [] and got["escalate"] is False
    assert got.keys() == expected.keys()
    assert (got["escalate"], got["reasons"]) == (expected["escalate"], expected["reasons"])


def test_an_empty_colour_array_is_still_refused_under_raise():
    with pytest.raises(ValueError, match="empty input"):
        fs.apply(np.zeros((0, 5, 3)), "sobel_amp", on_error="raise")


def test_reasons_and_list_do_not_overlap():
    assert not set(_CROSSING_ON_PURPOSE) & api._CHANNEL_UNSAFE_OPS


def test_a_black_green_channel_warns_when_sobel_fills_it():
    """1.3.2 の実例: G が全部 0 のカラー画像で sobel_amp の G が 0.3333、警告なし。"""
    rgb = _color()
    rgb[..., 1] = 0.0
    fs.clear_fallbacks(reset_warnings=True)
    with pytest.warns(fs.FullseyeFallbackWarning, match="sobel_amp"):
        out = fs.apply(rgb, "sobel_amp")
    assert out[..., 1].max() > 0.3
    assert np.array_equal(out, ops.RT["sobel_amp"](rgb, 0.5, 0.5))


def test_counts_match_the_recorded_measurement():
    """機械的に列挙した台帳が、測定済みの 212 本を下回らないこと。"""
    # xmh_regmin / xmh_selfmatch は mahotas が入った完全レジストリにだけ登録される。
    # これは全数の測定台帳と生きたレジストリを突き合わせる門なので、optional
    # backend を意図して入れない py3.12/3.14 では skip する。
    requires_full_registry()
    names = tuple(sorted(api._CHANNEL_UNSAFE_OPS))
    assert len(names) >= 212
    assert set(names) == (api._CHANNEL_UNSAFE_IMAGE_OPS | api._CHANNEL_UNSAFE_REGION_OPS
                          | api._CHANNEL_WARN_ONLY_OPS)
    missing = [name for name in names if api.find_op(name) is None]
    assert not missing, "channel-axis ledger names absent from the registry: %s" % missing
