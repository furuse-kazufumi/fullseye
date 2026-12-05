---
title: "ViEW2026-Präsentation — Fullseye"
description: "Diese Seite zeigt die auf der ViEW2026 präsentierten Fullseye-Beispiele für Bildprüfung, 3-D-Messung und Physiksimulation."
lang: de
image: /view2026/thumbs/fullseye_intro.jpg
---

<div class="vlang" markdown="1">

[日本語](../index.md) · [English](../en/index.md) · [简体中文](../zh/index.md) · [繁體中文](../tw/index.md) · [한국어](../ko/index.md) · **Deutsch** · [हिन्दी](../hi/index.md) · [Français](../fr/index.md)

</div>

# Fullseye — ViEW2026

**Präsentation: Do., 3. Dez. 2026, 14:40–15:50 Uhr JST, Interaktive Session 2, IS2-19** (Pacifico Yokohama, Annex Hall) · [Poster (9 Blätter auf einer Seite, PDF)](../poster/fullseye_view2026_poster_ja.pdf) · [Bild](../poster/fullseye_view2026_poster_ja.png) _(ja)_

<div class="vintro"><img src="../thumbs/fullseye_intro.jpg" alt="Eine 3-D-Szene, zerlegt in Bild, Tiefe, Normalen, Schattenmaske und Kanten, jeweils weiterverarbeitet" width="640" height="468"><div class="vt"><p>Fullseye ist eine Plattform für Bildprüfung, 3-D-Messung und Physiksimulation. Sie übergibt typisierte Operatoren der klassischen Bildverarbeitung und Physiksimulation (einschließlich Sensorik wie Optikdesign) über MCP und RAG an eine KI, lässt sie für jede Aufgabe eine Kombination ausarbeiten und löst die Aufgabe interaktiv, geprüft durch Typkonsistenz und Bewertung gegen Ground Truth, die die Physik- und Bildgebungssimulation erzeugt. Open Source (Apache-2.0).</p><p>Auch aus C/C++ aufrufbar (Vorschau): ein Entwicklungs-SDK, das 805 op als C-Funktionen aufruft (es bettet Python mit pybind11 ein; verwenden Sie dafür eine Python-Umgebung mit installiertem Fullseye). Bei jedem Push und Pull Request baut und startet die CI es mit GCC unter Linux sowie mit MSVC und MinGW gcc unter Windows und vergleicht die Ausgabe mit Python. Beschreibung → <a href="https://github.com/furuse-kazufumi/fullseye/blob/master/docs/C_API.md"><code>C_API.md</code></a></p></div></div>

Kachel antippen öffnet Video oder Abbildung (▶ = bewegt).

Diese Seite zeigt nur 30 Exponate. Die übrigen 287 stehen auf der [Zusatzseite](more.md).

[Hier sind die nach der Präsentation hinzugefügten PoC-Beispiele](../../pocs/en/)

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
## Videos ansehen

<div class="vg vyt">
<div class="vcell"><a class="vyt-link" href="https://youtu.be/FBtlYrHev74" target="_blank" rel="noopener"><img src="../thumbs/go2_trail_footholds.jpg" alt="Unitree Go2、深度で足場を選んで 5 段の山道に挑む" loading="lazy" width="320" height="320"><b>&#9654;</b><span>Unitree Go2、深度で足場を選んで 5 段の山道に挑む <em>(ja)</em><br><small>4:59 · Auf YouTube ansehen</small></span></a><button type="button" class="vq" data-ask="go2_trail_footholds" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Go2 wählt Trittstellen aus Tiefendaten auf einem Bergpfad mit 5 Stufen">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/oP1TBK9NwQM" target="_blank" rel="noopener"><img src="../thumbs/g1_iroha_climb.jpg" alt="【シミュレーション】人型ロボット Unitree G1 が地形データの山道を歩いて登る(試作・MuJoCo・Fullseye)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>【シミュレーション】人型ロボット Unitree G1 が地形データの山道を歩いて登る(試作・MuJoCo・Fullseye) <em>(ja)</em><br><small>11:06 · Auf YouTube ansehen</small></span></a><button type="button" class="vq" data-ask="g1_iroha_climb" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: G1 steigt eine Serpentinenstraße hinauf">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/XN1mGAftSlY" target="_blank" rel="noopener"><img src="../thumbs/carla_iroha_haze.jpg" alt="いろは坂 第 2 便――森と霞の山道を、Fullseye のカメラと LiDAR だけで登って下る" loading="lazy" width="320" height="320"><b>&#9654;</b><span>いろは坂 第 2 便――森と霞の山道を、Fullseye のカメラと LiDAR だけで登って下る <em>(ja)</em><br><small>9:40 · Auf YouTube ansehen</small></span></a><button type="button" class="vq" data-ask="carla_iroha_haze" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Haarnadeln im Dunst (CARLA)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener"><img src="../thumbs/driving_evolution.jpg" alt="自動運転の部品を、場面ごとに一つずつ足してきた —— Fullseye の 9 章(2-D から CARLA まで)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>自動運転の部品を、場面ごとに一つずつ足してきた —— Fullseye の 9 章(2-D から CARLA まで) <em>(ja)</em><br><small>3:51 · Auf YouTube ansehen</small></span></a><button type="button" class="vq" data-ask="driving_evolution" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Vor und nach jedem Fahrbaustein (9 Kapitel)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/jf1ToHYNGC0" target="_blank" rel="noopener"><img src="../thumbs/carla_ginza_perception.jpg" alt="銀座・中央通りの車載カメラから Fullseye が信号・車・距離を読む — 青→黄→赤の順を守り、遠い灯は確かめてから(運転は CARLA、正解は採点だけ)" loading="lazy" width="320" height="320"><b>&#9654;</b><span>銀座・中央通りの車載カメラから Fullseye が信号・車・距離を読む — 青→黄→赤の順を守り、遠い灯は確かめてから(運転は CARLA、正解は採点だけ) <em>(ja)</em><br><small>1:35 · Auf YouTube ansehen</small></span></a><button type="button" class="vq" data-ask="carla_ginza_perception" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Ampeln, Autos und Abstand aus einer Ginza-Fahrzeugkamera (CARLA)">?</button></div>
<div class="vcell"><a class="vyt-link" href="https://youtu.be/6XtEJW_w6Xk" target="_blank" rel="noopener"><img src="../thumbs/inspection_poc_reel.jpg" alt="Fullseye ops and PoCs measure nine inspections, from polarisation to electron microscopy, vs truth" loading="lazy" width="320" height="320"><b>&#9654;</b><span>Fullseye ops and PoCs measure nine inspections, from polarisation to electron microscopy, vs truth<br><small>7:19 · Auf YouTube ansehen</small></span></a><button type="button" class="vq" data-ask="inspection_poc_reel" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Neun PoCs für Prüfgeräte">?</button></div>
</div>

