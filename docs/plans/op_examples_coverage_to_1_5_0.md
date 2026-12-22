# 全 op の例の頁 — 1.5.0 までの割り付け計画

2026-12-22 時点の数(土台 commit 638cd40b3)。数は `tools/op_examples_inventory.py` で取り直せる。

## 決定と門

- 作者の決定: 「段階的にでも良いから 1.5.0 までには全 op にサンプルコードをつける」。
- 1.5.0 は、例の頁(`fullseye/op_examples/<op>.md`)の無い op が 0 になるまで出さない。
- 光学が最優先。
- 頁の形は今の 10 頁と同じ: 見出し 1 つに例 1 本、日本語と英語の見出し、各例は新しいプロセスで走り、出力への `assert` で終わる(`tests/test_op_examples_2026_12_22.py` が守る)。

## 今の数

- op の数(`fullseye/data/OP_CARDS.json` の行): **3859**(`apply` 969、`op_run` 2890)。名前は 3853 種(6 つの名前が 2 行ずつ。例: `lowpass` は画像と 1 次元信号)。
- 例の頁: **10 頁**(光学の図面と処方。例 28 本)。頁の無い op: **3849**。
- 別に受け取り待ち・作成中の頁: 分光・レーザーの 26 頁(受け取り待ち)、光線追跡・結像と照明・偏光・カメラの族(作成中)。この表には入っていない。

### 族の分け方(根拠)

- 族 = 生成済みの op ノート `docs/ops/<dim>/<category>/<op>.md` の `dim`、小分け = `category`。`tools/opdocs.py` が各 op の登録先から作り、利用者がすでに見ている分け方そのもの。
- モジュール名で分けない理由: OP_INDEX の 2906 op が `module` を持たない(台帳 op)。名前の接頭辞は族を表さない物が多い(`drive` の op は球技・触覚・車の運転などを含む)。
- 同じ名前のノートが 2 枚ある 6 op は、カードの `in_sort` とノートの `in:` が合うほうの族に入れる。
- 全 3859 行に族が付く(族の無い行は 0。試験で守る)。

### 材料の数え方

- **PoC**: `examples/`・`examples_3d/` の台本が op を呼んでいる(`tools/op_example_index.py` の検出を流用。コメントと docstring を落としてから `name(`・`.name(`・`"name"` を探す)。
- **試験**: `tests/test_*.py` の関数が同じ検出で op を呼んでいる。
- **doc**: op ノートの「使い方」(実装の docstring)に `>>>` がある。
- 段(機械で下書きを作れる見込み):
  - **A**: 呼んでいる試験関数のうち、`assert` か `pytest.raises` を持ち、引数が無いか `tmp_path` だけで、飾り(parametrize など)が無く、呼ぶ op が 8 個以下の物が 1 本以上ある。
  - **B**: A は無いが、ほかの材料(PoC・ほかの試験・`>>>`)がある。
  - **C**: 材料が無い。
- 検出は文字列の照合なので数え過ぎる側に倒れる。短い名前は別の物の呼び出しを拾う事がある。**材料の数は上限寄り**。

### 族ごとの表

「機械で下書き(見込み)」= 段 A の数 × 試行で走った割合。`*` の族は試行の標本が無いので、標本全体の割合(66/85)を当てた推測。

