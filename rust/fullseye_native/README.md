# fullseye_native

Optional Rust kernels for the NKR/SPD6 bake-off. This crate is deliberately
separate from `rust/fullseye_core`: `fullseye_core` remains the L1 ABI
comparison implementation, while this crate is a typed PyO3/numpy extension.

## Build / ビルド

```powershell
python -m pip install maturin
python -m maturin build --release --manifest-path rust/fullseye_native/Cargo.toml --out dist
```

The stable `wide` crate supplies the f32x8 Gaussian lanes. Rayon splits
independent rows and columns. The Python boundary copies logical values from
any 2-D NumPy view, so a read-only or strided input is accepted without
mutating it; every result is newly allocated.

## API / API

The typed entry points are:

- `gaussian_u8` / `gaussian_f32`
- `median_u8` / `median_f32`
- `bilateral_u8` / `bilateral_f32`
- `erode_u8`, `dilate_u8`, `erode_f32`, `dilate_f32`
- `warp_affine_u8` / `warp_affine_f32` (strict cubic)
- `warp_affine_u8_fast` / `warp_affine_f32_fast` (bilinear)
- `sobel_mag_u8` / `sobel_mag_f32`
- `features_sift_raw` / `features_orb_raw` (SIFT/ORB extraction)
- `match_l2` / `match_hamming` (ratio, mutual-nearest, and max-distance gates)

Gaussian, median, morphology and affine sampling use Fullseye's reflected
edge convention. uint8 Gaussian uses fixed-point separable taps, 3x3 median
uses a compare network, larger uint8 medians use Huang's moving histogram,
and rectangular morphology uses van Herk/Gil-Werman lines. Bilateral uses
the exact operator's replicated edge, explicit `d`, `sigma_color`, and
`sigma_space`, with spatial/range lookup tables. Affine matrices are inverse
maps in `(x, y)` mathematical layout: the unsuffixed entry is strict cubic
and the `_fast` entry is bilinear. Sobel returns Fullseye's per-image
normalized magnitude after signed int16 uint8 gradients.

The SIFT/ORB raw entry points return NumPy arrays for the `featmatch` adapter.
The detector and descriptor stages use float64 arithmetic to match the Python
contract; SIFT descriptors are narrowed to the public float32 table and ORB
descriptors are 256-bit arrays. `features_sift_fast` and `features_orb_fast`
are explicit native entry points. Independent VSPD1 measurement found
native/Python median ratios of 0.258/0.136 for SIFT and 0.834/0.274 for ORB at
256²/1024², with floating fields inside an absolute `1e-9` budget but not bit
exact. They therefore remain explicit and are never selected by strict
`auto`. The matching entry points also remain explicit; `features_match`
stays on Python because the native candidate was non-exact and slower at both
decisive sizes (1.937/2.505).

SIFT/ORB の native 経路は `features_sift_fast` / `features_orb_fast` または
backend の明示指定で選びます。VSPD1 の native/Python 中央値比は 256²/1024² で
SIFT が 0.258/0.136、ORB が 0.834/0.274 でしたが、浮動小数 field は絶対誤差
`1e-9` 内の一致であり bit 一致ではありません。そのため strict `auto` には入りません。
`features_match` も bit 不一致で、両サイズとも遅かったため（1.937/2.505）、
既定は Python のままです。

The ground-truth example and pytest tests live beside the crate. Every benchmark
requires an explicit output path so results stay outside the checkout when desired:

```powershell
$env:PYTHONPATH = (Get-Location).Path
py -3.11 rust/fullseye_native/bench_bakeoff.py --repeat 3 --output .\native-bakeoff.csv
```

The output path is caller-controlled and is not embedded in the public source.
The CI workflow also emits a dependency license report generated from
`cargo metadata`.
