# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""つまみ ``a`` / ``b`` が**実際に何をしているか**を測る。

2-D の呼び出しモデルは「1 画像 + つまみ 2 つ(``a``, ``b`` はどちらも [0,1])」。
ノートは「``a`` が窓の一辺を ``3,5,7,9`` の 4 段階に切り替える」「``b`` は未使用」と
書くが、**どこで段が切り替わるかは書いていない**ことが多く(「X〜Y に振る」と書く
55 本のうち 45 本が線形か幾何かすら書いていない)、**「``b`` は未使用」が本当かも
誰も検査していなかった**。

測るのは 3 つ:

1. **``b`` が本当に効いていないか** —— ``b`` だけ動かして出力が変わるかを見る。
   「未使用」と書いてあるのに変わるなら、それは文書の誤り(利用者は ``b`` を無視する)。
2. **``a`` が段か連続か** —— ``a`` を細かく掃いて、出力の変化が**跳ぶ**なら段(離散)、
   なめらかなら連続。
3. **段の切り替え点** —— 跳んだ位置。「``3,5,7,9`` に振る」とだけ書かれていて、
   a=0.5 が 5 なのか 7 なのかが分からない、という穴を埋める。

**測れなかったものは「測れなかった」と返す**(推測で埋めない)。出力の形が変わる op、
乱数を含む op、例外を出す op は対象外。

使い方::

    py -3.11 tools/impl2/knob_probe.py --ops mean_box,gamma
    py -3.11 tools/impl2/knob_probe.py --all-image --json docs/op_knob.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

#: 段差を段とみなす閾値。連続な op の隣り合う出力差はこれより桁違いに小さい。
JUMP = 1e-6
#: 「効いている」とみなす最小の差。
EFFECT = 1e-9


#: region -> region の op を測るときは **入力を二値マスクにする**。灰色の画像を渡すと
#: op 側が内部で ``v > 0.5`` して潰すので、つまみを振っても何も動かず「未使用」と
#: 誤判定する —— 探針が対象を励起できていないだけなのに
#: ([[feedback_one_probe_input_is_not_coverage]])。
_REGION_MODE = False


def _binarise(imgs: list[np.ndarray]) -> list[np.ndarray]:
    """灰色の探針を二値マスクに直す。塊と穴が残るよう 0.5 で切る。"""
    return [(im > 0.5).astype(np.float64) for im in imgs]