| 族 | op | 頁あり | 材料あり | A | B | C | 機械で下書き(見込み) |
|---|---:|---:|---:|---:|---:|---:|---:|
| optics | 506 | 10 | 506 | 477 | 29 | 0 | 429 |
| interferometry | 9 | 0 | 9 | 9 | 0 | 0 | 7* |
| lightfield | 17 | 0 | 17 | 17 | 0 | 0 | 13* |
| photon | 17 | 0 | 17 | 17 | 0 | 0 | 13* |
| specular | 20 | 0 | 20 | 20 | 0 | 0 | 16* |
| colortransport | 11 | 0 | 11 | 11 | 0 | 0 | 9* |
| geocam | 9 | 0 | 9 | 9 | 0 | 0 | 7* |
| calib | 29 | 0 | 27 | 24 | 3 | 2 | 19* |
| tomography | 44 | 0 | 44 | 42 | 2 | 0 | 33* |
| 2d | 964 | 0 | 841 | 356 | 485 | 123 | 214 |
| drive | 750 | 0 | 750 | 622 | 128 | 0 | 539 |
| 3d | 380 | 0 | 380 | 354 | 26 | 0 | 260 |
| math | 115 | 0 | 115 | 111 | 4 | 0 | 86* |
| reprconv | 63 | 0 | 63 | 56 | 7 | 0 | 43* |
| segmentation | 59 | 0 | 59 | 56 | 3 | 0 | 43* |
| annotate | 51 | 0 | 51 | 49 | 2 | 0 | 38* |
| oned | 49 | 0 | 49 | 49 | 0 | 0 | 38* |
| mv | 47 | 0 | 47 | 47 | 0 | 0 | 36* |
| gfx2d | 44 | 0 | 44 | 44 | 0 | 0 | 34* |
| generative | 42 | 0 | 42 | 32 | 10 | 0 | 25* |
| imgmetrics | 42 | 0 | 42 | 39 | 3 | 0 | 30* |
| spc | 41 | 0 | 41 | 41 | 0 | 0 | 32* |
| symbol | 33 | 0 | 33 | 28 | 5 | 0 | 22* |
| piv | 29 | 0 | 29 | 27 | 2 | 0 | 21* |
| conngraph | 28 | 0 | 28 | 28 | 0 | 0 | 22* |
| fileio | 28 | 0 | 28 | 28 | 0 | 0 | 22* |
| acoustics | 27 | 0 | 27 | 27 | 0 | 0 | 21* |
| dem | 25 | 0 | 25 | 21 | 4 | 0 | 16* |
| printpath | 23 | 0 | 23 | 23 | 0 | 0 | 18* |
| flyvision | 22 | 0 | 22 | 22 | 0 | 0 | 17* |
| graph | 20 | 0 | 20 | 20 | 0 | 0 | 16* |
| quat | 19 | 0 | 19 | 19 | 0 | 0 | 15* |
| multivar | 18 | 0 | 18 | 18 | 0 | 0 | 14* |
| measure1d | 17 | 0 | 17 | 16 | 1 | 0 | 12* |
| shape2d | 17 | 0 | 17 | 16 | 1 | 0 | 12* |
| imgforensics | 16 | 0 | 16 | 13 | 3 | 0 | 10* |
| shapestat | 16 | 0 | 16 | 16 | 0 | 0 | 12* |
| videostream | 16 | 0 | 16 | 15 | 1 | 0 | 12* |
| astrostack | 14 | 0 | 14 | 14 | 0 | 0 | 11* |
| emproof | 14 | 0 | 14 | 13 | 1 | 0 | 10* |
| live4d | 14 | 0 | 14 | 14 | 0 | 0 | 11* |
| matchreg | 12 | 0 | 12 | 10 | 2 | 0 | 8* |
| profile | 12 | 0 | 12 | 12 | 0 | 0 | 9* |
| blob | 11 | 0 | 11 | 11 | 0 | 0 | 9* |
| volcolor | 11 | 0 | 11 | 11 | 0 | 0 | 9* |
| llmcore | 10 | 0 | 10 | 9 | 1 | 0 | 7* |
| simcal | 10 | 0 | 10 | 10 | 0 | 0 | 8* |
| vx | 10 | 0 | 10 | 10 | 0 | 0 | 8* |
| motionmag | 9 | 0 | 9 | 9 | 0 | 0 | 7* |
| roughness | 9 | 0 | 9 | 9 | 0 | 0 | 7* |
| acceptance | 8 | 0 | 8 | 8 | 0 | 0 | 6* |
| aoi | 8 | 0 | 8 | 8 | 0 | 0 | 6* |
| rangedoppler | 8 | 0 | 8 | 8 | 0 | 0 | 6* |
| codematch | 6 | 0 | 5 | 4 | 1 | 1 | 3* |
| converge | 6 | 0 | 6 | 6 | 0 | 0 | 5* |
| videocube | 6 | 0 | 6 | 6 | 0 | 0 | 5* |
| residue | 5 | 0 | 5 | 5 | 0 | 0 | 4* |
| cadmap | 4 | 0 | 4 | 4 | 0 | 0 | 3* |
| fit | 4 | 0 | 4 | 4 | 0 | 0 | 3* |
| text | 3 | 0 | 3 | 3 | 0 | 0 | 2* |
| pharma | 2 | 0 | 2 | 2 | 0 | 0 | 2* |
| **計** | 3859 | 10 | 3733 | 3009 | 724 | 126 | 2375 |

