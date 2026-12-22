# 作れない光学処方を理由つきで断る仕組み — 探針の結果と設計案(2026-12-22)

> English summary: a probe (`tools/probe_optics_refusal.py`) fed 36 input families (8 valid controls, 25
> unbuildable, 3 ambiguous) to 11 optics ops plus the vision-layout pair. On the unbuildable families, 65 of 281
> answers were a refusal that names the reason, 104 returned a value or a drawing silently, 89 refused with a
> message that does not say why, and 23 crashed with a non-`ValueError` Traceback. The builder `lens_system` does
> not check edge thickness, air-gap clearance, field angle or the image-plane position, and no downstream op
> re-validates the table it receives, so a hand-written JSON table (the LLM path) bypasses every check. This note
> proposes one shared checker, `check_prescription(system) -> list[Finding]`, a refusal message shape
> (what / which surfaces / how to make it buildable), the entry points that call it, the over-refusal tests
> (including what worked in 1.3.0), and the fail-closed MCP reply. **No op code is changed by this note.**

目的: 手元で動かす LLM は光学系の配置や光線の振る舞いを取り違えやすい。そうした LLM が組んだ処方から
デタラメな図や数を作らないよう、「作れない処方を理由つきで断る仕組み」を調べて設計する。
op のコードはこの文書では直さない(設計と再現まで)。

- 探針: `tools/probe_optics_refusal.py`(決定的。`PYTHONPATH=. python tools/probe_optics_refusal.py --md out.md`)
- 再現の試験: `tests/test_optics_refusal_probe_2026_12_22.py`(黙って通す物は `xfail(strict=True)`、直すと XPASS で赤)
- 土台: 枝 `fix/py314-deep-json` の 638cd40b3(版 1.3.1)。対照は同じ探針を `v1.3.0` のタグでも走らせた(§2.6)。
- 走らせた環境: Linux、Python 3.13、numpy 2.5.3、scipy 1.18.1、`PYTHONPATH=<checkout>`、`QT_QPA_PLATFORM=offscreen`。
  scipy の入っていない別の Linux・Python 3.13 の環境でも走らせ、420 行の表は全セル同じだった。
  CI の 3.11 では走らせていない。
- † の印: 1.3.2 で予定している光学の図面の直し(投影図 `noncoaxial_drawing` が縁の厚さを確かめない・
  接合群の R の公差・平面ベースの面の CX/CC の表記・`drawing_dxf(drawing_svg(d))` の型)が直す予定の所(§2.8)。

---

## 1. 探針の作り / How the probe works

**入力の家族**(36): 対照 8(既定の平凸・両凸・例の貼り合わせ・放物面鏡・双曲面単レンズ・2 枚で空気 3 mm・
凸どうし空気 0.5 mm・平面どうし空気 0)、作れない 25(厚さ負/0、縁の厚さ負、隣のレンズと重なる、有効径 > |R|、
円錐の sag が定義されない半径、ap 無しの面を |R| の外の光線が通る、全反射で 1 本も抜けない、視野 ≥ 90°、
屈折率 < 1・NaN、波長が硝材の範囲外・負、R・t・ap の NaN/inf/0/負、面の数 0、絞りの番号が範囲外・負、
45° の折り返しを同軸の傾きで書く、像面がレンズの中、偏心 > 有効径)、どちらも有り得る 3(縁の帯だけ全反射、
R = −inf、鏡の傾き 3°)。撮像の設置図(`vision_layout` → `vision_setup_drawing`)は別の 7 家族。

**経路**は 2 つ。

* `build` — `raytrace.lens_system(surfaces, ...)` に渡す。受けたら table を下流の全 op に渡す。
* `raw` — 正しい table を作ってから dict を手で書き換える。LLM が JSON の table を直接書いたときと同じ入力で、
  `lens_system` の検査を通らない。

**op**(11): `lens_system`・`paraxial_trace`・`spot_stats`・`ray_fan`・`opd_map`・`lensimage.psf_from_opd`・
`lensimage.through_focus_mtf`・`optdraw.lens_section_drawing`・`optdraw.lens_element_drawing`・
`raytrace3d.noncoaxial_trace`・`optdraw.noncoaxial_drawing`。`lens_gpu.mtf_batch` は torch が要るので入れていない。

