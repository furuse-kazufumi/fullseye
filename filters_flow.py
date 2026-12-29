"""オプティカルフロー/ベクトル場/帯域フィルタ(HALCON "Filters" chapter genuine, numpy).

密なオプティカルフロー(Horn-Schunck)・異方性拡散インペイント・周波数帯域マスク・
ベクトル場の微分と画像のワープ。歩行 Physical AI の視覚オドメトリ/地形知覚を支える。
image = 2D float64。
"""
from __future__ import annotations

import warnings

import numpy as np


def _img(a):
    return np.asarray(a, dtype=np.float64)


def _hs_finish(Ix, Iy, It, du, dv, alpha, tol, max_iterations):
    """Horn-Schunck の反復の**行き着く先**を共役勾配法で求める(同じ方程式、同じ解)。

    反復の不動点は (α²(1 − K) + g gᵀ) d = −g It(K = 近傍平均、g = (Ix, Iy))で、左辺は対称・半正定値。
    前処理 (α² + g gᵀ)⁻¹ を掛けた残差は反復 1 回の更新量そのものなので、停止の基準は反復と同じ単位(画素)。
    反復は 1 回で隣の画素までしか伝わらないが、共役勾配法は同じ手間でずっと速く届く。
    """
    from scipy.ndimage import correlate1d
    a2 = float(alpha) ** 2
    den = a2 + Ix ** 2 + Iy ** 2
    tap = np.array([1.0, 2.0, 1.0])

    def apply(p, q):
        g = Ix * p + Iy * q
        out = []
        for w, d in ((p, Ix), (q, Iy)):
            k = correlate1d(correlate1d(w, tap, axis=0, mode="nearest"), tap, axis=1, mode="nearest")
            out.append(a2 * (w - (k - 4.0 * w) / 12.0) + d * g)
        return out

    def precondition(p, q):
        g = (Ix * p + Iy * q) / den
        return (p - Ix * g) / a2, (q - Iy * g) / a2

    au, av = apply(du, dv)
    ru, rv = -Ix * It - au, -Iy * It - av
    zu, zv = precondition(ru, rv)
    pu, pv = zu, zv
    rz = float((ru * zu).sum() + (rv * zv).sum())
    for _ in range(int(max_iterations)):
        if max(np.abs(zu).max(), np.abs(zv).max()) < tol:
            return du, dv, True
        au, av = apply(pu, pv)
        step = rz / float((pu * au).sum() + (pv * av).sum())
        du = du + step * pu
        dv = dv + step * pv
        ru = ru - step * au
        rv = rv - step * av
        zu, zv = precondition(ru, rv)
        rz, old = float((ru * zu).sum() + (rv * zv).sum()), rz
        pu = zu + (rz / old) * pu
        pv = zv + (rz / old) * pv
    return du, dv, False


def _hs_iterate(im1, im2, u, v, alpha, iterations, tol=None, max_iterations=0):
    """1 スケールの Horn-Schunck 反復(u,v は初期流れ、warp 済み残差に対して更新)。

    ``iterations`` 回で更新量が ``tol`` 画素を下回らなければ :func:`_hs_finish` で解き切る
    (``tol=None`` なら打ち切り)。返り値の 3 つ目は収束したか。"""
    from scipy.ndimage import convolve, map_coordinates
    rr, cc = np.mgrid[0:im1.shape[0], 0:im1.shape[1]].astype(float)
    warped = map_coordinates(im2, [rr + v, cc + u], order=1, mode="reflect")
    Ix = np.gradient(im1, axis=1); Iy = np.gradient(im1, axis=0)
    It = warped - im1
    du = np.zeros_like(im1); dv = np.zeros_like(im1)
    kernel = np.array([[1 / 12, 1 / 6, 1 / 12], [1 / 6, 0, 1 / 6], [1 / 12, 1 / 6, 1 / 12]])
    for _ in range(int(iterations)):
        ubar = convolve(du, kernel, mode="nearest")
        vbar = convolve(dv, kernel, mode="nearest")
        deriv = (Ix * ubar + Iy * vbar + It) / (alpha ** 2 + Ix ** 2 + Iy ** 2)
        du_old, dv_old = du, dv
        du = ubar - Ix * deriv
        dv = vbar - Iy * deriv
    converged = True
    if tol is not None and int(iterations) > 0 and alpha != 0 and \
            max(np.abs(du - du_old).max(), np.abs(dv - dv_old).max()) >= tol:
        du, dv, converged = _hs_finish(Ix, Iy, It, du, dv, alpha, tol, max_iterations)
    return u + du, v + dv, converged


