---
title: "Erste Schritte (in 5 Minuten startklar)"
description: "Installieren Sie Fullseye und führen Sie in fünf Minuten Ihren ersten Operator aus."
lang: de
---
<!-- i18n-source-sha: 53a54cb511c8 -->
# Erste Schritte (in 5 Minuten startklar)

<!-- i18n-switcher -->
[日本語](./GETTING_STARTED.md) · [English](./GETTING_STARTED.en.md) · [简体中文](./GETTING_STARTED.zh.md) · [繁體中文](./GETTING_STARTED.tw.md) · [한국어](./GETTING_STARTED.ko.md) · **Deutsch** · [हिन्दी](./GETTING_STARTED.hi.md)


## Welcher Einstieg passt zu Ihnen (3 Einstiegspunkte)

Fullseye ist breit angelegt — wenn man nicht zuerst entscheidet, "was man als Erstes öffnet", bleibt man stecken.
Was hier aufgeführt ist, sind keine neu geschriebenen Demos, sondern **Beispiele, die bereits jedes Mal von einem Gate
ausgeführt werden** (schlägt eines fehl, wird die CI rot).

| Einstieg | Zielgruppe | 5 Min: erst mal laufen lassen | 30 Min: dem Inneren folgen | Halber Tag: mit eigenen Daten |
|---|---|---|---|---|
| **Erklärbare Sichtprüfung** | Prüfung · Qualitätssicherung | `python -m examples.poc_solder_fillet_aoi` — AOI für Lötstellen (Fillet) | `python -m examples.poc_fabric_defect` — verpasste und falsche Treffer getrennt gezählt | [CAPABILITIES.md](CAPABILITIES.md), Abschnitt "Finden" → in Studio mit eigenen Bildern |
| **3-D für Robotik** | Robotik · 3-D-Messung | `python -m examples.perception_pipeline` — Stereo → Tiefe → Punktwolke → Begehbarkeit | `python -m examples.grasp_pose` — Punktwolke auf ein Modell ausgerichtet, 6-DoF-Pose und Greifrichtung | [EXAMPLES_3D.md](EXAMPLES_3D.md) → eigene Punktwolken/Meshes einspeisen |
| **Physikbasierte zerstörungsfreie Prüfung** | Röntgen · Optik · Messtechnik | `python -m examples.ct_reconstruction` — Projektion → Rekonstruktion → Abmessung in mm und Fehleranzahl | `python -m examples.poc_ct_void_morphology` — warum eine einzelne Pass/Fail-Zahl blind für die Form ist | [CAPABILITIES.md](CAPABILITIES.md), Abschnitt "Formgebung" → mit eigenen Volumendaten |

Die `python -m examples.<name>`-Befehle funktionieren nach der PyPI-Installation aus jedem Arbeitsverzeichnis. Bei einem Clone führen Sie den entsprechenden Befehl `py -3.11 examples/<name>.py` aus dem Clone-Stammverzeichnis aus.

Die Beispiele prüfen ihre Ergebnisse anhand synthetischer Szenen oder bekannter Maße. Einige PoCs geben auch einen Vergleichswert aus. [MATURITY.md](MATURITY.md) hält fest, welche Prüfungen laufen und wo sie reale Daten nutzen.
Mit der Umgebungsvariable `FULLSEYE_FIGURES=off` werden Zahlen ohne Abbildungen ausgegeben.

---

Dies ist die Anleitung, um Fullseye (Arbeitsname imgevolve) auf dem kürzesten Weg zum Laufen zu bringen. In der
Reihenfolge **Installation → erste Pipeline bauen → ausführen → Ergebnis ansehen** geht es einen Weg ohne
Stolperfallen. Eine ausführlichere Einrichtung findet sich in [INSTALL.md](INSTALL.de.md), sämtliche Funktionen von
Studio in [STUDIO_GUIDE.md](STUDIO_GUIDE.de.md), die Ausführung aus eigenem Code in [ENGINE.md](ENGINE.de.md).

