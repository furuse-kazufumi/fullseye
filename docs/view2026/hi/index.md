---
title: "ViEW2026 प्रस्तुति — Fullseye"
description: "यह पृष्ठViEW2026 में प्रस्तुतFullseye के image inspection, 3-D measurement और physics simulation उदाहरण दिखाता है।"
lang: hi
image: /view2026/thumbs/fullseye_intro.jpg
---

<div class="vlang" markdown="1">

[日本語](../index.md) · [English](../en/index.md) · [简体中文](../zh/index.md) · [繁體中文](../tw/index.md) · [한국어](../ko/index.md) · [Deutsch](../de/index.md) · **हिन्दी** · [Français](../fr/index.md)

</div>

# Fullseye — ViEW2026

**प्रस्तुति: गुरुवार 3 दिसंबर 2026, 14:40–15:50 JST, Interactive Session 2, IS2-19** (Pacifico Yokohama, Annex Hall) · [पोस्टर (9 शीट एक पन्ने पर, PDF)](../poster/fullseye_view2026_poster_ja.pdf) · [चित्र](../poster/fullseye_view2026_poster_ja.png) _(ja)_

<div class="vintro"><img src="../thumbs/fullseye_intro.jpg" alt="एक 3-D दृश्य से चित्र, depth, normals, shadow और edges निकालकर उन्हें आगे प्रोसेस करने का चित्र" width="640" height="468"><div class="vt"><p>Fullseye image inspection, 3-D measurement और physics simulation का foundation है। यह typed classic image-processing operators और physics simulation (optical design जैसी sensing सहित) को MCP और RAG के ज़रिए AI को देता है, हर task के लिए combination सोचने देता है, और type consistency तथा physics और imaging simulation से बने ground truth के evaluation से जाँचते हुए task को interactive तरीके से हल करता है। Open source (Apache-2.0)।</p><p>C/C++ से भी कॉल कर सकते हैं (प्रीव्यू): 805 op को C फ़ंक्शन के रूप में कॉल करने वाला डेवलपमेंट SDK (pybind11 से Python एम्बेड करता है; Fullseye इंस्टॉल किए हुए Python परिवेश को निर्दिष्ट करके इस्तेमाल करें)। हर push और pull request पर CI इसे Linux पर GCC से और Windows पर MSVC व MinGW gcc से बिल्ड करके चलाता है और आउटपुट को Python से मिलाता है। विवरण → <a href="https://github.com/furuse-kazufumi/fullseye/blob/master/docs/C_API.md"><code>C_API.md</code></a></p></div></div>

tile पर tap करने से video या figure खुलता है (▶ = चलता हुआ)।

इस पृष्ठ पर केवल 30 प्रदर्शन हैं। बाकी 287 [अतिरिक्त पृष्ठ](more.md) पर हैं।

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
## वीडियो देखें

<div class="vg vyt">
<div class="vcell"><a class="vyt-link" href="https://youtu.be/FBtlYrHev74" target="_blank" rel="noopener"><img src="../thumbs/go2_trail_footholds.jpg" alt="Unitree Go2、深度で足場を選んで 5 段の山道に挑む" loading="lazy" width="320" height="320"><b>&#9654;</b><span>Unitree Go2、深度で足場を選んで 5 段の山道に挑む <em>(ja)</em><br><small>4:59 · YouTube पर देखें</small></span></a><button type="button" class="vq" data-ask="go2_trail_footholds" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: Go2 depth से footholds चुनकर 5-stage पहाड़ी रास्ते पर चलता है">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/oP1TBK9NwQM" target="_blank" rel="noopener"><img src="../thumbs/g1_iroha_climb.jpg" alt="【シミュレーション】人型ロボット Unitree G1 が地形データの山道を歩いて登る(試作・MuJoCo・Fullseye)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>【シミュレーション】人型ロボット Unitree G1 が地形データの山道を歩いて登る(試作・MuJoCo・Fullseye) <em>(ja)</em><br><small>11:06 · YouTube पर देखें</small></span></a><button type="button" class="vq" data-ask="g1_iroha_climb" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: G1 घुमावदार पहाड़ी सड़क चढ़ता है">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/XN1mGAftSlY" target="_blank" rel="noopener"><img src="../thumbs/carla_iroha_haze.jpg" alt="いろは坂 第 2 便――森と霞の山道を、Fullseye のカメラと LiDAR だけで登って下る" loading="lazy" width="320" height="320"><b>&#9654;</b><span>いろは坂 第 2 便――森と霞の山道を、Fullseye のカメラと LiDAR だけで登って下る <em>(ja)</em><br><small>9:40 · YouTube पर देखें</small></span></a><button type="button" class="vq" data-ask="carla_iroha_haze" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: धुंध में hairpin मोड़ (CARLA)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener"><img src="../thumbs/driving_evolution.jpg" alt="自動運転の部品を、場面ごとに一つずつ足してきた —— Fullseye の 9 章(2-D から CARLA まで)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>自動運転の部品を、場面ごとに一つずつ足してきた —— Fullseye の 9 章(2-D から CARLA まで) <em>(ja)</em><br><small>3:51 · YouTube पर देखें</small></span></a><button type="button" class="vq" data-ask="driving_evolution" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: हर driving part से पहले और बाद (9 chapters)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/jf1ToHYNGC0" target="_blank" rel="noopener"><img src="../thumbs/carla_ginza_perception.jpg" alt="銀座・中央通りの車載カメラから Fullseye が信号・車・距離を読む — 青→黄→赤の順を守り、遠い灯は確かめてから(運転は CARLA、正解は採点だけ)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>銀座・中央通りの車載カメラから Fullseye が信号・車・距離を読む — 青→黄→赤の順を守り、遠い灯は確かめてから(運転は CARLA、正解は採点だけ) <em>(ja)</em><br><small>1:35 · YouTube पर देखें</small></span></a><button type="button" class="vq" data-ask="carla_ginza_perception" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: Ginza की car camera से signal, गाड़ियाँ और दूरी पढ़ना (CARLA)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/6XtEJW_w6Xk" target="_blank" rel="noopener"><img src="../thumbs/inspection_poc_reel.jpg" alt="Fullseye ops and PoCs measure nine inspections, from polarisation to electron microscopy, vs truth" loading="lazy" width="320" height="320"><b>&#9654;</b><span>Fullseye ops and PoCs measure nine inspections, from polarisation to electron microscopy, vs truth<br><small>7:19 · YouTube पर देखें</small></span></a><button type="button" class="vq" data-ask="inspection_poc_reel" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: 9 inspection-device PoCs">?</button></div>
</div>

