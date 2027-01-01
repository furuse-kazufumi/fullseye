---
title: "インストール / 環境構築 完全ガイド"
description: "Fullseyeのインストール方法、追加依存関係、導入確認を説明します。"
lang: ja
---
# インストール / 環境構築 完全ガイド

<!-- i18n-switcher -->
**日本語** · [English](./INSTALL.en.md) · [简体中文](./INSTALL.zh.md) · [繁體中文](./INSTALL.tw.md) · [한국어](./INSTALL.ko.md) · [Deutsch](./INSTALL.de.md) · [हिन्दी](./INSTALL.hi.md)

Fullseye（作業名 imgevolve）を、開発機から組み込み Linux まで、目的に応じて構築するためのガイドです。5 分で動かすだけなら [GETTING_STARTED.md](GETTING_STARTED.md) が近道です。

Fullseye の Python API の核は **numpy + scipy** で動きます。標準の `pip install fullseye` は Studio
（PySide6-Essentials）と Pillow も導入し、重い画像処理バックエンドは optional のままです。追加バックエンドが無くても、そのバックエンド固有のオペレータだけが無効になります（graceful degradation）。

### 1.4.3 wheel と標準依存（実測）

PyPI の `fullseye-1.4.3-py3-none-any.whl` は **56,924,231 bytes（54.29 MiB）**です。
標準インストールの直接依存は次のとおりです。

`numpy`, `scipy`, `threadpoolctl`, `PySide6-Essentials`, `Pillow`, `scikit-image`, `imageio`,
`imageio-ffmpeg`, `tifffile`, `soundfile`, `pygltflib`, `laspy`, `lazrs`, `pypcd4`, `openpyxl`,
`pandas`, `trimesh`, `numpy-stl`, `mrcfile`, `pynrrd`, `nibabel`, `matplotlib`, `pyserial`,
`pymodbus`, `zxing-cpp`, `paho-mqtt`, `asyncua`, `pybind11`（必要な版は `pyproject.toml`）。

`[all-cpu]` は CPU だけの明示的な集合です。既存の `[all]` は互換性のため意味を変えず、
CUDA 用の `torch` / `kornia` / CuPy も含みます。`[all]` を入れた venv の容量は 1.2.1 の実測で
**2,401,711,170 bytes（2.237 GiB、約 2.2 GiB）**でした。CUDA の無い PC では
`py -3.11 -m pip install "fullseye[all-cpu]"` を選んでください。

---

## (a) 前提

| 項目 | 要件 |
|---|---|
| Python | **3.11**（`pyproject.toml` の `requires-python = ">=3.11"`。開発・検証は 3.11） |
| 実行コマンド | Windows: `py -3.11` / Linux: `python3.11` |
| 標準依存 | `numpy>=2.0`, `scipy>=1.13`, `PySide6-Essentials>=6.5,!=6.12.0`, `Pillow>=13.0`（`pip install -e .` で自動導入） |
| OS | Windows 10/11、Linux（組み込み含む）。macOS も Python が動けば可 |

---

## (b) pip install（extras の意味と使い分け）

リポジトリ直下で editable install します。

```powershell
cd <path-to-fullseye>
py -3.11 -m pip install -e .            # 標準: Python API + Studio + Pillow。optional backend の要る op は不足の extra を言う
```

追加バックエンドは **extras** で選びます（`pyproject.toml` の `[project.optional-dependencies]` が実体）。

<!-- extras-table:start -->
| extras | pyproject.toml が追加する依存 |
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

Intel Mac (macOS x86_64) では handpose を使えません。mediapipe 0.10.30 以上に Intel Mac 用 wheel がないためです。


Studio の標準要件は `PySide6-Essentials>=6.5,!=6.12.0` です。Linux で SIGABRT が再現した 6.12.0 は除外しています。

使い分けの目安:

```powershell
# 実務でよく使う最小＋画像 I/O（Studio は標準で入る）
py -3.11 -m pip install -e ".[opencv]"

# 以前の指定も互換のため有効（gui は空の別名）
py -3.11 -m pip install -e ".[opencv,gui]"

# フル装備（Studio はすでに標準依存）
py -3.11 -m pip install -e ".[all]"

# GPU バッチ経路も試す（要 CUDA 対応 torch）
py -3.11 -m pip install -e ".[gpu]"
```

> Studio と Pillow は標準依存です。`gui` / `pil` は既存の install 指定を壊さないための空の互換別名です。

インストールが成功すると、次の **4 つのコンソールスクリプト**が使えるようになります（`[project.scripts]`）。

