"""周波数領域/畳み込み/復元フィルタ(HALCON "Filters" chapter の genuine 実装, numpy).

FFT 畳み込み・相関・位相相関・Wiener 復元・調和補間・PSF 生成・Gabor エネルギー。
image = 2D float64。
"""
from __future__ import annotations

import math

import numpy as np

from backend_safe import require_int_param, require_positive_finite
from backends_physics import _shift


def _img(a):
    return np.asarray(a, dtype=np.float64)


def _local_dft_allocation_bytes(shape, factor: int) -> int:
    """局所 DFT の一時領域を保守的に見積もる。Estimate local-DFT temporary bytes."""
    region_size = (3 * int(factor) + 1) // 2
    local_shape = tuple(1 if int(n) == 1 else region_size for n in shape)
    kernel_elements = sum(int(local) * int(n) for local, n in zip(local_shape, shape))
    local_elements = 1
    for n in local_shape:
        local_elements *= int(n)
    # kernel(float64) + 指数行列(exponent matrix, complex128) + 局所 complex 配列 2 本。
    return 24 * kernel_elements + 32 * local_elements


def convol_fft(image, filter_mask):
    """FFT による線形畳み込み(convol_fft)。

    :func:`convol_image` と違う点が 2 つある(奇数のカーネルで縁から離れた画素では一致する)。
    画像の外は 0 とみなすので縁が暗くなる(``convol_image`` は鏡映)。偶数 n のカーネルの原点は
    添字 n/2 - 1(``convol_image`` は n/2)なので、結果が 1 画素ずれる。
    """
    from scipy.signal import fftconvolve
    return fftconvolve(_img(image), _img(filter_mask), mode="same")


def convol_image(image, filter_mask):
    """境界は鏡映 ``reflect`` (2 1 | 1 2 3 4 5 | 5 4)。カーネルを使う空間畳み込み。

    :func:`convol_fft` とは縁の扱いと偶数カーネルの原点が違う。
    Spatial convolution uses ``reflect``, mirroring with the edge sample repeated.
    The origin index for an even kernel of length n is n/2.
    """
    from scipy.ndimage import convolve
    return convolve(_img(image), _img(filter_mask), mode="reflect")


def correlation_fft(image1, image2):
    """FFT による相互相関(correlation_fft)。"""
    a = _img(image1); b = _img(image2)
    F = np.fft.rfft2(a); G = np.fft.rfft2(b, s=a.shape)
    return np.fft.irfft2(F * np.conj(G), s=a.shape)