<p><a href="https://www.youtube.com/@puruyan" target="_blank" rel="noopener">चैनल देखें</a></p>

<a id="viewers"></a>
## खुद आज़माएँ

शोध-पत्र के चित्रों को खुद चलाकर देखें (फ़ोन पर भी चलता है)। tab से विधि बदलें और 3-D दृश्य को drag करके घुमाएँ।

<div class="vc vv"><a class="vvi" href="../viewers/poc_cad_scan_deviation.html?lang=hi"><img src="../thumbs/poc_cad_scan_deviation.jpg" alt="CAD बनाम स्कैन पॉइंट क्लाउड" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_cad_scan_deviation.html?lang=hi">CAD बनाम स्कैन पॉइंट क्लाउड</a></div><p>संरेखण दोष को सोख लेता है: जिस पुर्ज़े का सही मान 1.2 µm है, उसमें 121 µm का ऐसा गड्ढा दिखता है जो है ही नहीं।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_cad_scan_deviation" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: CAD बनाम स्कैन पॉइंट क्लाउड">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_photoelasticity.html?lang=hi"><img src="../thumbs/poc_photoelasticity.jpg" alt="Photoelasticity" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_photoelasticity.html?lang=hi">Photoelasticity</a></div><p>analyser घुमाने पर photoelastic fringes चलते हैं और disc के भीतर औसत तीव्रता बदलती है (0–135° की सीमा में)<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_photoelasticity" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: Photoelasticity">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_polarization_specular.html?lang=hi"><img src="../thumbs/poc_polarization_specular.jpg" alt="Polarization" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_polarization_specular.html?lang=hi">Polarization</a></div><p>Polarization specular चमक हटा देता है; बचा हिस्सा आपतन कोण के साथ बदलता है और Brewster angle के पास सबसे कम होता है (sweep एक synthetic fringe scene पर)<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_polarization_specular" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: Polarization">?</button></span></p></div></div>

## मुख्य प्रदर्शन

