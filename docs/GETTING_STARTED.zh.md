---
title: "快速上手（5 分钟运行起来）"
description: "本页介绍如何安装Fullseye并在五分钟内运行第一个算子。"
lang: zh-CN
---
<!-- i18n-source-sha: 7693852089ab -->
# 快速上手（5 分钟运行起来）

<!-- i18n-switcher -->
[日本語](./GETTING_STARTED.md) · [English](./GETTING_STARTED.en.md) · **简体中文** · [繁體中文](./GETTING_STARTED.tw.md) · [한국어](./GETTING_STARTED.ko.md) · [Deutsch](./GETTING_STARTED.de.md) · [हिन्दी](./GETTING_STARTED.hi.md)


## 哪个入口适合你的工作(3 个入口)

Fullseye 的范围很广，如果不能先决定"第一个要打开哪一个"，就会卡住。这里列出的
不是新写的演示，而是**关卡(gate)每次都会执行的示例**(一旦失败 CI 就会变红)。

| 入口 | 面向 | 5 分钟:先跑起来 | 30 分钟:深入内部 | 半天:用自己的数据 |
|---|---|---|---|---|
| **可解释的外观检查** | 检测·质量保证 | `python -m examples.poc_solder_fillet_aoi` 焊点(fillet)AOI | `python -m examples.poc_fabric_defect` 把漏检和误检分开计数 | [CAPABILITIES.md](CAPABILITIES.md) 的"发现"→ 在 Studio 中用自己的图像 |
| **面向机器人的 3-D** | 机器人·3-D 测量 | `python -m examples.perception_pipeline` 立体→深度→点云→可通行性 | `python -m examples.grasp_pose` 将点云与模型对齐得到 6-DoF 姿态和抓取方向 | [EXAMPLES_3D.md](EXAMPLES_3D.md) → 输入自己的点云/网格 |
| **基于物理的无损检测** | X 射线·光学·计量 | `python -m examples.ct_reconstruction` 投影→重建→尺寸(mm)和缺陷数 | `python -m examples.poc_ct_void_morphology` 为什么"合格/不合格"这一个数字对形状是盲目的 | [CAPABILITIES.md](CAPABILITIES.md) 的"成形"→ 用自己的体数据 |

从 PyPI 安装后，`python -m examples.<name>` 命令可以在任意工作目录运行。使用 clone 时，请在 clone 根目录运行对应的 `py -3.11 examples/<name>.py` 命令。

示例使用合成场景或已知尺寸检查结果。部分 PoC 也会输出对照基线。[MATURITY.md](MATURITY.md) 记录运行的检查以及哪里使用了真实数据。
要只看数值而不写入图表，请设置环境变量 `FULLSEYE_FIGURES=off`。

---

这是让 Fullseye(内部代号 imgevolve)以最短路径跑起来的指南。按照**安装 → 搭建第一个流水线 → 执行 → 查看结果**的顺序，走一条不会卡住的路线。更详细的环境搭建见 [INSTALL.md](INSTALL.zh.md)，Studio 的全部功能见 [STUDIO_GUIDE.md](STUDIO_GUIDE.zh.md)，从代码调用见 [ENGINE.md](ENGINE.zh.md)。

Fullseye 是一个**以 numpy 数组为输入输出的图像处理算子库**，在其上搭载了 **类似 HDevelop 的可视化流水线设计环境（Fullseye Studio）** 和 **执行运行时（FullseyeEngine）**。用 HALCON/HDevelop 的说法来讲，就是"在 HDevelop 中搭建流程，在 HDevEngine 中从自己的应用调用"这种两段式结构，原样用 Python + numpy 重现了出来。

---

## 1. 安装（1 分钟）

前提: **Python 3.11**（Windows 用 `py -3.11`，Linux 用 `python3.11`）。

```powershell
py -3.11 -m pip install fullseye
python -m fullseye --version
```

