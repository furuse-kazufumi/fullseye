---
title: "はじめかた（5分で動かす）"
description: "Fullseyeをインストールし、最初のオペレータを5分で実行する手順です。"
lang: ja
---
# はじめかた（5分で動かす）

<!-- i18n-switcher -->
**日本語** · [English](./GETTING_STARTED.en.md) · [简体中文](./GETTING_STARTED.zh.md) · [繁體中文](./GETTING_STARTED.tw.md) · [한국어](./GETTING_STARTED.ko.md) · [Deutsch](./GETTING_STARTED.de.md) · [हिन्दी](./GETTING_STARTED.hi.md)

## どれが自分の仕事か(3 つの入口)

Fullseye は広いので、**最初に開く 1 本**を決められないと止まります。ここに挙げるのは
新しく書いたデモではなく、**すでに門が毎回走らせている例**です(落ちたら CI が赤くなる)。

| 入口 | 想定する人 | 5 分:まず動かす | 30 分:中を追う | 半日:自分のデータで |
|---|---|---|---|---|
| **説明できる外観検査** | 検査・品質保証 | `python -m examples.poc_solder_fillet_aoi` はんだフィレットの AOI | `python -m examples.poc_fabric_defect` 見逃しと誤検出を分けて数える | [CAPABILITIES.md](CAPABILITIES.md) の「見つける」→ Studio で自分の画像に |
| **ロボットのための 3-D** | ロボット・3-D 計測 | `python -m examples.perception_pipeline` ステレオ→深度→点群→通行可能性 | `python -m examples.grasp_pose` 点群をモデルに合わせて 6-DoF 姿勢と把持方向 | [EXAMPLES_3D.md](EXAMPLES_3D.md) → 自分の点群・メッシュを入れる |
| **物理に基づく非破壊検査** | X 線・光学・計測 | `python -m examples.ct_reconstruction` 投影→再構成→寸法 mm と欠陥数 | `python -m examples.poc_ct_void_morphology` 合否 1 個の数字が形に盲目な理由 | [CAPABILITIES.md](CAPABILITIES.md) の「形にする」→ 自分のボリューム |

合成シーンや既知寸法を使って結果を確かめます。比較手法を併記する PoC もあります。検証範囲は、実行される試験と実データの有無を集計した [MATURITY.md](MATURITY.md) に載っています。
図の書き出しを止めて数値だけ確認するには、環境変数 `FULLSEYE_FIGURES=off` を設定します。

上の `python -m examples.<name>` は PyPI からインストールした後、任意の作業フォルダで
実行できます。clone を使う場合は、対応する `py -3.11 examples/<name>.py` を clone の根から実行してください。

---

Fullseye（作業名 imgevolve）を最短で動かすためのガイドです。**インストール → 最初のパイプラインを作る → 実行する → 結果を見る** の順に、詰まらない導線で進めます。より詳しい環境構築は [INSTALL.md](INSTALL.md)、Studio の全機能は [STUDIO_GUIDE.md](STUDIO_GUIDE.md)、コードからの実行は [ENGINE.md](ENGINE.md) を参照してください。

Fullseye は **numpy 配列を入力・出力とする画像処理オペレータ・ライブラリ**であり、その上に **HDevelop 風のビジュアル・パイプライン設計環境（Fullseye Studio）** と **実行ランタイム（FullseyeEngine）** が載っています。HALCON/HDevelop で言えば「HDevelop で手順を組み、HDevEngine で自分のアプリから呼ぶ」という 2 段構えを、そのまま Python + numpy で再現したものです。

---

## 1. インストール（1分）

前提: **Python 3.11**（Windows は `py -3.11`、Linux は `python3.11`）。以下の `python` はインストールに使った同じ Python を指します。

```powershell
py -3.11 -m pip install fullseye
python -m fullseye --version
```

