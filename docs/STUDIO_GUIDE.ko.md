---
title: "Fullseye Studio 완전 가이드"
description: "Fullseye Studio 기능과 키보드 조작을 설명하는 안내서입니다."
lang: ko
---
<!-- i18n-source-sha: 20a83d7c712a -->
# Fullseye Studio 완전 가이드

<!-- i18n-switcher -->
[日本語](./STUDIO_GUIDE.md) · [English](./STUDIO_GUIDE.en.md) · [简体中文](./STUDIO_GUIDE.zh.md) · [繁體中文](./STUDIO_GUIDE.tw.md) · **한국어** · [Deutsch](./STUDIO_GUIDE.de.md) · [हिन्दी](./STUDIO_GUIDE.hi.md)

무거운 처리는 창을 멈추지 않고 실행됩니다. 아래 영역에는 현재 단계와 진행률이 표시되며, 중지 요청은 다음 단계 경계에서 확인됩니다. 실행 중 설정이 바뀌면 표시 결과의 세대를 밝히고, 이전 설정의 완료 결과를 보거나 현재 설정으로 다시 실행할 수 있습니다.

처리 목적을 검색하면 후보가 현재 입력에 적용 가능, 전처리 필요, 기타의 세 그룹으로 나뉩니다. 단계를 추가하지 않고 후보를 한 번 실행해 볼 수 있습니다. 실행에 실패하면 Problems 창에 원인, 위치, 다음 작업이 표시되며 입력 재선택, 나란히 비교, 상세 로그 열기, 매개변수 편집, 제안 단계 검색으로 이동할 수 있습니다.


**Fullseye Studio**는 HDevelop풍의 시각적 파이프라인 워크벤치입니다. 연산자를 검색해 배치하고, 2개의 다이얼을 슬라이더로 돌리고, 중간 결과를 확대/축소·패닝하며 한 단계씩 실행하고, 완성된 파이프라인을 `--ops` 문자열 / Python / JSON으로 내보낼 수 있습니다. 실체는 `fullseye` API의 얇은 GUI 프런트엔드이며, 파이프라인 로직(`PipelineModel`)·Inspector(`inspect_result`)·샘플 모음(`recipes`)은 모두 Qt에 의존하지 않고 개별적으로 단위 테스트되어 있습니다.

이 가이드는 `studio.py`(`build_window`)를 실제 코드와 대조해 기능을 나열한 것입니다. UX/디자인 의도는 [STUDIO_UX.md](STUDIO_UX.md)에, v14 지각 패널의 배경은 [V14.md](V14.md) / [PERCEPTION.md](PERCEPTION.md)에 있습니다.

---

## 실행 방법

Studio는 표준 설치에 포함됩니다(PySide6-Essentials는 표준 의존성). `.[gui]`는 기존 설치 명령을 위한 빈 호환 별칭이며, 붙이지 않아도 실행됩니다.

```powershell
fullseye-studio                        # pip install fullseye(또는 pip install -e .) 후 콘솔 스크립트로
fullseye-studio part.png edge.json     # 이미지·저장한 파이프라인(.json)·Python 프로그램(.py)을 종류마다 1개까지 열고 시작
fullseye-studio -- -name.png           # `--` 뒤는 모두 파일(`-`로 시작하는 이름을 엶. ./-name.png도 가능)
python -m studio                       # 셸이 fullseye-studio를 찾지 못할 때(설치한 Python으로)
```

명령줄의 파일은 창을 열기 전에 검사합니다. 없는 경로, 폴더, 명령줄에서 열지 않는 종류, 같은 종류 2개 중 하나라도 있으면 아무것도 열지 않고 종료 코드 2로 멈춥니다. `.py`는 열기만 하고 실행하지 않습니다. 이미지와 파이프라인을 함께 주면 파이프라인 파일이 기억하는 입력 대신 그 이미지를 씁니다. 바로 가기 옵션(`--install-shortcuts` / `--desktop` / `--remove-shortcuts`)과는 함께 쓸 수 없습니다(종료 코드 2). 저장소를 checkout만 하고 설치하지 않았다면 루트에서 `py -3.11 studio.py`로도 같은 인수로 시작할 수 있습니다.

실행하면 1320×860 크기의 메인 창이 열립니다(제목: Fullseye Studio). `assets/fullseye.ico`가 있으면 창/작업 표시줄 아이콘으로 붙습니다. 시작하면 동봉된 샘플 이미지 `coins`(File ▸ Sample images의 첫 항목과 같음)가 열립니다. 샘플이 동봉되지 않은 환경에서는 합성 데모 이미지(`demo_image`, 에지·블롭·그라디언트를 포함한 256×256)가 그대로 남습니다.

---

`QT_QPA_PLATFORM=offscreen`은 화면이 없는 환경에서의 시작 확인 전용이다. 이 모드에서는 파일
대화상자를 조작하지 못할 수 있으므로 Save/Open은 일반 화면이나 JSON/CLI/API로 확인한다. Qt가
font directory를 찾지 못하면 Studio는 `fullseye-studio: Qt font files are unavailable; using system fonts and continuing.`
한 줄을 내고 시스템 글꼴로 계속한다. 이는 시작 실패가 아니다.

## 화면 구성 (3개 패널)

상단에는 **메뉴 바**(File / Edit / View / Run / Help)와 **브랜드 툴바**, 하단에는 **상태 표시줄**(마우스를 올렸을 때의 좌표+픽셀 값, `flash()`의 일시적 메시지)이 있습니다. 중앙은 좌우로 나뉜 3개 패널입니다.

| 패널 | 구획(QGroupBox) | 역할 |
|---|---|---|
| 왼쪽 | **SAMPLE PIPELINES** / **OPERATORS** | 샘플 로드와 연산자 브라우저 |
| 가운데 | **PIPELINE** / **SELECTED STAGE · KNOBS** / **EXPORT & I/O** | 파이프라인 구성·다이얼 조정·내보내기 |
| 오른쪽 | **IMAGE** / **DISPLAY & PERCEPTION (v14)** / **ANALYSIS** | 결과 표시·컬러맵/지각·히스토그램/Inspector |

