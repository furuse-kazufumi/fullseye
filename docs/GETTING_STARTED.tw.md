---
title: "快速上手（5 分鐘跑起來）"
description: "本頁說明如何安裝Fullseye，並在五分鐘內執行第一個運算子。"
lang: zh-Hant
---
<!-- i18n-source-sha: 7693852089ab -->
# 快速上手（5 分鐘跑起來）

<!-- i18n-switcher -->
[日本語](./GETTING_STARTED.md) · [English](./GETTING_STARTED.en.md) · [简体中文](./GETTING_STARTED.zh.md) · **繁體中文** · [한국어](./GETTING_STARTED.ko.md) · [Deutsch](./GETTING_STARTED.de.md) · [हिन्दी](./GETTING_STARTED.hi.md)


## 哪個入口適合你的工作(3 個入口)

Fullseye 涵蓋範圍很廣，如果不能先決定「第一個要打開哪一個」，就會卡住。這裡列出的
不是新寫的展示範例，而是**關卡(gate)每次都會執行的範例**(一旦失敗 CI 就會變紅)。

| 入口 | 適合對象 | 5 分鐘:先跑起來 | 30 分鐘:深入內部 | 半天:用自己的資料 |
|---|---|---|---|---|
| **可解釋的外觀檢測** | 檢測·品質保證 | `python -m examples.poc_solder_fillet_aoi` 錫膏(fillet)AOI | `python -m examples.poc_fabric_defect` 把漏檢與誤判分開計算 | [CAPABILITIES.md](CAPABILITIES.md) 的「發現」→ 在 Studio 中用自己的影像 |
| **面向機器人的 3-D** | 機器人·3-D 量測 | `python -m examples.perception_pipeline` 立體視覺→深度→點雲→可通行性 | `python -m examples.grasp_pose` 將點雲對齊模型，得到 6-DoF 姿態與夾取方向 | [EXAMPLES_3D.md](EXAMPLES_3D.md) → 輸入自己的點雲/網格 |
| **以物理為基礎的非破壞檢測** | X 光·光學·計量 | `python -m examples.ct_reconstruction` 投影→重建→尺寸(mm)與缺陷數 | `python -m examples.poc_ct_void_morphology` 為什麼「合格/不合格」這一個數字對形狀是盲目的 | [CAPABILITIES.md](CAPABILITIES.md) 的「成形」→ 用自己的體積資料 |

從 PyPI 安裝後，`python -m examples.<name>` 指令可在任意工作資料夾執行。使用 clone 時，請在 clone 根目錄執行對應的 `py -3.11 examples/<name>.py` 指令。

範例使用合成場景或已知尺寸檢查結果。部分 PoC 也會輸出對照基線。[MATURITY.md](MATURITY.md) 記錄執行的檢查以及何處使用真實資料。
若只想查看數值而不寫入圖表，請設定環境變數 `FULLSEYE_FIGURES=off`。

---

這是讓 Fullseye(內部代號 imgevolve)以最短路徑跑起來的指南。依照**安裝 → 建立第一個流水線 → 執行 → 檢視結果**的順序，走一條不會卡住的路線。更詳細的環境建置請見 [INSTALL.md](INSTALL.tw.md)，Studio 的完整功能請見 [STUDIO_GUIDE.md](STUDIO_GUIDE.tw.md)，從程式呼叫請見 [ENGINE.md](ENGINE.tw.md)。

Fullseye 是一個**以 numpy 陣列作為輸入輸出的影像處理運算子函式庫**，其上搭載了 **類似 HDevelop 的視覺化流水線設計環境（Fullseye Studio）** 與 **執行期環境（FullseyeEngine）**。用 HALCON/HDevelop 的說法來說，就是「在 HDevelop 中建立流程，在 HDevEngine 中從自己的應用程式呼叫」這種兩段式架構，原封不動用 Python + numpy 重現出來。

---

## 1. 安裝（1 分鐘）

前提: **Python 3.11**（Windows 用 `py -3.11`，Linux 用 `python3.11`）。

```powershell
py -3.11 -m pip install fullseye
python -m fullseye --version
```