核心 API 以 **numpy 和 scipy** 运行。标准 `pip install fullseye` 还会一并安装 Studio 的 PySide6-Essentials、图像 I/O 的 Pillow、scikit-image 等（直接依赖的清单见 `pyproject.toml` 的 `dependencies`）。只有 OpenCV、PyWavelets、mahotas / SimpleITK 等较重的后端是可选的；未安装时仅该后端特有的算子会被禁用（优雅降级）。

```powershell
py -3.11 -m pip install "fullseye[opencv]" # OpenCV 专用图像 API 与 cv_* 算子
python -m studio                           # 标准安装后即可启动 Studio
```

extras 的清单和含义汇总在 [INSTALL.md](INSTALL.zh.md)。`gui` 与 `pil` 是兼容旧安装命令的空别名。

安装后的步骤也可以在终端中阅读。`fullseye guide` 以英文或日文输出最初的步骤（Studio、查找算子、在自己的图像上运行流水线、MCP、文档搜索、`fullseye doctor`）（`--lang en` / `--lang ja`），`fullseye guide --for-llm` 则以面向 AI 代理的 Markdown 输出同样的步骤。`fullseye guide --mcp-config <client>` 输出要粘贴到 MCP 客户端的服务器条目（`<client>` = `generic` / `qwen` / `claude` / `gemini` / `cursor` / `vscode` / `copilot-cli` / `codex`；`codex` 为 TOML，其余为 JSON）。命令不在 PATH 中时，使用 `python -m fullseye guide`。不带参数的 `fullseye` 只输出一页简短的入门指引。

如果 MCP 服务器会拒绝通过 `PYTHONPATH` 选中的包，指南会在标准错误中提示。用同一 Python 运行 `pip install -e .` 或安装 wheel 后再使用配置。

开发Fullseye时，请clone仓库并使用editable install：

```powershell
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
py -3.11 -m pip install -e .
```

> 也可以不安装就试用。把仓库根目录（`<path-to-fullseye>`）设为工作目录，并把该路径加入环境变量 `PYTHONPATH`，`import fullseye` 就能工作。不过 `fullseye` / `fullseye-studio` 这两个命令（控制台脚本）只有执行了 `pip install -e .` 之后才能使用。

---

### 在 Windows PowerShell 中运行代码示例

在 PowerShell 中直接粘贴多行 Python 代码时，shell 可能会解释其中的引号。请使用以下一种可靠形式。

```powershell
# 最可靠：将示例保存为 first_run.py
py -3.11 first_run.py

# 不想保存文件时：把 here-string 传给 Python 的标准输入
@'
import fullseye
print(fullseye.op_names()[:3])
'@ | python -
```

## 2. 先运行 1 个算子（Python）

```python
import fullseye, numpy as np

frame = np.clip(np.random.default_rng(0).random((64, 64)), 0, 1)   # gray H×W in [0,1]

edges = fullseye.apply(frame, "sobel_amp")     # image → image（梯度强度）
seg   = fullseye.apply(frame, "otsu")          # image → region（0/1 二值）
n     = fullseye.apply(seg,   "count_obj")     # region → feature（对象数＝Python float）
print(n)                                       # 例如: 25.0
```

> **参数顺序是 `apply(image, name, a, b)`** — 第 1 个参数是数组，第 2 个参数是算子名。反过来传的话，
> 从 0.1.9 起会以 `TypeError: ... arguments look swapped` 停止（0.1.8 及以前会出现 numpy 的
> "truth value of an array is ambiguous" 这种无关的错误）。
> `a`/`b` 必须是 0..1 之间的有限值。字符串·`None`·NaN 会立即触发 `TypeError`/`ValueError`，超出范围的值会被截断并记录到台账中。