コア API は **numpy と scipy**で動きます。標準の `pip install fullseye` は、Studio 用の PySide6-Essentials、画像 I/O 用の Pillow、scikit-image なども一緒に導入します(直接の依存の一覧は `pyproject.toml` の `dependencies`)。OpenCV・PyWavelets・mahotas / SimpleITK など重い追加バックエンドだけが任意で、入っていなくても、そのバックエンド固有のオペレータだけが無効になるだけです（graceful degradation）。

```powershell
py -3.11 -m pip install "fullseye[opencv]" # OpenCV 固有の画像 API と cv_* 系
python -m studio                           # Studio は標準インストール直後に起動できる
```

extras の一覧と意味は [INSTALL.md](INSTALL.md) にまとめてあります。`gui` と `pil` は既存の install 指定を壊さない空の互換別名です。

インストールの後の手順は、端末でも読めます。`fullseye guide` が最初の手順(Studio・op の探し方・自分の画像でのパイプライン・MCP・文書検索・`fullseye doctor`)を英語か日本語で出し(`--lang en` / `--lang ja`)、`fullseye guide --for-llm` は同じ手順を AI エージェント向けの Markdown で出します。`fullseye guide --mcp-config <client>` は MCP クライアントに貼るサーバの項目を出します(`<client>` = `generic` / `qwen` / `claude` / `gemini` / `cursor` / `vscode` / `copilot-cli` / `codex`。`codex` は TOML、ほかは JSON)。コマンドが PATH に無いときは `python -m fullseye guide`。引数なしの `fullseye` は、どこから始めるかの短い 1 ページを出すだけです。

`PYTHONPATH` だけで読み込んだソースから MCP を起動できない場合は、guide が標準エラーに案内を出します。その Python で `pip install -e .` を行うか wheel からインストールしてから、設定を使ってください。

### Windows PowerShell でコード例を実行する

複数行の Python を PowerShell に直接貼ると、シェルが引用符を解釈してコードを壊すことがあります。
次のどちらかを使ってください。

```powershell
# 「まず 1 個のオペレータを動かす」の Python 例を first_run.py として保存
py -3.11 first_run.py

# 保存したくない場合: here-string を Python の標準入力へ渡す
@'
import fullseye
print(fullseye.op_names()[:3])
'@ | python -
```

開発する人は、リポジトリを checkout して editable install を使います。

```powershell
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
py -3.11 -m pip install -e .
```

> インストールせずに試すこともできます。リポジトリ直下（`<path-to-fullseye>`）を作業ディレクトリにし、環境変数 `PYTHONPATH` にそのパスを通せば `import fullseye` は動きます。ただし `fullseye` / `fullseye-studio` というコマンド（コンソールスクリプト）は `pip install -e .` を実行して初めて使えるようになります。

---

## 2. まず 1 個のオペレータを動かす（Python）

```python
import fullseye, numpy as np

frame = np.clip(np.random.default_rng(0).random((64, 64)), 0, 1)   # gray H×W in [0,1]

edges = fullseye.apply(frame, "sobel_amp")     # image → image（勾配強度）
seg   = fullseye.apply(frame, "otsu")          # image → region（0/1 の二値）
n     = fullseye.apply(seg,   "count_obj")     # region → feature（オブジェクト数＝Python float）
print(n)                                       # 例: 25.0
```

> **引数の順は `apply(image, name, a, b)`** — 第 1 引数が配列、第 2 引数が op 名です。逆に渡すと
> 0.1.9 からは `TypeError: ... arguments look swapped` で止まります（0.1.8 までは numpy の
> 「truth value of an array is ambiguous」という無関係なエラーになっていました）。
> `a`/`b` は 0..1 の有限値。文字列・`None`・NaN は即 `TypeError`/`ValueError`、範囲外は切り詰めて台帳に記録されます。