<p><a href="https://www.youtube.com/@puruyan" target="_blank" rel="noopener">Zum Kanal</a></p>

<a id="viewers"></a>
## Selbst ausprobieren

Die Abbildungen der Arbeit lassen sich selbst bedienen, auch auf dem Smartphone. Methoden wechseln Sie über die Tabs, 3-D-Ansichten drehen Sie per Ziehen.

<div class="vc vv"><a class="vvi" href="../viewers/poc_cad_scan_deviation.html?lang=de"><img src="../thumbs/poc_cad_scan_deviation.jpg" alt="CAD gegen Scan-Punktwolke" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_cad_scan_deviation.html?lang=de">CAD gegen Scan-Punktwolke</a></div><p>Die Ausrichtung schluckt Defekte: Ein Bauteil mit dem Sollwert 1.2 µm zeigt eine nicht vorhandene Delle von 121 µm.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_cad_scan_deviation" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: CAD gegen Scan-Punktwolke">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_photoelasticity.html?lang=de"><img src="../thumbs/poc_photoelasticity.jpg" alt="Spannungsoptik" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_photoelasticity.html?lang=de">Spannungsoptik</a></div><p>Beim Drehen des Analysators wandern die spannungsoptischen Streifen und die mittlere Intensität in der Scheibe ändert sich (im Bereich 0–135°)<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_photoelasticity" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Spannungsoptik">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_polarization_specular.html?lang=de"><img src="../thumbs/poc_polarization_specular.jpg" alt="Polarisation" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_polarization_specular.html?lang=de">Polarisation</a></div><p>Polarisation entfernt spiegelnde Reflexe; der Rest hängt vom Einfallswinkel ab und ist nahe dem Brewster-Winkel am kleinsten (Durchlauf an einer synthetischen Streifenszene)<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_polarization_specular" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Polarisation">?</button></span></p></div></div>

## Im Mittelpunkt

