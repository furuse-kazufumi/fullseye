---
title: "Présentation ViEW2026 — Fullseye"
description: "Cette page présente les exemples Fullseye d’inspection d’images, de mesure 3D et de simulation physique présentés à ViEW2026."
lang: fr
image: /view2026/thumbs/fullseye_intro.jpg
---

<div class="vlang" markdown="1">

[日本語](../index.md) · [English](../en/index.md) · [简体中文](../zh/index.md) · [繁體中文](../tw/index.md) · [한국어](../ko/index.md) · [Deutsch](../de/index.md) · [हिन्दी](../hi/index.md) · **Français**

</div>

# Fullseye — ViEW2026

**Présentation : jeudi 3 décembre 2026, 14 h 40–15 h 50 JST, session interactive 2, IS2-19** (Pacifico Yokohama, Annex Hall) · [Poster (9 feuilles sur une page, PDF)](../poster/fullseye_view2026_poster_ja.pdf) · [image](../poster/fullseye_view2026_poster_ja.png) _(ja)_

<div class="vintro"><img src="../thumbs/fullseye_intro.jpg" alt="Une scène 3-D décomposée en image, profondeur, normales, masque d&#x27;ombre et contours, chacun traité ensuite" width="640" height="468"><div class="vt"><p>Fullseye est une base pour l'inspection d'images, la mesure 3D et la simulation physique. Elle transmet à une IA, via MCP et RAG, des opérateurs typés de traitement d'images classique et la simulation physique (y compris la simulation de capteurs, comme la conception optique), lui fait déterminer une combinaison adaptée à chaque tâche, et résout la tâche de manière interactive tout en vérifiant la cohérence des types et en évaluant par rapport à la vérité terrain produite par la simulation physique et d'imagerie. Open source (Apache-2.0).</p><p>Également appelable depuis C/C++ (aperçu) : un SDK de développement qui appelle 805 op comme fonctions C (il embarque Python avec pybind11 ; utilisez-le en indiquant un environnement Python où Fullseye est installé). À chaque push et pull request, la CI le compile et l'exécute avec GCC sous Linux et avec MSVC et MinGW gcc sous Windows, et compare la sortie avec Python. Détails → <a href="https://github.com/furuse-kazufumi/fullseye/blob/master/docs/C_API.md"><code>C_API.md</code></a></p></div></div>

Touchez une vignette pour ouvrir la vidéo ou la figure (▶ = animé).

Cette page ne présente que 30 démonstrations. Les 287 autres se trouvent sur la [page des suppléments](more.md).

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
## Voir les vidéos

<div class="vg vyt">
<div class="vcell"><a class="vyt-link" href="https://youtu.be/FBtlYrHev74" target="_blank" rel="noopener"><img src="../thumbs/go2_trail_footholds.jpg" alt="Unitree Go2、深度で足場を選んで 5 段の山道に挑む" loading="lazy" width="320" height="320"><b>&#9654;</b><span>Unitree Go2、深度で足場を選んで 5 段の山道に挑む <em>(ja)</em><br><small>4:59 · Voir sur YouTube</small></span></a><button type="button" class="vq" data-ask="go2_trail_footholds" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Go2 choisit ses appuis par la profondeur sur un sentier de montagne en 5 étapes">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/oP1TBK9NwQM" target="_blank" rel="noopener"><img src="../thumbs/g1_iroha_climb.jpg" alt="【シミュレーション】人型ロボット Unitree G1 が地形データの山道を歩いて登る(試作・MuJoCo・Fullseye)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>【シミュレーション】人型ロボット Unitree G1 が地形データの山道を歩いて登る(試作・MuJoCo・Fullseye) <em>(ja)</em><br><small>11:06 · Voir sur YouTube</small></span></a><button type="button" class="vq" data-ask="g1_iroha_climb" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: G1 gravit une route de montagne en lacets">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/XN1mGAftSlY" target="_blank" rel="noopener"><img src="../thumbs/carla_iroha_haze.jpg" alt="いろは坂 第 2 便――森と霞の山道を、Fullseye のカメラと LiDAR だけで登って下る" loading="lazy" width="320" height="320"><b>&#9654;</b><span>いろは坂 第 2 便――森と霞の山道を、Fullseye のカメラと LiDAR だけで登って下る <em>(ja)</em><br><small>9:40 · Voir sur YouTube</small></span></a><button type="button" class="vq" data-ask="carla_iroha_haze" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Épingles dans la brume (CARLA)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener"><img src="../thumbs/driving_evolution.jpg" alt="自動運転の部品を、場面ごとに一つずつ足してきた —— Fullseye の 9 章(2-D から CARLA まで)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>自動運転の部品を、場面ごとに一つずつ足してきた —— Fullseye の 9 章(2-D から CARLA まで) <em>(ja)</em><br><small>3:51 · Voir sur YouTube</small></span></a><button type="button" class="vq" data-ask="driving_evolution" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Avant et après chaque pièce de conduite (9 chapitres)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/jf1ToHYNGC0" target="_blank" rel="noopener"><img src="../thumbs/carla_ginza_perception.jpg" alt="銀座・中央通りの車載カメラから Fullseye が信号・車・距離を読む — 青→黄→赤の順を守り、遠い灯は確かめてから(運転は CARLA、正解は採点だけ)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>銀座・中央通りの車載カメラから Fullseye が信号・車・距離を読む — 青→黄→赤の順を守り、遠い灯は確かめてから(運転は CARLA、正解は採点だけ) <em>(ja)</em><br><small>1:35 · Voir sur YouTube</small></span></a><button type="button" class="vq" data-ask="carla_ginza_perception" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Feux, voitures et distances lus depuis une caméra embarquée à Ginza (CARLA)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/6XtEJW_w6Xk" target="_blank" rel="noopener"><img src="../thumbs/inspection_poc_reel.jpg" alt="Fullseye ops and PoCs measure nine inspections, from polarisation to electron microscopy, vs truth" loading="lazy" width="320" height="320"><b>&#9654;</b><span>Fullseye ops and PoCs measure nine inspections, from polarisation to electron microscopy, vs truth<br><small>7:19 · Voir sur YouTube</small></span></a><button type="button" class="vq" data-ask="inspection_poc_reel" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Neuf PoC de dispositifs d&#x27;inspection">?</button></div>
</div>

