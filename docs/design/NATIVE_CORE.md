# Fullseye ネイティブ計算核の設計

作成日: 2026-12-08

## 状態

この文書は SPD6e の実装結果を反映している。`cargo 1.97.1`、`rustc 1.97.1`、
専用 venv の `maturin 1.16.0` で Windows CPython 3.11 wheel を作り、同じ venv
だけに `--no-deps` で導入した。SIFT/ORB、照合、Python の optional 経路、FM1
条件の一致門、256²/1024² の速度測定まで実施済みである。wheel の実測サイズは
391,806 bytes。公開や共用 venv の変更はしていない。

12/05 の Rust の土台は `nk/rust` の `f3a2af327f` にある
`rust/fullseye_native` とする。既存の `rust/fullseye_core` の C ABI や
`native/fullseye_c_api.cpp` は別の利用者向けの境界なので、SIFT/ORB の Python
拡張が private ABI に依存しないようにする。

## 方式の決定

| 観点 | Rust | C | numba | 決定 |
|---|---|---|---|---|
| 速度の経路 | rayon と SIMD を一つの拡張にまとめやすい | OpenMP/SIMD の ABI と toolchain 差を管理する必要がある | JIT 起動と cache の状態が実行時に残る | Rust |
| 配布 | PyO3 の拡張として wheel に固定できる | Python wrapper と C ABI の二重境界になる | Python/LLVM/Numba の依存を配布する | Rust |
| 保守 | 型付き Rust、`cargo fmt`/`clippy`/`test` を CI に置ける | sanitizer と compiler 差の検査を別に維持する | JIT の対応版と cold start を維持する | Rust |
| 既存との接続 | `rust/fullseye_native` を土台にできる | `fullseye_core` の C ABI は既存利用者向け | 既存 C ABI との直接の接続がない | Rust |

既定案は Rust の PyO3 拡張である。並列化は rayon、ベクトル演算は安定版の
SIMD 実装を使う。入力を Rust の row-major buffer にコピーしてから計算するため、
Python 側の strided/read-only array を受けても入力を書き換えない。結果は新しい
NumPy array として返す。

## Python との契約

`featmatch.py` の既存の契約を正本にする。SIFT と ORB は同じ引数名・既定値・
`(x, y)` 座標・sort 順・表の field を返す。SIFT は float descriptor、ORB は
256 bit を詰めた uint8 descriptor とする。照合は SIFT が L2 の最近傍二つと比の
検査、ORB が Hamming 距離と同じ比の検査である。mutual と max distance の意味も
Python 版と合わせる。

ネイティブ拡張の読み込みは lazy にする。拡張が無い、読み込みに失敗する、または
版が本体と一致しない場合は、既存の numpy/scipy Python 経路を使う。ただし黙って
隠さず、`native_route_status()` と `native_routes()` に理由を残す。`auto` の速度判定の
正本は `rust/fullseye_native/auto_gate.json` であり、`native_gate.bucket_for_shape` が
画素数と縦横比から区分を一つに決める。台帳が無い、読めない、区分または operator の
行が無い場合は、全 operator を Python に戻す。SIFT/ORB と照合も同じ台帳を使い、
一致門が通った行だけを `< 0.9` の中央値比で native にする。
拡張の package version または contract version が一致しない場合は、どの operator
でも `version_mismatch` を ledger に残して Python に戻す。

| 状態 | `route` | 動作 |
|---|---|---|
| 拡張なし | `python` | 既存実装を実行し、optional backend 不在を記録 |
| 拡張あり・台帳の区分 gate 済み | `native` | Rust の該当 operator を実行 |
| 拡張あり・台帳なし/区分 gate 未認証 | `python` | 理由を記録し、`*_fast` だけで native を実行 |
| 拡張あり・version mismatch | `python` | `version_mismatch` を記録し、明示 native は例外 |
| 拡張あり・照合 gate 済み | `native` | Rust の L2/Hamming を実行 |
| 明示的な native 要求の失敗 | `error` | fail-closed で例外を返す |

native を既定経路に入れる条件は、空の結果だけでない入力について、点数、座標、
記述子、照合組を Python 厳密版と比較すること。float32 の足す順だけが差になる
場合は最大差を ledger と文書に記録し、その差を超えたら既定経路に入れない。

## Rust 側の実装範囲

`rust/fullseye_native` に次を実装した。

1. SIFT: float32 の分離型 Gaussian scale space、DoG、三層三近傍の極値、三次元
   Taylor の部分画素補間、contrast/edge の reject、向き histogram、4×4×8 の
   128 次元 descriptor。
2. ORB: FAST の連続画素判定、Harris score の順位付け、intensity centroid の
   向き、固定 seed の回転 BRIEF。
3. 照合: float descriptor の L2 最近傍二つ、binary descriptor の popcount、
   ratio、mutual、max distance。

