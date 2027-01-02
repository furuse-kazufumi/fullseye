---
title: "Fullseye ドキュメント索引"
description: "Fullseyeの文書索引と、導入・実行・Studio利用の入口をまとめています。"
lang: ja
permalink: /
---
# Fullseye ドキュメント索引

<img src="assets/img/fullseye_256.png" alt="Fullseye のロゴ" width="80" height="80">

**Language:** [日本語](README.md) · [English](README.en.md) · [简体中文](README.zh.md) · [繁體中文](README.tw.md) · [한국어](README.ko.md) · [Deutsch](README.de.md)

**Fullseye は、画像検査・三次元計測・物理シミュレーションのための Python のライブラリです。** 型を持つ op をつなぎ、物理シミュレーションで作った真値で確かめ、MCP と RAG で AI に渡して使えます。

> **ViEW2026(2026 年 12 月 3〜4 日、パシフィコ横浜)で発表します → [ViEW2026 のページ](view2026/)**(PoC の動く結果・ブラウザで触れるビューア・論文の情報)

> **Fullseye is a Python library for image inspection, 3-D measurement and physics
> simulation.** It chains typed operators, checks them against ground truth produced by
> physics simulation, and hands them to AI assistants through MCP and RAG.
> Apache-2.0 · `pip install fullseye` · **[English index →](README.en.md)**


![実際のオペレータ出力だけで作った 6 幕(エッジと方位 / 連結成分の選別 / サブピクセル計測 / SDF からのメッシュ化 / 点群クラスタリング / レンズのデフォーカス)。](articles/assets/fullseye_hero.gif)

*実際のオペレータ出力だけで作った 6 幕(エッジと方位 / 連結成分の選別 / サブピクセル計測 / SDF からのメッシュ化 / 点群クラスタリング / レンズのデフォーカス)。*

**Fullseye**（作業名 imgevolve）は、numpy-native な画像処理オペレータ・ライブラリと、HDevelop 風のビジュアル・パイプライン設計環境（Fullseye Studio）+ 実行ランタイム（FullseyeEngine）を備えた、HALCON/HDevelop 級の実用ツールです。オペレータは約 **949**（レジストリ）、実 HALCON オペレータ **1016/2313** を genuine 実装、48 カテゴリをカバーします。

★ **画像処理ライブラリでは珍しく「仮想の光学設計」まで内蔵** —— 薄肉/厚肉レンズ・光線追跡・Seidel 収差・PSF/MTF に加え、damped-least-squares（Levenberg–Marquardt）でレンズ処方そのものを最適化（`optimize_lens`）。**撮像系を設計して、その像を上のオペレータで検査するまでを一気通貫**でできる（半導体・精密計測で効く差別化）。

> **まずはここから → [GETTING_STARTED.md](GETTING_STARTED.md)（5 分で動かす）**

> **できること一覧 → [CAPABILITIES.md](CAPABILITIES.md)**（何をしたいかで引く索引）／**PoC が上げた堅牢性 → [HARDENING.md](HARDENING.md)**（見つけて直した記録）／**どこまで検証できているか → [MATURITY.md](MATURITY.md)**（手で書かず数えて出す成熟度台帳）

