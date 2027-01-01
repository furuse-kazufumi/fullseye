---
title: "설치 / 환경 구축 완전 가이드"
description: "Fullseye 설치 방법, 선택 의존성, 설치 확인 절차를 설명합니다."
lang: ko
---
<!-- i18n-source-sha: c3591fed03ed -->
# 설치 / 환경 구축 완전 가이드

<!-- i18n-switcher -->
[日本語](./INSTALL.md) · [English](./INSTALL.en.md) · [简体中文](./INSTALL.zh.md) · [繁體中文](./INSTALL.tw.md) · **한국어** · [Deutsch](./INSTALL.de.md) · [हिन्दी](./INSTALL.hi.md)


개발 머신부터 임베디드 Linux까지, 목적에 맞게 Fullseye(작업명 imgevolve)를 구축하기 위한 가이드입니다. 5분 만에 바로 실행해 보고 싶다면 [GETTING_STARTED.md](GETTING_STARTED.ko.md)가 지름길입니다.

Fullseye의 Python API 코어는 **numpy + scipy**로 동작합니다. 표준 `pip install fullseye`에는 Studio(PySide6-Essentials)와 Pillow도 포함되며, 무거운 이미지 처리 백엔드는 선택 사항으로 남습니다. 추가 백엔드가 없어도 해당 백엔드 전용 오퍼레이터만 비활성화됩니다(graceful degradation).

---

### 1.4.3 wheel과 표준 의존성(측정값)

PyPI의 `fullseye-1.4.3-py3-none-any.whl`은 **56,924,231 bytes(54.29 MiB)**이다.
표준 설치에는 `numpy`, `scipy`, `threadpoolctl`, `PySide6-Essentials`, `Pillow`, `scikit-image`,
`imageio`, `imageio-ffmpeg`, `tifffile`, `soundfile`, `pygltflib`, `laspy`, `lazrs`, `pypcd4`,
`openpyxl`, `pandas`, `trimesh`, `numpy-stl`, `mrcfile`, `pynrrd`, `nibabel`, `matplotlib`,
`pyserial`, `pymodbus`, `zxing-cpp`, `paho-mqtt`, `asyncua`, `pybind11`이 직접 들어간다.
`all-cpu`는 명시적인 CPU 전용 모음이고, 기존 `all`은 Torch/Kornia/CuPy를 포함하는 의미를 유지한다.
1.2.1에서 측정한 `all` 환경은 **2,401,711,170 bytes(2.237 GiB, 약 2.2 GiB)**였다. CUDA가 없는 PC에서는
`py -3.11 -m pip install "fullseye[all-cpu]"`를 선택한다.

## (a) 전제 조건

| 항목 | 요구 사항 |
|---|---|
| Python | **3.11**(`pyproject.toml`의 `requires-python = ">=3.11"`. 개발·검증은 3.11 사용) |
| 실행 명령 | Windows: `py -3.11` / Linux: `python3.11` |
| 표준 의존성 | `numpy>=2.0`, `scipy>=1.13`, `PySide6-Essentials>=6.5,!=6.12.0`, `Pillow>=13.0`(`pip install -e .`로 자동 설치) |
| OS | Windows 10/11, Linux(임베디드 포함). Python이 동작하면 macOS도 가능 |

---

## (b) pip install(extras의 의미와 사용법)

저장소 최상위 디렉터리에서 editable install을 수행합니다.

```powershell
cd <path-to-fullseye>
py -3.11 -m pip install -e .            # 표준: Python API + Studio + Pillow. optional backend가 필요한 op는 부족한 extra를 알려 줌
```

추가 백엔드는 **extras**로 선택합니다(`pyproject.toml`의 `[project.optional-dependencies]`가 실체입니다).

<!-- extras-table:start -->
| extra | pyproject.toml이 추가하는 의존성 |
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

Intel Mac(macOS x86_64)에서는 MediaPipe 0.10.30 이상용 Intel Mac wheel이 없으므로 handpose를 사용할 수 없습니다.


Studio의 표준 요구 사항은 `PySide6-Essentials>=6.5,!=6.12.0`이다. Linux에서 SIGABRT가 재현되므로 6.12.0은 제외한다.

