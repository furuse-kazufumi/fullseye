# What changes in 2.0.0

Run `fullseye upgrade-check PATH` on your Python files and saved pipelines. It finds the uses below and gives the replacement. It reads the code and does
not run it, so a name built at run time or a result that depends on your data is not found.

2.0.0 で変わる事の一覧。`fullseye upgrade-check PATH` が、自分のプログラムと保存した手順の中から下の使い方を見つけ、直し方を示します。

Equivalent operator aliases remain available silently. Operators whose behavior
will follow their names in 2.0.0 announce the change on first use in each process.
The per-operator entries in [the release ledger](changes_2_0.json) give the
verified name that keeps today's result where one is available.

同じ結果の互換別名は引き続き警告なしで使えます。2.0.0 で名前どおりの処理に
変わる演算子は、プロセス内で最初に呼んだときに予告します。現在の結果を保つ
名前は、確認できたものをリリース台帳に記載しています。

| Id | What changes | What to do |
|---|---|---|
| `d4_locate_empty` | Replace hidden template lookup and locate sentinels with explicit template, score threshold and found/NaN. Define the empty region and XLD measurement results. | Use fullseye.apply(image, name, template=template) for explicit templates now. The planned locate result uses found and an explicit min_score. |
| `strict_empty_fallback` | Raise by default at affected fail-soft boundaries and declare typed errors, coercion and empty and NaN results. | Request fullseye.apply(image, name, on_error='fallback') or fullseye.run_pipeline(image, stages, on_error='fallback') where explicit fallback remains supported. |
| `sort_names` | Retire the old keyword, flag, tool and metadata spellings on the approved boundaries. Migrate legacy saved schemas. | Use data_kind=, in_kind=, out_kind=, --data-kind, --in-kind or --out-kind on the corresponding boundary. Follow the planned schema migration for saved fields. |
| `algo_aliases` | Keep the old algo names as permanent aliases. | Use algo.graph_component_count(...) and algo.convex_hull_2d(...). |
| `region_moments_alias` | Keep the old moments name as a permanent alias with its existing genome slot. | Use fullseye.apply(region, 'moments_region_2nd') on the named path. Review saved uses with fullseye upgrade. |
| `whole_image_tiling` | Refuse diagnosed whole-image operations through simple tilers. | Use fullseye.run_tiled(source, stages) for a supported tile plan or fullseye.run_pipeline(image, stages) for whole-image work that fits. |
| `order_antialiasing` | In 2.0.0, order_spectrum and angular_resample prevent folding by default when downsampling in angle. | In 1.4.1, select antialias explicitly when resampling and review cached spectra or thresholds derived from folded components. |
| `unsafe_axes` | Refuse the unsafe axis interpretation in 2-D operators and expand coverage to the remaining affected paths. | Call fullseye.apply(rgb, name, channel_mode='split') where supported, convert explicitly to grey, or use the correct volume operator. |
| `realrun_positions_out` | Return positions and geometry in frame units instead of run coordinates. | Use the returned frame coordinates directly in 2.0 and use X.frame.to_run(position) for a consumer that requires run coordinates. |
| `realrun_positions_in` | Interpret points, centres, rings and offsets in frame units with a containing-pixel convention where specified. Preserve raw runs. | Pass X.frame.to_physical(old_point) to a migrated position argument. Use pitch scaling for offsets and the appropriate axis component for a centre. |
| `realrun_centroid_empty` | Return a declared NaN centroid for an empty scalar region. Preserve NaN rows for family results. | Check np.isnan(center).all() for the planned NaN coordinate result and migrate existing None checks. |
| `realrun_ellipsoid` | Use the 3-D equivalent ellipsoid radius formula sqrt(5 * eigenvalue) for physical covariance. | Read the 3-D radii from the corrected realrun.moments(X) and refit limits calculated using the old radius formula. |
| `realrun_records_validation` | Retire the approved spellings, adopt named records and refuse input cases identified by the validation plan. | Use named record fields, pass a valid nonnegative index, and replace a NaN bound with the intended explicit selection behavior. |

## Waiting for a replacement

`upgrade-check` finds these uses, but what to write instead does not exist yet. They stay out of 2.0.0 until it does.

次の変更は見つけられますが、代わりの書き方がまだありません。できるまで 2.0.0 には入れません。

- `d1_volume_labels_points`: D1 volume, labels and point/region spellings
- `d1_image_sets`: D1 same-shape image sequences
- `signed_xld_chain`: Signed derivative → zero crossing → attributed XLD chain
- `image_conversion_split`: True image type conversion and separate `quantize_levels`
- `realrun_bbox`: Realrun frame boxes plus `bbox_index`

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
- `operator_name_connect_and_holes`: connect_and_holes semantics
- `operator_name_eliminate_min_max`: eliminate_min_max semantics
- `operator_name_median_separate`: median_separate semantics
- `operator_name_median_weighted`: median_weighted semantics
- `operator_name_get_region_contour`: get_region_contour semantics
- `operator_name_guided_filter`: guided_filter semantics
- `operator_name_erosion_golay`: erosion_golay semantics
- `operator_name_select_shape_std`: select_shape_std semantics
- `operator_name_bit_not`: bit_not semantics
- `operator_name_opening_golay`: opening_golay semantics
- `operator_name_get_region_convex`: get_region_convex semantics
- `operator_name_shape_trans`: shape_trans semantics
- `operator_name_closing_golay`: closing_golay semantics
- `operator_name_simulate_defocus`: simulate_defocus semantics
- `operator_name_fft_generic`: fft_generic semantics
- `operator_name_fft_image`: fft_image semantics
- `operator_name_power_byte`: power_byte semantics
- `operator_name_power_ln`: power_ln semantics
- `operator_name_phase_deg`: phase_deg semantics
- `operator_name_phase_rad`: phase_rad semantics
- `operator_name_dilation_golay`: dilation_golay semantics
- `operator_name_nonmax_suppression_amp`: nonmax_suppression_amp semantics
- `operator_name_dual_rank`: dual_rank semantics
- `operator_name_rank_rect`: rank_rect semantics
- `operator_name_watersheds_threshold`: watersheds_threshold semantics
- `operator_name_dots_image`: dots_image semantics
- `operator_name_regiongrowing_mean`: regiongrowing_mean semantics
- `operator_name_thinning_golay`: thinning_golay semantics
- `operator_name_thinning_seq`: thinning_seq semantics
- `operator_name_affine_trans_image_size`: affine_trans_image_size semantics
- `operator_name_coherence_enhancing_diff`: coherence_enhancing_diff semantics
- `operator_name_projective_trans_image_size`: projective_trans_image_size semantics
- `operator_name_rgb3_to_gray`: rgb3_to_gray semantics
- `operator_name_lines_facet`: lines_facet semantics
- `operator_name_polar_trans_image_ext`: polar_trans_image_ext semantics
- `operator_name_add_noise_distribution`: add_noise_distribution semantics
- `operator_name_power_real`: power_real semantics
- `operator_name_rft_generic`: rft_generic semantics
- `operator_name_trimmed_mean`: trimmed_mean semantics
- `name_review_count_obj`: Name for the connected-component count
- `name_review_edges_image`: Name for the Canny edge mask
- `name_review_derivate_gauss`: Name for Gaussian gradient magnitude
- `name_review_lines_gauss`: Name for Gaussian ridge contours
- `name_review_connection_search`: Default search for connection