- `apply(image, name, a=0.5, b=0.5)` は **1 個のオペレータ**を適用します。`name` は **オペレータ名**（例 `gaussian`）でも **HALCON エイリアス**（例 `gauss_filter`）でも解決されます。
- `a`、`b` は各オペレータが持つ **2 つのつまみ（0.0〜1.0）**。意味はオペレータごとに異なります（半径・しきい値・σ など）。
- 出力データ種はオペレータで決まります: `image`（gray）/ `region`（二値）/ `feature`（スカラ float）/ `color`（RGB）/ `contour`（XLD）/ `volume`（3D）。
- **失敗したらどうなるか**（2026-09-03〜）: 既定 `on_error="fallback"` では、op が内部で失敗しても型に合った無害な値（画像なら入力のコピー等）が返り、**同じ op につき 1 回だけ `FullseyeFallbackWarning`** が出ます。何が何回フォールバックしたかは `fullseye.fallbacks()` / `fullseye.fallback_counts()` で確認できます。`on_error="raise"` を渡す（または環境変数 `FULLSEYE_ON_ERROR=raise`）と **fail-closed** になり、op の本当の例外・dtype の契約違反（整数/bool 画像）・GPU カーネルの失敗がそのまま送出されます。**データ種の不一致は部分的にしか検査されません**（例: RGB `(H,W,3)` を 2-D op に渡すと体積として処理され、`raise` でも例外になりません — `docs/KNOWN_ISSUES.md` #32-4）。CI や検証では `raise` を推奨します。

整数画像の扱いは次の表のとおりです。

| 入力 | 既定 `on_error="fallback"` | 検証時 `on_error="raise"` |
|---|---|---|
| `uint8` / `uint16` / `bool` | float64 `[0,1]` へ変換して続行し、警告と台帳に記録 | 入口で拒否。例: `fullseye.apply(img, "gaussian", on_error="raise")` |
| float64 `[0,1]` | そのまま実行 | そのまま実行 |

`examples/quickstart.py` は API の段を先に実行します。wheel には checkout 専用の
`baseline.py` / `evolve.py` / `codegen.py` / `difftest.py` が無いため、その 4 段は
`checkout-only stages skipped` と表示して成功終了します。checkout では同じ段を実行します。
- **多入力 op**（`add_image` / `union2` など、`list_ops()` で `tier == "nary"`）は **入力をリストで**渡します: `fullseye.apply([img1, img2], "add_image")`。
- **テンプレートマッチ**（`ncc_locate` / `shape_locate`）は `template=` で探す画像を渡します: `corr, row, col = fullseye.apply(img, "ncc_locate", template=patch)`（戻り値の row/col は一致位置の**中心**）。テンプレート無しでは no-match の `[0, 0, 0]` が返ります。

どんなオペレータがあるかは次で探せます。

```python
fullseye.op_names()                 # 全レジストリ・オペレータ名
fullseye.list_ops(search="edge")    # 名前 / HALCON 名 / カテゴリを部分一致で検索
fullseye.list_ops(data_kind="region")  # 入力データ種で絞り込み
fullseye.categories()               # カテゴリの一覧
```

以前の `sort=` も使えます。旧名には非推奨の警告が出ます。新しいコードでは `data_kind=` を使います。

---

## 3. パイプラインを組む（複数オペレータをつなぐ）

複数のオペレータを順に通すのが「パイプライン」です。配列を各段にスレッドして最終結果を返します。

```python
# 全段で同じ a, b を使う（CLI と同じ形）
out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])

# 段ごとに違うつまみを使いたいとき（(name, a, b) のタプルで指定）
out = fullseye.run_pipeline(frame, [("gaussian", 0.3, 0.5), ("otsu", 0.4, 0.5)])
```

これは「smooth（平滑化）→ エッジ強度 → Otsu 二値化」で、画像から二値のエッジマップを作る典型例です。同梱レシピの一覧は `recipes.names()` で確認できます。

```python
import recipes
recipes.names()                                   # レシピ名の一覧
stages = recipes.stages("Edge — Sobel + Otsu")    # [(op, a, b), ...]
out = fullseye.run_pipeline(frame, stages)
```

---

## 4. ビジュアルに組む（Fullseye Studio）

