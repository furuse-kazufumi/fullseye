---
title: "ViEW2026 發表 — Fullseye"
description: "本頁介紹ViEW2026上發表的Fullseye影像檢測、三維量測與物理模擬實例。"
lang: zh-Hant
image: /view2026/thumbs/fullseye_intro.jpg
---

<div class="vlang" markdown="1">

[日本語](../index.md) · [English](../en/index.md) · [简体中文](../zh/index.md) · **繁體中文** · [한국어](../ko/index.md) · [Deutsch](../de/index.md) · [हिन्दी](../hi/index.md) · [Français](../fr/index.md)

</div>

# Fullseye — ViEW2026

**發表:2026 年 12 月 3 日(週四)14:40–15:50(日本時間),互動場次 2,IS2-19**(橫濱 Pacifico,Annex Hall) · [海報(9 張拼成一頁的 PDF)](../poster/fullseye_view2026_poster_ja.pdf) · [圖片](../poster/fullseye_view2026_poster_ja.png) _(ja)_

<div class="vintro"><img src="../thumbs/fullseye_intro.jpg" alt="從同一個三維場景取出影像、深度、法線、陰影與邊緣並分別處理的示意圖" width="640" height="468"><div class="vt"><p>Fullseye 是影像檢測、三維量測與物理模擬的平台。透過 MCP 與 RAG,把型別化的古典影像處理運算子與包含光學設計等感測在內的物理模擬交給 AI,讓它針對每個課題思考組合方式,並在型別一致性檢查以及對照物理與成像模擬產生的真值的評估下,以對話方式解決課題。開放原始碼(Apache-2.0)。</p><p>也可從 C/C++ 呼叫（預覽）：面向開發的 SDK，可將 805 個 op 作為 C 函式呼叫（透過 pybind11 嵌入 Python；指定已安裝 Fullseye 的 Python 環境即可使用）。每次 push 與 PR 時，CI 都會在 Linux 的 GCC 與 Windows 的 MSVC、MinGW gcc 上建置、執行，並與 Python 比對。說明 → <a href="https://github.com/furuse-kazufumi/fullseye/blob/master/docs/C_API.md"><code>C_API.md</code></a></p></div></div>

點按圖塊即可開啟影片或圖(▶ = 動態)。

本頁只展示 30 件展品。其餘 287 件在[附加頁](more.md)。

[發表後新增的 PoC 案例在這裡](../../pocs/en/)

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

<a id="videos"></a>
## 觀看影片

<div class="vg vyt">
<div class="vcell"><a class="vyt-link" href="https://youtu.be/FBtlYrHev74" target="_blank" rel="noopener"><img src="../thumbs/go2_trail_footholds.jpg" alt="Unitree Go2、深度で足場を選んで 5 段の山道に挑む" loading="lazy" width="320" height="320"><b>&#9654;</b><span>Unitree Go2、深度で足場を選んで 5 段の山道に挑む <em>(ja)</em><br><small>4:59 · 在 YouTube 觀看</small></span></a><button type="button" class="vq" data-ask="go2_trail_footholds" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: Go2 依深度選擇落腳點,挑戰 5 段山路">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/oP1TBK9NwQM" target="_blank" rel="noopener"><img src="../thumbs/g1_iroha_climb.jpg" alt="【シミュレーション】人型ロボット Unitree G1 が地形データの山道を歩いて登る(試作・MuJoCo・Fullseye)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>【シミュレーション】人型ロボット Unitree G1 が地形データの山道を歩いて登る(試作・MuJoCo・Fullseye) <em>(ja)</em><br><small>11:06 · 在 YouTube 觀看</small></span></a><button type="button" class="vq" data-ask="g1_iroha_climb" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: G1 攀登之字形山路">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/XN1mGAftSlY" target="_blank" rel="noopener"><img src="../thumbs/carla_iroha_haze.jpg" alt="いろは坂 第 2 便――森と霞の山道を、Fullseye のカメラと LiDAR だけで登って下る" loading="lazy" width="320" height="320"><b>&#9654;</b><span>いろは坂 第 2 便――森と霞の山道を、Fullseye のカメラと LiDAR だけで登って下る <em>(ja)</em><br><small>9:40 · 在 YouTube 觀看</small></span></a><button type="button" class="vq" data-ask="carla_iroha_haze" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 霧中的髮夾彎(CARLA)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener"><img src="../thumbs/driving_evolution.jpg" alt="自動運転の部品を、場面ごとに一つずつ足してきた —— Fullseye の 9 章(2-D から CARLA まで)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>自動運転の部品を、場面ごとに一つずつ足してきた —— Fullseye の 9 章(2-D から CARLA まで) <em>(ja)</em><br><small>3:51 · 在 YouTube 觀看</small></span></a><button type="button" class="vq" data-ask="driving_evolution" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 加上部件之前與之後(駕駛的 9 章)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/jf1ToHYNGC0" target="_blank" rel="noopener"><img src="../thumbs/carla_ginza_perception.jpg" alt="銀座・中央通りの車載カメラから Fullseye が信号・車・距離を読む — 青→黄→赤の順を守り、遠い灯は確かめてから(運転は CARLA、正解は採点だけ)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>銀座・中央通りの車載カメラから Fullseye が信号・車・距離を読む — 青→黄→赤の順を守り、遠い灯は確かめてから(運転は CARLA、正解は採点だけ) <em>(ja)</em><br><small>1:35 · 在 YouTube 觀看</small></span></a><button type="button" class="vq" data-ask="carla_ginza_perception" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 從銀座的車載相機讀取號誌、車輛與距離(CARLA)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/6XtEJW_w6Xk" target="_blank" rel="noopener"><img src="../thumbs/inspection_poc_reel.jpg" alt="Fullseye ops and PoCs measure nine inspections, from polarisation to electron microscopy, vs truth" loading="lazy" width="320" height="320"><b>&#9654;</b><span>Fullseye ops and PoCs measure nine inspections, from polarisation to electron microscopy, vs truth<br><small>7:19 · 在 YouTube 觀看</small></span></a><button type="button" class="vq" data-ask="inspection_poc_reel" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 9 種檢測裝置 PoC 實演">?</button></div>
</div>