**分類**: `REFUSED` = `ValueError` で文が家族ごとの理由の正規表現に当たる / `UNCLEAR` = `ValueError` だが理由に
当たらない / `SILENT` = 例外なしで返した / `CRASH` = `ValueError` 以外の例外 / 対照で断れば `OVER_REFUSED`。
理由の正規表現は探針の `Family.reason` に書いてあり、「no ray reached the image plane」のような**結果の言い換え**は
理由と数えない(何がいけないか・どの面かを言わないので、LLM が直し方を決められない)。

## 2. 結果(2026-12-22 の実行)/ Results

全 420 行。家族の種類ごとの内訳(探針の JSON を数えた値):

| 家族 | 行 | REFUSED | UNCLEAR | SILENT | CRASH | OK | OVER_REFUSED |
|---|---|---|---|---|---|---|---|
| 作れない(25) | 281 | 65 | 89 | 104 | 23 | — | — |
| どちらも有り得る(3) | 43 | 1 | 7 | 35 | 0 | — | — |
| 対照(8) | 87 | — | — | — | — | 79 | 8 |
| 撮像の設置(7) | 9 | 5 | 0 | 2 | 0 | 2 | 0 |

表(R = 理由つきで断る、U = 断るが理由になっていない、S = 黙って返す、C = ValueError 以外で落ちる、
ok = 対照が通る、OVER = 対照を断る、· = 経路なし/当てはまらない):