<p><a href="https://www.youtube.com/@puruyan" target="_blank" rel="noopener">Voir la chaîne</a></p>

<a id="viewers"></a>
## Essayez par vous-même

Manipulez vous-même les figures de l'article, même sur téléphone. Changez de méthode avec les onglets et faites pivoter les vues 3-D en les faisant glisser.

<div class="vc vv"><a class="vvi" href="../viewers/poc_cad_scan_deviation.html?lang=fr"><img src="../thumbs/poc_cad_scan_deviation.jpg" alt="CAO contre nuage de points scanné" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_cad_scan_deviation.html?lang=fr">CAO contre nuage de points scanné</a></div><p>Le recalage absorbe les défauts : une pièce de valeur vraie 1.2 µm montre un creux de 121 µm qui n'existe pas.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_cad_scan_deviation" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: CAO contre nuage de points scanné">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_photoelasticity.html?lang=fr"><img src="../thumbs/poc_photoelasticity.jpg" alt="Contraintes en photoélasticimétrie" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_photoelasticity.html?lang=fr">Contraintes en photoélasticimétrie</a></div><p>Tourner l’analyseur déplace les franges photoélastiques et modifie l’intensité moyenne dans le disque (sur 0–135°)<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_photoelasticity" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Contraintes en photoélasticimétrie">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_polarization_specular.html?lang=fr"><img src="../thumbs/poc_polarization_specular.jpg" alt="Suppression des reflets spéculaires par polarisation" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_polarization_specular.html?lang=fr">Suppression des reflets spéculaires par polarisation</a></div><p>La polarisation retire les reflets spéculaires ; le reste varie avec l’incidence et atteint son minimum près de l’angle de Brewster (balayage sur une scène synthétique à franges)<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_polarization_specular" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Suppression des reflets spéculaires par polarisation">?</button></span></p></div></div>

## À la une