<p><a href="https://www.youtube.com/@puruyan" target="_blank" rel="noopener">查看頻道</a></p>

<a id="viewers"></a>
## 親手試試

可以親手操作論文中的圖(手機上也能用)。用分頁切換方法,3-D 視圖可拖曳旋轉。

<div class="vc vv"><a class="vvi" href="../viewers/poc_cad_scan_deviation.html?lang=tw"><img src="../thumbs/poc_cad_scan_deviation.jpg" alt="CAD 與實測點雲的偏差檢查" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_cad_scan_deviation.html?lang=tw">CAD 與實測點雲的偏差檢查</a></div><p>對位會吸收缺陷:真值為 1.2 µm 的零件上出現了 121 µm 並不存在的凹坑。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_cad_scan_deviation" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: CAD 與實測點雲的偏差檢查">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_photoelasticity.html?lang=tw"><img src="../thumbs/poc_photoelasticity.jpg" alt="光彈應力" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_photoelasticity.html?lang=tw">光彈應力</a></div><p>轉動檢偏器會移動光彈性條紋，圓盤內的平均亮度隨之變化（0–135° 範圍）<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_photoelasticity" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 光彈應力">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_polarization_specular.html?lang=tw"><img src="../thumbs/poc_polarization_specular.jpg" alt="偏光去鏡面反射" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_polarization_specular.html?lang=tw">偏光去鏡面反射</a></div><p>偏光可去除鏡面反光;殘留部分隨入射角變化,在布魯斯特角附近最小(掃描使用合成條紋場景)<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_polarization_specular" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 偏光去鏡面反射">?</button></span></p></div></div>

## 重點展示