def optical_flow_mg(image1, image2, alpha=1.0, iterations=100, levels=4, *,
                    tol=1e-4, max_iterations=2000):
    """マルチグリッド(粗密ピラミッド + warping)Horn-Schunck 密オプティカルフロー
    を推定(optical_flow_mg)。大変位も復元。返り値 vfield {row, col}。

    ``iterations`` は各段の反復回数。最後の 1 回の更新が ``tol`` 画素以上なら、同じ方程式を共役勾配法で
    解き切る(上限 ``max_iterations`` 回。届かなければ RuntimeWarning)。[0, 1] の画像では平滑化 ``alpha=1``
    が勾配より強く、流れは 1 回の反復で隣の画素までしか広がらないので、100 回で打ち切ると 6 px の移動が
    3.9 px と出る。``tol=None`` で 1.3.4 までの打ち切りに戻る。
    ``alpha`` は画像の値の単位を持つ(大きいほど滑らか。値を 255 倍したら ``alpha`` も 255 倍で同じ流れ)。"""
    from scipy.ndimage import zoom
    im1 = _img(image1); im2 = _img(image2)
    if not im1.size or not im2.size:
        raise ValueError("optical_flow_mg: both images need at least one pixel, got shapes %s and %s"
                         % (im1.shape, im2.shape))
    pyr1 = [im1]; pyr2 = [im2]
    for _ in range(int(levels) - 1):
        if min(pyr1[-1].shape) < 8:
            break
        pyr1.append(zoom(pyr1[-1], 0.5, order=1))
        pyr2.append(zoom(pyr2[-1], 0.5, order=1))
    u = np.zeros_like(pyr1[-1]); v = np.zeros_like(pyr1[-1])
    all_converged = True
    for lvl in range(len(pyr1) - 1, -1, -1):
        a, b = pyr1[lvl], pyr2[lvl]
        if u.shape != a.shape:
            sr = a.shape[0] / u.shape[0]; sc = a.shape[1] / u.shape[1]
            u = zoom(u, (sr, sc), order=1) * sc      # 流れは座標スケールに比例
            v = zoom(v, (sr, sc), order=1) * sr
        if not b.size:
            continue        # 1 画素幅の画像を縮めると空になる / A one-pixel side vanishes at a coarse level
        u, v, converged = _hs_iterate(a, b, u, v, alpha, iterations, tol, max_iterations)
        all_converged &= converged
    if not all_converged:
        warnings.warn("optical_flow_mg: not converged to tol=%g px after max_iterations=%d; the motion "
                      "may be underestimated" % (tol, int(max_iterations)), RuntimeWarning, stacklevel=2)
    return {"row": v, "col": u}


def unwarp_image_vector_field(image, vfield_row, vfield_col):
    """ベクトル場に沿って画像をワープ(逆マッピング)(unwarp_image_vector_field)。"""
    from scipy.ndimage import map_coordinates
    im = _img(image)
    rr, cc = np.mgrid[0:im.shape[0], 0:im.shape[1]].astype(float)
    return map_coordinates(im, [rr + _img(vfield_row), cc + _img(vfield_col)], order=1, mode="reflect")


def derivate_vector_field(vfield_row, vfield_col, feature="divergence"):
    """ベクトル場の発散/回転を計算(derivate_vector_field)。

    ``feature`` = ``"divergence"`` / ``"curl"``、それ以外は両方の dict ``{"div", "curl"}``。
    curl = d(col)/d(row) - d(row)/d(col)。``pivops.piv_vorticity`` と同じ符号で、画面上で反時計回りが正。
    ``sceneflow.flow_curl``(dv/dx - du/dy、時計回りが正)とは **逆の符号**。"""
    vr = _img(vfield_row); vc = _img(vfield_col)
    dvr_dr = np.gradient(vr, axis=0); dvr_dc = np.gradient(vr, axis=1)
    dvc_dr = np.gradient(vc, axis=0); dvc_dc = np.gradient(vc, axis=1)
    if feature == "divergence":
        return dvc_dc + dvr_dr
    if feature == "curl":
        return dvc_dr - dvr_dc
    return {"div": dvc_dc + dvr_dr, "curl": dvc_dr - dvr_dc}