コードを書かずに、オペレータを検索して並べ、つまみをスライダーで回し、1 段ずつ実行して途中結果を目で見ながら組めます。Studio は標準インストールに含まれます。最初の `fullseye` または `fullseye-studio` 実行時には、対話端末で Windows のスタートメニューまたは Linux のアプリメニューに一度だけ登録されます。不要なら `FULLSEYE_NO_SHORTCUTS=1`、または Studio 設定の `shortcuts/auto_register=false` を使います。

```powershell
python -m studio            # インストール先の module なので、作業フォルダを問わない
```

3 パネル構成です。

- **左（Operators）**: オペレータをカテゴリ / 検索で絞り、**ダブルクリックで挿入**（Edit ▸ Focus operator search = **Ctrl+F** で検索欄へ）。サンプルパイプラインもここから読み込めます。**Insert（＋）は HDevelop の演算子ウィンドウと同じ**で、パイプラインに段を足すと同時に Program ウィンドウのカーソル位置へ `op (a, b)` の 1 行を書き込みます（値は `repr` の全精度。Program に未適用の手編集があるときは行だけを挿入し、Apply で反映）。
- **中央（Pipeline）**: 並べた段の一覧。ドラッグや Ctrl+↑/↓ で並べ替え、選択した段の **つまみ a / b** を調整。つまみは常に 0..1 の値ですが、**op ごとの表示仕様（`param_specs.py`）があるものは実際の単位で操作できます** — `gaussian` なら σ を px で（スライダー + 単位付きスピン）、`median` なら核サイズを 3/5/7/9 のコンボで、`reg_erode` なら反復回数を整数スピンで、`aug_barrel` の b は「pincushion」チェックボックスで。右端の 0..1 スピンは常に生の値（正確な入力用）。仕様は ops.py の変換式（`0.3 + 2.7·a` など）から手書きし、テストで実装と突き合わせています（`tests/test_studio_params.py`）。仕様の無い op は従来どおり 0..1 のスライダー 2 本。段の一覧も表示単位で書かれます（`gaussian (blur σ=1.08 px, b=–)`）。**Reset（Home）→ Step（Ctrl+→）→ Run all（Ctrl+Enter）** で 1 段ずつ、または一気に実行。
- **右（Image / Perception / Analysis）**: 結果画像をズーム・パン表示、ヒストグラム、Inspector（image / region / feature の値を検査）、v14 の知覚パネル（オプティカルフロー / ステレオ深度など）。**画像ビューは右クリック**で Fit / 1:1 / Zoom / Save result / Save view as shown / Copy / Display mode / 3D surface（メニューと同じアクション）。追加で開いたグラフィックスウィンドウにも Fit・1:1・±・Save の小さなストリップと同じ右クリックメニューが付き、3-D ビューア（Ctrl+4）は右クリックで Reset view / 一人称（透視）切替 / Wireframe / Save screenshot。

組んだパイプラインは **Export（Ctrl+E）** で `--ops` 文字列や Python コードとして書き出せ、**Save pipeline（Ctrl+Shift+S）** で JSON 保存できます。全機能とショートカットは [STUDIO_GUIDE.md](STUDIO_GUIDE.md)、アプリ内では **Ctrl+F1** でショートカット一覧、**F1** で選択中の op のヘルプが出ます。

---

## 5. 保存したパイプラインを実行する（CLI / コード）

Studio で `Save pipeline` した JSON（あるいは `--ops` 文字列）を、そのままファイルに対して実行できます。これが HDevEngine 相当の「設計したものを書き直さずに実行する」経路です。

以下の例は空の作業フォルダで実行します。最初の Python 例の `frame` から入力画像を作り、Studio で保存する代わりに同じパイプラインを JSON に保存します。

```python
eng = fullseye.FullseyeEngine.from_ops("gaussian,sobel_amp,otsu")
eng.save("edge.json")
fullseye.write_image("in.png", frame)
```