초기 분할 폭은 340 / 360 / 640 px이며, 오른쪽 패널이 신축합니다.

---

## 왼쪽 패널: Operators 브라우저

### 샘플 파이프라인(SAMPLE PIPELINES)
드롭다운에서 **25개**의 기성 레시피(`recipes.py`) 중 하나를 선택하면, 파이프라인이 그 레시피로 교체됩니다. 예: "Edge — Sobel + Otsu", "Denoise — bilateral + unsharp", "Segment — blob / coin", "Count — blobs", "Texture — Gabor" 등. 우선 실행해 보며 내용을 파악하는 출발점으로 편리합니다.

### 연산자 브라우저(OPERATORS)
- **카테고리 필터**: "all categories" + 연산자 목록에 있는 모든 카테고리(`api.list_ops(include_algo=True)`의 category: smoothing / edges / morphology / segmentation / features / texture / region / contour / color / frequency / restoration / 3d …).
- **검색란**: 연산자 이름·HALCON 별칭·카테고리를 부분 일치로 필터링(지우기 버튼 포함).
- **목록**: 각 행에 `name [in_kind → out_kind]`를 표시. **더블클릭으로 삽입**. 마우스를 올리면 툴팁으로 "이름 / HALCON 별칭 / 카테고리 / 데이터 종류 변환 / 다이얼 a,b 설명"이 나타납니다.

삽입 위치는 "선택된 단계의 바로 다음"입니다. 단계를 선택하지 않았다면 맨 끝에 추가됩니다.

---

## 가운데 패널: 파이프라인 구성과 단계 실행

### PIPELINE(단계 목록)
각 행은 `N. op (a=…, b=…) -> 결과 요약` 형식이며, 그 단계까지 실행한 결과 상태(image/region/feature 등)가 오른쪽에 표시됩니다.

- **순서 변경**: 행을 드래그(InternalMove)해 바꾸거나, **↑ Up / ↓ Down** 버튼·**Ctrl+↑ / Ctrl+↓**를 사용.
- **삭제**: **Remove** 버튼·**Del**.
- **단계 실행용 3개 버튼**:
  - **⏮ Reset(Home)** — 파이프라인을 적용하기 전의 원본 이미지를 표시(단계 실행의 시작점).
  - **Step ▶(Ctrl+→)** — 한 단계 진행.
  - **Run all ▶▶(Ctrl+Enter)** — 최종 결과까지 한 번에 표시(주 강조색 버튼).

단계를 선택하면 그 단계까지의 중간 결과가 오른쪽 IMAGE 패널에 그려지고, 아래의 ANALYSIS(히스토그램 / Inspector)도 함께 갱신됩니다. 이는 "단계별 디버거"에 해당합니다.

### SELECTED STAGE · KNOBS(다이얼 조정)
선택한 단계의 상세 정보(`op_detail`: 이름·`in → out` 데이터 종류·카테고리·HALCON 별칭)를 표시하고, **2개의 슬라이더 a / b(0.00~1.00)**로 조정합니다. 값을 움직이면 즉시 결과가 재계산됩니다. 단계를 선택하지 않았을 때는 슬라이더가 비활성화됩니다(의미 없는 다이얼을 죽은 상태로 두지 않는 설계).

다이얼의 의미는 연산자마다 다릅니다(반경 / 임계값 / σ / 방향 등). 무엇을 조정하는지는 단계 상세 레이블과 툴팁으로 확인할 수 있습니다.

### EXPORT & I/O
- **Export(ops string + Python)…(Ctrl+E)** — 현재 파이프라인을 `--ops "…"` 문자열과 단독 실행 가능한 Python 함수, 두 가지 형태로 대화상자에 출력(복사용).
- **Save pipeline…(Ctrl+Shift+S)** — 파이프라인을 JSON으로 저장(`{"fullseye_pipeline": 1, "stages": [...]}`). 이 JSON이 `FullseyeEngine.load` / `imgevolve.py run`의 입력이 됩니다.
- **Open pipeline…(Ctrl+Shift+O)** — 저장한 JSON을 불러오기.

### 보고서용으로 복사

메인 창에서 **File ▸ Copy for report** 또는 `Ctrl+Shift+C`를 사용하면 현재 상태를 한 번에 클립보드로 복사할 수 있습니다. 파이프라인 단계 번호와 이름, `a` / `b` 인수, 우회 플래그, 상태와 실행 시간, Problems, 표시 범위, Fullseye 버전, 입력 이미지의 basename, UTC ISO 8601 타임스탬프가 포함됩니다. 입력 및 출력 이미지는 `image/png`, 제목과 표는 `text/html`, 탭으로 구분한 표의 대체 데이터는 `text/plain` 형식으로 동일한 `QMimeData`에 들어갑니다.

보고서에는 절대 경로나 사용자 이름이 포함되지 않습니다. 텍스트 필드에 포커스가 있을 때 `Ctrl+C`는 기존과 마찬가지로 선택한 텍스트를 복사합니다. Pipeline 단계 목록이나 Problems 목록을 마우스 오른쪽 버튼으로 클릭한 다음 **Copy table (TSV+HTML)**을 선택하면 해당 표만 복사할 수 있습니다. 이 환경에서는 Word, Excel 또는 PowerPoint에 실제로 붙여 넣는 동작을 확인하지 않았습니다.

---

## 오른쪽 패널: 표시·지각·분석