> **実機・実データでの検証を募集しています。** Fullseye は個人開発で、物理の計測装置を持っていません。そのため検証は仮想の光学系と合成した真値で行っています。実機や実データで試した結果は大歓迎です。**データは共有しなくて構いません** —— 結果の数値だけの報告も受け付けます。手元のデータから集計値だけを出す検証キット(`python -m fullseye.validation_kit`)もあります。→ [検証報告フォーム](https://github.com/furuse-kazufumi/fullseye/issues/new?template=real_validation_report.yml) · [Discussions › Show and tell](https://github.com/furuse-kazufumi/fullseye/discussions/categories/show-and-tell) · [VALIDATION_CONTRIBUTING.md](VALIDATION_CONTRIBUTING.md)

<!-- showcase:start -->

<table class="vent"><tr>
<td align="center" width="25%"><a href="https://furuse.work/view2026/"><img src="view2026/thumbs/fullseye_intro.jpg" alt="" width="200" height="200"><br><b>Fullseye — ViEW2026</b></a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/#videos"><img src="view2026/thumbs/go2_trail_footholds.jpg" alt="" width="200" height="200"><br><b>動画で見る</b></a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/#viewers"><img src="view2026/thumbs/poc_cad_scan_deviation.jpg" alt="" width="200" height="200"><br><b>触って見る</b></a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#vall-heading"><img src="view2026/thumbs/all/poc_flybrain_pointcloud.jpg" alt="" width="200" height="200"><br><b>ぜんぶ見る</b></a></td>
</tr></table>

<p class="vaskline"><a href="https://furuse.work/?ask"><img src="assets/img/ask.svg" alt="?" width="20" height="20"> AI に相談する</a></p>

## 見どころ

<table class="vhl">
<tr>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-industrial-oct"><img src="view2026/thumbs/poc_industrial_oct.jpg" alt="" width="160" height="160" loading="lazy"><br>塗装の層の厚さを切らずに測る(工業用 OCT)</a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-phase-measuring-deflectometry"><img src="view2026/thumbs/poc_phase_measuring_deflectometry.jpg" alt="" width="160" height="160" loading="lazy"><br>拡散照明の写真では見えない凹みが縞の鏡像で浮かぶ(合成)</a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-thin-film-reflectometry"><img src="view2026/thumbs/poc_thin_film_reflectometry.jpg" alt="" width="160" height="160" loading="lazy"><br>顕微鏡写真の色から酸化膜の厚さを読む</a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-registration-basin"><img src="view2026/thumbs/poc_registration_basin.jpg" alt="" width="160" height="160" loading="lazy"><br>実物の深度では ICP の収束域が狭まる</a></td>
</tr>
<tr>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-hyperspectral-foreign-matter"><img src="view2026/thumbs/poc_hyperspectral_foreign_matter.jpg" alt="" width="160" height="160" loading="lazy"><br>豚バラの上の異物を近赤外の分光画像で見つける</a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-cad-scan-deviation"><img src="view2026/thumbs/poc_cad_scan_deviation.jpg" alt="" width="160" height="160" loading="lazy"><br>位置合わせの取り方で、外れて見える場所が変わる: CAD と点群の差(合成)</a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-fourier-ptychography"><img src="view2026/thumbs/poc_fourier_ptychography.jpg" alt="" width="160" height="160" loading="lazy"><br>4 倍の対物で、単色の平行光で照らした 20 倍と同じ細かさ(フーリエ・タイコグラフィ、合成)</a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-itof-multifreq"><img src="view2026/thumbs/poc_itof_multifreq.jpg" alt="" width="160" height="160" loading="lazy"><br>間接 ToF の距離はどこで壊れるか(合成)</a></td>
</tr>
<tr>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-telecentric-metrology"><img src="view2026/thumbs/poc_telecentric_metrology.jpg" alt="" width="160" height="160" loading="lazy"><br>公開のテレセン実画像で倍率を測り、論文の値と論文自身のばらつきの内で一致</a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-virtual-sem-kv-cd-bse"><img src="view2026/thumbs/poc_virtual_sem_kv_cd_bse.jpg" alt="" width="160" height="160" loading="lazy"><br>仮想 SEM: 加速電圧で像が変わる(模型を実測の反射電子の量で採点)</a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-real-tum-rgbd-slam"><img src="view2026/thumbs/poc_real_tum_rgbd_slam.jpg" alt="" width="160" height="160" loading="lazy"><br>公開の実測 RGB-D で隣り合う画像の位置合わせを採点する ―― 等速の予測に対する誤差の比は 0.45〜0.82(分割で選ばれる外れの捨て方しだい、1 系列 32 枚)</a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-good-sample-variation-model"><img src="view2026/thumbs/poc_good_sample_variation_model.jpg" alt="" width="160" height="160" loading="lazy"><br>良品のばらつきで欠陥を探す: 実画像では誤検出率が守られない</a></td>
</tr>
<tr>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-real-walnut-cbct"><img src="view2026/thumbs/poc_real_walnut_cbct.jpg" alt="" width="160" height="160" loading="lazy"><br>実測 CT: 縦ずれを無視すると別の断面を再構成してしまい、その誤りは外の参照で初めて分かる</a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-bottle-pattern-inverse"><img src="view2026/thumbs/poc_bottle_pattern_inverse.jpg" alt="" width="160" height="160" loading="lazy"><br>背景の縞の歪みからガラス瓶を逆に測る(シミュレーション): 同じ仮定の下の復元と、分けられない量</a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-ai-built-inspection-scored"><img src="view2026/thumbs/poc_ai_built_inspection_scored.jpg" alt="" width="160" height="160" loading="lazy"><br>AI に検査を組ませ、公開実データで採点する(ローカル LLM が偶然を超える検査を組めたのはひび割れ 60 回中 5 回、ろうそく 0 回)</a></td>
<td align="center" width="25%"><a href="https://furuse.work/view2026/more.html#d-poc-3d-sensor-modalities"><img src="view2026/thumbs/poc_3d_sensor_modalities.jpg" alt="" width="160" height="160" loading="lazy"><br>同じ部品を 3-D センサ 5 方式で測るシミュレーション ―― 材質ごとにどこで壊れるか</a></td>
</tr>
</table>

<!-- showcase:end -->

---

<!-- trust-block:start -->
<!-- generated by tools/gen_trust_block.py from docs/{test_count,gate_inventory,maturity,op_count_history}.json; edit the data, not this block -->

## どう確かめているか

ここの数字は手で書いていません。`docs/` の測定データ(`test_count.json`, `gate_inventory.json`, `maturity.json`, `op_count_history.json`)から `tools/gen_trust_block.py` が描き、食い違えば `tests/test_trust_block.py` が落ちます。どの数にも、測った版と日付を添えています。

**回帰テスト 61,704 件** — 1.4.6 に含まれる、commit `4967c33e4c`、2027-01-02 に `pytest --collect-only` で数えた値です。件数は環境に入っている optional backend によって変わります。

### op を 1 本足すと、どんな門が確かめるか

層ごとに、わざと壊した op を 1 本だけ足して全試験を走らせ、落ちた試験を数えました(mutation probe)。✓ = その壊れ方で落ちる門がある、✗ = **まだ無い**。

- 測定 ①: commit `e97e94bae2`、2026-10-11、0.6.0 の後のツリー(未リリース分を含む)。

| 層 | 測定 | 手続きの門 | 振る舞いの門 | 例外 | NaN | 型違い | 非決定 | 引数を無視 | 説明なし | 説明が英語だけ | 空入力を受理 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2-D 中核(`ops.REGISTRY`) | ① | 27 | 10 | ✓ | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ |
| n 入力 | ① | 16 | 5 | ✓ | ✓ | ✓ | ✗ | ✗ | ✓ | ✓ | ✗ |
| 色 | ① | 28 | 10 | ✓ | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ |
| 型付き台帳 + `tb_` 橋 | ① | 29 | 16 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 型付き台帳(橋なし) | ① | 17 | 5 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 3-D 台帳 | ① | 20 | 7 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| facade のみ | ① | 1 | 1 | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ |

手続きの門 = 正しく書いた op でも、ノートや索引を作り直すまで落ちる門の数。振る舞いの門 = それとは別に、壊れ方を見て落ちる門の種類数。

測っていないこと: もっともらしい間違った値(真値との差)、速度、OS 固有の落ち方、2 つ以上の壊れ方の組み合わせ。✓ は「少なくとも 1 本落ちた」の意味で、落ちた理由が読めることまでは保証しません。

### 検証の段

能力 102 件を、何で確かめたかで分けた数(`docs/maturity.json`。いまのツリー(pyproject の版 1.4.6)から `tools/gen_maturity.py` が作る。段の定義は [MATURITY.md](MATURITY.md))。

| 段 | 意味 | 能力 |
|---|---|---|
| `research-prototype` | 実装はあるが、試験や走る例が揃っていない | 0 |
| `verified-synthetic` | 真値を持つ合成データで自動検証 | 93 |
| `validated-public-real-data` | 公開の実測データを使う例が門で走る | 9 |
| `validated-hardware` | 実機で検証(外部の報告を受理したときだけ) | 0 |

例 552 本のうち、門が実際に走らせるもの 547 本。

### 版ごとの op の数

| 版 | 日付 | 索引の op 計 | うち型付き台帳 | HALCON 対応 | PoC | 回帰テスト |
|---|---|---|---|---|---|---|
| 0.1.0 | 2026-08-30 | — | — | 323 | 0 | 6,246 |
| 0.1.8 | 2026-09-05 | — | — | 323 | 0 | 11,518 |
| 0.1.9 | 2026-09-05 | — | — | 979 | 0 | 11,593 |
| 0.1.11 | 2026-09-15 | 918 | 0 | 979 | 121 | 13,178 |
| 0.2.0 | 2026-09-15 | 1,942 | 1,024 | 979 | 121 | 13,272 |
| 0.3.0 | 2026-10-03 | 2,590 | 1,639 | 980 | 187 | 16,675 |
| 0.4.0 | 2026-10-06 | 3,057 | 2,104 | 980 | 214 | 17,424 |
| 0.5.0 | 2026-10-06 | 3,078 | 2,125 | 980 | 217 | 17,489 |
| 0.6.0 | 2026-10-11 | 3,083 | 2,130 | 981 | 218 | 18,109 |
| 0.7.0 | 2026-10-18 | 3,354 | 2,401 | 982 | 248 | 19,935 |
| 0.8.0 | 2026-10-22 | 3,529 | 2,572 | 982 | 275 | 22,073 |
| 0.9.0 | 2026-11-04 | 3,752 | 2,788 | 966 | 297 | 26,045 |
| 1.0.0 | 2026-11-06 | 3,811 | 2,847 | 1,017 | 299 | 27,660 |
| 1.1.0 | 2026-11-12 | 3,838 | 2,874 | 1,017 | 315 | 28,758 |
| 1.2.0 | 2026-11-26 | 3,853 | 2,889 | 1,017 | 318 | 32,138 |
| 1.3.0 | 2026-12-17 | 3,853 | 2,889 | 1,017 | 318 | 38,162 |
| 1.4.0 | 2026-12-30 | 4,065 | 3,099 | 1,017 | 320 | 58,461 |
| 1.4.4 | 2027-01-01 | 4,077 | 3,111 | 1,017 | 320 | 61,091 |
| 1.4.5 | 2027-01-01 | 4,077 | 3,111 | 1,017 | 320 | 61,399 |
| 1.4.6 | 2027-01-02 | 4,077 | 3,111 | 1,017 | 320 | 61,704 |

- 0.1.0〜0.1.8 の HALCON 対応 323 は当時の記録値。0.1.9 からは数え方を改めた 979(実装が 656 本増えたのではない)。
- 0.2.0 で型付き台帳を初めて索引に含めた。918 → 1,942 は数え方の変更で、新しい実装ではない(台帳は 0.1.6 から在ったが索引の外だった)。

— = その版では測っていない。全部の版と列の定義: [OP_COUNT_HISTORY.md](OP_COUNT_HISTORY.md)。

<!-- trust-block:end -->

<!-- poc-cases:start -->

## PoC の事例

ViEW2026 の発表とは別に追加した PoC の事例です。新しいものから表示します。

<table class="vent">
<tr>
<td align="center" width="25%"><a href="pocs/"><img src="assets/img/fullseye_256.png" alt="" width="160" height="160" loading="lazy"><br><b>PoC の事例を一覧で見る</b></a></td>
<td align="center" width="25%"><a href="pocs/#poc_rough_contact_scratch"><img src="articles/assets/poc/poc_rough_contact_scratch/01_scratch.png" alt="" width="160" height="160" loading="lazy"><br><b>平らな面の傷のすき間を求める</b></a></td>
<td align="center" width="25%"><a href="pocs/#poc_dic_stress"><img src="articles/assets/poc/poc_dic_stress/stress.png" alt="" width="160" height="160" loading="lazy"><br><b>写真対で穴あき板の表面応力変化を測る</b></a></td>
</tr>
</table>

<!-- poc-cases:end -->

<!-- poc-index:start -->

## PoC シリーズ — 真値つきで実問題を解いた 320 本

どれも**真値を閉形式か合成で厳密に持ち、ゼロ点(何もしない場合)を必ず併記**します。壊れ方は 1 つの指標に畳まず別々に数え、原因は対照群で分けます。全文と実行手順は [examples/README.md](../examples/README.md)。 分野を押すと開きます。

<details class="vpoc"><summary><b>産業検査</b> (62)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_agv_fleet.py"><img src="view2026/thumbs/all/poc_agv_fleet.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_agv_fleet</code></a> 遅れても詰まらない倉庫 —— AGV の群れは「計画が正しい」だけでは止まる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_agv_fleet" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 遅れても詰まらない倉庫 —— AGV の群れは「計画が正しい」だけでは止まる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ai_built_inspection_scored.py"><img src="view2026/thumbs/all/poc_ai_built_inspection_scored.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_ai_built_inspection_scored</code></a> LLM が MCP で組んだ検査レシピを公開実データの真値で採点し、失敗を道具・MCP・模型に分けて直す前後を並べる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_ai_built_inspection_scored" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: LLM が MCP で組んだ検査レシピを公開実データの真値で採点し、失敗を道具・MCP・模型に分けて直す前後を並べる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_am_thermal_to_ct.py"><img src="view2026/thumbs/all/poc_am_thermal_to_ct.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_am_thermal_to_ct</code></a> 金属積層造形の熱画像から X 線 CT へ —— 生信号を温度と呼ばない、時間軸と画素ピッチ、下向き面だけに付く粉<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_am_thermal_to_ct" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 金属積層造形の熱画像から X 線 CT へ —— 生信号を温度と呼ばない、時間軸と画素ピッチ、下向き面だけに付く粉"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_barcode_1d.py"><img src="view2026/thumbs/all/poc_barcode_1d.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_barcode_1d</code></a> 1 次元バーコードが読めなくなる境界(誤読と読み取り不能を分けて数える)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_barcode_1d" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 1 次元バーコードが読めなくなる境界(誤読と読み取り不能を分けて数える)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_battery_electrode_tortuosity.py"><img src="view2026/thumbs/all/poc_battery_electrode_tortuosity.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_battery_electrode_tortuosity</code></a> 電極の屈曲度を CT から測る(Bruggeman は向きに盲目)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_battery_electrode_tortuosity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 電極の屈曲度を CT から測る(Bruggeman は向きに盲目)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bearing_diagnosis.py"><img src="view2026/thumbs/all/poc_bearing_diagnosis.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_bearing_diagnosis</code></a> 転がり軸受の異常診断(どこまで雑音に埋もれた欠陥を拾えるか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_bearing_diagnosis" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 転がり軸受の異常診断(どこまで雑音に埋もれた欠陥を拾えるか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_braid_homotopy_classes.py"><img src="view2026/thumbs/all/poc_braid_homotopy_classes.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_braid_homotopy_classes</code></a> 同じ始点と終点を結ぶ複数ロボットの計画を回り方で分ける —— 時空の組紐と Dynnikov 座標でホモトピー類を数える<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_braid_homotopy_classes" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 同じ始点と終点を結ぶ複数ロボットの計画を回り方で分ける —— 時空の組紐と Dynnikov 座標でホモトピー類を数える"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bump_coplanarity.py"><img src="view2026/thumbs/all/poc_bump_coplanarity.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_bump_coplanarity</code></a> バンプの共平面性と基板そりの分離(引きすぎると本物の不良も消える)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_bump_coplanarity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: バンプの共平面性と基板そりの分離(引きすぎると本物の不良も消える)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_code_matching_breakdown.py"><img src="view2026/thumbs/all/poc_code_matching_breakdown.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_code_matching_breakdown</code></a> 明るさの値ではなく「変化の向き」で探す —— 符号系の頑健照合 4 種と NCC の破綻点<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_code_matching_breakdown" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 明るさの値ではなく「変化の向き」で探す —— 符号系の頑健照合 4 種と NCC の破綻点"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_crack_width.py"><img src="view2026/thumbs/all/poc_crack_width.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_crack_width</code></a> コンクリートのひび割れ幅は 1 画素より細い(数える幅と、積分する幅)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_crack_width" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: コンクリートのひび割れ幅は 1 画素より細い(数える幅と、積分する幅)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ct_casting_sparse_views.py"><img src="view2026/thumbs/all/poc_ct_casting_sparse_views.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_ct_casting_sparse_views</code></a> 鋳物の空隙をコーンビーム CT で測る(少数投影・限られた角度で FDK / SIRT / OS-SART / TV の順位が入れ替わる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_ct_casting_sparse_views" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 鋳物の空隙をコーンビーム CT で測る(少数投影・限られた角度で FDK / SIRT / OS-SART / TV の順位が入れ替わる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dense_bubble_count.py"><img src="view2026/thumbs/all/poc_dense_bubble_count.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_dense_bubble_count</code></a> 密集した泡を数える ―― 重なりが深くて決まらないときは、個数ではなく区間を返す<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_dense_bubble_count" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 密集した泡を数える ―― 重なりが深くて決まらないときは、個数ではなく区間を返す"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dual_energy_xray.py"><img src="view2026/thumbs/all/poc_dual_energy_xray.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_dual_energy_xray</code></a> 肉の中の骨片とガラスを、2 つのエネルギーで見つける ―― 材質まで読めるのは平らな板の場面だけ(デュアルエナジー / フォトンカウンティング X 線)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_dual_energy_xray" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 肉の中の骨片とガラスを、2 つのエネルギーで見つける ―― 材質まで読めるのは平らな板の場面だけ(デュアルエナジー / フォトンカウンティング X 線)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_emva1288_in_camera_processing.py"><img src="view2026/thumbs/all/poc_emva1288_in_camera_processing.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_emva1288_in_camera_processing</code></a> カメラの中の前処理はデータシートの数をもっともらしく嘘にする(雑音除去で量子効率 +83 %、規格の検査は見逃し、雑音の相関が見破る)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_emva1288_in_camera_processing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: カメラの中の前処理はデータシートの数をもっともらしく嘘にする(雑音除去で量子効率 +83 %、規格の検査は見逃し、雑音の相関が見破る)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_emva1288_sensor.py"><img src="view2026/thumbs/all/poc_emva1288_sensor.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_emva1288_sensor</code></a> カメラを買わずにカメラを測る —— EMVA 1288 の手順で、既知の値を仕込んだセンサから量子効率・ゲイン・暗雑音を取り戻す<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_emva1288_sensor" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: カメラを買わずにカメラを測る —— EMVA 1288 の手順で、既知の値を仕込んだセンサから量子効率・ゲイン・暗雑音を取り戻す"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_equipment_selection_map.py"><img src="view2026/thumbs/all/poc_equipment_selection_map.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_equipment_selection_map</code></a> 機材選びの事前試験: 照明 × カメラ × レンズの 60 通りで同じ傷を撮り、何 µm から見つかるかを揺れの幅つきで地図にする(MIL-HDBK-1823A)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_equipment_selection_map" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 機材選びの事前試験: 照明 × カメラ × レンズの 60 通りで同じ傷を撮り、何 µm から見つかるかを揺れの幅つきで地図にする(MIL-HDBK-1823A)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fabric_defect.py"><img src="view2026/thumbs/all/poc_fabric_defect.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_fabric_defect</code></a> 周期のある地に埋もれた欠陥(まとめた ROC が隠すもの)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_fabric_defect" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 周期のある地に埋もれた欠陥(まとめた ROC が隠すもの)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fourier_ptychography.py"><img src="view2026/thumbs/all/poc_fourier_ptychography.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_fourier_ptychography</code></a> フーリエ・タイコグラフィ(合成)―― 4 倍の対物で、単色の平行光で照らした 20 倍と同じ細かさと位相を、反復の位相回復で得る<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_fourier_ptychography" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: フーリエ・タイコグラフィ(合成)―― 4 倍の対物で、単色の平行光で照らした 20 倍と同じ細かさと位相を、反復の位相回復で得る"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_glyph_typo_detection.py"><img src="view2026/thumbs/all/poc_glyph_typo_detection.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_glyph_typo_detection</code></a> 画像の誤字を認識せずに見つけて直す(正しい文字列を入力で貰う)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_glyph_typo_detection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 画像の誤字を認識せずに見つけて直す(正しい文字列を入力で貰う)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_good_sample_variation_model.py"><img src="view2026/thumbs/all/poc_good_sample_variation_model.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_good_sample_variation_model</code></a> 良品を並べて「いつもと違う」を言う(良品統計の変動モデル、誤検出率の宣言つき、公開 VisA で採点)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_good_sample_variation_model" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 良品を並べて「いつもと違う」を言う(良品統計の変動モデル、誤検出率の宣言つき、公開 VisA で採点)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_grating_interferometry.py"><img src="view2026/thumbs/all/poc_grating_interferometry.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_grating_interferometry</code></a> 格子干渉計 ―― 吸収では見えない繊維の向き・微小な割れ・気孔を、縞の振幅(暗視野)で見る<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_grating_interferometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 格子干渉計 ―― 吸収では見えない繊維の向き・微小な割れ・気孔を、縞の振幅(暗視野)で見る"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_hdr_glossy_metal_inspection.py"><img src="view2026/thumbs/all/poc_hdr_glossy_metal_inspection.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_hdr_glossy_metal_inspection</code></a> 光沢のある金属部品の検査画像を HDR で作る(照り返しの中の傷と暗い所の傷を 1 枚に)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_hdr_glossy_metal_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光沢のある金属部品の検査画像を HDR で作る(照り返しの中の傷と暗い所の傷を 1 枚に)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_illumination_cone_vs_na.py"><img src="view2026/thumbs/all/poc_illumination_cone_vs_na.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_illumination_cone_vs_na</code></a> 照明の円錐と観察の NA(合成)―― 光の円錐の開き方を変えるだけで、同じ打痕・傷・ムラが消えたり出たりする<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_illumination_cone_vs_na" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 照明の円錐と観察の NA(合成)―― 光の円錐の開き方を変えるだけで、同じ打痕・傷・ムラが消えたり出たりする"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_industrial_oct.py"><img src="view2026/thumbs/all/poc_industrial_oct.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_industrial_oct</code></a> 工業用 OCT ―― 塗装・コート・多層フィルムの層厚と中の欠陥を、1 本の干渉スペクトルの FFT で深さ方向に見る<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_industrial_oct" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 工業用 OCT ―― 塗装・コート・多層フィルムの層厚と中の欠陥を、1 本の干渉スペクトルの FFT で深さ方向に見る"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_leak_localization.py"><img src="view2026/thumbs/all/poc_leak_localization.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_leak_localization</code></a> 音で漏水を位置決めする(音速を誤ると掘る場所がずれる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_leak_localization" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 音で漏水を位置決めする(音速を誤ると掘る場所がずれる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_machine_condition_fusion.py"><img src="view2026/thumbs/all/poc_machine_condition_fusion.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_machine_condition_fusion</code></a> 熱・振動・形状の総合診断(束ねても情報が増えない条件)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_machine_condition_fusion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 熱・振動・形状の総合診断(束ねても情報が増えない条件)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_matrix_code_reading.py"><img src="view2026/thumbs/all/poc_matrix_code_reading.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_matrix_code_reading</code></a> 2 値マトリクスコードの読取限界(何画素あれば読めるか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_matrix_code_reading" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 2 値マトリクスコードの読取限界(何画素あれば読めるか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_mixed_case_depalletizing.py"><img src="view2026/thumbs/all/poc_mixed_case_depalletizing.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_mixed_case_depalletizing</code></a> 混載デパレタイズ: 継ぎ目が詰まると深度の段差では分けられない —— 深度の V 字とカラーの溝の勝ち負けは天面の合わせ目の作りで入れ替わる(地図)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_mixed_case_depalletizing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 混載デパレタイズ: 継ぎ目が詰まると深度の段差では分けられない —— 深度の V 字とカラーの溝の勝ち負けは天面の合わせ目の作りで入れ替わる(地図)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_moire_screen.py"><img src="view2026/thumbs/all/poc_moire_screen.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_moire_screen</code></a> パネル検査のモアレは「本物のムラ」と区別できるか(打ち消しと窓長)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_moire_screen" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: パネル検査のモアレは「本物のムラ」と区別できるか(打ち消しと窓長)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_mt_hidden_fault.py"><img src="view2026/thumbs/all/poc_mt_hidden_fault.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_mt_hidden_fault</code></a> どのセンサーも正常値なのに設備は異常 —— MT 法が単変量 3σ の見逃しを拾う量<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_mt_hidden_fault" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: どのセンサーも正常値なのに設備は異常 —— MT 法が単変量 3σ の見逃しを拾う量"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_mueller_dofp_observability.py"><img src="view2026/thumbs/all/poc_mueller_dofp_observability.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_mueller_dofp_observability</code></a> 4方位偏光カメラの Mueller 可観測性<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_mueller_dofp_observability" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 4方位偏光カメラの Mueller 可観測性"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_patch_anomaly.py"><img src="view2026/thumbs/all/poc_patch_anomaly.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_patch_anomaly</code></a> 良品だけから学ぶパッチ特徴の異常検知(古典特徴の位置ごとの分布と記憶バンク、再現率を保証する閾値、公開データで採点)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_patch_anomaly" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 良品だけから学ぶパッチ特徴の異常検知(古典特徴の位置ごとの分布と記憶バンク、再現率を保証する閾値、公開データで採点)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_print_layer_inspection.py"><img src="view2026/thumbs/all/poc_print_layer_inspection.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_print_layer_inspection</code></a> 3D プリンタの層検査(形 → 層 → 経路 → 画像 の往復を自分で閉じ、仕込んだ欠陥を数字で捕まえる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_print_layer_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 3D プリンタの層検査(形 → 層 → 経路 → 画像 の往復を自分で閉じ、仕込んだ欠陥を数字で捕まえる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_print_registration.py"><img src="view2026/thumbs/all/poc_print_registration.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_print_registration</code></a> 印刷の版ずれを刷り上がりから測る(網点は格子なので答えが 1 つに決まらない)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_print_registration" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 印刷の版ずれを刷り上がりから測る(網点は格子なので答えが 1 つに決まらない)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_defect_floor.py"><img src="view2026/thumbs/all/poc_real_defect_floor.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_defect_floor</code></a> 薄い欠陥はどこまで見えるか(実写の地に真値を仕込んで検出限界を測る)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_defect_floor" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 薄い欠陥はどこまで見えるか(実写の地に真値を仕込んで検出限界を測る)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_texture_invariance.py"><img src="view2026/thumbs/all/poc_real_texture_invariance.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_texture_invariance</code></a> 実写テクスチャを回す(回転不変は等方な素材でだけ成り立つ)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_texture_invariance" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写テクスチャを回す(回転不変は等方な素材でだけ成り立つ)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_typewritten_ocr.py"><img src="view2026/thumbs/all/poc_real_typewritten_ocr.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_typewritten_ocr</code></a> 1943 年のタイプ打ちの報告(実スキャン)を古典 OCR で読む: 傾き・切り出し・4 種の分類器・辞書<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_typewritten_ocr" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 1943 年のタイプ打ちの報告(実スキャン)を古典 OCR で読む: 傾き・切り出し・4 種の分類器・辞書"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_recycling_sorting.py"><img src="view2026/thumbs/all/poc_recycling_sorting.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_recycling_sorting</code></a> 混合廃棄物の材質選別(消せる汚れと消せない汚れは代数で決まる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_recycling_sorting" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 混合廃棄物の材質選別(消せる汚れと消せない汚れは代数で決まる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sam_hybrid_bonding_voids.py"><img src="view2026/thumbs/all/poc_sam_hybrid_bonding_voids.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_sam_hybrid_bonding_voids</code></a> ハイブリッド接合のボイドは超音波の明るさでなく位相で見つける(SAM の C スキャン、周波数の取引、POD)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_sam_hybrid_bonding_voids" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ハイブリッド接合のボイドは超音波の明るさでなく位相で見つける(SAM の C スキャン、周波数の取引、POD)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_si_wafer_pl_defect_visibility.py"><img src="view2026/thumbs/all/poc_si_wafer_pl_defect_visibility.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_si_wafer_pl_defect_visibility</code></a> PL 像で細い溝はなぜ見えなくなるか(公開 Si ウェハ PL データで採点)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_si_wafer_pl_defect_visibility" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: PL 像で細い溝はなぜ見えなくなるか(公開 Si ウェハ PL データで採点)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_slanted_edge_sfr_limits.py"><img src="view2026/thumbs/all/poc_slanted_edge_sfr_limits.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_slanted_edge_sfr_limits</code></a> 斜めエッジ SFR の角度・ガンマ・雑音限界<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_slanted_edge_sfr_limits" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 斜めエッジ SFR の角度・ガンマ・雑音限界"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_solar_el_inspection.py"><img src="view2026/thumbs/all/poc_solar_el_inspection.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_solar_el_inspection</code></a> 太陽電池 EL 検査(暗い = 不活性ではない。種別ごとに測る)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_solar_el_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 太陽電池 EL 検査(暗い = 不活性ではない。種別ごとに測る)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_solder_fillet_aoi.py"><img src="view2026/thumbs/all/poc_solder_fillet_aoi.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_solder_fillet_aoi</code></a> はんだフィレットの AOI(3 リング照明は傾きの 3 段量子化器)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_solder_fillet_aoi" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: はんだフィレットの AOI(3 リング照明は傾きの 3 段量子化器)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_spc.py"><img src="view2026/thumbs/all/poc_spc.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_spc</code></a> 統計的工程管理を op の連鎖で(検査計測が管理下か・能力があるか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_spc" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 統計的工程管理を op の連鎖で(検査計測が管理下か・能力があるか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_surface_defect_classifiers.py"><img src="view2026/thumbs/all/poc_surface_defect_classifiers.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_surface_defect_classifiers</code></a> 描画した金属片の表面の欠陥(傷・打痕・汚れ)を学習した分類器で仕分け、知らない欠陥は「分からない」と言わせる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_surface_defect_classifiers" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 描画した金属片の表面の欠陥(傷・打痕・汚れ)を学習した分類器で仕分け、知らない欠陥は「分からない」と言わせる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_symbol_lot_ocr.py"><img src="view2026/thumbs/all/poc_symbol_lot_ocr.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_symbol_lot_ocr</code></a> ロット番号の CIJ 印字を古典 OCR で読む: 可読性の POD と誤読の数え方<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_symbol_lot_ocr" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ロット番号の CIJ 印字を古典 OCR で読む: 可読性の POD と誤読の数え方"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_symbol_package_1d.py"><img src="view2026/thumbs/all/poc_symbol_package_1d.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_symbol_package_1d</code></a> 包装の 1-D バーコード: 読める / 品質が良い / どこまでぼけても読めるか(POD)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_symbol_package_1d" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 包装の 1-D バーコード: 読める / 品質が良い / どこまでぼけても読めるか(POD)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_symbol_part_dpm.py"><img src="view2026/thumbs/all/poc_symbol_part_dpm.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_symbol_part_dpm</code></a> 部品の DPM Data Matrix とラベルの QR: 等級の閉形式と読める限界の POD<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_symbol_part_dpm" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 部品の DPM Data Matrix とラベルの QR: 等級の閉形式と読める限界の POD"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_symmetry_self_reference_inspection.py"><img src="view2026/thumbs/all/poc_symmetry_self_reference_inspection.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_symmetry_self_reference_inspection</code></a> 2-D対称性の自己参照検査(正解画像なしで欠陥だけを残す)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_symmetry_self_reference_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 2-D対称性の自己参照検査(正解画像なしで欠陥だけを残す)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tdi_linescan.py"><img src="view2026/thumbs/all/poc_tdi_linescan.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_tdi_linescan</code></a> TDI(時間遅延積分) ラインスキャンとラインスキャン用レンズ(合成)―― 段数で欠陥が見え、同期がずれると流れ、C マウントの流用では長いセンサの端が消える<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_tdi_linescan" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: TDI(時間遅延積分) ラインスキャンとラインスキャン用レンズ(合成)―― 段数で欠陥が見え、同期がずれると流れ、C マウントの流用では長いセンサの端が消える"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_text_region_truth.py"><img src="view2026/thumbs/all/poc_text_region_truth.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_text_region_truth</code></a> 文字はどこにあるか、を学習なしで —— 描いた文字の矩形を真値にストローク幅の検出器を採点する<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_text_region_truth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 文字はどこにあるか、を学習なしで —— 描いた文字の矩形を真値にストローク幅の検出器を採点する"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_thermal_drift_metrology.py"><img src="view2026/thumbs/all/poc_thermal_drift_metrology.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_thermal_drift_metrology</code></a> カメラの熱ドリフトが寸法計測に効く量(分離できるのは歪みがあるから)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_thermal_drift_metrology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: カメラの熱ドリフトが寸法計測に効く量(分離できるのは歪みがあるから)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_thermal_radiometry.py"><img src="view2026/thumbs/all/poc_thermal_radiometry.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_thermal_radiometry</code></a> 熱画像は温度画像ではない(放射率と反射と、足し算にならない不確かさ)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_thermal_radiometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 熱画像は温度画像ではない(放射率と反射と、足し算にならない不確かさ)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_thermography_ndt.py"><img src="view2026/thumbs/all/poc_thermography_ndt.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_thermography_ndt</code></a> パルスサーモグラフィ(『測れない欠陥』の正体が時間窓だった)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_thermography_ndt" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: パルスサーモグラフィ(『測れない欠陥』の正体が時間窓だった)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_threshold_transfer_after_normalization.py"><img src="view2026/thumbs/all/poc_threshold_transfer_after_normalization.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_threshold_transfer_after_normalization</code></a> 先に正規化すると、しきい値を別の照明・材質へ移せる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_threshold_transfer_after_normalization" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 先に正規化すると、しきい値を別の照明・材質へ移せる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_veiling_glare.py"><img src="view2026/thumbs/all/poc_veiling_glare.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_veiling_glare</code></a> 迷光がコントラスト計測を壊す(MTF 合格・黒レベル不合格を同じレンズで作る)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_veiling_glare" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 迷光がコントラスト計測を壊す(MTF 合格・黒レベル不合格を同じレンズで作る)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_virtual_sem_kv_cd_bse.py"><img src="view2026/thumbs/all/poc_virtual_sem_kv_cd_bse.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_virtual_sem_kv_cd_bse</code></a> 仮想 SEM: 加速電圧で像も測れる線幅も変わる(電子と固体のモンテカルロ。反射電子の量などは実測値で採点、線幅は模型の中)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_virtual_sem_kv_cd_bse" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 仮想 SEM: 加速電圧で像も測れる線幅も変わる(電子と固体のモンテカルロ。反射電子の量などは実測値で採点、線幅は模型の中)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_wavefront_aberration_limits.py"><img src="view2026/thumbs/all/poc_wavefront_aberration_limits.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_wavefront_aberration_limits</code></a> 波面収差ごとの Maréchal 近似の破綻境界<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_wavefront_aberration_limits" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 波面収差ごとの Maréchal 近似の破綻境界"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_web_roll_periodicity.py"><img src="view2026/thumbs/all/poc_web_roll_periodicity.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_web_roll_periodicity</code></a> 搬送ロールの傷を周期から名指しする(崖に着く前に何も言えなくなる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_web_roll_periodicity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 搬送ロールの傷を周期から名指しする(崖に着く前に何も言えなくなる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_weld_bead_profile.py"><img src="view2026/thumbs/all/poc_weld_bead_profile.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_weld_bead_profile</code></a> レーザー三角測量の断面から溶接ビードを測る(測れなかったところを 0 と書く罪)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_weld_bead_profile" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: レーザー三角測量の断面から溶接ビードを測る(測れなかったところを 0 と書く罪)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_weld_bead_scan_angle.py"><img src="view2026/thumbs/all/poc_weld_bead_scan_angle.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_weld_bead_scan_angle</code></a> 光切断で溶接ビードを走査する(分解能と遮蔽は同じノブの表裏)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_weld_bead_scan_angle" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光切断で溶接ビードを走査する(分解能と遮蔽は同じノブの表裏)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_weld_radiograph_porosity.py"><img src="view2026/thumbs/all/poc_weld_radiograph_porosity.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_weld_radiograph_porosity</code></a> 溶接 X 線透過像の気孔検出と等級(等級を 1 段間違える割合)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_weld_radiograph_porosity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 溶接 X 線透過像の気孔検出と等級(等級を 1 段間違える割合)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>寸法・形状計測</b> (62)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_aoi_ct_traceability.py"><img src="view2026/thumbs/all/poc_aoi_ct_traceability.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_aoi_ct_traceability</code></a> 全数の表面像と抜き取り断層像を同じ接合部へ結ぶ<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_aoi_ct_traceability" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 全数の表面像と抜き取り断層像を同じ接合部へ結ぶ"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_asbuilt_wall_deviation.py"><img src="view2026/thumbs/all/poc_asbuilt_wall_deviation.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_asbuilt_wall_deviation</code></a> 竣工した部屋の壁を測る(外接直方体は寸法でなく部屋の向きを測っている)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_asbuilt_wall_deviation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 竣工した部屋の壁を測る(外接直方体は寸法でなく部屋の向きを測っている)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_attention_identities.py"><img src="view2026/thumbs/all/poc_attention_identities.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_attention_identities</code></a> 速くする工夫は、全部おなじ数の別の括り方だった —— 注意機構を恒等式で採点する<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_attention_identities" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 速くする工夫は、全部おなじ数の別の括り方だった —— 注意機構を恒等式で採点する"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_battery_electrode_breathing.py"><img src="view2026/thumbs/all/poc_battery_electrode_breathing.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_battery_electrode_breathing</code></a> 電極の呼吸を µm で測る(サブピクセルなら何でもよいわけではない)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_battery_electrode_breathing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 電極の呼吸を µm で測る(サブピクセルなら何でもよいわけではない)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bilateral_asymmetry.py"><img src="view2026/thumbs/all/poc_bilateral_asymmetry.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_bilateral_asymmetry</code></a> 左右非対称性の定量(対称面そのものが変形に引きずられる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_bilateral_asymmetry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 左右非対称性の定量(対称面そのものが変形に引きずられる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_chromatic_confocal.py"><img src="view2026/thumbs/all/poc_chromatic_confocal.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_chromatic_confocal</code></a> クロマティック共焦点変位センサ ―― 硝材の分散で「虹のものさし」を作り、戻ってきた色で高さを読む<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_chromatic_confocal" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: クロマティック共焦点変位センサ ―― 硝材の分散で「虹のものさし」を作り、戻ってきた色で高さを読む"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_compendial_particle_microscopy.py"><img src="view2026/thumbs/all/poc_compendial_particle_microscopy.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_compendial_particle_microscopy</code></a> 薬学向け顕微鏡粒径 ―― 端と重なりを黙って1粒にせず、3基準と校正来歴を残す<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_compendial_particle_microscopy" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 薬学向け顕微鏡粒径 ―― 端と重なりを黙って1粒にせず、3基準と校正来歴を残す"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dic_strain.py"><img src="view2026/thumbs/all/poc_dic_strain.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_dic_strain</code></a> DIC ひずみ計測(2 度の回転が 600 µε の嘘のひずみを作る)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_dic_strain" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: DIC ひずみ計測(2 度の回転が 600 µε の嘘のひずみを作る)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_die_tilt_tsv_overlay.py"><img src="view2026/thumbs/all/poc_die_tilt_tsv_overlay.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_die_tilt_tsv_overlay</code></a> ダイの傾きと TSV の位置ずれ(同じ 1 つの CT から。傾きは回転まで偽装する)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_die_tilt_tsv_overlay" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ダイの傾きと TSV の位置ずれ(同じ 1 つの CT から。傾きは回転まで偽装する)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dimensional_inspection.py"><img src="view2026/thumbs/all/poc_dimensional_inspection.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_dimensional_inspection</code></a> 部品の寸法検査(サブピクセル計測と、埋もれていた実装の実地評価)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_dimensional_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 部品の寸法検査(サブピクセル計測と、埋もれていた実装の実地評価)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dose_uniformity_from_grinding.py"><img src="view2026/thumbs/all/poc_dose_uniformity_from_grinding.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_dose_uniformity_from_grinding</code></a> 何分すり潰せば 1 回分の薬の量が揃うか —— 粒径から含量のばらつきを閉形式と Monte Carlo で、粉砕則で必要な時間を逆算<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_dose_uniformity_from_grinding" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 何分すり潰せば 1 回分の薬の量が揃うか —— 粒径から含量のばらつきを閉形式と Monte Carlo で、粉砕則で必要な時間を逆算"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fiber_orientation.py"><img src="view2026/thumbs/all/poc_fiber_orientation.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_fiber_orientation</code></a> 繊維の配向分布(角度は 180 度周期。素朴に平均すると 90 度ずれる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_fiber_orientation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 繊維の配向分布(角度は 180 度周期。素朴に平均すると 90 度ずれる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_food_cutting_measure.py"><img src="view2026/thumbs/all/poc_food_cutting_measure.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_food_cutting_measure</code></a> 食材の切断を画像で測る —— 刃の追跡・切片の厚み・切断面の粗さ・手首のたわみからの切断力、真値は閉形式と MuJoCo<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_food_cutting_measure" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 食材の切断を画像で測る —— 刃の追跡・切片の厚み・切断面の粗さ・手首のたわみからの切断力、真値は閉形式と MuJoCo"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_gear_tooth_metrology.py"><img src="view2026/thumbs/all/poc_gear_tooth_metrology.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_gear_tooth_metrology</code></a> 歯車の歯形(偏心は 1 次、歯は z 次。歯が 1 枚欠けると両方が混ざる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_gear_tooth_metrology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 歯車の歯形(偏心は 1 次、歯は z 次。歯が 1 枚欠けると両方が混ざる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_granular_heap_repose.py"><img src="view2026/thumbs/all/poc_granular_heap_repose.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_granular_heap_repose</code></a> 粉体の山を画像で測る —— 安息角・体積・質量・流動性・排出率を規則だけで、真値は閉形式・公表値・MuJoCo<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_granular_heap_repose" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粉体の山を画像で測る —— 安息角・体積・質量・流動性・排出率を規則だけで、真値は閉形式・公表値・MuJoCo"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_interferometry_step.py"><img src="view2026/thumbs/all/poc_interferometry_step.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_interferometry_step</code></a> 面を走査する白色干渉計<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_interferometry_step" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 面を走査する白色干渉計"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_interreflection_fringe_error.py"><img src="view2026/thumbs/all/poc_interreflection_fringe_error.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_interreflection_fringe_error</code></a> 白い溝でも縞投影は外れる(相互反射を直接光と分け、誤差を撮る前に予測し、マイクロ位相シフトで消す)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_interreflection_fringe_error" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 白い溝でも縞投影は外れる(相互反射を直接光と分け、誤差を撮る前に予測し、マイクロ位相シフトで消す)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_itof_multifreq.py"><img src="view2026/thumbs/all/poc_itof_multifreq.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_itof_multifreq</code></a> 間接 ToF の多周波アンラップ ―― 周波数を上げるほど細かく測れるが、折り返し・多重反射・縁の混合・高調波で壊れる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_itof_multifreq" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 間接 ToF の多周波アンラップ ―― 周波数を上げるほど細かく測れるが、折り返し・多重反射・縁の混合・高調波で壊れる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_knife_tactile_toughness.py"><img src="view2026/thumbs/all/poc_knife_tactile_toughness.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_knife_tactile_toughness</code></a> 包丁を指先の視触覚だけで持って切る —— 手首の力センサなしに靱性と刃の当たり位置を読み、持てる柄の長さの限界を出す<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_knife_tactile_toughness" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 包丁を指先の視触覚だけで持って切る —— 手首の力センサなしに靱性と刃の当たり位置を読み、持てる柄の長さの限界を出す"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_laser_line_speckle_floor.py"><img src="view2026/thumbs/all/poc_laser_line_speckle_floor.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_laser_line_speckle_floor</code></a> レーザー光切断の誤差の床はスペックルが決める(平均しても消えない、推定器の順位も入れ替わる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_laser_line_speckle_floor" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: レーザー光切断の誤差の床はスペックルが決める(平均しても消えない、推定器の順位も入れ替わる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_light_section_step_weld_floor.py"><img src="view2026/thumbs/all/poc_light_section_step_weld_floor.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_light_section_step_weld_floor</code></a> 光切断で段差と溶接ビードの高さを測り、不確かさの床を付ける(光面の校正 → 走査 → スペックルの床 → GUM)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_light_section_step_weld_floor" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光切断で段差と溶接ビードの高さを測り、不確かさの床を付ける(光面の校正 → 走査 → スペックルの床 → GUM)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lockin_imaging.py"><img src="view2026/thumbs/all/poc_lockin_imaging.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_lockin_imaging</code></a> 画素ごとの直交復調(ロックイン)―― 多重極リングの法線・符号化間歇照明の昼間化・ロックイン・サーモグラフィを、閉形式と Rice の位相分布で採点<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_lockin_imaging" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 画素ごとの直交復調(ロックイン)―― 多重極リングの法線・符号化間歇照明の昼間化・ロックイン・サーモグラフィを、閉形式と Rice の位相分布で採点"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_measurement_system_analysis.py"><img src="view2026/thumbs/all/poc_measurement_system_analysis.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_measurement_system_analysis</code></a> その数字のうち、いくつが測り方のものか(ゲージ R&amp;R と測定の不確かさ)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_measurement_system_analysis" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: その数字のうち、いくつが測り方のものか(ゲージ R&amp;R と測定の不確かさ)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_metal_grain_size.py"><img src="view2026/thumbs/all/poc_metal_grain_size.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_metal_grain_size</code></a> 結晶粒度 G(面積法と切片法は別の崖で落ちる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_metal_grain_size" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 結晶粒度 G(面積法と切片法は別の崖で落ちる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_moire_alignment.py"><img src="view2026/thumbs/all/poc_moire_alignment.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_moire_alignment</code></a> モアレで位置合わせ ―― 見えない 2 µm の格子 2 枚を重ねると、1 nm のずれが縞の位相で読める<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_moire_alignment" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: モアレで位置合わせ ―― 見えない 2 µm の格子 2 枚を重ねると、1 nm のずれが縞の位相で読める"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_multibeam_bathymetry.py"><img src="view2026/thumbs/all/poc_multibeam_bathymetry.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_multibeam_bathymetry</code></a> 多ビーム測深(音速を取り違えると外側ビームだけが壊れる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_multibeam_bathymetry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 多ビーム測深(音速を取り違えると外側ビームだけが壊れる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_noncoaxial_optics.py"><img src="view2026/thumbs/all/poc_noncoaxial_optics.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_noncoaxial_optics</code></a> 非共軸の光学系 ―― 同軸落射の半透鏡が鏡面の部品に偽の欠陥を写し、膜と傾きで消す。折り返しで装置を小さくする<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_noncoaxial_optics" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 非共軸の光学系 ―― 同軸落射の半透鏡が鏡面の部品に偽の欠陥を写し、膜と傾きで消す。折り返しで装置を小さくする"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py"><img src="view2026/thumbs/all/poc_optics_drawings.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_optics_drawings</code></a> 光学系の図面 ―― 計算した処方から、レンズ断面図・装置の設置図・単レンズの製作図を SVG / DXF で<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_optics_drawings" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光学系の図面 ―― 計算した処方から、レンズ断面図・装置の設置図・単レンズの製作図を SVG / DXF で"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_particle_sizing.py"><img src="view2026/thumbs/all/poc_particle_sizing.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_particle_sizing</code></a> 粒度分布(D50 が合う点は「正確」ではなく打ち消し)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_particle_sizing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粒度分布(D50 が合う点は「正確」ではなく打ち消し)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_phase_measuring_deflectometry.py"><img src="view2026/thumbs/all/poc_phase_measuring_deflectometry.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_phase_measuring_deflectometry</code></a> 写真では見えない µm の凹みを、画面に映した縞の鏡像で見つける(位相計測デフレクトメトリ)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_phase_measuring_deflectometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 写真では見えない µm の凹みを、画面に映した縞の鏡像で見つける(位相計測デフレクトメトリ)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_photoelasticity.py"><img src="view2026/thumbs/all/poc_photoelasticity.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_photoelasticity</code></a> 光弾性(縞から応力。外れるのは巻きより符号)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_photoelasticity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光弾性(縞から応力。外れるのは巻きより符号)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pocket_interreflection.py"><img src="view2026/thumbs/all/poc_pocket_interreflection.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_pocket_interreflection</code></a> 加工ポケットの相互反射を収束まで数える ―― 直接光だけのモデルは「反射率 1.32」で合い、収束解は真値に戻る<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_pocket_interreflection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 加工ポケットの相互反射を収束まで数える ―― 直接光だけのモデルは「反射率 1.32」で合い、収束解は真値に戻る"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pod_lighting.py"><img src="view2026/thumbs/all/poc_pod_lighting.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_pod_lighting</code></a> 「解像度の式」は見つかる大きさを教えない(照明ごとの検出確率、MIL-HDBK-1823A)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_pod_lighting" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 「解像度の式」は見つかる大きさを教えない(照明ごとの検出確率、MIL-HDBK-1823A)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_polish_wipe_measure.py"><img src="view2026/thumbs/all/poc_polish_wipe_measure.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_polish_wipe_measure</code></a> 研削・研磨・拭き取りを画像で測る —— 削れた深さ・拭けた帯の幅・面積を Preston の式と接触圧の閉形式と MuJoCo で<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_polish_wipe_measure" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 研削・研磨・拭き取りを画像で測る —— 削れた深さ・拭けた帯の幅・面積を Preston の式と接触圧の閉形式と MuJoCo で"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_powder_grinding_ae.py"><img src="view2026/thumbs/all/poc_powder_grinding_ae.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_powder_grinding_ae</code></a> 乳鉢の粉砕を測る —— 粒度分布の D50、粉砕則、独立 3 回のばらつき、AE の帯域電力。真値は公開されたレーザー回折の実測<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_powder_grinding_ae" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 乳鉢の粉砕を測る —— 粒度分布の D50、粉砕則、独立 3 回のばらつき、AE の帯域電力。真値は公開されたレーザー回折の実測"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_powder_scoop_pour.py"><img src="view2026/thumbs/all/poc_powder_scoop_pour.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_powder_scoop_pour</code></a> 粉体のすくいと注ぎを画像で測る —— すくった量を側面像の輪郭から、注ぎの流量を流れの幅と速さから、真値は閉形式と MuJoCo の球<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_powder_scoop_pour" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粉体のすくいと注ぎを画像で測る —— すくった量を側面像の輪郭から、注ぎの流量を流れの幅と速さから、真値は閉形式と MuJoCo の球"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pxrd_phase_peel.py"><img src="view2026/thumbs/all/poc_pxrd_phase_peel.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_pxrd_phase_peel</code></a> 粉末 X 線回折の 2-D 検出器像から相を 1 つずつ剥がす —— 較正・方位積分・NNLS・残差の未知相。真値は NIST SRM 640g と COD<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_pxrd_phase_peel" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粉末 X 線回折の 2-D 検出器像から相を 1 つずつ剥がす —— 較正・方位積分・NNLS・残差の未知相。真値は NIST SRM 640g と COD"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_rail_corrugation.py"><img src="view2026/thumbs/all/poc_rail_corrugation.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_rail_corrugation</code></a> レールの波状摩耗を弦で測る(伝達関数が 0 になる波長は 0 mm と出る)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_rail_corrugation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: レールの波状摩耗を弦で測る(伝達関数が 0 になる波長は 0 mm と出る)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_coin_metrology.py"><img src="view2026/thumbs/all/poc_real_coin_metrology.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_coin_metrology</code></a> 実写のコインを数えて測る(答えは合っているが余裕は 0.05)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_coin_metrology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写のコインを数えて測る(答えは合っているが余裕は 0.05)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_file_formats.py"><img src="view2026/thumbs/all/poc_real_file_formats.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_file_formats</code></a> 実物の科学データファイルを 5 形式読み、外の読み手と公表値で採点する(FITS・NIfTI・MRC・OME-TIFF・E57)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_file_formats" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実物の科学データファイルを 5 形式読み、外の読み手と公表値で採点する(FITS・NIfTI・MRC・OME-TIFF・E57)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_grain_skiz.py"><img src="view2026/thumbs/all/poc_real_grain_skiz.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_grain_skiz</code></a> 実写の金属組織で影響圏の骨格(SKIZ)から粒界を引き、粒の大きさを専門家の手描きと比べる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_grain_skiz" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写の金属組織で影響圏の骨格(SKIZ)から粒界を引き、粒の大きさを専門家の手描きと比べる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_sem_metal_layer.py"><img src="view2026/thumbs/all/poc_real_sem_metal_layer.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_sem_metal_layer</code></a> 実物 IC の metal-2 SEM 像で配線幅とビアを測り、仮想 SEM の縁補正が実機で効くか確かめる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_sem_metal_layer" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実物 IC の metal-2 SEM 像で配線幅とビアを測り、仮想 SEM の縁補正が実機で効くか確かめる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_residue_crt.py"><img src="view2026/thumbs/all/poc_residue_crt.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_residue_crt</code></a> 1 つずつでは決まらない角度と変位を、周期の違う位相を束ねて決める —— 中国剰余定理を画像に<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_residue_crt" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 1 つずつでは決まらない角度と変位を、周期の違う位相を束ねて決める —— 中国剰余定理を画像に"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_robust_profile_filter.py"><img src="view2026/thumbs/all/poc_robust_profile_filter.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_robust_profile_filter</code></a> 深い傷は平均線を凹ませる —— ロバストなガウス・スプラインフィルタは何割の汚染まで耐えるか<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_robust_profile_filter" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 深い傷は平均線を凹ませる —— ロバストなガウス・スプラインフィルタは何割の汚染まで耐えるか"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_screw_thread_metrology.py"><img src="view2026/thumbs/all/poc_screw_thread_metrology.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_screw_thread_metrology</code></a> ねじのピッチ・フランク角・有効径(傾きは左右フランクに逆符号)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_screw_thread_metrology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ねじのピッチ・フランク角・有効径(傾きは左右フランクに逆符号)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sem_tem_same_particle.py"><img src="view2026/thumbs/all/poc_sem_tem_same_particle.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_sem_tem_same_particle</code></a> 同じ粒子を走査像と透過像で測り、二つの寸法偏りを共通真値で比べる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_sem_tem_same_particle" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 同じ粒子を走査像と透過像で測り、二つの寸法偏りを共通真値で比べる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sem_wafer_defect_edge_bias.py"><img src="view2026/thumbs/all/poc_sem_wafer_defect_edge_bias.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_sem_wafer_defect_edge_bias</code></a> SEM の明るい縁が寸法をどれだけ太らせるか(公開ウェハ欠陥データで採点)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_sem_wafer_defect_edge_bias" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: SEM の明るい縁が寸法をどれだけ太らせるか(公開ウェハ欠陥データで採点)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_shape_from_polarization.py"><img src="view2026/thumbs/all/poc_shape_from_polarization.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_shape_from_polarization</code></a> 黒光沢とガラスの形を偏光で測る(陰影が無くても、偏光は傾きを覚えている)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_shape_from_polarization" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 黒光沢とガラスの形を偏光で測る(陰影が無くても、偏光は傾きを覚えている)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_simcal_telecentric.py"><img src="view2026/thumbs/all/poc_simcal_telecentric.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_simcal_telecentric</code></a> テレセンの実画像から撮像模型の係数を合わせる ―― 倍率は論文と合い、入射瞳は「1 m より遠い」までしか言えない<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_simcal_telecentric" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: テレセンの実画像から撮像模型の係数を合わせる ―― 倍率は論文と合い、入射瞳は「1 m より遠い」までしか言えない"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_spectrometer_illumination.py"><img src="view2026/thumbs/all/poc_spectrometer_illumination.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_spectrometer_illumination</code></a> 分光器と照明系 ―― 帯域の幅はスリットと格子のどこから来るか、光源の模様は視野に写るか<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_spectrometer_illumination" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 分光器と照明系 ―― 帯域の幅はスリットと格子のどこから来るか、光源の模様は視野に写るか"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_stockpile_volume.py"><img src="view2026/thumbs/all/poc_stockpile_volume.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_stockpile_volume</code></a> 堆積物の在庫量(誰も測っていない山の下の地面が答えを決める)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_stockpile_volume" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 堆積物の在庫量(誰も測っていない山の下の地面が答えを決める)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_strain_history.py"><img src="view2026/thumbs/all/poc_strain_history.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_strain_history</code></a> クリープ試験のひずみ履歴(累積か直接か。交点は時間軸には無かった)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_strain_history" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: クリープ試験のひずみ履歴(累積か直接か。交点は時間軸には無かった)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_surface_roughness.py"><img src="view2026/thumbs/all/poc_surface_roughness.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_surface_roughness</code></a> 表面粗さ(同じデータで Sa は合格・Sz は不合格になる標本間隔がある)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_surface_roughness" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 表面粗さ(同じデータで Sa は合格・Sz は不合格になる標本間隔がある)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tacdome_large_deformation.py"><img src="view2026/thumbs/all/poc_tacdome_large_deformation.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_tacdome_large_deformation</code></a> ドーム状の柔らかい指先を平らな物に押す —— 大変形のスケーリング則を門に、Hertz がどの押し込みで何 % 外れるか<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_tacdome_large_deformation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ドーム状の柔らかい指先を平らな物に押す —— 大変形のスケーリング則を門に、Hertz がどの押し込みで何 % 外れるか"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tacsim_elastic_membrane.py"><img src="view2026/thumbs/all/poc_tacsim_elastic_membrane.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_tacsim_elastic_membrane</code></a> 視触覚センサ(弾性膜 + カメラ)の合成と逆算 —— Hertz 接触とフォトメトリックステレオの閉形式を門に、球の押し込みから力を読む<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_tacsim_elastic_membrane" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 視触覚センサ(弾性膜 + カメラ)の合成と逆算 —— Hertz 接触とフォトメトリックステレオの閉形式を門に、球の押し込みから力を読む"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tacsim_marker_shear.py"><img src="view2026/thumbs/all/poc_tacsim_marker_shear.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_tacsim_marker_shear</code></a> 視触覚センサのマーカー配列からせん断場・固着/滑り・接線力を読む —— Cattaneo–Mindlin の閉形式と有限要素の節点変位を門に<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_tacsim_marker_shear" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 視触覚センサのマーカー配列からせん断場・固着/滑り・接線力を読む —— Cattaneo–Mindlin の閉形式と有限要素の節点変位を門に"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tactile_dipole_torque.py"><img src="view2026/thumbs/all/poc_tactile_dipole_torque.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_tactile_dipole_torque</code></a> 視触覚センサのマーカー場から「触覚双極子」で把持内の傾き・ねじりトルクを読む —— Gauss の法則が半空間で恒等式になることを門に<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_tactile_dipole_torque" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 視触覚センサのマーカー場から「触覚双極子」で把持内の傾き・ねじりトルクを読む —— Gauss の法則が半空間で恒等式になることを門に"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_telecentric_metrology.py"><img src="view2026/thumbs/all/poc_telecentric_metrology.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_telecentric_metrology</code></a> テレセントリックレンズと寸法計測 ―― 同じレンズの絞りを動かすだけで、高さで変わる倍率が消える<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_telecentric_metrology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: テレセントリックレンズと寸法計測 ―― 同じレンズの絞りを動かすだけで、高さで変わる倍率が消える"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tem_ctf_thon_rings.py"><img src="view2026/thumbs/all/poc_tem_ctf_thon_rings.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_tem_ctf_thon_rings</code></a> 仮想の透過電子顕微鏡 ―― 焦点を振ると Thon リングが動き、細部が反転し、実写の写真から焦点外れを当てる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_tem_ctf_thon_rings" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 仮想の透過電子顕微鏡 ―― 焦点を振ると Thon リングが動き、細部が反転し、実写の写真から焦点外れを当てる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_vial_particle_pod.py"><img src="view2026/thumbs/all/poc_vial_particle_pod.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_vial_particle_pod</code></a> 回転停止後のバイアル異物検査 ―― 照明・コントラスト別の粒子 POD を独立 holdout で測る<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_vial_particle_pod" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 回転停止後のバイアル異物検査 ―― 照明・コントラスト別の粒子 POD を独立 holdout で測る"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_virtual_acceptance_3d.py"><img src="view2026/thumbs/all/poc_virtual_acceptance_3d.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_virtual_acceptance_3d</code></a> 買う前に受入試験をかける ―― 光学式 3D センサの仮想受入試験(VDI/VDE 2634 Part 2 の考え方)と誤差の予算<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_virtual_acceptance_3d" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 買う前に受入試験をかける ―― 光学式 3D センサの仮想受入試験(VDI/VDE 2634 Part 2 の考え方)と誤差の予算"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_zernike_aberrations.py"><img src="view2026/thumbs/all/poc_zernike_aberrations.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_zernike_aberrations</code></a> 収差の絵は、絵のまま採点できる —— ゼルニケ多項式と点像<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_zernike_aberrations" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 収差の絵は、絵のまま採点できる —— ゼルニケ多項式と点像"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>3-D 形状</b> (22)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_3d_sensor_modalities.py"><img src="view2026/thumbs/all/poc_3d_sensor_modalities.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_3d_sensor_modalities</code></a> 同じ部品を 3-D センサの 5 方式(ステレオ・縞投影・間接 ToF・光切断・照度差ステレオ)で測るシミュレーションで、材質ごとにどこで壊れるかを共通の物差しで数える<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_3d_sensor_modalities" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 同じ部品を 3-D センサの 5 方式(ステレオ・縞投影・間接 ToF・光切断・照度差ステレオ)で測るシミュレーションで、材質ごとにどこで壊れるかを共通の物差しで数える"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_battery_ct_degradation.py"><img src="view2026/thumbs/all/poc_battery_ct_degradation.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_battery_ct_degradation</code></a> 電池セルの内部劣化を CT で測る(膨れの何割が外から見えるか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_battery_ct_degradation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 電池セルの内部劣化を CT で測る(膨れの何割が外から見えるか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bev_sensor_fusion.py"><img src="view2026/thumbs/all/poc_bev_sensor_fusion.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_bev_sensor_fusion</code></a> 鳥瞰図への多センサ融合(px で合格の校正が、遠くでは長さになる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_bev_sensor_fusion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 鳥瞰図への多センサ融合(px で合格の校正が、遠くでは長さになる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bga_ball_type_roundtrip.py"><img src="view2026/thumbs/all/poc_bga_ball_type_roundtrip.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_bga_ball_type_roundtrip</code></a> BGA の半田ボールを画像 → 点 → 点群 → 体積 → メッシュ / グラフと渡して戻す(型を変えても保たれる量)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_bga_ball_type_roundtrip" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: BGA の半田ボールを画像 → 点 → 点群 → 体積 → メッシュ / グラフと渡して戻す(型を変えても保たれる量)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_cad_scan_deviation.py"><img src="view2026/thumbs/all/poc_cad_scan_deviation.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_cad_scan_deviation</code></a> CAD と実測点群の差分検査(合わせた分だけ欠陥が消え、無い所にへこみが出る)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_cad_scan_deviation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: CAD と実測点群の差分検査(合わせた分だけ欠陥が消え、無い所にへこみが出る)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_crop_phenotyping.py"><img src="view2026/thumbs/all/poc_crop_phenotyping.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_crop_phenotyping</code></a> 作物の葉面積を上から測る(葉が重なると投影が畳む)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_crop_phenotyping" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 作物の葉面積を上から測る(葉が重なると投影が畳む)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ct_void_morphology.py"><img src="view2026/thumbs/all/poc_ct_void_morphology.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_ct_void_morphology</code></a> X 線 CT のボイド形態(合否 1 個の数字は、寿命に効く形に盲目)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_ct_void_morphology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: X 線 CT のボイド形態(合否 1 個の数字は、寿命に効く形に盲目)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dfm_thickness_overhang.py"><img src="view2026/thumbs/all/poc_dfm_thickness_overhang.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_dfm_thickness_overhang</code></a> 造形しやすさを形から測る(しきい値に貼りついた面と、丸めで飛ぶ判定)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_dfm_thickness_overhang" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 造形しやすさを形から測る(しきい値に貼りついた面と、丸めで飛ぶ判定)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_endless_zoom_and_turning_solids.py"><img src="view2026/thumbs/all/poc_endless_zoom_and_turning_solids.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_endless_zoom_and_turning_solids</code></a> 無限に寄り続ける絵と、回り続ける立体<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_endless_zoom_and_turning_solids" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 無限に寄り続ける絵と、回り続ける立体"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_four_dimensions_by_three_d_tools.py"><img src="view2026/thumbs/all/poc_four_dimensions_by_three_d_tools.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_four_dimensions_by_three_d_tools</code></a> 4 次元の主張を、3 次元の平凡な op で採点する<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_four_dimensions_by_three_d_tools" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 4 次元の主張を、3 次元の平凡な op で採点する"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lidar_terrain_change.py"><img src="view2026/thumbs/all/poc_lidar_terrain_change.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_lidar_terrain_change</code></a> 斜面の土量を測る(縦に引くか法線で測るか、そして合わせすぎの罠)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_lidar_terrain_change" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 斜面の土量を測る(縦に引くか法線で測るか、そして合わせすぎの罠)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_livestock_body_volume.py"><img src="view2026/thumbs/all/poc_livestock_body_volume.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_livestock_body_volume</code></a> 家畜の体積計測(視体積交差は上界。凹みはカメラを増やしても埋まらない)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_livestock_body_volume" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 家畜の体積計測(視体積交差は上界。凹みはカメラを増やしても埋まらない)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_mesh_quality_repair.py"><img src="view2026/thumbs/all/poc_mesh_quality_repair.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_mesh_quality_repair</code></a> メッシュの健全性診断と修復(直した分だけ欠陥は消え、量は戻らない)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_mesh_quality_repair" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: メッシュの健全性診断と修復(直した分だけ欠陥は消え、量は戻らない)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pallet_load_utilization.py"><img src="view2026/thumbs/all/poc_pallet_load_utilization.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_pallet_load_utilization</code></a> パレットの積載率(1 つの数字が隙間とはみ出しを同じ値にする)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_pallet_load_utilization" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: パレットの積載率(1 つの数字が隙間とはみ出しを同じ値にする)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pipe_wall_loss.py"><img src="view2026/thumbs/all/poc_pipe_wall_loss.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_pipe_wall_loss</code></a> 配管内面の減肉を展開図で測る(軸ずれと管底腐食は同じ 1 周期に居る)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_pipe_wall_loss" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 配管内面の減肉を展開図で測る(軸ずれと管底腐食は同じ 1 周期に居る)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_plateau_venue_lod2.py"><img src="view2026/thumbs/all/poc_plateau_venue_lod2.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_plateau_venue_lod2</code></a> 会場の建物と小惑星イトカワを同じ物差しで —— PLATEAU の CityGML LOD2 を三角形メッシュにして並べる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_plateau_venue_lod2" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 会場の建物と小惑星イトカワを同じ物差しで —— PLATEAU の CityGML LOD2 を三角形メッシュにして並べる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_print_warpage_risk.py"><img src="view2026/thumbs/all/poc_print_warpage_risk.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_print_warpage_risk</code></a> 積層造形の反りと剥離(面積の履歴で決まる分と、決まらない分)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_print_warpage_risk" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 積層造形の反りと剥離(面積の履歴で決まる分と、決まらない分)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_tum_rgbd_slam.py"><img src="view2026/thumbs/all/poc_real_tum_rgbd_slam.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_tum_rgbd_slam</code></a> 実測の深度カメラ(TUM RGB-D)の軌跡と平面の残差を外の真値で採点する(合わせないよりは良く、等速の予測に対しては 0.45〜0.82 倍で trim の選び方 = 分割しだい、窓の残差は Z² を決められない)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_tum_rgbd_slam" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実測の深度カメラ(TUM RGB-D)の軌跡と平面の残差を外の真値で採点する(合わせないよりは良く、等速の予測に対しては 0.45〜0.82 倍で trim の選び方 = 分割しだい、窓の残差は Z² を決められない)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_safety_clearance.py"><img src="view2026/thumbs/all/poc_safety_clearance.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_safety_clearance</code></a> 人と機械の安全距離(「近い」を測る点を置き換えると危険が消える)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_safety_clearance" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 人と機械の安全距離(「近い」を測る点を置き換えると危険が消える)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_scan_to_bim_asbuilt.py"><img src="view2026/thumbs/all/poc_scan_to_bim_asbuilt.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_scan_to_bim_asbuilt</code></a> 設計モデルと実物の差(部屋が合わせの自由度を吸い、余りを他の部材へ配る)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_scan_to_bim_asbuilt" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 設計モデルと実物の差(部屋が合わせの自由度を吸い、余りを他の部材へ配る)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_structure_4d_deterioration.py"><img src="view2026/thumbs/all/poc_structure_4d_deterioration.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_structure_4d_deterioration</code></a> 構造物の 4D 差分(点検のたびに測る場所がずれる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_structure_4d_deterioration" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 構造物の 4D 差分(点検のたびに測る場所がずれる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_symmetry_restoration.py"><img src="view2026/thumbs/all/poc_symmetry_restoration.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_symmetry_restoration</code></a> 対称性を使った欠損復元(文化財・化石。仮定した対称面が崖になる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_symmetry_restoration" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 対称性を使った欠損復元(文化財・化石。仮定した対称面が崖になる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>幾何・校正</b> (28)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_air_hockey_intercept.py"><img src="view2026/thumbs/all/poc_air_hockey_intercept.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_air_hockey_intercept</code></a> エアホッケーのパックを追い、予測し、5 節リンクで打ち返す —— 学習なし、閉形式と外部シムを門に<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_air_hockey_intercept" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: エアホッケーのパックを追い、予測し、5 節リンクで打ち返す —— 学習なし、閉形式と外部シムを門に"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_calibration_truth_map.py"><img src="view2026/thumbs/all/poc_calibration_truth_map.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_calibration_truth_map</code></a> 真値つきのカメラ校正 ―― 画像から K と歪み、どこで誤るかの地図、次の 1 枚<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_calibration_truth_map" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 真値つきのカメラ校正 ―― 画像から K と歪み、どこで誤るかの地図、次の 1 枚"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_caltab_chain_truth.py"><img src="view2026/thumbs/all/poc_caltab_chain_truth.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_caltab_chain_truth</code></a> 円マークの校正板を端から端まで(合成の撮像) ―― create_caltab → 描画 → find_caltab → camera_calibration_lm を真値と突き合わせる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_caltab_chain_truth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 円マークの校正板を端から端まで(合成の撮像) ―― create_caltab → 描画 → find_caltab → camera_calibration_lm を真値と突き合わせる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_camera_calibration.py"><img src="view2026/thumbs/all/poc_camera_calibration.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_camera_calibration</code></a> カメラ校正の再投影誤差は何を保証しないか<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_camera_calibration" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: カメラ校正の再投影誤差は何を保証しないか"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_carla_bridge.py"><img src="view2026/thumbs/all/poc_carla_bridge.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_carla_bridge</code></a> 同じ場面を 2 つの世界で撮る —— 写実シミュレータの深度を閉形式の真値で採点し、自前の世界と並べる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_carla_bridge" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 同じ場面を 2 つの世界で撮る —— 写実シミュレータの深度を閉形式の真値で採点し、自前の世界と並べる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_cloth_towel_corners_synth.py"><img src="view2026/thumbs/all/poc_cloth_towel_corners_synth.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_cloth_towel_corners_synth</code></a> 置かれたタオルの角・辺・折り線を古典の画像処理で見つける(合成の描画): 基準線に負ける条件と壊れる条件を数える<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_cloth_towel_corners_synth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 置かれたタオルの角・辺・折り線を古典の画像処理で見つける(合成の描画): 基準線に負ける条件と壊れる条件を数える"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_commonroad.py"><img src="view2026/thumbs/all/poc_driving_commonroad.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_commonroad</code></a> 他人の場面で自分の運転手を走らせ、他人の採点器に出す —— CommonRoad の公開シナリオと TUM の公式チェッカー<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_commonroad" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 他人の場面で自分の運転手を走らせ、他人の採点器に出す —— CommonRoad の公開シナリオと TUM の公式チェッカー"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_japan_town.py"><img src="view2026/thumbs/all/poc_driving_japan_town.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_japan_town</code></a> 実在の日本の町を自前の世界に建てて走る —— 道は OpenStreetMap、建物は PLATEAU、道具立てと規則は日本のもの<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_japan_town" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実在の日本の町を自前の世界に建てて走る —— 道は OpenStreetMap、建物は PLATEAU、道具立てと規則は日本のもの"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_town.py"><img src="view2026/thumbs/all/poc_driving_town.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_town</code></a> 町を 1 つに組む —— 教習所の要素を自動で継ぎ、入口から出口まで通して走り、途中の停止線を全部採点する<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_town" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 町を 1 つに組む —— 教習所の要素を自動で継ぎ、入口から出口まで通して走り、途中の停止線を全部採点する"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_multimodal_mi_registration.py"><img src="view2026/thumbs/all/poc_multimodal_mi_registration.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_multimodal_mi_registration</code></a> 可視カメラと長波長赤外カメラの基板の像を、相互情報量で合わせる(放射の式で赤外像を作る)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_multimodal_mi_registration" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 可視カメラと長波長赤外カメラの基板の像を、相互情報量で合わせる(放射の式で赤外像を作る)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_panorama_drift.py"><img src="view2026/thumbs/all/poc_panorama_drift.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_panorama_drift</code></a> パノラマの累積ドリフト(埋もれていた既存実装はゼロ点を上回らなかった)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_panorama_drift" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: パノラマの累積ドリフト(埋もれていた既存実装はゼロ点を上回らなかった)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_part_locate_features.py"><img src="view2026/thumbs/all/poc_part_locate_features.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_part_locate_features</code></a> 散らかった台の上の部品を、SIFT / ORB の照合 + ホモグラフィで位置決めする(真値つき)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_part_locate_features" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 散らかった台の上の部品を、SIFT / ORB の照合 + ホモグラフィで位置決めする(真値つき)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_peg_failure_recovery.py"><img src="view2026/thumbs/all/poc_peg_failure_recovery.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_peg_failure_recovery</code></a> ペグ挿入の失敗を規則の表で見つけて回復する —— VLM の代わりに Whitney の接触状態、真値は MuJoCo<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_peg_failure_recovery" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ペグ挿入の失敗を規則の表で見つけて回復する —— VLM の代わりに Whitney の接触状態、真値は MuJoCo"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_peg_insertion_tactile.py"><img src="view2026/thumbs/all/poc_peg_insertion_tactile.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_peg_insertion_tactile</code></a> ペグ挿入を 2 本指の膜で読む —— せん断の像から接触レンチ、Whitney の接触状態、壁の μ、手首剛性まで、真値は閉形式と MuJoCo<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_peg_insertion_tactile" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ペグ挿入を 2 本指の膜で読む —— せん断の像から接触レンチ、Whitney の接触状態、壁の μ、手首剛性まで、真値は閉形式と MuJoCo"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_peg_symmetry_search.py"><img src="view2026/thumbs/all/poc_peg_symmetry_search.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_peg_symmetry_search</code></a> ペグの対称性で回転の探索を 1/n に絞る —— 角・六角・キー付きペグの挿入を群の恒等式と閉形式と MuJoCo で<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_peg_symmetry_search" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ペグの対称性で回転の探索を 1/n に絞る —— 角・六角・キー付きペグの挿入を群の恒等式と閉形式と MuJoCo で"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pegsim_insertion.py"><img src="view2026/thumbs/all/poc_pegsim_insertion.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_pegsim_insertion</code></a> 柔らかい手首のペグ挿入 —— Whitney の準静的幾何を門に、手首カメラの計測で穴へ寄せ、MuJoCo の接触で確かめる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_pegsim_insertion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 柔らかい手首のペグ挿入 —— Whitney の準静的幾何を門に、手首カメラの計測で穴へ寄せ、MuJoCo の接触で確かめる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_public_camera_heading.py"><img src="view2026/thumbs/all/poc_public_camera_heading.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_public_camera_heading</code></a> 公共カメラはどこを向いているか(位置しか公開されない固定カメラの向きを、写真そのものから決める)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_public_camera_heading" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 公共カメラはどこを向いているか(位置しか公開されない固定カメラの向きを、写真そのものから決める)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_public_camera_heading_real.py"><img src="view2026/thumbs/all/poc_public_camera_heading_real.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_public_camera_heading_real</code></a> 公共カメラはどこを向いているか・実写編(807 局の道路カメラで太陽を探し、日没 1 本から向きを決めて道路で検算する)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_public_camera_heading_real" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 公共カメラはどこを向いているか・実写編(807 局の道路カメラで太陽を探し、日没 1 本から向きを決めて道路で検算する)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_chessboard_undistort.py"><img src="view2026/thumbs/all/poc_real_chessboard_undistort.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_chessboard_undistort</code></a> 実写の校正板 13 枚で歪みを直し正面図へ平行化する(直線性と格子の間隔で採点)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_chessboard_undistort" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写の校正板 13 枚で歪みを直し正面図へ平行化する(直線性と格子の間隔で採点)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_stereo_depth.py"><img src="view2026/thumbs/all/poc_real_stereo_depth.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_stereo_depth</code></a> 実写のステレオ対で視差と距離を測る(この博物館で初めての実データ)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_stereo_depth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写のステレオ対で視差と距離を測る(この博物館で初めての実データ)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_stereo_multiscanline.py"><img src="view2026/thumbs/all/poc_real_stereo_multiscanline.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_stereo_multiscanline</code></a> 実写のステレオ対で視差・距離・面・円の姿勢まで出し、真値視差で採点する(複数走査線の視差)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_stereo_multiscanline" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写のステレオ対で視差・距離・面・円の姿勢まで出し、真値視差で採点する(複数走査線の視差)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_tless_6dof.py"><img src="view2026/thumbs/all/poc_real_tless_6dof.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_tless_6dof</code></a> 実機 RGB-D の産業部品を PPF で 6 自由度照合する(公開基準に負ける場所まで数える)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_tless_6dof" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実機 RGB-D の産業部品を PPF で 6 自由度照合する(公開基準に負ける場所まで数える)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_registration_basin.py"><img src="view2026/thumbs/all/poc_registration_basin.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_registration_basin</code></a> 点群位置合わせの収束域(どれだけずれていたら失敗するか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_registration_basin" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 点群位置合わせの収束域(どれだけずれていたら失敗するか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_reproducible_icp.py"><img src="view2026/thumbs/all/poc_reproducible_icp.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_reproducible_icp</code></a> 点の順を入れ替えても 1 ビットも動かない位置合わせ —— Ozaki スキームの FP64 の縮約、誤差は段で落ち上界で保証<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_reproducible_icp" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 点の順を入れ替えても 1 ビットも動かない位置合わせ —— Ozaki スキームの FP64 の縮約、誤差は段で落ち上界で保証"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_rotation_invariance_audit.py"><img src="view2026/thumbs/all/poc_rotation_invariance_audit.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_rotation_invariance_audit</code></a> 「回転しても同じ」と言える量はどれか(実写の硬貨を 72 角度で監査)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_rotation_invariance_audit" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 「回転しても同じ」と言える量はどれか(実写の硬貨を 72 角度で監査)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sheet_deformation_ffd.py"><img src="view2026/thumbs/all/poc_sheet_deformation_ffd.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_sheet_deformation_ffd</code></a> 印刷したシートの変形を B-spline FFD で推定し、真値で領域ごと・成分ごとの誤差の地図を作る<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_sheet_deformation_ffd" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 印刷したシートの変形を B-spline FFD で推定し、真値で領域ごと・成分ごとの誤差の地図を作る"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_simcal_thin_film.py"><img src="view2026/thumbs/all/poc_simcal_thin_film.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_simcal_thin_film</code></a> 実物の画像の誤差から薄膜の模型の係数を合わせる ―― データが決めない係数には数を出さない(sim-to-real 較正)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_simcal_thin_film" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実物の画像の誤差から薄膜の模型の係数を合わせる ―― データが決めない係数には数を出さない(sim-to-real 較正)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tacscalib_sphere_lut.py"><img src="view2026/thumbs/all/poc_tacscalib_sphere_lut.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_tacscalib_sphere_lut</code></a> 視触覚センサの照明を実機の較正球で較正し、勾配 LUT を第 2 実装にする —— 真値は球の半径と手当ての円<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_tacscalib_sphere_lut" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 視触覚センサの照明を実機の較正球で較正し、勾配 LUT を第 2 実装にする —— 真値は球の半径と手当ての円"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>撮像品質・復元</b> (26)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_active_contours.py"><img src="view2026/thumbs/all/poc_active_contours.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_active_contours</code></a> 動的輪郭とレベルセット —— 輪郭が縮み、凹みに入り、エッジで止まるまでを閉形式で確かめる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_active_contours" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 動的輪郭とレベルセット —— 輪郭が縮み、凹みに入り、エッジで止まるまでを閉形式で確かめる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bottle_pattern_inverse.py"><img src="view2026/thumbs/all/poc_bottle_pattern_inverse.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_bottle_pattern_inverse</code></a> 背景の縞の歪みからガラス瓶を逆に測る(同じ仮定の下のシミュレーション)―― 外半径・壁厚・屈折率・液面を真値で採点し、分けられない量と、残差に出ないモデル誤差を出す<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_bottle_pattern_inverse" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 背景の縞の歪みからガラス瓶を逆に測る(同じ仮定の下のシミュレーション)―― 外半径・壁厚・屈折率・液面を真値で採点し、分けられない量と、残差に出ないモデル誤差を出す"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_camera_shake_deblur.py"><img src="view2026/thumbs/all/poc_camera_shake_deblur.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_camera_shake_deblur</code></a> 手ブレ除去はどこまで戻せるか(核が既知でも雑音が上限を決める)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_camera_shake_deblur" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 手ブレ除去はどこまで戻せるか(核が既知でも雑音が上限を決める)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_colormap_readability.py"><img src="view2026/thumbs/all/poc_colormap_readability.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_colormap_readability</code></a> 疑似カラーの選び方と値の写し方(無い境目を数える / 崖を先に当てる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_colormap_readability" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 疑似カラーの選び方と値の写し方(無い境目を数える / 崖を先に当てる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_compound_eye.py"><img src="view2026/thumbs/all/poc_compound_eye.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_compound_eye</code></a> ハエの複眼は光場センサ(神経重ね合わせで「重ねると頑健」を光学で測る)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_compound_eye" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ハエの複眼は光場センサ(神経重ね合わせで「重ねると頑健」を光学で測る)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ct_fidelity.py"><img src="view2026/thumbs/all/poc_ct_fidelity.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_ct_fidelity</code></a> CT 再構成の忠実度(投影数を減らすとどこで壊れるか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_ct_fidelity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: CT 再構成の忠実度(投影数を減らすとどこで壊れるか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dehazing.py"><img src="view2026/thumbs/all/poc_dehazing.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_dehazing</code></a> 霞除去(律速は大気光ではなく透過率。薄い霞では除霞が害になる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_dehazing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 霞除去(律速は大気光ではなく透過率。薄い霞では除霞が害になる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dtof_ranging.py"><img src="view2026/thumbs/all/poc_dtof_ranging.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_dtof_ranging</code></a> 光子計数 dToF の距離精度(理論限界に乗るか、どこで崩れるか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_dtof_ranging" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光子計数 dToF の距離精度(理論限界に乗るか、どこで崩れるか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_focus_stacking.py"><img src="view2026/thumbs/all/poc_focus_stacking.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_focus_stacking</code></a> 深度合成(絵は圧勝、深度はゼロ点に負ける場所がある)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_focus_stacking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 深度合成(絵は圧勝、深度はゼロ点に負ける場所がある)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_graph_hierarchy_segmentation.py"><img src="view2026/thumbs/all/poc_graph_hierarchy_segmentation.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_graph_hierarchy_segmentation</code></a> グラフ・階層・閾値のセグメンテーション —— 最大フロー = 最小カット、ultrametric、つまみを回すと粗から細へ<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_graph_hierarchy_segmentation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: グラフ・階層・閾値のセグメンテーション —— 最大フロー = 最小カット、ultrametric、つまみを回すと粗から細へ"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_iqa_fsim_gmsd_vif.py"><img src="view2026/thumbs/all/poc_iqa_fsim_gmsd_vif.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_iqa_fsim_gmsd_vif</code></a> 知覚指標 FSIM / FSIMc / GMSD / VIF を外から来た真値で 4 桁一致させる —— TID2013 の作者値ファイル 3 本と公表の順位相関表<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_iqa_fsim_gmsd_vif" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 知覚指標 FSIM / FSIMc / GMSD / VIF を外から来た真値で 4 桁一致させる —— TID2013 の作者値ファイル 3 本と公表の順位相関表"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_iqa_tid2013.py"><img src="view2026/thumbs/all/poc_iqa_tid2013.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_iqa_tid2013</code></a> 公開の正解で画質指標を測る —— TID2013 の 3,000 枚 × 971 人の MOS と作者の公表値を門にする<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_iqa_tid2013" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 公開の正解で画質指標を測る —— TID2013 の 3,000 枚 × 971 人の MOS と作者の公表値を門にする"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lightfield_depth.py"><img src="view2026/thumbs/all/poc_lightfield_depth.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_lightfield_depth</code></a> ライトフィールドの深度(81 視点は 2 眼に勝てるのか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_lightfield_depth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ライトフィールドの深度(81 視点は 2 眼に勝てるのか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_photograph_through_prescription.py"><img src="view2026/thumbs/all/poc_photograph_through_prescription.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_photograph_through_prescription</code></a> 処方どおりのレンズ越しに 3 次元の場面を撮る ―― 被写界深度・猫の目のボケ・隅の光量・色収差・ゴーストを、閉形式と既存の op と独立の追跡で採点<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_photograph_through_prescription" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 処方どおりのレンズ越しに 3 次元の場面を撮る ―― 被写界深度・猫の目のボケ・隅の光量・色収差・ゴーストを、閉形式と既存の op と独立の追跡で採点"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pixel_shift.py"><img src="view2026/thumbs/all/poc_pixel_shift.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_pixel_shift</code></a> ピクセルシフト撮像 ―― センサを 1 画素動かすと偽色が消え、半画素動かすと折り返しが消える。MTF は上がらない<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_pixel_shift" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ピクセルシフト撮像 ―― センサを 1 画素動かすと偽色が消え、半画素動かすと折り返しが消える。MTF は上がらない"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_plenoptic_camera.py"><img src="view2026/thumbs/all/poc_plenoptic_camera.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_plenoptic_camera</code></a> 処方から撮るプレノプティックカメラ<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_plenoptic_camera" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 処方から撮るプレノプティックカメラ"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_deblur_honesty.py"><img src="view2026/thumbs/all/poc_real_deblur_honesty.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_deblur_honesty</code></a> 実写のブレを取る(3 つの物差しに 3 人の勝者/ノブが手法より 4.6 倍効く)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_deblur_honesty" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写のブレを取る(3 つの物差しに 3 人の勝者/ノブが手法より 4.6 倍効く)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_walnut_cbct.py"><img src="view2026/thumbs/all/poc_real_walnut_cbct.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_walnut_cbct</code></a> 実測のコーンビーム CT(クルミ)を FDK と反復法で再構成し、配布元の参照で採点する(間引き・限られた角度・幾何の取り違え)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_walnut_cbct" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実測のコーンビーム CT(クルミ)を FDK と反復法で再構成し、配布元の参照で採点する(間引き・限られた角度・幾何の取り違え)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_segmentation_gauntlet.py"><img src="view2026/thumbs/all/poc_segmentation_gauntlet.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_segmentation_gauntlet</code></a> セグメンテーションの関門 —— 真値つきの 6 つの世界に 10 手法を当て、どの物差しがどの壊れ方に盲目かを測る<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_segmentation_gauntlet" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: セグメンテーションの関門 —— 真値つきの 6 つの世界に 10 手法を当て、どの物差しがどの壊れ方に盲目かを測る"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_simcal_pixel_shift.py"><img src="view2026/thumbs/all/poc_simcal_pixel_shift.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_simcal_pixel_shift</code></a> ピクセルシフトのずれと開口を実画像から合わせる ―― 縞しか写っていない所では、ずれは 1 方向にしか決まらない<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_simcal_pixel_shift" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ピクセルシフトのずれと開口を実画像から合わせる ―― 縞しか写っていない所では、ずれは 1 方向にしか決まらない"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_superresolution_limits.py"><img src="view2026/thumbs/all/poc_superresolution_limits.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_superresolution_limits</code></a> 超解像は情報を増やすか(単一画像では増えない)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_superresolution_limits" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 超解像は情報を増やすか(単一画像では増えない)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tof_camera.py"><img src="view2026/thumbs/all/poc_tof_camera.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_tof_camera</code></a> 同じ3次元場面を間接ToFと直接ToFで測る――多経路・混合画素・pile-up・体積誤差<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_tof_camera" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 同じ3次元場面を間接ToFと直接ToFで測る――多経路・混合画素・pile-up・体積誤差"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_vanishing_detail_and_morphing_area.py"><img src="view2026/thumbs/all/poc_vanishing_detail_and_morphing_area.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_vanishing_detail_and_morphing_area</code></a> 遠ざかると消える距離と、形が変わるときの面積<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_vanishing_detail_and_morphing_area" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 遠ざかると消える距離と、形が変わるときの面積"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_water_inspection_images.py"><img src="view2026/thumbs/all/poc_water_inspection_images.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_water_inspection_images</code></a> 水が検査画像にどう写るか ―― プールの底のコースティクス・瓶の側面像・濡れた板・船体の水中画像を、閉形式と第 2 の方法で採点<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_water_inspection_images" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 水が検査画像にどう写るか ―― プールの底のコースティクス・瓶の側面像・濡れた板・船体の水中画像を、閉形式と第 2 の方法で採点"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_water_transparent_media.py"><img src="view2026/thumbs/all/poc_water_transparent_media.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_water_transparent_media</code></a> 水と透明媒質 ―― 海の波・水面の屈折・水中の色・瓶の焦線を、閉形式と公表値と第 2 実装で採点<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_water_transparent_media" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 水と透明媒質 ―― 海の波・水面の屈折・水中の色・瓶の焦線を、閉形式と公表値と第 2 実装で採点"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_zebra_stripes_fly_eye.py"><img src="view2026/thumbs/all/poc_zebra_stripes_fly_eye.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_zebra_stripes_fly_eye</code></a> 縞に近づくハエの眼 —— シマウマの縞は複眼の距離感を本当に狂わせるのか、複眼がフィボナッチの並びなら優秀か<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_zebra_stripes_fly_eye" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 縞に近づくハエの眼 —— シマウマの縞は複眼の距離感を本当に狂わせるのか、複眼がフィボナッチの並びなら優秀か"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>色・分離</b> (17)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fiber_light_guide.py"><img src="view2026/thumbs/all/poc_fiber_light_guide.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_fiber_light_guide</code></a> 光ファイバとライトガイド ―― 材料表の溶融石英から、モード・分散・モード径・照明の効率まで<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_fiber_light_guide" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光ファイバとライトガイド ―― 材料表の溶融石英から、モード・分散・モード径・照明の効率まで"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_hyperspectral_foreign_matter.py"><img src="view2026/thumbs/all/poc_hyperspectral_foreign_matter.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_hyperspectral_foreign_matter</code></a> 見た目が同じ異物をハイパースペクトルで選別する ―― 実画像 2 つ(樹脂の破片・豚バラの上の異物)と、材料表から作る合成で壊れ方を数える<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_hyperspectral_foreign_matter" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 見た目が同じ異物をハイパースペクトルで選別する ―― 実画像 2 つ(樹脂の破片・豚バラの上の異物)と、材料表から作る合成で壊れ方を数える"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_file_roundtrip.py"><img src="view2026/thumbs/all/poc_lens_file_roundtrip.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_lens_file_roundtrip</code></a> 光学設計ファイル(.zmx)を読んで、解析して、直して、書き戻す ―― 別の 2 実装と処方の往復で採点<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_lens_file_roundtrip" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光学設計ファイル(.zmx)を読んで、解析して、直して、書き戻す ―― 別の 2 実装と処方の往復で採点"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_global_search.py"><img src="view2026/thumbs/all/poc_lens_global_search.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_lens_global_search</code></a> 硝材の置き換えと大域探索 ―― 色消し 2 枚の閉形式と、単レンズの曲げの 3 次収差の解で採点<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_lens_global_search" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 硝材の置き換えと大域探索 ―― 色消し 2 枚の閉形式と、単レンズの曲げの 3 次収差の解で採点"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_merit_operands.py"><img src="view2026/thumbs/all/poc_lens_merit_operands.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_lens_merit_operands</code></a> 要求の表で三枚玉を設計する ―― 縁厚・中心厚・空気間隔の境界つきメリット関数を、閉形式と独立実装で採点<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_lens_merit_operands" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 要求の表で三枚玉を設計する ―― 縁厚・中心厚・空気間隔の境界つきメリット関数を、閉形式と独立実装で採点"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_solves_afocal.py"><img src="view2026/thumbs/all/poc_lens_solves_afocal.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_lens_solves_afocal</code></a> 設計の関係を「解」で持つ ―― 絞りを変えても焦点と F ナンバーが追従する二重ガウス型、afocal 望遠鏡、曲面の像面、奇数次の非球面<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_lens_solves_afocal" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 設計の関係を「解」で持つ ―― 絞りを変えても焦点と F ナンバーが追従する二重ガウス型、afocal 望遠鏡、曲面の像面、奇数次の非球面"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_tolerancing.py"><img src="view2026/thumbs/all/poc_lens_tolerancing.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_lens_tolerancing</code></a> レンズの製造公差を、MTF・歩留まり・補償ストロークまで一枚の予算にする<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_lens_tolerancing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: レンズの製造公差を、MTF・歩留まり・補償ストロークまで一枚の予算にする"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_material_optical_library.py"><img src="view2026/thumbs/all/poc_material_optical_library.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_material_optical_library</code></a> 材料の光学物性ライブラリ —— 硝材・結晶・半導体・金属・液体・プラスチック 83 種を 1 つの表にし、カタログ公表値と第二実装で採点<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_material_optical_library" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 材料の光学物性ライブラリ —— 硝材・結晶・半導体・金属・液体・プラスチック 83 種を 1 つの表にし、カタログ公表値と第二実装で採点"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_nir_silicon_transmission.py"><img src="view2026/thumbs/all/poc_nir_silicon_transmission.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_nir_silicon_transmission</code></a> Si ウェハ越しの近赤外透過検査 ―― 光源 × ウェハ × センサの波長積分で LED の波長を選ぶ<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_nir_silicon_transmission" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: Si ウェハ越しの近赤外透過検査 ―― 光源 × ウェハ × センサの波長積分で LED の波長を選ぶ"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_omni360_inspection.py"><img src="view2026/thumbs/all/poc_omni360_inspection.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_omni360_inspection</code></a> 全天球の検査撮影と立体表示を一つの測定工程として確かめる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_omni360_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 全天球の検査撮影と立体表示を一つの測定工程として確かめる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pigment_unmixing.py"><img src="view2026/thumbs/all/poc_pigment_unmixing.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_pigment_unmixing</code></a> 多波長で彩色層を剥がす(勝ったのは「多波長」ではなく「近赤外」だった)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_pigment_unmixing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 多波長で彩色層を剥がす(勝ったのは「多波長」ではなく「近赤外」だった)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_polarization_specular.py"><img src="view2026/thumbs/all/poc_polarization_specular.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_polarization_specular</code></a> 4 方向の画素モザイクから鏡面を分ける<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_polarization_specular" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 4 方向の画素モザイクから鏡面を分ける"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_stain_unmix.py"><img src="view2026/thumbs/all/poc_real_stain_unmix.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_stain_unmix</code></a> 実写の免疫染色を色で分ける(残差は平面内の誤りに構造的に盲目)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_stain_unmix" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写の免疫染色を色で分ける(残差は平面内の誤りに構造的に盲目)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_thin_film_reflectometry.py"><img src="view2026/thumbs/all/poc_thin_film_reflectometry.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_thin_film_reflectometry</code></a> 分光反射率で薄膜の膜厚を測る ―― 公開の実測データで採点し、縞・干渉色・FFT とあてはめ・膜厚むらの画像へ<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_thin_film_reflectometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 分光反射率で薄膜の膜厚を測る ―― 公開の実測データで採点し、縞・干渉色・FFT とあてはめ・膜厚むらの画像へ"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_white_balance.py"><img src="view2026/thumbs/all/poc_white_balance.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_white_balance</code></a> 色恒常性(どの手法にも「効く条件」があり、勝ち続ける手法は無い)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_white_balance" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 色恒常性(どの手法にも「効く条件」があり、勝ち続ける手法は無い)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_zmx_public_verify.py"><img src="view2026/thumbs/all/poc_zmx_public_verify.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_zmx_public_verify</code></a> 公開 .zmx 処方を独立計算で照合し、検査レンズとして採点する<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_zmx_public_verify" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 公開 .zmx 処方を独立計算で照合し、検査レンズとして採点する"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_zoom_configurations.py"><img src="view2026/thumbs/all/poc_zoom_configurations.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_zoom_configurations</code></a> ズームレンズ(多構成)を 1 つの処方の差分で持つ ―― 薄肉 2 枚の閉形式と、設計ファイルの多構成の表への往復で採点<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_zoom_configurations" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ズームレンズ(多構成)を 1 つの処方の差分で持つ ―― 薄肉 2 枚の閉形式と、設計ファイルの多構成の表への往復で採点"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>時系列を 3-D として測る</b> (22)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ball_bounce.py"><img src="view2026/thumbs/all/poc_ball_bounce.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_ball_bounce</code></a> 卓球の球を先駆者の目で測る —— 真値つきの台で、多カメラ追跡・三角測量・軌道予測・跳ね・スピンを定理で採点する<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_ball_bounce" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 卓球の球を先駆者の目で測る —— 真値つきの台で、多カメラ追跡・三角測量・軌道予測・跳ね・スピンを定理で採点する"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_beam_modal_video.py"><img src="view2026/thumbs/all/poc_beam_modal_video.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_beam_modal_video</code></a> 動画からのモード同定(f は当たる、ζ が先に嘘をつく)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_beam_modal_video" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 動画からのモード同定(f は当たる、ζ が先に嘘をつく)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_cd_spin_joint.py"><img src="view2026/thumbs/all/poc_cd_spin_joint.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_cd_spin_joint</code></a> 軌跡から抗力と回転を同時に読む —— 読める量・読めない量を、真値と別の模型の世界で測る<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_cd_spin_joint" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 軌跡から抗力と回転を同時に読む —— 読める量・読めない量を、真値と別の模型の世界で測る"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_cold_chain_excursion.py"><img src="view2026/thumbs/all/poc_cold_chain_excursion.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_cold_chain_excursion</code></a> 冷蔵輸送の逸脱判定(ロガーの置き場所が合否を決める)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_cold_chain_excursion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 冷蔵輸送の逸脱判定(ロガーの置き場所が合否を決める)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_crack_width_timeseries.py"><img src="view2026/thumbs/all/poc_crack_width_timeseries.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_crack_width_timeseries</code></a> ひび割れの伸びを 12 期で測る(幅が当たる測り方と、伸びが当たる測り方は別)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_crack_width_timeseries" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ひび割れの伸びを 12 期で測る(幅が当たる測り方と、伸びが当たる測り方は別)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_diabolo_model_and_vision.py"><img src="view2026/thumbs/all/poc_diabolo_model_and_vision.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_diabolo_model_and_vision</code></a> ディアボロの解析模型を原文から写して確かめ、合成映像から軸・回転・張力を読む —— 閉形式・厳密な糸・MuJoCo を真値に<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_diabolo_model_and_vision" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ディアボロの解析模型を原文から写して確かめ、合成映像から軸・回転・張力を読む —— 閉形式・厳密な糸・MuJoCo を真値に"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_kendama.py"><img src="view2026/thumbs/all/poc_kendama.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_kendama</code></a> けん玉を先駆者の目で —— 本物の形のけん玉を 2 台のカメラで撮り、画像だけから玉の軌道を予測して大皿・小皿・中皿で受ける<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_kendama" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: けん玉を先駆者の目で —— 本物の形のけん玉を 2 台のカメラで撮り、画像だけから玉の軌道を予測して大皿・小皿・中皿で受ける"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_live4d.py"><img src="view2026/thumbs/all/poc_live4d.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_live4d</code></a> 生きている組織の 3D+t を古典手法だけで短い 3D 動画像に(増幅・流れ・補間・高さ場、全部に真値)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_live4d" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 生きている組織の 3D+t を古典手法だけで短い 3D 動画像に(増幅・流れ・補間・高さ場、全部に真値)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_motion_magnification.py"><img src="view2026/thumbs/all/poc_motion_magnification.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_motion_magnification</code></a> モーション拡大の振幅精度(拡大は測るための道具か)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_motion_magnification" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: モーション拡大の振幅精度(拡大は測るための道具か)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_particle_tracking.py"><img src="view2026/thumbs/all/poc_particle_tracking.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_particle_tracking</code></a> 粒子追跡を (行, 列, 時刻) の体積として測る(誤リンクの向きは 1 種類ではない)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_particle_tracking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粒子追跡を (行, 列, 時刻) の体積として測る(誤リンクの向きは 1 種類ではない)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_periodic_video_boundary.py"><img src="view2026/thumbs/all/poc_periodic_video_boundary.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_periodic_video_boundary</code></a> 継ぎ目の無い動画で、時間方向 op の周期境界を検査する<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_periodic_video_boundary" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 継ぎ目の無い動画で、時間方向 op の周期境界を検査する"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_bg_kalman_tracking.py"><img src="view2026/thumbs/all/poc_real_bg_kalman_tracking.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_bg_kalman_tracking</code></a> 実写の固定カメラで人を切り出し、柱の裏をカルマン予測で通り抜ける(画素ごとのカルマン背景対 MOG2)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_bg_kalman_tracking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写の固定カメラで人を切り出し、柱の裏をカルマン予測で通り抜ける(画素ごとのカルマン背景対 MOG2)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_swarm_obstacle_from_flow.py"><img src="view2026/thumbs/all/poc_swarm_obstacle_from_flow.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_swarm_obstacle_from_flow</code></a> 流体のように流れる群れが見えない障害物を速度場の乱れだけで察知する —— 俯瞰映像の追跡と PIV で衝突点と障害物の輪郭を読む<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_swarm_obstacle_from_flow" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 流体のように流れる群れが見えない障害物を速度場の乱れだけで察知する —— 俯瞰映像の追跡と PIV で衝突点と障害物の輪郭を読む"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_table_tennis_bounce.py"><img src="view2026/thumbs/all/poc_table_tennis_bounce.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_table_tennis_bounce</code></a> 跳ねる卓球の球を高速カメラで撮って、反発係数と摩擦係数を読む —— 公表値と照合する<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_table_tennis_bounce" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 跳ねる卓球の球を高速カメラで撮って、反発係数と摩擦係数を読む —— 公表値と照合する"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_table_tennis_rally_loop.py"><img src="view2026/thumbs/all/poc_table_tennis_rally_loop.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_table_tennis_rally_loop</code></a> 読みの誤差が卓球のラリーを終わらせる —— 雑音と遅れが着地点をどれだけ動かすかを、打つ前に閉形式で出す<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_table_tennis_rally_loop" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 読みの誤差が卓球のラリーを終わらせる —— 雑音と遅れが着地点をどれだけ動かすかを、打つ前に閉形式で出す"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_table_tennis_spin.py"><img src="view2026/thumbs/all/poc_table_tennis_spin.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_table_tennis_spin</code></a> 回転で曲がる卓球の球を撮って、回転を 2 通りで読む —— 曲がり方から / 球の模様から<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_table_tennis_spin" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 回転で曲がる卓球の球を撮って、回転を 2 通りで読む —— 曲がり方から / 球の模様から"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_template_tracking.py"><img src="view2026/thumbs/all/poc_template_tracking.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_template_tracking</code></a> テンプレート追跡(見失うより先に、静かにずれる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_template_tracking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: テンプレート追跡(見失うより先に、静かにずれる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_timelapse_growth.py"><img src="view2026/thumbs/all/poc_timelapse_growth.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_timelapse_growth</code></a> 成長のタイムラプスを時空間の連結成分として測る(合体はいつ起きたか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_timelapse_growth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 成長のタイムラプスを時空間の連結成分として測る(合体はいつ起きたか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_traffic_counting.py"><img src="view2026/thumbs/all/poc_traffic_counting.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_traffic_counting</code></a> (x, y, t) で数える(通過台数とオクルージョン、そして L/V という 1 つの定数)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_traffic_counting" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: (x, y, t) で数える(通過台数とオクルージョン、そして L/V という 1 つの定数)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_video_cube.py"><img src="view2026/thumbs/all/poc_video_cube.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_video_cube</code></a> 動画を空間 × 時間の立方体として見る(Video Summagator の再実装、ハエの脳の断面も同じ op で)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_video_cube" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 動画を空間 × 時間の立方体として見る(Video Summagator の再実装、ハエの脳の断面も同じ op で)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_warehouse_flow.py"><img src="view2026/thumbs/all/poc_warehouse_flow.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_warehouse_flow</code></a> 庫内の滞留を種類別に読む(1 つの「滞留時間」に畳むと全部が混雑になる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_warehouse_flow" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 庫内の滞留を種類別に読む(1 つの「滞留時間」に畳むと全部が混雑になる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_xyt_event_surface.py"><img src="view2026/thumbs/all/poc_xyt_event_surface.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_xyt_event_surface</code></a> 到達時刻面を (x, y, t) の等値面として取り出す(2-D の動画を 1 枚の 3-D の面として測る)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_xyt_event_surface" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 到達時刻面を (x, y, t) の等値面として取り出す(2-D の動画を 1 枚の 3-D の面として測る)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>コネクトーム・神経</b> (20)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_connectome_across_decades.py"><img src="view2026/thumbs/all/poc_connectome_across_decades.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_connectome_across_decades</code></a> 40 年前の手作業の配線図と、今の成虫の配線はどれだけ重なるか —— 時代の差を個体の差と並べる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_connectome_across_decades" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 40 年前の手作業の配線図と、今の成虫の配線はどれだけ重なるか —— 時代の差を個体の差と並べる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_connectome_across_worms.py"><img src="view2026/thumbs/all/poc_connectome_across_worms.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_connectome_across_worms</code></a> 同じ線虫の配線は、個体が違うとどこまで同じか —— 8 匹の発生系列で「全員に在る結合」を数える<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_connectome_across_worms" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 同じ線虫の配線は、個体が違うとどこまで同じか —— 8 匹の発生系列で「全員に在る結合」を数える"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_connectome_lr_symmetry.py"><img src="view2026/thumbs/all/poc_connectome_lr_symmetry.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_connectome_lr_symmetry</code></a> 線虫の配線は左右対称か —— L/R 入れ替えの Jaccard を閉形式と次数保存ヌルで挟む<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_connectome_lr_symmetry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 線虫の配線は左右対称か —— L/R 入れ替えの Jaccard を閉形式と次数保存ヌルで挟む"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_connectome_motor_bottleneck.py"><img src="view2026/thumbs/all/poc_connectome_motor_bottleneck.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_connectome_motor_bottleneck</code></a> 動きの量子化 ―― 脳から筋へ、命令の次元はどこで落ちるか(MaleCNS の首と RL の関節を同じ物差しで)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_connectome_motor_bottleneck" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 動きの量子化 ―― 脳から筋へ、命令の次元はどこで落ちるか(MaleCNS の首と RL の関節を同じ物差しで)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_em_branch_territory.py"><img src="view2026/thumbs/all/poc_em_branch_territory.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_em_branch_territory</code></a> 枝の縄張り(骨格が「どこ」かだけでなく「どの枝が近いか」を体積に配ると、枝ごとの体積と半径が測れる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_em_branch_territory" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 枝の縄張り(骨格が「どこ」かだけでなく「どの枝が近いか」を体積に配ると、枝ごとの体積と半径が測れる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_em_second_opinion.py"><img src="view2026/thumbs/all/poc_em_second_opinion.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_em_second_opinion</code></a> EM 連結体校正のセカンドオピニオン(膜はラベルの境界にしか無いはず)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_em_second_opinion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: EM 連結体校正のセカンドオピニオン(膜はラベルの境界にしか無いはず)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_em_split_merge_score.py"><img src="view2026/thumbs/all/poc_em_split_merge_score.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_em_split_merge_score</code></a> 電子顕微鏡の神経の切り出しを採点する —— 分けすぎとまとめすぎを別々の数字にする(VOI の split / merge)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_em_split_merge_score" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 電子顕微鏡の神経の切り出しを採点する —— 分けすぎとまとめすぎを別々の数字にする(VOI の split / merge)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_em_wiring_errors.py"><img src="view2026/thumbs/all/poc_em_wiring_errors.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_em_wiring_errors</code></a> 切り出しの誤りは配線図のどこを壊すか —— 画素の採点は分断を重く、融合を軽く数える<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_em_wiring_errors" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 切り出しの誤りは配線図のどこを壊すか —— 画素の採点は分断を重く、融合を軽く数える"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_eye_to_brain.py"><img src="view2026/thumbs/all/poc_eye_to_brain.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_eye_to_brain</code></a> 複眼が見る像と、脳のどこが反応するかを並べる(個眼をなぞると応答が配線を伝わる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_eye_to_brain" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 複眼が見る像と、脳のどこが反応するかを並べる(個眼をなぞると応答が配線を伝わる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fly_optomotor_steering.py"><img src="view2026/thumbs/all/poc_fly_optomotor_steering.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_fly_optomotor_steering</code></a> ハエの視葉だけで進路を立て直す(ラミナから操舵まで、学習なしで)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_fly_optomotor_steering" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ハエの視葉だけで進路を立て直す(ラミナから操舵まで、学習なしで)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fly_vision.py"><img src="view2026/thumbs/all/poc_fly_vision.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_fly_vision</code></a> ハエの視覚前段を op の連鎖で(合成の空を回る/前進すると何が読めて何が読めないか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_fly_vision" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ハエの視覚前段を op の連鎖で(合成の空を回る/前進すると何が読めて何が読めないか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_flybrain_pointcloud.py"><img src="view2026/thumbs/all/poc_flybrain_pointcloud.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_flybrain_pointcloud</code></a> ハエ(雄)の脳を、細胞体 12 万 6 千個の点のまま描く(点群を描く op points_render)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_flybrain_pointcloud" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ハエ(雄)の脳を、細胞体 12 万 6 千個の点のまま描く(点群を描く op points_render)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_larval_connectome_reservoir.py"><img src="view2026/thumbs/all/poc_larval_connectome_reservoir.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_larval_connectome_reservoir</code></a> 幼虫コネクトームを reservoir にして数字を読む(配線は効いていない)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_larval_connectome_reservoir" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 幼虫コネクトームを reservoir にして数字を読む(配線は効いていない)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_malecns_activity_wave.py"><img src="view2026/thumbs/all/poc_malecns_activity_wave.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_malecns_activity_wave</code></a> ハエの脳の立体の上で刺激の波が配線を伝わるのを見る(コネクトーム vs 次数保存 shuffle)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_malecns_activity_wave" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ハエの脳の立体の上で刺激の波が配線を伝わるのを見る(コネクトーム vs 次数保存 shuffle)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_microns_brain_wave.py"><img src="view2026/thumbs/all/poc_microns_brain_wave.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_microns_brain_wave</code></a> MICrONS の脳の波 ―― 1 mm³ の視覚野で、配線は実測の応答をどこまで説明するか<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_microns_brain_wave" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: MICrONS の脳の波 ―― 1 mm³ の視覚野で、配線は実測の応答をどこまで説明するか"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_skeleton_run_length_vs_voi.py"><img src="view2026/thumbs/all/poc_skeleton_run_length_vs_voi.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_skeleton_run_length_vs_voi</code></a> 走行長は小さな融合を許さない —— 同じ誤りを、ERL と VOI は違う重さで数える<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_skeleton_run_length_vs_voi" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 走行長は小さな融合を許さない —— 同じ誤りを、ERL と VOI は違う重さで数える"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_swc_tree_truth.py"><img src="view2026/thumbs/all/poc_swc_tree_truth.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_swc_tree_truth</code></a> 本物の木で骨格計測を採点する —— NeuroMorpho の SWC を真値に、投影が何を壊すかを測る<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_swc_tree_truth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 本物の木で骨格計測を採点する —— NeuroMorpho の SWC を真値に、投影が何を壊すかを測る"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_worm_core_persists.py"><img src="view2026/thumbs/all/poc_worm_core_persists.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_worm_core_persists</code></a> 線虫の脳の核は生まれた時から在る —— 8 匹の発生系列で「最も深い殻」に居続ける細胞を数える<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_worm_core_persists" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 線虫の脳の核は生まれた時から在る —— 8 匹の発生系列で「最も深い殻」に居続ける細胞を数える"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_worm_neurites_grow.py"><img src="view2026/thumbs/all/poc_worm_neurites_grow.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_worm_neurites_grow</code></a> 線虫の神経突起は生まれてから何倍に伸びるか —— 8 匹の骨格を tree op で測り、論文の値と並べる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_worm_neurites_grow" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 線虫の神経突起は生まれてから何倍に伸びるか —— 8 匹の骨格を tree op で測り、論文の値と並べる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_worm_synapses_vs_neurites.py"><img src="view2026/thumbs/all/poc_worm_synapses_vs_neurites.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_worm_synapses_vs_neurites</code></a> シナプスは神経突起に比例して増えるか —— 8 匹の線虫で、形の成長と配線の成長を細胞ごとに並べる<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_worm_synapses_vs_neurites" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: シナプスは神経突起に比例して増えるか —— 8 匹の線虫で、形の成長と配線の成長を細胞ごとに並べる"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>医用・生物</b> (9)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bone_trabecular_thickness.py"><img src="view2026/thumbs/all/poc_bone_trabecular_thickness.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_bone_trabecular_thickness</code></a> 骨梁の厚さ Tb.Th・間隔 Tb.Sp・骨体積率(平板モデル vs 直接法)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_bone_trabecular_thickness" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 骨梁の厚さ Tb.Th・間隔 Tb.Sp・骨体積率(平板モデル vs 直接法)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_cell_counting.py"><img src="view2026/thumbs/all/poc_cell_counting.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_cell_counting</code></a> 細胞の計数と分割(計数が合っていて分割が全部外れる点がある)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_cell_counting" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 細胞の計数と分割(計数が合っていて分割が全部外れる点がある)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_colocalization_crosstalk.py"><img src="view2026/thumbs/all/poc_colocalization_crosstalk.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_colocalization_crosstalk</code></a> 蛍光の共局在と漏れ込み(Pearson と Manders は別の場所で壊れる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_colocalization_crosstalk" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 蛍光の共局在と漏れ込み(Pearson と Manders は別の場所で壊れる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_mri_bias_field.py"><img src="view2026/thumbs/all/poc_mri_bias_field.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_mri_bias_field</code></a> MRI バイアス場と組織面積(GM と WM は逆向きに壊れ、足すと隠れる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_mri_bias_field" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: MRI バイアス場と組織面積(GM と WM は逆向きに壊れ、足すと隠れる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_nuclei_ploidy.py"><img src="view2026/thumbs/all/poc_nuclei_ploidy.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_nuclei_ploidy</code></a> 蛍光核の積分輝度から倍数性を出す(面積では分かれない)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_nuclei_ploidy" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 蛍光核の積分輝度から倍数性を出す(面積では分かれない)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_physarum_maze.py"><img src="view2026/thumbs/all/poc_physarum_maze.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_physarum_maze</code></a> 粘菌の管は迷路を解く —— 太る・細るだけの力学が最短路に収束することを、定理と Dijkstra で挟む<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_physarum_maze" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粘菌の管は迷路を解く —— 太る・細るだけの力学が最短路に収束することを、定理と Dijkstra で挟む"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_physarum_transport.py"><img src="view2026/thumbs/all/poc_physarum_transport.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_physarum_transport</code></a> 粘菌は最適輸送を解く —— 源と吸込を質量の分布にすると、同じ管の力学が Earth Mover 距離へ収束する<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_physarum_transport" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粘菌は最適輸送を解く —— 源と吸込を質量の分布にすると、同じ管の力学が Earth Mover 距離へ収束する"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_vessel_network.py"><img src="view2026/thumbs/all/poc_vessel_network.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_vessel_network</code></a> 血管網を抜いて分岐を測る(ヒゲ、分岐近傍の径の過大、指数の脆さ)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_vessel_network" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 血管網を抜いて分岐を測る(ヒゲ、分岐近傍の径の過大、指数の脆さ)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_wound_area_tracking.py"><img src="view2026/thumbs/all/poc_wound_area_tracking.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_wound_area_tracking</code></a> 創傷面積の経時変化(較正の誤差は面積に 2 乗で効く)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_wound_area_tracking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 創傷面積の経時変化(較正の誤差は面積に 2 乗で効く)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>天文・環境</b> (22)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_allsky_cloud_cover.py"><img src="view2026/thumbs/all/poc_allsky_cloud_cover.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_allsky_cloud_cover</code></a> 全天カメラの雲量(画素を数えると雲の位置で 1.45 倍動く)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_allsky_cloud_cover" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 全天カメラの雲量(画素を数えると雲の位置で 1.45 倍動く)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_astro_photometry.py"><img src="view2026/thumbs/all/poc_astro_photometry.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_astro_photometry</code></a> 天体スタックの測光精度(何枚重ねるとどこまで正確に測れるか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_astro_photometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 天体スタックの測光精度(何枚重ねるとどこまで正確に測れるか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_change_detection_misreg.py"><img src="view2026/thumbs/all/poc_change_detection_misreg.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_change_detection_misreg</code></a> 変化検出と位置合わせ誤差(偽陽性はエッジの帯、しかも崖つき)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_change_detection_misreg" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 変化検出と位置合わせ誤差(偽陽性はエッジの帯、しかも崖つき)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_datacenter_thermal_field.py"><img src="view2026/thumbs/all/poc_datacenter_thermal_field.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_datacenter_thermal_field</code></a> 疎な温度センサから 3-D 熱場を復元する(格子の死角がラックを消す)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_datacenter_thermal_field" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 疎な温度センサから 3-D 熱場を復元する(格子の死角がラックを消す)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dem_terrain.py"><img src="view2026/thumbs/all/poc_dem_terrain.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_dem_terrain</code></a> 地形を測る(傾斜・水の流れ・日当たりを閉形式と突き合わせる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_dem_terrain" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 地形を測る(傾斜・水の流れ・日当たりを閉形式と突き合わせる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_exoplanet_transit.py"><img src="view2026/thumbs/all/poc_exoplanet_transit.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_exoplanet_transit</code></a> 系外惑星トランジットの相対測光(深さと継続時間は別々に壊れる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_exoplanet_transit" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 系外惑星トランジットの相対測光(深さと継続時間は別々に壊れる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_geodetic_benchmarks_real.py"><img src="view2026/thumbs/all/poc_geodetic_benchmarks_real.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_geodetic_benchmarks_real</code></a> 高さは 2 つある・実データ編(公開された測量成果 523 点で、高さの取り違えを検出器にかける)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_geodetic_benchmarks_real" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 高さは 2 つある・実データ編(公開された測量成果 523 点で、高さの取り違えを検出器にかける)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_geodetic_height_frames.py"><img src="view2026/thumbs/all/poc_geodetic_height_frames.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_geodetic_height_frames</code></a> 測地の高さと座標系(数字はもっともらしいまま数十メートル間違う)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_geodetic_height_frames" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 測地の高さと座標系(数字はもっともらしいまま数十メートル間違う)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_gw_detector_pseudo_simulation.py"><img src="view2026/thumbs/all/poc_gw_detector_pseudo_simulation.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_gw_detector_pseudo_simulation</code></a> 重力波望遠鏡の擬似シミュレーション —— 共振器の式・量子雑音の予算・整合フィルタを閉形式で繋ぎ、GW150914 の実データで採点<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_gw_detector_pseudo_simulation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 重力波望遠鏡の擬似シミュレーション —— 共振器の式・量子雑音の予算・整合フィルタを閉形式で繋ぎ、GW150914 の実データで採点"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_leaf_disease_area.py"><img src="view2026/thumbs/all/poc_leaf_disease_area.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_leaf_disease_area</code></a> 葉の病斑面積率(等級は色の軸より葉マスクと縁の定義で決まる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_leaf_disease_area" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 葉の病斑面積率(等級は色の軸より葉マスクと縁の定義で決まる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pv_thermal_survey.py"><img src="view2026/thumbs/all/poc_pv_thermal_survey.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_pv_thermal_survey</code></a> 太陽光発電所のドローン熱画像(ΔT を測っているつもりで、風と角度を測っている)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_pv_thermal_survey" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 太陽光発電所のドローン熱画像(ΔT を測っているつもりで、風と角度を測っている)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_sky_photometry.py"><img src="view2026/thumbs/all/poc_real_sky_photometry.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_real_sky_photometry</code></a> 実写の深宇宙に既知の星を仕込んで測る(汚染は S/N も同じ向きに膨らませる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_real_sky_photometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写の深宇宙に既知の星を仕込んで測る(汚染は S/N も同じ向きに膨らませる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_river_surface_velocity.py"><img src="view2026/thumbs/all/poc_river_surface_velocity.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_river_surface_velocity</code></a> 河川表面流速を斜め動画から測る(速度の誤差と流量の誤差は別物)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_river_surface_velocity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 河川表面流速を斜め動画から測る(速度の誤差と流量の誤差は別物)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_rover_slip_risk_path.py"><img src="view2026/thumbs/all/poc_rover_slip_risk_path.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_rover_slip_risk_path</code></a> 火星の実地形で車輪の滑りを不確かさ付きで予測し、滑りのリスクを避ける経路を引く —— Bekker / Wong–Reece と CVaR<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_rover_slip_risk_path" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 火星の実地形で車輪の滑りを不確かさ付きで予測し、滑りのリスクを避ける経路を引く —— Bekker / Wong–Reece と CVaR"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sea_ice_concentration.py"><img src="view2026/thumbs/all/poc_sea_ice_concentration.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_sea_ice_concentration</code></a> 海氷密接度(混合画素をどう数えるかで答えが変わる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_sea_ice_concentration" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 海氷密接度(混合画素をどう数えるかで答えが変わる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_search_sweep_width.py"><img src="view2026/thumbs/all/poc_search_sweep_width.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_search_sweep_width</code></a> 捜索救難の走査幅(画像から測った 1 本の数字が計画を決める)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_search_sweep_width" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 捜索救難の走査幅(画像から測った 1 本の数字が計画を決める)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_solar_limb_darkening.py"><img src="view2026/thumbs/all/poc_solar_limb_darkening.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_solar_limb_darkening</code></a> 縁が暗い天体の輪郭はどこか(周辺減光と「50 % 法」)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_solar_limb_darkening" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 縁が暗い天体の輪郭はどこか(周辺減光と「50 % 法」)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_star_astrometry.py"><img src="view2026/thumbs/all/poc_star_astrometry.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_star_astrometry</code></a> 星の位置を測る(理論下限を下回ったら、それは推定できていない印)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_star_astrometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 星の位置を測る(理論下限を下回ったら、それは推定できていない印)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tree_ring_dendro.py"><img src="view2026/thumbs/all/poc_tree_ring_dendro.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_tree_ring_dendro</code></a> 年輪年代学(年数の誤差と幅の相関は別に数える)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_tree_ring_dendro" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 年輪年代学(年数の誤差と幅の相関は別に数える)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_vegetation_cover.py"><img src="view2026/thumbs/all/poc_vegetation_cover.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_vegetation_cover</code></a> 植生被覆率(被覆率が当たっていて画素が全部外れる、が実際に起きる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_vegetation_cover" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 植生被覆率(被覆率が当たっていて画素が全部外れる、が実際に起きる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_water_level.py"><img src="view2026/thumbs/all/poc_water_level.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_water_level</code></a> 河川の水位を斜め写真から測る(透視を無視した行番号は弓なりに外れる)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_water_level" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 河川の水位を斜め写真から測る(透視を無視した行番号は弓なりに外れる)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_weed_rice_ratio.py"><img src="view2026/thumbs/all/poc_weed_rice_ratio.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_weed_rice_ratio</code></a> 水田の雑草はどれだけあるか ―― 色と肌理だけで雑草の画素を分け、被度を宣言した境で 4 段階にする(学習器なし、実データは雑草イネの UAV 画像)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_weed_rice_ratio" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 水田の雑草はどれだけあるか ―― 色と肌理だけで雑草の画素を分け、被度を宣言した境で 4 段階にする(学習器なし、実データは雑草イネの UAV 画像)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>法科学・文書</b> (5)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_document_scan.py"><img src="view2026/thumbs/all/poc_document_scan.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_document_scan</code></a> 書類スキャンの台形補正と影除去(良いところ取りは無い)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_document_scan" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 書類スキャンの台形補正と影除去(良いところ取りは無い)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_forensics_roc.py"><img src="view2026/thumbs/all/poc_forensics_roc.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_forensics_roc</code></a> 画像改ざん検出の ROC(保存ボタン 1 回で何が消えるか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_forensics_roc" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 画像改ざん検出の ROC(保存ボタン 1 回で何が消えるか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fresco_craquelure.py"><img src="view2026/thumbs/all/poc_fresco_craquelure.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_fresco_craquelure</code></a> 絵画のひび割れ網(壊れるのは分岐次数だけ)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_fresco_craquelure" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 絵画のひび割れ網(壊れるのは分岐次数だけ)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_prnu_camera_fingerprint.py"><img src="view2026/thumbs/all/poc_prnu_camera_fingerprint.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_prnu_camera_fingerprint</code></a> カメラ指紋 PRNU(枚数で育ち、保存ボタンで消える)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_prnu_camera_fingerprint" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: カメラ指紋 PRNU(枚数で育ち、保存ボタンで消える)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_video_physics_consistency.py"><img src="view2026/thumbs/all/poc_video_physics_consistency.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_video_physics_consistency</code></a> 映像の物理整合性 ―― 壁を上って跳ぶ車は弾道か推力か、時間は引き延ばされていないか<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_video_physics_consistency" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 映像の物理整合性 ―― 壁を上って跳ぶ車は弾道か推力か、時間は引き延ばされていないか"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>自動運転</b> (13)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_car_parking.py"><img src="view2026/thumbs/all/poc_car_parking.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_car_parking</code></a> 車は最短でどう曲がるか —— Dubins・Reeds–Shepp の閉形式と Hybrid A* の縦列駐車<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_car_parking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 車は最短でどう曲がるか —— Dubins・Reeds–Shepp の閉形式と Hybrid A* の縦列駐車"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_crossing.py"><img src="view2026/thumbs/all/poc_driving_crossing.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_crossing</code></a> 踏切と交差点の優先 —— 直前で止まって左右を見る、警報の間は入らない、向こう側が詰まっていれば入らない、広い道へは譲る<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_crossing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 踏切と交差点の優先 —— 直前で止まって左右を見る、警報の間は入らない、向こう側が詰まっていれば入らない、広い道へは譲る"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_decisions.py"><img src="view2026/thumbs/all/poc_driving_decisions.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_decisions</code></a> 判断の場面 —— ミラーで左後方を確かめる、歩行者信号から黄を予測する、救急車に道を譲る、バスの発車を待つ<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_decisions" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 判断の場面 —— ミラーで左後方を確かめる、歩行者信号から黄を予測する、救急車に道を譲る、バスの発車を待つ"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_endless_map.py"><img src="view2026/thumbs/all/poc_driving_endless_map.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_endless_map</code></a> 終わらない地図 —— 区画を車の周りに作り足し、離れた区画は捨てて、50 km を途切れずに走る<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_endless_map" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 終わらない地図 —— 区画を車の周りに作り足し、離れた区画は捨てて、50 km を途切れずに走る"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_humanoids.py"><img src="view2026/thumbs/all/poc_driving_humanoids.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_humanoids</code></a> 横断歩道を渡るヒューマノイド —— 実在ロボット 7 機種を、車の物理は正確なまま、歩く側は安く描く<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_humanoids" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 横断歩道を渡るヒューマノイド —— 実在ロボット 7 機種を、車の物理は正確なまま、歩く側は安く描く"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_lateral.py"><img src="view2026/thumbs/all/poc_driving_lateral.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_lateral</code></a> 横の運動 —— カーブの手前で落とす、車線の中を保つ、左に寄って左折する、内輪差で巻き込まない<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_lateral" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 横の運動 —— カーブの手前で落とす、車線の中を保つ、左に寄って左折する、内輪差で巻き込まない"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_longitudinal.py"><img src="view2026/thumbs/all/poc_driving_longitudinal.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_longitudinal</code></a> 車に慣性と坂を —— 空走 + 制動で停止線の手前に止まり、坂道で止まって逆行せずに発進する(技能試験の採点)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_longitudinal" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 車に慣性と坂を —— 空走 + 制動で停止線の手前に止まり、坂道で止まって逆行せずに発進する(技能試験の採点)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_pass.py"><img src="view2026/thumbs/all/poc_driving_pass.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_pass</code></a> 追越しと見えない所 —— 見通しが足りなければ待つ、ルームミラーに映ってから戻る、環道の車を妨げない、カーブミラーは遠く見える<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_pass" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 追越しと見えない所 —— 見通しが足りなければ待つ、ルームミラーに映ってから戻る、環道の車を妨げない、カーブミラーは遠く見える"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_school.py"><img src="view2026/thumbs/all/poc_driving_school.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_school</code></a> 教習所が開校する —— 規格寸法の周回コースに車と信号を置き、LiDAR とカメラで見て、定理と恒等式で採点する<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_school" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 教習所が開校する —— 規格寸法の周回コースに車と信号を置き、LiDAR とカメラで見て、定理と恒等式で採点する"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_traffic.py"><img src="view2026/thumbs/all/poc_driving_traffic.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_traffic</code></a> 動く交通と死角 —— 路肩駐車の陰の子ども、対向車とのすれ違い、バス停、下手な運転、横断歩道で待つ人<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_traffic" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 動く交通と死角 —— 路肩駐車の陰の子ども、対向車とのすれ違い、バス停、下手な運転、横断歩道で待つ人"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_driving_weather.py"><img src="view2026/thumbs/all/poc_driving_weather.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_driving_weather</code></a> 太陽と天気 —— 朝日の逆光で信号が読めない時間帯、霧の中で見えてから止まれる速さ、雨の路面、夜の前照灯<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_driving_weather" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 太陽と天気 —— 朝日の逆光で信号が読めない時間帯、霧の中で見えてから止まれる速さ、雨の路面、夜の前照灯"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ttc_rss.py"><img src="view2026/thumbs/all/poc_ttc_rss.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_ttc_rss</code></a> 衝突までの時間と安全距離 —— τ 理論の光学流と RSS の閉形式を、教習所の世界の真値で採点する<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_ttc_rss" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 衝突までの時間と安全距離 —— τ 理論の光学流と RSS の閉形式を、教習所の世界の真値で採点する"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_world_terrain.py"><img src="view2026/thumbs/all/poc_world_terrain.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_world_terrain</code></a> 世界を広げる —— 閉形式の地形と世界座標の材質、手続きの木と歩行者で、拡大の中心を流れから取り戻す<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_world_terrain" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 世界を広げる —— 閉形式の地形と世界座標の材質、手続きの木と歩行者で、拡大の中心を流れから取り戻す"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>数学の絵</b> (7)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_beats_fringes_and_screens.py"><img src="view2026/thumbs/all/poc_beats_fringes_and_screens.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_beats_fringes_and_screens</code></a> うなりは一つ(干渉縞と印刷のモアレは同じ数学)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_beats_fringes_and_screens" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: うなりは一つ(干渉縞と印刷のモアレは同じ数学)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_calipers_under_illusion.py"><img src="view2026/thumbs/all/poc_calipers_under_illusion.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_calipers_under_illusion</code></a> 錯視で測定器を健診する(キャリパーが外すのはどこで、なぜか)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_calipers_under_illusion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 錯視で測定器を健診する(キャリパーが外すのはどこで、なぜか)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_complex_plane_fields.py"><img src="view2026/thumbs/all/poc_complex_plane_fields.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_complex_plane_fields</code></a> 複素平面を「面」で見る(位相彩色・吸引域・脱出時間・翼まわりの流れ)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_complex_plane_fields" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 複素平面を「面」で見る(位相彩色・吸引域・脱出時間・翼まわりの流れ)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_illusions_and_perpetual_drawing.py"><img src="view2026/thumbs/all/poc_illusions_and_perpetual_drawing.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_illusions_and_perpetual_drawing</code></a> 無限に描き続ける絵を、恒等式で採点する<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_illusions_and_perpetual_drawing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 無限に描き続ける絵を、恒等式で採点する"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_one_stroke_epicycles.py"><img src="view2026/thumbs/all/poc_one_stroke_epicycles.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_one_stroke_epicycles</code></a> 写真を 1 本の線にして、回る振り子に描かせる(濃淡 → 点描 → 巡回路 → フーリエ → G-code)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_one_stroke_epicycles" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 写真を 1 本の線にして、回る振り子に描かせる(濃淡 → 点描 → 巡回路 → フーリエ → G-code)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_theorems_as_pictures.py"><img src="view2026/thumbs/all/poc_theorems_as_pictures.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_theorems_as_pictures</code></a> 定理が門になる図(アポロニウス・フォード・測地ドーム・葉序・IFS・空間充填曲線)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_theorems_as_pictures" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 定理が門になる図(アポロニウス・フォード・測地ドーム・葉序・IFS・空間充填曲線)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_what_a_picture_cannot_check.py"><img src="view2026/thumbs/all/poc_what_a_picture_cannot_check.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_what_a_picture_cannot_check</code></a> 絵では確かめられないもの(力学系と極小曲面を定義と恒等式で採点する)<span class="vqw">&nbsp;<a class="vqa" href="https://furuse.work/view2026/more.html?ask=poc_what_a_picture_cannot_check" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 絵では確かめられないもの(力学系と極小曲面を定義と恒等式で採点する)"><img src="assets/img/ask.svg" alt="?" width="20" height="20"></a></span></li>
</ul>
</details>

<details class="vpoc"><summary><b>そのほか</b> (5)</summary>
<ul>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dic_stress.py"><code>poc_dic_stress</code></a> 写真対で穴あき板の表面応力変化を測る(縁では誤差の幅が当たらない)</li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_gravitational_lens_invariants.py"><img src="view2026/thumbs/all/poc_gravitational_lens_invariants.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_gravitational_lens_invariants</code></a> 重力レンズの像を、産業用の測定 op で採点する</li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_rough_contact_scratch.py"><code>poc_rough_contact_scratch</code></a> 平らな面の細い傷と測る間隔 / A narrow scratch and the measuring pitch</li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_settlement_significance.py"><img src="view2026/thumbs/all/poc_settlement_significance.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_settlement_significance</code></a> 沈下の有意性を検出限界で切る(平均は「全体が沈んだ」、LoD は「沈んだのは半分」)</li>
<li><a href="https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_star_tracker.py"><img src="view2026/thumbs/all/poc_star_tracker.jpg" alt="" width="64" height="64" loading="lazy"> <code>poc_star_tracker</code></a> 星の点像を副画素で測り、角距離で星表へ対応付けて衛星姿勢を求める</li>
</ul>
</details>

<!-- poc-index:end -->

<!-- ops-index:start -->

## オペレータを探す

**4,083 本の op ノート**(呼び出し方・型の契約・HALCON 対応・文献・来歴)と **73 本の族ガイド**があります。次元ごとの入口:

**網羅の実測**: 進化 op 949/949、型つき台帳 3111/3111、1 行ファサード `fullseye.<名前>` 881/1793。**ファサード側はまだ半分**(残りは補助関数・クラス・再輸出モジュール)。

**ノートの中身の実測**: 4083 本のうち、実行できる例が付いているのは **3942 本**(141 本は例ゼロ)、使い方の説明が 120 字以上あるのは **3874 本**(209 本は 1 行の要約だけ)。構造(呼び出し・型・次に繋がる op)は 4083 本すべてにある。

| 次元 | op 数 | 入口 |
|---|---:|---|
| `2d` — 進化する 2-D op(`fullseye.op.<名前>`) | 966 | [INDEX](ops/2d/INDEX.md) |
| `drive` | 797 | [INDEX](ops/drive/INDEX.md) |
| `optics` — レンズ・収差・光線追跡・照明設計 | 519 | [INDEX](ops/optics/INDEX.md) · [ガイド](ops/optics/guides/optics_imaging.md) |
| `3d` — 点群 / メッシュ / 体積 / SDF / 6-DoF | 423 | [INDEX](ops/3d/INDEX.md) |
| `math` — 数値・線形代数 | 119 | [INDEX](ops/math/INDEX.md) · [ガイド](ops/math/guides/math_metrology.md) |
| `reprconv` — 表現の橋渡し(型と型のあいだ) | 63 | [INDEX](ops/reprconv/INDEX.md) |
| `spc` | 61 | [INDEX](ops/spc/INDEX.md) |
| `annotate` — 図注(軸・凡例・注記) | 59 | [INDEX](ops/annotate/INDEX.md) · [ガイド](ops/annotate/guides/figure_annotation.md) |
| `segmentation` | 59 | [INDEX](ops/segmentation/INDEX.md) · [ガイド](ops/segmentation/guides/halcon_segmentation.md) |
| `oned` | 52 | [INDEX](ops/oned/INDEX.md) |
| `mv` | 48 | [INDEX](ops/mv/INDEX.md) · [ガイド](ops/mv/guides/machine_vision_classics.md) |
| `gfx2d` — 描画 | 44 | [INDEX](ops/gfx2d/INDEX.md) |
| `tomography` — 断層 | 44 | [INDEX](ops/tomography/INDEX.md) |
| `generative` | 42 | [INDEX](ops/generative/INDEX.md) · [ガイド](ops/generative/guides/generative_art.md) |
| `imgmetrics` — 画質の指標 | 42 | [INDEX](ops/imgmetrics/INDEX.md) · [ガイド](ops/imgmetrics/guides/image_difference_metrics.md) |
| `shape2d` — 2-D の形の記述とワープ | 38 | [INDEX](ops/shape2d/INDEX.md) · [ガイド](ops/shape2d/guides/shape_description_2d.md) |
| `calib` | 33 | [INDEX](ops/calib/INDEX.md) · [ガイド](ops/calib/guides/camera_calibration.md) |
| `symbol` | 33 | [INDEX](ops/symbol/INDEX.md) · [ガイド](ops/symbol/guides/symbol_reading.md) |
| `piv` — 粒子画像流速測定 + DIC | 32 | [INDEX](ops/piv/INDEX.md) · [ガイド](ops/piv/guides/piv_displacement.md) |
| `acoustics` — 音響 | 28 | [INDEX](ops/acoustics/INDEX.md) · [ガイド](ops/acoustics/guides/acoustic_condition_monitoring.md) |
| `conngraph` | 28 | [INDEX](ops/conngraph/INDEX.md) · [ガイド](ops/conngraph/guides/conngraph.md) |
| `fileio` | 28 | [INDEX](ops/fileio/INDEX.md) |
| `dem` — 地形 | 25 | [INDEX](ops/dem/INDEX.md) · [ガイド](ops/dem/guides/dem_terrain_analysis.md) |
| `printpath` | 23 | [INDEX](ops/printpath/INDEX.md) · [ガイド](ops/printpath/guides/printpath.md) |
| `flyvision` | 22 | [INDEX](ops/flyvision/INDEX.md) · [ガイド](ops/flyvision/guides/fly_vision.md) |
| `graph` | 20 | [INDEX](ops/graph/INDEX.md) |
| `specular` — 鏡面分離 | 20 | [INDEX](ops/specular/INDEX.md) · [ガイド](ops/specular/guides/specular_photometric.md) |
| `blob` — 2-D の連結成分解析 | 19 | [INDEX](ops/blob/INDEX.md) · [ガイド](ops/blob/guides/blob_analysis.md) |
| `measure1d` — サブピクセル計測 | 19 | [INDEX](ops/measure1d/INDEX.md) · [ガイド](ops/measure1d/guides/subpixel_measuring.md) |
| `quat` — 四元数・単元信号 | 19 | [INDEX](ops/quat/INDEX.md) · [ガイド](ops/quat/guides/quaternion_monogenic.md) |
| `multivar` | 18 | [INDEX](ops/multivar/INDEX.md) · [ガイド](ops/multivar/guides/design_of_experiments.md) |
| `camview` — カメラの目 | 17 | [INDEX](ops/camview/INDEX.md) |
| `lightfield` — ライトフィールド | 17 | [INDEX](ops/lightfield/INDEX.md) · [ガイド](ops/lightfield/guides/lightfield_depth.md) |
| `photon` — 光子計数 / dToF | 17 | [INDEX](ops/photon/INDEX.md) · [ガイド](ops/photon/guides/photon_timeresolved.md) |
| `imgforensics` — 改ざん検出 | 16 | [INDEX](ops/imgforensics/INDEX.md) |
| `shapestat` — 形態統計 | 16 | [INDEX](ops/shapestat/INDEX.md) · [ガイド](ops/shapestat/guides/shape_statistics.md) |
| `videostream` — 動画ストリーム | 16 | [INDEX](ops/videostream/INDEX.md) · [ガイド](ops/videostream/guides/video_streaming.md) |
| `astrostack` — 天体スタック | 14 | [INDEX](ops/astrostack/INDEX.md) |
| `emproof` | 14 | [INDEX](ops/emproof/INDEX.md) · [ガイド](ops/emproof/guides/emproof.md) |
| `live4d` | 14 | [INDEX](ops/live4d/INDEX.md) · [ガイド](ops/live4d/guides/live4d.md) |
| `matchreg` | 14 | [INDEX](ops/matchreg/INDEX.md) · [ガイド](ops/matchreg/guides/matching_registration.md) |
| `colortransport` — 色の輸送 | 13 | [INDEX](ops/colortransport/INDEX.md) |
| `profile` — 断面形状 | 12 | [INDEX](ops/profile/INDEX.md) · [ガイド](ops/profile/guides/profile_metrology.md) |
| `volcolor` — 体積の色 | 11 | [INDEX](ops/volcolor/INDEX.md) |
| `llmcore` | 10 | [INDEX](ops/llmcore/INDEX.md) · [ガイド](ops/llmcore/guides/llmcore.md) |
| `simcal` | 10 | [INDEX](ops/simcal/INDEX.md) · [ガイド](ops/simcal/guides/sim_to_real_calibration.md) |
| `vx` | 10 | [INDEX](ops/vx/INDEX.md) · [ガイド](ops/vx/guides/openvx_ports.md) |
| `geocam` | 9 | [INDEX](ops/geocam/INDEX.md) · [ガイド](ops/geocam/guides/geocam.md) |
| `interferometry` — 干渉計 | 9 | [INDEX](ops/interferometry/INDEX.md) · [ガイド](ops/interferometry/guides/coherence_scanning.md) |
| `motionmag` — モーション拡大 | 9 | [INDEX](ops/motionmag/INDEX.md) · [ガイド](ops/motionmag/guides/motion_magnification.md) |
| `roughness` — 表面粗さ | 9 | [INDEX](ops/roughness/INDEX.md) · [ガイド](ops/roughness/guides/surface_roughness.md) |
| `acceptance` | 8 | [INDEX](ops/acceptance/INDEX.md) · [ガイド](ops/acceptance/guides/optical_3d_acceptance.md) |
| `aoi` | 8 | [INDEX](ops/aoi/INDEX.md) · [ガイド](ops/aoi/guides/aoi_frontend.md) |
| `rangedoppler` — FMCW レンジドップラー | 8 | [INDEX](ops/rangedoppler/INDEX.md) · [ガイド](ops/rangedoppler/guides/fmcw_range_doppler.md) |
| `solidconv` — 平らな形と立体の行き来 | 8 | [INDEX](ops/solidconv/INDEX.md) |
| `planeconv` — 平面の上の行き来 | 7 | [INDEX](ops/planeconv/INDEX.md) |
| `codematch` | 6 | [INDEX](ops/codematch/INDEX.md) · [ガイド](ops/codematch/guides/robust_code_matching.md) |
| `converge` | 6 | [INDEX](ops/converge/INDEX.md) · [ガイド](ops/converge/guides/convergent_computation.md) |
| `posetree` — 座標の木 | 6 | [INDEX](ops/posetree/INDEX.md) |
| `videocube` | 6 | [INDEX](ops/videocube/INDEX.md) · [ガイド](ops/videocube/guides/videocube.md) |
| `fit` | 5 | [INDEX](ops/fit/INDEX.md) |
| `residue` | 5 | [INDEX](ops/residue/INDEX.md) |
| `cadmap` — CAD 対応づけ | 4 | [INDEX](ops/cadmap/INDEX.md) |
| `text` | 3 | [INDEX](ops/text/INDEX.md) |
| `pharma` | 2 | [INDEX](ops/pharma/INDEX.md) |
| `display` | 1 | [INDEX](ops/display/INDEX.md) |

名前で引くなら `py -3.11 imgevolve.py ops --search edge`、全 op の対応表は [OP_CATALOG.md](OP_CATALOG.md)、次元をまたぐ入口は [ops/INDEX.md](ops/INDEX.md)。

**AI から引くなら**: 機械可読の索引 [`OP_INDEX.json`](OP_INDEX.json)、使い方は [AI_RAG_GUIDE.md](AI_RAG_GUIDE.md)(`pip install fullseye` → `fullseye-rag search "エッジ"`、Claude Code なら `py -3.11 tools/setup_claude_rag.py`)。

<!-- ops-index:end -->

<!-- capi:start -->

## C / C++ から使う

Fullseye の op のうち **807** 個(C SDK の台帳 954 行中)を C の関数として呼べる、開発用のプレビュー SDK です(C++ には RAII の薄い層 `fullseye.hpp`)。pybind11 で **CPython 3.11 を同じプロセスに埋め込む**方式なので、ビルドにも実行にも、Fullseye を入れた Python 3.11 の環境が要ります(Python 無しでは動きません)。DLL は配りません —— ヘッダ・ブリッジのソース・CMake の設定が `pip install fullseye` に入っていて、利用者のコンパイラでビルドします。

ビルドは 3 行です:

```text
pip install fullseye
cmake -S . -B build -Dfullseye_DIR="$(python -m fullseye.sdk --cmakedir)"
cmake --build build
```

| 環境 | コンパイラ | 確かめ方 |
|---|---|---|
| Linux | GCC | CI が push と PR のたびにビルド・実行し、Python と照合 |
| Windows(CI の windows-2022) | MSVC(Visual Studio 2022)・MinGW-w64 gcc(ランナーに入っている版) | CI が push と PR のたびにビルド・実行し、Python と照合 |
| Windows 11 x64 | MSVC 19.38・19.44(Visual Studio 2022 / Build Tools 2022、Release と Debug) | 2026-11-30 に 1 台で実測: ビルド・実行し、出力が Python と一致 |
| Windows 11 x64 | MinGW-w64 gcc 16.1.0(WinLibs、UCRT) | 同上 |

実測の条件は CPython 3.11.9 x64・pybind11 2.13.6・CMake 4.4.1。1.2.1 からは、Visual Studio 2022 に同梱の CMake 3.31 でも configure できます(1.2.0 を Windows で使うときは **CMake 4 系**で。回避の仕方と、まだ確かめていない環境は [C_API.md](C_API.md#compilers) に)。

<details markdown="1">
<summary>最小の C の例を開く(hello.c の実物、43 行)</summary>

[`examples/c_api/hello_c/hello.c`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/c_api/hello_c/hello.c) の実物です。同じフォルダの [`CMakeLists.txt`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/c_api/hello_c/CMakeLists.txt) と一緒に写して使います。

```c
#include <fullseye.h>

#include <stdio.h>

int main(void) {
    const double pixels[] = {0.0, 0.2, 0.0, 0.2, 1.0, 0.2, 0.0, 0.2, 0.0};
    fs_init_options_t options = FS_INIT_OPTIONS_INIT;
    fs_runtime_t *runtime = NULL;
    fs_result_id_t result = 0u;
    fs_input_n_t image = FS_INPUT_N_INIT;
    image.image.data = pixels;
    image.image.data_bytes = sizeof(pixels);
    image.image.width = 3;
    image.image.height = 3;
    image.image.row_stride_bytes = 3 * (int64_t)sizeof(double);

    if (fs_runtime_create(&options, &runtime) != FS_OK
        || fs_call_id_n(runtime, "registry:gaussian", sizeof("registry:gaussian") - 1u,
                        &image, 1, "{\"a\":0.5}", sizeof("{\"a\":0.5}") - 1u,
                        &result) != FS_OK) {
        char message[1024] = {0};
        fs_last_error(runtime, message, sizeof(message));
        fprintf(stderr, "Fullseye error: %s\n", message);
        fs_runtime_destroy(runtime);
        return 1;
    }
    {
        size_t count = 0u;
        const fs_status_t status = fs_result_count_n(result, &count);
        fs_image_view_t filtered = FS_IMAGE_VIEW_INIT;
        double sum = 0.0;
        if (status == FS_OK && fs_result_image_n(result, 0u, &filtered) == FS_OK) {
            const double *values = (const double *)filtered.data;
            for (int64_t row = 0; row < filtered.height; ++row)
                for (int64_t column = 0; column < filtered.width; ++column)
                    sum += values[row * (filtered.row_stride_bytes / (int64_t)sizeof(double)) + column];
        }
        printf("result_count=%zu output_sum=%.17g\n", count, sum);
        (void)fs_result_release_n(result);
        fs_runtime_destroy(runtime);
        return status == FS_OK && count == 1u ? 0 : 1;
    }
}
```

</details>

- 使い方の全文(対応コンパイラ・Windows の手順・うまく動かないとき): [C_API.md](C_API.md)
- C から呼べる op の一覧: [C_API_OPS.md](C_API_OPS.md)
- そのまま写して使える例: [examples/c_api](https://github.com/furuse-kazufumi/fullseye/tree/master/examples/c_api) —— C は [hello_c](https://github.com/furuse-kazufumi/fullseye/tree/master/examples/c_api/hello_c)、C++ は [hello_cpp](https://github.com/furuse-kazufumi/fullseye/tree/master/examples/c_api/hello_cpp)、Studio で保存したパイプラインを C++ から動かす例は [hello_pipeline](https://github.com/furuse-kazufumi/fullseye/tree/master/examples/c_api/hello_pipeline)

<!-- capi:end -->

## 使い方（ユーザー向け・まずこの 4 つ）

| ドキュメント | 内容 |
|---|---|
| **[GETTING_STARTED.md](GETTING_STARTED.md)** | 5 分ではじめる: インストール → 最初のパイプライン → Studio/CLI/コードで実行 → 結果を見る |
| **[INSTALL.md](INSTALL.md)** | 環境構築の完全ガイド: 前提・`pip install -e .` と extras の使い分け・Windows/Linux インストーラ・最小構成/組み込み・トラブルシュート |
| **[STUDIO_GUIDE.md](STUDIO_GUIDE.md)** | Fullseye Studio 完全ガイド: 3 パネル・オペレータブラウザ・ステップ実行・つまみ・Inspector・知覚パネル・Command palette・ショートカット・Export |
| **[ENGINE.md](ENGINE.md)** | FullseyeEngine（設計 → 実行）: 全メソッド・Python からの利用・CLI `run`・他プロジェクトからの呼び出し |

---

## オペレータ / API リファレンス

| ドキュメント | 内容 |
|---|---|
| [OPERATORS.md](OPERATORS.md) | 2-D registry の全オペレータのカタログ（数とカテゴリ数は本文 1 行目、sort 別、HALCON/OpenCV/scikit-image/MATLAB の対応 API） |
| [EXAMPLES.md](EXAMPLES.md) | オペレータ別のサンプルコード（他ライブラリとの等価呼び出し付き） |
| [OP_INDEX.json](OP_INDEX.json) | 機械可読なオペレータ索引（`imgevolve.py index` で再生成） |
| [ADDING_OPS.md](ADDING_OPS.md) | 新しいオペレータの追加方法（進化・codegen・カタログ・索引が自動追従） |
| [../examples/README.md](../examples/README.md) | 実行可能なエンドツーエンドのサンプルスクリプト集 |

## 知覚スタック（ロボティクス/ビジョン）

| ドキュメント | 内容 |
|---|---|
| [PERCEPTION.md](PERCEPTION.md) | 知覚スタック 1 枚リファレンス（stereo / terrain / detect / registration / pose / flow / motion） |
| [PERCEPTION_REALDATA.md](PERCEPTION_REALDATA.md) | 実写クリップでの計測結果（ビデオ I/O + honest な実測値） |

## HALCON パリティ / 被覆（honest disclosure）

| ドキュメント | 内容 |
|---|---|
| [HALCON_PARITY.md](HALCON_PARITY.md) | 「名前だけ」でなく実際に同じ処理ができるかの genuine 実装状況（1016/2313） |
| [HALCON_COVERAGE.md](HALCON_COVERAGE.md) | 公式リファレンス（v2605）を実スクレイプした被覆計測 |
| [LIB_COVERAGE.md](LIB_COVERAGE.md) | 多ライブラリ横断被覆（HALCON 以外の distinctive op 取り込み） |
| [PARITY_CROSSBACKEND.md](PARITY_CROSSBACKEND.md) | 独立実装（scipy/cv2/skimage）同士のクロスバックエンド一致による parity 実証 |

## 品質 / 来歴 / 再現

| ドキュメント | 内容 |
|---|---|
| [ACCURACY_BENCH.md](ACCURACY_BENCH.md) | 進化 champion vs null（holdout）の常設精度テーブル |
| [CHAIN_FUZZ.md](CHAIN_FUZZ.md) | 連鎖ファザー（op を鎖にして揺さぶる第三の品質保証層。拡散→収束→最小再現） |
| [EVOLUTION_ENVIRONMENT.md](EVOLUTION_ENVIRONMENT.md) | 進化型アルゴリズム開発環境（拡散→収縮→昇格。counterfactual utility ゲートと 2 つの op 宇宙の橋） |
| [PROVENANCE.md](PROVENANCE.md) | 公開アルゴリズムからの自作である旨の来歴 |
| [REFERENCES.md](REFERENCES.md) | 各オペレータの文献的裏付け |
| [REPRODUCE.md](REPRODUCE.md) | seed 駆動・決定論的な数値の再現手順 |
| [STATUS.md](STATUS.md) | プロジェクトの現在地・計画（plan_ref） |

## リリースノート / 設計

| ドキュメント | 内容 |
|---|---|
| [V13.md](V13.md) | v13 = 実用化 + クロスプロジェクト packaging + 知覚スタック |
| [V14.md](V14.md) | v14 = 知覚スタック完成（モーション + 堅牢化） |
| [STUDIO_UX.md](STUDIO_UX.md) | Fullseye Studio の UX/デザイン改善の意図と背景 |

---

## クイックコマンド

### インストール直後の最初の 1 分

`pip install` はファイルを置くだけです。使える状態にするには、次の **1 コマンド** を実行します。

```powershell
fullseye setup          # 環境を調べ、1 問ずつ聞きます(Enter = 既定)
```

Python / fullseye / Qt / 任意依存 / Claude Code 連携の状態を表示し、用途(Studio・Python・AI)を聞いて、
**Fullseye Studio をスタートメニューに登録**(Linux ではアプリケーションメニュー)、足りない任意パッケージの導入
(実行する `pip` コマンドを見せてから実行)、最後に「やったこと」と「次の一手」を出します。`--yes` は全部既定で無人実行、
`--dry-run` は予定だけ表示、`--lang ja|en` で言語指定。標準入力が端末でない(CI・パイプ)ときは質問せず案内だけ出します。
引数なしの `fullseye` は setup を始めず、どこから始めるかの短い 1 ページ(Studio・op の検索・AI エージェント・文書検索・`fullseye doctor`・`fullseye guide`・`fullseye setup --yes`)を出すだけです。1 つずつやる場合:

| やりたいこと | 実行 |
|---|---|
| 画面で触る | `fullseye-studio`（標準の `pip install fullseye` に含まれる） |
| スタートメニュー / デスクトップに置く | `fullseye-studio --install-shortcuts`(`--desktop` を足すとデスクトップにも)、戻す = `--remove-shortcuts` |
| Python から 3 行で | `import fullseye, numpy as np` / `img = np.random.rand(64, 64)` / `fullseye.apply(img, "sobel_amp")` |
| AI(Claude Code)から | `fullseye-rag`(skill)と `fullseye setup`(MCP サーバを `claude mcp add --scope user fullseye -- <fullseye-mcp の絶対パス>` で登録) |

### アンインストール

```powershell
fullseye setup --uninstall      # setup が作った物を並べて見せ、聞いてから消し、最後に pip uninstall(--yes / --dry-run 可)
```

消すのは**台帳**(`%LOCALAPPDATA%\Fullseye\setup\install_ledger.json`、Linux は `~/.local/share/fullseye/`)に載った物だけです。
Studio の設定とキャッシュは既定で残し、聞いたときだけ消します。`pip uninstall` は、実行中の `fullseye.exe` を Windows が
消せないため、このコマンドが終わった後に別プロセスで走ります。Windows ではショートカットを登録すると
**設定 > アプリ > インストールされているアプリ > Fullseye** にも出ます。その項目は setup フォルダの `fullseye-uninstall.cmd` を呼び、
venv や Python を消した後(`python.exe` が在っても、venv の元の Python が無くて起動できない場合も)でも動きます。Claude Code の skill は別の問いで、
`SKILL.md` を手で編集していれば既定では残します。

台帳は**消す前に中身を検証**します。消すのは setup 自身が作る名前と置き場(`Fullseye Studio.lnk`・`fullseye.ico`・
`fullseye-uninstall.cmd`・Linux の `fullseye-studio.desktop` と png、スタートメニューの `Fullseye` フォルダ、setup フォルダ)と、
完全一致の `Uninstall\Fullseye` キーだけです。手で書き換えた台帳にあるそれ以外の物や、別の Python 環境(venv A と venv B)が作った物は、
`--yes` でも消さずに「台帳にあるが消さなかったもの」として表示します。壊れた台帳は警告して「台帳なし」として扱います。
`pip uninstall` の段は、この Python に pip があり、入っている `fullseye` が動いている物と同じ場所のときだけ出します
(そうでなければ `uv pip uninstall` のコマンドを案内し、終了コード 3 で終わります)。

`fullseye setup --uninstall` の**終了コード**: `0` = 選んだ物を全部消した(pip の段が要る場合は起動した)/ `--dry-run`・端末なしで何もしていない /
pip の段が要らない(この Python に fullseye が pip で入っていない、または入っているのが動いている物と別のコピー)。`1` = 消せなかった項目がある、
または台帳に許可外の項目があった(書き換えた台帳)。`3` = 登録は消したが pip の段を出せず(この Python に pip が無い = uv の venv など)、
fullseye 本体が残っている — 案内された `uv pip uninstall` を実行してください。`fullseye setup` 本体は、選んだ段(依存の導入・ショートカット・
RAG skill・Studio を開く)のどれかが失敗すれば `1`、全部できれば `0` です。

**既知の制約**(直していません・未確認): (1) Microsoft Store 版 Python(MSIX)では `%APPDATA%` / `%LOCALAPPDATA%` への書き込みが
私的な領域に振り替えられ、スタートメニューやアプリの一覧に出ない可能性があります。(2) conda の `pythonw.exe` を環境を有効にせず
起動すると DLL が見つからないことがあります。(3) `.lnk` に AppUserModelID を書いていないので、タスクバーのピン留めとの結びつきは未確認です。


**先に `pip uninstall fullseye` を手でやってしまった場合:** pip はショートカットなど setup が作った物を**消しません**。
次を手で消してください(在る物だけ)。

* スタートメニュー: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Fullseye\`(`install\install.ps1` を使った場合は `Programs\` 直下の `Fullseye Studio.lnk` も)
* デスクトップ: `Fullseye Studio.lnk`
* `%LOCALAPPDATA%\Fullseye\setup\`(アイコンと台帳)、キャッシュ `%LOCALAPPDATA%\Fullseye\`(op_help-*、backend_probe.json*)
* レジストリ(Windows): `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Fullseye`(アプリ一覧の項目)、Studio の設定 `HKCU\Software\Fullseye\Studio`
* Claude Code: `~/.claude/skills/fullseye-ops/`、MCP は登録していれば `claude mcp remove fullseye`
* Linux: `~/.local/share/applications/fullseye-studio.desktop`、`~/.local/share/icons/hicolor/256x256/apps/fullseye-studio.png`、
  `~/.config/Fullseye/Studio.conf`、`~/.cache/fullseye/`


```powershell
py -3.11 -m pip install -e ".[opencv,gui]"     # 導入（画像 I/O + Studio）
py -3.11 studio.py                              # Fullseye Studio を起動（= fullseye-studio）
py -3.11 imgevolve.py ops --search edge         # オペレータ検索（= fullseye ops --search edge）
py -3.11 imgevolve.py apply gauss_filter in.png out.png --a 0.6
py -3.11 imgevolve.py run pipeline.json in.png --out result.png
py -3.11 imgevolve.py coverage                  # honest な被覆数
```

Python から:

```python
import fullseye, numpy as np
out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])
eng = fullseye.FullseyeEngine.load("pipeline.json"); result = eng.run(frame)
```

---

![古典的な 2-D ビジョン op の実出力](articles/assets/vision_ops_montage.png)

*古典的な 2-D ビジョン op の実出力*

![Physical AI とセンサ模倣の実出力](articles/assets/physical_ai_montage.png)

*Physical AI とセンサ模倣の実出力*

<!-- docmap:start -->

## ドキュメント地図 — 全 377 本

**索引から 1 本も辿れない文書を作らない**ための全体地図です(`docs/ops/` の op ノート 4,083 本と族ガイド 73 本は上の「オペレータを探す」から、記事は [articles/](articles/README.md) から辿れます)。到達できない文書が 1 本でもあれば `tests/test_docs_index_reachable.py` が落ちます。**本文はほとんどが日本語**です。

**はじめに・使い方**(13)

| 文書 | 内容 |
|---|---|
| [`GETTING_STARTED.md`](GETTING_STARTED.md) | はじめかた（5分で動かす） |
| [`INSTALL.md`](INSTALL.md) | インストール / 環境構築 完全ガイド |
| [`STUDIO_GUIDE.md`](STUDIO_GUIDE.md) | Fullseye Studio 完全ガイド |
| [`STUDIO_UX.md`](STUDIO_UX.md) | Fullseye Studio — UX & design pass (v15) |
| [`EXAMPLES.md`](EXAMPLES.md) | imgevolve — sample code (cross-library recipes) |
| [`EXAMPLES_3D.md`](EXAMPLES_3D.md) | Fullseye 3-D ビジョン — 事例ギャラリー(EXAMPLES_3D) |
| [`GALLERY.md`](GALLERY.md) | Fullseye ギャラリー / Gallery |
| [`REPRODUCE.md`](REPRODUCE.md) | Reproducing the numbers |
| [`CONSUMER_APPLICATIONS.md`](CONSUMER_APPLICATIONS.md) | Fullseye — per-project applications (honest, 2026-08-15) |
| [`3DGS_USAGE.md`](3DGS_USAGE.md) | Fullseye 3DGS ― 使い方(1コマンド) |
| [`TERRAIN_WALK.md`](TERRAIN_WALK.md) | 地形の上を歩かせる(sim-native, GPU 不要) |
| [`GSPLAT_NATIVE_WINDOWS.md`](GSPLAT_NATIVE_WINDOWS.md) | gsplat native を Windows(RTX 5090 / torch cu128)でビルドする — 実証済み手順 |
| [`PARAM_BUNDLE.md`](PARAM_BUNDLE.md) | パラメータを束で持ち、ファイルから読んで op に渡す |

**オペレータのリファレンス**(11)

| 文書 | 内容 |
|---|---|
| [`OPERATORS.md`](OPERATORS.md) | imgevolve — cross-library operator catalog |
| [`OP_CATALOG.md`](OP_CATALOG.md) | Fullseye Operator Catalog — AI capability ledger |
| [`OP_CATALOG.en.md`](OP_CATALOG.en.md) | Fullseye Operator Catalog — AI capability ledger |
| [`OP_CATALOG.zh.md`](OP_CATALOG.zh.md) | Fullseye Operator Catalog — AI capability ledger |
| [`OP_COMBINATION_MATRIX.md`](OP_COMBINATION_MATRIX.md) | fullseye 3D op × op 組み合わせマトリクス(実現性 × 差別化で優先度化) |
| [`CONVERSION_MATRIX.md`](CONVERSION_MATRIX.md) | 型変換の行列 ―― 穴と不具合の点検 |
| [`CONNECTIVITY.md`](CONNECTIVITY.md) | Fullseye connectivity — devices, cameras & industrial protocols |
| [`MATCH_3D_MATRIX.md`](MATCH_3D_MATRIX.md) | fullseye 3D ビジョン・ツールキット(Physical AI 向け、HALCON/OpenCV 差別化) |
| [`GENERAL_ALGORITHMS.md`](GENERAL_ALGORITHMS.md) | 汎用アルゴリズムを実装可能にする — algo-c 対応ロードマップ |
| [`ADDING_OPS.md`](ADDING_OPS.md) | Adding an operator |
| [`WAVE0_STABLE_SLOTS.md`](WAVE0_STABLE_SLOTS.md) | Wave-0: stable op slots + name-pinned champions |

**AI から引く(RAG)**(1)

| 文書 | 内容 |
|---|---|
| [`AI_RAG_GUIDE.md`](AI_RAG_GUIDE.md) | Fullseye を AI アシスタントの RAG にする手順(Claude Code 向け) |

**文献層(製造・運転・光学計測の知識 → 使う op)**(9)

| 文書 | 内容 |
|---|---|
| [`literature/INDEX.md`](literature/INDEX.md) | 文献層 —— RAD コーパスからの、op に繋がる来歴つき要約 |
| [`literature/mech_design.md`](literature/mech_design.md) | 文献層: メカ設計(機械設計) |
| [`literature/mechatronics_parts.md`](literature/mechatronics_parts.md) | 文献層: メカトロ部品(アクチュエータ・センサ・電気部品) |
| [`literature/manufacturing_processes.md`](literature/manufacturing_processes.md) | 文献層: 製造工程(あらゆる製造技術の開発に) |
| [`literature/driving_simulation.md`](literature/driving_simulation.md) | 文献層: 運転のシミュレーションと評価 |
| [`literature/sensor_simulation.md`](literature/sensor_simulation.md) | 文献層: センサーの模擬(カメラ・LiDAR・レーダー) |
| [`literature/optical_metrology.md`](literature/optical_metrology.md) | 文献層: 光学計測と外観検査の信頼性(厳選) |
| [`literature/OSS_LANDSCAPE.md`](literature/OSS_LANDSCAPE.md) | 既存 OSS の地図 —— すでにある道具と、Fullseye との繋ぎ方 |
| [`literature/oss_landscape_notes.md`](literature/oss_landscape_notes.md) | OSS landscape notes (verified 2026-09-21) |

**知覚・センサ**(7)

| 文書 | 内容 |
|---|---|
| [`PERCEPTION.md`](PERCEPTION.md) | Fullseye perception stack — one-page reference |
| [`PERCEPTION_PHYSICAL_AI.md`](PERCEPTION_PHYSICAL_AI.md) | Physical-AI perception pipeline (fullseye / imgevolve, v18.3, 2026-08-15) |
| [`PERCEPTION_REALDATA.md`](PERCEPTION_REALDATA.md) | v15 — perception stack on real footage (video I/O + honest field measurements) |
| [`SENSOR_PLAYBOOK.md`](SENSOR_PLAYBOOK.md) | Fullseye Sensor Playbook — センサー種別ごとの推奨 op パイプライン |
| [`HIGHSPEED_VISION.md`](HIGHSPEED_VISION.md) | 高速ビジョン(1ms 視覚フィードバック)を物理シミュ上でやる — 計画 |
| [`SAMPLE_IMAGE_REFERENCES.md`](SAMPLE_IMAGE_REFERENCES.md) | Sample images — provenance, source papers & public repositories |
| [`BBB_SENSING.md`](BBB_SENSING.md) | BBB sensing — 複眼光場 × コネクトーム(研究方向) |

**HALCON との対応**(6)

| 文書 | 内容 |
|---|---|
| [`HALCON_PARITY.md`](HALCON_PARITY.md) | HALCON parity — what imgevolve genuinely DOES (not just names) |
| [`HALCON_COVERAGE.md`](HALCON_COVERAGE.md) | HALCON operator coverage (measured vs the real reference) |
| [`HALCON_COVERAGE_HONEST.md`](HALCON_COVERAGE_HONEST.md) | HALCON カバレッジ — honest な分母(2026-08-18 更新) |
| [`HDEVELOP_FIDELITY.md`](HDEVELOP_FIDELITY.md) | Fullseye Studio — HDevelop 忠実化スペック(北極星) |
| [`HDEVELOP_DEV_OPS.md`](HDEVELOP_DEV_OPS.md) | HDevelop `dev_*` operator family — the UI/display control surface (Studio 北極星) |
| [`LIB_COVERAGE.md`](LIB_COVERAGE.md) | Multi-library coverage (imgevolve is not HALCON-only) |

**Fullseye Script**(3)

| 文書 | 内容 |
|---|---|
| [`FSCRIPT_DECISION.md`](FSCRIPT_DECISION.md) | Fullseye Script / Runtime — 要件定義と基本設計(確定案) |
| [`FSCRIPT_LANGUAGE.md`](FSCRIPT_LANGUAGE.md) | Fullseye Script — 言語 / ランタイム / ウォッチ IDE 設計仕様(北極星) |
| [`FSCRIPT_MEASUREMENTS.md`](FSCRIPT_MEASUREMENTS.md) | Fullseye Runtime — 実測記録 (2026-08-15) |

**品質・正直さ**(14)

| 文書 | 内容 |
|---|---|
| [`KNOWN_ISSUES.md`](KNOWN_ISSUES.md) | Known Issues — 調べた欠陥の記録(2026-08-30 開始、最終の節は §53 = 2026-11-24) |
| [`STATUS.md`](STATUS.md) | imgevolve — status / plan (plan_ref) |
| [`ACCURACY_BENCH.md`](ACCURACY_BENCH.md) | Accuracy benchmark — champion vs null (holdout) |
| [`BENCH_VS_OPENCV.md`](BENCH_VS_OPENCV.md) | imgevolve GPU op vs OpenCV(CPU)処理速度ベンチ |
| [`PARITY_CROSSBACKEND.md`](PARITY_CROSSBACKEND.md) | Cross-backend parity — independent implementations agree at the tested points |
| [`CHAIN_FUZZ.md`](CHAIN_FUZZ.md) | 連鎖ファザー(chain fuzz)— op を鎖にして揺さぶる第三の品質保証層 |
| [`PROVENANCE.md`](PROVENANCE.md) | Provenance |
| [`OP_COUNT_HISTORY.md`](OP_COUNT_HISTORY.md) | op の数の推移(版ごと) / Operator counts by version |
| [`REFERENCES.md`](REFERENCES.md) | imgevolve — operator research provenance |
| [`AUDIT_2026_08_12.md`](AUDIT_2026_08_12.md) | imgevolve implementation audit — 2026-08-12 |
| [`RELEASE_CHECKLIST.md`](RELEASE_CHECKLIST.md) | リリース手順書 — 同じ間違いを繰り返さないための門 |
| [`I18N.md`](I18N.md) | Fullseye の多言語対応 — 全体設計 / Internationalisation design |
| [`VALIDATION_CONTRIBUTING.md`](VALIDATION_CONTRIBUTING.md) | 実機・実データでの検証を報告する |
| [`POC_QUALITY_CRITERIA.md`](POC_QUALITY_CRITERIA.md) | PoC・図・動画・展示の判断基準(依頼する人と作る人の両方へ) |

**性能・GPU**(4)

| 文書 | 内容 |
|---|---|
| [`GPU_ACCEL_PLAN.md`](GPU_ACCEL_PLAN.md) | op の GPU 化ロードマップ(E2E の本丸) |
| [`GPU_OPTIMIZATION_PATTERNS.md`](GPU_OPTIMIZATION_PATTERNS.md) | GPU 最適化デザインパターン・カタログ(RTX 5090 / Blackwell sm_120 向け) |
| [`design/FAST_TWINS.md`](design/FAST_TWINS.md) | CPU 高速 twin(`fast.py`)— 実装記録と実測(2026-09-03) |
| [`design/PERF_MEMORY_VIDEO_SURVEY.md`](design/PERF_MEMORY_VIDEO_SURVEY.md) | op の高速化・省メモリ化・動画処理 — 実測にもとづく調査報告(2026-09-03) |

**設計・アーキテクチャ**(7)

| 文書 | 内容 |
|---|---|
| [`ENGINE.md`](ENGINE.md) | FullseyeEngine — 設計したパイプラインを実行するランタイム |
| [`EVOLUTION_ENVIRONMENT.md`](EVOLUTION_ENVIRONMENT.md) | 進化型アルゴリズム開発環境 — 拡散・収縮・昇格 |
| [`INTEGRATION.md`](INTEGRATION.md) | Depending on Fullseye from another project (stability contract) |
| [`UNIFIED_API_REQUIREMENTS.md`](UNIFIED_API_REQUIREMENTS.md) | Fullseye 統一インターフェース — 要件定義書 (v0.1, 2026-08-18) |
| [`design/TRIZ_DESIGN_PATTERN_MATRIX.md`](design/TRIZ_DESIGN_PATTERN_MATRIX.md) | TRIZ 40 発明原理 × ソフトウェア設計パターン × コンテナ型 — 構造選択マトリクス(fullseye) |
| [`EVIS_VISION_OSS_GAP.md`](EVIS_VISION_OSS_GAP.md) | evis の視覚部品 — OSS/ROS2 ギャップ分析 (2026-08-17) |
| [`INDUSTRY_SIGNALS.md`](INDUSTRY_SIGNALS.md) | 業界シグナル — 展示会・アワードを op 発想の恒常的な入力にする |

**作業記録・計画(履歴。**その日付時点の値**で、いまの値ではない)**(11)

| 文書 | 内容 |
|---|---|
| [`V13.md`](V13.md) | v13 — production hardening, cross-project packaging, perception stack |
| [`V14.md`](V14.md) | v14 — perception-stack completion: motion + robustness |
| [`SESSION_2026_08_14.md`](SESSION_2026_08_14.md) | Session 2026-08-14 — Data-format expansion + Studio UI review |
| [`STUDIO_REVIEW_2026_08_14.md`](STUDIO_REVIEW_2026_08_14.md) | Fullseye Studio — verified UI review (2026-08-14) |
| [`NEXT_SESSION.md`](NEXT_SESSION.md) | 次セッション引き継ぎ — 高速化・省メモリ・動画 + 解像度管理 + 図注(2026-09-03 午前〜) |
| [`NEXT_OPS_PLAN_2026-08-31.md`](NEXT_OPS_PLAN_2026-08-31.md) | 次期 op 拡張計画(2026-08-31 調査、v0.1.4 リリース直後) |
| [`PLAN_0_1_9.md`](PLAN_0_1_9.md) | 0.1.9 → 0.1.10 の作業計画 |
| [`ARTICLE_INTEGRATION_TODO.md`](ARTICLE_INTEGRATION_TODO.md) | 記事への反映待ち(2026-09-02、可視化ウィング作業から) |
| [`ARTICLE_RESTRUCTURE_PLAN.md`](ARTICLE_RESTRUCTURE_PLAN.md) | Qiita 記事の章構成 組み替え計画(2026-09-02 起票 / **同日 実施済み** = commit 32e47171) |
| [`ARTICLE_GPU_SHAPEMATCH.md`](ARTICLE_GPU_SHAPEMATCH.md) | 記事材料: 形状マッチングを GPU に載せる —— 勾配方向スコアの conv2d 定式化 |
| [`FULLSEYE_OP_ARTICLE_SPEC.md`](FULLSEYE_OP_ARTICLE_SPEC.md) | Fullseye op カタログ画像・専用記事 仕様書(第 2 陣企画書) |

**そのほか**(291)

| 文書 | 内容 |
|---|---|
| [`3DGS_USAGE.de.md`](3DGS_USAGE.de.md) | Fullseye 3DGS – Anwendung (ein einziger Befehl) |
| [`3DGS_USAGE.en.md`](3DGS_USAGE.en.md) | Fullseye 3DGS — how to use it (one command) |
| [`3DGS_USAGE.ko.md`](3DGS_USAGE.ko.md) | Fullseye 3DGS — 사용법(명령어 한 줄) |
| [`3DGS_USAGE.tw.md`](3DGS_USAGE.tw.md) | Fullseye 3DGS —— 使用方法（一行指令） |
| [`3DGS_USAGE.zh.md`](3DGS_USAGE.zh.md) | Fullseye 3DGS —— 使用方法（单条命令） |
| [`AI_RAG_GUIDE.de.md`](AI_RAG_GUIDE.de.md) | Fullseye als RAG eines KI-Assistenten nutzen (für Claude Code) |
| [`AI_RAG_GUIDE.en.md`](AI_RAG_GUIDE.en.md) | Using Fullseye as an AI assistant's RAG (for Claude Code) |
| [`AI_RAG_GUIDE.hi.md`](AI_RAG_GUIDE.hi.md) | Fullseye को AI assistant के RAG के रूप में इस्तेमाल करना (Claude Code के लिए) |
| [`AI_RAG_GUIDE.ko.md`](AI_RAG_GUIDE.ko.md) | Fullseye를 AI 어시스턴트의 RAG로 사용하는 방법(Claude Code용) |
| [`AI_RAG_GUIDE.tw.md`](AI_RAG_GUIDE.tw.md) | 將 Fullseye 用作 AI 助理 RAG 的方法（針對 Claude Code） |
| [`AI_RAG_GUIDE.zh.md`](AI_RAG_GUIDE.zh.md) | 将 Fullseye 用作 AI 助手 RAG 的方法（面向 Claude Code） |
| [`BENCH_VS_OPENCV.en.md`](BENCH_VS_OPENCV.en.md) | imgevolve GPU op vs OpenCV (CPU) throughput benchmark |
| [`BOP_STAGE1_VALIDATION.md`](BOP_STAGE1_VALIDATION.md) | BOP 第1段の公式評価検証 |
| [`CAPABILITIES.en.md`](CAPABILITIES.en.md) | What Fullseye can do |
| [`CAPABILITIES.md`](CAPABILITIES.md) | Fullseye でできること |
| [`CHAIN_FUZZ.en.md`](CHAIN_FUZZ.en.md) | Chain Fuzzer (chain fuzz) — a third quality-assurance layer that shakes ops by wiring them into chains |
| [`C_API.md`](C_API.md) | Fullseye C/C++ SDK |
| [`C_API_OPS.md`](C_API_OPS.md) | C SDK callable operators |
| [`C_API_SDK.md`](C_API_SDK.md) | C/C++ SDK の導入 |
| [`DESIGN_NOTES.de.md`](DESIGN_NOTES.de.md) | Fullseye-Entwurfsnotizen (aus den ★-Kommentaren im Quellcode erzeugt) |
| [`DESIGN_NOTES.en.md`](DESIGN_NOTES.en.md) | Fullseye design notes (generated from the ★ comments in the source) |
| [`DESIGN_NOTES.ko.md`](DESIGN_NOTES.ko.md) | Fullseye 설계 판단 모음(소스의 ★ 주석에서 생성) |
| [`DESIGN_NOTES.md`](DESIGN_NOTES.md) | Fullseye 設計判断集(ソース中の ★ コメントから生成) |
| [`DESIGN_NOTES.tw.md`](DESIGN_NOTES.tw.md) | Fullseye 設計判斷集（由原始碼中的 ★ 註解產生） |
| [`DESIGN_NOTES.zh.md`](DESIGN_NOTES.zh.md) | Fullseye 设计判断集（由源码中的 ★ 注释生成） |
| [`DEVICE_GUIDE.md`](DEVICE_GUIDE.md) | CPU / GPU の選び方 |
| [`DRAWING_FORMAT.md`](DRAWING_FORMAT.md) | The drawing format, version 1 |
| [`ENGINE.de.md`](ENGINE.de.md) | FullseyeEngine — Laufzeitumgebung zur Ausführung entworfener Pipelines |
| [`ENGINE.en.md`](ENGINE.en.md) | FullseyeEngine — the runtime that executes a pipeline you designed |
| [`ENGINE.ko.md`](ENGINE.ko.md) | FullseyeEngine — 설계한 파이프라인을 실행하는 런타임 |
| [`ENGINE.tw.md`](ENGINE.tw.md) | FullseyeEngine — 執行已設計管線的執行環境 |
| [`ENGINE.zh.md`](ENGINE.zh.md) | FullseyeEngine — 运行已设计管道的运行时 |
| [`EVIS_VISION_OSS_GAP.en.md`](EVIS_VISION_OSS_GAP.en.md) | evis Vision Components — OSS/ROS2 Gap Analysis (2026-08-17) |
| [`EVOLUTION_ENVIRONMENT.en.md`](EVOLUTION_ENVIRONMENT.en.md) | Evolutionary Algorithm Development Environment — Expand, Contract, Promote |
| [`FILE_FORMATS.md`](FILE_FORMATS.md) | Fullseye のファイル形式棚卸し |
| [`FSCRIPT_LANGUAGE.en.md`](FSCRIPT_LANGUAGE.en.md) | Fullseye Script — Language / Runtime / Watch IDE Design Specification (North Star) |
| [`GALLERY.en.md`](GALLERY.en.md) | Fullseye Gallery |
| [`GENERAL_ALGORITHMS.de.md`](GENERAL_ALGORITHMS.de.md) | Allgemeine Algorithmen implementierbar machen — algo-c Kompatibilitäts-Roadmap |
| [`GENERAL_ALGORITHMS.en.md`](GENERAL_ALGORITHMS.en.md) | Making general algorithms implementable — the algo-c support roadmap |
| [`GENERAL_ALGORITHMS.ko.md`](GENERAL_ALGORITHMS.ko.md) | 범용 알고리즘을 구현 가능하게 만들기 — algo-c 대응 로드맵 |
| [`GENERAL_ALGORITHMS.tw.md`](GENERAL_ALGORITHMS.tw.md) | 讓通用演算法也能實作 — algo-c 對應路線圖 |
| [`GENERAL_ALGORITHMS.zh.md`](GENERAL_ALGORITHMS.zh.md) | 让通用算法也能实现 — algo-c 对应路线图 |
| [`GETTING_STARTED.de.md`](GETTING_STARTED.de.md) | Erste Schritte (in 5 Minuten startklar) |
| [`GETTING_STARTED.en.md`](GETTING_STARTED.en.md) | Getting started (running in 5 minutes) |
| [`GETTING_STARTED.hi.md`](GETTING_STARTED.hi.md) | शुरुआत करें (5 मिनट में चालू) |
| [`GETTING_STARTED.ko.md`](GETTING_STARTED.ko.md) | 시작하기 (5분 만에 실행하기) |
| [`GETTING_STARTED.tw.md`](GETTING_STARTED.tw.md) | 快速上手（5 分鐘跑起來） |
| [`GETTING_STARTED.zh.md`](GETTING_STARTED.zh.md) | 快速上手（5 分钟运行起来） |
| [`GPU_OPTIMIZATION_PATTERNS.en.md`](GPU_OPTIMIZATION_PATTERNS.en.md) | GPU Optimization Design-Pattern Catalog (for RTX 5090 / Blackwell sm_120) |
| [`GROUPING.md`](GROUPING.md) | 自動で組に分ける op の一覧と選び方 |
| [`GSPLAT_NATIVE_WINDOWS.en.md`](GSPLAT_NATIVE_WINDOWS.en.md) | Building native gsplat on Windows (RTX 5090 / torch cu128) — a proven procedure |
| [`HALCON_COVERAGE_HONEST.en.md`](HALCON_COVERAGE_HONEST.en.md) | HALCON Coverage — the honest denominator (updated 2026-08-18) |
| [`HALCON_GAP_2026-11-02.md`](HALCON_GAP_2026-11-02.md) | HALCON 2605 の全 2,313 演算子の棚卸し(2026-11-02) |
| [`HARDENING.en.md`](HARDENING.en.md) | What the PoCs hardened — found, fixed, and gated |
| [`HARDENING.md`](HARDENING.md) | PoC が上げた堅牢性 —— 見つけて直した記録 |
| [`HDEVELOP_DEV_OPS.en.md`](HDEVELOP_DEV_OPS.en.md) | HDevelop `dev_*` operator family — the UI/display control surface (Studio north star) |
| [`HDEVELOP_FIDELITY.en.md`](HDEVELOP_FIDELITY.en.md) | Fullseye Studio — HDevelop Fidelity Spec (North Star) |
| [`I18N_PLAN.md`](I18N_PLAN.md) | 完全な多言語化 — 計画と現在地 |
| [`IMPL_DIFFERENTIAL.md`](IMPL_DIFFERENTIAL.md) | 同じ処理の別実装の突き合わせ(differential testing) |
| [`INSTALL.de.md`](INSTALL.de.md) | Installations- und Einrichtungshandbuch |
| [`INSTALL.en.md`](INSTALL.en.md) | Installation / Environment Setup — Complete Guide |
| [`INSTALL.hi.md`](INSTALL.hi.md) | Installation / Environment Setup — पूरी गाइड |
| [`INSTALL.ko.md`](INSTALL.ko.md) | 설치 / 환경 구축 완전 가이드 |
| [`INSTALL.tw.md`](INSTALL.tw.md) | 安裝 / 環境建置完整指南 |
| [`INSTALL.zh.md`](INSTALL.zh.md) | 安装 / 环境搭建完全指南 |
| [`INSTALLATION.md`](INSTALLATION.md) | Portable full installation (2026-11-24 wheel audit) |
| [`LINE_DEFECTS.en.md`](LINE_DEFECTS.en.md) | Finding scratches: line_defects and scratch_regions |
| [`LINE_DEFECTS.md`](LINE_DEFECTS.md) | 傷を探す: line_defects と scratch_regions |
| [`MATCH_3D_MATRIX.en.md`](MATCH_3D_MATRIX.en.md) | fullseye 3D Vision Toolkit (for Physical AI, differentiating from HALCON/OpenCV) |
| [`MATURITY.md`](MATURITY.md) | 成熟度台帳(Maturity) |
| [`MCP.md`](MCP.md) | Fullseye を MCP(Model Context Protocol)から使う |
| [`NAN_INPUT_AUDIT.md`](NAN_INPUT_AUDIT.md) | 非有限入力監査 |
| [`OBJECT_FEATURES.md`](OBJECT_FEATURES.md) | Features of regions: what is measured, how well, and how fast |
| [`OPERATOR_NAME_UPGRADES.md`](OPERATOR_NAME_UPGRADES.md) | 演算子名の移行 / Operator-name upgrades |
| [`OP_COMBINATION_MATRIX.en.md`](OP_COMBINATION_MATRIX.en.md) | fullseye 3D op × op Combination Matrix (prioritized by feasibility × differentiation) |
| [`P0A_EVALUATION_CANDIDATES.md`](P0A_EVALUATION_CANDIDATES.md) | P0-A 重複候補の全件比較表 |
| [`P0A_EVALUATION_REPORT.md`](P0A_EVALUATION_REPORT.md) | 評価の枠組み共通層 P0-A 実施報告 |
| [`PIPELINE_SHAPES.md`](PIPELINE_SHAPES.md) | Typed DAG execution |
| [`POC_COLLECTIONS.md`](POC_COLLECTIONS.md) | PoC の台帳と追加手順 |
| [`POC_QUALITY_CRITERIA.en.md`](POC_QUALITY_CRITERIA.en.md) | Quality criteria for PoCs, figures, videos and exhibits (for whoever asks and whoever builds) |
| [`REALDATA_TLESS_6DOF.md`](REALDATA_TLESS_6DOF.md) | BOP T-LESS 実機深度 6 自由度 PoC |
| [`RECIPE_COVERAGE.md`](RECIPE_COVERAGE.md) | レシピの網羅(族・課題・型の繋がり・GPU 経路) |
| [`REGULATED_EXECUTION.md`](REGULATED_EXECUTION.md) | 規制実行記録の保証境界 / Regulated execution-record assurance boundary |
| [`SAMPLE_IMAGE_REFERENCES.en.md`](SAMPLE_IMAGE_REFERENCES.en.md) | Sample images — provenance, source papers & public repositories |
| [`SEARCH_TABLES.md`](SEARCH_TABLES.md) | The everyday-word tables of the op search |
| [`SECTION_DIMENSIONS.md`](SECTION_DIMENSIONS.md) | 断面から肉厚と展開長を測る / Measure wall thickness and developed length |
| [`SELECT_FAMILY.md`](SELECT_FAMILY.md) | 「選ぶ」op の棚卸し(HALCON 25.05 の `select_…` 27 個) |
| [`SIGNAL_INPUT.md`](SIGNAL_INPUT.md) | Read-only signal input |
| [`SPEED_GUIDE.en.md`](SPEED_GUIDE.en.md) | Speed-condition guide |
| [`SPEED_GUIDE.md`](SPEED_GUIDE.md) | 速度条件ガイド |
| [`STUDIO_EDITOR_KEYS.md`](STUDIO_EDITOR_KEYS.md) | Studio のコードエディタ: 編集の操作とキー |
| [`STUDIO_GUIDE.de.md`](STUDIO_GUIDE.de.md) | Vollständiger Leitfaden zu Fullseye Studio |
| [`STUDIO_GUIDE.en.md`](STUDIO_GUIDE.en.md) | The complete guide to Fullseye Studio |
| [`STUDIO_GUIDE.hi.md`](STUDIO_GUIDE.hi.md) | Fullseye Studio की पूरी गाइड |
| [`STUDIO_GUIDE.ko.md`](STUDIO_GUIDE.ko.md) | Fullseye Studio 완전 가이드 |
| [`STUDIO_GUIDE.tw.md`](STUDIO_GUIDE.tw.md) | Fullseye Studio 完全指南 |
| [`STUDIO_GUIDE.zh.md`](STUDIO_GUIDE.zh.md) | Fullseye Studio 完全指南 |
| [`STUDIO_KEYBOARD.md`](STUDIO_KEYBOARD.md) | Studio のキーボードのショートカット(キーを自分で決める) |
| [`STUDIO_PARAMS_WINDOW.md`](STUDIO_PARAMS_WINDOW.md) | パラメータの窓(束を並べて見る・直す) |
| [`STUDIO_PROGRAM_LANGUAGE.md`](STUDIO_PROGRAM_LANGUAGE.md) | Studio の Program 欄: 従来のモードと Python のモード |
| [`TERRAIN_WALK.en.md`](TERRAIN_WALK.en.md) | Walking a Character Over Terrain (sim-native, no GPU required) |
| [`TROUBLESHOOTING.en.md`](TROUBLESHOOTING.en.md) | Windows troubleshooting |
| [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) | Windows のトラブルシューティング |
| [`TYPE_CONNECTIVITY.md`](TYPE_CONNECTIVITY.md) | 型のつながり ―― 全型の役割と処置 |
| [`UNIFIED_API_REQUIREMENTS.en.md`](UNIFIED_API_REQUIREMENTS.en.md) | Fullseye Unified Interface — Requirements Specification (v0.1, 2026-08-18) |
| [`UPGRADE_2_0.md`](UPGRADE_2_0.md) | What changes in 2.0.0 |
| [`VALIDATION_CONTRIBUTING.en.md`](VALIDATION_CONTRIBUTING.en.md) | Reporting validation on real hardware or real data |
| [`VIEWER_PROTOCOL.md`](VIEWER_PROTOCOL.md) | How one talks to the result windows |
| [`WINDOW_KINDS.md`](WINDOW_KINDS.md) | The kinds of windows, and how to add one |
| [`capabilities/align-and-stack.md`](capabilities/align-and-stack.md) | 位置を合わせて重ねる |
| [`capabilities/beamforming-and-range-doppler.md`](capabilities/beamforming-and-range-doppler.md) | 配列で方向を測り、距離と速度を分ける |
| [`capabilities/beats-fringes-and-screens.md`](capabilities/beats-fringes-and-screens.md) | うなりは一つ(膜のモード・干渉縞・回折次数・印刷のモアレ・墨に落とす) |
| [`capabilities/blob-and-region.md`](capabilities/blob-and-region.md) | 領域を切り出して、選んで、数える |
| [`capabilities/camera-intrinsics-calibration.md`](capabilities/camera-intrinsics-calibration.md) | 平面ターゲットの多視点から内部行列 K を推定する(Zhang 法) |
| [`capabilities/chromatic-confocal-sensor.md`](capabilities/chromatic-confocal-sensor.md) | クロマティック共焦点変位センサ(硝材の分散 → 較正表 → 戻りスペクトル → 高さ・厚さ) |
| [`capabilities/colour-and-delta-e.md`](capabilities/colour-and-delta-e.md) | 色を測る(XYZ / Lab / 色差) |
| [`capabilities/complex-plane-fields.md`](capabilities/complex-plane-fields.md) | 複素平面を「面」で見る(位相彩色・吸引域・脱出時間・翼まわりの流れ) |
| [`capabilities/compound-eye-aliasing-and-ttc.md`](capabilities/compound-eye-aliasing-and-ttc.md) | 周期パターンが標本化格子で折り返す距離と、縞の上で狂う衝突時間を閉形式で測る(複眼・検査カメラ) |
| [`capabilities/convergent-forward-models.md`](capabilities/convergent-forward-models.md) | 多重反射・多重散乱・反復を収束まで回す —— 収束した証拠と残りの誤差を返し、収束しなければ値を出さない |
| [`capabilities/convert-between-representations.md`](capabilities/convert-between-representations.md) | 画像を点・点群・体積・メッシュ・グラフへ渡して戻す |
| [`capabilities/crop-weed-cover-grade.md`](capabilities/crop-weed-cover-grade.md) | 圃場の RGB から作物と雑草を色と肌理で分け、雑草の被度を宣言した境で段階にする(学習器なし) |
| [`capabilities/ct-scan-modes.md`](capabilities/ct-scan-modes.md) | コーンビーム・ヘリカル・ラミノグラフィを 1 つの幾何で再構成する(工業用 CT) |
| [`capabilities/dual-energy-xray-material-discrimination.md`](capabilities/dual-energy-xray-material-discrimination.md) | X 線の 2 つのエネルギーで厚みと材質を分ける(デュアルエナジー / フォトンカウンティング: スペクトル → 窓 → 基底分解 → 実効 Z) |
| [`capabilities/emva1288-camera-datasheets.md`](capabilities/emva1288-camera-datasheets.md) | カメラのデータシートの数を EMVA 1288 の手順で測り直し、カメラの中の前処理がその数をどれだけ動かすかを見る(Linear と General) |
| [`capabilities/estimate-lens-distortion.md`](capabilities/estimate-lens-distortion.md) | 本来まっすぐな線から歪み係数を推定する(plumb-line、チェッカー不要) |
| [`capabilities/fiber-and-light-guide.md`](capabilities/fiber-and-light-guide.md) | 光ファイバとライトガイド(ガラスの分散 → LP モード → モード径 → 照明の効率) |
| [`capabilities/figures-and-annotation.md`](capabilities/figures-and-annotation.md) | 結果を人が読める図にする |
| [`capabilities/fix-text-in-images.md`](capabilities/fix-text-in-images.md) | 画像の中の文字を、正しい文字列に合わせて直す |
| [`capabilities/fourier-ptychography.md`](capabilities/fourier-ptychography.md) | フーリエ・タイコグラフィ(LED の斜め照明の像の組 → 位相回復で高 NA の振幅と位相、収束しなければ拒否) |
| [`capabilities/geodetic-frames.md`](capabilities/geodetic-frames.md) | 地球規模の座標に載せる(ECEF・高さの基準・局所 ENU) |
| [`capabilities/golden-compare.md`](capabilities/golden-compare.md) | 基準画像(ゴールデン)と比べて欠陥を測り、ロットごと判定する |
| [`capabilities/good-sample-variation-model.md`](capabilities/good-sample-variation-model.md) | 良品を並べて「いつもと違う」を言う(良品統計の変動モデル、誤検出率の宣言つき) |
| [`capabilities/grating-interferometry.md`](capabilities/grating-interferometry.md) | 格子干渉計(タルボ・ロー)で透過・微分位相・暗視野の 3 像を分ける |
| [`capabilities/grating-spectrometer-and-illumination.md`](capabilities/grating-spectrometer-and-illumination.md) | 回折格子の分光器と顕微鏡の照明系(帯域の幅・smile / keystone・ケーラー / クリティカル・同軸のハーフミラー) |
| [`capabilities/gw-interferometer-quantum-noise-and-matched-filter.md`](capabilities/gw-interferometer-quantum-noise-and-matched-filter.md) | 干渉計の共振器・量子雑音の予算・色つき雑音の中の既知波形を閉形式で設計する(重力波望遠鏡の式を検査装置の干渉計・振動計・AE に) |
| [`capabilities/illumination-cone-vs-na.md`](capabilities/illumination-cone-vs-na.md) | 照明の円錐と観察の NA で、鏡面の小さな傾きを出す・消す(球冠の交わり → 傾きの帯 → 打痕・傷・梨地) |
| [`capabilities/industrial-oct.md`](capabilities/industrial-oct.md) | 工業用 OCT(干渉スペクトル → k 線形化 → 分散補償 → A / B スキャン → 群屈折率で層厚) |
| [`capabilities/inner-diameter-in-mm.md`](capabilities/inner-diameter-in-mm.md) | 円形部品の内径を mm まで測る |
| [`capabilities/inspection-fixture.md`](capabilities/inspection-fixture.md) | 既知の良品/不良品セットで検査レシピと仕様を配備前に検定し、余裕を測る |
| [`capabilities/inspection-workflow.md`](capabilities/inspection-workflow.md) | フォルダを一括検査し、仕様で判定し、集計・SPC・レポート・監査ログまで出す |
| [`capabilities/interactive-poc-viewer.md`](capabilities/interactive-poc-viewer.md) | 結果を、触って見られる 1 枚の HTML にする(タブ・バッジ・3-D・動画・多言語) |
| [`capabilities/interreflection-to-convergence.md`](capabilities/interreflection-to-convergence.md) | 凹んだ部品の相互反射を、測光の真値を保ったまま収束まで数える(3-D の形態係数・漸進ラジオシティ・検査用の多重反射描画) |
| [`capabilities/inverted-colour-overlays.md`](capabilities/inverted-colour-overlays.md) | 地の色を知らずに線と領域を描く(反転色) |
| [`capabilities/itof-multifreq.md`](capabilities/itof-multifreq.md) | 間接 ToF(位相方式)の多周波アンラップと壊れ方(折り返し・多重反射・縁の混合・高調波・背景光) |
| [`capabilities/laser-speckle-floor.md`](capabilities/laser-speckle-floor.md) | レーザー光切断の誤差の床はスペックルが決める(コヒーレント結像・スペックルの統計・三角測量の不確かさ) |
| [`capabilities/lens-choice-from-requirements.md`](capabilities/lens-choice-from-requirements.md) | 要求からレンズを決める(設計が要るか、市販で足りるか) |
| [`capabilities/lens-distortion-correction.md`](capabilities/lens-distortion-correction.md) | レンズの歪みを画像ごと補正する(たる型・糸巻き型・接線) |
| [`capabilities/lens-prescription-files.md`](capabilities/lens-prescription-files.md) | 光学設計ファイル(.zmx の逐次処方を読む・書く・分類する) |
| [`capabilities/lens-tolerancing.md`](capabilities/lens-tolerancing.md) | レンズの製造公差を、MTF と歩留まりで決める |
| [`capabilities/light-transport.md`](capabilities/light-transport.md) | 凹みの相互反射で縞投影と ToF が外れる量を、撮る前に予測する(大域光輸送・直接と大域の分離・マイクロ位相シフト) |
| [`capabilities/lockin-demodulation.md`](capabilities/lockin-demodulation.md) | 画素ごとの直交復調(ロックイン・時間相関イメージセンサ → 振幅・位相・直流、リング照明の法線・符号化照明の分離・熱波) |
| [`capabilities/material-optical-property-library.md`](capabilities/material-optical-property-library.md) | 材料の光学物性を 1 つの表で引く(硝材・結晶・半導体・金属・液体・プラスチック 86 種、一次文献の係数と数表、硝材カタログの取り込み口) |
| [`capabilities/measurement-system-and-uncertainty.md`](capabilities/measurement-system-and-uncertainty.md) | その数字のうち、いくつが測り方のものか(ゲージ R&R と測定の不確かさ) |
| [`capabilities/moire-alignment.md`](capabilities/moire-alignment.md) | モアレで位置合わせ(ピッチの僅かに違う 2 枚の格子 → 縞の位相 → nm のずれ、差動と Talbot ギャップ) |
| [`capabilities/nir-hyperspectral-sorting.md`](capabilities/nir-hyperspectral-sorting.md) | 近赤外のハイパースペクトルで見た目が同じ異物を選別する(材料表の吸収帯 → 散乱層の反射 → InGaAs の帯域ごとの電子数) |
| [`capabilities/noncoaxial-optics.md`](capabilities/noncoaxial-optics.md) | 非共軸の光学系(折り返しミラー・半透鏡・傾いた平板・シャインプルーフ・ゴースト) |
| [`capabilities/ocr-preprocessing.md`](capabilities/ocr-preprocessing.md) | OCR の前処理(傾き補正・局所 2 値化・行の切り出し) |
| [`capabilities/one-stroke-drawing.md`](capabilities/one-stroke-drawing.md) | 写真を 1 本の線にする(点描 → 巡回路 → 回る円) |
| [`capabilities/optics-and-materials.md`](capabilities/optics-and-materials.md) | 光の反射・屈折・干渉を計算する |
| [`capabilities/optics-drawings.md`](capabilities/optics-drawings.md) | 光学系の図面(レンズ断面図・撮像系の設置図・単レンズの製作図を SVG / DXF で) |
| [`capabilities/patch-feature-anomaly-detection.md`](capabilities/patch-feature-anomaly-detection.md) | 良品だけから学んで外れたパッチを指す(古典特徴の「位置ごとの正規分布」と「記憶バンク」、再現率を保証する運用点) |
| [`capabilities/periodic-defects-in-1d-signals.md`](capabilities/periodic-defects-in-1d-signals.md) | 1-D 信号の周期欠陥を見つける |
| [`capabilities/phase-measuring-deflectometry.md`](capabilities/phase-measuring-deflectometry.md) | 光沢面の µm の凹みを縞の鏡像で測る(位相計測デフレクトメトリ: 縞 → 位相 → 傾き → 曲率) |
| [`capabilities/photoelasticity.md`](capabilities/photoelasticity.md) | 光弾性で応力を測る(応力場 → 縞 → 偏光像 → 位相差と主軸) |
| [`capabilities/photograph-through-prescription.md`](capabilities/photograph-through-prescription.md) | 処方どおりのレンズ越しに 3 次元の場面を撮る(被写界深度・猫の目のボケ・隅の光量・色収差・ゴースト) |
| [`capabilities/pictures-that-carry-their-own-truth.md`](capabilities/pictures-that-carry-their-own-truth.md) | 目が嘘をつく絵を作って、測る側を採点する(錯視・無限描画・循環動画) |
| [`capabilities/pixel-shift-imaging.md`](capabilities/pixel-shift-imaging.md) | ピクセルシフト撮像(1 画素シフトで全色、半画素シフトで折り返しを消す、壊れる条件まで) |
| [`capabilities/pl-carrier-diffusion-visibility.md`](capabilities/pl-carrier-diffusion-visibility.md) | PL 像で細い溝が見えなくなる理由を、キャリア拡散の PSF と欠陥の種類で切り分ける(Si ウェハ・太陽電池の PL/EL 検査) |
| [`capabilities/planarity-from-point-cloud.md`](capabilities/planarity-from-point-cloud.md) | 3-D 点群から平面度を出す |
| [`capabilities/plenoptic-camera.md`](capabilities/plenoptic-camera.md) | 処方から撮るプレノプティックカメラ |
| [`capabilities/point-cloud-to-picture.md`](capabilities/point-cloud-to-picture.md) | 点群をそのまま色の絵にする |
| [`capabilities/point-target-detection.md`](capabilities/point-target-detection.md) | 小さな点状の目標を見つけて、副画素で位置を出す |
| [`capabilities/polarisation-specular-removal.md`](capabilities/polarisation-specular-removal.md) | 偏光 4 方向で鏡面反射を除く(誘電体と金属で分ける) |
| [`capabilities/polarization-imaging.md`](capabilities/polarization-imaging.md) | 偏光カメラの生フレームを Stokes・DoLP・Mueller に読む |
| [`capabilities/probability-of-detection.md`](capabilities/probability-of-detection.md) | どの大きさなら見つかるか(検出確率 POD と a90/95、MIL-HDBK-1823A) |
| [`capabilities/raw-to-display-isp.md`](capabilities/raw-to-display-isp.md) | Bayer の生フレームを、段ごとに説明できる式で表示画像にする |
| [`capabilities/reuse-computation-results.md`](capabilities/reuse-computation-results.md) | 同じ入力の検証・近傍探索・変換核を一度だけ計算する |
| [`capabilities/robust-code-matching.md`](capabilities/robust-code-matching.md) | 照明むら・ハイライト・遮蔽に強いテンプレート照合(明るさの変化の向きを符号にして比べ、決まらないテンプレートは拒否する) |
| [`capabilities/robust-gaussian-spline-profile-filter.md`](capabilities/robust-gaussian-spline-profile-filter.md) | 傷や突起に引きずられない平均線を引く(ロバストなガウス回帰・スプラインフィルタ、断面と面) |
| [`capabilities/sam-bond-voids.md`](capabilities/sam-bond-voids.md) | ハイブリッド接合のボイドを、超音波のエコーの明るさでなく位相で見つける(走査型音響顕微鏡の C スキャン・周波数の取引・POD) |
| [`capabilities/scientific-data-files.md`](capabilities/scientific-data-files.md) | 科学データのファイルを読む(FITS・NIfTI・MRC・OME-TIFF・E57) |
| [`capabilities/scratch-detection-and-width.md`](capabilities/scratch-detection-and-width.md) | 微細スクラッチを見つけて、幅を測る |
| [`capabilities/sem-edge-effect-metrology.md`](capabilities/sem-edge-effect-metrology.md) | SEM の明るい縁が寸法をどれだけ太らせるかを、真値つきで測る |
| [`capabilities/sem-tem-same-particle.md`](capabilities/sem-tem-same-particle.md) | 同じ粒子を走査像と透過像で測り、二つの寸法偏りを比べる |
| [`capabilities/sequential-lens-design-metrics.md`](capabilities/sequential-lens-design-metrics.md) | 逐次光学設計の指標(理想レンズ面 → 囲みエネルギー → 子午/球欠 MTF → スルーフォーカス MTF) |
| [`capabilities/shape-from-polarization.md`](capabilities/shape-from-polarization.md) | 黒光沢とガラスの形を偏光で測る(偏光からの形状復元・曖昧さの集合・屈折率の推定) |
| [`capabilities/sim-to-real-calibration.md`](capabilities/sim-to-real-calibration.md) | 実物の画像から物理モデルの係数を合わせる(sim-to-real 較正)—— 画像が決めない係数には数を出さず、決まる組み合わせと理由を返す |
| [`capabilities/six-dof-surface-pose.md`](capabilities/six-dof-surface-pose.md) | 既知の 3-D 部品を点群から 6 自由度で見つける |
| [`capabilities/spectral-radiometry-chain.md`](capabilities/spectral-radiometry-chain.md) | 光源 × 対象 × センサの分光の鎖(Planck・CIE A・LED・フィルタ・Si の QE、曲線の積と積分) |
| [`capabilities/subpixel-2d-metrology.md`](capabilities/subpixel-2d-metrology.md) | 画像から寸法をサブピクセルで測る |
| [`capabilities/surface-defects-with-lighting.md`](capabilities/surface-defects-with-lighting.md) | 表面の凹凸欠陥を、照明の設計から検出まで |
| [`capabilities/tdi-linescan-and-lens.md`](capabilities/tdi-linescan-and-lens.md) | TDI ラインスキャンとラインスキャン用レンズ(段数と SNR → 同期ずれの MTF → 像高ごとの照度と MTF) |
| [`capabilities/telecentric-metrology.md`](capabilities/telecentric-metrology.md) | テレセントリックレンズと寸法計測(主光線の傾き → 高さで変わる倍率 → ケラレとぼけ) |
| [`capabilities/tem-phase-contrast-and-ctf.md`](capabilities/tem-phase-contrast-and-ctf.md) | 仮想の透過電子顕微鏡(電子の波長 → CTF → 位相コントラストの像 → Thon リングから焦点外れを推定 → 補正) |
| [`capabilities/template-alignment.md`](capabilities/template-alignment.md) | 位置決め(テンプレート照合で測定線を追従させる) |
| [`capabilities/terrain-and-visibility.md`](capabilities/terrain-and-visibility.md) | 地形の傾き・水の流れ・見通しを測る |
| [`capabilities/text-and-tables-on-images.md`](capabilities/text-and-tables-on-images.md) | 画像の上に、文字と表を置きたい場所へ置く |
| [`capabilities/theorems-as-pictures.md`](capabilities/theorems-as-pictures.md) | 定理が門になる図(アポロニウス・フォード・測地ドーム・葉序・IFS・空間充填曲線) |
| [`capabilities/thin-film-reflectometry.md`](capabilities/thin-film-reflectometry.md) | 薄膜の膜厚を分光反射率で測る(転送行列 → 干渉色 → FFT・モデルあてはめ・膜厚マップ) |
| [`capabilities/tof-camera.md`](capabilities/tof-camera.md) | 同じ3次元場面を間接ToFと直接ToFで測る |
| [`capabilities/tomography-reconstruction.md`](capabilities/tomography-reconstruction.md) | 投影から断面を再構成する(CT) |
| [`capabilities/typed-results-as-json.md`](capabilities/typed-results-as-json.md) | op の返り値(型付き)を JSON に出し、bit そのままで戻す |
| [`capabilities/typed-results-as-markdown.md`](capabilities/typed-results-as-markdown.md) | op の返り値(型付き)を Markdown で読める形にし、JSON を埋め込んで戻す |
| [`capabilities/vibration-and-acoustics.md`](capabilities/vibration-and-acoustics.md) | 振動と音から異常を診断する |
| [`capabilities/virtual-sem-monte-carlo.md`](capabilities/virtual-sem-monte-carlo.md) | 仮想 SEM —— 電子と固体の相互作用をモンテカルロで解き、加速電圧・検出器・帯電で像と線幅がどう変わるかを実測値で採点しながら見る |
| [`capabilities/visual-hull-from-silhouettes.md`](capabilities/visual-hull-from-silhouettes.md) | シルエットから立体を彫り出す(視体積交差) |
| [`capabilities/volume-from-3d-scan.md`](capabilities/volume-from-3d-scan.md) | 3-D スキャンから体積・土量を出す |
| [`capabilities/water-inspection-images.md`](capabilities/water-inspection-images.md) | 水が検査画像にどう写るか(プールの底のコースティクス・瓶の側面像と液面・濡れた面・船体の水中画像) |
| [`capabilities/water-transparent-media.md`](capabilities/water-transparent-media.md) | 水と透明媒質(海の波・水面のフレネルと屈折・水中の色と散乱・瓶のレンズ作用) |
| [`capabilities/what-a-picture-cannot-check.md`](capabilities/what-a-picture-cannot-check.md) | 絵では確かめられないもの(積分器の次数・リアプノフ指数・分岐・相関次元・極小曲面) |
| [`capabilities/xlsx-report.md`](capabilities/xlsx-report.md) | 型付きの検査結果を Excel(.xlsx)レポートに書き出す |
| [`design/NATIVE_CORE.md`](design/NATIVE_CORE.md) | Fullseye native core / ネイティブコア |
| [`hardening/carve-look-at-unreachable-and-silent.md`](hardening/carve-look-at-unreachable-and-silent.md) | 空間彫刻の姿勢ヘルパが引けず、同名の別規約を掴むと例外なく空の hull が返った |
| [`hardening/cli-help-and-subcommands-broke-in-the-wheel.md`](hardening/cli-help-and-subcommands-broke-in-the-wheel.md) | 配布物の CLI で、help が別の入口を案内し、3 つのサブコマンドが使えなかった |
| [`hardening/compactness-saturated-at-one.md`](hardening/compactness-saturated-at-one.md) | `compactness` が 1.0 で頭打ちし、長い傷を区別しなくなっていた |
| [`hardening/dem-viewshed-self-occlusion.md`](hardening/dem-viewshed-self-occlusion.md) | 可視領域が、目線より高いセルを軒並み「見えない」と返していた |
| [`hardening/dimensional-features-were-normalised.md`](hardening/dimensional-features-were-normalised.md) | 寸法を持つ特徴が画像サイズで正規化されていて、HALCON の数と合わなかった |
| [`hardening/ecef-to-geodetic-returned-latitude-180.md`](hardening/ecef-to-geodetic-returned-latitude-180.md) | ECEF→測地座標が、自分の逆関数が拒否する緯度 180 度を黙って返していた |
| [`hardening/empty-and-tiny-inputs-raised-raw-library-errors.md`](hardening/empty-and-tiny-inputs-raised-raw-library-errors.md) | 空・極小の入力が、op ごとにばらばらな生エラーで落ちていた |
| [`hardening/empty-name-resolved-and-narrow-floats-not-upcast.md`](hardening/empty-name-resolved-and-narrow-floats-not-upcast.md) | 空の op 名が lowpass に解決し、float16 / float32 が契約の float64 に昇格されていなかった |
| [`hardening/engine-load-on-an-instance-was-silently-ignored.md`](hardening/engine-load-on-an-instance-was-silently-ignored.md) | `engine.load(path)` がインスタンスでは何もせず、空のエンジンが入力をそのまま返していた |
| [`hardening/features-saturated-at-one.md`](hardening/features-saturated-at-one.md) | 特徴が 1.0 で頭打ちし、形が違うのに同じ数を返していた(9 op) |
| [`hardening/frame-align-inlier-ratio-is-not-confidence.md`](hardening/frame-align-inlier-ratio-is-not-confidence.md) | 位置合わせが、賛成率 1.00 のまま 80.85 px 外していた |
| [`hardening/functional-gate-did-not-know-the-match-sort.md`](hardening/functional-gate-did-not-know-the-match-sort.md) | 機能ゲートが `match` ソートを知らず、正しい op を「実装されていない」と数えていた |
| [`hardening/halcon-named-shape-factors.md`](hardening/halcon-named-shape-factors.md) | HALCON と同じ名前の形状係数が、HALCON と**別の量**を返していた |
| [`hardening/image-io-dropped-write-failures-and-crushed-16-bit.md`](hardening/image-io-dropped-write-failures-and-crushed-16-bit.md) | write_image が書けなかった事実を捨てて無言で戻り、uint16 が 8 bit に潰れ、読めない理由が全部「無い」だった |
| [`hardening/inputs-without-a-conversion-were-not-refused.md`](hardening/inputs-without-a-conversion-were-not-refused.md) | 変換の定義が無い入力が、黙って「それらしい」出力になっていた |
| [`hardening/itk-threshold-ops-returned-the-dark-side.md`](hardening/itk-threshold-ops-returned-the-dark-side.md) | SimpleITK 由来の 3 つのしきい値 op が、兄弟 op の**補集合**を返していた |
| [`hardening/ledger-evicted-silently-and-studio-help-aborted.md`](hardening/ledger-evicted-silently-and-studio-help-aborted.md) | 台帳が黙って古い事象を捨て、studio の `--help` が abort し、facade に import の道具が漏れていた |
| [`hardening/ledger-lookups-returned-empty-for-unknown-names.md`](hardening/ledger-lookups-returned-empty-for-unknown-names.md) | 台帳の引き方が未知の名前に黙って空を返し、write_wav の path が台帳でデータ扱いされていた |
| [`hardening/mcp-facade-layer-listed-classes-as-ops.md`](hardening/mcp-facade-layer-listed-classes-as-ops.md) | MCP カタログの facade 層がクラス 41 個を op として並べていた |
| [`hardening/moment-invariants-two-families-same-name.md`](hardening/moment-invariants-two-families-same-name.md) | 「モーメント不変量」が 2 つの族にあり、名前だけで選ぶと落ちる |
| [`hardening/nary-ops-unlisted-and-knobs-unstated.md`](hardening/nary-ops-unlisted-and-knobs-unstated.md) | n-ary op は呼べるのに一覧に無く、つまみ a / b が効くかは文でしか分からず、CLI からは 2 入力の op を呼べなかった |
| [`hardening/no-gate-knew-what-dimension-a-feature-has.md`](hardening/no-gate-knew-what-dimension-a-feature-has.md) | どの門も「その特徴が何の次元を持つか」を知らなかった |
| [`hardening/noise-sigma-mad-collapses-on-quantised-data.md`](hardening/noise-sigma-mad-collapses-on-quantised-data.md) | 頑健な雑音推定が整数画像で 0 に潰れ、点目標検出が黙って何も返さなくなっていた |
| [`hardening/nonfinite-output-was-sanitized-silently.md`](hardening/nonfinite-output-was-sanitized-silently.md) | NaN を含む画像がフィルタを通ると、NaN が黙って消えて有限の画像になっていた |
| [`hardening/op-find-blind-to-japanese-queries.md`](hardening/op-find-blind-to-japanese-queries.md) | op_find が和文の複数語クエリに構造的に盲目だった |
| [`hardening/otsu-threshold-at-the-bin-midpoint.md`](hardening/otsu-threshold-at-the-bin-midpoint.md) | 大津のしきい値をビンの**中点**で取るので、背景の山を含むビンの画素が前景に入る |
| [`hardening/pfm-default-wrote-8-bit-values-into-a-float-format.md`](hardening/pfm-default-wrote-8-bit-values-into-a-float-format.md) | PFM の既定が 8 bit 値を float 形式に書き、壊れた pipeline 設定が「成功」し、無い GPU が生の torch 文で報告されていた |
| [`hardening/pose-helpers-could-not-take-their-own-matrix.md`](hardening/pose-helpers-could-not-take-their-own-matrix.md) | pose ヘルパが、自分の出力(4×4 同次行列)を受け取れなかった |
| [`hardening/refract-one-way-reference.md`](hardening/refract-one-way-reference.md) | ベクトル版 refract が、per-ray 版 refract_rays の存在に触れていなかった |
| [`hardening/run-pipeline-stage-forms-fail-obscurely.md`](hardening/run-pipeline-stage-forms-fail-obscurely.md) | run_pipeline の「外した書き方」が原因の読めない例外になっていた |
| [`hardening/stage-forms-read-differently-by-four-entry-points.md`](hardening/stage-forms-read-differently-by-four-entry-points.md) | 同じ段を 4 つの入口が別々に読んでいた |
| [`hardening/strict-mode-only-covered-some-of-the-guards.md`](hardening/strict-mode-only-covered-some-of-the-guards.md) | `strict_mode()` が経路の一部しか厳密にしていなかった(+ 0.2.1 再測定の 4 件) |
| [`hardening/studio-run-key-ignored-unapplied-edits.md`](hardening/studio-run-key-ignored-unapplied-edits.md) | Studio の実行キーが、Program に書いたばかりの編集を無視して古いパイプラインを走らせていた |
| [`hardening/table-sort-mixes-rows-and-spec-dicts.md`](hardening/table-sort-mixes-rows-and-spec-dicts.md) | sort `table` が「行のリスト」と「諸元 dict」の両方を指し、消費 op が口ごもって落ちた |
| [`hardening/unknown-operator-hides-missing-backend.md`](hardening/unknown-operator-hides-missing-backend.md) | 「unknown operator」が backend 不足を隠し、存在しない CLI を案内していた |
| [`hardening/wrappers-were-scalars-and-hints-were-raw-type-errors.md`](hardening/wrappers-were-scalars-and-hints-were-raw-type-errors.md) | `Image` が 0 次元のスカラーになり、入力不足が生の TypeError で、`op_find` の doc が空だった |
| [`licenses/DEPENDENCY_INVENTORY.md`](licenses/DEPENDENCY_INVENTORY.md) | Dependency licence inventory |
| [`licenses/THIRD_PARTY_INVENTORY.md`](licenses/THIRD_PARTY_INVENTORY.md) | Third-party material inventory |
| [`literature/convergent_numerics_light_transport.md`](literature/convergent_numerics_light_transport.md) | 文献層: 収束型数値計算と光輸送(厳選) |
| [`literature/electron_microscopy.md`](literature/electron_microscopy.md) | 文献層: 電子顕微鏡の撮像と計測(厳選) |
| [`literature/industrial_optical_sensing.md`](literature/industrial_optical_sensing.md) | 文献層: 工業用光学センシング(厳選) |
| [`literature/sensitivity_uq_calibration.md`](literature/sensitivity_uq_calibration.md) | 文献層: 感度解析・不確かさ定量化・較正(厳選) |
| [`perf/GPU_TIERS.md`](perf/GPU_TIERS.md) | GPU tier 分類 — 全 op の 4 段台帳 |
| [`perf/HALCON_OPENCL_PARITY.md`](perf/HALCON_OPENCL_PARITY.md) | HALCON 26.05 OpenCL 84 演算子 — Fullseye 対応行列 |
| [`perf/gpu_auto_sweep_2026-11-02.md`](perf/gpu_auto_sweep_2026-11-02.md) | 機械的 GPU 化の掃引 (2026-11-02) |
| [`perf/gpu_crossover_2026-11-02.md`](perf/gpu_crossover_2026-11-02.md) | GPU の損益分岐とパイプライン(第 5 便、2026-11-02〜03) |
| [`perf/gpu_ct_2026-11-02.md`](perf/gpu_ct_2026-11-02.md) | CT 再構成の CPU / GPU 実測(2026-11-02、GPU 第 8 便) |
| [`perf/gpu_fill3_2026-11-02.md`](perf/gpu_fill3_2026-11-02.md) | GPU 穴埋め 第 3 便 — HALCON OpenCL 48 件と required 名簿の採否 — 2026-11-02 |
| [`perf/gpu_fill_2026-11-02.md`](perf/gpu_fill_2026-11-02.md) | GPU 穴埋め候補 10 op の採否(D') — 2026-11-02 |
| [`perf/gpu_optics_2026-11-02.md`](perf/gpu_optics_2026-11-02.md) | GPU 第 4 便: 光路・波長・偏光の一括計算(2026-11-02) |
| [`perf/gpu_required_2026-11-02.md`](perf/gpu_required_2026-11-02.md) | GPU でしか回らない寸法 — 実寸の実演(C') 2026-11-02 |
| [`perf/op_time_ranking_2026-11-02.md`](perf/op_time_ranking_2026-11-02.md) | Op time ranking — 2026-11-02 |
| [`perf/pipeline_routes.md`](perf/pipeline_routes.md) | レシピの GPU 経路(生成物) |
| [`poc_compendial_particle_microscopy_quality.md`](poc_compendial_particle_microscopy_quality.md) | 顕微鏡粒径 PoC の質の門 |
| [`pocs/dic-stress.md`](pocs/dic-stress.md) | スペックル写真対から表面応力の変化を求める / Surface stress change from a speckle photo pair |
| [`pocs/en/index.md`](pocs/en/index.md) | PoC Cases |
| [`pocs/index.md`](pocs/index.md) | PoC の事例 |
| [`practical/count.en.md`](practical/count.en.md) | Count and sort: from one photo to the count, the sizes, good or bad, and a report |
| [`practical/count.md`](practical/count.md) | 数えて分ける: 写真 1 枚から、数・大きさ・合否・報告書まで |
| [`practical/size.en.md`](practical/size.en.md) | Measure and judge: compare with a master, get mm and a verdict |
| [`practical/size.md`](practical/size.md) | 寸法を測って合否: 見本と比べて、mm と判定まで |
| [`view2026/about.md`](view2026/about.md) | Fullseye |
| [`view2026/de/index.md`](view2026/de/index.md) | ViEW2026-Präsentation — Fullseye |
| [`view2026/de/more.md`](view2026/de/more.md) | Zusatzseite: weitere PoCs — ViEW2026 |
| [`view2026/en/about.md`](view2026/en/about.md) | Fullseye |
| [`view2026/en/index.md`](view2026/en/index.md) | ViEW2026 presentation — Fullseye |
| [`view2026/en/more.md`](view2026/en/more.md) | Extras: more PoCs — ViEW2026 |
| [`view2026/fr/index.md`](view2026/fr/index.md) | Présentation ViEW2026 — Fullseye |
| [`view2026/fr/more.md`](view2026/fr/more.md) | Suppléments : autres PoC — ViEW2026 |
| [`view2026/hi/index.md`](view2026/hi/index.md) | ViEW2026 प्रस्तुति — Fullseye |
| [`view2026/hi/more.md`](view2026/hi/more.md) | अतिरिक्त पृष्ठ: और PoC — ViEW2026 |
| [`view2026/index.md`](view2026/index.md) | ViEW2026 発表 — Fullseye |
| [`view2026/ko/index.md`](view2026/ko/index.md) | ViEW2026 발표 — Fullseye |
| [`view2026/ko/more.md`](view2026/ko/more.md) | 덤: 그 밖의 PoC — ViEW2026 |
| [`view2026/more.md`](view2026/more.md) | おまけ:そのほかの PoC — ViEW2026 |
| [`view2026/tw/index.md`](view2026/tw/index.md) | ViEW2026 發表 — Fullseye |
| [`view2026/tw/more.md`](view2026/tw/more.md) | 附加頁:其他 PoC — ViEW2026 |
| [`view2026/zh/index.md`](view2026/zh/index.md) | ViEW2026 发表 — Fullseye |
| [`view2026/zh/more.md`](view2026/zh/more.md) | 附加页:其他 PoC — ViEW2026 |

<!-- docmap:end -->
