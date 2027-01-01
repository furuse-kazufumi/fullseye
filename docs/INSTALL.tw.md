---
title: "安裝 / 環境建置完整指南"
description: "本頁說明Fullseye的安裝方式、選用相依套件與驗證步驟。"
lang: zh-Hant
---
<!-- i18n-source-sha: c3591fed03ed -->
# 安裝 / 環境建置完整指南

<!-- i18n-switcher -->
[日本語](./INSTALL.md) · [English](./INSTALL.en.md) · [简体中文](./INSTALL.zh.md) · **繁體中文** · [한국어](./INSTALL.ko.md) · [Deutsch](./INSTALL.de.md) · [हिन्दी](./INSTALL.hi.md)


這是一份從開發機到嵌入式 Linux、依用途建置 Fullseye(工作代號 imgevolve)的指南。若只想在 5 分鐘內跑起來，[GETTING_STARTED.md](GETTING_STARTED.tw.md) 是比較快的捷徑。

Fullseye 的 Python API 核心使用 **numpy + scipy**。標準的 `pip install fullseye` 也會安裝 Studio（PySide6-Essentials）與 Pillow；重量級影像處理後端仍為選用。沒有額外後端時，只會停用該後端專屬的運算子（優雅降級）。

---

### 1.4.3 wheel 與標準相依套件（實測）

PyPI 上的 `fullseye-1.4.3-py3-none-any.whl` 是 **56,924,231 bytes（54.29 MiB）**。
標準安裝直接包含 `numpy`、`scipy`、`threadpoolctl`、`PySide6-Essentials`、`Pillow`、
`scikit-image`、`imageio`、`imageio-ffmpeg`、`tifffile`、`soundfile`、`pygltflib`、`laspy`、
`lazrs`、`pypcd4`、`openpyxl`、`pandas`、`trimesh`、`numpy-stl`、`mrcfile`、`pynrrd`、
`nibabel`、`matplotlib`、`pyserial`、`pymodbus`、`zxing-cpp`、`paho-mqtt`、`asyncua`、`pybind11`。
`all-cpu` 是明確的 CPU 集合；既有的 `all` 仍包含 Torch/Kornia/CuPy。1.2.1 時實測 `all` 環境為
**2,401,711,170 bytes（2.237 GiB，約 2.2 GiB）**。沒有 CUDA 的電腦請選擇
`py -3.11 -m pip install "fullseye[all-cpu]"`。

## (a) 前提條件

| 項目 | 需求 |
|---|---|
| Python | **3.11**(`pyproject.toml` 中 `requires-python = ">=3.11"`；開發與驗證使用 3.11) |
| 執行指令 | Windows: `py -3.11` / Linux: `python3.11` |
| 標準相依套件 | `numpy>=2.0`, `scipy>=1.13`, `PySide6-Essentials>=6.5,!=6.12.0`, `Pillow>=13.0`(`pip install -e .` 會自動安裝) |
| 作業系統 | Windows 10/11、Linux(含嵌入式)。只要 Python 能執行，macOS 也可以 |

---

## (b) pip install(extras 的意義與用法)

在儲存庫根目錄下進行可編輯安裝(editable install)。

```powershell
cd <path-to-fullseye>
py -3.11 -m pip install -e .            # 標準：Python API + Studio + Pillow；需要 optional backend 的 op 會指出缺少的 extra
```

額外的後端透過 **extras** 選擇(實際定義在 `pyproject.toml` 的 `[project.optional-dependencies]` 中)。

<!-- extras-table:start -->
| extra | pyproject.toml 加入的相依套件 |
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

Intel Mac（macOS x86_64）無法使用 handpose，因為 MediaPipe 0.10.30 以上沒有 Intel Mac wheel。


Studio 的標準需求是 `PySide6-Essentials>=6.5,!=6.12.0`。由於 6.12.0 在 Linux 上可重現 SIGABRT，因此予以排除。

使用建議：

```powershell
# 實務上常用的最小配置 + 影像 I/O（Studio 已是標準相依套件）
py -3.11 -m pip install -e ".[opencv]"

# 舊寫法仍相容（`gui` 是空別名）
py -3.11 -m pip install -e ".[opencv,gui]"

# 完整配備（Studio 已是標準相依套件）
py -3.11 -m pip install -e ".[all]"

# 也想嘗試 GPU 批次路徑(需要支援 CUDA 的 torch)
py -3.11 -m pip install -e ".[gpu]"
```

> Studio 和 Pillow 是標準相依套件。`gui` 與 `pil` 是為既有安裝指令保留的空相容別名。

安裝成功後，以下 **四個主控台指令稿** 即可使用(`[project.scripts]`)。