### IMAGE(결과 뷰)
- **Load image…(Ctrl+O)** — 이미지 파일을 기준 프레임으로 불러오기(png/jpg/bmp/tif).
- **Synthetic demo** — 합성 데모 이미지를 불러오기.
- **Save result…(Ctrl+S)** — 표시 중인 결과를 PNG로 저장.
- **줌**: 마우스 휠로 커서 위치를 기준으로 확대/축소, 드래그로 패닝. **Zoom +(Ctrl+=) / Zoom −(Ctrl+-) / Fit(Ctrl+0) / 1:1(Ctrl+Alt+1)**.
- 스칼라 feature 결과·contour 결과·이미지 미로드 상태일 때는 뷰 중앙에 메시지를 표시합니다(빈 화면으로 두지 않음).
- 마우스를 올리면 상태 표시줄에 `x, y, value`(컬러라면 RGB)를 표시합니다.

### DISPLAY & PERCEPTION (v14)
- **Display(컬러맵)** — 2D 결과를 표시용으로 채색: `gray` / `shaded relief` / `height (color)` / 각종 컬러맵(jet, viridis, turbo, magma, plasma, inferno …).
- **3D surface(Ctrl+Alt+3)** — 현재 결과를 회전 가능한 3D 표면으로 표시(`QtDataVisualization`이 있을 때만／best-effort). 높이/깊이 맵 확인에 사용.
- **지각 패널(2 프레임)** — **Load frame B…**로 두 번째 프레임을 불러오고, 모드를 선택한 뒤 **Run**:
  - `optical flow` — 두 프레임 사이의 밀집 광류를 색상으로 시각화.
  - `motion overlay` — 움직이는 영역을 원본 이미지에 겹쳐 표시.
  - `stereo depth` — 스테레오 시차로부터 깊이를 추정해 채색.
  - `stereo terrain` — 스테레오→포인트 클라우드→지형 높이맵을 채색.

  프레임 B가 없거나 크기가 일치하지 않으면 상태 표시줄에 오류를 표시하고 안전하게 중단합니다.

### ANALYSIS
- **Histogram** — 현재 2D 결과의 밝기 히스토그램.
- **Inspector(variable / image / region)** — 데이터 종류에 따라 결과를 검사. image/color는 shape·min/max/mean·비유한값 개수, region은 연결 요소 수·면적·최대 영역, feature는 값, contour는 윤곽선 수를 표시. 이진 영역일 때는 각 영역의 특징 표(`detect.feature_table`)도 함께 표시됩니다.

---

## Command palette(Ctrl+P)

`Ctrl+P`를 누르면 **이름으로 어떤 동작이나 어떤 연산자든 실행**할 수 있는 퍼지 검색 대화상자가 열립니다. 접두 일치 > 단어 접두 일치 > 부분 일치 순으로 순위가 매겨집니다(`palette_filter`, Qt에 의존하지 않고 단위 테스트됨). 동작(예: `▸ Open image`)이 먼저 나오고, 이어서 모든 연산자(예: `op: gaussian`)가 나열되며, Enter로 실행합니다. 키보드만으로 연산자 삽입까지 완결할 수 있습니다.

---

## 키보드 단축키

앱 내에서는 **Help ▸ Keyboard shortcuts(Ctrl+F1)**로 전체 목록이 표로 표시됩니다(자체 문서화). 주요 항목(`studio.py`의 `act_*` 정의 기준):

| 동작 | 단축키 | 동작 | 단축키 |
|---|---|---|---|
| Open image | `Ctrl+O` | Remove stage | `Del` |
| Duplicate stage | `Ctrl+D` | Move stage up / down | `Ctrl+↑` / `Ctrl+↓` |
| Save result | `Ctrl+S` | Clear pipeline | `Ctrl+Shift+Backspace` |
| Open pipeline | `Ctrl+Shift+O` | Zoom in / out | `Ctrl+=` / `Ctrl+-` |
| Save pipeline | `Ctrl+Shift+S` | Fit / Actual size (1:1) | `Ctrl+0` / `Ctrl+Alt+1` |
| Export | `Ctrl+E` | 3D surface | `Ctrl+Alt+3` |
| Quit | `Ctrl+Q` | Reset to start | `Home` |
| Command palette | `Ctrl+P` | Step forward | `Ctrl+→` |
| Keyboard shortcuts | `Ctrl+F1` | Run all | `Ctrl+Enter` |
| Image Viewer | `Ctrl+Shift+I` | Run a ledger op | `Ctrl+Shift+L` |
| Pipeline as code → editor | `Ctrl+Shift+E` | Help for the selected operator | `F1` |
| Undo | `Ctrl+Z` | Redo | `Ctrl+Shift+Z` / `Ctrl+Y` |

각 동작은 메뉴·툴바·버튼 중 어느 것에서 호출하든 동일한 핸들러가 실행됩니다(하나의 동작, 여러 개의 입구).

---

## HDevelop `dev_*` 렌더링 제어 지시문

HDevelop과 마찬가지로, **프로그램에서 렌더링 동작을 제어**할 수 있습니다. Program 창의
스크립트에 `dev_*` 행을 쓰면, 이미지 단계가 아니라 **표시 지시문**으로 해석되어
Apply 시 적용됩니다(`docs/HDEVELOP_DEV_OPS.md`에 전체 43개 `dev_*`가 망라되어 있습니다).