사용 기준:

```powershell
# 실무에서 자주 쓰는 최소 구성 + 이미지 I/O(Studio는 이미 표준 의존성)
py -3.11 -m pip install -e ".[opencv]"

# 이전 표기도 호환됨(`gui`는 빈 별칭)
py -3.11 -m pip install -e ".[opencv,gui]"

# 풀 세트(Studio는 이미 표준 의존성)
py -3.11 -m pip install -e ".[all]"

# GPU 배치 경로도 시도(CUDA 지원 torch 필요)
py -3.11 -m pip install -e ".[gpu]"
```

> Studio와 Pillow는 표준 의존성입니다. `gui`와 `pil`은 기존 설치 명령과의 호환성을 위한 빈 별칭입니다.

설치가 성공하면 다음 **네 개의 콘솔 스크립트**를 사용할 수 있습니다(`[project.scripts]`).

| 명령 | 실체 | 대응하는 직접 실행 방법 |
|---|---|---|
| `fullseye` | `imgevolve:main`(CLI) | `py -3.11 imgevolve.py ...` |
| `fullseye-studio` | `studio:main`(GUI) | `py -3.11 studio.py` |
| `fullseye-rag` | `fullseye.rag_setup:main`(Claude Code의 RAG skill 설치) | `py -3.11 -m fullseye.rag_setup` |
| `fullseye-mcp` | `fullseye.mcp.server:command`(MCP stdio 서버) | `py -3.11 -P -m fullseye.mcp` |

설치 없이 시도하고 싶다면, 저장소 최상위 디렉터리를 `PYTHONPATH`에 추가하면 `import fullseye`는 동작합니다(콘솔 스크립트는 사용할 수 없습니다).

```powershell
$env:PYTHONPATH = "<path-to-fullseye>"
py -3.11 -c "import fullseye; print(fullseye.version())"
```

`pip install fullseye` 뒤 처음으로 대화형 터미널에서 `fullseye` 또는 `fullseye-studio`를 실행하면 Windows 시작 메뉴 또는 Linux 애플리케이션 메뉴에 **Fullseye Studio**를 한 번 등록합니다. 가상 환경 항목은 그 환경의 Python을 사용하며, 사용자가 나중에 항목을 지워도 일반 명령이 다시 만들지 않습니다. 성공하면 현재 프로그램은 등록과 제거 명령을 뜻하는 다음 일본어 한 줄을 표시합니다.

`スタートメニューに Fullseye Studio を登録しました(外す: fullseye-studio --remove-shortcuts)` _(ja)_

`FULLSEYE_NO_SHORTCUTS=1`을 설정하거나 `FULLSEYE_STUDIO_SETTINGS`가 가리키는 INI(Linux 기본값은 `~/.config/Fullseye/Studio.conf`)에 다음 항목을 넣으면 중지할 수 있습니다. CI, 터미널 없는 실행, 시작 메뉴 프로그램을 숨기는 Windows 관리자 정책에서는 만들지 않습니다. 상세 선택 설정에는 `fullseye setup`을 사용하십시오.

```ini
[shortcuts]
auto_register=false
```

---

## (c) Windows 설치 프로그램

`install\install.ps1`을 실행하면 환경 구축과 바탕화면 연동이 한 번에 이루어집니다(PowerShell).

```powershell
cd <path-to-fullseye>
powershell -ExecutionPolicy Bypass -File install\install.ps1
```

이 설치 프로그램을 실행하면 대략 다음과 같은 작업이 이루어집니다.

- Python 3.11 존재 여부 확인
- `pip install -e .`(필요한 extras 포함)를 통한 Fullseye 설치
- **Fullseye Studio 바로 가기(`Fullseye Studio.lnk`) 생성** — 콘솔 창을 띄우지 않고 실행할 수 있도록 `pyw.exe`를 통해 등록되며, `assets\fullseye.ico` 아이콘이 적용됩니다

이후 시작 메뉴 / 바탕화면 바로 가기에서 Studio를 실행할 수 있습니다.

> 실행 정책 때문에 막힐 경우 `-ExecutionPolicy Bypass`를 추가하십시오(위 명령에 이미 포함되어 있습니다).

