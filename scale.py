"""Independent haloed tiles for measured 2-D operators / 実測済みの二次元演算をハロー付きで分割。

Use :func:`scale_class` to check eligibility and :func:`tiled.tile_info` for the
required halo. Use :func:`tiled.run_tiled` for operators that need global passes,
running sums, or aligned patch origins.

分割の可否は :func:`scale_class`、必要なハローは :func:`tiled.tile_info` で確認できる。
全体統計・累積和・原点の整列が必要な演算には :func:`tiled.run_tiled` を使う。
"""
from __future__ import annotations

import os

import numpy as np


def scale_class(op) -> dict:
    """Classify a registered operator or name for independent haloed tiling.

    Returns ``class``, ``tile_safe`` and ``reason``. A safe operator still needs
    the measured halo and a supported border setting.

    登録演算または名前を分類し、分類・分割の可否・理由を返す。
    分割可能な演算でも、実測済みのハローと対応する境界設定が必要。
    """
    import api

    name = op if isinstance(op, str) else getattr(op, "name", None)
    registered = api.find_op(name)
    if registered is None or (not isinstance(op, str) and registered is not op):
        return {"class": "global", "tile_safe": False, "reason": "operator is not registered"}
    info, cls, reason = _scale_info(registered)
    return {"class": cls, "tile_safe": reason is None,
            "reason": reason or f"local operator with a halo of at least {info['reach']} pixels"}


def _scale_info(op):
    """Use the measured tiling recipe / 実測済みの分割条件を使う。"""
    import ops
    from tiled import tile_info

    info = tile_info(op.name)
    if ops.RT.get(op.name) is not op.fn:
        return info, "global", "the registered implementation was replaced"
    if info["reason"]:
        cls = {"frequency": "memory_bound", "geometry": "cv2_limited"}.get(op.category, "global")
        return info, cls, info["reason"]
    if info["strips"]:
        return info, "global", "running sums carry across tiles; use fullseye.run_tiled"
    if info["tile_class"] != "exact" or info["statistics"]:
        return info, "global_reduce", "needs whole-image statistics; use fullseye.run_tiled"
    if info["align"] != 1:
        return info, "global", "patch origins must be aligned; use fullseye.run_tiled"
    return info, "compute_bound" if op.name in {"bilateral", "median"} else "tile_safe", None


def _checked_op(fn, image, a, b, halo, where, trusted_callable):
    """Check the actual callable against the measurement / 呼び出し先を測定結果と照合する。"""
    import api
    import ops
    from tiled import TilingError

    for op in ops.REGISTRY:
        if fn is op.fn or fn is ops.RT.get(op.name):
            info, _, reason = _scale_info(op)
            if reason is None:
                _, sb = api._check_call_args(image, op.name, a, b, "raise")
                if info["wraps"] and ops._border(sb) == "wrap":
                    reason = "periodic borders read the opposite edge; use a non-periodic border"
                elif halo < info["reach"]:
                    reason = f"halo {halo} is too small; need at least {info['reach']} pixels"
            if reason:
                raise TilingError(f"{where}: {op.name} cannot run in independent tiles: {reason}")
            return op
    if not (trusted_callable and callable(fn)):
        raise TilingError(f"{where}: callable is not measured; custom functions require trusted_callable=True")
    return None


def _source(img, op, where):
    """Check the measured image domain / 実測対象の画像形式を確認する。"""
    import api

    api._refuse_masked(img, where)
    src = np.asarray(img)
    if op is not None and (src.ndim != 2 or src.dtype.kind not in "buif"):
        raise ValueError(f"{where}: {op.name} expects a real numeric 2-D image")
    if src.ndim < 2 or 0 in src.shape:
        raise ValueError(f"{where}: expected a non-empty image")
    return src