| 지시문 | 효과 | 대응 UI |
|---|---|---|
| `dev_update_window ('off'|'on')` | 그래픽 창의 자동 갱신 전환 | View ▸ Display updates ▸ Graphics window |
| `dev_update_var ('off'|'on')` | 변수 창의 자동 갱신 전환 | 위와 동일, Variable window |
| `dev_update_pc ('off'|'on')` | 실행 커서 갱신 전환 | 위와 동일, Program counter |
| `dev_update_time ('off'|'on')` | 행별 처리 시간 표시 전환 | 위와 동일, Operator timings |
| `dev_update_off ()` / `dev_update_on ()` | 위 항목 전체를 일괄 off / on | 툴바 **Auto-update** 토글 |
| `dev_set_part (Row1, Col1, Row2, Col2)` | 표시 범위(확대/이동) 설정·음수=전체 | 마우스 휠/Fit과 병용 |
| `dev_set_lut ('gray'|'jet'|'viridis'…)` | 컬러맵(LUT) 전환 | View ▸ Display mode |
| `dev_clear_window ()` | 현재 창을 지움 | — |
| `set_system ('thread_num', N)` | OpenCV 작업 스레드 수 설정(0=기본/전체) | Tools ▸ System settings |
| `set_system ('operator_timeout', ms)` | 소프트 연산자 타임아웃(느린 단계를 Run status에서 경고) | 위와 동일 |
| `dev_set_draw ('fill'|'margin')` | region 오버레이의 채우기(fill)/윤곽(margin) 전환 | View ▸ Display mode = region overlay |
| `dev_set_color ('red'|'green'…)` | region 오버레이 색상 | 위와 동일 |
| `dev_set_line_width (N)` | margin 윤곽선 두께(px) | 위와 동일 |
| `dev_disp_text ('label', Row, Col)` | 결과 위에 텍스트 주석 추가(다음 렌더링/`dev_clear_window`에서 사라짐) | — |
| `dev_open_window (Row, Col, W, H)` | 그래픽 창을 **열어서 배치하고 현재 창으로 지정**(다시 Apply해도 같은 창을 재배치=증식하지 않음) | Ctrl+G / Window ▸ Graphics |
| `dev_set_window (Handle)` | 핸들로 현재 창 전환 | 창 클릭 |
| `dev_set_window_extents (Row, Col, W, H)` | 현재 창의 위치·크기(-1=현재 상태 유지) | 창 드래그 |
| `dev_close_window ()` | 현재 창을 닫음(상주하는 메인 창은 보호됨) | 창의 × |
| `set_system ('max_graphics_windows', N)` | 창 개수 상한(기본 256·모든 경로 fail-closed) | Tools ▸ System settings ▸ Windows |

**용도**: 맨 앞에 `dev_update_off ()`를 두면 **렌더링 비용 없이** 무거운 처리나 대량 편집을 할 수 있고,
`dev_update_on ()`으로 현재 상태까지 한 번에 갱신할 수 있습니다(HDevelop의 성능 기법과 동일). 갱신이
꺼져 있는 동안에는 상태 표시줄 오른쪽에 `updates off: …`가 표시되므로, 정지된 상태가 "고장난 것처럼"
보이는 일은 없습니다. 툴바의 **Auto-update** 토글로도 동일하게 전환할 수 있습니다.

**주의**(정직한 고지): `dev_*`는 파이프라인 단계와 달리 `if`/`for`를 따르지 않고 **무조건 적용**됩니다
(분기 안에 두어도 실행됩니다). 최상위 레벨에 작성하세요. 지원되지 않는 `dev_*`는 오류가 됩니다.

**직접 실행해 보기**: **File ▸ dev_* visualization demo**를 실행하면, coins 이미지 + 위의 `dev_*`를
실제로 사용하는 HDevelop 프로그램(분할→영역을 청록색 윤곽선 + 레이블로 표시)이 로드되어 적용됩니다.
연습용 샘플 이미지는 **File ▸ Sample images**(16장, 출처는 `studio_assets/sample_images/manifest.json`
참조. 합성 이미지 = 자체 제작물／`coins`·`camera` 등 = skimage.data의 BSD/퍼블릭 도메인 소재.
`tools/gen_sample_images.py`로 재생성 가능)에 있습니다. 그중 5장은 외관 검사(FA)용 장면으로, 사진이 아니라
조명·반사 물리 계산(`illumdesign`)과 PoC의 촬상 모델로 만든 것입니다: 헤어라인 금속의 흠집, 수지의 찍힘과
이물 섬유, 각인된 로트 번호, 백라이트로 본 구멍 뚫린 플레이트, 용접 X선 영상의 기공. 각각 결함의 정답 마스크
(`<이름>.truth.png`)와 manifest의 설명이 있고, "FA — ..." 레시피 하나와 짝을 이루며(그 레시피가 결함을
찾는다는 것을 테스트로 확인), `tools/gen_fa_samples.py`로 재생성합니다.

---

## 다국어 지원(표 기반)

선택할 수 있는 언어는 `studio_assets/i18n.json`의 `languages`에 나열된 언어입니다(2026-12-21 기준 en / ja / zh / tw / ko / de / hi).
UI 언어는 **Tools ▸ Language / 言語 / 语言**에서 전환할 수 있습니다(선택이 기억됩니다). 번역문은
**`studio_assets/i18n.json`**에 일원화된 표로 관리되며, 코드 변경 없이 언어를 추가할 수 있습니다:

- `languages` — 언어 목록(추가하면 메뉴에 자동으로 표시. 영어가 항상 기준)
- `tooltips` — 툴팁 번역문(영어 원문이 키)
- `strings` — **메뉴·버튼·대화상자 레이블 번역문**(영어 원문이 키. 2026-08-30
  추가. 일본어 40개 이상 항목 동봉, 미번역 문자열은 영어 그대로=우아한 저하)
- `guide` — 퀵 가이드 본문(Shift+F2)

연산자 도움말은 `op_help/<name>.<lang>.html`이 있으면 언어별로 표시됩니다. 정직한 고지:
실행 중 변화하는 상태 문구(`running…` / `PASS` 등)와 연산자 노트 본문은 현재
번역 대상이 아닙니다(연산자 노트의 영어화는 docstring 이중 언어화와 세트인 향후 과제입니다).

## Python 편집기와 IDE 기능(2026-08-30)

Studio는 "파이프라인에서만 코드를 호출할 수 있는" 단계를 넘어, **Python 개발 환경**으로도 사용할 수 있습니다.