<div class="vc"><a href="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><img src="../../articles/assets/poc/poc_industrial_oct/story.en.gif" alt="不切割量測塗層厚度(工業 OCT)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 實測資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png">不切割量測塗層厚度(工業 OCT)</a></div><p>無需切割即可從深度方向觀察油漆與薄膜層。根據公開的汽車油漆原始光譜量得的透明塗層厚度，與同一板件的顯微鏡讀值相差不超過 3.6 µm。與論文的 OCT 結果吻合只是在重現同一資料，薄到無法分離的層不輸出數值。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_industrial_oct" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 不切割量測塗層厚度(工業 OCT)">?</button></span></p><p class="vm">真值: 實測資料 · <a href="more.html#d-poc-industrial-oct">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><img src="../../articles/assets/poc/poc_phase_measuring_deflectometry/story.en.gif" alt="漫射照明照片中看不見的凹痕出現在條紋鏡像中(合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png">漫射照明照片中看不見的凹痕出現在條紋鏡像中(合成)</a></div><p>光澤漆面上很淺的凹痕在漫射光照片中幾乎看不見。在朝向表面的螢幕上投射條紋，讀取其鏡像的彎曲即可得到曲率，並讓預設的深 3 µm 凹痕清楚顯現。這是合成場景，未與斜射光照片比較。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_phase_measuring_deflectometry" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 漫射照明照片中看不見的凹痕出現在條紋鏡像中(合成)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-phase-measuring-deflectometry">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><img src="../../articles/assets/poc/poc_thin_film_reflectometry/story.en.gif" alt="從顯微影像顏色讀取氧化層厚度" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 實測資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png">從顯微影像顏色讀取氧化層厚度</a></div><p>矽上氧化層的厚度可從反射光中的干涉條紋與顏色讀取。逐像素讀取他人發表的真實顯微影像後，中心值為 87.4 nm。該值比從論文推得的參考值低約十分之一，而且相機的色彩靈敏度未知。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_thin_film_reflectometry" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 從顯微影像顏色讀取氧化層厚度">?</button></span></p><p class="vm">真值: 實測資料 · <a href="more.html#d-poc-thin-film-reflectometry">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_registration_basin/07_real_scan_still.png"><img src="../../articles/assets/poc/poc_registration_basin/story.en.gif" alt="真實深度下 ICP 收斂域變窄" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">真值: 實測資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4">真實深度下 ICP 收斂域變窄</a></div><p>在一個實測零件與一個合成支架上，我們測試了配準能從多遠的初始位置回到同一終點。在不同隨機種子與交叉規則下，成功率減半的角度比使用全周點時最多提前 31.5 度。終點本身偏離真值，因此量測的是復原範圍而非姿態精度。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_registration_basin" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 真實深度下 ICP 收斂域變窄">?</button></span></p><p class="vm">真值: 實測資料 · <a href="more.html#d-poc-registration-basin">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_hyperspectral_foreign_matter/01_real_polymer_flakes.png"><img src="../../articles/assets/poc/poc_hyperspectral_foreign_matter/story.en.gif" alt="用近紅外光譜成像尋找豬五花肉上的異物" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 實測資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png">用近紅外光譜成像尋找豬五花肉上的異物</a></div><p>公開的真實影像被當作近紅外光譜資料，用來分類豬五花肉上的碎屑。在不同拍攝影像上逐像素評分時，以 1.1 % 的誤報率檢出了大部分碎屑。減少波段會增加誤報，而彩色相機無法辨識同色異物這一點僅由合成資料展示。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_hyperspectral_foreign_matter" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 用近紅外光譜成像尋找豬五花肉上的異物">?</button></span></p><p class="vm">真值: 實測資料 · <a href="more.html#d-poc-hyperspectral-foreign-matter">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_cad_scan_deviation/01_scene.png"><img src="../../articles/assets/poc/poc_cad_scan_deviation/story.en.gif" alt="對齊方式決定零件何處看似超差：CAD 與掃描(合成)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif">對齊方式決定零件何處看似超差：CAD 與掃描(合成)</a></div><p>將掃描與設計對齊會吸收一部分偏差，並移動看似超差的位置。在具有已知翹曲的零件上，真偏差很小的中心出現了深 121 µm 的讀值。這是合成結果，而且用取樣點表示設計時，即使無缺陷對照件的邊緣也會顯示超差。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_cad_scan_deviation" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 對齊方式決定零件何處看似超差：CAD 與掃描(合成)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-cad-scan-deviation">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><img src="../../articles/assets/poc/poc_fourier_ptychography/story.en.gif" alt="4 倍物鏡達到單色平行光照明下 20 倍物鏡的解析度(傅立葉疊層成像,合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png">4 倍物鏡達到單色平行光照明下 20 倍物鏡的解析度(傅立葉疊層成像,合成)</a></div><p>低倍物鏡視野寬，但會漏掉精細細節。在合成圖卡上，將多角度照明的影像在頻率空間拼接後，達到了單色平行光下 20x 物鏡的解析能力。在一般光照下，該物鏡仍能解析更細的細節，而照明重疊不足時不傳回答案。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_fourier_ptychography" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 4 倍物鏡達到單色平行光照明下 20 倍物鏡的解析度(傅立葉疊層成像,合成)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-fourier-ptychography">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_itof_multifreq/01_warehouse_unwrap.png"><img src="../../articles/assets/poc/poc_itof_multifreq/story.en.gif" alt="間接 ToF 深度在何處失效(合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png">間接 ToF 深度在何處失效(合成)</a></div><p>間接 ToF 相機根據調變光的相位延遲量測距離。在合成訊號上，組合三個頻率可讓距離在 18.7 m 以內保持無歧義。多路徑與物體邊緣會使距離在毫無警告下跳變。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_itof_multifreq" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 間接 ToF 深度在何處失效(合成)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-itof-multifreq">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><img src="../../articles/assets/poc/poc_telecentric_metrology/story.en.gif" alt="在公開遠心影像上量得的放大率與論文值在其自身離散範圍內一致" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 實測資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png">在公開遠心影像上量得的放大率與論文值在其自身離散範圍內一致</a></div><p>在一幅影像中，透過一般鏡頭觀察有階差的零件時，越近的部分看起來越大。從公開的遠心鏡頭真實影像量得的放大率與論文一致，但論文本身的數值分散達 ±0.25 %，因此不能把吻合解讀得更精細。傾斜板上的環中心不漂移就是證據。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_telecentric_metrology" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 在公開遠心影像上量得的放大率與論文值在其自身離散範圍內一致">?</button></span></p><p class="vm">真值: 實測資料 · <a href="more.html#d-poc-telecentric-metrology">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><img src="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/story.en.gif" alt="虛擬 SEM：影像隨電壓變化(模型以實測背向散射評分)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 公開發表的數值</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png">虛擬 SEM：影像隨電壓變化(模型以實測背向散射評分)</a></div><p>SEM 影像不是表面的照片，而是電子在固體中散射後逸出的計數。逐一追蹤電子的模型以 7 種元素的實測背向散射資料進行核對。由於沒有線寬已知的真實影像，線寬讀值隨束流能量變化的結果只在模型內成立。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_virtual_sem_kv_cd_bse" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 虛擬 SEM：影像隨電壓變化(模型以實測背向散射評分)">?</button></span></p><p class="vm">真值: 公開發表的數值 · <a href="more.html#d-poc-virtual-sem-kv-cd-bse">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><img src="../../articles/assets/poc/poc_real_tum_rgbd_slam/story.en.gif" alt="在公開 RGB-D 資料上評估逐幀對齊：誤差為等速猜測的 0.45-0.82 倍，取決於各分割選擇的離群值裁剪(一個 32 幀序列)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 實測資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png">在公開 RGB-D 資料上評估逐幀對齊：誤差為等速猜測的 0.45-0.82 倍，取決於各分割選擇的離群值裁剪(一個 32 幀序列)</a></div><p>在一段公開的桌面深度序列上，逐幀對齊與動作捕捉真值進行了核對。誤差低於未對齊，但相對於等速猜測的改善取決於離群值裁剪方式以及採用 8 種分割中的哪一種。小視窗內的平面殘差隨距離增大，但未能確認平方律。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_tum_rgbd_slam" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 在公開 RGB-D 資料上評估逐幀對齊：誤差為等速猜測的 0.45-0.82 倍，取決於各分割選擇的離群值裁剪(一個 32 幀序列)">?</button></span></p><p class="vm">真值: 實測資料 · <a href="more.html#d-poc-real-tum-rgbd-slam">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_good_sample_variation_model/01_band_width_alignment.png"><img src="../../articles/assets/poc/poc_good_sample_variation_model/story.en.gif" alt="以良品變異找缺陷:實拍影像上守不住宣稱的誤檢率" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 實測資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png">以良品變異找缺陷:實拍影像上守不住宣稱的誤檢率</a></div><p>一種經典檢測方法從良品學習一般的逐像素變異，並標記超出範圍的部分。這裡依預先宣告的誤報率設定區間，並在 200 幅公開真實影像上評分。對齊比良品數量影響更大，而且宣告的誤報率在真實影像上未能維持。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_good_sample_variation_model" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 以良品變異找缺陷:實拍影像上守不住宣稱的誤檢率">?</button></span></p><p class="vm">真值: 實測資料 · <a href="more.html#d-poc-good-sample-variation-model">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><img src="../../articles/assets/poc/poc_real_walnut_cbct/story.en.gif" alt="實測 CT：忽略垂直偏移會重建出不同切片，只有外部參考才能揭示錯誤" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 實測資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png">實測 CT：忽略垂直偏移會重建出不同切片，只有外部參考才能揭示錯誤</a></div><p>一顆核桃經真實錐束掃描，並用 FDK 與迭代方法重建。使用 300 幅投影並依作者參考評分時，忽略垂直偏移會重建出不同且離參考更遠的切片。這些資料內部自洽，因此重新投影後的殘差不可能改變。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_walnut_cbct" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 實測 CT：忽略垂直偏移會重建出不同切片，只有外部參考才能揭示錯誤">?</button></span></p><p class="vm">真值: 實測資料 · <a href="more.html#d-poc-real-walnut-cbct">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><img src="../../articles/assets/poc/poc_bottle_pattern_inverse/story.en.gif" alt="從背景條紋反推玻璃瓶(模擬)：共用假設下的復原與不可分離量" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png">從背景條紋反推玻璃瓶(模擬)：共用假設下的復原與不可分離量</a></div><p>透明瓶會扭曲其後方的條紋。我們逐像素確定看到的背景位置，反向擬合瓶身幾何與折射率，並用模擬中 5 種填充狀態的真值評分。無法分離的量也會回報，而且沒有在真實瓶子上核對任何結果。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_bottle_pattern_inverse" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 從背景條紋反推玻璃瓶(模擬)：共用假設下的復原與不可分離量">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-bottle-pattern-inverse">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><img src="../../articles/assets/poc/poc_ai_built_inspection_scored/story.en.gif" alt="AI 組裝檢測並在公開真實資料上評分(本地 LLM 在 60 次執行中有 5 次為裂紋建出優於隨機的檢測，對蠟燭污漬則一次也沒有)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 實測資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png">AI 組裝檢測並在公開真實資料上評分(本地 LLM 在 60 次執行中有 5 次為裂紋建出優於隨機的檢測，對蠟燭污漬則一次也沒有)</a></div><p>一個本地 LLM 接收文字任務，僅透過 MCP 建立檢測流程，並在公開真實影像上評分。只有少數裂紋檢測執行優於隨機，且沒有一次達到單一統計量基準(AUROC 0.999)。蠟燭污漬檢測無一成功，雲端 LLM 的執行條件雖不相同，也仍低於現有流程。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_ai_built_inspection_scored" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: AI 組裝檢測並在公開真實資料上評分(本地 LLM 在 60 次執行中有 5 次為裂紋建出優於隨機的檢測，對蠟燭污漬則一次也沒有)">?</button></span></p><p class="vm">真值: 實測資料 · <a href="more.html#d-poc-ai-built-inspection-scored">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><img src="../../articles/assets/poc/poc_3d_sensor_modalities/story.en.gif" alt="在一個零件上模擬五種 3-D 感測方法：各方法因材料而失效之處" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png">在一個零件上模擬五種 3-D 感測方法：各方法因材料而失效之處</a></div><p>在此模擬中，數種深度感測方法的模型量測同一零件的霧面、亮面金屬、半透明與黑色材質版本。形狀誤差以統一的 0.1 mm 標尺計數，並與尺寸表比較。各方法的解析度相差數個數量級，因此應看各自在哪裡失效，而不是看排名。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_3d_sensor_modalities" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 在一個零件上模擬五種 3-D 感測方法：各方法因材料而失效之處">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-3d-sensor-modalities">詳情</a></p></div></div>