<div class="vc"><a href="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><img src="../../articles/assets/poc/poc_industrial_oct/story.en.gif" alt="बिना काटे paint layer की मोटाई (industrial OCT)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: वास्तविक डेटा</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png">बिना काटे paint layer की मोटाई (industrial OCT)</a></div><p>paint और film की परतों को बिना काटे गहराई में देखा जाता है। कार paint के सार्वजनिक raw spectra से मापी गई clear coat की मोटाई उसी panel की microscope reading से 3.6 µm के भीतर मेल खाती है। paper के OCT से मेल केवल उसी data को दोहराता है, और अलग न की जा सकने वाली पतली परतों के लिए कोई मान नहीं दिया जाता।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_industrial_oct" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: बिना काटे paint layer की मोटाई (industrial OCT)">?</button></span></p><p class="vm">Ground truth: वास्तविक डेटा · <a href="more.html#d-poc-industrial-oct">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><img src="../../articles/assets/poc/poc_phase_measuring_deflectometry/story.en.gif" alt="diffuse रोशनी वाली तस्वीर में अदृश्य dent fringe के mirror image में दिखता है (सिंथेटिक)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png">diffuse रोशनी वाली तस्वीर में अदृश्य dent fringe के mirror image में दिखता है (सिंथेटिक)</a></div><p>चमकीले paint में बहुत उथला dent diffuse रोशनी की तस्वीर में लगभग नहीं दिखता। सतह की ओर रखी screen पर fringes डालकर उनके mirror image का मुड़ना पढ़ने से curvature मिलता है और 3 µm गहरा रखा गया dent साफ दिखता है। यह synthetic scene है और तिरछी रोशनी वाली तस्वीरों से तुलना नहीं की गई।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_phase_measuring_deflectometry" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: diffuse रोशनी वाली तस्वीर में अदृश्य dent fringe के mirror image में दिखता है (सिंथेटिक)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-phase-measuring-deflectometry">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><img src="../../articles/assets/poc/poc_thin_film_reflectometry/story.en.gif" alt="micrograph के रंगों से oxide की मोटाई पढ़ना" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: वास्तविक डेटा</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png">micrograph के रंगों से oxide की मोटाई पढ़ना</a></div><p>silicon पर oxide की मोटाई reflected light के interference fringes और रंगों से पढ़ी जा सकती है। दूसरों की प्रकाशित वास्तविक micrograph को हर pixel पर पढ़ने से केंद्रीय मान 87.4 nm मिला। यह paper से निकले reference से लगभग दसवाँ हिस्सा कम है और camera की colour sensitivity अज्ञात है।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_thin_film_reflectometry" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: micrograph के रंगों से oxide की मोटाई पढ़ना">?</button></span></p><p class="vm">Ground truth: वास्तविक डेटा · <a href="more.html#d-poc-thin-film-reflectometry">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_registration_basin/07_real_scan_still.png"><img src="../../articles/assets/poc/poc_registration_basin/story.en.gif" alt="असली depth पर ICP का convergence basin छोटा हो जाता है" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Ground truth: वास्तविक डेटा</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4">असली depth पर ICP का convergence basin छोटा हो जाता है</a></div><p>एक मापे गए part और synthetic bracket पर जाँचा गया कि registration कितनी दूर से शुरू होकर उसी endpoint पर लौट सकता है। अलग seeds और crossing rules में सफलता all-around points की तुलना में अधिकतम 31.5 degree पहले आधी हुई। endpoint ground truth से हटकर है, इसलिए यह pose accuracy नहीं बल्कि recovery range मापता है।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_registration_basin" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: असली depth पर ICP का convergence basin छोटा हो जाता है">?</button></span></p><p class="vm">Ground truth: वास्तविक डेटा · <a href="more.html#d-poc-registration-basin">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_hyperspectral_foreign_matter/01_real_polymer_flakes.png"><img src="../../articles/assets/poc/poc_hyperspectral_foreign_matter/story.en.gif" alt="near-infrared spectral imaging से pork belly पर बाहरी वस्तुएँ खोजना" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: वास्तविक डेटा</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png">near-infrared spectral imaging से pork belly पर बाहरी वस्तुएँ खोजना</a></div><p>सार्वजनिक वास्तविक images को near-infrared spectral data मानकर pork belly पर पड़े मलबे को classify किया गया। अलग captures पर हर pixel का score करने पर अधिकांश मलबा 1.1 % false alarms के साथ मिला। कम bands पर false alarms बढ़े, और समान रंग के पदार्थ पर colour camera की विफलता केवल synthetic data में दिखाई गई।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_hyperspectral_foreign_matter" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: near-infrared spectral imaging से pork belly पर बाहरी वस्तुएँ खोजना">?</button></span></p><p class="vm">Ground truth: वास्तविक डेटा · <a href="more.html#d-poc-hyperspectral-foreign-matter">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_cad_scan_deviation/01_scene.png"><img src="../../articles/assets/poc/poc_cad_scan_deviation/story.en.gif" alt="alignment तय करता है कि part कहाँ tolerance से बाहर दिखे: CAD बनाम scan (सिंथेटिक)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif">alignment तय करता है कि part कहाँ tolerance से बाहर दिखे: CAD बनाम scan (सिंथेटिक)</a></div><p>scan को design से align करने पर deviation का कुछ भाग समा जाता है और tolerance से बाहर दिखने वाली जगह बदलती है। ज्ञात warp वाले part में उस centre पर 121 µm गहरी reading आती है जहाँ असली deviation बहुत छोटा है। यह synthetic परिणाम है, और point-sampled design बिना defect वाले control में भी edges को tolerance से बाहर दिखाता है।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_cad_scan_deviation" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: alignment तय करता है कि part कहाँ tolerance से बाहर दिखे: CAD बनाम scan (सिंथेटिक)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-cad-scan-deviation">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><img src="../../articles/assets/poc/poc_fourier_ptychography/story.en.gif" alt="4x objective से coherent रोशनी वाले 20x जितना resolution (Fourier ptychography, सिंथेटिक)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png">4x objective से coherent रोशनी वाले 20x जितना resolution (Fourier ptychography, सिंथेटिक)</a></div><p>कम power वाला objective बड़ा field देखता है लेकिन बारीक detail छोड़ देता है। synthetic chart पर कई angles से रोशन images को frequency space में जोड़ने पर single-colour parallel light वाले 20x objective के बराबर detail मिली। सामान्य रोशनी में वह objective अब भी अधिक बारीक resolve करता है और illumination overlap बहुत कम हो तो कोई उत्तर नहीं मिलता।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_fourier_ptychography" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: 4x objective से coherent रोशनी वाले 20x जितना resolution (Fourier ptychography, सिंथेटिक)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-fourier-ptychography">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_itof_multifreq/01_warehouse_unwrap.png"><img src="../../articles/assets/poc/poc_itof_multifreq/story.en.gif" alt="indirect ToF depth कहाँ विफल होती है (सिंथेटिक)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png">indirect ToF depth कहाँ विफल होती है (सिंथेटिक)</a></div><p>indirect ToF camera modulated light के phase delay से दूरी मापता है। synthetic signals में तीन frequencies को मिलाने पर दूरी 18.7 m तक स्पष्ट रहती है। multipath और object edges दूरी को बिना चेतावनी के उछाल देते हैं।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_itof_multifreq" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: indirect ToF depth कहाँ विफल होती है (सिंथेटिक)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-itof-multifreq">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><img src="../../articles/assets/poc/poc_telecentric_metrology/story.en.gif" alt="सार्वजनिक telecentric images पर मापा magnification paper की अपनी spread के भीतर मेल खाता है" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: वास्तविक डेटा</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png">सार्वजनिक telecentric images पर मापा magnification paper की अपनी spread के भीतर मेल खाता है</a></div><p>एक image में सामान्य lens से stepped part का नज़दीकी हिस्सा बड़ा दिखता है। telecentric lens की सार्वजनिक वास्तविक images पर मापा magnification paper से मेल खाता है, पर paper के अपने मान ±0.25 % फैले हैं, इसलिए मेल को इससे अधिक बारीक नहीं माना जाता। झुकी plate पर ring centres का न खिसकना इसका प्रमाण है।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_telecentric_metrology" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: सार्वजनिक telecentric images पर मापा magnification paper की अपनी spread के भीतर मेल खाता है">?</button></span></p><p class="vm">Ground truth: वास्तविक डेटा · <a href="more.html#d-poc-telecentric-metrology">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><img src="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/story.en.gif" alt="Virtual SEM: voltage के साथ image बदलती है (model को measured backscatter से जाँचा गया)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: प्रकाशित मान</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png">Virtual SEM: voltage के साथ image बदलती है (model को measured backscatter से जाँचा गया)</a></div><p>SEM image सतह की photo नहीं, बल्कि solid में scattering के बाद बाहर निकले electrons की गिनती है। हर electron को track करने वाला model 7 elements के measured backscatter data से जाँचा गया। ज्ञात linewidth वाली वास्तविक images न होने से beam energy के साथ linewidth reading का बदलाव model के भीतर ही रहता है।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_virtual_sem_kv_cd_bse" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: Virtual SEM: voltage के साथ image बदलती है (model को measured backscatter से जाँचा गया)">?</button></span></p><p class="vm">Ground truth: प्रकाशित मान · <a href="more.html#d-poc-virtual-sem-kv-cd-bse">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><img src="../../articles/assets/poc/poc_real_tum_rgbd_slam/story.en.gif" alt="सार्वजनिक RGB-D data पर frame-to-frame alignment का score: हर split की outlier trimming के अनुसार error constant-velocity अनुमान का 0.45-0.82 गुना (एक 32-frame sequence)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: वास्तविक डेटा</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png">सार्वजनिक RGB-D data पर frame-to-frame alignment का score: हर split की outlier trimming के अनुसार error constant-velocity अनुमान का 0.45-0.82 गुना (एक 32-frame sequence)</a></div><p>एक सार्वजनिक desk depth sequence पर frame-to-frame alignment को motion-capture ground truth से जाँचा गया। error बिना alignment से कम था, लेकिन steady-speed अनुमान पर लाभ outlier trimming और 8 splits में से चुने गए split पर निर्भर था। छोटी windows में plane residuals दूरी के साथ बढ़े, पर square law की पुष्टि नहीं हुई।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_tum_rgbd_slam" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: सार्वजनिक RGB-D data पर frame-to-frame alignment का score: हर split की outlier trimming के अनुसार error constant-velocity अनुमान का 0.45-0.82 गुना (एक 32-frame sequence)">?</button></span></p><p class="vm">Ground truth: वास्तविक डेटा · <a href="more.html#d-poc-real-tum-rgbd-slam">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_good_sample_variation_model/01_band_width_alignment.png"><img src="../../articles/assets/poc/poc_good_sample_variation_model/story.en.gif" alt="अच्छे parts के variation से defect: असली images पर घोषित false-alarm rate नहीं टिकती" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: वास्तविक डेटा</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png">अच्छे parts के variation से defect: असली images पर घोषित false-alarm rate नहीं टिकती</a></div><p>एक पारंपरिक inspection अच्छे parts से सामान्य per-pixel variation सीखता है और बाहर पड़ने वाली जगहों को चिह्नित करता है। यहाँ band को पहले घोषित false-alarm rate से तय कर 200 सार्वजनिक वास्तविक images पर score किया गया। alignment अच्छे parts की संख्या से अधिक महत्वपूर्ण था और घोषित rate कायम नहीं रही।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_good_sample_variation_model" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: अच्छे parts के variation से defect: असली images पर घोषित false-alarm rate नहीं टिकती">?</button></span></p><p class="vm">Ground truth: वास्तविक डेटा · <a href="more.html#d-poc-good-sample-variation-model">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><img src="../../articles/assets/poc/poc_real_walnut_cbct/story.en.gif" alt="मापा गया CT: vertical offset को अनदेखा करने पर अलग slice बनती है और केवल बाहरी reference त्रुटि दिखाता है" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: वास्तविक डेटा</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png">मापा गया CT: vertical offset को अनदेखा करने पर अलग slice बनती है और केवल बाहरी reference त्रुटि दिखाता है</a></div><p>एक walnut को वास्तव में cone beam से scan कर FDK और iterative methods से reconstruct किया गया। 300 projections को authors के reference से score करने पर vertical shift की अनदेखी अलग और अधिक दूर slice बनाती है। data स्वयं संगत है, इसलिए reprojection के बाद residual बदल नहीं सकता।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_walnut_cbct" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: मापा गया CT: vertical offset को अनदेखा करने पर अलग slice बनती है और केवल बाहरी reference त्रुटि दिखाता है">?</button></span></p><p class="vm">Ground truth: वास्तविक डेटा · <a href="more.html#d-poc-real-walnut-cbct">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><img src="../../articles/assets/poc/poc_bottle_pattern_inverse/story.en.gif" alt="background stripes से glass bottle को उल्टा मापना (simulation): साझा assumptions में recovery और अलग न होने वाली राशियाँ" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png">background stripes से glass bottle को उल्टा मापना (simulation): साझा assumptions में recovery और अलग न होने वाली राशियाँ</a></div><p>एक पारदर्शी bottle अपने पीछे की stripes को विकृत करती है। हर pixel के लिए दिखने वाली background position खोजकर bottle geometry और refractive indices को उल्टा fit किया जाता है और simulation की 5 fill states के ground truth से score किया जाता है। अलग न हो सकने वाली राशियाँ भी बताई जाती हैं और वास्तविक bottle पर कुछ नहीं जाँचा गया।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_bottle_pattern_inverse" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: background stripes से glass bottle को उल्टा मापना (simulation): साझा assumptions में recovery और अलग न होने वाली राशियाँ">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-bottle-pattern-inverse">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><img src="../../articles/assets/poc/poc_ai_built_inspection_scored/story.en.gif" alt="AI inspection बनाता है, सार्वजनिक वास्तविक data पर score (local LLM ने cracks के लिए 60 runs में 5 बार chance से बेहतर inspection बनाया, candle stains के लिए कभी नहीं)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: वास्तविक डेटा</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png">AI inspection बनाता है, सार्वजनिक वास्तविक data पर score (local LLM ने cracks के लिए 60 runs में 5 बार chance से बेहतर inspection बनाया, candle stains के लिए कभी नहीं)</a></div><p>एक local LLM को शब्दों में task दिया गया और उसने केवल MCP से inspection recipes बनाईं, जिन्हें सार्वजनिक वास्तविक images पर score किया गया। cracks पर कुछ ही runs chance से बेहतर रहे और कोई भी one-statistic baseline (AUROC 0.999) तक नहीं पहुँचा। candle stains पर कोई काम नहीं किया और असमान conditions में cloud LLM runs भी मौजूदा recipes से नीचे रहे।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_ai_built_inspection_scored" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: AI inspection बनाता है, सार्वजनिक वास्तविक data पर score (local LLM ने cracks के लिए 60 runs में 5 बार chance से बेहतर inspection बनाया, candle stains के लिए कभी नहीं)">?</button></span></p><p class="vm">Ground truth: वास्तविक डेटा · <a href="more.html#d-poc-ai-built-inspection-scored">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><img src="../../articles/assets/poc/poc_3d_sensor_modalities/story.en.gif" alt="एक part पर पाँच 3-D sensing methods का simulation: material के अनुसार हर method कहाँ विफल होता है" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png">एक part पर पाँच 3-D sensing methods का simulation: material के अनुसार हर method कहाँ विफल होता है</a></div><p>इस simulation में कई depth-sensing methods के models एक ही part को matte, चमकीली metal, translucent और black materials में मापते हैं। shape errors को समान 0.1 mm yardstick से गिनकर dimension table से तुलना की गई। इनकी resolutions कई orders से अलग हैं, इसलिए ranking नहीं बल्कि हर method कहाँ विफल होता है यह देखें।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_3d_sensor_modalities" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: एक part पर पाँच 3-D sensing methods का simulation: material के अनुसार हर method कहाँ विफल होता है">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-3d-sensor-modalities">विवरण</a></p></div></div>

