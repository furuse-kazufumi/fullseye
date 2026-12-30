---
title: "시작하기 (5분 만에 실행하기)"
description: "Fullseye를 설치하고5분 안에 첫 연산자를 실행하는 방법을 설명합니다."
lang: ko
---
<!-- i18n-source-sha: 7693852089ab -->
# 시작하기 (5분 만에 실행하기)

<!-- i18n-switcher -->
[日本語](./GETTING_STARTED.md) · [English](./GETTING_STARTED.en.md) · [简体中文](./GETTING_STARTED.zh.md) · [繁體中文](./GETTING_STARTED.tw.md) · **한국어** · [Deutsch](./GETTING_STARTED.de.md) · [हिन्दी](./GETTING_STARTED.hi.md)


## 어느 것이 내 업무에 맞는가(3개의 진입점)

Fullseye는 범위가 넓어서, 맨 처음 "무엇을 먼저 열어볼지"를 정하지 못하면 멈춰버립니다. 여기 나열한 것은
새로 작성한 데모가 아니라 **게이트(gate)가 매번 실행하고 있는 예제**입니다(실패하면 CI가 빨간색이 됩니다).

| 진입점 | 대상 | 5분: 우선 실행 | 30분: 내부까지 추적 | 반나절: 내 데이터로 |
|---|---|---|---|---|
| **설명 가능한 외관 검사** | 검사·품질 보증 | `python -m examples.poc_solder_fillet_aoi` 납땜 필렛(fillet) AOI | `python -m examples.poc_fabric_defect` 미검출과 오검출을 나누어 집계 | [CAPABILITIES.md](CAPABILITIES.md)의 "찾기" → Studio에서 내 이미지로 |
| **로봇을 위한 3-D** | 로봇·3-D 계측 | `python -m examples.perception_pipeline` 스테레오→깊이→포인트 클라우드→주행 가능성 | `python -m examples.grasp_pose` 포인트 클라우드를 모델에 정합해 6-DoF 자세와 파지 방향 산출 | [EXAMPLES_3D.md](EXAMPLES_3D.md) → 내 포인트 클라우드·메시 입력 |
| **물리 기반 비파괴 검사** | X선·광학·계측 | `python -m examples.ct_reconstruction` 투영→재구성→치수(mm)와 결함 수 | `python -m examples.poc_ct_void_morphology` 합격/불합격이라는 숫자 하나가 형상에 왜 무지한가 | [CAPABILITIES.md](CAPABILITIES.md)의 "형상화" → 내 볼륨 데이터로 |

`python -m examples.<name>` 명령은 PyPI 설치 후 어느 작업 폴더에서나 실행할 수 있습니다. Clone을 사용하는 경우 해당 `py -3.11 examples/<name>.py` 명령을 clone 루트에서 실행하세요.

예제는 합성 장면이나 알려진 치수를 사용해 결과를 확인합니다. 일부 PoC는 비교 기준도 출력합니다. [MATURITY.md](MATURITY.md)에는 실행되는 검사와 실데이터 사용 여부가 기록되어 있습니다.
그림을 쓰지 않고 수치만 확인하려면 환경 변수 `FULLSEYE_FIGURES=off`를 설정합니다.

---

이 문서는 Fullseye(작업명 imgevolve)를 최단 경로로 실행하기 위한 가이드입니다. **설치 → 첫 파이프라인 만들기 → 실행 → 결과 확인**의
순서로, 막히지 않는 동선을 따라 진행합니다. 더 상세한 환경 구축은 [INSTALL.md](INSTALL.ko.md), Studio의 전체 기능은
[STUDIO_GUIDE.md](STUDIO_GUIDE.ko.md), 코드에서의 실행은 [ENGINE.md](ENGINE.ko.md)를 참조하세요.

