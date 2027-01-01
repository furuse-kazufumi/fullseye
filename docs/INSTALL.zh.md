---
title: "安装 / 环境搭建完全指南"
description: "本页说明Fullseye的安装方式、可选依赖项和验证步骤。"
lang: zh-CN
---
<!-- i18n-source-sha: c3591fed03ed -->
# 安装 / 环境搭建完全指南

<!-- i18n-switcher -->
[日本語](./INSTALL.md) · [English](./INSTALL.en.md) · **简体中文** · [繁體中文](./INSTALL.tw.md) · [한국어](./INSTALL.ko.md) · [Deutsch](./INSTALL.de.md) · [हिन्दी](./INSTALL.hi.md)


面向从开发机到嵌入式 Linux、按用途搭建 Fullseye(工作代号 imgevolve)的指南。若只想在 5 分钟内跑起来，[GETTING_STARTED.md](GETTING_STARTED.zh.md) 是更快的路径。

Fullseye 的 Python API 核心使用 **numpy + scipy**。标准的 `pip install fullseye` 还会安装 Studio（PySide6-Essentials）和 Pillow；重量级图像处理后端仍为可选。没有额外后端时，只会禁用该后端专属的算子（优雅降级）。

---

### 1.4.3 wheel 与标准依赖（实测）

PyPI 上的 `fullseye-1.4.3-py3-none-any.whl` 为 **56,924,231 bytes（54.29 MiB）**。
标准安装直接包含 `numpy`、`scipy`、`threadpoolctl`、`PySide6-Essentials`、`Pillow`、
`scikit-image`、`imageio`、`imageio-ffmpeg`、`tifffile`、`soundfile`、`pygltflib`、`laspy`、
`lazrs`、`pypcd4`、`openpyxl`、`pandas`、`trimesh`、`numpy-stl`、`mrcfile`、`pynrrd`、
`nibabel`、`matplotlib`、`pyserial`、`pymodbus`、`zxing-cpp`、`paho-mqtt`、`asyncua`、`pybind11`。
`all-cpu` 是明确的 CPU 集合；现有 `all` 继续包含 Torch/Kornia/CuPy。1.2.1 时实测 `all` 环境为
**2,401,711,170 bytes（2.237 GiB，约 2.2 GiB）**。没有 CUDA 的电脑请选择
`py -3.11 -m pip install "fullseye[all-cpu]"`。

## (a) 前提条件

| 项目 | 要求 |
|---|---|
| Python | **3.11**(`pyproject.toml` 中 `requires-python = ">=3.11"`；开发与验证使用 3.11) |
| 执行命令 | Windows: `py -3.11` / Linux: `python3.11` |
| 标准依赖 | `numpy>=2.0`, `scipy>=1.13`, `PySide6-Essentials>=6.5,!=6.12.0`, `Pillow>=13.0`(`pip install -e .` 会自动安装) |
| 操作系统 | Windows 10/11、Linux(含嵌入式)。只要 Python 能运行，macOS 也可以 |

---

## (b) pip install(extras 的含义与用法)

在仓库根目录下进行可编辑安装(editable install)。

```powershell
cd <path-to-fullseye>
py -3.11 -m pip install -e .            # 标准：Python API + Studio + Pillow；需要 optional backend 的 op 会指出缺少的 extra
```

额外的后端通过 **extras** 来选择(实体定义在 `pyproject.toml` 的 `[project.optional-dependencies]` 中)。

<!-- extras-table:start -->
| extra | pyproject.toml 添加的依赖 |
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

Intel Mac（macOS x86_64）无法使用 handpose，因为 MediaPipe 0.10.30 及更高版本没有 Intel Mac wheel。


Studio 的标准要求是 `PySide6-Essentials>=6.5,!=6.12.0`。由于 6.12.0 在 Linux 上可复现 SIGABRT，因此将其排除。

使用建议：

```powershell
# 实务中常用的最小配置 + 图像 I/O（Studio 已为标准依赖）
py -3.11 -m pip install -e ".[opencv]"

# 旧写法仍然兼容（`gui` 是空别名）
py -3.11 -m pip install -e ".[opencv,gui]"

# 全套装备（Studio 已为标准依赖）
py -3.11 -m pip install -e ".[all]"

# 也想尝试 GPU 批处理路径(需要支持 CUDA 的 torch)
py -3.11 -m pip install -e ".[gpu]"
```

> Studio 和 Pillow 是标准依赖。`gui` 与 `pil` 是兼容已有安装命令的空别名。

安装成功后，以下 **四个控制台脚本** 即可使用(`[project.scripts]`)。