## चुने हुए प्रदर्शन

<div class="vc"><a href="../../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_photoelasticity/01_polariscope.png"><img src="../../articles/assets/poc/poc_photoelasticity/story.en.gif" alt="दबाई गई disc का stress fringes के रूप में दिखता है (photoelasticity, सिंथेटिक)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4">दबाई गई disc का stress fringes के रूप में दिखता है (photoelasticity, सिंथेटिक)</a></div><p>polarisers से देखने पर भारित पारदर्शी plastic का अंदरूनी stress fringes के रूप में दिखता है। दबाई गई disc का stress polarisation images से वापस पाया गया, वहाँ भी जहाँ fringe order 0.5 से अधिक होकर phase wrap करता है। unwrapping के बाद अधिकांश errors पुराने ज्ञात sign flip पर हैं, wrapping पर नहीं।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_photoelasticity" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: दबाई गई disc का stress fringes के रूप में दिखता है (photoelasticity, सिंथेटिक)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-photoelasticity">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><img src="../../articles/assets/poc/poc_equipment_selection_map/story.en.gif" alt="equipment map: उसी flaw को 60 light, camera और lens sets से देखना (synthetic test)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png">equipment map: उसी flaw को 60 light, camera और lens sets से देखना (synthetic test)</a></div><p>हमने उसी flaw पर visual inspection equipment का पहले परीक्षण किया। lighting, cameras और lenses के 60 combinations से हमने repeats की spread सहित यह map किया कि कितना छोटा flaw मिलता है। यह synthetic test है, वास्तविक equipment का performance नहीं।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_equipment_selection_map" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: equipment map: उसी flaw को 60 light, camera और lens sets से देखना (synthetic test)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-equipment-selection-map">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><img src="../../articles/assets/poc/poc_real_stereo_multiscanline/story.en.gif" alt="वास्तविक stereo से disparity, सतह और वृत्त की pose" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: वास्तविक डेटा</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png">वास्तविक stereo से disparity, सतह और वृत्त की pose</a></div><p>वास्तविक stereo images की एक जोड़ी से हम disparity, दूरी, surfaces और circle की pose भी निकालते हैं। result को Middlebury 2014 की ground truth disparity से score कर OpenCV से तुलना की गई। दोनों में valid pixels पर वे लगभग बराबर हैं और अधिकांश अंतर इस बात से आता है कि हर method किन pixels को invalid करता है।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_stereo_multiscanline" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: वास्तविक stereo से disparity, सतह और वृत्त की pose">?</button></span></p><p class="vm">Ground truth: वास्तविक डेटा · <a href="more.html#d-poc-real-stereo-multiscanline">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_polarization_specular/01_raw_polarizer_mosaic.png"><img src="../../articles/assets/poc/poc_polarization_specular/story.en.gif" alt="polarization से film की चमक 90 % हटती है; इस रोशनी में एक fixed filter काफ़ी है (सिंथेटिक)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png">polarization से film की चमक 90 % हटती है; इस रोशनी में एक fixed filter काफ़ी है (सिंथेटिक)</a></div><p>हर pixel पर polariser वाला camera चमकदार film के पीछे के label को diffuse और glare components में बाँटता है। लगभग 90 % glare हटती है, फिर भी इस रोशनी में fixed polarising filter print को बेहतर पढ़ता है। camera केवल चौड़ी light में बराबरी करता है; scene synthetic है और वास्तविक images से नहीं जाँचा गया।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_polarization_specular" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: polarization से film की चमक 90 % हटती है; इस रोशनी में एक fixed filter काफ़ी है (सिंथेटिक)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-polarization-specular">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_solar_el_inspection/15_real_cover.png"><img src="../../articles/assets/poc/poc_solar_el_inspection/15_real_cover.png" alt="सोलर सेल की वास्तविक EL छवियाँ: मास्क के अंधेरे क्षेत्र पावर हानि के साथ चलते हैं, पूरे सेल का धुंधलापन नहीं" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: सार्वजनिक वास्तविक डेटा (सही मान: मापा गया I-V)</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png">सोलर सेल की वास्तविक EL छवियाँ: मास्क के अंधेरे क्षेत्र पावर हानि के साथ चलते हैं, पूरे सेल का धुंधलापन नहीं</a></div><p>वास्तविक cells की सार्वजनिक EL images पर dark area की rank की तुलना I-V curves से मिले power loss की rank से हुई। synthetic cells पर सफल grid division ने edge-strip masks भी मिटा दिए और retuned version केवल mean brightness से स्पष्ट रूप से बेहतर नहीं था (rank correlation 0.57)। पूरा cell मंद होने पर कोई area count loss का अनुसरण नहीं करता।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_solar_el_inspection" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: सोलर सेल की वास्तविक EL छवियाँ: मास्क के अंधेरे क्षेत्र पावर हानि के साथ चलते हैं, पूरे सेल का धुंधलापन नहीं">?</button></span></p><p class="vm">Ground truth: सार्वजनिक वास्तविक डेटा (सही मान: मापा गया I-V) · <a href="more.html#d-poc-solar-el-inspection">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_interferometry_step/01_surface_interferograms.png"><img src="../../articles/assets/poc/poc_interferometry_step/01_surface_interferograms.png" alt="white-light interferometry से nanometre step (सिंथेटिक)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4">white-light interferometry से nanometre step (सिंथेटिक)</a></div><p>synthetic scans पर उस step को वापस मापा गया जिसे white-light interferometer peak fringe contrast से पढ़ता है। एक measurement का standard deviation कम से कम 10.5 nm है और repeats के mean में बचा bias noise में खो जाता है। scan step बहुत मोटा हो तो noise के बिना भी error रहता है।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_interferometry_step" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: white-light interferometry से nanometre step (सिंथेटिक)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-interferometry-step">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_tdi_linescan/01_tdi_stages_defects.png"><img src="../../articles/assets/poc/poc_tdi_linescan/story.en.gif" alt="dark line पर TDI stages जोड़ने से हल्की खरोंच उभरती है (सिंथेटिक)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png">dark line पर TDI stages जोड़ने से हल्की खरोंच उभरती है (सिंथेटिक)</a></div><p>चलती film या steel strip की image line sensor से ली जाती है। हल्के flaws वाली synthetic steel strip और सामान्य sensor model पर dark line की exposure के 64 stages जोड़ने के बाद noise में छिपे flaws उभर आए। transport और capture का sync बिगड़ने पर stacked image धुंधली होती है।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_tdi_linescan" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: dark line पर TDI stages जोड़ने से हल्की खरोंच उभरती है (सिंथेटिक)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-tdi-linescan">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png"><img src="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png" alt="रोशनी के cone का खुलाव तय करता है कि dent और scratch दिखें या नहीं (सिंथेटिक)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png">रोशनी के cone का खुलाव तय करता है कि dent और scratch दिखें या नहीं (सिंथेटिक)</a></div><p>लगभग mirror जैसी metal पर हर light cone की चौड़ाई और axis उथले dents और hairline scratches को दिखा या छिपा सकती है। uniform cones वाले synthetic setup में 4° cone half-angle ने hairline streaks छिपाकर केवल scratch को dark छोड़ा। यह equipment map के पीछे की physics है, वास्तविक photos से अभी नहीं जाँची गई।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_illumination_cone_vs_na" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: रोशनी के cone का खुलाव तय करता है कि dent और scratch दिखें या नहीं (सिंथेटिक)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-illumination-cone-vs-na">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4"><img src="../thumbs/poc_real_defect_floor.jpg" alt="noise समान होने पर भी वास्तविक backgrounds में कमजोर flaws की detection limit 2.03-3.47 गुना खराब है" loading="lazy" width="260" height="260"><b>&#9654;</b><i class="vtb">Ground truth: वास्तविक पृष्ठभूमि</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4">noise समान होने पर भी वास्तविक backgrounds में कमजोर flaws की detection limit 2.03-3.47 गुना खराब है</a></div><p>inspection teams अक्सर flat field और noise वाली synthetic image से अनुमान लगाती हैं कि कितना कमजोर flaw पकड़ा जा सकता है। noise समान होने पर भी हर वास्तविक background ने detection limit को synthetic background के कम से कम 2.03 गुना कर दिया। limit noise ने नहीं बल्कि mortar joints जैसी background structure ने तय की।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_defect_floor" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: noise समान होने पर भी वास्तविक backgrounds में कमजोर flaws की detection limit 2.03-3.47 गुना खराब है">?</button></span></p><p class="vm">Ground truth: वास्तविक पृष्ठभूमि · <a href="more.html#d-poc-real-defect-floor">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_mixed_case_depalletizing/01_overview_same_pattern.png"><img src="../../articles/assets/poc/poc_mixed_case_depalletizing/story.en.gif" alt="मिले-जुले cartons: depth step, V-groove या colour groove (simulation)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4">मिले-जुले cartons: depth step, V-groove या colour groove (simulation)</a></div><p>simulated scenes में एक जैसे दिखने वाले cartons को ऊपर से मिले depth और colour से अलग कर उतारा जाता है। depth step किसी को अलग नहीं करता और depth dips या dark colour lines में कौन जीतेगा, यह 28 flap-seam builds में बदलता है। एक जैसे prints में deep grooves colour को लाभ देते हैं; केवल shallow grooves पर wide, untaped cuts depth को लाभ देते हैं।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_mixed_case_depalletizing" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: मिले-जुले cartons: depth step, V-groove या colour groove (simulation)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-mixed-case-depalletizing">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_tem_ctf_thon_rings/02_thon_rings_four_defoci.png"><img src="../../articles/assets/poc/poc_tem_ctf_thon_rings/story.en.gif" alt="असली TEM images से defocus, लेखकों के मान से 0.21 % के भीतर" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: वास्तविक डेटा (संदर्भ: लेखकों का CTFFIND3 अनुमान)</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png">असली TEM images से defocus, लेखकों के मान से 0.21 % के भीतर</a></div><p>transmission electron microscope में defocus बारीक detail के bright और dark संकेत को उलट देता है। सार्वजनिक वास्तविक micrographs से अनुमानित defocus authors के अपने software से 0.21 % के भीतर मिला। materials और semiconductor TEM भी उन्हीं concentric rings से focus पढ़ते हैं, पर केवल सार्वजनिक biological data जाँचा गया।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_tem_ctf_thon_rings" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: असली TEM images से defocus, लेखकों के मान से 0.21 % के भीतर">?</button></span></p><p class="vm">Ground truth: वास्तविक डेटा (संदर्भ: लेखकों का CTFFIND3 अनुमान) · <a href="more.html#d-poc-tem-ctf-thon-rings">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><img src="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/story.en.gif" alt="ultrasonic echo phase से bonding-plane voids खोजना (simulation)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png">ultrasonic echo phase से bonding-plane voids खोजना (simulation)</a></div><p>यह simulation scanning acoustic microscope से stacked chips के bonding plane में छोटे voids खोजता है। 16 um या बड़े voids echo-phase image में उलटे और bright दिखे। brightness image में कई छोटे voids अच्छे pixels के बीच छिप जाते हैं।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_sam_hybrid_bonding_voids" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: ultrasonic echo phase से bonding-plane voids खोजना (simulation)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-sam-hybrid-bonding-voids">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_lidar_terrain_change/01_geometry.png"><img src="../../articles/assets/poc/poc_lidar_terrain_change/story.en.gif" alt="दो समय का airborne LiDAR: offset हटाए बिना पूरा क्षेत्र खुदा दिखता है" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: वास्तविक डेटा</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png">दो समय का airborne LiDAR: offset हटाए बिना पूरा क्षेत्र खुदा दिखता है</a></div><p>एक park के दो वर्षों के सार्वजनिक airborne LiDAR को घटाने पर पूरा क्षेत्र धँसा और खुदा हुआ दिखता है। समतल जमीन पर 0.183 m offset align करने से केवल building के आसपास का change बचता है। synthetic slope पर जहाँ change scene के बड़े भाग में है, alignment उसी change को सोख लेता है और volume गिर जाता है।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_lidar_terrain_change" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: दो समय का airborne LiDAR: offset हटाए बिना पूरा क्षेत्र खुदा दिखता है">?</button></span></p><p class="vm">Ground truth: वास्तविक डेटा · <a href="more.html#d-poc-lidar-terrain-change">विवरण</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_moire_alignment/02_one_nm_steps.png"><img src="../../articles/assets/poc/poc_moire_alignment/story.en.gif" alt="दो अदृश्य gratings: moiré fringes से nm का खिसकाव (सिंथेटिक)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground truth: सिंथेटिक</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png">दो अदृश्य gratings: moiré fringes से nm का खिसकाव (सिंथेटिक)</a></div><p>lithography में mask और wafer को nanometre precision से overlay करना होता है। camera के लिए बहुत महीन gratings को overlay करने पर fringes बनती हैं और केवल white noise वाले synthetic test ने nanometre steps को 0.08 nm error से पढ़ा। वास्तविक alignment accuracy बहुत मोटी है और mark asymmetry व gap जैसे systematic errors से तय होती है, जिन्हें test में छोड़ा गया है।<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_moire_alignment" title="इस प्रदर्शन के बारे में AI से पूछें" aria-label="इस प्रदर्शन के बारे में AI से पूछें: दो अदृश्य gratings: moiré fringes से nm का खिसकाव (सिंथेटिक)">?</button></span></p><p class="vm">Ground truth: सिंथेटिक · <a href="more.html#d-poc-moire-alignment">विवरण</a></p></div></div>

