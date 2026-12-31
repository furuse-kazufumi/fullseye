---
title: "Installation / Environment Setup — पूरी गाइड"
description: "Fullseye के installation विकल्प, optional dependencies और verification steps।"
lang: hi
---
<!-- i18n-source-sha: 846c3e0a84eb -->
# Installation / Environment Setup — पूरी गाइड

<!-- i18n-switcher -->
[日本語](./INSTALL.md) · [English](./INSTALL.en.md) · [简体中文](./INSTALL.zh.md) · [繁體中文](./INSTALL.tw.md) · [한국어](./INSTALL.ko.md) · [Deutsch](./INSTALL.de.md) · **हिन्दी**


यह गाइड Fullseye (working name imgevolve) को किसी भी उद्देश्य के लिए setup करने के बारे में है, development
machine से लेकर embedded Linux तक। अगर आप बस इसे पाँच मिनट में चलाना चाहते हैं, तो
[GETTING_STARTED.md](GETTING_STARTED.hi.md) shortcut है।

Fullseye का Python API core **numpy + scipy** पर चलता है। सामान्य `pip install fullseye` Studio
(PySide6-Essentials) और Pillow भी install करता है; भारी image-processing backends optional रहते हैं।
किसी extra backend के बिना केवल उसी backend के खास operators बंद होते हैं (graceful degradation)।

---

### 1.2.1 wheel और standard dependencies (मापी हुई)

स्थानीय रूप से बनाया गया `fullseye-1.2.1-py3-none-any.whl` **50,287,281 bytes (47.96 MiB)** था।
Standard install में सीधे `numpy`, `scipy`, `threadpoolctl`, `PySide6-Essentials`, `Pillow`,
`scikit-image`, `imageio`, `imageio-ffmpeg`, `tifffile`, `soundfile`, `pygltflib`, `laspy`,
`lazrs`, `pypcd4`, `openpyxl`, `pandas`, `trimesh`, `numpy-stl`, `mrcfile`, `pynrrd`, `nibabel`,
`matplotlib`, `pyserial`, `pymodbus`, `zxing-cpp`, `paho-mqtt`, `asyncua`, `pybind11` आते हैं।
`all-cpu` स्पष्ट CPU-only समूह है। मौजूदा `all` का अर्थ वही है और उसमें Torch/Kornia/CuPy भी हैं;
मापी हुई `all` environment **2,401,711,170 bytes (2.237 GiB, लगभग 2.2 GiB)** थी। जिस machine पर CUDA नहीं है, उस पर
`py -3.11 -m pip install "fullseye[all-cpu]"` चुनें।

## (a) Prerequisites

| Item | ज़रूरत |
|---|---|
| Python | **3.11** (`pyproject.toml` में `requires-python = ">=3.11"` set है; development और testing 3.11 पर होती है) |
| चलाने का command | Windows: `py -3.11` / Linux: `python3.11` |
| Standard dependencies | `numpy>=2.0`, `scipy>=1.13`, `PySide6-Essentials>=6.5,!=6.12.0`, `Pillow>=13.0` (`pip install -e .` से अपने-आप install होती हैं) |
| OS | Windows 10/11, Linux (embedded सहित)। जहाँ Python चलता है, वहाँ macOS पर भी काम करता है |

---

## (b) pip install (extras का मतलब और कब इस्तेमाल करें)

Repository root से editable install करें।

```powershell
cd <path-to-fullseye>
py -3.11 -m pip install -e .            # standard: Python API + Studio + Pillow; optional backend वाला op missing extra बताता है
```

अतिरिक्त backends **extras** के ज़रिए चुने जाते हैं (`pyproject.toml` के
`[project.optional-dependencies]` में defined)।

