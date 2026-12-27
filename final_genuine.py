"""残 genuine の寄せ集め: Inspection・sheet-of-light・scene flow・GMM・
rectification grid・XLD skeleton(HALCON 複数 chapter genuine, numpy).

統一 I/F の設定オブジェクト(dict handle)として create/apply/find を提供。
image = 2D float64、region = bool 2D、点群 = (N,3)。
"""
from __future__ import annotations

import warnings

import numpy as np

from backend_safe import require_int_param


def _img(a):
    return np.asarray(a, dtype=np.float64)


# ── Inspection: variation/bead/texture/ocv ─────────────────────────────────────── #
def create_bead_inspection_model(reference_path, width=5.0, tol=0.3):
    """[部分対応] 接着ビード検査のモデル = 基準経路 + 幅 + 公差を入れるだけ(create_bead_inspection_model)。
    reference_path: ビード中心線の (row,col) 点列。

    しない: ビードの見え方のモデルは作らない。判定は ``apply_bead_inspection_model`` が断面で行う。
    点の間は直線で結ぶので、曲がったビードは弦がビードの外へ出ない細かさで点を渡す。
    HALCON 対応の数え方では「部分対応」で、対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] Stores path, width and tolerance only.
    """
    return {"path": np.asarray(reference_path, float).reshape(-1, 2),
            "width": float(width), "tol": float(tol)}


def _section_samples(im, pts, normals, off):
    """The image along the normals at the offsets ``off`` (linear), and which samples lie outside the image."""
    H, W = im.shape
    rr = pts[:, :1] + normals[:, :1] * off[None, :]
    cc = pts[:, 1:] + normals[:, 1:] * off[None, :]
    r0 = np.clip(np.floor(rr).astype(int), 0, H - 2)
    c0 = np.clip(np.floor(cc).astype(int), 0, W - 2)
    fr = np.clip(rr - r0, 0.0, 1.0)
    fc = np.clip(cc - c0, 0.0, 1.0)
    v = ((1 - fr) * (1 - fc) * im[r0, c0] + (1 - fr) * fc * im[r0, c0 + 1]
         + fr * (1 - fc) * im[r0 + 1, c0] + fr * fc * im[r0 + 1, c0 + 1])
    return v, (rr < 0) | (rr > H - 1) | (cc < 0) | (cc > W - 1)


def _bead_contrast(im, pts, normals, w, light):
    """How far the bead stands out of the ground right beside it, at each point: the mean over the bead's width minus the
    mean of the ground on the two sides, and minus the darker side only (both the best over shifts up to ``w / 2``)."""
    off = np.arange(-2.5 * w - 1.0, 2.5 * w + 1.0 + 1e-9, 0.25)
    v, outside = _section_samples(im, pts, normals, off)
    v = np.where(outside, np.nan, v if light else -v)
    both = np.full(len(pts), -np.inf)
    one = np.full(len(pts), -np.inf)
    for shift in np.linspace(-0.5 * w, 0.5 * w, 7):
        d = off - shift
        mid = np.mean(v[:, np.abs(d) <= max(0.5 * w - 1.0, 0.25)], axis=1)
        left = np.mean(v[:, (d >= -w - 1.0) & (d <= -0.5 * w - 1.0)], axis=1)
        right = np.mean(v[:, (d <= w + 1.0) & (d >= 0.5 * w + 1.0)], axis=1)
        both = np.fmax(both, mid - 0.5 * (left + right))
        one = np.fmax(one, mid - np.minimum(left, right))
    return both, one


def _bead_cross_sections(im, pts, normals, reach, thresh, light):
    """Bead runs across the path: for each point, the run of ``inside`` samples along the normal that comes nearest to
    the point (within ``reach``), as (found, centre offset, width) with the edges placed where the intensity crosses the
    threshold (linear between samples, 0.25 px apart). The fourth answer is the number of ends of the section (0, 1, 2)
    that the run reaches without an edge; the fifth tells whether the run ends at the border of the image or at an
    unreadable (NaN) pixel: the bead may go on there, so its width is only a lower bound."""
    off = np.arange(-reach, reach + 1e-9, 0.25)
    v, outside_img = _section_samples(im, pts, normals, off)
    hidden = outside_img | np.isnan(v)
    s = (v > thresh if light else v < thresh) & ~hidden

    def edge(o0, o1, v0, v1):                                  # where the intensity crosses thresh between two samples
        return 0.5 * (o0 + o1) if v1 == v0 else o0 + (o1 - o0) * (thresh - v0) / (v1 - v0)

    found = np.zeros(len(pts), bool)
    centre = np.full(len(pts), np.nan)
    width = np.zeros(len(pts))
    open_ends = np.zeros(len(pts), int)
    cut_off = np.zeros(len(pts), bool)
    for i in range(len(pts)):
        idx = np.flatnonzero(s[i])
        if idx.size == 0:
            continue
        # runs of consecutive samples; take the one nearest to the point
        cut = np.flatnonzero(np.diff(idx) > 1)
        starts = np.concatenate([[idx[0]], idx[cut + 1]])
        ends = np.concatenate([idx[cut], [idx[-1]]])
        dist = np.where((off[starts] <= 0) & (off[ends] >= 0), 0.0, np.minimum(np.abs(off[starts]), np.abs(off[ends])))
        k = int(np.argmin(dist))
        a, b = int(starts[k]), int(ends[k])
        no_lo = a > 0 and bool(hidden[i, a - 1])
        no_hi = b < len(off) - 1 and bool(hidden[i, b + 1])
        lo = off[a] if a == 0 or no_lo else edge(off[a - 1], off[a], v[i, a - 1], v[i, a])
        hi = off[b] if b == len(off) - 1 or no_hi else edge(off[b], off[b + 1], v[i, b], v[i, b + 1])
        found[i] = True
        centre[i] = 0.5 * (lo + hi)
        width[i] = hi - lo
        open_ends[i] = int(a == 0) + int(b == len(off) - 1)
        cut_off[i] = no_lo or no_hi
    return found, centre, width, open_ends, cut_off


def _bead_unsure(im, path, normals, corner, w, tol, light, found, near, open_ends, lit_ground):
    """The points where the threshold cannot tell bead from ground.

    Such a point has no edge at an end of its section, or lies on a path whose ground is partly on the bead side of the
    threshold. It is cleared when the bead stands out of the ground right beside it by enough of what it does at the
    points with both edges (their median)."""
    inside = found & (near <= tol)
    blind = inside & (open_ends > 0)
    blind &= ~(corner & (open_ends < 2))                       # the other leg at a corner
    if blind.any() and len(path) > 1:                          # another part of the path runs over the point
        s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])
        for i in np.flatnonzero(blind):
            other = np.abs(s - s[i]) > 2.0 * w + 2.0
            if other.any() and np.min(np.hypot(*(path[other] - path[i]).T)) <= w + tol:
                blind[i] = False
    if not (blind.any() or lit_ground):
        return blind
    sure = inside & (open_ends == 0)
    both, one = _bead_contrast(im, path, normals, w, light)
    ref = one[sure & np.isfinite(one)]
    if ref.size < max(w, 0.1 * len(path)):
        return blind                                           # nothing to compare with
    level = float(np.median(ref))
    spread = 1.4826 * float(np.median(np.abs(ref - level)))
    if not level > 5.0 * spread:
        return blind | sure                                    # the points with edges do not agree: no bead to go by
    return (blind & ~(both >= 0.6 * level)) | (sure & ~corner & ~(one >= 0.5 * level))