- `apply(image, name, a=0.5, b=0.5)` 用于应用**单个算子**。`name` 既可以是**算子名**（例如 `gaussian`），也可以是**HALCON 别名**（例如 `gauss_filter`），都能被解析。
- `a`、`b` 是每个算子拥有的 **2 个旋钮（0.0～1.0）**。含义因算子而异（半径、阈值、σ 等）。
- 输出数据种类由算子决定: `image`（灰度）/ `region`（二值）/ `feature`（标量 float）/ `color`（RGB）/ `contour`（XLD）/ `volume`（3D）。
- **失败时会怎样**（自 2026-09-03 起）: 默认 `on_error="fallback"` 下，即使算子内部失败，也会返回与类型相符的无害值（例如图像会返回输入的副本），并且**每个算子只会弹出一次** `FullseyeFallbackWarning`。什么发生了多少次回退，可以用 `fullseye.fallbacks()` / `fullseye.fallback_counts()` 确认。传入 `on_error="raise"`（或设置环境变量 `FULLSEYE_ON_ERROR=raise`）则变为**fail-closed**，算子真正的异常、dtype 违约（整数/bool 图像）、GPU 内核失败都会原样抛出。**数据种类不一致只会被部分检测到**（例如把 RGB `(H,W,3)` 传给一个 2-D 算子会被当作体数据处理，即使在 `raise` 模式下也不会报错 —— 见 `docs/KNOWN_ISSUES.md` #32-4）。在 CI 或验证中建议使用 `raise`。
整数图像的处理方式如下。

| 输入 | 默认 `on_error="fallback"` | 验证时 `on_error="raise"` |
|---|---|---|
| `uint8` / `uint16` / `bool` | 转换为 float64 `[0,1]` 后继续，并在警告和台账中记录 | 在入口拒绝；例如 `fullseye.apply(img, "gaussian", on_error="raise")` |
| float64 `[0,1]` | 原样运行 | 原样运行 |

`examples/quickstart.py` 会先运行 API 阶段。wheel 不包含 checkout 专用的
`baseline.py` / `evolve.py` / `codegen.py` / `difftest.py`，因此会显示
`checkout-only stages skipped`，完成 API 阶段后成功退出；checkout 会运行全部四个阶段。

- **多输入算子**（`add_image` / `union2` 等，在 `list_ops()` 中 `tier == "nary"`）需要**以列表形式**传入输入: `fullseye.apply([img1, img2], "add_image")`。
- **模板匹配**（`ncc_locate` / `shape_locate`）通过 `template=` 传入要查找的图像: `corr, row, col = fullseye.apply(img, "ncc_locate", template=patch)`（返回的 row/col 是匹配位置的**中心**）。没有模板时会返回 no-match 的 `[0, 0, 0]`。

可以用下面的方式查找有哪些算子。

```python
fullseye.op_names()                 # 全部注册的算子名
fullseye.list_ops(search="edge")    # 按名称 / HALCON 名 / 分类做部分匹配搜索
fullseye.list_ops(data_kind="region")  # 按输入数据种类筛选
fullseye.categories()               # 分类列表
```

已有的 `sort=` 调用仍能运行，并会提示弃用。新代码请使用 `data_kind=`。

---

## 3. 搭建流水线（串联多个算子）

把多个算子依次串联起来就是"流水线"。数组会依次穿过每一段并返回最终结果。

```python
# 所有阶段共用同一组 a, b（与 CLI 相同的形式）
out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])

# 每个阶段想用不同旋钮时（用 (name, a, b) 元组指定）
out = fullseye.run_pipeline(frame, [("gaussian", 0.3, 0.5), ("otsu", 0.4, 0.5)])
```

这是"smooth（平滑）→ 边缘强度 → Otsu 二值化"，从图像生成二值边缘图的典型例子。可用 `recipes.names()` 查看内置配方列表。

```python
import recipes
recipes.names()                                   # 配方名称一览
stages = recipes.stages("Edge — Sobel + Otsu")    # [(op, a, b), ...]
out = fullseye.run_pipeline(frame, stages)
```

---