def _check_tile_halo(tile, halo, op):
    """Validate integer tile and halo sizes / タイル幅とハロー幅が整数か検査する。"""
    try:
        t, h = int(tile), int(halo)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(
            "%s: tile must be an integer >= 1 and halo must be an integer >= 0" % op
        ) from None
    if t != tile or t < 1:
        raise ValueError("%s: tile must be an integer >= 1, got %r" % (op, tile))
    if h != halo or h < 0:
        raise ValueError("%s: halo must be an integer >= 0, got %r" % (op, halo))
    return t, h


def process_tiled(fn, img, a=0.5, b=0.5, tile=1024, halo=16, *, trusted_callable=False):
    """Apply a measured operator to independent haloed tiles of a finite 2-D image.

    Pass the registered function (for example ``ops.RT["gaussian"]``) and at least
    the halo from ``tiled.tile_info``. Each tile is evaluated in float64 and only its
    core is copied out. For a custom function with ``trusted_callable=True``, the
    caller certifies the halo, numerical agreement and shape preservation.

    有限値の二次元画像をハロー付きで分割し、登録済みの関数を適用する。各タイルは
    float64 で計算し、中央部だけを書き出す。独自関数に ``trusted_callable=True`` を
    指定する場合、必要なハロー・数値の一致・形状の維持は呼び出し側が保証する。
    """
    where = "process_tiled"
    tile, halo = _check_tile_halo(tile, halo, where)
    op = _checked_op(fn, img, a, b, halo, where, trusted_callable)
    src = _source(img, op, where)
    return _process(fn, src, a, b, tile, halo, op)


def tiling_error(fn, img, a=0.5, b=0.5, tile=64, halo=16):
    """Measure naive tiling drift / 分割を試し、全体処理との最大絶対差を測る。

    This diagnostic deliberately tries unverified functions so it can expose
    differences. 未検証の関数も試し、分割で答えが変わる事例を調べる。
    """
    where = "tiling_error"
    tile, halo = _check_tile_halo(tile, halo, where)
    src = np.asarray(_source(img, None, where), dtype=np.float64)
    whole = np.asarray(fn(src.copy(), a, b), np.float64)
    cut = _process(fn, src, a, b, tile, halo, None)
    return float(np.max(np.abs(whole - cut)))


def _tile_specs(H, W, tile, halo):
    """Yield the core and patch bounds / タイル本体とハロー付き領域の座標を返す。"""
    t, h = _check_tile_halo(tile, halo, "_tile_specs")

    def window(lo, hi, size):
        # 境界の細いタイルにも窓全体を入れる。Fit a full window even in a thin edge tile.
        start, stop = max(0, lo - h), min(size, hi + h)
        need = min(size, 2 * h + 1)
        start = max(0, min(start, stop - need))
        return start, max(stop, min(size, start + need))

    def specs():
        for y0 in range(0, H, t):
            y1 = min(y0 + t, H)
            ey0, ey1 = window(y0, y1, H)
            for x0 in range(0, W, t):
                x1 = min(x0 + t, W)
                ex0, ex1 = window(x0, x1, W)
                yield y0, y1, x0, x1, ey0, ey1, ex0, ex1

    return specs()


def _run_tile(fn, src, dst, spec, a, b, op):
    """Read and evaluate a patch and write its core / ハロー付き領域を評価して中央部を書き出す。"""
    from backend_safe import current_op, strict_mode
    from tiled import TilingError

    y0, y1, x0, x1, ey0, ey1, ex0, ex1 = spec
    patch = np.array(src[ey0:ey1, ex0:ex1], dtype=np.float64, order="C", copy=True)
    if op is None:
        result = np.asarray(fn(patch, a, b))
    else:
        if not np.isfinite(patch).all():
            raise TilingError(f"{op.name}: input contains NaN or infinity")
        with current_op(op.name), strict_mode():
            result = np.asarray(fn(patch, a, b))
    if result.shape != patch.shape or result.dtype.kind not in "buif":
        raise TilingError("tile function must return a real numeric array of the same shape")
    core = result[y0 - ey0:y1 - ey0, x0 - ex0:x1 - ex0]
    cast = core.astype(dst.dtype, copy=False)
    if op is not None and core.dtype != dst.dtype and not np.array_equal(cast, core):
        raise TilingError(f"{op.name}: output dtype {dst.dtype} cannot hold the tile values exactly")
    dst[y0:y1, x0:x1] = cast


