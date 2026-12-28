# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""matappear — 構造色と異方性反射(材質の「見え方」を波長から作る)。

動機(2026-09-04、ユーザー「鏡面とかガラスとかは作れないの?」「CD の面みたいな虹色は?」
「ヘアライン入りのは?」): fullseye のレンダラはラスタライザで、鏡・ガラスは光線追跡が要る。
一方で **CD の虹・シャボン玉の膜・ヘアライン(異方性ハイライト)は光線追跡を必要としない** ――
どれも「面の微細構造が波長ごとに違う反射を返す」だけだからである。この 3 つは色を
*絵の具として塗る*のではなく、**回折・干渉・微小面の統計から波長ごとに計算して
CIE の等色関数で RGB に落とす**。だから角度を変えれば色が変わり、格子ピッチを変えれば
虹の開き方が変わる ―― 「それらしい色」ではなく物理量の関数になっている。

内容(6 op):
  * ``cie_xyz_from_wavelength`` — CIE 1931 等色関数 x̄ȳz̄(多ローブ Gauss 近似)
  * ``spectrum_to_srgb``        — 分光反射率 × D65 → XYZ → 線形 sRGB
  * ``thin_film_reflectance``   — 薄膜干渉の分光反射率(特性行列 = ``filmoptics`` と同じ計算、多層も)
  * ``grating_wavelengths``     — 回折格子の式 d(sinθ_out − sinθ_in) = mλ
  * ``grating_rgb``             — 法線・光源・視線 → CD 面の虹色 (H,W,3)
  * ``thin_film_rgb``           — 同・シャボン膜/陽極酸化被膜の干渉色 (H,W,3)
  * ``ward_anisotropic``        — ヘアライン(異方性)ハイライトの分布関数

来歴(公開文献のみ):
  * Wyman, Sloan & Shirley, *JCGT* 2(2) 2013 — CIE 1931 等色関数の多ローブ Gauss 近似。
  * Born & Wolf, *Principles of Optics* §1.6(薄膜の Airy 公式)/ §8.6(回折格子)。
  * Ward, *SIGGRAPH* 1992 — 異方性反射モデル(楕円ガウス微小面)。
  * Stam, *SIGGRAPH* 1999 — 回折による光沢(CD の虹の由来)。

規約:
  * 波長は **nm**(可視域 360–830 を既定の積分範囲にする)。
  * 返す RGB は **線形 sRGB**(ガンマ前)。レンダラのトーンマップに渡す前提。
  * 方向ベクトルは面から外向き(法線・光源方向・視線方向)で、いずれも正規化して扱う。