核心 API 以 **numpy 與 scipy** 運作。標準 `pip install fullseye` 還會一併安裝 Studio 的 PySide6-Essentials、影像 I/O 的 Pillow、scikit-image 等（直接相依套件的清單見 `pyproject.toml` 的 `dependencies`）。只有 OpenCV、PyWavelets、mahotas / SimpleITK 等較重後端是選配；未安裝時僅該後端專屬的運算子會停用（優雅降級）。

```powershell
py -3.11 -m pip install "fullseye[opencv]" # OpenCV 專用影像 API 與 cv_* 運算子
python -m studio                           # 標準安裝後即可啟動 Studio
```

extras 的清單與說明整理在 [INSTALL.md](INSTALL.tw.md)。`gui` 與 `pil` 是相容舊安裝命令的空別名。

安裝後的步驟也可以在終端機中閱讀。`fullseye guide` 以英文或日文輸出最初的步驟（Studio、尋找運算子、在自己的影像上執行管線、MCP、文件搜尋、`fullseye doctor`）（`--lang en` / `--lang ja`），`fullseye guide --for-llm` 則以給 AI 代理的 Markdown 輸出同樣的步驟。`fullseye guide --mcp-config <client>` 輸出要貼到 MCP 用戶端的伺服器項目（`<client>` = `generic` / `qwen` / `claude` / `gemini` / `cursor` / `vscode` / `copilot-cli` / `codex`；`codex` 為 TOML，其餘為 JSON）。指令不在 PATH 中時，使用 `python -m fullseye guide`。不帶參數的 `fullseye` 只會輸出一頁簡短的入門指引。

如果 MCP 伺服器會拒絕透過 `PYTHONPATH` 選取的套件，指南會在標準錯誤中提示。用同一個 Python 執行 `pip install -e .` 或安裝 wheel 後再使用設定。

開發Fullseye時，請clone儲存庫並使用editable install：

```powershell
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
py -3.11 -m pip install -e .
```

> 也可以不安裝直接試用。把儲存庫根目錄（`<path-to-fullseye>`）設為工作目錄，並將該路徑加入環境變數 `PYTHONPATH`，`import fullseye` 就能運作。不過 `fullseye` / `fullseye-studio` 這兩個指令（主控台腳本）只有執行過 `pip install -e .` 之後才能使用。

---

### 在 Windows PowerShell 中執行程式範例

在 PowerShell 中直接貼上多行 Python 程式碼時，shell 可能會解讀其中的引號。請使用以下其中一種可靠形式。

```powershell
# 最可靠：將範例儲存為 first_run.py
py -3.11 first_run.py

# 不想儲存檔案時：把 here-string 傳給 Python 的標準輸入
@'
import fullseye
print(fullseye.op_names()[:3])
'@ | python -
```

## 2. 先執行 1 個運算子（Python）

```python
import fullseye, numpy as np

frame = np.clip(np.random.default_rng(0).random((64, 64)), 0, 1)   # gray H×W in [0,1]

edges = fullseye.apply(frame, "sobel_amp")     # image → image（梯度強度）
seg   = fullseye.apply(frame, "otsu")          # image → region（0/1 二值）
n     = fullseye.apply(seg,   "count_obj")     # region → feature（物件數＝Python float）
print(n)                                       # 例如: 25.0
```

> **參數順序是 `apply(image, name, a, b)`** — 第 1 個參數是陣列，第 2 個參數是運算子名稱。反過來傳的話，
> 從 0.1.9 起會以 `TypeError: ... arguments look swapped` 中止（0.1.8 之前會出現 numpy 的
> 「truth value of an array is ambiguous」這種不相關的錯誤）。
> `a`/`b` 必須是 0..1 之間的有限值。字串·`None`·NaN 會立即觸發 `TypeError`/`ValueError`，超出範圍的值會被截斷並記錄到台帳中。