def _past_the_ends(shape, path, w, shift=0):
    """The pixels that lie beyond an end of the path rather than beside it (none for a closed path or a single point)."""
    out = np.zeros(shape, bool)
    if len(path) < 2 or np.hypot(*(path[-1] - path[0])) <= w:
        return out
    rows, cols = np.ogrid[:shape[0], :shape[1]]
    for ends in (path, path[::-1]):
        k = min(len(ends) - 1, max(1, int(round(w))))          # the direction over about one width
        d = (ends[0] - ends[k]) / np.hypot(*(ends[0] - ends[k])) if np.any(ends[0] != ends[k]) else np.zeros(2)
        dr, dc = rows - shift - ends[0][0], cols - shift - ends[0][1]
        out |= (dr * d[0] + dc * d[1] > 0) & (np.hypot(dr, dc) <= 2 * w + 1)
    return out


def _beside_path(im, m, line, dpath, ring, w):
    """What lies on the bead side of the threshold in ``ring`` (the ground 1 to 2 widths from the path).

    One entry per connected piece, the largest first: ``kind`` is ``"separate"`` (a clear edge, not joined to the bead: more
    adhesive, another object, the edge of a shadow), ``"touching"`` (a clear edge, joined to the bead) or ``"gradual"`` (no
    clear edge: uneven light). An edge is clear when the image changes by half of the bead's contrast within 5 pixels."""
    from scipy.ndimage import binary_erosion, label, maximum_filter, minimum_filter
    on = m & ring
    if not on.any():
        return []
    lab, _ = label(m, structure=np.ones((3, 3)))
    ground = im[ring & ~m & np.isfinite(im)]
    bead = im[line & m]
    contrast = abs(float(np.median(bead)) - float(np.median(ground))) if bead.size and ground.size else np.inf
    flat = np.where(np.isfinite(im), im, float(np.median(ground)) if ground.size else 0.0)
    steep = maximum_filter(flat, 5) - minimum_filter(flat, 5) >= 0.5 * contrast
    rim = m & ~binary_erosion(m, border_value=1) & (dpath > 0.5 * w + 1.0) & (dpath <= 2.5 * w)
    joined = set(np.unique(lab[line & m]).tolist())
    out = []
    for i in np.unique(lab[on]).tolist():
        edge = rim & (lab == i)
        clear = bool(edge.any()) and float(np.mean(steep[edge])) >= 0.5
        rows, cols = np.nonzero(on & (lab == i))
        j = int(np.argmin((rows - rows.mean()) ** 2 + (cols - cols.mean()) ** 2))
        out.append({"kind": "gradual" if not clear else "touching" if i in joined else "separate",
                    "row": float(rows[j]), "column": float(cols[j]), "area_px": int(rows.size)})
    return sorted(out, key=lambda d: -d["area_px"])


def _dense_path(path, step=1.0):
    """The polyline with points added so that consecutive points are at most ``step`` apart (the given points kept)."""
    out = [path[:1]]
    for a, b in zip(path[:-1], path[1:]):
        n = max(1, int(np.ceil(np.hypot(*(b - a)) / step)))
        out.append(a + (b - a) * (np.arange(1, n + 1)[:, None] / n))
    return np.vstack(out)


def _path_normals(path, span):
    """Unit normals (row, col) of a polyline without repeated points, and the points next to a sharp corner.

    The direction is that of the chord from ``span / 2`` before to ``span / 2`` after the point, so a path in whole
    pixels (a staircase) does not tilt the cross-sections. ``corner`` marks the points within ``span`` of a place where
    the path turns by more than 40 degrees over ``span``: a cross-section there cuts the other leg of the bead."""
    seg = np.diff(path, axis=0)
    s = np.concatenate([[0.0], np.cumsum(np.hypot(seg[:, 0], seg[:, 1]))])

    def at(q):
        return np.column_stack([np.interp(q, s, path[:, 0]), np.interp(q, s, path[:, 1])])

    t = at(s + 0.5 * span) - at(s - 0.5 * span)
    tn = np.hypot(t[:, 0], t[:, 1])
    back = tn < 1e-9                                           # the path turns back on itself: take the next segment
    t[back] = np.vstack([seg, seg[-1:]])[back]
    t /= np.hypot(t[:, 0], t[:, 1])[:, None]
    before, after = path - at(s - span), at(s + span) - path
    turn = np.abs(np.arctan2(before[:, 0] * after[:, 1] - before[:, 1] * after[:, 0], np.sum(before * after, axis=1)))
    sharp = s[turn > np.deg2rad(40.0)]
    corner = np.zeros(len(path), bool)
    if sharp.size:
        k = np.clip(np.searchsorted(sharp, s), 1, max(sharp.size - 1, 1))
        corner = np.minimum(np.abs(s - sharp[k - 1]), np.abs(s - sharp[np.minimum(k, sharp.size - 1)])) <= span
    return np.column_stack([-t[:, 1], t[:, 0]]), corner