def gen_gauss_bandpass(shape, sigma_low, sigma_high):
    """周波数領域のガウス帯域通過マスクを生成(gen_gauss_bandpass)。**DC は左上 [0, 0]**(``np.fft.fftfreq`` の並び)。

    マスク = exp(−r²/2σ_high²) − exp(−r²/2σ_low²)(r は周波数 [cycles/px])。``σ_low`` が低域側の遮断、
    ``σ_high`` が高域側の遮断で、``0 < sigma_low < sigma_high`` でなければならない。
    ★2026-10-02: 逆に渡すとマスクが全面で負(最小 −0.945)になり、検証もされず黙って通っていた → ValueError。
    """
    if not (0 < sigma_low < sigma_high):
        raise ValueError(
            "gen_gauss_bandpass: 0 < sigma_low < sigma_high が必要 (sigma_low=%r, sigma_high=%r)。"
            "逆に渡すとマスクが負になり帯域を通さず反転させる" % (sigma_low, sigma_high))
    H, W = shape
    fy = np.fft.fftfreq(H)[:, None]; fx = np.fft.fftfreq(W)[None, :]
    r = np.sqrt(fx ** 2 + fy ** 2)
    lo = np.exp(-(r ** 2) / (2 * sigma_high ** 2))     # 高周波遮断
    hi = np.exp(-(r ** 2) / (2 * sigma_low ** 2))      # 低周波遮断
    return lo - hi


def gen_sin_bandpass(shape, freq_low, freq_high):
    """正弦窓の周波数帯域通過マスク(gen_sin_bandpass)。**DC は左上 [0, 0]**(``apply_bandpass`` の既定 ``dc="corner"``)。"""
    H, W = shape
    fy = np.fft.fftfreq(H)[:, None]; fx = np.fft.fftfreq(W)[None, :]
    r = np.sqrt(fx ** 2 + fy ** 2)
    band = (r >= freq_low) & (r <= freq_high)
    out = np.zeros((H, W))
    span = max(freq_high - freq_low, 1e-6)
    out[band] = np.sin(np.pi * (r[band] - freq_low) / span)
    return out


def gen_std_bandpass(shape, freq_low, freq_high, order=2):
    """Butterworth 型の帯域通過マスク(gen_std_bandpass)。**DC は左上 [0, 0]**(``apply_bandpass`` の既定 ``dc="corner"``)。

    中心 D0 = (freq_low + freq_high)/2、幅 W = freq_high − freq_low の Gonzalez & Woods の式(帯域阻止フィルタ
    1/(1 + (D W/(D² − D0²))^(2 order)) を 1 から引いたもの)。利得は D0 で 1、DC で 0。利得 0.5 の周波数は
    √(D0² + W²/4) ± W/2 で、**freq_low / freq_high ちょうどではなく少し高い側**(帯域が狭いほど一致する。
    0.05–0.20 なら 0.071 と 0.221 cycles/px)。両端 a, b でちょうど 0.5 にするには
    freq_low = √(a b) − (b − a)/2、freq_high = √(a b) + (b − a)/2 を渡す。
    """
    H, W = shape
    fy = np.fft.fftfreq(H)[:, None]; fx = np.fft.fftfreq(W)[None, :]
    r = np.sqrt(fx ** 2 + fy ** 2) + 1e-12
    center = (freq_low + freq_high) / 2
    width = max(freq_high - freq_low, 1e-6)
    return 1.0 / (1.0 + ((r ** 2 - center ** 2) / (r * width)) ** (2 * order))