## 推薦展示

<div class="vc"><a href="../../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_photoelasticity/01_polariscope.png"><img src="../../articles/assets/poc/poc_photoelasticity/story.en.gif" alt="受壓圓盤中的應力顯示為條紋(光彈性，合成)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4">受壓圓盤中的應力顯示為條紋(光彈性，合成)</a></div><p>透過偏光片觀察時，受力透明塑膠的內部應力顯示為條紋。從偏光影像復原受壓圓盤的應力，即使在條紋級次超過 0.5 且相位纏繞之處也是如此。解纏繞後的多數誤差落在早已知曉的符號翻轉處，而非纏繞處。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_photoelasticity" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 受壓圓盤中的應力顯示為條紋(光彈性，合成)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-photoelasticity">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><img src="../../articles/assets/poc/poc_equipment_selection_map/story.en.gif" alt="設備圖譜：同一缺陷在 60 組光源、相機與鏡頭中的表現(合成測試)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png">設備圖譜：同一缺陷在 60 組光源、相機與鏡頭中的表現(合成測試)</a></div><p>我們用同一缺陷預先測試了外觀檢測設備。透過 60 種照明、相機與鏡頭組合，我們繪製了能檢出的最小缺陷及其重複試驗離散範圍。這是合成測試，不代表真實設備的效能。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_equipment_selection_map" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 設備圖譜：同一缺陷在 60 組光源、相機與鏡頭中的表現(合成測試)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-equipment-selection-map">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><img src="../../articles/assets/poc/poc_real_stereo_multiscanline/story.en.gif" alt="用真實立體像對求視差、曲面與圓的位姿" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 實測資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png">用真實立體像對求視差、曲面與圓的位姿</a></div><p>使用一對真實立體影像，我們計算視差、距離、表面，甚至圓的姿態。結果依 Middlebury 2014 提供的真值視差評分，並與 OpenCV 比較。在雙方均有效的像素上，兩者大致相當，大部分差距來自各自將哪些像素判為無效。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_stereo_multiscanline" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 用真實立體像對求視差、曲面與圓的位姿">?</button></span></p><p class="vm">真值: 實測資料 · <a href="more.html#d-poc-real-stereo-multiscanline">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_polarization_specular/01_raw_polarizer_mosaic.png"><img src="../../articles/assets/poc/poc_polarization_specular/story.en.gif" alt="偏光可消除 90 % 的薄膜反光,此照明下一片固定偏光濾鏡就夠(合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png">偏光可消除 90 % 的薄膜反光,此照明下一片固定偏光濾鏡就夠(合成)</a></div><p>每個像素帶偏光片的相機把亮膜後的標籤分解為漫射與眩光分量。約 90 % 的眩光被去除，但在此光照下，固定偏光濾鏡對印字的讀取更好。只有光源更寬時該相機才能追平；場景為合成，未與真實影像核對。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_polarization_specular" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 偏光可消除 90 % 的薄膜反光,此照明下一片固定偏光濾鏡就夠(合成)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-polarization-specular">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_solar_el_inspection/15_real_cover.png"><img src="../../articles/assets/poc/poc_solar_el_inspection/15_real_cover.png" alt="太陽能電池片的真實 EL 影像:遮光遮罩的暗區跟隨功率損失,整片變暗的缺陷則不跟隨" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 公開的實測資料(真值為 I-V 實測)</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png">太陽能電池片的真實 EL 影像:遮光遮罩的暗區跟隨功率損失,整片變暗的缺陷則不跟隨</a></div><p>在真實電池片的公開 EL 影像上，將暗區面積的排序與 I-V 曲線量得的功率損失排序比較。對合成電池有效的柵線劃分會一併抹去邊緣條帶遮罩，重新調校的版本也沒有明顯優於只用平均亮度(秩相關 0.57)。當整片電池變暗時，任何面積計數都不能跟隨損失。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_solar_el_inspection" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 太陽能電池片的真實 EL 影像:遮光遮罩的暗區跟隨功率損失,整片變暗的缺陷則不跟隨">?</button></span></p><p class="vm">真值: 公開的實測資料(真值為 I-V 實測) · <a href="more.html#d-poc-solar-el-inspection">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_interferometry_step/01_surface_interferograms.png"><img src="../../articles/assets/poc/poc_interferometry_step/01_surface_interferograms.png" alt="以白光干涉測奈米級台階(合成)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4">以白光干涉測奈米級台階(合成)</a></div><p>在合成掃描中，重新量測了白光干涉儀從條紋對比峰值讀取的階差。單次量測的離散標準差至少為 10.5 nm，而重複量測平均值中殘留的偏差淹沒在雜訊裡。掃描步長過粗時，即使沒有雜訊也會殘留誤差。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_interferometry_step" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 以白光干涉測奈米級台階(合成)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-interferometry-step">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_tdi_linescan/01_tdi_stages_defects.png"><img src="../../articles/assets/poc/poc_tdi_linescan/story.en.gif" alt="在暗的產線上疊加 TDI 級數,淺傷浮現(合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png">在暗的產線上疊加 TDI 級數,淺傷浮現(合成)</a></div><p>移動的薄膜或鋼帶用線陣感測器成像。在植入微弱缺陷的合成鋼帶與典型感測器模型上，將暗線上的曝光疊加 64 級後，淹沒在雜訊中的缺陷清楚顯現。若輸送與擷取不同步，疊加影像就會拖影。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_tdi_linescan" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 在暗的產線上疊加 TDI 級數,淺傷浮現(合成)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-tdi-linescan">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png"><img src="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png" alt="照明光錐的張角決定凹痕與刮傷是否可見(合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png">照明光錐的張角決定凹痕與刮傷是否可見(合成)</a></div><p>對於近似鏡面的金屬，每個光錐的寬度與軸向可讓淺凹痕和髮絲刮痕顯現或消失。在均勻光錐的合成設定中，4° 的光錐半角隱藏了髮絲紋，只留下刮痕呈暗色。這是設備圖譜背後的物理機制，尚未與真實照片核對。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_illumination_cone_vs_na" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 照明光錐的張角決定凹痕與刮傷是否可見(合成)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-illumination-cone-vs-na">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4"><img src="../thumbs/poc_real_defect_floor.jpg" alt="雜訊匹配後，真實背景上的微弱缺陷檢測極限仍比合成背景差 2.03-3.47 倍" loading="lazy" width="260" height="260"><b>&#9654;</b><i class="vtb">真值: 實拍背景</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4">雜訊匹配後，真實背景上的微弱缺陷檢測極限仍比合成背景差 2.03-3.47 倍</a></div><p>檢測團隊常用平坦背景加雜訊的合成影像估計能捕捉到多弱的缺陷。即使雜訊匹配，每種真實背景也都使檢測極限升至合成背景的至少 2.03 倍。決定極限的不是雜訊，而是灰縫等背景結構。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_defect_floor" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 雜訊匹配後，真實背景上的微弱缺陷檢測極限仍比合成背景差 2.03-3.47 倍">?</button></span></p><p class="vm">真值: 實拍背景 · <a href="more.html#d-poc-real-defect-floor">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_mixed_case_depalletizing/01_overview_same_pattern.png"><img src="../../articles/assets/poc/poc_mixed_case_depalletizing/story.en.gif" alt="混裝紙箱：深度階差、V 形槽或色彩槽(模擬)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4">混裝紙箱：深度階差、V 形槽或色彩槽(模擬)</a></div><p>在模擬場景中，外觀相似的紙箱透過頂部深度與彩色影像區分，然後卸下。深度階差一個也分不開，而深度凹陷或深色線條勝出，會隨 28 種折蓋接縫結構而變化。印刷相同時，深槽有利於色彩；只有寬大、無膠帶的切口位於淺槽上時，深度才占優。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_mixed_case_depalletizing" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 混裝紙箱：深度階差、V 形槽或色彩槽(模擬)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-mixed-case-depalletizing">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_tem_ctf_thon_rings/02_thon_rings_four_defoci.png"><img src="../../articles/assets/poc/poc_tem_ctf_thon_rings/story.en.gif" alt="從真實電顯影像推定離焦,與作者值相差 0.21 % 以內" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 實測資料(參考值為作者使用 CTFFIND3 得出的估計值)</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png">從真實電顯影像推定離焦,與作者值相差 0.21 % 以內</a></div><p>在穿透式電子顯微鏡中，離焦會使精細細節的明暗符號反轉。從公開真實顯微影像估計的離焦值與作者自用軟體的結果相差不超過 0.21 %。材料與半導體 TEM 也從相同的同心環讀取焦點，但測試僅使用了公開的生物資料。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_tem_ctf_thon_rings" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 從真實電顯影像推定離焦,與作者值相差 0.21 % 以內">?</button></span></p><p class="vm">真值: 實測資料(參考值為作者使用 CTFFIND3 得出的估計值) · <a href="more.html#d-poc-tem-ctf-thon-rings">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><img src="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/story.en.gif" alt="用超音波回波相位尋找接合面空洞(模擬)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png">用超音波回波相位尋找接合面空洞(模擬)</a></div><p>此模擬使用掃描聲學顯微鏡尋找堆疊晶片接合面中的微小空洞。尺寸為 16 um 或更大的空洞在回波相位影像中以反相亮點出現。在亮度影像中，許多小空洞混在良好像素之中。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_sam_hybrid_bonding_voids" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 用超音波回波相位尋找接合面空洞(模擬)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-sam-hybrid-bonding-voids">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_lidar_terrain_change/01_geometry.png"><img src="../../articles/assets/poc/poc_lidar_terrain_change/story.en.gif" alt="兩期航空 LiDAR:不減去系統差,整片都像被挖掉" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 實測資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png">兩期航空 LiDAR:不減去系統差,整片都像被挖掉</a></div><p>將同一公園相隔兩年的公開航空 LiDAR 相減，會使整個區域看起來下沉，彷彿全被挖走。依平地上的 0.183 m 偏移對齊後，只剩建築物周圍的變化。在變化覆蓋場景大部分區域的合成斜坡上，對齊會吸收變化本身並使體積崩落。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_lidar_terrain_change" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 兩期航空 LiDAR:不減去系統差,整片都像被挖掉">?</button></span></p><p class="vm">真值: 實測資料 · <a href="more.html#d-poc-lidar-terrain-change">詳情</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_moire_alignment/02_one_nm_steps.png"><img src="../../articles/assets/poc/poc_moire_alignment/story.en.gif" alt="疊加兩片看不見的光柵,以疊紋讀出 nm 級偏移(合成)" loading="lazy" width="260" height="260"></picture><i class="vtb">真值: 自製合成資料</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png">疊加兩片看不見的光柵,以疊紋讀出 nm 級偏移(合成)</a></div><p>微影必須以奈米精度疊合光罩與晶圓。把細到相機無法分辨的光柵疊合會產生條紋，在只有白雜訊的合成測試中，以 0.08 nm 的誤差讀出了奈米級步進。真實對齊精度要粗得多，由標記不對稱與間隙等系統誤差決定，而測試未包含這些因素。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_moire_alignment" title="向 AI 詢問這個展示" aria-label="向 AI 詢問這個展示: 疊加兩片看不見的光柵,以疊紋讀出 nm 級偏移(合成)">?</button></span></p><p class="vm">真值: 自製合成資料 · <a href="more.html#d-poc-moire-alignment">詳情</a></p></div></div>