- 段 C の 126 op のうち 123 は 2-D の `typed` 小分け(`tb_*` の型の橋 163 op の一部)。残り 3 は `calib` 2・`codematch` 1。
- 2-D の 964 op のうち 341 op は OP_INDEX の `requires` に `cv2` を持つ(OpenCV は基本のインストールに入らない)。ほかに `torch` が要る op が 14。今の頁の約束(基本のインストールで走る、`# requires:` を書かない)のままでは、これらの頁は書けない(下の「決めてほしい事」)。

## 機械で下書きを作る流れ(設計)

全部を手で書くのは現実的でない(下の手間の実測で約 1,100 時間)。材料から頁の下書きを機械で作り、**真値の `assert` と見出しの言葉だけ**を人か LLM が足す。

1. **選ぶ**: op ごとに段 A の試験関数を集め、次の順で 1 本選ぶ。(a) 実装のモジュール名と同じ名前の試験ファイル、(b) 呼ぶ op の数が少ない、(c) 行数が短い、(d) `pytest.raises` だけの物(誤りの経路)は後回し。試行では「ファイル名順で最初の物」を選んだため、op と関係の薄い試験(例: エラーの文言を見る試験)を拾った例があった。
2. **切り出す**: 試験関数の本体と、ファイル先頭の `import`、関数が参照する同じファイルの補助関数・定数(依存の閉包)を集めて 1 本の台本にする。`tmp_path` は `tempfile.mkdtemp()` に置き換える。
3. **走らせる**: 新しいプロセスと新しいフォルダで、基本のインストールだけで走らせる。落ちた物は段 B に回す。
4. **整形する**: `test_` の名前・`pytest` の import・conftest の固定値を外し、頁の形(見出し・やりたい事の 1 行・例)に入れる。`assert` は残す。
5. **人か LLM が足す**: 真値の `assert`(試験の `assert` が「例外が出ない」だけの物は、出力の値を確かめる `assert` に替える)、日本語と英語の見出し、やりたい事の 1 行。
6. **門に通す**: `tests/test_op_examples_2026_12_22.py`(全例が走る・見出しが重ならない・索引とリンク)。
7. **段 B**: PoC の呼び出し箇所の前後を切り出す(入力を作る行を遡って集める)か、`>>>` を使う。走る割合は測っていない(推測で段 A より低い)。
8. **段 C**: カードの `call` の雛形と、`tools/chain_fuzz.py` の `make_generators()` が型(sort)ごとに作る合成入力から、呼んで型を確かめるだけの例を作り、値の `assert` は人か LLM が足す。

この流れの台本(下書きを作る道具)はまだ作っていない。作るのは 1.3.2 の作業の初め。

### 試行の実測(段 A の切り出し)

段 A の op から族ごとに無作為に選び(乱数の種 20261222)、最初に見つかった試験関数を依存の閉包つきで切り出して、単独で走らせた。scipy・matplotlib・OpenCV・torch の無い環境で測った。

| 族 | 標本 | 走った | 落ちた(依存の不足) | 落ちた(切り出し方) | 関数が見つからない |
|---|---:|---:|---:|---:|---:|
| optics | 30 | 27 | 2 | 0 | 1 |
| 2d | 25 | 15 | 4 | 6 | 0 |
| drive | 15 | 13 | 2 | 0 | 0 |
| 3d | 15 | 11 | 4 | 0 | 0 |
| 計 | 85 | 66 | 12 | 6 | 1 |