def _write_tiles(fn, src, dst, a, b, tile, halo, op, workers):
    """Dispatch disjoint cores / 重ならないタイル本体を処理する。"""
    from tiled import _for_each

    height, width = src.shape[:2]
    specs = _tile_specs(height, width, tile, halo)
    count = ((height + tile - 1) // tile) * ((width + tile - 1) // tile)
    cpus = os.cpu_count() or 1
    threads = max(1, min(count, cpus, cpus if workers is None else int(workers)))
    _for_each(specs, lambda spec: _run_tile(fn, src, dst, spec, a, b, op), threads)


def _process(fn, src, a, b, tile, halo, op, workers=1):
    """Allocate the in-memory result / メモリ内の出力を確保する。"""
    dst = np.empty(src.shape, dtype=np.float64)
    _write_tiles(fn, src, dst, a, b, tile, halo, op, workers)
    return dst


def process_tiled_mt(fn, img, a=0.5, b=0.5, tile=1024, halo=16, workers=None, *, trusted_callable=False):
    """Run :func:`process_tiled` with independent tiles scheduled in parallel.

    :func:`process_tiled` と同じ条件で、独立したタイルを並列処理する。
    """
    where = "process_tiled_mt"
    tile, halo = _check_tile_halo(tile, halo, where)
    op = _checked_op(fn, img, a, b, halo, where, trusted_callable)
    src = _source(img, op, where)
    return _process(fn, src, a, b, tile, halo, op, workers)


def open_memmap(path, shape=None, dtype=np.float64, mode="r+"):
    """Open (or create) an on-disk ``.npy`` array as a memory-map — the array is
    read/written in pages from disk, never fully resident in RAM.

    ``mode='w+'`` creates a new file (give ``shape`` + ``dtype``); ``'r'``/``'r+'``
    open an existing one (the ``.npy`` header supplies shape/dtype). The storage
    backing :func:`process_tiled_memmap` for images larger than memory."""
    from numpy.lib.format import open_memmap as _om
    if mode == "w+":
        if shape is None:
            raise ValueError("mode 'w+' needs a shape")
        return _om(path, mode="w+", dtype=np.dtype(dtype), shape=tuple(shape))
    return _om(path, mode=mode)


def process_tiled_memmap(fn, src, dst, a=0.5, b=0.5, tile=1024, halo=16, workers=1, *, trusted_callable=False):
    """Run :func:`process_tiled` from and to a memmap (array or ``.npy`` path).

    Return the flushed destination. An error during evaluation can leave a
    partial result in the destination.

    メモリマップ（配列または ``.npy`` のパス）を使ってタイル処理し、書き出した
    出力を返す。演算中にエラーが出た場合、出力に途中結果が残ることがある。
    """
    from tiled import _check_output

    where = "process_tiled_memmap"
    tile, halo = _check_tile_halo(tile, halo, where)
    op = _checked_op(fn, src, a, b, halo, where, trusted_callable)
    _check_output(src, dst)
    source = _source(open_memmap(src, mode="r") if isinstance(src, str) else src, op, where)
    target = open_memmap(dst, shape=source.shape, dtype=np.float64, mode="w+") if isinstance(dst, str) else dst
    if target.shape != source.shape:
        raise ValueError(f"{where}: destination shape must match the source")
    _write_tiles(fn, source, target, a, b, tile, halo, op, workers)
    if hasattr(target, "flush"):
        target.flush()
    return target