---

## (d) Linux 설치 스크립트 + `.desktop` 런처

`install/install.sh`를 실행하면 Linux 환경에서 동등한 구축이 이루어집니다.

```bash
cd /path/to/imgevolve
bash install/install.sh
```

이 스크립트를 실행하면 대략 다음과 같은 작업이 이루어집니다.

- `python3.11` 존재 여부 확인
- `pip install -e .`(필요한 extras 포함)
- **`.desktop` 런처 생성** — 애플리케이션 메뉴에서 Fullseye Studio를 실행할 수 있도록 `assets/fullseye.ico`를 아이콘으로 하는 데스크톱 항목이 등록됩니다

이후 데스크톱 환경의 애플리케이션 목록에서 Studio를 실행할 수 있습니다.

---

## (e) 최소 구성 / 임베디드(embedded Linux)

Fullseye의 Python API 코어는 **numpy + scipy만으로** 동작하도록 만들어져 있으며, 표준 설치에는 Studio와 Pillow도 포함됩니다. GUI·GPU·무거운 백엔드를 쓰지 않는 임베디드 용도에서는 이 API 부분만 사용하면 됩니다.

```bash
python3.11 -m pip install -e .        # 표준 설치에는 Studio/Pillow 포함, torch/opencv는 불필요
```

임베디드 사용 시 핵심 사항:

- **numpy 배열만으로 입출력이 완결**됩니다. 파일 I/O를 전혀 거치지 않고, 센서/카메라에서 얻은 numpy 프레임을 직접 전달할 수 있습니다.

  ```python
  import fullseye, numpy as np
  frame = get_camera_frame()                       # 직접 취득한 float64 gray [0,1]
  seg = fullseye.apply(frame, "otsu")              # 디스크에 쓸 필요 없음
  out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])
  ```

- **파일 I/O가 필요할 때**(`fullseye.load` / `fullseye.save`, `imgevolve.py run`, examples)는 **OpenCV 또는 Pillow 둘 중 하나**만 있으면 동작합니다(`imgio`가 자동으로 대체 처리). Pillow는 이미 표준 의존성입니다.
- **설계는 개발 머신, 실행은 임베디드 머신**이라는 역할 분담이 가능합니다. 개발 머신의 Studio에서 파이프라인을 구성해 JSON을 내보내고, 임베디드 머신에서는 `FullseyeEngine.load("pipeline.json").run(frame)`으로 실행하기만 하면 됩니다(GUI 불필요). 자세한 내용은 [ENGINE.md](ENGINE.ko.md)를 참고하십시오.
- **지각 스택**(stereo / terrain / flow / detect / registration / pose)도 numpy + scipy만으로 동작합니다(`fullseye.disparity_map` 등). 로봇/비전 용도에서 추가 의존성 없이 사용할 수 있습니다.

> GPU(`torch`)는 어디까지나 **배치 가속을 위한 선택 사항(opt-in)**입니다. 임베디드의 단일 이미지 처리에는 불필요하며, 설치하지 않아도 모든 오퍼레이터가 CPU에서 동작합니다.

---

## (f) 자주 발생하는 문제

