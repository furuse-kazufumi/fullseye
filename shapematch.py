"""形状ベースマッチング(HALCON "Matching" chapter の genuine core, numpy).

Steger 流の勾配方向マッチング: モデル=テンプレートのエッジ点の正規化勾配ベクトル、
スコア=対応位置での勾配方向の一致(内積平均)。輝度変化に頑健。
コントラスト反転を許すかは ``metric``(HALCON と同名)で選ぶ —— 既定の
``"use_polarity"`` は許さない。**点ごとに絶対値を取る "ignore_local_polarity" を
既定にしていた頃は、向きが乱数でも E[|cos|] = 2/pi = 0.637 の下駄が残り、
雑音の強い画像で min_score が何も棄却できなかった**(実測、docs/HIGHSPEED_VISION.md)。
handle でなく軽量 dict。画像/テンプレートは [0,1] の 2D float64。
"""
from __future__ import annotations

import numpy as np
from arrayform import float_array_unmasked
from lazy_scipy import ndimage

_SHAPE_METRICS = (
    "use_polarity",
    "ignore_global_polarity",
    "ignore_local_polarity",
)


def _check_metric(metric, op):
    """HALCON 互換の metric 名を検査する / Validate the HALCON-compatible metric name."""
    if metric not in _SHAPE_METRICS:
        raise ValueError(
            "%s: metric must be one of %s, got %r"
            % (op, _SHAPE_METRICS, metric)
        )
    return metric


def _check_max_matches(value, op):
    """正のマッチ数上限を検査し、従来の ``int()`` 変換を維持する。

    Validate a positive match limit while preserving the historical ``int()`` conversion.

    Positive fractional values are truncated as they were before 1.2.4; zero,
    negative values, and values that cannot be converted to ``int`` fail closed.
    """
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(
            "%s: max_matches must be a positive integer; HALCON NumMatches=0 "
            "(all matches) is not supported — pass a large number instead" % op
        ) from None
    if n < 1:
        raise ValueError(
            "%s: max_matches must be a positive integer; HALCON NumMatches=0 "
            "(all matches) is not supported — pass a large number instead, got %r"
            % (op, value)
        )
    return n


def _grad_field(img):
    gx = ndimage.sobel(img, axis=1)
    gy = ndimage.sobel(img, axis=0)
    mag = np.hypot(gx, gy)
    return gx, gy, mag


def _normalise_gradients(gy, gx, mag):
    """勾配を画素ごとに正規化する(``mag`` は MinContrast 用に別途保持)。"""
    den = mag + 1e-9
    return gy / den, gx / den


def _pyramid_grad_field(img):
    """ピラミッド用勾配。生の2配列を正規化済み配列で置き換えて保持する。"""
    gx, gy, mag = _grad_field(img)
    ngy, ngx = _normalise_gradients(gy, gx, mag)
    return ngx, ngy, mag, True


def _field_parts(field):
    return (*field[:3], bool(field[3]) if len(field) > 3 else False)