| コマンド | 実体 | 相当する直接実行 |
|---|---|---|
| `fullseye` | `imgevolve:main`（CLI） | `py -3.11 imgevolve.py ...` |
| `fullseye-studio` | `studio:main`（GUI） | `py -3.11 studio.py` |
| `fullseye-rag` | `fullseye.rag_setup:main`（Claude Code の RAG skill を入れる） | `py -3.11 -m fullseye.rag_setup` |
| `fullseye-mcp` | `fullseye.mcp.server:command`（MCP の stdio サーバ） | `py -3.11 -P -m fullseye.mcp` |

未インストールで試したい場合は、リポジトリ直下を `PYTHONPATH` に通せば `import fullseye` は動きます（コンソールスクリプトは使えません）。

```powershell
$env:PYTHONPATH = "<path-to-fullseye>"
py -3.11 -c "import fullseye; print(fullseye.version())"
```

`pip install fullseye` 後、端末から最初に `fullseye` または `fullseye-studio` を実行すると、Windows はスタートメニュー、Linux はアプリケーションメニューへ **Fullseye Studio** を一度だけ登録します。仮想環境ならその Python を指します。利用者が削除した登録は作り直しません。画面には次の 1 行が出ます。

```text
スタートメニューに Fullseye Studio を登録しました(外す: fullseye-studio --remove-shortcuts)
```

止めるには `FULLSEYE_NO_SHORTCUTS=1` を設定するか、`FULLSEYE_STUDIO_SETTINGS` が指す INI（Linux の既定は `~/.config/Fullseye/Studio.conf`）に次を書きます。CI、端末の無い実行、Windows のスタートメニューを隠す管理者ポリシーでは作りません。詳しい任意設定は `fullseye setup` で行います。

```ini
[shortcuts]
auto_register=false
```

---

## (c) Windows インストーラ

`install\install.ps1` を実行すると、環境構築とデスクトップ連携が一括で行われます（PowerShell）。

```powershell
cd <path-to-fullseye>
powershell -ExecutionPolicy Bypass -File install\install.ps1
```

このインストーラを実行すると、おおよそ次が行われます。

- Python 3.11 の存在確認
- `pip install -e .`（必要な extras 込み）による Fullseye の導入
- **Fullseye Studio のショートカット（`Fullseye Studio.lnk`）の作成** — コンソール窓を出さずに起動できるよう `pyw.exe` 経由で登録され、`assets\fullseye.ico` のアイコンが付きます

以後、スタートメニュー / デスクトップのショートカットから Studio を起動できます。

> 実行ポリシーで止まる場合は `-ExecutionPolicy Bypass` を付けてください（上記コマンドに含まれています）。

---

## (d) Linux インストーラ + `.desktop` ランチャ

`install/install.sh` を実行すると、Linux 環境で同等の構築が行われます。

```bash
cd /path/to/imgevolve
bash install/install.sh
```

このスクリプトを実行すると、おおよそ次が行われます。

- `python3.11` の存在確認
- `pip install -e .`（必要な extras 込み）
- **`.desktop` ランチャの作成** — アプリケーションメニューから Fullseye Studio を起動できるよう、`assets/fullseye.ico` をアイコンにしたデスクトップエントリが登録されます

以後、デスクトップ環境のアプリ一覧から Studio を起動できます。

---

## (e) 最小構成 / 組み込み（embedded Linux）

Fullseye の Python API の核は **numpy + scipy だけ**で動くよう作られています。標準インストールは Studio と Pillow も入れます。GUI・GPU・重いバックエンドを使わない組み込み用途でも、使うのはこの API の部分だけで済みます。

```bash
python3.11 -m pip install -e .        # 標準インストールは Studio/Pillow を含む。torch/opencv は不要
```

組み込みでの使い方の要点:

- **numpy 配列で入出力が完結**します。ファイル I/O を一切介さずに、センサ/カメラから得た numpy フレームを直接渡せます。

  ```python
  import fullseye, numpy as np
  frame = get_camera_frame()                       # 自前で取得した float64 gray [0,1]
  seg = fullseye.apply(frame, "otsu")              # ディスクへの書き出し不要
  out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])
  ```

- **ファイル I/O が必要なとき**（`fullseye.load` / `fullseye.save`、`imgevolve.py run`、examples）は、標準依存の Pillow が使えます。OpenCV が必要なのは `cv_*` 系と、16 bit / float での書き出し（`depth=16` / `depth="float"`）だけです。
- **設計は開発機、実行は組み込み機**という分業ができます。開発機の Studio でパイプラインを組んで JSON を書き出し、組み込み機では `FullseyeEngine.load("pipeline.json").run(frame)` で実行するだけ（GUI 不要）。詳細は [ENGINE.md](ENGINE.md)。
- **知覚スタック**（stereo / terrain / flow / detect / registration / pose）も numpy + scipy で動きます（`fullseye.disparity_map` など）。ロボット/ビジョン用途で追加依存なしに使えます。