- 走った割合 66/85 = 78%。依存の不足(scipy の一部・scikit-image・OpenCV・torch)を除くと 66/73 = 90%。依存の不足の 12 件のうち 1 件(`thick_lens`)は、op 自体は torch を要らないのに GPU 版の試験を拾った物(手順 1 の選び方の問題でもある)。
- 切り出し方で落ちた 6 件の原因: conftest の固定値(1)、試験ファイルからの相対パスで帳簿や台本を読む(3)、試験が自前の環境で別プロセスを起こす(1)、op と関係の薄い試験を拾った(1)。手順 1 の選び方と、相対パスの置き換えで減らせる見込み。
- 「関数が見つからない」1 件は、試験がクラスの中のメソッドだった物。
- 走った試験関数の長さ: 中央値 11 行、最大 36 行。今の頁の例(中央値 10 行)とほぼ同じ。1 本の実行時間は中央値 0.4 秒。

### 機械で作れる割合の見積もり

- 全体: 段 A 3009 op × 試行の割合 → **約 2,400 op(約 6 割)** の下書きが機械で走る形になる見込み(族ごとの数は上の表)。
- 光学: 506 op 中 477 が段 A、約 430 op(85%)。
- 2-D: 964 op 中 356 が段 A、約 210 op(22%)。段 B が 485、段 C が 123 と多く、手の多い族。OpenCV の無い環境で測ったため、2-D の割合は低めに出ている。
- 「走る下書き」は頁の完成ではない。真値の `assert`・見出し・やりたい事の 1 行は全頁で人か LLM が書く。

## 1 頁あたりの手間(実測)

今の 10 頁(例 28 本)から:

| 工程 | 時刻(commit) | 経過 |
|---|---|---|
| 書く(前の commit から頁の commit まで) | 05:10 → 05:57 | 47 分 |
| 見直し 3 回(8 頁を直した) | 05:57 → 08:02 | 125 分 |
| 計 | | 172 分 |

- 1 頁あたり約 17 分、例 1 本あたり約 6 分(LLM の作業の経過時間。人の手の時間ではない。書き始めを前の commit の時刻と仮定した目安)。
- 例のコードは中央値 10 行(5〜17 行)。28 本を新しいプロセスで走らせて約 10 秒(1 本約 0.35 秒)。
- この速さで全部を書くと 3849 頁 × 17 分 ≈ **1,090 時間**。
- 機械の下書きを使う場合の見積もり(推測): 段 A 5 分・段 B 10 分・段 C 20 分 → 3009×5 + 724×10 + 126×20 分 ≈ **410 時間**。

## 版ごとの目標(案)

単位は OP_CARDS の行。「頁の無い op」は各版で門の天井に入れる数。

| 版 | 足す族 | 足す頁 | 頁あり(累計) | 頁の無い op |
|---|---|---:|---:|---:|
| 今 | 光学の図面・処方 | — | 10 | 3849 |
| 1.3.2 | 光学 506 op のうち 250 頁まで(処方・結像・偏光・分光・照明・図面など。小分けの選び方は 1.3.2 の初めに決める)。受け取り待ち・作成中の頁を含む | 240 | 250 | 3609 |
| 1.4.0 | 光学の残り(256)+ 光学に隣る族 156(interferometry・lightfield・photon・specular・colortransport・geocam・calib・tomography)+ 3d の optics 5 | 417 | 667 | 3192 |
| 1.4.1 | 3d の残り 375 + math 115 | 490 | 1157 | 2702 |
| 1.4.2 | 小さい族 48 個(reprconv から pharma まで、計 988) | 988 | 2145 | 1714 |
| 1.4.3 | drive 750 | 750 | 2895 | 964 |
| 1.4.4 | 2-D の typed 以外 801 | 801 | 3696 | 163 |
| 1.5.0 | 2-D の typed 163(段 C の大半) | 163 | 3859 | 0 |