<div class="vc"><a href="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><img src="../../articles/assets/poc/poc_industrial_oct/story.en.gif" alt="Épaisseur des couches de peinture sans découpe (OCT industrielle)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Données réelles</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png">Épaisseur des couches de peinture sans découpe (OCT industrielle)</a></div><p>Les couches de peinture et de film sont observées en profondeur sans découpe. Les couches transparentes mesurées dans les spectres bruts publics de peinture automobile concordent à 3,6 µm près avec les mesures au microscope des mêmes panneaux. La concordance avec l'OCT de l'article ne fait que reproduire les mêmes données, et aucune valeur n'est donnée aux couches trop fines pour être séparées.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_industrial_oct" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Épaisseur des couches de peinture sans découpe (OCT industrielle)">?</button></span></p><p class="vm">Vérité terrain: Données réelles · <a href="more.html#d-poc-industrial-oct">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><img src="../../articles/assets/poc/poc_phase_measuring_deflectometry/story.en.gif" alt="Un creux invisible sur une photo en lumière diffuse apparaît dans l'image miroir de franges (synthétique)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png">Un creux invisible sur une photo en lumière diffuse apparaît dans l'image miroir de franges (synthétique)</a></div><p>Un creux très peu profond dans une peinture brillante se voit à peine sur une photo sous lumière diffuse. La projection de franges sur un écran face à la surface et la lecture de la courbure de leur image miroir donnent la courbure de surface et font ressortir un creux introduit de 3 µm de profondeur. La scène est synthétique et aucune comparaison n'a été faite avec des photos sous lumière oblique.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_phase_measuring_deflectometry" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Un creux invisible sur une photo en lumière diffuse apparaît dans l&#x27;image miroir de franges (synthétique)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-phase-measuring-deflectometry">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><img src="../../articles/assets/poc/poc_thin_film_reflectometry/story.en.gif" alt="Lire l'épaisseur d'oxyde dans les couleurs d'une micrographie" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Données réelles</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png">Lire l'épaisseur d'oxyde dans les couleurs d'une micrographie</a></div><p>L'épaisseur d'oxyde sur le silicium se lit dans les franges d'interférence et les couleurs de la lumière réfléchie. Lue pixel par pixel sur une micrographie réelle publiée par d'autres, la valeur centrale était de 87,4 nm. Elle est inférieure d'environ un dixième à la référence tirée de l'article, et la sensibilité chromatique de la caméra est inconnue.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_thin_film_reflectometry" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Lire l&#x27;épaisseur d&#x27;oxyde dans les couleurs d&#x27;une micrographie">?</button></span></p><p class="vm">Vérité terrain: Données réelles · <a href="more.html#d-poc-thin-film-reflectometry">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_registration_basin/07_real_scan_still.png"><img src="../../articles/assets/poc/poc_registration_basin/story.en.gif" alt="Sur une vraie profondeur, le bassin de l'ICP rétrécit" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Vérité terrain: Données réelles</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4">Sur une vraie profondeur, le bassin de l'ICP rétrécit</a></div><p>Sur une pièce mesurée et un support synthétique, nous avons testé jusqu'où le recalage peut démarrer et revenir au même point final. Selon les graines et les règles de franchissement, le taux de réussite était divisé par deux jusqu'à 31,5 degrés plus tôt qu'avec des points répartis tout autour. Le point final s'écarte de la vérité terrain : cette mesure porte donc sur la plage de récupération, non sur la précision de pose.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_registration_basin" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Sur une vraie profondeur, le bassin de l&#x27;ICP rétrécit">?</button></span></p><p class="vm">Vérité terrain: Données réelles · <a href="more.html#d-poc-registration-basin">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_hyperspectral_foreign_matter/01_real_polymer_flakes.png"><img src="../../articles/assets/poc/poc_hyperspectral_foreign_matter/story.en.gif" alt="Détecter des corps étrangers sur de la poitrine de porc par imagerie spectrale proche infrarouge" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Données réelles</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png">Détecter des corps étrangers sur de la poitrine de porc par imagerie spectrale proche infrarouge</a></div><p>Des images réelles publiques ont servi de données spectrales proche infrarouge pour classer des débris posés sur de la poitrine de porc. Évaluée pixel par pixel sur des acquisitions distinctes, la majeure partie a été détectée avec 1,1 % de fausses alarmes. Avec moins de bandes, les fausses alarmes augmentaient, et l'échec d'une caméra couleur sur une matière de même couleur n'est montré que sur des données synthétiques.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_hyperspectral_foreign_matter" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Détecter des corps étrangers sur de la poitrine de porc par imagerie spectrale proche infrarouge">?</button></span></p><p class="vm">Vérité terrain: Données réelles · <a href="more.html#d-poc-hyperspectral-foreign-matter">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_cad_scan_deviation/01_scene.png"><img src="../../articles/assets/poc/poc_cad_scan_deviation/story.en.gif" alt="L'alignement décide où une pièce semble hors tolérance : CAD contre scan (synthétique)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif">L'alignement décide où une pièce semble hors tolérance : CAD contre scan (synthétique)</a></div><p>Aligner un scan sur sa conception absorbe une partie de l'écart et déplace la zone qui paraît hors tolérance. Sur une pièce dont le gauchissement est connu, une mesure profonde de 121 µm apparaît au centre, où l'écart réel est minime. Le résultat est synthétique, et une conception échantillonnée en points présente des bords hors tolérance même sans défaut.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_cad_scan_deviation" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: L&#x27;alignement décide où une pièce semble hors tolérance : CAD contre scan (synthétique)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-cad-scan-deviation">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><img src="../../articles/assets/poc/poc_fourier_ptychography/story.en.gif" alt="Un objectif 4x égale un 20x en éclairage cohérent (ptychographie de Fourier, synthétique)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png">Un objectif 4x égale un 20x en éclairage cohérent (ptychographie de Fourier, synthétique)</a></div><p>Un objectif de faible puissance couvre un grand champ, mais perd les détails fins. Sur une mire synthétique, des images éclairées sous plusieurs angles et réunies dans l'espace fréquentiel ont égalé un objectif 20x sous lumière parallèle monochromatique. Sous une lumière ordinaire, cet objectif résout encore plus finement, et un recouvrement d'éclairage insuffisant ne renvoie aucun résultat.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_fourier_ptychography" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Un objectif 4x égale un 20x en éclairage cohérent (ptychographie de Fourier, synthétique)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-fourier-ptychography">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_itof_multifreq/01_warehouse_unwrap.png"><img src="../../articles/assets/poc/poc_itof_multifreq/story.en.gif" alt="Où la profondeur ToF indirecte échoue (synthétique)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png">Où la profondeur ToF indirecte échoue (synthétique)</a></div><p>Une caméra ToF indirecte mesure la distance à partir du retard de phase d'une lumière modulée. Sur des signaux synthétiques, la combinaison de trois fréquences conserve une distance non ambiguë jusqu'à 18,7 m. Les trajets multiples et les bords d'objet font sauter la distance sans avertissement.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_itof_multifreq" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Où la profondeur ToF indirecte échoue (synthétique)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-itof-multifreq">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><img src="../../articles/assets/poc/poc_telecentric_metrology/story.en.gif" alt="Le grandissement mesuré sur des images télécentriques publiques concorde avec l'article dans sa propre dispersion" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Données réelles</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png">Le grandissement mesuré sur des images télécentriques publiques concorde avec l'article dans sa propre dispersion</a></div><p>Dans une même image prise avec un objectif ordinaire, une pièce à gradins paraît plus grande là où elle est plus proche. Le grandissement mesuré sur des images réelles publiques d'un objectif télécentrique concorde avec l'article, mais les valeurs de celui-ci se dispersent de ±0,25 %, donc l'accord n'est pas interprété plus finement. L'absence de dérive des centres des anneaux sur une plaque inclinée en est la preuve.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_telecentric_metrology" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Le grandissement mesuré sur des images télécentriques publiques concorde avec l&#x27;article dans sa propre dispersion">?</button></span></p><p class="vm">Vérité terrain: Données réelles · <a href="more.html#d-poc-telecentric-metrology">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><img src="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/story.en.gif" alt="SEM virtuel : l'image change avec la tension (modèle évalué sur la rétrodiffusion mesurée)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Valeurs publiées</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png">SEM virtuel : l'image change avec la tension (modèle évalué sur la rétrodiffusion mesurée)</a></div><p>Une image SEM n'est pas une photo de la surface, mais le décompte des électrons qui s'échappent après diffusion dans le solide. Un modèle suivant chaque électron a été confronté à des données de rétrodiffusion mesurées pour 7 éléments. Faute d'images réelles de largeur de ligne connue, le déplacement de la mesure avec l'énergie du faisceau reste interne au modèle.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_virtual_sem_kv_cd_bse" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: SEM virtuel : l&#x27;image change avec la tension (modèle évalué sur la rétrodiffusion mesurée)">?</button></span></p><p class="vm">Vérité terrain: Valeurs publiées · <a href="more.html#d-poc-virtual-sem-kv-cd-bse">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><img src="../../articles/assets/poc/poc_real_tum_rgbd_slam/story.en.gif" alt="Alignement image à image évalué sur des données RGB-D publiques : erreur 0,45-0,82 fois celle d'une estimation à vitesse constante, selon l'élagage des aberrants choisi par découpage (une séquence de 32 images)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Données réelles</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png">Alignement image à image évalué sur des données RGB-D publiques : erreur 0,45-0,82 fois celle d'une estimation à vitesse constante, selon l'élagage des aberrants choisi par découpage (une séquence de 32 images)</a></div><p>Sur une séquence publique de profondeur d'un bureau, l'alignement image à image a été comparé à la vérité terrain de capture de mouvement. L'erreur passait sous celle sans alignement, mais le gain sur une estimation à vitesse constante dépendait de l'élagage des aberrants et du choix parmi 8 découpages. Les résidus de plan en petites fenêtres croissaient avec la distance, sans loi quadratique confirmée.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_tum_rgbd_slam" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Alignement image à image évalué sur des données RGB-D publiques : erreur 0,45-0,82 fois celle d&#x27;une estimation à vitesse constante, selon l&#x27;élagage des aberrants choisi par découpage (une séquence de 32 images)">?</button></span></p><p class="vm">Vérité terrain: Données réelles · <a href="more.html#d-poc-real-tum-rgbd-slam">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_good_sample_variation_model/01_band_width_alignment.png"><img src="../../articles/assets/poc/poc_good_sample_variation_model/story.en.gif" alt="Défauts d'après la variabilité des bonnes pièces : le taux de fausses alarmes annoncé ne tient pas sur images réelles" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Données réelles</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png">Défauts d'après la variabilité des bonnes pièces : le taux de fausses alarmes annoncé ne tient pas sur images réelles</a></div><p>Une inspection classique apprend la variation habituelle de chaque pixel sur de bonnes pièces et signale ce qui en sort. Ici, la bande est fixée par un taux de fausses alarmes déclaré à l'avance et évaluée sur 200 images réelles publiques. L'alignement comptait davantage que le nombre de bonnes pièces, et le taux déclaré n'a pas été respecté.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_good_sample_variation_model" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Défauts d&#x27;après la variabilité des bonnes pièces : le taux de fausses alarmes annoncé ne tient pas sur images réelles">?</button></span></p><p class="vm">Vérité terrain: Données réelles · <a href="more.html#d-poc-good-sample-variation-model">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><img src="../../articles/assets/poc/poc_real_walnut_cbct/story.en.gif" alt="CT mesurée : ignorer le décalage vertical reconstruit une autre coupe, et seule une référence externe révèle l'erreur" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Données réelles</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png">CT mesurée : ignorer le décalage vertical reconstruit une autre coupe, et seule une référence externe révèle l'erreur</a></div><p>Une noix a réellement été balayée par un faisceau conique puis reconstruite par FDK et par des méthodes itératives. Avec 300 projections évaluées par rapport à la référence des auteurs, négliger le décalage vertical reconstruit une autre coupe, plus éloignée. Ces données sont cohérentes entre elles, si bien que le résidu après reprojection ne peut pas changer.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_walnut_cbct" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: CT mesurée : ignorer le décalage vertical reconstruit une autre coupe, et seule une référence externe révèle l&#x27;erreur">?</button></span></p><p class="vm">Vérité terrain: Données réelles · <a href="more.html#d-poc-real-walnut-cbct">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><img src="../../articles/assets/poc/poc_bottle_pattern_inverse/story.en.gif" alt="Retrouver une bouteille en verre à partir de bandes de fond (simulation) : récupération sous des hypothèses communes et grandeurs inséparables" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png">Retrouver une bouteille en verre à partir de bandes de fond (simulation) : récupération sous des hypothèses communes et grandeurs inséparables</a></div><p>Une bouteille transparente déforme les bandes placées derrière elle. Pour chaque pixel, nous trouvons la position du fond observée, ajustons à rebours la géométrie et les indices de la bouteille, puis évaluons 5 états de remplissage par rapport aux valeurs vraies de la simulation. Les grandeurs inséparables sont également signalées, et rien n'a été vérifié sur une bouteille réelle.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_bottle_pattern_inverse" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Retrouver une bouteille en verre à partir de bandes de fond (simulation) : récupération sous des hypothèses communes et grandeurs inséparables">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-bottle-pattern-inverse">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><img src="../../articles/assets/poc/poc_ai_built_inspection_scored/story.en.gif" alt="Une IA assemble des inspections, évaluées sur des données réelles publiques (LLM locaux : mieux que le hasard pour les fissures dans 5 essais sur 60, jamais pour les taches de bougie)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Données réelles</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png">Une IA assemble des inspections, évaluées sur des données réelles publiques (LLM locaux : mieux que le hasard pour les fissures dans 5 essais sur 60, jamais pour les taches de bougie)</a></div><p>Un LLM local a reçu une tâche en mots et a construit des procédures d'inspection par le seul MCP, évaluées sur des images réelles publiques. Peu d'essais ont dépassé le hasard sur les fissures, et aucun n'a atteint une référence à une seule statistique (AUROC 0,999). Rien n'a fonctionné sur les taches de bougie, et les essais de LLM en nuage, dans des conditions non comparables, sont restés sous les procédures existantes.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_ai_built_inspection_scored" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Une IA assemble des inspections, évaluées sur des données réelles publiques (LLM locaux : mieux que le hasard pour les fissures dans 5 essais sur 60, jamais pour les taches de bougie)">?</button></span></p><p class="vm">Vérité terrain: Données réelles · <a href="more.html#d-poc-ai-built-inspection-scored">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><img src="../../articles/assets/poc/poc_3d_sensor_modalities/story.en.gif" alt="Simulation de cinq méthodes de mesure 3-D sur une pièce : où chacune échoue selon le matériau" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png">Simulation de cinq méthodes de mesure 3-D sur une pièce : où chacune échoue selon le matériau</a></div><p>Dans cette simulation, des modèles de plusieurs méthodes de mesure de profondeur examinent la même pièce en matériaux mat, métallique brillant, translucide et noir. Les erreurs de forme ont été comptées avec un étalon commun de 0,1 mm et comparées au tableau de dimensions. Leurs résolutions diffèrent de plusieurs ordres de grandeur : il faut donc lire où chacune échoue, et non un classement.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_3d_sensor_modalities" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Simulation de cinq méthodes de mesure 3-D sur une pièce : où chacune échoue selon le matériau">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-3d-sensor-modalities">Détails</a></p></div></div>