## 4. 可视化搭建（Fullseye Studio）

不用写代码，搜索并排列算子，用滑块调节旋钮，一段一段执行并实时查看中间结果来搭建流水线。Studio 属于标准安装。第一次在交互终端执行 `fullseye` 或 `fullseye-studio` 时，会一次性注册到 Windows 开始菜单或 Linux 应用菜单；用 `FULLSEYE_NO_SHORTCUTS=1` 或 Studio 设置的 `shortcuts/auto_register=false` 可退出。

```powershell
python -m studio            # 已安装的模块，可从任意工作目录启动
```

由 3 个面板构成。

- **左侧（Operators）**: 按分类 / 搜索缩小算子范围，**双击插入**（Edit ▸ Focus operator search = **Ctrl+F** 定位到搜索框）。示例流水线也可以从这里加载。**Insert（＋）与 HDevelop 的算子窗口相同**，在流水线中添加一段的同时，会在 Program 窗口的光标位置写入一行 `op (a, b)`（数值为 `repr` 的全精度。如果 Program 中有尚未应用的手动编辑，只插入这一行，需要 Apply 才会生效）。
- **中央（Pipeline）**: 已排列阶段的列表。可拖动或用 Ctrl+↑/↓ 调整顺序，调节选中阶段的**旋钮 a / b**。旋钮始终是 0..1 的值，但**对于有专用显示规格的算子（`param_specs.py`）可以按真实单位操作** — `gaussian` 用 σ（px，滑块 + 带单位的数值输入），`median` 用 3/5/7/9 的下拉框选核大小，`reg_erode` 用整数输入指定迭代次数，`aug_barrel` 的 b 用"pincushion"复选框表示。右端的 0..1 数值输入始终是原始值（供精确输入）。这些规格是根据 ops.py 中的换算公式（如 `0.3 + 2.7·a`）手写的，并通过测试与实现进行核对（`tests/test_studio_params.py`）。没有规格的算子仍然是原来的 2 个 0..1 滑块。阶段列表也会用显示单位书写（`gaussian (blur σ=1.08 px, b=–)`）。**Reset（Home）→ Step（Ctrl+→）→ Run all（Ctrl+Enter）**可以逐段执行，也可以一次性执行。
- **右侧（Image / Perception / Analysis）**: 缩放/平移显示结果图像、直方图、Inspector（检查 image / region / feature 的值）、v14 的感知面板（光流 / 立体深度等）。**在图像视图上右键**可以 Fit / 1:1 / Zoom / Save result / Save view as shown / Copy / Display mode / 3D surface（与菜单相同的操作）。另外打开的图形窗口也带有 Fit·1:1·±·Save 的小工具条和同样的右键菜单，3-D 查看器（Ctrl+4）可通过右键 Reset view / 切换第一人称(透视) / Wireframe / Save screenshot。

搭建好的流水线可以用 **Export（Ctrl+E）** 导出为 `--ops` 字符串或 Python 代码，也可以用 **Save pipeline（Ctrl+Shift+S）** 保存为 JSON。全部功能和快捷键见 [STUDIO_GUIDE.md](STUDIO_GUIDE.zh.md)，应用内按 **Ctrl+F1** 显示快捷键一览，按 **F1** 显示当前所选 op 的帮助。

---

## 5. 执行已保存的流水线（CLI / 代码）

在 Studio 中 `Save pipeline` 得到的 JSON(或 `--ops` 字符串)，可以原样对文件执行。这就是相当于 HDevEngine 的"无需重写设计好的内容即可执行"的路径。

请在空的工作目录中运行本例。用第一个 Python 示例中的 `frame` 生成输入图像，并用 Python 将流水线保存为 JSON。

```python
eng = fullseye.FullseyeEngine.from_ops("gaussian,sobel_amp,otsu")
eng.save("edge.json")
fullseye.write_image("in.png", frame)
```