Fullseye는 **numpy 배열을 입력·출력으로 하는 이미지 처리 연산자 라이브러리**이며, 그 위에 **HDevelop풍의 시각적
파이프라인 설계 환경(Fullseye Studio)**과 **실행 런타임(FullseyeEngine)**이 얹혀 있습니다. HALCON/HDevelop 식으로 말하면
"HDevelop에서 절차를 조립하고, HDevEngine에서 자신의 애플리케이션에서 호출한다"는 2단 구조를, 그대로 Python + numpy로
재현한 것입니다.

---

## 1. 설치 (1분)

전제 조건: **Python 3.11**(Windows는 `py -3.11`, Linux는 `python3.11`).

```powershell
py -3.11 -m pip install fullseye
python -m fullseye --version
```

코어 API는 **numpy와 scipy**로 동작합니다. 표준 `pip install fullseye`는 Studio용 PySide6-Essentials, 이미지 I/O용
Pillow, scikit-image 등도 함께 설치합니다(직접 의존성 목록은 `pyproject.toml`의 `dependencies`). OpenCV, PyWavelets,
mahotas / SimpleITK 같은 무거운 추가 백엔드만 선택 사항이며, 없으면 해당 백엔드 고유의
연산자만 비활성화됩니다(우아한 저하, graceful degradation).

```powershell
py -3.11 -m pip install "fullseye[opencv]" # OpenCV 전용 이미지 API와 cv_* 연산자
python -m studio                           # 표준 설치 뒤 Studio를 바로 시작
```

extras 목록과 의미는 [INSTALL.md](INSTALL.ko.md)에 정리되어 있습니다. `gui`와 `pil`은 기존 설치 명령을 위한 빈 호환 별칭입니다.

설치 후의 단계는 터미널에서도 읽을 수 있습니다. `fullseye guide`는 첫 단계(Studio, 연산자 찾기, 자신의 이미지로
파이프라인 실행, MCP, 문서 검색, `fullseye doctor`)를 영어 또는 일본어로 출력하고(`--lang en` / `--lang ja`),
`fullseye guide --for-llm`은 같은 단계를 AI 에이전트용 Markdown으로 출력합니다. `fullseye guide --mcp-config <client>`는
MCP 클라이언트에 붙여 넣을 서버 항목을 출력합니다(`<client>` = `generic` / `qwen` / `claude` / `gemini` / `cursor` /
`vscode` / `copilot-cli` / `codex`, `codex`는 TOML, 나머지는 JSON). 명령이 PATH에 없으면 `python -m fullseye guide`를
사용합니다. 인수 없는 `fullseye`는 어디서 시작할지 알려 주는 짧은 한 페이지만 출력합니다.

MCP 서버가 `PYTHONPATH`로 선택한 패키지를 거부하는 경우 guide는 표준 오류에 안내를 표시합니다. 같은 Python으로 `pip install -e .`을 실행하거나 wheel을 설치한 뒤 설정을 사용합니다.

Fullseye를 개발할 때는 저장소를clone하고editable install을 사용합니다.

```powershell
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
py -3.11 -m pip install -e .
```

> 설치하지 않고 시험해 볼 수도 있습니다. 저장소 최상위 디렉터리(`<path-to-fullseye>`)를 작업 디렉터리로 하고, 환경 변수
> `PYTHONPATH`에 그 경로를 등록하면 `import fullseye`는 동작합니다. 다만 `fullseye` / `fullseye-studio`라는 명령(콘솔
> 스크립트)은 `pip install -e .`를 실행해야 비로소 사용할 수 있습니다.

---

### Windows PowerShell에서 코드 예제 실행

PowerShell에 여러 줄 Python 코드를 직접 붙여 넣으면 셸이 따옴표를 해석할 수 있다. 다음 중 한 가지 확실한 형식을 사용한다.

```powershell
# 가장 확실한 방법: 예제를 first_run.py로 저장
py -3.11 first_run.py

# 파일로 저장하지 않으려면: here-string을 Python 표준 입력으로 전달
@'
import fullseye
print(fullseye.op_names()[:3])
'@ | python -
```