- `apply(image, name, a=0.5, b=0.5)` 用來套用**單一運算子**。`name` 可以是**運算子名稱**（例如 `gaussian`），也可以是**HALCON 別名**（例如 `gauss_filter`），兩者都能被解析。
- `a`、`b` 是每個運算子擁有的 **2 個旋鈕（0.0～1.0）**。意義因運算子而異（半徑、閾值、σ 等）。
- 輸出資料種類由運算子決定: `image`（灰階）/ `region`（二值）/ `feature`（純量 float）/ `color`（RGB）/ `contour`（XLD）/ `volume`（3D）。
- **失敗時會怎樣**（自 2026-09-03 起）: 預設 `on_error="fallback"` 之下，即使運算子內部失敗，也會回傳與型別相符的無害值（例如影像會回傳輸入的副本），並且**每個運算子只會跳出一次** `FullseyeFallbackWarning`。什麼發生了多少次備援，可用 `fullseye.fallbacks()` / `fullseye.fallback_counts()` 確認。傳入 `on_error="raise"`（或設定環境變數 `FULLSEYE_ON_ERROR=raise`）則會變成**fail-closed**，運算子真正的例外、dtype 違規（整數/bool 影像）、GPU 核心失敗都會原封不動拋出。**資料種類不一致只會被部分偵測到**（例如把 RGB `(H,W,3)` 傳給 2-D 運算子會被當作體積資料處理，即使在 `raise` 模式下也不會報錯 —— 見 `docs/KNOWN_ISSUES.md` #32-4）。在 CI 或驗證中建議使用 `raise`。
整數影像的處理方式如下。

| 輸入 | 預設 `on_error="fallback"` | 驗證時 `on_error="raise"` |
|---|---|---|
| `uint8` / `uint16` / `bool` | 轉換為 float64 `[0,1]` 後繼續，並在警告與台帳中記錄 | 在入口拒絕；例如 `fullseye.apply(img, "gaussian", on_error="raise")` |
| float64 `[0,1]` | 原樣執行 | 原樣執行 |

`examples/quickstart.py` 會先執行 API 階段。Wheel 不包含 checkout 專用的
`baseline.py` / `evolve.py` / `codegen.py` / `difftest.py`，因此會顯示
`checkout-only stages skipped`，完成 API 階段後成功結束；checkout 會執行全部四個階段。

- **多輸入運算子**（`add_image` / `union2` 等，在 `list_ops()` 中 `tier == "nary"`）需要**以清單形式**傳入輸入: `fullseye.apply([img1, img2], "add_image")`。
- **樣板比對**（`ncc_locate` / `shape_locate`）透過 `template=` 傳入要尋找的影像: `corr, row, col = fullseye.apply(img, "ncc_locate", template=patch)`（傳回的 row/col 是比對位置的**中心**）。沒有樣板時會傳回 no-match 的 `[0, 0, 0]`。

可以用下面的方式查詢有哪些運算子。

```python
fullseye.op_names()                 # 全部已註冊的運算子名稱
fullseye.list_ops(search="edge")    # 依名稱 / HALCON 名稱 / 分類做部分比對搜尋
fullseye.list_ops(data_kind="region")  # 依輸入資料種類篩選
fullseye.categories()               # 分類清單
```

既有的 `sort=` 呼叫仍可執行，並會提示淘汰。新程式碼請使用 `data_kind=`。

---

## 3. 建立流水線（串接多個運算子）

把多個運算子依序串接起來就是「流水線」。陣列會依序流經每一段並傳回最終結果。

```python
# 所有階段共用同一組 a, b（與 CLI 相同的形式）
out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])

# 每個階段想用不同旋鈕時（用 (name, a, b) 元組指定）
out = fullseye.run_pipeline(frame, [("gaussian", 0.3, 0.5), ("otsu", 0.4, 0.5)])
```

這是「smooth（平滑）→ 邊緣強度 → Otsu 二值化」，從影像產生二值邊緣圖的典型範例。可用 `recipes.names()` 查看內建配方清單。

```python
import recipes
recipes.names()                                   # 配方名稱一覽
stages = recipes.stages("Edge — Sobel + Otsu")    # [(op, a, b), ...]
out = fullseye.run_pipeline(frame, stages)
```

---