<div class="vc"><a href="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><img src="../../articles/assets/poc/poc_industrial_oct/story.en.gif" alt="Lackschichtdicke ohne Schnitt (industrielle OCT)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Reale Daten</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png">Lackschichtdicke ohne Schnitt (industrielle OCT)</a></div><p>Lack- und Filmschichten werden ohne Schneiden in der Tiefe betrachtet. Aus öffentlichen Rohspektren von Autolack gemessene Klarlackschichten stimmen bis auf 3,6 µm mit Mikroskopmessungen derselben Tafeln überein. Die Übereinstimmung mit der OCT der Veröffentlichung reproduziert nur dieselben Daten, und für nicht trennbare dünne Schichten wird kein Wert ausgegeben.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_industrial_oct" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Lackschichtdicke ohne Schnitt (industrielle OCT)">?</button></span></p><p class="vm">Ground Truth: Reale Daten · <a href="more.html#d-poc-industrial-oct">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><img src="../../articles/assets/poc/poc_phase_measuring_deflectometry/story.en.gif" alt="Eine bei diffusem Licht unsichtbare Delle erscheint im Spiegelbild von Streifen (synthetisch)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png">Eine bei diffusem Licht unsichtbare Delle erscheint im Spiegelbild von Streifen (synthetisch)</a></div><p>Eine sehr flache Delle in glänzendem Lack ist auf einem Foto unter diffusem Licht kaum zu sehen. Streifen auf einen der Oberfläche zugewandten Schirm zu projizieren und die Krümmung ihres Spiegelbilds auszuwerten liefert die Oberflächenkrümmung und hebt eine eingesetzte, 3 µm tiefe Delle hervor. Dies ist eine synthetische Szene; Fotos unter schrägem Licht wurden nicht verglichen.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_phase_measuring_deflectometry" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Eine bei diffusem Licht unsichtbare Delle erscheint im Spiegelbild von Streifen (synthetisch)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-phase-measuring-deflectometry">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><img src="../../articles/assets/poc/poc_thin_film_reflectometry/story.en.gif" alt="Oxidschichtdicke aus Mikrografiefarben ablesen" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Reale Daten</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png">Oxidschichtdicke aus Mikrografiefarben ablesen</a></div><p>Die Dicke einer Oxidschicht auf Silizium lässt sich aus Interferenzstreifen und Farben im reflektierten Licht ablesen. Pixelweise aus einer von anderen veröffentlichten realen Mikrografie gelesen, betrug der Zentralwert 87,4 nm. Das liegt etwa ein Zehntel unter der aus der Veröffentlichung abgeleiteten Referenz, und die Farbempfindlichkeit der Kamera ist unbekannt.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_thin_film_reflectometry" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Oxidschichtdicke aus Mikrografiefarben ablesen">?</button></span></p><p class="vm">Ground Truth: Reale Daten · <a href="more.html#d-poc-thin-film-reflectometry">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_registration_basin/07_real_scan_still.png"><img src="../../articles/assets/poc/poc_registration_basin/story.en.gif" alt="Auf echter Tiefe schrumpft das ICP-Konvergenzgebiet" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Ground Truth: Reale Daten</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4">Auf echter Tiefe schrumpft das ICP-Konvergenzgebiet</a></div><p>An einem gemessenen Bauteil und einer synthetischen Halterung wurde geprüft, aus welcher Entfernung eine Registrierung noch zum selben Endpunkt zurückkehren kann. Über Zufallsstarts und Überschreitungsregeln hinweg halbierte sich der Erfolg bis zu 31,5 Grad früher als bei rundum verteilten Punkten. Der Endpunkt weicht von der Ground Truth ab; gemessen wird daher der Rückkehrbereich und nicht die Posengenauigkeit.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_registration_basin" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Auf echter Tiefe schrumpft das ICP-Konvergenzgebiet">?</button></span></p><p class="vm">Ground Truth: Reale Daten · <a href="more.html#d-poc-registration-basin">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_hyperspectral_foreign_matter/01_real_polymer_flakes.png"><img src="../../articles/assets/poc/poc_hyperspectral_foreign_matter/story.en.gif" alt="Fremdkörper auf Schweinebauch mit nahinfraroter Spektralbildgebung finden" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Reale Daten</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png">Fremdkörper auf Schweinebauch mit nahinfraroter Spektralbildgebung finden</a></div><p>Öffentliche reale Bilder dienten als nahinfrarote Spektraldaten, um Fremdkörper auf Schweinebauch zu klassifizieren. Pixelweise an getrennten Aufnahmen bewertet, wurde der Großteil bei 1,1 % Fehlalarmen erkannt. Mit weniger Bändern nahmen die Fehlalarme zu, und das Versagen einer Farbkamera bei gleichfarbigem Material wurde nur an synthetischen Daten gezeigt.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_hyperspectral_foreign_matter" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Fremdkörper auf Schweinebauch mit nahinfraroter Spektralbildgebung finden">?</button></span></p><p class="vm">Ground Truth: Reale Daten · <a href="more.html#d-poc-hyperspectral-foreign-matter">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_cad_scan_deviation/01_scene.png"><img src="../../articles/assets/poc/poc_cad_scan_deviation/story.en.gif" alt="Die Ausrichtung bestimmt, wo ein Teil außerhalb der Toleranz erscheint: CAD gegen Scan (synthetisch)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif">Die Ausrichtung bestimmt, wo ein Teil außerhalb der Toleranz erscheint: CAD gegen Scan (synthetisch)</a></div><p>Das Ausrichten eines Scans am Entwurf nimmt einen Teil der Abweichung auf und verschiebt die scheinbar toleranzwidrige Stelle. Bei einem Bauteil mit bekannter Verformung erscheint in der Mitte, wo die wahre Abweichung winzig ist, ein 121 µm tiefer Messwert. Das Ergebnis ist synthetisch, und ein punktweise abgetasteter Entwurf zeigt selbst ohne Defekt toleranzwidrige Kanten.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_cad_scan_deviation" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Die Ausrichtung bestimmt, wo ein Teil außerhalb der Toleranz erscheint: CAD gegen Scan (synthetisch)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-cad-scan-deviation">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><img src="../../articles/assets/poc/poc_fourier_ptychography/story.en.gif" alt="Ein 4x-Objektiv erreicht ein kohärent beleuchtetes 20x (Fourier-Ptychographie, synthetisch)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png">Ein 4x-Objektiv erreicht ein kohärent beleuchtetes 20x (Fourier-Ptychographie, synthetisch)</a></div><p>Ein schwaches Objektiv erfasst ein weites Feld, verfehlt aber feine Details. Auf einem synthetischen Testbild erreichten aus vielen Beleuchtungswinkeln aufgenommene und im Frequenzraum verbundene Bilder ein 20x-Objektiv unter einfarbigem Parallellicht. Unter gewöhnlichem Licht löst dieses Objektiv weiterhin feiner auf, und bei zu geringer Beleuchtungsüberlappung wird keine Antwort ausgegeben.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_fourier_ptychography" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Ein 4x-Objektiv erreicht ein kohärent beleuchtetes 20x (Fourier-Ptychographie, synthetisch)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-fourier-ptychography">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_itof_multifreq/01_warehouse_unwrap.png"><img src="../../articles/assets/poc/poc_itof_multifreq/story.en.gif" alt="Wo indirekte ToF-Tiefe versagt (synthetisch)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png">Wo indirekte ToF-Tiefe versagt (synthetisch)</a></div><p>Eine indirekte ToF-Kamera misst die Entfernung aus der Phasenverzögerung modulierten Lichts. Bei synthetischen Signalen hält die Kombination dreier Frequenzen die Entfernung bis 18,7 m eindeutig. Mehrwegausbreitung und Objektkanten lassen die Entfernung ohne Warnung springen.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_itof_multifreq" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Wo indirekte ToF-Tiefe versagt (synthetisch)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-itof-multifreq">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><img src="../../articles/assets/poc/poc_telecentric_metrology/story.en.gif" alt="An öffentlichen telezentrischen Bildern gemessene Vergrößerung stimmt innerhalb der Streuung der Veröffentlichung überein" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Reale Daten</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png">An öffentlichen telezentrischen Bildern gemessene Vergrößerung stimmt innerhalb der Streuung der Veröffentlichung überein</a></div><p>In einem Bild erscheint ein abgestuftes Bauteil durch ein gewöhnliches Objektiv dort größer, wo es näher ist. Die an öffentlichen realen Bildern eines telezentrischen Objektivs gemessene Vergrößerung stimmt mit der Veröffentlichung überein; deren eigene Werte streuen jedoch um ±0,25 %, sodass die Übereinstimmung nicht feiner ausgelegt wird. Nicht wandernde Ringmittelpunkte auf einer geneigten Platte dienen als Beleg.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_telecentric_metrology" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: An öffentlichen telezentrischen Bildern gemessene Vergrößerung stimmt innerhalb der Streuung der Veröffentlichung überein">?</button></span></p><p class="vm">Ground Truth: Reale Daten · <a href="more.html#d-poc-telecentric-metrology">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><img src="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/story.en.gif" alt="Virtuelles SEM: Das Bild ändert sich mit der Spannung (Modell anhand gemessener Rückstreuung bewertet)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Veröffentlichte Werte</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png">Virtuelles SEM: Das Bild ändert sich mit der Spannung (Modell anhand gemessener Rückstreuung bewertet)</a></div><p>Ein SEM-Bild ist kein Foto der Oberfläche, sondern eine Zählung der Elektronen, die nach Streuung im Festkörper austreten. Ein Modell, das jedes Elektron verfolgt, wurde mit gemessenen Rückstreudaten für 7 Elemente geprüft. Da keine realen Bilder mit bekannter Linienbreite vorliegen, bleibt die Verschiebung der Linienbreitenmessung mit der Strahlenergie innerhalb des Modells.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_virtual_sem_kv_cd_bse" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Virtuelles SEM: Das Bild ändert sich mit der Spannung (Modell anhand gemessener Rückstreuung bewertet)">?</button></span></p><p class="vm">Ground Truth: Veröffentlichte Werte · <a href="more.html#d-poc-virtual-sem-kv-cd-bse">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><img src="../../articles/assets/poc/poc_real_tum_rgbd_slam/story.en.gif" alt="Bild-zu-Bild-Ausrichtung an öffentlichen RGB-D-Daten bewertet: Fehler 0,45-0,82-mal so groß wie bei konstantem Tempo, je nach der pro Teilung gewählten Ausreißerkappung (eine Folge mit 32 Bildern)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Reale Daten</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png">Bild-zu-Bild-Ausrichtung an öffentlichen RGB-D-Daten bewertet: Fehler 0,45-0,82-mal so groß wie bei konstantem Tempo, je nach der pro Teilung gewählten Ausreißerkappung (eine Folge mit 32 Bildern)</a></div><p>An einer öffentlichen Tiefenfolge eines Schreibtischs wurde die Bild-zu-Bild-Ausrichtung mit Motion-Capture-Ground-Truth verglichen. Der Fehler lag unter dem ohne Ausrichtung, doch der Gewinn gegenüber einer Schätzung mit konstantem Tempo hing von der Ausreißerkappung und der Wahl unter 8 Teilungen ab. Ebenenresiduen in kleinen Fenstern wuchsen mit der Entfernung, ein quadratisches Gesetz bestätigte sich nicht.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_tum_rgbd_slam" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Bild-zu-Bild-Ausrichtung an öffentlichen RGB-D-Daten bewertet: Fehler 0,45-0,82-mal so groß wie bei konstantem Tempo, je nach der pro Teilung gewählten Ausreißerkappung (eine Folge mit 32 Bildern)">?</button></span></p><p class="vm">Ground Truth: Reale Daten · <a href="more.html#d-poc-real-tum-rgbd-slam">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_good_sample_variation_model/01_band_width_alignment.png"><img src="../../articles/assets/poc/poc_good_sample_variation_model/story.en.gif" alt="Fehler aus Gutteil-Streuung: die erklärte Fehlalarmrate hält bei echten Bildern nicht" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Reale Daten</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png">Fehler aus Gutteil-Streuung: die erklärte Fehlalarmrate hält bei echten Bildern nicht</a></div><p>Eine klassische Prüfung lernt die übliche pixelweise Streuung aus Gutteilen und markiert Abweichungen davon. Hier wird das Band durch eine vorab festgelegte Fehlalarmrate bestimmt und an 200 öffentlichen realen Bildern bewertet. Die Ausrichtung war wichtiger als die Zahl der Gutteile, und die festgelegte Rate wurde nicht eingehalten.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_good_sample_variation_model" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Fehler aus Gutteil-Streuung: die erklärte Fehlalarmrate hält bei echten Bildern nicht">?</button></span></p><p class="vm">Ground Truth: Reale Daten · <a href="more.html#d-poc-good-sample-variation-model">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><img src="../../articles/assets/poc/poc_real_walnut_cbct/story.en.gif" alt="Gemessene CT: Wird der vertikale Versatz ignoriert, entsteht eine andere Schicht, und nur eine externe Referenz zeigt den Fehler" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Reale Daten</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png">Gemessene CT: Wird der vertikale Versatz ignoriert, entsteht eine andere Schicht, und nur eine externe Referenz zeigt den Fehler</a></div><p>Eine Walnuss wurde tatsächlich mit einem Kegelstrahl gescannt und mit FDK sowie iterativen Verfahren rekonstruiert. Bei einer Bewertung von 300 Projektionen anhand der Referenz der Autoren erzeugt das Vernachlässigen der vertikalen Verschiebung eine andere, weiter entfernte Schicht. Die Daten sind in sich konsistent, daher kann sich das Residuum nach der Reprojektion nicht ändern.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_walnut_cbct" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Gemessene CT: Wird der vertikale Versatz ignoriert, entsteht eine andere Schicht, und nur eine externe Referenz zeigt den Fehler">?</button></span></p><p class="vm">Ground Truth: Reale Daten · <a href="more.html#d-poc-real-walnut-cbct">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><img src="../../articles/assets/poc/poc_bottle_pattern_inverse/story.en.gif" alt="Eine Glasflasche aus Hintergrundstreifen zurücklesen (Simulation): Rekonstruktion unter gemeinsamen Annahmen und untrennbare Größen" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png">Eine Glasflasche aus Hintergrundstreifen zurücklesen (Simulation): Rekonstruktion unter gemeinsamen Annahmen und untrennbare Größen</a></div><p>Eine transparente Flasche verzerrt die Streifen hinter ihr. Für jedes Pixel wird die sichtbare Hintergrundposition bestimmt, die Flaschengeometrie samt Brechzahlen rückwärts angepasst und an den Ground-Truth-Werten von 5 Füllzuständen der Simulation bewertet. Untrennbare Größen werden ebenfalls gemeldet, und an einer echten Flasche wurde nichts geprüft.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_bottle_pattern_inverse" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Eine Glasflasche aus Hintergrundstreifen zurücklesen (Simulation): Rekonstruktion unter gemeinsamen Annahmen und untrennbare Größen">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-bottle-pattern-inverse">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><img src="../../articles/assets/poc/poc_ai_built_inspection_scored/story.en.gif" alt="Eine AI erstellt Prüfungen, bewertet an öffentlichen realen Daten (lokale LLMs lieferten bei Rissen in 5 von 60 Durchläufen eine über dem Zufall liegende Prüfung, bei Kerzenflecken nie)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Reale Daten</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png">Eine AI erstellt Prüfungen, bewertet an öffentlichen realen Daten (lokale LLMs lieferten bei Rissen in 5 von 60 Durchläufen eine über dem Zufall liegende Prüfung, bei Kerzenflecken nie)</a></div><p>Ein lokales LLM erhielt eine sprachlich formulierte Aufgabe, erstellte Prüfrezepte allein über MCP und wurde an öffentlichen realen Bildern bewertet. Nur wenige Durchläufe bei Rissen übertrafen den Zufall, und keiner erreichte eine Basislinie aus einer einzigen Statistik (AUROC 0,999). Bei Kerzenflecken funktionierte keiner; auch Cloud-LLM-Durchläufe blieben unter nicht übereinstimmenden Bedingungen hinter den vorhandenen Rezepten zurück.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_ai_built_inspection_scored" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Eine AI erstellt Prüfungen, bewertet an öffentlichen realen Daten (lokale LLMs lieferten bei Rissen in 5 von 60 Durchläufen eine über dem Zufall liegende Prüfung, bei Kerzenflecken nie)">?</button></span></p><p class="vm">Ground Truth: Reale Daten · <a href="more.html#d-poc-ai-built-inspection-scored">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><img src="../../articles/assets/poc/poc_3d_sensor_modalities/story.en.gif" alt="Simulation von fünf 3-D-Messverfahren an einem Bauteil: materialspezifische Ausfälle" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png">Simulation von fünf 3-D-Messverfahren an einem Bauteil: materialspezifische Ausfälle</a></div><p>In dieser Simulation messen Modelle mehrerer Tiefenmessverfahren dasselbe Bauteil aus mattem, glänzendem metallischem, durchscheinendem und schwarzem Material. Formfehler wurden mit einem gemeinsamen Maßstab von 0,1 mm gezählt und mit der Maßtabelle verglichen. Die Auflösungen unterscheiden sich um Größenordnungen; zu lesen ist daher, wo jedes Verfahren versagt, nicht eine Rangliste.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_3d_sensor_modalities" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Simulation von fünf 3-D-Messverfahren an einem Bauteil: materialspezifische Ausfälle">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-3d-sensor-modalities">Details</a></p></div></div>

