<!-- i18n-source-sha: 92ddc2ebcc91 -->
# Speed-condition guide

[日本語](SPEED_GUIDE.md) · **English**

This page explains the measured ledger in `fullseye/data/SPEED_RULES.json`. The numbers come from the 2026-12-08 evidence set; each row keeps its `source_report` and `source_commit`. Unmeasured conditions remain unmeasured.

## Choose by condition

Native auto-selection is allowed only when parity passes and the native/Python median ratio is below `0.9`. A ratio below `0.9` alone is not enough. A ledger `python_buckets` entry means Python remains selected even when native parity is valid.

| Route | Automatic or explicit | Measured usable conditions | Ledger parity / ratio |
|---|---|---|---|
| `median` | automatic | 128x128, 256x256, 512x512, 1024x1024, 2048x2048, 64x4096, 4096x64. Python at 64x64 | exact, median 0.099x, worst 1.297x |
| `bilateral` | automatic | 256x256 and larger plus 64x4096 / 4096x64. Python at 64x64 and 128x128 | exact, median 0.079x, worst 2.563x |
| `features_sift` | automatic | all eight buckets; synthetic 2-D scene, float64 detector gate | signed tolerance, median 0.254x, worst 0.695x |
| `features_orb` | automatic | 128x128 and larger plus elongated shapes. Python at 64x64 | signed tolerance, median 0.508x, worst 3.883x |
| `bothat` / `gray_tophat` | automatic | only 1024x1024 / 2048x2048; Python elsewhere | exact, medians 1.652x / 1.675x. Use the per-bucket decision |
| RLE `area_center` / `smallest_rectangle1` / `r2_runlength_features` | explicit candidate | bool 2-D, 256x256 / 1024x1024, fill 1% / 20% / 70%. Not a public default route | exact; candidate medians 0.220x / 0.258x / 0.073x |

This does not mean “1024² is always fast.” Use `ratios.by_bucket` and `usable_when` only when shape, dtype, and input construction match the measured conditions. Fill, channel count, other thread settings, and a 4096x4096 square were not measured by this gate.

## Installing native

`fullseye[native]` is optional. Without it, Python is used and the ledger ratios must not be applied. After installation, the default still follows only the buckets marked `native` by the gate. `features_match` remains Python because signed output parity fails, even where a speed ratio such as 0.623x looks attractive.

## Explicit and rejected routes

The ledger contains 32 rows: 10 `default_auto`, 14 `explicit`, and 8 `not_adopted`.

Explicit rows include `gaussian -> otsu` (0.903x / 0.889x at 256² / 1024²), `otsu -> fill_up` (0.847x / 0.803x), and `otsu -> count_obj` (0.766x / 0.718x). They were exact but were not made public default routes. For RLE `union2`, `intersection`, and `difference`, the candidate-gate ratios look fast, but the SPD9 fair check included the complete dense-to-RLE path and measured them 3.8–6.8x slower; they are not defaults.

Rejected rows include `scale_clip -> gamma -> invert` (0.938x at 1024²), `gaussian -> sobel_amp` (not exact, with 65,192 / 1,045,499 differing elements), OpenCV `median` / `bilateral` (0 exact cases out of 76 in SPD4), and coarse-to-fine `ncc_locate` / `shape_locate` (12.33% / 16.67% silent-wrong rates). One attractive number never overrides parity and validation.

## Ratio traps

- Include entry overhead in the baseline. Removing the call boundary from only one side is not an operational ratio.
- Do not omit return time. The same rule applies to GPU single-call versus resident comparisons.
- Composite routes include encoding/decoding and dense conversion. The SPD9 fair check shows why an internal RLE kernel ratio is not an adoption decision.
- Import speed is not kernel speed. SPD8 reduced lazy optional-backend process startup from 1,498,212 µs to 774,299 µs, a 0.517x ratio.

RAG and MCP `fullseye_find_ops` / `fullseye_op_cards` return these `speed_conditions` beside the operator explanation. Operators without speed evidence do not claim a measured speed condition.
