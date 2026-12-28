# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""imagedraw — 画像配列に直接マーカー/線/円/輪郭を焼き込むラスタ描画op(numpy)。

Fullseye の既定の描画モデルは HALCON 流(``gen_*_xld`` で図形ジオメトリを作り、
Studio の ``dev_display`` でビューに重ね描き)。本モジュールはそれと相補的に、
**ピクセルバッファへ直接アノテーションを焼く** cv2.line/circle/drawMarker 相当を
純 numpy で提供する。対応点(ランドマーク)の可視化、デバッグオーバーレイ、教材
図の生成に使う(:mod:`imagemorph` の対応点を描くのに便利)。

規約(imagemorph と同じ): 画像は (H,W) か (H,W,C)、値域 [0,1] の float。点は
(x,y) ピクセル座標。全 draw_* は **入力を破壊せず新しい配列を返す**。color は
グレースケールならスカラ、カラーなら長さ C のシーケンス(スカラなら全チャンネル同値)。
色の長さがチャンネル数より短ければ **先頭の channel だけを塗り、残り(RGBA の
alpha 等)は触らない**(2026-09-03 まではゼロ埋めされ、RGB 色で描くと alpha が
0 = 透明になっていた)。

## 画面外の座標と線幅の定義(2026-09-03 に明文化)

* **画面外にはみ出す線は Liang–Barsky で画素枠 ``[-0.5, W-0.5]×[-0.5, H-0.5]`` に
  クリップ**し、枠内の区間だけを描く。丸めて枠を越えたサンプルは捨てる。以前は
  画面外のサンプルを枠の縁に **クランプ**していたため、角を横切る線が L 字型に
  なり、完全に画面外の線でも縁に画素が点いた(draw_polyline / draw_contour /
  draw_markers も同じ経路)。破線の位相は **クリップ前の元の線分**の弧長で数える
  ので、枠で切っても模様はずれない。
* サンプル数は ``ceil(max(|dx|,|dy|)) + 1``(小数端点でも 8 連結が途切れない。
  以前は ``int()`` で切り捨てていたため ``(0.4,2)→(2.3,2)`` の中央画素が抜けた)。
* **線幅 ``width``**: 奇数 ``w`` は 1 px 線を半径 ``(w-1)/2`` の菱形(4 連結 dilation
  ``(w-1)/2`` 回)で太らせる ―― 軸平行線で厳密に ``w`` 画素。偶数 ``w`` は
  ``w-1`` の菱形にさらに 2×2 の dilation を掛け、軸平行線で厳密に ``w`` 画素
  (画素中心に対して対称にはできないので **−x / −y 側(上・左)に半画素ぶん寄る**)。
  以前は偶数幅が ``w+1`` 画素になっていた(``width=2`` で 3 行)。奇数幅の出力は
  ビット不変。斜め線の垂直方向の厚みは菱形ゆえ ``w`` より薄くなる(近似)。

## 描画状態と線種(:mod:`drawstyle`)

``style=`` に :class:`drawstyle.DrawStyle` を渡すと、色・線幅・線種・塗りをまとめて
指定できる。``style`` を渡さなければ **従来と 1 ビットも変わらない**(白・幅 1・実線)::

    from drawstyle import DrawStyle
    img = draw_polyline(img, pts, style=DrawStyle(color="wrong", line_style="dashed"))

``with drawstyle.draw_style(...)`` ブロックの中でも既定が差し替わる。装置グローバルな
可変状態を持たない理由は :mod:`drawstyle` の docstring を参照(図の再現性のため)。

``color=`` は float(グレー)/ RGB 三つ組 / :mod:`palette` の役割名(``"wrong"`` 等)
のいずれでもよい。個別引数(``color`` / ``width``)は ``style`` より優先する。

## 破線の位相をどう決めたか

破線・点線の位相は **折れ線の弧長にそって連続**する ―― 頂点でリセットしない。
閉じた折れ線では終点→始点の閉じ辺も同じ弧長の続きとして描き、**継ぎ目でパターンが
きれいに合うことは保証しない**(合わせるには周長をパターン周期の整数倍に丸める必要が
あり、それは指定した画素長を勝手に変えることになる)。