## Sélection

<div class="vc"><a href="../../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_photoelasticity/01_polariscope.png"><img src="../../articles/assets/poc/poc_photoelasticity/story.en.gif" alt="La contrainte d'un disque comprimé apparaît en franges (photoélasticité, synthétique)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4">La contrainte d'un disque comprimé apparaît en franges (photoélasticité, synthétique)</a></div><p>Vue à travers des polariseurs, une matière plastique transparente chargée révèle ses contraintes internes sous forme de franges. La contrainte d'un disque comprimé a été retrouvée dans des images de polarisation, même lorsque l'ordre de frange dépasse 0,5 et que la phase s'enroule. La plupart des erreurs après déroulement se situent sur une inversion de signe connue de longue date, et non sur l'enroulement.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_photoelasticity" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: La contrainte d&#x27;un disque comprimé apparaît en franges (photoélasticité, synthétique)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-photoelasticity">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><img src="../../articles/assets/poc/poc_equipment_selection_map/story.en.gif" alt="Carte d'équipement : les mêmes défauts avec 60 ensembles d'éclairage, caméra et objectif (test synthétique)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png">Carte d'équipement : les mêmes défauts avec 60 ensembles d'éclairage, caméra et objectif (test synthétique)</a></div><p>Nous avons prétesté du matériel d'inspection visuelle sur le même défaut. Avec 60 combinaisons d'éclairages, de caméras et d'objectifs, nous avons cartographié la taille minimale détectée ainsi que la dispersion entre répétitions. Il s'agit d'un test synthétique, non des performances d'un matériel réel.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_equipment_selection_map" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Carte d&#x27;équipement : les mêmes défauts avec 60 ensembles d&#x27;éclairage, caméra et objectif (test synthétique)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-equipment-selection-map">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><img src="../../articles/assets/poc/poc_real_stereo_multiscanline/story.en.gif" alt="Disparité, surface et pose de cercle en stéréo réelle" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Données réelles</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png">Disparité, surface et pose de cercle en stéréo réelle</a></div><p>À partir d'une paire réelle d'images stéréo, nous calculons la disparité, la distance, les surfaces et même la pose d'un cercle. Le résultat est évalué avec la disparité vraie fournie par Middlebury 2014 et comparé à OpenCV. Sur les pixels valides pour les deux, les résultats sont presque équivalents, et l'essentiel de l'écart vient du choix des pixels invalidés par chacun.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_stereo_multiscanline" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Disparité, surface et pose de cercle en stéréo réelle">?</button></span></p><p class="vm">Vérité terrain: Données réelles · <a href="more.html#d-poc-real-stereo-multiscanline">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_polarization_specular/01_raw_polarizer_mosaic.png"><img src="../../articles/assets/poc/poc_polarization_specular/story.en.gif" alt="La polarisation retire 90 % des reflets du film ; sous cet éclairage, un seul filtre fixe suffit (synthétique)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png">La polarisation retire 90 % des reflets du film ; sous cet éclairage, un seul filtre fixe suffit (synthétique)</a></div><p>Une caméra munie d'un polariseur sur chaque pixel sépare une étiquette derrière un film brillant en composantes diffuse et spéculaire. Environ 90 % du reflet disparaît, mais sous cet éclairage un filtre polarisant fixe lit mieux l'impression. La caméra ne rattrape son retard qu'avec une lumière plus large ; la scène est synthétique et non vérifiée sur des images réelles.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_polarization_specular" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: La polarisation retire 90 % des reflets du film ; sous cet éclairage, un seul filtre fixe suffit (synthétique)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-polarization-specular">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_solar_el_inspection/15_real_cover.png"><img src="../../articles/assets/poc/poc_solar_el_inspection/15_real_cover.png" alt="Images EL réelles de cellules solaires : les zones sombres sous masque suivent la perte de puissance, l'assombrissement de toute la cellule non" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Données réelles publiques (vérité : I-V mesurée)</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png">Images EL réelles de cellules solaires : les zones sombres sous masque suivent la perte de puissance, l'assombrissement de toute la cellule non</a></div><p>Sur des images EL publiques de cellules réelles, la surface sombre a été classée par rapport à la perte de puissance issue des courbes I-V. La grille efficace sur cellules synthétiques effaçait aussi les masques en bande de bord, et une version réajustée ne dépassait pas clairement la luminosité moyenne seule (corrélation de rang 0,57). Quand toute la cellule s'assombrit, aucun comptage de surface ne suit la perte.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_solar_el_inspection" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Images EL réelles de cellules solaires : les zones sombres sous masque suivent la perte de puissance, l&#x27;assombrissement de toute la cellule non">?</button></span></p><p class="vm">Vérité terrain: Données réelles publiques (vérité : I-V mesurée) · <a href="more.html#d-poc-solar-el-inspection">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_interferometry_step/01_surface_interferograms.png"><img src="../../articles/assets/poc/poc_interferometry_step/01_surface_interferograms.png" alt="Marches nanométriques par interférométrie en lumière blanche (synthétique)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4">Marches nanométriques par interférométrie en lumière blanche (synthétique)</a></div><p>Sur des balayages synthétisés, la marche lue par un interféromètre en lumière blanche au maximum de contraste des franges a été remesurée. Une mesure unique présente un écart-type d'au moins 10,5 nm, et le biais restant dans la moyenne des répétitions se perd dans le bruit. Avec un pas de balayage trop grossier, une erreur subsiste même sans bruit.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_interferometry_step" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Marches nanométriques par interférométrie en lumière blanche (synthétique)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-interferometry-step">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_tdi_linescan/01_tdi_stages_defects.png"><img src="../../articles/assets/poc/poc_tdi_linescan/story.en.gif" alt="Empiler les étages TDI fait ressortir les défauts faibles sur une ligne sombre (synthétique)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png">Empiler les étages TDI fait ressortir les défauts faibles sur une ligne sombre (synthétique)</a></div><p>Un film ou une bande d'acier en mouvement est imagé par un capteur linéaire. Sur une bande d'acier synthétique comportant de faibles défauts introduits et avec un modèle de capteur courant, les défauts noyés dans le bruit sont apparus après l'empilement de 64 étages d'exposition sur une ligne sombre. Si le transport et l'acquisition se désynchronisent, l'image empilée s'étale.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_tdi_linescan" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Empiler les étages TDI fait ressortir les défauts faibles sur une ligne sombre (synthétique)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-tdi-linescan">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png"><img src="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png" alt="Le cône de lumière décide si creux et rayures sont visibles (synthétique)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png">Le cône de lumière décide si creux et rayures sont visibles (synthétique)</a></div><p>Sur un métal presque spéculaire, la largeur et l'axe de chaque cône lumineux peuvent montrer ou masquer les creux peu profonds et les rayures capillaires. Dans un montage synthétique à cônes uniformes, un demi-angle de cône de 4° a masqué les stries capillaires et laissé seulement la rayure sombre. C'est la physique sous-jacente à la carte d'équipement, qui n'a pas encore été vérifiée sur des photos réelles.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_illumination_cone_vs_na" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Le cône de lumière décide si creux et rayures sont visibles (synthétique)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-illumination-cone-vs-na">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4"><img src="../thumbs/poc_real_defect_floor.jpg" alt="Même avec un bruit égalisé, la limite de détection des faibles défauts est 2,03-3,47 fois pire sur des fonds réels" loading="lazy" width="260" height="260"><b>&#9654;</b><i class="vtb">Vérité terrain: Fond réel</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4">Même avec un bruit égalisé, la limite de détection des faibles défauts est 2,03-3,47 fois pire sur des fonds réels</a></div><p>Les équipes d'inspection estiment souvent la faiblesse des défauts détectables sur une image synthétique composée d'un champ plat et de bruit. À bruit égal, chaque fond réel a relevé la limite de détection à au moins 2,03 fois celle du fond synthétique. La limite était déterminée non par le bruit, mais par la structure du fond, comme des joints de mortier.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_defect_floor" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Même avec un bruit égalisé, la limite de détection des faibles défauts est 2,03-3,47 fois pire sur des fonds réels">?</button></span></p><p class="vm">Vérité terrain: Fond réel · <a href="more.html#d-poc-real-defect-floor">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_mixed_case_depalletizing/01_overview_same_pattern.png"><img src="../../articles/assets/poc/poc_mixed_case_depalletizing/story.en.gif" alt="Cartons mélangés : marche de profondeur, rainure en V ou rainure de couleur (simulation)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4">Cartons mélangés : marche de profondeur, rainure en V ou rainure de couleur (simulation)</a></div><p>Dans des scènes simulées, des cartons semblables sont distingués par la profondeur et la couleur vues du dessus, puis déchargés. Une marche de profondeur n'en sépare aucun, et l'avantage des creux ou des lignes sombres s'inverse selon 28 formes de joint entre rabats. À impressions identiques, les rainures profondes favorisent la couleur ; seules des coupes larges sans ruban sur des rainures peu profondes favorisent la profondeur.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_mixed_case_depalletizing" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Cartons mélangés : marche de profondeur, rainure en V ou rainure de couleur (simulation)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-mixed-case-depalletizing">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_tem_ctf_thon_rings/02_thon_rings_four_defoci.png"><img src="../../articles/assets/poc/poc_tem_ctf_thon_rings/story.en.gif" alt="Défocalisation estimée sur images MET réelles, à 0,21 % près des valeurs des auteurs" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Données réelles (référence : estimation CTFFIND3 des auteurs)</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png">Défocalisation estimée sur images MET réelles, à 0,21 % près des valeurs des auteurs</a></div><p>Dans un microscope électronique en transmission, la défocalisation inverse le signe des fins détails entre clair et sombre. La défocalisation estimée sur des micrographies réelles publiques concordait à 0,21 % près avec le logiciel des auteurs. Les TEM de matériaux et de semi-conducteurs lisent la mise au point dans les mêmes anneaux concentriques, mais seules des données biologiques publiques ont été testées.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_tem_ctf_thon_rings" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Défocalisation estimée sur images MET réelles, à 0,21 % près des valeurs des auteurs">?</button></span></p><p class="vm">Vérité terrain: Données réelles (référence : estimation CTFFIND3 des auteurs) · <a href="more.html#d-poc-tem-ctf-thon-rings">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><img src="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/story.en.gif" alt="Détecter les vides du plan de liaison par la phase de l'écho ultrasonore (simulation)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png">Détecter les vides du plan de liaison par la phase de l'écho ultrasonore (simulation)</a></div><p>Cette simulation recherche de petits vides dans le plan de liaison de puces empilées au moyen d'un microscope acoustique à balayage. Les vides de 16 um ou plus apparaissaient inversés et lumineux dans l'image de phase de l'écho. Dans l'image d'intensité, de nombreux petits vides se cachent parmi les pixels sains.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_sam_hybrid_bonding_voids" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Détecter les vides du plan de liaison par la phase de l&#x27;écho ultrasonore (simulation)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-sam-hybrid-bonding-voids">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_lidar_terrain_change/01_geometry.png"><img src="../../articles/assets/poc/poc_lidar_terrain_change/story.en.gif" alt="LiDAR aéroporté à deux dates : sans retirer le décalage, tout semble creusé" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Données réelles</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png">LiDAR aéroporté à deux dates : sans retirer le décalage, tout semble creusé</a></div><p>La soustraction de relevés LiDAR aéroportés publics du même parc à deux années d'intervalle fait paraître toute la zone affaissée, comme excavée. L'alignement du décalage de 0,183 m sur le sol plat ne laisse que le changement autour du bâtiment. Sur une pente synthétique où le changement couvre une grande partie de la scène, l'alignement absorbe ce changement et le volume s'effondre.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_lidar_terrain_change" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: LiDAR aéroporté à deux dates : sans retirer le décalage, tout semble creusé">?</button></span></p><p class="vm">Vérité terrain: Données réelles · <a href="more.html#d-poc-lidar-terrain-change">Détails</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_moire_alignment/02_one_nm_steps.png"><img src="../../articles/assets/poc/poc_moire_alignment/story.en.gif" alt="Deux réseaux invisibles : les franges de moiré lisent des décalages nanométriques (synthétique)" loading="lazy" width="260" height="260"></picture><i class="vtb">Vérité terrain: Synthétique</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png">Deux réseaux invisibles : les franges de moiré lisent des décalages nanométriques (synthétique)</a></div><p>La lithographie doit superposer un masque et une tranche avec une précision nanométrique. Des réseaux superposés trop fins pour la caméra produisent des franges et, avec du seul bruit blanc, un test synthétique a lu des pas nanométriques avec une erreur de 0,08 nm. La précision réelle d'alignement est bien plus grossière, car elle dépend d'erreurs systématiques telles que l'asymétrie des repères et l'écart, absentes du test.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_moire_alignment" title="Interroger une IA sur cette démonstration" aria-label="Interroger une IA sur cette démonstration: Deux réseaux invisibles : les franges de moiré lisent des décalages nanométriques (synthétique)">?</button></span></p><p class="vm">Vérité terrain: Synthétique · <a href="more.html#d-poc-moire-alignment">Détails</a></p></div></div>