| family | path | lens_system | paraxial_trace | spot_stats | ray_fan | opd_map | psf_from_opd | through_focus_mtf | lens_section_drawing | lens_element_drawing | noncoaxial_trace | noncoaxial_drawing |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ok_default 対照: 既定の平凸 | build | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok |
| ok_biconvex 対照: 両凸 縁 2.98 mm | build | ok | ok | ok | ok | ok | OVER | OVER | ok | ok | ok | ok |
| ok_doublet 対照: 例の貼り合わせ | build | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok |
| ok_paraboloid 対照: 放物面鏡 | build | ok | ok | ok | ok | ok | ok | ok | ok | · | ok | ok |
| ok_asphere 対照: 双曲面の単レンズ | build | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok | ok |
| ok_two_lens_gap 対照: 2 枚 空気 3 mm | build | ok | ok | ok | ok | ok | OVER | OVER | ok | ok | ok | ok |
| ok_convex_faces_close 対照: 凸どうし 空気 0.5 mm(縁で広がる) | build | ok | ok | ok | ok | ok | OVER | OVER | ok | ok | ok | ok |
| ok_zero_air_gap_flat 対照: 平面どうし接する空気 0 | build | ok | ok | ok | ok | ok | OVER | OVER | ok | ok | ok | ok |
| t_negative 厚さが負 | build | R | · | · | · | · | · | · | · | · | · | · |
| t_negative 厚さが負 | raw | · | S | U | S | U | U | U | U | R | S | U |
| t_zero_glass ガラスの中心厚が 0(凸どうし) | build | S | S | S | S | S | U | U | R | R | S | S† |
| t_zero_glass ガラスの中心厚が 0(凸どうし) | raw | · | S | S | S | S | U | U | R | R | S | S† |
| edge_negative 縁の厚さが負(面が縁で交差) | build | S | S | S | S | S | U | U | R | R | S | S† |
| airgap_overlap 隣のレンズと空気の間隔で重なる | build | S | S | S | S | S | S | S | S | S | S | S |
| ap_gt_R_sphere 有効径が \|R\| を超える(球) | build | R | · | · | · | · | · | · | · | · | · | · |
| conic_undefined 円錐で sag が定義されない半径 | build | R | · | · | · | · | · | · | · | · | · | · |
| conic_undefined 円錐で sag が定義されない半径 | raw | · | S | S | S | S | U | U | U | R | S | R |
| no_ap_beyond_R ap 無しの面を \|R\| の外の光線が通る | build | S | S | S | S | S | U | U | S | R | S | R |
| tir_exit 全反射で光線が抜けない(縁の帯) | build | S | S | S | S | S | U | U | S | U | S | S |
| tir_all 全反射で 1 本も抜けない | build | S | S | S | S | S | U | U | S | U | S | U |
| field_beyond_90 視野が 90° 以上 | build | S | S | U | S | U | U | U | U | S | R | R |
| field_beyond_90 視野が 90° 以上 | raw | · | S | U | S | U | U | U | U | S | R | R |
| n_below_1 屈折率が 1 未満 | build | R | · | · | · | · | · | · | · | · | · | · |
| n_below_1 屈折率が 1 未満 | raw | · | R | R | R | R | R | R | R | U | R | R |
| n_nan 屈折率が NaN | build | R | · | · | · | · | · | · | · | · | · | · |
| n_nan 屈折率が NaN | raw | · | R | R | R | R | R | R | R | U | R | R |
| wl_outside_glass 波長が硝材の範囲外(N-BK7 に 5 µm) | build | R | · | · | · | · | · | · | · | · | · | · |
| wl_negative 波長が負 | build | R | · | · | · | · | · | · | · | · | · | · |
| wl_negative 波長が負 | raw | · | R | R | R | R | R | R | R | R | R | R |
| R_nan R が NaN | build | R | · | · | · | · | · | · | · | · | · | · |
| R_nan R が NaN | raw | · | S | U | S | U | U | U | U | U | S | U |
| R_neg_inf R が -inf | build | S | S | S | S | S | S | S | S | U | S | S |
| R_neg_inf R が -inf | raw | · | S | S | S | S | S | S | S | U | S | S |
| ap_inf ap が inf | build | R | · | · | · | · | · | · | · | · | · | · |
| ap_inf ap が inf | raw | · | S | U | U | U | U | U | U | U | U | U |
| ap_nan ap が NaN | build | R | · | · | · | · | · | · | · | · | · | · |
| ap_nan ap が NaN | raw | · | S | U | U | U | U | U | U | U | U | U |
| ap_negative_raw ap が負(dict を手で) | raw | · | S | U | S | U | U | U | U | S | S | U |
| t_nan_raw t が NaN(dict を手で) | raw | · | S | U | S | U | U | U | U | R | S | U |
| R_zero_raw R が 0(dict を手で) | raw | · | C | C | C | C | C | C | C | R | C | C |
| zero_surfaces 面の数が 0 | build | R | · | · | · | · | · | · | · | · | · | · |
| zero_surfaces 面の数が 0 | raw | · | C | C | C | C | C | C | C | U | R | R |
| stop_out_of_range 絞りの番号が範囲外 | build | R | · | · | · | · | · | · | · | · | · | · |
| stop_out_of_range 絞りの番号が範囲外 | raw | · | C | C | C | C | C | C | C | S | R | R |
| stop_negative_raw 絞りの番号が -1(dict を手で) | raw | · | S | U | S | S | U | U | S | S | R | R |
| mirror_tilt 鏡に傾き 3° | build | S | S | S | S | S | U | U | S | R | S | S |
| mirror_tilt_45 鏡に傾き 45°(折り返し)を同軸の処方で | build | S | S | S | S | U | U | U | U | R | S | U |
| image_inside_lens 像面がレンズの中(image_mm 負) | build | S | S | S | S | S | U | U | S | S | S | S |
| image_inside_lens 像面がレンズの中(image_mm 負) | raw | · | S | S | S | S | U | U | S | S | S | S |
| decenter_beyond_ap 偏心が有効径より大きい | build | S | S | U | S | U | U | U | U | R | S | U |

| family | path | vision_layout | vision_setup_drawing |
|---|---|---|---|
| ok_layout 対照: f25 F4 WD200 | layout | ok | ok |
| wd_lt_focal 作動距離 < 焦点距離(実像ができない) | layout | R | · |
| focal_negative 焦点距離が負 | layout | R | · |
| fno_zero F 値が 0 | layout | R | · |
| fno_below_half F 値 0.3(NA > 1 の空気中) | layout | S | S |
| pixel_nan 画素が NaN | layout | R | · |
| tilt_95 カメラの傾き 95° | layout | R | · |

各セルの文(断りの文・黙って返した値の要約)は探針の `--md` / `--json` に全部出る。

### 2.1 入口 `lens_system` が受けてしまう作れない処方

`lens_system` は面ごとの数(有限・符号・屈折率 ≥ 1・波長の範囲・円錐の届く半径)と、絞りの番号を検査する。
**面どうしの幾何**(縁の厚さ・空気の間隔)と**系の配置**(視野・像面の位置・折り返し)は見ない。