## Weitere Empfehlungen

<div class="vc"><a href="../../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_photoelasticity/01_polariscope.png"><img src="../../articles/assets/poc/poc_photoelasticity/story.en.gif" alt="Spannung in einer gedrückten Scheibe erscheint als Streifen (Photoelastizität, synthetisch)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4">Spannung in einer gedrückten Scheibe erscheint als Streifen (Photoelastizität, synthetisch)</a></div><p>Durch Polarisatoren betrachtet zeigt ein belasteter transparenter Kunststoff seine inneren Spannungen als Streifen. Die Spannung in einer gedrückten Scheibe wurde aus Polarisationsbildern rekonstruiert, selbst wo die Streifenordnung 0,5 überschreitet und die Phase umläuft. Die meisten Fehler nach der Abwicklung liegen an einer seit Langem bekannten Vorzeichenumkehr, nicht am Umlauf.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_photoelasticity" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Spannung in einer gedrückten Scheibe erscheint als Streifen (Photoelastizität, synthetisch)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-photoelasticity">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><img src="../../articles/assets/poc/poc_equipment_selection_map/story.en.gif" alt="Ausrüstungskarte: dieselben Fehler mit 60 Licht-, Kamera- und Objektivkombinationen (synthetischer Test)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png">Ausrüstungskarte: dieselben Fehler mit 60 Licht-, Kamera- und Objektivkombinationen (synthetischer Test)</a></div><p>Wir haben Ausrüstung für die Sichtprüfung vorab am selben Fehler getestet. Mit 60 Kombinationen aus Beleuchtung, Kameras und Objektiven wurde samt Streuung über Wiederholungen kartiert, wie kleine Fehler erkannt werden. Es handelt sich um einen synthetischen Test, nicht um die Leistung realer Geräte.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_equipment_selection_map" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Ausrüstungskarte: dieselben Fehler mit 60 Licht-, Kamera- und Objektivkombinationen (synthetischer Test)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-equipment-selection-map">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><img src="../../articles/assets/poc/poc_real_stereo_multiscanline/story.en.gif" alt="Disparität, Fläche und Kreislage aus echtem Stereo" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Reale Daten</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png">Disparität, Fläche und Kreislage aus echtem Stereo</a></div><p>Aus einem realen Stereobildpaar berechnen wir Disparität, Entfernung, Flächen und sogar die Lage eines Kreises. Das Ergebnis wird mit der von Middlebury 2014 bereitgestellten Ground-Truth-Disparität bewertet und mit OpenCV verglichen. Auf den bei beiden gültigen Pixeln sind die Verfahren etwa gleichwertig; der größte Teil des Abstands entsteht durch die jeweils ungültig gesetzten Pixel.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_stereo_multiscanline" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Disparität, Fläche und Kreislage aus echtem Stereo">?</button></span></p><p class="vm">Ground Truth: Reale Daten · <a href="more.html#d-poc-real-stereo-multiscanline">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_polarization_specular/01_raw_polarizer_mosaic.png"><img src="../../articles/assets/poc/poc_polarization_specular/story.en.gif" alt="Polarisation entfernt 90 % der Folienreflexe; bei diesem Licht genügt ein fester Filter (synthetisch)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png">Polarisation entfernt 90 % der Folienreflexe; bei diesem Licht genügt ein fester Filter (synthetisch)</a></div><p>Eine Kamera mit Polarisator auf jedem Pixel zerlegt ein Etikett hinter glänzender Folie in diffuse und Glanzanteile. Rund 90 % des Glanzes verschwinden, doch unter diesem Licht liest ein fester Polarisationsfilter den Druck besser. Erst bei breiterem Licht holt die Kamera auf; die Szene ist synthetisch und nicht mit realen Bildern abgeglichen.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_polarization_specular" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Polarisation entfernt 90 % der Folienreflexe; bei diesem Licht genügt ein fester Filter (synthetisch)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-polarization-specular">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_solar_el_inspection/15_real_cover.png"><img src="../../articles/assets/poc/poc_solar_el_inspection/15_real_cover.png" alt="Echte EL-Bilder von Solarzellen: Dunkelflächen unter Masken folgen dem Leistungsverlust, eine ganzflächige Abdunklung nicht" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Öffentliche Realdaten (Referenz: gemessene I-V-Kennlinie)</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png">Echte EL-Bilder von Solarzellen: Dunkelflächen unter Masken folgen dem Leistungsverlust, eine ganzflächige Abdunklung nicht</a></div><p>An öffentlichen EL-Bildern realer Zellen wurde die Rangfolge der dunklen Fläche mit dem Leistungsverlust aus I-V-Kurven verglichen. Die bei synthetischen Zellen wirksame Gitterunterteilung entfernte auch Randstreifenmasken, und eine neu abgestimmte Variante übertraf die mittlere Helligkeit allein nicht klar (Rangkorrelation 0,57). Wird die ganze Zelle dunkler, folgt keine Flächenzählung dem Verlust.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_solar_el_inspection" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Echte EL-Bilder von Solarzellen: Dunkelflächen unter Masken folgen dem Leistungsverlust, eine ganzflächige Abdunklung nicht">?</button></span></p><p class="vm">Ground Truth: Öffentliche Realdaten (Referenz: gemessene I-V-Kennlinie) · <a href="more.html#d-poc-solar-el-inspection">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_interferometry_step/01_surface_interferograms.png"><img src="../../articles/assets/poc/poc_interferometry_step/01_surface_interferograms.png" alt="Nanometerstufen per Weißlichtinterferometrie (synthetisch)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4">Nanometerstufen per Weißlichtinterferometrie (synthetisch)</a></div><p>An synthetisierten Scans wurde die Stufe zurückgemessen, die ein Weißlichtinterferometer aus dem maximalen Streifenkontrast abliest. Eine Einzelmessung streut mit einer Standardabweichung von mindestens 10,5 nm, und die im Mittel der Wiederholungen verbleibende Verzerrung geht im Rauschen unter. Bei zu grobem Scanabstand bleibt selbst ohne Rauschen ein Fehler.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_interferometry_step" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Nanometerstufen per Weißlichtinterferometrie (synthetisch)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-interferometry-step">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_tdi_linescan/01_tdi_stages_defects.png"><img src="../../articles/assets/poc/poc_tdi_linescan/story.en.gif" alt="TDI-Stufen heben schwache Fehler auf dunkler Linie hervor (synthetisch)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png">TDI-Stufen heben schwache Fehler auf dunkler Linie hervor (synthetisch)</a></div><p>Bewegte Folie oder Stahlbänder werden mit einem Zeilensensor abgebildet. Bei einem synthetischen Stahlband mit eingesetzten schwachen Fehlern und einem typischen Sensormodell traten im Rauschen verborgene Fehler nach dem Stapeln von 64 Belichtungsstufen auf einer dunklen Linie hervor. Laufen Transport und Aufnahme auseinander, verschmiert das gestapelte Bild.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_tdi_linescan" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: TDI-Stufen heben schwache Fehler auf dunkler Linie hervor (synthetisch)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-tdi-linescan">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png"><img src="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png" alt="Der Lichtkegel entscheidet, ob Dellen und Kratzer sichtbar sind (synthetisch)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png">Der Lichtkegel entscheidet, ob Dellen und Kratzer sichtbar sind (synthetisch)</a></div><p>Bei nahezu spiegelndem Metall können Breite und Achse jedes Lichtkegels flache Dellen und Haarkratzer zeigen oder verbergen. In einer synthetischen Anordnung mit gleichförmigen Kegeln verbarg ein Kegelhalbwinkel von 4° die Haarlinien und ließ nur den Kratzer dunkel. Dies ist die Physik hinter der Ausrüstungskarte und noch nicht mit realen Fotos abgeglichen.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_illumination_cone_vs_na" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Der Lichtkegel entscheidet, ob Dellen und Kratzer sichtbar sind (synthetisch)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-illumination-cone-vs-na">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4"><img src="../thumbs/poc_real_defect_floor.jpg" alt="Trotz angeglichenem Rauschen ist die Nachweisgrenze für schwache Fehler auf realen Hintergründen 2,03-3,47-mal schlechter" loading="lazy" width="260" height="260"><b>&#9654;</b><i class="vtb">Ground Truth: Realer Hintergrund</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4">Trotz angeglichenem Rauschen ist die Nachweisgrenze für schwache Fehler auf realen Hintergründen 2,03-3,47-mal schlechter</a></div><p>Prüfteams schätzen oft an einem synthetischen Bild aus flachem Feld und Rauschen, wie schwache Fehler sie erkennen können. Bei angeglichenem Rauschen erhöhte jeder reale Hintergrund die Nachweisgrenze auf mindestens das 2,03-Fache der synthetischen. Bestimmt wurde die Grenze nicht vom Rauschen, sondern von Hintergrundstrukturen wie Mörtelfugen.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_defect_floor" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Trotz angeglichenem Rauschen ist die Nachweisgrenze für schwache Fehler auf realen Hintergründen 2,03-3,47-mal schlechter">?</button></span></p><p class="vm">Ground Truth: Realer Hintergrund · <a href="more.html#d-poc-real-defect-floor">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_mixed_case_depalletizing/01_overview_same_pattern.png"><img src="../../articles/assets/poc/poc_mixed_case_depalletizing/story.en.gif" alt="Gemischte Kartons: Tiefenstufe, V-Nut oder Farbrille (Simulation)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4">Gemischte Kartons: Tiefenstufe, V-Nut oder Farbrille (Simulation)</a></div><p>In simulierten Szenen werden ähnlich aussehende Kartons anhand von Tiefen- und Farbdaten von oben unterschieden und anschließend abgeladen. Eine Tiefenstufe trennt keinen; ob Tiefenmulden oder dunkle Farblinien gewinnen, wechselt über 28 Ausführungen der Klappnaht. Bei identischem Aufdruck begünstigen tiefe Nuten die Farbe; nur breite, ungeklebte Schnitte über flachen Nuten begünstigen die Tiefe.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_mixed_case_depalletizing" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Gemischte Kartons: Tiefenstufe, V-Nut oder Farbrille (Simulation)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-mixed-case-depalletizing">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_tem_ctf_thon_rings/02_thon_rings_four_defoci.png"><img src="../../articles/assets/poc/poc_tem_ctf_thon_rings/story.en.gif" alt="Defokus aus echten TEM-Bildern, bis auf 0,21 % an den Werten der Autoren" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Reale Daten (Referenz: CTFFIND3-Schätzung der Autoren)</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png">Defokus aus echten TEM-Bildern, bis auf 0,21 % an den Werten der Autoren</a></div><p>In einem Transmissionselektronenmikroskop kehrt Defokus das Vorzeichen feiner Details zwischen hell und dunkel um. Die Schätzung des Defokus aus öffentlichen realen Mikrografien stimmte bis auf 0,21 % mit der Software der Autoren überein. Material- und Halbleiter-TEM lesen den Fokus aus denselben konzentrischen Ringen, getestet wurden jedoch nur öffentliche biologische Daten.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_tem_ctf_thon_rings" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Defokus aus echten TEM-Bildern, bis auf 0,21 % an den Werten der Autoren">?</button></span></p><p class="vm">Ground Truth: Reale Daten (Referenz: CTFFIND3-Schätzung der Autoren) · <a href="more.html#d-poc-tem-ctf-thon-rings">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><img src="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/story.en.gif" alt="Hohlräume in der Bondfläche über die Phase des Ultraschallechos finden (Simulation)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png">Hohlräume in der Bondfläche über die Phase des Ultraschallechos finden (Simulation)</a></div><p>Diese Simulation sucht mit einem akustischen Rastermikroskop nach kleinen Hohlräumen in der Bondfläche gestapelter Chips. Hohlräume ab 16 um erschienen im Echophasenbild invertiert und hell. Im Helligkeitsbild verbergen sich viele kleine Hohlräume unter guten Pixeln.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_sam_hybrid_bonding_voids" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Hohlräume in der Bondfläche über die Phase des Ultraschallechos finden (Simulation)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-sam-hybrid-bonding-voids">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_lidar_terrain_change/01_geometry.png"><img src="../../articles/assets/poc/poc_lidar_terrain_change/story.en.gif" alt="Airborne-LiDAR zweier Jahre: ohne Offset-Abzug wirkt alles abgetragen" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Reale Daten</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png">Airborne-LiDAR zweier Jahre: ohne Offset-Abzug wirkt alles abgetragen</a></div><p>Beim Subtrahieren öffentlicher Airborne-LiDAR-Daten desselben Parks aus zwei Jahren wirkt das ganze Gebiet abgesunken, als wäre es abgetragen worden. Nach Ausrichtung des Versatzes von 0,183 m auf flachem Boden bleibt nur die Änderung am Gebäude. An einem synthetischen Hang, wo die Änderung einen großen Teil der Szene bedeckt, absorbiert die Ausrichtung die Änderung und das Volumen bricht zusammen.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_lidar_terrain_change" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Airborne-LiDAR zweier Jahre: ohne Offset-Abzug wirkt alles abgetragen">?</button></span></p><p class="vm">Ground Truth: Reale Daten · <a href="more.html#d-poc-lidar-terrain-change">Details</a></p></div></div>

