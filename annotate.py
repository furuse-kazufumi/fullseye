# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""annotate — 図注(figure annotation)の層。図に「意味」を焼き込む op。

## なぜ op にするのか

この repo は 141 点の図を持っているが、その図を作る 6 本の生成器
(``tools/gen_*_gallery.py`` ほか)は、**同じものを何度も手書き**していた。
実測(``grep "def _" tools/gen_*.py`` の重複数):

    _font 16 / _to_u8 11 / _text 7 / _canvas 6 / _fill 5 / _cmap 4 /
    _fit 3 / _dashed 3 / _legend 2 / _label 2 / _panel 2

つまり「文字の下敷き」「矢印」「凡例の箱」「カラーバー」「目盛り」「拡大の
差し込み」「マスクの重ね」「パネルの枠」が、生成器ごとに別実装で散らばって
いた。**同じコードが複数の生成器にあるのは、op にすべきという証拠**なので、
ここに 1 か所へ集める。

## 三つの規律

1. **色は自分で選ばない** — ``color=`` は :mod:`palette` の**役割名**
   (``"right"``/``"wrong"``/``"neutral"``/``"emphasis"``/``"baseline"``/
   ``"reference"``)を文字列で受ける。生の RGB も受けるが、図のコードは
   役割で指すのが本筋(既定の scheme は Okabe–Ito)。

2. **文字は幅を測ってから描く** — 入り切らないなら**縮めて収める**か、
   収まらなければ**例外**。黙って切るのは禁止。機械検査は文字切れを検出
   できない(壊れていない画像として通ってしまう)ので、ここで止めるしかない。
   実際この repo で文字切れが 6 件出ている。

3. **低レベルの線引きは :mod:`imagedraw` を呼ぶ** — 線の描き方を二重に
   持たない。線種(破線・点線)の引数が増えたときに追従できるよう、
   ``style=`` に渡された辞書は **そのまま ``imagedraw`` へ素通し**する
   (``annotate`` 側は中身を解釈しない)。

## 規約(imagedraw / imagemorph と同じ)

* 画像は ``(H,W)`` か ``(H,W,C)``、値域 [0,1] の float。
* **点は (x,y) = (col,row)**、**矩形は (x,y,w,h) で (x,y) は左上**。
  row は下向きなので、``y`` が増えると画面では**下**へ動く。
  (データ座標を使う :func:`axes_transform` だけが上向き ``y`` を扱い、
  その反転はここで 1 か所に閉じ込めてある。)
* 全 op は**入力を破壊せず新しい配列を返す**。
* **決定的** — 乱数もタイムスタンプも使わない。同じ入力・同じフォントなら
  同じバイト列。フォントは ``font_path=`` を明示すれば機械間でも一致する
  (省略時は環境にある候補から**固定順**で選ぶ)。

  フォントが 1 つも見つからなければ Pillow の既定フォントに落ちる ―― ただし
  **落ちても版が壊れない**のは、この層が字幅を決め打ちの係数ではなく
  ``textlength`` の実測で決めているから(生成器のいくつかは「1 文字 3.2 px」の
  ような定数で位置を決めていて、フォントが変わると静かにずれる)。
  日本語が豆腐になるのは環境の問題なので、機械間で絵を一致させたい用途では
  ``font_path=`` を必ず渡すこと。

## 依存