点の座標・descriptor は float32 の Rust 実装と float64/SciPy の Python 実装で差が
出た。FM1 の20行 gateでは SIFTの点数合計が2,701対2,615、ORBが8,648対34,002、
descriptor最大差がそれぞれ0.41179962と255だったため、これらは既定に昇格しない。
一方、同一 descriptor を入力した照合は全40行で index 組が一致し、L2距離差の最大
3.9424767e-08、ratio差の最大2.1342371e-06だった。SPD6f の実測で matcher の
追加ケースに一致しない行がある間は、照合の `auto` を Python に固定する。

実装済みの `features_sift_fast` / `features_orb_fast` は明示的な native 操作である。
SIFT/ORB は `auto_gate.json` の該当区分で一致・速度 gate を通った場合に native 経路に入る。
`FULLSEYE_FEATURES_BACKEND=auto|python|native` で経路を選べ、未承認または version
mismatch の SIFT/ORB を `native` に指定した場合は理由付き例外にする。

## 配布案

公開時の基本形は本体と別の `fullseye-native` package を作り、root の
`fullseye[native]` extra から `fullseye-native==1.2.9` を要求する形とする。
開発時は crate の `pyproject.toml` を使って wheel を作り、同じ checkout の
Python で検査する。wheel の import は package version と contract version の両方を
照合する。

wheel の対象は OS と architecture の組み合わせごとに用意する。少なくとも Windows
と Linux、macOS の各 supported architecture を job と成果物名に明示し、CPython の
PyO3 の `abi3-py311` を使い、CPython minor version ごとの別実装を作らない。
Windows、Linux、macOS の supported architecture は manual wheel workflow で build
と clean-venv import を検査する。

本体と native package の version は同じ release 識別子を持たせる。起動時に native
側の contract version を読み、本体との不一致を `version_mismatch` として記録する。
依存解決の失敗は optional install の失敗として見えるようにし、インストール済み
なのに import できない場合は Python fallback と理由を照会できるようにする。

## CI の job

native job は少なくとも次を行う。

- `cargo fmt -- --check`
- `cargo clippy -- -D warnings`
- `cargo test`
- 同じ checkout を `PYTHONPATH` に置いた worked example
- Python 厳密版との signed/absolute 差分試験、空・小画像・非連続入力・不正引数
- 対象 OS × architecture の wheel build と、wheel を新しい venv に入れた import gate
- native が無い venv で Python fallback と route ledger を検査

wheel build の job は、wheel を作れない環境を成功扱いにしない。license/SBOM の
入力は `cargo metadata` から job ごとに生成し、成果物と一緒に保存する。

## 一致と決定性の gate

FM1 の `fm1_bench_fixmutual.py` の生成器を入力源にし、各条件で次を表にする。

| 比較対象 | 必ず記録する値 |
|---|---|
| SIFT/ORB の点 | 点数、座標の最大絶対差、座標の差が非零の件数 |
| descriptor | shape、dtype、最大絶対差、非一致要素数 |
| 照合 | 組の差、距離の最大差、ratio の最大差、件数 |
| float64 厳密版対 float32 核 | 最大差、点の出入り、既定経路に置くか |
| thread 1 対 thread N | 出力 hash と各配列の signed 差 |

両側が空のケースだけで gate を通さない。十分な点がある入力、変換画像、低い
contrast、境界に近い点、descriptor の bit flip を含める。1 thread と既定 thread
で同じ出力にならない native は既定経路に入れない。

## 測定計画

`COMMON_speed.md` の方法に従い、Python 厳密版と native の既定 thread を同じプロセスで
交互に測る。warm-up 後の
複数回の中央値・最小値・四分位幅を残し、画像サイズは共通規則の二つを使う。
測定中は OMP/MKL/NUMBA/OPENBLAS の thread 数を一つに固定し、native の既定 thread
だけを別の測定として明示する。結果が空の経路や点数の違う経路を速度比較の分母に
しない。

SPD6f では `rust/fullseye_native/bench_auto_gate.py` が全11 filter、SIFT、ORB、
照合を 64²・128²・256²・512²・1024²・2048²・64×4096・4096×64 で同一 process、
warm-up 後7回 alternating 測定した。OMP/MKL/NUMBA/OPENBLAS は1に固定し、機械情報と
中央値・四分位を `rust/fullseye_native/auto_gate.json` に保存した。4096² は時間の
許す operator だけとする brief の条件に従い、この run では測定していない。判定は
各区分で native/Python の中央値比 `< 0.9` かつ parity が真の時だけ native である。

## 次に移す核

SPD4 の指定 report はこの checkout に無く、SPD4 の順位は未確定である。SPD5 の
実測では次の順を候補とする: `estimate_normals`(頻度66、100k点805.701 ms)、
`esdf`(32、128³ 516.974 ms)、`vol_distance_transform`(31、128³ 301.363 ms)、
`vol_richardson_lucy`(19、128³ 387.615 ms)、`euclidean_cluster`(19、100k点
367.425 ms)。これは native 化後の倍率ではなく、観測時間と頻度からの調査順である。
12/05 の six-kernel は既に Rust の配布・CI 型として利用する。