| 家族 | 何が起きるか(実測) | 再現(試験) |
|---|---|---|
| 縁の厚さが負(R ±20、t 2、ap 10。縁 −3.36 mm) | 受ける。追跡は efl 19.69 mm・rms 0.484 mm を返し、`lens_section_drawing`・`lens_element_drawing` だけが断る。`noncoaxial_drawing` は同じ処方を 29 個の図形で描く | `test_lens_system_refuses_a_negative_edge_thickness`、`test_noncoaxial_drawing_refuses_a_negative_edge_thickness_like_the_section_drawing` |
| 両凸の中心厚 0 | 受ける。`opd_map` は 576 画素すべて 0(無収差に見える)、`spot_stats` は rms 0 | `test_lens_system_refuses_a_zero_centre_thickness_biconvex` |
| 隣のレンズと重なる(メニスカス 2 枚、軸上の空気 0.5 mm、縁で −5.5 mm) | **11 の op すべてが黙って返す**。断面図は 59 個の図形で重なった 2 枚を描く。各レンズ単独の縁の厚さは +6.86 mm なので、単レンズの縁の検査では見つからない | `test_lens_system_refuses_lenses_that_overlap_in_the_air_gap`、`test_lens_section_drawing_refuses_overlapping_lenses`、`test_lens_element_drawing_refuses_overlapping_lenses` |
| 視野 95°(無限遠の物体) | 受ける。`raytrace3d` だけが「±89° 以内」と断る | `test_lens_system_refuses_a_field_beyond_90_degrees` |
| 発散レンズで `t=None`(像面 = 近軸焦点が −11.1 mm、レンズの前) | 受ける。断面図は全長 −7.1 mm の図を描く | `test_lens_section_drawing_refuses_an_image_plane_in_front_of_the_lens` |
| `image_mm=-3`(像面が厚さ 5 mm のガラスの中) | 受ける。spot rms 7.66 mm、断面図は全長 2.0 mm で描く | `test_an_image_plane_inside_the_glass_is_refused` |
| 45° の折り返しを同軸の鏡の傾きで書く | 受ける。`spot_stats`(既定の `rings`)は rms 1116.8 mm・主光線 NaN・n_rays 62 を返す(docstring は「折り返しは raytrace3d」) | `test_a_45_degree_fold_in_a_coaxial_prescription_is_sent_to_raytrace3d` |

### 2.2 下流の op は受け取った table を検査しない(raw の経路)

`raytrace._check_system` は `"surfaces"` と `"stop"` の鍵があるかしか見ない。`lensimage._system` は
`paraxial_trace` を呼ぶだけ、`optdraw._system` は鏡と傾きしか見ない。dict を手で書くと:

* `t = -5` → `paraxial_trace` は efl 47.56 mm を返す(`test_paraxial_trace_refuses_a_hand_edited_negative_thickness`)。
* `R = NaN` / `t = NaN` → `paraxial_trace` は efl = NaN を返す(`test_paraxial_trace_refuses_a_hand_edited_nan_radius`)。
* `R = 0` → `ZeroDivisionError`(raytrace.py の `_c_par` の `1.0 / s["R"]`)。`lens_element_drawing` 以外の 9 op が同じ所で落ちる
  (`test_a_hand_edited_zero_radius_is_refused_not_a_zero_division`)。
* `surfaces = []` → `IndexError`(`paraxial_trace`)。`stop = 5` → `IndexError`、`lens_element_drawing` は黙って描く
  (`test_a_hand_edited_stop_out_of_range_is_refused_not_an_index_error`、`..._empty_surface_list_...`)。
* `stop = -1` → Python の負の添字で最後の面を絞りとして読み、`paraxial_trace`・`opd_map`・断面図が黙って返す
  (`test_a_hand_edited_negative_stop_index_is_refused`)。
* 円錐の届かない半径(探針: R 50、ap 10 の面に k 30、(1+k)(ap/R)² = 1.24)→ 追跡(`paraxial_trace`・`spot_stats`・
  `ray_fan`・`opd_map`・`noncoaxial_trace`)は黙って返し、製作図と `noncoaxial_drawing` は面を名指して断り、断面図は
  `origins/directions must be finite` で断る(面も円錐も名指さない)。試験は R 20・k 0.5・ap 17((1+k)(ap/R)² = 1.08)で
  同じ文を確かめる(`test_lens_section_drawing_names_the_conic_beyond_its_extent`)。