Fullseye ist eine **Bildverarbeitungs-Operatorbibliothek, die numpy-Arrays als Ein- und Ausgabe verwendet**, auf der
eine **visuelle Pipeline-Entwurfsumgebung im Stil von HDevelop (Fullseye Studio)** sowie eine
**Ausführungs-Laufzeitumgebung (FullseyeEngine)** aufsetzen. In der Sprache von HALCON/HDevelop entspricht das dem
zweistufigen Aufbau "in HDevelop den Ablauf entwerfen, in HDevEngine aus der eigenen Anwendung heraus aufrufen" —
unverändert mit Python + numpy nachgebildet.

---

## 1. Installation (1 Minute)

Voraussetzung: **Python 3.11** (unter Windows `py -3.11`, unter Linux `python3.11`).

```powershell
py -3.11 -m pip install fullseye
python -m fullseye --version
```

Die Kern-API läuft mit **numpy und scipy**. Ein normales `pip install fullseye` installiert zusätzlich
PySide6-Essentials für Studio, Pillow für Bild-I/O, scikit-image und weitere Pakete (die direkten Abhängigkeiten stehen
unter `dependencies` in `pyproject.toml`). Nur schwerere Backends wie OpenCV, PyWavelets und mahotas / SimpleITK sind
optional; fehlen sie, werden lediglich die für dieses Backend spezifischen Operatoren deaktiviert (graceful degradation).

```powershell
py -3.11 -m pip install "fullseye[opencv]" # OpenCV-exklusive Bild-API und cv_*-Operatoren
python -m studio                           # Studio startet nach der Standardinstallation
```

Die Liste der Extras samt Bedeutung ist in [INSTALL.md](INSTALL.de.md) zusammengefasst. `gui` und `pil` sind leere
Kompatibilitätsaliase für bestehende Installationsbefehle.

Die nächsten Schritte lassen sich auch im Terminal lesen. `fullseye guide` gibt die ersten Schritte (Studio, einen
Operator finden, eine Pipeline auf dem eigenen Bild, MCP, die Dokumentationssuche, `fullseye doctor`) auf Englisch oder
Japanisch aus (`--lang en` / `--lang ja`); `fullseye guide --for-llm` gibt dieselben Schritte als Markdown für einen
KI-Agenten aus. `fullseye guide --mcp-config <client>` gibt den Servereintrag für einen MCP-Client aus (`<client>` =
`generic` / `qwen` / `claude` / `gemini` / `cursor` / `vscode` / `copilot-cli` / `codex`; TOML für `codex`, sonst JSON).
Liegt der Befehl nicht im `PATH`, verwenden Sie `python -m fullseye guide`. `fullseye` ohne Argumente gibt nur eine
kurze Seite aus, die zeigt, wo man anfängt.

Falls der MCP-Server das über `PYTHONPATH` ausgewählte Paket ablehnt, gibt der Guide einen Hinweis auf stderr aus. Installieren Sie mit demselben Python wie unten beschrieben aus dem Quellcode oder installieren Sie ein Wheel, bevor Sie die Konfiguration verwenden.

Wer Fullseye entwickelt, klont das Repository und verwendet eine bearbeitbare Installation:

```powershell
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
py -3.11 -m pip install -e .
```

> Man kann es auch ohne Installation ausprobieren. Setzen Sie das Repository-Wurzelverzeichnis
> (`<path-to-fullseye>`) als Arbeitsverzeichnis und tragen Sie diesen Pfad in die Umgebungsvariable `PYTHONPATH`
> ein — dann funktioniert `import fullseye`. Die Befehle `fullseye` / `fullseye-studio` (Konsolen-Skripte) stehen
> allerdings erst nach einem Durchlauf von `pip install -e .` zur Verfügung.

---

### Codebeispiele in Windows PowerShell ausführen

Beim direkten Einfügen eines mehrzeiligen Python-Blocks in PowerShell kann die Shell die Anführungszeichen verarbeiten. Verwenden Sie eine der folgenden zuverlässigen Formen.

```powershell
# Am zuverlässigsten: das Beispiel als first_run.py speichern
py -3.11 first_run.py

# Ohne Datei: einen Here-String an die Standardeingabe von Python übergeben
@'
import fullseye
print(fullseye.op_names()[:3])
'@ | python -
```