## Série d'articles (articles sur Qiita)

<div class="vser">
<a href="https://qiita.com/furuse-kazufumi/items/8a8f23e53b19ee8cdc10"><img src="../thumbs/series_museum.gif" alt="Un musée de la métrologie sur papier" loading="lazy" width="480" height="270"><strong>Un musée de la métrologie sur papier</strong><span>Un musée de PoC, chacun avec sa propre vérité terrain intégrée</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/a82bf9f341cc4f04ca75"><img src="../thumbs/series_table_tennis.gif" alt="Tennis de table" loading="lazy" width="480" height="270"><strong>Tennis de table</strong><span>Mesure du rebond et du frottement à partir de la vidéo</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/05de90f4d316cd7c681c"><img src="../thumbs/series_driving.gif" alt="Conduite autonome" loading="lazy" width="480" height="270"><strong>Conduite autonome</strong><span>Évalué par des théorèmes et des secondes implémentations</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/638f0b0aa7865e17c67c"><img src="../thumbs/series_connectome.gif" alt="Connectome (schéma de câblage du cerveau)" loading="lazy" width="480" height="270"><strong>Connectome (schéma de câblage du cerveau)</strong><span>Un modèle visuel de mouche installé sur un corps, puis mesuré</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/569720dbae0c6471c96e"><img src="../thumbs/series_humanoid.gif" alt="Journée sportive des humanoïdes" loading="lazy" width="480" height="270"><strong>Journée sportive des humanoïdes</strong><span>Une journée sportive à domicile arbitrée par le traitement d'images</span></a>
</div>