## 2. 먼저 연산자 1개를 실행해 본다 (Python)

```python
import fullseye, numpy as np

frame = np.clip(np.random.default_rng(0).random((64, 64)), 0, 1)   # gray H×W in [0,1]

edges = fullseye.apply(frame, "sobel_amp")     # image → image(그래디언트 강도)
seg   = fullseye.apply(frame, "otsu")          # image → region(0/1 이진)
n     = fullseye.apply(seg,   "count_obj")     # region → feature(객체 수 = Python float)
print(n)                                       # 예: 25.0
```

> **인자 순서는 `apply(image, name, a, b)`** — 첫 번째 인자가 배열, 두 번째 인자가 연산자 이름입니다. 반대로
> 넘기면 0.1.9부터는 `TypeError: ... arguments look swapped`로 멈춥니다(0.1.8까지는 numpy의
> "truth value of an array is ambiguous"라는 관계없는 오류가 발생했습니다).
> `a`/`b`는 0..1 사이의 유한값이어야 합니다. 문자열·`None`·NaN은 즉시 `TypeError`/`ValueError`가 되고, 범위를
> 벗어난 값은 잘려서 장부에 기록됩니다.

- `apply(image, name, a=0.5, b=0.5)`는 **연산자 1개**를 적용합니다. `name`은 **연산자 이름**(예: `gaussian`)이어도
  **HALCON 별칭**(예: `gauss_filter`)이어도 모두 해석됩니다.
- `a`, `b`는 각 연산자가 가진 **2개의 다이얼(0.0~1.0)**입니다. 의미는 연산자마다 다릅니다(반경·임계값·σ 등).
- 출력 데이터 종류은 연산자에 따라 결정됩니다: `image`(그레이스케일) / `region`(이진) / `feature`(스칼라 float) /
  `color`(RGB) / `contour`(XLD) / `volume`(3D).
