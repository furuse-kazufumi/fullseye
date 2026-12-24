# Fullseye native core / ネイティブコア

Fullseye 1.3.0, 1.3.1 and 1.3.2 ship without the Rust/C core. The core is unpublished and is
planned as the standard `fullseye-core` dependency in a later release (moved from 1.3.1 and then 1.3.2).

Fullseye 1.3.0 から 1.3.2 では Rust/C コアを配布しません。コアは未公開で、後の版で
`fullseye-core` として標準の依存にする予定です(1.3.1、1.3.2 の予定から移しました)。

## Purpose / 目的

The extension implements feature matching and selected filter paths. In a
source checkout the adapters load the extension only when a native route is
selected. The Python implementation handles calls when the core is absent or
incompatible.

拡張は特徴点処理と一部のフィルタ処理を実装します。ソースの作業木で native 経路が
選ばれたときに拡張を読み込みます。拡張がない場合や互換性がない場合は Python 実装を使います。

## Public contract / 公開契約

- SIFT and ORB use the Rust detector and descriptor stages only through the
  explicit `*_fast` functions or an explicit native backend request. Their
  tolerated floating-point differences exclude them from the automatic route.
- Feature matching uses Hamming for binary descriptors and L2 for floating
  descriptors. Float64 input stays float64 in the native path.
- Both feature detector paths preserve integer sample values when converting
  the input to float64.
- Invalid sigma, radius, ORB pattern, descriptor dtype, non-finite value, or
  shape raises a documented exception. A native result is checked before it
  is returned to Python.
- The Python adapter requires an exact version match with `fullseye` and
  checks the native contract identifier (`1`). A mismatch disables the optional route.

両方の特徴点検出経路で、整数画像の値を保ったまま float64 に変換します。
native の照合では、記述子の dtype と画像の形状に追加の条件があります。

## Routing policy / ルート選択
The policy is stored in `rust/fullseye_native/auto_gate.json` and is measured
at the same core boundary on both sides: direct Python/NumPy/SciPy versus the
direct Rust candidate, including conversion to the public output type. A route
is eligible for automatic use only when it is bit-for-bit equal and the median
candidate/reference ratio is below `0.9` at both 256² and 1024². Each bucket
is then used only when its own row is also exact and below `0.9`. The checked-in
run uses nine samples in rotating order in one process. Ratios are always
candidate/reference (lower is faster).

両側を同じ核の境界で測る。すなわち、Python/NumPy/SciPy の核と Rust の核を
直接呼び、公開出力型への変換までを両側に含める。自動経路に採用する条件は、
bit 単位で一致し、かつ 256²・1024² の両方で候補/基準の中央値比が `0.9` 未満
であること。そのうえで、実際の bucket の行も厳密一致かつ `0.9` 未満のときだけ
使う。同一 process 内で順序を回転しながら 9 回測る。
比は常に候補/基準で、小さいほど速い。

VSPD1 independently measured the decisive rows below. Only `median` passes the
automatic gate. `lazy-import-fullseye` is the other `default_auto` SPEED_RULES
row because lazy import is already the committed default, not a native kernel.

VSPD1 が独立に測り直した判定用の行を次に示す。native 核で自動 gate を通るのは
`median` だけ。SPEED_RULES のもう 1 つの `default_auto` である
`lazy-import-fullseye` は、既に既定の import 経路だからであり、native 核ではない。

### VSPD1 timings with Rayon defaults / Rayon 既定設定での VSPD1 測定値

For all rows below, OMP, MKL, Numba and OpenBLAS were each set to one thread.
`RAYON_NUM_THREADS` was unset, so Rayon used its default pool on a host with
24 logical CPUs. See the [VSPD1 measurement record](../perf/VERIFY_VSPD1.json).

以下の全行で OMP・MKL・Numba・OpenBLAS はそれぞれ 1 スレッドに設定した。
`RAYON_NUM_THREADS` は未設定で、論理 CPU が 24 個の測定機で Rayon の既定の
スレッドプールを使った。[VSPD1 の測定記録](../perf/VERIFY_VSPD1.json)を参照。