## 4. 視覺化建構（Fullseye Studio）

不用寫程式，搜尋並排列運算子，用滑桿調整旋鈕，一段一段執行並即時檢視中間結果來建構流水線。Studio 屬於標準安裝。第一次在互動終端執行 `fullseye` 或 `fullseye-studio` 時，會一次性註冊到 Windows 開始選單或 Linux 應用程式選單；用 `FULLSEYE_NO_SHORTCUTS=1` 或 Studio 設定的 `shortcuts/auto_register=false` 可退出。

```powershell
python -m studio            # 已安裝的模組，可從任何工作資料夾啟動
```

由 3 個面板構成。

- **左側（Operators）**: 依分類 / 搜尋縮小運算子範圍，**雙擊插入**（Edit ▸ Focus operator search = **Ctrl+F** 定位到搜尋欄）。範例流水線也可以從這裡載入。**Insert（＋）與 HDevelop 的運算子視窗相同**，在流水線中新增一段的同時，會在 Program 視窗的游標位置寫入一行 `op (a, b)`（數值為 `repr` 的全精度。若 Program 中有尚未套用的手動編輯，只會插入這一行，需要 Apply 才會生效）。
- **中央（Pipeline）**: 已排列階段的清單。可拖曳或用 Ctrl+↑/↓ 調整順序，調整選取階段的**旋鈕 a / b**。旋鈕永遠是 0..1 的值，但**對於有專屬顯示規格的運算子（`param_specs.py`）可依實際單位操作** — `gaussian` 用 σ（px，滑桿 + 帶單位的數值輸入框），`median` 用 3/5/7/9 的下拉選單選核心大小，`reg_erode` 用整數輸入框指定疊代次數，`aug_barrel` 的 b 用「pincushion」核取方塊表示。右側的 0..1 數值輸入框永遠是原始值（供精確輸入）。這些規格是依 ops.py 中的換算公式（如 `0.3 + 2.7·a`）手寫，並透過測試與實作互相核對（`tests/test_studio_params.py`）。沒有規格的運算子仍是原本的 2 個 0..1 滑桿。階段清單也會以顯示單位書寫（`gaussian (blur σ=1.08 px, b=–)`）。**Reset（Home）→ Step（Ctrl+→）→ Run all（Ctrl+Enter）**可逐段執行，也可以一次執行到底。
- **右側（Image / Perception / Analysis）**: 縮放/平移顯示結果影像、直方圖、Inspector（檢查 image / region / feature 的值）、v14 的感知面板（光流 / 立體深度等）。**在影像檢視上按右鍵**可執行 Fit / 1:1 / Zoom / Save result / Save view as shown / Copy / Display mode / 3D surface（與選單相同的動作）。另外開啟的繪圖視窗也附有 Fit·1:1·±·Save 的小工具列與相同的右鍵選單，3-D 檢視器（Ctrl+4）可透過右鍵切換 Reset view / 第一人稱(透視) / Wireframe / Save screenshot。

建好的流水線可用 **Export（Ctrl+E）** 匯出為 `--ops` 字串或 Python 程式碼，也可用 **Save pipeline（Ctrl+Shift+S）** 儲存為 JSON。完整功能與快捷鍵請見 [STUDIO_GUIDE.md](STUDIO_GUIDE.tw.md)，應用程式內按 **Ctrl+F1** 顯示快捷鍵一覽，按 **F1** 顯示目前所選 op 的說明。

---

## 5. 執行已儲存的流水線（CLI / 程式）

在 Studio 中用 `Save pipeline` 儲存的 JSON(或 `--ops` 字串)，可以原封不動對檔案執行。這就是相當於 HDevEngine 的「不需重寫已設計好的內容即可執行」的路徑。

請在空的工作目錄中執行本例。用第一個 Python 範例中的 `frame` 產生輸入影像，並用 Python 將流程儲存成 JSON。

```python
eng = fullseye.FullseyeEngine.from_ops("gaussian,sobel_amp,otsu")
eng.save("edge.json")
fullseye.write_image("in.png", frame)
```