```powershell
# 检查保存的 JSON 的 I/O 和各阶段（不用图像，只做结构检查）
python -m fullseye run edge.json --describe

# 应用到图像并保存结果
python -m fullseye run edge.json in.png --out result.png

# 逐段保存结果（step_00.png, step_01.png, ...）
python -m fullseye run edge.json in.png --stepwise --out step.png

# 把流水线导出为独立的 Python 函数
python -m fullseye run "gaussian,sobel_amp,otsu" --to-python
```

从代码执行时使用 `FullseyeEngine`（详见 [ENGINE.md](ENGINE.zh.md)）。

```python
import fullseye
eng = fullseye.FullseyeEngine.load("edge.json")     # or .from_ops("gaussian,sobel_amp,otsu")
print(eng.input_kind(), "->", eng.output_kind())    # image -> region
out = eng.run(frame)                                # numpy in, numpy out
steps = eng.run_stepwise(frame)                     # 各阶段的中间结果（列表）
```

---

## 6. 用 CLI 逐个应用

想直接处理图像文件时用 CLI 更方便（图像 I/O 需要 OpenCV 或 Pillow）。

```powershell
python -m fullseye ops --search edge                    # 搜索算子
python -m fullseye has gauss_filter                     # 该 HALCON 名是否已实现 + 调用方式
python -m fullseye apply gauss_filter in.png out.png --a 0.6
python -m fullseye pipeline in.png out.png --ops "gaussian,sobel_amp,otsu"
```

`apply` / `pipeline` 在各阶段共用相同的 `--a` / `--b`。想在每个阶段使用不同旋钮时，请使用上面的 `run_pipeline`（Python）或 Studio。

`python -m fullseye coverage` 的分章报告需要 `data/halcon_operators.json`。在仓库根目录运行 `python tools/halcon_scrape.py`，需要联网从 MVTec 下载该表。没有该表时，coverage 会报告随附的 HALCON 名称数量，`ops --search`、`has` 和 `doctor` 可离线运行。
当检测到需要处理的问题时，例如已安装的发行包与导入的源码不一致，`python -m fullseye doctor` 会返回非零退出码。

---

## 遇到问题时

| 症状 | 处理方法 |
|---|---|
| `ModuleNotFoundError: No module named 'fullseye'` | 执行 `pip install -e .`，或把仓库根目录加入 `PYTHONPATH` |
| 没有 `fullseye` / `fullseye-studio` 命令 | 请用安装 Fullseye 的 Python 运行 `python -m fullseye ...` / `python -m studio`；工作目录中无需源码文件 |
| Studio 无法启动 | 标准依赖损坏。`pip install --force-reinstall fullseye` |
| `apply` / `pipeline` 报 `cannot read ...` | 消息会区分路径不存在、权限失败和不支持/无法解码的格式。检查路径/当前目录、权限及 PNG/JPEG/BMP/TIFF（或其他已安装的读取器格式），然后运行 `fullseye doctor` |
| 额外后端的算子显示为"unknown" | 该后端未安装。`python -m fullseye has <op>` 会说出缺少的 extra，追加 `.[opencv]` `.[wavelets]` `.[extra]` 等(scikit-image 是标准依赖，`.[skimage]` 是空的兼容别名) |

更详细的故障排查请参见 [INSTALL.md](INSTALL.zh.md)。

## 接下来阅读

- **[INSTALL.md](INSTALL.zh.md)** — 环境搭建完全指南（extras 的使用区分、Windows/Linux 安装器、最小配置·嵌入）
- **[STUDIO_GUIDE.md](STUDIO_GUIDE.zh.md)** — Fullseye Studio 完全指南
- **[ENGINE.md](ENGINE.zh.md)** — FullseyeEngine（设计 → 执行）指南
- **[C_API.md](C_API.md)** — 从 C / C++ 调用（已确认的编译器、Windows 步骤、最小示例） _(ja)_
- **[README.md](README.zh.md)** — 文档索引