- 光学に隣る族の選び方は、この計画の判断(作者の決定ではない)。
- 1.4.x の数(5 回)と順番は案。段 A の多い族を先に、手の多い 2-D を後に置いた。
- 2-D の OpenCV が要る 341 op の扱いが決まらないと、1.4.4 は閉じない。

## 門(CI)

- **天井**: `tests/test_op_examples_inventory_2026_12_22.py` の `CEILING`(今は 3849)。頁の無い op がこれを越えると落ちる。頁を足したら下げる。上げる変更は門を緩める事なので、理由を commit に書く。CI の通常の試験(`pytest -q`)で走る。帳簿(OP_CARDS)を読むので、`tools/preflight_op_add.py` も op を足した時にこの試験を選ぶ。
- **名前違いの頁**: op に無い名前の頁があれば `--check` と試験が落ちる。
- **1.5.0 の門**: `python tools/op_examples_inventory.py --check --max 0`。版の確認(release の「タグと pyproject の版が合う」の次)で、版が 1.5.0 以上なら走らせる案。
- **より強い形(案、未実装)**: 天井は「数」なので、頁を 1 枚足した commit で新しい op を頁なしで足しても通る。頁の無い op の名前の一覧を帳簿にして「一覧に無い op は頁が要る」とすれば塞げる。一覧は 3849 行になるので、今は数の天井にとどめた。
- **実行時間**: 全例を新しいプロセスで走らせる今の試験は、1 本約 0.35 秒。4,000 頁・例 8,000 本なら直列で約 45 分。CI の分割(`.test_durations`)に載せるか、例の試験を別の仕事に分ける必要がある。

## 決めてほしい事

1. **OpenCV・torch が要る op の頁**(2-D の 341 op と torch の 14 op): 頁に `# requires: cv2` を許して、その依存のある CI の仕事でだけ走らせるか。numpy だけの経路を例にするか。
2. **同じ名前が 2 行ある 6 op**: 頁は名前で 1 枚。その頁に両方の入力(例: 画像と 1 次元信号)の例を載せる約束でよいか。
3. **版の割り付け**: 上の表の 1.3.2・1.4.x の区切りでよいか。

## English summary

The author's decision: every op gets an example page by 1.5.0, step by step; 1.5.0 does not ship until no op lacks a page; optics first. As of 2026-12-22 (commit 638cd40b3), OP_CARDS lists 3859 ops (969 `apply`, 2890 `op_run`; 3853 names) and 10 have a page, so 3849 lack one. `tools/op_examples_inventory.py` groups ops by the `dim` of their generated note in `docs/ops` (the grouping users already see; 2906 ops carry no module in OP_INDEX) and counts, per family, pages and the material a page can be cut from: calls in `examples/`, calls in test functions, and `>>>` in docstrings. Tier A (a focused, self-contained test function with asserts) covers 3009 ops, tier B 724, tier C (no material) 126. A pilot cut 85 random tier-A test functions out with their helper closure and ran them alone: 66 ran (78%; 90% when missing dependencies are excluded), optics 27/30. That puts about 2,400 ops (about 60%) within reach of a machine-drafted, running page, with a person or an LLM adding the ground-truth asserts and the bilingual headings. The existing 10 pages took about 17 minutes each including three review rounds; writing every page that way would take about 1,090 hours, against an estimated 410 hours with machine drafts. Proposed targets (ops still without a page): 3609 at 1.3.2 (optics core), 3192 at 1.4.0 (all optics and optics-adjacent families), then 3d and math, the small families, drive, 2-D, and the 2-D typed bridges for 0 at 1.5.0. The gate is a ceiling in `tests/test_op_examples_inventory_2026_12_22.py` (3849 today, lowered as pages land) plus `--check --max 0` for 1.5.0. Open questions: pages for the 341 OpenCV ops and 14 torch ops, pages for the 6 names shared by two ops, and the release split.