| 指令 | 實體 | 對應的直接執行方式 |
|---|---|---|
| `fullseye` | `imgevolve:main`(CLI) | `py -3.11 imgevolve.py ...` |
| `fullseye-studio` | `studio:main`(GUI) | `py -3.11 studio.py` |
| `fullseye-rag` | `fullseye.rag_setup:main`(安裝 Claude Code 的 RAG skill) | `py -3.11 -m fullseye.rag_setup` |
| `fullseye-mcp` | `fullseye.mcp.server:command`(MCP 的 stdio 伺服器) | `py -3.11 -P -m fullseye.mcp` |

若不安裝也想嘗試，只要將儲存庫根目錄加入 `PYTHONPATH`，`import fullseye` 即可運作(但無法使用主控台指令稿)。

```powershell
$env:PYTHONPATH = "<path-to-fullseye>"
py -3.11 -c "import fullseye; print(fullseye.version())"
```

`pip install fullseye` 後，第一次在互動式終端執行 `fullseye` 或 `fullseye-studio` 時，會在 Windows 開始功能表或 Linux 應用程式選單一次註冊 **Fullseye Studio**。虛擬環境的項目會使用該環境的 Python；使用者後來刪除項目時，一般指令不會重建它。成功時程式目前會顯示下列日文（表示已註冊 Studio，並列出移除指令）：

`スタートメニューに Fullseye Studio を登録しました(外す: fullseye-studio --remove-shortcuts)` _(ja)_

設定 `FULLSEYE_NO_SHORTCUTS=1`，或在 `FULLSEYE_STUDIO_SETTINGS` 指定的 INI（Linux 預設是 `~/.config/Fullseye/Studio.conf`）加入下列項目即可停用。CI、沒有端末的執行、以及隱藏開始功能表程式的 Windows 管理員原則都不會寫入。詳細的選用設定請使用 `fullseye setup`。

```ini
[shortcuts]
auto_register=false
```

---

## (c) Windows 安裝程式

執行 `install\install.ps1` 可一次完成環境建置與桌面整合(PowerShell)。

```powershell
cd <path-to-fullseye>
powershell -ExecutionPolicy Bypass -File install\install.ps1
```

執行此安裝程式後，大致會進行以下動作。

- 確認 Python 3.11 是否存在
- 透過 `pip install -e .`(含所需 extras)安裝 Fullseye
- **建立 Fullseye Studio 捷徑(`Fullseye Studio.lnk`)** — 透過 `pyw.exe` 註冊，使其可在不彈出主控台視窗的情況下啟動，並附上 `assets\fullseye.ico` 圖示

之後可從開始功能表 / 桌面捷徑啟動 Studio。

> 若因執行原則而被阻擋，請加上 `-ExecutionPolicy Bypass`(已包含在上述指令中)。

---

## (d) Linux 安裝程式 + `.desktop` 啟動器

執行 `install/install.sh` 可在 Linux 環境中完成同等建置。

```bash
cd /path/to/imgevolve
bash install/install.sh
```

執行此指令碼後，大致會進行以下動作。

- 確認 `python3.11` 是否存在
- `pip install -e .`(含所需 extras)
- **建立 `.desktop` 啟動器** — 註冊以 `assets/fullseye.ico` 為圖示的桌面項目，以便從應用程式選單啟動 Fullseye Studio

之後可從桌面環境的應用程式清單啟動 Studio。

---

## (e) 最小配置 / 嵌入式(embedded Linux)

Fullseye 的 Python API 核心設計成 **僅靠 numpy + scipy** 即可運作；標準安裝也會帶有 Studio 與 Pillow。對於不使用 GUI、GPU、重量級後端的嵌入式用途，仍可只使用這部分 API。

```bash
python3.11 -m pip install -e .        # 標準安裝含 Studio/Pillow；不需要 torch/opencv
```

嵌入式用法要點：

- **輸入輸出完全以 numpy 陣列完成**。完全不需要檔案 I/O，可直接傳入從感測器/攝影機取得的 numpy 影格。

  ```python
  import fullseye, numpy as np
  frame = get_camera_frame()                       # 自行取得的 float64 gray [0,1]
  seg = fullseye.apply(frame, "otsu")              # 不需要寫入磁碟
  out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])
  ```

- **需要檔案 I/O 時**(`fullseye.load` / `fullseye.save`、`imgevolve.py run`、examples)，具備 **OpenCV 或 Pillow 其中之一** 即可運作(`imgio` 會自動回退)；Pillow 已是標準相依套件。
- 可以做到 **設計在開發機、執行在嵌入式機** 的分工。在開發機的 Studio 中建立管線並匯出 JSON，嵌入式機上只需 `FullseyeEngine.load("pipeline.json").run(frame)` 即可執行(不需要 GUI)。詳情請參見 [ENGINE.md](ENGINE.tw.md)。
- **感知堆疊**(stereo / terrain / flow / detect / registration / pose)同樣僅靠 numpy + scipy 運作(如 `fullseye.disparity_map`)。在機器人/視覺用途中無需額外相依套件即可使用。