<!-- extras-table:start -->
| Extra | pyproject.toml द्वारा जोड़ी गई dependencies |
|---|---|
| `native` | — |
| `opencv` | `opencv-python>=4.10.0.84` |
| `skimage` | — |
| `step` | `cascadio>=0.1.1` |
| `pil` | — |
| `yaml` | `PyYAML>=6.0` |
| `wavelets` | `PyWavelets>=1.6` |
| `gpu` | `torch>=2.13`<br>`kornia>=0.9`<br>`cupy-cuda12x>=14; platform_system != 'Darwin'` |
| `gi` | `mitsuba>=3.5` |
| `extra` | `mahotas>=1.4`<br>`SimpleITK>=2.2` |
| `gui` | — |
| `handpose` | `mediapipe>=0.10.30` |
| `video` | — |
| `audio` | — |
| `volume` | `SimpleITK>=2.2` |
| `raster` | — |
| `gltf` | — |
| `lidar` | — |
| `pcd` | — |
| `xlsx` | — |
| `e57` | `pye57>=0.4` |
| `export-verify` | `pye57>=0.4`<br>`astropy>=7.0`<br>`plyfile>=1.0` |
| `polygon` | — |
| `threed` | `torch>=2.13`<br>`SimpleITK>=2.2` |
| `serial` | — |
| `modbus` | — |
| `symbols` | — |
| `mqtt` | — |
| `opcua` | — |
| `dev` | `pytest>=9.0.3`<br>`pytest-cov>=4`<br>`ruff>=0.4`<br>`pytest-timeout>=2.3`<br>`hypothesis>=6.100`<br>`pytest-randomly>=3.15`<br>`pytest-xdist>=3.5`<br>`pip-audit>=2.7` |
| `all-cpu` | `opencv-python>=4.10.0.84`<br>`PyWavelets>=1.6`<br>`mitsuba>=3.5`<br>`mahotas>=1.4`<br>`SimpleITK>=2.2`<br>`mediapipe>=0.10.30; platform_system != 'Darwin' or platform_machine == 'arm64'`<br>`pye57>=0.4`<br>`astropy>=7.0` |
| `all` | `opencv-python>=4.10.0.84`<br>`PyWavelets>=1.6`<br>`torch>=2.13`<br>`kornia>=0.9`<br>`cupy-cuda12x>=14; platform_system != 'Darwin'`<br>`mitsuba>=3.5`<br>`mahotas>=1.4`<br>`SimpleITK>=2.2`<br>`mediapipe>=0.10.30; platform_system != 'Darwin' or platform_machine == 'arm64'`<br>`pye57>=0.4`<br>`astropy>=7.0` |
<!-- extras-table:end -->

Intel Mac (macOS x86_64) पर handpose उपलब्ध नहीं है, क्योंकि MediaPipe 0.10.30 और उसके बाद के संस्करणों के लिए Intel Mac wheel नहीं है।


Studio की standard requirement `PySide6-Essentials>=6.5,!=6.12.0` है। Linux पर SIGABRT दोहराए जाने के कारण version 6.12.0 को बाहर रखा गया है।

मोटे तौर पर नियम:

```powershell
# real work + image I/O का common minimum (Studio पहले से standard है)
py -3.11 -m pip install -e ".[opencv]"

# पुरानी spelling भी compatible है (`gui` खाली alias है)
py -3.11 -m pip install -e ".[opencv,gui]"

# fully loaded (Studio पहले से standard है)
py -3.11 -m pip install -e ".[all]"

# also try the GPU batch path (needs a CUDA-capable torch)
py -3.11 -m pip install -e ".[gpu]"
```

> Studio और Pillow standard dependencies हैं। `gui` और `pil` पुराने install commands के लिए खाली compatibility aliases हैं।

Install सफल होने पर आपको ये **चार console scripts** मिलती हैं (`[project.scripts]`)।

| Command | पीछे का entry point | बराबर का direct invocation |
|---|---|---|
| `fullseye` | `imgevolve:main` (CLI) | `py -3.11 imgevolve.py ...` |
| `fullseye-studio` | `studio:main` (GUI) | `py -3.11 studio.py` |
| `fullseye-rag` | `fullseye.rag_setup:main` (Claude Code का RAG skill install करता है) | `py -3.11 -m fullseye.rag_setup` |
| `fullseye-mcp` | `fullseye.mcp.server:command` (MCP stdio server) | `py -3.11 -P -m fullseye.mcp` |

Install किए बिना आज़माने के लिए repository root को `PYTHONPATH` में डालें, तो `import fullseye` काम करता है
(console scripts उपलब्ध नहीं होंगी)।

```powershell
$env:PYTHONPATH = "<path-to-fullseye>"
py -3.11 -c "import fullseye; print(fullseye.version())"
```

`pip install fullseye` के बाद `fullseye` या `fullseye-studio` को पहली बार interactive terminal में चलाने पर Windows Start menu या Linux application menu में **Fullseye Studio** एक बार register होता है। virtual environment का entry उसी environment का Python चलाता है। बाद में user के entry मिटाने पर सामान्य command उसे फिर नहीं बनाता। सफलता पर program अभी नीचे दी गई Japanese पंक्ति दिखाता है; इसका अर्थ registration सफल होना और removal command बताना है:

`スタートメニューに Fullseye Studio を登録しました(外す: fullseye-studio --remove-shortcuts)` _(ja)_