## Article series (Qiita पर English articles)

<div class="vser">
<a href="https://qiita.com/furuse-kazufumi/items/8a8f23e53b19ee8cdc10"><img src="../thumbs/series_museum.gif" alt="कागज़ पर Metrology Museum" loading="lazy" width="480" height="270"><strong>कागज़ पर Metrology Museum</strong><span>खुद रखे ground truth वाले PoCs</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/a82bf9f341cc4f04ca75"><img src="../thumbs/series_table_tennis.gif" alt="Table tennis" loading="lazy" width="480" height="270"><strong>Table tennis</strong><span>video से bounce और friction</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/05de90f4d316cd7c681c"><img src="../thumbs/series_driving.gif" alt="Autonomous driving" loading="lazy" width="480" height="270"><strong>Autonomous driving</strong><span>theorems और second implementations से scoring</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/638f0b0aa7865e17c67c"><img src="../thumbs/series_connectome.gif" alt="Connectome (brain wiring)" loading="lazy" width="480" height="270"><strong>Connectome (brain wiring)</strong><span>मक्खी का visual model शरीर पर, मापा गया</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/569720dbae0c6471c96e"><img src="../thumbs/series_humanoid.gif" alt="Humanoid sports day" loading="lazy" width="480" height="270"><strong>Humanoid sports day</strong><span>घर का sports day, जिसमें referee image processing है</span></a>
</div>