def apply_bead_inspection_model(model, image, thresh=0.3, *, polarity="light", width_tol=None, beside_tol=None):
    """[部分対応] 基準経路に沿ってビードの断面を測り、欠け・ずれ(・細り・太り)を出す(apply_bead_inspection_model)。

    する: 経路を 1 画素ごとに補い、各点で法線に沿って画像を読み、``image > thresh``(``polarity="dark"`` なら
    ``image < thresh``、暗いビード)の続いた所のうち点に最も近い物をその点のビードとする(端はしきい値を切る
    所を画素の間で線形に)。点がビードの外へ ``width/2 + tol`` より離れる(か見つからない)と
    ``{"type": "missing"}``、``tol`` より離れると ``{"type": "offset"}``(``offset_px`` はビードの中心の位置で、経路の進む向きの
    左が正、画面で反時計回り)。``width_tol`` を
    渡すと、幅が ``width ± width_tol`` を外れた点を ``{"type": "narrow"}`` / ``{"type": "wide"}`` に
    (``width_px`` つき)。幅はしきい値を切る所で測るので、``thresh`` はビードと地の明るさの中ほどに置く
    (地 0.1・ビード 0.9 で 0.3 にすると 1 画素ほど太く出る)。
    直角のような角の近く(``width`` 以内)では断面が隣の辺を切るので、幅は決めず ``notes`` に数を書く。
    見える途切れの短さ: ``thresh`` がビードと地の中ほどなら 2 画素から(1 画素の途切れは、画素の境に掛かるか少しぼけると
    中ほどまで暗くならず見えない。``thresh`` が地に近いほど、ぼけが大きいほど長くなる)。
    経路の点がビードの中にある間は、中心から横にずれていても出さない(幅 6 なら約 3 画素まで)。
    しない: ``width_tol`` が無い時の細り・太り、はみ出しの区別。

    **道筋の幅の外は合否に入らない。** 道筋の横に離れた 2 本目の接着剤やたれがあっても ``ok`` になる。道筋から ``width`` の
    1〜2 倍の帯だけは、しきい値を越えた画素の割合を ``beside_share`` に、その塊を ``beside`` に返す(``kind`` は
    ``"separate"`` = はっきりした縁があってビードと離れている、``"touching"`` = 縁があってビードとつながっている、
    ``"gradual"`` = 縁がなだらか、照明のむら)。5 % を超えるか、離れた塊があれば ``notes`` に書く。影の縁も ``"separate"`` に見える。
    それより外(2 倍より遠く)は何も見ない。余分な接着剤で断るには ``beside_tol``(許す割合、0〜1)を渡す: 割合がそれを
    超えると、縁のある塊は ``{"type": "extra", "area_px"}`` の欠陥、なだらかな所は ``unsure``。帯の一部が写真の外か
    読めない時も ``unsure``。割合は道筋全体に対する物なので、長い道筋の小さなたれには小さい値(0 なら 1 画素でも)を渡す。
    道筋の端より先は帯に入れない(道筋より長いビードは余分とみなさない)。

    HALCON 対応の数え方では「部分対応」で、
    対応済みには数えない(``halcon_coverage.PARTIAL``)。

    **判定は** ``verdict``: ``"defect"``(欠陥あり)、``"unsure"``(欠陥は無いが、ビードか地か決められない点がある)、``"ok"``。
    ``ok`` は ``verdict == "ok"`` の時だけ True。決められない点は ``unsure`` に ``row``・``column``・``reason`` で返す:
    断面の端までしきい値を越えたままでビードの端が見えない点か、経路の近くの地がしきい値を越えている時に、すぐ両脇の地より
    十分に明るく(暗く)ない点。両端の見える点と比べて両脇の地から十分に浮いていれば、照明のむらがあっても ``ok`` にする。
    ビードのすぐ脇(``width`` の 1.5 倍以内)に同じ明るさの物がある所も ``unsure`` になりうる。
    ``width_tol`` を渡した時、ビードが写真の端か読めない画素(NaN)に掛かって片側の縁が見えない点も ``unsure``
    (見えている所だけで太すぎれば ``wide``)。ビードのあるはずの所に読めない画素がある点は ``width_tol`` が無くても ``unsure``。
    ``num_unmeasured`` は、決められなかった点と、``width_tol`` があるのに幅を測らなかった点(角の近くなど)の合計。

    確かめたのは作り物の絵(影の縁が経路に沿う場合も、途切れを ok とは言わない)。公開の溶接の写真 2 枚では、溶接の線と地の
    明るさの差が小さく、続いた線でも ``defect`` になった。**地より一様に明るいか暗い線(接着剤など)のための op** で、
    明るさで分かれない溶接には向かない。

    **当てにならない条件は** ``notes`` **に書く**: 経路の近くの地がしきい値を越えている(照明のむらか明暗の
    逆で、途切れがビードに見える)、経路の点の間が ``width`` より広い(直線で結んだ所を見る。曲がったビードでは
    良品でも欠けに出る)、幅を測っていない。``checked`` は確かめた種類の一覧。点の無い経路は ValueError。

    1.3.x の途中まで: 点からマスクまでの距離だけを見ていたので、経路を角の点だけで渡すと点の間の途切れを、
    ``width + 2 tol`` より短い途切れを、``width + tol`` までの横のずれを見逃していた(CHANGELOG)。

    [Partial HALCON analogue] Reports 'missing' and 'offset' (and 'narrow' / 'wide' with ``width_tol``) from the
    bead's cross-section along the path; ``notes`` lists the conditions under which a defect goes unseen.
    """
    if polarity not in ("light", "dark"):
        raise ValueError("apply_bead_inspection_model: polarity must be 'light' or 'dark' (got %r)" % (polarity,))
    im = _img(image)
    im = np.where(np.isfinite(im), im, np.nan)                  # an infinite value is no more a reading than NaN
    m = im > thresh if polarity == "light" else im < thresh
    from scipy.ndimage import distance_transform_edt
    w = model["width"]; tol = model["tol"]
    given = np.asarray(model["path"], dtype=np.float64).reshape(-1, 2)
    if len(given) == 0 or not np.all(np.isfinite(given)):
        raise ValueError("apply_bead_inspection_model: the path must have at least one point, all finite (got %d points); "
                         "nothing would be checked" % len(given))
    given = given[np.concatenate([[True], np.any(np.diff(given, axis=0) != 0, axis=1)])]       # repeated points
    path = _dense_path(given, 1.0) if len(given) > 1 else given
    wt = None
    if width_tol is not None:
        wt = float(width_tol)
        if not np.isfinite(wt) or wt < 0:
            raise ValueError("apply_bead_inspection_model: width_tol must be finite and >= 0 (got %r)" % (width_tol,))
    if beside_tol is not None and not 0 <= float(beside_tol) <= 1:
        raise ValueError("apply_bead_inspection_model: beside_tol must be a share from 0 to 1 (got %r)" % (beside_tol,))
    if len(path) > 1:
        normals, no_width = _path_normals(path, max(w, 4.0))
    else:
        normals, no_width = np.array([[1.0, 0.0]]), np.array([True])        # one point has no direction:
        trial = [_bead_cross_sections(im, path, q, 1.5 * w + tol, float(thresh), polarity == "light")
                 for q in (normals, normals[:, ::-1])]                      # take the one with the narrower bead
        if trial[1][0][0] and (not trial[0][0][0] or trial[1][2][0] < trial[0][2][0]):
            normals = normals[:, ::-1]
    # far enough to see the whole of a bead whose near edge is just within reach (w/2 + tol) of the point
    found, centre, width, open_ends, cut_off = _bead_cross_sections(im, path, normals, 1.5 * w + tol + (wt or 0.0), float(thresh),
                                                polarity == "light")
    # the ground near the path: pixels between 1 and 2 widths from the path
    line = np.zeros(im.shape, bool)
    on_line = _dense_path(path, 0.5) if len(path) > 1 else path
    rr = np.clip(np.rint(on_line[:, 0]).astype(int), 0, im.shape[0] - 1)
    cc = np.clip(np.rint(on_line[:, 1]).astype(int), 0, im.shape[1] - 1)
    line[rr, cc] = True
    dpath = distance_transform_edt(~line)
    ring = (dpath >= w) & (dpath <= 2 * w)
    lit = float(m[ring].mean()) if ring.any() else 0.0
    side = ring & ~_past_the_ends(im.shape, path, w)           # a bead that goes on past the path is nothing beside it
    beside_share = float(m[side].mean()) if side.any() else 0.0
    beside = _beside_path(im, m, line, dpath, side, w)
    # how far the point lies outside the bead (0 or less inside)
    outside = np.where(found, np.abs(np.where(found, centre, 0.0)) - width / 2, np.inf)
    blind = _bead_unsure(im, path, normals, no_width, w, tol, polarity == "light", found, outside, open_ends, lit > 0.05)
    no_width = no_width | (open_ends > 0) & (found & (width < 2 * w))        # an end of the bead is not seen
    # an unreadable pixel where the bead has to be: neither its presence nor its absence is known
    near_off = np.arange(-(w / 2 + tol), w / 2 + tol + 1e-9, 0.25)
    near_v, near_out = _section_samples(im, path, normals, near_off)
    unread = np.any(np.isnan(near_v) & ~near_out, axis=1)
    defects = []
    unsure = []
    n_cut = 0
    for (row, col), f, ce, wd, nw, near, bl, oe, cut, un in zip(path, found, centre, width, no_width, outside, blind,
                                                                open_ends, cut_off, unread):
        if wt is not None and not nw and cut and near <= tol and wd > w + wt:           # the part in view is too wide already
            defects.append({"row": float(row), "column": float(col), "type": "wide", "width_px": float(wd)})
        elif un:
            unsure.append({"row": float(row), "column": float(col), "reason": "unreadable pixels (NaN) on the bead"})
        elif bl:
            unsure.append({"row": float(row), "column": float(col),
                           "reason": "no edge of the bead in the section" if oe else "ground as bright as the bead"
                           if polarity == "light" else "ground as dark as the bead"})
        elif not f or near > w / 2 + tol:
            defects.append({"row": float(row), "column": float(col), "type": "missing"})
        elif near > tol:
            defects.append({"row": float(row), "column": float(col), "type": "offset", "offset_px": float(ce)})
        elif wt is not None and not nw and cut:
            n_cut += 1
            unsure.append({"row": float(row), "column": float(col),
                           "reason": "the bead runs into the border of the image or unreadable pixels: width not measurable"})
        elif wt is not None and not nw and wd < w - wt:
            defects.append({"row": float(row), "column": float(col), "type": "narrow", "width_px": float(wd)})
        elif wt is not None and not nw and wd > w + wt:
            defects.append({"row": float(row), "column": float(col), "type": "wide", "width_px": float(wd)})
    num_unmeasured = len(unsure)
    if wt is not None:
        num_unmeasured += int(np.sum(no_width & ~blind & ~unread & found & (outside <= tol)))
    beside_hidden = 0
    if beside_tol is not None:
        more = int(np.ceil(2 * w)) + 1                         # the ring again, with what the image does not show of it
        far = distance_transform_edt(~np.pad(line, more))
        seen = np.pad(np.isfinite(im), more)
        hidden = (far >= w) & (far <= 2 * w) & ~seen & ~_past_the_ends(far.shape, path, w, more)
        beside_hidden = int(np.count_nonzero(hidden))
        if beside_share > float(beside_tol):
            clear = [b for b in beside if b["kind"] != "gradual"]
            defects += [{"row": b["row"], "column": b["column"], "type": "extra", "area_px": b["area_px"]} for b in clear]
            unsure += [{"row": b["row"], "column": b["column"], "reason": "bright ground beside the path without a clear edge"
                        if polarity == "light" else "dark ground beside the path without a clear edge"}
                       for b in beside if b["kind"] == "gradual"]
        elif beside_hidden:
            rows, cols = np.nonzero(hidden)
            unsure.append({"row": float(rows[0] - more), "column": float(cols[0] - more),
                           "reason": "the ground beside the path is not all in view"})
    checked = ["missing", "offset"] + (["narrow", "wide"] if wt is not None else [])
    checked += ["extra"] if beside_tol is not None else []
    notes = []
    if len(given) > 1:
        apart = float(np.max(np.hypot(*np.diff(given, axis=0).T)))
        if apart > w and len(given) > 2:
            notes.append("the points of the path are up to %.3g px apart and are joined by straight lines; a curved bead "
                         "leaves such a line and then reads as missing or offset (give more points)" % apart)
    if wt is not None and no_width.any():
        notes.append("the width is not judged at %d of %d points (next to a sharp corner, or a path of one point)"
                     % (int(no_width.sum()), len(path)))
    kinds = {b["kind"] for b in beside if b["area_px"] >= max(4.0, 0.25 * w * w)}
    if lit > 0.05 or "separate" in kinds:
        like = "bright" if polarity == "light" else "dark"
        why = []
        if "separate" in kinds:
            why.append("something as %s as the bead lies beside the path, apart from the bead and with a clear edge: more "
                       "adhesive, another object, or the edge of a shadow" % like)
        if "touching" in kinds:
            why.append("the bead, or something %s that touches it, reaches more than a width from the path" % like)
        if "gradual" in kinds or not why:
            why.append("uneven light, or polarity=%r is wrong" % polarity)
        notes.append("%s %% of the ground near the path (1 to 2 widths away) is on the bead side of thresh (%s)%s"
                     % ("%.0f" % (100 * lit) if lit >= 0.01 else "%.1g" % (100 * lit), "; ".join(why), "" if beside_tol is not None else
                        ". An extra bead there is not a defect here; pass beside_tol to have it judged"))
    if beside_hidden:
        notes.append("%d pixels of the ground beside the path (1 to 2 widths away) are outside the image or unreadable"
                     % beside_hidden)
    if n_cut:
        notes.append("the width cannot be measured at %d of %d points: the bead runs into the border of the image or into "
                     "unreadable pixels, so an edge is not in view (take the picture with ground on both sides)"
                     % (n_cut, len(path)))
    if unread.any():
        notes.append("%d of %d points have unreadable pixels (NaN) where the bead has to be" % (int(unread.sum()), len(path)))
    dim = [u for u in unsure if "ground as" in u["reason"] or "no edge" in u["reason"]]
    if dim:
        a, b = dim[0], dim[-1]
        notes.append("bead and ground cannot be told apart at %d of %d points, from (%.0f, %.0f) to (%.0f, %.0f): %s; a gap "
                     "there would not be seen. Make the light even, or put thresh halfway between the bead and the "
                     "brightest ground beside it (now %g)"
                     % (len(dim), len(path), a["row"], a["column"], b["row"], b["column"], a["reason"], thresh)
                     if polarity == "light" else
                     "bead and ground cannot be told apart at %d of %d points, from (%.0f, %.0f) to (%.0f, %.0f): %s; a gap "
                     "there would not be seen. Make the light even, or put thresh halfway between the bead and the "
                     "darkest ground beside it (now %g)"
                     % (len(dim), len(path), a["row"], a["column"], b["row"], b["column"], a["reason"], thresh))
    if wt is None:
        notes.append("the width is not measured (pass width_tol to report narrow and wide)")
    verdict = "defect" if defects else "unsure" if unsure else "ok"
    return {"defects": defects, "num_defects": len(defects),
            "ok": verdict == "ok", "verdict": verdict, "unsure": unsure, "checked": checked, "notes": notes,
            "num_unmeasured": num_unmeasured, "beside_share": beside_share, "beside": beside}