> GPU（`torch`）はあくまで **バッチ高速化の opt-in** です。組み込みの単画像処理では不要で、入れなくてもすべてのオペレータが CPU で動きます。

---

## (f) よくあるトラブル

| 症状 | 原因 | 対処 |
|---|---|---|
| `ModuleNotFoundError: No module named 'fullseye'` | 未インストール／パス未設定 | `pip install -e .`、または `PYTHONPATH` にリポジトリ直下を追加 |
| `fullseye` / `fullseye-studio` コマンドが見つからない | コンソールスクリプト未登録 | `pip install -e .` を実行。未インストールなら `py -3.11 imgevolve.py` / `py -3.11 studio.py` |
| Studio 起動時に PySide6 の ImportError | 標準依存の破損 | `pip install --force-reinstall fullseye` |
| Linux で Studio 起動時に `ImportError: libEGL.so.1` など | Qt が使うシステムライブラリの不足(pip では入らない) | Debian/Ubuntu: `sudo apt-get install -y libegl1 libgl1 libxkbcommon-x11-0 libdbus-1-3 libxcb-cursor0`(`libxcb-cursor0` は画面に窓を出す xcb 起動に要る。CI は残りの 4 つで offscreen 起動を確かめている)。他のディストリでは対応するパッケージ |
| `apply` / `pipeline` で `cannot read <path>` | メッセージで、存在しないパス・権限不足・対応形式でない/壊れた画像を区別 | パスとカレントディレクトリ、読み取り権限、PNG/JPEG/BMP/TIFF 等を確認し、`fullseye doctor` を実行 |
| `write_image` / `fullseye.save` で `16-bit / float output needs opencv-python` | 16 bit / float の書き出し（`depth=16` / `depth="float"`）だけは OpenCV が要る。8 bit の読み書きは Pillow で動く | `pip install -e ".[opencv]"`。8 bit で足りるなら `depth` を外す |
| `list_ops` に期待したオペレータが無い / `has` が unknown | 該当バックエンド未導入 | `fullseye has <op>` が足りない extra を言うので、それ（`opencv`/`wavelets`/`extra` 等）を追加。scikit-image は標準依存で、`skimage` は空の互換別名（足しても変わらない） |
| GPU バッチ（`accel`/`bench`）が CPU で遅い | `torch` が CPU 版 | GPU では `--device cuda`。CPU では自明な pointwise は変換コストで不利（設計どおり） |
| Studio の 3D surface が開かない | `QtDataVisualization` 不在 | best-effort 機能。PySide6 のバージョン/構成に依存し、無ければ静かにスキップ |

### 画像 I/O の依存関係（重要）

ファイル読み書きの必要バックエンドは経路によって異なります。

| 経路 | 必要バックエンド |
|---|---|
| `fullseye.load` / `fullseye.save`（= `imgio`）、`imgevolve.py run`、examples | **OpenCV または Pillow**（どちらか一方でよい／自動フォールバック） |
| `imgevolve.py apply` / `pipeline` | **OpenCV または Pillow**（同じ `imgio` を通る） |
| `fullseye.read_image` / `fullseye.write_image`（API） | **OpenCV または Pillow**（同じ `imgio` を通る。16 bit / float の書き出しだけ OpenCV） |

numpy 配列を直接渡す `apply` / `run_pipeline` / `FullseyeEngine.run` は、**画像 I/O バックエンドを一切必要としません**（コアの numpy + scipy だけで動く）。

### 整数画像の確認モード

| 入力 | 既定 `on_error="fallback"` | 検証 `on_error="raise"` |
|---|---|---|
| `uint8` / `uint16` / `bool` | float64 `[0,1]` に変換して続行し、警告と台帳に記録 | 入口で拒否。`fullseye.apply(img, "gaussian", on_error="raise")` のように呼ぶ |
| float64 `[0,1]` | そのまま実行 | そのまま実行 |

---

## 動作確認

```powershell
py -3.11 imgevolve.py coverage        # honest な被覆数（HALCON 全 2,313 演算子のうち genuine に実装した数）
py -3.11 imgevolve.py ops --search edge
py -3.11 -c "import fullseye; print(fullseye.version(), len(fullseye.op_names()), 'ops')"
```

PyPI wheel の `coverage` は exit 0 で、詳細な章別集計に必要な checkout 専用の
`data/halcon_operators.json` が無いことと、代わりに使える `fullseye ops` / `fullseye has` /
`fullseye doctor` を表示します。詳細レポートが必要なときだけ checkout で実行してください。

上の確認コマンドが現在の `fullseye.version()` と `op_names()` の値を表示します。版や登録数はリリースごとに変わるため、文書には固定値を置いていません。