## 2. Zunächst einen einzelnen Operator ausführen (Python)

```python
import fullseye, numpy as np

frame = np.clip(np.random.default_rng(0).random((64, 64)), 0, 1)   # gray H×W in [0,1]

edges = fullseye.apply(frame, "sobel_amp")     # image → image (Gradientenstärke)
seg   = fullseye.apply(frame, "otsu")          # image → region (0/1-Binärbild)
n     = fullseye.apply(seg,   "count_obj")     # region → feature (Objektanzahl = Python float)
print(n)                                       # z. B.: 25.0
```

> **Die Argumentreihenfolge lautet `apply(image, name, a, b)`** — das erste Argument ist das Array, das zweite der
> Operatorname. Vertauscht man sie, bricht der Aufruf ab 0.1.9 mit `TypeError: ... arguments look swapped` ab
> (bis einschließlich 0.1.8 erschien stattdessen der unzusammenhängende numpy-Fehler
> "truth value of an array is ambiguous").
> `a`/`b` müssen endliche Werte im Bereich 0..1 sein. Strings, `None` und NaN lösen sofort `TypeError`/`ValueError`
> aus; Werte außerhalb des Bereichs werden abgeschnitten und im Verzeichnis protokolliert.

- `apply(image, name, a=0.5, b=0.5)` wendet **einen einzelnen Operator** an. `name` wird sowohl als
  **Operatorname** (z. B. `gaussian`) als auch als **HALCON-Alias** (z. B. `gauss_filter`) aufgelöst.
- `a` und `b` sind die **zwei Regler (0,0 bis 1,0)**, die jeder Operator besitzt. Ihre Bedeutung unterscheidet sich
  je nach Operator (Radius, Schwellwert, σ usw.).
- Die Ausgabe-Datenart wird vom Operator bestimmt: `image` (Graustufen) / `region` (binär) /
  `feature` (skalarer float) / `color` (RGB) / `contour` (XLD) / `volume` (3D).