## 系列文章 (Qiita 上的英文文章)

<div class="vser">
<a href="https://qiita.com/furuse-kazufumi/items/8a8f23e53b19ee8cdc10"><img src="../thumbs/series_museum.gif" alt="紙上的量測館" loading="lazy" width="480" height="270"><strong>紙上的量測館</strong><span>自行植入真值的 PoC 展館</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/a82bf9f341cc4f04ca75"><img src="../thumbs/series_table_tennis.gif" alt="桌球" loading="lazy" width="480" height="270"><strong>桌球</strong><span>從影片量測彈跳與摩擦</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/05de90f4d316cd7c681c"><img src="../thumbs/series_driving.gif" alt="自動駕駛" loading="lazy" width="480" height="270"><strong>自動駕駛</strong><span>以定理與第二實作評分</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/638f0b0aa7865e17c67c"><img src="../thumbs/series_connectome.gif" alt="連接體(腦接線圖)" loading="lazy" width="480" height="270"><strong>連接體(腦接線圖)</strong><span>把蒼蠅視覺模型裝到身體上量測</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/569720dbae0c6471c96e"><img src="../thumbs/series_humanoid.gif" alt="人形機器人運動會" loading="lazy" width="480" height="270"><strong>人形機器人運動會</strong><span>由影像處理擔任裁判的家庭運動會</span></a>
</div>