頂点でリセットしない理由は美観ではなく **正しさ**: XLD 輪郭のように 1–2 画素ごとに
頂点がある点列で位相をリセットすると、各辺が必ずパターンの先頭(= 点灯)から始まる
ので、破線を指定したのに実線が出る。実測(半径 15・60 頂点の円輪郭、``dashed`` =
``[10,5]``): 実線 96 画素に対し、頂点リセット方式は 96 画素(点灯率 100 % = 実線と
区別がつかない)、弧長連続方式は 66 画素(68.8 %、パターン比 10/15 = 66.7 % 付近)。
(2026-09-03 のサンプル数切り上げ修正前は 59 / 59 / 41 画素 —— 輪郭自体が途切れていた。)
"""
from __future__ import annotations

import native_kernels
import numpy as np
from lazy_scipy import ndimage

import backend_safe as _bs
import drawstyle
from drawstyle import DrawStyle

__all__ = [
    "draw_line",
    "draw_polyline",
    "draw_circle",
    "draw_markers",
    "draw_contour",
    "new_canvas",
]


class _Keep:
    """「引数が渡されなかった」ことを表す番兵(``None`` は正当な値になりうるため)。"""

    def __repr__(self):
        return "<from style>"


_KEEP = _Keep()


def _prep(img):
    scaled = _bs._picture_0_1(img)
    a = np.asarray(scaled)
    if a.ndim not in (2, 3):
        raise ValueError(f"img must be (H,W) or (H,W,C) (got: {a.shape})")
    if a.size == 0 or a.shape[0] == 0 or a.shape[1] == 0:
        raise ValueError("img is empty")
    # 新規出力へ直接クリップ。一時変換済みなら再利用する。
    # Clip directly into the result, reusing an owned conversion where available.
    converted = np.asarray(a, dtype=np.float64)
    _bs._warn_if_0_255("drawing on a picture", scaled)
    owned = scaled is not img or converted is not a
    return np.clip(converted, 0.0, 1.0, out=converted if owned else None)


def _color_for(a, color):
    """画像 ``a`` に塗る色ベクトルを返す。

    グレー画像ならスカラ(カラー指定は平均)。カラー画像ではスカラなら全チャンネル
    同値、シーケンスなら **与えられた長さのまま**(チャンネル数で切り詰めるだけ)
    返す ―― 足りない分をゼロ埋めしない。塗る側(:func:`_paint`)が先頭 ``len(c)``
    チャンネルだけを書き、残り(RGBA の alpha 等)は元の値を保つ。
    """
    if a.ndim == 2:
        return float(color if np.isscalar(color) else np.mean(color))
    c = np.asarray(color, dtype=np.float64)
    if c.ndim == 0:
        c = np.full(a.shape[2], float(c))
    return c[: a.shape[2]]


def _paint(a, mask, color):
    """``mask`` の画素に色を塗る(与えられたチャンネルだけ。alpha 等は不変)。"""
    c = _color_for(a, color)
    if a.ndim == 2:
        a[mask] = c
    else:
        a[mask, : len(c)] = c
    return a


def _dilate(mask, width):
    """1 px マスクを線幅 ``width`` に太らせる(定義はモジュール docstring)。

    奇数 w: 半径 (w-1)/2 の菱形(従来どおり)。偶数 w: (w-1) の菱形 + 2×2 dilation
    で軸平行線が厳密に w 画素(−x/−y 側に半画素寄る)。
    """
    w = int(round(width))
    if w <= 1:
        return mask
    out = mask
    r = (w - 1) // 2
    if r >= 1:
        out = ndimage.binary_dilation(out, iterations=r)
    if w % 2 == 0:
        out = ndimage.binary_dilation(out, structure=np.ones((2, 2), dtype=bool))
    return out


def _apply(a, mask, color, width):
    return _paint(a, _dilate(mask, width), color)


def _settle(color, width, style):
    """(color, width, style) を解決して ``(色, 線幅, パターン, style)`` を返す。

    優先順は **個別引数 > 渡された style > ``with draw_style`` の周囲スタイル >
    従来の既定(白・幅 1・実線)**。周囲スタイルが無く style も渡されなければ、
    従来と同じ値がそのまま流れる(= ビット不変)。
    """
    st = style if style is not None else drawstyle.current_style()
    if st is not None and not isinstance(st, DrawStyle):
        raise ValueError(f"style must be a DrawStyle, got {type(st).__name__}")
    scheme = "okabe_ito" if st is None else st.scheme
    col = (1.0 if st is None else st.color) if color is _KEEP else color
    wid = (1 if st is None else st.width) if width is _KEEP else width
    pattern = None if st is None else st.pattern()
    return drawstyle.resolve_color(col, scheme), drawstyle.check_width(wid), pattern, st


def _clip_segment(x0, y0, x1, y1, W, H):
    """Liang–Barsky: 線分 p0→p1 のうち画素枠 ``[-0.5, W-0.5]×[-0.5, H-0.5]`` に
    入るパラメータ区間 ``(t0, t1)`` を返す。完全に枠外なら ``None``。"""
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 + 0.5), (dx, W - 0.5 - x0), (-dy, y0 + 0.5), (dy, H - 0.5 - y0)):
        if p == 0.0:
            if q < 0.0:
                return None                       # 枠と平行で外側
            continue
        r = q / p
        if p < 0.0:
            if r > t1:
                return None
            if r > t0:
                t0 = r
        else:
            if r < t0:
                return None
            if r < t1:
                t1 = r
    return t0, t1


def _segment_samples(shape, p0, p1):
    """線分 p0→p1 を 8 連結でサンプルし、枠内に落ちる ``(xi, yi, t)`` を返す。

    サンプル格子は **クリップ前の元の線分**に固定する(``n = ceil(max(|dx|,|dy|))+1``
    等間隔、``t = k/(n-1)``)。Liang–Barsky は枠内に入る ``k`` の範囲を絞るためだけに
    使うので、結果は「線全体を描いてから枠で切り抜いた」ものとビット一致し、
    座標が巨大でも生成するサンプル数は枠内の長さで抑えられる。クリップ点から
    サンプルし直すと、枠の縁(±0.5)に乗った半端な座標が偶数丸めで階段状にずれる
    ので、そうしない。

    ``t`` は元の線分上のパラメータ(0=p0, 1=p1)。破線の位相計算はこれに線分長を
    掛けた弧長を使うので、枠で切られても模様は連続する。
    """
    H, W = shape
    x0, y0 = float(p0[0]), float(p0[1])
    x1, y1 = float(p1[0]), float(p1[1])
    empty = (np.zeros(0, dtype=int), np.zeros(0, dtype=int), np.zeros(0, dtype=np.float64))
    clip = _clip_segment(x0, y0, x1, y1, W, H)
    if clip is None:
        return empty
    t0, t1 = clip
    dx, dy = x1 - x0, y1 - y0
    steps = int(np.ceil(max(abs(dx), abs(dy))))          # = n - 1
    if steps < 1:
        t = np.zeros(1)
    else:
        k0 = max(int(np.floor(t0 * steps)), 0)            # 枠内区間を挟む格子点
        k1 = min(int(np.ceil(t1 * steps)), steps)
        if k1 < k0:
            return empty
        t = np.arange(k0, k1 + 1, dtype=np.float64) / steps
    xi = np.round(x0 + t * dx).astype(int)
    yi = np.round(y0 + t * dy).astype(int)
    keep = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)   # 枠の縁で丸めが越えた分を捨てる
    return xi[keep], yi[keep], t[keep]


def _line_mask(shape, p0, p1):
    """(x0,y0)-(x1,y1) を結ぶ直線の 1px マスク(枠外はクリップ、クランプしない)。"""
    xi, yi, _ = _segment_samples(shape, p0, p1)
    m = np.zeros(shape, dtype=bool)
    m[yi, xi] = True
    return m


def _phase_on(s, pattern):
    """弧長 ``s``(画素)の各要素がパターンの「点灯」区間に入るか。

    パターンは ``(on, off, on, off, ...)`` の画素長。周期 ``sum(pattern)`` で巻き、
    偶数番目の run(0, 2, ...)を点灯とする。

    run の境界にちょうど乗ったサンプルは **次の run** に入れる。判定前に周期の
    1e-9 倍だけ進めるのは、弧長が ``t * 線分長`` の積で出るため境界値が
    13.999999999 のように揺れ、点灯/消灯が浮動小数の最下位ビットで入れ替わるのを
    止めるため(実測: 長さ 140 の水平線に ``[7,7]`` を引くと、この補正なしでは
    点灯 69 画素・補正ありで閉形式どおりの 71 画素)。
    """
    pat = np.asarray(pattern, dtype=np.float64)
    period = float(pat.sum())
    edges = np.concatenate([[0.0], np.cumsum(pat)])
    phase = np.mod(np.asarray(s, dtype=np.float64) + period * 1e-9, period)
    idx = np.clip(np.searchsorted(edges, phase, side="right") - 1, 0, pat.size - 1)
    return (idx % 2) == 0


def _polyline_points(points, closed):
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if pts.shape[0] < 2:
        raise ValueError("polyline requires at least 2 points")
    return np.vstack((pts, pts[0])) if closed else pts


def _polyline_samples(shape, seq, pattern):
    """元画像上の画素座標を列挙する / Yield stroke pixels in the original image frame."""
    s0 = 0.0
    for p, q in zip(seq[:-1], seq[1:]):
        xi, yi, t = _segment_samples(shape, p, q)
        if pattern is not None:
            seg = float(np.hypot(*(q - p)))
            if t.size:
                on = _phase_on(s0 + t * seg, pattern)
                xi, yi = xi[on], yi[on]
            s0 += seg
        yield xi, yi


def _polyline_mask(shape, points, closed, pattern=None):
    """画像全体のマスク / Full-image mask for strokes spanning the image."""
    seq = _polyline_points(points, closed)
    if pattern is None:
        found = native_kernels.try_lists("polyline", [seq], shape, shape)
        if found is not None:
            return found != 0
    m = np.zeros(shape, dtype=bool)
    for xi, yi in _polyline_samples(shape, seq, pattern):
        m[yi, xi] = True
    return m


def _apply_samples(a, samples, color, width):
    """サンプルと線幅が届く範囲だけ塗る / Paint in the padded bounds of the samples."""
    pixels = [(x, y) for x, y in samples if x.size]
    if not pixels:
        return a
    x, y = (np.concatenate(axis) for axis in zip(*pixels)) if len(pixels) > 1 else pixels[0]
    w = int(round(width))
    if w <= 1:
        # マスク不要の細線 / A one-pixel stroke needs only direct indexing.
        c = _color_for(a, color)
        if a.ndim == 2:
            a[y, x] = c
        else:
            a[y, x, :len(c)] = c
        return a
    lo, hi = w // 2, (w - 1) // 2
    x0, x1 = max(0, int(x.min()) - lo), min(a.shape[1], int(x.max()) + hi + 1)
    y0, y1 = max(0, int(y.min()) - lo), min(a.shape[0], int(y.max()) + hi + 1)
    m = np.zeros((y1 - y0, x1 - x0), dtype=bool)
    m[y - y0, x - x0] = True
    _apply(a[y0:y1, x0:x1], m, color, width)
    return a


def _draw_polyline(a, points, closed, color, width, pattern):
    seq = _polyline_points(points, closed)
    h, w = a.shape[:2]
    if pattern is None:
        # 画面を覆う輪郭では既存のネイティブ経路を使う。
        # Keep the native route for contours whose vertices already cover the image bounds.
        x, y = seq.T
        if ((0 <= x.min() <= 0.5 and w - 1.5 <= x.max() <= w - 1)
                and (0 <= y.min() <= 0.5 and h - 1.5 <= y.max() <= h - 1)):
            return _apply(a, _polyline_mask((h, w), seq, False), color, width)
    return _apply_samples(a, _polyline_samples((h, w), seq, pattern), color, width)


def new_canvas(shape, color=_KEEP, style=None):
    """背景色つきの空キャンバスを作る(HALCON の ``set_draw`` + 塗り潰しに当たる下地)。

    Args:
        shape: ``(H, W)`` か ``(H, W, C)``。``(H, W)`` に RGB 色を渡すと ``(H, W, 3)``
            を返す(色の長さがチャンネル数を決める)。
        color: 背景色。float / RGB 三つ組 / :mod:`palette` の役割名。既定は 0.0(黒)。
        style: :class:`drawstyle.DrawStyle`。``color`` 未指定ならこのスタイルの
            **塗り色**(``fill_color`` が無ければ ``color``)を背景に使う。

    Returns:
        ``[0,1]`` にクリップした float64 配列。

    Raises ValueError: shape の次元が 2/3 でない、寸法が 1 未満か整数でない、
        チャンネル数が 1 未満、色が不正。
    """
    st = style if style is not None else drawstyle.current_style()
    if st is not None and not isinstance(st, DrawStyle):
        raise ValueError(f"style must be a DrawStyle, got {type(st).__name__}")
    if color is _KEEP:
        col = 0.0 if st is None else st.interior_color()
    else:
        col = drawstyle.resolve_color(color, "okabe_ito" if st is None else st.scheme)
    dims = tuple(shape)
    if len(dims) not in (2, 3):
        raise ValueError(f"shape must be (H,W) or (H,W,C) (got: {dims})")
    for v in dims:
        if isinstance(v, bool) or not float(v).is_integer() or int(v) < 1:
            raise ValueError(f"shape entries must be integers >= 1 (got: {dims})")
    H, W = int(dims[0]), int(dims[1])
    if len(dims) == 3:
        a = np.zeros((H, W, int(dims[2])), dtype=np.float64)
    elif np.isscalar(col):
        a = np.zeros((H, W), dtype=np.float64)
    else:
        a = np.zeros((H, W, len(col)), dtype=np.float64)
    # 与えられたチャンネルだけ塗る(RGB 色を (H,W,4) に敷くと alpha は 0 のまま)
    _paint(a, np.ones((H, W), dtype=bool), col)
    return np.clip(a, 0.0, 1.0)


def draw_line(img, p0, p1, color=_KEEP, width=_KEEP, style=None):
    """(x,y)=p0 から p1 へ太さ width の直線を描く。

    ``style`` の ``line_style`` が実線以外なら破線で描く(位相は始点から弧長で進む)。
    """
    a = _prep(img)
    col, wid, pattern, _ = _settle(color, width, style)
    if pattern is None:
        xi, yi, _ = _segment_samples(a.shape[:2], p0, p1)
        return _apply_samples(a, [(xi, yi)], col, wid)
    return _draw_polyline(a, [p0, p1], False, col, wid, pattern)


def draw_polyline(img, points, color=_KEEP, width=_KEEP, closed=False, style=None):
    """点列 (N,2) を結ぶ折れ線を描く(closed=True で始点に戻る=多角形)。

    破線の位相は頂点をまたいで連続する(モジュール docstring「破線の位相」参照)。
    """
    a = _prep(img)
    col, wid, pattern, _ = _settle(color, width, style)
    return _draw_polyline(a, points, closed, col, wid, pattern)


def _contour_box_area(shape, points, width):
    """線幅を含む画面内の輪郭範囲 / Clipped bounding box area including the stroke width."""
    h, w = shape
    x, y = points.T
    x0, x1 = max(0, round(float(x.min()))), min(w - 1, round(float(x.max())))
    y0, y1 = max(0, round(float(y.min()))), min(h - 1, round(float(y.max())))
    if x0 > x1 or y0 > y1:
        return 0
    lo, hi = width // 2, (width - 1) // 2
    return ((min(w, x1 + hi + 1) - max(0, x0 - lo))
            * (min(h, y1 + hi + 1) - max(0, y0 - lo)))


def draw_contour(img, contour, color=_KEEP, width=_KEEP, style=None):
    """XLD 輪郭 ``{cs:[Nx2 (row,col),...]}`` または (N,2) 配列を閉じて描く。

    XLD 輪郭は (row,col) 順なので (x,y)=(col,row) に変換して描画する。
    破線の位相は輪郭ごとに 0 から始まり、その輪郭の中では弧長で連続する
    (輪郭は独立した図形なので、前の輪郭の位相を引きずらせない)。
    """
    a = _prep(img)
    col, wid, pattern, _ = _settle(color, width, style)
    is_xld = isinstance(contour, dict)
    arrs = contour.get("cs", []) if is_xld else [contour]
    paths = []
    shape = a.shape[:2]
    frame_area = shape[0] * shape[1]
    box_area = 0
    for arr in arrs:
        p = np.asarray(arr, dtype=np.float64).reshape(-1, 2)
        if p.shape[0] < 2:
            continue
        p = p[:, ::-1] if is_xld else p
        paths.append(p)
        if box_area <= frame_area:
            box_area += (_contour_box_area(shape, p, int(round(wid)))
                         if np.isfinite(p).all() else frame_area + 1)
    if box_area > frame_area:
        # 局所範囲の合計が一画面を超えたら膨張は一度だけ / Dilate once when the tiles cost more than one frame.
        mask = np.zeros(shape, dtype=bool)
        for p in paths:
            mask |= _polyline_mask(shape, p, True, pattern)
        return _apply(a, mask, col, wid)
    for p in paths:
        _draw_polyline(a, p, True, col, wid, pattern)
    return a


def draw_circle(img, center, radius, color=_KEEP, width=_KEEP, fill=_KEEP, style=None):
    """中心 (x,y)・半径 radius の円(fill=True で塗り潰し)。

    ``fill`` を省略すると ``style.draw``(``"margin"`` / ``"fill"``、HALCON の
    ``set_draw`` 相当)に従う。``style.fill_color`` を指定した塗り潰しでは
    **内部を塗り色・縁を線色**で描く(塗りと輪郭の色を分けられる)。
    ``line_style`` は輪郭に効き、位相は θ=atan2(y-cy, x-cx) 増加方向の弧長
    ``r·θ`` で進む(継ぎ目 θ=0 でパターンが合うことは保証しない)。
    """
    a = _prep(img)
    col, wid, pattern, st = _settle(color, width, style)
    do_fill = ((st is not None and st.draw == "fill") if fill is _KEEP else bool(fill))
    _draw_circle(a, center, radius, col, wid, do_fill, pattern, st)
    return a


def _pixel_window(shape, x0, x1, y0, y1):
    """整数画素を含むクリップ済み範囲 / Clipped slices enclosing the pixel centres."""
    h, w = shape
    return (slice(int(np.clip(np.floor(y0), 0, h)), int(np.clip(np.ceil(y1) + 1, 0, h))),
            slice(int(np.clip(np.floor(x0), 0, w)), int(np.clip(np.ceil(x1) + 1, 0, w))))


def _circle_window(shape, cx, cy, extent):
    """丸め誤差を見込んだ円の範囲 / Circular bounds with room for rounding."""
    if all(abs(v) < 2.0**50 for v in (cx, cy, extent)):
        return _pixel_window(shape, cx - extent - 1, cx + extent + 1,
                             cy - extent - 1, cy + extent + 1)
    return slice(0, shape[0]), slice(0, shape[1])


def _draw_circle(a, center, radius, col, wid, do_fill, pattern, st):
    cx, cy = float(center[0]), float(center[1])
    # 距離と同じ倍精度で範囲を計算 / Compute the bounds in the same double precision as the distances.
    if isinstance(radius, np.ndarray) and radius.ndim == 0:
        radius = radius[()]
    if isinstance(radius, (np.float16, np.float32)):
        radius = float(radius)
    outline = not do_fill or (st is not None and st.fill_color is not None)
    half_width = max(0.6, wid / 2.0)
    extent = radius + half_width if outline else radius
    rows, cols = _circle_window(a.shape[:2], cx, cy, extent)
    tile = a[rows, cols]
    yy, xx = np.ogrid[rows, cols]
    d = np.hypot(xx - cx, yy - cy)
    if do_fill:
        _paint(tile, d <= radius, col if st is None else st.interior_color())
        if not outline:
            return tile
    m = np.abs(d - radius) <= half_width
    if pattern is not None:
        s = np.mod(np.arctan2(yy - cy, xx - cx), 2.0 * np.pi) * max(float(radius), 1e-9)
        m &= _phase_on(s, pattern)
    _paint(tile, m, col)
    return tile


def draw_markers(img, points, color=_KEEP, size=4, shape="cross", width=_KEEP, style=None):
    """点列 (N,2) の各点にマーカーを描く。shape='cross'|'square'|'dot'。

    マーカーは ``style`` の色と線幅に従うが、**``line_style`` は無視して常に実線**で
    描く。マーカーは記号であって線ではなく、パターン周期がマーカー寸法より長いと
    「置いた場所によってマーカーが丸ごと消える」からで、消えたことは図を見るまで
    分からない(:mod:`palette` の ``ROLE_MARKERS`` と同じ発想 ―― 記号は必ず出す)。
    """
    a = _prep(img)
    col, wid, _pattern, st = _settle(color, width, style)
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    solid = None if st is None else st.with_(line_style="solid")
    if shape == "dot":
        previous = None
        for x, y in pts:
            if previous is not None:
                # 次の点の前に前の点をクリップ / Clip pixels from the previous dot before painting the next.
                if np.any(previous > 2.0):
                    _bs._warn_if_0_255("drawing on a picture", a)
                np.clip(previous, 0.0, 1.0, out=previous)
            previous = _draw_circle(a, (x, y), size, col, wid, True, None, solid)
        return a
    for x, y in pts:
        if shape == "cross":
            for p, q in (((x - size, y), (x + size, y)), ((x, y - size), (x, y + size))):
                xi, yi, _ = _segment_samples(a.shape[:2], p, q)
                _apply_samples(a, [(xi, yi)], col, wid)
        elif shape == "square":
            _draw_polyline(a, [(x - size, y - size), (x + size, y - size),
                               (x + size, y + size), (x - size, y + size)], True, col, wid, None)
        else:
            raise ValueError(f"shape must be 'cross'|'square'|'dot' (got: {shape!r})")
    return a