def create_texture_inspection_model(reference_images, patch=8):
    """[部分対応] 正常画像の局所平均と局所分散の 2 特徴の平均と共分散(create_texture_inspection_model)。

    patch must be an integer at least 1; zero has no texture-window meaning.

    する: ``patch`` の窓で局所平均・局所分散を取り、その 2 次元の分布(平均・共分散)を返す。
    しない: 多尺度のテクスチャ特徴と学習の段(HALCON の texture inspection model)。近い厚い道具は
    ``anomaly_patch`` の patchbank / patchdist と ``varmodel``。HALCON 対応の数え方では「部分対応」で、
    対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] Two local features (mean, variance); no multi-scale texture model.
    """
    from scipy.ndimage import uniform_filter
    patch = require_int_param(patch, "patch", "create_texture_inspection_model", minimum=1)
    feats = []
    for im in reference_images:
        g = _img(im)
        mean = uniform_filter(g, patch)
        var = uniform_filter(g * g, patch) - mean ** 2
        feats.append(np.stack([mean.ravel(), var.ravel()], axis=-1))
    F = np.vstack(feats)
    if not np.all(np.isfinite(F)):                             # the model would be NaN and every photo clean
        raise ValueError("create_texture_inspection_model: a reference image has NaN or infinite values")
    return {"mean": F.mean(0), "cov": np.cov(F.T) + 1e-6 * np.eye(2),
            "patch": patch}