def _probe_images(n: int = 24) -> list[np.ndarray]:
    """**構造の違う入力を複数枚**。1 枚では足りない。

    2026-09-16、縞模様 1 枚だけで測って `xcv_stylization` の ``a`` が「効かない」と
    判定しかけた。同じ 24x24 でも、テクスチャ + 雑音の画像に替えると ``sigma_r`` で
    出力が 184/255 動く —— **つまみは効いており、探針がパラメータを励起できていな
    かっただけ**だった。バグを 1 件でっち上げる寸前で、原因は探針 1 枚
    ([[feedback_one_probe_input_is_not_coverage]])。

    平滑化・エッジ保存・形態学・周波数のどれかには必ず反応が出るよう、
    傾斜 / 縞 / テクスチャ+雑音 / 塊と穴 / 高周波 を混ぜる。
    """
    rng = np.random.default_rng(20260916)
    y, x = np.mgrid[0:n, 0:n]
    out = []

    stripes = np.outer(np.ones(n), np.linspace(0.05, 0.95, n)).copy()
    stripes[::5, :] = 0.9
    stripes[:, ::7] = 0.15
    stripes[n // 3:n // 2, n // 3:n // 2] = 1.0
    out.append(stripes)

    tex = np.clip((np.sin(x / 6.0) + np.cos(y / 5.0)) * 0.25 + 0.5
                  + rng.normal(0, 0.05, (n, n)), 0, 1)
    out.append(tex)                                   # ← これが無いと励起できない op がある

    blobs = np.zeros((n, n))
    blobs[3:10, 3:10] = 1.0
    blobs[5:8, 5:8] = 0.2
    blobs[14:20, 14:20] = 0.8
    blobs += rng.normal(0, 0.02, (n, n))
    out.append(np.clip(blobs, 0, 1))

    hi = ((x + y) % 2).astype(np.float64) * 0.6 + 0.2   # 最高周波
    out.append(hi)

    # **低コントラスト**(最大 0.55)。ここまでの 4 枚はどれもピークが 1.0 近くなので、
    # ``v > 0.3 + 0.4*b`` のような **絶対値のしきい値を振るつまみ**は永久に励起できず、
    # 「b は未使用」と誤判定する —— 2026-09-16、`local_max` がまさにそれだった
    # (低コントラスト画像なら b=1.0 で前景が 14 -> 0 になる)。
    # 探針 1 枚で誤ったのと同じ型を、1 段深いところで繰り返していた
    # ([[feedback_one_probe_input_is_not_coverage]])。
    low = np.clip(rng.random((n, n)) * 0.25 + 0.30, 0, 1)
    low[n // 4:n // 2, n // 4:n // 2] += 0.12               # 弱い塊
    out.append(np.clip(low, 0, 1))

    return _binarise(out) if _REGION_MODE else out


def _run(fs, op: str, img: np.ndarray, a: float, b: float):
    out = np.asarray(fs.apply(img.copy(), op, a=a, b=b, on_error="raise"), np.float64)
    if not np.isfinite(out).all():
        return None
    return out


def measure(op: str, steps: int = 51) -> dict:
    import fullseye as fs

    imgs = _probe_images()
    rec: dict = {"op": op, "steps": steps, "n_probe_images": len(imgs)}
    img = imgs[0]

    # 再現性: 同じ引数で 2 回走らせて違えば、この測定法は使えない(乱数を含む op)
    try:
        r1 = _run(fs, op, img, 0.5, 0.5)
        r2 = _run(fs, op, img, 0.5, 0.5)
    except Exception as e:
        return {**rec, "status": "not_applicable", "reason": f"{type(e).__name__}: {e}"[:140]}
    if r1 is None or r2 is None:
        return {**rec, "status": "not_applicable", "reason": "出力に非有限が混じる"}
    if r1.shape != img.shape:
        return {**rec, "status": "not_applicable", "reason": "出力の形が入力と違う"}
    if float(np.max(np.abs(r1 - r2))) > EFFECT:
        return {**rec, "status": "not_applicable", "reason": "同じ引数で結果が変わる(乱数を含む)"}

    # --- b は効くか ------------------------------------------------------- #
    b_diff = 0.0
    for im in imgs:                      # **全部の探針で試す**。1 枚で 0 でも他で動く
        for a in (0.5, 0.1, 0.9):
            ref = _run(fs, op, im, a, 0.5)
            if ref is None or ref.shape != im.shape:
                return {**rec, "status": "not_applicable", "reason": "b の基準を取れない"}
            for b in np.linspace(0.0, 1.0, steps):
                o = _run(fs, op, im, a, float(b))
                if o is None or o.shape != ref.shape:
                    return {**rec, "status": "not_applicable", "reason": "b を振ると形が変わる/非有限"}
                b_diff = max(b_diff, float(np.max(np.abs(o - ref))))
    rec["b_effect"] = b_diff
    rec["b_used"] = b_diff > EFFECT

    # --- a を掃く --------------------------------------------------------- #
    xs = np.linspace(0.0, 1.0, steps)
    per_image = []
    for im in imgs:                      # **全部の探針で掃く**。最も動いた 1 枚で判定
        prev, d = None, []
        for a in xs:
            o = _run(fs, op, im, float(a), 0.5)
            if o is None or o.shape != im.shape:
                return {**rec, "status": "not_applicable", "reason": "a を振ると形が変わる/非有限"}
            if prev is not None:
                d.append(float(np.max(np.abs(o - prev))))
            prev = o
        per_image.append(np.asarray(d))
    diffs = max(per_image, key=lambda d: d.sum())
    rec["a_effect_per_image"] = [round(float(d.sum()), 6) for d in per_image]
    rec["a_effect"] = float(diffs.sum())
    if diffs.max(initial=0.0) <= EFFECT:
        rec["status"] = "determined"
        rec["a_kind"] = "unused"
        rec["breakpoints"] = []
        return rec

    # 段 = 「ほぼ 0 の区間」に挟まれた跳び。連続なら全区間で同程度に動く。
    jumps = [i for i, d in enumerate(diffs) if d > JUMP]
    flat = [i for i, d in enumerate(diffs) if d <= EFFECT]
    if flat and len(jumps) <= max(6, steps // 8):
        rec["a_kind"] = "discrete"
        # 跳んだ区間の中点を切り替え点とする(掃きの分解能ぶんの幅がある)
        rec["breakpoints"] = [round(float((xs[i] + xs[i + 1]) / 2), 4) for i in jumps]
        rec["breakpoint_resolution"] = round(float(xs[1] - xs[0]), 4)
    else:
        rec["a_kind"] = "continuous"
        rec["breakpoints"] = []
    rec["status"] = "determined"
    return rec


_HELP_LEVELS = tuple(sorted({*np.linspace(0, 1, 7).tolist(), 0.1, 0.9}))
_COMPANIONS = (0.5, 0.1, 0.9)


def _same_output(a, b):
    """Compare values, including structured results. / 構造化出力も値で比較する。"""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same_output(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same_output(x, y) for x, y in zip(a, b))
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        a, b = np.asarray(a), np.asarray(b)
        if a.dtype.kind in "fc" and b.dtype.kind in "fc":
            return a.shape == b.shape and bool(np.allclose(a, b, rtol=0.0, atol=EFFECT, equal_nan=True))
        return np.array_equal(a, b)
    if isinstance(a, (float, np.floating)) and isinstance(b, (float, np.floating)):
        return abs(a - b) <= EFFECT or a == b or (np.isnan(a) and np.isnan(b))
    return bool(a == b)


def _help_inputs(op):
    """Typed pictures and special fixtures for threshold, circle and shape controls.

    型に合った画像のほか、しきい値・円・形状選択が反応する入力を含める。
    """
    import fullseye as fs

    from op_probe import OP_PROBE_OVERRIDE, sample_probes

    probes = _probe_images()
    imgs = [probes[1], probes[2], probes[4]]
    if op.in_sort in ("image", "any", "region", "contour", "color", "rgbimage"):
        y, x = np.indices((64, 64))
        smooth = 0.5 + 0.25 * np.sin(x / 5) * np.cos(y / 7)
        sizes = np.zeros_like(smooth)
        sizes[4:10, 4:10] = 1
        sizes[30:50, 30:55] = 1
        if op.name == "cv_hough_circles":
            import cv2

            circles = np.zeros((160, 200), np.uint8)
            for center, radius in (((40, 40), 18), ((120, 40), 15), ((60, 110), 12)):
                cv2.circle(circles, center, radius, 255, -1, cv2.LINE_AA)
            imgs.append(cv2.GaussianBlur(circles, (0, 0), 1) / 255)
            circles.fill(0)
            for center, radius in (((40, 40), 10), ((62, 40), 10)):
                cv2.circle(circles, center, radius, 255, -1, cv2.LINE_AA)
            for span, center in ((160, (120, 40)), (230, (120, 90)), (290, (40, 100))):
                cv2.ellipse(circles, center, (18, 18), 0, 0, span, 255, 2, cv2.LINE_AA)
            imgs.append(cv2.GaussianBlur(circles, (0, 0), 1) / 255)
        if op.name in {"hysteresis_threshold", "sk_sauvola", "sk_adapthist", "ptile_threshold", "sigma_threshold"}:
            imgs.append(smooth)
        if op.in_sort in ("region", "contour"):
            imgs[0] = sizes
        if op.in_sort == "region":
            if op.name == "fill_up_shape":
                plate = np.zeros((43, 61))
                plate[7:34, 9:42] = 1
                plate[14:19, 16:21] = 0
                imgs.append(plate)
            return _binarise(imgs)
        if op.in_sort == "contour":
            return [fs.apply(mask, "gen_contour_region_xld", on_error="raise") for mask in _binarise(imgs)]
        if op.in_sort in ("color", "rgbimage"):
            return [np.stack((im, im[::-1], im[:, ::-1]), axis=-1) for im in imgs]
        return imgs
    override = OP_PROBE_OVERRIDE.get(op.name)
    probes = sample_probes(op.in_sort, op.name)
    return [override[0](), *probes] if override else probes


def _help_sweep(op, knobs):
    """Audit controls across the normalized interval with the companion also varied.

    もう一方のつまみも変えながら、正規化範囲全体でつまみを調べる。
    """
    import fullseye as fs

    inputs = _help_inputs(op)
    changed = {}
    tested = 0
    incomplete = False
    for value in inputs:
        try:
            first = fs.apply(value, op.name, on_error="raise", device="cpu")
            second = fs.apply(value, op.name, on_error="raise", device="cpu")
            if not _same_output(first, second):
                incomplete = True
                continue
            cache = {(0.5, 0.5): first}
            for knob in knobs:
                if knob in changed:
                    continue
                for companion in _COMPANIONS:
                    diffs = []
                    for point in _HELP_LEVELS:
                        key = (point, companion) if knob == "a" else (companion, point)
                        if key not in cache:
                            cache[key] = fs.apply(value, op.name, *key, on_error="raise", device="cpu")
                        diffs.append(cache[key])
                    jumps = [i for i, (left, right) in enumerate(zip(diffs, diffs[1:])) if not _same_output(left, right)]
                    if jumps:
                        changed[knob] = [round((_HELP_LEVELS[i] + _HELP_LEVELS[i + 1]) / 2, 4) for i in jumps]
                        break
            tested += 1
            if len(changed) == len(knobs):
                break
        except Exception:  # noqa: BLE001 - a rejected picture cannot prove inactivity / 拒否された画像は根拠にしない
            incomplete = True
    statuses = {k: "changed" if k in changed else "same" if tested >= 3 and not incomplete else "unknown" for k in knobs}
    return statuses, changed, tested


def _audit_help(names=()) -> list[dict]:
    import ops

    manifest = json.loads((ROOT / "docs/ops/_fig/figures.json").read_text(encoding="utf-8"))["ops"]
    rows = json.loads((ROOT / "docs/op_knob.json").read_text(encoding="utf-8"))
    by_name = {row["op"]: row for row in rows}
    for op in ops.REGISTRY:
        if names and op.name not in names:
            continue
        row = by_name.get(op.name, {})
        knobs = set(manifest.get(op.name, {}).get("knob_dead", ()))
        knobs.update(row.get("help_sweep", {}).get("controls", ()))
        if row.get("status") == "determined":
            if row.get("a_kind") == "unused":
                knobs.add("a")
            if not row.get("b_used"):
                knobs.add("b")
        if not knobs:
            continue
        statuses, changes, tested = _help_sweep(op, sorted(knobs))
        if not row:
            row = {"op": op.name, "status": "not_applicable", "reason": "Only the figure's controls were audited"}
            rows.append(row)
        row["help_sweep"] = {"controls": statuses, "tested": tested, "levels": list(_HELP_LEVELS),
                             "companions": list(_COMPANIONS)}
        if row.get("status") == "determined":
            if changes.get("a") and row["a_kind"] == "unused":
                jumps = changes["a"]
                row["a_kind"] = "discrete" if len(jumps) < len(_HELP_LEVELS) - 1 else "continuous"
                row["breakpoints"] = jumps if row["a_kind"] == "discrete" else []
                row["breakpoint_resolution"] = float(max(np.diff(_HELP_LEVELS)))
            if "a" in changes and not row.get("a_effect"):
                row.pop("a_effect", None)
                row.pop("a_effect_per_image", None)
            if "b" in changes:
                row["b_used"] = True
                if not row.get("b_effect"):
                    row.pop("b_effect", None)
        print(f"{op.name}: {statuses} ({tested} inputs)", flush=True)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ops")
    ap.add_argument("--all-image", action="store_true")
    #: **入力は画像、出力は二値**の op(しきい値・領域抽出)。5 つの台帳のうち 4 つが
    #: この 83 本を丸ごと落としていた —— 2026-09-16、`local_max` / `dyn_threshold` の
    #: 争点を追ったら「窓が何段か」がどこにも書かれておらず、原因は測っていなかった
    #: ことだった。入力が画像なので、測り方は image->image と同じでよい。
    ap.add_argument("--all-region-out", action="store_true",
                    help="image -> region の op も測る(しきい値・領域抽出)")
    #: region -> region の op(形態学)。つまみは反復回数や構造要素の大きさを振るので
    #: ここも測る意味がある。入力は二値マスクにする。
    ap.add_argument("--all-region", action="store_true",
                    help="region -> region の op も測る(入力は二値マスク)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--audit-help", action="store_true", help="Recheck inactive controls in help and the registry")
    ap.add_argument("--json")
    a = ap.parse_args()

    if a.audit_help:
        if not a.json:
            ap.error("--audit-help requires --json")
        names = {name.strip() for name in (a.ops or "").split(",") if name.strip()}
        Path(a.json).write_text(json.dumps(_audit_help(names), indent=2, ensure_ascii=False), encoding="utf-8")
        return 0

    names = [o.strip() for o in (a.ops or "").split(",") if o.strip()]
    if a.all_image:
        idx = json.loads((ROOT / "docs" / "OP_INDEX.json").read_text(encoding="utf-8"))
        names += [o["name"] for o in idx["ops"]
                  if o["tier"] in ("registry", "color")
                  and o["in_sort"] == "image" and o["out_sort"] == "image"]
    if a.all_region_out:
        idx = json.loads((ROOT / "docs" / "OP_INDEX.json").read_text(encoding="utf-8"))
        names += [o["name"] for o in idx["ops"]
                  if o["tier"] in ("registry", "color")
                  and o["in_sort"] == "image" and o["out_sort"] == "region"]
    if a.all_region:
        idx = json.loads((ROOT / "docs" / "OP_INDEX.json").read_text(encoding="utf-8"))
        names += [o["name"] for o in idx["ops"]
                  if o["tier"] in ("registry", "color")
                  and o["in_sort"] == "region" and o["out_sort"] == "region"]
    names = list(dict.fromkeys(names))
    # ★2026-10-18(外部レビュー 0.6.0 N220 の一次検証): 以前は ``--all-region`` が大域の ``_REGION_MODE`` を
    #   立てるだけだったので、``--all-image --all-region`` を 1 回で回すと**画像の op まで二値の探針**で測り、
    #   別々に回すと 2 回目の ``--json`` が 1 回目を上書きした。結果、op_knob.json は region -> region の
    #   87 op を一度も載せておらず(461 / 567)、9-16 以降に足した image -> image の 19 op も未計測のまま
    #   だった。二値の探針は **op ごと**に、入力の型(索引の in_sort)が region のときだけ使う。
    region_in: set = set()
    if names:
        idx_all = json.loads((ROOT / "docs" / "OP_INDEX.json").read_text(encoding="utf-8"))
        region_in = {o["name"] for o in idx_all["ops"] if o.get("in_sort") == "region"}
    if a.limit:
        names = names[:a.limit]
    if not names:
        print("op を指定してください(--ops か --all-image)"); return 2

    out, tally = [], {}
    for op in names:
        globals()["_REGION_MODE"] = op in region_in
        try:
            r = measure(op)
        except Exception as e:                       # 測定器が落ちても全体は続ける
            r = {"op": op, "status": "not_applicable", "reason": f"{type(e).__name__}: {e}"[:140]}
        out.append(r)
        key = r.get("a_kind") or r["status"]
        tally[key] = tally.get(key, 0) + 1
        line = f"[{r['status']:14s}] {op:24s}"
        if r["status"] == "determined":
            line += f" a={r['a_kind']:10s} b={'使う' if r.get('b_used') else '未使用'}"
            if r.get("breakpoints"):
                line += f" 切替点 {r['breakpoints']}"
        else:
            line += " " + str(r.get("reason", ""))[:50]
        print(line)

    print("\n--- 集計 ---")
    for k, v in sorted(tally.items(), key=lambda x: -x[1]):
        print(f"  {k:16s} {v}")
    det = [r for r in out if r["status"] == "determined"]
    print(f"  b を実際に使う op: {sum(1 for r in det if r.get('b_used'))} / {len(det)}")
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\n{a.json} に書いた")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