```powershell
# 檢查已儲存 JSON 的 I/O 與各階段（不使用影像，僅做結構檢查）
python -m fullseye run edge.json --describe

# 套用到影像並儲存結果
python -m fullseye run edge.json in.png --out result.png

# 逐段儲存結果（step_00.png, step_01.png, ...）
python -m fullseye run edge.json in.png --stepwise --out step.png

# 把流水線匯出為獨立的 Python 函式
python -m fullseye run "gaussian,sobel_amp,otsu" --to-python
```

從程式執行時使用 `FullseyeEngine`（詳見 [ENGINE.md](ENGINE.tw.md)）。

```python
import fullseye
eng = fullseye.FullseyeEngine.load("edge.json")     # or .from_ops("gaussian,sobel_amp,otsu")
print(eng.input_kind(), "->", eng.output_kind())    # image -> region
out = eng.run(frame)                                # numpy in, numpy out
steps = eng.run_stepwise(frame)                     # 各階段的中間結果（清單）
```

---

## 6. 用 CLI 逐一套用

想直接處理影像檔案時，用 CLI 更方便（影像 I/O 需要 OpenCV 或 Pillow）。

```powershell
python -m fullseye ops --search edge                    # 搜尋運算子
python -m fullseye has gauss_filter                     # 該 HALCON 名稱是否已實作 + 呼叫方式
python -m fullseye apply gauss_filter in.png out.png --a 0.6
python -m fullseye pipeline in.png out.png --ops "gaussian,sobel_amp,otsu"
```

`apply` / `pipeline` 在各階段共用相同的 `--a` / `--b`。想在每個階段使用不同旋鈕時，請使用上面的 `run_pipeline`（Python）或 Studio。

`python -m fullseye coverage` 的分章報告需要 `data/halcon_operators.json`。在儲存庫根目錄執行 `python tools/halcon_scrape.py`，需要連線從 MVTec 下載該表。沒有該表時，coverage 會報告隨附的 HALCON 名稱數量，`ops --search`、`has` 和 `doctor` 可離線執行。
若有需要處理的問題，例如已安裝的發行套件與匯入的原始碼不一致，`python -m fullseye doctor` 會回傳非零結束碼。

---

## 遇到問題時

| 症狀 | 處理方式 |
|---|---|
| `ModuleNotFoundError: No module named 'fullseye'` | 執行 `pip install -e .`，或把儲存庫根目錄加入 `PYTHONPATH` |
| 沒有 `fullseye` / `fullseye-studio` 指令 | 請用安裝 Fullseye 的 Python 執行 `python -m fullseye ...` / `python -m studio`；工作資料夾中不需要原始碼檔案 |
| Studio 無法啟動 | 標準相依套件損壞。`pip install --force-reinstall fullseye` |
| `apply` / `pipeline` 出現 `cannot read ...` | 訊息會區分路徑不存在、權限失敗與不支援/無法解碼的格式。確認路徑/目前目錄、權限及 PNG/JPEG/BMP/TIFF（或其他已安裝的讀取器格式），再執行 `fullseye doctor` |
| 額外後端的運算子顯示為「unknown」 | 該後端尚未安裝。`python -m fullseye has <op>` 會說出缺少的 extra，追加 `.[opencv]` `.[wavelets]` `.[extra]` 等(scikit-image 是標準相依套件，`.[skimage]` 是空的相容別名) |

更詳細的疑難排解請參考 [INSTALL.md](INSTALL.tw.md)。

## 接下來閱讀

- **[INSTALL.md](INSTALL.tw.md)** — 環境建置完全指南（extras 的使用區分、Windows/Linux 安裝程式、最小配置·嵌入）
- **[STUDIO_GUIDE.md](STUDIO_GUIDE.tw.md)** — Fullseye Studio 完全指南
- **[ENGINE.md](ENGINE.tw.md)** — FullseyeEngine（設計 → 執行）指南
- **[C_API.md](C_API.md)** — 從 C / C++ 呼叫（已確認的編譯器、Windows 步驟、最小範例） _(ja)_
- **[README.md](README.tw.md)** — 文件索引