def apply_texture_inspection_model(model, image, thresh=3.0):
    """[部分対応] 局所平均・局所分散の Mahalanobis 距離で異常を出す(apply_texture_inspection_model)。

    する: 2 特徴の Mahalanobis 距離の図と、``thresh`` を超えた画素のマスクを返す。
    しない: 多尺度のテクスチャ特徴。平均と分散が変わらない模様の乱れは見えない。HALCON 対応の数え方では
    「部分対応」で、対応済みには数えない(``halcon_coverage.PARTIAL``)。
    読めない画素(NaN・無限大)と、窓にそれが入る画素は調べられないので、``defects`` では True、``anomaly_map`` では NaN にし、
    数を ``num_unseen`` と RuntimeWarning で返す。

    [Partial HALCON analogue] Mahalanobis on two local features; no multi-scale texture model.
    """
    from scipy.ndimage import uniform_filter
    g = _img(image); patch = model["patch"]
    unread = ~np.isfinite(g)
    n_unread = int(np.count_nonzero(unread))
    unseen = np.zeros(g.shape, bool)
    if n_unread:                                               # a window with an unreadable pixel tells nothing
        unseen = uniform_filter(unread.astype(np.float64), patch) > 0.5 / patch ** g.ndim
        g = np.where(unread, 0.0, g)
    mean = uniform_filter(g, patch); var = uniform_filter(g * g, patch) - mean ** 2
    F = np.stack([mean.ravel(), var.ravel()], axis=-1) - model["mean"]
    inv = np.linalg.inv(model["cov"])
    md = np.sqrt(np.einsum("ij,jk,ik->i", F, inv, F)).reshape(g.shape)
    if n_unread:
        md[unseen] = np.nan
        warnings.warn("apply_texture_inspection_model: %d of %d pixels were not inspected (%d are NaN or infinite, the others "
                      "have one in their window); they are True in defects" % (int(unseen.sum()), g.size, n_unread),
                      RuntimeWarning, stacklevel=2)
    return {"anomaly_map": md, "defects": (md > thresh) | unseen, "num_unseen": int(np.count_nonzero(unseen))}


def create_ocv_proj(training_images):
    """[部分対応] 学習画像の画素ごとの平均と標準偏差のテンプレート(create_ocv_proj)。

    する: 学習画像を重ねて ``{"mean", "std", "images"}`` を返す。照合は ``do_ocv_simple``。
    しない: 文字の切り出し・射影のモデル(HALCON の OCV)。HALCON 対応の
    数え方では「部分対応」で、対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] Mean/std template only; no character projection model.
    """
    stack = np.stack([_img(im) for im in training_images], axis=0)
    return {"mean": stack.mean(0), "std": stack.std(0) + 1e-6, "images": stack}


# measure -> (still good, defect): the deviation from 1 (ratios, as a logarithm), or the value itself
_OCV_LIMITS = {
    "shape": (1.15, 3.0),                                       # skeleton distance, in multiples of the floor
    "ink": (float(np.log(1.35)), float(np.log(1.7))),          # amount of ink against the training images
    "overlap": (0.30, 0.45),                                   # 1 - intersection over union, aligned
    "blur": (float(np.log(1.7)), float(np.log(2.5))),          # width of the edges
    "contrast": (float(np.log(1.35)), float(np.log(2.0))),     # ink against ground
    "piece": (0.35, 0.8),                                      # largest missing or extra piece, in stroke widths squared
    "apart": (0.04, 0.10),                                     # how far a missing or extra bit of ink lies from the
                                                               # other character's ink, in character heights (50 px at least)
    "outside": (1.0, 1e6),                                     # ink too far from the character to be compared with it, in
                                                               # smallest areas that count (4 px at least): never ok
}


def _ocv_glyph(image, light):
    """One printed character: grey values scaled to 0 (ground) .. 1 (ink), and the contrast; None when there is no ink."""
    im = _img(image)
    if im.ndim != 2 or min(im.shape) < 8 or not np.all(np.isfinite(im)):
        raise ValueError("do_ocv_simple: a character image must be 2-D, at least 8 x 8 and finite (got shape %r)" % (im.shape,))
    im = im if light else -im
    rim = np.concatenate([im[0], im[-1], im[:, 0], im[:, -1]])
    ground = float(np.median(rim))
    noise = 1.4826 * float(np.median(np.abs(rim - ground)))
    top = float(np.quantile(im, 0.995)) - ground
    if not top > max(6.0 * noise, 1e-9 * max(1.0, abs(ground))):
        return None
    core = im[im > ground + 0.5 * top]
    contrast = float(np.median(core)) - ground
    return (im - ground) / contrast, contrast


def _ocv_box(a):
    r = np.flatnonzero(np.any(a > 0.5, axis=1))
    c = np.flatnonzero(np.any(a > 0.5, axis=0))
    return r[0], r[-1] + 1, c[0], c[-1] + 1


def _ocv_warp(a, shape, centre, scale, angle=0.0, shift=(0.0, 0.0)):
    """``a`` resampled so that ``centre`` comes to the middle of ``shape`` (``scale`` source pixels per output pixel)."""
    from scipy.ndimage import map_coordinates
    r, c = np.mgrid[0:shape[0], 0:shape[1]].astype(np.float64)
    r = (r - 0.5 * (shape[0] - 1) - shift[0]) * scale
    c = (c - 0.5 * (shape[1] - 1) - shift[1]) * scale
    s, k = np.sin(np.deg2rad(angle)), np.cos(np.deg2rad(angle))
    return map_coordinates(a, [centre[0] + k * r - s * c, centre[1] + s * r + k * c], order=1, mode="nearest")


def _ocv_edge_width(a):
    """Mean width of the edges in pixels: one over the steepest slope across them (of an image scaled to 0 .. 1)."""
    from scipy.ndimage import binary_dilation, binary_erosion, maximum_filter
    g = maximum_filter(np.hypot(*np.gradient(a)), size=3)
    m = a > 0.5
    rim = m & ~binary_erosion(m)
    rim &= binary_dilation(~m)
    return 1.0 / max(float(np.median(g[rim])), 1e-6) if rim.any() else np.inf


