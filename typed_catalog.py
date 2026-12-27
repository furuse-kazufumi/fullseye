# -*- coding: utf-8 -*-
"""型付きカタログ —— 進化レジストリへ橋渡しする op の**単一の真実源**(出荷モジュール)。

``ops3d`` / ``ops1d`` / ``opsmath`` / ``opsoptics`` … の台帳を 1 つの一覧
``catalog()`` に集め、束縛に必要な引数の既定(``PARAM_HINTS`` / ``OP_PARAM_HINTS``)と
返り値の型合わせ(``ADAPTERS``)を添える。``backends_typed`` がここを読んで
``tb_*`` 143 op を登録し、``tools/chain_fuzz`` もここを読んでファザーを回す。

★**なぜ独立したモジュールなのか(2026-09-05)**: これらは以前 ``tools/chain_fuzz.py``
(2,800 行の開発用ファザー、**wheel には同梱しない**)の中に住んでいた。
``backends_typed`` は ``sys.path`` に ``tools/`` を足して import し、失敗すると
``build()`` が ``return []`` で**黙って**いた —— ``FAILED_BACKENDS`` にも残らない。
その結果、``pip install fullseye`` した環境では **tb_* 143 op が一度も存在した
ことがなく**、しかも台帳は沈黙していた。0.1.9 のレビュー(Fable)が、
「wheel を建てて空の cwd から数える」ことで初めて捕まえた。

**出荷コードが開発道具に依存してはいけない。** 依存の向きは
``tools/chain_fuzz`` → ``typed_catalog`` であって、逆ではない。
"""
from __future__ import annotations

import numpy as np   # noqa: F401  (ヒント表の値に使う)

PARAM_HINTS = {
    # --- 2026-09-02: annotate / gfx2d / colortransport の必須引数 ------------
    # これが無いと束縛に失敗して op が**永久にスキップ**される。実測で
    # text_box / legend_box / scale_bar / crosshair がその状態だった
    # (annotate 25 op のうち 3 op しか到達していなかった原因)。
    # 値は「絵の中に確実に収まる」側へ寄せる —— 外に出ると fail-closed して
    # CONTRACT になり、結局その先の経路が走らない。
    "xy": lambda rng: (12.0, 12.0),
    "length": lambda rng: 20.0,
    "units_per_pixel": lambda rng: 0.5,
    "rect": lambda rng: (4, 4, 60, 40),
    "xlim": lambda rng: (0.0, 10.0), "ylim": lambda rng: (0.0, 5.0),
    "font_size": lambda rng: 12,
    # ここに "radius": 6.0 があったが、下の 1.5 に上書きされて死んでいた。
    # 現行の挙動は 1.5 なので、死んでいる側を消す(ruff F601)。
    "offset": lambda rng: (2, 2),
    "reg": lambda rng: 0.1,
    "levels": lambda rng: 256,
    "data_range": lambda rng: 1.0,
    "center": lambda rng: 0.5, "width": lambda rng: 0.5,
    "gamma": lambda rng: float(rng.uniform(0.5, 2.0)),
    "cutoff": lambda rng: 0.1, "low": lambda rng: 0.05, "high": lambda rng: 0.2,
    "sigma": lambda rng: 1.0, "scale": lambda rng: 2.0,
    "angle_deg": lambda rng: float(rng.uniform(-90, 90)),
    "factor": lambda rng: 2, "matrix": lambda rng: np.eye(3),
    "p0": lambda rng: (2.0, 2.0, 2.0), "p1": lambda rng: (13.0, 13.0, 13.0),
    "iterations": lambda rng: 3, "psf": lambda rng: None,   # None -> skip op
    "markers": lambda rng: None,
    "rate": lambda rng: 100.0, "new_rate": lambda rng: 50.0,
    "x": lambda rng: 1.0, "step": lambda rng: 2,
    "radius": lambda rng: 1.5, "ratio": lambda rng: 0.2,
    # 励起サイクル数(パイルアップ補正の分母)。tcspc_simulate 既定の総カウント
    # ~87 に対して十分大きくないと Coates 逆変換が定義域を外れる
    "cycles": lambda rng: 1_000_000,
    # 角度分解能。既定の (5,5) はファザーの 32x32 image2d を割り切れず
    # lf_from_mla が必ず ValueError になるので、割り切れる (4,4) を渡す
    "angular": lambda rng: (4, 4),
    "extent": lambda rng: 1.0, "lo": lambda rng: 0.8, "hi": lambda rng: 1.2,
    "strength": lambda rng: 0.5, "voxel": lambda rng: 0.5,
    "lights": lambda rng: (lambda L: L / np.linalg.norm(L, axis=1, keepdims=True))(
        np.array([[0.3, 0.3, 1.0], [-0.3, 0.3, 1.0], [0.3, -0.3, 1.0],
                  [-0.2, -0.2, 1.0]])),
    "k": lambda rng: 8, "n": lambda rng: 64, "size": lambda rng: 8,

    # --- 幾何・カメラ系(2026-09-01 追加)----------------------------------- #
    # 未到達 op の内訳を実測したところ、100 件中 **70 件が「必須引数を束縛でき
    # ず黙ってスキップ」**だった。記録も残らないので、外からは「頑健だから
    # 発見が無い」のと区別できない ―― カバレッジが数だけだった件と同じ形の
    # 見落としである。頻度順に不足していた引数へ、**プールの寸法と辻褄の合う**
    # 値を与える(points は [0,10]^3、image2d は 32x32、voxel は 16^3)。
    #
    # これは既に到達している op の挙動を変えない: 名前ヒントは**必須引数**に
    # しか効かず、これまで該当 op は丸ごとスキップされていたので、変わるのは
    # 「一度も実行されない」から「実行される」への一方向だけである。
    "K": lambda rng: np.array([[32.0, 0.0, 16.0],
                               [0.0, 32.0, 16.0],
                               [0.0, 0.0, 1.0]]),          # 32x32 画像の内部行列
    "K1": lambda rng: np.array([[32.0, 0.0, 16.0], [0.0, 32.0, 16.0], [0.0, 0.0, 1.0]]),
    "K2": lambda rng: np.array([[32.0, 0.0, 16.0], [0.0, 32.0, 16.0], [0.0, 0.0, 1.0]]),
    "fx": lambda rng: 32.0, "fy": lambda rng: 32.0,
    "cx": lambda rng: 16.0, "cy": lambda rng: 16.0,
    "R": lambda rng: np.eye(3), "t": lambda rng: np.array([0.0, 0.0, 12.0]),
    # 多視点(carve / visual_hull / fuse)。3 視点を Z 軸まわりに配置する
    "Ks": lambda rng: [np.array([[32.0, 0.0, 16.0], [0.0, 32.0, 16.0],
                                 [0.0, 0.0, 1.0]])] * 3,
    "Rs": lambda rng: [np.eye(3)] * 3,
    "ts": lambda rng: [np.array([0.0, 0.0, 12.0 + 2.0 * i]) for i in range(3)],
    # RANSAC の内れ値許容。points プールは [0,10]^3 なのでその 2% 相当
    "thresh": lambda rng: 0.2,
    # voxel 化の対象領域と解像度。points プールを丸ごと含む箱にする。
    #
    # **``bounds`` はこのライブラリ内で 3 つの流儀がある**(2026-09-02 実測):
    #   match3d          … ``(lo, hi)`` = 3 次元ベクトル 2 本
    #   tsdf_fusion / occupancy(3-D) … ``((xmin,xmax),(ymin,ymax),(zmin,zmax))``
    #   occupancy(2-D)   … ``(xmin, xmax, ymin, ymax)`` の平坦 4 要素
    # 取り違えは**両方向とも例外**になるので黙って違う体積が出ることは無い
    # (確認済み)が、名前ヒント 1 つでは全部を満たせない。既定は match3d 流に
    # 置き、((xmin,xmax),...) を要る op は下の OP_PARAM_HINTS で名指しする。
    # それまでの平坦 6 要素はどの流儀にも当たらず、4 op が毎回拒否されていた。
    "bounds": lambda rng: ((0.0, 0.0, 0.0), (10.0, 10.0, 10.0)),
    "res": lambda rng: 16,
    "alpha": lambda rng: 1.0,
    # 3 点から線・面を作る系の 2 番目・3 番目の点(1 番目は型プールから来る)
    "b": lambda rng: np.array([1.0, 0.0, 0.0]),
    "c": lambda rng: np.array([0.0, 1.0, 0.0]),
    # 曲面フィットの座標軸(x は型プールから来る)
    "y": lambda rng: np.linspace(0.0, 1.0, 64),
    "z": lambda rng: np.linspace(0.0, 1.0, 64),
    "a": lambda rng: 1.0,
    # 時間軸の単位。T=32 / fps=32 なので 4 Hz はちょうど bin に乗り、
    # 3-5 Hz の通過帯域が空にならない
    "fps": lambda rng: 32.0, "f_lo": lambda rng: 3.0, "f_hi": lambda rng: 5.0,
    # 回転数。既定 rate=100 Hz・samples_per_rev=64 では 60 rpm が 32 Hz で
    # Nyquist 50 Hz に収まる。1800 rpm だとエイリアス検査で毎回弾かれ、
    # 次数比分析 2 op が一度も実行されない
    "rpm": lambda rng: 60.0,
    # 四元数の積は**非可換**なので、左右は既定に頼らせず必ず引く
    "side": lambda rng: "left" if rng.random() < 0.5 else "right",
    "axis_rgb": lambda rng: (lambda v: v / np.linalg.norm(v))(
        rng.standard_normal(3)),
    "direction_rgb": lambda rng: (lambda v: v / np.linalg.norm(v))(
        rng.standard_normal(3)),
    "angle_rad": lambda rng: float(rng.uniform(-np.pi, np.pi)),

    # --- 2026-09-02: 網羅パスで「束縛できない」と挙がった 58 op の残り ------- #
    # 値はプールの寸法に合わせる(points は [0,10]^3 / voxel・sdf は 16^3 /
    # image2d と depth は 32x32)。名前ヒントは**必須引数にしか効かない**ので、
    # これまで丸ごとスキップされていた op が走るようになるだけで、既に到達
    # している op の挙動は変わらない。
    "tau": lambda rng: 0.5,               # fscore の一致許容(点群スケールの 5%)
    "trunc": lambda rng: 0.5,             # TSDF の切り詰め幅
    "tol": lambda rng: 0.5,               # クラスタリングの連結許容
    "min_voxels": lambda rng: 4,
    "min_inliers": lambda rng: 8,
    "min_distance": lambda rng: 2,
    "voxel_size": lambda rng: 0.5,
    "max_radius": lambda rng: 2.0,
    "spatial_sigma": lambda rng: 2.0, "range_sigma": lambda rng: 0.5,
    "ss": lambda rng: 2,                  # antialias の超解像倍率
    "r": lambda rng: 0.5,                 # sdf_offset のオフセット量
    "degree": lambda rng: 3,
    "n_bits": lambda rng: 8,
    "n_labels": lambda rng: 6,
    "count": lambda rng: 64, "seed": lambda rng: 0, "dt": lambda rng: 0.05,
    "rvec": lambda rng: np.zeros(3),
    # 反射・対称性の平面。点群 [0,10]^3 の中心を通る水平面
    "plane_point": lambda rng: np.array([5.0, 5.0, 5.0]),
    "plane_normal": lambda rng: np.array([0.0, 0.0, 1.0]),
    # 平面掃引の深度候補。カメラを z=20 に置いているので点群を挟む範囲
    "depth_candidates": lambda rng: np.linspace(8.0, 26.0, 12),
    # 射影変換。恒等に近い微小変形(恒等そのものだと op が仕事をしない)
    "H": lambda rng: np.array([[1.0, 0.02, 1.0], [0.0, 1.0, -1.0], [0.0, 0.0, 1.0]]),
    # 位置合わせの 4x4。恒等 = 「完全に合っている」側の端で、内れ値率 1.0 が
    # 出るのが正しい —— 端の値が出ることを確かめるのも検査のうち
    "transform": lambda rng: np.eye(4),
    "gt_transform": lambda rng: np.eye(4), "est_transform": lambda rng: np.eye(4),
    # --- DEM 解析(2026-09-06) ------------------------------------------
    # `cell_size` は 10 op で**必須**(既定値を置かない設計 —— 標高とセル寸法の
    # 単位が食い違うと傾斜が桁で狂うため)。ここに無いと 13 op 中 10 op が
    # 「引数が組めない」で永久にスキップされ、発見ゼロに見える。
    # 値は `depth` 種(1.0 + rng.random((32,32)) = 起伏 1 m)に対して、
    # 傾斜が飽和も消失もしない 1 m を採る。
    "cell_size": lambda rng: 1.0,
    # --- PIV(2026-09-06) --------------------------------------------------
    # 合成 op は入力型を持たない(引数だけの源)ので、必須引数が全部ここに
    # 無いと **1 度も走らない**。`shape` はプールの 2-D 画像と揃えて 32x32。
    "shape": lambda rng: (32, 32),
    "displacement": lambda rng: (1.3, -2.1),      # 整数でない = 小数部を踏む
    # 窓中心の格子。`piv_sample_at_windows` は添字を配列内へ丸め込むので、
    # 場の大きさが違っても成立する(小さすぎる場では同じ点を複数回引く)。
    "info": lambda rng: {"rows": np.array([8.0, 16.0, 24.0]),
                         "cols": np.array([8.0, 16.0, 24.0])},
    "pixel_size_m": lambda rng: 1e-5,             # 10 um/px
    "dt_s": lambda rng: 2e-4,                     # 200 us
    "azimuth_deg": lambda rng: 135.0,     # 南東。0/90/180/270 の軸に乗せない
    # 視点。32x32 の種に対して内側で、かつ**中心でも角でもない**位置
    # (中心対称・角対称の取りこぼしを避ける)
    "observer_rc": lambda rng: (11, 7),
    # --- 地心座標(2026-09-06)------------------------------------------
    # 東京付近。極や日付変更線のような端は OP_PARAM_HINTS で狙い撃つべきで、
    # 名前ヒントは「普通の場所」を入れる(端の検査は単体テストの仕事)。
    "lat_deg": lambda rng: 35.684,
    "lon_deg": lambda rng: 139.735,
    "lat0_deg": lambda rng: 35.684,
    "lon0_deg": lambda rng: 139.735,
    "d_lat_deg": lambda rng: 1.0 / 3600.0,        # 1 秒メッシュ
    "d_lon_deg": lambda rng: 1.0 / 3600.0,
    "distance_m": lambda rng: 5000.0,
    "zoom": lambda rng: 15,
    # --- 高さの基準・測地成果(2026-09-22)--------------------------------
    # これらの op は**わざと既定値を持たない**(黙って仮定すると「例外は出ないが
    # 数百 m ずれた座標」が出る)。だから束縛の値はここに置く。
    "h_m": lambda rng: 40.0,
    "h0_m": lambda rng: 10.0,          # h_m と違える(でないと ENU が恒等的に 0)
    # 旧日本測地系 → WGS84 の 3 パラメータと、ベッセル楕円体。
    "dx_m": lambda rng: -146.414,
    "dy_m": lambda rng: 507.337,
    "dz_m": lambda rng: 680.507,
    "a_from_m": lambda rng: 6377397.155,
    "f_from": lambda rng: 1.0 / 299.152813,
    "a_to_m": lambda rng: 6378137.0,
    "f_to": lambda rng: 1.0 / 298.257223563,
}