`raytrace3d` の経路(`noncoaxial_trace` / `noncoaxial_drawing`)は `lens_system` の table を `noncoaxial_system` に
組み直すので、絞り・面の数・視野は断る。厚さ・R・ap の非有限は通る(表の S/U)。

### 2.3 断るが、文が理由になっていない

表の U は 96 セル(どちらも有り得る家族を含む)。多いのは次の 4 つの文で、どれも**結果**を言っていて**原因と面**を言わない:

* `no ray reached the image plane`(`spot_stats`)
* `exit pupil coincides with the image plane; OPD reference sphere undefined`(`opd_map`・PSF・MTF)
* `lens_section_drawing: no real ray of field 0 reaches the image (vignetted or aimed outside)`
* `pupil phase changes N waves between samples at size=512 (aliased); use size >= M or size=None (auto)` —
  **`size=None`(自動)を渡しても同じ文で `size=None` を勧める**。自動は `MAX_PUPIL_SAMPLES` = 512 で頭打ちなので、
  勧めに従っても通らない(`test_psf_auto_size_refusal_does_not_recommend_what_was_passed`)。

ほかに: 偏心が有効径を超えた処方で `lens_section_drawing` の文が `noncoaxial_drawing: ...` で始まる(内部で回した
先の op の名前がそのまま出る)。`lens_element_drawing` に `R = NaN` / `ap = NaN` の table を渡すと、1.3.0 では
`surface 0 R: a radius must be non-zero ...` と断っていたのが、この土台では
`the radius tolerance 0.5 % moves the conic (R nan, k 0) off the clear aperture ...` になる(§2.6)。

### 2.4 断りすぎ(対照で OVER)は PSF/MTF の標本数の上限だけ

対照 8 家族の 87 行のうち OVER は 8 行で、すべて `psf_from_opd` / `through_focus_mtf` の自動の標本数の上限
(両凸 f/2.5 の単レンズで「size >= 1136 が要る」など)。光線追跡と 4 つの図は対照をすべて通す。これは作れる・
作れないの判定ではなく、収差の大きい系の回折計算の限界なので、ガードの範囲の外に置く(文の直しは §2.3)。
**v1.3.0 でも同じ 8 行が OVER**(§2.6)で、退行ではない。

### 2.5 撮像の設置図

`lens_spec(f_number=0.3)` を受け(空気中で NA = 1/(2·0.3) = 1.67 > 1)、`vision_setup_drawing` は DOF 0.130 mm の
図を描く(`test_lens_spec_refuses_an_f_number_below_one_half_in_air`)。作動距離 < 焦点距離・焦点距離負・F 値 0・
画素 NaN・傾き 95° は理由つきで断る。

### 2.6 v1.3.0 との比べ

同じ探針を `v1.3.0` のタグの作業木で走らせた。対照の 87 行は両方で同じ(ok 79・OVER 8)。違うのは 2 セルだけで、
どちらも `lens_element_drawing` の raw(`R_nan`・`ap_nan`): 1.3.0 は面と欄を名指して断り(R)、この土台は
半径の公差の文で断る(U)。1.3.1 で足した半径の公差の検査が、面ごとの値(有限か)の検査より先に走るため。
`test_lens_element_drawing_names_a_nan_field_as_in_1_3_0`(xfail、R と ap の 2 本)が 1.3.0 の文を期待する。

### 2.7 MCP から

`fullseye_pipeline` で `lens_system` → 次の op を実際に呼んだ(`fullseye.mcp.server.call_tool`)。

* `lens_system` が断る家族(厚さ負)は `isError: true`、段 1 が `failed`、`error = {"type": "ValueError",
  "message": "surface 0 t must be >= 0, got -5.0"}`、段 2 が `skipped`。これは今の fail-closed の形で、
  `test_mcp_pipeline_refuses_a_negative_thickness_today` が固定する。
* 重なる 2 枚は `paraxial_trace` まで `status: ok`・`verdict: value`・efl −109.2 mm で返る
  (`test_mcp_pipeline_refuses_overlapping_lenses_fail_closed`、xfail)。縁の厚さが負の単レンズも `spot_stats` まで
  ok で返る(最終面の空気 20 mm で rms 0.609 mm、156 本がけられ)。