<div class="vc"><a href="../../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_moire_alignment/02_one_nm_steps.png"><img src="../../articles/assets/poc/poc_moire_alignment/story.en.gif" alt="Zwei unsichtbare Gitter: Moiré-Streifen zeigen Nanometer-Versatz (synthetisch)" loading="lazy" width="260" height="260"></picture><i class="vtb">Ground Truth: Synthetisch</i></a><div class="vt"><div class="vh"><a href="../../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png">Zwei unsichtbare Gitter: Moiré-Streifen zeigen Nanometer-Versatz (synthetisch)</a></div><p>In der Lithografie müssen Maske und Wafer nanometergenau überlagert werden. Überlagerte Gitter, die für die Kamera zu fein sind, erzeugen Streifen; bei ausschließlich weißem Rauschen las ein synthetischer Test Nanometerschritte mit einem Fehler von 0,08 nm. Die reale Ausrichtungsgenauigkeit ist viel gröber und wird von systematischen Fehlern wie Markenasymmetrie und Abstand bestimmt, die im Test fehlen.<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_moire_alignment" title="Eine KI zu diesem Exponat fragen" aria-label="Eine KI zu diesem Exponat fragen: Zwei unsichtbare Gitter: Moiré-Streifen zeigen Nanometer-Versatz (synthetisch)">?</button></span></p><p class="vm">Ground Truth: Synthetisch · <a href="more.html#d-poc-moire-alignment">Details</a></p></div></div>