numpy + scipy(+ 文字を描く op だけ Pillow)。**matplotlib は使わない** ――
だから軸・目盛り・格子・折れ線を描くのもこの層の仕事
(:func:`axes_transform` / :func:`axes_frame` / :func:`grid_lines` /
:func:`ticks` / :func:`plot_series`)。
"""
from __future__ import annotations

import functools
import math
import warnings

import numpy as np
from backend_safe import require_finite, require_int_param, require_positive_finite

import backend_safe as _bs
import imagedraw
import palette

__all__ = [
    # 文字
    "measure_text", "text_box",
    # 指し示す
    "arrow", "leader_line", "label_points", "crosshair",
    # 図の備品
    "legend_box", "color_bar", "scale_bar",
    # グラフ(matplotlib を使わない)
    "axes_transform", "data_to_pixel", "nice_ticks",
    "axes_frame", "grid_lines", "ticks", "plot_series",
    # 重ね
    "overlay_mask", "overlay_labels",
    # 組み立て
    "zoom_inset", "compare_frame", "panel_grid",
    # 図形
    "rounded_rect", "filled_polygon", "arc", "ellipse",
    # 学術図の作法(2026-09-03): 引き出し線 / 番号 + 凡例 / 寸法 / 角度 /
    # 切りのよいスケールバー / 方位 / 隅の拡大 / 輪郭 / 経路文字 / 色分け /
    # パネル文字 / 図の組版。``*_layout`` は幾何だけを table で返す
    "annotate_leader_layout", "annotate_leader",
    "annotate_markers", "annotate_legend",
    "annotate_dimension_layout", "annotate_dimension",
    "annotate_angle_layout", "annotate_angle",
    "annotate_scale_bar_layout", "annotate_scale_bar",
    "annotate_orientation",
    "annotate_inset_layout", "annotate_inset",
    "annotate_outline_layout", "annotate_outline",
    "annotate_text_path_layout", "annotate_text_path",
    "annotate_table_layout", "annotate_table",
    "annotate_invert_visibility", "annotate_invert", "annotate_invert_path",
    "annotate_colorbar",
    "annotate_panel_label",
    "annotate_figure_grid_layout", "annotate_figure_grid",
]

#: フォント候補。**固定順**で探すので、同じ機械なら同じフォントが選ばれる
#: (機械をまたいでバイト一致させたいときは ``font_path=`` を明示する)。
#: 日本語を含むラベルがあるので CJK を持つものを先に置く。
FONT_CANDIDATES = (
    r"C:\Windows\Fonts\meiryo.ttc",
    r"C:\Windows\Fonts\YuGothM.ttc",
    r"C:\Windows\Fonts\msgothic.ttc",
    # Linux: CJK を持つものを**先に**並べる。素の ubuntu には CJK フォントが
    # 1 つも入っていないことがある(2026-09-05 実測: `fc-list :lang=ja` が空で、
    # DejaVuSans しか無かった)。パッケージ名は fonts-noto-cjk / fonts-ipafont-gothic /
    # fonts-vlgothic / fonts-takao-gothic。
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKjp-Regular.otf",
    "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf",
    "/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf",
    "/usr/share/fonts/truetype/vlgothic/VL-Gothic-Regular.ttf",
    "/usr/share/fonts/truetype/takao-gothic/TakaoPGothic.ttf",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    # CJK を持たない最後の受け皿。ここに落ちると日本語は**豆腐**になるので、
    # `_require_glyphs` が描画前に止める。
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)

#: :data:`FONT_CANDIDATES` の最初のフォントに字が無い文字列のときだけ探す、**追加**の候補(固定順)。
#: 韓国語・簡体字・デーヴァナーガリー・記号(≤ ≥ ⌀ など)を持つものを並べる。最初のフォントで描ける
#: 文字列には使わないので、これまで描けていた文字列の見た目は変わらない(描けずに例外だった物だけが描ける)。
FONT_FALLBACKS = (
    r"C:\Windows\Fonts\malgun.ttf",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msjh.ttc",
    r"C:\Windows\Fonts\Nirmala.ttc",
    r"C:\Windows\Fonts\Nirmala.ttf",
    r"C:\Windows\Fonts\seguisym.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/truetype/unfonts-core/UnDotum.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/System/Library/Fonts/Kohinoor.ttc",
    "/System/Library/Fonts/Apple Symbols.ttf",
)

#: :func:`text_box` の既定の下敷き色(暗い板)と文字色。役割色ではないのは、
#: 「板」と「文字」は図の**意味**ではなく**読ませるための地と図**だから。
_PLATE_RGB = (0.05, 0.05, 0.08)
_INK_RGB = (0.94, 0.94, 0.96)

#: 文字と、その下に実際に出る色との最小コントラスト比(WCAG の式)。
#: 既定を 2.0 にしてあるのは「読めない」を捕まえるためで、装飾の禁止では
#: ない。背景と同化した文字は**例外なく黙って消える**ので機械では気づけない。
DEFAULT_MIN_CONTRAST = 2.0

_ANCHORS = ("lt", "ct", "rt", "lm", "cm", "rm", "lb", "cb", "rb")


# ------------------------------------------------------------------ #
# 下ごしらえ(fail-closed)
# ------------------------------------------------------------------ #

def _prep(img):
    """画像を float64 [0,1] の複製にする。非有限は**黙って直さず例外**。

    Raises ValueError: 次元・空・非有限。
    """
    if np.iscomplexobj(img):
        raise ValueError("img must be a real-valued array")
    try:
        require_finite(img, "annotate: img")
    except ValueError as exc:
        raise ValueError("annotate: img contains non-finite values") from exc
    img = _bs._picture_0_1(img)                   # ★2026-12-25: a camera picture of 0..255 was clipped to white
    a = np.array(img, dtype=np.float64)
    if a.ndim not in (2, 3):
        raise ValueError(f"img must be (H,W) or (H,W,C) (got: {a.shape})")
    if a.size == 0 or a.shape[0] == 0 or a.shape[1] == 0:
        raise ValueError("img is empty")
    if a.ndim == 3 and a.shape[2] not in (1, 3, 4):
        raise ValueError(f"img channels must be 1, 3 or 4 (got: {a.shape[2]})")
    if not np.all(np.isfinite(a)):
        n = int(np.count_nonzero(~np.isfinite(a)))
        raise ValueError(
            f"img holds {n} non-finite value(s); NaN drawn as black looks like a dark "
            "region in the figure and nobody notices — fix the data, not the picture")
    _bs._warn_if_0_255("drawing on a picture", img)
    return np.clip(a, 0.0, 1.0)


def _finite(name, *vals):
    for v in vals:
        if not np.all(np.isfinite(np.asarray(v, dtype=np.float64))):
            raise ValueError(f"{name} must be finite (got: {v!r})")


def _rgb(color, scheme="okabe_ito"):
    """``color`` を RGB float [0,1] の三つ組にする。

    文字列は :mod:`palette` の**役割名**として解決する(未知なら ValueError)。
    数値/シーケンスはそのまま(長さ 1 は灰色として 3 本に展開)。
    """
    if isinstance(color, str):
        return tuple(float(c) for c in palette.role_color(color, scheme))
    c = np.asarray(color, dtype=np.float64).ravel()
    if c.size == 1:
        c = np.repeat(c, 3)
    if c.size < 3:
        raise ValueError(f"color needs 1 or >=3 components (got: {c.size})")
    if not np.all(np.isfinite(c)):
        raise ValueError(f"color must be finite (got: {color!r})")
    if np.any(c < 0.0) or np.any(c > 1.0):
        raise ValueError(f"color components must be within [0,1] (got: {color!r})")
    return tuple(float(v) for v in c[:3])


def _channel_color(a, color, scheme="okabe_ito"):
    """画像のチャンネル数に合わせた描画色。

    グレースケール(``(H,W)``)では :mod:`imagedraw` と同じ **平均**で 1 値に
    落とす(同じ色指定が両モジュールで同じ濃さになるように)。
    """
    rgb = _rgb(color, scheme)
    if a.ndim == 2:
        return float(np.mean(rgb))
    c = a.shape[2]
    if c == 1:
        return np.array([np.mean(rgb)], dtype=np.float64)
    if c == 3:
        return np.asarray(rgb, dtype=np.float64)
    return np.asarray(tuple(rgb) + (1.0,) * (c - 3), dtype=np.float64)[:c]


def _srgb_linear(x):
    """sRGB の逆ガンマ(配列可)。**この曲線はここ 1 か所**。

    輝度の式が 2 つに増えると、片方だけ直した日に「文字は読めるのに反転色は
    消える」のような、原因の判らない食い違いが出る。
    """
    c = np.asarray(x, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _relative_luminance(rgb):
    """WCAG の相対輝度(sRGB 逆ガンマつき)。"""
    out = 0.0
    for c, w in zip(rgb, (0.2126, 0.7152, 0.0722)):
        out += w * float(_srgb_linear(float(c)))
    return out


def _luma_field(a):
    """画像の WCAG 相対輝度 ``(H,W)``(sRGB の伝達関数を外した線形の輝度)。

    グレースケール ``(H,W)`` / ``(H,W,1)`` は **sRGB で符号化された灰**
    ``(v, v, v)`` として扱い、伝達関数を外した ``srgb_to_linear(v)`` を返す
    (値そのものではない: 0.5 → 0.214。RGB ``(0.5, 0.5, 0.5)`` と同じ値になる)。
    3 チャンネルは ``0.2126 R + 0.7152 G + 0.0722 B``(各チャンネルを線形化してから)。
    4 チャンネル以上は先頭 3 本を RGB とみなす(α は輝度に混ぜない)。

    ★2026-11-05(敵対的検証 第 2 巡 K8): docstring が「グレースケールはその値を
    輝度そのもの」と書いていたが、実装は以前から線形化していた。実装の方が WCAG の
    定義(RGB と灰で同じ輝度)に合っているので、直したのは文書。
    """
    lin = _srgb_linear(a)
    if a.ndim == 2:
        return lin
    if a.shape[2] == 1:
        return lin[..., 0]
    return np.tensordot(lin[..., :3], np.array([0.2126, 0.7152, 0.0722]), axes=([2], [0]))


def _contrast_field(a, b):
    """画素ごとの WCAG コントラスト比 ``(H,W)`` ∈ [1, 21]。"""
    la, lb = _luma_field(a), _luma_field(b)
    return (np.maximum(la, lb) + 0.05) / (np.minimum(la, lb) + 0.05)


def _contrast_ratio(rgb_a, rgb_b):
    """WCAG のコントラスト比 (L1+0.05)/(L2+0.05) ∈ [1, 21]。"""
    la, lb = _relative_luminance(rgb_a), _relative_luminance(rgb_b)
    hi, lo = (la, lb) if la >= lb else (lb, la)
    return (hi + 0.05) / (lo + 0.05)


def _style(style, width=None):
    """``imagedraw`` へ**素通し**する追加引数。中身は解釈しない。

    線種(破線・点線)の引数が ``imagedraw`` 側に増えたとき、この層を
    変更せずに ``style={"dash": (6, 3)}`` のように渡せる。
    """
    if style is None:
        kw = {}
    elif isinstance(style, dict):
        kw = dict(style)
    else:
        raise ValueError(f"style must be a dict of imagedraw keyword arguments (got: {type(style).__name__})")
    for k in kw:
        if not isinstance(k, str):
            raise ValueError(f"style keys must be strings (got: {k!r})")
    if "color" in kw:
        raise ValueError("style must not carry 'color' — pass color= so the palette role is resolved")
    if width is not None:
        kw.setdefault("width", int(width))
    return kw


def _rect(rect, name="rect"):
    """``(x,y,w,h)`` を検算して int 四つ組にする。w/h は正でなければならない。"""
    r = np.asarray(rect, dtype=np.float64).ravel()
    if r.size != 4:
        raise ValueError(f"{name} must be (x, y, w, h) (got {r.size} values)")
    _finite(name, r)
    x, y, w, h = (int(round(v)) for v in r)
    if w <= 0 or h <= 0:
        raise ValueError(f"{name} width/height must be positive (got: w={w}, h={h})")
    return x, y, w, h


def _check_inside(a, rect, name="rect", what="rectangle"):
    """矩形が画像の中に完全に収まっていることを確認する(はみ出しは例外)。"""
    H, W = a.shape[:2]
    x, y, w, h = rect
    over = []
    if x < 0:
        over.append(f"left by {-x}px")
    if y < 0:
        over.append(f"top by {-y}px")
    if x + w > W:
        over.append(f"right by {x + w - W}px")
    if y + h > H:
        over.append(f"bottom by {y + h - H}px")
    if over:
        raise ValueError(
            f"{what} {name}=({x},{y},{w},{h}) does not fit in the {W}x{H} image — "
            f"it overflows {', '.join(over)}; move it or shrink it "
            "(clipping it silently would hide part of the figure's meaning)")


def _blend_whole(a, weight, color, alpha=1.0):
    """``out = w*color + (1-w)*a`` over the whole picture: the reference of :func:`_blend`."""
    w = np.clip(np.asarray(weight, dtype=np.float64) * float(alpha), 0.0, 1.0)
    if a.ndim == 2:
        return a * (1.0 - w) + float(np.mean(color) if np.ndim(color) else color) * w
    col = np.asarray(color, dtype=np.float64).reshape(1, 1, -1)
    return a * (1.0 - w)[..., None] + col * w[..., None]


# Pixels from which the search for the window pays (grey, colour). The whole formula is fast on a small
# grey picture because its arrays stay in the cache.
_BLEND_SMALL = (1 << 18, 1 << 15)


def _marked_window(bits):
    """``(r0, r1, c0, c1)`` around the non-zero values of an integer picture, or None if there are none."""
    rows = np.flatnonzero(np.bitwise_or.reduce(bits, axis=1))
    if not rows.size:
        return None
    r0, r1 = int(rows[0]), int(rows[-1]) + 1
    cols = np.flatnonzero(np.bitwise_or.reduce(bits[r0:r1], axis=0))
    return r0, r1, int(cols[0]), int(cols[-1]) + 1


def _mostly_marked(bits):
    """True if a quick look (every 8th row, five columns) already shows a window over half of the picture."""
    some = bits[::8]
    rows = np.concatenate([8 * np.flatnonzero(np.bitwise_or.reduce(some, axis=1)),
                           np.flatnonzero(np.bitwise_or.reduce(bits[:, ::max(1, bits.shape[1] // 4)], axis=1))])
    if not rows.size:
        return False
    r0, r1 = int(rows.min()), int(rows.max())
    if 2 * (r1 - r0 + 1) <= bits.shape[0]:
        return False
    cols = np.flatnonzero(np.bitwise_or.reduce(some[(r0 + 7) // 8:r1 // 8 + 1], axis=0) | bits[r0] | bits[r1])
    return 2 * (r1 - r0 + 1) * int(cols[-1] - cols[0] + 1) > bits.size


def _blend(a, weight, color, alpha=1.0):
    """``out = w*color + (1-w)*a``(w = weight*alpha)。**この順が正典**。

    文字や図形の重みは画像のごく一部でだけ 0 でないので、0 でない行と列の範囲だけを式どおりに計算する。
    範囲の外は w = 0 で、式は ``a + 0*color`` になる(-0.0・NaN・inf の色まで含めて同じ値)。
    結果は :func:`_blend_whole` と同じビット。形や型がこの前提に合わない入力は、そのまま全体で計算する。

    Only the rows and columns with a non-zero weight are computed; outside them the formula is
    ``a + 0*color``. Same bits as :func:`_blend_whole`, and *a* is never written to.
    """
    alpha = float(alpha)
    if (type(a) is not np.ndarray or a.ndim not in (2, 3) or a.dtype.kind not in "buif" or a.dtype.itemsize > 8
            or a.shape[0] * a.shape[1] < _BLEND_SMALL[a.ndim - 2] or not 0.0 <= alpha < np.inf):
        return _blend_whole(a, weight, color, alpha)
    weight = np.asarray(weight, dtype=np.float64)
    if a.ndim == 2:
        col = float(np.mean(color) if np.ndim(color) else color)
    else:
        col = np.asarray(color, dtype=np.float64).reshape(1, 1, -1)
    if (weight.shape != a.shape[:2] or (a.ndim == 3 and col.size not in (1, a.shape[2]))
            or (weight[0, 0] != 0 and weight[-1, -1] != 0)):            # both corners: the window is the whole picture
        return _blend_whole(a, weight, color, alpha)
    bits = weight.view(np.int64)                    # by the bits: NaN and -0.0 count as marked
    if _mostly_marked(bits):
        return _blend_whole(a, weight, color, alpha)
    window = _marked_window(bits)
    if window is not None and 2 * (window[1] - window[0]) * (window[3] - window[2]) > bits.size:
        return _blend_whole(a, weight, color, alpha)
    out = np.add(a, col * 0.0, dtype=np.float64)
    if window is not None:
        r0, r1, c0, c1 = window
        out[r0:r1, c0:c1] = _blend_whole(a[r0:r1, c0:c1], weight[r0:r1, c0:c1], color, alpha)
    return out


# ------------------------------------------------------------------ #
# 文字 —— 幅を測ってから描く
# ------------------------------------------------------------------ #

def _pil():
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:                                   # pragma: no cover
        raise ImportError(
            "drawing text needs Pillow (pip install 'fullseye[pil]'); the non-text "
            "annotate ops (arrow / overlay_mask / plot_series / shapes) work without it"
        ) from exc
    return Image, ImageDraw, ImageFont


@functools.lru_cache(maxsize=64)
def _font(size, font_path=None):
    """サイズとパスからフォントを引く(固定順・キャッシュつき=決定的)。"""
    _, _, ImageFont = _pil()
    size = int(size)
    if size < 1:
        raise ValueError(f"font size must be >= 1 (got: {size})")
    if font_path is not None:
        return ImageFont.truetype(font_path, size)               # 見つからなければ例外(黙って代替しない)
    for path in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:                                            # pragma: no cover (Pillow < 10.1)
        return ImageFont.load_default()


def _mask_signature(mask):
    """グリフのビットマップを比較可能な値にする(小さいので全画素で足りる)。"""
    w, h = mask.size
    if w <= 0 or h <= 0:
        return (0, 0, ())
    return (w, h, tuple(mask[i] for i in range(w * h)))


_MAX_CP = 0x10FFFF


class _Coverage:
    """cmap 表が字形を割り当てている符号位置。区間のまま持ち、問われた字だけを調べる(``ord(c) in cov``)。

    ★2026-12-23(PC-066 F2): 以前は全部の符号位置を集合に展開していたので、形式 12・13 の群 1 つ
    (0x20..0x3FFFFF など)で数百万点の集合を作り、群の終わりが 0xFFFFFFFF の細工したファイルでは戻らなかった。
    今は区間の表と二分探索で調べ、群の終わりは U+10FFFF で切る。
    """

    def __init__(self):
        self._fmt4 = []        # (ends, starts, deltas, ranges, ro_pos, data)
        self._groups = []      # [(start, end, glyph, is_fmt13)] 始まりの順
        self._arrays = []      # (first, glyph_ids)

    def __contains__(self, cp):
        import bisect
        import struct
        cp = int(cp)
        if not 0 <= cp <= _MAX_CP:
            return False
        for ends, starts, deltas, ranges, ro_pos, data in self._fmt4:
            if cp > 0xFFFE:
                continue
            i = bisect.bisect_left(ends, cp)
            if i < len(ends) and starts[i] <= cp:
                if ranges[i] == 0:
                    g = (cp + deltas[i]) & 0xFFFF
                else:
                    try:
                        g = struct.unpack_from(">H", data, ro_pos + 2 * i + ranges[i] + 2 * (cp - starts[i]))[0]
                    except struct.error:
                        g = 0
                    if g:
                        g = (g + deltas[i]) & 0xFFFF
                if g:
                    return True
        for first, gl in self._arrays:
            if first <= cp < first + len(gl) and gl[cp - first]:
                return True
        if self._groups:
            starts = self._group_starts
            k = bisect.bisect_right(starts, cp) - 1
            # 群は重なり得るので、始まりが cp 以下の群を後ろから、終わりが cp に届く物だけ見る
            while k >= 0:
                s, e, g, f13 = self._groups[k]
                if s <= cp <= e and (g if f13 else (g + (cp - s))):
                    return True
                if self._group_maxend[k] < cp:
                    break
                k -= 1
        return False

    def finish(self):
        self._groups.sort()
        self._group_starts = [g[0] for g in self._groups]
        m, self._group_maxend = -1, []
        for g in self._groups:
            m = max(m, g[1])
            self._group_maxend.append(m)
        return self


@functools.lru_cache(maxsize=32)
def _cmap_codepoints(path, index=0):
    """フォントファイルの cmap 表(Unicode の部分表)が字形を割り当てている符号位置(``ord(c) in`` で調べる
    :class:`_Coverage`)。読めなければ None。

    OpenType / TrueType(.ttf・.otf)と TrueType Collection(.ttc の *index* 番目の書体)の
    cmap の形式 4・6・10・12・13 を読む。字形 0(.notdef)への割り当ては数えない。追加の依存は要らない。
    符号位置を全部は展開しないので、細工した大きな群でも時間と記憶は表の大きさに比例するだけ。
    """
    import struct
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except (OSError, TypeError, ValueError):
        return None
    try:
        base = 0
        if data[:4] == b"ttcf":
            n = struct.unpack_from(">I", data, 8)[0]
            if not 0 <= int(index) < n:
                return None
            base = struct.unpack_from(">I", data, 12 + 4 * int(index))[0]
        ntab = struct.unpack_from(">H", data, base + 4)[0]
        cmap = None
        for k in range(ntab):
            tag, _, off, _ = struct.unpack_from(">4sIII", data, base + 12 + 16 * k)
            if tag == b"cmap":
                cmap = off
        if cmap is None:
            return None
        nsub = struct.unpack_from(">H", data, cmap + 2)[0]
        cov = _Coverage()
        seen = set()
        for k in range(nsub):
            pid, eid, off = struct.unpack_from(">HHI", data, cmap + 4 + 8 * k)
            if not (pid == 0 or (pid == 3 and eid in (1, 10))) or off in seen:
                continue
            seen.add(off)
            _cmap_subtable(data, cmap + off, cov, struct)
        return cov.finish()
    except (struct.error, IndexError, ValueError, OverflowError, MemoryError):
        return None


def _cmap_subtable(data, o, cov, struct):
    fmt = struct.unpack_from(">H", data, o)[0]
    if fmt == 4:
        segx2 = struct.unpack_from(">H", data, o + 6)[0]
        seg = segx2 // 2
        ends = struct.unpack_from(">%dH" % seg, data, o + 14)
        starts = struct.unpack_from(">%dH" % seg, data, o + 16 + segx2)
        deltas = struct.unpack_from(">%dh" % seg, data, o + 16 + 2 * segx2)
        ro_pos = o + 16 + 3 * segx2
        ranges = struct.unpack_from(">%dH" % seg, data, ro_pos)
        order = sorted(range(seg), key=lambda i: ends[i])
        cov._fmt4.append(([ends[i] for i in order], [starts[i] for i in order], [deltas[i] for i in order],
                          [ranges[i] for i in order], ro_pos, data) if order == list(range(seg))
                         else _fmt4_sorted(ends, starts, deltas, ranges, ro_pos, data, order))
    elif fmt in (12, 13):
        n = struct.unpack_from(">I", data, o + 12)[0]
        if 16 + 12 * n > len(data) - o:
            raise ValueError("cmap group count past the end of the table")
        for i in range(n):
            s, e, g = struct.unpack_from(">III", data, o + 16 + 12 * i)
            e = min(e, _MAX_CP)
            if s <= e:
                cov._groups.append((s, e, g, fmt == 13))
    elif fmt == 6:
        first, count = struct.unpack_from(">HH", data, o + 6)
        cov._arrays.append((first, struct.unpack_from(">%dH" % count, data, o + 10)))
    elif fmt == 10:
        first, count = struct.unpack_from(">II", data, o + 12)
        if first > _MAX_CP or 20 + 2 * count > len(data) - o:
            raise ValueError("cmap format 10 past the end of the table")
        cov._arrays.append((first, struct.unpack_from(">%dH" % count, data, o + 20)))


def _fmt4_sorted(ends, starts, deltas, ranges, ro_pos, data, order):
    # 区間が終わりの順に並んでいない表: 二分探索のために並べ替えるが、範囲の位置の計算は元の番号 i で行う
    # 必要があるので、並べ替えた表の要素ごとに位置を直しておく(idRangeOffset は自分の位置からの距離)
    adj = [ranges[i] + 2 * (i - j) if ranges[i] else 0 for j, i in enumerate(order)]
    return ([ends[i] for i in order], [starts[i] for i in order], [deltas[i] for i in order], adj, ro_pos, data)


#: .notdef の絵を取る参照の文字の組(どの書体でも字形を持たないはずの所)。前の組で 2 つの絵が食い違えば
#: 次の組を試す。U+0378・U+0379 は Unicode で未割り当て、U+E000・U+F8FF は私用領域の両端。
_NOTDEF_PROBES = (("\u0378", "\u0379"), ("\ue000", "\uf8ff"), ("\U0010fffd", "\U000ffffd"))


@functools.lru_cache(maxsize=256)
def _missing_glyphs(font, text):
    """``font`` が**描けない**文字を、出現順で重複なく返す。

    ★なぜ要るか: フォントに無い文字は例外にならず、``.notdef``(いわゆる豆腐)が
    黙って描かれる。**読めない絵が「成功」として出てくる**ので機械では気づけない
    —— これは :data:`DEFAULT_MIN_CONTRAST` が防いでいる「背景と同化して消える文字」と
    同じ種類の欠陥なので、同じく描画前に止める。

    2026-09-05 実測(素の Ubuntu + DejaVuSans): ``日本語ラベル`` の 6 文字が
    1 文字あたり 121 画素で**すべて同一**のインクになった = 全部同じ豆腐だった。

    判定はまずフォントファイルの cmap 表(:func:`_cmap_codepoints`)で行う。読めない時だけ、
    どの書体でも字形を持たないはずの文字(:data:`_NOTDEF_PROBES`)の絵を .notdef と見て、描画結果と
    突き合わせる。★2026-12-23: 以前は私用領域の 2 字だけを参照にしており、私用領域に字形を持つ
    書体(Inter・Carlito・Segoe UI Symbol など)では参照が取れず「全部描ける」と答えて、豆腐を通していた。
    参照がどれも取れない時は、判定できない字を**描けない**として返す(黙って通さない)。
    fontTools のような追加依存を要らなくするため。
    """
    import unicodedata
    wanted = [ch for ch in dict.fromkeys(text)
              if not (ch.isspace() or unicodedata.category(ch) in ("Cf", "Mn", "Me", "Cc"))]
    if not wanted:
        return ()
    cps = _cmap_codepoints(getattr(font, "path", None), int(getattr(font, "index", 0) or 0))
    if cps is not None:
        return tuple(ch for ch in wanted if ord(ch) not in cps)
    ref = None
    try:
        for a, b in _NOTDEF_PROBES:
            ra = _mask_signature(font.getmask(a))
            if ra == _mask_signature(font.getmask(b)):
                ref = ra
                break
    except Exception:                                            # noqa: BLE001
        return tuple(wanted)
    if ref is None:
        return tuple(wanted)                                     # 参照が取れない = 描けるとは言えない
    out = []
    for ch in wanted:
        try:
            if _mask_signature(font.getmask(ch)) == ref:
                out.append(ch)
        except Exception:                                        # noqa: BLE001
            out.append(ch)
    return tuple(out)


#: 字を並べ替え・つなげて組む必要がある文字(書記素の形成・右から左)。Pillow の BASIC の組版
#: (libraqm が無い時)では、字は出ても並びと形が崩れる(例: デーヴァナーガリーの「ि」が後ろに付き、
#: 結合子音がばらける)。豆腐と同じく**読めない絵が成功として出る**ので、描く前に止める。
_SHAPING_RANGES = (
    (0x0590, 0x08FF),   # ヘブライ・アラビア・シリア・ターナ・ンコ など(右から左・連結)
    (0x0900, 0x0DFF),   # インド系(デーヴァナーガリー〜シンハラ)
    (0x0E00, 0x0FFF),   # タイ・ラオ・チベット
    (0x1000, 0x109F),   # ミャンマー
    (0x1780, 0x17FF),   # クメール
    (0xFB1D, 0xFDFF),   # ヘブライ・アラビアの表示形(並べ替えは要る)
    (0xFE70, 0xFEFE),   # アラビアの表示形 B
)
# 範囲の中でも、字形の処理も並べ替えも要らない字(1 字で完結する記号)
_NO_SHAPING = frozenset((0x0E3F,    # タイのバーツ記号
                         0x0E5A, 0x0E5B,    # タイの句読点
                         0xFDFC,    # リヤル記号(合字済み)
                         0xFDFD))   # 合字済みのバスマラ


def _shaping_char(c):
    """組版の要る字か(範囲の中の**字か結合する印**。数字・句読点・記号と :data:`_NO_SHAPING` は数えない)。"""
    import unicodedata
    o = ord(c)
    if o in _NO_SHAPING or not any(lo <= o <= hi for lo, hi in _SHAPING_RANGES):
        return False
    return unicodedata.category(c)[0] in ("L", "M")


# 双方向の括弧の組(UAX#9 BD16、Unicode の BidiBrackets.txt の 64 組。開き・閉じの順に 4 桁ずつ)。表に無い Ps・Pe
# (縦書きの表示形など)は組にならない。〈 U+2329・〉 U+232A は正準等価の U+3008・U+3009 と組になる
_BIDI_PAIRS = (
    "00280029 005B005D 007B007D 0F3A0F3B 0F3C0F3D 169B169C 20452046 207D207E "
    "208D208E 23082309 230A230B 2329232A 27682769 276A276B 276C276D 276E276F "
    "27702771 27722773 27742775 27C527C6 27E627E7 27E827E9 27EA27EB 27EC27ED "
    "27EE27EF 29832984 29852986 29872988 2989298A 298B298C 298D2990 298F298E "
    "29912992 29932994 29952996 29972998 29D829D9 29DA29DB 29FC29FD 2E222E23 "
    "2E242E25 2E262E27 2E282E29 2E552E56 2E572E58 2E592E5A 2E5B2E5C 30083009 "
    "300A300B 300C300D 300E300F 30103011 30143015 30163017 30183019 301A301B "
    "FE59FE5A FE5BFE5C FE5DFE5E FF08FF09 FF3BFF3D FF5BFF5D FF5FFF60 FF62FF63")
_BIDI_OPEN = {int(w[:4], 16): int(w[4:], 16) for w in _BIDI_PAIRS.split()}
_BIDI_CLOSING = frozenset(_BIDI_OPEN.values())
_BIDI_CANON = {0x2329: 0x3008, 0x232A: 0x3009}
# 明示の埋め込み・上書き・隔離の書式文字。行の向きが変わるので、組版無しでは描かない
_BIDI_EXPLICIT = frozenset(("LRE", "RLE", "LRO", "RLO", "PDF", "LRI", "RLI", "FSI", "PDI"))
# 向きの印(LRM・RLM・ALM)。向きを変えるためだけの字なので、組版無しでは意味を成さない
_BIDI_MARKS = frozenset("\u200e\u200f\u061c")


def _bidi_close(c):
    """``c`` が開き括弧なら組になる閉じ括弧(正準等価に揃えた字)、でなければ None。"""
    o = ord(c)
    if o not in _BIDI_OPEN:
        return None
    close = _BIDI_OPEN[o]
    return chr(_BIDI_CANON.get(close, close))


def _bidi_closing(c):
    """``c`` が閉じ括弧なら、組を探す時に比べる字(正準等価に揃えた字)、でなければ None。"""
    o = ord(c)
    if o not in _BIDI_CLOSING:
        return None
    return chr(_BIDI_CANON.get(o, o))


def _paragraph_level(text):
    """段落の向き(UAX#9 P2・P3): 最初の強い字が右から左なら 1、それ以外は 0。"""
    import unicodedata
    for c in text:
        b = unicodedata.bidirectional(c)
        if b in ("L", "R", "AL"):
            return 0 if b == "L" else 1
    return 0


def _bidi_levels(line, para=None):
    """1 行(段落の区切りを含まない)の UAX#9 の埋め込みの深さ。明示の書式文字が無い行だけを扱う。

    P2・P3(行の向きは最初の強い字。折り返した行は *para* に段落の向きを渡す)、W1〜W7、N0(括弧の組)、N1・N2、
    I1・I2、L1(行末と区切りの前の空白は行の深さ)を当てる。類 BN の字(ゼロ幅の結合子など)は X9 のとおり外し、
    前の字の深さを付ける。
    """
    import unicodedata
    keep = [i for i, c in enumerate(line) if unicodedata.bidirectional(c) != "BN"]
    chars = [line[i] for i in keep]
    orig = [unicodedata.bidirectional(c) for c in chars]
    if para is None:
        para = _paragraph_level(chars)
    e = "R" if para else "L"
    t = list(orig)
    n = len(t)
    # W1: 結合する印は前の字の類(行頭は行の向き)
    for i in range(n):
        if t[i] == "NSM":
            t[i] = t[i - 1] if i else e
    # W2: 数字の前の強い字が AL なら AN。W3: AL は R
    last = e
    for i in range(n):
        if t[i] in ("L", "R", "AL"):
            last = t[i]
        elif t[i] == "EN" and last == "AL":
            t[i] = "AN"
    t = ["R" if b == "AL" else b for b in t]
    # W4: 数字に挟まれた区切り 1 つ
    for i in range(1, n - 1):
        if t[i] == "ES" and t[i - 1] == "EN" and t[i + 1] == "EN":
            t[i] = "EN"
        elif t[i] == "CS" and t[i - 1] == t[i + 1] and t[i - 1] in ("EN", "AN"):
            t[i] = t[i - 1]
    # W5: EN に接する ET の並びは EN
    i = 0
    while i < n:
        if t[i] == "ET":
            j = i
            while j < n and t[j] == "ET":
                j += 1
            if (i > 0 and t[i - 1] == "EN") or (j < n and t[j] == "EN"):
                for k in range(i, j):
                    t[k] = "EN"
            i = j
        else:
            i += 1
    # W6: 残りの区切りは ON
    t = ["ON" if b in ("ES", "ET", "CS") else b for b in t]
    # W7: 前の強い字が L の EN は L
    last = e
    for i in range(n):
        if t[i] in ("L", "R"):
            last = t[i]
        elif t[i] == "EN" and last == "L":
            t[i] = "L"

    def strong(b):
        return "L" if b == "L" else ("R" if b in ("R", "EN", "AN") else None)

    # N0: 括弧の組(BD16、深さ 63 まで)
    pairs, stack = [], []
    for i in range(n):
        if t[i] != "ON":
            continue
        close = _bidi_close(chars[i])
        if close is not None:
            if len(stack) >= 63:
                break
            stack.append((close, i))
            continue
        shut = _bidi_closing(chars[i])
        if shut is None:
            continue
        for k in range(len(stack) - 1, -1, -1):
            if stack[k][0] == shut:
                pairs.append((stack[k][1], i))
                del stack[k:]
                break
    for o, c in sorted(pairs):
        inside = [strong(t[k]) for k in range(o + 1, c)]
        if e in inside:
            d = e
        elif any(s is not None for s in inside):
            before = next((strong(t[k]) for k in range(o - 1, -1, -1) if strong(t[k])), e)
            d = before if before != e else e
        else:
            continue
        for k in (o, c):
            t[k] = d
            m = k + 1
            while m < n and orig[m] == "NSM":
                t[m] = d
                m += 1
    # N1・N2: 中立の並びは両側の強い字が同じ向きならその向き、でなければ行の向き
    i = 0
    while i < n:
        if t[i] in ("B", "S", "WS", "ON"):
            j = i
            while j < n and t[j] in ("B", "S", "WS", "ON"):
                j += 1
            a = next((strong(t[k]) for k in range(i - 1, -1, -1) if strong(t[k])), e) if i else e
            b = strong(t[j]) if j < n else e
            d = a if a == b else e
            for k in range(i, j):
                t[k] = d
            i = j
        else:
            i += 1
    # I1・I2
    lv = []
    for b in t:
        if para == 0:
            lv.append(0 + (1 if b == "R" else 2 if b in ("AN", "EN") else 0))
        else:
            lv.append(1 + (1 if b in ("L", "EN", "AN") else 0))
    # L1: 区切り(S)と、その前と行末の空白は行の深さ
    tail = True
    for i in range(n - 1, -1, -1):
        if orig[i] in ("S", "B"):
            lv[i] = para
            tail = True
        elif orig[i] == "WS" and tail:
            lv[i] = para
        else:
            tail = False
    full, k = [], 0
    for i in range(len(line)):
        if k < len(keep) and keep[k] == i:
            full.append(lv[k])
            k += 1
        else:
            full.append(full[-1] if full else para)
    return full


def _bidi_strip_bn(s):
    """類 BN の字(ゼロ幅の結合子・ソフトハイフンなど、幅の無い字)を除いた文字列。"""
    import unicodedata
    return "".join(c for c in s if unicodedata.bidirectional(c) != "BN")


def _bidi_nsm_bracket(line):
    """右から左の字(類 R・AL・AN)・括弧・結合する印(類 NSM)が 1 行にそろうか。

    括弧の組(N0)と結合する印の扱いは、組版の実装(FriBidi)と規格の間で食い違う場合があり、見た目の順を
    ここで確かめきれないので、この組み合わせの行は描かない。
    """
    import unicodedata
    bidi = [unicodedata.bidirectional(c) for c in line]
    if "NSM" not in bidi or not any(b in ("R", "AL", "AN") for b in bidi):
        return False
    return any(b == "ON" and (_bidi_close(c) is not None or _bidi_closing(c) is not None)
               for c, b in zip(line, bidi))


def _bidi_visual(line):
    """1 行の見た目の順の文字列(UAX#9 L2、鏡写しの字は印 ``None`` を返す)。"""
    order = _bidi_order(line)
    return None if order is None else "".join(line[i] for i in order)


def _bidi_order(line, para=None):
    """1 行の見た目の順(論理の順の位置の並び、UAX#9 L2)。鏡写しに描く字がある時は ``None``。"""
    import unicodedata
    lv = _bidi_levels(line, para)
    order = list(range(len(line)))
    if lv:
        top = max(lv)
        low = min(x for x in lv if x % 2) if any(x % 2 for x in lv) else top + 1
        for level in range(top, low - 1, -1):
            i = 0
            while i < len(order):
                if lv[order[i]] >= level:
                    j = i
                    while j < len(order) and lv[order[j]] >= level:
                        j += 1
                    order[i:j] = order[i:j][::-1]
                    i = j
                else:
                    i += 1
    if any(lv[i] % 2 and unicodedata.mirrored(line[i]) for i in range(len(line))):
        return None
    return order


def _bidi_line_needs(line, para=None):
    """組版無しで描くと見た目の順が違う 1 行(\\n を含まない)か(*para* は段落の向き、None なら行の最初の強い字)。"""
    import unicodedata
    # 描画は \n だけで行を分けるので、ほかの段落の区切り(CR・U+2029・NEL など)は行の中の空白として見る。
    # 区切りは明示の書式文字を打ち切るので、両方がある行は見た目を決めきれず、描かない
    bidi = [unicodedata.bidirectional(c) for c in line]
    if "B" in bidi and (any(b in _BIDI_EXPLICIT for b in bidi) or any(c in _BIDI_MARKS for c in line)):
        return True
    line = "".join(" " if b == "B" else c for c, b in zip(line, bidi))
    bidi = [unicodedata.bidirectional(c) for c in line]
    rtl = any(b in ("R", "AL", "AN", "RLE", "RLO", "RLI") for b in bidi)
    if any(b in _BIDI_EXPLICIT for b in bidi) or any(c in _BIDI_MARKS for c in line):
        if rtl or any(c in "\u200f\u061c" for c in line):
            return True
        # 右から左の字の無い行では、左から右の印・書式文字は見た目を変えない(幅も無い)ので外して見る
        line = "".join(c for c, b in zip(line, bidi) if b not in _BIDI_EXPLICIT and c not in _BIDI_MARKS)
        bidi = [unicodedata.bidirectional(c) for c in line]
    order = _bidi_order(line, para)
    if order is None:
        return True
    # 文字列でなく位置で比べる(右から左の回文・結合する印・ZWJ の並びを通さない)
    keep = [i for i in order if bidi[i] != "BN"]
    if keep != sorted(keep):
        return True
    return _bidi_nsm_bracket(line)


def _shaping_line(text, levels=None):
    """組版無しでは正しく描けない最初の行(なければ ``None``)。*levels* は行ごとの段落の向き(折り返した行)。"""
    text = str(text)
    for k, s in enumerate(text.split("\n")):
        if _bidi_line_needs(s, None if levels is None else levels[k]):
            return s
    prev = False
    for s in text.split("\n"):
        prev = False
        for c in s:
            cur = _shaping_char(c)
            if cur and prev:
                return s
            prev = cur
    return None


def _needs_shaping(text):
    """``text`` が組版(libraqm)無しでは正しく描けないか。

    - 行ごとに UAX#9 の暗黙の規則(行の向きは最初の強い字)で見た目の順を求め、論理の順と違う行、鏡写しに描く字
      (右から左の中の括弧など)がある行は True。見た目の順は位置で比べる(右から左の回文も断る)。明示の書式文字
      (埋め込み・上書き・隔離)か向きの印(LRM・RLM・ALM)がある行は、右から左の字(か RLE・RLO・RLI・RLM・ALM)も
      ある時だけ True(``"File\u200e name"`` は描く)。``\n`` 以外の段落の区切りは、行の中の空白として見る
      (``"א ב ג"``・``"٥ م"``・``"א 12"``・``"ה׳"``・``"﷼ 100"``)。Pillow の BASIC の組版は字を論理の順に
      左から並べるだけなので、見た目の順が同じ行だけがそのまま描ける。
    - 右から左の字が 1 つずつ、左から右の行の中にあるだけ(``"Point א, Point ב"``・``"a א b ב c"``)、
      行ごとに 1 字(``"א\nב"``)は、見た目の順が論理の順と同じなので False。
    - それ以外は、範囲の中の字か結合する印が **2 つ以上続く**所(連結・印の位置決めが起きる所)があるときだけ True。
      範囲の中の字が 1 つずつ離れているだけ(``"100 ฿"``・``"Size ก"``)、数字だけの並び
      (``"١٢٣ mm"``・``"๑๒๓"``)は False。
    """
    return _shaping_line(text) is not None


def _layout_is_basic(font):
    """``font`` が Pillow の BASIC の組版で組まれるか(libraqm が無い・使えない)。"""
    _, _, ImageFont = _pil()
    basic = getattr(getattr(ImageFont, "Layout", None), "BASIC", 0)
    return getattr(font, "layout_engine", basic) == basic


@functools.lru_cache(maxsize=256)
def _font_for_text(size, text, font_path=None):
    """``text`` を描くフォント(固定順で決まる)。

    *font_path* を渡したらそれだけを使う(字が無ければ :func:`_require_glyphs` が止める)。渡さなければ、
    まず :func:`_font` と同じ最初のフォント(:data:`FONT_CANDIDATES` の順)を使い、そこに字が全部あれば
    それを返す —— これまで描けていた文字列は、これまでと同じフォントで描かれる。最初のフォントに無い字が
    あるときだけ、:data:`FONT_CANDIDATES` と :data:`FONT_FALLBACKS` を順に見て、**字が全部ある**最初の
    フォントを返す。どれにも無ければ最初のフォントを返す(:func:`_require_glyphs` が例外にする)。
    """
    first = _font(size, font_path)
    if font_path is not None or not _missing_glyphs(first, str(text)):
        return first
    _, _, ImageFont = _pil()
    for path in FONT_CANDIDATES + FONT_FALLBACKS:
        try:
            font = ImageFont.truetype(path, int(size))
        except OSError:
            continue
        if not _missing_glyphs(font, str(text)):
            return font
    return first


def _first_font_has(text, font_path=None):
    """``text`` の字が全部、渡されたフォントか最初のフォント(:func:`_font`)にあるか。

    True の文字列は 1.3.3 が描いていた。組版の要る文字(ヘブライ文字・タイ文字など)も、そのまま描き続ける。
    """
    return not _missing_glyphs(_font(12, font_path), str(text))


def _require_glyphs(font, text, font_path=None, levels=None):
    """``text`` が実際に描けることを確かめる。描けないなら**豆腐を出さずに例外**。

    組版(libraqm)が要るのに無い時の例外は、字を持つフォントを代わりに探した時だけ。渡されたフォントか最初の
    フォントに字が全部あれば、1.3.3 と同じく組版無しで描く —— その時は RuntimeWarning で、字がつながらず
    並べ替えもされない事(幅もずれる: アラビア語で約 +45 %)を知らせる(R087 の 11 件の 08)。
    """
    basic = _layout_is_basic(font)
    bad = _shaping_line(text, levels) if basic else None
    if bad is not None and _first_font_has(text, font_path):
        warnings.warn(
            f"the line {bad[:24]!r} needs complex shaping (Indic, Arabic, Hebrew, Thai, ...) but Pillow lays it out "
            "without libraqm here: the letters are drawn and measured one by one, not joined or reordered, so the "
            "picture is not the written word and widths are off (about +45 % for Arabic, +13 % for Hindi). Install "
            "FriBiDi so that Pillow can use libraqm (python -c \"from PIL import features; "
            "print(features.check('raqm'))\").", RuntimeWarning, stacklevel=3)
        bad = None
    if bad is not None:
        where = font_path or getattr(font, "path", "the selected font")
        raise ValueError(
            f"the line {bad[:24]!r} of the text needs complex shaping (Indic, Arabic, Hebrew, Thai, ...) but "
            f"Pillow lays it out without libraqm here — the letters would be reordered or broken. "
            f"Font: {where}. Pillow's wheels carry libraqm but load the FriBiDi library at run time; "
            "install it (Debian/Ubuntu: apt-get install libfribidi0; macOS: brew install fribidi; "
            "Windows: put fribidi.dll in a folder on the DLL search path, then check with "
            "python -c \"from PIL import features; print(features.check('raqm'))\"), or show the text "
            "where the viewer shapes it (an SVG or HTML page, or the Studio window), or write it in a script "
            "that needs no shaping.")
    missing = _missing_glyphs(font, str(text))
    if not missing:
        return
    shown = "".join(missing[:8])
    where = font_path or getattr(font, "path", "the selected font")
    split = "" if font_path is not None else _split_hint(str(text))
    raise ValueError(
        f"the font has no glyph for {shown!r} ({len(missing)} distinct characters) — "
        f"they would be drawn as blank/.notdef boxes, not as text. Font: {where}. " + (split or (
            "Install a font that has them (for CJK, Debian/Ubuntu: apt-get install fonts-noto-cjk) or pass "
            "font_path= pointing at one.")))


def _split_hint(text, first=(), how=None):
    """どのフォントにも全部は無い時の手がかり: 字ごとに、それを持つ最初のフォントの名前。

    どの字も**どれかの**フォントにはあるのに、全部を持つフォントが 1 つも無い時(``"日本語 ⌀12"`` で、
    CJK のフォントに ⌀ が無く、記号のフォントに漢字が無い)だけ文を返す。そうでなければ空。
    """
    import os
    _, _, ImageFont = _pil()
    import unicodedata
    wanted = [ch for ch in dict.fromkeys(text)
              if not (ch.isspace() or unicodedata.category(ch) in ("Cf", "Mn", "Me", "Cc"))]
    owner = {}
    for path in tuple(first) + FONT_CANDIDATES + FONT_FALLBACKS:
        if len(owner) == len(wanted):
            break
        try:
            f = ImageFont.truetype(path, 12)
        except OSError:
            continue
        lacks = set(_missing_glyphs(f, "".join(ch for ch in wanted if ch not in owner)))
        for ch in wanted:
            if ch not in owner and ch not in lacks:
                owner[ch] = os.path.basename(path)
    if len(owner) < len(wanted):
        return ""
    groups = {}
    for ch in wanted:
        groups.setdefault(owner[ch], []).append(ch)
    parts = "; ".join("%r in %s" % ("".join(chs), name) for name, chs in groups.items())
    how = how or "Draw the text as separate items, one per font (pass font_path= for each)"
    return ("No single installed font has all of these characters, but each is in one of them: " + parts
            + ". " + how + ", or install a font that has all of them.")


@functools.lru_cache(maxsize=8)
def _measurer():
    Image, ImageDraw, _ = _pil()
    return ImageDraw.Draw(Image.new("L", (1, 1)))


def _text_width(text, font):
    return float(_measurer().textlength(text, font=font))


def _line_height(font):
    try:
        ascent, descent = font.getmetrics()
        return int(ascent + descent)
    except AttributeError:                                       # pragma: no cover
        box = font.getbbox("Ag")
        return int(box[3] - box[1])


def _wrap(text, font, max_width):
    """幅に収まるよう折り返す。**黙って切らない**。

    日本語には空白が無いので単語境界ではなく 1 文字ずつ詰めて測る。1 文字すら
    入らない極端な幅のときだけ、そのまま 1 行にする(無限ループにしない)。
    """
    lines = []
    for para in str(text).split("\n"):
        if not para:
            lines.append("")
            continue
        cur = ""
        for ch in para:
            trial = cur + ch
            if _text_width(trial, font) <= max_width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = ch
        if cur:
            lines.append(cur)
    return lines or [""]


#: 段落の区切り(UAX#9 の類 B: CR・U+001C〜001E・NEL・U+2029)と行の区切り U+2028、それに str.splitlines が区切る
#: VT・FF。どれも描く時は改行
_BREAKS = frozenset("\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029")
#: 右から左の字の無い行では見た目を変えない、幅の無い向きの書式文字(LRM・埋め込み・上書き・隔離)
_LTR_INVISIBLE = frozenset("\u200e\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


def _clean_text(text):
    """描く前の文字列: CRLF・CR などの区切りは ``\n`` に(箱として描かない、FONT-3)。右から左の字の無い行では、
    向きの書式文字と LRM を外す(見た目を変えず、フォントには幅のある箱として描かれていた、FONT-1・-2)。
    右から左の字のある行は触らない(組版の要る行として断る)。"""
    import unicodedata
    text = str(text).replace("\r\n", "\n")
    if any(c in _BREAKS for c in text):
        text = "".join("\n" if c in _BREAKS else c for c in text)
    out = []
    for line in text.split("\n"):
        if any(c in _LTR_INVISIBLE for c in line):
            rtl = any(unicodedata.bidirectional(c) in ("R", "AL", "AN", "RLE", "RLO", "RLI") for c in line) \
                or any(c in "\u200f\u061c" for c in line)
            if not rtl:
                line = "".join(c for c in line if c not in _LTR_INVISIBLE)
        out.append(line)
    return "\n".join(out)


def _clean_label(text, what):
    """:func:`_clean_text` for a one-place label (a marker, a road sign): the empty lines at either end go, and a label
    that held direction marks or other separators but is left with nothing is refused (R127 DRAW-MISSED-5: 1.3.3 drew
    a box for them or refused them). ``"\\n"`` alone gives an empty label, as in 1.3.3."""
    raw = str(text)
    out = _clean_text(raw).strip("\n")
    if raw.strip("\n") and not out:
        raise ValueError(f"{what} {raw!r} has nothing to draw once line breaks and direction marks are removed")
    return out


def measure_text(text, font_size=14, font_path=None, max_width=None,
                 min_font_size=9, line_spacing=1.15, wrap=True, bold=False,
                 italic=False):
    r"""文字を**描く前に**測る。収まらないなら折り返すか縮め、駄目なら例外。

    Parameters
    ----------
    text : str
        測る文字列(``\n`` で改行)。
    font_size : int
        希望のサイズ。``max_width`` に入らなければ 1pt ずつ縮める。
    font_path : str or None
        明示すると機械をまたいでも同じ結果になる。None は :data:`FONT_CANDIDATES`
        を固定順で探す。
    max_width : int or None
        入れたい幅[px]。None なら縮小も折り返しもしない。
    min_font_size : int
        ここまで縮めても入らなければ **ValueError**(黙って切らない)。
    line_spacing : float
        行送り係数。
    bold, italic : bool or int
        **合成**の太字・斜体(:func:`_bold_px` / :func:`_italic_tile`)。本物の
        Bold / Italic 書体ではないので字形は違う ―― 本物が要るときは
        ``font_path`` にその書体のファイルを渡すこと。``bold`` に整数を渡すと
        重ね打ちの回数を直に指定できる。**太さと傾きのぶんは ``width`` に入る**
        ので、板や表の桁はそのまま広がる(重ね打ちは横にだけ太るので
        ``height`` は変わらない)。
    wrap : bool
        True(既定)なら ``max_width`` で**折り返す**。False なら折り返さず
        **行を増やさずフォントを縮めて**収める(格子のラベルのように、2 行に
        なると版が崩れる場所で使う ―― ``exhibit_tile._fit_label`` と同じ流儀)。
        どちらでも ``min_font_size`` まで来て入らなければ例外。
        ``\n`` の改行は ``max_width`` の有無・``wrap`` の値に**よらず常に**効く
        (幅を与えないと 1 行に潰れる、という事故は起きない)。

    Returns
    -------
    dict
        ``{"lines", "font", "font_size", "width", "height", "line_height"}``。
        ``width``/``height`` は実測[px]。

    Raises
    ------
    ValueError
        ``max_width`` が非正 / ``min_font_size`` まで縮めても 1 行が入らない。

    空の入力(``text`` が空文字列)は空を返す(理由: 空のラベル・表の空欄は普通にあり、幅 0 の寸法が正しい答え)。

    CRLF・CR・U+2028・U+2029 などの区切りは改行として扱い、右から左の字の無い行では幅の無い向きの書式文字
    (LRM・埋め込み・上書き・隔離)を外す。``lines`` は外した後の行(描く行)。折り返した行の向きは、元の段落の
    向き(最初の強い字)のまま確かめる。
    """
    if not isinstance(text, str):
        text = str(text)
    font_size = int(font_size)
    min_font_size = int(min_font_size)
    if font_size < 1 or min_font_size < 1:
        raise ValueError(f"font sizes must be >= 1 (got: {font_size}, {min_font_size})")
    if min_font_size > font_size:
        raise ValueError(f"min_font_size {min_font_size} > font_size {font_size}")
    if max_width is not None:
        max_width = int(max_width)
        if max_width <= 0:
            raise ValueError(f"max_width must be positive (got: {max_width})")
    if not (line_spacing > 0.0) or not math.isfinite(line_spacing):
        raise ValueError(f"line_spacing must be positive and finite (got: {line_spacing})")

    text = _clean_text(text)
    for size in range(font_size, min_font_size - 1, -1):
        font = _font_for_text(size, str(text), font_path)
        _require_glyphs(font, text, font_path)
        # 改行(``\n``)は max_width / wrap と**無関係に常に**効く。PIL の textlength
        # は複数行を測れないので、ここで分けないと "a\nb" は幅なしで例外になる。
        # 折り返し(幅で切る)だけが「幅あり かつ wrap=True」に限られる。
        if max_width is None or not wrap:
            lines = text.split("\n")
        else:
            lines, levels = [], []
            for para in text.split("\n"):
                lv = _paragraph_level(para)
                for s in _wrap(para, font, max_width):
                    lines.append(s)
                    levels.append(lv)
            # 折り返した行ごとに確かめる。行の向きは段落の向きのまま(UAX#9 は段落ごとに向きを決め、折り返しで
            # 変わらない。行ごとに決めると、折り返す幅で描けたり断られたりした、FONT-5)
            _require_glyphs(font, "\n".join(lines), font_path, levels)
        widths = [_text_width(s, font) for s in lines]
        w = max(widths) if widths else 0.0
        lh = int(round(_line_height(font) * line_spacing))
        stroke = _bold_px(font, bold)
        # 重ね打ちは**横にだけ**太る(高さは増えない)。傾きは行送りの高さぶん
        # だけ右に伸びる。
        block_h = lh * max(0, len(lines) - 1) + _line_height(font)
        w = w + stroke + (ITALIC_SHEAR * block_h if italic else 0.0)
        if max_width is None or w <= max_width:
            return {"lines": lines, "font": font, "font_size": size,
                    "width": int(math.ceil(w)), "height": int(lh * len(lines)),
                    "line_height": lh}
    raise ValueError(
        f"text {text!r} does not fit in {max_width}px even at font size {min_font_size} "
        "— shorten it, widen the box, or lower min_font_size (truncating it silently is "
        "not an option: a machine check cannot see clipped text)")


#: 合成 Bold の**重ね打ちの回数**を決める係数(フォントサイズに対する比)。
#: 14pt で 1 回、27pt で 2 回、40pt で 3 回。自分で決めたいときは ``bold=2`` の
#: ように回数を直に渡す。
_BOLD_RATIO = 1.0 / 13.5

#: 合成 Italic の傾き ``tan(theta)``。theta = 12 度は本物の斜体(8-16 度)の
#: 真ん中あたり。
ITALIC_SHEAR = 0.2126


def _bold_px(font, bold):
    """合成ボールドの**重ね打ちの回数** [px](``bold`` が偽なら 0)。

    同じ字を右へ 1 px ずつずらして ``n+1`` 回打つ ―― 古い Windows の GDI が
    やっていた合成ボールドと同じ手。**横にだけ太る**ので、字の内側の空き
    (ふところ)が残る。

    ★輪郭を縁取る(Pillow の ``stroke_width``)やり方は採らない: 上下左右に
    太るので**ふところまで埋まり**、11pt の和文が黒い塊になる(2026-09-09 に
    `量 値 面積 周囲長 円形度` を 11/14/20pt で並べて実測)。

    ★**本物の Bold 書体ではない**。字形は Bold 書体と違う。本物が要るときは
    ``font_path=`` に Bold のフォントファイルを渡すこと ―― そちらは
    「フォントを選ぶ」話で、この関数は通らない。
    """
    if bold is False or bold is None or bold == 0:
        return 0
    if bold is True:
        return max(1, int(round(float(getattr(font, "size", 14)) * _BOLD_RATIO)))
    n = int(round(float(bold)))
    if n < 0:
        raise ValueError(f"bold must be True/False or a pixel width >= 0 (got: {bold!r})")
    return n


def _italic_tile(im, shear=None):
    """タイルを斜体にする。返りは ``(画像, 右に伸びた画素数)``。

    出力画素 ``(x, y)`` が入力の ``(x + shear*y, y)`` を拾うので、**下ほど左**
    へ寄る = 右に傾く(=通常の斜体)。左端が切れないよう、あらかじめ左に
    ``pad`` 空けてから戻す。
    """
    Image, _, _ = _pil()
    sh = ITALIC_SHEAR if shear is None else float(shear)
    w, h = im.size
    pad = int(math.ceil(abs(sh) * h))
    wide = Image.new("L", (w + pad, h), 0)
    wide.paste(im, (pad, 0))
    out = wide.transform((w + pad, h), Image.AFFINE, (1.0, sh, 0.0, 0.0, 1.0, 0.0),
                         resample=Image.BILINEAR)
    return out, pad


def _text_mask(shape, lines, font, x, y, line_height, bold=False, italic=False):
    """文字を [0,1] のマスクとして焼く(アンチエイリアスを重みとして使う)。

    ``bold`` / ``italic`` は**合成**(:func:`_bold_px` / :func:`_italic_tile`)。
    どちらも無いときは従来どおり画布へ直接焼く —— 経路を分けているのは、
    既存の図が**画素単位で変わらない**ことを保証するため。
    """
    Image, ImageDraw, _ = _pil()
    H, W = int(shape[0]), int(shape[1])
    stroke = _bold_px(font, bold)
    if not stroke and not italic:
        im = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(im)
        for i, line in enumerate(lines):
            if line:
                d.text((int(x), int(y + i * line_height)), line, fill=255, font=font)
        return np.asarray(im, dtype=np.float64) / 255.0
    pad = 2
    tw = int(math.ceil(max([_text_width(s, font) for s in lines] or [0.0]))) + stroke + 2 * pad
    th = int(round(line_height * max(0, len(lines) - 1) + _line_height(font))) + 2 * pad
    tile = Image.new("L", (max(1, tw), max(1, th)), 0)
    d = ImageDraw.Draw(tile)
    for i, line in enumerate(lines):
        if not line:
            continue
        for dx in range(stroke + 1):            # 重ね打ち(横にだけ太る)
            d.text((pad + dx, int(round(i * line_height)) + pad), line, fill=255, font=font)
    if italic:
        tile, _lean = _italic_tile(tile)
    out = Image.new("L", (W, H), 0)
    out.paste(tile, (int(x) - pad, int(y) - pad))
    return np.asarray(out, dtype=np.float64) / 255.0


def _anchor_origin(anchor, x, y, w, h):
    """アンカー名と基準点から矩形左上を求める。``anchor`` は 'lt'…'rb'。"""
    if anchor not in _ANCHORS:
        raise ValueError(f"anchor must be one of {_ANCHORS} (got: {anchor!r})")
    hx, vy = anchor[0], anchor[1]
    ox = x if hx == "l" else (x - w // 2 if hx == "c" else x - w)
    oy = y if vy == "t" else (y - h // 2 if vy == "m" else y - h)
    return int(ox), int(oy)


def _under_rgb(a, rect):
    """``rect`` の下に**実際に出ている色**の平均 RGB。"""
    x0, y0, w, h = (int(v) for v in rect)
    under = a[y0:y0 + h, x0:x0 + w]
    if a.ndim == 2:
        return (float(np.mean(under)),) * 3
    v = tuple(float(c) for c in np.mean(under.reshape(-1, under.shape[-1]), axis=0)[:3])
    return v if len(v) >= 3 else (v[0],) * 3


def _pick_ink(a, rect, ink, min_contrast, scheme, what="label"):
    """文字色を決め、**読めないなら例外**にする(:func:`text_box` と表で共有)。

    既定は明るい文字。板が無い/薄い/明るい場所ではそれが地に溶けるので、
    既定色が ``min_contrast`` を割るときだけ暗い文字へ切り替える(両方駄目
    なら良い方を選び、そのあとの検査が例外にする)。既定色が読める限り
    従来と同じ色を出すので、通っていた絵はバイト単位で変わらない。
    """
    under_rgb = _under_rgb(a, rect)
    if ink is None:
        light, dark = _rgb(_INK_RGB, scheme), _rgb(_PLATE_RGB, scheme)
        ink = light
        if (_contrast_ratio(light, under_rgb) < float(min_contrast)
                and _contrast_ratio(dark, under_rgb) > _contrast_ratio(light, under_rgb)):
            ink = dark
    ratio = _contrast_ratio(ink, under_rgb)
    if ratio < float(min_contrast):
        raise ValueError(
            f"text colour {tuple(round(c, 3) for c in ink)} sits at contrast {ratio:.2f} "
            f"against what is actually under it {tuple(round(c, 3) for c in under_rgb)} "
            f"(minimum {min_contrast}) — the {what} would be there but unreadable; "
            "raise box_alpha, darken the plate, or pick a lighter text colour")
    return ink


def text_box(img, text, xy, color="neutral", text_color=None, box_color=None,
             box_alpha=0.72, anchor="lt", pad=5, font_size=14, min_font_size=9,
             max_width=None, font_path=None, line_spacing=1.15, scheme="okabe_ito",
             min_contrast=DEFAULT_MIN_CONTRAST, border=0, border_color=None,
             style=None, wrap=True, bold=False, italic=False):
    """下敷き(半透明の板)つきの文字。**はみ出しは黙って切らず例外**。

    Parameters
    ----------
    img : ndarray
        ``(H,W)`` か ``(H,W,C)``、float [0,1]。
    text : str
        描く文字列。
    xy : (x, y)
        アンカーの位置(**x=col, y=row**、row は下向き)。
    color : str or sequence
        役割名または RGB。``text_color`` 未指定ならこれが**枠の色**として
        使われ、文字は読みやすい既定色になる。
    text_color, box_color : str/sequence or None
        文字色・板の色。None なら既定(明るい文字 × 暗い板)。文字色が None の
        ときは、**実際に下に出る色**に対して明るい既定色が ``min_contrast`` を
        割る場合に限り、暗い文字(板の色)へ自動で切り替える ―― 板なし
        (``box_alpha=0``)で白地に置く目盛り・カラーバー・凡例のラベルが
        白に溶けないため。``text_color`` を明示したときは切り替えない
        (色は図の意味なので勝手に変えず、読めなければ例外にする)。
    box_alpha : float
        板の不透明度 [0,1]。``0`` なら板を描かない(目盛りラベル向け)。
    anchor : str
        ``'lt','ct','rt','lm','cm','rm','lb','cb','rb'`` の 9 通り。
    pad : int
        板の内側余白[px]。
    max_width : int or None
        文字の折り返し幅。None なら 1 行のまま。
    wrap : bool
        False なら折り返さず 1 行のまま縮めて ``max_width`` に収める。
    min_contrast : float
        文字と「実際にその下に出る色」のコントラスト比の下限。下回れば
        **ValueError**(背景と同化した文字は誰も気づけないので通さない)。
        **限界(正直に)**: 比べる相手は板の下の**平均色**なので、
        白と黒が半々に混じった写真の上に ``box_alpha=0`` で置くと、平均は
        中間灰になり検査を通ってしまう(白い部分の上の文字は読めない)。
        地が荒れている場所では ``box_alpha`` を上げて板を効かせること ――
        この検査は「板を忘れた」を捕まえるためのもので、
        「板があっても読めない」まで保証はしない。
    border : int
        板の枠線の太さ(0 で枠なし)。色は ``border_color`` か ``color``。
    style : dict or None
        枠線を引く :func:`imagedraw.draw_polyline` へ**素通し**する引数。

    Returns
    -------
    ndarray
        同じ shape の新しい配列。

    Raises
    ------
    ValueError
        板が画像からはみ出す / 文字が収まらない / コントラスト不足 /
        未知の役割名・アンカー / 負の余白。
    """
    a = _prep(img)
    if pad < 0:
        raise ValueError(f"pad must be >= 0 (got: {pad})")
    if not (0.0 <= float(box_alpha) <= 1.0):
        raise ValueError(f"box_alpha must be within [0,1] (got: {box_alpha})")
    if border < 0:
        raise ValueError(f"border must be >= 0 (got: {border})")
    _finite("xy", xy)

    ink = None if text_color is None else _rgb(text_color, scheme)
    plate = _rgb(_PLATE_RGB if box_color is None else box_color, scheme)
    edge = _rgb(color if border_color is None else border_color, scheme)

    inner_max = None if max_width is None else int(max_width) - 2 * pad
    if inner_max is not None and inner_max <= 0:
        raise ValueError(f"max_width {max_width} leaves no room for text after pad={pad}")
    m = measure_text(text, font_size=font_size, font_path=font_path,
                     max_width=inner_max, min_font_size=min_font_size,
                     line_spacing=line_spacing, wrap=wrap, bold=bold, italic=italic)
    bw, bh = m["width"] + 2 * pad, m["height"] + 2 * pad
    x0, y0 = _anchor_origin(anchor, int(round(xy[0])), int(round(xy[1])), bw, bh)
    _check_inside(a, (x0, y0, bw, bh), name="text box", what="text plate")

    # 板 → 文字 の順で重ねる(逆にすると文字が板の下に沈む)。
    if box_alpha > 0.0:
        w = np.zeros(a.shape[:2], dtype=np.float64)
        w[y0:y0 + bh, x0:x0 + bw] = 1.0
        a = _blend(a, w, _channel_color(a, plate, scheme), box_alpha)

    # 実際に文字の下に出る色でコントラストを測る(板が半透明なら下地が透ける)。
    ink = _pick_ink(a, (x0, y0, bw, bh), ink, min_contrast, scheme, "label")

    mask = _text_mask(a.shape[:2], m["lines"], m["font"], x0 + pad, y0 + pad,
                      m["line_height"], bold=bold, italic=italic)
    a = _blend(a, mask, _channel_color(a, ink, scheme), 1.0)

    if border > 0:
        pts = [(x0, y0), (x0 + bw - 1, y0), (x0 + bw - 1, y0 + bh - 1), (x0, y0 + bh - 1)]
        a = imagedraw.draw_polyline(a, pts, color=_channel_color(a, edge, scheme),
                                    closed=True, **_style(style, border))
    return a


# ------------------------------------------------------------------ #
# 指し示す
# ------------------------------------------------------------------ #

def _head_polygon(p0, p1, head_len, head_width):
    """p1 を先端とする矢じり三角形の 3 点(x,y)。"""
    dx, dy = float(p1[0] - p0[0]), float(p1[1] - p0[1])
    n = math.hypot(dx, dy)
    if n < 1e-12:
        raise ValueError("arrow endpoints coincide — direction is undefined")
    ux, uy = dx / n, dy / n
    bx, by = p1[0] - ux * head_len, p1[1] - uy * head_len
    px, py = -uy, ux
    return [(p1[0], p1[1]),
            (bx + px * head_width / 2.0, by + py * head_width / 2.0),
            (bx - px * head_width / 2.0, by - py * head_width / 2.0)], (bx, by)


def arrow(img, p0, p1, color="emphasis", width=2, head_len=12.0, head_width=9.0,
          scheme="okabe_ito", style=None):
    """``p0`` から ``p1`` へ矢印(軸は :func:`imagedraw.draw_line`、矢じりは塗り)。

    Parameters
    ----------
    p0, p1 : (x, y)
        起点・先端。**x=col, y=row**。
    head_len, head_width : float
        矢じりの長さ・幅[px]。``0`` で線分のみ。軸より矢じりが長い短距離の
        矢印では、矢じりを軸長の 8 割まで**相似に縮める**(そうしないと
        矢じりの根元が起点の手前に来て、軸が逆向きに描かれる)。
    style : dict or None
        軸線を引く :func:`imagedraw.draw_line` への素通し引数(破線など)。

    Returns
    -------
    ndarray

    Raises
    ------
    ValueError
        端点が非有限/一致、負の太さ・矢じり寸法、両端とも画像の外。
    """
    a = _prep(img)
    _finite("p0/p1", p0, p1)
    if width < 1:
        raise ValueError(f"width must be >= 1 (got: {width})")
    if head_len < 0 or head_width < 0:
        raise ValueError(f"head_len/head_width must be >= 0 (got: {head_len}, {head_width})")
    if float(p0[0]) == float(p1[0]) and float(p0[1]) == float(p1[1]):
        raise ValueError(
            f"arrow endpoints coincide at {tuple(p0)} — an arrow with no direction points at "
            "nothing; it would be drawn as a dot and read as a marker")
    H, W = a.shape[:2]
    inside = [(0 <= p[0] <= W - 1 and 0 <= p[1] <= H - 1) for p in (p0, p1)]
    if not any(inside):
        raise ValueError(
            f"arrow {tuple(p0)}->{tuple(p1)} lies entirely outside the {W}x{H} image "
            "(imagedraw would clamp it to the border and draw a wrong line)")
    col = _channel_color(a, color, scheme)
    if head_len > 0.0 and head_width > 0.0:
        # 矢じりが軸より長いと、根元が起点の**手前**に来て軸が逆向きに描かれる。
        # 短い矢印では矢じりを相似に縮める(絵は「p0 から p1 への矢印」のまま)。
        span = math.hypot(float(p1[0] - p0[0]), float(p1[1] - p0[1]))
        if head_len > 0.8 * span:
            k = (0.8 * span) / head_len
            head_len, head_width = head_len * k, head_width * k
        tri, base = _head_polygon(p0, p1, head_len, head_width)
        a = imagedraw.draw_line(a, p0, base, color=col, **_style(style, width))
        a = filled_polygon(a, tri, color=color, scheme=scheme)
    else:
        a = imagedraw.draw_line(a, p0, p1, color=col, **_style(style, width))
    return a


def leader_line(img, anchor_xy, target_xy, text=None, color="emphasis", width=2,
                cap="dot", cap_size=4, elbow=True, scheme="okabe_ito",
                style=None, **text_kw):
    """引き出し線 —— 注記の位置(``anchor_xy``)から対象(``target_xy``)へ。

    ``elbow=True`` なら水平 → 斜めの 2 折れで引く(注記が本体に被りにくい)。
    端点には ``cap`` の印(``'dot'``/``'arrow'``/``'cross'``/``'none'``)を置く。
    ``text`` を渡すと ``anchor_xy`` 側に :func:`text_box` を置く。
    追加の ``**text_kw`` は :func:`text_box` へそのまま渡す。

    Raises
    ------
    ValueError
        未知の ``cap``、非有限な座標、線が画像の外。
    """
    a = _prep(img)
    _finite("anchor_xy/target_xy", anchor_xy, target_xy)
    if cap not in ("dot", "arrow", "cross", "none"):
        raise ValueError(f"cap must be 'dot'|'arrow'|'cross'|'none' (got: {cap!r})")
    H, W = a.shape[:2]
    for name, p in (("anchor_xy", anchor_xy), ("target_xy", target_xy)):
        if not (0 <= p[0] <= W - 1 and 0 <= p[1] <= H - 1):
            raise ValueError(f"{name}={tuple(p)} is outside the {W}x{H} image")
    col = _channel_color(a, color, scheme)
    ax, ay = float(anchor_xy[0]), float(anchor_xy[1])
    tx, ty = float(target_xy[0]), float(target_xy[1])
    if elbow and abs(tx - ax) > 1.0:
        mid = (ax + (tx - ax) * 0.35, ay)
        a = imagedraw.draw_polyline(a, [(ax, ay), mid, (tx, ty)], color=col,
                                    **_style(style, width))
        prev = mid
    else:
        a = imagedraw.draw_line(a, (ax, ay), (tx, ty), color=col, **_style(style, width))
        prev = (ax, ay)
    if cap == "dot":
        a = imagedraw.draw_circle(a, (tx, ty), cap_size, color=col, fill=True)
    elif cap == "cross":
        a = imagedraw.draw_markers(a, [(tx, ty)], color=col, size=cap_size,
                                   shape="cross", width=width)
    elif cap == "arrow":
        a = arrow(a, prev, (tx, ty), color=color, width=width,
                  head_len=max(6.0, 2.0 * cap_size), head_width=max(5.0, 1.6 * cap_size),
                  scheme=scheme, style=style)
    if text is not None:
        anchor = text_kw.pop("anchor", "rm" if tx >= ax else "lm")
        a = text_box(a, text, (ax, ay), color=color, anchor=anchor, scheme=scheme, **text_kw)
    return a


#: :func:`label_points` が試す配置候補(**固定順** = 決定的)。
_LABEL_OFFSETS = ((9, -9), (9, 9), (-9, -9), (-9, 9), (0, -16), (0, 16), (18, 0), (-18, 0))


def label_points(img, points, labels=None, color="reference", font_size=12,
                 pad=3, marker_size=0, scheme="okabe_ito", allow_overlap=False,
                 **text_kw):
    """点群に番号や値を振る。**重なりを避けて置く**(避けられなければ例外)。

    Parameters
    ----------
    points : (N,2)
        **(x,y)** の点列。
    labels : sequence or None
        各点の文字。None なら 1 始まりの番号。
    marker_size : int
        0 より大きければ各点に十字マーカーも打つ。
    allow_overlap : bool
        True なら重なりを許して最初の候補に置く(既定は False = 例外)。

    Returns
    -------
    ndarray

    Raises
    ------
    ValueError
        点が空 / 非有限 / labels の数が合わない / どの候補位置でも
        既存のラベルと重なる(``allow_overlap=False`` のとき)。
    """
    a = _prep(img)
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if pts.shape[0] == 0:
        raise ValueError("points is empty — nothing to label")
    _finite("points", pts)
    if labels is None:
        labels = [str(i + 1) for i in range(pts.shape[0])]
    labels = [str(s) for s in labels]
    if len(labels) != pts.shape[0]:
        raise ValueError(f"labels has {len(labels)} entries for {pts.shape[0]} points")

    taken = []
    for (x, y), text in zip(pts, labels):
        m = measure_text(text, font_size=font_size, min_font_size=text_kw.get("min_font_size", 9),
                         font_path=text_kw.get("font_path"))
        bw, bh = m["width"] + 2 * pad, m["height"] + 2 * pad
        placed = None
        for dx, dy in _LABEL_OFFSETS:
            anchor = ("l" if dx >= 0 else "r") + ("b" if dy < 0 else ("t" if dy > 0 else "m"))
            ox, oy = _anchor_origin(anchor, int(round(x + dx)), int(round(y + dy)), bw, bh)
            if ox < 0 or oy < 0 or ox + bw > a.shape[1] or oy + bh > a.shape[0]:
                continue
            box = (ox, oy, bw, bh)
            if allow_overlap or not any(_overlaps(box, t) for t in taken):
                placed = (x + dx, y + dy, anchor, box)
                break
        if placed is None:
            raise ValueError(
                f"label {text!r} for point ({x:.1f},{y:.1f}) has no free spot: every one of "
                f"the {len(_LABEL_OFFSETS)} candidate offsets either leaves the image or "
                "collides with an already placed label — thin the points, shrink the font, "
                "or pass allow_overlap=True if a pile-up is acceptable")
        px, py, anchor, box = placed
        taken.append(box)
        if marker_size > 0:
            a = imagedraw.draw_markers(a, [(x, y)], color=_channel_color(a, color, scheme),
                                       size=marker_size, shape="cross", width=1)
        a = text_box(a, text, (px, py), color=color, anchor=anchor, pad=pad,
                     font_size=font_size, scheme=scheme, **text_kw)
    return a


def _overlaps(r0, r1):
    return not (r0[0] + r0[2] <= r1[0] or r1[0] + r1[2] <= r0[0] or
                r0[1] + r0[3] <= r1[1] or r1[1] + r1[3] <= r0[1])


def crosshair(img, xy, color="emphasis", width=1, gap=6, extent=None,
              scheme="okabe_ito", style=None):
    """断面の交差線(MPR で使う)。``gap`` だけ中心を空けて視点を隠さない。

    Parameters
    ----------
    xy : (x, y)
        交点。
    gap : int
        中心を空ける半径 [px] (0 で全通し)。
    extent : float or None
        中心からの腕の長さ[px]。None なら画像の端まで。 / Arm length in pixels, or to the edge.

    Raises
    ------
    ValueError
        交点が画像の外、負の gap/extent。
    """
    a = _prep(img)
    _finite("xy", xy)
    H, W = a.shape[:2]
    x, y = float(xy[0]), float(xy[1])
    if not (0 <= x <= W - 1 and 0 <= y <= H - 1):
        raise ValueError(f"crosshair centre {(x, y)} is outside the {W}x{H} image")
    if gap < 0:
        raise ValueError(f"gap must be >= 0 (got: {gap})")
    if extent is not None and extent <= 0:
        raise ValueError(f"extent must be positive (got: {extent})")
    x0, x1 = (0.0, W - 1.0) if extent is None else (max(0.0, x - extent), min(W - 1.0, x + extent))
    y0, y1 = (0.0, H - 1.0) if extent is None else (max(0.0, y - extent), min(H - 1.0, y + extent))
    col = _channel_color(a, color, scheme)
    kw = _style(style, width)
    for p, q in (((x0, y), (x - gap, y)), ((x + gap, y), (x1, y)),
                 ((x, y0), (x, y - gap)), ((x, y + gap), (x, y1))):
        if q[0] >= p[0] and q[1] >= p[1]:
            a = imagedraw.draw_line(a, p, q, color=col, **kw)
    return a


# ------------------------------------------------------------------ #
# 図の備品(凡例 / カラーバー / スケールバー)
# ------------------------------------------------------------------ #

def legend_box(img, entries, xy, anchor="lt", swatch=14, row_gap=4, pad=8,
               font_size=13, box_color=None, box_alpha=0.72, markers=False,
               scheme="okabe_ito", font_path=None, min_font_size=9, style=None,
               border=1, border_color="neutral"):
    """色 × 説明の凡例。**箱の高さは要素数から閉形式で決まる**。

    ``height = 2*pad + n*row_h + (n-1)*row_gap`` (``row_h = max(swatch, 文字高)``)。

    Parameters
    ----------
    entries : sequence
        ``(color, text)`` の並び。``color`` は役割名でも RGB でもよい。
    markers : bool
        True なら役割名に対応する :data:`palette.ROLE_MARKERS` の記号を
        説明の前に付ける(**色だけに意味を載せない**ため)。役割名でない
        要素には記号が無いので付かない。

    Returns
    -------
    ndarray

    Raises
    ------
    ValueError
        entries が空 / 形が ``(color, text)`` でない / 箱が画像からはみ出す /
        未知の役割名。
    """
    a = _prep(img)
    items = list(entries)
    if not items:
        raise ValueError("entries is empty — a legend with no rows is a lie about the figure")
    rows = []
    for i, ent in enumerate(items):
        if not (isinstance(ent, (tuple, list)) and len(ent) == 2):
            raise ValueError(f"entries[{i}] must be a (color, text) pair (got: {ent!r})")
        col, text = ent
        text = str(text)
        if markers and isinstance(col, str) and col in palette.ROLE_MARKERS:
            text = f"{palette.ROLE_MARKERS[col]} {text}"
        rows.append((col, text))
    if pad < 0 or row_gap < 0 or swatch < 1:
        raise ValueError(f"pad/row_gap must be >= 0 and swatch >= 1 (got: {pad}, {row_gap}, {swatch})")

    ms = [measure_text(t, font_size=font_size, font_path=font_path,
                       min_font_size=min_font_size) for _, t in rows]
    row_h = max(int(swatch), max(m["height"] for m in ms))
    text_w = max(m["width"] for m in ms)
    bw = 2 * pad + int(swatch) + 8 + text_w
    bh = 2 * pad + len(rows) * row_h + (len(rows) - 1) * int(row_gap)
    x0, y0 = _anchor_origin(anchor, int(round(xy[0])), int(round(xy[1])), bw, bh)
    _check_inside(a, (x0, y0, bw, bh), name="legend", what="legend box")

    plate = _rgb(_PLATE_RGB if box_color is None else box_color, scheme)
    if box_alpha > 0.0:
        w = np.zeros(a.shape[:2], dtype=np.float64)
        w[y0:y0 + bh, x0:x0 + bw] = 1.0
        a = _blend(a, w, _channel_color(a, plate, scheme), box_alpha)
    if border > 0:
        pts = [(x0, y0), (x0 + bw - 1, y0), (x0 + bw - 1, y0 + bh - 1), (x0, y0 + bh - 1)]
        a = imagedraw.draw_polyline(a, pts, color=_channel_color(a, border_color, scheme),
                                    closed=True, **_style(style, border))
    for i, ((col, text), m) in enumerate(zip(rows, ms)):
        ry = y0 + pad + i * (row_h + int(row_gap))
        sw = np.zeros(a.shape[:2], dtype=np.float64)
        sy = ry + (row_h - int(swatch)) // 2
        sw[sy:sy + int(swatch), x0 + pad:x0 + pad + int(swatch)] = 1.0
        a = _blend(a, sw, _channel_color(a, col, scheme), 1.0)
        a = text_box(a, text, (x0 + pad + int(swatch) + 8, ry + row_h // 2), anchor="lm",
                     pad=0, box_alpha=0.0, font_size=m["font_size"], font_path=font_path,
                     min_font_size=min_font_size, scheme=scheme)
    return a


def color_bar(img, lut, rect, vmin=0.0, vmax=1.0, unit="", label_fmt="{:g}",
              orientation="vertical", font_size=12, font_path=None,
              scheme="okabe_ito", border=1, border_color="neutral",
              text_color=None, style=None):
    """LUT の凡例(カラーバー)。最小・最大・単位のラベルつき。

    Parameters
    ----------
    lut : (n,3) or (n,)
        色対応表。float [0,1]。:func:`palette.diverging_lut` の出力をそのまま。
    rect : (x, y, w, h)
        バーの矩形(左上基準)。
    vmin, vmax : float
        両端の値。``vmin == vmax`` は**目盛りの意味が消える**ので ValueError。
    orientation : {'vertical','horizontal'}
        ``'vertical'`` は **上が vmax**(row は下向きなので LUT を反転する)。

    Returns
    -------
    ndarray

    Raises
    ------
    ValueError
        LUT の形/値域、矩形のはみ出し、vmin==vmax、未知の orientation。
    """
    a = _prep(img)
    t = np.asarray(lut, dtype=np.float64)
    if t.ndim == 1:
        t = np.repeat(t[:, None], 3, axis=1)
    if t.ndim != 2 or t.shape[1] < 3 or t.shape[0] < 2:
        raise ValueError(f"lut must be (n>=2, 3) float in [0,1] (got: {t.shape})")
    if not np.all(np.isfinite(t)) or t.min() < 0.0 or t.max() > 1.0:
        raise ValueError("lut values must be finite and within [0,1]")
    if orientation not in ("vertical", "horizontal"):
        raise ValueError(f"orientation must be 'vertical'|'horizontal' (got: {orientation!r})")
    _finite("vmin/vmax", vmin, vmax)
    if float(vmin) == float(vmax):
        raise ValueError(f"vmin == vmax == {vmin} — a colour bar over a zero range says nothing")
    x, y, w, h = _rect(rect)
    _check_inside(a, (x, y, w, h), name="color bar", what="colour bar")

    n = t.shape[0]
    if orientation == "vertical":
        idx = np.clip(((h - 1 - np.arange(h)) * (n - 1) // max(1, h - 1)), 0, n - 1)
        band = t[idx][:, None, :].repeat(w, axis=1)
    else:
        idx = np.clip((np.arange(w) * (n - 1) // max(1, w - 1)), 0, n - 1)
        band = t[idx][None, :, :].repeat(h, axis=0)
    if a.ndim == 2:
        a[y:y + h, x:x + w] = band.mean(axis=2)
    else:
        c = a.shape[2]
        blk = band[:, :, :3]
        if c == 1:
            a[y:y + h, x:x + w, 0] = blk.mean(axis=2)
        else:
            a[y:y + h, x:x + w, :3] = blk
            if c == 4:
                a[y:y + h, x:x + w, 3] = 1.0
    if border > 0:
        pts = [(x, y), (x + w - 1, y), (x + w - 1, y + h - 1), (x, y + h - 1)]
        a = imagedraw.draw_polyline(a, pts, color=_channel_color(a, border_color, scheme),
                                    closed=True, **_style(style, border))

    hi = label_fmt.format(float(vmax)) + (f" {unit}" if unit else "")
    lo = label_fmt.format(float(vmin)) + (f" {unit}" if unit else "")
    if orientation == "vertical":
        a = text_box(a, hi, (x + w + 4, y), anchor="lt", pad=2, box_alpha=0.0,
                     font_size=font_size, min_font_size=min(9, int(font_size)),
                     font_path=font_path, text_color=text_color,
                     scheme=scheme)
        a = text_box(a, lo, (x + w + 4, y + h), anchor="lb", pad=2, box_alpha=0.0,
                     font_size=font_size, min_font_size=min(9, int(font_size)),
                     font_path=font_path, text_color=text_color,
                     scheme=scheme)
    else:
        a = text_box(a, lo, (x, y + h + 4), anchor="lt", pad=2, box_alpha=0.0,
                     font_size=font_size, min_font_size=min(9, int(font_size)),
                     font_path=font_path, text_color=text_color,
                     scheme=scheme)
        a = text_box(a, hi, (x + w, y + h + 4), anchor="rt", pad=2, box_alpha=0.0,
                     font_size=font_size, min_font_size=min(9, int(font_size)),
                     font_path=font_path, text_color=text_color,
                     scheme=scheme)
    return a


def scale_bar(img, length, units_per_pixel, unit="µm", xy=None, anchor="rb",
              color="neutral", thickness=5, margin=14, font_size=13, label=True,
              label_fmt="{:g}", font_path=None, scheme="okabe_ito", text_color=None):
    """物理長のスケールバー。**画素↔物理の換算は引数で受ける**(勝手に決めない)。

    バーの画素長は ``round(length / units_per_pixel)`` ―― これが構成的な真値で、
    :mod:`tests.test_annotate` はこの一致を数字で確かめている。

    Parameters
    ----------
    length : float
        バーが表す物理長(``unit`` の単位で)。
    units_per_pixel : float
        1 画素が何 ``unit`` に相当するか。倍率ではなく**分解能**を渡す。
    unit : str
        単位の表記(``'µm'``, ``'mm'``, ``'px'`` など)。
    xy : (x,y) or None
        バーの基準点。None なら ``anchor`` 側の隅から ``margin`` 内側。
    label : bool
        ``"200 µm"`` のラベルを併記するか。

    Returns
    -------
    ndarray

    Raises
    ------
    ValueError
        length / units_per_pixel が非正・非有限、画素長が 1 未満、
        バー(とラベル)が画像に収まらない。
    """
    a = _prep(img)
    _finite("length/units_per_pixel", length, units_per_pixel)
    if float(length) <= 0.0 or float(units_per_pixel) <= 0.0:
        raise ValueError(f"length and units_per_pixel must be positive "
                         f"(got: {length}, {units_per_pixel})")
    if thickness < 1 or margin < 0:
        raise ValueError(f"thickness must be >= 1 and margin >= 0 (got: {thickness}, {margin})")
    px = int(round(float(length) / float(units_per_pixel)))
    if px < 1:
        raise ValueError(
            f"{length} {unit} is {float(length) / float(units_per_pixel):.3f} px at "
            f"{units_per_pixel} {unit}/px — a bar shorter than one pixel cannot be read; "
            "pick a longer length")
    H, W = a.shape[:2]
    if px > W:
        raise ValueError(f"the bar is {px}px but the image is only {W}px wide")
    if xy is None:
        if anchor not in _ANCHORS:
            raise ValueError(f"anchor must be one of {_ANCHORS} (got: {anchor!r})")
        bx = margin if anchor[0] == "l" else (W - margin if anchor[0] == "r" else W // 2)
        by = margin if anchor[1] == "t" else (H - margin if anchor[1] == "b" else H // 2)
    else:
        _finite("xy", xy)
        bx, by = int(round(xy[0])), int(round(xy[1]))
    x0, y0 = _anchor_origin(anchor, bx, by, px, int(thickness))
    _check_inside(a, (x0, y0, px, int(thickness)), name="scale bar", what="scale bar")

    w = np.zeros(a.shape[:2], dtype=np.float64)
    w[y0:y0 + int(thickness), x0:x0 + px] = 1.0
    a = _blend(a, w, _channel_color(a, color, scheme), 1.0)
    if label:
        a = text_box(a, f"{label_fmt.format(float(length))} {unit}",
                     (x0 + px // 2, y0 - 3), anchor="cb", pad=3, box_alpha=0.55,
                     font_size=font_size, font_path=font_path, text_color=text_color,
                     scheme=scheme)
    return a


# ------------------------------------------------------------------ #
# グラフ(matplotlib を使わない)
# ------------------------------------------------------------------ #

def axes_transform(rect, xlim, ylim, invert_y=True, xscale="linear", yscale="linear"):
    """データ座標 → 画素座標の対応(**閉形式**)を作る。

    ``row は下向き`` という画像の事実と、``y は上向き`` というグラフの慣習の
    ずれを、**この 1 か所だけ**で吸収する。図のコードはこの辞書を持ち回る。

        px = x0 + (x - xmin)/(xmax - xmin) * (w - 1)
        py = y0 + (h - 1) - (y - ymin)/(ymax - ymin) * (h - 1)     # invert_y

    Parameters
    ----------
    rect : (x, y, w, h)
        描画域(左上基準、画素)。
    xlim, ylim : (lo, hi)
        データ範囲。lo == hi は**傾きが無限大**になるので ValueError。
        **lo > hi(反転軸)も許す** ―― 深度やランクを上下逆に描くため。
    invert_y : bool
        True(既定)なら ``ylim[0]`` が**下端**に来る = 普通のグラフ。
        False なら画像そのままの向き(上端が ``ylim[0]``)。
    xscale, yscale : {'linear','log'}
        ``'log'`` は常用対数。範囲に 0 以下が入れば ValueError
        (log 軸に 0 を渡して -inf を「端」として描く図は嘘になる)。

    Returns
    -------
    dict
        ``{"rect", "xlim", "ylim", "invert_y", "xscale", "yscale"}``。

    Raises
    ------
    ValueError
        矩形が不正、範囲が非有限か幅ゼロ、w か h が 2 未満、
        未知の scale、log 軸で範囲に 0 以下。
    """
    x, y, w, h = _rect(rect)
    if w < 2 or h < 2:
        raise ValueError(f"axes rect must be at least 2x2 px (got: {w}x{h})")
    _finite("xlim/ylim", xlim, ylim)
    x0, x1 = float(xlim[0]), float(xlim[1])
    y0, y1 = float(ylim[0]), float(ylim[1])
    if x0 == x1 or y0 == y1:
        raise ValueError(f"xlim/ylim must span a non-zero range (got: {xlim}, {ylim})")
    for nm, sc, lim in (("xscale", xscale, (x0, x1)), ("yscale", yscale, (y0, y1))):
        if sc not in ("linear", "log"):
            raise ValueError(f"{nm} must be 'linear'|'log' (got: {sc!r})")
        if sc == "log" and min(lim) <= 0.0:
            raise ValueError(f"a log {nm[0]} axis needs a strictly positive range (got: {lim})")
    return {"rect": (x, y, w, h), "xlim": (x0, x1), "ylim": (y0, y1),
            "invert_y": bool(invert_y), "xscale": xscale, "yscale": yscale}


def _axis_fraction(v, lim, scale):
    """データ値 → [0,1] の位置。``lim`` は反転(lo > hi)していてもよい。"""
    lo, hi = float(lim[0]), float(lim[1])
    v = np.asarray(v, dtype=np.float64)
    if scale == "log":
        if np.any(v <= 0.0):
            raise ValueError("a log axis cannot place values <= 0")
        return (np.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))
    return (v - lo) / (hi - lo)


def data_to_pixel(axes, x, y):
    """:func:`axes_transform` の対応でデータ点を画素 (x,y) に写す。

    **クリップしない** ―― ``np.clip(v, lo, hi)`` は ``lo > hi``(反転軸)の
    とき黙って ``hi`` を返し、全点が端に貼り付いた「もっともらしい嘘の図」に
    なる(この repo の生成器で実際に一度騙されている)。範囲外を弾くのは
    :func:`plot_series` の ``clip=True`` の仕事で、そこでは**例外**にする。

    Returns
    -------
    (ndarray, ndarray)
        ``px``, ``py``(float、丸めない ―― 丸めは描画側の仕事)。

    Raises
    ------
    ValueError
        log 軸に 0 以下の値を渡したとき(-inf を「端」として描く図は嘘になる)。
        ``x`` と ``y`` の長さが違うとき(下記)。

    Notes
    -----
    **長さの不一致を拒否するのは 2026-09-02 に足した**。連鎖ファザーがこの op を
    実行できるようになった直後、長さの違う 2 本の signal を渡す経路で採掘器が
    ``np.stack`` の生の ValueError で落ちて発覚した。それまでは ``x`` 7 点・
    ``y`` 3 点でも**例外を出さず、長さの違う 2 本をそのまま返していた**。

    危ないのは落ちることではなく、落ちないこと ―― 返った 2 本を ``zip`` すると
    **3 点だけが、x の先頭 3 つの位置に**描かれる。点が消えたことも、x が
    ずれたことも図からは分からない。兄弟の :func:`plot_series` は同じ状況を
    ``"x and y must have the same length"`` で拒否していたので、**同じ族の中で
    規律が割れていた**(片方だけ直しても再発する型なので、文言も揃えてある)。

    空の入力(``axes`` が空の dict)は ValueError。
    """
    if isinstance(axes, dict) and len(axes) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("data_to_pixel: axes is empty — pass a non-empty dict")
    rx, ry, rw, rh = axes["rect"]
    n_x = np.size(np.asarray(x))
    n_y = np.size(np.asarray(y))
    if n_x != n_y:
        raise ValueError(
            f"x and y must have the same length (got: {n_x} and {n_y}); "
            "returning two arrays of different lengths would let the caller zip them "
            "and silently plot the shorter one against the wrong coordinates"
        )
    fx = _axis_fraction(x, axes["xlim"], axes.get("xscale", "linear"))
    fy = _axis_fraction(y, axes["ylim"], axes.get("yscale", "linear"))
    px = rx + fx * (rw - 1)
    py = ry + (rh - 1) - fy * (rh - 1) if axes["invert_y"] else ry + fy * (rh - 1)
    return px, py


def nice_ticks(lo, hi, n=5, scale="linear"):
    """[lo, hi] を覆う「切りのよい」目盛り値(1/2/5 × 10^k、**閉形式**)。

    端は**含める**(``lo`` や ``hi`` がちょうど目盛りに乗るなら必ず出る)。
    浮動小数の丸めで端が 1 個落ちる off-by-one を避けるため、判定には
    ``step*1e-9`` の許容を使う。

    ``scale='log'`` では 1/2/5 × 10^k の**十進の刻み**を返す(等間隔の刻みを
    log 軸に置くと、目盛りが右へ行くほど潰れて読めなくなる)。

    Raises
    ------
    ValueError
        lo == hi、非有限、n < 1、log で lo か hi が 0 以下。
    """
    _finite("lo/hi", lo, hi)
    lo, hi = float(lo), float(hi)
    if lo == hi:
        raise ValueError(f"lo == hi == {lo} — no tick spacing exists for a zero range")
    if lo > hi:
        lo, hi = hi, lo
    n = int(n)
    if n < 1:
        raise ValueError(f"n must be >= 1 (got: {n})")
    if scale not in ("linear", "log"):
        raise ValueError(f"scale must be 'linear'|'log' (got: {scale!r})")
    if scale == "log":
        if lo <= 0.0:
            raise ValueError(f"log ticks need a strictly positive range (got: {(lo, hi)})")
        out = []
        for k in range(int(math.floor(math.log10(lo))), int(math.floor(math.log10(hi))) + 1):
            for m in (1.0, 2.0, 5.0):
                v = m * 10.0 ** k
                if lo * (1 - 1e-9) <= v <= hi * (1 + 1e-9):
                    out.append(v)
        return np.asarray(out, dtype=np.float64)
    raw = (hi - lo) / n
    mag = 10.0 ** math.floor(math.log10(raw))
    norm = raw / mag
    step = mag * (1.0 if norm <= 1.0 else (2.0 if norm <= 2.0 else (5.0 if norm <= 5.0 else 10.0)))
    eps = step * 1e-9
    first = math.ceil(lo / step - 1e-9)
    k = int(math.floor(hi / step + 1e-9) - first) + 1
    if k < 1:
        return np.array([], dtype=np.float64)
    vals = (first + np.arange(k)) * step
    return vals[(vals >= lo - eps) & (vals <= hi + eps)]


def _auto_ticks(axes, which):
    """軸の scale に合った既定の目盛り(``ticks``/``grid_lines`` が使う)。"""
    lim = axes["xlim"] if which == "x" else axes["ylim"]
    scale = axes.get("xscale" if which == "x" else "yscale", "linear")
    return nice_ticks(lim[0], lim[1], scale=scale)


def axes_frame(img, axes, color="neutral", width=1, box=True, scheme="okabe_ito",
               style=None):
    """軸の枠(``box=True`` で四辺、False で左と下の 2 辺だけ)。

    ``style`` は :func:`imagedraw.draw_polyline` / :func:`imagedraw.draw_line`
    へ素通し。

    Raises
    ------
    ValueError
        枠が画像からはみ出す。
    """
    a = _prep(img)
    x, y, w, h = axes["rect"]
    _check_inside(a, (x, y, w, h), name="axes rect", what="axes frame")
    col = _channel_color(a, color, scheme)
    kw = _style(style, width)
    if box:
        pts = [(x, y), (x + w - 1, y), (x + w - 1, y + h - 1), (x, y + h - 1)]
        return imagedraw.draw_polyline(a, pts, color=col, closed=True, **kw)
    a = imagedraw.draw_line(a, (x, y), (x, y + h - 1), color=col, **kw)
    return imagedraw.draw_line(a, (x, y + h - 1), (x + w - 1, y + h - 1), color=col, **kw)


def grid_lines(img, axes, xticks=None, yticks=None, color="neutral", width=1,
               alpha=0.35, scheme="okabe_ito", style=None):
    """格子。目盛り値を渡さなければ :func:`nice_ticks` が決める。

    ``alpha`` は格子を薄く敷くための重み(データ線より前に出ないように)。

    Raises
    ------
    ValueError
        alpha が [0,1] の外。
    """
    a = _prep(img)
    if not (0.0 <= float(alpha) <= 1.0):
        raise ValueError(f"alpha must be within [0,1] (got: {alpha})")
    x, y, w, h = axes["rect"]
    _check_inside(a, (x, y, w, h), name="axes rect", what="grid")
    xt = _auto_ticks(axes, "x") if xticks is None else np.asarray(xticks, dtype=np.float64)
    yt = _auto_ticks(axes, "y") if yticks is None else np.asarray(yticks, dtype=np.float64)
    col = _channel_color(a, color, scheme)
    kw = _style(style, width)
    base = a
    over = a.copy()
    for v in np.atleast_1d(xt):
        px, _ = data_to_pixel(axes, v, axes["ylim"][0])
        over = imagedraw.draw_line(over, (float(px), y), (float(px), y + h - 1), color=col, **kw)
    for v in np.atleast_1d(yt):
        _, py = data_to_pixel(axes, axes["xlim"][0], v)
        over = imagedraw.draw_line(over, (x, float(py)), (x + w - 1, float(py)), color=col, **kw)
    # **線が乗った画素だけ**を混ぜる。全面に ``base*(1-a) + over*a`` を掛けると、
    # 線の無いところも ``base*0.65 + base*0.35`` を通って 1 ulp 動き、格子を
    # 重ねるたびに絵がじりじり変わる(重ねても等しいことを test が確かめている)。
    touched = np.any(over != base, axis=-1) if base.ndim == 3 else (over != base)
    if not touched.any():
        return base.copy()
    sel = touched[..., None] if base.ndim == 3 else touched
    return np.where(sel, base * (1.0 - alpha) + over * alpha, base)


def ticks(img, axes, xticks=None, yticks=None, color="neutral", width=1,
          tick_len=5, label=True, label_fmt="{:g}", font_size=11, font_path=None,
          scheme="okabe_ito", text_color=None, style=None):
    """目盛りとその数値。**位置は閉形式**(:func:`data_to_pixel` そのもの)。

    目盛りは枠の**外側**へ ``tick_len`` px 出す。ラベルは目盛りの外側に置くので、
    軸の周りに余白が無ければ :func:`text_box` の境界検査が例外にする
    (= 図の外に文字が消える事故が起きない)。

    Raises
    ------
    ValueError
        tick_len が負、ラベルが画像に収まらない。
    """
    a = _prep(img)
    if tick_len < 0:
        raise ValueError(f"tick_len must be >= 0 (got: {tick_len})")
    x, y, w, h = axes["rect"]
    xt = _auto_ticks(axes, "x") if xticks is None else np.asarray(xticks, dtype=np.float64)
    yt = _auto_ticks(axes, "y") if yticks is None else np.asarray(yticks, dtype=np.float64)
    col = _channel_color(a, color, scheme)
    kw = _style(style, width)
    for v in np.atleast_1d(xt):
        px, _ = data_to_pixel(axes, float(v), axes["ylim"][0])
        a = imagedraw.draw_line(a, (float(px), y + h - 1), (float(px), y + h - 1 + tick_len),
                                color=col, **kw)
        if label:
            a = text_box(a, label_fmt.format(float(v)), (float(px), y + h + tick_len + 2),
                         anchor="ct", pad=1, box_alpha=0.0, font_size=font_size,
                         font_path=font_path, text_color=text_color, scheme=scheme)
    for v in np.atleast_1d(yt):
        _, py = data_to_pixel(axes, axes["xlim"][0], float(v))
        a = imagedraw.draw_line(a, (x - tick_len, float(py)), (x, float(py)), color=col, **kw)
        if label:
            a = text_box(a, label_fmt.format(float(v)), (x - tick_len - 3, float(py)),
                         anchor="rm", pad=1, box_alpha=0.0, font_size=font_size,
                         font_path=font_path, text_color=text_color, scheme=scheme)
    return a


def plot_series(img, axes, x, y, kind="line", color="reference", width=2,
                marker_size=3, baseline=None, bar_width=0.7, clip=True,
                scheme="okabe_ito", style=None):
    """折れ線・散布・棒を描く。**データ座標**で受ける(画素は axes が決める)。

    Parameters
    ----------
    axes : dict
        :func:`axes_transform` の返り。
    x, y : 1-D
        同じ長さの系列。**空は ValueError**(空のグラフは「データが無い」のか
        「描き忘れ」なのか区別がつかない)。
    kind : {'line','scatter','bar'}
    baseline : float or None
        ``kind='bar'`` の基準値。None なら ``ylim`` の下端。
    bar_width : float
        棒の幅(隣り合う x 間隔に対する比 ∈ (0,1])。
    clip : bool
        True なら描画域の外に出る点を**例外**にする(黙って端に張り付く
        :mod:`imagedraw` のクランプは、嘘の折れ線を描いてしまう)。

    Raises
    ------
    ValueError
        長さ不一致 / 空 / 非有限 / 未知の kind / clip=True で範囲外。
    """
    a = _prep(img)
    xa = np.asarray(x, dtype=np.float64).ravel()
    ya = np.asarray(y, dtype=np.float64).ravel()
    if xa.size == 0 or ya.size == 0:
        raise ValueError("x/y is empty — an empty series draws nothing and hides the fact")
    if xa.size != ya.size:
        raise ValueError(f"x and y must have the same length (got: {xa.size} and {ya.size})")
    _finite("x/y", xa, ya)
    if kind not in ("line", "scatter", "bar"):
        raise ValueError(f"kind must be 'line'|'scatter'|'bar' (got: {kind!r})")
    if kind == "line" and xa.size < 2:
        raise ValueError("kind='line' needs at least 2 points (use kind='scatter' for one)")
    if not (0.0 < float(bar_width) <= 1.0):
        raise ValueError(f"bar_width must be within (0,1] (got: {bar_width})")
    rx, ry, rw, rh = axes["rect"]
    _check_inside(a, (rx, ry, rw, rh), name="axes rect", what="plot area")
    if clip:
        xlo, xhi = sorted(axes["xlim"])
        ylo, yhi = sorted(axes["ylim"])
        bad = int(np.count_nonzero((xa < xlo) | (xa > xhi) | (ya < ylo) | (ya > yhi)))
        if bad:
            raise ValueError(
                f"{bad} of {xa.size} points fall outside xlim={axes['xlim']} / "
                f"ylim={axes['ylim']}; they would be clamped onto the frame and read as "
                "real data — widen the limits or pass clip=False on purpose")
    px, py = data_to_pixel(axes, xa, ya)
    col = _channel_color(a, color, scheme)
    if kind == "line":
        return imagedraw.draw_polyline(a, np.stack([px, py], axis=1), color=col,
                                       **_style(style, width))
    if kind == "scatter":
        return imagedraw.draw_markers(a, np.stack([px, py], axis=1), color=col,
                                      size=marker_size, shape="dot", width=width)
    base = float(axes["ylim"][0]) if baseline is None else float(baseline)
    _, pb = data_to_pixel(axes, axes["xlim"][0], base)
    step = float(np.min(np.diff(np.sort(px)))) if xa.size > 1 else float(rw)
    bw = max(1, int(round(step * float(bar_width))))
    H, W = a.shape[:2]
    for cx, cy in zip(px, py):
        x0 = int(round(cx - bw / 2.0))
        y0, y1 = sorted((int(round(cy)), int(round(float(pb)))))
        x0 = max(rx, min(x0, rx + rw - 1))
        x1 = min(rx + rw, x0 + bw)
        y0 = max(ry, min(y0, ry + rh - 1))
        y1 = max(y0 + 1, min(y1 + 1, ry + rh))
        w = np.zeros((H, W), dtype=np.float64)
        w[y0:y1, x0:x1] = 1.0
        a = _blend(a, w, col, 1.0)
    return a


# ------------------------------------------------------------------ #
# 重ね(α 合成)
# ------------------------------------------------------------------ #

def _mask_weights(a, mask):
    """マスクを [0,1] の重み ``(H,W)`` にする。**形も値域もここで死ぬ**。

    :func:`overlay_mask` と :func:`annotate_invert` が同じ規則を使うための
    共有ヘルパ。片方だけ緩い、が起きないようにここ 1 か所に置く。
    """
    if np.iscomplexobj(mask):
        raise ValueError("annotate: mask must be a real-valued array")
    try:
        require_finite(mask, "annotate: mask")
    except ValueError as exc:
        raise ValueError("annotate: mask contains non-finite values") from exc
    m = np.asarray(mask)
    if m.shape != a.shape[:2]:
        raise ValueError(
            f"mask shape {m.shape} does not match the image {a.shape[:2]} — if you passed "
            "an (x,y)-shaped array, transpose it: masks are indexed [row, col]")
    if m.dtype == bool:
        return m.astype(np.float64)
    wgt = np.asarray(m, dtype=np.float64)
    if not np.all(np.isfinite(wgt)):
        raise ValueError("mask holds non-finite values")
    if wgt.min() < 0.0 or wgt.max() > 1.0:
        raise ValueError(f"mask weights must be within [0,1] (got: [{wgt.min()}, {wgt.max()}])")
    return wgt


def overlay_mask(img, mask, color="wrong", alpha=0.45, outline=0,
                 outline_color=None, scheme="okabe_ito", style: str | None = None):
    """2 値マスクを α で重ねる。**厳密に ``a*f + (1-a)*b``**。

    Parameters
    ----------
    mask : (H,W)
        画像と同じ大きさの真偽(または [0,1] の重み)。
        **形が違えば例外** ―― (row,col) と (x,y) の取り違えはここで死ぬ。
    alpha : float
        マスク側の重み。
    outline : int
        0 より大きければマスクの輪郭を太さ ``outline`` で描く。

    Raises
    ------
    ValueError
        形の不一致 / alpha が [0,1] の外 / mask に非有限。
    """
    a = _prep(img)
    wgt = _mask_weights(a, mask)
    alpha = require_positive_finite(alpha, "alpha", "overlay_mask", allow_zero=True)
    outline = require_int_param(outline, "outline", "overlay_mask", minimum=0)
    if alpha > 1.0:
        raise ValueError(f"alpha must be within [0,1] (got: {alpha})")
    col = _channel_color(a, color, scheme)
    out = _blend(a, wgt, col, alpha)
    if outline > 0:
        from scipy import ndimage
        b = wgt > 0.5
        edge = b ^ ndimage.binary_erosion(b)
        oc = _channel_color(a, color if outline_color is None else outline_color, scheme)
        out = _blend(out, edge.astype(np.float64), oc, 1.0)
        if outline > 1:
            out = _blend(out, ndimage.binary_dilation(edge, iterations=int(outline) - 1
                                                      ).astype(np.float64), oc, 1.0)
    return out


def overlay_labels(img, labels, alpha=0.5, colors=None, scheme="okabe_ito",
                   background=0):
    """色ラベル図を α で重ねる。**同じラベル番号には常に同じ色**。

    Parameters
    ----------
    labels : (H,W) int
        ラベル番号の地図。``background``(既定 0)は透明。
    colors : (k,3) or None
        番号 → 色。None なら Okabe–Ito 8 色を番号順に周回する
        (乱数を使わないので、同じラベル図なら常に同じ絵になる)。

    Raises
    ------
    ValueError
        形の不一致 / 負のラベル / alpha が [0,1] の外 / colors の形。
    """
    a = _prep(img)
    lab = np.asarray(labels)
    if lab.shape != a.shape[:2]:
        raise ValueError(f"labels shape {lab.shape} does not match the image {a.shape[:2]}")
    if not np.issubdtype(lab.dtype, np.integer):
        if not np.all(np.isfinite(lab)) or not np.all(lab == np.round(lab)):
            raise ValueError("labels must be integers (a label map is a set of ids, not a picture)")
        lab = lab.astype(np.int64)
    if lab.min() < 0:
        raise ValueError(f"labels must be >= 0 (got min {lab.min()})")
    if not (0.0 <= float(alpha) <= 1.0):
        raise ValueError(f"alpha must be within [0,1] (got: {alpha})")
    if colors is None:
        cyc = np.asarray([palette._OKABE_ITO[k] for k in
                          ("blue", "orange", "green", "purple", "sky", "vermillion",
                           "yellow", "black")], dtype=np.float64)
    else:
        cyc = np.asarray(colors, dtype=np.float64)
        if cyc.ndim != 2 or cyc.shape[1] < 3 or cyc.shape[0] < 1:
            raise ValueError(f"colors must be (k>=1, 3) (got: {cyc.shape})")
        if not np.all(np.isfinite(cyc)) or cyc.min() < 0.0 or cyc.max() > 1.0:
            raise ValueError("colors must be finite and within [0,1]")
    out = a
    front = lab != int(background)
    turn = (lab.astype(np.int64) - 1) % cyc.shape[0]
    for k in np.unique(turn[front]):          # 番号ごとでなく色ごとに 1 回塗る(領域は重ならないので同じ値)
        out = _blend(out, (front & (turn == k)).astype(np.float64), _channel_color(a, cyc[k], scheme), alpha)
    return out


# ------------------------------------------------------------------ #
# 組み立て(拡大の差し込み / 並べて比較)
# ------------------------------------------------------------------ #

def zoom_inset(img, src_rect, dst_xy, factor=3, color="emphasis", width=2,
               connect=True, scheme="okabe_ito", style=None):
    """拡大の差し込み ―― 元図に**枠**と**引き出し線**を付ける。

    拡大は ``np.repeat`` の**最近傍**(整数倍)。補間しないのは、拡大図が
    「元の画素そのもの」であることを保証するため(滑らかにすると、無かった
    構造が生まれたように見える)。

    Parameters
    ----------
    src_rect : (x, y, w, h)
        拡大元。
    dst_xy : (x, y)
        差し込み先の**左上**。
    factor : int
        整数の拡大率(>= 1)。
    connect : bool
        True なら元枠と差し込み枠の対応する角を 2 本の線で結ぶ。

    Raises
    ------
    ValueError
        factor が 1 未満か非整数、元枠/差し込みが画像からはみ出す。
    """
    a = _prep(img)
    f = int(factor)
    if f != factor or f < 1:
        raise ValueError(f"factor must be an integer >= 1 (got: {factor!r})")
    sx, sy, sw, sh = _rect(src_rect, "src_rect")
    _check_inside(a, (sx, sy, sw, sh), name="src_rect", what="zoom source")
    _finite("dst_xy", dst_xy)
    dx, dy = int(round(dst_xy[0])), int(round(dst_xy[1]))
    dw, dh = sw * f, sh * f
    _check_inside(a, (dx, dy, dw, dh), name="inset", what="zoom inset")

    crop = a[sy:sy + sh, sx:sx + sw]
    big = np.repeat(np.repeat(crop, f, axis=0), f, axis=1)
    a[dy:dy + dh, dx:dx + dw] = big
    col = _channel_color(a, color, scheme)
    kw = _style(style, width)
    for (x, y, w, h) in ((sx, sy, sw, sh), (dx, dy, dw, dh)):
        pts = [(x, y), (x + w - 1, y), (x + w - 1, y + h - 1), (x, y + h - 1)]
        a = imagedraw.draw_polyline(a, pts, color=col, closed=True, **kw)
    if connect:
        # 対応する角を結ぶ(差し込みが右にあるなら左上-左上 / 左下-左下)。
        if dx >= sx:
            pairs = (((sx + sw - 1, sy), (dx, dy)), ((sx + sw - 1, sy + sh - 1), (dx, dy + dh - 1)))
        else:
            pairs = (((sx, sy), (dx + dw - 1, dy)), ((sx, sy + sh - 1), (dx + dw - 1, dy + dh - 1)))
        for p, q in pairs:
            a = imagedraw.draw_line(a, p, q, color=col, **_style(style, max(1, width - 1)))
    return a


def compare_frame(left, right, layout="h", labels=None, divider=3, gap=0,
                  divider_color="neutral", background=0.0, label_anchor="lt",
                  label_margin=8, scheme="okabe_ito", **text_kw):
    """2 枚を並べ、境界に**仕切り**と**ラベル**を置く。

    Parameters
    ----------
    left, right : ndarray
        比べる 2 枚。大きさが違ってもよい(足りない側は ``background`` で埋める)。
        チャンネル数は揃っていること。
    layout : {'h','v'}
        ``'h'`` = 左右、``'v'`` = 上下。
    labels : (str, str) or None
        それぞれの見出し。
    divider : int
        仕切りの太さ [px] (0 で無し)。
    gap : int
        仕切りの両側に空ける余白[px]。

    Returns
    -------
    ndarray
        新しい合成画像。

    Raises
    ------
    ValueError
        チャンネル数の不一致 / 未知の layout / 負の divider・gap /
        labels が 2 要素でない。
    """
    a = _prep(left)
    b = _prep(right)
    if a.ndim != b.ndim or (a.ndim == 3 and a.shape[2] != b.shape[2]):
        raise ValueError(f"left/right channel layout differs ({a.shape} vs {b.shape})")
    if layout not in ("h", "v"):
        raise ValueError(f"layout must be 'h'|'v' (got: {layout!r})")
    if divider < 0 or gap < 0:
        raise ValueError(f"divider/gap must be >= 0 (got: {divider}, {gap})")
    if labels is not None and len(labels) != 2:
        raise ValueError(f"labels must hold exactly 2 strings (got: {len(labels)})")
    bgv = float(background)
    if not math.isfinite(bgv) or not (0.0 <= bgv <= 1.0):
        raise ValueError(f"background must be a finite value within [0,1] (got: {background})")

    sep = int(divider) + 2 * int(gap)
    if layout == "h":
        H = max(a.shape[0], b.shape[0])
        W = a.shape[1] + sep + b.shape[1]
        shape = (H, W) if a.ndim == 2 else (H, W, a.shape[2])
        out = np.full(shape, bgv, dtype=np.float64)
        if a.ndim == 3 and a.shape[2] == 4:
            out[..., 3] = 1.0                        # RGBA: keep the gutter opaque
        out[:a.shape[0], :a.shape[1]] = a
        bx = a.shape[1] + sep
        out[:b.shape[0], bx:bx + b.shape[1]] = b
        if divider > 0:
            out[:, a.shape[1] + gap:a.shape[1] + gap + divider] = _channel_color(
                out, divider_color, scheme)
        pos = ((label_margin, label_margin), (bx + label_margin, label_margin))
    else:
        H = a.shape[0] + sep + b.shape[0]
        W = max(a.shape[1], b.shape[1])
        shape = (H, W) if a.ndim == 2 else (H, W, a.shape[2])
        out = np.full(shape, bgv, dtype=np.float64)
        if a.ndim == 3 and a.shape[2] == 4:
            out[..., 3] = 1.0                        # RGBA: keep the gutter opaque (same as layout='h')
        out[:a.shape[0], :a.shape[1]] = a
        by = a.shape[0] + sep
        out[by:by + b.shape[0], :b.shape[1]] = b
        if divider > 0:
            out[a.shape[0] + gap:a.shape[0] + gap + divider, :] = _channel_color(
                out, divider_color, scheme)
        pos = ((label_margin, label_margin), (label_margin, by + label_margin))
    if labels is not None:
        for text, xy in zip(labels, pos):
            out = text_box(out, str(text), xy, anchor=label_anchor, scheme=scheme, **text_kw)
    return out


def panel_grid(panels, labels=None, ncols=3, pad=10, label_h=32, background=0.05,
               title=None, title_h=0, font_size=15, min_font_size=9, font_path=None,
               text_color=None, border=0, border_color="neutral", scheme="okabe_ito",
               style=None):
    """パネルを格子に並べ、各枠の下にラベルを敷く(montage / contact sheet)。

    生成器 6 本がそれぞれ別実装を持っていた、**この repo で最も重複していた図の
    部品**。ここでの流儀:

    * **拡大しない** ―― 小さいパネルは中央に置いて余白で埋める。引き伸ばすと
      「無い解像度がある」ように見える。
    * **ラベルは測ってから描く** ―― 入らなければ縮め、駄目なら例外
      (:func:`text_box` の境界検査に載る)。
    * セルの大きさは全パネルの最大寸で、**格子は常に矩形**。

    Parameters
    ----------
    panels : sequence of ndarray
        並べる画像(``(H,W)`` / ``(H,W,C)``、大きさはばらばらでよい)。
        チャンネルの並びは揃っていること。
    labels : sequence of str or None
        各パネルの見出し。``label_h`` が 0 なら描かない。
    ncols : int
        列数。行数は ``ceil(n/ncols)``。
    title : str or None
        全体の表題(``title_h`` が 0 なら ``font_size+14`` を自動で確保)。

    Returns
    -------
    ndarray
        新しい合成画像(float [0,1])。大きさは
        ``W = 2*pad + ncols*cw + (ncols-1)*pad``、
        ``H = title_h + 2*pad + nrows*(ch+label_h) + (nrows-1)*pad``。

    Raises
    ------
    ValueError
        panels が空 / チャンネル不一致 / ncols < 1 / 負の余白 /
        labels の数が合わない。
    """
    ps = [_prep(p) for p in panels]
    if not ps:
        raise ValueError("panels is empty — an empty contact sheet says nothing")
    ncols = int(ncols)
    if ncols < 1:
        raise ValueError(f"ncols must be >= 1 (got: {ncols})")
    if pad < 0 or label_h < 0 or title_h < 0:
        raise ValueError(f"pad/label_h/title_h must be >= 0 (got: {pad}, {label_h}, {title_h})")
    nd = ps[0].ndim
    nc = ps[0].shape[2] if nd == 3 else 0
    for i, p in enumerate(ps):
        if p.ndim != nd or (nd == 3 and p.shape[2] != nc):
            raise ValueError(f"panels[{i}] has shape {p.shape}, incompatible with {ps[0].shape}")
    if labels is not None:
        labels = [str(s) for s in labels]
        if len(labels) != len(ps):
            raise ValueError(f"labels has {len(labels)} entries for {len(ps)} panels")
    bgv = float(background)
    if not math.isfinite(bgv) or not (0.0 <= bgv <= 1.0):
        raise ValueError(f"background must be a finite value within [0,1] (got: {background})")
    cw = max(p.shape[1] for p in ps)
    ch = max(p.shape[0] for p in ps)
    nrows = (len(ps) + ncols - 1) // ncols
    W = 2 * pad + ncols * cw + (ncols - 1) * pad

    # ラベル帯・表題帯の高さは**測ってから**決める。決め打ちの高さに測っていない
    # 文字を流し込むのが、この repo で文字が隣とぶつかっていた原因。
    if labels is not None and label_h > 0:
        need = max(measure_text(s, font_size=font_size, font_path=font_path,
                                min_font_size=min_font_size, max_width=cw - 4,
                                wrap=False)["height"]
                   for s in labels) + 4
        if need > label_h:
            raise ValueError(
                f"the labels need {need}px but label_h is {label_h} — they would spill into "
                "the panel above or below; raise label_h or lower font_size")
    if title is not None:
        tm = measure_text(title, font_size=int(font_size) + 3, font_path=font_path,
                          min_font_size=min_font_size, max_width=W - 2 * pad)
        need_t = tm["height"] + 2 * 2 + 6
        if title_h <= 0:
            title_h = need_t
        elif title_h < need_t:
            raise ValueError(
                f"the title needs {need_t}px but title_h is {title_h} — raise title_h")
    cell_h = ch + int(label_h)
    H = int(title_h) + 2 * pad + nrows * cell_h + (nrows - 1) * pad
    out = np.full((H, W) if nd == 2 else (H, W, nc), bgv, dtype=np.float64)
    if nd == 3 and nc == 4:
        out[..., 3] = 1.0        # RGBA: background fills colour only — a transparent
                                 # gutter would let whatever is composited underneath
                                 # show through the padding (color_bar does the same).

    for i, p in enumerate(ps):
        r, c = divmod(i, ncols)
        x0 = pad + c * (cw + pad)
        y0 = int(title_h) + pad + r * (cell_h + pad)
        ox = x0 + (cw - p.shape[1]) // 2                      # 拡大せず中央に置く
        oy = y0 + (ch - p.shape[0]) // 2
        out[oy:oy + p.shape[0], ox:ox + p.shape[1]] = p
        if border > 0:
            pts = [(x0, y0), (x0 + cw - 1, y0), (x0 + cw - 1, y0 + ch - 1), (x0, y0 + ch - 1)]
            out = imagedraw.draw_polyline(out, pts, color=_channel_color(out, border_color, scheme),
                                          closed=True, **_style(style, int(border)))
        if labels is not None and label_h > 0:
            out = text_box(out, labels[i], (x0 + cw // 2, y0 + ch + int(label_h) // 2),
                           anchor="cm", pad=2, box_alpha=0.0, font_size=font_size,
                           min_font_size=min_font_size, font_path=font_path,
                           text_color=text_color, max_width=cw, scheme=scheme, wrap=False)
    if title is not None:
        out = text_box(out, title, (W // 2, int(title_h) // 2), anchor="cm", pad=2,
                       box_alpha=0.0, font_size=font_size + 3, min_font_size=min_font_size,
                       font_path=font_path, text_color=text_color, max_width=W - 2 * pad,
                       scheme=scheme)
    return out


# ------------------------------------------------------------------ #
# 図形(下敷き・囲み・角度)
# ------------------------------------------------------------------ #

def _grid(window):
    yy, xx = np.ogrid[window]
    return xx.astype(np.float64), yy.astype(np.float64)


def _blend_window(a, window, weight, color, alpha):
    """窓外のゼロ重みも同じ式で扱う / Preserve the zero-weight blend outside the window."""
    col = float(np.mean(color) if np.ndim(color) else color) if a.ndim == 2 else color
    tile = _blend_whole(a[window], weight, color, alpha)
    out = np.add(a, np.asarray(col) * 0.0, dtype=np.float64)
    out[window] = tile
    return out


def rounded_rect(img, rect, radius=8, color="neutral", width=2, fill=False,
                 alpha=1.0, scheme="okabe_ito"):
    """角丸の矩形(``fill=True`` で塗り)。下敷きや囲みに使う。

    Raises
    ------
    ValueError
        矩形が画像の外、radius が非有限・負・辺の半分を超える、alpha が [0,1] の外。

    描画: 画素中心から「角を丸めた矩形」までの距離で内側判定し、``fill=False``
    なら外周から ``max(1, width)`` px 幅の帯だけを載せる(距離判定の 1 段階、
    アンチエイリアスは無し)。合成は ``out = m*color + (1-m)*img`` に ``alpha`` を
    掛けたもの。

    - ``img``: ``(H, W)`` / ``(H, W, 1|3|4)``。float64 に変換し ``[0, 1]`` にクリップした
      **複製**を返す(入力は変えない)。NaN/Inf は ``ValueError``。
    - ``rect``: ``(x, y, w, h)``、x = 列・y = 行。丸めて整数化し、``w, h > 0``、
      画像内に完全に収まること(はみ出しは切り詰めず ``ValueError``)。
      占める画素は ``x .. x+w-1``、``y .. y+h-1``。
    - ``radius``: 角の半径 [px]、``0 <= radius <= min(w, h)/2``。0 で普通の矩形。
    - ``color``: ``palette`` の役割名(``"neutral"`` 等、``scheme`` で解決)か
      ``[0, 1]`` の RGB。グレー画像には RGB の平均を使う。
    - 返り値: 入力と同形の float64。

    ``text_box`` の下敷きや ``annotate_legend`` の囲みと同じ見た目を手で組むときに。
    """
    a = _prep(img)
    x, y, w, h = _rect(rect)
    _check_inside(a, (x, y, w, h), name="rect", what="rounded rectangle")
    r = float(radius)
    if not np.isfinite(r) or r < 0:
        raise ValueError(f"radius must be >= 0 (got: {radius})")
    if r > min(w, h) / 2.0:
        raise ValueError(f"radius {r} exceeds half of the shorter side ({min(w, h) / 2.0})")
    if not (0.0 <= float(alpha) <= 1.0):
        raise ValueError(f"alpha must be within [0,1] (got: {alpha})")
    window = slice(y, y + h), slice(x, x + w)
    xx, yy = _grid(window)
    x1, y1 = x + w - 1.0, y + h - 1.0
    cx = np.clip(xx, x + r, x1 - r)
    cy = np.clip(yy, y + r, y1 - r)
    d = np.hypot(xx - cx, yy - cy)
    inside = (xx >= x) & (xx <= x1) & (yy >= y) & (yy <= y1) & (d <= r + 1e-9)
    if fill:
        m = inside
    else:
        corner = (xx != cx) & (yy != cy)
        m = (inside & corner & (d >= r - max(1.0, float(width)) + 1e-9)) | (
            inside & _rect_ring(xx, yy, x, y, x1, y1, width, r))
    return _blend_window(a, window, m, _channel_color(a, color, scheme), alpha)


def _rect_ring(xx, yy, x0, y0, x1, y1, width, r):
    """角丸の直線部分の枠(角の弧は距離条件が拾う)。"""
    w = max(1.0, float(width))
    near_v = ((np.abs(xx - x0) < w) | (np.abs(xx - x1) < w)) & (yy >= y0 + r) & (yy <= y1 - r)
    near_h = ((np.abs(yy - y0) < w) | (np.abs(yy - y1) < w)) & (xx >= x0 + r) & (xx <= x1 - r)
    return near_v | near_h


def filled_polygon(img, points, color="neutral", alpha=1.0, scheme="okabe_ito"):
    """多角形の塗り(偶奇規則の交差判定 ―― :mod:`imagedraw` は輪郭のみ)。

    Parameters
    ----------
    points : (N,2)
        **(x,y)** の頂点列(自動的に閉じる)。3 点未満は ValueError。

    Raises
    ------
    ValueError
        点が 3 未満 / 非有限 / alpha が [0,1] の外。
    """
    a = _prep(img)
    p = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if p.shape[0] < 3:
        raise ValueError(f"a polygon needs at least 3 points (got: {p.shape[0]})")
    _finite("points", p)
    if not (0.0 <= float(alpha) <= 1.0):
        raise ValueError(f"alpha must be within [0,1] (got: {alpha})")
    left, top = p.min(axis=0)
    right, bottom = p.max(axis=0)
    window = imagedraw._pixel_window(a.shape[:2], left, right, top, bottom)
    # 交差位置の浮動小数点演算が画面内の精度を失う場合は全体で評価。
    # Evaluate the whole image if crossing arithmetic can lose pixel precision.
    if np.abs(p).max() >= 2.0**50:
        window = slice(0, a.shape[0]), slice(0, a.shape[1])
    xx, yy = _grid(window)
    inside = np.zeros(a[window].shape[:2], dtype=bool)
    n = p.shape[0]
    for i in range(n):
        x0, y0 = p[i]
        x1, y1 = p[(i + 1) % n]
        if y0 == y1:
            continue
        crosses = ((yy >= np.minimum(y0, y1)) & (yy < np.maximum(y0, y1)))
        xint = x0 + (yy - y0) * (x1 - x0) / (y1 - y0)
        inside ^= crosses & (xx < xint)
    return _blend_window(a, window, inside, _channel_color(a, color, scheme), alpha)


def arc(img, center, radius, start_deg, end_deg, color="neutral", width=2,
        alpha=1.0, scheme="okabe_ito"):
    """円弧。角度は**画面の x 軸から時計回り**(row が下向きだから)で度。

    Raises
    ------
    ValueError
        radius が非正、角度が非有限、start == end、alpha が [0,1] の外。

    描画: 中心からの距離 ``d`` が ``|d - radius| <= max(0.6, width/2)`` で、かつ
    画素の方位角が ``start_deg`` から時計回りに ``(end_deg - start_deg) mod 360`` の
    範囲にある画素を塗る(アンチエイリアス無し)。方位角は ``atan2(y - cy, x - cx)``
    で、0 度 = 右(+x)、90 度 = 下(+y)、時計回りが正。

    - ``center``: ``(x, y)``、x = 列・y = 行。画像外でもよい(はみ出しは切れるだけ)。
    - ``radius``: 正 [px]。
    - ``start_deg``, ``end_deg``: 度。``start`` から時計回りに ``end`` まで描く。
      差が 360 の倍数(``end - start`` が 0 でなく 360 など)は全周。
      ``start == end`` は「長さ 0」なので ``ValueError``。
    - ``width``: 線幅 [px]。``max(0.6, width/2)`` を半幅にするので 1 px 未満でも
      途切れない。
    - ``img`` / ``color`` / ``alpha`` / ``scheme`` の扱いは ``rounded_rect`` と同じ
      (float64 複製、``[0, 1]``、役割名か RGB)。
    - 返り値: 入力と同形の float64。

    角度を書き込む学術図の作法は ``annotate_angle`` が引き出し文字まで面倒を見る。
    """
    a = _prep(img)
    _finite("center/angles", center, start_deg, end_deg)
    r = float(radius)
    if r <= 0:
        raise ValueError(f"radius must be positive (got: {radius})")
    if float(start_deg) == float(end_deg):
        raise ValueError("start_deg == end_deg — a zero-length arc draws nothing")
    if not (0.0 <= float(alpha) <= 1.0):
        raise ValueError(f"alpha must be within [0,1] (got: {alpha})")
    cx, cy = float(center[0]), float(center[1])
    half_width = max(0.6, float(width) / 2.0)
    window = imagedraw._circle_window(a.shape[:2], cx, cy, r + half_width)
    xx, yy = _grid(window)
    d = np.hypot(xx - cx, yy - cy)
    ang = np.degrees(np.arctan2(yy - cy, xx - cx)) % 360.0
    s = float(start_deg) % 360.0
    span = (float(end_deg) - float(start_deg)) % 360.0
    span = span if span > 0 else 360.0
    within = ((ang - s) % 360.0) <= span
    m = (np.abs(d - r) <= half_width) & within
    return _blend_window(a, window, m, _channel_color(a, color, scheme), alpha)


def ellipse(img, center, radii, angle_deg=0.0, color="neutral", width=2,
            fill=False, alpha=1.0, scheme="okabe_ito"):
    """楕円(``angle_deg`` で回転、``fill=True`` で塗り)。

    Raises
    ------
    ValueError
        半径が非正、非有限、alpha が [0,1] の外。

    描画: 画素を ``angle_deg`` だけ回した局所座標 ``(u, v)`` に写し、
    ``q = (u/ra)^2 + (v/rb)^2`` で判定する。``fill=True`` は ``q <= 1``、
    ``fill=False`` は ``|sqrt(q) - 1| <= max(1, width) / (2 min(ra, rb))`` の帯
    (アンチエイリアス無し)。帯の幅を**短軸で正規化**しているので、扁平な楕円では
    長軸の端ほど線が太く見える(近似)。

    - ``center``: ``(x, y)``、x = 列・y = 行。画像外でもよい。
    - ``radii``: ``(ra, rb)`` [px]。``ra`` が ``angle_deg`` 方向、``rb`` がその直交方向。
      両方とも正。
    - ``angle_deg``: 回転角 [度]。x 軸から時計回り(画面座標、y が下向き)。
    - ``width``: 線幅 [px](``fill=False`` のとき)。
    - ``img`` / ``color`` / ``alpha`` / ``scheme`` の扱いは ``rounded_rect`` と同じ
      (float64 複製、``[0, 1]``、役割名か RGB)。
    - 返り値: 入力と同形の float64。

    ``ra == rb`` なら円。計測結果(楕円フィットの ``row, col, phi, ra, rb``)を
    重ねるときは ``center=(col, row)``、``angle_deg=degrees(phi)`` に読み替える。
    """
    a = _prep(img)
    _finite("center/radii/angle", center, radii, angle_deg)
    ra, rb = float(radii[0]), float(radii[1])
    if ra <= 0 or rb <= 0:
        raise ValueError(f"radii must be positive (got: {radii})")
    if not (0.0 <= float(alpha) <= 1.0):
        raise ValueError(f"alpha must be within [0,1] (got: {alpha})")
    cx, cy = float(center[0]), float(center[1])
    t = 0.0 if fill else max(1.0, float(width)) / (2.0 * min(ra, rb))
    window = imagedraw._circle_window(a.shape[:2], cx, cy, max(ra, rb) * (1.0 + t))
    xx, yy = _grid(window)
    th = math.radians(float(angle_deg))
    u = (xx - cx) * math.cos(th) + (yy - cy) * math.sin(th)
    v = -(xx - cx) * math.sin(th) + (yy - cy) * math.cos(th)
    q = (u / ra) ** 2 + (v / rb) ** 2
    if fill:
        m = q <= 1.0
    else:
        m = np.abs(np.sqrt(q) - 1.0) <= t
    return _blend_window(a, window, m, _channel_color(a, color, scheme), alpha)


# ------------------------------------------------------------------ #
# 学術図(paper figure)の図注 —— 2026-09-03
#
# 「どこに何があるかを矢印や線で示す」のが学術図の作法。上の 25 op は
# **部品**(文字・矢印・凡例・軸)で、ここから下は**作法そのもの**を op に
# する: 引き出し線(衝突回避つき)/ 番号マーカー + 凡例 / 寸法線 / 角度 /
# 切りのよいスケールバー / 方位矢印 / 隅の拡大差し込み / マスクの輪郭 /
# 経路に沿う文字 / 色分け重ね + カラーバー / パネル文字 / 図の組版。
#
# 規律(上と同じ + 2 つ):
# * **幾何は layout op が閉形式で決め、draw op はそれを描くだけ** ――
#   ``annotate_*_layout`` は table(dict)を返し、tests はその数字を検算する。
#   描く op に ``layout=`` で渡せば、同じ配置を別の絵にも使い回せる。
# * **線はアンチエイリアス** ―― :mod:`imagedraw` の 1 画素線ではなく、線分
#   までの距離から被覆率を出して α で載せる(:func:`_aa_polyline`)。破線は
#   弧長で区切る。文字は従来どおり Pillow の AA マスク。
# ------------------------------------------------------------------ #

_CORNERS = ("lt", "rt", "lb", "rb")
_LETTERS = "abcdefghijklmnopqrstuvwxyz"


def _num(v, name, lo=None, hi=None, integer=False):
    """数値引数の検算。**bool と str は黙って数に変換しない**(例外)。"""
    if isinstance(v, (bool, np.bool_)) or isinstance(v, (str, bytes)):
        raise ValueError(f"{name} must be a number (got {type(v).__name__}: {v!r})")
    try:
        f = float(v)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number (got {v!r})") from exc
    if not math.isfinite(f):
        raise ValueError(f"{name} must be finite (got {v!r})")
    if integer and f != math.floor(f):
        raise ValueError(f"{name} must be an integer (got {v!r})")
    if lo is not None and f < lo:
        raise ValueError(f"{name} must be >= {lo} (got {v!r})")
    if hi is not None and f > hi:
        raise ValueError(f"{name} must be <= {hi} (got {v!r})")
    return int(f) if integer else f


def _flag(v, name):
    """真偽値引数の検算。``"false"`` のような文字列は真になってしまうので拒否。"""
    if not isinstance(v, (bool, np.bool_)):
        raise ValueError(f"{name} must be True or False (got {type(v).__name__}: {v!r})")
    return bool(v)


def _pt(p, name="point"):
    q = np.asarray(p, dtype=np.float64).ravel()
    if q.size != 2:
        raise ValueError(f"{name} must be (x, y) (got {q.size} values)")
    _finite(name, q)
    return float(q[0]), float(q[1])


def _pts(points, name="points", min_n=1):
    p = np.asarray(points, dtype=np.float64)
    if p.ndim != 2 or p.shape[1] != 2:
        raise ValueError(f"{name} must be (N, 2) (x, y) pairs (got shape {p.shape})")
    if p.shape[0] < min_n:
        raise ValueError(f"{name} needs at least {min_n} point(s) (got {p.shape[0]})")
    _finite(name, p)
    return p


def _shape2(shape, name="shape"):
    s = tuple(int(v) for v in np.asarray(shape).ravel()[:2]) if np.ndim(shape) else None
    if s is None or len(s) != 2 or s[0] < 1 or s[1] < 1:
        raise ValueError(f"{name} must be (H, W) with positive sizes (got {shape!r})")
    return s


def _corner_xy(corner, W, H, margin):
    if corner not in _CORNERS:
        raise ValueError(f"corner must be one of {_CORNERS} (got: {corner!r})")
    x = margin if corner[0] == "l" else W - 1 - margin
    y = margin if corner[1] == "t" else H - 1 - margin
    return int(x), int(y)


def _segment_window(shape, p0, p1, width):
    h, w = shape
    x0, y0 = p0
    x1, y1 = p1
    r = width / 2.0 + 0.5
    # クリップ前に無限大・NaN を拒否する / Reject infinities and NaNs before clipping, as in the full-frame rasterizer.
    xa, xb = math.floor(min(x0, x1) - r - 1), math.ceil(max(x0, x1) + r + 1)
    ya, yb = math.floor(min(y0, y1) - r - 1), math.ceil(max(y0, y1) + r + 1)
    return (slice(min(h, max(0, ya)), max(0, min(h, yb + 1))),
            slice(min(w, max(0, xa)), max(0, min(w, xb + 1))))


def _segment_coverage(window, p0, p1, width):
    """窓内の線分被覆率 / Distance-based AA coverage inside a window."""
    x0, y0 = p0
    x1, y1 = p1
    r = width / 2.0 + 0.5
    yy, xx = np.ogrid[window]
    dx, dy = x1 - x0, y1 - y0
    l2 = dx * dx + dy * dy
    if l2 < 1e-18:
        t = np.zeros_like(xx, dtype=np.float64)
    else:
        t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / l2, 0.0, 1.0)
    d = np.hypot(xx - (x0 + t * dx), yy - (y0 + t * dy))
    return np.clip(r - d, 0.0, 1.0)


def _path_coverage(shape, pts, closed, dash, width):
    """線分の被覆率の最大値を取る / Take the maximum over the segment coverage tiles."""
    tiles = []
    for p, q in _dash_pieces(pts, closed, dash):
        y, x = _segment_window(shape, p, q, width)
        if y.start < y.stop and x.start < x.stop:
            tiles.append(((y, x), p, q))
    if not tiles:
        return (slice(0, 0), slice(0, 0)), np.empty((0, 0))
    rows, cols = (slice(min(s.start for s in axis), max(s.stop for s in axis))
                  for axis in zip(*(window for window, _, _ in tiles)))
    coverage = np.zeros((rows.stop - rows.start, cols.stop - cols.start))
    for (y, x), p, q in tiles:
        weight = _segment_coverage((y, x), p, q, width)
        tile = coverage[y.start - rows.start:y.stop - rows.start,
                        x.start - cols.start:x.stop - cols.start]
        np.maximum(tile, weight, out=tile)
    return (rows, cols), coverage


def _dash_pieces(pts, closed, dash):
    """折れ線を弧長で ``(on, off)`` の破線片に切る(位相は頂点をまたいで連続)。"""
    p = [tuple(map(float, q)) for q in pts]
    if closed and len(p) > 1:
        p = p + [p[0]]
    if dash is None:
        return [(p[i], p[i + 1]) for i in range(len(p) - 1)]
    on, off = float(dash[0]), float(dash[1])
    if on <= 0 or off < 0:
        raise ValueError(f"dash must be (on > 0, off >= 0) pixel lengths (got: {dash!r})")
    period = on + off
    pieces = []
    s = 0.0
    for i in range(len(p) - 1):
        a, b = p[i], p[i + 1]
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        if seg < 1e-12:
            continue
        t = 0.0
        while t < seg:
            phase = (s + t) % period
            if phase < on:
                run = min(on - phase, seg - t)
                u0, u1 = t / seg, (t + run) / seg
                pieces.append(((a[0] + (b[0] - a[0]) * u0, a[1] + (b[1] - a[1]) * u0),
                               (a[0] + (b[0] - a[0]) * u1, a[1] + (b[1] - a[1]) * u1)))
                t += run
            else:
                t += period - phase
        s += seg
    return pieces


def _aa_polyline(a, pts, color, width=1.5, closed=False, dash=None, alpha=1.0,
                 scheme="okabe_ito"):
    """アンチエイリアスの折れ線(距離被覆率 → α 合成)。``dash=(on, off)`` で破線。"""
    w = _num(width, "width", lo=0.5)
    window, m = _path_coverage(a.shape[:2], pts, closed, dash, w)
    return _blend_window(a, window, m, _channel_color(a, color, scheme), alpha)


def _aa_disk(a, center, radius, color, alpha=1.0, scheme="okabe_ito", ring=0.0):
    """アンチエイリアスの円板(``ring>0`` なら太さ ring の輪)。"""
    window = imagedraw._circle_window(a.shape[:2], *center, radius + max(0.0, ring / 2.0) + 0.5)
    xx, yy = _grid(window)
    d = np.hypot(xx - center[0], yy - center[1])
    if ring > 0:
        m = np.clip(ring / 2.0 + 0.5 - np.abs(d - radius), 0.0, 1.0)
    else:
        m = np.clip(radius + 0.5 - d, 0.0, 1.0)
    return _blend_window(a, window, m, _channel_color(a, color, scheme), alpha)


def _aa_arc(a, center, radius, start_deg, end_deg, color, width=1.5, alpha=1.0,
            scheme="okabe_ito"):
    """アンチエイリアスの円弧(角度は画面 x 軸から時計回り、度)。"""
    window = imagedraw._circle_window(a.shape[:2], *center, radius + width / 2.0 + 0.5)
    xx, yy = _grid(window)
    d = np.hypot(xx - center[0], yy - center[1])
    ang = np.degrees(np.arctan2(yy - center[1], xx - center[0])) % 360.0
    s = float(start_deg) % 360.0
    span = (float(end_deg) - float(start_deg)) % 360.0
    span = span if span > 0 else 360.0
    within = ((ang - s) % 360.0) <= span
    m = np.clip(width / 2.0 + 0.5 - np.abs(d - radius), 0.0, 1.0) * within
    return _blend_window(a, window, m, _channel_color(a, color, scheme), alpha)


def _text_anchor_for_direction(nx, ny):
    """法線 (nx,ny) の側に置く文字のアンカー(文字が線に食い込まない向き)。"""
    if abs(ny) >= abs(nx):
        return "cb" if ny < 0 else "ct"
    return "lm" if nx > 0 else "rm"


# ---------------------------------------------------------------- 引き出し線

#: 引き出し線の候補配置(**固定順** = 決定的)。(sx, sy) は肘の向き。
_LEADER_SIDES = ((1, -1), (1, 1), (-1, -1), (-1, 1), (0, -1), (0, 1))


def annotate_leader_layout(shape, points, labels=None, font_size=12, pad=4, gap=22,
                           side="auto", font_path=None, min_font_size=9):
    """table(dict)を返す: 引き出し線の配置(肘・文字位置・板の矩形)を閉形式で決める。

    各点について候補側を固定順に試し、**板が画像に収まり・他の板と重ならず・
    他の点を覆わない**最初の候補を採る。どの候補も駄目なら肘を 1.6 倍、2.4 倍に
    伸ばして再試行し、それでも駄目なら **ValueError**(黙って重ねない)。

    Parameters
    ----------
    shape : (H, W)
        描く画像の大きさ。
    points : (N, 2)
        指す点 **(x, y)**。
    labels : sequence of str or None
        各点の文字。None なら 1 始まりの番号。
    gap : float
        肘の長さ[px]。斜め腕 = gap、水平腕 = 0.6*gap。
    side : {'auto','left','right'}
        ``'auto'`` は画像中心から**遠ざかる**側を先に試す(対象の上に文字を
        載せないため)。

    Returns
    -------
    dict
        ``{"n", "gap", "items": [{"point", "elbow", "text_xy", "anchor",
        "box", "side", "label"}]}``。``box`` は板の ``(x, y, w, h)``。

    Raises
    ------
    ValueError
        点が空・非有限、labels の数が合わない、未知の side、配置できない点。
    """
    H, W = _shape2(shape)
    pts = _pts(points)
    n = pts.shape[0]
    if labels is None:
        labels = [str(i + 1) for i in range(n)]
    labels = [str(s) for s in labels]
    if len(labels) != n:
        raise ValueError(f"labels has {len(labels)} entries for {n} points")
    if side not in ("auto", "left", "right"):
        raise ValueError(f"side must be 'auto'|'left'|'right' (got: {side!r})")
    g0 = _num(gap, "gap", lo=1.0)
    pad = _num(pad, "pad", lo=0, integer=True)
    min_font_size = min(int(min_font_size), int(font_size))     # 小さい字を頼まれたら縮小下限も下げる
    for x, y in pts:
        if not (0 <= x <= W - 1 and 0 <= y <= H - 1):
            raise ValueError(f"point ({x:g},{y:g}) lies outside the {W}x{H} image")

    items, taken = [], []
    for i, ((x, y), text) in enumerate(zip(pts, labels)):
        m = measure_text(text, font_size=font_size, font_path=font_path,
                         min_font_size=min_font_size)
        bw, bh = m["width"] + 2 * pad, m["height"] + 2 * pad
        if side == "auto":
            first = 1 if x >= (W - 1) / 2.0 else -1
        else:
            first = 1 if side == "right" else -1
        order = sorted(_LEADER_SIDES, key=lambda sxy: (0 if sxy[0] == first else
                                                        (2 if sxy[0] == 0 else 1)))
        placed = None
        for scale in (1.0, 1.6, 2.4):
            g = g0 * scale
            for sx, sy in order:
                if sx != 0:
                    elbow = (x + sx * g, y + sy * g)
                    txy = (elbow[0] + sx * 0.6 * g, elbow[1])
                    anchor = "lm" if sx > 0 else "rm"
                else:
                    elbow = (x, y + sy * g)
                    txy = (x, elbow[1] + sy * 3.0)
                    anchor = "cb" if sy < 0 else "ct"
                ox, oy = _anchor_origin(anchor, int(round(txy[0])), int(round(txy[1])), bw, bh)
                box = (ox, oy, bw, bh)
                if ox < 0 or oy < 0 or ox + bw > W or oy + bh > H:
                    continue
                if any(_overlaps(box, t) for t in taken):
                    continue
                covers = any(ox <= px <= ox + bw - 1 and oy <= py <= oy + bh - 1
                             for j, (px, py) in enumerate(pts) if j != i)
                if covers:
                    continue
                placed = {"point": (float(x), float(y)), "elbow": (float(elbow[0]), float(elbow[1])),
                          "text_xy": (float(txy[0]), float(txy[1])), "anchor": anchor,
                          "box": box, "side": (int(sx), int(sy)), "label": text}
                break
            if placed is not None:
                break
        if placed is None:
            raise ValueError(
                f"leader label {text!r} for point ({x:g},{y:g}) cannot be placed: every "
                f"candidate side at gap {g0:g}/{1.6 * g0:g}/{2.4 * g0:g} leaves the image, "
                "overlaps another label or covers another point — thin the points, "
                "shrink the font, or enlarge the image")
        taken.append(placed["box"])
        items.append(placed)
    return {"n": n, "gap": float(g0), "items": items}


def annotate_leader(img, points, labels=None, color="emphasis", width=1.5, cap_size=3.0,
                    font_size=12, pad=4, gap=22, side="auto", box_alpha=0.72,
                    text_color=None, scheme="okabe_ito", font_path=None,
                    min_font_size=9, layout=None):
    """画像(image2d)を返す: 肘つき引き出し線 + 文字(複数点の衝突回避つき)。

    配置は :func:`annotate_leader_layout` が決める(``layout=`` に渡せば再利用)。
    線はアンチエイリアス、対象側の端には点、文字は :func:`text_box`。

    Raises
    ------
    ValueError
        :func:`annotate_leader_layout` と同じ + 太さが非正、cap_size が負。0 の cap_size は先端なし。
    """
    a = _prep(img)
    w = _num(width, "width", lo=0.5)
    cap = _num(cap_size, "cap_size", lo=0.0)
    min_font_size = min(int(min_font_size), int(font_size))
    if layout is None:
        layout = annotate_leader_layout(a.shape[:2], points, labels, font_size=font_size,
                                        pad=pad, gap=gap, side=side, font_path=font_path,
                                        min_font_size=min_font_size)
    elif not (isinstance(layout, dict) and "items" in layout):
        raise ValueError("layout must be the dict returned by annotate_leader_layout")
    for it in layout["items"]:
        a = _aa_polyline(a, [it["point"], it["elbow"], it["text_xy"]], color, width=w,
                         scheme=scheme)
        if cap > 0:
            a = _aa_disk(a, it["point"], cap, color, scheme=scheme)
        a = text_box(a, it["label"], it["text_xy"], color=color, anchor=it["anchor"],
                     pad=pad, font_size=font_size, box_alpha=box_alpha,
                     text_color=text_color, font_path=font_path,
                     min_font_size=min_font_size, scheme=scheme)
    return a


# ---------------------------------------------------------------- 番号マーカー + 凡例

def _numbered_marker(a, xy, text, radius, color, text_color, font_size, font_path,
                     scheme, min_contrast):
    a = _aa_disk(a, xy, radius, color, scheme=scheme)
    plate = _rgb(color, scheme)
    if text_color is None:
        light, dark = _rgb(_INK_RGB, scheme), _rgb(_PLATE_RGB, scheme)
        ink = light if _contrast_ratio(light, plate) >= _contrast_ratio(dark, plate) else dark
    else:
        ink = _rgb(text_color, scheme)
    if _contrast_ratio(ink, plate) < float(min_contrast):
        raise ValueError(
            f"marker text colour has contrast {_contrast_ratio(ink, plate):.2f} against the "
            f"marker colour (minimum {min_contrast}) — the number would be invisible")
    # 文字の**インクの箱**(行送りではなく実際に塗られる範囲)が円に入るか。
    text = _clean_label(text, "marker text")          # R123_FONT-2, R127 DRAW-MISSED-5
    Image, ImageDraw, _ = _pil()
    font = _font_for_text(int(font_size), str(text).replace("\n", ""), font_path)
    _require_glyphs(font, text, font_path)
    im = Image.new("L", (int(a.shape[1]), int(a.shape[0])), 0)
    draw = ImageDraw.Draw(im)
    # R127 DRAW-FONT-3: a label of two lines is measured and drawn as two lines, centred (the one-line box put its
    #   ink 24 px off centre and outside the disc without a word)
    if "\n" in text:
        l, t, r, b = draw.multiline_textbbox((0, 0), text, font=font, align="center")
    else:
        l, t, r, b = font.getbbox(text)
    iw, ih = float(r - l), float(b - t)
    if math.hypot(iw, ih) / 2.0 > radius + 0.5:
        raise ValueError(
            f"marker text {text!r} ({iw:g}x{ih:g}px of ink) does not fit in a radius "
            f"{radius:g} disk — enlarge radius or lower font_size")
    org = (xy[0] - (l + r) / 2.0, xy[1] - (t + b) / 2.0)
    if "\n" in text:
        draw.multiline_text(org, text, fill=255, font=font, align="center")
    else:
        draw.text(org, text, fill=255, font=font)
    mask = np.asarray(im, dtype=np.float64) / 255.0
    return _blend(a, mask, _channel_color(a, ink, scheme), 1.0)


def annotate_markers(img, points, labels=None, start=1, radius=9.0, color="emphasis",
                     text_color=None, font_size=11, scheme="okabe_ito", font_path=None,
                     min_contrast=DEFAULT_MIN_CONTRAST):
    """画像(image2d)を返す: 番号(または短い文字)入りの丸いマーカーを各点に置く。

    :func:`annotate_legend` と同じ ``start`` / ``labels`` を渡せば、図中の番号と
    凡例の番号が必ず一致する。

    Parameters
    ----------
    points : (N, 2)
        **(x, y)**。画像の外の点は ValueError。
    labels : sequence of str or None
        None なら ``start`` から連番。
    radius : float
        円の半径[px]。文字が入らなければ ValueError。

    Raises
    ------
    ValueError
        点が空・非有限・画像外、labels の数不一致、文字が円に入らない、
        文字色と円色のコントラスト不足。
    """
    a = _prep(img)
    pts = _pts(points)
    r = _num(radius, "radius", lo=1.0)
    start = _num(start, "start", integer=True)
    H, W = a.shape[:2]
    if labels is None:
        labels = [str(start + i) for i in range(pts.shape[0])]
    labels = [str(s) for s in labels]
    if len(labels) != pts.shape[0]:
        raise ValueError(f"labels has {len(labels)} entries for {pts.shape[0]} points")
    for (x, y), text in zip(pts, labels):
        if not (r <= x <= W - 1 - r and r <= y <= H - 1 - r):
            raise ValueError(f"marker at ({x:g},{y:g}) with radius {r:g} does not fit in the "
                             f"{W}x{H} image")
        a = _numbered_marker(a, (x, y), text, r, color, text_color, font_size, font_path,
                             scheme, min_contrast)
    return a


def annotate_legend(img, labels, xy, anchor="lt", start=1, radius=7.0, color="emphasis",
                    text_color=None, font_size=12, pad=8, row_gap=4, box_color=None,
                    box_alpha=0.72, border=1, border_color="neutral", scheme="okabe_ito",
                    font_path=None, min_font_size=9, numbers=None):
    """画像(image2d)を返す: 番号つき丸マーカー × 説明の凡例(:func:`annotate_markers` の対)。

    箱の高さは閉形式 ``2*pad + n*row_h + (n-1)*row_gap``(``row_h = max(ceil(2r), 文字高)``)。

    Parameters
    ----------
    labels : sequence of str
        各行の説明。
    numbers : sequence of str or None
        各行のマーカー文字。None なら ``start`` から連番。

    Raises
    ------
    ValueError
        labels が空、箱が画像からはみ出す、負の余白。
    """
    a = _prep(img)
    rows = [str(s) for s in labels]
    if not rows:
        raise ValueError("labels is empty — a legend with no rows says nothing")
    r = _num(radius, "radius", lo=1.0)
    pad = _num(pad, "pad", lo=0, integer=True)
    row_gap = _num(row_gap, "row_gap", lo=0, integer=True)
    start = _num(start, "start", integer=True)
    min_font_size = min(int(min_font_size), int(font_size))
    if numbers is None:
        numbers = [str(start + i) for i in range(len(rows))]
    numbers = [str(s) for s in numbers]
    if len(numbers) != len(rows):
        raise ValueError(f"numbers has {len(numbers)} entries for {len(rows)} labels")
    ms = [measure_text(t, font_size=font_size, font_path=font_path,
                       min_font_size=min_font_size) for t in rows]
    d = int(math.ceil(2 * r))
    row_h = max(d, max(m["height"] for m in ms))
    bw = 2 * pad + d + 8 + max(m["width"] for m in ms)
    bh = 2 * pad + len(rows) * row_h + (len(rows) - 1) * row_gap
    _finite("xy", xy)
    x0, y0 = _anchor_origin(anchor, int(round(xy[0])), int(round(xy[1])), bw, bh)
    _check_inside(a, (x0, y0, bw, bh), name="legend", what="legend box")
    plate = _rgb(_PLATE_RGB if box_color is None else box_color, scheme)
    if box_alpha > 0.0:
        w = np.zeros(a.shape[:2], dtype=np.float64)
        w[y0:y0 + bh, x0:x0 + bw] = 1.0
        a = _blend(a, w, _channel_color(a, plate, scheme), box_alpha)
    if border > 0:
        a = _aa_polyline(a, [(x0, y0), (x0 + bw - 1, y0), (x0 + bw - 1, y0 + bh - 1),
                             (x0, y0 + bh - 1)], border_color, width=border, closed=True,
                         scheme=scheme)
    for i, (text, num, m) in enumerate(zip(rows, numbers, ms)):
        ry = y0 + pad + i * (row_h + row_gap)
        cy = ry + row_h / 2.0
        cx = x0 + pad + r
        a = _numbered_marker(a, (cx, cy), num, r, color, text_color, max(6, font_size - 1),
                             font_path, scheme, DEFAULT_MIN_CONTRAST)
        a = text_box(a, text, (x0 + pad + d + 8, int(round(cy))), anchor="lm", pad=0,
                     box_alpha=0.0, font_size=m["font_size"], font_path=font_path,
                     min_font_size=min_font_size, scheme=scheme)
    return a


# ---------------------------------------------------------------- 寸法線

def annotate_dimension_layout(p0, p1, offset=20.0, extension=6.0, text_gap=8.0):
    """table(dict)を返す: 寸法線の幾何(寸法線・補助線・文字位置)を閉形式で決める。

    ``n`` を p0→p1 の左法線(画面座標)として、寸法線は ``p + n*offset``、補助線は
    ``p`` から ``p + n*(offset + sign(offset)*extension)``、文字は寸法線の中点から
    ``sign(offset)*n*text_gap``。``offset`` の符号で側を選ぶ。

    Returns
    -------
    dict
        ``{"p0","p1","line":(q0,q1),"ext0","ext1","text_xy","normal",
        "angle_deg","length_px"}``。

    Raises
    ------
    ValueError
        2 点が一致(向きが無い)、非有限、offset が 0。
    """
    a = _pt(p0, "p0")
    b = _pt(p1, "p1")
    off = _num(offset, "offset")
    ext = _num(extension, "extension", lo=0.0)
    tg = _num(text_gap, "text_gap", lo=0.0)
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if length < 1e-9:
        raise ValueError("p0 and p1 coincide — a dimension of zero length has no direction")
    if off == 0.0:
        raise ValueError("offset must be non-zero (the dimension line would sit on the "
                         "measured edge and hide it)")
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux
    s = 1.0 if off > 0 else -1.0
    q0 = (a[0] + nx * off, a[1] + ny * off)
    q1 = (b[0] + nx * off, b[1] + ny * off)
    e0 = (a, (a[0] + nx * (off + s * ext), a[1] + ny * (off + s * ext)))
    e1 = (b, (b[0] + nx * (off + s * ext), b[1] + ny * (off + s * ext)))
    mid = ((q0[0] + q1[0]) / 2.0, (q0[1] + q1[1]) / 2.0)
    txy = (mid[0] + s * nx * tg, mid[1] + s * ny * tg)
    return {"p0": a, "p1": b, "line": (q0, q1), "ext0": e0, "ext1": e1, "text_xy": txy,
            "normal": (s * nx, s * ny), "angle_deg": math.degrees(math.atan2(uy, ux)),
            "length_px": length}


def annotate_dimension(img, p0, p1, units_per_pixel=1.0, unit="px", offset=20.0,
                       extension=6.0, color="neutral", width=1.5, head_len=9.0,
                       head_width=6.0, label_fmt="{:.1f}", font_size=11, box_alpha=0.6,
                       text_color=None, scheme="okabe_ito", font_path=None, layout=None):
    """画像(image2d)を返す: 寸法線(両端矢じり + 補助線 + 値と単位)。

    値は ``|p1-p0| * units_per_pixel``(閉形式)。幾何は
    :func:`annotate_dimension_layout`。

    Raises
    ------
    ValueError
        :func:`annotate_dimension_layout` と同じ + units_per_pixel が非正、
        寸法線が画像の外、文字が収まらない。
    """
    a = _prep(img)
    upp = _num(units_per_pixel, "units_per_pixel", lo=1e-300)
    w = _num(width, "width", lo=0.5)
    hl = _num(head_len, "head_len", lo=0.0)
    hw = _num(head_width, "head_width", lo=0.0)
    if layout is None:
        layout = annotate_dimension_layout(p0, p1, offset=offset, extension=extension)
    q0, q1 = layout["line"]
    H, W = a.shape[:2]
    for name, q in (("q0", q0), ("q1", q1)):
        if not (0 <= q[0] <= W - 1 and 0 <= q[1] <= H - 1):
            raise ValueError(f"dimension line end {tuple(round(v, 1) for v in q)} is outside "
                             f"the {W}x{H} image — reduce offset or move the points")
    a = _aa_polyline(a, list(layout["ext0"]), color, width=w, scheme=scheme)
    a = _aa_polyline(a, list(layout["ext1"]), color, width=w, scheme=scheme)
    span = layout["length_px"]
    if hl > 0 and hw > 0:
        if 2 * hl > 0.8 * span:
            k = 0.4 * span / hl
            hl, hw = hl * k, hw * k
        mid = ((q0[0] + q1[0]) / 2.0, (q0[1] + q1[1]) / 2.0)
        tri0, base0 = _head_polygon(mid, q0, hl, hw)
        tri1, base1 = _head_polygon(mid, q1, hl, hw)
        a = _aa_polyline(a, [base0, base1], color, width=w, scheme=scheme)
        a = filled_polygon(a, tri0, color=color, scheme=scheme)
        a = filled_polygon(a, tri1, color=color, scheme=scheme)
    else:
        a = _aa_polyline(a, [q0, q1], color, width=w, scheme=scheme)
    nx, ny = layout["normal"]
    text = f"{label_fmt.format(span * upp)} {unit}".rstrip()
    a = text_box(a, text, layout["text_xy"], color=color,
                 anchor=_text_anchor_for_direction(nx, ny), pad=3, font_size=font_size, min_font_size=min(9, int(font_size)),
                 box_alpha=box_alpha, text_color=text_color, font_path=font_path,
                 scheme=scheme)
    return a


# ---------------------------------------------------------------- 角度

def annotate_angle_layout(a, vertex, b, radius=30.0, text_gap=12.0):
    """table(dict)を返す: 3 点 ``a, vertex, b`` のなす角(小さい方)の弧と文字位置。

    角度は画面座標(x 右・y 下)で ``atan2`` から出すので、``start_deg``/``end_deg``
    は :func:`arc` と同じ「x 軸から時計回り」の度。

    Returns
    -------
    dict
        ``{"vertex","angle_deg","start_deg","end_deg","radius","text_xy",
        "bisector_deg"}``。

    Raises
    ------
    ValueError
        a か b が vertex と一致、非有限、radius が非正。
    """
    pa, pv, pb = _pt(a, "a"), _pt(vertex, "vertex"), _pt(b, "b")
    r = _num(radius, "radius", lo=1e-9)
    tg = _num(text_gap, "text_gap", lo=0.0)
    if math.hypot(pa[0] - pv[0], pa[1] - pv[1]) < 1e-9 or \
            math.hypot(pb[0] - pv[0], pb[1] - pv[1]) < 1e-9:
        raise ValueError("a and b must differ from vertex — a ray of zero length has no angle")
    ta = math.degrees(math.atan2(pa[1] - pv[1], pa[0] - pv[0])) % 360.0
    tb = math.degrees(math.atan2(pb[1] - pv[1], pb[0] - pv[0])) % 360.0
    span = (tb - ta) % 360.0
    if span <= 180.0:
        start, end = ta, tb
    else:
        start, end, span = tb, ta, 360.0 - span
    bis = (start + span / 2.0) % 360.0
    txy = (pv[0] + (r + tg) * math.cos(math.radians(bis)),
           pv[1] + (r + tg) * math.sin(math.radians(bis)))
    return {"vertex": pv, "angle_deg": span, "start_deg": start, "end_deg": end,
            "radius": r, "text_xy": txy, "bisector_deg": bis}


def annotate_angle(img, a, vertex, b, radius=30.0, color="emphasis", width=1.5,
                   draw_rays=True, label_fmt="{:.1f}°", font_size=11, box_alpha=0.6,
                   text_color=None, scheme="okabe_ito", font_path=None, layout=None):
    """画像(image2d)を返す: 3 点のなす角を弧と値で示す(必要なら 2 本の腕も)。

    ``label_fmt=None`` なら値の文字を描かない(弧だけ)。

    Raises
    ------
    ValueError
        :func:`annotate_angle_layout` と同じ + 頂点が画像の外、文字が収まらない。
    """
    im = _prep(img)
    w = _num(width, "width", lo=0.5)
    rays = _flag(draw_rays, "draw_rays")
    if layout is None:
        layout = annotate_angle_layout(a, vertex, b, radius=radius)
    pv = layout["vertex"]
    H, W = im.shape[:2]
    if not (0 <= pv[0] <= W - 1 and 0 <= pv[1] <= H - 1):
        raise ValueError(f"vertex {pv} is outside the {W}x{H} image")
    if rays:
        im = _aa_polyline(im, [_pt(a, "a"), pv], color, width=w, scheme=scheme)
        im = _aa_polyline(im, [_pt(b, "b"), pv], color, width=w, scheme=scheme)
    im = _aa_arc(im, pv, layout["radius"], layout["start_deg"], layout["end_deg"], color,
                 width=w, scheme=scheme)
    if label_fmt is None:                          # 弧だけ(値は別の場所に書く用途)
        return im
    im = text_box(im, label_fmt.format(layout["angle_deg"]), layout["text_xy"], color=color,
                  anchor="cm", pad=3, font_size=font_size, min_font_size=min(9, int(font_size)), box_alpha=box_alpha,
                  text_color=text_color, font_path=font_path, scheme=scheme)
    return im


# ---------------------------------------------------------------- スケールバー(切りのよい長さ)

def _nice_floor(v):
    """v 以下で最大の 1/2/5 × 10^k。"""
    if v <= 0:
        raise ValueError("value must be positive")
    mag = 10.0 ** math.floor(math.log10(v))
    norm = v / mag
    return mag * (5.0 if norm >= 5.0 else (2.0 if norm >= 2.0 else 1.0))


def annotate_scale_bar_layout(shape, units_per_pixel, unit="µm", corner="rb",
                              target_fraction=0.2, margin=14, thickness=5):
    """table(dict)を返す: 画像幅の ``target_fraction`` 以下で**切りのよい**長さのバー。

    長さは ``1/2/5 × 10^k`` のうち ``target_fraction * (W - 2*margin) * units_per_pixel`` 以下の
    最大値。画素長 = ``round(length / units_per_pixel)``。

    Returns
    -------
    dict
        ``{"length","px","rect":(x,y,w,h),"unit","corner","label"}``。

    Raises
    ------
    ValueError
        units_per_pixel / target_fraction が非正、未知の corner、
        バーが 1 画素未満か画像に収まらない。
    """
    H, W = _shape2(shape)
    upp = _num(units_per_pixel, "units_per_pixel", lo=1e-300)
    frac = _num(target_fraction, "target_fraction", lo=1e-9, hi=1.0)
    margin = _num(margin, "margin", lo=0, integer=True)
    th = _num(thickness, "thickness", lo=1, integer=True)
    if corner not in _CORNERS:
        raise ValueError(f"corner must be one of {_CORNERS} (got: {corner!r})")
    target = frac * (W - 2 * margin) * upp
    if target <= 0:
        raise ValueError(f"margin {margin} leaves no room for a bar in a {W}px wide image")
    length = _nice_floor(target)
    px = int(round(length / upp))
    if px < 1:
        raise ValueError(f"{length:g} {unit} is under one pixel at {upp:g} {unit}/px")
    x0 = margin if corner[0] == "l" else W - margin - px
    y0 = margin if corner[1] == "t" else H - margin - th
    if x0 < 0 or y0 < 0 or y0 + th > H:
        raise ValueError(f"a {px}px bar does not fit in the {W}x{H} image with margin {margin}")
    return {"length": float(length), "px": px, "rect": (int(x0), int(y0), px, th),
            "unit": str(unit), "corner": corner, "label": f"{length:g} {unit}".rstrip()}


def annotate_scale_bar(img, units_per_pixel, unit="µm", corner="rb", target_fraction=0.2,
                       margin=14, color="neutral", thickness=5, font_size=13,
                       box_alpha=0.55, text_color=None, scheme="okabe_ito", font_path=None,
                       layout=None):
    """画像(image2d)を返す: 隅に置く切りのよい長さのスケールバー(値と単位つき)。

    :func:`scale_bar` は長さを**呼び手が決める**のに対し、こちらは画素分解能から
    長さを選ぶ(:func:`annotate_scale_bar_layout`)。上隅では文字をバーの下に、
    下隅では上に置く。

    Raises
    ------
    ValueError
        :func:`annotate_scale_bar_layout` と同じ + 文字が画像に収まらない。
    """
    a = _prep(img)
    if layout is None:
        layout = annotate_scale_bar_layout(a.shape[:2], units_per_pixel, unit=unit,
                                           corner=corner, target_fraction=target_fraction,
                                           margin=margin, thickness=thickness)
    x0, y0, px, th = layout["rect"]
    _check_inside(a, (x0, y0, px, th), name="scale bar", what="scale bar")
    w = np.zeros(a.shape[:2], dtype=np.float64)
    w[y0:y0 + th, x0:x0 + px] = 1.0
    a = _blend(a, w, _channel_color(a, color, scheme), 1.0)
    if layout["corner"][1] == "t":
        txy, anchor = (x0 + px // 2, y0 + th + 3), "ct"
    else:
        txy, anchor = (x0 + px // 2, y0 - 3), "cb"
    return text_box(a, layout["label"], txy, anchor=anchor, pad=3, box_alpha=box_alpha,
                    font_size=font_size, min_font_size=min(9, int(font_size)), font_path=font_path, text_color=text_color,
                    scheme=scheme)


# ---------------------------------------------------------------- 方位矢印

def annotate_orientation(img, angle_deg=0.0, corner="rt", xy=None, size=26.0, margin=16,
                         label="N", color="neutral", width=2, font_size=12, box_alpha=0.0,
                         text_color=None, scheme="okabe_ito", font_path=None):
    """画像(image2d)を返す: 方位(北)や向きを示す矢印 + 文字。

    ``angle_deg`` は **画面の上を 0、時計回りが正**(地図の方位と同じ)。矢印は
    ``xy``(中心)か ``corner`` の隅に置く。

    Raises
    ------
    ValueError
        size が非正、矢印が画像に収まらない、未知の corner。
    """
    a = _prep(img)
    ang = _num(angle_deg, "angle_deg")
    sz = _num(size, "size", lo=2.0)
    H, W = a.shape[:2]
    if xy is None:
        margin = _num(margin, "margin", lo=0, integer=True)
        # 矢印 + 文字がまとめて隅に収まるよう、文字の分だけ内側に寄せる
        cx, cy = _corner_xy(corner, W, H, margin)
        reach = sz / 2.0
        if label:
            tm = measure_text(str(label), font_size=font_size, font_path=font_path,
                              min_font_size=1)
            reach += 0.8 * float(font_size) + max(tm["width"], tm["height"]) / 2.0 + 2
        cx = cx + (reach if corner[0] == "l" else -reach)
        cy = cy + (reach if corner[1] == "t" else -reach)
    else:
        cx, cy = _pt(xy, "xy")
    dx, dy = math.sin(math.radians(ang)), -math.cos(math.radians(ang))
    tip = (cx + dx * sz / 2.0, cy + dy * sz / 2.0)
    tail = (cx - dx * sz / 2.0, cy - dy * sz / 2.0)
    for name, p in (("tip", tip), ("tail", tail)):
        if not (0 <= p[0] <= W - 1 and 0 <= p[1] <= H - 1):
            raise ValueError(f"orientation arrow {name} {tuple(round(v, 1) for v in p)} is "
                             f"outside the {W}x{H} image — reduce size or move it")
    a = arrow(a, tail, tip, color=color, width=int(max(1, round(width))),
              head_len=0.45 * sz, head_width=0.35 * sz, scheme=scheme)
    if label:
        txy = (tip[0] + dx * (font_size * 0.8), tip[1] + dy * (font_size * 0.8))
        a = text_box(a, str(label), txy, color=color, anchor="cm", pad=2, font_size=font_size, min_font_size=min(9, int(font_size)),
                     box_alpha=box_alpha, text_color=text_color, font_path=font_path,
                     scheme=scheme)
    return a


# ---------------------------------------------------------------- 隅の拡大差し込み

def annotate_inset_layout(shape, src_rect, corner="rt", factor=None, margin=10,
                          max_fraction=0.4):
    """table(dict)を返す: 拡大差し込みの置き場所と倍率を閉形式で決める。

    ``factor=None`` なら「幅・高さとも画像の ``max_fraction`` 以下」で最大の
    整数倍率。差し込みが元枠に重なる隅は ValueError(自分の元を隠す)。

    Returns
    -------
    dict
        ``{"src_rect","dst_rect","factor","corner"}``。

    Raises
    ------
    ValueError
        元枠が画像外、倍率 < 1 か非整数、差し込みが収まらない/元枠と重なる。
    """
    H, W = _shape2(shape)
    sx, sy, sw, sh = _rect(src_rect, "src_rect")
    if sx < 0 or sy < 0 or sx + sw > W or sy + sh > H:
        raise ValueError(f"src_rect {(sx, sy, sw, sh)} is not inside the {W}x{H} image")
    margin = _num(margin, "margin", lo=0, integer=True)
    frac = _num(max_fraction, "max_fraction", lo=1e-9, hi=1.0)
    if corner not in _CORNERS:
        raise ValueError(f"corner must be one of {_CORNERS} (got: {corner!r})")
    if factor is None:
        f = int(min((frac * W) // sw, (frac * H) // sh))
        if f < 1:
            raise ValueError(f"src_rect {sw}x{sh} is too large for a {max_fraction:g}-fraction "
                             f"inset in a {W}x{H} image")
    else:
        f = _num(factor, "factor", lo=1, integer=True)
    dw, dh = sw * f, sh * f
    dx = margin if corner[0] == "l" else W - margin - dw
    dy = margin if corner[1] == "t" else H - margin - dh
    if dx < 0 or dy < 0 or dx + dw > W or dy + dh > H:
        raise ValueError(f"a x{f} inset ({dw}x{dh}) does not fit in the {corner} corner of a "
                         f"{W}x{H} image with margin {margin}")
    if _overlaps((sx, sy, sw, sh), (dx, dy, dw, dh)):
        raise ValueError(f"the inset in corner {corner!r} would cover its own source "
                         f"{(sx, sy, sw, sh)} — pick another corner")
    return {"src_rect": (sx, sy, sw, sh), "dst_rect": (int(dx), int(dy), int(dw), int(dh)),
            "factor": int(f), "corner": corner}


def annotate_inset(img, src_rect, corner="rt", factor=None, margin=10, color="emphasis",
                   width=2, connect=True, label=None, font_size=11, scheme="okabe_ito",
                   font_path=None, style=None, layout=None):
    """画像(image2d)を返す: 元枠の拡大を隅に差し込み、対応する角を線で結ぶ。

    倍率と位置は :func:`annotate_inset_layout`、描画は :func:`zoom_inset`
    (最近傍の整数倍 = 元の画素そのもの)。

    Raises
    ------
    ValueError
        :func:`annotate_inset_layout` と同じ。
    """
    a = _prep(img)
    if layout is None:
        layout = annotate_inset_layout(a.shape[:2], src_rect, corner=corner, factor=factor,
                                       margin=margin)
    dx, dy, dw, dh = layout["dst_rect"]
    a = zoom_inset(a, layout["src_rect"], (dx, dy), factor=layout["factor"], color=color,
                   width=width, connect=_flag(connect, "connect"), scheme=scheme, style=style)
    if label is not None:
        a = text_box(a, str(label), (dx + 3, dy + 3), color=color, anchor="lt", pad=2,
                     font_size=font_size, min_font_size=min(9, int(font_size)), font_path=font_path, scheme=scheme)
    return a


# ---------------------------------------------------------------- マスクの輪郭

def annotate_outline_layout(mask):
    """table(dict)を返す: 2 値マスクの境界ループ(画素の辺に沿う閉多角形)と重心。

    輪郭は :func:`contours_xld._trace_mask_boundaries`(外側 + 穴、成分ごと)。
    多角形の面積はマスクの画素数と厳密に一致する。

    Returns
    -------
    dict
        ``{"contours": [(K,2) の (x,y)], "centroid": (x,y), "area": int,
        "bbox": (x,y,w,h), "n_loops": int}``。

    Raises
    ------
    ValueError
        mask が 2-D でない、真の画素が無い、非有限。
    """
    import contours_xld
    m = np.asarray(mask)
    if m.ndim != 2:
        raise ValueError(f"mask must be 2-D (H,W) (got shape {m.shape})")
    if m.dtype != bool:
        mm = np.asarray(m, dtype=np.float64)
        if not np.all(np.isfinite(mm)):
            raise ValueError("mask holds non-finite values")
        m = mm > 0.5
    if not m.any():
        raise ValueError("mask has no true pixel — there is no region to outline")
    loops = contours_xld._trace_mask_boundaries(m)
    contours = [np.ascontiguousarray(lp[:, ::-1]) for lp in loops]        # (row,col) -> (x,y)
    rr, cc = np.nonzero(m)
    return {"contours": contours, "centroid": (float(cc.mean()), float(rr.mean())),
            "area": int(rr.size),
            "bbox": (int(cc.min()), int(rr.min()), int(cc.max() - cc.min() + 1),
                     int(rr.max() - rr.min() + 1)),
            "n_loops": len(contours)}


def annotate_outline(img, mask, label=None, color="emphasis", width=1.5, alpha=1.0,
                     dash=None, font_size=12, label_offset=(0, 0), box_alpha=0.6,
                     text_color=None, scheme="okabe_ito", font_path=None, layout=None):
    """画像(image2d)を返す: マスクの輪郭を(AA の)閉折れ線で描き、重心に文字を置く。

    Raises
    ------
    ValueError
        mask の形が画像と違う、真の画素が無い、alpha が [0,1] の外。

    手順: ``layout`` が無ければ ``annotate_outline_layout(mask)`` で境界ループ
    (画素の辺に沿う ``(x, y)`` の閉多角形、外周と穴の両方、成分ごと)と重心を
    求め、各ループを距離被覆率のアンチエイリアス折れ線で載せる。``label`` が
    あれば重心 + ``label_offset`` に ``text_box``(``anchor="cm"``、下敷き付き)を置く。

    - ``img``: ``(H, W)`` / ``(H, W, 1|3|4)``、float64 複製・``[0, 1]``。
    - ``mask``: ``(H, W)``、画像と同じ形(``[row, col]`` 添字)。bool 以外は ``> 0.5``
      で二値化、非有限は ``ValueError``。真の画素が無ければ ``ValueError``。
    - ``width``: 線幅 [px]、0.5 以上。``dash=(on, off)`` [px] で破線(``on > 0``、
      ``off >= 0``)。
    - ``alpha``: ``[0, 1]``。``box_alpha`` は文字の下敷きの不透明度。
    - ``label_offset``: ``(dx, dy)`` [px]。重心が輪郭の外に落ちる形(三日月など)は
      ここでずらす。
    - ``layout``: ``annotate_outline_layout`` の返り値を渡すと再計算せず同じ配置を
      別の絵に使い回せる(``contours`` / ``centroid`` を読む)。
    - 返り値: 入力と同形の float64。

    塗りで示すなら ``overlay_mask``、複数領域に番号を振るなら ``annotate_markers``。
    """
    a = _prep(img)
    m = np.asarray(mask)
    if m.shape != a.shape[:2]:
        raise ValueError(f"mask shape {m.shape} does not match the image {a.shape[:2]} — "
                         "masks are indexed [row, col]")
    al = _num(alpha, "alpha", lo=0.0, hi=1.0)
    fs = require_int_param(font_size, "font_size", "annotate_outline", minimum=1)
    w = _num(width, "width", lo=0.5)
    if layout is None:
        layout = annotate_outline_layout(m)
    for c in layout["contours"]:
        a = _aa_polyline(a, c, color, width=w, closed=True, dash=dash, alpha=al, scheme=scheme)
    if label is not None:
        ox, oy = _pt(label_offset, "label_offset")
        cx, cy = layout["centroid"]
        a = text_box(a, str(label), (cx + ox, cy + oy), color=color, anchor="cm", pad=3,
                     font_size=fs, min_font_size=min(9, fs), box_alpha=box_alpha, text_color=text_color,
                     font_path=font_path, scheme=scheme)
    return a


# ---------------------------------------------------------------- 経路に沿う文字

#: :func:`annotate_text_path` の**行のそろえ方**(経路に沿った向き)。
TEXT_PATH_ANCHORS = ("start", "center", "end")

#: 縦書きのときだけ **90 度回す**字。縦組みでは字を正立させるのが原則だが、
#: 音引き・波ダッシュ・三点リーダ・各種括弧は**回して縦に伸ばす**のが組版の作法。
#: ★句読点(。、)は回さず**右上へ寄せる**のが本来だが、ここでは寄せない ——
#: できないことを黙って近似せず、docstring に書いて残す。
#: 縦書きで**右上へ寄せる**字(句読点)。横組みでは字の左下に来る点が、
#: 縦組みでは右上に来る —— 回すのではなく**位置を動かす**のが組版の作法。
#: Windows の ``@`` 付きフォント(GDI が face 名で選ぶ縦組み用の顔)は、これを
#: font 側でやってくれていた。Pillow はフォントを**ファイルパス**で開くので
#: ``@`` の顔には到達できず、HarfBuzz の ``direction="ttb"`` も Raqm が入って
#: いる環境と入っていない環境で結果が変わる(この機械の Pillow 12.3.0 は
#: ``features.check("raqm")`` が False)。**プラットフォームで揃うほうを選ぶ**
#: という方針に従い、ここは合成で寄せる。
VERTICAL_SHIFTED_CHARS = frozenset("、。，．")

#: 上の寄せ量(送り = 全角の高さに対する比)。読み手から見て右へ、列の上へ。
_VPUNCT_SHIFT = 0.33

VERTICAL_ROTATED_CHARS = frozenset(
    "\u30fc\u301c\uff5e\u2026\u2025\uff08\uff09()\u300c\u300d"
    "\u300e\u300f\u3010\u3011\u3014\u3015\uff3b\uff3d[]{}\uff5b\uff5d"
    "\u3008\u3009\u300a\u300b\u2014\u2015\u2010\u2212-\uff1d=")


def annotate_text_path_layout(text, path, font_size=13, font_path=None, spacing=1.0,
                              start=0.0, anchor="start", offset=0.0, upright=False,
                              line_spacing=1.15):
    r"""table(dict)を返す: 折れ線に沿って 1 文字ずつ置く位置と傾き(弧長で決める)。

    文字 i の中心は弧長 ``s_i = s0 + Σ_{j<i} a_j*spacing + a_i/2``、傾きは
    その位置の線分の接線角(画面座標、度)。経路より長い文字列は ValueError。

    **位置の決め方**(2026-09-08 に追加。既定はそれまでの動作と同じ):

    * ``anchor`` —— 経路に沿ったそろえ方。``"start"``(既定・従来どおり)/
      ``"center"``(経路の中央にそろえる)/ ``"end"``(終端にそろえる)。
      ``start`` はアンカーで決めた位置から**さらにずらす**量として効く。
    * ``offset`` —— 経路に**垂直**なずらし [px]。正が**進行方向の右**
      (画面座標。y が下向きなので、左→右に進む文字なら「下」)。
      線に触れさせずに脇へ置く用途。
    * ``\n`` で**改行**。2 行目以降は ``line_spacing`` を掛けた行高だけ
      ``offset`` と同じ向き(進行方向の右)へずれる。★この 1 つの規則で、
      横書きは「下へ」、縦書きは「左へ」と**どちらも組版どおり**になる
      (縦書きは進行方向が下なので、その右は画面の左)。
    * ``upright`` —— 字を接線角に回さず**正立**させる。経路が主に縦向き
      (始点→終点の |dy| > |dx|)なら送りを字幅でなく**字高**にするので、
      これが**縦書き**になる。``VERTICAL_ROTATED_CHARS`` の字だけは 90 度回す。

    句読点(``、。，．``)は縦組みの作法どおり**右上へ寄せる**
    (:data:`VERTICAL_SHIFTED_CHARS`、寄せ量は送りの :data:`_VPUNCT_SHIFT` 倍)。
    Windows の ``@`` 付きフォントが font 側でやっていたことを、ここでは合成で行う
    —— Pillow はフォントをファイルパスで開くので ``@`` の顔に到達できず、
    HarfBuzz の ``direction="ttb"`` も Raqm の有無で結果が変わるため、
    **プラットフォームで揃うほう**を採った。

    ★**縦書きで実装していないこと**(黙って近似しない): 小書き仮名の位置補正、
    縦中横、行末の禁則。短い注記のための機能で、本文組版ではない。

    Returns
    -------
    dict
        ``{"chars": [{"char","s","xy","angle_deg","width","advance","line"}],
        "length": 経路長, "used": 最も長い行の**送りの合計**(従来どおり
        ``Σ advance*spacing``), "span": 最も長い行が**実際に占める**弧長
        (最後の字の後ろの送りを含まない —— アンカーはこちらで揃える),
        "lines": 行数, "line_height": 行送り [px], "vertical": 縦書きか}``。

    Raises
    ------
    ValueError
        文字が空、経路が 2 点未満か長さゼロ、非有限、行が経路より長い、
        アンカーと ``start`` の組み合わせで行が経路から外れる場合。
    """
    text = _clean_text(str(text))          # R123_FONT-2: the same line breaks and direction marks as measure_text
    if not text:
        raise ValueError("text is empty")
    rows = text.split("\n")
    if not any(r for r in rows):
        raise ValueError("text is empty (only line breaks)")
    p = _pts(path, "path", min_n=2)
    seg = np.hypot(np.diff(p[:, 0]), np.diff(p[:, 1]))
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    total = float(cum[-1])
    if total < 1e-9:
        raise ValueError("path has zero length")
    sp = _num(spacing, "spacing", lo=0.1)
    s0 = _num(start, "start", lo=0.0)
    off = _num(offset, "offset")
    ls = _num(line_spacing, "line_spacing", lo=0.1)
    if anchor not in TEXT_PATH_ANCHORS:
        raise ValueError(f"anchor must be one of {TEXT_PATH_ANCHORS} (got: {anchor!r})")
    up = _flag(upright, "upright")
    m = measure_text("x", font_size=font_size, font_path=font_path, min_font_size=1)
    font = m["font"]
    lh = float(_line_height(font))
    lstep = lh * ls
    # 縦書きかどうかは**始点→終点**で決める(区間ごとに変えると、折れ線の途中で
    # 送りの意味が変わって読めなくなる)。
    vertical = bool(up and abs(p[-1, 1] - p[0, 1]) > abs(p[-1, 0] - p[0, 0]))

    chars, used, span_max = [], 0.0, 0.0
    for li, row in enumerate(rows):
        if not row:
            continue                                     # 空行は 1 行ぶん送るだけ
        advs = [lh if vertical else
                (_text_width(ch, font) if ch != " " else _text_width("n", font))
                for ch in row]
        # ``span`` = 実際に占める弧長(最後の字の後ろの送りは入れない)。
        # ``used`` = 送りの合計 —— **従来の意味のまま**(壊さないため)。
        span = float(sum(a * sp for a in advs[:-1]) + advs[-1])
        span_max = max(span_max, span)
        used = max(used, float(sum(a * sp for a in advs)))
        if span > total + 1e-9:
            raise ValueError(
                f"line {li} {row!r} needs {span:.1f}px along the path but the path is "
                f"{total:.1f}px long — shorten the text, lower font_size or lengthen "
                "the path (letters piling up at the end would be unreadable)")
        base = {"start": 0.0, "center": (total - span) / 2.0,
                "end": total - span}[anchor]
        begin = base + s0
        if begin < -1e-9 or begin + span > total + 1e-9:
            raise ValueError(
                f"line {li} {row!r} with anchor={anchor!r} and start={s0:g} would run from "
                f"{begin:.1f} to {begin + span:.1f} px, outside the {total:.1f}px path — "
                "lower start, use anchor='start', or lengthen the path")
        s = begin
        for ch, adv in zip(row, advs):
            mid = s + adv / 2.0
            k = int(np.searchsorted(cum, mid, side="right") - 1)
            k = min(max(k, 0), len(seg) - 1)
            t = 0.0 if seg[k] < 1e-12 else (mid - cum[k]) / seg[k]
            ang = math.atan2(p[k + 1, 1] - p[k, 1], p[k + 1, 0] - p[k, 0])
            # 進行方向の右(画面座標、y 下向き)。行送りもオフセットもこの向き。
            nx, ny = -math.sin(ang), math.cos(ang)
            d = off + li * lstep
            px = p[k, 0] + t * (p[k + 1, 0] - p[k, 0]) + d * nx
            py = p[k, 1] + t * (p[k + 1, 1] - p[k, 1]) + d * ny
            if vertical and ch in VERTICAL_SHIFTED_CHARS:
                # 送りの逆(列の上)と、法線の逆(読み手から見た右)へ寄せる。
                # 経路が斜めでも同じ式で効く。
                q = _VPUNCT_SHIFT * adv
                px += -q * math.cos(ang) - q * nx
                py += -q * math.sin(ang) - q * ny
            xy = (float(px), float(py))
            if up:
                draw_ang = 90.0 if (vertical and ch in VERTICAL_ROTATED_CHARS) else 0.0
            else:
                draw_ang = math.degrees(ang)
            chars.append({"char": ch, "s": float(mid), "xy": xy,
                          "angle_deg": float(draw_ang),
                          "width": float(_text_width(ch, font)),
                          "advance": float(adv), "line": li})
            s += adv * sp
    return {"chars": chars, "length": total, "used": float(used),
            "span": float(span_max), "lines": len(rows),
            "line_height": float(lstep), "vertical": vertical}


def annotate_text_path(img, text, path, font_size=13, color="neutral", spacing=1.0,
                       start=0.0, draw_path=False, width=1.0, scheme="okabe_ito",
                       font_path=None, layout=None, anchor="start", offset=0.0,
                       upright=False, line_spacing=1.15, bold=False, italic=False):
    r"""画像(image2d)を返す: 折れ線に沿って文字を置く(各字を接線角に回転)。

    文字の板は敷かない(経路の上に載せる用途なので)。配置と、
    ``anchor`` / ``offset`` / ``upright``(縦書き)/ ``\n`` による改行の意味は
    :func:`annotate_text_path_layout` に書いてある。

    ``layout`` を渡した場合、そちらが**そのまま使われる** ——
    ``anchor`` などは無視されるので、両方を渡さないこと。

    ``bold`` / ``italic`` は**合成**(:func:`_bold_px` / :func:`_italic_tile`)。
    1 字ずつ焼いてから回すので、傾きは**字の縦軸に対して**掛かる(経路が
    斜めでも斜体が経路の向きに歪まない)。

    Raises
    ------
    ValueError
        :func:`annotate_text_path_layout` と同じ + 回転した字が画像の外に出る。
    """
    a = _prep(img)
    if layout is None:
        layout = annotate_text_path_layout(
            text, path, font_size=font_size, font_path=font_path, spacing=spacing,
            start=start, anchor=anchor, offset=offset, upright=upright,
            line_spacing=line_spacing)
    Image, ImageDraw, _ = _pil()
    # R127 DRAW-FONT-2: the font and the glyph check see the cleaned text, as the layout does (LRM + CR LF was refused
    #   as 'needs complex shaping' here while the layout took it)
    clean = _clean_text(str(text))
    bad = _shaping_line(clean)
    if bad is not None and not _first_font_has(clean.replace("\n", ""), font_path):
        # 字を 1 つずつ経路に置くので、組版(libraqm)があっても並べ替え・連結はされない。渡されたフォントか最初の
        # フォントに字があれば、1.3.3 と同じく論理の順に描く
        raise ValueError(
            f"the line {bad[:24]!r} needs complex shaping (Indic, Arabic, Hebrew, Thai, ...) or right-to-left "
            "reordering; text along a path places one character at a time in logical order, so it cannot "
            "draw it even where Pillow has libraqm — put the label on a straight line (text_box), or in an "
            "SVG or HTML page")
    font = _font_for_text(int(font_size), clean.replace("\n", ""), font_path)
    _require_glyphs(font, clean, font_path)          # 行ごとに見る(後の行の向きはその行の最初の強い字で決まる)
    H, W = a.shape[:2]
    if _flag(draw_path, "draw_path"):
        a = _aa_polyline(a, _pts(path, "path", 2), color, width=width, scheme=scheme)
    mask = np.zeros((H, W), dtype=np.float64)
    lh = _line_height(font)
    stroke = _bold_px(font, bold)
    for it in layout["chars"]:
        ch = it["char"]
        if ch.strip() == "":
            continue
        cw = max(1, int(math.ceil(_text_width(ch, font))))
        glyph = Image.new("L", (cw + 4 + stroke, lh + 4), 0)
        gd = ImageDraw.Draw(glyph)
        for dx in range(stroke + 1):            # 重ね打ち
            gd.text((2 + dx, 2), ch, fill=255, font=font)
        if italic:
            glyph, _lean = _italic_tile(glyph)
        rot = glyph.rotate(-it["angle_deg"], expand=True, resample=Image.BICUBIC)
        g = np.asarray(rot, dtype=np.float64) / 255.0
        gh, gw = g.shape
        x0 = int(round(it["xy"][0] - gw / 2.0))
        y0 = int(round(it["xy"][1] - gh / 2.0))
        if x0 < 0 or y0 < 0 or x0 + gw > W or y0 + gh > H:
            raise ValueError(f"character {ch!r} at {tuple(round(v, 1) for v in it['xy'])} "
                             f"leaves the {W}x{H} image once rotated — move the path inward")
        mask[y0:y0 + gh, x0:x0 + gw] = np.maximum(mask[y0:y0 + gh, x0:x0 + gw], g)
    return _blend(a, mask, _channel_color(a, color, scheme), 1.0)


# ---------------------------------------------------------------- 色分け重ね + カラーバー

# ---------------------------------------------------------------- 反転色

#: 反転のしかた。**どれにも言い切れる保証がある**ものだけを置く
#: (「たぶん見える」は入れない)。最悪のコントラスト比は 8bit の全 256 階調で
#: 実測した値(2026-09-08):
#:
#: =============== ================== ==================
#: mode            地の模様           最悪コントラスト比
#: =============== ================== ==================
#: ``complement``  残る               **1.014**(v=128 で消える)
#: ``xor``         残る(下位 bit)   **4.004**(``bits=0x80``)
#: ``contrast``    失われる           **4.583**
#: =============== ================== ==================
#:
#: * ``"complement"`` —— 素直な補色 ``1 - v``。地の模様がそのまま残るので、
#:   何の上に線が乗っているかが判る。ただし**中間調で消える**(下記)。
#: * ``"xor"`` —— 8bit に量子化して ``bits`` と排他的論理和を取る。著者が
#:   実際に使っていた「反転色を bit マスクで掛ける」やり方で、既定の
#:   ``bits=0x80`` は**最上位 bit だけ**を反転する。値は必ず 128 階調跳ぶので
#:   消えず(最悪 4.004)、下位 7 bit が残るので**地の模様も残る** ——
#:   ``complement`` の利点を保ったまま崖だけ無くしたもの。
#:   ``bits=0xFF`` は ``complement`` と同じ(崖ごと同じ)。
#: * ``"contrast"`` —— 画素ごとに白か黒へ倒す(相対輝度が
#:   :data:`_CONTRAST_PIVOT` 未満なら白)。地の模様は失われるが、
#:   **どんな地の上でもコントラスト比 4.58 以上**が出る。
INVERT_MODES = ("complement", "xor", "contrast")

#: ``mode="xor"`` の既定の bit マスク。最上位 bit だけを反転する。
DEFAULT_XOR_BITS = 0x80

#: 「見えない」と判定するコントラスト比。8bit グレーの中間調 v=128 で補色
#: (v=127)とのコントラスト比は **1.014**(実測 2026-09-08)—— 比 1.0 が
#: 「同じ色」なので、実質不可視。1.5 未満になるのは v ∈ [113, 142] の
#: 30/256 階調 = 全階調の 12 %。
INVERT_MIN_CONTRAST = 1.5

#: ``mode="contrast"`` で白へ倒すか黒へ倒すかの境目(相対輝度)。白との比と
#: 黒との比が等しくなる点、すなわち ``(L+0.05)**2 == 0.05*1.05`` の解。
#: ここを境に選ぶので、最悪でも ``1.05/(L+0.05) = 4.583`` が保証される
#: (8bit の格子で実測すると v=117 の 4.61 が最小)。
_CONTRAST_PIVOT = math.sqrt(0.0525) - 0.05

#: 反転が見えないと判ったときの振る舞い。
INVISIBLE_POLICIES = ("warn", "raise", "ignore")


def _xor_bits(bits):
    """``mode="xor"`` の bit マスクを検算する。**0 は拒否**(何も起きない)。"""
    n = int(bits)
    if n != bits or not (1 <= n <= 255):
        raise ValueError(
            f"bits must be an integer in 1..255 (got: {bits!r}) — 0 would leave the "
            "image untouched, which is a drawing that silently does nothing")
    return n


def _inverted(a, mode, bits=DEFAULT_XOR_BITS):
    """``a``(float64 [0,1])を反転した画像。形とチャンネル数はそのまま。

    4 チャンネル以上のときは**先頭 3 本だけ**を反転する。α を反転すると
    「見えるようにしたつもりが透明になる」ので、そこは触らない。

    ``mode="xor"`` は 8bit に量子化してから排他的論理和を取る ——
    ``[0,1]`` の実数のままでは「bit を反転する」に意味が無いので、
    **ここだけは 8bit の話**であることを隠さない(往復で最大 1/255 丸まる)。
    """
    if mode not in INVERT_MODES:
        raise ValueError(f"mode must be one of {INVERT_MODES} (got: {mode!r})")
    out = a.copy()
    n = None if a.ndim == 2 else min(3, a.shape[2])
    if mode == "complement":
        if n is None:
            out[...] = 1.0 - out
        else:
            out[..., :n] = 1.0 - out[..., :n]
        return out
    if mode == "xor":
        m = np.uint8(_xor_bits(bits))
        if n is None:
            q = np.clip(np.rint(a * 255.0), 0.0, 255.0).astype(np.uint8)
            out[...] = (q ^ m).astype(np.float64) / 255.0
        else:
            q = np.clip(np.rint(a[..., :n] * 255.0), 0.0, 255.0).astype(np.uint8)
            out[..., :n] = (q ^ m).astype(np.float64) / 255.0
        return out
    flip = np.where(_luma_field(a) < _CONTRAST_PIVOT, 1.0, 0.0)
    if n is None:
        out[...] = flip
    else:
        out[..., :n] = flip[..., None]
    return out


def _invert_report(a, out, claim):
    """反転が乗る画素 ``claim`` での見え方。``claim`` は [0,1] の重み。

    ★測るのは「地 ``a``」と「**実際に置かれた色** ``out``」の比であって、
    「地」と「理想の反転色」の比ではない。この 2 つは ``alpha`` や被覆率が
    1 未満のときに逆の答えを出す —— 黒地に ``alpha=0.5`` の補色は中間調に
    なるが、黒の上では比 5.28 で十分見える。理想の色で測ると、そこを
    「見えない」と言ってしまう(逆に、中間調の地では本当に消える)。
    """
    cr = _contrast_field(a, out)
    take = claim >= 0.5
    n = int(np.count_nonzero(take))
    if n == 0:
        return {"pixels": 0, "min_contrast": float("nan"),
                "median_contrast": float("nan"), "invisible_fraction": 0.0,
                "worst_xy": None}
    vals = cr[take]
    idx = np.argmin(np.where(take, cr, np.inf))
    y, x = np.unravel_index(int(idx), cr.shape)
    return {"pixels": n,
            "min_contrast": float(vals.min()),
            "median_contrast": float(np.median(vals)),
            "invisible_fraction": float(np.mean(vals < INVERT_MIN_CONTRAST)),
            "worst_xy": (int(x), int(y))}


def _invert_guard(rep, mode, min_contrast, on_invisible, op):
    """見えない反転を黙って通さない。``on_invisible`` で強さを選ぶ。"""
    if on_invisible not in INVISIBLE_POLICIES:
        raise ValueError(
            f"on_invisible must be one of {INVISIBLE_POLICIES} (got: {on_invisible!r})")
    if on_invisible == "ignore" or rep["pixels"] == 0:
        return
    if not (rep["min_contrast"] < float(min_contrast)):
        return
    msg = ("%s(mode=%r): the inverted colour is invisible against what is actually "
           "underneath — %.1f %% of the %d drawn pixels fall below contrast %.2f "
           "(worst %.3f at %r). A mid-grey background is the classic case: at 8-bit "
           "v=128 the complement is v=127, contrast 1.014. Use mode=\"xor\" (flips the "
           "top bit, keeps the texture, guaranteed >= 4.00) or mode=\"contrast\" "
           "(white/black per pixel, guaranteed >= 4.58), or draw in a fixed colour."
           % (op, mode, 100.0 * rep["invisible_fraction"], rep["pixels"],
              float(min_contrast), rep["min_contrast"], rep["worst_xy"]))
    if on_invisible == "raise":
        raise ValueError(msg)
    warnings.warn(msg, RuntimeWarning, stacklevel=3)


def _invert_blend(a, claim, mode, bits=DEFAULT_XOR_BITS):
    """``out = a*(1-w) + inverted(a)*w``。**この順が正典**(:func:`_blend` と同じ)。"""
    inv = _inverted(a, mode, bits)
    w = np.clip(np.asarray(claim, dtype=np.float64), 0.0, 1.0)
    if a.ndim == 2:
        return a * (1.0 - w) + inv * w
    return a * (1.0 - w)[..., None] + inv * w[..., None]


def annotate_invert_visibility(img, mask, mode="complement", alpha=1.0,
                               bits=DEFAULT_XOR_BITS):
    """反転色が**その地の上で本当に見えるか**を、描く前に測る。

    反転色の利点は「地の色を知らなくてよい」ことだが、弱点はたった 1 つで、
    しかも致命的 —— **中間調では反転しても同じ色になる**。8bit グレーの
    v=128 に対する補色は v=127 で、WCAG のコントラスト比は **1.014**
    (比 1.0 が「同じ色」。実測 2026-09-08)。比 1.5 を下回る帯は
    v ∈ [113, 142] の 30/256 階調 = 全階調の 12 % に及ぶ。

    :func:`annotate_invert` と :func:`annotate_invert_path` は内部でこれを
    呼んで警告するが、**自分で fail-closed にしたいとき**はこの op で測って
    から描く(``min_contrast`` を見て、低ければ ``mode="contrast"`` に倒す)。

    Parameters
    ----------
    img : (H,W) または (H,W,C)
        地。値域 [0,1]。
    mask : (H,W)
        反転を乗せるところ。真偽か [0,1] の重み。**形が違えば例外**。
    mode : str
        :data:`INVERT_MODES` のいずれか。
    alpha : float
        反転の効き。描くときと同じ値を渡すこと —— 見え方は「反転色」ではなく
        **実際に置かれる色**で決まるので、``alpha`` を落とすと答えが変わる。

    Returns
    -------
    dict
        ``pixels``(重み >= 0.5 の画素数) / ``min_contrast`` /
        ``median_contrast`` / ``invisible_fraction``(比が
        :data:`INVERT_MIN_CONTRAST` 未満の割合) / ``worst_xy``(最悪の画素、
        無ければ ``None``)。

    Examples
    --------
    >>> import numpy as np, annotate
    >>> flat = np.full((8, 8), 128 / 255.0)          # 中間調 —— 反転が消える地
    >>> rep = annotate.annotate_invert_visibility(flat, np.ones((8, 8), bool))
    >>> round(rep["min_contrast"], 3)
    1.014
    >>> rep["invisible_fraction"]
    1.0
    >>> annotate.annotate_invert_visibility(flat, np.ones((8, 8), bool),
    ...                                     mode="contrast")["min_contrast"] > 4.5
    True
    """
    a = _prep(img)
    bits = require_int_param(bits, "bits", "annotate_invert_visibility", minimum=1)
    alpha = require_positive_finite(alpha, "alpha", "annotate_invert_visibility", allow_zero=True)
    if alpha > 1.0:
        raise ValueError(f"alpha must be within [0,1] (got: {alpha})")
    claim = _mask_weights(a, mask) * alpha
    return _invert_report(a, _invert_blend(a, claim, mode, bits), claim)


def annotate_invert(img, mask, draw="fill", width=1.5, mode="complement", alpha=1.0,
                    bits=DEFAULT_XOR_BITS, min_contrast=INVERT_MIN_CONTRAST,
                    on_invisible="warn"):
    """領域(region)を**反転色**で塗る/縁取る。

    「地が明るいか暗いか判らないので、どちらでも見える色で描きたい」という
    ときの古典手。塗り色を決めずに済むかわりに、**中間調で消える**ので
    :func:`annotate_invert_visibility` の測定を内側で必ず通す。

    ★**地がモノクロ(グレー)なら、まず彩度のある色を検討すること**。灰色には
    彩度が無いので、彩度のある色はどの階調とも**色相で**区別がつく —— 反転色
    より確実で、しかも「これは重ねた線だ」と一目で判る
    (:func:`annotate_outline` / :func:`overlay_mask` に役割色を渡す)。
    反転色が本領を発揮するのは、地がカラーで**どの色を選んでも衝突しうる**とき。
    なお :func:`annotate_invert_visibility` が測るのは WCAG の**輝度**比なので、
    「輝度は同じだが色相が違う」ような見え方は評価できない —— 色で描くなら、
    この op の数字は当てにしないこと。

    Parameters
    ----------
    mask : (H,W)
        領域。真偽か [0,1] の重み。**画像と形が違えば例外**。
    draw : {"fill", "margin"}
        HALCON の ``set_draw`` と同じ語。``"fill"`` は中身ごと、``"margin"``
        は**輪郭だけ**を反転する。輪郭は領域の内外へそれぞれ
        ``max(1, round(width / 2))`` 画素ずつ広がる帯。
    width : float
        ``draw="margin"`` のときの帯幅を決める値(画素)。
    mode : str
        :data:`INVERT_MODES`。``"complement"`` は地の模様を残し、``"xor"`` は
        模様を残したまま消えないことを保証し、``"contrast"`` は白黒に倒して
        見えることを保証する。
    bits : int
        ``mode="xor"`` の bit マスク(1..255)。既定 ``0x80`` は最上位 bit だけを
        反転する ―― **必ず 128 階調跳ぶので消えない**。``0xFF`` にすると
        ``complement`` と同じ(崖ごと同じ)、``0x0F`` のような下位だけの
        マスクは**どの階調でも見えない**(実測: 全 256 階調で比 1.5 未満)。
    alpha : float
        反転の効き。1.0 で完全に反転、0.5 なら地と反転色の中間
        (**``mode="complement"`` の 0.5 は必ず中間調になる** —— 反転色を
        半分にすると消えるのは道理なので、警告はそれを拾う)。
    min_contrast, on_invisible :
        見えないと判ったときの扱い。``"warn"``(既定)/ ``"raise"``(fail-closed)
        / ``"ignore"``。

    Returns
    -------
    (H,W[,C]) float64
        反転を乗せた複製。**入力は書き換えない**。

    Raises
    ------
    ValueError
        形の不一致 / 値域外 / 未知の ``draw`` ``mode`` ``on_invisible`` /
        ``on_invisible="raise"`` で不可視。

    Examples
    --------
    >>> import numpy as np, annotate
    >>> img = np.zeros((16, 16)); img[4:12, 4:12] = 1.0
    >>> m = np.zeros((16, 16), bool); m[6:10, 6:10] = True
    >>> out = annotate.annotate_invert(img, m)
    >>> float(out[7, 7]), float(out[1, 1])
    (0.0, 0.0)
    >>> ring = annotate.annotate_invert(img, m, draw="margin", width=1)
    >>> float(ring[7, 7])                      # 中身は触らない
    1.0
    """
    a = _prep(img)
    bits = require_int_param(bits, "bits", "annotate_invert", minimum=1)
    wgt = _mask_weights(a, mask)
    if draw not in ("fill", "margin"):
        raise ValueError(f'draw must be "fill" or "margin" (got: {draw!r})')
    alpha = require_positive_finite(alpha, "alpha", "annotate_invert", allow_zero=True)
    if alpha > 1.0:
        raise ValueError(f"alpha must be within [0,1] (got: {alpha})")
    if draw == "margin":
        from scipy import ndimage
        n = max(1, int(round(_num(width, "width", lo=0.0) / 2.0)))
        b = wgt > 0.5
        ring = ndimage.binary_dilation(b, iterations=n) ^ ndimage.binary_erosion(b, iterations=n)
        wgt = ring.astype(np.float64)
    claim = wgt * alpha
    out = _invert_blend(a, claim, mode, bits)
    _invert_guard(_invert_report(a, out, claim), mode, min_contrast, on_invisible,
                  "annotate_invert")
    return out


def annotate_invert_path(img, points, width=1.5, closed=False, dash=None,
                         mode="complement", alpha=1.0, bits=DEFAULT_XOR_BITS,
                         min_contrast=INVERT_MIN_CONTRAST, on_invisible="warn"):
    """折れ線(line)を**反転色**で描く。アンチエイリアスつき。

    線は領域より不利で、そこがこの op を分けている理由 —— 太さ 1.5 画素の
    線は端の画素の被覆率が 0.3 程度しかないため、**反転しても被覆の分しか
    動かない**。中間調の地では領域よりさらに先に消える。判定は「被覆率
    0.5 以上の画素」で行う(それ未満は元から半透明なので、見えなくても
    それは反転のせいではない)。

    Parameters
    ----------
    points : (N,2)
        折れ線の頂点 ``(x, y)``(画素座標)。
    width : float
        線の太さ(画素、0.5 以上)。
    closed : bool
        真なら最後の点と最初の点を結ぶ。
    dash : (on, off) or None
        破線の刻み(画素)。:func:`_dash_pieces` と同じ規則。
    mode, alpha, min_contrast, on_invisible :
        :func:`annotate_invert` と同じ。

    Returns
    -------
    (H,W[,C]) float64
        反転を乗せた複製。

    Examples
    --------
    >>> import numpy as np, annotate
    >>> img = np.zeros((16, 32))
    >>> out = annotate.annotate_invert_path(img, [(2, 8), (29, 8)], width=3)
    >>> float(out[8, 15])                       # 黒地の上なので白い線になる
    1.0
    >>> float(out[2, 15])                       # 線から離れたところは元のまま
    0.0
    """
    pts = _pts(points, "points", min_n=2)
    a = _prep(img)
    w = _num(width, "width", lo=0.5)
    if not (0.0 <= float(alpha) <= 1.0):
        raise ValueError(f"alpha must be within [0,1] (got: {alpha})")
    window, cov = _path_coverage(a.shape[:2], pts, bool(closed), dash, w)
    claim = np.zeros(a.shape[:2], dtype=np.float64)
    claim[window] = cov * float(alpha)
    out = _invert_blend(a, claim, mode, bits)
    _invert_guard(_invert_report(a, out, claim), mode, min_contrast, on_invisible,
                  "annotate_invert_path")
    return out


# ---------------------------------------------------------------- 表

#: 桁のそろえ方。``"auto"`` は**数に見える桁だけ右そろえ**にする(表で数を
#: 読むときに桁が縦に並ぶのは、そろえ方が右のときだけ)。
TABLE_ALIGNS = ("auto", "left", "center", "right")

#: 桁間の既定を決める係数(行高に対する比)。**フォントサイズに比例**するので、
#: サイズを変えれば間隔も一緒に動く。
_COL_GAP_RATIO = 0.6


def _looks_numeric(s):
    """「数として読む桁か」の判定。表示のための記号は落として float に掛ける。

    ``1,234`` ``-3.2`` ``±0.5`` ``12 %`` は数、``N/A`` ``12 mm`` は数でない
    (単位つきは**桁が揃わない**ので左そろえのほうが読みやすい)。
    """
    t = str(s).strip().replace(",", "").replace("\u00a0", "")
    if t.endswith("%"):
        t = t[:-1].strip()
    if t[:1] in ("+", "-", "\u00b1"):
        t = t[1:]
    if not t:
        return False
    try:
        float(t)
    except ValueError:
        return False
    return True


def _table_cells(text):
    """タブ区切りの文字列を ``[[cell, ...], ...]`` にする。**歯抜けは例外**。

    足りない桁を黙って空で埋めると、**表は出るが列がずれる** —— 数字が 1 つ
    隣の見出しの下に並ぶので、図としては最悪の壊れ方をする。
    """
    # R127 DRAW-FONT-1: a row ends at CR LF as at LF (csv.writer and Windows files); the CR stayed in the last cell and
    #   counted as a second line, so the table was drawn at almost twice its height
    body = str(text).replace("\r\n", "\n")
    while body.endswith("\n"):
        body = body[:-1]
    rows = body.split("\n")
    if not rows or not any(r for r in rows):
        raise ValueError("table text is empty")
    cells = [r.split("\t") for r in rows]
    n = len(cells[0])
    bad = [(i, len(c)) for i, c in enumerate(cells) if len(c) != n]
    if bad:
        raise ValueError(
            f"row {bad[0][0]} has {bad[0][1]} columns but row 0 has {n} — every row needs "
            "the same number of tabs (padding it out silently would put the numbers under "
            "the wrong headings)")
    return cells


def annotate_table_layout(text, xy, anchor="lt", font_size=13, font_path=None, pad=6,
                          col_gap=None, row_gap=0, align="auto", header=False,
                          bold=False, italic=False, line_spacing=1.15):
    r"""table(dict)を返す: タブ区切りの文字列を**表**として置く桁と行の位置。

    行は ``\n``、桁は ``\t`` で切る。桁幅は**指定されたサイズの実フォントで
    1 セルずつ測った幅の最大**で決まる —— 文字数で数えると和文と英数字で
    必ずずれるので、測る以外に正しくやりようがない。

    Parameters
    ----------
    text : str
        タブ区切り。全行の桁数が同じであること(違えば **ValueError**)。
    xy : (x, y)
        ``anchor`` で指す位置(**x=col, y=row**)。
    anchor : str
        ``'lt','ct','rt','lm','cm','rm','lb','cb','rb'`` の 9 通り。
    font_size : int
        文字サイズ [px]。
    font_path : str or None
        使用するフォントファイル。None は既定フォント。
    pad : int
        表の内側余白 [px]。
    col_gap : int or None
        桁の間 [px]。**None(既定)なら行高 ×0.6 を四捨五入**するので、
        フォントサイズを変えれば間隔も一緒に動く。
    row_gap : int
        行の間に足す [px](0 なら行送りのまま)。
    line_spacing : float
        セル内の複数行テキストの行送り倍率。
    align : str or sequence
        :data:`TABLE_ALIGNS` のいずれか、または桁ごとの並び。``"auto"``
        (既定)は**その桁の値がすべて数に見えるときだけ右そろえ**にする。
        ``header=True`` なら見出し行は判定から外す。
    header : bool
        真なら 1 行目を見出しとして**太字**にし、下に罫を 1 本引く。
    bold, italic : bool or int
        合成字体(:func:`_bold_px` / :func:`_italic_tile`)。``header`` の
        太字はこれとは別で、見出し行にだけ掛かる。

    Returns
    -------
    dict
        ``{"rect": (x,y,w,h), "ncols", "nrows", "col_w": [...], "col_x": [...],
        "row_y": [...], "row_h", "col_gap", "align": [...], "header",
        "rule_y": 見出しの罫の y(header が偽なら None),
        "cells": [{"text","row","col","xy","width","bold"}]}``。
        ``col_x`` / ``row_y`` / ``cells[i]["xy"]`` はすべて**画像座標**。

    Raises
    ------
    ValueError
        桁数が行でそろわない / 空 / 未知の ``align`` ``anchor`` /
        ``align`` の長さが桁数と違う。

    Examples
    --------
    >>> import annotate
    >>> lay = annotate.annotate_table_layout("名前\t値\nA\t1.5\nB\t22.25", (10, 10))
    >>> lay["ncols"], lay["nrows"], lay["align"]
    (2, 3, ['left', 'left'])
    >>> lay2 = annotate.annotate_table_layout("名前\t値\nA\t1.5\nB\t22.25", (10, 10),
    ...                                       header=True)
    >>> lay2["align"]                        # 見出しを外すと 2 桁目は数だけ
    ['left', 'right']
    """
    cells = _table_cells(text)
    nrows, ncols = len(cells), len(cells[0])
    pad = int(_num(pad, "pad", lo=0))
    row_gap = int(_num(row_gap, "row_gap", lo=0))
    hdr = _flag(header, "header")
    if isinstance(align, str):
        if align not in TABLE_ALIGNS:
            raise ValueError(f"align must be one of {TABLE_ALIGNS} (got: {align!r})")
        aligns = [align] * ncols
    else:
        aligns = [str(v) for v in align]
        if len(aligns) != ncols:
            raise ValueError(
                f"align has {len(aligns)} entries but the table has {ncols} columns")
        for v in aligns:
            if v not in TABLE_ALIGNS:
                raise ValueError(f"align must be one of {TABLE_ALIGNS} (got: {v!r})")

    # 1 セルずつ**実フォントで**測る。見出しは太字ぶん広い。
    meas = [[measure_text(c, font_size=font_size, font_path=font_path,
                          line_spacing=line_spacing,
                          bold=(True if (hdr and r == 0) else bold), italic=italic)
             for c in row] for r, row in enumerate(cells)]
    col_w = [int(max(meas[r][c]["width"] for r in range(nrows))) for c in range(ncols)]
    lh = int(max(m["line_height"] for row in meas for m in row))
    gap = int(round(lh * _COL_GAP_RATIO)) if col_gap is None else int(
        _num(col_gap, "col_gap", lo=0))
    row_h = lh + row_gap
    # R123_FONT-1: CR・U+2028 などでセルの中が 2 行以上になった行は、その行の高さを行の数だけ広げる
    #   (1 行の高さのままだと、2 行目が次の行に重なるか、表の外で切れた)。1 行のセルだけの表は今までと同じ
    row_hs = [max(lh, max(int(meas[r][c]["height"]) for c in range(ncols))) + row_gap for r in range(nrows)]
    rule = lh // 3 if hdr else 0                       # 見出しの罫のぶんの隙間

    # auto: その桁が(見出しを除いて)すべて数に見えるなら右そろえ
    start = 1 if (hdr and nrows > 1) else 0
    for c in range(ncols):
        if aligns[c] != "auto":
            continue
        vals = [cells[r][c] for r in range(start, nrows) if cells[r][c].strip()]
        aligns[c] = "right" if (vals and all(_looks_numeric(v) for v in vals)) else "left"

    w = 2 * pad + sum(col_w) + gap * (ncols - 1)
    h = 2 * pad + sum(row_hs) + rule
    x0, y0 = _anchor_origin(anchor, int(round(xy[0])), int(round(xy[1])), w, h)

    col_x, x = [], x0 + pad
    for c in range(ncols):
        col_x.append(int(x))
        x += col_w[c] + gap
    row_y, out = [], []
    for r in range(nrows):
        y = y0 + pad + sum(row_hs[:r]) + (rule if (hdr and r > 0) else 0)
        row_y.append(int(y))
        for c in range(ncols):
            cw = int(meas[r][c]["width"])
            al = aligns[c]
            cx = col_x[c] if al == "left" else (
                col_x[c] + col_w[c] - cw if al == "right"
                else col_x[c] + (col_w[c] - cw) // 2)
            out.append({"text": cells[r][c], "row": r, "col": c,
                        "xy": (int(cx), int(y)), "width": cw,
                        "bold": (True if (hdr and r == 0) else bold)})
    return {"rect": (int(x0), int(y0), int(w), int(h)), "ncols": ncols, "nrows": nrows,
            "col_w": col_w, "col_x": col_x, "row_y": row_y, "row_h": int(row_h),
            "row_hs": [int(v) for v in row_hs],          # R127 DRAW-FONT-4: each row's own height
            "col_gap": int(gap), "align": aligns, "header": hdr,
            "rule_y": (int(row_y[0] + row_hs[0] + rule // 2) if hdr else None),
            "cells": out}


def annotate_table(img, text, xy, anchor="lt", font_size=13, color="neutral",
                   text_color=None, box_color=None, box_alpha=0.72, pad=6,
                   col_gap=None, row_gap=0, align="auto", header=False, grid=False,
                   border=0, border_color=None, font_path=None, scheme="okabe_ito",
                   min_contrast=DEFAULT_MIN_CONTRAST, bold=False, italic=False,
                   line_spacing=1.15, style=None, layout=None):
    r"""画像(image2d)を返す: タブ区切りの文字列を**表**として描く(半透明の板つき)。

    桁幅は :func:`annotate_table_layout` が実フォントで測って決める。既定の
    桁間は行高の 0.6 倍なので、``font_size`` を変えれば間隔も一緒に動く。
    板は既定で半透明(``box_alpha=0.72``、0 で板なし)。

    Parameters
    ----------
    box_alpha : float
        板の不透明度 [0,1]。**0 で板を描かない**。半透明にすると下の絵が
        透けるので、文字色は「実際に下に出る色」に対して検査される。
    grid : bool
        真なら桁と行の境に薄い罫を引く。既定は引かない(罫の無い表のほうが
        読みやすいことが多く、必要なときだけ足せばよい)。
    header : bool
        真なら 1 行目を太字にし、下に罫を 1 本引く。
    align : str or sequence
        :data:`TABLE_ALIGNS`。既定 ``"auto"`` は数の桁だけ右そろえ。
    layout : dict or None
        :func:`annotate_table_layout` の返りを渡すと再計算しない。
        **渡した場合、``anchor`` などは無視される**(両方渡さないこと)。

    Returns
    -------
    (H,W[,C]) float64
        表を描いた複製。**入力は書き換えない**。

    Raises
    ------
    ValueError
        :func:`annotate_table_layout` と同じ + 表が画像からはみ出す +
        文字が下地に対して ``min_contrast`` を割る(**黙って切らない**)。

    Examples
    --------
    >>> import numpy as np, annotate
    >>> img = np.zeros((120, 260, 3))
    >>> out = annotate.annotate_table(img, "項目\t値\n面積\t12.5\n周長\t9.75",
    ...                               (10, 10), header=True)
    >>> out.shape
    (120, 260, 3)
    >>> float(np.abs(out - img).max()) > 0.1
    True
    """
    a = _prep(img)
    if layout is None:
        layout = annotate_table_layout(text, xy, anchor=anchor, font_size=font_size,
                                       font_path=font_path, pad=pad, col_gap=col_gap,
                                       row_gap=row_gap, align=align, header=header,
                                       bold=bold, italic=italic,
                                       line_spacing=line_spacing)
    if not (0.0 <= float(box_alpha) <= 1.0):
        raise ValueError(f"box_alpha must be within [0,1] (got: {box_alpha})")
    x0, y0, w, h = layout["rect"]
    _check_inside(a, (x0, y0, w, h), name="table", what="table plate")

    ink = None if text_color is None else _rgb(text_color, scheme)
    plate = _rgb(_PLATE_RGB if box_color is None else box_color, scheme)
    edge = _rgb(color if border_color is None else border_color, scheme)

    if box_alpha > 0.0:                                # 板 -> 罫 -> 文字 の順
        wgt = np.zeros(a.shape[:2], dtype=np.float64)
        wgt[y0:y0 + h, x0:x0 + w] = 1.0
        a = _blend(a, wgt, _channel_color(a, plate, scheme), float(box_alpha))
    ink = _pick_ink(a, (x0, y0, w, h), ink, min_contrast, scheme, "table")

    rules = np.zeros(a.shape[:2], dtype=np.float64)
    if layout["header"] and layout["rule_y"] is not None:
        ry = int(layout["rule_y"])
        rules[ry:ry + 1, x0 + pad:x0 + w - pad] = 1.0
    if _flag(grid, "grid"):
        for c in range(1, layout["ncols"]):            # 桁の境は桁間の中央
            gx = layout["col_x"][c] - int(round(layout["col_gap"] / 2.0))
            rules[y0 + pad:y0 + h - pad, gx:gx + 1] = np.maximum(
                rules[y0 + pad:y0 + h - pad, gx:gx + 1], 0.45)
        for r in range(1, layout["nrows"]):
            gy = int(layout["row_y"][r]) - 1
            rules[gy:gy + 1, x0 + pad:x0 + w - pad] = np.maximum(
                rules[gy:gy + 1, x0 + pad:x0 + w - pad], 0.45)
    if rules.any():
        a = _blend(a, rules, _channel_color(a, ink, scheme), 1.0)

    tile = np.zeros((h, w), dtype=np.float64)          # 表の大きさぶんだけ焼く
    for cell in layout["cells"]:
        if not cell["text"].strip():
            continue
        m = measure_text(cell["text"], font_size=font_size, font_path=font_path,
                         line_spacing=line_spacing, bold=cell["bold"], italic=italic)
        tile = np.maximum(tile, _text_mask(
            (h, w), m["lines"], m["font"], cell["xy"][0] - x0, cell["xy"][1] - y0,
            m["line_height"], bold=cell["bold"], italic=italic))
    mask = np.zeros(a.shape[:2], dtype=np.float64)
    mask[y0:y0 + h, x0:x0 + w] = tile
    a = _blend(a, mask, _channel_color(a, ink, scheme), 1.0)

    if border > 0:
        pts = [(x0, y0), (x0 + w - 1, y0), (x0 + w - 1, y0 + h - 1), (x0, y0 + h - 1)]
        a = imagedraw.draw_polyline(a, pts, color=_channel_color(a, edge, scheme),
                                    closed=True, **_style(style, border))
    return a


def annotate_colorbar(img, field, rect, lut=None, vmin=None, vmax=None, alpha=0.6,
                      mask=None, unit="", label_fmt="{:.3g}", orientation="vertical",
                      font_size=12, scheme="okabe_ito", font_path=None, text_color=None,
                      nan_transparent=False):
    """画像(image2d)を返す: スカラ場を LUT で色分けして重ね、カラーバーを添える。

    ``t = (field - vmin)/(vmax - vmin)`` を [0,1] に**クリップ**し ``lut[round(t*(n-1))]``
    で色にする(範囲外の値は端の色 —— カラーバーの端と同じなので嘘にならない)。
    重ねは ``alpha`` の α 合成、``mask`` を渡せばその画素だけ。

    Parameters
    ----------
    field : (H, W)
        画像と同じ大きさのスカラ場。非有限は ``nan_transparent=True`` のときだけ
        透明として許す(既定は ValueError)。
    lut : (n, 3) or None
        None なら :func:`palette.diverging_lut` の 256 段。
    vmin, vmax : float or None
        None なら場の(有限値の)最小・最大。等しければ ValueError。

    Raises
    ------
    ValueError
        形の不一致、非有限(許可なし)、vmin == vmax、alpha が [0,1] の外、
        バーの矩形が画像外、LUT の形。
    """
    a = _prep(img)
    f = np.asarray(field, dtype=np.float64)
    if f.shape != a.shape[:2]:
        raise ValueError(f"field shape {f.shape} does not match the image {a.shape[:2]}")
    al = _num(alpha, "alpha", lo=0.0, hi=1.0)
    finite = np.isfinite(f)
    if not finite.all():
        if not _flag(nan_transparent, "nan_transparent"):
            raise ValueError(f"field holds {int((~finite).sum())} non-finite value(s); pass "
                             "nan_transparent=True to leave them uncoloured on purpose")
    if not finite.any():
        raise ValueError("field has no finite value to colour")
    t_lut = palette.diverging_lut(256) if lut is None else np.asarray(lut, dtype=np.float64)
    if t_lut.ndim != 2 or t_lut.shape[1] < 3 or t_lut.shape[0] < 2:
        raise ValueError(f"lut must be (n>=2, 3) (got: {t_lut.shape})")
    lo = float(np.min(f[finite])) if vmin is None else _num(vmin, "vmin")
    hi = float(np.max(f[finite])) if vmax is None else _num(vmax, "vmax")
    if lo == hi:
        raise ValueError(f"vmin == vmax == {lo:g} — a colour scale over a zero range says nothing")
    t = np.clip((np.where(finite, f, lo) - lo) / (hi - lo), 0.0, 1.0)
    idx = np.round(t * (t_lut.shape[0] - 1)).astype(int)
    rgb = t_lut[idx][..., :3]
    wgt = finite.astype(np.float64)
    if mask is not None:
        m = np.asarray(mask)
        if m.shape != a.shape[:2]:
            raise ValueError(f"mask shape {m.shape} does not match the image {a.shape[:2]}")
        wgt = wgt * (m.astype(np.float64) > 0.5)
    w = np.clip(wgt * al, 0.0, 1.0)
    if a.ndim == 2:
        a = a * (1.0 - w) + rgb.mean(axis=2) * w
    else:
        c = a.shape[2]
        col = rgb if c >= 3 else rgb.mean(axis=2)[..., None]
        if c == 4:
            col = np.concatenate([rgb, np.ones(rgb.shape[:2] + (1,))], axis=2)
        a = a * (1.0 - w)[..., None] + col * w[..., None]
    return color_bar(a, t_lut, rect, vmin=lo, vmax=hi, unit=unit, label_fmt=label_fmt,
                     orientation=orientation, font_size=font_size, font_path=font_path,
                     scheme=scheme, text_color=text_color)


# ---------------------------------------------------------------- パネル文字と図の組版

def _panel_letter(i, style):
    if i < 0 or i >= len(_LETTERS):
        raise ValueError(f"panel index {i} has no single letter (a-z); split the figure")
    ch = _LETTERS[i]
    if style == "paren":
        return f"({ch})"
    if style == "half":
        return f"{ch})"
    if style == "plain":
        return ch
    if style == "upper":
        return ch.upper()
    raise ValueError(f"letter style must be 'paren'|'half'|'plain'|'upper' (got: {style!r})")


def annotate_panel_label(img, letter="a", corner="lt", margin=8, style="paren", font_size=16,
                         color="neutral", box_alpha=0.72, text_color=None, box_color=None,
                         scheme="okabe_ito", font_path=None):
    """画像(image2d)を返す: パネル文字 ``(a)``/``(b)`` を隅に置く。

    ``letter`` は 1 文字(``'a'``)か 0 始まりの番号(``0`` → a)。``style`` で
    ``(a)`` / ``a)`` / ``a`` / ``A`` を選ぶ。

    Raises
    ------
    ValueError
        未知の corner / style、文字が画像に収まらない。
    """
    a = _prep(img)
    H, W = a.shape[:2]
    margin = _num(margin, "margin", lo=0, integer=True)
    if isinstance(letter, str):
        if len(letter) != 1 or letter.lower() not in _LETTERS:
            raise ValueError(f"letter must be a single a-z letter or an index (got: {letter!r})")
        idx = _LETTERS.index(letter.lower())
    else:
        idx = _num(letter, "letter", lo=0, integer=True)
    text = _panel_letter(idx, style)
    x, y = _corner_xy(corner, W, H, margin)
    return text_box(a, text, (x, y), color=color, anchor=corner, pad=4, font_size=font_size, min_font_size=min(9, int(font_size)),
                    box_alpha=box_alpha, text_color=text_color, box_color=box_color,
                    font_path=font_path, scheme=scheme)


def annotate_figure_grid_layout(shapes, ncols=2, pad=10, caption_h=32, title_h=0,
                                letter_style="paren"):
    """table(dict)を返す: 多パネル図の組版(セル・パネル・見出し帯の矩形)を閉形式で。

    :func:`panel_grid` と同じ式: ``cw/ch`` は最大パネル寸、
    ``W = 2*pad + ncols*cw + (ncols-1)*pad``、
    ``H = title_h + 2*pad + nrows*(ch+caption_h) + (nrows-1)*pad``。
    パネルは拡大せずセルの中央に置く。

    Returns
    -------
    dict
        ``{"size":(H,W), "cells":[(x,y,cw,ch)], "panels":[(x,y,w,h)],
        "captions":[(x,y,cw,caption_h)], "letters":[str], "ncols", "nrows"}``。

    Raises
    ------
    ValueError
        shapes が空、ncols < 1、負の余白、26 枚を超える。
    """
    shp = [_shape2(s, f"shapes[{i}]") for i, s in enumerate(shapes)]
    if not shp:
        raise ValueError("shapes is empty")
    ncols = _num(ncols, "ncols", lo=1, integer=True)
    pad = _num(pad, "pad", lo=0, integer=True)
    cap = _num(caption_h, "caption_h", lo=0, integer=True)
    th = _num(title_h, "title_h", lo=0, integer=True)
    cw = max(w for _, w in shp)
    ch = max(h for h, _ in shp)
    n = len(shp)
    nrows = (n + ncols - 1) // ncols
    W = 2 * pad + ncols * cw + (ncols - 1) * pad
    H = th + 2 * pad + nrows * (ch + cap) + (nrows - 1) * pad
    cells, panels, caps, letters = [], [], [], []
    for i, (h, w) in enumerate(shp):
        r, c = divmod(i, ncols)
        x0 = pad + c * (cw + pad)
        y0 = th + pad + r * (ch + cap + pad)
        cells.append((x0, y0, cw, ch))
        panels.append((x0 + (cw - w) // 2, y0 + (ch - h) // 2, w, h))
        caps.append((x0, y0 + ch, cw, cap))
        letters.append(_panel_letter(i, letter_style))
    return {"size": (H, W), "cells": cells, "panels": panels, "captions": caps,
            "letters": letters, "ncols": ncols, "nrows": nrows}


def annotate_figure_grid(panels, captions=None, ncols=2, pad=10, caption_h=32, letters=True,
                         letter_style="paren", title=None, font_size=14, min_font_size=9,
                         background=1.0, border=1, border_color="neutral",
                         text_color=None, scheme="okabe_ito", font_path=None):
    """画像(image2d)を返す: 画像 + 見出しを一枚の図に組む(余白一定・パネル文字つき)。

    見出しは ``"(a) caption"``(``letters=True``)。白地(``background=1.0``)が既定
    なので文字は自動で暗色になる(:func:`text_box` のコントラスト規則)。
    幾何は :func:`annotate_figure_grid_layout`(``title`` があるときの ``title_h``
    は :func:`measure_text` から同じ式で決まる)。

    Raises
    ------
    ValueError
        panels が空、captions の数不一致、見出しが帯に収まらない、26 枚超。
    """
    ps = [_prep(p) for p in panels]
    if not ps:
        raise ValueError("panels is empty")
    if captions is not None:
        captions = [str(s) for s in captions]
        if len(captions) != len(ps):
            raise ValueError(f"captions has {len(captions)} entries for {len(ps)} panels")
    use_letters = _flag(letters, "letters")
    min_font_size = min(int(min_font_size), int(font_size))
    lay = annotate_figure_grid_layout([p.shape[:2] for p in ps], ncols=ncols, pad=pad,
                                      caption_h=caption_h, letter_style=letter_style)
    labels = None
    if use_letters or captions is not None:
        labels = []
        for i in range(len(ps)):
            parts = []
            if use_letters:
                parts.append(lay["letters"][i])
            if captions is not None and captions[i]:
                parts.append(captions[i])
            labels.append(" ".join(parts))
    return panel_grid(ps, labels=labels, ncols=lay["ncols"], pad=pad, label_h=caption_h,
                      background=background, title=title, font_size=font_size,
                      min_font_size=min_font_size, font_path=font_path,
                      text_color=text_color, border=border, border_color=border_color,
                      scheme=scheme)