def _ocv_compare(pat, ref, contrast_ratio, floor):
    """The deviations of ``_OCV_LIMITS`` between two characters (scaled to 0 .. 1), the pattern aligned to ``ref``."""
    from glyphops import glyph_distance, stroke_thickness
    from scipy.ndimage import distance_transform_edt, label, maximum
    a0, a1, b0, b1 = _ocv_box(ref)
    h, w = a1 - a0, b1 - b0
    pad = max(4, int(round(0.15 * max(h, w))))
    shape = (h + 2 * pad, w + 2 * pad)
    R = _ocv_warp(ref, shape, (0.5 * (a0 + a1 - 1), 0.5 * (b0 + b1 - 1)), 1.0)
    p0, p1, q0, q1 = _ocv_box(pat)
    size = float(np.sqrt(((p1 - p0) * (q1 - q0)) / float(h * w)))
    size = size if 0.8 <= size <= 1.25 else 1.0                # a missing part must not be stretched to fit
    mid = np.argwhere(pat > 0.5).mean(axis=0)
    rm = np.argwhere(R > 0.5).mean(axis=0) - 0.5 * (np.array(shape) - 1)
    best = (np.inf, 0.0, size, 0.0, 0.0)
    step = max(1.0, 0.03 * h)

    def cost(ang, sc, dr, dc):
        d = _ocv_warp(pat, shape, mid, sc, ang, (rm[0] + dr, rm[1] + dc)) - R
        return float(np.mean(d * d))

    for ang in (-3.0, 0.0, 3.0):                               # coarse, then one parameter at a time
        for sc in {size, 1.0}:
            for dr in (-2 * step, 0.0, 2 * step):
                for dc in (-2 * step, 0.0, 2 * step):
                    v = cost(ang, sc, dr, dc)
                    if v < best[0]:
                        best = (v, ang, sc, dr, dc)
    steps = [1.5, 0.05 * size, step, step]
    for _ in range(6):
        for i in range(4):
            for sign in (-1, 1):
                q = list(best[1:])
                q[i] += sign * steps[i]
                if abs(q[0]) > 6.0 or not 0.75 <= q[1] <= 1.35:
                    continue
                v = cost(*q)
                if v < best[0]:
                    best = (v, *q)
        steps = [0.6 * s for s in steps]
    P = _ocv_warp(pat, shape, mid, best[2], best[1], (rm[0] + best[3], rm[1] + best[4]))
    mp, mr = P > 0.5, R > 0.5
    both = float(np.sum(mp & mr))
    union = float(np.sum(mp | mr))
    stroke = max(stroke_thickness(mr), 1.0)
    reach = max(1.0, 0.25 * stroke)                            # differences along an edge are weight, not pieces
    # ink of the pattern that the frame of the comparison does not show
    lab, n = label(pat > 0.5)
    q = np.argwhere(lab) - mid
    s, k = np.sin(np.deg2rad(best[1])), np.cos(np.deg2rad(best[1]))
    q = np.column_stack([k * q[:, 0] + s * q[:, 1], k * q[:, 1] - s * q[:, 0]]) / best[2]
    q += 0.5 * (np.array(shape) - 1) + [rm[0] + best[3], rm[1] + best[4]]
    out = np.any((q < 0) | (q > np.array(shape) - 1), axis=1)
    outside = float(np.bincount(lab[lab > 0][out]).max()) / best[2] ** 2 if out.any() else 0.0
    piece = apart = 0.0
    speck = max(4.0, 0.0008 * h * h)                           # smaller than this is noise of the print
    for x, y in ((mr, mp), (mp, mr)):
        away = distance_transform_edt(~y) if y.any() else np.full(y.shape, float(h))
        far = x & (away > reach)
        lab, n = label(far)
        if n:
            piece = max(piece, float(np.bincount(lab.ravel())[1:].max()) / stroke ** 2)
        # a dot inside a 0, the foot of a 1, the bar of a G: little ink, but far from any ink of the other character
        lab, n = label(x & (away > 1.0))
        if n:
            area = np.bincount(lab.ravel())[1:]
            depth = np.asarray(maximum(away, lab, np.arange(1, n + 1)))
            if (area >= speck).any():
                apart = max(apart, float(depth[area >= speck].max()) / max(h, 50.0))
    return {"shape": glyph_distance(R, P) / floor if mp.any() else np.inf,
            "ink": abs(float(np.log(max(float(mp.sum()), 1.0) / float(mr.sum())))),
            "overlap": 1.0 - both / max(union, 1.0),
            "blur": max(0.0, float(np.log(_ocv_edge_width(P) * best[2] / _ocv_edge_width(R)))),
            "contrast": abs(float(np.log(contrast_ratio))),
            "piece": piece, "apart": apart, "outside": outside / speck}


def _ocv_against(glyph, value, prints, contrast, limits):
    """The deviations from the training print that ``glyph`` is nearest to."""
    out = [_ocv_compare(glyph, ref, value / contrast, floor) for ref, _, floor in prints]
    return min(out, key=lambda d: max(d[k] / limits[k][1] for k in limits))


def _ocv_prepare(images, light):
    """The training prints with their noise floors, their contrast, the limits and the notes."""
    from glyphops import _nuisance_variants, glyph_distance
    from PIL import Image
    prints = []
    for i, im in enumerate(images):
        g = _ocv_glyph(im, light)
        if g is None:
            raise ValueError("do_ocv_simple: training image %d shows no ink (polarity=%r)" % (i, "light" if light else "dark"))
        clean = np.clip(g[0], 0.0, 1.0)
        floor = float(np.quantile([glyph_distance(clean, v) for v in _nuisance_variants(clean, Image)], 0.95))
        prints.append((g[0], g[1], max(floor, 0.015)))
    contrast = float(np.median([p[1] for p in prints]))
    limits = {k: list(v) for k, v in _OCV_LIMITS.items()}
    notes = []
    if len(prints) < 3:
        notes.append("%d training image(s): the normal spread of the print is not known, fixed limits are used (give 5 or more)"
                     % len(prints))
    else:                                                      # what the good prints do among themselves is good
        for i, (g, value, _) in enumerate(prints):
            d = _ocv_against(g, value, prints[:i] + prints[i + 1:], contrast, _OCV_LIMITS)
            for k in limits:
                limits[k][0] = max(limits[k][0], min(1.1 * d[k], 0.5 * sum(_OCV_LIMITS[k])))
            worst = max(d, key=lambda k: d[k] / _OCV_LIMITS[k][1])
            if d[worst] > _OCV_LIMITS[worst][1]:
                notes.append("training image %d differs from the others like a defect (%s); check that it is good" % (i, worst))
    return prints, contrast, limits, notes