## Artikelserien (englische Artikel auf Qiita)

<div class="vser">
<a href="https://qiita.com/furuse-kazufumi/items/8a8f23e53b19ee8cdc10"><img src="../thumbs/series_museum.gif" alt="Ein Messmuseum auf Papier" loading="lazy" width="480" height="270"><strong>Ein Messmuseum auf Papier</strong><span>PoCs mit selbst gesetzter Ground Truth</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/a82bf9f341cc4f04ca75"><img src="../thumbs/series_table_tennis.gif" alt="Tischtennis" loading="lazy" width="480" height="270"><strong>Tischtennis</strong><span>Absprung und Reibung aus Video</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/05de90f4d316cd7c681c"><img src="../thumbs/series_driving.gif" alt="Autonomes Fahren" loading="lazy" width="480" height="270"><strong>Autonomes Fahren</strong><span>Bewertet mit Sätzen und Zweitimplementierungen</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/638f0b0aa7865e17c67c"><img src="../thumbs/series_connectome.gif" alt="Konnektom (Gehirnverdrahtung)" loading="lazy" width="480" height="270"><strong>Konnektom (Gehirnverdrahtung)</strong><span>Ein Fliegen-Sehmodell im Körper, gemessen</span></a>
<a href="https://qiita.com/furuse-kazufumi/items/569720dbae0c6471c96e"><img src="../thumbs/series_humanoid.gif" alt="Humanoiden-Sportfest" loading="lazy" width="480" height="270"><strong>Humanoiden-Sportfest</strong><span>Ein Sportfest daheim, Schiedsrichter ist die Bildverarbeitung</span></a>
</div>