OP_PARAM_HINTS = {
    # 条件の文(2026-12-27)。どの行も落とさない物でなく、項目の名前が要る
    ("contour_select", "condition"): lambda rng: "length > 5 and points >= 3",
    ("line_select", "condition"): lambda rng: "length > 0.5",
    ("cloud_select", "condition"): lambda rng: "nearest_distance > 0 and not outlier(z, 5)",
    ("gs_select", "condition"): lambda rng: "opacity > 0.1 and length < 5",
    ("cloud_select_groups", "condition"): lambda rng: "points > 3",
    ("select_rows", "condition"): lambda rng: "area > 200 and circularity > 0.8",
    **{(op, "k"): lambda rng: 2 for op in ("group_kmeans", "group_mixture", "group_pixels")},
    # プレノプティック MLA の生成元。
    ("mla_surface", "pitch_mm"): lambda rng: 0.06,
    ("mla_surface", "radius_mm"): lambda rng: 0.12,
    # omni360: scalar geometry stays small; structured rigs are built in chain_fuzz.
    ("cubemap_from_equirect", "face_size"): lambda rng: 16,
    ("equirect_filter_gaussian", "sigma_deg"): lambda rng: 4.0,
    ("equirect_weight_map", "h"): lambda rng: 16,
    ("equirect_weight_map", "w"): lambda rng: 32,
    ("ods_depth_to_disparity", "ipd_m"): lambda rng: 0.064,
    ("ods_depth_to_disparity", "w"): lambda rng: 32,
    ("ods_disparity_to_depth", "ipd_m"): lambda rng: 0.064,
    ("ods_disparity_to_depth", "w"): lambda rng: 32,
    ("stereo_parallax_budget", "disparity_px"): lambda rng: 2.0,
    ("stereo_parallax_budget", "width_px"): lambda rng: 1920,
    ("stereo_parallax_budget", "viewing_distance_m"): lambda rng: 2.0,
    ("stereo_parallax_budget", "screen_width_m"): lambda rng: 0.7,
    ("stereo_parallax_budget", "ipd_m"): lambda rng: 0.064,
    ("equirect_rotate", "R"): lambda rng: np.array(
        [[np.cos(0.1), 0.0, np.sin(0.1)], [0.0, 1.0, 0.0],
         [-np.sin(0.1), 0.0, np.cos(0.1)]]),
    # 複素平面の面(2026-09-22)。既定の 256x256 はファザーには重いので、
    # op ごとに小さい窓を渡す(名前ヒントにすると他の族の "shape" を巻き込む)。
    ("cplx_plane_grid", "shape"): lambda rng: (24, 24),
    ("cplx_rational_field", "shape"): lambda rng: (24, 24),
    ("cplx_newton_basins", "shape"): lambda rng: (24, 24),
    ("cplx_newton_basins", "max_iter"): lambda rng: 12,
    ("cplx_escape_time", "shape"): lambda rng: (24, 24),
    ("cplx_escape_time", "max_iter"): lambda rng: 12,
    ("potential_flow_joukowski", "shape"): lambda rng: (24, 24),
    # 一筆書きと振り子(2026-09-22)。名前ヒントにすると他の族の "phase" や
    # "n_points" を巻き込むので、op ごとに置く。
    ("stipple_points_from_image", "n_points"): lambda rng: 40,
    # ★打ち直しは**入力の頂点数より少ない標本を拒否する**(角を切って線が短くなり、
    #   濃淡の再現が壊れるため)。探針より確実に多い数を渡す。
    ("stroke_resample_closed", "n_points"): lambda rng: 4096,
    ("contour_epicycle_chain", "phase"): lambda rng: 0.25,
    # 局所 ENU(2026-09-22)。名前ヒントだけだと基準点と観測点が同じ緯経になり、
    # 東西成分が恒等的に 0 の**退化した探針**になる。基準点をずらして 3 成分を出す。
    ("dem_enu_from_geodetic", "lat0_deg"): lambda rng: 35.600,
    ("dem_enu_from_geodetic", "lon0_deg"): lambda rng: 139.600,
    ("dem_geodetic_from_enu", "lat0_deg"): lambda rng: 35.600,
    ("dem_geodetic_from_enu", "lon0_deg"): lambda rng: 139.600,
    # ★2026-10-07: 一時ファイル名にはプロセス番号を入れる(固定名だと xdist の別ワーカーが同じファイルを
    #   同時に書き直し、読む側が壊れた zip や途中の G-code を掴む)。
    # printpath(2026-09-21)。読む op のパスは、その場で書いた小さな本物のファイルにする(無いパスは CONTRACT で
    # 永久に走らない)。書く op のパスは一時ディレクトリ。z は種の mesh(単位立方体あたり)に当たる高さ。
    ("gcode_read", "path"): lambda rng: __import__("printpath").gcode_write(
        __import__("printpath").contours_to_gcode({"ring": __import__("numpy").zeros(4, int),
                                                   "x": __import__("numpy").array([0.0, 4.0, 4.0, 0.0]),
                                                   "y": __import__("numpy").array([0.0, 0.0, 3.0, 3.0])}, 0.2),
        __import__("os").path.join(__import__("tempfile").gettempdir(), "fullseye_fuzz_%d_" % __import__("os").getpid() + "printpath.gcode")),
    ("gcode_write", "path"): lambda rng: __import__("os").path.join(__import__("tempfile").gettempdir(), "fullseye_fuzz_%d_" % __import__("os").getpid() + "printpath_w.gcode"),
    ("write_3mf", "path"): lambda rng: __import__("os").path.join(__import__("tempfile").gettempdir(), "fullseye_fuzz_%d_" % __import__("os").getpid() + "printpath.3mf"),
    ("read_3mf", "path"): lambda rng: __import__("printpath").write_3mf(
        __import__("os").path.join(__import__("tempfile").gettempdir(), "fullseye_fuzz_%d_" % __import__("os").getpid() + "printpath_r.3mf"),
        (__import__("numpy").array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]]), __import__("numpy").array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [0, 3, 2]]))),
    ("mesh_slice_contours", "z"): lambda rng: 0.5,
    ("contours_to_gcode", "z"): lambda rng: 0.2,
    ("gcode_layer_image", "layer"): lambda rng: 0,
    ("mesh_slice_stack", "layer_mm"): lambda rng: 0.25,
    ("mesh_slice_stack", "px_per_mm"): lambda rng: 4.0,
    # conngraph の次元 op(2026-09-21): 層 id は 0..L-1 が連続で、U は層 0 の列数に合わせる。種の conn_graph は
    # 12 ノードなので 3 層 × 4 ノード、U は (N=8, 4)。全体既定の labels(領域ラベル)では層が飛ぶ。
    ("graph_block_shuffle", "labels"): lambda rng: np.repeat(np.arange(3), 4),
    ("graph_layer_propagate", "labels"): lambda rng: np.repeat(np.arange(3), 4),
    ("graph_layer_propagate", "U"): lambda rng: rng.random((8, 4)),
    ("states_layer_dimension", "labels"): lambda rng: np.repeat(np.arange(3), 4),
    ("states_layer_dimension", "X"): lambda rng: rng.random((8, 12)),
    # live4d(2026-09-21)。shape の全体既定 (32, 32) は 2-D なので 3 整数に。fps / f_lo / f_hi の全体既定
    # (32 / 3 / 5 Hz)は 8 フレームの種では帯域に FFT bin が 1 つも入らず、増幅 op が永久に CONTRACT になる。
    ("volseq_synth_beating", "shape"): lambda rng: (8, 12, 12),
    ("volseq_synth_dividing", "shape"): lambda rng: (8, 12, 12),
    ("volseq_synth_beating", "n_frames"): lambda rng: 8,
    ("volseq_synth_dividing", "n_frames"): lambda rng: 8,
    ("volseq_magnify_motion", "fps"): lambda rng: 1.0,
    ("volseq_magnify_motion", "f_lo"): lambda rng: 0.1,
    ("volseq_magnify_motion", "f_hi"): lambda rng: 0.3,
    ("volseq_magnify_motion", "alpha"): lambda rng: 3.0,
    ("volseq_render_orbit", "n_frames"): lambda rng: 2,
    ("volseq_render_orbit", "size"): lambda rng: 16,
    ("volseq_render_orbit", "depth_samples"): lambda rng: 8,
    ("volseq_pathline_orbit", "n_frames"): lambda rng: 2,
    ("volseq_pathline_orbit", "size"): lambda rng: 16,
    ("volseq_pathline_orbit", "n_seeds"): lambda rng: 10,
    ("volseq_pathline_render", "size"): lambda rng: 16,
    ("volseq_pathline_render", "n_seeds"): lambda rng: 10,
    # videocube(2026-09-21)。GIF の書き出し先は必須引数なので、fuzz では一時ディレクトリの 1 ファイルに書く
    # (無いと束縛に失敗して op が永久にスキップされる)。
    ("video_write_gif", "path"): lambda rng: __import__("os").path.join(__import__("tempfile").gettempdir(), "fullseye_fuzz_%d_" % __import__("os").getpid() + "video_cube.gif"),
    # conngraph(2026-09-20)。`graph_rich_club` の `k` に既定は無い(次数の閾値は
    # グラフの大きさで意味が変わる)。束縛しないとファザーからは永久に未実行。
    # 種(12 ノード 2 クリーク)の総次数は 10 前後なので、部分グラフが残る 2 にする。
    ("graph_rich_club", "k"): lambda rng: 2,
    # dic.strain_from_displacement は **window と method に既定を置かない**
    # (置くと 2 度の剛体回転で 600 µε の嘘が黙って出る。`dic.py` の注記)。
    # 束縛しないとファザーからは永久に未実行になるので、ここで名指しする。
    ("strain_from_displacement", "window"): lambda rng: 9,
    ("strain_from_displacement", "method"): lambda rng: "green",
    # 小さい弾性ひずみの探針用材料 / Material and coverage for the small probe fixtures.
    ("stress_from_strain", "young_pa"): lambda rng: 70e9,
    ("stress_from_strain", "poisson"): lambda rng: 0.33,
    ("stress_from_strain", "mode"): lambda rng: "plane_stress",
    ("stress_from_strain", "yield_stress_pa"): lambda rng: 350e6,
    ("stress_uncertainty", "coverage"): lambda rng: 0.5,
    # blob 族(2026-09-06)。`blob_select` は「両端とも None なら拒否」なので
    # 束縛しないと**毎回例外**で終わり、カバレッジ表では「呼べたが失敗」に
    # なる。面積の下限だけを与えて、種の 3 物体のうち小さい棒が落ちる値にする。
    ("blob_select", "feature"): lambda rng: "area",
    ("blob_select", "vmin"): lambda rng: 10.0,
    # 1 起点。0 は背景なので拒否される —— 既定の 0 に任せると毎回 ValueError。
    ("blob_region", "index"): lambda rng: 1,
    # 矩形で選ぶ op(2026-12-27): area は (x, y, 幅, 高さ)
    ("blob_select_in", "area"): lambda rng: (0, 0, 40, 40),
    ("object_select", "where"): lambda rng: "area > 20 and extent > 0.3",
    ("object_suggest", "good"): lambda rng: [1],
    ("object_suggest", "bad"): lambda rng: [2],
    ("region_select_in", "area"): lambda rng: (0, 0, 40, 40),
    ("polygon_select_in", "area"): lambda rng: (-100, -100, 200, 200),
    # blob_seeds の `h` に既定は無い(絶対値でなければ意味を持たないので、
    # 「正規化画像に対する比」を既定にするのは xsk2_h_maxima の穴そのもの)。
    # 種の距離マップは最大 4 px 程度なので、1.0 なら種が 2 つ以上残る。
    ("blob_seeds", "h"): lambda rng: 1.0,
    # optscene.observe_surface は既定 (256, 256) x supersample 2 で **117 秒**
    # かかる(2026-09-06 実測。32:0.25 / 64:0.69 / 128:2.40 / 256:19.1 秒
    # (supersample 1)、supersample 2 で更に 6 倍)。ファザーの仕事は型と契約の
    # 検査であって性能測定ではないので、ここでは 32x32 x 1 で呼ぶ(0.25 秒)。
    # ★ 既定値そのものが重い件は別扱い —— docstring に費用表を書き、
    #   docs/KNOWN_ISSUES.md に「解いていない」として残した。ここで軽くするのは
    #   検査を通すためであって、遅さを隠すためではない。
    # fourier_smooth(points, keep) の keep は既定が無い必須引数。束縛できないと
    # 「引数が組めない」で永久にスキップされ、カバレッジ表には未到達として
    # しか出ない(2026-09-06 の初回計測で 13 op 中この 1 本だけ落ちた)。
    # 表面粗さ。制約は 2*dx <= lambda_lo < lambda_hi <= n*dx / 0<hurst<1 / sq>0 / n>=8。
    # サブピクセル計測。測定線の生成 op は入力を取らないので全引数にヒントが要る。
    ("gen_measure_rectangle2", "row"): lambda rng: 16.0,
    ("gen_measure_rectangle2", "col"): lambda rng: 16.0,
    ("gen_measure_rectangle2", "phi"): lambda rng: 0.0,
    ("gen_measure_rectangle2", "length1"): lambda rng: 12.0,
    ("gen_measure_rectangle2", "length2"): lambda rng: 3.0,
    ("gen_measure_rectangle2", "shape"): lambda rng: (32, 32),
    ("gen_measure_arc", "center_row"): lambda rng: 16.0,
    ("gen_measure_arc", "center_col"): lambda rng: 16.0,
    ("gen_measure_arc", "radius"): lambda rng: 10.0,
    ("gen_measure_arc", "angle_start"): lambda rng: 0.0,
    ("gen_measure_arc", "angle_extent"): lambda rng: 1.5,
    ("gen_measure_arc", "width"): lambda rng: 3.0,
    ("gen_measure_arc", "shape"): lambda rng: (32, 32),
    ("translate_measure", "drow"): lambda rng: 1.0,
    ("translate_measure", "dcol"): lambda rng: 1.0,
    ("align_metrology_model", "drow"): lambda rng: 1.0,
    ("align_metrology_model", "dcol"): lambda rng: 1.0,
    ("add_metrology_object_line_measure", "row1"): lambda rng: 4.0,
    ("add_metrology_object_line_measure", "col1"): lambda rng: 4.0,
    ("add_metrology_object_line_measure", "row2"): lambda rng: 28.0,
    ("add_metrology_object_line_measure", "col2"): lambda rng: 28.0,
    ("add_metrology_object_circle_measure", "row"): lambda rng: 16.0,
    ("add_metrology_object_circle_measure", "col"): lambda rng: 16.0,
    ("add_metrology_object_circle_measure", "radius"): lambda rng: 8.0,
    ("add_metrology_object_rectangle2_measure", "row"): lambda rng: 16.0,
    ("add_metrology_object_rectangle2_measure", "col"): lambda rng: 16.0,
    ("add_metrology_object_rectangle2_measure", "phi"): lambda rng: 0.0,
    ("add_metrology_object_rectangle2_measure", "l1"): lambda rng: 10.0,
    ("add_metrology_object_rectangle2_measure", "l2"): lambda rng: 6.0,
    ("add_metrology_object_ellipse_measure", "row"): lambda rng: 16.0,
    ("add_metrology_object_ellipse_measure", "col"): lambda rng: 16.0,
    ("add_metrology_object_ellipse_measure", "phi"): lambda rng: 0.0,
    ("add_metrology_object_ellipse_measure", "ra"): lambda rng: 10.0,
    ("add_metrology_object_ellipse_measure", "rb"): lambda rng: 6.0,
    ("add_metrology_object_generic", "otype"): lambda rng: "circle",
    ("add_metrology_object_generic", "params"): lambda rng: (16.0, 16.0, 8.0),
    # 2026-09-15: 画素 → mm。第 1 引数は measurement / table の種で束縛されるが、
    # 校正値には既定が無い(置くと「公称倍率で換算する」事故そのものになる)。
    ("mm_per_px_from_reference", "known_mm"): lambda rng: 10.0,
    ("pixel_to_world", "mm_per_px"): lambda rng: 0.05,
    ("table_px_to_mm", "mm_per_px"): lambda rng: 0.05,
    ("surface_synth_psd", "n"): lambda rng: 64,
    ("surface_synth_psd", "dx"): lambda rng: 1.0,
    ("surface_synth_psd", "hurst"): lambda rng: 0.8,
    ("surface_synth_psd", "lambda_lo"): lambda rng: 4.0,
    ("surface_synth_psd", "lambda_hi"): lambda rng: 32.0,
    ("surface_synth_psd", "sq"): lambda rng: 1.0,
    ("surface_form_remove", "dx"): lambda rng: 1.0,
    ("surface_psd", "dx"): lambda rng: 1.0,
    ("surface_filter", "dx"): lambda rng: 1.0,
    ("surface_filter", "lambda_c"): lambda rng: 8.0,
    ("robust_gaussian_profile", "dx"): lambda rng: 1.0,
    ("robust_gaussian_profile", "lambda_c"): lambda rng: 8.0,
    ("robust_spline_profile", "dx"): lambda rng: 1.0,
    ("robust_spline_profile", "lambda_c"): lambda rng: 8.0,
    ("robust_gaussian_surface", "dx"): lambda rng: 1.0,
    ("robust_gaussian_surface", "lambda_c"): lambda rng: 8.0,
    # ★ここを入れないと surface_params は毎回 fail-closed で拒否され、
    #   カバレッジ 1 数字では「呼べた」に見えて実体は未実行になる。
    ("surface_params", "assume_filtered"): lambda rng: True,
    ("fourier_smooth", "keep"): lambda rng: int(rng.integers(3, 12)),
    ("observe_surface", "resolution"): lambda rng: (32, 32),
    ("observe_surface", "supersample"): lambda rng: 1,
    # raytrace.glass(nd, vd) は必須引数が 2 つで名前ヒントに無い(束縛できず永久
    # スキップ = 「発見ゼロ」に化ける)。BK7 近傍の実在硝材域で束縛する
    ("glass", "nd"): lambda rng: float(rng.uniform(1.45, 1.90)),
    ("glass", "vd"): lambda rng: float(rng.uniform(20.0, 95.0)),
    # raytrace.glass_catalog(name) / sellmeier(B1..C3): 実在硝材名 / N-BK7 近傍の定数で束縛
    ("glass_catalog", "name"): lambda rng: str(rng.choice(["N-BK7", "N-SF2", "N-SK16", "SILICA", "CAF2"])),
    ("sellmeier", "B1"): lambda rng: float(rng.uniform(0.9, 1.8)),
    ("sellmeier", "B2"): lambda rng: float(rng.uniform(0.1, 0.4)),
    ("sellmeier", "B3"): lambda rng: float(rng.uniform(0.9, 2.0)),
    ("sellmeier", "C1"): lambda rng: float(rng.uniform(0.005, 0.013)),
    ("sellmeier", "C2"): lambda rng: float(rng.uniform(0.02, 0.06)),
    ("sellmeier", "C3"): lambda rng: float(rng.uniform(90.0, 170.0)),
    # lensopt.optimize_lens は既定 30 反復 × 有限差分で 1 呼び数秒になりうる。
    # 連鎖では 2 反復・2 リングで実経路(残差→ヤコビアン→LM 更新→再検証)だけ通す
    ("optimize_lens", "iterations"): lambda rng: 2,
    ("optimize_lens", "rings"): lambda rng: 2,
    ("merit_function", "rings"): lambda rng: 2,
    # lensimage.defect_dataset は既定 n=8 / 256x256 を雑音つきで描くと 1 呼び
    # 数秒になり連鎖全体を遅らせる。1 枚・32x32 で実経路(欠陥描画 → レンズ
    # 越し描画 → マスク歪曲 → bbox)だけを通す
    ("defect_dataset", "n"): lambda rng: 1,
    ("defect_dataset", "size"): lambda rng: (32, 32),
    ("defect_dataset", "zones"): lambda rng: 1,
    # 既定 (5,5) はプールの 32x32 を割り切れず毎回 ValueError になり、この op が
    # 一度も実行されないまま「発見ゼロ」に見えていた。32 を割り切る (4,4) にする
    ("lf_from_mla", "angular"): lambda rng: (4, 4),
    # 描画系の size は (H, W)。名前ヒントの "size"(=8、近傍サイズ等のスカラ)を
    # そのまま渡すと生の TypeError になり、**op の契約の穴なのか入力が悪いのか**
    # 区別がつかなくなる。まず正しい形を渡してから判定する
    ("render_point_depth", "size"): lambda rng: (32, 32),
    ("synthesize_silhouette", "size"): lambda rng: (32, 32),
    # PARAM_HINTS["alpha"] は 1.0(= 恒等利得)なので、そのままだと
    # motion_magnify は毎回実行されるのに**一度も増幅しない**。狙いは
    # 増幅経路を通すことなので op 名で上書きする
    ("motion_magnify", "alpha"): lambda rng: 2.0,

    # --- 2026-09-03: 学術図の図注(annotate "paper" 族 / ops3d "annotate3d") -- #
    # プールの image2d は 32x32 なので、文字・板・矢印が**その中に収まる**寸法に
    # 寄せる(外に出れば fail-closed して CONTRACT になり、op の本体は走らない)。
    # 引き出し線・番号は points プールの 160 点だと「置き場が無い」で毎回
    # 拒否されるため、in は image2d だけにして点をここで 2-3 個束縛する。
    ("annotate_leader", "points"): lambda rng: [(6.0, 6.0), (22.0, 24.0)],
    ("annotate_leader", "font_size"): lambda rng: 7, ("annotate_leader", "gap"): lambda rng: 5.0,
    ("annotate_leader", "pad"): lambda rng: 2,
    ("annotate_leader_layout", "shape"): lambda rng: (32, 32),
    ("annotate_leader_layout", "points"): lambda rng: [(6.0, 6.0), (22.0, 24.0)],
    ("annotate_leader_layout", "font_size"): lambda rng: 7,
    ("annotate_leader_layout", "gap"): lambda rng: 5.0,
    ("annotate_leader_layout", "pad"): lambda rng: 2,
    ("annotate_markers", "points"): lambda rng: [(10.0, 10.0), (22.0, 20.0)],
    ("annotate_markers", "radius"): lambda rng: 6.0, ("annotate_markers", "font_size"): lambda rng: 7,
    ("annotate_legend", "labels"): lambda rng: ["A"], ("annotate_legend", "xy"): lambda rng: (1.0, 1.0),
    ("annotate_legend", "pad"): lambda rng: 2, ("annotate_legend", "radius"): lambda rng: 5.0,
    ("annotate_legend", "font_size"): lambda rng: 8,
    ("annotate_dimension", "p0"): lambda rng: (4.0, 31.0), ("annotate_dimension", "p1"): lambda rng: (27.0, 31.0),
    ("annotate_dimension", "offset"): lambda rng: -3.0, ("annotate_dimension", "font_size"): lambda rng: 7,
    ("annotate_dimension_layout", "p0"): lambda rng: (4.0, 31.0),
    ("annotate_dimension_layout", "p1"): lambda rng: (27.0, 31.0),
    ("annotate_angle", "a"): lambda rng: (4.0, 4.0), ("annotate_angle", "vertex"): lambda rng: (4.0, 26.0),
    ("annotate_angle", "b"): lambda rng: (26.0, 26.0), ("annotate_angle", "radius"): lambda rng: 8.0,
    ("annotate_angle", "font_size"): lambda rng: 7,
    ("annotate_angle_layout", "a"): lambda rng: (4.0, 4.0),
    ("annotate_angle_layout", "vertex"): lambda rng: (4.0, 26.0),
    ("annotate_angle_layout", "b"): lambda rng: (26.0, 26.0),
    ("annotate_scale_bar", "target_fraction"): lambda rng: 0.9, ("annotate_scale_bar", "margin"): lambda rng: 2,
    ("annotate_scale_bar", "font_size"): lambda rng: 5, ("annotate_scale_bar", "corner"): lambda rng: "lb",
    ("annotate_scale_bar_layout", "shape"): lambda rng: (32, 32),
    ("annotate_scale_bar_layout", "target_fraction"): lambda rng: 0.9,
    ("annotate_scale_bar_layout", "margin"): lambda rng: 2,
    ("annotate_orientation", "size"): lambda rng: 10.0, ("annotate_orientation", "margin"): lambda rng: 1,
    ("annotate_orientation", "font_size"): lambda rng: 6,
    ("annotate_inset", "src_rect"): lambda rng: (2, 2, 6, 6), ("annotate_inset", "margin"): lambda rng: 2,
    ("annotate_inset_layout", "shape"): lambda rng: (32, 32),
    ("annotate_inset_layout", "src_rect"): lambda rng: (2, 2, 6, 6),
    ("annotate_inset_layout", "margin"): lambda rng: 2,
    ("annotate_text_path", "path"): lambda rng: [(7.0, 25.0), (27.0, 7.0)],
    # 2026-12-24: 形の表(shapetable)の注記。32x32 の画像には文字の置き場が無いので余白を足す
    ("annotate_shapes", "margin"): lambda rng: 60, ("annotate_shapes", "font_size"): lambda rng: 9,
    ("annotate_shapes_layout", "margin"): lambda rng: 60,
    ("annotate_text_path", "font_size"): lambda rng: 5,
    ("annotate_text_path_layout", "path"): lambda rng: [(7.0, 25.0), (27.0, 7.0)],
    ("annotate_text_path_layout", "font_size"): lambda rng: 5,
    ("annotate_colorbar", "rect"): lambda rng: (3, 2, 20, 3),
    ("annotate_colorbar", "orientation"): lambda rng: "horizontal",
    ("annotate_colorbar", "font_size"): lambda rng: 6,
    ("annotate_panel_label", "font_size"): lambda rng: 8, ("annotate_panel_label", "margin"): lambda rng: 2,
    ("annotate_figure_grid", "font_size"): lambda rng: 8,
    ("annotate_figure_grid_layout", "shapes"): lambda rng: [(32, 32), (24, 32)],
    # annotate3d: points プールは [0,10]^3。(5,5,45) から (5,5,5) を見下ろす姿勢と
    # PARAM_HINTS の K(fx=32, cx=16)で、点は 32x32 の中央 ±4 px に射影される
    ("annotate3d_project", "pose"): lambda rng: __import__("render3d").look_at(
        (5.0, 5.0, 45.0), (5.0, 5.0, 5.0), (0.0, 1.0, 0.0)),
    ("annotate3d_arrow", "pose"): lambda rng: __import__("render3d").look_at(
        (5.0, 5.0, 45.0), (5.0, 5.0, 5.0), (0.0, 1.0, 0.0)),
    ("annotate3d_label", "pose"): lambda rng: __import__("render3d").look_at(
        (5.0, 5.0, 45.0), (5.0, 5.0, 5.0), (0.0, 1.0, 0.0)),
    ("annotate3d_label", "anchor"): lambda rng: (5.0, 5.0, 5.0),
    ("annotate3d_label", "offset"): lambda rng: (0.0, -4.0),
    ("annotate3d_label", "font_size"): lambda rng: 5, ("annotate3d_label", "pad"): lambda rng: 1,
    ("annotate3d_scale_bar", "pose"): lambda rng: __import__("render3d").look_at(
        (5.0, 5.0, 45.0), (5.0, 5.0, 5.0), (0.0, 1.0, 0.0)),
    ("annotate3d_scale_bar", "origin"): lambda rng: (2.0, 0.0, 5.0),
    ("annotate3d_scale_bar", "tick"): lambda rng: 0.0,
    ("annotate3d_scale_bar", "direction"): lambda rng: (1.0, 0.0, 0.0),
    ("annotate3d_scale_bar", "length"): lambda rng: 6.0,
    ("annotate3d_scale_bar", "font_size"): lambda rng: 5,
    ("annotate3d_axes", "pose"): lambda rng: __import__("render3d").look_at(
        (5.0, 5.0, 45.0), (5.0, 5.0, 5.0), (0.0, 1.0, 0.0)),
    ("annotate3d_axes", "origin"): lambda rng: (5.0, 5.0, 5.0),
    ("annotate3d_axes", "length"): lambda rng: 3.0, ("annotate3d_axes", "font_size"): lambda rng: 6,
    ("annotate3d_bbox", "pose"): lambda rng: __import__("render3d").look_at(
        (5.0, 5.0, 45.0), (5.0, 5.0, 5.0), (0.0, 1.0, 0.0)),
    ("annotate3d_measure", "pose"): lambda rng: __import__("render3d").look_at(
        (5.0, 5.0, 45.0), (5.0, 5.0, 5.0), (0.0, 1.0, 0.0)),
    ("annotate3d_measure", "font_size"): lambda rng: 5,
    ("annotate3d_measure", "p0"): lambda rng: (2.0, 0.0, 2.0),
    ("annotate3d_measure", "p1"): lambda rng: (8.0, 0.0, 2.0),
    ("annotate3d_measure", "tick"): lambda rng: 0.0,

    # --- 2026-09-02: 形が結びついていて名前ヒントでは足りないもの ----------- #
    # 名前ヒントは同名の引数を持つ**全 op**に効くので、寸法が入力と噛み合う
    # 必要があるものはここで op を名指しする。既存の名前ヒントと衝突する
    # ものが実際にあった: PARAM_HINTS["center"] は 0.5(窓関数の中心)なので、
    # 描画系の center(画素座標の 2 つ組)には使えない。
    ("arc", "center"): lambda rng: (16.0, 16.0),
    ("arc", "radius"): lambda rng: 8.0,
    ("arc", "start_deg"): lambda rng: 0.0, ("arc", "end_deg"): lambda rng: 120.0,
    ("ellipse", "center"): lambda rng: (16.0, 16.0),
    ("ellipse", "radii"): lambda rng: (8.0, 5.0),
    ("zoom_inset", "src_rect"): lambda rng: (4, 4, 10, 10),
    ("zoom_inset", "dst_xy"): lambda rng: (18, 18),
    # gfx2d。rgba プールは 24x32、sprites は 8x8 が 3 枚
    ("sprite_sheet_slice", "tile_height"): lambda rng: 8,
    ("sprite_sheet_slice", "tile_width"): lambda rng: 8,
    ("nine_slice", "left"): lambda rng: 6, ("nine_slice", "right"): lambda rng: 6,
    ("nine_slice", "top"): lambda rng: 6, ("nine_slice", "bottom"): lambda rng: 6,
    ("nine_slice", "out_height"): lambda rng: 48,
    ("nine_slice", "out_width"): lambda rng: 64,
    ("particle_render", "height"): lambda rng: 32,
    ("particle_render", "width"): lambda rng: 32,
    ("radial_light", "height"): lambda rng: 32, ("radial_light", "width"): lambda rng: 32,
    ("radial_light", "x"): lambda rng: 16.0, ("radial_light", "y"): lambda rng: 16.0,
    ("radial_light", "radius"): lambda rng: 8.0,
    ("viewport", "x"): lambda rng: 4, ("viewport", "y"): lambda rng: 4,
    ("viewport", "width"): lambda rng: 16, ("viewport", "height"): lambda rng: 12,
    # volcolor。rgbvolume プールは (8,16,16,3) なので index < 8
    ("vol_label_slice_rgb", "index"): lambda rng: 4,
    # 3-D。voxel / sdf プールは 16^3
    ("vol_uncrop", "offset"): lambda rng: (2, 2, 2),
    ("vol_uncrop", "shape"): lambda rng: (20, 20, 20),
    ("vol_tiled_map", "fn"): lambda rng: (lambda s: s * 0.5),
    ("vol_tiled_map", "tile"): lambda rng: 8, ("vol_tiled_map", "overlap"): lambda rng: 2,
    ("vol_watershed", "markers"): lambda rng: (lambda m: (
        m.__setitem__((4, 4, 4), 1), m.__setitem__((11, 11, 11), 2), m)[2])(
            np.zeros((16, 16, 16), dtype=np.int32)),
    ("vol_local_maxima", "min_distance"): lambda rng: 2,
    ("extract_surface_points", "weight"): lambda rng: np.ones((16, 16, 16)),
    # tsdf_fusion / occupancy(3-D)流の bounds(軸ごとの (min, max) の 3 つ組)
    ("extract_surface_points", "bounds"): lambda rng: ((0.0, 10.0), (0.0, 10.0), (0.0, 10.0)),
    ("grid_coords", "bounds"): lambda rng: ((0.0, 10.0), (0.0, 10.0), (0.0, 10.0)),
    ("grid_coords", "res"): lambda rng: 16,
    ("integrate", "bounds"): lambda rng: ((0.0, 10.0), (0.0, 10.0), (0.0, 10.0)),
    ("query_distance", "bounds"): lambda rng: ((0.0, 10.0), (0.0, 10.0), (0.0, 10.0)),
    ("fuse", "bounds"): lambda rng: ((0.0, 10.0), (0.0, 10.0), (0.0, 10.0)),
    ("geodesic_distances", "source"): lambda rng: 0,
    # m3c2_distance(a, b, cores, normals, radius, max_depth): core と法線が要る。
    # 生成器の points プール(単位球あたり)に合わせて半径を取る。
    # distance_segment_segment(p0, p1, q0, q1): 端点 4 つ。交差しない配置にして、
    # 距離がゼロに潰れない(= つまみが効いて見える)ようにする。
    # gcc_delay(a, b, rate, weight, band, interpolate): rate は 1.0(= 返りの単位が標本)に
    # して探針の値が読みやすいようにする。★既定の weight="phat" は band が必須(0.5.0、
    # 全白色化は帯域の限られた信号で外れる)。rate=1.0 なので band は cycles/標本で全帯域を明示。
    ("gcc_delay", "rate"): lambda rng: 1.0,
    ("gcc_delay", "band"): lambda rng: (0.0, 0.5),
    ("distance_segment_segment", "p0"): lambda rng: np.array([0.0, 0.0, 0.0]),
    ("distance_segment_segment", "p1"): lambda rng: np.array([1.0, 0.0, 0.0]),
    ("distance_segment_segment", "q0"): lambda rng: np.array([0.0, 2.0, 0.0]),
    ("distance_segment_segment", "q1"): lambda rng: np.array([1.0, 2.0, 1.0]),
    ("m3c2_distance", "cores"): lambda rng: np.zeros((4, 3)) + np.array([0.0, 0.0, 0.0]),
    ("m3c2_distance", "normals"): lambda rng: np.tile(np.array([0.0, 0.0, 1.0]), (4, 1)),
    ("m3c2_distance", "radius"): lambda rng: 0.5,
    ("m3c2_distance", "max_depth"): lambda rng: 2.0,
    ("m3c2_distance", "min_points"): lambda rng: 1,
    ("box_sdf", "center"): lambda rng: np.array([5.0, 5.0, 5.0]),
    # 2026-09-07 追加のプリミティブ。grid_coords の既定 bounds (0..10)^3 の中に
    # 収まる寸法にして、探針が「内側も外側も持つ」場を得られるようにする。
    ("plane_sdf", "point"): lambda rng: np.array([5.0, 5.0, 5.0]),
    # ★法線は**軸に平行にしない**。軸平行だと距離場が 1 軸にしか変化せず、
    # 図の生成器が作る「スライスを並べた GIF」が 1 コマに潰れる(2026-09-08 実測)。
    # 傾けた法線なら全スライスが変わる。長さは効かない(op が正規化する)ので、
    # 正規化していないベクトルを渡してその仕様も見せる。
    ("plane_sdf", "normal"): lambda rng: np.array([1.0, 2.0, 3.0]),
    ("cylinder_sdf", "center"): lambda rng: np.array([5.0, 5.0, 5.0]),
    ("cylinder_sdf", "axis"): lambda rng: np.array([0.0, 0.0, 1.0]),
    ("cylinder_sdf", "radius"): lambda rng: 2.0,
    ("cylinder_sdf", "height"): lambda rng: 6.0,
    ("torus_sdf", "center"): lambda rng: np.array([5.0, 5.0, 5.0]),
    ("torus_sdf", "axis"): lambda rng: np.array([0.0, 0.0, 1.0]),
    ("torus_sdf", "major_radius"): lambda rng: 3.0,
    ("torus_sdf", "minor_radius"): lambda rng: 1.0,
    ("capsule_sdf", "a"): lambda rng: np.array([3.0, 5.0, 5.0]),
    ("capsule_sdf", "b"): lambda rng: np.array([7.0, 5.0, 5.0]),
    ("capsule_sdf", "radius"): lambda rng: 1.5,
    ("box_sdf", "half_extents"): lambda rng: np.array([2.0, 2.0, 2.0]),
    # sphere_sdf(grid, center, R) の R は**半径のスカラ**。名前ヒントの "R" は
    # 回転行列 eye(3) なので、そのままだと op 側の番人
    #(「R must be a scalar radius」)に毎回弾かれていた。番人が正しく働いて
    # いたおかげで壊れた値が下流へ流れずに済んでいたが、この op は一度も
    # 仕事をしていなかった(進化側の tb_sphere_sdf は 40/40 で定数ゼロ)。
    ("sphere_sdf", "center"): lambda rng: np.array([5.0, 5.0, 5.0]),
    # ("sphere_sdf","R"): 3.0 はここにあったが下の 2.0 に上書きされて死んでいた

    ("render_lambertian", "albedo"): lambda rng: 0.7,
    ("render_lambertian", "light"): lambda rng: (lambda v: v / np.linalg.norm(v))(
        np.array([0.3, 0.3, 1.0])),
    # 超二次曲面 3 op。PARAM_HINTS["a"] は 1.0(スカラ)だが、ここでの a は
    # **3 軸の半径**、eps は 2 つの丸み指数。名前ヒントのままだと形が違う
    ("sample_surface", "a"): lambda rng: np.array([2.0, 1.5, 1.0]),
    ("sample_surface", "eps"): lambda rng: np.array([1.0, 1.0]),
    ("inside_outside", "a"): lambda rng: np.array([2.0, 1.5, 1.0]),
    ("inside_outside", "eps"): lambda rng: np.array([1.0, 1.0]),
    ("superquadric_residual", "a"): lambda rng: np.array([2.0, 1.5, 1.0]),
    ("superquadric_residual", "eps"): lambda rng: np.array([1.0, 1.0]),
    # bounds という 1 つの名前に 3 通りの形が要求されている(平坦 6-tuple /
    # ((min,max)x3) / (lo(3,), hi(3,)))。名前ヒントは平坦形のままにして、
    # 別形を要求する op だけ狙い撃つ ― さもないと毎回 ValueError で
    # **一度も実行されない**まま「発見ゼロ」に数えられる
    ("occupancy_grid", "bounds"): lambda rng: ((0.0, 10.0), (0.0, 10.0), (0.0, 10.0)),
    # sphere_sdf の R は**回転行列ではなく半径**。名前ヒントの np.eye(3) が
    # そのまま渡ると生の TypeError になる(名前の衝突であって op の罪ではない)
    ("sphere_sdf", "R"): lambda rng: 2.0,
    ("quat_color_filter", "mode"): lambda rng: "remove" if rng.random() < 0.5 else "keep",
    # PARAM_HINTS["alpha"] は 1.0(恒等利得)。motion_magnify と同じ理由で上書き
    ("riesz_motion_magnify", "alpha"): lambda rng: 2.0,
    # 既定 n_antennas=1 だとプールに 1 素子の立方体が入り、ビームフォーミング
    # 2 op が毎回「開口が無い」で弾かれて一度も実行されない
    ("fmcw_beat_simulate", "n_antennas"): lambda rng: 4,
    # 生成器の走査範囲と辻褄を合わせる(既定 2.8 でも動くが端切れが増える)
    ("csi_stack_simulate", "envelope_fwhm_um"): lambda rng: 2.8258,
    # flyvision の生成 op。どちらも全引数に既定があるので束縛は不要だが、既定の
    # 寸法(radius 15 = 721 個眼 / 1024x512 パノラマ = 4 MB)は連鎖では大きすぎて
    # 遅いので、小さく上書きする(検査は型と契約であって性能ではない)。
    # 消費側 6 op は shape の噛み合う入力が要るので chain_fuzz.OP_ARG_BUILDERS で組む。
    ("fly_hex_lattice", "radius"): lambda rng: 6,
    ("fly_sky_1f", "width"): lambda rng: 128, ("fly_sky_1f", "height"): lambda rng: 64,
    # 構造化光の三角測量。名前ヒントの "K"/"R"/"t" と綴りが違う(k_cam/k_proj/rot/
    # trans)ので、書かないと必須引数が組めず **一度も実行されない**まま
    # 「発見ゼロ」に化ける。基線は x 方向 60 mm 相当(実機の投影機オフセット)。
    ("triangulate_column", "k_cam"): lambda rng: np.array([[32.0, 0.0, 16.0],
                                                           [0.0, 32.0, 16.0],
                                                           [0.0, 0.0, 1.0]]),
    ("triangulate_column", "k_proj"): lambda rng: np.array([[32.0, 0.0, 16.0],
                                                            [0.0, 32.0, 16.0],
                                                            [0.0, 0.0, 1.0]]),
    ("triangulate_column", "rot"): lambda rng: np.eye(3),
    ("triangulate_column", "trans"): lambda rng: np.array([-6.0, 0.0, 0.0]),
    ("vol_richardson_lucy", "psf"): lambda rng: __import__("volrestore").vol_gaussian_psf(1.0),
    ("cx_wiener_deconvolve", "psf"): lambda rng: (lambda k: k / k.sum())(
        np.outer(*(np.exp(-np.linspace(-2, 2, 5) ** 2),) * 2)),
    # ★32x32 は chain_fuzz の cimage プール(32x32)に合わせた値。進化の橋
    #   (backends_typed)はこれを使わず、呼び出しのたびにスペクトルと同じ形の H を作る
    #   (backends_typed.CALL_TIME_ARGS。固定形だと他の大きさの画像で必ず拒否された、2026-10-07)。
    ("cx_apply_transfer_function", "H"): lambda rng: rng.random((32, 32)),
    # tier2 複素解析: w = 輪郭の内側にありそうな点(外・線上なら fail-closed
    # の CONTRACT が出るのが正しい)。Möbius の 4 係数は ad-bc≠0 の実例
    ("cplx_cauchy_value", "w"): lambda rng: 0.1 + 0.1j,
    ("cplx_mobius", "a"): lambda rng: 1.0,
    ("cplx_mobius", "b"): lambda rng: -1j,
    ("cplx_mobius", "c"): lambda rng: 1.0,
    ("cplx_mobius", "d"): lambda rng: 1j,
    # mesh を (V, F) に割る 8 op のうち、残る必須引数がこの 2 つ。名前
    # ("target_faces" / "source")は他の op と衝突しないが**汎用の意味も無い**
    # ので、名前ヒントに置かず op 名で狙い撃つ。8 は種の最小メッシュ(平面
    # パッチ 2 面)より大きいが、実測でこの op は目標超過を例外にせず現状を
    # 返す(nf=2 / target=8 で (4,3),(2,3) が返る)ので毎回 CONTRACT にはならない
    ("decimate_qem", "target_faces"): lambda rng: 8,
    # terrain(2026-09-03): 種メッシュ([0,10]^3 の凸包 / 直方体 / 平面パッチ)の寸法に合わせる
    ("mesh_displace_fbm", "amplitude"): lambda rng: float(rng.uniform(0.05, 0.3)),
    ("mesh_scatter_boulders", "density"): lambda rng: 0.05,     # 面積 ~10²〜10³ → 数個〜数十個
    ("mesh_scatter_boulders", "d_min"): lambda rng: 0.3,
    ("mesh_subdivide", "target_edge"): lambda rng: float(rng.uniform(1.5, 4.0)),
    ("mesh_displace_spectrum", "wavelengths"): lambda rng: (8.0, 4.0, 2.0),
    ("mesh_displace_spectrum", "amplitudes"): lambda rng: (0.3, 0.15, 0.08),
    ("displacement_band_weights", "wavelengths"): lambda rng: (8.0, 4.0, 2.0),
    ("render_regolith", "size"): lambda rng: 32,
    ("render_regolith", "ss"): lambda rng: 1,
    ("render_regolith", "ao_samples"): lambda rng: 8,
    ("render_regolith", "shadow_samples"): lambda rng: 1,
    ("shadow_raycast", "width"): lambda rng: 32,
    ("shadow_raycast", "height"): lambda rng: 32,
    # meshres: 目標辺長/間隔は種メッシュ(単位球級)の辺長域、面数は小さく
    ("mesh_split_long_edges", "max_edge"): lambda rng: float(rng.uniform(0.3, 1.0)),
    ("mesh_isotropic_remesh", "target_edge"): lambda rng: float(rng.uniform(0.3, 0.8)),
    ("mesh_isotropic_remesh", "iterations"): lambda rng: 2,
    ("mesh_sample_points", "spacing"): lambda rng: float(rng.uniform(0.2, 0.6)),
    ("mesh_decimate_preserving", "target_faces"): lambda rng: 8,
    ("mesh_select_lod", "distance"): lambda rng: float(rng.uniform(1.0, 50.0)),
    ("mesh_select_lod", "focal_px"): lambda rng: 500.0,
    ("pc_poisson_disk", "radius"): lambda rng: float(rng.uniform(0.05, 0.3)),
    ("pc_fill_sparse", "spacing"): lambda rng: float(rng.uniform(0.1, 0.4)),
    ("pc_density_equalize", "spacing"): lambda rng: float(rng.uniform(0.1, 0.4)),
    ("pc_lod_chain", "spacing"): lambda rng: float(rng.uniform(0.1, 0.4)),
    ("pc_lod_chain", "levels"): lambda rng: 2,
    # 測地距離の起点は頂点添字。種の最小メッシュでも 0 は必ず存在する
    ("geodesic_mesh", "source"): lambda rng: 0,
    # 格子干渉の線源(2026-10-18): 焦点の幅・線源の距離・格子間の距離・分析格子の周期(実験室の X 線管の程度)
    ("talbot_source_visibility", "source_width_um"): lambda rng: float(rng.uniform(20.0, 400.0)),
    ("talbot_source_visibility", "source_distance_mm"): lambda rng: float(rng.uniform(800.0, 1600.0)),
    ("talbot_source_visibility", "distance_mm"): lambda rng: float(rng.uniform(20.0, 60.0)),
    ("talbot_source_visibility", "analyzer_period_um"): lambda rng: float(rng.uniform(1.5, 5.0)),
}


