---
title: "शुरुआत करें (5 मिनट में चालू)"
description: "Fullseye इंस्टॉल करके पाँच मिनट में अपना पहला operator चलाने की प्रक्रिया।"
lang: hi
---
<!-- i18n-source-sha: 53a54cb511c8 -->
# शुरुआत करें (5 मिनट में चालू)

<!-- i18n-switcher -->
[日本語](./GETTING_STARTED.md) · [English](./GETTING_STARTED.en.md) · [简体中文](./GETTING_STARTED.zh.md) · [繁體中文](./GETTING_STARTED.tw.md) · [한국어](./GETTING_STARTED.ko.md) · [Deutsch](./GETTING_STARTED.de.md) · **हिन्दी**


## आपका काम कौन-सा है? (शुरू करने के तीन रास्ते)

Fullseye बहुत बड़ा है, इसलिए अगर आप तय न कर पाएँ कि **सबसे पहले कौन-सी एक file खोलें**, तो आप अटक जाते हैं। नीचे
दिए गए examples नए लिखे गए demos नहीं हैं, बल्कि **ऐसे examples हैं जिन्हें एक gate हर बार पहले से चलाता है** (अगर कोई
टूटता है, तो CI red हो जाता है)।

| रास्ता | किसके लिए | 5 मिनट: बस चलाएँ | 30 मिनट: अंदर का काम समझें | आधा दिन: अपने data पर |
|---|---|---|---|---|
| **Explainable visual inspection** | inspection / QA | `python -m examples.poc_solder_fillet_aoi` — solder fillet का AOI | `python -m examples.poc_fabric_defect` — misses और false alarms को अलग-अलग गिनें | [CAPABILITIES.md](CAPABILITIES.md) में "Detect" → Studio में अपनी image |
| **Robots के लिए 3-D** | robotics / 3-D metrology | `python -m examples.perception_pipeline` — stereo → depth → point cloud → traversability | `python -m examples.grasp_pose` — 6-DoF pose और grasp direction के लिए point cloud को model पर fit करें | [EXAMPLES_3D.md](EXAMPLES_3D.md) → अपना cloud/mesh दें |
| **Physics-based NDT** | X-ray / optics / metrology | `python -m examples.ct_reconstruction` — projection → reconstruction → mm में dimensions और defect count | `python -m examples.poc_ct_void_morphology` — एक अकेला pass/fail number shape को क्यों नहीं देख पाता | [CAPABILITIES.md](CAPABILITIES.md) में "Shape" → अपना volume |

`python -m examples.<name>` वाले commands PyPI install के बाद किसी भी working directory से चलते हैं। Clone के लिए संबंधित `py -3.11 examples/<name>.py` command को clone root से चलाएँ।

उदाहरण सिंथेटिक दृश्यों या ज्ञात मापों से परिणाम की जाँच करते हैं। कुछ PoC तुलना का आधार भी दिखाते हैं। [MATURITY.md](MATURITY.md) बताता है कि कौन-सी जाँचें चलती हैं और कहाँ असली डेटा इस्तेमाल होता है।
चित्र लिखे बिना आँकड़े देखने के लिए पर्यावरण चर `FULLSEYE_FIGURES=off` सेट करें।

---

यह गाइड Fullseye (working name imgevolve) को सबसे छोटे रास्ते से चालू करती है: **install → अपनी
पहली pipeline बनाएँ → चलाएँ → result देखें**, ऐसे क्रम में जिसमें आप अटकें नहीं। पूरे setup के लिए
[INSTALL.md](INSTALL.hi.md) देखें, Studio की सारी सुविधाओं के लिए
[STUDIO_GUIDE.md](STUDIO_GUIDE.hi.md), और code से चलाने के लिए [ENGINE.md](ENGINE.md)।

Fullseye एक **image-processing operator library है जिसके inputs और outputs numpy arrays हैं**,
और इसके ऊपर एक **HDevelop-style visual pipeline-design environment (Fullseye Studio)** और एक **execution
runtime (FullseyeEngine)** है। HALCON/HDevelop की भाषा में, यह
"HDevelop में procedure जोड़ें, अपनी app से HDevEngine के ज़रिए call करें" वाले दो-चरण के ढाँचे को सीधे
Python + numpy में दोहराता है।

---

## 1. Install (1 मिनट)

Prerequisite: **Python 3.11** (Windows पर `py -3.11`, Linux पर `python3.11`)।

```powershell
py -3.11 -m pip install fullseye
python -m fullseye --version
```