- **Was bei einem Fehler passiert** (seit 2026-09-03): Mit der Voreinstellung `on_error="fallback"` liefert ein
  intern fehlgeschlagener Operator einen zum Typ passenden, unschädlichen Wert zurück (bei Bildern z. B. eine Kopie
  der Eingabe), und es erscheint **pro Operator nur einmal** die Warnung `FullseyeFallbackWarning`. Was wie oft in
  einen Fallback gelaufen ist, lässt sich mit `fullseye.fallbacks()` / `fullseye.fallback_counts()` einsehen. Wird
  `on_error="raise"` übergeben (oder die Umgebungsvariable `FULLSEYE_ON_ERROR=raise` gesetzt), gilt **fail-closed**:
  die tatsächliche Ausnahme des Operators, Verstöße gegen den dtype-Vertrag (Integer-/Bool-Bilder) und Fehler des
  GPU-Kernels werden unverändert weitergereicht. **Eine unpassende Datenart wird nur teilweise erkannt** (übergibt man
  z. B. ein RGB-Bild `(H,W,3)` an einen 2-D-Operator, wird es als Volumen behandelt — auch mit `raise` gibt es keine
  Ausnahme; siehe `docs/KNOWN_ISSUES.md` #32-4). Für CI und Validierung wird `raise` empfohlen.
Bei Integerbildern gilt:

| Eingabe | Standard `on_error="fallback"` | Validierung `on_error="raise"` |
|---|---|---|
| `uint8` / `uint16` / `bool` | in float64 `[0,1]` umwandeln, fortfahren und in Warnung/Verzeichnis protokollieren | an der Grenze ablehnen; z. B. `fullseye.apply(img, "gaussian", on_error="raise")` |
| float64 `[0,1]` | unverändert ausführen | unverändert ausführen |

`examples/quickstart.py` führt zuerst die API-Phasen aus. Ein Wheel enthält die checkout-only-
Skripte `baseline.py` / `evolve.py` / `codegen.py` / `difftest.py` nicht; daher gibt es
`checkout-only stages skipped` aus und beendet sich nach den API-Phasen erfolgreich. Ein Checkout führt alle vier Phasen aus.

- **Operatoren mit mehreren Eingaben** (`add_image` / `union2` usw., in `list_ops()` an `tier == "nary"` erkennbar)
  erhalten die Eingaben **als Liste**: `fullseye.apply([img1, img2], "add_image")`.
- **Template-Matching** (`ncc_locate` / `shape_locate`) übergibt das zu suchende Bild über `template=`:
  `corr, row, col = fullseye.apply(img, "ncc_locate", template=patch)` (die zurückgegebenen row/col sind das
  **Zentrum** der Trefferposition). Ohne Template liefert es `[0, 0, 0]` als "kein Treffer".

Welche Operatoren es gibt, lässt sich so herausfinden:

```python
fullseye.op_names()                 # alle registrierten Operatornamen
fullseye.list_ops(search="edge")    # Teilstring-Suche über Name / HALCON-Name / Kategorie
fullseye.list_ops(data_kind="region")  # nach der Eingabe-Datenart filtern
fullseye.categories()               # Liste der Kategorien
```

Aufrufe mit `sort=` funktionieren weiterhin und geben einen Hinweis zur veralteten Schreibweise aus. Verwenden Sie in neuem Code `data_kind=`.

---

## 3. Eine Pipeline aufbauen (mehrere Operatoren verketten)

Mehrere Operatoren nacheinander zu durchlaufen ergibt eine "Pipeline". Das Array wird durch jede Stufe
hindurchgereicht, das Endergebnis wird zurückgegeben.

```python
# Alle Stufen verwenden dieselben a, b (dieselbe Form wie in der CLI)
out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])

# Wenn jede Stufe eigene Regler haben soll (mit Tupeln (name, a, b) angeben)
out = fullseye.run_pipeline(frame, [("gaussian", 0.3, 0.5), ("otsu", 0.4, 0.5)])
```

Das ist "Smoothing (Glättung) → Kantenstärke → Otsu-Binarisierung", ein typisches Beispiel dafür, wie aus einem
Bild eine binäre Kantenkarte erzeugt wird. Mit `recipes.names()` lassen sich die mitgelieferten Rezepte auflisten.

```python
import recipes
recipes.names()                                   # Liste der Rezeptnamen
stages = recipes.stages("Edge — Sobel + Otsu")    # [(op, a, b), ...]
out = fullseye.run_pipeline(frame, stages)
```

---

## 4. Visuell aufbauen (Fullseye Studio)

Ohne eine Zeile Code zu schreiben: Operatoren suchen und anordnen, Regler per Schieberegler drehen, Stufe für Stufe
ausführen und die Zwischenergebnisse direkt betrachten. Studio gehört zur Standardinstallation. Beim ersten
interaktiven `fullseye`- oder `fullseye-studio`-Aufruf wird es einmalig im Windows-Startmenü oder Linux-App-Menü
registriert; `FULLSEYE_NO_SHORTCUTS=1` oder `shortcuts/auto_register=false` in den Studio-Einstellungen verhindert dies.

```powershell
python -m studio            # installiertes Modul; funktioniert in jedem Arbeitsordner
```

Der Aufbau besteht aus 3 Bereichen.

- **Links (Operators)**: Operatoren nach Kategorie / Suche eingrenzen, **per Doppelklick einfügen**
  (Edit ▸ Focus operator search = **Strg+F** springt ins Suchfeld). Beispielpipelines lassen sich ebenfalls von hier
  laden. **Insert (＋) funktioniert wie das Operatorfenster in HDevelop**: Beim Hinzufügen einer Stufe zur Pipeline
  wird gleichzeitig an der Cursorposition im Program-Fenster eine Zeile `op (a, b)` geschrieben (Werte in der vollen
  Genauigkeit von `repr`. Gibt es im Program-Fenster noch nicht angewendete manuelle Änderungen, wird nur diese Zeile
  eingefügt; erst Apply übernimmt sie).
- **Mitte (Pipeline)**: Liste der angeordneten Stufen. Reihenfolge per Drag & Drop oder mit Strg+↑/↓ ändern, an der
  ausgewählten Stufe die **Regler a / b** einstellen. Die Regler liegen stets im Bereich 0..1, doch **bei
  Operatoren mit eigener Anzeigespezifikation (`param_specs.py`) lässt sich in der realen Einheit arbeiten** —
  bei `gaussian` etwa σ in px (Schieberegler + Spinbox mit Einheit), bei `median` die Kerngröße als 3/5/7/9-Auswahl,
  bei `reg_erode` die Anzahl der Iterationen als Ganzzahl-Spinbox, beim b-Parameter von `aug_barrel` als
  "pincushion"-Kontrollkästchen. Die Spinbox am rechten Rand zeigt immer den Rohwert 0..1 (für exakte Eingaben). Die
  Spezifikationen wurden von Hand aus den Umrechnungsformeln in ops.py (z. B. `0,3 + 2,7·a`) abgeleitet und werden
  per Test gegen die Implementierung geprüft (`tests/test_studio_params.py`). Operatoren ohne Spezifikation
  behalten wie bisher die zwei 0..1-Schieberegler. Auch die Stufenliste wird in der Anzeigeeinheit geschrieben
  (`gaussian (blur σ=1.08 px, b=–)`). Mit **Reset (Pos1) → Step (Strg+→) → Run all (Strg+Enter)** lässt sich Stufe
  für Stufe oder in einem Zug ausführen.
- **Rechts (Image / Perception / Analysis)**: Ergebnisbild mit Zoom/Pan, Histogramm, Inspector (Prüfung von
  image-/region-/feature-Werten), das Wahrnehmungspanel aus v14 (optischer Fluss / Stereo-Tiefe usw.). **Rechtsklick
  in der Bildansicht** öffnet Fit / 1:1 / Zoom / Save result / Save view as shown / Copy / Display mode /
  3D surface (dieselben Aktionen wie im Menü). Zusätzlich geöffnete Grafikfenster besitzen ebenfalls eine kleine
  Leiste mit Fit·1:1·±·Save und dasselbe Rechtsklickmenü; der 3-D-Viewer (Strg+4) bietet per Rechtsklick
  Reset view / Wechsel in die Ich-Perspektive (perspektivisch) / Wireframe / Save screenshot.

Die aufgebaute Pipeline lässt sich mit **Export (Strg+E)** als `--ops`-String oder als Python-Code exportieren und
mit **Save pipeline (Strg+Umschalt+S)** als JSON speichern. Sämtliche Funktionen und Tastenkürzel finden sich in
[STUDIO_GUIDE.md](STUDIO_GUIDE.de.md); in der Anwendung zeigt **Strg+F1** die Tastenkürzel und **F1** die Hilfe zum ausgewählten op.

---

## 5. Eine gespeicherte Pipeline ausführen (CLI / Code)

Das in Studio per `Save pipeline` erzeugte JSON (oder ein `--ops`-String) lässt sich unverändert auf eine Datei
anwenden. Das ist der zu HDevEngine äquivalente Weg, "das Entworfene auszuführen, ohne es neu zu schreiben".

Führen Sie das Beispiel in einem leeren Arbeitsordner aus. Speichern Sie `frame` aus dem ersten Python-Beispiel als Eingabebild und die Pipeline aus Python als JSON.

```python
eng = fullseye.FullseyeEngine.from_ops("gaussian,sobel_amp,otsu")
eng.save("edge.json")
fullseye.write_image("in.png", frame)
```

```powershell
# I/O und Stufen des gespeicherten JSON prüfen (Strukturprüfung ohne Bild)
python -m fullseye run edge.json --describe

# Auf ein Bild anwenden und das Ergebnis speichern
python -m fullseye run edge.json in.png --out result.png

# Ergebnisse stufenweise speichern (step_00.png, step_01.png, ...)
python -m fullseye run edge.json in.png --stepwise --out step.png

# Die Pipeline als eigenständige Python-Funktion exportieren
python -m fullseye run "gaussian,sobel_amp,otsu" --to-python
```

Zur Ausführung aus Code wird `FullseyeEngine` verwendet (Details in [ENGINE.md](ENGINE.de.md)).

```python
import fullseye
eng = fullseye.FullseyeEngine.load("edge.json")     # or .from_ops("gaussian,sobel_amp,otsu")
print(eng.input_kind(), "->", eng.output_kind())    # image -> region
out = eng.run(frame)                                # numpy in, numpy out
steps = eng.run_stepwise(frame)                     # Zwischenergebnisse jeder Stufe (Liste)
```

---

## 6. Einzeln per CLI anwenden

Wenn man Bilddateien direkt bearbeiten möchte, ist die CLI die bequemste Wahl (für Bild-I/O werden OpenCV oder
Pillow benötigt).

```powershell
python -m fullseye ops --search edge                    # Operatoren durchsuchen
python -m fullseye has gauss_filter                     # prüfen, ob der HALCON-Name implementiert ist + Aufrufform
python -m fullseye apply gauss_filter in.png out.png --a 0.6
python -m fullseye pipeline in.png out.png --ops "gaussian,sobel_amp,otsu"
```

`apply` / `pipeline` verwenden in jeder Stufe dieselben `--a` / `--b`. Wenn jede Stufe eigene Regler benötigt,
verwenden Sie stattdessen `run_pipeline` (Python) oder Studio, wie oben beschrieben.

Der Bericht nach Kapiteln aus `python -m fullseye coverage` braucht `data/halcon_operators.json`. Im Stammverzeichnis des Repositorys lädt `python tools/halcon_scrape.py` die Tabelle über das Netz von MVTec herunter. Ohne Tabelle meldet coverage die Anzahl der mitgelieferten HALCON-Namen. `ops --search`, `has` und `doctor` funktionieren offline.
`python -m fullseye doctor` meldet Probleme mit einem Exitcode ungleich null, etwa wenn die installierte Distribution nicht zum importierten Quellcode passt.

---

## Wenn es hakt

| Symptom | Abhilfe |
|---|---|
| `ModuleNotFoundError: No module named 'fullseye'` | `pip install -e .` ausführen oder das Repository-Wurzelverzeichnis in `PYTHONPATH` eintragen |
| Kein Befehl `fullseye` / `fullseye-studio` vorhanden | Mit dem Python der Fullseye-Installation `python -m fullseye ...` / `python -m studio` verwenden; im Arbeitsordner ist keine Quelldatei nötig |
| Studio startet nicht | Standardabhängigkeit beschädigt. `pip install --force-reinstall fullseye` |
| `apply` / `pipeline` meldet `cannot read ...` | Die Meldung unterscheidet fehlenden Pfad, Berechtigungsfehler und nicht unterstütztes/nicht dekodierbares Format. Pfad/aktuelles Verzeichnis, Rechte und PNG/JPEG/BMP/TIFF (oder ein anderes installiertes Lesemodul) prüfen, danach `fullseye doctor` ausführen |
| Operatoren eines zusätzlichen Backends erscheinen als "unknown" | Das betreffende Backend ist nicht installiert. `python -m fullseye has <op>` nennt das fehlende Extra; `.[opencv]`, `.[wavelets]`, `.[extra]` usw. ergänzen (scikit-image ist Standardabhängigkeit, `.[skimage]` ein leerer Kompatibilitätsalias) |

Eine ausführlichere Fehlersuche findet sich in [INSTALL.md](INSTALL.de.md).

## Weiterführende Lektüre

- **[INSTALL.md](INSTALL.de.md)** — vollständiger Leitfaden zur Einrichtung (Einsatz der Extras, Installationsprogramme für Windows/Linux, Minimalkonfiguration · Einbettung)
- **[STUDIO_GUIDE.md](STUDIO_GUIDE.de.md)** — vollständiger Leitfaden zu Fullseye Studio
- **[ENGINE.md](ENGINE.de.md)** — Leitfaden zu FullseyeEngine (Entwurf → Ausführung)
- **[C_API.md](C_API.md)** — Fullseye aus C / C++ aufrufen (geprüfte Compiler, Schritte unter Windows, ein Minimalbeispiel) _(ja)_
- **[README.md](README.de.md)** — Dokumentationsindex