| 命令 | 实体 | 对应的直接执行方式 |
|---|---|---|
| `fullseye` | `imgevolve:main`(CLI) | `py -3.11 imgevolve.py ...` |
| `fullseye-studio` | `studio:main`(GUI) | `py -3.11 studio.py` |
| `fullseye-rag` | `fullseye.rag_setup:main`(安装 Claude Code 的 RAG skill) | `py -3.11 -m fullseye.rag_setup` |
| `fullseye-mcp` | `fullseye.mcp.server:command`(MCP 的 stdio 服务器) | `py -3.11 -P -m fullseye.mcp` |

若不安装也想尝试，只需将仓库根目录加入 `PYTHONPATH`，`import fullseye` 即可运行(但无法使用控制台脚本)。

```powershell
$env:PYTHONPATH = "<path-to-fullseye>"
py -3.11 -c "import fullseye; print(fullseye.version())"
```

`pip install fullseye` 后，首次在终端交互执行 `fullseye` 或 `fullseye-studio` 时，会在 Windows 开始菜单或 Linux 应用菜单中一次性注册 **Fullseye Studio**。虚拟环境的条目会使用该环境的 Python；用户后来删除该条目时，普通命令不会重建它。成功时程序目前会显示下面的日文（意思是已注册 Studio，并给出移除命令）：

`スタートメニューに Fullseye Studio を登録しました(外す: fullseye-studio --remove-shortcuts)` _(ja)_

可设置 `FULLSEYE_NO_SHORTCUTS=1`，或在 `FULLSEYE_STUDIO_SETTINGS` 指定的 INI（Linux 默认 `~/.config/Fullseye/Studio.conf`）中设置以下项来停止自动注册。CI、无终端执行和隐藏开始菜单程序的 Windows 管理员策略都不会写入。详细的可选配置使用 `fullseye setup`。

```ini
[shortcuts]
auto_register=false
```

---

## (c) Windows 安装程序

运行 `install\install.ps1` 可一次性完成环境搭建与桌面集成(PowerShell)。

```powershell
cd <path-to-fullseye>
powershell -ExecutionPolicy Bypass -File install\install.ps1
```

运行该安装程序后，大致会执行以下操作。

- 确认 Python 3.11 是否存在
- 通过 `pip install -e .`(含所需 extras)安装 Fullseye
- **创建 Fullseye Studio 快捷方式(`Fullseye Studio.lnk`)** — 通过 `pyw.exe` 注册，以便不弹出控制台窗口即可启动，并附带 `assets\fullseye.ico` 图标

此后可从开始菜单/桌面快捷方式启动 Studio。

> 若因执行策略而被阻止，请加上 `-ExecutionPolicy Bypass`(已包含在上述命令中)。

---

## (d) Linux 安装脚本 + `.desktop` 启动器

运行 `install/install.sh` 可在 Linux 环境中完成同等搭建。

```bash
cd /path/to/imgevolve
bash install/install.sh
```

运行该脚本后，大致会执行以下操作。

- 确认 `python3.11` 是否存在
- `pip install -e .`(含所需 extras)
- **创建 `.desktop` 启动器** — 注册以 `assets/fullseye.ico` 为图标的桌面条目，以便从应用程序菜单启动 Fullseye Studio

此后可从桌面环境的应用列表启动 Studio。

---

## (e) 最小配置 / 嵌入式(embedded Linux)

Fullseye 的 Python API 核心被设计为 **仅靠 numpy + scipy** 即可运行；标准安装还会带上 Studio 和 Pillow。对于不使用 GUI、GPU、重量级后端的嵌入式用途，仍可只使用这部分 API。

```bash
python3.11 -m pip install -e .        # 标准安装含 Studio/Pillow；不需要 torch/opencv
```

嵌入式用法要点：

- **输入输出完全通过 numpy 数组完成**。无需任何文件 I/O，可直接传入从传感器/相机获取的 numpy 帧。

  ```python
  import fullseye, numpy as np
  frame = get_camera_frame()                       # 自行获取的 float64 gray [0,1]
  seg = fullseye.apply(frame, "otsu")              # 不需要写入磁盘
  out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])
  ```

- **需要文件 I/O 时**(`fullseye.load` / `fullseye.save`、`imgevolve.py run`、examples)，具备 **OpenCV 或 Pillow 其中之一** 即可运行(`imgio` 会自动进行回退)；Pillow 已是标准依赖。
- 可以实现 **设计在开发机、执行在嵌入式机** 的分工。在开发机的 Studio 中搭建管道并导出 JSON，嵌入式机上只需 `FullseyeEngine.load("pipeline.json").run(frame)` 即可执行(不需要 GUI)。详情参见 [ENGINE.md](ENGINE.zh.md)。
- **感知栈**(stereo / terrain / flow / detect / registration / pose)同样仅靠 numpy + scipy 运行(如 `fullseye.disparity_map`)。在机器人/视觉用途中无需额外依赖即可使用。