* MCP の `lens_system` の `surfaces` は数の入れ子しか受けない。dict の面(`mirror`・`asph`・`tilt` が書ける形)と
  `t=None` の入った組は `parameter_type_mismatch`「lens_system.surfaces must be a finite number [undocumented], or a
  list of them」で断られる。数の組 `(R, t, n, k, ap)` なら通る。
* `lens_section_drawing` は MCP で `not_executable_in_mcp`(`probe_reason: sample_run_failed`)。図の op は今は
  MCP から呼べないので、MCP の利用者にとっての「デタラメな図」は、まず追跡の数(efl・spot)の側で起きる。

### 2.8 1.3.2 の図面の直しと重なる所(†)

1.3.2 で予定している光学の図面の直し 4 件と、この探針の表の関係。ガードの設計はこの 4 件を前提にせず、
直った後も探針と試験がそのまま使えるように書いた。

| 1.3.2 の直し | 表で当たる所 | 試験 |
|---|---|---|
| 投影図(`noncoaxial_drawing`)が縁の厚さを確かめない | `edge_negative`・`t_zero_glass` の `noncoaxial_drawing` 列(S†) | `test_noncoaxial_drawing_refuses_a_negative_edge_thickness_like_the_section_drawing`(xfail の reason に明記) |
| 接合群の R の公差の範囲 | 当たる家族は無い(探針に接合群の R の公差の家族を入れていない)。近い所: `lens_element_drawing` の raw `R_nan`・`ap_nan` の文は**単レンズ**の R の公差の検査から出ている(§2.6)。接合群への直しで単レンズの文が変わるかは確かめていない | `test_lens_element_drawing_names_a_nan_field_as_in_1_3_0`(reason に同じ検査に触れると明記) |
| 平面ベースの面の CX/CC の表記 | 探針の範囲の外(作れなさではなく表記) | なし |
| `drawing_dxf(drawing_svg(d))` の型 | 探針の範囲の外(図を作った後の書き出し) | なし |

直った後は探針を走らせ直し、† のセルが R に変わること、対照の行が ok のままであることを確かめる。

---

## 3. 設計案 / Proposed design

### 3.1 共通の検査関数

```python
# raytrace.py(案)
def check_prescription(system, *, context="trace", min_edge_mm=0.0, min_air_mm=0.0, samples=64) -> list[dict]:
    """処方の作れなさ・意味の無さを、理由の列で返す(空なら作れる)。例外は投げない。
    Return the reasons a prescription cannot be built or has no meaning (empty = buildable). Never raises."""
```

返す 1 件(`Finding`)は JSON にできる dict:

| 鍵 | 意味 | 例 |
|---|---|---|
| `code` | 安定した識別子(試験・MCP・LLM が分岐に使う) | `"air_gap_negative"` |
| `severity` | `"error"`(作れない・意味が無い)/ `"warning"`(作れるが結果の一部が NaN になる) | `"error"` |
| `surfaces` | 関わる面の番号(0 始まり、`lens_system` の並び) | `[1, 2]` |
| `what` | 何が(英語の 1 文) | `"the air gap between the lenses is negative"` |
| `value` / `limit` / `at` | 測った値・満たすべき限界・どこで(高さ mm など) | `-5.5`, `">= 0"`, `{"height_mm": 9.0}` |
| `fix` | どう直せば作れるか(数つき。§3.2) | `"increase surface 1 t to >= 6.00 mm, or reduce ap of surfaces 1-2 to <= 4.6 mm"` |

検査の一覧(`code`)。左の 3 列は今日どこで見ているか:

| code | 内容 | 今の lens_system | 今の図 |
|---|---|---|---|
| `no_surfaces` / `stop_index` | 面の数 ≥ 1、`stop` は 0..N−1 の整数(負の添字を受けない) | 見る | — |
| `nonfinite` | R(0 でない、±inf は平面)・t ≥ 0・ap > 0・k・n_value ≥ 1・波長 > 0 が有限 | 見る | 一部 |
| `conic_extent` | 有効半径で sag が定義される((1+k)(h/R)² < 1) | ap があれば見る | 一部 |
| `edge_thickness` | ガラスの各要素で、両面の共通の有効半径までの全域で厚さ ≥ `min_edge_mm` | 見ない | 断面図・製作図 |
| `air_gap_negative` | 空気(媒質の変わり目でない隣どうし)の間隔が、共通の有効半径までの全域で ≥ `min_air_mm` | 見ない | 見ない |
| `nonadjacent_cross` | 隣でない面どうし(例: 空気 0 で接する 2 枚)が交差しない(全組 O(N²)) | 見ない | 見ない |
| `field_angle` | 無限遠の物体で \|field\| < 90° | 見ない | raytrace3d だけ |
| `image_plane_position` | 像面が最終面の sag の外側(全長 > 最終頂点 + 最終面の最大 sag)。`t=None` で近軸焦点が虚像の側なら error | 見ない | 見ない |
| `coaxial_fold` | 同軸の処方で鏡の傾きが公差の範囲を超える(折り返しは `raytrace3d` へ) | 見ない | 断面図は鏡を断る |
| `decenter_beyond_aperture` | 偏心が有効径を超え、面が光束に掛からない | 見ない | 製作図 |
| `tir_zone`(warning) | 実光線の一部が全反射で抜けない面(NaN は契約どおり返すが、どの面かを知らせる) | 見ない | 見ない |

**有効半径の決め方**: `ap` があればそれ。無ければ断面図と同じく、全視野の子午面の実光線の最大高さ(既存の
`lens_section_drawing` の作法)。光線が NaN になる面は `ap` が要る、と `fix` で言う。

**`R = -inf`**: 今日は平面として受け(efl 96.75 mm は平凸と同じ)、断面図の `values` に `-inf` が残る。
`lens_system` で `+inf` に揃えるか断るかは作者の判断が要る(表では「どちらも有り得る」に置いた)。

**`coaxial_fold` の閾値**: 傾き 3° は追跡が通り(既定の `rings` で rms 0.124 mm、探針の `rings=4` で 0.110 mm)、
45° は壊れる(既定の `rings` で rms 1116.8 mm・主光線 NaN、`rings=4` で 446.2 mm)。
その間のどこで断るかは**まだ測っていない**。案は「像面に届く光線の割合」か「主光線が像面に届くか」で決めること
(固定の角度にしない)。

### 3.2 断る文の形

```
<op>: surface(s) <i>[-<j>]: <what> is <value> at <where> (must be <limit>) — <fix>
```

* 先頭は**呼ばれた op の名前**(内部で回した先の名前にしない。§2.3 の `noncoaxial_drawing:` の件)。
* 何が・どの面で・測った値・限界・直し方。直し方は**数で**言う: 空気の間隔なら「t を ≥ X mm に」か「ap を ≤ Y mm に」
  (Y は間隔 = 0 になる高さを二分法で求める)、縁の厚さなら「中心厚を ≥ X mm に」か「ap を ≤ Y mm に」。
* 例外の型は `ValueError`(既存の契約)。複数の理由があれば 1 つの `ValueError` に全部並べ、先頭の 1 件を 1 行目に置く。
  例外に `findings` 属性で `check_prescription` の列を付ける(MCP がそのまま構造化して返せるように)。
* 英語(AGENTS.md の規則)。

例(重なる 2 枚、§2.1 の処方で期待する文):

```
lens_system: surfaces 1-2: the air gap is -5.50 mm at height 9.00 mm (must be >= 0) — the lenses interpenetrate;
increase t of surface 1 to >= 6.00 mm or reduce ap of surfaces 1-2
```

(数は §2.1 の幾何から手で出した値。`t` の必要量 6.00 mm = 0.5 + 5.5。ap の上限はまだ計算していない。)

### 3.3 どこで呼ぶか