- **Python Editor**(File ▸ Python Editor… / 갤러리의 "Open in editor"): 구문 강조 표시+
  줄 번호+자동 들여쓰기를 갖춘 **다중 탭** 편집기(HDevelop의 메인+서브 스크립트와 마찬가지로,
  여러 스크립트를 동시에 편집). **F5 / Run**으로 현재 탭을 서브프로세스에서 실행(저장소가
  PYTHONPATH에 등록되므로 `import fullseye`가 그대로 동작. 저장하지 않은 버퍼는 임시 사본으로
  실행되어 Save를 강제하지 않음). **Samples ▾**에서 모든 예제를 새 탭으로 열 수 있음(경로 없이
  열리므로 출하 시 샘플을 실수로 덮어쓸 수 없음). 실행에 사용할 인터프리터는 System settings ▸
  Editor에서 변경 가능.
- **MDI 코드 창**(갤러리의 "Open in window"): 예제 코드를 독립된 창으로
  **몇 개든 나란히** 배치해 일부를 선택해 복사할 수 있음(Window ▸ Tile/Cascade도 동작).
- **실행 제어**: 거터를 클릭해 중단점(=일시 정지) 설정, **Continue** 버튼으로 실행 중인 줄에서
  다음 중단점/끝까지 재개, 단계를 우클릭한 **Run from here**로 임의의 줄부터 다시 시작
  (**Run to here**와 대응).
- **변수 감시**: Variables 창에 임의의 표현식(`v.mean()` / `np.percentile(v, 99)` /
  `(v > 0.5).sum()` 등. `v`=선택된 변수, `np`=numpy, `img`=입력)을 등록하면, 선택 변경이나
  파이프라인 변경 때마다 **자동으로 재평가**됩니다. 평가에 실패한 표현식은 그 줄에 ⚠가 표시됩니다
  (패널은 죽지 않음). 변수를 **우클릭 ▸ Inspect in popup…**하면 타입별 검사+백분위수+값 미리보기가
  즉시 표시됩니다. 알려진 제약(정직한 고지): 감시 표현식은 GUI 스레드에서 동기적으로 평가되므로,
  **매우 무거운 표현식**(거대 배열 전체 스캔 등)은 그동안 UI가 멈춥니다. 무거운 집계는 표현식을
  가볍게 하거나 Python Editor 쪽에서 실행하세요.
- **System settings**(Tools ▸ System settings… / Ctrl+,): 카테고리 트리+페이지 구성.
  Execution(스레드 수 / 타임아웃)·Windows(창 개수 상한)·Display(기본 LUT / region 렌더링)·
  Editor(글꼴 크기 / 실행 인터프리터).

## 드래그 앤 드롭으로 열 수 있는 것(2026-10-03)

파일이나 폴더를 **메인 창에 끌어다 놓으면** 종류에 맞는 창이 열립니다(여러 개를 한꺼번에 놓으면 여러 창).
전체 목록은 **Help ▸ 열 수 있는 파일(드래그 앤 드롭)…** 에 있습니다. 그 표는 Studio가 실제로 쓰는 확장자
상수에서 만들어지므로 이 절보다 새로울 수 있습니다.

| 놓는 것 | 여는 곳 | 비고 |
|---|---|---|
| 이미지(png / jpg / tif / webp / pgm / pfm / jp2 …), 폴더 | 이미지 뷰어 | 목록, 확대, 픽셀 값, 히스토그램, '파이프라인 입력으로 사용'. 폴더는 바로 안의 이미지 |
| `.py` | Python 편집기(파일마다 탭 하나) | |
| `.json` | 파이프라인 | |
| 점군과 메시(PLY / STL / PCD / OBJ / OFF / XYZ) | 3-D 뷰어 | **ASCII와 바이너리 모두**(PLY는 리틀·빅 엔디언, PCD는 binary_compressed도) |
| 3DGS(`.ply` / `.splat`) | 3-D 뷰어 | 색은 구면 조화 DC 항, 불투명도 0.05 미만은 숨김 |
| 의료 볼륨(NIfTI / NRRD / MHA / DICOM) | 3-D 뷰어 | SimpleITK 등이 필요 |
| glTF(`.glb` / `.gltf`), LiDAR(`.las` / `.laz`) | 3-D 뷰어 | pygltflib / laspy 필요 |
| 로봇(MJCF / URDF) | 3-D 뷰어 | `.xml`은 루트가 `<mujoco>` 또는 `<robot>`일 때만. mujoco 필요 |
| 모션 캡처(`.bvh`), 뉴런 형태(`.swc`) | 3-D 뷰어 | BVH 관절 궤적을 시간으로 색칠 |
| 동영상, 애니메이션 GIF, HDF5 | 비디오 큐브 | |
| 이벤트 카메라 (x, y, t, p)(txt / csv / npy / npz) | 비디오 큐브 | 내용으로 판별해 극성 프레임으로 |
| `.npy` | 형태로 분류 | 2-D → 입력 이미지, (N, 3 / 6) → 점군, 3-D → 볼륨 |
| Markdown, SVG | 문서 뷰어 | |
| 오디오(wav / mp3 / flac / ogg …) | 오디오 창 | 파형, 스펙트로그램, 재생. WAV 이외는 soundfile |
| 로봇 모델 + qpos `.npy` (T, nq) 를 함께 | 로봇 재생 | 슬라이더와 재생 버튼 |

## 대장 op를 눌러 시험하기(Tools ▸ 대장 op 실행…, Ctrl+Shift+L)(2026-10-03)

형식 대장의 op(PIV·수학·운전·3-D 등 약 1,700개)를 **인수의 형식에 맞는 입력란**으로 실행하는 창입니다.
왼쪽 검색란에 이름이나 단어를 넣고 op를 고르면 오른쪽에 인수 양식이 나타납니다.

- **데이터 입력**은 "샘플(합성)", "현재 이미지", "직전 결과" 중에서 고릅니다. 샘플은 op마다 합성한 참값이 있는 입력이고,
  "직전 결과"는 **이 창에서 마지막으로 실행한 op의 결과**이므로 op를 다시 고르면 앞의 결과를 다음 op에 넘길 수 있습니다
  (예: `ode_vector_field_grid`로 흐름장을 만들고 `piv_quiver`의 입력을 "직전 결과"로 하면 화살표 그림). 형식이 맞지 않는 입력
  (flow2d 칸에 "현재 이미지" 등)은 실행하지 않고 이유를 알려 줍니다.