"""
from __future__ import annotations

import numpy as np

#: CIE 1931 2° 等色関数の多ローブ Gauss 近似(Wyman et al. 2013, Table 1)。
#: 各行 (振幅, 中心 nm, 左側 σ, 右側 σ) の「片側幅が違うガウス」。
_CMF_X = ((1.056, 599.8, 37.9, 31.0), (0.362, 442.0, 16.0, 26.7), (-0.065, 501.1, 20.4, 26.2))
_CMF_Y = ((0.821, 568.8, 46.9, 40.5), (0.286, 530.9, 16.3, 31.1))
_CMF_Z = ((1.217, 437.0, 11.8, 36.0), (0.681, 459.0, 26.0, 13.8))

#: sRGB が基準にする白色点 D65 の XYZ(Y=1 正規化、IEC 61966-2-1)。
_D65_XYZ = np.array([0.95047, 1.00000, 1.08883])

#: 線形 sRGB の変換行列(IEC 61966-2-1, D65)。
_XYZ_TO_SRGB = np.array([[3.2406, -1.5372, -0.4986],
                         [-0.9689, 1.8758, 0.0415],
                         [0.0557, -0.2040, 1.0570]])


def _lobes(nm: np.ndarray, lobes) -> np.ndarray:
    out = np.zeros_like(nm)
    for amp, mu, s1, s2 in lobes:
        t = (nm - mu) * np.where(nm < mu, 1.0 / s1, 1.0 / s2)
        out = out + amp * np.exp(-0.5 * t * t)
    return out


def _as_nm(nm, op: str) -> np.ndarray:
    a = np.asarray(nm, dtype=np.float64)
    if a.size == 0:
        raise ValueError(f"{op}: wavelength array is empty")
    if not np.all(np.isfinite(a)):
        raise ValueError(f"{op}: wavelength contains non-finite values")
    if np.any(a <= 0.0):
        raise ValueError(f"{op}: wavelength must be positive [nm]")
    return a


def _unit(v, name: str, op: str) -> np.ndarray:
    a = np.asarray(v, dtype=np.float64)
    if a.shape[-1] != 3 or not np.all(np.isfinite(a)):
        raise ValueError(f"{op}: {name} must be a finite vector/array with last axis 3")
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    if np.any(n < 1e-12):
        raise ValueError(f"{op}: {name} contains a zero-length direction")
    return a / n


def _tangent_field(tangent, shape, op: str) -> np.ndarray:
    """接線を (H,W,3) の**場**に正規化する。3 ベクトルなら全画素へ広げる。

    2026-09-04 に場を受けられるようにした理由: 加工面の筋は一定方向とは限らない ――
    旋盤の削り目は同心円、ローレットは交差、ビーズブラストは無方向。定ベクトルしか
    受けないと「ヘアラインだけ」しか作れず、`metalfinish` の族が成立しない。
    """
    a = np.asarray(tangent, dtype=np.float64)
    if a.ndim == 1:
        return _unit(a, "tangent", op)[None, None, :]
    if a.shape != shape:
        raise ValueError(f"{op}: tangent field shape {a.shape} does not match normals {shape}")
    if not np.all(np.isfinite(a)):
        raise ValueError(f"{op}: tangent field contains non-finite values")
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    if np.any(n < 1e-12):
        raise ValueError(f"{op}: tangent field contains a zero-length direction")
    return a / n


def _normal_map(normals, op: str):
    """(H,W,3) 法線マップ → 単位法線とマスク(長さ 0 = 背景)。

    ★ 非有限値は **fail-closed で断る**(2026-09-04、敵対的検証で摘発)。以前は
    NaN/Inf をそのまま通しており、`ward_anisotropic` / `grating_rgb` / `oren_nayar` /
    `finish_shade` など**この入口を共有する外観 op すべてが、例外を出さずに NaN 画像を
    返していた**。下流(トーンマップや保存)は NaN を黒や 0 に丸めるので、
    「暗いだけの絵」になって原因が見えなくなる ―― 壊れた入力は入口で止める。
    背景は長さ 0 のベクトルで表すという約束なので、NaN で表す必要は無い。
    """
    a = np.asarray(normals, dtype=np.float64)
    if a.ndim != 3 or a.shape[2] != 3:
        raise ValueError(f"{op}: normals must be an (H, W, 3) map: got shape={a.shape}")
    if a.size and not np.all(np.isfinite(a)):
        bad = int((~np.isfinite(a)).sum())
        raise ValueError(f"{op}: normals contain {bad} non-finite value(s) "
                         "(NaN/Inf); background must be the zero vector, not NaN")
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    mask = n[..., 0] > 1e-9
    return np.divide(a, np.maximum(n, 1e-12)), mask


# --------------------------------------------------------------------------- #
# 1. 等色関数と分光 → sRGB                                                      #
# --------------------------------------------------------------------------- #
def cie_xyz_from_wavelength(nm) -> np.ndarray:
    """波長 [nm] → CIE 1931 2° 等色関数 (x̄, ȳ, z̄)。入力形状 + 末尾 3 の配列を返す。

    Wyman, Sloan & Shirley (JCGT 2013) の多ローブ Gauss 近似。表引きより粗いが、
    可視域全体で表の値に対し最大誤差 ~1% で、**補間も外挿も要らない**(閉じた式なので
    任意の波長格子でそのまま評価できる)。可視域の外は自然に 0 へ落ちる。

    nm: スカラまたは配列(正、単位 nm)。
    返り値: (..., 3) の float64。
    """
    a = _as_nm(nm, "cie_xyz_from_wavelength")
    return np.stack([_lobes(a, _CMF_X), _lobes(a, _CMF_Y), _lobes(a, _CMF_Z)], axis=-1)


def _d65(nm: np.ndarray) -> np.ndarray:
    """D65 の相対分光分布(平滑近似)。絶対値は正規化で消えるので形だけ使う。

    CIE の 10 nm の表との差(どちらも 560 nm で 100): 400〜700 nm で最大 48.5 %(430 nm)、RMS 22.5 %。色度は
    (0.3041, 0.3098) で、表は (0.3127, 0.3290)。滑らかな反射率 300 個で ΔE76 の中央値 1.70、最大 5.45。
    正確な色が要る時は、``nm`` に補間した表を :func:`spectrum_to_srgb` の ``illuminant`` に渡す。
    """
    return (1.0 + 0.30 * np.exp(-0.5 * ((nm - 460.0) / 55.0) ** 2)
            - 0.10 * np.exp(-0.5 * ((nm - 590.0) / 45.0) ** 2))


def spectrum_to_srgb(nm, reflectance, illuminant=None) -> np.ndarray:
    """分光反射率 → **線形 sRGB**(ガンマ前)。白い面(反射率 1)が (1,1,1) になる正規化。

    nm:           波長格子 (K,) [nm]。単調増加。
    reflectance:  (..., K) の分光反射率(0–1 想定、範囲外でも計算は通る)。
    illuminant:   (K,) の光源分光分布。既定は D65 の平滑近似(CIE の 10 nm の表と 400〜700 nm で最大 48.5 % 違う)。
                  CIE の表や測った光源を使うときは、``nm`` と同じ波長に補間した値をここへ渡す。

    返り値: (..., 3) の線形 sRGB。**負の値はクリップしない** — 色域外は負で返るのが正直で、
    クリップしたい呼び手が明示的にやる(黙って丸めると「表現できない色」が見えなくなる)。

    正規化: 反射率 1 の完全拡散面が sRGB の基準白 D65 に落ちるよう、同じ光源・同じ格子で
    計算した白の XYZ で**成分ごとに**割る(von Kries 型の白色順応の最小形)。実測で
    反射率 1 → (1.000000, 1.000000, 0.999999)、0.5 → 0.5。したがって**絶対輝度ではなく
    相対値**であり、レンダラの露出に掛ける使い方を想定している。
    """
    w = _as_nm(nm, "spectrum_to_srgb")
    if w.ndim != 1 or w.size < 2:
        raise ValueError(f"spectrum_to_srgb: nm must be a 1-D grid of >=2 points: got shape={w.shape}")
    if np.any(np.diff(w) <= 0):
        raise ValueError("spectrum_to_srgb: nm must be strictly increasing")
    r = np.asarray(reflectance, dtype=np.float64)
    if r.ndim == 0:
        # ★ 0 次元(スカラ)を渡すと `r.shape[-1]` が**素の IndexError** を投げていた
        #   (2026-09-04 の敵対的監査で摘発)。分光反射率は最低でも波長軸を持つ ――
        #   スカラは「波長ごとの値」ではないので、番人で明示的に断る。
        raise ValueError("spectrum_to_srgb: reflectance must have a wavelength axis "
                         "(got a 0-d scalar); pass an array whose last axis is len(nm)")
    if r.shape[-1] != w.size:
        raise ValueError(f"spectrum_to_srgb: reflectance last axis {r.shape[-1]} != len(nm) {w.size}")
    ill = _d65(w) if illuminant is None else np.asarray(illuminant, dtype=np.float64)
    if ill.shape != w.shape:
        raise ValueError(f"spectrum_to_srgb: illuminant shape {ill.shape} != nm shape {w.shape}")
    cmf = cie_xyz_from_wavelength(w)                     # (K, 3)
    dw = np.gradient(w)
    weight = (ill * dw)[:, None] * cmf                   # (K, 3)
    white = weight.sum(axis=0)                           # 反射率 1 の XYZ
    # 白色点合わせ: 反射率 1 の面が sRGB の基準白 D65 に落ちるよう XYZ を成分ごとに
    # 規格化する(von Kries 型の順応を XYZ で行う最小形)。これを Y だけの正規化に
    # すると、光源の分光形の粗さがそのまま**白の色かぶり**として出る ―― 実測: 平坦な
    # 反射率 1 が (1.02, 0.98, 1.17) になり、青に 17% 転んでいた。
    xyz = np.tensordot(r, weight, axes=(-1, 0)) * (_D65_XYZ / np.maximum(white, 1e-30))
    return xyz @ _XYZ_TO_SRGB.T


# --------------------------------------------------------------------------- #
# 2. 薄膜干渉                                                                   #
# --------------------------------------------------------------------------- #
def _film_index(v, w, name, op):
    """屈折率の指定を波長 w [nm] での複素数 N = n + ik の配列にする(``filmoptics._index_spec`` に委ねる)。"""
    import filmoptics as _fo
    return _fo._index_spec(v, w, name, op)


def _film_stack(n_film, thickness, under_layers, w, op):
    """入射側から順の (屈折率の配列, 厚さ) の並び。最上層 = 膜、その下に under_layers。"""
    layers = [(_film_index(n_film, w, "n_film", op), thickness)]
    if under_layers is None:
        return layers
    if isinstance(under_layers, (str, bytes)) or not hasattr(under_layers, "__iter__"):
        raise ValueError(f"{op}: under_layers must be a sequence of (index, thickness_nm) pairs, got {under_layers!r}")
    for i, item in enumerate(under_layers):
        try:
            spec, d = item
        except (TypeError, ValueError):
            raise ValueError(f"{op}: under_layers[{i}] must be an (index, thickness_nm) pair, got {item!r}") from None
        layers.append((_film_index(spec, w, f"under_layers[{i}]", op), _thickness(d, f"under_layers[{i}] thickness", op)))
    return layers


def _thickness(v, name, op):
    """膜厚 [nm] (スカラか、波長とブロードキャストできる配列 = 膜厚の場)。有限で 0 以上。"""
    a = np.asarray(v)
    if a.dtype.kind not in "biuf":
        raise ValueError(f"{op}: {name} must be a real number or array [nm]: got {v!r}")
    a = a.astype(np.float64)
    if a.size == 0 or not np.all(np.isfinite(a)) or np.any(a < 0.0):
        raise ValueError(f"{op}: {name} must be finite and >= 0 [nm]: got {v!r}")
    return a


def thin_film_reflectance(nm, thickness_nm=350.0,
                          n_film: float | complex | str | dict | np.ndarray = 1.33,
                          n_sub: float | complex | str | dict | np.ndarray = 1.0,
                          cos_theta=1.0, n_out: float | str | dict | np.ndarray = 1.0,
                          polarization="unpolarized", under_layers=()) -> np.ndarray:
    """薄膜(厚さ d、屈折率 n_film)の分光反射率。特性行列法の厳密解(多重反射をすべて含む)。

    nm:           波長 [nm] (配列可)。
    thickness_nm: 膜厚 [nm]。シャボン玉なら 200–800、陽極酸化被膜なら 50–300。nm とブロードキャストできる
                  **配列も可**(膜厚の場。例 (H, W, 1) の膜厚と (K,) の波長 → (H, W, K))。
    n_film/n_sub: 膜 / 基板の屈折率。実数・**複素数 n + ik**(k ≥ 0、金属の基板や吸収膜)・
                  **材料名**(共通の材料表 ``materials``、例 "TI" / "AL" / "SI" —— その波長の n,k を引く)・
                  材料レコード(dict)・nm とブロードキャストできる**波長ごとの配列**(膜の分散)のどれでも。
    cos_theta:    入射側での入射角の cos(配列可、nm とブロードキャストできる形)。
    n_out:        入射側の屈折率(実数か材料名、吸収なし)。
    polarization: "unpolarized"(既定、s と p の平均)/ "s" / "p"。
    under_layers: 膜と基板の間の層(入射側から順の ``[(屈折率, 厚さ nm), ...]``、屈折率は n_film と同じ書き方)。
                  空(既定)なら 1 層の膜。多層の AR 膜・誘電体ミラー・酸化膜の下の窒化膜などに。

    返り値: 反射率 R(0–1)。nm・thickness_nm・cos_theta のブロードキャスト形。

    ★符号の約束: 複素屈折率は N = n + ik、k ≥ 0。N = n − ik と書く文献の値は同じ k を正のまま渡す
    (虚部が負の入力は ValueError —— どちらの約束かを推測しない)。

    物理: 層ごとの特性行列 [[cos δ, −i sin δ / η], [−i η sin δ, cos δ]]、δ = 2π N d cosθ̃ / λ(複素の Snell で
    層の中の cosθ̃ を出し、減衰する枝を取る)、傾いた光学アドミッタンス η = N cosθ̃(s)/ N / cosθ̃(p)。
    1 層なら Airy の式 R = |r1 + r2 e^{2iβ}|² / |1 + r1 r2 e^{2iβ}|² と同じ値になる(テストで別に書いた式と比べる)。
    λ/4 の奇数倍で反射が極大(n_film > n_sub のとき)になり、**厚みを変えると色が動く**のがシャボン玉の色。
    膜厚 0 では R が基板単体のフレネル反射に一致する。計算は ``filmoptics`` の特性行列 1 か所で行う
    (``filmoptics.multilayer_reflectance`` と同じ関数)。

    ★2026-10-14: 以前は 3 つの屈折率を実数に限っていた(複素数は TypeError)。金属の基板を実数で近似すると
    (焼けたチタン 90 nm を n_sub = 2.6 で)反射率が 0.15〜0.19 と出て、Ti の n,k なら 0.35〜0.61(380〜780 nm)
    —— 色が別物になる、黙った誤り。いまは基板に "TI" と書けば材料表の n,k が入る。

    >>> r = thin_film_reflectance([450.0, 550.0, 650.0], 90.0, "TIO2_AMORPHOUS", "TI")
    >>> bool(r.min() > 0.3)
    True
    """
    import filmoptics as _fo
    op = "thin_film_reflectance"
    w = _as_nm(nm, op)
    d = _thickness(thickness_nm, "thickness_nm", op)
    if polarization not in ("unpolarized", "s", "p"):
        raise ValueError(f"{op}: polarization must be 'unpolarized', 's' or 'p': got {polarization!r}")
    n0 = _film_index(n_out, w, "n_out", op)
    if np.any(np.abs(n0.imag) > 0.0):
        raise ValueError(f"{op}: n_out must be non-absorbing (the incident medium): got {n_out!r}")
    layers = _film_stack(n_film, d, under_layers, w, op)
    n2 = _film_index(n_sub, w, "n_sub", op)
    c0 = np.asarray(cos_theta, dtype=np.float64)
    # ★ 範囲外は黙って clip せず拒否する(cos=5 が垂直入射、cos=-0.5 が全反射に化けていた)。
    #   丸めの屑(1 + 1e-15 など)だけは許す。
    if not np.all(np.isfinite(c0)) or np.any(c0 < -1e-9) or np.any(c0 > 1.0 + 1e-9):
        raise ValueError("thin_film_reflectance: cos_theta must be finite and lie in [0, 1]")
    c0 = np.clip(c0, 1e-9, 1.0)
    sin0 = np.sqrt(np.maximum(1.0 - c0 ** 2, 0.0))
    n0r = n0.real.astype(np.complex128)
    pols = ("s", "p") if polarization == "unpolarized" else (polarization,)
    out = 0.0
    for p in pols:
        R, _ = _fo._stack_rt(w, n0r, [n for n, _ in layers], [t for _, t in layers], n2, sin0, p, op, cos0=c0)
        out = out + R
    shape = np.broadcast_shapes(w.shape, d.shape, c0.shape)
    return np.broadcast_to(np.real(out / len(pols)), shape).astype(np.float64)   # 無偏光 = s と p の平均


# --------------------------------------------------------------------------- #
# 3. 回折格子(CD の虹)                                                         #
# --------------------------------------------------------------------------- #
def grating_wavelengths(pitch_um, sin_in, sin_out, orders=(1, 2, 3)) -> np.ndarray:
    """回折格子の式 d(sinθ_out − sinθ_in) = mλ を λ について解く。

    pitch_um: 溝間隔 d [µm]。CD は 1.6、DVD は 0.74(公開規格値)。
    sin_in / sin_out: 入射 / 出射方向の格子面内成分の sin(配列可、ブロードキャスト)。
    orders:   次数 m のシーケンス(0 は無限大になるので除外する)。

    返り値: (..., len(orders)) の波長 [nm]。可視域外の解もそのまま返す(呼び手が
    等色関数に通せば自動的に 0 になる — ここで黙って切ると「なぜ色が出ないか」が消える)。
    """
    d = float(pitch_um)
    if not np.isfinite(d) or d <= 0.0:
        raise ValueError(f"grating_wavelengths: pitch_um must be positive: got {pitch_um}")
    m = np.asarray(orders, dtype=np.float64)
    if m.ndim != 1 or m.size == 0:
        raise ValueError("grating_wavelengths: orders must be a non-empty 1-D sequence")
    if np.any(m == 0):
        raise ValueError("grating_wavelengths: order 0 has no wavelength solution (m=0 => any λ)")
    si = np.asarray(sin_in, dtype=np.float64)
    so = np.asarray(sin_out, dtype=np.float64)
    diff = (so - si)[..., None]
    return 1000.0 * d * diff / m                          # µm → nm


def grating_rgb(normals, light=(0.0, 0.0, 1.0), view=(0.0, 0.0, 1.0), tangent=(1.0, 0.0, 0.0),
                pitch_um=1.6, orders=(1, 2), strength=1.0, width_nm=60.0) -> np.ndarray:
    """法線マップ + 光源 + 視線 → **回折による虹色** (H, W, 3) の線形 sRGB。

    CD/DVD の記録トラックは等間隔の溝 = 反射型回折格子である。溝に直交する方向の
    「入射と出射の sin の差」が波長を選ぶので、面の向きが変わると色が変わる。

    normals: (H, W, 3) 法線マップ(長さ 0 = 背景 → 0 を返す)。
    light / view: 面から光源 / 視点への方向(3,)。
    tangent: 溝の方向(3,)。法線に射影して面内成分を使う。
    pitch_um: 溝間隔 [µm] (CD 1.6 / DVD 0.74 / BD 0.32)。
    orders:   使う回折次数(内部で ±両方を使う — 対称な溝は両側へ回折する)。
    strength: 全体の強さ。
    width_nm: 1 本の回折線に与える波長方向の幅 [nm] (有限のスポットサイズ・帯域の効果)。

    返り値: (H, W, 3) 線形 sRGB(負値は残す = 色域外がそのまま見える)。

    空の入力(``normals`` が 0 要素)は ValueError。
    """
    if (len(normals) if isinstance(normals, (list, tuple)) else np.asarray(normals).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("grating_rgb: normals is empty — pass at least one element")
    op = "grating_rgb"
    N, mask = _normal_map(normals, op)
    L = _unit(light, "light", op)
    V = _unit(view, "view", op)
    T = _tangent_field(tangent, N.shape, op)
    # 溝方向を面内へ落とし、それに直交する面内軸(= 分散が起きる向き)を作る
    t_in = T - N * np.sum(N * T, axis=-1, keepdims=True)
    nt = np.linalg.norm(t_in, axis=-1, keepdims=True)
    t_in = np.divide(t_in, np.maximum(nt, 1e-12))
    disp = np.cross(N, t_in)                              # 格子ベクトル方向(面内・溝に直交)
    sin_in = np.sum(disp * L[None, None, :], axis=-1)
    sin_out = np.sum(disp * V[None, None, :], axis=-1)
    # ★ 実際の格子は**両側**に回折する(溝が対称なら ±m の効率はほぼ同じ)。ここで
    # ±両方を入れないと、光源と視線の位置関係によっては解が全部負になり、
    # 「正の λ だけ残す」フィルタが**全部落として真っ黒**になる。実測: 溝に直交して
    # 照らした CD(Δsin = −0.55)は m=+1,+2 が λ<0 で全消え、m=−2 の 440 nm が本命だった。
    ords = tuple(int(o) for o in orders)
    ords = ords + tuple(-o for o in ords)
    lam = grating_wavelengths(pitch_um, sin_in, sin_out, ords)     # (H, W, 2M) [nm]

    grid = np.linspace(380.0, 720.0, 69)
    # 各次数の解を「幅 width_nm のガウス線」として分光反射率に足す
    spd = np.zeros(N.shape[:2] + grid.shape)
    for k in range(lam.shape[-1]):
        c = lam[..., k]
        ok = np.isfinite(c) & (c > 0)
        spd += np.where(ok[..., None],
                        np.exp(-0.5 * ((grid[None, None, :] - c[..., None]) / width_nm) ** 2), 0.0)
    rgb = spectrum_to_srgb(grid, spd) * float(strength)
    return rgb * mask[..., None]


#: thin_film_rgb の既定の波長格子 [nm] (380〜720 nm を 5 nm 刻み、69 点)。
FILM_RGB_NM = tuple(float(x) for x in np.linspace(380.0, 720.0, 69))


def thin_film_rgb(normals, view=(0.0, 0.0, 1.0), thickness_nm=350.0,
                  n_film: float | complex | str | dict | np.ndarray = 1.33,
                  n_sub: float | complex | str | dict | np.ndarray = 1.0,
                  strength=1.0, light=None, nm=None, illuminant=None,
                  polarization="unpolarized", n_out: float | str | dict | np.ndarray = 1.0,
                  under_layers=()) -> np.ndarray:
    """法線マップ + 視線 → **薄膜干渉の色** (H, W, 3) の線形 sRGB。

    面が視線に対して寝ているほど膜内の光路が伸び、色が短波長側へ動く ―― シャボン玉や
    焼けたチタンの色が縁で変わるのはこれ。

    normals / view: (H,W,3) 法線マップ / 面から視点への方向。
    thickness_nm: 膜厚 [nm]。スカラか **(H, W) の膜厚の場**(膜厚むら・くさび・塗りむら)。
    n_film / n_sub / n_out / polarization / under_layers: :func:`thin_film_reflectance` と同じ(複素数 n + ik・
        材料名・材料レコード・波長ごとの配列。材料名は ``nm`` の格子を覆う表に限る —— 例 基板 "TI" / "AL")。
    strength: 全体の強さ。
    light: 面から光源への方向 (3,)。**None(既定)は一様な天空照明**: 解像された各面は視線の鏡像方向から来る光を
        返すので、入射角は cosθ = |n·v|(画素ごとに変わる)。ベクトルを渡すと**その光源の鏡面反射の色**:
        視線へ光を返す微小面の法線はハーフベクトル h = (l + v)/|l + v| なので、入射角は cosθ = |h·l|
        (同軸照明 l = v なら垂直入射)。明るさ(ハイライトの形)はここに入れない —— ``ward_anisotropic`` などを掛ける。
    nm: 波長の格子 [nm] (昇順、2 点以上)。None は 380〜720 nm の 69 点(``FILM_RGB_NM``)。材料表の範囲が
        これと重ならない材料(例 ルチルの "TIO2" は 430 nm から)は、その範囲の格子を渡す。
    illuminant: ``nm`` と同じ長さの光源の分光分布。None は D65(:func:`spectrum_to_srgb` と同じ)。

    空の入力(``normals`` が 0 要素)は ValueError。膜厚の場の形が法線マップと合わないときも ValueError。
    """
    if (len(normals) if isinstance(normals, (list, tuple)) else np.asarray(normals).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("thin_film_rgb: normals is empty — pass at least one element")
    op = "thin_film_rgb"
    N, mask = _normal_map(normals, op)
    V = _unit(view, "view", op)
    if light is None:
        cos_t = np.clip(np.abs(np.sum(N * V[None, None, :], axis=-1)), 0.0, 1.0)
    else:
        L = _unit(light, "light", op)
        h = L + V
        hn = float(np.linalg.norm(h))
        if hn < 1e-9:
            raise ValueError(f"{op}: light and view point in opposite directions (no specular half vector)")
        cos_t = np.full(N.shape[:2], min(abs(float(np.dot(h / hn, L))), 1.0))
    grid = np.asarray(FILM_RGB_NM if nm is None else nm, dtype=np.float64)
    if (grid.ndim != 1 or grid.size < 2 or not np.all(np.isfinite(grid)) or np.any(grid <= 0.0)
            or np.any(np.diff(grid) <= 0.0)):
        raise ValueError(f"{op}: nm must be a strictly increasing 1-D grid of >= 2 positive wavelengths [nm]")
    d = np.asarray(thickness_nm, dtype=np.float64)
    if d.ndim == 0:
        d_field = d
    elif d.shape == N.shape[:2]:
        d_field = d[..., None]
    else:
        raise ValueError(f"{op}: thickness_nm must be a scalar or a field of shape {N.shape[:2]}, got {d.shape}")
    R = thin_film_reflectance(grid[None, None, :], d_field, n_film, n_sub,
                              cos_theta=cos_t[..., None], n_out=n_out, polarization=polarization,
                              under_layers=under_layers)
    R = np.broadcast_to(R, N.shape[:2] + grid.shape)
    return spectrum_to_srgb(grid, R, illuminant) * float(strength) * mask[..., None]


# --------------------------------------------------------------------------- #
# 4. 異方性(ヘアライン)                                                        #
# --------------------------------------------------------------------------- #
def ward_anisotropic(normals, light=(0.0, 0.0, 1.0), view=(0.0, 0.0, 1.0),
                     tangent=(1.0, 0.0, 0.0), alpha_x=0.30, alpha_y=0.03) -> np.ndarray:
    """Ward の異方性反射(楕円ガウス微小面)。ヘアライン仕上げの**伸びたハイライト**。

    normals: (H, W, 3) 法線マップ。
    light / view: 面から光源 / 視点への方向(3,)。
    tangent: 研磨の筋の方向(3,)。面内へ射影して使う。
    alpha_x / alpha_y: 筋方向 / 直交方向の粗さ。**この比がハイライトの伸び**になる
                       (等方なら円、alpha_x >> alpha_y なら筋に沿って伸びた線)。

    返り値: (H, W) の鏡面反射強度(非負)。背景は 0。

    式: ρ = exp(−tan²δ·(cos²φ/αx² + sin²φ/αy²)) / (4π αx αy √(cosθi cosθo)) で、
    δ はハーフベクトルと法線の角、φ は接線からの方位角(Ward 1992)。

    空の入力(``normals`` が 0 要素)は ValueError。
    """
    if (len(normals) if isinstance(normals, (list, tuple)) else np.asarray(normals).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("ward_anisotropic: normals is empty — pass at least one element")
    op = "ward_anisotropic"
    N, mask = _normal_map(normals, op)
    L = _unit(light, "light", op)
    V = _unit(view, "view", op)
    T = _tangent_field(tangent, N.shape, op)
    ax, ay = float(alpha_x), float(alpha_y)
    if not (np.isfinite(ax) and np.isfinite(ay)) or ax <= 0 or ay <= 0:
        raise ValueError(f"ward_anisotropic: alpha_x/alpha_y must be positive: got {ax}, {ay}")

    ndl = np.sum(N * L[None, None, :], axis=-1)
    ndv = np.sum(N * V[None, None, :], axis=-1)
    H = L[None, None, :] + V[None, None, :]
    H = H / np.maximum(np.linalg.norm(H, axis=-1, keepdims=True), 1e-12)
    ndh = np.clip(np.sum(N * H, axis=-1), 1e-9, 1.0)

    x = T - N * np.sum(N * T, axis=-1, keepdims=True)
    x = x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)
    y = np.cross(N, x)
    hx = np.sum(H * x, axis=-1)
    hy = np.sum(H * y, axis=-1)

    tan2 = (1.0 - ndh ** 2) / (ndh ** 2)
    denom = np.maximum(1.0 - ndh ** 2, 1e-18)
    cos2phi = hx ** 2 / denom
    sin2phi = hy ** 2 / denom
    expo = -tan2 * (cos2phi / (ax * ax) + sin2phi / (ay * ay))
    norm = 1.0 / (4.0 * np.pi * ax * ay * np.sqrt(np.maximum(ndl * ndv, 1e-12)))
    lobe = np.exp(np.clip(expo, -80.0, 0.0)) * norm
    lit = (ndl > 0) & (ndv > 0) & mask
    return np.where(lit, lobe, 0.0)