इसे रोकने के लिए `FULLSEYE_NO_SHORTCUTS=1` set करें, या `FULLSEYE_STUDIO_SETTINGS` के INI (Linux में सामान्यतः `~/.config/Fullseye/Studio.conf`) में नीचे का item डालें। CI, terminal रहित command और Start-menu programs छिपाने वाली Windows administrator policy कोई entry नहीं बनाती। विस्तृत optional setup के लिए `fullseye setup` चलाएँ।

```ini
[shortcuts]
auto_register=false
```

---

## (c) Windows installer

`install\install.ps1` चलाने से environment setup और desktop integration एक ही बार में हो जाते हैं
(PowerShell)।

```powershell
cd <path-to-fullseye>
powershell -ExecutionPolicy Bypass -File install\install.ps1
```

यह installer मोटे तौर पर ये काम करता है।

- जाँचता है कि Python 3.11 मौजूद है
- `pip install -e .` से Fullseye install करता है (ज़रूरी extras के साथ)
- **Fullseye Studio का shortcut (`Fullseye Studio.lnk`) बनाता है** — `pyw.exe` के ज़रिए register होता है ताकि यह
  console window के बिना launch हो, और इस पर `assets\fullseye.ico` icon लगा होता है

इसके बाद आप Start menu / desktop shortcut से Studio launch कर सकते हैं।

> अगर execution policy इसे रोकती है, तो `-ExecutionPolicy Bypass` जोड़ें (ऊपर के command में पहले से
> शामिल है)।

---

## (d) Linux installer + `.desktop` launcher

`install/install.sh` चलाने से Linux पर बराबर का setup हो जाता है।

```bash
cd /path/to/imgevolve
bash install/install.sh
```

यह script मोटे तौर पर ये काम करती है।

- जाँचती है कि `python3.11` मौजूद है
- `pip install -e .` (ज़रूरी extras के साथ)
- **`.desktop` launcher बनाती है** — `assets/fullseye.ico` icon वाली एक desktop entry
  register होती है ताकि आप application menu से Fullseye Studio launch कर सकें

इसके बाद आप अपने desktop environment की app list से Studio launch कर सकते हैं।

---

## (e) Minimal setup / embedded (embedded Linux)

Fullseye का Python API core **सिर्फ़ numpy + scipy** पर चलने के लिए बनाया गया है; standard install में Studio और Pillow भी आते हैं। जिन embedded कामों में GUI, GPU या भारी backends की ज़रूरत नहीं, उनमें केवल इस API हिस्से का उपयोग किया जा सकता है।

```bash
python3.11 -m pip install -e .        # standard install में Studio/Pillow भी; torch/opencv नहीं चाहिए
```

Embedded इस्तेमाल के मुख्य बिंदु:

- **Input और output पूरी तरह numpy arrays के रूप में होते हैं।** Sensor/camera से मिले numpy frames
  आप किसी file I/O के बिना सीधे pass कर सकते हैं।

  ```python
  import fullseye, numpy as np
  frame = get_camera_frame()                       # your own float64 gray [0,1]
  seg = fullseye.apply(frame, "otsu")              # no disk write needed
  out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])
  ```

- **जब file I/O की ज़रूरत हो** (`fullseye.load` / `fullseye.save`, `imgevolve.py run`, examples), तो यह
  **OpenCV या Pillow में से किसी एक** के होने पर चलता है (`imgio` अपने-आप fallback करता है)। Pillow पहले से standard dependency है।
- आप काम को **dev machine पर design, embedded machine पर execution** में बाँट सकते हैं। Dev machine पर
  Studio में pipeline बनाकर JSON export करें; embedded machine पर बस
  `FullseyeEngine.load("pipeline.json").run(frame)` चलाएँ (GUI नहीं)। विवरण के लिए [ENGINE.md](ENGINE.md) देखें।
- **Perception stack** (stereo / terrain / flow / detect / registration / pose) भी
  numpy + scipy पर चलता है (`fullseye.disparity_map` आदि)। यह extra dependencies के बिना
  robotics/vision के लिए इस्तेमाल हो सकता है।

> GPU (`torch`) path सिर्फ़ **batch speedup के लिए opt-in** है। Embedded devices पर
> single-image processing के लिए इसकी ज़रूरत नहीं; इसके बिना भी हर operator CPU पर चलता है।

---

## (f) आम समस्याएँ