def _registry_adapters():
    import ops1d
    import ops3d
    import opsmath
    d = dict(ops3d.RESULT_ADAPTERS)
    d.update(ops1d.RESULT_ADAPTERS)
    d.update(opsmath.RESULT_ADAPTERS)
    import opsoptics
    d.update(opsoptics.RESULT_ADAPTERS)
    import opslightfield
    d.update(opslightfield.RESULT_ADAPTERS)
    import opsphoton
    d.update(opsphoton.RESULT_ADAPTERS)     # 現状は空(全 op が宣言型を素で返す)
    import opsspecular
    d.update(opsspecular.RESULT_ADAPTERS)
    import opsmotionmag
    d.update(opsmotionmag.RESULT_ADAPTERS)  # 意図的に空(下の理由を参照)
    import opsquat
    d.update(opsquat.RESULT_ADAPTERS)       # 空: 19 op とも宣言型を素で返す
    import opsrangedoppler
    d.update(opsrangedoppler.RESULT_ADAPTERS)   # 空(意図的)
    import opsacoustics
    d.update(opsacoustics.RESULT_ADAPTERS)      # 空(意図的)
    import opsinterferometry
    d.update(opsinterferometry.RESULT_ADAPTERS)  # 空(意図的)
    import opscadmap
    d.update(opscadmap.RESULT_ADAPTERS)          # 空(意図的): 素の返りが宣言型
    for _mod in ("opstomography", "opsvolcolor", "opsreprconv", "opsannotate",
                 "opsgfx2d", "opsimgmetrics", "opscolortransport",
                 "opsimgforensics", "opsastrostack", "opsdem", "opspiv",
                 "opsprofile", "opsshapestat", "opsshape2d", "opsroughness",
                 "opsmeasure1d", "opsblob", "opsflyvision", "opsspc", "opspharma",
                 "opsgraph", "opstext", "opsvx", "opsdrive", "opsresidue", "opsmultivar", "opssimcal", "opsconverge", "opscodematch", "opsaoi", "opsmatchreg", "opscalib", "opsacceptance", "opssymbol", "opsmv", "opsgenerative",
                 "opssegmentation"):
        try:
            d.update(getattr(__import__(_mod), "RESULT_ADAPTERS", {}))
        except Exception as _e:                       # 台帳が無い環境でも動く
            print(f"  ({_mod} adapters unavailable: {_e})")
    d["vol_rle_components"] = lambda r: r[0] if r else None
    d["label_components"] = lambda r: r[0] if isinstance(r, tuple) else r
    return d