def do_ocv_simple(pattern, model, *, polarity="light"):
    """[部分対応] 印字 1 文字を ``create_ocv_proj`` の見本と比べ、良・不良・分からない を返す(do_ocv_simple)。

    する: 切り出した 1 文字を見本に合わせ、8 つの量で比べる。``pattern`` は 1 文字だけを切り出した 2-D の絵(8 × 8 以上、縁は地)。``polarity`` は字が地より明るければ ``"light"``、
    暗ければ ``"dark"``。位置・6 度までの傾き・大きさ(0.75〜1.35 倍)を合わせてから、最も近い見本との違いを 8 つ測る:

    - ``shape``: 骨格どうしの距離(``glyphops.glyph_distance``)を、同じ見本を軽くぼかし・太らせ・細らせ・傾けた時の床で割った値
    - ``ink``: インクの量の比、``overlap``: 重ならない割合、``piece``: 欠けた(余った)一番大きい塊、線の太さの 2 乗が 1
    - ``outside``: 字から離れすぎていて比べられないインク(隣の字の切れ端・汚れ)。1 を超えると unsure
    - ``apart``: 余った(欠けた)インクが相手のインクからどれだけ離れているか、字の高さ(50 画素以上)が 1。点つきの 0 の点、
      1 の足、G の横棒のように、小さくても別の所にあるインクを見る(4 画素か高さの 2 乗の 0.08 % より小さい点は雑音とみなす)
    - ``blur``: 縁のぼけ幅の比、``contrast``: 地に対する濃さの比(比は対数で持つ)

    返り値は ``verdict``(``"ok"``・``"defect"``・``"unsure"``)、``ok``(verdict が ok の時だけ True)、``quality``(1 = 見本どおり、
    0 = 不良)、``reason``(一番効いた量)、``measures``、``limits``(量ごとに [良の限り, 不良の限り]。間は unsure)、``notes``。
    見本が 3 枚以上なら、見本どうしの違いまでを良とする(良の限りを、不良の限りとの中ほどまで広げる。不良の限りは変えない)。見本は良品だけ、できれば 5 枚以上。

    **測った数**(字の高さ約 70 画素・線 7〜9 画素の描いた字 14 種、見本 1 枚 → 5 枚、ok と答えた割合 %。良品 840 回、ほかは 210 回ずつ):
    良品(傾き 2 度、大きさ ±10 %、太さ ±0.5 画素、濃さ 0.8〜1.1、雑音 0.03)97.3 → 100(ok でない 2.7 → 0 は全部 unsure、
    良品を defect とした事は無い)。欠け 20 % 以上、細り 2 画素以上、太り 3 画素、ぼけ 4 画素、濃さ 0.6 以下、4 画素角の点が 6 つ、
    別の字、白紙は 0(210 回で 0 回 = 95 % の上限 1.4 %)。**見逃しうる物**: 欠け 10 % 1.0 → 8.6、細り 1 画素 49.5 → 69.5、
    太り 1 画素 58.1 → 89.5・2 画素 0.5 → 7.1、ぼけ 1 画素 31.4 → 98.1・2 画素 0 → 10.5。見本を増やすほど良の幅は広がる。
    **似た字**(0/点つき 0/斜線つき 0/O、1/I/l、8/B、5/S、6/G、2/Z、C/G、Q/O、E/F、P/R、
    Windows の書体 12 種、高さ約 70 画素)で別の字を ok とした数は 736 のうち 29 → 14(3.9 → 1.9 %、95 % の上限 5.3 → 3.0 %)、
    良い字の ok は 1328 のうち 1280 → 1277。**残る 14 は書体が 2 つをほぼ同じ形に描く組**(Arial・Calibri の I と l、Georgia の 0 と O、
    Times の l と 1)で、絵からは決められない。高さ約 25 画素では 312 のうち 15 → 11 で、似た字の確かめには小さすぎる。
    実物の印字の写真 2 枚で 1 回: ラベルの良い字は ok、別の字は defect か unsure。点の集まりで書く印字は点の位置が
    ずれるので良い字も unsure になりやすく、かすれて薄く残った字や細い白い筋は ok になることがあった。
    しない: 文字の切り出し、字の読み取り、HALCON の射影のモデルと適応の指定。HALCON 対応の数え方では「部分対応」(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] Compares one cropped character with the training images; no segmentation, no projection model.
    """
    if polarity not in ("light", "dark"):
        raise ValueError("do_ocv_simple: polarity must be 'light' or 'dark' (got %r)" % (polarity,))
    if "images" not in model or len(model["images"]) == 0:
        raise ValueError("do_ocv_simple: the model has no training images; make it again with create_ocv_proj")
    light = polarity == "light"
    ready = model.setdefault("prepared", {})                   # worked out at the first call and kept with the model
    if polarity not in ready:
        ready[polarity] = _ocv_prepare(model["images"], light)
    prints, contrast, limits, notes = ready[polarity]
    limits, notes, names = {k: list(v) for k, v in limits.items()}, list(notes), list(limits)
    got = _ocv_glyph(pattern, light)
    if got is None or got[1] < 0.1 * contrast:
        return {"verdict": "defect", "ok": False, "quality": 0.0, "reason": "no ink", "measures": {}, "limits": limits,
                "notes": notes}
    d = _ocv_against(got[0], got[1], prints, contrast, limits)
    share = {k: d[k] / limits[k][1] for k in names}
    if any(d[k] > limits[k][1] for k in names):
        verdict = "defect"
    elif any(d[k] > limits[k][0] for k in names):
        verdict = "unsure"
        share = {k: d[k] / limits[k][0] for k in names}
    else:
        verdict = "ok"
    reason = max(names, key=lambda k: share[k])
    if reason == "apart" and share["piece"] > 1.0:
        reason = "piece"                                       # a large piece lies apart as well; say the plainer thing
    return {"verdict": verdict, "ok": verdict == "ok", "quality": max(0.0, 1.0 - max(d[k] / limits[k][1] for k in names)),
            "reason": reason, "measures": d, "limits": limits, "notes": notes}


# ── Segmentation: GMM 分類 ──────────────────────────────────────────────────── #
def classify_image_class_gmm(feature_images, means, covs, weights=None, thresh=None):
    """ガウス混合モデルで多チャネル特徴画像を画素分類(classify_image_class_gmm)。
    means: (K,D)、covs: (K,D,D)。最尤クラスのラベル画像を返す。

    ``thresh``(0〜1、None で棄却しない): k-sigma 確率 = 選ばれたクラスの分布で、その画素より中心から遠い
    標本が出る確率。``thresh`` を下回る画素はどのクラスにも入れず -1 にする(HALCON の RejectionThreshold)。
    """
    if thresh is not None and not 0.0 <= float(thresh) <= 1.0:
        raise ValueError("classify_image_class_gmm: thresh must be a probability in [0, 1], got %r" % (thresh,))
    F = feature_images
    if isinstance(F, (list, tuple)):
        F = np.stack([_img(f) for f in F], axis=-1)
    F = _img(F); H, W, D = F.shape
    X = F.reshape(-1, D)
    means = np.asarray(means, float); covs = np.asarray(covs, float)
    K = len(means)
    if weights is None:
        weights = np.ones(K) / K
    logp = np.zeros((len(X), K)); dist2 = np.zeros((len(X), K))
    for k in range(K):
        inv = np.linalg.inv(covs[k]); det = np.linalg.det(covs[k])
        d = X - means[k]
        dist2[:, k] = np.einsum("ij,jk,ik->i", d, inv, d)
        logp[:, k] = (np.log(weights[k] + 1e-12) - 0.5 * np.log(det + 1e-12)
                      - 0.5 * dist2[:, k])
    lab = logp.argmax(1)
    if thresh is not None:
        from scipy.special import gammaincc                 # 自由度 D のカイ 2 乗分布の上側確率
        nearest = dist2[np.arange(len(X)), lab]
        lab[gammaincc(D / 2.0, nearest / 2.0) < float(thresh)] = -1
    return lab.reshape(H, W)


# ── Tools: rectification grid ─────────────────────────────────────────────────── #
def create_rectification_grid(width, height, spacing):
    """整流用の理想格子点(ワールド)を生成(create_rectification_grid)。"""
    nx = int(width / spacing) + 1; ny = int(height / spacing) + 1
    r, c = np.mgrid[0:ny, 0:nx]
    return {"points": np.column_stack([r.ravel() * spacing, c.ravel() * spacing]),
            "nx": nx, "ny": ny, "spacing": spacing}