Core API **numpy और scipy** पर चलता है। सामान्य `pip install fullseye` Studio के लिए
PySide6-Essentials, image I/O के लिए Pillow, scikit-image और कुछ और packages भी install करता है (direct dependencies
`pyproject.toml` के `dependencies` में हैं)। सिर्फ़ OpenCV, PyWavelets और mahotas / SimpleITK जैसे
भारी backends optional हैं; अगर कोई नहीं है तो केवल उसी backend के operators बंद होते हैं (graceful degradation)।

```powershell
py -3.11 -m pip install "fullseye[opencv]" # OpenCV-only image API and cv_* operators
python -m studio                           # Studio starts after standard installation
```

Extras की list और हर एक का मतलब [INSTALL.md](INSTALL.hi.md) में इकट्ठा है। `gui` और `pil` पुराने install commands के लिए खाली compatibility aliases हैं।

Install के बाद के steps terminal में भी पढ़े जा सकते हैं। `fullseye guide` पहले steps (Studio, operator ढूँढना, अपनी image पर pipeline, MCP, documentation search, `fullseye doctor`) English या Japanese में print करता है (`--lang en` / `--lang ja`), और `fullseye guide --for-llm` वही steps AI agent के लिए Markdown में print करता है। `fullseye guide --mcp-config <client>` MCP client में paste करने के लिए server entry print करता है (`<client>` = `generic` / `qwen` / `claude` / `gemini` / `cursor` / `vscode` / `copilot-cli` / `codex`; `codex` के लिए TOML, बाकी के लिए JSON)। अगर command `PATH` पर नहीं है, तो `python -m fullseye guide` चलाएँ। बिना arguments के `fullseye` सिर्फ़ एक छोटा page print करता है कि कहाँ से शुरू करें।

अगर MCP सर्वर `PYTHONPATH` से चुने गए पैकेज को अस्वीकार करेगा, तो guide stderr पर सूचना देता है। कॉन्फ़िगरेशन इस्तेमाल करने से पहले उसी Python से नीचे दिए चरणों से स्रोत से इंस्टॉल करें या wheel इंस्टॉल करें।

Fullseye पर development करने वाले लोग repository कोclone करकेeditable install का उपयोग करें:

```powershell
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
py -3.11 -m pip install -e .
```

> आप install किए बिना भी आज़मा सकते हैं। Repository root (`<path-to-fullseye>`) को अपनी
> working directory बनाएँ और उस path को `PYTHONPATH` environment variable में डालें, तो `import
> fullseye` काम करेगा। लेकिन `fullseye` / `fullseye-studio` commands (console scripts)
> तभी उपलब्ध होते हैं जब आप `pip install -e .` चलाते हैं।

---

### Windows PowerShell में code examples चलाना

PowerShell में multi-line Python block सीधे paste करने पर shell quotes को interpret कर सकता है। नीचे दिए गए reliable forms में से एक इस्तेमाल करें।

```powershell
# सबसे भरोसेमंद: उदाहरण को first_run.py के रूप में सहेजें
py -3.11 first_run.py

# फ़ाइल सहेजना न चाहें तो: here-string को Python के standard input में भेजें
@'
import fullseye
print(fullseye.op_names()[:3])
'@ | python -
```

## 2. पहले एक अकेला operator चलाएँ (Python)

```python
import fullseye, numpy as np

frame = np.clip(np.random.default_rng(0).random((64, 64)), 0, 1)   # gray H×W in [0,1]

edges = fullseye.apply(frame, "sobel_amp")     # image → image (gradient magnitude)
seg   = fullseye.apply(frame, "otsu")          # image → region (0/1 binary)
n     = fullseye.apply(seg,   "count_obj")     # region → feature (object count = Python float)
print(n)                                       # e.g. 25.0
```