也請看[附加頁:其他 PoC](more.md)。

<details markdown="1">
<summary><b>試試看</b> (Python 3.11)</summary>

```
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
pip install -e ".[opencv]"
python examples/poc_focus_stacking.py
```

景深合成 PoC 約 20 秒跑完,印出相對真值的數字與 `PASS`。圖寫入 `out/figures/poc_focus_stacking/`。

</details>

<details markdown="1">
<summary><b>連結</b></summary>

- [GitHub(原始碼)](https://github.com/furuse-kazufumi/fullseye)
- [圖庫(全部圖)](../../GALLERY.en.md)
- [尋找運算子 / 從 AI(RAG)使用](../../AI_RAG_GUIDE.tw.md) · [從 MCP 使用](../../MCP.md) _(ja)_
- [文件索引](../../README.tw.md)

</details>

<details markdown="1">
<summary><b>論文資訊</b></summary>

- **題目**: Fullseye：型付き演算子と物理シミュレーションに基づく画像検査・三次元計測基盤 _(ja)_ (基於型別化運算子與物理模擬的影像檢測與三維量測平台)
- **作者**: 古瀬 和文(個人研究者)
- **發表**: ViEW2026 視覺技術實際應用研討會
- **論文 PDF**: [日本語](../paper/101.pdf) · [English](../paper/101_en.pdf) · [简体中文](../paper/101_zh.pdf)
- [海報(9 張拼成一頁的 PDF)](../poster/fullseye_view2026_poster_ja.pdf) · [圖片](../poster/fullseye_view2026_poster_ja.png) _(ja)_

**摘要(由日文翻譯)**: 本文提出開放原始碼平台 Fullseye:把影像檢測與三維量測的處理組裝成宣告了輸入輸出資料型別的運算子鏈,以物理與成像模擬產生的真值進行定量評估,並記錄處理流程、評估與失敗條件以便重複使用。它由約 3,000 個型別化運算子、在執行前拒絕型別不一致的檢查、多語言運算子檢索(RAG)以及 200 多個帶真值的驗證程式組成。本文報告代表例的定量評估,以及合成、實測、實機三個驗證階段的區分。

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

<details class="vask" id="vask" data-prompt="請告訴我如何用影像處理函式庫 Fullseye(https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye)解決下面的問題。&#10;問題:{q}&#10;&#10;請閱讀依用途整理的索引 https://furuse.work/CAPABILITIES.en.html 與運算子索引 https://furuse.work/ops/INDEX.tw.html 。請只依據其中的內容回答:(1) 使用的運算子組合與順序,(2) 限制與注意事項,(3) 參考頁面的 URL。文件中沒有的內容請回答「文件中沒有」,不要自行編造運算子名稱。請用繁體中文回答。如果無法開啟這些頁面,且下面也沒有附上索引的副本,請不要猜測,直接回答「無法讀取頁面」。" data-empty="請先寫下想諮詢的內容。" data-copied="已複製諮詢內容。若開啟的 AI 中沒有顯示問題,或 AI 回答無法讀取頁面,請貼上。" data-failed="無法複製。請選取下方文字手動複製。" data-poc-prompt="我想了解影像處理函式庫 Fullseye(https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye)的展示「{label}」。&#10;問題:{q}&#10;&#10;下面是專案方對該展示的說明(摘自展示台帳)(英文,全文:{url})。&#10;---&#10;{note}&#10;---&#10;請只依據這段說明及其中連結頁面的內容回答。說明中沒有的內容請回答「說明中沒有」,不要自行編造數字或運算子名稱。請用非專業人士也能看懂的話,用繁體中文回答。" data-poc-q="這個展示做了什麼,能看出什麼?也請說明它的限制。" data-poc-ph="例:這種方法的限制是什麼?能用於其他材料嗎?" data-poc-none="(說明全文見上面的 URL)" data-index="下面是依用途整理的索引的副本(英文,每行一項:依序使用的運算子/範例腳本)。如果無法開啟上面的 URL,請只依據這份副本回答。" data-poc-cut="(說明在此截斷,其餘內容見上面 URL 的全文)" data-wait="正在讀取說明,請稍候再點一次。" data-nonote="未能讀取說明。諮詢內容中只包含說明的 URL。" data-unknown="找不到該展示的說明。您可以直接就自己的課題諮詢。">
<summary title="向 AI 諮詢" aria-label="向 AI 諮詢"><svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true" focusable="false"><circle cx="24" cy="24" r="24" fill="#0D2039"/><circle cx="24" cy="24" r="20" fill="none" stroke="#14B8A6" stroke-width="5"/><circle cx="24" cy="24" r="14.2" fill="none" stroke="#F5A524" stroke-width="3.2"/><circle cx="24" cy="24" r="10.6" fill="#FFF3D6"/><text x="24" y="30.4" text-anchor="middle" font-family="Segoe UI,Helvetica Neue,Arial,sans-serif" font-size="18" font-weight="700" fill="#0D2039">?</text></svg></summary>
<div class="vask-p">
<p><b>向 AI 諮詢</b></p>
<p id="vask-lead">寫下您想做的檢測或量測,您自己的 AI 助理(如 Perplexity、ChatGPT)會閱讀 Fullseye 文件,並給出運算子的組合。</p>
<p id="vask-poc" class="vask-c" hidden><button type="button" id="vask-poc-x" title="取消對展示的指定" aria-label="取消對展示的指定">&#215;</button><b id="vask-poc-name"></b><br><span id="vask-poc-lead">可以就這個展示向您自己的 AI 助理提問。留空則詢問概要。</span></p>
<textarea id="vask-q" rows="3" maxlength="300" placeholder="例:想在有光澤的金屬零件上找出細小刮痕" aria-label="想諮詢的課題"></textarea>
<p class="vask-k" id="vask-ai-label">選擇要諮詢的 AI</p>
<div class="vask-s" role="radiogroup" aria-labelledby="vask-ai-label"><label><input type="radio" name="vask-ai" value="pplx" checked> Perplexity</label><label><input type="radio" name="vask-ai" value="gpt"> ChatGPT</label><label><input type="radio" name="vask-ai" value="claude"> Claude</label></div>
<div class="vask-b"><a id="vask-go" href="https://www.perplexity.ai/" target="_blank" rel="noopener">諮詢</a><button type="button" id="vask-copy">複製諮詢內容</button></div>
<p id="vask-msg" class="vask-m" role="status" aria-live="polite"></p>
<textarea id="vask-out" rows="4" readonly hidden aria-label="複製諮詢內容"></textarea>
<p class="vask-n">您輸入的內容會在點選時傳送給所選的 AI 服務(不會傳送到本站)。回答請對照文件確認。</p>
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
  var NOTES = "../ask/", NOTE_URL = "https://furuse.work/view2026/ask/", NOTE_LANG = "en";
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