> GPU(`torch`)终究只是 **批处理加速的可选项**。嵌入式的单张图像处理不需要它，即使不安装，所有算子也都能在 CPU 上运行。

---

## (f) 常见问题

| 症状 | 原因 | 处理方法 |
|---|---|---|
| `ModuleNotFoundError: No module named 'fullseye'` | 未安装 / 路径未设置 | 执行 `pip install -e .`，或将仓库根目录加入 `PYTHONPATH` |
| 找不到 `fullseye` / `fullseye-studio` 命令 | 控制台脚本未注册 | 执行 `pip install -e .`。若不安装，可用 `py -3.11 imgevolve.py` / `py -3.11 studio.py` |
| Studio 启动时出现 PySide6 的 ImportError | 标准依赖损坏 | `pip install --force-reinstall fullseye` |
| 在 Linux 上启动 Studio 时出现 `ImportError: libEGL.so.1` 等 | 缺少 Qt 所需的系统库(pip 无法安装) | Debian/Ubuntu: `sudo apt-get install -y libegl1 libgl1 libxkbcommon-x11-0 libdbus-1-3 libxcb-cursor0`(`libxcb-cursor0` 用于通过 xcb 在屏幕上显示窗口;CI 用其余 4 个确认 offscreen 启动)。其他发行版请安装对应的软件包 |
| `apply` / `pipeline` 出现 `cannot read <path>` | 消息会区分路径不存在、权限不足和不支持/无法解码的图像 | 检查路径/当前目录、读取权限及 PNG/JPEG/BMP/TIFF（或其他已安装的读取器格式），然后运行 `fullseye doctor` |
| `write_image` / `fullseye.save` 出现 `16-bit / float output needs opencv-python` | 只有 16 bit / float 的写出(`depth=16` / `depth="float"`)需要 OpenCV；8 bit 的读写用 Pillow 即可 | `pip install -e ".[opencv]"`。8 bit 足够时去掉 `depth` |
| `list_ops` 中缺少预期的算子 / `has` 显示 unknown | 对应后端未安装 | `fullseye has <op>` 会说出缺少的 extra，添加它(`opencv`/`wavelets`/`extra` 等)。scikit-image 是标准依赖，`skimage` 是空的兼容别名(添加也不会改变什么) |
| GPU 批处理(`accel`/`bench`)在 CPU 上很慢 | `torch` 是 CPU 版本 | GPU 上使用 `--device cuda`。CPU 上简单的逐点运算因转换成本而处于劣势(属设计如此) |
| Studio 的 3D surface 无法打开 | 缺少 `QtDataVisualization` | 属尽力而为(best-effort)功能。依赖 PySide6 的版本/构成，缺失时会静默跳过 |

### 图像 I/O 的依赖关系(重要)

文件读写所需的后端因路径而异。

| 路径 | 所需后端 |
|---|---|
| `fullseye.load` / `fullseye.save`(= `imgio`)、`imgevolve.py run`、examples | **OpenCV 或 Pillow**(任一即可 / 自动回退) |
| `imgevolve.py apply` / `pipeline` | **OpenCV 或 Pillow**(经由同一个 `imgio`) |
| `fullseye.read_image` / `fullseye.write_image`(API) | **OpenCV 或 Pillow**(经由同一个 `imgio`；只有 16 bit / float 的写出需要 OpenCV) |

直接传入 numpy 数组的 `apply` / `run_pipeline` / `FullseyeEngine.run`，**完全不需要任何图像 I/O 后端**(仅靠核心的 numpy + scipy 即可运行)。

### 整数图像验证模式

| 输入 | 默认 `on_error="fallback"` | 验证时 `on_error="raise"` |
|---|---|---|
| `uint8` / `uint16` / `bool` | 转换为 float64 `[0,1]` 后继续，并在警告和台账中记录 | 在入口拒绝；调用 `fullseye.apply(img, "gaussian", on_error="raise")` |
| float64 `[0,1]` | 原样运行 | 原样运行 |

---

## 运行确认

```powershell
py -3.11 imgevolve.py coverage        # 诚实的覆盖数(HALCON 全部 2,313 个算子中已作真实实现的数量)
py -3.11 imgevolve.py ops --search edge
py -3.11 -c "import fullseye; print(fullseye.version(), len(fullseye.op_names()), 'ops')"
```

PyPI wheel 中的 `coverage` 以 exit 0 退出，并说明详细章节报告需要 checkout 专用的
`data/halcon_operators.json`。它会指向 wheel 可用的 `fullseye ops`、`fullseye has` 和
`fullseye doctor`；需要详细报告时请在 checkout 中运行。

上面的检查命令会显示当前的 `fullseye.version()` 和 `op_names()` 值。它们会随版本发布变化，因此文档不固定写入这些数字。
