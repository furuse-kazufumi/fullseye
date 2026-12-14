"""accel_vol — 3D volume op の GPU 化(accel の 2D 版に対応する volume sort 版)。

進化 champion の vol_count / vol_denoise は **全段が volume op**(vol_median / vol_gaussian /
vol_erode / vol_dilate / vol_threshold)で、accel(2D)では 0% しか GPU に載らない。ここで
その 3D 版を torch(conv3d / max_pool3d / reflect pad)で実装し、この 2 champion を
0%→~100% GPU 化する(``accel_bridge`` が volume 区間を検出してここへ流す)。

honest parity gate: core(``ops.RT["vol_*"]`` = scipy.ndimage)と **interior <5e-3 一致**する
ものだけ載せる。border は reflect/pool 規約が scipy と端で違う(accel 2D と同根)。3D volume は
voxel 数が H×W×D と大きく、GPU の帯域が最も効く領域。

core 意味論(ops.py):
- vol_gaussian: ``ndimage.gaussian_filter(v, sigma=0.3+2.7*a)``(全軸同 σ、truncate=4.0)
- vol_median:   ``ndimage.median_filter(v, size=3)``(3³、a 非依存)
- vol_erode:    ``ndimage.grey_erosion(v, size=1+2*(1+int(a)))``(a<1 で 3³、a==1 で 5³)
- vol_dilate:   ``ndimage.grey_dilation(v, size=同上)``
- vol_threshold:``(v > a)``(→ 2 値 volume。bit 一致)
"""
from __future__ import annotations

import numpy as np
from accel_reflect import sym_idx as _sym_idx
from accel import prepare_host_input

try:
    import torch
    import torch.nn.functional as F
    _HAS_TORCH = True
except Exception:  # pragma: no cover
    _HAS_TORCH = False


def _to_vol_batch(vols, device, *, binary_entry=False):
    """list[(D,H,W)] -> (B,1,D,H,W) float32 tensor(float32 直積み=転送床を下げる)。"""
    first = np.asarray(vols[0])
    x = np.empty((len(vols),) + first.shape, dtype=np.float32)
    for k, volume in enumerate(vols):
        if np.shape(volume) != first.shape:
            raise ValueError("batch volumes must share one shape, got %r and %r" %
                             (first.shape, np.shape(volume)))
        x[k] = (prepare_host_input(volume, binary_entry=True)
                if binary_entry else volume)
    x = x[:, None]
    return torch.as_tensor(x, dtype=torch.float32, device=device)


def _from_vol_batch(t):
    return [a[0] for a in t.detach().cpu().numpy().astype(np.float64)]


def _gauss_kernel(sigma, device):
    r = max(1, int(4.0 * sigma + 0.5))               # scipy truncate=4.0
    x = torch.arange(-r, r + 1, dtype=torch.float32, device=device)
    k = torch.exp(-(x * x) / (2 * sigma * sigma))
    return k / k.sum()


def _sym_idx_legacy(n, r, device):
    """symmetric(半標本)反射 gather index。scipy.ndimage 既定 mode='reflect'(端複製)を
    torch で再現。torch の 'reflect' は端非複製の鏡映で別物。r>n でも周期 2n で正しく折る。"""
    j = torch.arange(-r, n + r, device=device)
    m = torch.remainder(j, 2 * n)
    return torch.where(m >= n, 2 * n - 1 - m, m)


def _sep_conv3d(t, k):
    """3 軸で分離可能 1D conv(symmetric パディング)。t=(B,1,D,H,W)。
    scipy gaussian_filter(mode='reflect'=symmetric)と bit 一致(全サイズ)。"""
    r = (k.numel() - 1) // 2
    for axis in range(3):                             # 0=D, 1=H, 2=W
        dim = 2 + axis
        t = t.index_select(dim, _sym_idx(t.shape[dim], r, t.device))
        shape = [1, 1, 1, 1, 1]
        shape[dim] = k.numel()
        t = F.conv3d(t, k.view(*shape))
    return t


def _pad_sym3(t, r):
    """Pad all three spatial axes with SciPy reflect indices.

    torch reflect padding excludes the edge voxel and rejects singleton axes.
    scipy.ndimage includes that voxel, so index padding is required for parity.
    """
    for axis in range(3):
        t = t.index_select(2 + axis, _sym_idx(t.shape[2 + axis], r, t.device))
    return t


def _vol_kmorph(a):
    return 1 + 2 * (1 + int(a))                       # core: 3(a<1) / 5(a==1)


# each: (batch tensor, a, b, device) -> batch tensor
def _vol_gaussian(t, a, b, dev):
    return _sep_conv3d(t, _gauss_kernel(0.3 + 2.7 * a, dev))


def _vol_median(t, a, b, dev):
    p = _pad_sym3(t, 1)
    D, H, W = t.shape[2], t.shape[3], t.shape[4]
    nb = [p[:, :, dz:dz + D, dy:dy + H, dx:dx + W]
          for dz in range(3) for dy in range(3) for dx in range(3)]
    return torch.stack(nb, dim=0).median(dim=0).values   # 3³=27 近傍の中央値