- **인수**: 정수는 정수 상자, 실수는 실수 상자, 참거짓은 체크, 후보가 있는 인수는 선택, 그 밖에는 한 줄 입력입니다.
  빈칸은 기본값, `None`이라고 쓰면 None, 목록은 `1, 2, 3`. 행렬이나 사전 샘플은 `<sample>` 표시로 보관합니다.
  읽을 수 없는 값은 **조용히 기본값으로 되돌리지 않고**, 어느 인수가 왜 읽히지 않는지 알려 줍니다.
- **실행**하면 결과를 그림과 내용(모양·값 범위·열)으로 보여 주고, **같은 일을 하는 한 줄 Python**을 냅니다
  ("코드 복사"로 스크립트에 바로 붙일 수 있습니다. MATLAB의 명령 기록에 해당합니다).
- "**값이 바뀌면 자동으로 다시 실행**"을 켜면 값을 바꿀 때마다 다시 실행합니다.
- **한 번의 클릭으로 에디터에**: "에디터에 넣기"는 창의 코드(샘플 재생성까지 포함한 **그대로 실행되는 스크립트**)를
  Python 에디터의 커서 위치에 넣습니다(에디터가 없으면 엶. import는 문서에 없는 것만 맨 위에 추가).
  "기록을 스크립트로"는 이 창에서 성공한 실행을 순서대로 하나로 모읍니다("직전 결과"로 이은 절차가 `result = …`의 연속이 됨).
- **에디터 쪽에서도**: Python 에디터에서 `fs.ledger.`나 `fs.` 뒤에 입력하면 이름 후보가 나옵니다(Ctrl+Space로 언제든).
  대장 op를 고르면 `dem_slope(dem, cell_size=)`처럼 **데이터 인수와 필수 인수를 늘어놓은 형태**가 들어가고 커서가 첫 빈칸에 옵니다.
  op 이름 위에서 오른쪽 클릭하거나 Ctrl+Shift+L을 누르면 그 op의 실행 창이 열립니다.
- **명령 팔레트(Ctrl+P)**: `ledger: 이름`으로 어떤 대장 op의 창이든 세 번(Ctrl+P → 이름 → Enter)에 엽니다.
- **보고 있는 결과에서**: 메인 화면의 이미지를 오른쪽 클릭 → "파이프라인을 코드로 에디터에"(Ctrl+Shift+E, 열린 이미지를 읽어 실행하는 스크립트) / "이 결과를 대장 op로…"(실행 창의 이미지 입력에 지금 보는 결과가 처음부터 선택됨).

샘플로 실행되지 않는 op도 있습니다(op별 샘플을 만드는 방식의 한계로, 2026-10-03 실측에서는 60개 중 27개가 샘플 그대로 실행됨).
창이 실패를 늘리지 않는다는 것은 "샘플을 op에 직접 넘긴 결과와 일치한다"는 게이트로 확인합니다.

### CSV 열을 테이블 연산에 할당

형식 입력이 `table`이면 기존 원장 실행기에서 **CSV 파일…**을 선택한다. 각 역할은 실제 열에서만 고른다. 게이지 R&R은
`part / 부품 ID`, `operator / 측정자`, `value / 측정값`을 사용한다. 검사는 행 수, 고유 키, 결측값과 반복 수를 보여 준다.
반복 수가 다른 그룹은 이름과 함께 실행 전에 거부하고 자동 보정하지 않는다. 할당은 연산과 헤더 서명별로 저장되어 같은 형식에서만
재사용된다. CSV는 수정하거나 이름을 바꾸지 않는다.

### 결과 뷰의 표시 방법

| 결과 | 표시 방법 |
|---|---|
| `flow2d` `(2, h, w)` | 색상 = 방향, 밝기 = 속도인 색상환 그림 위에 화살표 그림(가장 긴 화살표 = 간격의 0.9배) |
| 1차원 수열 | 꺾은선(MATLAB의 `plot(y)`) |
| 표(dict) | 길이가 같은 수치 열을 겹쳐 꺾은선으로. `t` / `x` / `freq` … 열이 있으면 가로축으로 |
| `(h, w, 4)` / `(h, w, 1)` / 복소수 | 흰 바탕에 합성한 RGB / 회색조 / 절댓값 \|z\| |
| 빈 배열·4차원 이상 | 모양과 값 범위를 글로(첫 값을 "스칼라"로 보이지 않음) |

## 결과 캐시, 확인 필요 표시, 입력 이미지 참조(2026-10-19)