| लक्षण | कारण | समाधान |
|---|---|---|
| `ModuleNotFoundError: No module named 'fullseye'` | install नहीं हुआ / path set नहीं | `pip install -e .`, या repository root को `PYTHONPATH` में जोड़ें |
| `fullseye` / `fullseye-studio` command नहीं मिलता | console scripts register नहीं हुईं | `pip install -e .` चलाएँ। Install नहीं किया है तो `py -3.11 imgevolve.py` / `py -3.11 studio.py` इस्तेमाल करें |
| Studio launch करते समय PySide6 ImportError | standard dependency टूटी हुई है | `pip install --force-reinstall fullseye` |
| Linux पर Studio launch करते समय `ImportError: libEGL.so.1` आदि | Qt को चाहिए system libraries मौजूद नहीं (pip इन्हें install नहीं कर सकता) | Debian/Ubuntu: `sudo apt-get install -y libegl1 libgl1 libxkbcommon-x11-0 libdbus-1-3 libxcb-cursor0` (`libxcb-cursor0` xcb से screen पर window दिखाने के लिए चाहिए; CI बाकी 4 से offscreen launch जाँचता है)। दूसरे distributions में उनके समान packages |
| `apply` / `pipeline` पर `cannot read <path>` | message missing path, permission failure और unsupported/undecodable image में अंतर बताता है | path/current directory, read permissions और PNG/JPEG/BMP/TIFF (या installed reader का कोई अन्य format) जाँचकर `fullseye doctor` चलाएँ |
| `write_image` / `fullseye.save` से `16-bit / float output needs opencv-python` | सिर्फ़ 16 bit / float writing (`depth=16` / `depth="float"`) को OpenCV चाहिए; 8 bit reading और writing Pillow से चलती है | `pip install -e ".[opencv]"`, या 8 bit काफ़ी हो तो `depth` हटा दें |
| अपेक्षित operator `list_ops` में नहीं है / `has` unknown लौटाता है | संबंधित backend install नहीं | `fullseye has <op>` missing extra का नाम बताता है; उसे जोड़ें (`opencv`/`wavelets`/`extra` आदि)। scikit-image standard dependency है, और `skimage` खाली compatibility alias है (जोड़ने से कुछ नहीं बदलता) |
| GPU batch (`accel`/`bench`) CPU पर धीमा है | `torch` CPU build है | GPU पर `--device cuda` इस्तेमाल करें। CPU पर साधारण pointwise काम conversion cost से हार जाता है (by design) |
| Studio का 3D surface नहीं खुलता | `QtDataVisualization` मौजूद नहीं | best-effort feature है। यह PySide6 के version/build पर निर्भर है और न होने पर चुपचाप skip हो जाता है |

### Image I/O dependencies (ज़रूरी)

Files पढ़ने और लिखने के लिए ज़रूरी backend path के हिसाब से अलग है।

| Path | ज़रूरी backend |
|---|---|
| `fullseye.load` / `fullseye.save` (= `imgio`), `imgevolve.py run`, examples | **OpenCV या Pillow** (कोई भी एक चलेगा / automatic fallback) |
| `imgevolve.py apply` / `pipeline` | **OpenCV या Pillow** (उसी `imgio` से होकर) |
| `fullseye.read_image` / `fullseye.write_image` (API) | **OpenCV या Pillow** (उसी `imgio` से होकर; सिर्फ़ 16 bit / float writing को OpenCV चाहिए) |

`apply` / `run_pipeline` / `FullseyeEngine.run`, जो सीधे numpy array लेते हैं, उन्हें **किसी भी image
I/O backend की ज़रूरत नहीं** (ये सिर्फ़ core numpy + scipy पर चलते हैं)।

### Integer-image validation mode

| Input | Default `on_error="fallback"` | Validation `on_error="raise"` |
|---|---|---|
| `uint8` / `uint16` / `bool` | float64 `[0,1]` में बदलकर जारी रखता है और warning/ledger में record करता है | entry पर reject करता है; `fullseye.apply(img, "gaussian", on_error="raise")` चलाएँ |
| float64 `[0,1]` | बिना बदलाव चलाता है | बिना बदलाव चलाता है |

---

## Sanity check

```powershell
py -3.11 imgevolve.py coverage        # honest coverage count (2,313 HALCON operators में से कितने genuinely implemented हैं)
py -3.11 imgevolve.py ops --search edge
py -3.11 -c "import fullseye; print(fullseye.version(), len(fullseye.op_names()), 'ops')"
```

PyPI wheel में `coverage` exit 0 के साथ समाप्त होता है और बताता है कि detailed chapter report के लिए
checkout-only `data/halcon_operators.json` चाहिए। यह wheel में उपलब्ध अगले कदम `fullseye ops`,
`fullseye has`, `fullseye doctor` सुझाता है; detailed report के लिए checkout में चलाएँ।

ऊपर दिया गया जाँच कमांड `fullseye.version()` और `op_names()` के वर्तमान मान दिखाता है। ये मान हर release में बदल सकते हैं, इसलिए यहाँ स्थिर संख्याएँ नहीं लिखी गई हैं।