def _vol_erode(t, a, b, dev):
    k = _vol_kmorph(a)
    return -F.max_pool3d(-_pad_sym3(t, k // 2), k, stride=1, padding=0)


def _vol_dilate(t, a, b, dev):
    k = _vol_kmorph(a)
    return F.max_pool3d(_pad_sym3(t, k // 2), k, stride=1, padding=0)


def _vol_threshold(t, a, b, dev):
    return (t > a).float()


# ── 3D 領域(2値)モルフォロジ: conv3d カウント+閾値で ndimage.binary_* を bit 一致再現 ── #
# 2D region(accel.py)の voxel 版。cv2/HALCON が GPU で手薄な領域。
# footprint: ball(x²+y²+z²≤r²、skimage.morphology.ball と同式)or cross3d(6 近傍=
# generate_binary_structure(3,1))。dilation=(近傍カウント>0)、erosion=(カウント==footprint 和)。
def _ball_kernel(r, device):
    if r <= 0:
        return torch.ones(1, 1, 1, 1, 1, device=device)
    a = torch.arange(-r, r + 1, dtype=torch.float32, device=device)
    zz, yy, xx = torch.meshgrid(a, a, a, indexing="ij")
    return ((xx * xx + yy * yy + zz * zz) <= r * r).float().view(1, 1, 2 * r + 1, 2 * r + 1, 2 * r + 1)


def _cross3d_kernel(device):
    k = torch.zeros(3, 3, 3, dtype=torch.float32, device=device)
    k[1, 1, :] = 1; k[1, :, 1] = 1; k[:, 1, 1] = 1     # 中心 + 6 面近傍
    return k.view(1, 1, 3, 3, 3)


def _bin3(t):
    return (t > 0.5).float()


def _bdil3(x, fp):
    r = [s // 2 for s in fp.shape[2:]]
    c = F.conv3d(F.pad(x, (r[2], r[2], r[1], r[1], r[0], r[0])), fp)   # zero-pad=border_value 0
    return (c > 0.5).float()


def _ber3(x, fp):
    r = [s // 2 for s in fp.shape[2:]]
    c = F.conv3d(F.pad(x, (r[2], r[2], r[1], r[1], r[0], r[0])), fp)
    return (c >= float(fp.sum()) - 0.5).float()


def _rad3(a):
    return 1 + int(a * 3)                              # core _rad / _it 相当


def _vol_reg_dilate(t, a, b, dev):                     # cross 6 近傍 × iterations
    fp = _cross3d_kernel(dev); x = _bin3(t)
    for _ in range(_rad3(a)):
        x = _bdil3(x, fp)
    return x


def _vol_reg_erode(t, a, b, dev):
    fp = _cross3d_kernel(dev); x = _bin3(t)
    for _ in range(_rad3(a)):
        x = _ber3(x, fp)
    return x


def _vol_erosion_ball(t, a, b, dev):
    return _ber3(_bin3(t), _ball_kernel(_rad3(a), dev))


def _vol_dilation_ball(t, a, b, dev):
    return _bdil3(_bin3(t), _ball_kernel(_rad3(a), dev))


def _vol_opening_ball(t, a, b, dev):                   # erosion → dilation(ball 単回)
    fp = _ball_kernel(_rad3(a), dev)
    return _bdil3(_ber3(_bin3(t), fp), fp)


# vol accel op 名 -> (fn, 再現する core op 名)
VOL_ACCEL = {
    "vol_gaussian_g": (_vol_gaussian, "vol_gaussian"),
    "vol_median_g": (_vol_median, "vol_median"),
    "vol_erode_g": (_vol_erode, "vol_erode"),
    "vol_dilate_g": (_vol_dilate, "vol_dilate"),
    "vol_threshold_g": (_vol_threshold, "vol_threshold"),
    # 3D 領域(2値)モルフォロジ(ndimage.binary_* と bit 一致)。core 名は無い新規 3D op
    "vol_reg_dilate_g": (_vol_reg_dilate, "vol_reg_dilate"),
    "vol_reg_erode_g": (_vol_reg_erode, "vol_reg_erode"),
    "vol_erosion_ball_g": (_vol_erosion_ball, "vol_erosion_ball"),
    "vol_dilation_ball_g": (_vol_dilation_ball, "vol_dilation_ball"),
    "vol_opening_ball_g": (_vol_opening_ball, "vol_opening_ball"),
}

# float32 への変換で二値判定の境界を跨ぐ op は、CPU の float64 正本へ戻す。
# Predicate kernels whose float32 transfer can flip a boundary use the float64 CPU reference.
_PRECISION_SENSITIVE_CORES = frozenset(("vol_threshold",))

_BINARY_ENTRY_CORES = frozenset((
    "vol_reg_dilate", "vol_reg_erode", "vol_erosion_ball",
    "vol_dilation_ball", "vol_opening_ball",
))


def _binary_entry(name):
    """Return whether a volume registration needs host-side ``> 0.5``."""
    return VOL_ACCEL[name][1] in _BINARY_ENTRY_CORES


#: ``b > 0.5`` で端の扱い(``ops._border``)を選ぶ core volume op。kernel は reflect しか実装していない。
_B_BORDER_CORES = frozenset(("vol_gaussian",))


def _b_falls_back(name, a, b) -> bool:
    """volume accel op *name* が ``b`` の選んだ端の扱いを写せず、core に回すべきか(accel._b_falls_back の 3-D 版)。

    ★敵対的検証 2026-11-05 第 2 巡 T6 の兄弟: ``vol_gaussian_g`` は ``b`` を無視して reflect で畳み込み、
    ``b > 0.5`` で core との差が 0.42 あった。
    """
    row = VOL_ACCEL.get(name)
    if row is None or row[1] not in _B_BORDER_CORES:
        return False
    import ops
    return ops._border(b) != "reflect"


def _core_vol_batch(name, vols, a, b):
    import ops
    core = ops.RT[VOL_ACCEL[name][1]]
    return [np.clip(np.asarray(core(np.asarray(v, np.float64).copy(), a, b), np.float64), 0.0, 1.0)
            for v in vols]


def run_batch_vol(name, vols, a=0.5, b=0.4, device="cpu"):
    if VOL_ACCEL[name][1] in _PRECISION_SENSITIVE_CORES:
        return _core_vol_batch(name, vols, a, b)
    if _b_falls_back(name, a, b):
        return _core_vol_batch(name, vols, a, b)
    t = _to_vol_batch(vols, device, binary_entry=_binary_entry(name))
    return _from_vol_batch(VOL_ACCEL[name][0](t, a, b, device).clamp(0, 1))


def run_pipeline_vol(steps, vols, device="cpu"):
    """Run a resident 3-D pipeline with one transfer.

    CPU-faithful input predicates are guaranteed through each host-to-device
    transfer; float32 values produced between resident GPU stages are not
    promised to equal the CPU reference.
    """
    steps = list(steps)
    if not vols:
        return []
    if not steps:
        return list(vols)
    t = None
    for i, (name, a, b) in enumerate(steps):
        if VOL_ACCEL[name][1] in _PRECISION_SENSITIVE_CORES:
            source = vols if t is None else _from_vol_batch(t)
            result = _core_vol_batch(name, source, a, b)
            if i == len(steps) - 1:
                return result
            t = _to_vol_batch(result, device,
                              binary_entry=(i + 1 < len(steps)
                                            and _binary_entry(steps[i + 1][0])))
            continue
        if t is None:
            t = _to_vol_batch(vols, device, binary_entry=_binary_entry(name))
        if _b_falls_back(name, a, b):
            t = _to_vol_batch(_core_vol_batch(name, _from_vol_batch(t), a, b), device,
                              binary_entry=(i + 1 < len(steps)
                                            and _binary_entry(steps[i + 1][0])))
            continue
        t = VOL_ACCEL[name][0](t, a, b, device).clamp(0, 1)
    return _from_vol_batch(t)


# --------------------------------------------------------------------------- #
# parity gate: core(scipy.ndimage)との interior 一致を確認する CLI            #
# --------------------------------------------------------------------------- #
def _interior_max(ref, got, m=2):
    if ref.shape[0] > 2 * m:
        s = (slice(m, -m),) * ref.ndim
        return float(np.max(np.abs(ref[s] - got[s])))
    return float(np.max(np.abs(ref - got)))


def _op_margin(name, a):
    """faithful を測る interior margin。gaussian は端の reflect 規約差がカーネル半径ぶん
    内側まで届くので、その半径を除外する(median/morph/threshold は端 2px で十分)。"""
    if name == "vol_gaussian_g":
        sigma = 0.3 + 2.7 * a
        return max(2, int(4.0 * sigma + 0.5))        # = カーネル半径
    return 2


def main(device="cpu") -> int:
    import ops
    rng = np.random.default_rng(0)
    # 実 champion サイズ(32³)。小さすぎる volume だと大カーネル gaussian が端支配になる。
    vols = [np.clip(rng.random((32, 32, 32)), 0, 1) for _ in range(3)]
    print(f"=== accel_vol parity (device={device}, 32³, interior=端からカーネル半径除外) ===")
    ok = 0
    for name, (fn, core) in VOL_ACCEL.items():
        a, b = 0.53, 0.49
        m = _op_margin(name, a)
        got = run_batch_vol(name, vols, a, b, device)
        worst = 0.0
        for v, g in zip(vols, got):
            ref = np.clip(np.asarray(ops.RT[core](np.asarray(v, np.float64), a, b),
                                     np.float64), 0, 1)
            worst = max(worst, _interior_max(ref, np.asarray(g, np.float64), m))
        faithful = worst < 5e-3
        ok += faithful
        print(f"  {name:18s} <- {core:14s} interior_max(m={m:2d})={worst:.2e} "
              f"{'faithful' if faithful else 'DRIFT'}")
    print(f"faithful: {ok}/{len(VOL_ACCEL)}")
    return 0 if ok == len(VOL_ACCEL) else 1


if __name__ == "__main__":
    import sys
    dev = "cuda" if "--device" in sys.argv and "cuda" in sys.argv else "cpu"
    raise SystemExit(main(dev))