Voir aussi la [page des suppléments : autres PoC](more.md).

<details markdown="1">
<summary><b>Essayer</b> (Python 3.11)</summary>

```
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
pip install -e ".[opencv]"
python examples/poc_focus_stacking.py
```

Le PoC de fusion de mise au point s'exécute en environ 20 secondes et affiche ses valeurs par rapport à la vérité terrain ainsi que `PASS`. Les figures sont écrites dans `out/figures/poc_focus_stacking/`.

</details>

<details markdown="1">
<summary><b>Liens</b></summary>

- [GitHub (code source)](https://github.com/furuse-kazufumi/fullseye)
- [Galerie (toutes les figures)](../../GALLERY.en.md)
- [Rechercher des opérateurs / les utiliser depuis une IA (RAG)](../../AI_RAG_GUIDE.en.md) · [Utiliser depuis MCP](../../MCP.md) _(ja)_
- [Index de la documentation](../../README.en.md)

</details>

<details markdown="1">
<summary><b>Informations sur l'article</b></summary>

- **Titre**: Fullseye：型付き演算子と物理シミュレーションに基づく画像検査・三次元計測基盤 _(ja)_ (une base pour l'inspection d'images et la mesure 3D, construite sur des opérateurs typés et la simulation physique)
- **Auteur**: Kazufumi Furuse (chercheur indépendant)
- **Publication**: ViEW2026, atelier sur l'utilisation pratique des technologies de vision
- **PDF de l'article**: [日本語](../paper/101.pdf) · [English](../paper/101_en.pdf) · [简体中文](../paper/101_zh.pdf)
- [Poster (9 feuilles sur une page, PDF)](../poster/fullseye_view2026_poster_ja.pdf) · [image](../poster/fullseye_view2026_poster_ja.png) _(ja)_

**Résumé**: Nous proposons Fullseye, une base open source qui assemble les traitements d'inspection d'images et de mesure 3D sous forme de chaînes d'opérateurs dont les types de données d'entrée et de sortie sont déclarés, les évalue quantitativement par rapport à une vérité terrain produite par simulation physique et d'imagerie, et enregistre la procédure de traitement, l'évaluation et les conditions d'échec afin de les réutiliser. Elle comprend environ 3,000 opérateurs typés, une vérification qui rejette les incohérences de types avant l'exécution, une recherche d'opérateurs multilingue (RAG) et plus de 200 programmes de démonstration dotés d'une vérité terrain ; nous présentons l'évaluation quantitative d'exemples représentatifs ainsi que la distinction entre les étapes de validation synthétique, mesurée et sur matériel réel.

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

<details class="vask" id="vask" data-prompt="Comment aborder la tâche suivante avec Fullseye, une bibliothèque de traitement d’images (https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye) ?&#10;Tâche : {q}&#10;&#10;Lisez l’index par usage https://furuse.work/CAPABILITIES.en.html et l’index des opérateurs https://furuse.work/ops/INDEX.en.html, et répondez uniquement à partir de leur contenu : (1) quels opérateurs enchaîner et dans quel ordre, (2) limites et précautions, (3) les URL des pages utilisées. Si la documentation ne couvre pas un point, dites-le ; n’inventez pas de noms d’opérateurs. Répondez en français. Si vous ne pouvez pas ouvrir ces pages et qu’aucune copie de l’index ne figure ci-dessous, ne devinez pas : dites que vous ne pouvez pas les lire." data-empty="Décrivez d’abord ce que vous voulez faire." data-copied="Question copiée. Si elle n’apparaît pas dans l’assistant ouvert, ou s’il dit ne pas pouvoir lire les pages, collez-la." data-failed="Copie impossible. Sélectionnez le texte ci-dessous et copiez-le." data-poc-prompt="J’ai une question sur la démonstration « {label} » de Fullseye, une bibliothèque de traitement d’images (https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye).&#10;Question : {q}&#10;&#10;Voici la description de cette démonstration fournie par le projet, tirée de son registre (en anglais, texte complet : {url}).&#10;---&#10;{note}&#10;---&#10;Répondez uniquement à partir de cette description et des pages qu’elle cite. Si un point n’y figure pas, dites-le ; n’inventez ni chiffres ni noms d’opérateurs. Expliquez en termes simples pour un non-spécialiste et répondez en français." data-poc-q="Que fait cette démonstration et que montre-t-elle ? Expliquez aussi ses limites." data-poc-ph="Exemple : quelles sont les limites de cette méthode ? Fonctionne-t-elle sur d’autres matériaux ?" data-poc-none="(la description complète se trouve à l’URL ci-dessus)" data-index="Voici une copie de l’index par usage (en anglais, une ligne par capacité : opérateurs dans l’ordre / scripts d’exemple). Si vous ne pouvez pas ouvrir les URL ci-dessus, répondez uniquement à partir de cette copie." data-poc-cut="(La description est coupée ici ; la suite se trouve dans le texte complet à l’URL ci-dessus.)" data-wait="Chargement de la description. Patientez un instant puis appuyez de nouveau." data-nonote="La description n’a pas pu être chargée. La question ne contient que son URL." data-unknown="Aucune description n’a été trouvée pour cette démonstration. Vous pouvez poser une question sur votre propre tâche.">
<summary title="Demander à une IA" aria-label="Demander à une IA"><svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true" focusable="false"><circle cx="24" cy="24" r="24" fill="#0D2039"/><circle cx="24" cy="24" r="20" fill="none" stroke="#14B8A6" stroke-width="5"/><circle cx="24" cy="24" r="14.2" fill="none" stroke="#F5A524" stroke-width="3.2"/><circle cx="24" cy="24" r="10.6" fill="#FFF3D6"/><text x="24" y="30.4" text-anchor="middle" font-family="Segoe UI,Helvetica Neue,Arial,sans-serif" font-size="18" font-weight="700" fill="#0D2039">?</text></svg></summary>
<div class="vask-p">
<p><b>Demander à une IA</b></p>
<p id="vask-lead">Décrivez le contrôle ou la mesure à réaliser. Votre propre assistant IA (Perplexity, ChatGPT, etc.) lit la documentation de Fullseye et propose un enchaînement d’opérateurs.</p>
<p id="vask-poc" class="vask-c" hidden><button type="button" id="vask-poc-x" title="Ne plus cibler cette démonstration" aria-label="Ne plus cibler cette démonstration">&#215;</button><b id="vask-poc-name"></b><br><span id="vask-poc-lead">Interrogez votre propre assistant IA sur cette démonstration. Laissez le champ vide pour demander un aperçu.</span></p>
<textarea id="vask-q" rows="3" maxlength="300" placeholder="Exemple : trouver de fines rayures sur une pièce métallique brillante" aria-label="Ce que vous voulez faire"></textarea>
<p class="vask-k" id="vask-ai-label">Quelle IA interroger</p>
<div class="vask-s" role="radiogroup" aria-labelledby="vask-ai-label"><label><input type="radio" name="vask-ai" value="pplx" checked> Perplexity</label><label><input type="radio" name="vask-ai" value="gpt"> ChatGPT</label><label><input type="radio" name="vask-ai" value="claude"> Claude</label></div>
<div class="vask-b"><a id="vask-go" href="https://www.perplexity.ai/" target="_blank" rel="noopener">Demander</a><button type="button" id="vask-copy">Copier la question</button></div>
<p id="vask-msg" class="vask-m" role="status" aria-live="polite"></p>
<textarea id="vask-out" rows="4" readonly hidden aria-label="Copier la question"></textarea>
<p class="vask-n">Ce que vous saisissez est transmis, au clic, au service d’IA choisi (ce texte n’est pas envoyé à ce site). Vérifiez la réponse dans la documentation.</p>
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