- **단계별 결과 캐시**: 노브를 움직이면 그 단계와 뒤 단계만 다시 계산하고, 앞 단계의 결과는 재사용합니다. 각 단계 행의 오른쪽 끝에 이번에 계산한 단계는 `⟳ calc`, 캐시에서 가져온 단계는 `↺ cache`로 표시됩니다. 이미지를 바꾸거나 단계를 재배열·삭제하면 영향을 받는 단계부터 뒤의 캐시가 버려집니다. 캐시는 단계마다 최신 1건만 보관하므로 노브를 반복해서 움직여도 늘어나지 않습니다.
- **확인 필요 표시(⚠)**: "실행되었는가(ran)"와 "결과가 타당한가(valid)"를 따로 기록합니다. 결과에 NaN / Inf가 있거나, 비어 있거나, 모든 픽셀이 같으면 해당 단계 행에 `⚠`가 붙고 툴팁과 Problems에 이유가 표시됩니다(`✕` 오류와는 별도의 행). 결과가 `converged` / `valid` / `ok` 같은 필드를 가진 표라면 그 보고를 그대로 옮깁니다. 타당성 정보가 없는 결과는 "타당성 미판정"으로 표시하며 OK라고 하지 않습니다. Run all 뒤 상태 표시줄에 "실행: 완료 / 결과: 확인 필요 (이유)" 또는 "실행: 완료 / 결과: 타당성 미판정"이 나타납니다. Studio는 **보고만** 하며 op의 수치 문제를 고치거나 값을 바꾸지 않습니다.
- **입력 이미지 참조**: Save pipeline은 불러온 이미지 파일의 참조(주어진 그대로의 경로, 파일 sha256, shape, dtype)를 JSON의 `input`에 남깁니다. 열 때 파일이 있고 sha256이 일치하면 조용히 다시 불러옵니다. 파일은 있지만 내용이 바뀌었으면 불러온 뒤 Problems에 "input file changed since save"를 표시합니다. 찾을 수 없으면 현재 이미지를 유지하고 "input not found: 경로"를 표시합니다(`.json`과 같은 폴더의 같은 이름 파일을 재연결 후보로 시도합니다). `input`이 없는 예전 JSON은 이전과 똑같이 열립니다.
- **원래 배열을 고쳐 썼을 때(1.4.0부터)**: Studio는 전달받은 입력 이미지의 읽기 전용 사본을 보관합니다. 직접 만든 프로그램에서 Studio 모델을 쓰고, 전달한 뒤에 원래 배열을 고쳐 썼다면 `set_image`로 다시 전달하십시오. 그때까지 결과는 전달한 시점의 이미지로 계산됩니다.
- **단계 썸네일(2026-10-20)**: 각 단계 행 왼쪽에 그 단계 결과의 작은 그림(약 48×36 픽셀)이 표시됩니다. 영역은 이진 그림, 윤곽은 선, 표나 스칼라는 종류를 나타내는 기호입니다. 그림은 캐시에 이미 있는 결과로만 만들며, 그림을 위해 단계를 다시 계산하지 않습니다. 아직 계산하지 않은 단계는 “未計算 / not computed”, 이전에 계산했지만 노브나 이미지가 바뀐 단계는 오래된 그림 대신 “再計算が必要 / recompute needed”로 표시됩니다. 단계마다 작은 배열만 따로 보관하므로 큰 이미지에서도 메모리가 거의 늘지 않습니다. 목록을 다시 만드는 것만으로는 단계가 계산되지 않습니다(실행, 스텝, 노브 조작이 끝났을 때만 계산). _(ja)_
- **단계 입력→출력 패널(Window ▸ Panels ▸ Stage in → out)**: 단계를 선택하면 그 입력과 출력을 같은 표시 모드와 값 범위로 나란히 보여 주고, 아래에 한 줄로 차이를 표시합니다. 영역/레이블 결과는 “영역 수 128 → 37”, 이미지는 평균·σ·최솟값·최댓값의 전후, 표는 행과 열의 수, 윤곽은 개수입니다. 패널이 닫혀 있는 동안에는 아무것도 계산하지 않습니다.
- **우회(Ctrl+B / 단계 오른쪽 클릭 메뉴)**: 선택한 단계를 지우지 않고 잠시 꺼 둡니다. 그 단계는 입력을 그대로 통과시키며 목록에서 회색 취소선으로 표시됩니다. 실행 취소 기록은 “remove”가 아니라 “bypass”로 남습니다. 우회는 프로젝트 파일에 단계의 4번째 요소 `true`로 저장되고(꺼져 있으면 아무것도 쓰지 않으므로 쓰지 않는 파일은 이전과 바이트가 같습니다), 캐시 키에 포함되어 전환하면 그 단계부터 다시 계산합니다. Python 내보내기에는 `# bypassed: op` 주석 줄만 남고, 내보낸 스크립트의 결과는 화면과 같습니다. Program 텍스트에서 우회된 단계는 `# bypassed: op (a, b)` 줄이 되며, “Apply”가 이를 다시 읽으므로 표시가 유지됩니다.
- **앞뒤 값 비교 띠(노브 아래의 "Try nearby values")**: 선택한 단계의 결과를 현재 노브 값보다 조금 작은 값과 조금 큰 값 3개(또는 5개)에서의 작은 그림으로 나란히 보여 줍니다. 값 간격은 스펙의 단계 크기와 범위의 1/10 중 큰 쪽입니다(로그 눈금 스펙이면 등비). 정수나 선택지 노브는 이웃한 값을 쓰고, 허용 범위 밖으로는 나가지 않습니다. 띠를 펼친 동안에만 계산하며, 앞 단계의 캐시에서 출발해 **그 단계만** 후보마다 한 번씩 실행합니다(다른 단계는 실행하지 않습니다). 그림은 모두 같은 표시 범위로 보여 주고 작은 그림만 보관하므로 큰 이미지에서도 메모리가 거의 늘지 않습니다. 그림을 클릭해도 아무것도 바뀌지 않으며, 고른 그림 아래의 "Adopt this value"를 누르면 슬라이더와 같은 경로로 값이 들어가고 실행 취소는 한 단계("change blur σ" 등)입니다. 메인 이미지에서 Shift + 드래그로 영역을 지정했다면(Shift + 클릭으로 해제) 띠는 그 영역만 그립니다.
- **A를 고정하고 B와 비교(도구 모음 "Pin as A" / Ctrl+Shift+A, Window ▸ Panels ▸ A / B)**: 단계 목록(우회 표시 포함), 입력 참조, 최종 결과, 표시 설정을 얼려 둡니다. 결과는 읽기 전용 복사본 하나로, 이후 몇 번을 실행해도 바뀌지 않습니다. 최대 2개까지 보관하며 세 번째부터는 가장 오래된 것을 버립니다(상태 표시줄에 표시). A / B 패널은 A와 실시간 결과 B를 나란히, 스와이프(경계선 드래그), 깜빡임(기본 500 ms, 패널을 닫으면 멈춤), 차이(절댓값 / 부호 있음(0이 흰색인 대칭 색상표) / 비율 log2)로 보여 줍니다. A와 B는 A ∪ B에서 정한 같은 표시 범위를 씁니다. 아래 "What changed"에는 A 이후 추가·삭제·변경(이전 값 → 새 값, 단위 포함)·우회·입력 변경이 순서대로 나옵니다. "Restore A"는 A의 파이프라인을 되돌리고(실행 취소 한 단계), "Adopt B"는 A를 버리며, "Keep both"는 B를 두 번째 스냅샷으로 고정합니다. 프로젝트 파일에는 `pinned`에 단계·입력·표시·메모만 저장하고(배열은 저장하지 않음) 열 때 배열을 다시 계산합니다. 다시 계산할 수 없으면 고정은 남기고 Problems에 "cannot recompute A"가 표시됩니다. `pinned`가 없는 이전 파일은 그대로 열립니다.
- **확대·이동·커서 동기화**: "Stage in → out" 패널과 A / B 패널의 그림은 함께 확대·이동하고, 한쪽에 커서를 올리면 다른 쪽의 같은 픽셀에 십자선이 표시됩니다. A / B 패널에서 "sync the main view too"를 켜면 메인 이미지도 함께 움직입니다.