def apply_bandpass(image, mask, dc="corner"):
    """周波数マスクを画像に適用(FFT 領域フィルタ)(apply_bandpass)。

    ``dc`` はマスクの**直流成分の位置**: ``"corner"``(既定)= 左上 [0, 0](この module の ``gen_*_bandpass``・
    ``np.fft.fftfreq`` の並び)、``"center"`` = 中央(``hx_gen_lowpass`` / ``hx_gen_highpass`` / ``hx_gen_bandpass``・
    ``cx_fft`` の ``fftshift`` 済みの並び)。マスクの値だけからは規約を判定できない(左上規約の高域通過と中央規約の
    低域通過は同じ形)ので、取り違えると低域通過のつもりで高域だけが残り**黙って**間違う —— 明示させる。
    ★2026-10-07: 以前は ``dc`` が無く、中央規約のマスクを渡すと例外なく反転した結果を返した。形の違うマスクも
    broadcast で黙って通っていた → ValueError。
    """
    im = _img(image)
    m = np.asarray(mask)
    if dc not in ("corner", "center"):
        raise ValueError("apply_bandpass: dc must be 'corner' or 'center', got %r" % (dc,))
    if m.shape != im.shape:
        raise ValueError("apply_bandpass: mask shape %r != image shape %r" % (m.shape, im.shape))
    if dc == "center":
        m = np.fft.ifftshift(m)
    F = np.fft.fft2(im)
    return np.fft.ifft2(F * m).real


def convol_channels(image, filter_mask):
    """多チャネル画像を各チャネル畳み込み(convol_channels)。image=(H,W,C) or 2D。"""
    from scipy.ndimage import convolve
    im = _img(image); k = _img(filter_mask)
    if im.ndim == 2:
        return convolve(im, k, mode="reflect")
    return np.stack([convolve(im[..., c], k, mode="reflect") for c in range(im.shape[-1])], axis=-1)


def _aniso_diffuse(image, region, iterations, kappa, gamma):
    """region=True の画素だけを Perona-Malik 拡散で進める(``image`` の穴の中身から出発)。"""
    from backends_physics import _shift           # 縁は複製(反対側の縁を混ぜない)
    im = _img(image).copy(); m = np.asarray(region, bool)
    for _ in range(int(iterations)):
        dn = _shift(im, 1, 0) - im; ds = _shift(im, -1, 0) - im
        de = _shift(im, 0, 1) - im; dw = _shift(im, 0, -1) - im
        cn = np.exp(-(dn / kappa) ** 2); cs = np.exp(-(ds / kappa) ** 2)
        ce = np.exp(-(de / kappa) ** 2); cw = np.exp(-(dw / kappa) ** 2)
        upd = gamma * (cn * dn + cs * ds + ce * de + cw * dw)
        im = np.where(m, im + upd, im)
    return im


def inpainting_aniso(image, region, iterations=200, kappa=0.1, gamma=0.2):
    """異方性拡散(Perona-Malik)で欠損領域を修復(inpainting_aniso)。
    region=True の画素を周囲からエッジ保存拡散で埋める。

    穴はまず調和補間(``harmonic_interpolation``)で埋め、そこから ``iterations`` 回拡散する。穴に残っていた値から
    出発すると、周囲との差が ``kappa`` より十分大きいとき伝導率 exp(-(d/kappa)^2) がほぼ 0 で、何も流れ込まない。"""
    from filters_freq import harmonic_interpolation
    im = _img(image); m = np.broadcast_to(np.asarray(region, bool), im.shape)
    fill = harmonic_interpolation(im, m)
    if not m.any():
        return fill
    out = _aniso_diffuse(fill, m, iterations, kappa, gamma)
    # 元の中身が周囲に近く、そこから出発しても同じ答え(差が既知の画素の最大の絶対値の 1e-3 以下)になる呼び出しは、従来の値をそのまま返す。
    if np.abs(im - fill)[m].max() <= 3 * kappa:
        same = _aniso_diffuse(im, m, iterations, kappa, gamma)
        if not m.all() and np.abs(same - out).max() <= 1e-3 * np.abs(im[~m]).max():
            return same
    return out


def inpainting_ct(image, region, iterations=None):
    """コヒーレンス輸送に近い等方拡散インペイント(inpainting_ct)。
    穴を Laplace 拡散で埋める(境界条件保持)。"""
    # iterations 省略 = 最後まで埋める。数を渡すとその回数だけ拡散し、途中なら警告する。
    from filters_freq import _finish_harmonic
    finish = iterations is None; iterations = 300 if finish else iterations
    from filters_freq import _neighbour_mean
    im = _img(image).copy(); m = np.asarray(region, bool)
    for _ in range(int(iterations)):
        avg = _neighbour_mean(im)
        im = np.where(m, avg, im)
    return _finish_harmonic(im, m, "inpainting_ct", solve=finish)