| 증상 | 원인 | 대처 |
|---|---|---|
| `ModuleNotFoundError: No module named 'fullseye'` | 미설치 / 경로 미설정 | `pip install -e .` 실행, 또는 저장소 최상위 디렉터리를 `PYTHONPATH`에 추가 |
| `fullseye` / `fullseye-studio` 명령을 찾을 수 없음 | 콘솔 스크립트 미등록 | `pip install -e .`를 실행. 설치하지 않으려면 `py -3.11 imgevolve.py` / `py -3.11 studio.py` |
| Studio 실행 시 PySide6의 ImportError | 표준 의존성 손상 | `pip install --force-reinstall fullseye` |
| Linux에서 Studio 실행 시 `ImportError: libEGL.so.1` 등 | Qt가 쓰는 시스템 라이브러리 부족(pip로는 설치되지 않음) | Debian/Ubuntu: `sudo apt-get install -y libegl1 libgl1 libxkbcommon-x11-0 libdbus-1-3 libxcb-cursor0` (`libxcb-cursor0`은 xcb로 화면에 창을 띄울 때 필요. CI는 나머지 4개로 offscreen 실행을 확인). 다른 배포판은 해당 패키지 |
| `apply` / `pipeline`에서 `cannot read <path>` | 메시지가 경로 없음, 권한 부족, 지원하지 않거나 디코드할 수 없는 이미지를 구분한다 | 경로/현재 디렉터리, 읽기 권한과 PNG/JPEG/BMP/TIFF(또는 설치된 다른 리더 형식)를 확인한 뒤 `fullseye doctor`를 실행한다 |
| `write_image` / `fullseye.save`에서 `16-bit / float output needs opencv-python` | 16 bit / float 쓰기(`depth=16` / `depth="float"`)만 OpenCV가 필요하고, 8 bit 읽기·쓰기는 Pillow로 동작 | `pip install -e ".[opencv]"`. 8 bit로 충분하면 `depth`를 뺀다 |
| `list_ops`에 기대한 오퍼레이터가 없음 / `has`가 unknown | 해당 백엔드 미도입 | `fullseye has <op>`가 부족한 extra를 알려 주므로 그것(`opencv`/`wavelets`/`extra` 등)을 추가. scikit-image는 표준 의존성이고 `skimage`는 빈 호환 별칭(추가해도 달라지지 않음) |
| GPU 배치(`accel`/`bench`)가 CPU에서 느림 | `torch`가 CPU 버전 | GPU에서는 `--device cuda`. CPU에서는 단순한 pointwise 연산이 변환 비용 때문에 불리함(설계상 그러함) |
| Studio의 3D surface가 열리지 않음 | `QtDataVisualization` 부재 | best-effort 기능. PySide6의 버전/구성에 따라 다르며, 없으면 조용히 건너뜀 |

### 이미지 I/O 의존 관계(중요)

파일 읽기/쓰기에 필요한 백엔드는 경로에 따라 다릅니다.

| 경로 | 필요한 백엔드 |
|---|---|
| `fullseye.load` / `fullseye.save`(= `imgio`), `imgevolve.py run`, examples | **OpenCV 또는 Pillow**(둘 중 하나면 충분 / 자동 대체) |
| `imgevolve.py apply` / `pipeline` | **OpenCV 또는 Pillow**(같은 `imgio`를 거침) |
| `fullseye.read_image` / `fullseye.write_image`(API) | **OpenCV 또는 Pillow**(같은 `imgio`를 거침. 16 bit / float 쓰기만 OpenCV) |

numpy 배열을 직접 전달하는 `apply` / `run_pipeline` / `FullseyeEngine.run`은 **이미지 I/O 백엔드가 전혀 필요하지 않습니다**(코어의 numpy + scipy만으로 동작).

### 정수 이미지 검증 모드

| 입력 | 기본 `on_error="fallback"` | 검증 시 `on_error="raise"` |
|---|---|---|
| `uint8` / `uint16` / `bool` | float64 `[0,1]`로 변환해 계속하고 경고와 원장에 기록한다 | 입구에서 거부한다. `fullseye.apply(img, "gaussian", on_error="raise")`처럼 호출한다 |
| float64 `[0,1]` | 그대로 실행한다 | 그대로 실행한다 |

---

## 동작 확인

```powershell
py -3.11 imgevolve.py coverage        # 정직한 커버리지 수치(HALCON 연산자 2,313개 중 실제로 구현한 수)
py -3.11 imgevolve.py ops --search edge
py -3.11 -c "import fullseye; print(fullseye.version(), len(fullseye.op_names()), 'ops')"
```

PyPI wheel의 `coverage`는 exit 0으로 끝나며, 상세 장별 보고서에는 checkout 전용
`data/halcon_operators.json`이 필요하다고 설명합니다. wheel에서 사용할 수 있는
`fullseye ops`, `fullseye has`, `fullseye doctor`를 안내하며, 상세 보고서는 checkout에서 실행합니다.

위 확인 명령은 현재 `fullseye.version()`과 `op_names()` 값을 출력합니다. 릴리스마다 값이 바뀌므로 이 문서에는 고정된 수를 적지 않습니다.
