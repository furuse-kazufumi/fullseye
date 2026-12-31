# What changes in 2.0.0

Run `fullseye upgrade-check PATH` on your Python files and saved pipelines. It finds the uses below and gives the replacement. It reads the code and does
not run it, so a name built at run time or a result that depends on your data is not found.

The command ends with 1 when it finds something, 0 when it checked everything and found nothing, and 3 when it found nothing but could not
check everything. In a script or in CI, 1 is therefore no failure of the command.

2.0.0 で変わる事の一覧。`fullseye upgrade-check PATH` が、自分のプログラムと保存した手順の中から下の使い方を見つけ、直し方を示します。
終わりの値は、見つけた時が 1、全部調べて無かった時が 0、見つからず調べきれない所が残った時が 3 です。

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
| `algo_aliases` | Keep the old algo names as permanent aliases. | Use algo.run_algo('graph_component_count', seq) and algo.run_algo('convex_hull_2d', seq). |
| `region_moments_alias` | Keep the old moments name as a permanent alias with its existing genome slot. | Use fullseye.apply(region, 'moments_region_2nd') on the named path. Review saved uses with fullseye upgrade. |
| `whole_image_tiling` | Refuse diagnosed whole-image operations through simple tilers. | Use fullseye.run_tiled(source, stages) for a supported tile plan or fullseye.run_pipeline(image, stages) for whole-image work that fits. |
| `order_antialiasing` | In 2.0.0, order_spectrum and angular_resample prevent folding by default when downsampling in angle. | From 1.4.1 on, select antialias explicitly when resampling and review cached spectra or thresholds derived from folded components. |
| `read_image_grey_rounding` | Use floating-point BT.601 on decoded RGB for the default read_image grey conversion, including colour JPEG. Decode JPEG to RGB even when the decoder can return Y directly. | Pass method='bt601' to use the 2.0.0 formula in 1.4.3. Review thresholds calibrated on quantized grey levels or on JPEG's directly decoded luma. |
| `unsafe_axes` | Refuse the unsafe axis interpretation in 2-D operators and expand coverage to the remaining affected paths. | Call fullseye.apply(rgb, name, channel_mode='split') where supported, convert explicitly to grey, or use the correct volume operator. |
| `realrun_positions_out` | Return positions and geometry in frame units instead of run coordinates. | Use the returned frame coordinates directly in 2.0 and use X.frame.to_run(position) for a consumer that requires run coordinates. |
| `realrun_positions_in` | Interpret points, centres, rings and offsets in frame units with a containing-pixel convention where specified. Preserve raw runs. | Pass X.frame.to_physical(old_point) to a migrated position argument. Use pitch scaling for offsets and the appropriate axis component for a centre. |
| `realrun_centroid_empty` | Return a declared NaN centroid for an empty scalar region. Preserve NaN rows for family results. | Check np.isnan(center).all() for the planned NaN coordinate result and migrate existing None checks. |
| `realrun_ellipsoid` | Use the 3-D equivalent ellipsoid radius formula sqrt(5 * eigenvalue) for physical covariance. | Read the 3-D radii from the corrected realrun.moments(X) and refit limits calculated using the old radius formula. |
| `realrun_records_validation` | Retire the approved spellings, adopt named records and refuse input cases identified by the validation plan. | Use named record fields, pass a valid nonnegative index, and replace a NaN bound with the intended explicit selection behavior. |
| `zero_quaternion_rotation` | Raise ValueError for a zero quaternion in quat_rotate_point_3d. | Pass a unit quaternion to rotate the point, or return the origin explicitly if the collapse is intentional. |

## CLI output depth

Under `cli_output_depth`, `fullseye apply` and `fullseye pipeline` will require an explicit output depth in 2.0.0 when the result would lose values in the legacy
8-bit conversion. Choose `--output-depth 8` to keep that conversion. Use `.npy` for exact arrays, `--output-depth float` with TIFF
for float32 output, or `--output-depth 16` with PNG or TIFF for normalized 16-bit samples. The CLI in 1.4.3 reports the loss when it occurs.

CLI の暗黙の 8 ビット保存で値を失う場合は、2.0.0 で出力深度を指定する必要があります。従来の変換は `--output-depth 8` で選べます。

## Integer pictures and image exports

- `wide_integer_picture_scale`: Give wide integer pictures an explicit sensor full scale. For example, convert 12-bit samples to
  `image.astype(np.float64) / 4095.0`. Use the same scale across pictures.
- `signed_integer_picture_range`: Map signed integer pictures with negative samples into `[0, 1]` before calling a normalized image operator.
- `grey_image_save_range`: The proposed integer-depth export clips grayscale and reports the affected pixels, using a tolerance based on the
  input dtype. Use `apply_cmap` for intentional false colour. Float output keeps float32 samples.