## 폴더에 같은 처리를 적용

Run ▸ **이 처리를 폴더에 적용…** 에서 입력 폴더와 파일 패턴을 고르고, 첫 장·가운데 장·마지막 장 또는 임의의 한 장으로 결과를 확인한 뒤 전체를 실행할 수 있습니다. 실행을 시작할 때 입력과 처리 열을 한 번만 고정하므로, 도중에 노브를 바꿔도 진행 중인 배치의 조건은 바뀌지 않습니다.

같은 이름의 파일은 "덮어쓰지 않음" "덮어씀" "일련번호 붙임" 중에서 고르고, 하위 폴더를 대상으로 하면 출력 쪽에도 같은 계층을 만듭니다. `summary.csv` 에는 파일 이름, 상태, 처리 시간, 숫자 출력, 오류 이유가 들어갑니다. 한 장의 읽기나 처리가 실패해도 나머지는 계속 진행하며, 끝난 뒤 실패한 파일과 이유를 목록으로 확인할 수 있습니다. 정지 요청은 현재 한 장이 끝나는 경계에서 받아들여지고, 실제로 멈출 때까지 "정지됨"을 표시하지 않습니다.

## 작업 모드와 패널

위쪽 막대에서 처리 구성, 결과 비교, 수치 조사, 코드 만들기를 선택하면 해당 작업에 필요한 패널이 커지고 나머지는 접힙니다. Ctrl+1~4로도 전환할 수 있습니다. 입력, 처리 단계, 계산된 결과는 바뀌지 않으며 모드별로 직접 조정한 패널 배치도 기억됩니다. F11은 잠시 이미지만 크게 표시하고 Esc는 직전 배치를 정확히 복원합니다. “패널 찾기…”에서는 일본어나 영어 이름으로 숨은 패널을 다시 표시할 수 있습니다.

## 표시 범위와 원본 데이터

**이미지마다 자동**은 이미지별로 범위를 계산하고, **비교 이미지에서 공통**은 A/B 전체에 한 범위를 사용하며, **수동**은 값 범위를 사용하는 표시 모드에 입력한 하한과 상한을 적용합니다. `region overlay`처럼 범위를 사용하지 않는 모드는 라벨에 그 사실을 표시합니다. “표시 처리만 적용”이라는 안내처럼 원본 값은 바뀌지 않습니다. NaN과 Inf는 자홍색으로, 범위 밖 값은 끝 색으로 표시하고 픽셀 수를 경고합니다. 저장할 때는 **원시 값 저장(.npy)…**, **표시 이미지 저장(.png)…**, **둘 다 저장…** 중에서 고르며 기본값은 원본 수치 저장입니다.

## Export와 Save/Open의 관계

Studio에서 구성한 파이프라인은 3가지 형태로 가지고 나갈 수 있습니다.

| 형식 | 내보내는 방법 | 사용처 |
|---|---|---|
| `--ops` 문자열 | Export(Ctrl+E) | CLI의 `imgevolve.py pipeline --ops "…"` / `run "…"`에 붙여넣기 |
| Python 함수 | Export(Ctrl+E) | 자신의 코드에 `fullseye.run_pipeline(...)`로 내장 |
| JSON | Save pipeline(Ctrl+Shift+S) | `FullseyeEngine.load(...)` / `imgevolve.py run pipeline.json`으로 실행 |

**설계는 Studio에서, 실행은 코드/CLI에서**라는 HDevelop→HDevEngine에 해당하는 흐름은 JSON을 매개로 이루어집니다. JSON을 받아 실행하는 쪽은 [ENGINE.md](ENGINE.ko.md)를 참조하세요.

---

## 관련 문서

- [STUDIO_UX.md](STUDIO_UX.md) — 디자인 시스템·UX 개선의 의도와 배경(디자인 관점)
- [V14.md](V14.md) / [PERCEPTION.md](PERCEPTION.md) — 지각 패널의 내용(flow / stereo / terrain)
- [ENGINE.md](ENGINE.ko.md) — 내보낸 파이프라인 실행하기
- [GETTING_STARTED.md](GETTING_STARTED.ko.md) — 5분 만에 시작하기
- **내보낸 Python 검증(Run ▸ Verify exported Python / Ctrl+Shift+R)**: 편집 가능한 내보내기 코드를 격리된 Python 프로세스에서 실행하고 모든 중간 단계를 GUI 결과와 비교합니다. 절대·상대 허용 오차와 NaN을 같은 위치로 제한할지, 무시할지, 금지할지를 선택할 수 있습니다. shape와 dtype은 항상 같아야 합니다. 불일치는 Problems에 추가되어 처음 다른 단계로 이동할 수 있으며 Studio는 값을 바꾸지 않고 보고만 합니다.