| Operator | Equality / 一致 | 256² | 1024² | Route / 経路 |
|---|---|---:|---:|---|
| median | bit exact | 0.075 | 0.049 | default auto |
| gdilate | bit exact | 0.597 | 1.122 | explicit |
| gerode | bit exact | 0.719 | 1.174 | explicit |
| gopen | bit exact | 1.033 | 1.164 | explicit |
| gclose | bit exact | 0.685 | 1.090 | explicit |
| bothat | bit exact | 1.092 | 1.103 | explicit |
| tophat | bit exact | 1.152 | 1.063 | explicit |
| bilateral | non-exact, within budget | 0.134 | 0.026 | explicit |
| mean_box | non-exact, within budget | 2.016 | 2.234 | explicit |
| gauss_filter | non-exact, within budget | 2.381 | 1.407 | explicit |
| unsharp | non-exact, within budget | 2.339 | 0.812 | explicit |
| features_sift | non-exact, within budget | 0.258 | 0.136 | explicit |
| features_orb | non-exact, within budget | 0.834 | 0.274 | explicit |
| features_match | non-exact | 1.937 | 2.505 | not adopted |

The explicit tolerance budget is absolute `1e-9` for floating feature fields
and exact equality for integer and descriptor fields. In VSPD1, SIFT and ORB
stayed inside that budget. For filter outputs the same explicit `1e-9` ceiling
applies; the observed maximum differences were `4.33e-15` (`mean_box`),
`4.44e-16` (`gauss_filter`), `1.22e-15` (`bilateral`), and `4.44e-16`
(`unsharp`). These paths remain available through the existing explicit
backend setting or `features_sift_fast` / `features_orb_fast`; none of those
tolerated results can silently enter `auto`. `features_match` is not adopted
because it is non-exact and slower at both decisive sizes.

明示経路の誤差予算は、feature の浮動小数 field が絶対誤差 `1e-9`、整数 field と
descriptor は厳密一致。VSPD1 では SIFT/ORB がこの範囲に収まった。filter 出力も
明示経路に限って絶対誤差 `1e-9` とし、実測最大差は `mean_box` が `4.33e-15`、
`gauss_filter` が `4.44e-16`、`bilateral` が `1.22e-15`、`unsharp` が
`4.44e-16` だった。既存の backend 明示指定または `features_sift_fast` /
`features_orb_fast` で選べるが、許容差内という理由で `auto` には入れない。
`features_match` は bit 不一致かつ両サイズで遅いため不採用。

## Planned distribution / 配布の予定

The Rust build configuration and wheel workflow still use the distribution
name `fullseye-native`. The rename to `fullseye-core` is planned for the release that ships the core.

The plan is for installing that Fullseye release to install the Rust/C core as a
standard dependency. The release design uses an abi3 wheel for Python 3.11
and newer compatible CPython versions. The manual workflow covers Windows
x86_64, Linux x86_64 and aarch64 when the hosted runner is available, and
macOS x86_64 and arm64. It also produces an sdist. Publishing is a separate
manual job using Trusted Publishing OIDC and the `pypi-native` environment;
the ordinary CI and release workflows are unchanged.

Each native wheel and sdist includes `THIRD_PARTY_NOTICES.md` and the
CycloneDX `SBOM.cdx.json`, generated from Cargo metadata. The package license
is Apache-2.0 and the dependency notices identify the Rust crates used by the
extension.

The `native` extra in 1.3.0 through 1.3.2 has an empty dependency list. The wheel uses the
Python, SciPy and NumPy implementations for feature extraction, matching and filters.

コアを配布する版では、Fullseye のインストール時に標準の依存としてコアを入れる予定です。
1.3.0 から 1.3.2 の `native` extra の依存リストは空です。

## Verification / 検証

The release checks are:

1. `tools/regen_all.py` followed by `tools/regen_all.py --check`.
2. Native feature, filter, route-ledger, and version-contract tests with the
   wheel installed, plus the same changed tests without the wheel.
3. `ruff check .` and `cargo fmt --check`.
4. Wheel inspection confirming the license notices and SBOM are packaged.

The measured values in this document are copied from the checked-in route
ledger, not from an unrecorded benchmark. Re-run the ledger before changing a
route or updating a number.