```powershell
# 保存した JSON の I/O と各段を確認（画像なしで構造チェック）
python -m fullseye run edge.json --describe

# 画像に適用して結果を保存
python -m fullseye run edge.json in.png --out result.png

# 1 段ずつ結果を保存（step_00.png, step_01.png, ...）
python -m fullseye run edge.json in.png --stepwise --out step.png

# パイプラインを単体 Python 関数として書き出す
python -m fullseye run "gaussian,sobel_amp,otsu" --to-python
```

コードから実行する場合は `FullseyeEngine` を使います（詳細は [ENGINE.md](ENGINE.md)）。

```python
import fullseye
eng = fullseye.FullseyeEngine.load("edge.json")     # or .from_ops("gaussian,sobel_amp,otsu")
print(eng.input_kind(), "->", eng.output_kind())    # image -> region
out = eng.run(frame)                                # numpy in, numpy out
steps = eng.run_stepwise(frame)                     # 各段の途中結果（リスト）
```

---

## 6. 1 個ずつ CLI で適用する

画像ファイルを直接処理したいときは CLI が手軽です（画像 I/O に OpenCV か Pillow が必要）。

```powershell
python -m fullseye ops --search edge                    # オペレータを検索
python -m fullseye has gauss_filter                     # HALCON 名が実装済みか + 呼び方
python -m fullseye apply gauss_filter in.png out.png --a 0.6
python -m fullseye pipeline in.png out.png --ops "gaussian,sobel_amp,otsu"
```

`apply` / `pipeline` は各段で共通の `--a` / `--b` を取ります。段ごとに違うつまみを使いたいときは、上の `run_pipeline`（Python）か Studio を使ってください。

`python -m fullseye coverage` の章別集計には `data/halcon_operators.json` が必要です。リポジトリのルートで `python tools/halcon_scrape.py` を実行すると、ネットワーク経由で MVTec から取得できます。表がなくても `coverage` は同梱の HALCON 名簿の件数を報告し、`ops --search`、`has`、`doctor` はオフラインで使えます。
`python -m fullseye doctor` は、インストール先と読み込んだソースの不一致など、要対応の項目があれば終了コードが 0 以外になります。

---

## つまずいたら

| 症状 | 対処 |
|---|---|
| `ModuleNotFoundError: No module named 'fullseye'` | `pip install -e .` を実行するか、リポジトリ直下を `PYTHONPATH` に通す |
| `fullseye` / `fullseye-studio` コマンドが無い | インストールした Python で `python -m fullseye ...` / `python -m studio` を使う。作業フォルダにソースファイルは要らない |
| Studio が起動しない | 標準依存の破損。`pip install --force-reinstall fullseye` |
| `apply` / `pipeline` で `cannot read ...` | 文面で「存在しない」「権限」「対応形式でない」を区別する。パス/カレントディレクトリ、読み取り権限、PNG/JPEG/BMP/TIFF 等の形式を確認し、最後に `python -m fullseye doctor` |
| 追加バックエンドのオペレータが「unknown」 | そのバックエンドが未導入。`python -m fullseye has <op>` が足りない extra を言うので、`.[opencv]` `.[wavelets]` `.[extra]` などを足す(scikit-image は標準依存で、`.[skimage]` は空の互換別名) |

より詳しいトラブルシュートは [INSTALL.md](INSTALL.md) を参照してください。

## 次に読む

- **[INSTALL.md](INSTALL.md)** — 環境構築の完全ガイド（extras の使い分け、Windows/Linux インストーラ、最小構成・組み込み）
- **[STUDIO_GUIDE.md](STUDIO_GUIDE.md)** — Fullseye Studio 完全ガイド
- **[ENGINE.md](ENGINE.md)** — FullseyeEngine（設計 → 実行）ガイド
- **[C_API.md](C_API.md)** — C / C++ から呼ぶ（対応コンパイラ、Windows の手順、最小の例）
- **[README.md](README.md)** — ドキュメント索引
