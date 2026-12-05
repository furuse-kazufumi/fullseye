---
title: "ViEW2026 発表 — Fullseye"
description: "ViEW2026で発表するFullseyeの画像検査・三次元計測・物理シミュレーション事例を紹介します。"
lang: ja
image: /view2026/thumbs/fullseye_intro.jpg
---

<div class="vlang" markdown="1">

**日本語** · [English](en/index.md) · [简体中文](zh/index.md) · [繁體中文](tw/index.md) · [한국어](ko/index.md) · [Deutsch](de/index.md) · [हिन्दी](hi/index.md) · [Français](fr/index.md)

</div>

# Fullseye — ViEW2026

**発表: 2026 年 12 月 3 日(木) 14:40〜15:50、インタラクティブセッション 2、IS2-19**(パシフィコ横浜 アネックスホール) · [ポスター(9 枚を 1 枚に並べた PDF)](poster/fullseye_view2026_poster_ja.pdf) · [画像](poster/fullseye_view2026_poster_ja.png)

<div class="vintro"><img src="thumbs/fullseye_intro.jpg" alt="1 つの 3-D の場面から、絵・深度・法線・影・縁を取り出して処理した図" width="640" height="468"><div class="vt"><p>Fullseye は、画像検査・三次元計測・物理シミュレーションの基盤です。型を持つ古典画像処理の op と、光学設計などのセンシングを含む物理シミュレーションを MCP と RAG で AI に渡し、課題ごとに組み合わせを考えさせ、型整合性と、物理・撮像シミュレーションが作る真値に照らした評価で確かめながら、対話的に課題を解きます。オープンソース(Apache-2.0)。</p><p>C/C++ からも呼べます(プレビュー): 805 の op を C の関数として呼べる開発用 SDK(pybind11 で Python を埋め込む方式。Fullseye を入れた Python 環境を指定して使う)。CI が push と PR のたびに、Linux の GCC と Windows の MSVC・MinGW gcc でビルド・実行し、Python と照合しています。説明 → <a href="https://github.com/furuse-kazufumi/fullseye/blob/master/docs/C_API.md"><code>C_API.md</code></a></p><p><a href="about.html">Fullseye とは(読み物)</a></p></div></div>

タイルを押すと動画・図が開きます(▶ = 動く)。

本ページには展示 30 本だけを載せています。そのほかの展示 287 本は[おまけページ](more.md)にあります。

[発表の後に足した PoC はこちら](../pocs/)