def create_shape_model(template, min_grad: float = 0.1,
                       metric: str = "use_polarity") -> dict:
    """テンプレートのエッジ点(|grad|>min_grad)の正規化勾配ベクトルをモデル化(create_shape_model)。

    ``metric`` は HALCON の同名パラメータ:

    - ``"use_polarity"``(既定、HALCON も既定) —— 勾配の **符号つき** cos を平均。
      向きが揃っていないと点が加点されないので、明暗が反転した物体は一致しない。
    - ``"ignore_global_polarity"`` —— 符号つきで足してから絶対値。物体全体の
      明暗が反転していても一致する(部分ごとの反転は許さない)。
    - ``"ignore_local_polarity"`` —— 点ごとに絶対値。**最も緩く、偽陽性が出やすい**
      (HALCON の説明も同じ警告をしている)。

    Raises:
        ValueError: ``metric`` が上の 3 名のいずれでもない。
    """
    metric = _check_metric(metric, "create_shape_model")
    t = np.asarray(template, dtype=np.float64)
    gx, gy, mag = _grad_field(t)
    thr = min_grad * (mag.max() + 1e-9)
    ys, xs = np.nonzero(mag > thr)
    if len(ys) == 0:
        ys, xs = np.array([t.shape[0] // 2]), np.array([t.shape[1] // 2])
    n = np.hypot(gx[ys, xs], gy[ys, xs]) + 1e-9
    return {"shape": t.shape, "pts": np.column_stack([ys, xs]),
            "grad": np.column_stack([gy[ys, xs] / n, gx[ys, xs] / n]),
            # 各階層でモデルを作り直すためにテンプレートを保持する。
            # **ピラミッドを作るのは画像であってモデルではない**(一次資料で確認、
            # docs/HIGHSPEED_VISION.md「ピラミッドの正体」)ので、粗い階層のモデルは
            # 縮小したテンプレートから抽出し直す。モデル点を間引くのとは別物。
            "template": t.copy(), "min_grad": float(min_grad),
            # **MinContrast**(HALCON の同名パラメータ)。これが無いと、勾配が
            # 雑音しかない場所でも m で割った時点で単位ベクトルに化けるので、
            # |cos| の平均が 2/pi = 0.637 に張り付く。実測でも純雑音の画像で
            # 最良スコアが 0.73-0.75 出ており、**既定の min_score=0.5 では
            # 何も棄却できなかった**。閾値未満の点は 0 点として数える。
            "min_contrast": float(thr), "metric": metric}


def create_generic_shape_model(template, min_grad: float = 0.1,
                               metric: str = "use_polarity") -> dict:
    """汎用形状モデル(create_generic_shape_model、create_shape_model と同核)。"""
    return create_shape_model(template, min_grad, metric)


def create_aniso_shape_model(template, min_grad: float = 0.1,
                             metric: str = "use_polarity") -> dict:
    """異方性スケール形状モデル(create_aniso_shape_model、モデル自体は同一、find で異方 scale 探索)。"""
    m = create_shape_model(template, min_grad, metric)
    m["aniso"] = True
    return m


def _model_points(model):
    """保存した格子点を整数配列に戻す / Restore integer pixel indices from a saved model."""
    pts = model["pts"]
    if isinstance(pts, np.ndarray):
        return pts
    pts = np.asarray(pts)
    if (pts.ndim != 2 or pts.shape[1] != 2 or len(pts) == 0 or pts.dtype.kind not in "iu"
            or (pts.dtype.kind == "u" and np.any(pts > np.iinfo(np.intp).max))):
        raise ValueError("shape model: pts must be a non-empty (N, 2) array of integer pixel indices")
    return pts.astype(np.intp, copy=False)


def _shape_model_arrays(model):
    """探索前に保存表を配列へ戻す / Restore a saved model once before using the search kernels."""
    pts, grad, t = model["pts"], model["grad"], model.get("template")
    if isinstance(pts, np.ndarray) and isinstance(grad, np.ndarray) and (t is None or isinstance(t, np.ndarray)):
        return model
    pts = _model_points(model)
    grad = float_array_unmasked(grad, "shape model grad")
    if grad.shape != pts.shape:
        raise ValueError("shape model: grad must have the same (N, 2) shape as pts")
    shape = tuple(model["shape"])
    if len(shape) != 2 or any(not isinstance(n, (int, np.integer)) or n < 0 for n in shape):
        raise ValueError("shape model: shape must contain two non-negative integer dimensions")
    restored = {**model, "pts": pts, "grad": grad, "shape": shape}
    if t is not None:
        t = float_array_unmasked(t, "shape model template")
        if t.ndim != 2 or t.size == 0:
            raise ValueError("shape model: template must be a non-empty 2-D array")
        restored["template"] = t
    return restored


def _score_at(model, gy_img, gx_img, mag_img, r0, c0, normalised=False):
    pts = model["pts"]
    ys = pts[:, 0] - model["shape"][0] // 2 + r0
    xs = pts[:, 1] - model["shape"][1] // 2 + c0
    H, W = mag_img.shape
    ok = (ys >= 0) & (ys < H) & (xs >= 0) & (xs < W)
    if ok.sum() < 3:
        return 0.0
    ys, xs = ys[ok], xs[ok]
    m = mag_img[ys, xs]
    if normalised:
        ig = np.column_stack([gy_img[ys, xs], gx_img[ys, xs]])
    else:
        md = m + 1e-9
        ig = np.column_stack([gy_img[ys, xs] / md, gx_img[ys, xs] / md])
    dots = (ig * model["grad"][ok]).sum(1)               # 符号つき方向一致
    mc = float(model.get("min_contrast", 0.0))
    if mc > 0.0:
        dots = np.where(m >= mc, dots, 0.0)              # 低コントラスト点は 0 点
    # **画像外へ出た点も 0 点**として全点数で割る。見えている点だけの平均だと、
    # 端で model が半分はみ出た位置が数点の平均で高得点になった(実測)。
    n = len(pts)
    metric = _check_metric(model.get("metric", "use_polarity"), "shape model scoring")
    if metric == "ignore_local_polarity":
        # 点ごとに絶対値を取る。**これが雑音の下駄の正体**。向きが乱数でも
        # E[|cos|] = 2/pi = 0.637 が残るので、雑音の強い画像では min_score が
        # 何も棄却できない(実測: 雑音 sd 0.15 で 0.57、sd 0.30 で 0.65)。
        return float(np.abs(dots).sum() / n)
    if metric == "ignore_global_polarity":
        # 符号つきで足してから絶対値。乱数なら和は 0 のまわりに散るだけなので
        # 下駄は履かない(標準偏差 1/sqrt(n) 相当)。
        return float(abs(dots.sum()) / n)
    # use_polarity(既定)。負は一致していないので 0 で止める。
    return float(max(0.0, dots.sum() / n))


def pyr_down(a):
    """平滑化してから 1/2 に間引く。**平滑化を省くと細い構造が丸ごと消える**
    (実測: 1 px の線で上位残存 0.33。docs/HIGHSPEED_VISION.md)。"""
    return ndimage.gaussian_filter(np.asarray(a, dtype=np.float64), 1.0)[::2, ::2]


def build_model_pyramid(model, num_levels=None, min_pts: int = 12) -> list:
    """階層ごとにテンプレートを縮小し、**その階層でモデルを作り直す**。

    num_levels=None なら自動で決める。打ち切りの基準は **粗い階層で残るモデル点数**。
    実測では「細さ」そのものではなくこの点数が効いていた
    (1 px の細線でもテンプレートが長ければ点は十分残る。
     壊れたのは点数が 9 まで落ちた小さいモデルのほうだった)。
    """
    model = _shape_model_arrays(model)
    t = model.get("template")
    if t is None:
        return [model]
    # **防御**: dict(model) で複製して pts/shape だけ差し替える呼び出しが在る
    # (find_scaled_shape_model 等)。その場合 template は元のままで shape と
    # 食い違うので、作り直すと誤った結果になる。食い違いを見たら平坦探索へ落とす。
    if tuple(t.shape) != tuple(model["shape"]):
        return [model]
    mg = model.get("min_grad", 0.1)
    mt = model.get("metric", "use_polarity")
    out = [model]
    cur = t
    while num_levels is None or len(out) < num_levels:
        nxt = pyr_down(cur)
        if min(nxt.shape) < 6:
            break
        m = create_shape_model(nxt, mg, mt)
        if len(m["pts"]) < min_pts:
            break
        out.append(m)
        cur = nxt
        if len(out) >= 6:
            break
    return out


def image_pyramid(image, n_levels: int) -> list:
    """画像を n_levels 段に縮小して返す(先頭が原寸)。

    **scale を何通り試しても画像階層は 1 回作れば足りる。**
    find_aniso_shape_model は scale を 9 通り見るので、毎回作り直すと
    探索本体より縮小のほうが高くつく。
    """
    pyr = [np.asarray(image, dtype=np.float64)]
    for _ in range(max(0, int(n_levels) - 1)):
        pyr.append(pyr_down(pyr[-1]))
    return pyr


def _scan_flat(model, field, step: int):
    """1 階層を全走査して最良の (score, row, col) を返す。"""
    gx, gy, mag, normalised = _field_parts(field)
    H, W = mag.shape
    h, w = model["shape"]
    best = (-1.0, -1, -1)
    for r0 in range(h // 2, H - h // 2, step):
        for c0 in range(w // 2, W - w // 2, step):
            s = _score_at(model, gy, gx, mag, r0, c0, normalised=normalised)
            if s > best[0]:
                best = (s, r0, c0)
    return best


def _coarse_candidates(model, field, rows, cols):
    """粗探索を行優先で採点する。 / Score the coarse grid in raster order."""
    gx, gy, mag, normalised = _field_parts(field)
    pts, grad = model["pts"], model["grad"]
    top, left = rows.start, cols.start
    height, width = mag.shape
    count = len(rows) * len(cols)
    if (count < 32 or pts.ndim != 2 or pts.shape[1] != 2 or pts.dtype.kind != "i"
            or len(pts) < 3 or grad.dtype != np.float64 or grad.shape != pts.shape
            or pts[:, 0].min() < 0 or pts[:, 1].min() < 0
            or pts[:, 0].max() >= height - len(rows) + 1
            or pts[:, 1].max() >= width - len(cols) + 1
            or not np.isfinite(grad).all() or not np.isfinite(mag).all()):
        return [(_score_at(model, gy, gx, mag, r, c, normalised=normalised), r, c)
                for r in rows for c in cols]

    contrast = float(model.get("min_contrast", 0.0))
    metric = _check_metric(model.get("metric", "use_polarity"), "shape model scoring")
    batch = max(1, min(65536, mag.size) // len(pts))
    candidates = []
    for start in range(0, count, batch):
        indices = np.arange(start, min(count, start + batch))
        r, c = np.divmod(indices, len(cols))
        yy = r[:, None] + pts[:, 0]
        xx = c[:, None] + pts[:, 1]
        gy_values, gx_values = gy[yy, xx], gx[yy, xx]
        if not normalised or contrast > 0.0:
            strengths = mag[yy, xx]
        if not normalised:
            scale = strengths + 1e-9
            gy_values /= scale
            gx_values /= scale
        dots = gy_values * grad[:, 0] + gx_values * grad[:, 1]
        if contrast > 0.0:
            dots = np.where(strengths >= contrast, dots, 0.0)
        # 点順と加算順を保つ。 / Keep the point and summation order of the scalar scorer.
        if metric == "ignore_local_polarity":
            np.abs(dots, out=dots)
        scores = dots.sum(axis=1) / len(pts)
        if metric == "ignore_global_polarity":
            np.abs(scores, out=scores)
        elif metric == "use_polarity":
            scores = np.where(scores > 0.0, scores, 0.0)
        candidates.extend(zip(scores.tolist(), (r + top).tolist(), (c + left).tolist()))
    return candidates


def _search_with_pyramid(models, pyr, fields, n_cand: int = 12, _trace=None):
    """モデル階層と画像階層を突き合わせ、最良の (score, row, col) を返す。

    models[i] は pyr[i] と同じ解像度。最粗階層を全走査して候補を n_cand 個残し、
    階層を下りながら近傍 5x5 だけ精密化する。**画像階層は呼び出し側の持ち物**
    なので、scale を変えて何度呼んでも縮小はやり直さない。
    """
    top = len(models) - 1
    mh, mw = models[top]["shape"]
    Ht, Wt = pyr[top].shape
    rows = range(mh // 2, max(mh // 2 + 1, Ht - mh // 2))
    cols = range(mw // 2, max(mw // 2 + 1, Wt - mw // 2))
    cand = _coarse_candidates(models[top], fields[top], rows, cols)
    if not cand:
        return None
    cand.sort(key=lambda z: -z[0])
    cand = cand[:n_cand]
    if _trace is not None:
        _trace.append(list(cand))

    for L in range(top - 1, -1, -1):
        gxL, gyL, magL, normL = _field_parts(fields[L])
        HL, WL = pyr[L].shape
        mhL, mwL = models[L]["shape"]
        nxt = []
        scores = {}
        for _, r0, c0 in cand:
            for dr in (-2, -1, 0, 1, 2):
                for dc in (-2, -1, 0, 1, 2):
                    r, c = r0 * 2 + dr, c0 * 2 + dc
                    if not (mhL // 2 <= r < HL - mhL // 2
                            and mwL // 2 <= c < WL - mwL // 2):
                        continue
                    key = (r, c)
                    if key not in scores:
                        scores[key] = _score_at(models[L], gyL, gxL, magL, r, c,
                                                normalised=normL)
                    nxt.append((scores[key], r, c))
        if not nxt:
            return None
        nxt.sort(key=lambda z: -z[0])
        cand = nxt[:n_cand]
        if _trace is not None:
            _trace.append(list(cand))
    return cand[0]


def _reported_position(model, row, col):
    """探索中心を教示点へ移す / Translate a search center to the taught point."""
    origin = model.get("origin")
    if origin is None or row < 0:
        return row, col
    h, w = model["shape"]
    r, c = float(row + (origin[0] - h // 2)), float(col + (origin[1] - w // 2))
    return (int(r) if r.is_integer() else r, int(c) if c.is_integer() else c)


def find_shape_model(model, image, min_score: float = 0.5, step: int = 2,
                     num_levels="auto", n_cand: int = 12, angles=None,
                     device: str = "cpu") -> dict:
    """モデルを画像中で探索し最良一致(行/列/角度/スコア)を返す(find_shape_model)。

    ``num_levels="auto"`` で **粗密探索(ピラミッドサーチ)** を使う。
    ``num_levels=0`` で従来どおりの平坦な全走査。

    ``angles`` に角度の並び(度、例 ``range(-30, 31, 10)``)を渡すと **回転も探索**する。
    HALCON の find_shape_model は Angle を返すが、この一族は角度 0 固定だった。回転は
    テンプレートを回してモデルを作り直す(点も勾配も一緒に回る)ことで各角度もピラミッドに
    乗る。``angles=None``(既定)は従来どおり角度 0 のみ(後方互換)。

    ★★ 返り値 ``angle`` の符号の向き(2026-09-02 に明文化・実装は不変)★★
        単位は **度**。意味は「**テンプレートをこれだけ回すと画像中の出現に重なる**」
        —— すなわち ``scipy.ndimage.rotate(template, angle)`` に渡す角度そのもの
        (実測: ``scene = ndimage.rotate(T, x)`` を探索させると返り値は x に一致、
        x = -30/-15/0/+15/+30 の 5 点で score 1.000)。

        画素座標での正確な向き: 中心からの変位 (dr, dc) は正の角 θ で

            dr' = dr·cosθ - dc·sinθ ,   dc' = dr·sinθ + dc·cosθ

        に写る(実測: 中心の真上 (dr,dc)=(-40,0) が θ=+30° で (-34.67,-20.06)、
        閉形式は (-34.641,-20.000))。row が下向き・col が右向きの画面座標では
        これは **反時計回り**。したがって「上が 0°・時計回りが正」の作図規約で
        そのまま描くと **鏡像になる**。時計回り規約に直すには符号を反転すること。

    Returns a score in ``[0, 1]``; when no position can be searched, the score is
    ``0.0`` while ``row``/``col`` remain ``-1`` and ``found`` is ``False``.
    When the requested rotations leave no searchable placement, ``note`` explains
    the miss. / 指定の回転角で探索できる位置がなければ ``note`` に理由を返す。
    教示点があれば変換後の位置を返す。 / With an explicit origin, row and column give
    the transformed reference point (possibly fractional); otherwise they give the search center.
    保存したモデルも可。 / Accepts model tables restored by ``load_json``.

    既定の原点の規約(教示点があればその位置)。 / With the default model origin:
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    回転時は回転後の寸法を使う。 / For rotated templates use the rotated canvas dimensions.
    """
    model = _shape_model_arrays(model)
    img = np.asarray(image, dtype=np.float64)

    # 角度探索: テンプレートを各角度に回して掃引(scale と同じ機構)。
    if angles is not None and model.get("template") is not None:
        combos = [(float(a), 1.0, 1.0) for a in angles]
        b = _search_transforms(model, img, combos, min_score, step, n_cand,
                               device=device)
        if b is None:
            miss = {"row": -1, "col": -1, "column": -1, "angle": 0.0,
                    "score": 0.0, "found": False, "levels": 1}
            if combos:
                miss["note"] = "No rotated template has a searchable placement inside the image."
            return miss
        score, r, c, ang, _sr, _sc, lv = b
        return {"row": r, "col": c, "column": c,
                "angle": float(ang), "score": float(score),
                "found": score >= min_score, "levels": lv}

    if num_levels == 0 or model.get("template") is None:
        sc, r, c = _scan_flat(model, _grad_field(img), step)
        searched = r >= 0
        if not searched:
            sc = 0.0
        r, c = _reported_position(model, r, c)
        return {"row": r, "col": c, "column": c, "angle": 0.0,
                "score": sc, "found": searched and sc >= min_score, "levels": 1}

    nl = None if num_levels == "auto" else int(num_levels)
    models = build_model_pyramid(model, nl)
    if len(models) == 1:
        return find_shape_model(model, image, min_score, step, num_levels=0)

    pyr = image_pyramid(img, len(models))
    fields = [_pyramid_grad_field(a) for a in pyr]
    hit = _search_with_pyramid(models, pyr, fields, n_cand)
    if hit is None:
        return find_shape_model(model, image, min_score, step, num_levels=0)

    sc, r, c = hit
    r, c = _reported_position(model, int(r), int(c))
    # "col" と "column" の両方を返す。この家族は片方しか返しておらず、
    # find_local_deformable_model が rigid.get("column") を読んで **常に None**
    # を得ていた(実測で発覚)。HALCON の名前は Column なので両方載せる。
    return {"row": r, "col": c, "column": c, "angle": 0.0,
            "score": float(sc), "found": sc >= min_score, "levels": len(models)}


def zoom_model(model, scale_row: float, scale_col: float = None):
    """**テンプレートを拡大縮小してから、その解像度でモデルを作り直す**。

    以前この一族は ``model["pts"] * s`` と点の座標だけ伸縮した dict を組んでいた。
    それだと 3 つが同時に起きる:

    1. ``template`` を持たないのでピラミッドに乗れず、必ず平坦な全走査へ落ちる
    2. 勾配方向が元の解像度のまま。**異方 scale では法線の向きは実際に変わる**
       (座標を A で写すと法線は A^-T で写る)のに、変わらないままだった
    3. 縮めても点数が減らないので、小さい scale でも速くならない

    テンプレート側を zoom すれば HALCON の作り方(scale ごとにモデルを作る)と
    一致し、3 つとも消える。縮めすぎて意味を失う scale では None を返す。
    """
    if scale_col is None:
        scale_col = scale_row
    model = _shape_model_arrays(model)
    sr, sc = float(scale_row), float(scale_col)
    t = model.get("template")
    if t is None:
        # template を持たないモデル。従来どおり点だけ伸縮する(ピラミッドには乗らない)。
        pts = model["pts"] * np.array([sr, sc])
        out = {"shape": (int(model["shape"][0] * sr), int(model["shape"][1] * sc)),
               "pts": pts.astype(int), "grad": model["grad"],
               "min_contrast": model.get("min_contrast", 0.0),
               "metric": model.get("metric", "use_polarity")}
        if "origin" in model:
            r, c = model["origin"]
            out["origin"] = (r * sr, c * sc)
    elif abs(sr - 1.0) < 1e-9 and abs(sc - 1.0) < 1e-9:
        out = dict(model)
    else:
        z = ndimage.zoom(np.asarray(t, dtype=np.float64), (sr, sc), order=1)
        if min(z.shape) < 6:
            return None                      # 縮めすぎ。この scale は捨てる
        out = create_shape_model(z, model.get("min_grad", 0.1),
                                 model.get("metric", "use_polarity"))
        if "origin" in model:
            # zoom の既定は端の画素中心を対応させる / Default zoom maps the endpoint pixel centers.
            before, after = np.asarray(model["shape"]) - 1, np.asarray(z.shape) - 1
            ratio = np.divide(after, before, out=np.ones(2), where=before != 0)
            out["origin"] = tuple(0.5 * after + (model["origin"] - 0.5 * before) * ratio)
    out["scale_row"], out["scale_col"] = sr, sc
    return out


def create_scaled_shape_model(template, min_grad: float = 0.1,
                              metric: str = "use_polarity") -> dict:
    """等方スケール形状モデル(create_scaled_shape_model)。"""
    m = create_shape_model(template, min_grad, metric)
    m["scaled"] = True
    return m


def rotate_model(model, angle_deg: float):
    """**テンプレートを回してから、その向きでモデルを作り直す**(create_shape_model)。

    zoom_model と同じ思想。回転で変わるのは点の座標だけではない —— **エッジの
    法線(勾配)も一緒に回る**。点だけ回して元の勾配を流用すると 45 度で
    score 0.688、テンプレを回して作り直すと 0.961(実測)。回転行列 R は直交だから
    R^-T = R で、法線も点と同じ R で回る(異方 scale の A^-T が R では A に一致する)。

    ``ndimage.rotate(reshape=False)`` で外形サイズは保つ。角度 0 は素通し。
    """
    model = _shape_model_arrays(model)
    a = float(angle_deg)
    t = model.get("template")
    if t is None or abs(a) < 1e-9:
        out = dict(model)
        out["angle"] = a
        return out
    tr = ndimage.rotate(np.asarray(t, dtype=np.float64), a, reshape=False)
    out = create_shape_model(tr, model.get("min_grad", 0.1),
                             model.get("metric", "use_polarity"))
    if "origin" in model:
        from scipy.special import cosdg, sindg

        mr, mc = (np.asarray(t.shape) - 1) * 0.5
        dr, dc = np.asarray(model["origin"]) - [mr, mc]
        co, si = cosdg(a), sindg(a)
        out["origin"] = (mr + co * dr - si * dc, mc + si * dr + co * dc)
    out["angle"] = a
    return out


def transform_model(model, angle: float = 0.0, scale_row: float = 1.0,
                    scale_col: float = 1.0):
    """回転 + スケールをまとめてテンプレートに施し、モデルを作り直す。

    順序は **回転 -> スケール**。テンプレートを一度だけ変換して作り直すので、
    点も勾配も正しく一緒に動く(zoom_model / rotate_model と同核)。
    縮めすぎた場合は None。
    """
    m = rotate_model(model, angle)
    if abs(scale_row - 1.0) > 1e-9 or abs(scale_col - 1.0) > 1e-9:
        m = zoom_model(m, scale_row, scale_col)
        if m is None:
            return None
        m["angle"] = float(angle)
    return m


def _transform_pyramids(model, combos):
    """(angle, sr, sc) ごとに **変換したテンプレートからモデル階層を作る**。

    返り値は [((angle, sr, sc), [models...]), ...]。潰れた変換は落とす。
    """
    per = []
    for (ang, sr, sc) in combos:
        tm = transform_model(model, ang, sr, sc)
        if tm is None:
            continue
        per.append(((ang, sr, sc), build_model_pyramid(tm)))
    return per


def _search_transforms_gpu(model, image, combos, device):
    """GPU で使えるなら (score, row, col, angle, sr, sc, 1) を返す。無理なら None。

    無理な条件(→ CPU にフォールバック): device が cuda でない / torch/GPU 不在 /
    テンプレート無し(点だけのモデルは変換を作り直せない) / metric が
    ``ignore_local_polarity``(点ごと abs は conv で表現できない)。
    """
    _check_metric(model.get("metric", "use_polarity"), "shape model search")
    if device != "cuda":
        return None
    try:
        import shapematch_gpu as _g
    except Exception:
        return None
    if not _g.gpu_available():
        return None
    if model.get("template") is None:
        return None
    if model.get("metric", "use_polarity") == "ignore_local_polarity":
        return None
    transformed = {}
    build = transform_model
    if "origin" in model:
        def build(model, angle, sr, sc):
            result = transform_model(model, angle, sr, sc)
            transformed[angle, sr, sc] = result
            return result

    b = _g.search_transforms(model, image, combos, build_transform=build, device="cuda")
    if b is None:
        return None
    score, r, c, ang, sr, sc = b
    if transformed:
        r, c = _reported_position(transformed[ang, sr, sc], r, c)
    return (score, r, c, ang, sr, sc, 1)   # GPU は全解像度なので levels=1


def _search_transforms(model, image, combos, min_score=0.5, step=2, n_cand=12,
                       device="cpu"):
    """(angle, sr, sc) を掃引して最良の (score, row, col, angle, sr, sc, levels)。

    **画像階層は必要な深さぶん 1 回だけ作り、全変換で使い回す。**
    変換ごとに縮小し直すと、探索より縮小のほうが高くつく(実測、scale で 3 割)。

    ``device="cuda"`` なら全変換を conv2d のバッチとして GPU で同時評価する
    (実測 34-88x、位置は CPU と一致)。GPU が使えない条件では静かに CPU へ戻る。
    """
    model = _shape_model_arrays(model)
    gpu = _search_transforms_gpu(model, image, combos, device)
    if gpu is not None:
        return gpu
    img = np.asarray(image, dtype=np.float64)
    per = _transform_pyramids(model, combos)
    if not per:
        return None
    depth = max(len(m) for _, m in per)
    pyr = image_pyramid(img, depth)
    fields = [_pyramid_grad_field(a) for a in pyr]
    best = None
    for (ang, sr, sc), models in per:
        if len(models) == 1:
            hit = _scan_flat(models[0], fields[0], step)
        else:
            hit = _search_with_pyramid(models, pyr, fields, n_cand)
        if hit is None or hit[1] < 0:
            continue
        if best is None or hit[0] > best[0]:
            best = (hit[0], hit[1], hit[2], ang, sr, sc, len(models))
            best_model = models[0]
    if best is not None:
        score, r, c, ang, sr, sc, levels = best
        r, c = _reported_position(best_model, int(r), int(c))
        best = (score, r, c, ang, sr, sc, levels)
    return best


def _search_scales(model, image, combos, min_score=0.5, step=2, n_cand=12,
                   device="cpu"):
    """scale のみ掃引(後方互換)。内部は _search_transforms(angle=0)。

    返り値は従来どおり (score, row, col, scale_row, scale_col, levels)。
    """
    b = _search_transforms(model, image, [(0.0, sr, sc) for sr, sc in combos],
                           min_score, step, n_cand, device=device)
    if b is None:
        return None
    score, r, c, _ang, sr, sc, lv = b
    return (score, r, c, sr, sc, lv)


def find_scaled_shape_model(model, image, scales=(0.8, 1.0, 1.25),
                            min_score: float = 0.5, step: int = 2,
                            n_cand: int = 12, device: str = "cpu") -> dict:
    """スケールを変えながら最良一致を探索(find_scaled_shape_model)。

    scale ごとに **テンプレートを zoom してモデルを作り直す** ので、各 scale も
    ピラミッドサーチに乗る(以前は点だけ伸縮していたため必ず平坦走査だった)。
    ``device="cuda"`` で全 scale を GPU の conv2d バッチとして同時評価。

    拡大縮小後のテンプレート寸法を使う。 / Use the resized template dimensions and the default model origin.
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    """
    b = _search_scales(model, image, [(s, s) for s in scales], min_score, step,
                       n_cand, device=device)
    if b is None:
        return {"row": -1, "col": -1, "column": -1, "score": 0.0,
                "found": False, "scale": 1.0, "levels": 1}
    score, r, c, sr, _sc, lv = b
    return {"row": r, "col": c, "column": c, "score": float(score),
            "found": score >= min_score, "scale": sr, "levels": lv}


# ── 多インスタンス検出 / XLD 由来モデル / パラメータ決定・アクセサ ────────────── #
def _nms_from_map(score_map, min_score, max_matches, min_distance, _stats=None):
    """スコア地図から非最大抑制で上位を拾う。返り値は [(score, r, c), ...]。

    256x256 以上かつ複数検出では 64x64 タイルの最大値を管理し、抑制が触れた
    タイルだけを再走査する。同点は全画像の行優先順に解決する。
    """
    H, W = score_map.shape
    sm = score_map.copy()
    import native_kernels
    if _stats is None and sm.size and max_matches > 1:           # one match is one look at the map: numpy is as fast
        most = min(int(max_matches), sm.size)
        done = native_kernels.try_lists("best_matches", [sm], (W, min_score, min_distance), 1 + 3 * most)
        if done is not None:
            return [(float(s), int(r), int(c)) for s, r, c in done[1:1 + 3 * int(done[0])].reshape(-1, 3)]
    out = []
    use_tiles = sm.size >= 256 * 256 and int(max_matches) > 1
    reads = 0
    tile = 64
    if use_tiles:
        ntr = (H + tile - 1) // tile
        ntc = (W + tile - 1) // tile
        values = np.empty((ntr, ntc))
        positions = np.empty((ntr, ntc), dtype=np.int64)

        def update_tile(tr, tc):
            nonlocal reads
            r0, c0 = tr * tile, tc * tile
            block = sm[r0:min(H, r0 + tile), c0:min(W, c0 + tile)]
            local = int(np.argmax(block))
            lr, lc = np.unravel_index(local, block.shape)
            values[tr, tc] = block[lr, lc]
            positions[tr, tc] = (r0 + lr) * W + c0 + lc
            reads += block.size

        for tr in range(ntr):
            for tc in range(ntc):
                update_tile(tr, tc)
    for _ in range(int(max_matches)):
        if use_tiles:
            flat_values = values.ravel()
            if np.isnan(flat_values).any():
                eligible = np.flatnonzero(np.isnan(flat_values))
            else:
                eligible = np.flatnonzero(flat_values == flat_values.max())
            chosen = eligible[np.argmin(positions.ravel()[eligible])]
            idx = np.unravel_index(int(positions.ravel()[chosen]), sm.shape)
        else:
            idx = np.unravel_index(np.argmax(sm), sm.shape)
            reads += sm.size
        s = float(sm[idx])
        # -1 は未走査/NMS 済みの番兵で実スコアではない。負の min_score でも
        # sentinel を成功として返さない。Real scores follow the documented [0, 1] range.
        if s < max(float(min_score), 0.0):
            break
        out.append((s, int(idx[0]), int(idx[1])))
        r0 = max(0, idx[0] - min_distance); r1 = min(H, idx[0] + min_distance + 1)
        c0 = max(0, idx[1] - min_distance); c1 = min(W, idx[1] + min_distance + 1)
        sm[r0:r1, c0:c1] = -1.0
        if use_tiles:
            for tr in range(r0 // tile, (r1 - 1) // tile + 1):
                for tc in range(c0 // tile, (c1 - 1) // tile + 1):
                    update_tile(tr, tc)
    if _stats is not None:
        _stats.update(pixel_reads=reads,
                      strategy="tiles" if use_tiles else "full")
    return out


def _scan_level(model, field, step=1):
    """1 階層を全走査してスコア地図を返す(中心規約)。"""
    gx, gy, mag, normalised = _field_parts(field)
    H, W = mag.shape
    mh, mw = model["shape"]
    score_map = np.full((H, W), -1.0)
    # **_score_at は (r0,c0) を中心として解釈する。** ここは以前 range(0, H-mh)
    # と左上規約で走査していたため 2 つ壊れていた(実測):
    #   (a) 右下の帯 [H-mh, H-mh//2) を一度も見ない -> 端の物体を丸ごと取り逃す
    #   (b) 上/左では model の半分が画像外に出て、見えている数点だけの平均が
    #       0.73 と出る -> min_score 0.5 を平気で超える偽陽性
    # 中心の有効範囲だけを走査すれば、model は常に全部画像内に入り両方消える。
    for r0 in range(mh // 2, H - mh // 2, step):
        for c0 in range(mw // 2, W - mw // 2, step):
            score_map[r0, c0] = _score_at(model, gy, gx, mag, r0, c0,
                                          normalised=normalised)
    return score_map


def _shape_matches(model, hits):
    """一致の座標を公開形式へ / Convert match positions for the public result."""
    if model.get("origin") is None:
        return [{"row": r, "column": c, "col": c, "score": s} for s, r, c in hits]
    matches = []
    for s, r, c in hits:
        r, c = _reported_position(model, r, c)
        matches.append({"row": r, "column": c, "col": c, "score": s})
    return matches


def _find_shape_models_gpu(model, image, min_score, max_matches, min_distance,
                           device):
    """GPU で使えるなら {"matches":..., "num":..., "levels":1} を返す。無理なら None。

    スコアマップ(重い)を GPU の conv2d で 1 発で作り、NMS(安い)は CPU の
    ``_nms_from_map`` を使い回す。ピラミッドの粗密は要らない —— conv が密で速く、
    全解像度のマップをそのまま NMS にかけられる。フォールバック条件は
    _search_transforms_gpu と同じ(cuda/GPU/template/metric)。
    """
    _check_metric(model.get("metric", "use_polarity"), "shape model search")
    if device != "cuda":
        return None
    try:
        import shapematch_gpu as _g
    except Exception:
        return None
    if not _g.gpu_available():
        return None
    if model.get("template") is None:
        return None
    if model.get("metric", "use_polarity") == "ignore_local_polarity":
        return None
    sm = _g.score_maps([model], image, metric=model.get("metric", "use_polarity"),
                       mc=float(model.get("min_contrast", 0.0)),
                       device="cuda")[0]
    # CPU の _scan_level と同じ中心規約: model が全部画像内に入る内部だけを残し、
    # 端の部分被覆(偽陽性)を番兵 -1 で弾く。
    h, w = model["shape"]
    hh, ww = h // 2, w // 2
    guarded = np.full_like(sm, -1.0)
    guarded[hh:sm.shape[0] - hh, ww:sm.shape[1] - ww] = \
        sm[hh:sm.shape[0] - hh, ww:sm.shape[1] - ww]
    hits = _nms_from_map(guarded, min_score, max_matches, min_distance)
    return {"matches": _shape_matches(model, hits), "num": len(hits), "levels": 1}


def find_shape_models(model, image, min_score=0.5, step=2, max_matches=10,
                      min_distance=5, num_levels="auto", n_cand=None,
                      device="cpu"):
    """複数インスタンスを非最大抑制つきで検出(find_shape_models)。

    ``num_levels="auto"`` で **粗密探索**。最粗階層を全走査して NMS で候補を
    拾い、各候補を独立に階層を下りて精密化する。単一インスタンス版と違い
    候補は 1 個に絞らない —— 絞ると 2 個目以降が消えるため。
    ``num_levels=0`` で従来どおりの平坦な全走査。

    ``device="cuda"`` で **スコアマップを GPU の conv2d で作り**、NMS は CPU で
    行う(GPU が使えない条件では静かに CPU の粗密探索へ戻る)。

    ``max_matches`` は ``int()`` 変換後に 1 以上。1.2.2 互換の正の小数は切り捨てて
    受け付ける。HALCON の NumMatches=0(全件)には対応せず、全件が欲しい時は大きな数を渡す。
    教示点があればその位置を返す。 / Explicit origins are reported as in :func:`find_shape_model`.

    既定の原点の規約(教示点があればその位置)。 / With the default model origin:
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    """
    max_matches = _check_max_matches(max_matches, "find_shape_models")
    model = _shape_model_arrays(model)
    gpu = _find_shape_models_gpu(model, image, min_score, max_matches,
                                 min_distance, device)
    if gpu is not None:
        return gpu
    img = np.asarray(image, np.float64)
    use_pyr = num_levels != 0 and model.get("template") is not None
    models = build_model_pyramid(
        model, None if num_levels == "auto" else int(num_levels)) if use_pyr else [model]

    if len(models) == 1:
        sm = _scan_level(model, _grad_field(img), step)
        hits = _nms_from_map(sm, min_score, max_matches, min_distance)
        return {"matches": _shape_matches(model, hits), "num": len(hits), "levels": 1}

    pyr = image_pyramid(img, len(models))
    fields = [_pyramid_grad_field(a) for a in pyr]
    top = len(models) - 1

    # 最粗階層: 全走査 -> NMS。**候補は多めに残す**。粗い階層の順位は当てにせず、
    # 「真の上位が候補集合に残るか」だけを頼りにする(docs/HIGHSPEED_VISION.md
    # の関門の結論。粗い階層の rho は 0.6 前後しかないが上位残存は 1.00)。
    k = int(n_cand) if n_cand else max(4 * int(max_matches), 20)
    md_top = max(1, int(min_distance) >> top)
    # 走査しなかった位置は -1 の番兵。0.0 を下限にして番兵だけ弾く
    # (実スコアは 0 以上なので、これで候補を減らしすぎることはない)。
    coarse = _nms_from_map(_scan_level(models[top], fields[top]), 0.0, k, md_top)

    # 各候補を独立に下ろす。単一版のように上位 n_cand で足切りすると、
    # 2 個目以降のインスタンスがここで消える。
    cand = [(s, r, c) for s, r, c in coarse]
    for L in range(top - 1, -1, -1):
        HL, WL = pyr[L].shape
        mhL, mwL = models[L]["shape"]
        gxL, gyL, magL, normL = _field_parts(fields[L])
        nxt = []
        for _, r0, c0 in cand:
            b = None
            for dr in (-2, -1, 0, 1, 2):
                for dc in (-2, -1, 0, 1, 2):
                    r, c = r0 * 2 + dr, c0 * 2 + dc
                    if not (mhL // 2 <= r < HL - mhL // 2
                            and mwL // 2 <= c < WL - mwL // 2):
                        continue
                    v = _score_at(models[L], gyL, gxL, magL, r, c,
                                  normalised=normL)
                    if b is None or v > b[0]:
                        b = (v, r, c)
            if b is not None:
                nxt.append(b)
        if not nxt:
            return find_shape_models(model, image, min_score, step, max_matches, min_distance,
                                     num_levels=0)
        cand = nxt

    # 原寸での最終 NMS。階層を下りた先で候補どうしが同じ場所へ寄ることがある。
    cand.sort(key=lambda z: -z[0])
    matches, taken = [], []
    for s, r, c in cand:
        if s < min_score:
            break
        if any(abs(r - rr) <= min_distance and abs(c - cc) <= min_distance
               for rr, cc in taken):
            continue
        if len(matches) >= max_matches:
            break
        taken.append((r, c))
        matches.append((float(s), int(r), int(c)))
    return {"matches": _shape_matches(model, matches), "num": len(matches), "levels": len(models)}


def find_ncc_models(model, image, min_score=0.5, max_matches=10, min_distance=5):
    """1 つまたは複数の NCC モデルを 1 枚の画像から探す(find_ncc_models)。

    ``model`` がモデルのリストなら全モデルを探し、各一致に ``model``(リストの添字)を付けて
    スコアの順に並べ、``min_distance`` より近い一致は強い方だけ残す。一致が無いと ``matches`` が
    空で ``num`` が 0 を返す(理由: 見つからないのは正常な結果)。
    空の入力(``model`` のリストが 0 要素)は ValueError。

    ``model`` が 1 つのときは ``min_distance`` を共通検索核へ渡す旧入口のまま。

    既定の原点の規約(教示点があればその位置)。 / With the default model origin:
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    """
    from matching import find_ncc_model
    if isinstance(model, (list, tuple)):
        if len(model) == 0:
            raise ValueError("find_ncc_models: model list is empty — pass at least one model")
        found = []
        for index, single in enumerate(model):
            result = find_ncc_model(single, image, min_score, num_matches=max_matches,
                                    min_distance=min_distance)
            if result["found"]:
                found.extend(dict(m, model=index) for m in result["matches"])
        found.sort(key=lambda m: -float(m["score"]))
        kept = []
        for m in found:
            if all((m["row"] - k["row"]) ** 2 + (m["col"] - k["col"]) ** 2 >= min_distance ** 2
                   for k in kept):
                kept.append(m)
            if len(kept) >= int(max_matches):
                break
        return {"matches": kept, "num": len(kept)}
    result = find_ncc_model(model, image, min_score, num_matches=max_matches,
                            min_distance=min_distance)
    matches = result["matches"] if result["found"] else []
    return {"matches": matches, "num": len(matches)}


def find_scaled_shape_models(model, image, scales=(0.8, 1.0, 1.25), min_score=0.5,
                             max_matches=10, step=2):
    """スケール探索つき複数インスタンス検出(find_scaled_shape_models)。

    ``max_matches`` は ``int()`` 変換後に 1 以上。1.2.2 互換の正の小数は切り捨てて
    受け付ける。HALCON の NumMatches=0(全件)には対応せず、全件が欲しい時は大きな数を渡す。
    見つからない時の ``score`` は ``0.0``。

    拡大縮小後のテンプレート寸法を使う。 / Use the resized template dimensions and the default model origin.
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    """
    max_matches = _check_max_matches(max_matches, "find_scaled_shape_models")
    # **scale は最良スコアで選ぶ。件数では選ばない。**
    # 以前は res["num"] > best["num"] で選んでいたので、合っていない scale が
    # 偽陽性を 1 件多く出しただけで勝ってしまった(実測: 真の scale 1.0 に対し
    # 0.8 が選ばれ、スコアも 0.80 に落ちた)。
    best = {"matches": [], "num": 0, "scale": 1.0, "score": -1.0}
    for s in scales:
        # **テンプレートを zoom してモデルを作り直す**(点だけ伸縮しない)。
        # これで各 scale もピラミッドに乗る。
        scaled = zoom_model(model, s)
        if scaled is None:
            continue
        res = find_shape_models(scaled, image, min_score, step=step,
                                max_matches=max_matches)
        top = max((m["score"] for m in res["matches"]), default=-1.0)
        if top > best["score"]:
            best = {**res, "scale": s, "score": top}
    if best["num"] == 0:
        best["score"] = 0.0
    return best


def _contour_to_template(contour):
    """XLD 輪郭(dict {shape, cs})をエッジ強度テンプレート画像へラスタライズ。"""
    H, W = contour["shape"]
    t = np.zeros((H, W))
    for a in contour["cs"]:
        rr = np.clip(a[:, 0].round().astype(int), 0, H - 1)
        cc = np.clip(a[:, 1].round().astype(int), 0, W - 1)
        t[rr, cc] = 1.0
    from scipy.ndimage import gaussian_filter
    return gaussian_filter(t, 1.0)


def create_shape_model_xld(contour, min_grad=0.1):
    """XLD 輪郭から形状モデルを作る(create_shape_model_xld)。"""
    return create_shape_model(_contour_to_template(contour), min_grad)


def create_scaled_shape_model_xld(contour, min_grad=0.1):
    """XLD 輪郭からスケール対応形状モデル(create_scaled_shape_model_xld)。"""
    from shapematch import create_scaled_shape_model
    return create_scaled_shape_model(_contour_to_template(contour), min_grad)


def create_aniso_shape_model_xld(contour, min_grad=0.1):
    """XLD 輪郭から異方性スケール形状モデル(create_aniso_shape_model_xld)。"""
    return create_aniso_shape_model(_contour_to_template(contour), min_grad)


def determine_shape_model_params(template):
    """テンプレートから推奨 min_grad/コントラストを自動決定(determine_shape_model_params)。"""
    t = np.asarray(template, np.float64)
    gx, gy, mag = _grad_field(t)
    return {"min_contrast": float(np.percentile(mag, 75) / (mag.max() + 1e-9)),
            "num_levels": int(max(1, np.log2(min(t.shape)) - 2))}


def get_shape_model_contours(model):
    """形状モデルのエッジ点を輪郭として返す(get_shape_model_contours)。"""
    return {"shape": tuple(model["shape"]), "cs": [_model_points(model).astype(float)]}


def get_shape_model_origin(model):
    """形状モデルの原点(重心)を返す(get_shape_model_origin)。

    教示済みならその座標、未設定なら従来のエッジ点重心。
    / Return the taught template coordinates or, if unset, the legacy edge centroid.
    """
    c = model.get("origin")
    if c is None:
        c = _model_points(model).mean(0)
    return {"row": float(c[0]), "column": float(c[1])}


def set_shape_model_origin(model, row, col):
    """形状モデルの参照原点を設定(set_shape_model_origin)。

    テンプレート左上が (0, 0)。小数や外側の座標も可。
    / Return a copy with a finite reference point in template coordinates, measured
    from the top-left pixel center. Fractional and exterior points are supported.
    """
    origin = (float(row), float(col))
    if not np.isfinite(origin).all():
        raise ValueError("set_shape_model_origin: row and col must be finite")
    return {**model, "origin": origin}


def create_cam_pose_look_at_point(cam_pos, look_at, up=(0, 0, 1)):
    """カメラ位置と注視点から look-at 姿勢(4x4)を構築(create_cam_pose_look_at_point)。

    返す ``T[:3, :3]`` の列は camera.py の規約の (x=右, y=下, z=前) で、常に正規直交・det=+1。
    ``ValueError``: ``cam_pos`` と ``look_at`` が一致(差が座標の丸めの桁以下)、``up`` が 0 または
    非有限、``up`` が視線と平行(なす角の正弦 < 1e-9)のとき —— render3d.look_at と同じ規則。
    ★2026-11-05 敵対的検証 N7: 以前は平行な ``up`` で det=0 の行列を例外なく返し、``+1e-12`` の
    床のせいでわずかに傾いた ``up``(1e-10)でも正規直交でない行列(det=0.98)を返した。
    """
    cam_pos = np.asarray(cam_pos, float).reshape(3)
    look_at = np.asarray(look_at, float).reshape(3)
    up = np.asarray(up, float).reshape(3)
    z = look_at - cam_pos
    zn = float(np.linalg.norm(z))
    ref = max(float(np.linalg.norm(cam_pos)), float(np.linalg.norm(look_at)))
    if not np.isfinite(zn) or zn == 0.0 or zn <= 4.0 * np.finfo(float).eps * ref:
        raise ValueError("create_cam_pose_look_at_point: cam_pos and look_at coincide")
    z = z / zn                                                   # 前方
    un = float(np.linalg.norm(up))
    if not np.isfinite(un) or un == 0.0:
        raise ValueError("create_cam_pose_look_at_point: 'up' must be a finite non-zero vector")
    # x = cross(z, up) でなければ camera.py の規約(x=右, y=下, z=前)にならない。
    # cross(up, z) だと x が左・y が上を向き、光軸まわりに 180 度回った姿勢を
    # 例外も出さずに返す(投影像が黙って上下左右反転する)。
    x = np.cross(z, up / un)
    xn = float(np.linalg.norm(x))                                # = sin(視線と up のなす角)
    if xn < 1e-9:
        raise ValueError("create_cam_pose_look_at_point: 'up' is parallel to the view direction")
    x = x / xn                                                   # 右(床なしで正規化)
    y = np.cross(z, x)                                           # 下
    y = y / np.linalg.norm(y)
    R = np.column_stack([x, y, z])
    T = np.eye(4); T[:3, :3] = R; T[:3, 3] = cam_pos
    return T


# ── matching: generic/aniso/local-deformable/descriptor/params ────────────────── #
def find_generic_shape_model(model, image, min_score=0.5, step=2):
    """汎用形状モデル検出(find_generic_shape_model)。find_shape_model の別名。

    既定の原点の規約(教示点があればその位置)。 / With the default model origin:
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    """
    return find_shape_model(model, image, min_score, step)


def find_aniso_shape_model(model, image, min_score=0.5,
                           scale_r=(0.9, 1.0, 1.1), scale_c=(0.9, 1.0, 1.1),
                           device: str = "cpu"):
    """行/列独立スケール(異方性)での形状モデル検出(find_aniso_shape_model)。

    拡大縮小後のテンプレート寸法を使う。 / Use the resized template dimensions and the default model origin.
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    """
    combos = [(sr, sc) for sr in scale_r for sc in scale_c]
    # 行と列を別々に zoom したテンプレートからモデルを作り直す。**異方 scale では
    # エッジ法線の向きが実際に変わる** ので、点だけ伸縮して勾配を流用するのは
    # 近似ですらない(細長く潰した円の法線は元の円の法線と違う向きを向く)。
    b = _search_scales(model, image, combos, min_score, device=device)
    # 見つからない時も **同じ鍵** を返す。以前は {"found": False} だけだったので
    # 呼び出し側の res["row"] が KeyError で落ちた。
    if b is None:
        return {"row": -1, "col": -1, "column": -1, "score": 0.0,
                "found": False, "scale_row": 1.0, "scale_col": 1.0}
    score, r, c, sr, sc, lv = b
    return {"row": r, "col": c, "column": c, "score": float(score),
            "found": score >= min_score, "scale_row": sr, "scale_col": sc,
            "levels": lv}


def find_aniso_shape_models(model, image, min_score=0.5, max_matches=10,
                            scale_r=(0.9, 1.0, 1.1), scale_c=(0.9, 1.0, 1.1)):
    """異方性スケールでの複数インスタンス検出(find_aniso_shape_models)。

    **以前は scale を一切見ずに find_shape_models を素通ししていた**(名前が
    嘘をついていた)。scale ごとに zoom したモデルで検出し、最良スコアの
    scale を採る。

    拡大縮小後のテンプレート寸法を使う。 / Use the resized template dimensions and the default model origin.
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    """
    max_matches = _check_max_matches(max_matches, "find_aniso_shape_models")
    best = {"matches": [], "num": 0, "scale_row": 1.0, "scale_col": 1.0,
            "score": -1.0}
    for sr in scale_r:
        for sc in scale_c:
            zm = zoom_model(model, sr, sc)
            if zm is None:
                continue
            res = find_shape_models(zm, image, min_score, max_matches=max_matches)
            top = max((m["score"] for m in res["matches"]), default=-1.0)
            if top > best["score"]:
                best = {**res, "scale_row": sr, "scale_col": sc, "score": top}
    if best["num"] == 0:
        best["score"] = 0.0
    return best


def inspect_shape_model(model):
    """形状モデルのエッジ点数・広がり・原点を点検用に返す(inspect_shape_model)。"""
    pts = _model_points(model)
    return {"num_points": len(pts), "extent": pts.max(0) - pts.min(0),
            "centroid": pts.mean(0).tolist(), "shape": tuple(model["shape"])}


def determine_ncc_model_params(template):
    """NCC モデルの推奨パラメータ(コントラスト/レベル数)を決定(determine_ncc_model_params)。"""
    t = np.asarray(template, float)
    return {"num_levels": int(max(1, np.log2(min(t.shape)) - 2)),
            "contrast": float(t.std())}


def determine_deformable_model_params(template):
    """変形モデルの推奨パラメータを決定(determine_deformable_model_params)。"""
    return determine_shape_model_params(template)


def adapt_shape_model_high_noise(template, min_grad=0.25, smooth=2.0):
    """高ノイズ向けに平滑化を強めた形状モデルを作る(adapt_shape_model_high_noise)。"""
    from scipy.ndimage import gaussian_filter
    return create_shape_model(gaussian_filter(np.asarray(template, float), smooth), min_grad)


def create_local_deformable_model(template, min_grad=0.1):
    """[部分対応] テンプレートとその剛体の形状モデルを持つだけ(create_local_deformable_model)。

    する: テンプレートと ``create_shape_model`` の剛体モデルを ``{"template", "shape", "edge"}`` で返す。
    しない: 変形のモデル(制御格子・変形のパラメータ)は作らない。探す側の ``find_local_deformable_model`` も
    部分対応。HALCON 対応の数え方では「部分対応」で、対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] Template plus a rigid shape model; no deformation model.
    """
    t = np.asarray(template, float)
    return {"template": t, "shape": t.shape, "edge": create_shape_model(t, min_grad)}


def create_local_deformable_model_xld(contour, min_grad=0.1):
    """XLD 由来の局所変形モデル(create_local_deformable_model_xld)。"""
    return create_local_deformable_model(_contour_to_template(contour), min_grad)


def find_local_deformable_model(model, image, min_score=0.5):
    """[部分対応] 剛体の形状照合のあと、オプティカルフローで局所変形を推定(find_local_deformable_model)。
    変形ベクトル場を返す。

    する: ``find_shape_model`` で剛体の位置を合わせ、その切り出しとテンプレートの間の密なフローを返す。
    しない: 変形のモデルを照合と同時に最適化しない(HALCON の local deformable matching の仕事)。
    HALCON 対応の数え方では「部分対応」で、対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] Rigid match plus optical flow; no jointly optimised deformation model.
    When no rigid position is found, the returned ``score`` is ``0.0``.

    どちらを使うか: たわんだ部品の位置と、教えた縁が全部見えたかを知りたい時は ``find_deformable_shape_model``。
    この関数は、曲がりの小さい物の画素ごとのずれを見る時に使う。
    Which to use: take ``find_deformable_shape_model`` to locate a bent part and check that every trained edge
    was seen. This function shows the shift of each pixel of a part that is hardly bent.
    探す画像が空なら ``score`` 0、ずれ 0 を返す。 / An empty search image gives score 0 and a zero field.

    既定の原点の規約(教示点があればその位置)。 / With the default model origin:
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    """
    edge = model["edge"]
    search_model = edge
    if "origin" in edge:
        search_model = dict(edge)
        del search_model["origin"]
    rigid = find_shape_model(search_model, image, min_score)
    from filters_flow import optical_flow_mg
    t = model["template"]
    if not isinstance(t, np.ndarray):
        t = float_array_unmasked(t, "deformable model template")
    H, W = t.shape
    # find_shape_model は "col" を返す。ここは "column" を読んでいたので既定値 0 に
    # 落ち、**常に画像の左端 [0:W] を切り出してフローを取っていた**(実測)。
    col = rigid.get("col", rigid.get("column", 0)) or 0
    r0 = int(rigid.get("row", 0)) - H // 2; c0 = int(col) - W // 2
    r0 = max(0, min(r0, image.shape[0] - H)); c0 = max(0, min(c0, image.shape[1] - W))
    patch = np.asarray(image, float)[r0:r0 + H, c0:c0 + W]
    if patch.size:
        flow = optical_flow_mg(t, patch, iterations=100)
    else:
        # 空の切り出しを補間すると、初期化していない記憶を読む。 / Interpolating an empty patch reads stale memory.
        flow = {"row": np.zeros((H, W)), "col": np.zeros((H, W))}
    score = float(rigid.get("score", 0.0))
    if score < 0.0:
        score = 0.0
    row, col = _reported_position(edge, rigid["row"], int(col))
    return {"row": row, "column": col, "col": col,
            "score": score, "deformation": flow}


def _deformable_array(value, name):
    """変換前にマスク行も調べる / Check masked rows before converting the array."""
    from arrayform import refuse_masked

    try:
        refuse_masked(value, name)
        return float_array_unmasked(value, name)
    except (TypeError, OverflowError) as exc:
        raise ValueError(f"{name} must contain real numbers") from exc


def _deformable_number(value, name, *, op="find_deformable_shape_model", **limits):
    """数値変換の例外をそろえる / Use a consistent exception for numeric settings."""
    from argcheck import real_number

    try:
        return real_number(value, name, op, **limits)
    except OverflowError as exc:
        raise ValueError(f"{name} must be finite") from exc


_RIGID_IMPROVEMENT = 0.03


def _deformable_inputs(model, image, angles):
    """新しい照合入口の表と画像を検査する / Validate the model table and image at the new entry point."""
    from arrayform import refuse_masked

    if not isinstance(model, dict) or not {"shape", "pts", "grad", "template"} <= model.keys():
        raise ValueError("model must be a shape model with its template")
    refuse_masked(model["pts"], "model pts")
    template = _deformable_array(model["template"], "model template")
    img = _deformable_array(image, "image")
    for name, array in (("model template", template), ("image", img)):
        if array.ndim != 2 or min(array.shape) < 2 or array.min() < 0 or array.max() > 1:
            raise ValueError(f"{name} must be a 2-D grayscale image in [0, 1] with both dimensions >= 2")
    pts = np.asarray(model["pts"])
    grad = _deformable_array(model["grad"], "model grad")
    if (pts.ndim != 2 or pts.shape[1] != 2 or len(pts) == 0 or pts.dtype.kind not in "iu"
            or np.any(pts < 0) or np.any(pts >= template.shape) or grad.shape != pts.shape
            or np.any(np.linalg.norm(grad, axis=1) > 1 + 1e-8)):
        raise ValueError("model must have in-bounds integer edge points and matching unit gradients")
    if not isinstance(model["shape"], (list, tuple)) or tuple(model["shape"]) != template.shape:
        raise ValueError("model shape must match the template")
    metric = _check_metric(model.get("metric", "use_polarity"), "find_deformable_shape_model")
    min_grad = _deformable_number(model.get("min_grad", 0.1), "min_grad", lo=0, hi=1)
    contrast = _deformable_number(model.get("min_contrast", 0), "min_contrast", lo=0, hi=8)
    origin = model.get("origin")
    if origin is not None:
        origin = _deformable_array(origin, "model origin")
        if origin.shape != (2,):
            raise ValueError("model origin must be a (row, col) pair")
    try:
        angles = (0.0,) if angles is None else tuple(_deformable_number(a, "angle") for a in angles)
    except TypeError:
        raise ValueError("angles must be a non-empty sequence of angles in degrees") from None
    if not angles:
        raise ValueError("angles must be a non-empty sequence of angles in degrees")
    # 同値の角度は最初の表記を使う / Keep the first spelling of each equivalent angle.
    distinct = {}
    for angle in angles:
        distinct.setdefault(angle % 360, angle)
    angles = tuple(distinct.values())
    clean = dict(model, shape=template.shape, pts=pts.astype(np.intp, copy=False), grad=grad,
                 template=template, metric=metric, min_grad=min_grad, min_contrast=contrast)
    clean.pop("origin", None)
    return clean, img, angles, origin


def _deformable_seed_model(model, angle, rotate, pivot):
    """縁が収まる回転キャンバスを作る / Build a rotated seed canvas that contains the edges."""
    if angle % 360 == 0:
        return model
    radius = np.max(np.abs((model["pts"] - pivot) @ rotate), axis=0)
    grow = np.ceil(radius + 2 - pivot).astype(int)
    shape = np.asarray(model["shape"]) + 2 * grow
    template = ndimage.affine_transform(model["template"], rotate, pivot - rotate @ (pivot + grow),
                                        output_shape=tuple(shape), mode="nearest")
    return create_shape_model(template, model["min_grad"], model["metric"])


def _deformable_peaks(candidates, count, distance):
    """離れた位置の候補を残す / Keep seeds at distinct locations."""
    peaks = []
    for score, row, col in sorted(candidates, key=lambda hit: -hit[0]):
        if all(max(abs(row - r), abs(col - c)) >= distance for _, r, c in peaks):
            peaks.append((score, row, col))
            if len(peaks) == count:
                break
    return peaks


def _deformable_place_scores(model, field, places):
    """画像外の点を零として候補を一括採点する / Batch-score placements with zero votes outside the image."""
    gx, gy, mag, normalised = _field_parts(field)
    pts, grad = model["pts"], model["grad"]
    if len(pts) < 3:
        return
    centers = np.asarray(places)
    offsets = pts - np.asarray(model["shape"]) // 2
    lo, hi = -offsets.min(axis=0), np.asarray(mag.shape) - offsets.max(axis=0)
    contrast, metric = model["min_contrast"], model["metric"]
    batch_size = max(1, 65536 // len(pts))
    for start in range(0, len(centers), batch_size):
        centers_batch = centers[start:start + batch_size]
        rows, cols = centers_batch.T
        y = rows[:, None] + offsets[:, 0]
        x = cols[:, None] + offsets[:, 1]
        clip = np.any(centers_batch.min(axis=0) < lo) or np.any(centers_batch.max(axis=0) >= hi)
        if clip:
            h, w = mag.shape
            inside = (y >= 0) & (y < h) & (x >= 0) & (x < w)
            np.clip(y, 0, h - 1, out=y)
            np.clip(x, 0, w - 1, out=x)
        dy, dx = gy[y, x], gx[y, x]
        if not normalised or contrast > 0:
            strengths = mag[y, x]
        if not normalised:
            den = strengths + 1e-9
            dy /= den
            dx /= den
        dots = dy * grad[:, 0] + dx * grad[:, 1]
        if clip:
            dots *= inside
        if contrast > 0:
            dots = np.where(strengths >= contrast, dots, 0.0)
        if metric == "ignore_local_polarity":
            np.abs(dots, out=dots)
        scores = dots.sum(axis=1) / len(pts)
        if metric == "ignore_global_polarity":
            np.abs(scores, out=scores)
        elif metric == "use_polarity":
            np.maximum(scores, 0, out=scores)
        yield from zip(scores.tolist(), rows.tolist(), cols.tolist())


def _deformable_rigid_instances(models, pyr, fields, min_score, max_matches):
    """同じ画像階層で剛体の複数候補を採点する / Batch the rigid multi-search on the shared pyramid."""
    margins = [np.asarray(model["shape"]) // 2 for model in models]

    def scan(level, step, threshold, count, distance):
        lower = margins[level]
        upper = pyr[level].shape - lower
        rows, cols = (range(a, b, step) for a, b in zip(lower, upper))
        if not rows or not cols:
            return []
        r, c = np.meshgrid(rows, cols, indexing="ij")
        candidates = _deformable_place_scores(models[level], fields[level], np.column_stack((r.ravel(), c.ravel())))
        scores = np.full(pyr[level].shape, -1.0)
        scores[r, c] = np.fromiter((score for score, _, _ in candidates), dtype=float, count=r.size).reshape(r.shape)
        return _nms_from_map(scores, threshold, count, distance)

    top = len(models) - 1
    if top == 0:
        return scan(0, 2, min_score, max_matches, 5)
    candidates = scan(top, 1, 0.0, max(4 * max_matches, 20), max(1, 5 >> top))
    for level in range(top - 1, -1, -1):
        lo_r, lo_c = margins[level]
        hi_r, hi_c = pyr[level].shape - margins[level]
        refined = []
        for _, row, col in candidates:
            places = [(r, c) for r in range(max(lo_r, 2 * row - 2), min(hi_r, 2 * row + 3))
                      for c in range(max(lo_c, 2 * col - 2), min(hi_c, 2 * col + 3))]
            trials = _deformable_place_scores(models[level], fields[level], places)
            best = max(trials, key=lambda item: item[0], default=None)
            if best is not None:
                refined.append(best)
        if not refined:
            return scan(0, 2, min_score, max_matches, 5)
        candidates = refined
    return _deformable_peaks((item for item in candidates if item[0] >= min_score), max_matches, 6)


def _deformable_rigid_candidates(models, pyr, fields, min_score, max_matches, allow_flat):
    """従来の剛体探索の候補を保存する / Retain the legacy rigid candidates."""
    if len(models[0]["pts"]) < 3:
        return []
    if max_matches > 1:
        return _deformable_rigid_instances(models, pyr, fields, min_score, max_matches)
    if len(models) > 1:
        hit = _search_with_pyramid(models, pyr, fields)
        if hit is not None:
            return [hit]
        if not allow_flat:
            return []
    h, w = models[0]["shape"]
    height, width = pyr[0].shape
    r, c = np.meshgrid(range(h // 2, height - h // 2, 2), range(w // 2, width - w // 2, 2), indexing="ij")
    places = np.column_stack((r.ravel(), c.ravel()))
    hit = max(_deformable_place_scores(models[0], fields[0], places), key=lambda item: item[0], default=None)
    return [] if hit is None else [hit]


def _deformable_seeds(model, img, angles, pivot, span, max_matches, min_score, allow_flat, clip_sides=None):
    """旧来の剛体候補と変位推定用の候補を探索する / Search one scene pyramid for both sets of candidates."""
    from scipy.special import cosdg, sindg

    # 画像の縁で Sobel 支持の外側 2 画素を許す / Allow a two-pixel Sobel halo at the image border.
    border = 2
    banks = []
    for angle in angles:
        c, s = cosdg(angle % 360), sindg(angle % 360)
        rotate = np.array([[c, s], [-s, c]])
        rotated = _deformable_seed_model(model, angle, rotate, pivot)
        rigid = () if clip_sides is not None else build_model_pyramid(rotate_model(model, angle))
        models = ()
        if clip_sides is not None or np.all(np.ptp(rotated["pts"], axis=0) < np.asarray(img.shape) + 2 * border):
            models = rigid if rigid and rotated is model and angle == 0 else build_model_pyramid(rotated)
        banks.append((angle, rotate, rigid, models))
    pyr = image_pyramid(img, max(max(len(rigid), len(models)) for _, _, rigid, models in banks))
    fields = [_grad_field(pyr[0])] + [_pyramid_grad_field(level) for level in pyr[1:]]
    for angle, rotate, rigid, models in banks:
        rigid_hits = _deformable_rigid_candidates(rigid, pyr, fields, min_score, max_matches, allow_flat) if rigid else []
        seeds = {(row, col): score for score, row, col in rigid_hits if score >= min_score and score > 0}
        for (row, col), score in seeds.items():
            yield (score, np.array([row, col]), angle, rotate), True, fields[0]
        peaks = []
        for level in reversed(range(len(models))):
            current = models[level]
            offsets = current["pts"] - np.asarray(current["shape"]) // 2
            lo = -offsets.min(axis=0)
            hi = np.asarray(pyr[level].shape) - offsets.max(axis=0)
            # 縮小ぼけで縁が広がる狭い画角では探索範囲を補う。
            # Allow for extra edge pixels from pyramid blurring in a tight crop.
            slack = np.maximum(border, (4 - (hi - lo)) // 2) if level else border
            low, high = lo - slack, hi + slack
            if clip_sides is not None:
                allowance = np.ceil(0.30 * np.ptp(offsets, axis=0)).astype(int)
                low -= clip_sides[:, 0] * allowance
                high += clip_sides[:, 1] * allowance
            rows, cols = (range(a, b) for a, b in zip(low, high))
            distance = max(1, span.min() / (3 * 2**level))
            if level == len(models) - 1:
                r, c = np.meshgrid(rows, cols, indexing="ij")
                places = np.column_stack([r.ravel(), c.ravel()])
            else:
                places = list(dict.fromkeys((r, c) for _, y, x in peaks
                                            for r in range(2 * y - 2, 2 * y + 3) if r in rows
                                            for c in range(2 * x - 2, 2 * x + 3) if c in cols))
            candidates = _deformable_place_scores(current, fields[level], places)
            count = max(3, 2 * max_matches) if level == 0 else max(12, 3 * max_matches)
            peaks = _deformable_peaks(candidates, count, distance)
        for index, (score, row, col) in enumerate(peaks):
            if (row, col) not in seeds and (score >= 0.12 or (score > 0 and index == 0 and not seeds)):
                yield (score, np.array([row, col]), angle, rotate), False, fields[0]


def _clipped_deformable_seeds(model, img, angles, pivot, span, max_matches, min_score, contrast):
    """部品の縁が画像の端に続く場合に探索域を広げる / Extend the search at borders carrying edge evidence."""
    sides = np.array([[np.ptp(ndimage.gaussian_filter1d(line, 1)) >= contrast / 2 for line in (a[0], a[-1])]
                      for a in (img, img.T)])
    if sides.any():
        yield from _deformable_seeds(model, img, angles, pivot, span, max_matches, min_score, False, sides)


def _normal_edge_offsets(field, points, normals, offsets, min_contrast, polarity, scale=1.0,
                         prefer_strength=False, *, measure_strength=False):
    """法線上の勾配ピークを探す / Find a subpixel gradient peak along each normal."""
    gx, gy = field[:2]
    locations = points[:, :, None] + normals[:, :, None] * offsets
    dy = ndimage.map_coordinates(gy, locations.transpose(1, 0, 2), order=1, prefilter=False)
    dx = ndimage.map_coordinates(gx, locations.transpose(1, 0, 2), order=1, prefilter=False)
    strength = dy * normals[:, :1] + dx * normals[:, 1:2]
    strength = np.abs(strength) if polarity == 0 else strength * polarity
    direction = strength / np.maximum(np.hypot(dy, dx), 1e-12)
    middle = strength[:, 1:-1]
    left, right = strength[:, :-2], strength[:, 2:]
    peak = ((middle >= left) & (middle >= right) & ((middle > left) | (middle > right))
            & (middle >= min_contrast) & (direction[:, 1:-1] >= 0.8))
    quality = direction[:, 1:-1] - 0.025 * np.abs(offsets[1:-1]) / scale
    if prefer_strength:
        prominence = np.where(peak, middle, 0.0)
        quality += 0.45 * prominence / np.maximum(prominence.max(axis=1, keepdims=True), 1e-12)
    idx = np.argmax(np.where(peak, quality, -np.inf), axis=1)
    row = np.arange(len(points))
    curvature = np.maximum(2 * middle[row, idx] - left[row, idx] - right[row, idx], 1e-12)
    fraction = 0.5 * (right[row, idx] - left[row, idx]) / curvature
    displacement = offsets[idx + 1] + np.clip(fraction, -0.5, 0.5) * (offsets[1] - offsets[0])
    found = peak[row, idx]
    shift = np.where(found, displacement, 0.0)
    agreement = np.where(found, direction[row, idx + 1], 0.0)
    if measure_strength:
        return shift, agreement, np.where(found, middle[row, idx], 0.0)
    return shift, agreement


def _deformation_basis(points, rows, cols):
    """テンプレート座標の双線形重み / Bilinear weights in template coordinates."""
    from scipy import sparse

    ny, nx = len(rows), len(cols)
    spacing = np.array([rows[1] - rows[0], cols[1] - cols[0]])
    uv = np.clip((points - [rows[0], cols[0]]) / spacing, 0, [ny - 1, nx - 1])
    cell = np.minimum(uv.astype(int), [ny - 2, nx - 2])
    v, u = (uv - cell).T
    corner = cell[:, 0] * nx + cell[:, 1]
    ids = corner[:, None] + [0, 1, nx, nx + 1]
    weights = np.column_stack([(1 - v) * (1 - u), (1 - v) * u, v * (1 - u), v * u])
    basis = sparse.csr_matrix((weights.ravel(), (np.repeat(np.arange(len(points)), 4), ids.ravel())),
                              shape=(len(points), ny * nx))
    return basis, spacing


def _deformation_grid(basis, normals, grid_shape, spacing):
    """法線方向の設計行列と正則化を組む / Assemble the normal system and its smoothness penalty."""
    from scipy import sparse

    ny, nx = grid_shape
    design = sparse.hstack([basis.multiply(normals[:, i:i+1]) for i in range(2)], format="csr")
    eye = np.eye(ny * nx).reshape(ny, nx, -1)
    # 二階差分で曲率を抑え、未観測の自由度は弱く零に寄せる。
    # Penalize curvature and give unobserved modes a weak zero prior.
    second = np.vstack([np.diff(eye, n=2, axis=0).reshape(-1, ny * nx),
                        np.diff(eye, n=2, axis=1).reshape(-1, ny * nx),
                        np.diff(np.diff(eye, axis=0), axis=1).reshape(-1, ny * nx)])
    first = np.vstack([np.diff(eye, axis=i).reshape(-1, ny * nx) for i in (0, 1)])
    penalty = (0.12 * second.T @ second + 0.004 * first.T @ first
               + 0.0005 * eye.reshape(ny * nx, -1)) * (len(normals) / (ny * nx))
    return basis, design, np.kron(np.eye(2), penalty), spacing


def _grid_slope(grid, spacing):
    """隣接節点の最大勾配 / Largest vector change per pixel between neighboring nodes."""
    return max(np.linalg.norm(np.diff(grid, axis=i), axis=-1).max() / spacing[i] for i in (0, 1))


def _normal_window(radius, scale):
    """法線探索の端に極大判定用の標本を置く / Include samples beyond each end for peak detection."""
    step = max(1.0, scale)
    extent = int(np.ceil(radius / step)) + 1
    return step * np.arange(-extent, extent + 1)


def _fit_normal_field(field, scene_pts, normals, system, grid_shape, max_displacement, max_slope,
                      min_contrast, polarity, scale, edge_weight=None, prefer_strength=False):
    """法線の対応を更新し、変位と隣接勾配を制限する / Refit normal correspondences within motion and slope bounds."""
    from scipy.linalg import solve

    basis, design, penalty, spacing = system
    delta = np.zeros((len(scene_pts), 2))
    # 遠い候補から始め、狭い窓で局所一致を検証する / Start wide, then verify local agreement in a narrow band.
    radii = (max_displacement, min(6 * scale, max_displacement), min(3 * scale, max_displacement), 2 * scale)
    for step, radius in enumerate(radii):
        window = _normal_window(radius, scale)
        shift, weight = _normal_edge_offsets(field, scene_pts + delta, normals, window,
                                             min_contrast, polarity, scale, prefer_strength and step == 0)
        weight[np.abs(shift) > radius] = 0
        if edge_weight is not None:
            weight *= edge_weight
        target = np.sum(delta * normals, axis=1) + shift
        if radius < max_displacement:
            weight *= np.minimum(1, 2 * scale / np.maximum(np.abs(shift), 1e-12))
        weighted = design.multiply(weight[:, None])
        coeff = solve((design.T @ weighted).toarray() + penalty, weighted.T @ target,
                      assume_a="pos")
        grid = coeff.reshape(2, *grid_shape).transpose(1, 2, 0)
        slope = _grid_slope(grid, spacing)
        mean = grid.mean(axis=(0, 1))
        grid = mean + (grid - mean) * min(1, max_slope / max(slope, 1e-12))
        magnitude = np.linalg.norm(grid, axis=2).max()
        grid *= min(1, max_displacement / max(magnitude, 1e-12))
        delta = basis @ grid.reshape(-1, 2)
    return grid, delta


def _normal_field_quality(shift, agreement, groups, counts, min_score, min_explained, tolerance):
    """多数の外縁点だけでの誤検出を抑える / Require support across significant edge components."""
    support = (agreement > 0) & (np.abs(shift) <= tolerance)
    score, fraction = float(np.mean(agreement * support)), float(support.mean())
    votes = np.bincount(groups[support], minlength=len(counts))
    major = counts >= max(10, 0.035 * len(groups))
    large = counts >= max(10, 0.20 * len(groups))
    balanced = ((not major.any() or np.mean(votes[major] / counts[major]) >= 0.45)
                and np.all(votes[large] >= 0.5 * counts[large]))
    accepted = bool(score > 0 and score >= min_score and fraction >= min_explained and balanced)
    return (accepted, score, fraction), support


def _enclosed_edge_components(points, groups, counts, longitudinal):
    """外縁に囲まれた大きな成分を列挙する / Locate substantial components enclosed by the outer edge."""
    outside = groups == np.argmax(counts)
    envelope = points[outside]
    lo, hi = envelope.min(axis=0), envelope.max(axis=0)
    checks = []
    for label in np.flatnonzero(counts >= max(10, 0.06 * len(points))):
        component = groups == label
        inner = points[component]
        if np.all(inner.min(axis=0) > lo) and np.all(inner.max(axis=0) < hi):
            limits = longitudinal[component]
            nearby = outside & (longitudinal >= limits.min()) & (longitudinal <= limits.max())
            if nearby.any():
                checks.append((component, nearby))
    return checks


def _missing_enclosed_edges(field, placed, inside, support, enclosed, min_contrast):
    """周囲が合い内部が平坦なら欠落と判定する / Detect a flat missing feature inside a supported outline."""
    for inner, nearby in enclosed:
        if inside[inner].all() and support[inner].mean() < 0.25 and support[nearby].mean() >= 0.75:
            strength = ndimage.map_coordinates(field[2], placed[inner].T, order=1, prefilter=False)
            if np.mean(strength < 0.5 * min_contrast) >= 0.75:
                return True
    return False


def _rigid_deformable_evidence(raw, picture, taught, pixels, placed, normals, polarity, min_contrast, radius):
    """剛体候補を元の勾配と平滑化した濃淡で検証する / Verify a rigid pose with raw edges and smoothed intensities."""
    raw_probes = pixels[:, :, None] + normals[:, :, None] * np.array([-0.75, 0., 0.75])
    gy = ndimage.map_coordinates(raw[1], raw_probes.transpose(1, 0, 2), order=1, prefilter=False)
    gx = ndimage.map_coordinates(raw[0], raw_probes.transpose(1, 0, 2), order=1, prefilter=False)
    strength = np.hypot(gy, gx)
    aligned = gy * normals[:, :1] + gx * normals[:, 1:]
    aligned = aligned * polarity if polarity else np.abs(aligned)
    raw_support = np.any((strength >= min_contrast) & (aligned >= 0.65 * strength), axis=1)
    probes = placed[:, :, None] + normals[:, :, None] * np.array([-radius, radius])
    valid = np.all((probes >= 0) & (probes <= (np.asarray(picture.shape) - 1)[None, :, None]), axis=(1, 2))
    if not np.any(valid):
        return 0.0, raw_support
    observed = ndimage.map_coordinates(picture, probes[valid].transpose(1, 0, 2), order=1, prefilter=False)
    expected = taught[valid]
    if polarity == 0:
        observed, expected = np.abs(np.diff(observed, axis=1)), np.abs(np.diff(expected, axis=1))
    observed = (observed - observed.mean()).ravel()
    expected = (expected - expected.mean()).ravel()
    likeness = (observed @ expected) / max(1e-12, np.linalg.norm(observed) * np.linalg.norm(expected))
    return float(likeness if polarity >= 0 else -likeness), raw_support


def _visible_end_support(field, placed, normals, support, bands, transverse, min_contrast, polarity, radius, scale):
    """支持の薄い端に縁が残るか調べる / Check weak ends for visible but misaligned edges."""
    totals = np.bincount(bands, minlength=5)
    votes = np.bincount(bands[support], minlength=5)
    weak = votes[[0, 4]] < 0.5 * totals[[0, 4]]
    if not weak.any():
        return True, (True, True)
    if weak.all():
        return False, (True, True)
    end_index = 0 if weak[0] else 4
    neighbor = 1 if weak[0] else 3
    # 端だけの遮蔽には、隣の帯にも支持が必要。 / A hidden end still needs support in its neighboring band.
    if votes[neighbor] < 0.35 * totals[neighbor]:
        return False, (True, True)
    end = bands == end_index
    window = _normal_window(radius, scale)
    _, evidence = _normal_edge_offsets(field, placed[end], normals[end], window, min_contrast, polarity, scale)
    hidden = np.mean(evidence > 0) < 0.30
    if hidden:
        # 遠方では部品を挟む一対の縁を探し、片側だけの異物を除く。
        # At longer range require opposite-facing edges with a shared shift to reject stray texture.
        points = end & (np.abs(transverse) >= 0.7)
        window = _normal_window(2 * radius, scale)
        shift, agreement = _normal_edge_offsets(field, placed[points], normals[points], window,
                                                min_contrast, polarity, scale)
        across = transverse[points]
        near_edge = agreement > 0
        if near_edge.any():
            travel = shift[near_edge] / across[near_edge]
            bins = np.floor(travel / (3 * scale)).astype(int)
            bins -= bins.min()
            counts = np.bincount(2 * bins + (across[near_edge] > 0), minlength=2 * (bins.max() + 2))
            pairs = counts.reshape(-1, 2)
            pairs = pairs[:-1] + pairs[1:]
            hidden = not np.any((pairs.min(axis=1) >= 0.10 * totals[end_index])
                                & (pairs.sum(axis=1) >= 0.30 * totals[end_index]))
    return hidden, (not (hidden and weak[0]), not (hidden and weak[1]))


def _partial_rigid_ends(support, inside, longitudinal):
    """剛体候補の切れと片端遮蔽を検査する / Verify an in-frame rigid portion or a single hidden end."""
    if not inside.all():
        if inside.any() and support[inside].mean() >= 0.90:
            return tuple(bool(inside[end].mean() >= 0.5) for end in (longitudinal < -0.3, longitudinal > 0.3))
        return None
    sorted_points = np.argsort(longitudinal)
    n = len(sorted_points)
    cuts = np.arange(1, n)
    for order, ends in ((sorted_points, (True, False)), (sorted_points[::-1], (False, True))):
        votes = np.cumsum(support[order])
        # 可視側のほぼ全体が一致し、切断の先にはほとんど支持がない。 / Require a coherent, one-sided loss.
        cuts_between = longitudinal[order[:-1]] != longitudinal[order[1:]]
        if np.any(cuts_between & (cuts >= 0.55 * n) & (cuts <= 0.94 * n)
                  & (votes[:-1] >= 0.94 * cuts) & (votes[-1] - votes[:-1] <= 0.20 * (n - cuts))):
            return ends
    return None


def _deformable_pose_weights(longitudinal, agreement, support):
    """中心近傍の支持を重くし、長手方向の両側で支持をそろえる / Weight central support and balance opposite sides."""
    weight = support * agreement * np.exp(-0.5 * (longitudinal / 0.15)**2)
    side = longitudinal >= 0
    band = np.minimum(7, (16 * np.abs(longitudinal)).astype(int))
    totals = np.bincount(2 * band + side, weights=weight, minlength=16).reshape(-1, 2)
    equal = np.divide(totals.min(axis=1, keepdims=True), totals,
                      out=np.zeros_like(totals), where=totals > 0)
    balanced = weight * equal[band, side.astype(int)]
    return balanced if np.count_nonzero(balanced) >= 3 else weight


def _deformable_rigid_motion(grid, nodes, scene_pts, delta, translation, rotate, weight):
    """支持点の重み付き剛体成分を取り除く / Remove the supported points' weighted best-fit rigid motion."""
    reference = scene_pts - translation
    before = np.average(reference, axis=0, weights=weight)
    after = np.average(reference + delta, axis=0, weights=weight)
    x = reference - before
    y = reference + delta - after
    co = np.sum(weight * np.sum(x * y, axis=1))
    si = np.sum(weight * (x[:, 0] * y[:, 1] - x[:, 1] * y[:, 0]))
    turn = np.arctan2(si, co)
    c, s = np.cos(turn), np.sin(turn)
    correction = np.array([[c, s], [-s, c]])
    moved = after - before @ correction
    new_rotate = rotate @ correction
    residual = grid + nodes @ (rotate - new_rotate) - moved
    return residual, translation + moved, new_rotate, np.rad2deg(turn)


def _refine_deformable_seed(seed, field, scoring_field, points, model_normals, axes, bands, quality_args,
                            motion, min_contrast, fit_contrast, polarities, pivot, center, origin, longitudinal,
                            rigid_evidence, enclosed, recovery=False, edge_weight=None, prefer_strength=False,
                            partial_rigid=False):
    """候補の変位と支持を同時に採点する / Score deformation and support for one rigid seed."""
    rigid_score, place, angle, rotate = seed
    translation = place - center + pivot
    scene_pts = (points - pivot) @ rotate + translation
    normals = model_normals @ rotate
    rows, cols = axes
    transverse = model_normals[:, int((rows[-1] - rows[0]) > (cols[-1] - cols[0]))]
    grid_shape = (len(rows), len(cols))
    zero = np.zeros((*grid_shape, 2))
    basis, spacing = _deformation_basis(points, rows, cols)
    system = None
    max_displacement, max_slope, scale = motion
    verify_scale = max(1.0, 0.8 * scale)
    tolerance = 1.25 * verify_scale
    window = _normal_window(2 * verify_scale, verify_scale)
    best = (False, 0.0, 0.0)
    hit = None
    can_fit = max_displacement and max_slope and not partial_rigid
    for polarity in polarities:
        stages = (True,) if recovery else (False, True) if can_fit else (False,)
        for fitted in stages:
            placed, grid = scene_pts, zero
            offset, frame, pose_angle = translation, rotate, angle
            within_limits = True
            if fitted:
                if system is None:
                    system = _deformation_grid(basis, normals, grid_shape, spacing)
                nodes = np.stack(np.meshgrid(rows, cols, indexing="ij"), axis=-1) - pivot
                fit_pts, fit_origin = scene_pts, translation
                for attempt in range(2 if recovery else 1):
                    grid, delta = _fit_normal_field(field, fit_pts, normals, system, grid_shape,
                                                    max_displacement, max_slope, fit_contrast, polarity,
                                                    scale, edge_weight, prefer_strength)
                    raw_magnitude = np.linalg.norm(grid, axis=-1).max()
                    within_limits = (raw_magnitude < max_displacement * (1 - 1e-9)
                                     and _grid_slope(grid, spacing) < max_slope * (1 - 1e-9))
                    shift, agreement = _normal_edge_offsets(scoring_field, fit_pts + delta, normals, window,
                                                            min_contrast, polarity, verify_scale)
                    support = (agreement > 0) & (np.abs(shift) <= tolerance)
                    if not support.any():
                        break
                    weight = _deformable_pose_weights(longitudinal, agreement, support)
                    grid, offset, frame, turn = _deformable_rigid_motion(
                        grid, nodes, fit_pts, delta, fit_origin, rotate, weight)
                    if (not recovery or attempt or within_limits or support.mean() < 0.55
                            or np.linalg.norm(offset - fit_origin) <= 0.5):
                        break
                    # 変位枠を並進に使った候補は、推定した中心で再計算する。
                    # Refit saturated candidates about their inferred center without increasing the cap.
                    fit_pts, fit_origin = scene_pts + (offset - translation), offset
                if not support.any():
                    continue
                # 半画素内で同じ探索角の剛体に一致するなら、変位は報告しない。
                # Keep the searched angle and a zero field when translation fits within half a pixel.
                if np.linalg.norm(delta[support] - (offset - fit_origin), axis=1).max() <= 0.5:
                    grid, frame = zero, rotate
                else:
                    pose_angle = (angle % 360 + 180) % 360 - 180 + turn
                # 探索角でも残差を検証し、変位で誤った角度を補わせない。
                # Verify that the residual also supports the selected search angle.
                placed = scene_pts + (offset - translation) + basis @ grid.reshape(-1, 2)
                if recovery:
                    # S 字の低周波回転を姿勢に移した場合は、姿勢と残差を合わせて検証する。
                    # For a recovered warp, verify the combined pose and field on the scene.
                    placed += (points - pivot) @ (frame - rotate)
            shift, agreement = _normal_edge_offsets(scoring_field, placed, normals, window,
                                                    min_contrast, polarity, verify_scale)
            candidate, support = _normal_field_quality(shift, agreement, *quality_args, tolerance)
            accepted, score, fraction = candidate
            magnitude = float(np.linalg.norm(grid, axis=-1).max())
            if fitted:
                within_limits &= magnitude < max_displacement and _grid_slope(grid, spacing) < max_slope
            inside = np.all((placed >= 0) & (placed <= np.asarray(scoring_field[0].shape) - 1), axis=1)
            visible_ends = (True, True)
            if partial_rigid:
                ends = (_partial_rigid_ends(support, inside, longitudinal)
                        if rigid_score >= quality_args[-2] and fraction >= quality_args[-1] else None)
                accepted = ends is not None
                if accepted:
                    visible_ends = ends
            elif accepted:
                accepted, visible_ends = _visible_end_support(
                    scoring_field, placed, normals, support, bands, transverse, min_contrast, polarity,
                    max(3 * scale, max_displacement), verify_scale)
            if recovery:
                accepted &= within_limits and all(visible_ends) and fraction >= 0.94
            rigid = False
            evidence = 0.0
            if not fitted:
                rigid = (accepted and rigid_score >= max(0.9, quality_args[-2])
                         and np.mean(support & (np.abs(shift) <= 0.6 * verify_scale)) >= 0.95)
                if partial_rigid:
                    rigid = accepted
                elif rigid_evidence is not None:
                    raw, picture, taught, radius, model_pts, raw_contrast = rigid_evidence
                    pixels = (model_pts - pivot) @ rotate + translation
                    likeness, raw_support = _rigid_deformable_evidence(
                        raw, picture, taught, pixels, placed, normals, polarity, raw_contrast, radius)
                    combined = support | raw_support
                    if likeness >= 0.94 and (accepted or combined.mean() >= quality_args[-1]):
                        if not accepted:
                            support, fraction = combined, float(combined.mean())
                            accepted = True
                        evidence = likeness
                    rigid |= accepted
                if rigid:
                    evidence = max(evidence, score, rigid_score)
                    score = rigid_score
            missing_enclosed = accepted and _missing_enclosed_edges(scoring_field, placed, inside, support,
                                                                    enclosed, min_contrast)
            if missing_enclosed:
                # 一致する外縁が示す欠落は、同じ部品の弱い候補でも覆せない。
                # Keep the missing-edge evidence so a weaker pose of the same part cannot replace it.
                within_limits = rigid = False
                evidence = 0.0
            candidate = (accepted, score, fraction)
            if fitted and hit is not None and hit[0]["_rigid_evidence"]:
                if ((not within_limits and not missing_enclosed)
                        or score < hit[0]["_rigid_evidence"] + _RIGID_IMPROVEMENT):
                    continue
            if candidate > best:
                best = candidate
                if accepted:
                    total = np.asarray(basis.sum(axis=0)).ravel()
                    observed = basis.T @ support.astype(float)
                    supported = ((total > 0) & (observed >= 0.5 * total)).reshape(grid_shape)
                    partly_seen = not inside.all() or not all(visible_ends) or fraction < 0.9
                    pose = offset + center - pivot if origin is None else (origin - pivot) @ frame + offset
                    result = dict(found=True, row=float(pose[0]), col=float(pose[1]), angle=angle,
                                  pose_angle=float(pose_angle), grid_rows=rows, grid_cols=cols,
                                  displacement=grid, supported=supported, score=score,
                                  explained_fraction=fraction, missing_edge_fraction=1 - fraction,
                                  max_displacement=magnitude, _rigid_evidence=evidence,
                                  _missing_enclosed=missing_enclosed, _polarity=polarity,
                                  partly_seen=partly_seen, visible_ends=visible_ends)
                    footprint = placed[support] + shift[support, None] * normals[support]
                    hit = (result, footprint, within_limits)
            if rigid and evidence + _RIGID_IMPROVEMENT > 1:
                return best, hit
    return best, hit


def _distinct_deformable_hits(hits, span, max_matches):
    """同じ部品の候補を抑え、僅差の姿勢を示す / Suppress duplicate parts and flag close alternatives."""
    from scipy.spatial import cKDTree

    radius = max(1.0, span.max() / 200)
    def priority(item):
        hit = item[0]
        evidence = hit.get("_rigid_evidence", 0)
        return round(max(hit["score"], evidence + _RIGID_IMPROVEMENT if evidence else 0.0), 12)

    ranked = sorted(hits, key=priority, reverse=True)
    matches = []
    while ranked:
        hit, edges, valid = ranked.pop(0)
        lo, hi = edges.min(axis=0), edges.max(axis=0)
        tree = cKDTree(edges)
        ambiguous = False
        remaining = []
        for other, points, other_valid in ranked:
            if not valid and not hit.get("_missing_enclosed") and other_valid and other.get("_rigid_evidence", 0):
                # 飽和した変位で検証済みの剛体候補を捨てない。
                # A saturated warp cannot displace a verified rigid pose.
                remaining.append((other, points, other_valid))
                continue
            if np.any(points.max(axis=0) + radius < lo) or np.any(points.min(axis=0) - radius > hi):
                remaining.append((other, points, other_valid))
                continue
            distance, _ = tree.query(points, distance_upper_bound=radius)
            if np.count_nonzero(np.isfinite(distance)) < 0.7 * len(points):
                remaining.append((other, points, other_valid))
            elif other_valid and abs(max(hit["score"], hit.get("_rigid_evidence", 0))
                                     - max(other["score"], other.get("_rigid_evidence", 0))) <= 0.02:
                ambiguous |= other["angle"] != hit["angle"]
        ranked = remaining
        # 上限に達した最良候補を同じ縁の低順位候補で置き換えない。
        # Keep a lower-scored explanation of the same edges from replacing a saturated fit.
        if valid:
            match = dict(hit, ambiguous=ambiguous)
            match.pop("_rigid_evidence", None)
            match.pop("_missing_enclosed", None)
            matches.append(match)
    return sorted(matches, key=lambda hit: -hit["score"])[:max_matches]


def _deformable_roi(seeds, points, pivot, center, shape, padding):
    """候補の移動域とフィルター裾を切り出す / Crop with room for motion, verification and filter padding."""
    low, high = points.min(axis=0) - pivot, points.max(axis=0) - pivot
    corners = np.array([low, [low[0], high[1]], [high[0], low[1]], high])
    bounds = np.concatenate([corners @ rotate + place + pivot - center for (_, place, _, rotate), _, _ in seeds])
    pad = int(np.ceil(padding))
    start = np.maximum(0, np.floor(bounds.min(axis=0)).astype(int) - pad)
    stop = np.minimum(shape, np.ceil(bounds.max(axis=0)).astype(int) + pad + 1)
    return start, tuple(slice(a, b) for a, b in zip(start, stop))


def _partial_deformable_matches(seeds, fit_args, enclosed, span, max_matches):
    """変位を推定せずに部分的な姿勢を返す / Verify a partial placement with a zero field."""
    trials = (_refine_deformable_seed(seed, *fit_args, None, enclosed, partial_rigid=True) for seed in seeds)
    return _distinct_deformable_hits([hit for _, hit in trials if hit is not None], span, max_matches)


def _recover_deformable_hits(retry, fit_args, enclosed, edge_weight, cap, scale):
    """支持がある未検出候補を再初期化する / Reinitialize missed candidates with enough edge evidence."""
    near = []
    hits = []
    for _, seed in retry.values():
        quality, hit = _refine_deformable_seed(seed, *fit_args, None, enclosed, recovery=True, edge_weight=edge_weight)
        if hit is not None:
            hits.append(hit)
        elif quality[2] >= 0.35:
            near.append((quality[2], seed))
    if hits:
        return hits

    # 一部だけに合った剛体ピークの周囲で、強い縁を優先して対応を探し直す。
    # Reinitialize correspondences around the strongest seeds, favoring strong edges.
    step = max(1, min(6 * scale, 0.4 * cap))
    offsets = step * np.array([[0, 0], [-1, 0], [1, 0], [0, -1], [0, 1]])
    for _, (score, place, angle, rotate) in sorted(near, key=lambda item: -item[0])[:3]:
        for delta in offsets @ rotate:
            seed = (score, place + delta, angle, rotate)
            _, hit = _refine_deformable_seed(seed, *fit_args, None, enclosed, recovery=True,
                                              edge_weight=edge_weight, prefer_strength=True)
            if hit is not None:
                hits.append(hit)
    return hits


def _confirmation_contours(template, edge_mask, scale):
    """太い勾配帯が接する場合も穴を別にたどる / Trace apertures even when their Sobel bands touch."""
    from skimage.measure import find_contours

    # 輪郭の弧長を等間隔で測る。濃淡模様は元のエッジ成分でも検査する。
    # Sample by arc length. The trained edge components also cover grayscale features.
    near_edges = ndimage.maximum_filter(edge_mask, size=3)
    level = (template.min() + template.max()) / 2
    contours = []
    for contour in find_contours(template, level):
        distance = np.r_[0, np.cumsum(np.linalg.norm(np.diff(contour, axis=0), axis=1))]
        length = distance[-1]
        if length < 3:
            continue
        count = int(np.ceil(length / max(1, scale)))
        samples = (np.arange(count) + 0.5) * (length / count)
        points = np.column_stack([np.interp(samples, distance, axis) for axis in contour.T])
        trained = near_edges[tuple(np.rint(points).astype(int).T)]
        if trained.all():
            contours.append((points, length, np.array_equal(contour[0], contour[-1])))
    return sorted(contours, key=lambda item: -item[1])


def _deformable_frame(hit, pivot, center, origin):
    """報告された姿勢から写像の原点を得る / Get the mapping origin from the reported pose."""
    turn = np.deg2rad(hit["pose_angle"] % 360)
    c, s = np.cos(turn), np.sin(turn)
    rotate = np.array([[c, s], [-s, c]])
    position = np.array([hit["row"], hit["col"]])
    if origin is None:
        position += pivot - center
        origin = pivot
    return rotate, origin, position


def _placed_confirmation_edges(hit, points, normals, pivot, center, origin):
    """返した格子と姿勢で点と接線を写す / Map points and tangents through the actual returned field."""
    rotate, origin, position = _deformable_frame(hit, pivot, center, origin)
    placed = (points - origin) @ rotate + position
    tangents = normals[:, ::-1] * [-1, 1]
    direction = tangents @ rotate
    if hit["max_displacement"] > 0:
        rows, cols = hit["grid_rows"], hit["grid_cols"]
        lo, step = [rows[0], cols[0]], [rows[1] - rows[0], cols[1] - cols[0]]
        probes = np.stack((points, points - tangents, points + tangents))
        uv = ((probes - lo) / step).transpose(2, 0, 1)
        delta, before, after = np.stack([
            ndimage.map_coordinates(grid, uv, order=1, mode="nearest", prefilter=False)
            for grid in hit["displacement"].transpose(2, 0, 1)], axis=-1)
        placed += delta
        direction += (after - before) / 2
    direction /= np.maximum(np.linalg.norm(direction, axis=1, keepdims=True), 1e-12)
    return placed, direction[:, ::-1] * [1, -1]


def _confirmation_geometry(template, template_field, points, normals, edge_mask, scale):
    """教示側の輪郭と勾配を候補で共有する / Share the taught contour geometry across candidates."""
    contours = _confirmation_contours(template, edge_mask, scale)
    if contours:
        outlines = np.concatenate([arc for arc, _, _ in contours])
        dy = ndimage.map_coordinates(template_field[1], outlines.T, order=1, prefilter=False)
        dx = ndimage.map_coordinates(template_field[0], outlines.T, order=1, prefilter=False)
        directions = np.column_stack((dy, dx)) / np.maximum(np.hypot(dy, dx)[:, None], 1e-12)
        shift, _ = _normal_edge_offsets(template_field, outlines, directions, np.arange(-2, 3), 1e-9, 1)
        points = np.vstack((points, outlines + shift[:, None] * directions))
        normals = np.vstack((normals, directions))
    return contours, points, normals


def _unconfirmed_edge_parts(geometry, groups, votes, verify_scale, threshold):
    """成分と短い区間の支持を集計する / Summarize support by component and short stretch."""
    count = len(groups)
    contours, points, _ = geometry
    parts = []

    def record(samples, length, support):
        parts.append(dict(center=tuple(float(x) for x in samples.mean(axis=0)),
                          length=float(length), support=float(support)))

    # 主輪郭も穴も、全周と弧長窓の両方を検査する。 / Check both whole contours and sliding arc windows.
    start = count
    for index, (arc, length, closed) in enumerate(contours):
        support = votes[start:start + len(arc)]
        start += len(arc)
        width = min(len(arc), int(np.ceil(10 * verify_scale * len(arc) / length)))
        fraction = support.mean()
        if fraction < threshold and (index > 0 or fraction < 0.5 or width == len(arc)):
            record(arc, length, fraction)
            continue
        ring = np.r_[support, support[:width - 1]] if closed else support
        local = np.convolve(ring, np.full(width, 1 / width), mode="valid")
        # 隣接する不合格窓は最も支持の弱い区間で代表する。 / Report the weakest window in each failing run.
        failed = np.flatnonzero(local < threshold)
        if len(failed):
            if closed and failed[0] == 0 and failed[-1] == len(local) - 1 and len(failed) < len(local):
                gap = np.flatnonzero(np.diff(failed) > 1)[0] + 1
                failed = np.r_[failed[gap:], failed[:gap] + len(local)]
            for run in np.split(failed, np.flatnonzero(np.diff(failed) > 1) + 1):
                indices = run % len(local)
                index = indices[np.argmin(local[indices])]
                record(arc[(index + np.arange(width)) % len(arc)], width * length / len(arc), local[index])

    # 等高線で表せない濃淡成分も確認する。 / Include trained gradient components at other intensity levels.
    lengths = np.bincount(groups)
    fractions = np.bincount(groups, weights=votes[:count], minlength=len(lengths)) / np.maximum(lengths, 1)
    for label in np.flatnonzero((lengths > 0) & (fractions < threshold)):
        samples = points[:count][groups == label]
        # Sobel 帯の画素数を局所幅で割った弧長の近似。 / Estimate length from the trained band and its width.
        extent = np.ptp(samples, axis=0)
        record(samples, max(np.linalg.norm(extent), len(samples) / 3), fractions[label])
    return parts


def _deformable_confirmation(hit, scoring_field, geometry, groups, motion, min_contrast, pivot, center, origin):
    """探索時と同じ幾何の支持を検証する / Check geometric support for the existing pose selection rule."""
    cap, max_slope, scale = motion
    count = len(groups)
    contours, points, normals = geometry
    placed, facing = _placed_confirmation_edges(hit, points, normals, pivot, center, origin)
    verify_scale = max(1.0, 0.8 * scale)
    shift, agreement, strength = _normal_edge_offsets(
        scoring_field, placed, facing, _normal_window(2 * verify_scale, verify_scale),
        min_contrast, hit["_polarity"], verify_scale, measure_strength=True)
    inside = np.all((placed >= 0) & (placed <= np.asarray(scoring_field[0].shape) - 1), axis=1)
    votes = inside & (agreement > 0) & (np.abs(shift) <= 1.45 * verify_scale)
    parts = _unconfirmed_edge_parts(geometry, groups, votes, verify_scale, 0.88)
    outline_error = 0.0
    if contours:
        outline = slice(count, count + len(contours[0][0]))
        residual = np.where(agreement[outline] > 0, np.abs(shift[outline]), 2 * verify_scale)
        outline_error = float(np.sqrt(np.mean(np.minimum(residual, 2 * verify_scale)**2)))

    field_confirmed = False
    if not parts and inside[count:].all() and all(hit["visible_ends"]):
        basis, spacing = _deformation_basis(points[:count], hit["grid_rows"], hit["grid_cols"])
        total = np.asarray(basis.sum(axis=0)).ravel()
        observed = basis.T @ votes[:count]
        # 期待する縁がある節点すべてで局所支持を確認する。 / Require local support wherever the grid sees taught edges.
        occupied = total >= 1
        strips = occupied.reshape(hit["supported"].shape)
        covered = (strips.any(axis=0).all() and strips.any(axis=1).all()
                   and np.all(observed[occupied] >= 0.80 * total[occupied]))
        grid = hit["displacement"]
        motion_clear = (not hit["max_displacement"] or
                        (hit["max_displacement"] < 0.9 * cap and _grid_slope(grid, spacing) < 0.9 * max_slope))
        field_confirmed = bool(covered and motion_clear)
    confirmation = dict(unconfirmed_parts=parts, field_confirmed=field_confirmed)
    return confirmation, outline_error, (placed, facing, shift, votes, strength)


def _weak_deformable_edges(template_field, geometry, groups, votes, strength, scale):
    """教示時の勾配で正規化し、周囲と比較する / Compare the scene-to-template contrast ratio with nearby edges."""
    contours, points, _ = geometry
    count = len(groups)
    taught = ndimage.map_coordinates(template_field[2], points.T, order=1, mode="nearest", prefilter=False)
    reliable = votes & (taught > 1e-9)
    ratio = np.divide(strength, taught, out=np.zeros_like(strength), where=reliable)
    exterior = slice(count, count + len(contours[0][0])) if contours else slice(count)
    outer = reliable[exterior]
    pool = ratio[exterior][outer] if outer.any() else ratio[reliable]
    if not pool.size:
        return []
    typical = np.median(pool)
    weak = reliable & (ratio < 0.65 * typical)
    if contours:
        direction = int(np.argmax(np.ptp(points[exterior], axis=0)))
        along = points[exterior, direction][outer]
        start = exterior.stop
        for arc, _, _ in contours[1:]:
            low, high = arc[:, direction].min(), arc[:, direction].max()
            padding = max(high - low, 10 * scale)
            near = (along >= low - padding) & (along <= high + padding)
            reference = np.median(pool[near]) if np.count_nonzero(near) >= 10 else typical
            segment = slice(start, start + len(arc))
            weak[segment] = reliable[segment] & (ratio[segment] < 0.65 * reference)
            start = segment.stop
    if not weak.any():
        return []
    parts = _unconfirmed_edge_parts(geometry, groups, ~weak, scale, 0.5)
    for part in parts:
        part["reason"] = "low_contrast"
    return parts


def _closed_contour_departures(hit, scoring_field, geometry, count, evidence, scale, min_contrast, frame):
    """内周を除いた滑らかな場からの法線差 / Measure normal departures from a smooth field fitted to the exterior."""
    contours, points, _ = geometry
    if len(contours) < 2 or not contours[0][2]:
        return []
    outer = contours[0][0]
    outline = slice(count, count + len(outer))
    placed, facing, shift, votes, _ = evidence
    keep = votes[outline]
    if np.count_nonzero(keep) < max(12, 0.75 * len(outer)):
        return []
    lo, hi = outer.min(axis=0), outer.max(axis=0)
    if np.any(hi - lo < 2):
        return []
    from skimage.measure import points_in_poly

    contained = points_in_poly(np.array([arc.mean(axis=0) for arc, _, _ in contours[1:]]), outer)
    if not any(inside and closed for inside, (_, _, closed) in zip(contained, contours[1:])):
        return []
    rotate, origin, position = frame
    arc_points = points[count:]
    rigid = (arc_points - origin) @ rotate + position
    y, x = ((arc_points - (lo + hi) / 2) / ((hi - lo) / 2)).T
    terms = np.column_stack((np.ones_like(x), y, x, y*y, y*x, x*x))
    normals = facing[outline][keep]
    design = (terms[:len(outer)][keep, :, None] * normals[:, None, :]).reshape(len(normals), -1)
    offset = placed[outline][keep] - rigid[:len(outer)][keep]
    motion = (offset * normals).sum(axis=1) + shift[outline][keep]
    coeff = np.linalg.lstsq(design, motion, rcond=0.05)[0]
    error = np.abs(design @ coeff - motion)
    tolerance = max(1.45 * scale, 2 * float(np.quantile(error, 0.8)))
    smooth = rigid + terms @ coeff.reshape(-1, 2)
    departures = []
    start = len(outer)
    for inside, (arc, length, closed) in zip(contained, contours[1:]):
        end = start + len(arc)
        if inside and closed and np.all(arc.min(axis=0) > lo) and np.all(arc.max(axis=0) < hi):
            radius = np.clip(0.5 * np.ptp(arc, axis=0).min(), 3 * scale, 12 * scale)
            offset, agreement = _normal_edge_offsets(
                scoring_field, smooth[start:end], facing[count + start:count + end],
                _normal_window(radius, scale), min_contrast, hit["_polarity"], scale)
            observed = (agreement > 0) & (np.abs(offset) <= radius)
            if np.count_nonzero(observed) >= max(6, 0.75 * len(arc)):
                departure = float(np.quantile(np.abs(offset[observed]), 0.8))
                if departure > tolerance:
                    departures.append(dict(center=tuple(float(x) for x in arc.mean(axis=0)), length=float(length),
                                           departure_px=departure, tolerance_px=tolerance))
        start = end
    return departures


def _deformable_match_reasons(hit):
    """確認できない縁・曲がり・向きの理由。 / Reasons for unconfirmed edges, bend or direction."""
    from reasons import _reason

    found = []
    if not hit["trained_edges_confirmed"]:
        for code, faint in (("taught_edge_unseen", False), ("taught_edge_faint", True)):
            parts = [p for p in hit["unconfirmed_parts"] if (p.get("reason") == "low_contrast") == faint]
            if parts:
                found.append(_reason(code, "trained_edges_confirmed", count=len(parts),
                                    where=max(parts, key=lambda p: p["length"])["center"]))
    if not hit["field_confirmed"]:
        found.append(_reason("bend_unproven", "field_confirmed"))
    if hit["ambiguous"]:
        found.append(_reason("rival_pose", "ambiguous"))
    return found


def _deformable_miss(result):
    """見つからなかった結果に理由を付ける。 / Add the reason to a miss."""
    from reasons import _reason

    result["reasons"] = [_reason("no_match", "found", score=float(result["score"]))]
    return result


def find_deformable_shape_model(model, image, *, angles=None, max_displacement=None,
                                max_slope=0.25, min_score=0.5, min_explained=0.55, max_matches=1,
                                grid_pitch=None, smooth_sigma=None):
    """``found`` は姿勢候補、``trained_edges_confirmed`` は教示した縁の確認を示す。他の差は残りうる。

    ``found`` reports a pose candidate. ``trained_edges_confirmed`` means every
    trained edge was seen within the local checks. Other differences can still be present.
    どちらを使うか: 曲がりの小さい物の画素ごとのずれだけが欲しい時は ``find_local_deformable_model``。
    Which to use: take ``find_local_deformable_model`` for only the shift of each pixel of a part that is hardly bent.

    This step checks the trained edges only. To see an extra hole, a plug or a small dent,
    straighten the picture with ``rectify_deformable_shape_match`` and compare it with a good part.
    Differences of 1 to 2 px cannot be told apart.
    確かめるのは教えた縁だけ。余分な穴・栓・小さなつぶれは、``rectify_deformable_shape_match`` で
    まっすぐに戻した絵を良品と比べて見る。1〜2 px の差は見分けられない。

    Parameters
    ----------
    model : dict
        ``create_shape_model`` result with its template, including saved tables.
        テンプレートつきの形状モデル。保存した表も可。
    image : array-like
        Finite 2-D grayscale image in [0, 1]. Fill masked pixels explicitly.
        有限な [0, 1] の濃淡画像。マスクされた画素は明示的な値で埋める。
    angles : sequence of float or None
        Rigid search angles in degrees, counterclockwise like ``find_shape_model``.
        ``None`` searches zero only. / 剛体探索角度（反時計回りの度）。既定は 0 度。
    max_displacement : float or None
        Displacement cap in pixels. The default is 8% of the longest model-edge
        span. An explicit cap is in [0, 64] pixels. Zero disables fitting.
        変位の上限。既定はモデルの縁の最長幅の 8%。明示値は [0, 64] px。0 で変位推定を無効にする。
    max_slope : float
        Limit in [0, 1] on the vector change per pixel between adjacent nodes.
        Zero disables fitting. / 隣接格子点間の変位差の上限 [px/px]。0 で変位推定を無効にする。
    min_score, min_explained : float
        Acceptance thresholds in [0, 1], for average edge agreement and the
        fraction of model points with supporting edges. / 一致度と点の支持率の下限。
    max_matches : int
        Maximum number of distinct parts to return. The default is one.
        返す部品数の上限。既定は一つ。
    grid_pitch, smooth_sigma : float or None
        Target node pitch (at least 1 px) and Gaussian smoothing sigma for
        fitting ([0, 64] px). The defaults are 15% and about 0.5% of the
        longest model-edge span, respectively. The sampling floor for the
        default sigma is 0.65 px.
        格子の目標間隔 (1 px 以上) と変位推定のガウス平滑化 σ ([0, 64] px)。
        既定は最長幅の 15% と約 0.5%。既定の σ は 0.65 px 以上。

    Returns
    -------
    dict
        ``row``, ``col`` and ``pose_angle`` give the rigid pose (including any
        taught origin). ``angle`` is the selected search angle. The pose absorbs
        the best rigid motion of the fitted field, weighted by central edge
        support. When translation alone follows the supported warp within half
        a pixel, the fit keeps the search angle and a zero field. ``grid_rows`` and ``grid_cols``
        are increasing template pixel coordinates. Bilinearly interpolate
        ``displacement[i, j] = (drow, dcol)`` on those axes and add it in scene
        pixels after applying the rigid pose with ``pose_angle``.
        With a taught origin, rotate offsets about that origin before adding the
        reported position. Otherwise, rotate about ``(shape - 1)/2``, subtract
        ``shape//2`` in the rotated template canvas and then add the position.
        ``max_displacement`` is the largest grid-vector norm. The ``score`` is
        the rigid score for a retained rigid pose or the verified edge agreement
        for a fit. ``explained_fraction`` is the share of model edge points with
        support. ``missing_edge_fraction`` is its complement. Missing, weak or
        misaligned edges contribute zero to the fit. A rigid match has a zero field.
        ``supported`` is a boolean array on the displacement grid. A false node
        indicates that its displacement relies on regularization. Interpolating
        through such a node also uses an unsupported estimate.
        ``visible_ends`` flags the ends in increasing template coordinates along
        the longest edge span. ``partly_seen`` is true if the frame clips model
        edges, an end is inferred hidden or fewer than 90% of model points have
        support. Unsupported points can arise from occlusion, absent features or
        weak agreement.
        ``trained_edges_confirmed`` requires at least 88% local edge support on each
        trained component, including hole and slot contours and sliding outline
        stretches. The outline windows span about 10 pixels at the reference
        resolution and grow with the verification scale. A sample must lie in
        the image and have a nearby, similarly oriented edge with the requested
        polarity. A component or stretch also fails if a majority of its samples
        have less than 65% of the surrounding scene-to-template contrast ratio.
        ``unconfirmed_parts`` reports weak components or stretches as
        dictionaries with ``center`` (template row, column), estimated ``length``
        in template pixels and ``support`` in [0, 1]. Entries with
        ``reason="low_contrast"`` give the fraction without a measured contrast shortfall.
        ``shape_departures`` reports ``center``, ``length``, ``departure_px`` and
        ``tolerance_px`` for closed inner contours with enough visible edge samples.
        The departure is the 80th percentile of absolute normal offsets from a
        quadratic motion estimated on the main exterior without the inner contour.
        The tolerance is the larger of the local edge tolerance (1.45 px at reference
        resolution) and twice the exterior's 80th-percentile residual. The check needs
        at least 75% of the inner contour samples to have corresponding nearby edges.
        ``field_confirmed`` requires geometric support distributed across grid nodes
        with taught edges. A fitted field must stay below 90% of both motion limits.
        ``matches`` contains the distinct candidates, best score first. The top-level
        pose, field and confirmation flags describe the first match. Suppression uses shared
        supporting scene edges. ``ambiguous`` flags a different search angle
        within 0.02 of the score on the same edges. If ``found`` is false, ``matches`` is empty
        and pose, grids, displacement, ``supported``, ``visible_ends``,
        ``missing_edge_fraction`` and maximum are ``None``. Both confirmation
        flags are false and ``unconfirmed_parts`` and ``shape_departures`` are empty on a miss.
        ``angle`` は探索角。中心付近の支持を重みとして剛体成分を ``row``, ``col``,
        ``pose_angle`` に移し、この姿勢に画像座標の残差変位を加える。半画素以内で平行移動が
        一致する場合は探索角と零変位を返す。剛体候補では元の剛体スコアを返す。
        ``explained_fraction`` は支持されたモデル点の割合、``missing_edge_fraction`` はその補数。
        ``supported`` が偽の格子点は正則化による推定値。
        ``visible_ends`` はモデル長手方向の両端の可視性。画面端での切れ、端の遮蔽推定、支持率 90% 未満の
        いずれかで ``partly_seen`` が真。遮蔽、特徴の欠落、低い一致度はいずれも支持率を下げる。
        ``trained_edges_confirmed`` は穴や長穴を含む教示成分と、外周の短い各区間で局所支持率が 88% 以上の場合に真。
        外周は基準解像度で約 10 px の区間を順に検査し、検証尺度に応じて区間を広げる。
        教示時に対するコントラスト比が周囲の 65% 未満の標本が過半数を占める区間も不合格。他の差は残りうる。
        ``unconfirmed_parts`` は支持不足箇所の ``center`` (テンプレートの行、列)、
        ``length`` (テンプレート px の推定長)、``support`` ([0, 1]) を返す。
        ``reason="low_contrast"`` の支持率はコントラスト低下が観測されなかった標本の割合。
        ``shape_departures`` は主外周から推定した二次変位で説明できない閉じた内周の中心、長さ、
        法線差の絶対値の 80 パーセンタイル ``departure_px`` と許容値 ``tolerance_px`` を返す。
        許容値は局所許容値 (基準解像度で 1.45 px) と外周残差の 80 パーセンタイルの 2 倍の大きい方。
        内周の標本の少なくとも 75% に近傍で対応する縁が必要。
        ``field_confirmed`` には教示の縁を持つ格子点への分散した幾何の支持が必要。推定変位と勾配は各上限の 90% 未満。
        ``matches`` は候補ごとに一つでスコア順。代表姿勢・格子・確認結果は先頭候補のもの。
        同じ画像の縁を説明する別角度とのスコア差が 0.02 以下なら ``ambiguous`` が真。
        未検出時は両フラグが偽、``matches``、``unconfirmed_parts``、``shape_departures`` は空。

    Raises
    ------
    ValueError
        Malformed model, image or settings. / 入力または設定が不正。

    Notes
    -----
    Scale is fixed. Blur and subpixel changes limit the visible evidence.
    Use ``rectify_deformable_shape_match`` and compare intensities in the template frame
    to inspect additional marks or other changes outside the trained edge checks.
    On the same scene edges, routine fits compete with a verified rigid pose
    plus a 0.03 score margin. A recovered fit can also replace the rigid pose
    when the outline residual improves and the field is confirmed. Rigid verification
    can use the original image gradients and the smoothed intensity pattern for fine texture.
    A rigid pose can be reported for a clipped part or one with a hidden end.
    Fitting requires support at each visible end and major connected edges.
    A large enclosed edge component with almost no support is rejected when
    the surrounding outline remains visible. A fit at the displacement or slope
    limit is refused. The bounds apply to the fitted grid vectors. On retry, the
    combined pose and field must explain at least 94% of edge points. Edges
    constrain normal motion. Tangential motion and gaps in edge support depend on regularization.
    倍率は固定。ぼけや画素未満の変化は観測できる証拠を制限する。教示した縁以外の変化には
    ``rectify_deformable_shape_match`` で教示座標に戻した画像の濃淡を比較する。
    同じ画像の縁では、通常の変位推定は検証済みの剛体スコアに 0.03 を加えて比較する。
    再試行で外周残差が改善して変位が確認できた場合も優先する。細かい模様の剛体照合は元の勾配と平滑化した濃淡でも
    検証する。端の遮蔽や画面端で切れた部品も剛体姿勢を返しうる。変位推定には可視端と主な連結エッジ成分の支持が必要。
    外縁に支持があり、囲まれた大きな成分の
    支持がほぼない候補は棄却する。上限に達した格子の変位または勾配は棄却する。再試行では姿勢と
    変位を合わせた支持率が 94% 以上必要。接線方向の変位は特に正則化に依存する。

    In a synthetic sweep at the true search angle, all 12 parts were located
    at nominal S-bend amplitudes of 3%, 4.5% and 6% of part length, and all 12
    missed at 7.5%. In a separate two-part test at a measured 7.42–7.45% of
    model-edge span, the true angle alone missed both. Sampling 11 angles in
    3-degree steps around it recovered both. / 合成した 12 部品では、真の角度だけで
    長さの 3%、4.5%、6% の公称 S 字振幅で全数を検出し、7.5% で全数を見失った。
    別の 2 部品では、縁の最長幅の 7.42–7.45% の実測変位で真の角度だけでは両方とも未検出。
    真の角度の周囲を 3 度刻みで 11 角度探索すると両方を検出した。

    ``reasons`` は決まらなかった答えの理由の並びで、全部決まれば空。``fullseye.explain_result(result)`` で文になる。
    ``reasons`` lists why an answer is undecided and is empty when nothing is left open.
    ``fullseye.explain_result(result, lang="en")`` puts it into words.

    変位前の基準は回転後のテンプレートの整数中心(既定原点)。
    The default reference before refinement is the integer centre of the rotated template canvas.
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    """
    from argcheck import integer_in_open

    op = "find_deformable_shape_model"
    max_matches = integer_in_open(max_matches, op, "max_matches", 1)
    if max_displacement is not None:
        max_displacement = _deformable_number(max_displacement, "max_displacement", lo=0, hi=64)
    if grid_pitch is not None:
        grid_pitch = _deformable_number(grid_pitch, "grid_pitch", lo=1)
    if smooth_sigma is not None:
        smooth_sigma = _deformable_number(smooth_sigma, "smooth_sigma", lo=0, hi=64)
    max_slope = _deformable_number(max_slope, "max_slope", lo=0, hi=1)
    min_score = _deformable_number(min_score, "min_score", lo=0, hi=1)
    min_explained = _deformable_number(min_explained, "min_explained", lo=0, hi=1)
    allow_flat = angles is None
    model, img, angles, origin = _deformable_inputs(model, image, angles)
    result = dict(found=False, row=None, col=None, angle=None, pose_angle=None, grid_rows=None, grid_cols=None,
                  displacement=None, supported=None, score=0.0, explained_fraction=0.0,
                  missing_edge_fraction=None,
                  max_displacement=None, partly_seen=False, visible_ends=None, ambiguous=False, matches=[],
                  trained_edges_confirmed=False, field_confirmed=False, unconfirmed_parts=[], shape_departures=[])
    model_pts, model_normals = model["pts"], model["grad"]
    template = model["template"]
    if len(model_pts) < 3:
        return _deformable_miss(result)
    edge_mask = np.zeros(template.shape, dtype=bool)
    edge_mask[tuple(model_pts.T)] = True
    components = ndimage.label(edge_mask, structure=np.ones((3, 3), dtype=bool))[0]
    groups = components[tuple(model_pts.T)]
    counts = np.bincount(groups)
    quality_args = (groups, counts, min_score, min_explained)
    size = np.ptp(model_pts, axis=0).max()
    if size < 1:
        return _deformable_miss(result)
    scale = max(0.65, size / 200)
    cap = size * 0.08 if max_displacement is None else max_displacement
    pitch = size * 0.15 if grid_pitch is None else grid_pitch
    sigma = max(0.65, (size - 2) / 200) if smooth_sigma is None else smooth_sigma
    # 太い Sobel エッジを、点数を保ったまま法線上の稜線に寄せる。
    # Reference each pixel of a thick Sobel edge to its normal ridge, preserving the point count.
    smoothed_template = ndimage.gaussian_filter(template, 1.0)
    template_field = _grad_field(smoothed_template)
    offset, _ = _normal_edge_offsets(template_field, model_pts, model_normals,
                                     np.arange(-4, 5), 1e-9, 1)
    points = model_pts + model_normals * offset[:, None]
    axes = []
    for axis, size in enumerate(template.shape):
        lo = max(0.0, points[:, axis].min())
        hi = min(size - 1.0, points[:, axis].max())
        if hi - lo < 1:
            return _deformable_miss(result)
        axes.append(np.linspace(lo, hi, min(9, int(np.ceil((hi - lo) / pitch)) + 1)))
    span = np.ptp(points, axis=0)
    longitudinal = points[:, int(np.argmax(span))]
    bands = np.searchsorted(np.linspace(longitudinal.min(), longitudinal.max(), 6)[1:-1], longitudinal)
    longitudinal = (longitudinal - (longitudinal.min() + longitudinal.max()) / 2) / span.max()
    enclosed = _enclosed_edge_components(points, groups, counts, longitudinal)
    center = np.asarray(template.shape) // 2
    pivot = (np.asarray(template.shape) - 1) * 0.5
    min_contrast = max(0.16, 0.4 * model["min_contrast"])
    fit_contrast = min_contrast / max(1, sigma)
    polarities = {"use_polarity": (1,), "ignore_global_polarity": (1, -1), "ignore_local_polarity": (0,)}
    motion = (cap, max_slope, scale)
    radius = np.clip(1.6 * scale, 2, 4)
    probes = points[:, :, None] + model_normals[:, :, None] * np.array([-radius, radius])
    taught = ndimage.map_coordinates(smoothed_template, probes.transpose(1, 0, 2),
                                    order=1, mode="nearest", prefilter=False)
    search = _deformable_seeds(model, img, angles, pivot, span, max_matches, min_score, allow_flat)
    first = next(search, None)
    clipped_only = first is None
    if clipped_only:
        search = _clipped_deformable_seeds(model, img, angles, pivot, span, max_matches, min_score, min_contrast)
        first = next(search, None)
        if first is None:
            return _deformable_miss(result)
    (_, place, angle, _), legacy, _ = first
    exact = False
    if max_matches == len(angles) == 1 and legacy and angle % 360 == 0:
        r, c = place - center
        h, w = template.shape
        exact = r >= 0 and c >= 0 and np.array_equal(img[r:r + h, c:c + w], template)
    if exact:
        # 画素が等しい剛体候補には変位推定も広い探索窓も不要。
        # An exact rigid copy needs only local verification.
        search.close()
        seeds = [first]
        motion = (0, 0, scale)
        padding = 8 * max(scale, 1)
    else:
        seeds = [first, *search]
        # 再中心化と端の探索窓も含める / Include recentering and the wider end search.
        padding = 5 * cap + 2 * np.linalg.norm(points - pivot, axis=1).max() + 8 * max(scale, sigma, 1)
    start, roi = _deformable_roi(seeds, points, pivot, center, img.shape, padding)
    picture = ndimage.gaussian_filter(img[roi], 1.0)
    scoring_field = _grad_field(picture)
    field = scoring_field
    if not exact and not clipped_only and cap and max_slope and sigma != 1:
        field = _grad_field(ndimage.gaussian_filter(img[roi], sigma))
    raw = tuple(values[roi] for values in seeds[0][2])
    fit_args = (field, scoring_field, points, model_normals, axes, bands, quality_args, motion, min_contrast,
                fit_contrast, polarities[model["metric"]], pivot, center, origin, longitudinal)
    hits = []
    retry = {}
    rigid_seeds = []
    best_miss = (False, 0.0, 0.0)
    raw_contrast = max(1e-9, model["min_contrast"]) if exact else min_contrast
    if clipped_only:
        local = ((score, place - start, angle, rotate) for (score, place, angle, rotate), _, _ in seeds)
        matches = _partial_deformable_matches(local, fit_args, enclosed, span, max_matches)
    else:
        for (score, place, angle, rotate), legacy, _ in seeds:
            seed = (score, place - start, angle, rotate)
            if legacy:
                rigid_seeds.append(seed)
            rigid_evidence = (raw, picture, taught, radius, model_pts, raw_contrast) if legacy else None
            quality, hit = _refine_deformable_seed(seed, *fit_args, rigid_evidence, enclosed)
            best_miss = max(best_miss, (False, *quality[1:]))
            if hit is not None:
                hits.append(hit)
            if not exact and cap and max_slope and (hit is None or not hit[2]):
                evidence = max(score, quality[1])
                if evidence >= 0.12 and evidence > retry.get(angle, (0.0, None))[0]:
                    retry[angle] = (evidence, seed)
        matches = _distinct_deformable_hits(hits, span, max_matches)
    if not matches and retry:
        # 低コントラストの模様より明瞭な縁を重くし、探索角とは別に合成した姿勢も検証する。
        # Weight prominent edges on retry and verify the combined pose and deformation.
        strength = ndimage.map_coordinates(template_field[2], points.T, order=1, prefilter=False)
        edge_weight = np.clip(strength / max(strength.max(), 1e-12), 0.2, 1)
        recovered = _recover_deformable_hits(retry, fit_args, enclosed, edge_weight, cap, scale)
        matches = _distinct_deformable_hits(recovered, span, max_matches)
    if not matches and rigid_seeds:
        matches = _partial_deformable_matches(rigid_seeds, fit_args, enclosed, span, max_matches)
    if not matches and not clipped_only:
        clipped = list(_clipped_deformable_seeds(model, img, angles, pivot, span, max_matches, min_score, min_contrast))
        if clipped:
            start, roi = _deformable_roi(clipped, points, pivot, center, img.shape, 8 * max(scale, 1))
            scoring_field = _grad_field(ndimage.gaussian_filter(img[roi], 1.0))
            local = ((score, place - start, angle, rotate) for (score, place, angle, rotate), _, _ in clipped)
            matches = _partial_deformable_matches(local, (scoring_field, scoring_field, *fit_args[2:]),
                                                 enclosed, span, max_matches)
    if matches:
        geometry = None
        for index, hit in enumerate(matches):
            if exact and hit["explained_fraction"] == 1:
                support = hit["supported"]
                covered = bool(support.any(axis=0).all() and support.any(axis=1).all())
                confirmation = dict(trained_edges_confirmed=True, field_confirmed=covered,
                                    unconfirmed_parts=[], shape_departures=[])
            else:
                if geometry is None:
                    geometry = _confirmation_geometry(template, template_field, points, model_normals, edge_mask, scale)
                args = (scoring_field, geometry, groups, motion, min_contrast, pivot, center, origin)
                confirmation, error, evidence = _deformable_confirmation(hit, *args)
                # 剛体スコアが高くても、外周のずれを変位推定で改善できる場合がある。
                # A high rigid score can conceal coherent motion visible on the outline.
                if (cap and max_slope and not hit["max_displacement"] and all(hit["visible_ends"])
                        and error >= 0.75 * max(1, 0.8 * scale)):
                    angle = hit["angle"]
                    turn = np.deg2rad(angle % 360)
                    c, s = np.cos(turn), np.sin(turn)
                    rotate = np.array([[c, s], [-s, c]])
                    place = np.array([hit["row"], hit["col"]])
                    if origin is not None:
                        place += center - pivot - (origin - pivot) @ rotate
                    _, recovered = _refine_deformable_seed((hit["score"], place, angle, rotate), *fit_args,
                                                           None, enclosed, recovery=True)
                    if recovered is not None and recovered[2]:
                        candidate = recovered[0]
                        checked, fitted_error, fitted_evidence = _deformable_confirmation(candidate, *args)
                        if checked["field_confirmed"] and fitted_error <= 0.65 * error:
                            hit = _distinct_deformable_hits([recovered], span, 1)[0]
                            hit["ambiguous"] = matches[index]["ambiguous"]
                            matches[index], confirmation, evidence = hit, checked, fitted_evidence
                # コントラストと形状差は確定した候補だけに添える / Report contrast and shape evidence after pose selection.
                verify_scale = max(1.0, 0.8 * scale)
                *_, votes, strength = evidence
                parts = confirmation["unconfirmed_parts"]
                parts.extend(_weak_deformable_edges(template_field, geometry, groups, votes, strength, verify_scale))
                confirmation["trained_edges_confirmed"] = not parts
                confirmation["shape_departures"] = _closed_contour_departures(
                    hit, scoring_field, geometry, len(groups), evidence, verify_scale, min_contrast,
                    _deformable_frame(hit, pivot, center, origin))
            hit.update(confirmation)
            hit["reasons"] = _deformable_match_reasons(hit)
            hit.pop("_polarity")
            hit["row"] += float(start[0])
            hit["col"] += float(start[1])
        matches.sort(key=lambda hit: -hit["score"])
        result.update(matches[0], matches=matches)
    else:
        result.update(score=best_miss[1], explained_fraction=best_miss[2])
        return _deformable_miss(result)
    return result


def _deformable_mask(value, shape, name):
    """画素や格子のマスクを検証する / Validate pixel or grid masks, including saved boolean lists."""
    from arrayform import refuse_masked

    refuse_masked(value, name)
    mask = np.asarray(value)
    if mask.shape != shape or mask.dtype.kind != "b":
        raise ValueError(f"{name} must be a boolean array with shape {shape}")
    return mask


def rectify_deformable_shape_match(model, image, match, *, scene_valid=None):
    """変形照合を教示画像の座標に戻し、画素の可視性と格子の支持を示す。

    Sample a deformable match in template coordinates and return visibility and field support masks.

    Parameters
    ----------
    model : dict
        The shape model used for the match, with its original template and origin.
        照合に使用した、元のテンプレートと原点を持つモデル。
    image : array-like
        The scene image used for the match, finite 2-D grayscale in [0, 1].
        照合に使用した、有限な [0, 1] の二次元濃淡画像。
    match : dict
        The result of ``find_deformable_shape_model`` or one entry in its ``matches``.
        照合結果の表、または ``matches`` の候補一件。保存した表も可。
    scene_valid : array-like of bool or None
        True for scene pixels available to sample. Supply this mask for known occluders.
        参照可能な入力画素が真。既知の遮蔽物はここで除く。

    Returns
    -------
    dict
        ``image`` is the bilinearly sampled scene, in the template's shape and scale.
        ``unseen`` marks positions outside the scene or using an invalid scene pixel
        with nonzero weight. These positions have value zero in ``image``. ``unsupported``
        marks locations whose bilinear field estimate uses an unsupported node or
        clamps a nonzero field outside its grid. A zero field uses the pose outside the grid.
        ``valid`` is true where both masks are false. For a miss the image is zero,
        both masks are true, and ``valid`` is false everywhere.
        ``image`` は教示画像と同じ形・濃淡尺度で双線形補間した入力像。``unseen`` は画面外か無効な入力画素が
        補間に寄与した場所で真、その画素値は零。``unsupported`` は支持されない節点が寄与したか、
        格子外で非零の場を端の値に固定した場所で真。零変位の場合は格子外でも姿勢を使う。
        ``valid`` は両マスクが偽の場所。未検出時は画像が零、両マスクが真、``valid`` はすべて偽。

    Raises
    ------
    ValueError
        Invalid model, image, match, or mask. / モデル、画像、照合結果、マスクに不正な入力。

    Notes
    -----
    The masks describe sampling and node support. Interior occlusion requires scene
    visibility information. Tangential motion between edges can rely on regularization
    even where the mask permits sampling. See the match's ``field_confirmed`` for the
    whole-field check and ``shape_departures`` for evidence of local deviations.
    マスクは標本の可視性と節点の支持を表す。内部の遮蔽には入力の可視情報が必要。
    有効画素でも縁の間の接線変位は正則化に依存しうる。場全体は ``field_confirmed``、
    局所のずれは ``shape_departures`` を参照する。
    """
    model, img, _, origin = _deformable_inputs(model, image, None)
    shape = model["shape"]
    if scene_valid is not None:
        scene_valid = _deformable_mask(scene_valid, img.shape, "scene_valid")
    if not isinstance(match, dict) or not isinstance(match.get("found"), (bool, np.bool_)):
        raise ValueError("match must be a deformable match table with a boolean found flag")
    if not match["found"]:
        return dict(image=np.zeros(shape), unseen=np.ones(shape, bool), unsupported=np.ones(shape, bool),
                    valid=np.zeros(shape, bool))
    keys = {"row", "col", "pose_angle", "grid_rows", "grid_cols", "displacement", "supported"}
    if not keys <= match.keys():
        raise ValueError("match must include a pose, displacement grid and support mask")
    pose = {name: _deformable_number(match[name], name, op="rectify_deformable_shape_match")
            for name in ("row", "col", "pose_angle")}
    axes = [_deformable_array(match[name], name) for name in ("grid_rows", "grid_cols")]
    for axis, size in zip(axes, shape):
        if axis.ndim != 1 or len(axis) < 2 or axis[0] < 0 or axis[-1] > size - 1 or np.any(np.diff(axis) <= 0):
            raise ValueError("grid axes must be increasing vectors within the template, with at least two nodes")
    grid_shape = tuple(map(len, axes))
    grid = _deformable_array(match["displacement"], "displacement")
    if grid.shape != (*grid_shape, 2):
        raise ValueError("displacement must contain a (drow, dcol) pair for every grid node")
    supported = _deformable_mask(match["supported"], grid_shape, "supported")
    rows, cols = [np.arange(size, dtype=float) for size in shape]
    coords = np.stack(np.meshgrid(rows, cols, indexing="ij"), axis=-1)
    rotate, pivot, position = _deformable_frame(pose, (np.asarray(shape) - 1) / 2, np.asarray(shape) // 2, origin)
    scene = (coords - pivot) @ rotate + position
    uv = np.meshgrid(*(np.interp(axis, nodes, np.arange(len(nodes))) for axis, nodes in zip((rows, cols), axes)),
                     indexing="ij")
    unsupported = ndimage.map_coordinates((~supported).astype(float), uv, order=1, mode="nearest",
                                            prefilter=False) > 0
    if np.any(grid):
        scene += np.stack([ndimage.map_coordinates(channel, uv, order=1, mode="nearest", prefilter=False)
                           for channel in grid.transpose(2, 0, 1)], axis=-1)
        outside = ((rows < axes[0][0]) | (rows > axes[0][-1]))[:, None] | (
            (cols < axes[1][0]) | (cols > axes[1][-1]))[None, :]
        unsupported |= outside
    last = np.asarray(img.shape) - 1
    # 直角の回転などで境界から丸め誤差だけ外れた座標を許す。
    # Allow a rounding error at the image boundary, for example after a right-angle rotation.
    eps = 16 * np.finfo(float).eps * max(*shape, *img.shape)
    unseen = np.any((scene < -eps) | (scene > last + eps) | ~np.isfinite(scene), axis=-1)
    sample = np.clip(np.where(unseen[..., None], 0, scene), 0, last).transpose(2, 0, 1)
    if scene_valid is not None:
        unseen |= ndimage.map_coordinates((~scene_valid).astype(float), sample, order=1, prefilter=False) > 0
    picture = ndimage.map_coordinates(img, sample, order=1, prefilter=False)
    picture[unseen] = 0
    return dict(image=picture, unseen=unseen, unsupported=unsupported, valid=~(unseen | unsupported))


def create_planar_uncalib_deformable_model(template, min_grad=0.1):
    """平面(未校正)変形モデル(create_planar_uncalib_deformable_model)。"""
    return create_local_deformable_model(template, min_grad)


def find_planar_uncalib_deformable_model(model, image, min_score=0.5):
    """[部分対応] ``find_local_deformable_model`` を呼ぶだけ(find_planar_uncalib_deformable_model)。

    する: 剛体の形状照合のあとに光学フローを掛ける(``find_local_deformable_model`` と同じ結果)。
    しない: 平面の射影(遠近)変形のモデルを推定しない。HALCON 対応の数え方では「部分対応」で、
    対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] Delegates to find_local_deformable_model; no planar perspective model.

    既定の原点の規約(教示点があればその位置)。 / With the default model origin:
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    """
    return find_local_deformable_model(model, image, min_score)


def create_planar_calib_deformable_model(template, cam_par, min_grad=0.1):
    """平面(校正済)変形モデル(create_planar_calib_deformable_model)。"""
    m = create_local_deformable_model(template, min_grad); m["cam_par"] = cam_par
    return m


def find_planar_calib_deformable_model(model, image, min_score=0.5):
    """平面校正済変形モデルの検出(find_planar_calib_deformable_model)。

    既定の原点の規約(教示点があればその位置)。 / With the default model origin:
    軸長 n ごとに、角 + n//2 を返す。偶数軸では真の中心より半画素後ろ。
    For each axis of length n, the returned position is corner + n//2, half a pixel
    after the true centre on even axes. Recover the corner with position - n//2
    (e.g. row - h//2) and the true centre with corner + (n-1)/2 (e.g. (h-1)/2 for the row offset).
    """
    return find_local_deformable_model(model, image, min_score)


def create_planar_uncalib_deformable_model_xld(contour, min_grad=0.1):
    """XLD 由来の平面未校正変形モデル(create_planar_uncalib_deformable_model_xld)。"""
    return create_local_deformable_model(_contour_to_template(contour), min_grad)


def create_planar_calib_deformable_model_xld(contour, cam_par, min_grad=0.1):
    """XLD 由来の平面校正済変形モデル(create_planar_calib_deformable_model_xld)。"""
    m = create_local_deformable_model(_contour_to_template(contour), min_grad)
    m["cam_par"] = cam_par
    return m