> GPU(`torch`)終究只是 **批次加速的選用項目**。嵌入式的單張影像處理不需要它，即使不安裝，所有運算子也都能在 CPU 上運作。

---

## (f) 常見問題

| 症狀 | 原因 | 處理方式 |
|---|---|---|
| `ModuleNotFoundError: No module named 'fullseye'` | 未安裝 / 路徑未設定 | 執行 `pip install -e .`，或將儲存庫根目錄加入 `PYTHONPATH` |
| 找不到 `fullseye` / `fullseye-studio` 指令 | 主控台指令稿未註冊 | 執行 `pip install -e .`。若不安裝，可用 `py -3.11 imgevolve.py` / `py -3.11 studio.py` |
| Studio 啟動時出現 PySide6 的 ImportError | 標準相依套件損壞 | `pip install --force-reinstall fullseye` |
| 在 Linux 上啟動 Studio 時出現 `ImportError: libEGL.so.1` 等 | 缺少 Qt 所需的系統函式庫(pip 無法安裝) | Debian/Ubuntu: `sudo apt-get install -y libegl1 libgl1 libxkbcommon-x11-0 libdbus-1-3 libxcb-cursor0`(`libxcb-cursor0` 用於透過 xcb 在螢幕上顯示視窗;CI 以其餘 4 個確認 offscreen 啟動)。其他發行版請安裝對應的套件 |
| `apply` / `pipeline` 出現 `cannot read <path>` | 訊息會區分路徑不存在、權限不足與不支援/無法解碼的影像 | 確認路徑/目前目錄、讀取權限及 PNG/JPEG/BMP/TIFF（或其他已安裝的讀取器格式），再執行 `fullseye doctor` |
| `write_image` / `fullseye.save` 出現 `16-bit / float output needs opencv-python` | 只有 16 bit / float 的寫出(`depth=16` / `depth="float"`)需要 OpenCV；8 bit 的讀寫用 Pillow 即可 | `pip install -e ".[opencv]"`。8 bit 足夠時拿掉 `depth` |
| `list_ops` 中缺少預期的運算子 / `has` 顯示 unknown | 對應後端未安裝 | `fullseye has <op>` 會說出缺少的 extra，加入它(`opencv`/`wavelets`/`extra` 等)。scikit-image 是標準相依套件，`skimage` 是空的相容別名(加入也不會改變什麼) |
| GPU 批次(`accel`/`bench`)在 CPU 上很慢 | `torch` 為 CPU 版本 | GPU 上請使用 `--device cuda`。CPU 上單純的逐點運算因轉換成本而處於劣勢(設計本就如此) |
| Studio 的 3D surface 無法開啟 | 缺少 `QtDataVisualization` | 屬盡力而為(best-effort)功能。依賴 PySide6 的版本/組態，缺少時會靜默跳過 |

### 影像 I/O 的相依關係(重要)

檔案讀寫所需的後端會因路徑而異。

| 路徑 | 所需後端 |
|---|---|
| `fullseye.load` / `fullseye.save`(= `imgio`)、`imgevolve.py run`、examples | **OpenCV 或 Pillow**(擇一即可 / 自動回退) |
| `imgevolve.py apply` / `pipeline` | **OpenCV 或 Pillow**(經由同一個 `imgio`) |
| `fullseye.read_image` / `fullseye.write_image`(API) | **OpenCV 或 Pillow**(經由同一個 `imgio`；只有 16 bit / float 的寫出需要 OpenCV) |

直接傳入 numpy 陣列的 `apply` / `run_pipeline` / `FullseyeEngine.run`，**完全不需要任何影像 I/O 後端**(僅靠核心的 numpy + scipy 即可運作)。

### 整數影像驗證模式

| 輸入 | 預設 `on_error="fallback"` | 驗證時 `on_error="raise"` |
|---|---|---|
| `uint8` / `uint16` / `bool` | 轉換為 float64 `[0,1]` 後繼續，並在警告與台帳中記錄 | 在入口拒絕；呼叫 `fullseye.apply(img, "gaussian", on_error="raise")` |
| float64 `[0,1]` | 原樣執行 | 原樣執行 |

---

## 執行確認

```powershell
py -3.11 imgevolve.py coverage        # 誠實的覆蓋數量(HALCON 全 2,313 個運算子中已做真實實作的數量)
py -3.11 imgevolve.py ops --search edge
py -3.11 -c "import fullseye; print(fullseye.version(), len(fullseye.op_names()), 'ops')"
```

PyPI wheel 的 `coverage` 會以 exit 0 結束，並說明詳細章節報告需要 checkout 專用的
`data/halcon_operators.json`。它會指向 wheel 可用的 `fullseye ops`、`fullseye has` 與
`fullseye doctor`；需要詳細報告時請在 checkout 中執行。

上面的確認指令會顯示目前的 `fullseye.version()` 與 `op_names()` 值。這些值會隨版本發行而變動，因此文件不固定寫入數字。