<style>
.vlang { font-size: 14px; line-height: 2; }
.vg { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 12px 0 20px; }
.vg.vs { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
@media (min-width: 600px) { .vg { grid-template-columns: repeat(3, minmax(0, 1fr)); } .vg.vs { grid-template-columns: repeat(5, minmax(0, 1fr)); } }
@media (min-width: 900px) { .vg { grid-template-columns: repeat(4, minmax(0, 1fr)); } .vg.vs { grid-template-columns: repeat(7, minmax(0, 1fr)); } }
.vg a, .vser a { display: block; position: relative; text-decoration: none; color: inherit; }
.vg a[id] { scroll-margin-top: 12px; }
.vg a[id]:target { outline: 3px solid #F5A524; outline-offset: 2px; border-radius: 6px; }
.vg img { display: block; width: 100%; max-width: 100%; height: auto; aspect-ratio: 1 / 1; object-fit: cover; border-radius: 6px; background: #222; }
.vg picture { display: block; width: 100%; aspect-ratio: 1 / 1; overflow: hidden; border-radius: 6px; background: #fff; }
.vg picture img { height: 100%; aspect-ratio: auto; object-fit: contain; border-radius: 0; background: #fff; }
.vg b { position: absolute; top: 6px; right: 6px; background: rgba(0,0,0,.6); color: #fff; font-size: 12px; padding: 1px 6px; border-radius: 9px; }
.vg span { display: block; font-size: 13px; line-height: 1.3; margin-top: 3px; }
.vg.vs span { font-size: 11px; }
.vser { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 12px 0 20px; }
@media (min-width: 600px) { .vser { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
.vser img { display: block; width: 100%; max-width: 100%; height: auto; aspect-ratio: 16 / 9; object-fit: cover; border-radius: 8px; background: #222; }
.vser strong { display: block; font-size: 14px; margin-top: 3px; line-height: 1.3; }
.vser span { display: block; font-size: 12px; line-height: 1.3; }
details.vall { margin: 6px 0; }
details.vall > summary { font-size: 15px; padding: 6px 0; cursor: pointer; }
.vl li { margin-bottom: 8px; }
li, p, code { overflow-wrap: anywhere; }
.vintro { display: flex; gap: 20px; align-items: flex-start; margin: 14px 0; }
.vintro img { flex: 0 0 300px; width: 300px; max-width: 100%; height: auto; border-radius: 6px; }
.vintro .vt p { margin: 0 0 8px; }
.vc { display: flex; gap: 16px; align-items: flex-start; margin: 18px 0; }
.vc > a:first-child { flex: 0 0 260px; position: relative; display: block; text-decoration: none; color: inherit; }
.vc > a img { display: block; width: 100%; max-width: 100%; height: auto; aspect-ratio: 1 / 1; object-fit: cover; border-radius: 6px; background: #222; }
.vc > a picture { display: block; width: 100%; aspect-ratio: 1 / 1; overflow: hidden; border-radius: 6px; background: #fff; }
.vc > a picture img { height: 100%; aspect-ratio: auto; object-fit: contain; border-radius: 0; background: #fff; }
.vc > a b { position: absolute; top: 6px; right: 6px; background: rgba(0,0,0,.6); color: #fff; font-size: 12px; padding: 1px 6px; border-radius: 9px; }
.vc > a .vtb { position: absolute; left: 6px; bottom: 6px; max-width: calc(100% - 12px); background: rgba(0,0,0,.66); color: #fff; font-size: 12px; font-style: normal; line-height: 1.4; padding: 1px 7px; border-radius: 9px; }
.vt { flex: 1 1 auto; min-width: 0; }
.vt .vh { font-size: 17px; font-weight: 600; line-height: 1.4; margin: 0 0 6px; }
.vt p { margin: 0 0 6px; }
.vt .vm { font-size: 14px; color: #57606a; }
.vt details { font-size: 14px; margin: 4px 0; }
.vt summary { cursor: pointer; }
.vc.vv { margin: 10px 0; }
.vc.vv > a:first-child { flex-basis: 96px; }
@media (max-width: 600px) {
  .vintro { flex-direction: column-reverse; gap: 8px; }
  .vintro img { flex: 0 0 auto; width: 100%; max-width: 240px; }
  .vc { flex-direction: column; gap: 8px; }
  .vc > a:first-child { flex: 0 0 auto; width: 240px; max-width: 100%; }
  .vc.vv { flex-direction: row; gap: 12px; }
  .vc.vv > a:first-child { width: 80px; flex: 0 0 80px; }
}
</style>

<script>
(function () {
  try {
    var k = "fullseye_view2026_lang";
    if (localStorage.getItem(k)) return;
    localStorage.setItem(k, "seen");
    if (document.referrer && document.referrer.indexOf(location.host) >= 0) return;
    var n = (navigator.language || "").toLowerCase(), t = "";
    if (n.indexOf("zh") === 0) t = /tw|hk|mo|hant/.test(n) ? "tw" : "zh";
    else if (/^(en|ko|de|hi|fr)/.test(n)) t = n.slice(0, 2);
    if (t) location.replace(t + "/");
  } catch (e) {}
})();
</script>

<a id="videos"></a>
## 動画で見る

<div class="vg vyt">
<div class="vcell"><a class="vyt-link" href="https://youtu.be/FZC3k6uGtZE" target="_blank" rel="noopener"><img src="thumbs/inspection_poc_reel.jpg" alt="Fullseye の op と PoC で 9 つの検査を測る —— 偏光から電子顕微鏡まで、真値と並べて見逃しまで" loading="lazy" width="320" height="320"><b>&#9654;</b><span>Fullseye の op と PoC で 9 つの検査を測る —— 偏光から電子顕微鏡まで、真値と並べて見逃しまで<br><small>7:19 · YouTube で見る</small></span></a><button type="button" class="vq" data-ask="inspection_poc_reel" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 検査装置 9 種の PoC 実演">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/FBtlYrHev74" target="_blank" rel="noopener"><img src="thumbs/go2_trail_footholds.jpg" alt="Unitree Go2、深度で足場を選んで 5 段の山道に挑む" loading="lazy" width="320" height="320"><b>&#9654;</b><span>Unitree Go2、深度で足場を選んで 5 段の山道に挑む<br><small>4:59 · YouTube で見る</small></span></a><button type="button" class="vq" data-ask="go2_trail_footholds" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: Go2 が深度で足場を選び 5 段の山道に挑む">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/oP1TBK9NwQM" target="_blank" rel="noopener"><img src="thumbs/g1_iroha_climb.jpg" alt="【シミュレーション】人型ロボット Unitree G1 が地形データの山道を歩いて登る(試作・MuJoCo・Fullseye)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>【シミュレーション】人型ロボット Unitree G1 が地形データの山道を歩いて登る(試作・MuJoCo・Fullseye)<br><small>11:06 · YouTube で見る</small></span></a><button type="button" class="vq" data-ask="g1_iroha_climb" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: G1 がつづら折りの山道を登る">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/XN1mGAftSlY" target="_blank" rel="noopener"><img src="thumbs/carla_iroha_haze.jpg" alt="いろは坂 第 2 便――森と霞の山道を、Fullseye のカメラと LiDAR だけで登って下る" loading="lazy" width="320" height="320"><b>&#9654;</b><span>いろは坂 第 2 便――森と霞の山道を、Fullseye のカメラと LiDAR だけで登って下る<br><small>9:40 · YouTube で見る</small></span></a><button type="button" class="vq" data-ask="carla_iroha_haze" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 霞のヘアピンを登る(CARLA)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener"><img src="thumbs/driving_evolution.jpg" alt="自動運転の部品を、場面ごとに一つずつ足してきた —— Fullseye の 9 章(2-D から CARLA まで)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>自動運転の部品を、場面ごとに一つずつ足してきた —— Fullseye の 9 章(2-D から CARLA まで)<br><small>3:51 · YouTube で見る</small></span></a><button type="button" class="vq" data-ask="driving_evolution" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 部品を足す前と後(運転の 9 章)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/jf1ToHYNGC0" target="_blank" rel="noopener"><img src="thumbs/carla_ginza_perception.jpg" alt="銀座・中央通りの車載カメラから Fullseye が信号・車・距離を読む — 青→黄→赤の順を守り、遠い灯は確かめてから(運転は CARLA、正解は採点だけ)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>銀座・中央通りの車載カメラから Fullseye が信号・車・距離を読む — 青→黄→赤の順を守り、遠い灯は確かめてから(運転は CARLA、正解は採点だけ)<br><small>1:35 · YouTube で見る</small></span></a><button type="button" class="vq" data-ask="carla_ginza_perception" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 銀座の車載カメラから信号・車・距離を読む(CARLA)">?</button></div>
</div>

<p><a href="https://www.youtube.com/@puruyan" target="_blank" rel="noopener">チャンネルを見る</a></p>

<a id="viewers"></a>
## 触って見る

論文の図を、手元で動かして確かめられます(スマートフォンでも動きます)。タブで方法を切り替え、3-D はドラッグで回せます。

<div class="vc vv"><a class="vvi" href="viewers/industrial_oct_anim3d.html?lang=ja"><img src="thumbs/poc_industrial_oct.jpg" alt="工業用 OCT の層構造" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/industrial_oct_anim3d.html?lang=ja">工業用 OCT の層構造</a></div><p>深さ方向を掃引し、塗膜の B スキャンと層厚の測定を動かして見る。 (4.0 MB)<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_industrial_oct" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 工業用 OCT の層構造">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/phase_measuring_deflectometry_anim3d.html?lang=ja"><img src="thumbs/poc_phase_measuring_deflectometry.jpg" alt="デフレクトメトリの面形状" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/phase_measuring_deflectometry_anim3d.html?lang=ja">デフレクトメトリの面形状</a></div><p>縞の位相を掃引し、写真では見えない表面の凹みが現れる過程を見る。 (14.9 MB)<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_phase_measuring_deflectometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: デフレクトメトリの面形状">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_cad_scan_deviation.html?lang=ja"><img src="thumbs/poc_cad_scan_deviation.jpg" alt="CAD と実測点群の差分検査" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_cad_scan_deviation.html?lang=ja">CAD と実測点群の差分検査</a></div><p>位置合わせが欠陥を吸い、真値 1.2 µm の部品に 121 µm の存在しないへこみが出る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_cad_scan_deviation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: CAD と実測点群の差分検査">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_photoelasticity.html?lang=ja"><img src="thumbs/poc_photoelasticity.jpg" alt="光弾性の応力" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_photoelasticity.html?lang=ja">光弾性の応力</a></div><p>検光子を回すと光弾性縞が動き、円板内の平均輝度が変わる(0〜135° の範囲)<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_photoelasticity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光弾性の応力">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_polarization_specular.html?lang=ja"><img src="thumbs/poc_polarization_specular.jpg" alt="偏光で鏡面除去" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_polarization_specular.html?lang=ja">偏光で鏡面除去</a></div><p>偏光で鏡面の映り込みを剥がす。剥がし残りは入射角で変わり、ブリュースター角で最小(掃引は合成の縞の場面)<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_polarization_specular" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 偏光で鏡面除去">?</button></span></p></div></div>

## 目玉

<div class="vc"><a href="../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><img src="../articles/assets/poc/poc_industrial_oct/story.ja.gif" alt="塗装の層の厚さを切らずに測る(工業用 OCT)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 実データ</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png">塗装の層の厚さを切らずに測る(工業用 OCT)</a></div><p>塗装や多層フィルムの層の厚さを、切らずに奥行き方向から見たい。公開されている自動車塗装の生の干渉スペクトルから透明層の厚さを求めると、同じ見本を顕微鏡で測った値と 3.6 µm 以内で一致した。論文の OCT の値との近さは同じデータの処理の再現にすぎず、分離できない薄い層には値を出さない。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_industrial_oct" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 塗装の層の厚さを切らずに測る(工業用 OCT)">?</button></span></p><p class="vm">真値: 実データ · <a href="more.html#d-poc-industrial-oct">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><img src="../articles/assets/poc/poc_phase_measuring_deflectometry/story.ja.gif" alt="拡散照明の写真では見えない凹みが縞の鏡像で浮かぶ(合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png">拡散照明の写真では見えない凹みが縞の鏡像で浮かぶ(合成)</a></div><p>光沢のある塗装面のごく浅い凹みは、拡散照明の写真ではほぼ写らない。面の前の画面に縞を映し、その鏡像のゆがみから曲率を求めると、仕込んだ深さ 3 µm の凹みが浮かんだ。合成の場面での結果で、斜めから照らす写真とは比べていない。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_phase_measuring_deflectometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 拡散照明の写真では見えない凹みが縞の鏡像で浮かぶ(合成)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-phase-measuring-deflectometry">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><img src="../articles/assets/poc/poc_thin_film_reflectometry/story.ja.gif" alt="顕微鏡写真の色から酸化膜の厚さを読む" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 実データ</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png">顕微鏡写真の色から酸化膜の厚さを読む</a></div><p>シリコン上の酸化膜の厚さは、反射スペクトルの干渉縞や色から読み取れる。他の研究者が公開した実物の顕微鏡写真から画素ごとに読むと、中央値は 87.4 nm だった。論文の値から求めた基準より一割ほど薄く、カメラの色の感度は分かっていない。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_thin_film_reflectometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 顕微鏡写真の色から酸化膜の厚さを読む">?</button></span></p><p class="vm">真値: 実データ · <a href="more.html#d-poc-thin-film-reflectometry">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_registration_basin/07_real_scan_still.png"><img src="../articles/assets/poc/poc_registration_basin/story.ja.gif" alt="実物の深度では ICP の収束域が狭まる" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">真値: 実データ</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4">実物の深度では ICP の収束域が狭まる</a></div><p>公開の実測の部品と合成の当て金で、反復最近点法が真値から始めたときと同じ行き先に戻れる初期回転の範囲を数えた。数え方と乱数の種で幅があるが、成功率が半分を切る角度は全周の点より最大 31.5 度手前だった。行き先自体が真値からずれるため、これは姿勢の精度ではなく戻れる範囲の比較である。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_registration_basin" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実物の深度では ICP の収束域が狭まる">?</button></span></p><p class="vm">真値: 実データ · <a href="more.html#d-poc-registration-basin">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_hyperspectral_foreign_matter/01_real_polymer_flakes.png"><img src="../articles/assets/poc/poc_hyperspectral_foreign_matter/story.ja.gif" alt="豚バラの上の異物を近赤外の分光画像で見つける" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 実データ</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png">豚バラの上の異物を近赤外の分光画像で見つける</a></div><p>公開の実画像を近赤外の分光画像として使い、豚バラの上の異物を分類した。撮影を分けて画素ごとに採点すると、誤警報 1.1 % で大半を検出できた。帯域を減らすと誤警報が増え、色が同じ異物をカラーで見分けられないことは合成でだけ示した。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_hyperspectral_foreign_matter" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 豚バラの上の異物を近赤外の分光画像で見つける">?</button></span></p><p class="vm">真値: 実データ · <a href="more.html#d-poc-hyperspectral-foreign-matter">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_cad_scan_deviation/01_scene.png"><img src="../articles/assets/poc/poc_cad_scan_deviation/story.ja.gif" alt="位置合わせの取り方で、外れて見える場所が変わる: CAD と点群の差(合成)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif">位置合わせの取り方で、外れて見える場所が変わる: CAD と点群の差(合成)</a></div><p>点群を設計形状へ合わせてから検査すると、位置合わせが偏差の一部を吸収し、外れて見える場所が移る。反りを既知量で入れた部品では、真値がごく小さい中央に深さ 121 µm の読みが出た。合成の結果で、設計形状を点に置き換えて測ると欠陥のない対照でも稜線に公差外が出る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_cad_scan_deviation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 位置合わせの取り方で、外れて見える場所が変わる: CAD と点群の差(合成)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-cad-scan-deviation">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><img src="../articles/assets/poc/poc_fourier_ptychography/story.ja.gif" alt="4 倍の対物で、単色の平行光で照らした 20 倍と同じ細かさ(フーリエ・タイコグラフィ、合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png">4 倍の対物で、単色の平行光で照らした 20 倍と同じ細かさ(フーリエ・タイコグラフィ、合成)</a></div><p>低倍率の対物レンズは視野が広い代わりに、細かいところが見えない。合成のチャートで、照明の角度を変えて撮った像を周波数空間でつなぎ直すと、単色の平行光で照らした 20 倍の対物と同じ要素まで分解した。普通の照明の同じ対物にはまだ届かず、照明の重なりが足りない条件では答えを出さずに拒否する。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_fourier_ptychography" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 4 倍の対物で、単色の平行光で照らした 20 倍と同じ細かさ(フーリエ・タイコグラフィ、合成)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-fourier-ptychography">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_itof_multifreq/01_warehouse_unwrap.png"><img src="../articles/assets/poc/poc_itof_multifreq/story.ja.gif" alt="間接 ToF の距離はどこで壊れるか(合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png">間接 ToF の距離はどこで壊れるか(合成)</a></div><p>間接 ToF は、変調した光が戻るまでの位相のずれから距離を測る。合成の信号では、周波数を組み合わせると 18.7 m まで距離を一意に読める。多重反射や物の縁では、警告なしに距離が飛ぶ。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_itof_multifreq" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 間接 ToF の距離はどこで壊れるか(合成)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-itof-multifreq">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><img src="../articles/assets/poc/poc_telecentric_metrology/story.ja.gif" alt="公開のテレセン実画像で倍率を測り、論文の値と論文自身のばらつきの内で一致" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 実データ</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png">公開のテレセン実画像で倍率を測り、論文の値と論文自身のばらつきの内で一致</a></div><p>段差のある部品を一枚の画像で測ると、普通のレンズでは近い面ほど大きく写る。論文で公開されたテレセントリックレンズの実画像から測った倍率は論文の値と合ったが、論文自身の値が ±0.25 % 散るので、それより細かい一致とは読まない。傾いた板の同心円の中心がずれないことが、その証拠になる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_telecentric_metrology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 公開のテレセン実画像で倍率を測り、論文の値と論文自身のばらつきの内で一致">?</button></span></p><p class="vm">真値: 実データ · <a href="more.html#d-poc-telecentric-metrology">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><img src="../articles/assets/poc/poc_virtual_sem_kv_cd_bse/story.ja.gif" alt="仮想 SEM: 加速電圧で像が変わる(模型を実測の反射電子の量で採点)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 公表値</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png">仮想 SEM: 加速電圧で像が変わる(模型を実測の反射電子の量で採点)</a></div><p>SEM の像は表面の写真ではなく、固体の中で散乱した電子のうち外へ出てきたものの集計である。電子を一つずつ追う模型を組み、反射電子の量を 7 元素の実測データベースと照合した。線幅の真値つきの実画像は無く、加速電圧で線幅の読みが変わるという結果は模型の中の話である。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_virtual_sem_kv_cd_bse" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 仮想 SEM: 加速電圧で像が変わる(模型を実測の反射電子の量で採点)">?</button></span></p><p class="vm">真値: 公表値 · <a href="more.html#d-poc-virtual-sem-kv-cd-bse">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><img src="../articles/assets/poc/poc_real_tum_rgbd_slam/story.ja.gif" alt="公開の実測 RGB-D で隣り合う画像の位置合わせを採点する ―― 等速の予測に対する誤差の比は 0.45〜0.82(分割で選ばれる外れの捨て方しだい、1 系列 32 枚)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 実データ</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png">公開の実測 RGB-D で隣り合う画像の位置合わせを採点する ―― 等速の予測に対する誤差の比は 0.45〜0.82(分割で選ばれる外れの捨て方しだい、1 系列 32 枚)</a></div><p>机の上を撮った公開データのひと続きの深度画像で、隣り合う画像の位置合わせをモーションキャプチャの真値と比べた。合わせないときより誤差は減ったが、等速の予測と比べた良さは、外れた対応の捨て方と 8 通りの画像の分け方で大きく変わった。小さな窓の平面の残差は距離とともに増えたが、距離の二乗かどうかは決められなかった。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_tum_rgbd_slam" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 公開の実測 RGB-D で隣り合う画像の位置合わせを採点する ―― 等速の予測に対する誤差の比は 0.45〜0.82(分割で選ばれる外れの捨て方しだい、1 系列 32 枚)">?</button></span></p><p class="vm">真値: 実データ · <a href="more.html#d-poc-real-tum-rgbd-slam">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_good_sample_variation_model/01_band_width_alignment.png"><img src="../articles/assets/poc/poc_good_sample_variation_model/story.ja.gif" alt="良品のばらつきで欠陥を探す: 実画像では誤検出率が守られない" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 実データ</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png">良品のばらつきで欠陥を探す: 実画像では誤検出率が守られない</a></div><p>良品を何枚も撮り、画素ごとのいつものばらつきから外れた所を欠陥とするのは、外観検査の古典的な方法である。誤検出率を先に宣言して帯の幅を決めるようにし、公開の実画像 200 枚で採点した。位置合わせの有無が良品の枚数より効く一方、宣言した誤検出率は実画像では守られなかった。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_good_sample_variation_model" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 良品のばらつきで欠陥を探す: 実画像では誤検出率が守られない">?</button></span></p><p class="vm">真値: 実データ · <a href="more.html#d-poc-good-sample-variation-model">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><img src="../articles/assets/poc/poc_real_walnut_cbct/story.ja.gif" alt="実測 CT: 縦ずれを無視すると別の断面を再構成してしまい、その誤りは外の参照で初めて分かる" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 実データ</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png">実測 CT: 縦ずれを無視すると別の断面を再構成してしまい、その誤りは外の参照で初めて分かる</a></div><p>公開されている実測のコーンビーム CT(クルミ)を、FDK と反復法で再構成した。投影 300 枚を使い配布元の参照で採点すると、縦ずれを無視した再構成は別の断面を作ることになり、参照から遠くなる。そのデータ自体に矛盾は無いので再投影の残差は変わらず、これは作りの上で当然である。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_walnut_cbct" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実測 CT: 縦ずれを無視すると別の断面を再構成してしまい、その誤りは外の参照で初めて分かる">?</button></span></p><p class="vm">真値: 実データ · <a href="more.html#d-poc-real-walnut-cbct">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><img src="../articles/assets/poc/poc_bottle_pattern_inverse/story.ja.gif" alt="背景の縞の歪みからガラス瓶を逆に測る(シミュレーション): 同じ仮定の下の復元と、分けられない量" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png">背景の縞の歪みからガラス瓶を逆に測る(シミュレーション): 同じ仮定の下の復元と、分けられない量</a></div><p>透明な瓶は後ろの縞を歪めて見せる。画素ごとに背景の位置を求め、外半径・壁厚・屈折率・液面を逆に当てはめて、充填 5 通りの真値で採点した。分けられない量も出すが、真値は自作のシミュレーションで、実物の瓶では確かめていない。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_bottle_pattern_inverse" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 背景の縞の歪みからガラス瓶を逆に測る(シミュレーション): 同じ仮定の下の復元と、分けられない量">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-bottle-pattern-inverse">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><img src="../articles/assets/poc/poc_ai_built_inspection_scored/story.ja.gif" alt="AI に検査を組ませ、公開実データで採点する(ローカル LLM が偶然を超える検査を組めたのはひび割れ 60 回中 5 回、ろうそく 0 回)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 実データ</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png">AI に検査を組ませ、公開実データで採点する(ローカル LLM が偶然を超える検査を組めたのはひび割れ 60 回中 5 回、ろうそく 0 回)</a></div><p>課題を自然言語で渡し、ローカルの LLM に MCP だけでレシピを組ませ、公開の実画像の真値で採点した。ひび割れで偶然を超える検査を組めた回はわずかで、画像の統計ひとつの基準線(AUROC 0.999)にはどれも届かなかった。ろうそくは一度も組めず、クラウドの LLM も条件はそろわないが既存のレシピに届かなかった。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_ai_built_inspection_scored" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: AI に検査を組ませ、公開実データで採点する(ローカル LLM が偶然を超える検査を組めたのはひび割れ 60 回中 5 回、ろうそく 0 回)">?</button></span></p><p class="vm">真値: 実データ · <a href="more.html#d-poc-ai-built-inspection-scored">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><img src="../articles/assets/poc/poc_3d_sensor_modalities/story.ja.gif" alt="同じ部品を 3-D センサ 5 方式で測るシミュレーション ―― 材質ごとにどこで壊れるか" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_3d_sensor_modalities/01_map.png">同じ部品を 3-D センサ 5 方式で測るシミュレーション ―― 材質ごとにどこで壊れるか</a></div><p>同じ部品を、方式の違う立体センサの模型で、つや消し・金属光沢・半透明・黒の材質ごとに測ったシミュレーションである。形の外れを共通の物差し 0.1 mm で数え、寸法表の真値と比べた。方式ごとに分解能の桁が違うので順位ではなく、どの材質のどこで壊れるかを見る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_3d_sensor_modalities" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 同じ部品を 3-D センサ 5 方式で測るシミュレーション ―― 材質ごとにどこで壊れるか">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-3d-sensor-modalities">くわしく</a></p></div></div>

## 準目玉

<div class="vc"><a href="../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_photoelasticity/01_polariscope.png"><img src="../articles/assets/poc/poc_photoelasticity/story.ja.gif" alt="押した円板の応力が縞で見える(光弾性、合成)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4">押した円板の応力が縞で見える(光弾性、合成)</a></div><p>透明な樹脂に力を加えて偏光を通すと、内部の応力が縞として見える。円板を押しつぶした応力場を偏光像にし、縞次数が 0.5 を超えて位相が巻いた画素から応力を戻した。巻き戻した後に外れた画素の大半は巻きではなく、位相シフト光弾性で以前から知られた符号のあいまいさと同じ画素だった。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_photoelasticity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 押した円板の応力が縞で見える(光弾性、合成)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-photoelasticity">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><img src="../articles/assets/poc/poc_equipment_selection_map/story.ja.gif" alt="照明 × カメラ × レンズ 60 通りで同じ傷を撮る機材選びの地図(合成の試験)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png">照明 × カメラ × レンズ 60 通りで同じ傷を撮る機材選びの地図(合成の試験)</a></div><p>外観検査の機材選びを、同じ傷で事前に試した。照明・カメラ・レンズの 60 通りで撮り、何 µm の傷から見つかるかを揺れの幅つきで地図にした。合成の試験なので、実機の性能ではない。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_equipment_selection_map" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 照明 × カメラ × レンズ 60 通りで同じ傷を撮る機材選びの地図(合成の試験)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-equipment-selection-map">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><img src="../articles/assets/poc/poc_real_stereo_multiscanline/story.ja.gif" alt="実写のステレオで視差・面・円の姿勢" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 実データ</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png">実写のステレオで視差・面・円の姿勢</a></div><p>実写のステレオ対から、視差・距離・面・円の姿勢まで求めた。Middlebury 2014 の真値の視差で平均誤差を採点し、OpenCV と比べた。両方が有効な画素だけで比べるとほぼ同等で、差の多くはどこを無効にするかの選び方から来る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_stereo_multiscanline" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写のステレオで視差・面・円の姿勢">?</button></span></p><p class="vm">真値: 実データ · <a href="more.html#d-poc-real-stereo-multiscanline">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_polarization_specular/10_glare_cover.png"><img src="../articles/assets/poc/poc_polarization_specular/story.ja.gif" alt="フィルムの映り込みは偏光で 9 割消える。この照明では偏光フィルタ 1 枚で足りる(合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png">フィルムの映り込みは偏光で 9 割消える。この照明では偏光フィルタ 1 枚で足りる(合成)</a></div><p>包装フィルムの映り込みで読めない印字を、画素ごとに偏光子を持つカメラで拡散の成分と映り込みに分ける。映り込みは約 9 割消えるが、この照明では固定の偏光フィルタを付けた普通のカメラの方が印字を読みやすい。偏光カメラが追いつくのは照明を広げたときで、場面はフレネルの式で描いた合成(実写とは未照合)。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_polarization_specular" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: フィルムの映り込みは偏光で 9 割消える。この照明では偏光フィルタ 1 枚で足りる(合成)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-polarization-specular">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_solar_el_inspection/15_real_cover.png"><img src="../articles/assets/poc/poc_solar_el_inspection/story.ja.gif" alt="太陽電池セルの EL 実画像: 遮光マスクの暗部は出力低下を追い、全体が暗くなる欠陥は追わない" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 公開の実データ(真値は I-V の実測)</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png">太陽電池セルの EL 実画像: 遮光マスクの暗部は出力低下を追い、全体が暗くなる欠陥は追わない</a></div><p>公開の実セルの EL 像で暗部の面積を数え、I-V で測った出力の低下と順位を比べた。合成で効いたフィンガーとバスバーの割り方は縁の帯状のマスクごと消し、実データで直した版も平均の明るさだけ(順位相関 0.57)とはっきりした差が無い。セル全体が暗くなる欠陥では、どの数え方も出力の低下を追わない。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_solar_el_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 太陽電池セルの EL 実画像: 遮光マスクの暗部は出力低下を追い、全体が暗くなる欠陥は追わない">?</button></span></p><p class="vm">真値: 公開の実データ(真値は I-V の実測) · <a href="more.html#d-poc-solar-el-inspection">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_interferometry_step/10_csi_scan_still.png"><img src="../articles/assets/poc/poc_interferometry_step/story.ja.gif" alt="白色干渉でナノメートルの段差を測る(合成)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4">白色干渉でナノメートルの段差を測る(合成)</a></div><p>合成した走査の像で、白色干渉計が縞のコントラストのいちばん強い高さから読む段差を測り返した。単発の測定のばらつき(標準偏差)は 10.5 nm 以上で、繰り返しの平均に残る偏りは雑音と区別できない。走査の刻みが粗すぎると、雑音が無くても誤差が残る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_interferometry_step" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 白色干渉でナノメートルの段差を測る(合成)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-interferometry-step">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_tdi_linescan/01_tdi_stages_defects.png"><img src="../articles/assets/poc/poc_tdi_linescan/story.ja.gif" alt="暗いラインでも TDI を積むと薄い傷が浮く(合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png">暗いラインでも TDI を積むと薄い傷が浮く(合成)</a></div><p>フィルムや鋼板のように流れてくるものは、ラインセンサで撮る。合成の冷延鋼板に薄い欠陥を仕込み、典型値のセンサの模型で暗いラインを撮ると、露光を 64 段積み重ねたときに雑音に埋もれていた傷や異物が地合いから浮かんだ。搬送と撮像の同期がずれると、積んだ像が流れてぼける。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_tdi_linescan" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 暗いラインでも TDI を積むと薄い傷が浮く(合成)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-tdi-linescan">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_illumination_cone_vs_na/02_works_by_cone.png"><img src="../articles/assets/poc/poc_illumination_cone_vs_na/story.ja.gif" alt="照明の円錐の開きで打痕や傷が見えたり消えたりする(合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png">照明の円錐の開きで打痕や傷が見えたり消えたりする(合成)</a></div><p>鏡面に近い金属部品の浅い打痕やヘアラインの傷は、光源を替える前に、各点に届く光の円錐の開きと向きで見え方を設計できる。一様な円錐とテレセンの観察の合成で、円錐の半角を 4° にすると、ヘアラインの筋が消えて傷だけが黒く残った。機材選びの地図の奥にある物理で、実写との突き合わせは未了。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_illumination_cone_vs_na" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 照明の円錐の開きで打痕や傷が見えたり消えたりする(合成)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-illumination-cone-vs-na">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4"><img src="thumbs/poc_real_defect_floor.jpg" alt="雑音をそろえても、実写の地では弱い欠陥の検出限界が合成の 2.03〜3.47 倍に悪化する" loading="lazy" width="260" height="260"><b>&#9654;</b><i class="vtb">真値: 実写の地</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4">雑音をそろえても、実写の地では弱い欠陥の検出限界が合成の 2.03〜3.47 倍に悪化する</a></div><p>検査の現場では、弱い欠陥がどこまで見えるかを平らな地に雑音を載せた合成画像で見積もることが多い。雑音の量をそろえても、実写の地では検出限界がどれも合成の 2.03 倍以上に悪くなった。限界を決めていたのは雑音ではなく、目地のような地の構造だった。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_defect_floor" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 雑音をそろえても、実写の地では弱い欠陥の検出限界が合成の 2.03〜3.47 倍に悪化する">?</button></span></p><p class="vm">真値: 実写の地 · <a href="more.html#d-poc-real-defect-floor">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_mixed_case_depalletizing/01_overview_same_pattern.png"><img src="../articles/assets/poc/poc_mixed_case_depalletizing/story.ja.gif" alt="混載パレットの箱を深度の段差・V 字・カラーの溝で分ける(シミュレーション)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4">混載パレットの箱を深度の段差・V 字・カラーの溝で分ける(シミュレーション)</a></div><p>合成の場面で、詰めて並んだ同じ柄の段ボールを、天井の深度カメラとカラーで見分けて下ろす。深度の段差では同じ柄の箱を分けられず、深度の浅い溝とカラーの暗い溝の勝ち負けは、天面の合わせ目の作り 28 通りの地図で入れ替わった。同じ柄では合わせ目が深いとカラー、切り口が広く開きテープが無く溝が浅いときだけ深度の溝が上になる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_mixed_case_depalletizing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 混載パレットの箱を深度の段差・V 字・カラーの溝で分ける(シミュレーション)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-mixed-case-depalletizing">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png"><img src="../articles/assets/poc/poc_tem_ctf_thon_rings/story.ja.gif" alt="実写の電顕像から焦点外れを推定、著者の値と 0.21 % 以内" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 実データ(参照は著者の CTFFIND3 の推定値)</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png">実写の電顕像から焦点外れを推定、著者の値と 0.21 % 以内</a></div><p>透過電子顕微鏡の像は、焦点の外し方によって細部の明暗が反転する。この結像を組み立てて公開の実写から焦点外れを推定すると、著者の解析ソフトの値と 0.21 % 以内で一致した。同じ推定は材料や半導体の電顕でも膜のリングから焦点を合わせるのに使うが、確かめたのは生物試料の公開データだけ。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_tem_ctf_thon_rings" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写の電顕像から焦点外れを推定、著者の値と 0.21 % 以内">?</button></span></p><p class="vm">真値: 実データ(参照は著者の CTFFIND3 の推定値) · <a href="more.html#d-poc-tem-ctf-thon-rings">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><img src="../articles/assets/poc/poc_sam_hybrid_bonding_voids/story.ja.gif" alt="接合面のボイドを超音波の位相で見つける(シミュレーション)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png">接合面のボイドを超音波の位相で見つける(シミュレーション)</a></div><p>積み重ねたチップの接合面にできる小さなボイドを超音波顕微鏡で探す、シミュレーションである。直径 16 µm 以上のボイドは、反射の位相の像で反転して光った。明るさの像では、小さなボイドの多くが良品に紛れる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_sam_hybrid_bonding_voids" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 接合面のボイドを超音波の位相で見つける(シミュレーション)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-sam-hybrid-bonding-voids">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_lidar_terrain_change/15_real_dod_still.png"><img src="../articles/assets/poc/poc_lidar_terrain_change/story.ja.gif" alt="2 時期の航空 LiDAR: 系統差を引かないと全面が掘れて見える" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 実データ</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png">2 時期の航空 LiDAR: 系統差を引かないと全面が掘れて見える</a></div><p>公開の航空 LiDAR で同じ公園を別々の年に測った地面を引き算すると、区画全体が沈んだように見え、全面が掘れたことになった。平坦部で 0.183 m の系統差を合わせると、残るのは建物まわりの変化だけ。合成の斜面では、変化した場所が視野の大きな割合を占めると、位置合わせが変化そのものを吸い込んで土量が潰れた。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_lidar_terrain_change" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 2 時期の航空 LiDAR: 系統差を引かないと全面が掘れて見える">?</button></span></p><p class="vm">真値: 実データ · <a href="more.html#d-poc-lidar-terrain-change">くわしく</a></p></div></div>

<div class="vc"><a href="../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png"><img src="../articles/assets/poc/poc_moire_alignment/story.ja.gif" alt="見えない格子 2 枚を重ね、モアレ縞で nm のずれを読む(合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真値: 自作合成</i></a><div class="vt"><div class="vh"><a href="../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png">見えない格子 2 枚を重ね、モアレ縞で nm のずれを読む(合成)</a></div><p>半導体の露光では、マスクとウェハをナノメートルの精度で重ねる。カメラのぼけで見えない細かい格子どうしを重ねると縞が現れ、白色雑音だけの合成ではナノメートル刻みのずれを誤差 0.08 nm で読んだ。公表の位置合わせ精度はこれよりずっと粗く、マークの非対称やギャップなどの系統誤差で決まるが、この合成には入っていない。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_moire_alignment" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 見えない格子 2 枚を重ね、モアレ縞で nm のずれを読む(合成)">?</button></span></p><p class="vm">真値: 自作合成 · <a href="more.html#d-poc-moire-alignment">くわしく</a></p></div></div>

## シリーズ記事

<div class="vser">
<a href="https://qiita.com/furuse-kazufumi/items/c1606bcfa2085d204ad6"><img src="thumbs/series_museum.gif" alt="紙面の計測館" loading="lazy" width="480" height="270"><strong>紙面の計測館</strong><span>真値を自分で仕込んだ PoC の展示館</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/b6498dc822bf9eed100f"><img src="thumbs/series_table_tennis.gif" alt="卓球" loading="lazy" width="480" height="270"><strong>卓球</strong><span>跳ねと摩擦を映像から測る</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/1f128b8a36df373c11c7"><img src="thumbs/series_driving.gif" alt="自動運転" loading="lazy" width="480" height="270"><strong>自動運転</strong><span>定理と第 2 実装で採点する</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/331af639c2b9a1493576"><img src="thumbs/series_connectome.gif" alt="コネクトーム(脳の配線図)" loading="lazy" width="480" height="270"><strong>コネクトーム(脳の配線図)</strong><span>ハエの視覚モデルを体に載せて測る</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/57e2f1e5a09165e58b65"><img src="thumbs/series_humanoid.gif" alt="ヒューマノイド運動会" loading="lazy" width="480" height="270"><strong>ヒューマノイド運動会</strong><span>画像処理が審判をする自宅の運動会</span></a>
</div>

[おまけ:そのほかの PoC](more.md)も見る。

<details markdown="1">
<summary><b>試してみる</b> (Python 3.11)</summary>

```
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
pip install -e ".[opencv]"
python examples/poc_focus_stacking.py
```

焦点合成の PoC が約 20 秒で走り、真値に対する数字と `PASS` を印字します。図は `out/figures/poc_focus_stacking/` に書かれます。

</details>

<details markdown="1">
<summary><b>リンク</b></summary>

- [GitHub(ソースコード)](https://github.com/furuse-kazufumi/fullseye)
- [ギャラリー(全部の図)](../GALLERY.md)
- [演算子を探す・AI(RAG)から使う](../AI_RAG_GUIDE.md) · [MCP から使う](../MCP.md)
- [ドキュメント索引](../README.md)

</details>

<details markdown="1">
<summary><b>論文情報</b></summary>

- **題目**: Fullseye：型付き演算子と物理シミュレーションに基づく画像検査・三次元計測基盤
- **著者**: 古瀬 和文(個人研究者)
- **発表**: ViEW2026 ビジョン技術の実利用ワークショップ
- **論文 PDF**: [日本語](paper/101.pdf) · [English](paper/101_en.pdf) · [简体中文](paper/101_zh.pdf)
- [ポスター(9 枚を 1 枚に並べた PDF)](poster/fullseye_view2026_poster_ja.pdf) · [画像](poster/fullseye_view2026_poster_ja.png)

**概要**: 画像検査・三次元計測の処理を，入出力のデータ型を宣言した演算子の連鎖として組み立て，物理・撮像シミュレーションで作った真値に対して定量評価し，処理手順・評価・失敗条件を記録して再利用できるオープンソース基盤Fullseyeを提案する．約3,000の型付き演算子，型の不整合を実行前に退ける検査，多言語の演算子検索（RAG），真値つきの200本超の実証プログラムからなり，代表例の定量評価と，合成・実測・実機の検証段階の区別について報告する．

</details>

<style>
.vask{position:fixed;right:14px;bottom:14px;z-index:30}
body{padding-bottom:72px}
.vask>summary{list-style:none;display:block;width:48px;height:48px;border-radius:50%;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.35);user-select:none}
.vask>summary::-webkit-details-marker{display:none}
.vask>summary svg{display:block}
.vask-p{position:absolute;right:0;bottom:58px;width:min(340px,calc(100vw - 28px));max-height:calc(100vh - 86px);overflow-y:auto;box-sizing:border-box;border:1px solid #d0d7de;border-radius:8px;padding:10px 12px;background:#fff;box-shadow:0 4px 16px rgba(0,0,0,.25);font-size:14px;line-height:1.5}
.vask-p p{margin:0 0 6px}
.vask-p [hidden]{display:none}
.vask-p textarea{width:100%;box-sizing:border-box;font:inherit;font-size:16px;padding:6px 8px;border:1px solid #d0d7de;border-radius:6px}
.vask-p .vask-c{padding:6px 8px;border-radius:6px;background:#f6f8fa}
.vask-c button{float:right;width:24px;height:24px;margin:0 0 0 6px;padding:0;border:1px solid #d0d7de;border-radius:50%;background:#fff;color:#0D2039;font:inherit;line-height:1;cursor:pointer}
.vask-s{display:flex;flex-wrap:wrap;gap:2px 14px;margin:0 0 8px}
.vask-s label{display:inline-flex;align-items:center;gap:4px;cursor:pointer}
.vask-b{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 6px}
.vask-b button,.vask-b a{font:inherit;line-height:1.2;padding:8px 12px;border:1px solid #0D2039;border-radius:6px;background:#fff;color:#0D2039;text-decoration:none;cursor:pointer}
.vask-b a{background:#0D2039;color:#fff;font-weight:700}
.vask-p .vask-k{margin:8px 0 2px;font-size:12px;color:#57606a}
.vask-p .vask-m{min-height:1.2em;color:#1a7f37}
.vask-p .vask-e{color:#9a6700}
.vask-p .vask-n{font-size:12px;color:#57606a;margin:0}
.vq{position:relative;display:none;box-sizing:border-box;width:20px;height:20px;margin:0 0 0 4px;padding:0;border:2px solid #14B8A6;border-radius:50%;background:#0D2039;color:#FFF3D6;font:700 12px/16px "Segoe UI","Helvetica Neue",Arial,sans-serif;text-align:center;vertical-align:text-bottom;cursor:pointer;-webkit-appearance:none;appearance:none}
.vq::after{content:"";position:absolute;left:-9px;top:-9px;right:-9px;bottom:-9px}
.vq:hover,.vq:focus-visible{background:#14B8A6;color:#0D2039}
@media screen{.vjs .vq{display:inline-block}}
.vqw{white-space:nowrap}
.vcell{position:relative}
.vcell>.vq{position:absolute;left:5px;top:5px;margin:0;box-shadow:0 0 0 1px rgba(255,255,255,.8)}
.vcell>.vq::after{left:-5px;top:-5px;right:-11px;bottom:-11px}
@media print{.vask,.vq{display:none}}
</style>

<details class="vask" id="vask" data-prompt="画像処理ライブラリ Fullseye(https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye)で、次の課題にどう取り組めるかを教えてください。&#10;課題: {q}&#10;&#10;用途別の索引 https://furuse.work/CAPABILITIES.html と op の索引 https://furuse.work/ops/INDEX.html を読み、そこに書かれている内容だけを根拠に、(1) 使う op の組み合わせと順番、(2) 限界と注意、(3) 参考にしたページの URL を答えてください。文書に無いことは「文書に無い」と答え、op の名前を推測で作らないでください。日本語で答えてください。ページを読めず、下に索引の写しも無い場合は、推測で答えずに「ページを読めない」と答えてください。" data-empty="先に、相談したいことを書いてください。" data-copied="相談文をコピーしました。開いた AI に質問が入っていないとき、AI がページを読めないと答えたときは、貼り付けてください。" data-failed="コピーできませんでした。下の文を選んで写してください。" data-poc-prompt="画像処理ライブラリ Fullseye(https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye)の展示「{label}」について教えてください。&#10;質問: {q}&#10;&#10;この展示の公式の説明(展示の台帳の文)を下に貼ります(全文: {url})。&#10;---&#10;{note}&#10;---&#10;この説明と、説明の中のリンク先に書かれていることだけを根拠に答えてください。説明に無いことは「説明に無い」と答え、数字や op の名前を推測で作らないでください。専門外の人にも分かる言葉で、日本語で答えてください。" data-poc-q="この展示は何をしていて、何が分かるのですか。限界も教えてください。" data-poc-ph="例: この方法の限界は? ほかの材料にも使える?" data-poc-none="(説明の本文は上の URL にあります)" data-index="下は用途別の索引の写しです(1 行 = できること: 使う op の順/例のスクリプト)。上の URL を読めない場合は、この写しだけを根拠に答えてください。" data-poc-cut="(説明はここで切れています。続きは上の URL の全文にあります)" data-wait="説明を読み込んでいます。少し待って、もう一度押してください。" data-nonote="説明を読み込めませんでした。相談文には説明の URL だけが入っています。" data-unknown="その展示の説明が見つかりませんでした。課題から相談できます。">
<summary title="AI に相談する" aria-label="AI に相談する"><svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true" focusable="false"><circle cx="24" cy="24" r="24" fill="#0D2039"/><circle cx="24" cy="24" r="20" fill="none" stroke="#14B8A6" stroke-width="5"/><circle cx="24" cy="24" r="14.2" fill="none" stroke="#F5A524" stroke-width="3.2"/><circle cx="24" cy="24" r="10.6" fill="#FFF3D6"/><text x="24" y="30.4" text-anchor="middle" font-family="Segoe UI,Helvetica Neue,Arial,sans-serif" font-size="18" font-weight="700" fill="#0D2039">?</text></svg></summary>
<div class="vask-p">
<p><b>AI に相談する</b></p>
<p id="vask-lead">やりたい検査や計測を書くと、お使いの AI(Perplexity・ChatGPT など)が Fullseye の文書を読んで、op の組み合わせを答えます。</p>
<p id="vask-poc" class="vask-c" hidden><button type="button" id="vask-poc-x" title="展示の指定を外す" aria-label="展示の指定を外す">&#215;</button><b id="vask-poc-name"></b><br><span id="vask-poc-lead">この展示について、お使いの AI に聞けます。質問を空のままにすると、概要を聞きます。</span></p>
<textarea id="vask-q" rows="3" maxlength="300" placeholder="例: 光沢のある金属部品の細い傷を見つけたい" aria-label="相談したい課題"></textarea>
<p class="vask-k" id="vask-ai-label">どの AI で聞きますか</p>
<div class="vask-s" role="radiogroup" aria-labelledby="vask-ai-label"><label><input type="radio" name="vask-ai" value="pplx" checked> Perplexity</label><label><input type="radio" name="vask-ai" value="gpt"> ChatGPT</label><label><input type="radio" name="vask-ai" value="claude"> Claude</label></div>
<div class="vask-b"><a id="vask-go" href="https://www.perplexity.ai/" target="_blank" rel="noopener">相談する</a><button type="button" id="vask-copy">相談文をコピー</button></div>
<p id="vask-msg" class="vask-m" role="status" aria-live="polite"></p>
<textarea id="vask-out" rows="4" readonly hidden aria-label="相談文をコピー"></textarea>
<p class="vask-n">書いた文は、押したときに選んだ AI のサービスへ渡ります(このサイトには送られません)。答えは文書で確かめてください。</p>
</div>
</details>

<script>
(function () {
  var box = document.getElementById("vask");
  if (!box) { return; }
  // The small "?" buttons (button.vq) do nothing without this script, so the style hides them until it runs.
  var root = document.documentElement;
  if (root && root.classList) { root.classList.add("vjs"); }
  var q = document.getElementById("vask-q"), msg = document.getElementById("vask-msg"), out = document.getElementById("vask-out");
  var go = document.getElementById("vask-go"), lead = document.getElementById("vask-lead");
  var pocRow = document.getElementById("vask-poc"), pocName = document.getElementById("vask-poc-name"), pocX = document.getElementById("vask-poc-x");
  var SERVICES = {"pplx": ["https://www.perplexity.ai/", "https://www.perplexity.ai/search?q="], "gpt": ["https://chatgpt.com/", "https://chatgpt.com/?q="], "claude": ["https://claude.ai/new", "https://claude.ai/new?q="]};
  var NOTES = "ask/", NOTE_URL = "https://furuse.work/view2026/ask/", NOTE_LANG = "ja";
  var URL_Q = 150, POC_Q = 100, ROOM = 5200;
  var POC_L = 1300;
  var WAIT_MS = 6000;
  var PH = q.getAttribute("placeholder") || "", poc = null, INDEX = "", wanted = false, opener = null;
  var pocLead = document.getElementById("vask-poc-lead"), POC_LEAD = pocLead ? pocLead.textContent : "";
  var POC_X = pocX ? pocX.getAttribute("title") || "" : "", cleared = false, PAGE_MAX = 12000, pageMemo;
  // Under /ops/ (only the box made for those pages carries data-page-prompt): a help page or a guide is asked about as a page;
  // the index of one family is named in the general question; the top index is the general question as it is.
  var where = (function () {
    var path = typeof location !== "undefined" && location.pathname ? location.pathname : "";
    var m = /\/ops\/(?:(.*)\/)?([^\/]+?)(?:\.html)?$/.exec(path);
    if (!m || !box.getAttribute("data-page-prompt")) { return {}; }
    var url = "https://furuse.work/" + path.replace(/^\/+/, "");
    if (/^INDEX(\.[a-z]+)?$/.test(m[2])) { return m[1] ? {index: true, here: url} : {index: true}; }
    return {page: url};
  })();
  // On an index, say where one operator is asked about: on that operator's own help page.
  if (where.index && lead && box.getAttribute("data-tip")) { lead.textContent = (lead.textContent || "") + box.getAttribute("data-tip"); }
  function chosen() {
    var r = box.querySelector('input[name="vask-ai"]:checked');
    return SERVICES[r ? r.value : ""] || SERVICES["pplx"];
  }
  function size(s) { try { return encodeURIComponent(s).length; } catch (e) { return Infinity; } }
  function enc(s) { try { return encodeURIComponent(s); } catch (e) { return encodeURIComponent(s.replace(/[\uD800-\uDFFF]/g, "")); } }
  function fill(tpl, v) { return tpl.replace(/\{(label|q|url|note)\}/g, function (m, k) { return v[k]; }); }
  function load(name) {
    if (typeof fetch !== "function") { return Promise.resolve(""); }
    // Give up after a few seconds: a stalled venue network must not leave the visitor waiting. Then the question goes without the description.
    return new Promise(function (resolve) {
      var done = false, ctl = typeof AbortController === "function" ? new AbortController() : null;
      var timer = setTimeout(function () { finish(""); if (ctl) { ctl.abort(); } }, WAIT_MS);
      function finish(s) { if (!done) { done = true; clearTimeout(timer); resolve(s); } }
      fetch(NOTES + name + "." + NOTE_LANG + ".txt", ctl ? {signal: ctl.signal} : undefined)
        .then(function (r) { return r.ok ? r.text() : ""; })
        .then(function (s) { finish(s.replace(/\r\n/g, "\n")); }, function () { finish(""); });
    });
  }
  function wantIndex() {
    if (wanted) { return; }
    wanted = true;
    load("capabilities").then(function (s) { INDEX = s.trim(); if (!INDEX) { wanted = false; } });
  }
  function text(forUrl) {
    var t = (q.value || "").replace(/\s+/g, " ").trim();
    var lim = poc ? POC_Q : URL_Q;
    if (forUrl && t.length > lim) { t = t.slice(0, lim).replace(/[\uD800-\uDBFF]$/, "") + "\u2026"; }
    if (!poc) {
      if (!t) { return ""; }
      var g = box.getAttribute("data-prompt").replace("{q}", function () { return t; });
      // On the index of one family, name that index too.
      if (where.here) { g += (box.getAttribute("data-here") || "").replace("{url}", function () { return where.here; }); }
      return !forUrl && INDEX ? g + "\n\n" + box.getAttribute("data-index") + "\n" + INDEX : g;
    }
    // An exhibit and a page (a help page or a guide under /ops/) are asked about the same way, each with its own wording.
    var P = poc.page ? "data-page-" : "data-poc-";
    var tpl = box.getAttribute(P + "prompt"), note = (forUrl && poc.brief) || poc.note || box.getAttribute(P + "none"), lab = poc.label;
    // A very long title alone can overflow the link (a tile title may run past 200 characters): shorten it in the link only.
    if (forUrl && size(lab) > POC_L) {
      while (lab.length > 8 && size(lab) > POC_L) { lab = lab.slice(0, lab.length - 8); }
      lab = lab.replace(/[\uD800-\uDBFF]$/, "") + "\u2026";
    }
    var v = {label: lab, q: t || box.getAttribute(P + "q"), url: poc.url, note: note};
    var s = fill(tpl, v), lo = 0, hi = note.length, mid, part, at;
    var cut = "\n" + (box.getAttribute(P + "cut") || "\u2026");
    if (!forUrl || size(s) <= ROOM) { return s; }
    while (lo < hi) {
      mid = (lo + hi + 1) >> 1;
      v.note = note.slice(0, mid) + cut;
      if (size(fill(tpl, v)) <= ROOM) { lo = mid; } else { hi = mid - 1; }
    }
    // Never cut mid-sentence (a dropped negation or half a number changes the meaning): back up to a sentence end and say it was cut.
    part = note.slice(0, lo);
    at = Math.max(part.lastIndexOf("\u3002"), part.lastIndexOf("\n"), part.lastIndexOf(". "));
    if (at > 60) { part = part.slice(0, at + 1); }
    v.note = part.replace(/\s+$/, "") + cut;
    return fill(tpl, v);
  }
  function say(key) {
    msg.textContent = key ? (box.getAttribute("data-" + key) || "") : "";
    msg.className = key && key !== "copied" ? "vask-m vask-e" : "vask-m";
  }
  function legacy(s) {
    var ta = document.createElement("textarea"), ok = false;
    ta.value = s; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }
  function copy(s) {
    var done = function (ok) {
      say(ok ? (poc && !poc.note ? "nonote" : "copied") : "failed");
      out.hidden = ok;
      if (!ok) { out.value = s; out.focus(); out.select(); }
      return ok;
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(s).then(function () { return done(true); }, function () { return done(legacy(s)); });
    }
    return Promise.resolve(done(legacy(s)));
  }
  function need(ev) {
    // Pressed before the description arrived: do not hand over a question without it; ask the visitor to wait.
    if (poc && poc.loading) { if (ev) { ev.preventDefault(); } say("wait"); return ""; }
    var s = text(false);
    if (!s) { if (ev) { ev.preventDefault(); } say("empty"); q.focus(); }
    return s;
  }
  function setPoc(p) {
    poc = p;
    if (pocRow) { pocRow.hidden = !p; }
    if (lead) { lead.hidden = !!p; }
    if (pocName) { pocName.textContent = p ? p.label : ""; }
    q.setAttribute("placeholder", p ? (box.getAttribute((p.page ? "data-page-" : "data-poc-") + "ph") || PH) : PH);
    // The line under the name and the "x" say what is chosen: an exhibit, or (under /ops/) this page.
    if (pocLead) { pocLead.textContent = p && p.page ? (box.getAttribute("data-page-lead") || POC_LEAD) : POC_LEAD; }
    if (pocX && POC_X) {
      var x = p && p.page ? (box.getAttribute("data-page-clear") || POC_X) : POC_X;
      pocX.setAttribute("title", x); pocX.setAttribute("aria-label", x);
    }
    say(""); out.hidden = true; go.href = chosen()[0];
    if (!p && box.open) { wantIndex(); }
  }
  document.getElementById("vask-copy").addEventListener("click", function () {
    var s = need(null);
    if (s) { copy(s); }
  });
  go.addEventListener("click", function (ev) {
    var s = need(ev), row = chosen();
    if (!s) { go.href = row[0]; return; }
    go.href = row[1] ? row[1] + enc(text(true)) : row[0];
    copy(s);
  });
  if (pocX) { pocX.addEventListener("click", function () { cleared = true; setPoc(null); q.focus(); }); }
  function named(e) {
    // The accessible name is "<caption>: <name>" and the tooltip is the caption: what is left is the exhibit's name.
    var tip = e.getAttribute("title") || "", name = e.getAttribute("aria-label") || "";
    return tip && name.indexOf(tip + ": ") === 0 ? name.slice(tip.length + 2) : "";
  }
  // An exhibit id: 1 to 64 characters of [a-z0-9_], and not the name of the index copy (that file is not an exhibit).
  function okId(id) { return /^[a-z0-9_]{1,64}$/.test(id) && id !== "capabilities"; }
  function openFor(id, label, from) {
    if (!okId(id)) { return; }
    // The id is never shown as a title (anyone can write one into a link). Until the name is known the title stays empty.
    var p = {id: id, label: label || "", named: !!label, note: "", loading: true, url: NOTE_URL + id + "." + NOTE_LANG + ".txt"};
    opener = from || null;
    // A question written for another exhibit (or for this page) is not about this one: start empty.
    // Kept: text written with nothing chosen (a problem first, then the exhibit), and text for the same exhibit opened again.
    if (poc && poc.id !== id) { q.value = ""; }
    setPoc(p);
    box.open = true;
    q.focus();
    load(id).then(function (s) {
      p.note = s.split(/\r?\n---\r?\n/)[0].trim();
      p.loading = false;
      if (!p.named) {
        // Opened with only an id (a link without a name, or "?ask=<id>" in the address) and no description came back
        // (unknown or withdrawn id, offline, timed out): go back to the general question and say so.
        if (!p.note) { if (poc === p) { setPoc(null); say("unknown"); } return; }
        // Otherwise the name is the first line of the description.
        p.label = p.note.split("\n")[0].trim();
        if (poc === p && pocName) { pocName.textContent = p.label; }
      }
      if (poc === p && msg.textContent === (box.getAttribute("data-wait") || "")) { say(""); }
    });
  }
  function pageText() {
    // The text of the page as the visitor sees it. Left out: the site title the layout puts first, the footer, scripts.
    var root = document.querySelector ? document.querySelector(".markdown-body") : null, parts = [], main = [], label = "", i, c, s, em;
    if (!root || !root.children) { return null; }
    var h1s = root.querySelectorAll ? root.querySelectorAll("h1").length : 0;
    for (i = 0; i < root.children.length; i++) {
      c = root.children[i];
      if ((i === 0 && c.tagName === "H1" && h1s > 1) || /(^|\s)footer(\s|$)/.test(c.className || "")
          || c.tagName === "SCRIPT" || c.tagName === "STYLE") { continue; }
      s = (typeof c.innerText === "string" ? c.innerText : c.textContent || "");
      s = s.replace(/\r\n?/g, "\n").replace(/[ \t\u00a0]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
      if (!label && c.tagName === "H1") { label = s.replace(/\s+/g, " "); }
      // A paragraph that is one emphasised note (the caption of a figure the assistant cannot see) is left out of the short version.
      em = c.tagName === "P" && c.children && c.children.length === 1 && c.children[0].tagName === "EM"
        && (c.children[0].textContent || "").replace(/\s+/g, "").length >= s.replace(/\s+/g, "").length;
      if (s) { parts.push(s); if (!em) { main.push(s); } }
    }
    return {label: label, note: parts.join("\n\n"), brief: main.join("\n\n")};
  }
  function capped(note) {
    // A long guide: paste the head only, cut at the end of a line or a sentence, and say that it was cut.
    if (note.length <= PAGE_MAX) { return note; }
    var part = note.slice(0, PAGE_MAX).replace(/[\uD800-\uDBFF]$/, "");
    var at = Math.max(part.lastIndexOf("\n"), part.lastIndexOf("\u3002"), part.lastIndexOf(". "));
    if (at > PAGE_MAX / 2) { part = part.slice(0, at + 1); }
    return part.replace(/\s+$/, "") + "\n" + (box.getAttribute("data-page-cut") || "\u2026");
  }
  function home() {
    // What the box asks about when no exhibit is chosen: this page (a help page or a guide), unless the visitor dropped it with the "x".
    if (!where.page || cleared) { return null; }
    if (pageMemo === undefined) { pageMemo = pageText() || null; }
    if (!pageMemo || !pageMemo.label || !pageMemo.note) { return null; }
    var p = {id: "", label: pageMemo.label, named: true, note: capped(pageMemo.note), loading: false, url: where.page, page: true};
    // The link has room for the head of the text only: it carries the short version (without the figure notes).
    // The copied question carries everything.
    if (pageMemo.brief && pageMemo.brief !== pageMemo.note) { p.brief = capped(pageMemo.brief); }
    return p;
  }
  function openGeneral(from) {
    opener = from || null;
    setPoc(home());
    box.open = true;
    q.focus();
    if (!poc) { wantIndex(); }
  }
  function askOf(href) {
    // "...?ask=<id>" asks about one exhibit, a bare "...?ask" opens the box. Anything else is not ours.
    var m = /[?&]ask(?:=([a-z0-9_]*))?(?:[&#]|$)/.exec(href || "");
    return m ? {id: m[1] || ""} : null;
  }
  document.addEventListener("click", function (ev) {
    var t = ev.target && ev.target.closest ? ev.target : null;
    if (!t) { return; }
    var b = t.closest("button.vq"), a = b ? null : t.closest("a[href]");
    if (b) {
      var card = b.closest(".vc"), head = card ? card.querySelector(".vh a") : null;
      // A tile or a video has no card heading: take the name from the button itself.
      openFor(b.getAttribute("data-ask") || "", head ? head.textContent.replace(/\s+/g, " ").trim() : named(b), b);
      return;
    }
    // A "?" written as a plain link works where scripts do not run (GitHub, PyPI, articles). On this site it opens the box in place.
    var k = a ? askOf(a.getAttribute("href")) : null;
    // An id this box would not open is left to the browser, like any other link. So is a click meant for a new tab or window.
    if (!k || (k.id && !okId(k.id)) || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey || ev.button) { return; }
    ev.preventDefault();
    if (k.id) { openFor(k.id, named(a), a); } else { openGeneral(a); }
  });
  box.addEventListener("change", function () { go.href = chosen()[0]; });
  box.addEventListener("toggle", function () {
    // Closing the box forgets the "x": the next opening starts from this page again (under /ops/).
    if (!box.open) { cleared = false; return; }
    q.focus();
    if (!poc) { var h = home(); if (h) { setPoc(h); } }
    if (!poc) { wantIndex(); }
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Escape" || !box.open) { return; }
    box.open = false;
    // Go back to the "?" that opened the box. The box sits at the end of the page: focusing its own button would strand a keyboard user there.
    var s = opener && opener.focus && opener.isConnected !== false ? opener : box.querySelector("summary");
    opener = null;
    if (s && s.focus) { s.focus(); }
  });
  var own = box.querySelector("summary");
  if (own && own.addEventListener) {
    own.addEventListener("click", function () {
      opener = null;
      // Under /ops/: choose the page before the box opens, so that its first frame already shows it ("toggle" arrives a moment later).
      if (!box.open && !poc) { var h = home(); if (h) { setPoc(h); } }
    });
  }
  // Deep link "...?ask=<id>" (or a bare "...?ask"): a "?" on GitHub, PyPI or in an article is a plain link that lands here with the box open.
  (function () {
    var k = askOf(typeof location !== "undefined" && location.search ? location.search : "");
    if (!k || (k.id && !okId(k.id))) { return; }
    // Handled once: take "ask" out of the address, so that a reload does not open the box again. Other parameters and the fragment stay.
    if (typeof history !== "undefined" && history.replaceState) {
      var rest = location.search.slice(1).split("&").filter(function (x) { return x && !/^ask(=|$)/.test(x); }).join("&");
      try { history.replaceState(history.state, "", location.pathname + (rest ? "?" + rest : "") + (location.hash || "")); } catch (e) {}
    }
    if (!k.id) { openGeneral(null); return; }
    var b = document.querySelector ? document.querySelector('button.vq[data-ask="' + k.id + '"]') : null;
    if (b && b.scrollIntoView) { b.scrollIntoView({block: "center"}); }
    if (b && b.click) { b.click(); } else { openFor(k.id, "", null); }
  })();
})();
</script>
