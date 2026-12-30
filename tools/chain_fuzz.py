# -*- coding: utf-8 -*-
"""chain_fuzz — 型で op を繋ぐ拡散・収束ファザー(ops3d + ops1d)。

進化レジストリの流儀を目録全体へ: 型互換な op をランダムに連鎖(拡散)し、
失敗を署名でまとめて最小再現に絞る(収束)。狙いは「単体テストは通るが
**op の出力を次の op が食うと壊れる**」クラスの不具合 — 型契約の嘘、
タプル/リスト梱包の不一致、NaN の漏出、想定外の例外種。

判定の分類:
  CONTRACT  ValueError で明確な文言 = fail-closed が仕事をした(白)
  SUSPECT   それ以外の例外(TypeError/IndexError/KeyError/…)= 契約の穴
  NONFINITE 有限入力から NaN/Inf が無言で出た = 毒の漏出
  TYPEMISS  目録の宣言 out 型と実際の返りが違う = 型の嘘
  GROWTH    産物が pool 上限超(拡大系の指数増殖)= 記録して捨てる
  SLOW      1 op が閾値超(既定 10s)= 性能スメル

再現性: 連鎖 i は master seed から導いた **連鎖固有 seed** で回る(共有 rng
だと i 番目だけを後から再現できないため)。各 findings はその ``seed`` を
持つので、``--minimize`` が正確に再走できる。

使い方:
    py -3.11 tools/chain_fuzz.py --chains 400 --length 6 --seed 0
    py -3.11 tools/chain_fuzz.py --minimize out/chain_fuzz.jsonl   # 全署名を短縮
    py -3.11 tools/chain_fuzz.py --minimize out/chain_fuzz.jsonl --only vol_frangi
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import tempfile
import re
import sys
import time
import traceback
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

# ★カタログ・ヒント・アダプタは出荷モジュール ``typed_catalog`` が正本(2026-09-05)。
# 以前はここに住んでいて、backends_typed が tools/ を sys.path に足して読んでいた ——
# その結果 wheel では tb_* 143 op が黙って消えていた。向きを逆にした。
from typed_catalog import (ADAPTERS, OP_PARAM_HINTS, PARAM_HINTS,  # noqa: F401
                           _registry_adapters, catalog)

SLOW_S = 10.0


# --------------------------------------------------------------------------- #
# 型 → 生成器(小さく・決定的に。voxel は 16^3 で全 op が秒未満)               #
# --------------------------------------------------------------------------- #
def _ball_vol(rng, n=16):
    z, y, x = np.mgrid[0:n, 0:n, 0:n].astype(np.float64)
    c = n / 2.0
    v = ((z - c) ** 2 + (y - c) ** 2 + (x - c) ** 2 <= (n * 0.3) ** 2).astype(np.float64)
    return np.clip(v + 0.05 * rng.standard_normal(v.shape), 0.0, 1.0)


def _points(rng, n=160):
    return rng.random((n, 3)) * 10.0


def _mesh(rng):
    """三角形メッシュ ``(V (nv,3) float, F (nf,3) int)``。**3 種を必ず混ぜる**。

    2026-09-02 まで、この関数は定義だけあって ``make_generators()`` から
    **一度も参照されていなかった**(実測)。mesh は convex_hull / poisson_lite /
    alpha_shape_mesh / voxel_to_mesh が産むので型到達可能性としては到達側に
    入るが、種が無いと「同じ連鎖の中で先に生成 op が引かれた場合だけ」到達する
    = keypoints で実測した未到達パターンそのものになる。

    3 種を混ぜるのは分岐を全部踏ませるため:
      * 凸包 — 頂点数の多い一般の閉曲面(いちばん現実の走査に近い)。
      * 直方体 — 巻きが厳密に外向きの閉多面体。``cull_backfaces=True`` で
        「裏面だから当たらない」経路が確実に立つ。
      * 平面パッチ(2 三角形の開いた面)— 大半の視線が **miss** する。miss の
        NaN 経路と「当たり 0 の欠陥領域」を踏むのはこれだけ。
    片方だけだと cadmap の backface / miss 分岐が一度も走らない。
    """
    r = rng.random()
    if r < 0.5:
        import meshrepair                                # noqa: PLC0415
        return meshrepair.convex_hull(_points(rng, 60))
    if r < 0.8:
        h = 1.0 + rng.random(3) * 3.0
        V = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
                      [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], float) * h
        F = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7],
                      [0, 1, 5], [0, 5, 4], [3, 7, 6], [3, 6, 2],
                      [0, 4, 7], [0, 7, 3], [1, 2, 6], [1, 6, 5]], np.int64)
        return V, F
    a, b = 1.0 + 3.0 * rng.random(2)
    V = np.array([[-a, -b, 0.0], [a, -b, 0.0], [a, b, 0.0], [-a, b, 0.0]])
    return V, np.array([[0, 2, 1], [0, 3, 2]], np.int64)


def _labels(rng):
    """整数ラベル。**2-D 画像と 3-D volume を必ず混ぜて出す**。

    2026-09-02 実測: 種が 2-D だけだと **3-D を要求する消費側が一度も走らない**。
    ``vol_region_props`` は 3-D を期待し 2-D を documented ValueError で拒否する
    ので、2-D しか無いプールでは毎回 fail-closed し、「同じ連鎖の中で先に
    vol_label が引かれた場合だけ」到達する = ``counts`` を ``signal`` に相乗り
    させていたときと同じ罠(実測でこの op は 1500 連鎖の未到達 75 件に入っていた)。
    逆に 3-D だけにすると 2-D を要求する ``cad_defect_to_cad`` /
    ``illuminant_from_dichromatic_planes`` が走らなくなるので、**両方**を出す。
    3-D は球ファントムの連結成分ラベルにする(真の成分数が分かっている)。
    """
    if rng.random() < 0.5:
        return _labels_2d(rng)
    import volops                                          # noqa: PLC0415
    return volops.vol_label(_ball_vol(rng) > 0.5, 26)[0]


def _labels_2d(rng):
    """2-D の整数ラベル画像 (H,W)(背景 0 + 矩形領域 2-3 個)。

    **これが無いと 2-D ラベルを食う op は永久に実行されない**(実測):
    ``labels`` を出す既存 op は 7 つあるが、``label_components`` / ``vol_label``
    / ``vol_watershed`` は **(D,H,W) の 3-D**、``region_growing`` /
    ``euclidean_cluster`` / ``plane_segmentation`` / ``segment_rigid_motions``
    は **(N,) の 1-D** で、**2-D のラベル画像を産む op が 1 つも無い**。
    実測 (2026-09-02, 1500 連鎖): 種を置かないと ``cad_defect_to_cad`` は
    引かれても毎回 ``labels must be a 2-D (H, W) label image, got (160,)`` で
    fail-closed し、**一度も実行されないまま「発見ゼロ」に見えた**。
    (同じ穴を ``illuminant_from_dichromatic_planes`` は専用 arg builder で
    自前のラベルを作って回避している。)
    """
    h = int(rng.integers(24, 49))
    w = int(rng.integers(24, 49))
    lab = np.zeros((h, w), np.int32)
    for k in range(1, int(rng.integers(2, 4))):
        r0 = int(rng.integers(0, h - 6))
        c0 = int(rng.integers(0, w - 6))
        lab[r0:r0 + int(rng.integers(3, 7)), c0:c0 + int(rng.integers(3, 7))] = k
    return lab


def _match_vector(rng):
    """``match`` 型の種: 乱数の矩形の (面積 [px], 重心の行 [px], 重心の列 [px])。

    2-D 登録簿の ``area_center`` と同じ並び。値は矩形から閉形式で決まる(面積 = h*w、
    重心 = 角 + (辺 - 1) / 2)ので、取り出した成分を真値と照合できる。

    ★渡された ``rng`` は**進めない**(2026-11-04)。種のプールは 1 本の乱数列から
    型名の順(台帳の探針 ``ledger_contracts._run`` は sorted、連鎖ファズは辞書順)に
    引くので、後から足した型が列を消費すると、それより後ろの型(mesh / sweep / video /
    volseq / voxel …)の種が全部ずれ、W1 と無関係な既存 op の「効かないつまみ」判定が
    10 件増え 5 件減った(PR #244 で実測)。値は ``rng`` の状態から決定的に導いた
    子の乱数列で引く: 同じ状態なら同じ値、状態が違えば違う値、親の列は 1 つも進まない。
    """
    import hashlib
    st = repr(rng.bit_generator.state).encode("utf-8")
    sub = np.random.default_rng(int.from_bytes(hashlib.sha256(b"match:" + st).digest()[:8], "little"))
    h, w = (int(v) for v in sub.integers(2, 12, size=2))
    r0, c0 = (int(v) for v in sub.integers(0, 20, size=2))
    return np.array([float(h * w), r0 + (h - 1) / 2.0, c0 + (w - 1) / 2.0])


def _contour_xld(rng):
    """``contour`` 型の種: 円を描いた XLD 輪郭の dict(``{"shape", "cs"}``、座標は (row, col))。

    2-D 登録簿の ``threshold_sub_pix`` / ``edges_sub_pix`` の出口と同じ形。型つき台帳の中では
    ``fit_circle_xld``(W2、2026-11-03)だけが ``contour`` を受け、台帳の側に産む op が無いので、
    種が無いと到達できない(tests/test_chain_fuzz_minimize.py の不動点の門、2026-11-04 の統合で赤)。
    半径と中心は真値として閉形式で決まる(円周上の点 + 0.05 px の雑音)。

    ★``_match_vector`` と同じく渡された ``rng`` は**進めない**: 種のプールは 1 本の乱数列から
    型名の順に引くので、後から足した型が列を消費すると、それより後ろの型の種が全部ずれる。
    """
    import hashlib
    st = repr(rng.bit_generator.state).encode("utf-8")
    sub = np.random.default_rng(int.from_bytes(hashlib.sha256(b"contour:" + st).digest()[:8], "little"))
    r = float(sub.uniform(6.0, 14.0))
    cy, cx = (float(v) for v in sub.uniform(16.0, 32.0, size=2))
    t = np.linspace(0.0, 2.0 * np.pi, 48, endpoint=False)
    pts = np.column_stack([cy + r * np.sin(t), cx + r * np.cos(t)]) + 0.05 * sub.standard_normal((48, 2))
    return {"shape": (48, 48), "cs": [pts]}


def _shape_table(rng):
    """``shapetable`` 型の種: 32x32 の画像に円 2 つと長穴 1 つが載った、最小の行だけの表。

    ``detect_shapes`` が産む型だが、プールの image2d は雑音なので表が空になり、図面の op が毎回
    「形が無い」で断る。形の載った表を種に置いて、描く側の op が実際に走るようにする。
    ``_contour_xld`` と同じく渡された ``rng`` は進めない。C2 は線で描いた円(``stroke``)で、``shapes_image`` の
    ``line_width`` が効く(2026-12-24、塗るだけの表では効かなかった)。
    """
    return {"kind": "shapetable", "image_shape": [32, 32], "unit": "px", "units_per_pixel": None, "background": 0.1,
            "shapes": [{"id": "C1", "type": "circle", "cx": 8.0, "cy": 9.0, "r": 4.0, "size": {"diameter": 8.0}},
                       {"id": "C2", "type": "circle", "cx": 23.0, "cy": 9.0, "r": 4.0, "size": {"diameter": 8.0},
                        "line_drawing": True, "stroke": 0.9},
                       {"id": "S1", "type": "slot", "cx": 16.0, "cy": 23.0, "l1": 9.0, "l2": 3.5, "angle_deg": 0.0,
                        "size": {"length": 18.0, "width": 7.0}}],
            "relations": []}


def _score_volume(rng):
    """ピークを 1 つ持つ異方性ガウスの相関 volume(サブボクセル精緻化の入力)。

    軸ごとに幅を変えてあるので、軸別の放物線当てはめと全 Hessian 法の差が
    実際に現れる。中心は格子からわざと外して置く(整数ピークにすると
    サブボクセル精緻化が「何もしない」経路しか通らない)。
    """
    n = 16
    z, y, x = np.mgrid[0:n, 0:n, 0:n].astype(np.float64)
    c = 7.5 + rng.uniform(-1.5, 1.5, size=3)
    s = rng.uniform(1.5, 3.0, size=3)
    return np.exp(-(((z - c[0]) / s[0]) ** 2 + ((y - c[1]) / s[1]) ** 2
                    + ((x - c[2]) / s[2]) ** 2) / 2.0)


def _motion_clip(rng):
    """既知の振幅・周波数でサブピクセル並進させた格子のクリップ。

    乱数フレームを積んでも「振動している」ことにはならず、帯域通過も位相増幅も
    意味を持たない。合成の前方モデルを種にすると、増幅後の変位が alpha*d に
    なるという**閉形式の真値**がプールの中に入る。
    """
    import motionmag                                     # noqa: PLC0415
    return motionmag.synthesize_translation(
        (32, 32), 32, amplitude_px=float(rng.uniform(0.05, 0.5)),
        frequency_hz=4.0, fps=32.0,
        direction_deg=float(rng.uniform(0.0, 180.0)),
        noise_sigma=float(rng.uniform(0.0, 0.02)),
        seed=int(rng.integers(0, 1 << 31)))


def _quat_image(rng):
    """四元数画像。**2 種類を必ず混ぜて出す**。

    色の四元数 (0,R,G,B) とモノジェニック信号は形が同じ (H,W,4) だが意味が
    違い、取り違えても例外は出ない(色画像の方位を測ると滑らかで
    もっともらしい atan2(G,R) 地図が返る)。片方しか種に置かないと、
    相手側の op が永久に fail-closed のまま「発見ゼロ」に見える。
    """
    import quatimage                                    # noqa: PLC0415
    if rng.random() < 0.5:
        return quatimage.monogenic_signal(rng.random((32, 32)), wavelength_px=8.0)
    import photometric                                  # noqa: PLC0415
    import specularity                                  # noqa: PLC0415
    return quatimage.rgb_to_quaternion(specularity.dichromatic_render(
        photometric.surface_normals(
            6.0 * np.exp(-((np.arange(32)[:, None] - 16.0) ** 2
                           + (np.arange(32)[None, :] - 16.0) ** 2) / 200.0)),
        (0.80, 0.55, 0.35), (0.30, 0.20, 1.0), specular=0.5, shininess=48.0))


def _beat_cube(rng):
    """FMCW ビート立方体(アンテナ, チャープ, サンプル)の複素。

    **4 素子で出すのが要点**: 既定の 1 素子だと開口が無く、ビームフォーミング
    2 op が毎回「開口が無い」で fail-closed になって一度も実行されない
    (= 「頑健だから発見ゼロ」と「未実行」が区別できなくなる)。
    """
    import rangedoppler                                  # noqa: PLC0415
    d = rangedoppler.fmcw_design(n_samples=32, n_chirps=16, n_antennas=4)
    dr, dv = d["range_bin_m"], d["velocity_bin_ms"]
    n = int(rng.integers(1, 4))
    return rangedoppler.fmcw_beat_simulate(
        ranges_m=[float(rng.integers(1, 30)) * dr for _ in range(n)],
        velocities_ms=[float(rng.integers(-7, 8)) * dv for _ in range(n)],
        angles_deg=[float(rng.uniform(-60.0, 60.0)) for _ in range(n)],
        amplitudes=[float(rng.uniform(0.3, 1.0)) for _ in range(n)],
        n_samples=32, n_chirps=16, n_antennas=4,
        noise_sigma=float(rng.uniform(0.0, 0.05)),
        seed=int(rng.integers(0, 1 << 31)))


def _photon_counts(rng):
    """光子カウントヒストグラム(非負・時間 bin 添字)。

    合成ではなく **実データと同じ作り方**にしてある: 既知距離の dToF 復路と
    背景光を足して Poisson 標本化する。適当な非負乱数を渡すと「山が 1 つある」
    という前提の op(ピーク探索・寿命フィット)が現実に無い形を食うことになる。
    """
    import photoncount                                   # noqa: PLC0415
    return photoncount.tcspc_simulate(
        distance_m=float(rng.uniform(0.5, 3.5)), bins=256, bin_ps=100.0,
        signal_photons=float(rng.uniform(100.0, 2000.0)),
        ambient_photons=float(rng.uniform(0.0, 500.0)),
        irf_fwhm_ps=500.0, seed=int(rng.integers(0, 1 << 31)))


def _jones_vec(rng):
    """Jones ベクトル (Ex, Ey): 長さ 2 の complex。単位強度に正規化。"""
    v = rng.standard_normal(2) + 1j * rng.standard_normal(2)
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else np.array([1.0 + 0j, 0.0 + 0j])


def _stokes_vec(rng):
    """Stokes ベクトル (S0..S3): 長さ 4 の実で、偏光度 <= 1 を必ず満たす。

    ここを満たさない値を入れると mueller_apply/stokes_analyze の fail-closed が
    正しく発火するだけで、偏光ファミリの実経路は一度も通らない。"""
    d = rng.standard_normal(3)
    d /= max(float(np.linalg.norm(d)), 1e-12)
    return np.concatenate([[1.0], d * float(rng.uniform(0.0, 1.0))])


def _conn_graph(rng):
    """conn_graph(2026-09-20、conngraph 族): 12 ノード 2 クリークの重みつき有向グラフ。

    ★一様乱数の行列にしない —— 成分数・モジュラリティ・rich club・モチーフは
    構造の無い入力では「どのノブでも同じ数」を返し、口が動いているかを測れない。
    内側は全結合(重み 1..5)、クリーク間は橋 2 本(重み 0.5)。橋の重みだけ乱数。
    """
    W = np.zeros((12, 12))
    for base in (0, 6):
        for i in range(6):
            for j in range(6):
                if i != j:
                    W[base + i, base + j] = 1.0 + (i * 7 + j * 3) % 5
    W[5, 6] = float(rng.uniform(0.2, 0.8))
    W[11, 0] = float(rng.uniform(0.2, 0.8))
    return W


def _synapse_table(rng):
    """synapse_table: `_conn_graph` の非零要素を (pre, post, count) の行にした表(count は整数)。"""
    W = _conn_graph(rng)
    pre, post = np.nonzero(W)
    return np.stack([pre, post, np.ceil(W[pre, post])], axis=1).astype(np.float64)


def _patch_tokens(rng, size=32, patch=8):
    """滑らかな画像を patch x patch で切った (T, patch²) の列。llmcore の種。"""
    y, x = np.mgrid[0:size, 0:size]
    img = 0.5 + 0.5 * np.sin(x / 5.0) * np.cos(y / 7.0) + 0.02 * rng.standard_normal((size, size))
    n = size // patch
    return img.reshape(n, patch, n, patch).transpose(0, 2, 1, 3).reshape(n * n, patch * patch)


def make_generators():
    return {
        "voxel": _ball_vol,
        # llmcore(2026-09-24): tokens は**画像パッチ**を種にする。★一様乱数だと
        # どの行も似た向きになり、注意の重みが全行ほぼ一様になって「走ったが
        # 意味のある出力でない」側に落ちる。滑らかな画像を 8x8 で切ると、
        # 近い場所のパッチが近い向きを向く = 注意が構造を持つ。
        "tokens": _patch_tokens,
        # attnmap: 上の tokens から実際に作った注意行列(行和 1 の本物)。
        "attnmap": lambda rng: __import__("llmcore").attention_weights(
            __import__("llmcore").attention_scores(_patch_tokens(rng), _patch_tokens(rng))),
        # conngraph(2026-09-20): 新語 2 つの種
        "conn_graph": _conn_graph,
        "synapse_table": _synapse_table,
        # table(列名 → 配列)の種。segcompare の配線 op が読む {pre, post} の座標表にしてある ——
        # 他の table を受ける op(graph_edge_consensus 等)は列名を見て断るので、嘘にはならない。
        "table": lambda rng: {"pre": rng.uniform(0, 32, (12, 2)), "post": rng.uniform(0, 32, (12, 2))},
        "points": _points,
        "image2d": lambda rng: rng.random((32, 32)),
        "depth": lambda rng: 1.0 + rng.random((32, 32)),
        "images": lambda rng: [rng.random((32, 32)) for _ in range(4)],
        "normals": lambda rng: (lambda v: v / np.linalg.norm(v, axis=1, keepdims=True))(
            rng.standard_normal((160, 3))),
        "signal": lambda rng: np.sin(np.linspace(0, 8 * np.pi, 256)) + 0.1 * rng.standard_normal(256),
        # 事象の位置(点過程)—— point_spectrum の入口。★**一様乱数だけにしない**:
        # 周期成分が無いと「周期を見つける op」の意味のある挙動を一度も踏まないので、
        # 周期 17.0 の列に 12 個の無関係な事象を混ぜた**構造データ**を種にする
        # (乱数だけの試験は構造の欠陥を隠す、というこの repo の規律)。
        "positions": lambda rng: np.sort(np.concatenate([
            np.arange(3.0, 200.0, 17.0)
            + rng.normal(0.0, 0.4, np.arange(3.0, 200.0, 17.0).size),
            rng.uniform(0.0, 200.0, 12)])),
        "vector": lambda rng: (lambda v: v / np.linalg.norm(v))(rng.standard_normal(3)),
        "pose": lambda rng: (np.eye(3), np.zeros(3)),
        "measurement": lambda rng: float(rng.random()),
        "angle": lambda rng: float(rng.uniform(0, 90)),
        "position": lambda rng: (8.0, 8.0, 8.0),
        "sdf": lambda rng: _ball_vol(rng) - 0.5,
        "cloud": lambda rng: _cloud(np.random.default_rng(20261227)),    # 自分の乱数: 後ろの型の値をずらさない
        "gaussians": lambda rng: {"mu": _points(rng, 40), "sigma": np.full(40, 0.3),
                                  "w": np.full(40, 1.0 / 40)},
        # HALCON の complex 画像形式に対応(cx_fft の出力レイアウト = 中心 DC)
        "cimage": lambda rng: np.fft.fftshift(np.fft.fft2(rng.random((32, 32)))),
        # organized 系(H,W,3)— (N,3) の points/normals とは別型
        "pointmap": lambda rng: rng.random((16, 16, 3)) * 8.0,
        "normalmap": lambda rng: np.dstack([np.zeros((16, 16)), np.zeros((16, 16)),
                                            np.ones((16, 16))]),
        # 数学ファミリ(opsmath): matrix は image2d(32²固定)より小さい一般行列
        "matrix": lambda rng: rng.standard_normal(
            (int(rng.integers(2, 12)), int(rng.integers(2, 12)))),
        "roots": lambda rng: rng.standard_normal(6) + 1j * rng.standard_normal(6),
        # cpoints = 複素平面の順序つき点列(閉曲線)。tier2 複素解析の入口は
        # 「一様サンプルの単位円」— これなら Laurent 係数(円限定)も通り、
        # 写像 op の像(退化した輪郭)が下流へ回って敵対入力にもなる
        "cpoints": lambda rng: np.exp(
            2j * np.pi * np.arange(64, dtype=np.float64) / 64.0),
        # 光学ファミリ(opsoptics)の偏光 2 語。長さ固定 + 物理制約つきなので
        # signal/cpoints へ相乗りさせると常に CONTRACT にしかならない(=偏光
        # 連鎖を一度も通らない)ため専用プールにする
        "jones": _jones_vec,
        "stokes": _stokes_vec,
        # ライトフィールド = 4-D (V,U,H,W)。空間サイズを image2d と揃えた 32x32
        # にしてあるので、2 入力の lf_all_in_focus(lightfield + image2d)が
        # ファザーの中で実際に噛み合う
        "lightfield": lambda rng: __import__("lightfield").lf_synthesize(
            (0.0, 1.0), angular=(3, 3), shape=(32, 32),
            seed=int(rng.integers(0, 1000)))[0],
        # 四元数画像 (H,W,4)、順序 (w,x,y,z)
        "qimage": _quat_image,
        # z 走査スタック (Z,H,W)。既知の高さ地図から合成するので真値が厳密
        "zscan": lambda rng: __import__("interferometry").csi_stack_simulate(
            5.0 + 2.0 * rng.random((16, 16)), 0.0, 0.05, 241, 0.6,
            envelope_fwhm_um=2.8258,
            reflectivity=0.4 + 0.6 * rng.random((16, 16)),
            noise=float(rng.uniform(0.0, 0.01)),
            seed=int(rng.integers(0, 1 << 31))),
        # 掃引 1-D。**2 種を必ず混ぜる**(干渉信号とスペクトル)。片方だけだと
        # 相手側の op が永久に fail-closed のまま「発見ゼロ」に見える
        "sweep": lambda rng: (
            __import__("interferometry").csi_signal_simulate(
                4.0 + 4.0 * rng.random(), 0.0, 0.05, 241, 0.6,
                envelope_fwhm_um=2.8258, reflectivity=0.5 + rng.random(),
                noise=float(rng.uniform(0.0, 0.01)),
                seed=int(rng.integers(0, 1 << 31)))
            if rng.random() < 0.5 else
            __import__("interferometry").chromatic_confocal_simulate(
                -15.0 + 30.0 * rng.random(), 500.0, 0.5, 401, 0.20, 600.0,
                peak_fwhm_nm=float(rng.uniform(2.0, 8.0)),
                noise=float(rng.uniform(0.0, 10.0)),
                seed=int(rng.integers(0, 1 << 31)))),
        # FMCW ビート立方体。既知の (距離, 速度, 到来角, 振幅) から合成するので
        # 2D FFT のピークがどこに立つべきかが閉形式で分かっている
        "beatcube": _beat_cube,
        # 偏光子掃引。既定の 0/45/90/135 度は面偏光センサの実配置で、
        # polarization_render の逆が polarization_separate なので鎖が閉じる
        "polsweep": lambda rng: __import__("specularity").polarization_render(
            0.40 + 0.30 * rng.random((32, 32)), 0.50 * rng.random((32, 32)),
            angles_deg=(0.0, 45.0, 90.0, 135.0),
            azimuth_deg=float(rng.uniform(0.0, 180.0))),
        # keypoints = 画像平面上の (N,2) 点。3-D 台帳の PnP 系はこれを食う。
        # 種が無いと「project_points が同じ連鎖の中で先に引かれた場合だけ」
        # 到達する状態になり、実測で pnp_ransac / dlt_pose / reprojection_error
        # が一度も実行されていなかった
        # coordgrid の種。産出 op(grid_coords)も台帳にあるが、種が無いと
        # sphere_sdf/box_sdf は「同じ連鎖で先に grid_coords が引かれた場合だけ」
        # 到達する状態になる。
        "coordgrid": lambda rng: __import__("sdf_ops").grid_coords(
            ((0.0, 10.0),) * 3, 16)[0],
        "keypoints": lambda rng: rng.random((160, 2)) * 32.0,
        # rgbimage = (H,W,3) の色画像。二色性反射モデルは**色の方向**で拡散と
        # 鏡面を分けるので、輝度画像 (image2d) では原理的に成立しない。
        # 種は順方向モデル(既知の法線・アルベド・光源から描く)= 分離の真値が
        # 分かっている画像にする
        "rgbimage": lambda rng: __import__("specularity").dichromatic_render(
            __import__("photometric").surface_normals(
                6.0 * np.exp(-((np.arange(32)[:, None] - 16.0) ** 2
                               + (np.arange(32)[None, :] - 16.0) ** 2) / 200.0)),
            (0.80, 0.55, 0.35), (0.30, 0.20, 1.0),
            specular=0.5, shininess=48.0),
        # video = (T,H,W) のフレーム列。**先頭が時間軸**という約束が voxel との
        # 違いで、種は「既知の振幅・周波数でサブピクセル並進させた格子」=
        # 増幅と変位推定の真値が閉形式で分かるクリップにする
        "video": _motion_clip,
        # volseq(2026-09-21): live4d の 8 op が受ける。既知の半径則で拍動する小さな殻(真値つきの前方モデル)。
        "volseq": lambda rng: __import__("live4d").volseq_synth_beating(
            (8, 12, 12), n_frames=8, period=8.0, amplitude=float(rng.uniform(0.2, 0.8)), radius=3.5),
        # rgbvideo(2026-09-21): これまで産む op(points_activity_video)だけで受ける op が無かった。
        # videocube.video_write_gif が受けるので種を置く(小さな色動画、[0, 1])。
        "rgbvideo": lambda rng: np.clip(rng.random((3, 12, 12, 3)), 0.0, 1.0),
        # volume(2026-10-01): 同じ露光で撮った画像の積み重ね (L, M, N)。sensorchar.emva_spatial_nonuniformity が 2 本受けるが、
        # カタログに volume を産む op が無く型の到達可能性で blocked になった。暗画像らしい小さな整数の積み重ねにする
        "volume": lambda rng: 40.0 + rng.poisson(float(rng.uniform(2.0, 30.0)), (4, 12, 12)).astype(np.float64),
        # score = ピークを持つ 3-D 相関/スコア volume。**カタログのどの op も
        # score を出力しない**ので、種を置かないと `refine_peak_newton` が
        # 構造的に到達不能なまま「発見ゼロ」に数えられる(型到達可能性の
        # 不動点計算で実測: 434 op 中これ 1 件だけが blocked だった)。
        # 一様乱数ではピーク精緻化が意味を持たないので、異方性ガウス山にする
        "score": _score_volume,
        # match = 2-D 登録簿の結果ベクトル(area_center = 面積・重心の行・列)。台帳側に
        # 産む op が無く、reprconv.match_component(W1)が永久に未到達だった(2026-11-03)
        "match": _match_vector,
        "contour": _contour_xld,
        "shapetable": _shape_table,
        # 光子カウント列。既知距離の dToF 復路 + 背景光を Poisson 標本化した
        # もの = 実データと同じ形と統計(実測 shape (256,)、値域 [0, 303])
        "counts": _photon_counts,
        # SPAD の計数レート列 [Hz]。既定デッドタイム 50 ns の飽和 2e7 Hz の
        # 半分までしか置かないので逆変換が必ず定義域に入る
        "countrate": lambda rng: np.sort(10.0 ** rng.uniform(3.0, 7.0, size=32)),
        # histcube = (H, W, T) の到達時刻ヒストグラム立方体。時間軸が最後で、
        # 128 bin x 200 ps = 一意測距範囲 3.84 m(深度 1-2 m は必ず窓に収まる)
        "histcube": lambda rng: __import__("photoncount").dtof_cube_simulate(
            1.0 + rng.random((16, 16)), bins=128, bin_ps=200.0,
            signal_photons=60.0, ambient_photons=10.0,
            seed=int(rng.integers(0, 1 << 31))),
        # mesh = (V (nv,3) float, F (nf,3) int)。**種が無いと cadmap の 4 op は
        # 「同じ連鎖の中で先に convex_hull / voxel_to_mesh が引かれた場合だけ」
        # 到達する** = keypoints で実測した未到達パターンそのもの。_mesh は
        # 閉凸包 / 直方体 / 開いた平面パッチの 3 種を混ぜる(理由は _mesh の
        # docstring)
        "mesh": _mesh,
        # カメラ 1 個(camview.CameraModel)。型の名前は仮で opscamview.CAMERA_KIND から読む。
        __import__("opscamview").CAMERA_KIND: lambda rng: _cam_view()[0],
        # labels は **2-D 画像と 3-D volume の 2 種を混ぜる**。既存 7 producers は
        # 3-D (D,H,W) か 1-D (N,) しか産まず**2-D のラベル画像を産む op が 1 つも
        # 無い**(実測)ので 2-D の種は必須。一方 3-D を種に置かないと
        # vol_region_props(3-D 要求)が「同じ連鎖で先に vol_label が引かれた場合
        # だけ」到達する — 詳細は _labels の docstring
        "labels": _labels,
        # --- 2026-09-02 に登録した 9 台帳の入口型の種 -----------------------
        # 種が無いと、その型を要求する op は**永久に走らない**。実測: 台帳を
        # 登録した直後は annotate 3/25・gfx2d 6/32・tomography 8/17 しか到達
        # しなかった。ここが「発見ゼロが未実行の偽装だった」の一番よくある入口。
        # 構造の要る型は**実体を通して作る**(手で組むと相関や不変量が実物と
        # 違う種になり、下流の検査が別の物を測ってしまう)。
        # mask は **産む op も種も無かった**(2026-09-02、`test_every_declared_
        # type_has_a_producer_or_a_seed` が検出)。そのため overlay_mask と
        # poisson_blend は永久に実行されない状態だった。中央に穴を開けない
        # 連結領域にする —— poisson_blend は「マスクが縁に接していたら拒否」
        # なので、縁から離すのが実際に走らせる条件。
        "mask": lambda rng: (lambda m: (m.__setitem__(
            (slice(6, 26), slice(8, 24)), True), m)[1])(np.zeros((32, 32), bool)),
        # labels2d(2026-09-06、blob 族)—— **実体 `blob_label` を通して作る**。
        # 手で番号を振ると「連番で歯抜けが無い」という族の約束を種のほうが
        # 破りかねず、下流の検査が別の物を測る。物体は**わざと 3 つとも形を
        # 変える**(四角・細長い棒・穴あきの輪)—— 同じ形を 3 つ並べた種だと
        # circularity も solidity も holes も全部同じ値になり、「どのノブでも
        # 同じ数が返る op」を見逃す。
        "labels2d": lambda rng: __import__("blob2d").blob_label(
            (lambda m: (m.__setitem__((slice(2, 10), slice(2, 10)), True),
                        m.__setitem__((slice(4, 8), slice(4, 8)), False),
                        m.__setitem__((slice(14, 17), slice(3, 20)), True),
                        m.__setitem__((slice(20, 30), slice(20, 30)), True),
                        m)[-1])(np.zeros((32, 32), bool))),
        "rgb": lambda rng: rng.random((24, 32, 3)),
        # ここに二度目の "rgbimage" があった —— 上の二色性レンダ(意図つき)を
        # 一様乱数で**黙って上書き**しており、鏡面分離系の op が
        # 「ランク 1 の条件を満たさない」で永久に拒否されていた。
        # 辞書は後勝ちなので、先に書いた意図が消える(ruff F601 が検出)。
        "rgba": lambda rng: rng.random((24, 32, 4)),
        "rgba_premul": lambda rng: (lambda a: np.concatenate(
            [rng.random((24, 32, 3)) * a, a], axis=-1))(rng.random((24, 32, 1))),
        "rgbvolume": lambda rng: rng.random((8, 16, 16, 3)),
        "sprites": lambda rng: [rng.random((8, 8, 4)) for _ in range(3)],
        "lut": lambda rng: rng.random((17, 17, 17, 3)),
        "text": lambda rng: "ラベル " + str(int(rng.integers(0, 100))),
        # axes は annotate の 5 op が要求する。実体を通して作る(rect と
        # xlim/ylim の整合が取れていないと、下流が「軸の外」で fail-closed する)
        "axes": lambda rng: __import__("annotate").axes_transform(
            (8, 8, 100, 80), (0.0, 10.0), (0.0, 5.0)),
        "entries": lambda rng: [("right", (0.3, 0.7, 0.9)), ("wrong", (0.8, 0.4, 0.1))],
        # 断層: sinogram = (角度, 検出器)。**アーチファクトを含む**もの
        # (まれに強い筋)を混ぜる ―― きれいな正弦波だけだと、実データで効く
        # はずの補正 op が「何もしなくても良い」入力しか見ない
        "sinogram": lambda rng: (lambda s: np.where(rng.random(s.shape) < 0.02, s * 6.0, s))(
            np.abs(np.sin(np.linspace(0, np.pi, 60))[:, None] * np.hanning(64)[None, :]) * 100.0
            + rng.random((60, 64))),
        "sinostack": lambda rng: np.stack(
            [np.abs(np.sin(np.linspace(0, np.pi, 40))[:, None] * np.hanning(48)[None, :]) * 100.0
             + rng.random((40, 48)) for _ in range(3)]),
        # スキャン方式: 幾何と、その幾何の閉形式の投影(形が幾何と合う組)
        "ctgeometry": lambda rng: __import__("ctscan").ct_scan_geometry(
            "cone", n_views=8, n_u=16, n_v=16, vol_shape=(8, 8, 8)),
        "projstack": lambda rng: __import__("ctscan").ellipsoid_projections(
            __import__("ctscan").ct_scan_geometry(
                "cone", n_views=8, n_u=16, n_v=16, vol_shape=(8, 8, 8)), device="cpu"),
        # lab / metrics / transport_plan / phash / fingerprint は実体から作る
        "lab": lambda rng: __import__("imgmetrics").rgb_to_lab(rng.random((24, 32, 3))),
        "metrics": lambda rng: (lambda M, a: M.compare_images(a, np.clip(a + 0.02, 0, 1)))(
            __import__("imgmetrics"), rng.random((32, 32))),
        "transport_plan": lambda rng: __import__("colortransport").transport_plan_1d(
            rng.random(12), rng.random(9)),
        "phash": lambda rng: __import__("imgforensics").perceptual_hash(rng.random((32, 32))),
        "fingerprint": lambda rng: __import__("imgforensics").sensor_fingerprint(
            [rng.random((32, 32)) * 0.4 + 0.3 for _ in range(4)]),
        # design(2026-10-15、opsmultivar): 3 因子の回転可能な中心複合計画(二次まで当てられる)。
        #   ★rng を 1 つも引かない —— 探針(ledger_contracts)は種を型名の順に同じ乱数列から作るので、
        #   ここで乱数を引くと型名が後ろの種(image2d / matrix / signal …)が全部ずれ、他族の op の判定が
        #   動く(2026-10-15 に実測: 無関係な 6 op が「拒否」に、11 個のノブの判定が入れ替わった)。
        "design": lambda rng: __import__("doe").doe_central_composite(3),
        # simmodel / calresult(2026-10-15、opssimcal): 例の模型(合成の観測つき)とその当てはめ。
        #   ★design と同じく rng を 1 つも引かない(種は型名の順に同じ乱数列から作られる)。模型の観測は
        #   simcal の内側の固定の種(20261015)で作るので決定的。
        "simmodel": lambda rng: __import__("simcal").simcal_model(),
        "calresult": lambda rng: __import__("simcal").simcal_fit(__import__("simcal").simcal_model()),
    }


#: 必須スカラ引数の名前 → 値サンプラ(署名 introspection で束縛)

#: シグネチャが「型リスト=先頭位置引数」の素直な形でない op の専用ビルダー。
#: pool と rng から (args, kwargs) を組み立てる(None を返すとこの回スキップ)
def _b_fuse(pool, rng):
    pts = pool.get("points")
    if not pts:
        return None
    return ([(pts[int(rng.integers(len(pts)))], "points", {})],), {"size": 8}


def _b_register_cross(pool, rng):
    cands = [p for p in pool.get("points", []) if _is_pts(p)]
    if not cands:
        return None
    a = cands[int(rng.integers(len(cands)))]
    b = a + rng.standard_normal(a.shape) * 0.1
    return (a, "points", b, "points"), {"method": "icp"}


def _b_fringe_ftp(pool, rng):
    """FTP には一般模様でなく、直流から分離した搬送波縞を渡す。"""
    import fringe
    height = np.zeros((48, 64), dtype=np.float64)
    frame = fringe.synthesize_fringes(height, n_steps=3, freq=8.0)[0]
    return (frame,), {}


def _b_abcd(pool, rng):
    """ABCD 素子リスト。半分は妥当な系(実経路を通す)、半分は pool の table
    (dict や他 op の返り)= 敵対入力で fail-closed を叩く。"""
    if rng.random() < 0.5:
        tables = pool.get("table") or []
        if tables:
            return (tables[int(rng.integers(len(tables)))],), {}
    kinds = [("free", float(rng.uniform(0.0, 200.0))),
             ("lens", float(rng.uniform(10.0, 200.0)) * rng.choice([-1.0, 1.0])),
             ("mirror", float(rng.uniform(10.0, 500.0))),
             ("interface", 1.0, float(rng.uniform(1.1, 2.0))),
             ("curved", 1.0, float(rng.uniform(1.1, 2.0)),
              float(rng.uniform(10.0, 500.0)))]
    k = int(rng.integers(1, 4))
    return ([kinds[int(rng.integers(len(kinds)))] for _ in range(k)],), {}


def _b_wavefront(pool, rng):
    """Zernike 係数 dict。半分は妥当な波面(match3d.fit_zernike と同形式)、
    半分は pool の table = 敵対入力。"""
    if rng.random() < 0.5:
        tables = pool.get("table") or []
        if tables:
            return (tables[int(rng.integers(len(tables)))],), {}
    idx = [(0, 0), (2, 0), (2, 2), (2, -2), (3, 1), (4, 0)]
    k = int(rng.integers(1, len(idx) + 1))
    return ({idx[i]: float(rng.normal(0.0, 0.05)) for i in range(k)},), {}


def _b_shaped(kind, shape, make, *extra):
    """先頭引数が **形の決まった行列**の op 用 builder を作る。

    光学の abcd_trace(2x2)/ jones_apply(2x2)/ mueller_apply(4x4)は、
    pool の一様抽選では実経路をまず通らない: 目録 400 op × 連鎖長 8 では
    「生成元の op(abcd_matrix / jones_element / mueller_element)と消費側が
    同一連鎖に、しかもこの順で入る」確率が ~0.03% しかなく、800 連鎖でも
    happy path 0 回・CONTRACT だけ、と実測した。そこで半分は *make* が作る
    妥当な行列(実経路)、半分は pool の一様抽選(敵対入力 → fail-closed)。
    ``_b_abcd`` / ``_b_wavefront`` と同じ「半分は妥当・半分は敵対」方針。"""
    def build(pool, rng):
        m = None
        if rng.random() < 0.5:
            fit = [c for c in (pool.get(kind) or [])
                   if isinstance(c, np.ndarray) and c.shape == shape]
            m = fit[int(rng.integers(len(fit)))] if fit else make(rng)
        else:
            cands = pool.get(kind) or []
            if cands:
                m = cands[int(rng.integers(len(cands)))]
        if m is None:
            return None
        args = [m]
        for t in extra:
            vals = pool.get(t) or []
            if not vals:
                return None
            args.append(vals[int(rng.integers(len(vals)))])
        return tuple(args), {}
    return build


def _mk_abcd(rng):
    import optics
    return optics.abcd_matrix([("free", float(rng.uniform(0.0, 200.0))),
                               ("lens", float(rng.uniform(10.0, 200.0)))])


def _mk_jones(rng):
    import optics
    return optics.jones_element(str(rng.choice(list(optics.JONES_KINDS))),
                                float(rng.uniform(-90.0, 90.0)),
                                float(rng.uniform(0.0, 360.0)))


def _b_render_lens(pool, rng):
    """lensimage.render_through_lens(image2d, table): 2 入力なので jones_apply と
    同じ理由(生成元 lens_system と消費側が同一連鎖に並ぶ確率 ~0.03%)で、
    半分は example_system の妥当な処方(実経路)、半分は pool の table(敵対
    入力 → ValueError)。list を返して残り(pixel_pitch_um 等)は既定値に任せる。"""
    imgs = pool.get("image2d") or []
    if not imgs:
        return None
    img = imgs[int(rng.integers(len(imgs)))]
    if rng.random() < 0.5:
        tables = pool.get("table") or []
        if tables:
            return [img, tables[int(rng.integers(len(tables)))]]
    import raytrace
    return [img, raytrace.example_system(str(rng.choice(["singlet", "doublet", "paraboloid"])))]


def _mk_mueller(rng):
    import optics
    return optics.mueller_element(str(rng.choice(list(optics.MUELLER_KINDS))),
                                  float(rng.uniform(-90.0, 90.0)),
                                  float(rng.uniform(0.0, 360.0)))


def _b_dichromatic_planes(pool, rng):
    """(rgbimage, labels) for illuminant_from_dichromatic_planes。

    半分は本物の多材質シーンを組んで実経路を通し、半分は pool の生の labels を
    渡して fail-closed を叩く(_b_shaped と同じ「半分は妥当・半分は敵対」方針)。
    単一材質の rgbimage 生成器をそのまま渡すと二色性平面が 1 枚しか立たず、
    この op は毎回 CONTRACT になって一度も実行されない。
    """
    imgs = pool.get("rgbimage") or []
    if not imgs:
        return None
    img = imgs[int(rng.integers(len(imgs)))]
    h, w = img.shape[:2]
    if h < 6 or w < 6 or rng.random() < 0.5:
        labs = pool.get("labels") or []
        if not labs:
            return None
        return (img, labs[int(rng.integers(len(labs)))]), {}
    gamma = np.ones(3) / np.sqrt(3.0)
    m_s = img @ gamma
    m_s = np.clip(m_s - np.percentile(m_s, 70.0), 0.0, None)
    shade = np.linalg.norm(img - m_s[..., None] * gamma, axis=-1)
    labels = np.zeros((h, w), dtype=np.int32)
    labels[:, w // 3:2 * w // 3] = 1
    labels[:, 2 * w // 3:] = 2
    multi = np.zeros((h, w, 3))
    for k, c in enumerate(((0.80, 0.55, 0.35), (0.25, 0.60, 0.75),
                           (0.55, 0.30, 0.70))):
        im = np.asarray(c) * shade[..., None] + m_s[..., None] * gamma
        multi[labels == k] = im[labels == k]
    return (multi, labels), {}


def _b_steerable(pool, rng):
    """complex_steerable_reconstruct の入力を pool の table 一様抽選に任せると、
    他族の dict/list が来て毎回 CONTRACT になり実経路を一度も通らない。
    半分は image2d プールから作った**本物の分解**、半分は pool の table を素で
    渡す(敵対入力 → fail-closed)。
    """
    import motionmag                                     # noqa: PLC0415
    if rng.random() < 0.5:
        imgs = pool.get("image2d") or []
        if not imgs:
            return None
        img = imgs[int(rng.integers(len(imgs)))]
        return (motionmag.complex_steerable_decompose(
            img, scales=int(rng.integers(1, 5)),
            orientations=int(rng.integers(1, 5))),), {}
    tabs = pool.get("table") or []
    if not tabs:
        return None
    return (tabs[int(rng.integers(len(tabs)))],), {}


#: op 固有の引数(名前が汎用ヒントと衝突する/型が op ごとに違うもの)。
#: **既定値つきの引数もここに書けば上書きできる**(名前レベルの PARAM_HINTS は
#: 必須引数にしか効かない — 詳細は `_bind_args`)。


def _b_mesh_split(*extra):
    """``mesh`` を **(V, F) の 2 位置引数**へ割る op 用 builder を作る。

    ファザーは 1 入力種別につき 1 位置引数しか割り当てないので、
    ``mesh_to_voxel(vertices, faces, size, ...)`` のように (V, F) を 2 つに割る
    op は **2 番目の ``faces`` が「束縛できない必須引数」として残り、丸ごと
    スキップされる**。記録も残らないので、外からは「頑健だから発見が無い」の
    と区別できない ―― 引数を束縛できず 70 op が黙って飛ばされていた 2026-09-01
    の件と同じ形である。実測(2026-09-02、mesh の種を入れた直後の 1500 連鎖):
    mesh を食う 19 op のうち **この形の 8 op が全部未到達**だった
    (mesh_to_voxel / mesh_to_points / ambient_occlusion / cast_shadow /
    supersample_mesh / render_beauty / geodesic_mesh / decimate_qem)。

    *extra* は V, F の後に続く**型プール由来**の引数(cast_shadow の光源
    ``vector`` など)。残るスカラ必須引数(``size`` / ``target_faces`` …)は
    **list を返して通常経路の :func:`_bind_args` に任せる** — ここで自前に
    値を作ると PARAM_HINTS と二重管理になる。
    """
    def build(pool, rng):
        meshes = [m for m in (pool.get("mesh") or [])
                  if isinstance(m, (tuple, list)) and len(m) >= 2]
        if not meshes:
            return None
        m = meshes[int(rng.integers(len(meshes)))]
        args = [m[0], m[1]]
        for t in extra:
            vals = pool.get(t) or []
            if not vals:
                return None
            args.append(vals[int(rng.integers(len(vals)))])
        return args                      # list = 「data 引数だけ」の合図
    return build


def _b_mesh_pair():
    """(V, F, V2, F2) を取る op(meshres.mesh_reduction_report)用 builder。

    2 つの ``mesh`` 種を 4 位置引数へ割る。プールに 1 つしか無ければ同じ
    メッシュを 2 度渡す(= 何も失っていない reduction の監査、誤差 0 の
    正当な入力)。
    """
    def build(pool, rng):
        meshes = [m for m in (pool.get("mesh") or [])
                  if isinstance(m, (tuple, list)) and len(m) >= 2]
        if not meshes:
            return None
        m1 = meshes[int(rng.integers(len(meshes)))]
        m2 = meshes[int(rng.integers(len(meshes)))]
        return [m1[0], m1[1], m2[0], m2[1]]
    return build


def _b_vectors(n):
    """先頭 *n* 個の位置引数を **長さ 3 のベクトル**で埋める builder を作る。

    解析幾何の 11 op(``line_from_2points`` / ``intersect_planes`` /
    ``angle_between_lines`` / ``distance_point_line`` …)は引数が全部
    「点 or 方向 or 法線」の 3-ベクトルなのに、台帳の ``in`` は
    ``points`` / ``primitive`` と宣言されている。ファザーは 1 入力種別につき
    1 位置引数しか割り当てないので、**2 つ目以降が「束縛できない必須引数」として
    残り丸ごとスキップ**され、実測(2026-09-02, 1500 連鎖)で 11 op すべてが
    未到達だった ― ``mesh`` を (V,F) の 2 引数へ割る 8 op と同じ形の穴である。
    しかも 1 つ目には ``points`` プールの (160,3) や ``primitive`` プールの dict が
    渡るので、仮に束縛できても毎回 fail-closed するだけで実経路は通らない。

    台帳の ``in`` 宣言そのものを直すのが本筋だが、sort の候補リスト長が変わると
    既存 champion を黙って書き換えてしまう(docs/WAVE0_STABLE_SLOTS.md、
    tests/test_ops3d_ledger.py の KNOWN_LEDGER_GAPS["sphere_sdf"] が同じ理由で
    見送っている)。よってここでは **ファザー側だけ**で正しい形を組む。

    ``_b_shaped`` と同じ「半分は妥当・半分は敵対」方針: 半分は独立な単位ベクトル
    (退化しない実経路 = 交線も二面角も定義される)、半分は ``vector`` プールの
    一様抽選(同じベクトルが 2 度引かれれば平行・退化の分岐を踏む)。
    """
    def build(pool, rng):
        if rng.random() < 0.5:
            out = []
            for _ in range(n):
                v = rng.standard_normal(3)
                nv = float(np.linalg.norm(v))
                out.append(v / nv if nv > 0 else np.array([0.0, 0.0, 1.0]))
            return out
        vs = [v for v in (pool.get("vector") or [])
              if tuple(getattr(v, "shape", ())) == (3,)]
        if not vs:
            return None
        idx = (list(rng.permutation(len(vs))[:n]) if len(vs) >= n
               else [int(i) for i in rng.integers(len(vs), size=n)])
        return [vs[int(i)] for i in idx]
    return build


# --------------------------------------------------------------------------- #
# 2026-09-02: 狙い撃ちの網羅パス(--cover-all)で「必須引数が組めない」と挙がった  #
# 58 op のためのビルダー。ランダム歩行はこれらに一度も届いていなかったので、    #
# **束縛に失敗していること自体がこれまで観測されていなかった**。                #
#                                                                             #
# ここで分かったのは、そのうち何件かは台帳の ``in`` 宣言が実際のシグネチャと    #
# 合っていない、ということ ―― 例えば ``triangulate`` は台帳が                   #
# ``["image2d","image2d"]`` と言うのに実体は ``(pts1, pts2, P1, P2)`` で 2-D の  #
# 点集合を取る。**一度も実行されないので誰も気づけなかった**型の誤りである。    #
# 台帳を直すと進化エンジンの型グラフと docs の「次に繋がる op」まで動くため、    #
# ここではまずビルダーで**正しい呼び方**を固定し、走らせて挙動を見る。          #
# --------------------------------------------------------------------------- #
_K32 = np.array([[32.0, 0.0, 16.0], [0.0, 32.0, 16.0], [0.0, 0.0, 1.0]])


def _b_pose_error(pool, rng):
    """pose は ``(R, t)`` の組。台帳の ``["pose","pose"]`` を素直に割ると
    ``R_est`` に組がまるごと入り、4 引数を 2 個で埋めようとして必ず落ちる。"""
    ps = pool.get("pose")
    if not ps:
        return None
    # ★2026-10-13: TYPE_CHECKS["pose"] は (R, t, info) の 3 つ組も pose として通す
    #   (register_spin / register_shot / register_cpd_rigid / icp …)。ここで 2 つに
    #   展開すると、その組が引かれた連鎖で ValueError(seed 3_000_0xx、縞に近づく
    #   ハエの眼の 5 op を足して抽選がずれた回で露見)。先頭 2 つだけ取る。
    p1 = ps[rng.integers(len(ps))]
    p2 = ps[rng.integers(len(ps))]
    r1, t1 = p1[0], p1[1]
    r2, t2 = p2[0], p2[1]
    return ([r1, t1, r2, t2], {})


def _b_normal_consistency(pool, rng):
    """``(points_a, normals_a, points_b, normals_b)`` の 4 データ引数。台帳は
    2 つしか宣言していない。**法線の行数は点数と一致していなければならない**
    (別点群の法線を混ぜると近傍 index が範囲外になる)ので同じ長さで揃える。"""
    pts, nrm = pool.get("points"), pool.get("normals")
    if not pts or not nrm:
        return None
    a, b = pts[rng.integers(len(pts))], pts[rng.integers(len(pts))]
    na, nb = nrm[rng.integers(len(nrm))], nrm[rng.integers(len(nrm))]
    n = min(len(a), len(na))
    m = min(len(b), len(nb))
    return ([a[:n], na[:n], b[:m], nb[:m]], {})


def _b_triangulate(pool, rng):
    """``(pts1, pts2, P1, P2)``。P は 3x4 の射影行列で、左右に 1 だけ離した
    ステレオ対にする(視差が出ない配置だと三角測量が退化する)。"""
    kp = pool.get("keypoints")
    if not kp:
        return None
    p1 = _K32 @ np.hstack([np.eye(3), np.zeros((3, 1))])
    p2 = _K32 @ np.hstack([np.eye(3), np.array([[-1.0], [0.0], [0.0]])])
    return ([kp[rng.integers(len(kp))], kp[rng.integers(len(kp))], p1, p2], {})


def _b_sampson(pool, rng):
    """``(F, pts1, pts2)``。F は上の左右ステレオと**同じ**外部標定から作る
    (``F = K^-T [t]_x R K^-1``、R=I, t=(-1,0,0))ので、幾何が整合する。"""
    kp = pool.get("keypoints")
    if not kp:
        return None
    ki = np.linalg.inv(_K32)
    tx = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]])
    f = ki.T @ tx @ ki
    return ([f, kp[rng.integers(len(kp))], kp[rng.integers(len(kp))]], {})


def _b_bundle(pool, rng):
    """``(cameras, points, obs_cam, obs_pt, obs_uv, K)``。観測は **この族自身の
    順投影 ``project`` で作る** —— 手で組むと (rvec|t) の並びや符号の約束を
    取り違えても分からず、「op が壊れている」のか「入力が違う」のかが
    切り分けられなくなる。カメラは点群 [0,10]^3 が必ず前方に来る位置へ置く。"""
    pts = pool.get("points")
    if not pts:
        return None
    import ops3d
    proj = ops3d.OPS3D["project"]["func"]
    p = np.asarray(pts[rng.integers(len(pts))])[:20]
    if len(p) < 4:
        return None
    cams = np.array([[0.0, 0.0, 0.0, -5.0, -5.0, 20.0],
                     [0.0, 0.0, 0.0, -3.0, -5.0, 20.0]])
    oc, op_, uv = [], [], []
    for ci, c in enumerate(cams):
        try:
            q = proj(p, c[:3], c[3:], _K32)
        except Exception:                      # noqa: BLE001 — 種作りの失敗は skip
            return None
        for pi in range(len(p)):
            oc.append(ci)
            op_.append(pi)
            uv.append(q[pi])
    return ([cams, p], {"obs_cam": np.asarray(oc), "obs_pt": np.asarray(op_),
                        "obs_uv": np.asarray(uv, dtype=float), "K": _K32})


def _b_pose_graph(pool, rng):
    """``(poses, edges)``。edges は ``(i, j, rvec_ij, t_ij, w_r, w_t)`` の列で、
    **相対姿勢はこの族自身の ``relative_pose`` から作る**(理由は _b_bundle と
    同じ)。輪にして最後を先頭へ戻すとループ閉じになる。"""
    import pose_graph as pg
    n = 5
    poses = np.zeros((n, 6))
    for i in range(n):
        poses[i, 2] = 0.15 * i                 # z 軸まわりに少しずつ回す
        poses[i, 3] = 2.0 * i                  # 並進もドリフトさせる
    edges = [(i, (i + 1) % n) + tuple(pg.relative_pose(poses[i], poses[(i + 1) % n]))
             + (1.0, 1.0) for i in range(n)]
    return ([poses, edges], {})


def _b_query_distance(pool, rng):
    """``(esdf_grid, bounds, res, query_points)``。台帳の ``["sdf","points"]`` を
    素直に割ると **bounds に点群が入る**(第 2 引数が bounds なので)。"""
    sdf, pts = pool.get("sdf"), pool.get("points")
    if not sdf or not pts:
        return None
    g = np.asarray(sdf[rng.integers(len(sdf))])
    if g.ndim != 3 or len(set(g.shape)) != 1:
        return None
    return ([g], {"bounds": ((0.0, 10.0), (0.0, 10.0), (0.0, 10.0)), "res": g.shape[0],
                  "query_points": np.asarray(pts[rng.integers(len(pts))])[:32]})


def _b_integrate(pool, rng):
    """``(tsdf, weight, depth, K, R, t, trunc)``。tsdf と weight は**同じ形**で
    なければならないので、weight は tsdf から作る(プールから拾うと形が合わない)。
    この op は in-place で書き換えて ``None`` を返す。"""
    sdf, dep = pool.get("sdf"), pool.get("depth")
    if not sdf or not dep:
        return None
    g = np.array(sdf[rng.integers(len(sdf))], dtype=float)
    if g.ndim != 3 or len(set(g.shape)) != 1:
        return None
    return ([g, np.zeros_like(g), np.asarray(dep[rng.integers(len(dep))], dtype=float)],
            {"K": _K32, "R": np.eye(3), "t": np.array([-5.0, -5.0, 20.0]),
             "trunc": 0.5, "bounds": ((0.0, 10.0), (0.0, 10.0), (0.0, 10.0))})


def _b_shot(pool, rng):
    """``(points, normals, kp_idx, tree, radius)``。tree は点群から作る KD 木で、
    **点群と同じものから作らないと近傍 index が別の点を指す**。"""
    pts, nrm = pool.get("points"), pool.get("normals")
    if not pts or not nrm:
        return None
    from scipy.spatial import cKDTree
    p = np.asarray(pts[rng.integers(len(pts))])
    n = np.asarray(nrm[rng.integers(len(nrm))])
    m = min(len(p), len(n))
    if m < 8:
        return None
    p, n = p[:m], n[:m]
    # ★ 非有限が混じった点群は **KD 木の構築そのものが生の ValueError で落ちる**
    #   (scipy: "data must be finite")。プールは NONFINITE を記録したうえで値を
    #   残す設計なので、汚れた点群がここへ来るのは想定内 —— 建てる側が防ぐ。
    #   2026-09-06 に実際に踏んだ: 新しい族が増えて連鎖の歩き方が変わり、
    #   seed 3_000_0xx でこの経路に当たってファザー自身が停止した(op の欠陥では
    #   なく**道具の欠陥**。束縛できない入力は例外ではなくスキップが約束)。
    if not (np.all(np.isfinite(p)) and np.all(np.isfinite(n))):
        return None
    return ([p, n, [0, 1, 2], cKDTree(p)], {"radius": 2.0})


def _b_leader_line(pool, rng):
    """``(img, anchor_xy, target_xy, text=...)``。台帳の ``["image2d","text"]`` を
    素直に割ると **anchor_xy に文字列が入る**(第 2 引数が座標なので)。"""
    img, txt = pool.get("image2d"), pool.get("text")
    if not img:
        return None
    return ([np.asarray(img[rng.integers(len(img))])],
            {"anchor_xy": (8.0, 8.0), "target_xy": (24.0, 22.0),
             "text": txt[rng.integers(len(txt))] if txt else None})


def _b_tilemap(pool, rng):
    """``(tiles, indices)``。indices は**タイル枚数の範囲に収まる**整数の 2-D 配列。
    範囲外だと描く前に落ちるので、プールの枚数から作る。"""
    sp = pool.get("sprites")
    if not sp:
        return None
    tiles = sp[rng.integers(len(sp))]
    k = len(tiles)
    if k < 1:
        return None
    return ([tiles], {"indices": np.arange(4).reshape(2, 2) % k})


def _b_parallax(pool, rng):
    """``(layers, camera_x, factors)``。factors は**層と同じ本数**でなければ
    ならない(手前ほど速く動く = 1.0 に近づける)。"""
    sp = pool.get("sprites")
    if not sp:
        return None
    layers = sp[rng.integers(len(sp))]
    k = len(layers)
    if k < 1:
        return None
    return ([layers], {"camera_x": 8.0,
                       "factors": tuple(np.linspace(0.25, 1.0, k))})


# --------------------------------------------------------------------------- #
# 2026-09-02(第 2 波): 「呼べたが毎回拒否された」68 op を減らす                 #
# --------------------------------------------------------------------------- #
# 網羅パスで **fn を呼べた 706 / 値を返せた 638** と分かれた。差の 68 は
# 「実行された」の数には入るが一度も成功していない = 実質は未実行に近い。
# 内訳を 1 件ずつ読むと大半が**入力の寸法**の話で、op 側は正しく門前払いして
# いた(例: 32x32 の絵に 100px の座標枠は入らない)。ここは種を op の要求に
# 合わせて直す。逆に**台帳の宣言が実際と違う**ものも混ざっていたので、
# それは builder で正しい呼び方を固定する(triangulate と同じ形)。
def _canvas(rng, pool, h=192, w=256):
    """プールの 32x32 を整数倍に引き伸ばした描画用キャンバス。

    annotate / gfx2d の描画 op は**文字や目盛りが物理的に収まる大きさ**を要求
    する。32x32 では text_box が 55px、legend_box が 111px はみ出して必ず
    fail-closed になり、13 op が「実行はされるが一度も描かない」状態だった。
    新しい絵を作らず既存プールを拡大するのは、下流に流れる値の素性を
    プール由来のまま保つため。
    """
    src = pool.get("image2d")
    if not src:
        return None
    a = np.asarray(src[rng.integers(len(src))], dtype=float)
    if a.ndim != 2 or a.shape[0] < 1 or a.shape[1] < 1:
        return None
    return np.kron(a, np.ones((max(1, h // a.shape[0]), max(1, w // a.shape[1]))))


def _b_draw(ins, **special):
    """描画 op 用: *ins* の各型を組み立て、``image2d`` はキャンバスに置き換える。"""
    def build(pool, rng):
        args = []
        for t in ins:
            if t in special:
                v = special[t](rng, pool)
                if v is None:
                    return None
                args.append(v)
                continue
            if t == "image2d":
                c = _canvas(rng, pool)
                if c is None:
                    return None
                args.append(c)
                continue
            src = pool.get(t)
            if not src:
                return None
            args.append(src[rng.integers(len(src))])
        return args
    return build


#: color_bar の ``lut`` は **(n>=2, 3) のカラーマップ**だが、プールの ``lut`` 型は
#: 3-D の色変換 LUT (17,17,17,3) —— 同じ名前で別物。型では防げないので op で狙う。
def _colormap(rng, pool):
    t = np.linspace(0.0, 1.0, 256)[:, None]
    return np.hstack([t, 1.0 - t, np.full_like(t, 0.5)])


def _labels_for_canvas(rng, pool):
    """キャンバスと**同じ形**のラベル画像。形が違うと overlay_labels は必ず拒否。"""
    lab = np.zeros((192, 256), dtype=np.int32)
    lab[40:100, 50:140] = 1
    lab[120:170, 160:230] = 2
    return lab


def _points_for_canvas(rng, pool):
    """キャンバスの内側に十分な余白を持つ点(ラベルの置き場所が残る配置)。"""
    return np.array([[60.0, 60.0], [180.0, 90.0], [110.0, 150.0]])


def _b_panels(pool, rng):
    """``panel_grid(panels, ...)`` は**画像の並び**を取る。台帳は ``['image2d']`` と
    宣言しており、1 枚の (H,W) を渡すと**行ごとに 1 枚**と解釈されて
    「img は (H,W) か (H,W,C)、実際は (32,)」で必ず落ちていた。"""
    src = pool.get("images") or pool.get("image2d")
    if not src:
        return None
    v = src[rng.integers(len(src))]
    return ([[np.asarray(x, float) for x in v]] if isinstance(v, list)
            else [[np.asarray(v, float)] * 3], {})


def _b_particles(pool, rng):
    """``particle_step`` / ``particle_render`` は ``particle_emit`` が返す**粒子 dict**
    を取る。台帳の ``table``(list|dict)プールには任意の dict が入るので、
    実際には毎回「キーが違う」で拒否されていた。族の入口 op から作る。"""
    import gfx2d
    st = gfx2d.particle_emit(64, 0, origin=(128.0, 96.0), spread=40.0)
    return [st]


def _b_sorted_xy(n_extra):
    """補間検査用には狭義単調増加の x を使う。多項式当てはめにも利用できる。
    Use strictly increasing x for interpolation probes, also valid for polynomial fitting.
    ``signal`` プールは雑音つき正弦波なので順序がなく、必ず拒否されていた。"""
    def build(pool, rng):
        src = pool.get("signal")
        if not src:
            return None
        y = np.asarray(src[rng.integers(len(src))], dtype=float).ravel()
        if y.size < 4:
            return None
        x = np.linspace(0.0, 1.0, y.size)
        args = [x, y]
        if n_extra:                       # xq: 定義域の内側に取る(外挿で拒否されない)
            args.append(np.linspace(0.05, 0.95, 16))
        return args
    return build


def _b_two_view_pts(with_k):
    """``essential_8point`` / ``fundamental_8point`` / ``recover_pose`` は
    **(N,2) の対応点** を取るのに、台帳は ``['image2d','image2d']`` と宣言している。
    triangulate と同じ形の宣言ミスで、絵を渡すと「pts1 は (N,2)」で必ず拒否される。
    対応は、奥行きの異なる 3-D 点を回転・並進のある 2 台のカメラに投影して作る。
    純粋な画像平行移動は 1 枚のホモグラフィで説明できる退化入力なので使わない。

    ``fundamental_8point`` だけは **内部標定を取らない**(F は較正不要)。最初は
    3 つとも ``K1`` を渡してしまい、素の ``TypeError`` になった —— 幾何の意味を
    型でなく引数名で確かめるべき場所だった。
    """
    def build(pool, rng):
        # Consume one parent draw only: changing the number of point draws must
        # not shift later choices in a shared chain RNG.
        local = np.random.default_rng(int(rng.integers(2**31)))
        import camera

        points3d = np.column_stack([
            local.uniform(-1.0, 1.0, 16),
            local.uniform(-1.0, 1.0, 16),
            local.uniform(4.0, 8.0, 16),
        ])
        R2 = camera.rodrigues([0.04, -0.08, 0.03])
        t2 = np.array([-1.0, 0.15, 0.1])
        p1, _ = camera.project_points(points3d, _K32)
        p2, _ = camera.project_points(points3d, _K32, R=R2, t=t2)
        return ([p1, p2], {"K1": _K32}) if with_k else ([p1, p2], {})
    return build


def _b_square_matrix(shape):
    """``matrix`` プールは 2..12 の任意形。正方 / 3x3 / 2x2 を要求する op 用。"""
    def build(pool, rng):
        n, m = shape
        a = rng.standard_normal((n, m))
        if n == m == 3:                   # 回転行列(matrix_to_angle が要求する)
            th = float(rng.uniform(-np.pi, np.pi))
            c, s = np.cos(th), np.sin(th)
            a = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
        elif n == m == 2:                 # 回転 x 等方スケール
            th = float(rng.uniform(-np.pi, np.pi))
            k = float(rng.uniform(0.5, 2.0))
            c, s = np.cos(th) * k, np.sin(th) * k
            a = np.array([[c, -s], [s, c]])
        elif n == m:
            a = a + a.T                   # 対称化(mat_eigh は実対称を要求)
        return [a]
    return build


def _b_linear_system(pool, rng):
    """``mat_solve(a, b)`` は正方 a と長さの合う b。プールの組合せでは滅多に揃わない。"""
    n = int(rng.integers(3, 8))
    a = rng.standard_normal((n, n)) + n * np.eye(n)      # 十分に非特異
    return [a, rng.standard_normal(n)]


def _b_lstsq(pool, rng):
    """``mat_lstsq`` は m >= n(優決定)。プールの (2,6) 等では必ず拒否される。"""
    m = int(rng.integers(6, 14))
    n = int(rng.integers(2, 5))
    return [rng.standard_normal((m, n)), rng.standard_normal(m)]


def _b_watermark(with_bits):
    """透かしの容量は絵の大きさで決まる。32x32 は LL が (16,16) = **4 ビット**しか
    入らないので、既定の 8 ビットや 64 ビット列は必ず容量超過で拒否されていた。
    絵を大きくして、実際に埋め込める本数を渡す。"""
    def build(pool, rng):
        c = _canvas(rng, pool)
        if c is None:
            return None
        c = np.clip(c, 0.0, 1.0)
        # LL は level=1 で 1/2、容量はその 2x2 ブロック数 = (H/4) * (W/4)
        cap = (c.shape[0] // 4) * (c.shape[1] // 4)
        bits = (rng.integers(0, 2, size=min(64, cap))).astype(np.int64)
        return [c, bits] if with_bits else ([c], {"n_bits": int(bits.size)})
    return build


# --------------------------------------------------------------------------- #
# flyvision(ハエ視葉)の消費 6 op。どれも「形の噛み合う入力」が要る:
#   * fly_hex_resample / fly_hs_readout — 格子(table)を引数から作らないと、
#     プールの table には csi_design / fly_dsi の dict も混ざっており、格子を
#     取り違えて fail-closed(CONTRACT)になる。列数が格子と合う入力を組む。
#   * fly_dsi / fly_hs_readout — 必須引数(angles_deg / n_pref)に名前ヒントが
#     無いので、builder が無いと **一度も実行されない**(_bind_args が None)。
#   * fly_emd_response — signal プールは長さがまちまち(256 の正弦、格子サイズの
#     resample 出力…)で、2 本を一様に引くと長さ不一致で CONTRACT。同長の
#     位相ずれ正弦を組んで実 HR 経路を通す。
#   * fly_lgmd_eta / fly_tau_from_expansion — 接近物体の**単調膨張角**を組む。
#     素の signal(正弦)は theta'<=0 の区間で fly_tau が NaN を返し NONFINITE に
#     数えられるので、膨張だけの角度にして意味のある経路を通す。
def _b_fly_resample(pool, rng):
    fv = __import__("flyvision")
    lat = fv.fly_hex_lattice(radius=4, dphi_deg=4.63)
    img = rng.random((64, 64))
    return (img, lat), {"fov_deg": 120.0, "drho_deg": 8.23}


def _b_fly_emd(pool, rng):
    dt, tau = 0.001, 0.05
    f = 1.0 / (2.0 * np.pi * tau)
    t = np.arange(256) * dt
    a = np.cos(2.0 * np.pi * f * t)
    b = np.cos(2.0 * np.pi * f * t - 0.6)
    return (a, b), {"tau_s": tau, "dt_s": dt}


def _b_fly_lgmd(pool, rng):
    dt = 0.002
    t = np.arange(0.0, 0.98, dt)
    ttc = 1.0 - t
    theta = 2.0 * np.arctan(0.05 / ttc)
    return (theta, dt), {}


def _b_fly_tau(pool, rng):
    dt = 0.002
    t = np.arange(0.0, 0.95, dt)
    d = 1.0 - t
    theta = 2.0 * np.arcsin(np.clip(0.05 / d, 0.0, 0.999))
    return (theta, dt), {"shape": "sphere"}


def _b_fly_hs(pool, rng):
    fv = __import__("flyvision")
    lat = fv.fly_hex_lattice(radius=3, dphi_deg=4.63)
    n = lat["dirs"].shape[0]
    resp = np.abs(rng.standard_normal((4, n)))
    return (resp, lat, 2), {"el_min_deg": 0.0}


def _b_fly_dsi(pool, rng):
    nd = 8
    ang = np.linspace(0.0, 360.0, nd, endpoint=False)
    resp = np.abs(rng.standard_normal(nd))
    return (resp, ang), {}


# 2026-10-13 縞に近づくハエの眼の 5 op。格子(table)はプールから引かず自分で作る
# (上と同じ理由: プールの table には格子でない dict が混ざる)。
def _b_fly_plane(pool, rng):
    fv = __import__("flyvision")
    lat = fv.fly_hex_lattice(radius=4, dphi_deg=1.1)
    return (lat, 0.8, 0.07), {"pattern": "vertical", "drho_deg": 1.0}


def _b_alias_distance(pool, rng):
    return (0.07, 1.1), {"lattice": "hex", "view_angle_deg": 30.0}


def _b_fly_expansion(pool, rng):
    fv = __import__("flyvision")
    lat = fv.fly_hex_lattice(radius=4, dphi_deg=4.63)
    tmpl = fv.fly_matched_filter(lat, axis=(1.0, 0.0, 0.0), motion="translation",
                                 depth_m=1.0)
    return (tmpl, lat), {}


def _b_traj_tau(pool, rng):
    t = np.arange(0.0, 1.0, 0.01)
    pts = np.stack([1.5 - 0.5 * t, 0.1 * np.sin(t), np.full_like(t, 0.3)], axis=1)
    return (pts, t), {"target": (0.0, 0.0, 0.3)}


def _b_moire_peak(pool, rng):
    fv = __import__("flyvision")
    lat = fv.fly_hex_lattice(radius=6, dphi_deg=1.1)
    sig = fv.fly_view_plane_texture(lat, 1.2, 0.07, pattern="sine", drho_deg=1.0)
    return (sig, lat), {"n_freq": 24}


# --- SPC(統計的工程管理)。形の制約(部分群 2..10 列 / 観測 m>=p+1)を満たす --- #
def _b_spc_xbar_r(pool, rng):
    return (rng.normal(10.0, 1.0, size=(20, 5)),), {}


def _b_spc_cusum(pool, rng):
    return (rng.normal(0.0, 1.0, size=50),), {"target": 0.0, "k": 0.5, "h": 5.0}


def _b_spc_ewma(pool, rng):
    return (rng.normal(0.0, 1.0, size=50),), {"target": 0.0, "lam": 0.2, "L": 3.0, "sigma": 1.0}


def _b_spc_capability(pool, rng):
    return (rng.normal(10.0, 1.0, size=200),), {"lsl": 6.0, "usl": 14.0}


def _b_spc_hotelling_t2(pool, rng):
    return (rng.normal(0.0, 1.0, size=(50, 3)),), {}


# --- MT 法。単位空間は「観測 >= 2」だけが制約(p+1 は要らない) --- #
def _b_spc_mt_unit_space(pool, rng):
    return (rng.normal(0.0, 1.0, size=(60, 4)),), {}


def _mt_table(rng):
    """Good 1..30 and bad 31..40 that overlap, moved in three columns: only then do ``miss_cost`` and ``terms`` have something to decide."""
    x = rng.normal(0.0, 1.0, size=(40, 4))
    x[30:, :3] += 1.3
    x[:2, 3] = np.nan                               # 7 % of the good ones: ``most_missing`` decides
    return dict(zip("abcd", x.T))


def _b_object_judge(pool, rng):
    model = __import__("partlearn").object_learn(_mt_table(rng), list(range(1, 31)), list(range(31, 41)), repeats=1)
    return (model, _mt_table(rng)), {}


def _b_mt_limit(pool, rng):
    good, bad = rng.chisquare(4, 40) / 4, rng.chisquare(4, 20) / 4 * 2.5
    return (good, bad), {}


def _b_spc_mt_distance(pool, rng):
    # ★単位空間は渡さない(渡すなら 3 つ全部)。渡さない形は「データ自身から
    #   作る」訓練時の呼び方で、ファザーが最も広く回せる。
    return (rng.normal(0.0, 1.0, size=(60, 4)),), {"threshold": 3.0}


# --- 配線行列の不変量。正方の 0/1 行列(自己結合なし)。 --- #
# --- 文字領域。暗い棒 2 本の画像 / その SWT / 候補の矩形。 --- #
def _b_text_img(pool, rng):
    img = np.ones((48, 96))
    img[18:23, 8:40] = 0.0
    img[18:23, 50:82] = 0.0
    return (img,), {}


def _b_text_swt(pool, rng):
    import textregion
    return (textregion.swt_map(_b_text_img(pool, rng)[0][0])["swt"],), {}


def _b_text_boxes(pool, rng):
    return (np.array([[18, 8, 23, 40], [18, 50, 23, 82]]),), {"stroke_width": [5.0, 5.0]}


# --- OpenVX の素の口。U8 の段差つき画像 / その Sobel の S16 / 恒等表。 --- #
def _b_vx_u8(pool, rng):
    img = rng.integers(0, 256, (24, 32)).astype(np.uint8)
    img[6:14, 8:20] = 200
    return (img,), {}


def _b_vx_sobel(pool, rng):
    return _b_vx_u8(pool, rng)[0], {"border": "replicate"}


def _b_vx_grad(pool, rng):
    import vxcore
    g = vxcore.vx_sobel3x3(_b_vx_u8(pool, rng)[0][0], border="replicate")
    return (g["gx"], g["gy"]), {}


def _b_vx_phase(pool, rng):
    return _b_vx_grad(pool, rng)[0], {"mapping": "floor"}


def _b_vx_lut(pool, rng):
    return (_b_vx_u8(pool, rng)[0][0], (255 - np.arange(256)).astype(np.uint8)), {}


def _b_vx_hist(pool, rng):
    return _b_vx_u8(pool, rng)[0], {"num_bins": 16, "offset": 0, "range_": 256}


def _b_vx_nms(pool, rng):
    return _b_vx_u8(pool, rng)[0], {"window": 3}


def _b_vx_affine(pool, rng):
    a = float(rng.uniform(-0.5, 0.5))
    M = np.array([[np.cos(a), -np.sin(a), rng.uniform(-3, 3)], [np.sin(a), np.cos(a), rng.uniform(-3, 3)]])
    return (_b_vx_u8(pool, rng)[0][0], M), {"interpolation": "bilinear", "border": "constant"}


def _b_vx_persp(pool, rng):
    H = np.eye(3) + np.array([[0.0, 0.03, 1.0], [0.02, 0.0, -1.0], [0.001, 0.001, 0.0]])
    return (_b_vx_u8(pool, rng)[0][0], H), {"interpolation": "nearest", "border": "constant"}


def _b_vx_remap(pool, rng):
    img = _b_vx_u8(pool, rng)[0][0]
    yy, xx = np.mgrid[0:img.shape[0], 0:img.shape[1]].astype(np.float64)
    return (img, xx + 0.5 * np.sin(yy / 3.0), yy), {"interpolation": "bilinear", "border": "constant"}


def _b_vx_nonlinear(pool, rng):
    return (_b_vx_u8(pool, rng)[0][0], np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)), {"function": "median", "border": "replicate"}


# --- 中国剰余定理。整数の剰余と法 / 帯域が先頭の剰余行列と周期 / 純音の絵 2 枚 / 部品の絵 2 枚。 --- #
def _b_residue_int(pool, rng):
    v = int(rng.integers(0, 693))
    return ([v % 7, v % 9, v % 11], [7, 9, 11]), {}


def _b_residue_real(pool, rng):
    p = np.array([7.0, 9.0, 11.0, 13.0])
    v = rng.uniform(-30.0, 30.0, 16)
    return ((v[None] % p[:, None]), p), {"lo": -40.0, "hi": 40.0}


def _b_residue_tones(pool, rng):
    xx = np.arange(96)[None, :] * np.ones((64, 1))
    per = 96.0 / np.array([13, 11, 9, 7])
    a = sum(np.cos(2 * np.pi * xx / p + i) for i, p in enumerate(per))
    F = np.fft.fft2(a)
    b = np.real(np.fft.ifft2(F * np.exp(-2j * np.pi * np.fft.fftfreq(96)[None, :] * 9.5)))
    return (a, b), {"periods": tuple(per), "sigma_px": 12.0, "max_disp": 20.0}


def _b_residue_part(pool, rng):
    yy, xx = np.mgrid[0:81, 0:81] - 40.0
    r, a = np.hypot(xx, yy), np.arctan2(-yy, xx)

    def part(t):
        return (((r > 8) & (r < 14) & (np.cos(3 * (a - t)) > 0.3)).astype(float)
                + ((r > 18) & (r < 24) & (np.cos(4 * (a - t)) > 0)).astype(float))
    return (part(0.7), part(0.0)), {"orders": (3, 4), "rings": ((8, 14), (18, 24))}


# --- 実験計画(opsmultivar)。自然単位の表は範囲つきで符号化 / 計画は自然単位へ戻す。 --- #
def _b_doe_encode(pool, rng):
    nat = np.column_stack([rng.uniform(150.0, 200.0, 12), 10.0 ** rng.uniform(0.0, 2.0, 12)])
    return (nat,), {"factors": [("temp", 150.0, 200.0, "C"), ("time", 1.0, 100.0, "s", "log")]}


def _b_doe_decode(pool, rng):
    return (__import__("doe").doe_box_behnken([("a", 0.0, 10.0), ("b", 1.0, 2.0), ("c", -5.0, 5.0)]),), {}


def _b_mv_table(pool, rng):
    t = rng.normal(size=(40, 2))
    return (t @ rng.normal(size=(2, 6)) + 0.1 * rng.normal(size=(40, 6)),), {"n_parallel": 20}


def _b_mv_pls(pool, rng):
    # 列を 12 本にする: 列が 10 本以下だと max_components(既定 10)が列の数で頭打ちになり、ノブが効かない
    t = rng.normal(size=(30, 2))
    X = t @ rng.normal(size=(2, 12)) + 0.1 * rng.normal(size=(30, 12))
    return (X, t @ np.array([1.0, -0.5]) + 0.05 * rng.normal(size=30)), {}


def _b_rsm_fit(pool, rng):
    d = __import__("doe").doe_central_composite(2, center=3)
    c = d["coded"]
    return (d, 5 - (c[:, 0] - 0.2) ** 2 - 2 * c[:, 1] ** 2 + 0.05 * rng.normal(size=len(c))), {}


def _b_main_effects(pool, rng):
    d = __import__("doe").doe_orthogonal_array("L9", 4)
    return (d, 10 + d["coded"][:, 0] - 0.5 * d["coded"][:, 1] + 0.1 * rng.normal(size=9)), {}


def _b_feat_images(pool, rng):
    g = np.linspace(0.0, 1.0, 24)
    return ([np.outer(g, g) * s + 0.01 * rng.random((24, 24)) for s in (0.5, 1.0, 2.0)],), {}


def _b_sens_morris(pool, rng):
    S = __import__("sensitivity")
    d = S.doe_morris(8, [("a", 0.0, 1.0), ("b", 0.0, 2.0), ("c", -1.0, 1.0)], seed=int(rng.integers(0, 100)))
    x = d["natural"]
    # c の効きを a の 6 % 前後に置く: negligible(既定 0.05)の上下で判定が変わる入力でないとノブが効かない
    return (d, 2 * x[:, 0] + x[:, 1] ** 2 + 0.06 * x[:, 2]), {}


def _b_sens_sobol(pool, rng):
    S = __import__("sensitivity")
    d = S.doe_saltelli(256, [("x1", -np.pi, np.pi), ("x2", -np.pi, np.pi), ("x3", -np.pi, np.pi)],
                       seed=int(rng.integers(0, 100)))
    x = d["natural"]
    return (d, np.sin(x[:, 0]) + 7 * np.sin(x[:, 1]) ** 2 + 0.1 * x[:, 2] ** 4 * np.sin(x[:, 0])), {"n_boot": 50}


def _b_confounding(pool, rng):
    # n と d の列の角度を cos = 0.98(γ ≈ 7)に置く: threshold(既定 10)の上下で交絡の判定が変わる入力
    q, _ = np.linalg.qr(rng.normal(size=(60, 4)))
    d = 0.98 * q[:, 0] + np.sqrt(1 - 0.98 ** 2) * q[:, 1]
    return (np.column_stack([q[:, 0], d, q[:, 2], q[:, 3] + 0.5 * q[:, 2]]),), \
        {"names": ["n", "d", "gain", "offset"], "log_params": True}


def _b_residual_pca(pool, rng):
    R = 0.1 * rng.normal(size=(20, 48)) + np.outer(rng.normal(size=20), np.sin(np.linspace(0, 4, 48))) * 0.3
    return (R,), {"n_perm": 20}


# --- sim-to-real 較正(opssimcal)。模型は種(観測つきの例)を使い、画像は模型が出す形で作る。 --- #
def _b_simcal_model(pool):
    return (pool.get("simmodel") or [None])[0] or __import__("simcal").simcal_model()


def _b_simcal_observe(pool, rng):
    sc = __import__("simcal")
    m = _b_simcal_model(pool)
    imgs = [y + rng.normal(0.0, 3.0, y.shape) for y in sc.simcal_simulate(m, {"f": 25.0, "gain": 800.0})]
    return (m, imgs), {"align": True}


def _b_simcal_screen(pool, rng):
    return (_b_simcal_model(pool),), {"size": 4}


def _b_simcal_uncertainty(pool, rng):
    # ブートストラップの道を通す(既定の laplace では n_boot が効かない)。n_boot は小さく(探針は速さが要る)
    res = (pool.get("calresult") or [None])[0] or __import__("simcal").simcal_fit(_b_simcal_model(pool))
    return (res,), {"method": "bootstrap", "n_boot": 8}


# --- カメラ校正(opscalib、2026-10-23)。引数は既知寸法の校正板と既知の姿勢から閉形式で作る。 --- #
#: 族の共通の真値: 内部パラメータ・校正板(7x7、10 mm)・板の姿勢(600 mm 先で x 軸まわり 0.2 rad)。
_CALIB_K = {"fx": 500.0, "fy": 500.0, "cx": 128.0, "cy": 128.0}


def _calib_pose(rx=0.2, ry=0.0, rz=0.0, t=(0.0, 0.0, 600.0)):
    cx, sx, cy, sy, cz, sz = (np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry),
                              np.cos(rz), np.sin(rz))
    R = (np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1.0]])
         @ np.array([[cy, 0, sy], [0, 1.0, 0], [-sy, 0, cy]])
         @ np.array([[1.0, 0, 0], [0, cx, -sx], [0, sx, cx]]))
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = t
    return T


def _calib_world():
    import caltab as _ct
    xy = _ct.create_caltab(7, 7, 10.0)["points"][:, ::-1]          # (y, x) -> (x, y) mm
    return xy, np.column_stack([xy, np.zeros(len(xy))])


def _b_calib_project(pool, rng):
    return (_calib_world()[1], _CALIB_K, _calib_pose()), {}


def _b_calib_project_P(pool, rng):
    import calib as _cb
    P = _cb._K(_CALIB_K) @ _calib_pose()[:3]
    return (_calib_world()[1], P), {}


def _b_calib_project_hom(pool, rng):
    import calib as _cb
    w = _calib_world()[1]
    return (np.column_stack([w, np.ones(len(w))]), _cb._K(_CALIB_K) @ _calib_pose()[:3]), {}


def _b_calib_plane_H(pool, rng):
    # 画素 (col, row) -> 板の (x, y) mm の平面ホモグラフィ(K [r1 r2 t] の逆)
    import calib as _cb
    T = _calib_pose()
    H = np.linalg.inv(_cb._K(_CALIB_K) @ np.column_stack([T[:3, 0], T[:3, 1], T[:3, 3]]))
    return H / H[2, 2]


def _b_calib_i2w(pool, rng):
    import calib as _cb
    px = _cb.project_3d_point(_calib_world()[1], _CALIB_K, _calib_pose())
    return (px[:, ::-1].copy(), _b_calib_plane_H(pool, rng)), {}


def _b_calib_ip2w(pool, rng):
    import calib as _cb
    px = _cb.project_3d_point(_calib_world()[1], _CALIB_K, _calib_pose())
    return (_CALIB_K, _calib_pose(), px), {}


def _b_calib_contour(pool, rng):
    import calib as _cb
    px = _cb.project_3d_point(_calib_world()[1], _CALIB_K, _calib_pose())
    return ({"shape": "polyline", "cs": [px[:7, ::-1].copy(), px[7:14, ::-1].copy()]},
            _b_calib_plane_H(pool, rng)), {}


def _b_calib_i2w_map(pool, rng):
    return (_CALIB_K, _calib_pose(), (24, 32)), {}


def _b_calib_radial(pool, rng):
    return (_CALIB_K, -1e-6, (24, 32)), {}


def _b_calib_sim(pool, rng):
    import caltab as _ct
    return (_ct.create_caltab(7, 7, 10.0), _CALIB_K, _calib_pose(), 256), {}


def _b_calib_disp(pool, rng):
    import caltab as _ct
    return (_ct.gen_caltab(5, 5, 10.0, 0.3, 64),), {}


def _b_calib_find(pool, rng):
    import caltab as _ct
    return (_ct.sim_caltab(_ct.create_caltab(7, 7, 10.0), _CALIB_K, _calib_pose(), 256)["image"],), {}


def _b_calib_marks_pose(pool, rng):
    import caltab as _ct
    board = _ct.create_caltab(7, 7, 10.0)
    img = _ct.sim_caltab(board, _CALIB_K, _calib_pose(), 256)["image"]
    return (img, _CALIB_K, board), {}


def _b_calib_zhang(pool, rng):
    import calib as _cb
    xy, world = _calib_world()
    poses = [_calib_pose(0.3, -0.2, 0.1, (5, -3, 400)), _calib_pose(-0.25, 0.35, -0.4, (-10, 8, 450)),
             _calib_pose(0.15, 0.15, 0.9, (0, 0, 380)), _calib_pose(-0.4, -0.1, 0.3, (12, -4, 420))]
    return (xy, [_cb.project_3d_point(world, _CALIB_K, P) for P in poses]), {}


def _b_calib_hand_eye(pool, rng):
    X = _calib_pose(0.3, -0.2, 0.15, (12.0, -5.0, 30.0))
    A = [_calib_pose(0, 0, 0, (0, 0, 0)), _calib_pose(0.4, 0, 0, (10, 0, 5)),
         _calib_pose(0, 0.5, 0, (0, 12, -4)), _calib_pose(0, 0, 0.6, (-6, 3, 9))]
    Xi = np.linalg.inv(X)
    return (A, [Xi @ a @ X for a in A]), {}


def _b_calib_fit2d(pool, rng):
    # 非等方ピッチの格子(行と列の取り違えは格子でしか露見しない)を回して縮めて動かす
    r, c = np.mgrid[0:6, 0:6]
    src = np.column_stack([r.ravel() * 4.0, c.ravel() * 7.0])
    th = 0.37
    R = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]])
    return (src, 1.5 * (src @ R.T) + np.array([13.0, -21.0])), {}


def _b_calib_angle_rigid(pool, rng):
    return (10.0, 20.0, 0.2, 35.0, -4.0, 0.9), {}


# --- 符号系の頑健照合(opscodematch)。乱数は共有の列を引かず、固定の種で 1 枚の場面を作る。 --- #
def _codematch_scene():
    from scipy import ndimage as _ndi
    rr = np.random.default_rng(20261018)
    a = _ndi.gaussian_filter(rr.random((64, 72)), 1.5)
    return (a - a.min()) / (a.max() - a.min())


def _b_codematch_pair(pool, rng):
    # 場面とその一部(24 x 28、列数は偶数 = SCC の組が全列を覆う)。正解は左上 (20, 24)。
    img = _codematch_scene()
    return (img, img[20:44, 24:52].copy()), {}


def _b_codematch_rrf(pool, rng):
    # 背景と、明るさを単調に変えたうえで 16 x 16 の物を置いた現在の画像。
    bg = _codematch_scene()
    cur = bg ** 0.7
    cur[24:40, 30:46] = 1.0 - bg[0:16, 0:16]
    return (bg, cur), {}


# --- 収束型の演算(opsconverge)。乱数は引かない(op の内側の固定の種だけ)。 --- #
def _b_rl_until(pool, rng):
    # ポアソンの食い違い原理は光子数(非負の整数)を要る。汎用の 0..1 画像では「計数でない」と拒否するのが正しいので、
    # 例の計数画像(棒と円をガウスでぼかしてポアソン雑音、固定の種)を渡す。
    return (__import__("deconvstop")._example_counts(),), {}


def _b_mc_photon_slab(pool, rng):
    # 大きさだけを縮める(既定の 10 万光子は探針の 2 回呼びには重い)。
    return (), {"n_photons": 4000, "batch": 2000}


def _b_graph_adj(pool, rng):
    B = (rng.random((40, 40)) < 0.12).astype(int)
    np.fill_diagonal(B, 0)
    return (B,), {}


def _b_graph_null(pool, rng):
    B = (rng.random((40, 40)) < 0.12).astype(int)
    np.fill_diagonal(B, 0)
    return (B,), {"n_samples": 3, "swaps_per_edge": 2, "seed": 0}


def _b_graph_swap(pool, rng):
    B = (rng.random((40, 40)) < 0.12).astype(int)
    np.fill_diagonal(B, 0)
    return (B,), {"pairs": [(0, 1), (2, 3), (4, 5)]}


def _b_graph_consensus(pool, rng):
    # 3 個体、同じ 30 節点。核 + 個体ごとの揺らぎ(全員に在る辺が必ずある)。
    core = (rng.random((30, 30)) < 0.08)
    mats = {}
    for k in "abc":
        B = (core | (rng.random((30, 30)) < 0.05)).astype(int)
        np.fill_diagonal(B, 0)
        mats[k] = B
    return (mats,), {"ordered": True, "n_null": 2, "swaps_per_edge": 1}


_SWC_Y = "1 1 0 0 0 5 -1\n2 3 10 0 0 1 1\n3 3 20 0 0 1 2\n4 3 30 10 0 1 3\n5 3 30 -10 0 1 3\n"


def _b_tree_swc(pool, rng):
    return (_SWC_Y,), {}


def _b_tree_table(pool, rng):
    import treemorph
    return (treemorph.tree_from_swc(_SWC_Y),), {}


def _b_tree_labels(pool, rng):
    import treemorph
    t = treemorph.tree_from_swc(_SWC_Y)
    return (t, rng.integers(1, 4, len(t["id"]))), {}


def _b_physarum_graph(pool, rng):
    n = 5
    A = np.zeros((n * n, n * n))
    for r in range(n):
        for c in range(n):
            u = r * n + c
            if c + 1 < n:
                A[u, u + 1] = A[u + 1, u] = rng.uniform(0.5, 1.5)
            if r + 1 < n:
                A[u, u + n] = A[u + n, u] = rng.uniform(0.5, 1.5)
    return (A,), {"dt": 0.3, "max_iters": 600}


def _b_physarum_route(pool, rng):
    return (rng.uniform(0.5, 1.5, (8, 8)),), {"dt": 0.3, "max_iters": 600}


def _b_physarum_transport(pool, rng):
    (A,), _ = _b_physarum_graph(pool, rng)
    s = rng.uniform(0, 1, len(A))
    s -= s.mean()
    return (A, s), {"dt": 0.3, "max_iters": 600}


def _b_physarum_transport_image(pool, rng):
    return (rng.uniform(0, 1, (6, 7)), rng.uniform(0, 1, (6, 7))), {"dt": 0.3, "max_iters": 600}


def _b_car_poses(pool, rng):
    poses = np.array([[rng.uniform(-3, 3), rng.uniform(-3, 3), rng.uniform(-3.1, 3.1)],
                      [rng.uniform(-3, 3), rng.uniform(-3, 3), rng.uniform(-3.1, 3.1)]])
    return (poses,), {"radius": float(rng.uniform(0.5, 2.0)), "step": 0.1}


def _b_car_hybrid_astar(pool, rng):
    occ = np.zeros((16, 24), bool)
    occ[4:12, 12] = True                     # 途中に短い壁
    poses = np.array([[2.0, 8.0, 0.0], [22.0, 8.0, 0.0]])
    return (occ, poses), {"radius": 3.0, "cell": 1.0, "n_theta": 24, "max_expansions": 20000}


def _b_course_none(pool, rng):
    return (), {}


def _b_course_layout(pool, rng):
    import drivecourse as DC
    return ([DC.course_crank(), DC.course_s_curve()], [(0.0, 0.0, 0.0), (40.0, 0.0, 0.0)]), {}


def _b_course_grid(pool, rng):
    import drivecourse as DC
    return (DC.course_crank(),), {"cell": 0.5}


def _b_course_contains(pool, rng):
    import drivecourse as DC
    return (DC.course_crank(), rng.uniform(-5, 25, (40, 2))), {}


def _b_world_build(pool, rng):
    import drivecourse as DC
    return (DC.course_turnaround(),), {"props": [("cone", 2.0, 1.0, 0.0)]}


def _b_world_camera(pool, rng):
    import drivecourse as DC
    import driveworld as DW
    w = DW.world_build(DC.course_turnaround())
    return (w, DW.camera_pose((-3.0, 1.75, 1.4), (8.0, 1.75, 0.8)), DW.camera_intrinsics(60, 64, 40)), \
        {"width": 64, "height": 40}


def _b_load_asset(pool, rng):
    return ("cone",), {}


def _b_lidar_scan(pool, rng):
    import lidarsim as LS
    V = np.array([[-30.0, -30.0, -1.7], [30.0, -30.0, -1.7], [30.0, 30.0, -1.7], [-30.0, 30.0, -1.7],
                  [4.0, -1.0, -1.7], [6.0, -1.0, -1.7], [6.0, 1.0, -1.7], [4.0, 1.0, -1.7],
                  [4.0, -1.0, 0.3], [6.0, -1.0, 0.3], [6.0, 1.0, 0.3], [4.0, 1.0, 0.3]])
    F = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 9], [4, 9, 8], [5, 6, 10], [5, 10, 9], [6, 7, 11], [6, 11, 10],
                  [7, 4, 8], [7, 8, 11], [8, 9, 10], [8, 10, 11]])
    spec = LS.lidar_spec(n_beams=8, v_fov_deg=(-20.0, 5.0), azimuth_res_deg=2.0, range_max=40.0)
    return (V, F, spec, np.eye(4)), {}


def _b_ray_plane(pool, rng):
    d = rng.normal(size=(20, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    return (np.zeros(3), d, (0.0, 0.0, 1.0, 1.7)), {}


def _b_ray_box(pool, rng):
    d = rng.normal(size=(20, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    return (np.zeros(3), d, (2.0, -1.0, -1.0, 4.0, 1.0, 1.0)), {}


def _b_world_move(pool, rng):
    import drivecourse as DC
    import driveworld as DW
    w = DW.world_build(DC.course_turnaround(), props=[("cone", 2.0, 1.0, 0.0)])
    i = [k for k, o in enumerate(w["objects"]) if o["name"] == "cone"][0]
    return (w, i, 3.0, 1.5, 0.4), {}


def _b_two_poses(pool, rng):
    import driveworld as DW
    return (DW.camera_pose((-3.0, 1.75, 1.4), (8.0, 1.75, 0.8)), DW.camera_pose((-2.2, 1.75, 1.4), (8.8, 1.75, 0.8))), {}


def _b_K_T(pool, rng):
    import driveworld as DW
    T = np.eye(4)
    T[2, 3] = 0.8
    return (DW.camera_intrinsics(60, 64, 40), T), {}


def _b_depth_K_T(pool, rng):
    import driveworld as DW
    T = np.eye(4)
    T[2, 3] = 0.8
    return (rng.uniform(5, 30, (40, 64)), DW.camera_intrinsics(60, 64, 40), T), {}


def _b_ttc_truth(pool, rng):
    (d, K, T), _ = _b_depth_K_T(pool, rng)
    return (d, K, T, 0.1), {}


def _b_ttc_flow(pool, rng):
    import drivettc as TT
    (d, K, T), _ = _b_depth_K_T(pool, rng)
    f = TT.flow_from_depth_motion(d, K, T)
    return (f["u"], f["v"], 0.1), {"foe": TT.foe_from_motion(K, T)}


def _b_ttc_scale(pool, rng):
    return (20.0, 22.0, 0.1), {}


def _b_ttc_range(pool, rng):
    return (20.0, 16.0), {}


def _b_label_extent(pool, rng):
    L = np.zeros((20, 24), int)
    L[4:9, 6:15] = 2
    return (L, 2), {}


def _b_rss_p(pool, rng):
    import rsssafety as RS
    return (RS.rss_params(),), {}


def _b_rss_stop(pool, rng):
    return (8.0, 1.0, 3.5, 4.0), {}


def _b_rss_two_v(pool, rng):
    import rsssafety as RS
    return (8.0, 2.0, RS.rss_params()), {}


def _b_rss_lat(pool, rng):
    import rsssafety as RS
    return (0.3, -0.2, RS.rss_params()), {}


def _b_rss_check(pool, rng):
    import rsssafety as RS
    return (20.0, 8.0, 2.0, RS.rss_params()), {}


def _b_rss_lat_check(pool, rng):
    import rsssafety as RS
    return (2.0, 0.3, -0.2, RS.rss_params()), {}


def _b_rss_worst(pool, rng):
    import rsssafety as RS
    return (30.0, 8.0, 2.0, RS.rss_params()), {"dt": 0.01}


def _b_rss_worst_lat(pool, rng):
    import rsssafety as RS
    return (2.0, 0.3, -0.2, RS.rss_params()), {"dt": 0.01}


def _b_xy_grid(pool, rng):
    X, Y = np.meshgrid(np.linspace(-5.0, 5.0, 12), np.linspace(-4.0, 4.0, 10))
    return (X, Y), {"seed": 3, "freq": 0.7}


def _b_fbm_p(pool, rng):
    return (0,), {"n_waves": 32}


def _b_seed_only(pool, rng):
    return (0,), {}


def _b_fbm_field(pool, rng):
    import driveterrain as DTR
    X, Y = np.meshgrid(np.linspace(-20.0, 20.0, 12), np.linspace(-16.0, 16.0, 10))
    return (X, Y, DTR.fbm_params(0, n_waves=32)), {}


def _b_field_dx(pool, rng):
    import driveterrain as DTR
    xs = np.arange(48) * 1.0
    X, Y = np.meshgrid(xs, xs)
    return (DTR.fbm_height(X, Y, DTR.fbm_params(0, n_waves=64, f_min=1 / 40.0, f_max=1 / 4.0)), 1.0), {}


def _b_slope(pool, rng):
    (Z, dx), _ = _b_field_dx(pool, rng)
    return (Z, dx, 1 / 20.0, 1 / 5.0), {"n_bins": 16}


def _b_course_xy(pool, rng):
    import drivecourse as DC
    return (DC.course_road(30.0, 7.0), rng.uniform(-10, 40, (50, 2))), {}


def _b_terrain_p(pool, rng):
    return (0,), {"n_waves": 32, "road_amp": 0.5}


def _b_terrain_field(pool, rng):
    import drivecourse as DC
    import driveterrain as DTR
    X, Y = np.meshgrid(np.linspace(-10.0, 40.0, 12), np.linspace(-10.0, 17.0, 10))
    return (X, Y, DTR.terrain_params(0, n_waves=32)), {"course": DC.course_road(30.0, 7.0)}


def _b_terrain_mesh(pool, rng):
    import drivecourse as DC
    import driveterrain as DTR
    return (DTR.terrain_params(0, n_waves=32), DC.course_road(30.0, 7.0), (-8.0, 38.0, -8.0, 15.0)), {"step": 4.0}


def _b_world_terrain(pool, rng):
    import drivecourse as DC
    import driveterrain as DTR
    import driveworld as DW
    w = DW.world_build(DC.course_road(30.0, 7.0), props=[("cone", 4.0, 3.5, 0.0)], ground_step=4.0)
    return (w, DTR.terrain_params(0, n_waves=32)), {"step": 4.0}


def _b_world_view(pool, rng):
    import drivecourse as DC
    import driveterrain as DTR
    import driveworld as DW
    w = DW.world_build(DC.course_road(30.0, 7.0), ground_step=4.0)
    DTR.world_apply_terrain(w, DTR.terrain_params(0, n_waves=32), step=4.0)
    K = DW.camera_intrinsics(60.0, 96, 60)
    P = DW.camera_pose((1.0, 3.5, 1.35), (21.0, 3.5, 0.9))
    return (w, DW.world_camera(w, P, K, 96, 60), P, K, DTR.material_params(0)), {}


def _b_tree(pool, rng):
    return (5.0, 0.15, 1.5), {"kind": "conifer"}


def _b_ped(pool, rng):
    return (1.7,), {}


def _b_crosswalk(pool, rng):
    return ((10.0, 0.0), (10.0, 7.0), 3.0), {}


def _b_add_mesh(pool, rng):
    import drivecourse as DC
    import driveterrain as DTR
    import driveworld as DW
    w = DW.world_build(DC.course_road(30.0, 7.0), ground_step=4.0)
    return (w, DTR.tree_mesh(5.0), 2.0, -4.0, 0.3), {"name": "tree"}


def _b_scatter(pool, rng):
    import drivecourse as DC
    return (DC.course_road(30.0, 7.0), (-10.0, 40.0, -10.0, 17.0)), {"n": 8, "r_min": 3.0, "margin": 2.0, "seed": 1}


def _b_mesh_vol(pool, rng):
    import driveterrain as DTR
    m = DTR.tree_mesh(5.0, 0.15, 1.5, "conifer")
    return (m["V"], m["F"]), {}


def _b_foe_flow(pool, rng):
    import drivettc as TT
    (d, K, T), _ = _b_depth_K_T(pool, rng)
    f = TT.flow_from_depth_motion(d, K, T)
    return (f["u"], f["v"]), {}


def _b_ball_bp(pool, rng):
    import ballistics as BL
    return BL.ball_params()


def _b_ball_ip(pool, rng):
    import ballistics as BL
    return BL.impact_params(0.9, 0.25)


def _b_flight_vac(pool, rng):
    return ((0.0, 0.0, 0.5), (3.0, 0.2, 1.0), np.linspace(0.0, 0.05, 6)), {}


def _b_flight_ode(pool, rng):
    return ((0.0, 0.0, 0.5), (3.0, 0.2, 1.0), (0.0, 200.0, 0.0), _b_ball_bp(pool, rng), 0.05), {"dt": 1e-3}


def _b_flight_sim(pool, rng):
    return ((0.0, 0.0, 0.02), (3.0, 0.2, -1.0), (0.0, 200.0, 0.0), _b_ball_bp(pool, rng), _b_ball_ip(pool, rng), 0.05), {"dt": 1e-3}


def _b_flight_state(pool, rng):
    return ((0.0, 0.0, 0.5), (3.0, 0.2, 1.0), (0.0, 200.0, 0.0), _b_ball_bp(pool, rng), 0.02), {"n_steps": 10}


def _b_spin_ratio(pool, rng):
    return (np.linspace(0.0, 0.5, 8),), {}


def _b_reynolds(pool, rng):
    return (np.geomspace(1e2, 1e5, 8),), {}


def _b_bounce(pool, rng):
    return ((5.0, -0.3, -2.6), (0.0, 240.0, 0.0), (0.0, 0.0, 1.0), _b_ball_bp(pool, rng), _b_ball_ip(pool, rng)), {}


def _b_contact_L(pool, rng):
    return ((5.0, -0.3, -2.6), (0.0, 240.0, 0.0), (0.0, 0.0, 1.0), _b_ball_bp(pool, rng)), {}


def _b_apex_seq(pool, rng):
    return (0.305, 0.9, 4), {}


def _b_bounce_time(pool, rng):
    return (0.305, 0.9), {}


def _b_apexes(pool, rng):
    import ballistics as BL
    return (BL.apex_sequence(0.305, 0.9, 4),), {}


def _b_intervals(pool, rng):
    return (np.array([0.0, 0.5, 0.95, 1.355]),), {}


def _b_t_p(pool, rng):
    import ballistics as BL
    t = np.linspace(0.0, 0.05, 6)
    return (t, BL.flight_vacuum((0.0, 0.0, 0.5), (3.0, 0.2, 1.0), t)), {}


def _b_flight_fit(pool, rng):
    (t, p), _ = _b_t_p(pool, rng)
    return (t, p, (0.0, 200.0, 0.0), _b_ball_bp(pool, rng)), {"iters": 2, "dt": 1e-3}


def _b_fit_spin(pool, rng):
    import ballistics as BL
    # 9 パラメータ(p0・v0・ω)は ≥ 10 標本が要る。回転ありの軌跡を渡す(回転なしでも走るが ω の列が弱い)
    bp = _b_ball_bp(pool, rng)
    f = BL.flight_ode((0.0, 0.0, 0.5), (8.0, 0.5, 2.0), (0.0, 200.0, 0.0), bp, 0.121, 1e-3)
    idx = np.arange(0, 120, 10)
    return (f["t"][idx], f["p"][idx], bp), {"iters": 2, "dt": 1e-3}


def _b_fit_spin_aero(pool, rng):
    import ballistics as BL
    # 10 パラメータ(p0・v0・ω・C_d)は ≥ 12 標本が要る。回転ありの軌跡を渡す(bp["cl"] は None = スピン比の式でないと |ω| が読めない)
    bp = _b_ball_bp(pool, rng)
    f = BL.flight_ode((0.0, 0.0, 0.5), (8.0, 0.5, 2.0), (0.0, 200.0, 0.0), bp, 0.121, 1e-3)
    idx = np.arange(0, 120, 8)
    # omega_max は 2 反復の到達値(≈109 rad/s)より下に置く: 半分(30)・既定(60)・2 倍(120)で上限の効き方が変わる(さもないと dead knob に数えられる)
    return (f["t"][idx], f["p"][idx], bp), {"iters": 2, "dt": 1e-3, "omega_max": 60.0}


def _b_fit_aero(pool, rng):
    import ballistics as BL
    # 8 パラメータの同定は ≥ 8 標本が要り、真空の軌跡だと C_d・C_L の列が消えて cond = inf → 抗力 + マグヌスの軌跡を渡す
    bp = _b_ball_bp(pool, rng)
    f = BL.flight_ode((0.0, 0.0, 0.5), (8.0, 0.5, 2.0), (0.0, 200.0, 0.0), bp, 0.101, 1e-3)
    idx = np.arange(0, 100, 10)
    return (f["t"][idx], f["p"][idx], (0.0, 200.0, 0.0), bp), {"iters": 2, "dt": 1e-3}


def _b_fit_bounce(pool, rng):
    import ballistics as BL
    (v, w, n, bp, ip), _ = _b_bounce(pool, rng)
    b = BL.bounce(v, w, n, bp, ip)
    return (v, w, b["v"], b["omega"], n, bp), {}


def _b_slide(pool, rng):
    return (2.0, 0.3), {}


def _b_mu(pool, rng):
    return (0.3,), {}


def _b_mu_from_stop(pool, rng):
    return (2.0, 0.68), {}


def _b_roll_slide(pool, rng):
    return ((1.0, 0.0, 0.0), (0.0, 50.0, 0.0), (0.0, 0.0, 1.0), _b_ball_bp(pool, rng)), {}


def _b_tether(pool, rng):
    return ((0.3, 0.0, -0.2), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.4, 0.2), {"dt": 1e-3}


def _b_pendulum(pool, rng):
    return (0.4,), {}


def _b_cup(pool, rng):
    return ((0.0, 0.0, 0.03), (0.0, 0.0, -0.3), (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 0.03, 0.02), {}


def _b_thrust_ode(pool, rng):
    return ((0.0, 0.0, 0.5), (3.0, 0.2, 1.0), (0.5, 0.0, 0.2), _b_ball_bp(pool, rng), 0.05), {"dt": 1e-3}


def _b_thrust_tp(pool, rng):
    import ballistics as BL
    # 推力あり/なしの当てはめは ≥ 8 標本が要る。推力つきの軌跡を 10 点で渡す(ファザーは型と走ることだけ見る)。
    bp = _b_ball_bp(pool, rng)
    f = BL.thrust_ode((0.0, 0.0, 0.5), (3.0, 0.2, 1.0), (0.5, 0.0, 0.2), bp, 0.101, 1e-3)
    idx = np.arange(0, 100, 10)
    # 1 mm の雑音を足す: 雑音ゼロの真値は残差が離散化の床にあり、ballistic_vs_thrust は AIC の比較を拒否する(2026-10-23)
    return (f["t"][idx], f["p"][idx] + rng.normal(0.0, 1e-3, (len(idx), 3)), bp), {"iters": 2, "dt": 1e-3}


def _b_aic(pool, rng):
    return (2.0, 10, 3), {}


def _b_time_stretch(pool, rng):
    return (9.80665 / 4.0,), {}


def _b_ball_img(pool, rng):
    rr, cc = np.mgrid[0:60, 0:96]
    img = 0.05 * rng.random((60, 96))
    img[(rr - 30.0) ** 2 + (cc - 48.0) ** 2 <= 4.0 ** 2] = 1.0
    return (img,), {"mode": "bright"}


def _b_ball_dets(pool, rng):
    dets = [[{"col": 40.0 + 3.0 * k, "row": 30.0 - 1.0 * k, "radius": 4.0, "area": 50, "fill": 0.9, "score": 6.4}]
            for k in range(4)]
    return (dets,), {"max_jump": 40.0}


def _b_kalman(pool, rng):
    import ballistics as BL
    t = np.arange(8) * 0.01
    return (BL.flight_vacuum((0.0, 0.0, 0.5), (3.0, 0.2, 1.0), t), 0.01), {"q": 1.0, "r": 1e-3}


def _b_ball_cam(pool, rng):
    import ballworld as BW
    return BW.camera_rig(BW.table_params(), n=2, width=96, height_px=60)


def _b_reproject(pool, rng):
    import ballworld as BW
    cam = _b_ball_cam(pool, rng)[0]
    H = BW.table_params()["height"]
    return (np.array([[0.0, 0.0, H + 0.2], [0.3, 0.1, H + 0.3], [-0.3, -0.1, H + 0.25]]), cam["pose"], cam["K"]), {}


def _b_tri_dlt(pool, rng):
    import ballworld as BW
    import balltrack as BT
    rig = _b_ball_cam(pool, rng)
    X = np.array([[0.2, 0.1, BW.table_params()["height"] + 0.25]])
    uvs = np.array([BT.reproject(X, c["pose"], c["K"])[0] for c in rig])
    return (uvs, np.array([c["pose"] for c in rig]), np.array([c["K"] for c in rig])), {}


def _b_track_tri(pool, rng):
    import ballworld as BW
    import balltrack as BT
    rig = _b_ball_cam(pool, rng)
    H = BW.table_params()["height"]
    X = np.array([[0.0, 0.0, H + 0.2], [0.1, 0.02, H + 0.25], [0.2, 0.04, H + 0.28]])
    tracks = []
    for c in rig:
        uv = BT.reproject(X, c["pose"], c["K"])
        tracks.append({"frame": np.arange(3), "col": uv[:, 0], "row": uv[:, 1], "radius": np.full(3, 4.0),
                       "found": np.ones(3, bool)})
    return (tracks, np.array([c["pose"] for c in rig]), np.array([c["K"] for c in rig]), 3), {}


def _b_bounce_det(pool, rng):
    t = np.arange(12) * 0.01
    return (t, 0.1 + np.abs(t - 0.05) * 2.0), {"min_gap": 2}


def _b_marker_dir(pool, rng):
    return ((50.0, 31.0), (48.0, 30.0), 4.0), {}


def _b_spin_markers(pool, rng):
    import ballworld as BW
    d0 = np.array([[0.0, 0.0, 1.0], [0.6, 0.0, 0.8], [0.0, 0.6, 0.8]])
    R = BW.rotation_from_omega((0.0, 50.0, 0.0), 1e-3)
    return (d0, d0 @ R.T, 1e-3), {}


def _b_spin_marker_seq(pool, rng):
    import ballworld as BW
    d = np.array([[0.0, 0.0, 1.0], [0.6, 0.0, 0.8], [0.0, 0.6, 0.8], [-0.5, 0.3, 0.81]])
    seq, R = [], np.eye(3)
    for _ in range(8):
        seq.append(d @ R.T)
        R = BW.rotation_from_omega((0.0, 50.0, 10.0), 1e-3) @ R
    return (seq, 1e-3), {}


def _b_table_world(pool, rng):
    import ballworld as BW
    return (BW.table_params(),), {}


def _b_icosphere(pool, rng):
    return (0.02, 1), {}


def _b_ball_mesh(pool, rng):
    return (0.02, 1), {}


def _b_add_ball(pool, rng):
    import ballworld as BW
    tp = BW.table_params()
    return (BW.table_world(tp), BW.ball_mesh(0.02, 1), (0.0, 0.0, tp["height"] + 0.2)), {}


def _b_ball_pose(pool, rng):
    import ballworld as BW
    (w, m, p), _ = _b_add_ball(pool, rng)
    i = BW.add_ball(w, m, p)
    return (w, i, (0.1, 0.0, p[2]), np.eye(3)), {}


def _b_rot_omega(pool, rng):
    return ((0.0, 50.0, 0.0), 1e-3), {}


def _b_cam_rig(pool, rng):
    import ballworld as BW
    return (BW.table_params(),), {"n": 2, "width": 96, "height_px": 60}


def _b_ball_truth(pool, rng):
    import ballworld as BW
    (w, m, p), _ = _b_add_ball(pool, rng)
    i = BW.add_ball(w, m, p)
    return (w, i, _b_ball_cam(pool, rng)[0]), {}


def _b_rp(pool, rng):
    import racket as RK
    return RK.racket_params()


def _b_racket_impact(pool, rng):
    return ((5.0, 0.0, -1.0), (0.0, 200.0, 0.0), (-1.0, 0.0, 0.0), (-2.0, 0.0, 0.0), _b_ball_bp(pool, rng), _b_rp(pool, rng)), {}


def _b_hit_check(pool, rng):
    return ((1.55, 0.02, 1.0), (1.55, 0.0, 1.0), (-1.0, 0.0, 0.0), _b_rp(pool, rng), 0.02), {}


def _b_aim(pool, rng):
    return ((-1.3, 0.0, 1.0), (0.75, 0.1, 0.76), 0.3, _b_ball_bp(pool, rng)), {"refine": 2, "dt": 1e-3}


def _b_racket_plan(pool, rng):
    return ((5.0, 0.0, -1.0), (0.0, 200.0, 0.0), (-4.0, 0.3, 1.5), _b_ball_bp(pool, rng), _b_rp(pool, rng)), {"refine": 2}


def _b_racket_move(pool, rng):
    return ((1.55, 0.0, 1.0), (0.0, 0.0, 0.0), (1.55, 0.2, 1.1), 0.01, _b_rp(pool, rng)), {}


def _b_strategy(pool, rng):
    import ballworld as BW
    ctx = {"opp_pos": np.array([1.55, 0.1, 1.0]), "shot_index": 1, "tp": BW.table_params(), "prev_target": (0.75, 0.05)}
    return (0, ctx, np.random.default_rng(0)), {}


def _b_shot_legal(pool, rng):
    import ballworld as BW
    tp = BW.table_params()
    return ((-1.3, 0.0, tp["height"] + 0.25), (5.0, 0.0, 1.5), (0.0, 0.0, 0.0), _b_ball_bp(pool, rng), _b_ball_ip(pool, rng), tp,
            1.55, 0), {}


def _b_rally(pool, rng):
    import ballworld as BW
    return (_b_ball_bp(pool, rng), _b_rp(pool, rng), BW.table_params()), {"max_hits": 2, "retries": 0, "seed": 0}


def _b_sign_kind(pool, rng):
    # 文字の無い種類(no_entry = 赤地に白の横棒)にして、フォントの有無で結果が変わらないようにする
    return ("no_entry",), {}


def _b_sign_img(pool, rng):
    return ("no_entry",), {"size_px": 64}


def _b_plate_mesh(pool, rng):
    import roadjp as RJ
    return (RJ.sign_image("no_entry", size_px=64), 0.6, 0.6), {"cell": 4}


def _b_sign_mesh(pool, rng):
    return ("no_entry",), {"size_px": 64}


def _b_add_sign(pool, rng):
    import driveworld as DW
    return (DW._empty_world(), "no_entry", 5.0, -4.0, 0.0), {"size_px": 64}


def _b_signal_jp(pool, rng):
    return (), {"state": "red"}


def _b_add_signal_jp(pool, rng):
    import driveworld as DW
    return (DW._empty_world(), 10.0, 0.0, 0.0), {"state": "red", "arm": 2.0}


def _b_kp(pool, rng):
    import kendama as KD
    return KD.kendama_params()


def _b_kp_vac(pool, rng):
    import kendama as KD
    return KD.kendama_params(rho=0.0)


def _b_kp_only(pool, rng):
    return (_b_kp(pool, rng),), {}


def _b_ellk(pool, rng):
    return (0.5,), {}


def _b_period_exact(pool, rng):
    return (0.39, 1.0), {}


def _b_launch_speed(pool, rng):
    return (1.0, 0.39), {}


def _b_rod(pool, rng):
    return (0.39, 1.0, 0.2), {"dt": 1e-3}


def _b_tension(pool, rng):
    return (1.0, 0.3, 0.39, 0.075), {}


def _b_slack_angle(pool, rng):
    return (2.0, 0.39), {}


def _b_ken_catch(pool, rng):
    kp = _b_kp(pool, rng)
    c = np.array([0.1, 0.2, 0.3])
    return (kp, c + np.array([0.0, 0.0, kp["cup_rest_height"]]), (0.0, 0.0, -0.1), c), {}


def _b_ken_sim(pool, rng):
    # 手元固定・真空・計画なしの 0.2 s(200 step): 張ったままの振り子(ballistics.tether_simulate と同じ軌跡)
    kp = _b_kp_vac(pool, rng)
    L = kp["string"]
    return (kp, (0.0, 0.0, 0.0)), {"p0": (0.0, 0.0, -L), "v0": (1.0, 0.0, 0.0), "t_end": 0.2, "dt": 1e-3}


def _b_perceiver(pool, rng):
    return (np.random.default_rng(0), 0.01, 0.0), {}


def _b_success(pool, rng):
    return (_b_kp(pool, rng),), {"n": 1, "seed": 0, "t_end": 0.6}


def _b_ken_mesh(pool, rng):
    return (_b_kp(pool, rng),), {}


def _b_add_ken(pool, rng):
    import driveworld as DW
    import kendamaworld as KW
    return (DW._empty_world(), KW.ken_mesh(_b_kp(pool, rng)), (0.0, 0.0, 1.0)), {}


def _b_ken_pose(pool, rng):
    import kendamaworld as KW
    (w, m, p), _ = _b_add_ken(pool, rng)
    i = KW.add_ken(w, m, p)
    return (w, i, (0.05, 0.0, 1.1), np.eye(3)), {}


def _b_string_mesh(pool, rng):
    return ((0.0, 0.0, 0.6), (0.0, 0.0, 1.0)), {}


def _b_add_string(pool, rng):
    import driveworld as DW
    return (DW._empty_world(), (0.0, 0.0, 0.6), (0.0, 0.0, 1.0)), {}


def _b_string_set(pool, rng):
    import kendamaworld as KW
    (w, a, b), _ = _b_add_string(pool, rng)
    i = KW.add_string(w, a, b)
    return (w, i, (0.2, 0.1, 0.7), (0.0, 0.0, 1.0)), {}


def _b_ken_world(pool, rng):
    return (_b_kp(pool, rng),), {"subdiv": 1}


def _b_ken_rig(pool, rng):
    return (_b_kp(pool, rng),), {"n": 2, "width": 96, "height_px": 60}


def _b_ken_truth(pool, rng):
    import kendamaworld as KW
    kp = _b_kp(pool, rng)
    w = KW.kendama_world(kp, subdiv=1)
    return (w, w["kendama"]["ken"], KW.kendama_rig(kp, n=2, width=96, height_px=60)[0]), {}


def _b_staged(pool, rng):
    return (_b_kp(pool, rng),), {}


def _b_parabola_g(pool, rng):
    t = np.linspace(0.0, 0.07, 8)
    P = np.array([0.1, -0.2, 1.1]) + np.outer(t, [0.3, -0.1, 2.0]) - np.outer(4.905 * t * t, [0.0, 0.0, 1.0])
    return (t, P), {}


def _b_hole_img(pool, rng):
    rr, cc = np.mgrid[0:60, 0:60]
    img = np.full((60, 60, 3), 0.6)
    img[(rr - 30.0) ** 2 + (cc - 30.0) ** 2 <= 20.0 ** 2] = (1.0, 0.55, 0.05)
    img[(rr - 34.0) ** 2 + (cc - 36.0) ** 2 <= 5.0 ** 2] = (0.10, 0.06, 0.03)
    return (img, (30.0, 30.0), 20.0), {}


def _b_kendama_pose(pool, rng):
    import kendamaworld as KW
    kp = _b_kp(pool, rng)
    w = KW.kendama_world(kp, subdiv=1)
    return (w, (0.0, 0.0, 1.0), (0.05, -0.013, 0.7)), {}


def _b_ken_clear(pool, rng):
    return (_b_kp(pool, rng), (0.0, 0.0, 1.0), [(0.0, 0.0, 1.2), (0.0, 0.3, 1.0)]), {}


def _b_cam_perceiver(pool, rng):
    import kendamaworld as KW
    kp = _b_kp(pool, rng)
    w = KW.kendama_world(kp, subdiv=1)
    return (w, KW.kendama_rig(kp, n=2, width=96, height_px=72)), {"fps": 50.0, "window": 32}


def _b_kendama_combo(pool, rng):
    return (_b_kp(pool, rng),), {"n_catch": 1, "hand0": (0.0, 0.0, 1.1)}


def _long_road():
    import drivelong as DL
    return DL.road_profile([(0.0, 0.0), (20.0, 0.0), (40.0, 1.6), (44.0, 1.6)])


def _b_long_params(pool, rng):
    return (), {}


def _b_road_profile(pool, rng):
    return ([(0.0, 0.0), (20.0, 0.0), (40.0, 1.6), (44.0, 1.6)],), {}


def _b_road_eval(pool, rng):
    return (_long_road(), 25.0), {}


def _b_long_simulate(pool, rng):
    return (0.0, 5.0, lambda t, s, v: (0.0, 2.0)), {"t_end": 4.0, "dt": 0.05}


def _b_long_energy_residual(pool, rng):
    import drivelong as DL
    return (DL.long_simulate(0.0, 5.0, lambda t, s, v: (0.0, 2.0), t_end=4.0, dt=0.05),), {}


def _b_stopping_distance_grade(pool, rng):
    return (11.1, 0.75, 4.0), {"theta": 0.05}


def _b_stop_line_plan(pool, rng):
    return (5.5, 20.0), {}


def _b_plan_command(pool, rng):
    import drivelong as DL
    return (DL.stop_line_plan(5.5, 20.0),), {}


def _b_hill_hold_brake_min(pool, rng):
    return (0.08,), {}


def _b_hill_start_rollback(pool, rng):
    return (0.08, 1.0, 2.0), {}


def _b_hill_start_command(pool, rng):
    return (1.0, 1.0, 2.0, 1.0), {}


def _b_skill_test_thresholds(pool, rng):
    return (), {}


def _b_skill_test_score(pool, rng):
    return ([{"kind": "stop", "gap": 0.5}, {"kind": "start", "rollback": 0.1}],), {}


def _inf_tp():
    import driveinf as DI
    return DI.tile_params(tile=100.0, cells=4)


def _b_tile_hash(pool, rng):
    return (3, -4, 20261001), {"salt": 1}


def _b_pose_normalize(pool, rng):
    return (5, 2, 205.0, -3.0, 200.0), {}


def _b_tile_params(pool, rng):
    return (), {"tile": 100.0, "cells": 4}


def _b_tile_edge(pool, rng):
    return (0, 0, "E", _inf_tp()), {}


def _b_tile_ij(pool, rng):
    return (1, 2, _inf_tp()), {}


def _b_tile_xy(pool, rng):
    import numpy as np
    return (1, 2, np.array([10.0, 50.0, 99.0]), np.array([5.0, 50.0, 100.0]), _inf_tp()), {}


def _b_tile_mesh(pool, rng):
    return (1, 2, _inf_tp()), {"step": 20.0}


def _b_tile_digest(pool, rng):
    import driveinf as DI
    return (DI.tile_mesh(0, 0, _inf_tp(), step=20.0),), {}


def _b_tile_stream(pool, rng):
    return ({}, 0, 0, _inf_tp()), {"radius": 1, "step": 20.0}


def _b_global_to_tile(pool, rng):
    return (1234.5, -678.9, 200.0), {}


_TR_IDM = {"v0": 13.9, "T": 1.5, "a": 1.0, "b": 1.5, "s0": 2.0, "delta": 4.0}
_TR_BOX = (12.5, 2.5, 5.0, 2.0, 0.0)
_TR_PASS = (5.0, 3.0, 3.0, 8.0, 10.0)
_TR_BUS = {"bus_rear": 40.0, "bus_front": 52.0, "base": 0.002, "peak": 0.05, "spread": 4.0}


def _b_idm_accel(pool, rng):
    import numpy as np
    return (np.array([5.0, 10.0]), np.array([20.0, 30.0]), np.array([0.0, 1.0])), dict(_TR_IDM)


def _b_idm_gap(pool, rng):
    import numpy as np
    return (np.array([0.0, 5.0, 10.0]),), {k: _TR_IDM[k] for k in ("v0", "T", "s0", "delta")}


def _b_idm_platoon(pool, rng):
    import drivetraffic as TR
    p = {k: TR.driver_style("normal")[k] for k in ("v0", "T", "a", "b", "s0", "delta", "length")}
    return ((lambda t: 10.0 if t < 5 else 8.0), 3), {"params_per_vehicle": p, "dt": 0.1, "t_end": 20.0}


def _b_driver_style(pool, rng):
    return ("sloppy",), {"seed": 1}


def _b_lateral_wobble(pool, rng):
    return (200, 0.05), {"theta": 0.8, "sigma": 0.2, "seed": 3}


def _b_ou_estimate(pool, rng):
    import drivetraffic as TR
    return (TR.lateral_wobble(2000, 0.05, theta=0.8, sigma=0.2, seed=3), 0.05), {}


def _b_social_force(pool, rng):
    import numpy as np
    P = np.array([[0.0, 0.0], [10.0, 0.2]])
    V = np.array([[1.0, 0.0], [-1.0, 0.0]])
    G = np.array([[20.0, 0.0], [-10.0, 0.0]])
    return (P, V, G), {"dt": 0.05, "v0": 1.3, "tau": 0.5, "A": 25.0, "B": 0.08, "radius": 0.3}


def _b_ped_crossing(pool, rng):
    return ("wait_then_cross",), {}


def _b_occl_reveal(pool, rng):
    return ((0.0, 0.0), 0.0, _TR_BOX, (16.0, 3.0)), {}


def _b_occl_intervals(pool, rng):
    return ((0.0, 0.0), 0.0, _TR_BOX, (16.0, 3.0), 30.0), {}


def _b_occl_speed(pool, rng):
    import numpy as np
    return (np.array([5.0, 10.0, 20.0]),), {"reaction": 0.75, "brake": 6.0}


def _b_pass_gap(pool, rng):
    return _TR_PASS, {"lane_change_time": 1.5}


def _b_pass_decision(pool, rng):
    return (60.0,) + _TR_PASS, {"lane_change_time": 1.5}


def _b_bus_rate(pool, rng):
    import numpy as np
    return (np.linspace(0.0, 100.0, 11),), dict(_TR_BUS)


def _b_poisson_events(pool, rng):
    import drivetraffic as TR
    return ((lambda x: TR.bus_stop_rate(x, **_TR_BUS)), 100.0), {"rate_max": 0.06, "seed": 2}


def _b_poisson_events_xt(pool, rng):
    import numpy as np
    return ((lambda x, t: 0.01 + 0.0 * np.asarray(x) * np.asarray(t)), 50.0, 20.0), {"rate_max": 0.02, "seed": 2}


def _b_importance_risk(pool, rng):
    import numpy as np
    low = lambda x: 0.001 + 0.0 * np.asarray(x)            # noqa: E731
    high = lambda x: 0.01 + 0.0 * np.asarray(x)            # noqa: E731
    hit = lambda ev, r: float(np.any((ev >= 40.0) & (ev <= 50.0)))   # noqa: E731
    return (hit, low, high, 200, 4), {"x_max": 100.0, "boosted_rate_max": 0.02}


_DD_PLAN = dict(crossing_length=15.0, ped_green=12.0, walk_speed=1.0, ped_red_to_amber=2.0, amber=3.0, all_red=2.0,
                cross_green=20.0)


def _dd_traj():
    import numpy as np
    t = np.arange(0.0, 20.0, 0.1)
    v = np.maximum(0.0, 10.0 - 1.0 * t)
    x = 80.0 + np.concatenate([[0.0], np.cumsum(0.5 * (v[1:] + v[:-1]) * 0.1)])
    y = np.maximum(0.3, 1.5 - 0.1 * np.arange(len(t)))
    return {"t": t, "x": x, "y": y, "v": v}


def _b_mirror_matrix(pool, rng):
    return ([0.3, -1.0, 0.5, 2.0],), {}


def _b_mirror_vcam(pool, rng):
    import numpy as np
    P = np.eye(4)
    P[2, 3] = 5.0
    return (P, [0.0, 0.0, 1.0, 0.0]), {}


def _b_mirror_aim(pool, rng):
    return ((0.0, 0.4), (1.0, 1.0), (-1.0, 0.1)), {}


def _b_convex_fov(pool, rng):
    return (1.4, 0.18, 0.6), {}


def _b_mirror_blind(pool, rng):
    import drivedecide as DD
    n0 = DD.mirror_aim_normal((0.4, 0.4), (0.9, 1.05), (-1.0, 0.1))
    return ((0.4, 0.4), (0.9, 1.05), n0, 0.18), {"mirror_radius": 1.4}


def _b_check_seq(pool, rng):
    return ([{"t": 1.0, "kind": "signal_on"}, {"t": 0.0, "kind": "mirror"}, {"t": 4.0, "kind": "start"},
             {"t": 7.0, "kind": "end"}, {"t": 7.5, "kind": "signal_off"}],), {}


def _b_signal_plan(pool, rng):
    return (), dict(_DD_PLAN)


def _b_signal_state(pool, rng):
    import drivedecide as DD
    import numpy as np
    return (DD.signal_phase_plan(**_DD_PLAN), "ped_A", np.linspace(0.0, 60.0, 61)), {}


def _b_predict_amber(pool, rng):
    return ([(0.0, "green"), (11.5, "green"), (12.0, "flash"), (13.0, "flash")],), {"crossing_length": 15.0}


def _b_dilemma(pool, rng):
    return (13.9,), {"reaction": 1.0, "decel": 3.0, "amber": 3.0, "intersection_width": 20.0,
                     "car_length": 4.5}


def _b_flash_freq(pool, rng):
    import numpy as np
    t = np.arange(300) / 30.0
    return ((np.sin(2 * np.pi * 2.5 * t) > 0).astype(float), 30.0), {}


def _b_aliased(pool, rng):
    return (2.5, 3.75), {}


def _b_siren(pool, rng):
    return (0.5, 8000.0), {}


def _b_doppler_shift(pool, rng):
    return (960.0, 15.0), {}


def _b_doppler_track(pool, rng):
    import drivedecide as DD
    s = DD.siren_signal(2.0, 16000.0, source_start=(-30.0, 8.0), source_velocity=(15.0, 0.0))
    return (s["signals"][0], 16000.0), {}


def _b_tdoa(pool, rng):
    import drivedecide as DD
    s = DD.siren_signal(0.3, 48000.0, source_start=(60.0, 40.0), source_velocity=(0.0, 0.0),
                        mics=((0.0, 0.075), (0.0, -0.075)))
    return (s["signals"][0], s["signals"][1], 48000.0, 0.15), {}


def _b_yield_check(pool, rng):
    return (_dd_traj(),), {"t_approach": 0.0, "t_passed": 15.0, "intersections": [(140.0, 155.0)]}


def _b_bus_yield(pool, rng):
    return (_dd_traj(),), {"t_signal": 0.0, "bus_rear_x": 140.0}


_DL_CAR = {"mass": 1500.0, "l_f": 1.2, "l_r": 1.5, "c_f": 80000.0, "c_r": 90000.0, "inertia": 2500.0}


def _dl_arc_path():
    import numpy as np
    th = np.linspace(0.0, 1.2, 400)
    return np.stack([50.0 * np.sin(th), 50.0 * (1.0 - np.cos(th))], 1)


def _dl_turn():
    import math
    import drivelateral as DL
    import numpy as np
    ds, y_app, Rf, cx = 0.05, 2.2, 6.5, 26.0
    cy = y_app + Rf
    xs = np.arange(-40.0, cx, ds)
    pre = np.stack([xs, np.full_like(xs, y_app)], 1)
    n = int(round(Rf * math.pi / 2 / ds))
    ph = np.linspace(0, math.pi / 2, n + 1)[1:]
    arc = np.stack([cx + Rf * np.sin(ph), cy - Rf * np.cos(ph)], 1)
    ys = np.arange(ds, 15.0, ds)
    post = np.stack([np.full_like(ys, arc[-1, 0]), arc[-1, 1] + ys], 1)
    F = np.vstack([pre, arc, post])
    speed = np.where(F[:, 0] < cx - 25.0, 8.0, 2.5)
    return {"t": np.arange(len(F)), "front": F, "rear": DL.rear_axle_path(F, 2.7)["rear"], "speed": speed,
            "width": 1.8, "track": 1.55, "front_overhang": 0.9, "rear_overhang": 0.9}


def _b_friction_usage(pool, rng):
    import numpy as np
    return (np.array([0.0, 2.0, -4.0]), np.array([3.0, 0.0, 5.0])), {"mu": 0.8}


def _b_curve_speed(pool, rng):
    import numpy as np
    return (np.array([30.0, 100.0, 300.0]),), {"side_friction": 0.15, "superelevation": 0.06}


def _b_design_radius(pool, rng):
    import numpy as np
    return (np.array([40.0, 60.0, 80.0]),), {"side_friction": 0.13, "superelevation": 0.06}


def _b_understeer(pool, rng):
    return (dict(_DL_CAR),), {}


def _b_steady_corner(pool, rng):
    return (15.0, 100.0, dict(_DL_CAR)), {}


def _b_bicycle_step(pool, rng):
    import numpy as np
    return (np.zeros(5), 0.02, 15.0, dict(_DL_CAR), 0.01), {}


def _b_ackermann(pool, rng):
    import numpy as np
    return (np.array([6.0, 12.0]), 2.7, 1.55), {}


def _b_offtracking(pool, rng):
    import numpy as np
    return (6.0, 2.7, np.linspace(0.0, 9.4, 20)), {"track": 1.55}


def _b_rear_axle(pool, rng):
    return (_dl_arc_path(), 2.7), {}


def _b_fresnel(pool, rng):
    import numpy as np
    return (np.linspace(0.0, 3.0, 31),), {}


def _b_clothoid_pts(pool, rng):
    import numpy as np
    return (50.0, np.linspace(0.0, 50.0, 51)), {"kappa1": 1.0 / 100.0}


def _b_clothoid_design(pool, rng):
    return (100.0, 40.0), {"speed": 16.7}


def _b_pure_pursuit(pool, rng):
    return ((0.0, 0.5, 0.0), _dl_arc_path(), 8.0), {}


def _b_pp_offset(pool, rng):
    return (50.0, 8.0, 2.7), {}


def _b_stanley(pool, rng):
    return ((0.0, 0.5, 0.0), _dl_arc_path()), {"gain": 1.0, "speed": 10.0, "softening": 1.0}


def _b_stanley_decay(pool, rng):
    import numpy as np
    return (0.5, np.linspace(0.0, 5.0, 51)), {"gain": 1.0, "speed": 10.0}


def _b_speed_plan(pool, rng):
    import numpy as np
    s = np.linspace(0.0, 300.0, 301)
    k = np.where((s > 120) & (s < 180), 1.0 / 40.0, 0.0)
    return (s, k), {"v_max": 16.7, "a_lat_max": 2.0, "a_accel": 1.0, "a_decel": 2.0}


def _b_lateral_offset(pool, rng):
    import numpy as np
    return (np.array([[10.0, 1.5], [20.0, 4.5]]), _dl_arc_path()), {}


def _b_tlc(pool, rng):
    return (0.2, 0.01, 0.0, 15.0), {"line_offset": 1.75}


def _b_turn_check(pool, rng):
    return (_dl_turn(),), {"kind": "left", "x_entry": 24.0, "edge_y": 3.5, "center_y": 0.0, "corner_center": (24.0, 9.5),
                           "corner_radius": 6.0, "clearance": 0.5}


def _b_overtake_req(pool, rng):
    return (60 / 3.6, 40 / 3.6), {"lead_length": 4.5, "ego_length": 4.7, "gap_back": 12.0, "gap_front": 15.0,
                                  "accel": 1.0, "v_max": 80 / 3.6, "lane_change_time": 2.0,
                                  "v_oncoming": 60 / 3.6, "pet_min": 2.0}


def _b_overtake_return(pool, rng):
    return (), {"lane_offset": 3.5, "lead_width": 1.7}


def _b_no_pass_zones(pool, rng):
    return ([{"kind": "crosswalk", "start": 300.0, "end": 304.0}, {"kind": "tunnel", "start": 600.0, "end": 900.0}],), {}


def _b_overtake_permitted(pool, rng):
    import drivepass
    zr = drivepass.no_overtaking_zones([{"kind": "crosswalk", "start": 300.0, "end": 304.0}])
    return (), {"maneuver_start": 0.0, "maneuver_end": 150.0, "zones_result": zr, "dist_oncoming": 500.0}


def _b_overtaken_conduct(pool, rng):
    import numpy as np
    t = np.linspace(0.0, 12.0, 121)
    return ({"t": t, "v": np.full_like(t, 11.0)},), {"t_caught": 2.0, "t_passed": 9.0}


def _b_lc_follower(pool, rng):
    return (20.0, 25.0, 15.0), {"reaction": 1.0}


def _b_lc_permitted(pool, rng):
    return (), {"follower": {"gap": 60.0, "v_follow": 22.0, "v_ego": 20.0, "reaction": 1.0}, "boundary": "white"}


def _b_ra_entry(pool, rng):
    return (0.0, 15.0, [{"theta": 3.0, "speed": 4.0}, {"theta": 1.0, "speed": 5.0}]), {"t_clear": 4.0,
                                                                                        "entry_speed": 2.0}


def _b_ra_signal_point(pool, rng):
    import math
    return ([0.0, math.pi / 2, math.pi, 3 * math.pi / 2], 0, 3), {}


def _b_ra_signal_check(pool, rng):
    import math
    import numpy as np
    import drivepass
    arms = [0.0, math.pi / 2, math.pi, 3 * math.pi / 2]
    sp = drivepass.roundabout_signal_point(arms, 0, 3)
    prog = np.linspace(0.0, sp["exit_angle"] + 0.2, 601)
    on = (prog >= sp["signal_angle"]) & (prog <= sp["exit_angle"])
    return (prog, on), {"arm_angles": arms, "entry": 0, "exit": 3}


def _b_crest_sight(pool, rng):
    return (), {"grade_in": 0.04, "grade_out": -0.04, "length": 120.0}


def _b_crest_speed(pool, rng):
    return (80.0,), {"reaction": 0.75, "brake": 6.0}


def _b_hill_yield(pool, rng):
    return ("down",), {"ego_refuge_distance": 10.0, "other_refuge_distance": 80.0}


def _b_cm_image(pool, rng):
    import numpy as np
    return (np.array([10.0, 30.0, 60.0]), 3.0), {"eye_distance": 8.0, "object_size": 1.7}


def _b_cm_misjudge(pool, rng):
    import numpy as np
    return (np.array([10.0, 30.0, 60.0]), np.array([8.0, 10.0, 12.0]), 3.0), {"eye_distance": 8.0}


def _b_mirror_side(pool, rng):
    import numpy as np
    import drivedecide
    E, M = np.array([0.0, -4.0]), np.array([-1.0, 5.0])
    n = drivedecide.mirror_aim_normal(E, M, np.array([1.0, -0.2]))
    pts = np.array([[x, 2.0] for x in np.linspace(-20.0, 30.0, 11)])
    pts = pts[(pts - M) @ n > 0.5]
    return (E, M, n, pts), {"heading": (0.0, 1.0), "velocities": np.tile([[-8.0, 0.0]], (len(pts), 1))}


def _b_mirror_cover(pool, rng):
    return ((9.0, 0.0), (0.0, 0.0), (1.0, 0.0), 0.8), {"mirror_radius": 3.0, "road_point": (20.0, -30.0),
                                                        "road_direction": (0.0, 1.0)}


def _dc_lin(x0, v):
    import numpy as np
    t = np.linspace(0.0, 30.0, 301)
    return {"t": t, "x": x0 + v * t, "v": np.full_like(t, v)}


def _b_crossing_timing(pool, rng):
    return (0.0, 15.0, 35.0), {}


def _b_gate_state(pool, rng):
    import numpy as np
    return (np.linspace(0.0, 60.0, 601),), {"t_warning": 5.0, "t_lower_start": 12.0, "lower_duration": 8.0,
                                            "t_clear": 45.0, "raise_duration": 6.0}


def _b_lamp_signal(pool, rng):
    import numpy as np
    return (np.arange(0.0, 20.0, 0.1),), {"t_on": 0.0, "t_off": 15.0, "exposure": 0.05}


def _b_lamp_phase(pool, rng):
    import numpy as np
    t = np.arange(250) / 25.0
    return (np.sin(2 * np.pi * 0.9 * t), np.sin(2 * np.pi * 0.9 * t + np.pi), 25.0), {}


def _b_clear_time(pool, rng):
    return (3.5, 10.0, 4.5), {"accel": 1.5, "v_max": 5.56}


def _b_exit_room(pool, rng):
    import numpy as np
    return (np.array([14.0, 20.0]), 13.0, 4.5), {}


def _b_stop_check(pool, rng):
    return (_dc_lin(-40.0, 3.0),), {"stop_line": 0.0, "crossing_start": 2.0, "crossing_end": 12.0, "car_length": 4.5}


def _b_track_sight(pool, rng):
    return (22.2, 7.0), {}


def _b_sight_triangle(pool, rng):
    return (-1.13, 5.55, 4.5, 4.0), {}


def _b_priority(pool, rng):
    return ({"width": 4.0}, {"width": 7.0}), {}


def _b_conflict_zone(pool, rng):
    return (10.0, 6.0, 4.5), {"v0": 0.0, "accel": 1.5, "v_max": 8.3}


def _b_obstruction(pool, rng):
    return (40.0, 11.0, 5.0), {}


def _b_cw_overtake(pool, rng):
    o = dict(_dc_lin(80.0, 8.0), kind="car")
    return (_dc_lin(0.0, 14.0), [o]), {"crosswalk_start": 200.0, "crosswalk_end": 204.0}


def _b_cw_stopped(pool, rng):
    return (_dc_lin(-80.0, 5.0), [{"x": -1.0, "t0": 0.0, "t1": 100.0}]), {"crosswalk_start": 0.0, "crosswalk_end": 4.0}


def _b_no_stop_zones(pool, rng):
    return ([{"kind": "crosswalk", "start": 54.0, "end": 58.0}, {"kind": "bus_stop", "at": 110.0}],), {}


def _b_legal_stops(pool, rng):
    import numpy as np
    return (np.array([[45.0, 73.0]]), 0.0, 200.0, 4.5), {}


def _b_parking_check(pool, rng):
    import drivecrossing as DC
    z = DC.no_stopping_zones([{"kind": "crosswalk", "start": 54.0, "end": 58.0}, {"kind": "bus_stop", "at": 110.0}])
    return (40.0, 44.5, z), {}


def _env_world():
    import driveworld as DW
    import numpy as np
    w = DW._empty_world()
    Vg, Fg = DW._grid_plane(-10, 10, -10, 10, step=4.0)
    DW.world_add(w, Vg, Fg, 0, DW._ROAD_COLOR, name="ground")
    bx = np.array([[x, y, z] for z in (0.0, 2.0) for y in (-0.2, 0.2) for x in (-0.2, 0.2)]) + np.array([4.0, 0.0, 0.0])
    bf = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4],
                   [1, 5, 7], [1, 7, 3]])
    DW.world_add(w, bx, bf, 6, (0.8, 0.8, 0.8), name="pole")
    return w


def _env_cam():
    import driveworld as DW
    return DW.camera_pose((-4.0, 0.0, 1.35), (8.0, 0.0, 0.9)), DW.camera_intrinsics(60.0, 48, 32)


def _b_julian_day(pool, rng):
    return (2461120.25,), {}


def _b_sun_at(pool, rng):
    return (2461120.25, 35.6581, 139.7414), {}


def _b_sun_events(pool, rng):
    return (2026, 3, 20, 35.6581, 139.7414), {}


def _b_sun_vector(pool, rng):
    return (20.0, 135.0), {}


def _b_sun_illuminance(pool, rng):
    return (35.0,), {}


def _b_koschmieder(pool, rng):
    return (500.0, 4000.0, 0.02, [5.0, 50.0]), {}


def _b_mor_from_beta(pool, rng):
    return (0.02,), {}


def _b_beta_from_mor(pool, rng):
    return (150.0,), {}


def _b_road_row_distance(pool, rng):
    return ([210.0, 250.0, 300.0], 190.0, 554.0, 1.35), {}


def _b_fog_beta_from_profile(pool, rng):
    import numpy as np
    import driveenv as EV
    rows = np.arange(195, 400)
    d = EV.road_row_distance(rows, 190.0, 554.0, 1.35)
    return (rows, EV.koschmieder(1000.0, 5000.0, 0.03, d), 190.0, 554.0, 1.35), {"slant": False}


def _b_veiling_luminance(pool, rng):
    return (50000.0, [5.0, 20.0]), {}


def _b_veil_chroma_limit(pool, rng):
    return ((1.0, 0.12, 0.08), 10000.0), {}


def _b_sight_stop_speed(pool, rng):
    return (40.0, 0.75, 6.0), {}


def _b_env_params(pool, rng):
    return (), {"sun": (30.0, 180.0), "fog_mor": 200.0}


def _b_tone_map(pool, rng):
    import numpy as np
    return (np.full((8, 8, 3), 5000.0), 1e-4), {}


def _b_env_render(pool, rng):
    import driveenv as EV
    P, K = _env_cam()
    return (_env_world(), P, K, 48, 32, EV.env_params(sun=(30.0, 180.0))), {"shadow_res": 128}


def _gs_quad_world():
    import driveworld as DW
    w = DW._empty_world()
    V = np.array([[-0.1, -0.1, 0.0], [0.1, -0.1, 0.0], [0.1, 0.1, 0.0], [-0.1, 0.1, 0.0]])
    DW.world_add(w, V, np.array([[0, 1, 2], [0, 2, 3]]), 5, (0.8, 0.5, 0.2), name="quad")
    return w


def _gs_cam():
    import driveworld as DW
    return DW.camera_pose((0.0, -0.4, 0.3), (0.0, 0.0, 0.0)), DW.camera_intrinsics(40.0, 64, 48)


def _b_gs_from_world(pool, rng):
    return (_gs_quad_world(),), {"spacing": 0.01}


def _b_gs_update(pool, rng):
    import gsplatnp as GS
    w = _gs_quad_world()
    return (GS.gs_from_world(w, spacing=0.01), w), {}


def _b_gs_render(pool, rng):
    import gsplatnp as GS
    pose, K = _gs_cam()
    return (GS.gs_from_world(_gs_quad_world(), spacing=0.01), pose, K, 64, 48), {}


def _b_gs_render_fn(pool, rng):
    import gsplatnp as GS
    return (GS.gs_from_world(_gs_quad_world(), spacing=0.01),), {}


def _gs_box_world():
    """厚みのある箱(寸法の箱が立つ = unit_mm が効く。平たい四角では凸包が作れず寸法は出ない)。"""
    import driveworld as DW
    w = DW._empty_world()
    V = np.array([[x, y, z] for x in (-0.05, 0.05) for y in (-0.03, 0.03) for z in (0.0, 0.04)])
    F = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                  [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    DW.world_add(w, V, F, 5, (0.8, 0.5, 0.2), name="box")
    return w


def _b_gs_viewer_html(pool, rng):
    import gsplatnp as GS
    return (GS.gs_from_world(_gs_box_world(), spacing=0.01), None), {"lang": "en"}   # out_path=None: 書かずに html を返す


def _b_gs_catalog_html(pool, rng):
    import gsplatnp as GS
    g = GS.gs_from_world(_gs_box_world(), spacing=0.01)
    return ([{"gs": g, "name": "quad"}], None), {"lang": "en", "thumb_px": 32}


def _fuzz_file(name, data: bytes) -> str:
    """読み手の op 用の小さなファイルを一時ディレクトリに書く(builder は値でなくパスを渡す)。"""
    d = tempfile.mkdtemp(prefix="fuzz_io_")
    p = os.path.join(d, name)
    with open(p, "wb") as f:
        f.write(data)
    return p


def _cloud(rng, n=60):
    """値を持つ点群: 平らな群れ 2 つ、法線・色・番号・強度つき。"""
    p = np.vstack([rng.random((n // 2, 3)) * [1.0, 1.0, 0.05], rng.random((n - n // 2, 3)) * [0.2, 0.2, 1.0] + 3.0])
    nrm = rng.normal(size=(n, 3))
    return {"points": p, "normals": nrm / np.linalg.norm(nrm, axis=1)[:, None], "colors": rng.random((n, 3)),
            "attributes": {"label": np.repeat([1, 2], [n // 2, n - n // 2]), "intensity": rng.random(n)}}


def _gaussians(rng, n=60):
    """gs_read の形: 平たい・長いガウスと、大きい 1 個・遠い 1 個。"""
    q = rng.normal(size=(n, 4))
    size = np.sort(rng.uniform(0.01, 0.2, (n, 3)), axis=1)
    p = rng.random((n, 3))
    size[0], p[1] = 3.0, 30.0
    return {"xyz": p, "scale": size, "rot": q / np.linalg.norm(q, axis=1)[:, None], "rgb": rng.random((n, 3)),
            "opacity": rng.uniform(0.0, 1.0, n)}


def _b_gs_one(pool, rng):
    return (_gaussians(rng),), {}


def _b_gs_take(pool, rng):
    return (_gaussians(rng), rng.integers(0, 60, 9)), {}


def _b_gs_write(pool, rng):
    return (_gaussians(rng), os.path.join(tempfile.mkdtemp(prefix="fuzz_io_"), "g.ply")), {}


def _b_gs_select(pool, rng):
    return (_gaussians(rng), "opacity > 0.1 and length < 1"), {}


def _b_cloud_read(pool, rng):
    rows = np.column_stack([rng.random((12, 3)), rng.integers(0, 3, 12)])
    text = "VERSION 0.7\nFIELDS x y z label\nSIZE 4 4 4 4\nTYPE F F F I\nCOUNT 1 1 1 1\nWIDTH 12\nHEIGHT 1\nPOINTS 12\nDATA ascii\n"
    return (_fuzz_file("c.pcd", (text + "".join("%.6f %.6f %.6f %d\n" % tuple(r) for r in rows)).encode("ascii")),), {}


def _b_cloud_write(pool, rng):
    return (_cloud(rng), os.path.join(tempfile.mkdtemp(prefix="fuzz_io_"), "c.ply")), {}


def _b_cloud_in(pool, rng):
    return (_cloud(rng),), {"box": (0.0, 0.0, 0.0, 0.6, 0.6, 1.0)}


def _b_cloud_take(pool, rng):
    return (_cloud(rng), rng.integers(0, 60, 9)), {}


def _b_cloud_near(pool, rng):
    return (_cloud(rng), rng.random((5, 3))), {"distance": 0.4}


def _b_gs_read_file(pool, rng):
    names = ["x", "y", "z", "f_dc_0", "f_dc_1", "f_dc_2", "opacity", "scale_0", "scale_1", "scale_2",
             "rot_0", "rot_1", "rot_2", "rot_3"]
    n = 16
    data = np.column_stack([rng.normal(size=(n, 3)), rng.normal(size=(n, 3)), rng.normal(size=n),
                            np.log(rng.random((n, 3)) * 0.1 + 0.01), rng.normal(size=(n, 4))]).astype("<f4")
    head = "ply\nformat binary_little_endian 1.0\nelement vertex %d\n%send_header\n" % (
        n, "".join("property float %s\n" % k for k in names))
    return (_fuzz_file("g.ply", head.encode("ascii") + data.tobytes()),), {}


_FUZZ_BVH = """HIERARCHY
ROOT hip
{
  OFFSET 0 0 0
  CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation
  JOINT spine
  {
    OFFSET 0 1 0
    CHANNELS 3 Zrotation Xrotation Yrotation
    End Site
    {
      OFFSET 0 1 0
    }
  }
}
MOTION
Frames: 2
Frame Time: 0.033
0 0 0 0 0 0 0 0 0
1 0 0 30 10 5 20 0 0
"""


def _b_read_bvh(pool, rng):
    return (_fuzz_file("m.bvh", _FUZZ_BVH.encode("ascii")),), {}


def _fuzz_events(rng, n=200):
    return {"x": rng.integers(0, 16, n), "y": rng.integers(0, 12, n), "t": np.sort(rng.integers(0, 10000, n)),
            "p": rng.integers(0, 2, n)}


def _b_read_events(pool, rng):
    e = _fuzz_events(rng)
    rows = "".join("%d %d %d %d\n" % r for r in zip(e["x"], e["y"], e["t"], e["p"]))
    return (_fuzz_file("ev.txt", rows.encode("ascii")),), {}


def _fuzz_clip():
    """mujoco の要らない歩行クリップ(箱の歩行者の脚を開閉する 8 コマ)—— 台帳の再生 op はこれで回す。"""
    import driveterrain as DTR
    T = 8
    ms = [DTR.pedestrian_mesh(1.7, stride=0.4 * np.sin(2 * np.pi * k / T)) for k in range(T)]
    return {"V": np.stack([m["V"] for m in ms]), "F": ms[0]["F"], "color": ms[0]["color"], "label": 7,
            "dims": ms[0]["dims"], "advance": np.linspace(0, 1.2, T, endpoint=False), "cycle_length": 1.2}


def _b_humanoid_clip_mesh(pool, rng):
    return (_fuzz_clip(), 0.37), {}


def _b_world_pose_humanoid(pool, rng):
    import drivecourse as DC
    import driveterrain as DTR
    import driveworld as DW
    import drivehumanoid as DH
    clip = _fuzz_clip()
    w = DW.world_build(DC.course_road(30.0, 7.0), ground_step=4.0)
    i = DTR.add_mesh_object(w, DH.humanoid_clip_mesh(clip, 0.0), 5.0, 1.0, 0.0, name="humanoid")
    return (w, i, clip, 0.6, 5.5, 1.0, 0.0), {}


def _b_humanoid_impostors(pool, rng):
    return (_fuzz_clip(),), {"n_yaw": 4, "n_phase": 2, "res": 24}


def _b_world_camera_impostors(pool, rng):
    import drivecourse as DC
    import driveworld as DW
    import drivehumanoid as DH
    imp = DH.humanoid_impostors(_fuzz_clip(), n_yaw=4, n_phase=2, res=24)
    w = DW.world_build(DC.course_road(30.0, 7.0), ground_step=4.0)
    K = DW.camera_intrinsics(60.0, 96, 60)
    P = DW.camera_pose((1.0, 3.5, 1.35), (21.0, 3.5, 0.9))
    return (w, P, K, 96, 60, [{"imp": imp, "x": 9.0, "y": 3.0, "yaw": 1.0, "distance": 0.3}]), {}


def _fuzz_agv():
    """AGV の小さな問題: 棚 1 列の倉庫の格子に 3 台(出発と目的地は走れるマス)。CBS で解いた計画も返す。"""
    import agvfleet as AF
    g = AF.warehouse_grid(1, 2, 2, 1, 1)[0]
    S, G = [(0, 0), (0, 6), (2, 3)], [(2, 6), (2, 0), (0, 3)]
    return g, S, G, AF.mapf_cbs(g, S, G, max_nodes=2000)["paths"]


def _b_warehouse_grid(pool, rng):
    return (1, 2, 2, 1, 1), {}


def _b_grid_distances(pool, rng):
    g = _fuzz_agv()[0]
    return (g, (2, 6)), {}


def _b_mapf(pool, rng):
    g, S, G, _ = _fuzz_agv()
    return (g, S, G), {}


def _b_agv_paths(pool, rng):
    return (_fuzz_agv()[3],), {}


def _b_adg_execute(pool, rng):
    import agvfleet as AF
    return (AF.adg_build(_fuzz_agv()[3]),), {"delay_prob": 0.3, "seed": int(rng.integers(0, 100))}


def _b_naive_execute(pool, rng):
    return (_fuzz_agv()[3],), {"delay_prob": 0.3, "seed": int(rng.integers(0, 100))}


def _b_vda5050_order(pool, rng):
    return (_fuzz_agv()[3][0],), {"order_id": "fuzz"}


def _b_vda5050_check(pool, rng):
    import agvfleet as AF
    return (AF.vda5050_order(_fuzz_agv()[3][0]),), {}


_FUZZ_CARLA = {}


def _fuzz_carla_scene():
    """CARLA の規約の小さな場面記録(自前の世界 64×36、先行車 12 m)。描画は 1 回だけ。"""
    if "scene" not in _FUZZ_CARLA:
        import carlabridge as CB
        _FUZZ_CARLA["scene"] = CB.carla_scene_synthetic(12.0, width=64, height=36)
    return _FUZZ_CARLA["scene"]


def _b_carla_none(pool, rng):
    return (), {}


def _b_carla_scene(pool, rng):
    return (_fuzz_carla_scene(),), {}


def _b_carla_semantic(pool, rng):
    return (_fuzz_carla_scene()["semantic"],), {}


def _b_carla_label(pool, rng):
    return (_fuzz_carla_scene()["label"],), {}


def _b_carla_depth_raw(pool, rng):
    return (_fuzz_carla_scene()["depth_raw"],), {}


def _b_carla_depth(pool, rng):
    return (np.minimum(_fuzz_carla_scene()["depth"], 1000.0),), {}


def _b_carla_intrinsics(pool, rng):
    return (float(rng.uniform(40, 120)), 64, 36), {}


def _b_carla_K(pool, rng):
    return (_fuzz_carla_scene()["K"],), {}


def _b_carla_angles(pool, rng):
    return tuple(float(v) for v in rng.uniform(-60, 60, 3)), {}


def _b_carla_R(pool, rng):
    import carlabridge as CB
    return (CB.carla_rotation_matrix(*rng.uniform(-60, 60, 3)),), {}


def _b_carla_t6(pool, rng):
    return (np.concatenate([rng.uniform(-10, 10, 3), rng.uniform(-60, 60, 3)]),), {}


def _b_carla_T4(pool, rng):
    import carlabridge as CB
    return (CB.carla_pose_to_world(np.concatenate([rng.uniform(-10, 10, 3), rng.uniform(-60, 60, 3)])),), {}


def _b_carla_cam_pose(pool, rng):
    return (_fuzz_carla_scene()["pose"],), {}


def _b_carla_scene_load(pool, rng):
    import carlabridge as CB
    p = _fuzz_file("scene.npz", b"")
    CB.carla_scene_save(_fuzz_carla_scene(), p)
    return (p,), {}


def _b_carla_scene_save(pool, rng):
    return (_fuzz_carla_scene(), _fuzz_file("scene_out.npz", b"")), {}


def _b_carla_scene_synthetic(pool, rng):
    return (float(rng.uniform(6, 30)),), {"width": 64, "height": 36}


def _b_lead_from_depth(pool, rng):
    import carlabridge as CB
    sc = _fuzz_carla_scene()
    return (np.minimum(sc["depth"], 1000.0), sc["label"], CB.intrinsics_to_fullseye(sc["K"]), 1.6), {}


_FUZZ_TOWN = {}


def _fuzz_town():
    """小さな町(drivetown の "short")と、その通し走行。計算は 1 回だけ。"""
    if "layout" not in _FUZZ_TOWN:
        import drivetown as TN
        L = TN.town_layout("short")
        _FUZZ_TOWN["layout"] = L
        _FUZZ_TOWN["run"] = TN.town_run(L, dt=0.1)
    return _FUZZ_TOWN


def _b_town_chain(pool, rng):
    import drivecourse as DC
    return ([DC.course_road(10.0), DC.course_intersection(), DC.course_road(10.0)],), {"overlap": float(rng.uniform(0.02, 0.1))}


def _b_town_layout(pool, rng):
    return ("short",), {}


def _b_town_layout_arg(pool, rng):
    return (_fuzz_town()["layout"],), {}


def _b_town_run(pool, rng):
    return (_fuzz_town()["layout"],), {"dt": 0.1, "v_max": float(rng.uniform(5.0, 9.0))}


def _b_town_checks(pool, rng):
    t = _fuzz_town()
    return (t["run"], t["layout"]), {}


def _b_kyosoku_summary(pool, rng):
    return (), {}


def _b_town_rules(pool, rng):
    return (str(rng.choice(["JP", "US", "DE"])),), {}


def _b_town_crossing_state(pool, rng):
    import drivetown as TN
    t = _fuzz_town()
    if "world" not in t:
        t["world"] = TN.town_world(t["layout"])
    if "run_train" not in t:
        t["run_train"] = TN.town_run(t["layout"], dt=0.1, train=20.0)
    return (t["world"], float(rng.uniform(0.0, 80.0)), t["run_train"]["train"]), {}


_FUZZ_JAPAN = {}


def _fuzz_japan():
    """合成の 3 × 3 格子の町(drivejapan.osm_synthetic)と、その世界・経路。計算は 1 回だけ。"""
    if "graph" not in _FUZZ_JAPAN:
        import drivejapan as DJ
        import driveplateau as PL
        xml = DJ.osm_synthetic("grid", n=3, pitch=80.0)
        osm = DJ.osm_parse(xml)
        g = DJ.osm_road_graph(osm)
        xy = {i: n["xy"] for i, n in g["nodes"].items()}
        src = min(xy, key=lambda k: (xy[k][0] + 80) ** 2 + xy[k][1] ** 2)
        dst = min(xy, key=lambda k: (xy[k][0] - 80) ** 2 + xy[k][1] ** 2)
        cg = PL.plateau_parse(PL.citygml_synthetic(n=3, origin=osm["origin"], spacing=30.0, size=10.0), origin=osm["origin"])
        _FUZZ_JAPAN.update({"xml": xml, "osm": osm, "graph": g, "mask": DJ.osm_road_mask(g, step=1.0), "src": src, "dst": dst,
                            "route": DJ.osm_route(g, src, dst), "citygml": cg, "square": [[0.0, 0.0], [10.0, 0.0], [10.0, 8.0], [0.0, 8.0]]})
    return _FUZZ_JAPAN


def _b_osm_synthetic(pool, rng):
    return (str(rng.choice(["grid", "line"])),), {"n": int(rng.integers(2, 4))}


def _b_osm_parse(pool, rng):
    return (_fuzz_japan()["xml"],), {}


def _b_osm_graph_arg(pool, rng):
    return (_fuzz_japan()["osm"],), {}


def _b_japan_graph_arg(pool, rng):
    return (_fuzz_japan()["graph"],), {}


def _b_osm_road_mask(pool, rng):
    return (_fuzz_japan()["graph"],), {"step": float(rng.choice([0.5, 1.0]))}


def _b_osm_road_loops(pool, rng):
    return (_fuzz_japan()["mask"],), {}


def _b_osm_route(pool, rng):
    t = _fuzz_japan()
    return (t["graph"], t["src"], t["dst"]), {"side": str(rng.choice(["left", "right"]))}


def _b_japan_world(pool, rng):
    t = _fuzz_japan()
    return (t["graph"],), {"step": 1.0, "props": bool(rng.integers(0, 2)), "buildings": t["citygml"]["buildings"] if rng.integers(0, 2) else None}


def _b_latlon_to_local(pool, rng):
    return (35.67 + float(rng.uniform(-0.01, 0.01)), 139.76 + float(rng.uniform(-0.01, 0.01)), (35.67, 139.76)), {}


def _b_jp_mesh(pool, rng):
    return (), {}


def _b_citygml_synthetic(pool, rng):
    return (int(rng.integers(1, 4)),), {}


def _b_plateau_parse(pool, rng):
    import driveplateau as PL
    return (PL.citygml_synthetic(n=2),), {}


def _b_buildings_in_box(pool, rng):
    return (_fuzz_japan()["citygml"], -100.0, 100.0, -100.0, 100.0), {}


def _b_building_prisms(pool, rng):
    return (_fuzz_japan()["citygml"]["buildings"],), {}


def _b_prism_mesh(pool, rng):
    return (_fuzz_japan()["square"], float(rng.uniform(3.0, 30.0))), {}


def _b_polygon_arg(pool, rng):
    return (_fuzz_japan()["square"],), {}


def _b_plateau_lod2_mesh(pool, rng):
    """LOD2 の最小 CityGML(切妻屋根の本体 + 穴あき屋根の部位)。"""
    import driveplateau as PL
    return (PL._citygml_lod2_example(with_hole=bool(rng.integers(0, 2))),), {}


_FUZZ_CR = {}


def _fuzz_cr():
    """CommonRoad の合成 T 字路(drivecommonroad.cr_synthetic)と、その走行。計算は 1 回だけ。"""
    if "scene" not in _FUZZ_CR:
        import drivecommonroad as CR
        xml = CR.cr_synthetic("tjunction")
        scene = CR.cr_read(xml)
        run = CR.cr_drive(scene)
        _FUZZ_CR.update({"xml": xml, "scene": scene, "run": run, "lanelets": sorted(scene["lanelets"])})
    return _FUZZ_CR


def _b_cr_synthetic(pool, rng):
    import drivecommonroad as CR
    return (str(rng.choice(CR.SYNTHETIC_KINDS)),), {}


def _b_cr_read(pool, rng):
    return (_fuzz_cr()["xml"],), {}


def _b_cr_scene_arg(pool, rng):
    return (_fuzz_cr()["scene"],), {}


def _b_cr_route(pool, rng):
    t = _fuzz_cr()
    return (t["scene"], t["lanelets"][0]), {"goal": t["scene"]["planning_problems"][0]["goal"][0]}


def _b_ks_step(pool, rng):
    return ([0.0, 0.0, float(rng.uniform(-0.3, 0.3)), float(rng.uniform(0.0, 10.0)), 0.0], [0.0, float(rng.uniform(-1.0, 1.0))], 0.1), {}


def _b_cr_drive(pool, rng):
    return (_fuzz_cr()["scene"],), {"v_cruise": float(rng.uniform(4.0, 10.0))}


def _b_cr_feasible(pool, rng):
    return (_fuzz_cr()["run"],), {}


def _b_cr_scene_run(pool, rng):
    t = _fuzz_cr()
    return (t["scene"], t["run"]), {}


def _b_cr_solution_xml(pool, rng):
    """``date`` を固定して渡す。省略すると op は「今」を XML に書くので、
    2 回の呼び出しが秒の境目をまたぐと出力が変わり、決定性の探針が時々落ちる。"""
    from datetime import datetime
    t = _fuzz_cr()
    return (t["scene"], t["run"]), {"date": datetime(2026, 1, 1, 0, 0, 0)}


def _b_cr_checker_result(pool, rng):
    import json
    import os
    import tempfile
    import drivecommonroad as CR
    d = {k: (True if k in ("valid", "goal_reached", "feasible") else False) for k in CR.CHECKER_KEYS}
    d.update({"scenario": "ZAM_SyntheticTjunction-1_1_T-1", "solution": "fuzz.xml", "checker_version": "fuzz"})
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f)
    return (path,), {}


_FUZZ_TID = {}


def _fuzz_tid():
    """TID2013 の配布物と同じ形の小さな偽物(25 × 24 × 5 の 8×8 BMP と mos_with_names.txt)を一時フォルダに 1 回だけ作る。"""
    if "root" not in _FUZZ_TID:
        import tempfile
        from pathlib import Path
        import numpy as _np
        from PIL import Image
        rt = Path(tempfile.mkdtemp(prefix="fuzz_tid2013_"))
        (rt / "reference_images").mkdir()
        (rt / "distorted_images").mkdir()
        (rt / "metrics_values").mkdir()
        rng = _np.random.default_rng(0)
        names, mos = [], []
        for r in range(1, 26):
            Image.fromarray(rng.integers(0, 256, (8, 8, 3), dtype=_np.uint8)).save(rt / "reference_images" / ("I%02d.BMP" % r))
            for t in range(1, 25):
                for lv in range(1, 6):
                    nm = "i%02d_%02d_%d.bmp" % (r, t, lv)
                    Image.fromarray(rng.integers(0, 256, (8, 8, 3), dtype=_np.uint8)).save(rt / "distorted_images" / nm)
                    names.append(nm)
                    mos.append(float(rng.uniform(0.5, 7.5)))
        with open(rt / "mos_with_names.txt", "w", encoding="ascii") as f:
            for m, nm in zip(mos, names):
                f.write("%.5f %s\n" % (m, nm))
        with open(rt / "metrics_values" / "PSNR.txt", "w", encoding="ascii") as f:
            for _ in names:
                f.write("%.4f\n" % float(rng.uniform(20.0, 40.0)))
        import iqatid as IQ
        _FUZZ_TID.update({"root": rt, "index": IQ.tid2013_index(rt), "mos": _np.asarray(mos), "values": _np.asarray([rng.uniform(20, 40) for _ in names])})
    return _FUZZ_TID


_FUZZ_IQA = {}


def _fuzz_iqa():
    """知覚指標用の構造のある 96×128 の組(0–255、勾配 + 円 + 縞 + 雑音の歪み)を 1 回だけ作る(iqafsim)。乱数だけの絵は対称性の破れを隠す。"""
    if "g" not in _FUZZ_IQA:
        rng = np.random.default_rng(0)
        yy, xx = np.mgrid[0:96, 0:128].astype(np.float64)
        g = 60.0 + 100.0 * xx / 128 + 80.0 * (((yy - 48) ** 2 + (xx - 64) ** 2) < 24 ** 2) + 30.0 * np.sin(2 * np.pi * yy / 12.0) * (xx > 90)
        g = np.clip(g + rng.normal(0, 1.5, g.shape), 0, 255)
        d = np.clip(g + rng.normal(0, 8.0, g.shape), 0, 255)
        rgb = np.stack([np.clip(g * 1.1, 0, 255), g, np.clip(g * 0.8 + 20, 0, 255)], axis=-1)
        rgbd = np.stack([np.clip(d * 1.1, 0, 255), d, np.clip(d * 0.8 + 20, 0, 255)], axis=-1)
        _FUZZ_IQA.update({"g": g, "d": d, "rgb": rgb, "rgbd": rgbd})
    return _FUZZ_IQA


def _b_iqa_gray_pair(pool, rng):
    f = _fuzz_iqa()
    d = np.clip(f["g"] + rng.normal(0, float(rng.uniform(1.0, 30.0)), f["g"].shape), 0, 255)
    return (f["g"], d), {}


def _b_iqa_rgb_pair(pool, rng):
    f = _fuzz_iqa()
    return (f["rgb"], f["rgbd"] if rng.uniform() < 0.5 else f["rgb"]), {}


def _b_iqa_gray(pool, rng):
    return (_fuzz_iqa()["g"] * float(rng.uniform(0.5, 2.0)),), {}


def _b_luma_limited_u8(pool, rng):
    return (rng.integers(0, 256, (16, 20, 3), dtype=np.uint8),), {}


def _b_rank_pair(pool, rng):
    n = int(rng.integers(5, 40))
    return (rng.random(n), rng.random(n)), {}


def _b_rank_data(pool, rng):
    return (rng.random(int(rng.integers(3, 30))),), {}


def _b_noargs(pool, rng):
    return (), {}


def _b_tid_root(pool, rng):
    return (_fuzz_tid()["root"],), {}


def _b_tid_metric_values(pool, rng):
    return (_fuzz_tid()["root"], "psnr"), {}


def _b_tid_evaluate(pool, rng):
    import imgmetrics
    return (_fuzz_tid()["root"], imgmetrics.psnr), {"subset": int(rng.integers(3, 12))}


def _b_tid_compare(pool, rng):
    t = _fuzz_tid()
    return (t["values"], t["values"] + rng.normal(0, 1e-3, len(t["values"])), t["mos"]), {}


def _b_tid_by_distortion(pool, rng):
    t = _fuzz_tid()
    return (t["values"], t["index"]), {}


_FUZZ_PEG = {}


def _fuzz_peg():
    """ペグ挿入の寸法と、真値つきの合成 RGB-D(pegsim.peg_synthetic_rgbd、解析的レイキャスト、mujoco 不要)を 1 回だけ作る。"""
    if "syn" not in _FUZZ_PEG:
        import pegsim as PS
        kp = PS.peg_params()
        syn = PS.peg_synthetic_rgbd(kp, (0.002, 0.001, 0.010), (0.0349, 0.0, 0.9994), width=240, height=180, supersample=2)
        _FUZZ_PEG.update({"kp": kp, "syn": syn})
    return _FUZZ_PEG


def _b_peg_kp(pool, rng):
    return (_fuzz_peg()["kp"],), {}


def _b_peg_theta(pool, rng):
    return (_fuzz_peg()["kp"], float(rng.uniform(0.01, 0.12))), {"model": str(rng.choice(["exact", "small_angle", "rectangle"]))}


def _b_peg_wedge(pool, rng):
    return (_fuzz_peg()["kp"], float(rng.uniform(0.0, 0.25))), {}


def _b_peg_jam(pool, rng):
    return (_fuzz_peg()["kp"], float(rng.uniform(0.0, 0.015))), {"fx_over_fz": float(rng.uniform(-4, 4)), "m_over_rfz": float(rng.uniform(-6, 6))}


def _b_peg_eps(pool, rng):
    return (_fuzz_peg()["kp"], float(rng.uniform(-3e-3, 3e-3))), {}


def _b_peg_predict(pool, rng):
    th = float(rng.uniform(0.0, 0.06))
    tip = (float(rng.uniform(-3e-4, 3e-4)), float(rng.uniform(-3e-4, 3e-4)), -float(rng.uniform(0.0, 0.015)))
    return (_fuzz_peg()["kp"], tip, (np.sin(th), 0.0, np.cos(th))), {}


def _b_peg_circle(pool, rng):
    ph = np.linspace(0.0, float(rng.uniform(0.6, 2 * np.pi)), 40)
    pts = np.column_stack([50.0 + 30.0 * np.sin(ph), 60.0 + 30.0 * np.cos(ph)]) + rng.normal(0, 0.05, (40, 2))
    return (pts, 30.0), {}


def _b_peg_cyl(pool, rng):
    a = np.array([float(rng.uniform(-0.1, 0.1)), 0.0, 1.0])
    a /= np.linalg.norm(a)
    e1 = np.cross(a, [0, 1.0, 0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(a, e1)
    t = np.linspace(0, 0.03, 10)
    ph = np.linspace(-np.pi / 2, np.pi / 2, 12)
    T, PH = np.meshgrid(t, ph, indexing="ij")
    c = np.array([0.002, -0.001, 0.09])
    P = c + T.ravel()[:, None] * a + 5e-3 * (np.cos(PH).ravel()[:, None] * e1 + np.sin(PH).ravel()[:, None] * e2)
    return (P, 5e-3, c + rng.normal(0, 1e-4, 3), a + np.array([0.01, 0.0, 0.0])), {}


def _b_peg_edge(pool, rng):
    H, W, ss = 60, 70, 4
    cy, cx, r = 30.0 + float(rng.uniform(-0.5, 0.5)), 35.0 + float(rng.uniform(-0.5, 0.5)), 18.0
    yy, xx = np.mgrid[0:H * ss, 0:W * ss]
    cov = ((((yy + 0.5) / ss - 0.5 - cy) ** 2 + ((xx + 0.5) / ss - 0.5 - cx) ** 2) <= r * r).reshape(H, ss, W, ss).mean(axis=(1, 3))
    gray = 200.0 * (1 - cov) + 20.0 * cov
    yi, xi = np.mgrid[0:H, 0:W]
    d = np.hypot(yi - cy, xi - cx)
    return (gray, d > r, d <= r), {}


def _b_peg_rgbd(pool, rng):
    s = _fuzz_peg()["syn"]
    return (s["rgb"], s["depth"], s["K"]), {}


def _b_peg_offset(pool, rng):
    s = _fuzz_peg()["syn"]
    return (s["rgb"], s["depth"], s["K"], s["R_cam_to_world"]), {}


def _b_peg_overlay(pool, rng):
    s = _fuzz_peg()["syn"]
    uv = np.vstack([s["uv_tip"], s["uv_hole"]])
    return (s["rgb"], uv, uv + rng.normal(0, 0.3, uv.shape)), {}


def _b_peg_cam(pool, rng):
    q, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    if np.linalg.det(q) < 0:
        q[:, 0] = -q[:, 0]
    return (q, rng.normal(size=3) * 0.1), {}


def _b_peg_syn(pool, rng):
    return (_fuzz_peg()["kp"],), {"tip_xyz": (float(rng.uniform(-2e-3, 2e-3)), 0.0, 0.01), "width": 64, "height": 48, "supersample": 1}


def _b_peg_grid(pool, rng):
    rows = [{"eps_mm": e, "tilt_deg": t, "correct": c, "success": bool(c or e <= 1.0)}
            for c in (False, True) for e in (0.0, 1.0, 2.0) for t in (0.0, 2.0)]
    return (rows,), {}


def _b_peg_mjcf(pool, rng):
    return (_fuzz_peg()["kp"],), {"lg": None if rng.uniform() < 0.5 else float(rng.uniform(0.0, 0.04)), "offsamples": int(rng.choice([0, 4]))}


_FUZZ_TAC = {}


def _fuzz_tac():
    """視触覚の小さな場面(球 R = 3 mm・F = 0.08 N・64 px・視野 12 mm)を 1 回だけ作る(tacsim、numpy だけ)。"""
    if "gh" not in _FUZZ_TAC:
        import tacsim as TS
        Es = TS.combined_modulus(0.2e6, 0.48)
        hz = TS.hertz_sphere(0.08, 3.0e-3, Es)
        gh = TS.membrane_indent_sphere(hz, 64, 12.0e-3)
        L = TS.membrane_lights(55.0)
        rgb = TS.membrane_render_rgb(gh["normals"], L, ambient=0.03)
        rec = TS.membrane_recover(rgb, L, gh["pitch"], ambient=0.03)
        _FUZZ_TAC.update({"Es": Es, "hz": hz, "gh": gh, "L": L, "rgb": rgb, "rec": rec})
    return _FUZZ_TAC


def _b_tac_modulus(pool, rng):
    return (float(rng.uniform(1e5, 1e7)), float(rng.uniform(0.0, 0.49))), {}


def _b_tac_sphere(pool, rng):
    return (float(rng.uniform(0.01, 0.3)), float(rng.uniform(1e-3, 6e-3)), _fuzz_tac()["Es"]), {}


def _b_tac_force(pool, rng):
    kw = {"a": float(rng.uniform(2e-4, 1.5e-3))} if rng.uniform() < 0.5 else {"delta": float(rng.uniform(2e-5, 4e-4))}
    return (3.0e-3, _fuzz_tac()["Es"]), kw


def _b_tac_cyl(pool, rng):
    return (float(rng.uniform(5.0, 200.0)), float(rng.uniform(1e-3, 6e-3)), _fuzz_tac()["Es"]), {}


def _b_tac_uz(pool, rng):
    hz = _fuzz_tac()["hz"]
    return (_fuzz_tac()["gh"]["r"], hz["a"], hz["delta"], hz["R"]), {}


def _b_tac_pressure(pool, rng):
    hz = _fuzz_tac()["hz"]
    return (_fuzz_tac()["gh"]["r"], hz["a"], hz["p0"]), {}


def _b_tac_indent(pool, rng):
    return (_fuzz_tac()["hz"],), {"n": int(rng.integers(32, 64)), "fov": 12.0e-3}


def _b_tac_shape(pool, rng):
    return (str(rng.choice(["sphere", "cylinder", "edge", "stamp"])), float(rng.uniform(0.1e-3, 0.5e-3))), {"n": 40, "fov": 6.0e-3}


def _b_tac_lights(pool, rng):
    return (float(rng.uniform(30.0, 80.0)),), {}


def _b_tac_render(pool, rng):
    f = _fuzz_tac()
    return (f["gh"]["normals"], f["L"]), {"ambient": float(rng.uniform(0.0, 0.05)), "noise": float(rng.uniform(0.0, 0.01))}


def _b_tac_recover(pool, rng):
    f = _fuzz_tac()
    return (f["rgb"], f["L"], f["gh"]["pitch"]), {"ambient": 0.03}


def _b_tac_ring(pool, rng):
    f = _fuzz_tac()
    return (f["rec"]["height"], f["gh"]["pitch"]), {"n_az": int(rng.choice([36, 72]))}


def _b_tac_fit(pool, rng):
    f = _fuzz_tac()
    return (f["rec"]["normals"], f["gh"]["X"], f["gh"]["Y"], 3.0e-3, f["gh"]["pitch"]), {}


def _b_tac_delta(pool, rng):
    f = _fuzz_tac()
    return (f["rec"]["normals"], f["gh"]["X"], f["gh"]["Y"], f["gh"]["pitch"]), {"tail": str(rng.choice(["boussinesq", "none"]))}


_FUZZ_SLIP = {}


def _fuzz_slip():
    """マーカー配列のせん断の小さな場面(球 R = 3 mm・P = 0.1 N → a = 0.95 mm、48 px・視野 6 mm = 6.3a、マーカー 4 px・Q/μP 0.5)を 1 回だけ作る(tacslip)。
    有限要素の節点テキストは半空間の点荷重場を合成して一時ディレクトリに書く(repo の外のデータに依存しない)。"""
    if "hz" not in _FUZZ_SLIP:
        import os
        import tempfile

        import tacsim as TS
        import tacslip as SL
        E, nu, G = 0.2e6, 0.48, 0.2e6 / (2 * 1.48)
        Es = TS.combined_modulus(E, nu)
        hz = TS.hertz_sphere(0.1, 3.0e-3, Es)
        n, fov = 48, 6.0e-3
        X, Y, r, pitch = TS._grid(n, fov)
        kern = SL.cerruti_kernel(n, pitch, G, nu)
        mp = SL.mindlin_partial_slip(0.5 * 0.5 * 0.1, hz, 0.5, G, nu)
        fld = SL.membrane_shear_field(hz, mp, X, Y, kern)
        gh = TS.membrane_indent_sphere(hz, n, fov)
        bg = TS.membrane_render_rgb(gh["normals"], TS.membrane_lights(55.0), ambient=0.03)
        pts = SL.membrane_markers(n, 4.0)
        p_ref = SL.displace_markers(pts, fld["urx"], fld["ury"], pitch)
        p_cur = SL.displace_markers(pts, fld["urx"] + fld["ux"], fld["ury"] + fld["uy"], pitch)
        m_ref = SL.marker_image(SL.membrane_render_markers(bg, p_ref, 1.5, 0.85), bg)
        m_cur = SL.marker_image(SL.membrane_render_markers(bg, p_cur, 1.5, 0.85), bg)
        tr = SL.marker_track(m_ref, m_cur, 0.85, 4.0, 1.5)
        model = SL.mindlin_model(hz, X, Y, kern, G, nu)
        tmp = tempfile.mkdtemp(prefix="fuzz_fem_")
        rng = np.random.default_rng(3)
        rr = np.sqrt(rng.uniform(0.05e-3 ** 2, 8e-3 ** 2, 1500)); th = rng.uniform(-np.pi, np.pi, 1500)
        Xn, Yn, Zn = 0.03 + rr * np.cos(th), 0.035 + rr * np.sin(th), 0.05 + rr ** 2 / 0.06
        dz = (1 - nu) * 0.02 / (2 * np.pi * G * rr)
        dx = 0.02 / (4 * np.pi * G) * (2 * (1 - nu) + 2 * nu * np.cos(th) ** 2) / rr
        dy = 0.02 / (4 * np.pi * G) * 2 * nu * np.cos(th) * np.sin(th) / rr
        head = "Node Number\tX Location (m)\tY Location (m)\tZ Location (m)\tDirectional Deformation (m)\n"
        for name, comps in (("dz_case", (0 * dz, 0 * dz, dz)), ("dxdz_case", (dx, dy, dz))):
            for c, d in zip("xyz", comps):
                with open(os.path.join(tmp, "%s_%s.txt" % (name, c)), "w", encoding="utf-8") as fh:
                    fh.write(head)
                    fh.writelines("%d\t%.6e\t%.6e\t%.6e\t%.6e\n" % (k + 1, Xn[k], Yn[k], Zn[k], d[k]) for k in range(len(rr)))
        fz, fxz = SL.fem_nodes_load(tmp, "dz_case"), SL.fem_nodes_load(tmp, "dxdz_case")
        _FUZZ_SLIP.update({"hz": hz, "G": G, "nu": nu, "X": X, "Y": Y, "r": r, "pitch": pitch, "kern": kern, "mp": mp, "fld": fld, "bg": bg,
                           "pts": pts, "p_ref": p_ref, "p_cur": p_cur, "m_ref": m_ref, "m_cur": m_cur, "tr": tr, "model": model,
                           "fem_dir": tmp, "fz": fz, "fxz": fxz})
    return _FUZZ_SLIP


def _b_slip_partial(pool, rng):
    f = _fuzz_slip()
    return (float(rng.uniform(0.0, 0.3)), f["hz"], 0.5, f["G"], f["nu"]), {}


def _b_slip_traction(pool, rng):
    f = _fuzz_slip()
    return (f["r"], f["mp"]), {}


def _b_slip_ur(pool, rng):
    f = _fuzz_slip()
    return (f["r"], f["hz"]["a"], f["hz"]["p0"], f["G"], f["nu"]), {}


def _b_slip_inner(pool, rng):
    f = _fuzz_slip()
    return (f["X"], f["Y"], float(rng.uniform(1e3, 5e4)), f["hz"]["a"], f["G"], f["nu"]), {}


def _b_slip_kernel(pool, rng):
    f = _fuzz_slip()
    return (int(rng.choice([16, 24, 32])), f["pitch"], f["G"], f["nu"]), {"sub": 2}


def _b_slip_conv(pool, rng):
    f = _fuzz_slip()
    return (f["fld"]["q"] * float(rng.uniform(0.5, 2.0)), f["kern"]), {}


def _b_slip_field(pool, rng):
    f = _fuzz_slip()
    return (f["hz"], f["mp"], f["X"], f["Y"], f["kern"]), {}


def _b_slip_markers(pool, rng):
    return (48, float(rng.uniform(3.0, 8.0))), {}


def _b_slip_displace(pool, rng):
    f = _fuzz_slip()
    return (f["pts"], f["fld"]["ux"], f["fld"]["uy"], f["pitch"]), {}


def _b_slip_render(pool, rng):
    f = _fuzz_slip()
    return (f["bg"], f["p_cur"], float(rng.uniform(1.0, 2.0)), float(rng.uniform(0.5, 0.95))), {}


def _b_slip_image(pool, rng):
    f = _fuzz_slip()
    import tacslip as SL
    return (SL.membrane_render_markers(f["bg"], f["p_ref"], 1.5, 0.85), f["bg"]), {}


def _b_slip_detect(pool, rng):
    f = _fuzz_slip()
    return (f["m_ref"] if rng.uniform() < 0.5 else f["m_cur"], 0.85, 1.5), {}


def _b_slip_match(pool, rng):
    f = _fuzz_slip()
    return (f["p_ref"], f["p_cur"], 4.0), {}


def _b_slip_track(pool, rng):
    f = _fuzz_slip()
    return (f["m_ref"], f["m_cur"], 0.85, 4.0, 1.5), {}


def _b_slip_model(pool, rng):
    f = _fuzz_slip()
    return (f["hz"], f["X"], f["Y"], f["kern"], f["G"], f["nu"]), {}


def _b_slip_fit(pool, rng):
    f = _fuzz_slip()
    return (f["model"], f["tr"]["p0"], f["tr"]["u"] * f["pitch"]), {"n_coarse": 21, "n_fine": 9}


def _b_slip_stick(pool, rng):
    f = _fuzz_slip()
    return (f["tr"]["p0"] - 23.5, f["tr"]["u"]), {}


def _b_slip_entropy(pool, rng):
    f = _fuzz_slip()
    return (np.hypot(f["tr"]["u"][:, 0], f["tr"]["u"][:, 1]),), {"bins": int(rng.choice([8, 16]))}


def _b_slip_fem_load(pool, rng):
    f = _fuzz_slip()
    return (f["fem_dir"], str(rng.choice(["dz_case", "dxdz_case"]))), {}


def _b_slip_fem_cmp(pool, rng):
    f = _fuzz_slip()
    return (f["fz"], f["fxz"]), {}


_FUZZ_TQ = {}


def _fuzz_tq():
    """触覚双極子の小さな場面(平頭 a = 1.5 mm・P = 0.5 N・M = 0.1 N·mm、48 px・視野 6 mm、マーカー 4 px)を 1 回だけ作る(tactorque)。"""
    if "X" not in _FUZZ_TQ:
        import tacsim as TS
        import tacslip as SL
        import tactorque as TQ
        from scipy import ndimage
        E, nu, G = 0.2e6, 0.48, 0.2e6 / (2 * 1.48)
        n, fov = 48, 6.0e-3
        X, Y, r, pitch = TS._grid(n, fov)
        a, P, M = 1.5e-3, 0.5, 0.1e-3
        hz = TS.hertz_sphere(P, 3.0e-3, TS.combined_modulus(E, nu))
        kb = TQ.boussinesq_kernel(n, pitch, G, nu, sub=2)
        kc = SL.cerruti_kernel(n, pitch, G, nu, sub=2)
        p0 = TQ.punch_pressure(X, Y, a, P, (0.0, 0.0), pitch=pitch)
        pM = TQ.punch_pressure(X, Y, a, P, (M, 0.0), pitch=pitch)
        dp = TQ.tilt_shear_field(p0, pM, kb)
        mk = SL.membrane_markers(n, 4.0)
        mk = mk[(mk[:, 0] >= 0) & (mk[:, 0] < n) & (mk[:, 1] >= 0) & (mk[:, 1] < n)]
        mk_m = (mk - (n - 1) / 2.0) * pitch
        um = np.column_stack([ndimage.map_coordinates(f, [mk[:, 1], mk[:, 0]], order=1, mode="nearest") for f in (dp["ux"], dp["uy"])])
        bg = np.full((n, n, 3), 0.6)
        p_cur = SL.displace_markers(mk, dp["ux"], dp["uy"], pitch)
        m_ref = SL.marker_image(SL.membrane_render_markers(bg, mk, 1.5, 0.85), bg)
        m_cur = SL.marker_image(SL.membrane_render_markers(bg, p_cur, 1.5, 0.85), bg)
        coef = -(1.0 - 2.0 * nu) / (2.0 * G)
        Ms = np.linspace(0.0, M, 5)
        _FUZZ_TQ.update({"X": X, "Y": Y, "r": r, "pitch": pitch, "G": G, "nu": nu, "a": a, "P": P, "M": M, "hz": hz, "kb": kb, "kc": kc,
                         "p0": p0, "pM": pM, "mk_m": mk_m, "um": um, "area": (4.0 * pitch) ** 2, "fit_r": 1.5 * 4.0 * pitch, "coef": coef,
                         "m_ref": m_ref, "m_cur": m_cur, "Ms": Ms, "Ds": coef * Ms * 0.9})
    return _FUZZ_TQ


def _b_tq_punch(pool, rng):
    f = _fuzz_tq()
    return (f["X"], f["Y"], f["a"], f["P"]), {"M1": (float(rng.uniform(0.0, 0.3)) * f["P"] * f["a"] / 3.0, 0.0), "pitch": f["pitch"]}


def _b_tq_punch_uz(pool, rng):
    f = _fuzz_tq()
    return (f["r"], f["a"], f["P"], f["G"], f["nu"]), {}


def _b_tq_hertz_shift(pool, rng):
    f = _fuzz_tq()
    return (f["X"], f["Y"], f["hz"]), {"d": (float(rng.uniform(-0.2e-3, 0.2e-3)), 0.0)}


def _b_tq_ellipse(pool, rng):
    f = _fuzz_tq()
    return (f["X"], f["Y"], 1.0e-3, float(rng.uniform(1.5e-3, 2.5e-3)), f["P"]), {}


def _b_tq_moment(pool, rng):
    f = _fuzz_tq()
    return (f["pM"], f["X"], f["Y"], f["pitch"]), {}


def _b_tq_kernel(pool, rng):
    f = _fuzz_tq()
    return (int(rng.choice([16, 24, 32])), f["pitch"], f["G"], f["nu"]), {"sub": 2}


def _b_tq_conv(pool, rng):
    f = _fuzz_tq()
    return (f["p0"] * float(rng.uniform(0.5, 2.0)), f["kb"]), {}


def _b_love_kernel(pool, rng):
    return (12, 16, float(rng.uniform(0.005, 0.02)), 80.0), {}


def _b_curved_width(pool, rng):
    """中心線が既知の帯。 / A band along a known centre line."""
    x = np.arange(96.0)
    centre = 40 + 5 * np.sin(x / 20 + float(rng.uniform(0, 1)))
    image = 0.2 + 0.6 * np.clip(6.0 - np.abs(np.arange(80.0)[:, None] - centre), 0, 1)
    return (image, np.column_stack((centre, x))[12:84:2]), {"search_radius": 14.0}


def _b_deformable(rectify=False):
    """穴のある板を教え、少し曲げて探す。 / Teach a perforated plate and look for it slightly bent."""
    def build(pool, rng):
        import shapematch

        def plate(bend):
            y, x = np.mgrid[:120, :140].astype(float)
            y = y - 60 - bend * ((x - 70) / 35) ** 2
            body = np.clip(18.5 - np.abs(y), 0, 1) * np.clip(35.5 - np.abs(x - 70), 0, 1)
            return 0.2 + 0.6 * body * np.clip(np.hypot(y, x - 85) - 6.5, 0, 1)
        model = shapematch.create_shape_model(plate(0.0)[32:89, 25:116])
        scene = plate(float(rng.uniform(1.0, 2.0)))
        if not rectify:
            return (model, scene), {}
        return (model, scene, shapematch.find_deformable_shape_model(model, scene)), {}
    return build


def _b_rough_contact(pool, rng):
    # A physical amplitude and pitch for the periodic pressure probe.
    # 周期接触の探針に高さの振幅とピッチを与える。
    y, x = np.ogrid[:12, :16]
    height = float(rng.uniform(1e-4, 2e-4)) * (np.cos(2 * np.pi * x / 16) + np.sin(2 * np.pi * y / 12))
    return (height, 0.01), {"E1_MPa": 80.0, "nu1": 0.25, "force_N": 0.025, "periodic": True}


def _b_tq_div_cf(pool, rng):
    f = _fuzz_tq()
    return (f["pM"], f["G"], f["nu"]), {}


def _b_tq_tilt(pool, rng):
    f = _fuzz_tq()
    return (f["p0"], f["pM"], f["kb"]), {}


def _b_tq_torsion(pool, rng):
    f = _fuzz_tq()
    return (f["X"], f["Y"], f["a"], float(rng.uniform(0.05e-3, 0.2e-3)), f["kc"], f["G"]), {}


def _b_tq_div(pool, rng):
    f = _fuzz_tq()
    return (f["mk_m"], f["um"], f["fit_r"]), {}


def _b_tq_rot(pool, rng):
    f = _fuzz_tq()
    return (f["mk_m"], f["um"]), {"window": (0.0, 0.0, 0.9 * f["a"])}


def _b_tq_dipole(pool, rng):
    f = _fuzz_tq()
    form = str(rng.choice(["divergence", "norm_cross", "radial"]))
    return (f["mk_m"], f["um"]), {"form": form, "origin": "centre", "area": f["area"], "radius": f["fit_r"]}


def _b_tq_fit(pool, rng):
    f = _fuzz_tq()
    return (f["Ds"], f["Ms"]), {}


def _b_tq_decompose(pool, rng):
    f = _fuzz_tq()
    return (f["mk_m"], f["um"], f["area"], f["G"], f["nu"]), {"a": f["a"], "radius": f["fit_r"], "window": (0.0, 0.0, f["a"] + f["fit_r"]),
                                                              "torsion_model": "no_slip"}       # 平頭押し込み子(無滑りが厳密)


def _b_tq_resolution(pool, rng):
    f = _fuzz_tq()
    return (f["mk_m"], f["um"], 0.03, f["pitch"], f["coef"], f["area"], f["fit_r"]), {"trials": 4}


def _b_tq_frame(pool, rng):
    f = _fuzz_tq()
    return (f["m_ref"], f["m_cur"], 0.85, 4.0, 1.5, f["pitch"], f["G"], f["nu"]), {"a": f["a"], "torsion_model": "no_slip"}


_FUZZ_PK = {}


def _fuzz_pk():
    """エアホッケーの小さな場面(台は既定、合成カメラ 120 px/m、6 コマ、跳ねのある 30 コマ)を 1 回だけ作る(puck)。"""
    if "tb" not in _FUZZ_PK:
        import puck as PK
        tb = PK.puck_table(mu=0.02, e=0.8, kt=0.9)
        cam = PK.puck_camera(tb, px_per_m=120.0)
        link = PK.fivebar_link()
        syn = PK.puck_synth_frames(tb, cam, (0.4, 0.15), (-1.4, 0.55), fps=120.0, n_frames=6)
        bounce = PK.puck_synth_frames(tb, cam, (0.3, 0.30), (-1.0, 1.2), fps=120.0, n_frames=30)
        pred = PK.puck_slide_predict((0.5, 0.1), (-1.5, 0.3), tb, 4.0)
        crossing = PK.puck_crossing_point(pred, -0.75)
        q0 = PK.fivebar_ik((-0.75, 0.0), link)
        plan = PK.striker_plan(crossing, q0, link, omega_max=6.0)
        _FUZZ_PK.update({"tb": tb, "tb1": PK.puck_table(mu=0.0, e=1.0, kt=1.0), "cam": cam, "link": link, "syn": syn, "bounce": bounce,
                         "pred": pred, "crossing": crossing, "q0": q0, "plan": plan})
    return _FUZZ_PK


_ARM_URDF = ('<robot name="two"><link name="a"/><link name="b"/><link name="c"/>'
             '<joint name="j1" type="revolute"><parent link="a"/><child link="b"/><axis xyz="0 0 1"/>'
             '<limit lower="-2" upper="2" velocity="1" effort="1"/></joint>'
             '<joint name="j2" type="prismatic"><parent link="b"/><child link="c"/><origin xyz="0.3 0 0"/><axis xyz="1 0 0"/>'
             '<limit lower="0" upper="0.2" velocity="1" effort="1"/></joint></robot>')


def _b_arm(kind):
    """腕の運動学(armkin): UR5e に 0.15 m のペン、関節は範囲の内側で乱数、姿勢は順運動学から作る(= 必ず届く)。"""
    def build(pool, rng):
        import armkin as AK
        arm = AK.arm_with_tool(AK.arm_preset("ur5e"), 0.15)
        q = np.array([0.3, -1.2, 1.5, -0.8, -1.4, 0.2]) + rng.uniform(-0.2, 0.2, 6)
        tip = AK.arm_fk(arm, q)["tip"]
        if kind == "dh":
            return ([np.array([[0, 0, 0.3, 0], [0, 0, 0.2, 0]], float)],
                    {"convention": "standard", "length_unit": "m", "angle_unit": "rad"})
        if kind in ("path", "error", "clear", "sheet"):
            import armpath as AP
            line = [np.array([[0.0, 0.0], [0.02, 0.01]])]
            sheet = np.array([[0, 1, 0, 0.5], [-1, 0, 0, 0.1], [0, 0, 1, 0.1], [0, 0, 0, 1.0]])
            if kind == "sheet":
                return [line, sheet], {}
            w = AP.arm_writing_path(line, sheet, step_m=0.005)
            if kind == "path":
                return [arm, w["points_m"], w["direction"]], {"rolls": 4}
            qs = AP.arm_path(arm, w["points_m"], w["direction"], rolls=4)["q_rad"]
            return ([arm, qs, w["points_m"]], {}) if kind == "error" else ([arm, qs], {"floor_z_m": 0.0})
        if kind == "motion":
            return [arm, np.stack([q, q + 0.1])], {"floor_z_m": 0.0, "mounted": ("base",)}
        if kind in ("attach", "grasp", "release"):
            import armcell as AC
            if kind == "attach":
                return [arm, "part", {"box": (0.05, 0.2, 0.05)}, np.eye(4)], {"slip_m": 0.002}
            cell = {"part": {"box": (0.05, 0.2, 0.05), "pose": tip}}
            return [arm, cell, "part", q] if kind == "grasp" else [AC.arm_grasp(arm, cell, "part", q)["arm"], {}, "part", q], {}
        if kind in ("urdf_write", "srdf", "scene", "scene_read"):
            import armmoveit as AM
            if kind == "srdf":
                return [AM.arm_urdf_write(arm)["srdf"]], {}
            cell = {"part": {"box": (0.05, 0.2, 0.05), "pose": tip}}
            return ([arm], {}) if kind == "urdf_write" else ([arm, cell, q], {}) if kind == "scene" else ([AM.arm_scene_write(arm, cell, q)["msg"]], {})
        if kind == "fingers":
            stages = [{"finger": ((x, 0, -0.08), (x, 0, 0), 0.01)} for x in (0.05, 0.02)]
            return [arm, q, stages], {"floor_z_m": 0.0}
        if kind == "free":
            return [arm, q, q + 0.1], {"max_nodes": 200}
        if kind == "rods":
            return [arm, {"finger": ((0.04, 0, -0.08), (0.04, 0, 0), 0.01)}], {}
        if kind == "reach":
            many = AK.arm_fk(arm, q + rng.uniform(-0.3, 0.3, (5, 6)))["tip"]
            return [arm, many, "margin_deg > 5 then top(smallest, 3)"], {"floor_z_m": 0.0, "mounted": ("base",)}
        if kind in ("effort", "least_effort"):
            # 模擬の質量と重心。Synthetic link masses and centres of mass.
            return [arm, q if kind == "effort" else tip, rng.uniform(0.3, 4, 6), rng.uniform(-0.2, 0.2, (6, 3))], {}
        return {"urdf": ([_ARM_URDF], {}), "text": (["Fe", 0.02], {}), "preset": ([], {}), "tool": ([AK.arm_preset("ur5e"), 0.12], {}),
                "q": ([arm, q], {}), "pose": ([arm, tip], {}),
                "pen": ([arm, tip[None, :3, 3], tip[:3, 2]], {})}[kind]
    return build


def _b_pk_table(pool, rng):
    return (), {"mu": float(rng.uniform(0.01, 0.05))}


def _b_pk_bounce(pool, rng):
    return (np.array([float(rng.uniform(-1, 1)), -float(rng.uniform(0.5, 2.0))]), np.array([0.0, 1.0]), float(rng.uniform(0.5, 1.0))), {"kt": 0.9}


def _b_pk_predict(pool, rng):
    f = _fuzz_pk()
    return (np.array([float(rng.uniform(-0.5, 0.5)), float(rng.uniform(-0.3, 0.3))]), np.array([float(rng.uniform(-2, 2)), float(rng.uniform(-2, 2))]), f["tb"], 2.0), \
        {"model": str(rng.choice(["coulomb", "viscous", "none"]))}


def _b_pk_state(pool, rng):
    f = _fuzz_pk()
    return (f["pred"], np.linspace(0.0, 1.0, 5)), {}


def _b_pk_crossing(pool, rng):
    f = _fuzz_pk()
    return (f["pred"], -0.75), {}


def _b_pk_mirror(pool, rng):
    f = _fuzz_pk()
    return (np.array([0.1, 0.05]), np.array([float(rng.uniform(-3, 3)), float(rng.uniform(-3, 3))]), f["tb1"], float(rng.uniform(0.5, 3.0))), {}


def _b_pk_stop(pool, rng):
    f = _fuzz_pk()
    return (float(rng.uniform(0.5, 3.0)), f["tb"]), {}


def _b_pk_camera(pool, rng):
    f = _fuzz_pk()
    return (f["tb"],), {"px_per_m": float(rng.choice([100.0, 200.0, 343.0]))}


def _b_pk_pinhole(pool, rng):
    f = _fuzz_pk()
    return (f["tb"], 1.5, 50.0, np.array([240, 400])), {}


def _b_pk_w2p(pool, rng):
    f = _fuzz_pk()
    return (f["cam"], rng.uniform([-0.9, -0.45], [0.9, 0.45], size=(5, 2))), {}


def _b_pk_p2w(pool, rng):
    f = _fuzz_pk()
    return (f["cam"], rng.uniform([10, 10], [200, 100], size=(5, 2))), {}


def _b_pk_render(pool, rng):
    f = _fuzz_pk()
    return (f["cam"], rng.uniform([-0.9, -0.45], [0.9, 0.45])), {}


def _b_pk_synth(pool, rng):
    f = _fuzz_pk()
    return (f["tb"], f["cam"], np.array([0.4, 0.15]), np.array([-1.4, 0.55])), {"n_frames": 4}


def _b_pk_detect(pool, rng):
    f = _fuzz_pk()
    return (f["syn"]["frames"][0], f["cam"]), {}


def _b_pk_track(pool, rng):
    f = _fuzz_pk()
    return (f["syn"]["frames"], f["cam"]), {}


def _b_pk_velocity(pool, rng):
    f = _fuzz_pk()
    return (f["syn"]["t"], f["syn"]["truth_xy"], f["tb"]), {}


def _b_pk_mu(pool, rng):
    f = _fuzz_pk()
    return (f["syn"]["t"], f["syn"]["truth_xy"]), {}


def _b_pk_restitution(pool, rng):
    f = _fuzz_pk()
    return (f["bounce"]["t"], f["bounce"]["truth_xy"], f["tb"]), {}


def _b_pk_link(pool, rng):
    return (), {"l2": float(rng.uniform(0.3, 0.4))}


def _b_pk_fk(pool, rng):
    f = _fuzz_pk()
    return (f["q0"], f["link"]), {}


def _b_pk_ik(pool, rng):
    f = _fuzz_pk()
    return (np.array([-0.75, float(rng.uniform(-0.3, 0.3))]), f["link"]), {}


def _b_pk_workspace(pool, rng):
    f = _fuzz_pk()
    return (f["link"],), {"n": 21}


def _b_pk_reach(pool, rng):
    f = _fuzz_pk()
    return (f["link"], -0.75), {"n": 101}


def _b_pk_plan(pool, rng):
    f = _fuzz_pk()
    return (f["crossing"], f["q0"], f["link"]), {}


def _b_pk_traj(pool, rng):
    f = _fuzz_pk()
    return (f["q0"], f["plan"], np.linspace(0.0, 1.0, 5)), {}


def _b_pk_mjcf(pool, rng):
    f = _fuzz_pk()
    return (f["tb"],), {}


_FUZZ_PF = {}


def _fuzz_pf():
    """ペグ挿入の失敗検出の小さな種(寸法・表・署名・合成の走行記録)を 1 回だけ作る(pegfail、numpy だけ)。"""
    if "kp" not in _FUZZ_PF:
        import pegfail as PF
        import pegsim as PS
        kp = PS.peg_params()
        n = 60
        ep = {"injected": "wedging", "rec": {"depth": np.linspace(0, 6e-3, n), "cls_truth": ["nominal"] * 30 + ["wedging"] * 30,
                                            "detected": [False] * 30 + [True] * 30, "force": [1.0] * n},
              "failing_onset_tick": 10, "recoveries": [{"cls": "wedging"}], "success": True, "status": "success"}
        _FUZZ_PF.update({"kp": kp, "table": PF.insertion_failure_table(), "ep": ep,
                         "obs": {"contact_kind": "two_point", "depth": 6e-3, "stalled": True, "fx_over_fz": 0.3, "m_over_rfz": -0.5, "offset": 0.3e-3}})
    return _FUZZ_PF


def _b_pf_none(pool, rng):
    return (), {}


def _b_pf_validate(pool, rng):
    return (_fuzz_pf()["table"],), {}


def _b_pf_signature(pool, rng):
    f = _fuzz_pf()
    obs = dict(f["obs"], contact_kind=str(rng.choice(["none", "plate", "chamfer", "one_point", "two_point", "floor"])),
               depth=float(rng.uniform(-2e-3, 20e-3)), stalled=bool(rng.uniform() < 0.5), offset=float(rng.uniform(0, 3e-3)))
    return (obs, f["kp"]), {}


def _b_pf_classify(pool, rng):
    f = _fuzz_pf()
    fields = {"contact": ["none", "plate", "chamfer", "one_point", "two_point", "floor"], "zone": ["above", "mouth", "hole", "bottom"],
              "progress": ["advancing", "stalled"], "wedge": ["below", "over"], "jam": ["inside", "outside", "na"], "offset": ["small", "large"]}
    return ({k: str(rng.choice(v)) for k, v in fields.items()},), {"table": f["table"]}


def _b_pf_primitive(pool, rng):
    return (str(rng.choice(["lift_recentre", "lift_reapproach", "retract_reduce_tilt", "steer_force", "lift_abort", "continue", "stop"])),), {}


def _b_pf_parallelogram(pool, rng):
    return (_fuzz_pf()["kp"], float(rng.uniform(0.0, 0.015))), {}


def _b_pf_force_check(pool, rng):
    return (_fuzz_pf()["kp"], float(rng.uniform(0.0, 0.015)), float(rng.uniform(-4, 4)), float(rng.uniform(-6, 6))), {"side": int(rng.choice([-1, 0, 1]))}


def _b_pf_wedging(pool, rng):
    return (_fuzz_pf()["kp"], float(rng.uniform(0.0, 0.2))), {}


def _b_pf_stall(pool, rng):
    z = np.concatenate([np.arange(120) * 3e-5, np.full(80, 119 * 3e-5)]) + rng.normal(0, 5e-6, 200)
    return (z,), {"window": int(rng.choice([10, 30]))}


def _b_pf_wrist(pool, rng):
    return (_fuzz_pf()["kp"], rng.normal(0, 1e-3, 3), rng.normal(0, 0.02, 3), np.zeros(3), np.array([0.0, 0.0, 0.01]), np.array([0.0, 0.0, 1.0])), {}


def _b_pf_ratios(pool, rng):
    return (_fuzz_pf()["kp"], np.array([float(rng.uniform(-2, 2)), 0.0, -float(rng.uniform(0.5, 5))]), rng.normal(0, 0.01, 3), np.array([1.0, 0.0, 0.0])), {}


def _b_pf_summary(pool, rng):
    return (_fuzz_pf()["ep"],), {}


def _b_pf_confusion(pool, rng):
    cls = ["wedging", "jamming", "missed_hole", "unknown"]
    t = [str(c) for c in rng.choice(cls, 6)]
    p = [str(c) for c in rng.choice(cls, 6)]
    return (t, p), {}


def _b_pf_flip(pool, rng):
    return (_fuzz_pf()["kp"], np.linspace(1.0e-3, 1.4e-3, 5), float(rng.uniform(0.02e-3, 0.1e-3))), {"n": 200}


def _b_pf_presets(pool, rng):
    return (_fuzz_pf()["kp"],), {}


def _b_pf_mjcf(pool, rng):
    k = int(rng.choice([0, 1, 2]))
    return (_fuzz_pf()["kp"],), {"blocked_depth": 6e-3 if k == 1 else None, "decoy_xy": (26e-3, 0.0) if k == 2 else None}


_FUZZ_GR = {}


def _fuzz_gr():
    """粉体の山の小さな種(円錐の合成・容器・球の山の中心・排出の高さ図列)を 1 回だけ作る(granular、numpy だけ)。"""
    if "cone" not in _FUZZ_GR:
        import granular as GR
        cone = GR.heap_synth_cone(30.0, 40)
        g = np.random.default_rng(5)
        n = 80
        ang = g.uniform(0.0, 2.0 * np.pi, n)
        rad = 0.03 * np.sqrt(g.uniform(0.0, 1.0, n))
        pos = np.column_stack([rad * np.cos(ang), rad * np.sin(ang), 0.004 + 0.02 * (1.0 - rad / 0.03) * g.uniform(0.5, 1.0, n)])
        ds = GR.discharge_synth(0.03, 0.001, 1500.0, 30.0, 3e-3, 1.0, n_frames=4, grid=96)
        _FUZZ_GR.update({"cone": cone, "sil": GR.repose_angle_silhouette(cone["side"]), "box": GR.container_synth(0.5, 2.0),
                         "pos": pos, "ds": ds})
    return _FUZZ_GR


def _b_gr_cone(pool, rng):
    return (), {"R": float(rng.uniform(0.05, 1.0)), "phi_deg": float(rng.uniform(15.0, 50.0))}


def _b_gr_mass(pool, rng):
    return (float(rng.uniform(0.0, 0.1)), float(rng.uniform(800.0, 2000.0))), {}


def _b_gr_hm_volume(pool, rng):
    c = _fuzz_gr()["cone"]
    return (c["heightmap"], c["pitch"]), {}


def _b_gr_beverloo(pool, rng):
    return (float(rng.uniform(0.01, 0.08)), float(rng.uniform(2e-4, 2e-3)), float(rng.uniform(800.0, 2000.0))), {}


def _b_gr_beverloo_fit(pool, rng):
    D0 = np.array([0.02, 0.03, 0.04, 0.05])
    W = 0.58 * 1500.0 * np.sqrt(9.80665) * (D0 - 1.4e-3) ** 2.5 * np.exp(rng.normal(0.0, 0.01, 4))
    return (D0, W, 0.001, 1500.0), {}


def _b_gr_discharge(pool, rng):
    return (float(rng.uniform(0.02, 0.04)), 0.001, 1500.0, float(rng.uniform(25.0, 40.0)), 3e-3, float(rng.uniform(0.2, 1.0))), {"n_frames": 3, "grid": 96}


def _b_gr_video_mass(pool, rng):
    ds = _fuzz_gr()["ds"]
    return (ds["frames"], 3e-3, 1500.0, ds["times"]), {}


def _b_gr_hopper(pool, rng):
    t = np.linspace(0.0, 2.0, 11)
    return (float(rng.uniform(0.2, 1.0)) * t, t, 2.0), {}


def _b_gr_spoon_c(pool, rng):
    return (float(rng.uniform(20.0, 45.0)), 0.05, float(rng.uniform(1e-4, 0.01))), {}


def _b_gr_spoon(pool, rng):
    return (float(rng.uniform(0.0, 50.0)), float(rng.uniform(20.0, 45.0)), 0.05, float(rng.uniform(1e-4, 0.01))), {}


def _b_gr_flow(pool, rng):
    return (float(rng.uniform(1.0, 89.0)),), {}


def _b_gr_synth(pool, rng):
    return (float(rng.uniform(20.0, 45.0)), float(rng.uniform(20.0, 60.0))), {"ground_tilt_deg": float(rng.uniform(-5.0, 5.0)), "noise": 0.05, "seed": 1}


def _b_gr_profile(pool, rng):
    return (np.linspace(-40.0, 40.0, 81), 30.0, float(rng.uniform(20.0, 45.0))), {}


def _b_gr_sil(pool, rng):
    return (_fuzz_gr()["cone"]["side"],), {}


def _b_gr_hm(pool, rng):
    c = _fuzz_gr()["cone"]
    return (c["heightmap"], c["pitch"]), {}


def _b_gr_datum(pool, rng):
    return (_fuzz_gr()["sil"],), {}


def _b_gr_box(pool, rng):
    return (float(rng.uniform(0.1, 0.9)),), {"surface_tilt_deg": float(rng.uniform(-3.0, 3.0))}


def _b_gr_box_level(pool, rng):
    return (_fuzz_gr()["box"]["side"],), {}


def _b_gr_select(pool, rng):
    return (_fuzz_gr()["pos"], 0.003, 0.06, 0.05), {}


def _b_gr_sph_hm(pool, rng):
    return (_fuzz_gr()["pos"], 0.003, 0.002, 0.05), {}


def _b_gr_sph_sil(pool, rng):
    return (_fuzz_gr()["pos"], 0.003, 0.002, 0.05, 0.04), {}


def _b_gr_sph_shade(pool, rng):
    return (_fuzz_gr()["pos"], 0.003, 0.002, 0.05, 0.04), {}


def _b_gr_mjcf(pool, rng):
    return (int(rng.integers(5, 40)), 0.004), {"seed": int(rng.integers(0, 9))}


def _b_events_to_frames(pool, rng):
    import motionio
    return (motionio.read_events(_b_read_events(pool, rng)[0][0]),), {"n_frames": 8}


def _b_graph_kcore(pool, rng):
    B = (rng.random((30, 30)) < 0.12).astype(int)
    np.fill_diagonal(B, 0)
    return (B,), {"mode": "total"}


def _b_graph_rich_club(pool, rng):
    B = (rng.random((30, 30)) < 0.12).astype(int)
    np.fill_diagonal(B, 0)
    return (B,), {"n_null": 2, "swaps_per_edge": 1}


def _b_graph_core_persistence(pool, rng):
    (mats,), _ = _b_graph_consensus(pool, rng)
    return (mats,), {"mode": "in"}


def _b_graph_growth(pool, rng):
    A = rng.poisson(0.3, (30, 30)).astype(float)
    B = A + rng.poisson(0.4, (30, 30))
    np.fill_diagonal(A, 0)
    np.fill_diagonal(B, 0)
    return (A, B), {}


def _b_seg_pair(pool, rng):
    a = np.repeat(np.repeat(rng.integers(1, 6, (4, 4)), 8, 0), 8, 1)
    b = a.copy()
    b[:16, :16] = 9                      # 融合と分断が両方ある候補
    return (a, b), {}


def _b_seg_wiring(pool, rng):
    a = np.repeat(np.repeat(rng.integers(1, 6, (4, 4)), 8, 0), 8, 1)
    syn = {"pre": rng.uniform(0, 32, (12, 2)), "post": rng.uniform(0, 32, (12, 2))}
    return (a, syn), {}


def _b_seg_wiring_pair(pool, rng):
    (a, b), _ = _b_seg_pair(pool, rng)
    syn = {"pre": rng.uniform(0, 32, (12, 2)), "post": rng.uniform(0, 32, (12, 2))}
    return (a, b, syn), {}


def _b_spc_mt_sn_ratio(pool, rng):
    # 距離は正でなければならない(0 は「単位空間の中心に居る異常標本」= 分離ゼロ)。
    return (rng.uniform(0.5, 20.0, size=12),), {}


def _b_msa_table(pool, rng):
    """部品 6 x 測定者 3 x 繰り返し 3 の**釣り合った**表(不釣り合いは op が拒む)。

    ★成分ごとに違う大きさを与える —— すべて同じ散らばりの表だと、分散成分を
    取り違えている実装でも数字が揃ってしまい、探針が何も言えなくなる。
    """
    p, o, r = 6, 3, 3
    a = rng.normal(0.0, 1.0, p)          # 部品差(大)
    b = rng.normal(0.0, 0.2, o)          # 測定者差(中)
    part, oper, val = [], [], []
    for i in range(p):
        for j in range(o):
            for _ in range(r):
                part.append("P%d" % i)
                oper.append("A%d" % j)
                val.append(10.0 + a[i] + b[j] + rng.normal(0.0, 0.3))
    return ({"part": np.array(part, dtype=object),
             "operator": np.array(oper, dtype=object),
             "value": np.array(val, dtype=np.float64)},), {}


def _b_msa_bias(pool, rng):
    """基準値を **5 水準 x 6 回**(1 水準だけだと傾きが推定できず op が拒む)。"""
    ref = np.repeat(np.array([1.0, 2.0, 3.0, 4.0, 5.0]), 6)
    return ({"reference": ref,
             "measured": ref + 0.05 - 0.01 * ref + rng.normal(0.0, 0.02, ref.size)},), {}


def _b_msa_attribute(pool, rng):
    """検査員 3 人 x 部品 20 個。**1 人 1 部品 1 回**(重複は op が拒む)。"""
    parts = ["q%02d" % i for i in range(20)]
    truth = rng.random(20) < 0.75
    app, prt, rat = [], [], []
    for a in "ABC":
        flip = rng.random(20) < 0.1                     # 検査員ごとに少しぶれる
        for k, p_ in enumerate(parts):
            app.append(a)
            prt.append(p_)
            rat.append("pass" if bool(truth[k] ^ flip[k]) else "fail")
    return ({"appraiser": np.array(app, dtype=object),
             "part": np.array(prt, dtype=object),
             "rating": np.array(rat, dtype=object)},), {}


def _b_gum_shape(pool, rng):
    names = ["rectangular", "triangular", "u_shaped", "normal_95"]
    return ({"halfwidth": rng.uniform(0.1, 2.0, 4),
             "distribution": np.array(names, dtype=object)},), {}


def _b_gum_budget(pool, rng):
    """不確かさ予算。感度は**符号を混ぜる**(相関項の符号を探針が動かせるように)。"""
    n = 4
    return ({"u": rng.uniform(0.05, 1.0, n),
             "sensitivity": rng.uniform(-2.0, 2.0, n),
             "dof": rng.uniform(3.0, 60.0, n)},), {}


def _b_moire_mark(pool, rng):
    """差動のマークの測定像と基準像(32 x 128 画素、画素 2 µm で縞の周期 51 画素 = 区画に 2.3 周期)。"""
    import moirealign as _ma
    kw = {"shape": (32, 128), "pixel_um": 2.0, "layout": "differential", "noise_sigma": 0.005}
    ref = _ma.moire_overlay_image(seed=1, **kw)
    img = _ma.moire_overlay_image(shift_nm=float(rng.uniform(-200.0, 200.0)), seed=2, **kw)
    return (img, ref), {"pixel_um": 2.0}


def _b_grating_stacks(pool, rng):
    """格子干渉の位相ステップ 2 組(試料あり 8 枚・基準 6 枚、16 x 20 画素)。

    基準の縞の可視度は列で 0.025〜0.25 に変わる(格子の端の影)。既定の ``min_visibility`` 0.02 では全画素が有効
    (出力に NaN は無い)で、倍の 0.04 にすると端の列が無効画素(NaN)になる = しきい値が出力を変える。
    """
    import gratinginterf as _gi
    yy, xx = np.mgrid[:16, :20]
    t = np.exp(-0.03 * xx)
    phi = float(rng.uniform(0.2, 1.0)) * np.sin(yy / 3.0)
    dfm = 0.5 + 0.4 * np.cos(xx / 5.0) ** 2
    s = _gi.grating_stepping_simulate(t, phi, dfm, n_steps=8)
    ref_d = np.clip(0.1 + 0.08 * xx, 0.0, 1.0) * np.ones((16, 20))           # V = 0.25 × (0.1 … 1)
    r = _gi.grating_stepping_simulate(None, None, ref_d, n_steps=6)
    return (s, r), {}


def _b_grating_stack1(pool, rng):
    """1 周期 10.6 段で 10 枚撮った基準の画像列(12 x 14 画素、弱い雑音つき)。

    縞の可視度は列で 0.01〜0.25 に変わる。既定の ``min_visibility`` 0.05 の半分と倍(0.025・0.1)の間に入る列が
    あるので、しきい値を動かすと残差に数える画素の組が変わり、残差の曲線が変わる。
    """
    import gratinginterf as _gi
    yy, xx = np.mgrid[:12, :14]
    dfm = np.clip(0.04 + 0.075 * xx, 0.0, 1.0)
    s = _gi.grating_stepping_simulate(None, None, dfm, n_steps=10, steps_per_period=10.6,
                                      ref_phase_rad=float(rng.uniform(-1.0, 1.0)))
    s = s + np.random.default_rng(7).normal(0.0, 0.003, s.shape)          # 共有の乱数列を引かない専用の種
    return (s,), {}


def _b_source_vis(pool, rng):
    """線源格子つきの線源(Lau の条件の近く): duty と n_slits が効く場合を必ず含める。"""
    big_l, d, p2 = float(rng.uniform(800.0, 1600.0)), float(rng.uniform(20.0, 60.0)), float(rng.uniform(1.5, 5.0))
    p0 = p2 * big_l / d * float(rng.uniform(0.995, 1.005))
    return (8.0 * p0, big_l, d, p2), {"source_grating_period_um": p0, "duty": 0.5, "n_slits": 8}


def _b_darkfield_rel(pool, rng):
    """暗視野か散乱角の広がりの一方だけ(両方・どちらも無しは拒否する op)。"""
    if rng.uniform() < 0.5:
        return (), {"darkfield": float(rng.uniform(0.2, 0.95))}
    return (), {"sigma_urad": float(rng.uniform(0.2, 5.0))}


def _b_dpc_map(pool, rng):
    """丸棒の微分位相(折り返しの無い 0.4 rad 程度、16 x 40 画素)を 3 像の表の形で、幾何と一緒に。"""
    xb = np.arange(41, dtype=float) - 0.5
    tb = 2.0 * np.sqrt(np.clip(12.0 ** 2 - (xb - 20.0) ** 2, 0.0, None))
    phi = np.tile(float(rng.uniform(0.02, 0.06)) * np.diff(tb), (16, 1))
    return ({"dpc_rad": phi},), {"pixel_um": 40.0, "distance_mm": 23.2, "analyzer_period_um": 2.0, "energy_kev": 14.4}


def _b_gum_mc(pool, rng):
    """モンテカルロ。n は探針では小さく(規格の下限 1000)。"""
    n = 3
    return ({"u": rng.uniform(0.05, 1.0, n),
             "sensitivity": rng.uniform(-2.0, 2.0, n)},), {"n": 20_000, "seed": 0}


def _b_gum_validate(pool, rng):
    """**2 つの表**を突き合わせる op —— 伝播則の結果とモンテカルロの結果を自分で作る。

    プールの任意の表を 2 つ渡しても列が合わないので、ここで実体を通して組む
    (``gum_expanded`` は ``estimate`` を渡さないと区間を持たず、この op は拒む)。
    """
    import spc as _spc
    n = 3
    tab = {"u": rng.uniform(0.1, 1.0, n),
           "sensitivity": rng.uniform(-2.0, 2.0, n),
           "dof": np.full(n, np.inf)}
    guf = _spc.gum_expanded(tab, estimate=0.0)
    mcm = _spc.gum_monte_carlo(tab, n=20_000, seed=0)
    return (guf, mcm), {"ndig": 1}


def _pod_ahat_table(rng, n=80):
    """POD の â vs a 表。大きさは対数一様、応答は ln a に直線 + 正規の散らばり。

    ★打ち切りが**実際に起きる**範囲に閾値を置く(下 2 割・上 1 割ほど)。打ち切りの
    無い表しか渡さないと、打ち切りの尤度の項が一度も計算されない。
    """
    a = np.exp(rng.uniform(np.log(0.1), np.log(2.0), n))
    ahat = 1.0 + 2.0 * np.log(a) + rng.normal(0.0, 0.4, n)
    return {"a": a, "ahat": ahat}


def _b_pod_ahat_fit(pool, rng):
    return (_pod_ahat_table(rng),), {"log_size": True, "censor_low": -1.5, "censor_high": 2.0}


def _b_pod_from_ahat(pool, rng):
    """回帰の表は op を通して作る(プールの任意の表では列が合わない)。"""
    import pod as _pod
    fit = _pod.pod_ahat_fit(_pod_ahat_table(rng), log_size=True, censor_low=-1.5)
    return (fit, 0.0), {}


def _b_pod_hitmiss_fit(pool, rng):
    """見つけた/見落とした。**分離しない**ように遷移を広く(分離は op が拒む)。"""
    a = np.exp(rng.uniform(np.log(0.1), np.log(2.0), 120))
    p = 1.0 / (1.0 + np.exp(-(np.log(a) - np.log(0.5)) / 0.3))
    return ({"a": a, "hit": (rng.random(a.size) < p).astype(np.int64)},), {"log_size": True}


def _b_pod_false_call(pool, rng):
    return (rng.normal(-1.0, 0.5, 60), 0.0), {}


def _b_pod_decision_tradeoff(pool, rng):
    import pod as _pod
    fit = _pod.pod_ahat_fit(_pod_ahat_table(rng), log_size=True, censor_low=-1.5)
    return (fit, rng.normal(-1.0, 0.5, 60)), {}


def _b_proportion_interval(pool, rng):
    return (9, 10), {"sides": "lower"}


def _b_trials_for_all_success(pool, rng):
    return (0.9,), {}


def _anom_maps(rng, n=4, h=32, w=32):
    """異常スコアの図と欠陥マスク(anomeval の種)。欠陥は 2 つの矩形、スコアは欠陥で高めの連続値。

    ★プールの任意の video は 2 値でなく、マスクとして渡すと op が拒む。欠陥と良品の両方が
    必ず在り(AUROC が定義される)、スコアが欠陥で部分的にしか高くない(PRO の曲線と
    閾値つきの重なりが中間の値を取り、つまみの探針が効く)ように組む。
    """
    masks = np.zeros((n, h, w), dtype=bool)
    masks[0, 4:10, 4:12] = True
    masks[1, 20:24, 18:30] = True
    scores = rng.random((n, h, w)) + 0.8 * masks * rng.random((n, h, w))
    return scores, masks


def _b_anomaly_image_auroc(pool, rng):
    y = np.r_[np.zeros(12), np.ones(8)].astype(bool)
    return (rng.random(20) + 0.5 * y, y), {}


def _b_anomaly_pixel_auroc(pool, rng):
    return _anom_maps(rng), {}


def _b_anomaly_pro(pool, rng):
    return _anom_maps(rng), {}


def _b_anomaly_region_overlap(pool, rng):
    """予測は欠陥の一部だけを覆う(重なり 0.3 と 0.8)— min_overlap を半分・倍にすると判定が動く。"""
    scores, masks = _anom_maps(rng)
    pred = np.zeros_like(masks)
    pred[0, 4:10, 4:7] = True          # 1 つめの欠陥の 3/8 ≈ 0.375
    pred[1, 20:24, 18:28] = True       # 2 つめの欠陥の 10/12 ≈ 0.83
    pred[2, 0:3, 0:3] = True           # 誤検出
    return (pred, masks), {}


def _vm_stack(rng, n=8, side=48):
    """良品の積み重ね(varmodel の種): 縁のある模様 + 雑音、位置は揃っている。

    ★プールの任意の video は動くクリップで、良品群として渡すと位置合わせの確認で拒否される
    (探針が「拒否された」としか言えない)。揃った群を組んで当てはめを実際に走らせる。
    """
    yy, xx = np.mgrid[0:side, 0:side]
    base = 0.5 + 0.3 * np.sin(xx / 3.0) * np.cos(yy / 4.0)
    return base, base + 0.02 * rng.standard_normal((n, side, side))


def _b_varmodel_alignment(pool, rng):
    return (_vm_stack(rng)[1],), {}


def _b_varmodel_band_k(pool, rng):
    return (), {"n": 12, "far": 1e-2}


def _b_varmodel_fit(pool, rng):
    return (_vm_stack(rng)[1],), {"spread": "std", "far": 1e-2}


def _b_varmodel_calibrate(pool, rng):
    import varmodel as _vm
    base, st = _vm_stack(rng, n=8)
    m = _vm.varmodel_fit(st, spread="std", far=1e-2)
    return (m, base + 0.02 * rng.standard_normal((12,) + base.shape)), {}


def _b_varmodel_score(pool, rng):
    """欠陥(+0.2 = 雑音の 10 倍、3×3)を 1 つ描いた試験の 1 枚。

    ★16 px 四方・+0.3 の欠陥を 32 px の像に描くと、位相相関が欠陥に引かれて 0.85 px の「ずれ」になり、
    ``align="check"`` が拒否した(実測 2026-10-18)。欠陥が像に対して大きすぎると位置合わせも汚れる。
    """
    import varmodel as _vm
    base, st = _vm_stack(rng)
    m = _vm.varmodel_fit(st, spread="std", far=1e-2)
    img = base + 0.02 * rng.standard_normal(base.shape)
    img[20:23, 24:27] += 0.2
    return (img, m), {}


def _b_anomaly_pixel_f1_max(pool, rng):
    return _anom_maps(rng), {}


def _b_anomaly_image_f1_max(pool, rng):
    y = np.r_[np.zeros(12), np.ones(8)].astype(bool)
    return (rng.random(20) + 0.5 * y, y), {}


def _b_anomaly_operating_point(pool, rng):
    """保証に足りる数の欠陥(20 枚)と良品 30 枚。recall 0.8・信頼 0.9 なら n_required = 11 で、つまみが効く。"""
    y = np.r_[np.zeros(30), np.ones(20)].astype(bool)
    return (rng.random(50) + 0.6 * y, y), {"recall": 0.8, "confidence": 0.9}


def _patch_tex(rng, n=40):
    """パッチ特徴の種: 滑らかなランダム模様(確率的なテクスチャ)。"""
    from scipy import ndimage as _ndi
    return _ndi.gaussian_filter(rng.standard_normal((n, n)), 1.5) * 3.0


def _patch_stack(rng, n=8):
    return np.stack([_patch_tex(rng) for _ in range(n)])


_PATCH_KW = {"patch": 8, "stride": 4, "scales": (1.0, 2.0), "groups": ("gradient", "gabor", "lbp")}


def _patch_test_image(rng):
    img = _patch_tex(rng)
    img[14:22, 18:28] += 1.5
    return img


def _b_patch_features(pool, rng):
    return (_patch_test_image(rng),), dict(_PATCH_KW)


def _b_patchdist_fit(pool, rng):
    return (_patch_stack(rng),), dict(_PATCH_KW)


def _drift_streams(rng, n):
    """A quiet line: the score far below the threshold 3.5, and the brightness of each picture."""
    return {"score": rng.normal(0.0, 1.0, n), "brightness": 100.0 + rng.normal(0.0, 1.0, n)}


def _b_drift_monitor(pool, rng):
    import inspectdrift as _d
    return (_d.drift_baseline(_drift_streams(rng, 200), 3.5), _drift_streams(rng, 120)), {}


def _b_drift_audit_check(pool, rng):
    args, _ = _b_drift_monitor(pool, rng)
    return ([__import__("inspectdrift").drift_monitor(*args)["audit_line"]],), {}


def _good_outlines(rng, n, chip=0.0):
    """Ovals of 48 points that vary in length and in one bump, with noise; *chip*: the depth of a dent at point 10."""
    u = 2 * np.pi * np.arange(48) / 48
    a = np.stack([20 + rng.normal(0, 0.1, n)[:, None] * np.ones(48), 9 + rng.normal(0, 0.1, n)[:, None] * np.ones(48)], -1)
    x = a * np.stack([np.cos(u) + 0.2 * np.cos(2 * u), np.sin(u)], -1) + rng.normal(0, 0.02, (n, 48, 2))
    x[:, 9:12] *= 1.0 - chip / 15.0
    return x


def _b_good_shape(what):
    def build(pool, rng):
        import goodshape as _g
        m = _g.good_shape_model(_good_outlines(rng, 12))
        return (m, _good_outlines(rng, 1, 1.0)[0] if what == "inspect" else _good_outlines(rng, 8)), {}
    return build


_LINE_KW = {"lengths_px": (8, 16), "background_px": 6.0, "n_directions": 12}


def _line_pictures(rng, n):
    return 100.0 + rng.normal(0.0, 2.0, (n, 64, 64))


def _b_line_picture(pool, rng):
    a = _line_pictures(rng, 1)[0]
    a[30:32, 12:52] -= 30.0
    return (a,), dict(_LINE_KW)


def _grey_scene(rng):
    """A picture of many colours whose mean is near grey, under a slightly warm light (sRGB values)."""
    return np.clip(rng.uniform(0.2, 0.7, (24, 24, 3)) * np.array([1.0, 0.95, 0.85]), 0.0, 0.95)


def _rs_scene(rng, n=96):
    """A blurred random texture: enough detail in every block to match."""
    k = np.hypot(*np.meshgrid(np.fft.fftfreq(n), np.fft.fftfreq(n), indexing="ij"))
    z = np.real(np.fft.ifft2(np.fft.fft2(rng.normal(size=(n, n))) * np.exp(-(k / 0.08) ** 2)))
    return (z - z.min()) / np.ptp(z)


_RS_BELT = {"kind": "translation", "velocity_px_s": (0.0, 1500.0)}


def _b_rs_picture(pool, rng):
    return (_rs_scene(rng), dict(_RS_BELT), 4e-5), {}


def _b_rs_estimate_motion(pool, rng):
    a = _rs_scene(rng)
    return (a, np.roll(a, 6, axis=1), 0.004, 4e-5), {"block_px": 24}


def _b_rs_estimate_from_line(pool, rng):
    r = np.arange(0.0, 200.0, 2.0)
    c = 50.0 + 1.5 * np.sin(2 * np.pi * 700.0 * (r - 99.5) * 2e-5) + rng.normal(0.0, 0.05, r.size)
    return (np.column_stack([r, c]), 2e-5), {"height": 200}


def _b_white_balance(pool, rng):
    a = _grey_scene(rng)
    return (a, __import__("colorconstancy").illuminant_estimate(a)), {}


def _b_patchdist_score(pool, rng):
    import anomaly_patch as _ap
    m = _ap.patchdist_fit(_patch_stack(rng), **_PATCH_KW)
    return (_patch_test_image(rng), m), {}


def _b_patchbank_fit(pool, rng):
    return (_patch_stack(rng),), dict(_PATCH_KW, coreset=0.3)


def _b_patchbank_score(pool, rng):
    import anomaly_patch as _ap
    m = _ap.patchbank_fit(_patch_stack(rng), **dict(_PATCH_KW, coreset=0.3))
    return (_patch_test_image(rng), m), {"k": 2}


def _b_coherent_image(pool, rng):
    """振幅(>= 0)と位相(rad)の 2 枚。プールの任意の 2 枚では振幅が負になりうる。"""
    return (rng.random((32, 32)), rng.uniform(0.0, 2.0 * np.pi, (32, 32))), {"cutoff": 0.2}


def _b_speckle_field(pool, rng):
    return (), {"shape": (32, 32), "cutoff": 0.2, "seed": int(rng.integers(0, 1 << 30))}


def _b_speckle_statistics(pool, rng):
    """本物のスペックル(プールの一様乱数は指数分布でも粒でもない)。"""
    import coherent as _co
    return (_co.speckle_field((64, 64), cutoff=0.2, seed=int(rng.integers(0, 1 << 30))),), {}


def _b_laser_line_coherent(pool, rng):
    return (), {"shape": (32, 64), "seed": int(rng.integers(0, 1 << 30))}


def _b_triangulation_speckle_limit(pool, rng):
    return (), {"wavelength_um": 0.65, "sin_u_obs": 0.05, "sin_theta": 0.5}


def _b_speckle_reduction(pool, rng):
    return (), {"n_patterns": 4, "polarizations": 2, "cutoff": 0.5}


def _ls_rig():
    import lightsection as _ls
    return _ls.light_section_rig(30.0, 200.0, 800.0, (96, 128))


def _ls_profile(rng):
    """光切断の種: 段差 + 溶接ビード型の盛り上がりの断面 (x, h) [mm]。"""
    x = np.linspace(-6.0, 6.0, 241)
    h = np.where(np.abs(x) < 2.0, float(rng.uniform(0.5, 2.0)), 0.0) + 0.6 * np.exp(-x * x / 2.0)
    return np.column_stack([x, h])


def _ls_image(rng):
    """光条の一部(列 40〜59)を暗く(頂の 0.15 倍)した種: min_peak_rel を半分 / 倍にすると有効な列が変わる。"""
    import lightsection as _ls
    img = _ls.light_section_render(_ls_rig(), _ls_profile(rng), line_sigma_px=1.5,
                                   noise=0.01, seed=int(rng.integers(0, 1 << 30)))
    img[:, 40:60] *= 0.15
    return img


def _b_ls_center(pool, rng):
    """本物の光条(プールの一様乱数には列ごとに 1 本の輝線が無い)。"""
    return (_ls_image(rng),), {}


def _b_light_section_rig(pool, rng):
    return (), {"theta_deg": float(rng.uniform(10.0, 60.0)), "image_shape": (96, 128)}


def _b_light_section_targets(pool, rng):
    return (_ls_rig(), [0.0, float(rng.uniform(1.0, 4.0))]), {}


def _b_light_section_render(pool, rng):
    return (_ls_rig(), _ls_profile(rng)), {"seed": int(rng.integers(0, 1 << 30))}


def _b_light_plane_calibrate(pool, rng):
    import lightsection as _ls
    rig = _ls_rig()
    hs = [0.0, float(rng.uniform(1.0, 3.0)), float(rng.uniform(3.5, 6.0))]
    x = np.linspace(-6.0, 6.0, 121)
    cl = [_ls.laser_line_center_gauss(_ls.light_section_render(rig, np.column_stack([x, np.full_like(x, h)])))
          for h in hs]
    return (cl, _ls.light_section_targets(rig, hs), rig["K"]), {}


def _b_light_section_profile(pool, rng):
    import lightsection as _ls
    return (_ls.laser_line_center_gauss(_ls_image(rng)), _ls_rig()), {}


def _b_light_section_scan(pool, rng):
    return ([_ls_image(rng) for _ in range(3)], _ls_rig()), {"step_mm": (0.0, 0.2, 0.0)}


def _b_light_section_height_map(pool, rng):
    return ([_ls_image(rng) for _ in range(3)], _ls_rig()), {}


def _b_light_section_speckle_floor(pool, rng):
    return (), {"n_trials": 2, "n_columns": 128, "n_rows": 64, "line_width_um": 16.0,
                "seed": int(rng.integers(0, 1 << 30))}


def _b_light_section_uncertainty_budget(pool, rng):
    return (), {"noise_rel": float(rng.uniform(0.0, 0.1)), "calib_rms_um": 0.5}


def _b_light_section_floor_sweep(pool, rng):
    return ("sin_theta", [0.4, 0.8]), {"n_trials": 2, "n_columns": 128, "n_rows": 64,
                                       "line_width_um": 16.0}


def _hdr_scene(rng, h=24, w=32):
    """HDR の種: 4 桁にわたる放射輝度の傾斜 [光子 / 時間の単位]。"""
    xx = np.linspace(0.0, 1.0, w)[None, :] * np.ones((h, 1))
    return 50.0 * 10.0 ** (4.0 * xx) * (1.0 + 0.1 * rng.random((h, w)))


_HDR_T = [0.01, 0.04, 0.16, 0.64, 2.56]


def _hdr_series(rng, gamma=1.0):
    import hdrfusion as _hf
    return _hf.hdr_exposure_series_simulate(_hdr_scene(rng), _HDR_T, gamma=gamma,
                                            seed=int(rng.integers(0, 1 << 30)))


def _b_camera_response_debevec(pool, rng):
    return (_hdr_series(rng, 2.2), _HDR_T), {}


def _b_camera_response_robertson(pool, rng):
    # max_pixels を画素数(24×32 = 768)より少なく、tol を反復の途中で効く大きさに: どちらのノブも出力を動かす
    return (_hdr_series(rng, 2.2), _HDR_T), {"max_pixels": 300, "tol": 1e-3}


def _b_camera_response_linear(pool, rng):
    return (), {"levels": 256, "dark_offset_dn": 4.0, "gain_dn_per_unit": 0.06}


def _b_hdr_merge(pool, rng):
    """飽和の近くの段を含む列(放射輝度を 5 倍): saturation_margin が除く段が実際にある。"""
    import hdrfusion as _hf
    imgs = _hf.hdr_exposure_series_simulate(5.0 * _hdr_scene(rng), _HDR_T, seed=int(rng.integers(0, 1 << 30)))
    return (imgs, _HDR_T), {"response": _hf.camera_response_linear(256, 4.0, 0.06), "weight": "linear"}


def _b_exposure_fusion_mertens(pool, rng):
    return (_hdr_series(rng),), {}


def _b_hdr_exposure_series_simulate(pool, rng):
    return (_hdr_scene(rng),), {"exposures": _HDR_T, "seed": int(rng.integers(0, 1 << 30))}


def _b_hdr_radiance_error(pool, rng):
    s = _hdr_scene(rng)
    return (s * (1.0 + 0.05 * rng.standard_normal(s.shape)) ** 2, s), {}


def _b_hdr_dynamic_range(pool, rng):
    return ([1.0, 4.0],), {"n_frames": 64, "n_levels": 24}


def _sfp_dome(rng, h=24):
    """偏光からの形状復元の種: 凸のドーム(球冠)の解析的な法線と mask。

    プールの normalmap は全面 (0,0,1) の平面で、DoLP が 0 = 方位が定まらない
    いちばん退屈な場合しか試せない。中心をずらした球冠で、Brewster の稜線を
    横切る傾き(天頂角 0〜約 65°)を持たせる。"""
    yy, xx = np.mgrid[0:h, 0:h].astype(float)
    cy, cx = (h - 1) / 2 + rng.uniform(-1, 1), (h - 1) / 2 + rng.uniform(-1, 1)
    R = 0.5 * h
    x, y = (xx - cx) / R, (yy - cy) / R
    r2 = x * x + y * y
    m = r2 < 0.81
    nz = np.sqrt(np.clip(1.0 - r2, 0.0, 1.0))
    n = np.stack([x, y, nz], axis=-1)
    n[~m] = (0.0, 0.0, 1.0)
    return n / np.linalg.norm(n, axis=-1, keepdims=True), m


def _b_sfp_dolp_model(pool, rng):
    return (rng.uniform(0.0, 90.0, (16, 16)),), {"refractive_index": float(rng.uniform(1.3, 1.8))}


def _b_dolp_to_zenith(pool, rng):
    return (rng.uniform(0.0, 1.0, (16, 16)),), {"refractive_index": 1.5, "model": "specular"}


def _b_aolp_to_azimuth(pool, rng):
    return (rng.uniform(0.0, 180.0, (16, 16)),), {"model": "diffuse"}


def _b_sfp_render(pool, rng):
    n, m = _sfp_dome(rng)
    # 鏡面 + 弱い拡散(混合の画素): 2 つの輝度の両方が出力を変える種
    return (n,), {"refractive_index": 1.5, "diffuse_radiance": 0.2, "mask": m}


def _b_sfp_normals(pool, rng):
    """雑音つきの掃引: Brewster の稜線で DoLP が 1 を少し超える画素が出るので、
    violation_tol(雑音として許す超過)が実際に効く入力になる。"""
    import sfpolar as _sf
    n, m = _sfp_dome(rng)
    sweep = _sf.sfp_render(n, 1.5, mask=m)
    noisy = np.clip(sweep + rng.normal(0.0, 0.01, sweep.shape), 0.0, None) * m
    return (noisy,), {"refractive_index": 1.5, "model": "specular"}


def _b_sfp_disambiguate(pool, rng):
    """本物の候補集合(プールの table は印の無い dict で、fail-closed で拒まれる)。"""
    import sfpolar as _sf
    n, m = _sfp_dome(rng)
    c = _sf.sfp_normals(_sf.sfp_render(n, 1.5, mask=m), 1.5, "specular")
    return (c,), {"prior": "convex", "mask": m}


def _b_sfp_estimate_index(pool, rng):
    import sfpolar as _sf
    z = rng.uniform(0.0, 85.0, (16, 16))
    n = float(rng.uniform(1.3, 1.8))
    return (_sf.sfp_dolp_model(z, n, "specular"), z), {"model": "specular"}


def _b_sfp_height(pool, rng):
    n, m = _sfp_dome(rng)
    return (n,), {"mask": m}


def _lt_groove(rng, n=24):
    """大域光輸送の種: 開き角を振った V 溝の断面と輸送行列(プールの table は印が無く拒まれる)。"""
    import lighttransport as _lt
    pr = _lt.groove_profile("vgroove", n, angle_deg=float(rng.uniform(50.0, 120.0)))
    return pr, _lt.transport_matrix_radiosity(pr, float(rng.uniform(0.5, 0.9)))


def _b_groove_profile(pool, rng):
    return (), {"kind": "trough", "n_patches": 24, "angle_deg": float(rng.uniform(30.0, 80.0)), "floor_frac": 0.2}


def _b_form_factors_2d(pool, rng):
    return (_lt_groove(rng)[0],), {}


def _b_transport_matrix_radiosity(pool, rng):
    return (_lt_groove(rng)[0],), {"albedo": float(rng.uniform(0.3, 0.9)), "n_bounces": 3}


def _b_high_frequency_patterns(pool, rng):
    return (), {"shape": (4, 48), "period": 8, "fill": 0.25, "n_shifts": 4}


def _b_render_transport(pool, rng):
    """縞(溝の軸に平行)を 4 枚。黒レベルも効く種。"""
    import lighttransport as _lt
    _, tr = _lt_groove(rng)
    return (tr, _lt.high_frequency_patterns((1, 48), 8)), {"triangulation_deg": 15.0, "black_level": 0.05,
                                                           "rows": 4}


def _b_separate_direct_global(pool, rng):
    import lighttransport as _lt
    _, tr = _lt_groove(rng)
    ims = _lt.render_transport(tr, _lt.high_frequency_patterns((1, 48), 8), 15.0, black_level=0.05, rows=4)
    return (ims,), {"fill": 0.5, "black_level": 0.05}


def _b_fringe_multipath_phase_error(pool, rng):
    return ((rng.uniform(0.5, 1.0, (8, 8)), rng.uniform(-np.pi, np.pi, (8, 8)),
             rng.uniform(0.0, 0.8, (8, 8)), rng.uniform(-np.pi, np.pi, (8, 8))), {})


def _b_predict_fringe_phase_error(pool, rng):
    _, tr = _lt_groove(rng)
    return (tr,), {"period": 12.0, "triangulation_deg": 15.0, "projector_width": 48}


def _b_micro_phase_decode(pool, rng):
    import lighttransport as _lt
    _, tr = _lt_groove(rng)
    per = (8.0, 8.5, 7.5)
    ims = _lt.render_transport(tr, _lt.high_frequency_patterns((1, 48), per, kind="sinusoid"), 15.0, rows=4)
    return (ims,), {"periods": per, "n_shifts": 4}


def _b_tof_multipath_phase(pool, rng):
    return ((np.array([1.0, float(rng.uniform(0.1, 0.8))]), np.array([4.0, 4.0 + float(rng.uniform(0.1, 3.0))])),
            {"modulation_hz": 20e6})


def _b_tof_transport_depth(pool, rng):
    import lighttransport as _lt
    pr = _lt.groove_profile("vgroove", 24, width=4.0, angle_deg=90.0)
    return (_lt.transport_matrix_radiosity(pr, 0.8),), {"camera_xz": (0.2, 0.6), "modulation_hz": 20e6}


def _us_stack(rng, void=False):
    """超音波の種: 厚さを振った Si のダイ + 接合層の積層(プールの table は印が無く拒まれる)。"""
    import ultrasound as _us
    die = float(rng.uniform(80e-6, 150e-6))
    bond = [("sio2", 1e-6), ("air", 0.1e-6), ("sio2", 1e-6)] if void else [("copper", 1e-6), ("copper", 1e-6)]
    return _us.acoustic_layer_stack([("silicon", die)] + bond)


def _b_acoustic_material_table(pool, rng):
    return (), {}


def _b_acoustic_layer_stack(pool, rng):
    return (), {"layers": [("silicon", float(rng.uniform(50e-6, 150e-6))), ("sio2", 2e-6)],
                "substrate": "silicon"}


def _b_acoustic_interface_coefficients(pool, rng):
    return (_us_stack(rng),), {}


def _b_pulse_echo_ascan(pool, rng):
    return (_us_stack(rng, void=bool(rng.integers(2))),), {"f0": float(rng.uniform(120e6, 250e6)),
                                                           "water_path": 0.5e-3}


def _b_sam_cscan(pool, rng):
    """誘電体の地にボイドの円(ラベル 1)。積層の dict は種のラベルと同じ鍵で組む。"""
    import ultrasound as _us
    m = np.zeros((24, 24), dtype=np.int64)
    yy, xx = np.mgrid[:24, :24]
    m[(yy - 12) ** 2 + (xx - 12) ** 2 <= int(rng.integers(4, 30))] = 1
    die = [("silicon", 100e-6)]
    stacks = {0: _us.acoustic_layer_stack(die + [("sio2", 2e-6)]),
              1: _us.acoustic_layer_stack(die + [("sio2", 1e-6), ("air", 0.1e-6), ("sio2", 1e-6)])}
    return (m, stacks), {"pixel_size": 2e-6, "f0": 200e6, "water_path": 0.5e-3, "noise_rms": 1e-4,
                         "seed": int(rng.integers(1000))}


def _b_echo_phase_polarity(pool, rng):
    import ultrasound as _us
    return (_us.pulse_echo_ascan(_us_stack(rng, void=True), f0=200e6, water_path=0.5e-3),), {"interface": 1}


def _b_sam_frequency_tradeoff(pool, rng):
    return (_us_stack(rng),), {"void_diameter": float(rng.uniform(3e-6, 40e-6)), "water_path": 1e-3,
                               "interface": 1}


def _b_perpetual_state(pool, rng):
    """``perpetual_step`` / ``perpetual_render`` に**本物の状態**を渡す。

    ★宣言 in は ``table`` だが、プールから拾った任意の表では ``system`` キーが
    無く必ず拒否される —— 走ったことにはなるが計算はしていない(MSA の 9 op で
    同じ穴を踏んだ)。種を builder で作って、実際に回るようにする。
    """
    import perpetual as _pp
    name = ("langtons_ant", "elementary_ca", "chaos_game")[int(rng.integers(0, 3))]
    return ([_pp.perpetual_state(name, size=41)], {})


def _b_perpetual_loop_seam(pool, rng):
    """``perpetual_loop_seam`` に**本物の循環動画**を渡す(小さいコマ数で)。"""
    import perpetual as _pp
    return ([_pp.perpetual_loop("plasma_orbit", frames=5, size=24)], {})


# --- HALCON Segmentation 章の 9 op(opssegmentation 台帳、2026-10-02)の種 ------------ #
# 汎用の種では走らない/走っても意味が無い理由(op ごと):
#   class_ndim_norm   : `table` の種は {pre, post} の座標表で model["mean"] が無く KeyError
#   classify_image_class_lut : `signal` の種は float なので返りが float 画像になり labels2d を名乗れない
#   class_2dim_sup    : 一様乱数の参照領域は特徴空間の箱が全域に膨らみ「全画素 True」しか返さない
#   class_2dim_unsup / regiongrowing_n / expand_gray / watersheds_marker :
#                       構造の無い乱数画像は「全画素が別領域」「全面 1 領域」のどちらかに潰れる
#   check_difference / learn_ndim_norm : 走るが、差の分布・共分散が意味を持つ種にする
# apply.py はこのブロックを tools/chain_fuzz.py の ``OP_ARG_BUILDERS = {`` の直前に挿入し、
# 辞書には ``_SEG9_ENTRIES`` の 9 行を足す。
def _seg9_fields(rng, shape=(24, 24)):
    """3 クラスの階段状 2 特徴画像(列で 3 分割)+ 小さな雑音。真のラベルも返す。"""
    H, W = shape
    gt = np.zeros((H, W), int)
    gt[:, W // 3:2 * W // 3] = 1
    gt[:, 2 * W // 3:] = 2
    centers = np.array([[0.1, 0.1], [0.5, 0.9], [0.9, 0.3]])
    f1 = centers[gt, 0] + rng.normal(0.0, 0.02, (H, W))
    f2 = centers[gt, 1] + rng.normal(0.0, 0.02, (H, W))
    return f1, f2, gt


def _b_seg_check_difference(pool, rng):
    a = rng.random((24, 24))
    b = a + rng.normal(0.0, 0.08, a.shape)          # 差の約 2 割が tol=0.1 を超える
    return (a, b), {"tol": 0.1}


def _b_seg_class_2dim_sup(pool, rng):
    f1, f2, gt = _seg9_fields(rng)
    ref = gt == 1                                     # 中央クラスの画素を参照領域に
    return (f1, f2, ref), {}


def _b_seg_learn_ndim_norm(pool, rng):
    X = rng.normal(size=(60, 3)) * np.array([2.0, 1.0, 0.5]) + np.array([1.0, -1.0, 0.0])
    return (X,), {}


def _b_seg_class_ndim_norm(pool, rng):
    imgs = [rng.random((24, 24)) for _ in range(3)]
    X = np.column_stack([im.ravel() for im in imgs])
    model = __import__("segmentation").learn_ndim_norm(X)     # D=3 が画像の枚数と噛み合う
    return (imgs, model), {"thresh": 2.0}


def _b_seg_class_2dim_unsup(pool, rng):
    f1, f2, _gt = _seg9_fields(rng)
    return (f1, f2), {"n_clusters": 3}


def _b_seg_classify_lut(pool, rng):
    im = rng.random((24, 24))
    lut = np.repeat(np.arange(4), 2)                  # 8 段の int LUT(クラス 0..3)
    return (im, lut), {}


def _b_seg_expand_gray(pool, rng):
    im = rng.random((24, 24))
    im[6:18, 6:18] = 0.5 + rng.normal(0.0, 0.01, (12, 12))   # 平坦な島
    seed = np.zeros((24, 24), bool)
    seed[11:13, 11:13] = True
    return (im, seed), {"tol": 0.05}


def _b_seg_regiongrowing_n(pool, rng):
    f1, f2, _gt = _seg9_fields(rng, shape=(16, 16))  # python の BFS なので小さく
    return ([f1, f2],), {"tol": 0.2}


def _b_seg_watersheds_marker(pool, rng):
    from scipy import ndimage as _ndi
    im = _ndi.gaussian_filter(rng.random((24, 24)), 2.0)
    mk = np.zeros((24, 24), int)
    mk[3, 3] = 1
    mk[20, 20] = 2
    mk[3, 20] = 3
    return (im, mk), {}


_SEG9_ENTRIES = {
    "check_difference": _b_seg_check_difference,
    "class_2dim_sup": _b_seg_class_2dim_sup,
    "learn_ndim_norm": _b_seg_learn_ndim_norm,
    "class_ndim_norm": _b_seg_class_ndim_norm,
    "class_2dim_unsup": _b_seg_class_2dim_unsup,
    "classify_image_class_lut": _b_seg_classify_lut,
    "expand_gray": _b_seg_expand_gray,
    "regiongrowing_n": _b_seg_regiongrowing_n,
    "watersheds_marker": _b_seg_watersheds_marker,
}
# --- /HALCON Segmentation 章の 9 op ---------------------------------------------------- #


# --- セグメンテーション 第 1 陣(opssegmentation の score / world、2026-10-02)の種 ------ #
# 汎用の種では走らない/走っても意味が無い理由(op ごと):
#   score 系(segeval の 8 本): 2 枚のラベル画像が要る。汎用の labels2d の種は 1 枚ずつ
#     別々に作られるので「形は合うが中身が無相関」になり、境界・個数の物差しが常に最悪値を
#     返す = 壊れ方の違いが出ない。構造(四角)を仕込んだ真値と、その 1 画素ずらし+偽の塊を
#     予測にして「ほぼ合うが少しずれる」入力にする(hausdorff/境界 F が有限で動く)。
#   world 系(segworld の 8 本): world_* はノブだけ(入力無し)。既定のままだと 160〜260 px で
#     遅いので、門と同じ構造を保ったまま小さく・個数を減らす。lens_area は 2 つのスカラ、
#     voronoi_cells は (n, 2) の種(汎用 points は (N, 3) なので shape[1]==2 で弾かれる)。
# apply.py はこのブロックを tools/chain_fuzz.py の ``OP_ARG_BUILDERS = {`` の直前に挿入し、
# 辞書には下の 16 行(``_SEGBATCH1_ENTRIES`` と同じ対応)を足す。
def _segbatch1_pair(rng):
    """背景 0 + 2x2 の四角(1..4)の真値ラベルと、1 画素ずらし + 偽の塊を 1 つ足した予測。"""
    t = np.zeros((40, 48), np.int64)
    k = 0
    for r in range(2):
        for c in range(2):
            k += 1
            y, x = 4 + r * 18, 4 + c * 22
            t[y:y + 12, x:x + 16] = k
    p = np.roll(t, 1, axis=0)
    p[6:10, 30:40] = 7                               # 偽の塊を 1 つ(個数の物差しが拾う)
    return p, t


def _b_segeval_seg_confusion_table(pool, rng):
    return _segbatch1_pair(rng), {}


def _b_segeval_seg_dice_jaccard(pool, rng):
    return _segbatch1_pair(rng), {"per_label": True}


def _b_segeval_seg_boundary_f(pool, rng):
    return _segbatch1_pair(rng), {"tau": 2.0}


def _b_segeval_seg_hausdorff(pool, rng):
    return _segbatch1_pair(rng), {"percentile": 95.0}


def _b_segeval_seg_mean_surface_distance(pool, rng):
    return _segbatch1_pair(rng), {}


def _b_segeval_seg_under_over_segmentation(pool, rng):
    return _segbatch1_pair(rng), {}


def _b_segeval_seg_object_counts_match(pool, rng):
    return _segbatch1_pair(rng), {"min_overlap": 0.5}


def _b_segeval_seg_score_card(pool, rng):
    return _segbatch1_pair(rng), {"tau": 2.0, "min_overlap": 0.5}


def _b_segworld_world_blobs_touching(pool, rng):
    return (), {"n": 5, "overlap": 0.2, "seed": int(rng.integers(0, 1_000_000)),
                "size": (72, 72), "radius": 10.0}


def _b_segworld_world_grains_voronoi(pool, rng):
    return (), {"n": 9, "seed": int(rng.integers(0, 1_000_000)), "size": (96, 96)}


def _b_segworld_world_parts_with_shadow(pool, rng):
    return (), {"seed": int(rng.integers(0, 1_000_000)), "n_parts": 2}


def _b_segworld_world_texture_regions(pool, rng):
    return (), {"seed": int(rng.integers(0, 1_000_000)), "n_regions": 2, "size": (96, 96)}


def _b_segworld_world_gradient_illumination(pool, rng):
    return (), {"seed": int(rng.integers(0, 1_000_000)), "n_objects": 4, "size": (96, 120)}


def _b_segworld_world_thin_structures(pool, rng):
    return (), {"seed": int(rng.integers(0, 1_000_000)), "n": 3, "size": (96, 96)}


def _b_segworld_lens_area(pool, rng):
    return (10.0, 12.0), {}                           # 等半径 r=10、中心間 d=12(重なる)


def _b_segworld_voronoi_cells(pool, rng):
    seeds = rng.uniform(4.0, 44.0, size=(6, 2))       # (n, 2) の [y, x](汎用 points は (N, 3))
    return (seeds, (48, 48)), {}


_SEGBATCH1_ENTRIES = {
    "seg_confusion_table": _b_segeval_seg_confusion_table,
    "seg_dice_jaccard": _b_segeval_seg_dice_jaccard,
    "seg_boundary_f": _b_segeval_seg_boundary_f,
    "seg_hausdorff": _b_segeval_seg_hausdorff,
    "seg_mean_surface_distance": _b_segeval_seg_mean_surface_distance,
    "seg_under_over_segmentation": _b_segeval_seg_under_over_segmentation,
    "seg_object_counts_match": _b_segeval_seg_object_counts_match,
    "seg_score_card": _b_segeval_seg_score_card,
    "world_blobs_touching": _b_segworld_world_blobs_touching,
    "world_grains_voronoi": _b_segworld_world_grains_voronoi,
    "world_parts_with_shadow": _b_segworld_world_parts_with_shadow,
    "world_texture_regions": _b_segworld_world_texture_regions,
    "world_gradient_illumination": _b_segworld_world_gradient_illumination,
    "world_thin_structures": _b_segworld_world_thin_structures,
    "lens_area": _b_segworld_lens_area,
    "voronoi_cells": _b_segworld_voronoi_cells,
}
# --- /セグメンテーション 第 1 陣の 16 op ------------------------------------------------- #


# --- セグメンテーション 第 2 陣(opssegmentation の contour、2026-10-02)の種 ---------- #
# 汎用の種では走らない/走っても意味が無い理由(op ごと):
#   全 10 本: 汎用の image2d は一様乱数で「縁」が無く、輪郭はどこにも止まらない(snake は縮み切る、
#     Chan–Vese は雑音を 2 値に割る、GAC は風船で全面に広がる)= 走るが壊れ方の違いが出ない。
#     真値の分かる明るい円盤(半径 11、少しぼかし + 小さな雑音)を共通の画像にする。
#   snake_evolve : 第 2 入力の (N, 2) [row, col] の閉曲線は汎用の種に無い(pairs の生成器が無い)。
#     円盤を囲む半径 18 の円(40 点)を初期輪郭にする。
#   chan_vese_* / morph_* / drle_evolve : 初期の内外(mask)は円盤と食い違う四角にする
#     (汎用の mask は乱数の画素で、内外が細切れ = 初期値として意味が無い)。
#   drle_evolve : 円盤を外から囲む四角から縮める(既定の k = 1/255 は 0..1 の画像で縁を強く止める。
#     255 倍して渡すと g が広い帯で潰れ、縁の 1 周外で止まって Dice 0.39 だった = 実測)。
#   level_set_reinit / curvature_flow : 入力は φ か mask。円盤の mask を渡す(内外の両方が要る)。
#   反復は既定か少なめ(48x48 で 1 本 0.1 秒未満)。snake と DRLSE は既定の 300 反復でないと
#     縁まで届かない(60 反復の snake は Dice 0.61、40 反復の DRLSE は 0.39 = 実測)。
# apply.py はこのブロックを tools/chain_fuzz.py の第 1 陣ブロックの直後(``OP_ARG_BUILDERS = {`` の前)に
# 挿入し、辞書には下の 10 行(``_SEGBATCH2_ENTRIES`` と同じ対応)を足す。
def _segbatch2_disk(rng, size=48, radius=11.0):
    """明るい円盤(中心 + 小さなずれ、半径 radius)の画像 0..1 と、その真のマスク。"""
    from scipy import ndimage as _ndi
    cy = size / 2.0 + rng.uniform(-1.0, 1.0)
    cx = size / 2.0 + rng.uniform(-1.0, 1.0)
    yy, xx = np.mgrid[0:size, 0:size]
    truth = (yy - cy) ** 2 + (xx - cx) ** 2 <= radius ** 2
    im = _ndi.gaussian_filter(truth.astype(np.float64), 1.0)
    im = np.clip(im + 0.02 * rng.standard_normal(im.shape), 0.0, 1.0)
    return im, truth


def _segbatch2_box(size=48, lo=8, hi=36):
    """円盤と食い違う四角の初期マスク(左上へずらす)。"""
    m = np.zeros((size, size), bool)
    m[lo:hi, lo:hi] = True
    return m


def _b_segcontour_snake_evolve(pool, rng):
    im, _ = _segbatch2_disk(rng)
    t = np.linspace(0.0, 2.0 * np.pi, 40, endpoint=False)
    init = np.c_[24.0 + 18.0 * np.sin(t), 24.0 + 18.0 * np.cos(t)]      # (N, 2) [row, col]
    return (im, init), {"alpha": 0.05, "beta": 0.05, "gamma": 1.0, "n_iter": 300}


def _b_segcontour_gvf_field(pool, rng):
    im, _ = _segbatch2_disk(rng)
    return (im,), {"mu": 0.2, "method": "direct"}


def _b_segcontour_chan_vese_energy(pool, rng):
    im, _ = _segbatch2_disk(rng)
    return (im, _segbatch2_box()), {}


def _b_segcontour_chan_vese_evolve(pool, rng):
    im, _ = _segbatch2_disk(rng)
    return (im, _segbatch2_box()), {"method": "convex", "n_iter": 30, "n_inner": 50}


def _b_segcontour_morph_chan_vese(pool, rng):
    im, _ = _segbatch2_disk(rng)
    return (im, _segbatch2_box()), {"n_iter": 20}


def _b_segcontour_morph_geodesic_ac(pool, rng):
    im, _ = _segbatch2_disk(rng)
    gy, gx = np.gradient(im)
    g = 1.0 / (1.0 + (gx * gx + gy * gy) / 0.02 ** 2)                    # 縁で小さい画像(edge_stop_g と同じ形)
    init = _segbatch2_box(lo=4, hi=44)                                    # 円盤を外から囲む → 風船で縮める
    return (g, init), {"n_iter": 40, "balloon": -1.0}


def _b_segcontour_edge_stop_g(pool, rng):
    im, _ = _segbatch2_disk(rng)
    return (im,), {"sigma": 1.0, "k": 0.1}


def _b_segcontour_level_set_reinit(pool, rng):
    _, truth = _segbatch2_disk(rng)
    return (truth,), {"n_iter": 30}


def _b_segcontour_drle_evolve(pool, rng):
    im, _ = _segbatch2_disk(rng)
    return (im, _segbatch2_box(lo=4, hi=44)), {"n_iter": 300}


def _b_segcontour_curvature_flow(pool, rng):
    _, truth = _segbatch2_disk(rng)
    return (truth,), {"t_end": 10.0}


_SEGBATCH2_ENTRIES = {
    "snake_evolve": _b_segcontour_snake_evolve,
    "gvf_field": _b_segcontour_gvf_field,
    "chan_vese_energy": _b_segcontour_chan_vese_energy,
    "chan_vese_evolve": _b_segcontour_chan_vese_evolve,
    "morph_chan_vese": _b_segcontour_morph_chan_vese,
    "morph_geodesic_ac": _b_segcontour_morph_geodesic_ac,
    "edge_stop_g": _b_segcontour_edge_stop_g,
    "level_set_reinit": _b_segcontour_level_set_reinit,
    "drle_evolve": _b_segcontour_drle_evolve,
    "curvature_flow": _b_segcontour_curvature_flow,
}
# --- /セグメンテーション 第 2 陣の 10 op ------------------------------------------------- #


# --- セグメンテーション 第 3 陣(opssegmentation の graph / threshold、2026-10-02)の種 ------ #
# 汎用の種では走らない/走っても意味が無い理由(op ごと):
#   全 16 本: 汎用の image2d は一様乱数(平らなヒストグラム・縁も盆地も無い)。
#     graph cut / α-expansion / SRM / 閾値 4 本 : 2 峰(3 峰)のヒストグラムが無いと「どこで割っても同じ」
#       = 走るが、閾値の定理(不動点・最小誤差・最大エントロピー)も平滑項の効き目も出ない。
#       → 真値の分かる段の画像(背景 0.2・円盤 0.75、3 ラベル版は帯を足す)+ 小さな雑音。
#       閾値 4 本は雑音を 0.1 に上げる: 雑音 0.03 だと 2 峰の間に空のビンが続き、Kittler の J・Kapur の H は
#       その区間で平ら(どこで割っても同じ分割)= 同点の取り方しか試せない(実測: Kittler 0.29、SimpleITK 0.47、
#       マスクは同一)。雑音 0.1 で谷が埋まり、基準の曲線そのものが閾値を決める。
#     graph_cut_binary / alpha_expansion : 雑音 0.12(段の差 0.25 の半分)。雑音 0.03 だと画素ごとの判定が
#       既に最小で、α-expansion の移動が 1 つも受け入れられない(実測 n_accepted = 0)= 平滑項を試していない。
#       0.12 では受け入れ 3〜4 回でエネルギーが単調に下がる。
#     quickshift : 特徴は (y, x, ratio·I)。ratio = 1 だと明るさの段 0.55 が空間の 1 画素より小さく、全面 1 領域
#       (実測 n_segments = 1)。ratio = 20 で段が 11 になり max_dist = 4 の枝が段で切れる。
#     max_tree / area_opening_attr : 一様乱数は画素ごとに極大で、成分木が画素数ぶんの葉になるだけ。
#       → 大きな明るい四角 + 小さな明るい点(面積 1〜4、開放で消えるべきもの)。
#     quasi_flat_zones / alpha_tree : 一様乱数は隣の差が大きく、どの α でも「全画素が別の領域」。
#       → 平らな台地 3 枚(差 0.3)+ 台地内の微小な揺れ(α = 0.05 で 1 枚にまとまる大きさ)。
#     hierarchical_watershed / ultrametric_contour_map : 地形の極小が画素ごとに散る。
#       → 深さの違う 3 つの谷(ガウスの窪み)= dynamics が段になる地形。
#     snic_superpixels / quickshift : 構造の無い画像では超画素が格子そのもの。→ 段の画像を使う。
#   superpixel_quality : 2 枚の labels2d。汎用の labels2d は blob の番号で、超画素と真値の関係が無い。
#     → 真値 = 円盤(0 = 背景、1 = 円盤)、超画素 = 4x4 の格子のブロック(円盤の縁を跨ぐ = CUSE > 0)。
#   画像は 24〜32 画素角(Python の Union-Find / 待ち行列なので 1 本 0.1 秒前後に抑える)。
# apply.py はこのブロックを tools/chain_fuzz.py の第 2 陣ブロックの直後(``OP_ARG_BUILDERS = {`` の前)に
# 挿入し、辞書には下の 16 行(``_SEGBATCH3_ENTRIES`` と同じ対応)を足す。
def _segbatch3_steps(rng, size=28, three=False, noise=0.03):
    """背景 0.2 に明るい円盤 0.75(three=True なら上端に 0.45 の帯も)+ 雑音 ``noise``。0..1 に切る。"""
    yy, xx = np.mgrid[0:size, 0:size]
    c = size / 2.0 + rng.uniform(-1.5, 1.5, 2)
    im = np.full((size, size), 0.2)
    im[(yy - c[0]) ** 2 + (xx - c[1]) ** 2 <= (size * 0.3) ** 2] = 0.75
    if three:
        im[: size // 5, :] = 0.45
    return np.clip(im + noise * rng.standard_normal(im.shape), 0.0, 1.0)


def _segbatch3_speckles(rng, size=28):
    """暗い背景に大きな明るい四角(面積 100)と小さな明るい点 6 個(面積 1〜4)。"""
    im = 0.1 + 0.02 * rng.random((size, size))
    im[4:14, 4:14] = 0.8
    for _ in range(6):
        r, c = rng.integers(16, size - 2, 2)
        h, w = rng.integers(1, 3, 2)
        im[r:r + h, c:c + w] = 0.6 + 0.3 * rng.random()
    return im


def _segbatch3_plateaus(rng, size=24):
    """台地 3 枚(0.1 / 0.4 / 0.7、縦の帯)+ 台地の中の揺れ ±0.01(α = 0.05 で 1 枚にまとまる)。"""
    im = np.empty((size, size))
    im[:, : size // 3] = 0.1
    im[:, size // 3: 2 * size // 3] = 0.4
    im[:, 2 * size // 3:] = 0.7
    return im + rng.uniform(-0.01, 0.01, im.shape)


def _segbatch3_valleys(rng, size=28):
    """深さ 1.0 / 0.6 / 0.3 の 3 つの谷(ガウスの窪み、σ = 4)+ ごく小さな揺れ。低い所が盆地。"""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float64)
    f = np.ones((size, size))
    for (cy, cx), depth in zip(((7, 7), (7, 20), (20, 13)), (1.0, 0.6, 0.3)):
        f -= depth * np.exp(-((yy - cy) ** 2 + (xx - cx) ** 2) / (2.0 * 4.0 ** 2))
    return f + 1e-3 * rng.random(f.shape)


def _b_seggraph_graph_cut_binary(pool, rng):
    return (_segbatch3_steps(rng, noise=0.12),), {"lam": 0.05}


def _b_seggraph_alpha_expansion(pool, rng):
    return (_segbatch3_steps(rng, three=True, noise=0.12), [0.2, 0.45, 0.75]), {"lam": 0.05, "max_cycles": 5}


def _b_seggraph_statistical_region_merging(pool, rng):
    return (_segbatch3_steps(rng),), {"q": 32.0}


def _b_seggraph_max_tree(pool, rng):
    return (_segbatch3_speckles(rng),), {}


def _b_seggraph_area_opening_attr(pool, rng):
    return (_segbatch3_speckles(rng), 8.0), {}                  # 面積 < 8 の点は消え、四角(100)は残る


def _b_seggraph_quasi_flat_zones(pool, rng):
    return (_segbatch3_plateaus(rng), 0.05), {}


def _b_seggraph_alpha_tree(pool, rng):
    return (_segbatch3_plateaus(rng), (0.0, 0.05, 0.35)), {}    # 画素ごと → 台地 3 枚 → 1 枚


def _b_seggraph_hierarchical_watershed(pool, rng):
    return (_segbatch3_valleys(rng),), {"n_regions": 2}


def _b_seggraph_ultrametric_contour_map(pool, rng):
    return (_segbatch3_valleys(rng),), {}


def _b_seggraph_snic_superpixels(pool, rng):
    return (_segbatch3_steps(rng),), {"n_segments": 16, "compactness": 0.1}


def _b_seggraph_quickshift(pool, rng):
    return (_segbatch3_steps(rng, size=20),), {"kernel_size": 2.0, "max_dist": 4.0, "ratio": 20.0, "search_radius": 6}


def _b_seggraph_superpixel_quality(pool, rng):
    size = 24
    yy, xx = np.mgrid[0:size, 0:size]
    c = size / 2.0 + rng.uniform(-1.0, 1.0, 2)
    truth = ((yy - c[0]) ** 2 + (xx - c[1]) ** 2 <= 49.0).astype(np.int64)        # 0 = 背景、1 = 円盤
    sp = (yy // 6) * 4 + (xx // 6) + 1                                           # 4x4 の格子(1..16)
    return (sp.astype(np.int64), truth), {"tau": 2.0}


def _b_seggraph_threshold_triangle(pool, rng):
    return (_segbatch3_steps(rng, size=32, noise=0.1),), {"nbins": 64}


def _b_seggraph_threshold_isodata(pool, rng):
    return (_segbatch3_steps(rng, size=32, noise=0.1),), {"nbins": 64}


def _b_seggraph_threshold_kittler(pool, rng):
    return (_segbatch3_steps(rng, size=32, noise=0.1),), {"nbins": 64}


def _b_seggraph_threshold_kapur(pool, rng):
    return (_segbatch3_steps(rng, size=32, noise=0.1),), {"nbins": 64}


_SEGBATCH3_ENTRIES = {
    "graph_cut_binary": _b_seggraph_graph_cut_binary,
    "alpha_expansion": _b_seggraph_alpha_expansion,
    "statistical_region_merging": _b_seggraph_statistical_region_merging,
    "max_tree": _b_seggraph_max_tree,
    "area_opening_attr": _b_seggraph_area_opening_attr,
    "quasi_flat_zones": _b_seggraph_quasi_flat_zones,
    "alpha_tree": _b_seggraph_alpha_tree,
    "hierarchical_watershed": _b_seggraph_hierarchical_watershed,
    "ultrametric_contour_map": _b_seggraph_ultrametric_contour_map,
    "snic_superpixels": _b_seggraph_snic_superpixels,
    "quickshift": _b_seggraph_quickshift,
    "superpixel_quality": _b_seggraph_superpixel_quality,
    "threshold_triangle": _b_seggraph_threshold_triangle,
    "threshold_isodata": _b_seggraph_threshold_isodata,
    "threshold_kittler": _b_seggraph_threshold_kittler,
    "threshold_kapur": _b_seggraph_threshold_kapur,
}
# --- /セグメンテーション 第 3 陣の 16 op ------------------------------------------------- #


_FUZZ_TCAL = {}


def _fuzz_tcal():
    """視触覚の較正の小さな種(60×80・球 R 18 px・接触 a 13 px の合成 3 枚、LUT 2 種、較正パックの npz)を 1 回だけ作る(tacscalib)。"""
    if "lut" not in _FUZZ_TCAL:
        import tempfile
        import tacscalib as TC
        H, W, R, A = 60, 80, 18.0, 13.0
        Ld = np.array([[0.0, 1.0, 1.0], [0.87, -0.5, 1.0], [-0.87, -0.5, 1.0]])
        Ld /= np.linalg.norm(Ld, axis=1, keepdims=True)
        scs = [TC.sphere_normals_known((H, W), c, A, R) for c in ((20.3, 22.6), (38.7, 55.2), (30.1, 40.4))]
        imgs = [np.maximum(s["normals"] @ Ld.T, 0.0) * 60.0 for s in scs]
        rows = np.concatenate([im[s["mask"]] for im, s in zip(imgs, scs)])
        nrm = np.concatenate([s["normals"][s["mask"]] for s in scs])
        pos = np.concatenate([np.argwhere(s["mask"]) for s in scs])
        lut = TC.gradient_lut_build(rows, nrm, 31, positions=pos, image_shape=(H, W), min_rows_poly=6)
        poly = {"bins": np.array(31), "grad_r": lut["coef"][..., 0], "grad_g": lut["coef"][..., 1], "grad_b": lut["coef"][..., 2]}
        tmp = tempfile.mkdtemp(prefix="fuzz_tcal_")
        pack = os.path.join(tmp, "pack.npz")
        z = np.zeros((H, W, 3), np.uint8)
        np.savez(pack, f0=z, imgs=np.stack([z, z]), touch_center=np.array([[22.6, 20.3], [55.2, 38.7]]), touch_radius=np.array([13.0, 13.0]))
        _FUZZ_TCAL.update({"H": H, "W": W, "R": R, "A": A, "scs": scs, "imgs": imgs, "rows": rows, "nrm": nrm, "lut": lut, "poly": poly,
                           "pack": pack, "fit": TC.lights_fit_from_sphere(imgs[:2], [s["normals"] for s in scs[:2]], [s["mask"] for s in scs[:2]])})
    return _FUZZ_TCAL


def _b_tcal_load(pool, rng):
    return (_fuzz_tcal()["pack"], float(rng.uniform(0.01, 0.05)), float(rng.uniform(1.0, 4.0))), {}


def _b_tcal_sphere(pool, rng):
    f = _fuzz_tcal()
    return ((f["H"], f["W"]), (float(rng.uniform(10, 50)), float(rng.uniform(10, 70))), float(rng.uniform(4, 20)), f["R"]), {}


def _b_tcal_fit(pool, rng):
    f = _fuzz_tcal()
    k = int(rng.integers(0, 3))
    return (f["imgs"][k], f["scs"][k]["normals"], f["scs"][k]["mask"]), {}


def _b_tcal_predict(pool, rng):
    f = _fuzz_tcal()
    return (f["scs"][int(rng.integers(0, 3))]["normals"], f["fit"]), {}


def _b_tcal_build(pool, rng):
    f = _fuzz_tcal()
    return (f["rows"], f["nrm"]), {"bins": int(rng.choice([16, 31, 63]))}


def _b_tcal_invert(pool, rng):
    f = _fuzz_tcal()
    k = int(rng.integers(0, 3))
    return (f["imgs"][k], f["lut"], f["scs"][k]["mask"]), {"method": str(rng.choice(["coarse", "exact"]))}


def _b_tcal_error(pool, rng):
    f = _fuzz_tcal()
    return (f["scs"][0]["normals"], f["scs"][int(rng.integers(0, 3))]["normals"]), {}


def _b_tcal_cap(pool, rng):
    f = _fuzz_tcal()
    return ((f["H"], f["W"]), (30.0, 40.0), float(rng.uniform(4, 20)), f["R"], float(rng.uniform(1e-5, 5e-5))), {}


def _b_tcal_sweep(pool, rng):
    f = _fuzz_tcal()
    n = int(rng.integers(3, 9))
    return (np.column_stack([rng.uniform(0, f["H"], n), rng.uniform(0, f["W"], n)]), rng.uniform(1, 10, n), (f["H"], f["W"])), {}


def _b_tcal_poly(pool, rng):
    f = _fuzz_tcal()
    k = int(rng.integers(0, 3))
    return (f["imgs"][k], f["poly"], f["scs"][k]["mask"]), {}


_FUZZ_PT = {}


def _fuzz_pt():
    """ペグ × 触覚の小さな種(パッド・道具・膜 1 枚・Whitney の二点のレンチ・合成 RGB-D)を 1 回だけ作る(pegtactile、numpy だけ)。"""
    if "pad" not in _FUZZ_PT:
        import math as _m
        import pegsim as PS
        import pegtactile as PT
        kp = PS.peg_params()
        pad = PT.pad_params()
        ctx = PT.pad_context(pad)
        th = 3.0 * _m.pi / 180.0
        ww = PT.whitney_wrench(kp, "two_point", th, kp["chamfer"] + PS.two_point_depth(kp, th), 0.3, 0.6, 0.78)
        sy = PS.peg_synthetic_rgbd(kp, tip_xyz=(1.0e-3, 0.5e-3, 0.004), axis=(_m.sin(th), 0.0, _m.cos(th)), width=160, height=120, supersample=2)
        _FUZZ_PT.update({"kp": kp, "pad": pad, "ctx": ctx, "frame": PT.pad_tactile_frame(4.0, (0.2, 0.1), pad, ctx), "ww": ww, "sy": sy,
                         "contour": PT._level_contour(PT.symmetric_peg_shape("square", 96, 30.0, 0.3))})
    return _FUZZ_PT


def _b_pt_pad_params(pool, rng):
    return (), {"grip": float(rng.uniform(3.0, 5.0))}


def _b_pt_pad_context(pool, rng):
    return (_fuzz_pt()["pad"],), {"jitter_px": float(rng.choice([0.0, 0.5]))}


def _b_pt_to_pads(pool, rng):
    return (rng.normal(0, 0.5, 3), rng.normal(0, 3e-3, 3), _fuzz_pt()["pad"]), {}


def _b_pt_to_wrench(pool, rng):
    return (float(rng.uniform(3, 5)), rng.normal(0, 0.3, 2), float(rng.uniform(3, 5)), rng.normal(0, 0.3, 2), _fuzz_pt()["pad"]), {}


def _b_pt_asym(pool, rng):
    return (rng.normal(0, 0.3, 2), rng.normal(0, 0.3, 2)), {}


def _b_pt_marker_disp(pool, rng):
    f = _fuzz_pt()
    return (float(rng.uniform(3, 5)), rng.normal(0, 0.3, 2), f["pad"]), {"ctx": f["ctx"]}


def _b_pt_frame(pool, rng):
    f = _fuzz_pt()
    return (float(rng.uniform(3, 5)), rng.normal(0, 0.3, 2), f["pad"]), {"ctx": f["ctx"]}


def _b_pt_read(pool, rng):
    f = _fuzz_pt()
    return (f["frame"], f["pad"]), {"ctx": f["ctx"]}


def _b_pt_candidates(pool, rng):
    f = _fuzz_pt()
    return (f["kp"], f["ww"]["tip"], f["ww"]["axis"]), {}


def _b_pt_state(pool, rng):
    f = _fuzz_pt()
    w = f["ww"]
    return (f["kp"], w["F"] * float(rng.uniform(0.5, 2.0)), w["M_g"], w["g"], w["tip"], w["axis"]), {"geometry": bool(rng.uniform() < 0.5)}


def _b_pt_two_point(pool, rng):
    f = _fuzz_pt()
    w = f["ww"]
    return (f["kp"], w["F"], w["M_g"], w["g"], w["tip"], w["axis"]), {}


def _b_pt_whitney(pool, rng):
    import math as _m
    f = _fuzz_pt()
    return (f["kp"], str(rng.choice(["one_point", "mouth", "two_point"])), float(rng.uniform(1.0, 5.0)) * _m.pi / 180.0, 6e-3,
            float(rng.uniform(0.1, 1.0)), 0.5), {"fn_mouth": 0.6}


def _b_pt_friction(pool, rng):
    w = _fuzz_pt()["ww"]
    return (w["F"], str(rng.choice(["tip", "mouth", "none"])), None, w["axis"]), {}


def _b_pt_stall(pool, rng):
    return (_fuzz_pt()["kp"], float(rng.uniform(0.0, 0.2)), float(rng.choice([0.3, 0.8]))), {}


def _b_pt_stiffness(pool, rng):
    x = np.linspace(-0.5e-3, 0.5e-3, 21)
    return (x, float(rng.uniform(300, 900)) * x + rng.normal(0, 0.003, x.size)), {}


def _b_pt_deflection(pool, rng):
    f = _fuzz_pt()
    sy = f["sy"]
    return (sy["rgb"], sy["depth"], sy["K"], sy["R_cam_to_world"], -sy["R"].T @ sy["t"], np.zeros(3), f["kp"]["r"]), {"hinge_z": 0.02}


def _b_pt_shape(pool, rng):
    return (str(rng.choice(["circle", "triangle", "square", "hexagon", "keyed"])),), {"size": 64, "radius": 20.0, "ss": 2,
                                                                                     "angle": float(rng.uniform(0, 6.3))}


def _b_pt_symmetry(pool, rng):
    return (_fuzz_pt()["contour"],), {}


def _b_pt_equivariance(pool, rng):
    import pegtactile as PT

    def render(t):
        return PT.symmetric_peg_shape("square", 64, 20.0, 0.3 + t, ss=2)

    def op(img):
        so = PT.symmetry_order_contour(PT._level_contour(img))
        return so["centroid"][0], so["centroid"][1], so["angle"]
    return (render, op, np.array([float(rng.uniform(0.1, 1.5))]), 4, np.array([31.5, 31.5])), {}


def _b_tacsim_pixelwise(pool, rng):
    import tacsim as T
    f = _fuzz_pt()
    pad, ctx = f["pad"], f["ctx"]
    rec = T.membrane_recover(f["frame"]["shading"], ctx["lights"], pad["pitch"], ambient=0.03)
    return (rec["normals"], ctx["X"], ctx["Y"], pad["R"], float(pad["a_grip"]) * float(rng.uniform(0.95, 1.05))), {}


def _b_tacslip_vector(pool, rng):
    import tacslip as S
    import pegtactile as PT
    f = _fuzz_pt()
    pad, ctx = f["pad"], f["ctx"]
    d = PT.pad_marker_displacement(4.0, rng.normal(0, 0.3, 2), pad, ctx)
    model = S.mindlin_model(d["hz"], ctx["X"], ctx["Y"], ctx["kern"], pad["G"], pad["nu"])
    return (model, ctx["pts_flat"], d["u_m"]), {"n_coarse": 11, "n_fine": 5}


_FUZZ_CUT = {}


def _fuzz_cut():
    """食材の切断の小さな種(低い解像度の場面・正面像・刃先方向の像・追跡)を 1 回だけ作る(cutting、numpy + scipy)。"""
    if "sf" not in _FUZZ_CUT:
        import cutting as CT
        sf = CT.cutting_scene("face", 4.0)
        se = CT.cutting_scene("edge", 10.0)
        face = CT.cutting_face_render(sf, 18.0, 12.0, 3.0, noise=0.01, seed=1)
        edge = CT.cutting_edge_render(se, 6.0, 7.0, 0.5, 6.0, noise=0.01, seed=1)
        _FUZZ_CUT.update({"sf": sf, "se": se, "face": face, "edge": edge, "track": CT.knife_edge_track(face, sf["board_row"])})
    return _FUZZ_CUT


def _b_cut_scene(pool, rng):
    return (str(rng.choice(["face", "edge"])),), {"px_per_mm": float(rng.choice([4.0, 6.0]))}


def _b_cut_face_render(pool, rng):
    return (_fuzz_cut()["sf"], float(rng.uniform(5, 25)), float(rng.uniform(5, 30)), float(rng.uniform(-10, 10))), {"noise": 0.01}


def _b_cut_edge_render(pool, rng):
    return (_fuzz_cut()["se"], 6.0, float(rng.uniform(6.1, 9.0)), float(rng.uniform(-2, 2)), 6.0), {}


def _b_cut_none(pool, rng):
    return (), {}


def _b_cut_mjcf(pool, rng):
    return (_fuzz_cut()["sf"], float(rng.uniform(-10, 10))), {}


def _b_cut_track(pool, rng):
    return (_fuzz_cut()["face"],), {"board_row": _fuzz_cut()["sf"]["board_row"]}


def _b_cut_depth(pool, rng):
    f = _fuzz_cut()
    return (f["face"], f["track"], f["sf"]["px_per_mm"], f["sf"]["board_row"]), {}


def _b_cut_thickness(pool, rng):
    f = _fuzz_cut()
    return (f["edge"], f["se"]["px_per_mm"], f["se"]["board_row"]), {"z_band": (10.3, 23.7)}


def _b_cut_roughness(pool, rng):
    f = _fuzz_cut()
    return (f["edge"], f["se"]["px_per_mm"], f["se"]["board_row"], np.array([12.0, 22.0])), {}


def _b_cut_wrist(pool, rng):
    z = rng.uniform(0, 20, 12)
    return (z + rng.uniform(0, 2, 12), z, float(rng.uniform(0.5, 8))), {}


def _b_cut_atkins(pool, rng):
    return (float(rng.uniform(50, 1500)), float(rng.uniform(1, 60))), {"xi": float(rng.uniform(0, 3))}


def _b_cut_ratio(pool, rng):
    return (float(rng.uniform(-30, 30)), float(rng.uniform(-6, 6)), float(rng.uniform(0.5, 8))), {}


def _b_cut_from_track(pool, rng):
    t = np.arange(8.0)
    return (float(rng.uniform(-10, 10)), 4.0 * t * 0.1, 30.0 - 6.0 * t * 0.1), {}


def _b_cut_width(pool, rng):
    return (float(rng.uniform(-10, 10)), float(rng.uniform(0, 30)), 34.0, 24.0), {}


def _b_cut_fit(pool, rng):
    w = np.linspace(0, 34, 12)
    return (0.4 * w / (1 + 0.3 ** 2) + rng.normal(0, 0.05, 12), w, 0.3), {}


def _b_cut_csv(pool, rng):
    p = os.path.join(tempfile.gettempdir(), "chain_fuzz_cut_force.csv")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("deck,Rcforc Data\nTime,X-force,Time,Y-force,Time,Z-force,\n")
        for k in range(6):
            fh.write("%g,0,%g,%g,%g,0,\n" % (0.01 * k, 0.01 * k, -k, 0.01 * k))
    return (p, "CC-BY-NC-4.0"), {}


_FUZZ_DB = {}


def _fuzz_db():
    """ディアボロの小さな種(寸法・小さいカメラ・1 コマ・姿勢・投げの短い軌跡)を 1 回だけ作る(diabolo、numpy + scipy.ndimage)。"""
    if "P" not in _FUZZ_DB:
        import diabolo as DB
        P = DB.diabolo_params()
        cam = DB.diabolo_camera(position=(1.2, 0, 0.6), look_at=(0, 0, 0.6), shape=(120, 160), fovy_deg=16)
        a = np.array([0.94, 0.17, 0.30])
        img = DB.diabolo_render(cam, P, center=[0, 0.005, 0.6], axis=a, phase=0.5)
        sticks = np.array([[0.0, 0.55, 1.0], [0.0, -0.55, 1.0]])
        sph = DB.diabolo_spheroid(sticks[0], sticks[1], P["string_length"])
        x_hang = sph["center"] - np.array([0.0, 0.0, sph["b"]])
        tr = DB.diabolo_simulate(x_hang, [0, 0, 0], "throw", 0.05, 1e-3, P)
        _FUZZ_DB.update({"P": P, "cam": cam, "img": img, "pose": DB.diabolo_axis_from_image(img, cam, P), "sticks": sticks,
                         "sph": sph, "x_hang": x_hang, "traj": tr})
    return _FUZZ_DB


def _b_db_none(pool, rng):
    return (), {}


def _b_db_spheroid(pool, rng):
    gap = float(rng.uniform(0.2, 1.4))
    return (np.array([0.0, gap / 2, 1.0]), np.array([0.0, -gap / 2, 1.0]), 1.45), {}


def _b_db_closest(pool, rng):
    f = _fuzz_db()
    return (f["sph"]["center"] + rng.normal(0, 0.4, 3), f["sph"]), {}


def _b_db_step(pool, rng):
    f = _fuzz_db()
    mode = str(rng.choice(["on_string", "off_string_loose", "flying"]))
    st = {"x": f["x_hang"] + rng.normal(0, 0.02, 3), "v": rng.normal(0, 0.5, 3), "omega": 0.0, "mode": mode}
    return (st, f["sticks"], f["sticks"] + np.array([[0, 0, 0.001], [0, 0, -0.001]]), 1e-3, f["P"]), {
        "plane_rule": str(rng.choice(["paper", "code"])), "rotation": str(rng.choice(["paper", "code"]))}


def _b_db_simulate(pool, rng):
    f = _fuzz_db()
    return (f["x_hang"], np.zeros(3), str(rng.choice(["fixed", "linear_accel", "swing", "throw"])), 0.02, 1e-3, f["P"]), {
        "model": str(rng.choice(["paper", "exact"]))}


def _b_db_states(pool, rng):
    f = _fuzz_db()
    return (f["traj"]["x"], f["traj"]["sticks"], f["P"]), {}


def _b_db_catch(pool, rng):
    f = _fuzz_db()
    st = np.array([[0.0, 0.715, 1.1], [0.0, -0.715, 1.1]])
    return (np.array([0.0, 0.0, 0.9]), np.array([0.0, 0.0, float(rng.uniform(1.0, 4.0))]), st, f["P"]), {"t_max": 2.0, "n_grid": 401}


def _b_db_tension_static(pool, rng):
    return (float(rng.uniform(0.1, 1.4)), _fuzz_db()["P"]), {}


def _b_db_tension_sag(pool, rng):
    f = _fuzz_db()
    return (f["sticks"][0], f["sticks"][1], f["x_hang"] + rng.normal(0, 0.01, 3), f["P"]["mass"]), {}


def _b_db_render(pool, rng):
    f = _fuzz_db()
    return (f["cam"], f["P"]), {"phase": float(rng.uniform(0, 6.28)), "ss": 2}


def _b_db_axis(pool, rng):
    f = _fuzz_db()
    return (f["img"], f["cam"], f["P"]), {}


def _b_db_phase(pool, rng):
    f = _fuzz_db()
    return (f["img"], f["cam"], f["P"], f["pose"]), {}


def _b_db_spin(pool, rng):
    w = float(rng.uniform(20, 700))
    return (np.mod(0.3 + w / 120 * np.arange(5), 2 * np.pi), np.full(5, w * 2e-3), 1 / 120, 2e-3), {}


def _b_db_track(pool, rng):
    f = _fuzz_db()
    return ([f["img"], np.full_like(f["img"], 0.55)], f["cam"], f["P"]), {}


def _b_db_mjcf(pool, rng):
    return (_fuzz_db()["P"],), {"wrap_axle": bool(rng.uniform() < 0.5)}


_FUZZ_TDOME = {}


def _fuzz_tdome():
    """大変形接触の小さな種(半球 R = L = 8 mm の線形解 3 形状、80 px の接触像 1 枚)を 1 回だけ作る(tacdome)。"""
    if "img" not in _FUZZ_TDOME:
        import tacdome as TD
        L, Es = 8e-3, 4e5
        lins = [TD.powerlaw_linear_contact("sphere", L, Es), TD.powerlaw_linear_contact("cone", 1.0, Es),
                TD.powerlaw_linear_contact("punch", L, Es)]
        _FUZZ_TDOME.update({"L": L, "Es": Es, "lins": lins, "pitch": 0.2e-3,
                            "img": TD.dome_contact_image(5e-3, 0.2e-3, 80, footprint=7e-3)})
    return _FUZZ_TDOME


def _b_td_lin(pool, rng):
    k = str(rng.choice(["sphere", "cone", "punch"]))
    return (k, float(rng.uniform(1e-3, 2e-2)) if k != "cone" else float(rng.uniform(0.3, 3.0)), float(rng.uniform(1e5, 1e6))), {}


def _b_td_d(pool, rng):
    return (np.sort(rng.uniform(0.0, 0.85, int(rng.integers(3, 12)))), float(rng.choice([1.0, 1.25, 1.5, 2.0]))), {}


def _b_td_ratio(pool, rng):
    return (np.sort(rng.uniform(0.0, 0.85, int(rng.integers(3, 12)))), float(rng.choice([1.0, 1.5, 2.0, 7.0, np.inf]))), {}


def _b_td_univ(pool, rng):
    return (np.sort(rng.uniform(0.0, 0.85, int(rng.integers(3, 12)))),), {}


def _b_td_fwd(pool, rng):
    f = _fuzz_tdome()
    d = rng.uniform(0.02, 0.7, int(rng.integers(1, 6)))
    return (d * f["L"] if d.size > 1 else float(d[0] * f["L"]), f["L"], f["lins"][int(rng.integers(0, 3))]), {}


def _b_td_inv(pool, rng):
    import tacdome as TD
    f = _fuzz_tdome()
    lin = f["lins"][int(rng.integers(0, 3))]
    a = TD.large_deformation_contact(float(rng.uniform(0.02, 0.7)) * f["L"], f["L"], lin)["a"]
    return (float(a), f["L"], lin), {}


def _b_td_bed(pool, rng):
    f = _fuzz_tdome()
    return (float(rng.uniform(0.02, 0.7)) * f["L"], f["L"], f["lins"][int(rng.integers(0, 3))]), {"n_springs": int(rng.integers(64, 600))}


def _b_td_cyl(pool, rng):
    return (np.sort(rng.uniform(0.0, 0.9, int(rng.integers(3, 12)))),), {}


def _b_td_err(pool, rng):
    return (np.sort(rng.uniform(0.0, 0.85, int(rng.integers(3, 12)))), float(rng.choice([1.0, 2.0, 3.0, np.inf]))), {}


def _b_td_img(pool, rng):
    return (float(rng.uniform(1e-3, 6e-3)), 0.2e-3), {"n": 80, "noise": float(rng.choice([0.0, 0.02])), "seed": int(rng.integers(0, 99))}


def _b_td_c1(pool, rng):
    return (float(rng.choice([1.0, 1.25, 1.5, 2.0, 3.0])),), {"reading": str(rng.choice(["derived", "printed", "memo"]))}


def _b_td_read(pool, rng):
    f = _fuzz_tdome()
    return (f["img"] + rng.normal(0, float(rng.choice([0.0, 0.02])), f["img"].shape), f["pitch"]), {}


_FUZZ_PS = {}


def _fuzz_ps():
    """角ペグの小さな種(正方形と穴、合成の上から見た図、真下のカメラ)を 1 回だけ作る(pegsym、numpy だけ)。"""
    if "peg" not in _FUZZ_PS:
        import pegsym as PSY
        peg = PSY.polygon_peg(4, 5.0e-3, yaw=0.2)["vertices"]
        hole = PSY.polygon_offset(PSY.polygon_peg(4, 5.0e-3, yaw=0.5)["vertices"], 0.2e-3)["vertices"]
        res, size = 0.15e-3, 96
        c = (size - 1) / 2.0
        px = np.stack([c + peg[:, 0] / res, c - peg[:, 1] / res], axis=1)
        pxh = np.stack([c + hole[:, 0] / res, c - hole[:, 1] / res], axis=1)
        img = PSY.polygon_coverage_image(px, size, 2)
        himg = 1.0 - PSY.polygon_coverage_image(pxh, size, 2)
        K = np.array([[300.0, 0, (size - 1) / 2], [0, 300.0, (size - 1) / 2], [0, 0, 1]])
        R = np.diag([1.0, -1.0, -1.0])
        _FUZZ_PS.update({"peg": peg, "hole": hole, "px": px, "img": img, "himg": himg, "K": K, "R": R, "t": np.array([0.0, 0.0, 300.0 * res])})
    return _FUZZ_PS


def _b_ps_peg(pool, rng):
    return (int(rng.choice([3, 4, 6])),), {"yaw": float(rng.uniform(0, 6.28))}


def _b_ps_offset(pool, rng):
    return (_fuzz_ps()["peg"], float(rng.uniform(0.0, 0.5e-3))), {}


def _b_ps_fit(pool, rng):
    f = _fuzz_ps()
    return (f["peg"] + rng.normal(0, 0.2e-3, 2), f["hole"]), {}


def _b_ps_window(pool, rng):
    return (int(rng.choice([3, 4, 6])), 5.0e-3, float(rng.uniform(0.05e-3, 0.4e-3))), {"chamfer": float(rng.uniform(0, 1e-3)),
                                                                                         "mu": float(rng.uniform(0, 0.6))}


def _b_ps_two_point(pool, rng):
    import pegsym as PSY
    peg = PSY.polygon_peg(4, 5.0e-3)["vertices"]
    return (peg, PSY.polygon_offset(peg, 0.2e-3)["vertices"], float(np.radians(rng.uniform(1.0, 6.0)))), {"tilt_dir": float(rng.uniform(0, 1.6))}


def _b_ps_cover(pool, rng):
    return (_fuzz_ps()["px"],), {"size": 96, "ss": 2}


def _b_ps_topview(pool, rng):
    f = _fuzz_ps()
    return (f["img"] * 200.0, f["K"], f["R"], f["t"]), {"extent": 96 * 0.15e-3, "res": 0.15e-3}


def _b_ps_yaw(pool, rng):
    return (_fuzz_ps()["img"],), {"polarity": "bright", "n": 4}


def _b_ps_rel(pool, rng):
    f = _fuzz_ps()
    return (f["img"], f["himg"], 4), {}


def _b_ps_fold(pool, rng):
    return (float(rng.uniform(-20, 20)), int(rng.integers(0, 8))), {}


def _b_ps_plan(pool, rng):
    return (int(rng.integers(0, 8)), float(rng.uniform(0.02, 0.5))), {"order": str(rng.choice(["alternate", "sweep"]))}


def _b_ps_expected(pool, rng):
    return (int(rng.integers(1, 8)), float(rng.uniform(0.02, 0.5))), {}


def _b_ps_spiral(pool, rng):
    c = 0.7e-3
    return (float(rng.uniform(1.0, 2.0)) * c, c, 3.0e-3), {}


def _b_ps_spiral_e(pool, rng):
    import pegsym as PSY
    c = 0.7e-3
    return (PSY.spiral_search_points(1.6 * c, c, 3.0e-3)["points"], c, 2.0e-3), {"grid": 31}


def _b_ps_mjcf(pool, rng):
    f = _fuzz_ps()
    import pegsym as PSY
    return (f["peg"], PSY.polygon_offset(f["peg"], 0.2e-3)["vertices"]), {"chamfer": float(rng.uniform(0, 1e-3))}


_FUZZ_PO = {}
_PO_A, _PO_K = 4.0e-3, np.pi * 4.0e-3 * 1e-6 / 4.0


def _fuzz_po():
    """拭き取りの小さな種(直線の一筆の除去の地図と膜の画像、滞在の地図)を 1 回だけ作る(polish、numpy だけ)。"""
    if "map" not in _FUZZ_PO:
        import polish as PO
        line = np.array([[-0.01, 0.0], [0.01, 0.0]])
        m = PO.preston_removal_map(line, 3.0, _PO_A, _PO_K, shape=(61, 41), res=2e-4, speed=0.01)
        dw = PO.preston_removal_map(line, 3.0, _PO_A, 1.0, shape=(61, 41), res=2e-4, speed=0.01)
        _FUZZ_PO.update({"line": line, "map": m, "dwell": dw, "img": PO.coat_image(m, 1e-6, noise=0.005, seed=0)})
    return _FUZZ_PO


def _b_po_kernel(pool, rng):
    return (float(rng.uniform(1.0, 10.0)), _PO_A, 2e-4), {}


def _b_po_map(pool, rng):
    return (_fuzz_po()["line"], float(rng.uniform(1.0, 6.0)), _PO_A, _PO_K), {"shape": (41, 41), "res": 2e-4, "speed": 0.01,
                                                                                 "method": str(rng.choice(["direct", "fft"]))}


def _b_po_profile(pool, rng):
    return (np.linspace(-5e-3, 5e-3, 21), float(rng.uniform(1.0, 10.0)), _PO_A, 1e-12), {"spin": float(rng.uniform(0, 60)), "speed": 1e-3}


def _b_po_band(pool, rng):
    return (float(rng.uniform(0.5, 10.0)), _PO_A, _PO_K, 1e-6), {}


def _b_po_area(pool, rng):
    return (_PO_A, 0.02, float(rng.uniform(0.2, 3.0)) * _PO_A, int(rng.integers(1, 5))), {}


def _b_po_coat(pool, rng):
    return (_fuzz_po()["map"], 1e-6), {"noise": float(rng.uniform(0, 0.02)), "seed": int(rng.integers(0, 9))}


def _b_po_thick(pool, rng):
    return (_fuzz_po()["img"], 1e-6), {}


def _b_po_cover(pool, rng):
    return (_fuzz_po()["img"], 2e-4), {"coat": 1e-6}


def _b_po_bwp(pool, rng):
    return (_fuzz_po()["img"], float(rng.uniform(0.4, 0.7)), 2e-4), {}


def _b_po_heights(pool, rng):
    f = _fuzz_po()
    zb = rng.normal(0, 1e-8, f["map"].shape)
    return (zb, zb - f["map"] + float(rng.normal(0, 1e-7))), {}


def _b_po_fit(pool, rng):
    f = _fuzz_po()
    return (f["map"] * float(rng.uniform(0.5, 2.0)), f["dwell"]), {}


def _b_po_winkler(pool, rng):
    return (rng.normal(0, 0.2e-6, (16, 16)), 3e4, 1e10, 1e-12, 1.0, float(rng.uniform(1.0, 20.0))), {}


def _b_po_mjcf(pool, rng):
    return (float(rng.uniform(3e-3, 10e-3)),), {"k_z": float(rng.uniform(100.0, 2e4))}


_FUZZ_SC = {}


def _fuzz_sc():
    """粉体のすくいと注ぎの小さな種(山盛りの椀の側面像・楕円の 2 方向・短い流れ・傾いた器)を 1 回だけ作る(scoop、numpy だけ)。"""
    if "w" not in _FUZZ_SC:
        import scoop as SC
        w = SC.scoop_synth_side(40, 16, heap_frac=1.0, phi_deg=30.0, supersample=4)
        st = SC.stream_synth(2000, 1e-3, 8e-3, rows=96, cols=48, n_frames=6, seed=1)
        rows, cols = 60, 110
        yy, xx = np.mgrid[0:rows, 0:cols] + 0.5
        tilt = ((xx - 10) >= 0) & ((xx - 10) <= 90) & ((50 - yy) >= 0) & ((50 - yy) <= np.minimum(20, (xx - 10) * 0.5))
        _FUZZ_SC.update({"w": w, "st": st, "tilt": tilt.astype(float)})
    return _FUZZ_SC


def _b_sc_bowl(pool, rng):
    a = float(rng.uniform(0.01, 0.04))
    return (a, float(rng.uniform(0.2, 1.0)) * a), {"phi_deg": float(rng.uniform(20, 40))}


def _b_sc_synth(pool, rng):
    return (float(rng.uniform(20, 40)), float(rng.uniform(6, 16))), {"heap_frac": float(rng.uniform(0, 1)), "supersample": 2}


def _b_sc_rev(pool, rng):
    return (_fuzz_sc()["w"]["side"], float(rng.uniform(1e-5, 1e-3))), {}


def _b_sc_two(pool, rng):
    s = _fuzz_sc()["w"]["side"]
    return (s, s[:, ::-1].copy(), float(rng.uniform(1e-5, 1e-3))), {}


def _b_sc_read(pool, rng):
    w = _fuzz_sc()["w"]
    return (w["side_above"], w["rim_row"], 40.0, 16.0, w["pitch"]), {}


def _b_sc_count(pool, rng):
    return (float(rng.uniform(1e-7, 1e-4)), float(rng.uniform(1e-4, 3e-3)), float(rng.uniform(0.4, 0.64))), {"density": 2500.0}


def _b_sc_limit(pool, rng):
    return (float(rng.uniform(0.005, 0.05)), 1e-4, float(rng.uniform(1e-4, 3e-3)), 1500.0), {"target_mass": float(rng.uniform(1e-6, 0.05))}


def _b_sc_wedge(pool, rng):
    return (float(rng.uniform(0, 40)), float(rng.uniform(20, 40)), 0.08, float(rng.uniform(0.005, 0.03))), {}


def _b_sc_rate(pool, rng):
    return (float(rng.uniform(0, 40)), float(rng.uniform(1, 30)), float(rng.uniform(20, 40)), 0.08, 0.02, 0.03, 1500.0), {}


def _b_sc_tilted(pool, rng):
    return (_fuzz_sc()["tilt"], 50.0, 10.0, float(rng.uniform(0, 30)), 90.0), {"wall_px": 40.0}


def _b_sc_stream(pool, rng):
    return (float(rng.uniform(200, 3000)), 1e-3, 8e-3), {"rows": 64, "cols": 32, "n_frames": 3, "supersample": 2}


def _b_sc_density(pool, rng):
    return (rng.uniform(0, 0.9, (8, 8)), float(rng.uniform(1, 5))), {}


def _b_sc_flux(pool, rng):
    st = _fuzz_sc()["st"]
    return (st["frames"], st["dt"], st["truth"]["radius_px"]), {"band_rows": [30, 60], "min_valid": 0.0, "c_max": 0.999}


def _b_sc_scoop_mjcf(pool, rng):
    return (int(rng.integers(5, 60)), float(rng.uniform(0.0015, 0.003))), {}


def _b_sc_pour_mjcf(pool, rng):
    return (float(rng.uniform(0.04, 0.08)), float(rng.uniform(0.02, 0.04)), float(rng.uniform(0.008, 0.02)), 0.002), {}


_FUZZ_GD = {}


def _fuzz_gd():
    """粉砕の小さな種(対数正規の粒度分布・合成の粒子画像・短い AE・装置の形の CSV 2 本)を 1 回だけ作る(grind、numpy だけ)。"""
    if "psd" not in _FUZZ_GD:
        import grind as GR
        psd = GR.particle_size_synth(80.0, 0.45)
        im = GR.particle_image_synth(30, 12.0, 0.3, (128, 128), seed=1)
        d = tempfile.gettempdir()
        p_psd = os.path.join(d, "chain_fuzz_gdind_psd.csv")
        with open(p_psd, "w", encoding="utf-8") as fh:
            fh.write("Sample Name,synthetic,,\nDx (50),%.17g,,\nSizeClasses(um),VolumeDensity(%%),q,I\n" % GR.particle_size_dx(psd))
            for e, v in zip(psd["edges"], psd["volume"]):
                fh.write("%.17g,%.17g,0,0\n" % (float(e), float(v)))
        p_ae = os.path.join(d, "chain_fuzz_gdind_ae.csv")
        with open(p_ae, "w", encoding="utf-8") as fh:
            fh.write("".join("h,%d\n" % k for k in range(12)))
            fh.write("".join("%d\n" % v for v in (32768 + np.round(8000 * np.sin(np.arange(2000) / 3.0))).astype(int)))
        _FUZZ_GD.update({"psd": psd, "img": im["image"], "p_psd": p_psd, "p_ae": p_ae,
                         "t": np.repeat([0.8, 1.4, 1.8, 2.6, 4.0, 5.4, 6.6], 3)})
    return _FUZZ_GD


def _b_gd_read(pool, rng):
    return (_fuzz_gd()["p_psd"],), {}


def _b_gd_dx(pool, rng):
    return (_fuzz_gd()["psd"], float(rng.uniform(5, 95))), {}


def _b_gd_over(pool, rng):
    return (_fuzz_gd()["psd"], float(rng.uniform(10, 400))), {}


def _b_gd_synth(pool, rng):
    return (float(rng.uniform(20, 150)), float(rng.uniform(0.2, 0.5))), {}


def _b_pharma_psd(pool, rng):
    """顕微鏡粒径の粒子表と、有効期間内の一行校正表 / valid microscopy tables."""
    # The operator deliberately rejects a loose feature table: every row must
    # correspond to one actual split label and count-interval record.  Build
    # that complete, internally consistent provenance here so the fuzzer tests
    # the op rather than its documented fail-closed boundary.
    import pharmaparticle as psd  # noqa: PLC0415

    nominal_diam = np.array([12.0, 20.0, 35.0]) * float(rng.uniform(0.9, 1.1))
    pixel_area = np.maximum(1, np.rint(np.pi * (nominal_diam / 2.0) ** 2).astype(int))
    labels = np.arange(1, nominal_diam.size + 1, dtype=int)
    # Use the actual integer label areas, including the area-equivalent
    # diameter, rather than a continuous-circle surrogate.
    diam = np.sqrt(4.0 * pixel_area / np.pi)
    upstream_records = {
        "blob_split": np.repeat(labels, pixel_area).reshape(1, -1),
        "blob_count_interval": {"components": {
            "label": labels, "lo": np.ones(labels.size, dtype=int),
            "hi": np.ones(labels.size, dtype=int),
            "status": np.asarray(["determined"] * labels.size),
        }},
    }
    digest = psd._upstream_provenance_digest(upstream_records)
    particles = {"object_id": ["a", "b", "c"], "diameter_px": diam,
                 "area_px2": pixel_area.astype(float), "diameter_unit": "px", "area_unit": "px2",
                 "touches_border": [False, False, False], "split_status": ["isolated"] * labels.size,
                 "component_id": ["component-%d" % label for label in labels],
                 "split_evidence": ["blob_split + blob_count_interval:determined"] * labels.size,
                 "upstream_provenance_hash": [digest] * labels.size,
                 "upstream_component_label": labels, "upstream_split_label": labels,
                 "count_interval_lo": np.ones(labels.size, dtype=int),
                 "count_interval_hi": np.ones(labels.size, dtype=int),
                 "count_determined": [True] * labels.size}
    calibration = {"scale": {"value": 0.0005, "unit": "mm/px", "standard_uncertainty": 0.0000025},
                   "calibrator_id": "FUZZ-SM-1", "calibrated_at": "2026-01-01",
                   "valid_until": "2027-01-01"}
    return (particles, calibration), {"measurement_date": "2026-06-01", "bootstrap_samples": 200,
                                      "seed": 776, "upstream_records": upstream_records}


def _b_gd_energy(pool, rng):
    x1 = float(rng.uniform(200, 800))
    return (x1, x1 * float(rng.uniform(0.05, 0.8))), {"law": ("kick", "bond", "rittinger")[int(rng.integers(0, 3))]}


def _b_gd_lawfit(pool, rng):
    t = _fuzz_gd()["t"]
    return (t, 400.0 * np.exp(-float(rng.uniform(0.1, 0.4)) * t) * np.exp(rng.normal(0, 0.05, t.size))), {}


def _b_gd_first(pool, rng):
    t = np.array([0.8, 1.4, 1.8, 2.6, 4.0, 5.4, 6.6])
    return (t, 0.6 * np.exp(-float(rng.uniform(0.05, 0.3)) * t)), {}


def _b_gd_rep(pool, rng):
    return ({"a": 100 * np.exp(rng.normal(0, 0.05, (3, 7))), "b": 40 * np.exp(rng.normal(0, 0.05, (3, 7)))},), {}


def _b_gd_aeread(pool, rng):
    return (_fuzz_gd()["p_ae"],), {}


def _b_gd_band(pool, rng):
    return (rng.normal(0, 0.01, 20000), 2e6), {"win": 1024}


def _b_gd_corr(pool, rng):
    d = np.sort(rng.uniform(10, 300, 6))
    return (d ** float(rng.uniform(0.5, 2.0)), d), {}


def _b_gd_imsynth(pool, rng):
    return (int(rng.integers(5, 30)), float(rng.uniform(8, 16)), float(rng.uniform(0.2, 0.4))), {"shape": (96, 96), "seed": int(rng.integers(0, 99))}


def _b_gd_imd50(pool, rng):
    return (_fuzz_gd()["img"], float(rng.uniform(0.5, 2.0))), {"basis": ("volume", "number")[int(rng.integers(0, 2))]}



def _b_oz_mm(pool, rng):
    k = int(rng.integers(8, 400))
    phi = float(rng.uniform(0.0, 3.0))
    A = (rng.random((int(rng.integers(1, 12)), k)) - 0.5) * np.exp(phi * rng.standard_normal((1, k)))
    B = (rng.random((k, int(rng.integers(1, 12)))) - 0.5) * np.exp(phi * rng.standard_normal((k, 1)))
    return (A, B), {}


def _b_oz_mm_fixed(pool, rng):
    (A, B), _ = _b_oz_mm(pool, rng)
    if rng.random() < 0.5:
        return (A, B, int(rng.integers(1, 17))), {}
    return (A, B, int(rng.integers(2, 21)), "ozaki2"), {}


def _b_oz_bound(pool, rng):
    (A, B), _ = _b_oz_mm(pool, rng)
    return (A, B, int(rng.integers(1, 17))), {}


def _b_oz_pts(pool, rng):
    n = int(rng.integers(3, 2000))
    P = rng.normal(0, float(rng.uniform(0.01, 10.0)), (n, 3)) + rng.normal(0, 1000.0, 3)
    th = float(rng.uniform(-np.pi, np.pi))
    R = np.array([[np.cos(th), -np.sin(th), 0.0], [np.sin(th), np.cos(th), 0.0], [0.0, 0.0, 1.0]])
    return (P, P @ R.T + rng.normal(0, 1.0, 3)), {}


_FUZZ_SW = {}
_SW_CYL = (0.3, 0.1, 0.6)


def _fuzz_sw():
    """群れの小さな種(ポテンシャル流の速度場と、粒子を運んだ俯瞰の 3 コマ)を 1 回だけ作る(swarmflow、numpy + scipy)。"""
    if "field" not in _FUZZ_SW:
        import swarmflow as SW
        x, y = np.linspace(-2.0, 2.0, 41), np.linspace(1.5, -1.5, 31)
        rng = np.random.default_rng(0)
        p = np.column_stack([rng.uniform(-2.2, 2.2, 500), rng.uniform(-1.6, 1.6, 500)])
        p = p[np.hypot(p[:, 0] - _SW_CYL[0], p[:, 1] - _SW_CYL[1]) > _SW_CYL[2]]
        frames = []
        for _ in range(3):
            frames.append(SW.swarm_render_overhead(p, (150, 200), 0.02, diameter_px=2.5))
            r = SW.potential_flow_cylinder(p[:, 0], p[:, 1], _SW_CYL, 1.0)
            p = p + 0.02 * np.column_stack([np.nan_to_num(r["u"]), np.nan_to_num(r["v"])])
        _FUZZ_SW.update({"field": SW.potential_flow_cylinder(x, y, _SW_CYL, 1.0, grid=True), "frames": frames, "pts": p, "x": x, "y": y})
    return _FUZZ_SW


def _b_sw_kernel(pool, rng):
    return (np.linspace(0.0, 2.0, 41), float(rng.uniform(0.3, 1.0))), {"dim": int(rng.integers(1, 4)), "derivative": bool(rng.integers(0, 2))}


def _b_sw_density(pool, rng):
    return (_fuzz_sw()["pts"], float(rng.uniform(0.1, 0.3))), {"c": float(rng.uniform(5.0, 20.0))}


def _b_sw_sim(pool, rng):
    return (), {"obstacle": (0.0, 0.0, 0.4) if rng.integers(0, 2) else None, "box": (2.4, 1.6), "spacing": 0.15, "t_warm": 0.05,
                "n_frames": 2, "frame_dt": 0.02, "seed": int(rng.integers(0, 9))}


def _b_sw_render(pool, rng):
    return (_fuzz_sw()["pts"], (60, 80), float(rng.uniform(0.03, 0.08))), {"diameter_px": float(rng.uniform(2.0, 4.0))}


def _b_sw_tracks(pool, rng):
    return (_fuzz_sw()["frames"], 0.02, 0.02), {}


def _b_sw_piv(pool, rng):
    return (_fuzz_sw()["frames"], 0.02, 0.02), {"window": int(rng.choice([16, 24, 32]))}


def _b_sw_pf(pool, rng):
    f = _fuzz_sw()
    return (f["x"], f["y"], (float(rng.uniform(-0.5, 0.5)), 0.0, float(rng.uniform(0.2, 0.8)))), {"grid": True}


def _b_sw_field(pool, rng):
    f = dict(_fuzz_sw()["field"])
    f["u"] = f["u"] + rng.normal(0, 0.02, f["u"].shape)
    return (f,), {}


def _b_sw_ritter(pool, rng):
    return (np.linspace(-1.0, 1.0, 101), float(rng.uniform(0.05, 0.5)), float(rng.uniform(0.05, 0.2))), {}


def _b_sw_dam(pool, rng):
    return (), {"n_particles": int(rng.integers(40, 80)), "t_end": float(rng.uniform(0.02, 0.06)), "n_out": 2}


def _b_ds_profile(pool, rng):
    return (float(rng.uniform(1.0, 20.0)), float(rng.uniform(20.0, 150.0))), {"n_steps": 200}


def _b_ds_points(pool, rng):
    """滴の輪郭(円、接触角 40〜140°)と台の行。"""
    e = np.radians(float(rng.uniform(40.0, 140.0)))
    t = np.linspace(-e, e, 200)
    return np.column_stack([300.0 - 100.0 * (np.cos(t) - np.cos(e)), 200.0 + 100.0 * np.sin(t)])


def _b_ds_fit(pool, rng):
    return (_b_ds_points(pool, rng), 300.0, 0.01), {}


def _b_ds_angles(pool, rng):
    return (_b_ds_points(pool, rng), 300.0), {}


def _b_ds_base(pool, rng):
    t = np.radians(np.linspace(-60.0, 60.0, 200))
    up, col = 100.0 * (np.cos(t) - 0.5), 200.0 + 100.0 * np.sin(t)
    return (np.vstack([np.column_stack([300.0 - up, col]), np.column_stack([300.0 + up, col])[::-1]]),), {}


def _b_bos(pool, rng):
    """点の背景と、中央の温かい所の密度。計測にも同じ形で渡せる(ゆがみの無い 2 枚)。"""
    r, c = np.mgrid[0:48, 0:48] - 24.0
    import pivops
    a = np.asarray(pivops.piv_synth_particles((48, 48), density=0.08, diameter_px=2.5, seed=int(rng.integers(1000)))[0])
    return a, 1.2 - 0.1 * np.exp(-(r ** 2 + c ** 2) / 98.0)


def _b_bos_synth(pool, rng):
    a, rho = _b_bos(pool, rng)
    return (a, rho, 1e-3, 0.05, 0.5, 1e-3), {}


def _b_bos_measure(pool, rng):
    import bos
    a, rho = _b_bos(pool, rng)
    return (a, bos.bos_synth(a, rho, 1e-3, 0.05, 0.5, 1e-3)["image"], 1e-3, 0.05, 0.5, 1e-3), {}


def _b_bos_temp(pool, rng):
    return (rng.uniform(280.0, 330.0, (16, 16)),), {}


def _b_smoke(nd, n):
    """やわらかい煙の塊(幅 = 升 6〜8 個の約 1/3)を、弱い一様な流れで少し運ぶ。"""
    def build(pool, rng):
        import scalartransport
        c = scalartransport.gaussian_puff((n,) * nd, 0.01, (0.005 * (n - 1),) * nd, 0.04)
        return (c, tuple(rng.uniform(-0.01, 0.01, nd)), 1e-5, 0.01, 0.5), {"boundary": "open", "n_frames": 2}
    return build


def _b_puff(pool, rng):
    return ((24, 24), 0.01, (0.12, 0.12), float(rng.uniform(0.01, 0.04))), {}


def _b_grow(pool, rng):
    return ([["turning", "scratch"], ["painted", "peel"], "hairline"][int(rng.integers(3))], (48, 48), 8.0), {}


def _b_surface_image(pool, rng):
    import surfacegrow
    return (surfacegrow.grow_surface(["polish", "rust"], (48, 48), 8.0, seed=int(rng.integers(99))),), {}


def _b_shallow(pool, rng):
    """浅い水の上の、なだらかな盛り上がり(波の長さは水深の 20 倍ほど)。"""
    r, c = np.mgrid[0:16, 0:16] - 7.5
    return (0.02 + 0.005 * np.exp(-(r ** 2 + c ** 2) / float(rng.uniform(16.0, 30.0))), 0.05, 0.3), {"n_frames": 2}


def _b_thacker(pool, rng):
    return ((24, 24), 0.125, float(rng.uniform(0.1, 2.0)), 0.1, 1.0, 0.3), {}


def _b_sep_scene(rng):
    """床の上の柱 1 本と、上から見る 1 台のカメラ。"""
    cam = dict(fx=60.0, fy=60.0, cx=23.5, cy=17.5, width=48, height=36, R=np.diag([1.0, -1.0, -1.0]),
               t_mm=[0.0, 0.0, 2500.0])
    return cam, {"capsules": [((0.0, 0.0, 0.0), (0.0, 0.0, 600.0), float(rng.uniform(80.0, 150.0)))]}


def _b_sep_check(pool, rng):
    import separation
    cam, robot = _b_sep_scene(rng)
    depth = separation.depth_image(cam, capsules=robot["capsules"], floor_z_mm=0.0)
    return ([dict(cam, depth_mm=depth)], robot), dict(
        bounds_mm=[[-600, -600, 0], [600, 600, 900]], voxel_mm=100.0, smallest_object_mm=300.0, max_range_mm=None,
        human_speed_mm_s=1500.0, robot_speed_mm_s=250.0, reaction_s=0.05, stop_time_s=0.1, stop_distance_mm=15.0,
        intrusion_mm=0.0, depth_sd_mm=2.0, robot_pose_error_mm=1.0, calibration_error_mm=1.0, floor_z_mm=0.0)


def _b_sep_picture(pool, rng):
    import separation
    args, kw = _b_sep_check(pool, rng)
    return (separation.separation_check(*args, **kw), args[1]), {"pixels": 64}


def _b_sep_noise(pool, rng):
    return (1500.0 + rng.normal(0.0, 3.0, (12, 16, 20)),), {}


def _b_sep_depth(pool, rng):
    cam, robot = _b_sep_scene(rng)
    return (cam,), {"capsules": robot["capsules"], "floor_z_mm": 0.0}


def _b_lv_drain(pool, rng):
    return (np.linspace(0.0, 30.0, 16), float(rng.uniform(0.1, 0.5)), 1e-4, 0.01), {}


def _b_lv_pour(pool, rng):
    return (np.linspace(0.0, 10.0, 11), 0.3, 0.1, 0.1, 0.06, float(rng.uniform(1.0, 6.0))), {"max_step_s": 0.05}


def _b_lv_modes(pool, rng):
    return (float(rng.uniform(0.02, 0.5)),), {"length_m": 0.5}


def _b_lv_fit(pool, rng):
    t = np.arange(200) * 0.02
    return (0.01 * np.exp(-0.1 * t) * np.cos(2 * np.pi * t / float(rng.uniform(0.6, 1.2))), 0.02), {}


_FUZZ_PX = {}


def _fuzz_px():
    """小さな種(Si と岩塩の相、192×192 の Si の環、積分したプロファイル、2 相の辞書)を 1 回だけ作る(pxrd、numpy + scipy)。"""
    if "si" not in _FUZZ_PX:
        import pxrd as PX
        si = PX.cubic_prototype("diamond", 5.431109, ["Si"], name="Si")
        na = PX.cubic_prototype("rocksalt", 5.6402, ["Na", "Cl"], name="NaCl")
        geom = {"cx": 95.3, "cy": 97.1, "distance": 40.0, "pixel": 0.2, "wavelength": 0.5}
        im = PX.debye_ring_image([si, na], [0.6, 0.4], geom, shape=(192, 192), counts=2e4, seed=1)
        p = PX.azimuthal_integrate(im["image"], geom, polarization=0.0)
        ok = np.isfinite(p["intensity"]) & (p["count"] > 0.1 * np.nanmax(p["count"]))
        x, y, s = p["two_theta"][ok], p["intensity"][ok], p["sigma"][ok]
        dic = PX.phase_dictionary([si, na], x, 0.5, instrumental_fwhm=0.25)
        fit = PX.phase_fractions(x, y, dic, sigma=s)
        _FUZZ_PX.update({"si": si, "na": na, "geom": geom, "img": im["image"], "x": x, "y": y, "dic": dic, "fit": fit,
                         "d": PX.powder_reflections(si, 0.5, 40.0)["d"],
                         "cif": ("data_t\n_cell_length_a 4.05\n_cell_length_b 4.05\n_cell_length_c 4.05\n"
                                 "_cell_angle_alpha 90\n_cell_angle_beta 90\n_cell_angle_gamma 90\nloop_\n"
                                 "_space_group_symop_operation_xyz\nx,y,z\nx,1/2+y,1/2+z\n1/2+x,y,1/2+z\n1/2+x,1/2+y,z\n"
                                 "loop_\n_atom_site_label\n_atom_site_fract_x\n_atom_site_fract_y\n_atom_site_fract_z\n"
                                 "Al1 0 0 0\n")})
    return _FUZZ_PX


def _b_px_cif(pool, rng):
    return (_fuzz_px()["cif"],), {}


def _b_px_proto(pool, rng):
    k = ("fcc", "bcc", "diamond", "sc")[int(rng.integers(0, 4))]
    return (k, float(rng.uniform(3.0, 6.0)), ["Cu" if k != "diamond" else "Si"]), {}


def _b_px_refl(pool, rng):
    return (_fuzz_px()["si"], float(rng.uniform(0.4, 1.6))), {"two_theta_max": float(rng.uniform(30, 120))}


def _b_px_scherrer(pool, rng):
    return (float(rng.uniform(0.1, 1.0)), float(rng.uniform(10, 120)), float(rng.uniform(0.5, 1.6))), {}


def _b_px_ring(pool, rng):
    f = _fuzz_px()
    w = rng.uniform(0.1, 1.0, 2)
    return ([f["si"], f["na"]], w, f["geom"]), {"shape": (96, 96), "seed": int(rng.integers(0, 99))}


def _b_px_tth(pool, rng):
    return ((int(rng.integers(16, 80)), int(rng.integers(16, 80))), dict(_fuzz_px()["geom"], tilt=float(rng.uniform(-8, 8)))), {}


def _b_px_calib(pool, rng):
    f = _fuzz_px()
    return (f["img"], f["d"], {"pixel": 0.2, "wavelength": 0.5}), {"n_azimuth": int(rng.integers(60, 120))}


def _b_px_integ(pool, rng):
    f = _fuzz_px()
    return (f["img"], f["geom"]), {"n_bins": int(rng.integers(100, 600))}


def _b_px_peaks(pool, rng):
    f = _fuzz_px()
    return (f["x"], f["y"]), {"min_snr": float(rng.uniform(4, 10))}


def _b_px_index(pool, rng):
    a = float(rng.uniform(3.5, 6.5))
    N = np.array([3, 4, 8, 11, 12, 16])
    lam = 0.5
    tt = 2 * np.degrees(np.arctan2(lam * np.sqrt(N) / (2 * a), np.sqrt(1 - (lam * np.sqrt(N) / (2 * a)) ** 2)))
    return (tt, lam), {}


def _b_px_dict(pool, rng):
    f = _fuzz_px()
    return ([f["si"], f["na"]], f["x"], 0.5), {"size": float(rng.uniform(100, 1000))}


def _b_px_frac(pool, rng):
    f = _fuzz_px()
    return (f["x"], f["y"], f["dic"]), {"background_order": int(rng.integers(0, 6))}


def _b_px_unexp(pool, rng):
    return (_fuzz_px()["fit"],), {"min_snr": float(rng.uniform(4, 10))}


def _b_px_peel(pool, rng):
    f = _fuzz_px()
    return (f["x"], f["y"], f["dic"]), {"min_gain": float(rng.uniform(0.0, 0.2))}


_FUZZ_DU = {}


def _fuzz_du():
    """含量の CV の小さな種(対数正規の粒径の標本・装置の区間の粒度分布・Bond 則の D63(t))を 1 回だけ作る(doseunif、numpy だけ)。"""
    if "psd" not in _FUZZ_DU:
        import grind as GR
        r = np.random.default_rng(3)
        t = np.array([0.0, 5.0, 10.0, 20.0, 40.0])
        d63 = np.array([GR.comminution_energy(400.0, law="bond", energy=0.004 * x)["x_product"] for x in t])
        _FUZZ_DU.update({"psd": GR.particle_size_synth(60.0, 0.45), "sample": np.exp(r.normal(np.log(20.0), 0.35, 300)), "t": t, "d63": d63})
    return _FUZZ_DU


def _b_du_logn(pool, rng):
    return (float(rng.uniform(5, 80)), float(rng.uniform(0.2, 0.6)), float(rng.uniform(0.01, 5.0)), float(rng.uniform(1.0, 3.0))), \
        {"basis": ("number", "volume")[int(rng.integers(0, 2))]}


def _b_du_sizes(pool, rng):
    f = _fuzz_du()
    src = f["psd"] if rng.integers(0, 2) else f["sample"]
    return (src, float(rng.uniform(0.05, 5.0)), float(rng.uniform(1.0, 3.0))), ({"n_boot": 60} if isinstance(src, np.ndarray) else {})


def _b_du_time(pool, rng):
    f = _fuzz_du()
    return (f["t"], f["d63"] * np.exp(rng.normal(0, 0.03, f["t"].size)), float(rng.uniform(1.0, 20.0)), float(rng.uniform(1.0, 3.0))), \
        {"n_mc": 2000}


_FUZZ_CT = {}


def _ct_reads(pad, V, H, Ly, Lz=18e-3):
    import pegtactile as PT
    F = np.array([0.0, -H, V])
    M = np.cross([0.0, Ly, -Lz], F)
    L = PT.peg_wrench_to_pad_loads(-F, -M, pad)
    return tuple({"P": L[k]["P"], "q": L[k]["q"], "torsion": L[k]["torsion"]} for k in ("R", "L"))


def _fuzz_ct():
    """包丁 × 触覚の小さな種(パッドの表・閉形式の 2 パッドの読み 6 コマ・切っている幅)を 1 回だけ作る(cuttouch、numpy だけ)。"""
    if "pad" not in _FUZZ_CT:
        import cuttouch as CT
        import pegtactile as PT
        pad = PT.pad_params()
        w = np.array([4.0, 10.0, 18.0, 26.0, 34.0, 34.0])
        loads = [CT.knife_load_from_pads(*_ct_reads(pad, 0.06 * x, 0.004 * x, 1e-3), pad, 18e-3) for x in w]
        _FUZZ_CT.update({"pad": pad, "loads": loads, "w": w})
    return _FUZZ_CT


def _b_ct_torsion(pool, rng):
    f = _fuzz_ct()
    return (float(rng.uniform(-4e-3, 4e-3)), float(rng.uniform(3.0, 5.0)), f["pad"]), {}


def _b_ct_load(pool, rng):
    f = _fuzz_ct()
    rR, rL = _ct_reads(f["pad"], float(rng.uniform(0.5, 2.0)), float(rng.uniform(0.0, 0.2)), float(rng.uniform(-2e-3, 3e-3)))
    return (rR, rL, f["pad"], 18e-3), {"edge_slope": float(rng.uniform(0.0, 0.1))}


def _b_ct_tough(pool, rng):
    f = _fuzz_ct()
    return (f["loads"], f["w"]), {}


_FUZZ_RS = {}
_RS_WHEEL = {"r": 0.15, "b": 0.12}


def _fuzz_rs():
    """小さな種(滑りの観測 80 点、分位点回帰と GP の模型、20 × 20 の丘の DTM とその上の経路、地面の模様のコマ)を 1 回だけ作る。"""
    if "qr" not in _FUZZ_RS:
        import roverslip as RS
        rng = np.random.default_rng(0)
        x = rng.uniform(-15, 20, 80)
        y = 0.002 * np.maximum(x, 0) ** 2 + 0.005 * x + rng.normal(0, 0.02 + 0.003 * np.abs(x))
        qr = RS.slip_quantile_fit(x, y)
        gp = RS.slip_gp_fit(x, y)
        i, j = np.mgrid[0:20, 0:20]
        Z = 1.5 * np.exp(-((i - 10) ** 2 + (j - 9) ** 2) / 30.0)
        cm = RS.cvar_cost_map(Z, 1.0, qr, alpha=0.9, extrapolate=True)
        pth = RS.risk_aware_path(cm, (1, 1), (18, 18))["path"]
        ii, jj = np.mgrid[0:24, 0:24].astype(float)
        frames = np.array([np.sin(0.4 * (jj + 1.3 * t)) + np.cos(0.3 * (ii + 0.2 * t)) + 0.5 * np.sin(0.21 * (ii + jj + 1.5 * t))
                           for t in range(4)])
        _FUZZ_RS.update({"x": x, "y": y, "qr": qr, "gp": gp, "Z": Z, "cm": cm, "path": pth, "frames": frames})
    return _FUZZ_RS


def _b_rs_pressure(pool, rng):
    return (rng.uniform(0, 0.05, int(rng.integers(3, 20))), float(rng.uniform(0.05, 0.3)), "dry_sand"), {}


def _b_rs_bsink(pool, rng):
    return (float(rng.uniform(5, 200)), dict(_RS_WHEEL), ("dry_sand", "mars_simulant_m90")[int(rng.integers(0, 2))]), \
        {"form": ("classic", "parabolic")[int(rng.integers(0, 2))]}


def _b_rs_forces(pool, rng):
    return (rng.uniform(0.001, 0.05, 5), rng.uniform(-0.5, 0.9, 5), dict(_RS_WHEEL), "mars_simulant_m90"), {}


def _b_rs_sink(pool, rng):
    return (rng.uniform(5, 80, 4), dict(_RS_WHEEL), "dry_sand"), {"slip": float(rng.uniform(0, 0.6))}


def _b_rs_trac(pool, rng):
    return (float(rng.uniform(10, 80)), dict(_RS_WHEEL), "mars_simulant_m90"), {"slips": np.linspace(0, 0.8, 9)}


def _b_rs_slope(pool, rng):
    return (np.sort(rng.uniform(-15, 30, 6)), dict(_RS_WHEEL), "dry_sand", float(rng.uniform(20, 80))), {}


def _b_rs_track(pool, rng):
    return (_fuzz_rs()["frames"],), {"pixel_size": float(rng.uniform(0.001, 0.01))}


def _b_rs_odo(pool, rng):
    n = int(rng.integers(4, 12))
    ang = np.cumsum(rng.uniform(0.02, 0.1, n))
    return (0.15 * ang * (1 - rng.uniform(0, 0.6)), ang, 0.15), {"window": int(rng.integers(1, n - 1))}


def _b_rs_gp(pool, rng):
    f = _fuzz_rs()
    k = rng.choice(f["x"].size, int(rng.integers(20, 60)), replace=False)
    return (f["x"][k], f["y"][k]), {}


def _b_rs_qr(pool, rng):
    f = _fuzz_rs()
    k = rng.choice(f["x"].size, int(rng.integers(40, 80)), replace=False)
    return (f["x"][k], f["y"][k]), {"calibrate": float(rng.choice([0.0, 0.25]))}


def _b_rs_pred(pool, rng):
    f = _fuzz_rs()
    return (f[("qr", "gp")[int(rng.integers(0, 2))]], rng.uniform(-20, 25, 7)), {}


def _b_rs_cvar(pool, rng):
    f = _fuzz_rs()
    return (f[("qr", "gp")[int(rng.integers(0, 2))]], rng.uniform(-20, 25, 7), float(rng.uniform(0, 0.95))), \
        {"sign": float(rng.choice([1.0, -1.0]))}


def _b_rs_costmap(pool, rng):
    f = _fuzz_rs()
    return (f["Z"], float(rng.uniform(0.5, 2.0)), f["qr"]), {"alpha": float(rng.uniform(0, 0.95))}


def _b_rs_path(pool, rng):
    f = _fuzz_rs()
    return (f["cm"], (int(rng.integers(0, 20)), int(rng.integers(0, 20))), (int(rng.integers(0, 20)), int(rng.integers(0, 20)))), {}


def _b_rs_risk(pool, rng):
    f = _fuzz_rs()
    return (f["path"], f["Z"], 1.0, f["qr"]), {"alpha": float(rng.uniform(0, 0.95))}


# --- 小惑星の表面の重力(polygrav、2026-10-25): 閉じた楕円体の多面体を軸ごとに伸ばし、観測点と切る平面を振る --- #
def _pg_body(rng):
    import ops3d
    V, F = ops3d.get("geodesic_dome")(int(rng.integers(1, 4)), radius=float(rng.uniform(20.0, 200.0)))
    return np.asarray(V, float) * rng.uniform(0.5, 2.0, 3), np.asarray(F)


def _b_pg_gravity(pool, rng):
    V, F = _pg_body(rng)
    P = rng.normal(0.0, 1.0, (int(rng.integers(1, 12)), 3)) * float(np.abs(V).max()) * rng.uniform(0.2, 3.0)
    return ((V, F), P), {"density": float(rng.uniform(500.0, 8000.0)), "omega": float(rng.choice([0.0, 1.4e-4]))}


def _b_pg_clip(pool, rng):
    V, F = _pg_body(rng)
    n = rng.normal(0.0, 1.0, 3)
    return ((V, F), V.mean(axis=0) + rng.uniform(-0.3, 0.3, 3) * np.abs(V).max(axis=0), n), {}


# --- EMVA 1288(2026-10-13): 規格の残りの式・General・前処理の閉形式。露光段の列は線形なカメラから作る --- #
def _emva_linear_series():
    mp = np.concatenate([np.geomspace(1.0, 200.0, 12), np.linspace(0.0, 4.0e4, 31)[1:]])
    mu = 64.0 + 0.1125 * mp                                   # K = 0.25 DN/e⁻、η = 0.45
    var = 2.33 + 0.25 * 0.1125 * mp
    return mp, mu, var


def _b_emva_highpass(pool, rng):
    return (100.0 + rng.standard_normal((32, 40)),), {}


def _b_emva_spectrogram(pool, rng):
    return (rng.standard_normal((16, 32)),), {"band": (0.1, 0.2)}


def _b_emva_total_snr(pool, rng):
    return (np.linspace(1.0, 1e4, 20), 0.6, 3.0, 0.5, 2.0, 0.01), {}


def _b_emva_exposure_for_snr(pool, rng):
    return (np.linspace(0.5, 100.0, 20), 0.6, 3.0, 0.5), {}


def _b_emva_photon_exposure(pool, rng):
    return (np.linspace(0.0, 10.0, 8), 12.0, 1.0, 0.53), {}


def _b_emva_bspline_regression(pool, rng):
    x = np.sort(rng.uniform(0.0, 10.0, 40))
    return (x, np.sin(x)), {"n_intervals": 6}


def _b_emva_ptc_linearity_check(pool, rng):
    mp, mu, var = _emva_linear_series()
    return (mu, var + 0.01 * rng.standard_normal(mu.size), 64.0, 2.33, float(mu[-1]) * 1.02), {}


def _b_emva_noise_whiteness(pool, rng):
    return (rng.normal(100.0, 2.0, (32, 32)), rng.normal(100.0, 2.0, (32, 32))), {}


def _b_emva_filter_distortion(pool, rng):
    return (np.full((3, 3), 1.0 / 9.0),), {}


def _b_emva_general_sensitivity(pool, rng):
    mp, mu, var = _emva_linear_series()
    return (mp, mu, var, 64.0, 2.33, 4.0e4), {"n_intervals": 6}


def _b_emva_general_nonuniformity(pool, rng):
    fixed = 3.0 * np.random.default_rng(7).standard_normal((32, 32))
    dark = 10.0 + rng.standard_normal((4, 32, 32))
    bright = 200.0 + fixed + rng.standard_normal((4, 32, 32))
    return (dark, bright, 0.1, 1900.0, 0.1), {}


def _b_emva_general_relative_qe(pool, rng):
    mp, mu, var = _emva_linear_series()
    mps = np.array([1.0e4, 2.0e4])
    return (mp, mu, 64.0, 64.0 + 0.1125 * mps * np.array([1.0, 0.7]), mps, 0), {}


def _b_dualxray(kind):
    """エネルギー弁別 X 線(dualxray、2026-10-15)の op に**本物の入力**を渡す。

    ★宣言 in の ``pairs`` / ``images`` をプールから拾うと、乱数の pairs はエネルギーが単調増加でなく、
    乱数の images はチャネルの数(2)と合わず、どちらも fail-closed で拒否される —— 走ったことには
    なるが一度も計算しない。管のスペクトルと、既定のチャネルで撮った計数像を builder で作る。
    """
    def build(pool, rng):
        import dualxray as _dx
        kv = float(rng.integers(50, 121))
        spec = _dx.xray_tube_spectrum(kv)
        if kind == "spectrum":
            return ([spec], {})
        if kind == "two_spectra":
            return ([_dx.xray_tube_spectrum(kv), _dx.xray_tube_spectrum(kv + 60.0)], {})
        t = rng.uniform(0.0, 0.5, size=(2, 16, 16)) * np.array([10.0, 0.3])[:, None, None]
        if kind == "thickness":
            return ([t], {"materials_list": ["WATER", "AL"]})
        if kind == "signal3":
            # ★2026-10-18: 窓 3 つ + 厚さ 0 から始まる勾配。窓の番号(low / high)のノブは窓が 3 つないと
            #   どの値も同じ 2 窓を指し、min_log(素通しに近い画素を拒否する下限)は L が 0.01〜0.04 の画素が
            #   無いと効かない —— 効く入力を渡す(効かないノブを台帳に載せない)。
            #   窓は 120 kV で 20 / 40 / 60 keV(隣り合う狭い窓 20〜35 / 35〜55 では Cr と Mn の R が逆転し、
            #   effective_z_map が単調でないとして拒否する —— それは op の正しい拒否で、ノブの検査にならない)。
            ch3 = _dx.photon_counting_channels(_dx.xray_tube_spectrum(120.0), (20.0, 40.0, 60.0))
            t3 = np.zeros((2, 16, 16))
            t3[0] = np.linspace(0.0, 6.0, 16)[None, :] ** 2 / 6.0       # 水 0〜6 cm(先頭の列は L がほぼ 0)
            t3[1] = np.linspace(0.0, 0.3, 16)[:, None]
            sig3 = _dx.xray_channel_projection(t3, ["WATER", "AL"], ch3, 1e5, seed=int(rng.integers(0, 1000)))
            return ([sig3], {"channels": ch3})
        sig = _dx.xray_channel_projection(t, ["WATER", "AL"], None, 1e5, seed=int(rng.integers(0, 1000)))
        return ([sig], {})
    return build
# --- 作物と雑草(cropweed、2026-10-18): 植物の色指標・超画素の特徴・Fisher 判別・被度の段階 --------- #
# 種は共有の乱数列を引かない(rng 引数は使わず、固定の種の生成器を各自で持つ)。汎用の (2, 2, 3) の
# rgbimage は全画素が黒で、色度が 1 画素も決まらず fail-closed で拒否されるので、緑の葉・土・水と、
# 明るさが dark_floor の半分と倍の間にある暗い画素を混ぜた小さな圃場を組む(ノブ dark_floor が効く)。
def _cropweed_field(size=24):
    g = np.random.default_rng(20261018)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float64)
    leaf = 0.5 + 0.5 * np.sin(0.9 * xx + 0.3 * yy)                  # 縞 = 葉の向き
    rgb = np.empty((size, size, 3))
    rgb[..., 0] = 0.20 + 0.10 * leaf
    rgb[..., 1] = 0.35 + 0.30 * leaf
    rgb[..., 2] = 0.15 + 0.05 * leaf
    soil = (xx - size * 0.7) ** 2 + (yy - size * 0.3) ** 2 < (size * 0.18) ** 2
    rgb[soil] = (0.45, 0.38, 0.30)
    rgb += g.normal(0.0, 0.01, rgb.shape)
    rgb[size - 3:, :4] = (0.012, 0.018, 0.012)                        # 明るさ 0.014 < 0.02
    rgb[size - 3:, 4:8] = (0.025, 0.035, 0.024)                       # 明るさ 0.028: 0.02 と 0.04 の間
    return np.clip(rgb, 0.0, 1.0)


def _b_cropweed_plant_color_index(pool, rng):
    return (_cropweed_field(),), {"index": "exg", "dark_floor": 0.02}


def _b_cropweed_superpixel_features(pool, rng):
    size = 24
    rgb = _cropweed_field(size)
    yy, xx = np.mgrid[0:size, 0:size]
    lab = (yy // 6) * 4 + (xx // 6) + 1
    lab[0, 0:5] = 17                                                  # 5 画素の小領域: min_size 4 は残し 8 は落とす
    return (rgb, lab.astype(np.int64)), {"dark_floor": 0.02, "texture_sigma": 1.0, "min_size": 4}


def _cropweed_two_class():
    g = np.random.default_rng(20261019)
    X0 = g.normal(0.0, 1.0, (20, 3))
    X1 = g.normal(0.0, 1.0, (20, 3)) + np.array([1.5, -0.5, 0.8])
    X = np.vstack([X0, X1])
    y = np.r_[np.zeros(20), np.ones(20)]
    return X, y


def _b_cropweed_fisher_lda_fit(pool, rng):
    X, y = _cropweed_two_class()
    return (X, y), {"ridge": 1e-6}


def _b_cropweed_fisher_lda_score(pool, rng):
    import cropweed
    X, y = _cropweed_two_class()
    return (cropweed.fisher_lda_fit(X, y), X), {}


def _b_cropweed_cover_ratio_grade(pool, rng):
    return (np.linspace(0.0, 1.0, 21),), {}


_CROPWEED_ENTRIES = {
    "plant_color_index": _b_cropweed_plant_color_index,
    "superpixel_color_texture_features": _b_cropweed_superpixel_features,
    "fisher_lda_fit": _b_cropweed_fisher_lda_fit,
    "fisher_lda_score": _b_cropweed_fisher_lda_score,
    "cover_ratio_grade": _b_cropweed_cover_ratio_grade,
}
# --- /作物と雑草 ------------------------------------------------------------------------- #


def _b_plenoptic_system(pool, rng):
    """主レンズ・MLA・センサーを、各生成 API を通した実型で組む。"""
    import plenoptic
    import raytrace
    lens = raytrace.lens_system([
        {"R": 50.0, "t": 5.0, "n": (1.5, 50.0), "ap": 10.0},
        {"R": -50.0, "t": None, "n": 1.0, "ap": 10.0},
    ], object_mm=1000.0)
    mla = plenoptic.mla_surface(0.06, 0.12, (5, 5))
    sensor = {"size": (25, 25), "pixel_pitch_um": 12.0}
    return ([lens, mla, sensor], {"kind": "focused", "mla_to_sensor_mm": 0.48,
                                  "main_to_mla_mm": 0.48})


def _b_plenoptic_capture(pool, rng):
    import lensrender
    import plenoptic
    args, kwargs = _b_plenoptic_system(pool, rng)
    system = plenoptic.plenoptic_system(*args, **kwargs)
    return ([system, lensrender.lens_scene()], {})


def _plenoptic_white_calibration():
    from scipy import ndimage
    import plenoptic
    white = np.zeros((32, 32), dtype=float)
    white[4:29:6, 4:29:6] = 1.0
    white[16, 16] = 0.0
    white[16, 17] = 1.0
    white = ndimage.gaussian_filter(white, 0.8)
    calibration = plenoptic.plenoptic_mla_calibrate(
        white, 6.0, max_residual_px=0.3)
    return white, calibration


def _b_plenoptic_mla_calibrate(pool, rng):
    white, _ = _plenoptic_white_calibration()
    return ([white, 6.0], {"max_residual_px": 0.3})


def _b_plenoptic_decode(pool, rng):
    white, calibration = _plenoptic_white_calibration()
    return ([white, calibration], {"angular": (3, 3)})


def _b_plenoptic_refocus_depth(pool, rng):
    """The unfocused (1.0) system: the slope-to-distance relation models only it (2026-11-04)."""
    import plenoptic
    args, _ = _b_plenoptic_system(pool, rng)
    system = plenoptic.plenoptic_system(*args, kind="unfocused")
    return ([np.zeros((3, 3, 5, 5)), system, 0.2], {})


def _omni_image(h=16, w=32):
    yy, xx = np.mgrid[0:h, 0:w]
    return (0.25 + 0.35 * np.sin(2 * np.pi * xx / w)
            + 0.2 * np.cos(np.pi * (yy + 0.5) / h))


def _omni_rgb(h=16, w=32):
    image = _omni_image(h, w)
    return np.stack((image, np.roll(image, 2, axis=1), 0.8 * image + 0.1), axis=-1)


def _b_omni_cubemap(pool, rng):
    import omni360
    return (omni360.cubemap_from_equirect(_omni_rgb(), 16), (16, 32)), {}


def _b_omni_fisheye_pair(pool, rng):
    images = np.stack((_omni_image(32, 32), _omni_image(32, 32) + 0.01))
    import omni360
    rotations = np.stack((np.eye(3), omni360._ypr(180, 0, 0)))
    return (images, rotations, (16, 32)), {"f_px": 4.0, "fov_deg": 360.0}


def _b_omni_perspectives(pool, rng):
    import omni360
    rotations = [omni360._ypr(yaw, pitch, 0) for yaw, pitch in
                 ((0, 0), (90, 0), (180, 0), (-90, 0), (0, 90), (0, -90))]
    images = np.stack([_omni_image(24, 24) + i * 0.01 for i in range(6)])
    intrinsics = [{"fx": 7.0, "fy": 7.0, "cx": 12.0, "cy": 12.0}
                  for _ in rotations]
    return (images, rotations, intrinsics, (16, 32)), {}


def _b_omni_ods_render(pool, rng):
    def scene(origins, directions):
        return 0.5 + 0.2 * directions[..., 0] + 0.1 * origins[..., 2]
    return (scene, 0.064, 16, 32), {}


def _b_omni_viewport_track(pool, rng):
    frames = np.stack((_omni_rgb(), np.roll(_omni_rgb(), 2, axis=1)))
    return (frames, np.array([0.0, 8.0]), np.array([0.0, 2.0])), {"size": (16, 16)}


def _b_omni_rotate(pool, rng):
    import omni360
    return (_omni_rgb(), omni360._ypr(6, -3, 1)), {}


def _b_omni_depth_to_disparity(pool, rng):
    depth = 0.5 + 3.0 * (_omni_image() - _omni_image().min())
    return (depth, 0.064, 32), {}


def _b_omni_psnr(pool, rng):
    a = _omni_image()
    yy, xx = np.mgrid[:a.shape[0], :a.shape[1]]
    b = a + 0.02 + 0.08 * ((xx > a.shape[1] // 2) & (yy > a.shape[0] // 3))
    return (a, b), {}


def _b_omni_stabilise(pool, rng):
    ref = _omni_image()
    changed = ref.copy()
    changed[3:10, 5:15] += 0.25
    return (np.stack((ref, changed)),), {"sample_shape": (12, 24)}
_FUZZ_BP = {}


def _fuzz_bp():
    """柱のある格子と、2 台が入れ替わる軌道(柱の上を回る / 下を回る)を 1 回だけ作る(braidpath、numpy + scipy)。"""
    if "grid" not in _FUZZ_BP:
        g = np.ones((7, 9), bool)
        g[2:5, 3:6] = False
        t = np.linspace(0.0, 1.0, 41)
        up = np.stack([np.stack([-3 + 6 * t, 2.2 * np.sin(np.pi * t)], -1), np.stack([3 - 6 * t, 1.2 * np.sin(np.pi * t)], -1)])
        down = up * np.array([1.0, -1.0])
        # ★obs2 の 2 点目は台車 0 の終点から (−0.15, 1.0) ずらした所: 射影の角 0.1 → 0.2 rad で終点と点の順が入れ替わり、
        #   組紐語が変わる(角が「効かないノブ」に見えない入力。類が同じかは角に依らない —— それは門が別に見る)。
        _FUZZ_BP.update({"grid": g, "up": up, "down": down, "obs": np.array([[0.0, 0.0]]),
                         "obs2": np.array([[0.0, 0.0], [3.15, -1.0]]),
                         "paths": [[(3, 0), (2, 0), (1, 0), (1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (1, 6), (2, 6), (3, 6)],
                                   [(3, 8), (4, 8), (5, 8), (5, 7), (5, 6), (5, 5), (5, 4), (5, 3), (5, 2), (4, 2), (3, 2)]]})
    return _FUZZ_BP


def _b_bp_traj(pool, rng):
    f = _fuzz_bp()
    return (f["up"] if rng.integers(0, 2) else f["down"],), {"obstacles": f["obs"], "angle": float(rng.uniform(-1.0, 1.0))}


def _b_bp_word(pool, rng):
    n = int(rng.integers(2, 6))
    w = [int(rng.choice([-1, 1]) * rng.integers(1, n)) for _ in range(int(rng.integers(0, 12)))]
    return (np.asarray(w, dtype=np.int64), n), {}


def _b_bp_act(pool, rng):
    n = int(rng.integers(2, 6))
    co = rng.integers(-9, 10, 2 * (n - 1)).astype(np.int64)
    w = [int(rng.choice([-1, 1]) * rng.integers(1, n)) for _ in range(int(rng.integers(0, 8)))]
    return (co, np.asarray(w, dtype=np.int64)), {}


def _b_bp_equiv(pool, rng):
    (w, n), _ = _b_bp_word(pool, rng)
    v = np.concatenate([w, [1, -1]]).astype(np.int64)
    return (w, v, n), {"method": str(rng.choice(["dynnikov", "handle", "artin", "all"]))}


def _b_bp_compare(pool, rng):
    f = _fuzz_bp()
    return (f["up"], f["down"] if rng.integers(0, 2) else f["up"]), {"obstacles": f["obs2"]}


def _b_bp_wind(pool, rng):
    f = _fuzz_bp()
    return (f["up"],), {"obstacles": f["obs"]}


def _b_bp_hsp(pool, rng):
    f = _fuzz_bp()
    # 始点 (1, 4) は穴の点 (4.3, −3.0) の真上から少し左: 射影の角 0.1 → 0.2 rad で左右が入れ替わり、組紐語が変わる。
    # k = 4 本で開く状態は 159 → max_states 200 の半分(100)では 4 本そろわない(上限が効く入力)。
    return (f["grid"], (1, 4), (5, 4)), {"k": 4, "obstacles": np.array([[4.3, -3.0]]), "max_states": 200}


def _b_bp_reps(pool, rng):
    f = _fuzz_bp()
    plans = [f["up"], f["down"], f["up"] + rng.normal(0, 0.01, f["up"].shape) * np.sin(np.linspace(0, np.pi, 41))[None, :, None]]
    return (plans,), {"obstacles": f["obs2"]}


def _b_bp_holes(pool, rng):
    return (_fuzz_bp()["grid"],), {}


def _b_bp_paths(pool, rng):
    return (_fuzz_bp()["paths"],), {}


def _photoel_field(rng, n=24):
    """光弾性の op 用の滑らかな場(一様乱数ではなく勾配 + 円)。"""
    yy, xx = np.mgrid[0:n, 0:n] / float(n - 1)
    return 0.3 + 0.5 * xx + 0.2 * ((xx - 0.5) ** 2 + (yy - 0.4) ** 2 < 0.1) + 0.01 * rng.random((n, n))


def _b_photoel_birefringence(pool, rng):
    # Δn ~ 1e-5、厚さ 6 mm、波長 550 nm(引数名どおり SI)
    return (1e-5 * _photoel_field(rng), 0.006, 5.5e-7), {}


def _b_photoel_retardation(pool, rng):
    # 主応力差 ~ 数 MPa、C = 5e-11 Pa^-1(樹脂の桁)
    return (2e6 * _photoel_field(rng), 0.006, 5e-11, 5.5e-7), {}


def _b_photoel_cubic(pool, rng):
    import photoelastic
    c = photoelastic.silicon_piezo_optic_coefficients()
    f = _photoel_field(rng)
    return (3e7 * f, -2e7 * f.T, 1e7 * (f - 0.5), c["pi11_minus_pi12"], c["pi44"], 3.5), {"crystal_angle_deg": 20.0}


def _b_photoel_phase_estimate(pool, rng):
    # 偏光カメラの実際の 1 露光に似せる: 位相差 0〜1 rad の滑らかな場(左端は δ ≈ 0 で主軸が
    # 決まらない)を 0/45/90/135 度で撮り、各コマに 2 % の独立な雑音。厳密に合成しただけの像
    # (polsweep の種)は I0 + I90 = I45 + I135 を丸めの桁で満たすので、sum_tolerance を
    # 振っても出力が変わらない —— 雑音のある像でだけ、許容の境目にかかる画素が出る。
    import photoelastic
    f = _photoel_field(rng)
    im = photoelastic.photoelastic_polarization_images(1.5 * (f - f.min()), 30.0 + 40.0 * f, "camera4")
    return (np.clip(im * (1.0 + 0.02 * rng.standard_normal(im.shape)), 0.0, None),), {}


def _b_photoel_unwrap(pool, rng):
    ret = 1500.0 * _photoel_field(rng)
    lams = [450.0, 532.0, 633.0]
    phases = []
    for lam in lams:
        p = np.mod(2.0 * np.pi * ret / lam, 2.0 * np.pi)
        phases.append(np.minimum(p, 2.0 * np.pi - p))
    return (phases, lams, 3000.0), {}


def _archive_probe_payload():
    """Return a tiny valid ZIP for the archive-op argument builders."""
    import fileio
    return fileio.archive_create({"probe.txt": b"fullseye archive probe\n"}, "zip")


def _b_archive_extract(pool, rng):
    # The fuzzer calls an op once, so a fresh child in its scratch directory is
    # sufficient. 契約検査の二重呼び出しには ledger_contracts 側の専用 builder を使う。
    parent = tempfile.mkdtemp(prefix="fullseye-chain-archive-")
    return (_archive_probe_payload(), os.path.join(parent, "out")), {}


def _b_symmetry_comparison(pool, rng):
    """Build a valid image/model pair for the two self-reference operators."""
    images = pool.get("image2d") or []
    if not images:
        return None
    image = images[int(rng.integers(len(images)))]
    model = {"kind": "reflection", "angle_deg": 90.0, "offset_px": 0.0}
    return (image, model), {}
# --- 光学式 3D センサの仮想受入試験(opsacceptance、2026-11-03)。小さいセンサ(120x160)で速く。 --- #
#: 族の共通の真値: 既定の配置(400x300x300 mm、z = 800 mm、球 25 mm)を 120x160 の理想センサで撮る。
_ACC_SENSOR = {"kind": "ideal", "shape": (120, 160), "fx": 225.0, "fy": 225.0}
_ACC_MPE = {"pf": 0.5, "ps": 0.2, "sd": 0.2, "f": 0.5}


def _acc_sphere(seed, center=(0.0, 0.0, 800.0), radius=12.5):
    rr = np.random.default_rng(seed)
    u = rr.normal(size=(400, 3))
    u /= np.linalg.norm(u, axis=1)[:, None]
    return np.asarray(center, float) + u * (radius + 0.01 * rr.standard_normal((400, 1)))


def _b_acc_probe(pool, rng):
    return (_acc_sphere(1), 25.0), {}


def _b_acc_spacing(pool, rng):
    return (_acc_sphere(2), _acc_sphere(3, (300.0, 0.0, 800.0)), 300.0), {}


def _b_acc_flat(pool, rng):
    x, y = np.meshgrid(np.linspace(-50, 50, 21), np.linspace(-30, 30, 13))
    z = 900.0 + 0.02 * np.cos(2 * np.pi * x / 40.0) + 0.01 * np.random.default_rng(4).standard_normal(x.shape)
    return (np.column_stack([x.ravel(), y.ravel(), z.ravel()]),), {}


def _b_acc_verdict(pool, rng):
    return ({"pf": [0.1, 0.3], "ps": [-0.05], "sd": [0.1, -0.25, 0.02], "f": [0.2]}, dict(_ACC_MPE)), {}


def _b_acc_scan(pool, rng):
    import acceptance3d as _a
    return (dict(_ACC_SENSOR), _a.acceptance_layout()["bars"][0]), {}


def _b_acc_virtual(pool, rng):
    return (dict(_ACC_SENSOR),), {}


def _b_acc_budget(pool, rng):
    return ({**_ACC_SENSOR, "kind": "triangulation"}, {"scale": {"range_scale": 1.001}}, dict(_ACC_MPE)), {}


# --- 真値つきのカメラ校正(opscalib の calib_lm、2026-11-03)。小さい板(5x4)と小さい画像(120x160)。 --- #
_CLM_K = np.array([[200.0, 0.0, 79.5], [0.0, 200.0, 59.5], [0.0, 0.0, 1.0]])
_CLM_D = np.array([-0.1, 0.01, 0.0, 0.0, 0.0])


def _clm_pose(rx, ry, rz, t):
    import camera as _cam
    P = np.eye(4)
    P[:3, :3] = _cam.rodrigues([rx, ry, rz])
    P[:3, 3] = t
    return P


_CLM_POSES = [(0.3, -0.2, 0.05, (-20, -15, 250)), (-0.25, 0.3, -0.1, (-20, -15, 260)),
              (0.1, 0.35, 0.2, (-20, -15, 240)), (-0.3, -0.2, 0.0, (-20, -15, 250))]


def _clm_views(right=False):
    import calib_lm as _cl
    out = []
    for rx, ry, rz, t in _CLM_POSES:
        P = _clm_pose(rx, ry, rz, t)
        if right:
            Q = _clm_pose(0.0, 0.05, 0.0, (-30.0, 0.0, 0.0))
            P = Q @ P
        out.append(_cl.sim_checkerboard((5, 4), 10.0, _CLM_K, _CLM_D, P, (120, 160), supersample=1)["corners"])
    return out


def _clm_cal():
    import calib_lm as _cl
    v = _clm_views()
    rr = np.random.default_rng(7)
    return _cl.camera_calibration_lm(_cl.checkerboard_points((5, 4), 10.0), [x + rr.normal(0, 0.1, x.shape) for x in v])


def _b_clm_points(pool, rng):
    return ((5, 4), 10.0), {}


def _b_clm_sim(pool, rng):
    return ((5, 4), 10.0, _CLM_K, _CLM_D, _clm_pose(*_CLM_POSES[0][:3], _CLM_POSES[0][3]), (120, 160)), \
        {"supersample": 2}


def _b_clm_find(pool, rng):
    import calib_lm as _cl
    P = _clm_pose(*_CLM_POSES[0][:3], _CLM_POSES[0][3])
    return (_cl.sim_checkerboard((5, 4), 10.0, _CLM_K, _CLM_D, P, (120, 160), supersample=2)["image"], (5, 4)), {}


def _b_clm_calibrate(pool, rng):
    import calib_lm as _cl
    return (_cl.checkerboard_points((5, 4), 10.0), _clm_views()), {}


def _b_clm_stereo(pool, rng):
    import calib_lm as _cl
    return (_cl.checkerboard_points((5, 4), 10.0), _clm_views(), _clm_views(right=True)), {}


def _b_clm_error_map(pool, rng):
    return (_clm_cal(), _CLM_K, _CLM_D, (120, 160)), {}


def _b_clm_uncertainty(pool, rng):
    return (_clm_cal(), (120, 160)), {}


def _b_clm_next(pool, rng):
    return (_clm_cal(), [_clm_pose(0.2, 0.2, 0.0, (-20, -15, 250)), _clm_pose(0.0, 0.0, 0.0, (-20, -15, 400))],
            (120, 160)), {}


# --- 工業用ビジョンの定番(opsmv、2026-11-02)。引数は真値の分かる小さな入力から作る。 --- #
_MV_CAM = {"fx": 200.0, "fy": 200.0, "cx": 24.0, "cy": 24.0}


def _mv_pair():
    """真の視差 3 画素の小さなステレオ対。"""
    from scipy import ndimage as _ndi
    right = _ndi.gaussian_filter(np.random.default_rng(11).random((24, 48)), 1.0)
    right = (right - right.min()) / (right.max() - right.min())
    rr, cc = np.mgrid[0:24, 0:48].astype(float)
    d = np.where((cc > 20) & (cc < 34) & (rr > 6) & (rr < 18), 6.0, 3.0)     # 段差: P2 が効く
    return _ndi.map_coordinates(right, [rr, cc - d], order=1, mode="nearest"), right


def _mv_region():
    a = np.zeros((32, 32), bool)
    a[8:24, 6:14] = True
    a[8:24, 18:26] = True
    a[14:16, 14:18] = True
    return a


def _mv_blobs():
    rng = np.random.default_rng(12)
    return (np.vstack([rng.normal([0.0, 0.0], 1.0, (20, 2)), rng.normal([6.0, 1.0], 1.0, (20, 2))]),
            np.repeat([0, 1], 20))


def _mv_circle_points():
    t = np.linspace(0.0, 2.0 * np.pi, 24, endpoint=False)
    center, normal = np.array([0.1, -0.05, 1.0]), np.array([0.3, 0.2, -1.0])
    nz = normal / np.linalg.norm(normal)
    e1 = np.cross(nz, [1.0, 0.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(nz, e1)
    p = center + 0.05 * (np.cos(t)[:, None] * e1 + np.sin(t)[:, None] * e2)
    return np.column_stack([200.0 * p[:, 1] / p[:, 2] + 24.0, 200.0 * p[:, 0] / p[:, 2] + 24.0])


def _b_mv_disparity(pool, rng):
    return _mv_pair(), {"max_disp": 8}


def _b_mv_distance(pool, rng):
    left, right = _mv_pair()
    return (left, right, 100.0, 0.5), {"max_disp": 8}


def _b_mv_map(pool, rng):
    rr, cc = np.mgrid[0:16, 0:16].astype(float)
    return (rng.random((32, 32)), {"row_map": rr + 20.5, "col_map": cc + 1.5}), {}      # 外へ出る: fill が効く


def _b_mv_rectify(pool, rng):
    pose = np.eye(4)
    pose[:3, 3] = [-0.1, -0.1, 1.0]
    # 64 x 64 マス(0.005 m)の平面は右下が画像の外へ出る: fill が効く(32 x 32 では全部が中で効かなかった)
    return (rng.random((48, 48)), _MV_CAM, pose, 64, 64, 0.005), {}


def _b_mv_distortion(pool, rng):
    # 歪みの無い入力を樽型(kappa = -2e-3)へ写すと、四隅の画素が入力の外を引く: fill が効く。
    # (逆向きの -1e-4 → 0 は全画素が入力の中に落ち、fill はどんな値でも出力に現れなかった)
    return (rng.random((48, 48)), dict(_MV_CAM, kappa=0.0), dict(_MV_CAM, kappa=-2e-3)), {}


def _b_mv_crop(pool, rng):
    return (rng.random((48, 48)), 24.0, 24.0, 0.3, 10.0, 5.0), {}


def _b_mv_contour_gray(pool, rng):
    return (rng.random((32, 32)), np.column_stack([np.linspace(2.0, 28.0, 20), np.linspace(4.0, 20.0, 20)])), {}


def _b_mv_ncc_models(pool, rng):
    import matching as _mt
    rr = np.random.default_rng(3)
    tile = rr.random((8, 8))
    # 弱い雑音の地に、8 画素おきに並べた 6 つの写し(min_distance と max_matches が効く)と、
    # 強さの違う雑音(0.25 / 0.6)を足した写し 2 つ(照合の得点が散り、min_score が効く)を置く。
    # ★以前の 8 画素周期の敷き詰め(7 x 7)は得点 1 の一致が 49 か所あり、上位 max_matches = 10 が
    # 全部 1 になって min_score が出力に現れなかった(2026-11-04 の統合で直した)。
    img = rr.random((56, 56)) * 0.3 + 0.35
    for c in range(0, 48, 8):
        img[44:52, c:c + 8] = tile
    for (r, c), sd in zip([(4, 4), (4, 30)], (0.25, 0.6)):
        img[r:r + 8, c:c + 8] = np.clip(tile + sd * rr.standard_normal((8, 8)), 0.0, 1.0)
    return ([_mt.create_ncc_model(tile)], img), {"min_score": 0.5}


def _b_mv_circle(pool, rng):
    return (_mv_circle_points(), 0.05, _MV_CAM), {}


def _b_mv_golay(pool, rng):
    return ("l", 2), {}


def _b_mv_hmt(pool, rng):
    return (_mv_region(), "l"), {}


def _b_mv_thickening_hit_miss(pool, rng):
    import mvmorph as _mm
    pair = _mm.golay_elements("c", 2)
    return (_mv_region(), pair["hit"], pair["miss"]), {"iterations": 2}


def _b_mv_thickening_letter(pool, rng):
    return (_mv_region(), "c"), {}


def _b_mv_se(pool, rng):
    return (_mv_region(), np.ones((3, 3), bool)), {}


def _b_mv_region(pool, rng):
    return (_mv_region(),), {}


def _b_mv_nurbs(pool, rng):
    t = np.linspace(0.0, 3.0, 10)
    return (np.column_stack([30.0 * np.cos(t), 20.0 * np.sin(t)]),), {}


def _b_mv_kalman(pool, rng):
    F = np.array([[1.0, 1.0], [0.0, 1.0]])
    return (np.zeros(2), np.eye(2), [1.0], F, np.array([[1.0, 0.0]]), 1e-3, 0.1), {}


def _mv_bg():
    import mvtrack as _tk
    return _tk.create_bg_esti(np.full((16, 16), 0.5))


def _b_mv_bg_run(pool, rng):
    return (_mv_bg(), rng.random((16, 16))), {}


def _b_mv_bg_give(pool, rng):
    return (_mv_bg(),), {}


def _b_mv_bg_update(pool, rng):
    reg = np.zeros((16, 16), bool)
    reg[:8] = True
    return (_mv_bg(), rng.random((16, 16)), reg), {}


def _b_mv_train(pool, rng):
    return _mv_blobs(), {}


def _b_mv_train_gmm(pool, rng):
    """クラスごとに重なる 2 つの塊 + n_centers=2。EM が反復するので iterations / tol が効く
    (n_centers=1 は閉形式で 1 回で決まり、どちらのつまみも出力に現れない)。"""
    g = np.random.default_rng(12)
    a = np.vstack([g.normal([0.0, 0.0], 1.0, (60, 2)), g.normal([1.5, 0.5], 1.0, (60, 2))])
    b = np.vstack([g.normal([6.0, 1.0], 1.0, (60, 2)), g.normal([7.2, 2.0], 1.0, (60, 2))])
    return (np.vstack([a, b]), np.repeat([0, 1], 120)), {"n_centers": 2}


def _b_mv_lepetit(pool, rng):
    """左 32 列は乱数の模様(radius / check_neighbor / min_check_neighbor_diff が効く)、右は平らな地に
    強さの違う 1 画素の点(+0.05〜+0.6、応答の下限 min_score で拾う点の数が変わる)。片方だけでは
    どちらかのつまみが出力に現れない(2026-11-04 の統合で実測)。"""
    im = np.full((48, 80), 0.3)
    im[:, :32] = np.random.default_rng(5).random((48, 32))
    for (r, c), amp in zip([(10, 44), (10, 64), (30, 44), (30, 64), (24, 54)], (0.05, 0.1, 0.2, 0.4, 0.6)):
        im[r, c] += amp
    return (im,), {}


def _b_mv_segment(pool, rng):
    """隙間 2 列で並ぶ 2 つの画と離れた 1 つの画(max_gap = 1 は 3 字、2 は 2 字)と、面積 2 と 6 の
    小さな点(min_area = 4 は片方だけ落とす)。"""
    im = np.zeros((24, 48))
    im[6:18, 5:10] = 1.0
    im[6:18, 12:17] = 1.0
    im[6:18, 25:30] = 1.0
    im[20, 35:37] = 1.0
    im[2:4, 40:43] = 1.0
    return (im,), {}


def _b_mv_slant(pool, rng):
    """30 度傾いた縦の画の列: 走査の範囲 max_angle が 30 度より狭いと別の角度を返す。"""
    im = np.zeros((40, 80))
    for x0 in range(10, 70, 12):
        for r in range(8, 32):
            c = int(round(x0 + (r - 20) * np.tan(np.radians(30.0))))
            im[r, c:c + 2] = 1.0
    return (im,), {}


def _b_mv_gmm_use(pool, rng):
    import mvclass as _mc
    X, y = _mv_blobs()
    return (_mc.train_class_gmm(X, y), X), {}


def _b_mv_knn_use(pool, rng):
    import mvclass as _mc
    X, y = _mv_blobs()
    return (_mc.train_class_knn(X, y), X), {}


def _b_mv_mlp_use(pool, rng):
    import final_genuine2 as _fg
    X, y = _mv_blobs()
    return (_fg.train_class_mlp(X, y, epochs=20), X), {}


def _b_mv_svm_use(pool, rng):
    import final_genuine2 as _fg
    X, y = _mv_blobs()
    return (_fg.train_class_svm(X, y, epochs=20), X), {}


def _b_mv_lexicon(pool, rng):
    return (["bolt", "nut", "washer"],), {}


def _b_mv_lexicon_word(pool, rng):
    return ({"words": ["bolt", "nut", "washer"]}, "wasber"), {}


def _b_mv_glyphs(pool, rng):
    lab = np.zeros((24, 96), dtype=np.int32)
    for i, x in enumerate(range(4, 52, 10), 1):
        lab[6:18, x:x + 5] = i
    # 幅の広い字(16 列 = 中央値の 3.2 倍)と背の低い字(4 行 = 中央値の 1/3)を 1 つずつ:
    # max_width_ratio と min_height_ratio が効く(揃った 5 字だけではどちらも出力に現れなかった)
    lab[6:18, 56:72] = 6
    lab[14:18, 80:85] = 7
    return (lab,), {}


_MV_BUILDERS = {
    "binocular_disparity_ms": _b_mv_disparity, "binocular_distance_ms": _b_mv_distance,
    "map_image": _b_mv_map, "rectify_to_world_plane": _b_mv_rectify,
    "change_radial_distortion_image": _b_mv_distortion, "crop_rectangle2": _b_mv_crop,
    "get_grayval_contour_xld": _b_mv_contour_gray, "find_ncc_models": _b_mv_ncc_models,
    "get_circle_pose": _b_mv_circle, "golay_elements": _b_mv_golay,
    "hit_or_miss_golay": _b_mv_hmt, "hit_or_miss_seq": _b_mv_hmt, "thickening_hit_miss": _b_mv_thickening_hit_miss,
    "thickening_golay": _b_mv_thickening_letter, "thickening_seq": _b_mv_thickening_letter,
    "morph_hat": _b_mv_se, "morph_skiz": _b_mv_region, "opening_seg": _b_mv_se,
    "gen_nurbs_interp": _b_mv_nurbs, "filter_kalman": _b_mv_kalman, "run_bg_esti": _b_mv_bg_run,
    "give_bg_esti": _b_mv_bg_give, "update_bg_esti": _b_mv_bg_update,
    "train_class_gmm": _b_mv_train_gmm, "train_class_knn": _b_mv_train, "train_class_mlp": _b_mv_train,
    "train_class_svm": _b_mv_train, "classify_class_gmm": _b_mv_gmm_use, "evaluate_class_gmm": _b_mv_gmm_use,
    "classify_class_knn": _b_mv_knn_use, "classify_class_mlp": _b_mv_mlp_use, "classify_class_svm": _b_mv_svm_use,
    "create_lexicon": _b_mv_lexicon, "lookup_lexicon": _b_mv_lexicon_word, "suggest_lexicon": _b_mv_lexicon_word,
    "select_characters": _b_mv_glyphs, "points_lepetit": _b_mv_lepetit,
    "segment_characters": _b_mv_segment, "text_line_slant": _b_mv_slant,
}


# --- 歩行と足場(terrain / locomotion、2026-11-06): ノブが効く入力を 1 回だけ作る --- #
#   高さ図(セル 0.05 m、40 x 48): 勾配 0.45 と 0.9 の坂(max_slope 0.6 の半分 / 倍で通る所が変わる)、
#   高さ 0.07 m と 0.15 m の段(max_step 0.1・min_rise 0.05 の半分 / 倍で変わる)、高さ 0.18 m の箱 6x6 と
#   2x3 の小さな塊(clearance 0.12・min_area 0.01 の半分 / 倍で変わる)、小さな凹凸、観測していない穴。
_FUZZ_WALK = {}


def _fuzz_walk():
    if "grid" not in _FUZZ_WALK:
        r = np.random.default_rng(20261106)
        H, W, c = 40, 48, 0.05
        x = np.arange(W) * c
        z = np.zeros((H, W))
        z += np.clip(x - 0.6, 0.0, 0.4) * 0.45              # 列 12..19: 勾配 0.45
        z += np.clip(x - 1.0, 0.0, 0.2) * 0.9               # 列 20..23: 勾配 0.9
        z[:, 30:] += 0.07                                    # 段 0.07 m
        z[:20, 38:] += 0.15                                  # 段 0.15 m(上半分だけ)
        z[25:31, 26:32] += 0.18                              # 箱
        z[33:35, 40:43] += 0.18                              # 小さな塊 6 セル = 0.015 m²
        z += r.normal(0.0, 0.004, z.shape)
        holes = z.copy()
        holes[3:5, 3:6] = np.nan
        yy, xx = np.mgrid[0:H, 0:W]
        pts = np.stack([(xx + 0.5).ravel() * c, (yy + 0.5).ravel() * c, z.ravel()], 1)
        _FUZZ_WALK.update({"grid": z, "holes": holes, "cell": c, "pts": pts,
                           "extent": (0.0, W * c, 0.0, H * c)})
    return _FUZZ_WALK


def _b_walk_points(pool, rng):
    # 点はセルの中心にあるので bounds を渡せば空のセルは無い(丸めで 1 列ずれて nan の列が出ない)
    return (_fuzz_walk()["pts"],), {"cell": 0.05, "bounds": (0.0, 2.4, 0.0, 2.0)}


def _b_walk_holes(pool, rng):
    return (_fuzz_walk()["holes"].copy(),), {}


def _b_walk_grid_cell(pool, rng):
    return (_fuzz_walk()["grid"].copy(),), {"cell": 0.05}


def _b_walk_grid(pool, rng):
    return (_fuzz_walk()["grid"].copy(),), {}


def _b_walk_obstacles(pool, rng):
    f = _fuzz_walk()
    return (f["grid"].copy(),), {"cell": 0.05, "extent": f["extent"]}


def _b_walk_fuse(pool, rng):
    f = _fuzz_walk()
    a = f["holes"].copy()
    b = f["grid"].copy() + 0.01
    b[10:14, 10:14] = np.nan
    return ([a, b],), {"agg": str(rng.choice(["max", "min", "mean"]))}


def _b_walk_candidates(pool, rng):
    f = _fuzz_walk()
    return (f["grid"].copy(),), {"cell": 0.05, "extent": f["extent"]}


def _b_walk_contact_points(pool, rng):
    # 地面 z = 0 の点と、0.015 m(tol 0.02 の内)・0.03 m(倍の 0.04 で入る)に浮いた点
    g = np.stack(np.meshgrid(np.linspace(0, 1, 6), np.linspace(0, 1, 5)), -1).reshape(-1, 2)
    P = np.c_[g, np.zeros(len(g))]
    P = np.r_[P, [[0.5, 0.5, 0.015], [0.2, 0.7, 0.03], [0.8, 0.3, 0.3]]]
    return (P, np.array([0.0, 0.0, 1.0, 0.0])), {}


def _b_walk_silhouette(pool, rng):
    m = np.zeros((24, 20), bool)
    m[4:20, 6:12] = True
    m[16:20, 12:16] = True
    return (m,), {}


def _walk_feet():
    # 3 本は地面、4 本目は 0.03 m 浮いている(contact_tol 0.02 では外れ、0.04 では入る)
    return np.array([[0.0, 0.0, 0.0], [0.3, 0.0, 0.0], [0.3, 0.2, 0.0], [0.0, 0.25, 0.03]])


def _b_walk_polygon(pool, rng):
    return (_walk_feet(),), {"ground": 0.0}


def _b_walk_margin(pool, rng):
    return (np.array([0.12, 0.1, 0.8]), _walk_feet()), {"ground": 0.0}


def _b_walk_line_margin(pool, rng):
    # 2 本は地面(線分)、3 本目は 0.03 m 浮いている(倍の tol で多角形になる)
    feet = np.array([[0.0, 0.0, 0.0], [0.4, 0.0, 0.0], [0.2, 0.3, 0.03]])
    return (np.array([0.2, 0.05, 0.8]), feet), {"ground": 0.0}


def _b_walk_gait_phase(pool, rng):
    t = np.arange(60) * 0.02
    h = np.stack([np.clip(np.sin(2 * np.pi * t), 0, None), np.clip(np.sin(2 * np.pi * t + np.pi), 0, None)], 1)
    return (0.08 * h,), {}


def _b_walk_lipm(pool, rng):
    t = np.linspace(0, 0.5, 11)[:, None]
    com = np.c_[0.1 * t, 0.02 * t, 0.8 + 0 * t]
    vel = np.c_[0.1 + 0 * t, 0.02 + 0 * t, 0 * t]
    return (com, vel, 0.8), {}


def _b_walk_capture(pool, rng):
    return (np.array([0.12, 0.1, 0.8]), np.array([0.15, 0.05, 0.0]), 0.8, _walk_feet()), {"ground": 0.0}


def _walk_steps_traj():
    """2 本の足の軌跡 (T, 2, 3)、dt = 0.015 s。遊脚 9 コマ(0.135 s)・立脚 11 コマ(0.165 s)で交互
    (min_swing_s / min_stance_s 0.1 の倍で落ちる)。一歩だけ足の上がりが 0.03 m(clearance_min 0.02 の倍で落ちる)、
    別の一歩だけ前進 0.08 m(advance_min 0.05 の倍で落ちる)。閾値は plant_z 0.005 m / swing_z 0.012 m。"""
    T, dt = 160, 0.015
    P = np.zeros((T, 2, 3))
    P[:, 1, 1] = 0.2
    x = [0.0, 0.1]
    for f in (0, 1):
        P[:, f, 0] = x[f]
    t0, k = 4, 0
    while t0 + 21 < T:
        f = k % 2
        adv = 0.08 if k == 3 else 0.2
        lift = 0.03 if k == 5 else 0.06
        x0 = x[f]
        for i in range(9):
            s = (i + 1) / 10.0
            P[t0 + i, f, 0] = x0 + adv * s
            P[t0 + i, f, 2] = lift * np.sin(np.pi * s)
        x[f] = x0 + adv
        P[t0 + 9:, f, 0] = x[f]
        t0 += 10
        k += 1
    return P, dt


def _b_walk_step_events(pool, rng):
    P, dt = _walk_steps_traj()
    return (P, dt, 0.005, 0.012), {}


def _b_walk_slip(pool, rng):
    # 足ごとに 3 回 / 2 回の立脚。立脚中に足が 0.015 m 滑る(max_slip 0.02 の半分で落ちる)。
    # 足で測る前進 0.525 m ÷ 胴 1.0 m(min_advance_ratio 0.5 の倍で落ちる)。
    T = 100
    P = np.zeros((T, 2, 3))
    S = np.zeros((T, 2), bool)
    P[:, 1, 1] = 0.2
    for f, (blocks, xs) in enumerate((([(0, 20), (40, 60), (80, 100)], [0.0, 0.35, 0.7]),
                                      ([(20, 40), (60, 80)], [0.175, 0.525]))):
        for (a, b), x0 in zip(blocks, xs):
            S[a:b, f] = True
            P[a:b, f, 0] = x0 + np.linspace(0.0, 0.015, b - a)
    for f in (0, 1):                                  # 遊脚のコマは前後の立脚の間をつなぐ
        idx = np.nonzero(S[:, f])[0]
        P[:, f, 0] = np.interp(np.arange(T), idx, P[idx, f, 0])
    body = np.c_[np.linspace(0.0, 1.0, T), np.full(T, 0.1), np.full(T, 0.8)]
    return (P, S, body), {}


def _b_walk_footsteps(pool, rng):
    # 列 3 と 9 に足を置けない(最大の歩幅 3 セルでは届かない所があり、短い一歩が要る = deviation_weight が効く)
    m = np.ones((9, 16), bool)
    m[:, 3] = False
    m[:, 9] = False
    return (m, 0.1, ((5, 0), (3, 0)), 12, 0.3, 0.15, 0.25), {"extent": (0.0, 1.6, 0.0, 0.9)}


_LABEL_K = [[300.0, 0.0, 80.0], [0.0, 300.0, 60.0], [0.0, 0.0, 1.0]]


def _label_edges(rng, n=12):
    # 缶のラベル(2026-12-28): 半径 30 mm、260 mm 先の円柱の左右の縁(行、列)と 0.05 画素の雑音。
    half = 300.0 * 30.0 / (260.0 ** 2 - 30.0 ** 2) ** 0.5
    rows = np.linspace(15.0, 105.0, n)
    return [np.c_[rows, 80.0 + side * half + 0.05 * rng.standard_normal(n)] for side in (-1, 1)]


def _b_label_edges(pool, rng):
    return (_label_edges(rng), _LABEL_K, 30.0), {}


def _b_label_surface(pool, rng):
    # 上の口は 25 mm 上、見下ろして楕円に見える(行 = 60 - 300 * 25 / 260 のあたり)。
    a = np.linspace(-np.pi, np.pi, 24, endpoint=False)
    z = 260.0 - 30.0 * np.cos(a)
    rim = np.c_[60.0 - 300.0 * 25.0 / z, 80.0 + 300.0 * 30.0 * np.sin(a) / z]
    return (_label_edges(rng), _LABEL_K, 30.0), {"rim_points": rim}


def _b_label_flat(pool, rng):
    return (rng.random((120, 160)), _LABEL_K, (0.0, 0.0, 260.0), (0.0, 1.0, 0.0), 30.0), {"mm_per_px": 1.0}


def _b_label_cone(pool, rng):
    return (rng.random((120, 160)), _LABEL_K, (0.0, 250.0, 260.0), (0.0, -1.0, 0.0), 7.0), {"mm_per_px": 1.0, "slant_range_mm": (225.0, 275.0), "fill": 0.0}


def _b_label_stitch(pool, rng):
    import labelflatten
    f = labelflatten.cylinder_flatten(*_b_label_flat(pool, rng)[0], mm_per_px=1.0, phi_range_deg=(-80, 80), s_range_mm=(-20, 20))
    return ([f, f, f], (0.0, 120.0, 240.0)), {}


def _soft_block(n=1):
    import softbody
    import softmesh
    return (softmesh.soft_box_mesh((10.0, 10.0, 10.0), (n, n, n)),
            softbody.soft_material("neo_hookean", source="probe", young_mpa=0.05, poisson=0.45, density_kg_m3=2000.0))


def _b_soft_solid(pool, rng):
    # 柔らかい物(2026-12-27): 10 mm の立方体の面を四面体で埋める。
    return (_soft_block()[0]["surface"], 4.0), {}


def _b_depth_complete(pool, rng):
    # 深度補完(2026-12-28): 傾いた面に 30 mm の段、4 割だけ測れた 40x40 と、段の見える絵。雑音 0.5 mm は必須の引数。
    y, x = np.mgrid[0:40, 0:40]
    z = 600.0 + 0.3 * x + 30.0 * (x > 20) + 0.5 * rng.normal(size=x.shape)
    img = 0.3 + 0.4 * (x > 20) + 0.01 * rng.normal(size=x.shape)
    return (np.where(rng.random(x.shape) < 0.4, z, np.nan), img), {"noise_mm": 0.5}


def _b_soft_box(pool, rng):
    return ((10.0, 10.0, 10.0), (2, 2, 2)), {}


def _b_soft_material(pool, rng):
    return ("neo_hookean",), {"source": "probe", "young_mpa": 1.0, "poisson": 0.45, "density_kg_m3": 1000.0}


def _b_soft_equilibrium(pool, rng):
    # 下の面を固めて上の面を 0.5 mm 押す。
    return _soft_block(), {"supports": [{"where": {"high_mm": (None, None, 0.0)}, "move_mm": (0, 0, 0)},
                                        {"where": {"low_mm": (None, None, 10.0)}, "move_mm": (0, 0, -0.5)}], "max_stress_jump": 1.0}


def _b_soft_grip(pool, rng):
    return _soft_block(2), {"squeeze_mm": 0.5, "friction": 0.5, "steps": 2}


def _b_plate():
    # 部品の応力(2026-12-27): 40 x 20 x 2 mm の板を右へ引く。
    return {"outline_mm": [(0, 0), (40, 0), (40, 20), (0, 20)], "thickness_mm": 2.0}


def _b_cad_read_step(pool, rng):
    import tempfile

    from spikes.cad_stress.step_write import plate_step
    p = os.path.join(tempfile.mkdtemp(prefix="cadstep_"), "plate.step")
    plate_step(p)
    return (p,), {}


def _b_cad_solve(pool, rng):
    return (_b_plate(),), {"young_mpa": 70000.0, "poisson": 0.33, "loads": [{"where": {"low_mm": (40, None, None)}, "force_n": (4000, 0, 0)}],
                           "supports": [{"where": {"high_mm": (0, None, None)}, "move_mm": (0, 0, None)}]}


def _unfold_sheet(turn=2.0, n=12):
    # 曲げた板(2026-12-28): 半径 30 mm の円柱の一部。turn = 2π なら縁を閉じた筒。
    i, j = (a.ravel() for a in np.meshgrid(np.arange(n), np.arange(5), indexing="ij"))
    closed = turn > 6.28
    u = turn * i / (n if closed else n - 1)
    a, b = (a.ravel() for a in np.meshgrid(np.arange(n if closed else n - 1), np.arange(4), indexing="ij"))
    p, q = 5 * a + b, 5 * ((a + 1) % n) + b
    return np.c_[30 * np.cos(u), 30 * np.sin(u), 6.0 * j], np.r_[np.c_[p, q, q + 1], np.c_[p, q + 1, p + 1]]


def _unfold_flat(hole=False):
    import meshunfold
    v, f = _unfold_sheet()
    return meshunfold.mesh_unfold(v, np.delete(f, 17, 0) if hole else f)


def _b_cad_compare(pool, rng):
    from scipy import ndimage
    a = ndimage.gaussian_filter(rng.random((200, 240)), 1.8)
    a = (a - a.min()) / np.ptp(a)
    b = a + 0.01 * rng.standard_normal(a.shape)
    x, y = np.meshgrid(np.linspace(-1, 25, 10), np.linspace(-1, 21, 8))
    calc = {"nodes_mm": np.column_stack([x.ravel(), y.ravel()]), "displacement_mm": np.zeros((x.size, 2))}
    return (a, b, calc), {"mm_per_px": 0.1, "origin_px": (0, 0), "noise_pairs": 4}


def _b_cable():
    # 電線(2026-12-27): 太さ 2 mm、10 g/m を片端でつかむ。
    import softrod
    return softrod.cable_properties(source="probe", diameter_mm=2.0, bend_nmm2=5000.0, mass_g_per_m=10.0)


def _b_cable_properties(pool, rng):
    return (), {"source": "probe", "diameter_mm": 2.0, "young_mpa": 1000.0, "mass_g_per_m": 10.0}


def _b_cable_shape(pool, rng):
    return (_b_cable(), 200.0, [{"at_mm": 0, "point_mm": (0, 0, 0), "direction": (1, 0, 0)}]), {"elements": 16, "other_starts": 1}


def _b_cable_stiffness(pool, rng):
    import softrod
    r = softrod.cable_shape(_b_cable(), 300.0, [{"at_mm": 0, "point_mm": (0, 0, 0), "direction": (1, 0, 0)}], elements=20, other_starts=0)
    return (r["points_mm"],), {"mass_g_per_m": 10.0, "free_end": True, "checked_plain": True}


def _b_hull_gap(pool, rng):
    # 凸包の隙間(2026-11-15): 面が向き合う箱 2 つ(x に 0.25 離す)。tol / max_iter は止める条件だけで、
    # Wolfe の方法は数反復で厳密な点に着くので答えを動かさない(tools/ledger_gaps.KNOB_EXEMPT に理由)。
    g = np.array(np.meshgrid([0, 1], [0, 1], [0, 1])).reshape(3, -1).T.astype(float)
    return (g, g * [1.5, 0.7, 0.7] + [1.25, 0.2, -0.3]), {}


def _b_road_surface(pool, rng):
    # 道の面(2026-11-15): 直線 20 m → 左の円弧(半径 25 m)、勾配 5 %、後半で片勾配へすりつける。extent を
    # 渡さない(margin が効く)。terrain は渡さない: blend_start / blend_width は terrain を渡したときだけ読む
    # (tools/ledger_gaps.KNOB_EXEMPT に理由、tests/test_road_surface_heightmap.py が効くことを確かめる)。
    import drivelateral as DL
    a = DL.clothoid_points(20.0, np.arange(0.0, 20.01, 0.5))
    b = DL.clothoid_points(20.0, np.arange(0.5, 20.01, 0.5), kappa0=0.04, kappa1=0.04, start=(20.0, 0.0))
    s = np.r_[np.arange(0.0, 20.01, 0.5), 20.0 + np.arange(0.5, 20.01, 0.5)]
    road = {"x": np.r_[a["points"][:, 0], b["points"][:, 0]], "y": np.r_[a["points"][:, 1], b["points"][:, 1]],
            "z": 0.05 * s, "s": s, "heading": np.r_[a["heading"], b["heading"]],
            "curvature": np.r_[a["curvature"], b["curvature"]], "beta": np.clip((s - 15.0) / 10.0, 0.0, 1.0),
            "rate": np.full_like(s, 0.06)}
    return (road,), {"cell": 0.25}


def _b_heightmap_camera(pool, rng):
    # 高さ図を深度カメラで撮る(2026-11-15): 丘のある 6 m × 5 m の面を高さ 1.2 m から斜めに。深度は 0.5〜6 m に
    # 散るので near 0.8・max_range 4.0 の倍と半分で当たる画素が変わる。雑音 σ_d 0.05 px で baseline が効く。
    ny, nx = 100, 120
    yy, xx = np.mgrid[0:ny, 0:nx]
    x, y = (xx + 0.5) * 0.05, (yy + 0.5) * 0.05
    h = 0.4 * np.exp(-((x - 4.0) ** 2 + (y - 2.5) ** 2) / 0.5) + 0.03 * x
    C, T = np.array([0.5, 2.5, 1.2]), np.array([4.0, 2.5, 0.0])
    zc = (T - C) / np.linalg.norm(T - C)
    xc = np.cross(zc, [0.0, 0.0, 1.0])
    xc /= np.linalg.norm(xc)
    R = np.stack([xc, np.cross(zc, xc), zc])
    K = np.array([[40.0, 0.0, 23.5], [0.0, 40.0, 17.5], [0.0, 0.0, 1.0]])
    return (h, (R, -R @ C), K), {"cell": 0.05, "near": 0.8, "max_range": 4.0, "disparity_sigma": 0.05}


def _b_walk_contact_lp(pool, rng):
    # 斜め 45 度の向きの斜面に 2 本の足。tan(傾き) = 0.85 μ なので、多角錐が 4 面だと摩擦が足りず(cos 45°)、
    # 8 面(既定)・16 面では足りる —— n_facets が効く入力。
    mu = 0.6
    th, az = np.arctan(0.85 * mu), np.radians(45.0)
    n = np.array([np.sin(th) * np.cos(az), np.sin(th) * np.sin(az), np.cos(th)])
    P = np.array([[0.1, -0.1, 0.0], [-0.1, 0.1, 0.0]])
    return (P, np.tile(n, (2, 1)), np.array([0.0, 0.0, 0.8]), 30.0, mu), {}


def _fuzz_lane():
    """車線5 opの形と単位が揃った小さい合成入力 / coherent synthetic lane inputs."""
    rgb = np.full((64, 64, 3), 0.18)
    rgb[:, 12:15] = 0.9
    rgb[:, 49:52] = (0.9, 0.75, 0.05)
    K = np.array([[32.0, 0.0, 31.5], [0.0, 32.0, 31.5], [0.0, 0.0, 1.0]])
    R = np.diag([1.0, -1.0, -1.0])
    C = np.array([0.0, 0.0, 8.0])
    y = np.linspace(0.0, 12.0, 41)
    left = {"valid": True, "coefficients": np.array([-1.75, 0.01, 0.0]),
            "observed_y": np.array([0.0, 12.0]), "confidence": 0.9}
    right = {"valid": True, "coefficients": np.array([1.75, 0.01, 0.0]),
             "observed_y": np.array([0.0, 12.0]), "confidence": 0.9}
    labels = np.zeros((121, 61), np.int16)
    labels[58:63, 6:55] = 1
    H = np.array([[0.06, 0.0, -1.8], [0.0, -0.1, 12.0], [0.0, 0.0, 1.0]])
    lane = {"path": np.c_[0.01 * y, y], "lane_width": 3.5, "pixel_to_world": H}
    return {"rgb": rgb, "K": K, "R": R, "t": -R @ C, "y": y,
            "left": left, "right": right, "labels": labels, "lane": lane}


def _b_lane_color(pool, rng):
    f = _fuzz_lane()
    return (f["rgb"], {}), {}


def _b_lane_topview(pool, rng):
    f = _fuzz_lane()
    return (f["rgb"], f["K"], f["R"], f["t"]), {"extent": 8.0, "res": 0.125}


def _b_lane_boundary(pool, rng):
    f = _fuzz_lane()
    y = f["y"]
    # Keep borderline off-line points: changing initial_outlier_weight must exercise
    # the robust fit instead of testing the knob on an exactly perfect line.
    local_rng = np.random.default_rng(7)
    good = np.c_[-1.75 + 0.01 * y + local_rng.normal(0.0, 0.03, len(y)), y]
    for _ in range(5):
        outlier_y = local_rng.uniform(0.0, 12.0, 20)
        outlier_x = (-1.75 + 0.01 * outlier_y
                     + local_rng.choice([-1.0, 1.0], 20) * local_rng.uniform(0.08, 0.25, 20))
    return (np.vstack([good, np.c_[outlier_x, outlier_y]]),), {"side": "left", "seed": 0}


def _b_lane_center(pool, rng):
    f = _fuzz_lane()
    return (f["left"], f["right"]), {}


def _b_lane_stop(pool, rng):
    f = _fuzz_lane()
    return (f["labels"], f["lane"]), {}


def _b_vial_moving_track(pool, rng):
    """Return a motion path and a faint stationary scratch for tracker knobs.

    The inter-frame step lies between the half-default (5 px) and default
    (10 px) ``max_displacement_px`` values.  Thus changing the public linkage
    radius changes track IDs.  The moving 1x2 target is retained by the default
    ``min_area_px=2`` but rejected at 4 px.  The stationary 2x2 patch lies
    between the 0.0275 and 0.055 ``static_threshold`` probe values.  All three
    public controls therefore change a non-degenerate video result.

    連続フレームで 7 px 動く明るい 1x2 標的と、淡い静止 2x2 傷を返す。これは
    ``max_displacement_px`` の半分の既定値 5 px と既定値 10 px の間にあり、
    ``min_area_px=2`` と 4、および ``static_threshold=0.0275`` と 0.055 の
    間にも入る。非退化な動画上で 3 つの公開パラメータが実際に効くことを確かめる。
    """
    frames = np.zeros((4, 32, 32), dtype=float)
    for frame, row in enumerate((4, 11, 18, 25)):
        frames[frame, row:row + 1, 14:16] = 0.8
        frames[frame, 14:16, 4:6] = 0.04
    return (frames,), {"threshold": 0.2, "min_area_px": 2}


# --- camview(2026-12-27): 24x32 の小さい画像で、箱・床・深さをその場で描いて渡す --- #
def _cam_view(eye=(3.0, -2.0, 1.5)):
    import camview
    import render3d
    cam = camview.camera_model([[30.0, 0, 15.5], [0, 30.0, 11.5], [0, 0, 1.0]], (32, 24), render3d.look_at(eye, (0.0, 0.0, 0.0)),
                               axes="opengl", direction="world_to_camera")
    return cam, camview.view_render(cam, [{"box": {"center": (0, 0, 0), "size": (1, 1, 1)}, "id": 4}])


def _cam_mesh():
    V = np.array([[x, y, z] for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)])
    return V, np.array([[0, 1, 3], [0, 3, 2], [4, 7, 5], [4, 6, 7], [0, 5, 1], [0, 4, 5], [2, 3, 7], [2, 7, 6]])


def _cam_convention(pool, rng):
    import camview
    cam = _cam_view()[0]
    P = rng.uniform(-0.5, 0.5, (8, 3))
    return (cam.pose("opengl", "camera_to_world"), cam.K, P, camview.view_points_to_pixels(cam, P)["uv"]), {}


def _cam_views():
    return [(c, v["object_id"], v["depth"]) for c, v in (_cam_view(), _cam_view((-2.0, 3.0, 1.0)))]


def _cam_uv(rng):
    return rng.uniform((8, 6), (24, 18), (6, 2))


_CAMVIEW_ENTRIES = {
    "camera_model": lambda pool, rng: ((_cam_view()[0].K, (32, 24), np.eye(4)), {"axes": "opencv", "direction": "world_to_camera"}),
    "camera_pose_convert": lambda pool, rng: ((_cam_view()[0].pose("opengl", "world_to_camera"), "opengl", "world_to_camera"), {}),
    "camera_convention_find": _cam_convention,
    "view_points_to_pixels": lambda pool, rng: ((_cam_view()[0], rng.uniform(-0.5, 0.5, (8, 3))), {}),
    "view_render": lambda pool, rng: ((_cam_view()[0], _cam_mesh()), {}),
    "view_visible_points": lambda pool, rng: ((_cam_view()[0], rng.uniform(-0.5, 0.5, (8, 3)), _cam_view()[1]["depth"]), {}),
    "view_visible_share": lambda pool, rng: ((_cam_view()[0], _cam_mesh()), {}),
    "view_pixels_to_rays": lambda pool, rng: ((_cam_view()[0], _cam_uv(rng)), {}),
    "view_pixels_to_points": lambda pool, rng: ((_cam_view()[0], _cam_uv(rng), _cam_view()[1]["depth"]), {}),
    "view_ray_hits": lambda pool, rng: ((_cam_view()[0], _cam_uv(rng), _cam_mesh()), {}),
    "view_region_to_points": lambda pool, rng: ((_cam_view()[0], _cam_view()[1]["depth"]), {"box_xyxy": (8, 6, 24, 18)}),
    "view_box_to_floor": lambda pool, rng: ((_cam_view()[0], np.array([[10.0, 6.0, 20.0, 18.0]])), {"floor_point": (0, 0, -0.5)}),
    "view_point_uncertainty": lambda pool, rng: ((_cam_view()[0], _cam_uv(rng), 3.0), {"depth_sd": 0.01, "pixel_sd": 0.5}),
    "view_carry_to_points": lambda pool, rng: ((_cam_views(), rng.uniform(-0.5, 0.5, (8, 3))), {}),
    "view_carry_to_faces": lambda pool, rng: ((_cam_views(), *_cam_mesh()), {}),
    "view_carry_to_image": lambda pool, rng: ((_cam_view()[0], _cam_view()[1]["depth"], _cam_views()[1:]), {}),
}


def _plane_xy():
    """24 x 16 の格子点に穴を 1 つ。"""
    q = np.stack(np.meshgrid(np.arange(24.0), np.arange(16.0)), -1).reshape(-1, 2)
    return q[np.hypot(*(q - 8).T) > 3.5]


def _plane_f(rng):
    import planeconv
    return planeconv.plane_frame(point=rng.normal(size=3), normal=rng.normal(size=3) + (0, 0, 4))


def _plane_poly():
    import planeconv
    return planeconv.plane_points_to_polygon(_plane_xy())


_PLANECONV_ENTRIES = {
    "plane_points_to_xy": lambda pool, rng: ((_plane_f(rng), rng.normal(size=(20, 3))), {}),
    "plane_xy_to_points": lambda pool, rng: ((_plane_f(rng), _plane_xy()), {}),
    "plane_points_to_polygon": lambda pool, rng: ((_plane_xy(),), {}),
    "plane_polygon_to_region": lambda pool, rng: ((_plane_poly(), 0.5), {}),
    "plane_polygon_to_points": lambda pool, rng: ((_plane_f(rng), _plane_poly()), {"step": 0.5, "fill": True}),
}


def _solid_ball():
    import solidconv
    return solidconv.mesh_from_shape({"sphere": {"center": (0, 0, 0), "radius": 5}}, 24)


def _section_example(name):
    """Use the worked mesh cuts as typed probe inputs. / メッシュ切断の作業例を台帳探針に使う。"""
    from examples import section_dimensions as example

    if name == "section_wall_thickness":
        return (example._bar_cut(),), {"noise_mm": .0005, "step_mm": .07}
    if name == "section_holes":
        return (example._plate_cut(other_samples=16),), {"noise_mm": .0005}
    return (example._sheet_cut(),), {"noise_mm": .0005, "k_factor": .4}


_SOLIDCONV_ENTRIES = {
    "mesh_extrude_polygon": lambda pool, rng: ((_plane_poly(), float(rng.uniform(1, 5))), {}),
    "mesh_revolve_polygon": lambda pool, rng: ((_plane_poly()["rings"][0] + 3, 24), {}),
    "mesh_from_shape": lambda pool, rng: (({"box": {"center": rng.normal(size=3), "size": (4, 3, 2)}},), {}),
    "mesh_cut_by_plane": lambda pool, rng: ((_solid_ball(), _plane_f(rng)), {}),
    "mesh_shadow_region": lambda pool, rng: ((_solid_ball(), _plane_f(rng), 0.5), {}),
    "section_wall_thickness": lambda pool, rng: _section_example("section_wall_thickness"),
    "section_holes": lambda pool, rng: _section_example("section_holes"),
    "bent_sheet": lambda pool, rng: _section_example("bent_sheet"),
}


def _posetree_pose(rng, of="part", seen_from="camera"):
    import posetree
    from scipy.spatial.transform import Rotation
    T = np.eye(4)
    T[:3, :3] = Rotation.from_rotvec(rng.normal(size=3)).as_matrix()
    T[:3, 3] = rng.normal(size=3)
    return posetree.frame_pose(T, of=of, seen_from=seen_from, layout="matrix", unit="m", sd_axis_length=0.001,
                               sd_axis_deg=0.1)


def _posetree_tree(rng):
    import posetree
    return posetree.frame_tree([_posetree_pose(rng), _posetree_pose(rng, "camera", "base")], unit="mm")


def _posefit_marks(rng):
    """立方体の角 8 つを 300 mm 先に置いた画像の点(雑音 0.1 画素)。"""
    from scipy.spatial.transform import Rotation
    P = np.stack(np.meshgrid([-20.0, 20.0], [-20.0, 20.0], [-20.0, 20.0]), -1).reshape(-1, 3)
    K = np.array([[900.0, 0.0, 320.0], [0.0, 900.0, 240.0], [0.0, 0.0, 1.0]])
    h = (P @ Rotation.from_rotvec(0.4 * rng.normal(size=3)).as_matrix().T + [5.0, -8.0, 300.0]) @ K.T
    return P, h[:, :2] / h[:, 2:] + rng.normal(0, 0.1, (8, 2)), K


def _posefit_pairs(rng, n=8):
    """手先のカメラ 1 台と固定の板。腕の姿勢 n 個と、そのときカメラから見た板(雑音 0.1 mm・0.05 度)。"""
    import posetree
    from scipy.spatial.transform import Rotation

    def rigid(turn, move):
        T = np.eye(4)
        T[:3, :3], T[:3, 3] = Rotation.from_rotvec(turn).as_matrix(), move
        return T

    X, W = rigid([0.1, 0.0, 1.5], [30.0, -20.0, 80.0]), rigid([0.0, 0.0, 0.2], [600.0, 0.0, 0.0])
    hands = [rigid(rng.uniform(-0.6, 0.6, 3), rng.uniform(-100, 100, 3)) for _ in range(n)]
    boards = [rigid(0.001 * rng.normal(size=3), 0.1 * rng.normal(size=3)) @ np.linalg.inv(h @ X) @ W for h in hands]
    kw = {"layout": "matrix", "unit": "mm"}
    return ([posetree.frame_pose(h, of="hand", seen_from="base", **kw) for h in hands],
            [posetree.frame_pose(b, of="board", seen_from="camera", **kw) for b in boards])


_POSETREE_ENTRIES = {
    "frame_pose": lambda pool, rng: ((_posetree_pose(rng)["matrix"],),
                                     {"of": "part", "seen_from": "camera", "layout": "matrix", "unit": "m"}),
    "frame_pose_as": lambda pool, rng: ((_posetree_pose(rng), "matrix"), {"unit": "mm"}),
    "frame_tree": lambda pool, rng: (([_posetree_pose(rng), _posetree_pose(rng, "camera", "base")],), {"unit": "mm"}),
    "frame_lookup": lambda pool, rng: ((_posetree_tree(rng),), {"of": "part", "seen_from": "base"}),
    "frame_from_marks": lambda pool, rng: (_posefit_marks(rng), {"uv_order": "column_row", "of": "part",
                                                                 "seen_from": "camera", "unit": "mm"}),
    "frame_hand_eye": lambda pool, rng: (_posefit_pairs(rng), {"camera": "camera", "mounted_on": "hand", "unit": "mm"}),
}


OP_ARG_BUILDERS = {
    **{__import__("opssolidconv").NAMES[k]: v for k, v in _SOLIDCONV_ENTRIES.items()},
    **{__import__("opsplaneconv").NAMES[k]: v for k, v in _PLANECONV_ENTRIES.items()},
    **{__import__("opscamview").NAMES[k]: v for k, v in _CAMVIEW_ENTRIES.items()},
    **{__import__("opsposetree").NAMES[k]: v for k, v in _POSETREE_ENTRIES.items()},
    **_MV_BUILDERS,
    "archive_probe": lambda pool, rng: ((_archive_probe_payload(),), {}),
    "archive_list": lambda pool, rng: ((_archive_probe_payload(),), {}),
    "archive_extract": _b_archive_extract,
    "archive_create": lambda pool, rng: (({"probe.txt": b"fullseye archive probe\n"}, "zip"), {}),
    "track_moving_particles": _b_vial_moving_track,
    "symmetry_difference_map": _b_symmetry_comparison,
    "symmetry_score": _b_symmetry_comparison,
    # --- CT のスキャン方式(2026-11-02): 体積・投影の形は幾何(8 view・8^3)と合わせる --- #
    "ct_forward_project": lambda pool, rng: ([np.ones((8, 8, 8)), pool["ctgeometry"][0]], {}),
    "os_sart_reconstruct": lambda pool, rng: ([pool["projstack"][0], pool["ctgeometry"][0]],
                                              {"n_iter": 1, "n_subsets": 4}),
    "fringe_ftp_phase": _b_fringe_ftp,
    "plenoptic_system": _b_plenoptic_system,
    # --- 光弾性(photoelastic、2026-10-23): 単位つきの必須引数を SI の桁で渡す --- #
    "retardation_from_birefringence": _b_photoel_birefringence,
    "photoelastic_retardation": _b_photoel_retardation,
    "cubic_photoelastic_birefringence": _b_photoel_cubic,
    "retardation_unwrap_multiwavelength": _b_photoel_unwrap,
    "photoelastic_phase_estimate": _b_photoel_phase_estimate,
    "plenoptic_capture": _b_plenoptic_capture,
    "plenoptic_mla_calibrate": _b_plenoptic_mla_calibrate,
    "plenoptic_decode": _b_plenoptic_decode,
    "plenoptic_refocus_depth": _b_plenoptic_refocus_depth,
    "equirect_from_cubemap": _b_omni_cubemap,
    "equirect_from_fisheye_pair": _b_omni_fisheye_pair,
    "equirect_from_perspectives": _b_omni_perspectives,
    "ods_render": _b_omni_ods_render,
    "video360_viewport_track": _b_omni_viewport_track,
    "equirect_rotate": _b_omni_rotate,
    "ods_depth_to_disparity": _b_omni_depth_to_disparity,
    "s_psnr": _b_omni_psnr,
    "ws_psnr": _b_omni_psnr,
    "equirect_stabilize": _b_omni_stabilise,
    # --- 測定システム解析 / 測定の不確かさ(表の列が合わないと一度も計算しない) --- #
    "perpetual_step": _b_perpetual_state,
    "perpetual_render": _b_perpetual_state,
    "perpetual_loop_seam": _b_perpetual_loop_seam,
    "msa_anova_table": _b_msa_table,
    "msa_gauge_rr": _b_msa_table,
    "msa_bias_linearity": _b_msa_bias,
    "msa_attribute_agreement": _b_msa_attribute,
    "gum_standard_uncertainty": _b_gum_shape,
    "gum_propagate": _b_gum_budget,
    "gum_expanded": _b_gum_budget,
    "gum_monte_carlo": _b_gum_mc,
    "gum_validate": _b_gum_validate,
    # --- コヒーレント結像とスペックル(物理量の窓と本物のスペックルを組む) ---- #
    "coherent_image": _b_coherent_image,
    "speckle_field": _b_speckle_field,
    "speckle_statistics": _b_speckle_statistics,
    "laser_line_coherent": _b_laser_line_coherent,
    "triangulation_speckle_limit": _b_triangulation_speckle_limit,
    "speckle_reduction": _b_speckle_reduction,
    # --- 光切断(本物の光条・装置の幾何・既知の高さの的から組む) ------------- #
    "laser_line_center_centroid": _b_ls_center,
    "laser_line_center_gauss": _b_ls_center,
    "laser_line_center_steger": _b_ls_center,
    "light_section_rig": _b_light_section_rig,
    "light_section_targets": _b_light_section_targets,
    "light_section_render": _b_light_section_render,
    "light_plane_calibrate": _b_light_plane_calibrate,
    "light_section_profile": _b_light_section_profile,
    "light_section_scan": _b_light_section_scan,
    "light_section_height_map": _b_light_section_height_map,
    "light_section_speckle_floor": _b_light_section_speckle_floor,
    "light_section_uncertainty_budget": _b_light_section_uncertainty_budget,
    "light_section_floor_sweep": _b_light_section_floor_sweep,
    # --- HDR・露出融合(EMVA 1288 のセンサで撮った本物の露出の列から組む) ---- #
    "camera_response_debevec": _b_camera_response_debevec,
    "camera_response_robertson": _b_camera_response_robertson,
    "camera_response_linear": _b_camera_response_linear,
    "hdr_merge": _b_hdr_merge,
    "exposure_fusion_mertens": _b_exposure_fusion_mertens,
    "hdr_exposure_series_simulate": _b_hdr_exposure_series_simulate,
    "hdr_radiance_error": _b_hdr_radiance_error,
    "hdr_dynamic_range": _b_hdr_dynamic_range,
    # --- 偏光からの形状復元(凸のドームの解析的な法線から組む) --------------- #
    "sfp_dolp_model": _b_sfp_dolp_model,
    "dolp_to_zenith": _b_dolp_to_zenith,
    "aolp_to_azimuth": _b_aolp_to_azimuth,
    "sfp_render": _b_sfp_render,
    "sfp_normals": _b_sfp_normals,
    "sfp_disambiguate": _b_sfp_disambiguate,
    "sfp_estimate_index": _b_sfp_estimate_index,
    "sfp_height": _b_sfp_height,
    # --- 大域光輸送(V 溝の断面と輸送行列から組む。プールの table は印が無く拒まれる) --- #
    "groove_profile": _b_groove_profile,
    "form_factors_2d": _b_form_factors_2d,
    "transport_matrix_radiosity": _b_transport_matrix_radiosity,
    "high_frequency_patterns": _b_high_frequency_patterns,
    "render_transport": _b_render_transport,
    "separate_direct_global": _b_separate_direct_global,
    "fringe_multipath_phase_error": _b_fringe_multipath_phase_error,
    "predict_fringe_phase_error": _b_predict_fringe_phase_error,
    "micro_phase_decode": _b_micro_phase_decode,
    "tof_multipath_phase": _b_tof_multipath_phase,
    "tof_transport_depth": _b_tof_transport_depth,
    # --- 超音波の積層と SAM(Si のダイ + 接合層の積層から組む。プールの table は印が無く拒まれる) --- #
    "acoustic_material_table": _b_acoustic_material_table,
    "acoustic_layer_stack": _b_acoustic_layer_stack,
    "acoustic_interface_coefficients": _b_acoustic_interface_coefficients,
    "pulse_echo_ascan": _b_pulse_echo_ascan,
    "sam_cscan": _b_sam_cscan,
    "echo_phase_polarity": _b_echo_phase_polarity,
    "sam_frequency_tradeoff": _b_sam_frequency_tradeoff,
    "emva_highpass": _b_emva_highpass,
    "emva_spectrogram": _b_emva_spectrogram,
    "emva_total_snr": _b_emva_total_snr,
    "emva_exposure_for_snr": _b_emva_exposure_for_snr,
    "emva_photon_exposure": _b_emva_photon_exposure,
    "emva_bspline_regression": _b_emva_bspline_regression,
    "emva_ptc_linearity_check": _b_emva_ptc_linearity_check,
    "emva_noise_whiteness": _b_emva_noise_whiteness,
    "emva_filter_distortion": _b_emva_filter_distortion,
    "emva_general_sensitivity": _b_emva_general_sensitivity,
    "emva_general_nonuniformity": _b_emva_general_nonuniformity,
    "emva_general_relative_qe": _b_emva_general_relative_qe,
    # --- 検出確率(POD、MIL-HDBK-1823A)。表の列と回帰の表は自分で組む ------- #
    "pod_ahat_fit": _b_pod_ahat_fit,
    "pod_from_ahat": _b_pod_from_ahat,
    "pod_hitmiss_fit": _b_pod_hitmiss_fit,
    "pod_false_call": _b_pod_false_call,
    "pod_decision_tradeoff": _b_pod_decision_tradeoff,
    "proportion_interval": _b_proportion_interval,
    "trials_for_all_success": _b_trials_for_all_success,
    "anomaly_image_auroc": _b_anomaly_image_auroc,
    "anomaly_pixel_auroc": _b_anomaly_pixel_auroc,
    "anomaly_pro": _b_anomaly_pro,
    "anomaly_region_overlap": _b_anomaly_region_overlap,
    "anomaly_pixel_f1_max": _b_anomaly_pixel_f1_max,
    "anomaly_image_f1_max": _b_anomaly_image_f1_max,
    "anomaly_operating_point": _b_anomaly_operating_point,
    "patch_features": _b_patch_features,
    "patchdist_fit": _b_patchdist_fit,
    "patchdist_score": _b_patchdist_score,
    "good_shape_outline": lambda pool, rng: ((_good_outlines(rng, 1)[0],), {}),
    "good_shape_model": lambda pool, rng: ((_good_outlines(rng, 12),), {}),
    "good_shape_inspect": _b_good_shape("inspect"),
    "good_shape_calibrate": _b_good_shape("calibrate"),
    "good_shape_drift": _b_good_shape("drift"),
    "drift_baseline": lambda pool, rng: ((_drift_streams(rng, 200), 3.5), {}),
    "drift_monitor": _b_drift_monitor,
    "drift_audit_check": _b_drift_audit_check,
    "scratch_reference": lambda pool, rng: ((_line_pictures(rng, 3),), dict(_LINE_KW)),
    "line_reference": lambda pool, rng: ((_line_pictures(rng, 3),), dict(_LINE_KW)),
    "scratch_regions": _b_line_picture,
    "line_defects": _b_line_picture,
    "illuminant_estimate": lambda pool, rng: ((_grey_scene(rng),), {}),
    "white_balance": _b_white_balance,
    "rs_distort": _b_rs_picture, "rs_correct": _b_rs_picture, "rs_estimate_motion": _b_rs_estimate_motion,
    "rs_estimate_from_line": _b_rs_estimate_from_line,
    "patchbank_fit": _b_patchbank_fit,
    "patchbank_score": _b_patchbank_score,
    "varmodel_alignment": _b_varmodel_alignment,
    "varmodel_band_k": _b_varmodel_band_k,
    "varmodel_fit": _b_varmodel_fit,
    "varmodel_calibrate": _b_varmodel_calibrate,
    "varmodel_score": _b_varmodel_score,
    # --- flyvision(ハエ視葉)の消費 6 op(形の噛み合う入力を組む) ------------ #
    "fly_hex_resample": _b_fly_resample,
    "fly_emd_response": _b_fly_emd,
    "fly_lgmd_eta": _b_fly_lgmd,
    "fly_tau_from_expansion": _b_fly_tau,
    "fly_hs_readout": _b_fly_hs,
    "fly_dsi": _b_fly_dsi,
    "fly_view_plane_texture": _b_fly_plane,
    "sampling_alias_distance": _b_alias_distance,
    "fly_expansion_readout": _b_fly_expansion,
    "traj_tau_dot": _b_traj_tau,
    "lattice_moire_peak": _b_moire_peak,
    # --- SPC(統計的工程管理)の 4 op(形の噛み合う入力を組む) --------------- #
    "spc_xbar_r": _b_spc_xbar_r,
    "spc_cusum": _b_spc_cusum,
    "spc_ewma": _b_spc_ewma,
    "spc_capability": _b_spc_capability,
    "spc_hotelling_t2": _b_spc_hotelling_t2,
    "spc_mt_unit_space": _b_spc_mt_unit_space,
    "spc_mt_distance": _b_spc_mt_distance,
    # 表の上の MT 法(2026-12-27): 良品 1..30、不良 31..40。不良は 3 列で少しずれて重なる
    "mt_space": lambda pool, rng: ((_mt_table(rng),), {"good": list(range(1, 31))}),
    "mt_distance": lambda pool, rng: ((__import__("mtmethod").mt_space(_mt_table(rng)), _mt_table(rng)), {}),
    "mt_items": lambda pool, rng: ((_mt_table(rng), list(range(1, 31)), list(range(31, 41))), {}),
    "mt_limit": _b_mt_limit,
    "mt_ranges": lambda pool, rng: ((_mt_table(rng), list(range(1, 31)), list(range(31, 41))), {}),
    "mt_optimize": lambda pool, rng: ((_mt_table(rng), list(range(1, 31)), list(range(31, 41))), {}),
    "object_learn": lambda pool, rng: ((_mt_table(rng), list(range(1, 31)), list(range(31, 41))), {}),
    "object_judge": _b_object_judge,
    "spc_mt_sn_ratio": _b_spc_mt_sn_ratio,
    "graph_degree_summary": _b_graph_adj,
    "graph_cycle3": _b_graph_adj,
    "graph_degree_preserving_null": _b_graph_null,
    "graph_swap_symmetry": _b_graph_swap,
    "graph_edge_consensus": _b_graph_consensus,
    # --- HALCON Segmentation 章の 9 op(opssegmentation、2026-10-02) ---------- #
    "check_difference": _b_seg_check_difference,
    "class_2dim_sup": _b_seg_class_2dim_sup,
    "learn_ndim_norm": _b_seg_learn_ndim_norm,
    "class_ndim_norm": _b_seg_class_ndim_norm,
    "class_2dim_unsup": _b_seg_class_2dim_unsup,
    "classify_image_class_lut": _b_seg_classify_lut,
    "expand_gray": _b_seg_expand_gray,
    "regiongrowing_n": _b_seg_regiongrowing_n,
    "watersheds_marker": _b_seg_watersheds_marker,
    # --- セグメンテーション 第 1 陣 score/world の 16 op(opssegmentation、2026-10-02) --- #
    "seg_confusion_table": _b_segeval_seg_confusion_table,
    "seg_dice_jaccard": _b_segeval_seg_dice_jaccard,
    "seg_boundary_f": _b_segeval_seg_boundary_f,
    "seg_hausdorff": _b_segeval_seg_hausdorff,
    "seg_mean_surface_distance": _b_segeval_seg_mean_surface_distance,
    "seg_under_over_segmentation": _b_segeval_seg_under_over_segmentation,
    "seg_object_counts_match": _b_segeval_seg_object_counts_match,
    "seg_score_card": _b_segeval_seg_score_card,
    "world_blobs_touching": _b_segworld_world_blobs_touching,
    "world_grains_voronoi": _b_segworld_world_grains_voronoi,
    "world_parts_with_shadow": _b_segworld_world_parts_with_shadow,
    "world_texture_regions": _b_segworld_world_texture_regions,
    "world_gradient_illumination": _b_segworld_world_gradient_illumination,
    "world_thin_structures": _b_segworld_world_thin_structures,
    "lens_area": _b_segworld_lens_area,
    "voronoi_cells": _b_segworld_voronoi_cells,
    # --- セグメンテーション 第 2 陣 contour の 10 op(opssegmentation、2026-10-02) --- #
    "snake_evolve": _b_segcontour_snake_evolve,
    "gvf_field": _b_segcontour_gvf_field,
    "chan_vese_energy": _b_segcontour_chan_vese_energy,
    "chan_vese_evolve": _b_segcontour_chan_vese_evolve,
    "morph_chan_vese": _b_segcontour_morph_chan_vese,
    "morph_geodesic_ac": _b_segcontour_morph_geodesic_ac,
    "edge_stop_g": _b_segcontour_edge_stop_g,
    "level_set_reinit": _b_segcontour_level_set_reinit,
    "drle_evolve": _b_segcontour_drle_evolve,
    "curvature_flow": _b_segcontour_curvature_flow,
    # --- セグメンテーション 第 3 陣 graph / threshold の 16 op(opssegmentation、2026-10-02) --- #
    "graph_cut_binary": _b_seggraph_graph_cut_binary,
    "alpha_expansion": _b_seggraph_alpha_expansion,
    "statistical_region_merging": _b_seggraph_statistical_region_merging,
    "max_tree": _b_seggraph_max_tree,
    "area_opening_attr": _b_seggraph_area_opening_attr,
    "quasi_flat_zones": _b_seggraph_quasi_flat_zones,
    "alpha_tree": _b_seggraph_alpha_tree,
    "hierarchical_watershed": _b_seggraph_hierarchical_watershed,
    "ultrametric_contour_map": _b_seggraph_ultrametric_contour_map,
    "snic_superpixels": _b_seggraph_snic_superpixels,
    "quickshift": _b_seggraph_quickshift,
    "superpixel_quality": _b_seggraph_superpixel_quality,
    "threshold_triangle": _b_seggraph_threshold_triangle,
    "threshold_isodata": _b_seggraph_threshold_isodata,
    "threshold_kittler": _b_seggraph_threshold_kittler,
    "threshold_kapur": _b_seggraph_threshold_kapur,
    "graph_strength_growth": _b_graph_growth,
    "graph_kcore": _b_graph_kcore,
    "graph_rich_club_curve": _b_graph_rich_club,
    "graph_core_persistence": _b_graph_core_persistence,
    "graph_physarum_path": _b_physarum_graph,
    "physarum_route": _b_physarum_route,
    "graph_physarum_transport": _b_physarum_transport,
    "physarum_transport_image": _b_physarum_transport_image,
    "car_dubins_path": _b_car_poses,
    "car_reeds_shepp_path": _b_car_poses,
    "car_hybrid_astar": _b_car_hybrid_astar,
    "course_crank": _b_course_none, "course_s_curve": _b_course_none, "course_turnaround": _b_course_none,
    "course_slope": _b_course_none, "course_intersection": _b_course_none,
    "course_parallel_parking": _b_course_none, "course_crossing": _b_course_none,
    "course_road": _b_course_none, "course_loop_bend": _b_course_none, "course_loop": _b_course_none,
    "course_layout": _b_course_layout, "course_occupancy": _b_course_grid, "course_contains": _b_course_contains,
    "world_build": _b_world_build, "world_camera": _b_world_camera, "load_asset": _b_load_asset,
    "lidar_spec": _b_course_none, "lidar_scan": _b_lidar_scan,
    "ray_plane_range": _b_ray_plane, "ray_box_ranges": _b_ray_box,
    "world_move": _b_world_move,
    "relative_motion": _b_two_poses, "foe_from_motion": _b_K_T, "flow_from_depth_motion": _b_depth_K_T,
    "ttc_truth": _b_ttc_truth, "ttc_from_flow": _b_ttc_flow, "ttc_from_scale": _b_ttc_scale, "ttc_from_range": _b_ttc_range,
    "label_extent": _b_label_extent,
    "rss_params": _b_course_none, "rss_stopping_distance": _b_rss_stop, "rss_longitudinal_same": _b_rss_two_v,
    "rss_longitudinal_opposite": _b_rss_two_v, "rss_lateral": _b_rss_lat, "rss_longitudinal_check": _b_rss_check,
    "rss_lateral_check": _b_rss_lat_check, "rss_worst_case_gap": _b_rss_worst, "rss_worst_case_gap_opposite": _b_rss_worst,
    "rss_worst_case_gap_lateral": _b_rss_worst_lat,
    "foe_from_flow": _b_foe_flow,
    "perlin2": _b_xy_grid, "fbm_params": _b_fbm_p, "fbm_height": _b_fbm_field, "fbm_gradient": _b_fbm_field,
    "radial_periodogram": _b_field_dx, "spectral_slope": _b_slope, "course_distance": _b_course_xy,
    "terrain_params": _b_terrain_p, "terrain_height": _b_terrain_field, "terrain_gradient": _b_terrain_field,
    "terrain_mesh": _b_terrain_mesh, "world_apply_terrain": _b_world_terrain, "material_params": _b_seed_only,
    "world_materials": _b_world_view, "tree_mesh": _b_tree, "pedestrian_mesh": _b_ped, "crosswalk_mesh": _b_crosswalk,
    "add_mesh_object": _b_add_mesh, "scatter_offroad": _b_scatter, "mesh_signed_volume": _b_mesh_vol,
    "ball_params": _b_course_none, "impact_params": _b_course_none, "flight_vacuum": _b_flight_vac,
    "flight_ode": _b_flight_ode, "flight_simulate": _b_flight_sim, "flight_state_at": _b_flight_state,
    "magnus_lift_coefficient": _b_spin_ratio, "drag_coefficient_sphere": _b_reynolds, "bounce": _b_bounce,
    "contact_angular_momentum": _b_contact_L, "apex_sequence": _b_apex_seq, "bounce_total_time": _b_bounce_time,
    "restitution_from_apexes": _b_apexes, "restitution_from_intervals": _b_intervals, "fit_parabola": _b_t_p,
    "flight_fit": _b_flight_fit, "fit_aero": _b_fit_aero, "fit_spin": _b_fit_spin, "fit_spin_aero": _b_fit_spin_aero, "fit_bounce": _b_fit_bounce,
    "slide_stop_distance": _b_slide, "incline_slip_angle": _b_mu, "mu_from_stop_distance": _b_mu_from_stop,
    "roll_slide_state": _b_roll_slide, "tether_simulate": _b_tether, "pendulum_period": _b_pendulum,
    "cup_catch_check": _b_cup,
    "thrust_ode": _b_thrust_ode, "thrust_fit": _b_thrust_tp, "drag_fit": _b_thrust_tp, "ballistic_vs_thrust": _b_thrust_tp,
    "aic_from_rss": _b_aic, "time_stretch_from_gravity": _b_time_stretch,
    "ball_detect": _b_ball_img, "ball_track": _b_ball_dets, "kalman_ca": _b_kalman, "triangulate_dlt": _b_tri_dlt,
    "track_triangulate": _b_track_tri, "bounce_detect": _b_bounce_det, "marker_direction": _b_marker_dir,
    "spin_from_markers": _b_spin_markers, "spin_from_marker_sequence": _b_spin_marker_seq, "reproject": _b_reproject,
    "table_params": _b_course_none, "table_world": _b_table_world, "ball_mesh": _b_ball_mesh, "add_ball": _b_add_ball,
    "ball_set_pose": _b_ball_pose, "rotation_from_omega": _b_rot_omega, "camera_rig": _b_cam_rig,
    "ball_truth": _b_ball_truth, "icosphere": _b_icosphere,
    "racket_params": _b_course_none, "racket_impact": _b_racket_impact, "racket_hit_check": _b_hit_check,
    "aim_velocity": _b_aim, "racket_plan": _b_racket_plan, "racket_move": _b_racket_move,
    "strategy_attacker": _b_strategy, "strategy_feeder": _b_strategy, "shot_is_legal": _b_shot_legal,
    "rally_simulate": _b_rally,
    "kendama_params": _b_course_none, "elliptic_k_agm": _b_ellk, "pendulum_period_exact": _b_period_exact,
    "pendulum_launch_speed": _b_launch_speed, "pendulum_rod_simulate": _b_rod, "tether_tension_fixed": _b_tension,
    "tether_slack_angle": _b_slack_angle, "swing_up_plan": _b_kp_only, "swing_up_apex": _b_kp_only,
    "kendama_catch_check": _b_ken_catch, "kendama_simulate": _b_ken_sim, "catch_plan_ballistic": _b_kp_only,
    "noisy_perceiver": _b_perceiver, "catch_success_rate": _b_success,
    "ken_mesh": _b_ken_mesh, "add_ken": _b_add_ken, "ken_set_pose": _b_ken_pose, "string_mesh": _b_string_mesh,
    "add_string": _b_add_string, "string_set": _b_string_set, "kendama_world": _b_ken_world,
    "kendama_rig": _b_ken_rig, "ken_truth": _b_ken_truth,
    "catch_plan_staged": _b_staged, "swing_up_lift": _b_staged, "parabola_fit_g": _b_parabola_g, "hole_detect": _b_hole_img,
    "kendama_pose": _b_kendama_pose, "kendama_clearance": _b_ken_clear, "camera_perceiver": _b_cam_perceiver,
    "kendama_combo_simulate": _b_kendama_combo,
    "long_params": _b_long_params, "road_profile": _b_road_profile, "road_eval": _b_road_eval,
    "long_simulate": _b_long_simulate, "long_energy_residual": _b_long_energy_residual,
    "stopping_distance_grade": _b_stopping_distance_grade, "stop_line_plan": _b_stop_line_plan, "plan_command": _b_plan_command,
    "hill_hold_brake_min": _b_hill_hold_brake_min, "hill_start_rollback": _b_hill_start_rollback,
    "hill_start_command": _b_hill_start_command, "skill_test_thresholds": _b_skill_test_thresholds,
    "skill_test_score": _b_skill_test_score,
    "crossing_timing_check": _b_crossing_timing,
    "crossing_gate_state": _b_gate_state,
    "crossing_lamp_signal": _b_lamp_signal,
    "lamp_pair_phase": _b_lamp_phase,
    "crossing_clear_time": _b_clear_time,
    "exit_room_check": _b_exit_room,
    "crossing_stop_check": _b_stop_check,
    "track_sight_distance": _b_track_sight,
    "sight_triangle_distance": _b_sight_triangle,
    "priority_rule": _b_priority,
    "conflict_zone_intervals": _b_conflict_zone,
    "obstruction_decel": _b_obstruction,
    "crosswalk_overtake_check": _b_cw_overtake,
    "crosswalk_stopped_vehicle_check": _b_cw_stopped,
    "no_stopping_zones": _b_no_stop_zones,
    "legal_stop_intervals": _b_legal_stops,
    "parking_position_check": _b_parking_check,
    "overtake_requirement": _b_overtake_req,
    "overtake_return_gap": _b_overtake_return,
    "no_overtaking_zones": _b_no_pass_zones,
    "overtake_permitted": _b_overtake_permitted,
    "overtaken_conduct_check": _b_overtaken_conduct,
    "lane_change_follower_decel": _b_lc_follower,
    "lane_change_permitted": _b_lc_permitted,
    "roundabout_entry_check": _b_ra_entry,
    "roundabout_signal_point": _b_ra_signal_point,
    "roundabout_signal_check": _b_ra_signal_check,
    "crest_sight_distance": _b_crest_sight,
    "crest_safe_speed": _b_crest_speed,
    "hill_meeting_yield": _b_hill_yield,
    "convex_mirror_image": _b_cm_image,
    "convex_mirror_misjudge": _b_cm_misjudge,
    "mirror_image_side": _b_mirror_side,
    "mirror_road_coverage": _b_mirror_cover,
    "friction_circle_usage": _b_friction_usage,
    "curve_speed_limit": _b_curve_speed,
    "design_min_radius": _b_design_radius,
    "understeer_gradient": _b_understeer,
    "steady_cornering": _b_steady_corner,
    "bicycle_model_step": _b_bicycle_step,
    "ackermann_steer_angles": _b_ackermann,
    "offtracking_circle": _b_offtracking,
    "rear_axle_path": _b_rear_axle,
    "fresnel_integrals": _b_fresnel,
    "clothoid_points": _b_clothoid_pts,
    "clothoid_design": _b_clothoid_design,
    "pure_pursuit_curvature": _b_pure_pursuit,
    "pure_pursuit_circle_offset": _b_pp_offset,
    "stanley_steer": _b_stanley,
    "stanley_straight_decay": _b_stanley_decay,
    "curvature_speed_plan": _b_speed_plan,
    "lateral_offset": _b_lateral_offset,
    "time_to_line_crossing": _b_tlc,
    "turn_maneuver_check": _b_turn_check,
    "mirror_reflection_matrix": _b_mirror_matrix,
    "mirror_virtual_camera": _b_mirror_vcam,
    "mirror_aim_normal": _b_mirror_aim,
    "convex_mirror_fov": _b_convex_fov,
    "mirror_blind_zone": _b_mirror_blind,
    "check_sequence_score": _b_check_seq,
    "signal_phase_plan": _b_signal_plan,
    "signal_state": _b_signal_state,
    "predict_amber_onset": _b_predict_amber,
    "dilemma_zone": _b_dilemma,
    "flash_frequency": _b_flash_freq,
    "aliased_frequency": _b_aliased,
    "siren_signal": _b_siren,
    "doppler_shift": _b_doppler_shift,
    "doppler_track": _b_doppler_track,
    "tdoa_bearing": _b_tdoa,
    "yield_maneuver_check": _b_yield_check,
    "bus_departure_yield_check": _b_bus_yield,
    "idm_accel": _b_idm_accel, "idm_equilibrium_gap": _b_idm_gap, "idm_platoon_simulate": _b_idm_platoon,
    "driver_style": _b_driver_style, "lateral_wobble": _b_lateral_wobble, "ou_estimate": _b_ou_estimate,
    "social_force_step": _b_social_force, "pedestrian_crossing": _b_ped_crossing,
    "occlusion_reveal_distance": _b_occl_reveal, "occlusion_visible_intervals": _b_occl_intervals,
    "occlusion_safe_speed": _b_occl_speed, "passing_gap_required": _b_pass_gap, "passing_decision": _b_pass_decision,
    "passing_simulate": _b_pass_decision, "bus_stop_rate": _b_bus_rate, "poisson_events": _b_poisson_events,
    "poisson_events_xt": _b_poisson_events_xt, "importance_risk_estimate": _b_importance_risk,
    "tile_hash": _b_tile_hash, "tile_uniform": _b_tile_hash, "pose_normalize": _b_pose_normalize, "tile_params": _b_tile_params,
    "tile_edge_crossing": _b_tile_edge, "tile_roads": _b_tile_ij, "tile_road_distance": _b_tile_xy, "tile_height": _b_tile_xy,
    "tile_mesh": _b_tile_mesh, "tile_digest": _b_tile_digest, "tile_stream": _b_tile_stream, "global_to_tile": _b_global_to_tile,
    "julian_day": _b_julian_day, "sun_at": _b_sun_at, "sun_events": _b_sun_events, "sun_vector": _b_sun_vector,
    "sun_illuminance": _b_sun_illuminance, "koschmieder": _b_koschmieder, "mor_from_beta": _b_mor_from_beta,
    "beta_from_mor": _b_beta_from_mor, "road_row_distance": _b_road_row_distance, "fog_beta_from_profile": _b_fog_beta_from_profile,
    "veiling_luminance": _b_veiling_luminance, "veil_chroma_limit": _b_veil_chroma_limit, "sight_stop_speed": _b_sight_stop_speed,
    "env_params": _b_env_params, "tone_map": _b_tone_map, "env_render": _b_env_render,
    "gs_from_world": _b_gs_from_world, "gs_update": _b_gs_update, "gs_render": _b_gs_render, "gs_render_fn": _b_gs_render_fn,
    "gs_read": _b_gs_read_file, "gs_write": _b_gs_write, "gs_take": _b_gs_take, "gs_to_cloud": _b_gs_one,
    "gs_features": _b_gs_one, "gs_remove_floaters": _b_gs_one, "gs_select": _b_gs_select,
    "cloud_read": _b_cloud_read, "cloud_write": _b_cloud_write, "cloud_select_in": _b_cloud_in,
    "cloud_select_near": _b_cloud_near, "cloud_take": _b_cloud_take,
    "gs_read_file": _b_gs_read_file, "gs_viewer_html": _b_gs_viewer_html, "gs_catalog_html": _b_gs_catalog_html, "read_bvh": _b_read_bvh, "read_events": _b_read_events,
    "events_to_frames": _b_events_to_frames,
    "humanoid_clip_mesh": _b_humanoid_clip_mesh, "world_pose_humanoid": _b_world_pose_humanoid,
    "humanoid_impostors": _b_humanoid_impostors, "world_camera_impostors": _b_world_camera_impostors,
    "warehouse_grid": _b_warehouse_grid, "grid_distances": _b_grid_distances,
    "mapf_cbs": _b_mapf, "mapf_ecbs": _b_mapf, "mapf_joint_astar": _b_mapf, "mapf_prioritized": _b_mapf,
    "plan_conflicts": _b_agv_paths, "plan_cost": _b_agv_paths, "adg_build": _b_agv_paths,
    "adg_execute": _b_adg_execute, "naive_execute": _b_naive_execute,
    "vda5050_order": _b_vda5050_order, "vda5050_check": _b_vda5050_check,
    "carla_labels": _b_carla_none, "carla_label_map": _b_carla_semantic, "carla_label_unmap": _b_carla_label,
    "carla_depth_decode": _b_carla_depth_raw, "carla_depth_encode": _b_carla_depth,
    "carla_intrinsics": _b_carla_intrinsics, "intrinsics_to_fullseye": _b_carla_K, "intrinsics_to_carla": _b_carla_K,
    "carla_rotation_matrix": _b_carla_angles, "carla_rotation_angles": _b_carla_R, "carla_transform_matrix": _b_carla_t6,
    "carla_pose_to_world": _b_carla_t6, "world_pose_to_carla": _b_carla_T4, "carla_camera_pose": _b_carla_t6,
    "camera_pose_to_carla": _b_carla_cam_pose, "carla_xy_yaw": _b_carla_t6,
    "carla_scene_check": _b_carla_scene, "carla_scene_load": _b_carla_scene_load, "carla_scene_save": _b_carla_scene_save,
    "carla_scene_synthetic": _b_carla_scene_synthetic, "carla_scene_world": _b_carla_scene, "carla_scene_render": _b_carla_scene,
    "lead_truth_depth": _b_carla_scene, "lead_from_depth": _b_lead_from_depth, "scene_pair_table": _b_carla_scene,
    "town_chain": _b_town_chain, "town_layout": _b_town_layout, "town_world": _b_town_layout_arg,
    "town_centerline": _b_town_layout_arg, "town_stop_lines": _b_town_layout_arg, "town_run": _b_town_run,
    "town_checks": _b_town_checks, "kyosoku_summary": _b_kyosoku_summary,
    "town_rules": _b_town_rules, "town_crossing_state": _b_town_crossing_state,
    "osm_synthetic": _b_osm_synthetic, "osm_parse": _b_osm_parse, "osm_road_graph": _b_osm_graph_arg, "osm_road_mask": _b_osm_road_mask,
    "osm_road_loops": _b_osm_road_loops, "osm_route": _b_osm_route, "japan_world": _b_japan_world, "japan_stats": _b_japan_graph_arg,
    "latlon_to_local": _b_latlon_to_local, "jp_sign_stop_mesh": _b_jp_mesh, "jp_crossbuck_mesh": _b_jp_mesh, "jp_pole_mesh": _b_jp_mesh,
    "jp_mirror_mesh": _b_jp_mesh, "jp_stop_marking_mesh": _b_jp_mesh, "jp_stop_marking_length": _b_jp_mesh,
    "citygml_synthetic": _b_citygml_synthetic, "plateau_parse": _b_plateau_parse, "buildings_in_box": _b_buildings_in_box,
    "building_prisms": _b_building_prisms, "prism_mesh": _b_prism_mesh, "triangulate_polygon": _b_polygon_arg, "polygon_area": _b_polygon_arg, "plateau_lod2_mesh": _b_plateau_lod2_mesh,
    "cr_synthetic": _b_cr_synthetic, "cr_read": _b_cr_read, "cr_route": _b_cr_route, "ks_step": _b_ks_step, "cr_drive": _b_cr_drive,
    "cr_drive_sweep": _b_cr_scene_arg, "cr_feasible": _b_cr_feasible, "cr_collision": _b_cr_scene_run, "cr_solution_xml": _b_cr_solution_xml,
    "cr_checker_result": _b_cr_checker_result,
    "peg_params": _b_course_none, "whitney_clearance": _b_peg_kp, "two_point_depth": _b_peg_theta, "wedging_check": _b_peg_wedge,
    "jamming_diagram": _b_peg_jam, "chamfer_capture": _b_peg_eps, "contact_state_predict": _b_peg_predict,
    "circle_fit_known_radius": _b_peg_circle, "cylinder_fit_known_radius": _b_peg_cyl, "coverage_edge_points": _b_peg_edge,
    "hole_centre_from_rgbd": _b_peg_rgbd, "peg_tip_from_rgbd": _b_peg_rgbd, "peg_offset_from_rgbd": _b_peg_offset,
    "peg_measure_overlay": _b_peg_overlay, "camera_world_to_cv": _b_peg_cam, "peg_synthetic_rgbd": _b_peg_syn,
    "insertion_grid_summary": _b_peg_grid, "peg_scene_mjcf": _b_peg_mjcf,
    "combined_modulus": _b_tac_modulus, "hertz_sphere": _b_tac_sphere, "hertz_force": _b_tac_force, "hertz_cylinder": _b_tac_cyl,
    "hertz_surface_uz": _b_tac_uz, "hertz_pressure": _b_tac_pressure, "membrane_indent_sphere": _b_tac_indent,
    "membrane_indent_shape": _b_tac_shape, "membrane_lights": _b_tac_lights, "membrane_render_rgb": _b_tac_render,
    "membrane_recover": _b_tac_recover, "contact_radius_ring": _b_tac_ring, "contact_radius_fit": _b_tac_fit,
    "membrane_delta_from_normals": _b_tac_delta,
    "mindlin_partial_slip": _b_slip_partial, "mindlin_traction": _b_slip_traction, "hertz_surface_ur": _b_slip_ur,
    "hertzian_tangential_inner": _b_slip_inner, "cerruti_kernel": _b_slip_kernel, "cerruti_surface_displacement": _b_slip_conv,
    "membrane_shear_field": _b_slip_field, "membrane_markers": _b_slip_markers, "displace_markers": _b_slip_displace,
    "membrane_render_markers": _b_slip_render, "marker_image": _b_slip_image, "marker_detect": _b_slip_detect,
    "marker_match_grow": _b_slip_match, "marker_track": _b_slip_track, "mindlin_model": _b_slip_model, "mindlin_fit": _b_slip_fit,
    "stick_radius_modelfree": _b_slip_stick, "slip_entropy": _b_slip_entropy, "fem_nodes_load": _b_slip_fem_load,
    "fem_vs_halfspace": _b_slip_fem_cmp,
    "punch_pressure": _b_tq_punch, "punch_surface_uz": _b_tq_punch_uz, "hertz_pressure_shifted": _b_tq_hertz_shift,
    "ellipse_pressure_shifted": _b_tq_ellipse, "pressure_first_moment": _b_tq_moment, "boussinesq_kernel": _b_tq_kernel,
    "boussinesq_surface_displacement": _b_tq_conv, "surface_divergence_closed_form": _b_tq_div_cf, "tilt_shear_field": _b_tq_tilt,
    "torsion_stick_field": _b_tq_torsion, "marker_divergence": _b_tq_div, "rigid_rotation_fit": _b_tq_rot, "tactile_dipole_moment": _b_tq_dipole,
    "dipole_to_torque_fit": _b_tq_fit, "torque_decompose": _b_tq_decompose, "dipole_torque_resolution": _b_tq_resolution,
    "grasp_torque_frame": _b_tq_frame,
    "love_kernel": _b_love_kernel, "rough_contact": _b_rough_contact,
    "measure_curved_width": _b_curved_width, "find_deformable_shape_model": _b_deformable(),
    "rectify_deformable_shape_match": _b_deformable(rectify=True),
    "puck_table": _b_pk_table, "puck_wall_bounce": _b_pk_bounce, "puck_slide_predict": _b_pk_predict, "puck_state_at": _b_pk_state,
    "puck_crossing_point": _b_pk_crossing, "puck_mirror_path": _b_pk_mirror, "puck_stop_distance": _b_pk_stop, "puck_camera": _b_pk_camera,
    "puck_pinhole_camera": _b_pk_pinhole, "puck_world_to_pixel": _b_pk_w2p, "puck_pixel_to_world": _b_pk_p2w, "puck_render_frame": _b_pk_render,
    "puck_synth_frames": _b_pk_synth, "puck_detect": _b_pk_detect, "puck_track": _b_pk_track, "puck_velocity_estimate": _b_pk_velocity,
    "puck_mu_from_decel": _b_pk_mu, "puck_restitution_from_wall": _b_pk_restitution, "fivebar_link": _b_pk_link, "fivebar_fk": _b_pk_fk,
    "fivebar_ik": _b_pk_ik, "fivebar_workspace": _b_pk_workspace, "fivebar_reach_interval": _b_pk_reach, "striker_plan": _b_pk_plan,
    "arm_from_dh": _b_arm("dh"), "arm_from_urdf": _b_arm("urdf"), "arm_preset": _b_arm("preset"), "arm_with_tool": _b_arm("tool"),
    "arm_fk": _b_arm("q"), "arm_jacobian": _b_arm("q"), "arm_manipulability": _b_arm("q"), "arm_ik": _b_arm("pose"),
    "arm_ik_numeric": _b_arm("pose"), "arm_ik_pen": _b_arm("pen"), "text_strokes": _b_arm("text"), "arm_writing_path": _b_arm("sheet"),
    "gravity_torque": _b_arm("effort"), "potential_energy": _b_arm("effort"), "effort_cost": _b_arm("effort"),
    "least_effort_pose": _b_arm("least_effort"),
    "arm_path": _b_arm("path"), "arm_path_error": _b_arm("error"), "arm_clearance": _b_arm("clear"),
    "arm_reach": _b_arm("reach"), "arm_with_rods": _b_arm("rods"),
    "arm_motion_clearance": _b_arm("motion"), "arm_free_path": _b_arm("free"), "arm_gripper_clearance": _b_arm("fingers"),
    "arm_attach": _b_arm("attach"), "arm_grasp": _b_arm("grasp"), "arm_release": _b_arm("release"),
    "arm_urdf_write": _b_arm("urdf_write"), "arm_srdf_read": _b_arm("srdf"), "arm_scene_write": _b_arm("scene"), "arm_scene_read": _b_arm("scene_read"),
    "fivebar_trajectory": _b_pk_traj, "puck_scene_mjcf": _b_pk_mjcf,
    "insertion_failure_table": _b_pf_none, "insertion_failure_validate": _b_pf_validate, "insertion_signature": _b_pf_signature,
    "insertion_failure_classify": _b_pf_classify, "insertion_recovery_primitive": _b_pf_primitive, "jamming_parallelogram_planar": _b_pf_parallelogram,
    "jamming_force_check": _b_pf_force_check, "wedging_risk": _b_pf_wedging, "insertion_stall_detect": _b_pf_stall,
    "wrist_load_from_deflection": _b_pf_wrist, "tip_force_ratios": _b_pf_ratios, "insertion_episode_summary": _b_pf_summary,
    "failure_confusion": _b_pf_confusion, "vision_boundary_flip": _b_pf_flip, "insertion_failure_presets": _b_pf_presets,
    "pegfail_scene_mjcf": _b_pf_mjcf,
    "heap_volume_cone": _b_gr_cone, "heap_mass": _b_gr_mass, "heap_volume_heightmap": _b_gr_hm_volume, "beverloo_rate": _b_gr_beverloo,
    "beverloo_fit": _b_gr_beverloo_fit, "discharge_synth": _b_gr_discharge, "dispense_mass_from_video": _b_gr_video_mass,
    "hopper_discharge_rate": _b_gr_hopper, "spoon_tilt_critical": _b_gr_spoon_c, "spoon_tilt_dispense": _b_gr_spoon,
    "powder_flowability_class": _b_gr_flow, "heap_synth_cone": _b_gr_synth, "cone_profile_px": _b_gr_profile,
    "repose_angle_silhouette": _b_gr_sil, "repose_angle_heightmap": _b_gr_hm, "datum_tilt_check": _b_gr_datum,
    "container_synth": _b_gr_box, "container_fill_level": _b_gr_box_level, "heap_spheres_select": _b_gr_select,
    "spheres_to_heightmap": _b_gr_sph_hm, "spheres_to_silhouette": _b_gr_sph_sil, "spheres_render_shaded": _b_gr_sph_shade,
    "heap_scene_mjcf": _b_gr_mjcf,
    "calib_pack_load": _b_tcal_load, "sphere_normals_known": _b_tcal_sphere, "lights_fit_from_sphere": _b_tcal_fit,
    "membrane_predict_rgb": _b_tcal_predict, "gradient_lut_build": _b_tcal_build, "gradient_lut_invert": _b_tcal_invert,
    "normal_error_map": _b_tcal_error, "sphere_cap_height": _b_tcal_cap, "field_position_sweep": _b_tcal_sweep,
    "poly_lut_invert": _b_tcal_poly,
    "pad_params": _b_pt_pad_params, "pad_context": _b_pt_pad_context, "peg_wrench_to_pad_loads": _b_pt_to_pads,
    "pad_loads_to_peg_wrench": _b_pt_to_wrench, "pad_shear_asymmetry": _b_pt_asym, "pad_marker_displacement": _b_pt_marker_disp,
    "pad_tactile_frame": _b_pt_frame, "pad_tactile_read": _b_pt_read, "contact_candidates": _b_pt_candidates,
    "contact_state_from_wrench": _b_pt_state, "two_point_forces": _b_pt_two_point, "whitney_wrench": _b_pt_whitney,
    "friction_from_single_contact": _b_pt_friction, "stall_verdict": _b_pt_stall, "wrist_stiffness_fit": _b_pt_stiffness,
    "wrist_deflection_from_rgbd": _b_pt_deflection, "symmetric_peg_shape": _b_pt_shape, "symmetry_order_contour": _b_pt_symmetry,
    "equivariance_check": _b_pt_equivariance, "contact_radius_fit_pixelwise": _b_tacsim_pixelwise, "mindlin_fit_vector": _b_tacslip_vector,
    "cutting_scene": _b_cut_scene, "cutting_face_render": _b_cut_face_render, "cutting_edge_render": _b_cut_edge_render,
    "cutting_episode_synth": _b_cut_none, "cutting_wrist_mjcf": _b_cut_mjcf, "knife_edge_track": _b_cut_track,
    "cut_depth_from_side": _b_cut_depth, "slice_thickness_profile": _b_cut_thickness, "cut_surface_roughness": _b_cut_roughness,
    "force_from_wrist_displacement": _b_cut_wrist, "cut_force_atkins": _b_cut_atkins, "slice_push_ratio": _b_cut_ratio,
    "slice_push_from_track": _b_cut_from_track, "food_cut_width": _b_cut_width, "cut_force_fit": _b_cut_fit,
    "cut_force_csv_load": _b_cut_csv,
    "diabolo_params": _b_db_none, "diabolo_spheroid": _b_db_spheroid, "spheroid_closest": _b_db_closest,
    "diabolo_dynamics_step": _b_db_step, "diabolo_simulate": _b_db_simulate, "diabolo_state_sequence": _b_db_states,
    "diabolo_throw_catch_truth": _b_db_catch, "string_tension_static": _b_db_tension_static, "string_tension_from_sag": _b_db_tension_sag,
    "diabolo_camera": _b_db_none, "diabolo_render": _b_db_render, "diabolo_axis_from_image": _b_db_axis, "diabolo_marker_phase": _b_db_phase,
    "diabolo_spin_from_markers": _b_db_spin, "diabolo_track": _b_db_track, "diabolo_scene_mjcf": _b_db_mjcf,
    "powerlaw_linear_contact": _b_td_lin, "largedef_correction": _b_td_d, "largedef_radius_ratio": _b_td_ratio,
    "largedef_universal_correction": _b_td_univ, "large_deformation_contact": _b_td_fwd, "large_deformation_inverse": _b_td_inv,
    "mdr_spring_bed": _b_td_bed, "neohookean_cylinder_exact": _b_td_cyl, "hertz_small_strain_error": _b_td_err,
    "dome_contact_image": _b_td_img, "contact_patch_radius": _b_td_read, "largedef_c1_coefficient": _b_td_c1,
    "polygon_peg": _b_ps_peg, "polygon_offset": _b_ps_offset, "polygon_fit_check": _b_ps_fit, "rotation_window": _b_ps_window,
    "polygon_two_point_depth": _b_ps_two_point, "polygon_coverage_image": _b_ps_cover, "plane_topview": _b_ps_topview,
    "polygon_yaw_read": _b_ps_yaw, "relative_yaw_from_images": _b_ps_rel, "symmetry_fold": _b_ps_fold, "rotation_search_plan": _b_ps_plan,
    "search_expected_tries": _b_ps_expected, "spiral_search_points": _b_ps_spiral, "spiral_expected_tries": _b_ps_spiral_e,
    "pegsym_scene_mjcf": _b_ps_mjcf,
    "preston_pressure_kernel": _b_po_kernel, "preston_removal_map": _b_po_map, "preston_track_profile": _b_po_profile,
    "wipe_band_width": _b_po_band, "raster_wipe_area": _b_po_area, "coat_image": _b_po_coat, "coat_thickness_from_image": _b_po_thick,
    "wipe_coverage": _b_po_cover, "band_width_profile": _b_po_bwp, "removal_depth_from_heights": _b_po_heights,
    "preston_coefficient_fit": _b_po_fit, "winkler_polish_run": _b_po_winkler, "polish_scene_mjcf": _b_po_mjcf,
    "spoon_bowl_volume": _b_sc_bowl, "scoop_synth_side": _b_sc_synth, "revolution_volume_side": _b_sc_rev, "two_view_volume": _b_sc_two,
    "scoop_volume_read": _b_sc_read, "scoop_count": _b_sc_count, "scoop_image_limit": _b_sc_limit, "tilt_wedge_retained": _b_sc_wedge,
    "tilt_pour_rate": _b_sc_rate, "tilted_surface_read": _b_sc_tilted, "stream_synth": _b_sc_stream, "stream_areal_density": _b_sc_density,
    "stream_flux_read": _b_sc_flux, "scoop_scene_mjcf": _b_sc_scoop_mjcf, "pour_scene_mjcf": _b_sc_pour_mjcf,
    "particle_size_read": _b_gd_read, "particle_size_dx": _b_gd_dx, "particle_size_oversize": _b_gd_over,
    "particle_size_synth": _b_gd_synth, "comminution_energy": _b_gd_energy, "comminution_law_fit": _b_gd_lawfit,
    "breakage_first_order_fit": _b_gd_first, "replicate_compare": _b_gd_rep, "ae_read_csv": _b_gd_aeread,
    "ae_band_power": _b_gd_band, "ae_size_correspondence": _b_gd_corr, "particle_image_synth": _b_gd_imsynth,
    "particle_image_d50": _b_gd_imd50,
    "particle_size_distribution": _b_pharma_psd,
    "matmul_ozaki": _b_oz_mm_fixed, "matmul_reproducible": _b_oz_mm, "ozaki_error_bound": _b_oz_bound,
    "cross_covariance_reproducible": _b_oz_pts, "kabsch_reproducible": _b_oz_pts, "fp64_emulation_probe": _b_noargs,
    "sph_kernel": _b_sw_kernel, "sph_density_pressure": _b_sw_density, "swarm_simulate": _b_sw_sim,
    "swarm_render_overhead": _b_sw_render, "swarm_field_from_tracks": _b_sw_tracks, "swarm_field_from_piv": _b_sw_piv,
    "potential_flow_cylinder": _b_sw_pf, "velocity_deficit_map": _b_sw_field, "stagnation_from_centerline": _b_sw_field,
    "obstacle_fit_doublet": _b_sw_field, "ritter_dam_break": _b_sw_ritter, "sph_dam_break_1d": _b_sw_dam,
    "drop_profile": _b_ds_profile, "drop_shape_fit": _b_ds_fit, "drop_contact_angles": _b_ds_angles, "drop_baseline_detect": _b_ds_base,
    "bos_synth": _b_bos_synth, "bos_measure": _b_bos_measure, "bos_density_from_temperature": _b_bos_temp,
    "scalar_transport_2d": _b_smoke(2, 32), "scalar_transport_3d": _b_smoke(3, 16), "gaussian_puff": _b_puff,
    "grow_surface": _b_grow, "surface_image": _b_surface_image,
    "duct_flow": lambda pool, rng: ((np.pad(np.ones((12, 9), bool), 2), 1e-4), {"viscosity_pa_s": 1e-3, "pressure_gradient_pa_m": 100.0}),
    "shallow_water_2d": _b_shallow, "thacker_bowl": _b_thacker,
    "separation_check": _b_sep_check, "separation_picture": _b_sep_picture, "depth_noise": _b_sep_noise,
    "depth_image": _b_sep_depth,
    "tank_drain": _b_lv_drain, "pour_from_tilt": _b_lv_pour, "slosh_modes": _b_lv_modes, "slosh_period_fit": _b_lv_fit,
    "cif_read": _b_px_cif, "cubic_prototype": _b_px_proto, "powder_reflections": _b_px_refl,
    "scherrer_size": _b_px_scherrer, "debye_ring_image": _b_px_ring, "detector_two_theta": _b_px_tth,
    "detector_calibrate": _b_px_calib, "azimuthal_integrate": _b_px_integ, "diffraction_peaks": _b_px_peaks,
    "cubic_index": _b_px_index, "phase_dictionary": _b_px_dict, "phase_fractions": _b_px_frac,
    "unexplained_peaks": _b_px_unexp, "phase_peel": _b_px_peel,
    "dose_cv_lognormal": _b_du_logn, "dose_cv_from_sizes": _b_du_sizes, "grind_time_for_dose_cv": _b_du_time,
    "torsion_partial_slip": _b_ct_torsion, "knife_load_from_pads": _b_ct_load, "toughness_from_pads": _b_ct_tough,
    "bekker_pressure": _b_rs_pressure, "bekker_wheel_sinkage": _b_rs_bsink, "wheel_forces": _b_rs_forces,
    "wheel_sinkage": _b_rs_sink, "wheel_traction_curve": _b_rs_trac, "slope_slip_curve": _b_rs_slope,
    "ground_shift_track": _b_rs_track, "odometry_slip": _b_rs_odo, "slip_gp_fit": _b_rs_gp,
    "slip_quantile_fit": _b_rs_qr, "slip_predict": _b_rs_pred, "slip_cvar": _b_rs_cvar,
    "cvar_cost_map": _b_rs_costmap, "risk_aware_path": _b_rs_path, "path_slip_risk": _b_rs_risk,
    "polyhedron_gravity": _b_pg_gravity, "polyhedron_clip_halfspace": _b_pg_clip,
    "braid_from_trajectories": _b_bp_traj, "braid_reduce": _b_bp_word, "braid_artin_images": _b_bp_word,
    "dynnikov_coordinates": _b_bp_word, "dynnikov_act": _b_bp_act, "braid_equivalent": _b_bp_equiv,
    "homotopy_class_compare": _b_bp_compare, "pairwise_winding": _b_bp_wind, "homotopy_shortest_paths": _b_bp_hsp,
    "braid_class_representatives": _b_bp_reps, "grid_hole_points": _b_bp_holes, "grid_paths_to_xy": _b_bp_paths,
    # 歩行と足場(terrain / locomotion、2026-11-06)
    "elevation_map": _b_walk_points, "fill_gaps": _b_walk_holes, "elevation_traversability": _b_walk_grid_cell,
    "foothold_score": _b_walk_grid_cell, "ground_surface": _b_walk_grid_cell, "ground_plane": _b_walk_grid,
    "detect_obstacles": _b_walk_obstacles, "fuse_elevation": _b_walk_fuse, "roughness_map": _b_walk_grid,
    "elevation_normals": _b_walk_grid_cell, "elevation_step_edges": _b_walk_grid,
    "foothold_candidates": _b_walk_candidates,
    "contact_points": _b_walk_contact_points, "com_from_silhouette": _b_walk_silhouette,
    "support_polygon": _b_walk_polygon, "com_support_margin": _b_walk_margin, "gait_phase": _b_walk_gait_phase,
    "support_line_margin": _b_walk_line_margin, "lipm_capture_point": _b_walk_lipm,
    "capture_margin": _b_walk_capture, "gait_step_events": _b_walk_step_events,
    "foot_slip_metrics": _b_walk_slip, "footstep_plan": _b_walk_footsteps,
    "static_contact_force_lp": _b_walk_contact_lp,
    "convex_hull_gap": _b_hull_gap,
    "cylinder_from_edges": _b_label_edges, "surface_from_edges": _b_label_surface, "cylinder_flatten": _b_label_flat,
    "cone_flatten": _b_label_cone, "cylinder_stitch": _b_label_stitch,
    "soft_solid_mesh": _b_soft_solid, "soft_box_mesh": _b_soft_box, "depth_complete": _b_depth_complete, "soft_material": _b_soft_material,
    "soft_equilibrium": _b_soft_equilibrium, "soft_grip": _b_soft_grip,
    "mesh_cut_open": lambda pool, rng: (_unfold_sheet(2 * np.pi), {}), "mesh_unfold": lambda pool, rng: (_unfold_sheet(), {}),
    "mesh_unfold_raster": lambda pool, rng: ((_unfold_flat(hole=True), 1.0), {"values": _unfold_sheet()[0][:, 2]}),
    "mesh_unfold_to_3d": lambda pool, rng: ((_unfold_flat(), rng.uniform(3, 20, (6, 2))), {}),
    "mesh_unfold_to_flat": lambda pool, rng: ((_unfold_flat(), _unfold_sheet()[0][::7] + 0.1), {}),
    "mesh_unfold_length": lambda pool, rng: ((_unfold_flat(), [[3.0, 4.0], [40.0, 15.0]]), {}),
    "cad_read_step": _b_cad_read_step, "cad_solve_stress": _b_cad_solve, "cad_compare_photo": _b_cad_compare,
    "cable_properties": _b_cable_properties, "cable_shape": _b_cable_shape, "cable_stiffness_from_shape": _b_cable_stiffness,
    "road_surface_heightmap": _b_road_surface,
    "heightmap_depth_camera": _b_heightmap_camera,
    # 銀座 v2 第1段の車線・停止線(2026-11-23)
    "color_rule_mask": _b_lane_color, "plane_topview_color": _b_lane_topview,
    "lane_boundary_fit": _b_lane_boundary, "lane_center_path": _b_lane_center,
    "stop_line_detect": _b_lane_stop,
    "luma_limited_u8": _b_luma_limited_u8, "rank_data": _b_rank_data, "rank_spearman": _b_rank_pair, "rank_kendall_b": _b_rank_pair,
    "tid2013_published": _b_noargs, "tid2013_root": _b_noargs, "tid2013_index": _b_tid_root, "tid2013_metric_values": _b_tid_metric_values,
    "tid2013_evaluate": _b_tid_evaluate, "tid2013_compare": _b_tid_compare, "tid2013_by_distortion": _b_tid_by_distortion,
    "fsim": _b_iqa_gray_pair, "fsimc": _b_iqa_rgb_pair, "fsim_pair": _b_iqa_rgb_pair, "gmsd": _b_iqa_gray_pair, "gmsd_map": _b_iqa_gray_pair,
    "vifp": _b_iqa_gray_pair, "phase_congruency_pc": _b_iqa_gray,
    "sign_params": _b_sign_kind, "sign_image": _b_sign_img, "plate_mesh_from_image": _b_plate_mesh,
    "sign_mesh": _b_sign_mesh, "add_sign": _b_add_sign, "signal_jp_mesh": _b_signal_jp,
    "add_signal_jp": _b_add_signal_jp,
    "tree_from_swc": _b_tree_swc,
    "tree_morphometry": _b_tree_table,
    "tree_sholl": _b_tree_table,
    "tree_run_length": _b_tree_labels,
    "seg_contingency": _b_seg_pair,
    "seg_variation_of_information": _b_seg_pair,
    "seg_rand": _b_seg_pair,
    "seg_synapse_partners": _b_seg_wiring,
    "seg_wiring_variation": _b_seg_wiring_pair,
    "seg_synapse_nri": _b_seg_wiring_pair,
    "seg_wiring_exposure": _b_seg_wiring,
    "swt_map": _b_text_img,
    "vx_sobel3x3": _b_vx_sobel,
    "vx_magnitude": _b_vx_grad,
    "vx_phase": _b_vx_phase,
    "vx_table_lookup": _b_vx_lut,
    "vx_histogram": _b_vx_hist,
    "vx_nonmax_suppression": _b_vx_nms,
    "vx_warp_affine": _b_vx_affine,
    "vx_warp_perspective": _b_vx_persp,
    "vx_remap": _b_vx_remap,
    "vx_nonlinear_filter": _b_vx_nonlinear,
    "text_candidates": _b_text_swt,
    "text_lines": _b_text_boxes,
    "doe_encode": _b_doe_encode,
    "doe_decode": _b_doe_decode,
    "mv_pca": _b_mv_table,
    "mv_pls": _b_mv_pls,
    "rsm_fit": _b_rsm_fit,
    "doe_main_effects": _b_main_effects,
    "feat_image_vector": _b_feat_images,
    "sens_morris": _b_sens_morris,
    "sens_sobol": _b_sens_sobol,
    "mv_confounding": _b_confounding,
    "mv_residual_pca": _b_residual_pca,
    "simcal_observe": _b_simcal_observe,
    "simcal_screen": _b_simcal_screen,
    "simcal_uncertainty": _b_simcal_uncertainty,
    "iv_richardson_lucy_until": _b_rl_until,
    "mc_photon_slab": _b_mc_photon_slab,
    "ocm_match": _b_codematch_pair,
    "isc_match": _b_codematch_pair,
    "scc_match": _b_codematch_pair,
    "radial_reach_filter": _b_codematch_rrf,
    "project_3d_point": _b_calib_project,
    "project_point_hom_mat3d": _b_calib_project_P,
    "project_hom_point_hom_mat3d": _b_calib_project_hom,
    "image_to_world_plane": _b_calib_i2w,
    "image_points_to_world_plane": _b_calib_ip2w,
    "contour_to_world_plane_xld": _b_calib_contour,
    "gen_image_to_world_plane_map": _b_calib_i2w_map,
    "gen_radial_distortion_map": _b_calib_radial,
    "sim_caltab": _b_calib_sim,
    "disp_caltab": _b_calib_disp,
    "find_caltab": _b_calib_find,
    "find_marks_and_pose": _b_calib_marks_pose,
    "camera_calibration": _b_calib_zhang,
    "hand_eye_calibration": _b_calib_hand_eye,
    "vector_to_rigid": _b_calib_fit2d,
    "vector_to_similarity": _b_calib_fit2d,
    "hom_vector_to_proj_hom_mat2d": _b_calib_fit2d,
    "vector_angle_to_rigid": _b_calib_angle_rigid,
    "checkerboard_points": _b_clm_points,
    "sim_checkerboard": _b_clm_sim,
    "find_checkerboard_corners": _b_clm_find,
    "camera_calibration_lm": _b_clm_calibrate,
    "stereo_calibration_lm": _b_clm_stereo,
    "calibration_error_map": _b_clm_error_map,
    "calibration_uncertainty_map": _b_clm_uncertainty,
    "calibration_next_pose": _b_clm_next,
    "sphere_probing_error": _b_acc_probe,
    "sphere_spacing_error": _b_acc_spacing,
    "plane_flatness_error": _b_acc_flat,
    "acceptance_verdict": _b_acc_verdict,
    "acceptance_scan": _b_acc_scan,
    "virtual_acceptance_test": _b_acc_virtual,
    "acceptance_error_budget": _b_acc_budget,
    "residue_integer_crt": _b_residue_int,
    "residue_crt": _b_residue_real,
    "residue_fault_locate": _b_residue_real,
    "crt_displacement": _b_residue_tones,
    "harmonic_rotation": _b_residue_part,
    # --- 描画: 32x32 では物理的に収まらない 13 op ---------------------------- #
    "text_box": _b_draw(["image2d", "text"]),
    # 数式の族: 汎用の text(「ラベル 5」など)は式でも op の名前でもないので、本物の式と値を渡す。32x32 に収まる大きさで置く。
    "formula_values": lambda pool, rng: ([r"y = a x^2 + b", {"a": {"value": 1.0 + rng.random(), "error": 0.01}, "x": 2.0, "b": 0.5}], {}),
    "op_formula": lambda pool, rng: (["thin_lens"], {}),
    "annotate_formula": lambda pool, rng: ([rng.random((32, 32)), "x^2", (1, 1)], {"font_size": 12, "pad": 1}),
    "result_latex": lambda pool, rng: ([{"label": [1, 2], "area": [10.5, 7.25 + rng.random()]}], {}),
    "leader_line": _b_leader_line,
    "legend_box": _b_draw(["image2d", "entries"]),
    "scale_bar": _b_draw(["image2d"]),
    "axes_frame": _b_draw(["image2d", "axes"]),
    "grid_lines": _b_draw(["image2d", "axes"]),
    "ticks": _b_draw(["image2d", "axes"]),
    "plot_series": _b_draw(["image2d", "axes", "signal", "signal"]),
    "rounded_rect": _b_draw(["image2d"]),
    "zoom_inset": _b_draw(["image2d"]),
    "compare_frame": _b_draw(["image2d", "image2d"]),
    "color_bar": _b_draw(["image2d", "lut"], lut=_colormap),
    "overlay_labels": _b_draw(["image2d", "labels"], labels=_labels_for_canvas),
    "label_points": _b_draw(["image2d", "pairs"], pairs=_points_for_canvas),
    "panel_grid": _b_panels,
    # --- 族の入口 op から作らないと形が合わないもの -------------------------- #
    "particle_step": _b_particles,
    "particle_render": _b_particles,
    "watermark_embed": _b_watermark(True),
    "watermark_capacity": _b_watermark(True),
    "watermark_extract": _b_watermark(False),
    # --- 単調な x / 正方行列 / 優決定系 -------------------------------------- #
    "interp_linear": _b_sorted_xy(1),
    "interp_cubic": _b_sorted_xy(1),
    "poly_fit": _b_sorted_xy(0),
    "mat_eigh": _b_square_matrix((5, 5)),
    "mat_solve": _b_linear_system,
    "mat_lstsq": _b_lstsq,
    "matrix_to_angle": _b_square_matrix((3, 3)),
    "matrix_to_rot_scale": _b_square_matrix((2, 2)),
    # --- 台帳が image2d と宣言しているが実体は (N,2) 対応点 ------------------ #
    "essential_8point": _b_two_view_pts(True),
    "fundamental_8point": _b_two_view_pts(False),   # F は較正不要
    "recover_pose": _b_two_view_pts(True),

    "pose_error": _b_pose_error,
    "normal_consistency": _b_normal_consistency,
    "triangulate": _b_triangulate,
    "sampson_distance": _b_sampson,
    "bundle_adjust": _b_bundle,
    "mean_reprojection_error": _b_bundle,
    "optimize_pose_graph": _b_pose_graph,
    "mean_edge_error": _b_pose_graph,
    "query_distance": _b_query_distance,
    "integrate": _b_integrate,
    "shot_descriptor": _b_shot,
    "tilemap_render": _b_tilemap,
    "parallax_layers": _b_parallax,
    "abcd_matrix": _b_abcd,
    "wavefront_stats": _b_wavefront,
    "abcd_trace": _b_shaped("matrix", (2, 2), _mk_abcd),
    "jones_apply": _b_shaped("cimage", (2, 2), _mk_jones, "jones"),
    "render_through_lens": _b_render_lens,
    "mueller_apply": _b_shaped("matrix", (4, 4), _mk_mueller, "stokes"),
    "fuse_to_voxel": _b_fuse,
    "register_cross": _b_register_cross,
    "to_points": lambda pool, rng: ((pool["points"][0], "points"), {})
    if pool.get("points") else None,
    "illuminant_from_dichromatic_planes": _b_dichromatic_planes,
    "complex_steerable_reconstruct": _b_steerable,
    # (V, F) を 2 位置引数へ割る 8 op(理由と実測は _b_mesh_split の docstring)
    "mesh_to_voxel": _b_mesh_split(),
    "mesh_to_points": _b_mesh_split(),
    "ambient_occlusion": _b_mesh_split(),
    "supersample_mesh": _b_mesh_split(),
    "render_beauty": _b_mesh_split(),
    "geodesic_mesh": _b_mesh_split(),
    "decimate_qem": _b_mesh_split(),
    # meshres(2026-09-03): (V, F) を 2 位置引数へ割る解像度管理 op
    "mesh_edge_stats": _b_mesh_split(),
    "mesh_detail_map": _b_mesh_split(),
    "mesh_split_long_edges": _b_mesh_split(),
    "mesh_isotropic_remesh": _b_mesh_split(),
    "mesh_sample_points": _b_mesh_split(),
    "mesh_lod_chain": _b_mesh_split(),
    "mesh_decimate_preserving": _b_mesh_split(),
    "mesh_reduction_report": _b_mesh_pair(),     # (V, F, V2, F2)
    "cast_shadow": _b_mesh_split("vector"),      # (V, F, light)
    # terrain / 惑星測光(2026-09-03): (V, F) を割る 9 op。--cover-all で
    # 「必須引数が組めない」と出ていた(= 一度も実行されていなかった)
    "mesh_displace_fbm": _b_mesh_split(),
    "terrain_region_mask": _b_mesh_split(),
    "mesh_scatter_boulders": _b_mesh_split(),
    "mesh_edge_lengths": _b_mesh_split(),
    "mesh_subdivide": _b_mesh_split(),
    "displacement_band_weights": _b_mesh_split(),
    "mesh_displace_spectrum": _b_mesh_split(),
    "render_regolith": _b_mesh_split(),
    "shadow_raycast": _b_mesh_split("vector"),   # (V, F, light)
    # 3-ベクトルだけを取る解析幾何 11 op(理由と実測は _b_vectors の docstring)。
    # これを入れるまで 11 op すべてが未到達で、`primitive` / `position` の
    # 述語がこの一族に一度も当たっていなかった
    "line_from_2points": _b_vectors(2),          # (a, b)
    "plane_from_3points": _b_vectors(3),         # (a, b, c)
    "angle_3points": _b_vectors(3),              # (a, b, c)
    "intersect_planes": _b_vectors(4),           # (p1, n1, p2, n2)
    "intersect_line_plane": _b_vectors(4),       # (line_pt, d, plane_pt, n)
    "angle_between_lines": _b_vectors(2),        # (d1, d2)
    "angle_between_planes": _b_vectors(2),       # (n1, n2)
    "angle_line_plane": _b_vectors(2),           # (d, n)
    "distance_point_plane": _b_vectors(3),       # (p, plane_pt, n)
    "distance_point_line": _b_vectors(3),        # (p, line_pt, d)
    "distance_line_line": _b_vectors(4),         # (p1, d1, p2, d2)
    # モアレの位置合わせ(2026-10-15): マークを読む op は縞の入った本物のマーク 2 枚が要る(汎用の 32x32 の
    # 乱数画像には縞が無く、区画に縞が 1 周期も入らないので fail-closed で拒否される)。
    "moire_mark_read": _b_moire_mark,
    # 格子干渉(2026-10-15): 3 像の分離は、縞の入った位相ステップの画像列 2 組が要る(汎用の画像の束には
    # 1 周期の正弦が無く、基準の可視度が 0 で fail-closed で拒否される)。
    "grating_three_image_retrieve": _b_grating_stacks,
    "grating_step_period_estimate": _b_grating_stack1,
    "dpc_integrate": _b_dpc_map,
    "darkfield_scatter_relation": _b_darkfield_rel,
    "talbot_source_visibility": _b_source_vis,
    # エネルギー弁別 X 線(2026-10-15): 単調なエネルギーのスペクトルと、2 チャネルの計数像が要る
    "xray_beam_quality": _b_dualxray("spectrum"),
    "photon_counting_channels": _b_dualxray("spectrum"),
    "dual_kvp_channels": _b_dualxray("two_spectra"),
    "xray_channel_projection": _b_dualxray("thickness"),
    "basis_material_decompose": _b_dualxray("signal"),
    "r_value_map": _b_dualxray("signal3"),
    "effective_z_map": _b_dualxray("signal3"),
    **_CROPWEED_ENTRIES,
}


#: 文書化済みの非有限を返す op(光学)。docstring が契約として明記している:
#: depth_of_field は過焦点距離以遠で far/depth = inf(それが過焦点距離の定義)、
#: gaussian_beam はウエストで wavefront_radius = inf(平面波面の曲率半径)。
#: どちらも有限の逆数(curvature_per_mm)や bool を併せて返す。
NONFINITE_BY_CONTRACT_OPTICS = {
    # 不明の画素は NaN(flag 2 と reason で理由を言う)。埋めたふりをしない事が契約(2026-12-28)
    "depth_complete",
    # lightsection(2026-11-03): 中心が取れない列は row / col が NaN で valid = False(docstring どおり。
    #   0 や最大の行で埋めると「測れた」に化ける)。高さ地図の NaN = 測れない(triangulate_column と同じ約束)。
    "laser_line_center_centroid", "laser_line_center_gauss", "laser_line_center_steger",
    "light_section_height_map",
    # GUM の自由度: 閉形式の成分は dof = inf(spc.gum_expanded の約束「既知の定数は numpy.inf」)。
    "light_section_uncertainty_budget",
    # hdrfusion: 逆応答が 0 以下の段(オフセットより下)は g = ln X が NaN(inverse は有限で負のまま運ぶ)。
    "camera_response_linear",
    "depth_of_field",
    "gaussian_beam",
    # worst_trial preserves physical infinite planes/object distance.
    "tolerance_monte_carlo",
}

#: 文書化済みの非有限を返す op(歩行と足場、2026-11-06)。どれも docstring に書いてある「測れない」の印:
#:   * elevation_map — 点の落ちなかったセルは nan(観測していない。0 で埋めると「平らな地面」に化ける)。
#:   * fuse_elevation — どのコマでも観測されなかったセルは nan のまま。
#:   * ground_plane — 観測が 3 セル未満の地図は nan の平面(z = 0 の偽の地面を「通れる」と読ませない)。
#:   * com_from_silhouette — 空の mask の重心は (nan, nan)。
#:   * com_support_margin — 面積の無い支持(2 足の線分・1 足)は -inf(有限の余裕は support_line_margin)。
#:   * footstep_plan — 届かないときの cost は inf(risk_aware_path と同じ約束)。
NONFINITE_BY_CONTRACT_WALK = {"heightmap_depth_camera", "elevation_map", "fuse_elevation", "ground_plane", "com_from_silhouette",
                              "com_support_margin", "footstep_plan"}

#: 文書化済みの非有限を返す op(cadmap)。**「当たらなかった」を NaN で表すのが
#: 契約**で、最寄りの面へ丸めないための設計そのもの(丸めると「背景に載っていた
#: 欠陥」が「面 17 の欠陥」に化ける)。docstring で明記されているもの:
#:   * cad_pixel_to_surface — miss の bary / point / depth / normal が NaN
#:     (face_id = -1、hit = False が併せて返るので判別できる)。
#:   * cad_defect_to_cad — 当たり 0 の領域の centroid / depth_mean が NaN
#:     (area = 0.0, hit_fraction = 0.0 で**消さずに**残す)。
#: cad_surface_to_pixel / cad_visible_faces は非有限を返さない(実測)ので入れない
#: — 入れると本物の非有限が黙って見逃される。
NONFINITE_BY_CONTRACT_CADMAP = {"cad_pixel_to_surface", "cad_defect_to_cad"}

#: 文書化済みの非有限を返す op(鏡面/測光)。docstring の
#: 「**Unsolvable pixels are ``NaN``.**」節が契約として明記している: 信じられた光源が
#: *min_inliers*(既定・最小 3)未満、または信じられた方向が同一平面上で 3x3 正規方程式が
#: 特異な画素は、normals と albedo の両方が NaN になる。以前は勝った 3 光源部分集合の解を
#: 残していて「劣決定の画素が自信ありげな 1.3 度の答え」で返ってきたのを、**わざと**
#: NaN にした経緯まで書かれている(cadmap の「当たらなかった = NaN」と同じ思想)。
#: 一様乱数の 4 枚組は Lambertian 面ではないので、多くの画素で信じられる光源が 3 本未満に
#: なる ― これは op が仕事をしている。
#: 非ロバストな ``photometric_stereo``(全光源を使う baseline)は同じ入力で有限を返す
#: (実測)ので**入れない** — 入れると本物の非有限が黙って見逃される。
NONFINITE_BY_CONTRACT_SPECULAR = {"photometric_stereo_robust"}

#: 文書化済みの非有限を返す op(imgmetrics)。**完全一致の PSNR は inf** で、
#: そこに小さな値を足して有限に丸めると「非常に良い一致」が有限値に化け、
#: 平均を取ったときに嘘になる ―― 丸めない判断そのものが契約
#: (:func:`imgmetrics.psnr` の docstring と ``tests/test_imgmetrics.py``)。
#: ``compare_images`` は psnr を内に含むので同じ理由で載る。``measure_with`` は
#: その報告を**同じ条件で測り直す** op なので、同じ 2 枚を渡せば当然 psnr が inf
#: になる ―― 網羅パス(``--cover-all``)で初めて実行されて挙がった(metrics 型と
#: image2d 2 枚が同時に要るため、ランダム歩行では一度も踏まれていなかった)。
NONFINITE_BY_CONTRACT_METRICS = {"psnr", "compare_images", "measure_with"}
NONFINITE_BY_CONTRACT_OMNI360 = {"s_psnr", "ws_psnr"}  # identical inputs: zero MSE means infinite PSNR

#: 文書化済みの非有限を返す op(astrostack / imgforensics)。**「答えられない」を
#: NaN で言うのが契約**で、0 で埋めると「測れた」に化ける。2026-09-02 に台帳を
#: ファザーへ登録した直後の実走で 4 op が挙がり、1 件ずつ実測して確認した:
#:
#:   * frame_quality — 星が 0 個の絵で fwhm_px / roundness / peak_snr が NaN
#:     (n_stars=0, score=0.0 が併せて返るので判別できる)。FWHM を 0 と答えると
#:     「非常に鋭い絵」に化ける。
#:   * psf_fit — 当てはめ箱が画像からはみ出すと converged=False, rms/fwhm_px が
#:     NaN、``reason="box falls outside the image"`` を添えて返す。
#:   * aperture_photometry — 検出でない位置ではフラックスが負になり、
#:     **負のフラックスの等級は存在しない**ので mag_instrumental が NaN
#:     (flux / snr は有限のまま負値で返るので、何が起きたか読める)。
#:   * jpeg_quality_estimate — 櫛が立たない(無圧縮の)絵で quality=None,
#:     fit_error=NaN。「品質 17」のような当てずっぽうを返さないための設計。
NONFINITE_BY_CONTRACT_ASTRO_FORENSICS = {
    "frame_quality", "psf_fit", "aperture_photometry", "jpeg_quality_estimate",
}

#: 出力を pool 型へ合わせる梱包アダプタ。基本はレジストリの RESULT_ADAPTERS
#: (型忠実の一級メタデータ)に委譲し、ファザー固有の追加だけここに置く






def _bind_args(op_name, fn, data_args, rng):
    """先頭の必須位置引数へ data_args を割り当て、残る必須引数を op 固有 →
    名前ヒントの順で束縛。束縛できない必須引数が残れば None(スキップ)。"""
    import inspect
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return list(data_args), {}
    args = list(data_args)
    kwargs = {}
    # KEYWORD_ONLY も束縛する(2026-09-03): ``mesh_scatter_boulders(V, F, *, density,
    # d_min)`` のような必須キーワード引数は positional だけを見ていると **束縛されず、
    # 生の TypeError で「必須引数が組めない」**になっていた(ledger の raw-exception 検査
    # と --cover-all の SUSPECT で顕在化)。署名順では keyword-only は positional の
    # 後ろに並ぶので、data 引数で positional を埋めたあとのスライスはそのまま使える。
    params = [p for p in sig.parameters.values()
              if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)]
    for p in params[len(args):]:
        if p.default is not inspect.Parameter.empty:
            # 既定値つきの引数は原則そのまま使う。ただし **op 固有ヒントがあれば
            # 上書きする**。既定値がプールの固定サイズと噛み合わない op は、
            # 上書きできないと毎回 ValueError になって「一度も実行されない」まま
            # 発見ゼロに見える(実測: lf_from_mla の既定 angular=(5,5) は 32x32 を
            # 割り切れず、1200 連鎖で覆われた 16/17 の残り 1 がこれだった)。
            # 名前レベルの PARAM_HINTS は既存 op の挙動を一斉に変えてしまうので
            # ここでは効かせない — 上書きは op 名で狙い撃ちしたものに限る。
            hint = OP_PARAM_HINTS.get((op_name, p.name))
            if hint is not None:
                val = hint(rng)
                if val is not None:
                    kwargs[p.name] = val
            continue
        hint = OP_PARAM_HINTS.get((op_name, p.name)) or PARAM_HINTS.get(p.name)
        if hint is None:
            return None
        val = hint(rng)
        if val is None:
            return None
        kwargs[p.name] = val
    return args, kwargs


#: pool 投入前の型検証(catalog の out 申告と実際の返りの乖離 = TYPEMISS を検出)
def _is_pts(v):
    return isinstance(v, np.ndarray) and v.ndim == 2 and v.shape[1] == 3


def _shape(v):
    """*v* の形。**型ではなく形で判定する**ための共通入口。

    GPU backend を持つ登録 op は ``torch.Tensor`` を返すのがこの repo の約束
    なので、``isinstance(np.ndarray)`` で書くと**述語の側が間違う**
    (`pose` の述語で実際に 6 件中 4 件を誤検出した — TYPE_CHECKS["pose"] の
    コメント参照)。配列でないものは ``()`` を返すので、
    ``_shape(v) == (3,)`` のように長さと寸法だけを見れば backend を跨げる。
    """
    s = getattr(v, "shape", ())
    try:
        return tuple(s)
    except TypeError:                       # shape が呼べない別物(念のため)
        return ()


def _is_scalar(v):
    """実スカラ(bool を除く)。`measurement` の述語と同じ判定を共有する。"""
    return isinstance(v, (int, float, np.floating, np.integer)) \
        and not isinstance(v, bool)


def _is_seq(v, *lengths):
    """タプル/リストで、長さが *lengths* のどれか(空指定なら長さを問わない)。"""
    return isinstance(v, (tuple, list)) and (not lengths or len(v) in lengths)


def _is_lab(v):
    """CIE L*a*b* か。**rgbimage と形も dtype も同じ**なので値域で見るしかない。

    L* は 0-100、sRGB は 0-1。sRGB を ΔE に渡しても例外は出ず、2 桁小さい
    色差が静かに出る ―― その取り違えをここで捕まえる。無彩色に近い暗い絵は
    L* も小さいので、`a*`/`b*` が負値を取りうることも併せて見る。

    **原理的な限界(実測 2026-09-02)**: 真っ黒な絵は Lab でも sRGB でも
    ``(0, 0, 0)`` なので**区別できない**。この述語は False を返す = TYPEMISS の
    偽陽性になる。**見逃しではなく誤報**の側なので安全な向きだが、
    「黒い lab を返す op」を足したらここが鳴ることは知っておくこと。
    """
    if not (isinstance(v, np.ndarray) and v.ndim >= 2 and v.shape[-1] == 3 and v.size):
        return False
    if not np.issubdtype(v.dtype, np.floating):
        return False
    L = v[..., 0]
    ab = v[..., 1:]
    # L* が 1 を超える(sRGB では起きない)か、a*/b* が負(sRGB では起きない)
    return bool(np.nanmax(L) > 1.5 or np.nanmin(ab) < -1e-9)


TYPE_CHECKS = {
    # XLD 輪郭: {"shape", "cs": [(N, 2) の (row, col), ...]}。台帳から出るのは contour_select が最初(2026-12-27)
    "contour": lambda v: isinstance(v, dict) and "shape" in v and isinstance(v.get("cs"), list)
    and all(np.ndim(c) == 2 and np.shape(c)[1] == 2 for c in v["cs"]),
    __import__("opscamview").CAMERA_KIND: lambda v: type(v).__name__ == "CameraModel",
    # --- 2026-09-02 に登録した 9 台帳が持ち込んだ型の述語 ------------------
    # 述語が無いと「宣言 out=X の op が何を返しても TYPEMISS にならない」ので、
    # 検査面を増やしたつもりで増えていない状態になる。台帳が提案を持つもの
    # (opsreprconv / opsimgforensics)はその定義をそのまま採る。
    #
    # `scalar` と `any` だけは意図的に緩い: 前者は「数 1 個」、後者は既存の
    # ワイルドカードで、run_chain が常に満たされたものとして扱う。
    "scalar": lambda v: isinstance(v, (int, float, np.integer, np.floating))
                        and not isinstance(v, bool),
    "any": lambda v: True,
    # ★2026-10-11: file = 書き出したファイルのパス(write_wav の返り、read_wav の入力)。
    #   述語が無いあいだ、write_wav が None を返しても誰も気づかなかった。
    "file": lambda v: isinstance(v, (str, os.PathLike)) and os.path.isfile(v),
    # 色: lab は rgbimage と**形も dtype も同じ**なので、L* が 0-100 かどうかで見る
    # (sRGB を ΔE に渡しても例外は出ず、2 桁小さい色差が静かに出る)
    "lab": _is_lab,
    "rgb": lambda v: isinstance(v, np.ndarray) and v.ndim == 3 and v.shape[-1] == 3,
    "rgba": lambda v: isinstance(v, np.ndarray) and v.ndim == 3 and v.shape[-1] == 4,
    "rgba_premul": lambda v: isinstance(v, np.ndarray) and v.ndim == 3 and v.shape[-1] == 4,
    "rgbvolume": lambda v: isinstance(v, np.ndarray) and v.ndim == 4 and v.shape[-1] == 3,
    "lut": lambda v: isinstance(v, np.ndarray) and v.ndim in (2, 4),
    "sprites": lambda v: isinstance(v, (list, tuple)) and len(v) > 0
                         and all(isinstance(s, np.ndarray) and s.ndim == 3 for s in v),
    # 断層: sinogram = (角度, 検出器)、sinostack = その積み重ね
    "sinogram": lambda v: isinstance(v, np.ndarray) and v.ndim == 2,
    "sinostack": lambda v: isinstance(v, np.ndarray) and v.ndim == 3,
    "projstack": lambda v: isinstance(v, np.ndarray) and v.ndim == 3,
    "ctgeometry": lambda v: isinstance(v, dict) and v.get("kind") == "ct_geometry",
    # 図注: text は文字列、entries は (ラベル, 色) の並び、axes は変換の辞書
    "text": lambda v: isinstance(v, str),
    "entries": lambda v: isinstance(v, (list, tuple)) and len(v) > 0,
    # 測る/運ぶ: metrics は contract を必ず持つ(数値だけの辞書と区別する)
    "metrics": lambda v: isinstance(v, dict) and "contract" in v,
    "transport_plan": lambda v: isinstance(v, np.ndarray) and v.ndim == 2
                                and v.size > 0 and float(np.nanmin(v)) >= -1e-12,
    # フォレンジック: 台帳の提案どおり
    "phash": lambda v: isinstance(v, np.ndarray) and v.ndim == 1 and v.dtype == bool,
    "fingerprint": lambda v: isinstance(v, np.ndarray) and v.ndim == 2
                             and np.issubdtype(v.dtype, np.floating),
    "mask": lambda v: isinstance(v, np.ndarray) and v.ndim == 2
                      and (v.dtype == bool or np.issubdtype(v.dtype, np.integer)),
    # labels2d(2026-09-06、blob 族): 背景 0・物体 1..n の 2-D 整数画像。
    # **bool を通さない**のが肝 —— mask の述語には当たってしまう型なので、
    # ここまで緩めると「二値を返す op が labels2d を名乗る」を検出できない。
    "labels2d": lambda v: isinstance(v, np.ndarray) and v.ndim == 2
                          and v.dtype != bool
                          and np.issubdtype(v.dtype, np.integer)
                          and v.size > 0 and int(v.min()) >= 0,
    # tokens(2026-09-24、llmcore 族): (T, d) の実数列。**軸の順が意味を持つ** ——
    # matrix の述語には当たるが、転置した (d, T) も「行列」としては正しいので、
    # 型を分けないと「長さ d の列を幅 T で」計算した数が例外なしに返る。
    "tokens": lambda v: isinstance(v, np.ndarray) and v.ndim == 2 and v.size > 0
                        and np.issubdtype(v.dtype, np.floating)
                        and bool(np.isfinite(v).all()),
    # attnmap(2026-09-24、llmcore 族): (T, S) の注意行列。生スコアと softmax 後の
    # 両方が座る(行和 1 は attention_apply が入口で検査する)。image2d と形は同じだが、
    # 画像として平滑化やしきい値をかけると行和 1 が黙って壊れる側。
    "attnmap": lambda v: isinstance(v, np.ndarray) and v.ndim == 2 and v.size > 0
                         and np.issubdtype(v.dtype, np.floating)
                         and bool(np.isfinite(v).all()),
    # conn_graph(2026-09-20、conngraph 族): 正方・実数・有限の n×n 隣接行列。
    # matrix の述語には当たるが、こちらは**正方と有限**を要求する —— 非正方や
    # NaN 入りを「グラフ」と名乗る op を TYPEMISS にするための型。
    "conn_graph": lambda v: isinstance(v, np.ndarray) and v.ndim == 2
                            and v.shape[0] == v.shape[1] and v.size > 0
                            and np.issubdtype(v.dtype, np.floating)
                            and bool(np.isfinite(v).all()),
    # synapse_table: (m, 3) の (pre_id, post_id, count)。points と同形なので、
    # id 列が**整数値かつ非負**であることまで見る(座標を id と読ませない)。
    "synapse_table": lambda v: isinstance(v, np.ndarray) and v.ndim == 2
                               and v.shape[1] == 3 and v.size > 0
                               and np.issubdtype(v.dtype, np.floating)
                               and bool(np.isfinite(v).all())
                               and bool(np.all(v[:, :2] == np.round(v[:, :2])))
                               and float(v[:, :2].min()) >= 0.0,
    # 実測でキーは mu / sigma / w(最初 "mean" と推測して書いたら
    # points_to_gaussians が TYPEMISS になった —— op ではなく述語が誤り)
    "cloud": lambda v: isinstance(v, dict) and isinstance(v.get("attributes"), dict) and np.ndim(v.get("points")) == 2
    and np.shape(v["points"])[1] == 3 and all(len(a) == len(v["points"]) for a in v["attributes"].values()),
    "gaussians": lambda v: isinstance(v, dict) and {"mu", "sigma", "w"} <= set(v),
    # 形態統計(2026-09-06): shapeset は形の群 (K, N, 3)、shapemodel は shape_pca の
    # 返す辞書。voxel(3 次元配列)や table(list/dict)にも当たってしまうので、
    # 述語をここで厳しくしないと、群の平均に濃度場を渡す連鎖が例外なしに通る。
    "shapeset": lambda v: isinstance(v, np.ndarray) and v.ndim == 3                           and v.shape[2] == 3 and v.shape[0] >= 2,
    "shapemodel": lambda v: isinstance(v, dict)                             and {"mean", "components", "variance", "n_points"} <= set(v),
    # efdmodel は elliptic_fourier の返す辞書。table(list/dict)にも当たるので
    # 鍵で見る —— 述語を緩くすると Zernike の係数表を reconstruct に渡す連鎖が
    # 「通ってしまう」のではなく KeyError で毎回落ち、族の 4 op が永久に
    # 未実行になる(嘘を防ぐためでなく、実際に走らせるための型)。
    "efdmodel": lambda v: isinstance(v, dict)
                          and {"a0", "c0", "coeffs", "n_harmonics"} <= set(v),
    # 測定線と計測モデル。どちらも dict なので table にも当たる。鍵で見ないと
    # 族の 8 op が KeyError で終わり、検査面としては死ぬ(嘘を防ぐためでなく
    # 実際に走らせるための型 —— efdmodel / shapemodel と同じ理由)。
    # shapetable(2026-12-24): detect_shapes の返す表。これも dict なので table に当たる。
    "shapetable": lambda v: isinstance(v, dict) and v.get("kind") == "shapetable"
                            and isinstance(v.get("shapes"), list),
    "measurehandle": lambda v: isinstance(v, dict)
                               and {"type", "rows", "cols", "spacing"} <= set(v),
    "metrologymodel": lambda v: isinstance(v, dict) and isinstance(v.get("objects"), list),
    "points": _is_pts,
    "normals": _is_pts,
    "keypoints": lambda v: _is_pts(v) or (isinstance(v, np.ndarray) and v.ndim == 2),
    "voxel": lambda v: isinstance(v, np.ndarray) and v.ndim == 3,
    "sdf": lambda v: isinstance(v, np.ndarray) and v.ndim == 3,
    # labels = **整数のラベル配列**。1-D(点ごと)/ 2-D(画像)/ 3-D(volume)が
    # 同じ型名に同居している(実測: 産む 7 op のうち label_components / vol_label /
    # vol_watershed が (D,H,W)、region_growing / euclidean_cluster /
    # plane_segmentation / segment_rigid_motions が (N,))。食う側も
    # vol_region_props が 3-D、cad_defect_to_cad と
    # illuminant_from_dichromatic_planes が 2-D を要求する。
    # **分けなかった理由**: 取り違えは全て documented ValueError で fail-closed し
    # (3 消費側とも実測)、「例外でなくもっともらしく間違う」条件を満たさない。
    # 代わりに生成器へ 2-D と 3-D の両方を置いて、どちらの消費側も実際に走るように
    # した(片方しか種が無いと相手側が永久に fail-closed = 「発見ゼロ」の偽装)。
    # 述語は ``ndim >= 1`` の素通しをやめ、**整数であること**と 1〜3 次元だけに絞る
    # (float の「ラベル」を渡されると下流は黙って丸める)。
    "labels": lambda v: len(_shape(v)) in (1, 2, 3)
    and getattr(getattr(v, "dtype", None), "kind", "") in "iub",
    "image2d": lambda v: isinstance(v, np.ndarray) and v.ndim == 2,
    "depth": lambda v: isinstance(v, np.ndarray) and v.ndim == 2,
    "cimage": lambda v: isinstance(v, np.ndarray) and v.ndim == 2 and v.dtype.kind == "c",
    "signal": lambda v: isinstance(v, np.ndarray) and v.ndim == 1,
    # measurement = スカラのみ(tuple/dict がここに紛れると下流 op が生 TypeError
    # で落ちる — 第 3 波でプール汚染として実測)
    "measurement": lambda v: isinstance(v, (int, float, np.floating, np.integer)),
    "indices": lambda v: isinstance(v, np.ndarray) and v.ndim == 1,
    # 2026-11-03: 事象の位置の列(point_spectrum が受ける)。indices_to_positions が産む
    "positions": lambda v: isinstance(v, np.ndarray) and v.ndim == 1 and v.dtype.kind == "f",
    # coordgrid = ボクセル中心の座標場 (nx,ny,nz,3)。points((N,3))とは**別 sort**:
    # 点群を sphere_sdf に渡すと (N,) が返り、宣言の 3-D 場にならない(型の嘘)。
    "coordgrid": lambda v: isinstance(v, np.ndarray) and v.ndim == 4 and v.shape[3] == 3,
    "table": lambda v: isinstance(v, (list, dict)),
    "rle_region": lambda v: type(v).__name__ == "VolRLE",
    "pointmap": lambda v: isinstance(v, np.ndarray) and v.ndim == 3 and v.shape[2] == 3,
    "normalmap": lambda v: isinstance(v, np.ndarray) and v.ndim == 3 and v.shape[2] == 3,
    "images": lambda v: isinstance(v, (list, tuple)) and all(
        isinstance(x, np.ndarray) and x.ndim == 2 for x in v),
    "vector": lambda v: isinstance(v, np.ndarray) and v.shape == (3,),
    # pairs = **(N,2) の (x, y) 列、または同じ長さの 1-D 配列 2 本のタプル**。
    #
    # ★ 2026-09-02 まで ``lambda v: True`` だった = **述語が「有る」と数えられている
    # ぶん、無いより悪い**(点検スクリプトも「述語あり」に数えてしまう)。実測で
    # None / 42 / 文字列 / dict まで通していた。
    #
    # 正典は消費側 6 op(reprconv の pairs_to_signal / pairs_to_image2d /
    # pairs_to_table / angles_to_normals / shape_index_to_curvature /
    # polar_to_cscalar)を**全部実行して**決めた: 6 op とも上の 2 形だけを受け、
    # それ以外は "pairs: must be (N, 2) or a 2-tuple of equal-length 1-D arrays"
    # で名指しの fail-closed になる(実測)。**(2,N) は受けない**ので、
    # 2-tuple を np.stack で (2,N) に潰していた adapter 3 件は axis=1 へ直した。
    # 長さの違う 2 本(histogram の counts/edges)も「対」ではないので弾く。
    "pairs": lambda v: (len(_shape(v)) == 2 and _shape(v)[1] == 2)
    or (_is_seq(v, 2) and len(_shape(v[0])) == 1
        and _shape(v[0]) == _shape(v[1])),
    "matrix": lambda v: isinstance(v, np.ndarray) and v.ndim == 2,
    "roots": lambda v: isinstance(v, np.ndarray) and v.ndim == 1
    and v.dtype.kind == "c",
    # cpoints = 複素 1-D の**順序つき**点列(閉曲線)。roots と同じ形だが別プール:
    # roots は順序に意味の無い解集合で、周回積分・巻き数は順序と閉性が答えそのもの
    "cpoints": lambda v: isinstance(v, np.ndarray) and v.ndim == 1
    and v.dtype.kind == "c",
    # cscalar = 複素スカラ(∮f dz / f(w) / 留数)。measurement(実スカラのみ)へ
    # 混ぜると下流の実数 op が生 TypeError で落ちるため型を分ける
    "cscalar": lambda v: isinstance(v, complex) and not isinstance(v, np.ndarray),
    # lightfield = 4-D (V, U, H, W)。角度 2 軸 × 空間 2 軸
    "lightfield": lambda v: isinstance(v, np.ndarray) and v.ndim == 4,
    # pose = 剛体変換。**述語が無いあいだ 3 通りの意味が同居していた**
    # (実測 2026-09-01: (R,t,…) タプル 10 op / dict 3 op / 4x4 同次行列を
    # 要求する消費側)。多数派かつ生成器が出す形である「先頭 2 要素が
    # R(3,3) と t(3,)」を正典とし、それ以外は TYPEMISS として顕在化させる。
    # dict を返すのが正直な op は RESULT_ADAPTERS で (R,t) を取り出すか、
    # 中身が姿勢でないなら table を名乗るのが筋(refine_lm の返りは
    # {cost,gain,iters,pos} で R も t も持っていなかった)
    # 判定は **型ではなく形**で行う: GPU backend を持つ登録 op は torch.Tensor を
    # 返すのがこの repo の約束で(`backends_typed._coerce` が numpy へ落とす)、
    # `isinstance(..., np.ndarray)` で書くと**述語の側が間違う**。実際 1 度
    # 間違えて register_spin / icp_point2point_3d / register_fpfh を誤って
    # TYPEMISS に挙げた ― 中身は正しい (R(3,3), t(3,), info) だった
    "pose": lambda v: isinstance(v, (tuple, list)) and len(v) >= 2
    and tuple(getattr(v[0], "shape", ())) == (3, 3)
    and tuple(getattr(v[1], "shape", ())) == (3,),
    # zscan = (Z,H,W) の走査スタック。video (T,H,W) / histcube (H,W,T) /
    # voxel と述語を相互に満たすので、型を分けないと軸の意味だけが黙って
    # すり替わる(実測: zscan を motion_magnify に渡すと有限の「増幅結果」が返る)
    "zscan": lambda v: isinstance(v, np.ndarray) and v.ndim == 3
    and v.dtype.kind == "f" and v.shape[0] >= 3
    and v.shape[1] >= 2 and v.shape[2] >= 2,
    # sweep = 非負の 1-D 掃引(干渉信号 or 戻りスペクトル)
    # design(2026-10-15)= 符号化と自然単位の行列を両方持つ計画。両方が同じ形で、列数が因子の数。
    # simmodel / calresult(2026-10-15)= 走らせられる模型 / データが支える推定だけを持つ較正結果。
    "simmodel": lambda v: isinstance(v, dict) and v.get("sort") == "simmodel"
    and isinstance(v.get("chain"), list) and len(v["chain"]) >= 1
    and isinstance(v.get("knobs"), list) and len(v["knobs"]) >= 1
    and isinstance(v.get("output_shapes"), list) and len(v["output_shapes"]) >= 1,
    "calresult": lambda v: isinstance(v, dict) and v.get("sort") == "calresult"
    and v.get("status") in ("accepted", "partial", "refused")
    and isinstance(v.get("theta_hat"), dict) and isinstance(v.get("undetermined"), dict)
    and isinstance(v.get("model"), dict) and v["model"].get("sort") == "simmodel",
    "design": lambda v: isinstance(v, dict) and v.get("sort") == "design"
    and isinstance(v.get("coded"), np.ndarray) and isinstance(v.get("natural"), np.ndarray)
    and v["coded"].ndim == 2 and v["coded"].shape == v["natural"].shape
    and v["coded"].shape[1] == len(v.get("factors") or ()),
    "sweep": lambda v: isinstance(v, np.ndarray) and v.ndim == 1
    and v.dtype.kind == "f" and v.size >= 16 and (v >= 0.0).all(),
    # beatcube = (アンテナ, チャープ, サンプル) の**複素**立方体。3-D complex の
    # 既存語彙は無い(cimage は 2-D)。real を弾くのがこの型の契約の本体で、
    # 実の histcube と形は同じだが dtype だけが違う
    "beatcube": lambda v: isinstance(v, np.ndarray) and v.ndim == 3
    and v.dtype.kind == "c" and v.shape[1] >= 2 and v.shape[2] >= 2,
    # qimage = (H,W,4) の四元数画像。**voxel / sdf / labels / video / score /
    # histcube の述語も同時に満たす**(どれも ndim==3)ので、宣言型が qimage の
    # op だけがこのプールを食う設計に頼っている。逆向き(既存の種が qimage を
    # 名乗る)は起きない — 既存生成器で shape[2]==4 のものは無い
    "qimage": lambda v: isinstance(v, np.ndarray) and v.ndim == 3
    and v.shape[2] == 4 and v.dtype.kind == "f",
    # polsweep = 検光子を既知角度で回して撮った (N,H,W)。images と構造は同じだが
    # 意味が違い、**両方向とも黙って間違う**: 本物のライトスタックを
    # polarization_separate へ渡すと例外を出さず偏光度 5.4% を捏造し、逆に
    # 本物の掃引を photometric_stereo_robust へ渡すと真の法線が (0,0,1) の
    # 平面に対して平均 34 度ずれた法線を返す(親の独立検算で 35.15 度 vs
    # 本物の測光データ 0.000000 度)。N>=3 はモデルの未知数が 3 つだから、
    # 非負は検光子を通った放射輝度だから。**フレーム順と角度列の対応は
    # 型では守れない** — 並べ替えた掃引は「別のシーンの正当な掃引」になる
    "polsweep": lambda v: isinstance(v, np.ndarray) and v.ndim == 3
    and v.shape[0] >= 3 and v.dtype.kind == "f"
    and np.isfinite(v).all() and (v >= 0.0).all(),
    # video = (T,H,W)。voxel と ndim は同じだが先頭が時間軸。共有すると例外も
    # NaN も無しに z を時間として読むので型を分ける(実測確認済み)
    # volseq(2026-09-21、live4d)= 体積の時系列 (T, Z, Y, X)、T >= 2。rgbvideo (T, H, W, 3) と ndim が同じだが
    # 述語は名前ごとに独立(宣言 out との突き合わせにしか使わない)。
    "volseq": lambda v: isinstance(v, np.ndarray) and v.ndim == 4 and v.shape[0] >= 2,
    "video": lambda v: isinstance(v, np.ndarray) and v.ndim == 3
    and v.dtype.kind == "f" and v.shape[0] >= 2
    and v.shape[1] >= 4 and v.shape[2] >= 4,
    # rgbimage = (H,W,3) の色画像。pointmap / normalmap と**構造は同じ**なので
    # 型を分けないと、法線マップを鏡面分離に渡しても例外なく「分離結果」が
    # 返る(実測確認済み)。型は入れ物の形でなく意味の約束
    "rgbimage": lambda v: isinstance(v, np.ndarray) and v.ndim == 3
    and v.shape[2] == 3,
    # rgbvideo = (F,H,W,3) の色動画(2026-09-20、conngraph の points_activity_video が産む)。
    # video (T,H,W) は灰色 1 チャネルで videops が ndim == 3 を要求するので混ぜない —— 載せると
    # 時間フィルタが最後の軸を幅と読んで例外なしに「処理した動画」を返す
    "rgbvideo": lambda v: isinstance(v, np.ndarray) and v.ndim == 4
    and v.shape[3] == 3 and v.dtype.kind == "f" and v.shape[0] >= 1,
    # score = ピークを持つ相関 volume。voxel と同じ 3-D だが、意味は「マッチの
    # 良さ」でありサブボクセル精緻化の入力になる
    "score": lambda v: isinstance(v, np.ndarray) and v.ndim == 3,
    # match = 1-D の有限な結果ベクトル(長さ >= 1)
    "match": lambda v: (isinstance(v, np.ndarray) and v.ndim == 1 and v.size >= 1
                        and bool(np.all(np.isfinite(v)))),
    # counts = 時間 bin で添字づけられた**非負**の光子カウント列。既存 signal と
    # 構造は同じだが、signal プール(正弦波 = 負値あり)を渡すと必ず CONTRACT に
    # なり photon 族が一度も実行されない(実測 7/17 未到達)。jones/stokes と同じ判断
    "counts": lambda v: isinstance(v, np.ndarray) and v.ndim == 1
    and v.dtype.kind == "f" and v.size >= 2 and (v >= 0.0).all(),
    # countrate = SPAD の計数レート列 [Hz]。counts と形は同じだが値域が 7 桁違い、
    # counts を渡すとデッドタイム則が恒等写像に潰れて物理が一度も踏まれない
    # (実測: ヒストグラムを渡すと相対変化 1.1e-4、本物のレートなら 33%)
    "countrate": lambda v: isinstance(v, np.ndarray) and v.ndim == 1
    and v.dtype.kind == "f" and v.size >= 1 and (v >= 0.0).all(),
    # histcube = (H, W, T) の到達時刻ヒストグラム。voxel と ndim は同じだが
    # 時間軸が最後という約束が違う(voxel を渡すと黙って間違った深度が出る)
    "histcube": lambda v: isinstance(v, np.ndarray) and v.ndim == 3
    and v.shape[2] >= 2 and v.dtype.kind == "f" and (v >= 0.0).all(),
    # jones = Jones ベクトル(長さ 2 固定の complex)。cpoints(輪郭)と形は
    # 同じでも意味が違い、長さが違えば必ず ValueError なので別プール
    "jones": lambda v: isinstance(v, np.ndarray) and v.shape == (2,)
    and v.dtype.kind == "c",
    # stokes = Stokes ベクトル(長さ 4 固定の実、偏光度 <= 1 が物理制約)
    "stokes": lambda v: isinstance(v, np.ndarray) and v.shape == (4,)
    and v.dtype.kind == "f",
    # mesh = ``(V (nv,3), F (nf,3))`` の **2 要素**タプル。pose と同じく
    # **型ではなく形**で判定する(GPU backend を持つ op は torch.Tensor を返す
    # のがこの repo の約束で、isinstance(np.ndarray) と書くと述語の側が間違う)。
    #
    # ★ 「2 要素ちょうど」は pose(`len >= 2` で info を許す)と**わざと違う**。
    # 実測 2026-09-02: mesh を 1 引数で受ける既存 consumer 4 件
    # (face_normals / vertex_normals / mesh_area / vertex_curvature)は
    # 3-tuple に対して "mesh must be a 2-element tuple (vertices, faces)" を
    # 送出し、cadmap の `_mesh` と render3d._mesh_arrays も 2 要素しか受けない。
    # つまり **この repo の mesh データ種 の正典は 2-tuple** で、余分な要素は
    # 「情報が多い」のではなく下流が全滅する型の嘘になる。唯一の例外だった
    # `voxel_to_mesh`((v, f, n) を返す)は ops3d.RESULT_ADAPTERS で正典の
    # 並びを取り出すようにした(gicp / vol_label と同じ扱い)。
    "mesh": lambda v: isinstance(v, (tuple, list)) and len(v) == 2
    and len(getattr(v[0], "shape", ())) == 2 and tuple(v[0].shape)[1:] == (3,)
    and len(getattr(v[1], "shape", ())) == 2 and tuple(v[1].shape)[1:] == (3,),

    # ======================================================================= #
    # wave-7(2026-09-02): **述語が 1 つも無かった 17 型**                      #
    #                                                                         #
    # tools/conversion_matrix.py で型変換を行列として点検したところ、変換を行う
    # 443 op ののべのうち **76 op が「出力型に述語の無い型」を宣言していた** =
    # 何を返しても TYPEMISS にならない穴だった。voxel_to_mesh の 3-tuple、
    # render_beauty の RGB、project_points のタプル、alpha_shape_boundary の
    # 添字はどれも「述語を足した瞬間に出てきた」ので、ここは未採掘の鉱脈である。
    #
    # 各型の「正典」は**多数決ではなく消費側を実行して**決めた。消費側が無い
    # 出力専用の型(axes/curvature/flow/frame/gradient/graph/hessian/rot_scale/
    # shift)は、産む op を全部実行して**全員が満たす一番強い不変条件**を書く
    # (= 弱くしすぎて何も守らない述語も、強くしすぎて正しい op を責める述語も
    # 避ける)。判定は全て **型ではなく形**(_shape)で行う。
    # ======================================================================= #

    # angle = **スカラ角(度)**。正典は消費側が決めた: 唯一の消費側
    # refine_rotation_z(scene, template, init_angle_deg) にタプルを渡すと
    # "init_angle_deg must be a scalar angle in degrees (got tuple) — this op
    # returns (angle_deg, n_iters); pass result[0] when chaining" で fail-closed
    # する(実測)。生成器も float。唯一の producer が (角, 反復数) を返すのは
    # ops3d.RESULT_ADAPTERS で剥がした
    "angle": _is_scalar,

    # axes = moment_axes の **(centroid(3,), axes(3,3), eigvals(3,))**。
    # 消費側が無い出力専用の型で producer も 1 つなので、その 1 つの契約
    # (docstring「返り値 (centroid(3,), axes(3,3) 列=主軸, eigvals(3,))」)を
    # そのまま固定する。3x3 が真ん中に来ることが姿勢正準化の本体
    # axes は **2 つの別物**が同じ名前で同居している(2026-09-02 に annotate を
    # 登録して判明)。3-D の主軸 = 長さ 3 のベクトル列(``moment_axes``)、
    # 作図の軸変換 = ``rect``/``xlim``/``ylim`` を持つ辞書(``axes_transform``)。
    #
    # **分けなかった**。この repo の基準は「混ぜると例外でなく、もっともらしく
    # 間違った結果が出るか」で、実測はそうならない —— 3-D の主軸を
    # ``axes_frame`` / ``grid_lines`` / ``ticks`` に渡すと 3 つとも即座に
    # ``TypeError: tuple indices must be integers or slices, not str`` で落ちる
    # (絵は 1 画素も変わらない)。よって型ではなく述語で両方を受ける。
    "axes": lambda v: (isinstance(v, dict) and {"rect", "xlim", "ylim"} <= set(v))
                      or (_is_seq(v, 3) and _shape(v[0]) == (3,))
    and _shape(v[1]) == (3, 3) and _shape(v[2]) == (3,),

    # bspline_curve = FITPACK の **tck = (t, c, k)**。消費側 eval_bspline_curve の
    # docstring が「fit_bspline_curve が返した (t, c, k)」と明記し、渡し間違いを
    # "curve tck" 名指しで弾く(tests/test_ops3d_ledger.py が固定済み)。
    # c は次元ごとの係数列(parametric splprep なので list of 1-D)
    "bspline_curve": lambda v: _is_seq(v, 3) and len(_shape(v[0])) == 1
    and isinstance(v[1], (tuple, list, np.ndarray))
    and isinstance(v[2], (int, np.integer)),

    # bspline_surface = FITPACK の **[tx, ty, c, kx, ky]**(bisplrep)。
    # 消費側 eval_bspline_surface / surface_residual がこの 5 要素を要求し、
    # 曲線 tck(3 要素)や多項式 model(dict)は名指しで fail-closed する
    "bspline_surface": lambda v: _is_seq(v, 5) and len(_shape(v[0])) == 1
    and len(_shape(v[1])) == 1 and len(_shape(v[2])) == 1
    and isinstance(v[3], (int, np.integer)) and isinstance(v[4], (int, np.integer)),

    # curvature = **曲率の場**。消費側は無いので producer 3 つを全部実行して
    # 一番強い共通条件を採った(実測 2026-09-02):
    #   vertex_curvature       -> (nv,) の 1 本(平均曲率の大きさ)
    #   principal_curvatures   -> ((N,), (N,)) の 2 本(k1, k2)
    #   curvature_maps         -> (S, curvedness, mask, |g|) の 4 本 (D,H,W)
    # つまり「1 本の場」または「**同じ形**の場を 2〜4 本」。形が揃っていることが
    # 効く条件で、揃っていない詰め合わせ(補助情報つきタプル)は弾く
    "curvature": lambda v: (len(_shape(v)) >= 1 and not _is_seq(v))
    or (_is_seq(v, 2, 3, 4) and all(len(_shape(x)) >= 1 for x in v)
        and len({_shape(x) for x in v}) == 1),

    # deformation = tps_fit の TPS モデル dict。消費側 tps_warp が
    # f(x) = [1,x,y,z]·a + Σ w_i·U(‖x−p_i‖) を評価するのに ctrl / w / a を引く
    "deformation": lambda v: isinstance(v, dict) and {"ctrl", "w", "a"} <= set(v),

    # descriptor = **数値配列**。正典は消費側が決めた: 唯一の消費側
    # shape_distance に dict を渡すと "descriptors must be numeric vectors
    # (got dict / dict)" で fail-closed し、ndarray なら (64,) の分布でも
    # (160,33) の per-point FPFH でも (160,3,3) の共分散でも通る(実測)。
    # よって次元数ではなく「配列であること」が契約。dict を返していた 3 op
    # (fit_zernike / central_moments / topology_signature)は out を 'table' へ
    # 直した(ops3d の該当行にコメント)
    "descriptor": lambda v: not isinstance(v, (tuple, list, dict))
    and len(_shape(v)) >= 1,

    # flow は **1 つの型名の下に別物が 2 つ**同居していたので分けた。
    #   flow_scattered (N,3)     — estimate_flow / nearest_neighbor_flow / smooth_flow
    #   flow_dense     (3,D,H,W) — scene_flow_lk
    # 分けた根拠は実測: 消費側 4 op(reprconv)の要求が**互いに排他**で、
    # flow_magnitude / flow_to_rgbimage は "this op takes DENSE scene flow
    # (3, D, H, W) …; got (160, 3)" と言い、flow_speed / flow_apply は
    # "this op takes SCATTERED flow (N, 3) …; got (3, 12, 12, 12)" と言う。
    # **どの 1 つの値も両方を満たせない**ので 1 型 1 述語では書けず、共有したままだと
    # 片側 2 op が毎回 fail-closed して「頑健だから発見ゼロ」に化ける
    # (counts / countrate、jones / stokes を分けたのと同じ判断)。
    # points と pointmap の「散布 / 組織化」の対比もそのまま当てはまる。
    "flow_scattered": lambda v: not _is_seq(v) and len(_shape(v)) == 2 \
    and _shape(v)[1] == 3,
    "flow_dense": lambda v: not _is_seq(v) and len(_shape(v)) == 4 \
    and _shape(v)[0] == 3,

    # flow2d = **平面**の密な変位場 (2, h, w)、成分 (dy, dx) [px/frame]。
    # flow_dense((3,D,H,W) の 3-D シーンフロー)とは別の型 —— あちらの述語は
    # ndim==4 を要求するので 2-D は該当せず、名前を借りると台帳が
    # 「3 成分を返す」と宣言しながら 2 成分を返すことになる(2026-09-06、
    # pivops 新設時)。述語を書き忘れていたことは
    # test_every_catalog_out_type_has_a_predicate が捕まえた —— 述語が無いと
    # 「宣言 out=flow2d の op が何を返しても TYPEMISS にならない」ので、
    # 検査面を増やしたつもりで増えていない状態になる。
    "flow2d": lambda v: not _is_seq(v) and len(_shape(v)) == 3 \
    and _shape(v)[0] == 2,

    # frame = frenet_frame の **(T, N, B) 各 (Npts,3) 単位ベクトル**。
    # 3 本が同じ点数で揃っていることが標構の意味そのもの(1 本でも欠けたら
    # 曲線上の直交系にならない)
    "frame": lambda v: _is_seq(v, 3) and all(
        len(_shape(x)) == 2 and _shape(x)[1] == 3 for x in v) \
    and len({_shape(x)[0] for x in v}) == 1,

    # gradient = **先頭に batch/channel 軸を持たない勾配場の組**。producer 2 つ:
    #   gradient3d -> (gmag (D,H,W), gvec (D,H,W,3))
    #   sobel3d    -> (gz, gy, gx) 各 (D,H,W)
    # 兄弟の hessian3d が (D,H,W) を 6 本返すことも合わせて、sort の正典は
    # 「空間 3 軸が先頭に来る場」。sobel3d は conv3d の出力を squeeze せず
    # (1,1,D,H,W) を返していた(この述語で顕在化)ので ops3d.RESULT_ADAPTERS で
    # 落とした。空間 3 軸が全要素で一致することを見る
    "gradient": lambda v: _is_seq(v, 2, 3) and all(
        len(_shape(x)) in (3, 4) for x in v) \
    and len({_shape(x)[:3] for x in v}) == 1,

    # graph = knn_graph の **(idx (N,k) int, dist (N,k) float)**。同じ形の 2 枚で、
    # 片方が添字(整数)であることが「グラフ」たる所以。float の添字を渡されると
    # 下流は黙って丸めるので dtype の種別まで見る
    "graph": lambda v: _is_seq(v, 2) and len(_shape(v[0])) == 2
    and _shape(v[0]) == _shape(v[1])
    and getattr(getattr(v[0], "dtype", None), "kind", "i") in "iu",

    # hessian = hessian3d の **6 独立成分 (fzz,fyy,fxx,fzy,fzx,fyx)**。対称行列の
    # 上三角なので 6 本ちょうどで、全部が同じ (D,H,W) であることが対称性の表現
    "hessian": lambda v: _is_seq(v, 6) and all(len(_shape(x)) == 3 for x in v) \
    and len({_shape(x) for x in v}) == 1,

    # poly_surface = fit_poly_surface の model dict。消費側 eval_poly_surface が
    # model["degree"] / coef / powers を引き、B スプラインの tck(list)を渡すと
    # "fit_poly_surface" 名指しで fail-closed する(tests/test_ops3d_ledger.py の
    # test_surface_models_are_separate_types が固定済み)
    "poly_surface": lambda v: isinstance(v, dict)
    and {"coef", "powers", "degree"} <= set(v),

    # position = **[z, y, x] の 3 成分**。正典は消費側を実行して決めた(実測):
    # refine_translation_lk / refine_lm に 4 成分を渡すと "init_pos must have
    # exactly 3 components [z, y, x] (got 4)" で fail-closed する。生成器も
    # (8.0, 8.0, 8.0)。match_* 系が返す [score, d, h, w] の 4 成分と
    # match_hough_3d の (topk,4) 投票表は ops3d.RESULT_ADAPTERS で座標だけに剥がした
    "position": lambda v: (_is_seq(v, 3) and all(_is_scalar(x) for x in v)) \
    or _shape(v) == (3,),

    # primitive = **幾何原始形状の記述**。33 の producer を全部実行したところ、
    # 名前つき dict(fit_plane3 / obb / ransac_* …)と位置つきタプル
    # (aabb=(min,max) / fit_plane_3d=(点,法線,rms) / vol_bounding_box=6 整数 …)の
    # 2 系統が同居していた。**単一の正典は無い** — 台帳の消費側 8 op
    # (angle_between_lines(d1,d2) など)は primitive オブジェクトではなく
    # 生のベクトルを 2 本取る宣言で、primitive を制約していない(実測)。
    # そこで「弱いが本当に全員が満たす」条件だけを書く: 部品に名前がついた dict
    # か、2 つ以上の部品を並べたタプル/リスト。裸の配列やスカラは
    # 「どの原始形状なのか」を運べないので嘘として弾く
    "primitive": lambda v: isinstance(v, dict) or _is_seq(v) and len(v) >= 2,

    # rot_scale = match_logpolar_z の **(angle_deg, scale)**。docstring が
    # 「返り値 (angle_deg, scale)」と明記。2 つのスカラで、片方だけ返すと
    # Fourier-Mellin の意味(回転とスケールの同時推定)が失われる
    "rot_scale": lambda v: _is_seq(v, 2) and all(_is_scalar(x) for x in v),

    # shift = match_phase_3d の **整数シフト (dz,dy,dx)**。位相相関の答えは
    # 格子上の平行移動なので 3 成分ちょうど(サブボクセルは refine_* の仕事)
    "shift": lambda v: (_is_seq(v, 3) and all(_is_scalar(x) for x in v)) \
    or _shape(v) == (3,),
}


#: docstring が非有限を明示契約している op(例: esdf は「全自由なら +inf」、
#: register_spin/register_fpfh は「対応なしなら rmse=inf」の文書化済み番兵値、
#: sdf_* は esdf の契約 inf を min/max 代数で厳密伝播 — sdf_ops モジュール docstring)
#: mat_cond は「厳密特異なら inf を返す(raise しない)」を docstring 契約
#: 2026-09-02、狙い撃ちの網羅パスで初めて到達して足した 2 つ:
#:
#:   * warp_by_plane — ``cval`` の既定が **nan**。射影で元画像の外に出た画素を
#:     「値が無い」と言うのが契約で、0 で埋めると黒い縁が本物の絵に化ける。
#:   * triangulate — 視線が平行な対応は有限の 3-D 点を決めない。同日まで
#:     ``±inf`` を返しており、下流の ``depth > 0`` が **inf を「カメラ前方」として
#:     数えて** recover_pose の候補選択を歪めていた(``inf > 0`` は True)。
#:     NaN に直したので比較が False になり数えられない ―― NaN であること自体が
#:     契約なのでここに載せる。
#: 文書化済みの非有限を返す op(レンズ処方)。``lens_system`` の docstring が
#: 「*object_mm*: … ``inf`` for an object at infinity」と契約している通り、処方 dict の
#: ``object_mm`` は**無限遠が既定値**(平行光で近軸量を定義する)。有限に丸めると
#: 主点・焦点距離の意味が変わるので丸めない。``example_system`` は lens_system の
#: 処方をそのまま、``bend_singlet`` は ``system`` キーに同じ処方を返す(fuzz 2026-09-20 の
#: 3 件はすべてこの 1 つの inf、replay で確認)。
NONFINITE_BY_CONTRACT_PRESCRIPTION = {"lens_system", "example_system", "bend_singlet",
                                      # ★2026-10-11: ``system`` キーに最適化後の処方(同じ object_mm = inf)
                                      "optimize_lens",
                                      # ★2026-10-15: 絞りと像面の前の面は平面(R = inf、lens_system の規約どおり)
                                      "telecentric_lens",
                                      # ★2026-10-15: 図の values に処方の平面の R = inf と、無焦点の EFL / BFL = inf、
                                      #   分散の無い媒質の ν_d = inf を写す(lens_system の規約どおり)
                                      "lens_section_drawing", "lens_element_drawing",
                                      # ★2026-10-15: 非共軸の系(raytrace3d)は面の R = inf・物体の inf を記録に持ち、
                                      #   ゴーストの表・光線の束は「届かない光線 = NaN」(trace_rays と同じ規約)、
                                      #   図の values にも平面の R = inf を写す。opd_samples は瞳の外 = NaN、
                                      #   with_wavelength は処方(object_mm = inf)をそのまま返す。
                                      "noncoaxial_system", "noncoaxial_example", "noncoaxial_layout",
                                      "noncoaxial_drawing", "ghost_analysis", "ghost_path", "opd_samples",
                                      "with_wavelength",
                                      # ★2026-10-19: 照準 / ケラレ係数を設定した処方もそのまま返す(R = inf、object_mm = inf)
                                      "with_aiming", "set_vignetting",
                                      # ★2026-10-18: .zmx から読んだ処方(lensfile)は lens_system そのもの(物体が無限遠
                                      #   なら object_mm = inf、平面の R = inf、ファイル側の面の表の DISZ = INFINITY)
                                      "lens_file_read", "lens_file_system",
                                      # ★2026-12-24: 図(optdraw の values に平面の R = inf)と、読んだ報告をそのまま返す
                                      "lens_file_drawing",
                                      # ★2026-10-19: 構成ごとに解決した処方も lens_system そのもの(R = inf、object_mm = inf)
                                      "lens_configurations", "lens_with_configuration", "lens_add_configuration",
                                      # ★2026-10-19: 硝材置換・大域探索は処方(R = inf)を入れ子で返す
                                      "lens_substitute_glasses", "lens_global_search",
                                      # ★2026-10-19: 最適化後の処方(R = inf)を返す
                                      "optimize_lens_operands",
                                      # ★2026-10-20: 解を解いた・解を外した・afocal の・像面を曲げた処方(R = inf、object_mm = inf)と、
                                      #   その解の一覧(R = inf の行)を返す
                                      "lens_apply_solves", "lens_solve_set", "lens_solve_clear", "afocal_system",
                                      "lens_image_surface", "lens_solves_list"}

#: 文書化済みの非有限を返す op(計測の「測れなかった」)。
#:   * triangulate_column — 「NaN = 未確定画素(出力も NaN)」「交点が後方(Z<=0)や視線が
#:     平面と平行な画素は NaN」(docstring)。0 にすると「距離 0 の面」と混ざる。
#:   * m3c2_distance — 「片側に min_points だけ点が無い core は nan」(docstring)。
#:     「0 を返して変化なし」にしないのが設計。
#:   * piv_cross_correlate — 「相関の峰が立たない窓(テクスチャが無い・全面一様)は nan」で、
#:     何割が nan かを ``info["valid_fraction"]`` で併せて返す(fuzz では shadow_raycast の
#:     全画素 1 の影マップが b 側に入り全窓 nan)。
#: いずれも「非有限が契約」なので載せるが、**これ以外の非有限は見逃さない**(集合を
#: 広げすぎると本物の NaN バグが黙って通る — cadmap の注記と同じ)。
NONFINITE_BY_CONTRACT_MEASURE = {"triangulate_column", "m3c2_distance", "piv_cross_correlate"}

#: 分散分析表は「検定できない行」を **nan で返す**のが契約(残差と全体の行には
#: F も p も無く、``ms`` も全体行には無い。測定者が 1 人なら交互作用も検定できない)。
#: そこを 0 で埋めると「F=0 = 完全に有意でない」と読めてしまう —— 無いものは無いと
#: 書くほうが正しいので、非有限を契約として台帳に載せる(連鎖ファザーが実検出した)。
NONFINITE_BY_CONTRACT_MSA = {"msa_anova_table"}

#: ★2026-10-11(tests/test_ledger_contracts.py が初めて全台帳 op を呼んで挙げた分のうち、
#: **docstring が非有限を名指ししている**もの)。どれも「無い・測れない・届かない」を
#: 0 で埋めず nan / inf で言う設計で、実際に非有限だった欄と docstring の欄が一致する
#: ことを 1 本ずつ確かめた。docstring に書かれていない非有限(world_camera の depth の
#: inf など)は**載せていない** —— 台帳の負債(docs/LEDGER_CONTRACT_DEBT.json)に残る。
NONFINITE_BY_CONTRACT_LEDGER_GATE = {
    # opsmv: 無効の画素は NaN(左端の列と左右一致で落ちた画素)。valid と揃って返す約束。
    "binocular_disparity_ms", "binocular_distance_ms",
    "sphere_cap_height",          # shape_rel: 「外側は nan」
    "hertz_small_strain_error",   # force_from_radius: 「平頭(p = inf)は nan」
    "large_deformation_contact",  # F_hertz_from_radius: 「平頭は nan」(err_* はその比)
    "threshold_triangle",         # distance: 「範囲外は nan」
    "threshold_kittler",          # criterion: 「除いたビンは nan」
    "threshold_kapur",            # entropy: 「除いたビンは nan」
    "graph_rich_club_curve",      # ratio: 「null mean が 0 なら nan」/ z: 「null sd が 0 なら nan」
    "quickshift",                 # link: 「根は inf」
    "hierarchical_watershed",     # dynamics: 「各連結成分で最も深い盆地は inf」
    "grid_distances",             # 「届かないマスは inf」
    "ray_plane_range",            # 「前方に当たらない・平行なら inf」
    "ray_box_ranges",             # 「外れは inf」
    "understeer_gradient",        # critical_speed: 「無いものは inf」
    "idm_platoon_simulate",       # gap[:, 0] = inf(先頭車の前には誰もいない)
    "gs_render",                  # depth: 「alpha < 0.5 は NaN」
    "gradient_lut_build",         # mean_rgb: 「空のビンは nan」
    "failure_confusion",          # per_class_recall: 「無い行は nan」
    "diabolo_track",              # 「推定できないコマは NaN で ok = False」
    "diabolo_simulate",           # tension: 「exact のときだけ、paper は NaN」
    "diabolo_spheroid",           # b_paper_literal: 「根の中が負になる(NaN)」
}

#: 文書化済みの非有限を返す op(エネルギー弁別 X 線、2026-10-15)。どれも「その画素では値を作らない」が契約:
#:   * basis_material_decompose — 信号 0 以下・収束しない・飛ぶ画素は NaN で ``rejected`` に数える(docstring)。
#:   * r_value_map — L_high < min_log(ほぼ素通しで比が雑音だけ)の画素は NaN(docstring)。
#:   * effective_z_map — 照合の範囲の外(H より軽いか Fe より重い R、L_high が小さい)の画素は NaN(docstring)。
NONFINITE_BY_CONTRACT_DUALXRAY = {"basis_material_decompose", "r_value_map", "effective_z_map"}

NONFINITE_BY_CONTRACT = {"mesh_unfold_raster", "duct_flow",   # 部品の外の画素と壁の中は NaN(docstring どおり)
                         "line_defects", "scratch_regions",    # 細くて測れない線の幅と濃さは NaN(docstring どおり。0 では「測れた」に化ける)
                         "drift_monitor",               # 不良の点数が無い時の見逃しの割合は NaN(docstring どおり)
                         "camera_convention_find",      # error_px = inf: 点がカメラの後ろへ回る決まり(docstring)
                         "view_pixels_to_points",       # 深さの無い画素の点は NaN、理由は reason
                         "view_render",                 # 何も無い画素は depth = inf、normal と xyz = NaN
                         "view_visible_share",          # 全体の大きさが分からない物の share は NaN、理由つき
                         "group_kmeans", "group_mixture", "group_assign",   # sureness / distance of a row without a value or a second group
                         "rs_correct", "rs_distort",    # pixels not seen are NaN (flags 1; docstring)
                         "cloud_features", "cloud_groups", "gs_features", "gs_to_cloud",        # 無い値は NaN(近くに点が無い、向きが決まらない。docstring どおり)
                         "contour_features", "line_features",     # 無い値は NaN(開いた輪郭の面積、長さ 0 の線分の向き。docstring どおり)
                         "esdf", "register_spin", "register_fpfh",
                         "dic_displacement",    # 測れない点は u・v とも NaN で valid が偽(docstring どおり)
                         "cad_compare_photo",   # 比べられない画素は NaN(usable が偽、docstring どおり)
                         "sdf_union", "sdf_intersect", "sdf_subtract",
                         "sdf_smooth_union", "sdf_offset", "mat_cond",
                         "warp_by_plane", "triangulate",
                         "world_materials",     # "xyz" は空の画素が NaN(深度が無い所は世界座標も無い、docstring どおり)
                         "ball_truth",          # "markers_uv" は球の裏側の模様が NaN(docstring どおり)
                         "reproject",           # カメラの後ろ(深度 ≤ 0)の点は NaN(docstring どおり)
                         "kalman_ca",           # "innovation" は観測の無いコマ(z が NaN)で NaN
                         "mt_distance",         # 値の欠けた行の md_sq は NaN(docstring どおり)
                         "mt_limit",            # 当てはまる分布が無い時の "F" と "fit" は NaN(docstring どおり)
                         "mt_optimize",         # 上の答えを "limit" に持つ(docstring どおり)
                         "object_items",        # "wobble_*" と "scaling" だけ NaN = 目安・規則が無い(docstring どおり、列と条件は test_object_turning が固定)
                         "object_judge",        # 決められない部品の bad_score / reach は NaN(docstring どおり)
                         "object_table",        # 小さすぎて決まらない値は NaN、理由は "missing"(docstring どおり)
                         "ken_truth",           # "radius_px" はカメラの後ろ(深度 ≤ 0)で NaN(docstring どおり)
                         "catch_success_rate",  # "mean_lateral" は 1 回も捕れなければ nan(docstring どおり)
                         "raster_wipe_area",    # "path" は一筆ごとの区切りが NaN の行(docstring どおり。溢れは別に ValueError)
                         "swarm_field_from_tracks", "swarm_field_from_piv",  # 測れない格子は u・v が NaN で valid = False(module の規約どおり)
                         "velocity_deficit_map",  # 測れない格子(valid = False)は NaN(docstring どおり)
                         "potential_flow_cylinder",  # 円の内側は u・v が NaN(docstring どおり。流れの無い所)
                         "slope_slip_curve",    # 登れない角は slip が NaN で feasible = False(docstring どおり、立ち往生)
                         "cvar_cost_map",       # 通れない辺(悲観的な滑り ≥ s_max・データの角の範囲の外・地図の外)は inf(docstring どおり)
                         "risk_aware_path",     # 届かなければ cost が inf(docstring どおり)
                         "fresnel_water_air",    # 全反射の角度では屈折角が NaN で tir = True(docstring どおり、屈折光が無い)
                         "refracted_view",       # 収束しない/スネルの式を満たさない点は NaN と converged = False(docstring どおり)
                         "cylinder_lens_caustic",  # 光軸を横切らない光線(発散・全反射)の焦点は NaN(docstring どおり)
                         "trace_sensor_rays",    # ケラレ・全反射で失われた光線の起点と向きは NaN で vignetted = True(docstring どおり)
                         "scene_radiance",       # 何にも当たらない光線の t_mm は inf、失われた(NaN の)光線の放射輝度は NaN(docstring どおり)
                         "render_compare_prescriptions",  # レンズが届かない視野・測れない刃は NaN(docstring どおり)
                         "ocean_height_field",   # 単一モードでない海では omega_mode が NaN(docstring どおり)
                         "underwater_image",     # RGB でない画像では red_to_blue_kd_ratio が NaN(docstring どおり)
                         "lockin_ring_normals",  # 影が出る画素(A/DC >= 1/2)と DC <= 0 の画素は全マップが NaN で valid = False(docstring どおり、モデルの外)
                         "plant_color_index",   # 暗い画素(明るさ < dark_floor)は色度が決まらず index が NaN で valid = False(docstring どおり)
                         } | NONFINITE_BY_CONTRACT_METRICS | NONFINITE_BY_CONTRACT_OMNI360 \
                         | NONFINITE_BY_CONTRACT_ASTRO_FORENSICS \
                         | NONFINITE_BY_CONTRACT_OPTICS \
    | NONFINITE_BY_CONTRACT_CADMAP | NONFINITE_BY_CONTRACT_SPECULAR \
    | NONFINITE_BY_CONTRACT_PRESCRIPTION | NONFINITE_BY_CONTRACT_MEASURE \
    | NONFINITE_BY_CONTRACT_MSA | NONFINITE_BY_CONTRACT_LEDGER_GATE | NONFINITE_BY_CONTRACT_DUALXRAY     | NONFINITE_BY_CONTRACT_WALK

#: pool へ入れる 1 産物の上限バイト数。拡大系 op(upsample/uncrop/resize)の連鎖で
#: 体積が指数増殖し、後段の全 op が実質ハングする(wave-4 実測: ~34GB の voxel に
#: r=1 の morph_blackhat3d が 20 分+スラッシング)。上限超過は黙って捨てず
#: GROWTH として記録する(silent cap 禁止)。128MB ≈ float32 で 320³ 相当。
MAX_POOL_BYTES = 128 * 2 ** 20


def _nbytes(val):
    """産物の概算バイト数(ndarray は厳密、入れ物は再帰和、その他 0)。"""
    if isinstance(val, np.ndarray):
        return val.nbytes
    if isinstance(val, (list, tuple)):
        return sum(_nbytes(v) for v in val)
    if isinstance(val, dict):
        return sum(_nbytes(v) for v in val.values())
    return 0


def _classify(exc):
    if isinstance(exc, ValueError):
        return "CONTRACT"
    if isinstance(exc, (ImportError, ModuleNotFoundError, NotImplementedError)):
        return "OPTIONAL"      # optional 依存の明示エラーは白
    return "SUSPECT"


def _finite_ok(val):
    """ndarray(を含む入れ物)に NaN/Inf が無いか。数値以外は不問。"""
    if isinstance(val, np.ndarray):
        return val.dtype.kind not in "fc" or bool(np.isfinite(val).all())
    if isinstance(val, (list, tuple)):
        return all(_finite_ok(v) for v in val)
    if isinstance(val, dict):
        return all(_finite_ok(v) for v in val.values())
    if isinstance(val, float):
        return np.isfinite(val)
    return True


def _step_rng(chain_seed, name, occurrence, fallback):
    """引数束縛用の**位置に依存しない**乱数源。

    候補抽選(連鎖 rng)と引数抽選を分けるのが肝: 連鎖 rng は「次にどの op を
    引くか」で消費量が変わるため、op を 1 つ外すと以降の抽選が全部ずれ、
    最小化の再走が原理的に再現しなくなる(実測: 再現 48/65)。鍵を
    (連鎖 seed, op 名, その op の出現回数)にすると、**無関係な前段を落としても
    当該 op の引数抽選は不変**になり、pool の中身の違いだけが再現可否を決める
    = 削り込みが本来見たい依存関係そのものになる。
    """
    if chain_seed is None:
        return fallback                    # 旧来の呼び方(再現性を要求しない)
    key = zlib.crc32(name.encode("utf-8"))
    return np.random.default_rng((int(chain_seed) & 0xFFFFFFFF, key, occurrence))


#: 連鎖の実行中だけ cwd を移す先。``tempfile.gettempdir()`` の下に 1 つ作る。
#: ★2026-10-07: プロセスごとに分ける。固定名だと xdist の別ワーカーが同じ捨て場を共有し、片方の
#:   テストが「中身を消してから、何か落ちたことを確かめる」間に相手が消す/書く(Windows では開いている
#:   ファイルの unlink が PermissionError)。
_SCRATCH = "fullseye_chain_fuzz_scratch_%d" % os.getpid()


@contextlib.contextmanager
def _scratch_cwd():
    """連鎖の実行中だけ cwd を**捨て場**へ移す。

    ★探針が作る ``text`` は ``"ラベル 31"`` のように**相対パスとして成立する**。
    パス引数を台帳で ``text`` と宣言している書き込み op(``write_3mf`` など)に
    それが渡ると、op は素直に cwd へ書く —— cwd は repo 直下なので、スイートを
    回すたびに得体の知れないファイルが生まれる。2026-09-23 の実測で 9 本あり、
    **6 本は commit にも入っていた**(`git ls-files` は octal 引用するので
    ``grep`` が当たらず、`git status` にも出ないので長く気づかなかった)。

    op 名で除外しないのは、除外台帳が「パスを text で宣言する op」が増えるたびに
    伸びるため。守るべきは個々の op ではなく「**相対パスに書く行為**」なので、
    実行の側に 1 箇所だけ置く。生成器も内側に入れてある(生成器がファイルを
    作る型に変わっても同じ捨て場に落ちる)。
    """
    d = os.path.join(tempfile.gettempdir(), _SCRATCH)
    os.makedirs(d, exist_ok=True)
    prev = os.getcwd()
    os.chdir(d)
    try:
        yield d
    finally:
        os.chdir(prev)


def run_chain(ops, gens, rng, length, log, chain_seed=None, script=None,
              explore=0.0, census=None):
    """1 連鎖 = 型付き pool を育てながら op を実行。発見は log に積む。

    *script* に op 名の列を渡すと**その順で強制実行**する(--minimize の再走)。
    型が揃わない step は黙って飛ばす = その短縮では再現しない、と判定される。
    *chain_seed* は findings に載せて再現に使う。

    *census* に ``{"ran": set(), "bind_fail": set(), "no_input": set()}`` を渡すと、
    **返り値の trace(成功した op だけ)とは別に**、op ごとの到達状況を記録する。
    返す trace で覆われた op を数えると、以下の 3 つが区別できずに全部
    「未実行」へ落ちる —— これは repo の
    「発見ゼロは未実行の偽装かもしれない」をカバレッジ側でやり直す話:

    * ``ran`` —— ``fn`` を実際に呼んだ(拒否・例外でも呼んだことに変わりない)
    * ``bind_fail`` —— 必須引数が組めず **一度も呼んでいない**
    * ``no_input`` —— 入力型が pool に無く **一度も呼んでいない**
    """
    with _scratch_cwd():
        pool = {}
        for t, g in gens.items():
            pool[t] = [g(rng)]
        trace = []
        occ = {}
        by_name = {o[0]: o for o in ops} if script is not None else None
        # この連鎖が狙う op(決定的: 連鎖固有 seed から引く)。script 再走のときは
        # 狙いを持たない — 再現は与えられた op 列がすべてだから。
        target = None
        if script is None and explore > 0.0 and ops:
            target = ops[int(np.random.default_rng(
                zlib.crc32(b"target|%d" % (chain_seed or 0))).integers(len(ops)))]
        for i in range(len(script) if script is not None else length):
            if script is not None:
                op = by_name.get(script[i])
                if op is None:
                    continue
                name, dim, ins, out, fn = op
                if not all((t in pool and pool[t]) or t == "any" for t in ins):
                    if census is not None:
                        census["no_input"].add(name)
                    continue          # 入力型が揃わない = この短縮では到達不能
            else:
                # pool にある型を食える op を候補化
                cands = [o for o in ops
                         if all((t in pool and pool[t]) or t == "any" for t in o[2])]
                if not cands:
                    break
                # **狙いを持った拡散**。一様に引くと、候補が数百ある中から特定の op
                # が長さ 6 の枠内で選ばれる確率は低く、実測では 1500 連鎖でも 112 op
                # が「構造的には到達可能なのに一度も引かれない」ままだった。
                #
                # 最初は「まだプールに無い型を産む op を優先する」型空間バイアスを
                # 試したが、**効かなかった**(321 → 322 op、1500 連鎖で +1)。プールは
                # 最初から全生成器型で埋まっているので、優先対象がすぐ尽きるため。
                #
                # そこで **連鎖ごとに目標 op を 1 つ決め、そこへ寄せる**方式にした。
                # 目標は連鎖固有 seed から決めるので chain_seed だけで再現でき、
                # --minimize / --replay の前提を壊さない。1500 連鎖 / 434 op なら
                # 1 op あたり平均 3.5 連鎖が狙ってくれる勘定になる。
                if target is not None and rng.random() < explore:
                    hit = [o for o in cands if o[0] == target[0]]
                    if hit:
                        cands = hit
                    else:
                        # 目標が食う型を**産む** op を優先 = 1 手ぶん近づく
                        want = set(target[2])
                        step = [o for o in cands if o[3] in want]
                        if step:
                            cands = step
                name, dim, ins, out, fn = cands[rng.integers(len(cands))]
            occ[name] = occ.get(name, 0) + 1
            arng = _step_rng(chain_seed, name, occ[name], rng)
            if name in OP_ARG_BUILDERS:
                bound = OP_ARG_BUILDERS[name](pool, arng)
                # builder が **list** を返したら「data 引数だけを組んだ」の意で、
                # 残る必須引数の束縛は通常経路(op 固有 → 名前ヒント)に任せる。
                # tuple を返す builder(従来のもの)は (args, kwargs) 完成形。
                if isinstance(bound, list):
                    bound = _bind_args(name, fn, bound, arng)
            else:
                data_args = []
                for t in ins:
                    src = pool[t] if t != "any" else pool[arng.choice(sorted(pool))]
                    data_args.append(src[arng.integers(len(src))])
                bound = _bind_args(name, fn, data_args, arng)
            if bound is None:
                # **必須引数を組めなかった** = fn は一度も呼ばれていない。成功列
                # (trace)からも findings からも消えるので、これを数えないと
                # 「頑健で発見ゼロ」と「引数が作れず未実行」が同じ顔になる。
                if census is not None:
                    census["bind_fail"].add(name)
                continue
            args, kwargs = bound
            # ここから先は fn を必ず呼ぶ。**呼んだこと自体**を成否と別に記録する
            # (拒否された op も「実行済み」— 実行されていない op とは意味が違う)。
            if census is not None:
                census["ran"].add(name)
            big = sum(_nbytes(a) for a in args)
            if big > 32 * 2 ** 20:
                # 重い入力は実行前に予告(万一のストールでもログだけで犯人が判る)
                print(f"  big-input: {name} ({big / 2**20:.0f} MB)", flush=True)
            t0 = time.perf_counter()
            try:
                result = fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001 — ファザーの本懐
                kind = _classify(exc)
                if kind != "OPTIONAL":
                    log.append({"kind": kind, "op": name, "dim": dim,
                                "exc": type(exc).__name__, "msg": str(exc)[:200],
                                "trace": trace + [name], "seed": chain_seed,
                                "tb": traceback.format_exc(limit=3)})
                continue
            dt = time.perf_counter() - t0
            if dt > SLOW_S:
                log.append({"kind": "SLOW", "op": name, "dim": dim, "sec": round(dt, 1),
                            "trace": trace + [name], "seed": chain_seed})
            if name in ADAPTERS:
                result = ADAPTERS[name](result)
            if result is None:
                continue
            if not _finite_ok(result) and name not in NONFINITE_BY_CONTRACT:
                log.append({"kind": "NONFINITE", "op": name, "dim": dim,
                            "trace": trace + [name], "seed": chain_seed})
                continue                      # 毒は pool に入れない
            nb = _nbytes(result)
            if nb > MAX_POOL_BYTES:
                log.append({"kind": "GROWTH", "op": name, "dim": dim,
                            "mb": round(nb / 2 ** 20, 1),
                            "trace": trace + [name], "seed": chain_seed})
                continue                      # 巨大産物は pool に入れない(指数増殖防止)
            check = TYPE_CHECKS.get(out)
            if check is not None and not check(result):
                log.append({"kind": "TYPEMISS", "op": name, "dim": dim,
                            "exc": out, "msg": "declared %r but returned %s%s" % (
                                out, type(result).__name__,
                                getattr(result, "shape", "")),
                            "trace": trace + [name], "seed": chain_seed})
                continue                      # 型の嘘も pool に入れない
            trace.append(name)
            pool.setdefault(out, []).append(result)
        return trace


# --------------------------------------------------------------------------- #
# 網羅フェーズ: 全 op を「狙い撃ち」で 1 度は走らせる                          #
# --------------------------------------------------------------------------- #
# ランダム歩行は、型が繋がっていても**踏まない** op を必ず残す。実測(2026-09-02)
# では 707 op 中 196 が 500 連鎖 x 長さ 4 で一度も走らなかった一方、型到達性の
# 不動点計算では**構造的に到達不能な op は 0 件**だった(pool は最初から全生成器
# 型で埋まるので、入力が全部種型の op は長さ 1 で届く)。つまり残り 196 は
# 「頑健だから発見が無い」でも「到達不能」でもなく、**運が悪かっただけ**。
# 運に任せる理由は無いので、op ごとに最短のレシピを組んで直接叩く。
def type_recipes(ops, gens):
    """型 → その型を 1 つ作るための op 列(種のある型は空列)。

    ラウンドごとに「今作れる型」を広げる不動点計算なので、返る列は
    **ラウンド数の意味で最短**(同ラウンド内では台帳の並び順で先勝ち)。
    """
    recipe = {t: [] for t in gens}
    changed = True
    while changed:
        changed = False
        for name, _dim, ins, out, _fn in ops:
            if out in recipe:
                continue
            if not all(t in recipe or t == "any" for t in ins):
                continue
            steps = []
            for t in ins:
                for s in recipe.get(t, ()):
                    if s not in steps:
                        steps.append(s)
            recipe[out] = steps + [name]
            changed = True
    return recipe


def cover_script(op, recipe):
    """1 op を走らせるのに必要な最短の op 列(末尾がその op)。作れなければ None。"""
    name, _dim, ins, _out, _fn = op
    steps = []
    for t in ins:
        if t == "any":
            continue              # pool は必ず埋まっているので any は無条件で充足
        r = recipe.get(t)
        if r is None:
            return None
        for s in r:
            if s not in steps:
                steps.append(s)
    return steps + [name]


def cover_all(ops, gens, log, tries=8, base_seed=90_000, verbose=True):
    """全 op を 1 度は ``fn`` まで到達させる。返り = census(ran/bind_fail/no_input)。

    op ごとに最大 *tries* 種の seed を試す。1 回で足りないのは、レシピ途中の
    producer が入力値によっては拒否して型が pool に入らないことがあるため
    (乱数由来なので seed を変えれば通る)。**到達した時点で打ち切る**ので、
    素直に通る op は 1 回で終わる。
    """
    recipe = type_recipes(ops, gens)
    census = {"ran": set(), "bind_fail": set(), "no_input": set(),
              "unbuildable": set(), "ok": set()}
    for idx, op in enumerate(ops):
        name = op[0]
        if name in census["ok"]:
            continue              # レシピの途中で既に**成功**した op は再試行しない
        script = cover_script(op, recipe)
        if script is None:
            census["unbuildable"].add(name)
            continue
        for k in range(tries):
            seed = base_seed + idx * 101 + k
            trace = run_chain(ops, gens, np.random.default_rng(seed), 0, log,
                              chain_seed=seed, script=script, census=census)
            # trace = **値を返せた** op。呼べた(ran)との差が「毎回門前払い」
            # ―― これは「実行された」と「意味のある入力で試された」の違いで、
            # 数を 1 つしか出さないと後者の欠落が前者に隠れる。
            census["ok"].update(trace)
            if name in census["ok"]:
                break
        if verbose and (idx + 1) % 100 == 0:
            print(f"  cover {idx + 1}/{len(ops)}, 実行済み {len(census['ran'])}",
                  flush=True)
    # 到達した op は「組めなかった/型が無かった」の記録から外す(最終状態を残す)
    for key in ("bind_fail", "no_input"):
        census[key] -= census["ran"]
    return census


# --------------------------------------------------------------------------- #
# 収束フェーズ: 発見を「最小再現の連鎖」へ削る(delta debugging)               #
# --------------------------------------------------------------------------- #
#: 署名を作るときにメッセージから消す可変部分。良いエラーメッセージほど
#: 「負の bin が 127 個、最小 -1.176」のように**その実行固有の数**を含むので、
#: 素のメッセージで同一視すると同じ 1 件の問題が実行のたびに別署名になる
#: (実測: photon 族を足した波で署名が 99 → 238 に膨れ、増分のほぼ全部が
#: 「dtof_depth: hist has N negative bin(s) (min -X)」の N と X 違いだった)。
_NUM_RE = re.compile(r"[-+]?\d[\d,]*\.?\d*(?:[eE][-+]?\d+)?")


def signature(finding):
    """findings を同一視する鍵(main の集約と --minimize で同じ定義を使う)。

    メッセージ中の**数値を伏せて**から比べる。伏せないと、実行ごとに違う数を
    含むメッセージが別々の署名になり、収束(拡散 → 署名でまとめる)が機能しない。
    """
    msg = _NUM_RE.sub("#", finding.get("msg", ""))
    return (finding["kind"], finding["op"], finding.get("exc", ""), msg[:80])


def reproduces(ops, gens, script, seed, target):
    """*script* を強制実行して *target* 署名が再現するか。"""
    log = []
    run_chain(ops, gens, np.random.default_rng(seed), 0, log,
              chain_seed=seed, script=script)
    return any(signature(f) == target for f in log)


def minimize_finding(ops, gens, finding, verbose=True):
    """1 件の発見を最小の op 列へ削る。→ (script or None, 再現したか)。

    貪欲な delta debugging: 末尾(当該 op)は残したまま、前段を 1 つずつ外して
    署名が再現し続けるかを試す。**再現しなかった場合は正直に None を返す**
    (この段階で「短縮できた」と嘘をつくと、その後の推測パッチを誘発する)。
    """
    target = signature(finding)
    seed = finding.get("seed")
    script = list(finding.get("trace") or [])
    if seed is None or not script:
        return None, False
    if not reproduces(ops, gens, script, seed, target):
        return None, False              # trace 単独では再現しない(honest)
    i = 0
    while i < len(script) - 1:          # 末尾 = 当該 op は落とさない
        trial = script[:i] + script[i + 1:]
        if reproduces(ops, gens, trial, seed, target):
            script = trial              # 外しても再現 = その op は無関係
            if verbose:
                print(f"    - drop {len(script) + 1}->{len(script)} ops", flush=True)
        else:
            i += 1
    return script, True


def minimize_file(path, ops, gens, only=None):
    """署名 jsonl の各行を最小化し、再現スクリプトを書き出す。"""
    findings = [json.loads(ln) for ln in open(path, encoding="utf-8") if ln.strip()]
    if only:
        findings = [f for f in findings if f.get("op") == only]
    print(f"== 最小化 {len(findings)} 署名 <- {path}")
    out_lines, n_ok = [], 0
    for f in findings:
        head = f"[{f['kind']}] {f['op']}"
        script, ok = minimize_finding(ops, gens, f, verbose=False)
        if not ok:
            print(f"  {head}: 再現せず(seed/trace 不足 or 非決定的)— 短縮なし")
            out_lines.append(dict(f, minimal=None, reproduced=False))
            continue
        n_ok += 1
        print(f"  {head}: {len(f.get('trace') or [])} -> {len(script)} ops  {script}")
        out_lines.append(dict(f, minimal=script, reproduced=True))
    dst = os.path.splitext(path)[0] + "_minimal.jsonl"
    with open(dst, "w", encoding="utf-8") as fh:
        for rec in out_lines:
            rec.pop("tb", None)
            fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    print(f"== 再現できた {n_ok}/{len(findings)} 件 -> {dst}")
    if n_ok:
        print("== 再走コマンド例:")
        for rec in out_lines[:3]:
            if rec.get("minimal"):
                print(f"   py -3.11 tools/chain_fuzz.py --replay {rec['seed']} "
                      f"--script {','.join(rec['minimal'])}")


def main():
    os.environ.setdefault("FULLSEYE_SHOW", "off")      # the chains also call show_image: no windows on the screen of the person
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", type=int, default=200)
    ap.add_argument("--length", type=int, default=6)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "chain_fuzz.jsonl"))
    ap.add_argument("--minimize", metavar="JSONL",
                    help="署名 jsonl を読み、各発見を最小の op 列へ削る")
    ap.add_argument("--only", metavar="OP", help="--minimize をこの op に絞る")
    ap.add_argument("--replay", type=int, metavar="SEED",
                    help="--script を指定 seed で強制実行(最小再現の確認)")
    ap.add_argument("--script", help="--replay で実行する op 名のカンマ区切り")
    ap.add_argument("--explore", type=float, default=0.5,
                    help="型空間の探索バイアス [0,1]。まだプールに無い型を"
                         "産む op を優先する確率。0 で一様(旧挙動)")
    ap.add_argument("--cover-all", action="store_true",
                    help="ランダム歩行の前に、全 op を狙い撃ちで 1 度ずつ走らせる。"
                         "型が繋がっていても踏まれない op を運任せにしない")
    ap.add_argument("--cover-tries", type=int, default=8,
                    help="--cover-all で 1 op あたり試す seed 数")
    ap.add_argument("--coverage-out", metavar="JSON",
                    help="どの op が走り、どの op が一度も走らなかったかを書き出す。"
                         "「304/417」という数だけでは、残る 113 が頑健なのか"
                         "そもそも到達不能なのかが区別できない")
    args = ap.parse_args()
    if args.minimize:
        minimize_file(args.minimize, catalog(), make_generators(), only=args.only)
        return 0
    if args.replay is not None:
        if not args.script:
            print("--replay には --script が要る", file=sys.stderr)
            return 2
        script = [s for s in args.script.split(",") if s]
        log = []
        run_chain(catalog(), make_generators(), np.random.default_rng(args.replay),
                  0, log, chain_seed=args.replay, script=script)
        print(f"== replay seed={args.replay} script={script}")
        for f in log:
            print(f"  [{f['kind']}] {f['op']}: {f.get('exc', '')} {f.get('msg', '')[:120]}")
        if not log:
            print("  発見なし(この seed/script では再現しない)")
        return 0
    ops = catalog()
    gens = make_generators()
    log = []
    used = set()
    census = {"ran": set(), "bind_fail": set(), "no_input": set(), "unbuildable": set()}
    t0 = time.perf_counter()
    if args.cover_all:
        print(f"== 網羅フェーズ: {len(ops)} op を狙い撃ち(1 op あたり最大 "
              f"{args.cover_tries} seed)", flush=True)
        census = cover_all(ops, gens, log, tries=args.cover_tries)
        print(f"== 網羅後: fn を呼べた {len(census['ran'])}/{len(ops)} / "
              f"うち値を返せた {len(census['ok'])}")
        # 「呼べたが毎回拒否された」は**成功ゼロ**。呼べた数だけを出すと、
        # 「入力が絵に収まっていないので毎回 fail-closed」が「実行済み」に
        # 化ける ―― 未実行が発見ゼロに化けるのと同じ形の見落としである。
        refused = sorted(census["ran"] - census["ok"])
        if refused:
            print(f"   呼べたが毎回拒否 {len(refused)}: {refused[:14]}")
        for key, label in (("bind_fail", "必須引数が組めない"),
                           ("no_input", "入力型が pool に入らない"),
                           ("unbuildable", "レシピが組めない")):
            if census[key]:
                print(f"   {label} {len(census[key])}: "
                      f"{sorted(census[key])[:12]}")
        used |= census["ran"]
    for i in range(args.chains):
        # 連鎖固有 seed: 後から i 番目だけを正確に再走できる(--minimize の前提)
        chain_seed = args.seed * 1_000_003 + i
        trace = run_chain(ops, gens, np.random.default_rng(chain_seed),
                          args.length, log, chain_seed=chain_seed,
                          explore=args.explore, census=census)
        used.update(trace)
        # trace は**成功した op だけ**。実行して拒否された op を未実行に混ぜない
        used.update(census["ran"])
        if (i + 1) % 50 == 0:
            print(f"  {i + 1}/{args.chains} chains, findings {len(log)}, "
                  f"ops covered {len(used)}", flush=True)
    wall = time.perf_counter() - t0

    # 収束: 署名(kind, op, exc)でまとめる
    sig = {}
    for f in log:
        key = signature(f)
        sig.setdefault(key, {"n": 0, "sample": f})
        sig[key]["n"] += 1
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        for key, v in sorted(sig.items()):
            rec = dict(v["sample"])
            rec["count"] = v["n"]
            rec.pop("tb", None)
            fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")

    kinds = {}
    for f in log:
        kinds[f["kind"]] = kinds.get(f["kind"], 0) + 1
    print(f"\n== 拡散 {args.chains} 連鎖 x len {args.length}(seed {args.seed}, "
          f"{wall:.0f}s)")
    print(f"== op カバレッジ: {len(used)}/{len(ops)}")
    # 未到達を族ごとに出す。到達 0 の族は「頑健だから発見が無い」のではなく
    # 「そもそも連鎖が入ってこない」= 狭い sort の症状で、意味がまるで違う
    by_family = {}
    for name, fam, _ins, _out, _fn in ops:
        hit, miss = by_family.setdefault(fam, ([], []))
        (hit if name in used else miss).append(name)
    print("== 族ごとの到達: " + "  ".join(
        f"{fam} {len(h)}/{len(h) + len(m)}"
        for fam, (h, m) in sorted(by_family.items())))
    if args.coverage_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.coverage_out)), exist_ok=True)
        with open(args.coverage_out, "w", encoding="utf-8") as fh:
            json.dump({"total": len(ops), "covered": sorted(used),
                       "uncovered": sorted(n for n, *_ in ops if n not in used),
                       "by_family": {f: {"covered": sorted(h), "uncovered": sorted(m)}
                                     for f, (h, m) in sorted(by_family.items())}},
                      fh, ensure_ascii=False, indent=1)
        print(f"== カバレッジ内訳 -> {args.coverage_out}")
    print(f"== 発見(生): {kinds} / 署名数 {len(sig)}")
    print(f"== 署名一覧 -> {args.out}")
    order = {"SUSPECT": 0, "NONFINITE": 1, "SLOW": 2, "CONTRACT": 3}
    for key, v in sorted(sig.items(), key=lambda kv: (order.get(kv[0][0], 9), -kv[1]["n"])):
        kind, op, exc, msg = key
        if kind == "CONTRACT":
            continue                      # 白は件数のみ(ファイルには残す)
        print(f"  [{kind}] {op} x{v['n']} {exc}: {msg}")
    if len(sig) > sum(1 for k in sig if k[0] == "CONTRACT"):
        print("\n== 収束(最小再現): py -3.11 tools/chain_fuzz.py "
              f"--minimize {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