> **Argument का क्रम `apply(image, name, a, b)` है** — पहला argument array है,
> दूसरा op name। उल्टा pass करने पर 0.1.9 से `TypeError: ... arguments look
> swapped` के साथ रुक जाता है (0.1.8 तक यह numpy की असंबंधित "truth value of an array is
> ambiguous" error बन जाती थी)। `a`/`b` 0..1 में finite values हैं। String / `None` / NaN तुरंत
> `TypeError`/`ValueError` देते हैं; range से बाहर की values clamp होकर ledger में दर्ज होती हैं।

- `apply(image, name, a=0.5, b=0.5)` **एक operator** लागू करता है। `name` या तो
  **operator name** (जैसे `gaussian`) या **HALCON alias** (जैसे `gauss_filter`) के रूप में resolve होता है।
- `a`, `b` वे **दो knobs (0.0–1.0)** हैं जो हर operator में होते हैं। इनका मतलब हर
  operator में अलग है (radius / threshold / σ आदि)।
- आउटपुट का डेटा प्रकार operator से तय होता है: `image` (gray) / `region` (binary) /
  `feature` (scalar float) / `color` (RGB) / `contour` (XLD) / `volume` (3D)।
- **Failure पर क्या होता है** (2026-09-03 से): default `on_error="fallback"` में, अगर
  कोई op अंदर fail भी हो जाए तो वह type से मेल खाती एक हानिरहित value लौटाता है (image के लिए input की copy
  आदि), और **हर op के लिए सिर्फ़ एक बार `FullseyeFallbackWarning` emit होती है**। क्या fallback हुआ और
  कितनी बार, यह `fullseye.fallbacks()` / `fullseye.fallback_counts()` से मिलता है।
  `on_error="raise"` (या environment variable `FULLSEYE_ON_ERROR=raise`) pass करने पर यह
  **fail-closed** हो जाता है: op का असली exception, dtype contract violations (integer/bool images), और
  GPU-kernel failures जैसे के तैसे propagate होते हैं। **डेटा प्रकार का मेल न होनाes सिर्फ़ आंशिक रूप से जाँचे जाते हैं** (जैसे
  2-D op को RGB `(H,W,3)` pass करने पर उसे volume माना जाता है और `raise` में भी error नहीं आता —
  `docs/KNOWN_ISSUES.md` #32-4)। CI और validation के लिए `raise` सुझाया जाता है।
Integer images का handling इस प्रकार है।

| Input | Default `on_error="fallback"` | Validation `on_error="raise"` |
|---|---|---|
| `uint8` / `uint16` / `bool` | float64 `[0,1]` में बदलकर जारी रखता है और warning/ledger में record करता है | entry पर reject करता है; उदाहरण: `fullseye.apply(img, "gaussian", on_error="raise")` |
| float64 `[0,1]` | बिना बदलाव चलाता है | बिना बदलाव चलाता है |

`examples/quickstart.py` पहले API stages चलाता है। Wheel में checkout-only
`baseline.py` / `evolve.py` / `codegen.py` / `difftest.py` नहीं होते, इसलिए यह
`checkout-only stages skipped` दिखाकर API stages के बाद सफलतापूर्वक समाप्त होता है; checkout में चारों stages चलते हैं।

- **Multi-input ops** (`add_image` / `union2` आदि, `list_ops()` में `tier == "nary"`) अपने
  **inputs list के रूप में** लेते हैं: `fullseye.apply([img1, img2], "add_image")`।
- **Template matching** (`ncc_locate` / `shape_locate`) खोजी जाने वाली image
  `template=` से लेता है: `corr, row, col = fullseye.apply(img, "ncc_locate", template=patch)` (लौटाया गया
  row/col match का **center** है)। Template के बिना यह no-match `[0, 0, 0]` लौटाता है।

कौन-कौन से operators मौजूद हैं, यह आप ऐसे पता कर सकते हैं:

```python
fullseye.op_names()                 # all registry operator names
fullseye.list_ops(search="edge")    # substring search over name / HALCON name / category
fullseye.list_ops(data_kind="region")  # इनपुट डेटा प्रकार से फ़िल्टर करें
fullseye.categories()               # list of categories
```

मौजूदा `sort=` कॉल चलती रहेंगी और पुराने नाम की चेतावनी देंगी। नए कोड में `data_kind=` इस्तेमाल करें।

---

## 3. Pipeline बनाएँ (कई operators को जोड़ना)

किसी array को क्रम से कई operators से गुज़ारना एक "pipeline" है: यह array को
हर stage से गुज़ारकर अंतिम result लौटाती है।

```python
# same a, b across all stages (same shape as the CLI)
out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])

# when you want different knobs per stage (specify as (name, a, b) tuples)
out = fullseye.run_pipeline(frame, [("gaussian", 0.3, 0.5), ("otsu", 0.4, 0.5)])
```

यह "smooth → edge magnitude → Otsu threshold" है, image को
binary edge map में बदलने का एक आम example। शामिल recipes की सूची `recipes.names()` से देखें।

```python
import recipes
recipes.names()                                   # list of recipe names
stages = recipes.stages("Edge — Sobel + Otsu")    # [(op, a, b), ...]
out = fullseye.run_pipeline(frame, stages)
```

---

## 4. इसे visually बनाएँ (Fullseye Studio)

Code लिखे बिना आप operators search करके उन्हें लगा सकते हैं, sliders से knobs घुमा सकते हैं,
उन्हें एक-एक stage करके चला सकते हैं, और intermediate results देखते हुए pipeline जोड़ सकते हैं।
Studio standard installation में शामिल है। पहली interactive `fullseye` या `fullseye-studio` command पर Windows Start menu या Linux app menu में एक बार registration होता है; बाहर रहने के लिए `FULLSEYE_NO_SHORTCUTS=1` या Studio setting `shortcuts/auto_register=false` इस्तेमाल करें।

```powershell
python -m studio            # installed module; works from any working directory
```

इसमें तीन panels हैं।

- **बायाँ (Operators)**: category / search से operators filter करें और **insert करने के लिए double-click करें**
  (Edit ▸ Focus operator search = **Ctrl+F** search box पर ले जाता है)। Sample pipelines भी
  यहीं से load होती हैं। **Insert (＋) HDevelop की operator window की तरह काम करता है**: pipeline में stage जोड़ने पर
  Program window में cursor की जगह पर एक `op (a, b)` line भी लिखी जाती है (values पूरी
  `repr` precision में; जब Program में बिना लागू किए हाथ के बदलाव हों, तो यह सिर्फ़ line insert करता है, जो
  Apply पर दिखती है)।
- **बीच (Pipeline)**: लगाए गए stages की list। Drag या Ctrl+↑/↓ से क्रम बदलें, और चुने गए stage के
  **knobs a / b** adjust करें। Knobs हमेशा 0..1 values होते हैं, लेकिन **जिन ops का
  display spec (`param_specs.py`) है, उन्हें उनकी असली units में चलाया जा सकता है** — `gaussian` के लिए px में σ
  (slider + unit spinbox); `median` के लिए 3/5/7/9 combo में kernel size; `reg_erode` के लिए
  integer spin में iteration count; `aug_barrel` के लिए b एक "pincushion" checkbox के रूप में। दाईं ओर का 0..1 spin
  हमेशा raw value होता है (सटीक input के लिए)। Specs ops.py के conversion formulas (`0.3 + 2.7·a` आदि)
  से हाथ से लिखे गए हैं और tests (`tests/test_studio_params.py`) से implementation के साथ
  cross-check किए जाते हैं। जिन ops का spec नहीं है, उनमें पहले की तरह दो 0..1 sliders रहते हैं।
  Stage list भी display units में लिखी जाती है (`gaussian (blur σ=1.08 px, b=–)`)। **Reset
  (Home) → Step (Ctrl+→) → Run all (Ctrl+Enter)** एक बार में एक stage या सब एक साथ चलाता है।
- **दायाँ (Image / Perception / Analysis)**: zoom/pan किया गया result image, histogram,
  Inspector (image / region / feature values जाँचें), और v14 perception panel (optical flow /
  stereo depth आदि)। Fit / 1:1 / Zoom / Save result / Save
  view as shown / Copy / Display mode / 3D surface (menu वाले ही actions) के लिए **image view पर right-click करें**। आप जो अतिरिक्त graphics
  windows खोलते हैं, उनमें भी Fit·1:1·±·Save की एक छोटी strip और वही right-click menu होता है, और
  3-D viewer (Ctrl+4) में right-click पर Reset view / first-person (perspective) toggle / Wireframe /
  Save screenshot होता है।

जोड़ी गई pipeline को आप `--ops` string या Python code के रूप में **Export (Ctrl+E)** कर सकते हैं, और **Save
pipeline (Ctrl+Shift+S)** से JSON के रूप में save कर सकते हैं। सारी सुविधाएँ और shortcuts
[STUDIO_GUIDE.md](STUDIO_GUIDE.hi.md) में हैं; app के अंदर **Ctrl+F1** shortcut list और **F1** चुने हुए op की help दिखाता है।

---

## 5. Save की गई pipeline चलाएँ (CLI / code)

Studio में `Save pipeline` किया गया JSON (या एक `--ops` string) सीधे किसी file पर चलता है। यह
"जो design किया उसे दोबारा लिखे बिना चलाएँ" वाला HDevEngine-equivalent path है।

यह उदाहरण खाली कार्य फ़ोल्डर में चलाएँ। पहले Python उदाहरण के `frame` से इनपुट चित्र बनाएँ और Python से पाइपलाइन को JSON में सहेजें।

```python
eng = fullseye.FullseyeEngine.from_ops("gaussian,sobel_amp,otsu")
eng.save("edge.json")
fullseye.write_image("in.png", frame)
```

```powershell
# check the saved JSON's I/O and stages (structure check, no image)
python -m fullseye run edge.json --describe

# apply to an image and save the result
python -m fullseye run edge.json in.png --out result.png

# save the result of each stage (step_00.png, step_01.png, ...)
python -m fullseye run edge.json in.png --stepwise --out step.png

# export the pipeline as a standalone Python function
python -m fullseye run "gaussian,sobel_amp,otsu" --to-python
```

Code से चलाने के लिए `FullseyeEngine` इस्तेमाल करें (विवरण [ENGINE.md](ENGINE.md) में)।

```python
import fullseye
eng = fullseye.FullseyeEngine.load("edge.json")     # or .from_ops("gaussian,sobel_amp,otsu")
print(eng.input_kind(), "->", eng.output_kind())    # image -> region
out = eng.run(frame)                                # numpy in, numpy out
steps = eng.run_stepwise(frame)                     # intermediate result of each stage (list)
```

---

## 6. CLI पर एक-एक करके लागू करें

जब आप किसी image file को सीधे process करना चाहते हैं, तो CLI सबसे तेज़ है (image I/O के लिए OpenCV या Pillow
ज़रूरी)।

```powershell
python -m fullseye ops --search edge                    # search operators
python -m fullseye has gauss_filter                     # is the HALCON name implemented + how to call it
python -m fullseye apply gauss_filter in.png out.png --a 0.6
python -m fullseye pipeline in.png out.png --ops "gaussian,sobel_amp,otsu"
```

`apply` / `pipeline` हर stage के लिए एक साझा `--a` / `--b` लेते हैं। जब आपको हर stage के लिए अलग knobs
चाहिए, तो ऊपर वाला `run_pipeline` (Python) या Studio इस्तेमाल करें।

`python -m fullseye coverage` की अध्यायवार रिपोर्ट को `data/halcon_operators.json` चाहिए। रिपॉज़िटरी की जड़ में `python tools/halcon_scrape.py` चलाने पर तालिका नेटवर्क से MVTec से डाउनलोड होती है। तालिका के बिना coverage साथ आए HALCON नामों की संख्या बताता है। `ops --search`, `has` और `doctor` ऑफ़लाइन चलते हैं।
`python -m fullseye doctor` कार्रवाई माँगने वाली समस्या पर गैर-शून्य निकास कोड देता है, जैसे इंस्टॉल किया गया वितरण और आयात किया गया स्रोत अलग हों।

---

## अगर आप अटक जाएँ

| लक्षण | क्या करें |
|---|---|
| `ModuleNotFoundError: No module named 'fullseye'` | `pip install -e .` चलाएँ, या repo root को `PYTHONPATH` में डालें |
| `fullseye` / `fullseye-studio` command नहीं है | जिस Python में Fullseye install है उससे `python -m fullseye ...` / `python -m studio` चलाएँ; working directory में source file की जरूरत नहीं है |
| Studio शुरू नहीं होता | standard dependency टूटी हुई है। `pip install --force-reinstall fullseye` |
| `apply` / `pipeline` में `cannot read ...` | message missing path, permission failure और unsupported/undecodable format में अंतर बताता है। path/current directory, permissions और PNG/JPEG/BMP/TIFF (या installed reader का कोई अन्य format) जाँचकर `fullseye doctor` चलाएँ |
| किसी extra backend का operator "unknown" है | वह backend install नहीं है। `python -m fullseye has <op>` missing extra का नाम बताता है; `.[opencv]` `.[wavelets]` `.[extra]` आदि जोड़ें (scikit-image standard dependency है, और `.[skimage]` खाली compatibility alias है) |

ज़्यादा विस्तृत troubleshooting के लिए [INSTALL.md](INSTALL.hi.md) देखें।

## आगे क्या पढ़ें

- **[INSTALL.md](INSTALL.hi.md)** — पूरी setup गाइड (extras चुनना, Windows/Linux installers, minimal/embedded configs)
- **[STUDIO_GUIDE.md](STUDIO_GUIDE.hi.md)** — Fullseye Studio की पूरी गाइड
- **[ENGINE.md](ENGINE.md)** — FullseyeEngine (design → run) गाइड
- **[C_API.md](C_API.md)** — C / C++ से Fullseye को कॉल करना (जाँचे गए compilers, Windows के चरण, सबसे छोटा उदाहरण) _(ja)_
- **[README.md](README.md)** — documentation index