ADAPTERS = _registry_adapters()


def catalog():
    """(name, module, in_types, out_type, fn) を ops3d + ops1d から集める。"""
    import ops1d
    import ops3d
    ops = []
    for n, m in ops3d.OPS3D.items():
        if m["func"] is not None:
            ops.append((n, "3d", list(m["in"]), m["out"], m["func"]))
    import opsfit
    for n, m in opsfit.OPSFIT.items():
        ops.append((n, "fit", list(m["in"]), m["out"], m["func"]))
    for n, m in ops1d.OPS1D.items():
        if m["func"] is not None and m["category"] != "io":   # ファイル I/O は除外
            ops.append((n, "1d", list(m["in"]), m["out"], m["func"]))
    # complexops = HALCON の complex 画像形式(2-D)。image2d <-> cimage の橋
    import complexops as cx
    for name, ins, out in [
        ("cx_fft", ["image2d"], "cimage"),
        ("cx_ifft", ["cimage"], "image2d"),
        ("cx_magnitude", ["cimage"], "image2d"),
        ("cx_phase", ["cimage"], "image2d"),
        ("cx_real", ["cimage"], "image2d"),
        ("cx_imag", ["cimage"], "image2d"),
        ("cx_log_magnitude", ["cimage"], "image2d"),
        ("cx_from_mag_phase", ["image2d", "image2d"], "cimage"),
        ("phase_unwrap", ["image2d"], "image2d"),
        ("cx_apply_transfer_function", ["cimage"], "cimage"),
        ("cx_bandpass", ["image2d"], "image2d"),
        ("cx_wiener_deconvolve", ["image2d"], "image2d"),
    ]:
        ops.append((name, "2d", ins, out, getattr(cx, name)))
    # 数学ファミリ(opsmath 台帳)。adapter 層を持たない=素の返りが宣言型で
    # あることを TYPEMISS 検査がそのまま機械検証する
    import opsmath
    for n, m in opsmath.OPSMATH.items():
        if m["func"] is not None:
            ops.append((n, "math", list(m["in"]), m["out"], m["func"]))
    # 光学ファミリ(opsoptics 台帳)。opsmath と同じく adapter 層を持たない=
    # 素の返りが宣言型であることを TYPEMISS 検査がそのまま機械検証する
    import opsoptics
    for n, m in opsoptics.OPSOPTICS.items():
        if m["func"] is not None:
            ops.append((n, "optics", list(m["in"]), m["out"], m["func"]))
    # ライトフィールドファミリ(opslightfield 台帳)。4-D (V,U,H,W) の新語彙
    # `lightfield` を持ち込む唯一の族で、`images` へ潰すと「どの視点か」が
    # 消えて refocus も EPI も定義できなくなるため型を分けている
    import opslightfield
    for n, m in opslightfield.OPSLIGHTFIELD.items():
        if m["func"] is not None:
            ops.append((n, "lightfield", list(m["in"]), m["out"], m["func"]))
    # 光子計数・時間分解(opsphoton 台帳)。新語彙 `histcube` は (H,W,T) で
    # **時間軸が最後**。voxel と ndim==3 の構造は同じだが軸の意味が違い、
    # (D,H,W) を渡すと例外ではなく「もっともらしく間違った深度」が出るため
    # 型を分ける(pointmap / normalmap を分けたのと同じ判断)
    import opsphoton
    for n, m in opsphoton.OPSPHOTON.items():
        if m["func"] is not None:
            ops.append((n, "photon", list(m["in"]), m["out"], m["func"]))
    # 鏡面反射の分離 / 反射モデル(opsspecular 台帳)。新語彙 `rgbimage` は
    # (H,W,3) で pointmap / normalmap と**構造は同じだが意味が違う**。実測で
    # normalmap を分離 op に渡すと例外なく「分離結果」が返ることを確認済み
    import opsspecular
    for n, m in opsspecular.OPSSPECULAR.items():
        if m["func"] is not None:
            ops.append((n, "specular", list(m["in"]), m["out"], m["func"]))
    # 位相ベースのモーション増幅(opsmotionmag 台帳)。新語彙 `video` は (T,H,W)。
    # voxel と ndim は同じだが**先頭が時間軸**で、voxel を渡しても例外も NaN も
    # 出ないまま z を時間として読む(実測確認済み)= histcube を voxel から
    # 分けたのと同じ判断
    import opsmotionmag
    for n, m in opsmotionmag.OPSMOTIONMAG.items():
        if m["func"] is not None:
            ops.append((n, "motionmag", list(m["in"]), m["out"], m["func"]))
    # 四元数画像(opsquat 台帳)。新語彙 `qimage` は (H,W,4)。色の四元数と
    # モノジェニック信号という**意味の違う 2 種類が同じ形**なので、生成器は
    # 必ず両方を出す(片方だけだと相手側の op が永久に fail-closed になる)
    import opsquat
    for n, m in opsquat.OPSQUAT.items():
        if m["func"] is not None:
            ops.append((n, "quat", list(m["in"]), m["out"], m["func"]))
    # FMCW レンジ-ドップラー(opsrangedoppler 台帳)。新語彙 `beatcube` は
    # (アンテナ, チャープ, サンプル) の**複素** 3-D。histcube (非負の光子カウント)
    # と形は一致するが dtype だけが違い、**キャスト 1 回で相互に通ってしまう**
    # (実測: np.abs(beatcube) を dtof_cube_depth に渡すと例外なく深度が返り、
    # histcube.astype(complex) を range_doppler_map に渡すとマップが返る)ので
    # 宣言型のレベルで分ける
    import opsrangedoppler
    for n, m in opsrangedoppler.OPSRANGEDOPPLER.items():
        if m["func"] is not None:
            ops.append((n, "rangedoppler", list(m["in"]), m["out"], m["func"]))
    # 音響・振動診断(opsacoustics 台帳)。**新しい型語彙を作らない**判断:
    # 任意の実 1-D 配列は本当に妥当な音響信号なので、専用型を宣言しても嘘に
    # ならない代わりに守るものが無い(counts と違って破る制約が無い)。危険は
    # 配列でなく **rate スカラ**の側にある — 同じ録音を 25600 でなく 48000 Hz
    # として読むと欠陥周波数が 107 Hz でなく 200.625 Hz と報告され、例外は
    # 出ない。よって防御はスカラ検証に置き、既存 dsp / funct1d との接続を保つ
    import opsacoustics
    for n, m in opsacoustics.OPSACOUSTICS.items():
        if m["func"] is not None:
            ops.append((n, "acoustics", list(m["in"]), m["out"], m["func"]))
    # コヒーレンス走査干渉(opsinterferometry 台帳)。型語彙 2 つ:
    # `zscan` = (Z,H,W) の走査スタック(**走査軸が先頭**)、`sweep` = 1-D の
    # 非負掃引。zscan を分けたのは実測で**片側だけが黙って通る**から —
    # zscan を video / histcube へ渡すと 4 op すべてが例外も NaN も出さずに
    # 「増幅結果」「深度」を返すが、逆向きは fail-closed する。実行時検査に
    # 頼れないので宣言型で分ける
    import opsinterferometry
    for n, m in opsinterferometry.OPSINTERFEROMETRY.items():
        if m["func"] is not None:
            ops.append((n, "interferometry", list(m["in"]), m["out"], m["func"]))
    # ハエ視葉の視覚処理経路(opsflyvision 台帳)。**新しい型語彙を 1 つも作らない**
    # 判断: 8 op の入出力は既存の table(六角格子・DSI の dict)/ image2d(空パノラマ・
    # ピンホール画像)/ signal(個眼の 1-D)/ matrix((k,n) 応答行列)/ measurement に
    # そのまま収まる。格子を食う 2 op は dict の鍵を実行時に検証するので、csi_design や
    # fly_dsi の table を「格子」と取り違えても黙って通らず fail-closed する。個眼×画素の
    # 重み行列は lru_cache で内部にだけ持ち、型プールへは出さない(出すと下流の 2-D op が
    # 画像と取り違える = zscan を video に渡すと通るのと同じ事故)
    import opsflyvision
    for n, m in opsflyvision.OPSFLYVISION.items():
        if m["func"] is not None:
            ops.append((n, "flyvision", list(m["in"]), m["out"], m["func"]))
    # 統計的工程管理(opsspc 台帳)。**新しい型語彙を 1 つも作らない**判断: 4 op の
    # 入出力は既存の matrix((m,n) 部分群 /(m,p) 観測)/ signal(1-D 計測列)/ table
    # (管理限界・統計量・逸脱添字の dict)にそのまま収まる。マシンビジョンが出す計測
    # (measure1d / shapestat / imgmetrics / blob)に「工程が管理下か・能力があるか」の
    # 判定を足す族で、計測そのものは再実装しない
    import opsspc
    for n, m in opsspc.OPSSPC.items():
        if m["func"] is not None:
            ops.append((n, "spc", list(m["in"]), m["out"], m["func"]))
    # バイアル回転停止の合成・追跡(opsp harma)。画像列は既存の ``video``
    # (T,H,W) をそのまま使い、真値と軌跡表は table で返す。新しい型語彙を
    # 増やさず、既存の時系列処理と接続する。
    import opspharma
    for n, m in opspharma.OPSPHARMA.items():
        if m["func"] is not None:
            ops.append((n, "pharma", list(m["in"]), m["out"], m["func"]))
    # 配線行列の不変量(opsgraph 台帳)。**新しい型語彙を 1 つも作らない**判断:
    # 4 op はすべて matrix(正方の隣接行列)→ table(整数の恒等式・ヌルとの比・
    # 次数の配列の dict)。コネクトーム / 血管網 / 配管図を同じ物差しで測る族で、
    # 真値は整数の恒等式と第 2 実装と対称操作(2026-09-27)。
    import opsgraph
    for n, m in opsgraph.OPSGRAPH.items():
        if m["func"] is not None:
            ops.append((n, "graph", list(m["in"]), m["out"], m["func"]))
    # 文字領域(opstext 台帳)。**新しい型語彙を 1 つも作らない**判断: swt_map は
    # image2d → table(幅の配列と個数)、text_candidates は matrix(幅の配列)→ table、
    # text_lines は table → table。認識器は載せない(学習済みモデルは out_of_scope)。
    # 真値は矩形ストロークの幅が厳密に整数になること(2026-09-27)。
    import opstext
    for n, m in opstext.OPSTEXT.items():
        if m["func"] is not None:
            ops.append((n, "text", list(m["in"]), m["out"], m["func"]))
    # 中国剰余定理(opsresidue 台帳)。**新しい型語彙を 1 つも作らない**判断: 整数の剰余と法は
    # signal、多数の標本の剰余は matrix(帯域の軸が先頭)、画像 op は image2d 2 枚、返りは全部
    # table(値・余裕・帯域ごとの残差・犯人の帯域)。真値は定理(任意精度の整数 CRT)と
    # 解析的に作った絵(2026-10-06)。
    import opsresidue
    for n, m in opsresidue.OPSRESIDUE.items():
        if m["func"] is not None:
            ops.append((n, "residue", list(m["in"]), m["out"], m["func"]))
    # OpenVX 1.3.1 の素の口(opsvx 台帳)。**新しい型語彙を 1 つも作らない**判断: U8 / S16 は image2d の dtype として
    # 呼び出し時に検査して止める(黙って丸めない)。真値は規範文 [REQ-NNNN] を画素ごとに写した第 2 実装(2026-10-01)。
    import opsvx
    for n, m in opsvx.OPSVX.items():
        if m["func"] is not None:
            ops.append((n, "vx", list(m["in"]), m["out"], m["func"]))
    # 自動運転の教習所ワールド(opsdrive 台帳)。**新しい型語彙を 1 つも作らない**判断:
    # コース・世界・LiDAR の一掃・カメラの像は dict(table)のまま運ぶ(面のラベルと色を
    # 落とすと真値が消える)。占有格子は image2d、姿勢と内部パラメータは matrix、
    # メッシュは (V, F)。真値は規格の寸法(道路交通法施行規則 別表第三)の閉形式の面積・
    # 平面と箱へのレイの閉形式・2 センサ 1 世界の恒等式(2026-09-29)。
    import opsdrive
    for n, m in opsdrive.OPSDRIVE.items():
        if m["func"] is not None:
            ops.append((n, "drive", list(m["in"]), m["out"], m["func"]))
    # 実験計画・多変量解析・感度解析(opsmultivar 台帳、2026-10-15)。新語は 1 つ: ``design``
    # (符号化 −1..1 と自然単位の行列・因子名・単位・範囲・尺度・交絡表を 1 つに持つ dict)。
    # matrix と分けるのは、符号化と自然単位の行列は形も dtype も同じで、取り違えた二次の当てはめが
    # 例外なしに別の中心の曲面を返すから(混ぜると黙って間違う → 型を分ける)。
    import opsmultivar
    for n, m in opsmultivar.OPSMULTIVAR.items():
        if m["func"] is not None:
            ops.append((n, "multivar", list(m["in"]), m["out"], m["func"]))
    # sim-to-real 較正(opssimcal 台帳、2026-10-15)。新語は 2 つ: ``simmodel``(連鎖・つまみ・雑音モデル・
    # 観測を持つ走らせられる模型)と ``calresult``(データが支える推定だけと、決まらないつまみの理由)。
    # table と分けるのは、calresult は拒否したつまみの「最適化の終点」(推定ではない数)を持つので、
    # table として読む op が黙ってその数を出してしまうから(混ぜると黙って間違う → 型を分ける)。
    import opssimcal
    for n, m in opssimcal.OPSSIMCAL.items():
        if m["func"] is not None:
            ops.append((n, "simcal", list(m["in"]), m["out"], m["func"]))
    # 収束型の演算(opsconverge 台帳、2026-10-15)。**新語なし**: 全 op が table を返し、収束しなかった
    # 記録は値の鍵(x / mean / image)を None にして最後の反復を last_iterate に置く(既定は拒否)ので、
    # table として素直に読んでも収束していない数を出せない —— 型を分ける理由(混ぜると黙って間違う)が無い。
    import opsconverge
    for n, m in opsconverge.OPSCONVERGE.items():
        if m["func"] is not None:
            ops.append((n, "converge", list(m["in"]), m["out"], m["func"]))
    # 符号系の頑健照合(opscodematch 台帳、2026-10-18)。**新語なし**: 符号の画像は image2d、照合と
    # RRF は table(位置・点数・余裕・採点した位置のマスク)。平坦なテンプレート・平坦な背景は値を返さずに
    # ValueError。真値は単調変換での不変性(定理)・rot90 の同変性・増分符号の確率モデルの閉形式・
    # 総当たりの第 2 実装・既存の NCC(マスクが全部立つとき SCC = NCC)。
    import opscodematch
    for n, m in opscodematch.OPSCODEMATCH.items():
        if m["func"] is not None:
            ops.append((n, "codematch", list(m["in"]), m["out"], m["func"]))
    # AOI の前段 3 op(opsaoi 台帳、実装 2026-09-15 / 台帳 2026-10-23)。**新語なし**:
    # 入出力は既存の image2d と table。register_image が table を返すのは意図的 ——
    # 並進だけを返すと「その答えが当てになるか」(peak_ratio / residual / consistent)が
    # 捨てられ、台帳の adapter はタプルの 2 番目以降を落とすので info へ届かなくなる
    # (piv_cross_correlate で実際に起きた事故)。dict 1 つなら量が揃って出る。
    import opsaoi
    for n, m in opsaoi.OPSAOI.items():
        if m["func"] is not None:
            ops.append((n, "aoi", list(m["in"]), m["out"], m["func"]))
    # 照合と位置合わせ(opsmatchreg 台帳、2026-11-03)。**新語なし**: 特徴・照合・推定・位置合わせ・
    # 精度は kind の印つきの table(違う kind は ValueError)、変形場は PIV 族の flow2d ((2,H,W) の (dy, dx))。
    # 真値は合成に使った既知の変換・既知の場(推定側はそれを知らない)と、既存 op(match_descriptors の
    # 組の一致、OpenCV の SIFT / findTransformECC と同じ対での誤差の比較)。
    import opsmatchreg
    for n, m in opsmatchreg.OPSMATCHREG.items():
        if m["func"] is not None:
            ops.append((n, "matchreg", list(m["in"]), m["out"], m["func"]))
    # カメラ校正(opscalib 台帳、実装 2026-08 / 台帳 2026-10-23)。**新語なし**: cam_par の
    # {fx, fy, cx, cy} は table に収まり、族の外に消費者がいない(camera.py の K は 3x3 matrix)。
    # 1 族の中で閉じる型に新語を与えても連鎖は 1 本も増えない。
    import opscalib
    for n, m in opscalib.OPSCALIB.items():
        if m["func"] is not None:
            ops.append((n, "calib", list(m["in"]), m["out"], m["func"]))
    # 光学式 3D センサの(仮想)受入試験(opsacceptance 台帳、2026-11-03)。**新語なし**: 試験体の点群は
    # points、配置・センサ・結果・MPE は table。族の外に消費者がいないので語を足しても連鎖は増えない。
    import opsacceptance
    for n, m in opsacceptance.OPSACCEPTANCE.items():
        if m["func"] is not None:
            ops.append((n, "acceptance", list(m["in"]), m["out"], m["func"]))
    # 記号の読み取り(opssymbol 台帳、2026-11-03): 1-D / 2-D コードの生成と復号、撮像の
    # シミュレーション、印字品質の等級、読み取りの POD、OCR。**新語なし**: シンボルの表も
    # 結果も table、撮った画像は image2d、走査線は signal、モジュール格子は matrix。
    import opssymbol
    for n, m in opssymbol.OPSSYMBOL.items():
        if m["func"] is not None:
            ops.append((n, "symbol", list(m["in"]), m["out"], m["func"]))
    # 工業用ビジョンの定番の演算(opsmv 台帳、2026-11-02)。**新語なし**: 背景モデルと分類器は
    # table(鍵つき dict)で、族の外に消費者がいない。領域は bool の mask で返す。
    import opsmv
    for n, m in opsmv.OPSMV.items():
        if m["func"] is not None:
            ops.append((n, "mv", list(m["in"]), m["out"], m["func"]))
    # 絵を作る側(opsgenerative 台帳)。**新しい型語彙を 1 つも作らない**判断:
    # 30 op の返りは既存の rgb((H,W,3))/ rgbvideo((T,H,W,3))/ table に収まる。
    # 「錯視画像」という型を作らないのが要点で、作った絵に既存の 2,147 op が
    # そのまま掛かること自体がこの族の値打ち(真値つきの試験入力になる)。
    import opsgenerative
    for n, m in opsgenerative.OPSGENERATIVE.items():
        if m["func"] is not None:
            ops.append((n, "generative", list(m["in"]), m["out"], m["func"]))
    # 欠陥 → CAD 面の逆写像(opscadmap 台帳)。**新しい型語彙を 1 つも作らない**
    # 判断: 4 op の入出力は既存の mesh / keypoints / points / labels / table /
    # indices にそのまま収まる。代わりにこの族が持ち込んだのは
    # **`mesh` 型の述語と種**で、2026-09-02 まで mesh は TYPE_CHECKS に述語が
    # 無く(宣言 out=mesh の op が何を返しても TYPEMISS にならない穴)、
    # make_generators にも種が無かった(実測。dead な _mesh ヘルパだけがあった)。
    # mesh を 1 引数で受ける形にしてあるので、`mesh_to_voxel(vertices, faces)`
    # のように (V,F) を 2 位置引数へ割る既存 op が「2 つ目が束縛できず永久に
    # スキップ」になる罠は踏まない。
    import opscadmap
    for n, m in opscadmap.OPSCADMAP.items():
        if m["func"] is not None:
            ops.append((n, "cadmap", list(m["in"]), m["out"], m["func"]))

    # --- 2026-09-02 に登録した 9 台帳 ---------------------------------------
    # ここに載っていなかったあいだ、これらの **192 op はファザーが一度も
    # 実行していなかった**。「発見ゼロ」が頑健さの証拠ではなく、単に走って
    # いなかっただけ、という状態(この repo が何度も踏んできた形)。
    # 台帳が種や述語を提案しているもの(opsreprconv / opsimgforensics)は
    # 下の TYPE_CHECKS / make_generators へ合流させる。
    for _mod, _tbl, _dim in (
        ("opstomography", "OPSTOMOGRAPHY", "tomography"),
        ("opsvolcolor", "OPSVOLCOLOR", "volcolor"),
        ("opsreprconv", "OPSREPRCONV", "reprconv"),
        ("opsannotate", "OPSANNOTATE", "annotate"),
        ("opsgfx2d", "OPSGFX2D", "gfx2d"),
        ("opsimgmetrics", "OPSIMGMETRICS", "imgmetrics"),
        ("opscolortransport", "OPSCOLORTRANSPORT", "colortransport"),
        ("opsimgforensics", "OPSIMGFORENSICS", "imgforensics"),
        ("opsastrostack", "OPSASTROSTACK", "astrostack"),
        # 2026-09-03: ストリーミング動画処理。入力は既存の `video` 種
        # (_motion_clip = (32,32,32) の並進格子)をそのまま使う
        ("opsvideostream", "OPSVIDEOSTREAM", "videostream"),
        # 2026-09-06: 断面形状の計測。入力は既存の `pairs`。族の入口
        # (profile_synth_naca4)が閉形式の翼型をプールへ入れるので、
        # 関数データしか無いプールでも実際に走る。
        ("opsprofile", "OPSPROFILE", "profile"),
        # 2026-12-27: カメラと画像の往復。型 camera の作り手は camera_model だけなので、種も置く(chain_fuzz)。
        ("opscamview", "OPSCAMVIEW", "camview"),
        # 2026-12-27: 平面の上の行き来(点群・多角形・領域)。新しい型は無い。
        ("opsplaneconv", "OPSPLANECONV", "planeconv"),
        # 2026-12-27: 平らな形と立体の行き来(押し出し・回転・断面・影・基本の形)。新しい型は無い。
        ("opssolidconv", "OPSSOLIDCONV", "solidconv"),
        # 2026-12-27: 名前のある座標の間の姿勢。新しい型は無い。
        ("opsposetree", "OPSPOSETREE", "posetree"),
        # 2026-09-06: 形態統計。左右非対称性の PoC が「群で比べる層が無い」と
        # 出したので新設。族の入口 shape_synth_family が (K,N,3) をプールへ
        # 入れるので、shapeset / shapemodel のプールが空にならない。
        ("opsshapestat", "OPSSHAPESTAT", "shapestat"),
        # 2026-09-06: 2-D 形状記述(EFD)とランドマークワープ。**実装もテストも
        # あったのに facade / ledger / op のどこにも出ていなかった**ので台帳へ。
        # 新語 efdmodel の生産者は elliptic_fourier 1 本なので、これを外すと
        # 消費者 4 本のプールが空になり永久に未実行になる。
        ("opsshape2d", "OPSSHAPE2D", "shape2d"),
        # 2026-09-06: 表面粗さ。生成 op surface_synth_psd は**入力を取らない**ので
        # OP_PARAM_HINTS だけが頼り(6 引数すべてに既定が無い)。加えて
        # surface_params は既定で「帯域未処理の配列」を fail-closed で拒否するため、
        # ヒントに assume_filtered=True を入れないと「呼べたが毎回拒否」になる。
        ("opsroughness", "OPSROUGHNESS", "roughness"),
        # 2026-09-06: サブピクセル計測。生成 op(gen_measure_* / create_*)は
        # 入力を取らないので OP_PARAM_HINTS だけが頼り。
        ("opsmeasure1d", "OPSMEASURE1D", "measure1d"),
        # 2026-09-06: PIV。**画像対から密な変位を出す op がこの repo に 1 つも
        # 無かった**(scene_flow_lk は 3-D 体積用、estimate_flow は点群用)。
        # 新語 `flow2d` を 1 つだけ足す —— flow_dense の述語は
        # (3, D, H, W) 限定で、2 成分の平面フローは該当しない。
        ("opspiv", "OPSPIV", "piv"),
        # 2026-09-06: DEM 解析。入力は既存の `depth` 種((32,32) の高さ格子)。
        # 必須の `cell_size` / `azimuth_deg` / `observer_rc` は下の
        # PARAM_HINTS / OP_PARAM_HINTS で束縛する —— 束縛できないと
        # 「引数が組めない」で全 op が静かにスキップされる。
        ("opsdem", "OPSDEM", "dem"),
        # 2026-09-06: 2-D の連結成分解析。**閾値処理のあとの定番の連鎖**
        # (物体に切る → 物体ごとに測る → 条件で選ぶ)が 3 層のどこにも
        # 無かった(label_components / region_props は 3-D 専用で 2-D を
        # 例外で拒否、circularity などは進化 op で画像 1 枚 → スカラ 1 個)。
        # 新語 `labels2d` を 1 つだけ足す —— mask の述語には当たるが、
        # mask を blob_features に渡すと 2 個の細胞が 1 物体として測られ
        # 「2 つの中心のあいだ」に重心が出る = 静かに嘘をつく側。
        ("opsblob", "OPSBLOB", "blob"),
        # 2026-09-20: 結合グラフ(connectome)解析。新語 conn_graph(n×n の重みつき
        # 有向隣接行列)と synapse_table((m, 3) の pre/post/count)。どちらも既存の
        # matrix / points の述語に当たるが、一般行列を媒介中心性に、点群の座標を
        # id に読ませても例外が出ず「もっともらしいグラフ統計」が返る側。
        ("opsconngraph", "OPSCONNGRAPH", "conngraph"),
        # 2026-09-21: EM 校正のセカンドオピニオン。新語は作らない(labels2d / image2d / table / signal)。
        ("opsemproof", "OPSEMPROOF", "emproof"),
        # 2026-09-21: 動画の空間×時間の立方体。新語なし(video / voxel / rgb / rgbvideo / image2d / indices)。
        ("opsvideocube", "OPSVIDEOCUBE", "videocube"),
        # 2026-09-21: 生きている組織の 3D+t。新語 volseq(体積の時系列 (T, Z, Y, X))。
        ("opslive4d", "OPSLIVE4D", "live4d"),
        # 2026-09-21: 3D プリンタ。新語なし(table / mesh / text / image2d / voxel / measurement)。
        ("opsprintpath", "OPSPRINTPATH", "printpath"),
        # 2026-09-21: 固定カメラの向き(太陽・スカイライン)。新語なし(signal / depth / image2d / keypoints / table)。
        ("opsgeocam", "OPSGEOCAM", "geocam"),
        # 2026-09-24: LLM に至る系譜の芯。新語 tokens((T,d)の列。matrix に載せると
        # 転置が黙って通り「長さ d の列を幅 T で」計算する)と attnmap((T,S)の注意行列。
        # image2d に載せると平滑化やしきい値がかかり行和 1 が静かに壊れる)。
        ("opsllmcore", "OPSLLMCORE", "llmcore"),
        # 2026-10-02: HALCON Segmentation 章の 9 op。新語なし。単入力は learn_ndim_norm
        # (matrix → table)と regiongrowing_n(images → labels2d)だけで、どちらも
        # TYPE_TO_SORT に無い型を持つので tb_* の橋は架からない(2-D の件数は不変)。
        # 2026-10-02 追補: 同台帳に第 1 陣 score(segeval 8、labels2d×2 → table)と
        # world(segworld 8。world_* はノブ → table、lens_area → scalar、
        # voronoi_cells は points → table)を追加。多入力か、単入力でも out=table
        # (TYPE_TO_SORT に無い)なので橋はやはり架からず 2-D の件数は不変。
        # 2026-10-02 追補 2: 第 2 陣 contour(segcontour 10)。単入力は gvf_field /
        # edge_stop_g(image2d → table)と level_set_reinit / curvature_flow
        # (mask → table)で、どれも out=table なので橋は架からず 2-D の件数は不変。
        # 2026-10-02 追補 3: 第 3 陣 graph(seggraph 12)/ threshold(seggraph 4)。単入力の 15 本は
        # どれも image2d → table、superpixel_quality は labels2d × 2 → table。out=table なので
        # 橋は架からず 2-D の件数は不変。
        ("opssegmentation", "OPSSEGMENTATION", "segmentation"),
    ):
        _m = __import__(_mod)
        for n, m in getattr(_m, _tbl).items():
            if m["func"] is not None:
                ops.append((n, _dim, list(m["in"]), m["out"], m["func"]))
    return ops
