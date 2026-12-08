# Fullseye native core / ネイティブコア

Status: 1.3.0 release design, measured 2026-12-08 (JST).

## Purpose / 目的

`fullseye-native` is an optional Rust extension for the feature-matching
operators and the filter paths that have passed the route ledger. The normal
Python package remains complete without it. Importing `fullseye` does not
require the extension; `featmatch` and the filter adapters load it lazily and
fall back to the documented Python implementation when it is absent or
incompatible.

`fullseye-native` は特徴点処理と、ルート台帳で合格したフィルタ処理のための
任意の Rust 拡張です。拡張なしでも通常の Python パッケージは利用できます。
拡張がない場合や互換性がない場合は、公開されている Python 実装へ戻ります。

## Public contract / 公開契約

- SIFT and ORB use the Rust detector and descriptor stages through the
  explicit `*_fast` functions and, when the route ledger permits, through the
  automatic route.
- Feature matching uses Hamming for binary descriptors and L2 for floating
  descriptors. Float64 input stays float64 in the native path.
- Integer images are normalized by their dtype maximum, including uint8
  `[0, 255] -> [0, 1]`, before either implementation sees the image.
- Invalid sigma, radius, ORB pattern, descriptor dtype, non-finite value, or
  shape raises a documented exception. A native result is checked before it
  is returned to Python.
- The Python adapter checks both the native package version (`1.3.x`) and the
  native contract identifier (`1`). A mismatch disables the optional route.

公開関数は Python 実装と同じ入力契約を持ち、整数画像の正規化、符号付き座標、
記述子の型、異常入力の fail-closed 動作を共有します。ネイティブ実装の結果は
Python 側でも形状と有限性を検査します。

## Routing policy / ルート選択

The policy is stored in `rust/fullseye_native/auto_gate.json` and is measured
per image-size bucket. A route is enabled only when parity and the measured
ratio satisfy the ledger gate. The current checked-in run used seven
alternating samples with the native and Python implementations and one thread
per numerical backend.

| Operator | 256 x 256 | 1024 x 1024 |
|---|---:|---:|
| median | native, 0.148 | native, 0.058 |
| gdilate | Python, 3.127 | Python, 0.912 |
| gerode | Python, 2.682 | Python, 1.025 |
| gopen | Python, 2.660 | Python, 0.932 |
| gclose | Python, 1.907 | Python, 1.021 |
| bothat | Python, 2.027 | native, 0.784 |
| gray_tophat | Python, 1.926 | native, 0.871 |
| bilateral | native, 0.814 | native, 0.047 |
| mean_box | Python, 6.181 | Python, 1.296 |
| gauss_filter | Python, 4.673 | Python, 1.070 |
| unsharp | Python, 5.364 | Python, 0.907 |
| features_sift | native, 0.430 | native, 0.178 |
| features_orb | native, 0.853 | native, 0.239 |
| features_match | Python, parity false | Python, parity false |

The ratio is native median time divided by Python median time; values below
one favour native execution. The matcher remains on Python because its
current parity gate is false. Explicit fast functions remain available for
the native contract and fail closed instead of silently changing semantics.

## Distribution / 配布

The native package is version `1.3.0`, built as an abi3 wheel for Python 3.11
and newer compatible CPython versions. The manual workflow covers Windows
x86_64, Linux x86_64 and aarch64 when the hosted runner is available, and
macOS x86_64 and arm64. It also produces an sdist. Publishing is a separate
manual job using Trusted Publishing OIDC and the `pypi-native` environment;
the ordinary CI and release workflows are unchanged.

Each native wheel and sdist includes `THIRD_PARTY_NOTICES.md` and the
CycloneDX `SBOM.cdx.json`, generated from Cargo metadata. The package license
is Apache-2.0 and the dependency notices identify the Rust crates used by the
extension.

Install the optional route with:

```bash
pip install "fullseye[native]"
```

Without this extra, SIFT, ORB, and filters use their Python/scipy/NumPy
implementations and preserve the same public contract.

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