- **실패하면 어떻게 되는가**(2026-09-03부터): 기본값 `on_error="fallback"`에서는, 연산자가 내부에서 실패해도 타입에
  맞는 무해한 값(이미지라면 입력의 복사본 등)이 반환되고, **같은 연산자에 대해 1회만** `FullseyeFallbackWarning`이
  발생합니다. 무엇이 몇 번 폴백했는지는 `fullseye.fallbacks()` / `fullseye.fallback_counts()`로 확인할 수 있습니다.
  `on_error="raise"`를 넘기면(또는 환경 변수 `FULLSEYE_ON_ERROR=raise`) **fail-closed**가 되어, 연산자의 진짜
  예외·dtype 계약 위반(정수/bool 이미지)·GPU 커널 실패가 그대로 발생합니다. **데이터 종류 불일치는 부분적으로만 검사됩니다**
  (예: RGB `(H,W,3)`을 2-D 연산자에 넘기면 볼륨으로 처리되어, `raise`에서도 예외가 되지 않습니다 —
  `docs/KNOWN_ISSUES.md` #32-4). CI나 검증에서는 `raise`를 권장합니다.
정수 이미지 처리는 다음과 같다.

| 입력 | 기본 `on_error="fallback"` | 검증 시 `on_error="raise"` |
|---|---|---|
| `uint8` / `uint16` / `bool` | float64 `[0,1]`로 변환해 계속하고 경고와 원장에 기록 | 입구에서 거부한다. 예: `fullseye.apply(img, "gaussian", on_error="raise")` |
| float64 `[0,1]` | 그대로 실행한다 | 그대로 실행한다 |

`examples/quickstart.py`는 API 단계를 먼저 실행한다. Wheel에는 checkout 전용
`baseline.py` / `evolve.py` / `codegen.py` / `difftest.py`가 없으므로
`checkout-only stages skipped`를 출력하고 API 단계 후 성공 종료하며, checkout에서는 네 단계를 모두 실행한다.

- **다중 입력 연산자**(`add_image` / `union2` 등, `list_ops()`에서 `tier == "nary"`)는 **입력을 리스트로** 전달합니다:
  `fullseye.apply([img1, img2], "add_image")`.
- **템플릿 매칭**(`ncc_locate` / `shape_locate`)은 `template=`으로 찾을 이미지를 전달합니다:
  `corr, row, col = fullseye.apply(img, "ncc_locate", template=patch)`(반환되는 row/col은 일치 위치의 **중심**입니다).
  템플릿이 없으면 no-match인 `[0, 0, 0]`이 반환됩니다.

어떤 연산자가 있는지는 다음으로 찾을 수 있습니다.

```python
fullseye.op_names()                 # 전체 레지스트리 연산자 이름
fullseye.list_ops(search="edge")    # 이름 / HALCON 이름 / 카테고리로 부분 일치 검색
fullseye.list_ops(data_kind="region")  # 입력 데이터 종류로 필터링
fullseye.categories()               # 카테고리 목록
```

기존 `sort=` 호출은 계속 작동하며 사용 중단 경고가 표시됩니다. 새 코드에는 `data_kind=`를 사용합니다.

---

## 3. 파이프라인을 조립한다(여러 연산자를 연결)

여러 연산자를 순서대로 통과시키는 것이 "파이프라인"입니다. 배열을 각 단계로 전달해 최종 결과를 반환합니다.

```python
# 모든 단계에서 같은 a, b를 사용(CLI와 같은 형태)
out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])

# 단계마다 다른 다이얼을 쓰고 싶을 때((name, a, b) 튜플로 지정)
out = fullseye.run_pipeline(frame, [("gaussian", 0.3, 0.5), ("otsu", 0.4, 0.5)])
```

이것은 "smooth(평활화) → 에지 강도 → Otsu 이진화"로, 이미지에서 이진 에지 맵을 만드는 전형적인 예입니다.
동봉된 레시피 목록은 `recipes.names()`로 확인할 수 있습니다.

```python
import recipes
recipes.names()                                   # 레시피 이름 목록
stages = recipes.stages("Edge — Sobel + Otsu")    # [(op, a, b), ...]
out = fullseye.run_pipeline(frame, stages)
```

---

## 4. 시각적으로 조립한다 (Fullseye Studio)

코드를 작성하지 않고, 연산자를 검색해 배치하고, 다이얼을 슬라이더로 돌리고, 한 단계씩 실행하며 중간 결과를 눈으로
보면서 조립할 수 있습니다. Studio는 표준 설치에 포함됩니다. 처음 대화형 터미널에서 `fullseye` 또는 `fullseye-studio`를 실행하면 Windows 시작 메뉴나 Linux 앱 메뉴에 한 번만 등록됩니다. 원하지 않으면 `FULLSEYE_NO_SHORTCUTS=1` 또는 Studio 설정의 `shortcuts/auto_register=false`를 사용합니다.

```powershell
python -m studio            # 설치된 모듈이므로 어느 작업 폴더에서도 실행됩니다
```

3개의 패널로 구성됩니다.

- **왼쪽(Operators)**: 연산자를 카테고리 / 검색으로 좁히고, **더블클릭으로 삽입**(Edit ▸ Focus operator search =
  **Ctrl+F**로 검색란으로 이동). 샘플 파이프라인도 여기서 불러올 수 있습니다. **Insert(＋)는 HDevelop의 연산자
  창과 동일**하며, 파이프라인에 단계를 추가하는 동시에 Program 창의 커서 위치에 `op (a, b)` 한 줄을 씁니다(값은
  `repr`의 전체 정밀도. Program에 아직 적용되지 않은 수동 편집이 있으면 그 줄만 삽입되고, Apply로 반영됩니다).
- **가운데(Pipeline)**: 배치된 단계 목록. 드래그나 Ctrl+↑/↓로 순서를 바꾸고, 선택한 단계의 **다이얼 a / b**를
  조정합니다. 다이얼은 항상 0..1 값이지만, **연산자별 표시 사양(`param_specs.py`)이 있는 경우 실제 단위로 조작할
  수 있습니다** — `gaussian`이라면 σ를 px로(슬라이더 + 단위가 붙은 스핀), `median`이라면 커널 크기를 3/5/7/9의
  콤보로, `reg_erode`라면 반복 횟수를 정수 스핀으로, `aug_barrel`의 b는 "pincushion" 체크박스로. 오른쪽 끝의 0..1
  스핀은 항상 원시 값입니다(정확한 입력용). 사양은 ops.py의 변환식(예: `0.3 + 2.7·a`)으로부터 수기로 작성했고,
  테스트로 구현과 대조하고 있습니다(`tests/test_studio_params.py`). 사양이 없는 연산자는 기존과 같이 0..1 슬라이더
  2개입니다. 단계 목록도 표시 단위로 기록됩니다(`gaussian (blur σ=1.08 px, b=–)`). **Reset(Home) → Step(Ctrl+→) →
  Run all(Ctrl+Enter)**로 한 단계씩, 또는 한 번에 실행할 수 있습니다.
- **오른쪽(Image / Perception / Analysis)**: 결과 이미지를 확대/축소·패닝하여 표시, 히스토그램, Inspector
  (image / region / feature 값 검사), v14의 지각 패널(옵티컬 플로우 / 스테레오 깊이 등). **이미지 뷰에서 우클릭**하면
  Fit / 1:1 / Zoom / Save result / Save view as shown / Copy / Display mode / 3D surface(메뉴와 동일한 동작)를
  실행할 수 있습니다. 추가로 연 그래픽스 창에도 Fit·1:1·±·Save의 작은 도구 모음과 같은 우클릭 메뉴가 붙고, 3-D
  뷰어(Ctrl+4)는 우클릭으로 Reset view / 1인칭(원근) 전환 / Wireframe / Save screenshot을 할 수 있습니다.

조립한 파이프라인은 **Export(Ctrl+E)**로 `--ops` 문자열이나 Python 코드로 내보낼 수 있고, **Save pipeline
(Ctrl+Shift+S)**로 JSON으로 저장할 수 있습니다. 전체 기능과 단축키는 [STUDIO_GUIDE.md](STUDIO_GUIDE.ko.md)를 참고하세요. 앱
내에서는 **Ctrl+F1**로 단축키 목록을 열고, **F1**로 선택한 op의 도움말을 엽니다.

---

## 5. 저장한 파이프라인을 실행한다 (CLI / 코드)

Studio에서 `Save pipeline`한 JSON(또는 `--ops` 문자열)을, 그대로 파일에 대해 실행할 수 있습니다. 이것이
HDevEngine에 해당하는 "설계한 것을 다시 작성하지 않고 실행한다"는 경로입니다.

이 예제는 비어 있는 작업 폴더에서 실행합니다. 첫 번째 Python 예제의 `frame`으로 입력 이미지를 만들고 Python에서 파이프라인을 JSON으로 저장합니다.

```python
eng = fullseye.FullseyeEngine.from_ops("gaussian,sobel_amp,otsu")
eng.save("edge.json")
fullseye.write_image("in.png", frame)
```

```powershell
# 저장한 JSON의 I/O와 각 단계를 확인(이미지 없이 구조만 점검)
python -m fullseye run edge.json --describe

# 이미지에 적용해 결과를 저장
python -m fullseye run edge.json in.png --out result.png

# 한 단계씩 결과를 저장(step_00.png, step_01.png, ...)
python -m fullseye run edge.json in.png --stepwise --out step.png

# 파이프라인을 단독 Python 함수로 내보내기
python -m fullseye run "gaussian,sobel_amp,otsu" --to-python
```

코드에서 실행할 때는 `FullseyeEngine`을 사용합니다(자세한 내용은 [ENGINE.md](ENGINE.ko.md)).

```python
import fullseye
eng = fullseye.FullseyeEngine.load("edge.json")     # or .from_ops("gaussian,sobel_amp,otsu")
print(eng.input_kind(), "->", eng.output_kind())    # image -> region
out = eng.run(frame)                                # numpy in, numpy out
steps = eng.run_stepwise(frame)                     # 각 단계의 중간 결과(리스트)
```

---

## 6. CLI로 하나씩 적용한다

이미지 파일을 직접 처리하고 싶을 때는 CLI가 간편합니다(이미지 I/O에 OpenCV나 Pillow가 필요합니다).

```powershell
python -m fullseye ops --search edge                    # 연산자 검색
python -m fullseye has gauss_filter                     # 해당 HALCON 이름이 구현되어 있는지 + 호출 방법
python -m fullseye apply gauss_filter in.png out.png --a 0.6
python -m fullseye pipeline in.png out.png --ops "gaussian,sobel_amp,otsu"
```

`apply` / `pipeline`은 각 단계에서 공통의 `--a` / `--b`를 사용합니다. 단계마다 다른 다이얼을 쓰고 싶다면,
위의 `run_pipeline`(Python)이나 Studio를 사용하세요.

`python -m fullseye coverage`의 장별 보고서에는 `data/halcon_operators.json`이 필요합니다. 저장소 루트에서 `python tools/halcon_scrape.py`를 실행하면 네트워크를 통해 MVTec에서 표를 내려받습니다. 표가 없으면 coverage는 동봉된 HALCON 이름의 개수를 보고하며 `ops --search`, `has`, `doctor`는 오프라인에서 작동합니다.
`python -m fullseye doctor`는 설치된 배포판과 가져온 소스가 다른 경우처럼 조치가 필요한 문제를 발견하면 0이 아닌 종료 코드를 반환합니다.

---

## 막혔을 때

| 증상 | 대처 |
|---|---|
| `ModuleNotFoundError: No module named 'fullseye'` | `pip install -e .`를 실행하거나, 저장소 최상위 디렉터리를 `PYTHONPATH`에 등록 |
| `fullseye` / `fullseye-studio` 명령이 없음 | Fullseye를 설치한 Python에서 `python -m fullseye ...` / `python -m studio`를 사용하세요. 작업 폴더에 소스 파일은 필요 없습니다 |
| Studio가 실행되지 않음 | 표준 의존성이 손상됨. `pip install --force-reinstall fullseye` |
| `apply` / `pipeline`에서 `cannot read ...` | 메시지가 경로 없음, 권한 실패, 지원하지 않거나 디코드할 수 없는 형식을 구분한다. 경로/현재 디렉터리, 권한과 PNG/JPEG/BMP/TIFF(또는 설치된 다른 리더 형식)를 확인한 뒤 `fullseye doctor`를 실행한다 |
| 추가 백엔드의 연산자가 "unknown"으로 표시됨 | 해당 백엔드가 미설치. `python -m fullseye has <op>`가 부족한 extra를 알려 주므로 `.[opencv]` `.[wavelets]` `.[extra]` 등을 추가(scikit-image는 표준 의존성이고 `.[skimage]`는 빈 호환 별칭) |

더 상세한 문제 해결은 [INSTALL.md](INSTALL.ko.md)를 참조하세요.

## 다음으로 읽을 것

- **[INSTALL.md](INSTALL.ko.md)** — 환경 구축 완전 가이드(extras 사용 구분, Windows/Linux 설치 도구, 최소 구성·임베딩)
- **[STUDIO_GUIDE.md](STUDIO_GUIDE.ko.md)** — Fullseye Studio 완전 가이드
- **[ENGINE.md](ENGINE.ko.md)** — FullseyeEngine(설계 → 실행) 가이드
- **[C_API.md](C_API.md)** — C / C++에서 호출하기(확인된 컴파일러, Windows 절차, 최소 예제) _(ja)_
- **[README.md](README.ko.md)** — 문서 색인