[अतिरिक्त पृष्ठ: और PoC](more.md) भी देखें।

<details markdown="1">
<summary><b>आज़माएँ</b> (Python 3.11)</summary>

```
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
pip install -e ".[opencv]"
python examples/poc_focus_stacking.py
```

focus stacking PoC लगभग 20 सेकंड में चलता है और ground truth के सापेक्ष संख्याएँ तथा `PASS` print करता है। figures `out/figures/poc_focus_stacking/` में लिखे जाते हैं।

</details>

<details markdown="1">
<summary><b>Links</b></summary>

- [GitHub (source code)](https://github.com/furuse-kazufumi/fullseye)
- [Gallery (सभी figures)](../../GALLERY.en.md)
- [operators खोजें / AI (RAG) से उपयोग करें](../../AI_RAG_GUIDE.hi.md) · [MCP से उपयोग करें](../../MCP.md) _(ja)_
- [Documentation index](../../README.en.md)

</details>

<details markdown="1">
<summary><b>Paper</b></summary>

- **शीर्षक**: Fullseye：型付き演算子と物理シミュレーションに基づく画像検査・三次元計測基盤 _(ja)_ (typed operators और physics simulation पर आधारित image inspection और 3-D measurement foundation)
- **लेखक**: Kazufumi Furuse (स्वतंत्र शोधकर्ता)
- **प्रस्तुति**: ViEW2026, Workshop on Practical Use of Vision Technology
- **Paper PDF**: [日本語](../paper/101.pdf) · [English](../paper/101_en.pdf) · [简体中文](../paper/101_zh.pdf)
- [पोस्टर (9 शीट एक पन्ने पर, PDF)](../poster/fullseye_view2026_poster_ja.pdf) · [चित्र](../poster/fullseye_view2026_poster_ja.png) _(ja)_

**सार (जापानी से अनुवाद)**: हम Fullseye प्रस्तुत करते हैं: एक open-source foundation जो image inspection और 3-D measurement processing को घोषित input/output data types वाले operators की chain के रूप में बनाता है, physics और imaging simulation से बने ground truth के सापेक्ष उसका quantitative evaluation करता है, और processing procedure, evaluation तथा failure conditions को दोबारा उपयोग के लिए दर्ज करता है। इसमें लगभग 3,000 typed operators, execution से पहले type mismatch को अस्वीकार करने वाला check, multilingual operator search (RAG), और ground truth वाले 200 से अधिक proof-of-concept programs हैं। हम प्रतिनिधि उदाहरणों का quantitative evaluation और synthetic, measured और real-hardware validation stages के अंतर पर रिपोर्ट करते हैं।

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

<details class="vask" id="vask" data-prompt="इमेज प्रोसेसिंग लाइब्रेरी Fullseye (https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye) से नीचे दिया गया काम कैसे किया जा सकता है, बताइए।&#10;काम: {q}&#10;&#10;उपयोग के अनुसार बनी सूची https://furuse.work/CAPABILITIES.en.html और ऑपरेटर सूची https://furuse.work/ops/INDEX.hi.html पढ़ें और केवल उन्हीं के आधार पर उत्तर दें: (1) कौन-से ऑपरेटर किस क्रम में, (2) सीमाएँ और सावधानियाँ, (3) जिन पन्नों का उपयोग किया उनके URL। जो दस्तावेज़ों में नहीं है उसके लिए कहें कि &#x27;दस्तावेज़ों में नहीं है&#x27;; ऑपरेटर के नाम गढ़ें नहीं। हिंदी में उत्तर दें। यदि आप ये पन्ने नहीं खोल सकते और नीचे सूची की प्रति भी नहीं है, तो अनुमान न लगाएँ; कहें कि पन्ने पढ़े नहीं जा सके।" data-empty="पहले लिखें कि आप क्या करना चाहते हैं।" data-copied="प्रश्न कॉपी हो गया। यदि खुले हुए AI सहायक में प्रश्न न दिखे, या वह कहे कि पन्ने नहीं पढ़ सकता, तो इसे पेस्ट करें।" data-failed="कॉपी नहीं हो सका। नीचे का पाठ चुनकर कॉपी करें।" data-poc-prompt="इमेज प्रोसेसिंग लाइब्रेरी Fullseye (https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye) के प्रदर्शन &quot;{label}&quot; के बारे में बताइए।&#10;प्रश्न: {q}&#10;&#10;नीचे इस प्रदर्शन का project का अपना विवरण है, प्रदर्शन-सूची से (अंग्रेज़ी में, पूरा पाठ: {url})।&#10;---&#10;{note}&#10;---&#10;केवल इस विवरण और इसमें दिए लिंक वाले पन्नों के आधार पर उत्तर दें। जो विवरण में नहीं है उसके लिए कहें कि &#x27;विवरण में नहीं है&#x27;; संख्याएँ या ऑपरेटर के नाम गढ़ें नहीं। ऐसे शब्दों में समझाएँ जो गैर-विशेषज्ञ भी समझ सके, और हिंदी में उत्तर दें।" data-poc-q="यह प्रदर्शन क्या करता है और इससे क्या पता चलता है? इसकी सीमाएँ भी बताइए।" data-poc-ph="उदाहरण: इस विधि की सीमाएँ क्या हैं? क्या यह दूसरी सामग्री पर भी चलती है?" data-poc-none="(पूरा विवरण ऊपर दिए URL पर है)" data-index="नीचे उपयोग के अनुसार बनी सूची की प्रति है (अंग्रेज़ी में, हर पंक्ति में एक क्षमता: क्रम से ऑपरेटर / उदाहरण स्क्रिप्ट)। यदि ऊपर के URL नहीं खुलते, तो केवल इसी प्रति के आधार पर उत्तर दें।" data-poc-cut="(विवरण यहाँ कटा है; बाकी ऊपर दिए URL के पूरे पाठ में है)" data-wait="विवरण लोड हो रहा है। थोड़ा रुककर फिर दबाएँ।" data-nonote="विवरण लोड नहीं हो सका। प्रश्न में केवल उसका URL है।" data-unknown="इस प्रदर्शन का विवरण नहीं मिला। आप अपने काम के बारे में पूछ सकते हैं।">
<summary title="AI से पूछें" aria-label="AI से पूछें"><svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true" focusable="false"><circle cx="24" cy="24" r="24" fill="#0D2039"/><circle cx="24" cy="24" r="20" fill="none" stroke="#14B8A6" stroke-width="5"/><circle cx="24" cy="24" r="14.2" fill="none" stroke="#F5A524" stroke-width="3.2"/><circle cx="24" cy="24" r="10.6" fill="#FFF3D6"/><text x="24" y="30.4" text-anchor="middle" font-family="Segoe UI,Helvetica Neue,Arial,sans-serif" font-size="18" font-weight="700" fill="#0D2039">?</text></svg></summary>
<div class="vask-p">
<p><b>AI से पूछें</b></p>
<p id="vask-lead">जो निरीक्षण या मापन करना है वह लिखें। आपका अपना AI सहायक (Perplexity, ChatGPT आदि) Fullseye के दस्तावेज़ पढ़कर ऑपरेटरों का क्रम सुझाएगा।</p>
<p id="vask-poc" class="vask-c" hidden><button type="button" id="vask-poc-x" title="प्रदर्शन का चयन हटाएँ" aria-label="प्रदर्शन का चयन हटाएँ">&#215;</button><b id="vask-poc-name"></b><br><span id="vask-poc-lead">इस प्रदर्शन के बारे में अपने AI सहायक से पूछ सकते हैं। खाली छोड़ने पर सारांश पूछा जाएगा।</span></p>
<textarea id="vask-q" rows="3" maxlength="300" placeholder="उदाहरण: चमकदार धातु के पुर्ज़े पर बारीक खरोंच ढूँढनी है" aria-label="आप क्या करना चाहते हैं"></textarea>
<p class="vask-k" id="vask-ai-label">किस AI से पूछें</p>
<div class="vask-s" role="radiogroup" aria-labelledby="vask-ai-label"><label><input type="radio" name="vask-ai" value="pplx" checked> Perplexity</label><label><input type="radio" name="vask-ai" value="gpt"> ChatGPT</label><label><input type="radio" name="vask-ai" value="claude"> Claude</label></div>
<div class="vask-b"><a id="vask-go" href="https://www.perplexity.ai/" target="_blank" rel="noopener">पूछें</a><button type="button" id="vask-copy">प्रश्न कॉपी करें</button></div>
<p id="vask-msg" class="vask-m" role="status" aria-live="polite"></p>
<textarea id="vask-out" rows="4" readonly hidden aria-label="प्रश्न कॉपी करें"></textarea>
<p class="vask-n">आपका लिखा हुआ बटन दबाने पर चुनी हुई AI सेवा को जाता है (इस साइट को नहीं भेजा जाता)। उत्तर को दस्तावेज़ों से जाँच लें।</p>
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