Siehe auch die [Zusatzseite: weitere PoCs](more.md).

<details markdown="1">
<summary><b>Ausprobieren</b> (Python 3.11)</summary>

```
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
pip install -e ".[opencv]"
python examples/poc_focus_stacking.py
```

Der Fokus-Stacking-PoC läuft etwa 20 Sekunden und gibt seine Zahlen gegen Ground Truth sowie `PASS` aus. Abbildungen landen in `out/figures/poc_focus_stacking/`.

</details>

<details markdown="1">
<summary><b>Links</b></summary>

- [GitHub (Quellcode)](https://github.com/furuse-kazufumi/fullseye)
- [Galerie (alle Abbildungen)](../../GALLERY.en.md)
- [Operatoren finden / aus einer KI nutzen (RAG)](../../AI_RAG_GUIDE.de.md) · [Über MCP nutzen](../../MCP.md) _(ja)_
- [Dokumentationsindex](../../README.de.md)

</details>

<details markdown="1">
<summary><b>Paper</b></summary>

- **Titel**: Fullseye：型付き演算子と物理シミュレーションに基づく画像検査・三次元計測基盤 _(ja)_ (eine Plattform für Bildprüfung und 3-D-Messung auf Basis typisierter Operatoren und Physiksimulation)
- **Autor**: Kazufumi Furuse (unabhängiger Forscher)
- **Veranstaltung**: ViEW2026, Workshop zur praktischen Anwendung von Bildverarbeitung
- **Paper-PDF**: [日本語](../paper/101.pdf) · [English](../paper/101_en.pdf) · [简体中文](../paper/101_zh.pdf)
- [Poster (9 Blätter auf einer Seite, PDF)](../poster/fullseye_view2026_poster_ja.pdf) · [Bild](../poster/fullseye_view2026_poster_ja.png) _(ja)_

**Zusammenfassung (aus dem Japanischen übersetzt)**: Wir stellen Fullseye vor, eine Open-Source-Plattform, die Verarbeitungen für Bildprüfung und 3-D-Messung als Ketten von Operatoren mit deklarierten Ein- und Ausgabedatentypen aufbaut, sie quantitativ gegen eine durch Physik- und Abbildungssimulation erzeugte Ground Truth bewertet und Ablauf, Bewertung und Fehlerbedingungen zur Wiederverwendung festhält. Sie besteht aus rund 3,000 typisierten Operatoren, einer Prüfung, die Typfehler vor der Ausführung ablehnt, einer mehrsprachigen Operatorsuche (RAG) und über 200 Machbarkeitsprogrammen mit Ground Truth. Berichtet werden die quantitative Bewertung repräsentativer Beispiele und die Unterscheidung zwischen synthetischer, gemessener und Hardware-Validierung.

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

<details class="vask" id="vask" data-prompt="Wie kann ich die folgende Aufgabe mit der Bildverarbeitungsbibliothek Fullseye (https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye) angehen?&#10;Aufgabe: {q}&#10;&#10;Lies den Anwendungsindex https://furuse.work/CAPABILITIES.en.html und den Operatorindex https://furuse.work/ops/INDEX.de.html und antworte nur auf dieser Grundlage: (1) welche Operatoren in welcher Reihenfolge, (2) Grenzen und Hinweise, (3) die URLs der verwendeten Seiten. Wenn die Dokumentation etwas nicht abdeckt, sag das; erfinde keine Operatornamen. Antworte auf Deutsch. Wenn du diese Seiten nicht öffnen kannst und unten keine Kopie des Index steht, rate nicht, sondern sag, dass du sie nicht lesen kannst." data-empty="Bitte zuerst die Aufgabe beschreiben." data-copied="Frage kopiert. Falls sie im geöffneten Assistenten nicht erscheint oder er die Seiten nicht lesen kann, bitte einfügen." data-failed="Kopieren nicht möglich. Bitte den Text unten markieren und kopieren." data-poc-prompt="Ich habe eine Frage zum Exponat „{label}“ der Bildverarbeitungsbibliothek Fullseye (https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye).&#10;Frage: {q}&#10;&#10;Unten steht die projekteigene Beschreibung dieses Exponats aus dem Exponatverzeichnis (englisch, Volltext: {url}).&#10;---&#10;{note}&#10;---&#10;Antworte nur auf Grundlage dieser Beschreibung und der darin verlinkten Seiten. Wenn etwas nicht in der Beschreibung steht, sag das; erfinde keine Zahlen oder Operatornamen. Erkläre es für Nichtfachleute verständlich und antworte auf Deutsch." data-poc-q="Was macht dieses Exponat und was zeigt es? Bitte auch die Grenzen erklären." data-poc-ph="Beispiel: Wo liegen die Grenzen dieser Methode? Funktioniert sie bei anderen Materialien?" data-poc-none="(die vollständige Beschreibung steht unter der URL oben)" data-index="Unten steht eine Kopie des Anwendungsindex (englisch, eine Zeile pro Fähigkeit: Operatoren in Reihenfolge / Beispielskripte). Wenn du die URLs oben nicht öffnen kannst, antworte nur auf Grundlage dieser Kopie." data-poc-cut="(Die Beschreibung ist hier abgeschnitten; der Rest steht im Volltext unter der URL oben.)" data-wait="Die Beschreibung wird geladen. Bitte kurz warten und erneut drücken." data-nonote="Die Beschreibung konnte nicht geladen werden. Die Frage enthält nur ihre URL." data-unknown="Zu diesem Exponat wurde keine Beschreibung gefunden. Sie können stattdessen Ihre eigene Aufgabe beschreiben.">
<summary title="Eine KI fragen" aria-label="Eine KI fragen"><svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true" focusable="false"><circle cx="24" cy="24" r="24" fill="#0D2039"/><circle cx="24" cy="24" r="20" fill="none" stroke="#14B8A6" stroke-width="5"/><circle cx="24" cy="24" r="14.2" fill="none" stroke="#F5A524" stroke-width="3.2"/><circle cx="24" cy="24" r="10.6" fill="#FFF3D6"/><text x="24" y="30.4" text-anchor="middle" font-family="Segoe UI,Helvetica Neue,Arial,sans-serif" font-size="18" font-weight="700" fill="#0D2039">?</text></svg></summary>
<div class="vask-p">
<p><b>Eine KI fragen</b></p>
<p id="vask-lead">Beschreiben Sie die Prüfung oder Messung, die Sie brauchen. Ihr eigener KI-Assistent (Perplexity, ChatGPT o. Ä.) liest die Fullseye-Dokumentation und schlägt eine Operatorkette vor.</p>
<p id="vask-poc" class="vask-c" hidden><button type="button" id="vask-poc-x" title="Exponat abwählen" aria-label="Exponat abwählen">&#215;</button><b id="vask-poc-name"></b><br><span id="vask-poc-lead">Fragen Sie Ihren eigenen KI-Assistenten zu diesem Exponat. Bleibt das Feld leer, wird nach einem Überblick gefragt.</span></p>
<textarea id="vask-q" rows="3" maxlength="300" placeholder="Beispiel: feine Kratzer auf einem glänzenden Metallteil finden" aria-label="Ihre Aufgabe"></textarea>
<p class="vask-k" id="vask-ai-label">Welche KI fragen</p>
<div class="vask-s" role="radiogroup" aria-labelledby="vask-ai-label"><label><input type="radio" name="vask-ai" value="pplx" checked> Perplexity</label><label><input type="radio" name="vask-ai" value="gpt"> ChatGPT</label><label><input type="radio" name="vask-ai" value="claude"> Claude</label></div>
<div class="vask-b"><a id="vask-go" href="https://www.perplexity.ai/" target="_blank" rel="noopener">Fragen</a><button type="button" id="vask-copy">Frage kopieren</button></div>
<p id="vask-msg" class="vask-m" role="status" aria-live="polite"></p>
<textarea id="vask-out" rows="4" readonly hidden aria-label="Frage kopieren"></textarea>
<p class="vask-n">Ihre Eingabe geht beim Klick an den gewählten KI-Dienst (nicht an diese Website). Bitte die Antwort anhand der Dokumentation prüfen.</p>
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