広い整数型の画像はセンサーのフルスケールを指定し、負値を含む符号つき画像は先に `[0, 1]` に写してください。
濃淡画像の整数深度保存は、入力型に応じた丸め許容幅を用い、範囲外をクリップして通知する予定です。疑似カラーは `apply_cmap` で指定します。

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
- `border_angle_coordinates`: R-A, R-C, R-D borders, angle sign/units and coordinates. Evaluate explicit exterior background for `sk_medial`, `sk_find_boundaries`, `xmh_bwperim` and `xsitk_signed_maurer_dist`. These operators keep their finite-image behavior in 1.4.3. / この 4 演算子は 1.4.3 で従来の画像内の規約を維持し、画像外を背景とする指定は 2.0.0 の候補とする。
- `holes_open_to_frame`: Holes open to the frame. Evaluate keeping frame-connected background open for `fill_up_shape` and `sk_remove_holes`, as `fill_up` already does. / 枠につながる背景を `fill_up` と同様に残す規約を検討する。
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
- `xld_small_polygon_moments`: Scale-independent moments and eccentricity for small XLD polygons
- `other_numeric_candidates`: Other candidate numeric changes, including how `contlength` and `compactness` measure one-pixel-wide parts
- `sequential_mean_coverage`: Sequential Monte Carlo mean with small batches
- `pod_small_sample_bound`: a90/95 with few parts
- `table_unresolved_direction`: Table angles of shapes that a pixel grid cannot tell from a disc or a square
- `undefined_measurements`: Measurements that are not defined for the input
- `signal_local_std_reflected_edges`: Report rolling noise estimates for complete windows with explicit edge validity
- `barcode_count_name_and_contract`: Give the bar counter an explicit name and keep barcode text reading separate
- `local_thickness_voxel_edges`: Measure local thickness to voxel edges
- `coincident_point_angles`: Reject coincident endpoints in direction measurements
- `degenerate_plane_fit`: Give degenerate primitive fits a consistent missing result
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

### Local thickness at voxel edges

The proposed diameter is twice the distance from an inscribed ball's centre to
the nearest exposed face of the union of foreground voxels. On a flat axis-aligned
surface, the edge is half a voxel nearer than the adjacent background centre on
each side. The prototype evaluates candidate centres on a half-voxel grid so
centres between voxels are included. The table gives maximum diameters.

各前景ボクセルの実体を合わせた領域に内接する球を考え、中心から露出面までの最短距離を
半径とする。軸に平行な平面では、背景ボクセル中心より両側で半ボクセルずつ近い。
試作では半ボクセル格子上で中心を探し、表はその最大径を示す。

| Shape | Nominal diameter | 1.4.x | Voxel edges |
|---|---:|---:|---:|
| Cubes and flat slabs, axis-aligned | 1, 3, 4, 5, 9, 15 | 2, 4, 4, 6, 10, 16 | 1, 3, 4, 5, 9, 15 |
| Slab widths 3 and 4, pitch (2, 1, 1) mm | 6, 8 mm | 8, 8 mm | 6, 8 mm |
| Cube of 3 voxels, pitch (2, 1, 1) mm | 3 mm | 4 mm | 3 mm |
| Flat slab, half-voxel shift normal to face | 3, 4, 5 | 4, 4, 6 | 4, 4, 6 |
| 45° slabs, centred | 3, 4, 5, 6 | 4, 4, 4, 6 | 3.16, 3.16, 4.47, 5.83 |
| 45° slabs, shifted 0.5 voxels along normal | 3, 4, 5, 6 | 2, 4, 4, 4 | 2.24, 3.61, 4.47, 5.00 |
| Balls centred on a voxel | 3, 5, 9, 10, 11, 15, 16 | 2, 4, 8, 10, 10, 14, 16 | 1.73, 4.24, 7.68, 8.66, 9.90, 13.38, 14.53 |
| Balls shifted half a voxel on each axis | 3, 5, 9, 10, 11, 15, 16 | 2, 2, 6, 8, 8, 12, 14 | 2.00, 3.46, 7.48, 8.72, 9.38, 13.42, 14.56 |

Widths are in voxels unless specified. The cubes and first slab row have exactly
the listed voxel counts. The shifted and tilted slab and ball masks include
voxels whose centres lie on the ideal surface. On the grid `-13..13` along
each axis, flat slabs have `abs(y), abs(x) <= 11` and tilted slabs use the
normal `(z+x)/sqrt(2)` with `abs(y) < 12` and `abs(z-x) < 17`. A shift can change the number of
sampled layers. The prototype removes parity bias on the counted flat layers,
improves these shifted ball results, and reduces the recovered diameter of centred
balls that previously had the nominal diameter. Require a tolerance for sampling
phase and angle before choosing a replacement.

The same check on interior 2-D strips of widths 1, 3, 4, 5, 9 and 15 px gave
2, 4, 4, 6, 10 and 16 px in 1.4.x. At the image edge widths 3 and 4 gave 6
and 8 px here. The pixel-edge prototype gave the counted width in each case.
For centred digital disks of diameters 3, 4, 5 and 9 px, the legacy results
were 4, 4, 4 and 10 px and the prototype gave 3, 3.16, 4.24 and 8.60 px.
Thresholding the legacy thickness of a 3 px square at diameters 2, 3 and 4
retained fractions 1, 1 and 1. Disk openings retained 0.556, 1 and 0.
This proposal concerns the diameter convention. Verify border handling independently.