def find_rectification_grid(image, thresh=0.5, min_area=5):
    """画像から整流格子(交点/ドット)を検出(find_rectification_grid)。"""
    from scipy import ndimage
    m = _img(image) > thresh
    lab, n = ndimage.label(m)
    if n == 0:
        return np.zeros((0, 2))
    centers = ndimage.center_of_mass(m, lab, range(1, n + 1))
    sizes = ndimage.sum(m, lab, range(1, n + 1))
    return np.asarray([c for c, s in zip(centers, sizes) if s >= min_area])


# ── XLD: skeleton / segment attrib / line-scan merge ──────────────────────────── #
def gen_contours_skeleton_xld(region, min_length=3):
    """領域のスケルトンを抽出し輪郭(枝ごと)へ変換(gen_contours_skeleton_xld)。"""
    from skimage.morphology import skeletonize
    m = np.asarray(region, bool)
    sk = skeletonize(m)
    rs, cs = np.where(sk)
    return {"shape": m.shape, "cs": [np.column_stack([rs, cs]).astype(float)] if len(rs) >= min_length else []}


def segment_contour_attrib_xld(contour, image):
    """輪郭を、下地グレー値の属性が急変する点で分割(segment_contour_attrib_xld)。"""
    im = _img(image); out = []
    for a in contour["cs"]:
        rr = np.clip(a[:, 0].round().astype(int), 0, im.shape[0] - 1)
        cc = np.clip(a[:, 1].round().astype(int), 0, im.shape[1] - 1)
        g = im[rr, cc]
        breaks = np.nonzero(np.abs(np.diff(g)) > 0.3)[0] + 1
        prev = 0
        for b in list(breaks) + [len(a)]:
            if b - prev >= 2:
                out.append(a[prev:b])
            prev = b
    return {"shape": contour.get("shape"), "cs": out}


def merge_cont_line_scan_xld(contours_prev, contours_cur, max_dist=3.0):
    """ラインスキャン(帯状取得)の隣接フレーム輪郭端点を連結(merge_cont_line_scan_xld)。"""
    merged = [a.copy() for a in contours_prev.get("cs", [])]
    for cur in contours_cur.get("cs", []):
        best = None; bestd = max_dist
        for i, prev in enumerate(merged):
            d = np.linalg.norm(prev[-1] - cur[0])
            if d < bestd:
                bestd = d; best = i
        if best is not None:
            merged[best] = np.vstack([merged[best], cur])
        else:
            merged.append(cur)
    shape = contours_prev.get("shape", contours_cur.get("shape"))
    return {"shape": shape, "cs": merged}


# ── scene flow(3D 運動場)────────────────────────────────────────────────────── #
def scene_flow_uncalib(img1_l, img1_r, img2_l, img2_r, focal=500.0, baseline=0.1):
    """左右 2 時刻の画像から 3D シーンフロー(未校正近似)を推定(scene_flow_uncalib)。
    視差 → 深度、光学フロー → 画像運動、を組み合わせ 3D 変位場を返す。"""
    from stereo import disparity_map
    from filters_flow import optical_flow_mg
    d1 = disparity_map(img1_l, img1_r); d2 = disparity_map(img2_l, img2_r)
    with np.errstate(divide="ignore", invalid="ignore"):
        Z1 = np.where(d1 > 1e-6, focal * baseline / d1, np.nan)
        Z2 = np.where(d2 > 1e-6, focal * baseline / d2, np.nan)
    flow = optical_flow_mg(img1_l, img2_l, iterations=60)
    return {"dZ": Z2 - Z1, "flow_row": flow["row"], "flow_col": flow["col"]}


def scene_flow_calib(img1_l, img1_r, img2_l, img2_r, cam_par, baseline=0.1):
    """校正済シーンフロー(内部行列で 3D 変位をメトリック化)(scene_flow_calib)。"""
    f = cam_par["fx"] if isinstance(cam_par, dict) else float(cam_par[0][0])
    return scene_flow_uncalib(img1_l, img1_r, img2_l, img2_r, f, baseline)


# ── sheet-of-light(レーザ三角測量プロファイル)──────────────────────────────── #
def create_sheet_of_light_model(camera_par=None, baseline=0.1, angle=0.5):
    """シート光(レーザライン)プロファイル計測モデル(create_sheet_of_light_model)。"""
    return {"cam_par": camera_par, "baseline": baseline, "angle": angle}


def create_sheet_of_light_calib_object(spacing=1.0):
    """シート光校正オブジェクト(既知段差)(create_sheet_of_light_calib_object)。"""
    return {"spacing": spacing}


def measure_profile_sheet_of_light(model, image, thresh=0.3):
    """[部分対応] 各列でレーザラインの輝度重心の行位置を返す(measure_profile_sheet_of_light)。

    する: 列ごとに ``thresh`` を超えた輝度の重心(サブピクセルの行位置、画素単位)。線の無い列は NaN。
    しない: Steger・ガウス当てはめの線中心、光面の幾何、移動軸と合わせた 3-D 点群化。HALCON 対応の
    数え方では「部分対応」で、対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] Per-column centroid in pixel rows; no light-plane geometry, no 3-D points.
    """
    im = _img(image); H, W = im.shape
    profile = np.full(W, np.nan)
    for c in range(W):
        col = im[:, c]
        if col.max() > thresh:
            # 輝度重心でサブピクセル
            w = np.clip(col - thresh, 0, None)
            profile[c] = (np.arange(H) * w).sum() / (w.sum() + 1e-12)
    return profile


def apply_sheet_of_light_calibration(model, profile):
    """プロファイル(画素行)を高さ(メトリック)へ換算(apply_sheet_of_light_calibration)。"""
    prof = np.asarray(profile, float)
    scale = model.get("baseline", 0.1) / np.tan(model.get("angle", 0.5) + 1e-9)
    ref = np.nanmedian(prof)
    return (ref - prof) * scale


def calibrate_sheet_of_light(model, calib_image, known_heights):
    """[部分対応] 既知段差から画素→高さの比例係数を 1 つ当てはめる(calibrate_sheet_of_light)。

    する: ``measure_profile_sheet_of_light`` の行位置と既知の高さの 1 次式の傾きを ``pixel_to_height`` に入れる。
    しない: 光面・カメラ・移動軸の幾何校正(HALCON の同名 operator の仕事)。HALCON 対応の数え方では
    「部分対応」で、対応済みには数えない(``halcon_coverage.PARTIAL``)。

    [Partial HALCON analogue] One linear scale; no geometric light-plane calibration.
    """
    prof = measure_profile_sheet_of_light(model, calib_image)
    valid = ~np.isnan(prof)
    if valid.sum() < 2:
        return model
    kh = np.asarray(known_heights, float)
    scale = np.polyfit(prof[valid][:len(kh)], kh[:valid.sum()], 1)[0] if len(kh) else 1.0
    m = dict(model); m["pixel_to_height"] = float(scale)
    return m


def create_stereo_model(cam_par_left, cam_par_right, rel_pose):
    """ステレオ計測モデル(左右内部 + 相対姿勢)(create_stereo_model)。"""
    return {"left": cam_par_left, "right": cam_par_right, "rel_pose": rel_pose}


def create_structured_light_model(width=64, height=48, num_patterns=8):
    """構造化光計測モデル(位相シフトパターン設定)(create_structured_light_model)。"""
    return {"width": width, "height": height, "num_patterns": num_patterns}
