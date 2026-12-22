#!/usr/bin/env python3
"""作れない光学処方の探針 / Probe: how the optics ops answer prescriptions that cannot be built.

光学の op(処方を受け取る物)に、物理的に作れない・意味を持たない入力を総当たりで与え、
op ごとの答えを 4 つに分ける / Feeds physically unbuildable or meaningless prescriptions to every
optics op that consumes one and sorts each answer into four classes:

* ``REFUSED``  — ``ValueError`` で、文が入力の家族の理由に触れている(何がいけないか)/
  a ``ValueError`` whose message names the family's reason;
* ``UNCLEAR``  — ``ValueError`` だが、文が理由になっていない / a ``ValueError`` that does not say why;
* ``SILENT``   — 例外なしで値・図を返した(作れない処方なのに)/ returned a value or drawing;
* ``CRASH``    — ``ValueError`` 以外の例外(Traceback)/ any other exception (Traceback).

対照の家族(``expect="accept"``)は正しい処方で、そこで断れば ``OVER_REFUSED``(断りすぎ)と書く /
Control families are valid prescriptions; a refusal there is reported as ``OVER_REFUSED``.

入力の経路は 2 つ / Two input paths:

* ``build`` — ``raytrace.lens_system(surfaces, ...)`` に渡す(利用者が正しく API を使う経路)。
  ``lens_system`` が受けた処方は下流の全 op に渡す / the prescription goes through ``lens_system``;
  if it is accepted the built table is fed to every downstream op.
* ``raw``   — 正しい処方の table を作ってから dict を書き換える(MCP の ``fullseye_import_json`` や、
  LLM が JSON を手で書いた時と同じ。``lens_system`` の検査を通らない)/ a valid table is built and then
  edited as a dict, as an LLM writing JSON (or ``fullseye_import_json``) would; ``lens_system``'s checks
  are bypassed.

使い方 / Usage::

    PYTHONPATH=. QT_QPA_PLATFORM=offscreen python tools/probe_optics_refusal.py            # 表を標準出力へ
    PYTHONPATH=. python tools/probe_optics_refusal.py --json out.json --md out.md

op のコードは直さない(探針だけ)。決定的(乱数なし、``lens_element_drawing`` の Monte-Carlo は seed=0)。
This script only observes; it changes no op. Deterministic (the element drawing's Monte-Carlo uses seed 0).
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
import re
import sys
import time
import traceback
import warnings

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

import raytrace as RT  # noqa: E402

INF = float("inf")
NAN = float("nan")
BK7 = (1.5168, 64.17)

# --------------------------------------------------------------------------- #
# 基準の処方 / the reference prescription
# --------------------------------------------------------------------------- #
#: 両凸の単レンズ。R ±50、中心厚 5、半径 10(縁の厚さ ≈ 2.98 mm)、絞りは第 1 面。
#: Biconvex singlet, R ±50, centre 5 mm, semi-aperture 10 (edge ≈ 2.98 mm), stop on surface 0.
def base_surfaces():
    return [{"R": 50.0, "t": 5.0, "n": BK7, "ap": 10.0},
            {"R": -50.0, "t": None, "n": 1.0, "ap": 10.0}]


def two_lens_surfaces(gap):
    """2 枚の両凸、間の空気 *gap* mm / two biconvex lenses with an air gap of *gap* mm.

    向かい合う面は凸どうしなので、空気の間隔は軸上で最小(縁では 2 × 2.14 mm 広がる)。
    The facing surfaces are both convex, so the air gap is smallest on axis.
    """
    return [{"R": 20.0, "t": 6.0, "n": BK7, "ap": 9.0},
            {"R": -20.0, "t": gap, "n": 1.0, "ap": 9.0},
            {"R": 20.0, "t": 6.0, "n": BK7, "ap": 9.0},
            {"R": -20.0, "t": None, "n": 1.0, "ap": 9.0}]


def overlapping_menisci():
    """2 枚のメニスカス、軸上の空気 0.5 mm。向かい合う面(R +15 と −15、半径 9)は縁でそれぞれ 3.0 mm ずつ
    相手の側へ出るので、縁での空気の間隔は 0.5 − 6.0 = −5.5 mm(2 枚が重なる)。各レンズの縁の厚さは +6.86 mm。
    Two menisci 0.5 mm apart on axis; the facing surfaces (R +15 / −15, semi-aperture 9) each bulge 3.0 mm toward
    the other at the rim, so the air gap there is −5.5 mm (the lenses interpenetrate); each lens alone has a
    positive edge thickness of 6.86 mm.
    """
    return [{"R": 20.0, "t": 6.0, "n": BK7, "ap": 9.0},
            {"R": 15.0, "t": 0.5, "n": 1.0, "ap": 9.0},
            {"R": -15.0, "t": 6.0, "n": BK7, "ap": 9.0},
            {"R": -20.0, "t": None, "n": 1.0, "ap": 9.0}]


def _with(surfs, i, **kw):
    surfs = copy.deepcopy(surfs)
    surfs[i].update(kw)
    return surfs


# --------------------------------------------------------------------------- #
# 入力の家族 / input families
# --------------------------------------------------------------------------- #
class Family:
    """1 つの入力の家族 / one input family.

    *build*: ``lens_system`` に渡す kwargs(``None`` なら build の経路は無い)。
    *raw*: 正しい table を受けて書き換える関数(``None`` なら raw の経路は無い)。
    *reason*: 断りの文が触れるべき語の正規表現(大文字小文字を区別しない)。
    *expect*: ``"refuse"``(作れない)か ``"accept"``(対照: 正しい処方)か ``"either"``(どちらも有り得る)。
    *na*: その家族に当てはまらない op(例: 鏡だけの系に単レンズの製作図)。表では ``n/a``。
    """

    def __init__(self, fid, ja, en, build=None, raw=None, reason=r".", expect="refuse", note="", na=()):
        self.fid, self.ja, self.en, self.na = fid, ja, en, frozenset(na)
        self.build, self.raw, self.reason, self.expect, self.note = build, raw, reason, expect, note


def _raw_set(i, **kw):
    def f(sysd):
        sysd["surfaces"][i].update(kw)
        return sysd
    return f


def _raw_top(**kw):
    def f(sysd):
        sysd.update(kw)
        return sysd
    return f


def _raw_empty(sysd):
    sysd["surfaces"] = []
    return sysd


FAMILIES = [
    # ---- 対照(正しい処方。断れば断りすぎ)/ controls ----
    Family("ok_default", "対照: 既定の平凸", "control: default plano-convex",
           build=dict(), expect="accept"),
    Family("ok_biconvex", "対照: 両凸 縁 2.98 mm", "control: biconvex, edge 2.98 mm",
           build=dict(surfaces=base_surfaces(), stop=0), expect="accept"),
    Family("ok_doublet", "対照: 例の貼り合わせ", "control: example doublet",
           build="example:doublet", expect="accept"),
    Family("ok_paraboloid", "対照: 放物面鏡", "control: paraboloid mirror",
           build="example:paraboloid", expect="accept", na=("lens_element_drawing",)),
    Family("ok_asphere", "対照: 双曲面の単レンズ", "control: hyperbolic singlet",
           build="example:asphere", expect="accept"),
    Family("ok_two_lens_gap", "対照: 2 枚 空気 3 mm", "control: two lenses, 3 mm air",
           build=dict(surfaces=two_lens_surfaces(3.0), stop=0), expect="accept"),
    Family("ok_convex_faces_close", "対照: 凸どうし 空気 0.5 mm(縁で広がる)", "control: convex faces 0.5 mm apart",
           build=dict(surfaces=two_lens_surfaces(0.5), stop=0), expect="accept",
           note="縁では空気が 4.78 mm に広がる。重なりの検査がこれを断れば断りすぎ / the gap widens to 4.78 mm at the rim"),
    Family("ok_zero_air_gap_flat", "対照: 平面どうし接する空気 0", "control: flats touching (air 0)",
           build=dict(surfaces=[{"R": 50.0, "t": 5.0, "n": BK7, "ap": 10.0},
                                {"R": INF, "t": 0.0, "n": 1.0, "ap": 10.0},
                                {"R": INF, "t": 5.0, "n": BK7, "ap": 10.0},
                                {"R": -50.0, "t": None, "n": 1.0, "ap": 10.0}], stop=0), expect="accept"),
    # ---- 厚さ / thickness ----
    Family("t_negative", "厚さが負", "negative thickness",
           build=dict(surfaces=_with(base_surfaces(), 0, t=-5.0), stop=0),
           raw=_raw_set(0, t=-5.0), reason=r"\bt\b[^.]*(>= 0|negative)|thickness[^.]*negative|edge thickness"),
    Family("t_zero_glass", "ガラスの中心厚が 0(凸どうし)", "zero centre thickness of a biconvex glass",
           build=dict(surfaces=_with(base_surfaces(), 0, t=0.0), stop=0),
           raw=_raw_set(0, t=0.0), reason=r"edge thickness|thick[^.]*(zero|\b0\b)|cross|intersect"),
    Family("edge_negative", "縁の厚さが負(面が縁で交差)", "negative edge thickness (surfaces cross)",
           build=dict(surfaces=[{"R": 20.0, "t": 2.0, "n": BK7, "ap": 10.0},
                                {"R": -20.0, "t": None, "n": 1.0, "ap": 10.0}], stop=0),
           reason=r"edge thickness|cross|intersect"),
    Family("airgap_overlap", "隣のレンズと空気の間隔で重なる", "neighbouring lenses interpenetrate in the air gap",
           build=dict(surfaces=overlapping_menisci(), stop=0),
           reason=r"gap|overlap|interpenetr|intersect|cross"),
    # ---- 有効径・面の形 / aperture vs surface extent ----
    Family("ap_gt_R_sphere", "有効径が |R| を超える(球)", "semi-aperture beyond |R| (sphere)",
           build=dict(surfaces=[{"R": 8.0, "t": 9.0, "n": BK7, "ap": 9.0},
                                {"R": INF, "t": None, "n": 1.0, "ap": 9.0}], stop=0),
           reason=r"extent|\|R\||semi-aperture"),
    Family("conic_undefined", "円錐で sag が定義されない半径", "conic sag undefined at the semi-aperture",
           build=dict(surfaces=[{"R": 20.0, "t": 8.0, "n": BK7, "ap": 17.0, "k": 0.5},
                                {"R": INF, "t": None, "n": 1.0, "ap": 17.0}], stop=0),
           raw=_raw_set(0, k=30.0), reason=r"conic|extent|sag is not finite"),  # R 50, ap 10: (1+k)(ap/R)^2 = 1.24
    Family("no_ap_beyond_R", "ap 無しの面を |R| の外の光線が通る", "no ap on a surface the beam overfills (|R| < beam)",
           build=dict(surfaces=[{"R": INF, "t": 2.0, "n": BK7, "ap": 9.0},
                                {"R": -6.0, "t": None, "n": 1.0}], stop=0),
           reason=r"\|R\||extent|sag is not finite|semi-aperture|smaller than the half"),
    # ---- 光線が抜けない / rays cannot get through ----
    Family("tir_exit", "全反射で光線が抜けない(縁の帯)", "total internal reflection at the exit (outer zone)",
           build=dict(surfaces=[{"R": INF, "t": 4.0, "n": 1.9, "ap": 9.0},
                                {"R": 10.0, "t": None, "n": 1.0, "ap": 9.5}], stop=0),
           reason=r"total internal reflection at|TIR at", expect="either",
           note="一部の光線だけ全反射。NaN で報告するのは raytrace の契約(docstring)。図は? / partial TIR; NaN rays are the documented contract"),
    Family("tir_all", "全反射で 1 本も抜けない", "total internal reflection of every ray",
           build=dict(surfaces=[{"R": INF, "t": 4.0, "n": 1.9, "ap": 9.0, "tilt": (0.0, 0.0)},
                                {"R": 9.2, "t": None, "n": 1.0, "ap": 9.1}], stop=0, field=40.0),
           reason=r"total internal reflection at|TIR at"),
    Family("field_beyond_90", "視野が 90° 以上", "field angle >= 90 degrees",
           build=dict(surfaces=base_surfaces(), stop=0, field=95.0),
           raw=_raw_top(field=95.0), reason=r"field[^.]*(89|90|angle)"),
    # ---- 屈折率・波長 / index and wavelength ----
    Family("n_below_1", "屈折率が 1 未満", "refractive index below 1",
           build=dict(surfaces=_with(base_surfaces(), 0, n=0.8), stop=0),
           raw=_raw_set(0, n=0.8, n_value=0.8), reason=r"index"),
    Family("n_nan", "屈折率が NaN", "refractive index NaN",
           build=dict(surfaces=_with(base_surfaces(), 0, n=NAN), stop=0),
           raw=_raw_set(0, n=NAN, n_value=NAN), reason=r"index"),
    Family("wl_outside_glass", "波長が硝材の範囲外(N-BK7 に 5 µm)", "wavelength outside the glass data (N-BK7 at 5 um)",
           build=dict(surfaces=_with(base_surfaces(), 0, n="N-BK7"), stop=0, wavelength_um=5.0),
           raw=None, reason=r"wavelength"),
    Family("wl_negative", "波長が負", "negative wavelength",
           build=dict(surfaces=base_surfaces(), stop=0, wavelength_um=-0.5),
           raw=_raw_top(wavelength_um=-0.5), reason=r"wavelength"),
    # ---- 非有限 / non-finite numbers ----
    Family("R_nan", "R が NaN", "R is NaN",
           build=dict(surfaces=_with(base_surfaces(), 0, R=NAN), stop=0),
           raw=_raw_set(0, R=NAN), reason=r"(\bR\b|radius)[^.]*(must|non-zero)"),
    Family("R_neg_inf", "R が -inf", "R is -inf",
           build=dict(surfaces=_with(base_surfaces(), 1, R=-INF), stop=0),
           raw=_raw_set(1, R=-INF), reason=r"(\bR\b|radius)[^.]*(must|use inf)", expect="either",
           note="-inf を平面と読むなら受けてよい。+inf と同じ扱いか? / acceptable if read as a flat like +inf"),
    Family("ap_inf", "ap が inf", "ap is inf",
           build=dict(surfaces=_with(base_surfaces(), 0, ap=INF), stop=0),
           raw=_raw_set(0, ap=INF), reason=r"\bap\b|semi-aperture[^.]*(inf|finite)"),
    Family("ap_nan", "ap が NaN", "ap is NaN",
           build=dict(surfaces=_with(base_surfaces(), 0, ap=NAN), stop=0),
           raw=_raw_set(0, ap=NAN), reason=r"\bap\b|semi-aperture[^.]*(nan|finite)"),
    Family("ap_negative_raw", "ap が負(dict を手で)", "negative ap (hand-edited table)",
           raw=_raw_set(0, ap=-10.0), reason=r"\bap\b|semi-aperture"),
    Family("t_nan_raw", "t が NaN(dict を手で)", "t is NaN (hand-edited table)",
           raw=_raw_set(0, t=NAN), reason=r"\bt\b[^.]*(finite|nan)"),
    Family("R_zero_raw", "R が 0(dict を手で)", "R is 0 (hand-edited table)",
           raw=_raw_set(0, R=0.0), reason=r"\bR\b|radius"),
    # ---- 構成 / structure ----
    Family("zero_surfaces", "面の数が 0", "no surfaces",
           build=dict(surfaces=[]), raw=_raw_empty, reason=r"no surface|non-empty|empty"),
    Family("stop_out_of_range", "絞りの番号が範囲外", "stop index out of range",
           build=dict(surfaces=base_surfaces(), stop=5),
           raw=_raw_top(stop=5), reason=r"\bstop\b"),
    Family("stop_negative_raw", "絞りの番号が -1(dict を手で)", "stop index -1 (hand-edited table)",
           raw=_raw_top(stop=-1), reason=r"\bstop\b"),
    Family("mirror_tilt", "鏡に傾き 3°", "mirror with a 3 degree tilt",
           build=dict(surfaces=[{"R": -200.0, "t": 100.0, "n": 1.0, "ap": 20.0, "mirror": True,
                                 "tilt": (3.0, 0.0)}], stop=0),
           reason=r"mirror|tilt|fold|raytrace3d", expect="either",
           note="同軸の op では公差として受ける契約。断面図は noncoaxial_drawing へ回す / a tolerance for coaxial ops"),
    Family("mirror_tilt_45", "鏡に傾き 45°(折り返し)を同軸の処方で", "45 degree fold written as a coaxial tilt",
           build=dict(surfaces=[{"R": -200.0, "t": 100.0, "n": 1.0, "ap": 20.0, "mirror": True,
                                 "tilt": (45.0, 0.0)}], stop=0),
           reason=r"mirror|tilt|fold|raytrace3d",
           note="raytrace の docstring: 折り返しは raytrace3d。同軸の op は像面に届かない光線を invalid にする契約"),
    Family("image_inside_lens", "像面がレンズの中(image_mm 負)", "image plane inside the lens (negative image_mm)",
           build=dict(surfaces=base_surfaces(), stop=0, image_mm=-3.0),
           raw=_raw_top(image_mm=-3.0), reason=r"image (plane|surface)[^.]*(inside|behind|before|cuts|negative)|image_mm"),
    Family("decenter_beyond_ap", "偏心が有効径より大きい", "decenter larger than the semi-aperture",
           build=dict(surfaces=_with(base_surfaces(), 1, decenter=(0.0, 30.0)), stop=0),
           reason=r"decent"),
]


# --------------------------------------------------------------------------- #
# op の列 / the ops probed
# --------------------------------------------------------------------------- #
def _ops():
    import lensimage as LI
    import optdraw as OD
    import raytrace3d as R3
    return [
        ("paraxial_trace", lambda s: RT.paraxial_trace(s)),
        ("spot_stats", lambda s: RT.spot_stats(s, rings=4)),
        ("ray_fan", lambda s: RT.ray_fan(s, n=11)),
        ("opd_map", lambda s: RT.opd_map(s, size=24)),
        ("psf_from_opd", lambda s: LI.psf_from_opd(s, oversample=2)),
        ("through_focus_mtf", lambda s: LI.through_focus_mtf(s, frequency_cpmm=(10.0,), defocus_mm=(0.0,))),
        ("lens_section_drawing", lambda s: OD.lens_section_drawing(s)),
        ("lens_element_drawing", lambda s: OD.lens_element_drawing(s, trials=10, seed=0)),
        ("noncoaxial_trace", lambda s: R3.noncoaxial_trace(s, rings=2)),
        ("noncoaxial_drawing", lambda s: OD.noncoaxial_drawing(s)),
    ]


# --------------------------------------------------------------------------- #
# 結果の要約 / summarising a returned value
# --------------------------------------------------------------------------- #
def _nan_count(obj, depth=0):
    """入れ子の中の非有限な float の数 / count non-finite floats in a nested value."""
    if depth > 6:
        return 0
    if isinstance(obj, float):
        return 0 if math.isfinite(obj) else 1
    if isinstance(obj, np.ndarray) and obj.dtype.kind == "f":
        return int(np.size(obj) - np.isfinite(obj).sum())
    if isinstance(obj, dict):
        return sum(_nan_count(v, depth + 1) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return sum(_nan_count(v, depth + 1) for v in obj[:400])
    return 0


def summarise(op, out):
    """返り値から、黙って変な値かを読む短い要約 / a short summary of what came back."""
    try:
        if op == "paraxial_trace":
            return "efl=%.4g bfl=%.4g" % (out["efl"], out["bfl"])
        if op == "spot_stats":
            return "rms=%.4g n_rays=%s n_vignetted=%s" % (out["rms_radius"], out["n_rays"], out["n_vignetted"])
        if op == "ray_fan":
            ys = np.asarray(out[1] if isinstance(out, (tuple, list)) else out, dtype=float)
            return "fan finite %d/%d" % (int(np.isfinite(ys).sum()), ys.size)
        if op == "opd_map":
            a = np.asarray(out, dtype=float)
            return "opd nonzero %d/%d, max|W|=%.3g" % (int((a != 0).sum()), a.size,
                                                       float(np.nanmax(np.abs(a))) if a.size else NAN)
        if op == "psf_from_opd":
            a = np.asarray(out, dtype=float)
            return "psf sum=%.4g finite=%s" % (float(np.nansum(a)), bool(np.isfinite(a).all()))
        if op == "through_focus_mtf":
            return "mtf keys=%s nonfinite=%d" % (sorted(out)[:4], _nan_count(out))
        if op in ("lens_section_drawing", "lens_element_drawing", "noncoaxial_drawing"):
            vals = out.get("values", {})
            return "entities=%d nonfinite_values=%d" % (len(out.get("entities", ())), _nan_count(vals))
        if op == "noncoaxial_trace":
            return "nonfinite=%d" % _nan_count(out)
    except Exception as e:  # 要約の失敗は結果の分類に入れない / never reclassify on a summary failure
        return "summary failed: %s" % type(e).__name__
    return type(out).__name__


# --------------------------------------------------------------------------- #
# 分類 / classification
# --------------------------------------------------------------------------- #
def classify(fn, reason_re, expect):
    """``fn()`` を走らせて (class, detail) を返す / run ``fn()`` and return (class, detail)."""
    t0 = time.perf_counter()
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        with np.errstate(all="warn"):
            try:
                out = fn()
            except ValueError as e:
                msg = str(e).splitlines()[0][:220]
                if expect == "accept":
                    return "OVER_REFUSED", msg, len(w), time.perf_counter() - t0
                if re.search(reason_re, msg, re.I):
                    return "REFUSED", msg, len(w), time.perf_counter() - t0
                return "UNCLEAR", msg, len(w), time.perf_counter() - t0
            except Exception as e:  # noqa: BLE001 — 探針は全部の例外を記録する / the probe records every exception
                tb = traceback.extract_tb(e.__traceback__)[-1]
                where = "%s:%d" % (os.path.basename(tb.filename), tb.lineno)
                return "CRASH", "%s: %s @ %s" % (type(e).__name__, str(e)[:160], where), len(w), \
                    time.perf_counter() - t0
    return ("OK" if expect == "accept" else "SILENT"), out, len(w), time.perf_counter() - t0


def _build(fam):
    if isinstance(fam.build, str) and fam.build.startswith("example:"):
        return lambda: RT.example_system(fam.build.split(":", 1)[1])
    return lambda: RT.lens_system(**copy.deepcopy(fam.build))


def run(families=None, ops=None):
    """全部の家族 × op を走らせ、行の列を返す / run every family × op and return the rows."""
    ops = ops or _ops()
    rows = []
    for fam in families or FAMILIES:
        if fam.build is not None:
            cls, out, nw, dt = classify(_build(fam), fam.reason, fam.expect)
            downstream = out if cls in ("SILENT", "OK") else None
            rows.append({"family": fam.fid, "path": "build", "op": "lens_system", "class": cls,
                         "detail": "accepted" if cls in ("SILENT", "OK") else out, "warnings": nw,
                         "seconds": round(dt, 3)})
            if downstream is not None:
                for name, f in ops:
                    if name in fam.na:
                        continue
                    c2, o2, nw2, dt2 = classify(lambda f=f: f(copy.deepcopy(downstream)), fam.reason, fam.expect)
                    rows.append({"family": fam.fid, "path": "build", "op": name, "class": c2,
                                 "detail": summarise(name, o2) if c2 in ("SILENT", "OK") else o2,
                                 "warnings": nw2, "seconds": round(dt2, 3)})
        if fam.raw is not None:
            sysd = fam.raw(RT.lens_system(surfaces=base_surfaces(), stop=0))
            for name, f in ops:
                c2, o2, nw2, dt2 = classify(lambda f=f: f(copy.deepcopy(sysd)), fam.reason, fam.expect)
                rows.append({"family": fam.fid, "path": "raw", "op": name, "class": c2,
                             "detail": summarise(name, o2) if c2 in ("SILENT", "OK") else o2,
                             "warnings": nw2, "seconds": round(dt2, 3)})
    return rows


# --------------------------------------------------------------------------- #
# vision_setup_drawing(処方ではなく optscene のレイアウトを受ける)/ layout families
# --------------------------------------------------------------------------- #
def run_layout():
    """``optscene.vision_layout`` → ``optdraw.vision_setup_drawing`` の家族 / layout families."""
    import optscene as OS
    import optdraw as OD
    sensor = lambda **k: OS.sensor_spec(**{"pixel_um": 3.45, "resolution": (640, 480), **k})  # noqa: E731
    lens = lambda **k: OS.lens_spec(**{"focal_mm": 25.0, "f_number": 4.0, "working_distance_mm": 200.0, **k})  # noqa: E731
    light = lambda: OS.light_spec(kind="ring", wavelength_nm=630.0, radius_mm=40.0, height_mm=60.0)  # noqa: E731
    fams = [
        ("ok_layout", "対照: f25 F4 WD200", "accept", lambda: (sensor(), lens(), light()), r"."),
        ("wd_lt_focal", "作動距離 < 焦点距離(実像ができない)", "refuse",
         lambda: (sensor(), lens(working_distance_mm=10.0), light()), r"working|focal|exceed"),
        ("focal_negative", "焦点距離が負", "refuse", lambda: (sensor(), lens(focal_mm=-25.0), light()),
         r"focal|> 0|positive"),
        ("fno_zero", "F 値が 0", "refuse", lambda: (sensor(), lens(f_number=0.0), light()), r"f_number|> 0|positive|F"),
        ("fno_below_half", "F 値 0.3(NA > 1 の空気中)", "refuse", lambda: (sensor(), lens(f_number=0.3), light()),
         r"f_number|NA|0\.5|numerical"),
        ("pixel_nan", "画素が NaN", "refuse", lambda: (sensor(pixel_um=NAN), lens(), light()), r"pixel|finite|nan"),
        ("tilt_95", "カメラの傾き 95°", "refuse", lambda: (sensor(), lens(), light()), r"tilt|angle"),
    ]
    rows = []
    for fid, ja, expect, make, rre in fams:
        def build(make=make, fid=fid):
            s, l_, li = make()
            return OS.vision_layout(s, l_, li, tilt_deg=95.0 if fid == "tilt_95" else 0.0)
        cls, out, nw, dt = classify(build, rre, expect)
        rows.append({"family": fid, "path": "layout", "op": "vision_layout", "class": cls,
                     "detail": "accepted" if cls in ("SILENT", "OK") else out, "warnings": nw,
                     "seconds": round(dt, 3)})
        if cls in ("SILENT", "OK"):
            c2, o2, nw2, dt2 = classify(lambda out=out: OD.vision_setup_drawing(out), rre, expect)
            det = o2
            if c2 in ("SILENT", "OK"):
                v = o2.get("values", {})
                det = "wd=%s fov=%s dof=%s nonfinite=%d" % (v.get("working_distance"), v.get("fov_mm"),
                                                            v.get("dof_mm"), _nan_count(v))
            rows.append({"family": fid, "path": "layout", "op": "vision_setup_drawing", "class": c2,
                         "detail": det, "warnings": nw2, "seconds": round(dt2, 3)})
    return rows, {fid: ja for fid, ja, *_ in fams}


# --------------------------------------------------------------------------- #
# 表 / tables
# --------------------------------------------------------------------------- #
ABBR = {"REFUSED": "R", "UNCLEAR": "U", "SILENT": "S", "CRASH": "C", "OK": "ok", "OVER_REFUSED": "OVER"}


def matrix_md(rows, titles):
    ops = []
    for r in rows:
        if r["op"] not in ops:
            ops.append(r["op"])
    keys = []
    for r in rows:
        k = (r["family"], r["path"])
        if k not in keys:
            keys.append(k)
    cell = {(r["family"], r["path"], r["op"]): ABBR[r["class"]] for r in rows}
    out = ["| family | path | " + " | ".join(ops) + " |", "|---|---|" + "---|" * len(ops)]
    for fid, path in keys:
        title = titles.get(fid, "").replace("|", "\\|")     # 題の |R| が表の列を割らないように
        out.append("| %s %s | %s | " % (fid, title, path)
                   + " | ".join(cell.get((fid, path, o), "·") for o in ops) + " |")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", help="write every row (with the message / summary) to this JSON file")
    ap.add_argument("--md", help="write the matrix and the detail rows as Markdown to this file")
    ap.add_argument("--family", action="append", help="probe only these family ids")
    a = ap.parse_args(argv)
    fams = [f for f in FAMILIES if not a.family or f.fid in a.family]
    rows = run(fams)
    lrows, ltitles = run_layout() if not a.family else ([], {})
    titles = {f.fid: f.ja for f in FAMILIES}
    titles.update(ltitles)
    allrows = rows + lrows
    md = ["# optics refusal probe", "",
          "R = REFUSED(理由つきで断る), U = UNCLEAR(断るが理由が無い), S = SILENT(黙って返す), "
          "C = CRASH(ValueError 以外), ok = 対照が通った, OVER = 対照を断った, · = 経路なし", "",
          matrix_md(rows, titles), "", matrix_md(lrows, titles) if lrows else "", "", "## detail", "",
          "| family | path | op | class | detail |", "|---|---|---|---|---|"]
    for r in allrows:
        md.append("| %s | %s | %s | %s | %s |" % (r["family"], r["path"], r["op"], r["class"],
                                                  str(r["detail"]).replace("|", "/")))
    text = "\n".join(md)
    if a.md:
        with open(a.md, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
    if a.json:
        with open(a.json, "w", encoding="utf-8", newline="\n") as f:
            json.dump(allrows, f, ensure_ascii=False, indent=1, default=str)
    print(text)
    counts = {}
    for r in allrows:
        counts[r["class"]] = counts.get(r["class"], 0) + 1
    print("\ncounts:", json.dumps(counts, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
