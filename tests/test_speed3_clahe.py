import numpy as np
from ops import _clip_limit_cdf
from speed3_support import check_registry, rank_cases


def old_impl(v, a, b):
    nb = 2 + int(a * 3)
    H, W = v.shape
    x = np.clip(np.asarray(v, np.float64), 0, 1)
    # clip limit を「その領域の全画素数に対する割合」で持つ。
    #   b=1 -> 256**0 = 1.0 (きっかり) -> climit = n -> どのビンも超えられない = 素の AHE
    #   b=0 -> 256**-1 = 1/256        -> climit = 平均カウント -> 完全平坦 = 強調ゼロ
    # b=1 で climit が n と **厳密に**一致するようこの形で書く(倍率を掛けてから
    # 256 で割ると丸めで n をわずかに下回り、定数タイルで余計な再配分が起きる)。
    clip_frac = 256.0 ** (float(np.clip(b, 0.0, 1.0)) - 1.0)
    ys = np.linspace(0, H, nb + 1).astype(int)
    xs = np.linspace(0, W, nb + 1).astype(int)
    cy = (ys[:-1] + ys[1:]) / 2.0                       # tile centres (pixel coords)
    cx = (xs[:-1] + xs[1:]) / 2.0
    edges = np.linspace(0.0, 1.0, 257)
    mids = (edges[:-1] + edges[1:]) / 2.0

    # Global CDF: the fallback map for degenerate (empty) tiles, which linspace
    # can produce when nb exceeds the image side.
    ghist, _ = np.histogram(x, 256, (0, 1))
    gcdf = _clip_limit_cdf(ghist, clip_frac * float(x.size))

    cdfs = np.empty((nb, nb, 256), np.float64)          # per-tile tone maps at bin mids
    for i in range(nb):
        for j in range(nb):
            blk = x[ys[i]:ys[i + 1], xs[j]:xs[j + 1]]
            if blk.size:
                hist, _ = np.histogram(blk, 256, (0, 1))
                # clip limit はタイルの画素数に対する割合(b=1 で blk.size = 切り取り無効)
                cdfs[i, j] = _clip_limit_cdf(hist, clip_frac * float(blk.size))
            else:
                cdfs[i, j] = gcdf

    def _tent(centers, n):
        """Clamped bilinear (tent) weights, one (n,) vector per tile; sums to 1."""
        pos = np.arange(n, dtype=np.float64)
        ws = []
        for i in range(len(centers)):
            w = np.zeros(n)
            if i > 0:
                gap = max(centers[i] - centers[i - 1], 1e-12)
                m = (pos >= centers[i - 1]) & (pos < centers[i])
                w[m] = (pos[m] - centers[i - 1]) / gap
            if i < len(centers) - 1:
                gap = max(centers[i + 1] - centers[i], 1e-12)
                m = (pos >= centers[i]) & (pos <= centers[i + 1])
                w[m] = np.minimum(1.0, (centers[i + 1] - pos[m]) / gap)
            else:
                w[pos >= centers[i]] = 1.0
            if i == 0:
                w[pos <= centers[0]] = 1.0
            ws.append(w)
        return ws

    wy, wx = _tent(cy, H), _tent(cx, W)
    out = np.zeros_like(x)
    for i in range(nb):
        ri = np.nonzero(wy[i] > 0)[0]
        if ri.size == 0:
            continue
        r0, r1 = int(ri[0]), int(ri[-1]) + 1            # tent support is contiguous
        for j in range(nb):
            ci = np.nonzero(wx[j] > 0)[0]
            if ci.size == 0:
                continue
            c0, c1 = int(ci[0]), int(ci[-1]) + 1
            sub = x[r0:r1, c0:c1]
            mapped = np.interp(sub.ravel(), mids, cdfs[i, j]).reshape(sub.shape)
            out[r0:r1, c0:c1] += (wy[i][r0:r1, None] * wx[j][None, c0:c1]) * mapped
    return np.clip(out, 0.0, 1.0)


def test_clahe_matches_original():
    cases = list(rank_cases())
    check_registry("clahe", old_impl, cases)
    check_registry("clahe", old_impl, cases[:4], pipeline=True)