| 入口 | 何をするか |
|---|---|
| `raytrace.lens_system` の最後 | `severity == "error"` があれば `ValueError`。table に `"checked": <検査の版>` を書く |
| `raytrace._check_system`(全追跡 op の入口)、`lensimage._system`、`optdraw._system`、`raytrace3d._from_lens_system` | table を**もう一度**検査する(dict を手で書いた経路を塞ぐ)。`"checked"` の印は信用しない(手で書ける)。重ければ dict の内容の hash で覚える |
| `optscene.lens_spec` | F 値 < 0.5(空気中の NA > 1)を断る |
| 新しい op `prescription_check`(登録する) | `check_prescription` をそのまま返す(fail-soft の値 = 理由の列)。LLM が図を頼む前に呼べるようにする |
| `lensopt` / `lenstol` / `lensglobal`(最適化と公差) | **例外にしない**。途中の候補が一時的に作れなくなるのは普通なので、`check_prescription` の列を評価関数の罰則に使うか、候補を捨てる。ここで例外にすると最適化が止まる(この影響は**未確認**。入れる前に既存の最適化の試験を回すこと) |

`warning`(全反射の帯など)は例外にしない。追跡は契約どおり NaN を返し、図はその面に印を付ける案。

### 3.4 MCP から呼ばれたときの返し方(fail-closed)

* 段が `ValueError` で落ちる今の形(§2.7)を保ち、`error` に `findings` を足す:
  `{"type": "ValueError", "message": "...", "findings": [{code, severity, surfaces, what, value, limit, at, fix}]}`。
  `isError: true`、後ろの段は `skipped`。黙って `status: ok` を返す経路を作らない。
* 本文(text)の先頭行は例外の 1 行目(LLM が読む所)。`next_tool` は `fullseye_op_help`(`lens_system`)。
* MCP の `lens_system` の `surfaces` の型(数の入れ子だけ)は別の件として直す必要がある: 今は dict の面と `t=None` を
  型の違いとして断り、「finite number [undocumented]」という理由にならない文を返す(§2.7)。ガードの前提として、
  LLM が正しい処方を MCP で渡せること。

### 3.5 断りすぎない試験の作り方

1. **対照の固定**(この枝に入れた): 既定の系・例の系(doublet・asphere・catalog_doublet・paraboloid)・2 枚で空気 3 mm・
   **凸どうし空気 0.5 mm**(縁で空気が 4.78 mm に広がる。重なりの検査を軸上の間隔だけで作ると誤って断る型)・
   **平面どうし空気 0**(接していてよい)を、追跡と断面図が通ることを `test_valid_prescriptions_pass_the_tracers_and_the_section_drawing`
   で確かめる。探針の対照の行が OVER 0(PSF/MTF を除く)であることを `test_the_probe_finds_no_over_refusal_in_the_tracers_and_drawings` で確かめる。
2. **1.3.0 で動いた使い方**: 探針を `v1.3.0` で走らせて対照の 87 行が同じことを確かめた(§2.6)。ガードを入れる PR では、
   `tests/` と `examples/` で `lens_system(` を呼ぶ 53 ファイル(379 箇所、grep の数)と、リポジトリの `.zmx` 9 本を、
   **ガードを「記録だけ」にして**走らせ、出た finding を 1 件ずつ見て、作れない(試験が間違い)か断りすぎ(検査が間違い)かを決める。
   その後に例外にする。
3. **符号つきの値**: finding の `value` を手で出した幾何と比べる(このファイルの `test_the_reproductions_are_what_they_claim`
   と同じ作法: 縁 −3.36 mm、空気 −5.5 mm、各レンズの縁 +6.86 mm)。
4. **境目**: 空気がちょうど 0(接する)は通す、−1e-9 は断る。縁の厚さはちょうど 0 も断る(1.3.2 で図の 3 つの道を揃えた)。`min_edge_mm` / `min_air_mm` を上げると断る。
5. **壊れる条件**: 有効半径が無い面(光線の最大高さで決まる)・円錐・非球面・鏡の後(座標の符号が返る)・
   `solve` のある面(解いた後の値で検査する)を、それぞれ 1 本ずつ。
6. **xfail の外し方**: この枝の 22 本の xfail は、直すと XPASS(strict で赤)になる。そのとき印を外して普通の試験にする。

## 4. やっていないこと / Not done

* op のコードは直していない(この文書の範囲外)。
* `lens_gpu.mtf_batch`(torch が要る)、`lensmerit`・`lenstol`・`lensopt`・`lensglobal`・`lensconfig`・`lensfile`・
  `ghost_analysis` などは探針に入れていない。
* `coaxial_fold` の閾値、`check_prescription` の計算時間、最適化への影響は測っていない。
* CI と同じ Python 3.11 では走らせていない(3.13 で走らせた)。