def phase_correlation_fft(image1, image2, window: str | None = "hann", whitening: float = 0.5):
    """位相相関で並進 (drow, dcol) を推定(phase_correlation_fft)。返りは image1 の image2 に対するずれ(整数画素)。

    相互パワースペクトル R = F·conj(G) を |R|^``whitening`` で割ってから逆変換し、最大の位置を読む。
    ``whitening`` = 1 は古典的な位相相関(全白色化)、0 は素の相互相関、既定 0.5 はその間。``window = "hann"``(既定)は
    平均を引いて 2 次元の Hann 窓を掛けてから変換する、``None`` は掛けない。

    ★既定を替えた理由(2026-10-06): 0.4.0 までの「窓なし + 全白色化」は、帯域の限られた像(地面・自然な写真のように
    高い周波数にほとんど信号の無い像)を **周期的でない切り出し** で比べると、信号の無い周波数のビン(切り出しの縁の
    不連続の漏れと丸め)が白色化で信号のあるビンと同じ重みになり、正しいずれでなく 0 の近く(例: 真 (−2, −5) に (1, 0))を
    返した。np.roll の周期的なずれでは厳密だったので、それだけの門では見えなかった。場面 6 種 × 60 通りのずれ(64 × 64)で、
    旧の既定は帯域の限られた切り出し 0 %・低域の切り出し 0 % の当たり、新しい既定はどの場面も 100 %(周期的なずれも 100 %)。
    窓だけでは直らない(白色化が主因)。旧の挙動は ``window=None, whitening=1.0``。
    **符号**: ``image2 = np.roll(image1, (dr, dc))`` のとき ``(row_shift, col_shift) = (−dr, −dc)``(image1 を image2 に
    重ねるのに要る移動)。``residue.crt_displacement(image0, image1)`` は**逆向き**(image0 から image1 への移動 ``+d``)
    なので、2 つを取り替えるときは符号を反転すること(``tests/test_displacement_sign_conventions.py`` が両方を固定)。
    **Raises** ValueError: 形が違う・2 次元でない、window の綴り違い、whitening が [0, 1] の外。"""
    a = _img(image1); b = _img(image2)
    if a.ndim != 2 or a.shape != b.shape:
        raise ValueError("phase_correlation_fft: image1 and image2 must be 2-D arrays of the same shape, got %s and %s" % (a.shape, b.shape))
    if window not in ("hann", None):
        raise ValueError("phase_correlation_fft: window must be 'hann' or None, got %r" % (window,))
    w = float(whitening) if not isinstance(whitening, bool) else float("nan")
    if not (0.0 <= w <= 1.0):
        raise ValueError("phase_correlation_fft: whitening must be in [0, 1], got %r" % (whitening,))
    if window == "hann":
        win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
        a = (a - a.mean()) * win
        b = (b - b.mean()) * win
    F = np.fft.fft2(a); G = np.fft.fft2(b)
    R = F * np.conj(G)
    if w > 0.0:
        R /= np.abs(R) ** w + 1e-12
    corr = np.fft.ifft2(R).real
    pk = np.unravel_index(np.argmax(corr), corr.shape)
    dr = pk[0] - (a.shape[0] if pk[0] > a.shape[0] // 2 else 0)
    dc = pk[1] - (a.shape[1] if pk[1] > a.shape[1] // 2 else 0)
    return {"row_shift": float(dr), "col_shift": float(dc),
            "peak": float(corr[pk]), "correlation": corr, "window": window, "whitening": w}


def phase_correlation_shift(image1, image2, window: str | None = "hann",
                            whitening: float = 0.5,
                            method: str = "upsample",
                            upsample_factor: int = 100) -> dict:
    """2 枚の画像の位置合わせに必要なサブピクセル移動量を位相限定相関で求める。

    The default ``method="upsample"`` refines the whitening-aware periodic
    FFT peak by evaluating a 1.5-pixel neighbourhood with a matrix-multiply
    local DFT using only NumPy (``upsample_factor=100`` by default).
    ``method="parabola"`` is faster, but its wrapped three-point parabola is
    biased about 0.166 px toward the integer grid. On the fixed 96x112 truth
    gates, parabola errors are 0.166 px (Hann) / 0.172 px (no window), versus
    0.010 px for upsampling with either window; upsampling is required to stay
    within 0.02 px and within 0.01 px of scikit-image when it is installed.
    The local DFT follows Guizar-Sicairos, Thurman & Fienup (2008), Optics
    Letters 33(2), 156-158, doi:10.1364/OL.33.000156. The sign convention is explicit: when
    ``image2 = shift(image1, d)``, the result is approximately ``-d``, so
    ``shift(image2, result)`` approximately equals ``image1``.
    Returns ``row_shift``/``col_shift`` (also ``dy``/``dx``), ``peak`` and
    ``peak_ratio`` (largest peak divided by the best peak outside its 3x3
    neighbourhood). Constant or relatively textureless inputs raise ``ValueError``.
    The local-DFT allocation is capped from the input size; the documented default
    factor 100 always fits, while a larger request that exceeds that cap raises
    ``ValueError`` before constructing a dense DFT matrix. 局所 DFT の確保量は入力
    サイズから上限を決め、上限超過は密行列を作る前に ``ValueError`` とする。
    """
    a = _img(image1); b = _img(image2)
    if (a.ndim == 2 and b.ndim == 2
            and (not np.all(np.isfinite(a)) or not np.all(np.isfinite(b)))):
        raise ValueError("phase_correlation_shift: images must contain only finite values")
    if method not in ("parabola", "upsample"):
        raise ValueError("phase_correlation_shift: method must be 'parabola' or 'upsample'")
    if isinstance(upsample_factor, bool) or not isinstance(upsample_factor, (int, np.integer)) or upsample_factor < 1:
        raise ValueError("phase_correlation_shift: upsample_factor must be a positive integer")
    def _relative_texture(im):
        scale = abs(float(np.mean(im))) + float(np.ptp(im))
        texture = float(np.std(im))
        return 0.0 if scale == 0.0 else texture / scale
    if a.ndim == 2:
        # 通常値は 1.2.9 と同じ計算だけを通す。有限な統計が overflow した時だけ
        # 最大絶対値で縮めて測り直す。Keep the ordinary path unchanged and retry
        # on a unit scale only when finite HDR statistics overflow.
        texture_a = _relative_texture(a)
        texture_b = _relative_texture(b)
        if not math.isfinite(texture_a) or not math.isfinite(texture_b):
            magnitude_a = max(abs(float(np.min(a))), abs(float(np.max(a))))
            magnitude_b = max(abs(float(np.min(b))), abs(float(np.max(b))))
            a = a / magnitude_a if magnitude_a > 0.0 else a
            b = b / magnitude_b if magnitude_b > 0.0 else b
            texture_a = _relative_texture(a)
            texture_b = _relative_texture(b)
        if texture_a <= 1e-12 or texture_b <= 1e-12:
            raise ValueError("phase_correlation_shift: images have no usable texture")
    base = phase_correlation_fft(a, b, window=window, whitening=whitening)
    corr = base["correlation"]
    iy, ix = np.unravel_index(np.argmax(corr), corr.shape)
    if method == "parabola":
        def _offset(vm, v0, vp):
            denom = vm - 2.0 * v0 + vp
            if denom == 0.0 or not np.isfinite(denom):
                return 0.0
            return float(np.clip(0.5 * (vm - vp) / denom, -0.5, 0.5))
        dy = float(base["row_shift"] + _offset(corr[(iy - 1) % corr.shape[0], ix],
                                                    corr[iy, ix], corr[(iy + 1) % corr.shape[0], ix]))
        dx = float(base["col_shift"] + _offset(corr[iy, (ix - 1) % corr.shape[1]],
                                                    corr[iy, ix], corr[iy, (ix + 1) % corr.shape[1]]))
    else:
        factor = int(upsample_factor)
        shifts = np.array([base["row_shift"], base["col_shift"]], dtype=float)
        if factor > 1:
            requested_bytes = _local_dft_allocation_bytes(a.shape, factor)
            allocation_limit = max(
                _local_dft_allocation_bytes(a.shape, 100),
                int(a.nbytes + b.nbytes),
            )
            if requested_bytes > allocation_limit:
                raise ValueError(
                    "phase_correlation_shift: upsample_factor=%d would require "
                    "approximately %d bytes of local-DFT temporaries; the limit for "
                    "input shape %s is %d bytes"
                    % (factor, requested_bytes, a.shape, allocation_limit)
                )
            shifts = np.round(shifts * factor) / factor
            region_size = (3 * factor + 1) // 2
            local_shape = tuple(1 if n == 1 else region_size for n in a.shape)
            dftshift = np.array(
                [0.0 if n == 1 else float(np.fix(region_size / 2.0)) for n in a.shape]
            )
            offsets = dftshift - shifts * factor
            aa, bb = a, b
            if window == "hann":
                win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
                aa, bb = (a - a.mean()) * win, (b - b.mean()) * win
            spectrum = np.fft.fft2(aa) * np.conj(np.fft.fft2(bb))
            if base["whitening"] > 0.0:
                spectrum /= np.abs(spectrum) ** base["whitening"] + 1e-12

            # Each axis is a dense DFT matrix; no padded full-frame FFT is made.
            data = spectrum.conj()
            for n_items, offset, local_size in reversed(
                    list(zip(data.shape, offsets, local_shape))):
                kernel = ((np.arange(local_size)[:, None] - offset)
                          * np.fft.fftfreq(n_items, d=factor))
                data = np.tensordot(np.exp(-2j * np.pi * kernel), data,
                                    axes=(1, -1))
            local_corr = data.conj()
            maxima = np.array(np.unravel_index(np.argmax(np.abs(local_corr)),
                                               local_corr.shape), dtype=float)
            shifts += (maxima - dftshift) / factor
        dy, dx = map(float, shifts)
    masked = corr.copy()
    for yy in ((iy - 1) % corr.shape[0], iy, (iy + 1) % corr.shape[0]):
        for xx in ((ix - 1) % corr.shape[1], ix, (ix + 1) % corr.shape[1]):
            masked[yy, xx] = -np.inf
    second = float(np.max(masked))
    ratio = float(base["peak"] / max(second, np.finfo(float).eps))
    return {"row_shift": dy, "col_shift": dx, "dy": dy, "dx": dx,
            "peak": base["peak"], "peak_ratio": ratio,
            "window": window, "whitening": base["whitening"], "method": method}


def gen_gauss_filter(sigma=1.0, size=None):
    """正規化 2D ガウスフィルタマスク(gen_gauss_filter)。

    sigma は有限な 0 以上、size は None/0 なら sigma から自動、それ以外は
    1 以上の整数。sigma=0 または数値計算が下位あふれした時は極限のデルタ核を返す。
    """
    s = require_positive_finite(sigma, "sigma", "gen_gauss_filter", allow_zero=True)
    if size:
        n = require_int_param(size, "size", "gen_gauss_filter", minimum=1)
    else:
        n = int(2 * np.ceil(3 * s) + 1)
    if s == 0.0:
        ax = np.arange(n) - (n - 1) / 2
        weights = np.isclose(np.abs(ax), np.abs(ax).min())
        line = weights.astype(np.float64) / weights.sum()
        return line[:, None] * line[None, :]
    ax = np.arange(n) - (n - 1) / 2
    with np.errstate(over="ignore", invalid="ignore", divide="ignore", under="ignore"):
        g = np.exp(-(ax[:, None] ** 2 + ax[None, :] ** 2) / (2 * s * s))
        total = g.sum()
    if not np.isfinite(g).all() or not np.isfinite(total) or total <= 0.0:
        weights = np.isclose(np.abs(ax), np.abs(ax).min())
        line = weights.astype(np.float64) / weights.sum()
        return line[:, None] * line[None, :]
    return g / total


def gen_mean_filter(size=3):
    """平均(box)フィルタマスク(gen_mean_filter)。

    size は 1 以上の整数。
    """
    n = require_int_param(size, "size", "gen_mean_filter", minimum=1)
    return np.ones((n, n)) / (n * n)


def gen_filter_mask(coeffs):
    """任意係数のフィルタマスクを生成(gen_filter_mask)。"""
    return _img(coeffs)


def gen_psf_motion(length=9, angle=0.0):
    """直線ブラー(モーション)PSF(gen_psf_motion)。

    length=0 はブレなしのデルタ。
    """
    L = int(require_positive_finite(length, "length", "gen_psf_motion", allow_zero=True))
    if L == 0:
        return np.array([[1.0]])
    psf = np.zeros((L, L))
    a = np.deg2rad(angle)
    c = (L - 1) / 2
    for t in np.linspace(-c, c, L * 4):
        r = int(round(c - t * np.sin(a))); col = int(round(c + t * np.cos(a)))
        if 0 <= r < L and 0 <= col < L:
            psf[r, col] = 1.0
    s = psf.sum()
    return psf / s if s > 0 else psf


def gen_psf_defocus(radius=3):
    """円形ボケ(デフォーカス)PSF(gen_psf_defocus)。

    radius は 0 以上の整数。
    """
    r = int(require_positive_finite(radius, "radius", "gen_psf_defocus", allow_zero=True)); n = 2 * r + 1
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    psf = (xx * xx + yy * yy <= r * r).astype(float)
    return psf / psf.sum()


def gen_savitzky_golay_filter(size=5, order=2, deriv=0):
    """Savitzky-Golay 平滑/微分 1D フィルタ係数(gen_savitzky_golay_filter)。"""
    from scipy.signal import savgol_coeffs
    return savgol_coeffs(int(size), int(order), deriv=int(deriv))


def wiener_filter(image, psf, noise=0.01):
    """Wiener デコンボリューション(wiener_filter)。

    ``psf`` は中央 ``((h-1)/2, (w-1)/2)`` を原点とする小さな核(``gen_psf_motion`` / ``gen_psf_defocus`` の並び)。
    結果は入力と同じ位置に出る(偶数寸法の核は中央が画素の間にあるので、そのぶん半画素ずれる)。
    """
    im = _img(image); h = _img(psf)
    if h.size == 0:
        raise ValueError("wiener_filter: psf must not be empty")
    H = np.fft.fft2(h, s=im.shape)
    # 核は [0, 0] から置かれるので、中央を原点へ**戻す**位相は正の符号(負だと同じだけ先へ送り、像がずれる)。
    row_phase = np.exp(2j * np.pi * np.fft.fftfreq(im.shape[0]) * ((h.shape[0] - 1) / 2))
    col_phase = np.exp(2j * np.pi * np.fft.fftfreq(im.shape[1]) * ((h.shape[1] - 1) / 2))
    H *= row_phase[:, None]
    H *= col_phase[None, :]
    Hn = H
    G = np.fft.fft2(im)
    W = np.conj(Hn) / (np.abs(Hn) ** 2 + float(noise))
    return np.fft.ifft2(G * W).real


def _neighbour_mean(im):
    """上下左右 4 画素の平均。画像の外は縁の画素で代える(``np.roll`` だと反対側の縁が混ざる)。"""
    return 0.25 * (_shift(im, -1, 0) + _shift(im, 1, 0) + _shift(im, 0, -1) + _shift(im, 0, 1))


def harmonic_interpolation(image, region):
    """穴(region=True)を Laplace 方程式(調和関数)で埋める(harmonic_interpolation)。"""
    im = _img(image).copy(); m = np.broadcast_to(np.asarray(region, bool), im.shape)
    if not m.any():
        return im
    for _ in range(500):
        avg = _neighbour_mean(im)
        new = np.where(m, avg, im)
        if np.abs(new - im)[m].max() < 1e-6:
            im = new; break
        im = new
    return _finish_harmonic(im, m, "harmonic_interpolation")


#: 直接法で解く穴の画素数の上限(100 万画素で約 10 秒・2 GB)。
_HARMONIC_DIRECT_MAX = 1_000_000


def _finish_harmonic(im, region, op, solve=True):
    """反復で埋めた穴を Laplace 方程式の解と比べ、既知の画素の最大の絶対値の 1e-3 より離れていれば解で置き換える。

    反復の必要回数は穴の幅の 2 乗で増えるので、固定回数では大きな穴に元の中身が残る。差が 1e-3(8 bit の 1/4 階調)
    以下なら ``im`` をそのまま返す。``solve=False`` は置き換えずに警告だけ出す。画像の外は縁の複製(流れ 0)。
    """
    import warnings
    from scipy import sparse
    from scipy.sparse.linalg import splu
    hole = np.broadcast_to(np.asarray(region, bool), im.shape)
    H, W = im.shape[:2]
    planes, holes = im.reshape(H, W, -1), hole.reshape(H, W, -1)
    out = planes.copy()
    for c in range(planes.shape[2]):
        p, h = planes[..., c], holes[..., c]
        r, q = np.nonzero(h)
        n = r.size
        if n == 0:
            continue
        if n == h.size or n > _HARMONIC_DIRECT_MAX:
            why = "no known pixel is left" if n == h.size else "the hole has more than %d pixels" % _HARMONIC_DIRECT_MAX
            warnings.warn("%s: the fill was not solved (%s); the old content of the hole may remain in the result"
                          % (op, why), RuntimeWarning, stacklevel=3)
            continue
        index = np.full((H, W), -1); index[r, q] = np.arange(n)
        degree, rhs, rows, cols = np.zeros(n), np.zeros(n), [], []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            rr, cc = r + dr, q + dc
            k = np.flatnonzero((rr >= 0) & (rr < H) & (cc >= 0) & (cc < W))
            j = index[rr[k], cc[k]]
            degree[k] += 1
            rows.append(k[j >= 0]); cols.append(j[j >= 0])
            k = k[j < 0]
            rhs[k] += p[rr[k], cc[k]]
        if not np.isfinite(rhs).all():
            continue                               # 既知の画素が NaN/Inf: 解は定まらない(従来どおり NaN が残る)
        rows, cols = np.concatenate(rows), np.concatenate(cols)
        A = sparse.diags(degree) - sparse.csr_matrix((np.ones(rows.size), (rows, cols)), shape=(n, n))
        u = splu(A.tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0,
                 options={"SymmetricMode": True}).solve(rhs)
        gap = np.abs(u - p[h]).max()
        if gap <= 1e-3 * float(np.abs(p[~h]).max()):
            continue
        if solve:
            out[..., c][h] = u
        else:
            warnings.warn("%s: the given number of iterations leaves the fill up to %.3g away from the finished one; "
                          "leave iterations out to get the finished fill" % (op, gap), RuntimeWarning, stacklevel=3)
    return out.reshape(im.shape)



def vector_field_length(vfield_row, vfield_col):
    """ベクトル場の各点の大きさ(vector_field_length)。"""
    return np.hypot(_img(vfield_row), _img(vfield_col))


def energy_gabor(image_real, image_imag):
    """Gabor 実/虚応答からエネルギー(振幅二乗)(energy_gabor)。"""
    return _img(image_real) ** 2 + _img(image_imag) ** 2


def gauss_distribution(sigma, n=256):
    """正規分布の確率密度テーブル(gauss_distribution)。ノイズモデル用。

    sigma は正の有限値、n は 2 以上の整数。sigma=0 は密度表ではないため拒否する。
    """
    s = require_positive_finite(sigma, "sigma", "gauss_distribution")
    count = require_int_param(n, "n", "gauss_distribution", minimum=2)
    with np.errstate(over="ignore", invalid="ignore", divide="ignore", under="ignore"):
        x = np.linspace(-4 * s, 4 * s, count)
        out = np.exp(-x ** 2 / (2 * s ** 2)) / (np.sqrt(2 * np.pi) * s)
    if not np.isfinite(out).all():
        raise ValueError("gauss_distribution: sigma is too small to represent a finite table")
    return out


def sp_distribution(p_salt=0.05, p_pepper=0.05, n=256):
    """salt-and-pepper ノイズ分布(両端に質量、中央一様)(sp_distribution)。

    p_salt/p_pepper は [0,1] 内で和が 1 以下、n は 2 以上の整数。HALCON の
    percent を渡す場合は /100 してから指定する。
    """
    try:
        salt = require_positive_finite(p_salt, "p_salt", "sp_distribution", allow_zero=True)
        pepper = require_positive_finite(p_pepper, "p_pepper", "sp_distribution", allow_zero=True)
    except ValueError as exc:
        raise ValueError(
            "sp_distribution: probabilities must be finite values in [0,1]; "
            "HALCON percent values must be divided by 100"
        ) from exc
    count = require_int_param(n, "n", "sp_distribution", minimum=2)
    if not (0.0 <= salt <= 1.0) or not (0.0 <= pepper <= 1.0):
        raise ValueError(
            "sp_distribution: probabilities must be in [0,1]; "
            "HALCON percent values must be divided by 100"
        )
    total = salt + pepper
    if total > 1.0 + 1e-12:
        raise ValueError(
            "sp_distribution: p_salt + p_pepper must be <= 1; "
            "HALCON percent values must be divided by 100"
        )
    if count == 2 and abs(total - 1.0) > 1e-12:
        raise ValueError("sp_distribution: n=2 requires p_salt + p_pepper == 1")
    # Keep the original left-associative expression for ordinary inputs so its
    # floating-point result remains bit-identical.
    central = max(0.0, (1.0 - salt - pepper) / (count - 2)) if count > 2 else 0.0
    d = np.full(count, central)
    d[0] = pepper; d[-1] = salt
    return d


def noise_distribution_mean(images):
    """複数観測から画素ごとノイズ標準偏差の平均を推定(noise_distribution_mean)。

    同じ場面の画像が 2 枚以上要る(1 枚ではばらつきが定義されない → ValueError)。少ない枚数の標本標準偏差は
    真の値より小さく出るので、不偏分散(n − 1)を使い、正規分布の係数 c4(n) = E[s]/σ で割って戻す。
    """
    stack = np.stack([np.asarray(im, float) for im in images], axis=0)
    n = stack.shape[0]
    if n < 2:
        raise ValueError("noise_distribution_mean: at least 2 images of the same scene are needed, got %d" % n)
    c4 = math.sqrt(2.0 / (n - 1)) * math.exp(math.lgamma(n / 2.0) - math.lgamma((n - 1) / 2.0))
    return float(stack.std(axis=0, ddof=1).mean() / c4)
