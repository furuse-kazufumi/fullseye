# What changes in 2.0.0

Run `fullseye upgrade-check PATH` on your Python files and saved pipelines. It finds the uses below and gives the replacement. It reads the code and does
not run it, so a name built at run time or a result that depends on your data is not found. A replacement called "planned" does not exist yet.

2.0.0 で変わる事の一覧。`fullseye upgrade-check PATH` が、自分のプログラムと保存した手順の中から下の使い方を見つけ、直し方を示します。

| Id | What changes | What to do |
|---|---|---|
| `d1_volume_labels_points` | Split volume/fvolume and labels by dimension. Use volregion for rle_region and points for pointcloud. | Planned explicit volume/fvolume, labels1d/labelimage/labelvolume, volregion or points declarations based on the value. |
| `d1_image_sets` | Use image_set and colorimage_set for same-shape grey and colour sequences. Preserve the supported stack forms. | Planned data_kind='image_set' or data_kind='colorimage_set' with the appropriate stack shape. |
| `d4_locate_empty` | Replace hidden template lookup and locate sentinels with explicit template, score threshold and found/NaN. Define the empty region and XLD measurement results. | Use fullseye.apply(image, name, template=template) for explicit templates now. The planned locate result uses found and an explicit min_score. |
| `strict_empty_fallback` | Raise by default at affected fail-soft boundaries and declare typed errors, coercion and empty and NaN results. | Request fullseye.apply(image, name, on_error='fallback') or fullseye.run_pipeline(image, stages, on_error='fallback') where explicit fallback remains supported. |
| `signed_xld_chain` | Provide signed derivative components, unfiltered crossings, XLD attributes and Domain round trips. | Planned signed fimage chain. Preserve the old magnitude with the verified hypot and normalization path, and supply the legacy LoG explicitly where required. |
| `image_conversion_split` | Make convert_image_type perform actual type conversion and give the existing quantization an explicit entry. | Planned quantize_levels(image, levels=...) with the level count obtained from the legacy a knob. |
| `sort_names` | Retire the old keyword, flag, tool and metadata spellings on the approved boundaries. Migrate legacy saved schemas. | Use data_kind=, in_kind=, out_kind=, --data-kind, --in-kind or --out-kind on the corresponding boundary. Follow the planned schema migration for saved fields. |
| `algo_aliases` | Remove the two deprecated algo aliases after checking generated C aliases. | Use algo.graph_component_count(...) and algo.convex_hull_2d(...). |
| `region_moments_alias` | Remove the old moments alias while preserving its stored genome slot and rewriting saved references. | Use fullseye.apply(region, 'moments_region_2nd') on the named path and apply the saved-name rewrite when available. |
| `whole_image_tiling` | Refuse diagnosed whole-image operations through simple tilers. | Use fullseye.run_tiled(source, stages) for a supported tile plan or fullseye.run_pipeline(image, stages) for whole-image work that fits. |
| `order_antialiasing` | In 2.0.0, order_spectrum and angular_resample prevent folding by default when downsampling in angle. | In 1.4.1, select antialias explicitly when resampling and review cached spectra or thresholds derived from folded components. |
| `unsafe_axes` | Refuse the unsafe axis interpretation in 2-D operators and expand coverage to the remaining affected paths. | Call fullseye.apply(rgb, name, channel_mode='split') where supported, convert explicitly to grey, or use the correct volume operator. |
| `realrun_positions_out` | Return positions and geometry in frame units instead of run coordinates. | Use the returned frame coordinates directly in 2.0 and use X.frame.to_run(position) for a consumer that requires run coordinates. |
| `realrun_positions_in` | Interpret points, centres, rings and offsets in frame units with a containing-pixel convention where specified. Preserve raw runs. | Pass X.frame.to_physical(old_point) to a migrated position argument. Use pitch scaling for offsets and the appropriate axis component for a centre. |
| `realrun_bbox` | Use frame coordinates for outer box edges, extents and public box arguments. Provide the index-space box separately. | Planned realrun.bbox_index(X) for the index box. Convert old run-space box endpoints to frame units for migrated box arguments. |
| `realrun_centroid_empty` | Return a declared NaN centroid for an empty scalar region. Preserve NaN rows for family results. | Check np.isnan(center).all() for the planned NaN coordinate result and migrate existing None checks. |
| `realrun_ellipsoid` | Use the 3-D equivalent ellipsoid radius formula sqrt(5 * eigenvalue) for physical covariance. | Read the 3-D radii from the corrected realrun.moments(X) and refit limits calculated using the old radius formula. |
| `realrun_records_validation` | Retire the approved spellings, adopt named records and refuse input cases identified by the validation plan. | Use named record fields, pass a valid nonnegative index, and replace a NaN bound with the intended explicit selection behavior. |

## Not decided for 2.0.0

Neither a warning nor `upgrade-check` can show these changes yet, for example because only a comparison of results tells. They stay out of 2.0.0 until
they are announced in another way.

次の変更は、まだ前もって知らせる方法がありません。別の知らせ方ができるまで 2.0.0 には入れません。

- `viewer_default`: Port remaining windows and switch the default with a legacy viewer for one release
- `convention_foundation`: Rebase convention helpers and enforce the change ledger
- `d1_chain_declarations`: D1 declarations and shared chain checks
- `d1_scalar_kinds`: D1 scalar names, units and exact encoding
- `d1_colour_kinds`: D1 colour kind spellings
- `d2_fimage_domain`: D2 float64 fimage default, explicit float32, image types and Domain
- `d3_colour_policy`: D3 colour encoding, subtype and per-channel results
- `d5_parameters`: D5 named parameters, units and bridge default scaling
- `d6_names_and_ids`: D6 canonical operator names, stable IDs and provisional names
- `d7_halcon_ownership`: D7 HALCON ownership and compatibility namespace
- `d8_integer_results`: D8 integer input and per-operator result dtype/range
- `border_angle_coordinates`: R-A, R-C, R-D borders, angle sign/units and coordinates
- `output_range`: R-T2/R-P output clipping, normalization and dtype
- `argument_spellings`: R-B/R-I old argument names, explicit units and unknown kwargs
- `seeds_and_determinism`: R-G/R-M explicit seeds and determinism
- `records_and_mutation`: R-J/R-K named records, stable shape and immutable inputs
- `reference_routes`: R-N reference and fast/GPU routes, core distribution
- `saved_v2`: v2 saved definitions, upgrade checker and frozen v1 decoding
- `consolidation_memo_0012`: Memo 0012 morphology, stack and intensity consolidation
- `region_warp_polar`: Region warp/polar replacements and old-name choices
- `realrun_region_carrier`: Canonical realrun region representation
- `realrun_distance`: Realrun distance and nearest pixel at non-dyadic pitches
- `realrun_winding`: Realrun hull and outer contour winding
- `realrun_positive_zero`: Realrun canonical positive zero
- `realrun_measure_units`: Realrun measurements in frame units
- `other_numeric_candidates`: Other candidate numeric changes
