# Changelog — fullseye

All notable changes to the PyPI package `fullseye`. Dates are release dates (JST).
Versions follow the git tags; a tag push publishes to PyPI (`.github/workflows/release.yml`).
What makes a release 0.1.x vs 0.2.0 is written down in `CONTRIBUTING.md`
("Versioning") — the minor slot is our breaking signal.

## 1.4.3 — 未リリース

### New

- Read signals from a serial line, Modbus, NI-DAQmx, a sound input or a CONTEC board with `fullseye.signal_input`. It only reads; it never
  writes to the device. Each block carries the channel names, units, lost samples and values outside the range. A simulated source and a replay
  of recordings work without any device. None of the real devices has been tried yet: only stand-ins (実機では未確認).
  [Guide](docs/SIGNAL_INPUT.md).
- 18 more operators work without OpenCV, among them `bilateral_filter`, `cv_gaussian`, `cv_median`, `cv_otsu`, `cv_cc_count`, `cfa_to_rgb`,
  `diameter_xld` and `rectangularity_xld`. With OpenCV installed the answers are the same as before. Fullseye looks for OpenCV when it is imported;
  a program that blocks OpenCV after that gets no message.
- `fullseye windows force-close PID` closes a viewer that no longer answers. The first call only shows which windows and conversations would be
  lost. The viewer ends when you repeat it with the token from that preview. MCP has it as `fullseye_windows(action="force-close")`.
- The first 3-D view no longer blocks the other open windows while it loads.

- `median`, `median_image`, `median_rect`, `median_separate`, `median_weighted`, `percentile`, `rank_image`, `rank_rect`, `eliminate_min_max` and
  `trimmed_mean` are faster on pictures of decimal numbers, with the same bits as before: 5 to 8 times for windows of 3 and 5 on 256x256 and larger.
- `fullseye.ImageSaveWarning` is the type of the warning about values changed on saving, for `warnings.filterwarnings`.

### New parameters

Leave them out and nothing changes.

- `method=` and `weights=` choose how colour becomes grey (`bt601`, `bt709`, `mean`, or your own three weights): `read_image`, `rgb1_to_gray`,
  `rgb3_to_gray` and `fullseye_load_image` in MCP.
- `border=` chooses what a smoothing filter assumes outside the picture (`constant`, `nearest`, `reflect`, `mirror`, `wrap`).
- `full_scale=` gives the white level of your sensor to `gray_features`, `area_center_gray` and `object_table`, for example 4095 for 12 bits.
- `check_connectivity=True` for `count_obj`, `blob_count`, `connect_and_holes`, `cv_cc_count` and `blob_label` says when parts that touch only at a
  corner change the count. MCP checks this by itself and gives both counts.
- `signal_local_std(..., return_mask=True)` also says which values lie so near an end that part of their window is mirrored.
- The MCP server reads a cancellation while an operator runs.
- `check_connectivity=True` for `connection_opts` too, `run_stepwise(upto=...)` for the engine, `ModbusRtuChannel.read(stop=...)`, and
  `windows("force-close", pid=..., confirm=...)`.
- `gray_features`, `area_center_gray` and `blob_label` can be called as `fullseye.<name>`.
- `--output-depth 8|16|float` for the command line, and `--method`, `--weights`, `--border`, `--full-scale`, `--connectivity`,
  `--check-connectivity` and `--params`.
- `vol_granulometry` adds `diameter_uncertainty` to its result.

### Answers that changed

These answers were wrong before. Everything else that was compared with 1.4.2 is the same.

- `xsk3_estimate_sigma` gives a noise of 0.0 for an empty (all zero) picture. It gave 1.0, the top of the scale.
- `rectangularity` and `rectangularity_xld` count the part of the comparison rectangle that lies outside the picture. Until now that part was left
  out, so the same shape gave another value at the edge than in the middle of a larger picture. Now both give the same value. Other regions
  keep their value.
- `lines_color` finds no line in a picture of one colour. It returned a contour through every pixel.
- `edges_sub_pix`, `edges_sub_pix_step` and `edges_color_sub_pix_dizenzo` find no edge in an even ramp of brightness. A curved change of
  brightness can still give contours.
- `cv_min_eigen` no longer gives tiny negative values.
- `hx_select_xld_point` skips contours without points and keeps the size of the picture.
- `solve_pnp` refuses points on one line. It returned a pose, although the turn about that line is not determined. Add a point off the line.
- `triangulate` gives a point where it gave NaN: a very short baseline seen from far away from the origin, for example 0.001 at a distance of 1e8.
  Such a point can be far off. Two cameras at one place and parallel rays still give NaN.

### Fixed

- `rank_image` with a window larger than the picture no longer reads memory outside the picture.
- The command line opens and saves pictures under Windows paths with Japanese and other characters. So does the export of volumes.
- Saved pipelines and programs exported from Studio keep the colours when the chain works on colour.
- `fullseye run --stepwise` stops at the stage you ask for, and a pipeline that ends in a number prints it.
- CSV export quotes cells with `#`, so lot and part numbers come back complete.
- Writing NIfTI or Analyze with skewed axes is refused and names `.nrrd`, which keeps the geometry.
- Cancelling through MCP stops at the next stage. A cancelled tiled run leaves no file.
- `line_profile` names the problem for an empty picture. Structure tensors and height-field shading accept pictures one pixel wide.
- `object_table` accepts labels stored as whole floating-point numbers, and says how to label a threshold result.
- Swapped path and data arguments, a mistyped name under `fullseye.op` or `fullseye.ledger`, a missing package and a folder without write permission
  each give a message with the call or the package to use.
- The help says what an operator gives for a blank picture, how `decode_barcode` (it counts bars) differs from `decode_barcode_profile` (it reads
  the text), and how `contlength`, `compactness`, `wave_fringe_period` and the thickness of volumes are biased.

### New messages

These are Python warnings only. None of them is in `fullseye.fallbacks()`, and strict calls still answer.

- 2% or more of the measured pixels are at the top of the scale: the mean and the sum are then lower limits.
- Pixels above `full_scale`, or two different counts with `check_connectivity=True`. For these and the line above, each operator warns for three
  different pictures and then stops. MCP and Studio show them for every call.
- `solve_pnp` with points almost on a line, and `fullseye.farthest_point_sampling` on a point cloud asked for more points than there are.
- Values outside 0 to 1 were cut before a comparison: `residual_ssd`, `demons_register`, `warp_by_field`, `radiometric_self_calibration` and `ncd`.
- Saving a picture with values outside 0 to 1 to an 8- or 16-bit file says how many pixels were changed. Float files keep the values.

The warning about converting whole-number pictures changed. It is still in `fullseye.fallbacks()`.

- Each operator still warns once. It warns once more for another number type, or when negative pixels appear for the first time.
- A 16-bit picture whose brightest pixel is 1023, 4095 or 8191 is told to divide by that number. Fullseye divides by 65535 in every case, so
  divide the pictures of a 10-, 12- or 13-bit camera yourself.

### What stays quiet

Measurements that are not defined for a shape, such as the direction of a square, the area of an empty region, the angle between two equal points or
a plane through points on one line, answer as in 1.4.2 and say nothing. A notice for them is planned for a later version.

### What 2.0.0 will change

- `read_image_grey_rounding`: Use floating-point BT.601 on decoded RGB for the default read_image grey conversion, including colour JPEG. Decode JPEG to RGB even when the decoder can return Y directly.
  Until then the grey values depend on the library that opens the file. Pass `method='bt601'` to have the new answer now.
- `zero_quaternion_rotation`: Raise ValueError for a zero quaternion in quat_rotate_point_3d. Until then the call returns the origin and a `FutureWarning`.
- Pictures in wide or signed integers, and pictures with values outside 0 to 1 that are saved in 8 bits, will need an explicit scale:
  [the planned rules](docs/UPGRADE_2_0.md#integer-pictures-and-image-exports).

## 1.4.2 — 2026-12-31

### New

- `light_plan` ranks lights by how well they show a defect on a height map and says whether first place is certain (`settled`). Give a V groove by its
  dimensions, and any other shape as a map: a mask with a height change (a dent or bump), an albedo (a stain), or both. The scores come from a
  reflection model, not from photographs. For dents and shiny surfaces first place often stays open; `best_group` then lists the lights to try.
  A call takes 7 to 10 s, and a groove can take about 40 s. `height_render` makes the picture, `groove` cuts the groove and `turn_light` turns a light
  around the camera axis. `fullseye.explain_result(result)` says in ja, en, de, hi, ko, zh or tw why first place is open.
- When an operator cannot use its input because it is a colour picture, or a picture where contours belong, 1.x answers with a stand-in such
  as 0, which reads like "no defect". This is now said on every call, in plain words and with a line that works; calls from one loop are
  joined and counted. The MCP answer begins with it, and Studio marks the stage. The values are unchanged.
- `bent_sheet` reads the drawing dimensions of a round-bent sheet from its section: thickness, legs, bend angles and radii, and the developed length
  for a given `k_factor`, each with an uncertainty. Plates with sharp corners are not unfolded: measure the straight legs and use the drawing or the
  CAD flat pattern. With point noise of 0.01 mm or more it declines the developed length more often.
- `section_wall_thickness` gives the smallest and largest circle that fits between facing walls of a closed section, with intervals and the places. On
  a shape with sharp corners, noise of 0.002 mm or less can already widen the interval of the smallest thickness down to 0. The largest hardly changes.
  [Which one to use](docs/SECTION_DIMENSIONS.md).
- Sound in physical units. `read_wav_channels` reads a WAV with one signed column per channel, its rate and its start time, and `spectrogram_calibrated`
  gives amplitude, Hz and seconds. `calibrate_sound_pressure` turns samples into pascals with a recorded calibrator tone. It gives no pressure when the
  tone is missing, clipped or unsteady. `signal_level_intervals` lists when a level was above or below a limit, for how long and how far.
- `compare_recordings` compares two calibrated recordings of a machine band by band. It says which bands rose or fell, how large a change it could have
  found, and "cannot tell" when the recordings are too short. "No change found" is not proof of no change. Use at least 6 s per recording when a hum
  moves slowly. MCP has it as `fullseye_compare_recordings`. The example `machine_sound_changes.py` uses synthetic sound.
- `fullseye_load_image` opens `.wav`, `.rf64` and `.w64`, and `table_field_signal` runs through MCP, so any channel of a recording can be measured there.

### What 2.0.0 will change

The answers are the same. Three warnings now also say what 2.0.0 does:

- A call of `apply` or `run_pipeline` that goes on after a problem gave `FullseyeFallbackWarning` once per operator. The same warning now adds that
  2.0.0 raises an error there, and points at your line. `on_error='fallback'` keeps today's result. One call gives at most one such warning.
- `apply(image, 'ncc_locate')` and `'shape_locate'` with a template left by `set_match_template` give one `FutureWarning` per operator. Pass
  `template=` with the call. The result is the same.
- `moments_region_2nd_invar`, the old name of `moments_region_2nd`, also gives its `DeprecationWarning` on the GPU.

`fullseye upgrade-check PATH` finds the following uses and gives the replacement. [The list with the replacements](docs/UPGRADE_2_0.md) also names the
changes that stay out of 2.0.0 because nothing announces them yet.

- `d4_locate_empty`: Replace hidden template lookup and locate sentinels with explicit template, score threshold and found/NaN. Define the empty region and XLD measurement results.
- `strict_empty_fallback`: Raise by default at affected fail-soft boundaries and declare typed errors, coercion and empty and NaN results.
- `sort_names`: Retire the old keyword, flag, tool and metadata spellings on the approved boundaries. Migrate legacy saved schemas.
- `algo_aliases`: Remove the two deprecated algo aliases after checking generated C aliases.
- `region_moments_alias`: Remove the old moments alias while preserving its stored genome slot and rewriting saved references.
- `whole_image_tiling`: Refuse diagnosed whole-image operations through simple tilers.
- `order_antialiasing`: In 2.0.0, order_spectrum and angular_resample prevent folding by default when downsampling in angle.
- `unsafe_axes`: Refuse the unsafe axis interpretation in 2-D operators and expand coverage to the remaining affected paths.
- `realrun_positions_out`: Return positions and geometry in frame units instead of run coordinates.
- `realrun_positions_in`: Interpret points, centres, rings and offsets in frame units with a containing-pixel convention where specified. Preserve raw runs.
- `realrun_centroid_empty`: Return a declared NaN centroid for an empty scalar region. Preserve NaN rows for family results.
- `realrun_ellipsoid`: Use the 3-D equivalent ellipsoid radius formula sqrt(5 * eigenvalue) for physical covariance.
- `realrun_records_validation`: Retire the approved spellings, adopt named records and refuse input cases identified by the validation plan.

### Fixed

- `light_source`, `irradiance_map` and `defect_contrast` accept a pointing direction of any finite, nonzero length. Directions of about 1e-170 or
  1e170 and beyond were refused as "zero length" or silently gave a dark result.
- The help of `orientation_region`, `elliptic_axis` and the contour versions says how far the angle of a nearly round shape can be off, with a
  measured number. The answers are the same.
- The help gives the units of contour lengths and other dimensions, and says what the circle results are divided by.
- `fullseye ops --search "remove noise"` ended with "0 ops match" when no name matched. It now goes on with up to five functions close in meaning and how
  to call them. The new command `fullseye search <words>` goes there directly, in ja, en, zh, tw, ko, de or hi. Searches that match a name are the same.
- The result windows show a text with a very long line soon. A line of 1 MB took a minute or more. Copies and saved files hold the line as it was.
- On a chart whose axis covers a narrow range far from zero, the numbers at the ticks can be told apart. They were all the same.
- A picture of real numbers shown without limits goes from 0 to 1. It was read as 0 to 255 and looked black.
- When one cell of a table is marked, the answer to the program says why the cell is not OK.
- The help of `mc_sequential_mean` and `pod_decision_tradeoff` says with measured numbers where their 95% is not reached: small batches, and few parts.
  Their answers are the same.
- The help of `xsk3_corner_moravec` says that it also responds to straight steps, and names `xsk3_corner_fast` for corners only. Its answers are the same.
- The Python quickstart in `README.md` runs as it is written. It used names that were never defined, and its first line left
  an 8-bit picture at 0 to 255. A test now runs every Python block of that page.

### Answers that change

These answers were wrong before: each contradicted the help of the function or the mathematics. All other answers were compared with 1.4.1 on the
same inputs and are the same, up to rounding.

- `effective_bit_depth`: the help gives a formula from the spacing of the grey levels, but a picture with only two levels did not use it. Levels 0.2 and
  0.4: 0.0625 → 0.1616. Pictures with three or more levels are the same.
- `rectangularity` in `object_table`: the help says that it also tries the smallest rectangle, but a turned square was measured only along the picture.
  The old value was too small for every part that lies at an angle and whose smallest rectangle is a square; a square on its corner: 0.599 → 0.995.
- `elliptic_axis_xld`: points that all lie on one line have no ellipse, yet the half axes came back as numbers that differed from call to call. Now
  `on_error="raise"` refuses them and the default call returns 0 with a notice. `orientation_xld` still gives the direction of the line.
- `count_channels`: the help gives 1 for a grey picture, but `on_error="raise"` refused it. Now it is 1 there too. The default call gave 1 before.
- `distance_line_line`: two lines in 2-D that cross gave an error of numpy. Now the distance is 0. Parallel lines are the same.

## 1.4.1 — 2026-12-30

### New

- `separation_check` tells from depth pictures whether anything is nearer to a robot than the distance required by speeds, stopping and errors, or
  whether a place that size is unseen. It is for planning a cell; it is not a safety device. It answers `nothing_found_nearer` only when the age of
  the pictures, the time between the cameras and `raw_depth` are declared. `separation_picture` draws the answer from above, `depth_noise` measures
  the noise of a camera, and `depth_image` renders depth for a planned cell.
- `section_holes` measures the bores and slots of a part from a cut through its mesh: diameters, widths, lengths and the wall left between holes, each
  with its uncertainty.
- `cad_read_step` keeps the placed parts of an assembly apart. Each entry of `parts` now has its place, its ranges of points and triangles and its
  solids. `solids`, `part_count`, `surfaces` and `mass_properties_reason` are new in the result. `bodies` still counts the separate pieces. In files
  with several parts the points and triangles can come in another order than in 1.4.0; the shape is the same.
- `angular_resample` and `order_spectrum` warn when content above order `samples_per_rev / 2` would appear at a wrong lower order, and name the
  `samples_per_rev` to use. `antialias=True` takes that content out first. Values without it are as before; it becomes the default in 2.0.0.
- `apply_metrology_model_select`, `bandpass`, `envelope_spectrum`, `measure_curved_width` and `order_spectrum` can be run through MCP.
- `apply_metrology_model_select` and `love_kernel` are found with more everyday words, such as "measure a circle but ignore part of its edge" and
  "how deep does a surface dent under load".

### Corrected: places read with the mouse

The mouse now names what is seen under it, in the result windows and in Studio. Before, it could name the pixel to the left or above. Clicks at whole
zooms (1, 2, 3 ...) on a screen at 100 % were right and are unchanged. These numbers can differ from those of earlier versions:

- Clicks and readings near the border of a pixel, at zooms between whole ones and on screens at 125 % or 150 %. Over regions and in sequences also at
  whole zooms, where a click could select the region next to the one that was clicked.
- Pictures shown smaller than 1:1: readings and marks lay half a pixel of the screen too far to the upper left.
- The ends of a profile line and the middle of a drawn circle: at 1:1 a click on pixel 10 gave 9.5 and now gives 10.
- Rectangles: they hold the pixels seen at both ends, in whichever direction they are drawn. Drawn to the left or upwards they were up to two pixels too
  small. Over regions and in a sequence the last row and column could be missing.
- Values read in histograms, profiles and other charts were half a pixel of the screen too low. The ends of the axes and the choice of the nearest
  point are as before.
- The 3-D window: the place was 0.25 pixels beside what is seen once the edges had been drawn smooth.

### Corrected

- The guide to vibration took the envelope of a bearing signal twice, which showed a wrong frequency. It now gives the raw signal and the band to
  `envelope_spectrum`.
- Content that a result window refuses leaves nothing behind. A text or a table without its `content` left a window in which every later list of the
  windows failed.
- When the sample of `like(41, ...)` or `nearest(41, ...)` has no value, the message names region 41 and not its row in the table. The reasons of
  `cloud_select_groups` name the group.
- `python -m fullseye ...`, `python -m fullseye.sdk` and `python -m fullseye.rag_setup` load Fullseye's own modules from where Fullseye is installed.
  A file in the working folder with the same name is no longer read.
- In the 3-D window a flat face seen exactly from its side is a line in the colour of the thing. It was black or dark.
- An enlarged picture in Studio is drawn where its zoom puts it. Its sides were moved by up to half a pixel of the screen.
- The suggestion box takes private names, paths and secrets out of a long text without spaces in milliseconds; 16,000 characters took about 10
  seconds. What is taken out is the same.
- A chart of a picture that holds only NaN or infinity opens and says that there is no finite number. Showing it ended with an `AttributeError`.
- The keyboard window of Studio measures its row height with the font that its style sheet gives.

## 1.4.0 — 2026-12-30

### Changed: where an answer can differ from 1.3

- A program that passes an array to the Studio model and edits it afterwards must pass it again with `set_image`. Fullseye Studio now keeps a
  read-only copy of the input image, so that cached results stay consistent. Until 1.3 a later edit could reach results that were not cached yet.
- `cad_read_step` in earlier versions could return a wrong volume without a warning for a mesh that is not closed (7 of 79 real files).
  The volume is now `None` in that case and a warning names the part. The result also has `centroid_mm` and `parts`, and `cad_solve_stress`
  refuses a part without a volume.
- `poly_fit` accepts x values in any order and repeated ones, which it refused before. Sorted x values give the same answer as before, except
  that the RMS for very large y (about 1e154 and more), which was `inf`, is now the value when it can be represented.
- `find_local_deformable_model` gave a different answer at each call when the searched image was empty, and in some images with a side
  of a few pixels. It now gives one answer. For an empty image that is score 0 and a zero field.
- `optical_flow_mg` refuses an empty image.
- `xcv_inpaint` and `xcv3_inpaint_ns` could give a different answer at each call for an image one pixel wide or high. They now give one answer.

The operators made faster in this version give exactly the same answers as before.

### Planned for 2.0.0

1.4.0 keeps the programs written for 1.3 running with the same answers, apart from the changes above. These changes are left for 2.0.0.

- Names that give a notice today are removed: `sort` and its forms (`in_sort`, `--sort` and so on) for data kind, `algo.graph_components`
  for `graph_component_count`, and `algo.convex_hull` for `convex_hull_2d`.
- `process_tiled` and its variants refuse operators that need the whole image. Use `fullseye.run_tiled`.
- `realrun`, regions on a pixel grid with a real pitch, changes in nine ways: the distance and nearest pixel at pitches such as 0.1 are
  corrected, positions are returned and accepted in frame units, boxes are in frame coordinates with `bbox_index` for the pixel box,
  the centroid of an empty region is NaN instead of `None`, the hull and the outer contour turn the same way, `-0.0` becomes `0.0`,
  measurements are in frame units, and the radii of the equivalent ellipsoid in 3-D are corrected. 1.3.1 had planned these for 1.4.0.

### Fixed

- Large-image halo tiling uses the measured operator table and checks the requested halo and border. Pointwise
  `threshold` runs with no halo. Operators that need the whole image, such as `mean_box` with its running sums, `local_std` or
  `kuwahara`, give the same answer as before, with a warning that it can differ from the whole-image answer. Use
  `fullseye.run_tiled` for them. What the table does not cover (your own functions, operators
  without a measurement, a smaller halo, colour images) runs as before, with a warning. `trusted_callable=True` turns the warning off.

### Results that say why an answer is undecided

- Seven new operators return the key `reasons`: `roundness_profile`, `apply_metrology_model_select`, `measure_curved_width`, `find_deformable_shape_model`, `edges_sub_pix_step`, `edges_color_sub_pix_dizenzo` and `least_effort_pose`. Each entry names the undecided result key, the cause, the numbers used and, where a test shows that it helps, a remedy. The list is empty when nothing is left open. Operators released before 1.4.0 are unchanged.
- `fullseye.explain_result(result, lang="ja")` puts these entries into sentences in ja, en, de, hi, ko, zh or tw. For a result without the key it says that no reasons were recorded.

### CPU performance: the same answers in less time

- `find_ncc_model` keeps raster-ordered ties while sorting only the sparse set of eligible scores. When requesting up to six matches, single-thread CPU time fell from 63 to 55 ms at 640×480 and from 1,422 to 797 ms at 2448×2048 on seeded textured images. On a large half-flat scene it fell from 23,859 to 1,141 ms by skipping recomputation of exactly constant windows.
- `measure_pos` checks the full image with a reusable Boolean buffer. On the 2448×2048 rectangle grid, single-thread CPU time fell from 13,078 to 8,469 ms. The 640×480 grid took 19 ms in both runs.
- `sg_kmeans_intensity` assigns pixels at verified binary64 boundaries while retaining the original centroid reductions. Single-thread CPU time fell from 156 to 29 ms at 640×480 and from 3,234 to 969 ms at 2448×2048 on seeded intensity bands.
- `edges_sub_pix` links points using raster indices and retains contour order. Single-thread CPU time fell from 70 to 43 ms at 640×480 and from 2,031 to 922 ms at 2448×2048 on seeded arrays of small high-contrast targets.
- `region_features` accumulates sparse areas and centroids from foreground coordinates in the NumPy backend. Single-thread CPU time fell from 18.2 to 0.69 ms at 640×480 and from 266 to 23.4 ms at 2448×2048 for many small regions.
- `dm_read` limits its distance transform and dilation to the dark-pixel extent with a margin. Single-thread CPU time fell from 28 to 16 ms at 640×480 and from 320 to 117 ms at 2448×2048 for a small Data Matrix symbol on a bright field.

### Added: positions of edges in colour pictures and in noise

- `edges_color_sub_pix_dizenzo` traces subpixel contours at colour boundaries, including equal-luminance paints.
  It returns a normal direction and a Sobel strength for each contour point. The contours feed the existing XLD fit and measurement operators.
- `edges_sub_pix_step` fits a local step profile to a noisy grey edge and reports a standard error for each point where one can be estimated.

### Added: measuring

- `measure_curved_width` requires an ordered centre line and measures subpixel edge pairs along it.
  Sections where the bend radius falls below half the measured width are suspect. The narrowest and widest
  widths come from good stations. `extrema_confirmed` says whether full good coverage supports each
  extremum at the resolution given by `smallest_visible`, the estimated pair of detectable length along
  the path and width change across it. See `examples/example_curved_width.py`.
- `apply_metrology_model_select` measures the same models as `apply_metrology_model` and lets one choose the edge (first, last, strongest or nearest, by transition, with a mask). It reports the uncertainty of each fit, the rejected candidates and a warning when a rival edge is close. `apply_metrology_model` is unchanged.

### Added: contact of rough surfaces

- `rough_contact` computes the elastic contact of measured rough surfaces: pressure, contact area and gap. `love_kernel` gives the compliance it uses. The gap is known at the measured points only, so a scratch narrower than the pitch can be missed. See `examples/poc_rough_contact_scratch.py`.

### Added: bent parts found by their outline

- `find_deformable_shape_model` finds a part whose outline is bent a little and reports the pose, the displacement field and whether the trained edges were seen (`trained_edges_confirmed`, `unconfirmed_parts`, `shape_departures`). It checks the trained edges only: to see an extra hole, a plug or a small dent, straighten the picture with `rectify_deformable_shape_match` and compare it with a good part. Differences of 1 to 2 px cannot be told apart. See `examples/shape_match_deform_inspect.py`.
- `find_shape_model` adds a `note` when no rotated template fits inside the image. The other keys are as before.

### Added: roundness

- `roundness_profile` measures the roundness of an outline: the deviation by angle, the harmonics, stray points and the number of lobes. `status="ok"` means only that the points go all the way round and none is a stray. The roundness is established when `roundness_confirmed` is true, the number of lobes when `lobe_count` is not None. `peak_to_valley_px` is the range of all points, noise included; `fitted_peak_to_valley_px` is the range of the fitted shape.

### Added: arm postures chosen by weight

- `least_effort_pose` picks, among the postures that reach a target, the one that needs the least gravity torque and joint travel. `gravity_torque`, `potential_energy` and `effort_cost` give the numbers behind the choice. The answers of `arm_ik`, `arm_ik_pen` and `arm_ik_numeric` are unchanged. See `examples/arm_effort.py`.

### Changed: "sort" is now "data kind"

- What an operator takes and gives (image, region, contour, table and so on) is called data kind instead of sort, in Python, the command
  line, MCP, Studio and the guides. Use `data_kind=` in Python, `--data-kind` in `fullseye ops`, `--in-kind` and `--out-kind` in the search.
  Every old name still works and gives one notice per process. Rows of `list_ops` carry both names, and saved pipelines load as before.
- `fullseye.JSON_SORTS` still works, but `vars(fullseye)` lists only the new name `JSON_DATA_KINDS`.

### Suggestion box

- Suggestion box in Fullseye Studio, in the windows with results and as `fullseye suggest`: write what is troublesome, wished for or liked, read and
  change the draft, and send it yourself. Nothing is sent by itself; paths, names and secrets are taken out.

## 1.3.12 — 2026-12-29

- MCP accepts numeric table handles and local NumPy files as operator parameters. A mesh load returns a whole-mesh
  handle and separate vertex and face handles. Use the whole mesh for signed volume, horizontal or arbitrary-plane
  sections, and cutting a seam before unfolding. Show and save the flat from MCP, or rasterize it with `mesh_unfold_raster`.
- Mesh imports preserve winding through GLB reflections. Polygon readers triangulate in the projection along the
  Newell normal, keeping the original fan for convex faces and accepting bent faces. Crossing and zero-area
  projections are refused. The PLY table reader reports the number of bent faces and the largest departure from
  their planes. GLB reports metres and Y-up. Other mesh formats accept explicit unit and up-axis declarations,
  with rescaling and rotation available on request. PLY geometry imports report the attributes they omit.
- Mesh topology reports boundary edges and genus by connected body. MCP carries the signed-volume warning for an
  open mesh. Point projection checks the camera matrix's last row and suggests checking for a transpose if it is invalid.
- MCP opens pictures, tables, meshes and the `.bin` of a glTF through one checked entry. A network name or a link that leads out of the
  open folders is refused without being contacted, also when the file list is made. On a local Windows disk a name that turns into a
  link after the check is not followed. Tables and meshes can now be read from an open folder on a mapped drive. `docs/MCP.md`
  describes the limits.
- The names inside of a saved `.insets.json` are checked by the MCP server, too.
- On Linux and macOS, saving a window through MCP refuses a name written like a network path, as reading does. Such a name made a plain file in the open folder.
- MCP answers carry a runnable example for `mesh_cut_by_plane` and `mesh_unfold_raster`.
- A GLB to load as a mesh must be self-contained. Files kept by a cloud drive can be read, an open folder may be written the way you
  configured it, and a damaged `.npy` is refused with a short sentence. A window named like a mesh file loads as before.

### Stereo confidence

- `disparity_confidence` returns zero when a winning block uses missing samples. Pass a Census or SGM result as `disparity=` to give it zero confidence where the block match disagrees in either direction.

### CPU performance

- `median` keeps `uint8` samples through rank selection in CPU calls that accept integer input. Single-thread CPU time fell from 125 to 9 ms at 640×480 and from 2,172 to 188 ms at 2448×2048 for the default window and border.
- `find_shape_model` batches coarse pyramid scores in raster order. Single-thread CPU time fell from 281 to 47 ms at 640×480 and from 4,219 to 750 ms at 2448×2048 on seeded scenes with a planted template.
- `bilateral` reuses row-band buffers for its full square window. Single-thread CPU time fell from 172 to 31 ms at 640×480 and from 2,891 to 531 ms at 2448×2048 on normalized float64 images.
- `r2_inner_rectangle1` searches component boxes for the largest inscribed axis-aligned rectangle. Single-thread CPU time fell from 39 to 16 ms at 640×480 and from 641 to 141 ms at 2448×2048 on sparse rectangle masks.
- With OpenCV available, rectangular `gopen`, `gclose`, `gerode`, and `gdilate` use the float64 morphology kernels with reflected borders. At 2448×2048, single-thread CPU times fell from 188 to 55 ms, 203 to 55 ms, 109 to 39 ms, and 125 to 47 ms respectively on float64 images.
- `find_ncc_model` uses the first maximum for a single result. Single-thread CPU time fell from 63 to 35 ms at 640×480 and from 1,172 to 688 ms at 2448×2048 on seeded float64 scenes with a planted template.
- `lines_gauss` gathers ridge-band contours within their component boxes. Single-thread CPU time fell from 406 to 297 ms at 640×480 and from 6,734 to 4,391 ms at 2448×2048 on seeded scratch scenes.
- Variation-model diagnostics reuse temporary buffers and keep the existing warning and scale checks. At 2448×2048, single-thread CPU time fell from 234 to 203 ms for `compare_variation_model`, 203 to 188 ms for `compare_ext_variation_model`, 297 to 219 ms for `create_variation_model`, and 766 to 641 ms for `varmodel_score` on seeded float64 data.

### Added: charts of a table of numbers (`fullseye.plot`)

- Charts of a table of numbers (rows x columns, a dict of columns, a DataFrame, a `.csv` file): `"bar"` (`stacked=True`, `stacked="percent"`,
  `horizontal=True`), `"area"`, `"radar"`, `"pie"`, `"treemap"`, `"waterfall"`, `"combo"` (`second=` names the lines on the scale at the right),
  `"bubble"` (`x=`, `y=`, `value=`), `"heatmap"` and `"contour"` (`levels=`). Bars and areas start at 0. A pie, a tree map or a radar chart with
  negative values is refused; notes say when a chart is hard to compare (many slices or axes, units that differ, percentages that do not add up
  to 100). In Office files heat maps, contour lines and tree maps are pictures, and the file says so; the others are real charts.
- The second review of these charts, too: a heat map shows the outlying cell where cells are smaller than a pixel; contour lines follow the
  bilinear field of the colours, which change at 0; the area of every bubble is its size (0 and tiny ones get a cross); a row is a row of the
  data also in a chart with several columns, for `rows_of`, pictures, regions and linked windows (one picture or region per row, not per value).
- And the third: a heat map says that cells share a pixel when they do in this size of the figure, and a click there gives the value of the
  colour; a click in a bar of `combo` beside the mark of a line gives the bar; the note of a pie counts the slices that are drawn; a column of
  a file that has no number, named with `value=`, is a series of gaps.

### Changed: "Ask an AI" of Fullseye Studio leaves out file names

- **The text of an error goes into the question without the names of files** (written as <…>/file); they may be those of a person or a customer. "Also hand over the names" puts them in for
  this one question. Folders and user names are left out as before. The text of the Program is not changed, and the dialog says so.

### Fixed: the window process ends without a crash

- Drawing errors in result windows and Studio release Qt painters and report once across repeated failed repaints.
- The process of the result windows no longer crashes at its end (signal 11, on Windows 0xC0000005) after a copy without a screen
  (`offscreen`) or after an error while a picture was drawn. Saved files were not affected.

### Fixed: a dashed line always ends

- Drawing a dashed or dotted line did not end for some spacings of the dashes. Annotations, diagrams, charts, lens
  drawings and shapes now draw such lines to the end; dashes and gaps that are too short to get anywhere are refused with a message.

### Fixed: an empty check box is seen

- **A check box that is off had no box at all**, only its words, in Fullseye Studio and in the result windows, dark and light; in lists and tables the box was hardly seen. It has a frame now.

### Added: the window shows what one can do, at its place

- **The question mark now shows it in the window itself**: a ring or an arrow at the real place, one thing at a time, with a faint drawing of what happens (a rectangle that grows, the
  range that gets its colour, the line with its profile), "Next", "Back" and "Try it": then the person does it and gets a tick. The list stays one click away, and its rows have
  "show me". Only what is there now is shown; the drawing follows the size of the window, stands still when the system is asked for less movement, and never changes data, choices or
  saved pictures. Esc, or a click outside of the window, ends it. A small window shows the words alone.
- **"Ask an AI…" in the menu and the list of every result window**: the dialog of Fullseye Studio with this window as the subject. The question carries the kind of window, the size of
  what it shows, the names of the columns, the operator and what one can do there. Values, and the names of the window and the file (they may be those of a person), go in only when the
  person ticks their box, which every opening clears; the picture itself never does. Opening the dialog sends and
  copies nothing, and the text that is shown is the text that is handed over.
- **Shift or Ctrl held down over a picture says what a drag does now**, with the shape of the mouse and a short word.

## 1.3.11 — 2026-12-29

1.3.10 was not published on PyPI; its changes are in this version.

### Fixed

- Fullseye Studio: with NumPy 2.6.0 the completion no longer showed the arguments and the help of most NumPy functions (`np.linspace`, `np.sum` …).
- `spc_ewma`: for a tiny `lam` the limits were 0 (cancellation), and a value exactly on a limit could be an alarm (last bit; `lam` below 1). `ucl` and `lcl`
  may differ from before in the last bits.
- A CSV file from `fullseye.table_write_csv` with two columns was read with its line `# units:` as the names; a row whose first cell begins
  with `#` (a lot such as `#B17`) was lost.
- `spc_ewma` and `spc_capability` with values such as 1e9 ± 0.00001: means, spreads and distances to limits are computed relative to a nearby
  number, so an index is no longer 0 and an alarm no longer missing. Results for other data are the same.
- Tables from a CSV file (`fullseye.show`, `fullseye.plot`): an empty line between the rows no longer cuts off the rows above it. Names that are
  numbers (`Part,2025,2026`), a first line `sep=;`, `1.234,00`, a decimal comma in a tab-separated file, `00.200`, a quoted cell that begins with
  `#`, a separator inside a quoted head and heads longer than 200 letters are read as they stand. `#N/A`, `OVER` and the like are gaps in a
  chart. A last line such as `計,5000,` (the number of the rows) or `Export complete,,` below times or numbers is no row; where the same words
  could be a name without a value, the row stays and a note says so. Western Windows files (cp1252) keep their letters.
- `encoding=`, `delimiter=`, `decimal=`, `header=` and `skip_footer=` for tables, graphs and charts of files, in Python, on the command line
  (`--set header=3`) and in MCP. How a file was read stands below the table and in `facts["read"]` of a chart, with every line that became no row.
  A guess that could be wrong (two encodings fit, lines left out, `1,234`) is a note in the chart.
- The `'` that `fullseye.plot(...).csv()` writes before a text such as `=1+1` is taken off when such a file is read, and only then.
- MCP: `structuredContent.shown` is the same object for a file, a table and a formula as for every other result (it was `true` there); the keys
  beside it are as before.
- `spc_ewma` returns `alarms_above`, the alarms above the upper limit; a chart takes the side of an alarm from there.
- The texts on an axis far from 0 (such as 1e9 to 1e9 + 0.001) were all the same.

### Added: charts of measured values (`fullseye.plot`)

- `fullseye.plot(values, kind)` with the kinds `individuals`, `xbar_r`, `ewma`, `cusum` and `capability` (histogram with specification limits,
  Cp, Cpk, Pp, Ppk with a 95 % range). It returns the numbers (`table`, `facts`, `outside` with the reasons, `notes`) and writes `.png`, `.svg`,
  `.csv` and `.json`. The limits come from `spc`. Checked against the worked examples of the NIST handbook (6.3.2.2, 6.3.2.3, 6.3.2.4).
- A row with the name of a sum (Total, Subtotal, 合計, 計, …) counts as a value like every other row; the first note of the chart says so.
- `rules="western_electric"` or `"nelson"` marks patterns inside the limits; `baseline=25` takes the limits from the first 25 points only.
- `kind="box"` (quartiles, whiskers, far values by row), `"errorbar"` (means; the drawing says whether the bars are a confidence interval, a
  standard deviation or a standard error) and `"pareto"` compare groups: `{"A": [...], "B": [...]}`, rows, or one row with `by=`.
- `exclude=[17, 43]` or `exclude="marked"` leaves points out of the limits; they stay in the chart. Without it a note says when marked points
  are part of the limits. With `rules=` a note names the rules and how often they give a false alarm.
- The values may be the name of a `.csv` or `.tsv` file: `fullseye.plot("bores.csv", "individuals", value="diameter")`.
- An independent review of these charts led to 28 repairs, among them: names are never cut or read as numbers when values are grouped, a value
  that is alone in its subgroup counts for the mean of Cpk, a gap does not end the moving range, "2 of 3" and "4 of 5" need whole windows,
  and a click finds means and regions that are one pixel wide.
- A second review: a chart of a file says in a note which lines were not read as rows; names are compared exactly as written, also their spaces;
  an empty subgroup does not change Cpk; the unit from the file (`# units:`, a line of units) stands at the axis; a bar of the histogram never holds good and bad values together, however far the other limit is away.
- `image="window:NAME"` links a chart with an open window: with `regions=` a picture, without them a table of regions. What is selected in
  one is shown in the other.
- A value that is outside by less than the drawing can show is named with enough digits; a value exactly at a specification limit is inside.
- `.xlsx`, `.docx`, `.pptx`: real Office charts, whose numbers can be changed there. The limits are numbers and do not follow such a change.
  The files fit the published schema (ISO/IEC 29500); they have not been opened in Office yet.
- A window for them: `fullseye.show(fullseye.plot(...))` or `fullseye.show(values, kind="xbar_r")`. A click on a point or a frame around several
  gives the rows of the data. With `images=[...]` (one per row) or `image=` and `regions=` the pictures of those rows stand beside the chart,
  and a click on a region selects its point. `fullseye.plot` was a name that only led to `show`; it now is this function.

### Added: the whole of a text that was cut

- **A text that ends in "…" because there was no room shows all of it when the mouse rests on it**: titles, axis names, legends and categories of charts, table cells and headings,
  tabs, the names of the results, the captions of both halves of a video, the line of times and the line at the bottom. A text that is seen in full has no such tooltip any more; width,
  zoom and language are looked at each time. At most ten lines, never read as HTML. (Not yet for the keyboard alone; a screen reader reads the whole bottom line.)

### Fixed: the new tools of the windows, after an audit

- "Copy as picture" of a table of features no longer has the button that is only there under the mouse. "Mark an area" and "Draw a profile line" are put down by another action or another
  picture. The line that a window says by itself stays away after its cross and after three times also where nothing can be written, and two processes count together; work with keys brings
  it too. The list "What you can do" has the actions of the window itself (rename, arrange, close) and those one level deeper (3-D views), leaves out what cannot be done now, names what a drag
  does in this kind of chart, and gives what does not fit as a tooltip. The line of a small window keeps its end in the picture when the window changes its size, and a picture that comes
  again under another title keeps its small windows as the person has left them. A composed tooltip has ten lines at most. A cell of a table that is seen whole has no tooltip that repeats it.

### Fixed: a viewer that nobody could close

- **Without a screen a pinned window kept its process running for ever** after the program that had opened it was gone: there is nobody who could close it. It now ends an hour after its
  conversation. On a desktop a pinned window stays until the person closes it, as before.

### Fixed: the word for the view from above

- **The top side of the cube of a 3-D window, its menu and its status line said "in front" instead of "top"** in every language but English (Japanese 「手前」, now 「上」): they had taken the
  word of the switch "Always in front". The switch keeps its word; views, keys and all other sides are as before.

### Added: "What you can do"

- **Every window has a button with a question mark at the top right**, always at the same place, also when the other buttons are hidden (F1). It opens a list of all that this window
  can do, what one gets first and how second: the mouse, then every action with its key, with a field to find one. A click or Enter does what is an action. It takes the
  place of "Keys and mouse", which said "wheel: zoom" for every window. "Tidy for a screenshot" hides the button. On 3-D, lens and diagram windows the list has the actions, not yet the mouse.
- **The first three times that somebody begins to work in a window, one line says the most useful thing** (a picture: "Shift + drag: Show the AI “here”"). Only a window that
  the person touches says it, one at a time; the cross ends it for good. Windows that a program opens stay silent.
- **Buttons for what needed a key held down**: mark an area of a picture (Shift + drag), draw a profile line when a chart belongs to the picture (Ctrl + drag), and, in a film whose
  time line is enlarged, show all frames again (double click on the time line). The button holds for one drag; Esc ends it.

### Added: what the mouse can do with a small histogram is seen

- **The histogram in the heading of a column of the feature table** has two small buttons while the mouse is on its column: open a large one, and, when there is a range, remove it.
  "Open a large histogram" is in the menu of the right mouse button, too. When the mouse rests a little longer, a tooltip below says what can be done there ("Drag: choose a range ·
  Click: large histogram"); the large histogram, those of the conditions, the colour bar, the time line
  of a film and the titles of charts and small windows have one, too. "Hints for the mouse" in the menu of a window turns them off.
- **Changed**: a double click on a histogram with a range only removes the range; before, it opened the large histogram as well. Without a range it opens the large one, as a single
  click does. In the large histogram a double click removes the range, too.

### Added: small windows over a picture (`insets`)

- **Small windows over a picture**, each with a line to the place it is about: `show(img, insets=[{"target": [x, y, w, h], "title": "Scratch",
  "blocks": [{"zoom": {}}, {"table": [["length", 0.42, "mm", "ng"]]}], "source": "object_table: length"}])`, or later
  `windows("do", "main", what="inset add ...")` (`inset list`, `change`, `fold`, `remove`, `undo`, `arrange`). The line stays at the same pixels when the picture is
  moved or enlarged; when they are out of view, an arrow at the edge shows the direction. Enlarged pixels are squares of whole screen pixels with the brightness and
  colours of the window, and the magnification is written below them; a place that is too large is reduced by averaging, and that is written, too. Drag, resize,
  fold, remove, Ctrl+Z; F6 and the arrow keys do it without the mouse. What finds no room is in a list with its numbers.
- **"Open in a window of its own"** (button, double click, Enter, menu, `inset window N`): the same small window, large, in an ordinary window. Texts, targets, brightness and colours
  are common to both, zoom and position are not. The small one stays; the large one stays, too, when the picture is closed, and says so in its title.
  It begins with its place as large as it fits in whole screen pixels. A place in another picture is shown there from that picture and with its name.
- **Charts of measured values** in a small window: `{"scene": fullseye.plot(...)}`, all eight kinds, or `{"scene": {"plot": diameters, "kind": "individuals",
  "regions": labels, "select": "marked"}}`. The chart is drawn new for the width of its window, so its letters keep their size. With `regions=` (a label image of the
  size of the picture) a click on a point frames its region in the picture and draws a line to it, and a click on the region selects the point;
  `inset select N 17` does the same in words. Lines are drawn for at most 12 points.
  With several charts the number of the small window stands before that of the point (`1 17`, `2 17`), and no number covers another. `regions=` of another size
  than the picture is refused. The number of a limit has so many digits that a marked value never seems to be inside, and is the same in every size and file.
- **The same picture shown again with the same insets** keeps what is selected and which small window is open large; insets with new content replace the old
  ones, also in the large window. Saved insets are taken for a picture from a file and for the same picture as a handle; `"anyway"` is `true` or `false`.
- **The same everywhere**: the small window, the large one, SVG, HTML, Word and PowerPoint show the same pixels and words. Transparent pixels have the squares of the
  picture window behind them, control characters (which would make a Word or PowerPoint file unreadable) become blanks, and a note that is too long for a slide goes on
  with the next one.
- Small windows are placed where they hide as little as possible of the edges and patterns of the picture, not only of the targets; the number of a small window goes to
  a corner without a line; a vertical axis without room for its name says `MR [mm]` instead of `movi…`.
- **"Fill this window"** (button, Ctrl+Enter, menu, `inset full N`): the small window takes the whole window of its picture, below two tabs, the picture and the small
  window. Esc, the first tab or `inset back` lead back to the picture as it was; the small window stays where it is. Copies and files are without the tabs.
- **Hide one small window**: right mouse button, Ctrl+H, `inset hide N`; "Hide all others" and "Show all small windows" (Ctrl+Shift+H, `inset only N`,
  `inset show all`); the menu of the eye has a list with a check for each. Title, line and mark go; content, selection and place stay, and Ctrl+Z works. The window says how
  many are hidden. Copies and reports hold what is seen, and the answer says how many are not in them; `.insets.json` keeps them as hidden. The eye, which hides all
  of them, is a state of its own. A hidden one that filled the window leads back to the picture; its large window stays.
- **What is in a small window** can also be the same place in another picture of the same size (`{"zoom": {"of": result, "name": "after"}}`), a picture
  (`{"image": array}`), or a chart or drawing (`{"scene": chart(img, view="histogram")}`). Where black and white are not 0 and 255, their values are written below.
- **Files**: `windows("save", "main", path="part.insets.json")` keeps the small windows with the size and the fingerprint (SHA-256) of the picture, not the
  picture and not its path; `show(img, insets="part.insets.json")` or the menu brings them back. On a picture of another size they are refused, on one with other
  pixels too, unless `insets={"file": ..., "anyway": True}`: then each one says so. The same save as `.svg` writes what is seen, `.html`, `.docx` and `.pptx`
  a report: the picture, then every small window with its values as a table that can be changed. No Office program is needed.
- **MCP**: `fullseye_show` takes `insets`, with handles for the pictures in them; files are read and written only in the folders that are open to the server.

### MCP: video files

- A video file that an AI opens with `fullseye_show` must begin like a file that holds the pictures itself: MP4, MOV, AVI, MKV, WebM, MPEG, WMV, FLV,
  Ogg or Motion JPEG. A file that only lists other files (playlists and similar) is refused, whatever its ending. In earlier versions the check of
  the open folders did not cover everything that is read for a video. `fullseye.show` and the command line open all of them as before.
- Inside of the MCP server, folders, patterns and saved sequences of pictures are read only through that check, and the protection holds when several
  servers in one process start and end in any order.
- Changed default in the MCP server only: a video whose beginning is damaged, a multipart `.mjpeg`, and Y4M, NUT, MXF or raw DV under another ending
  are refused.
- A command that an AI sends to a window (`fullseye_windows` with `action="do"`), such as `inset add {...}`, opens only files in the open folders.
  The process with the windows keeps the same rule, and the answers show `<root>` in place of whole paths. `fullseye.windows("do", ...)` and the command line work as before.
- When windows of an older version are still open, the MCP server sends them no command that may name a file; the answer asks for them to be closed. Showing,
  listing, placing and closing work with them as before.
- A window that shows a video whose frame times are unknown, such as many `.mpg` files, can jump to any frame it lists; it stopped with an error before.
- Without OpenCV, a jump in a video could show another frame than its number says (`.ts`, `.avi`, some `.mp4`) or fail (short `.mpg`, `.ts`, `.mjpeg`); the frame is right now, and
  outside of MP4, MOV, MKV and WebM a jump reads from the beginning, which takes longer.

## 1.3.10 — 2026-12-29

### Changed defaults: edges at the end of the window and at the border (`apply_metrology_model`)

- An edge at the very end of the search window is measured; 1.3.9 gave no point there. It is refused when another edge in the window has at least 40 % of its
  strength, so that the points do not mix the two sides of a line.
- Where the window reaches beyond the image, only real pixels count. An edge nearer to the border than about 2 px can be refused there (1.3.9 measured it with
  repeated border pixels), and at 2.5 px its position was up to 0.08 px off in a test with a blurred step. With a window that stays inside the image such an
  edge is measured as before.
- Unchanged, and to be known: the strongest edge in the window wins, whatever its direction. A neighbour of the opposite direction that is stronger is
  taken; choose `measure_length` so that only one edge lies in the window.

### Security: files outside the open folders (MCP)

- In 1.3.5 to 1.3.9 `fullseye_show` could read a table, chart or text file outside the open folders. The names of these files are now checked,
  and one outside the open folders is refused. The answer tells neither the whole path of such a file nor whether it exists.
- A network or device name outside the open folders is refused before Windows looks it up. 1.3.9 and earlier refused it, too, but only after Windows
  could have contacted that server. Open folders on a network share stay usable.
- Changed: `C:p.png`, a name without a folder after the drive, is refused when it is read; 1.3.9 took it as `p.png` in the open folder. The answer says what
  to write instead.
- `fullseye_show` shows a text that ends with a web address, such as "see https://example.com/readme.md", as text. It was refused as a file name.

### MCP: tables of whole numbers

- A table of row numbers, such as the faces of a mesh, reaches the operator as whole numbers. It was handed on as decimals, and
  `mesh_unfold` and `mesh_cut_open` refused it. The kind of the parameter decides, not how the numbers look: a camera matrix that is
  written with whole numbers only is still a decimal matrix. A fraction, true/false or a text in such a table is refused.
  So `mesh_unfold` and `mesh_cut_open`, which 1.3.9 refuses over MCP, work there from 1.3.10 on.
- A whole number that a decimal cannot hold exactly (from 2**53 + 1 on) is refused where one decimal number is expected
  (inputs of one number, `from_jsonable` of a number); it was changed by a few units without a word. A parameter with hundreds of
  digits is refused with a sentence instead of an internal error. Labels above 2**53 are printed exactly.

### Measuring, fitting and matching

- Stereo disparity and confidence exclude out-of-image matches. SGM checks its winning matches after path aggregation to preserve visible matches. Subpixel block matching can refine inward at the image edge. A missing correspondence or an absent competing basin gives zero confidence.
- `read_barcode1d` enforces `min_agree` even when fewer lines were requested.
- `surface_psd` includes the nonzero frequencies in the lowest radial bin on rectangular or anisotropically sampled surfaces.
- `surface_filter` with both cutoffs crops by the sum of the kernel radii on each axis in the default `reject` mode. If that crop would consume the field, the error points to `end_effect="mirror"` for a symmetric extension.
- Robust Gaussian and spline profile filters return an exact constant background for constant input. The robust filters can recover an affine background across isolated defects when their weighted fits have enough support.
- Gauge R&R centres replicates within each cell and computes operator contrasts within each part. Capability calculations use stable differences when measurement and specification values are close to a common datum.
- `profile_deviation` and `profile_perturb` use the same translation-stable contour winding to determine which side is outward.
- Point-cloud volume above a plane bounds signed-height rounding from both the points and the supplied plane coefficients, and retains resolved lid offsets.
- `spec_margins` preserves large integer measurements and computes signed margins using the verdict's numeric conversions.
- `decode_fringe` accepts a full-size mask, a width-length vector, or a single matching row or column. Row and column masks broadcast across the phase map before applying the modulation cutoff.
- `register_fpfh` reports fitness for the returned pose and identifies its bin convention in `fpfh_bin_convention`. Both FPFH implementations put both theta endpoints in the last bin and roundoff-sized zero angles on the upper side of a bin boundary. Save descriptors as Fullseye JSON matrices to preserve their convention and implementation. Matching against newly generated descriptors requires a compatible mark. Recompute older unmarked descriptors.
- `find_checkerboard_corners` uses zero-sum second derivatives so a constant pedestal or a distant dark taper leaves local saddle detection intact.
- `find_marks_and_pose` checks convex-hull corner assignments when the image extrema leave the grid incomplete.
- `apply_metrology_model` picks the strongest edge from the samples inside the search window, as before. Samples beyond it only resolve an edge at the end of
  the window and complete the signed contrast, up to half a window from the edge. The fitted position is tested against the requested width.
- `light_section_scan` and `light_section_height_map` retain the positions of dark frames in the motion sequence and height grid.
- `laser_line_center_steger`: a centre is invalid where a dark gap or the end of the line lies inside the derivative kernel. In 1.3.9 such centres were
  up to 1.7 px off. The dark columns beside a steep line that leaves the picture at the top or bottom do not count as a gap. With strong noise a steep line
  keeps slightly fewer usable centres: with noise of 8 grey levels on a line of 200, lines at 75, 80 and 85 degrees kept 340, 212 and 91 centres within
  0.25 px (1.3.9: 352, 235 and 116), and the centres that are further off fell from 1085, 1183 and 1281 to 451, 408 and 528.
- Fixed-intrinsics stereo LM retains the specified camera skew in projection, the fitted pose, and the returned matrices.
- `bundle_adjust` and `find_marks_and_pose` fit scenes with distant datums in local coordinates and return results in the supplied coordinates. Dot-plate reprojection residuals and the RMS limit use the returned pose, including rounding at the supplied datum.
- Compact PPF models can be reused with array or list geometry and round-trip through JSON tables for `surface_match`, `ppf_pose_hypotheses`, and the two-stage `find_surface_pose`. For old tuple-key archives, rebuild with `ppf_model` using the saved points, normals, distance step and angle bins.
- `obb` returns a segment with zero transverse half-widths for two points.

### Whole-number input

- Preserve signed coordinate differences in distance, angle and line-profile measurement, and promote real inputs before computing spherical coordinates or array covariance. OCR keeps wider integer samples in the same units as float samples and retains the byte-image convention for uint8.

## 1.3.9 — 2026-12-29

### Security: files opened through MCP

- If you use the MCP server with files that others made or can change, please update. `fullseye_show` of a `.glb` or `.gltf` now
  reads only buffers inside the open folders (a `.bin` beside the file works as before), and pictures and other files are checked
  again when they are opened. Python calls such as `read_gltf` still read the files that you name.

### Changed defaults: grown surfaces (`surfacegrow`)

The same recipe and seed give another surface than in 1.3.8 for every named recipe and for `rust` and `peel`.
To keep a surface, save its arrays.

| what | 1.3.8 | 1.3.9 |
|---|---|---|
| `hairline` | grooves 3 µm wide, 0.4 µm deep | 10 µm with mixed widths (`width_sigma` 1.2), 0.08 µm deep, over fine waviness along the marks |
| `impacts`, `shot_blast`, `cast` | dents add up; deeper with more coverage | each ball meets the surface the earlier ones left; `pile_up` 0.5, `ball_sigma` 0.3, `round_um` 0 (own values in the two recipes) |
| `rust` | grains as wide as the pixels make them, flat edge | grains 3 µm (`grain_um`), a raised rim (`rim_um` 1), a brown stain around it (`bleed_um` 40; colour only, not in the mask) |
| `weld`, `knurl`, `painted` | even bead, sharp knurls, smooth paint | `irregular` 1; `flat` 0.1, `round_um` 15, `crush` 0.2; `orange_peel_um` 0.6, `grain_um` 0.04 |
| grooves and chip scratches narrower than 4 pixels (`polish`, `rolled`, `turning`, `milling`) | drawn as asked | drawn 4 pixels wide with the same cross-section, so shallower and fainter |
| ragged edges of `rust`, `peel` and `spread`; rust relief | the noise kept its mean: patches larger or smaller than asked, up to none in a small image; pits centimetres deep with coarse grains | noise of mean 0: `radius_um` and `pit_depth_um` hold on average |
| `tool_marks` with a feed that is fine for its pass offsets (10 µm at an 800 µm nose) | the 4 nearest passes cut | every pass that reaches the point cuts, so the surface is lower and smoother |
| `impacts` and `film` drips with `tileable` | cut off at half the short side; stopped at the edge | go on across the edges |
| `surface_image` of a `tileable` surface | slopes at the edges as for an open surface | slopes across the edges: no seam |

- **Hairline** against four measured ground metals (Zenodo 23056916, averaged to the same pixels): the spectrum across the marks
  between 5 and 20 µm falls as k^-2.3 to k^-3.1 (measured) and k^-2.7 to k^-3.4 (`hairline`) at 1 µm per pixel, k^-2.5 to k^-3.3 and
  k^-3.1 to k^-3.4 at 2 µm. Slope at 2 µm: 1.7 to 6.1 degrees measured, 2.1 to 2.5 here. `rolled` is not fitted: at 1 µm per
  pixel it falls only as k^-1.0 to k^-1.3.
- **Shot blast and cast**: 320 x 320 at 2 µm per pixel, `grow_surface(name, (320, 320), 2.0, seed)` with
  `overrides={"impacts.coverage": c}`, all steps of the recipe (the pores of `cast` too), mean of seeds 0 to 7. The coverage is
  within 0.04 of its formula for each seed, 0.005 from 0.98 up.

  | coverage | Sq before, µm | Sq now, µm | Sz before, µm | Sz now, µm |
  |---|---|---|---|---|
  | shot 0.9 / 0.98 / 0.999 | 3.9 / 5.1 / 6.8 | 2.7 / 2.6 / 2.4 | 24.49 / 31 / 42 | 17 / 17 / 16 |
  | cast 0.5 / 0.95 / 0.999 | 3.9 / 6.447 / 9.2 | 4.1 / 4.7 / 4.7 | 42 / 59 / 75 | 39 / 40 / 43 |

  The look was judged by eye, not against measured blasted or cast surfaces. `scratch_regions` without a reference image reports
  more false lines on these two (5 clean images: 2 to 21 on shot blast, 1 to 38 on cast): the ridges between dents are lines.
- **Rust**: single metal pixels at its edge were 1,000 to 4,000 times brighter than the metal, and spoiled any exposure set by the
  brightest pixel. Now at most 3 times (3 recipes, 9 images each). A crack in turned metal still has such pixels.
- Isolated black or white pixels with the light at 75 degrees, 8 images at 2 µm per pixel: hairline 31 to 0, milling 129 to 0.
  With the light at 85 degrees `rolled` keeps most of them (58 to 45), from its fine waviness.

### Also changed in `surfacegrow`

- `checks` are measured on the surface that was made and say on what (`measured_on`). The crest height of tool marks as computed
  from the clean profile moved from `measured` to `measured_clean`; `measured` is read from the pixels of the marks as cut.
  Groove direction is measured on the combined height field. Waviness at another angle can dominate the reading.
  With `hairline` (320 x 320, seed 6), grooves set to 27° read as 20.39° at 2 µm per pixel with `waviness.sq_um=0.15`.
  Grooves set to 76° read as 24.81° at 4 µm per pixel with `waviness.sq_um=0.3`.
- The truth of a defect is what the surface shows. `scratch`, `crack` and `dent` have `depth_in_image_um`, the deepest pixel,
  beside `depth_um`, the depth asked: a scratch 8 µm wide asked 2 µm deep shows 1.87, 1.59 and 1.26 µm at 1, 2 and 4 µm per
  pixel. A standalone `peel` creates a coating with a bare patch. With a prior film, `peel` reports the thickness removed
  and refuses a patch with no coating left.
- Every defect reports the finished `mask`, `area_in_image_um2` and `depth_in_image_um` against the same surface grown
  without it. `scratch` and `crack` also report `length_in_image_um`, clipped to the image and to where the line remains.
  The reported size of rust and peel also reflects the finished surface. A scratch peeled off with its paint, or
  blasted away, has `remains` False, an empty mask and zeros; `length_um`, `width_um` and `depth_um` of lines and dents stay as
  asked. Each defect that is not the last step has the later steps run once more (2048 x 2048, two defects: 1,260 MiB).
- `checks`: `impacts` has `cut_share`, all pixels a ball cut, beside the contact share that the formula is about. The crest height is
  read after the chip scratches. Grooves that cut nothing have the direction nan. `plateau` with `cut_frac` 0 changes nothing.
- The name of a part alone is a recipe: `grow_surface("waviness")`.
- Memory for 2048 x 2048: `rolled` 1,496 to 560 MiB, `hairline` 1,066 to 546; the largest is `weld` with about 1,000.
- `surface_parts(explain=True)` gives the meaning of every parameter.
- Drawing takes longer for some recipes (1024 x 1024: hairline 0.9 to 1.7 s, shot blast 0.3 to 0.9 s, cast 0.6 to 1.1 s).

### Changed defaults: scale of the variation model, dense patch distances

- Use the training dtype and pixel scale with `varmodel_score` and `compare_variation_model`.
  The scale check raises `ValueError` for common conversions. It can reject a lossless cast or miss a scale mismatch.
  Models saved without scale metadata keep their previous behavior.
- `patchdist_fit` rejects oversized per-position precision matrices before
  extracting features. The error gives a smaller `n_dims`, a larger stride, or
  `pool="global"` when a shared distribution suits the images.

### Changed defaults: taught shapes, calibration tables and matching

- Shape search reports the transformed reference point after `set_shape_model_origin`. The result can have fractional row and column coordinates.
- Point projection and plane back-projection apply nonzero `skew` from calibration tables, including tables restored from JSON.
- NCC models expose the source NumPy `dtype`. JSON stores its string representation, including its byte order.

### Changed defaults: measuring edges, contours, fits and partial matching

- Partial NCC rechecks faint windows in local intensity coordinates and uses directly measured scores for close contenders. Scores and locations can change in `ncc_map_partial`, `ncc_locate_ex`, and `shape_locate_fine`.
- Partial NCC is slower on images whose brightness spans a very wide range (4e7 to 1) with a weak pattern in them: about 7 to 160 ms for 180 x 240 pixels. It now answers the right place; 1.3.8 answered a wrong one. With an ordinary range the speed is the same.
- XLD length and shape measurements handle integer coordinates. Polygon area and centroid calculations use a local origin when input coordinates would lose precision.
- `measure_pos`, `measure_pairs`, and `fuzzy_measure_pairing` measure the full contrast of gradient peaks with a plateau, including unsmoothed step edges with `sigma=0`.
- Planar distances, angles, projections and intersections use signed coordinate differences, including for unsigned and narrow NumPy scalars.
- Plane, sphere, and line RANSAC report the returned fit's inlier mask, count, and fraction, including when the refit leaves too few inliers.
- `fit_rectangle2_lsq` uses finite side distances for Tukey weights and reports the returned rectangle's boundary RMS and inlier fraction.
- `fit_rectangle2` preserves short sides when coordinates are far from the local origin.
- `surface_form_remove` fits and subtracts form in local height coordinates when a large datum would contaminate the nonconstant coefficients.

### New: rolling shutter (rows read one after another) taken out of pictures of moving parts

Four functions in the calibration ledger, category `rolling_shutter`, module `rollingshutter`, numpy and scipy.
Row `r` is read at `(r - reference_row) * line_time_s` for `read_from="top"` and
`(reference_row - r) * line_time_s` for `read_from="bottom"`. Choose the readout direction in the supplied array.
A motion is a translation, a rotation in the picture or a vibration, or a list of them.
The names are provisional. With a global shutter none of this is needed. The module text says where to find the line time in a
data sheet and how to measure it with a blinking LED.

- `rs_correct`: the picture as if taken all at once, with a flag per pixel (corrected, not seen, depends on depth). A wrong speed
  or line time does not show in a picture, so the result always says how many pixels 1 % of error in each would cost;
  with `motion_error`, `line_time_error` or a deviation in the motion it is given per pixel (`position_error_px`).
  `moving=` marks a part in front of a background that stands still; without it both are moved.
- `rs_estimate_motion`: the speed (and turn rate) from two pictures, with standard deviations. Blank, striped and pure-noise
  pictures are refused; a repeating pattern (with the other speeds that fit), a still background, a smaller part with its own
  speed and a speed that changes are noted. Two pictures cannot show a vibration in step with them; the result always says so.
- `rs_estimate_from_line`: a vibration, and with the edge's true angle the sideways speed, from one straight edge.
- `rs_distort`: the picture a rolling shutter would take, to test with.

Measured with pictures drawn by separate code (200 x 260, 30 us per row, two pictures 10 ms apart, 24 pairs each):

| case | speed, mean error / scatter (px/s) | dots off before / after, largest (px) |
|---|---|---|
| (600, 2500) px/s, noise 1 % | 0.5 / 0.1 | 5.4 / 0.02 |
| the same, noise 15 % | 2.5 / 9.9 | 5.4 / 0.06 |
| with a turn of 150 deg/s, noise 2 % | 0.1 / 0.3, turn below 0.1 / 0.2 deg/s | 4.3 / 0.02 |
| part of 80 x 80 px on a still background, `moving=` | 0.2 / 0.5 | 5.1 / 0.02 |
| the same without `moving=` | gives the background's speed, always with a note | 5.1 / 5.1 |

The true speed lay within two of the given deviations in every pair (they are wide).
A part 160.7 px high moving at 1500 px/s along the rows (20 us per row) measured 4.95 px too high before and right to 0.01 px
after; an edge read at 2 % noise scattered by 0.034 px after the correction, 0.048 px in a picture taken all at once.
Real pictures (BS-RSC, a camera panning by 124 to 246 px per picture, true global-shutter pictures beside them; 7 pictures, the
line time taken from 7 others): off by 17.5 px before and 0.51 px after (median). In 13 pictures of a still camera nothing changed.
4K: correction 1.2 s (5 s with a turn), estimate 3 to 5 s. The estimator recovered turns around 20° in a synthetic benchmark.
Larger turns can succeed or be refused, depending on the images.

Not covered: blur within a row's exposure, lens distortion, a speed that changes within the picture (2000 to
4000 px/s over 240 rows of 20 us leaves 1.2 px at the first and last row), things at different depths without a depth map (with one, full HD takes 4 to 8 s),
background beside a part that goes out over the border (given up, and counted in the notes). Straight edges bent by the lens are read as vibration.

### New: `depth_complete`, holes in a depth image filled, with an uncertainty per pixel

`depth_complete(depth, image=None, *, noise_mm, invalid=None, max_hole_px=16, step_mm=None, align_px=1, ...)`, 3-D ledger.
Search now ranks `depth_complete` ahead of `fill_holes` for depth-hole requests. Pass `noise_mm` and read `depth_mm` and `flag` from the result table.
For sizes and grasps, start with `flag == 0` and reject or review `stray` readings. Exclude filled and unknown pixels from direct measurements.
Every pixel is flagged: 0 measured (kept as given), 1 filled (value and uncertainty in mm), 2 unknown (NaN, with the reason).
`fill_holes` fills across steps and gives no uncertainty; it is unchanged.

- The uncertainty holds the noise, what a bent surface adds to the plane, and what is left beyond that. The noise given is compared with the scatter of the measured pixels; a disagreement is said in `notes`.
- `assumes_continuous` marks filled pixels in gaps of the measurement, wider than the usual spacing of the readings or long and narrow (a missing column). A part hidden in there was not seen; the uncertainty there holds only if the surface goes on. `counts` and `notes` say it, with or without an image.
- In a gap, a pixel whose colour is not where the colour around leads is unknown, also without a sharp edge.
- The steps the readings come in (whole mm in many sensors) and noise shared along rows or columns do not average out: both are read from the depth image and kept in the uncertainty. The steps may start anywhere; `depth_step_mm` gives them if known.
- An image may lie `align_px` pixels off (1 by default): a pixel is filled only if every such displacement leads to the same surface. Where steps are seen in both the depth and the image (8 places or more that agree), the displacement is measured, used and said in `notes`. A printed edge on one surface is filled.
- Measured pixels that stand alone in depth are kept, marked in `stray` and not used for filling.
- At a step a pixel is filled only from pixels like it in the image; without an image, or if that does not settle it, it is unknown.

Measured on synthetic scenes: 7 shapes x 5 patterns of holes x 4 kinds of noise, 140 combinations, 180 x 180, 0.5 mm noise, 2 pictures each.

| | filled | beyond 3 uncertainties, all | in marked gaps | elsewhere |
|---|---|---|---|---|
| with an image | 87.9 % | 0.07 % | 0.07 % | 0.08 %, no combination above 1 % |
| without an image | 80.5 % | 0.30 % | 0.79 % | 0.07 %, no combination above 1 % |

Limits:

- A part wholly inside a gap (a rod, the ground behind an opening) leaves no trace in the depth. Without an image, 24 to 48 % of the filled pixels in such scenes were beyond 3 uncertainties; all were marked `assumes_continuous`. An image that shows no difference there gives the same.
- A hidden rod 6 pixels wide with a soft edge, in a textured image: at a brightness difference of 0.06 (grain 0.01) 96 % of its pixels were still filled, at 0.15 7 %, at 0.3 1 %. All were marked.
- A crease, 1.5 to 2.1 mm deep and 0.5 to 1.4 pixels wide (sigma), along a missing column: 11 to 28 % of all filled pixels were beyond 3 uncertainties. These lie in the missing column and are marked `assumes_continuous`; elsewhere at most 0.2 %.
- Beside a step with a gap at its edge, pixels stay unknown where the displacement of the image cannot be measured. If parts of the image are displaced differently, the one displacement measured is used for all.
- Shared noise is found only where most readings are there (over 60 % of a 5 x 5 window).
- An image shifted by 1, 2 or 3 pixels against the depth, with `align_px=1`: 0.1, 0.4 and 1.0 % beyond 3 uncertainties (without a mark at most 0.2 %). With `align_px` 2 and 3 for the last two: 0.2 and 0.45 %.
- Real depth images with readings hidden on purpose: 0 to 0.3 % beyond 3 uncertainties. In the cluttered Kinect images of LM-O the uncertainty is larger than needed (95 % within 1). Lengths of a part measured over 10 % of the readings were short or long by 3 to 4 mm of 55 and 8 to 25 mm of 200.
- On a 24-core desktop computer, a synthetic 1280 x 1024 sloped plane with random holes took 5.8 s at 12 % missing
  without a guide and 133 s at 95 % missing with a textured guide.

### New: labels on cans, bottles and cups opened flat from a photo

Five functions in the 3-D ledger, category `curvilinear`. They need the camera matrix and the radius. The names are provisional.

- `cylinder_from_edges`: where the axis lies, from points on the two outline edges. With `measure_pos`, build an array of
  `(edge['row'], edge['col'])` pairs for each outline. The fit rejects and counts outliers. Returns `position_sd_mm` from the
  retained edge scatter and the effect of a focal length 1 % off. The flat picture follows the label's orientation
  in the photo. Use `label_down` (rows, columns) to choose another orientation.
- `cylinder_flatten`: a flat picture with the same size in mm for every pixel, not mirrored, for the readers of text, bar codes and QR codes, for comparison
  with a good part and for measuring. Flags mark where the surface is steep or the photo is too coarse for the finest stroke (`detail_mm`).
  For code or text readers, crop to seen pixels or give a finite `fill` in the output scale, such as `fill=1.0` for white with a `uint8` or `uint16` photo.
- `surface_from_edges`: tells a cylinder from a cone (cup) by the round rim, and says `unsure` when a rim that is a little oval would look the same
  or when so little of the rim is seen that a cone of 1 degree cannot be ruled out.
- `cone_flatten`: the same for a cone; the flat picture is a sector of a ring, without stretch.
- `cylinder_stitch`: joins photos taken on a turntable into one turn and measures in pixels how far they lie apart where they overlap.
  Overlaps too narrow for that, and turns given with the opposite sign, are said in the notes. For a lying part a positive turn moves the front up.

Measured on simulated photos of a 66 mm can (blur and noise, no gloss or shadow), edges found by `measure_pos`, seen from 0 to 40 degrees above:

| task | photo as it is | flat picture |
|---|---|---|
| QR code beside the middle, 15 photos | 0 read | 15 read |
| text of 8 characters, right characters at 0 / 20 / 40 degrees | 5.2 / 0.6 / 0.0 | 8.0 / 8.0 / 8.0 |
| length round the can | 9 to 11 % short | within 0.17 % |
| largest grey difference between good parts placed a little differently | 0.80 | 0.009 |
| the same with a scratch of 0.3 x 8 mm | hidden in the above | 0.37 or more |

Common edge bias can shift the fitted axis by much more than `position_sd_mm`. Check the axis against a known dimension with your camera and edge detector.
A turn that is written down wrongly is read to 0.05 degrees up to 0.9 degrees per column (0.3 at 2 degrees per column).

Limits: a radius 1 % off makes every length 1 % off, and the photo cannot show it. With a radius of 10 mm or less in a wide photo the position is
several percent of the radius off. A cylinder whose rim is 3 % oval is not called a cone, but then
a slight cone cannot be told either; a rim more than 4 % oval can still read as a cone (it depends on which way it is longer), with a note that gives the size of the effect. A long printed line
beside the outline can be taken for the edge. Where the print in an overlap is faint or repeats, the turn is not checked, and the notes say so.

### New: how good parts vary in shape, learnt from good parts only

Five functions, category `good_shape`, numpy only. The names are provisional. Example, from pictures to a verdict: `examples/good_shape_from_pictures.py`.

- `good_shape_outline(contour, reference)`: points that correspond, from the contours of `threshold_sub_pix` or `gen_contour_region_xld`: same number, first
  point and direction. Each point is where the contour crosses the normal of the reference's point, so a notch does not shift the points after it.
- `good_shape_model(shapes)`: mean, components and spread from 10 or more good parts, outlines or 3-D point sets in correspondence.
- `good_shape_inspect(model, shape)`: `verdict` (`ok`, `unsure`, `defect`), `ok` (False for `unsure` too), where, by how much, and which kinds of change: `local`, `size` with the ratio,
  `global` (the whole part evenly stretched or sheared, with the matrix), `variation`; `kinds` names all when a dent lies in a part that has changed as a whole.
- `good_shape_calibrate(model, good_shapes)`: the false-alarm rate on other good parts, which then count for the limits.
- [`good_shape_drift(model, recent_shapes, looks=...)`](examples/good_shape_drift.py): whether a batch of corresponding shapes varies more than the good parts did.
  `looks` shares the false-alarm budget across batches.
  The chance is counted by permutation, so rare good variation is no change (0 of 48 series of 10 batches at 1 % asked).
  For part after part, give `score` to `drift_baseline` / `drift_monitor`.

**The asked false-alarm rate.** Counting N good parts supports 1 / (N + 1) and no less: 9 % with 10 parts, 4.8 % with 20, 1 % with 99. With fewer, every result says that
the rate is not promised (`false_alarm["promised"]`). Measured on other good parts, 1 % asked, drawn outlines, average of 9 to 12 models (worst model):

| noise | 10 parts | 20 | 50 | 99 |
|---|---|---|---|---|
| Gaussian | 0.7 % (3) | 0.8 % (3.5) | 0.7 % (1.5) | 0.1 % (1) |
| neighbours alike | 2.1 % (10.5) | 1.4 % (5) | 0.4 % (1) | 0.4 % (1) |
| Laplace | not measured | 1.1 % (3) | 1.0 % (2) | 0.7 % (2) |
| Student, 3 degrees of freedom | 12 % (20) | 3.2 % (7) | 1.4 % (3.5) | 1.1 % (2.5) |
| 2 % of the points with 4 times the noise | not measured | 5.5 % (18) | 0.4 % (1) | 0.6 % (1.5) |

About 5 to 10 % of the good parts are `unsure`.

Not promised, with the reason in `notes`: a part with points missing, good parts identical to the last digits, good parts set aside.
A model may be saved as JSON and loaded. 200 parts of 2000 points take about 15 to 25 s.

**What is found.** Dents called a defect / called ok, in %, 20 good parts, depth in units of the noise of one point (150 parts each):

| points wide | 2 | 3 | 4 | 6 | 8 | 12 |
|---|---|---|---|---|---|---|
| 1 | 1 / 90 | 4 / 85 | 10 / 72 | 51 / 23 | 87 / 2 | 100 / 0 |
| 3 | 4 / 82 | 21 / 49 | 59 / 18 | 97 / 0 | 100 / 0 | 100 / 0 |
| 15 | 17 / 49 | 54 / 13 | 85 / 3 | 98 / 0 | 100 / 0 | 100 / 0 |
| 31 | 46 / 25 | 79 / 1 | 93 / 0 | 99 / 0 | 100 / 0 | 100 / 0 |

A defect narrower than the distance of two points can fall between them (`n_points`).
From drawn pictures (260 px, 20 good parts, 5 models): 0.5 % of 400 good parts called a defect, 8 % `unsure`; a chip 0.5 px deep was never ok, one of 0.3 px was ok in 13 of 60,
one of 0.15 px in 45 of 60. At a sharp inner corner the spread is large and small defects are missed;
`visible_depth` says for each point how deep a defect of one point must be. No photographs were used.

**Bad parts among the good ones.** Parts that the others do not explain are named (`suspects`) and set aside; a part that passes only if they count as good is
`unsure`. With 1 or 2 bad of 20 or 40 and a dent of 8 times the noise or more, no such part was called ok (0 of 1200). With 4 times the noise the bad parts were not
noticed, and 43 to 77 % of such parts were called ok: look at the good parts first. The same holds for a new ripple around the whole outline of twice the noise (15 to 57 % ok; from 5 times on, none). In 40 sets of 20 good parts, one had a suspect; in 40 sets of 10, two.

**Correspondence.** Another first point, the other direction or a mirror image is `unsure` or `defect`, never `ok`, except where the part is symmetric; good parts that differ in it are refused.
Not noticed: good parts of a nearly round shape shifted by one or two points, which only widens the limits; `good_shape_outline` prevents it.

### New: a curved surface laid flat, and back (module `meshunfold`)

Six functions in the 3-D ledger, category `mesh_unfold`, for the inspection of curved parts as flat pictures and for cutting patterns of sheet
metal, cloth and labels. The names are provisional.

- `mesh_unfold` lays a mesh flat with as little stretch as it can. A surface that unrolls (cylinder, cone, bent sheet) keeps every length to 2e-9
  (7e-8 with 200,000 triangles);
  any other is stretched, and the result says where and by how much. Holes stay open. A flat that lies on itself or is folded is marked
  (`overlap`, `flipped`, `ok`). Noise and too coarse triangles are read off the mesh and told.
- `mesh_cut_open` cuts a tube from rim to rim first, through the vertex you want (`near`); a ring of a single row of faces too.
- `mesh_unfold_raster` makes the picture, not mirrored, with the 3-D place and the real area behind each pixel, pixels at
  the edge with the part of them that is covered; `values_per` tells values per face from values per vertex; photos go on it through
  `view_carry_to_points`. `mesh_unfold_to_3d` and `mesh_unfold_to_flat` go back and forth, `mesh_unfold_length` gives real lengths.

Measured on domes (radius 10 to 100 mm, half angle 20 to 60 degrees, 108 marks against closed forms): areas in the flat picture were up to 12.8 % off
and lengths up to 6.7 %; with the stretch taken out 0.62 % and 0.07 %. Over 288 cylinders and cones with even and uneven triangles and vertex noise up to a
tenth of an edge, the largest error without a note was 0.06 % (0.09 %
on another coarse cylinder). 194,000 triangles with noise and holes take about 10 s, 20,000 under 1 s. A result that is still moving at the last round is not called settled (`ok`, `notes`).

Which one to use:

| what you have | what to use |
|---|---|
| one photo of a can, bottle or cup, radius known, no 3-D data | `cylinder_flatten`, `cone_flatten` |
| a photo looking along the axis: a ring, a dial, a bore seen from above | `polar_unwrap` |
| a CT volume with a round part along its axis | `cylinder_unwrap` |
| a measured or designed mesh of any shape | `mesh_unfold` |

Limits: a mesh stands for the smooth surface only as well as its triangles do, and noise makes a surface longer (0.5 % and more when the scatter is a tenth
of the edge length); smooth a scan first. A strongly closed shape (more than half a ball) is stretched by tens of percent: cut it into parts.

The MCP pipeline currently rejects `mesh_unfold` and `mesh_cut_open` during validation. Call them in Python with an integer face array.

### New: slow flow along ducts and grooves (module `ductflow`)

- `duct_flow` in the drive ledger, category `duct_flow`: the flow rate for a pressure drop, or the other way round, from a picture or the outline of
  the cross-section; also velocity along the duct, wall shear, resistance per metre and the flow of each separate channel.
- The contours of `threshold_sub_pix` can be passed as they are. In the example a deposit takes 13 % of the area of a groove and 33 % of its flow.
- A body that reaches from wall to wall makes two channels, each with its own flow and Reynolds number.
- It warns when the flow is not laminar in any one of the channels, and without a density says up to which density it is.
  Pass complete outlines. A plain point array can imply a closing edge even when part of the wall is missing.
  The operator rejects contours it detects as cropped and outlines that cross, touch or extend beyond the picture.
- A channel or a wall narrower than a pixel in an outline is kept and solved on a finer grid; `max_velocity_m_s` is then the largest value of that
  grid, above the largest value of the picture. A throat too thin for the grid (0.1 pixel between two rooms) is told.

Measured against closed forms (circle, ellipse, square, slot 8:1, triangle, ring, ring off its middle; three directions): from the outline within 0.3 % from 12 pixels
length; from a grey picture through its contour within 5 % from 24 pixels, the slot
of 3 pixels at 45 degrees up to 7.6 % by where the pixels lie; the largest wall shear of round pipes and ellipses within 1 % in
any direction; from a mask up to 22 % at 48 pixels for the slot, 6 pixels wide, inside
the bound that the result gives (`wall_half_pixel_sensitivity`). Half a million fluid pixels take about 6 s. What is made with the
wetted perimeter is less exact from a mask: `poiseuille_number` was 4.7 % too high for a square of 48 pixels and 8 % for one of 14.

Limits: a straight duct, a fluid whose viscosity does not change with the flow, no inlet effects, no turbulence. Not compared with a flow meter.

### Fixed: a result table with NaN or infinity can be saved

- `save_json` refused a table that holds NaN or infinity, for example a result with parts that were not seen. It is now saved and
  `load_json` gives the same values back; in the file each is `{"$nonfinite": "nan"}` (`"inf"`, `"-inf"`).
  Such a file has envelope version 2, which 1.3.8 and older refuse to read rather than misread. Tables without NaN or infinity are written
  byte for byte as before. The `.jsonl` report of `inspect_batch` now takes such rows too. When a non-finite table contains its own
  `$nonfinite` key, envelope version 3 escapes the user mapping. Readers that only know versions 1 and 2 refuse it.

### Fixed: dense patch distances (`patchdist_fit`, `patchdist_score`)

- `patchdist_fit` and `patchdist_score` extract features incrementally and work in
  blocks. Dense global models can fit more patches within the working-memory
  limit. Fit parameters and scores agree bit for bit with the previous calculation
  in the dense-image comparisons.

### Fixed: distant coordinates, and tables read back from JSON

- Point-to-plane ICP and its gated variant fit distant clouds in local coordinates and return the transform in the original frames.
- `solve_pnp` normalizes distant object coordinates before initialization and refinement and maps the pose back to the requested origin.
- Monocular and stereo LM calibration fit boards with distant coordinate origins and return the board poses in the supplied frame.
  Both calibration and PnP measure reprojection error using the returned poses and refuse datums that round the pose beyond the projection tolerance.
- Frame layout conversion, pose trees, lookup, and hand-eye calibration accept pose and covariance arrays restored from JSON tables.
- Shape matching, model inspection, and deformable matching can reuse model tables restored from JSON.
- NCC searches can reuse model tables restored from JSON, preserving scores and candidate order.

### Fixed: fits and roughness of input that cannot be measured

- `fit_ellipse` rejects point sets with too few independent conic constraints, including repeated observations of too few distinct points.
- `profile_params` and `surface_params` raise the documented flat-input error for exactly constant heights.

### Fixed: Studio window cleanup

- An accepted close destroys the `build_window()` window and its child widgets, leaving fewer widgets to update on later
  colour scheme changes. Use `hide()` if you plan to show the same window again from Python.

### Corrected: what `soft_solid_mesh` says about repeating a mesh

- The documentation of `max_repair_s` promised the same mesh for the same call. That holds on one computer; on another one rounding can lead to another
  mesh (the volume left outside in one test was 1.36, 0.85 and 5.87 mm3 on three machines). The answers are unchanged.

## 1.3.8 — 2026-12-29

In the sections on functions that are new in 1.3.8, "before" means an earlier state during development; no released version had it.

### New: soft bodies (rubber, foam, silicone)

Five functions in the 3-D ledger, category `soft_body`. Lengths in mm, forces in N, pressures in MPa. They need scipy. The names are provisional.

- `soft_solid_mesh`: fills a closed triangle surface with tetrahedra; returns the smallest angle and the volume error. `soft_box_mesh`: the same for a box.
- `soft_material`: linear, neo-Hookean or Mooney-Rivlin constants. The source of the numbers is required.
- `soft_equilibrium`: shape, stress and forces under supports, loads, weight and contact with a rigid plane, sphere or cylinder with friction.
  Works up to Poisson's ratio 0.5. Every result has the force imbalance, the overlap and the friction beyond its limit.
- `soft_grip`: a soft object between two parallel fingers: force against squeeze, contact area, and the least force that does not drop it.

Measured against closed formulas:

| case | difference |
|---|---|
| stretched or pressed rubber cube, force | below 1e-9 |
| twisted cylinder, 330 nodes, torque | 0.06 % |
| block on a slope, friction 0.4: angle at which it starts to slide (21.80 degrees) | held at 21.78, refused at 21.82 |
| ball on a plate (Hertz), 5 edges per contact radius: largest pressure / pressure curve | up to 0.8 % / 4 to 5 % |
| the same with 3 edges per contact radius | 7.5 % / 14 % |
| pushed sideways (Cattaneo-Mindlin): radius that sticks / friction curve | 0.4 to 10 % / 9 to 17 % |
| the same: sideways movement | 22 to 28 % larger than the formula, because the ball is not endless: a second, independent calculation gives the same and reaches the formula for small contacts |

Limits: a 30 mm ball of 646 nodes squeezed by 6 mm takes 54 s on three CPU cores and overlaps the fingers by up to 0.14 mm (2.3 % of the squeeze).
At most 30,000 nodes. No contact of a body with itself or with another soft body. Long thin bodies are slow.
An unstable shape, a mesh that is too coarse, or a body that slips out is refused with the reason.

A contact between the nodes, on an edge or on a corner is held by single points. In 600 random poses of a ball, a cylinder or a plate against a box, a plate and a
plate with a hole, on very coarse meshes, no answer had overlap without force (0 of 580, below 0.52 % at 95 %; 20 were refused). The force of such points depends
on the edge length and is mostly too large: it is returned as `point_n` with `resolved` = `False`, and `soft_grip` does not count it.

`soft_solid_mesh` measures how much of the solid lies outside the surface (`outside_mm3`) or is missing (`missing_mm3`), makes the mesh again with shorter edges there
for about 10 s (`max_repair_s`), and warns about the rest. A 12 mm box with a 5 mm void: 9.39 mm3 in the void become 0.83 with 2.1 mm edges and 2.75 become 1.26 with
1.6 mm; at 1.1 mm the 1.69 mm3 stay, also with 60 s. A 1 mm slot with 3 mm edges keeps 13.5 mm3 of its 42 mm3 filled. Sharp edges of holes are not forced into the mesh.

Accelerations below 100 mm/s2 are computed as given; only 9.7 to 9.9 is refused as the earth's value in m/s2.

### New: cables, hoses and strings

Three more functions in `soft_body`. The names are provisional.

- `cable_properties`: stiffness and weight from thickness and material, or from measured values. The source is required.
- `cable_shape`: the resting shape of a cable held at some places: bend radius, sag, slack, tension, holding forces, and contact with a floor, a desk edge or a
  drum. It always says whether changed starting shapes came to rest in another shape.
- `cable_stiffness_from_shape`: bending stiffness or tension from the line a camera sees. A shape alone gives ratios only, so the mass or the stiffness must
  be known. Where the shape does not decide a value, or something else shapes the line, the value is `None` and the reason is given.

| case | difference |
|---|---|
| large bending, buckling, twisted ring and two-point bend against formulas, 80 to 192 pieces | up to 0.1 % |
| cable that lies on a desk and hangs 60 mm over the edge: drop | 0.08 % |
| steel strip measured by Belendez et al., stiffness from one load, the other six loads | up to 1.6 % |
| stiffness back from a drawn picture of a 300 mm cable, 0.4 mm per pixel | 0.3 % |

Limits: no friction on the surfaces, no contact of a cable with itself, no sliding strands. Not compared with a real cable: we found no public data with both shape
and stiffness. A stiffness is given as a 95 % range; a single value only after you
state that nothing else hangs on the piece and that it is straight by itself (`checked_plain=True`). When a plain cable does not fit the
line but one with a hidden weight or a natural curve does, neither is given and the answer says what to take off or check. With points too noisy to tell, a hidden
weight above about a third of the cable's own can still make the range wrong; the answer says so with every such range. Errors of the points that go together over
many neighbours look like a hidden weight: state them as `noise_mm`. A cable twisted so far that it would lose full turns by passing through itself is refused, and
the same direction one full turn apart is offered when that one rests.

### Learning to tell good parts from bad ones, with the errors to expect

- `object_learn(table, good, bad)` learns from both kinds of samples: discriminant analysis with shrunk covariances (`method="normal"`), or a logistic
  regression that keeps only the items it needs (`method="few"`). All settings and the limit are chosen inside the samples; the errors told are from parts
  that were held back from every choice, with their width. `object_judge(model, table)` answers `good`, `bad` or `unknown`: a part with a missing value, or
  unlike all samples (also in an item the model does not use), is unknown with the reason (`why`) and does not pass. Samples far from their kind are named. The names are provisional.
- It warns when the good parts can be told apart by when they were pictured: the model may then have learned the light instead of the fault. The errors
  without grey and colour items stand beside it.
- `part=` keeps pictures of the same part together in the trials. `object_judge` tells when a whole table is shifted against the samples.
- With good parts only, `mt_space` and `mt_limit` stay the way. When to use which, with results on 13 tables of real parts: `docs/OBJECT_FEATURES.md`,
  "Learning from good and bad samples". Example: `examples/learn_good_bad.py`.
- With `part=`, all rates and limits in `held_back` count each part once, with the share of its pictures judged wrong. Ten bad parts with 20 pictures
  each and no miss: at most 25.9 %. `good_parts` and `bad_parts` say how many there were. The look for a change with time counts parts as well.
- `error` is the mean of the shares of all good and all bad parts, whatever the sizes of the folds. A yes-no item that is the same in all good and
  different in all bad samples can be learned.

### Added

- `solid_angle_light`: the new key `part_projected_solid_angle_sr`, π sin²α cos(tilt), is what the part receives per unit radiance, as in `irradiance_map`.
  `projected_solid_angle_sr` stays the value for a surface that faces the light.
- Files from a build of 2026-12-27 were opened in Word and PowerPoint and looked right. Later corrections to the formulas were checked by program only. Not yet tried: pasting into Word, and a real TeX.
- The glyphs come from STIX Two Math (SIL Open Font License 1.1).
- **The arm and its cell in the public forms that MoveIt reads** (new module `armmoveit`, provisional names). Data only, no ROS needed.
  - `arm_urdf_write`: URDF with the thick rods as shapes, and an SRDF with the group and the pairs not to be compared. Read again, the same
    joint angles give the same tip.
  - `arm_scene_write`, `arm_scene_read`: things around the arm, held parts with what they may touch, allowed pairs and joint values as the fields
    of a `PlanningScene` message. What the form cannot say is in `notes`, what was not understood in `unread`; what could be read in two ways
    ("false" as text, names that are there twice, a pose with other fields) is refused. Names of a file are kept.
  - `arm_srdf_read`: groups, named positions, end effectors, pairs that are not compared.
  - The tool and its mount are written as shapes of the link `tip`, as thick as `tool_radius_m` (5 mm if not given). Links that are no neighbours
    but share a joint or overlap in every position are not compared there, and `notes` names them. For an arm that was read from a file,
    `arm_scene_write` names the tool and the hand in `notes`: that file does not have them.
  - Example: `examples/arm_to_moveit.py`.
- `arm_from_urdf` names every element and attribute that it does not use (`unread`) and warns when lengths or angles look like mm or degrees
  (`suspect`). It also returns `base_link`, `tip_link` and `link_names`, and refuses names and elements that are there twice.
- **Formulas (provisional: names and arguments may change).** `formula` typesets a part of LaTeX without TeX and without a font to install.
  - `formula_image`, `formula_svg`, `formula_mathml`: a picture with a transparent ground, outlines, MathML.
  - `formula_values`: the formula, the formula with the measured numbers, and the answer with unit and error. The answer comes from the values before
    rounding; `±` appears only when an error was given. Units of the values are converted (`550 nm` in, `µm` out); a sum of metres and seconds or an
    unknown unit is refused. A formula that can be read in two ways, such as `\sin(x)^2`, has no value; the message shows the two ways to write it.
    The argument of a function without brackets is the product up to the next sign, bracket or function (`\sin 2x \cos y` is sin(2x) cos(y)), in the value, in MathML
    and in Word and PowerPoint alike. `1\,000` is 1000; numbers beside each other that are not groups of three digits are refused. Whole numbers and
    decimals in a formula are exact until a root, a function or a measured decimal number joins them. Braces are not drawn, so `5{-3}` is 2 and `6/{1+2}` is refused.
    Where `|x|`, `\min` or `\max` has a corner within the errors, the error is an upper estimate and `notes` says so; when the errors cancel to first order, `notes` says that too.
    With the unit `%`, only a 100 that multiplies the formula is refused; `\frac{30}{100}` is 30%. A `multline` in a `.tex` file is one formula.
    Checked with random formulas read by a separate parser: value, formula with numbers, MathML and the Word and PowerPoint equations gave the same number (Word and PowerPoint were not started).
  - `annotate_formula`, `annotate_formula_layout`: a formula on a picture.
  - `result_latex`: fitted lines, circles, planes, polynomials, matrices, poses, metrology results and tables of features as LaTeX.
  - `write_formula_docx`, `write_formula_pptx`, `write_formula_html`: files with equations that can be edited.
  - A window: `fullseye.show(r"E = mc^2", kind="formula")`, `fullseye show "E = mc^2" --kind formula`, and the MCP tool `fullseye_show`.
  - Help pages typeset `$$...$$`; 85 operations (optics, sensors, lighting, statistics, uncertainty, fits, distances, image quality, shape features) have their formula, some of them several (`formula.op_formula`), and a test compares each with what the operation returns. Where an operation computes something else than the textbook form, the page shows both.
    The arguments of a call select the formula: `op_formula("fresnel_dielectric", {"polarization": "s"})`; without them every branch is listed. A formula that
    holds only for some arguments says so on the line below it, in the window, in LaTeX, in reports and over MCP. The test compares each formula at the
    defaults of the operation, too.
- **Which poses can the arm take up** (new module `armreach`, provisional name).
  - `arm_reach`: many wanted poses (places to grip, for example) in one table: reachable or why not, nearness to a singular
    position, room to the ends of the joint ranges, gaps to the floor, a sheet and the arm itself. Conditions as in
    `object_select`: `"gap_m > 0.02 and margin_deg > 10 then top(score, 5)"`. The condition is asked of every answer of a pose
    (elbow up, elbow down), not only of the first one. The numbers of the poses stay, and what was not looked at is said.
  - `arm_clearance` and `arm_reach` take `things=`: boxes, planes, clouds of points and triangles around the arm (new module
    `armcell`). The gaps are exact for boxes, planes and triangles; a rod wholly inside a closed surface counts as inside. What a
    cloud or an open surface does not tell is in `notes`, pairs that may touch are named in `leave_out`.
  - `arm_with_rods`: a gripper or a carried part as thick rods that move with the tip. Put the tool on first (`arm_with_tool`).
  - Things much larger or further away than the arm are named in `notes`: most likely they are in mm.
  - A name changes no gap: `arm_clearance`, `arm_motion_clearance`, `arm_free_path` and `arm_reach` know the parts by their place in the arm. The
    rods of a held part `bar` are listed as `bar 0`, `bar 1` ..., as `bar 0 (held)` where another part has that name. A name in `mounted`,
    `leave_out`, `leaving` or `touch` that means the tool and a part of the body too is refused.
  - `arm_reach` sorts whole numbers in `values` (times in ns, for example) as whole numbers, also above 2**53 and with gaps.
    Conditions do too: `top(rank, 1)`, `rank > ...` and `near(...)` compare whole numbers exactly beyond 64 bits, among fractions, and
    against a fraction (all users of `object_select`'s conditions; 9000 answers on ordinary tables are unchanged). A missing value goes
    after an infinite one.
  - `arm_attach`: the arm holds a part, given as a box, points or triangles; it is enclosed by rods, never taken too small, and
    `oversize_m` says how much larger they are. `slip_m` and `slip_deg` leave room for a part that sits a little off its place: a long
    one needs more. `arm_grasp` and `arm_release` turn a thing in the cell into a part of the arm and back. Weight is not looked at.
    A tool that is put on while the arm holds something does not move the part.
  - A tool that starts beside the flange (`offset_m`) is compared with all things, and along a motion, from its true start;
    `tool mount`, the piece that holds it, can be named in `touch` and `leave_out` like any other part.
  - `arm_motion_clearance` (new module `armplan`): the smallest gap along a whole motion and a value it cannot fall below, also
    between the rows: what the parts can still move between two places that were asked is taken off.
    `leaving=` names pairs that touch at the start, a box and what it lies on: they are compared from the place where they have come
    apart, and the answer says where that was and whether they were pressed closer before.
    A pair that never comes apart makes `complete` False. One that is pushed in while it touches makes `gap_m` and `proved_m` negative, also a pen
    that starts with its point on the surface: the depth of the middle line counts. `pressed_capped` says that the depth is only the least
    it can be, `slid_m` how far a pair moved while it stayed in touch; further than a
    straight lift needs is not judged, `complete` is then False.
  - `arm_gripper_clearance`: the same for fingers that open or close while the arm stands still.
  - `arm_free_path`: joint values from where the arm stands to a goal, or the cheapest of several, round the things in the way.
    What is found holds between the rows too; `not_found` is no proof that there is none. The same `seed` gives the same path.
    `max_rows` limits the search, `max_s` is a safety net; `why` says which of them stopped it. An arm that stands too near to
    something may leave it, but only away from it: `start_gap_m`, `clear_from`. An end that just has the clearance is accepted; the path is then
    shown to 0.02 mm, and a note says so.
  - Example: `examples/arm_picks_box.py`, a UR5e with a Robotiq 2F-85 takes one box out of a jumble and carries it
    over a wall into a tray; `examples/arm_carries_bar.py`, a 300 mm bar goes through a gate narrower than it is long.

### Defaults that changed since 1.3.7

Whoever uses one of these gets another answer from the same call. Details are below the table or in the section of the function.

| function | what is different now |
|---|---|
| `apply_bead_inspection_model` | gaps and a bead beside the path are defects; `ok` is False when it cannot tell (`verdict` `"unsure"`), also where the bead cannot be read |
| `create_variation_model`, `varmodel_fit` | equal samples have spread 0; `varmodel_fit(spread="std")` refuses them |
| `compare_variation_model`, `compare_ext_variation_model` | the masks are the same; a warning says when the band is so wide that no defect, or hardly one, can be flagged |
| `varmodel_score(align="translate")` | the whole overlap is scored; a ValueError when nothing can be |
| `apply_texture_inspection_model` | a pixel that cannot be read is a defect, not clean |
| `sk_sauvola` | `b` above 0.5 widens the window |
| `spc_capability` | equal readings are refused, or give a Ppk of None |
| `optimize_pose_graph`, `pose_graph_residuals`, `mean_edge_error`, `fit_cone`, `camera_calibration_lm`, `stereo_calibration_lm` | only with the compiled core: the last digits |

- `sk_sauvola`: `b` was unused; above 0.5 it now widens the window of `a` by `1 + 12 (b - 0.5)`, odd, up to 105 px. **Whoever
  passed `b` above 0.5 gets another answer**, and on a picture whose shorter side is below the window a ValueError with the
  sizes (`a = 1, b = 1` needs 105 px). At or below 0.5, the default included, the answer is the same to the last bit. A
  drawn page with strokes 2 to 18 px thick, ink F score at `a = 1`: 91.0 with 15 px, 99.9 with `b` 0.6, 0.75 and 1 (33, 61,
  105 px), pixel for pixel what `threshold_sauvola` of scikit-image gives with that window.
- `apply_bead_inspection_model`: the bead is now read across the path at every pixel. **Gaps from 2 px (with `thresh` halfway
  between bead and ground), gaps between sparse path points and a bead beside the path are now defects**; before, a 4 px gap
  in a 6 px bead passed. Between path points the line is straight, so a curved bead given by a few far points may now read
  as missing (`notes` says so). A path without points is a ValueError; it answered "ok".
- `apply_bead_inspection_model` now also returns `verdict` (`"ok"`, `"defect"`, `"unsure"`), and **`ok` is False when bead and
  ground cannot be told apart** at some point; `unsure` lists those points with the reason, `notes` says what to do. Before,
  a 12 px gap in light rising by 0.5 or 0.8 across the image passed (24 of 24 drawn beads, `thresh` 0.3); none does now.
  The cost: good beads are now unsure, 24 of 24, when the light clips the image at 1 (rise 0.8), and whenever the ground is
  above `thresh` along the whole path (a 0..255 image with `thresh` 0.3, for example). In unclipped light rising by 0.3,
  0.5 or 0.8, 0 of 24 good beads are unsure, because each point is compared with the ground right beside it.
- `apply_bead_inspection_model` with `width_tol`: **where the bead runs into the border of the image or into unreadable pixels, the
  width is not measurable and the point is `unsure`**. When the part in view is too wide already it is still `wide`. Good beads without ground in
  view on both sides are now `unsure` too. Unreadable pixels (NaN, infinite) where the bead has to be are `unsure`, with or
  without `width_tol`; they were `missing`. The new key `num_unmeasured` counts the points that were not decided or whose
  width was not measured.
- `varmodel_score` with `align="translate"`: **every pixel in the overlap of image and model is scored.** Before, the largest
  shift was cut off on all four sides, so a mask near the border lost its pixels and a real defect there came back as 0
  flags. Registered images now have more `n_valid`; `varmodel_fit` and `varmodel_calibrate` count the same way. The new key
  `n_unseen` is the number of pixels asked for but not scored. **When no pixel asked for can be scored it is a ValueError**
  (it was 0 flags with p = 1), and a mask that is partly not scored gives a RuntimeWarning.
- `apply_bead_inspection_model`: a second bead or a drop beside the path is now named in `notes` as such, apart from uneven
  light, and returned in `beside_share` (share of the ground 1 to 2 widths from the path) and `beside` (each piece with its kind,
  place and area). **It still does not change `ok`: outside the bead's width nothing is judged unless `beside_tol` is given.** Then
  a piece with a clear edge is an `extra` defect; a gradual one, or ground out of view, is `unsure`. Without `beside_tol` the
  verdicts, defects and unsure points are the same (3,400 random calls). The edge of a shadow also looks like a piece.
- `create_variation_model`, `varmodel_fit`: a pixel with the same value in every good image has spread exactly 0. Values such as
  0.1 gave 1e-17 from the rounding of their mean, so `varmodel_fit(spread="std")` built a model where it should refuse (now a
  ValueError that asks for `spread_floor`), and `create_variation_model` did not warn. Other pixels keep their spread to the last bit.
- `apply_texture_inspection_model`: a pixel that is NaN or infinite, or has one in its window, is True in `defects` and NaN in
  `anomaly_map`; `num_unseen` and a RuntimeWarning give the number. Before, one such pixel turned the map to NaN far around it and
  all of that came back clean. `create_texture_inspection_model` refuses a reference image with such pixels.

### Sessile drops: contact angle and surface tension from the outline (`dropshape`)

- `drop_profile`, `drop_shape_fit`, `drop_contact_angles`, `drop_baseline_detect`, for wettability checks before bonding and
  coating. The outline agrees with the numbers printed by Bashforth and Adams (1883) to their last digit but one and with a
  second formulation (the angle as the variable, the volume from the balance of forces) to 1e-8 from 0.01 to 200 uL.
- On 198 drawn pictures by other authors with known angles (Zenodo 24686695; 150 to 500 px wide drops, 20 to 155 degrees, the
  baseline from the edge of the stage): `drop_shape_fit` within 0.7 degrees, median at most 0.23; at 170 degrees up to 2.4. `drop_contact_angles`: 2.2 degrees up to
  155 degrees, 5.8 at 170.
- On 58 photographs with an instrument's own angles (Zenodo 24289314, needle in the drop, read from the reflection with
  `drop_contact_angles` over 80 px): single sides differ by 3.7 degrees in the median, up to 17; the means of the 19 pairs of
  liquid and surface by 2.2 degrees on average, from 24 to 107 degrees.
- A shape that is no axisymmetric drop is said with a warning (ellipses came out up to 28 degrees wrong), an outline that runs
  on along a dark stage is refused.

### Background-oriented schlieren (`bos`) and liquid in a vessel (`liquidvessel`)

- `bos_synth`, `bos_measure`, `bos_density_from_temperature`: the shift of a background seen through air of uneven density, and
  the density back from the shift. `shift_response` tells how much of a known shift the pattern and the method read back, with
  a warning when it is off: a pattern of 1 to 2 px reads up to 43 % too small with optical flow (Lucas-Kanade). The method
  `"hs"` gives the same answer for pictures of 0..1 and 0..255 (within `bos_measure`). 30 K over room air, 0.12 px largest shift: the dip of -0.1118 kg/m^3 is measured back within
  2 % with optical flow and within 15 % with PIV (16 px windows smooth it).
  A background of stripes shows a shift across them only: `unseen_share` and `unseen_direction_deg` say where and which way, with a warning, and the
  density is worked out from the direction that is seen and still air at the edge. Of 200 dips in front of stripes 194 are read within 25 %
  (`"lk"`, no noise; 54 with noise of 10 % of the contrast).
- `tank_drain`, `pour_from_tilt`, `slosh_modes`, `slosh_period_fit`: a vessel given as a table drains exactly (300 random ones: times and levels
  within 1e-11), one given as a function to about 1e-9; the poured volume to
  4e-9, the zeros of J_m' to 1e-10 up to the 100th.

### Smoke, gas and mist in a flow (`scalartransport`)

- `scalar_transport_2d`, `scalar_transport_3d`: a concentration carried by a given flow and spread by diffusion, with sources and
  closed or open borders; `gaussian_puff`: the exact answer for a released amount. Checked against closed forms (diagonal flow,
  a flow with divergence, a point leak in wind: within 2 % at 3 m), and random walkers in a shear flow and a vortex (spread
  within 0.6 %; 3.3 % in the small mixed term of the vortex). What leaves equals what is lost to rounding.
- Smoke only a few cells wide is smeared by the grid: a puff 1.6 cells wide (sigma) came out 28 % too low. The answer tells it as
  `peak_loss_estimate`, with a warning above 10 %. Warnings also for a flow into a closed wall, for smoke an open border holds
  back, and for a flow that is not free of divergence. Example: `examples/gas_leak_ventilation.py`.

### Colour from a spectrum

- The note of the default D65 curve gives its chromaticity and the colour differences against the CIE table.

### Bead inspection: the conditions under which a defect goes unseen are named

- `apply_bead_inspection_model` now returns `notes` and `checked`. On synthetic beads with known defects
  (6 px wide, `tol` 0.3) it answered "ok" for: any gap when the path is given by its corners only (only the
  points are checked; a 12 px gap between two points passes), a gap shorter than `width + 2 tol` (4 px
  passes, 6 px is found), a gap where the ground near the path is above `thresh` (a lighting slope of 0.3
  across the image hides a 12 px gap), a dark bead on a light ground (the ground is taken as bead), and a
  bead narrowed to 0.5 px or widened 3 times. Each of these, except the last, now has a line in `notes`
  (path points more than 1 px apart; the shortest gap that can be seen; the share of the ground near the
  path that is on the bead side of `thresh`; the width not measured).
- New keywords: `polarity="dark"` for a dark bead, and `width_tol` to measure the width across the path
  and report `narrow` and `wide` points (with `width_px`; a 2 px stretch of a 6 px bead measures 2.00 px
  with `thresh` halfway between bead and ground).
- The defects found by default are the same as before (checked on 10 cases against the old code).

### Bead inspection: gaps are found from the bead's cross-section (default answers change)

- `apply_bead_inspection_model` now fills the path in to every pixel and reads the bead across the path at
  each point, instead of measuring the distance from the given points to the thresholded bead. A point is
  `missing` when no bead reaches within `width/2 + tol` of it, and the new type `offset` (with `offset_px`,
  positive to the left of the path direction) when the point lies more than `tol` outside the bead.
- Before and after, synthetic 6 px bead, `tol` 0.3, path along every pixel / by its two end points:
  gap 1, 2 and 4 px: ok / ok before, found / found now; gap 12 px: found / ok before, found / found now;
  bead beside the path by 4 px: ok before, `offset` now (by 7 px: `missing` both); bead ending 5 px short of
  the path's end: ok before, found now; a crossing bead over a 10 px gap: ok before, found now. A good bead
  passes both ways. Defect lists are longer (one entry per pixel of the path).
- A gap on ground lit above `thresh` gives the verdict `unsure` (a `thresh` above the lit ground finds it).

### Variation model: the cases that flag the whole image are warned about

- Measured on a synthetic part (noise 0.01, 20 runs each), `compare_variation_model` at `k = 3` flags
  16.7 / 2.36 / 0.68 % of the pixels of a good part with 3 / 10 / 30 good images, where 3 sigma means 0.27 %
  (the spread of few images comes out small); every good image has flagged pixels; a part 10 % brighter has
  64 % of its pixels flagged; a model from images without noise flags all of a noisy good part.
- `create_variation_model` now also returns `n` and warns (RuntimeWarning) when more than 1 % of the pixels
  do not vary across the good images. `compare_variation_model` and `compare_ext_variation_model` warn when
  the image is more than 3 % brighter or darker than the model overall, or when more than 10 % of the pixels
  are flagged. The docstrings give the numbers above and say to decide on the size of the flagged blobs,
  not on any flagged pixel. The masks are the same as before.
- `compare_variation_model`, `compare_ext_variation_model`: the warning "no defect can be flagged" comes only where the band
  covers the whole range of brightness, black to full (the range of an integer photo's type; 0..1, 0..255 and so on for
  floats). Of 2,000 random models it was given for all 541 blind ones and
  for none of the 1,459 that can flag something. The masks are the same.

### Variation model: `widen=True` keeps the false rate of k with few good images

- `compare_variation_model` and `compare_ext_variation_model` take `widen=True`: for a model that records how many good images
  it was made from (`n`, from `create_variation_model`), the band becomes the prediction interval, `t_{n-1}` quantile x
  sqrt(1 + 1/n) on the sample standard deviation, at the two-sided false rate of `k` standard deviations of a known normal
  spread. At `k = 3` it is 27.2 / 4.53 / 3.39 times the stored standard deviation for 3 / 10 / 30 images. Good parts with
  normal noise are then flagged at 0.27 % of the pixels instead of 16.8 / 2.4 / 0.7 %.
- **The default stays `k` std, with the same masks as before**, because the wider band misses real defects (next section). With
  fewer than 10 good images the default now gives a RuntimeWarning.

### Print verification: `do_ocv_simple` compares a character with `create_ocv_proj`

- `do_ocv_simple(pattern, model, polarity=...)` answers `ok`, `defect` or `unsure` with the quality, the measure that decided and
  all measures: skeleton distance over the noise floor of the same print, amount of ink, overlap, largest missing or extra piece,
  edge blur, contrast, ink in another place, ink out of reach. The model of `create_ocv_proj` now also keeps its training images; `mean` and `std` are as before.
- Share answered ok, 14 drawn characters about 70 px high, 1 / 5 training images (840 good prints, 210 of each defect): good
  prints 97.3 / 100 %, the others `unsure`, none `defect`; another character, a missing square of 20 % of the height, strokes 2 px
  thinner or 3 px thicker, contrast 0.6 and below, six specks of 4 px, no ink 0 % (95 % upper limit 1.4 %). **Not reliably seen**:
  a missing square of 10 % (1.0 / 8.6 %), strokes 1 px thinner (49.5 / 69.5 %), 1 px thicker (58.1 / 89.5 %) or 2 px thicker
  (0.5 / 7.1 %), blur of 1 px (31.4 / 98.1 %) or 2 px (0 / 10.5 %).
- `do_ocv_simple` also compares two things for ink in the wrong place. `apart`: **a little ink in another place, such as the dot of a dotted 0, the foot of
  a 1 or the bar of a G, makes the character `unsure` or `defect`**. `outside`: ink too far from
  the character to be compared with it is `unsure`. Look-alike characters in 12 fonts, 70 px high: 14 of 736
  wrong ones are `ok` (1.9 %; 95 % upper limit 3.0 %); right ones `ok` 1,277 of 1,328.
  The 14 are pairs that the font draws nearly alike (I and l in Arial and Calibri, 0 and O in Georgia, l and 1 in Times).
- On photographs of real prints: good label digits are ok, other digits are not; good dot-matrix characters come out unsure as
  often as ok, and a worn digit with thin white streaks and a partly faded one passed as ok.
- `apply_bead_inspection_model` on two photographs of sound welds answers `defect`: the welds are hardly brighter than the metal.
  It is for beads that differ from the ground in brightness.

### Bead inspection and variation model: checked again on other drawings and on photographs

- Bead, drawn another way (straight, slanted, arc and S; noise to 0.2, blur 1 px, uneven light 0.3; `thresh` 0.5, path
  every pixel): good beads flagged 0 % before, 0 to 4 % now (4 % at noise 0.2 with the path 1 px off); 2 px gaps found 0 %
  before, 96 to 100 % now; 4 px gaps 0 and 100 %; a bead beside the path by 4 px 0 and 100 %. **A 1 px gap is not reliably
  found**: 100 % when sharp and free of noise, about 80 to 90 % with noise, 12 to 25 % in uneven light, 0 % with 1 px
  blur, and at most a quarter at the default `thresh` 0.3.
- `width_tol` called good beads "wide" on a path in whole pixels (up to 9 points of an arc at `width_tol=1`), next to a
  right-angled corner and at repeated points. The direction is now taken over one bead width, repeated points are dropped, and
  next to a sharp corner the width is not judged (`notes` gives the number of points).
- `widen=True` with few images or a large `k` (2 images at `k = 3`, 3 at `k = 5`, 10 at `k = 10`) gives a band wider than the whole
  brightness, and a hole through the part passes: both compare functions warn, and also when the band is more than 3 times
  `k` std (4 images or fewer at `k = 3`). `python -OO` imports the module.
- Photographs with real defects (VisA: pcb1, pcb4, cashew; a sixth of the size, shifted into place, 60 defective and 40 good
  each, `k = 3`; lowest to highest of the three products, in %):

  | good images | flagged on good parts, default / `widen=True` | defects covered to a fifth | defective parts missed (no blob of 20 px) |
  |---|---|---|---|
  | 3 | 16 to 29 / 0.3 to 2.3 | 77 to 98 / 1 to 42 | 0 / 0 to 79 |
  | 10 | 2.9 to 15 / 0.7 to 9.0 | 58 to 87 / 34 to 84 | 0 / 0 to 16 |
  | 30 | 1.2 to 13 / 0.7 to 11 | 57 to 86 / 50 to 84 | 0 to 7 / 0 to 16 |

- With `widen=True`, noise with heavy tails keeps more false pixels than `k` says (Laplace and t with 4 degrees of freedom: 1.5 % with 30 images,
  where 0.27 % is meant).

### Industrial surfaces and their defects, grown from how they are made (`surfacegrow`)

- `grow_surface`: a surface from a recipe, a list of steps that can be saved as JSON: polish, hairline, turning, milling, shot
  blast, rolled, cast, weld, knurl, paint, and the defects scratch, dent, crack, rust and peel. Gives the height in µm, colour,
  roughness, and for each defect its mask, length, width and depth. `surface_parts` and `surface_recipes` list what there is;
  a kind of your own is a list of parts. `surface_image` lights the surface from a chosen side.
  - A dent keeps the marks under it (squashed by `flatten`, default 0.5, at the bottom), bends smoothly at its
    edge and rises a little there (`rim`, default 0.1 of the depth); a spread patch, rust and a peeled coating
    have an edge that is a smoothstep 2 px wide; one chip scratch per cutting step by default, 2 µm wide and a
    tenth of the crest height deep (was 3, deeper).
- Checked: the turned profile equals the lowest of the tool circles (crest `r - sqrt(r^2 - f^2/4)`), the shot coverage is the one
  asked up to the edges, the waviness has the Sq and the slope of the spectrum asked. The look is a model: against measured
  steel and aluminium samples the hairline is too steep and too even across wavelengths. Example: `examples/surface_with_defects.py`.

### Shallow water over a bed (`shallowwater`)

- `shallow_water_2d`: spills, dam breaks and sloshing over any bed, dry ground included; `thacker_bowl`: an exact answer with a
  moving shoreline. Checked against the dam break on dry and wet beds (depth within 0.5 % at 200 cells, the same at 45 degrees),
  steady flow over a hump (0.04 %) and a step (0.9 % at the step), and still water over steps and walls (1e-15 m/s).
- Told with a number and a warning where the equations are not true: waves short against the depth (`short_wave_error`), a bed
  steeper than 1 : 3 under moving water (`steep_share`), and waves that meet an open border at an angle (`open_border_echo`;
  16 % of the wave comes back at 45 degrees). No friction, viscosity or surface tension. Example: `examples/tank_spill_bund.py`.

### The colour of the light, and white balance from a grey card (`colorconstancy`)

- `illuminant_estimate`, `white_balance`: the light's colour from a grey card (0.03 degrees against a spectral calculation of
  its own with the CIE observer), or without one from four assumptions about the scene. `card_value=` also takes a change of the
  exposure out.
- For a pass / fail on colour the result says itself whether it is fit (`for_pass_fail`), and `white_balance` warns when it is
  not: without a card, when the card does not see one light all over, when a channel is clipped below 1, when 12-bit data sits in
  a 16-bit image. `not_checked` lists what the image cannot show. Mixed light that several cards show is refused; without cards it
  is only a warning, for 6 to 30 of 120 photographs under one light looked mixed too (Cube++, CC BY 4.0).
- The card itself is checked for a second light in a pattern as fine as the shadows of slats, for a channel that stops at one
  value below full scale, and for being too dark to read; a black card among several no longer hides that the others disagree,
  in any order of the labels. On 600 drawn pictures each: a low cap passed without a word 0 times, fine shadows 9 times (each time
  the light was right to 0.1 degrees); a good card in plain noise was turned down 0 times, after a JPEG 26, after strong noise
  reduction 83 (its coloured blotches look like a second light).
- `full_scale=` says which value stands for 1: 4095 for 12-bit data in a 16-bit image, 65535 for a 16-bit picture that is only
  dark. Without it such an sRGB picture is not fit for a pass / fail, as the values do not tell the two apart; a linear one is.
- **A card does not undo another type of lamp.** 42 surfaces with measured reflectances, perfectly corrected by the card, still
  differ from daylight by Delta E 2000 0.9 (D50), 1.7 (white LED), 5.6 (fluorescent FL2) and 5.7 (incandescent) in the median. Of
  120 parts judged with a limit of 3, 114 kept their verdict under D50, 46 under incandescent light; compared with a good part
  under the same light, 119 and 108. `examples/color_inspection_under_changing_light.py` shows how.
- `awb_gains`, `color_correction_matrix` and `illuminant_from_dichromatic_planes` say white balance and colour constancy in their
  text and point there; they compute what they did.
- **Clipped parts are said.** A well read light does not bring back a colour that was cut off: the result counts and places the
  pixels clipped in the picture and those that go above 1 (`clipped`), `white_balance` warns above 0.1 % of the pixels, and
  `return_info=True` gives their mask.
  Below full scale a pile at the largest value counts as clipped when other pixels come up close to it or another channel stops at the
  same value; else it may be one even surface, is not counted, and `not_checked` names the value and the number of pixels.

### Drift of an inspection run at a fixed threshold (new module `inspectdrift`)

- New module `inspectdrift` (numpy only). `drift_baseline` learns a period accepted as good
  (the score, and streams such as brightness or focus); `drift_monitor` says `stable` / `drifting` / `stop` per part,
  since when, in which stream, what the threshold now does, the cause where it can be told, and an audit line;
  `drift_audit_check` checks a log of such lines.
  - The false alarms are asked for as an interval: `false_alarm_every=100000` parts by default, shared among all that
    is watched (level and spread of each stream, the reject rate, a frozen signal). Scores need not be normal: they
    are followed as normal scores of their ranks, with limits simulated from the baseline itself.
  - Measured on lines that did not change (baseline 500 and 2000, 60 runs of 20 000 parts each): 55 in 13.9 million parts for
    independent scores (normal, heavy-tailed, skewed, 40 % and 70 % exactly 0, 2 % defects); autocorrelation 0.5:
    11 in 2.3 million parts; 0.8: 15 in 2.3 million parts; 0.95: 56 in 1.7 million parts (the baseline's `notes` say it is less sure).
  - A day's swing or shift change that the baseline does not contain whole stops the line; learn whole cycles.
  - Steps at autocorrelation 0 are stopped after a median of 364 (0.5 sigma), 29 (1 sigma) and 7 parts (2 sigma), at
    0.5 after 229 (1 sigma) and 17 (2 sigma). A drift of 0.1 sigma per 1000 parts takes about 4200 parts, with
    `lam=0.02` about 2400. The start is right for a step and late for a slow drift.
  - Scores of independent sign whose size comes in calm and restless stretches: 225 stops in 2.4 million unchanged
    parts at one asked in 10 000 (240 allowed; 17 226 before this was simulated). `lam` near 1 leaves the EWMA without
    memory: it cannot stop at a rare interval then, and `notes` says so.
  - The cause is `imaging` or `parts` only with golden shots that carry the score, are precise enough and, for `parts`,
    reach near the threshold: shoot a usual part and one near the threshold (`golden={"score": 2-D, one row per part}`).
    Otherwise `unknown`. In simulated changes of one known cause, the imaging was blamed on the parts in 0 of 1920 and
    the parts on the imaging in 5 of 1960 runs. With one golden part far from the threshold a change of the parts is
    `unknown`. The reject rate estimated for a moved imaging stands beside the counted one, and a contradiction is
    said (`estimate_agrees`).
  - One of several golden parts whose shots never varied is named and left out; the shifts of the others are told, and `parts` has
    None at its place.
  - A log cut off at its end is a valid chain: keep the last hash elsewhere and pass `last_hash`.
  - Alarms more than 1000 parts apart are told as separate changes, the latest one: a drift so small that it alarms only
    now and then is dated late (0.5 sigma at autocorrelation 0.5: median 1000 parts late).
  - `previous=` goes on from the last call, also from its `carry` and `audit` kept as JSON: lots of any size give the
    same answer as one long series (state, since when, cause, counted rejects). Another threshold or version is refused.
  - A constant stream beside the score is named and not watched; the score is.

### Line defects found and measured in the image (new module `linedefects`)

- `line_defects(image, false_per_image=0.1, *, reference=None, score_map=None, threshold=None, ...)`: scratches, cracks and
  fibres as lines with their ends, length, width, depth (contrast times width), contrast, angle, straightness and gaps, each
  measure with an error; `read_on` and `note` say where a line was read and when the image does not settle which line it is.
  `line_reference(images)`: 3 or more good images learnt once.
- With good images two maps are joined, the patch anomaly map and the line score on the image whitened by the good images'
  spectrum, and the threshold is counted on good images left out for the two together.
- 960 drawn scratches on eight simulated surfaces, every method cut at 0.1 false regions per image: 575 found, the patch
  anomaly map alone 531, the Sato filter 281. On 102 photographed defects (four sets by others) 79, the patch map alone 81.
- Drawn lines on a plain and on an unevenly lit ground, 100 px long and 3 px wide or more: straight, curved, tapered, cut by
  the image border, crossing, and parallel 6 and 10 px apart all read right, 15 pictures each.
- Weak grounds, with the numbers, are in the module text: milling marks and cast skin (7 and 10 of 120 found), rolled sheet
  (53), shot blast (66), and scratches along the streaks of a hairline finish (103 found, about half their length read).
- 1448 x 1448 on 3 cores: 16 good images learnt in 173 s, one image 7.3 s, 3.1 GiB.
- What the error bars promise is written down: one bar holds the true value in 68 % of the cases or more, two in 95 %. On
  180 drawn lines of 1.5 to 20 px every measure does. Not on textured grounds; there the text gives the numbers.
- A line outside `region=` is not reported inside it, a line that crosses the border ends there; dark and light lines that
  cross are both read; a mark up to 24 px wide is one line; the ends of a bent line lie on it (`ends_err_px`).
- 420 drawn scenes of those kinds (a line outside or across the border of the region, crossings, part edges, wide marks,
  bent lines, a scratch beside an edge): 2 wrong without a note (95 % upper bound 1.5 %), 242 before these changes.
- Images with many lines take up to twice as long to read (concrete cracks 256 x 256: 1.9 s instead of 1.3 s).
- A dark and a light line side by side, with the ground visible between them, are two lines, and neither counts in the depth of the
  other. Of 120 new drawn pairs one line was missing in 112 before and in 0 now; the depth of the first line was outside twice its error in 90 of
  180 (pairs, and pairs of which one polarity was asked for), now in 1. A rim that touches the line is still taken off its depth; the module text gives
  the numbers.

### `scratch_regions`: the edge of a part is no scratch

- A region where the raw image returns to the ground on one side only (a step between two gray levels) is left out of
  `regions` and `labels`, and `notes` counts them. It does not find steps.

### `scratch_regions`: counting and line score faster, results unchanged

- The regions of a good image are counted for all thresholds in one pass, and the line score runs over bands of rows. The
  counts and the line score are the same to the last bit; the whitened image differs by rounding only (scipy.fft).

### The practical series: one job, from the photo to the report

- New command `fullseye count` (`fullseye.practical.count`): one photo of tablets, screws, parts or cells → the count, the sizes, good or
  bad for each object with the reason, and a report (HTML in one file, Excel, CSV, a picture per step). It chooses its own settings, says
  why, and takes yours with `--set`. Good can be a rule (`--accept`) or a place in the photo (`--frame`). `--one` shows it
  one object when all are of one kind. `pipeline.json` holds the ops with
  the values used; an AI that runs it with `fullseye_pipeline` gets the same regions. Guide with the measured limits:
  `docs/practical/count.md`, `docs/practical/count.en.md`.
- What it did not judge it does not call good: with fewer than five objects, or sizes too equal to compare, the verdict is "not judged".
  It warns of parts joined face to face, dimmer parts left out, and one object cut in two by a line.
- New command `fullseye size` (`fullseye.practical.size`), MCP tool `fullseye_measure_size`: holes, widths and distances in mm by comparison
  with photos of a master, with U (95 %) and OK / NG / unknown, and a report with a chart. Without a master it gives an estimate, never a
  verdict. Without `--edge-tol` and `--height-tol`
  every verdict says that differences in chamfer and thickness were not looked at. A part
  that lies in another place than the master, or has dirt or a chip on an edge, is not judged.
  An edge whose brightness profile is not that of the master (chamfer, finish, light from one side) widens U, or is not judged. Guide: `docs/practical/size.md`, `size.en.md`.
- `fullseye size`: an edge that is a little blunter or sharper than that of the master (chamfer, focus or movement, a photo cannot tell which)
  makes U larger and is named in the reason or a note. A chamfer 0.05 mm wider went through as a little blur before: of 450 new drawn photos
  with another chamfer 126 had a wrong verdict, now 8. Parts like the master are judged as before (359 of 1260 items, 365 before); blurred photos
  are more often unknown. `checks` in `result.json` has a new entry `blunt`.
- `fullseye size`: value ± U is compared with the one interval that `tol`, `min` and `max` leave together. A second, wider tolerance no longer turns
  unknown into NG, and a size that lies outside with all of its U is NG also when U is wider than the tolerance. Limits that leave no size are refused.
- A condition on `holes`, `area_holes` or `euler_number`, or `--set holes=keep`, sees every hole. A part with a dark place that may be a small hole or one
  close to the edge is "unclear", and so is one that passes only with a hole filled that the others have not. In uneven light every object is measured
  at the brightness of its surroundings as well. Drawn parts, bad ones that passed and the limits: `docs/practical/count.md`, section 5.
- `pipeline.json` has the step that sorts good from bad only where that step alone gives the answer of `fullseye count` (`judged`). Otherwise it ends
  with counting and measuring, and the answers stand in `verdict`.
- `fullseye size` with marks on the fixture (`--anchor`): the marks show what the camera did, not a part that leans, and a part tilted by 4.8 degrees
  whose holes are 18.064 mm apart passed as 18.001. The tilt of the part is now seen (it narrows to one side, its holes are oval), goes into U
  as `tilt`, and is named in a note. The edge points are laid on the plane of the marks before a circle is fitted; the centre of a hole seen at an
  angle was off by 0.03 mm from 45 mm away. Of 1300 sizes in new drawn photos tilted by 0 to 8 degrees, 58.9 % lay within U before and all 1300 now;
  185 of 702 verdicts were wrong before, 0 of 302 now. That holds when the camera leans as well: a slot of 3.842 mm passed a minimum of 3.844 mm with
  the part at 2.5 and the camera at 3.3 degrees, and is unknown now. The price is fewer verdicts and a U that is larger for flat parts too.

### Faster in 1.3.8

- `overlay_labels`: painted once per colour instead of once per label, the same values.
- `blob_seeds` and `blob_split`: the same bits, `blob_seeds` 4.15 s → 0.11 s on a 900×900 picture with 49 touching discs. Rows and columns
  are swept whole, and a piece with one seed no longer goes through the ordered flooding.
- `sk_remove_holes` no longer prints a deprecation warning at every call with scikit-image 0.26 (same answer).

### Stress from speckle photographs

- `dic_displacement` aligns rigid motion by part and refines local displacement
  at full resolution. It returns per-point validity, remaining motion and a
  brightness residual. Masked strain estimates also respect part boundaries.
- `stress_from_strain` converts tensor strain to elastic stress change and
  reports the uniform biaxial component in MPa alongside the full maps.
- `stress_uncertainty` estimates component half-widths in MPa from no-load
  photographs. The [worked example](docs/pocs/dic-stress.md) starts with a user
  photo pair and checks coverage on independent synthetic loaded photos.
- A note names the share of the part whose brightness could not be matched, only above 1 %, and does not
  blame the light: blur, a large movement or a different part do the same. `near_edge` is half the larger of
  the two windows wide (pass `displacement_window`). Sharp shadow edges and paint that shines on one side
  stay without a flag; the page has the numbers.

### New: stress of a part from its shape, and a check with photographs

Three functions in the 3-D ledger, category `part_stress`. Lengths in mm, forces in N, stresses in MPa. The names are provisional.

- `cad_read_step`: reads a part from a STEP file, with the unit that the file declares and the outer size. Needs the optional package `cascadio` (`pip install fullseye[step]`).
- `cad_compare_photo`: moves the photograph without load by the calculated displacement, measures it like the real photograph under load, and says whether a difference can be
  seen. The limit comes from the noise and is fixed before the difference is looked at. It measures with `dic_displacement`: a turn and a shift of the part
  are taken out first and the light is matched. The limit holds for squares of about 100 pixels that overlap by half. The result says how much of the part was not compared, because
  the calculation does not reach it or because it could not be measured, and what no photograph can show. It also reads the result of another program (CSV with x, y, ux, uy).
  More pictures without load (`still_photos`) widen the limit where the camera is noisier than the noise found in the pair, and never narrow it: the part does not move between them, so the
  error of reading between the pixels is missing in them. As the only source of the limit they blamed 50 to 54 of 200 right calculations; now 3, 5 and 10 pictures blame 0 of 240 (below 1.3 %),
  as without them. Of 240 comparisons with a wrong calculation (supports, load direction, thickness, Young's modulus, Poisson's ratio, hole; many of them small) 98 are seen without such
  pictures and 88 with 5 of them.

| case, default edge length | difference from the exact stress |
|---|---|
| plate with a hole, 40 mm wide, hole 10 mm: stress at the hole | 0.8 % |
| NAFEMS LE1 | 0.6 % |
| thick cylinder under inner pressure | 0.1 % |
| bending beam, as a plate / as a solid | below 0.1 % |
| the plate with a hole as a solid | 5.8 % with a warning; 2.5 % with a finer mesh at the hole |
| loads on random strips of the end of a bar (width 0.02 mm to the whole thickness): force and stress, 225 plates | force at most 0.4 % off, stress at mid-length at most 1.9 %; 95 strips that bend the plate were all refused as a plate |
| the same on solids: force and moment, 148 meshes | at most 0.3 % off; one strip of 0.02 mm, given as a function, was not found and refused |
| simulated pairs of photographs with a right calculation (turned up to 5 degrees, shifted, other light, other patterns) | none of 240 reported as different (true rate below 1.3 %) |
| the same plate held at half of one end only | reported, 2 to 3 times the limit |
| the same plate with a thickness or Young's modulus that is 5 % / 10 % wrong (one pair) | 5 % not reported as a difference, but as 1.050 times the calculated strain / reported |

Limits: not checked: yielding, buckling, fatigue, contact and bolts, heat. No result says that a part is safe.
A support holds nodes of the mesh, so its ends can lie half an edge length off. When the place of a load is given as a function, a strip thinner than 1/133 of the thickness
of a plate or 1/24 of an edge of a solid can be missed; a box has no such limit. Thin sheet as a solid needs very many elements. Places within 20 pixels of an edge of the part or of the picture are not compared with the photograph; the largest stress is often there. Without a measured load the
size of the stress is not checked, and the result says so. Compared with simulated photographs only.

- `cad_solve_stress`: stress and displacement from shape, supports and loads. A flat part of one thickness is calculated as a plate that is loaded in its plane,
  every other shape as a solid; the result says which. A flat part whose loads or supports would bend it (a moment across the thickness, a pull on one face,
  a support on one side of the middle that carries force) is calculated as a solid; an outline without a solid is refused. It is solved with two mesh sizes. The result has the change between them, how far the elements
  disagree at the place that is read, the reaction forces and the outer size. A load acts on exactly the chosen part of the surface, also when that is a strip of 0.1 mm or ends in the middle of
  an element; when the loads of a plate cover only a part of the thickness, a warning says that the stress close to them is higher than the mean that a plate gives. At a sharp inner corner or a clamped end the largest stress has no limit: the value is `None`, with the reason.
  One support may select several separate places: each of them holds, also one that lies between the nodes of the mesh beside a held node.

### Rust inside Python functions

Some functions now run their inner loops in Rust when the compiled core `fullseye_native` is there. Without it, or when the Rust
code declines, the Python code runs as before; `FULLSEYE_KERNELS_BACKEND=python` asks for Python. `native_routes()` shows which one ran.
Python stays the reference: real numbers agree within 2.3e-10 of the largest value, whole numbers and labels exactly. When two
edges are equally strong within rounding, the measuring functions take the choice of Python.

Time of the whole public function, as a part of the time of the Python code (one thread; an independent measurement):

| function | small | medium | large |
|---|---|---|---|
| `voxel_downsample` | 0.17 to 0.20 (5 to 100 points) | 0.10 (1000) | 0.08 (20000) |
| `remove_statistical_outliers`, `statistical_outlier_removal` | 0.50 (20) | 0.48 to 0.54 (1000) | 0.49 to 0.50 (20000) |
| `estimate_normals`, scattered points | 0.81 (20) | 0.84 (1000) | 0.78 (20000) |
| `disparity_sgm` | 0.17 (21x16) | 0.25 (85x64) | 0.42 (341x256) |
| `census_transform` | 0.15 (21x16) | 0.40 (85x64) | 0.13 (853x640) |
| `features_sift` | 0.75 (21x16) | 0.36 (85x64) | 0.37 (341x256) |
| `blob_features` | 0.21 (21x16) | 0.07 (85x64) | 0.02 (853x640) |

The same for functions of codes, contours, blobs, meshes and pictures (medians of an independent measurement; 8-bit and real input):

| function | small | medium | large |
|---|---|---|---|
| `xg_gen_polygons` | 0.42 to 0.57 | 0.23 to 0.87 | 0.32 to 1.05 |
| `hough_line_trans_dir` | 0.24 to 0.25 | 0.08 | 0.10 |
| `mesh_displace_fbm` | 0.83 | 0.67 | 0.69 |
| `voxelize_solid` | 0.11 | 0.17 | 0.06 |
| `level_set_reinit` | 0.34 to 0.36 | 0.41 to 0.51 | 0.32 to 0.33 |
| `nurbs_surface` | 0.67 | 0.37 | 0.83 |
| `blob_split` | 0.51 to 0.52 | 0.32 to 0.37 | 0.11 to 0.12 |
| `blob_seeds` | 0.36 to 0.39 | 0.27 to 0.29 | 0.02 |
| `qr_encode` | 0.28 | 0.37 | 0.69 |
| `opening_seg` | 1.03 to 1.22 | 0.56 to 0.62 | 0.55 to 0.58 |
| `dither_floyd_steinberg` | 0.09 to 0.11 | 0.01 to 0.02 | 0.01 |
| `sg_kmeans_intensity` | 0.21 to 0.22 | 0.15 to 0.17 | 0.12 to 0.20 |
| `phase_unwrap` | 0.05 | 0.05 to 0.10 (up to 256x256) | 0.12 to 0.32 (up to 1024x1024) |
| `tf_radon_sinogram` | 0.44 | 0.29 | 0.38 to 0.39 |
| `signal_to_img` | 0.71 to 0.76 | 0.34 to 0.36 | 0.03 to 0.04 |
| `draw_polyline` | Python (5 points) | 0.04 to 0.05 (200) | 0.07 (3000) |
| `r2_smallest_circle` | 0.40 | 0.09 to 0.10 | 0.01 |
| `r2_smallest_rectangle2` | 0.41 to 0.42 | 0.10 | 0.01 |
| `deform_tps` | 0.69 to 0.71 | 0.17 to 0.20 | 0.14 to 0.16 |
| `r2_inner_rectangle1` | 0.56 to 0.58 | 0.15 to 0.16 | 0.14 to 0.15 |
| `f2_shock` | 0.30 to 0.37 | 0.36 to 0.37 | 0.26 to 0.28 |

- `optimize_pose_graph`: 0.02 to 0.12. `fit_cone`: 0.42 to 0.93. `iv_gradient_inpaint`: 0.01 to 0.51, least for large pictures.
- `camera_calibration_lm` and `stereo_calibration_lm`: 0.19 to 0.41 for 3 to 8 views, 0.55 to 0.84 for 24 to 32 views. Boards nearly flat
  to the picture take longer than before, 1.04 to 1.21.
- `gray_histo` and `gray_histo_range`: 0.16 to 0.87, with the same counts and borders.
- `render_symbol`: 0.14 to 0.22 for large symbols, and the peak of memory falls from 115 to 184 MB to 4 to 7 MB; the same picture bit by bit.
- `xg_gen_polygons` is not faster for dense points with whole-number
  coordinates, and `opening_seg` is not faster for very small pictures.
- A compiled core that is installed but does not fit (another version) gives one `RuntimeWarning`; `fullseye doctor` names the reason.
- `estimate_normals` is not faster for points on a grid or repeated points (1.01 to 1.02).
- `apply_metrology_model`: the edge points differ by 9e-15 pixels at most. Where they lie badly for the fit (a small picture, a shape
  near its border), the fit makes more of that: up to 1e-8 of the value in `params`.

### Reading pictures

`load` and `to_float01` turn whole numbers into 0..1 with one NumPy call and one array fewer, bit by bit as before. This is NumPy; the
compiled core has no part in it.

### Fits with the compiled core: the last digits

`optimize_pose_graph`, `pose_graph_residuals`, `mean_edge_error`, `fit_cone`, `camera_calibration_lm` and `stereo_calibration_lm` use the
compiled core when it is there. A solver stops where the error no longer falls, so the last digits of the answer move, about as much as when the points or edges are given in another order. The rule is now: at most 1/1024 of the spread that the noise
of the data gives the answer, and no larger residual (`tests/fit_agreement.py`). `FULLSEYE_KERNELS_BACKEND=python` gives the digits of
before. Examples:

| fit | before | now | spread from the noise |
|---|---|---|---|
| pose graph with loops, one coordinate | 0.02579213395 | 0.02579213703 | 0.007 |
| calibration, 8 views of 63 points, `fx` | 903.8807476521 | 903.8807476543 | 0.64 |
| the same, the first distortion term | -0.196246237293 | -0.196246237164 | 0.009 |
| calibration, 4 views of 20 points, the first distortion term | -0.172287551 | -0.172287530 | 0.1 |
| cone, a coordinate of the tip | 3.001897005 | 3.001897006 | 0.004 |
| cone seen over 0.6 rad, a coordinate of the tip | 0.983873 | 0.983878 | 0.16 |

Calibration: `iterations` can differ too (29 before, 24 now in the second row). Views that hardly determine the camera (nearly flat to
the picture) are fitted again in Python from the start, so the same problems are refused as before, with the same digits, but take
1.04 to 1.21 times as long.

`fit_torus` keeps Python: the core saves about a quarter of the time only, and where the points allow two answers it can end in the other
one (4 of 48 hard problems). `FULLSEYE_KERNELS_BACKEND=native` uses the core.

### `spc_capability`: one limit, and readings that are all equal

- `lsl` or `usl` may be `None`: `cpk` and `ppk` use the distance to the other limit; `cp`, `pp` and `midpoint` are None. Before: `TypeError`.
- Readings that differ only by the rounding of the arithmetic count as equal, in a subgroup too. `[0.1, 0.1, 0.1]` gave a Ppk of 1.96e15; now it is refused,
  or with `sigma=` the Ppk is None.

## 1.3.7 — 2026-12-28

### `patchdist_score`: a picture on another pixel scale is refused

- **`patchdist_score` refuses a picture on another pixel scale** with a ValueError; before it gave a score without a word.
  Good images of 0..255 and a picture of the same part divided by 255: 8.3, close to the 5.5 of a good one; good images of
  0..255 and the picture times 255 (or 16-bit against 8-bit): 2989. Bring the picture to the scale of the good images. Whole
  numbers against 0..1, and 8 against 10, 12 or 16 bit integers, are refused as well. A picture on the right scale is scored
  as before, to the last bit. Two kinds of picture are refused although they may be on it: a float picture on 0..255 with nothing
  above 1.5 (the light is off; pass it as uint8 and it is scored), and one that is nearly white all over when the good ones are so dark
  that they look like fewer bits.
- `patchdist_score` and `patchbank_score` return `scale_checked`. True: at least half of the gray levels (100 quantiles) are within half
  to twice those of the good images, or both are uint8. False: the values cannot tell, and the picture is scored: 12 against 8 bit as
  floats, a defect over most of the picture or over the whole bright part of a dark field, or a model saved before this version, which
  does not hold the scale. Look at the scale yourself then.

### Robot arm, MT method, pose from marks

- `arm_clearance`: a part of the body that is called `tool` is compared with the sheet like any other; only the tool that
  `arm_with_tool` attached is left out there. A name in `mounted` that means both a part of the body and the tool is refused, and `apart` is about parts of the
  body only.
- MT method, distances of good parts from the others (`md_sq_new`) and the limits made from them: with shrinking too, a part that differs
  where a sum of items is constant in all the others has none (`nan`) and sets no limit (example: limit 31.5 before, 1.63 now); this needs more different parts than
  items, and not `shrink=1`, which looks at every item on its own. A part very far away no longer hides a true spread of the others: it has its distance
  instead of `nan`.
- `mt_items`, `mt_optimize`: bad parts that are unknown whatever is chosen (far from all good ones in an item without a spread) have no say in the choice of the
  items; if all are, all items are kept. `mt_optimize`: with a limit of 0 the parts held back count as dropped, not as unknown.
- `frame_from_marks` takes a long and narrow target of 4 or 5 marks (140 x 0.92 mm) when it is seen at least 64 times `pixel_sd` off a line. Before, less than 1 % of
  the length was refused whatever the picture showed.

### `sph_dam_break_1d`: the default `kappa` is 1.0 instead of 1.3

- With evenly spaced particles the kernel sums to exactly 1 for a whole-number `kappa`, and to 1.0034 for 1.3. That made still
  water 0.34 % too deep and the momentum 2.26 % too large at every number of particles, so the error stopped shrinking.
- Before and after (h0 0.1 m, t 0.2 s, 1600 particles): mean depth error 0.377 % of h0 before, 0.028 % now; momentum +2.26 %
  before, 0.00 % now; the first particle is 0.72 % behind `ritter_dam_break`'s `lead_particle` before, 0.88 % now (400
  particles: 2.15 % before, 1.07 % now). Pass `kappa=1.3` for the old values.

### `patchbank_score`: a bright or dark defect is scored, not refused

- The check for a wrong pixel scale looked at the minimum and maximum, so one white scratch on a quiet surface was refused
  as "a different pixel scale". It now compares the image as a whole with the good ones: 100 quantiles of the absolute
  value, refused when more than half are over 8 times, or a quarter under 1/64, of theirs and the picture cannot be on their scale (see `patchdist_score` above). Defects of any area at any
  8-bit value are scored; 0..1 against 0..255 and 8 against 12 or 16 bit are refused, with a defect in the image too.
- Newly refused: a float picture divided by 255 when the good ones reach down to 0 (it was scored without a word).
- `patchbank_fit` keeps `input_quantiles` in the model. A model saved before has only its range: there, more than half of the
  pixels must lie outside it.

### Fitting

- `fit_cone` also tries start values that solve for the position of the axis, not only its
  direction. Before: on a very flat cone (full angle 168 degrees) with nine points covering a
  quarter of the circle, the axis was more than 1 degree off (typically 7 to 10) in 142 of 200
  trials, with a residual far above that of the true cone. After: in none. The fit keeps the
  old start values too and returns the one with the lowest residual, so its residual is never larger
  than before. Some cones that were refused with "half-angle is ~0" are now fitted. The time grows by about
  a fifth on average, and by up to 2.5 times for a typical cloud of 2000 points.

### Documentation

- The colour capability page (`docs/capabilities/colour-and-delta-e.md`) told readers to pass linear
  RGB to `rgb_to_lab`. `rgb_to_lab` (like `rgb_to_xyz` and `delta_e_map`) removes the sRGB transfer
  curve itself and wants gamma-encoded sRGB; linear values have the curve removed twice (on real
  photographs, a median colour difference of 15 and a largest of 28). The page now asks for
  gamma-encoded sRGB and offers `linear_to_srgb` for linear values.
- `fiber_v_number` says that `na` is the theoretical NA from the refractive indices. A datasheet NA,
  measured where the far field falls to 1 %, is larger: a standard single-mode fibre with its
  datasheet NA of 0.14 came out multimode at 1310 nm (cutoff 1500 nm against a specified 1260 nm or
  less). No value changes.
- `envelope_spectrum` says that a large `local_prominence` shows a real periodic line, not a fault:
  a healthy motor gave 85.5 (noise stays at 2.2-3.3) from a line at four times the shaft rate. Its
  docstring asks to compare `peak_freq` with the bearing's defect frequencies and the shaft
  harmonics. No value changes.
- `ring_artifact_remove` states a third limit: only the part of a detector's gain error that is the
  same at every angle is removed, so a ring whose strength changes during the scan stays (measured:
  a constant ring 0.00144 to 0.00096, a changing ring 0.00098 unchanged). No value changes.

### Stereo

- `binocular_disparity_ms` (and `binocular_distance_ms` through it) warns (`RuntimeWarning`) when the
  scene may reach past `max_disp`. Pixels with a larger disparity get a wrong disparity or none,
  with no error: on a real pair, 63 % of the pixels were more than 2 px off at the default of 32
  and 14 % at 80. The warning fires when more than 0.5 % of the left disparities, in the columns
  where every disparity can be looked up, sit at `max_disp` itself; the result has that share as a
  new key `at_max_fraction`. Disparities are unchanged.

### Optical drawings

- `lens_element_drawing` warns (`RuntimeWarning`) when the chamfer does not fit in the edge
  thickness: a single lens whose edge is thinner than its two chamfers, or the front or back lens
  of a cemented group whose edge is thinner than its one chamfer. Before, the chamfer lines of the
  drawing crossed with no word (for example the third lens of a textbook Cooke triplet, edge
  0.137 mm against two chamfers of 0.2 mm). The warning names the edge and the largest
  `chamfer_mm` that fits; the drawing is unchanged.

### Maturity ledger

- The "validated on public real data" stage now also needs the real-data example to call at least
  one of the capability's operators. Before, an example that read real data was enough: the
  inner-diameter capability got the stage from the coin example, which uses none of its four
  operators. Each real-data example in `docs/maturity.json` gains `capability_ops_used`. The
  inner-diameter capability moves down to `verified-synthetic`; the other nine stay.

### Lens files: a stop behind a lens no longer cuts the outer ring of the beam

- `lens_file_read` with an entrance-pupil diameter (`ENPD`) or an F-number (`FNUM`) and the object at
  infinity sets the stop radius through the paraxial pupil, and that radius also sets the size of the
  beam. Behind a lens the real marginal ray meets the stop farther out, so the stop cut the outer ring
  of the declared beam. The stop now cuts at the real marginal height (new surface key `clip_scale`,
  the cut as a multiple of `ap`, never below 1); the beam keeps its declared size. A stop with its own
  aperture in the file (`CLAP` / `FLAP`) cuts there; until now it cut at the paraxial radius when that was
  smaller, for example at 9.148 mm instead of 9.8 mm. When the marginal ray does not reach the stop nothing
  changes and the reason is in `report["notes"]`.
- Before and after, on axis, 127 rays (`spot_stats(..., rings=6)`): a singlet with ENPD 20 and the
  stop on its flat back, RMS 0.2351 mm with 91 rays before and 0.4546 mm with all 127 now, the
  same as with the stop on the front. The bundled example (`ZMX_EXAMPLE`, stop cut 1.5 % wider):
  on axis 0.005183 mm with 91 rays before, 0.004695 mm with 127 now; at 14 degrees 0.017139 mm with
  119 rays before, 0.017300 mm with 127 now; at 20 degrees unchanged. Spot values of lens files read
  this way change; lenses without `clip_scale` give the
  same answers to the last bit. `trace_rays`, `lens_gpu`, `lensrender`, `raytrace3d` and the lens
  window cut at `ap * clip_scale`; every configuration of a zoom file has its own `clip_scale`; the pupil, `aim="stop"` and the drawings use `ap` as before.
- The scale is found on the axis. A field in which the real beam at the stop is wider still loses rays there.

### Lens files: the cut at the stop for near objects, for float by stop size and after an optimisation

- `lens_file_read` finds the real marginal height also when the object is at a finite distance (`ENPD`, `FNUM`). Singlet with
  the stop on its flat back, object at 80 mm, F/2.5, on axis: RMS 2.1534 mm with 91 of 127 rays before, 2.4605 mm with 127 now.
- With `FLOA` (the size of the stop is the system aperture) and ray aiming (`RAIM`) on in the file, the real rays are now aimed
  at the stop (`aim="stop"`). The stop keeps its size. The same singlet, stop radius 9 mm, distant object: RMS 0.2206 mm with
  91 rays before, 0.3721 mm with 127 now. When a field of the file, or one configuration, cannot be aimed, the rays are
  launched as before and `report["notes"]` says so. Files with ray aiming off are read as before.
- `optimize_lens` and `optimize_lens_operands` keep `clip_scale` while the lens moves and find it again for the final shape; an
  aperture of the stop's own is kept. The bundled example with the default variables, on axis: 36 of 127 rays lost and RMS
  0.000481 mm before, none lost and 0.000450 mm now. `optimize_lens_operands` also returns `rms_by_field` and
  `rays_lost_by_field`.
- `lens_file_write` keeps the number of the active configuration (`MNUM n active`; it was always 1, so the file opened in another
  zoom position), and writes a `CLAP` for a stop that cuts the axial beam, so that reading it back gives the same rays.

### Lens files: older vignetting rows are read

- `lens_file_read` now reads the older names of the per-field vignetting factors (`ZVDX`, `ZVDY`,
  `ZVCX`, `ZVCY`, `ZVAN`) as `VDXN` … `VANN`. They used to be listed as an unknown setting and dropped,
  so the off-axis beam was traced without vignetting. Before and after, the bundled example with
  `ZVDY 0 -0.1 -0.2` and `ZVCY 0 0.1 0.3` (`spot_stats(..., rings=6)`): RMS at 14 degrees 0.017300 mm
  before, 0.014448 mm now; at 20 degrees 0.012405 mm before, 0.010600 mm now, the same as with
  `VDYN` / `VCYN`.

### Lens files: vignetting of image-height fields with a near object

- With fields given as image heights (`FTYP` 2 or 3) and an object at a finite distance, the image is upside
  down, but `lens_file_read` applied the pupil shift `VDYN` as if the object point were on the same side. The
  wrong side of the beam was cut. The signs of `vdy` and `van` in `system["vignetting"]` now turn round for a
  negative magnification: `VDYN 0.2` for an image height of +10 mm gave `vdy` 0.2 before and gives -0.2 now.
  Fields given as angles or object heights are unchanged.

### Lens files: a curved image surface after a mirror keeps its side

- A lens file keeps one frame through a mirror, while the tracer meets the image surface in the frame of
  the travel direction. `lens_file_read` took the image radius over unchanged, so after an odd number of
  mirrors the image surface was bent the wrong way; it now changes sign there, and `lens_file_write`
  turns it back. Before and after, a spherical mirror (R -200 mm) with the stop at its centre and a
  concentric image (`CURV -0.01`), ENPD 20, 127 rays: RMS at 5 degrees 0.051690 mm before and
  0.007702 mm now (0.007760 mm on axis, unchanged). Lenses without a mirror are not affected.
- `raytrace.lens_system` now says how the sign of `image_R` is measured: along the light, so after an odd
  number of mirrors it is opposite to the sign of an ordinary surface. The computation is unchanged.

### Tests: the corner-bias gate of the ToF example no longer calls opposite signs "the same"

- `tests/test_tof_realdata.py` asserted `observed < 0 and synthetic > 0` under the name "same sign". The real number
  from `examples/tof_realdata.wall_corner_bias_mm` is the junction strip against the wall: the step of the scene plus
  the bias (mesh 0.3 m nearer, bias +40 mm: -260 mm), so its sign says nothing about the bias. The gate now checks
  the sign of the synthetic corner only and compares the scales; a new test pins what the number is.

### `canny`: the docstring says how wide its lines are

- `canny` has no thinning step (as documented), so a straight step edge is 4 to 5 pixels wide per row at the
  defaults. The docstring now says so and points to `edges_image` or `sk_canny` for a one-pixel line. The answer
  does not change.

### `dist_transform_abs`: the docstring warns about the defaults

- At the defaults of `apply` (`a = b = 0.5`) the op returns the city-block distance from the background to the
  foreground, so the inside of a region is all 0 (the middle of a 9 x 9 square: 0). For the distance inside (5 there)
  pass `b < 0.5`, and `a < 1/3` for the Euclidean one. The docstring now says so; the answer does not change.

### `train_class_mlp` says whether its training had settled

- The model now carries `loss`, `loss_drop_last_tenth` and `settled`, and an unsettled run warns
  (`RuntimeWarning`): over the last tenth of the steps the loss fell by 0.5 % or more of the loss of a guess,
  ln(classes). On made-up data with 10 classes, 32 features and 4000 rows, the default 300 steps end at a
  loss of 0.58 to 0.62 (test accuracy 75.5 to 77.2 %), 10000 steps at 0.32 to 0.40 (82.5 to 85.8 %). The weights
  and the default number of steps are the same as before.

### Text that needs shaping, drawn without libraqm, warns

- When the given (or the first) font holds the letters, text that needs shaping (Arabic, Indic, ...) is still drawn
  letter by letter without libraqm, as in 1.3.3, and `measure_text` returns the width of the unjoined letters
  (about +45 % for Arabic, +13 % for Hindi). This now warns (`RuntimeWarning`) with how to get libraqm; the picture
  and the width are the same as before, and nothing is refused.

### `sk_sauvola`: the docstring gives the window limit

- The window is 3 to 15 px (`a`), too small for thick strokes: on a drawn page with strokes of 2 to 18 px the F
  score of the ink is 78.4 (window 9), 92.1 (15) and 99.9 with a window of 51. The docstring now says so; the answer
  does not change.

### `varmodel_score` warns when a good image no longer fits the model as a whole

- New key `z_trend`: the largest |value| at the corners of a plane fitted to z on the in-band pixels, in sigmas.
  Above 1, and with more than three times the expected pixels out of band, the score warns (`RuntimeWarning`) that the declared false-alarm rate does not hold for this image.
  Made-up images with the light changing across the part: at 5 % a model with `far` 0.1 % flags 5.44 % of a good
  image, and `z_trend` is about 2.3 (below 0.08 for noise alone; a 20 x 20 px defect leaves it at 0.10). Every other
  value is the same as before.

### `wet_surface_appearance`: `n_body` for a body with a smooth surface of its own

- The darkening formula is for a bare, rough or porous surface. For plastic, glaze or paint pass `n_body`, the
  index of its surface: the diffuse part then follows Saunderson's correction with Fresnel layers. Plastic of
  n = 1.49 at 45 degrees under 100 um of water: wet / dry 1.02 to 1.04 with `n_body=1.49`, where the formula for a
  bare surface gives 0.52 to 0.82. Without `n_body` every value is the same as before.

### Docs: your own illuminant, and what is not verified in the near-infrared bands

- `spectrum_to_srgb` says how far its D65 curve is from the CIE table (up to 48.5 % at 400 to 700 nm) and that `illuminant=`
  takes a table of your own. `material_nir_absorption` says that its bands are not verified against real spectra.

### Changed

- Pictures drawn with the functions of `annotate` take less time: small marks, text and dimension lines 0.4 to 0.5 times as long as before, one figure with five kinds of marks 0.43 to 0.44 times (1920 x 1080: 5.6 -> 2.4 s), arrows 0.78 times. Fills over more than half of the picture take as long as before. Every picture stays the same to the last bit.

### Grasps and poses: defaults that changed since 1.3.6

| call | before | now |
|---|---|---|
| `sample_antipodal_grasps`, `grasps_from_mesh`: closing axis | the line through two points of the cloud, tilted against the faces | square to the two faces; the second contact lies between points of the cloud |
| `collision_free` on the grasps of a plain 100 x 40 x 30 mm box (2000 points, exact normals): number that pass | 0 of 244 | 233 of 244 |
| `collision_free`: a point that sticks out beyond a contact by up to 2 % of the grasp width | a collision | part of the contact when it lies on one smooth surface with it; `None` when it may be another surface (`contact_tol=0` for the old answer) |
| `collision_free` on a cloud with noise: the same, up to 5 times the noise | a collision | part of the contact; `None` with the reason when the noise is too large for the grasp |
| `collision_free` with a `gripper_width` smaller than the grasp | `True` | `False` |
| `collision_free` when no point of the cloud is in the space of the hand (an empty cloud too), or the cloud is in another unit | `True` | `None`: nothing was checked |
| `collision_free`: another surface beside a contact, when you gave no `contact_tol` | not seen | `False`, or `None` when it is too near to tell from the part |
| `sample_antipodal_grasps`: rows that repeat a point | used as they are | used once |
| `sample_antipodal_grasps`: a grasp narrower than 6 times the noise of the cloud | often among the best | quality 0, last |
| `convert_pose_type(pose, "gba")` | the same numbers with another label | the numbers of that type; `"rodriguez"` too. A type it does not know, such as `"zyx"`, is refused |
| `convert_pose_type` with 7 numbers | the 7th was ignored and the angles read as radians | read as a HALCON pose: type code 0, 2 or 4, angles in degrees; other codes are refused |
| `pose_to_quat`, `pose_to_dual_quat`, `pose_to_hom_mat3d_local`, `pose_compose`, `pose_invert`, `pose_average` with 7 numbers | the 7th was ignored and the angles read as radians | refused. For a HALCON pose pass `convert_pose_type(pose, "abg")["pose"]`; for six numbers in radians pass `pose[:6]` |
| `convert_pose_type` with a 4x4 matrix | the matrix came back | 6 numbers |
| `convert_pose_type` with NaN, or with several poses at once | passed through | refused |
| `get_pose_type` of an answer of `convert_pose_type` | always `"point_3d_and_euler_xyz"` | the type the answer names |

- `collision_free` could call a grasp free with a thin neighbour 0.3 to 2 mm away, because it took the thickness of the sheets for noise.
  Where noise and a second surface cannot be told apart it now returns `None` with a reason. This is more often than before for noisy
  clouds: pass the new `noise=` (from the sensor) or `contact_tol=`. `nothing_there=True` answers `True` when you took the part out of the cloud.
- `collision_free(view=...)`: give the position of the camera, or the depth image with `K`, and `details["path"]` says how much of the
  finger path was seen empty, is occupied, or was not seen. The answer changes only with the new `max_unseen=`. A view that less than half
  of the cloud agrees with (an inverted `pose`, the `K` of another image size, another unit) is refused; for a cloud merged from several
  views set `"min_match"` in the dict.
- `surface_match`, also through `find_surface_pose(scene, model)` with a model of `ppf_model`, takes `viewpoint=`, the position of the depth camera. A part seen from one side came out some
  millimetres nearer to the camera, because its hidden back was pulled to the front; with `viewpoint` only what the camera can see is
  fitted. Without it the answer is the same as before. `rmse` and `inlier_fraction` keep their meaning; `rmse_visible` and
  `inlier_fraction_visible` are new, and `viewpoint_note` and a warning tell when another side fits the scene better.
- `solve_pnp`, `pnp_pose` and `dlt_pose` on flat or thin models: the refinement could stop at a pose that did not fit best, tens of
  degrees off. The mirrored pose is tried too, and the better one is returned. An answer that was already the best is unchanged;
  a call takes about 3 times as long (`solve_pnp` 4.2 -> 12.2 ms, `pnp_pose` 0.95 -> 3.2 ms). The trials of `pnp_ransac` are not affected.
- `quat_interpolate` and `dual_quat_interpolate` warn when `t` is outside 0 to 1; the answer is the same as before.
- `collision_free` takes `finger_width`, `finger_thickness`, `tip_len` and `contact_tol`, and tells the reason with `details=True`.

### Useful features and limits from good and bad samples (Mahalanobis-Taguchi)

- `mt_optimize(table, good, bad)` takes a table of features (`object_table`) and the numbers of good and bad parts. It returns the features worth
  using with their gain, the limit of the Mahalanobis distance, a low and a high limit for single features as a condition for `object_select`, and how
  many good parts each way drops and how many bad ones it misses, also on samples that were held back.
- The steps alone: `mt_space`, `mt_distance` (adds the column `md_sq`), `mt_items`, `mt_limit`, `mt_ranges`. The names are provisional.
- A limit of the distance and ranges are not the same: the distance sees combinations of features. `compare` shows what the ranges lose, `advice` says
  which to take. Items with many missing values are left out by name and share, a part without a value is unknown and never passes, and too many items
  are refused with another way before the work begins. Items that follow from others, as in exact rectangles, are left out by name; copies of one good part
  are refused with the reason. Good samples far from the others are named (`suspects`), with the limit without them; none is removed. A part whose
  unused item is far from all good samples is unknown (`md_sq` is nan; for ranges: `where_known`). Other units than those of the samples are refused; a
  pandas DataFrame is taken as a table. When to use these and when `object_suggest`: `docs/OBJECT_FEATURES.md`, "Limits from samples", with results on three open sets of real inspection data. Example: `examples/mt_good_bad.py`.
- A good part that the others cannot measure, because without it they are all alike in some feature, has no `md_sq_new` (nan), is named in `notes` and does
  not count for the limit. Bad parts that are unknown anyway do not move the limit. When the check on parts held back cannot be made, `mt_optimize` still
  gives its answer and `notes` says why there is no check. A space keeps the middle of each angle (`centres`), so it can be saved and used again.

### Process capability: Cpk and Ppk

- **`spc_capability` says which standard deviation it used.** The value named `cpk` was computed from the spread of all measurements, which AIAG and Minitab call Ppk. The values of a call without the new arguments are unchanged; the answer now also has `sigma_kind` (`overall`, `within`, `given`), `sigma_method`, `std_within`, `std_overall`, `pp`, `ppk` and a `note` in words.
  - New arguments: `subgroup=5` (five consecutive measurements), `subgroup=labels` (one label per measurement) or `subgroup=1` (moving range of neighbours) gives the Cpk from the spread inside the subgroups; `within="rbar"` (mean range / d2) or `"pooled"`.
  - Checked against published numbers: the piston rings of the R package qcc, the pilot diameters of Steiner, Abraham and MacKay (Cpk 1.71, Ppk 1.32), and the example of the NIST handbook.

### Defaults that changed since 1.3.6

- `compare_variation_model`, `compare_ext_variation_model`: **a pixel that is NaN or infinite, in the photo or in one of the good
  photos, is now 1 in the result, like a defect, and a RuntimeWarning gives the number of pixels that were not inspected.** Before,
  it was 0: a dead patch of the sensor over a defect of 48 pixels answered "no difference" without a word.
  `create_variation_model` also warns when a good photo has such pixels. Without NaN the answers are the same to the last bit.

| call | 1.3.6 | now |
|---|---|---|
| `physarum_search.solve_physarum(mu=2)` on open floor of 61 x 61 cells, 100 steps | tubes wrong by up to 0.39 (0.0088 at 41 x 41, 3.2e-8 at 21 x 21), with nothing to tell | agrees with the dense solver |
| `physarum_search.solve_physarum`, tubes with a conductivity that is negative or not finite, or none between source and sink | an answer without meaning | `RuntimeError` with the reason |
| `physarum_search.solve_physarum_batch` with too few `cg_iters` | nothing to tell | a warning with the missing flow |

| window | 1.3.6 | now |
|---|---|---|
| regions, a result with another name (`screws`, then `pills`) in the same window | condition, limits, selection and order stay | they are removed, and the line below says so; going back brings them again. `part_01`, `part_02` count as the same kind, and so does another result over the same picture. "Keep the condition for every new picture" (`hold on`) keeps them always |
| regions over a colour picture | outlines always light blue | the one of four colours that is found least in the picture; the dark rim is stronger |
| numbers of small regions | on the region when its box is large enough | beside it, with a line, unless the region itself is at least three times as large as the number |
| `lut gray`, values outside of the range | neon green and blue | orange-red and a quiet blue |
| the row of small pictures | room for two lines of text, also without any | as high as the longest label (none, one or two lines, and one for a time); it grows when needed and does not shrink until it is empty |
| buttons for pin and always in front | OFF, OFF | their names; filled and with another drawing when they are on |

### The slime mould solver no longer returns an unfinished solution

`solve_physarum` found the pressures of every step with conjugate gradients, stopped after 1000 iterations and did not
look whether that was enough. For `mu > 1` it was not: on open floor of 61 x 61 cells 69 of 100 steps were unfinished.
It now factorises the sparse matrix of the part that is joined to the source, checks that the flow balances, and says
so when it does not. The operators `physarum_route` and `graph_physarum_path` use `mu = 1`, where every step had
converged: their tubes change by less than 2e-11. `solve_transport` (`graph_physarum_transport`,
`physarum_transport_image`) had the same gap and has the same check; its steps had converged too, and the tubes change
by less than 1e-8.

### Bridges to other tools, by data only (the names are provisional)

What other tools have settled in public, a file or a message, is read and written; nothing of theirs has to be installed. In the
middle there is always one form of Fullseye. What a format cannot hold is refused or named in `notes`, never dropped in silence.

- `picture_from`, `picture_to`: pictures of OpenCV, Pillow, PyTorch and cameras. The order of the colours and the white of 16-bit
  numbers have to be said; a picture that came in with 8, 12 or 16 bits goes out with the same values.
- `table_save`, `table_open`, `table_frame`, `table_from_frame`: the table of `object_table` as `.xlsx`, `.csv` and pandas, and back,
  with units and the reasons for missing values. Until now `table_write_csv` and `pandas.DataFrame` refused that table, and
  `save_xlsx_report` wrote it as a list of keys. Values, types and gaps come back as they were: serial numbers such as `0007` stay text, whole numbers of
  64 bits with gaps are not rounded, a missing yes/no is not 0, an empty text is not a missing one, a row without any value stays a row, and times
  (`datetime64`) and all digits of a number are kept in Excel as well. A gap in a column of whole numbers, yes/no or text is a masked value
  (`None` in `tolist()`). In a CSV file of another program, numbers with zeros in front are read as text, and a note says so.
  Texts such as `AB_x0041_CD` come back from workbooks of Excel, LibreOffice and XlsxWriter, which write them as `AB_x005F_x0041_CD`, and from those of
  openpyxl and pandas, which write them as they are.
- `annotation_make`, `annotation_labels`, `annotations_write`, `annotations_read`: regions with classes as COCO, YOLO and CVAT files.
  COCO and CVAT keep every pixel, holes and overlaps included (compared with `pycocotools` and the mask code of the CVAT SDK).
  For YOLO, pictures whose names are one file on this disk (`part.png` and `PART.png` on Windows) are refused; one would overwrite the other.
- `ros_message`, `ros_value`, `ros_text`, `ros_from_text`: Image, depth, PointCloud2, PoseStamped and JointTrajectory without ROS, as
  dicts and as the text of `rosbridge_server`. Units have to be said and become metres and radians (compared with the binary form of `rosbags`).
  A depth below 0 is read as "no value" and counted in `notes`; a time whose `nanosec` is a second or more is refused.
  The attributes of a cloud have the same names whatever the order of the fields in the message.
- `examples/bridges_to_other_tools.py`; the table of conventions is in `docs/INTEGRATION.md`.

### Results of an inspection for the factory's systems (the names are provisional)

- `result_make`, `result_check`, `result_text`, `result_read`, `result_table`, `result_schema`: one JSON form for the result of one part, with part, lot, time,
  device, pictures (name and SHA-256), every value with unit, limits and verdict, the version and settings of the pipeline, and the reasons where nothing could
  be decided. The verdicts are `OK`, `NG` and `unknown`, always those of `judge`.
- `ResultSender`: sends them over MQTT or OPC UA. They are written to a folder first and leave it only when the other side has confirmed; `send` does not wait
  for the network, `status()` says what is not delivered. This PC only unless `allow_remote=True`; no unencrypted sending to another PC unless `allow_plain=True`.
- Results are delivered in the order of `send`, by a running number that goes on after a restart, not by the clock. Each delivered result says whether later
  ones were already waiting (`delivery.quality`: `latest` or `old`). What a receiver has to check is in `docs/INTEGRATION.md`: while the line is down, a
  variable of OPC UA keeps the result of an earlier part.
- A damaged file, or a result that the other side never takes, is set aside and said (`status()["set_aside"]`); it does not hold up the others.
- A stored result is deleted only when it was confirmed itself. One with a number that was already passed, for example copied from the folder of another
  PC, is set aside and said, not taken for sent.
- A failed write (full disk, locked file) does not turn the numbers back after a restart, and no result is confirmed under two numbers.
  The last confirmed number is kept twice (`sent.json`, `copy_of_sent.json`). When one is damaged, the other is used; when neither can be read, the sender
  does not start and says what to do. So no two results get one number. A new folder begins at 1 as before.
- `ResultSender` connects to the address that you gave and to nothing else: a proxy from the environment (`mqtt_proxy`, `all_proxy`, ...) or a default of
  PySocks is not used, and there is no argument for one.

Changed defaults:

- `DigitalIO("modbus", timeout=...)` was ignored, it always waited 3 seconds; now it counts.
- `signal_verdict`, `signal_result`: when the PLC had closed an idle connection, the next verdict was a `DeviceError`. Now this is
  seen before anything is sent, and the verdict goes out on a new connection. After a timeout nothing goes on: `DeviceError`, as in 1.3.6.
- `judge`: whole numbers are compared exactly, also above 2**53. `{"eq": 123456789012345678}` took `...679` as ok. A whole number too large for a float was an
  `OverflowError`. `{"nominal", "tol"}` is exact too when whole numbers of 2**53 or more meet numbers with a point: 9007199254740993 against
  9007199254740992.0 with a tolerance of 0.5 was ok and is ng. For smaller numbers nothing changes (400,000 random cases, the same answers as 1.3.6).
- `table_write_csv`, `table_read_csv`: a text with a lone carriage return broke its row, and U+2028 or U+0085 in the units or remarks broke the head of the
  file; both come back now. A unit with a line break is refused, as the file could not be read again.
- `select_rows` takes columns of times (`datetime64`) and compares them as text, such as `"2026-12-27 09:30:00"`; they were refused.
- `save_xlsx_report` and the Markdown report write a table of `object_table` with one row per object, a row of units and the reasons for missing values. They
  wrote one row per key of the dict, with arrays as text.

### Added

- Kinematics of a robot arm with joints in a row (module `armkin`; the names are provisional). Calculation only: nothing
  is sent to a robot, and collisions and safety have to be checked separately before a real arm moves.
  - `arm_from_dh` (the convention, standard or modified, and the units must be named), `arm_from_urdf` (opens no file that
    the URDF refers to), `arm_preset("ur5e")`, `arm_with_tool` (length and direction of a pen, and where it starts: a tool may sit
    beside the flange).
  - `arm_fk`: position and orientation of every joint and of the tip. `arm_jacobian`; `arm_manipulability`: how close the
    arm is to a singular position.
    `base_pose` says where the base stands. The elbow of the UR5e has the range of the newer manual, +-160 degrees;
    `elbow_deg=360` gives the older one. A URDF speed limit of 0 or none is taken as "not stated", with a warning.
  - `arm_ik`: all answers, up to 8, for 6-joint arms with a spherical wrist or of the UR type; 10,000 poses in about 0.3 s. The
    angles are moved by as many full turns as the joint range needs (a joint that may only stand between 744 and 746 degrees too).
    `arm_ik_numeric`: any arm, also 7 joints and sliding joints, within the joint ranges. `arm_ik_pen`: the turn about the
    pen is free. Where there is no answer the values are nan and the reason is given (`unreachable`, `limit`, `singular`,
    `not_found`); `reason_count` gives the branches for each reason, and `try_search` says when the search of
    `arm_ik_numeric` may still find an answer because a branch is singular.
    `arm_ik_numeric` and `arm_ik_pen` return every answer within the tolerances and say in `smallest` how near it is to a
    singular position.
  - `arm_path`: joint angles over time for a pen along a path. The branch is chosen for the whole path at once; angles go on
    past 180 degrees instead of jumping by 360; points that cannot be reached, or lie near a singular position, are named.
    With `start_rad` it begins where the arm stands, full turns included, and `start_move_rad` says what is left to move.
    Full turns are counted up to four to either side; `turns_capped` names the joints whose range goes further.
    Joint speed is limited, acceleration is not. The tip keeps to `tip_speed_m_s` everywhere between the points too, where it runs
    on a curve because every joint moves evenly.
  - `text_strokes`: characters as lines (ASCII from the Hershey fonts, built in; others thinned from a font file you give),
    `arm_writing_path`: lines on a tilted sheet with the lifts of the pen, `arm_path_error`: how far the drawn line is
    from the wanted one in mm, also between the points, `arm_clearance`: does the arm go through the sheet, the floor or
    itself (thick rods; those of the UR5e enclose the surfaces its maker publishes). A tool that starts beside the flange
    (`offset_m`) counts from its true start, and the straight piece from the flange to there counts as a part of its own,
    `tool mount`. Pairs of parts that cannot come nearer
    are listed apart, what stands on the floor has to be named (`mounted`), and `self_complete` is False when a pair could not be
    compared in every row. Rows outside the joint ranges are compared too and named (`rows_out_of_range`, `notes`).
  - Example: `examples/arm_writes_text.py`, a UR5e writes a word on a tilted sheet.

- Poses between named frames (robot base, hand, camera, part): `frame_pose`, `frame_tree`, `frame_lookup`, `frame_pose_as`. The names
  are provisional. A pose has to say which frame it is seen from, its unit, and how the numbers are written (quaternion wxyz or
  xyzw, order and unit of angles). The answer carries the error of the whole chain and names the pose that adds most to it; an
  error that was not given is unknown, never zero. Poses with times are interpolated and never extrapolated.
- `frame_hand_eye` (camera on the hand or fixed) and `frame_from_marks` (a part from marks in one picture) give the pose with its
  residuals and its covariance, ready for `frame_tree`. Provisional names. On simulated poses the spread of `frame_hand_eye` was less
  than half of that of `hand_eye_calibration`, whose answers are unchanged.
  They refuse what the data cannot tell: a hand turned about one direction only, `of` and `seen_from` swapped in one of the two
  lists, pairs of different moments. Flat marks can have two answers; both are given, and when the picture cannot decide, the
  covariance is left unknown. Four or five marks are enough when they are in one plane, such as the corners of a board, no three on a
  line, and `pixel_sd` is given; otherwise six.
- `frame_pose` refuses a covariance that has a negative variance in some direction. What rounding leaves (also that of single
  precision) passes and is set to zero. `frame_pose_as` gives three angles up to 0.00003 degrees from the gimbal lock and refuses only closer than
  that; it warns when the error of the pose makes the first and the last angle uncertain by more than 10 degrees.

### Choose regions by overlap

Regions window: right mouse button, "Choose by overlap". Keep the regions that overlap the selected ones, a rectangle, a circle or an outline drawn in the picture; those
that lie completely in it; or those that do not overlap it. The table shows the common pixels and their share of the region (`pattern_overlap`,
`pattern_overlap_share`, the names of `object_table`), and both can be used in every condition. Regions that lie over each other are counted with all their pixels.
The same from programs: `windows("do", NAME, what="pattern rect 10,20,300,200 overlap")` and the option `pattern=` of `show`. The field takes 枠に重なる物 and "inside the area".
Details: `docs/WINDOW_KINDS.md`.

### Ranges from good and bad samples

Regions window, "Build a condition": mark good regions (K) and bad ones (X), then "Ranges from samples". `mt_optimize` (Mahalanobis-Taguchi) runs beside the window and can
be stopped; the condition it proposes appears as ranges in the histograms, where the samples are marked, too. Move an end, and the line below counts at once how many good
samples are dropped and how many bad ones are missed. A region outside of the ranges of the good samples, or without a value, is *unknown*: orange, with a question
mark, counted by itself, and it does not pass. Good samples that lie far from the others are named, the farthest first; a click selects them, nothing is removed. The answer gives the numbers on samples that were held back; with too few of them it says that nothing is known about
new parts.

### A pinned window has an arrow in its icon

The target of Fullseye in the title bar and in the task bar gets a red arrow while the window is pinned.

### Fixed

- The zoom of a picture was written as 1.28e+04 %; now 12800 %.
- When the program for the windows ended at once, the message said that it had not answered in 60 seconds. It gives the time and the exit code now.
- False colours for a colour picture: the message says how its brightness can be changed.
- The table of regions inside a program with its own dark colours, without the style of Fullseye: buttons and lines of text were black on dark. The windows of
  `show` were not affected.

### The search keeps the operator that a detailed question names

- Since 1.3.5 the operators of a general task stood in front of every other answer, also when the words of the question named one operator:
  "moment-preserving threshold" answered `otsu`. Now that operator stays first and the general ones follow. The rule counts words, there
  is no list of questions: the name and the summary of the operator must hold at least half of what the question says, and enough of it.
  Short and everyday questions are answered as before.
- `op_find` gives a request of three words or more the first three answers of `search_ops` before the operators whose description shares a
  word with it. In English those took every place: of 130 questions in view while this was written, the right operator is now among the
  first five for 79 (53 before), in English 27 of 40 (9 before). Key words ("strain measurement") are answered as before.
- A question that names a purpose (measure, detect, ...) folded the text of every operator again each time. It is done once per process:
  "measure the width of a scratch" takes 0.04 s from the second question on, 0.66 s before. The answers are the same.
- Requests in everyday words reach the 27 new operators (robot arm, coordinate frames, MT method, text as pen strokes), in English, Japanese,
  Chinese, Korean and German. The answers to the 111 questions of `tools/op_search_bench.py` are as good as before.

## 1.3.6 — 2026-12-28

### Defaults that changed since 1.3.5

| call | 1.3.5 | now |
|---|---|---|
| `max_diameter_object_model_3d`, 100,000 points on a sphere | out of memory | the exact answer, in 2 s |
| `max_diameter_object_model_3d`, `moments_object_model_3d` with a NaN or infinite point | NaN | refused, with the number of such points |
| `find_surface_pose`, model and scene of 2,000 points | 142 s | 2 s; above 1,000 points the vote uses a thinned cloud and the last refinement all points of the scene |
| `curve3d_tube_mesh(closed=True)` | the last ring missed the first, and could be turned against it | the rings are the same points; the turn is spread along the curve |
| `find_surface_pose`, object seen from one side only | mostly a wrong pose, with nothing to tell | the pose is refined and scored on the visible part only; see below |
| `find_surface_pose`, keys of the answer | `R`, `t`, `rmse`, `votes`, `inlier_fraction` | the same, and `found`, `score`, `visible_fraction`, `reason` (not with `refine=False`) |
| `realrun.moments_2nd_rel_invar`, `PHI2` | `(M20 + M02)**2 + M11**2`, changes when the region is turned | `(M20 - M02)**2 + 4 * M11**2`; limits on the old value have to be chosen again |
| `show`, `fullseye show`: the row of buttons of a window | on top | on top or at the left, where the picture is larger; menu, View, "Buttons: on top" brings the old place back |
| `show`, `fullseye show`: the small pictures of the last results, with one picture in the window | shown | shown from two results on; menu, View, "Always show the small pictures" brings them back |
| picture window, menu "Copy image" / "Save image…" | without false colours: the original picture | the same, named "Copy only the original picture" / "Save only the original picture…" |
| copy or picture of a 3-D window with a marked point | without the cross | with it, as in the window; hide the mark to leave it out |
| 3-D window, place under the mouse or marked, while walking through a mesh; on a plate seen from the side | another point of the same triangle | where the ray through the pixel meets the triangle; on a plate, the nearest point of the line under the mouse |
| the same: a triangle that reaches behind the eye | not drawn | the part before the eye is drawn and can be pointed at |
| 3-D window: two points or triangles closer in depth than 1/65536 of the scene | the later one was in front | the nearer one; triangles closer than 32-bit coordinates tell count as one depth |
| 3-D window, colours between the corners of a triangle while walking | spread evenly over the picture | spread evenly over the triangle |
| `windows()`, coordinates of a marked 3-D point and of the middle of the view | 7 and 6 digits (1000000.375 became 1000000) | all digits |
| 3-D window, a mark after new content | the value from before | the value that lies there now, none if no point is there; on a height map also the new height, and no mark where nothing was measured |
| `show(points, values=...)` in 3-D | values as float32: 100000001 was 100000000, with one colour | float64 and whole numbers stay; so they do in what the window hands on |
| the same with `labels=True` | numbers above 2147483647 became one, negative ones -1 | every number stays; above 64 bits: refused |
| "Copy what is visible" of a film | with the buttons and the time line, and the cross under the mouse | the pictures and their captions only |
| the same of a diagram | with the outline under the mouse | without it |
| `windows("save", ...)` of a regions window with the regions switched off | the picture had them | without them, as in the window |
| regions window, dragging inside the chosen span of a histogram | a new span | moves the span; a new one starts outside it |
| the same, a click on a histogram | - | opens it large |
| the same, histogram of a direction | from the smallest to the largest value | from -90 to 90 degrees |
| the same, `range orientation_deg 80 -80` | the two numbers changed places | the span across the end of the axis |
| the same, how a condition is written back: a span; `200 <= area <= 800` | `area >= 200 and area <= 800`; as typed | `area in [200, 800]`; `area >= 200 and area <= 800` |
| the same, a comparison without a column (`2 > 1`), `0x10`, a comment after `#` | accepted | refused with the reason |
| `object_select` and other conditions: `area = 3`, `area * 2 > 6` | refused | read, as `area == 3` and with `+ - * /`, `abs()` |
| `signal_verdict`, `signal_result`: the order of the writes | from one verdict to the next, "ok" and "ng" could both be high for a moment | all lines low first, then the new one high; "ok" also goes low and high again between two good parts |
| `signal_verdict` with a status that is not known (`"unknown"`, or not in `coils`) | `ValueError`, the "ok" of the part before stayed high | all lines low, then `ValueError` |
| `signal_verdict`, `signal_result`: a write that fails | the error of the connection; "ok" could stay high | nothing new goes high and "ok" is set low; `DeviceError` (the first error is its `__cause__`) says when "ok" may still be high |
| `signal_result(io, "NG")`, a Verdict, a dict, a list, NaN | the line of a good part | both lines low, then `ValueError` |
| `signal_verdict` with another state on the line of "ok"; `signal_result` with `pass_pin == fail_pin` | accepted | all lines low, then `ValueError` |
| `detect_shapes`, `shapes_relations`: `equal_size`, and the "same size" that grids, rows and circles of holes need | sizes up to 2 x `tol_px` apart | no two members more than `tol_px` apart |
| the same: a grid with two shapes in one place and an empty place | a complete grid | no grid |
| the same: `area` and centre of a polygon or a closed profile | of the traced edge | of the vertices or segments in the row (measured: up to 0.33 px2 and 0.009 px apart) |
| `detect_shapes`, a picture whose values are far below 1 (contrast under 1e-9) | no shapes; grey levels rounded to 0 | the same shapes as at contrast 1, grey levels keep their digits; flat means a range up to 1e-9 of the largest value, or up to 1e-15 |
| `shapes_drawing`, `shapes_text`, `annotate_shapes`: a table edited by hand | the drawing in mm still grouped unequal diameters; moved shapes kept the old pitch | a relation that no longer holds is left out, one that still holds has its present values |
| `shapes_image` | an eighth of a pixel in height; a circle as straight pieces of 1 px; a partly overlapping shape without `fill` could erase | the exact area in every pixel; only a shape that lies wholly inside another is a hole |
| `shapes_drawing`: origin and frame with circles, ellipses and arcs | from points on the outline, up to 0.03 px off | from the true ends of the curves |
| `blob_features`, regions window: `solidity` of pixels on one line with gaps | 1 | pixels / places on the line between the ends |
| functions on points, cameras and depth (`inertia_tensor`, `fit_plane`, `obb`, `project_points`, `triangulate`, ...) with masked values | the numbers under the mask were computed with | refused; a mask that hides nothing is no obstacle |
| `run_tiled` with masked pixels; with an `out` that shares memory or file with the source | the hidden values; the result ran on from tile to tile | refused before anything is written |
| `cloud_read` of `.npz`, `.npy`, `.xyz`, `.txt` with points without coordinates | refused | left out and counted in `notes`, `index` is the row in the file; `missing="error"` refuses |
| `cloud_read` of a text file with 4, 5 or more than 6 columns | the further columns were lost | attributes `column_4`, ... |
| `cloud_write` to `.pcd` with normals in float64 | rounded to float32 without a word | the same, and `notes` says so; `double=True` keeps them |

### Clouds, Gaussians and tiles: corrections

- `run_tiled`: the same bits as the whole picture also when a stage hands on float32, whole numbers or yes/no (`identity` before
  `mean_box`, `std_filter`, `sk_otsu`, `sk_yen`, ...). Every operator that runs in tiles is compared for eight types.
  A mean over a float16 picture is refused. Two channels of one array may be source and `out`.
- `cloud_select_in` with a tilted box or a cylinder, `cloud_features`, `cloud_groups`, `gs_features` with `group`: a point far away no
  longer changes what holds for the others. The room for rounding is worked out for each point. Clumps of equal size are numbered in
  the order of their first Gaussian.
- `cloud_write`, `cloud_read`: units such as `µm` survive `.pcd`; attributes called `r`, `Index` or `normal_x` come back as attributes
  and not as colours, rows or normals; a varying or unusual fourth byte of a PCD colour is kept or named; whatever is rounded is
  in `notes`.
- `cloud_merge`: whole numbers of different types are joined without rounding (a label above 2^53 changed by 1), or refused if no
  type holds them.
- `gs_write`: a changed Gaussian no longer changes the stored values of the others. What `.splat` rounds to 8 bits, and centres that
  float32 cannot hold exactly, are in `notes`.
- `neighbor_distance`, `gap`, `gs_remove_floaters`: among points at one place, a point is no longer taken for its own neighbour.
- `group_pixels` with a mask that selects nothing gives zeros; masked pixels count as missing. `group_label_convert` takes labels up
  to 2147483647 on the way to `"cloud"`.

### Finding an object that is only partly visible

`find_surface_pose` takes a new optional argument `viewpoint`, the position of the camera in the coordinates of the scene
(`(0, 0, 0)` for a cloud in camera coordinates). Pass it when you have it: normals are turned to the camera, only the part of
the model that the camera can see is scored, and a pose is rejected when the scene shows something behind the place where the
object should be. **Check `found` before you use the pose**: without the object in the scene, `R` and `t` are only the least bad
guess. A different object whose visible part looks alike can still be reported as found. Example: `examples/find_pose_partial_view.py`.

### Selecting points, contours, lines and Gaussians by conditions

- Point clouds that carry their values: `cloud_make`, `cloud_take`, `cloud_merge`, `cloud_points`, `cloud_read`, `cloud_write`.
  Normals, colours and any named value per point (label, intensity, time, ...) stay with the points through selecting, merging
  and files. `cloud_read` takes PLY, PCD (ascii, binary, binary_compressed) and NPZ with every column; `cloud_write` tells when a
  value is rounded, for example survey coordinates written as float32. New sort `cloud` in the ledger (provisional name).
- New ops to select points: `cloud_select(cloud, "height > 0.1 and curvature < 0.01")` with 29 values per point in
  `cloudsel.CLOUD_ITEMS`, `cloud_remove_outliers` (median and MAD, also group by group), `cloud_select_in` (box, tilted box,
  sphere, cylinder, plane, polygon), `cloud_select_near` (points, cloud, mesh), and for clusters `cloud_groups` /
  `cloud_select_groups` (0 or a negative number for "no group": the two ways of numbering are told apart, or asked for
  with `none=`). Every answer has `index` (rows in the first cloud), `keep`, and what was dropped and why.
  Examples: `examples_3d/select_points_by_condition.py`,
  `examples_3d/merge_scans_and_find_dent.py`.
- 3-D Gaussian Splatting: `gs_read` / `gs_write` keep every column (higher colour terms, rotation, columns of other programs;
  what was not changed is written with the same bits). `gs_select(gs, "opacity > 0.1 and length < 0.5 and flatness > 3")` and
  `gs_features` use opacity 0..1, sizes along the three axes, their ratios, base colour, direction, spacing and clumps.
  `gs_remove_floaters` drops haze, needles, lonely and invisible Gaussians, each compared with its neighbours. `gs_take`,
  `gs_to_cloud` (then every `cloud_...` op). Example: `examples_3d/select_gaussians.py`.
- `gs_render` also draws the dict of `gs_read_file` / `gs_read` (before: KeyError). Its answer for `gs_from_world` is unchanged.
- `read_points` and `read_pcd` now warn, once per kind of file, when a file has columns they leave out (normals, labels, ...),
  and name `cloud_read`. What they return is unchanged. Reading compressed PCD is faster.
- New ops `contour_select` and `line_select`: contours and line segments by conditions on their features, for example
  `contour_select(contours, "closed and circularity > 0.8 and line_rms > 2")`. 45 features of a contour (length, area,
  roundness, direction, distance from the fitted line or circle, enclosing circle, tilted rectangle, crossing itself, ...)
  and 13 of a segment, each with unit, range and meaning in `contourfeat.CONTOUR_ITEMS` / `LINE_ITEMS`. The answer is a
  contour list that goes on into every contour op, with the numbers of the input, what was dropped and why. A value that
  does not exist is `nan`: an open contour has no area. Directions (`..._deg`) are degrees in (-90, 90], positive
  counterclockwise on the screen (`blob_features` turns the other way). `contour_features` / `line_features` return the tables.
- New op `line_parallel_pairs`: parallel segments in pairs, with distance and how far they lie side by side.
- `select_rows` is in the ledger too; there it returns a plain dict. Example: `examples/select_contours_and_lines.py`.
- The existing ops `select_contours`, `select_contours_xld` and `select_shape_xld` are unchanged (they count points).

### Groups found by themselves (1.3.6; the names are provisional)

- New ops that put the rows of a table into groups: points by coordinates, colour or normals, regions and contours by their
  features, anything with numbers. `group_kmeans(table, k)` for round groups, `group_mixture(table, k)` for long, tilted or
  overlapping ones, `group_density(table)` for crowds of any shape without saying how many (stray rows get no group; a
  radius that is not given is found and returned). Module `grouping`, NumPy and SciPy only.
- The answer holds one number per row, from 1 with the largest group first and 0 for none, so it goes into `select_rows`;
  a table of the groups (size, means, spreads); how sure each row is; and why a row has no group. The order of the rows does
  not change the answer, and `seed` fixes the random starts.
- Columns of different units are divided by a width each. The numbers are in `scales` of the answer and can be given;
  coordinates alone are used as they are. Angles go round; an angle whose period is not known is refused.
- `group_count(table)`: how many groups there are, or "unclear" with the reason. `group_assign(groups, table)`: new rows into
  groups made before. `group_pixels(image, k)`: pixels by colour as a label image. `group_labelimage(labels, groups)`:
  groups of regions back into the picture. `group_label_convert`: between "0 is none" (label images) and "-1 is none"
  (`euclidean_cluster`, point clouds).
- A million points in 8 groups took 1 to 4 s with k-means and 1 to 6 s by density, with at most 0.8 GB more memory.
  `docs/GROUPING.md` lists the older ops that make groups and what each is for. Example: `examples/group_parts.py`.

### Shapes, contours and conditions: found in the review before the release

- `shapes_relations` after an edit by hand: area, centre, extents, number of sides, the `segments` of a rectangle and the ends of an
  arc follow the row. `rms_px`, `coverage`, `certainty`, the grey levels and `within` stay as they were measured.
- `select_rows`: a column of whole numbers with a missing entry (`None` or `nan` in a list) stays whole, so labels above 2**53 are
  told apart, also by `near`, `like` and `nearest`. At equal distance `nearest(row, n, ...)` ranks the sample row first, then the lower row.
- `contour_features`, `contour_select`: `closed` with `close_gap=0` means the last point repeats the first; only the rounding of
  float64 is allowed (before: a gap of up to 1e-6 of the contour's size).
- `object_table`: `solidity` of pixels on one line counts the gaps; `hue_spread` is 1, not nan, when the hues cancel out.

### Every feature of every region in one table, and the choice by any of them

- New op `object_table(regions, image=..., features=...)`: one row per region, 175 items in the groups basic, shape, moments, gray, color, texture
  and pattern, for label images, label volumes and lists of regions that may overlap. Every feature of HALCON's `select_shape`,
  `select_gray`, `select_shape_proto` and `select_shape_std` has a counterpart; `docs/OBJECT_FEATURES.md` compares the definitions, shows
  the errors against formulas by size, and the times.
- Angles are in degrees, counter-clockwise, 0 to the right (`orientation_deg`, `direction_deg`, `rect_angle_deg`); the box is `row_min`, `row_max`,
  `col_min`, `col_max`. HALCON's names in radians are there when named, and a condition understands `row1`, `column2`. `contrast_gray` is the
  difference to the background up to 3 pixels around.
- A value that a region cannot have (the roundness of one pixel) is missing with a reason, never 0 or 1. Without `spacing` the table says that it
  is in pixels.
- New op `object_select(regions, "area > 200 and circularity > 0.8")`: ranges, `and` / `or` / `not` / parentheses, steps, the n largest, the most
  similar to a region, outliers. The numbers of the regions stay, every dropped region has its reason, unknown names are refused with the
  closest ones. Only what the condition needs is measured.
- New op `object_items`: name, unit, range and meaning of every item in seven languages. New op `object_suggest`: a condition from good and bad
  samples, which says how often one as good is found by chance.
- A million regions of one pixel: the basic items in about 0.3 s, a choice by area and place in 0.6 s, with no more than ten times the memory of
  the label image. The default table (49 columns) takes 2 s; its peak is the answer itself plus about three times the image.
- New command `fullseye objects labels.png --where "area > 200" --at x,y --area x,y,w,h --sort=-area --table t.csv --out kept.png`.
- Over MCP `object_select` takes the condition as text; it is limited to 400 characters of a fixed set and must parse before the op starts. The
  picture for the grey, colour and texture items cannot be passed there yet.
- `polygon_select_in` looks at the boxes of the polygons first: 10,000 polygons in 0.05 s instead of about 1 s. Same answers.
- Descriptions only: `blob_features` and
  `vol_region_props` say what their numbers are worth for one or two pixels, `select_shape` and `blob_select` name `object_select` for several
  features. Example: `examples/object_table_select.py`. Nothing that existed answers differently.
- `fullseye objects`: `--table` and `--out` are both written or neither, and the files before stay. `--threshold` cuts a 16-bit colour picture on
  its own scale.

### `realrun.moments_2nd_rel_invar`: `PHI2` corrected (the answer changes)

- `PHI2` is now `(M20 - M02)**2 + 4 * M11**2`, which stays the same when the region is turned, as an invariant must. It was
  `(M20 + M02)**2 + M11**2`, the formula that HALCON's reference printed up to version 12; from version 13 on it prints the one used now.
  Limits set on the old value have to be chosen again. `PHI1` and all other answers are unchanged. The description of `moments_3rd_invar` now says
  that it divides by `F**2.5` (independent of the size) where HALCON's reference prints `F**3`.

### The camera's view: from 3-D to the picture and back (`camview`, names provisional)

- `camera_model` holds one camera: intrinsics, lens distortion, picture size and pose. A pose is only accepted together with its convention (`axes`: OpenCV, OpenGL or ROS; `direction`: world to camera or camera to world). `camera_pose_convert` rewrites a pose, `camera_convention_find` finds the convention from points and their pixels, and `camera_conventions` lists which convention 19 existing functions use.
- `view_render` draws meshes, points, Gaussian splats and basic shapes at once and returns colour, depth, object number, face number, normal and 3-D position on the same pixels, also for a camera with lens distortion. A floor that passes under the camera is not lost.
- `view_points_to_pixels` tells a point behind the camera, beyond the range of the distortion formula and outside the picture apart.
- `view_pixels_to_points`, `view_pixels_to_rays`, `view_region_to_points` and `view_box_to_floor` go from pixels, regions, contours and detection boxes to 3-D. What has no answer is NaN with a reason.
- `view_ray_hits` returns every surface a pixel looks through, nearest first, with object and face number.
- `view_region_to_points(one_surface=True)` keeps one flat face, so the side of a part no longer widens its top, and the size is measured on the fitted plane (`extent`, with `extent_tol` = one pixel).
  With `at_xy` it is the face at that pixel, also a small one (from 2 x 2 pixels) in front of a large one, and at its border. When the depth
  of that pixel stands alone, the face around it is returned and `reason` says so; a face that is only one pixel wide in the picture gives no
  points and a reason, never another face.
- A lens whose distortion formula folds back, tangential terms included, is used up to the fold only: beyond it `in_lens` is False.
- `view_pixels_to_points(sample="plane")` is exact on a plane for images of the distance along the ray (`depth_kind="range"`) too.
- `radius_px` of points is a true radius: a pixel is drawn, and hit, when its centre is within it. Below 0.71 a point can fall between the
  pixel centres; `radius_px=0` draws every point in the one pixel it falls into.
- `view_carry_to_points`, `view_carry_to_faces` and `view_carry_to_image` carry label numbers or colours from any number of pictures to points, faces or another camera. Numbers are never renumbered, hidden points stay undecided (-1), and the number of pictures that disagree is returned. `view_visible_points` tells which points are seen and why the others are not.
- `view_visible_share` splits every object into seen, hidden (and by which object) and outside the picture.
- `view_point_uncertainty` turns errors of pixel, depth, focal length, image centre, rotation and position of the camera into the error of the 3-D position, with its direction and main cause, also for a camera with skew or lens distortion.
- On a plane (`planeconv`): `plane_frame` fits or takes a plane and fixes its axes, `plane_points_to_xy` and `plane_xy_to_points` go down to it and back, `plane_points_to_polygon` outlines points with notches and holes, `plane_polygon_to_region` and `plane_region_to_polygon` go to pixels and back without losing one, and `plane_polygon_to_points` returns to 3-D contours and points.
- Flat shapes and solids (`solidconv`): `mesh_extrude_polygon` and `mesh_revolve_polygon` turn an outline with holes into a closed mesh, `mesh_cut_by_plane` cuts a mesh with any plane and returns closed rings and lines that do not close separately, `mesh_shadow_region` drops the shadow of a mesh onto a plane, and `mesh_from_shape` builds a box, ball, cylinder or flat plate where it stands. A section is the same wherever the part lies, also 10^9 units from the origin, and thin holes are recognised as holes.
- These operators are in the typed ledger (`opscamview`, `opsplaneconv`, `opssolidconv`) with a new kind `camera`. All these names are provisional and read from one table.
- Example `camera_click_to_grasp.py`: click a part, get its position and direction, draw them back on the picture.

### The buttons and the small pictures of a window

The buttons of a result window can stand on top, at the bottom, at the left or at the right, and so can the small pictures of the last results. Each can be hidden
like the task bar of Windows: a thin line stays, and they come over the picture when the mouse is at that edge, without moving or scaling the picture. Choose it in the
menu under View, with the right mouse button on the buttons or the small pictures, or with the small button at their end. The choice is remembered for all windows.
Details: `docs/WINDOW_KINDS.md`.

The cube of a 3-D window can stand in each of the four corners and hide there in the same way: menu, View, the right mouse button on the cube, or the small sheet
at its top right.

### Hide what lies over the content

A result window lists what it lays over its content now (mark, selection, numbers and outlines of regions, colour bar, legend, scale bar, axes, names, dimensions ...), and
each can be hidden: right mouse button, "Laid over the content", or the menu under View. The eye beside the pin, or H, hides all of it and brings the same combination back.
"Tidy for a screenshot" (Shift+H) hides the buttons, the small pictures and the cube, too; Esc, the right mouse button or the eye bring them back. The same from
programs: `show(x, overlays="none")`, `windows("overlays", "W1", what="legend off")`, `fullseye windows overlays W1 tidy`, and in MCP.

Only the drawing changes, never a number or the original picture. A copy "as seen in the window" leaves out what is hidden, and says so in one line when that is
the colour bar, the legend or the scale bar. Details: `docs/WINDOW_KINDS.md`.

### Which features change when a part is turned

- `object_items` has new columns: `turning` (`same`: keeps its value; `turns`: gets another one, like `width`, `extent` or the texture items;
  `follows`: a place or an angle), `instead` (what to take in place of an item that turns), `wobble_10` ... `wobble_300` (how far the pixels alone
  move an item that keeps its value, for parts 10 to 300 pixels long), `mirrored` and `scaling`. The classes are compared with drawn parts in the tests.
- `object_suggest(..., turned=True)` and `fullseye objects --good ... --bad ... --turned`: the parts lie in any direction, so items that change are not
  proposed. The default proposes what it did before, and now warns when the good samples lie in different directions and the condition uses such an
  item. `turn_risk` in the answer names these items, and those whose limit is closer to a sample than turning alone moves the value.
- The definitions of `moments_*_invar` now say it: the same at any size (the third moments not even that), but changed by turning.
- `docs/OBJECT_FEATURES.md`: "When the parts lie in different directions".

### Conditions on regions without knowing the names

The table of regions has a list of all names (Ctrl+M): heading, name, smallest and largest value, meaning; a click writes the name into the condition. "Build a
condition" (Ctrl+B) makes one in rows with a histogram and handles, and says how many regions remain; the right mouse button on a value makes one from it. While
typing, names and signs are offered in the language of the window, and a wrong name is put right with a click.

The field takes plain words as well, `面積が200以上で、丸い順に3個` or "area at least 200 and no holes", shows how it read them and how many regions remain, and Enter takes that.
Fixed rules on this computer, no AI model; what is not clear is asked back.

The span in a histogram can be taken with the mouse: an end, or all of it. A click opens the histogram large, Esc brings back what was before, Ctrl moves it finely.

The window now reads conditions with the same code as `object_select`, so `in [a, b]`, `top()`, `near()` and `then` work there, too. 217 conditions were compared:
none gave other regions than before. Details: `docs/WINDOW_KINDS.md`.

- The board shows a condition on the `number` of a region as text; it could not be opened.

### The search for operators answers everyday words

- `search_ops`, `op_find`, `fullseye_find_ops` and the search of Studio read everyday words in seven languages:
  `fullseye/data/PLAIN_WORDS.json` adds the technical words to a question (ぼけた → deblur). On the 111 everyday questions that were in
  view while the tables were written, `search_ops` puts the right operator first for 62 % (32 % in 1.3.5) and among the first five for
  90 % (58 %). On 359 other questions, kept closed and scored once, it did not improve: first for 52 % (53 % in 1.3.5, 60 % in 1.3.4),
  among the first five for 72 % (71 %, 72 %).
- `op_find` no longer comes back empty when no name matches: it adds the answers of `search_ops`, marked `match = "meaning"`, and
  every row has `next_call`, one line of Python. On the closed questions the right operator is among the first five for 46 % (20 % in
  1.3.5), and none comes back empty (44 % did). Such a question takes about twice as long (0.13 s against 0.07 s).
- `fullseye_find_ops` returns five operators at `limit=5` when there is no recipe (it returned three).
- The new operators of 1.3.5 and 1.3.6 (clouds, splats, groups, tables and choice of regions, cameras, planes, solids, shapes) are in the
  table of tasks, in English, Japanese, Chinese, Korean and German. A choice of regions by area or circularity now answers
  `object_select` first, `select_shape` second.
- `docs/SEARCH_TABLES.md`: how a new operator gets its words. A test names the operators that nobody has looked at.

### Modbus: a late answer is no longer taken for the next one

`ModbusTcpChannel` and `ModbusRtuChannel` (also behind `DigitalIO("modbus")`) took any answer for the answer to the last request.
After a timeout a write that the device refused could count as done, and a read could return the value of another address. Now the
answer has to fit the request. If it does not, or none comes, `CommError` is raised (after a timeout it is a `TimeoutError` too);
over TCP the connection is closed and the next call makes a new one. The message says that a write without an answer may have been
carried out. A read answered with too few or too many values is refused; before, it returned what there was. On a serial line the
next call after a failure waits until the line is quiet. A device that answers with another unit number than the one asked for is
refused now; before, its answers were taken: set `unit` to the number it answers with.

### The lines to a PLC

`signal_verdict` and `signal_result` never show a good part and something else at once, and a verdict that is not known or a
write that fails no longer leaves the "ok" of the part before. **In the PLC: all lines low means no verdict, not a good part**;
two good parts in a row cannot be told apart by these lines; and when the connection breaks the last verdict stays, so the PLC
needs its own time limit. If your program catches `CommError` or `OSError` around these calls, catch `DeviceError` too.

## 1.3.5 — 2026-12-28

### Defaults that changed since 1.3.4

**Change your code here:** if you passed `-phi` to `get_rectangle_pose` to make up for its direction, pass `phi` now. The angle is
clockwise on the screen, as in the other rectangle functions; with `-phi` the pose is turned to the wrong side.

| call | 1.3.4 | now |
|---|---|---|
| `get_rectangle_pose`, direction of `phi` | counterclockwise on the screen (not documented) | clockwise, as in the other rectangle functions |
| `apply_metrology_model`, rectangle with a side that has no edge point | a wrong rectangle | `params=None` and the reason; a program that uses `params` without checking stops |
| `tb_mat_cond`, `mathops.mat_cond` on a singular matrix whose smallest singular value is only rounding | a finite number, from 1e18 to 1e275 | `inf` |
| the same on a regular matrix with a condition number above about 1.1e15 | the number | `inf` |
| `sp_local_max_sub_pix`, `sp_local_min_sub_pix`, `sp_saddle_points_sub_pix`, `sp_critical_points_sub_pix` | positions depend on the CPU in the last bits | one answer; on images with flat steps points can move or appear |
| `sp_plateaus` / `sp_lowlands_center` on images above 200,000 pixels, such as a photograph of 512 x 512: number of points | 0 / 0 | 3812 / 1 |
| `lens_file_read`: a .zmx file of a 50.0 mm triplet that was cut off after `SURF 4` | a lens of 198.9 mm | refused |
| `apply`, `run_pipeline`: a masked array with masked entries (mean grey value of valid pixels 0.2) | the mask was ignored (0.55) | refused |
| `read_volume`: a .nii or .nii.gz file that was cut off | the missing part filled with 0 | refused |
| `read_raster`, `read_wav`, `read_audio`, `read_mesh` (ASCII STL), `read_las`: a file that was cut off | read in part, for some files | refused |
| `read_image` with OpenCV: a colour TIFF of 16 or 32 bits that stores its channels one after another | other values with every read | the values of the file |
| `read_image` without OpenCV, 16-bit grey file with values up to 4000: largest value | 1.0 (93 % white) | 0.0610 |
| `annotate_scale_bar`, `arrow`, `overlay_mask` and other drawing functions on a `uint8` picture of 128 | 1.0 (white) | 0.502 |
| the same on a `uint16` picture of 32767 | 1.0 (white) | 0.500 |
| `apply(image, "measure_pairs")`, `apply(image, "measure_pos")`, also in pipelines | the result of `m1_measure_pairs` / `m1_measure_pos` | refused |
| `blob_seeds`, `h=3`, a side peak 1 above its saddle: seeds | 2 | 1 |
| `blob_seeds`, `h=2`, 100 random pairs of touching discs: pairs with a wrong number of seeds | 40 | 0 |
| `blob_split`, two equal discs of radius 28 at a distance of 52: areas | 2284 / 2569 | 2437 / 2416 |
| `lines_gauss` with `b >= 0.75`: largest distance of a point from a straight line 2 to 5 pixels wide | 6.0 px (bright line), 4.0 px (dark line) | 0.13 px |
| the same, bright line 80.8 px long and 2 px wide: number of lines, total length | 2, 183.1 px | 1, 80.8 px |
| `shaded_relief`, `colorize_height` with the default light from the north-west: mean brightness of steep north-west slopes of a terrain model | 0.38 | 0.92 |
| `fit_circle3`, `fit_sphere3`, circles of `apply_metrology_model`: arc of 91 degrees, true diameter 325.20 | 324.28 | 325.20 |
| the same on half circles with 20 % outliers, true diameter 200: mean error of the diameter | 3.0 | 5.0 |
| the same: time for 60 points / 100,000 points | 0.15 ms / 12 to 17 ms | 0.3 to 0.8 ms / 65 to 80 ms |
| `pod_hitmiss_fit`, ten inspectors of NASA/TM-20220013822: mean `a90_95_lr` (published 0.212) | 0.202 | 0.211 |
| `cooc_feature_matrix`: energy | 0.199 (the square root) | 0.040 |
| `read_image` and the command line without OpenCV: grey TIFF of unsigned 32 or signed 16 bits, largest error (white = 1) | 1.0 | 0 |
| the command line without OpenCV: grey float TIFF with values from 0 to 1 | black or white only | the values of the file |
| the command line with OpenCV: grey TIFF of signed 16 bits | -1 to 1 | 0 to 1, as `read_image` |
| `lens_file_write`, last distance of a biconvex lens (radii 60 mm, 5 mm N-BK7), object at 200 mm, last `t` open | 57.21 mm | 81.50 mm |
| `lens_file_write`, last distance of a system with last `t` 50 mm and `image_mm` 58 | 50 mm | 58 mm |
| `lens_file_write`, a system with `zernike_sag` | written without it | refused |
| `lens_file_write`, N-BK7 with an index offset of +0.002, index after reading | 1.5168 | 1.5188 |
| `lens_file_write`, an altered glass that a model glass cannot follow within 1e-4 | written as the catalogue glass | refused |
| `tolerance_monte_carlo`, `worst` MTF at 20 cycles/mm of a singlet with 2 % radius tolerance (40 trials, limit at least 0.1) | 0.811 (the best) | 0.007 (the worst) |
| `tolerance_analysis`, `worst` focal length | the longest | the one farthest from nominal |
| `tolerance_monte_carlo`, focal length of `worst_trial` with limits 99.9 to 105 mm (3 % radius tolerance, 60 trials) | 102.97 mm (passes) | 97.03 mm (fails) |
| `tolerance_analysis`, `d_rms_spot` for a tilt or a decentre with the object on axis | 0 | the mean growth of the two sides |
| `tolerance_sensitivity`, allowed tilt of the flat rear of an f/12 singlet for 1 um more spot | unlimited | about 1.15 degrees |
| `tolerance_sensitivity`, allowed radius error of the rear of an f/4 plano-asphere at focus, for 2 um more spot (row tolerance 0.5 %) | 4.39 % (0.102 % in the first correction) | 0.0215 %, as an own ray trace gives |
| tolerance row `irregularity_fringes` = 1, peak-to-valley wavefront error of an N-BK7 surface | 0.51 waves | 0.26 waves |
| tolerance row `group_tilt_deg` = 1 on a 20 mm thick lens (radii 50 mm, n = 1.5), height of the axial ray at the image | -0.070 mm | -0.209 mm |
| `tolerance_table`, default 1 % radius tolerance and an override of 0.1 % with its own `id` for the same surface | two rows, 1.0 and 0.1 | one row, 0.1 |
| `trace_sensor_rays`, miss of the returned ray on a lens with `a2` = 1e-3 / `odd` = (0, 1e-4) | 0.0031 / 0.00033 mm | below 1e-9 mm |
| `itof_multipath_separate`, a wall at 9 m seen with 8 frequencies from 20 to 90 MHz | 7.64 m | 9.00 m |
| `irradiance_map` under `solid_angle_light`, half angle 10 / 30 / 60 degrees, L = 1 | 0.0955 / 0.842 / 3.142 | 0.0947 / 0.785 / 2.356 |
| `fiber_mode_field_diameter`, core radius 1 um, V = 0.6 / 0.7 | 40 / 40 um | 363.8 / 83.2 um |
| `fiber_mode_field_diameter`, V = 0.4 | 40 um | refused |
| `render_through_lens`, a white wall 2.8 mm off axis through a lens that cuts no light, relative to the centre | 0.843 | 0.993 |
| `render_through_lens`, a white wall 6 degrees off axis through a doublet cut by its rear surface (radii 10 and 8.5 mm), relative to the centre | 0.91 | 0.98 (true: 0.98) |
| `bokeh_shape`, vignetting factor of a lens that cuts no light | 0.958 | 1.0 |
| `apply_metrology_model`, mean error of the sides of an 80 x 40 px rectangle at noise 0.1 (contrast 1) | +0.45 px | below 0.05 px |
| `gen_contour_polygon_rounded_xld`, corner of a square with radius 10 | straight cut, up to 2.9 px off the arc | arc |
| `gen_contour_polygon_rounded_xld`, two arcs longer than their common edge | crossing outline | refused |
| `register_image`, median error of a shift by a part of a pixel (noise 1 %) | 0.19 px | 0.05 px |
| `elliptic_axis_xld`, `orientation_xld` for a rectangle given by its four corners | arbitrary | from the area moments: 2/sqrt(3) times the half sides, along the long side |
| distance to an empty region or contour (eight functions of `geometry2d`) | 0 (reads as contact) | infinity |
| `distance_cc_min_points`, two long straight contours 2 px apart with corner points 30 px apart | 30.07 px | 2 px |
| `dm_locate`, corner error of a symbol with 6 px modules and 0.9 px blur | up to about 0.5 px | below 0.12 px |
| `find_ncc_model(subpixel="interpolation")`, largest error for a slanted spot | 0.24 px | 0.06 px |
| `hough_line_trans_dir`, votes more than half a cell from their line | 2137 of 3000 | 0 of 3000 |
| `line_orientation`, a horizontal line given from right to left | 180 degrees (as pi) | 0 |
| `get_region_thickness`, strips 1 / 3 / 5 px wide | 2 / 4 / 6 px | 1 / 3 / 5 px |
| `fit_line`, `angle_deg` of a vertical line | -90 or +90, by rounding | +90 |
| `write_volume("scan.NPY", v)` | a file of 0 bytes, no error | the volume |
| `write_volume("a.nhdr", v)` beside an `a.mhd` and its `a.raw` | the samples of `a.mhd` are replaced | the samples go to `a.nhdr.raw` |
| `read_volume("a.nii.gz")` beside an `a.nii` | the samples of `a.nii` | the samples of `a.nii.gz` |
| `read_volume("a.hdr")` without `a.img`, beside an `a.nii` | bytes of `a.nii` as samples | refused |
| `vector_to_rel_pose`, right poses of 1400 simulated camera pairs | 303 | 1383 |
| `reconst3d_from_fundamental_matrix`, right results of 1500 simulated pairs | 392 | 1485 |
| `refine_surface_model_pose(model, scene, R, t)` with the exact start pose | identity and 0 | `R` and `t` |
| `volume_object_model_3d_relative_to_plane`, a box given by its corners standing on the plane | 0 | its volume |
| `poisson_lite` with an even grid size, offset of the surface | 0.98 voxel per axis | 0.02 voxel |
| `alpha_shape_mesh`, order of the corners in a triangle | ascending numbers, mixed directions | outwards |
| `smallest_box3`, `smallest_sphere3` of a cloud about 1e-6 in size | box up to twice the volume | same as for size 1, scaled |
| `elevation_map(points, bounds=...)`, points outside the bounds | counted in the border cells | left out |
| `paint_xld`, `project_shape_model_3d`, `render_object_model_3d`, points outside the picture or behind the camera | drawn | not drawn |
| `distance_object_model_3d` with an empty cloud | 0 | infinity |
| `reconstruct_surface_structured_light`, pixels with a disparity of half to one period | no depth | depth |
| `edges_object_model_3d`, up to `k` (12) points in a plane | all points are edges | none |
| `prepare_object_model_3d`, fewer than `k` (8) points | normal (0, 0, 1) | the normal of the points; 1 or 2 points refused |
| face numbers such as 1.9 in six mesh functions | cut to 1 | refused |
| `msa_gauge_rr(table, tolerance=8)`, `pct_tolerance` for the 90 AIAG readings | 3.78 % | 22.68 % (every value times 6) |
| `optical_flow_mg`, a texture of 256 x 256 moved by 6 pixels, median | 4.4 | 6.0 |
| `octave_spectrum(fraction=4)`, power of a 1 kHz sine of amplitude 1 | 0 | 0.5 |
| `stft(scaling="density")`, power of a constant signal of 1 | 1.67 | 1.00 |
| `order_spectrum`, a vibration of amplitude 1 at the highest order | 2.0 | 1.0 |
| `spectral_kurtosis`, `noise_sigma` for 509 frames with the default window (measured on noise: 0.102) | 0.177 | 0.104 |
| `radial_power_spectrum`, peak for stripes every 8 pixels, 256 x 256 | 0.1211 | 0.1250 |
| `radial_power_spectrum`, peak for 0.0625 cycles per pixel along the long side of 128 x 512 | 0.243 | 0.0625 |
| `radial_power_spectrum`, number of bins for 128 x 512 | 264 | 363 |
| `read_envi`, a band at 20000 1/cm (`Wavenumber`) | 20000 nm | 500 nm |
| `read_envi`, a unit that is no wavelength (`Index`) | taken as nm | no wavelengths, a warning |
| `gum_expanded`, one component with 15 degrees of freedom, `dof_used` | 14 | 15 |
| `crlb_gaussian`, a peak of width 1e-6 | refused | the same bound as for width 1, in the unit of `x` |
| `noise_distribution_mean`, noise 0.1, 2 / 5 / 20 pictures | 0.056 / 0.084 / 0.096 | 0.100 |
| `noise_distribution_mean`, one picture | 0 | refused |
| `write_video("x.gif", fps=60)` / `fps=15`, stored rate | 100 / 16.7 | 50 (with a warning) / 14.3 |
| `dsp.resample`, a burst of 1000 samples from 44100 to 48000 Hz, largest error | 0.035 | below 1e-7 |
| `wiener_filter`, object at column 34, blur 9 pixels long | at column 26 | at column 34 |
| `harmonic_interpolation`, a hole at the left border of a grey 0.5 picture with a white right border | up to 0.91 | 0.5 |
| `tf_radon_sinogram` / `xsk2_radon`, an object at the side of a 48 x 96 picture, empty rows of 48 | 33 / 48 | 0 / 0 |
| `iv_motion_deblur`, weights of a horizontal blur of 3 pixels | 0.25, 0.5, 0.25 | 1/3 each |
| `inpainting_aniso`, a hole of 8 x 8 in a linear ramp, largest error | 0.54 | below 0.01 |
| `tm_radon_forward` with 13 views, then `tm_fbp_reconstruct`, object at (64, 102) | (59.8, 100.7) | within 1 pixel |
| `harmonic_interpolation`, `inpainting_ct`, `inpainting_ced`, `inpainting_mcf`, a hole of 56 x 56 in a linear ramp, largest error | 0.37 to 0.52 | below 0.001 |
| `iv_gradient_inpaint(a=1)` on a linear ramp of 256 x 256, largest error | 0.17 | below 0.001 |
| `sigma_image` on a step from 0 to 1, values next to the step | 0.33, 0.67 | 0, 1 |
| `xsp_chamfer_dist` on shapes with slanted or round borders | chessboard distance | city-block distance |
| `local_bimodality(b=0)`, a random pattern of height 0.001 on 0.9, median | 0.977 | 1.000 |
| `ph_coherence_enhancing_diffusion`, `ph_total_variation_flow`, pixels near the border | spots | as if the picture were mirrored |
| `xcv_watershed_markers` on a plain 64 x 64 picture, marked pixels | 252 | 0 |
| `xsk_struct_coherence`, two crossed waves of amplitude 0.2 and 0.12 | 0.778 | 0.471 |
| `xwt_directional_detail`, mean distance of the marking from a step | +0.71 pixels | -0.29 pixels |
| `xsk3_peak_local_max` on the camera photograph, number of peaks | 1490 | 1599 |
| `sk_wavelet` on a plain picture | error, or the fallback | the picture |
| `polar_trans_image` on a plain picture that is wider than high | a few dark pixels | plain |
| `polar_trans_image_inv` | nearest pixel | bilinear |
| `xsk3_is_low_contrast(a=1)`, a picture using 0.8 of the range (limit 0.45) | low contrast | not low |
| `xsp_cspline_smooth`, strength left of a fine pattern | 0.545 | 0.455 |
| ten operators that wrap SimpleITK and OpenCV, number type of the result | `float32` | `float64` |
| `sk_rolling_ball(a=1)`, a disc of height 0.6 and radius 10 | 0.00 | 0.59 |
| `sk_sauvola`, `var_threshold`, constant R of the formula (0.2 to 3 % of the pixels change) | 1.0 | 0.5 |
| `color_rule_mask` with a rule centred on hue 0, a red at 358 degrees | not matched | matched |
| `xwt_mra_component` on a picture 500 pixels wide | error, or the fallback | computed |
| `sk_entropy_feat` of the camera photograph after a blur | 18.0 | 7.07 |
| `xmh_majority`, a pixel with 4 of 9 neighbours set / a full picture, border pixels | 1 / 0 | 0 / 1 |
| `bundle_adjust_mosaic`, pictures without a pair to the first one | no movement | placed through their neighbours |
| `sp_lowlands_center`, `sp_plateaus` on a picture of 500 x 520 | nothing | the spots |
| `hx_nonmax_dir`, a slanted edge | a thick band | thin, like a straight one |
| `gen_grid_rectification_map`, last rows and columns | 0 | the measured place |
| `exhaustive_match_mg`, an object that touches the lower or right edge | found elsewhere | found |
| `moving_average(window=5)` on 4 frames, frames averaged | 4 | 3 |
| `histo_2dim` on a picture from 0 to 255 | a nearly empty table | refused |
| these 13 operators on a plain picture with rounding errors | a pattern from 0 to 1 | plain |
| `sfs_pentland`, `sfs_orig_lr`, `sfs_mod_lr` with a given `slant` | not the height | the height |
| `select_matching_lines`, two nearly horizontal lines 2 degrees apart | different | match |
| `crop_rectangle2` with half lengths of 5.4, distance from the centre | 0.4 pixels | 0 |
| `tile_channels(mode="vertical")` | row by row | column by column |
| these four operators on a picture of 1 x 100 | error, or the fallback | computed |
| `tile_images_offset` with a negative offset | error or wrong place | the visible part |
| `classify_image_class_gmm(thresh=...)` | no effect | unlikely pixels are -1 |
| `smallest_sphere_object_model_3d`, points on a sphere of radius 25, half of it measured more densely | 37.3 | 25.0 |
| `smallest_sphere3`, 100,000 points on a sphere | out of memory | the answer, in 0.02 s |
| `smallest_sphere_object_model_3d`, `simplify_object_model_3d`, `area_object_model_3d`, `volume_object_model_3d_relative_to_plane` with a NaN or infinite point | NaN, a wrong number or an unclear error | refused, with the number of such points |
| `area_object_model_3d` (`objmodel3d`), 10,000 points on a sphere of radius 25 | 107252 | 7849 (true 7854) |
| `area_object_model_3d` (HALCON name), a flat sheet of 100 x 100 | 0 | 10000 (one side) |
| `area_object_model_3d`, vertices with faces | not possible | the sum of the triangles |
| `volume_object_model_3d_relative_to_plane`, only the top of an L, 7399 mm2 and 20 mm above the plane | 0 | 148280 mm3 (true 147980), and a warning |
| `volume_object_model_3d_relative_to_plane`, vertices with faces | not possible | the volume between the faces and the plane |
| `get_region_polygon`, a U-shaped region, a ring or two parts | border pixels sorted by angle, one tangled line; `tolerance` had no effect | the outline of the largest part with `tolerance` applied, and a warning for holes and other parts |
| `mesh_volume`, `voxelize_solid` with an open mesh | a number without a word | the same number and a warning |
| the function behind the HALCON names `smallest_bounding_box_object_model_3d`, `register_object_model_3d_pair`, `register_object_model_3d_global`, `fit_primitives_object_model_3d` | `pcseg.obb` (not the smallest), `registration.icp` (needs a start), `registration.point_to_plane_icp` (one pair), `pcseg.fit_plane_ransac` | `measure3d.smallest_box3`, `feat_shot.register_shot`, `pose_graph.optimize_pose_graph`, `ransac_fit.ransac_plane` |
| `voxel_to_mesh`, a solid that touches the edge of the volume | an open mesh without a word | the same mesh and a warning |
| MCP `fullseye_pipeline` that ends in a number (`otsu`, `count_obj`): `handle` | the region that was counted, beside the type and value of the count | the count; the region is `last_array_handle` |
| the same with `dry_run=true`, steps that the run would refuse | a plan without an error | an error with the reasons (`valid`, `errors`), and the plan |
| the same with `vision="thumb"` and a good result | no preview | one preview |
| MCP pipelines: a stage without `inputs` after a stage that waits for a later one | refused, or the type of the wrong stage | it waits for the stage before it |
| MCP `fullseye_load_stack` with colour pictures or arrays that are not (H, W) | a stack of the type for grey frames | refused, with what to do |
| MCP `fullseye_load_image(force_color=true)` of a grey `.npy`; of an array that is neither grey nor RGB | grey; the array as it is | (H, W, 3); refused |

### Windows for more than pictures

- `search_ops("show the point cloud")`, and the same request for a film or a diagram, is answered with the way to show it.
- MCP: when a call passed two or more arrays of more than 1 MiB each, some operators received the last array in place of every one of them. Each array now has its own file. An array of shape `()` keeps its shape on the way
  to and from the separate process, and the examples of `inspect_batch` and `judge` that the search proposes run as they are written. The heading below a picture in an Excel report is clear of the picture.
- `fullseye.show`, `fullseye show FILE` and the MCP tool `fullseye_show` also open text, tables, numbers with limits, graphs, 3-D content with a viewing
  cube, diagrams, lenses with their light paths, films, distributions of a picture (`--kind histogram`), regions with their features and processing
  times. All follow the same rules for name, place, copying and saving; `docs/WINDOW_KINDS.md` lists them.
- `fullseye windows do NAME WORDS` (MCP: `action="do"`) does in a window what the mouse can do there; `help` lists the words.
- False colours: `--lut turbo --range 0,2.5` for `show`, `apply` and `pipeline`, `lut` and `range` in Python and MCP. A bar beside the picture shows the
  colours, values, unit and histogram; its two ends can be dragged. Values outside the range and NaN have colours of their own. The
  numbers and saved files stay as they are; a name such as `a.shown.png` saves the coloured picture with its bar.
- `fullseye apply OP in.png --time --limit 20ms --show` measures the computation. The criterion is written beside the result: 99 % of the runs keep the
  limit (below 100 runs: every one), or `--rule every`: one run over it fails. A missed limit gives the exit code 4. MCP: `timing=true`.
- The table of features and the picture belong together: a click on a region selects its row and moves the table there, a row outlines its region; Ctrl adds
  and removes. Regions may lie on top of each other (a list of masks or contours, a contour dictionary, a bool array (regions, height, width)): further
  clicks at the same place go from the smallest region to the largest, and the selected one is outlined whole. `--labels 3,7` shows only these regions;
  `fullseye windows` lists the selected numbers and all regions at the last click. A program does not change what the person has selected
  unless it says `select 5 anyway`. A picture window with the same file and size is linked as well.
- Tools for regions beside the six buttons of the table of features: move, select by a click, select with a rectangle (Esc goes back), whole or touched regions, remove the
  selection. Other windows do not have them. By command: `select area 10,20,300,200 touch`, `tool frame`. A narrow window folds them into "…".
- The table of features sorts by a click on a name (largest first, smallest first, as it was), Shift + click adds a second column, `--sort area:desc,rect_length:asc`
  does it by command. Values that are missing stay last; copies and files have the order that is seen.
- `--features area,circularity` (or a set: `shape`, `grey`, `all`) says which features the table shows. A program does not change features that the person has
  chosen unless it says `columns area anyway`; the status line says when the table is sorted by a hidden column.
- Histograms have no gaps that the picture does not have: the bars of the chart, of the colour bar, of the table of features and of the values in Studio begin
  between two steps of the values, also for 8, 10, 12 or 16 bit pictures that were divided to 0..1.
- The window for features takes up to 2 million regions (500,000 before), also of one pixel each. Where regions are smaller than a point of the screen
  it shows how dense they are, without outlines, and says so; no single pixel is lost. Copying and saving a long table goes on beside the window, Esc gives
  it up. `fullseye windows` lists the first 20 selected numbers and how many there are (200 before).
- The names of the features in conditions, commands and files are `rect_length`, `rect_width`, `orientation_deg` and `rect_angle_deg` (counter-clockwise from the
  x axis); the headings stay Length, Width and Orientation. `width` or `length` in a condition is answered with the name that is meant.
- A region of fewer than 3 pixels has no perimeter, no box, no axes and no direction, one of fewer than 9 pixels no circularity, and a square or a disc has no
  direction: the table of regions shows a dash. Such rows come last when sorted, do not meet a condition on that feature, and the line at the foot says how many they are. Area, position, size and
  grey values are given. A million regions of one pixel are measured four times faster.
- The numbers of the regions in the picture are automatic now: each has room, a small region gets it beside it with a line, and the line at the foot says how
  many are shown. A button (N), the right-click menu, `numbers auto|on|off` and `--numbers` set the same; up to 20 selected regions and the one under the
  mouse always have theirs; of more selected ones those with room, from all over the picture. `regions outline|fill|off` (O) changes how the regions are drawn.
- Every window begins with a menu button (three lines, F10): all that the window can do, with names, drawings, keys and checks, from the same actions as the
  buttons and the right mouse button. The row of buttons is shorter: zooming in and out, removing the selection and the scales of the histogram are in the menu.
  It takes the place of "…" in narrow windows, where the tool in use stays visible.
- "Choose features" (Ctrl+K) in the window for features: all of them in groups with search, unit and description, the order by dragging, sets with a name. The
  choice is seen at once and stays for the next result and the next window (`windows.json` in the folder for data of the user). The names of the sets work in
  `columns NAME` and `--features NAME`, too. "Copy as CSV, all features" takes also those that are not shown.
- A picture window that a table of regions belongs to gets the same tools: select by a click, by a rectangle, the rule, the numbers. MCP `fullseye_show` takes
  `labels: [3, 7]` for the table of these regions.
- One type for drawings, `fullseye.Drawing` (`docs/DRAWING_FORMAT.md`), saved as JSON, SVG, PDF or picture.
- The searches answer "show a flow chart", "show in false colours", "show the light path", "play a film" and "show the processing time".

### Defaults of the windows that changed since 1.3.4

- `apply` and `pipeline` with `--show`: a number at the end also opens a window of its own.
- `show` refuses an option that the kind does not have (it was ignored).
- The words along the top of a 3-D window (front, back, ...) are replaced by the viewing cube.
- A `.json` file that holds a drawing opens as a diagram and not as a table.
- `fullseye.show(3.02)` shows the number (it was a `TypeError`).
- MCP: `what` of `fullseye_windows` is free text; the minimal profile no longer lists `zoom` and `view` of `fullseye_show`.

### Shapes of one picture: recognise, redraw, annotate and draw

- New ops `detect_shapes` and `shapes_relations` (module `shapefeat`). `detect_shapes(image)` finds circles, ellipses,
  rectangles with or without rounded corners, slots, polygons and open paths, and returns one table with their sizes
  in pixels, or in millimetres when the scale is given. The table also holds the relations, such as equal diameters,
  pitches and bolt circles. `shapes_relations` works the relations out again after the table is edited.
- New ops `shapes_image`, `shapes_text`, `annotate_shapes`, `annotate_shapes_layout` and `shapes_drawing` (module
  `shapedraw`) work from that table alone. They redraw the picture, describe it in text, write names and sizes on the
  picture, and make a dimensioned drawing for `drawing_svg` and `drawing_dxf`.
- Example: `examples/shape_recognition_redraw.py`.

### `sp_local_max_sub_pix`, `sp_local_min_sub_pix`, `sp_saddle_points_sub_pix`, `sp_critical_points_sub_pix`: the same points on every CPU

- The 3x3 quadratic fit used `np.linalg.pinv`, whose rounding depends on the LAPACK build, and applied it as a
  matrix product, which BLAS sums in an order of its own. It now uses the exact matrix of 36ths that `pinv`
  approximates, sums the integer weights times the samples in a fixed order and divides by 36 at the end.
- Sub-pixel positions can change in the last bits. On images with flat steps, where the old rounding broke ties,
  points can move or appear. `tools/subpix_36_diff.py` prints the before/after table.

### `tb_mat_cond` (`mathops.mat_cond`): `inf` for every singular matrix, not only the exactly singular ones

- A smallest singular value at most `4 * eps` times the largest now counts as zero. Before, a rank-deficient
  matrix got a rounding-sized one, and the finite answer (from 1e18 to 1e275 here) changed with the LAPACK build;
  a constant 0.3 matrix gave `inf` and a constant 1/3 matrix 2.8e275.
- A regular matrix with a condition number above about 1.1e15 (`1 / (4 * eps)`) now gives `inf` too. For example
  `diag(1, 1e-16)` is regular with condition number 1e16; 1.3.4 returned 1e16, now it is `inf`.
- Matrices with a condition number below that give the same answer as in 1.3.4, also
  when they are large (the `max(m, n) * eps` rule of `numpy.linalg.matrix_rank` would cut a 512 x 512 matrix at
  8.9e12). `tools/mat_cond_rank_diff.py` prints the before/after table.

### Faults that an AI met as a new user

- 16-bit grey pictures are read correctly without OpenCV, as in a plain `pip install fullseye`. `read_image`, the MCP loader
  and the reader of bytes clipped them to white; they now divide by 65535, as with OpenCV.
- Functions that draw on a picture (`annotate_scale_bar`, `arrow`, `overlay_mask`, `compare_frame`, `draw_line` and the others)
  take `uint8` and `uint16` pictures on their full scale. They clipped them to white. Masks of zeros and ones and float
  pictures are drawn as before.
- `blob_seeds` gives a seed only to a peak that stands `h` above its saddle, and `blob_split` no longer favours the higher
  label number. Both now agree with the definitions and with scikit-image. Counts and areas of touching objects change.
- `apply`, pipelines and the command line refuse the names `measure_pairs` and `measure_pos`. These are operators for `op_run`;
  under their HALCON name another operator ran. Its own names, `m1_measure_pairs` and `m1_measure_pos`, work as before.
- New warnings, once per operator, without a change of a result: a float picture of 0..255 (divide by 255), and a label
  picture that is read as a mask and loses the labels up to 0.5.
- The search (`search_ops`, MCP, Studio) understands everyday requests in English and Japanese in any word form, and finds
  public functions such as `inspect_batch` by name. The MCP help tool answers for every operator; in the installed package it
  failed for 888 of 3,854. `fullseye has` lists the typed operator of a name too.
- Refused inputs and chains end the command line in one line instead of a traceback. The unit of a parameter such as
  `mm_per_px` is shown as mm/px. The text of `separate_touching` says that it is for volumes only.

### `lines_gauss`, centre-line mode (`b >= 0.75`): the points lie on the line

- Points at the ends of a line could lie several pixels beside it, and a bright line came back as the two flanks next
  to it. Dark and bright lines are now both traced along their centre. Points without a line centre and pieces of fewer
  than 5 points are left out, so pictures with much texture give fewer and shorter lines.
- The strength threshold `a` is shared by dark and bright lines, relative to the strongest of either kind.
- The default mode (`b = 0.5`) gives the same answer as before.

### Four corrections found with measured data

- `shaded_relief`, `colorize_height`: the light came from the wrong side. With the default azimuth 315
  (north-west) the south-east slopes were lit and a hill looked like a hole. On a real terrain model
  the steep north-west slopes go from a mean brightness of 0.38 to 0.92, and the result equals
  `dem_hillshade(method="central")` to 2e-15. Every picture that is not flat changes.
- `fit_circle3`, `fit_sphere3` and the circle of `apply_metrology_model`: the radius came out too small on
  a short, noisy arc or cap. The algebraic (Kåsa) result now only starts a geometric least-squares fit.
  On the 90 NIST circle and sphere sets the largest diameter error goes from 1.02 mm to 4e-8 mm (an arc of
  91 degrees, diameter 325.20: 324.28 before). Full circles hardly change. With outliers the fit is not
  robust, before or after; on half circles with 20 % outliers the mean diameter error (true diameter 200)
  grows from 3.0 to 5.0: use a RANSAC fit there. On an arc of 10 degrees the radius can now come out far
  too large, where it used to come out far too small. A fit of 60 points takes 0.3 to 0.8 ms instead of
  0.15 ms, 100,000 points 65 to 80 ms instead of 12 to 17.
- `pod_hitmiss_fit`: the likelihood-ratio bound `a90_95_lr` was too small on small samples. It now uses the
  critical value chi2_1(level) (3.841 at 95 %) instead of chi2_1(2 level - 1) (2.706). In simulations it is at
  or above the true a90 in 95.6 % of the data sets with 60 flaws (92.1 % before) and 96.9 % with 300 (94.6 %).
  The ten inspectors of NASA/TM-20220013822 give a mean of 0.211 (0.202 before; published 0.212). The Wald
  bound `a90_95` (0.193 there) and the signal-response fits (`pod_from_ahat`) do not change.
- `cooc_feature_matrix` returned the square root of the energy. It now returns the angular second moment (the
  sum of squares), as its description says and as HALCON defines Energy: 0.199 becomes 0.040. Every value but
  0 and 1 is squared, so set thresholds again; the square root of the new value is the old one.

### New warnings, results unchanged

- `camera_calibration` warns when the points show lens distortion, which its closed form ignores, and
  returns the size of the smooth misfit as `systematic_residual_px`. On Zhang's published data it is 1.05 px
  (fx 872 against the published 832.5). No warning on 2,565 simulated sets without distortion.
- `icp_point2plane` without `trim` warns when more than 5 % of the source points end far from the destination,
  and suggests a `trim`. It warns on all four pairs of the Stanford bunny scans tried (11.55 degrees off for
  the worst, 0.35 with the suggested value) and on none of 45 pairs that overlap fully.

### Fixed

- Linux and macOS: with a long temporary folder (`TMPDIR`) no window opened, and the caller waited 60 seconds: the path of the socket was longer than the system takes. It is under `/tmp` then.
- The picture follows while the ends of the colour strip are moving; it was drawn again only when the hand stopped.
- The public site: about 6,500 links from the pages of the operators to their example programs were broken; they open the file on GitHub now.
- `xsitk_curv_aniso_diff` could end the whole Python process on a picture without pixels, such as an empty crop. The 14
  `xsitk_*` operators now report an empty picture like other failed calls and do not pass it to SimpleITK.
- `prepare_vol_probe` with `spline_orders` keeps a copy of the volume. Before, a later write to the array
  changed the linear probes but not the cubic ones. The copy costs the memory of one volume.

### Image windows on Windows 11: pin and "always in front" stand in the title bar

- The two switches stand left of minimize, with ON or OFF beside the drawing. The buttons of Windows, its title and its behaviour stay.
  The tools of the picture stay in the thin row. Where the title bar cannot take them (narrow window, Windows 10, high contrast, Linux,
  macOS) they stand at the right end of that row as in 1.3.4.
- "Always in front" has a new drawing, an arrow up to a line, in the title bar and in the row. The two sheets of 1.3.4 looked like "copy".
- Changed default: the title bar of an image window has the dark colour of the row below it, also when Windows is set to light.

### `run_tiled`: operators and pipelines on pictures that do not fit in memory

- `fullseye.run_tiled("wafer.tif", ["gaussian", "sobel_mag", "otsu"], out="edges.tif", memory_limit=256 * 2**20)` reads the
  picture in overlapping parts, runs the operators on them and writes the result. The result has the same bits as
  `run_pipeline` on the whole picture. Files: `.tif` and `.npy`; arrays: anything with `shape`, `dtype` and slicing (NumPy
  memmap, zarr, h5py). Colour pictures run with `channel_mode="split"`.
- 265 operators can do it: filters, morphology, edges, thresholds, point operations. Operators that divide by the maximum
  of the picture, or need its mean or histogram, collect that number in an extra pass first. All others (connected
  components, distances, watersheds, Fourier transforms, geometry ...) are refused before anything is written, with the
  reason and an alternative; `fullseye.tile_info(name)` tells it beforehand.
- The classification is data (`tile_data.py`), measured by `tools/measure_tiling.py` and measured again by the tests. An
  operator that is not in it, or whose implementation comes from another module, is refused.
- An output file gets its name only when it is complete.
- Shell: `fullseye pipeline big.tif edges.tif --ops gaussian,otsu --memory-limit 256`, also `fullseye apply`. MCP: the new
  tool `fullseye_run_tiled`; `fullseye_load_image` names it when a picture is too large.
- Example: `examples/run_tiled_large_image.py`. No default changed.

### Faults found by an outside review: optics, measuring, 3-D data

- `lens_file_write(system=...)`: a lens whose object is at a finite distance and whose last thickness is left open came back from the file focused for an object at infinity, that is, as another lens. The file now holds the distance to the image of the actual object. An afocal system is written with a last thickness of 0 instead of infinity, which the reader refused. An object in the front focal plane has no image distance; writing it is refused with that reason.
- `lens_file_write`: a system with both `image_mm` and a number as last thickness was written with the thickness, although every trace puts the image at `image_mm`. The file now holds `image_mm`. When `image_mm` and a thickness solve of the last surface name two different planes, writing is refused.
- `lens_file_write` refuses a surface irregularity (`zernike_sag`), for which the file has no line. It was left out without a word.
- `lens_file_write`: a catalogue glass with an altered index (an index offset from a tolerance run or melt data, or other Sellmeier constants under a catalogue name) was written as the plain catalogue glass. It is now written as a model glass of its n_d and V_d. When neither that model nor the catalogue name is within 1e-4 of the index at every wavelength of the file, writing is refused. A small edit of a model glass is kept too when an existing file is the template. Catalogue glasses give the same text as before.
- `tolerance_monte_carlo`: `worst` of a criterion was always its largest value, which for the contrast (MTF) is the best one. With limits it is now the value farthest outside them; without limits the largest spot, wavefront error or absolute distortion, the lowest MTF, and the focal length or back focus farthest from nominal. `worst` of a compensator is the longest travel, with its sign. `tolerance_analysis` and the GPU version return the focal length farthest from nominal as `worst`. Yield, mean and percentiles are unchanged. Compare `worst` values of older reports with care.
- `tolerance_monte_carlo`: `worst_trial` looked at the upper limit only when a criterion had two, so it could show a lens that passes. Both limits count now. A criterion without limits has no say beside one with limits.
- `tolerance_analysis` and `tolerance_sensitivity`: a tilt or decentre on the axis enlarges the spot the same way in both directions, and half the difference of the two sides is zero, so these errors looked harmless and the allowed tilt unlimited. Where the common change of both sides is the larger part, it is reported instead: new key `quadratic` in the rows, and the spread and the allowed tolerance follow the quadratic law. Near the switch between the two laws the spread can be up to about 30 % low.
- `tolerance_sensitivity`: the allowed tolerance near best focus was up to 5 times too large, because it was taken from one point on a parabola while the spot soon grows in a straight line. The allowed value is now tried on lenses that really have it and corrected until the limit holds on both sides. Rows with a linear effect keep the same number unless the lens misses the limit by more than 5 %. When rays are lost before the limit is reached, the value is an estimate as before, and the new key `inverse_note` says so.
- Tolerance row `irregularity_fringes`: one fringe is half a wavelength of peak-to-valley sag, as the text says (and ISO 10110-5); the surface was given twice that. The example `poc_lens_tolerancing` had the doubled size in its own check and is corrected too.
- Tolerance row `group_tilt_deg` turns the group as one rigid body about the vertex of its first surface. Before, every surface turned about its own vertex and the later ones stayed on the axis. The surfaces outside the group and the image plane stay in place.
- `tolerance_table`: an entry of `overrides` with an `id` of its own now replaces the generated row of the same kind, surface and axis, as the text says. Before, both stayed and both were applied.
- `trace_sensor_rays`, `render_scene_through_lens` and the plenoptic camera trace from the sensor back into the scene; that trace left out the r² term (`a2`), the odd terms (`odd`) and the irregularity (`zernike_sag`) of a surface and so showed a slightly different lens. The incidence-angle operand RAID left out the irregularity. Lenses without these terms give the same bits as before.
- `itof_multipath_separate`: with an even number of frequencies, a path beyond half the coarse range came out one quarter of the mean modulation wavelength too near or too far. An odd number of frequencies and near paths were right and give the same bits as before.
- `solid_angle_light`: the points of the disc source all faced the centre of the part, so a wide cone was too bright. They face along the axis of the light now, and the irradiance is pi L sin²(a).
- `fiber_mode_field_diameter`: for a very weakly guiding fibre (V below about 0.75) the search stopped at 40 core radii; it follows the spread of the field now. Below V of about 0.45 the function refuses instead of returning 40 or failing with an IndexError.
- `lens_file_read` reads an even asphere with a flat base and a conic constant; the constant has no effect on a flat base, and the report says that it was not used. Before, the file was refused.
- A lens of an infrared material whose data do not reach the visible lines, such as ZnSe or an infrared glass of an `.agf` catalogue, can be built, traced, written, read and drawn. Only its two colour sums in `seidel_coefficients` are not a number, the lens file holds 0 for the Abbe number, and a drawing shows a dash. Before, building it was refused.
- `render_through_lens` with the default `illumination="traced"`: the picture was about 15 % too dark everywhere except at the very centre, because the test rays on the rim of the stop were lost to rounding as soon as the field was not zero. The rays now stand for equal areas inside the rim. The same rays in the point sources of `render_scene_through_lens`, in `bokeh_shape` and in the GPU function `spectral_transmission` are corrected too. `bokeh_shape` takes about 2.5 times longer (10 instead of 4 ms).
- `render_through_lens`: for a lens in which a surface behind the stop cuts the beam, the brightness was up to 0.19 off and the edge could come out brighter than the centre, because six rings of rays were counted. Such a lens is now sampled with about 2800 rays per field and is within 0.04 of a dense trace. A lens that cuts no light gives the same bits.
- `apply_metrology_model`, rectangles: the measured edge points were enclosed by the smallest rectangle around all of them, so the sides grew with the noise and a square with few points could come back turned by 45 degrees. The rectangle is now fitted by least squares, starting from the nominal one. At least one edge point on each of the four sides is needed. `fit_rectangle2_lsq` takes a start rectangle (`init`).
- `get_rectangle_pose`: `phi` turned the other way than in every other rectangle function of the package. It is clockwise on the screen now, like the angle of `gen_rectangle2_contour_xld` and `fit_rectangle2`, and the text says so. If you passed `-phi` to make up for it, pass `phi` now.
- `gen_contour_polygon_rounded_xld`: the corners are arcs of the given radius now; they were straight cuts. A radius that does not fit the edges is refused.
- `register_image` with the default method was up to 0.25 px off for a real shift by a part of a pixel and still reported `consistent=True`. The remainder is measured again with less whitening. The call takes about twice as long.
- `elliptic_axis_xld` and `orientation_xld`: an outline with fewer than five different points, such as a rectangle given by its four corners, does not determine a fitted ellipse, and the result was arbitrary (a half axis of 701 instead of 46 px in one case). The ellipse with the same area moments is used for such outlines. Points that enclose no area are refused.
- The distance functions `distance_rr_min`, `distance_lr`, `distance_sr`, `distance_lc`, `distance_cc`, `distance_cc_min`, `distance_cc_min_points` and `distance_contours_xld` return infinity when a region or contour is empty. They returned 0, which means contact. `distance_rr_min_dil` always did so.
- `distance_cc_min_points` measures to the lines of the contours, not only to their corner points; for crossing contours it returns 0 and the crossing. `distance_contours_xld` has a new `mode="point_to_segment"` that does the same; its default still measures to the corner points, and the text says so.
- `dm_locate`: the corners of a Data Matrix symbol moved outwards when the picture was blurred. The edges are measured at the steepest change now, with a filter that follows the blur. In a trial with 832 drawn symbols 767 instead of 719 were read.
- `find_ncc_model(subpixel="interpolation")`: the position of a slanted pattern was up to 0.26 px off, because rows and columns were interpolated separately. A joint surface is fitted now.
- Text of `ball_detect`: its `radius` is that of the pixels above the threshold, so it moves with the blur; the text says how to use it as a size.
- `hough_line_trans_dir`: a vote goes to the nearest cell. It went to the cell below, on average half a cell off the angle and distance that the cell stands for.
- `line_orientation` returns an angle above -90 and up to +90 degrees, whichever end of the line comes first, as its text says. For a line from right to left it returned the direction (up to 180 degrees).
- `get_region_thickness`: a strip with an odd width was reported one pixel too thick. Up to 3 times slower when the region fills a large picture.
- Text of `find_caltab`: the centres come from the thresholded pixels and are good to about 0.05 to 0.1 px (at most 0.3 px); the text names a finer way.
- Text of `vector_to_proj_hom_mat2d_distortion`: it does not estimate a lens distortion, and its `kappa` is always 0.
- `fit_line`, `fit_ellipse` and the parabola fit in `measure` return +90 degrees for a vertical axis, never -90, like the other fits of the module.
- `hand_eye_calibration`: the text names the direction of the two pose lists, and a warning is given when the poses do not fit the model, for example because the camera poses are inverted. The result is unchanged.
- Union, intersection, difference and symmetric difference of closed contours work on whole pixels. The text says so now, and a warning is given when a contour changes its area by more than 10 % that way; a strip thinner than a pixel can vanish.
- `write_volume` wrote an empty file, and replaced an existing one by it, when the name ended in `.NPY` or `.NPZ` in capitals. The data is written now.
- `write_volume`: writing `a.nhdr` beside an `a.mhd` (or the other way round) replaced the samples of the first, because both use `a.raw`. The second file now gets its own samples file (`a.nhdr.raw`). `read_envi` warns when several files beside the header could hold the samples, and names the one it reads.
- `read_volume("a.nii.gz")` returned the samples of `a.nii` when both lay in one folder: the library behind it reads the header from the named file and then looks for the samples by the name without its ending. The named file is read now. For the same reason `a.hdr` without its `a.img` gave the bytes of a neighbouring `a.nii` as samples; that is refused now.
- `vector_to_rel_pose` and `match_rel_pose_ransac`: two images allow four camera poses, and the first was returned without a check. The one with the points in front of both cameras is returned now. Points without a baseline are refused.
- `reconst3d_from_fundamental_matrix`: same fault, the points often came out behind the camera or mirrored. The text says that lengths are in units of the camera distance.
- `refine_surface_model_pose` with a start pose returned only the small correction, not the pose. The start pose is included now, and `init_t` may be given alone.
- `volume_object_model_3d_relative_to_plane`: points in the plane count, so a box that stands on the plane has its volume. Ground around the object is left out with a warning. A cloud that crosses the plane gives a warning with the volume cut at the plane; the returned number is still the hull of the points above.
- `poisson_lite`: for an even grid size the surface was moved by about one voxel along all three axes.
- `alpha_shape_mesh`: all triangles face outwards now. They were mixed, so the signed volume and shading were wrong.
- `fill_holes`: two holes that share a corner are both closed. One was left open or closed wrongly.
- `smallest_box3` and `smallest_sphere3`: fixed limits stopped the search for small clouds, for example a part of some micrometres given in metres.
- `em_mrc_read`: `meta` has the start index of the grid (`nstart`) and the cell angles (`cell_angles`). A cell that is not right-angled gives a warning, because the voxel size alone does not place it.
- Saving to a name with `.NPY` or `.NPZ` in capitals (`carla_scene_save`, point clouds in `mesh`, `PrecisionUnion.save`, the G1 session) writes to that name. It wrote to `name.NPZ.npz`.
- `elevation_map` with `bounds`: points outside are left out. They were moved into the border cells.
- `paint_xld`, `project_shape_model_3d`, `render_object_model_3d`: points outside the picture and behind the camera are not drawn. They appeared at the border or in the picture.
- `find_deformable_surface_model`, `find_surface_model_image`: the result has `found`, which is False when fewer than `min_score` of the model points fit. `min_score` had no effect. The best pose is still returned.
- `distance_object_model_3d` returns infinity when a cloud is empty; it returned 0, which means contact.
- `reconstruct_surface_structured_light`: the second half of a fringe is used; its pixels came back without a depth. A warning is given when the depth jumps by more than half a period, because the fringe number is not known. `decode_structured_light_pattern` says that its phase is wrapped.
- `find_surface_model_image`, `refine_surface_model_pose_image`: new `cx`, `cy` for the principal point. Without them pixel (0, 0) is assumed as before, with a warning, because the pose is then wrong for a normal camera picture.
- `edges_object_model_3d` and `prepare_object_model_3d` with fewer points than `k` use all points as neighbours. The first returned every point as an edge, the second the normal (0, 0, 1). One or two points have no normal and are refused.
- Mesh functions refuse a vertex number that is not whole. `mesh_write_ply`, `geodesic_mesh`, `point_in_convex_polytope`, `mesh_orientation_consistent`, `mesh_signed_volume` and `world_add` read 1.9 as 1.
- `write_volume` to NIfTI, NRRD and MetaImage accepts `bool` (stored as uint8), `float16` (stored as float32) and arrays in the other byte order. The values do not change. Other types are refused with the list of those that work.

### Selecting with conditions

- `fullseye.select_rows(table, "area > 200 and circularity > 0.8")`: which rows of a table (feature name → one value per
  row) stay, and why the others go. Ranges, `and` / `or` / `not` / parentheses, the `n` largest or smallest, values near
  a number, rows like a sample, outliers (`not outlier(distance, 5)`: more than 5 MAD from the median, on one or both
  sides, over all rows or inside each group; what cannot be judged is kept and noted), steps in order (`then`). The text is read by its own parser. Row numbers stay those of the
  input, a missing value drops the row and is reported, an unknown name is refused with the closest names.
  `condition_names` lists the names a condition uses, so that only those features are computed. Module `selectcond`.
- `docs/SELECT_FAMILY.md`: the 27 `select_` operators of HALCON next to ours.

### A click in a window chooses a region, and the table shows only this one

- New ops `blob_select_at` (label image), `region_select_at` (mask or list of regions) and `polygon_select_at` (polygons or contours):
  give the point as `x=, y=` or `row=, col=` and get what contains it, with its mask or polygon. `marked=x,y` of a window goes in as
  it is. A point on nothing gives `found=False`; the nearest one is taken only within a distance `tol` that you allow.
- Regions may overlap: a list of masks, an `(N, H, W)` bool array or a `realrun.RunFamily` keeps every region whole, and its place in
  the list is its number. All that contain the point are named, the smallest area first; `pick` chooses the smallest (default), the
  largest, all or the n-th.
- New ops `blob_select_in`, `region_select_in` and `polygon_select_in` do the same with a dragged rectangle (`marked=x,y,width,height`,
  or two corners in any order): `how="inside"` takes what lies in it completely, `how="touch"` also what it only touches. The real shape
  counts, not the box around it. An outline drawn by hand is accepted in place of the rectangle.
- `blob_features(labels, only=[...])` and `vol_region_props(labels, only=[...])` measure the named objects only and keep their numbers.
  `blob_features` also takes the lists of overlapping regions above and measures each with all its pixels.
- New op `points_in_polygon`: +1 inside, 0 on the border, -1 outside, for one point or many; concave outlines, holes, several outlines,
  outlines that cross themselves (`rule="evenodd"` or `"winding"`), and a border width `tol`. Side tests are exact.
- New op `angle_wrap`: angles in the range of half a turn on either side of a reference, `[ref - period/2, ref + period/2)`;
  `period=180` for lines and axes. `angle_wrap(b - a)` is the signed shortest way from `a` to `b`.
- `angle` (degrees) and `flow_angle` (radians) take a reference `ref`; without it the answer is the same as before.
- Example: `examples/click_select_region.py`. Nothing that existed answers differently.

### Faults found by an outside review: signals, statistics, segmentation, tomography, wrapped libraries

- `msa_gauge_rr`: `pct_tolerance` was six times too small, so an unfit gauge could pass. It now compares the study variation, 6 standard deviations, with the full tolerance (upper minus lower limit), as AIAG MSA defines it; the usual 10 % and 30 % limits belong to this number. Two published examples are reproduced: 22.68 % (Minitab, tolerance 8) and 18.793 % (Statgraphics, tolerance 10). Check reports made with `tolerance=` again. Anyone who passed `tolerance / 6` to make up for it must pass the tolerance itself.
- `optical_flow_mg` read motions too small, by a third for a shift of 6 pixels, because it stopped after 100 sweeps before the motion had spread. It now solves the same equations to the end (conjugate gradients, at most about twice the time). `tol=None` gives the old result. `find_local_deformable_model`, `find_planar_uncalib_deformable_model`, `scene_flow_uncalib` and `scene_flow_calib` use it too.
- `octave_spectrum`: a tone exactly on the edge of two bands was in neither (1 kHz with `fraction=4` read as silence). It is counted once now.
- `stft(scaling="density")`: the rows for frequency 0 and for half the sample rate were twice too large; they have no mirrored half. `istft` undoes it, also for a transform stored by an older version.
- `order_spectrum` and `envelope_spectrum`: the last line (the highest order or frequency) was twice too large.
- `spectral_kurtosis`: `noise_sigma` was the variance formula used as a standard deviation and ignored the overlap of the frames, so weak signs of a damaged bearing were called noise. It now agrees with the scatter measured on simulated noise. It is the limit for one line; the largest of many lines of pure noise reaches a few times it.
- `radial_power_spectrum` (also inside `learn_features`): a pattern was put one bin too low. Signatures stored by `learn_features` must be computed again before comparing.
- `radial_power_spectrum`: the frequency axis was right for square pictures only. The number of bins changes for the others; pass `nbins` to fix it.
- `read_envi`: every unit other than micrometres was taken as nanometres. Wavenumber, GHz, MHz, angstrom, mm, cm and m are converted, the band widths too. For a unit it does not know, or a value that cannot be converted, the picture is returned without wavelengths and with a warning.
- `gum_expanded`: 15 degrees of freedom could come out as 14.999999999999998 and be cut to 14, which made the stated uncertainty slightly too large.
- `crlb_gaussian`: the best possible accuracy depended on the unit of `x`; in metres it was wrong or refused for features of a micrometre.
- `gen_std_bandpass`: the text says which formula it is (Butterworth, Gonzalez & Woods) and at which frequencies the gain is one half; these are not exactly `freq_low` and `freq_high`. No result changes.
- `noise_distribution_mean`: the noise from a few pictures of the same scene was read too small, by almost half for two pictures. One picture alone says nothing about noise and is refused (it gave 0).
- GIF files (`write_video`, `video_write_gif` and the renderers): a GIF stores the time of a picture in 1/100 s, and the rest was cut off, so 60 pictures per second played as 100. The nearest possible rate is stored, with a warning when it is more than 15 % off. The default 30 is unchanged.
- `resample`: when the new length is not a whole number, the samples were spread over the whole record and drifted up to half a sample towards its end. They now lie at multiples of `1 / new_rate`; such a call takes about 3 times as long. Whole ratios are unchanged.
- `three_frame_difference`: the text gave another formula than the program (and the class) uses. No result changes.
- `wiener_filter` and `wiener_filter_ni`: the sharpened picture was moved by the size of the blur (minus one pixel), so it was worse than the blurred one. It stays in place now.
- `harmonic_interpolation`, `inpainting_aniso`, `inpainting_ct`, `inpainting_ced`, `inpainting_mcf`: a hole at the border of the picture was filled partly from the opposite border.
- `tf_radon_sinogram`, `xsk2_radon`: in a picture that is not square, objects at the side were not seen by many views, or by none. The picture is padded to a square first. `tf_radon_sinogram` takes up to 4 times as long for such pictures; square ones are unchanged.
- `iv_motion_deblur`: the assumed blur gave its two end pixels half the weight, so the result was worse than the blurred picture for short blurs. Every pixel on the line has the same weight now.
- `inpainting_aniso`: a hole that differed much from its surroundings kept its old value, 0 or 1, because nothing flows across a strong edge. It is filled smoothly first and then diffused.
- `tm_radon_forward` with fewer views than rows: the views were spread so that the rows belonged to other angles than the reconstruction assumes, and the object moved. With 8 views an error of up to 3 pixels remains.
- `harmonic_interpolation`, `inpainting_ct`, `inpainting_ced`, `inpainting_mcf`: in holes wider than about 15 pixels part of the old content stayed. The hole is now filled to the end. For `inpainting_ct` and `inpainting_ced` this is the new default `iterations=None`; a number gives the old result, with a warning when the hole is not finished.
- `iv_gradient_inpaint`: the window was not filled to the end, the less the larger the picture.
- `sigma_image`: neighbours were compared with the mean of the window and not with its centre pixel, so a sharp edge was smeared over the window. It keeps the edge now. It takes 2 to 5 times as long (17, 38 and 54 ms for 512 x 512 at `a` = 0, 0.5 and 1; about 10 ms before). `eliminate_sp`, which used the same code to remove single wrong pixels, is unchanged.
- `tm_radon_forward`: the text says that a slice that is not square must be padded to a square before it is reconstructed; otherwise the object comes back at another place and size. No result changes.
- `xsp_chamfer_dist`: the text promises the city-block distance (steps up, down, left and right), the program counted diagonal steps as one. Thresholds chosen with the old values need another look; upright rectangles are unchanged.
- `local_bimodality`: a very weak pattern on a bright ground lost its digits to rounding. Only such places change.
- `ph_coherence_enhancing_diffusion`, `ph_total_variation_flow`: brightness ran in and out at the border of the picture and left dark or bright spots there. The mean brightness is kept now.
- `xcv_watershed_markers`: every picture got a false line round its border, because OpenCV marks the frame whatever the content.
- `xsk_struct_coherence`: the value, already between 0 and 1, was divided by the largest value of the picture, so the same pattern got another value beside other content.
- `xwt_directional_detail`: the marking lay up to one pixel beside the edge; at half the resolution up to 0.6 pixels remain.
- `xsk3_peak_local_max`: peaks near the border of the picture were left out, the more the larger `a`.
- `sk_wavelet`: a picture without noise (plain, a ramp, drawn shapes) caused an error; it comes back unchanged now.
- `polar_trans_image`, `tf_log_polar`: a few samples at the outer radius were mixed with black.
- `polar_trans_image_inv` (and the version for regions): it took the nearest pixel and gave jagged edges; it interpolates like the forward operator now.
- `xsk3_is_low_contrast`: the limit was twice as high as stated, because the library takes a picture as -1 to 1.
- `xsp_cspline_smooth`: it returned the coefficients of the spline and not the smoothed picture; fine patterns came out too strong.
- Ten operators that wrap SimpleITK and OpenCV returned `float32`; `apply` promises `float64`. The values are the same.
- `sk_rolling_ball`: the ball was as high in grey values as it is wide in pixels, a needle on a picture from 0 to 1, so the objects were removed together with the background. The height is counted in 1/255 now, as for 8-bit pictures. **Thresholds behind this operator must be set again**; the shipped recipe for scratches on hairline metal uses 0.305 in place of 0.12. The operator is no longer offered for tiles, because the ball reaches further than the overlap.
- `sk_sauvola`, `var_threshold`: the same page gave another result as a float picture than as 8 bits, because the library takes a float picture as -1 to 1. Half the grey range is 0.5 now. On test pages weak ink is found better, strong ink very slightly worse.
- `trans_from_rgb`, `trans_to_rgb`: the text gives the scale of the hue (one turn is 0 to 180/255, as in OpenCV) and how to convert it; no result changes. `color_rule_mask` closed the circle of hues at 1 in place of 180/255, so a rule centred on red missed reds just below 360 degrees; the default rules are unchanged.
- `xwt_mra_component`: pictures whose sides are not multiples of 8 were refused; they are extended by reflection and cut back. The text had the order of the levels the wrong way round: level 1 is the coarsest.
- `sk_entropy_feat`: in a filtered or computed picture every value is different, so the result was only the logarithm of the number of pixels. It is counted on 256 grey levels now (0 to 8 bits); pictures from 8-bit files keep their value. It takes longer for them (8 to 51 ms for 1.5 million pixels).
- `xmh_majority`: 4 of 9 pixels counted as a majority and the border was always empty. More than half is needed now, and the picture is mirrored at its border. The operator no longer needs `mahotas`.
- `bundle_adjust_mosaic`, `gen_bundle_adjusted_mosaic`: only pictures with a direct pair to the first one were placed, all others stayed on top of it. They are joined through the pair with the most agreeing points now; a picture without any connection is refused. It is still no simultaneous adjustment, and the help says so. It takes longer, because all pairs are fitted.
- `sp_lowlands_center`, `sp_plateaus`: above 200,000 pixels (about 450 x 450) nothing was ever found. The limit is gone and both are much faster (3.5 to 0.06 s at 256 x 256); smaller pictures keep their values.
- `hx_nonmax_dir`, `hx_detect_edge_segments`: slanted edges stayed thick, because the neighbours for 45 and 135 degrees were exchanged; the help described it as a limitation. `hx_detect_edge_segments` finds slanted lines better.
- `get_region_polygon`: the points were sorted by their angle round the centre, a zigzag for every shape with a bay, and `tolerance` did nothing. The outline is followed now and thinned by `tolerance`. Of several separate parts the largest is returned, with a warning.
- `gen_grid_rectification_map`: the last rows and columns pointed to the upper left pixel and the scale was slightly wrong. The first and the last mark are the first and the last pixel now; where there is no mark the map is NaN and not 0.
- `exhaustive_match_mg`: the last row and column of positions were never tried, nor a template as large as the picture.
- `moving_average` of a film: an odd window longer than the film was cut to an even one, and the result was half a frame late. The largest odd length that fits is used now.
- `histo_2dim`: pixels outside 0 to 1 were left out without a word, a 0 to 255 picture gave a nearly empty table; it is refused now, as `gray_histo` does. `gen_cooc_matrix` puts such pixels into the last class as before and warns.
- A picture that is plain up to rounding (differences near 1e-16) was stretched to a pattern of full contrast by `hx_nonmax_dir`, `hx_shade_height_field`, `hx_disparity_to_xyz`, `hx_fit_surface1`, `hx_fit_surface2`, `hx_detect_edge_segments`, `scale_image_max`, `sk_frangi`, `sk_meijering`, `xsk_meijering`, `xsk3_corner_moravec`, `structure_tensor_coherence` and `structure_tensor_orientation`. A range up to 1e-9 of the largest absolute value of the picture counts as plain, so a picture in amperes or metres keeps its content; a step of a 16-bit picture is 15,000 times larger.
- `sfs_pentland`, `sfs_orig_lr`, `sfs_mod_lr`: a constant that belongs only to the mean brightness was part of the divisor, so the relief had little to do with the surface. Without noise it is recovered to 10 % on periodic test surfaces now; with noise of 1 % of the brightness two hills under slanted light correlate with the truth by 0.92. Relief at right angles to the light does not show in the picture and is not recovered. With `slant=0`, the default, a picture holds no height of first order: the result is as before, with a warning.
- `select_matching_lines`: lines at 179 and 1 degree counted as 178 degrees apart.
- `crop_rectangle2`: with half lengths that are no multiples of 0.5 the piece lay up to half a pixel beside the wanted place.
- `final_genuine2.area_object_model_3d`: a flat plate had the area 0; it has the area of one side now, as in `objmodel3d`. A closed body thinner than about a millionth of its size counts as flat, which halves its area: pass it with faces.
- `tile_channels(mode="vertical")` works, another word is refused. `inpainting_texture` warns when `patch` or `iterations` are given: they do nothing, no texture is made. `gen_spherical_mosaic` warns that the result is flat.
- `sk_area_opening`, `xsk2_diameter_opening`, `xsk3_area_closing`, `xsk3_diameter_closing`: pictures one or two pixels high or wide, as from a line camera, were an error.
- `tile_images_offset`: a picture partly beyond the upper or left edge was an error or landed at the wrong place; its visible part is shown now.
- `classify_image_class_gmm`: `thresh` was accepted and ignored. Pixels whose probability under the chosen class is lower get -1 now.

## 1.3.4 — 2026-12-26

### `lens_design_start`: from the requirements to a lens, or to the reason for a design

- New op `lens_design_start`: give the camera, the field, the working distance and the smallest detail,
  and it returns the focal length, angles, image circle, f-number, diffraction spot and depth of field,
  and says whether an ordinary machine-vision lens is enough, a special class is needed (macro,
  telecentric, infrared, large sensor), a design is likely, or no lens can do it. Every verdict comes
  with reasons and numbers, and with what cannot be told without a data sheet. For a 2/3 inch camera
  with 2448 x 2048 pixels, a part 100 mm wide at 300 mm and details of 0.1 mm, it computes 23.3 mm and
  suggests a 25 mm lens at 321 mm. Missing values and values that contradict each other are refused by
  name. It does not choose a design type or make a prescription; `next_steps` names the ops for that.
  Example: `examples/lens_design_start.py`.

### `lens_file_drawing`: a `.zmx` lens file straight to a drawing

- New op `lens_file_drawing` (category `drawing`, module `lensfiledraw`): reads a `.zmx` file with `lens_file_read` and draws it in one call. `kind="section"` draws the meridional section with real rays of every field of the file, one colour per field (`lens_section_drawing`); a file with coordinate breaks, mirrors, tilts or decentres is drawn as a folded system (`noncoaxial_drawing`, `view` `"yz"` or `"zx"`). `kind="element"` draws the manufacturing drawing of one glass element of a coaxial file (`lens_element_drawing`). `fields` (0-based indices; a file with more than six fields needs them), `wavelength_index`, `configuration`, `format` (`"svg"` / `"dxf"` add the text) and `path` (`.svg` / `.dxf` / `.png`) choose the rest.
- The drawing is the one the drawing op draws for the same system and fields. What the reader noted, an approximate read (`allow_partial=True`), the file's vignetting factors (not applied to the drawn rays), a coaxial field with an x component (drawn at its radial value) and a file name a DXF cannot hold are written under the drawing and in `notes` of the result.
- An angle field with the object at a finite distance is drawn as the object point whose chief ray, aimed at the stop centre, leaves at that angle, in a folded file too (the folded drawing took the degrees as millimetres: a 3° field 200 mm away left at 0.86°). The note under the drawing gives the object point.
- `.zar` and `.zos` files are refused with the reason (their layout is not publicly documented) and the advice to save the lens as a `.zmx` file.

### Colour pictures: `channel_mode="split"` runs an operator on each channel by itself

- Many operators are made for one grey picture and mix the colours of an `(H, W, 3)` array.
  `fullseye.apply(image, "gaussian", channel_mode="split")` runs the operator on red, green and blue separately and stacks
  the results; every channel equals the grey call on it, bit for bit. Without the argument nothing changes.
- Numbers, tables and contours come back as a list with one entry per channel. `run_pipeline` runs the whole chain per
  channel: `gaussian, otsu, blob_count` gives three counts. A mask as the result is refused, because three masks are not one
  region; the message shows how to combine them. Operators meant for colour are refused too.
- The alpha channel of an `(H, W, 4)` array is not processed and comes back unchanged. It is refused with operators that move
  pixels, such as `rotate_image`.
- An operator that scales by the range of its image scales each channel by itself, so **the colour balance is lost**: with
  `sobel_mag`, channels of strength 1 : 0.5 : 0.1 come out 1 : 1 : 1.
- It works in `apply`, `run_pipeline`, `FullseyeEngine.run` and `run_file`, loaded pipeline files, `fullseye.Pipeline.run`, the
  commands `apply`, `pipeline` and `run` (`--channel-mode split`) and the MCP tool `fullseye_apply`, which says when the
  colour balance is lost. Not yet in Studio, `FullseyeGraph`, `run_stepwise`, `run_cached`, `fullseye_pipeline` and the C
  interface. A pipeline file does not store it.
- The warning for an operator that mixes colours now names `channel_mode="split"`. `macro_edge`, which runs `sobel_mag`
  inside, warns too (212 operators in all). No result changed.

### Image windows: pin, always in front, a mark that says what it is, and no window on top of another

- A pin in every window (`fullseye windows pin W1`, `W1.pinned=yes`). New pictures still come into a pinned window, but no command, Python
  or MCP call moves, resizes or closes it, also not `windows close all` or the end of the conversation; the answer says so. Only the person
  can unpin or close it. New windows and `windows tile` go beside it, and the next conversation of the same client goes on with it.
- The buttons stand in a thin row of their own above the picture and no longer cover it: the tools of the picture at the left, pin and
  "always in front" at the right. These two say ON or OFF and change their drawing. New windows are higher by this row, so the picture
  keeps its size.
- "Always in front" is a second switch, off at first (`fullseye windows front W1 on`, `W1.front=yes`). It never takes the keyboard.
- A click in the picture leaves a mark. A line now says what it is: the AI knows it as "here" (`W1.marked=x,y` in the list, `at="here"` for
  the zoom). It goes away by a click on it, Esc or Shift + click. In a picture that is shown reduced, Shift + click drew a small
  rectangle instead of removing the mark; fixed.
- A new window no longer opens on top of an open one (three windows, `--place right` beside a window without a place,
  `show a.png b.png` with another window open): they share the room. A window that the person has moved or resized stays.
- The number of a counting result (`fullseye apply blob_count window:main --show`) stands in the window, below the picture it was
  counted in.
- On Windows a window that had to be hidden and shown again (it did not draw, or stood on another virtual desktop) shrank to its
  smallest size; it keeps its size now.

### Defaults that changed since 1.3.3

| call | 1.3.3 | now |
|---|---|---|
| `material_gvd`, water at 1300 nm | 0 | refused |
| `material_gvd`, silicon at 1300 nm / 1400 nm | -333564 / 0 | refused / -1291.94 |
| `material_gvd`, germanium at 2100 nm / 2300 nm | -10793.76 / 0 | -1307.22 / -891.21 |
| `material_gvd`, gold at 800 nm (also silver, aluminium, copper, chromium, nickel, rhodium, titanium, tungsten) | 0 | refused |
| `material_gvd`, platinum at 1300 nm / 1550 nm | -1118.78 / -683914.7 | 23947.64 / 51099.52 |
| `material_gvd`, Ta2O5 at 850 nm / 1550 nm | -3335.64 / -1667.82 | -830.47 / -123.98 |
| `material_gvd`, amorphous TiO2 at 1064 nm / 1300 nm | -591.69 / 0 | -655.39 / -312.0 |
| `material_group_index`, germanium at 2100 nm / 2300 nm | 4.3377 / 4.2432 | 4.3226 / 4.2574 |
| `material_group_index`, silicon at 1400 nm | 3.6300 | 3.6507 |
| `oct_dispersion_broadening`, dispersion of silicon at 1300 nm / germanium at 2100 nm (fs²/mm) | 149635.77 / 18389.91 | 1517.17 / 3060.45 |
| `oct_dispersion_broadening`, water at 1300 nm | 0 | refused |
| `lens_section_drawing`, `image_height` for the fields [10, 0] of the example singlet | none | 17.63 mm |
| `noncoaxial_drawing`, width x height of a mirror fold about two axes | 71.42 x 92.83 mm | 38.42 x 68.24 mm |
| `noncoaxial_drawing`, an off-axis parabola | 100.00 x 89.75 mm | 99.90 x 56.50 mm |
| `noncoaxial_drawing`, three mirrors, width | 105.66 mm | 103.42 mm |
| `lens_section_drawing`, `noncoaxial_drawing`: names that collide | drawn over each other | moved apart (`declutter=True`) |
| `orientation_region`: a horizontal bar / a square or a disc centred on the pixel grid | 1 / 0.25 | 0 / 0.5 |
| `tb_bandpass` at `a = 0.5` on 1,000 samples in [0, 1], largest value | 81710 | 0.0064 |
| `tb_lowpass` / `tb_highpass` at `a = 1`, the same signal, largest value | 930 / 4.4e9 | 0.52 / 0.39 |
| `persistence_map`, share of non-zero pixels on a 256 x 256 photograph with 256 levels | 39 % | 56 % |
| `rotate_img`, `rotate_image`, `rescale_img`, `zoom_image_factor`, `affine_warp` on a constant 2 x 2 / 3 x 3 image: error of the value | up to 2.9e-4 / 7.8e-5 | below 2e-16 |
| the same ops, from 16 pixels per side: difference from 1.3.3 | | at most 1.1e-15 |
| `hx_fit_surface1`, `hx_fit_surface2` on a constant image | a full tilt from 0 to 1 | all 0 |
| `hx_fit_surface1` on a symmetric shape centred in the image, such as a disc | a full tilt from 0 to 1 | all 0 |
| `tb_estimate_point_normals` / `tb_estimate_normals`, 120 points on a tilted plane: normals on one side | 86 / 63 | 120 / 120 |
| `zero_crossing`, a vertical step from 0.2 to 0.8 | one column marked | both columns marked |
| `sk_nlm`, `sk_tv_bregman`: shape of the result for a 1 x 31 image | (31,) | (1, 31) |
| `sk_tv_bregman` on a constant image of 0.5, 1 x 31 | values from 0 to 1, or NaN, by the process | 0.5 |
| `sk_gabor` on images smaller than its kernel | another answer in another process, by up to 0.88 | one answer |
| `sk_gabor` on a uniform image | 1 everywhere | 0 |
| `sk_hessian` where there is no line | 1 | 0 |
| `simulate_motion` at `b = 0.5`: length of the blur, and shift of the image | 10 pixels, up to 1 pixel | 11 pixels, none |
| `hx_gen_ellipse`, `hx_gen_rectangle2`: half widths, as a share of the frame | 5 to 25 % | 10 to 50 % |
| `robinson_dir`: order of the eight directions | four straight ones, then four diagonal ones | round the compass in steps of 45 degrees |
| `psf_from_opd` for an asymmetric blur such as coma | mirrored through its centre | on the side of the traced rays |
| `smooth_contours_xld`: ends of a contour | pulled towards the top left corner | in place |
| `xpil_find_edges`, `xpil_emboss`, `xpil_contour`: outermost pixel | the input image | the filter's result |

The order in which `r2_sort_region` ranks equal areas changed as well.

### Lens drawings: names find free places, and the image height is the largest field's

- `lens_section_drawing` and `noncoaxial_drawing` move a name (surface number, STO, IMA, H', F') that lies over
  another text or is crossed by a line, and draw a leader to it where it ends up far away. `declutter=False` keeps the
  positions of 1.3.3.
- The image height (`IMH`) of `lens_section_drawing` is that of the field with the largest absolute value, whatever the
  order of `fields` and with an even number of rays too. 1.3.3 gave none for `fields=[10, 0]` or `rays=2`.
- `noncoaxial_drawing` draws a mirror without an aperture over the footprint of the light and the axis ray on it, and an
  image line where the axis ray lands. The result has `image_line` (`through_vertex`, `offset_mm`).
- A long title is made smaller to fit the title block.

### Drawn text: line breaks, direction marks and fonts

- A table with CR LF line ends has rows of the right height, and a line break inside a cell makes its row taller. CR LF,
  CR, VT, FF and the Unicode separators break a line in every text function. A marker label of several lines is centred.
- Direction marks (LRM, RLM and others) are not drawn as boxes. A marker text that consists only of direction
  marks is refused; 1.3.3 drew a box or refused it. A line break alone still gives an empty marker.
- Text whose characters the first font lacks is drawn with an installed font that has all of them: Korean in `text_box`,
  `annotate_table`, markers, paths and roads (refused by 1.3.3), Japanese and Korean titles in `drawing_raster` (boxes in
  1.3.3).
- Hindi, Hebrew and Thai text is drawn wherever 1.3.3 drew it: by `drawing_raster`, with a warning for each missing
  glyph, and by the `annotate` functions when `font_path` (or the first font) has the characters. Without libraqm the
  letters are neither reordered nor joined; `drawing_svg` leaves that to the viewer.

### Material dispersion: from the formula, or refused where the table is too coarse

- `material_gvd`, `material_group_index` and `oct_dispersion_broadening` (and the group index the other OCT ops use) took derivatives of the refractive index by central differences of the material's data. Where the index came from a table (rounded to three decimals and interpolated linearly), the second derivative was zero between two table points and very large across one, so the dispersion changed sign 22 times for germanium between 2.05 and 2.45 µm, 15 times for silicon between 1.37 and 1.44 µm, and the OCT dispersion of water at 1300 nm was 0.
- Where a dispersion formula of the material covers the wavelengths, the derivatives now come from that formula (germanium from 2.0 µm, silicon from 1.357 µm). For example, `material_gvd` of germanium at 2.3 µm is now −891 ps/(nm·km) (it was 0), and the group index of germanium at 2.1 µm is 4.3226 (it was 4.3377). The refractive index itself does not change anywhere.
- Where a formula covers the wavelength itself, it is used even when the finite-difference points reach just past the end of its range (water up to 1.129 µm, germanium from exactly 2.0 µm, silicon from 1.357 µm, in `oct_dispersion_broadening` too).
- Where only a table covers the wavelength (a built-in table or a curve given to `material_from_curves`), a dispersion (second or third derivative) comes from a polynomial fitted to the nearby rows, with the window widened as far as the estimated error falls. It is returned only when that error is at most 10 % of the value or 2 ps/(nm·km); otherwise it is refused, and so it is when fewer than two window widths fit: each must hold at least two rows on each side and six distinct rows, and stay inside the table by 0.8 of its half-width. It is refused with a `ValueError` that gives the uncertainty and the range a formula covers. Water beyond 1.129 µm, most of silicon below 1.357 µm, germanium below 2.0 µm and most metals are refused (gold, silver, copper, chromium, titanium and nickel everywhere; platinum, aluminium and tungsten wherever their tables are too sparse). Rows that lie on a straight line (five rows or more) give 0 at every wavelength of the table when the values show no rounding (a constant curve, or a line to full precision). When the values show rounding, a line within one rounding unit gives 0 only where the error that rounding leaves is small enough, and is refused elsewhere: a curve rounded so that it steps evenly cannot be told from a straight line, so it is refused rather than given 0. This changes a result of 1.3.2, which returned D = 0 (printed as -0) for such tables. The rounding of a curve is read from its decimals and from runs of equal values in two or more places (one run, such as a table padded with a constant tail, is not read as the rounding of the whole table). A rounding that neither shows, such as float32 storage, a constant factor or a unit conversion of a rounded table without equal neighbouring values, is not seen, and such a table can still give a value near 0 (a known limit). The error estimate is a heuristic, not a bound: in a test on 240 curves sampled from six formula materials (3 to 7 decimals), 2 of 645 returned values were more than 15 % and 2 ps/(nm·km) off. The interpolated index of a table or curve does not change, and the group index (first derivative) in table ranges is computed as before.
- A grid of wavelengths (`material_gvd(..., n_points)`) that touches a refused wavelength is refused as a whole; the message names the first refused wavelength.
- `oct_dispersion_broadening` also takes a material record (`material_from_sellmeier`, `material_from_curves`), as the refusal suggests.
- Materials with only a formula (fused silica, N-BK7 and the other glasses) give the same values as before.

### Rotate and zoom ops: the same result on every SciPy version

- `rotate_img`, `rotate_image`, `rescale_img`, `zoom_image_factor`, `zoom_region`, `affine_warp`,
  `affine_trans_image` and `affine_trans_image_size` interpolate with a cubic spline and the border mode
  "reflect". SciPy turns the pixels into spline coefficients first, and for that border it did so
  inaccurately on short sides in 1.17 and exactly in 1.18, so these ops gave different results by SciPy
  version. The coefficients now come from the exact spline equations, with only + - * /.
- Largest change from 1.3.3 by the shorter side: 9.4e-4 at 2 pixels, 1.8e-5 at 4, 4.0e-10 at 8, 1.1e-15 from
  16 on. `tools/spline_coef_diff.py` prints the before/after table.

### `tb_lowpass`, `tb_highpass`, `tb_bandpass` and `dsp.lowpass` / `highpass` / `bandpass`: stable filters

- The Butterworth filters were designed as one polynomial and run with `filtfilt`. For a narrow band or a high
  order the polynomial loses its poles to rounding: `tb_bandpass` at `a = 1` returned values up to 1e23 for a
  signal in [0, 1], and the number depended on the SciPy version and the CPU. The filters are now designed as
  second-order sections and run with `sosfiltfilt`. The shortest accepted signal is the same as before.
- `envelope_spectrum` reports `local_prominence` 0 when only the filter's rounding is left in the band (a constant
  signal): 1.3.3 gave numbers between 2 and 70 there, with the value and the band.
- This changes results of 1.3.2. Where the old filter was stable the outputs differ by rounding only; where it
  was not (`tb_bandpass` from `a = 0.25`, `tb_lowpass` and `tb_highpass` from `a = 0.55` on a 100 Hz rate)
  the old outputs were wrong. `tools/butter_sos_diff.py` prints the before/after table for every signal op.

### `tb_estimate_point_normals`, `tb_estimate_normals`: flat patches get their normal sign from a fixed rule

- Where the orientation test is zero but for rounding (the centroid or the viewpoint lies in the tangent plane,
  as on a plane or a flat face), the sign came from the eigenvector that the LAPACK build returned: the same
  plane moved or turned could flip all its normals, and one plane could get both signs. There the largest
  component of the normal (the first within 1e-6 of the largest) is now made positive.
- Only the sign changes, not the axis. Spheres, cylinders and other curved surfaces keep the outward (or
  towards-the-viewpoint) rule. Single points change where a surface is locally flat: 4 or 5 of 441 on a saddle,
  12 of 540 on a box and 48 of 240 on a floor with a wall. The rule does not mean "outward".
- `curvature3d.shape_index` uses these normals and can change its sign on an exact plane, where it is rounding.

### `hx_fit_surface1`, `hx_fit_surface2`: a flat fit gives a flat surface

- Where the fitted surface is flat, it varies only by rounding, and the 0..1 normalisation stretched that into a
  full tilt whose direction changed with the value, the size and the CPU. A fitted surface whose range is at most
  1e-9 of its largest value (or of 1) now gives all zeros.
- This concerns constant images, and in `hx_fit_surface1` also images that are not constant: for a symmetric shape
  centred in the image (a disc, a square) the best plane is flat, so its result changes from a full tilt to all 0.
  Photographs, noise and smooth gradients give the same result as in 1.3.3.

### `orientation_region`: one value for one direction

- A horizontal bar returned 1, the end of the range, although 0 is the same direction; it now returns 0, so the value
  lies in [0, 1). A region with no main axis (equal second moments along both axes and no cross moment, to 1e-12 of their
  sum) returned 0.25, a value that came from rounding; it now returns 0.5.
- On 100 random regions of each kind: all 100 axis-parallel squares go from 0.25 to 0.5, all 100 horizontal bars from 1 to
  0, and vertical bars, bars at any angle and ellipses at any angle do not change. Discs centred on the pixel grid (on a
  pixel or between four pixels) go from 0.25 to 0.5. A disc with its centre anywhere else has a real, slight axis: of 100
  random ones 17 changed, 13 of them from 1 to 0.
- `tools/gauss_weights_diff.py` prints the values before and after.

### `persistence_map`: flat peaks and saddle levels no longer depend on the order of equal values

- Pixels of equal value entered one at a time in the order of the sort, and each took the component it touched
  first. So all but one pixel of a flat peak showed 0, and which peak a pixel at a saddle level belonged to
  depended on the order of the equal values, which NumPy's sort kernels choose by CPU. Pixels of one value now
  enter together and take the component they belong to once the whole level is in; of two peaks of the same
  height, the one whose top comes first in raster order is the elder.
- This changes results of 1.3.2 on images with repeated values (here 160 of 160 calls on 4-level images and
  92 of 160 on 256-level images). Images without repeated values give the same result as before.

### `zero_crossing`: rounding no longer decides where the line goes

- Laplacian values within 1e-12 of the largest magnitude count as 0, and two magnitudes that close count as equal.
  Before, the last bits (which change with the NumPy and SciPy versions) decided the sign of near-zero values and
  which pixel of a crossing pair was marked.
- Where the two pixels of a pair are equally near to 0, both are marked, as the rule says. Images without such
  ties, photographs among them, give the same result as in 1.3.3. `tools/zero_crossing_diff.py` prints the
  before/after table.

### `canny`, `local_threshold`, `adaptive_gauss_thresh`: the same weights on every CPU

- These ops smoothed with `scipy.ndimage.gaussian_filter`, whose kernel comes from `numpy.exp`. NumPy chooses
  its `exp` by the CPU's instruction set, and on some CPUs a weight differs in its last bit, so a pixel that lies
  exactly on the threshold could fall on the other side on another machine. They now use the new module
  `gausskern`: the same kernel as SciPy, built with a correctly rounded `exp` computed in decimal arithmetic, and
  smoothed with `scipy.ndimage.correlate1d` as `gaussian_filter` does. The result can differ from 1.3.2 only at
  pixels that lie on the threshold to the last bit.
- Other ops that smooth with SciPy's or scikit-image's Gaussian (`edges_image`, `sk_canny`,
  `zero_crossing_sub_pix`, `f2_shock_diffuse`, `sk_hessian`, `sk_shape_index`) are unchanged.

### `r2_sort_region`: equal areas rank the same way on every CPU

- Equal areas were ranked by the default `argsort`, whose order of equal keys depends on the CPU's sort kernel.
  A stable sort read backwards now ranks them in reverse raster order of their first pixel. This changes the
  component chosen where areas tie.

### Polarisation of float32 fields, and more op examples

- `fullseye/op_examples/` has pages for nine more optics ops with 18 examples (`thin_lens`,
  `depth_of_field`, `relative_illumination`, `mtf_diffraction`, `jones_element`, `jones_apply`,
  `stokes_from_jones`, `mueller_apply` and `stokes_analyze`).
- `optics.stokes_analyze`, `optics.mueller_apply` and `polar_gpu.mueller_chain_apply` (with its default
  dtype) refused about half of the fully polarised float32 Stokes vectors, because the
  degree-of-polarisation check allowed a relative 1e-9 while float32 rounds at about 6e-8. The allowance
  now follows the precision of the caller's input: 8 machine epsilons on top of 1e-9 for float32 (a numpy
  array or scalar, a torch tensor, or a list of numpy floats). Float64 input, Python lists of floats and
  float32 values already widened to float64 are judged at 1e-9 as before, whatever dtype
  `mueller_chain_apply` computes in.
- The `polar_gpu` batch checks on float32 tensors measured the polarised part with squares that
  underflow below about 1e-19 and overflow above about 1.8e19, so DoP = 2 was accepted and fully
  polarised light read dop 0 at small intensity, and every fully polarised vector was refused at large
  intensity. The safe range now follows the tensor's precision.
- The float64 result of a float32 input to `optics.mueller_apply`, and the result of
  `polar_gpu.mueller_chain_apply`, could carry a degree of polarisation of 1 plus the rounding, which the
  next call (judging a float64 array at 1e-9) refused: two `mueller_chain_apply` calls in a row with
  `dtype="float32"` refused about four in ten fully polarised vectors. An output above DoP 1 by no more than
  the input check allowed is now scaled back to DoP 1; a larger excess is left, as evidence of an
  unphysical Mueller matrix. A float64 input's `mueller_apply` result is returned as computed.
  For `optics.mueller_apply` the allowance is relative to the light that came in, since the rounding of a
  float32 input is: a float32 `[1, 1, 0, 0]` through a polariser at 89 or 89.9 degrees left so little light
  that the excess was over the allowance of what was left, and the next element refused it.
  `polar_gpu.mueller_chain_apply` with float32 does the same (it refused 85, 89, 89.5 and 89.9 degrees).
- `polar_gpu.mueller_apply_batch` refuses a `rel` that is NaN, infinite or negative (NaN and inf switched the
  check off), and a `rel` below the tensor's own allowance is raised to it, as before. Float32 tensors of
  subnormal intensity get four subnormal steps of slack, and a zero-width field returns an empty result
  (it raised ZeroDivisionError). The field check of `mueller_chain_apply` runs on threads, with the same
  count.

### `sk_nlm`: the result has the input's shape

- scikit-image's `denoise_nl_means` drops an axis of length 1, so a 1 x 31 image came back with shape (31,)
  and a 1 x 1 image with shape (). The result is now reshaped to the input's shape; the values are unchanged.

### Operators and optics that were wrong on ordinary input

These change the result of ordinary calls, most of them at the default settings.

- The point spread function of a lens (`psf_from_opd` in `lensimage`) is no longer mirrored through its centre.
  Asymmetric blur such as coma pointed the opposite way to the traced rays. `render_through_lens` also turned the
  blur of each zone the wrong way round (left and right swapped); it now lies along the radius in every corner of
  the picture. Symmetric blur and the MTF do not change.
- `smooth_contours_xld` no longer pulls both ends of a contour towards the top left corner of the picture. The end
  point is repeated outside the contour, as `smooth_contours` does. The blur in `focus_stack` had the same fault
  at the border of the picture.
- `simulate_motion` no longer moves the picture by up to one pixel. The length of the blur is odd now: 10 pixels,
  the default, becomes 11.
- `sk_hessian` gives 0 where there is no line. It gave 1 there and nearly 0 on the line, so the picture looked
  inverted; a uniform picture gave 1 everywhere.
- `hx_gen_ellipse` and `hx_gen_rectangle2` draw the half widths their descriptions state (10 to 50 % of the
  frame). Both shapes had half that size.
- `robinson_dir` numbers the directions round the compass in steps of 45 degrees, as `kirsch_dir` does. The four
  diagonal directions used to follow after the four straight ones.
- `xsp_wiener` and `xsk_richardson_lucy` mirror the picture at its border. The libraries fill the outside with
  black, which darkened the border or left bands along it. `xsp_wiener` returns a uniform picture unchanged.
- `xpil_find_edges`, `xpil_emboss` and `xpil_contour` filter the outermost pixel too. It showed the original
  photograph as a frame round the result.

### Operators and optics that were wrong on special input

- `pupil_psf` returned the blur of an asymmetric pupil turned by 180 degrees. Symmetric pupils give the same result.
- `seidel_coefficients` gives the right `petzval_radius` when the image space is not air. It left out that index.
- A lens whose object space is given as a material (`index_object="water"`) keeps the dispersion of that medium.
  `with_wavelength`, `chromatic_shift` and traces at another wavelength used its index at the design wavelength.
- `undistort_points` inverts strong distortion exactly. Ten fixed-point steps left errors of up to several pixels.
- `fresnel_water_air` gives the Brewster angle for the stated direction: 37 degrees from water to air, not 53.
- `equ_histo_image_rect` also equalises the last rows and columns when the side is not a multiple of the block count.
- `hx_smallest_rect2_xld` and `hx_fit_rectangle2_contour` find the exact smallest rectangle. They tried angles 6 degrees
  apart, which made the area of a slim shape up to 3.6 times too large.
- `equalize`, `equ_histo_image` and `equ_histo_image_rect` return a uniform picture (or block) unchanged. It came out
  between 0.5 and 1, jumping with the grey value.
- `it_crop_part` keeps its window centred when an odd number of pixels is left over, and `a=1` is the whole picture.
- `hx_move_region` and `hx_rectangle1_domain` no longer lose a pixel to rounding (`a=0.6` on 100 rows moved by 9).
- `xsk_blob_doh` no longer counts the edge of a bright picture as blobs. Counts on photographs change a little.

### Descriptions corrected, and correct input that was refused

- The wavefront, point spread and MTF functions accept image-space telecentric lenses.
- Each catalogue glass is accepted over its own published range. N-BK7 now works up to 2.5 um. Flint glasses are
  refused below their data (N-SF11 below 0.37 um), where they gave a value before.
- `xsp_cspline_smooth` smooths small pictures, and `xsk_orb_count` gives 0 when nothing is found. Both raised with
  `on_error="raise"`.
- The descriptions of `r3_region_features`, `local_thickness`, `asin_image`, `acos_image`, `atan_image`,
  `hx_radial_distort_contour` and `tan_image` match what the functions do. Their results are unchanged.

### `sk_gabor`: the same answer every time on a very small image

- On an image much smaller than the filter's kernel (a side of 1 to about 9 pixels) the same call could give
  another answer in another process, by up to 0.88 on a 2 x 2 image. The mirrored border is now laid out before
  the filter runs. This changes nothing on larger images.
- An even brightness has no response any more. The kernel's sum was not quite zero, and on a plain image the
  normalisation raised that small remainder to full strength. Very smooth images change visibly, others little.

### `sk_tv_bregman`: an image one pixel wide or high

- With a side of 1 the result depended on memory outside the image: the same call gave other values, or NaN, in
  another process, and the result lost an axis (1 x 31 came back as (31,)). It now has the input's shape and is the
  same every time, and a constant image stays constant. Images with both sides of 2 or more are unchanged.

## 1.3.3 — 2026-12-25

### Lens optimisation and tolerances

- `optimize_lens` and `optimize_lens_operands` solve each step with every variable inside its
  limits. 1.3.2 solved first and then cut off what went past a limit, which spoiled the step for
  the other variables. Take two separate lenses with the radii 40, -30, -45 and 60 mm, 4 and 3 mm
  thick, 1.5 mm apart, with the indices 1.52 and 1.62, a semi-aperture of 8 mm and the image plane
  55 mm behind them. With all radii and thicknesses free, the merit after the default 30 iterations
  is 8.4e-7, where 1.3.2 reached 3.1e-4. With `max_thickness=6.0` it is 0.0142 instead of 0.2093.
- `optimize_lens` reports `converged` only when it finds no single variable that still lowers the
  merit by `tolerance` of its value or more. 1.3.2 also reported it after two small gains in a row:
  `optimize_lens(example_system("doublet"), ["R0", "R1", "R2", "t0"])` came back as `converged` at a
  merit of 0.0543, although a second run from that lens with `damping=1e-6, iterations=200` reaches
  0.00024. The call now returns the same lens with `status="stalled"` and `converged=False`. An
  optimum that lies on a limit counts as `converged`: for the example `singlet` with `["t0"]` and
  `max_thickness=8.0`, 1.3.2 said `stalled` at the best thickness, 8 mm. A script that tests
  `converged` can therefore get another answer than with 1.3.2.
- `optimize_lens_operands` uses the same rule for `converged`. 1.3.2 also reported it after two small
  gains in a row, and said `stalled` at some optima: the `doublet` above gives `stalled` here too,
  where 1.3.2 said `converged`. An optimum on a limit counts as `converged`. The rule decides only
  `status` and `converged`, not the lens, the merit or the number of iterations. It costs at most 33
  more merit evaluations per variable, and a few for the last derivatives; in 629 runs the total time
  rose by about 5 %. A script that tests `converged` can get another answer than with 1.3.2.
- Neither function says `converged` when a field and wavelength have lost every ray but the chief ray,
  even if the other fields are sharp: such an image cannot be judged, and the status is `stalled`. A
  lens that loses only part of its rays can still be `converged`.
- Aspheric coefficients are optimised on a lens with a small stop. The step that measures the effect
  of a coefficient followed the radius of the stop, which is much too large a step when the beam on
  the lens is several times as wide, as in a telecentric lens. It now follows the beam on the
  surface. `optimize_lens(dict(telecentric_lens(), field=5.0), ["A4_0", "A6_0"])` ended at a merit
  of 0.0084 and now reaches 0.000092; `optimize_lens_operands` changes in the same way. In 112 runs
  on seven telecentric lenses, the final merit is at least 5 % lower than with 1.3.2 in 53 and
  higher in 4. Those 4 start from one lens, which loses rays from the beginning.
- `tolerance_monte_carlo` returns its statistics when a compensator restores the criterion exactly.
  1.3.2 stopped with "Too many bins for data range" when the values were equal up to rounding, for
  example for the example `doublet` with `tolerance_compensators(["R0", "R2"], criterion="efl")`.
  The 100 trials now give a mean focal length of 96.6257 mm. With two curvatures as compensators,
  single trials also failed with "Singular matrix" (3 of 100 for the example `singlet` with `R0`
  and `R1`); none does now.
- The `bounds` of `tolerance_compensators` are part of the solve. 1.3.2 cut the result off at the
  limit, and the other compensators did not make up for it. For the two lenses above,
  `tolerance_compensators(["t1", "t2"], criterion="efl", bounds={"t1": [1.4, 1.6]})` left a
  standard deviation of 0.55 mm in the focal length (24 trials, seed 0) and now leaves none. With
  limits that no value meets, such as `[2.0, 1.0]`, every trial now fails with "compensator bounds
  for 't1' have no feasible values"; 1.3.2 ran with them.
- When `lens_configuration_metrics` refuses an override that a pickup controls, the message names
  this op and suggests the same call with the same metric. It used to name `lens_configurations`.

### Folded and tilted systems

- `noncoaxial_system` uses more of what a converted `lens_system` says.
  - An ideal lens keeps its power. For an ideal lens with `f` 50 mm and a semi-aperture of 10 mm,
    `noncoaxial_spot` gave an RMS radius of 7.6 mm at the focus, because the light passed the lens
    undeflected. It is now zero up to rounding.
  - `object_mm`, `wavelength_um` and `index_object` given next to a prescription take effect. 1.3.2
    ignored them: `noncoaxial_system(example_system("singlet"), object_mm=200.0)` kept the image
    plane 96.70 mm behind the lens. It is now at 196.70 mm, as in `paraxial_trace`; with
    `index_object=1.33` it is at 273.36 mm. A value that leaves no image is now refused: with the
    index of the glass, `index_object=(1.5168, 64.17)`, `noncoaxial_spot` ends with "no ray reached
    the image plane". An argument with its default value (`math.inf`, `0.58756` or `1.0`) still
    counts as not given: the value of the prescription stays.
  - The `aim` of the prescription is used, and so are its vignetting factors for a field in the y
    direction. For a plano-convex lens (`R` 51.68 mm, 5 mm thick, index 1.5168, semi-aperture
    12.5 mm) with `field=8.0` and `aim="stop"`, `noncoaxial_spot` counted 19 of 127 rays as
    vignetted and gave an RMS radius of 0.341 mm. It now gives 0.397 mm with all rays, the same as
    `spot_stats` with `rings=6`. With `aim="stop"`, a lens whose rays cannot reach the rim of the
    stop is now refused, as `spot_stats` does ("real-ray aiming did not converge"). A field with an
    x component is still traced without the factors.
  - Object-side telecentric lenses can be traced. `noncoaxial_spot(telecentric_lens())` was refused
    with "the entrance pupil is not finite; check the stop"; it now gives an RMS radius of
    0.0028 mm with all 127 rays. `ghost_analysis`, `ghost_path` and `ghost_image` take these lenses
    too.
  - The astigmatic term `zernike_sag` of a surface is traced. With `(0.02, 0.0)` on the front of the
    plano-convex lens above, on the axis, `noncoaxial_spot` gave 0.137 mm, as without the term. It
    now gives 0.184 mm, the same as `spot_stats`. With `aim="stop"` on such a surface, `spot_stats`,
    `ray_fan` and `ray_bundle` stopped with a `TypeError`; they now give their values.
- The ops for folded and tilted systems no longer lose rays at the rim of the stop to rounding. With
  a 45 degree fold mirror 30 mm in front of the plano-convex lens above and the stop on the lens,
  `noncoaxial_spot` counted 9 of 127 rays as vignetted and gave an RMS radius of 0.1292 mm. It now
  gives 0.1367 mm with all rays, the same as the lens without the mirror. With a finite object and
  `aim="stop"`, the coaxial ops can still lose such rays at an off-axis field. This starts at an
  object distance of about 600 times the semi-aperture of the stop, and farther away they refuse
  many lenses ("real-ray aiming did not converge"). `noncoaxial_spot` traces the same prescriptions
  with all rays.
- A list of elements keeps its accuracy for a very distant object. For the plano-convex lens above
  with the image plane 96.7 mm behind it and an object at 1e9 mm, `noncoaxial_spot` gave an RMS
  radius of 0.317 mm. It now gives 0.136 mm, as for an infinite object. The coaxial ops, and a
  converted prescription, lose accuracy beyond about 1e7 mm: give such an object as infinite there.
- Object-side telecentric lenses for a distant object lost rays at the rim of the stop in
  `spot_stats`, `ray_fan` and `ray_bundle`: `spot_stats(telecentric_lens("object", focal_mm=100.0,
  magnification=-0.02, na_object=0.0008))` used 186 of 217 rays and gave 0.0091 mm. It now uses all
  of them and gives 0.0119 mm.
- A collimated beam starts in front of the first surface also when that surface is deep or tilted.
  1.3.2 started the rays 10 mm in front of the vertex. That is behind the rim of a deep concave
  surface, and these rays were dropped. For a lens with the radii -30 and -60 mm, 4 mm thick, index
  1.5168, with a semi-aperture of 28 mm, `spot_stats` used 127 of 217 rays and gave an RMS radius of
  4.02 mm. It now uses all of them and gives 14.53 mm, and the ends of `ray_fan` have a value where
  they had NaN. `ray_bundle`, `noncoaxial_spot`, `noncoaxial_trace` and `lens_gpu` change for such
  lenses in the same way. A fold mirror 60 mm in front of the plano-convex lens was refused with
  "cannot trace the axis ray to a focus" and now works.
- An integer `stop` names the same surface in both branches of a beamsplitter. With a plate
  beamsplitter in front of a lens and `stop=4` on the first lens surface,
  `noncoaxial_trace(system, branch="reflect")` was refused with "cannot trace the axis ray to a
  focus"; it now returns the trace.
- `noncoaxial_drawing` draws the rays at the rim. For the lens with the radii -30 and -60 mm and a
  semi-aperture of 26 mm it drew one ray of three and gave the rear surface a semi-diameter of
  23.12 mm. It now draws all three and gives 30.92 mm, as `lens_section_drawing` does.

### Lens files

- A curvature, an aperture or a `PARM` index beyond the numeric range stopped `lens_file_read` and
  `lens_file_report` with an `OverflowError`: `CURV 1e155`, `CLAP 0 1e200 0` or `PARM 1e308 0`.
  `lens_file_read` now raises a `ValueError` that names the line ("surface 0: semi-aperture 1
  exceeds the conic's extent for R=1e-155 (CURV line 18)"), and `lens_file_report` returns
  `importable=False` with the same text. Files with coordinate breaks behave the same way. The
  refusal of a `PARM` index that the surface type does not have names its line too ("[12] outside
  1..9 (line 26)").
- `lens_system` and `noncoaxial_system` refuse a radius of 1e-155 mm with a `ValueError`, where they
  stopped with an `OverflowError`.

### Lens rendering

- `render_compare_prescriptions` evaluates the lenses at the same sensor radii when the object and
  image spaces have different indices. The field angle of a sensor radius left out the ratio of the
  two indices: with air in front of a lens and index 1.33 behind it, the corner of a 3 x 4 mm sensor
  was evaluated at 1.733 degrees instead of 2.304, and its RMS spot radius was given as 2.04 µm
  instead of 3.01 µm. `field_values`, `rms_spot_um`, `relative_illumination_corner` and
  `lateral_color_um` change for such systems. Tables for equal indices, for a finite object and with
  an explicit `field_max` do not change.

### Image formation

- `image_formation` applies the transfer function of the circular pupil at every pixel pitch. 1.3.2
  did so only for pitches coarser than `wavelength_um * f_number / 2`. Finer pitches kept a sampled
  Airy kernel, which left too much contrast and a jump at the switch. At f/16, 3.45 µm and 0.55 µm a
  sine of 1/15 cycle per pixel kept 0.8392 of its contrast and now keeps 0.7845; one of 1/8 cycle
  per pixel kept 0.6389 and now keeps 0.6010 (the closed form gives 0.7845 and 0.6010). Between
  f/12.54 and f/12.55 the second value jumped from 0.6852 to 0.7281; it now goes to 0.6849. At
  finer pitches the scene is now mirrored at its border, where 1.3.2 continued the edge value.
  At coarser pitches, which include the defaults, the result is the same array as in 1.3.2.

### Colour images

- 122 more ops warn when a 2-D op gets an `(H, W, 3)` or `(H, W, 4)` array and mixes its colours,
  211 in all. For an image whose green channel is 0, `sobel_amp` returned 0.3333 in green and said
  nothing. The numbers do not change, and each op warns once. Of these 122, only `extra_checks="on"`
  refuses such an array: with `on_error="raise"` they return the same result as in 1.3.2, with the
  warning. 2.0.0 will refuse it. The 89 ops of 1.2.0 refuse as before. The colour warning no longer
  shares its once-per-op slot with other warnings: a `uint8` image now shows it too, and a real
  fallback after it is still reported. The notes of 67 of these ops said that they handle colour;
  they now say that they do not. `docs/KNOWN_ISSUES.md` section 34 lists the kinds and the ops left
  out.

### MCP

- `ray_fan` returns an off-axis fan. 1.3.2 failed with `invalid_output` at every field where a ray of
  the fan is vignetted, although the op documents NaN for such a ray (the default `lens_system` at
  `field: 5`). The rows now come back with `null` for the NaN, and `value_null` says what the null
  means; the structured answer holds the values up to 128 points. An infinite value is still refused,
  and so is a NaN from any other op.
- The `aim` of `ray_fan`, `ray_bundle`, `spot_diagram` and `spot_stats` takes `"paraxial"` and
  `"stop"`. 1.3.2 refused both with "must be a finite number". Any other value is refused before the
  op runs, and the message names the two.
- `surface_reflectance.coating` and the `coatings` of `ghost_analysis` and `ghost_image` take the
  forms the ops document: `"bare"`, a material name (`"MGF2"`, a quarter-wave layer), a layer list
  (`[["MGF2", 100.0], ["TIO2", 50.0]]`, material and thickness in nm, at most 4096 layers),
  `{"R": 0.5}` and `{"quarter_wave": "MGF2", "design_wavelength_um": 0.55}`. `coatings` also takes
  one form per surface record: `{"0": "MGF2", "1": [["MGF2", 100.0]]}`. 1.3.2 refused all of these
  with "must be a finite number" and handed a number such as `7.0` to the op, which failed. A wrong
  form is now refused before the op runs, with the list of forms. A number inside a coating may be
  at most 1e15, as for the other numeric parameters. With `{"R": 1}`, a perfect mirror, the energy
  ratios of `ghost_analysis` are undefined; they come back as `null` and are listed in `non_finite`.
- Parameters that take a glass or material name accept it: `index` of `bend_singlet`, `n_before` of
  `surface_reflectance`, `index_object` of `lens_system` and `noncoaxial_system`, and
  `layer_material` of `chromatic_confocal_limits` (`"N-BK7"`, `"WATER"`). 1.3.2 answered "must be a
  finite number". Numbers work as before, and so do `[nd, vd]` pairs for the first four.
- The other way round, `n_after` of `surface_reflectance` and `glass` of `prism_min_deviation_deg`
  accept a number as well as a name, as their help says. `{"op": "surface_reflectance", "params":
  {"n_after": 1.5}}` was refused with "must be a short name" and now returns `R` 0.04; `n_after` also
  takes `[1.62, 36.0]`. The Studio form for these two and for `substrate` of
  `chromatic_confocal_spectrum` hands `1.5` to the op as a number; it handed on the text.
- `noncoaxial_trace.branch` takes `"reflect"` and `"transmit"`, and the `mask` of
  `attention_weights`, `attention_softmax`, `attention_grouped` and `attention_tiled` takes
  `"causal"` and `"window"`. 1.3.2 refused these names with "must be a finite number".
- The `cd` of `kendama_params` takes `"sphere"` as well as a number, through MCP and in the Studio
  form (which answered "cd: expected number, got 'sphere'").

### Image windows for a talk with an AI

- `fullseye.show(image)`, the command `fullseye show out.png` and the MCP tool `fullseye_show` open a
  picture in a small window beside the terminal. The window never takes the keyboard. The next
  picture replaces the one before, which stays in the strip below it. `window="before"` opens a
  second window, `place="left"` puts it to the left, and the windows close when the AI client or the
  terminal ends.
- `show=true` on `fullseye_load_image`, `fullseye_apply` and `fullseye_pipeline`, and `--show` on
  `fullseye apply` and `fullseye pipeline`, compute and show in one call; `show="steps"` shows every
  step.
- `fullseye.windows()`, `fullseye windows` and `fullseye_windows` list, move, arrange, zoom, save and
  close the windows. The list is an INI text with the number (`W1`), name, place and zoom of each
  window. A number or name that is no longer open is refused with the list of the open ones.
- `window:before` stands for the picture in that window wherever a command or an MCP tool takes a
  picture, and in `fullseye.read_image`. The numbers are those of the file it was read from, and the
  result goes back into the same window unless another one is named.
- The new op `show_image` shows a picture in the middle of a pipeline and hands it on unchanged.
- A picture larger than half of the 128 MiB for computing keeps its MCP handle: when a result pushes it
  out, it is read again from its file. For other pictures the refusal names this limit and what helps.
- No window opens without a screen, in CI or while tests run; `FULLSEYE_SHOW=off` switches the
  windows off.

### Op cards, example inputs and counts

- Eight ops showed `<number>` on their card for a required parameter that is a name, and their
  example input (`opassist.sample_input`) did not run: `vx_remap`, `vx_warp_affine` and
  `vx_warp_perspective` (`interpolation`, `border`), `qft2`, `iqft2` and `quat_image_multiply`
  (`side`), `underwater_inspection_image` (`water_type`) and `register_cross` (`dst_kind`). The cards
  now say `<text>`, and the example inputs run.
- `docs/OP_COUNT_HISTORY.md` gives the number of typed-ledger families as 61: the 60 there were, and `display`. The rows for 1.2.0 to
  1.2.8 say 59 and those for 1.2.9 to 1.3.2 say 61; a note under the table explains both. 1.3.3 adds
  one op, `show_image`.

### Viewer pages

- The colours of `boxes` (`color`, `flag_color`) and `series` (`color`) in a viewer page are checked.
  They went unchecked into a style attribute, so a page written by `write_viewer` or
  `fullseye_write_viewer` from an untrusted spec could contact a computer named in the colour. Hex
  colours, colour names, `rgb()` and `hsl()` pass; anything else raises a `ValueError` that names the
  field.

### Known limitations

- `noncoaxial_system(prescription, stop=i)` reports the stop `i`, but for a field with x = 0 the ops
  still aim at the stop of the prescription, as in 1.3.2. For the radii 40, 200 mm and a plane stop
  of semi-aperture 3 mm behind the lens, given with `stop=2` beside a prescription with `stop=0`,
  `noncoaxial_spot` gives 0.0303 mm at the field (0, 6) and 0.0382 mm at (1e-9, 6). Give the stop to
  `lens_system` instead.
- Image windows: scripts that run in two Git Bash terminals at the same time (`bash script.sh` in each)
  share one window, and it can stay open after both terminals end. Typed commands, PowerShell and AI
  clients keep their own windows. Until this is changed, set `FULLSEYE_VIEW_OWNER` to a process number
  of your choice in each terminal, for example `export FULLSEYE_VIEW_OWNER=$(cat /proc/$$/winpid)`.

## 1.3.2 — 2026-12-24

### Op examples: lasers, speckle, light sections, spectroscopy, thin films, confocal and OCT

- 26 new op example pages with 63 runnable examples. Lasers and light sections (14 pages,
  34 examples): `gaussian_beam`, `abcd_matrix`, `abcd_trace`, `fabry_perot_response`,
  `speckle_field`, `speckle_statistics`, `speckle_reduction`, `triangulation_speckle_limit`,
  `laser_line_center_centroid` / `_gauss` / `_steger` and `light_section_rig` / `_render` /
  `_profile`. Spectroscopy and depth probes (12 pages, 29 examples): `grating_dispersion`,
  `czerny_turner_design`, `spectrometer_bandpass`, `wave_grating_orders`,
  `grating_wavelengths`, `thin_film_reflectance`, `confocal_axial_response`,
  `chromatic_confocal_probe`, `chromatic_confocal_readout`, `oct_design`, `oct_ascan` and
  `oct_layer_thickness`.
- Every example ends with an `assert` against a truth that does not come from the op itself:
  a closed form, a published value (Schott Sellmeier coefficients, for example), another op
  (the paraxial trace of `raytrace`) or the input of a synthesis. The examples index groups the
  pages by family.

### Manuals: examples that run, and statements that match 1.3.1

- Three examples stopped with an error when copied as written. The connection-graph guide
  called five activity ops as `fullseye.<name>`; they are reached as `fullseye.ledger.<name>`.
  The inspection pages called an op `area` that does not exist; they now use `area_center`.
  The Claude Desktop entry in `docs/MCP.md` used the bare command `fullseye-mcp`; it now uses
  the absolute path, as 1.3.1 registers it.
- The manuals now describe the 1.3.1 first-run guide (`fullseye guide`, `--for-llm`,
  `--mcp-config CLIENT`) and the Studio command line (`fullseye-studio [FILE ...]`,
  `--install-shortcuts`, `python -m studio`).
- Dependency statements follow `pyproject.toml`: Studio and scikit-image are standard
  dependencies, the `gui` and `skimage` extras are empty, there are four console scripts, and
  reading and writing images works without OpenCV (only 16-bit and float writing needs it).
- Counts written by hand that had fallen behind the code are corrected or no longer carry a
  number (Studio's category list, the facade count in the README, the MCP tool table with a
  "minimal" column), and the op-count history gives 1.3.1 its release date.
- The German, Korean, Traditional and Simplified Chinese README pages and five INSTALL
  translations carry the passages they were missing.

### MCP

- `fullseye-mcp --help` shows a path that contains `%` as it is. It used to print `/opt/a%b`
  as `/opt/a%%b`, so a pasted command named a folder that does not exist.
- `fullseye_pipeline` accepts text for parameters that take a name. In 1.3.1 every such parameter
  was described as a number, so `{"op": "lens_catalog", "params": {"maker": "Fujinon"}}` was
  refused with `parameter_type_mismatch` ("`lens_catalog.maker` must be a finite number"). It now
  returns the three Fujinon lenses. The same holds for `sensor_catalog`, `light_catalog`,
  `glass_map`, `glass_catalog`, `lens_spec`, `sensor_spec`, `material_table`, the `style` of
  `overlay_mask`, the `dither` of `quantize`, the `emission_geometry` of
  `scintillator_sensor_qe`, the `order` of `metrics_table` (a list of names) and the `formats` of
  `read_symbols_zxing` (one name or a list). A number for one of these parameters is now refused
  with `parameter_type_mismatch` before the op runs: in 1.3.1 `lens_catalog` with `maker: 1.0`
  reached the op and ended in an `AttributeError`, and `metrics_table` with `order: [1, 2]` ran
  and ignored the numbers.
- Parameters that take a name or a number accept both: the `stop` of `noncoaxial_system` (`"M1"`
  or `3`, the same surface), the `cd` of `ball_params` (`"sphere"` or `0.25`), `n_core` and
  `n_clad` of `fiber_numerical_aperture` (`"N-BK7"` gives 1.516798 at 587.6 nm), and `n_film`,
  `n_sub` and `n_out` of `thin_film_reflectance` and `thin_film_rgb` (`"SILICA"`). 1.3.1 accepted
  only the number.
- Eight real-valued parameters with a whole-number default accept fractions. `bessel` with
  `order: 0.5` was refused ("must be a finite integer") and now returns 0.671397 and 0.302005 for
  x = 1.0 and 2.5. The others are `yaw`, `pitch`, `roll` and `fov_deg` of
  `viewport_from_equirect` and `yaw`, `pitch` and `fov` of `anaglyph_from_ods`.
- 36 integer parameters that had no default to read a type from (`n` of `gauss_quadrature` and
  `seed` of `tile_hash` among them) are described as integers. `n: 2.5` is refused with
  `parameter_type_mismatch` before the op starts, where 1.3.1 started `gauss_quadrature` and
  reported its error. `n: 3` and `n: 3.0` work as before. Seven of these parameters ran with a
  fractional value in 1.3.1 and refuse it now: `n_sources` of `esprit_doa` and `music_doa`,
  `chunk` of `fit_ellipsoid`, `n_swaps` of `graph_degree_preserving_shuffle`, `n` of
  `graph_from_synapses`, `memory_budget` of `hankel_image` and `seed` of `low_discrepancy`.
- The eight tomography ops (`radon_transform`, `radon_volume`, `backproject_sinogram`,
  `ellipse_sinogram`, `fbp_volume`, `filtered_backprojection`, `metal_trace_interpolate`,
  `sinogram_center_of_rotation`) accept `allow_narrow_wedge`. 1.3.1 answered `unknown_parameter`
  to it, also to an explicit `false`, so a scan over a few degrees could not be run through MCP.
- When one of the first seven of these ops refuses a narrow span of angles and no stage of the
  call fails for another reason, the answer carries the call to repeat:
  `structuredContent.retry` holds the tool name and the complete arguments, with
  `allow_narrow_wedge: true` set in the stages that failed and nothing else changed, and the
  text says which stages. 1.3.1 printed the op's stock example, which did not contain the
  caller's angles or inputs. `sinogram_center_of_rotation` gives no such call, because the flag
  alone does not make its fit usable: its message says to use a wider span, or to pass
  `allow_narrow_wedge=true` together with a `min_condition` chosen for the scan.
- 42 more ops can be called through MCP (1,542, up from 1,500), all of which 1.3.1 refused with
  `not_executable_in_mcp`: the seven 3-D morphology ops (`morph_dilate3d`, `morph_erode3d` and
  five more), `signed_distance_field`, `convex_hull_gap`, six OCT ops (`oct_ascan`, `oct_bscan`,
  `oct_bscan_simulate` and others), `register_ecc`, `load_asset`, `sign_params`,
  `watermark_extract` and others. `load_asset` reads the bundled assets only: its `root` must be
  left out or `null`.
- The `material` of `scene_plane`, `scene_box`, `scene_sphere` and `scene_cylinder` takes a
  mapping, which cannot be sent through MCP: leave it out or pass `null`, as before. The
  refusal of any other value now says so ("cannot be passed as an MCP parameter with a non-null
  value"); 1.3.1 said that it "must be a finite number" and let a number such as `1.0` through
  to the op.
- Op cards show text and integer parameters as such: the card of `blob_select` reads
  `fullseye.op_run('blob_select', <labels2d>, feature=<text>)`. In 1.3.1 it read
  `feature=<number>`, as did the cards of `qr_encode`, `create_lexicon` and `ean_check_digit`.

### Lens files

- `lens_file_read` gave a meridional field on the -y side the wrong pupil vignetting. The reader
  folds such a field onto +y but kept `VDY` and `VAN` unreflected, so a singlet file with a field
  at y = -10 and `VDY 0.3` traced to an RMS spot radius of 0.690 mm while its mirror image
  (y = +10, `VDY -0.3`) gave 0.584 mm. Both now give 0.584 mm. A file with both of these fields
  was refused with "two with the same radial field 10 but different vignetting factors"; it now
  imports with one vignetting record. `lens_file_write` writes the file's own signs back.
- `lens_file_write(p, system=edited)` of a float-by-stop-size (`FLOA`) file kept the old stop
  size. A stop edited from 4 mm to 8 mm was read back as 4.0, and after moving the stop to the
  next surface the written file could not be read at all ("float-by-stop-size (FLOA) needs the
  stop's semi-diameter (DIAM > 0)"). The stop's `DIAM` now comes from the edited system, and
  both edits read back (8.0 mm, and 3.0 mm on the new stop surface). With an unedited system the
  written text is the same as before.
- `lens_file_read` and `lens_file_report` took a path whose file name starts with `VERS`,
  `MODE` or `SURF` (`MODEL_A.zmx`, `SURFACE1.zmx`, `VERSION2.zmx`) for prescription text and
  stopped with "no SURF record — not a sequential prescription". A string without a line
  break that names an existing file is now opened as that file.
- `lens_file_write(system=s)` without a prescription wrote the header of the bundled Cooke
  triplet for a coaxial system: a 1.55 µm singlet with a 2 mm object-height field came back
  with wavelengths 0.48613 / 0.58756 / 0.65627 µm, angle fields 0 / 14 / 20 and the name
  "Cooke triplet f/5 (model glasses)". The header now comes from the system (1.55 µm,
  object-height field 2.0, no inherited name or note), so every such call writes different
  text than in 1.3.1. `lens_file_write()` with no argument still writes the bundled example.
- Five kinds of malformed file stopped `lens_file_read` with an internal error instead of a
  `ValueError`, and `lens_file_report` raised the same error instead of reporting it: a
  curvature pickup without its source surface (`CURV -0.02 4`, `IndexError`), `ENPD 1e300`
  (`OverflowError`), and a `FULLSEYE-SOLVE` note with surface `1e400` (`OverflowError`), with
  200,000 nested brackets (`RecursionError`) or with a list as the rule kind (`TypeError`).
  All five are now a `ValueError` from `lens_file_read`, and `lens_file_report` returns
  `importable=False` with the message in `error`.
- A file may declare at most 1000 configurations. `MNUM 1001 1` was accepted (and
  `lens_file_report` said `importable=True`); `lens_file_read` now refuses it with "MNUM
  declares 1001 configurations; the maximum is 1000". `MNUM 1000 1` still imports.
  `lens_file_write` refuses a system with more than 1000 configurations ("MNUM can hold up to
  1000 configurations"); 1.3.1 wrote `MNUM 1001 1`.
- Image-height fields of a file with the object at infinity were converted to angles with the
  focal length alone, which is wrong when the object and image spaces have different indices.
  In an `FTYP 2` file with an air object and an image space of index 1.33, fields of 0.5 and
  2 mm became 0.205189° and 0.820705° and traced to 0.375939 and 1.503691 mm. They now become
  0.272901° and 1.091481° and trace to 0.499997 and 1.999839 mm. Files with the same index on
  both sides, and finite objects, read as before.

### Ray tracing

- `paraxial_trace` and `lens_gpu.paraxial_batch` returned a wrong `pp_front` (front principal
  plane) when the object and image spaces differ in index or the system has an odd number of
  mirrors. A concave mirror with R = -100 gave -100 mm (now 0), a single refracting surface
  with R = 50 into n = 1.5 gave +50 mm (now 0), a biconvex lens with the object in water
  (n = 1.33) gave -21.5003 mm (now +3.3367 mm), and `example_system("sphere_mirror")` and
  `example_system("paraboloid")` gave -200 mm (now 0). Systems with the same index on both
  sides and no odd mirror count are unchanged (the doublet example stays at
  1.5236732631947945).
- A finite object that lies between the first surface and the entrance pupil lost every ray:
  the rays were launched away from the lens. For an ideal lens of f = 50 with the stop 60 mm
  behind it and an object 200 mm in front (object height 3), `chief_ray` returned
  `valid=False` and a NaN image height, `ray_bundle` had 0 valid rays of 37, `spot_stats`
  raised "no ray reached the image plane", and with `aim="stop"` all three raised "real-ray
  aiming did not converge". The chief ray now lands at -1 mm and all 37 rays are valid, in
  both aiming modes. `lens_gpu.bundle_batch` had the same fault (0 of 37 valid and a NaN RMS
  for a real singlet; now 37 of 37 and 0.068055 mm), and `linescan.lens_field_profile` marked
  the outer fields of such a system as not covered with a flux ratio of 0
  (`[1, 1.0010, 0, 0]`; now `[1, 0.9996, 0.9954, 0.9874]`, all covered).
- `paraxial_trace` refused a finite object that lies in the entrance-pupil plane ("the stop
  cannot be imaged into object space (degenerate system)"), and `chief_ray` and `ray_bundle`
  stopped with the same error. `paraxial_trace` now returns the image distance and the
  magnification, `chief_ray` returns the axial chief ray, and `ray_bundle` returns its rays
  with those that cannot reach their point on the stop marked invalid (NaN image
  coordinates) instead of raising. In this geometry most rays of a bundle can be invalid, so
  check `valid` before using the result.
- `seidel_coefficients` set the distortion term `S_V` of a surface to 0 whenever the marginal
  ray met that surface at normal incidence, for example a flat first face at the stop with the
  object at infinity. For a plano-convex lens at a 10° field the flat face now contributes
  0.0154968 instead of 0 and the total `S_V` is +0.00248165 instead of -0.0130151 (`W311`
  follows). An object at the centre of curvature of a surface gave 0 and now gives
  -0.00180556. For `example_system("asphere")` at `field=5` the total `S_V` changes from
  -0.0038027 to +0.00092964. For the singlet, doublet and triplet examples the sums agree
  with 1.3.1 to a relative 1e-10.
- `seidel_coefficients` gave wrong colour terms (`C_L`, `C_T`) for refracting surfaces that
  come after a mirror inside glass or after an odd number of mirrors. For a Mangin mirror
  (glass, mirror, back through the same glass) the axial colour from `C_L` was 0.235 mm
  against 0.456 mm from paraxial traces at the F and C lines; it is now 0.455 mm. For a pair
  of lenses folded by one flat mirror in air, the totals were `C_L` -0.006240 and `C_T`
  +0.000535 against -0.006829 and -0.000779 for the same lenses unfolded; the folded system
  now gives the unfolded values.
- `chromatic_shift` measured the spots of a finite object in the plane of the back focal
  length instead of the paraxial image. For a singlet with the object at 300 mm,
  `reference_image_mm` was 96.7036 and `rms_polychromatic` 1.0572 mm; they are now 146.7036 and
  0.03795 mm. `lens_gpu.chromatic_batch` and `lens_gpu.chromatic_sweep` had the same fault
  (reference plane 33.1917 mm, now 47.6613 mm; F / d / C spot radii 0.688 / 0.743 / 0.767 mm,
  now 0.105 / 0.027 / 0.011 mm). An object at infinity, an explicit last thickness and an
  explicit `image_mm` give the same results as before.
- `distortion_map` and `render_through_lens` took the ideal image height of an object at
  infinity as `f·tanθ`, which is wrong when the object and image spaces have different
  indices; it is now `(n_obj/n_img)·f·tanθ`. For a lens with the object in water (n = 1.33)
  and the image in air, `distortion_map(system, fields=[0, 0.25, 0.5], order=1)` reported
  33.0 % distortion (now 0.0013 %), and the default call raised "the fitted distortion
  polynomial is not monotone up to 1.19 mm" (it now runs, with at most 0.0003 %). With the
  object in air and the image in n = 1.33, the corner distortion of a 64 × 64 sensor was
  -24.81 % (now -0.00019 %). `render_through_lens` of the water-to-air lens stopped with the
  same "not monotone" error and now renders. Systems with the same index on both sides are
  unchanged.

### Lens optimisation, merit and tolerances

- `optimize_lens` never moved a variable that started on its upper limit (`max_thickness`, or
  a positive radius equal to `min_radius`), even when the better value lay inside the range.
  An air gap of 40 mm with `max_thickness=40` stayed at 40.0 with the merit unchanged at
  0.688075; it now goes to 30.4172 mm with merit 0.544217, as it does without the limit. A
  radius of 10 mm with `min_radius=10` stayed at 10 (merit 0.037219); it now reaches
  -82.98 mm (merit 0.002397). A start above the limit (45 mm) is clamped to 40 and then
  optimised the same way. An optimum that really lies on the limit stays there. This holds
  for the scalar path and for `device="cpu"`. Runs in which a variable starts on a limit or
  reaches one can therefore return a different prescription, merit and status than in 1.3.1.
- `optimize_lens_operands` had the same fault. A `TTHI` operand with target 31 mm, starting
  from a gap of 40 mm with `max_thickness=40`, stayed at 40 (merit 81) and now reaches 31.0
  (merit 0). With two thickness variables on their limit, the one that has to shrink now does
  (`[4, 4]` with merit 5 became `[4, 2]` with merit 1). The compensators of the tolerance
  analysis use the same step rule.
- `merit_function` returned an `rms_spot` that depended on the field weights and on the
  penalty for lost rays, and `optimize_lens` reported the same quantity as `rms_initial` and
  `rms_final`. For a biconvex lens with an RMS spot radius of 0.19627 mm,
  `field_weights=[4, 4, 4]` gave 0.39254 and `[1, 0, 0]` gave 0.08879. With a 4 mm rear
  aperture that loses 129 rays, `field_weights=[1, 0, 4]` gave 1.5581 mm where the rays that
  arrive have an RMS of 0.044257 mm. `rms_spot` is now the unweighted RMS over the rays that
  reach the image, so all of these calls return 0.19627 and 0.044257. The `merit` itself is
  unchanged: weights and lost-ray penalties still count there.
- `lens_add_configuration` accepted an override of a quantity that a solve on the same surface
  controls, and the override was then silently ignored: a thickness of 50 mm on a surface with
  a `paraxial_image` solve resolved to 92.595 mm, a radius of -300 mm on a curvature pickup to
  -61.47 mm, and an `A4` of 5e-6 on an asphere pickup to -1e-6. These overrides are now a
  `ValueError` that names the configuration, the surface and the solve, both when the
  configuration is added and when a stored one is resolved (`lens_with_configuration`,
  `lens_configurations`, `lens_configuration_table`). An `R` or `t` override on such a surface
  is refused even when it equals the value the solve gives. For an asphere pickup the message
  gives the call that clears the pickup with `lens_solve_clear`. Overrides of other quantities
  on a surface with a solve, and of the pickup's source surface, work as before.
- The `DIMX` operand of `merit_evaluate` and the `distortion` criterion of the tolerance
  analysis used `f·tanθ` as the ideal image height for an object at infinity, which is wrong
  when the object and image spaces have different indices. For a lens with the object in air
  and the image in n = 1.33, `DIMX` was 24.812339 % (now 0.000411 %) and the nominal
  `distortion` of `tolerance_sensitivity` was -16.541482 % (now -0.000171 %). Systems with the
  same index on both sides, and finite objects, are unchanged.
- The two lenses of `linescan_lens_example` had front and rear clear apertures so large that
  the surfaces crossed inside them, and `lens_section_drawing` refused both ("the edge
  thickness -0.539 mm is negative" for `"linescan"`, -0.5032 mm for `"cmount"`). The front and
  rear apertures are now 9.5 and 16 mm for `"linescan"` (they were 17 mm) and 6.408377 and
  6.979160 mm for `"cmount"` (they were 7 mm), and both lenses can be drawn. Radii,
  thicknesses, glasses and the stop are unchanged, and `lens_field_profile` returns the same
  values at the 17 image heights from 0 to 28.672 mm that the tests compare. The `"cmount"`
  apertures end just inside the crossing, so its outer elements have an edge thickness of
  about 1e-6 mm.

### Checks, warnings and diagnostics

- `fullseye doctor` reports a missing PySide6. It used to print `[OK] native_dll` next to
  `PySide6=not installed` and give no repair. It now prints `[ACTION] native_dll` with the
  command `<python> -m pip install --upgrade fullseye[gui]` (the `gui` extra is empty; the
  command reinstalls the standard dependencies, PySide6 among them), the JSON report gives
  the status `warning`, and the exit code is 1 when this is the only finding (it was 0).
  A script that gates on the exit code of `fullseye doctor` now fails where PySide6 cannot
  be found.
- With `extra_checks="on"`, an `image` input outside [0, 1] is refused whatever `on_error`
  is. In 1.3.1 only `on_error="raise"` refused it: with the default and with `"warn"`,
  `fullseye.apply(scene, "invert_image")` on values from -0.5 to 2 returned `[1, 1, 0.5, 0]`
  per row. It now raises `ValueError` ("the 'image' contract is float in [0, 1] but this
  input spans [-0.5, 2]"), and so does `fullseye.op.invert_image(scene)`. The same check now
  covers a `PrecisionUnion` input, which 1.3.1 did not check at all. `abs_image` is exempt,
  because it is documented to take signed values; in 1.3.1 it raised on a signed input under
  `on_error="raise"`. Nothing changes with the default `extra_checks="off"`.
- `fullseye.apply(..., on_error="warn")` warns on every call for a problem found in the input:
  a knob outside 0..1 (`a=1.5`), an integer image that is converted, or an RGB array given to a
  2-D op. In 1.3.1 these were warned about once per op, as under the default policy, so three
  identical calls gave one warning and then none. A call now gives one
  `FullseyeFallbackWarning` that names every problem of that call, from the input and from the
  op run together; the message no longer ends with "Further fallbacks of this op are counted
  silently". The returned arrays are the same, and the default policy still warns once per op.

### Image formation and cavity models

- `image_formation` blurs by the right amount when the pixel pitch is coarser than
  `wavelength_um * f_number / 2`, which includes its default f-number, pitch and wavelength
  (f/8, 3.45 µm, 0.55 µm). The Airy pattern was sampled at pixel centres, which is too coarse
  there, so fine detail kept too much contrast: a stripe pattern of 0.5 cycles per pixel at
  f/8 kept a modulation of 0.527, where the circular-pupil MTF gives 0.247. It now keeps
  0.261; at f/2.8 the value goes from 0.997 to 0.724 (closed form 0.718). The mean brightness
  of a scene inside [0, 1] is kept. Every call in this range returns different numbers than in
  1.3.1; at finer pitches (f/16 at 3.45 µm, for example) the result is the same array.
- `fabry_perot_response`: `reflection_min` takes the loss of the input mirror into account. With
  `itm_transmittance=0.05, etm_transmittance=0.05, itm_loss=0.01, etm_loss=0.01` it returned 0
  and now returns 0.02611; with the default mirrors and `itm_loss=37.5e-6, etm_loss=37.5e-6` it
  returned 0.98805 and now returns 0.97752. Reflection, transmission and absorbed power now add
  up to 1. With `itm_loss=0` the value is unchanged, and no other key changes.

### Studio forms and `fullseye.ledger`

- `fullseye.ledger.<op>(name=...)` works. `fullseye.ledger.glass_catalog(name="N-BK7")` and
  `fullseye.ledger.load_asset(name="sedan")` raised
  `TypeError: call() got multiple values for argument 'name'`. The fix is in the shared
  wrapper, so it holds for the 22 typed-ledger ops that have a parameter called `name`
  (`example_system`, `sellmeier` and `ocr_font` among them), and these ops can now be run
  from the Studio form.
- The Studio form for a typed-ledger op keeps what you type in an optional field. Text was
  refused (`maker: expected number, got 'Fujinon'`), and `128` in the `hop` field of `stft`
  became `128.0`, which the op refuses (`hop must be an int, got 'float'`). Text now reaches the
  op as text and `128` as an integer. A field for a list of names reads `psnr, ssim`, a field
  for a mapping reads JSON, and a field that takes a name or a number keeps either. The
  `order` field of `bessel` accepts `0.5` (it was refused with `expected int`). Fields with a
  declared numeric type still refuse text (`order: expected number, got 'abc'`).
- The example values that Studio fills in for required parameters are valid or absent. For
  `blob_select` the example was `feature=1.0`, and running it failed with
  `unknown feature 1.0`; it is now `feature='label'`. `load_asset` gets `name='sedan'` and
  `sign_image` gets `kind='stop'`. Where no valid example is known (the `digits` of
  `ean_check_digit`, the `text` of `qr_encode`, the `words` of `create_lexicon`), no value is
  filled in instead of `1.0`.

### Rust/C core

- 1.3.2 ships without the Rust/C core, as 1.3.0 and 1.3.1 did. The messages, the speed guide
  and `docs/design/NATIVE_CORE.md` now say that the core is planned for a later release
  instead of naming 1.3.2.

## 1.3.1 — 2026-12-21

### `fullseye ops`: a search looks in every tier

The op counts in this section were taken in an environment with the optional backends
installed (OpenCV, kornia, mahotas, SimpleITK, PyWavelets and others). With the base
`pip install fullseye`, the 99 ops that need those backends (`cv_*`, `xkor_*`, `xsitk_*` and
others) are not listed, so `fullseye ops` lists 865 ops of 3,754 and `fullseye ops --sort image`
lists 880.

- `fullseye ops --search <word>` and `fullseye ops --sort <kind>` now look in every tier of the
  index, the typed ledger included. They used to look only in the image vocabulary (964 ops), so
  `fullseye ops --search telecentric` answered "0 ops match" and gave the seven matching
  typed-ledger ops only as a count on the next line. 2,889 of the 3,853 ops in the index are
  typed-ledger ops.
- In a search, the image-vocabulary ops come first, in the same order as in 1.3.0, and the
  typed-ledger ops after them, so `fullseye ops --search gaussian | head` starts with
  `cv_gaussian` and `gaussian`. `--include-ledger` also lists the typed ledger last now (1.3.0
  listed it first).
- `fullseye ops` without a search or a `--sort` still lists the image vocabulary (964 ops). Its
  last line says how many more ops are in the typed ledger and how to reach them
  (`--include-ledger` to list all 3,853, `--search <word>` to look in every tier). A search
  word of spaces only does not switch to every tier: `--search " "` gives this same listing, as
  in 1.3.0. The spaces are still matched as written, as in 1.3.0, so two spaces or a tab list
  fewer ops or none.
- New flag `--image-only`: keeps a search or a `--sort` listing to the image vocabulary, which
  is what these two options did before. When that leaves matching ops out, the last line gives
  their number and says to remove `--image-only`. `--image-only` and `--include-ledger` ask for
  opposite things and cannot be combined (exit code 2).
- `fullseye ops --help` describes `--search`, and describes `--include-ledger` and `--image-only`
  in English as well as Japanese.

### Studio: open files named on the command line

- `fullseye-studio [FILE ...]` opens an image, a saved pipeline (`.json`) and a Python program
  (`.py`) at start, at most one of each kind. The program is opened and is never run.
- The paths are checked before the window opens. A path that does not exist, a folder, a file
  type Studio does not open from the command line, or two files of one kind stops the start with
  exit code 2 and a message, and nothing is opened. File paths cannot be combined with the
  shortcut options (`--install-shortcuts`, `--desktop`, `--remove-shortcuts`): exit code 2.
  The check looks at the path; a `.json` file is also read, to tell a saved pipeline from other
  JSON, so a `.json` that is not valid JSON or is not shaped like a saved pipeline is refused in
  the same way. The message says why: not valid JSON (with the line and column, or the constant
  `NaN`/`Infinity`), JSON without a `stages` list, JSON with a duplicate key, JSON nested deeper
  than 64 levels, or larger than the 2,097,152-byte limit for a pipeline file. That is the same
  2 MiB limit as opening a pipeline in Studio, so a larger `.json` is refused even when it is a
  saved pipeline; one larger than 4,000,000 bytes is refused without being read. Images are not opened
  and op names are not looked up before the window opens: a file that passes the check but cannot
  be opened (a damaged image, a pipeline that names an unknown op) is reported in the window after
  it opens.
- An image named on the command line replaces the input that the pipeline file remembers. Given
  a pipeline and a `.py` together, Studio loads the pipeline's stages and shows the `.py` in the
  Program box.
- `--` ends the options: `fullseye-studio -- -name.png` opens a file whose name begins with `-`
  (so does `./-name.png`). Without `--`, such a name is refused as an unknown argument, and the
  message says how to open it.
- If the last session left an unsaved program or pipeline, Studio asks before it replaces it with
  a file named on the command line. When you keep your work (Cancel), the named file is not
  opened, and Studio says so on the status bar and on stderr. Without a display
  (`QT_QPA_PLATFORM=offscreen`), the question about an unsaved program is not shown and the
  program is kept; before this change such a start stopped for ever at that question.

### First-run guide

- `fullseye` with no arguments prints a short page of where to start: Studio
  (`fullseye-studio`, or `python -m studio` when the shell does not find that command), finding
  operators (`fullseye ops --search <term>`, `fullseye has <op>`), AI agents (`fullseye-mcp`,
  `fullseye guide --for-llm`), the documentation search (`fullseye-rag search`),
  `fullseye doctor`, the full guide (`fullseye guide`) and the optional setup
  (`fullseye setup --yes`). In 1.3.0 it printed only `fullseye setup --yes`. It exits with
  code 0 and does not start the setup.
- New command `fullseye guide`: the first steps in English or Japanese (chosen from the
  environment; `--lang en` or `--lang ja` to choose) — install, optional backends, Studio,
  finding an operator and checking its inputs and outputs, running a pipeline on your own image,
  connecting an MCP client, the documentation search, `fullseye doctor`, and reading the guide
  when the console scripts are not on `PATH` (`python -m fullseye guide`). Each step gives the
  commands, what you should see, and what to do when it differs. It only prints.
- `fullseye guide --for-llm` prints the same steps as Markdown for an AI agent, with the MCP
  workflow, the list of MCP tools and links to the documentation. Like `fullseye guide`, it
  chooses English or Japanese from the environment. The wheel also includes the English text as
  `fullseye/llms.txt` (the same as `fullseye guide --for-llm --lang en`). For an image result, the
  agent steps save the image with `fullseye pipeline`; `fullseye_export_json` is for small results
  such as measurements, because a full-size image is usually over its response limit.
- `fullseye guide --mcp-config <client>` prints the MCP server entry for the Python that runs it:
  JSON for `generic`, `qwen`, `claude`, `gemini`, `cursor`, `vscode` and `copilot-cli`, and the
  `[mcp_servers.fullseye]` TOML table for `codex`. The guide gives the registration and check
  commands for Qwen Code, Claude Code, Gemini CLI and Codex CLI (checked against each client's
  documentation on 2026-12-18), says which settings file each client reads, warns against
  committing this PC's paths into project files that others share (`.mcp.json`,
  `.cursor/mcp.json`), and shows how to let the MCP server read your own files
  (`FULLSEYE_MCP_ROOT` in the `env` of the server entry, then restart the client).
- README: a "First 5 minutes" section near the top — install, start Studio, and where to go next.

### MCP registration (`fullseye setup`)

- `fullseye setup` registers the MCP server with Claude Code in the user scope
  (`claude mcp add --scope user`): the entry goes to the top-level `mcpServers` of
  `~/.claude.json` (`$CLAUDE_CONFIG_DIR/.claude.json` when that is set) and works in every folder.
  1.3.0 ran `claude mcp add fullseye -- fullseye-mcp` without `--scope`, which wrote a local
  entry for the folder setup ran in. The plan that setup prints names the user scope and the
  settings file.
- The entry names the server by absolute path: the `fullseye-mcp` script of the Python that runs
  setup, or `<that python> -P -m fullseye.mcp` when the script is missing. The bare name
  `fullseye-mcp` that 1.3.0 wrote was looked up on the client's `PATH` and was not found when the
  environment was not activated. The registration commands and the JSON example that setup shows
  use the same form, as do the commands that `fullseye-rag` and `fullseye-mcp --help` print, the
  Claude Code row of `fullseye guide` and the README tables. The JSON is written in ASCII so that
  a folder name with other letters survives a cp932 or cp1252 console.
- Only a user-scope entry counts as registered, so running setup in another folder no longer
  skips the registration because of a local entry. When the current folder (its real path, or the
  git folder above it) still has the old local entry with the bare `fullseye-mcp`, setup says so
  and gives `claude mcp remove fullseye -s local`; it does not change the entry itself.
- On Windows, setup runs npm's `claude.cmd`. 1.3.0 picked the extensionless shell script that npm
  puts next to it, and the automatic registration failed with WinError 193. `claude.cmd` runs
  through cmd.exe, so setup quotes it and does not run it when a path has a character that
  cmd.exe would cut or expand there (for example `&` in a folder named `R&D`). It then prints the
  JSON entry to add to the top-level `mcpServers` in `~/.claude.json`, and says whether to
  reinstall Claude Code or the Python environment that has Fullseye. Paths with spaces, such as
  `Program Files (x86)`, still run.

### Runnable op examples

- New `fullseye/op_examples/`, shipped in the wheel: one page per op with every example that runs
  as it is, each under a Japanese / English heading with a one-line task in both languages, so a
  local search over files (for example zvec-grep, which Qwen Code uses) finds an example by what
  you want to do. The pages are installed with the package; MCP help does not link them yet. The first family is the optical drawings: `lens_system`,
  `lens_section_drawing`, `lens_element_drawing`, `noncoaxial_drawing`, `vision_setup_drawing`,
  `drawing_svg`, `drawing_dxf`, `drawing_raster`, `svg_entities` and `dxf_entities` — 28 examples
  (a single lens, a Cooke triplet, a cemented doublet, an asphere with its ISO 10110-12 sag table,
  tolerances, object-side and bi-telecentric lenses, a fold mirror, a periscope, an epi
  beamsplitter, Scheimpflug, an off-axis parabola and machine-vision setups). The examples come from
  the calls of the PoCs. `tests/test_op_examples_2026_12_22.py` runs every one in a fresh process.
  More families follow in the next patch releases.
- Writing them found that the two prescriptions of `linescan.linescan_lens_example` (`"linescan"`,
  `"cmount"`) have a negative edge thickness on their first element at the clear aperture and on
  their third element at the default outer diameter, so the drawing ops refuse them (ValueError, as they should); they have no drawing example. To be fixed in a patch
  release.

### Documentation

- README: how to start Studio — the `fullseye-studio` command, `python -m studio` (or
  `py -m studio`) for a shell that does not find the command, opening files from the command
  line, and the Start-menu entry that the first start adds.
- README, Install: a line for installing from the Tsinghua TUNA mirror in mainland China, and a
  collapsed section "If `pip install` is slow or fails" — six mainland-China PyPI mirrors
  (Tsinghua TUNA, Alibaba Cloud, USTC, Tencent Cloud, Huawei Cloud, BFSU), how to make one the
  default so that `fullseye setup` uses it too and how to undo that, and notes on a mirror that
  lags a new release, company proxies, a PC without a network connection
  (`pip download`, then `pip install --no-index --find-links`) and uv. `docs/README.zh.md` has
  the same section in Chinese. The mirrors were checked from Japan on 2026-12-20 (each listed
  fullseye 1.3.0 with the same sha256 as PyPI; a full install was tried from TUNA only); their
  speed from mainland China was not measured.
- README, Install: comments are on their own lines and the checkout install is three lines, so
  the block can be pasted into Windows PowerShell 5.1. In cmd.exe each comment line prints
  "'#' is not recognized as an internal or external command", and the commands still run.
- `help(fullseye.list_ops)` gave the size of the typed-ledger tier as 1,238 ops. That was the
  count on 2026-09-25 (0.2.3); the tier has 2,889 ops. The docstrings of `list_ops` and
  `ledger_rows` now give the current count and say which date the old one belongs to.
- The `fullseye-ops` skill that `fullseye-rag` installs (SKILL.md) recommended
  `fullseye_plan_chain`, an MCP tool that 1.3.0 had already removed. It now recommends
  `fullseye_plan`, and it says how to find an op: the search by meaning takes seven languages,
  zero hits does not mean the op is absent, the name searches read English identifiers only, and
  the minimal MCP profile leaves out some tools. It names four of them; the minimal profile
  offers 11 of the 24 tools of the full profile, so it leaves out 13.
- MCP, full profile: the descriptions of `fullseye_find_ops` and `fullseye_search_ops` say which
  search takes Japanese, that zero hits does not mean the op is absent, how to widen or narrow a
  search, and that `fullseye_search_ops` also matches tier names. The full tools list grows from
  4,497 to 4,611 tokens (`docs/MCP.md`); the minimal profile is unchanged at 1,165 tokens.
- The optical-drawings capability page said that cemented and aspheric element drawings and
  sections of tilted or mirrored systems are refused. They have been drawn since 2026-10-18:
  `lens_element_drawing` draws a cemented group as one assembly drawing and an asphere with an
  ISO 10110-12 sag table, and `lens_section_drawing` hands a tilted or mirrored prescription to
  `noncoaxial_drawing`. The page and `docs/CAPABILITIES*.md` now say so. A negative edge
  thickness is refused (`ValueError`) only for a `raytrace.lens_system` table without mirrors,
  tilts or decentres, by its section (at the clear aperture) and by its element drawing (at the
  outer diameter). A section handed to `noncoaxial_drawing` — any mirror, tilt or decentre, or a
  `raytrace3d.noncoaxial_system` even when centred — does not check the edge thickness; this is to
  be fixed in a patch release. The op page of `lens_section_drawing`, generated from its
  docstring, still states the refusal without this scope until then.
- `lens_element_drawing` drew a surface with an `a2` term or the `odd` power series in ways that
  did not match the prescription — for example as a sphere or a plane with an empty sag table,
  or with an outline and sag table that included the terms but a printed equation and
  coefficients that did not. It now
  refuses any surface with an `a2` or `odd` term (`ValueError`); drawing it, with an outline, sag
  table, equation, EFL and edge check that agree, is planned for a patch release. The op page of
  `lens_element_drawing`, generated from its docstring, still promises a sag table for every
  aspheric face until then.
  The radius-tolerance fringes now require the sag at both perturbed radii (a conic that the
  tolerance moves off the clear aperture raises `ValueError` instead of printing a one-sided
  callout) on a single-element drawing — a cemented assembly drawing does not check the range
  of its radius tolerance yet. The Monte-Carlo EFL note keeps the conic and even terms, so a
  paraboloid wider than its radius draws instead of raising a math domain error, and it counts
  the failed trials — a perturbed prescription that cannot be built or rays that miss the
  image (`ALL FAILED` when no trial succeeded, instead of `p5 inf / p95 inf`)
  (`tests/test_optdraw_asph_terms_2026_12_22.py`). Not fixed yet (next patch release): the
  CX / CC label of a plane-base aspheric face follows the sign of R = ∞ rather than its sag, so a
  concave face can be labelled CX.
- The recommended pipeline of the optical-drawings capability page lists `drawing_svg`,
  `drawing_dxf`, `svg_entities` and `dxf_entities` one after another, but each writer takes the
  drawing dict and each reader the file its writer wrote, so the steps do not chain as listed
  (`drawing_dxf(drawing_svg(d))` raises `ValueError`). The page's text describes the right use;
  the recipe line is to be redrawn in a patch release.
- `fullseye-rag` lists Hindi among the languages of its search (seven in all).
- `docs/INTEGRATION.md` pointed agents at `~/.claude/skills/image-processing/`, which Fullseye
  does not install. It now names the `fullseye-ops` skill that `fullseye-rag` installs.

### GPU (CuPy)

- Fixed: with CuPy installed, `device="cuda"` (and `device="auto"` on a computer with a CUDA GPU,
  for large enough images) could return the input image unchanged instead of the result. This
  affected operators on the GPU allow-list that use SciPy's `ndimage` (`frei_amp`, `gabor`,
  `dots_image`, `gray_opening_shape` and others); the cause came in with 1.2.10 and is in 1.3.0.
  A warning was printed once per operator, but `fullseye.fallbacks()` stayed empty and
  `on_error="raise"` did not raise. On a 256×256 test image, 57 allow-listed operators returned
  their input before this fix. These
  operators now run on the GPU and match the CPU, and any failure inside the GPU path is recorded
  in `fullseye.fallbacks()` (`source="gpu"`) and the operator runs on the CPU, or raises under
  `on_error="raise"`. The default `device="cpu"` was not affected.

### Release checks

- `tools/ci_wheel_check.py --compare`, which compares the summary of the built wheel with the
  summary of the source checkout before a release, now refuses a summary that lacks a key it
  reads, a list of missing files that is not a list, a `guide_present` that is not `true`, and a
  summary that is not JSON or not a JSON object. Each prints an NG line that names the side and
  the key, and the check exits with code 1. Before, a missing key was read as "nothing missing"
  and passed, and a summary that was not JSON stopped the check with a traceback. The check also
  removes its temporary folder when it exits.

### What the 1.3.0 notes planned for 1.3.1

None of these is in 1.3.1. `realrun` has not changed since 1.3.0: it keeps the 1.3.0 coordinate
convention and results, and its 1.3.0 known issues still apply.

| Item in the 1.3.0 notes | Where it went |
|---|---|
| Native routing: the Rust/C core as the standard `fullseye-core` dependency | Planned for 1.3.2. Native routing stays inactive, as in 1.3.0. |
| Known issues: incorrect distance and nearest pixel from the realrun distance transform at non-dyadic pitches | Not fixed in 1.3.1 (see Known limitations). Planned for a 1.3.x patch release if the fix can be separated from the change of returned positions, otherwise for 1.4.0. |
| Planned for 1.3.1: returned positions in frame units | Planned for 1.4.0 |
| Planned for 1.3.1: position inputs in frame units | Planned for 1.4.0 |
| Planned for 1.3.1: boxes in frame coordinates and `bbox_index` | Planned for 1.4.0 |
| Planned for 1.3.1: NaN from `centroid` for an empty region | Planned for 1.4.0 |
| Planned for 1.3.1: matching winding of `convex_hull` and `contours` | Planned for 1.4.0 |
| Planned for 1.3.1: `0.0` instead of `-0.0` | Planned for 1.4.0 |
| Planned for 1.3.1: measurements in frame units | Planned for 1.4.0 |
| Planned for 1.3.1: 3-D equivalent ellipsoid radii | Planned for 1.4.0 |
| Planned for 1.3.1: `ValueError` for NaN thresholds and negative indices | Not in 1.3.1 |
| Planned for 1.3.1: records for dict and tuple results | Not in 1.3.1 |

### Known limitations

None of these is fixed in this release. The first six are unchanged from 1.3.0. The seventh
is a limit of the command-line file arguments that 1.3.1 adds. The last one is a Pillow
advisory published on the day of the release check.

- At non-dyadic pitches such as `0.1`, `0.7` or `1/3`, the realrun distance transform can
  still return an incorrect distance and nearest pixel, as in 1.3.0. This affects
  `distance_transform`, `signed_distance`, `hausdorff_distance`, `inner_circle` and
  `split_touching`, and `min_distance`, `nearest_element` and `medial_axis`, which use the same
  transform. Checks at pitches `1`, `0.5`, `0.25` and `(1, 2)` found no errors. The fix that the
  1.3.0 notes planned for 1.3.1 is not in this release (see the table above).
- The Python function `fullseye.list_ops` still looks only in the image vocabulary unless
  `include_ledger=True` is passed; only the command line changed. `list_ops(search="telecentric")`
  returns an empty list (seven ops with `include_ledger=True`), and `list_ops(sort="table")`
  raises `unknown sort 'table'` (432 ops with `include_ledger=True`).
- A search for two or more words usually finds nothing: `fullseye ops --search "telecentric lens"`
  answers "0 ops match" although `telecentric_lens` exists. The search word is matched as
  written, spaces included, so a space before or after it can leave ops out without saying so:
  `--search "telecentric "` finds nothing, and `--search " edge"` finds fewer ops than
  `--search edge`. Search for one word (`--search telecentric`), or use
  `fullseye.op_find("telecentric lens")`.
- The name searches (`fullseye ops --search`, `fullseye has`, MCP `fullseye_search_ops`) read
  English identifiers only, so a Japanese word finds nothing and zero hits there does not mean
  the op is absent. Describe the task in words with `fullseye-rag search`, `fullseye.search_ops()`
  or MCP `fullseye_find_ops`, which take Japanese, English, Chinese, Korean, German and Hindi.
  The Python `fullseye.search_ops()` is that search by meaning, not the MCP name search
  `fullseye_search_ops`.
- `--sort` with capital letters leaves out typed-ledger ops without saying so, as it did in
  1.3.0: `fullseye ops --sort IMAGE` lists 571 ops, all from the image vocabulary, while
  `fullseye ops --sort image` lists 973 in 1.3.1 (478 and 880 with the base install). Write the
  kind in lower case.
- On Windows, pip installs torch from PyPI, and the torch wheels there are the CPU build
  (`torch.__version__` ends in `+cpu`). An extra that includes torch, such as `fullseye[gpu]`,
  therefore gives a torch that does not use the GPU. For the CUDA build, install torch from the
  PyTorch index first (https://pytorch.org/get-started/locally/), then install Fullseye.
- Studio opens a saved pipeline of at most 2,097,152 bytes (2 MiB), as in 1.3.0. A larger one
  named on the command line is refused with that limit as the reason.
- Pillow 13.0.0 is affected by GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940,
  published 2026-12-22): integer division or modulo in `PIL.ImageMath` of `INT32_MIN` by `-1`
  crashes the process. No fixed Pillow exists yet. Fullseye does not call `PIL.ImageMath`, so
  the release check lists it as an accepted exception until 2027-03-22
  (`docs/security/pip_audit_allowlist.json`). Code of your own that runs `ImageMath` on
  32-bit integer images from untrusted TIFF files is still exposed.

## 1.3.0 — 2026-12-17

### Native routing (inactive in this release)

- Added the top-level names `features_sift_fast`, `features_orb_fast`,
  `features_match_fast`, `native_route_status`, `native_routes`, and
  `clear_native_routes`.
- Leave `FULLSEYE_FEATURES_BACKEND` and `FULLSEYE_FILTERS_BACKEND` unset or set
  to `auto` in the 1.3.0 PyPI distribution. That distribution runs the Python
  paths and its `native` extra has no dependencies. A `native` request raises
  `RuntimeError` for direct calls and for gated filters through `fs.apply`,
  including with its default fallback policy. Invalid backend values raise
  `ValueError`. The feature `*_fast` functions always raise `RuntimeError` in
  this distribution.
- The Rust/C core is planned to ship as the standard `fullseye-core` dependency in 1.3.1.

### Dependency floors and NumPy 2 compatibility

- Raised the NumPy runtime and build floor to 2.0. The previous and new
  required runtime minimums are NumPy 1.23 → 2.0 and SciPy 1.10 → 1.13.
  Removed the NumPy 1.x CI jobs and compatibility branches while retaining the
  public `numpy_compat` entry point.
- Also raised these required dependency floors:
  scikit-image 0.20 → 0.23.1, imageio 2.28 → 2.34.2,
  tifffile 2023.1 → 2024.4.24, pandas 2.0 → 2.2.2, and
  matplotlib 3.5 → 3.8.4.
- Raised the floors for optional dependencies OpenCV (`opencv` extra)
  4.8.1.78 → 4.10.0.84, PyWavelets (`wavelets`) 1.4 → 1.6, and
  MediaPipe (`handpose`) 0.10 → 0.10.30.
- The `all` and `all-cpu` extras omit MediaPipe on Intel macOS because
  MediaPipe 0.10.30 and newer do not publish Intel Mac wheels. The `handpose`
  extra remains explicit and unmarked so unsupported installs fail visibly.
- Audited NumPy 2 / NEP 50 integer promotion at int32/Python-integer boundaries.
  CSR endpoints and offsets, region runs, and volume indices now widen to
  int64 before arithmetic, with regression coverage at overflow boundaries.

### Behavior changes

- `features_match` raises `ValueError` for float descriptors containing NaN,
  Inf or a nonzero imaginary part. In 1.2.11, non-finite inputs could produce
  matches at NaN distances, and casting complex inputs to real discarded their
  imaginary parts. Binary descriptors accept integers in `-128..255` and bools.
  Other binary inputs raise `ValueError`, including integers in
  `-256..-129`, which wrapped in 1.2.11. In 1.2.11, values of 256 or higher
  could raise `IndexError` and floating-point binary tables raised `TypeError`.
- The input checks above add a fixed cost of about 4 µs per call to
  `features_match`: 1.2.11 → 1.3.0 measures about 1.07x for a table of a few
  descriptors, and the ratio falls toward 1.0x as the tables grow.

### MCP

- `fullseye_find_ops` includes a speed field in compact results when an
  operator has speed information.

### Exact-endpoint run regions

Experimental: names, defaults and thresholds may change before 2.0.0.

- Added the `realrun` package: `RunSet`/`RunFamily` construction and set
  operations, binary and Domain grey morphology, boundary/topology and contour
  operations, distance and geodesic transforms, hull/shape measurements, and
  thinning/skeleton operations. The C/OpenMP accelerator is available when
  built manually from a Git checkout. The 1.3.0 PyPI distribution uses the
  NumPy paths, which produce the same results.
- Added thickness and moment invariants, pixel-centre contours, flat disc/ball
  grey morphology, 3-D Euler/convex-hull measures, and skeleton graph operations.
- Added morphological skeletons, granulometry and reconstruction morphology,
  region growth, dimension transforms, dynamic partitioning and shape selection.
- Added polygon scan fill, transform chains, iso-surface and Crofton measures,
  medial axes and touching splits, run-length/size distributions, Hausdorff and
  nearest-region distances, mean breadth, intrinsic volumes and element adjacency.
- Added `size_map` to split a region into a family by size.
- Added the 8-direction `perimeter_crofton`; 2-D `intrinsic_volumes` returns the
  Euler number, half-perimeter and area, while its 3-D form remains unchanged.
  Use unit pitch for the Crofton measures in this release (see Known issues).

### Public `realrun` API

- Types `DomainImage`, `Frame`, `RunFamily`, `RunSet`, `StructElem`.
- Constants `DEFAULT_QUANTUM`, `DENSE_RUNS_PER_ROW`, `GOLAY_LETTERS`.
- Functions `area`, `area_close`, `area_open`, `ball`, `bbox`, `bottom_hat`, `boundary`,
  `boundary_measure`, `box`, `central_moments`, `centroid`, `change_domain`,
  `circularity`, `clear_border`, `clip`, `closing`, `closing_by_reconstruction`,
  `complement`, `concat`, `connection`, `contains`, `contour_length`, `contours`,
  `convex_fill`, `convex_hull`, `convex_hull3`, `convexity`, `count`, `crop_domain`,
  `cross`, `diameter`, `difference`, `dilate`, `disc`, `distance_transform`, `drop_empty`,
  `element_adjacency`, `erode`, `euler_number`, `expand_regions`, `extrude`, `family_of`,
  `features`, `fill_up`, `fill_up_shape`, `from_footprint`, `from_labels`, `from_rows`,
  `full_domain`, `geodesic_dilate`, `geodesic_erode`, `get_domain`, `golay_elements`,
  `gradient`, `granulometry`, `grey_closing`, `grey_dilate`, `grey_erode`, `grey_opening`,
  `hausdorff_distance`, `hit_or_miss`, `holes`, `hu_moments`, `hull_area`, `hull_volume`,
  `influence_zones`, `inner_circle`, `inner_rectangle1`, `intersection`,
  `intersection_all`, `intrinsic_volumes`, `is_connected`, `is_disjoint`, `is_empty`,
  `is_family`, `iso_surface`, `last_path`, `line`, `map_chain`, `mean_breadth`,
  `medial_axis`, `medial_axis_reconstruct`, `mesh_volume`, `min_distance`, `mirror`,
  `moments`, `moments_2nd_invar`, `moments_2nd_rel_invar`, `moments_3rd_invar`,
  `moments_central_invar`, `morph_skeleton`, `morph_skeleton_reconstruct`,
  `nearest_element`, `only`, `opening`, `opening_by_reconstruction`, `partition`,
  `partition_dynamic`, `pattern_spectrum`, `perimeter_crofton`, `pixel_contour`,
  `point_distance`, `polygon_area`, `polygon_lengths`, `project`, `rank_region`,
  `reconstruct`, `rectangle`, `reduce_domain`, `region_thickness`, `roundness`,
  `run_lengths`, `run_stats`, `runlength_distribution`, `scan_fill`, `select`,
  `select_point`, `select_runs`, `select_shape`, `select_shape_std`, `signed_distance`,
  `size_map`, `skeleton`, `skeleton_endpoints`, `skeleton_junctions`, `slice_at`,
  `smallest_circle`, `smallest_rectangle2`, `sort_by`, `sphere`, `sphericity`,
  `sphericity_crofton`, `split_skeleton`, `split_touching`, `surface_area`,
  `surface_area_crofton`, `symmetric_difference`, `thickening`, `thickening_golay`,
  `thickening_seq`, `thinning`, `thinning_golay`, `thinning_seq`, `to_labels`, `top_hat`,
  `translate`, `transpose`, `union`, `union_all`, `zoom`.

### Known issues

- At non-dyadic pitches such as `0.1`, `0.7`, or `1/3`, the realrun
  distance transform can return an incorrect
  distance and nearest pixel. This was reproduced in `distance_transform`,
  `signed_distance`, `hausdorff_distance`, `inner_circle`, and
  `split_touching`. `min_distance`, `nearest_element`, and `medial_axis`
  use the same transform. Checks at pitches `1`, `0.5`, `0.25`, and
  `(1, 2)` found no errors. A fix is planned for 1.3.1.
- The `medial_axis` to `medial_axis_reconstruct(squared=True)` round trip
  can differ from the original region at pitches `0.1`, `0.7`, `1/3`, and
  `1e-6`. This issue is under investigation.
- Binary `erode`, `grey_dilate`, and `grey_erode` can raise `ValueError` on
  1-D regions with a flat structuring element.
- `dilate` does not accept the `border=` keyword supported by `erode`,
  `opening`, and `closing`.
- Realrun's `perimeter_crofton` uses 8 directions and differs from scikit-image's
  4-direction default.
- Use pitch 1 for `circularity`, `perimeter_crofton`, `surface_area_crofton`,
  `mean_breadth`, `sphericity_crofton`, and the perimeter, breadth and surface
  terms of `intrinsic_volumes` in 1.3.0. These measures mix frame-unit areas
  or volumes with run-unit lengths. A 10 × 20 pixel rectangle at pitch 2
  has a physical perimeter of 120, while `perimeter_crofton` reports 229.2
  and `circularity` is 2.04.

### Planned for 1.3.1

- Returned positions. In 1.3.0, pixel `c` spans `[c, c + 1)` in run
  coordinates, with its center at `c + 0.5`. The returned positions use
  that convention in `centroid`, the `center<i>` fields of `features`, the
  `center` fields of `moments`, `inner_circle`, `smallest_circle`, and
  `smallest_rectangle2`, the vertices of `convex_hull`, `convex_hull3`,
  `contours`, and `iso_surface`, and the endpoints of `diameter`.
  `inner_circle` uses the pitch to choose the center pixel and returns its
  position in run coordinates. The plan is to return positions in frame
  units, with pixel centers at integer coordinates in the default frame.
  Remove any call to `Frame.to_physical` applied to these results when
  migrating to the planned API. For example, at pitch `(2, 4)` and origin
  `(10, 20)`, pixel `(2, 3)` has a 1.3.0 centroid of `(2.5, 3.5)`.
  Applying `Frame.to_physical` gives the physical center `(15, 34)`, the
  planned result.
- Position inputs. In 1.3.0, `contains`, `select_point` and
  `point_distance` take a run-coordinate `point`, `mirror` takes a
  run-coordinate `center`, `scan_fill` takes run-coordinate vertices in
  `rings`, `clip` takes a run-coordinate `box`, and `translate` takes
  a run-coordinate `offset`. The plan is to use frame units for these
  arguments. `contains` and `select_point` are planned to use the pixel
  containing the point. Raw runs and `RunSet.from_rows` are expected to
  retain run coordinates. In the default frame, reusing
  `mirror(center=H/2)` would shift the result by one pixel under the
  planned convention. Use `center=(H - 1)/2` along an axis of length `H`
  for the image midpoint in that frame.
- Boxes. In 1.3.0, `bbox` gives bounds in run coordinates. The plan is
  to express the outer pixel edges in frame coordinates and provide integer
  pixel indices through `bbox_index`. This covers `extent`, the eight
  functions and two `to_dense` methods that take `box` (including `clip`),
  `clear_border`, and the `rectangle1` criterion in `select_shape_std`.
- Empty regions. `centroid` returns `None` in 1.3.0. NaN is planned.
- Winding. `convex_hull` and the outer ring from `contours` have opposite
  winding in 1.3.0. Matching winding is planned.
- Signed zero. A horizontal region can yield a `moments` angle of `-0.0`,
  and `pattern_spectrum` can return `-0.0` in a bin. The plan is to return
  `0.0` in these cases.
- Units. In 1.3.0, the `area` field of `moments`, `hull_area`,
  `hull_volume`, `surface_area`, the length from `diameter`, and the radius
  from `smallest_circle` use run units. The plan is to report measurements
  in frame units and use consistent units in `circularity`,
  `perimeter_crofton`, `surface_area_crofton`, `mean_breadth`,
  `sphericity_crofton`, and the perimeter, breadth and surface terms of
  `intrinsic_volumes`.
- Equivalent ellipsoid radii. The 3-D `moments` radii in 1.3.0 use the 2-D
  formula `2 * sqrt(λ)` for covariance eigenvalues `λ`. The planned 3-D
  formula is `sqrt(5 * λ)`.
- Input validation. NaN thresholds and negative indices are planned to
  raise `ValueError`. In 1.3.0, a NaN lower threshold in `select_shape`
  selects nothing, and `select(F, -1)` selects the last element of a
  nonempty family.
- Return values. The plan is to use records for dict and tuple results.
  Key lookup and tuple unpacking are expected to keep yielding the same
  values through a warning in 1.5.0 and to be retired in 2.0.0.

### Planned for 1.3.2

- `grey_dilate`, `grey_erode`, `grey_opening`, and `grey_closing` return
  float64 in 1.3.0. They keep the requested output Domain (the input Domain
  by default), including positions with no input Domain pixel in the
  window. For example, with a zero-radius window and an expanded output
  Domain, such positions can contain infinite values. The plan is to
  preserve the input dtype and omit positions whose windows contain no
  input Domain pixels from the output Domain.

Name and spelling changes are planned for 2.0.0 after a `FutureWarning` in 1.5.0.

## 1.2.11 — 2026-12-14

### 断層撮影・体積・MCP の境界値

- Windows の NumPy 1.x でも shape の積と bool/int32 の累積値を 64 bit 以上で数え、gyroid、range-Doppler、GPU 断層撮影、圧縮率などの大きさ・予算・オフセット検査が 2^31 要素で巻き戻らないようにしました。巨大な入力は実体化する前に従来の上限で断り、Windows × NumPy 1.26 の専用 CI で固定します。
- `projection_angles` は、有限な巨大 `span_deg` でも比率を先に区間へ収めてから尺度化し、`uniform`・`golden`・`bit-reversed` の全方式で非有限角度を返さないようにしました。通常域では従来の演算順を保ち、180 度の既存列は bit 単位で変わりません。
- Richardson–Lucy 体積復元は、有限な PSF を最大値で尺度化してから合計 1 に正規化するようにしました。PSF を正の定数倍しても、合計の overflow で全 0 の結果になりません。
- `vol_euler_number(connectivity=18)` は、公表された 18/18-prime の組に従って空洞を数え、返す前に 3 つの Betti 数の非負性と Euler の恒等式を検査するようにしました。中心を 6 近傍が囲む配置は、`(objects, tunnels, cavities)=(1, 0, 1)` です。
- CPU の back-projection と SART は検出器補間を共通化し、最終 detector bin の中心では一つ手前でなく最終 bin を直接読むようにしました。最終 bin だけが 1、一つ手前だけが 1、全 bin が 1 の入力を CPU・SART・GPU 補間で照合しています。
- `fullseye_export_json` は、RLE の run 長の桁数、区切り、shape、JSON 封筒を含む上界を事前に数えるようにしました。応答上限を超える region / mask は、run の Python list と JSON を実体化する前に断ります。
- `fullseye_estimate_distortion` は、MCP 境界で K の有限性、正の焦点距離、非特異性を検査します。数値計算の RuntimeWarning は絶対ソースパスを stderr に出さず、パスを含まない tool error に変換します。

### Studio の信頼性

- Python モードの条件付きブレークポイントで、条件の評価中に実行時間の上限を超えた場合は、対象の行を実行せず時間切れとして止めるようにしました。通常の真の条件では、従来どおり対象の行を実行する前に停止します。
- エクスポートした Python と Studio の結果を照合するとき、複素数の実部と虚部を別々に検証するようにしました。一方の成分が NaN でも、もう一方の有限値の差、NaN の位置、無限値、許容誤差を見落としません。
- Value Inspector で辞書やリストなどの中身を開くとき、派生クラスが上書きした読み取り処理を GUI スレッドで実行しないようにしました。組み込みコンテナは従来どおり展開でき、安全に判別できない値は「変数が無い」表示になります。
- 新しいプロジェクトを作る前に、ルートと標準フォルダ名の衝突をすべて確認するようにしました。ファイルなどが標準名を使っている場合は、既存の内容を保ったまま、途中のフォルダを残さず失敗します。
- Audio・Document・Robot の viewer、Detailed log、Files you can open、Run a ledger op の各ウィンドウは、閉じた時点で破棄するようにしました。閉じたウィンドウが Studio の子や言語切り替えの登録に残らず、保持していた画像・音声・実行状態も解放されます。

### 試験の門

- 登録簿へ 7 op を追加する圧力 plugin と Studio の timer を 50 ms に縮める圧力 plugin を、専用の CI step から明示的に読み込むようにしました。各 plugin の番兵試験は、`-p` で実際に圧力が掛からなければ失敗します。
- 余分な末尾を 1 値だけ持つ legacy genome の試験は、先頭 18 値を互いに異なる非境界値にし、末尾に別の目印を置くようにしました。末尾を捨てる実装と先頭を捨てる実装を、入口と codegen の段・係数で区別します。
- 偏光の非既定 layout と volume mesh の axes 試験は、値を `zip` で比べる前に、偏光 4 枚、mesh 3 系統の非空・同数、label 集合の一致を要求するようにしました。
- optional backend 不在時の 3D op 登録、決定的 texture の ORB 検出、Studio dock の floatable feature、Studio project の遅延 Qt import を、常に真にならない表明で検査するようにしました。

### 挙動の変化

- `read_events` は、NPY/NPZ の宣言 payload が実体の長さと一致しない入力、および 536,870,912 bytes を超える宣言を確保前に ValueError として断るようになりました。たとえば 128-byte の NPY が 17,179,869,184 bytes を宣言する入力は読込みません。glTF の count / offset / length / index / mode は `3.5`、`True`、`-1` のような整数でない値または負値を切り捨てず、JSON glTF と GLB の `bufferView.byteLength` の欠落や buffer 範囲外の宣言も断ります。
- ZMX の `CURV`・`DISZ`・`GLAS`・`CONI`・`DIAM`・`ENPD`・`FNUM`・`OBNA`・`WAVM`・`PWAV` で必須値が欠ける入力は、`IndexError` ではなく行番号と keyword を示す ValueError になります。`moment_axes` / `match_pca` は `(N, 3)` でない点群、`mesh_to_voxel` / `mesh_to_points` は `-1` や `3.5` の face index を断ります。
- `spc_hotelling_t2` は既知母数でも 0 行の data を断ります。`msa_anova_table` は誤差 0 の反復設計で、正の分子の F 値を `inf`・p 値を `0`、`0/0` を `nan` として返します。`gum_monte_carlo(power=1.000001)` のようなほぼ整数の冪は断り、正の厳密整数だけを受け付けます。

### 輪郭交点・点群法線・検証の直し

- `contours_xld2` の line・segment・contour・circle 交点は、入力を float64 にそろえ、辺の始点からの局所パラメータと辺長に比例する頂点許容で求めるようにしました。大きな座標にある短い辺でも内外を取り違えず、頂点を通る交点は隣接する 2 辺から重複して返さず入力頂点の座標で 1 点だけ返します。
- `tools_geom` の `intersection_lines`・`intersection_segment_line`・`intersection_segments` は、絶対座標の式でなく近い始点からの局所パラメータで交点と範囲を判定し、大きな整数は誤差上限に応じて厳密に扱います。非有限入力は文書どおり fail-soft にし、float32 入力にも float64 の戻り値を返します。演算順の変更により、通常入力でも 1.2.10 と bit 単位では一致しないことがあります。
- `tb_estimate_oriented_normals` の構造化探針を、局所近傍が共線になる共通点群から、法線の定まる曲面格子へ替えました。正しい曲面入力を全ノブで通し、実装の失敗を探針の退化による対象外として見逃さない門にしました。
- `poc_em_second_opinion` は、合成データの融合正例が面積だけで完全分離できる交絡を限界として表示し、合成データから膜弦の優位を主張しないようにしました。融合の優位は実 CREMI、合成代替は分断だけの所見とし、面積だけの基準が膜弦を上回ることを回帰試験で固定します。
- `estimate_oriented_normals`・`estimate_point_normals`・`estimate_normals` は、局所近傍が退化した行だけを NaN とし、法線が定まる行の計算を続けます。下流の orient・EGI・PPF は未定義行を除外し、有限な法線が必須の入口は fail-soft にします。点群全体が退化した入力は引き続き拒否し、近共線の限界を docstring に明記しました。

### 中核フィルタ・領域・分割

- `blob_distance` と `blob_count_interval` は画像外も背景として扱い、画像端に接する
  物体でも正しい距離・種を返す。`expand_gray` と `expand_gray_ref` は固定 1,000 回で
  打ち切らず収束まで成長し、`profile_stats` は 1 点の profile を `edge_at=0` として返す。
- core filters・region・segmentation の確定 13 件を修正した。1 行/1 列の位相相関、
  hit-or-miss、4 連結 blob の分割、空間方向、broadcast region、画素格子、graph cut、
  符号付き法線計測に、誤結果側と従来の正常入力を同時に固定する回帰試験を追加した。
- `phase_correlation_shift` の局所 DFT と blob の最大ラベル比例の補助表は、入力サイズから
  決めた上限を超える要求を密配列の確保前に `ValueError` で断る。
- 有限な高ダイナミックレンジ画像でも、P-tile・標準化・robust σ・OpenCV 用 8 bit
  量子化・位相相関が尺度不変な結果を保つ。`xcv2_hitmiss` は画像外を一致とせず、
  Minkowski 演算は全 False の構造要素を名指しで拒否する。

### 中核フィルタ・領域・分割の挙動の変化

- `filters_arith.div_image([[0.50, 0.25]], [[0.00, 1.00]])` は、有限入力から
  `[[NaN, 0.25]]` を返していた。HALCON のゼロ除算規約に合わせ、`[[0.0, 0.25]]` を返す。
- `hierarchical_watershed(n_regions=...)` は、同値 dynamics のため指定数を表せない時に
  別の領域数を成功として返さず `ValueError` とする。graph cut の二乗コスト overflow、
  片側だけの Minkowski 参照点、異なる画素格子、零または相殺する法線も同様に fail-closed とする。
- `xcv2_hitmiss` の画像外は、前景・背景のどちらの必須近傍も満たさない。Minkowski 和・差と
  `erosion2` / `dilation2` は、有効画素を持たない構造要素を `ValueError` で断る。

### 輪郭・照合・3-D 骨格

- 穴を含む XLD 集合演算の結果を次の集合演算・領域交差へ渡しても、内側の輪郭を前景へ戻さないようにしました。明示的に閉じた輪郭の平行オフセットは閉点を保ち、2 voxel の 3-D 骨格は 2 端点・1 枝として返します。
- XLD の閉点判定を輪郭の尺度に合わせ、微小な開輪郭を閉輪郭として扱わないようにしました。閉輪郭ブール演算、点統計、多角形近似、点内外判定で同じ規約を使います。
- 閉輪郭・閉多角形の集合演算と領域交差は、開いた fragment を暗黙に閉じず、確保やラスタライズの前に `ValueError` で断ります。明示閉点を持つ輪郭の Fourier 平滑化は閉点を保ちます。
- 全面前景 volume の EDT、回転した鞍点、3 頂点未満の丸め多角形を修正し、境界の背景規約、Hessian の主曲率、入力点数の契約を明示しました。
- MI の同時ヒストグラムと ORB の段数配列を入力寸法から確保前に制限しました。shape matching は負の閾値でも未走査の `-1` 番兵を一致として返さず、translation ECC は線形部分が恒等でない初期 warp を拒否します。
- SIFT の尺度段数、位置合わせの反復・capture-range 試行を実行前に制限しました。特徴記述子の距離は行のかたまりごとに計算して全組合せの行列を保持しません。shape model は HALCON と同名の 3 種以外の `metric` を明示的に拒否します。

### 輪郭集合演算の挙動の変化

- `union2_closed_contours_xld` へ終点を繰り返していない四角形を渡すと、1.2.9 は暗黙に閉じて面積 `30.0` の 1 輪郭を返しました。修正後は `ValueError` で断ります。他の 8 個の閉輪郭・閉多角形入口も同じ規約です。明示的に閉じた従来の入力はそのまま通ります。

### 色・macro・進化・コード生成

- 色移しは空の参照画像を断り、グレー専用 API は RGB/RGBA 入力を断ります。共焦点の外部較正表は狭義単調なものだけを受け付けます。Poisson 合成は RGB source を RGBA destination へ合成して destination の alpha を保ち、RGBA source から RGB destination への合成とその他のチャネル数の不一致を断ります。
- macro は既存の演算子と同名では登録できず、壊れた DNA store が既存演算子を置き換えることもありません。FScript は空画像の灰度統計を分岐へ流す前に明示的に断ります。
- robust 進化は選抜した seed の champion と pareto を対で保存します。視覚ループの記録遅延を実際のバッファ段数と一致させ、`gens=0` でも初期集団全体から champion を選びます。
- 色・分光・四元数の計算で、RGB のチャネル順、降順の色収差較正、有限な大振幅、参照補正後の平らなスペクトル、RGB 画像の軸を正しく扱うようにしました。
- 進化では、既定 metric が対応しない target の次元を断り、連続 parameter の cache を実行値そのもので区別します。負の世代数と 0 以下のデータ個数・画像サイズは成果物を作る前に断ります。
- codegen は champion の入力 sort を引き継ぎ、生成物を workdir の内側に限定します。FImage/FScript、EAN-13 の鏡像、DAG の外部入力 sort も入口で矛盾を断つか、向きに合う契約で処理します。

### Bayer 復元の挙動の変化

- `cfa_to_rgb` は 4 種類の Bayer 配置で、文書・`color` sort・下流 op が定める RGB 順を返します。以前の実装は OpenCV の変換定数の選択が逆で BGR 順を返していたため、赤と青のチャネル値が入れ替わります。

### CLI・I/O・Studio の境界値

- CLI が表示する PowerShell コマンドの引数を安全に引用し、XLSX の非有限値を空欄にせず文字列で保持します。JSON table の非有限値と不正な contour shape は書込み前に拒否します。
- 型付き op 検索で同名 variant の `ledger` / `facade` 出所を実際の入口へ限定し、不完全な help cache は使用中でないことを確かめてから退避・再構築します。
- Studio の大きい整数の roundtrip 比較、batch summary の列名衝突、XML quantity の往復、開いた dialog の言語切替を修正しました。
- Studio Program は不正な時間上限と変換時の非有限 knob を実行前に拒否し、変数一覧の更新で利用者が差し替えた属性を評価しません。
- Studio Program は最後の段が終わった直後にも時間上限と停止要求を確認し、Value Inspector は辞書の任意の鍵を表示するために利用者の特殊メソッドを実行しません。

### 数値・ファイル I/O・3-D の境界値

- FITS/glTF の非有限・零長 transform、退化した homography・点群近傍・CT geometry、範囲外の signal cutoff を名指しで断るようにしました。
- 校正 K の skew、非立方 volume の SH 記述子、点群特徴量の重複点、瞳ぼけの端部光束、吸収膜の R/T/A、float64 全域の volume 濃度変換、Richardson–Lucy の大きな有限 floor、自由 gauge の最小 pose graph を、それぞれ文書どおり扱うようにしました。

### 多変量・C ABI・色変換の境界値

- MT 法は外部の逆相関行列の対称性・有限性・正定値を検査し、有限な極小・極大距離の S/N 比を log 領域で計算します。PLS の交差検証は、すべての fold が実際に学習できる成分だけを Q² と自動選択に使います。
- C ABI 0.1 の `runtime_root` / `python_home` は共通の 98,301 byte 上限内で NUL 終端を確認してから読みます。MCP の table Markdown は既定の行・列上限を守り、省略件数を表示します。
- Stokes/Jones の batch helper は CPU 正本と同じ有限性・broadcast 契約になりました。外部データに依存しない回転規約、膨張の参照点の向き、tuple glass の屈折率感度を空振りしない試験に直しました。
- OpenCV が無い標準 install でも NumPy/SciPy だけの color op を登録し、`access_channel` と OpenCV と完全一致する 8-bit HSV の `trans_from_rgb` / `trans_to_rgb` を利用できます。Lab / YUV / XYZ は 1--2 LSB 違う近似を返さず `MissingBackendError` で `fullseye[opencv]` を案内します。入門の CLI/Studio 手順は、任意の作業フォルダで動く `python -m fullseye` / `python -m studio` を使います。

## 1.2.10 — 2026-12-10

### Studio のレポート用コピー(RC2・RC2b)

- Studio に **レポート用にコピー** (`Ctrl+Shift+C`) を追加しました。現在の処理列、Problems、表示レンジ、版、入力 basename、UTC の日時を `image/png`・`text/html`・TSV の `text/plain` としてクリップボードへ出力します。Pipeline と Problems の表は右クリックから単独でもコピーできます。絶対パスと利用者名は出力しません。
- Feature CSV のセルを標準 CSV の quoting で書くようにし、名前にカンマ・引用符・改行が含まれても列を壊さないようにしました。通常の数値・名前の出力は従来どおりです。
- レポートに入る文字列(Problems の文・例外の文・段の名前など)の中の絶対パスはファイル名だけに、利用者名は伏せ字にします。Studio の画面の表示は変えません。

### SPD8 measured startup and MCP speed work

- MCP validation now reuses an immutable normalized graph snapshot and rebuilds it only when the operator registry or catalog fingerprint changes. The cache is lock-protected and preserves canonical validation JSON.
- Optional backend imports are resolved on first use. `import fullseye` retained 964 listed operators and 947 registry names, with identical catalog fingerprints before and after (`fc79ae9a3287175a379a2b4c3a351c4b2c5a2e21ffb29f228790c5ecdb8c4817` for `list_ops`).
- Measured on the same Windows/Python 3.11 environment with seven fresh processes: `import fullseye` median 1,498,212 µs → 774,299 µs; Studio offscreen import median 2,423.8 ms → 975.2 ms; direct MCP initialize path median 1,702.6 ms → 717.0 ms.

### 挙動の変化

- SSIM / MS-SSIM と SSIM map は、K1・K2 の負値・NaN・Inf を ValueError として断るようになりました(K1=0 は 1.2.5 互換で受けます)。
- genome を読む入口は、長さ 19 を超える入力を切り詰めず ValueError として断るようになりました(長さ 19 以下は従来どおりです)。
- `measure_pos` は負・NaN・Inf の spacing と、長さがあるのに spacing が 0 の measure を ValueError として断るようになりました。radius=0 で座標が一点へ退化した measure は 1.2.9 互換で受け、空の結果を返します。

- 近い op 名の提案を編集距離と共通部分比率の共通判定に統一しました。`Catalog.nearest("bogus")` は修正前 `['bounds']` から修正後 `[]`、`gausian` は `['gaussian']`、`otsu_thresh` は `['otsu']` となり、`op_find("otsu_thresh")` の先頭も修正前 `cv_otsu` から修正後 `otsu` になりました。

- 1.2.10 の開発中に入った `featmatch` の整数画像の尺度変更を取り消し、1.2.9 と同じ扱いに戻しました。未公開の変更だったため、利用者から見た 1.2.9 との差はありません。
- HDevelop 風と、直線の代入だけで静的に確定できる Python 風の Program は、sort の不一致を実行前に断るようにしました。`otsu → sobel_amp` の再現では、修正前は HDevelop/Python とも 2 段を走らせてから失敗していましたが、修正後は 0 段で行番号つきの誤りを返します。動的な Python の並びは従来どおり実行時に扱います。
- HDevelop 風の定数でない `if` は、1.2.5 互換の then 側実行を保ったまま、該当行に警告を 1 件出すようにしました。修正前は警告 0 件、修正後は 1 件です。定数条件は引き続き警告 0 件です。
- `BatchPlan.summary()` に UI 言語を渡せるようにし、Studio の日本語 UI では `対象 1 画像、出力先 results/、同名: 上書きしない` のように表示するようにしました。修正前の `summary()` は日本語 UI でも英語、修正後は日本語で、英語 UI の文は従来どおりです。

## 1.2.9 — 2026-12-07

- Studio の実行・バッチ・ファイル・素材の操作で出る案内を 6 言語にそろえ、実行中・完了・断った理由を画面に出すようにしました。バッチの出力先が入力そのもの、または入力の別名(ジャンクション・シンボリックリンク)になる指定は、1.2.4 と同じく計画の時点で断り、既定の出力先 `<入力フォルダ>/results` はそのまま使えます。
- MCP の診断を、長さに上限のある、表示言語に合わせた文にしました。型の不一致では直し方の候補を出し、スキーマ違反では受け取った値を添えます。
- op の検索で、sort と dim の名前の大文字・小文字を区別しなくなりました(`search_ops(in_sort="IMAGE")` が `image` と同じ結果)。知らない名前は、十分に近い候補だけを 1 度だけ表示し、近い候補が無ければ `image` などの既知の sort を案内します。
- `fullseye.op.<名前>` の op を位置引数でも呼べるようにし、`__doc__` で op の説明を読めるようにしました。`fullseye.op_find` は打ち間違いに近い名前を返します。
- `list_ops(sort=..., include_ledger=True)` が台帳の op を含めた時に TypeError で落ちる問題を直しました。台帳を含めた件数は、含めない時の件数以上になります。

### 挙動の変化(1.2.5 → 1.2.9)

- Python の `search_ops(in_sort="IMAGE")` は、1.2.5 では 0 件でした。1.2.9 では `in_sort="image"` と同じ 111 件を返します。MCP の `fullseye_find_ops` も同じで、1.2.5 は ArgError でしたが、1.2.9 は結果を返します。
- 知らない sort や dim で絞った `search_ops` は、1.2.5 と同じく 0 件の結果を返します(例外にしない)。`hint` の文は、1.2.5 の「語は当たったが絞り込みで 0 件」から、知らない名前と近い候補を示す英文に変わりました。
- `plan("image", "bogus")` は 1.2.5 と同じく `ok=False` の dict を返します。`reason` は 1.2.5 の `"no executable typed path"` から `"unknown sort"` に変わりました。MCP の `fullseye_plan` / `fullseye_describe(kind="sort")` に知らない sort を渡すと、1.2.5 と同じく `isError=true` のツール結果になり、本文は近い型を示す文に変わりました。
- Python の `describe` / `choose` の `hint` に、近い名前や使える鍵の一覧が入るようになりました(1.2.5 は空文字または `remove: foo` だけ)。`next_tool` 鍵は 1.2.5 と同じく、どの関数にも MCP の道具名で残ります。
- 知らない op を `fullseye.apply` やパイプラインに渡した時の例外は、1.2.5 の `KeyError` から、その子クラス `UnknownOperatorError` に変わりました(`except KeyError` はそのまま効きます)。`str()` は 1.2.5 の二重の引用符が付いた文から、引用符の無い文になり、パイプラインでは「stage 2 ('gausian'): …」と段の番号が付きます。
- `fullseye.op.<知らない名前>` の AttributeError の文は、1.2.5 の日本語から英語になりました。例外の型は `AttributeError` の子クラスで、`args` には描画済みの文が 1 つ入ります(元の引数の組ではありません)。台帳の op の名前を `fullseye.op.<名前>` で引くと、`fullseye.ledger.<名前>` と `fullseye.op_run(...)` を案内します。`fullseye.<知らない名前>` の文には近い名前の候補が付きます。
- `fullseye.op.gaussian(img, 0.3)` のような位置引数の呼び出しは、1.2.5 では TypeError でした。1.2.9 では受け付けます。`fullseye.op.gaussian.__doc__` は、1.2.5 の 1 行の要約から、op の説明の全文になりました。`fullseye.op_find("gausian")` は 1.2.5 の 0 件から、`cv_gaussian`・`gaussian`・`vol_gaussian` を返すようになりました。
- `list_ops(sort="mask")` は、1.2.5 では「知らない sort」の ValueError でした。1.2.9 では 134 件を返し、`include_ledger=True` を足すと 151 件です。`list_ops(sort="image", include_ledger=True)` は、1.2.5 の TypeError から 973 件を返すようになりました。CLI `fullseye ops --sort <知らない名前>` は終了コード 2 で終わります。
- MCP の型の不一致では、直し方の候補が 1.2.5 の 2 件から 3 件になりました。スキーマ違反の文は「arguments.op は必須」から「arguments.op は必須です(受け取った値: なし)」のように、受け取った値を添える形に変わりました。英語の要素数の文は「arguments.names contains 101 items; the maximum is 100 items」です。
- MCP の minimal profile の道具は 1.2.5 の 10 から 11 になりました(`fullseye_load_template` を追加、説明の合計は 1,165 tokens)。`fullseye_list_samples` は見本ごとの説明を添えます。`fullseye_suggest_pipeline` の検証で不合格の案は `isError=true` で返します。
- MCP の `fullseye_apply` で `ncc_locate` を template なしで呼ぶと、1.2.5 は定数の結果を返していました。1.2.9 は `missing_template_handle` で断り、`fullseye_load_template(path=...)` を案内します。a・b を使わない op に a・b を渡すと、注意書き(cautions)が付きます。
- パイプラインの検証の文で、段の番号は 1 から数えます。明示した入力の参照の誤り(`stage:0` など)は、1.2.5 の -32602 のプロトコルエラーから、`isError=true` のツール結果に変わりました。段の無いパイプラインはバッチで走らせられません。
- Studio でパイプラインの実行中に別の実行を始めようとした時の断りの文は、1.2.5 の「A program is running: stop it first (Ctrl+F2)」から「A pipeline run is in progress: wait for it or press Request stop」に変わりました(Python 風のプログラムが走っている時は 1.2.5 と同じ文)。断る範囲は変わりません。
- `studio_batch.list_inputs("")` の断りの文は、1.2.5 の「no files match the input patterns」から「choose an input folder first」に変わりました(空白だけの指定も同じ文)。`BatchPlan.summary()` の文は、1.2.5 の「対象 1 画像、出力先 results/、同名: 上書きしない」から「Batch: 1 image(s), output folder results/, same-name policy: do not overwrite」に変わりました。
- HDevelop の引数の誤りの文は、1.2.5 の「line 1: args must be numbers」から「line 1: argument a is not a number: 'x'」のように、どの引数が何だったかを示す形に変わりました。定数でない `if` の条件(`if foo` など)は、1.2.5 と同じくブロックを含めて実行し、Python 風への変換では `if True:` にします。

## 1.2.8 — 2026-12-07

- File-I/O validation covers PCD, NPY sidecars, and related fail-closed input paths.
- Tomography and volume edge cases, including granulometry and 18-connected Euler analysis, are covered by the release tests.
- Evolution and baseline reports keep non-finite measured scores fail-closed without writing misleading artifacts.
- SSIM, scale-invariant statistics, and DOE signal-to-noise calculations retain their documented contracts.
- Overloaded operator variants stay aligned across catalog search, help, and typed MCP selection.
- Signal/video input contracts and colour-channel handling have regression coverage.

### 挙動の変化(既定の結果が変わる所)

- 実測した `fdk_reconstruct` の不規則角度列は合計が `230.675398739` から `230.535764857` に変わり、最後の視野重みは `0.477615090799` から `0.360677322473` になった。これは明示角度の重みを角度差から計算する契約による。
- `normal_consistency` の同一法線は `0.9999999999984682` から `1.0` になった。ゼロ法線は受け入れるが、非有限法線は引き続き断る。
- `search_ops` の実測上位 3 件は、`remove noise` が `['xcv3_denoise_tvl1', 'remove_noise_region', 'sk_nlm']`、`cv2.GaussianBlur` が `['xcv3_denoise_tvl1', 'xcv2_lap_var', 'gauss_filter']`、`fft` が `['tb_cx_ifft', 'power_ln', 'spectrum']` になった。
- RAG の 40 問の typed-plan 再現率が実測 `0.8625` になったため、1 問を全外しした実測 `0.8375` でも落ちるよう overall_plan の下限を `0.776` から `0.8385` に更新した。
- `json_safety` は 2 MiB の入力上限、重複キーの拒否、NaN/Infinity の拒否を既定の fail-closed 契約として扱う。
- `sens_sobol` の実測結果に `n_boot_valid=500` が追加され、`vol_orientation_coherence` は長さ 1 の入力を受け入れる。軸の長さが 0 の空の体積は、1.2.7 まで空の配列を黙って返していたが、`ValueError` で断る。`radon_transform(..., allow_narrow_wedge=True)` は 4 視野・5 度で合計 `508.116678787` を返す。
- それ以外の不正入力は引き続き拒否する。今回の実測対象は、非有限のイベント座標/音声レート/動画フレーム/DOE 応答/法線、負または NaN の granulometry 半径、壊れた動画ファイルである。

## 1.2.7 — 2026-12-07

- 共円輪郭の統合が弧の時計回り・反時計回りと入力順に依存せず、共線統合で同距離の端点を決められた順に選ぶようにしました。`distance_lc` は `(K,N,2)` の断片をまたいで結ばず、非有限値を明示的に `NaN` として扱い、有限の退化した直線だけをエラーにします。
- color の入力軸、Wasserstein の重み、整数 byte 変換の契約を入口で検査し、既存の既定値は保ったまま不正な入力を記録・拒否するようにしました。`decomposeN` / `composeN` は 1.2.5 と同じく、入力のチャンネルの数をそのまま扱います。
- 中核フィルタ・PSF・確率分布・局所窓・Minkowski 反復の境界値を入口で検査し、負の sigma、非有限値、0 回の反復を明示的に断るようにしました。`gen_psf_motion` / `gen_psf_defocus` / `rank_image` / `edge_transition_width` / `traversability` の有限な大きさ・窓幅は 1.2.5 と同じく `int()` 変換で受け付けます。sigma=0 のデルタ核、length=0 の無ブレ PSF、空領域の補間コピーは仕様どおり受け付けます。
- TPS とアフィン点対応の退化した制御点を拒否し、負の確率、空 PSF、空間関係の負距離、0.5 回相当の輪郭/シルエット/モーション処理が黙って別の演算になる問題を修正しました。
- shape matching、並列処理、ボール検出、点群・回折・ファイバ・地形の上限値を入力時に検査し、`foothold_candidates(max_n=None)` は無制限として受け付けるようにしました。
- blob・seggraph・emproof・volops のラベル、整数、領域形状を明示的に検査し、`blob_seeds(connectivity=4)` の連結と範囲外の run・矩形・行の切り詰めを定義しました。
- 記号読み取りは候補文字列の食い違いを `conflict` として返し、POD 試行では読めなかったものに数えるようにしました。空・未知の形式指定は `ValueError` で拒否します。

### 挙動の変化(既定の結果が変わる所)

- 形状照合の `max_matches` は `int()` 変換後に 1 以上であることを検査し、正の小数は従来どおり切り捨てて受け付け、0 と負の値は拒否します。
- `ball_detect` と `points_sojka` は非負の上限を `int()` 変換で受け付け、`fiber_lp_modes` と `foothold_candidates` の上限 0 は 0 件を返します。各上限の負値は拒否します。
- `diffraction_peaks(max_peaks=None)` は受け付けず、`fiber_lp_modes` と `foothold_candidates` では `None` を無制限として扱います。
- `curvature_flow` は `t_end` で停止し、`distance_lc` は断片間を結合しません。記号読み取りの conflict と POD の no-read 件数も明示的に変わります。
- `distance_ss` と `distance_sl` は交わる線分・直線で 0 を返します(例: (0,0)-(2,2) と (0,2)-(2,0) で 1.2.5 は `distance_ss`=0.0744・`distance_sl`=1.4142、1.2.7 は両方 0)。
- `find_neighbors(max_distance=0)` は、1.2.5 では scipy の `iterations=0`(変わらなくなるまで膨張)のため離れた領域も隣と判定していました(例: 4 画素離れた 2 点で 1.2.5 は `[(0, 1)]`、1.2.7 は `[]`)。1.2.7 は「膨張なし」とし、`max_distance=-1` などの負の値は拒否します。
- `minkowski_add2(iterations=0)` は 1.2.5 では同じ理由で画像全体まで膨張していました(9×9 で 81 画素)。1.2.7 は 0 回を拒否します。
- `gen_psf_motion(0)` は 1.2.5 の空の (0,0) 配列から、ブレなしの (1,1) の核 `[[1.0]]` に変わりました。`gen_gauss_filter(sigma=0)` は 1.2.5 の `NaN` から、デルタ核 `[[1.0]]` に変わりました。
- `find_scaled_shape_models` / `find_aniso_shape_models` で何も見つからない時の `score` は 1.2.5 の `-1.0` から `0.0` に変わりました。
- `gen_rectangle1`・`gen_region_hline`・`gen_region_runs` の画像の外にはみ出す指定は、はみ出した部分を切り詰めて残りを描きます(1.2.5 は負の座標の矩形が空、負の行の hline が別の行に描かれる場合がありました)。
- `union_cocircular_contours_xld` と `union_collinear_contours_xld` 系は、入力順や弧の向きによらず同じ連結順になり、後戻りする折れ線を作りません(1.2.5 は共線 48 通りの並べ方のうち 44 通りで後戻りしていました)。
- `find_neighbors(max_distance=0)` は 1.2.7 で明示した「膨張なし」の意味を保ち、負の距離は拒否します。`vector_to_hom_mat2d` / `vector_to_aniso` は平坦なリストと `(1,N,2)` を受け付けます。region の集合演算は 3-D と numpy broadcast を受け付けます。

## 1.2.6 — 2026-12-07

- `frame_align` の 6 言語ヘルプを現在の docstring に同期し、退化した幾何入力と affine の未実装条件を明確にしました。camera・twoview・calibration の rank、skew、剛体姿勢、三角測量の fail-closed 検査もそろえました。
- `vector_field_to_hom_mat2d` は 1 行/1 列の場を `ValueError` で断り、`point_line_to_hom_mat2d` はゼロ・非有限の方向を断るようにしました。
- `find_marks_and_pose` は一直線の校正板を原因の分かる `ValueError` で断り、退化したホモグラフィの警告を呼び手へ漏らさないようにしました。
- 3-D 点群・メッシュ・MIP・ICP の退化入力を原因つきで拒否し、法線・intrinsics・volume shape の検査を共通化しました。GPU と volume の境界処理は CPU の reflect 規約に合わせ、小さい入力でも有限な結果を返します。
- 偏光 demosaic は CPU・GPU・colour の layout を厳密に検査し、小さい mosaic の反射境界を CPU 正本と一致させます。fringe の zero-modulation は位相と modulation を先にゼロにします。lens の off-axis solid angle は近距離・広口径でも flux を保ちます。
- Rust C ABI の Gaussian は巨大な sigma を abort せず、定義域外と確保失敗を ABI のエラーコードで返します。空の points/contour と空 region の結果契約、UTF-8・memory・pipeline 境界の回帰を強化しました。
- GPU の binary-entry predicate は float32 転送前に判定し、parity を測れない経路を CPU 正本へ戻します。GPU の単独 `otsu` と常駐 pipeline の扱いを分け、volume・NCC・joint bilateral の小形入力と境界規約を修正しました。
- 試験: Studio の設定(ini)をセッションで 1 つ共有していたため、前の試験が保存した未確認の Python ファイルを次の試験が復元し、選択範囲の実行の試験が並び順で落ちていた(master の定期 CI)。試験ごとに新しい ini を使うようにした。
- 書き込みの原子性: 新しいファイルの権限を決めるために umask を一瞬 0 にしていた(その間に別のスレッドが作るファイルが誰でも書ける権限になる)。書き込み中は umask を変えず、Linux は /proc から読み、他の POSIX は import 時に 1 回だけ読む。C/C++ の README の「Visual Studio 同梱の CMake でも使える」版を、CHANGELOG どおり 1.2.1 に直した(版を上げるたびに書き換わっていた)。

### 挙動の変化(既定の結果が変わる所)

- 退化した回転・剛体姿勢・法線・intrinsics・8 点法・三角測量・メッシュは、近い値へ黙って補正せず、原因を含む `ValueError` で停止します。
- 偏光の `layout` は 2x2 で 0/45/90/135 度を一度ずつ含む必要があります。GPU の小さい mosaic は CPU と同じ反射境界を使います。
- `fslib.gauss` と Rust C ABI の Gaussian は有限で巨大すぎる sigma を fail-closed に拒否します。0 以下・非有限の sigma は既存 backend の挙動を保ちます。
- 校正板の world-to-image map は x/y を正しく対応させ、lensrender の off-axis solid angle は有限開口の厳密な式に直しました。`rho=0.5,d=10,R=1` の立体角は 0.0310676867 sr（数値積分 0.0310676868 sr）です。
- `stereo` は正の整数 block（4 と 8 を含む）を受け付け、画像より大きい block だけを拒否します。`fslib.FImage.absolute` と `threshold`、Rust C ABI の相対値も有限なら [0,1] の外を受け付けます。
- Rust C ABI の `fs_image_create` は stride 0・実データ幅未満の stride・非有限の範囲/画素・不正なアラインメントを `FS_E_INVALID_ARG` で返します。実測した小さい数値の変更は、skew 付きの極小 segment が `1.4177446878757824e-7` から `1e-8`、`distort_points` が `[[400.32, 300.24]]` から `[[400.3188, 300.2391]]`、`surface_match(refine=False)` の最近傍 RMSE が `0.0` です。
- singleton 軸の `scene_flow_lk`・`refine_translation_lk`・`refine_peak_newton` と、4 桁保存の回転を 1.2.5 と同じく処理します。`pose_invert` は非剛体 4x4 に一般逆行列のフォールバックを使います。

## 1.2.5 — 2026-12-07

- MCP score_pipeline now rolls back scoring-only handles and deferred files on every result path, preserving caller handles and store state.
- MCP operation fallback warnings are redacted on both success and exception paths without rewriting non-fallback warning categories.

- MCP のローダーと隔離 worker の例外詳細を、絶対パス・相対名・repr 形を含めて共通の fail-closed 処理に通すよう修正。
- MCP の primitive inspect は、変換できない値や循環を本文の表示で raise せず、JSON-RPC の dispatch と stdio 書き込みまで成功させるよう修正。
- MCP の例外詳細は既知の root/home の raw・slash・repr 形を伏せ、隔離 worker の型名を message に二重付与せず、URL・相対名の理由を残すよう修正。プロセス内 pipeline の op 例外も同じ fail-closed 処理に通す。
- MCP の例外詳細は `fullseye_apply` を含むプロセス内の op 失敗でも絶対パスを伏せ、worker・pipeline の詳細上限を回帰試験で確認するよう修正。
- MCP の例外詳細は http(s) URL のホストだけを検出から外し、URL のパス・クエリや `file:`・`smb:`・`sftp:`・`git+*:`・`jar:`・`//` に埋まった絶対パスを fail-closed で伏せるよう修正。`allow_degraded=true` の backend 診断も同じ処理に通す。
- MCP load failures now redact host paths from decoder details, and primitive inspect values are strict-JSON safe without creating extra handles.
- MCP response serialization now drops unencodable structured content fail-closed instead of terminating the stdio loop.
- MCP の JSON 事前判定を符号化ごとの下限(region/mask は走りの数、base64 は正確な長さ、readable の list は最小の要素幅)に改め、JSON が応答上限に収まる値を事前に拒否しないようにしました。
- MCP pipeline は canonical sort alias を実行と出力参照まで運び、監査カウンタを読めない場合は task quota を巻き戻すようにしました。
- MCP の例外詳細は未知の POSIX 絶対パスを fail-closed で伏せ、`./` で始まる相対名とパス付き http(s) URL の理由を残すようにしました。プロセス内 op の degraded 警告も同じ伏せ字を通します。
- MCP diagnostics now fail safely on empty previews and all-nonfinite arrays; score audit preflight preserves existing handles and pipeline summaries avoid stale quota-evicted field handles.
- MCP の handle と viewer の保存を、書き込み成功前に既存資産を追い出さないトランザクション処理に修正。
- helpstore の書庫展開が失敗したとき、一時フォルダを必ず削除してから例外を返すようにしました。
- MCP の sort 別名検索と英語問い合わせの `die` 言語判定を修正し、配布用の op 索引・検索データの型名も同じ別名表で正規化しました。
- MCP の実行可能 op 限定検索で候補が空になったとき、成功や計画への遷移を返さないようにしました。
- RAG の直接 CLI は編集済み skill を skills 外へ退避し、install は link を辿らず部分導入を残しません。既存 skill の更新に失敗したときは退避先と再実行方法を示します。
- 報告を原子的に保存し、golden の非有限 knob、XLSX の NumPy 数と scalar/feature の NaN・inf、監査ログの行境界を fail-closed に扱います。`required_inputs` の整数検査、動画 fps の非有限値検査、`accel_bridge` の NumPy 整数 genome 対応も含みます。
- GPU・volume・match の batch 回帰試験に、出力件数の照合と空振り回帰を追加しました。
- acceleration batch API の件数と要素形状を table-driven に検査し、片側だけを空にする陰性対照を追加しました。
- TW5 で追加された accel 外の非空 guard を撤回し、空振り表明の台帳をプローブの実測値に合わせました。
- TW7 で facade 欠落時の空 registry 検査と medial の非空・閾値回帰を強化しました。

### 挙動の変化(既定の結果が変わる所)

- 検索の言語判定: 英語と共通の語(`filter`・`was`・`will`・`die` など)だけではドイツ語と判定しません。`what filter will remove noise` は英語の要約を返します。
- 進化の読み解き: 任意の依存(cv2 など)が無い環境では、使えない op を候補から外します。そのため cv2 の無い `pip install fullseye` では、同じ genome が 1.2.4 と違うパイプラインに読み解かれることがあります。全部入りの環境では変わりません。
- `baseline`・`evolve`・`accuracy_bench` の held-out の採点は、依存が欠けた時に `-inf` を出す代わりに例外で知らせます。
- `imgevolve` の describe は、誤りのあるパイプラインで 0 以外の終了コードを返します。`fullseye-rag search -k` は範囲外の値を断り、`setup --dry-run` は探針のキャッシュを書きません。examples は `python -m examples.<名前>` でも動きます。

## 1.2.4 — 2026-12-06

Studio の不具合の直しの版です。

### 実行と終了
- Run・F5・Apply・Program・バッチ・検証の入口を 1 つの実行の門に通し、実行中の重複した操作を理由つきで断ります。バッチの実行と、raw と表示画像の両方の保存も同じ門で直列にしました。
- F5 は worker で実行し、終わった後に結果の判定を表示します。Python モードでは、段が無くても F5 でプログラムを実行できます。
- Apply が始めた実行には「止めて」を出さず、必要な入口は完了を待ってから続けます。
- 最新の実行が失敗・停止しても、画面に残る前の世代の結果を「設定が変わった」と正しく表示し、「その結果を見る」の導線を失わないようにしました。
- 実行のスナップショットは有効なキャッシュの末尾だけを持ち、終わった実行の大きな配列を溜めないようにしました。終了処理中の段の失敗は状態に記録し、モーダル窓で終了を妨げません。
- 終了時に Python Editor・2-D/3-D Examples の子プロセスを止め、実行済みのスクラッチと終了時の偽の例外を残さないようにしました。
- Graphics 窓を通常の閉じる操作で解放します。Find panel の閉じた窓を開き直しのたびに破棄し、隠れた窓が溜まらないようにしました。
- 言語を切り替えても、プロジェクトツリーの選択・検索中の op・パネルの選択を名前で保ちます。

### Program 欄と補完の安全
- `run_program` / `run_file` の HDevelop 経路が、段の境目で `stop_event` と `time_limit_s` を守ります。API から走らせる HDevelop にも既定の 30 秒が効きます。
- 補完・ホバー・変数の一覧・値ツリーは利用者のコードを呼びません。書き換えられたライブラリのモジュールの `__dir__`・`__doc__`・関数の `__signature__` も実行しません。
- NumPy の ufunc や dispatcher の説明を静的に取り出し、ホバーとシグネチャのヘルプが空にならないようにしました。一般の値には型の docstring を出さず、書き換えられた関数の情報からモジュールを辿りません。
- 未完の f-string の置換フィールドの中でも、Python の名前と op の補完を出します。危険なパッケージのパスは反復しません。
- Watch の再評価を重ねず、Python → HDevelop の変換は重複したつまみを断ります。Python の書き出しは、実行時に確実に誤りになる op の引数だけを断ります。
- Program の中で、利用者のコードが直接 `sys.modules` から読み込み済みの Qt 部品を取り出す経路を断ります。ただし、新しい dict を渡した `exec` の中や `os.sys` を通る経路は対象外です。また、Program が変えた任意の `sys` の属性は、実行後もプロセスに残ります(実行後に戻すのは `sys.path`・環境変数・作業フォルダ・標準の入出力とフックなど、決まった物だけです)。
- Program の残ったスレッドは、名前ではなく内部のスレッドの実体で判定します。

### ファイル
- 大きさと更新時刻を戻した外部の書き換えも検出し、普通の保存で黙って上書きしません。
- JSON の保存は単独のサロゲートを逃がし、XML は理由つきで失敗を返します(`parambundle.save_params` と `defs_io.write_json_atomic` も同じ)。読み戻しで値が変わるサロゲートの対は断ります。パラメータのファイルは、ハッシュを取る前に大きさの上限を確かめます。
- 深い JSON・大きな JSON を安全に扱い、同じ実体のパラメータの別名を二重に登録しません。
- バッチの出力先は、リンク・junction・8.3 の短縮名を通っても実体で調べ、入力を上書きしません。新しいパイプラインは、hard link の使えない FAT・exFAT でも既存のファイルを上書きせずに作ります。失敗した途中の作成も安全に扱います。
- パイプラインの往復は、情報を失う・重複する段のキーと、有限でない許容誤差を断ります。ファイルの一覧は、大文字と小文字をそろえた後も順序が決まるように並べます。

## 1.2.3 — 2026-12-05

- torch 未導入環境で SHOT / Spin Image の入力検査が optional backend の読み込みより先に動くよう修正した。

- `blob_region` の 0 や範囲外の番号のエラーに `1-origin` を明記しました。

- 1.2.2 は公開していません。master の CI が torch の無い Python 3.12/3.14 の行列で赤になった(試験が optional backend の不在を想定していなかった)ため、その中身はこの版にまとめて含めました。
- 小数を渡すと黙って切り捨てていた整数引数と、NaN/Inf の物理量を、258 op で明確な入力エラーにしました。
- 主な対象は `film_color`・`blob_select_largest`・`world_blobs_touching`・`apex_sequence`・`gray_histo`・`lidar_spec` などです。
- 仕様どおりの連続量・座標と、整数値を表す浮動小数点入力は従来どおり受け付けます。
- 格子干渉計 `grating_three_image_retrieve` の `steps_per_period_sample` / `steps_per_period_reference`(1 周期のステップ数)は実数のまま受け付けます(推定した 22.3 などを渡す使い方。一掃の途中で誤って整数に限っていたのを戻しました)。
- `class_2dim_unsup` の `n_clusters=1`(全画素を 1 つの組にする、ラベルは全部 0)を再び受け付けます。一掃の途中で誤って 2 以上に限っていました。画素数より多い `n_clusters` は理由つきの `ValueError` です。
- ViEW2026 の発表ページを、会期の後は今の Fullseye の内容に追従させるようにしました(会期中の固定を解除し、ページに「内容は現在のもの」と明記)。

## 1.2.2 — 2026-12-05

1.2.2 は、2 回目の不具合探しで見つかった M1・M2・X9 の不具合を直し、ViEW2026 の台帳を CL1〜CL3 として凍結した。汎用アルゴリズムの同名 op を改名し、手元だけの PoC 2 本と点群 op の説明・訳を整え、MCP・C API・Studio・入出力の fail-closed の回帰を追加した。

- 汎用アルゴリズムの `graph_components` は `graph_component_count`、`convex_hull` は `convex_hull_2d` に改名しました。公開カタログ・検索・MCPでは旧名はそれぞれ台帳の op だけを指し、`algo` を直接呼ぶ旧名は新名へ委譲して `DeprecationWarning` を出します。旧名は 1.4.0 で削除予定です。
- トップページから PoC の事例を見られるようにしました。ViEW2026 のページは発表の時点で凍結し、その後の事例は別の一覧に載せます。
- MCP pipeline の resource-limit 失敗時に、中間ハンドルを残したり既存の live handle を追い出したりしないようにしました。
- MCP task 作成で入力ハンドルの保存に失敗した場合、TaskStore に未公開の task や試行状態を残さないようにしました。
- MCP score の type-gate 拒否では、採点前に task 入力を再保存して別の live handle を追い出さないようにしました。
- Rust C ABI の画像生成で、1 行の実データ幅より短い正の row stride を形状エラーとして拒否するようにしました。
- C API の明示長テキスト入力で、不正な UTF-8 の operator ID を Python 例外ではなく `FS_E_INVALID_ARG` として拒否するようにしました。
- 2-D channel-axis 回帰テストで、各対象 op の戻り値と shape を実際に検証するようにしました。
- dict sort の回帰テストで、producer と consumer の contour 構造を skip せず検証するようにしました。
- TCSPC の photon budget 回帰テストで、総和だけでなく物理的な pulse bin も検証するようにしました。
- non-finite ledger 回帰テストで、依存関係や import の例外を広い skip で隠さないようにしました。
- PyPI wheel の `fullseye index` が checkout の tools に依存せず GPU tier 台帳を読めるようにしました。
- PyPI wheel の `fullseye parity` が site-packages 配下ではなく、指定先または current directory に結果を atomic に出力するようにしました。

- MCP の `import_json` は、埋め込み JSON の重複キーを曖昧に解釈せず入力エラーとして断る。
- MCP の `import_json` は、contour の入れ子配列を含む復号後の非有限値を取り込まない。
- MCP の stack/template 読み込みは、後続の検査に失敗したファイルをハンドルとして残さない。
- MCP の採点は、監査記録を書けないとき claim 前に停止し、内部エラーで監査先のパスを返さない。
- Studio の遅延 EditOps 復元は、同じエディタに新しい制御役が付いた後の選択を上書きしない。
- Studio の Ask は、文脈の読み込み失敗を「説明なし」と混同せず、下見を失敗理由にして Copy/Open を止める。
- Studio の Export で Save .py に失敗しても、既存の Python ファイルを壊さなくなりました。
- Studio のバッチ画像を上書き保存するとき、保存途中の失敗から既存画像を保護します。
- バッチの出力欄に既存ファイルを指定した場合、開始前にフォルダではないことを案内します。
- バッチが成功・失敗・中断した後も、同じダイアログから再実行できます。
- バッチの summary.csv を安全に置き換え、書き込み失敗時は前の要約を残します。
- シンボリックリンク経由でパラメータを保存しても、リンクを残したまま実体を更新します。
- XML パラメータの要素間にある予期しない文字列を、読み込み時にエラーとして知らせます。
- uint8 の Export 比較で、桁あふれしない正しい最大差分を表示します。
- 壊れた work-mode layout は既定の配置へ戻し、起動を止めずに警告を記録します。
- 壊れた CSV 列対応の保存値を無視し、台帳 op の読み込みを続けます。
- Watch のタイムアウトや停止不能時も、式が変更した環境変数と作業フォルダを復元します。
- Program の先頭空行を含む選択実行で、エラー行をエディタの行番号どおりに表示します。
- 数値境界値: `radial_periodogram`・点群フィルタ・セグメンテーション分類は NaN/±inf を明確なエラーで拒否し、`learn_ndim_norm` は1サンプルの共分散も拒否するようにした。
- Studio のバッチ上書きは、出力先の symlink / Windows reparse point を辿らず、外部ファイルを変更しないようにした。
- Studio の大きな JSON は、入れ子の `fullseye_kind` をトップレベルのパイプライン印と誤認しないようにした。
- Studio の Run all / Run current は、実行中に同じパイプラインを二重起動せず、停止または完了を待つようにした。
- 開いたままの Studio の Find panel も、言語を切り替えると題・入力欄・一覧を更新するようにした。
- 開いたままの Studio の Operator Help も、言語切替時に題・固定部品・現在の本文を更新するようにした。
- Studio の Python ファイルを一度確認した後に編集した場合、編集後の文面も再確認するようにした。
- Studio の自動判定は、`print("hello")` や未知の helper 呼出しを HDevelop の op と誤認しないようにした。
- FScript の `trace` は、ループ本体ではなく完了したトップレベル文を一度ずつ通知するようにした。
- glTF の面 index に浮動小数 accessor を渡したとき、整数へ切り捨てず入力エラーとして知らせるようにした。
- glTF の node transform に NaN/Inf が含まれる scene を、非有限行列のまま返さず入力エラーにするようにした。
- LAS の GPS time と RGB 属性に NaN/Inf が含まれる場合、属性をそのまま返さず入力エラーにするようにした。
- headerless raw volume の shape に小数を指定したとき、切り捨てず明確な入力エラーにするようにした。
- レンズ処方の SURF 番号など整数欄に小数を指定したとき、切り捨てず入力エラーとして知らせるようにした。
- NIfTI-1 の float32 header に表現できない affine 値を渡したとき、OverflowError ではなく要素を示す入力エラーにするようにした。
- mesh の面 index に小数・NaN・Inf を渡したとき、int64 へ黙って変換せず入力エラーにするようにした。
- 点群の外れ値除去が NaN の閾値や少数点の NaN 座標を空結果・そのままの結果として返さず、入力エラーにするようにした。
- 2D ホモグラフィ推定が対応点不足・共線対応から有限だが誤った行列を返さず、退化入力を明確に拒否するようにした。
- 射影変換が同次分母 0 の無限遠点を入力値へ置き換えず、投影不能な点を明確に拒否するようにした。
- カメラ投影が深度 0・非有限の点を極小深度へ置き換えず、無限遠の投影として明確に拒否するようにした。
- GPU NCC が偶数サイズのテンプレートでも入力画像・ボリュームと同じ形状の相関マップを返すようにした。
- `vol_local_std` は NaN/Inf voxel を計算前に拒否し、局所標準偏差全体を NaN に汚染しないようにした。
- `vol_region_props` は小数・NaN・Inf のラベルを整数へ丸めず、入力エラーとして知らせるようにした。
- `vol_watershed` は小数・NaN・負値の marker を int32 へ変換せず、無効なラベルを返さないようにした。
- CT の多項式ビームハードニング補正も、負の線積分をモデル経路と同じく拒否するようにした。
- `vol_local_maxima` は小数の `min_distance` を切り捨てず、正の整数だけを受け付けるようにした。
- `vol_equalize` は小数の `nbins` を切り捨てず、2 以上の整数だけを受け付けるようにした。
- 多経路光の合成振幅が浮動小数点の丸め床しかないとき、位相・深度を返さず入力エラーにするようにした。
- フォトメトリックステレオは、独立な3方向を張れない退化光源配置から擬似的な法線を返さないようにした。
- フォトメトリックステレオは、NaN/Inf や complex の観測画像を計算前に拒否するようにした。
- Jeffreys 二項比率区間は、成功数0/全成功数でも Beta 事後分布の有限な端点を返すようにした。
- `anomaly_region_overlap` は良品画素がないとき、未定義の FPR を 0.0 として返さず入力エラーにするようにした。
- GUM の拡張区間は NaN/Inf の推定値や不正な境界を有効な区間として返さないようにした。
- GUM の optional 列は不確かさ成分と同じ行数を要求し、dof・分布・値・べきの暗黙 broadcast を拒否するようにした。
- スペクトル・特徴量・リサンプリング・FFT のサンプリング率/間隔は、負値・0・非有限値を計算前に拒否するようにした。
- `videops` は uint8 などの整数動画を未スケールで処理せず、complex の虚部も暗黙に捨てないようにした。
- `measuring1d` は complex 画像を実数化して虚部を失わせず、プロファイル計算前に拒否するようにした。
- イベントのスタック入力は uint8 を未スケールで clip せず、float の単位契約外の dtype を拒否するようにした。
### 導入・CLI・Studio の案内

- PyPI wheel の `fullseye coverage` は checkout 専用の HALCON 詳細表が無くても exit 0 で、できないことと `fullseye ops` / `fullseye has` / `fullseye doctor` を案内するようにした。
- `examples/quickstart.py` は `__file__` から checkout 専用スクリプトを探し、wheel ではその段を理由つきでスキップして API 部分を成功終了する。CLI/API の `cannot read` も、存在しないパス・権限・形式不正を分けて次の手を示す。
- Studio は Qt のフォントディレクトリ警告を「システムフォントで続行」と一行にまとめ、`uint8` の自動変換警告には `on_error='raise'` の完全な呼び出し例を含める。README / INSTALL / 入門 / Studio ガイドに 1.2.1 wheel と依存・`all-cpu` / `all` の実測容量、PowerShell の確実な実行方法を追記した。
- Studio、レンズ処方、ボリュームの単一ファイル形式は `defs_io.atomic_write` を使い、ボリュームの二ファイル形式はペア用の退避・ロールバック、CLI は同じフォルダの一時ファイルからの置換を使う。書き込み途中の失敗では既存ファイル（ペア形式では既存の組）を残すようにした。
- CT の明示角度列で終端 360° を始端と重複視野として受け入れ、再構成密度を二重に積分する問題を、360°を超える列の明示的なエラーに修正しました。
- helical CT が明示角度を無視して `n_views` から別の角度・テーブル位置を生成する問題を修正しました。`turns` との併用は明示的に拒否します。
- `volume_downsample` が小数の factor を整数へ切り捨てて元の volume を返す問題を修正し、整数値でない factor を明示的に拒否します。
- `volume_downsample(mode="stride")` でも端の部分ブロックを捨て、mean/max と同じ `(D//fz, H//fy, W//fx)` shape 契約を守るようにしました。
- RLE decoder の重複 run カウンタを int8 から int64 に変更し、128 本以上の重複 run でも有効 voxel が消えないようにしました。
- ToF 輸送で直接光がない patch を位相 0・深度 0 として返さず、全 patch が無信号ならエラー、一部なら深度・bias・ratio を NaN として返すようにしました。
- camera/stereo calibration が自由度不足や退化 Jacobian から NaN/Inf の共分散を成功値として返さないよう、LM 前後の検査を fail-closed にしました。
- stereo の map/subpixel/census matcher と confidence でも、入力の NaN/Inf を高信頼 disparity 0 として返さず、欠測を NaN/0 の invalid 値として保持するようにしました。
- `vector_to_hom_mat3d` が一直線の点群に任意の回転を返さないよう、有限な非共線対応点と rank を検証して退化入力を拒否します。
- イベント画像 API が空のフレームを明示的に拒否し、`event_rate` の NaN と `event_image` の reduction 例外を防ぐようにしました。
- 動画書き出しが NaN/Inf の画素をエンコード前に拒否し、黒画素や最大値への黙った変換を防ぐようにしました。
- ストリーム動画 API が契約外の符号付き整数フレームを拒否し、`int8` の符号差分を誤った強度として返さないようにしました。
- `dsp` と `signal1d` が complex 信号の虚部を捨てず、実数信号の契約違反として明示的に拒否するようにしました。
- `dsp.rms` と `dsp.spectrogram` が窓長 1 でも既定 hop=1 で動作し、0 以下の窓長・hop は明示的に拒否するようにしました。
- レンズ処方の保存を一時ファイルから原子的に置き換える方式にし、書き込み失敗時も既存の `.zmx` を保持するようにしました。
- ボリュームの NIfTI/NRRD/TIFF/NumPy 書き出しも一時ファイルから原子的に置き換え、保存途中の失敗で既存ファイルを壊さないようにしました。
- PLY の色配列を点数・有限性・`[0,1]` 範囲まで検証し、NaN 色や長さ不一致を `ValueError` として知らせるようにしました。
- 名前付きイベント入力の x/y 座標を int64 化する前に有限な整数値として検証し、小数画素を別の画素へ黙って移さないようにしました。
- イベント時刻を読み込み時とフレーム化時に有限値として検証し、NaN/Inf が負の配列添字へ変わる経路を閉じました。
- BVH の frame time・offset・motion 値を有限値として検証し、非有限の姿勢を返さないようにしました。
- NIfTI-1 書き出しで各次元の signed 16-bit 上限を事前検証し、超過時に低レベルの `struct.error` ではなく入力エラーを返すようにしました。
- 登録で空の点群を渡したとき、NaN の姿勢や RMSE を返さず、入力が空だと分かる `ValueError` を返すようにした。
- 点群 augmentation の `jitter` と `elastic_deform` が、NaN/無限大のパラメータから非有限な点を作らないよう入力を拒否するようにした。
- TSDF 融合が無限大の bounds やカメラ行列・姿勢の非有限値を受け付けず、未更新の volume を有効な結果として返さないようにした。
- 3-D 幾何・曲面フィットが NaN/無限大の座標から NaN の線や距離、係数を返さず、入力を明確に拒否するようにした。
- PPF モデルを作るとき、非有限な点・法線や不正な量子化パラメータを descriptor に混ぜず、`ValueError` で知らせるようにした。
- 3-D 評価指標が NaN/無限大の点群・法線・姿勢から NaN の RMSE、法線一致度、並進誤差を返さず、入力を拒否するようにした。
- 応答曲面が一定応答を分析するとき、ゼロ係数を有意と誤判定せず、係数検定を `t=0, p=1`、モデル検定を `F=0, p=1` と明示するようにした。
- XYZ→Lab 変換が NaN/無限大の XYZ や白色点から NaN を返さず、色変換の契約エラーとして拒否するようにした。
- FScript の registry 経路が画像を暗黙に領域へ二値化せず、入力 sort が合わない op を明示的なエラーにするようにした。
- FScript の画像入口が複素数の虚部を捨てたり NaN を演算へ流したりせず、実数・有限の raw image だけを受け付けるようにした。
- 同時に別の課題を作る MCP 呼び出しでも、真値の上限を超えず、空き枠が無ければ明示的に断るようにした。
- C API の Runtime に文字列で期限を渡しても、検証した数値を保存して通常の判定を返すようにした。
- 一様フレームの回帰試験が、演算実装の任意の例外を optional 依存欠如として見逃さないようにした。
- 決定性試験に固定された正解を併記し、同じ入力を二度呼ぶだけの偽実装でも通る穴を塞いだ。
- GPU の float32 転送でしきい値の直上の値が CPU と反転しないよう、境界判定は CPU の正本と同じ結果を返すようにした。
- `xkor_clahe` が小さい画像でも、入力を黙って fallback にせず CLAHE の結果を返すようにした。
- CLI の `apply` / `pipeline` は、画像を書けなかったとき成功終了せず、同じフォルダの一時ファイルから原子的に出力を置き換えるようにした。

## 1.2.1 — 2026-12-02

1.2.1 は、Studio の Program 欄でエラーの文をその行の右側に出し、「?」(AI に聞く)を足した。C/C++ SDK は、
Windows の MSVC と MinGW-w64 gcc で実測して見つかった 2 つの不具合(4.0 より前の CMake で configure が止まる・
venv に入れた Fullseye を C から動かすと venv の site-packages を読まない)を直し、Windows の CI で MSVC と
MinGW-w64 gcc を push と PR のたびに確かめるようにした。Studio がまれに落ちる不具合も直した。

### Studio: Program 欄で、エラーの文をその行の右側に出す(2026-11-30)

- Program 欄のエラーの行は、波線・行番号の帯の赤い印・マウスを載せたときの文に加えて、行末の少し右に
  「✕ 文」を 1 行で出す(パイプラインのモードと Python のモードの両方)。文書には入らない(行の高さ・
  折り返し・コピーは変わらない)。右端を超える分は「…」で切り、右の余りが 8 文字ぶん未満なら出さない。
  パイプラインのモードで Program の Run / Step / Continue が段の例外で止まったときも、その段の行に出る
  (Program の次の Run / Step / Continue・選んだ行の実行・適用、全体の実行(F5・Run all)、入力の画像の差し替え、
  文面の編集、モードの切り替えで消える。Python のモードの間は、パイプラインの段の失敗を Python の文書の行には出さない)。
  門: `tests/test_studio_inline_errors_2026_11_30.py`。
- 行を足す・消すと、エラーは行に付いて動く(文・波線・行番号の帯の赤い印・マウスを載せたときの文)。検査は打鍵が
  250 ms 止まるまで走らないので、ずらさないと、エラーの行より上で Enter を押して打ち続ける間、文が別の(正しい)
  行に付いていた。消えた行に在ったエラーは落とす。
- 右から左の文字で終わる行・IME の未確定の文字でも、文は本文に重ならない(描かれた本文の右端から測る)。
  その行自身を指す前置きは、`line N: ` に加えて UI の他の言語の言い方(`N 行目: ` など)も落とす。制御文字(ESC・NUL など)は
  描かない。描くたびに全エラーを整形しない(見えている行だけを引く)。

### Studio: 「?」(AI に聞く)(2026-11-30)

- Help ▸ AI に聞く… と、上の帯の「?」のボタンから、本体を止めない窓が開く(既定のキーは無い。キーの設定で
  割り当てられる)。何について聞くか(課題から / 選んでいる op / いまのエラー / Program 欄の文面)を選んで質問を
  書くと、お使いの AI(Perplexity / ChatGPT / Claude)に渡す相談文の全文が下見に出る。相談文には、Studio が手元に
  持つ確かな文(op の説明・出たエラーの文・Program 欄の文面)を貼り、「貼った文だけを根拠に。書いていないことは、
  書いていないと答える。数字や op の名前を作らない」と頼む(公開サイト https://furuse.work/ の「?」と同じ考え方)。
  op の一覧の右クリック「この op を AI に聞く…」、Problems 欄の右クリック「このエラーを AI に聞く…」、コマンド
  パレットからも開く。UI の 7 言語。門: `tests/test_studio_ask_2026_11_30.py`。
- **Studio 自身は何も送らない**: 「相談文をコピー」はクリップボードへ写すだけで、「<AI> で開く」を押したときに
  初めて、利用者のブラウザが開く。**下見に出ている文と、コピー・「開く」で渡る文は、常に同じ**: 文脈の中身(op・
  エラー・文面)を Studio から読むのは、窓を開いた時・文脈を選び直した時・「読み直す」を押した時・UI の言語を
  切り替えた時だけで、窓が前に来ただけでは入れ替えない(本体の側が変わっていれば、その事を 1 行で知らせる)。
  右クリックで指した op・エラーは、その対象のまま(窓に名前を出す)。Program 欄の文面は、その文脈を選んだときに
  だけ相談文に入る。
- **手元のパスは相談文に入れない**: エラーの文には、開こうとしたファイルのフルパス(利用者名・フォルダ名)が入る。
  相談文に入る文(質問・op の説明・エラーの文・Program 欄の文面)は全部、パスをファイル名だけにしてから入れる
  (`C:\…\x.png`・`\\server\share\…`・`file:///…`・`/home/…`・`~/…` → `<…>/x.png`。Web の URL は
  そのまま)。置き換えた事は、相談文と窓の注記に出る。
- **リンクに入り切らない文は、切らずに、貼ってもらう**: 質問つきの URL の長さの上限は、Windows は 2,000 字未満
  (既定のブラウザへ URL を渡す口が、およそ 2,083 字までしか扱えない)、ほかは 6,000 字未満。相談文の全文が
  収まらないとき、ボタンは「コピーして <AI> を開く」になり、相談文の全文をクリップボードへ写して、サービスの入口
  (質問なし)だけを開く。どちらになるかは、押す前に注記とボタンの名前で分かる(日本語の相談文は、Windows では
  ほぼ全部がこの流れ)。切った相談文を URL に載せる事はしない。貼る文そのものの上限(op 8,000 字・エラー 4,000 字・
  Program 16,000 字)を超えた分は切り、切った事と字数を相談文と窓の注記の両方に出す。
- 「いまのエラー」は、いちばん新しい失敗。新しい実行を始めた・ファイルを開けた / 保存できた・入力を差し替えた、の
  後は、前の失敗を数えない。ファイルを開けなかった失敗の題は、何をしようとして失敗したか。

### 直し — C/C++ SDK: Windows の MSVC と MinGW-w64 gcc での実測と、そこで見つかった不具合(2026-11-30)

作者の言葉:「msvcとgccの両方から呼べるはずだよね」「C/C++関連の説明がちょっと少ないな」。Windows 11 x64 の 1 台で、MSVC 19.38 / 19.44 と
MinGW-w64 gcc 16.1.0 から利用例をビルド・実行して Python と照合し(CPython 3.11.9・pybind11 2.13.6・CMake 4.4.1 では、ソースの修正なしで
一致)、その途中で見つかった不具合を直した。

- **直し — Visual Studio 同梱の CMake で configure が止まる**: 1.2.0 は、Windows で 4.0 より前の CMake(Visual Studio 2022 に同梱の
  3.31.6)を使うと、どのコンパイラでも `add_library()` が `Invalid character escape` で止まった。Config
  (`fullseye/sdk/cmake/fullseyeConfig.cmake`)が、shim の `\` 区切りのパスをそのままソースとして渡していたため(Linux のパスには `\` が
  無いので CI では出なかった)。ビルドの入力 2 つの `\` を、Windows のホストでだけ `/` に置き換えてから使う(`if(CMAKE_HOST_WIN32)` の中の
  `string(REPLACE)`。`file(TO_CMAKE_PATH)` は入力を探索パスとして読み、Windows 以外では導入先の `:` で割るので使わない —— 公開前の
  独立レビューの指摘)。直した後、3.31.6 + MSVC 19.38(Visual Studio のジェネレータ、Debug と Release)、3.31.6 + gcc 16.1.0
  (MinGW Makefiles)、4.4.1 + MSVC / gcc で `hello_c`・`hello_cpp` がビルド・実行でき、Python と一致した。**1.2.0 のままの回避**は `docs/C_API.md` の「うまく動かないとき」(CMake 4 系を使う、または shim を
  写して 2 行を直す。後者は wheel 1.2.0 と CMake 3.31.6 で確かめた)。
- **直し — 診断が Visual Studio を見つけない**: `python -m fullseye.sdk --doctor` は PATH の `cl`・`g++`・`clang++` だけを見ていて、
  Visual Studio だけを入れた PC の素の PowerShell で「MISSING: a C++ compiler」と言った(ビルドは Visual Studio のジェネレータで通る)。
  PATH に無ければ vswhere で C++ の toolset を持つ導入を探し、見つけた物を `C++ compiler:` の行に出す。`--doctor --json` には
  `compiler` の欄が増えた(ほかの欄と `schema` は同じ)。vswhere は、Visual Studio Installer が置く決まった場所
  (`%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe`)の物だけを、絶対パスで・shell を通さず・15 秒の上限つきで
  起動する。名前では探さない: Windows の名前の探索はカレントディレクトリを PATH より先に見るので、作業フォルダに置かれた
  `vswhere.bat` が実行されてしまう(公開前の独立レビューで実演された。公開した版には入っていない)。足りない物の札の
  「CMake 3.21 or newer」は「CMake (the cmake command on PATH)」にした(確かめた版は 3.31.6 と 4.4.1 だけ)。
- **試験**: 利用側の試験が `build/app.exe` を決め打ちしていて、Visual Studio(複数構成)のジェネレータでは通ったビルドを失敗にしていた。
  `build/<構成>/` も探す。C で得た全値が Python と一致することを見る試験を足した(それまでの期待値 `output_sum == 1.8` は入力の総和と
  同じ値で、入力をそのまま返す橋でも通った)。Config の直しの門は 3 つ: 文面を見る門(どの OS でも走る。直しを実行されない所へ
  入れた写し・直後に戻した写しなど 19 通りを断ることも確かめる)、変換の命令だけを CMake の script mode で実行する門(どの OS でも
  走る。Windows でないホストでは `:` も `\` もそのまま、Windows のホストでは `\` だけが `/` になる)、`\` 区切りの shim から実際に
  configure する門(Windows。PATH 上の CMake と、Visual Studio に同梱の CMake。CI では 4.0 より前の CMake で回っていなければ失敗)。
  複数構成の配置の探し方は偽のビルドの配置でも確かめ、全値の試験が見る op 4 つは試験の表とも C の側とも別に固定した。
- **CI**: `c-api-natural.yml` に windows-2022 の job を足した(MSVC = `Visual Studio 17 2022` のジェネレータ、ランナーの MinGW-w64 gcc =
  MinGW Makefiles)。ランナーを windows-2022 に固定するのは、このジェネレータに Visual Studio 2022 が要ることと、直した不具合が
  4.0 より前の CMake でだけ出ること(4 系だけのランナーでは、直しを消しても緑になる)のため。job は PATH の CMake が 4.0 より前で
  あることを確かめ(4 系に上がると落ちる)、どのコンパイラで組んだかを CMake の記録と照合し、skip を失敗にする。診断の試験
  (本物の vswhere への問い合わせ、作業フォルダに置いた `vswhere.bat` を実行しないこと)もこの job が回す。workflow の形は
  `tests/test_c_api_ci_workflow_2026_11_30.py` が YAML として読んで確かめる(`if:`・`continue-on-error:` が無い、skip の後は
  失敗で終わる、Linux の job が試験を実際に回す、など)。
- **文書**: `docs/C_API.md` に「対応コンパイラと確認の状況」(確かめ方つきの表・確かめていない物の一覧・既知の制約・Windows の最短の
  手順・CMake の版・実行にも Python が要ること・Debug の成果物の注意)。トップページ(6 言語)に「C / C++ から使う」の節: 最初の文で
  「開発用のプレビュー SDK」と位置づけ、見えている所は説明 3 文・ビルドの 3 行・確認済みのコンパイラの表と条件・リンクに抑え、
  最小の C の例(`examples/c_api/hello_c/hello.c` の実物)は折り畳みに入れた。C から呼べる op の数は C SDK の台帳から。README と
  「はじめかた」(7 言語)にも入口。「うまく動かないとき」の、診断を勧める文には 1.2.0 の条件を書いた(PATH にコンパイラが無いと、
  Visual Studio が在っても「無い」と言う)。
- **既知の制約**: SDK のソースの置き場(Fullseye を入れた Python 環境の中)のパスに ASCII 以外の文字が在ると、`MinGW Makefiles` は
  ビルドで止まる(`Illegal byte sequence`。gcc 16.1.0・コードページ 932。Config の直しの前から同じ)。同じ置き場で Visual Studio の
  ジェネレータは通り、Ninja は字による。回避は `docs/C_API.md` の「うまく動かないとき」。
- **確かめていない事**: MSYS2・MSVCRT 系の MinGW-w64・Visual Studio 2019 以前・ARM64・macOS・Python 3.12 以降。Windows の版つきの確認は
  1 台の実測で、CI の Windows の job が見るのはランナーに入っている版。Linux・macOS で `:` を含む導入先から configure・ビルドする
  実走はしていない(変換の命令の分岐は、CI の Linux の job が script mode の門で見る)。
- **直し — venv に入れた Fullseye を C から動かすと、venv の site-packages を読まない**: 1.2.0 のブリッジは、
  埋め込んだ CPython を素の Python(`python_home`)から起動するだけで、venv の `site-packages` を `sys.path` に
  入れていなかった。素の Python に numpy などが無ければ `FS_E_NO_PYTHON: ModuleNotFoundError: No module named
  'numpy'` で止まり、在れば素の Python の版を黙って使う(windows-2022 の CI の初回の実走で見つかった。手元では
  素の Python の numpy 1.26 が隠していた)。ビルドを設定した Python が venv の物なら、その venv の `site-packages`
  を先頭に置き(`.pth` も読む)、`include-system-site-packages = true` でなければ素の Python の `site-packages` を
  外す。使った venv は stderr に `Fullseye runtime: venv: <場所>` と書く。門: `tests/test_c_api_natural_sdk.py`
  (全値の照合の試験が、stderr の venv の行が `sys.prefix` と一致すること、素の Python では行が無いことを見る)。
  Linux・macOS の venv(`bin/python` がリンク)での実走は確かめていない(`docs/C_API.md`)。
- **サイトの説明**: トップページ(6 言語)の対応コンパイラの表に「Windows(CI の windows-2022)」の行、ViEW の
  表紙(8 言語)・`docs/C_API.md`・GitHub の表紙に、CI が push と PR のたびに Linux の GCC と Windows の MSVC・
  MinGW-w64 gcc でビルド・実行し、Python と照合することを書いた(CI の行は版を書かない。版つきの確認は手元 1 台の
  実測の行)。

### 直し — Studio: Program 欄の文面を丸ごと入れ替えるときに、まれに落ちる(2026-12-02)

- Program 欄の文面を丸ごと入れ替える間(Qt が文書を空にしている途中)に、エラーの印や選んだ行の色付けを
  差し替えると、Qt の中で消えかけのカーソルを触り、まれに Studio ごと落ちることがあった(CI の Linux で
  試験の後に Segmentation fault として出ていた)。その間の差し替えは次のイベントループの回へ後回しにする。
  門: `tests/test_studio_textcursor_lifetime_2026_12_01.py`。CI では `PYTHONFAULTHANDLER=1` で、落ちたときの
  スタックが残るようにした。

## 1.2.0 — 2026-11-26

1.2.0 は、Studio を標準インストールへ含め、Python 以外から使う C/C++ API と、環境診断の
`fullseye doctor` を追加した。`fullseye-mcp` は MCP protocol 2026-07-28 と従来の initialize-era の
両方を扱う。1.1.1 以降に利用者から見える変更と直しを以下にまとめる。

### 依存: PySide6 6.12.0 を除く(2026-11-23)

標準依存の Qt binding を `PySide6-Essentials>=6.5,!=6.12.0` にした(`gui` は空の互換別名のまま。
`fullseye setup` の代わりの表・起動とショートカットの案内文・導入の文書 7 言語・install/README・SBOM も同じ)。

- **根拠(同じコードの A/B)**: Linux CI(Python 3.11)で PySide6 6.12.0 だと full suite の 6 組が全部
  SIGABRT で止まり、gates の作業スレッドの試験が `none_dealloc` で落ちた。PySide6 だけ 6.11.1 にした
  下書き PR #343(閉じた)では 1 組も止まらない。
- **原因の切り分け**: Linux の 6.12.0 の wheel では `QTimer.singleShot(0, callable)` の 1 回ごとに `None` の
  参照数が 1 減り、Python の slot へ繋いだ `Signal.emit()` の 1 回ごとに `True` の参照数が 1 減る
  (WSL の Ubuntu 24.04 / CPython 3.11.15 で 200 回あたり −219 と −200。6.11.1 ではどちらも ±1 以内)。
  3.11 では `None` / `True` は不死でないので、窓の作り直しを繰り返すと `none_dealloc` / `bool_dealloc` で
  落ちる(3.12 以降は不死なので表に出ない)。Windows の 6.12.0 の wheel では減らなかった(CPython 3.11.9)。
- 門: `tests/test_pyside6_excludes_6_12_0_2026_11_23.py`。

### 直し — Studio のプロジェクト: Windows の根付きの形を OS に依らず断る(2026-11-23)

`studio_project.resolve_inside` が Linux で `C:\x` ・ `C:x` ・ `\\srv\share\x` ・ `\x` を「プロジェクトの中の、
そういう名前のファイル」として通していた(`os.path` が posixpath のため)。Linux では realpath の検査が効いて
いて**外へは出なかった**(悪用はできない)が、同じ名前は Windows では根付きになる。字句の拒否を OS に依らない
形にした。3-D の表示の命令(`disp_points3d` など)が UNC のパイプラインのパスを Linux で見落としていたのも
同じ型で直した。試験: `tests/test_studio_project_rooted_forms_2026_11_23.py`(posixpath に差し替えて Windows の
上でも Linux の意味で検査する)。

### Studio: 外のトレーサの下では止めるボタンを保証しない(2026-11-23)

デバッガやカバレッジなど外のトレーサ(`sys.settrace` ・ `threading.settrace` ・ `sys.monitoring`)の下では、Program の止めるボタンと時間の上限は保証しない(`docs/STUDIO_PROGRAM_LANGUAGE.md` と止めるボタンのツールヒント)。止めるボタンを押した時と、時間の上限・止められずに終わった時に外のトレーサがあれば、出力の欄に「停止が効かない場合があります」と 1 回だけ出す(`studio_program.external_tracer()`)。CI の full suite は `--cov` で走るので、止める動き・速さを測る試験 10 本は外のトレーサの下では理由つきで skip し、新しいジョブ `untraced`(--cov 無し、`FULLSEYE_REQUIRE_UNTRACED=1` で skip を許さない)で必ず回す(一覧は `tools/ci_untraced_tests.txt`)。

### 直し — Studio: Linux でだけ赤かった試験(2026-11-23)

PySide6 6.12.0 の SIGABRT で隠れていた Linux の赤を、WSL(Ubuntu 24.04 / PySide6 6.11.1)で 1 件ずつ再現してから直した。

- **コードの字**(製品): Linux の既定の `Noto Sans Mono CJK JP` は半角が全部同じ幅で全角がちょうど 2 倍(この表の決まりどおり)なのに、fontconfig が spacing=dual と申告するので Qt は fixedPitch を False と言う。設定の一覧が既定の字を隠していた。字幅を実測する `studio_theme.is_code_pitch` で判定する(Windows で選ばれる字は変わらない)。試験の判定も Qt の申告でなく字幅の実測にした。
- **キーの設定の窓**(製品): 絞り込みで行の見え隠れを変えた直後、Linux では行の配置が遅れて、選んだ行へ巻き戻らなかった。配置を済ませてから中央へ巻く。
- **時間の試験**(試験): 「止められない呼び出し」の代わりの `time.sleep` は有限なので、遅い CI では見張りの猶予より先に戻り、別の結果になっていた。試験が放すまで戻らない C の待ち(`threading.Lock.acquire`)に替えた(`tests/studio_timingkit.py`)。GUI が止まらない事は、実行中に GUI の側から合図が届く事で確かめる。
- **入力のパスの文**(試験): Linux の一時フォルダは根付きのパス(`rooted paths are refused`)で、ドライブ付き(`absolute path`)ではない。両方の形を全部の OS で確かめる。
- **窓の題の帯・表の見出し・タブの帯**(試験): 題の帯の「青」は題の字の副画素のにじみ(字を消すと帯は役割の色だけ)、見出しの 1 点は 1 px の境界線に当たっていた。帯は字を消して、見出しは面で測る。
- **閉じた窓の後に残る最上位の部品**(試験): `id()` は C++ が持つ部品では列挙のたびに別の wrapper になり得るので、C++ の番地で比べる。

- **公開経路の門**(試験): `studio_editops_qt` が Linux CI の gates でだけ「島でなくなった」と出たのは、`dir(fullseye)` に import 済みの下位モジュールも並ぶため。`fullseye.uninstall` を import する試験が先に集められると "uninstall" が公開の名前に見えた(試験の順の差で、OS の差ではない)。下位モジュールは公開の名前に数えない。名前の偶然の一致で届く事にされていた 5 本(`scene_registry.motion` ・ `oss_adapter.camera` ほか)を数え直し、総数は 1563 → 1568。

### 直し — Studio を初めて起動した人のつまずき(初回起動の点検 2026-11-13 と、その独立レビュー 2 本)

- **挙動が変わる点**: `F1` は「選んでいる op のヘルプ」になった(ショートカットの一覧は `Ctrl+F1`。以前は `F1` が一覧)。`Ctrl+Y` でもやり直せる(以前は `Ctrl+Shift+Z` だけ)。`docs/STUDIO_GUIDE`(7 言語)と `STUDIO_UX` の表も直した。
- 起動した窓は、同梱の見本の画像 coins で始まる(合成のデモ画像は滑らかで、ぼかしや見本の 1 番目を掛けても絵が変わらなかった)。`build_window()` を直接呼ぶ埋め込みの既定は変えていない。
- op の一覧(検索が空の時)は定番(gaussian・median・sobel_amp・otsu・threshold …)から始まる。1 入力の段として入れられない op(2 入力・未導入・台帳の op)は末尾に薄く出し、入れようとした時は理由を画面の言語で言う。最初の段でも、読み込んだ画像を受けられない op は並べない。
- 検索して Enter: 見えている先頭の行(定番を含む)が入り、入る行は押す前から選ばれている。**前の段の出力を受けられない行は選ばない**(領域を出す段の後に「ノイズ」+ Enter で、画像を取る median が入って段が type mismatch の ERROR になっていた)。受けられる行が 1 つも無い時は、入れずに理由を言う(行をクリックで選べば入る)。op 名を正確に打った時はその行が対象で、入れられない op は理由を言う(台帳の op は「台帳の op を実行」の窓を開く)。以前は隣の別の op が黙って入った。
- 検索に現場の言葉(傷・打痕・欠け・ひび・汚れ・シミ・ムラ・異物・熱・錆・刻印・穴の数、英語も)と、同梱の FA の見本 4 本。「シミ」「ロット」「ムラ」「熱」などの短い語は、別の語の中(シミュレーション・スロット・タイムラプス・加熱処理)では当てない。
- 終了の確認は「保存して閉じる / 保存せずに閉じる / キャンセル」(既定と Esc はキャンセル)を画面の言語で。見本を読んだだけなら聞かない。見本を読んだ後の編集(段の追加・つまみ・バイパス・`dev_*` の行・Pin as A)は、終了の時も別の見本を読む時も聞く。Python エディタのタブを閉じる確認も「破棄 / キャンセル」(既定はキャンセル。以前は Enter で破棄だった)。
- 検索の「見本を開く」で破棄の確認をキャンセルした時、開いていた画像が見本の画像に置き換わる事があったのを直した。
- 画素の読み取りに座標(x・y)が出る。ステータスバーの一時的な文(「読み込みました」など)が、欄の幅が 0 で一度も出ていなかったのを直した。
- 結果が領域の時、画像の上に「表で見る(N 個)」(特徴量の検査を開く。N は表の行の数)。書き出しのボタンに「Python」の字。「最初の 3 手」の帯に、幅がある時だけ「作例(N)」「ファイルを落とせます」。最初の op を + / ダブルクリックで入れた時は「処理手順と調整」のタブが 1 度だけ前に出る(検索欄の Enter で入れた時は切り替えない。実装は落ちる不具合の直し 5a45178425 に同梱され、試験は 9d53efe29a。5a45178425 だけを revert すると両方が戻る)。
- つまみ: 役割の表に無い op を「(未使用)」と言わない。実装が読まないつまみ(定番の op の 49 本と sobel_amp)は灰色にして動かせなくした。実装の式は「実装を見る」を押した時だけ、選んだ op の分を出す。スライダの値は最短の小数(`0.847`)。
- 日本語の画面に残っていた英語: 窓の部品のツールヒント(英語のまま 17、うち Program 欄 4。起動時に見えている部品だけで数えると 99 → 4)、ステータスの文・エラーの題・確認の文。op の一覧の行のツールヒント(op 名・HALCON の別名・category・sort)は英語のまま(範囲外。台帳も数えない)。訳していない文は台帳(`tests/data/studio_untranslated_ja.json`: 文 175・ツールヒント 17)で数える。中国語・韓国語・ドイツ語・ヒンディー語の画面では、今回日本語を足した文は英語のまま(日本語だけの行 294 → 473)。
- 終了の確認そのものが例外を出した時(翻訳の表の行の書式が壊れている等)に、確認を出さずにプロセスが落ちる道を塞いだ(閉じない側に倒し、英語の文で聞き直す)。聞き直す窓も 2 回続けて壊れた時だけ閉じ、その前に未保存の物(処理手順・Program の未適用の文・エディタのタブ)の写しを `studio_crash.log` の隣に `studio_unsaved_*` として書き、置き場をログに残す。
- 検索欄の Enter で op が入った後は、欄の語を選んでおく(続けて打つ語が前の語を置き換える)。段を入れた時は、前の Enter の「入れませんでした」の文をステータスから消す。見本の画像・合成のデモ画像に替えた時に窓の題を付け直す(前の写真の名前が残っていた)。
### MCP: protocol 2026-07-28 と initialize-era の両対応

- stdio サーバに stateless な `2026-07-28` 経路を追加した。`server/discover` は対応版・
  tools capability・serverInfo・cache hint を返し、modern の `tools/list` / `tools/call` は
  `resultType: "complete"` を返す。要求ごとの `_meta` で era を決めるため、legacy の
  initialize 後に来た modern 要求も接続状態に引かれず処理する。
- modern の必須 metadata の欠落と型違いは `-32602`、未対応版は対応版一覧つきの
  `-32022`、modern から消えた `ping` / `initialize` / `logging/setLevel` は `-32601`。
  判定した era と拒否理由は stderr に監査記録し、stdout は JSON-RPC 専用のままにした。
- legacy は既存の応答形を維持し、`initialize` で `2025-06-18` と `2025-11-25` を交渉する。
  2025-11-25 changelog の icons、URL mode elicitation、sampling tools、tasks は任意または
  capability 広告時の機能であること、tools schema の 2020-12 既定を満たすことを確認したため、
  未知版への counter-offer は legacy の最新版 `2025-11-25` とした。
- 実 subprocess を使う dual-era stdio 試験 12 件を追加した。対応版定数を空にする破壊では
  8 件、discover から必須 `ttlMs` を消す破壊では 1 件が失敗し、門が空を通さないことを確認した。

### 既知の不具合 §34・§50・§52・§53

- §34: 色チャネルを空間軸として跨ぐ 2-D op 89 本へ `(H, W, 3|4)` を渡すと、既定の
  数値は変えず `FullseyeFallbackWarning` を op ごとに 1 回だけ出す。警告には op 名と
  「チャネルごとに処理する / 灰色へ変換する」回避策を出す。`extra_checks='on'` は
  既定の fail-soft 方針より強く入口で拒否する。`on_error='raise'` も拒否する。2.0 では
  既定も拒否へ切り替える予定。最終軸が 1/3/4 でない 3-D 立体を 2-D op へ渡す同根の
  問題も、既定の 1 回警告と `extra_checks='on'` の拒否へ統一した。89 本の一覧は
  `sorted(api._CHANNEL_UNSAFE_OPS)` から機械的に出し、試験は下限・登録・警告回数・
  数値不変を検査する。follow-up では `(8,8,8)` を image / region の全 688 本へ入口で
  通し、688/688 が 1 回警告・記録されることを全数門にした。
- §50: `compactness` と `contlength` の説明に、現在使う
  `skimage.measure.perimeter` と `perimeter_crofton` の周囲長バイアス表を明記した。
  例として円 r=96 は 1.0518 / 1.0016、正方形 128 は 0.9922 / 0.9459。follow-up では
  `region_perimeter_estimate(region, method='skimage'|'crofton'|'chain')` を追加し、選択を
  明示できるようにした（chain は同じ円で 1.2799、正方形で 1.0000）。既存値は変えていない。
- §52: `moments_region_2nd_invar` を `moments_region_2nd` の非推奨別名にした。公開名と
  台帳エントリは残るため op 数は変わらず、旧名は同じ実装を呼んで `DeprecationWarning` を
  出す。2.0 で削除予定。
- §53: `filtered_backprojection` の既定の出力辺長は契約どおり据え置き、元の格子へ戻す
  `size=image.shape[0]` の例を docstring と op 説明に追加した。sinogram は元画像の辺長を
  持たず不一致を判定できないため、`size` 省略時の警告は出さない。follow-up では別 op
  `filtered_backprojection_like(sinogram, image)` を追加し、既存契約を変えず元の正方格子を
  明示できるようにした。

### 1.2.0 — Studio is part of the standard installation (2026-11-24)

- The portable default install now also includes the wheel-complete image/video/scientific I/O,
  3-D interchange, reporting, device-adapter and symbol-reading dependencies. The PyPI wheel
  audit covers CPython 3.11–3.14 on Windows amd64, Linux x86_64/aarch64 and macOS arm64; its
  complete decision table and direct-wheel sizes are in `docs/INSTALLATION.md`. CUDA stacks,
  render/hand-pose runtimes and packages with a missing target wheel remain opt-in.
- `fullseye setup` now defaults to **everything possible** (Enter or `--yes`): it prints every
  extra's pip command and direct-wheel size estimate, runs each group independently, and prints
  an installed/failed/skipped table instead of letting one missing wheel abort all later groups.
  The GPU group is selected only after CUDA is detected. First normal `fullseye` / `fullseye-studio`
  use prints the explicit `fullseye setup --yes` command; it never starts a large install itself.
- GPL-3.0-or-later `plyfile` remains confined to the independent `export-verify` test extra. It is
  excluded from `setup --yes` so a product install does not accidentally gain a strong-copyleft
  dependency; `fullseye setup --include export-verify` is the explicit opt-in.
- The all-in setup installs the `fullseye-ops` RAG skill by default. Its new `RAG_MANIFEST.json`
  inventories the corpus that is actually available: a checkout's notes, recipes, examples,
  exhibits and literature, or the wheel's compact catalog and retrieval indexes. When Claude Code
  is present, setup registers MCP by default with `fullseye-mcp` when available, otherwise with
  the cwd-safe `python -P -m fullseye.mcp` fallback.
- The C/C++ SDK header now ships in wheels at `fullseye/include/fullseye_abi.h`.
- `pip install fullseye` now installs `PySide6-Essentials>=6.5,!=6.12.0` and `Pillow>=13.0`, so
  `fullseye-studio` starts without an extra. `gui` remains an empty compatibility alias and
  `all` contains only the remaining optional backends. Studio imports Qt lazily: a Python-only
  `import fullseye` does not load `PySide6`.
- Studio needs the Essentials modules `QtCore`, `QtGui`, `QtWidgets`, and `QtSvg`.
  `QtDataVisualization` (3-D surface) and `QtMultimedia` (audio playback) remain existing
  best-effort features and are disabled when their add-on modules are absent. On Windows/Python
  3.11, the measured expanded dependency footprint for Essentials + Pillow was **228.4 MiB**;
  full PySide6 + Pillow was **666.7 MiB**, so the standard install avoids **438.3 MiB (65.7%)**.
- The first interactive `fullseye` or `fullseye-studio` command registers Fullseye Studio once
  in the Windows Start menu / Linux application menu through the existing ledger. It prints the
  removal command, uses the invoking venv's Python, never recreates an entry that the user later
  removes, and its marker is removed by `fullseye setup --uninstall` and Apps & features.
  `FULLSEYE_NO_SHORTCUTS=1`, `[shortcuts] auto_register=false` in the Studio INI, CI,
  no-terminal invocation, and Windows Start-menu policy suppress the write.

### MCP: cwd の `fullseye/` による入口の乗っ取りを 1.2.0 で塞いだ(2026-11-24)

Claude Code の登録は `claude mcp add fullseye -- fullseye-mcp` を既定にした。console script は cwd を
`sys.path` の先頭に置かないので、プロジェクトに置かれた偽の `fullseye/` を読む前に、インストール済みの
MCP サーバを起動する。Python を直接指定する場合は `claude mcp add fullseye -- python -P -m fullseye.mcp` を
同じ安全な代替として案内する。`python -m fullseye.mcp` の本体側も、実際に読まれた package が cwd の下にあり、
wheel または PEP 610 editable install の登録先と一致しなければ理由を出して止まる。Python が cwd の完全な偽 package を
先に選んだ場合は本体より前にそのコードが動くため、入口は console script または `-P` で固定する。

### MCP: find_ops は MCP で走る op を優先する(2026-11-22)

PR #322 の追加後、「ステレオカメラで距離を測りたい」では MCP で走らない `heightmap_depth_camera` が
4.875、走る `binocular_disparity_ms` が 4.805 となり、日本語の評価(`tools/mcp_find_ops_eval.py`)の review_2026_11_15 で、上位 5 件に MCP で走る関係 op が入る問いが 9 → 8 に減った(床は 9)。
`fullseye_find_ops` だけで、走らない op を走る op に対して最大 2 場所だけ下げる。走らない op は隠さず、各行に
`executable` を付ける。`search_ops` と `tools/opsearch_eval.py` は構造上まったく変えない。回帰試験は
`tests/test_mcp_find_ops_prefers_executable_2026_11_22.py`。

(評価の数: PR 本文)

### MCP: 外部レビュー(Codex)の安全の指摘の直し(2026-11-15)

Codex が PR #318 を読み取り専用で読んだ指摘(Python は走らせていない)を、1 件ずつ動く再現で確かめてから直した。
回帰の試験は `tests/test_mcp_hardening_2026_11_15.py`(直す前の木で 40 件中 39 件が落ちる。残る 1 件は後方互換の試験)。

- Content-Length 枠: 本文の大きさに上限が無く、`Content-Length: 10000000000000` の 1 通(35 バイト)で `read` が先に
  確保しようとして MemoryError になり、**サーバが落ちた**。本文は改行区切りと同じ 64 MiB まで。上限外や見出し違反でも、
  Content-Length が 1 つの値に決まる枠は本文を 1 MiB 以下の塊で読み捨ててから -32700(本文を次の要求として実行しない)。
  見出しは 16 行・8 KiB まで、「名前: 値」の形で同じ名前は 1 回だけ(重複した Content-Length は後の方が勝っていた)、
  Content-Length は 10 進の数字だけ(`int()` は `+5`・`1_0` も受けていた)。1 行目が「名前: 値」で始まった枠の、形の崩れた
  見出しは空行まで読み捨ててから断る。1 行目が JSON object / array でも見出しでもなければ、その 1 行だけを断る。
- JSON の入口: `NaN` / `Infinity` と重複した鍵を受けていた。どちらも -32700。id が NaN の要求に `"id": NaN`(JSON でない
  返事)を書いていた(書き出しの最後の網が `allow_nan` の既定のまま)。id は文字列・数・null だけを受け、他は id を null に
  して -32600。読めない 1 通への -32700 は、その 1 通の枠で返す(以前は最初の 1 通が読めないと Content-Length 枠で返し、
  改行区切りの公式のクライアントが読めなかった)。
- JSON のサロゲート: `"\ud800"` のように対になっていない文字を id・値・dict の鍵のどこでも -32700。
  正しい対は従来どおり受ける。応答に UTF-8 で書けない文字が混じても -32603 に置き換え、最後は id null の ASCII 応答へ倒す。
- 作業プロセスの import: 親の `sys.path` を全部受け継いでいた。`python -m fullseye.mcp` は cwd を `sys.path[0]` に置くので、
  起動したフォルダの `scipy.py` が、囲いを掛ける前に作業プロセスで import された(手元で再現)。子は `-I` で起動し、
  `sys.path` は Python の本体・site-packages・fullseye の置き場所の中の場所だけ。台帳のモジュールは、点の無い名前で、
  出どころ(`spec.origin`)が fullseye の置き場所の中の物だけを読む。
- サーバ本体も同じ根: `python -m fullseye.mcp` で起動すると、起動の時に cwd の `opsoptics.py` / `scipy.py` を本物より先に
  import した。`-m fullseye.mcp` で起動した時だけ、`sys.path[0]` の cwd を外す(fullseye の置き場所そのものが cwd の時は
  外さない)。スクリプトの引数が偶然 `-m fullseye.mcp` に一致する場合も外さない。**残る穴**: cwd に `fullseye/` という名のフォルダがあると、この直しより前に乗っ取られる。登録の命令に `-P`
  (`python -P -m fullseye.mcp`)を付ければ防げる。
- 作業プロセスの出力の上限: 配列しか数えず、文字列・数の list・dict は 0 と数えていた。`max_elements` は配列の要素と
  配列でない値・dict / list の数の和、`max_result_bytes` は配列のバイト + 文字列の長さ + 他の値 1 つ 8 バイト。メモリの
  見張りと囲いは結果を送り終えるまで掛けたまま(以前は op が返った所で止め、JSON にする間は上限の外だった)。返事の
  1 行は 64 MiB まで(子が測り、親も読む前に区切る)。JSON に入れる小さい配列は 1 回の返事で合計 8 MiB まで(超えた分は .npy)。
  文字列の JSON エスケープ・数・入れ子・base64 を含む返事のバイト数の上界を先に数え、JSON 全体を作る前に断る。
  共有された list の巨大な木でも、上界の計数自体を返事の上限を超えた所で打ち切る。
- 置き場の生成物: 追い出したハンドルの名前は新しい物から `max(1024, 4 × max_items)` 件だけ覚える(以前は増え続けた)。
  追い出したハンドルの小図は消す(以前は残った)。`fullseye_write_viewer` の HTML は新しい物から 64 枚・512 MiB まで
  (超えたら古い物から消す。1 枚で枠を超える物は書かずに -32602)。パスは OS の大文字小文字の規則で数え、
  Windows の予約デバイス名(`CON` / `NUL` / `COM0`… / `LPT0`…)はどの OS でも -32602。
- `.npy` の読み込み: 画素数(`shape[:2]`)しか見ず、`(1, 1, N)` の配列や数でない dtype を全部復号してから断っていた。
  見出しの dtype と全体のバイト(要素の数 × itemsize)を、復号する前に見る。
- ハンドルの名前(sha256 の先頭 64 bit)が同じでも中身の sha256 が違えば、dedup と答えずに断る(追い出し後も履歴の全 digest と比べる)。
  以前は中身を比べずに前の値を返した。名前の形 `fullseye://img/<16 hex>` は変えない。
### 追加 — G1 いろは坂の長尺動画の製作から生まれた op(2026-11-15)

Unitree G1 が国土地理院 DEM5A の上に置いた道を登る動画の製作で、手元の道具として書いた計算のうち、別の題材にも使えて
既存の op の組み合わせでは出せないものを、Fullseye の作法(型・台帳・6 言語の要約・真値の門・走る例・recipe)で書き直した。
製作の道具を写したのではなく、敵対的な確かめ(名前でなく働きで既存の op を探した)で残ったものだけを足す。

- `convex_hull_gap`(hull3d、3-D 台帳の `bounds`、`points × points → table`): 2 つの頂点集合の凸包どうしの隙間を
  Wolfe (1976) の最小ノルム点で解く(差の集合を作らず、1 反復 O(N_A + N_B)。有限回で厳密な点に着く)。止める条件そのものが
  保証で、上限 = 実際に作った最も近い点の組の距離、下限 = 頂点から直接測った分離の帯の幅(差 ≤ `tol`)。既定では独立な
  線形計画(HiGHS、`‖w‖∞ ≤ 1` で `w·a ≤ c ≤ w·b − t` の最大の t)で離れ方を別に決め、`t/√d ≤ 隙間 ≤ t` から外れれば
  RuntimeError。保証に届かない答えも RuntimeError(黙って近似値を返さない)。貫通の深さは返さない。2-D の点にも使える。
  製作では MuJoCo の凸距離ソルバ(libccd)の誤った値を判定し直すのに使った。教訓: 頂点どうしの距離では重なりを否定できない
  (十字の棒は頂点の間が 1.4 離れていても凸包は交わり、hausdorff_distance は 1.4 と出す)。
  門 `tests/test_convex_hull_gap.py`(19 本): 面の向き合う箱で隙間 = d(1e-12)、角どうしで √(dx²+dy²+dz²)、接触と食い込みで 0、
  十字の棒、剛体変換で不変、`distance_segment_segment`(閉形式)と乱数 400 組で 1e-9、乱数の凸多面体で SLSQP の QP と 1e-6。
  同じ門を、頂点どうしの最短距離と Frank–Wolfe を 200 歩で止めた上限(製作の作り方)にかけると落ち、囲いの計算を壊した写しは
  RuntimeError になる。例 `examples_3d/convex_hull_gap_clearance.py`(examples3d に登録、図 2 枚)、recipe「走査した 2 部品の
  隙間」(`radius_outlier_removal` で隙間の中の飛び点を除いてから測る。飛び点ありの凸包は 0.3 が 0.14 に見える)。
- `road_surface_heightmap`(drivelateral、台帳 opsdrive の `lateral`、`table → depth`、`return_truth=True` で `(高さ図, 真値の表)`):
  中心線の線形の表(x, y, z と任意の s・heading・curvature・grade・beta・rate)と横断の決まり(拝み勾配・一方向の片勾配と
  そのすりつけ・側溝・路側の段、全部引数)から道の面の高さ図を作り、セルごとの解析の真値(縦断勾配・横勾配・s・e・向き・曲率)
  を作り方の偏微分で返す。射影は既存の `lateral_offset` で区間を決めてから、その区間の向きと曲率の局所の円弧へ射影し直す
  (直線と円弧で厳密。製作の 1 m の折線では頂点ごとに mm の段が出ていた)。縦断は標本の z と勾配の 3 次 Hermite
  (放物線の縦断曲線は標本の間でも厳密)。縦断勾配は 1/(1 − κe) で曲線の内側ほど急、すりつけでは縁の勾配が中心線と違う
  (相対勾配)。外側の地形(同じ格子)へなじませることもでき、混ぜたセルの真値は nan(言わない)。製作の `road_profile` は
  既存の op(drivelong)と名前が重なるので使わない。
  門 `tests/test_road_surface_heightmap.py`(31 本): 直線は世界の座標の閉形式 z = g·x − c·|y|、ヘアピンは極座標の閉形式に
  1e-9(局所の円弧で射影し直さない写しは mm で外れる)、放物線の縦断曲線、回した道の車線の窓を `crop_rectangle2` →
  `surface_form_remove` で (g, −c)・`dem_slope` で atan(√(g² + c²))、推定した曲率を `curvature_torsion` と照合、
  道路構造令の表(`TRANSITION_LENGTH`・`MAX_SUPERELEVATION`)の長さと値で作ったすりつけ、真値と高さ図の数値微分の一致、
  地形へのなじませ(車道はビット一致)。例 `examples/road_surface_tour.py`(examples2d に登録、図 4 枚)、recipe
  「道の車線の傾斜を DEM として測る」(`dem_slope`)。
- `heightmap_depth_camera`(terrain、台帳 opsdrive の `walkterrain`、`depth × pose × matrix → depth`): 高さ図・DEM を
  ピンホールの深度カメラで直接撮る。画素ごとの光線を双一次の高さの上で一定の刻み(既定 cell/2、cell より粗い刻みは断る)で
  進め、面の下へ入った刻みで一次の補間で交点を取り、光軸方向の深度を返す(当たらない・面の下から始まる・地図の側面から入る
  光線は nan)。足場の縁を刻みの間で出入りする光線は縁の高さで判定する。カメラの向きの決まりは `camera` と同じ OpenCV の
  軸(world→camera の (R, t))。雑音は `acceptance_scan` の triangulation と同じ則 σ_z = z²·σ_d/(f·b)(既定 σ_d = 0 =
  厳密)。製作では MuJoCo の mj_multiRay の 1 枚 10 秒を numpy で 0.1 秒にした計算。`depth_to_points → elevation_map` の
  逆向きで、知覚の連鎖を合成データで閉じられる。
  門 `tests/test_heightmap_depth_camera.py`(18 本): 平面(傾いた面も)は光線と平面の交点の閉形式に 1e-12(刻みに依らない)、
  三角形に分けた同じ高さ図を `world_camera`(render3d のラスタ化 = 別の算法)で撮った深度と平面で 1e-9・曲面で中央値 1e-4 m
  (当たる画素の集合も同じ)、`depth_to_points → elevation_map` の往復、交点の誤差が刻みの 2 乗で縮む、40 回撮った標準偏差が
  雑音の則に一致、高い壁の向こうに当たらず当たったセルは `dem_viewshed`(独立した op)の見える範囲、1 セル幅の壁の
  高さの半分を水平に横切る光線は既定の刻みで必ず捉える(刻みの位相 40 通りで 40/40)。上の方(弦が刻みより短い所)は
  飛び越しうる: 既定の刻みで、壁の高さの 0.75 で 1/40、0.9 で 25/40、0.97 で 34/40 本が飛び越した(刻み cell では
  0.6 で 8/40、限界を数で示す)。交点を補間しない写しは平面の閉形式を外す。例
  `examples/heightmap_depth_camera_tour.py`(examples2d に登録、図 2 枚: 道 → 深度 → 点群 → 標高図 → 車線の勾配を真値と
  突き合わせる、製作と同じ連鎖を op だけで)、recipe「深度カメラ → 点群 → 平面」(`depth_to_points` → `fit_plane_3d`)。
- 独立レビューの指摘で直した事(同じ日、版は上げない):
  - `road_surface_heightmap`: 任意の列(heading・curvature・grade・s)を xy・z の折線と突き合わせ、単位・符号の取り違え
    (度とラジアン、1/km、%、km、逆向き)を ValueError で断る。直す前は heading = 360(度のつもり)で z が 3.3 cm、
    半径 30 m の円弧の曲率の符号の反転で 4.0 cm ずれ、真値も同じ列から作るので高さ図と真値が揃って黙ってずれた。
    `crossfall`・`rate` は m/m で |値| ≤ 0.2(% のつもりの 2 を通すと勾配 2 m/m の面が返った)。
  - `road_surface_heightmap`: 隣り合う局所の円弧の法線の間に残る楔(曲率が変わる所の曲がりの外側など)で折線の射影へ
    退避するセルが、`lateral_offset` の s(0 から数えた弦の長さ)と線形の s を混ぜていた。距離標の起点が 0 でない線形
    (s が 1000 から)で車道を含む 110 セルの s が最大 1 m・高さが最大 6 cm ずれ、退避したセルの s が区間の端に張り付いて
    真値の grade が面の勾配と食い違っていた(緩和曲線のヘアピンで 89 セル)。`lateral_offset` が見つけた区間の中の座標で
    射影し直し、足が頂点になる楔では s 一定・向きは頂点からの向きに直交・grade 0 と、作り方の微分のまま返す。
    heading・curvature を標本から作るときは端も 2 次の差分にした(grade と同じ。半径 6 m のヘアピンで車道の高さの
    誤差が 21.7 mm → 0.45 mm、半径 35 m で 2.96 mm → 0.001 mm)。
  - `heightmap_depth_camera`: 入れ子の list の 4×4 の pose(JSON / MCP から来る形)を (R, t) と取り違え、紛らわしい
    理由で断っていた。先に行列として読む(最後の行は (0, 0, 0, 1) でなければ断る)。width・height の小数(10.7)は
    黙って切り捨てず断る。
  - `convex_hull_gap`: 線形計画との食い違いの判定の丸めの幅 slack = max(tol, 1e-6·scale) を docstring に書いた。その幅
    より小さい隙間では独立な判定が効かない(座標が 1e3 の桁なら 1e-3 未満)。
  - `convex_hull_gap`: 中心を引いた座標を 2 の冪の代表長さで正規化してから解き、隙間・上下限・最近点・LP の t を元の単位へ
    戻す。2 点の距離が 1e-200〜1e150 の桁でも相対 1e-12 で真値に一致する。
  - `road_surface_heightmap`: 2 標本でも曲率の積分と heading の差を照合し、heading がない非零曲率は検査不能なので断る。
  - `heightmap_depth_camera`: [near, max_range] の左端ちょうどを当たりにし、near と max_range の両端を含む契約を門にした。
  - `heightmap_depth_camera`: 高さ図の Inf と、`[[fx,s,cx],[0,fy,cy],[0,0,1]]` でない K を ValueError で断る(NaN は穴のまま)。
  - 門: 符号や項を壊した写しが全部の門をすり抜けた所に門を足した。道は車道の外(側溝 −gutter_depth·sin(πu)・路側の段)と
    線形の端の外(z = z_end + g_end·u)を既定の extent の全セルで閉形式と、退避するセルを含む全セルで真値の grade を高さ図の
    勾配(δ = 1e-6 m の中心差分)と、距離標の起点で面が変わらないこと。深度カメラは地図の側面・起伏の中のカメラ・nan の穴
    (穴の外はビット一致)・地図の外から縁のすぐ内側に当たる光線・[near, max_range] の切り・skew と fx ≠ fy の K。凸包の
    隙間は線形計画が食い違うと例外になることと slack の帯。レビューの変異と直した所の変異を、足した後の門が全部落とす
    ことを確かめた。深度カメラの試験は画像を小さくして、3 ファイル 68 本が手元で 34 秒(直す前は 43 本で 86 秒。雑音の門
    31 → 1.5 秒、刻みの 2 乗の門 27 → 2.4 秒)。

### 直し — 目玉の PoC: 外部レビュー(Codex、2026-11-15)の指摘で主張を絞り門を締める

PR #317(目玉の PoC の直し)の「書いてある事」と「実際の出力」を、外部の AI(Codex)が読み取り専用で突き合わせた指摘 9 件
(high 1・medium 6・low 2)を、1 件ずつ PoC を full と CI=1 で走らせて確かめ、直した。直し方は 2 通りだけ: 主張を門と出力が
本当に支える範囲に絞る(題・lead・caption・ViEW2026 の札・例の一覧)か、門を締める・足す。しきい値は広げていない。

- 鋳物の CT(`poc_ct_casting_sparse_views`): 「RMSE で 1 位の再構成が空隙の体積でも 1 位とは限らない」は、欠損で測る体積での話で、
  半値で 2 値化した体積では順位が逆(12 投影で FDK 26.7 %、TV 7.4 %)。題・lead・caption・ViEW2026 の札(8 言語)・例の一覧を
  「32³・空隙 3 個・欠損で測る体積」に絞り、2 値では逆である事を門にした(門が 1 本増える)。格子・空隙の形と数・分割を
  振る比較は足していない(ViEW2026 では鋳物の CT はおまけページの札。本ページの目玉ではない)。
- 混載デパレタイズ(`poc_mixed_case_depalletizing`): full の実行で、測った値と記録 `RECORDED_FULL` の差を門にした
  (見ていない種の再現率 25 個と合わせ目の地図 168 升目。幅は記録の桁の丸めの半分 0.005 / 0.05、地図の nan は落とす)。
  それまでは差を印字するだけだった。CI の門は「記録の整合の検査」(測り直しではない)と呼び分けた。
- 仮想 SEM(`poc_virtual_sem_kv_cd_bse`): 「各段を外の実測値で採点」をやめ、外の値で採点したのは段 1〜3(η・到達深さ・SE の形)
  だけ、線幅・W・帯電は模型の中、と題・caption・docstring・例の一覧に書き、まとめに段ごとの採点の表を出す。η の門の余裕を
  「絶対 0.04」から「絶対 0.04 と、相対 0.111(収録値どうしの散らばりの最大)× 中点 + モンテカルロの 3σ の小さい方」に締めた
  (C の 5 keV で ±0.021。Cu 以上は ±0.04 のまま)。σ が二項で足りることは、相対の分が効く軽元素で種 10 本で実測した(Au 30 keV では種の揺れが二項を超えるが、重元素は絶対 0.04 の側が効く)。
- SAM(`poc_sam_hybrid_bonding_voids`): 位相 vs 振幅の優位の門は、a90/95 が両方とも試した大きさの内側にある周波数
  (150 / 200 MHz)だけで判定する。300 MHz は両方とも外挿なので比べない(POD 曲線は 4〜24.5 µm で位相が振幅を下回る)。
  表の位相の列にも(外挿)を付け、試した最大を 36 → 34 µm(実際に引いた最大)に直した。
- 薄膜(`poc_thin_film_reflectometry`): 説明に出す実データの 4 つの数(写真の 87.4 nm・直入射 92.9 nm・NA 95.8 nm・被覆率 0.6 点)の
  再現の門を、公開の桁の丸めの半分(±0.05)で足した。物理の門(写真は基準の ±25 % など)は別に残す。実行の間の揺れは
  py 3.11 / 3.14・numpy 2.4 / 2.5・Pillow 12 / 13・CI / full で 0 と測った。門 37 → 41。
- 実写の地の検出限界(`poc_real_defect_floor`): 背景のパワースペクトルで白色化した整合フィルタ(スペクトルは限界を測る切り出しと
  重ならない切り出しで推定)を 3 つ目の検出器として足した。比は 2.96〜4.32 倍で、主張は弱まらなかった(作りと乱数を振った
  探針でも 2.65〜4.32 倍)。線形の速い判定が PoC の判定と一致することも門にした。
- AI の採点(`poc_ai_built_inspection_scored`): 自明な基準線の統計量は、独立レビューのスクリプトが試験 400 枚のラベルで 4 つを
  比べた後に採っていた。開発用 6 枚だけで選び直す規則(4 候補・|d'| 最大・符号は d')を当てると、ひび割れは同じ統計量
  (d' 8.30)なので数は変わらない。ろうそくでは同じ規則が −標準偏差を選び、試験で AUROC 0.700・平衡正解率 0.618 と偶然を超える
  (AI は 0 / 63 本)—— 表のろうそくの基準線はひび割れの統計量のままで、選んだ方は参考の列として印字・記録
  (`TRIVIAL_SELECTION`、データのある実行で数え直して一致を門にする)。経緯を caption と docstring に書いた。
  データのある full で、記録の candle の 1 行(`ai:v2_ctx32k:qwen2.5:14b:7`、型の鎖で invalid)の理由の文だけが
  今の MCP の検証器と食い違っていた(型の切れ目に添える直し方の候補が hx_gen_empty_region → regiongrowing。#318 の後、
  この直しの前の木でも同じ)。状態・採点・帰属は変わらないので、その文だけを揃えて `rescored` に経緯を足した。
- 光弾性(`poc_photoelasticity`): 定義から必ず成り立つ(恒真の)`assert dev_max < 0.01` を門から外し、表示だけにした。
- 回帰試験 `tests/test_poc_claims_codex_2026_11_15.py`(14 本。直す前の木で 13 本が落ちる。残る 1 本は光弾性の定義そのものの検算)。
- 再レビュー(2026-11-22、Codex の読み取り専用の再レビューと、作者と独立の確かめ)で直した物:
  デパレの記録との差の門は、差が NaN・inf の時と、測った合わせ目の地図の升目が記録と食い違う時(足りない・余分・空)も
  落ちる(それまでは `max()` が NaN を飛ばし、升目は積集合で比べていた)。実写の地の白色化の比の門は、限界と比が有限かつ
  正であることも見る。「定常なガウスの地に最良の線形検出器」は理想形(スペクトルが既知・核を切らない)の話で、ここは
  別の切り出しで推定したスペクトルに床を足し一辺 63 の核に切った近似で最適性は示していない、と限った。SAM・薄膜・デパレ・
  白色化の門の判定を副作用の無い関数に分け、回帰試験を文字列の有無から人工の入力での振る舞いに替えた(本数は 14 のまま)。
- デパレの full を回すと記録との差の門がシュリンク・カラーだけ(0.38 → 0.33)で落ちた。原因は 11-15 の最初のコマの
  CPU での描き直しで、同じ描画では 11-15 朝のコードも同じ 0.33 を返したため、記録・表・説明の数を 11-22 の full に
  取り直した。04・06 の古さはこの PR より前から。描画の雑音差だけで重い絵(01・02・08・09)は写していない。
- 道具で作り直した物: `tools/build_view2026_featured_batch.py` → story GIF の台帳 → サムネイル → ViEW2026 の 8 言語のページ、
  例の README・カタログ・docs の README、設計ノート、ファイル形式の棚卸し、`tools/regen_all.py`。

### 直し — ViEW2026 の目玉の PoC: 作者と独立の敵対的レビュー 2 本(2026-11-13)の、PoC のコードと記録の側

ここは PoC の出力・門・図と、数字の正本 `docs/articles/exhibits/poc_captions.json`。数字はどれも実行の出力か記録から取り直した。
展示ページ(`docs/view2026/`)は、台帳を引いている所だけを道具で作り直した(`tools/build_view2026_featured_batch.py` →
`tools/gen_view2026_story_gifs.py` → `tools/gen_view2026_pages.py`): 目玉のカード 5 枚(OCT・機材選びの地図・テレセン・光弾性・仮想 SEM)の
lead と説明、図を差し替えた 6 本(AI の採点・瓶・光弾性・ステレオ・TUM・クルミ)の story GIF と台帳、8 言語のページ。説明の see / num の
切れ目は前と同じ文の頭のまま。ページの題・並び・手で書いた文は #313(master に入った)の側。その後、台帳を引かない手書きの所のうち、AI の採点の題・光弾性の出典・一覧(all)の TUM とクルミの題だけをこの PR で直した(2026-11-15、独立レビューの指摘)。

- `poc_ai_built_inspection_scored`: ひび割れは画像の統計 1 つ(中央値 − 1 パーセンタイル)で解ける(AUROC 0.999)。開発用 6 枚で
  閾値を決めた自明な基準線(検出 0.995・誤報 0.045)を記録・表・図・要約に足した。AI のどのレシピもこれを超えない。要約は主の実験
  (ローカル LLM、ひび割れ 60 回中 5 回・ろうそく 0 回)から始める。ろうそくの 6 行は今の op で決定的に採点し直して書き戻した(LLM は呼んでいない)。
- `poc_telecentric_metrology`: 楕円が線の外縁に乗って見える、の疑いは再現しなかった(独立の読みとの距離は中央値で最大 0.99 px)。切り分けの読みを門に。
- `poc_bottle_pattern_inverse`: 偏心の「検出できない」を、雑音なしどうし・同じ雑音どうしの比較に直した(雑音ありでは壁厚が σ の 2.6 倍偏る)。
- `poc_real_stereo_multiscanline`: bad-2 は 1/4 解像度の画素で 2 px(原寸換算 bad 8.0)である事を出力・図・説明に。
- `poc_real_tum_rgbd_slam`: 分割 8 通りの全部の値の表(図 06)を足し、見出しの比(0.42、等速の 0.82 倍)が分割に依る事
  (ほかの 7 通りの trim 0.1 なら等速の 0.45 倍)を書いた。「合わせない」と比べるだけの門 6 本を「弱い門」と名前で分けた。
- `poc_industrial_oct`: 論文の OCT との一致は同じ生データ・同じ屈折率の処理の再現で、独立の真値は顕微鏡(3.6 µm 以内)である事を書き分けた。
- `poc_photoelasticity`: 符号の二義性は位相シフト光弾性で既知の問題である事と、一次の出典 2 本(DOI と出版社のページで書誌を確認)を書いた。
- `poc_real_walnut_cbct`: 説明の古い数字(25 枚の SIRT 0.0074 / OS-SART 0.0067、90° の TV 0.0110)を記録値(0.0056 / 0.0055、0.0107)に。
  縦ずれを無視しても再投影の残差に出ないのは、別の面(約 0.36 mm 離れた面)を再構成しているだけで作りの上で必ず起きる事として書き直し、
  該当の門を「健全性の確認」に改名。手元の実データで全部の章を走らせ直し、記録と処理時間を除いて一致。
- `poc_3d_sensor_modalities`: シミュレーションである事、ToF だけ画素 0.4 mm の距離カメラの設定(ほかは 0.05 mm)で方式の優劣ではない事、
  数字は full(画素 0.05 mm)の値で CI の縮小版では動く事を、出力と説明に。T-LESS の内側の雑音を 3 章に印字。
- `poc_equipment_selection_map`: 数字は full の予算の値で縮小版では数 µm〜10 µm 動く事、合成の試験・楽観側の閾値である事を出力と説明に。
- `poc_mixed_case_depalletizing`: 縮小版(CI)でも、調整に使っていない種 3〜5 で深度だけの主張を測り、見出しのカラーの主張は Blender の
  描画があれば測り、無ければ(CI)full の記録 `RECORDED_FULL` を読む門で確かめる(測り直しではないと印字する)。
- `poc_virtual_sem_kv_cd_bse`: モンテカルロの統計誤差(種を替えた幅)を出す。側壁 88 度の線幅の差は 0.86 ± 0.04 nm(種 8 本、8 本とも 1 kV が上)、
  80 度の「向きが逆」も 8 本とも逆で雑音ではなかった。表面の W の 1 kV は反射電子 +85 ± 10 %、SE +5 ± 1 %。

### MCP: PR #318 の独立レビューの指摘の直し(2026-11-15)

- ハンドル置き場のバイトの上限: 表(dict・list)の大きさを `len(repr(...))` で数えていて、repr が大きい配列を「...」で
  省くので、128 MB の配列の表が 271 バイトと数えられ、上限 128 MiB の置き場に 6 つ入れても追い出しが起きなかった
  (実際は 768 MB を持ったまま)。入れ子の中の配列を `nbytes` で数え、上限は**実際に持っているバイト**(同じ配列は
  1 回)で見る。pipeline の表とその欄の image のハンドルは同じ配列なので、二重には数えない。`fullseye_pipeline` の
  中間の上限も同じ数え方(`fullseye.mcp.handles.value_nbytes`)。
- 表のハンドルの名前: `json.dumps(..., default=repr)` でハッシュを作っていて、1000 要素を超える配列は repr で省かれ、
  真ん中だけが違う 2 つの表に同じハンドルが付いた(2 回目の読み出しで前の値が返った)。配列は dtype・形・バイト列ごと
  ハッシュに入れる。dict の鍵の順には依らない。**挙動が変わる点**: 表(配列でない値)のハンドルの文字列が変わる
  (ハンドルはサーバの 1 回の起動の間だけ使う物で、保存されない)。配列のハンドルは変わらない。
- `fullseye_apply`: 入力の無い台帳 op(`abbe_number`・`illumination_design` など)は `handle` を省ける(schema の
  `required` は `op` だけ)。以前は「arguments.handle は必須」で断られ、docs/MCP.md の「apply から呼べる」と合わなかった。
  画像を取る op で handle が無ければ、理由つきで断る(-32602)。
- 作業プロセスの読める場所: 親の `sys.path` を全部入れていた(`python -m fullseye.mcp` は cwd を `sys.path[0]` に置くので、
  ドライブの直下やホームで起動すると読み込みの制限が実質なくなった)。Python の本体・site-packages・fullseye の置き場所・作業
  フォルダだけにした。
- 作業プロセスの結果の大きさ: 親が `.npy` を全部読んでから画素の上限で断っていた。作業プロセスが結果の配列の要素の数
  (`mcp_stack_max_pixels`)とバイト(`mcp_pipeline_max_intermediate_bytes`)を数え、超えたら書き出さずに断る(段は
  `resource_limit`、`limit` = `output_limit`)。親も子の出力を読む前に `.npy` の見出しで数える。
- 日本語の検索: 評価の問い(検証の 23 回と、レビューが直しを見る前に書いた 10 問)・正解の型・採点の道具を repo に置いた
  (`tests/data/mcp_find_ops_eval_ja.json`・`tools/mcp_find_ops_eval.py`、門は `tests/test_mcp_review_fixes_2026_11_15.py`)。
  `--root` で別の木(origin/master など)を同じ問いで採点できる。2026-11-15 の数(上位 5 件に関係する op が入った問い /
  関係して MCP で走る op が入った問い): 検証の 23 問は master 2a6cefab26 で 14 / 5、この枝で 19 / 16。★23 問は全部、
  作者が語の表 `JA_TERMS` を合わせるのに見た問いで、独立な評価ではない。レビューの 10 問は master 9 / 5、この枝(px→mm を
  足す前)9 / 8、足した後 10 / 9。合わせていない 9 問では 9 / 5 → 9 / 8 で、関係する op が出る問いの数は変わらない
  (増えたのは MCP で走る op)。「ピクセル」「ミリメートル」の橋渡しの語を足し、「ピクセルをミリメートルに変換したい」で
  `pixel_to_world`・`mm_per_px_from_reference` が上位 5 件に出る(この 1 問は合わせるのに使った)。

### MCP: AI の役での検証の報告 2〜13 番と、判定 ok の意味の直し(2026-11-13)

- 失敗の本文: `fullseye_validate_pipeline` の不合格・`fullseye_pipeline` の型の誤り(-32602)・段の失敗の本文を、段番号・op・理由・直し方の 1 行ずつにした(以前は「error」の 1 語や、結果の JSON を 1 行に繋いだ物で、理由は structuredContent にしか無かった)。structuredContent は変えていない。
- 型の直し方の候補と plan の経路から、入力の中身を読まない op(`MCP_INPUT_INDEPENDENT.json`、採点が断る一覧と同じ)を外した。以前は image → region の候補が `hx_gen_empty_region` で、従うと `count_obj` = 0 が判定 ok で返った。
- 実行できない op の誤り文: 理由の 1 文と代わりの手(読む・Python から呼ぶ・同じ分類で MCP が走らせられる op)を付けた(上の節)。代わりの op は、名前の語を共有する物だけを並べる。`fullseye_apply` の「近い名前」に同じ名前を出さない。
- `fullseye_op_cards`: 上限(`budget_tokens`)で落とした名前も `missing`(`reason` = `budget_tokens` / `unknown_op`)と本文の先頭の 1 行に書く(以前は知らない名前だけで、上限で落ちた名前はどこにも出なかった)。`budget_tokens` を schema に足した(ハンドラは読むのに渡せなかった。minimal では隠す)。**挙動が変わる点**: カードの `executable` は MCP で走るか(OP_GRAPH の `verified_executable`)を表す。以前の意味(Python の関数として呼べるか)は `python_executable` に移した。`truncated` は上限で落とした名前があるか。
- `fullseye_find_ops`: `executable_only`(既定 false、minimal では隠す)を足した。**挙動が変わる点**: `proposals` の各行は `{kind, name, executable}` の参照だけにした(以前は ops / retry_ops / recipes の行を丸ごと写し、応答の約半分が重複だった)。件数と順番は変わらない。中身は `ops` / `recipes` を読む。
- tools/list: 段の `inputs`・`params`・`a` と `fullseye_plan` の `have`・`want`・`goal` に 1 行の説明を足し、英語だった 3 道具(`fullseye_op_cards`・`fullseye_validate_pipeline`・`fullseye_load_stack`)の説明を日本語に揃えた。minimal の予算(1,500 トークン)に収めるため、find_ops・pipeline・handle・型の説明を短くした(minimal 1,498 → 1,496、full 4,211 → 4,285 トークン)。
- 計測値に単位と意味: registry の計測 op の値に `meaning`(op の要約)・`unit`(要約から読める物だけ: px / count)・`measured`(`diameter_region` など 26 op は入力の領域の**最大の連結成分 1 つだけ**を測る。その時は成分の数も)を付け、本文にも書く。`pixel_to_world` の値に mm、`mm_per_px_from_reference` に mm/px。
- **挙動が変わる点**: `fullseye_catalog_coverage` の既定は件数だけ(`index_without_note` などの名前の一覧は `detail=true` の時だけ)。`index_source` / `notes_source` はホストの絶対パスでなく、パッケージ・リポジトリの中の相対の場所(例 `package:fullseye/data/OP_INDEX.json`)。
- 読み込みの境界: `fullseye_load_image` は見出し(PNG の IHDR・Pillow の遅延の open・npy の見出し)で画素数を先に見て、上限を超える画像を復号しない(以前は 20,000×20,000 を復号してから断った)。`fullseye_list_samples` は根の中のジャンクション・リンクの先(根の外)の名前を並べない。`path=NUL` などで -32603 にせず、根の外として断る(ホストのパスを出さない)。`fullseye_import_json` は NaN・Infinity(JSON の定数・封筒の中の数・配列の中の値)を断る。サーバが自分で作った一時フォルダは置き場が捨てられる時に消す。
- `fullseye_import_json`: `json`(文字列)の中の入れ子が深すぎる物(1 通の枠と同じ上限 64 段)を、読む前に数えて断る
  (2026-11-15。以前は py3.11 で約 1,000 段から RecursionError、py3.14 で 10 万段から Stack overflow になり、
  どちらも -32603 = 内部エラーで返った。サーバは落ちない)。
- `fullseye_score_pipeline`: 型の門まで(入力の縛り・引数・入力を読まない op・型の検査)で断った試行は採点の回数に数えない(`attempt_counted: false`)。走らせる前で真値に触れないため。出力の型の検査から先は従来どおり数える。
- 日本語の検索: 依頼の言い回し(「見つけたい」「測りたい」「どの〜が要るか」など)を検索語から外し、現場の日本語(照明・液面・瓶・ステレオ・視差・レンズ・サーモグラフィ …)を英語の術語へ橋渡しする表 `JA_TERMS` を足した(optics の要約は英語だけの物が多い)。橋渡しした片仮名の語は 2 文字の切れ端で引かない(「サーモグラフィ」が「ホモグラフィ」に当たっていた)。検証の find_ops 23 回で「上位 5 件に関係する op」14 → 19、「関係して MCP で実行できる op」5 → 16(A の前後を含む。関係するかは依頼ごとの名前の型で数えた。問いと採点は `tools/mcp_find_ops_eval.py` で再現できる。23 問は全部、語の表を合わせるのに見た問い。上の 2026-11-15 の節)。
- `fullseye_list_samples`: `sample_details`(何が写っているか・来歴・ライセンス・真値の有無)を足し、本文にも 1 行ずつ書く。`samples`(名前の一覧)は従来どおり。
- 判定 ok の意味: `fullseye_pipeline` の値の結果の本文に「判定 ok は出力の形(有限・空でない・定数でない)を見ただけで、値の正しさではない(利用者の画像に真値は無い)」と書き、`verdict_scope: "shape_only"` を付ける。明らかな異常には `cautions` と本文の「注意」: 長さが画像の対角の 9 割以上(物でなく画像全体・枠を測った疑い)、入力の中身を読まない op の段。
- docs/MCP.md と README: 公式の `mcp` Python クライアントで initialize → tools/list → tools/call が通る例(確かめた物そのまま)と、`stdio_client` がサーバに最小限の環境変数しか渡さない事(`FULLSEYE_MCP_ROOT` は `env=` に書く)、MCP から実行できる op の数(2,456 / 3,842)・実行できない op の扱い・判定 ok の意味を書いた。

### MCP: 光学・照明・合成の入口などの台帳 op を MCP から実行できるようにした(2026-11-13)

AI の役で MCP を使った検証(2026-11-13)で、optics の op は MCP から 1 つも実行できなかった(照明の 17 op は全部
「not executable in MCP; call from Python」)。台帳 op を、MCP のサーバと別の作業プロセス(`fullseye/mcp/opworker.py`)で、
時間とメモリの上限つきで走らせる経路を `fullseye_pipeline` と `fullseye_apply` に足した。新しい道具は無い。

- MCP から実行できる op: 956 → 2,456(全 3,842 edge のうち。増えた 1,500 は隔離して走る台帳 op)。optics の 506 op は
  0 → 305。照明の 17 op、レンズ・センサの選定(`lens_spec`・`sensor_spec`・`depth_of_field`・`mtf50` など)、合成の入口
  (`bottle_image`)、px→mm(`pixel_to_world`)、ステレオ(`binocular_disparity_ms`)が道具だけで呼べる。
- 載せる op は実測で決める(`tools/mcp_isolated_probe.py` → `docs/mcp_isolated_ops.json`): ファイル・URL・関数の引数を
  取らず、見本の入力で作業プロセスの中で 5 秒・1 GiB 以内に走り、宣言の型の有限の値を返し、道具の経路
  (`--verify-mcp`)も通った物だけ。載せなかった 1,151 op は理由の符号つき(見本で動かない 897、ファイル等の引数 163 など)。
- 上限: 1 回の実行は `mcp_op_time_limit_s`(既定 30 秒)と `mcp_op_memory_limit_bytes`(既定 2 GiB、作業プロセスの
  メモリの増分)。超えたら作業プロセスを止め、段は `resource_limit` で失敗する(黙って長く走らせない)。
  作業プロセスは audit hook で、作業用の一時フォルダの外への書き込み・Python と fullseye の外の読み込み・
  ソケット・子プロセスを断る。値の受け渡しは JSON の木と数値配列だけ(pickle を使わない)。
- 引数: 台帳の仕様(数・整数・真偽・選択肢・短い名前)で検査し、合わない値は 1 段も走らせずに断る(丸めない)。
  文字列の引数はパスの区切り・ドライブ名・`..` を書けない。`device` は `cpu` だけ(GPU のメモリは上限で縛れない)。
  `{"profile": …}` で書いた引数も、引いた値を同じ仕様で検査する(検証と、作業プロセスへ渡す直前の両方。2026-11-15:
  直に書いた値だけを検査していて、数の引数に文字列の profile を渡すと検証を通り、op が自分で断るまで走った)。
- optional の依存(正直な内訳、2026-11-15 に wheel だけを入れた venv で実測): 2,456 は optional の依存を入れた環境での数。
  素の `pip install fullseye`(numpy と scipy だけ)では、隔離して走る 1,500 op のうち 1,478 が見本のとおりに走り、
  22 は依存が無いので失敗した段で断る(scikit-image 15・Pillow 6・zxing-cpp 1。Pillow の 3 つ = `carla_scene_synthetic`・
  `carla_scene_world`・`lead_truth_depth` は誤り文が依存の名前を言わない)。registry の側は数えていない。
- 配布物の側の門(`tests/test_mcp_wheel.py`、CI の core)に、wheel を入れた venv から台帳 op(`illumination_design`・
  `lens_spec`)が作業プロセスで走る事と、`fullseye_catalog_coverage` の既定(件数だけ・相対の出どころ)を足した。
- 結果: 表・数は上限つきの要約と単位(鍵の名前の `_mm`・`_deg` など)、op の 1 行の意味、使った引数の単位を返す。
  表の中の 2-D 配列は `image` のハンドルになり、次の pipeline に渡せる。複素数は `re` / `im` に分ける。
  配列を返す op(`lighting_sweep` の角度とコントラストの組など)は、本文に op の意味・型・形・値の範囲と、128 要素までなら
  値、応答の後も残る handle を書く(2026-11-15。以前は本文が「判定=ok value=None」だけで、値は structuredContent にしか
  無かった)。途中に表を返す台帳 op がある pipeline でも、最後の値と判定の範囲を本文に書く(以前は落ちた)。
- 実行できない op の誤り文(`fullseye_validate_pipeline` / `fullseye_pipeline` / `fullseye_apply` / find_ops の骨格)に、
  理由の 1 文と、代わりの手(`fullseye_op_help` で読む・Python からの呼び方・同じ分類で MCP が走らせられる op)を付けた。
  `fullseye_apply` の「近い名前」に同じ名前を出さない。

挙動が変わる点(後方互換):

- `fullseye_pipeline` の `required` から `handle` を外した(入力の無い op だけの pipeline のため)。handle を渡す
  従来の要求はそのまま通る(受ける要求を広げるだけ)。
- OP_GRAPH の `verified_executable` が真の edge に、`executor.isolation = "worker"` の物(台帳 op)が加わった。
  同じプロセスで走る Python の op の集合(11 op)は変わらない。
- `MCP_INPUT_INDEPENDENT.json` は、隔離の op の判定を実測の台帳から読む(regen_all の中で 1,500 op を 7 回ずつ走らせない)。
- レシピの `runner = "mcp"` が 89 → 132(台帳 op を含むレシピが MCP で走るようになった)。

### 追加 — PoC「置かれたタオルの角・辺・折り線を古典の画像処理で見つける」(収蔵 2026.317)

- `examples/poc_cloth_towel_corners_synth.py`: 0〜2 回折ったタオルを**自前の幾何で描き**(MuJoCo の布は台を貫通して不採用)、`gaussian` / `otsu` / `fill_up` / `sk_find_contours` / `xg_gen_polygons` と辺の直線の交点で隅・辺を出す。真値は描画側(隅の高さで投影)。データは自作の合成で、新 op なし。
- 基準線: Harris のみ・凸包の頂点のみ・重心から最遠の 4 点・最小外接長方形。誤差の中央値(種 20 本 x 4 折り方): 提案(色度)1.08 mm・最小外接長方形 1.14 mm・提案(RGB)1.55 mm・Harris 3.62 mm・凸包 4.16 mm。
- 所見(限界): 長方形の前提が使える範囲では単純な最小外接長方形が提案(RGB)に勝つ。再現率 0.9 に届く最低の ΔE は RGB の方法 46・色度の方法 32・Harris 57。しわでは 2〜3 mm で 0.9 を割る(提案(RGB)と Harris は 2 mm)。つかむ隅の順位は描いた裾の縫い目だけが手がかり(0.917、縫い目なしで 0.267。種の組 10 組を合わせると 0.348)。
- 門 179 本(帯は種の組 8 つで測り、決定に使わない 2 組で通ることを確認)。登録: examples2d・exhibit_numbers(2026.317)・poc_captions・view2026 exhibits・tests/test_poc_cloth_towel_corners_synth.py。

### 文書 — ViEW2026 の本ページ(docs/view2026、パッケージの中身は変わらない)

- 本ページは 8 言語とも同じ目玉 20 本を同じ順で出す(残りは各言語の `more.md`)。目玉の X 線 CT は `poc_real_walnut_cbct` の 1 本だけで、`poc_ct_casting_sparse_views` の代わりに `poc_itof_multifreq` を入れた。
- 作者と独立の 2 回のレビュー(前半・後半 10 本ずつ)を受けて、題・lead を PoC 自身の注意書きと食い違わない文にした。数の範囲(RGB-D の 0.45〜0.82、実写の地の 2.03〜3.47 倍、AI の採点の 60 回中 5 回)は題に、数字がどの実行(full / CI の縮小 / 手元の記録値)から来たかは 20 本すべての「数字の出どころ」の 1 文に書いた(台帳 `poc_captions.json` のキャプションの末尾。展示館の記事の生成物にも同じ文が入る)。
- 展示のタイル(画像)の左下に真値の種類(自作合成・実データ・公表値・実写の地)の印を重ねる。
- ja/en 以外の 6 言語: 目玉の題と説明は英語で出し、その節の頭に「この節の題と説明は英語」の断りを置く(本ページと、おまけページの詳細の節)。訳は ja/en だけの方針。
- サーモグラフィの「触って見る」とビューア・おまけページの数字を、論文・ポスターと同じ「小さい欠陥 8 個の最悪値 +612 % → −14 %」にした(+627 % は深さの表の全コマの値で、定義の違いを注記)。

## 1.1.1 — 2026-11-13

1.1.1。1.1.0 の後の直しをまとめた patch 版(`CONTRIBUTING.md` の「直しは溜めずに、短い間隔の patch で出す」)。op の追加・削除・改名はなく、索引の op 数は 1.1.0 と同じ 3,838(うち型付き台帳 2,874)。

- 1.1.0 に無かった入口: `fullseye setup`(環境の確認・スタートメニューのショートカット・後始末の `fullseye setup --uninstall`)。下の「インストール体験」の節は、この入口を 5 回の見直し(独立レビューと PR の CI)で直した記録で、どれも 1.1.0 には含まれていない。
- 入力の受け付け方が変わる所(各節の「挙動が変わる点」に実測つきで書いてある): DOCTYPE / ENTITY を含む XML、大きさ・要素数・深さの上限を超える XML は `UnsafeXMLError` で断る(`read_3mf` / `osm_parse` は 1.1.0 の無制限から 512 MiB・1,000 万要素の上限つきになり、`safe_xml.xml_limits` で外せる)。パイプラインのファイルは、版の印が整数の 1 でないものとグラフのファイルを断る。外部コマンド(7-Zip・C コンパイラ・PowerShell)は作業フォルダから拾わない。正常な文書の読み結果と、op の索引は変えていない。
- Studio: 画像欄の収まり・初回のレイアウトと言語・op の一覧の行間・検索結果の行・つまみの表示(「未使用」と出していた 8 本が実は効いていた)などの直し。
- MCP サーバの stdio: 改行区切りの JSON(MCP の stdio の決まり。Claude Code・Claude Desktop・公式の Python SDK が使う形)に応えるようにした。1.1.0 までは Content-Length 枠しか読まず、公式のクライアントの `initialize` が時間切れになっていた(`claude mcp add fullseye -- python -m fullseye.mcp` で繋がらない)。相手が使った枠で返すので、従来の Content-Length 枠のクライアントもそのまま動く。あわせて、深い入れ子の JSON 1 通でサーバが落ちる件と、本文が `null` の 1 通で黙って終了する件を直した(それぞれ -32700 と -32600 を返して続ける)。公式のクライアントでの接続を試験に足した。
- Studio の検索: 1 位が、この環境に無い op(optional backend が未導入。例: kornia が無い時の `xkor_bilateral`)の時、Enter が何も入れずに黙っていた。入れられる最初の行を入れ、無い op を自分で選んだ時は理由を表示する(master の定時 CI の py3.12 / py3.14 で見つかった)。
- Studio: 「最近開いた画像」が 1 件だけの時、設定の読み戻しが文字列を返すと、パスが 1 文字ずつの項目になっていた。2 入力の op(`abs_diff_image` など)を段に入れようとした時は、入らない理由(2 つ以上の入力を取る)を表示する(初回の体験の点検で見つかった)。
- MCP サーバ: 入れ子の深すぎる 1 通を断る判定が Python の版に依存していた(`json.loads` の RecursionError を受ける形。Python 3.14 は 10 万段の入れ子でも RecursionError を出さずに読むので、同じ 1 通が 3.11 では -32700、3.14 では -32602 になった —— master の CI の py3.14 で発覚)。読む前に入れ子の深さを数え、64 段(`MAX_JSON_DEPTH`)を超える本文はどの版でも -32700 で断る。文字列の中の括弧は数えない。
- 配布物(wheel)から入れると、MCP の `fullseye_find_ops` / `fullseye_plan` が毎回 -32603 で落ちていた(`fullseye/data/TUNING_CARDS.json` が package-data の列挙に無く、1.1.0 の wheel にも無かった)。足した上で、`tools/ci_wheel_check.py --package-data` が git で追跡している `fullseye/` の .py 以外の全部と、組んだ wheel の中身を突き合わせる(CI の `Wheel completeness` の段。列挙ではなくファイルの側から数える)。列挙にあったがどこにも無い 3 つの名前(`data/OP_DEVICE.json`・`data/OP_SORTS.json`・`data/OP_PATTERNS.json`)は外した。
- README の勧める `pip install "fullseye[gui]"` で Pillow が入らず、Studio の「最初の 3 手」の 1 手目(見本の画像を開く)が失敗していた。`gui` の extra に `Pillow>=13.0`(`pil` と同じ下限)を足した。op の外で依存が無い時のダイアログの原因の文の主語が「?」だった(`? needs the optional package Pillow`)のも直した。
- 日本語の Windows で `fullseye` の出力をパイプやファイルへ回すと、cp932 に無い字(「—」など)で `UnicodeEncodeError`(終了コード 1)になっていた(`fullseye --help > h.txt`・`fullseye has <無い名前>`・`fullseye samples list`)。符号化は変えずに、書けない字だけを置き換える(端末での見た目は変わらない)。
- `python -m fullseye.mcp --help` が使い方を出さずに stdio サーバとして入力を待っていた(端末で打つと黙って止まる)。`-h` / `--help` は使い方を出して 0、知らない引数は使い方と理由を出して 2。
- `pip install fullseye` だけ(cv2 無し)で `fullseye apply` / `pipeline` が `No module named 'cv2'` の traceback で落ちていた(`[pil]` を入れても同じ)。cv2 が無ければ Pillow で読み書きし、どちらも無ければ入れる extra(`fullseye[opencv]` か `fullseye[pil]`)を 1 行で言って終了コード 1(`run` / `synth` も同じ)。
- `.test_durations` を master の CI の実測(run 43348040276 の `test-durations-merged`)で更新した(PR の片で鮮度の門の 95 % を割っていた: 3264/3503 = 93.2 %)。

### 直し — インストール体験(setup / ショートカット / アンインストール): 独立レビュー(2026-11-12)1 回目の 16 件と 2 回目の 11 件

- **扱いの内訳**: 1 回目の指摘は、番号 1〜16 を直し、番号の外に挙げた既知の制約 3 件(下の 3 行)は直していない(未確認のため)。2 回目の指摘 11 件(下の「2 回目」)は全部この節で直した。
### Studio のプロジェクト(フォルダ)とファイルのツリー(第 2 便)

- プロジェクト = フォルダそのもの。新しいパネル『プロジェクト』(左側のドック、既定は隠す)にフォルダを木で出す。配置・開いていたフォルダ・木の開閉は Studio の設定側にフォルダのパスをキーに持ち、フォルダの中には何も書かない。消えたフォルダは黙って空の状態に戻して 1 行で知らせる。実装は新しい `studio_project.py`(上半分は Qt なし: 種類の判定・標準の並びの表・フォルダの外へ出るパスの拒否・リンクの判定・新しいプロジェクト・食い違いの検出)。
- ファイルの種類は中身で決める(画像 / パイプライン / Python / パラメータ・定義 / その他)。JSON は先頭 64 KB だけ読み `fullseye_kind`(無ければ今の保存形式の形)で判定、YAML・TOML・XML は読み込まず拡張子で決める。ダブルクリックの行き先は種類ごとに 1 つ(画像 = 入力画像、パイプライン = 既存の開く経路(未保存なら確認)、Python = 案内だけで import も実行もしない、定義 = 読み取り専用のテキスト窓)。
- 標準の並び images / pipelines / programs / params / results を `studio_project.STANDARD_FOLDERS` の 1 つの表で決める(Studio の外からも import できる)。『新しいプロジェクト…』で 5 つを作り、既存のファイルは上書きしない。保存・開くの初期位置は種類で決まり(pipelines/・images/・results/)、無ければ聞いてから作る。中身の種類と置き場所が食い違うファイルには印(⚠)を付け、右クリックの『pipelines/ へ移す』で移す(プロジェクトの中だけ、同名があれば止める)。標準でない並びのフォルダもそのまま開ける。
- 木の上に名前の絞り込みと種類の絞り込み。右クリック(開く / 並べて比べる / 新規 / 名前の変更 / エクスプローラーで表示 / パスのコピー)。削除は無い。シンボリックリンク・ジャンクションは木に出すが辿らない。名前の変更・新規はプロジェクトの外へ出る名前(`..`・絶対パス)を理由を言って断る。窓の題にプロジェクト名。入口: File メニュー(フォルダを開く…・新しいプロジェクト…・最近のフォルダ)・コマンドパレット(日本語と英語の語)・表示メニューのパネル一覧・パネルを探す・Ctrl+Shift+J・パネルへのフォルダのドロップ。

### Studio の IDE としての使いやすさ(第 1 便)

- Program 欄のホバーヘルプ: op 名の上にカーソルを置くと、補完 popup と同じシグネチャ文とその行のつまみの実単位(blur σ=… px)を出す。op 名でない語では出さない(候補 1)。
- 補完の順位: 完全一致 → 前方一致(短い名前が先)→ その他。`gaus` で gaussian が先頭になる。Tab で確定する挙動は変えない(B-9)。
- Program の構文エラー(未知の op・数でない引数・閉じていない for/if など)を Problems に『line N: …』で出し、該当行に波線とガターの赤印を付ける。Problems の行を押すとその行へカーソルが移る。直すと印も消える(候補 2・B-1)。
- 未知の op に『もしかして』(綴りの近い op 名を 3 件まで)をエラー文へ足す(候補 8)。
- 段の型違いが Problems に同じ内容で 2 行出ていたのを、静的な検査の 1 行にした(B-2)。
- Program 欄の中の検索と置換: Ctrl+F(検索)/ Ctrl+H(置換つき)で欄の下に検索帯が出る。Enter / F3 で次、Shift+F3 で前(末尾から先頭へ戻る)、Esc で閉じる、大文字小文字の区別の切り替え、全置換は 1 回の Undo で戻る。Program 欄にフォーカスが無い時の Ctrl+F は従来どおり op の検索欄へ(候補 3・B-4)。
- Program 欄で Ctrl+/ により選んだ行(選びが無ければカーソルの行)の行コメント `* ` を付け外す。全部がコメントなら外し、1 行でも違えば全部に付ける。空行は触らない。1 回の Undo で戻る(候補 4)。
- Program 欄でカーソル下の op のヘルプを Shift+F1 で開く(op 名でない語では開かず、状態行に 1 行)。F1 は従来どおりキー一覧のまま(候補 5・B-10)。
- Program 欄で Ctrl+ホイール / Ctrl++ / Ctrl+- により文字サイズを 1pt ずつ変える(6〜32、設定 `ui/mono_font_pt` に保存して再起動後も保つ。行番号の欄も追従)(候補 12)。
- Variables パネルを閉じたまま実行しても、開いた時にキャッシュから最新の型・サムネに作り直す(『? · control』が残らない)(候補 6・B-3)。
- 日本語固定だった画素値の読み出し(値 / 表示 / レンジ)、段の行の『未計算 / not computed』の併記、状態行の `Run: done / Result: …` を言語の切り替えに追従させた(英語は英語だけ、6 言語を i18n.json の strings へ。pending_translation は増やしていない)。状態行は言語を切り替えると新しい言語で出し直す(B-5・B-7)。
- Program で選んだ行だけを実行(Run メニューの『選んだ行だけ実行』= Ctrl+Alt+Return、Program で行を選んだ状態の Ctrl+Return も同じ。選びが無い Ctrl+Return は従来どおり Run all)。前の段はキャッシュから取り、選んだ行より後ろの段は計算しない。状態行に『ran line N』(候補 10)。
- ROI を決めると、Inspector に `roi: 100x100` とその範囲だけの min / max / mean / std を足す(解除で消える)。これまで Inspector は ROI を無視して全画像の値のままだった(候補 7・B-6)。
- 第 1 便の機能の入口をそろえた: Program 内の検索 / 置換 / 次 / 前、行コメント、op ヘルプ、文字サイズ、選んだ行の実行を、メニュー(編集・表示・ヘルプ・実行)・コマンドパレット(日本語と英語の語・別名 `PALETTE_WORDS`)・キー(Program 欄にフォーカスがある時だけ)から同じ名前で辿れる。

### 直し — インストール体験(setup / ショートカット / アンインストール): 独立レビュー(2026-11-12)の 16 件

- 台帳の中身を**許可制**で検証してから消す(`shortcuts.check_ledger_item`): file は setup が作る名前(`Fullseye Studio.lnk` / `fullseye.ico` / `fullseye-uninstall.cmd` / `fullseye-studio.desktop` / png)と置き場(スタートメニューの `Fullseye`・デスクトップ・setup フォルダ・Linux の applications / icons)、dir_if_empty は setup が作ったフォルダ、regkey は `Uninstall\Fullseye` の完全一致、claude_skill は `default_target()` の直下か `fullseye-rag` が置く目印(`.fullseye-installed`)がある物だけ。許可外は消さず「台帳にあるが消さなかったもの」として理由つきで出す(終了コード 1)。書き換えた台帳(`thesis.docx`)や `FULLSEYE_LEDGER` の差し替えで任意のファイルが消えた事故を止めた。試験用キー `Software\fullseyetest\` は本番コードから外し、テストが引数 `allow_keys` で渡す。
- 台帳の各項目に作った環境(`sys.prefix`)を記録し、別の環境が作った物は `--yes` でも残して警告(venv A で登録 → B で登録 → A から uninstall で B のショートカットが消えていた)。
- 壊れた台帳(`{not json`・`{"entries":{}}`・`[1,2]`)は警告して「台帳なし」の既知の場所の検出に倒す(`--dry-run` でも例外で落ちていた)。`--remove-shortcuts` は台帳に無いデスクトップの同名 `.lnk` を消さず、レジストリだけ消した時も「nothing to remove」と言わない。
- PowerShell を `%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe` の絶対パスで呼ぶ(Python 3.11 の `shutil.which` は作業フォルダを先に引き、置かれた `powershell.bat` が走った)。`.lnk` と `fullseye setup` の起動は `-P -m studio`・作業フォルダ = setup フォルダ(ホームの `studio.py` を先に読んでいた)。デスクトップは `SHGetKnownFolderPath`(OneDrive の下でも本物の場所)。`APPDATA` / `LOCALAPPDATA` が相対パスなら拒否。
- アンインストール: pip の段は、この Python に pip があり、`importlib.metadata` が指す fullseye が動いている物と同じ場所のときだけ(uv の venv では `uv pip uninstall` を案内して終了コード 3、checkout 実行で別の fullseye を消さない)。別プロセスの起動は `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB`(Job が許さなければ外して再試行。`CREATE_NO_WINDOW` は併用すると無視されるので付けない)。
- 「アプリと機能」の `UninstallString` を、setup フォルダの `fullseye-uninstall.cmd`(Python に頼らない後始末スクリプト)にした。Python と `fullseye/uninstall.py` が在れば `python -I uninstall.py --uninstall --pause`(パッケージ本体を import しないので scipy が壊れた環境でも動く)、無ければ(venv を消した後)`.lnk`・アイコン・台帳・Uninstall キー・自分自身だけを固定の名前で消す。「python.exe は在るが起動できない」(venv の元の Python を消した = `pyvenv.cfg` の home が無い、rc 103)場合も、`python -I -c 0` で起動を確かめて同じ後始末へ進む(2 回目の指摘 1。確かめるまでは、この場合に「アプリと機能」から永久に消せなかった)。
- 登録の途中で失敗しても、コピー済みのアイコンなど作った物は作った直後に台帳へ載る。Linux の `.desktop` の `Exec` で `%` `"` `$` `` ` `` `\` を仕様どおり逃がす。
- テスト: `tests/conftest.py` がセッション全体で `FULLSEYE_LEDGER` を一時ファイルへ向け(`fullseye-rag` が本物の台帳に書いていた)、終了時に空の `HKCU\Software\FullseyeTest` を残さない。`_reg_delete_tree` と Uninstall キーの削除を実レジストリ(試験用キー)で通すテスト、`.lnk` の読み戻し、venv を消した状態の後始末スクリプトの実走を追加(`tests/test_installer_review_2026_11_12.py`)。これらは **Windows だけの試験**(他の OS では skip)で、ubuntu の CI では走らない。2 回目の対応で CI に `windows-latest` の job `windows-installer` を足し、この 2 ファイルだけをそこで実際に走らせる。`tools/ci_wheel_check.py` に「wheel に `studio_assets/fullseye.ico` と `fullseye_256.png` が入っている」を追加。
- **2 回目の指摘**: (1) 上のとおり、起動できない python のときも後始末へ。(2) 壊れた台帳で「台帳なし」に倒したとき、既知の場所に setup フォルダの `fullseye.ico`・`fullseye-uninstall.cmd`・`Uninstall\Fullseye` キー(完全一致)を足した(固定の名前だけ。`.cmd` がキーを消せずに残り続けない)。(3) Python 3.11 の `is_symlink()` はジャンクションで False なので、`st_file_attributes` の再解析ポイントで判定し、ジャンクションの `fullseye-ops` は `os.rmdir` でリンクだけ外す(指す先は消さない。`fullseye-rag --uninstall` も落ちない)。(4) 空でない `dir_if_empty` を「[消したもの]」と言わず「[残したもの]」へ。走行中の後始末スクリプトとそれが入る setup フォルダは別枠「この画面が閉じた直後に消すもの」に出す。(5) Claude Code の skill は「作ったもの」の y とは別の問いにし、手で編集していれば既定では残す(`--yes` でも)。編集済みの判定は、`SKILL.md` が原本と違う・原本に無いファイルがある(`my_notes.md` など)・原本が見つからず判定できない、のどれかなら編集済み(判定できないときは残す・確認に倒す)。(6) `-I` の単独実行がユーザー site(`pip install --user`)を外す問題: ユーザー site も探し、「別の場所」と「pip で入っていない」の文を分けた。(7) setup フォルダのパスに、定義済みの `%NAME%`(や `%CD%`)があれば登録時に理由を出して拒否(cmd.exe が展開して .cmd の起動が失敗するため)。(8) 終了コードの意味を表にして docstring と README に書き、`fullseye setup` は選んだ段が失敗すれば 1 を返す(これまで常に 0)。pip の段を出せず fullseye 本体が残るときだけ 3。(9) CI に `windows-latest` の job を追加。(10) この節の書き方を、上の直しに合わせて訂正。(11) MCP の物理パラメータの choice の写像を `param_specs.display_to_knob` 経由にした(等幅でない choice でも狂わない。既存の choice の値は変わらない)。
- **3 回目の独立レビュー(インストーラ側)**: (1)【High】`test_R2` が、環境変数を一時フォルダへ向けても `shortcuts.windows_dirs()` がデスクトップだけ `SHGetKnownFolderPath` で**本物**を引き、`registry=True` 既定で本物の `Uninstall\Fullseye` も計画に入るため、台帳が壊れた状態の `--yes` で利用者の本物のデスクトップの `Fullseye Studio.lnk` と「アプリと機能」の登録を消しうる穴だった(開発機で実際にデスクトップの `Fullseye Studio.lnk` が消えた)。直し: (a) 試験の包みが `dirs` / `env` / `registry=False` を一時フォルダに固定して渡す。(b) 別プロセスで uninstall を走らせる試験(R2)は、包み自身が `collect` を取って JSON に書き(外が 1 件でもあれば何も消さず非ゼロで終わる)、試験がそれを読んで「一時フォルダの外・自分以外のキーが 0 件、自分の物が入っている」を確かめてから消す 2 段目へ進む(`--wrap-plan-only` → `verify_plan_file`。包みが一覧を書かない変異は落ちる)。`.cmd` の実走(R1・12_13 など)は、実行するそのファイルの `del` / `rmdir` / `reg delete` の対象を先に確かめる(`guard_script`)。(c) `tests/conftest.py` に、試験群の前後で本物のデスクトップ・スタートメニュー・HKCU の Uninstall・setup フォルダの一覧を取って**差があれば失敗**させる見張り(Windows だけ)と、インストーラの試験の間は `UNINSTALL_KEY` を試験用の名前に差し替える fixture を追加。全試験の全数調査は上記 3 ファイルの `uninstall.main` / `shortcuts.remove` / `install` / `rag_setup.main` / `run_cli` の呼び出しを 1 つずつ確認(別プロセスの `fullseye setup --uninstall` は `--dry-run` か非端末で、何も消さない)。(d) 出荷コード: 後始末は消す前に必ず一覧を出し、さらに**名前と置き場だけで消さず、中身で Fullseye の物と確かめる**(`.lnk` は指す先の引数が `-m studio` か install.ps1 の `studio.py`、`.cmd` は先頭の印、`.ico` / `.png` は画像の印、`.desktop` は Name と `-m studio`、Uninstall キーは DisplayName と UninstallString)。確かめられない物は消さず「消さなかったもの」に出す(`shortcuts.verify_fullseye_item`。`--remove-shortcuts` も同じ)。(2)【Medium】`.cmd` の起動確認 `if errorlevel 1` は負の終了コード(DLL が無いときの 0xC0000135)を見逃すので、終了コードが 0 かどうかで分岐する `|| goto fallback` / `&& exit /b` に直した(`.cmd` の中に `errorlevel` の判定は残っていない)。(3)【Medium】`skill_edited` は、原本が見つからないときに「編集していない」と答えて `--yes` で手編集の skill を消していたのを、判定できなければ編集済み扱い(残す)に直し、原本に無いファイルがあれば編集済みとした。(4) `pip uninstall` の段を起動できなかったときも終了コード 3(表どおり)。CI の `windows-installer` に `timeout-minutes: 15`。
- **4 回目(PR の CI で出た分)**: (1) 英語の Windows で日本語のユーザー名(その逆も)だと、スタートメニューのショートカットが作れなかった(`Unable to save shortcut ... ????`)。PowerShell まで文字は無傷で届いており、壊していたのは `WScript.Shell` の ShortcutLink が文字列を**システムの ANSI コードページ**で持つことだった(コードページに無い文字が `?` になる)。`.lnk` の読み書きを `IShellLinkW` + `IPersistFile`(Unicode の COM)の ctypes 直呼びに替え、PowerShell も Add-Type も要らない形にした(COM が使えない環境のためだけに従来の PowerShell 経路を残す)。`.cmd` は UTF-8 + `chcp 65001` で、コードページに無い文字のパスでも動くことを実走で確認(タイ語・ヘブライ語・韓国語・日本語・記号入りのパス)。(2) Linux で落ちていた: 台帳に `regkey` の行があると `winreg` を import して落ちた(`regkey_exists` / `unregister_uninstall_entry` が非 Windows で安全に振る舞う)。試験は Windows だけの物に skip の印を付け、Linux でも確かめられる部分(内容の確かめ・台帳の壊れ方・`.desktop` の Unicode・レジストリ行の扱い)を別の試験として残した。(3) 空を通す表明の台帳: `assert any(...)` / `for` の前に件数の確認を置いた(台帳の数は増やしていない)。(4) `test_public_reachability` の台帳の数(1084)は 1.1.1 の側に合わせた。
- **5 回目**: (1) 上の (b) のとおり、R2 は別プロセスの包みが取った一覧を確かめる形にした。(2) `remove_item` の中の内容確認(二重の確かめ)を落とす試験、conftest の前後比較で「本物の setup フォルダが空で新しく作られた」を検出する区別(無い / 空)、COM の `CoInitializeEx` に対する `CoUninitialize`(S_OK・S_FALSE は対にし、`RPC_E_CHANGED_MODE` は対にしない)と、`__enter__` の途中で `QueryInterface` が失敗したときの ShellLink の Release 漏れを直した(試験あり)。(3) Studio: 行の高さの試験は QSS の `height` 指定そのものと(使える Qt では)windows11 様式での実測を見る。初回起動の言語の判断を `studio._startup_language` に切り出し、offscreen でも試験できる形にした(`build_window` はそれを呼ぶだけ)。英語以外に決まった言語は設定に書き込まれるので、後で OS の言語を変えても追従しない(英語のときは書き込まないので追従する)。
- **Studio の定番の欄(同じ回の確認)**: `STAPLE_EXCLUDE_EN` / `STAPLE_EXCLUDE_JA` の上のコメントが入れ替わっていたのを直した。単独の「鏡」「左右」「上下」「ラベル」で定番が出なくなったのは、2 回目のレビュー(f54982b9f9)で部分一致の誤爆(顕微鏡・上下限・ラベル文字列)を避けるために**意図して**語を狭めた結果で、戻さない(試験に固定)。英語の語のうち op 名と同じ 5 つ(`equalize` / `invert` / `skeleton` / `thinning` / `difference`)が単独では定番を出さないのは「op 名そのものを打った人には定番を出さない」決まりの結果で、そのまま(試験に明記)。
- **既知の制約**(直していません・未確認): Store 版 Python(MSIX)では `%APPDATA%` / `%LOCALAPPDATA%` への書き込みが私的な領域に振り替えられ、登録が見えない可能性。
- **既知の制約**(直していません・未確認): conda の `pythonw.exe` を環境を有効にせず起動すると DLL が見つからないことがある。
- **既知の制約**(直していません・未確認): `.lnk` に AppUserModelID を書いていないので、タスクバーのピン留めとの結びつきは未確認。

### 直し — Studio の画像欄と表示(操作動画の試し撮りで見つかった物。次の patch 版 1.1.1 に入れる)

- 画像が画像欄に収まらず、下が切れた。画像欄(`ImageView`)の最小サイズが 380x380 で、初回の欄(論理 1280x673 の窓で高さ 283px)より大きく、「窓に合わせる」を押しても欄からはみ出す大きさに合わせていた。最小サイズを 200x140 に下げ、「窓に合わせた」状態のまま窓や欄の大きさが変わったときは新しい欄の実寸で合わせ直す(利用者が拡大した後は動かさない)。起動直後のデモ画像も、レイアウト確定前の大きさで合わせた倍率のまま残らない。
- 初回(設定が空)のレイアウト: 画像欄が縦の約 60%(従来は約 49%、コード欄が大きかった)、右の列は幅 420px 以内。保存済みのレイアウトがある起動では触らない(P-01 の復元はそのまま)。
- `+` で op を足した直後に、処理手順の欄が「未計算 / not computed」のままだった(実行ボタンを押すと追いつく)のを、画像と同じ結果の要約に直した。つまみのドラッグ中も 100ms ごとに段の欄を追従させる。worker で走らせた後に設定を変えると、画像は「いまの設定の結果」になるのに状態バーが「表示中の結果: 世代 N」と言い続けたのを、世代を言わず、「変更前の設定による結果」の帯も出さない形にした(もう一度走らせると世代が戻る)。
- 右パネルの幅が中身で変わらない。op を選ぶと約 190px 広がって画像が左へ寄り、つまみを動かし始めるとコード欄が 12px 縮んでいた。つまみの入力欄(typed)が spec の種類で 0〜110px と変わり、隠れると幅ゼロになっていたため。常に同じ幅を取り、op の a / b は 2 行に並べた。
- 日本語モードに残っていた英語を訳した(コンボの先頭項目・「問題はありません」・段の欄の「未計算」の併記・つまみの名前と説明・コード欄の初期コメント)。英語モードの文言は変えていない。日本語だけの行を `pending_translation` に 84 本足した(211 → 295)(他言語は未訳のまま英語を出す)。op 固有の説明文(`impl: ndimage…`、HALCON の英文)と、docstring から自動で作ったつまみの名前は、この版では訳していない。
- op の一覧が 1280x673 で 2 行しか見えなかったのを 6 行以上に(一覧の下の空きは署名欄の最小高さ 92px だった)。カテゴリと検索を 1 行にし、署名欄から実装の式(`impl:` の行。全文はツールチップ)を外し、案内文(サンプル・注記・追加の説明)は一覧に譲ってツールチップへ。「選んだ段・つまみ」の説明欄は折り返しの行数に高さが追従し、`impl:` の 2 行目が切れない(日本語では「実装:」)。
- 設定を変えた後も、直前に完了した結果へ行く導線(帯と「その結果を見る」)を残す(画像は今の設定の結果のまま、状態バーは世代を言わない)。完了した結果と設定が同じなら出さない。
- 「最初の 3 手」の帯を 1 行(高さ 36px 前後。従来は英語で 2 行・オフスクリーンの幅広フォントで 110px)に。閉じるボタンと既読の保存は変えていない。
- 入門の語で定番の op が先頭に出る(使い勝手の点検 P-09)。「二値化」の先頭が `hx_close_edges`、「回転」が `rope_rotate`、「ラベリング」が `polar_unwrap` だった(検索は説明文の語の重みで並べるので、基本の op が埋もれる)。`studio_search.search_grouped` が別の欄 `staples`(27 組の語 → 定番の op、最大 6 件)を返し、Studio は検索結果の先頭に「定番」として出す。**検索の順位(`search_ops`)と 3 群の中身・並びは変えていない**。op 名そのものを打ったときは出さない。領域用の op(膨張・穴埋めなど)は画像からの前処理の列を行の中に出す。
- 検索結果の行を作り直した(P-19)。op 名を行の先頭に置き、説明は行の幅で折り返し、「今のデータで試す」「ヘルプ」のボタンはその下の右寄せに置く(従来は折り返さない説明文の幅で行が伸び、ボタンが横スクロールの先に隠れ、op 名が右へ切れていた)。前処理が要る op は「先に: otsu → dilation_circle」と別の行に書く(従来は「出力: region → otsu」と出力の後ろに繋がり、順序が逆に読めた)。「入力: / 出力:」の語は言語の切り替えに追従する。
- Program 欄で 0〜1 の外のつまみを書くと、黙って端の値に丸めて実行していた(P-13。`gaussian (9.0, -3.0)` は `gaussian (1, 0)` として走る)。実行は止めず、適用後の状態欄と状態バーに「つまみが 0〜1 の外です。近い端の値で実行しました: gaussian a=9 → 1 · gaussian b=-3 → 0」と出す。
- 手書きのヘルプ 3 本(`gaussian` / `otsu` / `sobel_mag`)の引数の説明が実装と違っていた: `otsu` の a を「自動しきい値の偏り」、`sobel_mag` の a を「出力の利得」、`gaussian` の b を「未使用」と書いていたが、実装は `otsu` と `sobel_mag` が a・b とも未使用、`gaussian` の b は端の扱い(reflect / nearest / constant / wrap)。英語版を直し、同じ構成・同じサンプルのリンクを持つ手書きの日本語版(`<name>.ja.html`)を足した(P-08。日本語 UI でこの 3 本だけ英語だった)。ページの記述と op の挙動が合うことを試験にした。
- **「未使用」と出して無効にしていたつまみが、実は効いていた(8 本)**: `gaussian` / `mean_box` / `median` / `vol_gaussian` の b は 2026-09-17 から端の扱い(reflect / nearest / constant / wrap)を選び、`gerode` / `gdilate` / `gopen` / `gclose` の b は構造要素の形(正方形 / 十字 / 円板 / 水平線)を選ぶのに、Studio のつまみの表(`param_specs.PARAM_SPECS` と `studio._ARG_ROLES`)は「未使用」のままで、b のつまみを無効にし「b (–) · この op では使いません」と出していた(動画の試し撮りの画面で見つけた)。8 本とも選択肢のコンボ(既定は従来どおりの値 0.5 = reflect / 正方形)にした。区切りは op の実装と同じ「0.5 までが 1 つ目、その先を 3 等分」で、つまみ 0〜1 の全域で `ops._border` / `ops._se` と一致することを試験にした。あわせて、「未使用」と出すつまみ 60 本あまりを実際に動かし、出力が 1 ビットも変わらないことを試験にした(走らせた件数に下限つき)。
- **対訳の表にあるのに画面に届いていなかった行**: `studio_assets/i18n.json` の最上位に置かれた行は、一覧に載った一部しか読まれていなかった。検索結果の見出し(現在の入力に適用できる / 前処理が必要 / その他)、「今のデータで試す」「ヘルプ」のボタン、「近い語を試してください」などが、訳があるのに日本語 UI でも英語のままだった(10 行)。最上位の行は全部読むようにした。あわせて、`studio.py` の `tr("…")` に渡している文(210 個)を全部走査し、日本語の行が無い 8 個(書き出しの検証まわり)に 6 言語の訳を足した。「`tr()` の文は全部が日本語の行を持つ」「最上位の行は全部 `tr()` に届く」を試験にした。
- **2 回目の独立レビュー(2026-11-12)を受けた Studio 側の直し**: (1) 定番の欄を先頭に出したせいで、Enter が検索の 1 位でなく定番を入れていた(「canny edge」で Enter → `sobel_amp`)→ Enter は検索の 1 位だけを対象にする。(2) 定番の語の部分一致が誤爆していた(顕微鏡 → mirror、account → ラベリング、nothing → skeleton、knowledge → エッジ など)→ 英語は単語として、日本語は別の意味の複合語を除いてから当て、問い合わせに op 名や `_` があれば出さない。(3) 選択肢のつまみのスライダに前の op の範囲が残っていた(整数のつまみの op の後に開くと、右端まで引いても窓が 3 に戻る)→ 選択肢に替わるたびに 0..100 に戻す。(4) 検索の後でパネルを狭めると行と見出しの幅が前のまま残り、ボタンが画面の外へ出ていた → 一覧の幅が変わるたびに合わせ直し、長い見出しは切ってホバーで全文。(5) `sobel_mag` のヘルプの「最小〜最大で 0..1」は誤りで、実装は自分の最大値で割る → 文を直し、試験で実装と突き合わせる。(6) `gaussian (nan, 0.5)` が a=1.0 として黙って走っていた → 有限でない値は解析エラー。丸めの知らせは行番号つきにし、`if 0 … endif` の中や無効にした行は知らせない。(7) カラーの判定が全画素を float64 で復号し直していた(8000×6000 の JPEG で 0.96 秒・2.46 GB)→ Pillow があれば 256 px 以内に縮めた絵で比べる。(8) 定番の行を op ごとの検索で組んでいて最初の検索が約 1 秒かかった → 索引から直接組む(実測 0.16 秒)。(9) 「Help」の日本語が「説明」でメニューの「ヘルプ」と揺れていた。
- カラーのファイルを開くと黙って灰色になっていた(P-17)。読み方は変えず(処理列は 1 チャネル)、状態バーで「カラーのファイルなので、グレー(輝度)にして読んでいます」と言う。
### 直し — Studio の op の一覧の行間と、初回起動の言語(2026-11-12)

- **op の一覧の行間が空きすぎていた。** Windows 11 の Qt の様式は一覧の行に上下 14 px の余白を足すので、文字 16 px に対して行が 30 px あった(余白を 0 にする指定は効いていなかった)。行の高さを「文字の高さ + 4 px」で指定し、同じ窓で見える行が 14 行から 21 行になった。検索結果の行(名前・説明・ボタン)の高さは変わらない。
- **初回起動の言語を OS の言語に合わせる。** 言語を選んだ事がない状態では、日本語の Windows でも英語の画面で始まっていた。保存された言語が無いときは OS の言語(日本語・简体中文・繁體中文・한국어・Deutsch・हिन्दी)に合わせ、対応が無ければ英語。メニューで選び直せば次からはその言語(`studio.lang_from_locale` / `studio._startup_language`)。初回に OS から決めた(英語以外の)言語は設定に書き込まれ、以後は OS の言語を変えても追従しない。

### 修正 — 外部コマンドを作業フォルダから拾わない(2026-11-12)

- `archive_*`(7z / rar の書庫)が 7-Zip を探すとき、と `algo_difftest.find_c_compiler` が C コンパイラを探すときに、`shutil.which` を使っていた。Python 3.11 の `shutil.which` は Windows で作業フォルダを PATH の先頭に足すので、書庫を開くフォルダに `7z.bat`、作業フォルダに `gcc.bat` が置いてあると、Fullseye がそれを実行した(7-Zip が `%ProgramFiles%\7-Zip` に無いとき。手元の 3.11.9 で `shutil.which('7z')` が `.\7z.BAT` を返すのを確かめた)。インストーラのレビューで `powershell` について見つかった形の兄弟。
- `backend_safe.which_outside_cwd(name)` を足し、2 か所ともそれを通す。Windows の裸の名前は PATH の絶対パスの項目だけを見る(空・`.`・相対の項目は飛ばす。作業フォルダを PATH に絶対パスで入れた利用者の指定は尊重する)。配布するモジュールに裸の `shutil.which(` が残っていないことを試験にした(`tools/` の開発用スクリプトは対象外)。
### XML を読む入口を 1 つの門(`safe_xml`)に寄せた(外部のファイルの DOCTYPE・大きさ・zip 爆弾)

何が起き得たか: 外部のファイルから XML を読む入口(CommonRoad・OSM・CityGML・OME-TIFF の埋め込み XML・3MF・MJCF の include・SVG)のうち、DOCTYPE を断っていたのは SVG の `svg_entities` だけで、大きさの上限も SVG だけだった(定義ファイルの読み書きの棚卸し §3 表 X・§4 I)。標準の `xml.etree` は内部実体 `<!ENTITY a "hello">` を展開して受理し(実測)、8 MB の入力が約 170 MB のメモリになり(実測)、3MF は zip の中の `.model` の展開後の大きさに上限が無かった。expat 2.4.1 以降の増幅制限と外部実体を読まない標準の動作で、爆発は今の環境では起きにくいが、古い expat・別の環境では保証が無かった。

何を変えたか: 新しいモジュール `safe_xml.py`(`safe_xml_parse` / `safe_xml_parse_zip_member` / `safe_xml_iterparse`、例外は `UnsafeXMLError`(`ValueError` の子))。DOCTYPE は **解析器の DOCTYPE 通知**(`TreeBuilder.doctype`)で断る。バイト列の正規表現ではなく expat が読んだ後なので、UTF-8 / UTF-16 の BOM つき・なし・宣言つきの iso-8859-1 でも見落とさない。大きさの上限は既定 50 MiB(SVG の既存の上限に揃える)、zip の中は展開後の大きさにも上限(宣言が嘘でも `max_bytes + 1` までしか読まない)。壊れた XML は従来どおり `ET.ParseError`。`defusedxml` は依存に足さず使わない(この門だけで同じ入力を断れる)。本体の 11 か所の解析呼び出し(drivecommonroad 1・drivejapan 1・driveplateau 2・fileio 2・optdraw 1・pegfail 1・pegtactile 1・printpath 1・examples_3d/anatomical_hand 1)を全部この門に通した。tools/ の JUnit 読み(ci_junit_floor・ci_failure_record・ci_local×3・mutation_probe の計 6 呼び出し)は CI の生成物を読む内部の道具なので対象外。

挙動が変わる点: DOCTYPE / ENTITY を含む入力は、(SVG 以外でも)`UnsafeXMLError` で断る(以前は内部実体が展開されて受理された)。50 MiB を超える XML は断る(plateau の CityGML はストリーム読みで上限なし。`read_3mf` と `osm_parse` は 1.1.0 で上限が無かったので、下の「独立レビュー 3・4 回目」のとおり既定を大きめにした)。コメント・CDATA の中に `<!DOCTYPE` と書いてあるだけの文書は、正規表現のときと違って断らない。正常な文書の読み結果は変わらない(標準の `ET.fromstring` と `ET.tostring` のバイト一致を試験)。

実測: tests/test_safe_xml_parse_2026_11_12.py(145 本)。読み手 11 本 × DTD 6 種(10 段の入れ子実体・5 kB の実体・外部実体・内部実体・DOCTYPE のみ・SYSTEM つき DOCTYPE)× 別エンコード 5 種を読み手の入口から渡して全部断られる。52 MB の入力・展開後 52 MB の 3MF(圧縮後 1 MB 未満)も断られる。配布するモジュールを走査して、門を通さない解析の呼び出しが 0(対象は tests/・tools/・build/・examples/ を除く 500 本超。件数に下限つき)。

### パイプラインのファイルの版の印(`fullseye_pipeline`)を読むときに検査する

何が起き得たか: パイプラインのファイルの読み手(`FullseyeEngine.from_dict` / `load`(CLI の `imgevolve.py run` も通る)、Studio の `validate_pipeline_dict`(「Open pipeline」の `PipelineModel.load_dict` と studio_lite の `load_recipe` も通る))が、版の印を見ていなかった。`{"fullseye_pipeline": 99}`・`"banana"`・別の種類 `{"fullseye_graph": 1}` のファイルでも、`stages` があれば段 `gaussian` を持つエンジンとして受理された(再現: 7 つの入口 × 5 つの悪い印 = 全部 ACCEPT)。MCP にはパイプラインのファイルを読む入口は無い(`stages` を引数で受ける)。

何を変えたか: 検査を小さな関数 `engine.check_pipeline_header(d, *, where=...)`(定数 `engine.PIPELINE_FORMAT_VERSION = 1`)にして、`FullseyeEngine.from_dict` と `studio.validate_pipeline_dict` の 2 か所から呼ぶ(ほかの読み手はこの 2 つを通る)。`fullseye_pipeline` があるとき値が整数の 1 でなければ(99・`"banana"`・`1.0`・`true`・`null`)`ValueError`、`fullseye_graph` だけのファイルも `ValueError`(「何を期待し、何が来たか」を言う)。印の無い古いファイル(`stages` だけ)は今までどおり読む(警告は付けない)。形式は変えていない(書く側は `fullseye_pipeline: 1` のまま)。別の担当が進めている封筒 `fullseye_kind` は見ない。

挙動が変わる点: 印が整数の 1 でないファイル(99・文字列など)と、グラフのファイルが断られる。リポジトリ内の全ファイル(`examples/data/` など)の印は 1 で、正常なファイルの読み結果は変わらない。実測: tests/test_pipeline_header_mark_2026_11_12.py(62 本)を含む、Engine・Studio・studio_lite・CLI・XML の試験 555 本が通る。
### パラメータの束(`fullseye/parambundle.py`、2026-11-12)

パラメータを束で持ち、ファイルから読んで op にまとめて渡す層(画面に依らない部分)。使い方は `docs/PARAM_BUNDLE.md`。`fs.apply` の契約も既存 op の引数も変えない(追加のみ)。

- 新しい公開名 10 個: `load_params`(JSON / TOML / YAML → `ParamBundle`、読み取り専用の対応表。`p.fx`・`p["camera.fx"]`・`p.camera.fx`・`p.origin(key)`)、`save_params`(JSON のみ・`allow_nan=False`・原子的)、`params_compare`(複数の束を並べた比較表。`"0.55 um"` と `"550 nm"` は同じと判定)、`param_grid` / `param_zip`(件数の上限と見積もりを先に出して断る)、`sweep`、`run_params`(`fs.run_params("undistort_image", img, params=p)`)、`ParamBundle`、`ParamError`、`MissingParam`。名前を `run` にしなかったのは、`tests/test_public_reachability.py` が名前で届き方を数えるため、他の 7 モジュールの `run` 関数が「公開経路から届く」扱いに変わって台帳が崩れるから。
- `p.for_op(op_name)` は op が受ける引数だけの dict。完全一致 → 同義の綴りの表(7 群 21 綴り)→ `K` を fx, fy, cx, cy から作る固定の導出。単位は引数名の接尾辞が決め、10 の冪の単位は `Decimal` で 1 回だけ変換(`v*1e-3` は 10 万個中 2 万 3 千個が 1 ULP ずれる)。`report=True` で写した・変換した・導出した事実を記録として返す。
- 黙って捨てない: 未使用キーの一覧と `strict=True`、不足する必須引数(必要な名前・束にある名前・導出の手がかり)、単位違い、型違い、曖昧な綴り(`MissingParam` / `UnitMismatch` / `ParamTypeError` / `UnusedParams` / `AmbiguousParam`)。
- 読んだあとの門: 数の欄の文字列・真偽、キー重複、非有限の数、YAML は `safe_load` のみ(`1e-3` が文字列になる罠・アンカーの展開上限・日付は文字列へ)。参照 `{"$param": ...}`(TOML は `{ ref = ... }`)の循環検出、`include` は同じ階層以下のみ(`..`・絶対パス・リンクは断る)。JSONC / JSON5 は受けない。式や任意のコードは許さない。
- 検分後の直し: YAML の素のスカラーは YAML 1.2 の core schema で読み、1.1 なら別の値になる素のスカラー(`NO` `yes` `010` `12:30:00` など)は行番号つきで断る。`with_` は既にあるキーだけ(打ち間違いは `ParamError`、足すのは `added`、グリッドの軸は `allow_new=True`)。`for_op(require_any=True)` と `strict=True` は「1 つも渡らない」を `MissingParam` にし、`run_params` は警告を出す。
- optional extra `yaml`(`pip install "fullseye[yaml]"`、PyYAML)を `pyproject.toml` に追加。必須の依存は増えない。
- 入れなかった物: TOML / YAML への書き出しとコメントを保つ差分書き込み(JSON にコメントは無く、`tomllib` は読むだけ)、パイプライン全体を走査する `sweep`、束を閲覧・編集する窓、MCP の `$bundle`。

### 直し — `safe_xml` と版の印の検査: 独立レビュー(2026-11-12)3 回目の指摘

何が起き得たか(直す前の実測): (1) 大きさの上限(50 MiB)だけではメモリを抑えられない。平らな `<a/>` を並べた 8.4 MB がピーク 185 MB(入力の 22 倍、1 要素あたり約 88 バイト)で、上限いっぱいなら約 1.1 GB。入れ子は 20 万段が受理され、`pegtactile_cutaway_xml` では `RecursionError` が外へ出た。(2) `safe_xml_parse` の既定 `kind="auto"` が、`<` で始まらない文字列をパスとして開いた。`\\host\share\x.xml` を渡すと SMB で読みに行き、別のホストなら Windows の認証情報が外へ出る経路になり、ファイルの有無も例外の違いで分かった。(3) 配布物の走査の試験が正規表現で、別名の import などを見逃した。(4) zip の 2 段の守りは、どちらか一方を消しても試験が通った。(5) `fullseye_graph` と `fullseye_pipeline: 1` の両方を持つ dict を受理した。

何を変えたか:
- 要素の数の上限(既定 100 万。`osm_parse` だけ 200 万)と入れ子の深さの上限(既定 256)を足した(`max_elements` / `max_depth`、読み手ごとに変えられる、`None` で無効)。超えたら `UnsafeXMLError`。決め方 = 手元の実ファイルの最大が OSM 3.2 MB の 77,854 要素・CommonRoad 9,498・ginza.osm 13,789、入れ子は PLATEAU の 14 なので、要素数は最大の約 13 倍、深さは Python の再帰上限(1000)の手前。8.4 MB の平らな入力は 100 万要素で止まり、ピークは 185 MB から 97 MB。`safe_xml_iterparse`(CityGML)は深さのみ既定 256 で、要素の総数は上限なし(`elem.clear()` で木を抱えない設計で、実ファイルは 1 本で 226 万要素(219 MB)あり、総数で切ると通らない)。`clear()` しない呼び出し側は `max_elements` を付ける。
- `kind="auto"` の意味を変えた: `str` / `bytes` は常に本文、パスとして開くのは `os.PathLike` か `kind="path"` を明示したときだけ。リポジトリ内の呼び出しは全部 `kind` を明示していて変わらない。`safe_xml` は 1.1.1 で新しく入ったモジュールで、既存の利用者はいない(1.1.0 以前の版には無い)ので、これは互換性を壊す変更ではなく、入る前の既定の決め直し。
- `safe_xml_iterparse` を、標準の C の `iterparse` + ルート要素の前の部分の expat 検査に作り替えた(前の実装は Python の TreeBuilder で全要素を通していた)。この作り替えの途中で、入力の終わりで expat が末尾の token を保留するため、DOCTYPE がストリームの最後の chunk にあると見逃す穴を試験が見つけ、直した。
- 配布物の走査の試験を ast に替えた(import の別名・`from ... import fromstring as fs`・`X.fromstring`・`fromstringlist`・`XMLID`・`XMLParser`・`ElementTree(file=)`・dom / sax / expat / pyexpat / lxml / plistlib / xmlrpc の import を検出。検出器自身も 20 形で試験)。`examples/` も対象に含め、そこの 8 か所の XML 解析を門に通した(`poc_real_sem_metal_layer.py` の自前の DOCTYPE 検査は門に寄せた)。
- zip の 2 段の守りを別々の試験にした(宣言が大きい → `open` を呼ばずに断る / 宣言が嘘で小さい → `max_bytes + 1` バイトだけ読んで断る)。どちらかを消すと落ちることを確かめた。
- 版の印: 両方の印を持つ dict を `ValueError`。`np.int64(1)` は断ったまま、メッセージで「Python / JSON の整数。numpy の整数は `int()` で」と言う。

挙動が変わる点: 上のとおり(要素数 100 万超・深さ 256 超の XML を断る。`kind="auto"` の文字列はパスにならない。両方の印の dict を断る)。実ファイルの読み結果は、手元の OSM・PLATEAU(丸ごと 2 本)・CommonRoad・OME を標準の `ElementTree` に差し替えた同じ読み手と突き合わせて一致した。ただし **大きな正常ファイルは、この節の時点の既定では断られた**(下の 4 回目の指摘で直した: 3MF と OSM)。

速度(正直に): 平らな合成データでは `safe_xml_parse` が標準の `fromstring` の 1.4 倍(0.72 s → 1.01 s、200 万要素級)、`iterparse` が 1.4 倍(0.39 s → 0.55 s。前の実装は 1.8 倍)。要素数と深さを Python の `start` / `end` で数えるぶんで、これ以上は縮められなかった。PLATEAU の実ファイルでは `plateau_parse` +11 % / −11 %(ばらつき)、`plateau_lod2_mesh` +18 % / +6 %(142〜219 MB の 2 ファイル、1 回ずつ)。

### 直し — 大きな正常ファイルを断らない・上限を外す手段(独立レビュー 4 回目、2026-11-13)

何が起き得たか: 3MF は頂点と三角形が 1 要素ずつなので、100 万三角形(72 MB・約 150 万要素)が既定の 50 MiB / 100 万要素の門で断られた(実測で約 65 万三角形まで)。1.1.0 の `read_3mf` には上限が無かった。街全体の OSM(50 MiB 超)も同じ。利用者が上限を外す手段も無かった。`safe_xml_iterparse` はルート要素より前の部分を全部メモリに溜め、100 MB のコメントでピーク 373 MB になった。

何を変えたか:
- 上限を外す入口 `safe_xml.xml_limits(max_bytes=..., max_elements=..., max_depth=..., max_prolog_bytes=...)`(`with` の中だけ効く。`None` で無制限。DOCTYPE の拒否は外せない)。読み手の引数に既定値を足せない契約 op(`read_3mf`・`osm_parse`・`cr_read`・`ome_tiff_read`・`svg_entities`)があるので、引数でなくモジュールの設定(`contextvars`)にした。`safe_xml_parse` 系の関数は引数でも渡せる。断るときの文に「上限を上げるには …」を入れた。
- 読み手ごとの既定: `read_3mf` = 展開後 512 MiB・1,000 万要素(約 0.9 GB)、`osm_parse` = 512 MiB・1,000 万要素。実測: 100 万三角形・50 万頂点(71.7 MB)の 3MF が既定で 4.1 秒・読める。ほかの読み手の既定は前の節のまま(50 MiB・100 万要素・深さ 256。実ファイルの最大は OSM 3.2 MB の 77,854 要素)。SVG の 50 MiB は `xml_limits(max_bytes=...)` で上げられる。
- `safe_xml_iterparse` の前置きの先読みに上限(`max_prolog_bytes`、既定 4 MiB。実ファイルの前置きは数 KB)。
- ast の走査の見逃し 4 形(`getattr(ET, "fromstring")`・`from ... import *`・`xml.etree.ElementInclude`・組み立てた文字列の `import_module`)を足した。
- `tests/test_mcp_usability_189_190.py::test_goal_semantics_change_plan_rank_and_explain_the_exact_boost` の揺れ(計画の探索が実時間 900 ms で打ち切られ、負荷が高いと 0 件になって落ちる)を、試験の `constraints` に `timeout_ms: 10000` を足して直した(上限は決定的な `max_expansions` だけ。製品の既定は変えない)。

挙動が変わる点: `read_3mf` / `osm_parse` は 1.1.0 の無制限から 512 MiB・1,000 万要素の上限つきになった(それを超えるファイルは `xml_limits` で読める)。1.1.0 で読めた現実的な大きさ(100 万三角形の 3MF など)は既定で読める。

## 1.1.0 — 2026-11-12

1.1.0。1.0.0 の後に、既存の op の出力や失敗の仕方が変わる修正が入ったので、patch(1.0.x)でなく minor で出す。`CONTRIBUTING.md` の「Versioning」は「minor の桁が破壊的変更の合図」で、「既定の数値が変わる」「黙って通していた入力を明示的に拒否する(fail-soft から fail-closed へ)」を minor の条件に挙げている。下の「挙動の変更」の項目がそれに当たる(新しい op・PoC・文書・速度の改善だけなら patch だった)。op の削除・改名はない。既定の `device` は `"cpu"` のまま。

### 挙動の変更(1.0.0 から。既存の op の出力・失敗の仕方が変わるもの)

根拠は各項目のコミット(`git log v1.0.0..` で読める)と、この節の下に残した 1.0.0 以後の記述。数値はそのコミットの本文にある実測値で、この版の準備では再測していない。

**黙って通していたものを、明示的に拒否する(fail-soft → fail-closed)**

- MCP `validate_pipeline`: つまみ a / b が 0〜1 の外なら `knob_out_of_range` で断る。実行は断っていたのに、検証が通していた。a / b を `params` に入れた形には直し方を添える(8b5a899a09、下の「「AI が組んだ検査」の取り直しと MCP の入口の不備」)。
- `ncc_locate`: NaN を含む画像は `FsValueError`。以前は NaN 1 画素でマップ全体が黙って 0 になった。パイプライン経路(`ops.RT` / `run_stages`)は `[0,0,0]` を返して `fs.fallbacks()` に記録する(af7a82898d)。
- `voxel_downsample`: 非有限の点は `ValueError`。以前は NaN 1 点で出力が NaN 1 点に潰れた(af7a82898d)。
- `icp` / `point_to_plane_icp`: `trim` を [0, 1) で検査し、範囲外は `ValueError`(af7a82898d)。
- `watersheds_marker`: 形の違う markers、整数でない・負・非有限の markers は `ValueError`、skimage が無ければ `MissingDependencyError`。以前は skimage の例外を飲み、画像を見ない Voronoi へ落ちて 60x60 を返した(78407add98)。
- mvtrack の背景推定: 整数 dtype と [0,1] の外は `ValueError`(uint8 で前景率 79 % を黙って返していた)。`patchbank_score`: 学習時と違う尺度は `ValueError`(uint8 で採点すると image_score が 540 倍だった)。`detect.segment_objects`: 全部が非有限の像は `ValueError`(以前は空の結果)(78407add98)。
- 光学・計測: `laser_line_coherent` / `light_section_speckle_floor` は細格子の刻みが強度のナイキスト λ/(4 sin u) より粗いと `ValueError`(λ/(5 sin u) までは `RuntimeWarning`)、`measure_pos` は非有限の画素・sigma < 0・全部が画像の外の測定線を `ValueError`、`integrate_normals` は非有限の法線を `ValueError`(77640ef0bf)。

**同じ入力で返す値が変わる**

- `otsu` / `bin_threshold` / `binary_threshold` / `auto_threshold`: 4 つとも、実データの範囲を 256 ビンに切る同じ関数を通る。以前は [0,1] の 256 ビンと clip のせいで、同じ大津を名乗る op の答えが割れた(値域 0.40〜0.45 の像で誤分類 3.59 %、0..255 の float で前景 0 %、定数の像で答えが逆)。`auto_threshold` に µm の高さ場を渡したときの前景は、以前は [0,1] 換算で 668 画素・µm のままで 2,256 画素と割れていたのが、どちらでも 621 画素になる。双子実装(`detect._otsu_mask`・`accel._otsu`)も、範囲外・定数・全部が非有限の像で中核と揃えた。`detect.segment_objects` は範囲外の値を clip せずに伸ばし、1 を超える定数の像は全部前景(78407add98)。
- `shape_locate`: 回転したテンプレートの四隅をマスクで除いた。背景 0.5・30° でのピークが 0.7794 → 0.981。NaN でパイプライン経路の fallback は 4 要素(af7a82898d)。
- `ppf.surface_match` / `find_surface_pose`: 場面側の既定の法線をモデル側と同じ向き付き法線にし、既定の法線では両方の符号で投票する。成功率は 54 → 79 %(当て金・48 試行・種 7)、代償は時間が 1.84〜2.05 倍(af7a82898d)。
- `normals_from_depth`: 無効画素を約束どおり NaN にした(穴 735 画素のうち 696 画素が逆向きの有限値だった)。`fit_rectangle2`: 角度 ±90 は +90 に寄せ、ほかの角度も丸めで最大 2.8e-14 度動く(af7a82898d)。
- `ncc_locate` の 2-D は FFT 経路になった(512² 画像・63² テンプレートで 0.50 → 0.03 s、平均を引いて渡すので DC 1e5 の画像でも旧経路と同じ精度)。縁の規則(full-overlap のみ)は変えず、docstring と help に書いた(af7a82898d)。
- 光切断・偏光・ToF: `laser_line_center_centroid` / `_gauss` は飽和した平らな台の窓を台の両端から取る(20 倍飽和で −5.7 px → −0.04 px)、`laser_line_center_steger` は縁から 3σ 以内・画像の外の点を点の位置で無効にする(30〜80° の斜めの線で 0.21〜0.69 px → 0.006 px 以下)、`integrate_normals` は平均勾配の一次の項を足し戻す(傾いた平面が水平に戻っていた)、`sfp_normals` / `polarization_dolp_map` / `polarization_stokes_map` は暗い画素(a0 ≤ 3·σ_A)を DoLP 未定義にし `dark` / `dolp_noise` を返す、`itof_phase_amplitude` は完全飽和・B ≤ 0 かつ読み出し雑音 0 の画素の sigma を inf にする(77640ef0bf)。
- 領域・ラベル: `opening_seg` は背景を跨いで種の番号を配らず、測地的に広げる(種を持たない成分は 0)。`morph_skiz` は境界が上・左へ寄っていたのを 8 通りの対称から最近傍を集めて直した。`blob_features` の `n` は実際の物体数(歯抜けのラベルで 5 だったのが 4)、`vol_distance_transform` は全部が前景のとき全部 inf を返す(78407add98)。
- 動いた PoC の数値(op の修正の結果として): `poc_real_grain_skiz` の粒の数 57 → 31(専門家 18)、`poc_template_tracking` の第 6 章 `shape_locate` 30° のピーク 0.531 → 0.950、`poc_3d_sensor_modalities` の照度差ステレオ(つや消し)の雑音 1.6168 → 0.2226 mm(78407add98、af7a82898d、77640ef0bf)。
- `op_find` の説明文: docs/ops の無い環境(wheel)で、doc の無い registry op の説明が既定でドイツ語になっていた(961/1037 件)のを、英語(無ければ原文)に固定した(76a0d2a396)。

**Studio(GUI)**

- 書き出す Python の形が変わった: `pipeline(frame)` の定義に加えて `main()` と `if __name__ == "__main__":` が付き、入力を読み、処理し、結果を保存して保存先を 1 行表示する。サンプル画像は同梱のものを読み、自分の画像は引数で受け取る(引数が無ければ使い方を出して終了コード 2)。以前は関数の定義だけ、または存在しない `your_image.png` を読む行で終わっていた。
- Run メニューの重複していた 3 項目(Run all / Step / Reset の 2 つ目)をメニューから外した。キー(F5・Ctrl+R / F6 / Shift+F5)はそのまま使える。
- 2 回目の起動でパネルが消える不具合を直したので、起動時のレイアウトが前回の終了時と同じになる。初回のレイアウトに Pipeline · Parameters が出る。詳細は下の「直し — Studio の最初の 1 分」。

### 既知の課題(`docs/KNOWN_ISSUES.md`。1.1.0 でも直していない)

- §34: 2-D 用の op に `(H, W, 3)` のカラー画像を渡すと、近傍演算が色を跨ぐ(image 78 本 + region 11 本 = 89 本)。チャネルごとに 3 回呼ぶ方法は自己正規化する op でチャネル間の比が消える(灰色エッジ法の角度誤差 4.17 度 → 27.86 度)。fail-closed にするかどうか(3 択)は未決で、既定の数値は変えていない。同じ根で、立体を 2-D の op に渡しても通る(image / region 用の op 688 本のうち 415 本が `(8, 8, 8)` を `on_error="raise"` でも受け入れる)。`extra_checks='on'` のときだけ拒否する opt-in を足した。既定で拒否するのは minor 相当の変更になるので、この版では見送った。
- §50: 形状特徴の「絶対値」は周囲長の規約に載っている。`skimage.measure.perimeter` は軸平行の境界に寄り、円で大きくなるほど外れ +5.2 %(r=96)。`perimeter_crofton` は円で 1.0016 だが、正方形で −5.4 % に落ち着く。HALCON がどちらを使うか文書に無く、合わせる相手が定まらないため、記録だけにしてある。
- §52: `moments_region_2nd` と `moments_region_2nd_invar` は、定義上 Hu の第 1 不変モーメントで常に同じ数を返す(HALCON では別の演算子で、5 値と 3 値を返す)。moments 族を `match` 型にして成分を全部返すか、どちらかの op をやめるかは未決。
- §53: `radon_transform`(32×32)の sinogram を `filtered_backprojection` に渡すと、既定の出力は 33×33 になる(検出器 47 本から 32 も 33 も同じように逆算でき、「入力に合わせる」既定が決められない)。既定を変えると既存の数値が動くので変えず、元の格子へ戻すときは `size=<元の辺>` を渡す。

### 追加 — 背景の縞の歪みからガラス瓶を逆に測る(シミュレーション): `watervision` 2 op(収蔵 2026.312)

- `bottle_background_map`(`bottle_image` と同じ瓶・カメラで、画素の光線が背景の平らな板に着く座標 u の地図。全反射の画素は NaN と数える)と `bottle_fit_from_pattern`(u の地図から外半径・壁厚・n_glass・n_liquid・液面を最小二乗で当てはめ、標準偏差・相関行列・条件数・最も弱い方向・`separated` の旗を返す)。観測を作る追跡と当てはめの閉形式は別の導出で、近軸の 2×2 行列で中心の傾きを検算した。追跡の内部 `_trace_rows` に出射位置を返す任意の出力を足した(`bottle_image` の出力は変えていない。origin/master の 4 条件との照合値をテストに固定)。
- **共有する仮定**(観測と当てはめの両方が持つので、崩れた分は推定値に黙って乗る): 同心円で壁厚一様、水平の 2 次元断面(縦の屈折なし)、理想の針穴、完全な平面の背景、誤差のないカメラ距離・背景距離・画素ピッチ、分散なし、水平な液面、点の標本化。結果は「同じ仮定の下での復元」で、真値は自作のシミュレーションの入力であり実瓶の測定ではない。
- 実測: 雑音なしで 10 構成が相対 9.5e-13、縞を 8 bit で撮っても R 1.4e-6、雑音 300 回で最大 1.8e-5(予測 σ は経験 σ の 0.67〜1.00 倍で過小の側に寄る)。壁厚と n_glass は縁の画素があれば分かれ(相関 −0.92)、使える窓を中心 25 % にすると相対 σ が 800 倍・0.1 mm の壁は戻らない。背景距離 1 mm の誤りは n_glass を雑音の σ の 355 倍(0.011)、カメラ距離 1 mm の誤りは 0.0029 動かす(精度 ≠ 正確さ)。
- `separated` の旗は雑音だけの誤差の目安で保証ではない。独立レビューで、しきい値 25 % では壁が外れた回の 15〜20 %、n_glass が 0.02 外れた回の 73〜76 % を「分けられた」と言うと分かったので、しきい値を **1 %** に締めた(値は 1600 試行を見てから置いた: 1 組 800 試行で選び、別の 800 試行で確かめた。1 % では外れ 535 回のうち 0 回、2 % では 12 回と 10 回)。モデル誤差は旗に出ない。
- 検出できない誤差(実測): 内円を視線の奥行きに 0.3 mm(壁厚の 20 %)ずらした満の瓶は n_glass を −0.095 動かすが、残差は雑音の床と同程度で converged・separated も真のまま。半分の瓶では残差が 8 倍に増える。横にずらすと左右非対称で 480 倍に増えて気づける。
- 液面の 2 つの読み出し(縞の行間の不連続と明暗)の 0 画素差の一致は、同じ行分割を共有するので独立の測定ではない。メニスカス 3 mm では明暗の 2 読みが 1.15 mm 割れ、`bottle_background_map` にメニスカスは無く縞側は未検証。
- `n_liquid` は、液の行が下区間に残らないとき NaN でなく None。optics 族の契約文(「NaN/Inf は全入力で ValueError」「非有限を返すのは 2 op だけ」)に、宣言された欠測(`u_map` の NaN 入力と `u_mm` の NaN 出力)の例外を 6 言語で足した。
- 手書きの件数・要約 6 言語・能力ノート `water-inspection-images`・展示(撮像ウィング)・ViEW2026 の一覧を更新。門 `tests/test_bottle_pattern_inverse.py`。PoC `poc_bottle_pattern_inverse`(門 37 件、CPU 約 95 s)。

### 直し — Studio の最初の 1 分(2026-11-12、使い勝手の点検 P-01〜P-20 のうち 12 件)

初めて触る人の手順を通常のウィンドウで通して見つかった問題。**自動操作でしか見ていない**(人の手の操作・IME・高 DPI 以外・Linux/macOS は未確認)。

- **起動を 2 回するとパネルが消える(P-01)**: 窓を閉じると Qt が dock をすべて隠して `visibilityChanged(False)` を撃ち、それを「利用者が閉じた」として保存していた(`studio.py` の `_record`)。タブの裏に回った dock も同じ信号を撃つ。終了中の変化は記録せず、記録は `dock.isHidden()` で判定する。初回レイアウトでは Pipeline · Parameters のタブを Operators の隣に出す(P-15)。
- **書き出した Python が単体で動かない(P-02)**: 関数の定義だけ、または存在しない `your_image.png` を読む行で終わっていた。**書き出すコードの形が変わる**: `pipeline(frame)` に `main()` と `if __name__ == "__main__":` が付き、入力を読み → 処理 → 結果を保存 → 保存先を 1 行表示する。サンプル画像・合成デモのときは同梱を読む/生成するコード、自分の画像のときは引数で受け取る(絶対パスは書かない。引数が無ければ使い方を出して終了コード 2)。結果は 8 bit の PNG(画像でない結果は `.npy`)。Export ダイアログの Save .py と「Pipeline as code → editor」が同じ形になる。
- **エラーと無反応(P-03・P-04・P-06・P-10)**: 画面中央のメッセージを折り返す。Program の適用に失敗したら画像の上に「前の結果を表示中(未適用)」と新しいエラーを出す(成功すると消える)。画像を開けないときは 1 行目に平易な原因(無い・空・フォルダ・権限・読めない形式)。何も選ばずに `+` / 1 回実行を押したら「先に一覧から 1 つ選んでください」。
- **日英の混在(P-05)**: 日本語固定だった作業モード・フォルダ適用・表示範囲・保存メニュー等を英語を原文にして `tr()` へ。英語固定だったツールバー・枠の見出し・検索欄・状態表示・チェック/ラジオ・dock の題も言語切替に追従する。日本語モードで英語のまま残る表示文字列は 119 → 0、英語モードで日本語が混ざる部品は 13 → 0(除外の規則はテストに書いた)。**日本語だけの行は `studio_assets/i18n.json` の `pending_translation` に置いた**(他言語は英語のまま。機械訳は入れていない。件数はテストが数える)。従来から英語だけのツールチップが日本語モードで 123 件残る。
- **最初の 3 手の案内とヒント(P-12)**: 画像の上に消せる「最初の 3 手」の帯(閉じたら設定に記録、Help ▸ First steps で再表示)。ヒントの無い操作部品(型つきつまみ・候補ストリップ・A/B・表示範囲・実行帯)に日英のヒントを付けた(実起動で数えて 40 → 0、Qt の内部部品を除く)。作業モードのヒントは出るパネル名を書く。op 一覧の行は、その op のヘルプの先頭 1 文(表示言語に追従)。
- **ショートカットの記載(P-11)**: ツールチップと文書の「Ctrl+D = Synthetic demo」「Ctrl+1」「Ctrl+3」は誤り(実際は Ctrl+D = Duplicate stage、デモにキーは無い、Ctrl+Alt+1、Ctrl+Alt+3)。Program 欄の F10 等、実装に無いキーの記載も外した。**キー割り当ては変えていない**。Run メニューは同じ項目が 2 つずつあったので、窓全体で効く F5・Ctrl+R / F6 / Shift+F5 の 3 項目をメニューから外した(キーは生きている)。
- ヘルプの代替カードから開発者向けの文を外した(P-07。出荷物では全 op にページがあり、実際に出る件数は 0 だった)。画像の上のメッセージのコントラストを 5.8:1 → 8.5:1(P-20)。
- **未対応**: P-08(ヘルプの日本語化の漏れ)、P-09(日本語検索の精度)、P-13(つまみのクランプ)、P-14(汎用アルゴリズム op の混在)、P-17(カラー PNG が灰になる件)、P-19(Operators パネルの幅)。時間が足りず手を付けなかった: P-16(タブとヘッダの二重表示)、P-18(窓の題。既存テストが `untitled — Fullseye Studio` を固定している)。

### 修正 — 外部監査(v1.0.0)の指摘を 1 件ずつ確かめた結果(2026-11-11)

- `docs/HALCON_COVERAGE.md` の章別表(行の合計 1,082 / 2,411)と見出し(1,017 / 2,313): 旧基準の混在ではなく、**複数の章に載る operator 87 件の重複**。同じ版(2605)のスクレイプの章の延べ数が 2,411 で、実 operator は 2,313。生成器 `halcon_coverage.py` が表の前に理由と数を書くようにして作り直した(表の数字は変えていない)。
- リリースノートの「695 of 696 matched pixel for pixel」(`gpu_auto_allow.json`): 696 は全画素の照合を終えた時点(2026-11-04)の件数で、許可リストの大きさではない。リポジトリには照合の記録(`out/gpu_auto_sweep/verify.json`、追跡外)が無く、696 は再計算できない。今の許可リストは `ops` 521 + `pipeline_ops` 39 + `resident_ops` 141 = 和集合 701(CPU 実時間 45 秒以上の op は全画素照合の対象外、その後に足した分もある)。**695/696 は「照合した母数」の数で、701 に対する割合ではない**。
- リリースノートの「typed-ledger ratio (2846/2846)」: 敵対的検証(2026-11-05)の時点の数で、その後 `reprconv.voxel_to_hessian`(台帳 op 1 本)が加わり、v1.0.0 では 2847/2847(`docs/OP_COUNT_HISTORY.md` の 1.0.0 行・README の 1.0.0 行と一致)。1 件の差は版の取り違えで、数え方の誤りではない。
- CLI `fullseye has <op>`: 索引にあるが optional 依存(extra)が足りず登録されていない op を「unknown op」と答えていた(`apply` は `MissingBackendError` で案内していた)。`apply` と同じ文(`api._explain_unregistered`)で「在るが、この環境では使えない。不足は X、`pip install ...`」と出し、終了コードは 1 のまま。
- `fullseye.<op名>` の属性アクセス(例 `fullseye.access_channel`)が案内なしの AttributeError だった: 2-D op は `fullseye.apply(img, op)` / `fullseye.op.<op>(img)` で呼ぶこと、backend 不足なら不足の extra、台帳 op なら `op_run` を言う。例外は AttributeError のまま(`hasattr` は False)。
- PyPI 版の案内に旧作業名 imgevolve が残っていた: `python -m fullseye --help` が「imgevolve — single CLI entry point」と名乗り、例示とエラー文(`unknown op 'x' (try: py -3.11 imgevolve.py has x)`)が PyPI の手元に無い `imgevolve.py` を勧めていた。`python -m fullseye` の入口を `_prog()` が見分け(`python -m fullseye has <op>`)、名乗りを fullseye に、checkout 開発者向けの綴りは epilog にだけ残した。Studio の一般アルゴリズムの案内と MCP カタログの「索引が無い」案内も同様。内部のモジュール名・歴史的記述・生成物の見出しは変えていない。
- uint8 の画像(最も普通の入力)で「degraded to a fallback」と出ていた: 型変換(`dtype_converted`)は契約どおりの変換で劣化ではない。警告の文面を「input converted (uint8 -> float64 (/255) ...)」に変えた。**出し方の方針**(`backend_safe._is_dtype_conversion` の docstring): op 名ごとに最初の 1 回だけ警告し、以後は数えるだけ(`fallbacks()` / `fallback_counts()` は毎回記録)。`on_error="warn"` は明示の指定なので呼び出しごと。本当の劣化(op が例外・GPU 失敗・backend の import 失敗・sort 不一致)の文面と記録は変えていない。
- `radon_transform`(32×32)→ `filtered_backprojection` の既定が 33×33 になる件: 再現したが**挙動は変えていない**(sinogram は元の大きさを持たず、既定は「検出器の本数から決まる内接正方形」の契約。変えると既定の大きさを前提にした既存の数値が動く)。docstring に `size=` を勧める注意を足し、`docs/KNOWN_ISSUES.md` §53 に記録した。

### 直し — 使い勝手の指摘 4 件(2026-11-11、挙動の変更なし)

- `fs.ledger.<op>` の署名: ラッパーが `(*args, **kw)` だったため、補完と `inspect.signature` から引数名・既定値が見えなかった。実体の署名を `__signature__` に載せた(表示専用。位置・キーワードの受け方は同じ。アクセス時にだけ作り、import 時間は増えない)。
- `op_find` の説明文: docs/ops の無い環境(wheel)で、registry に doc の無い op の説明が `<op>.de.html`(ファイル名順で先頭)から取られ、既定でドイツ語(「Datenarten」「Aufruf」)になっていた(961/1037 件)。英語(`<op>.en.html`、無ければ原文)に固定。
- `import fullseye` の時間: `physarum_search` の先頭の `import torch`(opsgraph 経由)が全体の過半を占めていた。他の族と同じ遅延プロキシ(`torch_lazy`)にした。公開 API は変えない。
- 追加(opt-in、既定は変えない): `extra_checks='on'` のとき、image / region 用の op に最終軸が 1/3/4 でない 3 次元配列(立体)を渡すと拒否する。既定は従来どおり通す(docs/KNOWN_ISSUES.md §34)。

### 追加 — 軌跡から抗力と回転を同時に読む op `fit_spin_aero` と PoC(収蔵 2026.313、2026-11-11)

- `ballistics.fit_spin_aero`(新 op、`fit_spin` の C_d 自由版): (p₀, v₀, ω, C_d)の 10 パラメータ(`fit_cl=True` で C_L の係数 κ も自由にして 11)。条件数・相関行列・線形化した共分散・C_d と ω⊥ / 初速の相関・ω の平行 / 垂直成分の標準偏差を返す(読めないものを返り値に出す)。定数 C_L の `bp` は ValueError(|ω| が原理的に読めない)。`bp["cl_scale"]` を足した(無ければ従来と bit 一致)。
- `examples/poc_cd_spin_joint.py`: 世界(C_d が Re 依存、C_L に谷。仮の値)と当てはめ(定数)を別模型にして inverse crime を避ける。ω を模様から取り軌跡から (C_d, C_L) を読む分担は実効値と 2 % 以内。軌跡だけで同時に読むと ω は 5 割ほど偏るが、原因は谷そのものでなく C_L 模型の係数ずれ(谷のない世界で係数 0.6 / 0.8 / 1.2 倍でも ω が −58 / −34 / +53 %、1.5〜2.7 倍に増幅。谷の深さ 0 で偏り 0 は κ = 1 が真だから当然)。ω と κ の縮退は S の振れ幅が狭い遅い球の結論で、速い球(25 m/s・300 rad/s)では κ 自由でも ω⊥ の標準偏差が 12 %(遅い球 419 %)。C_d の 0.4 % 以内は「ほぼ平ら」と実効値の定義が当てはめ向きだから当然で、Re 依存を効かせても誤差は小さく外れは rms にだけ出る。真値は全部自作の世界の値。`drag_coefficient_sphere` の docstring の「卓球で 0.4〜0.5」を実測の 0.39〜0.41(Re 1.6 × 10⁴ で 0.392)に直した(挙動は変えない)。`fit_spin_aero` の `cond` / `corr_cd_omega` は未定義のとき inf / NaN でなく None(`rank_deficient` を追加)。

### 追加 — PoC「公開の実測 RGB-D で位置合わせを採点する」(収蔵 2026.314、2026-11-11)

- `examples/poc_real_tum_rgbd_slam.py`: TUM RGB-D の freiburg1_xyz(Sturm ほか IROS 2012、CC BY 4.0)から深度 32 枚(3.9 MB、SHA-256 固定)を同梱し、隣り合う 31 組を `icp_point2plane` で合わせて、モーションキャプチャの真値で RPE・ATE を採点した。
- 実測: 並進の RPE は 26.2 mm(合わせない 62.8 mm の 0.42 倍)。ただし等速の仮定(23.8 mm)とほぼ同じ水準で、比の 95 % 区間は 0.12〜0.67。`trim` の選択は分割しだいで変わる(8 通りで比 0.10〜0.42)。
- 窓の平面残差は距離とともに増えるが、量子化と窓の広さが混ざり、Z² の形は支持も反証もしない(雑音の測定ではない)と明記した。
- 限界: 1 系列 32 枚・深度の絶対誤差は測れない・公開された SLAM 手法との直接対決はしない。門 21 本、`tests/test_poc_real_tum_rgbd_slam.py` 23 本。

### 追加 — PoC「円マークの校正板を端から端まで」(収蔵 2026.315)

- `examples/poc_caltab_chain_truth.py`: `create_caltab` の円マーク板(7x9、15 mm)を、真の K・樽型歪み・8 姿勢のカメラで撮り(画素から板へ逆に引く**合成**の描画。レンズは推定と同じ Brown–Conrady 4 係数の族で実装は別。独立なのは円の像の形と面積の標本化)、`find_caltab` → `camera_calibration_lm` で校正して真値と突き合わせる。新 op なし。`CI` で分岐しない(縮小モードなし、約 1.7 分)。
- 門: 雑音 0 の検出のずれ 0.0939 px が 2 値の重心の量子化の理論値 1/sqrt(6πρ) = 0.0934 px の 0.8〜1.25 倍(板を横にずらした 18 配置でも 0.95〜1.02)/ 偏心(円の像の重心 − 中心の像)が最大 0.03 px 未満(実測 0.020)/ 床の fx の誤差の rms が量子化の予測の 0.5〜2 倍(19 配置、実測 0.96)で符号が入れ替わる / σ_I = 0.05 の種 40 本の全部で 8 個の内部・歪みの誤差が共分散 1σ の 4 倍以内(最大 3.44σ)かつ白色化距離 d² < χ²₈ の 99.9 % 点 26.12(最大 18.2)/ 姿勢の誤差が内部 1σ から伝わる許容の 4 倍以内(40 種の全部、最大 0.83)/ 雑音 0.02〜0.2 で fx のずれが検出点のずれに比例(傾き 0.7〜1.5、実測 1.15、種の始まりを変えて 1.04〜1.29)し共分散の利得の予測と 0.5〜2 倍で合う(0.82〜1.14。**この門は真値を使わない自己整合**で、真値と突き合わせるのは検出・校正・姿勢の門)/ 検出点のずれが雑音の 0.4〜0.7 乗(実測 0.57)/ 灰色の重心が 2 値の床の 0.5 倍未満 / 平滑化なしの連結成分が 630 個超。
- 独立レビュー(PR #308)を受けた直し: 「雑音 0 でも fx は −0.45 %」は 8 視点の 1 配置の値で、板を 0.6 mm 以内ずらした 19 配置では −0.45〜+0.33 %(rms 0.198 %)、符号は配置で入れ替わる → 「量子化が fx に rms 約 0.2 % の床を作る」と分布で言う。「8 個すべて 1σ の 2 倍以内」は種 1 だけの性質(種 40 本で 22 本が 2σ 超、最大 3.44σ)→ 4σ 以内を種 40 本の全部で門にした。「推定とは式を共有しない」は言い過ぎ → レンズの族は共通で、独立なのは円の像の形と面積の標本化。一様なずれ・拡大は cx / fx に吸収されて見えないことを限界に書いた。描画の視線(歪みを外す反復)を使い回して 1 view 3.6 秒 → 0.25 秒(値は同じ)。
- 所見: 2 値の重心の検出のずれは画像雑音の 0.57 乗でしか増えず、雑音が足す分の誤差は雑音を半分にしても 1/√2 にしか減らない / `find_caltab` に面積の下限が無い / `sim_caltab` は投影の式を共有し独立な撮像にならない / k2 は決まらず(40 種中 26 本で符号が逆)、1σ の内。所見は Fullseye の実装についてで HALCON の限界ではない。
- 図 01 の重ね描きを直した: 検出(赤)と真の中心(青)の十字が、白いマークの上に 1 チャネルだけ 1.0 を書いていたため 1 画素も見えていなかった。純色で描き、青を短くして赤が隠れないようにし、赤・青の画素が見えることを門にした。
- 古いブランチ(収蔵 2026.301 で作ったもの)から、master の上へ移植し直した。番号は 2026.315。

### 追加 — PoC「金属の表面の欠陥を学習した分類器で仕分け、知らない欠陥は拒否させる」(収蔵 2026.316)

- `examples/poc_surface_defect_classifiers.py`: これまでどの PoC からも使われていなかった分類の op(`learn_ndim_norm` / `class_ndim_norm` / `class_2dim_sup` / `class_2dim_unsup` / `classify_image_class_lut` / `train_class_gmm` / `classify_class_gmm` / `evaluate_class_gmm` / `train_class_mlp` / `train_class_svm` / `train_class_knn` と各 classify)を、研削した金属の小片の検査で使う。データは**自作の合成**(描画した金属片。傷・打痕・腐食の孔は高さ(陰影)だけ、汚れは反射率の色だけを変える。実測データではない)。学習 300 / 検証 120 / 評価 180 枚を種ごとに層化して分け、しきい値は学習・検証側だけで決める。新 op なし。`CI` で分岐しない(縮小モードなし、約 1.5 分)。
- 門: `learn_ndim_norm` / `train_class_gmm`(成分 1)が閉形式の平均・共分散と一致、GMM(1) が scipy の 2 次判別と 100 % 一致、k-NN が総当たりと 100 % 一致 / scikit-learn の第 2 実装(無ければ scipy の多項ロジスティック回帰)との正解率・再現率の差が 3·sqrt(2p(1−p)/n) + 1/n の内(最大 0.41 倍)/ 種 5 本の正解率 0.871〜0.886(±0.015〜0.022、各種 0.8 以上)/ 学習に無い腐食の孔の拒否 0.948(0.9 以上、既知の誤拒否 0.060 < 0.072)/ ラベル入れ替えで 0.238 / 汚れの再現率 100 % は色度の差の隙間(0.055 > 0.009)で説明 / 誤りは薄い欠陥に集まる。
- 独立レビュー(PR #308)を受けて、基準線と確認実験を門にした: 汚れの画素は学習なしの大津(色度、IoU 0.939)が 5 種すべてで LUT(0.915)より上で差は 0.06 未満、LUT の利点は汚れの無い小片の誤検出(0.0000 対 大津 0.51)/ 孔の拒否は特徴 1 個(連結成分の数)の外れ値判定(0.976、誤拒否 0.021)が GMM 以上 / 照明の方位を 90・180・270° 回すと GMM の拒否率が 0.1 以上動く(0.948 → 0.800・0.964・0.792)/ 筋に沿う傷の再現率は種 20 本の合算で 0.324(145 本中 47、Wilson 95 % 区間 0.253〜0.404。区間の上端 < 0.5、立った傷の下端 > 0.85)/ y 勾配を足す(0.300)・置き換える(0.225)・照明を回す(0.050〜0.425)でも 0.5 未満。LUT の切れ目は教師あり(学習側の汚れの小片と真のマスクの最小誤り点)と書き直した。
- 所見(限界): 研削の筋から 15° 以内の傷は見落とす(種 20 本の合算で 0.324、約 3 本に 2 本)。**原因は未特定**(「筋を横切る勾配を選んだから」は実験で支持されなかった)。`class_2dim_sup` は最小最大の箱で LUT に負け(IoU 0.729 対 0.915)、LUT も学習なしの大津(0.939)に届かない。`class_2dim_unsup` は標準化しない k-means で輝度の筋に割れる(0.333、標準化で 0.535)。孔の拒否率 0.948 は基準の照明 1 条件の値で、特徴 1 個の外れ値判定のほうが高い。
- 登録: examples2d・exhibit_numbers(2026.316)・poc_captions・view2026 exhibits・能力ノート(surface-defects-with-lighting)・tests/test_poc_surface_defect_classifiers.py。生成物は各生成器で作り直した。

### 追加 — MCP の道具「真値付きの課題を作る」と「組んだ処理を採点する」(2026-11-09)

- 独立レビューの直し(2026-11-10、SCORING_VERSION 2026-11-10.1):
  - 段の `inputs` / `params.ref` に書けるのは `have:<課題の入力の型>` と `stage:N` だけにした(他のハンドルは `foreign_input`)。以前は `fullseye_import_json` で取り込んだ答えを `identity` / `count_obj` に通すだけで、2 回の問い合わせで合格を偽造できた。入力を読まない段と、課題の入力に依存しない最終段も断る。
  - 採点の回数を `(kind, seed)` ごとの追い出さない表で数える。以前は `task_id` ごとで、つまみの微小な変更・他の課題での追い出しで 32 回が戻った。`fringe_phase` の縞の本数は真値を変えるのでつまみから外した(テストが見つけた)。
  - `feedback`(`detailed` / `coarse` / `pass_fail`)と、詳しい値を stderr の監査ログにだけ残す記録。実験モード(`FULLSEYE_TASK_SECRET`)は秘密値を乱数の種と `task_id` に混ぜ、`feedback` の上限は既定で `pass_fail`。
  - 許容範囲を `fullseye/mcp/task_tolerances.py` に分け、表だけの commit を先に作る作法にした。キズの族に 1 − IoU ≤ 0.40 を、IoU を測る前に登録した。結果: 正しい処理の合格は seed 0〜49 で 47/50、50〜249 で 192/200 と変わらず、加工目を処理しない処理も 20/50・78/200 のまま合格する(合格した回の IoU の中央値 0.74)。IoU 0.60 では、この処理を落とせなかった。許容は締めず(結果を見た後に閾値を選ぶと門を結果に合わせることになる)、defect_inspect を比較実験に使える族(`COMPARISON_FAMILIES`)から外し、課題の返り値の `known_weakness` と docs/MCP.md に弱さを書いた。作り直しは v2 として別の便で、新しい seed の範囲で事前登録してから測る。
  - 2 回目の独立レビューの直し: 入力の中身を読まない処理を断る(機械的に作った op の一覧 `fullseye/data/MCP_INPUT_INDEPENDENT.json` と、真値の違う隠れた入力で同じ処理を走らせる実行時の検査。以前は生成の op だけの処理が計数で 9/50 課題に 3 回以内で合格した)。stderr には合否と回数だけを出し、詳しい値は `FULLSEYE_TASK_AUDIT_PATH` の記録にだけ書く。params の値は数・文字列・真偽・`{ref}` だけ(配列の注入を断る)。実験モードは秘密値 32 文字以上と監査記録の場所が要り、採点の回数をファイルに残してセッションをまたいで数える。報告は pass@k で。
  - 3 回目の独立レビューの直し: 隠れた双子の検査を「出力がバイト単位で同じか」から「双子の真値にも合格するか」に変えた(`hidden_check_failed`、双子の誤差は返さない)。正しい処理を誤って断る率は seed 50〜99 で計数・寸法・位相 0/50、キズ 3/49(公開)・3/42(実験)。30 秒より古い lock は消し、壊れた回数ファイルは fail-closed。docs/MCP.md の冒頭に使い方の範囲(公開モードは比較に使わない・pass@k・誤拒否率・一覧の限界・ファイルの置き場所、実験モードは測り終えるまで使わない)。入力に依存しない op の一覧は既定のつまみのまま(つまみの端の判定は TODO)。
  - 4 回目の独立レビューの直し: `pass_fail` / `coarse` では双子で落ちた不合格も `out_of_tolerance` で返し(区別は監査記録だけ)、実験モードの双子を試行ごとに替える(以前は reason の違いから本体と双子の探索を分けられ、計数の 13/20 が 20 回以内に合格した)。回数ファイルの lock を OS のファイル lock に替えた(古い lock を 2 つのプロセスが消すと回数が 1 つ減った)。書けない回数ファイルは `attempt_store_unavailable`(文にパスを入れない)。双子の真値が本体と違うこと・実験モードの双子が秘密値なしで作れないことのテストを足した。正しい処理を誤って断る率(seed 50〜99)はキズで公開 3/49・実験 5/42(秘密値で変わる)、他の 3 族は 0/50。
  - 5 回目の独立レビューで残った数字を文書に: 照明むらを補正しない計数(半分しか正しくない処理)が 32 回以内に合格する課題が 9/20 あり、その処理は別の seed では 3〜38/50 しか合わない。pass@1 は必ず報告する。
  - テストを足した: 採点に使う許容 = 公表する許容 = 事前登録の表、誤差の符号を返さない、指標ごとの不合格の例、位相は 2πm のずれだけを許す、保管庫の lock。レビューの 11 の改変はすべてテストで落ちる(以前は 4 つが残った)。
- `fullseye_make_task` / `fullseye_score_pipeline`(full プロファイル。minimal の 10 道具は変えない)。4 族(計数・サブピクセルの寸法・キズの検出・位相シフトの 3-D 計測)の課題をシミュレーションで作り、真値はサーバ側に `task_id` で持って返さない。採点は型の門 → `fullseye_pipeline` と同じ実行器 → 族ごとの指標で、誤差の大きさ・許容範囲・合否・外れ方の説明を返す。例外・型の不一致・NaN / 空 / 定数・知らない / 期限切れの `task_id` は fail-closed。本体 `fullseye/mcp/tasks.py`、門 `tests/test_mcp_task_score_2026_11_09.py`、走る例 `examples/mcp_task_score.py`。
- 調べて分かったこと(seed 0〜49 の 50 課題ずつ。この seed で正しい処理の窓幅を選んだので調整用の数。別の seed 50〜249 では正しい処理が 200/200・200/200・192/200・200/200、間違えた処理は 4 族とも 0/200): 正しい処理の合格は計数 50/50(top-hat の窓 9 px。既定の 5 px は 32/50)・寸法 50/50・キズ 47/50(落ちた 3 本は面積の相対誤差 0.32〜0.36)・位相 50/50、もっともらしく間違えた処理は 4 族とも 0/50。`edges_sub_pix`(Canny のサブピクセル)は 25/50 で、端の誤差 0.04〜0.27 px が許容 0.15 px をまたぐ。

### 追加 — PoC「機材選びの事前試験: 照明 × カメラ × レンズの地図」(収蔵 2026.307)

- POD の上限の開示(POD の op の点検から): 地図の a90/95 は Wald 法で、各当てはめの欠陥は full で 90 点(MIL-HDBK-1823A 4.5.2.2 b の推奨 40 点以上、CI の縮小版は 36 点)。真の a90 が分かる合成データでは Wald の上限が真の値以上になる割合が 40 点 0.89・100 点 0.92 で名目 95 % に届かず、尤度比の上限は中央値で約 4 % 大きい(縮小版 13 %)ことを、docstring・説明(ja/en)・図 05 の注記に書いた。数値は変えない。
- 7 回目の確認の直し: 図 02 の見本の下に表示倍率を書き、凹みの見本は「80 倍に広げ判定の大きさでならした」ことと雑音なしの陰影の大きさ(最大 0.8 %、欠陥ありと欠陥なしの差で測る)を添えた(図 03 の説明の「0.5 % 程度」も測った値に)。ViEW のサムネイルは見本 4 枚を 2×2 に並べた正方形の図(08)から作る(横長の図 02 を真ん中で切ると線傷が消えた)。記事の図の説明を切る道具は、括弧の手前が 20 字未満なら括弧を閉じるまで含める(「停止線:…」だけになった運転の図 07 を直す)。中身の無い説明の行(「…」の手前が 20 字未満)を拾う試験を足した。
- 媒体の図(02)の作り直し: 見つからない照明は全長の灰色の斜線の棒(試した範囲の上限より大)、種の組で揺れる照明は破線の全長の棒(空の溝だと最良に見えた)。見本は傷が目で分かる組(線傷 = 同軸・モノクロ、凹み = 暗視野・モノクロ、焼け = 低角・モノクロ、PE = 分光の 1210 nm ÷ 両隣)で大きく、文字は少なく。記事の図の説明を切る道具は、長さで切るときも括弧の中で切らず、略語の後で切らない。試験は「…」で終わる行と [ 「 『 も数え、博物館の記事も対象にし、行の数に下限を置いた。
- 4 回目の確認の直し: ViEW の媒体を新しい図「どの組なら何 µm から見つかるか」(題材ごとに見本 1 枚と照明ごとの最良の組の a90/95)に。図 01 は枠に入らないマスを中央値だけにする。図 04 は曲線とラベルを同じ量(その曲線の a90)にそろえ、重なる曲線を選ばない。斜光の full 限定の門、full だけで効く門を docstring に、最後の札に低角 30°、図 03 の分光の倍率をその絵の下に、★ の文をコードの外で読める形に、「× µm」を直した。
- 3 回目の確認の直し: 低角 30° は full の予算でだけ門にし、どの予算で何が起きたかを数で印字。比べる相手が 0 個の門は不成立に。固定文字列を計算値に、「2 倍なら要らない」を「通常レンズでも見つかる(テレセンの 2.4 倍)」に。図 04 はどの種の組でも見つかるマスから選ぶ。図 03 のカラーは輝度にだけ倍率、分光は飽和しない倍率に下げて見出しに。CPU の門は BLAS を 1 スレッドに絞って測る。設計判断集の生成崩れ(★の塊が文の途中から)を直した。ViEW の媒体は地図(01)に戻した。
- 再レビューの直し: 地図の同軸は視野の 2 倍(1・1.5 倍は掃引の表)、「検査時間をそろえる」を「露光の上限 10 ms」に改め、分光の上限を 10 ms / 100 ms / 1 s で掃引。黄枠・橙枠は種の組で安定なときだけ。誤検出の門は定義の確認と書き、学習側の閾値でのマスごとの最大も印字。見本は視野の中心の近くに置き、地で割った濃淡を行ごとに同じ倍率で(凹みは判定と同じ大きさでならして)表示、縞照明は縞が見える視野で。ヘアラインの筋は 1 本ずつ別に曲げる。図 04 は試した範囲で 90 % に届く曲線だけ。
- 作り直し(作者と独立のレビューの指摘を受けて): 誤検出をマスごとに 1 % にそろえ、検査時間を視野 1 枚 10 ms にそろえ、種の組 3 つで揺れの幅を出し、橙枠は揺れの上限でも足りるときだけ。縞照明(偏向法、`fringe.wrapped_phase` / `fringe.absolute_phase` の 2 周波)の列を足し、同軸の大きさ・井戸が満ちるまでの露光・帯を足すだけの重み・ゆず肌を 1/5 にした場合を掃引。露光の上限に当たったマスを印字。ヘアラインを細く蛇行する筋に。実データは SHA-256 で照合し、帯の軸だけを支えると明記、PP/PE は 20 nm に束ねて縮小の強さを交差検証で選ぶ。
- `examples/poc_equipment_selection_map.py`: 4 種の欠陥(切削アルミの線傷・塗装パネルの浅い凹み・樹脂の中の黒い焼けと PE 片)を照明 5 × カメラ 5 × レンズ 2 の 50 通りで撮り、`fs.ledger.pod_ahat_fit` / `pod_from_ahat` / `pod_false_call` で a90/95 の地図にする。光源は円の差で持ち、鏡面のローブの入る割合は非心 χ² の閉形式、カメラは `spectralrad` の波長の鎖。実データの章は RODARE 3390 と Zenodo 17242553(どちらも CC BY 4.0、`poc_hyperspectral_foreign_matter` の取得物を読む。無ければ記録値)。

### 修正 — 「AI が組んだ検査」の取り直しと MCP の入口の不備(2026-11-08、作者と独立の検証から)

- `tools/gen_ai_inspection_recipes.py`: ローカル LLM サーバ固有の `/api/chat` に `num_ctx` を渡す(既定 32,768)。第 1 便は文脈長を渡しておらず、サーバの既定 4,096 で課題文が捨てられていた疑いが強い(開発用画像を読んだのは 1 / 40 回 → 直した後 40 / 40 回)。要求ごとの prompt トークン・num_ctx・サーバの版・模型の digest を記録し、prompt が num_ctx の 9 割に届いた回は印を付けて取り直す。最後の発言を切らずに保存し、所在(OLLAMA_HOST の値とホスト部)が記録に入りそうなら書かずに止まる。第 1 便は消さずに `v1_openai_ctx4096` として残す。
- MCP の入口: `fullseye_list_samples` が作業場所(FULLSEYE_MCP_ROOT)のファイルも `files` で返す。無いファイル名の拒否に読める名前を近い順に添える。`validate_pipeline` が a/b の 0〜1 の外を `knob_out_of_range` で断る(実行は断るのに検証が通していた)。a/b を params に入れた形に直し方を添える。文献層のテーマ表に bothat / tophat / hx_plane_deviation / select_shape の文脈を足した(ひび割れ・汚れの問い合わせで上位に出る)。門 `tests/test_mcp_agent_fixes_2026_11_08.py`。
- `tools/mcp_replay_session.py`: クラウドの LLM エージェントに同じ MCP(minimal、24 回、画素なし)で組ませる CLI と、記録への取り込み(条件の差は PoC の表 06 の注)。
- PoC: 便ごとの表と失敗の帰属(道具 / MCP / 模型、規則の優先順位と「MCP の規則だけなら」の数を表の注に)、「選り分けた」は平衡正解率の 95 % 区間の下限 > 0.5 かつ偏りでない(偏りの規則が無ければの数も表に)、上限を超えた 10 回は 24 回目までで切ったレシピで採点、クラウド LLM の列の条件(模型の一般名・温度・土台・依頼文)を記録、ろうそくの図は欠陥に触れたかで判定、「手」は開発側の手組み(人ではない)。ひび割れで偶然を超えた本数はローカル 1 → 3 → 1 / 20(再現しない)、クラウド LLM 3 / 3(誤報 0.32〜0.52)、直さずに当てた既存レシピは誤報 0.01 でクラウドの最良より上。MCP を直しても小さな模型の成功は増えなかった。

### 追加 — PoC「AI が組んだ検査を公開実データの真値で採点する」(収蔵 2026.308、2026-11-08)

- `examples/poc_ai_built_inspection_scored.py`: ローカル LLM が MCP(minimal)だけで組んだ検査レシピを、コンクリートのひび割れ(Özgenel 2019、CC BY 4.0)と VisA candle(CC BY 4.0)の真値で採点し、開発側の手組み(開発に使っているクラウド LLM が内部を知った上で組んだ。人ではない)・`recipes.py` の外観検査 2 本・良品学習(`patchbank_fit`)と並べる。採点は検出率・誤報率・AUROC・欠陥領域に触れた割合・壊れ方・処理時間・段数。この項の数字は第 1 便(文脈が切れていた便)のもので、取り直した後の数字は上の「修正」の項。開発側の手組みのひび割れは検出 0.98・誤報 0.08。
- `tools/gen_ai_inspection_recipes.py`: 手元専用の生成道具。LLM の所在は `OLLAMA_HOST` からだけ読み、記録しない。保存先 `examples/data/ai_inspection_recipes_2026_11_08.json`(全 40 回)、採点の記録 `examples/data/ai_inspection_scores_2026_11_08.json`。CI はデータ無しで、保存したレシピの型の鎖を検証し直し、記録の行がレシピの SHA-256 と 1 対 1 であることを確かめる。
- 門 `tests/test_poc_ai_built_inspection_scored.py`(13 本)。用語集に MCP・LLM。

### 追加 — PoC「同じ部品を 3-D センサの 5 方式で測る」(収蔵 2026.309、2026-11-08)

- PoC(収蔵 2026.309、実データ): `examples/poc_3d_sensor_modalities.py` —— 同じ部品を 4 材質で、ステレオ・縞投影・間接 ToF・光切断・照度差ステレオの 5 方式で物理的に撮像し、`binocular_disparity_ms` / `wrapped_phase` / `itof_capture` / `laser_line_center_centroid` / `photometric_stereo_robust` などで高さに戻して真値と比べる。形の外れは全方式共通の 0.1 mm / 1 mm で数え、三角測量の角と露光をそろえ、条件と乱数の種を振った表を出す。光切断のスペックルはコヒーレント結像で描き、Dorsch の式と op の独立なシミュに並べた。縁の外側の「太る / 浮く」を Middlebury と T-LESS v2 の同じ場面(構造化光と ToF の 2 種の深度センサ、`tools/fetch_tless_v2_sensors.py` で repo 外へ取得、SHA-256 固定)で、深度の元の画素でも確かめた。

### 追加 — 歩行と足場の op の第 1 便(2026-11-06)

- `terrain` / `locomotion` の既存の公開関数 17 本を台帳(opsdrive の族 `walkterrain` 12 本・`locomotion` 5 本)に載せた。
  これまで `fullseye.op_run("support_polygon")` は「not in any ledger」で、型で鎖に組めず MCP からも呼べなかった。
  型は既存の語彙だけ: 高さ図 = `depth`(`dem_slope` などへ型で繋がる)、通れる所・段差・障害物 = `mask`、
  接地点・重心の軌跡 = `points`、1 時刻の重心 = `vector`。`terrain.slope_map` は `dem_slope(method="central")` と
  内側がビット一致なので載せず(縁と穴の扱いだけが違う)、`roughness_map` は TRI(`dem_roughness`)と別の量なので
  別の op のまま。`surface_normals` は ops3d の op 名・facade の正式名 `terrain_surface_normals` と重なるので `elevation_normals`、
  1 語の `traversability` は `elevation_traversability` の名で載せた(名前の規則)。`step_edges` は `cell` が値を
  変えない(符号にしか使わない)ので、台帳の入口 `elevation_step_edges` は `cell` を持たない。
- 依頼(2026-11-08、試作から): `traversability` / `foothold_score` が幅 1 の軸の格子で `np.gradient` の例外に
  なっていたのを直した(2 以上の軸では値は同じ)。`support_line_margin` の線分は丸める前の座標で測り、
  試作(fullseye_shows)の式と 4e-16 以内。
- 新しい op 7 本(`locomotion`、numpy + scipy): `support_line_margin`(2 足支持の線分・1 足の点までの余裕。
  `com_support_margin` の `-inf` は変えない)、`lipm_capture_point` / `capture_margin`(LIPM の捕捉点 ξ = c + ċ/ω と
  踏み出さずに止まれる余裕)、`gait_step_events`(ヒステリシスで一歩を取り出す。同じコマの両足着地は拒否)、
  `foot_slip_metrics`(立脚中の滑りと足で測る前進、胴だけが進む見せかけを落とす門)、`footstep_plan`(足場の mask と
  歩幅・歩隔の窓からの左右交互の着地点の列、状態の上の Dijkstra)、`static_contact_force_lp`(摩擦錐を内接の多角錐に
  した線形計画の静的な接触力)。
- 門 `tests/test_locomotion_ops_2026_11_06.py`(28 本): 点と線分の距離の閉形式と標本化、LIPM の cosh/sinh の解析解と
  RK4、一歩の位置が既知の合成、滑りが既知の合成、平地の規則的な交互と小さな格子の総当たり、等分の 2 足と
  「解がある ⇔ COM が支持多角形の中」。例 `examples/walking_ops_tour.py`(点群 → 足場 → 足場の列 → 歩いた記録の検算)。

### 追加 — PoC「1943 年のタイプ打ちの報告を古典的な OCR で読む」(収蔵 2026.301)

- `examples/poc_real_typewritten_ocr.py`: NACA TN 898(1943、NASA NTRS 19930084880、Public Use Permitted)の 300 dpi の実スキャン 3 頁を、`text_line_orientation` / `text_line_slant` / `segment_characters` / `select_characters` / `train_class_gmm`・`knn`・`mlp`・`svm` と `classify_class_*` / `create_lexicon` / `lookup_lexicon` / `suggest_lexicon` / `gray_histo` / `gray_projections` / `area_center_gray` で読み、画像を見て書き起こした 100 行と照合する。同じ特徴・学習 2 頁(1,997 字)・別の試験頁(1,562 字)で GMM 0.969 / k-NN 0.981 / MLP 0.966 / SVM 0.973、k-NN と GMM(1 成分)は scikit-learn / scipy と予測が全数一致。傾きは既知の回転を ±28° で 0.007° 以内、傾斜は 5° 以上を 1.3° 以内(±2° 以内は 0 と答える)、切り出しは 100 行中 82 行で字数が一致。辞書は閉じた語彙なら 4 種とも語の正解を増やし、開いた語彙では正しい語を壊して減らす。
- PDF(12 MB)は repo に入れず `tools/fetch_naca_tn898.py` で取得して SHA-256 を固定(頁ごとの JPEG も照合)。CI では scikit-image の `page`(BSD-3-Clause)で傾きの章だけを回し、NACA の章は記録値を印字する。
- 展示の用語集に OCR / GMM / k-NN / MLP / SVM を足した。

### 追加 — PoC 2 本「実写ステレオで視差・面・円の姿勢」「実写の校正板で歪み・平行化」(収蔵 2026.302 / 2026.303)

- `examples/poc_real_stereo_multiscanline.py` —— Middlebury 2014 の実写ステレオで `binocular_disparity_ms` / `binocular_distance_ms` / `reconstruct_surface_stereo` / `get_circle_pose` / `points_lepetit` + NCC を真値視差と OpenCV で採点(MiddEval3 の 15 場面は `tools/fetch_stereoreal_data.py` で repo 外へ取得、SHA-256 固定)。`examples/poc_real_chessboard_undistort.py` —— OpenCV の校正板の写真 13 枚で `change_radial_distortion_image` / `map_image` / `rectify_to_world_plane` を直線性と格子の間隔で採点。記録した穴: `points_lepetit` の直線の棄却が傾いてぼけた縁で漏れる、`binocular_disparity_ms` は平行化の縦の残差 0.24 px で bad-2 が +12 点悪化する。

### 追加 — PoC「実測のコーンビーム CT(クルミ)を FDK と反復法で再構成し、配布元の参照で採点する」(収蔵 2026.304)

- `examples/poc_real_walnut_cbct.py`: Der Sarkissian ほか 2019 のクルミ 1(Zenodo 10.5281/zenodo.2686726、CC BY 4.0)の中段の軌道 300 枚を、`ct_scan_geometry` / `fdk_reconstruct` / `sirt_reconstruct` / `os_sart_reconstruct` / `tv_reconstruct` / `ct_forward_project` / `ct_adjoint_project` / `ct_dual_energy_reconstruct` で再構成し、配布元の 3 軌道の参照(full_AGD_50)と ASTRA の FDK で照合する。幾何は SOD 66.0014 / SDD 199.0062 mm が装置の設定ファイルと一致、円軌道で表せない検出器の面内回転 0.50° と縦ずれ 7.2 画素は `warp_parametric` で投影を引き直す。中央面は全 300 枚の FDK が参照と RMSE 0.0023 /mm・SSIM 0.94、25 枚に間引くと FDK 0.0126 / SIRT 0.0074 / OS-SART 0.0067 / TV 0.0046(TV の重みは使わなかった投影への再投影誤差で選び、参照を見ない)。90° の弧はどの方法でも戻らない。二重エネルギーの第 2 エネルギーは合成(実データではない)。
- 取得は `tools/fetch_walnut_cbct.py`(6 GB の zip から必要な 1,309 要素だけを HTTP Range で取り出し、CRC-32 と SHA-256 で固定)。`realdata` に `walnut_cbct_*` の取り口(置き場は `FULLSEYE_WALNUT_CBCT_DATA` で上書き)。CI は合成 3 本と記録値の印字だけを回し、ネットに出ない。
- 展示の用語集に cone-beam CT / FDK / SIRT / OS-SART / total variation を足した。

### 追加 — PoC 2 本「実写動画の背景推定とカルマン追跡」「実写の金属組織の粒界(SKIZ)」(収蔵 2026.305 / 2026.306)

- `examples/poc_real_bg_kalman_tracking.py`(LASIESTA の実写動画で `create_bg_esti` / `run_bg_esti` / `update_bg_esti` / `give_bg_esti` / `filter_kalman` を MOG2 と真値の F 値で比べ、柱の裏をカルマン予測で通り抜ける)と `examples/poc_real_grain_skiz.py`(TBM の実写の金属組織で `morph_skiz` の粒界と ASTM E112 の切断法、Golay の L の細線化を skeletonize と比べる)。データは `tools/fetch_lasiesta.py` / `tools/fetch_tbm.py` で repo 外へ取得(SHA-256 固定)。

## 1.0.0 — 2026-11-06

1.0.0。`CONTRIBUTING.md` の 1.0 の条件を満たしたので出す: 下の破壊的変更(1.0 前の修正)を出し切ったうえで、以後は「Versioning」の約束をメジャーを上げずに守る。文書の門(`docs/I18N.md`: `OP_CATALOG` と知識ガイド 17 本の英語・中国語)は PR #274 で満たした。0.9.0 の後に入った GPU 一式 7 本の統合もこの版に含む。
既定の `device` は `"cpu"` のまま(GPU は `device="auto"` / `"cuda"` / `FULLSEYE_DEVICE` で頼んだときだけ)。

### 破壊的変更(Breaking) — 1.0 前の修正 2026-11-05(nary-guard)

- MCP `fullseye_pipeline` の `python` 実行器の段(型つきの関数を直に呼ぶ段: 2 入力の `phase_correlation_shift` / `polarization_render` / `deflectometry_phase_to_slope`、1 入力の `fringe_ftp_phase` など)が、`registry` の段と同じ入口の契約を受ける。宣言 sort が `image` / `color` / `volume` の入力は、整数・bool なら `fullseye.apply(on_error="raise")` と同じ文で拒否(float16/32 は float64 へ無損失に昇格)、NaN / ±inf も拒否。以前は `.npy` から読んだ uint8 のハンドルが、同じパイプラインの `gauss_filter` では拒否されるのに、これらの段では 0..255 のまま黙って計算された(外部監査 F2 の兄弟)。それ以外の sort(`points` / `seq<image>` / `polsweep` …)の値は従来どおり触らない。
- Studio の 2 枚の知覚パネル(`studio.PerceptionModel`)が、枠 A・B を `fullseye.apply` の n 項入力と同じ規則で受ける。uint8 / uint16 は方針(`FULLSEYE_ON_ERROR` / strict)が `"raise"` なら拒否、それ以外は /255(/65535)して台帳に記録(名前 `studio_perception`)。NaN / ±inf の枠は ValueError。以前は両方を `np.asarray(x, float64)` で受けていたので、uint8 の B を [0,1] の A と並べるとオプティカルフロー・ステレオ深度が黙って別の絵になり(同じ枠を float で渡したときとの色の差 最大 1.0 / 0.96)、NaN の枠は NaN の絵を返した。

### 修正 — 1.0 前の修正 2026-11-05(nary-guard)

- 外部監査 F2(uint8 の 32 を 2 枚 `add_image` → strict でも 1.0、記録 0 件)は `api.apply` の n 項経路では前の便(#263/#270)で直っていた(strict は拒否、fallback は 64/255 = 0.250980392 と入力ごとに台帳 1 件)。全 17 本の n 項 op の、dtype 契約の対象の入力 23 本と非有限の入力 34 本、ファサード(`fullseye.apply`)・グラフ(`graphengine.FullseyeGraph.run`)の入口で回帰テストに固定した(`tests/test_fix_nary_guard_2026_11_05.py`)。

### 破壊的変更(Breaking) — 1.0 前の修正 2026-11-05(abs-floor2)

前の便(abs-floor)の棚卸しで「未確認」だった公開経路の 183 件を 1 件ずつ見て、単位のある量に絶対の床が
混ざって入力の尺度で結果が変わるものを直した。尺度 1 の入力は丸めの桁しか変わらない。

- `dsp.signal_features`: スペクトル重心・帯域の分母に足していた 1e-12 と、波高率 `peak / (rms + 1e-12)` の
  床を外す。振幅 1e-9 の信号(m 単位の振動・ひずみ)で重心 50 Hz が 16.7 Hz に、振幅 1e-15 で波高率 √2 が
  0.001 になっていた。`rms` / `peak` / 周波数は、小数の桁で丸めると小さい値が 0 に潰れる(振幅 1e-9 で
  rms 0、rate=1 の peak_freq 0.0236 Hz が 0.024)ので、rms・peak は有効数字 6 桁、周波数は 3 桁を残す丸めに
  (0.1 以上の値は以前と同じ値)。全部 0 の信号は以前どおり 0。`tests/test_perf_batch29` の照合の式も同じ定義に直した。
- `matrix_to_img`(`backends_bridge`): 「全要素が等しい」判定 `hi − lo < 1e-12`・`max|x| < 1e-12` を値の
  大きさに対する相対/厳密な 0 に。値 1e-13 の桁の行列(m² 単位の共分散など)が一様 0.5 になっていた。
- `mathnumerics.interp_barycentric(nodes="chebyshev2")`: 点の照合 `|xk − 期待値| <= 1e-12` を区間の尺度に
  対する相対の許容に。区間 [1e6, 2e6] の正しい Chebyshev 点を丸めの差(2e-10)で `ValueError` にし、
  区間 [0, 1e-15] の等間隔点を Chebyshev 点として通して(誤った重みで)補間していた。
- `fourierdesc.elliptic_fourier`: 長さ 0 の線分を 1e-12 に持ち上げる床と、周長 < 1e-9 の拒否を外し、
  周長 0 だけを拒否。座標 1e-13 の輪郭を拒否し、座標 1e-6 の輪郭では重複点で係数が動き、一点に重なる
  1000 点以上の輪郭は周長 1e-9 として通っていた。`invariants(scale_invariant=True)` /
  `normalize(size_invariant=True)` の「第 1 高調波 > 1e-12 なら割る」を相対の判定に(座標 1e-13 で
  正規化されないまま返っていた)。
- `fourierdesc.elliptic_fourier` / `contour_fourier_complex`: 閉じ点の判定 `np.allclose(p[0], p[-1])` を
  輪郭の広がりに対する相対の判定に。絶対の許容 1e-8 のせいで、広がり 1e-8 以下の輪郭では末尾の本物の点を
  閉じ点として落としていた(`contour_fourier_complex` の係数の行数が 1 減る)。
- `visualhull.look_at`(`carve_look_at`): eye と target の一致判定 `|target − eye| < 1e-12` を座標の丸めの
  桁に(`create_cam_pose_look_at_point` と同じ規則)。座標 1e-13 の正しいカメラを拒否していた。
- `specularity.photometric_stereo_robust(normalize=False)`: 3 灯の行列式 `<= 1e-12` の共面判定を、後段の
  refit と同じ光の強さ³ に対する相対量に。強さ 1e-5 の正規化していない光で、全 3 つ組が「共面」になって
  `ValueError` だった。

### 修正 — 1.0 前の修正 2026-11-05(abs-floor2)

- 183 件の内訳: a 7(全部修正)・a-weak 21(うち 2 件修正)・b 128・c 9・コメント 18。分類と理由は便の
  報告(inventory2.md)に残した。前の便が次便に回した 2 件のうち、`pivops._stamp_triangle` は描画の画素
  座標なので問題なし、`mesh_decimate.decimate_qem_manifold` の面積の床は公開経路の外(例からだけ呼ばれる)
  なので次便。
- 直さなかった a-weak の主なもの: 長さの床で全点一致・重複点の退化でだけ効くもの(`register_nonrigid`・
  `gicp`・`fit_torus`・`fpfh` の近傍距離など)、`div_image` の |分母| < 1e-12 → NaN(画素値の契約内)。
- 別件(床ではない): `pointcloud.fpfh` は 1/距離 の重みを正規化しないので、記述子そのものが座標の尺度で
  変わる。値が変わる変更になるので、この便では報告だけにした。

### 破壊的変更(Breaking) — 1.0 前の修正 2026-11-05(abs-floor)

外部監査 F3(`vector_to_similarity` の分母の固定 1e-12。master では修正済み)と同じ型 —— 長さ² の量に
固定の 1e-12 の床を足す/比べる —— の兄弟を、利用者が直接呼ぶ op から直した。座標・深度の尺度が 1e-4 以下
(µm を m で持つ顕微系など)で結果が変わる。単位の尺度の入力は丸めの桁しか変わらない。

- `pcseg.curvature` / `objmodel3d.edges_object_model_3d`: 近傍共分散の固有値の和の床を座標の大きさ² に
  対する相対量に。座標 1e-6 の点群で曲率が全部 0 / エッジ点 0 個だったのが、尺度 1 と同じ値になる。
- `feat_shot.iss_keypoints`: λ1 の床を同じく相対量に(座標 1e-6 でキーポイント 0 個だった)。
- `xg_eccentricity` / `xg_elliptic_axis` / `xg_height_width_ratio`: 「全点同一」「一直線」の判定を座標の
  大きさに対する相対量に。座標 1e-6 の楕円で離心率 0・軸比 1e6 を返していた。`xg_elliptic_axis` の
  一直線の判定は `λ_min <= 1e-12·λ_max`(比が上限 1e6 に届く点)。
- `camera.normals_from_depth`(`fullseye.normals_from_depth`): 外積の長さ < 1e-12 を NaN にしていた判定を、
  接線の長さの積に対する相対量に。深度 1e-3 m・fx 5000 px で全画素 NaN だった。
- `range_image.normals_from_depth`: `n / (|n| + 1e-12)` を床なしの正規化に(外積 0 の画素は以前どおり 0)。
- `objmodel3d.intersect_plane_object_model_3d` / `volume_object_model_3d_relative_to_plane`: 平面の法線
  `(a, b, c)` の長さに足していた 1e-12 を外し、法線 0 の平面は `ValueError`(以前は黙って全点/0 点)。
- `curve3d.resample_uniform` / `measure.fit_rectangle2` / `xg_clip_contours`: 長さ < 1e-12 を「長さ 0」と
  みなしていたのを厳密な 0 に(全長 1e-13 の曲線を先頭点の複製にし、辺 1e-13 の矩形で `TypeError`)。

### 修正 — 1.0 前の修正 2026-11-05(abs-floor)

- `gen_parallels_xld` / `gen_contour_polygon_rounded_xld` / `get_polygon_xld`・`backends_xldgeom` の
  Douglas-Peucker: 接線・辺の長さに足していた + 1e-12 を外す(座標 1e-6 で相対 1e-6 ずれた)。長さ 0 の
  接線・辺は以前どおり 0 ベクトル/始点からの距離。
- 棚卸し(tests・examples を除く .py の絶対の床 1373 件)と、直さなかったものの分類は便の報告に残した。
  主な残り: 物理シミュレータ・描画(SI 単位・単位ベクトルで尺度が固定)、画素値の床([0, 1] の契約で尺度が
  固定)、長さに 1e-9 の床(座標 1e-9 の桁でだけ効く)。

### 修正 — 1.0 前の修正 2026-11-05(hessian-np)

- `hessian` 型の産み手が torch の `match3d.hessian3d` だけで、素の `pip install fullseye`(torch なし)では
  `hessian_determinant` / `hessian_vesselness` に入力が届かなかった(型の鎖 voxel → hessian → voxel が
  行き止まり)。numpy と scipy だけの産み手 `reprconv.voxel_to_hessian(vol, sigma=1.0, scale_normalize=False)`
  を足した(台帳 `opsreprconv`、`fs.ledger.voxel_to_hessian`)。返りは `hessian3d` と同じ形(list の 6 本、
  各 (D,H,W) float32、順 zz, yy, xx, zy, zx, yx、1/voxel²、端は replicate)。ガウス微分核は和と 1・2 次
  モーメントを厳密に合わせてあり、2 次多項式で内部の H = A が丸めの範囲で出る。`sigma=0` は `hessian3d`
  と同じ 3 タップ核で torch 版と一致する。既存 op の振る舞いは変わらない。
  例 `examples/hessian_numpy_chain.py`、門 `tests/test_fix_hessian_np_2026_11_05.py`。

### 破壊的変更(Breaking) — 1.0 前の修正 2026-11-05(typed-dtype)

整数・bool の入力を float64 [0,1] の契約へ寄せる入口の dtype 契約(uint8 は /255、uint16 は /65535、
`on_error="raise"` では拒否、それ以外の方針では変換して台帳に `dtype_converted` を記録)を、`image` / `color` /
`volume` に加えて **`video`((T,H,W) と (T,H,W,3))・`rgbimage`((H,W,3))・`lightfield`((V,U,H,W))** にも掛ける。
3 つとも、産む op(`img_to_video` / `img_to_rgb` / `img_to_lightfield`、`tb_points_render`)と消費する op の
docstring が「値は画素値(入力と同じ値域、[0,1])」と約束している sort。

- 以前は uint8 の動画が strict でも通り、`tb_temporal_bandpass` は float の答えの 255 倍(実測で差 194)、
  `tb_temporal_band_power` は 255² 倍(差 7246)を例外も記録も無く返していた。他の 14 本の video op は
  尺度に依らない演算・しきい値のためたまたま同じ答えだった。
- 変わること: 上の 3 sort を受ける 31 本の op に整数・bool の配列を渡すと、`on_error="raise"` で `ValueError`、
  既定の方針では /255 などで変換され台帳に記録される。float16 / float32 は無記録で float64 に上げる
  (`image` と同じ)。float64 の入力の答えは 1 ビットも変わらない。
- 全部の入口が同じ規則になる: `fullseye.apply` / `api.apply` / `api.run_pipeline`(CPU・GPU)/
  `FullseyeEngine.run` · `run_stepwise` · `run_cached` / MCP の段(`fullseye.apply` を呼ぶ)。
- `tb_sensor_capture` は `rgbimage` を返すが値は 0..2^bit_depth−1 の**整数のセンサ符号**。これを別の
  `rgbimage` op に `apply` で渡すと、strict では拒否、既定では int32 の最大値で割られる(`image` の int32 と同じ
  規則)。続けるなら `out / (2**bit_depth - 1)` で [0,1] に直してから渡すこと。

### 修正 — 1.0 前の修正 2026-11-05(typed-dtype)の棚卸しと、契約に入れなかった sort

回帰は `tests/test_fix_typed-dtype_2026_11_05.py`(真値 = 同じ値を float64/255 で渡した答え。31 本の op ×
strict 拒否 / 変換と記録 / float 不変、6 つの入口の一致)。

- 契約に入れなかった sort と理由(値が画素値ではなく、整数が意味を持つか /255 が黙った単位変更になる):
  `counts`(光子カウント、int64 が契約)、`cimage` / `beatcube`(複素の場)、`qimage`(四元数。モノジェニックの
  Riesz 対は符号つき、QFT のスペクトルは [0,1] を大きく超える)、`signal` / `matrix` / `points` / `keypoints`
  (プロファイル・線形代数・座標)、`region`(整数のマスクは正当)。
- 値域の契約(`_RANGE_CONTRACT_SORTS` = `image` / `color`)は広げていない(この便は dtype だけ)。

### 破壊的変更(Breaking) — 1.0 前の修正 2026-11-05(plenoptic-gate)

- `examples/poc_plenoptic_camera.py` の `CI=1` 縮小走行(96 px・6 x 6 MLA)は、もう
  焦点ピークと領域 median を印字しない。復号される空間は 5 x 5 で、侵食後の各面の標本は 0 個 ——
  焦点度は全スロープで 0 になり、`argmax` が掃引の先頭 −0.4 を返し、median は `nan` だった。
  それを `PASS` の隣に並べていた。今は `UNMEASURED: regional parallax gate ...` の行を出し、
  PASS 行も「gate 1 only; regional parallax gate UNMEASURED」と範囲を書く。
  `run_metrics.json` の `focus_peaks` / `region_median_slopes` / `depth_median_error_m` は
  測れないとき `null`(以前は `NaN` = 不正な JSON)、新しい `regional_gate` 欄が `measured` / `unmeasured`。

### 修正 — 1.0 前の修正 2026-11-05(plenoptic-gate)

- 同 PoC の領域判定を `regional_parallax()` に集め、測れるとき(全領域 30 標本以上、どの規模でも)は
  必ず判定する: 焦点度が有限・焦点曲線が平らでない・ピークが掃引の**内側**(端は打ち切られた探索)・
  領域 median が有限。閾値(0.03 lenslets/view、深度 20 %)は変えていない。full 走行(480 px)は
  測れなければ落ちる。回帰テスト `tests/test_fix_plenoptic_gate_2026_11_05.py`。

### 破壊的変更(Breaking) — 敵対的検証 2026-11-05(numerics)

長さ・長さ² に固定の `1e-12` を足す/比べる床と、中心化せずに解く当てはめを直した。値が変わるのは
主に尺度の小さい(1e-4 以下)・原点から遠い入力で、単位の尺度の入力は丸めの桁しか変わらない。

- N8 `measure.fit_ellipse` / N6 `fit_circle`: 重心を引き RMS 半径で割った座標で解く。中心 (6000, 8000) の
  楕円 ra=5, rb=4, 20° が 5.119 / 3.912 / 21.94° → 真値、off=1e6 の円 r=2.00003 → 2。半径 8e-7 以下の円を
  `ValueError` にしていたのが解ける。`fit_line` も長さ 1e-13 の線分を解く。一致点の判定は座標の大きさに
  対する相対量。
- N5 `fit_superquadric`: 無次元の座標で解いて戻す(s ≤ 1e-4 で PCA 初期値のまま返していた)。全点一致・
  非有限の点群は `ValueError`。`superquadric_residual` の体積補正の床 `max(a1a2a3, 1e-12)` を外した
  (小さい物体の残差が変わる)。
- N7 `create_cam_pose_look_at_point`: 視線 ∥ up・up が 0・視点と注視点の一致は `ValueError`(以前は det=0 の
  行列を返した)。わずかに傾いた up でも正規直交。`render3d.look_at` の一致判定は相対量、平行判定は
  正規化した up で。
- N1 `tools_geom` / `geometry2d`: 交点・距離の床を外した。2 点が一致する直線の `distance_pl` /
  `projection_pl`、方向 0 の `distance_point_line` / `distance_point_pluecker_line` /
  `pluecker_line_to_point_direction`、長さ 0 の直線の `intersection_line_circle` は `ValueError`
  (以前は 0 や NaN)。2 点が一致する直線の `intersection_lines` は None。長さ 0 の線分の `distance_ps` は端点まで。
- N4 `registration.icp` / `point_to_plane_icp` / `register` と `match3d.icp_point2plane`: `tol` は dst の
  外接箱の対角長に対する**相対量**(以前は座標単位)。単位の尺度の点群でも収束の止まり方が少し変わる。
  `match3d.icp_point2point_3d` の「RMSE が十分小さい」も相対量。
- N3 `deform3d.register_cpd_rigid`: σ² の床を初期分散の 1e-12 倍に(尺度 1e-6 で 27.6° ずれていた)。
- 兄弟: `curve3d.frenet_frame` の T・N は床なしで単位長(直線区間の N・B は 0 ベクトル)、
  `transforms.point_pluecker_line_to_hom_mat3d` / `dual_quat_trans_line_3d` は床なしで正規化し長さ 0 の方向は
  `ValueError`、`measure3d.fit_line3` は長さ 1e-13 の線分を解く。
- 未確定の疑いを確かめて本物だったもの: `ops._ncc_map`(NCC 系の op の相関マップ)は画像を平均で中心化し、
  平坦・エネルギー 0 の判定を相対量に(1e-7 倍の画像で全面 0、1e5 のオフセットに 1e-3 のコントラストで全面 0
  だった)。`kendama._rot_log` は atan2 で角を取る(1e-9 rad の回転を 0 にしていた)。

### 修正 — 敵対的検証 2026-11-05(numerics)の兄弟の一掃と、直さなかったもの

回帰は `tests/test_redteam_numerics_2026_11_05.py`(閉形式の真値と「並進・拡大で答えが同じ動きをする」
不変量。1e6〜1e-12 の尺度)。

- 直さなかった兄弟: `ransac_fit` の床(geometry 担当)、`pcseg`(担当外)、`deform3d.register_nonrigid` の
  scale/prev_rms の床(s=1e-12 で初めて効き、その尺度の劣化は TPS の鞍点系の条件数が主因)、
  `backends_halcon_ext._fit_circle_contour_xld` と `geocam.sun_bloom_fit` の中心化しない Kåsa(画素座標
  ~1e4 での誤差は 1e-8 px の桁)、`profileops._fit_circle`(弦長 1 に正規化済みの座標)、`contours_xld` /
  `contours_xld2._dir` の方向の床(画素座標で長さ ≥ 1)、`symmetry3d` の利用者が渡す法線・軸の正規化、
  `pnp3d` の LM の床(尺度 1e-12 以下でしか効かない)。
- `reprconv.curvature_to_shape_index`: 平面 (k1 = k2 = 0) の S = 0 は鞍と同じ値になる仕様を docstring に明記
  (値は変えない。C = 0 が平面の印、S だけで分類しない)。
- `tests/test_perf_batch20_2026_10_20.py::test_116`: Frenet 標構の参照式が旧い `+ 1e-12` の床(欠陥)を
  ビット一致で固定していたので、床なしの式に替えた。

### 破壊的変更(Breaking) — 敵対的検証 2026-11-05(contract)

同じ入力を入口(`apply` / `run_pipeline` / `FullseyeEngine.run` / `run_cached` / `fullseye.Image` /
`fullseye.Pipeline` / MCP `fullseye_apply` / MCP `fullseye_pipeline`)のどれに入れても、同じ拒否・同じ値になる。
回帰の門は `tests/test_redteam_contract_2026_11_05.py`(8 入口の表と、各項目の再現)。

- C1 `fullseye.Image(...).<op>()` / `fullseye.Pipeline([...]).run()`: registry(進化)op は `apply` / `run_pipeline` と同じ入口を通る。NaN を含む入力は拒否、uint8 は `/255` に変換して台帳に記録(strict では拒否)、ノブは数値で有限(`a="0.3"` は TypeError、`a=nan` は ValueError、0..1 の外は記録して切り詰め)、`Pipeline` は連続する registry 段の型連鎖を何も走らせる前に検査する(`["gaussian", "vol_gaussian"]` は ValueError)。以前は生の `op.fn` で、uint8 200 に gaussian が uint8 200 を返した。
- C2 MCP `fullseye_pipeline`: CPU の段も `fullseye.apply(on_error="raise")` を通る(`fullseye_apply` と同じ)。uint8 のハンドル・範囲外のノブの段は失敗として返る(以前は生の `fn` で通った)。
- C3 `FullseyeEngine(stages)` / `from_dict` / `load`: dict 段の未知のキー(`{"op": "threshold", "A": 0.9}`)、4 要素以上の段、数値でないノブ(`"0.9"`)は作るときに TypeError(以前は黙って捨てる・float 化)。`set_knobs` も同じ型の規則。
- C4 `run_pipeline` の段: dict 形 `{"a": "0.9"}` / `(name, {"a": "0.9"})` の文字列ノブは TypeError(以前は float 化して通した)。bool は全形で `apply` と同じく 1.0 / 0.0(以前は tuple 形だけ拒否)。
- C5 `FullseyeEngine.to_python` / `to_python_staged`: registry に無い op 名の段があれば ValueError で何も書き出さない。`# --ops` の注釈行は JSON でエスケープ(改行を含む名前で書き出したスクリプトに任意のコードが入った)。
- C6 `FullseyeEngine.run_cached`: キャッシュの鍵に照合用テンプレートと fssystem の全パラメータが入る。入口の契約はキャッシュに当たっても毎回通る(uint8 の台帳記録、strict + `extra_checks="on"` の拒否)。劣化台帳に記録が残った段はキャッシュしない。兄弟: Studio の段キャッシュの文脈にもテンプレートと fssystem を入れた。
- C7 `apply(template=...)`: テンプレートにも入口の契約。NaN / inf は方針に依らず拒否(`allow_nonfinite=True` が抜け道)、uint8 は `/255` で記録(`on_error="raise"` では拒否)、空・次元の検査。
- C9 `validation_kit`: 3 次元の画像は `(H, W, 3)` / `(H, W, 4)` だけ受け、他は `KitError`(以前は最後の軸で平均)。RGBA は alpha を除いた 3 色の平均(以前は 4 チャネルの平均)。
- C10 `from_jsonable` / `from_json` に `max_bytes` / `max_pixels`(既定 None = 上限なし)。MCP `fullseye_import_json` は `mcp_handle_max_bytes` / `mcp_stack_max_pixels` を渡し、宣言形がそれを超える封筒は確保の前に拒否する。
- C11 n 項 `apply([...])`: 入力ごとに単入力と同じ `_guard_input`(空・次元・色軸・`extra_checks` の値域)。`on_error="raise"` で拒否、既定では記録。
- C1 の兄弟 CLI `fullseye apply` / `fullseye pipeline`(`imgevolve.py`): 生の `ops.RT` ではなく `api.apply` / `api.run_pipeline` を `on_error="raise"` で通す(n 項の枝と同じ)。`--a 5` / `--a nan` と型の合わない `--ops`(`gaussian,vol_gaussian`)は ValueError で止まる(以前は黙って走った)。
- C4 の兄弟 `FullseyeGraph.add` / `from_dict`: ノブは `apply` の型規則(`"0.3"` は TypeError、以前は float 化)。C5 の兄弟 `FullseyeGraph.to_python`: `validate()` に error がある graph(未知の op・非有限のノブ)は ValueError で書き出さない。ノブは `engine._knob_literal` で書く(注入は以前から無い: 全値 `%r`)。
- MCP `fullseye_apply` は利用者の劣化台帳を消さない(`degraded` はこの呼び出し・このスレッドの記録だけ)。MCP の応答に NaN / inf を書かない: `write_message` は非有限を含む応答を同じ id の -32603 に置き換え、`fullseye_pipeline` の値は非有限を含むとき null にせず省く(値はハンドルから読む)。

- 第 2 巡(state)T1 `FullseyeEngine.run_cached`: 返り値はキャッシュから切り離した複製(配列は copy、dict / list は deepcopy)。以前はキャッシュ内の配列そのものを返し、利用者が書き換えると次の呼び出しがその値を返した。`StageCache.get` / `put` 自体は従来どおり参照を保持する。
- 第 2 巡 T8 `run_cached`: XLD 輪郭(dict)など dict / list / スカラーの入力を内容で正準化して鍵にする(以前は contour 始まりの鎖が全部 TypeError)。object 配列は従来どおり TypeError。
- 第 2 巡 T3 MCP `fullseye_validate_pipeline`: 段数の上限は fssystem の `pipeline_max_stages`(以前は 64 固定で、`pipeline_max_stages=16` の下で `fullseye_pipeline` と判定が割れた)。
- 第 2 巡 T4 MCP: structuredContent の上限 `mcp_response_budget` を呼ぶたびに読む(以前は import 時の定数で `fssystem.system(...)` が効かなかった)。`fullseye_import_json` の `json` 文字列の長さも同じ上限で検査。`MAX_STRUCTURED_BYTES` は import 時の既定として残す(schema の説明用)。
- 第 2 巡 T5 `fssystem`: `tightens_only=True` の数値の上限 10 項目から既定より緩い値を外した(`find_ops_k` 10、`find_ops_recipe_max` 3、`plan_k` 10、`plan_max_depth` 8/16、`plan_max_expansions` 100000、`plan_timeout_ms` 2000、`mcp_handle_max_bytes` / `mcp_pipeline_max_intermediate_bytes` 256 MiB、`mcp_stack_max_pixels` 64 Mpx、`iteration_limit` 500 は ValueError)。import 時に `max(values) == default` を検査する。

- 第 2 巡(claims)D10 MCP: `fullseye_plan` の `want` / `goal`、`fullseye_suggest_pipeline` の `query` が空・空白だけのとき -32602(引数違反)。以前は -32603(内部エラー)。`want` の schema に `minLength: 1`。全 tool の文字列引数に `""` / `"   "` を当てる探針で該当は 4 件、修正後 0 件。`fullseye_find_ops` は `lang`(ja / en / zh / tw / ko / de / hi)を受ける(ハンドラは読んでいたが schema に無く渡せなかった)。

### 修正 — 敵対的検証 2026-11-05(contract)

- C1 `unified._make_evolution_caller` が `api.apply` を呼ぶ。`Pipeline.run` は registry 段を `api._prepare_pipeline` + `api._pipeline_steps`(run_pipeline の本体)で走らせる。facade / 知覚 / 生の callable の段は自然シグネチャの関数なので従来どおり。
- C2 registry 段は `executor["alias"]` で `fullseye.apply(..., template=...)`。n 項の段も同じ入口。
- C3 / C4 / C13 段の読み方を `api._normalise_stage` / `api._stage_knob` の 1 本に(run_pipeline・FullseyeEngine・`engine.pipeline_states`)。`pipeline_states` は dict 段・`(name, {..})` 段で落ちていた。
- C5 兄弟: `graphengine.FullseyeGraph.to_python` は全値を `%r` で書いており注入は無いが、動かないスクリプトを書き出さないよう検査を足した(上の Breaking)。Studio の `export_python` / プログラム表示の `# bypassed: <name>` は、名前が `add_stage`(`find_op` で正規化)と `load_dict`(registry で検査)からしか入らないので無害。行は読み戻しの書式(`_hdev_strip_comment`)でもあるので変えない。
- C6 入口は `api._pipeline_entry`(`_pipeline_steps` の entry と共有)。
- C10 兄弟: 配列 sort の宣言形も上限で先に検査。`np.prod` の int64 桁あふれ(宣言 `[2**62+1, 4]` を 4 値と読んだ)を `math.prod` に。RLE は run の合計を確保の前に照合。
- C12 n 項 `apply` が各入力の `fullseye.Image` を剥がす(非有限の検査より前)。
- 探針で本物でなかったもの(変更なし): MCP `HandleStore._check_path`(`..`・根の兄弟の接頭辞・`\\?\` 拡張パス・ADS・末尾の点・根の中の junction で外を指す、の全部を拒否)、`_write_viewer`(言語・badge・タブ id は許可リスト、JSON は `</` をエスケープし表示は `esc()`)。

### 破壊的変更(Breaking) — 敵対的検証 2026-11-05 第 2 巡(imageops)

- P1 前景の連結成分を 8 連結に(HALCON の `connection` の既定。`count_obj` は 2026-08-30 に直した兄弟、KNOWN_ISSUES §1): `select_largest` / `select_shape_std` / `select_shape` / `remove_small` / `r2_sort_region` / `r3_select_region_point` / `classify_shape`、最大の成分を読む領域特徴の全部(`backends_auto._largest_label` を通る `contlength` / `diameter_region` / `convexity` / `orientation_region` / `elliptic_axis` / `eccentricity` / `compactness` / `circularity` / `roundness` / `rectangularity` / モーメント系ほか)、`r2_split_skeleton_lines` の線分の数え上げ、`hx_close_edges_length` のラベル付け。torch の経路(`accel_label`)も前景を 8 連結に揃えた(背景の成分は 4 連結のまま = 前景 8 / 背景 4 の双対)。値が変わる: 斜めにだけ接する塊を持つ入力(対角に接する 2 つの 20×20 の正方形で `select_largest` 400 → 800 画素、`contlength` 76 → 152 = skimage の 8 連結 regionprops と一致)。
- P3 二値 closing を「画像の外へ続く平面の上で閉じて切り戻す」(外は背景)に: `closing_circle` / `closing_rectangle1` / `closing_golay` / `hx_closing` / `hx_close_edges` / `hx_close_edges_length` は画像の外を 0 として収縮し、縁に接する前景を構造要素の半径ぶん削っていた(closing の拡大性違反、探針で 66〜240 画素)。`reg_close` / `convex_fill` は以前 `border_value=1` に直してあったが、それは画像の外を前景とみなすので、縁の近くの孤立画素から角の楔が生えていた(20×20 の (1,1) の 1 画素が `reg_close` a=1 で 10 画素)。いまはどれも、余白 24 の画像で同じ op を当てて切り戻したものと画素まで一致する。兄弟: `hx_close_edges_length` は全面が前景のとき背景の代わりに先頭の前景の成分を捨てて全面 0 を返していた(`np.nonzero(sizes >= n)[0][1:]`)ので直した。値が変わる: 縁に接する(または縁の近くの)前景を持つ入力。
- P4 距離を測る相手が画像に無い縮退入力: `dist_transform` / `distance_transform`(全面が前景)と `closest_point_transform`(前景なし)は一様 1.0(どこも最遠 = 正規化 1.0、`xsp_chamfer_dist` / `cv_dist` と同じ)。`dist_transform_abs` は一様 0(「距離場なし」。空の領域は正当な入力なので例外にしない —— 0 を距離として読まず、相手の有無は入力側で確かめる)。以前は `distance_transform_edt` が画像の外の (-1, 0) に相手があるかのような斜面(左右の反転で値が変わる)を、`cdt` は一様 -1 を返していた。兄弟: `get_region_thickness` と `r2_inner_circle` は領域そのものの量なので画像の外を背景とみなす(余白 1 で測る)。値が変わる: 上の縁に接する 30×70 の矩形の太さ 60 → 30、全面の 60×80 は 198.4 → 60、全面の 20×30 の内接円は画像全体 → 半径 10 の円。
- P4b `dist_transform_abs` の説明の例 `np.ones((3, 3))`(背景なし、実値 2.236)を背景に囲まれた正方形(中心 2.0 / 9×9 で 5.0)に直した。
- P5 `xsk_blob_doh` がどの設定でも 0 個だった: しきい値を LoG / DoG と共通の 0.02〜0.17 で振っていたが、DoH の応答(スケール正規化したヘッセ行列式)は 1 桁以上小さい。DoH だけ `0.001·100^b`(対数、b=0.5 で skimage の既定 0.01)に。σ=3 / 6 のガウス斑点 5 個を skimage の既定と同じく 5 個と数える。`xsk_blob_log` / `xsk_blob_dog` は変えていない。
- P6 skimage の構造テンソル / ヘッセ行列系が画像の外を 0 で埋め(`mode='constant', cval=0`、`corner_harris` / `corner_foerstner` / `hessian_matrix_det` には mode の引数が無い)、一様な画像でも枠に明るさの段差の偽応答が出て正規化を支配していた(内側の値まで背景の明るさで変わる): `sk_corner_harris` / `points_harris_binomial` / `points_foerstner` / `sk_hessian_det` / `xsk_hessian_eig` / `sk_shape_index` / `xsk_struct_coherence` / `xsk2_corner_kr`。鏡映の余白(scipy の `reflect`)で包んで切り戻す共通の `backend_safe._reflect_padded` を足した。いまは一様な画像で定数、明るさ +0.1 で 1e-6 以内に不変。`sk_hessian_det` は厳密な行列式(`approximate=False`)に: skimage の既定の箱フィルタ近似は核の和が 0 でなく、一様な画像でも明るさの 2 乗に比例する応答を返していた(実画像で厳密解との相関 0.08、厳密版の方が速い)。値が変わる: 8 本とも、特に縁の近くと正規化後の全体。
- P7 Perona–Malik 系の差分が `np.roll` / `torch.roll` の周期境界で、右端の列が左端の列と拡散していた: `anisotropic_diffusion` / `coherence_enhancing_diff`(同じ実装)/ `alife_perona_malik` / `dl_aniso_diffusion`。縁を複製(Neumann、縁を越える流れは 0)に。`ph_perona_malik` は元から巻かない。兄弟: `monotony` の 8 近傍の比較も反対側の縁の画素と比べていた(左端の明るい列の画素が 6/8 → 3/8)。直さなかった兄弟: `lowpass` / `highpass` / `bandpass`(FFT の周期性そのもの)、`hx_*` の `np.roll` を使う 4 本(循環を docstring に明記済み)、`gradient_domain_reintegrate`(周期の Poisson 解法として設計・明記)。値が変わる: 縁から反復回数以内の画素。
- P8 中心基準の変換の中心を画素中心の規約 ((H-1)/2, (W-1)/2) に(以前は H/2 で、中心の点が 1.3 倍で 0.15 px ずれ、180 度回転と可換でなかった): `zoom_image_factor` / `zoom_region`(と同じ実装の `zoom`)/ `affine_trans_image` / `affine_trans_region`、兄弟の `rescale_img` / `affine_warp`(ops)、輪郭の幾何(`affine_trans_contour_xld` ほか `_sh_xld` の affine / projective / polar)、`hx_crop_contours` / `hx_polar_trans_inv` / `hx_radial_distort_contour`、`polar_trans_image` / `polar_trans_image_inv` / `xcv2_warp_logpolar` の極の中心。`polar_trans_image` は補間の旗が抜けて最近傍(`WARP_POLAR_LINEAR` = 0)になっていたので双線形に(依存の説明と HALCON の `polar_trans_image` は双線形)。中心について回転対称な像の展開の角度方向の揺れ 0.25 → 0.006。既存テスト `test_rescale_img_default_b_is_bit_identical_to_the_old_cubic_default` は「旧」の式に H/2 の中心を写していたので、補間次数を固定する目的はそのままに中心を (H-1)/2 にした。
- P9 `zoom_image_size` を角合わせから画素中心合わせ(`cv2.resize` / `skimage.transform.resize` と同じ、出力の画素 o ↔ 入力の (o+0.5)·H/Ht − 0.5)に。1/2 縮小で 0.5 px 上にずれ、縦の傾斜の平均が 0.4921(真値 0.5)だった。`cv2.resize(INTER_LINEAR)` と 1e-6 以内で一致(`f2_gauss_pyramid` は直済の兄弟)。
- P10 `kirsch_dir` / `robinson_dir` の同点(2 方向の応答が数学的に等しい画素)が浮動小数の丸めで決まり、明るさに 0.1 足すだけで 18 画素の方向が変わっていた。最大との差が丸めの桁(入力の大きさに対する相対 1.6e-8)の方向を同点とみなし、小さい番号を選ぶ。整数の厳密な畳み込みで同点を小さい番号に決めた参照と画素まで一致し、明るさの足し算で変わらない。値が変わる: 同点の画素(平らな斜面など)。
- P11 `cv_corner_harris` の `blockSize=2`(偶数の窓)は中心が半画素ずれ、応答が右下へ 0.5 px 片寄っていた(正方形の 4 隅の極大の中心 20.0、真値 19.5)。奇数の 3 に。応答の場は 180 度回転と可換になった。値が変わる: 全画素(窓が 2×2 → 3×3)。
- 疑い(再現したので直した)`zero_crossing`: 符号が変わる 4 近傍の対の上 / 左の画素に固定で印を付けていて、像を反転すると線が 1 画素ずれた。ラプラシアンが 0 に近い方(同じなら両方)に付ける。上下・左右の反転と転置に厳密に可換。
- 疑い(再現したので直した)`ph_total_variation_flow`: 前進差分の勾配 + 後退差分の発散の 1 組だけで、反転で最大 0.15 変わった。4 通りの組(列 × 行の向き)の平均に。反転・転置に可換(1e-16)、雑音除去の誤差は旧と同じ(RMSE 0.0310 / 0.0489 / 0.0819、a = 0.25 / 0.5 / 1.0、b = 0.5)。
- 疑いのうち直さなかったもの: `sk_tv`(反転で 0.007〜0.009 変わるのは skimage の Chambolle の前進差分そのもの)、`xkor_clahe`(1.8e-7 = float32 の丸め)。`polar_trans_image` の中心は P8 で直した。

### 修正 — 敵対的検証 2026-11-05 第 2 巡(imageops)

- P2 `compactness` の説明文が「HALCON は `max(1, C)` と下で切るが、ここでは切らない」と書いていたが、実装(`_halcon_compactness`)は 2026-09-26 の後の便から HALCON と同じ `max(1, C)`。HALCON 23.11 の `compactness` の説明(「C = max(1, C′)」「clipped to 1.0」、表明 `Compactness >= 1.0 || Compactness == 0`)で実装が正しいことを確かめ、説明文と `docs/hardening/compactness-saturated-at-one.md` を直した(値は変わらない)。
- CI(PR #266)で出た取りこぼし: GPU(accel)の kernel を CPU の新しい規約に揃えた —— `affine_trans_image` / `affine_warp` / `affine_trans_image_size` / `zoom_image_factor` / `rescale_img` の中心を (H-1)/2 に(P8)、`zoom_image_size` を画素中心合わせに(P9)、`anisotropic_diffusion` / `coherence_enhancing_diff` の差分を縁の複製に(P7)。parity の許容は変えていない。`dist_transform_abs` の「相手が無い」入力は拒否をやめて一様 0 に(空の領域は正当な入力 = 空入力の門・契約電池と両立)。P7 でタイル可能になった `anisotropic_diffusion` / `coherence_enhancing_diff` / `monotony` を `scale._NOT_TILE_SAFE` から外した。

### 破壊的変更(Breaking) — 敵対的検証 2026-11-05 第 2 巡(colour)

- K1 `color_transfer(method="reinhard")`: 標準偏差が `1e-6 × max(1, max|値|)` 以下のチャネルを「一定」として `MetricContractError`(以前は絶対 1e-12)。無彩色の src を `space="lab"` で渡すと拒否される(以前は a*/b* の丸め屑を数百万倍して a* −24〜61 の偽の色を返した)。`method="histogram"` では同じチャネルを参照の平均へ写す(値が変わる。厳密に一定な入力と同じ結果)。
- K2 `driveenv.tone_map`: NaN / Inf の輝度は `ValueError`(以前は NaN の画素を返した)。
- K3 `optics.mueller_apply` / `stokes_analyze`(スカラー・場)、`polar_gpu.mueller_apply_batch` / `stokes_analyze_batch`: DoP > 1 の Stokes ベクトルをどの強度の桁でも拒否する(以前は S0 ≤ 1e-12 の桁で受理し dop = 1.0 にクリップ)。場は場の最大 S0 の 1e-12 倍の丸め屑だけを許す。
- K6 `imgmetrics.linear_to_srgb`: `[0, 1]` の外(許容 1e-6)と NaN / Inf は `MetricContractError`(以前は黙って切り詰め)。委譲先 `gfx2d.linear_to_srgb` と対の `srgb_to_linear` に揃えた。`lab_to_rgb` の色域外の切り詰めは従来どおり。
- K7 `imgmetrics` の色の入口(`rgb_to_xyz` / `rgb_to_lab` / `srgb_to_linear` / `delta_e_map`、`colortransport.color_transfer` など `_to_unit_float` を通るもの): `int8` / `int16` の負の値は `MetricContractError`。
- 疑い `filmoptics.film_color` の `hue_deg`: 彩度 C* ≤ 1e-6 の無彩色は NaN(以前は丸め屑の向き)。
- 疑い `hdrfusion.hdr_merge(response=None)`: `uint8` の系列は 256 段(以前は系列の最大値 + 1 で、未飽和の系列でも最も明るい画素を飽和扱い)。値が変わるのは最大値が 255 未満の `uint8` 系列だけ。

### 修正 — 敵対的検証 2026-11-05 第 2 巡(colour)

回帰は `tests/test_redteam2_colour_2026_11_05.py`(真値・閉形式・skimage / colorsys・旧版との突き合わせ)。

- K1 `colortransport.color_transfer` の一定チャネルの床を相対量に。屑の出所(`imgmetrics` の sRGB→XYZ 行列の Y 行和 1.0000001 と白 Y = 1)は IEC 61966-2-1 の 7 桁の行列そのものなので変えない(変えると全ての Lab の値が 1e-5 の桁で動く)。`gaussian` は元から相対床(分散で 1e-12)。
- K2 `render_tonemap.tonemap_aces` が 1e154 以上で NaN(`x*x` の溢れ)、`tonemap_reinhard(exposure=10)` が 1e308 で NaN、`white` が 1e-154 未満で `w*w` の下溢れ。1 に写る点より上で頭打ち(通常域の値は旧版とビット単位で同じ)。兄弟: `driveenv.tone_map` の 1e307 × exposure 10 で inf / NaN → 溢れる桁は色の比を直接返す(それ未満はビット単位で同じ)。
- K3 Stokes の実現可能性の絶対床 `+1e-12` を相対に(`optics._require_stokes` / `_mueller_apply_field`、`polar_gpu`)。兄弟: `sqrt(S1²+S2²+S3²)` が |S| < 1e-154 で 0 に下溢れ(DoP 0)、> 1e154 で inf(物理的な状態を拒否)→ その桁だけ `hypot`(通常の桁はビット単位で同じ)。
- K4 `photometric.photometric_stereo` のアルベドの退化床を `1e-8 × max|I|` に(以前は絶対 1e-8 で、強度 ×1e-8 で全法線 (0, 0, 1)、球で 74.5° 外れた)。兄弟: `specularity.photometric_stereo_robust`、GPU 核 `accel_typed.k_photometric`。
- K5 `color_pca.trans_from_rgb(..., "hsv")` / `apply_color_trans_lut` が無彩色で H = 2/3(分岐の上書き順)、`mx − mn + 1e-12` の絶対床で小さい値の H / S が歪んだ。skimage と 1e-12 で一致。兄弟: `driveworld._rgb_to_hsv` の 1e-12 の床を厳密な 0 に。
- K6 上記(Breaking)。repo 内でこの入口に HDR を渡す呼び出しは `lab_to_rgb` だけ(HDR を扱う例は `gfx2d` 側を露光・clip で収めてから呼ぶ)。
- K7 `int32` / `int64` / `uint64` の拒否文が「整数 dtype であれ」と自己矛盾していた。満の値が dtype から決まらないので最大値で割らない方針を明文化し、値が `[0, 1]` のとき(Python の整数リスト `[1, 1, 1]` など)だけ従来どおり通す。
- K8 `annotate._luma_field` の docstring を実装(sRGB の伝達関数を外す、灰 0.5 → 0.214)に合わせた(コードは変えていない)。
- 疑い `quatimage.monogenic_orientation` / `monogenic_metrics` が `np.mod(-1e-17, π)` の丸めでちょうど π(約束は `[0, π)`)→ 0 に戻す。`filmoptics.film_color` の `hue_deg` が丸めで 360.0 → 0 に戻す。

### 破壊的変更(Breaking) — 敵対的検証 2026-11-05 残件

- L2 `ph_total_variation_flow` の値が変わる: `b` が選ぶ忠実度 lam が 0.02〜0.22 から 10〜30 になった(`b=0` が最も強くならす)。`a` は従来どおり反復数(1〜80)。a が大きいほど出力が真値から離れていく振る舞いは無くなり、a ≈ 0.5 より先はほぼ同じ出力(ROF の最小点)になる。
- L3 MCP `fullseye_find_ops` の `limit` は、どの値でも提案の総数(op + レシピ)。レシピは最大 `find_ops_recipe_max`(2)件で op の枠を必ず 1 つ残す。既定値 7 以外を渡した呼び出しで op の件数が変わる(例 limit 8: 以前は op 8 件を引いて提案は op 8 件、いまは op 6 件 + レシピ 2 件)。limit 1 はレシピを返さない(以前は op 1 件 + レシピ 1 件を返し、提案は op 1 件)。既定(limit 省略・limit 7)は 1 件も変わらない。

### 修正 — 敵対的検証 2026-11-05 残件

回帰は `tests/test_redteam_leftovers_2026_11_05.py`(真値・不変量・独立実装と比べる)。

- L1 角度を `(−π, π]` に折る内部関数 2 本が約束の値域を守っていなかった(`fringe.wrapped_phase` を `(−π, π]` に直したときの兄弟)。`complexops._wrap` は `np.round` の偶数丸めで `−π` を `−π` のまま、`3π` を `−π` にしていた。`carpath._wrap` は floor の式で `π` を `−π` にしていた(値域が `[−π, π)`)。どちらも floor で折ってから `−π` 以下を `+2π` する形(drivecourse / drivetown の `_wrap` と同じ)。呼び出し側は全部モジュールの中で、`phase_unwrap` の結果は変わらない(同じ位相を `+π` と書いても `−π` と書いても展開が同じことを門にした)。Reeds-Shepp / Dubins の経路長は 1,445 点の格子(π の境界を含む)で修正前と全部一致(対称な候補が拾っていた)。兄弟: `[−π, π)` を返す `drivecommonroad` / `itof` / `moirealign` / `ultrasound` の `_wrap` と examples の 2 本は値域を約束しておらず、呼び出し側は差の絶対値か小さな差にしか使わないので変えない。`residue._wrap_signed` は `[−p/2, p/2)` と書いてあり、そのとおり。
- L2 `ph_total_variation_flow` は反復を増やす(a ≥ 0.5)と雑音除去にならず、a=1 では誤差が雑音の入力より大きかった(正方形 + 端の帯・σ 0.05・b=0: 入力 0.050、a=0.1 で 0.019、a=1 で 0.067)。原因は時間刻みの安定条件でも発散でもなく(1 歩の変化は減り続け、雑音の無い入力でも a=1 で RMSE 0.067 = 明るさの偏り)、忠実度 lam が弱すぎたこと: 時定数 1/lam(4.5〜50)が走る時間の全体 80 × 0.008 = 0.64 より桁で長く、忠実度が効かないまま純粋な TV flow が一定値へ流れていた(正方形の中が 0.70 → 0.67、幅 8 px の帯が 0.10 → 0.13)。lam を 10〜30 に(dt·lam ≤ 0.24 で安定、lam·80·dt ≥ 6.4 で最小点に着く)。門: 区分定数 3 枚 × σ 2 通り × b 3 通りで、a を 0〜1 に振った誤差がどこでも入力の 3/4 未満、a=1 が途中の最良の 1.25 倍以内、上がり幅が入力誤差の 1/8 以下、a=0.8 と a=1 の出力の差 < 1e-3、雑音の無い入力の RMSE < 0.025。兄弟: `dc_structure_texture`(`backends_decomp._tv_structure`、Chambolle の双対法)は a が強さ(weight)で反復は固定 120 回なので同じ形ではない。`ph_heat_flow` / `ph_mean_curvature_motion` / `ph_perona_malik` は忠実度項を持たない拡散で、a(時間)とともにならしが進むのが仕様。
- L3 MCP `fullseye_find_ops` の `limit` が単調でなかった: "edge detection" で limit 5/6/7/8 → op 5/6/5/8 件。`limit` が既定値 `find_ops_k`(7)と等しいときだけ op の枠を 7 − `find_ops_recipe_max`(2)= 5 にし、それ以外は op を limit 件引いていた(提案は limit 件で切るので、レシピは既定値のときしか提案に入らなかった)。レシピの枠 = min(`find_ops_recipe_max`, limit − 1)、op の枠 = limit − レシピの枠 に一本化した(limit だけで決まるので単調)。道具の schema は変えていない(minimal プロファイルの予算 1500 に残り 3 トークン)。意味は `docs/MCP.md` の表に書いた。門: 2 つの問いで limit 1〜12 の op 件数・提案件数が減らず、前の候補が入れ替わらず(後ろに足されるだけ)、提案件数 = limit、既定 = limit 7。兄弟: `fullseye_search_ops` の `limit` は op の件数だけでレシピを混ぜないので同じ形ではない。

### 破壊的変更(Breaking) — 1.0 前の修正 2026-11-05(t8-flake)

- `fsthreads.for_decomposition` / `fs.blas_threads` の `as` で受ける値は、**掛けた後に BLAS の現在値を
  読み直して**上限以下になっているときだけ `True` になる。以前は設定が黙って捨てられても `True` と答えた。

### 修正 — 1.0 前の修正 2026-11-05(t8-flake)

- threadpoolctl 3.8.0(2026-11-05 公開)から、pthreads / Windows 版 OpenBLAS の上限は最初に設定した
  スレッド(制御スレッド)からしか変えられず、他のスレッドの設定は黙って無視される。`fsthreads` は
  limiter を文脈の外で持つので制御が解放されず、(1) 主スレッドで一度使った後は別スレッドの文脈が全部
  素通し(CI shard 5 の `{'A_inside_with_B': 4, 'B_after_A_left': 4}`。偶発ではなく 3.8 では毎回)、
  (2) 生きている worker が先に入ると全部抜けた後もプロセスが 1 スレッドに固まった(24 -> 1)、
  (3) 利用者自身の `threadpool_limits` も別スレッドから効かなくなった。上限を掛け替えるたびに鍵の下で
  `OpenBLASController.clear_controlling_thread(force=True)` で制御を取り、終わったら手放す
  (3.7 以前には無い API なので、有るときだけ使う)。回帰テスト `tests/test_fix_t8_flake_2026_11_05.py`。

### 破壊的変更(Breaking) — 敵対的検証 2026-11-05 第 2 巡(state)

- T6 GPU の経路(`apply(..., device="cuda"/"auto")` の単 op、`accel.run_batch` / `accel.run_pipeline`、`accel_vol.run_batch_vol` / `run_pipeline_vol`)で値が変わる: `b > 0.5` が端の扱い(nearest / constant / wrap)・構造要素(十字 / 円板 / 線)を選ぶ op(`fast._KNOB_B_OPTIONED` の 18 本と `vol_gaussian`)は core で答える(以前は kernel が `b` を無視して reflect / 正方形のまま計算し、`device="cpu"` と a=0.5 で median 0.528・mean_box 0.311・gaussian 0.265・gdilate 0.424・gerode 0.417・gopen 0.417・gclose 0.405 違った)。`b <= 0.5` は従来どおり kernel(速さも答えも変わらない)。
- T7 `noise > 0` で `seed=None`(既定)のまま呼ぶと `ValueError`("noise needs an explicit integer seed"、lockin / photoncount と同じ規約): `acoustics.synthesize_bearing_signal` / `synthesize_speed_ramp`、`fringe.synthesize_fringes`、`granular.heap_synth_cone` / `discharge_synth`、`scoop.scoop_synth_side`(以前は `default_rng(None)` で呼ぶたびに雑音が変わり、公開値が再現しなかった)。雑音なしの呼び出しは従来どおり seed 不要。
- T9 `HankelPlan(order, n)` の配列(`jk` / `Jp1` / `T`)へのその場の書き込みは `ValueError`、属性の代入・削除は `AttributeError`(共有の写しなので)。書き換えたいときは `plan.T.copy()`。

### 修正 — 敵対的検証 2026-11-05 第 2 巡(state)

回帰は `tests/test_redteam2_state_2026_11_05.py`(真値は `device="cpu"` の core、合成器は 2 回呼んで一致するかの不変量)。

- T6 accel の kernel が `b` の新しい選択肢を黙って無視していた。`accel._b_falls_back` / `accel_vol._b_falls_back` を足し、CPU の高速 twin(`fast.apply_fast`)と同じ判定で core へ回す。`api._try_accel` は kernel を起こさず `_NOACCEL`(台帳に何も残さない、`device="cpu"` と 1 ビットも同じ)、常駐パイプラインは区間の途中でもその段だけ core で計算して戻す。`accel.parity("cpu")` が許容 5e-3 を超えていた 5 本(gerode / gdilate / gray_opening_rect / gray_closing_rect / gauss_filter)は全部 0 本になった —— 門は緩めず、kernel が写せない入力を kernel に渡さない形。兄弟: `accel_vol` の `vol_gaussian_g`(`b > 0.5` で 0.42 違った)を同じ形で直した。`vol_median_g` 等は `b` を使わない。`accel_label` の領域 op は `b` を端・構造要素に使わない。
- T7 合成器 6 本の seed の規約を揃えた。呼び出し側(examples・PoC・tests・tools の 105 か所)は AST で全部当たり、雑音つきで seed を渡していない呼び出しは無かった。兄弟: `seed=None` 既定で乱数を引く関数を AST で全部当たり、`driver_style`(None = 名目値で乱数を引かない)、`mathnumerics.low_discrepancy`(random は既に拒否、Sobol は None で非スクランブル = 決定的)、`astrostack.synth_starfield` の `field_seed` / `coherent.laser_line_coherent` の `noise_seed`(None は seed / 0 に倒れる)、examples の `render` / `make_series` と tools の `scene_weld_xray_porosity`(None = 雑音なし・既定の seed)は決定的で変えない。
- T8(依頼時は未再現の疑い、再現した)`fsthreads` の BLAS 上限: スレッドを跨いで文脈が交互に入る/抜けると、B の上限が A の退出で外れ(2 -> 24)、全部抜けた後もプロセスが A の上限 1 に固まった(24 -> 1)。文脈ごとに threadpoolctl の `limit` を重ねていたのを、プロセスで 1 つの受け台帳(鍵つき)と limiter 1 個に替えた。効く上限は「効いている文脈のうち最後に入ったもの」、最後の文脈が抜けたら元の値。単スレッドの入れ子は従来どおり。
- T9(依頼時は未再現の疑い、再現した)`mathtransforms.HankelPlan`: `lru_cache` で全員に同じ物を返すのに書き換えられ、1 人が `plan.T[0, 0] += 1` すると plan を渡さない別の `hankel_transform` まで変わった(最大 0.95)。配列は読み取り専用、属性の代入・削除は `AttributeError`。

### 破壊的変更(Breaking) — 敵対的検証 2026-11-05 第 2 巡(claims)

- D3 レシピ「Accept — probing error ... PF and PS」の門: `approx pf_max ± 0.16` / `approx ps ± 0.01` を、標本の真値に持たせた幅の `between` へ(雑音 0 は PS ±1e-9・PF [0, 1e-9]、σ = 0.02 は PS ±0.5σ・PF [2σ, 8σ])。以前は雑音 0 で PF 0〜0.32 mm、σ で 16σ まで通していた。標本の `truth` に `ps_lo` / `ps_hi` / `pf_min` が増えた。兄弟: Sobol の S1 の門 atol 0.03 → 0.01(variant 1 の s1_2 = 0.024 を 0 と区別できなかった)。
- D6 成熟度台帳(`docs/maturity.json`): `validated-public-real-data` は、例が**門と同じ条件(手元のキャッシュ無し)で実データを読んだ**ときだけ。実データの例の行に `real_data_read_in_gate` / `real_datasets_read` が増え、記録の無い実データ例は `MaturityError`。実データが CI に無い例(章を飛ばして記録を印字する)を裏づけにしていた能力は `verified-synthetic` に下がる。記録は `docs/real_data_runs.json`(`tools/record_real_data_runs.py` が測る)、例は読んだ所で `realdata.mark_read()` を呼ぶ。
- D7 `maturity.json` の `example_execution.not_run_by_any_gate` は定数 0 だった → ディスク上の例から数える(台帳の外の `examples2d.EXCLUDED` を含む)。`scripts_on_disk` / `excluded_from_the_registry` / `excluded_but_run_by_a_named_test` / `not_run_by_any_gate_reasons` が増えた。

### 修正 — 敵対的検証 2026-11-05 第 2 巡(claims)

- D1 `illusion_cafe_wall` の docstring(6 言語の訳も): 錯視が消えるのは shift = 0(揃う)と 1.0(ただの市松)、最強は半タイルの 0.5(既定値)。以前は「0 か 0.5 で消え 0.25 が最強」。兄弟: `poc_calipers_under_illusion` の格子を 0〜0.5 から周期 1 つぶんの 0〜1(9 通り)へ、外れたずらし量は図説に手で書かず格子から出す。
- D2 HALCON 対応数の内訳: `halcon_coverage.analyze` が `covered_by_source`(registry の `Op.halcon` / perception facade / 型つき台帳の互いに素な 3 集合)を返し、`docs/HALCON_COVERAGE.md` と `docs/HALCON_PARITY.md` の見出しは生成器がその内訳を書く。以前は「via `Op.halcon`, from 947 registry ops」「= 1016 evolvable registry ops」と書き、registry 由来は 388 だった(数は 1017 / 1016 のまま)。
- D4 / D5 / D8 / D9 手書きの数: README の MCP の道具の数(9、実物は full 22 / minimal 10)、ABI の扉の台帳 op 数(2,683、冒頭は 2,846)、★設計判断の数(606、`design_notes.json` は 1638)、docs/README 6 言語の OPERATORS.md の行(897 / 48 カテゴリ)、能力ノートの「op が 931 本」、README の「151 exhibits / op demos」(記事の館の図説の数で、展示ディレクトリの数ではない)を、数を書かない形にした。
- D5b `docs/README*.md` の「型つき台帳 N/M」: 分母を `typed_catalog.catalog()`(連鎖ファザーと registry の橋の型カタログ)から、`list_ops` の ledger 層(= `OP_INDEX.json` の ledger 層)へ。2820/2832 → 2846/2846。
- D6 README の T-LESS の段落: データの無い機械(CI)では 2026-11-01 の実行記録を印字するだけで、成熟度台帳は実データ検証に数えないことを書いた。
- 小: `docs/capabilities/water-transparent-media.md` の印字値のコメント(1.371 → 1.37)、`docs/KNOWN_ISSUES.md` 32-2・32-3 を 32-16 と同じ作法で解消済みに。
- 回帰の門: `tests/test_redteam2_claims_2026_11_05.py`(数え直しと照合、手書きの期待値を持たない)、`tests/test_poc_scripts_run.py` は台帳が「実データを読む」とする例が実走でも印を出すかを照合、`tests/test_maturity.py` は `not_run_by_any_gate` を定数 0 でなく数え直しと照合。

### 破壊的変更(Breaking) — 敵対的検証 2026-11-05(io)

回帰の門は `tests/test_redteam_io_2026_11_05.py`(真値・仕様の不変量・astropy / mrcfile / pynrrd / openpyxl と照合)。op の宣言・型名は変えていない。

| 項目 | 分類 | 何が変わるか |
|---|---|---|
| I4 `astro_fits_read` の BITPIX=64・BZERO=2^63 / BITPIX=8・BZERO=-128 | 型・値 | float64(2^63+1 → 2^63)だったのが uint64 / int8 の整数で正確に。`astro_fits_write` は int8 / uint64 も同じ規約で書く(以前は拒否) |
| I5 `astro_fits_write` のヘッダの float | 出力 | `%.15G` から最短往復の `repr`。0.30000000000000004 が 0.3 に、5.0 が整数カードの 5(読むと int)になっていた |
| I9 `nrrd_read` の meta に `space`(teem の正規名、無ければ `None`) | 型 | 返る dict にキーが 1 つ増える。`nrrd_write` は meta の `space` を受け、与えると `space dimension:` の代わりに `space:` を書く。未知の名前・次元違い・両方の行があるファイルは ValueError |
| I10 `ome_tiff_write` が書いた axes を MapAnnotation(名前空間 `fullseye/ome-tiff/axes`)に残す | 出力・shape | OME-XML とバイト列(UUID)が変わる。`ome_tiff_read` は長さ 1 の軸を戻す(以前は ZYX(1,3,4) が YX(3,4) で戻った)。記録と TIFF の軸が合わなければ ValueError |
| I11 `ome_tiff_read` が Pixels の `Type` と画素の dtype の不一致を拒否 | fail-closed | 以前は通していた |
| I12 `volio.write_volume` が不正な幾何(spacing が 3 つの有限な正でない・origin が 3 つの有限でない・direction が有限な非特異 3×3 でない)を拒否 | fail-closed | 以前は ITK の既定値(か NaN)で黙って書いた。形式に依らず書く前に ValueError |
| I13 OFF の 4OFF(同次座標)を x/w で読む | 値 | 以前は w を捨てた。w = 0 は ValueError |
| I15 `mesh_write_obj` が参照されない頂点・表裏 2 枚の三角形を受ける | 受理 | 以前は "vertex normal is undefined"。参照されない頂点には vn を書かず、打ち消す頂点はその角だけ面の法線 |
| I16 `mesh_write_ply` の整数の属性を整数の PLY 型で、`mesh_read_ply` はその整数 dtype で返す | 型・fail-closed | 以前は double(2^53 超が丸まる)/ 読みは float64。int32 / uint32 に入らない int64 は ValueError |
| I17 `jsonio` の binary(b64f64)経路で float32 / float16 を元の dtype に | 型 | 以前は float64 で返った(readable と食い違い)。宣言 dtype に入らない偽造 envelope は ValueError |
| I19 `xlsxio.save_xlsx_report` の文字列は常に文字列型 | 出力 | `=` 始まりが数式になっていた(CWE-1236) |
| I21 `ops._c`(codegen の C 出力)のノブの literal | 出力 | `%.6f` から float32 の最短 decimal。生成 C の文字列が変わり、閾値判定が Python と一致する |
| I22 `write_pfm` の scale | 出力 | `%f` から `repr`。1e-07 が `0.000000`(読めない)になっていた |
| I23 `imgio.save_ply` の座標 | 出力 | `property float` + `%g`(6 桁)から `property double` + `%.17g` |
| I24 `table_read_csv` の空欄のある 2^53 超の整数列 | 型 | float64 に丸めていた。空欄を mask した int64 / uint64 の `MaskedArray` で返す |
| I26 `mesh.write_points` の 0 点の `.xyz` | 出力 | 0 バイトだったのが `# 0 points (x y z)` の 1 行。注釈だけの `.xyz` を `read_points` は (0, 3) で読む |
| (追加の探針)`archive_extract` / `archive_create` の Windows 予約名 | fail-closed | COM0 / LPT0 / COM¹²³ / LPT¹²³ / CONIN$ / CONOUT$ も拒否(以前は CON/PRN/AUX/NUL と COM1-9 / LPT1-9 だけ)。tar.xz の作成は先頭以外の成分(`data/CON.txt`)も検査する |

### 修正 — 敵対的検証 2026-11-05(io)

- I6 FITS の自由書式の文字列(開き引用符が 11 桁目より後、FITS 4.0 §4.2.1.2)を読む。
- I7 `em_mrc_write` が NVERSION=20140(word 28)を書く。`mrcfile.validate` が通る。
- I8 NRRD の型名 `signed long long` / `signed long long int` を読む(teem 仕様の 40 通りの綴りを全部門に)。連続空白も畳む。
- I14 OBJ のタブ区切りの `v` / `f` 行を読む(以前は `v` 行が欠けて添字範囲外、`f` 行は黙って消えた)。
- I18 `mdio.extract_json` の fence を CommonMark 0.31 §4.5 どおりに(空の fence・`file.py` などの info 文字列・`~~~` の中の ``` ・長い fence の中の短い fence の後ろの封筒を見落としていた)。
- I25 `table_read_csv` が UTF-8 BOM を列名に含めない。
- (追加の探針・文書)`e57_write` の docstring に精度を明記: pye57 が座標・強度を E57 single(float32)固定で書くため float64 は float32 の精度で往復する(35 万 m の UTM で数 cm)。`pose['translation']` は double で正確に往復するので、大きい座標はそちらへ移す。バックエンドの制約なので値は変えず門で固定した。
- 探針を当てて欠陥が無かったもの: `lens_file_read` / `lens_file_write`(R・t・k は `repr` で正確に往復、utf-16 も可)、`motionio`(読み専用、空白類で split 済み)、DICOM(SimpleITK 経由の読みだけ、書きは範囲外)。7z / rar は 7z 実行ファイルが要る経路で、名前の検査は上の共通関数を通る。
- 兄弟で直さなかったもの: `tools/import_bodyparts3d_organs.py` の OBJ 読み(固定の公開データ専用、入力は空白区切り)、`pocviewer` の PLY 書き出し(float32 で詰めた表示データを JS 側と同じ文字列で出す双子)、`tests/test_docs_index_reachable.py` の fence 除去(文書検査の補助)、`table_write_csv` の `=` 始まりのセル(CSV は型を持たず、接頭辞を足すと往復が壊れる)。
- 既存テストの期待値の変更: `tests/test_codegen.py` の C literal の文字列(旧書式 `%.6f` をなぞっていただけ、値は同じ 1.5 / 0.5 / 1.0)。

### 破壊的変更(Breaking) — 敵対的検証 2026-11-05 第 2 巡(optics)

回帰の門は `tests/test_redteam2_optics_2026_11_05.py`(真値・不変量・独立実装と突き合わせる)。op の宣言・型名は変えていない。

- O1 `defocus_blur`(値が変わる): 手前から over 合成(前乗算の色とぼかした被覆率 α、最後に累積 α で割る)。以前は全層をぼかして足し、ぼかした重みで割っていて、合焦した不透明な手前の縁が奥のぼけに汚された(1.0 -> 0.666)。層は半開区間 `[e_i, e_{i+1})`(最後だけ両端を含む)に振り分け、境界上の深度が 2 層に重複しない。
- O2 `defocus_blur`(値が変わる): 深度 `+inf` は `z -> ∞` の錯乱円 `f²/(N(z_f − f))` でぼかす(以前は合焦距離に置き換えてくっきり写った)。NaN と `-inf` は従来どおり合焦扱い。
- O3 `echo_phase_polarity` / `sam_cscan`(値が変わる・NaN が出る): ゲートの山は**ゲート内部の局所極大**(以前は端検査なしの argmax で、表面エコーの裾のゲート端を返した。既定 100 MHz・Si 100 µm で振幅 0.063 -> 0.020)。内部に極大が無ければ `amplitude` / `t_peak`(`tof`)は NaN。新しい返り: `peak_found` / `edge_dominated`(A スキャン)、`n_no_peak`(C スキャン)。`signed_peak` は包絡線の山から半周期以内の |RF| 最大で読む(以前はゲート全体で、裾の符号を読んだ)。
- O4 `fringe_ftp_phase`(値が変わる): 推定した搬送波を DFT の整数ビンに丸めない。視野で周期的な(漏れの無い)画像だけ整数ビン、それ以外はピークの両隣 1 ビンで DTFT のパワーを細かく評価してサブビンに(7.3 px の縞で位相 RMS 0.634 -> 0.020 rad)。`info["carrier_period"]` が変わる。
- O5 `decode_fringe(ref_phase=...)`(値が変わる): 巻き込み位相の差 `wrap(wrapped − ref_phase)` を 1 回だけ展開し、大域の `2πm` は有効画素の中央値が `[−π, π]` に入る分岐に揃える。以前は計測面を展開してから参照を引いていて、展開の起点の分岐が揃わず 60 条件中 24 で高さが `k·2πm` ずれた。`ref_phase` 自体の `2πm` のずれは消える。
- O6 `modulation` と、それを使う `decode_fringe(min_modulation=...)` / `grating_three_image_retrieve`(P = N): 変調度の床を画素ごとの相対量 `|mean| > 64 eps · max_n |I_n|` に(以前は絶対の 1e-12 で、1e-13 倍した同じデータを「有効画素なし」と拒否)。兄弟: `fringe_ftp_phase` の「一定画像」判定の `max(|im|, 1.0)` の床も相対量に。
- O7 `wrapped_phase` / `decode_fringe` の巻き込み位相、`lockin_demodulate` / `lockin_phase` の `phase`、`fringe_multipath_phase_error` の `phase` / `bias`: 値域を文書どおり `(-π, π]` に(`-π` は `+π` へ)。

### 修正 — 敵対的検証 2026-11-05 第 2 巡(optics)の同型の箇所の一掃

- O1 の兄弟: `examples/poc_telecentric_metrology.py` の描画の層合成も同じ形(ぼかした重みで正規化)だったので手前から over 合成に(門 30 件 OK、読みが 0.33 -> 0.49 % 以内などに動き docstring を更新)。`examples/poc_focus_stacking.py` は穴 (d) として欠陥の存在を門にしていたので、直った側の門に反転し、合成が変わって動いた数値を測り直した(全焦点 33.69 -> 40.20 dB ほか)。
- O3 の兄弟: `signed_peak`(上記)。`test_ultrasound` の `f_min_time` の門は欠陥(裾込みの振幅)に依っていたので、裾の支配を `edge_dominated` とゲート端の包絡線で見る形にした。
- O4 の兄弟: `moirealign` は既にサブビン、`interferometry` の搬送波は許容幅つきの照合、`octscan` は窓の中心だけに使うので変えない。
- O5: `unwrap_phase_2d` / `decode_fringe` の docstring の「参照を同じ手順で展開して引けば相殺」という誤った約束を直した。
- O8 台帳の docstring の op 数・カテゴリ数: `opsinterferometry`(5 -> 6 カテゴリ)と同じ形の古い数 10 本(`opsacoustics` / `opsconngraph` / `opsdem` / `opsemproof` / `opsflyvision` / `opsmotionmag` / `opsprintpath` / `opsroughness` / `opsshape2d`、`opsoptics` は数を書くのをやめ `list_ops()` を正本に)。25 件の主張を台帳の実数と突き合わせる門を足した。

### 修正 — `nifti_read` の qform(180° に近い回転の四元数)

- 1 − |bcd|² < 1e-7 のとき参照実装 nifti1_io.c(`nifti_quatern_to_mat44`)と同じく a = 0 として (b, c, d) を正規化する。これまでは float32 の丸め屑(OpenNeuro ds000117 の磁場地図で 1.2e-8)から a = 1.1e-4 を作り、向きを 0.0125° 回していた(nibabel と行列要素で 8e-4 の差)。回帰試験は `tests/test_poc_real_file_formats.py`。

### 追加 — PoC「実物の科学データファイルを 5 形式読む」(収蔵 2026.300)

- `examples/poc_real_file_formats.py`: SDSS(FITS)・OpenNeuro(NIfTI)・EMDB(MRC)・OME(OME-TIFF)・libE57(E57)の公開ファイルを配布されたバイト列のまま読み、astropy / nibabel / mrcfile / tifffile との全画素一致と配布元の公表値で採点する。同梱は `data/fileio_real/`(SHA-256 固定、出典とライセンスは README)。E57 の原本は再配布の条件が無いので `tools/fetch_e57_bunny.py` で repo 外へ取得(`realdata.E57_BUNNY_FILES`)、CI は同梱のイトカワ形状で代える。
- 記録した穴: `em_mrc_read` は格子の起点 NXSTART を返さない(EMD-3197 で −2 = 22.8 Å)。能力ノート `scientific-data-files`。

### 破壊的変更(Breaking) — 敵対的検証 2026-11-05(stats)

回帰の門は `tests/test_redteam_stats_2026_11_05.py`(真値・不変量・独立実装と比べる。修正前のコードで 23 件が落ちることを確認)。

- S7 `fullseye.judge`: 規則の `min` / `max` / `nominal` / `tol`、数値の `eq`、`in` の要素が NaN / inf なら `ValueError`(以前は比較が全部 False で常に ok)。片側だけ見るならキーを省く。
- S1 `spc_hotelling_t2`: `mean` と `cov` を渡したら母数既知として `ucl = chi2_p(1−alpha)`(以前は描く行数 m から phase-II の F 式、m ≤ p で `inf`)。
- S2 `spc_hotelling_t2`: 既定(同じデータから推定 = phase I)の `ucl` は `(m−1)²/m · Beta_{1−α}(p/2, (m−p−1)/2)`(Tracy-Young-Mason 1992)。値が変わる(m=40, p=2, α=0.0027 で 14.60 → 10.40。小さい m では以前は警報不能)。phase I は m ≥ p+2 を要求(以前は p+1)。`mean` / `cov` の片方だけは `ValueError`。返り値に `phase` を足した。
- S3 `gum_expanded`: 非零の相関があると、相関でつながった成分を群にして Welch-Satterthwaite を組む(群の分散と群の最小自由度)。`dof_effective` / `coverage_factor` / `expanded` が変わる(等しい 2 成分・各 ν=4・r=+1 で ν_eff 32 → 4)。r=−0.95 で以前出ていた「自由度 1 未満」の `ValueError` は出なくなる。相関なしは同値。
- S4 `gum_validate`: `delta` は u(y) を `ndig` 桁に丸めてから作る(JCGM 101 7.9.2)。u=0.0996, ndig=2 で 0.0005 → 0.005、`agree` が変わりうる。
- S5 `spc_mt_unit_space` / `spc_mt_distance`: 「変動なし」の床が列の最大絶対値に相対(以前は |mean| < 1 で絶対値)。1 未満の単位の特徴が flat と判定されなくなり、MD が単位に依らない。
- S6 `mv_pca` / `mv_pls` 等(`multivar._standardise`): 「変動なし」の拒否が列の大きさに相対。F 単位の表を拒否しなくなる。
- `gum_monte_carlo` の最短包含区間: q = pM / int(pM + 1/2)(JCGM 101 7.7.2、以前は floor)。pM の端数が 1/2 以上の M で区間が順序統計量 1 つ分広がる。q ≥ M は `ValueError`。

### 修正 — 敵対的検証 2026-11-05(stats)の兄弟の一掃

`max(|x|, 1)` / `max(1, |x|)` の床を repo 全体で当たり、「データの広がり・範囲の判定に絶対の 1 を混ぜた」同型を直した:

- `multivar.feat_image_vector` の `data_range` の許容(範囲 (0, 1e-12) で許容が幅と同じだった)。
- `symmetry2d` の一様画像の判定と `symmetry_score` の床(1 未満の物理単位の画像を「一様」で拒否していた)。
- `specularity._polar_fit` の負の I_min の許容(1 未満の単位で非物理な掃引を見逃していた。`polarization_*` が拒否するようになる)。
- 残した同形: 反復の収束判定・有限差分の刻み・例の比較許容(lens*/raytrace/pod/seg* 等)は「混合の絶対/相対許容」で、データの単位で判定が反転する種類ではないので触らない。`fullseye/inspect_batch.py` の `sigma=1e-12` は sd = 0(全値が平均に厳密に等しい)のときだけで偏差が 0 なので警報に影響しない。
- `emva_pair_statistics` の 1/(2NM) は EMVA 1288 Release 4.0 Linear 式 (18) と脚注 6(NM−1 でなく NM を意図して使う)どおりで変えない。

### 破壊的変更(Breaking) — 敵対的検証 2026-11-05(geometry)

- G1 `pnp3d.pnp_ransac`: 返す `inlier_mask` / `n_inliers` / `inlier_ratio` / `rms` は返す姿勢で数え直した値(以前は当てはめ直す前の最良 6 点仮説のもので、返した姿勢で数えると 74 点 → 107 点)。当てはめ直しで合意(内れ値の数)が仮説より減るなら仮説の姿勢を返す(RANSAC の目的を悪くしない)。兄弟 G1b: `mosaic.proj_match_points_ransac`(合意なしのときの `inliers` も全 False に)・`reconstruction.match_fundamental_matrix_ransac`・`feat_shot.ransac_rigid` も同じ規則。
- G8 `reconstruction.match_fundamental_matrix_ransac` / `match_essential_matrix_ransac`: 対応 8 組未満・点数不一致・非有限・全標本で当てはめ失敗は `ValueError`(以前は 8 組未満で `F` = 単位行列を `num_inliers` なしで返し、E 側は `KeyError`)。
- G3 `transforms.point_line_to_hom_mat2d`: 回転の向きが逆だった(角を `arctan2(d[0], d[1])` で取っていた)。値が変わる: 回転は `dir_src` を `dir_dst` と同じ向きに重ねる。
- G4 `transforms.point_pluecker_line_to_hom_mat3d`: 反平行の方向で単位行列ではなく直交軸まわりの半回転を返す。
- G7 `transforms.proj_hom_mat2d_to_pose`: `H` の符号に依らず板がカメラの前(`t_z > 0`)に来る姿勢を返す(以前は `−H` で後ろ)。`caltab.find_marks_and_pose` の回避は残る(発火しなくなるだけ)。
- G9 RANSAC の縮退の床を点群の尺度に対する相対量に: `pcseg.fit_plane_ransac`・`ransac_fit.ransac_plane` / `ransac_line`・`feat_shot.ransac_rigid`、兄弟で円筒の半径の床(`pcseg.fit_cylinder_ransac`・`ransac_fit.ransac_cylinder`)。値が変わる: 座標の小さい点群(平面 3e-7 倍・直線 1e-13 倍・剛体 1e-4 倍)で外れ値込みの当てはめ / `None` に落ちず、単位スケールと同じ内れ値を返す。
- G10 `pcseg.fit_sphere_ransac`: 重心に寄せて代数球を解き、同一平面の 4 点は仮説にしない(値が変わる: 原点から遠い点群で正しい半径)。兄弟: `measure.fit_circle`(重心に寄せる、半径の床 `r² <= 1e-12` の絶対値を点の広がりに対する相対量に — 半径 1e-6 以下の円を拒否しなくなる)、`pxrd._circle_fit`。
- G11 `twoview.recover_pose`: 平面判定を「H 残差の中央値 / 点の広がり(視差に比例、既定 1e-2)」から「H と F の当てはまりの比 σ_H/σ_F(視差に依らない、既定 `planar_tol=3.0`)」へ。非平面で基線が小さい入力を拒否しなくなり(基線 0.05 でも解く)、雑音の大きい平面(σ = 2 px)は拒否するようになった。比 1.5〜3 の帯は視差が雑音と区別できず 8 点法の並進方向も 10〜160° 狂う(実測)ので拒否する側。8 点ちょうどは従来の判定のまま。
- `pose_quat.convert_point_3d_cart_to_spher`: 緯度を `atan2(z, hypot(x, y))` で(以前の `asin(z / (r + 1e-12))` は極付近で単位スケールでも 1.4e-6 rad ずれ、r = 1e-12 で 90° が 30°)。`pose_quat.dual_quat_to_screw`: 小さい回転で桁落ちしない(以前は θ = 2e-8 で θ = 0・d = 5000)。
- `calib.image_points_to_world_plane`(と `caltab.gen_image_to_world_plane_map`): 視線と z=0 平面の交点がカメラの後ろになる画素は `nan`(以前は有限の点を返した)。
- `calib.camera_calibration` / `calib.vector_to_hom_mat2d` / `transforms.vector_to_proj_hom_mat2d`: ホモグラフィを Hartley 正規化 DLT で解く。Zhang の V は各 H を `sqrt(|h1||h2|)` で揃えてから積む。値が変わる(丸めの桁、雑音つきでは条件の良い側へ): K と退化判定の比が平面座標の原点の取り方に依らなくなった(以前は物体座標に 1000 mm 足すだけで「退化」と拒否)。

### 修正 — 敵対的検証 2026-11-05(geometry)

- G2 `featmatch` の RANSAC(`ransac_fundamental` / `ransac_homography` の共通部): 内れ値率が低いと適応回数の式 `log(1 − w**s)` が 0 になり `ZeroDivisionError` で落ちていた。分母が 0・見積もりが上限超えなら `max_iters` まで回す。同じ式の兄弟は repo に無い。
- G5 `transforms.dual_quat_trans_line_3d`: 呼び先のモジュールを取り違えて常に `ImportError` だった。
- G6 `transforms.vector_to_hom_mat3d`: 剛体(倍率なし)と docstring に明記(以前は「剛体/相似」と書きながら倍率を推定しない)。HALCON の同名 op の `'rigid'` に当たる。相似は `odometry.umeyama_align(with_scale=True)`。
- 回帰テスト `tests/test_redteam_geometry_2026_11_05.py`(返した値を、返した模型で数え直した値・尺度や原点を変えた不変量・独立の計算と突き合わせる)。

### 変更(Breaking)— `plenoptic_refocus_depth` の傾き↔距離の単位を直した(2026-11-04)

- 像のずれを `slope × 角度ステップ × ピッチ` で出していた。次元から正しくは傾き × ピッチ / 角度ステップで、PoC のカメラでは 1/角度ステップ² ≈ 3000 倍小さく、測った傾きはどれも合焦距離(1.0 m)へ戻っていた。いまは復号の視点刻み(1 視点 = ピッチ/U ぶんの射出瞳)、射出瞳までの距離、Newton の式で変換する近軸の式。処方を順方向に光線追跡した視差と、理想レンズで相対 1e-6、三枚玉で 2e-4 以内で一致する(`tests/test_plenoptic.py`)。
- 値が変わる: 同じ傾きに対する `depth_m` と `depth_resolution_m`。`depth_resolution_m` の定義は「傾き ±1 の半幅」から「傾き ±1/(U−1)(全基線で 1 標本の視差)の半幅」へ。
- 新たに ValueError: `V != U` の場、視点 1 つの場、focused(2.0)の系、像点が射出瞳以遠に来る傾き。返り値に `pupil_step_mm` と `exit_pupil_distance_mm` を足した。`mla_to_sensor_mm` は読まなくなった(`plenoptic_capture` は画素→瞳を `microimage_diameter_mm` で写すので、視差はそちらで決まる)。
- PoC `poc_plenoptic_camera`: 真値の傾きを光線追跡から取り、復号したライトフィールドのピント山と比べる門を足した(以前の門は式を自分の逆で往復するだけで、+712 / 0 / −448 を真値と出しながら通っていた)。3 平面がセンサの視野に入るよう置き直し(以前は 0.6 m の面が視野の外)、真値の距離の図も主光線の幾何から作る。`inspection_texture` の目盛りの終点(画素を二重に掛けて上端まで伸びていた)と "QC 17" の文字の大きさ(PIL 既定の 11 px)を直した。図と動画は作り直し。

- `lf_plenoptic_design`(Breaking、値が変わる): 視点間の基線を `aperture/(U−1)` から `aperture/U`(U 個の瞳セルの中心間隔)へ、`focal_px_subaperture` を `f/pitch` から像距離/pitch(MLA までの距離)へ。理想レンズで光線追跡した視差と相対 1e-3 で一致。`depth_precision_mm` は f=50 mm・N=8・300 mm で 5.564 → 5.299 mm、N=4・150 mm で 0.696 → 0.530 mm、`poc_compound_eye` の設計で 9.936 → 10.060 mm、基線 0.3750 → 0.3333 mm。`plenoptic_capture` の画素→瞳は実機と違って反転しない(傾きの符号が実機と逆)ことを docstring と能力ノートに明記。

### 修正 — `plenoptic_mla_calibrate` のメモリが全ペア O(n²) だった(2026-11-04)

- 格子の基底を全ペアの差から取っていて、7200 px の白画像で 791 GiB を確保して落ちた。KD 木で 1.25 ピッチ以内のペアだけを取る形に替え、同じ画像で 230,400 個の中心を 2.4 秒で校正する。結果は従来の全ペア版と 1e-10 で一致(回転・ピッチを変えた 3 格子で門)。サブピクセルの頂点補間もベクトル化した(同じ式)。

### 文書 — `lf_depth_from_focus` の既定 `interp="linear"` の偏り(2026-11-04)

- 小数の傾きでは linear の補間ぼけが傾きを 0 側へ引く。厳密にずらした場で 7×7 視点の +0.17 が +0.019 に、cubic なら 28 例で偏り 0.0037 以内(時間は 3.75 倍)。既定は変えない(雑音のある整数傾きの場では cubic が良くない: `poc_compound_eye` の RMSE 0.010 → 0.029、他の例も linear に依る)。docstring に測定を書き、テストで数値を固定した。

### 破壊的変更(Breaking) — 外部監査 v0.9.0 の 9 件の修正で振る舞いが変わるもの

- F1 `run_pipeline` / `FullseyeEngine.run_stepwise`(`api._normalise_stages`): 段 `("op", a)` の省いた `b` は共通の `b` になる(以前は共通の `a`)。dict 形 `{"op": .., "a": ..}` と同じ答え。
- F2 `apply([x1, x2], op)`(n-ary の密な入力): 整数・bool の画像は `on_error="raise"` で `ValueError`、既定では単入力と同じく `/255`(uint8)・`/65535`(uint16)で変換して台帳に記録する(以前は整数のまま op に渡り、例外も記録もなく別の答え)。region の入力と `convol_image` の核(重みの表)は従来どおり縮めない。
- F3 値が変わる: `vector_to_similarity` の倍率(座標の単位に依存した偏りが消える)、`odometry.umeyama_align` は小さい座標でも倍率を返す(以前は `var <= 1e-12` で 1.0)、`featmatch` の最小標本の退化判定は相対量(座標 1e-6 の標本を「退化」と捨てない)。
- F4 入口の非有限値の拒否(`apply` / `run_pipeline`、方針に依らず): 入力そのものが NaN / inf のスカラー(例 `apply(float("nan"), "feature_to_img", …)`)、dict・list・tuple の中のスカラー、複素スカラー、object 配列、4 段以上の入れ子の NaN / inf も拒否する(以前は素通し)。`allow_nonfinite=True` は従来どおり。
- F5 `hand_eye_calibration` / `calibrate_hand_eye`: ちょうど 180° の相対運動を含む列を解く(以前は「単一軸」で拒否)。半回転だけで X が決まらない列は「not determined」の文で拒否する。`camera.rotation_log` は角を atan2 で取り、π の近くの軸の向きを歪対称部から取る(値が丸めの桁で変わる)。
- F6 `ransac_homography` / `ransac_fundamental`: 最終の当てはめ直しで内れ値が `min_inliers` を割るときは、合意を満たしていた RANSAC の模型を返す(以前は割った模型を成功として返した)。
- F7 `register_ecc`: 反復の上限で止まったとき、`metric` と `min_rho` の判定は返す warp で測り直した相関(以前は最後の更新前の値)。`history` は従来どおり反復ごとの値。
- F8 `ocr_classify` / `ocr_read_line`: 他のクラスも同じ距離(0 を含む)の同点は margin 1 で拒否する。`margin` は自クラスの距離が 1e-12 以下でも比で返す(以前は inf)。
- F9 `register_accuracy_map` の `by_texture` / `by_magnitude`: 4 群は排他的(`[lo, hi)`、最後だけ `[lo, hi]`)。`n` の和が集計した画素の数になり、各群の `n` と `epe_median` が変わる。

### 修正 — 外部監査 v0.9.0 の 9 件(F1〜F9)と同型の箇所の一掃

外部の検証者の報告(9 件)を実コードで 1 件ずつ確かめ、9 件とも契約違反と判定した。回帰は
`tests/test_audit_0_9_0_fixes_2026_11_04.py`(真値は閉形式・既知解から独立に作る)。

- F1 部分タプル段の補完。兄弟: `FullseyeEngine.__init__` / `unified.Pipeline` は正しく、触らない。
- F2 n-ary の密な入力に `_contract_dtype` を入力ごとに(単入力と PrecisionUnion の n-ary 経路はすでに通っていた)。
- F3 倍率の床 `var + 1e-12` を広がりで割った比へ。同じ形の絶対の床を相対量へ: `featmatch._similarity_fit` / `_degenerate_pair` / `_degenerate_affine` / `_degenerate_h`、`odometry.umeyama_align`、`fit_transform._hartley_norm` と `H[2,2]` の床。1e-9〜1e6 の 6 尺度で同じ答え。
- F4 `_nonfinite_leaf` がスカラーの葉・object 配列・32 段までの入れ子を見る。
- F5 回転の対数の 180° 特異点: π の近くは対称部から軸を取り、半回転の軸の向きは軸の符号を使わない線形解 `(I⊗Ra − Rbᵀ⊗I) vec(Rx) = 0` で揃えてから従来の Park-Martin。異なる軸の半回転を含む既知解 4 種で X を 1e-9 で戻す。兄弟: `camera.rotation_log`、`balltrack.spin_from_markers`(ちょうど 180° で NaN の ω)。`mathestimation.se3_log` は定義域 θ < π を約束して拒否しているので変えない。
- F6 当てはめ直しが合意を保つときだけ採る(`pcseg.fit_sphere_ransac` と同じ規則)。兄弟: `ransac_fundamental`。
- F7 返す warp で相関を測り直す。兄弟: `register_mi` / `register_ffd` は最後に測り直しており問題なし。
- F8 同点の比を 1 に。兄弟: `features_match` / `feat_fpfh` / `feat_shot` の比の検定は同点を落としており問題なし。
- F9 群を半開区間に。兄弟: 他の区間の集計は半開区間で問題なし。

### 破壊的変更(Breaking) — 外部検証 第 2 陣(E1〜E4・I1〜I3・G1〜G3)の修正で振る舞いが変わるもの

回帰の門は `tests/test_audit_extra_2026_11_04.py`(報告の再現 + 兄弟の掃除)。op の宣言・型名は変えていない。

| 項目 | 分類 | 何が変わるか |
|---|---|---|
| E1 `pipeline_evolve.evolve` / `evolve_params.evolve_params` の変異が `max_len` を守る(`mutate(..., max_len=5)` を追加) | 値 | 挿入の上限が 5 固定だった。既定 `max_len=4` でも同じ seed の探索経路と best が変わり得る。`max_len=0` は `()`、`max_len=1` は長さ 1 以下 |
| E2 `FullseyeEngine.run_cached` の入力の鍵が全バイトの SHA-256 + 方針(`on_error`)+ fast 切替 | 値 | 先頭と末尾 1 MiB だけ見ていて、中央 1 画素だけ違う 2 枚に古い結果を返していた。object 配列は TypeError |
| E3 `FullseyeEngine.to_python` / `to_python_staged` のノブを `repr`(最短往復)で書く | 出力 | `%.3f` で 0.123456 → 0.123 に丸めていた。生成コードの文字列が変わる。非有限は `float('nan')` |
| E4 `FullseyeEngine.run_cached` が `run` と同じ事前検査(型の連鎖・ノブ・入口の非有限)を通る | fail-closed | `otsu,invert` などを `run` は拒否、`run_cached` は実行していた。今は同じ ValueError |
| I1 readable な型付き JSON の整数リストを Python int で復元 | fail-closed | `[0, 2**63+1]`(uint64)が float 経由で `2**63` になっていた。整数 dtype のリストの float は整数値かつ絶対値 2**53 以下だけ受け、それ以外は ValueError |
| I1 の兄弟 `table_read_csv` の全整数列で 2**53 を超える値があれば int64 / uint64 で返す | 型 | float64 に丸めて返していた(ns の時刻など)。uint64 にも入らなければ ValueError。小さい整数の列は従来どおり float64 |
| I2 `nrrd_read` のヘッダ終端を行ごとに探す(最初の空行) | 値 | CRLF のファイルで本体に LF が 2 つ並ぶと本体側の `\n\n` を終端と取り違えて拒否していた |
| I3 `archive_create(..., "zip", level=)` の level が各メンバーに効く | 出力 | ZipInfo に level が渡らず常に zlib 既定(6)だった。既定の `level=None`(=9)を含め、同じ入力でも ZIP のバイト列が変わる |
| G1 `evaluation.metrics.rmse(domain="points3d")` を全経路で点ごと(行のユークリッド距離)に | 値 / fail-closed | mask・weights・`nan_policy="omit"`/`"propagate"` の経路だけ座標ごとに平均して √3 倍小さかった。行を割る mask と行内で違う重みは ValueError、omit は点ごと落とす(`reduction="none"`/`"sum"` も点単位で選ぶ) |
| G2 `evaluation.metrics.iou` / `dice` が NaN の重みを omit したあとで a・b を選ぶ | 値 | IndexError で落ちていた。全部の重みが落ちたら `empty` の方針 |
| G3 `transforms.hom_mat3d_to_pose` のジンバルロック(ry = ±90° ちょうど)を `rx = 0` 規約で分解、ry は atan2 | 値 | rx と rz を両方失い往復誤差 1.0 だった。`pose_quat` と同じ規約。ry の値は ±90° 以外でも最下位桁が変わり得る |
| G3 の兄弟 `raytrace3d._euler_zyx`(`lensfile` の COORDBRK の角)を同じ分解に一本化 | 値 | β = ±90° ちょうどで α・γ を失っていた |

### 追加 — CT のスキャン方式を 1 つの幾何で(コーンビーム FDK・ヘリカル・ラミノグラフィ・反復法)と GPU 経路

- 新モジュール `ctscan`(opstomography のカテゴリ `ct_scan`、11 op)と `tomography_gpu`(共通の核)。幾何は `ct_scan_geometry` の dict 1 つで、線源・検出器中心・検出器の u/v 軸を view ごとに持つ。投影(レイ駆動)、その厳密な転置、ボクセル駆動の逆投影の 3 つの核だけを全方式で共有し、方式が足すのは軌道と重みだけ。
- 再構成式のある方式は `fdk_reconstruct`: コーンビーム(Feldkamp, Davis & Kress 1984)、ファンビーム(等間隔・等角)、ショートスキャン(Parker 1982)、検出器オフセット(Wang 2002)、ヘリカル(検出器行の窓をボクセルごとに正規化する近似。Katsevich の厳密解ではない)、ラミノグラフィ(平行ビームは Myagotin ら 2013 の sin(傾き) の重み、コーンは同じ重みの近似)。
- 式の無い方式は `sirt_reconstruct`、`os_sart_reconstruct`(Wang & Jiang 2004)、`tv_reconstruct`(Chambolle & Pock 2011、Sidky ら 2012)。トモシンセシス、少数ビュー、制限角はこちら。`ct_dual_energy_reconstruct` は投影領域で 2 物質に分けてから再構成する(Alvarez & Macovski 1976)。
- 真値は `ellipsoid_projections`(楕円体の弦の長さの閉形式)と `shepp_logan_3d`。`<Ax, y> = <x, A^T y>` は全方式で 1e-12 未満。
- 新しい sort: `projstack`(ビュー, V, U)と `ctgeometry`。`sinostack` と軸の順序が違い、取り違えると例外でなく有限の像が返るので分けた。
- 既存の `radon_transform` / `backproject_sinogram` / `filtered_backprojection` / `sart_reconstruct` / `radon_volume` / `fbp_volume` に `device` を追加。既定の `"cpu"` は従来と同じ float64 の経路で、`"auto"` / `"cuda"` は `tomography_gpu` の単精度の経路へ渡す。VRAM を超える寸法は view とスライスに分割する。測定は `docs/perf/gpu_ct_2026-11-02.md`。

### 追加 — 光路・波長・偏光の一括計算(GPU 第 4 便)

- 新モジュール `lens_gpu`: 設計案 × 波長 × 光線を 1 つのテンソルで追う。`raytrace` の近軸、実光線、色収差、OPD、公差 MC と、`lensimage` の MTF、`lensrender` の Fresnel + `materials` の内部透過率を同じ定義で計算する。公差 MC は乱数列まで揃え、案ごとに CPU と一致する。
- 新モジュール `polar_gpu`: 実光線の各面に Fresnel 振幅を掛けて光線ごとの Jones 行列を作る経路と、`optics` / `photoelastic` / `sfpolar` の画素ごとの計算のバッチ版。
- どちらも公開 op ではなく下回りの部品で、torch が無い環境では `raytrace` / `optics` がそのまま使える。測定は `docs/perf/gpu_optics_2026-11-02.md`。

### 追加 — 工業用ビジョンの定番の演算(opsmv、47 op)と HALCON 全名の棚卸し

- 新しい台帳 `opsmv`: ステレオ(`binocular_disparity_ms` ほか)、幾何の再標本化(`map_image` /
  `rectify_to_world_plane` / `change_radial_distortion_image`)、`points_lepetit`、`get_circle_pose`、
  Golay の組と肥厚、`morph_skiz`、`filter_kalman`、カルマン背景推定、GMM / k-NN と語の照合、文字行の傾き。
- `docs/HALCON_GAP_2026-11-02.md`: 全 2,313 演算子の 4 分類。`tools/gen_halcon_gap.py` が生成する。
- 台帳 op の `halcon` 欄を `fullseye/data/halcon_ledger_map.json` から埋めた(以前は全部空)。

### 変更 — opsmv の統合で既存 op の振る舞いが変わるもの(値・署名)

- `gray_projections` は和でなく平均を返す。`gray_histo` は `[0, 1]` の外の画素を拒む。
- `filters_freq.map_image`(灰色値の LUT)を消し、`mvimage.map_image`(幾何の写像)に置き換えた。
  LUT は `lut_trans` を使う。
- `calibration3d.change_radial_distortion_image` を消し、2 つのカメラの間を除算モデルで変換する
  `mvimage.change_radial_distortion_image` に置き換えた。
- `find_ncc_models` はモデルのリストも受ける。`create_ncc_model` は空のテンプレートを拒む。

### 追加 — GPU 第 2・3 便(#240): GPU tier の台帳・HALCON OpenCL 対応行列・穴埋めの核

- `docs/perf/GPU_TIERS.md`(全 op の GPU tier 4 段、`tools/gpu_tier_rules.py`)と `docs/perf/HALCON_OPENCL_PARITY.md`
  (HALCON OpenCL 84 op の対応行列、`tools/gen_halcon_opencl_parity.py`)を regen_all の段に。
- 第 2 便: 実寸の bench で 5 倍以上だった 7 op を `accel` に。第 3 便: HALCON 48 件と required の穴埋め(採用 29 op)、
  型付き op の計算核だけを差し替える継ぎ目 `accel_seam` と入口 `accel_typed`、n-ary の GPU 経路。
  採否は `docs/perf/gpu_fill3_2026-11-02.md`(`tools/gen_gpu_fill3_report.py` が実測ログから作る)。

### 追加 — 機械的 GPU 化(`gpu_shadow`、CuPy)と許可リスト

- 既存の numpy / scipy 実装を CuPy 配列で走らせる影の層 `gpu_shadow`。GPU tier の op を掃引し
  (`tools/gpu_auto_sweep.py`)、転送込みで採用の下限を超え CPU と一致した op だけを許可リスト
  `fullseye/data/gpu_auto_allow.json` に載せる(全画素の照合で 696 件中 695 一致、plane_sweep_depth は不採用)。
  CuPy は任意依存で、無い環境では CPU のまま(`tests/test_gpu_shadow_coexist.py`)。

### 追加 — `device="auto"` の実測の損益分岐と GPU 経路の一元化(GPU 第 5 便)

- `device="auto"` は、CUDA があっても実測の損益分岐表(`fullseye/data/DEVICE_RULES.json`)で GPU が勝たない大きさ・
  許可リストに無い op・空き VRAM が `FULLSEYE_GPU_MIN_FREE_MB`(既定 2048)未満のときは CPU に残る。
  結果の `acceleration` に経路(`accel` / `allow_single` / `allow_resident` / `allow_pipeline` / `cpu`)と理由を書く。
- op の GPU 経路を決めるのは `gpu_route.route(op, context)` の 1 か所。`fullseye.explain_device` /
  `fullseye.explain_pipeline` と MCP の dry_run で、走らせる前に経路が分かる。op ノートの GPU 欄もここから書く。
- 領域の解析(連結成分のラベル付け + 領域ごとの集計、`accel_label`)と、op 自身が `device` を持つ native 経路 17 op。
- ★既定は `"cpu"` のまま(第 5 便のブランチは既定を `"auto"` にしていたが、0.9.0 の決定に合わせて統合で戻した)。

### 修正(値が変わる) — 放物面の軸の近くの光線と円錐面の交点(raytrace、第 4 便)

- `_intersect_conic` の根を安定な形(q/A と C/q)にした。k = -1 の軸の近く(A ~ 1e-8)で 7e-9 mm の桁落ちがあった。
  k != -1 は丸めの差だけ動く(two_mirror で 1.7e-8 mm・1.2e-4 波)。lensopt が丸めで converged / stalled を
  入れ替えなくなった。統合で測り直した門: レンズの収差の 3-D 教材の「軸上のスポット半径」(無収差の丸めの残り
  9.2e-12 → 7.6e-12 µm、翻訳表 8 言語)と、レンズ系の 3-D 教材の光線を描く棒の数(449 → 448)。

### 修正 — Studio の実行ワーカーの終了で GUI スレッドが永久に止まる(Linux CI で 2 回)

- 原因: ワーカー(QObject)が QThread の `started` / `finished` の受け手で、終わるスレッドの中で `deleteLater` により
  壊されていた。`~QObject` は自分の signal-slot mutex(Qt は 131 個をアドレスで共有)を握ったまま送り手の QThread の
  `disconnectNotify` を呼び、PySide の override 探索が GIL を待つ。GUI スレッドは GIL を握ったまま
  `QPlainTextEdit.setPlainText` の `QMetaObject::disconnect` で同じ番号の mutex を待つ。WSL Ubuntu 24.04 +
  PySide6 6.12.0 で 3330 反復中 3 回再現し、gdb の全スレッドのスタックで 3 回とも同じ形を確認した。
- 直し: ワーカーは queued の `invokeMethod` で起動し、QThread からの接続を持たない。スレッドが終わって `wait()` した後に
  GUI スレッドで消す(実行ワーカーとバッチワーカーの両方)。門: `tests/test_studio_worker_teardown_thread_2026_11_04.py`
  (`~QObject` が走ったスレッドと、QThread からワーカーへの接続数を数える。旧い配線では 2 件とも落ちる)。

### 統合(integrate/2026-11-04-gpu)

- GPU 一式 7 本(第 2・3 便 #240・第 8 便 CT・第 4 便 光学・第 6 便 opsmv・機械的 GPU 化・第 5 便)を 1 本にまとめた。
- ブランチ側で分類・登録が漏れていた道具と部品を、門を緩めずに直した: regen_all の未分類の実測器 8 本を EXCLUDED に
  理由つきで、公開経路から見えない部品(accel_seam / accel_typed / accel_label)を _INTERNAL に、ループの表明 13 か所に件数の 1 行。
- HALCON の名前の被覆は 1017 / 2313(第 6 便の 1033 から段 0 の部分対応 16 名を外した値)。
- 第 6 便の効かないつまみ 10 件(dead_knob)は全部、探針の入力がつまみの効く場面を作っていなかった。op の配線ミスは 0、
  免除は 0。連鎖ファズの opsmv の builder を、つまみが効く入力にした。
- 同梱の `fullseye/data/halcon_stubs.json` からベンダー文書の説明文(short_desc)を外した(作り直しで再混入していた)。
- FSIM / FSIMc の要約に「特徴類似度による全参照の画質指標」を足した(6 言語)。検索の評価集合の当たり率が master と同じ値に戻った。
- `gpu_auto_sweep` のロックが Windows 以外で一度も取れなかった(UnrealEditor の確認を pgrep でも行う)。索引の GPU tier の規則を、
  `tools/` が隣に無い置き方でも見つける。レンズの 3-D 教材の「軸上のスポット半径」は環境で桁が割れる丸めの残りなので「< 1e-6 µm」と書く。

## 0.9.0 — 2026-11-04

PyPI に出す 0.9.0。11/03 に用意した分(下の「0.9.0 として 11/03 に用意した分」、PR #243)は tag を付けず未公開のままだったので、同じ版に 11/04 の 8 本の統合(この節)を足して出す。

### 修正 — master の py3.12 / py3.14 だけで赤だった 2 件(PR の CI は py3.11 だけなので見えなかった)

- `tests/test_pipeline_engine.py::test_run_genome_is_deterministic`: `run_genome` が輪郭の dict を返すと、比べ方(`np.array_equal(np.asarray(a), np.asarray(b))`)が「真偽値が曖昧」の ValueError を投げていた。optional の backend が無い版は登録表が小さく、同じ seed でも輪郭を返す鎖が選ばれた。入れ子まで比べる形に直し、seed 40 本で画像以外の出力も必ず通す試験を足した(py3.11 でも dict を 2 本通る)。
- `examples/quickstart.py` が CI で 600 秒を超えた: 進化 30 世代だけで手元 147 秒。見せるのは 4 段が通ることなので 8 世代にした(例全体 178 → 69 秒)。

### 修正 — 完成度監査の段 0(CI・MCP・HALCON の見せ方・導入の文書)

- CI の夜間の order-shuffle: `run: >` の折り畳みでコメント行と `pip install` が 1 行に連結され、Install が丸ごとシェルの
  コメントになって何も入っていなかった(job の continue-on-error で run は緑のまま)。コメントを YAML 側へ移し、直列が
  落ちても並列は回す。新しいジョブ `order-shuffle-ran` が `tools/ci_junit_floor.py` で「走った件数 >= 10,000」を見る
  (ファイル無し・0 件・床未満は赤)。
- MCP の op カードの呼び出し例を入口ごとに正しく書く(registry は `fullseye.apply`、台帳は `fullseye.op_run` と必須引数)。
  どちらの入口でも呼べない op があれば生成を止める。`fullseye_find_ops` は MCP で実行できない op に pipeline の骨格を付けない。
- HALCON の名前は対応しているが中身が一部だけの 16 名を「対応済み」から外し「部分対応」として見せる
  (`halcon_coverage.PARTIAL` が正本、`docs/HALCON_COVERAGE.md` に表)。README に Scope 節。
- `gpu` extra に CuPy(`cupy-cuda12x>=14`、macOS 以外)。cuCIM は Linux 向けに文書で案内。`all` の行を実際の中身に直した。
- 契約負債のヘッダ件数を中身に合わせ(門 `tests/test_debt_ledger_headers_2026_11_03.py`)、
  `tools/measure_mcp_context.py --help` がファイルを書き直す件を直した(`--check` を追加)。
- docstring からリポジトリ外の絶対パスを外した(手元パスの門)。

### 変更 — kornia の下限を 0.7 から 0.9 へ(`gpu` / `all` extra)

- 0.8 系では `xkor_hessian` が内側でも最大 0.68、`xkor_clahe` が最大 0.46 ずれた(2026-10-24 の修正の節)。値の約束(golden)は 0.9.0 で取っており、CI も最新版だけを回すので、0.9 未満を入れられる制約は約束と合わなかった。CI の optional backends の行も `kornia>=0.9` に揃えた。門は `tests/test_kornia_version_drift_2026_10_24.py`。

### 追加 — 同じ処理の別実装を互いに突き合わせる門(differential testing、`docs/IMPL_DIFFERENTIAL.md`)

- 語幹が同じで接頭辞(`cv_` `sk_` `xkor_` `xsk*_` `hx_` `xg_` `tb_` …、実装・由来を表す 32 種)だけ違う op を
  数えると 190 組(`tb_X` と台帳の `X` だけの組 154、実装どうしの組 36 = 55 対)。実装どうしの 55 対を、同じ入力
  (構造画像・線分の断片・雑音入り・乱数、region・contour)・同じつまみ (a, b) で走らせて内部差を比べた
  (`tools/impl_differential.py`)。結果: 一致 8 / 近い 3 / 違う 34 / 比較不能(入出力の型が違う)10。
  違う組は全部、原因を中身で特定して表に書いた(つまみの写し方・窓の形・端・8 bit 量子化・定義の違い・名前だけ同じ
  別の処理)。「差はつまみの写し方だけ」の見立ては、つまみを揃えた 10 点で確かめた(例: `cv_median` と `median` は
  窓を揃えると差が 8 bit の 1/255 だけ、`dog` と `xkor_dog` は σ を揃えると定数倍を除いて 4e-6)。
- 命名整理 第 2 段(1 つの名前 + `impl` 引数)でまとめてよい組は 8(そのまま 4: gaussian・meijering・skeleton・
  smallest_rectangle1、一部 2: bilateral・median、つまみを揃えれば 2: unsharp・dog)。差がきっかり 0 の 3 組は内訳を
  書いた(meijering と skeleton は同じ skimage 関数を呼んでいるだけ = 独立でない)。
- `tb_` の 154 組は、つまみ k = 0 / 3/7 / 1 が台帳の関数の既定の 1/4・1・2 倍に写るかを標本で確かめた(一致 129、
  入出力の加工つきで標本外 25)。`tb_lowpass` / `tb_highpass` / `tb_local_std` / `tb_companding_mu_law` は
  同名のレジストリ op が別の関数(段 1 の C2)。
- 門 `tests/test_impl_differential.py`: 一致した組は**実装どうしをその場で走らせて**一致し続けること、違う組には
  理由があること(理由の無い食い違い・古い理由・内訳の無い差 0 は赤)、揃えた点が期待の量に収まること。
  表は `regen_all` の段(実測は optional 依存の版で揺れるので `--measure` で手回し)。op ノートには
  「同じ処理の別実装(実測)」の行が出る(`tools/opdocs.py`、6 言語の対訳つき)。

### 修正(値が変わる) — `xkor_gaussian` / `xkor_unsharp` の窓が 5x5 固定で σ を打ち切っていた

- 実装どうしの突き合わせ(新しい門 `tools/impl_differential.py`、下の「追加」)で、kornia 版の `xkor_gaussian` が
  core の `gaussian` / OpenCV の `cv_gaussian`(どちらも σ = 0.3 + 2.7a)と内部で振れ幅の 9 %(a = 0.5)〜28 %(a = 0.75)
  食い違っていた。原因は窓: `kornia.filters.gaussian_blur2d(x, (5, 5), (σ, σ))` で、σ = 1.65 でも半径 2(1.2σ)で
  打ち切られ、σ を上げてもぼけが 5x5 の箱に近づくだけだった(docstring は「σ を 0.3〜3.0 に振る」)。
  `xkor_unsharp`(`kornia.filters.unsharp_mask`、σ = 0.5 + 2b)も同じ 5x5 で同じ欠陥。
- 窓の半径を `int(4σ + 0.5)`(scipy の `gaussian_filter` の既定 truncate = 4.0)にし、端は numpy の `symmetric`
  (= scipy の `reflect`、core の `gaussian` の `b <= 0.5`)を自前で足してから kornia に渡す(4x4 の画像でも落ちない)。
  `xkor_gaussian(v, a)` は `gaussian(v, a, 0.5)` と、`xkor_unsharp(v, ·, b)` は `unsharp(v, 2/3, (0.5 + 2b − 0.5)/1.5)` と、
  **画像全体で 3e-7**(float32 の丸め)で一致する。`xkor_gaussian` の出口は [0,1] へ clip(重み和の丸めで定数 1 の画像が
  1 + 1.2e-7 になるため)。
- **値が変わる**: 両 op のほぼ全出力(窓の大きさと端の両方が変わるため)。端の規約も `reflect`(d c b | a b c d)から
  `symmetric`(d c b a | a b c d)に変わったので、`docs/op_border.json` ほか実測台帳 5 本の 2 行を測り直した。
  `tests/test_kornia_version_drift_2026_10_24.py` の golden の 2 行も新しい値にした(旧値はコメントに残した)。
  既定の数値が変わる変更なので CONTRIBUTING の Versioning では minor(版は統合のあとに決める)。

### 追加 — 真値つきのカメラ校正(opscalib に calib_lm の 8 op: checkerboard 3・calibrate に 2・calib_truth 3)

- 新モジュール `calib_lm`(numpy + scipy)。既存の `camera_calibration`(Zhang の閉形式、K だけ)は置き換えず、初期値として呼ぶ。
  - 標準の土台: `checkerboard_points`、`sim_checkerboard`(真の K・歪み・姿勢で描く。画素を板へ逆に引く描画で、投影の式の写しではない)、`find_checkerboard_corners`(鞍点 + Förstner の勾配直交でサブピクセル、格子の組み立て)、`camera_calibration_lm`(K・歪み 5 係数・全姿勢を解析的なヤコビアンの LM で同時に、9x9 の周辺共分散つき)、`stereo_calibration_lm`(左右と相対姿勢 (R, T) を同時に、E と F も)。
  - Fullseye だけの層: `calibration_error_map`(真値と比べた誤差の地図。既定でカメラの向きのずれと同じ形の成分を除く)、`calibration_uncertainty_map`(共分散を画像へ写した地図、実機でも出る)、`calibration_next_pose`(候補の姿勢から次の 1 枚を推薦)。
- 門 `tests/test_calib_lm.py`(23 件): 合成の角から真値を 1e-9 で、OpenCV の `calibrateCamera` / `stereoCalibrate` と同じ極小(費用は OpenCV 以下、差は標準偏差の 1 % 未満)、共分散の予測 = モンテカルロ 200 本の散らばり(15 % 以内)、角の検出は描画の真値に rms 0.04 px 未満で `cornerSubPix` 以下、誤差の地図の閉形式(cx の δ → 一様に δ px、3D は δ·Z/fx)、不確かさの地図 = モンテカルロの誤差の地図(回さない 10 %・回して除く 25 % 以内)、推薦した姿勢を足した校正の実際の誤差 < 最下位の候補(2 標準誤差)。
- 例 `examples/poc_calibration_truth_map.py`: 描画 6 枚 → 角の検出(rms 0.046 px)→ Zhang の fx 誤差 12.89 % が LM で 0.133 %、誤差の地図(中央 0.094 px・隅 0.568 px)、次の 1 枚の推薦とモンテカルロの答え合わせ。
- 限界: ChArUco は無い(ArUco の符号表の検出が要る)。不確かさの地図は線形の予測で、k3 まで自由にした隅の外挿では実測の 3 倍に出る。

### 追加 — 光学式 3D センサの仮想受入試験(VDI/VDE 2634 Part 2/3・ISO 10360-13 の考え方、新台帳 opsacceptance、8 op)

- 新モジュール `acceptance3d`(numpy のみ)と台帳 `opsacceptance`(layout / evaluate / simulate / budget)。新しい型の語なし(points / table)。
  - 評価量(実機の点群にもシミュレーションの点群にも同じ op): `sphere_probing_error`(PF・PS)、`sphere_spacing_error`(SD)、`plane_flatness_error`(F)、`acceptance_verdict`(MPE と比べた合否と、合否を決めた量)。定義は規格を適用した公開文献(Carfagni ら 2017・2019、Eiríksson ら 2016)の記述から取り、規格の本文は写していない。「準拠」とは名乗らない。
  - 配置 `acceptance_layout`(球 1・ダンベル 7 姿勢・平面 7 姿勢。7 姿勢の向きは Fullseye の約束)。
  - Fullseye だけの層: `acceptance_scan` / `virtual_acceptance_test`(理想・三角測量の雑音則・既存 `itof_capture` → `itof_phase_amplitude` の 3 種のセンサで試験体を撮る。真値は場面の解析解)、`acceptance_error_budget`(誤差の要因を 1 つずつ入れて、どれが合否を決めるか)。
- 門 `tests/test_acceptance3d.py`(36 件): 完全な球・平面 → 0、尺度 s → SD = (s − 1)·L と PS = (s − 1)·D が厳密、半径方向の偏り b → PS = 2b、余弦のうねり → F = 2a、純ガウス雑音の PF の平均 = σ·d2(N)(d2(25) = 3.931 の公表値で積分を検算)、幾何の当てはめ = scipy.optimize.least_squares、三角測量の正対平面の残差 = z²σ_d/(f b)(3 % 以内)、iToF の黒い球(反射率 0.1)の残差は √10 倍前後、既存 `itof_flying_pixel_mask` を外すと PF が 43.7 mm に壊れる。
- 例 `examples/poc_virtual_acceptance_3d.py`: 3 つの設計案の合否表(仮の MPE で三角測量と白い試験体の iToF は合格、黒い球の iToF は PF が MPE の 1.98 倍で不合格)と iToF 案の誤差の予算(単独で MPE を超えたのは黒い球だけ。SD の寄与は符号が逆で打ち消し合う)。

### 追加 — 型のつながりを全型で数える台帳と門、行き止まり・入口なしの型をつなぐ 12 op と、レシピで落ちた鎖をつなぐ 8 op(2026-11-03)

- `docs/TYPE_ROLES.json`(手書き)に `docs/OP_INDEX.json` の全 102 型(`any` と、`in_sorts` にだけ現れる `entries` を含む)の分類 a/b/c/d/ok・理由・根拠(検索語と確かめた関数)・入口 / 終端の理由を書いた。`tools/type_connectivity.py` が全入力(`in_sorts`)で数えて `docs/TYPE_CONNECTIVITY.md` を生成する(regen_all に登録)。門 `tests/test_type_connectivity.py`: 台帳の行と型が過不足なく一致 / 行き止まり・入口なしは理由のある型だけ / どの型も入口(全入力のそろう op の不動点)から届き終端へ届く / 入口 29・終端 13 の天井 / 偽の op を足すと全部赤になる。
- 数え直しの前後(全入力で数える): 行き止まり 5 → 0、入口なし 3 → 1(残る `entries` = 凡例の中身で、入口として正しい)、入口から届かない型 4 → 0、終端へ届かない型 7 → 0(どちらも同じ台帳の入口・終端で数えて)。細い型は 48 のまま(大半は族の中で閉じた型で、問題ではない)。第 1 入力だけで数えた最初の数字(行き止まり 7・入口なし 2・image から届かない 15)と両方を生成物に並べる。
- 新しい op(`opsreprconv` のカテゴリ `derivative` / `structure` / `entry` / `exit`、新しい型名は 0): `gradient_magnitude` / `gradient_coherence`(構造テンソルの面らしさ)/ `hessian_determinant` / `hessian_vesselness`(Frangi 1998 を与えられた Hessian から)/ `frame_axis` / `knn_graph_to_conn_graph`(1 本で conn_graph 族の 20 op へ)/ `pointmap_to_points`(`depth_to_points` と同じ点が同じ順)/ `match_component`(2-D の `match` 型の出口。進化の候補を動かさないため台帳側)/ `indices_to_positions`(`point_spectrum` への入口)/ `synapse_table_from_table`(CSV からコネクトーム)/ `jones_state`(Jones ベクトルの最初の 1 本)/ `tokens_to_matrix`。レシピの網羅(feat/recipes-coverage)で型の穴として落ちた鎖のために: `table_field_image2d` / `table_field_signal` / `table_field_matrix` / `table_field_measurement`(dict を返す op の欄を型を確かめて渡す)/ `pairs_peak_x`(spectrum のピーク)/ `keypoints_rowcol_to_uv` / `keypoints_uv_to_rowcol`(keypoints 型に同居する 2 つの軸の約束)/ `pose_to_matrix`(R, t -> 4x4)。門 `tests/test_reprconv_type_connectivity_2026_11_03.py`(本物の産み手の返りで真値と比較)、例 `examples/type_connectivity_tour.py`(20 項目)。
- 実測で見つけた型の揺れ: `gradient` は 2 形が同居(`gradient3d` = (gmag, gvec)、`sobel3d` = 利得 32 の torch 3 本)。受け手は形を見分けて利得をそろえる。`axes` は別物 2 つが同居(図の座標変換 dict と、点群の重心・主軸・固有値)。分けるには新しい型名が要るので**変えていない**(案は `docs/TYPE_CONNECTIVITY.md`)。
- 破壊的変更: なし(既存の op の宣言・型名は 1 つも変えていない。足しただけ)。

### 追加 — 照合と位置合わせの族(特徴点・頑健推定・強度による位置合わせと、真値による精度の地図)

- 新しい台帳 `opsmatchreg`(12 op / 2 カテゴリ、numpy + scipy のみ、新しい型語彙なし)。
  - featmatch: `features_sift`(DoG + 128 次元。256 px の合成場面で点の数 139、OpenCV 5.0 は 138)/ `features_orb`(FAST-9 + 輝度重心 + 向きつき BRIEF。学習した rBRIEF の表は使わない)/ `features_match`(比の検定 + 相互最近傍、L2 と Hamming。実数の組は既存の `features.match_descriptors` と一致)/ `ransac_homography`(MSAC + 適応回数 + LO、模型 = 並進・相似・アフィン・射影)/ `ransac_fundamental`(正規化 8 点法 + Sampson)。
  - intensityreg: `register_ecc`(並進〜射影。平滑化の縁の帯を照合から外し、同じ対のアフィンで 4 隅誤差 0.012 px、OpenCV の findTransformECC は 0.178 px)/ `register_mi`(正規化相互情報量の剛体・相似・アフィン)/ `register_ffd`(3 次 B-spline の FFD、numpy の L-BFGS)/ `registration_to_flow2d`。場の向きは `deformreg` の demons と同じ。
  - Fullseye だけの層: `features_accuracy_table`(既知の変換・照明・ぼけ・雑音で合成した組の条件ごとの表)/ `register_accuracy_map`(既知の場で合成した組の画素ごとの誤差、模様の強さ別の内訳)/ `register_capture_range`(初期のずれごとの成功率)。
- 合成の道具 7 本を `fs.<名前>` に: `synthetic_scene` / `warp_homography` / `corner_error` / `condition_homography` / `warp_parametric` / `synthesize_moving` / `smooth_test_field`。
- PoC 3 本: `poc_part_locate_features`(部品の位置決め、4 隅誤差 0.367 px・回転 0.062 度)、`poc_multimodal_mi_registration`(可視と赤外、MI 0.170 px・ECC は拒否)、`poc_sheet_deformation_ffd`(シートの変形、模様のある所 0.025 px・開口問題・余白・格子の分解能)。

### 追加 — 記号の読み取りの族(1-D / 2-D コード・印字品質・読み取りの POD・OCR)

- 新しい台帳 `opssymbol`(33 op / 7 カテゴリ、numpy + scipy のみ)。新しい型語彙なし(table / image2d / signal / matrix / scalar)。
  - 1-D: `encode_barcode1d`(EAN-13 / UPC-A / Code 128・GS1-128 / Code 39 / ITF)、`ean_check_digit`、`barcode_scan_profiles`、`decode_barcode_profile`、`read_barcode1d`(任意の角度、10 本の多数決、短読みを拒否)。
  - 2-D: `qr_encode` / `qr_decode_modules` / `qr_locate` / `qr_sample` / `qr_read`(型番 1-40)、`dm_*`(Data Matrix ECC200、正方 24 + 長方形 6、ドットピーン)。Reed-Solomon は自前の `symrs`(直した語数を返す)。
  - 撮像: `render_symbol`(にじみ・刻印の点・回転・あおり)、`capture_degrade`(照明・デフォーカス・動きぶれ・ショット / 読み出し雑音・量子化)。
  - 印字品質: `grade_barcode_profile` / `grade_barcode1d`(ISO/IEC 15416 の考え方)、`grade_datacode2d`(ISO/IEC 15415 の考え方)。規格の本文は写していない、認証された検証器ではない。
  - 読み取りの POD: `symbol_read` / `symbol_read_trials` / `symbol_read_pod` / `ocr_read_trials`(既存の `pod.pod_hitmiss_fit`、成功 / 誤読 / 不能を分ける、完全分離は 29/29 の実証、非単調に旗)。
  - OCR(古典、DL の学習なし): `ocr_font` / `ocr_render_text` / `ocr_segment_line` / `ocr_features` / `ocr_train` / `ocr_classify` / `ocr_read_line` / `ocr_score`。
  - 仲介: `read_symbols_zxing`(extra `symbols` = zxing-cpp、Apache-2.0。無ければ ImportError)。
- PoC 3 本: `examples/poc_symbol_package_1d.py` / `poc_symbol_part_dpm.py` / `poc_symbol_lot_ocr.py`。

### 追加 — 光切断(13 op)と HDR・露出融合(8 op)の族(opsoptics のカテゴリ `light_section` / `hdr`)

- 新モジュール `lightsection`: 列ごとの光条の中心 3 変種(`laser_line_center_centroid` / `_gauss` / `_steger`)、装置と試験体と
  描画(`light_section_rig` / `light_section_targets` / `light_section_render`)、光面の校正 `light_plane_calibrate`
  (高さ 1 つだけの校正は拒む)、走査(`light_section_profile` / `light_section_scan` / `light_section_height_map`)、
  スペックルの床(`light_section_speckle_floor` / `light_section_floor_sweep`)と GUM の予算 `light_section_uncertainty_budget`。
- 新モジュール `hdrfusion`: 応答関数 3 種(`camera_response_debevec` / `_robertson` / `_linear`)、`hdr_merge`、
  `exposure_fusion_mertens`、EMVA 1288 のセンサで撮る真値つきの露出の列 `hdr_exposure_series_simulate`、
  `hdr_radiance_error`、ダイナミックレンジの実測 `hdr_dynamic_range`。新しい型語彙なし。
- PoC 2 本: `examples/poc_light_section_step_weld_floor.py`(収蔵 2026.291)、`examples/poc_hdr_glossy_metal_inspection.py`(収蔵 2026.292)。

### 修正(値が変わる) — lf_epi_slope の |s|≠0,1 での偏り(EPI 構造テンソルを整数シア反復へ)

- `lf_epi_slope` は視点方向の中心差分(2s px を跨ぐ)と画素方向の中心差分(2 px)の比を取っていたため、
  テクスチャの角周波数 w に対し s ではなく sin(ws)/sin(w) を返し、|s| = 0, 1 でしか一致しなかった
  (|s| < 1 で過大・|s| > 1 で過小)。Wanner & Goldluecke(CVPR 2012 / TPAMI 2014)と同じく光場を
  整数スロープでシアして |r| <= 1/2 の残差だけを測る反復に直し、残差は隣接視点差分と 2 視点の
  ガウス微分平均(内側スケール 1 px)で測る。署名は変えていない。
- 前 → 後(5x5x64x64、中央値): 真値 -1.5 → -1.388 → -1.4975(既定 lf_synthesize)、
  sigma 1.5 で +0.5 → +0.5285 → +0.4961、+1.5 → +1.3018 → +1.4962、+2.0 → +1.4614 → +2.0000、
  sigma 5 で +2.0 → +1.9482 → +2.0000。|s| <= 3 で誤差 <= 0.006 px/view(5x5 / 9x9)、<= 0.012(3x3)。
- 有効範囲: シアの梯子は k = 0 から始まるため、テクスチャ相関長 1 px では |s| > 5 で見失う(2 px なら 8 まで)。
- 返り値 energy は Gaussian 微分による未シア場の J_xx + J_yy に変わった(np.gradient 版と値が違う)。
- 9x9x96x96 で約 100 ms(1 パス → シア数回分)。
- 偏りを固定していた `tests/test_lightfield.py::test_epi_slope_bias_at_large_slope_is_the_documented_one` は
  `..._is_gone`(2.0 ± 5e-3)に、`examples/lightfield_depth.py` / `poc_lightfield_depth.py` の門も直した
  (9x9 で EPI の RMSE 0.0147 が 2 視点ブロック照合 0.0252 より小さい、という向きに変わる)。
- 見つけたのはレシピの e2e(`fullseye/recipebook`、lf_synthesize → lf_epi_slope → lf_disparity_to_depth が
  深度の真値 1 % を外していた)。いまはこの鎖が真値の門を通る。

### 統合(integrate/2026-11-04-families)

- 上の 8 本(段 0・#241・#242・#244・#245・#246・#247・W2 のレシピ帳 feat/recipes-coverage-2026-11-03)を 1 本にまとめた。新しい PoC 10 本を展示に掛けた
  (収蔵 2026.289〜2026.298)。
- 非決定の試験 2 件を決定的にした: `tests/test_mcp_agent_usability.py` の `plan()` の時間切れ(上限を展開数へ)、
  `tests/test_jsonio.py` の乱数の種(`hash` → `zlib.crc32`)。
- 連鎖ファズに `contour` 型の種(`fit_circle_xld` が台帳の中で到達できなかった。親の乱数列は進めない)。

### 0.9.0 として 11/03 に用意した分(PR #243)

以下の小節(「minor を上げる理由」から 0.8.1 の前まで)は 11/03 の時点の 0.9.0 の中身。

minor を上げる理由(CONTRIBUTING.md「Versioning」): Python 3.10 の終了(下限の引き上げ)、`raytrace3d` の傾けた像面で
値が変わる修正、21 op(`opscalib`)の入口を ValueError にした契約変更。

### 追加 — 2-D 対称性の検査 5 op(#234)

- `symmetry2d`(台帳 `opsaoi`): `center_from_symmetric_edges` / `reflection_axis` / `rotational_symmetry`(image2d → table)、
  `symmetry_difference_map`(image2d + table → image2d)、`symmetry_score`(image2d + table → measurement)。正解画像なしの自己参照検査。
- PoC `examples/poc_symmetry_self_reference_inspection.py`(収蔵 2026.286)。

### 追加 — 正規化してから閾値を決める 3 op + 調整カード + 計画の代替案(#229)

- `ptile_threshold` / `image_standardize` / `sigma_threshold`(σ 単位の閾値)。`opsearch.plan` は生の大域閾値の経路に
  「頑健標準化 → kσ 閾値」の代替案と調整カード(`tuning_cards`)を添える。
- PoC `examples/poc_threshold_transfer_after_normalization.py`(収蔵 2026.288): 照明が変わると生の輝度閾値は合わせ直しが要り、
  kσ と P-tile はそのまま移ることを測る。

### 追加 — ファイル形式 op B 便: 科学画像・体積の読み書き 10 op(#228)

- `astro_fits_write` / `astro_fits_read`、`em_mrc_write` / `em_mrc_read`、`nrrd_write` / `nrrd_read`、`nifti_write` / `nifti_read`、
  `ome_tiff_write` / `ome_tiff_read`(`fileio`、台帳 `opsfileio`)。bytes 入出力、独立の読み手で照合、壊れた入力は fail-closed。

### 追加 — 書庫の安全な読み書き 4 op(#238)

- `archive_probe` / `archive_list` / `archive_extract` / `archive_create`(`fileio`、台帳 `opsfileio` の `archive`)。展開は空の行き先だけ、
  メンバー数・展開後の総量・圧縮率に上限(fail-closed)。

### 変更 — `device` の既定は `"cpu"`(0.8.0 と同じ)。GPU は `device="auto"` / `"cuda"` か `FULLSEYE_DEVICE` で明示(GPU 第 1 便 #239 + 2026-11-03 の決定)

- #239 は `apply()` / `run_pipeline()` と MCP の `device` の既定を `"auto"` にしていたが、0.9.0 では `"cpu"` に戻した。理由 = 計測の
  再現性: CUDA のある機械では同じ呼び出しが GPU で走り値が変わりうる(近似一致)うえ、GPU 経路は CI で検査されない。
  既定を auto のまま出すと、後で戻すときに破壊的変更がもう 1 つ重なる。
- `device="auto"`(CUDA があれば GPU、無ければ CPU)と `FULLSEYE_DEVICE=auto` を明示したときだけ GPU を選ぶ。`resolve_device("auto")`
  の振る舞いは #239 のまま。明示した `"cuda"` を CPU だけの環境で入口で拒まない挙動(N117)も従来どおり。MCP の結果の
  `acceleration` と `parity_check=true`(CPU 参照との差)は #239 のまま。
- 全台帳に GPU 欄(`gpu_accel` / `gpu_status`、手書きの旗なし)、op ごとの時間の測定器 `tools/profile_ops.py`。

### 変更 — 評価の枠組みの共通層 P0-A(#236)

- `fullseye/evaluation/`(result / truth / metrics / artifacts / video / manifest)を既存の基底の上のアダプターとして追加し、
  第一波の PoC 15 本を移行(移行前後で figures.json・PNG 配列・`[PASS]` 行が一致)。

### 性能 — PPF 投票のベクトル化(#237)

- T-LESS 1000 点で 1 対象 10.1 → 0.98 秒、AR は同一。

### 追加 — 実データ PoC 2 本(#235、#222)

- T-LESS の 6 自由度姿勢を PPF で測る(密度掃引つき。AR_MSSD 0.197 で公式ベースライン Drost 0.478 に届かないことをそのまま書く。収蔵 2026.287)。
- 実物の IC 配線層 SEM で線幅・ビアを測り、縁の補正が実機で効くかを確かめる(収蔵 2026.285)。

### ドキュメント・測定器(#232、#227、#224)

- 入口メディアの作り直し A(薄い傷の検出限界・熱画像の時間窓、1280×720)。
- ViEW2026: 2-D 展示 175 本に story GIF(ja/en)。
- MCP 経由で LLM が課題を解く e2e 測定器(20 課題 × 3 回、判定は LLM を使わない。`tools/mcp_agent_eval.py`)。

### 追加 — 光弾性の族(応力場 → 縞 → 偏光像 → 位相差と主軸)

- 新モジュール `photoelastic`(opsoptics のカテゴリ `photoelastic`、12 op)。単位は SI、位相差は rad・nm・縞次数を並べて返し、mm を m に・nm を m に・表の ×10⁻⁷ MPa⁻¹ を Pa⁻¹ に渡す取り違えは ValueError で拒否する。
  - 応力場の閉形式: `brazilian_disc_stress`(直径圧縮の円板)、`kirsch_plate_stress`(穴のある無限板の一軸引張)、`principal_stress`。門 = 外周・穴の縁で表面力 0、中心値 2P/(πDt)・−6P/(πDt)、水平直径の力の釣り合い、遠方の一様応力、平衡方程式(差分)。
  - 応力光学則: `photoelastic_retardation`(δ = 2π t C (σ1−σ2)/λ と材料縞値)、`retardation_from_birefringence`、`retardation_convert`(rad / deg / nm / waves)。
  - 立方晶 {100} 面: `cubic_photoelastic_birefringence`(4 階の圧電光学テンソルを結晶方位で回す。Stoehr ら 2020, J. Sens. Sens. Syst. 9:209 の式 (26) と 1e-12 で一致、π44 = π11 − π12 で等方の式に戻る)、`silicon_piezo_optic_coefficients`(同論文の表 1 を出典つきで。同論文の測定値以外の 4 行は同表の引用値で、原論文は未照合)。
  - 偏光器と偏光像: `polariscope_intensity`(平面・円偏光器の明暗視野、`optics.mueller_element` の鎖と 1e-12 で一致)、`photoelastic_polarization_images`(円偏光照明の試料を偏光カメラ 4 方位 / 6 強度の偏光計で撮る)、`photoelastic_phase_estimate`(閉形式の逆算: 4 方位は δ ≤ π/2、6 強度は δ ≤ π。合成 → 推定で δ と主軸が 1e-9、円板の応力場から主応力差が 1e-6 で戻る)、`retardation_unwrap_multiwavelength`(分散なしの仮定で多波長から次数を決め、別の次数との差 `margin_nm` を返す)。
### 修正(値が変わる) — 傾けた像面の座標を、傾いた面そのものの上で返す(`raytrace3d`)

- `noncoaxial_trace` / `noncoaxial_spot` の `image_xy`(と `chief`・重心)は、`image_tilt` を与えると**傾けない像面へ
  射影した座標**を返していた(docstring は「像面の局所の座標」)。傾けた向きの長さが cos θ' 倍に縮み、
  `noncoaxial_spot` の RMS・幾何半径も同じだけ小さく出ていた。今は傾いた像面の正規直交基底(x = 面と xz 面の交線、
  法線 = (−tan ty, −tan tx, 1)/‖·‖、y = 法線 × x)で測り、傾いた受光素子の上の距離がそのまま出る。
- **値が変わる**のは `image_tilt` ≠ (0, 0) の系だけ(傾けない系は基底が厳密に単位行列で、数値は 1 ビットも変わらない)。
  例: 30° の傾きで、瞳の上下の 2 点の距離は 10 → 10/cos 30° = 11.547 mm、RMS は 3.8037 → 4.1085 mm。
  `noncoaxial_example("scheimpflug")`(θ' = −28.0°)では傾けた向きの長さが 1/cos θ' = 1.133 倍になり、視野 −3 mm の
  RMS は 0.2439 → 0.2609 mm。`poc_noncoaxial_optics` の第 4 章の最大 RMS は
  0.0170 → 0.0185 mm(reduced 予算の実行。門 = 傾けない像面の 3 分の 1 以下、は通ったまま)。
- 同じ型の兄弟も揃えた: `noncoaxial_layout` の `image.rotation` / `image.normal` は傾いた面の姿勢になった(以前は
  傾けない座標系の値で、`tilt` を別に読む必要があった)。`image_orientation` のヤコビアン、`ghost_analysis` /
  `ghost_path` / `ghost_image` の像面の座標と焦点ずれ(法線方向)も傾いた面の上で測る。
- 呼び出し側で cos θ' を割り戻していたコードは、この版からその補正を外すこと(二重に補正すると逆に 1/cos θ' 倍に
  なる)。門 = `tests/test_raytrace3d_tilted_image.py`(閉形式の 2 点の距離・RMS、2 軸の傾きの等長性、収差のある
  系の RMS = 大域の 3-D 点の RMS)。
### 追加 — シンチレータ・蛍光体の発光の列と、シンチレータ積層のセンサの QE

- 材料表(`materials` / 生成物 `materials_data.py`、生成器 `tools/gen_material_tables.py`)にシンチレータ 7 種: `CSI:TL` / `NAI:TL` / `BI4GE3O12`(BGO)/ `LU2SIO5:CE`(LSO)/ `LU1.8Y0.2SIO5:CE`(LYSO)/ `CDWO4` / `GD2O2S:TB`(GOS:Tb)。化学式で名前を付け(別名 BGO / LSO / LYSO …)、`properties["scintillator"]` に発光の極大・光収率 [photons/MeV]・減衰時間・密度・極大での屈折率・X 線の列の引き先を持つ。値は一次情報を読んで写し、値ごとに出典(PDG 2024 表 35.4 / Berkeley Lab Inorganic Scintillator Library の csv の行 / Tang ら Molecules 28, 1815 (2023))。**確かめられなかった値は入れていない**: GOS:Tb の光収率と、全材料の発光の幅(FWHM)は `None` で `unverified` に名前が出る。CsI / NaI / BGO は RII の屈折率の一次文献も載せ、PDG の「極大での n」と独立に照合する(CsI・BGO は 0.01 以内、NaI は Li 1976 の 1 点の Sellmeier が 0.026 低い)。材料の件数 89 → 96。
- X 線の列(`materials_xray_data.py`、`tools/gen_xray_tables.py`)に NIST SRD 126 の Lu(71)と Bi(83)を足した(元素 49 → 51)。シンチレータの名前で μ/ρ を引ける(`CSI:TL` は NIST の CsI の表そのもの、他は化学式の混合則とレコードの密度。付活剤は無視)。
- `dualxray.dual_kvp_channels(detector=...)` が材料表のシンチレータの名前を受ける(`response["scintillator"]` に光収率・発光の極大・減衰時間)。既定の `detector="CSI"` の重み・gain・response は変わらない(master の値と 1e-13、同じプロセスでは `CSI` と `CSI:TL` が 1 ビットも違わないことをテストで固定)。
- 新 op `dualxray.scintillator_sensor_qe`(spectral_xray): X 線のエネルギー → 吸収効率 1 − e^{−μt} → 光子数(光収率 × 吸収エネルギー × 集光率)→ 発光スペクトル × 光検出器の QE(既定 `spectralrad.silicon_photodiode_qe()`)の重なり → X 線 1 個あたりの電子数。表に幅が無いので、発光は既定で極大の 1 本の線として扱い(`emission_model` にそう書く)、実測の発光は `emission_spectrum=` で渡す。門 `tests/test_scintillator_materials_2026_10_23.py`(吸収効率の閉形式、厚さ → ∞ で 1、発光の正規化、細いガウス → 線、dual_kvp の CsI 既定との一致、fail-closed)。
### 追加 — 複数ロボットの計画を回り方で分ける(braidpath 12 op + PoC、取り込まれずに残っていた枝を今の master の上に作り直し)

- `braidpath`(台帳 `opsdrive` の `braidpath`、12 op、numpy + scipy): 軌道群と障害物の点を時空の組紐にして交差の符号列(組紐語)を作り(`braid_from_trajectories`)、Dynnikov 座標(`dynnikov_coordinates` / `dynnikov_act`)・Dehornoy の取っ手簡約(`braid_reduce`)・Artin 表現(`braid_artin_images`)の 3 つの独立な判定で同じ組紐か(`braid_equivalent`)= 同じホモトピー類か(`homotopy_class_compare`)を決める。対ごとの巻き数(`pairwise_winding`)、格子の上で類ごとの最短経路(`homotopy_shortest_paths`)、計画器の候補を類に分けて代表を選ぶ(`braid_class_representatives`)、格子の穴の点・経路の写し(`grid_hole_points` / `grid_paths_to_xy`)。
- PoC `examples/poc_braid_homotopy_classes.py`(収蔵 2026.278、産業検査の棟。元の枝の仮番 2026.218 は master で別の展示が使っているので振り直した): 組紐の関係式 1311 通りが Dynnikov の作用で整数のずれ 0、3 つの判定が 100/100 で一致、参照実装(MIT)の出力と 240/240、1 台が柱を回る類ごとの最短 = 閉形式 14 + 16m、計画器の候補 61 本 → 26 類。外の真値の参照出力は `tests/data/braidpath_reference.json`。
- 元の枝から今の門に合わせて直したこと: 空の語(単位元)を返す 4 op は docstring に台帳の定型文(空の入力(``word`` が 0 要素)は…を返す(理由: …))を、`grid_hole_points` は空・2 次元でない・非有限の格子を ValueError に(以前は IndexError、NaN を「走れる」と読んでいた)、`homotopy_shortest_paths` は非有限の格子・障害物の点を、`braid_class_representatives` は非有限の費用を拒否。答えを変えない打ち切りだけの引数(`braid_artin_images` の `max_length`、`homotopy_class_compare` の `tol`)は効かないノブなので外し、定数 `MAX_WORD` / `ENDPOINT_TOL` にした。射影の角 `angle`・状態の上限 `max_states` は効く入力で探る(効かないノブの負債は 0 行のまま)。展示の GIF は 36 → 24 コマ(3.4 → 2.2 MB、展示の上限 3 MiB)。

### 追加 — フーリエ・タイコグラフィ(fourierptycho 6 op + PoC、取り込まれずに残っていた枝を今の master の上に作り直し)

- `fourierptycho`(`opsoptics` の新カテゴリ `fpm`、6 op): `fp_design`(合成 NA・遮断周期 λ/NA_syn・隣り合う瞳の重なり率(2 円の交わり、公表の下限 35 %)・LED の数・標本化 Δx ≤ λ/(2 NA_obj)・明視野と暗視野の境の LED)/ `fp_usaf_target`(振幅・位相・両方の 3 種)/ `fp_capture`(斜めの平面波 → 瞳 → 強度、LED の明るさ・暗視野の露光・雑音・収差・LED アレイのずれ・反射型の高さ)/ `fp_stack_from_images` / `fp_reconstruct`(逐次の位相回復、瞳の同時推定、LED の位置の補正。収束の履歴・止めた理由・合成 NA を返し、残差が停留しない・初期値の違う 2 本が一致しないときは `FPNotConvergedError`(`MetricContractError`、記録つき)で拒否)/ `fp_element_contrast`。非有限・空・縮退の入力は ValueError。
- PoC `examples/poc_fourier_ptychography.py`(収蔵 2026.277、産業検査の棟。元の枝の仮番 2026.243 は master で別の展示が使っているので振り直した): 4 倍 / NA 0.1 で 20 倍 / NA 0.40 と同じ G9 E5 まで分解、位相・反射型の段差、重なりと収束(境が 35 % を挟む、残差だけでは見抜けない)、瞳の推定、LED のずれ、k の符号の双子。公開の FP データの章は CC BY / CC0 ではないので repo に入れず、データがあるときだけ走る。
- ★効かないノブを台帳に足さない: 元の枝は `dead_knob` の負債に 3 行(`fp_design.boundary_tolerance_na` / `fp_usaf_target.phase_rad` / `fp_reconstruct.led_start`)を足していた。探針の入力を効く条件(境の近くの NA_obj・振幅と位相の両方の物体 `kind="both"`・LED の補正つき)に替えて 0 行にした。

### 変更(破壊的) — Python 3.10 のサポートを終了(requires-python >= 3.11)

- Python 3.10 は 2026-10-01 に寿命が切れた(上流のセキュリティ修正が止まった)。**3.10 の利用者は 0.8.x に留まる**
  (pip は requires-python を見て 0.8.x を選ぶので、何もしなくても壊れた版は入らない)。
- 理由: 既知の脆弱性が 0 件の Pillow(13.0.0)は Python 3.11 以上でしか入らない。下限を 9 のままにすると
  OSV で 72 件の脆弱性を持つ版が入りうる。3.10 を残すと安全な画像入出力を用意できない。
- 3.10 向けの互換コード(tomllib の fallback・pyproject を正規表現で読む代用)を消した。ruff の target-version は py311。

### 変更 — 依存の下限を「既知の脆弱性 0 件の最も古い版」へ上げた(OSV、2026-10-24 照会)

- 必要以上に新しい版は求めない(入れられる人を減らさない)。件数は旧い下限の版で数えた。
  - scipy 1.9 → 1.10(PYSEC-2023-102 = CVE-2023-25399)
  - opencv-python 4.6 → 4.8.1.78(GHSA-qr4w-53vh-m672 / PYSEC-2023-183)
  - Pillow 9 → 13.0(72 件)
  - torch 2.0 → 2.13(28 件。CVE-2025-32434 は 2.6.0、最後の CVE-2025-3000 は 2.13.0 で修正)
  - pytest 7 → 9.0.3(dev のみ。GHSA-6w46-j5rx-g56g)
  - setuptools 61 → 84.1(ビルド時のみ。9 件)
- numpy 1.23 / threadpoolctl 3.1 と、その他の extras は旧い下限の版でも 0 件だったので据え置き。

### 追加 — 依存の既知脆弱性の門(pip-audit を効かせた)

- これまで CI は lint ジョブの環境(ruff と pip-audit だけ)を `pip-audit ... || true` で検査していて、
  利用者に入る依存を一度も見ておらず、落ちることも無かった。
- `tools/pip_audit_gate.py`: pyproject の全依存(core + 全 extras + CI のテスト用)を Linux / py3.11 向けに
  pip で解決し(--dry-run、入れない)、その版を OSV で `pip-audit --strict` する。見つかれば CI を落とす
  (2026-10-24 時点で 112 パッケージ、0 件)。CI の道具(pip / setuptools / wheel / build)は別の段で警告だけ。
- 例外の台帳 `docs/security/pip_audit_allowlist.json`(`{id, aliases, package, reason, expires}`)。
  いまは torch の修正版の記録が無い 7 件(CVE-2025-2148 / 2149 / 2998 / 3121 / 3136 / 63396、CVE-2026-4538)。
  期限切れ・理由なし・1 年を超える期限は `tests/test_pip_audit_allowlist.py` が落とす。
### 修正 — kornia の版で xkor_* の値が変わる・小さい画像で落ちる(マージ後レビュー 2026-10-24、指摘を一件ずつ再現してから)

pyproject の制約は `kornia>=0.7`(上限なし)で、CI は最新(0.9.0)、手元は 0.8.3。PR #134 で `xkor_median` / `xkor_motion_blur` の境界(0.9 で 0 埋め → 鏡映)を `_zero_border` で固定したが、版で変わったのは境界だけではなかった。0.8.3 と 0.9.0(`--target` で別に入れた)で xkor_* 全 12 op を 5 画像 × 4 ノブで比べて確かめた。

- `xkor_hessian`: 0.8.3 と 0.9.0 で内側(縁 3 画素を除く)でも最大 0.68 ずれていた。原因は `kornia.filters.spatial_gradient(order=2, normalized=True)` の正規化の変更 —— 0.8 は各カーネルを絶対値和で割る(Ixx・Iyy は 64、Ixy は 36)ので Ixy だけが 64/36 倍に効き、`hessian_response` の値は Hessian の行列式ではなかった。0.9 は 2 次曲面への応答で割る(3 本とも 64)。正規化なしの 5x5 Sobel 2 階カーネル(`normalized=False`、版で符号が 3 本そろって反転するだけ = 行列式は不変)を自前で 64 で割る形にした。0.9 では出力が 1 ビットも変わらず、0.8.3 でも 0.9 と一致する(手元 0.8.3 の値は変わる —— 正しい側へ)。門: scipy で独立に組んだ行列式と 2e-5、3 次曲面 `f = (x−10)³/6 + xy + y²/2` で det H = x − 11 が内側で厳密(0.8 の正規化だと零点が x ≈ 13.2 にずれる)。
- `xkor_clahe`: 版で最大 0.46 ずれていた。0.9 で `equalize_clahe` の中身(ヒストグラムの bin、切った余りの配り方、LUT の丸め、タイル補間の縦横の取り違え)が OpenCV に寄せて直された —— OpenCV の CLAHE(8x8)との差は 0.8.3 が平均 0.04〜0.17・最大 0.46、0.9.0 が平均 0.001〜0.012・最大 0.047。引数では揃えられないので、**kornia 0.9 未満では理由つきで断る**(ValueError)。上限で 0.8 に固定するのは誤っている側に固定することになるので採らなかった。格子 8x8 を明示して渡す。手元が 0.8.3 のままだと `xkor_clahe` は fallback になる(`test_op_contracts` は古い kornia でだけその拒否文の劣化を許す: `KNOWN_REFUSES_ON_OLD_KORNIA`)。
- `xkor_laplacian` / `xkor_dog` / `xkor_harris` / `xkor_gftt` が 4x4・3x7 の画像で `Padding size should be less than…`(torch の鏡映は半径 < 画像の辺でしか動かない)で fallback に落ちていた(両版とも)。laplacian と DoG は窓が 1 段の filter なので、kornia と同じ鏡映を `numpy.pad` で自前で足してから呼び切り戻す(`_own_border`)—— 普通の大きさの画像では値は 1 ビットも変わらず、numpy の鏡映は半径が辺を超えても折り返しを続けるので小さい画像も通る。harris / gftt は「勾配(端は複製)→ 7x7 ガウシアン(端は鏡映)」の 2 段で、外側に足すと縁の値が変わるため、kornia が例外を出す大きさ(辺 ≤ 3)に限って足す。`KNOWN_FALLS_BACK_ON_EDGE` から `xkor_dog` / `xkor_laplacian` の tiny4 を消した(台帳 −2)。
- 門 `tests/test_kornia_version_drift_2026_10_24.py`: 上の独立参照(scipy / OpenCV / 手で書いたカーネル)に加え、**全 xkor_* op の golden 値**(0.9.0 で取り、0.8.3 でも 9e-7 以内)。CI は最新の kornia を入れるので、次に kornia が既定や中身を変えた日に黙って値が変わる代わりにここが赤になる。xkor_* を足すと表に無い op として赤になる。直す前のコードで、golden を除く門が 0.8.3 では 25 件、0.9.0 では 18 件赤(0.9.0 で通るのは hessian と clahe —— 0.9 の値が正しい側だから)。
- `test_kornia_border_2026_10_24.py` の motion blur の門は一様な 1 の画像の隅 1 画素しか見ていなかった → kornia の `get_motion_kernel2d` を scipy の 0 埋め相関に通した参照と全画素を atol 1e-6 で比べる(両版で 1.3e-7 まで一致。#134 の前のコードでは 0.9.0 で 12 件すべて赤)。

### 追加 — 偏光を画素ごとに(Stokes / DoLP / AoLP の地図、素子の場、有限の消光比、角度と左右の規約)

非公開 PoC(Si の光弾性・SWIR 偏光)を走らせて見つかった 4 つの穴を埋めた。真値はすべて閉形式(Malus の法則・Mueller 計算・ダイアテニュエータの行列・独立に書いた Jones → Mueller 変換)。門は `tests/test_polarization_per_pixel_2026_10_23.py`(85 件)。

- 新 op `polarization_stokes_map`(specularity、台帳 polarization、polsweep → table): 4 方位(0/45/90/135、DoFP の閉形式 S0 = ΣI/2・S1 = I0 − I90・S2 = I45 − I135)または任意の N ≥ 3 方位(最小二乗)から、画素ごとの `s0`/`s1`/`s2`・`dolp`・`aolp_deg` と 2 つのマスク(`lit` = S0 > 0、`aolp_defined`)を返す。これまでの `polarization_stokes` は場全体の平均だけだった。**NaN は出さない**: S0 = 0 の DoLP は 0(`polarization_dolp_map` と同じ規約)で `lit` が False、直線偏光成分の無い画素の AoLP は 0 で `aolp_defined` が False。「無い」の判定は `hypot(S1, S2) ≤ 1e-12·S0` —— 一様な無偏光の掃引は当てはめの丸め屑で DoLP ≈ 3e-16 になり(1e-6〜1e9 の全スケールで実測)、厳密な 0 判定だと 400/400 画素が丸め屑の「角度」を返していた。
- `mueller_element` / `jones_element` が**角度・位相差の配列**(画素ごとの主軸角・位相差の場)を受けて `(…, 4, 4)` / `(…, 2, 2)` を返す(前: ValueError)。配列どうしは broadcast、出力は `MAX_FIELD_ELEMENTS` まで。スカラーは従来のコード経路のまま —— 旧コードの逐語コピーと全 kind × 14 角度 × 6 位相差でバイト一致を門にした。場の各要素はスカラー呼び出しと ≤ 1e-15 で一致(実測は 0)。暗視野円偏光器を場で組んで `I = ½ sin²(δ/2)` と 1e-15 で一致。
- 新 op `mueller_partial_polarizer(angle_deg, extinction_ratio, transmission)`(optics、台帳 polarization): 消光比 ER が有限の直線偏光子 = 透過軸 T1・直交 T2 = T1/ER の部分偏光子。Jones の `R(a) diag(√T1, √T2) R(−a)` を一般の Jones → Mueller 変換に通したものと 1e-15 で一致、無偏光入射の DoP = (ER − 1)/(ER + 1)、平行 / 直交の対の透過 (T1² + T2²)/2 / T1·T2(対で測った消光比は ER ではなく (ER² + 1)/(2ER))、漏れのある Malus `T2 + (T1 − T2) cos²θ`、ER = 1 は ND フィルタ `T1·I`。角度は配列も可。ER < 1・ER = ∞・T1 ∉ (0, 1] は ValueError。
- **角度の向きと円偏光の左右を docstring に明記**(optics の偏光節の冒頭・`jones_element`・`mueller_element`・`stokes_from_jones`・`stokes_analyze`・specularity の掃引角): 角度は +x(列方向)から +y(行方向 = **下**)へ測る = 表示画像で**時計回り**。決めたのではなく既存実装が暗黙に使っていた向きを実行して確かめた(`sfpolar.sfp_render` は法線の方位 `atan2(ny, nx)` = 30° の拡散面を AoLP 30° で描き、光弾性 PoC は画像座標の応力の `½ atan2(2τxy, σxx − σyy)` をそのまま `mueller_element` に渡している)。y 上向きで反時計回りに数えるセンサ・文献の角度は符号を反転して渡す(取り違えると 21.5° が 158.5° になり例外は出ない)。円偏光: `S3 > 0` = Jones `[1, −i]/√2`(`exp(−iωt)`)で、電場は +x から −y へ回る = **表示画像で反時計回り**(受け取るカメラから見た向き)。`stokes_analyze` の `"right"` という呼び名は y 上向きの座標系での名前で、互換のため残した(契約は S3 の符号と docstring の文)。門: 既知角(21.5°)の合成画像で AoLP が 21.5° に戻り、同じフレームを逆向きの角度で読むと 158.5° になる / 法線の方位 30° の拡散面で 30°(150° でなく)/ 放射状偏光子の場で全画素の AoLP が `atan2(row, col)` / `E(t)` を標本化して S3 > 0 が画面で反時計回り。
- ★`polarization_stokes_map.max_violation_frac` を効かないノブの台帳(`docs/LEDGER_GAP_DEBT.json`、601 → 602)に兄弟 3 本(`polarization_separate` / `_dolp_map` / `_stokes`)と同じ区分で足した。このノブは「何割の画素の負の最小値まで許すか」の門で、出力の値は変えず通すか断るかだけを決めるため、きれいな探針入力では原理的に動かない。実カメラの掃引(デモザイクの誤差)を通すのに要る(例の 6 は 0.05 で通す)ので外さなかった —— 台帳を増やした判断として明記する。
- 例 `examples/polarization_camera_pipeline.py` に 6・7 を追加(画素ごとの AoLP が真値と 0.18° 以内、角度の向きを逆に読むと中央値 46° ずれる / ER = 100 の検光子で完全偏光の DoLP が 0.9802 で頭打ち)。

### 修正 — 偏光まわりの入口検査(マージ後レビュー 2026-10-24、所見を一件ずつ再現してから)

門は `tests/test_polarization_input_checks_2026_10_24.py`(41 件、直す前のコードで 32 件が赤)。引数は足していない。

- 掃引の当てはめ(`polarization_separate` / `_dolp_map` / `_stokes` / `_analyze` / `_stokes_map` の共通部): **負のフレーム値**を拒否する。
  `[1, 1, 1.5, -0.1]`(0/45/90/135)は当てはめた最小値が正なので通り、負の輝度から DoLP 0.711・AoLP 57.2° を返していた
  (逆向きの `polarization_render` は負の輝度を拒否する)。床は「スタックの最大絶対値の 2 %」(`specularity.POLAR_NEGATIVE_FLOOR`):
  暗電流を引いたデータは黒い画素で少し負になる。8 bit で読み出し雑音 1.5 DN は満量の 0.59 % なので 2 % は 3.4σ。床を下回る画素は
  負の最小値と同じ `max_violation_frac` の枠に数える。
- 検光子の角度: **条件数が 1e3 を超える配置**(`specularity.POLAR_DESIGN_MAX_COND`、0/45/90/135 は 1.41)と、**全角度の絶対値が 2π 以下**
  (ラジアンを度として渡した形)を拒否する。`(0, π/4, π/2, 3π/4)` が S0 = 1331・DoLP 0.9998 で通っていた(条件数 5.3e3、
  従来の検査は階数落ち = 1e10 だけ)。±2π 度の箱の中で最良の配置でも条件数 174 なので、正当な配置は落とさない。
  数度の掃引を本当にしたいときは 180 を足して渡せる(角度は 180 を法とする)。
- `polarization_stokes_map` の返り値に **`residual`**(N 枚にわたる「フレーム − 当てはめた Malus 曲線」の RMS)を足した。既存のキーは
  そのまま(後方互換の追加)。DoFP の 4 方位では `|I0 + I90 − I45 − I135| / 4` で、位置ずれ・飽和したチャンネルが見える。
  レビューの例 `(1, 1, 3, 3)` は 0/45/90/135 の順では I0 + I90 = I45 + I135 = 4 の**整合した**掃引で(DoLP 0.707 は正しい)、
  食い違う例は `(1, 3, 1, 1)`(残差 0.5)。
- 画素数 0 のスタック(`(4, 0, 3)` など)は RuntimeWarning を出して空配列を返していた → ValueError。
- `optics.stokes_analyze`: `handedness` / `azimuth_deg` / `ellipticity_deg` の「0」を `≤ 1e-12·S0` の相対判定に。
  `mueller_element("half_wave", 22.5) @ [1, 1, 0, 0]` の S3 = 8.7e-17 が `"right"` に、四分の一波長板 45° の直線成分 8.7e-17 が
  方位 22.5° になっていた。兄弟: 負の微小な S2 で `azimuth_deg` が 180.0(`[0, 180)` の外)になっていたのも直した。
- 範囲外のエラー文が `%g` で値を境界に丸めていた(`transmission=1.0000001` →「got 1」)→ `%r`。`mueller_partial_polarizer` の
  `transmission` / `extinction_ratio`、偏光 5 op の `max_violation_frac`(共通関数にまとめた)、specularity の `max_negative_frac` /
  `roughness` / 反射率 `[0, 1]` の検査。

### 追加 — Studio: 前段の出力を受けられる op だけを一覧に出す(改善案 018 の残り)

- op 一覧の上にスイッチ「前段の出力を受けられる op だけ表示」(既定 on)と状況の 1 行(例「998 件中 135 件、段 2 threshold の出力 'region'」)。
  検索語の無い一覧は 998 op を型に関係なく全部出していた。**隠すだけで型の変換はしない**。
- 判定は実行時に処理列を拒否する規則そのもの(`api._check_chain_sorts` の `engine._thread_sort` / `_compatible`)で流すので、
  「一覧から消えた op」=「入れたら実行前に拒否される op」が全 registry op で一致する(門)。先頭段(入力は入口で型を合わせる)・
  バイパス中の段・未知の op の後は絞らない。`opassist.accepted_sorts` の実測は宣言より緩く、通ると出して挿入直後に拒否される
  ので一覧には使わない(検索語のある目的検索の群分けは従来どおり実測を使う)。
- 挿入位置の規則を `add_op` と 1 関数に寄せ、一覧を作り直しても選択中の op を保つ(Insert 直後の Run once が効かなくなる回帰を防ぐ)。
- tests: `test_studio_op_type_filter_2026_10_23.py` 16 件。Studio テスト 23 ファイル 461 → 547 passed。

### 修正 — 映像の物理整合性 op の入口検査(敵対的レビュー 2026-10-23、所見 8 件を一件ずつ再現してから)

- `ballistic_vs_thrust` は、推力側の RSS が離散化の床 `rss_floor`(RK4 格子を標本時刻へ線形補間する誤差 ≤ a dt²/8 の平方和)の
  10 倍を下回ると ValueError。雑音ゼロの真値に既定の dt = 1e-3 で ΔAIC = +144(推力の推定値は 3e-14 m/s²)が「結果」として
  返っていた —— n ln(RSS_b / RSS_t) は丸め屑の比を増幅する。雑音のある軌跡では床は RSS の 1e-3 未満で結果は変わらない。
  `drag_fit` / `thrust_fit` の返り値に `rss_floor` を足した。
- `drag_fit` / `thrust_fit` / `ballistic_vs_thrust`: `dt` が標本間隔を超えると模型が標本の間で区分線形になり C_d 0.33 → 3.1 に
  化けていた(例外も NaN も無し)→ ValueError。`iters` < 1 は放物線の初期値をそのまま「当てはめ」として返していた → ValueError。
  真空(rho = 0)は C_d が同定できず初期値のまま cond = inf だった → ValueError。ms で渡した t は 2×10⁶ 歩 × 数百回の評価で
  止まらなかった → 1 回の評価の歩数に上限(2×10⁵)。
- `thrust_ode` / 当てはめ 3 op: `ball_params` の表の鍵欠落は KeyError、g = nan は NaN の軌跡、mass = 0 は ZeroDivisionError、
  `t_end` / `dt` の inf は OverflowError か `[nan]`、文字列は TypeError だった → 全部 ValueError(公開面 `fullseye.ledger` は
  素通しなので op 自身で止める)。`thrust_ode` の歩数は 5×10⁶ まで。`time_stretch_from_gravity` も文字列・bool を拒否。
- 文書: `thrust_fit` は Gauss–Newton でなく Levenberg–Marquardt(C_d ≥ 0 は射影)。雑音だけの ΔAIC は「−2Δk を中心」でなく
  「−2Δk を下限」(中央値は −2Δk + 1 ほど、C_d = 0 の壁に当たる当てはめが混じる混合分布)。訳 6 言語を更新。
- PoC 2026.276: 画面の縁に触れた bbox(辺が切り詰められている)はその発射を引き直す(発射条件の端で 3000 本中 2 本、位置が
  0.36 m ずれて黙って軌跡に入っていた)。`aic_from_rss` を直接呼んで op の ΔAIC と一致する門を足した(呼び出し例を同じ便で)。
  閾値のリテラル 10 を `MIN_DELTA` に。
- tests 15 → 17(雑音ゼロの拒否と床、入口検査 10 種が ValueError で即座に止まること)。fuzz のビルダは 1 mm の雑音を足す。

### 追加 — 映像の物理整合性(弾道か推力か、時間は引き延ばされていないか)

- `ballistics` に 6 op: `thrust_ode`(重力+抗力+一定の比推力の RK4)、`drag_fit` / `thrust_fit`(軌跡から (p₀, v₀, C_d[, a_T]) を射影つき Levenberg–Marquardt で同定、(N, 3) でも単眼の平面 (N, 2) でも)、`aic_from_rss`、`ballistic_vs_thrust`(2 模型の当てはめと ΔAIC を返す。判定は返さず、閾値は呼び手。節約則)、`time_stretch_from_gravity`(k = √(g_ref / g_fit))。推力つきの当てはめは抗力だけの解を始点に含むので ΔAIC ≥ −2Δk が保たれる。
- PoC `examples/poc_video_physics_consistency.py`(収蔵 2026.276、法科学・文書の棟): 単眼の合成映像 → bbox → 既知の寸法で尺度 → 2 模型の AIC 選択 → 推力の大きさ / g から時間の引き延ばし倍率 → 帰無分布での位置。鉛直推力と時間の引き延ばしが単眼では縮退することを閉形式で示す(門 16)。

### CI — docs だけの PR の検査ジョブが任意依存なしで走っていた

- `documentation checks`(docs だけの変更で全数スイートの代わりに走るジョブ、0.8.0 の CI 高速化で追加)は core だけの install で `tests/test_capabilities.py` などを走らせていたため、skimage/opencv/pywt の op・PIL・openpyxl が無い環境で「実在しない op」として落ちた。docs だけの PR が初めて来た 2026-10-23(#123)まで一度も走っておらず、赤であることに気づけなかった。全数スイートと同じ任意依存を入れる。同じ理由で CJK フォント(能力ノートの例が日本語を描く)も全数スイートと同じものを入れる。

### 契約変更 — 非有限な入力は入口で拒否する(fail-closed)

- `fullseye.apply` と `run_pipeline` は、浮動小数の配列入力(画像・体積・点・信号、n 項 op の入力リストの各要素、XLD や表の数値の葉)に NaN か ±inf が 1 つでもあると、`on_error` に依らず `FsValueError("<op>: input contains NaN or infinity")` で止める。非有限入力の実測監査(`docs/NAN_INPUT_AUDIT.md`)で 431 op が NaN / +inf を黙って有限のもっともらしい答えに変えていたため(受け入れでも拒否でもない第 3 の状態)。整数・bool の配列は NaN を持てないので検査しない。生の実装は変えていない。知った上で op に渡すときの逃げ道は `apply(..., allow_nonfinite=True)` だけ(pipeline には無い)。
- 監査ツール `tools/audit_nan_inputs.py` に包み紙(`fullseye.apply`)経由の結果表と、生の実測を使い回して包み紙だけ計り直す `--wrapper-only` を足した。門 `tests/test_nonfinite_input_refused_2026_10_23.py` が台帳の包み紙経路で silent_finite が 0 であること(適用可能な全 op が FsValueError で拒否)を固定する。

- docstring/code 監査第2波の69行(68 op)を文書修正69件、コード修正0件、誤検出0件として整合した。
- docstring と実装の食い違い(監査 2026-10-18)第 3 波: 確信度 low の 75 行(71 op)を探針で再現し、説明 58・コード 12(road_row_distance / csi_design / jitter / lateral_offset / random_dropout / random_rotation / pc_lod_chain / plateau_parse ほか: 空入力・境界値・非整数・複素入力の拒否と別名の切断)・偽陽性 2 を整理、6 言語の訳も追随。

### ドキュメント — 研究コーパス4本を文献層へ接続

- 感度解析・不確かさ定量化・較正、収束型数値計算と光輸送、電子顕微鏡、工業用光学センシングの各コーパスについて、被引用数順で各軸の上位6本を選ぶ再現可能な目録を追加した。
- 各目録から文献ノートと逆引き索引を生成し、公開 op 索引との対応、目録の必須キー、文献数の下限、生成物の存在を門で検査するようにした。

- 全登録 op の基準入力、NaN、+inf に対する実測監査と、機械可読な台帳および日本語レポートを追加した。

### 修正 — docstring と実装の食い違い(監査 2026-10-18 の第 1 波)

- 監査対象の公開契約を実装・既存利用例に合わせて明確化し、MT 距離の空入力、星対応の内点不足、角丸矩形の輪郭描画(radius が幅より小さい場合を含む)を修正した。
- 各項目の回帰テストと演算子文書の翻訳指紋を同期した。

### 追加 — 材料の音響物性と自由キャリア吸収

- 超音波計算の 7 材料について、密度・縦波音速・減衰・音響インピーダンスと出典を材料レコードへ統合しました。
- `material_acoustic` と `acoustic_impedance_mismatch` を追加しました。
- `material_transmittance` に任意のキャリア密度と型を渡し、Si の固有吸収へ既存の自由キャリア吸収を合成できるようにしました。指定しない場合の結果は変わりません。

- 修正: 外れ値や定数で崩れていた NCC の窓検出。
- 修正: NCC モデルの subnormal スケール。

- 修正: NaN 画像で黙って有限値を返していた 9 op を fail-closed に。

- 12 演算子と domain・blob・型付き演算子について、正常な空結果、NaN 障害、入力型の取り違え、厳密／既定フォールバック経路を区別する fault-injection gate を追加した。

- 層ごとの壊れた演算を一時注入し、基準実行の失敗を除外して検出門を再計測できる変異探針を追加した。中断再開、時間上限、JUnit と JSON の記録に対応する。

- Add an evidence-based HALCON compatibility profile and a pinned comparison-test manifest.

- Studio に4つの作業モード、結果画像だけを一時的に大きくする表示、名前で隠れたパネルを呼び出す検索を追加した。モードごとのパネル調整は保存され、切替時も入力・処理手順・計算結果を変更しない。

- Studio の既存表示モードへ画像別自動・A/B 共通・手動の表示レンジを渡せるようにし、NaN/Inf と範囲外画素の警告、元値と表示値を分けた画素表示、元データまたは画面どおりの表示画像の保存を追加した。

### 追加 — 外観検査の前段 3 op(台帳 `opsaoi`。実装は 2026-09-15 にあったのに本線に入っていなかった)

- なぜ: `flat_field_correct` / `register_image` / `tiled_map` の実装と 45 本の試験は 2026-09-15 に書かれたが、作業枝(`ops2d/aoi-frontend`)に残ったまま本線へ入らず、利用者から見える公開面 4 層(`fullseye.<名前>` / `fullseye.op` / `fullseye.ledger` / `op_find`)では **3 op 中 0 op**、`docs/OP_INDEX.json` でも 0 行だった。測る層(`measure1d` / `blob2d` / `spc`)の**手前**の 3 段 —— 照明の落ちを戻す・基準画像へ合わせる・タイルごとの量を地図にする —— は、それに近い既存 op(`background_flatten` は引き算、`frame_align` は点の対応が要る、`scale.process_tiled` は量を返さない)では代わりにならない。
- `flat_field_correct`: `(I - D) / (F - D) * target`。cos⁴ ビネット + 暗電流 0.05 の合成で最大相対誤差 1.8e-16、dark を省くと 2.3e-01(隅 / 中心 0.4867、真値 0.1209)。`F - D <= 0` は既定で `ValueError`。
- `register_image`: 位相相関 + 上標本 DFT の平行移動 1 個を dict で返し、`peak_ratio` / `ambiguous` / `residual` / `consistent` を必ず一緒に返す(回転 5 度は `consistent=False`)。しきい値(`ambiguity_ratio` / `residual_tolerance` / `max_shift`)に NaN・0 以下を渡すと判定が黙って False に固定されるので入口で拒否、`upsample` は 1000 まで(本線に載せる便で追加)。縞(片方向だけ模様が無い)を `ambiguous` が捕まえない限界は docstring と門に固定。
- `tiled_map`: タイルごとの統計の地図。端数のタイルを黙って捨てず、捨てる指定のときは `dropped_tiles` / `covered_fraction` を返す。
- 台帳 `opsaoi`(新語なし: `image2d` / `table`)、op ノート 3 枚 + 族ガイド、6 言語の要約訳、Studio ヘルプ、作例 `examples/aoi_frontend_tour.py`、試験 `tests/test_aoi.py`(58 本、docstring の呼び出し例の実行を含む)。探針の dead_knob: `register_image` のしきい値 2 本は乱数の探針入力では量がしきい値から遠く「効かない」と出たので、量がしきい値の間に来る入力(8 px 市松 + 二重写り)を `tools/ledger_contracts._knob_builders` に足した(台帳に足して黙らせてはいない)。

### 追加 — カメラ校正の 21 op を台帳 `opscalib` で公開面へ(実装は 2026-08 からあった)

- なぜ: `calib` / `caltab` / `fit_transform` の実装と 30 本超の試験は 2026-08 から同梱されていたのに、21 op について公開面を引くと `fullseye.<名前>` は **21 中 1**(`camera_calibration` だけ)、`fullseye.ledger` は **0**、`docs/OP_INDEX.json` は **0 行**、`docs/ops` の op ノートは **0 枚**、`fs.op_find("caltab")` は **0 件**だった(2026-10-23 実測)。外部の AI 2 体が独立に「カメラ校正の op は確認できなかった」と報告していた。後: 21 op すべてが `fs.ledger` / OP_INDEX / op ノート / 6 言語の要約訳 / Studio ヘルプから引ける。
- 台帳 `opscalib`(5 カテゴリ: project / plane / target / calibrate / fit。新語なし: 画素と平面の点は `keypoints`、3-D 点は `points`、3x3・4x4 の同次変換は `matrix`、校正板と結果の dict は `table`)。載せなかった実装(同名で座標規約の違う `vector_to_hom_mat2d`、別名 3 本、相対姿勢の代わりに文字列を返す `binocular_calibration`、歪みを推定しない `mosaic` の歪み込み対応推定)は理由を台帳の docstring に記録。
- 現行の門に合わせて直したもの(契約変更): 21 op の入口で非有限・空・形違いの入力を `ValueError` にした(以前は NaN の点が NaN の画素に、`cam_par` の鍵の欠けが `KeyError` に、視線と平行な点が inf に、`gen_caltab(1, 1)` が `ZeroDivisionError` に、`points` の無い板が黙って既定の 7x7 板に、`disp_caltab` が画像の無い dict をそのまま返していた)。`hand_eye_calibration` は姿勢 3 未満・回転軸が 1 方向だけ(X の回転が決まらない)を拒否。`vector_to_rigid` / `vector_to_similarity` は src が 1 点に重なる入力を拒否。
- 探針が見つけた効かないつまみ 2 本を直した(台帳に足して黙らせていない): `gen_caltab` の `spacing` は返りのどこにも効いていなかった → 返りに `create_caltab` と同じ板の記述(`points` [mm] / `spacing`)を足し、そのまま `sim_caltab` / `find_marks_and_pose` に渡せるようにした。`find_marks_and_pose` の `max_reproj_rms` は拒否の線にしか効かない → 拒否の線までの余裕 `reproj_margin` を返す。`thresh` は二値の合成板では動けないので、探針に灰色で片側が暗い板を足した。
- 族ガイド `docs/ops/calib/guides/camera_calibration.md`(最初の 1 本の回転行列が直交でなかったのを直した)、docstring の呼び出し例と、それを実行する門 `tests/test_opscalib.py`(42 件)。

### 修正 — 外部報告(0.8.0 の端条件、2026-10-22 受領)

- NCC のテンプレートと探索画像を必要時に独立した2のべき乗で正規化し、有限の非定数画像の極端な大きさでも相関係数を求められるようにした。
- 極小または極大な回転矩形の厳密交差面積を相対尺度で計算し、微小な正の面積と真の接触を区別するようにした。
- 回転矩形の厳密交差面積で、大小差・遠い中心・浅い離隔が誤った面積を返していた問題を修正した。

- NCC は探索画像全体が定数なら積分画像を作らずゼロ写像を返し、局所的な定数領域の厳密再計算を上限64 MiBのブロックにまとめるようにした。

- 失敗と正常な空結果の監査台帳を追加し、domain 操作で不正な型、形状、NaN/inf を専用例外として通知するようにした。

- 逆離散ウェーブレット変換の合成を係数ごとのスライス加算に変え、出力と加算順を保ったまま添字散布行列を除いた。

- `gum_monte_carlo(stream=True)` が相関入力と非線形モデルも64 MiB以下の行ブロックで処理し、全標本×成分の行列を保持しないようにした。乱数列の割当てが変わるため既定経路は維持した。

- `_ncc_map` の512×512画像・8/15/16/32/64テンプレートを5回中央値で測定。randomは変更前0.115494/0.356461/0.027577/0.027205/0.024870秒、変更後0.116453/0.356897/0.026527/0.026600/0.025761秒、DC+1e6は変更前0.742649/0.943498/0.615483/0.698821/0.987110秒、変更後0.724797/0.984765/0.669704/0.739154/1.038301秒（Windows、py3.11）。ブロック化は最大差5.55e-17でビット一致しなかったため採用せず、既存ループを維持した。

- `_ncc_map` の512×512画像、サイズ7/8/9/15/16/17/31/32/33を5回中央値で測定。randomのfallback率は変更前後とも全て0%、時間は変更前0.093743/0.113507/0.138235/0.358469/0.027835/0.027368/0.027780/0.027232/0.027847秒から0.023674/0.023164/0.023502/0.023644/0.024055/0.025178/0.024200/0.024045/0.024148秒、DC+1e6は93.235/95.093/96.472/99.643/99.735/99.847/100/100/100%から全て0%、1.128436/1.166500/1.207564/1.516455/1.180512/1.185536/1.347987/1.377629/1.344309秒から0.024393/0.024236/0.024131/0.024865/0.025674/0.024492/0.024264/0.024980/0.024569秒、低コントラストは変更前後とも全て0%、0.094807/0.113363/0.138216/0.361590/0.028206/0.028148/0.027105/0.028454/0.028040秒から0.024482/0.023516/0.024399/0.024519/0.024618/0.024896/0.024467/0.025211/0.025145秒。96×96の直接Pearson相関との差はrandom 6.99e-14、DC 2.22e-16、低コントラスト1.88e-10、定数patch 2.13e-13以下で、最大位置と既存fixtureは完全一致。

- `find_ncc_model` に複数候補、テンプレート矩形のIoU抑制、放物線サブピクセル補間を追加し、旧 `find_ncc_models` も同じ検索核へ統合した。既存fixtureの最大差は0、順序差なし。

- `create_ncc_model` は入力と独立した float64 コピー、正規化済みテンプレート、ノルム、形状、原点、入力 dtype、版を保持し、準備済み経路と生テンプレート経路の NCC map はビット一致する。

## 0.8.1 — 2026-10-22

### 追加 — HALCON 比較キット A(定義域の保持・絶対画素距離・縦横独立の平均窓・連結成分の近傍指定)
- `reduce_domain` / `change_domain` に、HALCON と同様に定義域外の画素行列を保持する `keep_pixels=True` を追加しました。既定のゼロ化動作は変わりません。
- 正規化しない絶対画素距離を返す `dist_transform_abs` を追加しました。
- 幅と高さを独立して 1～15 の奇数へ割り当てる `mean_box_wh` を追加しました。
- `connection_opts` で 4/8 近傍と成分数上限を明示できるようにしました。`connection` は ABI 契約どおり 8 近傍・上限なしです。
- `connection` の全バックエンドを 4/8 近傍の境界・穴・乱数領域で比較する回帰ゲートを追加しました。
- 動画フレームの連結前に要素数と float64 コピー費用を検査し、拒否理由へ形状・型・バイト数を含めました。

## 0.8.0 — 2026-10-22

0.7.2 は PyPI に公開しなかった(修正版のまま本版へ合流)。下の 0.7.2 の節の修正も本版に含まれる。

### 追加
- Studioで現在の処理をフォルダへ適用し、同じ設定のまま進捗・停止・同名ポリシー・失敗継続・画像と数値CSVの保存を扱えるバッチ実行を追加。
- 性能改善 20〜29 便の公開 helper 9 個に、再計算・一時メモリを減らす使い分けの能力ノートと、従来結果との一致を自己検査する実行例 5 本を追加。

### 修正
- 例 `perf_hankel_plan_and_piv_stream.py` が、省メモリ版を唯一の経路にした `unpack_lsb` に消えた `method` 引数を渡していた(素朴な展開を参照にして比べる形に)。
- `unwrap_phase_2d(crop_valid=True)` の一致の門は、島ごとの 2π の整数倍のオフセット(skimage 0.25/0.26 で変わる)を除いて比べる。docstring と本文訳 6 言語も「完全一致」から言い直した。

### CI
- `tools/merge_test_durations.py --baseline`: 各片の durations は走らなかった試験の値を seed のまま含むので、seed と同じ値は観測として数えない(最初の run では seed の平均値が max で実測に勝ち 16,860 件が平均値のまま残った)。master の run 39678056044 の 18 片を合流した実測 22,053 件を `.test_durations` として commit。
- 全数スイートを 6 片に分け、実測時間(`.test_durations`: 手元の実測 3,900 件 + 平均で初期化した 17,310 件。Linux の artifact で更新する)で均す。pip をキャッシュし、文書だけの変更は文書の門だけ走らせる。PR の片は py3.11 のみ(#79)。

- CI の全数テストを実測時間に基づく6分割へ変更した。分割ごとの時間をartifactへ保存して統合できるようにし、pipキャッシュとドキュメントだけの変更に対する専用検査を追加した。

- `estimate_normals(method="fast")`: batched covariance solves agree within `2e-12`; measured 12.6 times faster on 4,000 points.
- `principal_curvatures(method="fast")`: analytic two-value solves agree within `2e-12`; measured 1.09 times faster on 4,000 points.
- `laser_line_coherent(method="fast")`: output-resolution accumulation and the zero-roughness reuse path agree within `2e-15`; measured 5.6% lower peak memory generally and 6.74 times faster at zero roughness.

- `car_hybrid_astar`: the optional `method="fast"` skips collision checks for branches already dominated in the same search cell.
- `car_hybrid_astar`: the optional `method="fast"` reuses up to eight analytic-shot candidates from its heuristic.

- `fit_torus(axis_parameterization="tangent")`: 軸を接平面の2自由度で更新する選択モードを追加しました。中心・半径・符号を除いた軸差は試験した全面点群で 1e-9 未満、120,000点で 4.59 倍高速です。既定の3成分軸経路は変更していません。
- `track_points(method="sparse")`: 少数点向けに局所窓だけを探索する選択モードを追加しました。整数平行移動では既定経路との差を 1 pixel 以下とし、768×1,024 画像の3点で 41.26 倍高速、ピークメモリは 192.7 MB から 0.02 MB です。
- `integrate`: 視錐台と交差しない voxel block を保守的に除外する既定経路へ変更しました。視錐台端と表面手前の空き空間を含め TSDF と重みは完全一致し、144³ voxel で 9.48 倍高速、ピークメモリは 340.4 MB から 24.7 MB です。
- `_signed_distance_to_polyline`: 区間の包囲箱木で候補を厳密に除外する既定経路へ変更しました。同距離では従来どおり最初の区間を選び、結果は完全一致します。1,000 点と 6,000 区間で 3.06 倍高速、ピークメモリは 384.2 MB から 1.0 MB です。
- `sart_reconstruct`: 投影と逆投影の幾何を角度ごとに再利用し、既定動作とビット単位で同じ結果のまま、96×96・72方向・2反復で 1.77 倍高速化しました。
- `regionprops3d` の 6 近傍表面積を、同一結果の隣接スライス比較へ変更（430³、0.1751 秒→0.0790 秒、0.45 倍、ピーク 161.1 MB→79.3 MB）。
- `mls_smooth(order=0)` に重み付き平均を直接使う `method="mean"` を追加（従来既定は維持、許容差 `rtol=1e-12, atol=1e-14`、7000点で 0.2191→0.1502秒、0.69倍）。
- `unwrap_phase_2d` に有効領域だけを処理する `crop_valid=True` を追加（既定の全面処理は維持、結果は完全一致、1600²疎マスクで 0.1057→0.0099秒、0.094倍）。
- `fit_torus` に管半径を平均距離として消去する `method="eliminate_r"` を追加（既定は維持、残差許容差 `rtol=1e-10, atol=1e-12`、30000点で 0.2723→0.2032秒、0.75倍）。

- `fill_holes`: 孤立・細長・境界の穴で結果がビット一致する稀疎更新を既定化し、1200² で 1114.5 ms から 175.9 ms (6.34倍)に高速化。
- `bilateral_filter_depth`: 完全一致する64行分割を既定化し、401×517 で 792.9 ms から 198.5 ms (3.99倍)、ピーク割当を19.2 MBから10.5 MBに削減。
- `joint_bilateral`: 完全一致する64行分割を既定化し、401×517 で 771.5 ms から209.5 ms (3.68倍)、ピーク割当を22.8 MBから14.8 MBに削減。

- StudioでエクスポートしたPythonを隔離プロセスで再実行し、全段のshape・dtype・有限値・NaN位置・数値許容誤差をGUI結果と照合して、最初の不一致段をProblemsへ示せるようにした。

### 性能
- ロバスト照度差ステレオのマスク別再計算を再検証し、数値差と多種類マスク時の低速化が門を満たさないため公開経路には追加しませんでした。
- 次数保存グラフの帰無標本でも、三角閉路数の二回目の密行列積を省きました。
- 向き付き点群の巻数場に、周波数領域で三成分を合算する選択式の ``method="fast"`` を追加しました。
- 動画の整数 RGB フレームを三チャンネルの float64 配列なしで輝度化する ``gray_backend="float_direct"`` を追加しました。
- 頂点法線に、面法線を成分別に集約する選択式の ``method="fast"`` を追加しました。
- メッシュの連結成分ごとの頂点再番号付けで、全頂点長の一時配列を繰り返し確保しないようにしました。
- 地形変位が全点でゼロになる場合は、結果に影響しない頂点法線の計算を省きます。
- 剰余候補の採点では、全標本で重みがゼロの帯域を計算から除きます。
- ライン走査の同期誤差が一定の場合は、累積表を作らず直接位置を求めます。

### ドキュメント
- PoC 展示館を「何を測るか」「どう測るか」「装置」の 3 部構成にし、センサーと計測器の物理・生出力・固有の破綻を扱う 32 展示の装置棟を日英で追加。

- 一次元関数の長系列照合、ゼロ交差、複数位置の値取得を高速化した。
- グラフの rich-club 曲線と複数グラフの重み集計を高速化し、一時配列を削減した。
- 実験計画の点間最小距離と直交表の強度検査を高速化し、一時配列を削減した。
- 三次元シーン読込で複数ノードが共有するアクセサーのデコード結果を再利用するようにした。
- grouped packed pixel の展開で全入力を 16 bit 化する一時配列を省いた。
- PIV の時系列統計を欠測値の標本集合を保った逐次集計へ変更し、速度場履歴の保持を省いた。

- Studio now shuts down overlapping run-worker QThreads deterministically, preventing a late older generation from causing a native crash during window cleanup.

### 修正
- 正規化相互相関の固定絶対値を除き、微小・巨大スケールと大きな直流成分でも同じ相関値を返すよう修正した。
- 回転矩形の交差面積を厳密計算する方式を既定とし、格子近似の範囲が回転後の頂点を含むよう修正した。
- domain 付き画像を処理領域の取得・縮小・変更・切り出しへ連鎖でき、縮小時に既存領域との積を取るよう修正した。

- README と RAG ガイドの実装由来の件数を `regen_all` で更新し、数値だけが変わった翻訳の鮮度指紋も安全に追従するようにした。
- `dynsys_lyapunov_spectrum`: 外部レビューで判明した、非線形系の接方程式が各段で同じ始点のヤコビ行列を使い、実質 1 次精度になっていた不具合を修正。状態と接行列を同じ中間状態で 4 次積分する。
- `dynsys_lyapunov_spectrum`: 外部レビューで判明した、`round((t_end - burn_in) / dt)` が 0 のとき警告と NaN を返していた不具合を修正。要求時間を超えて 1 刻みに切り上げず、引数と算出刻み数を含む `ValueError` を返す。

### 修正 — 外部監査（0.7.1 の横断監査、2026-10-21 受領）
- 微小回転の剛体変換で、指数写像と対数写像の桁落ちおよびゼロ除算を防いだ。
- 偶数辺画像の補間倍率 1 の自己相関で、ナイキスト成分が半減する誤りを修正した。
- 障害物の膨張半径が非有限値のとき、入力格子を壊さず明示的に拒否するようにした。
- 三角測量で対応点の形状と個数を検証し、空入力の出力形状を定義した。
- 画素のビット列展開で、生のバイト列と数値配列を同じ結果に復号できるようにした。
- ガウス求積と多次元求積で、有限区間用の規則に非有限境界を渡した場合は拒否するようにした。
- 動画入力の形状と要素数を変換・連結・有限値走査より前に検証し、過大な確保を防いだ。

### Changed — 重複する変換と一時配列を削減
- 3 次元領域の重心計算、3 固有値の絶対値順、スペクトログラム、画像相関、距離・速度マップ、信号フィルターの内部処理を軽量化しました。数値結果と公開 API は従来どおりです。

- 幅広の読み出し回帰を双対問題として解き、実効次元の計算から固有値分解を除きました。
- 疎な結線の状態更新、外れ値当てはめの打ち切り、反復復元の固定核再利用を追加しました。
- 点群特徴量をブロック処理し、全焦点画像では実際に使う焦点面だけを生成するようにしました。
- 整数画像のヒストグラム合わせで順位区間を値ごとに処理し、画素全体の並べ替えを除きました。

### Changed — 不要な計算の除外
- 欠測のない矩形の高さ場では、平面・二次曲面を分離可能な直交基底へ投影し、大きな設計行列を作らない。
- 空間彫刻は前の視点で残った voxel だけを次の視点へ射影する。
- 一般化 Procrustes は個体ごとの中心化を再利用し、小行列の SVD をまとめて計算する。
- 疎なラベル番号は内部で連番化し、最大ラベル番号に比例する作業領域を作らない。
- 球候補は面積で先に除外し、重心と半径を各候補の包囲箱内だけで求める。
- 全重みが正のロバストスプラインは、対称正定値な片側帯行列として解く。

### Changed — 指標間の共通計算と候補の絞り込み
- 画像指標の一括計測で二乗誤差と同時ヒストグラムを共有し、散布 B スプライン評価を一括化した。
- メッシュの層切断を高さ範囲で絞り、輪郭の塗りつぶしをアクティブエッジ表へ変更した。
- 光子到着時刻、薄膜探索、逆短時間フーリエ変換で重複計算を省き、反復する分光積分向けの累積表を追加した。

- 数値変換の条件付き高速経路を追加した。等間隔の伝達関数応答、画像の onion Abel 逆変換、Gauss 求積、明示指定した Chebyshev 第2種点の重心補間、診断を省いた DCT、剛体 pose の逆変換で、成立条件を検査してから専用計算へ切り替える。

### Changed — 同値な更新式と必要な統計量だけを計算
- Gray 符号の復号を並列 prefix XOR にし、指定順位画像は全順位を並べず直接確定するようにした。
- インペイント反復内の未使用だった平滑化勾配を除き、主成分分析は中心化配列を共分散と射影で共有するようにした。
- 一致度はカテゴリ二乗の表を作らず周辺度数から求め、指数移動平均は同じ初期状態を持つ一次フィルタで計算するようにした。

- 異常検知の保証付き運用点は、単調な二項比率の信頼下限を二分探索し、大標本での探索を高速化。
- 領域重なり曲線は、指定した偽陽性率までに必要な範囲だけを並べ替え、同点と補間点を保ったまま高速化。
- 最大木は規則格子の近傍をオフセットから列挙し、画素ごとの近傍リストが占めていたメモリを削減。
- 到来方向推定の波源数選択は固有値の逆累積量を使い、自動選択時の共分散行列と固有分解を部分空間計算と共有。
- 到来方向推定の自動選択と波源数指定は固有分解を共有する。固有ベクトルは線形代数実装間でビット一致を保証せず、等価な信号部分空間の主角は 1e-7 rad 以内とする。

### Changed — 照合・特徴点・輪郭・形状記述子の計算量と一時メモリを削減
- テンプレート照合を局所和と相関へ置き換え、照合窓ごとの Python ループを除いた。小さいテンプレートは直接相関、大きいものは FFT 相関を使い、ほぼ一様な窓だけ従来どおり直接計算する。
- FAST コーナーの円周判定を 16 ビットのマスクと連続ビット表へ置き換えた。共円輪郭の円当てはめは入力ごとに一度と統合後だけ、楕円フーリエ記述子の特異値分解は全高調波を一括して計算する。

- SVDを使う設計行列を形状に応じて縮約し、横長行列の零空間は従来どおり保持しました。等方ガウシアンのvoxel化と3Dアフィン変換の一時配列を削減し、有向矩形の交差面積に厳密計算モードを追加しました。

- フラクタル次元、散布点補間、点群法線、三次元分水嶺、遮蔽判定で重複していた準備計算と不要な一括計算を省き、従来と同じ結果のまま処理時間と一時メモリを削減しました。

- `blob_select` の面積・画像端接触と `blob_select_largest` は、選択に不要な全特徴量を計算せず、ラベルの個数と外接箱から直接選ぶようにした。
- 測地膨張による再構成を、全画像の反復から前後走査と更新画素のFIFO伝播へ変更した。
- 半径9以上の円盤による二値形態処理は、同じ離散円盤を表すユークリッド距離変換へ切り替えた。
- `vol_equalize` はbin番号配列をヒストグラム集計とLUT適用で共有し、大きなボリュームの一時メモリを削減した。

- グレー共起行列の画素走査を行ブロック単位のベクトル集計へ変更し、大画像での一時メモリを制限した。
- 点群のユークリッドクラスタ抽出は従来の高速な厳密経路を既定のまま保ち、全近傍辺を保持しない省メモリ版を ``method="low_memory"`` で選択可能にした。
- 最遠点サンプリングで最小二乗距離を再利用し、選択済み点の更新を新規選択点だけに限定した。

### Changed — ボリューム読込・変形ワープ・整数 CRT の一時処理を削減
- `.npy` はファイル写像から所有する `float64` 配列へ直接変換し、`.npz` は配列ヘッダーの次元と容量を検査してから本体を展開する。変形ワープは標本座標をカラーの各チャンネルと Demons の反復で共有し、整数 CRT は累積値と基数積を桁ごとに持ち越す。結果、補間規約、入力拒否条件は従来と同じ。

### Changed — 形状マッチングの探索を結果不変のまま高速化
- ピラミッド探索は同じ階層・座標の採点を再利用し、候補の個数・順序・スコアを変えずに重複計算を省いた。階層の勾配はあらかじめ正規化し、生の勾配画像と置き換えて常駐メモリを増やさない。
- 256×256 以上のスコア地図から複数件を拾う非最大抑制は、64×64 タイルの最大値を管理し、抑制が触れたタイルだけを再走査する。同点の行優先順、しきい値、検出結果は従来どおり。

- 多項式近似の行列分解を 1 回に減らし、OCT 境界追跡の大きなジャンプ幅を線形時間で処理した。3 次元ラジオシティの候補判定は `memory_budget_mb=256` 以下なら従来の高速な一括経路を保ち、超える場合だけ自動でブロック化する。数値結果、同点時の経路、相反則は従来どおり。

- 天体画像の開口測光に省メモリの `method="patch"` を追加し、イベント画像の整数移動と最終時刻面の後ろ向き走査、接触滑りの一変数・剛体移動つき最小二乗、ドリズル再標本化の疎行列計算を高速化した。星像当てはめの解析ヤコビアン、積層反射の同一層結合、モアレ周波数の集約、輪郭追跡の狭い逆引き表も追加した。合成星の打ち切り描画、定常ゲイン、逐次統計、解析的な雑音分散は明示指定時だけ使い、既定の厳密経路を保つ。

- 関数内部の一時配列を削減し、補間・低食い違い列・格子測地距離・NURBS 曲面・カルマン平滑化・点群位置合わせを省メモリ化しました。

### Changed — 3D 復元・周波数処理・点群・形状当てはめの省メモリ化
- 位相復号と構造化光三角測量の中間配列を減らし、4 枚位相シフトの専用モードを追加した。点群近傍照会と楕円体散布行列には、既定結果を変えない選択式のブロック処理を追加した。
- 3D 周波数フィルタの Gaussian 伝達関数を軸ごとの因子で計算し、復元には全ゼロ観測の早期終了を追加した。選択式の分割畳み込みは撤回した。12×13×14・2×3×4核・3反復で既定経路の4.13倍、128×129×130・7立方核・3反復で2.56倍の時間を要し、省メモリ効果に見合わなかったためである。
- 光学フローの固定係数とワープ座標を再利用し、ボクセル集約・円錐/トーラス/楕円体当てはめの不要な再計算を除いた。

### Changed — 光学・電子顕微鏡・経路探索の省計算
- ファイバーモードの二分法と零点計算、共振器の位相信号、照度計算、電子顕微鏡の波動計算と焦点推定、テレセントリック掃引、複数台の経路探索で、結果を保ったまま不要な反復・一時配列・再計算を減らした。マルチスライス計算は完全一致する逐次加算を既定化し、512×513×20 で 0.667 秒から 0.675 秒（1.01 倍）のまま入力全体の変換コピーを除いた。

- Reduced temporary allocations and repeated transforms in mesh repair, curve analysis,
  signal filtering, phase unwrapping, calibration, video I/O, and motion measurement;
  exact behavior remains the default where the faster path can change rounding.
- `motion` の動き領域集計、モデル展開、イベント検出を高速化し、動きエネルギー列の全フレーム保持を不要にした。支配的動き推定には既定の丸め順を保つ経路に加え、複数右辺を一括処理する選択式の高速経路を追加した。
- Added selectable low-allocation paths for mesh smoothing, eager video reads, and
  phase-video reconstruction, plus a composite point-cloud curvature API; exact
  evaluation order remains the no-argument default. The selectable curve-resampling
  variant was withdrawn: it was 1.75x slower for 500→800 points and 1.66x slower for
  2.5M→2.8M points than the exact path.

### Changed — 性能改善 第22便

- 粉末反射の指数列挙と構造因子をブロック処理し、格子追い込みでは候補行列の全コピーを省いた。
- スペックル自己相関の断面を軸別変換で求め、三次元再構成では法線場を成分ごとに処理し、境界面を四面体の隣接情報から選ぶようにした。
- 測光再構成に画素ブロック指定と上位成分だけを求める高速方式を追加し、対応点の三角測量を一括処理した。
- 触覚像の三方向照明、半径線補間、半径方向集計を一括化した。大変形の半径比には閉形式と小ブロック求積を使う高速方式を追加した。
- `reconstruction` の合焦深度を全層保持せず逐次更新し、配列のチャネル選択では不要な再スタックを省いた。既定の結果、同点、NaN の扱いは従来どおり。
- `regions_setops` の境界箱、空間選択、隣接候補の走査を削減した。空領域と膨張回数が非正の場合を含め、従来の判定と順序を保つ。
- `tacdome` の接触半径からの逆算で、二分法中の固定求積係数を再利用するようにした。根と最終結果は従来どおり。
- 方位積分にピークメモリを抑える `memory_budget` 指定を追加した。既定経路は速度を保つため従来どおり。画素ごとの接触半径当てはめでは候補に依らない内側の残差を再利用し、接触像の半径判定は接触周辺だけで行う。

- 性能改善（第23弾）: 相関次元の距離配列を凝縮し、半径別集計を一括化。複素反復は未確定画素だけを更新し、集合内部の既知領域を反復前に除外。等間隔円のLaurent係数に選択式高速経路を追加。体積線プローブに検証・補間係数を共有する読み取り専用準備オブジェクトを追加。線形常微分方程式の4次更新行列を再利用。

### 改善 — 数値演算の一時メモリと再計算を削減
- Hankel変換の核を再利用できる準備オブジェクト、DWT解析の省メモリ化、動径画像変換の省メモリモードを追加。
- 近傍統計・力学系・縞周期・LU診断の不要な全配列コピーと行列積を削減。
- 1次元座標軸から直接SDFを評価する入口と、平面距離の選択式高速計算を追加。

- 偏光解析を1回の当てはめに統合し、ロバスト照度差と材料別照明推定に分割・整列経路を追加。
- ばらつきモデルのMAD・位相移動・採点キャッシュ・校正値収集を省メモリ化し、反復位置合わせの不要な統計を省略。
- 触覚校正の重複分解を除き、位置依存予測・LUT構築・逆引きに分割処理と近傍木方式を追加。
- 停止判定付き反復復元で随伴スペクトルと観測値抽出を再利用し、履歴不要時の保持量を制限。
- Chebyshev係数に高速方式を追加し、不等間隔周期図に周波数分割方式を追加。評価の選択式高速方式は撤回した。11×10×9×8係数・1,003点で既定経路の1.26倍、18×17×16係数・25,000点で2.37倍の時間を要したためである。
- 3次元占有格子の構築と距離問い合わせを分割処理し、大規模な点群で一時メモリを削減。

- ばらつきモデルの校正では、校正に不要な領域解析と確率計算を省略し、同一の標準化値からしきい値を求めるよう改善。
- 3次元占有格子の膨張処理で不要な距離変換を省き、距離場計算の一時配列を再利用して、結果を変えずに実行時間とピークメモリを削減。

- 大きな深度画像を行単位に分割できるようにし、疎な穴の補間では対象画素だけを更新できるようにしました。
- 文字線の走査履歴を連続した画素番号で保持し、一時メモリを削減しました。
- 光輸送の形態係数を分割生成できるようにし、保持済み係数の再利用と無反射要素の縮約で計算量を削減しました。
- 主成分の平行分析で、メモリ上限を指定した逐次集計を選べるようにしました。
- 逐次標本平均で、履歴を間引く間隔または最終値だけを選べるようにしました。
- 前景が疎な陰影画像では、前景の法線だけを高精度化して計算するようにしました。
- 三角形面の向き検証で辺配列を整列して集計する選択経路は撤回しました。退化・非多様体の3小例で既定経路の4.86倍、250,000面の鎖状メッシュで1.86倍の時間を要し、省メモリ効果に見合わなかったためです。

- 深度補間、文字領域、光輸送、応答曲面、固定点反復、画像縮小で、結果の互換性を保ったまま一時配列と重複計算を削減しました。

- 感度解析、3次元ランレングス領域、偏光形状推定、スーパー二次曲面フィットの一時配列と再計算を削減し、結果一致を回帰テストで固定した。

- 3 次元描画では、単一の大きな三角形も画素対の上限内で処理し、内部判定の走査線で不変な三角形項と一様細分の辺対応を再利用します。帯域外の地形ノイズ評価も省きました。
- 剰余故障位置の逐次選択と画像帯域カーネルの共有により、一時結果と重複計算を削減しました。
- 符号付き距離場の最近傍照会をスラブ化し、座標グリッドのピークメモリを削減しました。
- 四元数相関と Riesz 変換に、半スペクトルを使う選択式の高速経路を追加しました。

### Changed — ボリューム変換の条件限定経路
- 同一形状の複製、整数平行移動、直角回転を厳密条件で短絡し、変換先配列を再利用できるようにした。対角変換には既定の完全一致経路を保ったまま、低メモリの選択式高速経路を追加した。
- 四元数相関の逆変換を4回へ集約し、対称成分からの復元で大きな一時配列を作らないようにした。単成分信号の三指標を一度に求める入口を追加し、動きの増幅を行わない場合は不要な方向成分を計算しない。
- 剰余からの候補探索では、全候補の安定整列をせず、同点時の候補順を保ったまま最良値と次点だけを選ぶようにした。

- 信号解析の非重複 RMS とゼロ交差を高速化し、点事象スペクトルにメモリ上限付き経路を加えた。
- 一次元関数の逆関数処理を軽量化した。
- 疎グラフの三角閉路計算を軽量化した。
- packed pixel 展開は raw buffer と uint8 配列で同じ結果を返し、1〜16 bit の完全一致する省メモリ経路を既定化した（800万画素・12 bit の中央値で 242.1 ms から 236.8 ms、1.02倍）。
- PIV の外れ値検査に行 chunk 版を加え、少数外れ値の置換では対象近傍だけを集計するようにした。

### Changed — 性能改善 第29便
- 三角閉路数の計算で二回目の密行列積を省き、整数の結果を維持した。
- 疎なグラフの交換対称性を既存辺だけで照合するようにした。
- 最大最小距離の候補評価を、現時点の最良値を超えられない時点で打ち切るようにした。
- 10/12ビットのビット列展開で巨大なビット配列を作らず、入力不足を割り当て前に検出するようにした。
- 相関ピーク比の計算で画像全体の複製を省いた。

- PoC 2026.022 / 2026.033 / 2026.120 の主図を装置の生出力へ改めた。面走査干渉の48面スタック・高さ・品質、4方向偏光モザイク・Stokes・DoLP・AoLP、表面カラー検査と投影再構成した断層像を追加し、旧グラフは検証節へ移した。帯域半減、偏光子なし、水等価ファントムの破壊探針で類似性の門も固定した。

### 改善 — 撮像装置らしさを検証できる三つの PoC
- 2026.023 は 9×9 の視点モザイク、マイクロ画像配列、水平・垂直 EPI、24 枚の再合焦動画、視差の真値・誤差図を追加した。EPI 勾配は既知視差との差 0.05 px/view 以内を必須とし、角度順を反転した破壊探針も置いた。
- 2026.043 は不均一な加熱、20 mK の NETD、0.08 K RMS の NUC 残差、固定パターンと欠陥画素を含む熱時系列を追加した。早期冷却の log-log 勾配 -1/2、ピーク時刻の深さ二乗則、熱拡散率を倍にした探針を検査する。
- 2026.078 は地面テクスチャ、斜視投影、ガラス反射、セル境界、光学ぼけ、固定パターンを含む 640×512 の航空熱画像を追加した。温度差、面間ばらつき、入射角に対する反射勾配、NUC を外すと固定パターン検査に落ちることを数値で確かめる。

- PoC 2026.263〜270 に動画(MP4+GIF)を追加: 熱位相の収束、異常閾値、スポット最適化、FFT海面、曲面像面の視野、濡れ面のてかり、処方ずれ、公開処方の視野角が動く。

- 装置出力が見えなかった4件の実証例を改修。距離画像・イベント列・電子顕微鏡像・暗画像/平坦画像を主図にし、固定模様、欠陥画素、走査雑音、不応期などの装置固有アーティファクトと外部根拠に対する類似度ゲートを追加。

- Studio の型付き `table` 入力で CSV の実列を役割へ割り当て、ヘッダー形式ごとに再利用し、不均衡なゲージ R&R データを該当組つきで実行前に拒否できるようにし、列割り当てとデータ確認の表示を 7 言語に対応した。

- 設計ノート(docs/DESIGN_NOTES*.md)を再生成した: CAD 走査偏差 PoC の図の変更(d1981a0d69、#62)でソースが 2 行伸びたのに生成物が古いままだった(行番号 L895… → L897…)。生成器の行数えは `str.splitlines()` から `
` 境界に揃えた(この件の原因ではない。今回のソースでは両者の行数は同じで、環境差も無い)。設計ノートが最新の生成と一致する門を追加した。

- 反り危険度の地図で、疑似カラー上の数値を背景に応じた読みやすい文字色で表示するようにした。
- PoC の深度・高さ・視差・変位図に、実測器に近い虹色疑似カラーと単位付きカラーバーを追加した。

### Added — 製造公差を MTF・歩留まり・補償ストロークまで追う `lenstol` 8 op
- 面・群ごとの曲率、厚み、屈折率、アッベ数、偏心、傾き、非点不整、くさびを行にし、一様・正規・切断正規の Monte Carlo、Wilson 95 % 歩留まり区間、複数の補償変数と移動量、中央差分と解析分散による RSS 感度を返す。失敗光線は捨てずに数え、面不整は実際のサグとして実光線を通す。PoC 2026.271 を追加。

### Added — 処方から撮るプレノプティックカメラ
- `plenoptic` 6 op を追加。周期球面 MLA、主レンズとの F ナンバー整合、処方を通す生センサ撮像、白画像からのサブピクセル格子校正、4-D 光線場への復号、再合焦スロープから物体距離への近軸変換を提供する。MLA 境界に当たる光線と格子残差の大きい校正は値を返さず拒否する。
- PoC `poc_plenoptic_camera`（収蔵番号 2026.272）は合成場面だけを使い、主レンズ + MLA + センサの一回の撮影、生のマイクロ像、サブアパーチャ像、撮影後の再合焦と深度換算を示す。

### Added — 同じ粒子を走査像と透過像で測る
- PoC `poc_sem_tem_same_particle`(収蔵番号 2026.273): 同じ14粒子の真値台帳から二つの像を作り、52 nm粒子の面積相当径を走査像で+4.16 nm、透過像で正焦点-0.18 nm・焦点外れ12000 nmで+9.82 nmと測った。接触対は距離変換と既存の分水嶺で14個に分け、走査像の±5°視差と透過像の±60°限定角再構成も共通真値で採点する。静止画5枚と焦点掃引24コマの動画1本。新しいopは追加しない。

### Added — 同じ3次元場面の間接ToFと直接ToF
- PoC `poc_tof_camera`(収蔵番号 2026.274): 荷台の箱、二面コーナー、光沢面、透明板、細い柱、暗明市松を同じ光線真値で測り、20/80/100 MHz・4相の位相方式と光子到着ヒストグラム方式を閉形式で採点する。非曖昧距離、雑音予算、高調波の周期誤差、多周波アンラップ、多経路分離、フライングピクセル、時間ビン、pile-up、反射率、箱体積を比較し、24コマの光前線動画を含む6図を作る。新しいopは追加しない。能力ノート `docs/capabilities/tof-camera.md`。

### Added — 全方位画像と立体表示: `omni360` 24 op
- 正距円筒・立方体・魚眼・透視射影の相互変換、球面重み付き画質、ODS の深度変換、色フィルタ式の立体表示、視点追跡を追加した。範囲外や一意に逆変換できない入力は拒否する。
- 回転だけで説明できる揺れを推定して除く安定化、seed固定の検査トンネル、収蔵番号2026.275の8章PoCと30フレーム動画を追加した。

### Added — 実行中の設定と結果を世代で結び付ける
- 重い処理を画面スレッドから分離し、段ごとの進捗と協調停止を表示する。実行ごとに入力と設定を固定し、遅れて終わった古い世代は表示へ反映しない。実行中に設定が変わった場合は、旧設定の結果を見るか現在設定で再実行するかを選べる。

### Added — 3 次元の場面を処方どおりのレンズ越しに撮る: `lensrender` 8 op(像の側から追跡する描画)
- `exit_pupil_samples`(近軸の射出瞳の位置と半径から、hexapolar と Halton の標本点と面積の重み。重みの和は π R² で厳密、Halton の円 / 外接の正方形 = π/4 に 1 %)と `trace_sensor_rays`(センサの点 → 射出瞳の点 → 全面を**逆向きに**: スネルの式と分散・円錐と非球面・鏡・口径・全反射。ケラレた光線は NaN と印、`fresnel=True` で非偏光のフレネル損失。`ray_bundle` の逆と入射点 1e-9 mm・方向 1e-12 で一致(実測 8.7e-15 mm・4.2e-16)し、屈折率の向きを逆にすると門が 1.1 mm で赤になる。射出瞳が無限遠の系は拒否)。
- `lens_scene`(テクスチャつきの平面・球・三角形のメッシュ(Möller–Trumbore)・平行光と点光源・点光源の像、分光アルベド(RGB は 0.61 / 0.54 / 0.465 µm の代表波長)、影。未知のキー・縮退した三角形・負のアルベド・表の外の波長は拒否)と `scene_radiance`(ランバート面は E ρ/π を 1e-12 で超えない、正規化したブリン・フォンの反射 ks (s+8)/(8π)、影の光線、点光源の逆 2 乗)。
- `render_scene_through_lens`(画素 × 瞳の点 × 波長で E = ∫ L cosθ dΩ を cos²θ/d² の重みで足して放射照度にし、E dλ A t (λ/hc) QE の電子数から `lensimage._sensor` のショット・暗・読み出しノイズと量子化へ。瞳の標本は画素ごとに固定の角で回すので、ノイズ無しの絵は seed に依らない。センサの窓は `center_mm` で大きなセンサの一部へ動かせる)。点光源は前向きの追跡で重ねる(センサ側からは点を拾えない)。理想レンズ越しの白い面は π L sin²α に相対 2e-6(電子数)、点光源は画素 1 つで光子数が I Ω t QE λ/hc に 1e-6。
- `bokeh_shape`(ピントのはずれた点の凸包・軸上の円との面積比・瞳の通過率・子午面の対称性 1e-9 mm)、`render_ghost_overlay`(`raytrace3d.ghost_analysis` の 2 回反射 + `ghost_path` の実光線を電子数で重ねる。反射率 0 で厳密に 0、エネルギー比は閉形式 r² (1−r)^(2(j−i)−2) に 4.4e-16)、`render_compare_prescriptions`(RMS スポット・隅の光量・歪み・横色収差・刃の 10–90 % と MTF50 の表。順は `spot_stats` と一致)。
- 門 `tests/test_lensrender.py`(36 件): 逆向きの追跡 = `ray_bundle` の逆、理想レンズのピンホール(1e-9)、市松の刃 15 本が `lensimage.distortion_map` に 0.096 px(歪みは外縁で 5.2 px)、横色収差が `chromatic_shift` に 0.08 px、白い面の相対照度が `lensimage` に 0.7 視野まで 1.61 %(8.7° では 3.2 % ―― 物体側と像側の cos⁴)、円盤ぼけの刃の応答の閉形式、猫の目は 2 つの円の重なりの閉形式 0.635 に 1.6 %、別実装のスカラーの描画器(20 画素 × 200 瞳の点)と放射照度が 1e-9 で一致、拒否と壊して確かめる探針。
- PoC `poc_photograph_through_prescription`(収蔵番号 2026.269、門 30 件、CPU 52 s で図つき、CI では 21 s): 同じ EFL・同じ F ナンバーの三枚玉 2 本で解像チャートを 1 m で撮る(軸上の RMS スポット 10.7 / 53.4 µm、刃の 10–90 % 4.6 / 15.4 px)、被写界深度(理想レンズの錯乱円に 0.31 %)、猫の目、隅の光量と樽型の格子、ゴースト、0.2 mm の傷の対比(0.547 / 0.261、独立の予測 0.542 / 0.261)。★限界: 幾何光学のみで、F/11 に絞った良いレンズの点像は Airy 円盤の 0.32 倍に描かれる(回折が無い)。
- 手書きの件数を打ち直す: 光学の op 423(+8)、索引 3,481 → 3,489、型付き台帳 2,525 → 2,533、ノート 3,487 → 3,495。能力ノート `docs/capabilities/photograph-through-prescription.md`、op 要約(ja zh tw ko de hi)、ViEW2026 の一覧(8 言語の題)。

### Added — 水が検査画像にどう写るか(プールの底のコースティクス・瓶の側面像と液面・濡れた面・船体の水中画像): `watervision` 7 op
- `caustic_irradiance`(波のある水面の高さの場から、平行光が平らな水底に作る照度。光子法 = 規則格子の光線をスネルのベクトル式で曲げ、フレネル透過率の重みで双線形に撒く(重みの合計が保存される)/ 波面法 = 水面から床への写像のヤコビアンの逆数、折り目は inf と旗。平らな水面は一様に cos θ · T に 1e-9、光子の総量は入射 × 平均透過率に 1e-6(周期境界)、2 方法は滑らかな面で相対 RMS 0.30 %、光線密度を 2 倍にして 0.85 %)と `caustic_floor_segmentation`(大津法・曲率の稜線。1 本の正弦波の線の周期が波の周期に 2 % 以内)。ひび割れ検出器(`canny`)は風速 3 m/s の底でコースティクスの縁を拾って適合率 0.05、分割で縁を除くと 1.00(再現率 1.00 → 0.45)。6 m/s では検出器の相対しきい値が縁の勾配に負けて分割では戻らず、照度で割ると戻る。
- `bottle_image`(円柱の瓶の側面像。画素ごとの光線を水平の断面で追跡: 外壁・内壁・メニスカスの縁・気泡の円、スネルのベクトル式、無偏光のフレネル透過率、全反射。背面光は ±8 度の板、前面光は壁の放射輝度 0.8 とソフトボックスの映り込み。液面の上下の行は空・満の断面と bit 一致、中央の明るさの比は 4 界面の透過率の積の比に 1e-9、満の断面の明るい帯の半幅は近軸焦点からの予測に −4.1 %、気泡の暗い輪の外径は近軸の 2 × 2 行列の倍率に ± 1 画素)と `fill_level_from_image`(行平均の最大の段か 2 水準の当てはめ。5 充填 × 2 照明で 1 画素以内、定数の画像と液面の無い画像は拒否)。
- `wet_surface_appearance`(Lekner & Dorf 1988 の濡れた面: 朗伯面の反照率が a (1 − R_s)(1 − r) / (1 − a r) に下がる。独立の数値積分の r に 1e-6、a = 0.5 で濡れ / 乾 = 0.673、どの a でも暗い。膜 0 で不変。膜の鏡面の山は乾より細い)と `wet_dry_inspection_pair`(同じ板を乾湿で描き、傷の拡散コントラスト 0.411 → 0.494(予測 0.494)、全体 0.449 → 0.558)、`underwater_inspection_image`(カメラの横のランプの船体画像: 直接光は閉形式に 1e-12、中央のベールは隅の約 5 倍、SNR は距離で単調に落ち、純水で距離 → 0 は澄んだ水に 1e-9)。
- 限界: 瓶は断面ごとの追跡で縦の傾きを無視する(垂直な円柱は実効屈折率 sqrt(n² − sin²α) で厳密、傾き 40 度で帯の半幅が 29 % 動く。肩は扱えない)。濡れ膜は干渉なし・被覆率は仮定。ランプのベールは 1 回散乱でビームの形は仮定。
- 手書きの件数を打ち直す: 光学の op 415(+7)、索引 3,474 → 3,481、型付き台帳 2,518 → 2,525、ノート 3,480 → 3,487(AI_RAG_GUIDE 7 言語は `i18n_docs --stamp`)。能力ノート `docs/capabilities/water-inspection-images.md`、op 要約 6 言語、展示(撮像ウィング)・ViEW2026 の一覧。
- 門 `tests/test_watervision.py`(Fresnel を別に書いた式・光子とヤコビアンの 2 方法・近軸の 2 × 2 行列・独立の数値積分・スペクトルのピークで採点し、拒否と壊して確かめる探針を置く)。PoC `poc_water_inspection_images`(収蔵番号 2026.268、門 39 件、CPU 10 s で図つき、CI では 5 s 前後)。
- 門 `tests/test_zmx_public_verify.py`: 公開処方を含む `.zmx` 4 本を別の読取器・追跡器で計算し、EFL/BFL(相対 1e-9)、実光線(3 瞳点×2 視野、1e-6 mm)、重心まわり RMS スポット(3 視野、1e-6 mm)を記録値に照合する。外部実装が無い CI でも記録値を必ず検査し、入っていれば同じ呼出しで再生成する。軸外 OPD は参照球と内部絞りの瞳写像の規約差を隠さず、ピーク比 50 % の診断門と図に残す。
- PoC `poc_zmx_public_verify`(収蔵番号 2026.270、CI 約 9 s): 無限遠、入口瞳径 1 mm、256×256 画素、5.5 µm の条件で 4 処方を検査レンズとして採点する。相対照明、歪曲、RMS/画素、倍率色、ナイキスト周波数の 1/4 の MTF、角の 3 画素傷を実像で示し、傷が消える処方もそのまま記録する。新しい op は追加しない。

### Added — 水と透明媒質(海の波・水面の屈折・水中の色と散乱・瓶のレンズ作用): `watermedia` 10 op
- `ocean_spectrum`(Pierson–Moskowitz 1964 と JONSWAP 1973 の S(ω)、有義波高・周期。PM の有義波高は閉形式 0.21 U²/g に 0.4 %、JONSWAP は γ = 1 で PM に 1e-9)と `ocean_height_field`(Tessendorf 2001 の FFT の海: エルミート対称で実数、方向分布 cos² / cos2s、水深の分散関係、荒れによる水平変位、単一モード。空間の分散はスペクトルの積分に 0.02 %、傾きの分散は Cox & Munk と比べて格子で解ける波は 1〜2 割 ―― PM は毛管波を持たない。飽和域を毛管波数まで延ばすと 5 m/s で 98 %、10 m/s で 61 %)。
- `fresnel_water_air`(水の屈折率は材料表の実部で分散込み。Brewster 角 53.12°・臨界角 48.6°・R(0)・R + T = 1 を閉形式と glassmirror に照合、全反射の旗)/ `snell_window`(窓の半径・見かけの深さ。d/n は 60° で 52 % 外れる)/ `refracted_view`(水中の点の見かけの位置を光路長の停留点で: 平面は二分法で 4 次方程式と光路長の直接最小化に一致、波面は双 3 次の高さのニュートン法でベクトルのスネルの式を検算し、外れた点は NaN と `converged = False`)。
- `water_attenuation`(Pope & Fry 1997 の純水の吸収の表: 417.5 nm で最小 0.00442 /m、700 nm で 0.624 /m。Smith & Baker 1981 の散乱、Solonenko & Mobley 2015 のジャーロフ型 I〜9C の a・b・Kd と深さごとの透過率。表の外・未知の型は拒否)/ `underwater_image`(Akkaynak & Treibitz 2018 の画像形成: 直接光の減衰 + 後方散乱のベール、距離 0 で入力に戻る、後方散乱を切ると Beer–Lambert)/ `phase_function_hg` / `scattering_phase_petzold`(Petzold 1972 の体積散乱関数 3 局)/ `cylinder_lens_caustic`(円柱の近軸焦点は n R / (2 (n − 1))、実光線の焦線と球面収差、水入りの瓶と空の瓶の屈折力の比 13.6)。
- 手書きの件数を打ち直す: 光学の op 399(+10)、索引 3,455 → 3,465、型付き台帳 2,499 → 2,509、ノート 3,461 → 3,471(AI_RAG_GUIDE 7 言語は `i18n_docs --stamp`)。能力ノート `docs/capabilities/water-transparent-media.md`、op 要約 6 言語、展示(撮像ウィング)・ViEW2026 の一覧。
- 門 `tests/test_watermedia.py`(閉形式・第 2 実装・公表値で採点し、拒否と壊して確かめる探針を置く)。PoC `poc_water_transparent_media`(収蔵番号 2026.266、門 43 件、CPU 12 s で図つき、CI では 1 s 前後): 海・プールの底の市松模様とスネルの窓・水を入れた瓶の焦線と液面検査・潜水夫の見る色票・d/n の限界。

### Added — 解(solve)・ピックアップ・afocal・曲面の像面・奇数次の非球面: `lenssolve` 9 op(逐次光学設計の第 7 弾)
- 解は面の辞書の `solve` に載る宣言的な規則(傍らの `R` / `t` は解いた値)。`lens_system` は作るとき、`raytrace` の追跡(`trace_rays` / `paraxial_trace`)は毎回、規則を解き直すので、絞りの半径や硝材を変えると残りが追従する。種類: 厚みの解 `marginal_ray_height` / `chief_ray_height` / `paraxial_image`(最後の面で `t=None` だったものの正体)、曲率の解 `marginal_ray_angle` / `chief_ray_angle` / `f_number`(根の探索は走査 + 二分法、根は一般に 2 本で、開始に近い方を採って全部報告)/ `concentric` / `aplanatic`、ピックアップ `pickup`(曲率・厚み・非球面係数を倍率と偏りをつけて別の面から)。面を順に、動かなくなる(1e-12)まで解く。循環したピックアップ・未知の種類・その種類が取らない引数・理想レンズの曲率の解・絞りを動かす厚みの解・軸上の主光線の解・根の無い F/# の解は ValueError。
- op: `lens_apply_solves`(純粋、解いた複製、入力が同じなら使い回す)/ `lens_solve_set` / `lens_solve_clear` / `lens_solves_list`(規則・解いた値・達成した量と誤差)/ `afocal_system` / `lens_afocal_report`(角倍率・射出瞳・視野ごとの角度の収差を分角で)/ `lens_image_surface` / `lens_petzval_radius` / `lens_zmx_solves_roundtrip`。台帳は `opsoptics` の新カテゴリ `lenssolve`。
- `raytrace`: 像面の曲率 `lens_system(image_R=, image_k=)`(光線は像面の式と交わり、スポット・OPD・MTF はその上で測る。近軸の像は変わらない)、`afocal=True`(`paraxial_trace` は焦点距離でなく `angular_magnification` と射出瞳、EFL = inf でも例外にならない。`ray_bundle` / `spot_stats` / `ray_fan` は射出角を分角で、`opd_samples` は平面波を基準にする。集光する系に印を付けると ValueError)、面の `a2`(偶数次の非球面に無かった r² の項。近軸の屈折力として曲率に入る)と `odd`(`B1 r + B2 r² + ...` 8 次まで、奇数次の非球面)。`odd` / `a2` が 0 の系は従来と一字一句同じ。`tolerance_analysis` は解を数字に固めて走る(最後の面の `paraxial_image` はバックフォーカスの補正のまま)。
- `lensmerit`: オペランド `ANGM`(角倍率)と `RSAN`(角度のスポット RMS)を足して 32 個に。afocal の系の `OPDX` / `OPDW` は平面波を基準にする。
- `lensfile`: `ODDASPH` と `EVENASPH` の `PARM 1`(r² の項、以前は拒否)を読み書きし、曲面の像面は `CURV` / `CONI` で往復する(以前は平面として近似)。ピックアップ(`CURV c 4 source scale offset`、`PZUP`、`PPAR`)は検証して**規則として読み**、元の面を編集すると追従し、書くと同じ行に戻る(`dropped_solves` に落ちない)。形が実ファイルで確かめられるのはピックアップだけなので、ほかの規則は `NOTE 0 FULLSEYE-SOLVE {...}` の行で往復し(数値は解いた値のまま、他のソフトはその行を読まない)、afocal の印は `NOTE 0 FULLSEYE-AFOCAL 1`(形式の afocal の行は実ファイルで確かめられないので作らない)。ファイルの数値が規則の与える値と合わなければ「古い/壊れたファイル」で ValueError。ミラーのある系・座標変換面のあるファイルのピックアップは、従来どおり検証だけして値を保つ。複数構成のファイルを書くときは規則を固定値にして `dropped_solves` に出す。理想レンズを `.zmx` に書こうとすると、以前は平面として黙って書いていたが ValueError。既存の `.zmx` 9 本の面の表は、この回の前後で一字一句同じ(`tests/data/lensfile/surface_tables_before_slice7.json`)。
- 拒否(黙って間違えない): `seidel_coefficients` と非共軸の `raytrace3d` は `a2` / `odd`・曲面の像面・afocal を持つ系を ValueError、PSF / MTF / 像形成(`lensimage`)は afocal の系を ValueError、`lensopt` / `lensmerit` の変数が解で決まる量(`c<i>` / `t<i>`)を指すと ValueError。
- 門 `tests/test_lenssolve.py`(45 件): 近軸の線形方程式の手解き(主光線の高さ・周辺光線の角度・F/# の 2 根、1e-12)、アプラナティックな面が物点を厳密に結像(スポット 1e-9 mm 以下、普通の半径では 1e-3 mm 以上)、同心の玉(中心へ向かう光線が曲がらない、1e-12)、解を書き換えた辞書・絞りの半径の変更でも解き直される、理想レンズのケプラー・ガリレオ望遠鏡の角倍率 ∓4(1e-12)と角度の収差 0、平面板の afocal の OPD が 0、薄肉レンズのペッツバール半径 −N f と Seidel の和(1e-12)と、非点収差 0 のメニスカスで像面湾曲の項が 1/10 未満、手書きのサグ(10 点で 1e-12)・面の式(1e-10)・`B_i = 0` が偶数次と一字一句同じ・`a2` の近軸の屈折力、`.zmx` の既存の面の表が不変・3 種のピックアップと 3 種の規則が不動点(1e-12)・古い/未知の NOTE の拒否。
- PoC `poc_lens_solves_afocal`(収蔵番号 2026.267): 二重ガウス型(最終素子の前面の曲率に F/# = 5 の解、像距離に近軸の像の解)は絞りを 5.0 → 7.6 mm と動かしても F/# は 5 のまま(8.9e-16)、像距離は近軸の焦点に追従する(4.4e-16)。最終素子の曲率は R 79 → 768 mm、EFL は 78.9 → 119.9 mm に動き、数字を固めた版は F/# が 6.34 → 4.17 に流れる。★正直な限界: ほかの面を設計し直していないので、10° の RMS スポットは 65.8 → 25.6 µm と途中で悪化する(解は関係を保つだけ)。F/# の解の根は 2 本(もう一方は EFL が −100 mm の発散系)。afocal: ケプラー・ガリレオは角倍率 ∓4 に厳密で角度の収差 7.5e-13 分角以下、実ガラスの 2 つの色消し 2 枚の望遠鏡は 0 / 0.5 / 1° で 0.60 / 1.05 / 2.55 分角(軸上の波面 0.041 波長)。曲面の像面: 非点収差 0 の薄いメニスカスで、ペッツバール半径(−151.68 mm)の像面は 0.7 視野の RMS を 1.94 → 0.226 µm にする(像面湾曲の項 1/42)。奇数次: 円錐面の板の軸との交点は Snell の閉形式と 7.1e-14、球面収差の補正板に足す 1 項は r⁴ が 1/467、r³ が 1/7。35 門。
- 手書きの件数を打ち直す: 光学 op 399 → 408、索引 3,465 → 3,474 op、型付き台帳 2,509 → 2,518、ノート 3,471 → 3,480(AI_RAG_GUIDE 7 言語は `i18n_docs --stamp`)。

### Added — オペランド表のメリット関数と、硝材を変数にできる最適化: `lensmerit` 6 op(逐次光学設計の第 6 弾)
- `merit_operands_list()`: 30 個のオペランド(名前・意味・単位・必須の引数・既定の引数・片側の向き)。`EFFL` `TOTR` `TTHI` `CTGT`/`CTLT`(中心厚)`ETGT`/`ETLT`(縁厚)`MNCG`/`MXCG`/`MNCA`/`MXCA`(ガラス・空気の厚みの最小・最大)`REAY`/`REAX`(実光線の高さ)`RAID`(入射角)`OPDX`(1 点の OPD)`SPHA` `COMA` `ASTI` `FCUR` `DIST`(Seidel 和を波長で割った波長数)`AXCL`/`LACL`(軸上・倍率色)`RSCE`/`RSCH`(重心・主光線まわりの RMS スポット)`WFNO` `PMAG` `DIMX` `WFRMS`、と瞳全体を 1 行にまとめる群の行 `TRAN`(横収差)`OPDW`(OPD)。
- `merit_evaluate(system, operands, fields, wavelengths, field_weights, wavelength_weights)`: 行ごとに値・目標・重み・寄与 (w(値−目標))²・全体に対する割合を返す。片側の行(`ETGT` など、または任意の行に `sense="ge"/"le"`)は境界が守られている間は寄与 0。`field` / `wavelength` は呼び出しの `fields` / `wavelengths` の添字か `"all"`(行が展開され、重みに √視野重み・√波長重みが掛かる)。縁厚は両面のクリア半径(面の `ap`、無ければ近軸の周辺光線 + 主光線の高さ)でのサグから `t − sag_i(h_i) + sag_{i+1}(h_{i+1})`(円錐・偶数次非球面を含む)。
- `merit_default(system, kind, fields, wavelengths, rings, reference, ...)`: 瞳全体の光線行(`kind="spot"` は `TRAN`、`"wavefront"` は `OPDW`)+ EFL の保持の表。基準は主光線か重心(波面では平均の除去)。`kind="spot"`・`reference="chief"` の合計は `lensopt.merit_function` と一致(実測で相対 0.0)。
- `merit_boundary_operands(system, min_edge, min_centre, max_centre, min_air, max_air, weight)`: 各ガラスの縁厚、ガラスの中心厚と空気間隔の範囲を、片側の行にする。
- `optimize_lens_operands(system, operands, variables, iterations, ..., glass_candidates, glass_iterations, outer_iterations)`: 行を積んだ残差ベクトルに対する Levenberg–Marquardt。変数・前進差分のヤコビアン・刻み・受け入れの規則は `lensopt` のまま。変数 `"g<i>"` は面 i の硝材を候補(カタログ名・(n_d, V_d)・`raytrace.glass` の辞書)から選ぶ離散の外側ループで、連続変数が収束したあと候補を 1 つずつ(入れ替えて連続変数を `glass_iterations` 反復だけ再最適化)試し、最良を残す。現在の硝材と同じ候補は飛ばすので、候補が現在の硝材だけなら連続変数だけの結果と完全に一致する。返り値は最終の系、最適化前後の表、履歴、`rejected_steps`、硝材ごとの候補と merit。
- `merit_contributions(system, operands, ..., top)`: 寄与の大きい順の割合の表と、境界の破れている行。
- 門 `tests/test_lensmerit.py`(45 件。うち独立実装を live で回す 1 件は、そのライブラリが無ければ理由つきで skip): 薄肉色消しの屈折力配分(EFFL + AXCL = 0 の最適化、閉形式に 1e-4 以内、実測 1e-14)、平凸の縁厚と円錐・非球面を含む縁厚の手書きの式(1e-12)、全長(1e-12)、屈折球面の実光線の高さ・入射角(Snell、1e-12)と 1 面の 3 次球面収差(Welford の閉形式、相対 1e-9)、理想レンズの作動 F ナンバー(1e-6)・倍率・歪曲 0、薄肉レンズの軸上色(2 つの焦点距離の差、1e-10)、`merit_default` が `lensopt.merit_function` と一致(1e-9、4 通りの視野・波長・重み)、RSCH ≥ RSCE で理想レンズの焦点ずれでは等しい、`_opd_points` が `raytrace.opd_samples` と(1e-9、近軸・絞り照準・3 視野)、`WFRMS` が `opd_map` の標準偏差と一致。第 2 実装(MIT ライセンスの公開ライブラリ)が出した EFL・像面の実光線(3 瞳点 × 2 視野)・重心まわりの RMS スポット・OPD の記録値(`tests/data/lensmerit_optiland_ref.json`)と 1e-6 mm 以内(実測 2e-14)、軸上の OPD は 1e-9 波長(実測 8.5e-11)。インストールされていれば同じ数を live でも計算して比べる。壊して確かめる: 境界が届かない縁厚は支配する行として報告され最後の表に破れが残る、未知のオペランド・足りない引数・余計な引数・範囲外の視野・波長・面の添字・重み全部 0・有限でない値・失われた光線は ValueError、硝材が 1 候補(現在の硝材)なら連続変数だけと同じ、2 回の実行は同一。
- PoC `poc_lens_merit_operands`(収蔵番号 2026.265): 縁の薄い三枚玉を、波面 + EFL の保持 + 境界の表で最適化して寄与の割合が EFL の保持から波面へ移るのを示し、負レンズの硝材を間違えた出発点で `g2` を 6 種のモデル硝材から選ばせると軸上色が 1/17、倍率色が 1/154 に落ちる。手書きの件数を打ち直す: 光学の op 389(+6)、索引 3,455 / 台帳 2,499。
- ★既知の限界: 軸外の OPD は独立実装と最大値の 0.03 %(14°)〜0.25 %(20°)ずれる。基準球の半径を、独立実装は像点から射出瞳中心までの距離、`raytrace.opd_samples`(`_opd_points` も同じ)は光軸方向の距離だけにしている規約の違い。1 本の光線のオペランド(`REAY` など)はケラレ係数を使わず、光線が失われたら ValueError。境界が効いた点では減衰最小二乗が `stalled` や反復の上限で止まることがあり、境界の重みが小さいと(10)破れが残る(0.06 mm)ので、PoC は 100 にしている。硝材の候補を入れ替えた処方が口径で主光線を失うと、その候補は `tried` にエラーつきで記録され、飛ばされる。

### Added — Studio の論理層 `studio_search`(目的検索を適用できる/前処理が必要/その他に分ける)と `studio_errors`(原因・場所・次の行動)
- `studio_search`: `search_grouped` は `search_ops` の順位を保ったまま、今の入力の型で結果を 3 群に分け(宣言または `accepted_sorts` の実測で適用可 / 2 手以内の橋で届く / その他)、各行に正式名・表示名・型・点数・当たった欄を付ける。実測は上位 k 件にだけ・op ごとに覚える。`current_sort_of` は値から型を推す(`studio.inspect_result` と矛盾しないことを門で照合)。`search_zero_results_help` は 0 件のときの近い語・op 名・カテゴリ・型。
- `studio_errors`: `explain_failure` は例外を 原因 / 場所 / 入力の事実 / 次の行動 に分ける(大きさの不一致・型の取り違え・非有限・空・つまみの範囲外・次元違い・依存の欠落・未知の op・汎用)。行動は提案 5 種類だけで、自動の修復は種類として存在しない。`format_failure` が Problems 欄の文面(ja / en)にする。
- Qt 非依存・標準ライブラリ + numpy のみ。`studio.py` への配線は次の片(`docs/STUDIO_UX.md`)。門 `tests/test_studio_search.py`(27 件)・`tests/test_studio_errors.py`(16 件)。

## 0.7.2 — 2026-10-20

### Fixed — 不要な大配列を作らない性能改善
- Census視差はコスト体積を保持せず、同点時は従来どおり小さい視差を選ぶ逐次最小値に変更した。
- パッチ特徴の集計、縮小係数、最近傍距離をブロック処理とバッファ再利用に変更し、入力上限を特徴生成前に検査するようにした。
- 独立な線形モンテカルロ計算に、既定のseed再現性を変えない任意の`stream=True`経路を追加した。相関入力は従来経路を使う。
- SGM集計、最近傍seed変位、ロックイン復調、二値画像判定の一時配列と全走査を削減した。

## 0.7.1 — 2026-10-19

### Added — パッチ特徴の異常検知(`anomaly_patch` 5 op)と評価の追加 3 op(F1 最大・再現率を保証する運用点)
- 良品だけから学ぶ異常検知を、深層特徴なしの古典特徴(多重解像度の勾配・Gabor・回転不変の一様 LBP・パッチの周波数帯・色)で組んだ。`patch_features`(特徴)、`patchdist_fit` / `patchdist_score`(格子の位置ごとの正規分布とマハラノビス距離。共分散が特異になる n ≦ D では**縮小推定を宣言**: `shrinkage="auto"`(Ledoit–Wolf の解析的な強さ)か数、宣言なしで特異なら `ValueError`。`pool="global"` は全位置まとめた 1 つの分布)、`patchbank_fit` / `patchbank_score`(記憶バンクと k 近傍。記憶は貪欲な k 中心の被覆で間引き、被覆半径を返す。`position_weight` で格子の位置を特徴に足す)。台帳は `opsspc` の新カテゴリ `anomaly_patch`。
- 評価 `anomeval` に 3 op: `anomaly_pixel_f1_max` / `anomaly_image_f1_max`(全閾値の F1 の最大、厳密)、`anomaly_operating_point`(持ち出した欠陥のうち何枚を拾うかを Clopper–Pearson の下限で決め、再現率 ≧ r を信頼水準 c で保証する最も高い閾値。保証に要る欠陥の数 ceil(ln(1−c)/ln r) に足りなければ閾値を返さず `ValueError`)。画素 AUROC・PRO・画像 AUROC は既存の `anomeval` をそのまま使う。
- 門 `tests/test_anomaly_patch.py`(37 件): 特徴の閉形式(斜面の勾配 a・倍角成分・波長に合った正弦波の Gabor 応答・LBP の符号)、第 2 実装(縮小の強さと共分散は `sklearn` の `LedoitWolf`、F1 最大は `precision_recall_curve`、最近傍は `cdist`、運用点の下限は `scipy.stats.binomtest` の正確な区間、Mahalanobis は `np.cov` + `np.linalg.solve`)、白色雑音の距離の超過率が F 分布の分位点と二項 4σ 以内、貪欲被覆の半径が最適な k 中心の 2 倍以下(総当たり)、良品だけで学んだ検出器が無作為より桁で良い、良品 5・20・80 枚で順位が変わらない、探針(欠陥マスクを 1 画素ずらすと PRO が下がる・正常画像を欠陥扱いにすると AUROC が割り算の計算どおりに下がる・特異な共分散は宣言か拒否・位置を見ない記憶は動いた棒を見逃す)。
- PoC `poc_patch_anomaly`(収蔵番号 2026.264): 合成の 3 つの世界(確率場・向きの揃わない織り・位置の決まった部品)で 8 変種 + 変動モデル + 無作為を同じ採点台で比べ、確率場では位置ごとの正規分布(AUPRO 0.375)が全位置まとめた分布(0.559)と記憶バンク(0.603)に負け、良品 5・20・80 枚でも順位は変わらない。論理的な異常(縦の棒が動く)は位置を見ない記憶が見逃し(異常度は良品の 0.9 倍)、位置の重みを足すと指す(3.9 倍)。記憶 10 % は AUPRO 0.638 対 0.684 で採点の CPU 時間は 0.84 秒対 12.55 秒。運用点の保証は 300 回の繰り返しで真の再現率 0.8 以上になった割合 0.957(宣言 0.9)、較正の 80 % 点を取るだけの方法は 0.503。公開実データ(リポジトリに同梱しない): DAGM 2007 Class1(確率的なテクスチャ、CC BY 4.0)の変動モデルは画素 AUROC 0.436 で偶然以下、勾配だけの記憶バンクは 0.768(AUPRO 0.474)だが画像ごとの AUROC は 0.53 で、特徴を 51 次元に増やすと 0.623 に落ちる。VisA pcb1(CC BY 4.0、良品 20 枚)は記憶バンク 10 % で画素 AUROC 0.990・AUPRO 0.875・画像 AUROC 0.935(変動モデルは 0.808・0.678)、位置の重みを足すと 0.969・0.790 に下がる。candle は 0.895・0.734。
- 手書きの件数を打ち直す: 索引 3,441 → 3,449 op、型付き台帳 2,485 → 2,493、ノート 3,447 → 3,455(AI_RAG_GUIDE 7 言語は `i18n_docs --stamp`)。

### Fixed — `gum_propagate` / `gum_monte_carlo` の相関行列の検査、矩形入力の周辺分布、`disparity_sgm` の非有限入力
- R01 `gum_propagate`: 相関行列そのものを検査する(有限・対称・対角 1・半正定値)。射影した分散が正でも非半正定値の行列は ValueError。
- R02 `gum_monte_carlo`: 同じ検査を共有(非対称・対角 ≠ 1・NaN は ValueError)。
- R03 `gum_monte_carlo`: 相関つきの矩形・三角・U 字入力をガウス copula で作り、指定した周辺分布を保つ(95 % 半幅 1.8875 → 1.6446、閉形式 1.6454)。
- R04 `gum_propagate`: 相関による厳密な打ち消し(X1 = X2, Y = X1 − X2)は `guf_valid=True`・u = 0・`note=["exact_cancellation"]`。感度がすべて 0 の本物の停留点は従来どおり `stationary_point`。
- R05 `disparity_sgm`: 全画素が NaN/inf の画像は ValueError。一部が非有限なら、その画素の視差は NaN(0 を返さない)。
- L01 `gum_monte_carlo`: 特異な半正定値(完全な ± 相関)を固有分解で扱い(退化した正規分布)、「同時分布が存在しない」という誤ったメッセージをやめた。

### Added — 画素ごとの直交復調(ロックイン / 時間相関イメージセンサ): `lockin` 9 op
- `lockin_demodulate`(画像列 (T, H, W) を正弦の参照に対して画素ごとに直交復調: 振幅・位相・直流・同相・直交と窓の漏れ)と、2 次元の画像だけを返す `lockin_amplitude` / `lockin_phase`。窓は宣言する: 矩形窓は参照の周期が整数のときだけ厳密で、そうでない長さは拒否(最寄りの枚数を示す)、`hann` は漏れ(`leak_image` / `leak_dc`)を表で返す。ナイキスト以上・1 周期未満・非有限は拒否。
- `lockin_noise_floor`: 白色雑音の下の振幅・位相の雑音を SN 比から閉形式で(位相は Rice の分布の数値積分、小雑音近似も併記)。`lockin_walsh_codes` / `lockin_separate`: 直交な零平均の符号で断続する灯を、昼間の光と最小二乗で分離(残差と条件数を返し、従属・定数の符号は拒否)。
- `lockin_ring_synthesize` / `lockin_ring_normals`: 輪の光源の位相を方位角と一緒に 1 周(多重極)させたランバート面の像列と、基本波の応答 (n_x − j n_y) と直流から反射率を消して法線・勾配を返す復元。影になる画素(A / 直流 ≥ 1/2)は NaN と `valid = False`(法線を作らない)。`lockin_thermal_wave`: 周期加熱した板の表面温度の厳密解 coth(σL)(ロックイン・サーモグラフィ)。
- 門 `tests/test_lockin.py`(正弦の閉形式 1e-12、Dirichlet 核の手書きの閉形式で参照のずれ 1e-12、sinc の落ち方、位相の標準偏差が Rice の閉形式と 3 % 以内、2 次曲面の解析的な法線に対する角度誤差 1e-9°、輪の光の別実装(光源の総和)1e-14、熱波の閉形式を陽的な有限体積と照合、拒否の理由)。PoC `poc_lockin_imaging`(収蔵番号 2026.263)。
### Added — 硝材の置き換えと多始点の大域探索: `lensglobal` 3 op(逐次光学設計の第 5 弾)
- `glass_nearest(n_d, v_d, catalog, k, metric, p_gf)`: カタログ(既定は `materials.glass_map` の光学ガラス 46 種、または `{"name", "nd", "vd", "PgF"}` の列)を Abbe 面の距離で並べ、近い順に k 個を距離つきで返す。距離は `nd_vd`(`√(Δn_d² + (ΔV_d/100)²)`)と `partial_dispersion`(P_g,F の項 `(ΔP_gF/0.1)²` を足す。`p_gf` が要る)。
- `lens_substitute_glasses(system, catalog, k, metric, tolerance)`: 系のモデル硝材((n_d, V_d) の組・`raytrace.glass` の辞書)を k 番目に近いカタログ硝材に置き換え、面ごとの表を返す。許容距離の外・k がカタログより大きい・ビルドできない系は ValueError で、一部だけ置き換えない。基の系は書き換えない。
- `lens_global_search(system, variables, merit, n_starts, seed, spread, iterations, duplicate_tolerance)`: 多始点の局所最適化。局所最適化は `lensopt.optimize_lens` をそのまま使い(merit は再実装せず、`merit` はその引数の辞書)、全始点で同じ EFL の目標。全局所解を merit 順に返し、同じ解は重複の印(`duplicate_of`)、`basins` に別々の解と届いた始点の数。同じ seed は同じ結果。
- 門 `tests/test_optdesign_globalglass.py`(30 件): 薄肉色消しの閉形式 φ1 = φV1/(V1−V2)、φ2 = −φV2/(V1−V2) と、置き換え後の F−C の屈折力差 φ1'/V1' + φ2'/V2'(光線追跡と手計算が相対 1e-6 以内、実測 4e-11、k = 1, 2, 3)、カタログ硝材 8 種が自分自身の最近傍で距離 0、単レンズの曲げが 3 次の最適 q* = 2(n²−1)/(n+2) = 0.7397 に開口を小さくすると近づく(開口 5 / 3 mm で 0.7374 / 0.7383、ap² で外挿して 0.7388)、色消し 2 枚の屈折力を 8 始点すべてが相対 1e-6 以内(実測 9.8e-9)で見つけて 1 つの解にまとまる、3 曲率の色消しの 2 つの解(merit 1.18e-5 と 5.04e-6)を 20 始点で両方訪れ、1 始点は浅い解に留まる。PoC `poc_lens_global_search`(収蔵番号 2026.262)。手書きの件数を打ち直す: 光学の op 374(+3)、索引 3,432 / 台帳 2,476。
- ★既知の限界: `optimize_lens` の既定の EFL の重みは開口の小さい系で硬すぎ、merit 5e-10 で収束が止まる(`efl_weight` を 1 にすると 1e-22 まで下がる)。この系の門は `efl_weight=1.0` で回している。

### Added — 多構成(ズーム・切替)の逐次系: `lensconfig` 5 op と .zmx の `MNUM` 表の読み書き(逐次光学設計の第 4 弾)
- `raytrace.lens_system` の辞書に `"configurations"`(構成ごとの疎な上書き: 面の `R t n k ap f asph mirror decenter tilt`、系の `wavelength_um field stop object_mm image_mm aim`)を持たせられる。`lens_configurations` / `lens_with_configuration`(k は 0 始まり)が構成ごとに解決した `lens_system` を返し、他の op はそのまま使える。無い面・未知の欄・`lens_system` が拒否する値は構成の番号つきの ValueError、基の系は書き換えない。
- `lens_configuration_table`(行 = 変わる量、列 = 構成)、`lens_configuration_metrics`(EFL・BFL・RMS スポット・MTF・囲みエネルギーを構成ごとに。既存の op を呼ぶだけ)、`lens_add_configuration`。
- `lens_file_read` は `MNUM n 有効な構成` の表(`THIC` / `CRVT` / `GLSS` / `PRAM` / `PARn` の行)を構成ごとに組み立て、有効な構成を系に、全構成を `system["configurations"]` に入れる(`n_configurations` / `active_configuration`)。`SDIA` / `MOFF` / `MCOM` は無視して報告、他の演算子は未対応(`allow_partial` で落として近似の印)。行が全構成を揃えていない・範囲外の面や構成は拒否。`lens_file_write` は `configurations` を持つ系を構成 1 の面のブロック + `MNUM` + 変わる量の行で書き、行で運べない差(口径・視野・波長・円錐定数・面の型・モデル硝材、F/# から外れた瞳)は ValueError。
- 行の形は公開のズームレンズ .zmx 24 本(`MNUM 2〜11`)と他の公開試料で確かめた(証人ごとの内訳は `docs/capabilities/sequential-lens-design-metrics.md`)。24 本のうち 23 本が読め、構成ごとの EFL は題名の焦点距離の範囲と一致、8 本を書いて読み戻すと EFL が一致。実ファイルは権利が明確でないので同梱しない。
- 門 `tests/test_optdesign_multiconfig.py`(薄肉 2 枚の閉形式 EFL / BFL 1e-9、単一の理想レンズの f を変えた囲みエネルギーの Airy 83.8 %、往復で全上書き値と EFL が 1e-12、基の系を書き換えない、行の形、拒否の理由)。PoC `poc_zoom_configurations`(収蔵番号 2026.261)。

### Fixed — `roughness.surface_filter` のカットオフでの透過率を 0.5095 から 0.5000 に
- 原因は定数 α(`√(ln2/π)`)でも標本化後の正規化でもなく、ガウス核の打ち切り `±λc/2`(2.67σ)。裾の 0.8 % が落ち、残りを 1 に正規化し直すため T(λc) = 0.5095 になっていた。
- 打ち切りを `±0.75λc`(4σ、定数 `GAUSS_TRUNCATE`)に広げ、T(λc) = 0.500012、λc/2 と 2λc も閉形式 `exp(-π(αλc/λ)²)` と 1e-4 未満で一致。`reject` が捨てる端の帯は 1.5 倍(512x512・λc=80 で捨てる割合 28.8 % → 41.4 %)。
- テスト: `|T(λc) - 0.5| < 1e-3`、λc/2 と 2λc の閉形式、核の打ち切りが 4σ で総和 1。`robust_gaussian_profile(truncate=0.75)` が `surface_filter` と 1e-12 で一致。

### Added — .zmx の座標変換面(COORDBRK: 傾き・偏心・折り返し)を非共軸の追跡器へ読む(lensfile 第 2 弾)
- `lens_file_read` は `TYPE COORDBRK`(`PARM 1..6` = 偏心 x y / 傾き x y z / 順序、直後の `DISZ`)を含む処方を `raytrace3d.noncoaxial_system` の break 要素へ写す。`system` は非共軸の表、`noncoaxial` が True、視野は符号つきの `(x, y)` のまま、`lens_file_system` は視野ごとの `noncoaxial_system` を返す。規約(形式の説明書 KA-01638): 右手系の傾き、順序 0 = 先に偏心して内因的な x-y-z(`Rx·Ry·Rz`)、非 0 = 内因的な z-y-x(`Rz·Ry·Rx`)のあと傾いた軸に沿って偏心(追跡器の `"xyz"` / `"zyx"` の break にそのまま対応)。ファイルは鏡の後も座標系を返さず負の厚みを使い、追跡器は反射ごとに 180° 返すので、奇数回の鏡の後は dy・ay・az・R・非球面の符号を換算する。
- 直前の break を完全に打ち消す break(順序を入れ替え全パラメータを反転 = ピックアップの scale −1 が保存する形)は追跡器の `undo` 要素に写る。`PPAR`(PARM のピックアップ)は元の面と照合し、食い違えば拒否。鏡や break の隣の「平らな空気間の無開口の面」(ダミー面)は光線を変えず、追跡器は頂点の「手前」で当たる光線を捨てるので、直前の厚みに併合して `notes` に残す。入射瞳 ENPD・像側 F/# は実光線の軸上束で絞りの半径へ換算(傾いた絞りでは面積を保つ)、`FLOA` はそのまま。
- `lens_file_write` は `COORDBRK` 面を書き戻す(往復は恒等)。`system=` に `noncoaxial_system` を渡すと break / return 要素を `COORDBRK` に直して書く(多軸 + 偏心は 2 面、return は順序 1 の 1 面)。ビームスプリッタ面・面ごとの偏心 / 傾き・傾いた像面は拒否。
- 拒否のまま(理由つき): `SCBD`(面の傾き・偏心、並びが公開資料に無い)、最初の面の前の break(物体空間を動かす規約を確かめていない)、`OBNA`、像高の視野、有限物体の ENPD / FNUM、`TOROIDAL`・`PARAXIAL` など別の面。
- 公開の .zmx 15 本(ray-optics の試験データ): 座標変換面を含む 5 本のうち 3 本が読める(Ex66・Ex66NEW はそのまま、US08011793 は偏心した開口の無視つき `allow_partial`)。残る 2 本は `TOROIDAL`(Ex46)と `SCBD`(zmax_37992)。
- 門 `tests/test_lensfile_coordbrk.py`(46 + 実装が入っていれば 5): optiland 0.6.3(MIT)の実光線を記録した 5 設計(傾いた平板・平板の戻り・二軸の折り返し・軸外し放物面・3 枚鏡)の交点が 1e-12 mm(放物面は optiland の反復の許容で 1e-9、実測 5e-11 / 6e-14 / 2e-13 / 3e-15)、手で組んだ `noncoaxial_system` と手書きの .zmx の交点が 1e-12、折り返しの像 = 展開した像の Householder 鏡映(4 通りの傾き)、軸外し放物面が点に結ぶ(RMS < 1e-9)・有効焦点距離 f(1 + (h/2f)²)、戻りの後の座標系が閉形式で元に戻る、書き戻しの恒等。探針: オイラー角の順の入れ替え・傾きの符号の反転・戻りの脱落はどれも赤。★optiland は多軸の傾きを `Rz·Ry·Rx` で合成し(説明書の順序 0 とは逆)、順序フラグ(`PARM 6`)も読まない。記録値との照合は optiland の合成順で組み直した写像で行い、説明書の順序は二軸の傾きで次の面の局所 z 軸を固定する閉形式の門(optiland と独立)で守る。順序 1 の戻りを含む設計は像面の位置だけ照合から外した(閉形式で代替)。
- PoC `poc_lens_file_roundtrip` に第 7 章(三枚玉 + 45° の折り返し、門 5 件追加)。`tests/data/lensfile/` に `cb_*.zmx` 5 本と `coordbrk_recorded.json`。

### Added — デフレクトメトリの PoC に実データの章(CC0、ハンマーの力の記録で採点)
- `poc_phase_measuring_deflectometry` の 4 節: 鏡面の鋼板をハンマーで叩いて格子の鏡像を 75 kHz で撮った公開データ(DataverseNO doi:10.18710/TKS7SI、CC0 1.0)から、格子の位相 → 時間方向につないだ傾き → 仮想場の方法で板の力を出し、ハンマーの先のロードセル(外部の真値)と比べる。峰 366.4 N 対 347.1 N(同じ σ で均したハンマー、+5.6 %、+27 µs)、相関 0.990、力積 −8.8 %。データの著者の公開コード recolo(第 2 の実装)の峰 363.6 N と +0.8 %。窓はハンマーを見ずに荷重の無い対照の窓 5 つの見かけの力(床 9.5 N)で選んだ。格子の位相は窓つき DFT と標本化モアレの 2 実装で、同じ分解能で RMS 0.0096 rad。変調度の低い窓・積分できない傾きの場(軸・符号の取り違え)・2π を取り違える間引きは拒否する。合否の幅は結果を見たあとで決めた(盲検でない)と PoC に明記。
- `data/pmd_real/`(3 枚の切り出しと全解析の記録、README に出典と改変)と `tools/gen_pmd_real.py`。原本(110 MB)は repo の外で、`FULLSEYE_PMD_HAMMER_DATA` があるときだけ解析し直して記録との差を門で見る。

### Fixed — 存在しない短い名前の当て推量に本名を案内する
- `fullseye.Engine` / `Graph` / `op_info` などは(別名は足さず)AttributeError の文面で `FullseyeEngine` / `FullseyeGraph` / `op_assist`・`op_find`・`find_op` を案内する。`hasattr` は False のまま、表に無い名前は標準の AttributeError。

### Added — エネルギー弁別 X 線による材質の判別(materials の X 線の列 + dualxray 10 op + PoC)
- `materials` に **X 線の列**: `material_xray_table` / `material_xray_attenuation` / `material_xray_constants` / `material_effective_z`。質量減衰係数 μ/ρ(E) を光学の列と同じ名前で引く。数値は NIST SRD 126(Hubbell & Seltzer)の部分集合(元素 49 種・化合物 21 種・1 keV〜1 MeV、出典と著作権の表示つき、生成物 `materials_xray_data.py` = `tools/gen_xray_tables.py --nist <保存したページ>`)。組成の分かる材料と化学式は混合則(組成のレコードは仮想 SEM の `ELECTRON_SOLID` と同じ形 `{"formula": …, "density_g_cm3": …}` で、同じ名前があればそちらを使う)。組成の公表されていない硝材は拒否。
- `dualxray`(`opstomography` の新カテゴリ `spectral_xray`、10 op): `xray_tube_spectrum`(Kramers の厚い陽極 + Kanaya–Okayama の深さ + 自己吸収 + W の K 線 + フィルタ)/ `xray_beam_quality`(空気カーマの半価層)/ `photon_counting_channels`(吸収効率・エネルギー分解能・電荷共有)/ `dual_kvp_channels` / `xray_channel_projection`(`photoncount.photon_sample` で Poisson)/ `basis_material_decompose`(多色の Gauss–Newton、解けない画素は NaN で数える)/ `basis_decomposition_crlb` / `r_value_map` / `effective_z_map` / `dual_energy_separability`(d′ と Φ(−d′/2) の閉形式)。
- 管の模型の 4 定数は公開のスペクトル計算(MIT)の形に合わせた(`tools/fit_xray_tube_constants.py`)。合わせに使っていない IEC 61267 の線質 8 つ(RQR / RQA)の半価層と 5.8 % 以内。
- PoC `poc_dual_energy_xray`(21 門、図 12 枚): 肉のトレイ(25〜60 mm、赤身の折り返しと脂身の塊つき)の骨片・ガラスは 1 枚の像で段差が肉のむらの 0.9 倍、しきい値 1 本で肉の 86 % を誤検出、高域でも肉の重なりの縁が偽の塊 2 個 —— 赤身 + Al に分けた Al の像は偽の塊 0。交絡の組(厚い PE と薄い Al)は 1 つの窓で d′ = 0、誤り率の閉形式はモンテカルロと 0.004 以内、分けられなくなる Al の厚さは閉形式 0.125 mm・実測 0.126 mm(肉 40 mm の下で 0.364 mm)。分解の雑音は CRLB の 0.995 / 0.997 倍。壊れ方: 電荷共有 25 % を知らずに分解すると肉が Al に化ける(−3.2 mm)、単色の近似は肉 6 cm で −1.5 mm。埋まった異物の見かけの Z は密度でも動く(PVC 13.9 → 18.7)。
- ★探針で見つけて直したもの: Pb 50 mm のろ過でも e^{−130} は 0 にならず、正規化して「ふつうのスペクトル」を返していた → 透過 1e-12 未満は拒否。
- 能力ノート `docs/capabilities/dual-energy-xray-material-discrimination.md`、op 要約 6 言語、ViEW2026 案内、門 `tests/test_dualxray.py`(75 件、光子断面積とスペクトルの公開ライブラリがあれば第 2 実装と照合)。

### Added — 格子干渉による位相コントラストと暗視野(gratinginterf 8 op)と PoC poc_grating_interferometry
- `opsoptics` の新カテゴリ `grating_interf`: `talbot_grating_design`(位相 π / π/2 / 吸収格子の分数タルボ距離、円錐ビームの距離と倍率、分析格子の周期、Lau の条件の線源格子の周期、角度感度・自己相関長・帯域)/ `grating_stepping_simulate`(透過・微分位相・暗視野 → 位相ステップの画像列、Poisson、1 周期のステップ数 P ≠ N)/ `grating_three_image_retrieve`(試料あり・なしの 2 組 → 3 像。P = N は `fringe.wrapped_phase` / `fringe.modulation`、P ≠ N は 3 項最小二乗、条件数 30 超・縞の無い基準は拒否)/ `darkfield_scatter_relation`(暗視野 D とガウス散乱の σ の換算、線拡散係数、自己相関長)。
- 門 `tests/test_gratinginterf.py`: 公表の装置の距離 23.2 mm(Weitkamp ら 2005)、格子 1 周期の厳密な伝搬(`optics.angular_spectrum_propagate`)の極大と 7 通りの距離、円錐ビームを 1-D Fresnel で直接伝搬した縞の消える距離と周期、Poisson の位相雑音、ガウス散乱と一様散乱(Strobl の積分)、壊して確かめる探針(誤った距離の式・ステップの向き・試料と基準の取り違え)。式の変異 7 本をすべて殺すことを確かめた。
- 例 `examples/grating_interferometry.py`(吸収ではほぼ見分けられない粉の区画が暗視野で 0.55 に落ちる、位相雑音は Poisson の式と比 0.99)。
- 第 2 陣 4 op(2026-10-18): `talbot_carpet`(2 値の格子の後ろの強度 I(x, z) を回折次数の和で。厳密な角スペクトル / 近軸、近軸の位相誤差が 0.1 rad を超えると拒否)/ `talbot_source_visibility`(線源の幅・ガウスの焦点・線源格子の可視度の倍率。Lau の条件で 2/π)/ `grating_step_period_estimate`(1 周期のステップ数を残差の最小で。範囲の端・平らな曲線・縞なし・5 枚未満は拒否。★残差を P に依らない素の平均で割る —— あてた平均で割ると最小が雑音に比例して偏る)/ `dpc_integrate`(微分位相 → 位相 → 厚さ。隣との跳びが π を超える = 折り返しは拒否、NaN も拒否)。`grating_three_image_retrieve` に `reference_exposure`(基準と試料の露光の比。透過だけに効く)。
- PoC `examples/poc_grating_interferometry.py`(門 22 件、図 11 枚 + GIF): タルボ絨毯と第 2 実装、Lau の条件と点の和、短繊維強化樹脂の板(割れの CNR 暗視野 13.5 / 吸収 1.34、繊維の向き 2.7°)、折り返しの拒否と見えない折り返し(正直な限界)、1 周期のステップ数の推定、公開の実データ(CC BY 4.0、Zenodo 16944391。データは同梱せず `FULLSEYE_TALBOT_DATA` があるときだけ走る)。

### Added — 光学設計ファイル(.zmx)の読み書き `lensfile`(4 op)+ PoC「読んで、解析して、直して、書き戻す」
- `lensfile`(opsoptics の新カテゴリ `lensfile`): `lens_file_read`(.zmx の逐次処方 → `raytrace.lens_system` そのもの + 視野・波長・口径・ソルブ・キーワードの台帳)/ `lens_file_system`(視野・波長を選んだ処方)/ `lens_file_write`(.zmx に書く。`lensopt` で直した処方を、視野・波長・まだ有効なソルブを保って書き戻す)/ `lens_file_report`(読まずに分類)。面は STANDARD / EVENASPH・鏡・絞り、単位 MM/CM/IN/METER、口径 ENPD / FNUM / FLOA、視野は角度・物体高・近軸像高、UTF-16(BOM あり / なし)・UTF-8・Latin-1。★fail-closed: 座標変換面・理想レンズ・その他の面・r² の非球面項・逆向きの間隔・物体側テレセン・矛盾したピックアップは拒否、近似(カタログに無い硝材の n_d/ν_d 代用・ケラレ係数・曲がった像面・多構成・温度)は `allow_partial=True` のときだけ `approximate=True` の印つき。硝材は材料表か `.agf`(`glass_dir` / `FULLSEYE_GLASS_DIR`)を名前の完全一致で引き、別名は辿らない(古い鉛ガラスの名が無鉛の別硝材に化けるため)。
- 門 `tests/test_lensfile.py`(81): ray-optics 0.9.8(BSD-3)と optiland 0.6.3(MIT)がそれぞれ自分の読み手で同じ .zmx を読んだ記録値と、近軸が 1e-12、Seidel 和が 1e-6、実光線 14 本が 1e-6 mm(実測 6e-16 / 6e-8 / 3e-8)、独立に書いた ABCD 行列、往復の恒等(ASCII と UTF-16)、.agf の分散式 13 本を式の定義と 1e-12、材料表 46 硝材の CC0 係数を .agf に書いて読み直して 1e-12・カタログ n_d と 1e-5、探針(曲率の符号の反転は第 2 実装との EFL の門が赤、単位・符号化・面の種類・硝材の別名・n_d の食い違い)。
- Fixed: `raytrace._intersect_conic` は「|t| の小さい根」を選んでいて、光線が球の z 範囲の中から始まる配置(長い空気間隔の後の R < 0 の面、望遠型)で球の裏側を拾い、全光線が「けられ」になっていた。頂点を含む葉の根を選ぶ(門 `tests/test_raytrace_conic_branch_2026_10_18.py`、修正前は 7 件赤)。
- PoC `examples/poc_lens_file_roundtrip.py`(門 21、図 6 枚): 三枚玉の中央の硝材を差し替えて崩れた処方(RMS 13.9 → 332 µm)を `lensopt` で 14.1 µm に戻して書き戻す。

### Added — 逐次光学設計の拡充 第 1 弾: 理想レンズ面・囲みエネルギー・子午/球欠 MTF・スルーフォーカス MTF(5 op)
- `raytrace.lens_system` の面に `{"f": ...}`(理想レンズ / paraxial 面): 薄肉レンズの法則 `tan θ' = tan θ − h/f` を実光線に厳密に当てる(平行光の焦点誤差 0〜1e-12 mm、有限物体はガウスの結像公式と m = −s'/s)。光路は等光路(小さい高さで −h²/(2f))なので OPD / PSF / スポットが収差 0 を返す。`paraxial_trace` は冪を持ち(2 枚で f1 f2/(f1+f2−d))、Seidel は 0、`lens_section_drawing` は細線 + 矢じり。非共軸の `raytrace3d` では読まない。
- `optics`: `encircled_energy` / `ensquared_energy`(PSF の囲み・四角エネルギーの曲線)、`energy_radii`(50 / 80 / 90 % の半径)、`mtf_tangential_sagittal`(2-D 変換の軸の断面)。`lensimage.through_focus_mtf`(像面を動かした PSF ごとの子午/球欠 MTF)。
- 真値: Airy の囲みエネルギー(第 1 暗環で 83.78 %、Bessel の閉形式と 1e-4 以内)、四角瞳の Si 閉形式、ガウス PSF の閉形式、円形瞳の MTF の閉形式(1.7e-4)、Hopkins のデフォーカス積分(5e-3 以内)。能力ノート `sequential-lens-design-metrics`、呼び出し例 `examples/optical_design_metrics.py`。

### Added — 逐次光学設計の拡充 第 3 弾: 実光線の照準とケラレ係数(3 op)
- `raytrace.lens_system(..., aim="stop")` / `with_aiming`: 各瞳光線を絞りの指定の点へ Newton 法で通す(許容は絞り半径の 1e-11、収束しなければ ValueError)。同梱の三枚玉は軸上で 217 本中 48 本を失っていたのが 0 本になり、RMS スポットは軸上 5.07 → 4.69 µm / 14 度 16.6 → 17.4 µm / 20 度 11.9 → 15.6 µm。薄肉の理想レンズでは動かない(1e-12)。既存の数字を動かさないため既定は従来の `aim="paraxial"`。
- ケラレ係数 VDX / VDY / VCX / VCY / VAN を視野ごとに(`lens_system(vignetting=[...])`、`ray_bundle` / `spot_stats` / `ray_fan` / `opd_samples` の `vignetting`)。`.zmx` の `VDXN…VANN` を読んで書き戻す(以前は `allow_partial` で無視)。`set_vignetting` は開口から係数を求め、`ray_aiming` は狙いの検査表を返す。 定義は書式の利用者ガイド(Vignetting Factors)と KA-01393 の `q = R(VAN)·((VDX, VDY) + diag(1−VCX, 1−VCY)·p)`。`set_vignetting` は既定が 4 本の周辺光線(`mode="four"`)、`mode="grid"` は格子で厳密に。
- 真値: 光線が絞りに届く位置と狙いの差、VCY = 0.3 で絞り上の瞳の高さが 0.7 倍(1e-10)、理想レンズの子午 MTF が円形瞳の閉形式でカットオフ 0.7 倍・球欠は元のまま、設定後に切られる光線が 0 本、切られない系で係数が 0。門 `tests/test_optdesign_aiming.py`、呼び出し例 `examples/optical_design_metrics.py`(5)、能力ノート `sequential-lens-design-metrics`。

## 0.7.0 — 2026-10-18

### Added — 非共軸の光学系(raytrace3d 13 op)・折り返した系の図面・raytrace の未登録 5 関数
- `raytrace3d`(opsoptics の新カテゴリ `noncoaxial`): `noncoaxial_system`(面・座標の切り替え〔偏心 → x → y → z、`undo` で逆順〕・戻り・`fold_mirror`・傾いた平板 / 楔・平板の半透鏡〔透過 / 反射の枝〕。`raytrace.lens_system` の処方も受け、共軸なら `trace_rays` と 1e-12 で同じ)/ `noncoaxial_example` / `noncoaxial_layout` / `noncoaxial_trace` / `noncoaxial_spot` / `image_orientation`(反射の回数と裏返り)/ `beamsplitter_branches` / `tilted_plate_shift`(Smith の横ずれ、Coddington から導いた非点隔差)/ `scheimpflug_tilt`(tanθ' = m·tanθ、ヒンジ、実光線の確かめ)/ `surface_reflectance`(材料表 + `filmoptics` の膜、入射角つき)/ `ghost_analysis`(全ての 2 面の組の 2 回反射のゴースト: 焦点・像面上の大きさ・エネルギー比・照度比)/ `ghost_image` / `ghost_path`。
- `optdraw.noncoaxial_drawing`(折り返した系の断面図・設置図、照明の枝を重ねる `overlays`、`rotate_deg`)。`lens_section_drawing` は鏡・傾き・偏心のある処方をここへ回す(以前は ValueError)。`lens_element_drawing` が接合レンズ群の組図と、非球面の ISO 10110-12 の sag の表を描く(以前は ValueError)。
- `raytrace` の未登録だった公開関数を design に登録: `chief_ray` / `ray_bundle` / `opd_samples` / `with_wavelength`(既定の波長 F 線)。`trace_rays` は登録しない(台帳の名は `optscene` が持ち、正準名 `lens_trace_rays` は窓口の別名として予約済みで、台帳に置くと名前の衝突の門が赤)。`refractive_index` は別の作業が中を直しているので、この回は登録しない。
- PoC `poc_noncoaxial_optics`(収蔵 2026.248、門 19 件): 同軸落射の半透鏡の裏面のゴーストが鏡面の部品に偽の凹みを写し、入射角に合わせた 2 層の膜と 1° の楔で消える。折り返しで装置の高さ 393 → 249 mm。optiland(MIT)と 6 系の全ての面の交点が 1e-13 mm。

### Fixed — raytrace の黙った誤答
- 傾いた鏡(`tilt` は「その面だけ」の摂動)の後で像面とほぼ平行に進む光線を、巨大な有限の点として有効に数えていた(`spot_stats` が rms 3.4e18 mm・`n_vignetted` 0)。光軸方向の方向余弦が 1e-3 以下の光線は無効にする。
- 入射瞳が無限遠(物体側テレセン)の処方で `chief_ray` / `ray_bundle` / `spot_stats` が ValueError で止まっていた。入射瞳が有限でなければ絞りの点を狙う(Newton 法)。テレセンの PoC は optiland の記録値を門に格上げ(`telecentric` と `raytrace.chief_ray` の両方が 5e-7 mm)。
- `tolerance_analysis` の補償(像面を摂動した系の近軸の焦点に合わせ直すか)を `compensator`(`"auto"` / `"back_focus"` / `"none"`)で明示し、使った補償を結果の `compensator` に返す。既定 `"auto"` は従来どおり(最後の面の `t` が None なら合わせ直す)なので数字は動かない。補償の有無で RMS の標準偏差は 1〜2 桁違う。
### Added — PoC「実物の画像の誤差から薄膜の模型の係数を合わせる」(sim-to-real 較正の最初の実データ適用、収蔵 2026.247)
- `examples/poc_simcal_thin_film.py`(17 門、図 9 枚): 計画(L18・Morris・共線性指数)→ 決まるつまみだけ較正 → 同定性・過適合の門・残差 PCA。公開の実測(Schwarz ら 2024、CC BY 4.0、`data/thin_film_real/` を共用)で膜厚のプロファイル 95 % 区間 [94.6, 99.0] nm が基準 98.5 nm を含み、直入射・材料表の n の模型(区間 [93.02, 93.07] nm)は絶対の χ² の門で拒否。実物の顕微鏡写真では色温度と周辺減光だけが決まり、膜厚・屈折率・利得・ガンマは組み合わせ。n を固定したカメラ較正(−12 %)は絶対の χ² と残差 PCA が拒否。op 本体(simcal・multivar・filmoptics)は変えていない。
- 統合時の修正: 取り置き / 学習 の比の門を、既定の bootstrap の限界(実測 1.21 に対し 1.25、数字をずらせば通る門)から F 分布の上側 α = 1e-3 の分位(F(328, 325) で 1.431、p = 0.056)に替えた。比は σ の定数倍の見誤りに依らない。門は解析の分位をモンテカルロ 20 万本(1.435)と照合し、取り置きの残差を 1.5 倍にすると p = 1.3e-18 で拒否する探針つき。主図(χ² の地形)に軸の目盛り・軸名・カラーバー・終点の印をつけた。
### Fixed — optscene を波長の積分に載せ替え、棚卸しの束 2 の「黙って間違う」7 件を直す(+ 金属の既定・透明体の出口の界面)
- 波長の積分: `layout_capture(mode="spectral")` = Σ_λ w(λ)·放射輝度(λ)·T_lens(λ)·QE(λ)·λ/550 nm。光源は `spectralrad`(LED = Ohno 2005、ハロゲン = 黒体)、QE は `sensor_spec(qe_curve=...)` か Si の模型(Green 2008 の n,k、台帳の QE は 545 nm に合わせる)、材質は波長に落とす(金属 = 材料表の n,k の Fresnel、誘電体 = n(λ) と任意で k の吸収 `absorption_from_k`、lambert = `reflectance_curve`)。`render_optscene(spectral=True)` は 1 波長の単色。既定の `mode="rgb"` は従来どおり(550 nm・平らな QE・灰色の lambert で 2 つの経路は 1e-12 で一致)。新しい引数: `sensor_spec(qe_curve, qe_reference_nm, si_collection_um)`、`lens_spec(transmission_curve)`、`light_spec(color_temperature_k, band_nm, splitter_reflectance, splitter_transmittance)`、`scene_material(reflectance_curve, absorption_from_k)`、`optical_camera(telecentric)`。
- 1 QE が波長によらなかった → 分光の経路で QE(λ)。dome・灰色の lambert で 550 / 940 / 1100 nm の像は 1 : 0.116 : 0.0029(QE 0.60 / 0.041 / 0.0008 × λ/550)。★1100 nm の Si の QE は「数 %」でなく 0.1 %(3 µm)〜0.4 %(10 µm)—— Green 2008 の α(1100 nm) = 3.5 /cm、吸収長 2.9 mm。
- 2 `lens_spec(telecentric=True)` を誰も読んでいなかった → `vision_layout` が正射影のカメラを組む。部品を 20 mm 持ち上げた像の幅 138 → 124 px(高さ 0 と同じ、= 12 mm × m / 13.8 µm)。
- 3 `sensor_spec(model=..., read_noise_e=2.5)` が既定値との比較で黙って捨てられていた(台帳の 4.8 µm の型番で 2.5 → 11.0 e-、QE 0.6 → 0.53)→ 引数の既定を `None` にし、渡したものは尊重して `explicit_overrides` に残す。同じ型の取りこぼしを `lens_spec(focal_mm)`(型番と矛盾すれば ValueError)と `light_spec(wavelength_nm など)`(明示を尊重)でも直した。台帳の切替シャッタ 2 型番が `_SHUTTERS` に無く組めなかったのも直した。
- 4 `light_wavelengths` がハロゲンを 600 ± 150 nm のガウスで代用 → 黒体 3000 K を 380〜1100 nm で切った区間のエネルギー(重心 472 / 605 / 744 / 885 / 1028 nm、重み 0.048 / 0.147 / 0.237 / 0.282 / 0.286)、LED は Ohno の形。台帳の宣言 pairs に合わせて `opsoptics.RESULT_ADAPTERS` に (k, 2) の adapter(素の関数はタプルのまま)。
- 5 被写界深度と回折の式が 2 つの入口で別だった → `visiondesign._diffraction_limits` / `_depth_of_field` の 1 本に。幾何(錯乱円、Greivenkamp OPTI-201/202 第 17 講の近点・遠点)・回折(Rayleigh の λ/4、像側 ±2λN_w²)・和を名前で返す。f 25・WD 200・F4・3.45 µm で幾何 1.546 mm(両入口)、回折 2.253 mm、和 3.798 mm(optscene の `dof_um` は 2.672 → 3.798、回折の項が半分だった)。律速の判定は両入口ともエアリー径(半径は `airy_radius_um` / `rayleigh_object_um` で別名)。`optical_budget(25, 250, F5.6, 3.45 µm)` の律速は sampling → diffraction(限界 62.1 → 75.2 µm)。
- 6 同軸照明にハーフミラーの往復が無かった → 部品へ R、カメラへ T(既定 50/50 で 1/4)。同じレイアウトの他の照明もハーフミラー越しに T 倍。`observe_surface` の同軸も同じ(自動露出なので像の見た目は変わらない、絶対値 −0.3 %)。
- 7 `layout_capture` の回折ぼけがバジェットの 1 波長だけ → 光源・波長ごとに掛けてから足す。
- 透明体の出口の界面の透過が抜けていた(平板の透過が (1 − R)² でなく 1 − R): N-BK7 の板で 4.2 %、Si で 31 % 明るすぎた。透明体越しに見えるバックライトが環境光だけ(黒)だったのも直した。
- 金属の既定: `scene_material(metal_source=)` の既定を `glassmirror` の既定と同じ実測の表 "materials" に(粗い表は "table" で選ぶ)。動いた数(同軸・粗さ 0.01 µm・垂直、RGB ×1e-4): ag 11.03 / 10.93 / 10.37 → 11.26 / 11.21 / 11.13、al 10.38 / 10.47 / 10.51 → 10.34 / 10.43 / 10.50、au 11.43 / 7.64 / 4.35 → 11.53 / 8.32 / 4.14、cu 11.13 / 8.34 / 6.06 → 10.50 / 7.14 / 5.92、cr 6.28 / 6.36 / 6.25 → 6.26 / 6.33 / 6.30。`observe_surface` の平均(32 px、露出固定)同軸 7.866e-3 → 7.840e-3、リング 3.150e-2 → 3.139e-2、ドーム 6.783e-2 → 6.760e-2。`studio_raytrace_scene` の render_studio 平均 0.1701 → 0.1695 / 0.5825 → 0.5806。`observe_surface` は実測の 10 種を受ける。
- 門 `tests/test_optscene_spectral.py`(22 本): Planck のエネルギーの区間積分(独立の台形則、2e-4)と Wien の峰、Green 2008 の α 公表値から QE の比、台帳の 545 nm と別社の EMVA1288 公表値(525 nm で 63.93 %、模型は 72 %、15 % の帯 —— 模型に可視の青側の落ち込みが無いことは未解決)、材料表の Fresnel(別実装)で Al の 800 nm の谷、テレセンの高さ不変、錯乱円を直接解いた近点・遠点と Rayleigh の深度で両入口を名前ごとに、同軸の R·T、2 色の像 = 1 色ずつの和、ガラス・Si の板越しのバックライト = (1 − R)²e^{−αt}。探針 4 本(テレセンの旗を落とす・回折の項を半分に・損失なしのハーフミラー・1 波長のぼけ)で門が赤になる。`vision_layout` の像距離の 2 経路の門(test_optdraw)は保った。
- PoC `poc_nir_silicon_transmission` に第 6 章「3-D のシーンで撮る」(門 20 → 26、図 1 枚): 775 µm の Si ウェハと裏の配線をテレセン・Si センサで光線で撮り、開口の画素が独立に書いた波長積分と 0.3 %(1200 nm は 2.8 %)、850 nm で不透明(5e-9)、配線の影は幾何の真値の画素どおり、CNR = 理論。`poc_optics_drawings` の DOF の閉形式と図、`vision_layout_from_catalog` の律速と被写界深度の門、`poc_material_optical_library` の既定の金属の門を直した。
### Added — 仮想の透過電子顕微鏡(temsim 11 op + PoC、実写は EMPIAR-10028・CC0)
- `temsim`(`opsoptics` の新カテゴリ `tem`、11 op): `tem_wavelength`(相対論補正つきの波長と相互作用定数 σ)/ `tem_scherzer`(√(4/3 Cs λ) と 1.2 √(Cs λ) の 2 定義、点分解能は最初の零点の閉形式)/ `tem_ctf`(2-D、非点収差、Frank の空間・時間の包絡)/ `tem_ctf_profile`(1-D と零点の閉形式、情報限界)/ `tem_projected_potential`(原子の座標 → v_z、`pxrd.FORM_FACTORS` を Mott–Bethe で電子の散乱因子へ、双線形の置き方の sinc² を割り戻す)/ `tem_amorphous_film` / `tem_image_weak_phase`(弱位相近似の線形の像、または `coherent.coherent_image` に瞳 e^{iχ}、Poisson の線量)/ `tem_multislice`(Fresnel 伝播、帯域 2/3)/ `tem_power_spectrum` / `tem_ctf_estimate`(`mathspectral.lomb_scargle` で k² の周期の初期値 → u = k² の上の背景 → CTF² との正規化相互相関の格子 + 有界探索 → 非点収差の 2-D Nelder–Mead → タイル 8 組の jackknife。リングが見えない・零点が足りない・範囲の端は拒否、リングがタイルの刻みで均される周波数から上は自動で帯域を下げる)/ `tem_ctf_correct`(位相反転 / ウィーナー)。規約は CTFFIND4 / RELION(Å、正 = アンダーフォーカス)。
- PoC `poc_tem_ctf_thon_rings`(36 門、図 15 枚 + GIF): 波長が公表値と 5 桁、零点が閉形式と 1.7e-12 Å⁻¹、Scherzer の最初の零点 0.6580 Cs^¼ λ^¾、Raman–Nath の J_n(φ₀)² と 1.6e-13、Si の平均内部ポテンシャル 13.83 V(中性原子 13.71 V)、像が最も似る焦点が Scherzer の 7 % 以内、合成 4 枚で Δf 13 Å 以内・非点 50 Å / 5.2° 以内、拒否 4 例、探針(画素寸法 +2 % → Δf × 1.039、電圧の取り違え → Cs 込みの最小 2 乗の予測と 0.3 %)、ドリフトと `phase_correlation_fft`、補正。実写 EMPIAR-10028 の 3 枚で著者の CTFFIND3 と −55 / +65 / −0.5 Å。★Cu の f_e(0) は DFT の表より 10.5 % 小さい(X 線の当てはめの限界、能力ノートに明記)。★非点収差の許容幅は初回の実行で外れて広げた(PoC に記録)。
- 能力ノート `docs/capabilities/tem-phase-contrast-and-ctf.md`、op 要約 6 言語、`tests/test_temsim.py`、展示(計測ウィング)・ViEW2026 の一覧、COLLECTION_SIZES。
### Added — 仮想 SEM(電子と固体の相互作用のモンテカルロ、sem 8 op + 材料表 1 op + PoC)
- `semsim`(generative 台帳の `sem` カテゴリ、`sem_render` の上位の選択肢): `sem_electron_mc`(平らな試料の η・δ・到達深さ・深さ分布、95 % 信頼区間で止める。試料の傾きつき)/ `sem_yield_curve` と `sem_se_universal_curve`(δ(E) と Lin & Joy 2005 の普遍曲線)/ `sem_line_profile`(台形の断面の線、埋もれた矩形、検出器 3 種)/ `sem_cd_measure`(しきい値法・最大傾斜法)/ `sem_image`(高さ場と材料の地図に画素ごとに電子を撃つ。雑音は撃った電子の数そのもの)/ `sem_charging_series` と `sem_se_escape_fraction`(絶縁物の帯電のコマ送り、Chung-Everhart の閉形式)。物理は Joy の単散乱 + Browning 1994 の Mott 近似 + Joy-Luo の阻止能(式だけを一次資料から。コードは写していない)。
- `materials.material_electron_properties`(`opsoptics` の matprop): 元素の Z・A(IUPAC)、材料の組成・密度、二次電子の λ・ε(7 元素は Lin & Joy 2005 Table 1 のまま、他は推定と明記)。光学と同じ名前で引く。
- 外部真値の門(`tests/test_semsim_mc.py`): η(Z, E) が Joy のデータベース(rev. 04-02)の実測の幅 ± 0.04 / η(θ) が Arnal の式 / 到達深さが Kanaya-Okayama(最大 0.75〜1.05 R_KO、指数 1.45〜1.85)/ δ の形と Emax が Lin & Joy 2005。壊して確かめる探針 3 本(遮蔽ラザフォード・阻止能半分・脱出深さ 10 倍)。
- ★途中で見つけて直した欠陥: 自由行程を出発点の材料で引いたまま材料の境界を素通りしていた(0.01 nm の Si のキャップで W の η が 0.425 → 0.329 に跳ぶ)。境界で歩を切って新しい材料で引き直す(回帰の門つき)。
- PoC `poc_virtual_sem_kv_cd_bse`(7 段、図 8 枚 + GIF): Si の上の W は段差が無く 1 kV のときだけ SE で消えて反射電子で浮く(SE +5 % / BSE +96 %)、CD-SEM の線幅は側壁 88 度で 1 kV 39.1 nm / 20 kV 39.9 nm(80 度では逆向き)、帯電は低加速で自己調整・高加速で溜まる。能力ノート `virtual-sem-monte-carlo`、op 要約 6 言語。
### Added — 良品統計の変動モデル(誤検出率の宣言つき、5 op)と異常検知の評価指標(4 op)
- `varmodel.py`(台帳 opsspc の新カテゴリ `variation`): `varmodel_alignment` / `varmodel_band_k` / `varmodel_fit` / `varmodel_calibrate` / `varmodel_score`。位置をそろえた良品群の画素ごとの中心とばらつきから許容帯を作り、帯の幅 k を**宣言した 1 画素あたりの誤検出率から**決める(std = t の予測区間、moderated = Smyth 2004 の経験ベイズ、mad = ピボットのモンテカルロ)。ずれた良品群は拒否(`align="check"`)、または Fourier シフトで合わせる(`align="translate"`)。構造の無い群は「測れない」と報告。帯の外は領域ごとに面積・符号・ピークの σ で説明する。
- `anomeval.py`(新カテゴリ `anomaly_eval`): `anomaly_image_auroc` / `anomaly_pixel_auroc` / `anomaly_pro` / `anomaly_region_overlap`。方法に依存しない欠陥図の物差し(AUROC は Mann-Whitney の厳密値、PRO は全スコアで評価して FPR 0.3 まで積分)。
- 門: 合成の良品で数えた誤検出率が宣言の二項 4σ の帯(4 種とも)、t の付表値、`phase_correlation_fft` との一致、Fourier シフトの真値と 0.03 px、ずれ・汚れ・裾の重い雑音の探針、AUROC の閉形式と sklearn、PRO の手計算と別経路。
- PoC `poc_good_sample_variation_model`: 公開実データ VisA pcb1(CC BY 4.0)で、合わせた帯は画素 AUROC 0.808・AUPRO 0.678(合わせない帯 0.705・0.460、ゴールデン比較 0.826・0.519、RPCA 0.566・0.607)。宣言 1e-3 の誤検出率は実画像で 3.8 %、持ち出しの較正で 2.4 % —— 正直に印字。DAGM 2007(CC BY 4.0)の確率的なテクスチャは偶然並み(向かない題材として)。能力ノート `good-sample-variation-model`。
### Added — 作物と雑草を色と肌理で分ける op 族 `cropweed`(5 op)+ PoC「水田の雑草はどれだけあるか」
- 台帳 `opssegmentation` に新カテゴリ `plant`(`plant_color_index` / `superpixel_color_texture_features` / `cover_ratio_grade`)と、`classify` に `fisher_lda_fit` / `fisher_lda_score`。型の新語なし(rgbimage / labels2d / matrix / signal / table)。
- `plant_color_index`: 可視 3 バンドの植物の色指標 ExG・ExR・ExGR・CIVE・NGRDI・VEG(式は Hamuda ら 2016 の総説の表と照合)。暗い画素は色度が決まらないので値を作らず NaN と `valid=False`(連鎖ファザーの非有限の契約に記載)。全画素が暗ければ拒否。
- `cover_ratio_grade`: 被度を評価の前に宣言した境で段階にする(既定 5 / 25 / 50 %、植生調査の被度階級)。境からの距離 `margin` を返す。
- 例 `examples/poc_weed_rice_ratio.py`: 合成の水田(門 10、CI)と、実データ WeedyRice-RGBMS(Mendeley Data doi:10.17632/vt4s83pxx6.1、CC BY 4.0、`FULLSEYE_WEEDYRICE_DATA` があるときだけ。画像は repo に入れない)。test 148 枚で κ 0.424・被度の相関 0.826。撮影日を丸ごと外す検査で、季節の違う飛行への汎化が弱いこと(日の中の相関 0.14)も記録した。外観検査のアルゴリズムコンテストの 2026 年の課題と同じ型の問いだが、その画像は使っておらず、数字は得点と比べられない。
- 門 `tests/test_cropweed.py`(閉形式・第 2 の計算・LDA の中点と符号反転とアフィン不変・R と G の入れ替えの探針・fail-closed)。
- `examples/poc_leaf_disease_area.py` の「道具の穴 (a) 可視 3 バンドの植生指数が無い」を「埋まった」に直した。
### Added — `blob_count_interval`(重なった物体の個数を、決まらなければ区間で返す)+ PoC「密集した泡を数える」(ALCON2009 型)
- `blob2d.blob_count_interval`(台帳 `opsblob` の `split`): 距離変換の山ごとに突出度(0 次元パーシステンス)を測り、相対突出度 p/h が帯 [0.05, 0.15) に落ちた山を「あいまい」として個数を `lo`〜`hi` で返す。`round_tol` を与えると、山の内接円で説明できない面積の塊は上限を開く(`hi = None`)。分割は内接円の冪図(2 円なら根軸)。既存の `blob_split` は 520x696 で 1 枚 4 秒かかったので使わない。
- 門: 等しい 2 円の相対突出度が閉形式 1 − sqrt(1 − (1 − o)²) と 1.6 px 以内、割れなくなる重なり率が予言の幅、自信をもった誤りは閉形式の「面積でも見えない」重なり率(0.86〜0.90)から先だけ、2 倍の拡大で不変、帯を潰す・面積の検査を外すと誤りが出る(壊す探針)、ALCON2009 型の採点の閉形式。
- 実データ(repo に入れない。`FULLSEYE_BUBBLE_DOWNLOAD=1`): BBBC005 の真値マスク(CC0)で小さい物体の相対誤差 0.34 %(連結成分 9.4 %)・自信をもった誤り 11/600、大きい物体は 286/300 で数を返さず誤り 0。PEMWE の泡(Zenodo 10184579、CC BY 4.0)の形の半合成で誤り 2/65、ALCON 型 0.95。形の許しの矛盾(誤り 3 % → 19 %)を掃引で記録。いびつな泡の深い重なりで区間の上限が 1 個外れる限界は docstring に明記。
- 図 11 枚 + GIF、展示(wing_industrial、収蔵番号は生成器の仮番)、examples2d、能力ノート `blob-and-region`、6 言語の要約と本文訳。
### Added — ロバストなガウス回帰・スプラインフィルタ(`roughness` 族 +3 op)と PoC
- `robust_gaussian_profile` / `robust_spline_profile` / `robust_gaussian_surface`(`opsroughness` の `prepare`)。傷・突起に引きずられない平均線と粗さ。Tukey の biweight(しきい値 c·median|r|、既定 c=4.4)の反復、収束しなければ `ValueError`(fail-closed)。ガウスは局所回帰(次数 0/1、打ち切り ±λc で λc の透過率 0.5)、スプラインは 2 階差分の罰則つき最小二乗。
- 門 `tests/test_roughness_robust.py`(33): ガウス `exp(-π(αλc/λ)²)`・離散スプライン `1/(1+(sin(π dx/λ)/sin(π dx/λc))⁴)` の閉形式、密行列・疎 LU・点ごとの lstsq の第 2 実装、既存 `surface_filter` との内部一致(重み 1・次数 0・打ち切り 0.5)、引きずり量と破綻点(40 %)、探針(重み 1 固定 / λc 10 % ずれ / α ずれ)。
- PoC `examples/poc_robust_profile_filter.py` と呼び出し例 `examples/example_robust_profile_filter.py`、能力ノート `robust-gaussian-spline-profile-filter`。既存 `surface_filter` の λc での透過率 0.5095(規格の打ち切り ±λc/2)を新 op と並べて記録。
### Fixed — `docs/literature/INDEX.md` の「op ノート N 本」が古いままだった(3,307 本 → 実ファイルは 3,322 本)
- 文献層の本体は RAD コーパス(repo の外)から作るので `regen_all` の鎖に入らず、件数だけが取り残されて op を足すたびに古びていた(各層の「出荷ノート N 本」も同じ)。件数はコーパスが無くても `docs/ops` の実ファイル(先頭が `op:` の front matter のもの)を数えれば分かるので、`tools/gen_literature_notes.py --restate-counts`(`count_op_notes` / `restate_counts` / `stated_count_problems`)に切り出し、`tools/gen_literature_counts.py` を鎖の最後に足して毎回打ち直す。置換は 1 箇所ずつ数え、0 箇所・2 箇所なら止まる。
- 門 `tests/test_literature_notes.py`: 書いてある件数 = 実ファイルの数(OP_NOTES.json の枚数とも一致)。壊して確かめる探針 4 本(1 枚足すだけで INDEX と各層の両方が赤 / 台帳でなくファイルを数える / 文が 0 箇所・2 箇所で止まる / 打ち直して緑に戻り 2 回目は何も書かない)。`tests/test_regen_all.py` に、この段が opdocs より前に来ると逆順として拒まれる探針を追加。

### Added — kuwahara / xdog (gap confirmed in the 0.6.0 review)
- `kuwahara`(smoothing、image → image): Kuwahara 1976。画素を角に含む `(r+1) x (r+1)` の窓 4 つ(中心の行と列を共有して重なる)のうち分散が最小の窓の平均を出す、縁を保つ平滑化。`a` が半径 1〜10、`b` は未使用。窓の和と二乗和を軸ごとの累積和で求めるので O(N)、半径に依存しない。同点は小数 10 桁に丸めた分散で比べ、宣言順(左上・右上・左下・右下)で決める。端は複製。
- `xdog`(edges、image → image): Winnemöller・Kyprianidis・Olsen 2012 の XDoG。`D = G_σ − τ·G_kσ` をソフト閾値 `T(u) = 1 (u ≥ ε)、1 + tanh(φ(u − ε)) (u < ε)` に通す線画・墨絵調。`a` が σ(0.5〜3.0)、`b` が ε(0〜0.1)、残りは既定値 `k = 1.6`・`τ = 0.98`・`φ = 50`(docstring に明記)。端は複製。既存の `dog` / `diff_of_gauss` は絶対値を正規化した帯域通過で、閾値を通さない別の op。
- 門 `tests/test_kuwahara_xdog.py`(17 件): kuwahara は総当たりの第 2 実装(窓ごとに `np.var` / `np.mean`)と 1e-12 で一致(ランダム 2 枚 + 段差・縞・市松・円・勾配、半径 1・2・3・5・8)、雑音なしの段差は閉形式でそっくり残り、雑音つきでは平坦部が 1/(r+1) 程度に落ちて段差は同程度に均す gaussian の 2 倍以上鋭い。xdog は独立な FFT のガウシアン(同じ打ち切りの核)による DoG と 1e-12、`τ = 1` かつ φ → ∞ で `D ≥ ε` の二値に一致(閉形式)、段差の暗い側にだけ線が出る。壊して確かめる探針: 象限の重なりを外した kuwahara、`k` を 1.5 にした xdog は参照と合わない。`op_knob.json` に 2 op を追加(567 → 569)。
### Added — 点群をそのまま色の絵にする `points_render`(ops3d / render)+ PoC「ハエ(雄)の脳を細胞体 12 万 6 千個の点のまま描く」
- `render3d.points_render(points, colors=None, size, K=None, R=None, t=None, projection, radius_px, footprint, composite, opacity, depth_cue, background, margin)`: (N, 3) → (H, W, 3)。小数画素の足跡(gaussian は 4σ を軸ごとに切る / disc / point)を深さの順にアルファ合成(over、入力の順に依らない)するか、光の総量を保って加算(add)。正射影は K を省くと収める。カメラは `project_points` / `render_point_depth` と同じ OpenCV の規約。fail-closed(空・非有限・値域外・透視で K 無し・組の数の上限)。2-D 橋 `tb_points_render`(knob の写しは `OP_KNOB_RANGE` で定義域の中に)。
- 門 `tests/test_points_render.py`(37 件): 重心が閉じた式の射影と `match3d.project_points` に 1e-3 画素(gaussian)、`footprint="point"` の z-buffer が `render_point_depth` と全画素で一致、add の総和 = 点の色の総和、光軸まわり 90 度 = `numpy.rot90`。壊した 10 通り(深さの順を外す・半画素・R の転置・透過率を 1 つずらす・透視で割らない・後ろの点を残す・3σ / 円で切る ほか)はどれも赤。
- PoC `examples/poc_flybrain_pointcloud.py`: MaleCNS v1.0(CC BY 4.0、生データは commit しない)の脳の細胞体 126,104 個を上位クラスで色分けし、正面・側面・背面と回転の GIF。門は注釈の左右ラベル(L の 99.5 % が正面図の右半分)、Kenyon 細胞と触角葉ニューロンの位置(背側・後ろ)、正面図と背面図の列の和の左右反転一致 1.8e-15。例 `examples_3d/points_render_basics.py`、能力ノート `point-cloud-to-picture`。
- `tests/test_trust_block.py` の「厳密一致で 2 件落ちる」を、索引を版の行に揃えてから 1 本足す形に直した(ops3d の op は 2-D 橋も生むので registry も増え、件数が数え方の偶然で 3 になった)。

### Fixed — `residue_crt` の錨を Wang–Xia 2010 どおりに選び、保証の外では黙らない + PoC の所要時間の門を CPU 時間に
- `residue.residue_crt`: 錨は常に最も長い周期の剰余だった(位相雑音が帯ごとに同じだと、距離の単位で最も雑音の大きい剰余)。Wang & Xia(IEEE TSP 58(11), 2010)の IV-A 節どおり、分散 p²/w が最小の帯、同分散なら剰余 mod Γ が円上の最小二乗の共通剰余(式 (55))に最も近い帯(式 (58))を錨にする。重み 0 の帯は錨にしない。剰余 mod Γ が Γ/2 より短い弧に収まらない標本は保証の外として `on_outside`(`"warn"` 既定 = `ResidueBoundWarning` / `"raise"` / `"nan"` / `"flag"`)で扱い、返り値に `gamma` / `error_bound` / `phase_bound_rad` / `reference` / `within_bound` を足した。
- 数字(同じ生信号): iToF の合成 16/80/120 MHz で次数の誤り 0.5563 → 0.1161(最尤 0.1160)、実データ 10 枚平均 0.293 → 0.131(最尤 0.131)。`poc_residue_crt` の RRNS で犯人を当てた割合 88.5 → 88.9 %。門 `tests/test_residue_crt_reference_2026_10_15.py`(修正を戻すと 13 本とも赤)。
- PoC の所要時間の門 15 本 17 門を、壁時計から `time.process_time` に替えた(壁時計は併記。CI の並列のシャードで壁時計 120.6 秒・手元 23 秒の赤が出た)。回帰の門 `tests/test_poc_time_gates_use_cpu_2026_10_15.py`(AST で壁時計の判定を拾う)。

### Fixed — 外部 AI のレビュー(PyPI 0.6.0 を導入して実測)の一次検証から
0.6.0 の venv と master の両方で 1 件ずつ再現し、本物だけを直した(回帰テスト `tests/test_review_060_2026_10_18.py`)。
- `fullseye index` が、OpenCV の無い素の `pip install fullseye` で `AssertionError`(color 層が空)で落ちていた。color 層は extra `opencv` が要るので、空を止めるのは OpenCV が在るときだけにした(レビューの N228 を再現する途中で見つけた)。
- `fullseye index` の既定の書き先: checkout の判定が「`docs/` が在るか」だけで、別のパッケージが `site-packages/docs/` を置いた環境ではそこへ書きに行った。`docs/OP_INDEX.json` と `tools/regen_all.py` の両方が在るときだけ checkout と見なし、それ以外はカレントディレクトリへ(N228)。
- `fullseye ops list` が rc=2 だった。`fullseye algo list` と同じ形の `list` を受ける(既定の一覧と同じ出力、N217)。
- `fullseye.apply("access_channel", img, 0)` の取り違えの文が受け取った image 側を言わなかった。受け取った 2 つと直した呼び方を言う(N224)。`fullseye.save(img, path)` も「逆順」と言う(N209。順は 0.2.1 から `save(path, arr, depth=None)` で、逆順は TypeError —— 0.2.1 の項に書いていなかった)。
- `op_find` がファサード層(`fullseye.<名前>` にだけ在る公開関数)を見ていなかった。`op_find("sgm")` が 0 件で、レビューは「SGM と対応付けの計算が無い」と結論したが、`fullseye.disparity_sgm`(census の費用 + 経路集約)と `disparity_census` / `disparity_map` は 0.1 系から在る。ファサードの呼べる名前を、他の層より 1 点低く拾う(`"ledger": "facade"`、同名なら op 表の行が勝つ)。
- `op_knob.json`(つまみ a・b の実測表)が 2026-09-16 のまま古かった: region → region の 87 op は一度も測っておらず、9-16 以降の image → image の 19 op も未計測(461 / 567)。9-17 に b を端の扱いに配線した 7 op(gaussian / mean_box / median / gopen / gclose / gdilate / gerode)は「b 未使用」のままで、`knob_summary` が実際と逆を言っていた。`tools/impl2/knob_probe.py` は二値の探針を op ごと(入力が region のときだけ)に使うよう直し、567 / 567 を測り直した。★op_knob の範囲は設計上「1 画像 + つまみ a・b」の 2-D op だけ —— レビューが挙げた msa_gauge_rr / gum_propagate / spc_cusum ほかの 7 本は台帳の op で、a・b のつまみを持たないので載らないのが正しい。
- 門 `tests/test_op_surfaces_from_shipped_side.py`: wheel に入るモジュール(pyproject の py-modules)から台帳の形の表を全部探し、`opassist._LEDGERS` に無い表があれば赤。その全 op + 2-D レジストリ + n-ary が `list_ops(include_ledger=True)` / 同梱と docs の `OP_INDEX.json` / `OP_SEARCH.json` に載ること、op_knob が範囲の全部を持つことを数える(架空の op を足して 4 面すべてが「無い」と言う探針つき)。
- 門 `tests/test_msa_gum_published_via_public_path.py`: 測定システム解析の参考マニュアル第 4 版のゲージ R&R の例題、JCGM 100 H.1 / H.2、JCGM 101 §9.2 / §9.4 を、公開の入口 `op_run` + 表の契約で再現(既存の `tests/test_msa.py` は `spc.*` を直接呼んでいた)。

レビューの残りの判定(直していない理由):
- **誤検出**: 「Engine / Graph / op_info がトップレベルから消えた」(N223)—— 0.1.6 〜 0.6.0 のどのタグにも `fullseye.Engine` / `fullseye.Graph` / `fullseye.op_info` は無い(git の全履歴で一度も定義されていない)。公開名は最初から `FullseyeEngine`(dict の段を受ける)と `FullseyeGraph`(`.add` を持つ)で、0.6.0 でも動く。op の情報は `op_assist` / `op_find` / `find_op`(CLI では `fullseye has <名前>`)。名前の変更は無いので移行表は無い。
- **誤検出**: OP_SEARCH に simcal / optdraw / octscan が無い(N225)、族名の op_find が 0 件(N226)—— 3 族は 0.6.0 の公開の後に入った(この Unreleased)。master では OP_SEARCH にも op_find にも載る。
- **誤検出**: MSA / GUM の公表値が未再測定 —— `tests/test_msa.py` が 2026-09-23 から表の契約で再現しており、0.6.0 の `op_run` でも同じ値が出る(上の門は公開の道を足しただけ)。
- **設計どおり**: 引数なしの `op_run` が例外を出さない(N227)—— データを省くと `sample_input` の種で走る(`op_run` の docstring に明記)。種を作れない型だけ ValueError。
- **設計どおり**: fixture / golden / jsonio / mdio / xlsxio がトップレベルに見える —— `fullseye` パッケージのサブモジュールで、`from fullseye.jsonio import …` で関数を出すと Python が属性として結ぶ。`__all__` には入れていない。
- **真の空白**(別の作業に切り出す): kuwahara、XDoG。

### Added — 3-D ラジオシティ(radiosity 7 op)と検査用の多重反射描画 + PoC「加工ポケットの相互反射を収束まで数える」
- `radiosity3d`(`opsoptics` の新カテゴリ `radiosity`、7 op): `form_factor_parallel_rects` / `form_factor_perpendicular_rects`(Howell C-11 / C-14 の閉形式)、`form_factor_polygons`(凸多角形どうし、点 → 多角形は Lambert の輪郭和)、`radiosity_patches`、`form_factor_matrix`(遮蔽はシーンの光線、相反則を対称化)、`radiosity_progressive_3d`(Cohen ら 1988 の shooting、残エネルギーで止め、止まらなければ `converged=False`)、`render_optscene_gi`(直接光は `render_optscene` と同じ式、反射 n 回か収束まで、反射の回数の観測収束比と見積もり)。
- 門 `tests/test_radiosity3d.py`(22 件): Howell の表を 6 桁、閉じた立方体の行和 = 1、漸進法 = `numpy.linalg.solve`(1e-11)、押し出した V 溝の断面が `lighttransport` の 2-D 厳密解へ、反射 0 回 = `render_optscene`(1e-12)。
- PoC `poc_pocket_interreflection`(収蔵番号 2026.244): 反射率 0.7 のポケットの底の明るさの 48 % が相互反射。`simcal` で反射率を当てると、直接光だけのモデルは ρ 1.323(エネルギー保存に反する)で不合格、収束解は ρ 0.6996・照明 0.9999(真値 0.70 / 1.00)・χ²/ν 1.01 で合格。能力ノート `interreflection-to-convergence`。

### Added — 間接 ToF(位相方式)の多周波アンラップと壊れ方(itof 8 op + PoC)
- `itof`(`opsoptics` の新カテゴリ `itof`、8 op): `itof_capture`(距離の図 → 周波数ごと K 段のバケット、ショット雑音・読み出し雑音・背景光、正弦か矩形の変調、余分な経路、画素の開口での混合)、`itof_phase_amplitude`(既知の任意の段の位相を最小二乗で、画素ごとの距離の雑音の見積もり)、`itof_noise_budget`(σ_d = c/(4πf)·√((B+σ_r²)/2)/A、Lange の式と一致)、`itof_unwrap_multifreq`(次数の仮説を全部試す最尤の復号 / `residue.residue_crt` / 2 周波のうなり)、`itof_unwrap_error_rate`(平行な直線の族の距離から和集合の上界、Wang–Xia の保証)、`itof_multipath_separate`(等間隔の多周波の行列ペンシル)、`itof_flying_pixel_mask`(両側が台地の段差の間に浮いた画素、雑音で閾値を上げる)、`itof_wiggling_correct`(矩形波の周期誤差を模型の逆引きか較正の調和で)。
- PoC `poc_itof_multifreq`(収蔵番号 2026.243、30 門、図 13 枚 + GIF): 雑音の閉形式、倉庫の通路の 3 周波アンラップと遠くの次数の誤り(上界と照合)、80/100/120 MHz で 7.5 m より奥が折り返す、包装フィルムの 2 経路と分けられる間隔、部屋の隅の距離の伸び(`lighttransport` の輸送行列と 1e-15 m)、フライングピクセル、矩形波の周期誤差、太陽光、同じ場面の直接 ToF(`photoncount`)との比較、公開の実機の生データ(Zenodo 10.5281/zenodo.19608956、CC BY 4.0、手元にあるときだけ)。★統合時に `residue_crt` の錨を Wang–Xia どおりに直した(下の Fixed)ので、同じ生信号で最尤の復号と同等になった(合成 0.1161 対 0.1160、実データ 0.131 対 0.131。直す前は 0.556 / 0.293)。門は「同等」と「保証の外で ResidueBoundWarning」に書き直した。
- 能力ノート `docs/capabilities/itof-multifreq.md`、op 要約 6 言語。
### Added — 収束型の演算(converge 6 op): 収束まで回し、収束した証拠と残りの誤差を返し、収束しなければ値を出さない
- `opsconverge`(新しい型なし): 反復 `iterate_fixed_point`(素の反復 / Aitken / Anderson —— Walker & Ni 2011 の式 3.1 を QR で、条件数で古い列を捨てる。発散・周期 2 の振動・頭打ちは `NotConvergedError`)、検証 `conv_observed_order` / `conv_gci`(Celik ら 2008 の式 1〜7、格子比が一定でない場合と振動収束)、モンテカルロ `mc_sequential_mean`(区間が許容幅に入るまで)/ `mc_photon_slab`(MCML の規則の多層スラブ、信頼区間つき)、止め方 `iv_richardson_lucy_until`(ポアソンの食い違い原理 τ = 1 / Morozov、止まらなければモデルの値域外)。
- 外部真値の門: Celik の Table 1 の 3 列、MCML マニュアル Table 6.1 / 6.2(区間が値を両側で含む)、Anderson = GMRES(定理 2.2、別実装と照合)、H 関数の平面アルベド、Richardson-Lucy の総和の保存(補題 3.2)。
- 例(ツアー、収蔵番号なし): `converge_tour`。能力ノート `convergent-forward-models`。`metriccontract.DIRECTIONS` に `fixed_point_residual`。
### Fixed — 薄膜・金属・屈折率の入口で「黙って間違う」所を塞ぐ(光学系の完成度、第 1 弾)
- 薄膜の計算を 1 か所に: `matappear.thin_film_reflectance` / `thin_film_rgb` は `filmoptics` の特性行列(`_stack_rt`)と屈折率の解決(`_index_spec`)を呼ぶ。matappear にあった Airy の閉じた式の第二の実装は消し、検算用の Airy の式はテストと `poc_thin_film_reflectometry` に独立に書いた(同じコードを両辺に入れた門は何も確かめない)。斜入射の極限(cos θ₀ = 1e-9)で 1 − sin² の桁落ちから p 偏光が 0/0 になる所も、層の cos を √(N² − n₀² + (n₀cosθ₀)²)/N と書いて直した。
- `thin_film_reflectance`: `under_layers`(膜と基板の間の層 = 多層膜)と膜厚の配列(膜厚の場)を受ける。複素屈折率の符号の約束 N = n + ik(k ≥ 0)を明記し、N = n − ik の文献値は同じ k を正で渡すと書いた(負の虚部は ValueError)。
- `thin_film_rgb`: 380–720 nm 固定の格子・D65 固定・天空照明だけ・膜厚はスカラだけ、だった。`nm`(格子)/ `illuminant` / `light`(光源の向き。鏡面反射の色はハーフベクトルで cos θ = |h·l|、同軸照明は垂直入射)/ `polarization` / `n_out` / `under_layers` と (H, W) の膜厚の場を受ける。新しい引数を渡さなければ以前と同じ値。
- `glassmirror.metal_optical_constants` / `metal_mirror_rgb` の既定を 5 点の粗い表から材料表の実測(`source="materials"`)に替えた。粗い表は 400–800 nm の外を端の値で頭打ちにしていて、法線入射の色が Cu ΔE*ab 8.3 / Au 6.6 / Ag 2.7 ずれていた(銀の青が 0.91 で黄ばむ)。実測の表は範囲の外を ValueError で拒否する。粗い表は `source="table"` で残す。`optscene`(scene_material の `metal_source`)は別の作業が持つので既定を変えていない。
- `raytrace.refractive_index`: `(nd, vd)` と Cauchy の dict(n = A + B/λ²)を 0.40–0.80 µm の外で ValueError にした(N-BK7 で 1.55 µm に +0.0057、N-SF11 で 0.365 µm に −0.017 ずれていた)。範囲の外は硝材名か Sellmeier / 材料の dict を渡す。
- 屈折率を数で受けていた族が材料名も受ける(数はそのまま、後方互換): `sfpolar` の 4 op(`refractive_index`)/ `deflectometry_render`(`refractive_index`)/ `surfacelib.clearcoat_shade` / `wetness`(`ior`)/ `rough_transmission`(`n1` / `n2`)。名前なら d 線 587.56 nm の n、金属とその波長で吸収する材料は拒否(新しい入口 `materials._index_of`)。`lensopt.bend_singlet` は前から名前を受けていたので docstring に書いた。
- 材料表に TiO2 を 3 本足した(86 種): `TIO2_AMORPHOUS`(別名 `TIO2_FILM`、Franta 2015 の電子ビーム蒸着膜、n と k)/ `TIO2_ANATASE`(Jolivet 2023、ALD 300 °C)/ `TIO2_RUTILE_E`(Devore 1951 の異常光線)。`TIO2` はルチルの常光線のまま(別名 `TIO2_RUTILE_O`)。どれも refractiveindex.info database(CC0)。
- `opassist`: 焼き色の膜を `"TIO2_AMORPHOUS"` に、Si の熱酸化膜(60°・s 偏光)・誘電体ミラー(`under_layers`)・点光源の焼き色・ウェハの色のプリセットを足した。`thin_film_*` の `polarization` に選択肢、膜厚の場でも preflight が落ちないように。
- 門: `tests/test_thin_film_unified.py`(Airy の式と 1e-12、matappear が filmoptics の行列を呼ぶこと、λ/4 積層の閉形式を材料表の n で、傾いた面を垂直入射で読む偏り −d(1 − cos θ_膜内)、吸収の無い積層の R + T = 1、直入射で s = p、金属の基板のプリセットは材料名で k > 0、金属の既定が実測の表)/ `tests/test_index_by_name.py`。
- 動いた数字: `glass_and_mirror_optics` の金属の R と色、`machined_metal_and_materials` の金のピーク色、`poc_telecentric_metrology` の照明ごとのピン上面の読み(閉形式との差 0.34 → 0.33 %、両側テレセン ±0.13 → ±0.16 %)と図 2 枚、`poc_illumination_cone_vs_na` の図 3 枚(門の数字は不変)、`poc_material_optical_library` の材料数 83 → 86 と Abbe 図、`poc_thin_film_reflectometry` の Airy との差 3.1e-15 → 3.4e-15。

### Added — 実験計画・多変量解析・感度解析(multivar 18 op)と sim-to-real 較正(simcal 10 op)
- `opsmultivar`(新しい型 `design`: 符号化と自然単位の行列・因子・範囲・交絡表を 1 つに持つ): 計画(doe)`doe_lhs` / `doe_orthogonal_array` / `doe_fractional_factorial` / `doe_central_composite` / `doe_box_behnken` / `doe_encode` / `doe_decode`、解析(multivar)`mv_pca` / `mv_pls` / `rsm_fit` / `doe_main_effects` / `feat_image_vector`、感度と同定性(sensitivity)`doe_morris` / `doe_saltelli` / `sens_morris` / `sens_sobol` / `mv_confounding`(共線性指数)/ `mv_residual_pca`。
- `opssimcal`(新しい型 `simmodel` / `calresult`: 決まらないつまみには数を出さない): `simcal_model` / `simcal_simulate` / `simcal_observe` / `simcal_screen` / `simcal_fit`、検査 `simcal_identifiability` / `simcal_uncertainty` / `simcal_validate`(絶対の χ² の門を含む過適合の門)/ `simcal_discrepancy` / `simcal_report`。
- 例(ツアー、収蔵番号なし): `doe_plan_tour` / `multivar_inspection_tour` / `sensitivity_tour` / `simcal_tour` / `simcal_checks_tour`。能力ノート `sim-to-real-calibration`。
- `opassist.find`(op_find): docstring 全文との部分一致を最低点で拾う段を足した(欧文の ortho / orthometric が引けなかった)。`poc_geodetic_height_frames` の検索語を直した。

### Fixed — optscene の撮像の倍率が光学バジェットと食い違っていた(vision_layout / observe_surface)
- `optical_camera` に `image_distance_mm`(ピンホール → センサーの距離)を足し、`vision_layout` と `observe_surface` は薄肉レンズを作動距離に合焦させた像距離 v = f·WD/(WD − f) を渡す。以前は焦点距離 f を渡していて、描く画像の倍率は f/WD、`optical_budget` の倍率は f/(WD − f) と同じ構成で 2 つの模型が混ざっていた(f 25 mm・WD 200 mm で視野 28.26 mm → 正しくは 24.73 mm、14 %)。`optical_camera` を直接呼ぶ既定(無限遠合焦の近似)は変わらない。画素が面上で覆う幅(加工目の前置フィルタ)とラインスキャンの直交方向の画素も像距離で割る。
- `examples/vision_layout_from_catalog.py` の視野の門は「画素数 × 画素 × WD / f」を両辺に入れていて素通ししていた。視野 8.2800 → 7.9488 mm(f 8 mm・WD 200 mm)、観察の照明比較は同軸 / ドームのコントラスト比 16 → 17 倍、リング 4.1722 → 4.9861。設置図(`optdraw`)の検分で見つけた。

### Added — 光学系の図面(optdraw 8 op + PoC)
- `optdraw`(`opsoptics` の新カテゴリ `drawing`、8 op): `lens_section_drawing`(処方 → 子午断面。円錐 + 非球面の sag、コバ・絞り・像面、絞りを狙った実光線、EFL / BFL / 全長 / 像高の寸法線、処方表)、`vision_setup_drawing`(`vision_layout` → 側面図と上面図、視野の錐・WD・DOF の帯・照明 5 種)、`lens_element_drawing`(ISO 10110 の 3 分割の表、公差は `tolerance_analysis` から)、`drawing_svg` / `drawing_dxf`(stdlib だけの SVG と DXF R12)、`drawing_raster`(matplotlib 任意)、`svg_entities` / `dxf_entities`(読み戻し)。
- PoC `poc_optics_drawings`(収蔵番号 2026.242、53 門): 図のファイルから読み戻して採点 —— Cooke triplet 2 本の EFL が公表値と 7e-6 / 2e-5、面の座標が球面の sag の閉形式と 6e-7 mm、光線の折れ点が面の上に 5e-7 mm、主光線が `raytrace.chief_ray` と 5e-7 mm、テレセンの主光線の傾きが `telecentric.chief_ray_angle` と 3e-7°、設置図の視野の錐・WD・DOF・仰角が閉形式どおり、製作図の n_d / ν_d が BK7 相当の公開の硝材カタログ値どおり。ezdxf 1.4.4(別の venv)が 11 枚を監査エラー 0 で読み、座標・文字が一致。壊した図(sag の符号・光線のずれ・数字の書き換え・VERTEX の欠け)で門が赤になる。
- 能力ノート `docs/capabilities/optics-drawings.md`、op 要約 6 言語、`tests/test_optdraw.py`。

### Added — 工業用 OCT(octscan 13 op + PoC、実測は CC BY 4.0 の公開データ)
- `octscan`(`opsoptics` の新カテゴリ `oct`、13 op): `oct_design`(軸分解能 (2 ln 2/π) λ0²/Δλ・深さ範囲 λ0²/(4δλ)・roll-off の |sinc|×ガウス・ショット雑音律の SNR・横分解能と焦点深度)、`oct_dispersion_broadening`(√(1+σ⁴φ₂²) と補償係数 a2・a3)、`oct_interferogram` / `oct_bscan_simulate`(層の並び → 干渉スペクトル。場の和の |E|² なので相互相関・自己相関・DC が入る。分光器(λ 等間隔 / k 等間隔)と波長掃引、屈折率と分散は `materials`、空洞・点散乱体・ビームの横の広がりと焦点・点照明とライン照明)、`oct_from_spectra`(生のスペクトルの入口)、`oct_k_linearize`、`oct_dispersion_estimate`(鏡の位相 / 鋭さ最大)、`oct_dispersion_compensate`、`oct_ascan`(窓・DC 除去・直交の組で鏡像を分ける)、`oct_bscan`、`oct_layer_thickness`(群屈折率で物理厚。点像の幅の 1.4 倍より狭い・雑音に沈む・谷から立たない界面は拒否)、`oct_bscan_boundaries`(動的計画法で界面を辿る、表面からの相対の探索)、`oct_bscan_flatten`。
- PoC `poc_industrial_oct`(32 門、図 14 枚 + GIF): 公開の自動車塗装の生スペクトル(Liverpool Research Data Catalogue 126、CC BY 4.0、`data/oct_real/`)で透明層が論文の OCT と 1.5 µm・顕微鏡と 3.6 µm 以内、着色層は 4 枚中 3 枚が顕微鏡と 2.3 µm 以内(1 枚は 7.6 µm ずれて未解決)、白の見本の着色層の下は拒否、透明層の光学厚の深さに水平な自己相関の幽霊。★ファイルと論文の表の見本の対応は論文に無く、透明層の厚さで推定(色の名前が入れ替わって見える)。合成: 群屈折率で真値と 0.04 µm(位相屈折率なら 0.9〜1.9 % 厚い)、SNR が閉形式と 0.01 dB(λ 等間隔 + 3 次補間は補間で雑音が相関して +1 dB 甘く見える)、分散の広がりが閉形式と 0.5 % 以内で 3 通りの補償で戻る、鏡像の残りが tan(δ/2) と 0.1 dB、薄い層と散乱の限界、コートの厚さの地図と空洞・剥離。
- 能力ノート `docs/capabilities/industrial-oct.md`、op 要約 6 言語、展示(産業検査ウィング)・ViEW2026 の一覧、手書き件数 +13、COLLECTION_SIZES。

### Added — 照明の円錐と観察の NA(illumination に solid_angle 5 op + PoC)
- `illumdesign` に 5 op(`opsoptics` の `illumination`): `solid_angle_light`(各点に同じ光の円錐が届く遠方場の照明。半角・傾き・方位・放射輝度、`irradiance_map` / `defect_contrast` にも渡せる)、`solid_angle_boundaries`(見えない傾き |α − β|/2・暗くなる傾き (α + β)/2・平らな地の明るさ・感度・regime の閉形式)、`solid_angle_brightness`(傾きごとの明るさ: 2 つの球冠の交わりの閉形式と、レンズの瞳を射影立体角で重みづけた数値積分。狭い側の円錐で標本を取るので台地が分解できる。微小面の粗さ σ は閉形式をガウスで平均した決定的な格子積分)、`solid_angle_sweep`(α に対するコントラスト)、`solid_angle_render`(法線マップをその照明とテレセンで撮る、粗さの地図つき)。
- PoC `poc_illumination_cone_vs_na`(15 門、図 5 枚 + GIF): 閉形式と瞳の数値積分の差 0.002、打痕(最大傾き 0.25°)の画像のコントラストが閉形式と 1e-4、α = 0.5° と 7° で打痕が消える、ヘアラインの筋を消して傷を黒くする α の帯(3.5〜6.1°)、円錐を β 傾けて傾きの符号を読む、★うねり ±0.25° と粗さ σ で設計が効かなくなる。再利用できるライセンスの実画像(照明の立体角だけを変えた比較写真)は見つからず、実画像との突合は未了。
- RAG: 文献層のテーマ表(光学・照明・撮像系、外観欠陥の検出)と英訳の文脈に 5 op、評価問題集に日英 1 問ずつ。

### Added — 近赤外のハイパースペクトルで見た目が同じ異物を選別する(8 op + 帯域選択)
- `materials`: `material_nir_absorption`(樹脂・脂質・タンパク質・炭水化物・リグニンと、ナッツの仁・殻・木片の近赤外の吸収帯。中心は一次文献の実測、幅と強さは推定、水は表の n,k)/ `carbon_black_absorption`(Bond & Bergstrom 2006)/ `nir_model_info`。
- `spectralrad`: `ingaas_photodiode_qe`(直接遷移の吸収端 + Urbach の裾、標準 1.7 µm と拡張品)/ `kubelka_munk_reflectance`(Kubelka 1948 の閉形式)/ `spectral_reflectance_from_material`(粒径の散乱 + Saunderson の界面)/ `hyperspectral_band_weights` / `hyperspectral_capture`(と画像の `hyperspectral_capture_cube`)。`specops.spec_band_selection_fisher`(Fisher 比 + 前向き選択)。
- PoC `poc_hyperspectral_foreign_matter`(25 門、図 12 枚 + GIF): RGB の AUC 0.48 / 標準 InGaAs 1.0000、Fisher の 3 帯域で全 71 帯と同じ、濡れ・ランプのずれ・光子・黒い樹脂(2 wt %)・逆犯罪(ライブラリが知らないゆがみ 6 % で誤排出 14 %)。

### Fixed — 材料表の水の k
- RII の Hale & Querry の表は NIR を 0.2 µm おきにしか持たず、1.45 / 1.94 µm の吸収帯を 1/3 に潰していた。k だけ Segelstein 1981 に(Kou ら 1993 の実測と 10 % 以内)、n は Hale のまま。

### Added — クロマティック共焦点変位センサ(chromconf 6 op + PoC)
- `chromconf`(`opsoptics` の新カテゴリ `confocal`、6 op): `chromatic_confocal_probe`(レンズの処方と材料表の硝材の分散、硝材は n_d・V_d で指す `GLASS_*` → 波長ごとの焦点位置・NA・縦球面収差と、鏡で較正したピーク位置)、`confocal_axial_response`(鏡面 sinc²(u/2)・点 sinc⁴(u/4)、縦球面収差は瞳の数値積分)、`chromatic_confocal_spectrum`(面と層構成 → 戻りスペクトル、Fresnel・往復の透過・傾き・粗さ・光源・分光器・雑音)、`chromatic_confocal_peaks`(4 推定法、白色参照で光源のむらを補正)、`chromatic_confocal_readout`(高さと透明板の厚さ、NA の補正)、`chromatic_confocal_limits`(範囲・分解能・傾き・Sparrow の最小膜厚)。全部 _OP_BRIDGE_SKIP、探針(ledger_contracts)には既定の較正表と透明板のスペクトルを種に。
- PoC `poc_chromatic_confocal`: 高分散の重フリント(V_d 20.9)の非球面単レンズで 450〜700 nm の焦点が 1,191 µm。焦点は厚肉レンズの閉形式と 4e-12 µm、軸応答の幅は 0.443 λ/(1 − cos α)。★色球面収差(450 nm で −40 µm)が較正のピークを半分ずらす。★「鏡を動かす較正」はガウスの偏り(0.060 → 0.014 µm)を消すが放物線(ビンで振れる偏り)は消せない。★ホウケイ酸クラウン 500 µm の厚さは近軸の補正で −1.23 µm、NA の補正で −0.07 µm、n_d を使うと −2.18 µm。金は 509 nm 付近で 0.15 µm 遠く読める(反射率の傾き / 応答の曲率の閉形式が予言)。
- 実画像の段(`FULLSEYE_CCF_REAL_DIR`、図は同梱しない): Qin ほか, Sensors 24(20):6649 (2024, CC BY 4.0) の図 6(b) から標準溝の深さ 66.095 µm(基準 66.14 µm と −0.045 µm、論文の当てはめと −0.149 µm、図の 1 画素 0.33 µm)、図 3(a) の生の分光画像は列ごとのピークで段差 4.0 画素(µm の換算は図に無い)。パラメータごとの出典と「模型」の区別の表を `chromconf` の docstring に。
- 能力ノート `docs/capabilities/chromatic-confocal-sensor.md`、op 要約 6 言語、展示(wing_metrology)。

### Added — 分光反射率による薄膜の膜厚測定(filmoptics 5 op + PoC、公開の実測データで採点)
- `filmoptics`(`opsoptics` の新カテゴリ `film`、5 op): `multilayer_reflectance`(特性行列 = 転送行列。斜入射・s/p・対物の NA の角度平均・共形な粗さ、R/T/A を pairs で)、`film_color`(膜厚 → 干渉色、D65 か任意の照明)、`film_thickness_fft`(縞の周期 → 膜厚、分散補正、下限の閉形式 2/Δx)、`film_thickness_fit`(転送行列の非線形最小二乗、局所解の候補を全部)、`film_thickness_map`(分光・RGB の画素ごとの膜厚と候補の数、明るさ未校正の照合も)。膜も基板も材料表の鍵(知らない鍵・範囲外・負の膜厚は ValueError)。
- PoC `poc_thin_film_reflectometry`(37 門、図 12 + GIF)。★主役は公開の実測データ(CC BY 4.0、`data/thin_film_real/` に抜き出しと出典・改変の表示): Schwarz ら 2024(doi:10.1002/adom.202402502、Zenodo 13753754)の顕微分光で SiO₂ 92.9 nm(基準 98.5 nm と −5.7 %、NA 0.5 で −2.7 %)、裸の Si は材料表と 0.4 %、実物の顕微鏡写真から画素ごとに中央値 87.4 nm。Sánchez-Arriaga ら 2023(doi:10.3390/s23115326)の標準 476.3 nm は 2 % 以内、198.7 nm は +6.6 %。合成の章のスピンコート欠陥は文献表(Knápek ら 2020 doi:10.47011/13.2.1、Birnie、レジスト販売元の応用ノート、Shepherd ら 2024 JFM ほか)に量を結びつけ、無いものは模型と明記。
- `tools/gen_thin_film_real.py`(原本 → 小さな表、regen の除外表に理由つき)、能力ノート `thin-film-reflectometry`、op 要約 6 言語、探針の種。

### Added — ピクセルシフト撮像(pixelshift 6 op + PoC)
- `pixelshift`(`opsoptics` の新カテゴリ `pixelshift`、6 op): `pixel_shift_pattern`(公称のシフト列 + アクチュエータの誤差)、`pixel_shift_capture`(画素の開口の箱で厳密に積分、Bayer か白黒、枚ごとのシーンで動く被写体)、`pixel_shift_merge`(公称のシフトで格子へ、補間なし、埋められないシフト列は拒否、動き検出で 1 枚のデモザイクに差し戻し)、`pixel_shift_motion_mask`、`false_color_metric`、`pixel_shift_resolution_budget`(sinc × 回折 MTF、Q = λN/p)。
- PoC `poc_pixel_shift`(28 門、図 10 枚 + GIF): 1 画素 4 枚で偽色 0(定義上)、半画素で折り返しの山が f₀ に戻る、★MTF50 は 1 枚とシフトで同じ、レンズ律速(Q* = 1.47 で得が尽きる)、シフト誤差の閉形式、動く被写体の分かれ目(0.25 px/枚 は 4 枚が勝ち、0.5 px/枚 から逆転)、√N と動きの裏返し。★drizzle の `shifts` はセンサのシフトと符号が逆(門で固定)。
- 能力ノート `docs/capabilities/pixel-shift-imaging.md`、op 要約 6 言語。
### Added — TDI ラインスキャンとラインスキャン用レンズ(linescan 6 op + PoC)
- `linescan`(`opsoptics` の新カテゴリ `linescan`、6 op): `tdi_snr`(EMVA 1288 の式 21 を段数倍、電荷加算 / デジタル加算)、`tdi_sync_mtf`(同期ずれ N·ε とヨー N·sin θ の |sinc|)、`linescan_acquire`(反射率の地図を搬送して撮る: 速度誤差・ヨー・蛇行・エンコーダ同期・列ごとのレンズ・EMVA 1288 の雑音・画素の開口)、`lens_field_profile`(有限距離の処方を光線追跡し、像高ごとの照度を cos⁴ × 瞳 × 歪曲に厳密に分解、サジタル / タンジェンシャルの MTF)、`linescan_lens_columns`、`linescan_lens_example`(同じ三枚玉を 57 mm の像円用 f 90 と 2/3 型用 f 35 に最適化した模型)。
- PoC `poc_tdi_linescan`(19 門、図 10 枚): SNR が式 21 と 1.2 % 以内(デジタル加算は ×8.09 = √64、電荷加算は ×26.9)、欠陥の検出 1 段 0/3 → 64 段 3/3、同期ずれの MTF が |sinc(f N ε)| と 45 条件で 0.0035、エンコーダ同期で速度のうねりが消えヨーは消えない、C マウントの流用は像高 19.7 mm から光が届かず、シェーディング補正で照度は揃うが MTF と CNR は戻らない。
- 能力ノート `docs/capabilities/tdi-linescan-and-lens.md`、op 要約 6 言語、手書き件数 +6。
### Added — 位相計測デフレクトメトリ(deflectometry 6 op + PoC)
- `deflectometry`(`opsspecular` の新カテゴリ `deflectometry`、6 op): `deflectometry_rig`(装置の幾何の表。手で動かしたベクトルは拒否)/ `deflectometry_screen_pattern` / `deflectometry_render`(高さ場 → 縞の鏡像。拡散成分・鏡面ローブの散乱・カバーガラスの裏面反射・開口積分のピント・雑音と量子化)/ `deflectometry_phase_to_slope`(画面の絶対位相 2 枚 → 面の格子上の法線マップ、`match3d.normal_from_reflection`)/ `slope_to_curvature`(傾きを 1 回微分して平均・ガウス曲率、積分しない)/ `deflectometry_sensitivity`(撮る前の閉形式: σ_u/(2d)、sin θ / d、ピントのぼけ)。
- PoC `poc_phase_measuring_deflectometry`(22 門、図 13 枚 + GIF): 塗装パネルの深さ 3 µm / 1 µm の凹みは写真の信号が 8 bit の 1 段の 0.17 倍なのに曲率マップで SNR 110 / 57、積分した深さは真値と 0.5 % 以内。位相雑音は閉形式と 1.00 倍、傾きの雑音は双線形の読み直しの 0.67 倍。壊れ方: 0.3 mm 浮かせると Δz sin θ / d の傾きと半径 388 m の椀(凹みは 0.7 %)、画面の距離 2 % の誤りで深さ −2.3 %、拡散 0.9 で次数が飛ぶ、カバーガラスの裏面は凹みのくさびで逆向きに曲がり傾きの感度が閉形式 0.246(凹みが 1/4 に見える)、画面にピントで凹みが 0.52 倍。
- ★内訳を追って直したもの: 閉形式の位相雑音が実測の 1/1.12 だった → 面にピントの画面側のぼけ(円板の MTF 0.89)を振幅に入れ忘れていた。画面にピントでも縞が 0.59 倍に落ちた → 面側のぼけを画像の畳み込みで近似していたのをやめ、開口積分に。画面の距離の誤りで深さが 7.5 % 深く出た → 距離の誤りは面全体を半径 41 m の椀に見せるので、深さは局所の 2 次形状を外して測る。
- 能力ノート `docs/capabilities/phase-measuring-deflectometry.md`、op 要約 6 言語、門 `tests/test_deflectometry.py`(30 件)。
### Added — テレセントリックレンズと寸法計測(telecentric 7 op + PoC)
- `telecentric`(`opsoptics` の新カテゴリ `telecentric`、7 op): `telecentric_lens`(同じ単レンズの絞りの位置だけを変えた通常 / 物体側 / 両側テレセン、`stop_shift_mm` でテレセン度を崩す)、`chief_ray_angle`(光線を入射瞳でなく絞りへ Newton 法で狙う —— 入射瞳が無限遠の物体側テレセンでは `raytrace.chief_ray` が止まっていた)、`magnification_vs_depth`、`telecentricity_error`、`defocus_spot_vs_depth`、`vignetting_vs_field`、`lens_equivalent_pinhole`(`render3d` のピンホールを入射瞳に)。
- PoC `poc_telecentric_metrology`(24 門、図 6 枚 + GIF): 倍率の変化は閉形式 L/(L − Δz) と 7e-5、FA レンズ f = 25 mm は +5 mm で +6.9 %、テレセンは −0.013 %。描いた画像から測ったピン上面の径と穴の底の見える割合を閉形式と突き合わせる。★単レンズの瞳の球面収差でテレセン度 0.05° が残り、Newton の閉形式は視野の端で 11.8 % 外れ、視野の 50 % 点は近軸より 0.8 mm 手前。OSS の optiland と主光線の像の高さが 9e-8 mm(手元にあれば門、無ければ記録を印字)。
- 能力ノート `docs/capabilities/telecentric-metrology.md`、op 要約 6 言語、手書き件数 +7、COLLECTION_SIZES。
### Added — モアレで位置合わせ(moirealign 8 op + PoC)
- `moirealign`(`opsoptics` の新カテゴリ `moire_align`、8 op): `moire_magnification`(縞の周期・拡大率・捕捉範囲。周期は `printpath.halftone_moire_period` を呼んで照合)/ `moire_talbot_gap`(近接ギャップの Talbot 効果、`optics.angular_spectrum_propagate`)/ `moire_overlay_image`(単一・差動・4 象限のマークの像、ぼけと画素の積分は閉形式)/ `moire_phase`(ロックイン = 既知の周波数での最小二乗、または Takeda の FFT 法 → `complexops.phase_unwrap`)/ `moire_phase_to_shift`(次数は `fringe.absolute_phase`)/ `moire_differential_shift` / `moire_mark_read` / `moire_phase_crlb`。
- ★拡大率はどちらの格子が動くかで違う: ウェハが動けば M = p_m/|Δp|、マスクが動けば p_w/|Δp|(PoC で 50.000 / 51.000 を像から測り返す)。
- PoC `poc_moire_alignment`(32 門、図 7 枚 + GIF 1 本): 1 nm の階段を誤差 RMS 0.08 nm、Monte-Carlo と位相の下限が比 1.00、差動で流れ 300 nm と照明の傾きを 0.03 nm 以内に消す、カメラの倍率 2 % の誤りが読みに入らない、折り返しと次数の決定、Talbot の反転で読みが半周期跳ぶ。★比べ手(相互相関 + 放物線)との差 91 倍の大半は放物線の偏りで、偶然の誤差だけなら 2.5 倍(内訳を門に)。
- 能力ノート `docs/capabilities/moire-alignment.md`、op 要約 6 言語、手書き件数 +8。
### Fixed — psf_from_opd の波長の上書き・瞳の幅の数え方・PSF の窓
- `lensimage.psf_from_opd(wavelength_um=…)`(と `raytrace.opd_samples` / `ray_bundle` / `ray_fan` / `chief_ray` / `spot_stats` の波長の上書き): 屈折は指定の波長で計算するのに、光線の狙い(入射瞳・射出瞳)と PSF の標本間隔(F 値)は系の波長のままだった → 新しい `raytrace._para_at` で指定の波長の近軸量を使う(撮像面は系のまま)。上書きの結果は、その波長で組み直した系と一致する(差 0、旧版は PSF の頂点の 2 %、絞りが 2 面目の系では PSF の大きさ自体が違った)。`psf_field_grid` の `fno` / `rms_spot_mm` も指定の波長で計算する。
- `psf_from_opd` の自動の瞳格子: 位相の条件(0.4 波/標本)だけで決めていたので、PSF の窓が幾何的なぼけの 1.25 倍しかなく、エネルギーの 1〜2 % が窓の内側に折り返していた → 窓 ≥ ぼけの直径の 2 倍も満たし、下限を 64 → 128 に上げた(瞳の縁の階段の誤差)。3 倍細かい瞳との全変動距離は 1.2〜2.7 % → 0.5〜0.8 %。f/4 の単レンズの自動格子は 194 → 310(Strehl は 0.0106 のまま)。
- `opd_samples` の格子は瞳径を n−1 セルで数え、`optics.pupil_psf` は n セルで数える → 両方の docstring に約束を明記(`pupil_psf` に `opd_samples` の地図を渡すときは `f_number = N·(n−1)/n`)。
- 門 tests/test_psf_wavelength_and_window.py: 上書き = 組み直し(絞り 2 か所 × 軸上・軸外)、2 経路の RMS 半径の比 = 1 ± 1e-3(補正なしは n/(n−1))、自動格子と 3 倍細かい格子の TV < 1 %(旧規則は > 1 % で落ちることも確かめる)。発見は非公開の「収差を奥行き手がかりに」の PoC。

### Fixed — 有限物体の像面が無限遠の焦点に置かれていた + defocus_blur のぼけが 2 倍広かった
- `raytrace.trace_rays`(と OPD・波面・スポット・色収差の全経路): 最後の面が t=None・image_mm 未指定のとき、像面を bfl(無限遠の物体の焦点)に置いていた → 近軸の像距離(paraxial_trace の image_mm、無限遠なら bfl と同じ)。N-BK7 の単レンズ・物体 700 mm で像は 51.39 mm なのに 47.71 mm に置かれ、W20 が −18 波の偽のぼけ(chromatic_shift の軸上色収差も 7.7 % ずれていた)。
- `optscene.defocus_blur`: 錯乱円(直径 D の一様な円板)を σ = D/2 のガウスで近似していた → 各軸の標準偏差は D/4。
- `examples/poc_focus_stacking.py`: 旧版は「F 5.6」と書きながら 2 倍広いぼけ = 実質 F 2.8 で計算していた。ぼけを直すと F 5.6 では被写界深度が倍になり奥行き(テクスチャ有の RMS)が 0.47 → 0.91 mm に崩れる → 絞りを効いていた値 F 2.8 に揃えて明記(数値は旧版と同じ)。
- 門: tests/test_raytrace.py(像面 = 近軸の共役、有限と無限遠の Z20 の差 < 2 波)、tests/test_optscene.py(点像の 2 次モーメント = D/4 を 5 % 以内)。発見は非公開の「収差を奥行き手がかりに」の PoC。
### Added — 光ファイバとライトガイド(fiberoptics 7 op + PoC)
- `fiberoptics`(`opsoptics` の新カテゴリ `fiber`、7 op): `material_group_index` / `material_gvd`(材料表のガラスの群屈折率と材料分散)、`fiber_numerical_aperture` / `fiber_v_number`、`fiber_lp_modes`(弱導波の LP_lm の特性方程式を区間ごとに二分法で、縮退込みのモード数)、`fiber_mode_field_diameter`(重なり最大のガウス + Marcuse + 2 次モーメント)、`fiber_bundle_coupling`(ライトガイドの効率)。
- PoC `poc_fiber_light_guide`(17 門、図 6 枚): 遮断 = Bessel の零点、V²/2、Rudolph–Neumann、Marcuse、溶融石英の零分散 1272.8 nm、ITU-T G.652 の MFD の範囲。★LP0m は遮断の直上で束縛が指数関数的に弱く、遮断の 0.05 以内は数えない(限界を docstring と門に明記)。
- 能力ノート `docs/capabilities/fiber-and-light-guide.md`、op 要約 6 言語、手書き件数 +7。

### Fixed — lens_system が知らない面の鍵を拒否 + 透過率に追加の吸収(ドープ)を足す口
- `raytrace.lens_system`: 知らない面の鍵(例 "sag_map")を黙って捨て、6 要素以上のタプル面を zip が黙って切っていた → ValueError(受ける鍵を名指し)。出力の面を戻す `with_wavelength` の経路(n_value / dn)はそのまま通る。
- `materials.material_transmittance(..., extra_absorption=pairs)`: 材料の表に無い吸収(λ nm, α 1/cm)を足す。ドープした Si は `silicon_free_carrier_absorption` の出力をそのまま渡す(1e19 cm⁻³ の 775 µm は 1.3 µm で ×0.27)。範囲の足りない曲線・負の α は ValueError。
- 発見は非公開の研磨 PoC(研磨後の面を sag_map で渡すと黙って捨てられた)と Si 光弾性 PoC(ドープの吸収を自前で書き直していた)。

### Fixed — 材料表の見直し: Ge と SiC を結晶の表に、2 つの出典の継ぎ目を混ぜる
- ★`materials_data.py`: Ge は Amotchkina(e-beam 蒸着の膜に近い値、n(0.6 µm) 3.07・n(10 µm) 3.96)を結晶の Burnett に継いでいた → Nunley(結晶、0.19〜2.48 µm)+ Burnett。SiC は 6H の Singh とスパッタ膜の Larruquert(n が 0.7 高い)を継いでいた → Wang の 4H 常光線(0.40〜5 µm)。どちらも継ぎ目で n が 0.044 / 0.66 跳び、別の物質を 1 本につないでいた。
- `materials._nk`: 2 つの n の出典が重なる所で、前の出典の範囲の最後の 3 % を線形に混ぜる(Si の 1.45 µm で +0.0018 の段差 = 隣の 1 nm 刻みの 18 倍 → 混ぜた後は 2 倍)。区間の内側は各一次文献の値のまま。
- 門 tests/test_materials.py: 独立の結晶の表(Ge: Li 293 K、SiC: Singh / Wang の 6H、Si: Li 293 K)と 0.005 以内、継ぎ目の生の差 < 0.01、混ぜた後の段差が隣の 3 倍以内。PoC の第二実装 optiland の Ge の点を Nunley で引き直し(4.250 / 0.0252、5e-10 で一致)。
- 発見は非公開の Si 光弾性の PoC(Si の n の継ぎ目)と、その追跡で読んだ別の一次文献。

### Fixed — 薄膜の反射が金属の基板・膜の分散・偏光を受ける(焼き色・陽極酸化のプリセットが基板を誘電体扱いしていた)
- `matappear.thin_film_reflectance`: n_film / n_sub が実数だけだった(複素数は TypeError)。複素数 n + ik(k ≥ 0)・材料名(共通の材料表、例 "TI" / "AL")・波長ごとの配列(膜の分散)を受け、`polarization="unpolarized" | "s" | "p"`。複素の Snell と Fresnel、位相は e^{2iβ} —— 実数の入力では旧式と 1e-15 で同じ。`thin_film_rgb` も材料名を通す。
- ★`opassist` のプリセット「焼き色(チタン 90 nm)」は基板 n_sub = 2.6、「陽極酸化(150 nm)」は n_sub = 1.5 の**誘電体**で、反射率が 0.15〜0.19(Ti の n,k なら 0.35〜0.61)と黙って別の色になっていた → 基板を "TI" / "AL" に。
- 門 tests/test_thin_film_absorbing.py: 第二実装の特性行列法(s/p、Ti 基板・吸収膜)と 1e-12、膜厚 0 = 金属の Fresnel、半波長膜は消える、厚い吸収膜 = その表面の反射、旧式との一致。発見は非公開の薄膜の PoC。

### Fixed — Zernike の当てはめ(fit_zernike の面積の重み、wavefront_from_opd は瞳の標本で直接)
- `raytrace.wavefront_from_opd`: 瞳の標本を画像に焼いて `fit_zernike` で読み直していたので、瞳の半径(32 を 31.5)と瞳の外の 0 で係数が歪んでいた(合成 Z20 1 + Z40 0.5 が 0.903 / 0.427、回転対称な単レンズに Z(4,4) = −0.063 波、RMS が直接の値より 10 % 低い)。標本の上で直接最小二乗する(`match3d._fit_zernike_points`)→ 1e-9 で戻り、Z(4,4) は −7e-6、RMS の比は +1.4 %。
- `match3d.fit_zernike`: 極座標の格子を重みなしで解いていたので中心が過大に効き、打ち切った高次が低次へ漏れた(Z80 + 0.3 Z20 を n_max=4 で Z40 = 0.39)。ρ を Gauss–Legendre の節・重み ρ dρ にした → Z20 0.304、Z40 0.006。瞳の外が 0 の絵の既定の漏れも 0.098 → 0.021。
- `examples/poc_zernike_aberrations.py` の第 3 章(op の手順の写し・門 2 本・説明)を新しい実測に書き直した。見つけたのは非公開の研磨の PoC(公開側へは修正と一般化した門だけを持ち込む)。

### Added — Si ウェハ越しの近赤外透過検査(spectralrad 9 op + PoC)
- `spectralrad`(`opsoptics` の新カテゴリ `spectral`、9 op): 光源(`blackbody_spectrum` / `cie_illuminant_a` / `led_spectrum`)、フィルタ(`bandpass_spectrum`)、センサ(`silicon_photodiode_qe`、材料表の Si の n,k から)、演算(`energy_to_photons` / `spectral_product` / `spectral_integral` / `spectral_stats`)。曲線は材料と同じ pairs(λ nm, 値)、範囲の足りない曲線の積は ValueError。
- PoC `poc_nir_silicon_transmission`(20 門、図 4 枚 + GIF): 最良の LED はウェハ厚で動く(50 µm → 935 nm、775 µm → 1065 nm)、定番 1050 nm は薄いダイで 1/3.4、1200 nm は Si センサで 1/28、集める深さ 3→50 µm で 16 倍、焦点は t(1 − 1/n) = 557 µm。
- 能力ノート `docs/capabilities/spectral-radiometry-chain.md`、op 要約の 6 言語、手書き件数 +9。

### Changed — 材料表の第 2 段: レンズ・鏡・観察対象が同じ表を引く + W / Pt の表を差し替え
- `raytrace.glass_catalog` / `refractive_index` / `lens_system`: 手元の 20 種に加えて `materials` の透過材 63 種(他社硝材・結晶・樹脂・水)を名前で引く(表の範囲外は ValueError、金属・半導体・膜はレンズの媒質として拒否)。一覧は 20 種が先頭のまま。
- `glassmirror.metal_optical_constants` / `metal_mirror_rgb` に `source="materials"`(10 金属の実測の数表、`MEASURED_METALS`)、`optscene.scene_material` に `metal_source`。既定は従来の 5 点の粗い表のまま(既存の図と値は不変)。
- ★`materials_data.py`: W を Werner 2009(REELS 逆算)→ Weaver、Pt を Werner 2009 → Tselin 2024 に差し替え。550 nm の反射率が 0.84 / 0.93 と別の測定から外れていた。`tests/test_materials.py` が独立の表と突き合わせる。
- PoC `poc_material_optical_library` に第 6 章(8 門、計 46 門)と図 4 枚(色収差・粗い表と実測・2 つの表の色見本・選定の誤り)。

### Added — 材料の光学物性ライブラリ(materials 16 op + PoC)

- **新 op 16 本** `materials.py`(`opsoptics` の新カテゴリ `matprop`)。**1 材料 = 1 レコード**で硝材 46 種(4 つの公開カタログ、Sellmeier 2 / べき級数の分散式、n_d・V_d・密度・熱膨張・dn/dT の式 A)、結晶と IR 材 12、半導体 6(Si は Green 2008 の n,k と Salzberg の IR Sellmeier)、膜 4、金属 10(n,k の表)、水、プラスチック 4 の 83 種。数値は refractiveindex.info database(CC0 1.0)の一次文献だけで、`tools/gen_material_tables.py --rii <database dir>` が `materials_data.py` を生成する(`--check` で drift 検査。メーカーの .agf は同梱しない)。op は材料を名前(別名可)かレコードで受け、波長曲線はすべて `pairs`(λ [nm], 値)で返す: `material_table` / `material_record` / `material_optical_constants`(n・k・α・ε・垂直反射率と出典)/ `material_dispersion` / `material_extinction` / `material_absorption` / `material_transmittance`(平行平板、多重反射込み)/ `material_reflectance`(Fresnel、角度・偏光)/ `abbe_number` / `glass_map` / `thermo_optic_coefficient`(式 A の dn/dT と Δn、基準温度は 20 ℃ / 25 ℃)/ `plate_focus_shift`(t(1 − 1/n) と縦球面収差 ∝ NA²)/ `silicon_free_carrier_absorption`(Schroder 1978 の λ² 則)/ `material_from_sellmeier` / `material_from_curves` / `read_glass_catalog_agf`(.agf 形式の分散式 1〜13、IT 行から k)。区間外は外挿せず ValueError、k の表が無い区間は `k_source = None`。門は `tests/test_materials.py`(硝材 46 種の公表値 1e-4 / 0.3、Green 2008・Johnson & Christy・Malitson の点、9 本の分散式の恒等、閉形式、.agf の 13 式)。16 本とも `_OP_BRIDGE_SKIP`(引数だけで表と曲線を返す側)。
- **PoC `poc_material_optical_library`**(収蔵は `tools/gen_exhibit_numbers.py` が発行): 5 章(Abbe 図 67 材料と第二実装 optiland 0.6.3 の 23 点 / Si の NIR 窓・透過率・自由キャリア・平板の焦点ずれ / 鏡の材料 10 種の反射率と色 / 硝子とプラスチックの分散と dn/dT / .agf の取り込み)。ユーザーの硝材カタログは `FULLSEYE_GLASS_DIR` に置けば同名硝材を照合。図 12 枚 + 表 2 + GIF 1 本。能力ノート `docs/capabilities/material-optical-property-library.md`。
- **修正** `optscene.sensor_catalog`: 絞りの引数 `maker` をループの中で上書きしていたので、無引数でも最初の 1 社に絞られ 38 中 19 しか返らなかった(回帰 `tests/test_optscene.py`)。

### Added — 重力波望遠鏡の擬似シミュレーション(cavityoptics 5 op + gwsearch 7 op + PoC)

- **新 op 12 本**。光学側 `cavityoptics.py`(`opsoptics` の新カテゴリ `cavity`): `fabry_perot_response`(鏡の透過率と長さから FSR・フィネス・線幅(asin 形で厳密)・極・循環光量・蓄積時間。aLIGO の公表設計値でフィネス 445.5・極 42.1 Hz)、`cavity_strain_transfer`(単極 × 往復伝搬の sinc、極で 1/√2・FSR で零)、`michelson_dc_readout`(暗縞からのオフセットの光量・傾き・散射雑音限界、φ₀ → 0 で (1/2L)√(ħcλ/πP))、`pdh_error_signal`(Pound-Drever-Hall、反対称・共振で零・傾きは Black 2001 式 15 に 1 % 以内)、`quantum_noise_budget`(Kimble ら 2001 の通常干渉計。恒等式 散射 × 輻射圧 = SQL⁴/4、総和 ≥ SQL で等号は K = 1)。信号側 `gwsearch.py`(`ops1d` の新カテゴリ `matched`): `psd_welch`(片側 PSD、白色雑音で 2σ²/fs、median 平均も)、`whiten_by_psd`(色つきガウス雑音を分散 1 の平らな雑音へ)、`chirp_newtonian`(0PN のインスパイラル、f_ISCO で止める)、`chirp_mass_from_track`(f^{−8/3} の直線からチャープ質量と合体時刻、上がらない軌跡は None)、`matched_filter_snr`(⟨d|h⟩/σ を位相で最大化、折り返し領域は 0、端の taper)、`optimal_snr`、`coincidence_delay`(副標本の到達時間差)。門は `tests/test_cavityoptics.py`(21)と `tests/test_gwsearch.py`(32)。12 本とも `_OP_BRIDGE_SKIP`(引数だけで描く側、または入口が時系列 + PSD)。
- **PoC `poc_gw_detector_pseudo_simulation`**(収蔵は `tools/gen_exhibit_numbers.py` が発行): 4 章(腕共振器 / 量子雑音の予算と第二実装 gwinc 0.6.2(比 0.96〜1.12)/ GW150914 の実データ(PRL 図 1 と相関 0.959 / 0.935、NR 波形の整合フィルタで SNR 19.0 / 13.1、L1 が 7.1 ms 先)/ 1/f² 雑音の中の既知波形)。実データは `FULLSEYE_GWOSC_DATA` に置けば走り(sha256 固定)、無ければ「未配置」と明示。図 6 枚 + GIF 1 本。能力ノート `docs/capabilities/gw-interferometer-quantum-noise-and-matched-filter.md`。
- **探針の修正** `tools/ledger_gaps.py`: 効かないノブの判定の絶対許容差 1e-12 は、出力が 1e-21 の桁(重力波のひずみ)だとどのノブも「変化なし」にしていた → 出力の最大絶対値が 1 より小さいときはその大きさで許容差を縮める。これで `finish_shade.patchiness` / `finish_shade.strength` / `gcc_delay.rate` の 3 本が「効く」と判定され、`docs/LEDGER_GAP_DEBT.json` から落ちた(台帳は縮むしかない)。

### Added — 縞に近づくハエの眼 + フィボナッチ複眼(flyvision に 6 op + PoC)

- **新 op 6 本**(`flyvision` 台帳、新カテゴリ `alias` / `trajectory`): `fly_view_plane_texture`(正面の周期面を六角個眼格子 + ガウス受容角で解析的に積分、画像を再標本化しない。門: 中心個眼の振幅 = c μ exp(−π²Δρ²(D/P)²/4ln2)、方位 θ の角周波数 = D/(P cos²θ)、1e-9)、`sampling_alias_distance`(周期 P が格子ピッチ Δφ で折り返す距離 P cos²θ/(√3 Δφ)(六角)/ (2Δφ)(正方)の閉形式 —— 検査カメラの作動距離の設計規則)、`fly_expansion_readout`(眼全体の流れの放射当てはめと発散から τ。真の平面流れは τ を 1e-9 で、縦縞のアパーチャ効果は厳密に 2τ)、`traj_tau_dot`(実測 3-D 軌跡の距離・接近速度・τ・τ̇、Lee 1976 の等速 −1 / 等減速 −0.5 を 1e-9)、`fly_vogel_lattice`(同じ個眼数・同じ平均最近傍角のフィボナッチ(Vogel 螺旋)の眼。六角の近傍を要る op は拒否)、`lattice_moire_peak`(非一様 DFT のピーク/背景中央値 = モアレの尖り)。門は `tests/test_fly_zebra_ops.py`(30)。`tools/chain_fuzz.py` に種 5、`api.py` に import。
- **PoC `poc_zebra_stripes_fly_eye`**: シマウマの縞は複眼の距離感を本当に狂わせるのか、複眼がフィボナッチの並びならもっと優秀か。5 章(ナイキスト距離と MTF / HR の符号反転 / τ の読み出しと 2τ の恒等式 / 六角・Vogel・ジッタ六角の比較と中心窩 / How ら 2020 の Dryad 軌跡との照合段(配置すれば走る))。GIF 2 本(反転の輪、縞の上の τ̂)。予算 `FULLSEYE_POC_BUDGET=reduced|full` で門は同じ。Dettlaff 2026(arXiv:2605.17049、査読前)は比較対象として明記。能力ノート `docs/capabilities/compound-eye-aliasing-and-ttc.md`。

### Added — Si ウェハ PL のキャリア拡散(`pl_diffusion_psf` / `pl_image_simulate` / `pl_groove_visibility` + 多段 PoC)

- **新 op 3 本**(`generative` 台帳の `pl` カテゴリ、実装 `plsim.py`): `pl_diffusion_psf` はキャリア拡散の PSF(2 次元のグリーン関数 K₀(r/L)/2πL²、総和 1)を画像で返す。`pl_image_simulate` は励起の場と再結合の場から定常拡散方程式 (1 + k)u − L²Δu = g を Neumann 境界で厳密に解き、光学 PSF と雑音を任意で掛けて PL 像を作る。`pl_groove_visibility` は溝の幅・拡散長・雑音から、影の溝(1 − e^{−w/2L})と沈みの溝(Donolato 型 SL/(SL+2D))のコントラスト・CNR・見える境界 L* を閉形式で返す(`table`)。閉形式の門(総和 1 / 半質量半径 ∝ L / 一様は厳密に一様 / 格子の閉形式と 1e-10)は `tests/test_plsim.py`。入出力は既存の `image2d` / `table`(新しい型語彙は作らない)。
- **PoC `poc_si_wafer_pl_defect_visibility`**: PL 像で細い溝が見えなくなる理由を、閉形式の真値と公開実データ(Si ウェハのレーザー溝、HF 処理後の時間変化、CC BY 4.0、DOI 10.5281/zenodo.19603335)で切り分ける多段 PoC。予想「拡散長が長い良質なウェハほど隠れる」は影の溝にだけ当てはまり、沈みの溝は逆に深く広くなる。実データは生画像から論文図を再現(ヒストグラム L1 0、線走査 RMS ≤ 1.1 %)したうえで数え、HF 直後ほど溝が深く広い(沈み型)ことを示す。埋め込み POD(`pod_hitmiss_fit`)で a90/95。実データ段は `FULLSEYE_SI_PL_DATA` があるときだけ走り、repo にデータは同梱しない(CI は合成のみ)。能力ノート `docs/capabilities/pl-carrier-diffusion-visibility.md`。

### Added — SEM ウェハ欠陥の縁効果(`sem_render` + 多段 PoC)

- **新 op `sem_render`**(`generative` 台帳の `sem` カテゴリ): 高さ場から走査電子顕微鏡像を物理モデルで描く —— 二次電子の縁効果(放出 ∝ sec θ)+ ガウシアンのビーム PSF + ポアソンのショット雑音 + 緩い帯電。3 本の閉形式の真値(平面で一様 / 斜面で平面比 = sec θ / 段差の明るい縁の幅 = PSF 幅)を `tests/test_semsim.py` が確かめる。入出力は既存の `image2d`(新しい型語彙は作らない)。作った像は真値つきの合成入力として他の PoC にも使える。
- **PoC `poc_sem_wafer_defect_edge_bias`**: SEM の明るい縁が寸法をどれだけ太らせるかを、真値つきの合成と公開実データ(Carinthia-S, CC BY 4.0, DOI 10.5281/zenodo.16895427)で測る多段 PoC。合成では Dice は高いのに面積が系統的に太り(比 1.09〜1.70、ΔA ≈ 周囲長 × PSF 幅)、既知の PSF 幅で引くと偏りが消える(0.261 → 0.008)。埋め込み POD で a90/95 を出す。実データでは専門家マスクの規約(勾配の峰がマスク境界の内 ≈ −1.3 px = 明るい縁を含む)、クラス別 Dice / 面積比、欠陥が背景より暗い(合成と極性が逆)ことを正直に印字する。実データ段は `FULLSEYE_CARINTHIA_DATA` があるときだけ走り、repo にデータは同梱しない(CI は合成のみ、図なし既定で 60 秒未満)。

### Changed (behaviour) — 空の入力の扱い(方針 A)

**PyPI の利用者にとって振る舞いの変更。** 型付き台帳の op に、第 1 引数が空(0 要素の配列・空の
list / dict・空文字列)のものを渡したときの扱いを 1 つに揃えた。

- **271 op が `ValueError` で拒否する**ようになった。メッセージは `"<op>: <引数> is empty — …"` で、
  何が空かを名指しする。内訳: これまで**黙って値を返していた** 168 op(空の配列・形の崩れた配列・
  既定値の結果などを返していた)と、**生の例外**で落ちていた 103 op(`KeyError` 75・torch の
  `RuntimeError` 23・空のパスでの `FileNotFoundError` 5)。それぞれの docstring に
  「空の入力(``引数`` が 0 要素)は ValueError」と書いた。
  `signal_features` の「空の信号はゼロ」もこの拒否に変わった。
  空でない入力での結果は変わらない。空を渡していたコードは、呼ぶ前に空かどうかを見て分岐すること。
- **45 op は空を受けて空を返す**(拒否しない)。空が値の範囲の内側で、空を返すのが正しい答えの
  op だけ: 点群の間引き・外れ値除去・拡張(10)、点群の分割(4)と変位場(3)、点の無いスキャンの距離画像(2)、点の無いフレームの占有格子と深度画像(`occupancy_grid`・`render_point_depth`、2: 出力の形は別の引数が決める)、funct_1d(11、HALCON と
  同じ)、連結成分(2)、駐停車・追越し禁止の区間と合法な停車区間・技能試験の採点(4)、ほか 7
  (`measure_text`・`vda5050_check`・`tile_stream`・`knn_graph`・`building_prisms`・
  `swarm_render_overhead`・`cplx_rational_field`)。どれも docstring に
  「空の入力(``引数`` …)は空を返す(理由: …)」と理由つきで書いた。
- 門: `tests/test_ledger_contracts.py` が、空の入力に**どちらの文も無いまま値を返す** op
  (`silent_on_empty`)、生の例外(`raw_*`)、「空を返す」と書いて例外を出す op
  (`accept_promise_broken`)を新規の違反として落とす。台帳 `docs/LEDGER_GAP_DEBT.json` の
  空入力の負債は 0 本。

### 追加 — EMVA 1288 の残りの式(Linear)と Release 4.0 General、カメラの中の前処理が数を動かす量

- `sensorchar`(Linear)に 9 op: `emva_highpass`(8.1 節の高域フィルタ / 付録 C.5 の旧版)・`emva_spectrogram`(式 70〜72)・
  `emva_total_snr`(式 68・69)・`emva_exposure_for_snr`(式 25)・`emva_photon_exposure`(式 3・4)・`emva_bspline_regression`
  (General 式 44〜49)・`emva_ptc_linearity_check`(式 51)・`emva_noise_whiteness` / `emva_filter_distortion`(前提 3 の検査と線形な
  前処理の閉形式。**規格の数ではない**と docstring に明記)。`emva_spatial_nonuniformity` に `highpass=`(既定 None で従来どおり)、
  `emva_defect_pixels` の返りに式 78〜81 の升の積算ヒストグラム(追加の鍵だけ、既存の鍵は不変)。
- 新モジュール `sensorgeneral`(台帳 `opsoptics` の新カテゴリ)に 3 op: `emva_general_sensitivity` / `emva_general_nonuniformity` /
  `emva_general_relative_qe`。線形でないカメラを特性曲線の B-スプラインの傾きで入力へ戻して測り、η と K は「測れない」と報告する。
- 本文の食い違い 5 か所(General 式 49 の符号・式 48 の 1/Δ・Linear 式 86/87 の 0.92/0.64・式 51 の平均と和・General 式 74 の
  光子数の比の向き)は導き直した式で実装し、門で確かめた。ISO 24942 は本文を読んでいないので「= ISO 24942」の記述を消した。
- 門 `tests/test_sensorchar_r4.py`(23 件)・`tests/test_sensorgeneral.py`(8 件)。例 `examples/poc_emva1288_sensor.py` に
  8.1 節・8.6 節・式 51・式 3/4/25/69 の節を足し、続編 `examples/poc_emva1288_in_camera_processing.py`(前処理 6 つで η が
  0 / +83 / −53 / +87 / 0 / +156 %、閉形式の予測と 3 % 以内、General は圧伸を取り戻すが雑音除去の嘘は消さない)。合成センサ。

### 追加 — パルスエコー超音波と走査型音響顕微鏡(ハイブリッド接合のボイドを位相で見つける)

- 新モジュール `ultrasound.py`(numpy + scipy のみ)と台帳 `opsacoustics` の新カテゴリ `ultrasonic` に 7 op:
  `acoustic_material_table`(密度・縦波音速・Z・α0 f^n を値ごとの出典と確かめた印つきで)/ `acoustic_layer_stack`(結合液・層・
  半無限の基板。確かめていない材料は `allow_unverified=True` が要る)/ `acoustic_interface_coefficients`(界面の R・T・エネルギー保存・
  反転の印)/ `pulse_echo_ascan`(垂直入射・縦波の層の伝達行列、水の往復の伝搬と減衰、広帯域パルスの RF)/ `sam_cscan`(接合面の
  ラベルの地図を周波数ごとのガウスの横 PSF でぼかし、ゲートを掛けて振幅・位相・同相・1 点の符号の像)/ `echo_phase_polarity`
  (表面エコーに対する位相で同相・反転・直交に分ける)/ `sam_frequency_tradeoff`(横分解能と水の減衰の取引の最適周波数の閉形式、
  表面エコーの時間の下限、臨界角の F# の下限)。これまで超音波の op は無かった。新しい型の語は作らない(積層・A スキャン・C スキャンは
  印つきの table、地図は既存の labels2d)。アレイのビームフォーマは足していない(単一素子の集束探触子)。
- 門 `tests/test_ultrasound.py`(70 件、約 10 秒)。材料定数の値ではなく関係に掛けた: エネルギー保存 1e-14 と符号の反転が Z の下がる
  界面だけ、伝達行列 = 下からの Airy の再帰 = 時間領域の経路の和 = 光学の薄膜の式(1e-12)、λ/2 と λ/4 の層、2 つの厚さの裏面エコーで
  減衰の指数を ±0.02、点の像の幅が f に −1・F# に +1 の傾きで狭帯域の閉形式と 2 % 以内、振幅が等しく位相が逆のボイドとパッド、
  閉形式の最適周波数 = 数値 = 総当たり、拒否 30 通り。壊して確かめた 7 通りがそれぞれ落ちる。
- 例 `examples/poc_sam_hybrid_bonding_voids.py`: Si 100 µm の下の接合面(SiO2 と Cu パッド)に直径 5〜24 µm のボイド。振幅の像では
  12 個中 8 個が良品の明るさに隠れ、位相の像では 16 µm 以上がすべて反転と読まれて良品は 26,724 画素中 1 画素。従来の「1 点の符号」は
  無傷の Cu パッドで周波数により 5 回転ぶ。POD の a90/95 は位相を使う検出で 12.4 µm、振幅だけで 16.6 µm(150 MHz、合成)。
  範囲は 1-D 平面波・縦波・ガウスの横 PSF。モード変換・屈折の収差・粗さ・kissing bond は無く、Si の減衰は確かめた値が無いので 0。
- 材料定数は公開の資料から(水と空気は Wikipedia の表、Si は Ioffe NSM の C11/ρ、溶融石英と Cu は弾性定数から計算、水の減衰は
  Szabo 2004 のべき乗則)。会社・製品の値は使っていない。

### 追加 — 大域光輸送(凹みの相互反射と、縞投影・ToF の位相の誤差)

- 新モジュール `lighttransport.py`(numpy のみ)と台帳 `opsoptics` の新カテゴリ `light_transport` に 11 op:
  `groove_profile`(凹んだ断面をパッチに。V 溝・円弧の樋・フィレット・任意の凹の折れ線、平らな床も)/ `form_factors_2d`
  (Hottel の crossed-strings 則の形態係数)/ `transport_matrix_radiosity`(Lambert のラジオシティの輸送行列、反射回数の打ち切りも)/
  `high_frequency_patterns`(点灯率 α の縞・市松・位相シフトの正弦の組)/ `render_transport`(パターン → 輸送行列 → カメラ画像)/
  `separate_direct_global`(Nayar ら 2006 の L_max / L_min。α・黒レベル b・補のパターン)/ `fringe_multipath_phase_error`
  (直接と大域のフェーザ和の位相と最悪値 asin(r))/ `predict_fringe_phase_error`(輸送行列から画素ごとの位相と高さの誤差)/
  `micro_phase_decode`(狭い帯域の高周波の縞を 2 周波のうなりで接続)/ `tof_multipath_phase`(ToF の多経路フェーザ和)/
  `tof_transport_depth`(反射ごとの遅れを入れた複素ラジオシティ)。これまで縞も dToF も直接光だけで、`gi_render` の相互反射は
  Mitsuba が要り、分離も誤差予測も無かった。新しい型の語は作らない(断面と輸送行列は印つきの table、縞と ToF は 1 カテゴリ)。
- 門 `tests/test_lighttransport.py`(127 件、約 3 秒): V 溝の形態係数の閉形式 1 − sin(θ/2) と 5e-15、核の数値積分と 1.2e-14、
  相反性・開口を含めた行和 = 1・エネルギー収支。Neumann 級数の収束と打ち切り誤差の上界。分離は輸送行列の真値に対して周期
  128 → 8 px で直接 12.1 → 1.35 %(単調)、4 px で 53 %(解像度の床)。描いた縞を `fringe.wrapped_phase` で復号した位相の誤差 =
  フェーザ和の予測(1e-12)。白い 90° の V 溝の高さ誤差は縞 1 本で RMS 73 µm、マイクロ位相シフトで座標の誤差 178 分の 1。
  ToF は時間領域の 4 位相相関と 1e-9、反射 1 回の複素ラジオシティ = 経路を 1 本ずつ数えた和。壊して確かめた 8 通りがすべて落ちる。
  Nayar ら 2006(§3.3・§4)と Gupta & Nayar 2012(式 (5)–(12)・§3)は本文を読んだ。F + 2 枚の同時解法と Gushov–Solodkin は実装していない。
- 例 `examples/poc_interreflection_fringe_error.py`: 白い Lambert の溝 3 本。大域光は凹みの中だけが光り、縞 1 本の高さ誤差
  RMS 282 / 579 / 183 µm を予測と実測で重ね(差 1e-15 rad)、マイクロ位相シフトで 0.76 / 1.97 / 0.02 µm。部屋の隅の ToF は最大 24 cm 遠く見える。
  範囲は Lambert・2-D(押し出し形状)・溝に平行な縞。鏡面の相互反射は扱っていない。

### 追加 — 偏光からの形状復元(黒光沢・透明部品の法線と高さ)

- 新モジュール `sfpolar.py`(numpy + scipy のみ)と台帳 `opsoptics` の新カテゴリ `shape_from_polarization` に 8 op:
  `sfp_dolp_model`(天頂角 → DoLP。鏡面 = Fresnel 反射、拡散 = Fresnel 透過)/ `dolp_to_zenith`(DoLP → 天頂角の解の集合。
  鏡面は Brewster を挟んで 2 解)/ `aolp_to_azimuth`(AoLP → 方位の 2 候補、拡散と鏡面で 90° ずれ)/ `sfp_render`(法線場 →
  4 方位の偏光画像、鏡面と拡散の Stokes の和)/ `sfp_normals`(偏光画像 → 画素ごとの法線の**候補の集合**、鏡面 4 本・拡散 2 本)/
  `sfp_disambiguate`(凸 + Brewster の稜線、または粗い深度・法線で 1 本を選ぶ)/ `sfp_estimate_index`(屈折率の当てはめ)/
  `sfp_height`(鏡像拡張した Frankot–Chellappa)。これまで偏光は分解(Stokes・DoLP)までで、形状復元は `polar_cam` の順方向デモだけだった。
  新しい型の語は作らない: 候補の集合は印つきの table(dict)で返し、印の無い table は `sfp_disambiguate` が拒む。
- 門 `tests/test_sfpolar.py`(107 件、約 4 秒): 閉形式を `glassmirror.fresnel_dielectric` の s / p 反射率(別の式)と 1e-12、
  Brewster で DoLP = 1(4 ulp)、拡散は単調で最大 (n²−1)/(n²+1)。`optics.mueller_element` / `mueller_apply` の Mueller 行列の経路で
  描いた球・円柱を逆算すると候補の集合は真値を 1e-9° で含み、解消後は拡散 1e-9°・鏡面 最大 0.092°(Brewster の稜線の離散の頂上)。
  楕円体を 5 つの角度で回しても同じ、偏光子の座標を回しても候補は 1e-9 で同じ。屈折率の推定は雑音なしで 1e-8、雑音 1 % で 4e-4。
  壊れる所: 屈折率の誤り(鏡面 n 1.4 で平均 1.36°、拡散 4.41°)、拡散 30 % の混入(平均 11.2°)、雑音の誤差は Brewster の輪と頂点に集まる。
  壊して確かめた: 鏡面の AoLP のずれ・拡散の分子・鏡面の分母・Brewster の判定・稜線の傾きの符号・鏡像拡張 —— 各門が落ちる。
  ★Atkinson & Hancock(2006)の閉形式と Miyazaki ら(2003)の Brewster 分割は原論文の本文を読めていない。式は Fresnel から自分で導いて照合した。
- 例 `examples/poc_shape_from_polarization.py`: 黒光沢のドームとガラスのレンズを生のモザイク 1 枚から。法線の誤差の中央値 0.53° / 1.09°、
  照度差ステレオは同じドームで 26.4°(50 倍)。較正球で屈折率 1.5691(真値 1.57)。

### 追加 — コヒーレント結像とレーザースペックル(光切断・三角測量の誤差の床)

- 新モジュール `coherent.py`(numpy + scipy のみ)と台帳 `opsoptics` の新カテゴリ `coherent` に 6 op:
  `coherent_image`(振幅 + 位相の物体を円形瞳 = コヒーレント伝達関数に通した強度)/ `speckle_field`
  (粗面のランダム位相 → 瞳 → |E|²、有限の粗さ・偏光 2 本・独立 N 枚の和・画素の積分)/
  `speckle_statistics`(コントラスト・指数 / ガンマ分布への KS・自己相関の半値全幅)/
  `laser_line_coherent`(光切断の光条をスペックル込みで描く: 波長・観察開口・三角測量角・高さ)/
  `triangulation_speckle_limit`(`δz = C·λ/(2π sin u sin θ)`、Dorsch–Häusler–Herrmann 1994)/
  `speckle_reduction`(`1/√(N·pol)` と、画素の積分の Goodman の定義式の数値積分)。
  これまで `lensimage` はインコヒーレント結像だけで、`optscene.light_spec` の `coherent=True` を使う経路が無かった。
- 門 `tests/test_coherent.py`: 位相格子の 0 次だけで `J0(a)²`・0 と ±1 で `J0²+4J1²sin²`(1e-12)、
  Goodman の指数分布(C = 0.993)とガンマ分布(C·√M = 0.990〜1.003)、有限の粗さの非円形の閉形式(2.4 % 以内、
  円形の Rice の式は 22〜46 % 外れる)、粒径の傾き −0.997 と Airy² の自己相関、画素の積分(1.2 % 以内、
  `πρc²C² → 1`)、光条中心の標準偏差の指数(λ: +1.046、sin θ: −1.005)。Dorsch の式は原論文の本文を
  読めていない(抄録のみ)ので、門は指数だけで立て、比例定数(実測 / 式 = 0.84〜0.91)は開示する。
- 例 `examples/poc_laser_line_speckle_floor.py`(溶接ビード PoC の続編): 加法雑音で 8.6 倍勝っていた 3 点当てはめが
  スペックルでは輝度最大の画素と同じ誤差に落ち、重心の 2 倍悪い。静止した部品は 100 枚平均しても誤差が下がらず
  (0.98 倍)、部品を動かすと 1/√N(0.099 倍)。画素を 4 倍にしても重心は 1.6e-13 µm しか動かない。

### 追加 — 検出確率(POD、MIL-HDBK-1823A)

- 新モジュール `pod.py`(numpy + scipy のみ)と台帳 `opsspc` の新カテゴリ `pod` に 5 op:
  `pod_ahat_fit`(左右の打ち切りつき â vs a 回帰、Tobit 型の最尤)/ `pod_from_ahat`(POD(a)・a50・
  a90・デルタ法の a90/95)/ `pod_hitmiss_fit`(logit / probit / cloglog の 2 値 GLM、Wald と尤度比の
  a90/95)/ `pod_false_call`(誤検出確率: 経験値・二項の片側上限 PFP50/90/95・正規の裾)/
  `pod_decision_tradeoff`(判定閾値と a90/95・誤検出の取引表)。入出力は既存の table / signal。
- 傾きが負か標準誤差の z 倍に届かないとき、全部検出・全部見落とし・完全分離は `ValueError`
  (偽の曲線を返さない)。a90/95 が試した最大の大きさを超えたら `a90_95_beyond_data` の旗。
- 門 `tests/test_pod.py`: 閉形式(1e-12)・打ち切り無しで `np.polyfit` に一致(1e-10)・別の
  パラメータ化と別の最小化による第 2 実装(最大差 6.6e-08)・1823A の誤検出確率の表(最大差 7.2e-05)・
  被覆率(n=1000 で 0.943、n=60 で 0.892 = 小標本では楽観側であることも門にした)。
- 例 `examples/poc_pod_lighting.py`: 照明の物理モデルで描いた傷で、リング仰角 70° の a90/95 は
  8.9 µm、ドーム 27.1 µm、設計の式の解像度の限界 202 µm。当てた a90 の傷を描き直して検出率 0.9 を確認。

### 変更

- 型付き台帳の全 op(2,130 本)に契約の門(例外・非有限・宣言の型・決定性)。既存の違反は
  `docs/LEDGER_CONTRACT_DEBT.json` に固定し、254 → 88 op まで直した。
- `write_wav` は None ではなく書いたパスを返す(`write_3mf` と同じ)。
- 台帳経由の `read_wav` / `read_audio` は信号だけを返す(宣言 `signal` どおり)。`dsp.read_wav` の直呼びは `(x, rate)` のまま。
- `chebyshev_eval_nd` は `coeffs` の無い table を ValueError で拒否する(生の KeyError だった)。
- `covers_sensor` の生の TypeError を ValueError に。
- 空の入力で生の ZeroDivisionError / IndexError を出していた 20 op(`vol_fft_*`・`integrate_normals`・`mesh_to_points`・`fbp_volume` など)は、何が空かを名指しする ValueError で拒否する。
- docstring の無かった公開関数 23 本(`pose_compose`・`quat_*`・`find_op` など)に説明を書いた。`find_op.__doc__` は
  判定が docstring より前にあって None だった。
- 門を 3 つ足した: 台帳・n 入力・公開関数の説明の有無、空入力の拒否(docstring が約束した op)、効かないノブ。

## 0.6.0 — 2026-10-11

### 破壊的変更(Breaking)

**op は 1 本も消えていない**(OP_INDEX 3,078 → 3,083、増分 5 = residue 族(台帳 2,125 → 2,130)、
消失 0、既存 3,078 本の in/out の sort・分類・tier・モジュール・halcon・requires の変化 0。v0.5.0 の索引と機械で突き合わせた)。
minor を上げるのは、0.5.0 の利用者のコードが**例外で止まる**変更(処理列の実行前の型検査・入力検査の fail-closed 化・ルートのモジュール名)と、
**同じ呼び方で返る型・スケールが変わる**変更を含むため
(CONTRIBUTING の Versioning:「`apply()` / `run_pipeline()` の意味が変わる」「返り値の型・数値のスケールが変わる」
「公開のルートモジュールが `py-modules` から外れる」「fail-soft → fail-closed」はどれも minor)。

| 項目 | 分類 | 根拠(Versioning のどの行か) |
|---|---|---|
| `run_pipeline` / `FullseyeEngine` / `FullseyeGraph` が型の合わない処理列を**実行前に** ValueError で拒否(`on_error` に依らない)。段ごとのノブも `apply` と同じ規則(非有限は拒否、0..1 の外は切り詰めて記録)。`diagnose_stages` の型不一致は `"error"`、`FullseyeGraph.run()` は `validate()` の error で何も走らせない | minor | `run_pipeline()` の意味が変わる + fail-soft → fail-closed(0.5.0 では `[gaussian, vol_gaussian]` が例外も記録も無く「成功」していた) |
| ルートのモジュール `comm` → `fullseye_comm` | minor | 公開のルートモジュールが `py-modules` から外れる(PyPI の `comm` と衝突し、Jupyter 環境で `import fullseye` が落ちていた) |
| `tb_angular_spectrum_propagate` / `tb_cx_apply_transfer_function` / `tb_fmcw_window_apply` が複素を返す | minor | 返り値の型が変わる(宣言した `cimage` / `beatcube` に反し、実部だけの float64 を返していた) |
| `dsp.point_spectrum(extent=E)` が `[0, E]` の外の事象を ValueError | minor | fail-soft → fail-closed(binned は黙って捨て、direct は記録に無い山を立てていた) |
| `imgmetrics.data_range_of` の符号付き整数の幅を `iinfo.max - iinfo.min` に(int8 は 255、int16 は 65535) | minor | 数値のスケールが変わる(PSNR が skimage と 6.02 dB ずれていた。符号なしは不変) |
| `tb_normals_to_egi` を計数から割合([0, 1]、和 1)に | minor | 数値のスケールが変わる(image を名乗りながら最大 48 の計数を返していた) |
| 橋のノブの写像: `img_to_monogenic` の波長 `3 + 12·a` px、`tb_local_std` の窓 3..17、`tb_fit_spline_curve` の k 1..5 | minor | ノブの数値のスケールが変わる(a=0.5 の既定は据え置き。0.5.0 では端の値が定義域の外で必ず拒否されていた) |
| `filters_flow.apply_bandpass` は形の違うマスクを ValueError(`dc="corner"` の既定は 0.5.0 と同じ) | minor | fail-soft → fail-closed(broadcast で黙って計算していた) |
| `hx_dist_rect2_points` が最小面積外接矩形の辺までの平均距離を返す | minor | 返り値の意味が変わる(名前に反し、重心からの平均距離を返していた) |
| FScript の `to_gray` / `rgb1_to_gray` の値域を dtype から、長い尾の registry op は [0, 1] に写して `apply` で | minor | 数値のスケールが変わる(uint8 のカラーで mean_gray ≈ 126 だったのが [0, 1] の値に) |
| 入力検査で新たに ValueError になる経路(下の「呼び方が変わる(詳細)」の一覧、約 20 箇所) | minor | fail-soft → fail-closed(どれも 0.5.0 では例外なしにもっともらしく誤った値を返していた) |
| `evis_rl_perceive` / `g1_real_sensors` の `xml` の既定を `None`(環境変数か並んだ checkout から解決) | minor | 既定の引数が変わる(0.5.0 の既定は配布物に無い手元の絶対パス) |
| 数値の誤りの直し(光学・3-D・天体・PIV・SPC・鑑識・読み書き・数学) | patch | 直し(誤った値を返していた経路を正しくする。同じ呼び方で数値は変わる —— 下の「直し」) |
| 新しい op 族 residue(5 op)、正準名 88 の追加(旧名はそのまま)、意味で引く検索 `search_ops` | patch | 新しい op と族・別名の追加 |
| MCP サーバの頑健化(壊れた要求で死なない・ハンドル id に sort を含める) | patch | 壊れていた経路を動くようにする直し(ハンドル id は不透明な値) |
| ヘルプ本文の訳・ヒンディー語・検証報告の入口・ViEW2026 の案内ページ | patch | 新しい文書と訳 |

移行の要点:

- 処理列の型が合わない所には変換の op を挟む(例: `image` → `region` は `threshold`)。0.5.0 で「成功」していた列は、実は後段が誤った型を受けていた。
  `on_error="fallback"` でも型の不一致は止まる(呼び出し側の誤りとして扱う)。
- `import comm` / `from comm import ...` → `import fullseye_comm`。利用者の入口 `fullseye.open_channel` / `fullseye.capabilities()` は不変。
- 複素を返すようになった 3 op の後段が実数を期待するなら `np.abs` / `.real` を明示する。
- `point_spectrum` には `extent` の範囲に入る座標(原点を引いた相対座標)を渡す。
- int8 / int16 の PSNR を 0.5.0 と比べるときは 6.02 dB の差を見込む(0.6.0 の値が skimage と一致する)。
- `tb_normals_to_egi` の計数が要るなら割合に点数を掛ける。
- `apply_bandpass` に中央規約のマスク(`hx_gen_*`)を渡すときは `dc="center"`。マスクは画像と同じ形に。
- `evis_rl_perceive` / `g1_real_sensors` は `MS_HUMAN_700_DIR` / `MUJOCO_MENAGERIE` を設定するか `xml=` を明示する。

### 呼び方が変わる(詳細)

- ★**型の合わない処理列を実行前に拒否する**(`api.run_pipeline` / `engine.FullseyeEngine` / `graphengine.FullseyeGraph`)。
  `_prepare_pipeline` が何も走らせる前に全段の op 解決・型連鎖(`identity` などの `"any"` は受けた型を保つ)・段ごとのノブを検査し、
  型の不一致は段番号と両方の型を名指しして ValueError。`engine.run_stepwise` と `FullseyeGraph.run` は `run_pipeline` / `fullseye.apply` と同じ段実行を通る
  (uint8 の /255 と guard を飛ばしていた)。`FullseyeGraph.run()` に `on_error` 引数、`to_python()` は `fullseye.apply` を出す。
  門 = tests/test_review_fixes_app_2026_10_11.py(直す前の木で 25 件赤。最初の op を spy に差し替えて「1 段も走っていない」まで確かめる)。
- ★**ルートのモジュール `comm` を `fullseye_comm` に改名**。wheel はルートのモジュールを site-packages の直下に置くので、Jupyter / ipykernel が入れる PyPI の `comm` に負けて
  `import fullseye` が ImportError で落ちた(0.5.0 + `pip install comm` の使い捨て venv で再現)。配布するトップレベル名が stdlib・既知の衝突名・他の配布物と被ったら落ちる門
  (tests/test_example_names_do_not_shadow.py)。
- 入力検査で新たに ValueError(どれも 0.5.0 では例外なしにもっともらしく誤った値を返していた):
  `dsp.point_spectrum` の範囲外の事象 / `apply_bandpass` の形の違うマスク / `estimate_point_normals` の 2 点・k < 3 /
  `ransac_sphere` の同一平面の点 / `mirror_plane_from_pairs` の決まらない配置 / `mathops.wave_membrane_mode` の規約外 / `ifs_similarity_dimension` の縮小しない写像 /
  `music_doa` / `esprit_doa` の spacing ≤ 0 / `kalman_smooth` の ±inf / `conngraph.graph_layer_propagate` の和 ≤ 0 の受け手 /
  `optscene` の諸元ビルダ(NaN の方位角・負の読み出し雑音・非正の波長と寸法)/ `prism_min_deviation_deg` の屈折率 < 1 / `thin_film_reflectance` の範囲外の cos θ(clip していた)/
  `aperture_photometry` の画像外の中心 / `spc.gum_expanded` の NaN 自由度 / `backends_measure1d` の 0..255 の float 画像 / `imgforensics` の complex・文字列 /
  `jsonio` の complex・欠けた鍵(KeyError → ValueError)/ `motionio` の時刻列が決まらない表 / XYZ の小数点カンマと区切りの混在。

### 直し

- **光学**: PSF の画素積分を重なり按分に(偶数倍ピッチで 1/4 画素ずれていた)、`diffraction_blur` の σ = 0.42·λN(22 % 太かった)、
  `slab_transmittance` の多重反射を偏光ごとに(60° で 0.836 → 0.848)、奇数次の微分フィルタのナイキストのビン。
- **3-D**: 原点から遠い座標(UTM・LiDAR の絶対座標)で壊れていた ICP point-to-plane / GICP・球の当てはめ 4 本・PnP / DLT を中心化して解く
  (オフセット 1e3 で回転誤差 23°、1e6 で半径が 7e5 ずれていた)、ジンバルロック・純並進の dual quaternion・`pose_average` の符号・acos の床、
  `m3c2_distance(max_depth=None)` を無制限の円筒に、`hough_sphere_3d` / `hough_plane_3d` の境界 voxel の偏り、`hausdorff_distance` の入口検査。
- **天体・断層・PIV・SPC・鑑識**: MAD = 0 の床(整数 DN で宇宙線が平均に入っていた)、非正方の Radon、PIV の再格子化を真の最近傍に、
  MT 法の平坦な特徴量(mm と µm で MD が 1.73 と 1732)、libjpeg と同じ量子化表(34 品質でずれていた)。
- **読み書き**: 符号付き整数の [0, 1] 写像、LAS の色深度、PLY の `end_header`・"solid" で始まる binary STL、`xlsxio` のサムネイル、`gcode_read` の G28 と始点未定の G91。
- **数学・グラフ・応用**: 反例で再現した 31 件(円形膜の固有振動数の取りこぼし、重心補間のアンダーフロー、冪零グラフの半径、`geodesic_heat` の非連結成分、
  `tacsim` の窓の中心、`segcompare` の 1 voxel ずれ、`pxrd.azimuthal_integrate` の σ の補正 ほか)と、門の強化で台帳に残した 9 件
  (`tb_cx_apply_transfer_function` の 32×32 固定、temporal 帯域に DFT ビンが無い、空入力の 0/0 ほか 16 op)、`compose_funct_1d` の整数あふれ。
- **MCP サーバ**: 壊れた要求(配列の params・Content-Length 無し・Infinity)で落ちず -32602 / -32700 / -32603 を返す、素通し op の型を保つ、
  ハンドルの id に sort を含める、`fullseye_find_ops` の種別検査。
- **FScript**: registry op を facade 経由で(uint8 の /255・別名の解決・例外を `FScriptError` に)。
- **op 検索**: 自分の名前で引いた op が先頭に来なかった 38 件、別名の先頭が `apply` の走らせる op と食い違っていた 37 件。
- **ヘルプの原文**: 測定方向・窓の話の取り違え・途中で切れた要約 24 本・docstring の数値を実装に(回折ぼけ σ、プリズム d 線 38.6°)。
- 門を噛むようにした: guard 越しの「例外なし・有限」、空でも通る表明、`or True`、母数の黙った縮小。並列実行で順序次第になる漏れ 3 つ。
  手書きの op 数・ノート数を索引と照合する門(tests/test_hand_written_counts.py)。

### 追加

- ★**中国剰余定理の op 族 residue**(新モジュール `residue` 5 op、台帳 `opsresidue`、PoC `poc_residue_crt`):
  `residue_integer_crt` / `residue_crt` / `residue_fault_locate` / `crt_displacement` / `harmonic_rotation`。
  1 周期の折り返しで決まらない角度と変位を、周期の違う位相を束ねて決める。真値は総当たりと解析的に描いた部品。
- **正準名 88**(`opnames.py`): 紛らわしい旧名に正準名を足す(例 `image_fft_lowpass` / `signal_lowpass`、`region_fill_holes` / `depth_fill_holes` / `mesh_fill_holes`)。
  旧名はすべてそのまま、`ops.REGISTRY` の登録順は 1 つも動かさない。
- **意味で引く検索**: `fullseye.search_ops` / `fullseye-rag search` / MCP `fullseye_find_ops`(ja / en / zh / tw / ko / de / hi の要約・名前・別名・型を BM25 で照合し、
  索引 `fullseye/data/OP_SEARCH.json` を wheel に同梱)。同じ言語の中の言い換え表(弱い重み 0.6)。
- **実機・実データでの検証報告の入口**(データは非公開のままで可)。issue form `.github/ISSUE_TEMPLATE/real_validation_report.yml`、手順と昇格規則
  `docs/VALIDATION_CONTRIBUTING.md`(+ `.en.md`)、記録台帳 `docs/validation_reports.json`。`tools/gen_maturity.py` が台帳を読み、規則を満たした外部報告に限って
  `validated-hardware` / `validated-public-real-data` を出す(空の台帳では能力行は変わらない)。手元データから集計値だけを出す `python -m fullseye.validation_kit`(第 1 弾 `blob-count`)。
- `graphinv` の入れ替えに `swaps_accepted`、`fit_zernike` に `center` / `radius`(省略可、既定は従来どおり)、`apply_bandpass` に `dc`。

### 文書・訳

- ★**ヒンディー語(hi)を 7 つ目の言語に**: Studio の文言・ヘルプの枠・op 要約 3,089・検索(デーヴァナーガリーの語切り・日常語 → 英語の術語)、
  入口の文書 4 本(GETTING_STARTED / INSTALL / AI_RAG_GUIDE / STUDIO_GUIDE)。術語は英語のまま、文はヒンディー語。
- **ヘルプ本文(要約の後の詳細説明)の訳**: 対訳表 `docs/i18n/op_rest.json` に en / zh / tw / ko / de / hi の 6 言語で計 1,701 op(残りは drive 族 446)。
  要約は 5 言語とも 100 %(運転族 694 と残り 427 を訳した)。
- **ViEW2026 の案内ページ**(論文の QR の行き先、https://furuse.work/view2026/ と 6 言語): 見どころ 29・シリーズ 5・ぜんぶ見る 222。
  正本 `docs/view2026/exhibits.json` から `tools/gen_view2026_pages.py` が 7 ページを生成(訳の欠け・図の実在・数の並びを書く前に検査)。
- PoC の図 178 本を今の描画で作り直し、説明文の数字を実行ログに合わせた。ヘルプの表示崩れを全言語で直した。

## 0.5.0 — 2026-10-06

### 破壊的変更(Breaking)

**op は 1 本も消えていない**(OP_INDEX 3,057 → 3,078、増分 21 = roverslip 15・cuttouch 3・doseunif 3(台帳 2,104 → 2,125)、
消失 0、既存 3,057 本の in/out の sort・分類・モジュールの変化 0。v0.4.0 の索引と機械で突き合わせた)。
minor を上げるのは、0.4.0 の利用者のコードが**例外で止まる**変更 2 つと、**同じ呼び方で数値が変わる**変更 4 つを含むため
(CONTRIBUTING の Versioning:「名前が消える」「既存の数値が変わる」「fail-soft → fail-closed」はどれも minor)。

| 項目 | 分類 | 根拠(Versioning のどの行か) |
|---|---|---|
| `acoustics.gcc_delay` の PHAT は `band` 必須 | minor | fail-soft → fail-closed(band 無しの PHAT が ValueError) |
| `contours_xld2.gen_contour_nurbs_xld` / `gen_nurbs_interp` の削除 | minor | 公開名の削除(0.4.0 で非推奨・予告済み、op ではない) |
| `pegtactile` のねじりを部分滑りで | minor | 既定の数値が変わる(`torsion`、0.4.0 の値は `torsion_model="no_slip"`) |
| `tactorque.torque_decompose` の `Mz` を部分滑りで | minor | 既定の数値が変わる + `a` だけ渡すと ValueError(fail-closed) |
| `filters_freq.phase_correlation_fft` の既定を Hann + 半分の白色化に | minor | 既定の数値が変わる(0.4.0 は `window=None, whitening=1.0`) |
| `match3d.match_phase_3d` の既定を Tukey + \|R\|^0.25 に | minor | 既定の数値が変わる(0.4.0 は `window=None, whitening=1.0`) |
| 新モジュール roverslip / cuttouch / doseunif(21 op) | patch | 新しい op と族 |
| motor bottleneck PoC の図の経路の直し | patch | 壊れていた経路を動くようにする直し |

移行の要点:

- `gcc_delay(..., weight="phat")` には信号の帯域 `band=(lo, hi)` を渡す。全帯域と分かっていれば `band=(0.0, rate / 2)`(0.4.0 と同じ数値)、分からなければ `weight="none"`。
- `gen_contour_nurbs_xld` / `gen_nurbs_interp` → 重みつきの NURBS は `mathgeometry.nurbs_curve` / `nurbs_circle`、点を通す補間は `scipy.interpolate.splprep(s=0)`。
- 0.4.0 の数値に戻すには: `pad_tactile_read(..., torsion_model="no_slip")`、`torque_decompose(..., torsion_model="no_slip")`(平頭の押し込み子はこちらが正しい)、
  `phase_correlation_fft(..., window=None, whitening=1.0)`、`match_phase_3d(..., window=None, whitening=1.0)`。
- `torque_decompose` に `a` を渡すなら `P`・`mu` も渡す(部分滑りの補正に要る)。

### 呼び方が変わる(詳細)

- ★**`acoustics.gcc_delay` は `weight="phat"`(既定)のとき `band` が必須**(`band=None` なら ValueError)。
  PHAT は相互スペクトルの全ビンを同じ重みに白色化するので、帯域の限られた信号では信号の無いビン(雑音・漏れ・丸め)が信号と同じ重みで相関に入り、ピークが外れる。
  実測(低域 0〜0.04 cycles/標本の信号、雑音 0.3、遅れ ±40 標本を 20 本): 信号の帯域を渡した PHAT 20 / 20、全帯域の PHAT 3 / 20、素の相関(`weight="none"`)20 / 20。
  0.4.0 の既定(band 無しの PHAT)は、この外れを例外も警告も無く返していた。メッセージに理由と渡し方を書いた。
  **移行**: 信号の占める帯域を `band=(lo, hi)`(`rate` と同じ単位、`rate=1.0` なら cycles/標本で 0〜0.5)で渡す。信号が全帯域を占めると分かっているなら
  `band=(0.0, rate / 2)` を明示する(0.4.0 の全帯域 PHAT と同じ数値)。帯域が分からなければ `weight="none"`。`"none"` / `"roth"` / `"scot"` では `band` は任意のまま。
  呼び出し元: `examples/acoustic_condition_monitoring.py`(白色雑音なので全帯域を明示、数値は不変)、chain_fuzz の引数の作り手(`typed_catalog`、`band=(0.0, 0.5)`)。
  `poc_leak_localization` は自前の GCC で gcc_delay を呼ばないので影響なし。門: test_acoustics に 3 本(band 無しの PHAT は ValueError、帯域ありで低域 20 / 20 と全帯域 3 / 20、`none` / `roth` / `scot` は band 無しで呼べる)。
- **削除: `contours_xld2.gen_contour_nurbs_xld` / `gen_nurbs_interp`**(0.4.0 で非推奨・「0.5.0 で削除」と予告済み)と、使い手が 0 になった下請け `_interp_bspline_contour`。
  名前に反して NURBS ではなく、重みを持たず全点を通る補間 B スプライン(`splprep(s=0)`)だった。OP_INDEX の op ではない(op の消失は 0)。
  **移行**: 重みつきの本物の NURBS は `mathgeometry.nurbs_curve`(`fs.nurbs_curve`)、円は `nurbs_circle`。点を通す補間が要るなら `scipy.interpolate.splprep(s=0)` を直接。
  HALCON 名の facade 表から 2 行を外し、`halcon_stubs` の 2 本を `covered: false` に(HALCON の 2 本は重みと節点を取る本物の NURBS で、消した関数は当たっていなかった)。
  HALCON 対応は 984 → **982 / 2313(42.5 %、率は不変)**、XLD 章 88 → 86 / 97。`docs/HALCON_COVERAGE.md` を作り直し、概観記事(ja / en)の手書きの 984 を 982 に。
  門: 「名前がもう無く移行先は在る」(test_hidden_function_defects の parametrize に 3 本、test_mathgeometry)、facade 表と stubs が消した関数を指さないこと。

### 既定の数値が変わる(詳細)

- ★**`pegtactile` のパッドのねじりを部分滑りで合成し、部分滑りで読む**(`pad_tactile_read` / `pad_tactile_frame` / `pad_marker_displacement` に `torsion_model`、既定 `"partial_slip"`)。
  Hertz 接触のねじりのトラクションは縁で発散するので、どんな小さなねじりでも縁から滑る。0.4.0 の読み手は無滑り(Reissner–Sagoci、M = 16Ga³ω/3)の関係で読むので、
  部分滑りの像では M を過大に返していた: 全滑りまでの比 0.1 で +3 %、0.5 で +33 %、0.8 で +85 %。合成も読みも無滑りの模型だったので、0.4.0 の門はこれに盲目だった。
  既定の `torsion` は `cuttouch.torsion_partial_slip`(Cerruti 核の影響行列の数値解、両端 = Reissner–Sagoci と全滑りのトルク (3π/16)μPa)で直した値(比 0.5 / 0.8 の像で ×0.998 / ×1.000)。
  0.4.0 の値は `torsion_no_slip` に残し、`torsion_model="no_slip"` で 0.4.0 の挙動(合成も読みも無滑り)を選べる。固着円が当てはめの核(r < 0.6a)を含まないときは `torsion_readable = False`(数は返すが当てにならない)。
  合成は全滑りを超えるねじりを膜が運べる最大の場で描き `torsion_slipping` の印を立てる。返りの dict にキーが増えた(`torsion_no_slip`・`torsion_model`・`torsion_c_over_a`・`torsion_readable`、truth に `torsion_model`・`torsion_ratio`・`torsion_slipping`)。
  **既定を替えた理由**: 引数で補正を選ばせる形だと、0.4.0 の利用者は誤った値(実機のゲルでも過大になる側)を黙って受け取り続け、同じ値が `pad_loads_to_peg_wrench` のモーメント M_x と接触状態の判定に流れる。
  一方 0.4.0 の数値は 1 語(`torsion_model="no_slip"`)で戻せる。ねじりが小さい(比 0.1)場面では差は 3 % 以内。
  影響: 同じ像に対する `pad_tactile_read(...)["torsion"]`、同じ荷重に対する `pad_tactile_frame` の像、それを通る `pegtactile_process_episode` の M̂。ねじりを使う最初の呼び出しで数値解の表を 1 回作る(約 0.7 s)。
  門: test_pegtactile に部分滑りの場面 2 本、PoC poc_peg_insertion_tactile に門 2b(比 0.5 / 0.8)。読みの補正を外すと両方が赤になることを確かめた。
  同じ無滑りの仮定は `tactorque.torque_decompose` の `Mz` にも残っていた(次の項で直した)。

- ★**`tactorque.torque_decompose` の `Mz` を Hertz 接触の部分滑りで読む**(`torque_decompose` / `grasp_torque_frame` に `P`・`mu`・`torsion_model`、既定 `"partial_slip"`)。
  挙動の変更(既定の数値が変わる → CONTRIBUTING の Versioning では minor)。pegtactile と同じ欠陥: 0.4.0 の `Mz` は剛体回転 ω を無滑り(Reissner–Sagoci)の M = 16Ga³ω/3 で換算していたので、
  Hertz 接触の部分滑りの像では全滑りまでの比 0.5 で ×1.330、0.8 で ×1.851 過大に読んでいた。合成側(`torsion_stick_field`)も無滑りの場だけだったので、0.4.0 の門はこれを見なかった。
  既定の `Mz` は `cuttouch.torsion_partial_slip` で直した値(同じ 2 比で ×0.999 / ×1.000)。補正の正本は cuttouch のまま、`torsion_partial_slip` に `contact={"a", "mu", "G"}`
  (接触半径の分かっている Hertz 接触、p₀ = 3P/(2πa²))の公開の入口を足し、tactorque はそこを通る(パッドで渡したときと 1e-12 で一致)。
  0.4.0 の値は `Mz_no_slip` に残し、`torsion_model="no_slip"` で 0.4.0 の挙動。返りに `Mz_no_slip`・`torsion_model`(a があるとき)、部分滑りでは `Mz_ratio`・`Mz_c_over_a`・
  `Mz_readable`(全滑りでなく固着円が当てはめの窓を含む、偽なら数は返すが当てにならない)が増えた。
  ★**呼び出しの変更**: 既定(部分滑り)で `a` を渡し `P`・`mu` を渡さないと ValueError(補正できないのに無滑りの値を黙って返さない)。平頭押し込み子は q/(μp) = 3M_z r/(2μPa²) が縁で有限で
  全滑りの 8/(3π) ≈ 0.85 倍まで無滑りが厳密なので、`torsion_model="no_slip"` を明示する(tactorque の PoC・test・chain_fuzz の平頭の場面はそうした。PoC の門 8 に q/(μp) の最大 0.238 < 1 を足した)。
  門: test_tactorque に部分滑りの場面 1 本(比 0.5 / 0.8、パッドの寸法)、PoC poc_tactile_dipole_torque に門 8b(既定 17 門、FEM なしで 15)。補正を外すと両方が赤になることを確かめた。
  図は変わらない(平頭の場面は no_slip で 0.4.0 と同じ数、画素単位で一致を確かめた)。

- ★**`filters_freq.phase_correlation_fft` の既定を Hann 窓 + 半分の白色化に**(引数 `window`(`"hann"` / `None`)・`whitening`(0〜1)を追加、既定 `"hann"`・0.5)。
  0.4.0 までの「窓なし + 全白色化」は、帯域の限られた像(地面・自然な写真)の周期的でない切り出しで、信号の無い周波数のビン(縁の漏れと丸め)が白色化で同じ重みになり、
  正しいずれでなく 0 の近くを返していた(真 (−2, −5) に (1, 0))。場面 6 種 × ずれ 60 通り(64 × 64)の当たりは、帯域の限られた切り出し 0 % → 100 %、低域通過の切り出し 0 % → 100 %、
  周期的なずれ・白色雑音の切り出し・一様な背景の上の物体は 100 % のまま。窓だけでは直らない(白色化が主因)。旧の挙動は `window=None, whitening=1.0`。
  影響: 同じ入力に対する返りのずれ(旧で外れていた場面)、`correlation` と `peak` の値(白色化の度合いが変わる)。呼び出し元は `fullseye.golden`(良品画像の位置合わせ、test_golden は緑)。
  返りの dict に `window`・`whitening` が増えた。形の違う入力・綴り違いは ValueError(旧は形が違うと numpy の例外)。

- ★**`match3d.match_phase_3d` の既定を Tukey 窓(α 0.5)+ |R|^0.25 の白色化に**(引数 `window`(`"tukey"` / `"hann"` / `None`)・`whitening`(0〜1)を追加)。
  挙動の変更(既定の数値が変わる → CONTRIBUTING の Versioning では minor)。`phase_correlation_fft` と同じ罠: 0.4.0 の「窓なし + 全白色化(eps 1e-9)」は、帯域の限られた volume の
  周期的でない切り出しで正しいずれを返さなかった(低域通過した 32³ の切り出しでずれ 10 通りが 0 / 10、64³ でも 0 / 10)。np.roll の周期的なずれでは厳密なので、既存の門(test_match3d)は見なかった。
  3 次元の値は測って選んだ(2 次元の Hann + 0.5 をそのまま使わなかった理由): 32³・ずれ ±6(辺の 2 割)では窓が 3 軸で重なりを削り、低域の切り出しの当たりは
  Hann + 0.5 が 11 / 30、Hann + 0.25 が 19 / 30、Tukey + 0.25 が 28 / 30、周期的なずれは 9 / 30・18 / 30・27 / 30(旧 30 / 30)。64³ と (1, 256, 256) は 3 つとも全部当たる。
  窓は平均を引いてから掛け、長さ 8 未満の軸には掛けない((1, H, W) で 2-D の像を通す使い方はそのまま)。旧の挙動は `window=None, whitening=1.0`(0.4.0 と同じ式)。
  影響: 同じ入力に対する返りのずれ(旧で外れていた場面)。小さい volume の大きな周期的なずれでは既定が外すことがある(上の 27 / 30)—— 周期的と分かっているなら旧の引数で。
  呼び出し元: `poc_change_detection_misreg`(位相相関の経路、(1, H, W))は新旧で出力・図が全部同じ(真のずれ (+1.30, −0.80) の整数の答え (+1, −1) は変わらない)、
  `examples_3d/shape_desc_pose`・`representation_conversion`・test_match3d(周期的なずれ)も同じ答え。門: tests/test_match3d_phase.py(5 本、torch 不要)。既定を旧に戻すと 3 本が赤(Hann + 0.5 にすると 1 本が赤)。

### 直し

- **`poc_connectome_motor_bottleneck` が図つきの実行で exit 1 だった**(G1 / evis のデータが無い環境では Physical AI の系列が合成歩容 1 本になり、
  折れ線が点 1 個で描けず PoC 自身の `assert not figs.errors()` で止まった)。系列が 2 本未満なら点で描き、図注は実際に使ったデータを名乗る。
  CI は図の経路を走らせないので、縮小予算を図つきで回す門 `tests/test_poc_connectome_motor_figures.py` を足した。展示文言の数字を実行ログに合わせた
  (歩行・走行 2.4〜4.1 → 1.5〜4.1、evis 6〜9 → 5.8〜9.6)。

### 追加

- ★**惑星ローバーの車輪の滑りを不確かさ付きで予測し、滑りのリスクを避ける経路を引く**(新モジュール `roverslip` 15 op、facade なし、台帳 `roverslip`(opsdrive)、PoC `poc_rover_slip_risk_path`、wing_astroenv):
  Bekker の圧力–沈下と Wong–Reece の剛な車輪の応力の数値積分で沈下・牽引・トルク、斜面の角ごとの定常の滑り率と登れる最大の角、地面を見るカメラの並進と車輪の回転から実際の滑り率、
  分位点回帰 + 共形の補正とガウス過程の滑りの帯、CVaR で割り引いた辺の所要時間のコスト地図と 8 近傍の Dijkstra。numpy だけ。
  外の真値は閉形式(Bekker の締め固め抵抗を 1.9e-7)、文献の土の定数、MuJoCo の剛体の車輪(剛な地面で一致)、HiRISE の DTM(パブリックドメイン、repo の外・`FULLSEYE_ROVERSLIP_DATA`、無い CI では合成の fBm)。
  正直に: 滑りの真値は合成、1 種の土では 2 経路はほとんど重なる。0.4.0 の `filters_freq.phase_correlation_fft` が帯域の限られた周期的でない切り出しで外れる罠を見つけた(下の「挙動の変更」で直した)。
- ★**包丁を指先の視触覚だけで持って切る**(新モジュール `cuttouch` 3 op、facade なし、台帳 `cuttouch`(opsdrive)、PoC `poc_knife_tactile_toughness`、wing_metrology): cutting × pegtactile の連鎖。
  2 枚のパッドの膜の読みから押し・引き・モーメントを復元し、刃の当たり位置・slice/push 比・靱性を手首の力センサなしに読む。持てる柄の長さの限界(全滑り / 読めなくなるまで)も返す。
  Hertz 接触のねじりの部分滑りを Cerruti 核の影響行列で数値的に解く `torsion_partial_slip`(両端 = Reissner–Sagoci と全滑りのトルク (3π/16)μPa)。これで pegtactile の無滑りのねじりの読みが部分滑りで過大(比 0.5 で +33 %)と分かった。
  外の真値は閉形式と MuJoCo の押しの時系列(mujoco が無い CI では閉形式の切断)。正直に: 膜の合成と補正は同じ数値解、引き H は Atkins の H = ξV で作った。
- ★**何分すり潰せば 1 回分の薬の量が揃うか**(新モジュール `doseunif` 3 op、facade なし、台帳 `doseunif`(opsdrive)、PoC `poc_dose_uniformity_from_grinding`、wing_metrology): grind の続き。
  粒径から含量の CV を閉形式(CV² = (πρ/6)·D63³/D、対数正規と体積基準の表の恒等式 D63³ = E_v[d³])と Monte Carlo で出し、粉砕則で CV が目標まで下がる時間と第 1 段の合格の確率を逆算する。
  画像の粒の標本は縁の取りこぼし(−5 %)と d⁶ の重い裾で低く出る —— Miles–Lantuéjoul の重みと対数正規で直し区間を返す(試走の「一貫して −6 %」は同じ 12 枚を縮尺違いで測っていた見かけ)。
  外の真値は Monte Carlo と公開のレーザー回折(repo の外・`FULLSEYE_GRIND_DATA`、無い CI では numpy の 11 門)。正直に: 粒の数の揺らぎだけの下限、受入値の数は二次資料。
## 0.4.0 — 2026-10-06

### 破壊的変更(Breaking)

**op は 1 本も消えていない**(OP_INDEX 2,590 → 3,057、消失 0、既存 2,590 本の in/out の sort・分類の変化 0。
v0.3.0 の索引と機械で突き合わせた)。minor を上げるのは、**0.3.0 で「0.4.0 で削除」と予告した公開名 3 つを消した**ためと、
既存の公開関数 1 本の返り値が変わった(下)ため。CONTRIBUTING の Versioning では「名前が消える」「既存の数値が変わる」は
minor —— 消した 3 つは op ではないが、呼んでいたコードは確実に壊れるので patch では出さない。

公開名の削除(呼び出し元は repo の中でどれも 0 本):

- `ops.op_slot(name)` → `ops.SLOTS[name]`
- `transforms.hom_mat3d_transpose_(H)` → `transforms.hom_mat3d_transpose(H)`(中身は同じ)
- `unified.build_registry()` → 共有の索引(`fullseye.vision`、内部は `unified._ensure()`)。旧関数は呼ぶたびに全層を作り直していた

非推奨のまま(0.5.0 で削除): `contours_xld2.gen_contour_nurbs_xld` / `gen_nurbs_interp` → `mathgeometry.nurbs_curve`
(`fs.nurbs_curve`、円は `nurbs_circle`)。旧 2 本の中身は重みなしで全制御点を通る**補間 B スプライン**で、NURBS ではない。
同じ「点を通る曲線」が要るなら `scipy.interpolate.splprep(..., s=0)` + `splev`。この 2 本の `DeprecationWarning` は 0.3.0 の
**後**に入ったので、0.4.0 では消さない —— 公開版で警告の期間ゼロの削除はしない(「非推奨と削除を同じ版にしない」、0.3.0 で決めた規則)。
呼んでも答えは変わらず、警告が出るだけ。

返り値の数値が変わる既存の関数:

- `photometric.angular_error_deg` — `acos(â·b̂)` → `atan2(|a × b|, a·b)`。正規化の分母の 1e-12 と acos で、平行に近い組が
  約 1.15e-4° の床に張り付いていた(1e-7° も 1e-5° も 1.146e-4° と返した)。直した後は 1e-7°〜179° を相対 1e-6 で返す。
  長さ 0 → 90°、NaN → NaN は従来どおり。repo の呼び出し 33 か所の閾値はどれも床より上で、合否は変わらない。
  移行: 「1e-4° 未満は 0 扱い」のような床を前提にした比較だけ見直すこと。

0.3.0 の**後**に入った族で挙動を変えたもの(公開版に対する破壊ではない。master を直接使っていた人だけ数値が変わる):

- `granular.spoon_tilt_critical` / `spoon_tilt_dispense` — 楔の傾きを小角の近似 `tan φ − tan θ` から厳密な `tan(φ − θ)` に。
  θ_c = atan(tan φ − 2h₀/L) → φ − atan(2h₀/L)。L 50 mm・h₀ 5 mm・φ 30° で θ_c 20.67° → 18.69°、θ = 10° で旧式の楔は 1.102 倍。
  小角(φ = 2°)では θ_c の差 < 0.1 %。移行: 旧式で決めた傾きの閾値は測り直す。比較の返りの鍵は
  `F_small_angle` / `theta_c_small_angle_deg` → `F_lip_wall` / `theta_c_lip_wall_deg`、返りに `initial_area`・`lip` が増えた。
  既定は従来どおり口に縁のある器(`lip="wall"`)。
- `tacsim.contact_radius_ring` — 既定の探索半径を「窓の半分の半分」→「窓の縁 − 2 px」(大きな接触を小さく答えていた)。
  探索半径が 2 px 未満は ValueError。
- `polish.raster_wipe_area` — 極端な入力で一筆の y 座標や重なりの節約が inf に溢れたら ValueError(以前は inf を返した)。既定の入力の値は変わらない。

既定が変わらないもの: ICP の家族 5 本の `reproducible=True` は opt-in で、既定の経路は 0.3.0 とビット同一。

### 追加・修正

- ★**粉末 X 線回折の 2-D 検出器像から相を 1 つずつ剥がす**(新モジュール `pxrd` 14 op、facade なし、台帳 `pxrd`(opsdrive)、PoC `poc_pxrd_phase_peel`、wing_metrology):
  標準 Si の環で検出器の中心・距離・傾きを較正し、方位積分・山の検出・立方晶の指数付け・CIF から作った参照の辞書で NNLS の相分率と前進選択、残差の山から未知相を名指しする。Scherrer の結晶子径も。
  外の真値は NIST SRM 640g の証明書(線 11 本を 0.00044° 以内)と COD の CIF(CC0、repo の外・環境変数 `FULLSEYE_PXRD_DATA`、無い CI では立方晶の原型で全部の門が走る)。4 相の分率の誤差 0.04 wt%。
  正直に: 合成と解析は同じ物理模型を共有する(模型をわざと食い違わせると結晶子径 −29 % で 0.97 wt%)。強度の外部真値はまだ無い。
- ★**群れが見えない障害物を速度場の乱れだけで察知する**(新モジュール `swarmflow` 12 op、facade なし、台帳 `swarmflow`(opsdrive)、PoC `poc_swarm_obstacle_from_flow`、wing_xyt):
  群れの個体を SPH の粒子として動かし、俯瞰映像から追跡(blob2d)と PIV(pivops)で速度場を測って、円柱まわりのポテンシャル流の閉形式で衝突点と障害物の中心・半径を読む。
  閉形式の場で 2 次元の当てはめは厳密、PIV で半径 −0.6 %・追跡で +0.3 %、群れの模擬(1692 個体)では上流だけで中心 4.5 % of R・半径 −10 %。雑音・渦・湧き出しでは「説明できる割合」で言わない。
  Ritter のダム崩壊解と 1 次元 SPH の浅水も。chain_fuzz が `sph_dam_break_1d` の粒子が少ない時の添字の誤りを見つけて直した(回帰テストあり)。正直に: 群れの流れは厳密なポテンシャル流ではなく半径は 1 割小さく出る。

- **HALCON 対応の数え直し: 984 / 2313(42.5 %)**。`halcon_coverage.py` が facade 表を旧来の `data/` でしか探さず、
  同梱の正本 `fullseye/data/` を見ていなかった —— 生成器を回すと facade の 600 本が黙って落ちて 388 と出た。正本を先に探し、
  無ければ止まるように直して `docs/HALCON_COVERAGE.md` を作り直した。`halcon_stubs` も train_class_mlp / svm の facade 分
  (0.3.0 の後に足した)が未反映だったので 982 → 984。記事の手書きの 981 / 982 もこの値に揃えた(章別の図は 982 のときのまま)。
- ★**点の順に依らない FP64 の縮約**(新モジュール `ozakimm` 6 op、facade なし、台帳 `ozaki`(opsdrive)、PoC `poc_reproducible_icp`、wing_geometry): Ozaki スキーム。
  縮約を正確な整数の部分積に分けるので、点の順・BLAS のスレッド数に依らず同じビット(20 万点の Kabsch を 11 回入れ替えて、普通の FP64 は 12 通り、Ozaki は 1 通り)。
  Ozaki-I の分割数は誤差の保証上界から自動で選び、選ぶのに使う量(|A||B| の下界を含む)も順序に依らない形にした(下書きは float32 の BLAS で見積もり、境目で分割数が入れ替わりえた)。
  Ozaki-II は定数倍で壊れない拡大(arXiv 2606.29129 の旧 fast mode の欠陥が無いことを門に)。正直に: CPU では DGEMM の 11〜83 倍遅い。GPU の速さは cuBLAS 13.4 の
  FP64 エミュレーション(opt-in、手元の n = 8192 で 17.8〜23.8 TFLOPS、ネイティブ 1.67)に任せ、`fp64_emulation_probe` で有無を確かめる(例外を出さない)。
- **ICP の家族 5 本に `reproducible=True`**(`registration.icp` / `registration.point_to_plane_icp` / `match3d.icp_point2point_3d` / `match3d.icp_point2plane` /
  `gicp.gicp`、+ `registration.kabsch`): 相互共分散 H・正規方程式 JᵀJ・Jᵀb・GICP の N 点の和を ozakimm の縮約に、姿勢の適用を要素ごとの演算に、RMS を math.fsum に。
  点の順・BLAS のスレッド数に依らず R・t・rmse がビット単位で同じ。**既定は従来のまま**(既定の経路は HEAD とビット同一を 5 本とも確認)。
  遅さ: 2 万点の ICP 全体で 2〜5 倍(例 point_to_plane 68 → 265 ms)、Kabsch 1 回は 20 万点で 0.75 → 170 ms。
- ★**乳鉢の粉砕を測る**(新モジュール `grind` 13 op、facade なし、台帳 `grind`(opsdrive)、PoC `poc_powder_grinding_ae`、wing_metrology): 粉体の 3 本目。
  公開データ(Zenodo 10.5281/zenodo.18064323、CC BY 4.0)のレーザー回折の粒度分布 117 本と AE 6 本を外の真値に(repo の外、環境変数 `FULLSEYE_GRIND_DATA`、
  無い CI では numpy の 12 門)。D50 は装置の Dx(50) と同じ log 補間で 3.2e-15、解析コードの下の端の累積は 1 区間分 −12 % の偏り。粉砕則の当てはめと、
  モンテカルロで「則が見分けられるかはデータの縮みの幅で決まる」(NaCl 58〜78 %)。独立 3 回の cv 5.2〜13.2 %、AE の帯域電力は解析コードと差 0.0、
  STFT と Parseval で 0.982〜1.052。60 min のクエン酸は凝集で粗くなる。門 12 本 + データ 10 本。正直に: エネルギー ∝ 時間は仮定、AE は材料ごとに 2 点。
- ★**挙動の変更: `granular.spoon_tilt_critical` / `spoon_tilt_dispense` の楔を厳密版に**。床と粉の表面の楔の傾きを小角の近似 `tan φ − tan θ` から
  厳密な `tan(φ − θ)` に直した(奥壁は床に垂直、唇を通る斜面は水平から φ = 床から φ − θ)。旧式 θ_c = atan(tan φ − 2h₀/L) → 新式 θ_c = φ − atan(2h₀/L)
  (atan2 で)。差の例: θ = 10°・φ = 30° で旧式の楔の傾きは厳密の 1.102 倍(約 10 %)、L 50 mm・h₀ 5 mm で θ_c が 20.67° → 18.69°。小角では一致する
  (φ = 2° で θ_c の差 < 0.1 %)。★口に壁の無い器(`lip="open"`)を足した: 前面が初めから安息角の斜面なので θ = 0⁺ からこぼれ(θ_c = 0)、
  保持断面 ∫₀ᴸ min(h₀, x tan(φ − θ)) dx。根拠は scoop の `tilt_wedge_retained` の導出と MuJoCo の口の開いた樋の出た割合(口の楔 RMS 0.023、旧式 0.038)。
  式は granular の `_tilt_wedge_area` の 1 か所だけにし、scoop の `tilt_wedge_retained` は `spoon_tilt_dispense(lip="open")` を呼ぶ
  (比較の返りは `F_small_angle` / `theta_c_small_angle_deg` → `F_lip_wall` / `theta_c_lip_wall_deg`)。既定は従来どおり口に縁のある器(`lip="wall"`)。
  返りに `initial_area`・`lip` が増えた。正直に: 縁のある器は厳密にすると MuJoCo への合いが 0.050 に悪くなる —— 旧式の誤差が「口に縁がある」仮定の誤差を
  偶然打ち消していた。回帰テスト(厳密解の値、小角で旧式と一致、口に壁の無い器)を追加、PoC poc_granular_heap_repose の門 15 と図・展示の文言を直した。
- ★**粉体のすくいと注ぎを画像で測る**(新モジュール `scoop` 15 op + mujoco の facade 2、台帳 `scoop`(opsdrive)、PoC `poc_powder_scoop_pour`、
  wing_metrology): granular の続き。すくった量を側面像の輪郭から(球冠の椀の閉形式 + 縁の上の回転体、Pappus の線形和、直交 2 方向の楕円の和で体素に −0.01 %)、
  MuJoCo の剛体球の個数を 1 回較正の充填率で 4.3 % 以内、粒が大きいと秤に回す規則。注ぎの流量は PIV の速さ × Boolean 模型の線密度で MuJoCo の横切り数の
  0.98〜1.04 倍(素朴な数え方は 0.88〜0.95)、速さは自由落下と 1.6 %。★傾き角への依存は口に壁の無い器の楔(導出)が MuJoCo の出た割合に RMS 0.023(小角の近似 0.038)。
  門 15 本 + `--full` 10 本。正直に: 傾けの比較は φ と深さを当てはめたもの、奥の層が流れる挙動はどちらの模型にも無い、MuJoCo の球は μm 級の粉ではない。
- ★**研削・研磨・拭き取りを画像で測る**(新モジュール `polish` 13 op + mujoco の facade 3、台帳 `polish`(opsdrive)、PoC `poc_polish_wipe_measure`、
  wing_metrology): 題材は arXiv:2410.19235(研削の模倣学習)と arXiv:2406.14990(可変コンプライアンスの拭き)を学習なしで。Preston の式を軌跡と力で積分した
  除去の地図(直接の積分と FFT の 2 実装、rms 0.37 %)、平板と Hertz の一筆の断面・帯の幅・拭ける最小の力・平行な一筆の面積の閉形式(導出、0.26〜0.30 %)、
  膜の画像の Otsu のしきい値は残膜 h0 の約 1/3 を意味する(戻さないと最大 36 %)。前後の高さ図から削れた深さ 240 nm を rms 1.41 nm、Preston 係数 0.04 %。
  ★MuJoCo: 柔らかい手首は板の高さの誤差 2 mm でも帯の幅の変動 0.02 %、硬い手首は 19.2 mm で浮いて 83 / 309 列が拭けない。門 10 本 + `--full` 5 本。
  正直に: 膜の除去係数は仮の値、平板の一様な圧力・弾性床は仮定、Preston の原文は未読。
- ★**既存 op の不具合 2 件を直す**: (1) `tacsim.contact_radius_ring` の既定の探索半径を「窓の半分の半分」から「窓の縁 − 2 px」へ。201 px の窓で半径 61 px の
  実機の接触を 49 px と答えていた(tacscalib の門 12、実機データ: 既定 −12.9 px → −0.25 px = 明示した場合と同じ、既定も門に)。tacsim の合成は接触が窓の 1/4 より
  内側なので門の結果は変わらない。(2) `photometric.angular_error_deg` を acos → atan2(|a × b|, a·b) に。正規化の 1e-12 と acos で平行に近い組が約 1.15e-4° の床に
  張り付いていた(1e-7° も 1.146e-4°)。長さ 0 のベクトルは従来どおり 90°。★床が消えて分かったこと: specularity の docstring とテストが「float32 の床」と書いていた
  0.00011° は acos の床で、本当の float32 の床は平均 2.3e-07°・最大 7.5e-07°(真値を float32 に丸めた値と全桁一致)、露出のスケール不変は 2.2e-13°、
  偏光掃引の比較の「本物の測光データ」は 1.9e-14°(比 296,000 は床が作った数)。数字は実測に書き換え、閾値は変えていない。回帰テスト 3 本。
- ★**ペグの対称性で回転の探索を 1/n に絞る**(新モジュール `pegsym` 15 op + mujoco の facade 6、台帳 `pegsym`(opsdrive)、PoC `poc_peg_symmetry_search`、
  wing_geometry): 題材は arXiv:2402.18002(Symmetry-aware RL)を学習なしで。輪郭の複素フーリエ位相で向きを 2π/n を法として読み(2 次モーメントは n ≥ 3 で等方)、
  回転の窓の閉形式(三角 4.75°・四角 8.72°・六角 20.85°)= 線形計画と 2.8e-11 rad。★六角形は摩擦で窓が縮む(導出 sin²β > (√(1 + 8μ²) − 1)/2、μ = 0.3 で 6.76°、
  MuJoCo 7.25°)。期待試行回数は格子と 3 % 以内、MuJoCo の盲目の探索は予言と 47 / 48 一致、画像の読みで 16 / 16 が 1 回目。多角形の二点接触は厳密解を
  Whitney の式と Goli 2024 の式 (2.28) で挟む。門 10 本 + `--full` 7 本。正直に: 摩擦の限界は準静的の導出、Sturges は未読。
- ★**ドーム状の柔らかい指先を平らな物に押す大変形接触を、スケーリング則と連続体の厳密解で門にする**(新モジュール `tacdome` 12 op、台帳 `tacdome`(opsdrive)、
  PoC `poc_tacdome_large_deformation`、wing_metrology): 一次情報は arXiv:2509.18581 の PDF。★原文の式 (3) の 1 次の係数は活字 (4+2n)/(1+n) だと円柱で力が負 ——
  本文の模型(長さ L − g の neo-Hookean 円柱ばねの列)を積分して 2n/(1+n) を導いた(2 次と式 (4) は活字と一致)。真値 = 非圧縮 neo-Hookean の円柱の厳密解(1.9e-15)、
  Hertz の小変形極限(tacsim)、普遍形 k = 10/9(最小二乗 1.1060)、第 2 実装 = ばね列の中点則。押し込みから読む Hertz は δ/L = 0.3 で力 −27.8 %、接触半径から読むと
  max +5.4 %(円錐は −19.0 %)。内側カメラの像の面積法で半径 0.004 %、力の逆算 0.013 %。門 13 本 + `--full` 2 本(MuJoCo の柔体は小ひずみだけ)。正直に: 図 5C と
  「普遍形の狭い帯」は再現しない、付録は未読、摩擦なし・照明は理想化。
- ★**ディアボロの解析模型を原文から写して確かめ、合成映像から軸・回転・張力を読む**(新モジュール `diabolo` 16 op + mujoco の facade 1、台帳 `diabolo`
  (opsdrive)、PoC `poc_diabolo_model_and_vision`、wing_xyt): 一次情報は arXiv:2011.09068 の LaTeX 原文。★原文の式 (1b) は次元が合わず実機寸法で NaN
  (a² = b² + c² に直した)、状態遷移の帯が重なる、公開実装の回転則は刻みに反比例(比 2.02)。真値 = 閉形式(焦点の恒等式・振り子の周期・静止張力・受けの時刻)、
  厳密な糸(片側拘束の RATTLE)、MuJoCo の空間テンドン(`--full`、厳密な糸と max 3.10 mm)。視覚は学習なし: 2 円の透視モーメントで軸(42 姿勢で max 0.295°)、
  マーカーの位相 + ぶれの弧で回転数(10〜110 rev/s を 0.81 %、位相だけでは車輪の錯視)、V 字で張力(0.46 %)。門 18 本 + `--full` 7 本。正直に: 実写・公開データ
  とは合わせていない、姿勢(傾き・首振り)は模型に無い、描画は理想化。
- ★**食材の切断を画像で測る**(新モジュール `cutting` 16 op + mujoco の facade 1、台帳 `cutting`(opsdrive)、PoC `poc_food_cutting_measure`、wing_metrology):
  題材はロボットの食材スライス(arXiv:2404.02569)。規則だけで「画像 → 刃の高さ → 手首のたわみ → 力 → 靱性」を閉じる。真値 = Atkins 2016 / Williams & Patel 2016 の
  閉形式と本文の数、MuJoCo の描画と手首の拘束力(`--full`)、有限要素の力の CSV(arXiv:2105.12244、CC BY-NC 4.0、repo に入れず `FULLSEYE_CUT_FORCE_DATA`)。
  ★厚みは行の 3 色の線形分解(ぼけ 4 px の偏り −18 → +11 µm、8 px は拒否)、照明の勾配は刃の帯から戻す(66 → 5 µm)。門 14 本 + `--full` 7 本: 厚みの偏り
  6.9 µm(4 px/mm・10 px/mm)/ 2.8 µm(元の解像度)、R 393.6(真値 400)。正直に: 力の真値は外から来ていない(合成と当てはめが同じ模型 = 配管の検査)、
  食材は変形しない・刃先は直線・片刃の仮定、摩擦と刃角を含む slice/push は未読で ValueError。
- ★**ペグ挿入を 2 本指の膜で読む**(新モジュール `pegtactile` 19 op + 既存へ 2(`tacsim.contact_radius_fit_pixelwise` / `tacslip.mindlin_fit_vector`)+ mujoco の
  facade 4、台帳 `pegtactile`(opsdrive)、PoC `poc_peg_insertion_tactile`、wing_geometry): pegsim・pegfail と視触覚 3 本の集大成。膜の像 2 枚だけから接触レンチを
  復元し、Whitney の接触状態・壁の μ・止まった時のくさび / かじり・手首剛性を学習なしの規則で読む。真値 = Whitney 1982 の l₂(θ) と c/μ、Johnson 1985 の閉形式、
  群の作用、MuJoCo の接触と手首の力・トルクセンサ(`--full`)。★くさびの境目はレンチだけでは二点が口の一点に見える(36 組中 2 組)→ 幾何の検査で 36/36。
  ★場面を 90° 回すとモーメントはパッドのねじりへ移る(ねじりを捨てると一致率 47.6 %)。門 10 本(2.4 s)+ `--full` 12 本: 状態の一致 97.5 %、壁の μ 0.2998、
  手首剛性 ±0.2 %。正直に: 膜は MuJoCo に無くパッド荷重は静力学の写像(左右対称の仮定)、合成と逆算は同じ閉形式族、走行は各条件 1 回。
- ★**視触覚センサの照明を実機の較正球で較正する**(新モジュール `tacscalib` 10 op、台帳 `tacscalib`(opsdrive)、PoC `poc_tacscalib_sphere_lut`、
  wing_geometry): 物理シミュ × Fullseye 系列、tacsim の続き。実機の較正パック(arXiv:2109.04027 の作者が MIT で公開、`FULLSEYE_TAXIM_DATA`)を持ち込み、
  順方向(法線 → 色)を較正して逆方向を 2 経路で解く: 線形 12 パラメタ + `photometric_stereo`(被験者)と example-based の勾配 LUT(位置の 2 次式つき)。
  真値 = 既知球の法線の閉形式 + 手当ての接触円(弱い真値)、偶数 24 枚で較正・奇数 24 枚で測る。★試作の不感帯(傾き 0〜15°)を「行の少ないビンが近いビンの
  位置の項を借りる」で 4.84° → 1.89° に(代償に平地の床 0.4° → 3.3°)。逆引きは内積 1 回 + 粗 → 細(総当たりと同じビン 90.0 %、2.4 倍速)。門 9 本(1.3 s)
  + `--full` 10 本(実機、42 s): hold-out の角誤差 線形 10.71° / 位置なし LUT 8.58° / 位置つき LUT 4.17°、復元深さ +4.7 %。drive 族で初めて normalmap を返す。
  正直に: 力・深さの真値なし、外部の較正済み LUT 3.57° は hold-out でない参考値、2 台目は球径・ピッチの一次情報なし(順位だけ)。既存 op の 2 件
  (`tacsim.contact_radius_ring` の既定の探索半径、`photometric.angular_error_deg` の 1.15e-4° の床)はこの回では未修正(後の項で直した)。
- ★**粉体の山を画像で測る**(新モジュール `granular` 23 op + mujoco の facade 2、台帳 `granular`(opsdrive)、PoC `poc_granular_heap_repose`、
  wing_metrology): 物理シミュ × Fullseye 系列。先行研究の粉体計量(Kadokawa ほか IROS 2023)は秤だけで視覚が無い —— ここは山の形(側面像・高さ図)から
  安息角・体積・質量・流動性・排出率を規則だけで読む。真値 = 円錐の閉形式、Beverloo 1961 の排出則、USP <1174> Table 1(Carr 1965、整数の度)、1 mm ガラス球の
  公表値 25.2 ± 0.8 度(arXiv 2009.10448 §5.4、測り方も同論文)、第 2 実装 = MuJoCo の剛体球 1,200 個の山(`--full`)。側面像は縁の画素の被覆率を副画素の位置に
  読む(雑音 ±0.1 で 0.0064 度)、★列和法は [0, 1] に切った雑音で tan φ が縮み −0.63 度(罠を門に)。★傾いた基準面 5 度は左右 33.62 / 26.10 度に割れ(閉形式
  atan(tan φ ± tan β))、左右差 7.52 度で警報(`datum_tilt_check`)、高さ図の最頻は地面そのもの。門 20 本(numpy、1.3 s)+ `--full` 5 本(MuJoCo、34 s):
  Beverloo の指数 2.5074、分解能(山の幅 50 px で側面 0.20 度・高さ図 1.10 度)、裾・頂の偏りと除外、スプーンの規則(自分の導出)、容器の充填率、MuJoCo の山
  22.17 度 vs 公表値 25.2(−3.03 度、門 −7〜+1)、排出率 vs Beverloo 比 0.99(桁の門)。正直に: 合成の側面像は縁の模型が計測と同じ(雑音なしの往復は配管の
  検査)、MuJoCo が 3 度低い理由(剛体・付着なし・転がりの模型・山が 5 粒径・正方孔の異方性)は切り分けていない、Al-Hashemi 2018 の表は未収録、mg 級は秤に譲る。
- `tools/i18n_docs.py --stamp` が複数のファイルを受ける(`--stamp A --stamp B` / `--stamp A B`)。以前は argparse の既定(store)で最後の 1 本しか打ち直さず、
  6 言語をまとめて直した回に 5 本が黙って stale のまま残った(回帰テスト `tests/test_i18n_docs.py::test_stamp_accepts_several_files`)。
- ★**ペグ挿入の失敗を規則の表で見つけて回復する**(新モジュール `pegfail` 16 op + mujoco の facade 3、台帳 `pegfail`(opsdrive)、PoC
  `poc_peg_failure_recovery`、wing_geometry): 物理シミュ × Fullseye 系列、pegsim の集大成。先行研究(arXiv:2509.17666、ICRA 2026 予定)の **VLM** による
  失敗判定を **規則の分類表 12 行 × 接触計測**に置き換える: 観測(接触の種別・深さの帯・停滞・くさびの境目・かじりの図の内外・穴中心からのずれ)→ 6 欄の
  署名 → 表引き(当たる行は高々 1 つ、無ければ unknown = fail-closed、語彙 576 署名のうち 362 を決める)→ 回復プリミティブ。真値 = Whitney 1982(OCW
  スライド、原著未読)のくさび θ > c/μ とかじりの平行四辺形 —— 4 頂点を**二点接触の平面静力学から導き直し** pegsim の頂点と 2e-16(力の比の符号の規約を
  固定)—— と MuJoCo の接触・手首の力センサ(`--full`)。手首ばねのたわみから荷重を読む(停滞中 3,458 刻で接触力の和と 0.35 N、力センサと 0.026 N)。
  失敗はわざと注入(ずれ 2.5 mm・μ 0.8 で θ₀ 4.5°・横目標 +3 mm・栓・囮)。★**力を抜く探針が Whitney の区別を物理で見せる**: くさびは押す力を抜いて
  2 mm 引いても深さ 5.90 mm のまま(内部圧縮)、詰まりは横の力を抜くと自重で 6.25 → 7.21 mm 進み引くと戻る(力の向き)。門 12 本(numpy、0.6 s)+ `--full`
  8 本(MuJoCo、14 s): 注入格子 6 クラス × {回復なし, あり} は真値署名でも視覚の署名でも 6 / 6、回復 0/5 → 5/5、遅れ 32〜33 刻(窓 30 + 確認)、かじりの図の
  余裕(停滞 −0.50 は外、滑り min 0.18 は内 → 閾値 0.15、MuJoCo の境目は Whitney の線より ≈ 0.15 内側)、くさびは境目の上だけ、視覚の錨(囮で 0.47 mm 乱れる)。
  正直に: VLM との比較は作らない、5/5 は各クラス 1 条件ずつで論文の実機の数とは並べない、視覚の署名は構え時の RGB-D の錨 + エンコーダ積分、かじりの判定は
  停滞中・F_z ≥ 1 N でだけ、回復は脚本、詰まりの向きは 1 配置、触覚は未使用。
- ★**エアホッケーのパックを追い、予測し、5 節リンクで打ち返す**(新モジュール `puck` 26 op + mujoco の facade 2、台帳 `puck`(opsdrive)、PoC
  `poc_air_hockey_intercept`、wing_geometry): 物理シミュ × Fullseye 系列 第 3 弾。低価格のエアホッケーロボット(Shinjo ほか、IROS 2024、
  doi 10.1109/iros58592.2024.10801458)の鎖 カメラ → 検出 → 速度 → 予測 → 5 節リンクの計画 を、既存部品(`balltrack`、`ballistics`、`calib`)と閉形式だけで
  学習なしに組む。真値 = 閉形式(Coulomb の等減速、壁の法線 −e・接線 kₜ —— 記法は Cross 2022、Spong 2001 は未読で未検証 —— を区間ごとに繋ぐ: 鏡映法と
  3e-15 m、Euler と 1.5e-5 m)、5 節リンクの FK∘IK(2e-15 m)、**第 2 実装 = Robot Air Hockey Challenge の台の MJCF**(Liu ほか arXiv 2411.05718、MIT、repo に
  同梱せず `FULLSEYE_AIRHOCKEY_DATA` の下)。★第 2 実装が模型の違いを暴いた: Challenge の台はパックと台面の接触を切り、滑り関節の**粘性減衰 c/m = 0.5 /s**
  で減速する(Coulomb ではない、実測の傾き −0.4999 /s)、壁は軟接触で e_n = 0.739・kₜ = 0.852 は測って出る。`puck_slide_predict(model="viscous")` を足すと MuJoCo と
  壁の前 0.11 mm・壁 1 回の後 0.4 mm。`puck_detect` のしきい値は台の値の少し下 0.85(0.5 だと縁の画素が切れて 0.08 px 偏る、実測)。モーションブラーの重心は
  v·τ/2(閉形式、0.004 px)。門 16 本(numpy、1.6 s)+ `--full` 6 本(MuJoCo、13 s): 検出の重心 max 0.0059 px、速度 N = 12 で 0.01 %、雑音ありの交点 20 本
  rms 0.2 mm、守備線で届く区間 |y| ≤ 0.369(隅は届かない、正直)、μ 0.7 %、e・kₜ 0.01 %、速いパックは 45 px/コマで対応が切れる、全鎖 20 本は届く 12 本を
  12 本打てた(交点誤差 中央 1.2 mm)。正直に: リンク寸法・サーボ 6 rad/s・打具 40 mm・守備線・既定 μ / e / kₜ は仮定(論文の実機の数は未読)、実機映像は無い、
  壁の滑り/把持と回転は未実装、自前 Coulomb MJCF の減速は μg から 3.3 % ずれる(軟接触か設定かは未切り分け)。
- ★**視触覚センサのマーカー場から「触覚双極子」で把持内の傾き・ねじりトルクを読む**(新モジュール `tactorque` 17 op、台帳 `tactorque`(opsdrive)、PoC
  `poc_tactile_dipole_torque`、wing_metrology): 物理シミュ × Fullseye 系列 第 2 弾の第 3 本。再実装した方法 = Fuchioka & Hamaya, ICRA 2024, arXiv 2404.15626
  (学習なし・光学模型なし: マーカー変位場の発散を電荷と見た双極子で傾きトルク、原点は正負の重心の中点、係数は力覚センサで較正。著者のコードは無ライセンス
  なので本文の式だけから)。真値 = Johnson 1985 の閉形式(平頭押し込み子の圧 3.34 + 傾きモーメントの反対称項 3Mx/(2πa³√(a²−r²))、Boussinesq の点荷重解、Hertz 圧の
  表面変位 3.41b・3.42a、楕円 Hertz 圧 4.24、無滑りねじり Reissner–Sagoci β = 3M_z/(16Ga³))と有限要素の節点変位(有限厚ドーム、`FULLSEYE_TAXIM_DATA`)。
  自分で導いたのは 3 つ: **Gauss の法則は半空間で恒等式** ∇·ū = −(1−2ν)p/(2G)(双極子 = 圧力の 1 次モーメント × 係数、押し込み子の形に依らない —— 3 形状で
  密 0.001 %・格子 0.25 %)、Cerruti 点荷重の場の発散 −(1−ν)Qx/(2πGr³)(純せん断が窓全体に偽の傾き (1−ν)/(1−2ν)·Q·R = 32 N·mm を作る → 固着円の窓で 0.001 N·mm)、
  基線形式(|u| を電荷に)は対称な傾きで恒等的に 0。被験者は既存 op: `tacslip.marker_track`、`tacslip.cerruti_kernel` の畳み込み(ねじりの独立実装、β −0.47 %)、
  `sceneflow.flow_divergence` / `flow_curl`(散在最小二乗の 5 点と 1e-15)、`pivops.piv_vorticity`(規約 (dy, dx) で −curl)。門 16 本(門だけ 1.6 s): 平頭圧の格子積分
  0.9 %、核 0.03 %、Gauss 恒等式 0.2 %、純法線 1e-15、D ∝ M R² = 1.000000・係数 0.04 %、分解(傾き 2.4 %・ねじり 0.5 %・並進 0.04 px)、雑音 0.03 px → σ_M 0.11 N·mm、
  像から M1 0.7 %・追跡 0.005 px・961/961、FEM は膨らんで符号が逆・斜め荷重はせん断漏れの符号。正直に: 半空間の係数は実機(有限厚・ほぼ非圧縮)の大きさを
  与えない(1 N·mm が 0.06 px)、Johnson の式番号 3 つは本文で未確認(独立実装で数値検証)、Lubkin の部分滑りねじりは未実装。踏んだ罠: 9 点の平面当ては縁で
  11 % ずれる(5 点で中心差分)、平均 curl/2 は縁で 11 % 低い(剛体回転の最小二乗)、格子の副画素位相をねじりが拾って傾きに 2 % 漏れる、原点不変の門は格子の
  正味電荷 1e-3 で破れる。
- ★**視触覚センサのマーカー配列からせん断場・固着/滑り・接線力を読む**(新モジュール `tacslip` 20 op、台帳 `tacslip`(opsdrive)、PoC
  `poc_tacsim_marker_shear`、wing_metrology): 物理シミュ × Fullseye 系列 第 2 弾の第 2 本(第 1 本 = `tacsim`、法線荷重)。真値は 2 系統 ——
  **閉形式**(Johnson, *Contact Mechanics* 1985: Cattaneo 1938 / Mindlin 1949 の部分滑り §7.2 —— 固着円 c/a = (1 − Q/μP)^{1/3}、q = q′ − q″、
  δx = 3μP(2−ν)/(16Ga)[1 − (1−Q/μP)^{2/3}]、kt = 8Ga/(2−ν)、固着円内の表面変位は一様; Hertz 形接線トラクションの円内解 式 3.91; 法線荷重の半径変位
  式 3.41b; Cerruti の点荷重解 式 3.22)と、**有限要素の節点変位**(有限厚ドーム状ゲル、Robo-Touch/Taxim リポジトリ同梱、MIT。`FULLSEYE_TAXIM_DATA`
  があるときだけ、repo には入れない)。自分で作ったのは 3 つ: 接触円の**外側**の接線変位(閉形式が無い)を画素平均の Cerruti 核(中心画素は解析積分
  4h ln(1+√2))で FFT 畳み込み —— 円内の 3.91 と ūx 0.017 %・固着円の一様性 std 0.006 %; 任意の固着半径の場を**相似則** g(x) − (c/a)²g(x·a/c) で
  出す逆算模型(畳み込み 1 回、真の変位で c/a 0.001; c/a 格子の線形補間は 0.01 ずれて捨てた); 変位で中心を移してから描くマーカー像(補間しない)。
  被験者は既存 op: `blob2d.blob_label` / `blob_features`(重心)、`pivops.piv_cross_correlate`(窓相関、第 2 実装)、`backends_subpix` の副画素極値、
  `backends_tactile.tac_shear_field`(別被験者)、`measure.fit_circle`。門 20 本(門だけ 2.8 s): ∫q dA = Q、dδx/dQ(0) = 1/kt、計画書の錨 70.5 µm、
  ūr(a)/δ = 2(1−2ν)/(3π(1−ν)) = 1.6 %、重心の往復(重み 0.003 px、二値 0.16 px)、追跡 RMS 0.007〜0.010 px(Q/μP 0.25〜0.9、961/961)、
  逆算 Q/μP 誤差 0.026 → 0.007・c/a 0.011・Q 0.4〜0.9 %、**μ と Q は G・ν・a 既知なら別々に決まる**(計画書の「比でしか決まらない」を訂正)が
  μ の誤差は c/a の 2c/(1−c²) 倍(10.2 → 1.2 %)、全滑りで核が消える、指数 0.341、エントロピー(Yuan 2017)単調、`tac_shear_field` は固着/滑りを
  分けない(核 0.043・環 0.039)、FEM は r·dz が 1/r から 2 倍外れる r½ = 2.27 mm(有限厚)・dx(θ) は Cerruti の A + B cos²θ で ν 0.49〜0.51・
  r = 3 mm では比 2.4 > 半空間の上限 2。正直に: 半空間・小変形・剛体球・Coulomb・準静的、μ は低 Q で決まりにくい、FEM は点荷重状で荷重不明
  (形の比較のみ、dz ケースにも dy/dz 0.25 の非対称)、相関と最近傍は |u| ≥ ピッチ/2 を測れない(対応は「視野の縁 = 遠方場」の前提)。
  **踏んだ罠**(全部門に固定): 規則格子に相関を当てると格子周期でエイリアス(8 px 格子を 5 px ずらすと −3 px、多段 64→32 は ±8/±16 に飛ぶ、
  ジッタ格子なら正しい)—— 対応は視野の縁から連続性で伸ばす; 半径 2 px の円盤の重心は ±0.03 px の pixel-locking が格子共通モードになり c/a を
  0.02 ずらす(半径 2.5 px + 反復ガウス重み σ = 半径で 0.004 px、剛体シフト項は 1/r の尾と縮退して逆効果); ūr の最大は縁でなく r = 0.93a
  (ūr(a) の 1.022 倍); 滑り環で隣接間隔が 8 → 6 px に縮み低しきい値の縞が繋がる(距離変換で本体へ割り当て)。δx_full ≈ マーカーピッチは
  最悪の組(実機設計はピッチ > 2·δx_full か非周期配置)。
- ★**知覚指標 FSIM / FSIMc / GMSD / VIF を外から来た真値で 4 桁一致させる**(新モジュール `iqafsim` 7 op、台帳 `perceptual`(opsimgmetrics)、
  PoC `poc_iqa_fsim_gmsd_vif`、wing_imaging): IQA 第 2 弾。第 1 弾(2026.194)が「未実装で公表値だけ表に」していた FSIM / FSIMc / VIFP を numpy + scipy
  だけで実装し、配布物に無い GMSD も足した。一次情報 = Zhang, Zhang, Mou, Zhang 2011(FSIM、DOI 10.1109/TIP.2011.2109730)、Kovesi 1999(位相一致。公開コードは
  MIT なので雑音しきい値の経験則はそこから)、Xue, Zhang, Mou, Bovik 2014(GMSD、10.1109/TIP.2013.2293423)、Sheikh & Bovik 2006(VIF、10.1109/TIP.2005.859378)。
  FSIM 作者コードは研究・教育目的のみなので移植せず論文の式から(定数が §IV-A と同じことは確認)。真値 3 段: 作者値ファイル 3,000 行と行ごと
  **max |差| 5.0e-5 / 5.0e-5 / 6.8e-5**(4 桁の丸め幅内)、論文 Table 4/5 の順位相関 4 桁(Full と 7 部分集合 —— 作者と同じ 4 桁丸めで Δ 0.0000、
  丸めない値で FSIM 0.8008 / 0.6295・FSIMc 0.8510 / 0.6665・VIFP 0.6080 / 0.4560)、GMSD は二次資料(Nafchi ほか 2016, arXiv:1608.07433v4)の
  |ρ| 0.8044 / 0.6339 に 0.0006 / 0.0005。**入力の規約は実測で特定**: FSIM.txt と VIFP.txt は Y′ limited(16–235)の灰色画像、FSIMc.txt は色 → YIQ
  full range —— FSIM.txt は FSIMc 計算の中の FSIM 成分ではない(色画像の Y で測ると max 0.0318 ずれる)。`metriccontract.DIRECTIONS` に fsim / fsimc /
  vifp = higher、**gmsd = lower**。既存 `phase_congruency`(モノジェニック版)と区別して `phase_congruency_pc`(第 2 実装として相関 0.66 を門に)。
  正直に: 4 桁一致は規約を同じにしたからで性能の話ではない、GMSD は作者値が無く二次資料との照合だけ(1 段低い等級)、steerable 版 VIF(論文の「VIF」
  0.677)は未実装、歪み 16–18 は 4 指標とも弱く彩度変化では輝度だけの 3 指標が崩れる。踏んだ罠: scipy の `convolve2d(..., 'same')` は偶数核で半画素
  ずれる(2×2 平均が別の答え)、F = round(1.5) は 0 から遠い側、PC の ε は単位ベクトル化だけに入れる(分母に足すと利得不変が 3e-5 崩れる)、GMSD は
  MOS と負の相関(公表表は |ρ|)、論文の 4 桁表は作者の 4 桁丸めの txt から計算されている(丸めで歪み 18 の 106〜122 組が同順位になり New / Color が動く)。
- ★**視触覚センサ(弾性膜 + カメラ)の合成と逆算**(新モジュール `tacsim` 14 op、台帳 `tacsim`(opsdrive)、PoC `poc_tacsim_elastic_membrane`、
  wing_metrology): 物理シミュ × Fullseye 系列の第 2 弾。真値は閉形式 2 系統 —— 弾性接触 = Hertz(Johnson, *Contact Mechanics* 1985: a³ = 3FR/4E*、
  δ = a²/R、p = p0√(1−r²/a²)、半空間の表面変位は内側 δ − r²/2R・外側 式 3.42a)、光学 = Woodham 1980 のフォトメトリックステレオ N = L⁻¹I +
  Frankot-Chellappa 1988 の積分(弾性膜を 3 色の方向照明で撮り 1 枚で法線を読む原理は Johnson & Adelson CVPR 2009)。導出したのは外側解の
  **半径方向スロープの閉形式** (2/πR)[r arcsin(a/r) − a√(1−a²/r²)](r = a で a/R に連続、数値微分と 1e-7)と、それを法線場のスロープ分布に
  1 パラメータ a で当てる逆算(高さの積分を通らないので FFT 積分の振幅減衰・有限窓・オフセットの影響を受けない)、δ の 1D 積分に Boussinesq の
  遠方場 ū_z ≈ F/(πE*r) の裾 r_max·s̄(r_max) を足す窓打ち切りの補正。門 17 本: 当てはめ経路 a ≤ 0.3 %・F ≤ 0.8 %(0.02〜0.12 N)、δ 経路
  δ ≤ 0.9 %・F ≤ 1.3 %、模型なしのリング(方位角 72 本の副画素ピーク → measure.fit_circle)は分解能の予測 −0.7 px/a どおり内側(a = 9〜16 px で
  −8〜−5 %)、a ∝ F^{1/3}(指数 0.333)、窓打ち切りの不足が閉形式 ū_z(r_max)/δ = 4.7 % と 1 pt 以内、ambient 項を引かないと δ が
  ambient/sin(仰角) = 3.7 % 低い、仰角の 15° 較正ずれは斜面だけを壊す(平坦域は方位対称で無傷)、雑音 σ = 0.03 でも F 5 % 以内、
  球・円柱・直線エッジ・スタンプの往復(円柱の幾何接触半幅 √(2Rd − d²))。正直に: 小変形 Hertz(δ/R ≈ 0.09)、Lambertian・影なし・鏡面なし、
  半無限の膜、粘弾性・マーカーなし。踏んだ罠: |∇h| のしきい値の帯は非対称なカスプで 9 % 内側に寄る、FFT 積分は深い局所のへこみを 13 % 減衰、
  ambient 項が法線を 3.7 % 寝かせる(実機の参照フレーム較正に当たる引き算が要る)。
- ★**柔らかい手首のペグ挿入**(新モジュール `pegsim` 18 op + mujoco の facade 9、台帳 `pegsim`(opsdrive)、PoC `poc_pegsim_insertion`、wing_geometry):
  物理シミュ × Fullseye 系列の第 1 弾。真値は 2 つの外から —— 定理 = Whitney 1982 の準静的幾何(原著は有料で未読、著者本人の MIT OCW 2.875
  Class 3 スライドの式: 二点接触 l/d = c/θ、θ_m = √(2c)、くさび θ > c/μ、かじりの平行四辺形 λ = l/(2rμ))、接触 = MuJoCo。二点接触の深さは
  3-D の円柱で厳密に l tan θ = 2R − r(cos θ + sec θ)(導出、l sin θ ≈ 2c_r が 4 次まで)、真の姿勢から接触点数を幾何だけで予測する第 2 実装、
  手首 RGB-D 1 枚から穴中心(反エイリアスの縁 → 板の平面 → 円)とペグ先端(既知半径の円柱 + 影の端)を 3-D で読む計測、真値つきの合成 RGB-D
  (解析的レイキャスト、mujoco 不要)。門 23 本: l₂ sin θ = 0.3977〜0.3999 mm、mj_geomDistance の l₂ は閉形式と 0.07 mm 以内、挿入の二点接触の
  始まりで l sin θ = 0.400 mm(走行ごとに 0.4003〜0.4004)、8 姿勢で穴中心 0.18 px(自由な円)/ 0.045 px(治具の半径)・相対ずれ 0.024 / 0.010 mm、サーボ 7 回で 2.24 →
  0.034 mm、格子は補正なし 1 mm まで(面取りの許容 1.2 mm)・補正あり 12 / 12。正直に: 先端の軸方向は 0.50 px(0.3 px 未達)、接触点数の
  生の一致 0.69(±1 で 0.96)、剛体 + ばねの手首。踏んだ罠: MuJoCo の MSAA(offsamples=4)の depth は画素中心でなく**サンプル 0 の位置
  (−0.125, +0.375) px** の深度(傾けた平面で実測 → depth は offsamples=0 で別コンパイル)、円柱の既定 28 スライスで半径が 0.04 mm 内側
  (numslices=128)、2-D の長方形近似 D = d/cos θ + l tan θ は θ = 6° で 0.5 mm ずれる。
- ★**公開の正解で画質指標を測る**(新モジュール `iqatid` 11 op、台帳 `iqa`(opsimgmetrics)、PoC `poc_iqa_tid2013`、wing_imaging): 真値を外から持ち込む画像側の
  第 1 弾。TID2013 の 3,000 枚 × 971 人の MOS と、作者が同梱した 14 指標の値・公表の順位相関表を門に。作者の輝度規約 = BT.601 limited-range の整数 Y′
  (実測で特定)、平均順位の Spearman と τ_b。Fullseye の PSNR(RGB)は作者の PSNRc と 4 桁一致、SSIM(Y′)は 0.000051、順位相関は公表 0.640 / 0.637 を
  0.001 以内で再現、作者値 14 本を 0.0005 で再現。門 21 本。正直に: 4 桁一致は同じ原実装の規約を踏んだからで SSIM の性能の話ではない、FSIM / VIF 等は未実装、
  画像と MOS は repo に入れない(研究・教育目的のみ)。踏んだ罠: bsdtar(Windows の tar.exe)は RAR4 を開けるが BMP 200 本を壊す → 配布物の CRC で全数照合して
  7-Zip で差し替え(「展開できた ≠ 中身が正しい」)、作者は完全一致を 100000.0 と書く、参照 I12 の 28 画素が丁度 .5 で丸めの向きが食い違う。
- ★**他人の場面 × 自分の運転手 × 他人の採点器**(新モジュール `drivecommonroad` 10 op、台帳 `commonroad`、PoC `poc_driving_commonroad`、wing_geometry):
  ユーザーの「自分でトラップ作って自分で攻略する形は限界がある」→ 真値・門・被験者の 1 つを外から持ち込む第 1 弾。場面 = CommonRoad(TUM、BSD-3)の
  公開シナリオ、採点器 = TUM drivability-checker(WSL、`tools/check_solution_json.py` が合否を JSON に)、自分のものは運転手(縦 IDM + pure-pursuit +
  停止線、KS 運動学 後軸・RK4・BMW_320i)だけ。2020a XML の自前読み書き、採点器の第 2 実装(実現可能性 2 cm・SAT 衝突・道路境界)。門 22 本。
  ZAM_Tjunction は IDM の既定では対向車と衝突し、gap acceptance の sweep 14 回目で公式 valid true(148 state)、負の対照は公式も衝突 → 自前と公式が
  正負で一致。正直に: 譲る運転なし、a_lat 8 は高い、公開 2020a に信号・停止線が無く規則の採点は合成のみ、公式の合否は WSL の JSON が正。
- ★**実在の日本の町を自前の世界に建てる**(新モジュール `drivejapan` 15 op + `driveplateau` 7 op、台帳 `japan`、PoC `poc_driving_japan_town`、
  wing_geometry): ユーザーの「出来れば日本のマップでやりたい」。外部シミュレータの同梱マップは欧米の町なので、**道は OpenStreetMap、建物は
  国交省 PLATEAU、道具立てと規則は日本のもの**で自前に組む。道路の形は幅つき線分のラスタ和集合を `contours_xld` の境界追跡でループにし
  (面積 = 画素数 × step² が厳密)、穴 = 街区に歩道と縁石。一時停止 330-A(一辺 80 cm)・停止線(45 cm)・路面文字「止まれ」(交通規制基準
  図例(1): 240 × 80 cm × 3 字、字間 1 m、縦表示)・日本式の横断歩道(進行方向に平行な 45 cm の縞)・踏切警標・電柱・カーブミラーを規格の
  寸法で置く。最短路(一方通行を守る)を左の車線中心に寄せ、信号・一時停止・踏切を停止線にして `town_run` で通して走る(`town_run` /
  `town_checks` が "route" 入力を受けるようになった。停止線の kind に `stop_sign`)。`driveworld.LABELS` に 14 building / 15 sidewalk /
  16 pole。`tools/plateau_fetch.py` は数 GB の配布 zip から必要な CityGML だけを HTTP Range で取り出す(2.5 GB の zip から 26 MB)。門 24 本、
  実データ(銀座 0.7 × 0.6 km、OSM 586 辺・街区 122・PLATEAU 852 棟)で 461 m を停止 7 回で走って ok。
  正直に: 幅は OSM にタグが無い辺(6 割)が種別の既定、他車・歩行者・現示なし、字形は略字形、地盤は平ら。データは repo に入れない
  (`FULLSEYE_OSM_DATA` / `FULLSEYE_PLATEAU_DATA`)。図の出典: © OpenStreetMap contributors(ODbL)/ 国土交通省 Project PLATEAU。
  見送り: AWSIM(西新宿の実在マップ)は地図資産が CC BY-NC で商用不可、CARLA に日本の町を作るのは Unreal Editor のビルドが要る。
- ★**町を 1 つに組む**(新モジュール `drivetown`、台帳 `town` 8 op、PoC `poc_driving_town`、展示 wing_geometry 2026.191 —— 運転記事に回を書くまで展示館に置く): 集大成の土台。教習所の要素
  (:mod:`drivecourse`)を**自動で継ぐ**(要素 k+1 の entry を要素 k の exit に合わせる閉形式の配置 p = target ∘ entry⁻¹、0.05 m の食い込み —
  poc_driving_school の私的な tf / ahead を公開 op に)、既定の町 9 要素 235.1 m、1 本の中心線、流入車線の停止線、先の停止線を止まっている
  先行車と見なす IDM の縦だけの通し走行、通しの採点(停止位置・|a|・∫v dt = s・停止回数・制動距離 ≥ v²/2b)、既存 `crossing_stop_check` を
  実際に呼ぶ、同じ指令を `long_simulate`(RK4)に渡した第 2 実装、教則 159 場面の台帳の category × status の集計。
  ユーザー指摘で足した 2 つ: **踏切の設備**(遮断機つき警報機 2 基・遮断かん・踏切の板・列車 4 両。drivecrossing の状態機械 警報 → 降下 → 遮断 → 上昇で
  動き、警報中に着けば上がるまで待つ: 発進 65.50 s ≥ 上昇完了 65.45 s、警報中に踏切面にかかった時間 0)と **法規パック** `town_rules`(JP = 左・踏切は
  常に停止 + 確認(33 条 1 項)/ US・DE = 右・警報中だけ。JP は 2 回停止、US/DE は列車なしなら 1 回、右側通行の停止線は交差点中心の鏡像。
  **JP 以外は一次資料を確認していないので verified False** と表に出す)。門 38 本。
  正直に: 横は中心線に貼り付け、信号は「2 秒待てば青」の規則、他車・歩行者なし。踏んだ罠: 路面格子 4 m のまま車載カメラを置くと描画器が
  カメラの升を落として画面の下に空の帯が出る(`ground_step=2.0`)、坂の上に乗ると斜面メッシュが同じ理由で消える(坂の手前のコマで見せる)。
- ★**CARLA の橋**(新モジュール `carlabridge`、台帳 `carla` 25 op、PoC `poc_carla_bridge`、展示 wing_geometry): 著者の発案「一番リアルに近い環境に、
  今までの技術を駆使した完成形を載せたい」→ 環境は両方(自前の世界 + 外部の高写実シミュレータ CARLA 0.9.16、コード MIT・アセット CC-BY)。
  集大成の最初の部品は 2 つを**同じ規約**で結ぶ橋 —— 左手系 → 右手系の鏡映(R_f = M R_c M、y と yaw の符号が反転)、CARLA のカメラ(+x を見る)
  → render3d のカメラ(−z を見る)、主点の 0.5 画素(画素の角 vs 中心)、24 bit の深度の復号式(往復 ≤ 1000/(2²⁴−1) m)、29 タグ → 14 ラベル。
  **numpy だけで動き、CARLA のパッケージもサーバも要らない**(撮影記録 npz は repo の外、FULLSEYE_CARLA_DATA で場所を渡す)。門 14 本:
  回転行列が CARLA の客体の `get_matrix` と一致(焼き込み 3 件)、カメラ姿勢 = look_at、記録の往復(自前の世界 → CARLA の規約 → 描き直し)が
  画素単位で同じ、記録の姿勢から閉形式で出した後ろ面までの距離と深度の中央値が CARLA で全コマ +0.10 m・自前の描き直しで ±0.3 m、
  車の画素数 ∝ 1/d²(両対数の傾き −1.94 / −1.99)、画素数の比 0.90〜1.08。正直に: CARLA の真値そのものは検証できない —— 確かめたのは規約が
  可逆なことと閉形式との一致で、**一致は正しさの証拠ではない**(両方が間違っている可能性)。
- ★**工場・倉庫の AGV の群れ**(新モジュール `agvfleet`、台帳 `agv` 13 op、PoC `poc_agv_fleet`、展示 wing_industrial 2026.189):
  著者の発案「製造業でよく使われる AGV 系は全然やってないな」「技術課題を調べて PoC してみましょう」。床の格子(Kiva 型)の上の
  複数台の経路計画 —— CBS(総コスト最適)・焦点探索の CBS(最適の w 倍以内)・全台を 1 つの状態にした結合 A*(第 2 実装)・
  優先度付き計画(不完全)—— と、遅れても詰まらない実行(行動依存グラフ ADG、Hönig ら 2019)、計画を VDA 5050(v3.0.0)の order にして
  仕様の規則で検査する部品。衝突は同じマス・すれ違い・**追従**(前の車が出た瞬間に入る)の 3 種類で、追従を禁じないと輪になって
  回る計画が「衝突なし」になり ADG で詰まる。門 10 本: CBS = 結合 A* の最適値 40 / 40、焦点探索 ≤ 1.3·最適 40 / 40、優先度付き計画が
  どの順でも解けない実例(CBS と結合 A* は総コスト 9)、12 台を遅れ p = 0.3 で 1000 通り実行して ADG は衝突 0・デッドロック 0、
  VDA 5050 の規則の違反 0 と壊した sequenceId を落とすこと。**素朴な実行(次のマスが空いていれば進む)は 641 / 1000 が詰まったが、
  うち 640 は着いて居座る車が通路を塞いだもので、待ちの閉路は 1 件だけ** —— 「デッドロック = 輪になった待ち」と思って閉路検出だけ
  入れても、ほとんどの詰まりは残る。CBS が「時刻 0 に出発マスに居るな」という満たせない制約で同じ経路を返し木を育て続けた欠陥を、
  結合 A* との比較で見つけて直した(回帰の門 `tests/test_agvfleet.py`)。正直に: 1 手 = 一定時間の格子の離散モデルで、加減速・旋回・
  車体の大きさは入れていない。
- ★**文献層(RAG の Tier 3)に運転の 2 分野**: `docs/literature/driving_simulation.md`(運転のシミュレーションと評価、OpenAlex 1,197 本・
  62 クラスタ・代表論文 356・op リンク 433)と `sensor_simulation.md`(カメラ・LiDAR・レーダーの模擬、704 本・56 クラスタ・311・426)。
  シナリオ試験・重要度サンプリング・天候・3DGS・EMVA 1288・ローリングシャッターなどのクラスタから、`opsdrive` とセンサー系の op へ落とす。
  - ★**テーマ → op の表を分野ごとに分けた**(`THEME_TABLES`)。共通の 1 枚に足すと、運転の「digital twin」が製造の予知保全の op に当たる。
  - ★**出荷済みの文献層の代表論文が全部「— (n.d.)」だった**: corpus2skill が葉へ写すときに Authors / Date / URL を落とし、「新しい順」も
    日付なしで並んでいた。葉の Source が指す元ファイルから欠けた欄だけを補う(パスは書かない)→ 製造の 3 分野も著者・年・日付順で作り直した。
  - 要約は corpus2skill の LLM 段(API キーなし)の代わりに Claude のサブエージェントが書き、上位クラスタの Navigation 節は機械で足した。

- ★**見たもの・試したものを少ない手数でコードへ(Studio ⇄ Python エディタ)。** 台帳 op の実行窓に「エディタに差し込む」
  (見本の作り直しまで含む**そのまま走るスクリプト**をカーソル位置へ。import は無いものだけ先頭に)と「履歴をスクリプトに」
  (「直前の結果」で繋いだ手順が `result = …` の連なりで走る)。Python エディタに補完が無かった → `fs.ledger.` / `fs.` の後で
  名前の候補(Ctrl+Space)、台帳の op を選ぶと `dem_slope(dem, cell_size=)` のように**データ引数と必須引数の形**を入れて最初の
  空欄へ。op 名の上で右クリック / Ctrl+Shift+L でその op の実行窓へ。コマンドパレット(Ctrl+P)に `ledger: 名前` で全台帳 op。
  門: 差し込んだコードと履歴のスクリプトを実際に exec して走ること、import が増えないこと、パレットを実際に打って開くこと。
  メイン画面の画像の右クリックにも「パイプラインをコードとしてエディタへ」(Ctrl+Shift+E、開いている画像を読んで走る)と
  「この結果を台帳の op へ…」(実行窓の画像入力に、見ている結果が最初から選ばれる)。
- **opassist の見本に flow2d が無かった**ので、PIV 台帳の flow2d を取る op が見本では全滅していた → 渦 + 一様流の場を足し、
  PIV 26 op 中 21 が見本のまま走る(残り 5 は op ごとの見本の都合)。実行窓の抜き取り 60 本では 26 → 27。

- ★**Studio から台帳の op を押して試せるようにした(Tools ▸ Run a ledger op…、Ctrl+Shift+L)。** Studio が走らせられたのは 2-D の
  進化 op だけで、台帳の ~1,700 op はヘルプの表を読めても「CLI から実行してください」だった。`opassist.param_spec` の型から入力欄
  (整数・実数・真偽・選択・行)を組み、データ入力は見本(合成)/いまの画像/直前の結果(op を繋げる)から選ぶ。実行すると絵と中身、
  **同じことをする 1 行の Python**(MATLAB のコマンド履歴)を出し、「値を変えたら自動で再実行」で探れる。読めない値は既定値に黙って
  戻さず理由を出す。門: 窓で走るかどうかが「見本を直接 op に渡した結果」と一致(行列の見本を文字にして読み戻せず、窓だけが落とす
  ケースがあったのを直した)。見本のまま走るのは実測 60 本中 26 本で、残りは opassist の見本の限界(印字のみ)。
- ★**結果ビューが描けない結果を描くようにした。** `(2, h, w)` の flow2d を "color" と判定し、描けずに**前の画像が残って**いた。
  1-D 系列と表は「Nothing to display」。いまは flow2d = 色相図 + 矢印図、系列 = 折れ線、表 = 同じ長さの数値の欄を重ねた折れ線
  (横軸は `t` / `x` / `freq` …)、RGBA = 白地に合成、複素数 = |z|。空の配列は IndexError、4 次元以上は先頭の 1 値を
  「スカラー」と見せていたのも直した。描画は `examplefig.render_plot`(`save_plot` から絵だけを切り出した)。
- **ショートカットの重複**: Ctrl+Shift+O が Open pipeline と Image Viewer の両方に付き、Qt はあいまいなキーを**どちらも発火しない**。
  Image Viewer を Ctrl+Shift+I に移し、ウィンドウの全アクションでキーの重複を数える門を足した(元の割り当てに戻すと名指しで落ちる)。
- STUDIO_GUIDE(6 言語)に節「台帳の op を押して試す」と結果ビューの見せ方の表。新しい UI 文言 24 本を 5 言語に。

- ★**矢印図と流線が無かった(MATLAB の `quiver` / `streamline` / `streamslice`)。** `flow2d` の出口は色相図と LIC だけで、
  LIC は前後を落とす。`mathops.ode_vector_field_grid` の docstring は「quiver・streamlines で描ける」と書いていたが、どちらも
  存在しなかった。PIV 台帳の `visualise` に 3 op を足した: `piv_streamlines`(RK4 + 双一次補間、種を省くと Jobard–Lefer の
  等間隔配置、線ごとに止まった理由)、`piv_quiver`(最長の矢印 = 間隔の 0.9 倍の自動倍率)、`piv_streamline_image`(矢じりつき)。
  門は定理(`tests/test_piv_flowlines.py` 19 本): 剛体回転の流線は円(1.2e-6)/流れ関数は流線上で一定(8e-5)/別の線は
  `d_test` より近づかない/取りこぼしは証明できる上限 `(1+√2/4)·separation` 以内/描いた矢印の主軸と矢じりの側。
  RK4 を Euler に、予備の種を空に、衝突判定を無効に、の 3 通りに壊すと、それぞれ別の門が落ちることを確かめた。
  例 `piv_field_analysis_tour.py` 節 10: Lamb–Oseen 渦の流線が円(4.0e-4)、色相図・LIC・矢印図・流線図の 4 面図。
  - 描画は矢印 1 本ごとに外接矩形だけを塗る(`annotate.arrow` は 1 本ごとに画像全体をなめ、流線 33 本で 2.9 秒 → 0.24 秒)。

- ★★**Laplace 変換の系統が 1 本も無かった。** 「フーリエ系は色々あるのにラプラス系は無いのでは」という指摘から全層
  (op 2,590 + facade 3,274 名)を綴りを変えて引き、0 本を確認(`laplace` op は HALCON のラプラシアン、
  `transfer_function` は周波数領域の H(f))。同じ棚卸しを 4 分野に広げ、「有名な数学なのに op に無い」優先度 A を 25 件洗い出した。
  第 1 陣として math 台帳に **`transform` カテゴリ 9 op** + `fs.laplace_inverse_func` を足した(`mathtransforms.py`):
  Abel(前向き・逆 2 経路)、Hankel(quasi-discrete、核が対合)、s 領域の極零・Bode・インパルス/ステップ応答
  (拡大行列の指数関数で厳密)・Tustin・固定 Talbot の数値逆ラプラス。門は閉じた式だけ(`tests/test_mathtransforms.py` 16 本)。
  - ★**逆 Abel の「殻剥きは雑音に強い」は半分しか正しくなかった**: 雑音の誤差は微分が `1/dr`、殻剥きが `1/√dr` で増え、
    **標本数で優劣が逆転する**(n=60 では微分、n=960 では殻剥き)。片側だけの主張を書いた docstring を両向きの門で直した。
  - 例 `examples/transforms_tour.py`: 炎の断層化・円い穴の Airy・2 次系の減衰比と Bode・Talbot の M と丸め。
- ★**次元を上げた 3 op(画像・3-D が主役)**: `abel_inverse_image`(炎の写真の各行を逆 Abel → 断面画像、左右の非対称を
  `asymmetry` で報告)、`abel_revolve`(断面を軸のまわりに回して 3-D ボリューム)、`gauss_cubature`(Gauss–Legendre の
  テンソル積で 2-D/3-D の箱の求積)。門: ガウスの塊の写真から断面が 1e-2 で戻る / 3-D を横から足し直すと写真に 2e-3 で戻る /
  求積は軸ごとに 2n−1 次まで厳密。transforms_tour に「写真 1 枚から 3-D へ」(水平断面に外側の殻が輪として現れる)。
- ★**本物の NURBS 4 op(重みつき、制御点を通らない)**: `nurbs_curve`・`nurbs_circle`・`nurbs_surface`・`nurbs_revolve`
  (Piegl & Tiller の定義どおり、Cox–de Boor + 同次座標)。門: 重み 1 なら scipy の B スプラインと 3e-16 で一致 / 9 点の
  2 次 NURBS が円そのもの(半径のずれ 9e-16、隅の制御点は円の外 (√2−1)R で曲線は通らない)/ 射影変換と可換 / 回した球と
  トーラスが丸め誤差で厳密 / 重みを上げると単調に寄る。geometry_tour に「隅の重みを 1/√2 にした時だけ円」の図 2 枚
  (普通の B スプラインは隅の向きで最大 1.061 に膨らむ)。
- ★**係数を返す直交変換と瞬時周波数 5 op**: `dct_transform`(N 次元の正規直交 DCT)・`wavelet_filters`(Daubechies dbN を
  スペクトル分解で構成)・`dwt_transform` / `dwt_inverse`(多段・N 次元)・`hilbert_analytic`(解析信号・包絡線・瞬時周波数)。
  既存の `xsp_dct`・`xmh_haar`・`xsp_hilbert_env` は「画像 → 見せる画像」で係数も逆変換も無かった。門: DCT が定義式の行列と
  一致 / db1〜db8 の直交性と消失モーメント・db2 の閉形式 / 1-D・2-D・3-D で Parseval と完全再構成 / H[cos] = sin・Bedrosian。
  図: 係数 5% の圧縮(DCT は縁に波紋、ウェーブレットは縁に留まる)と「0.5% では DCT が勝つ」逆転、消失モーメントの成功と失敗、
  チャープの瞬時周波数、包絡線が戻る時と戻らない時。
- ★**学生が最初に出会う分解 4 op**: `mat_lu`・`mat_qr`・`mat_cholesky`・`mat_eig`(一般の行列、複素)。LU/QR は HALCON 名
  `decompose_matrix`・`orthogonal_decompose_matrix` でしか呼べず、索引でも台帳でも「配管」扱いだった。失敗例を同じ op に:
  ピボットなしの LU(増大率 1e20、残差 1.0)、古典 Gram–Schmidt の直交性の損失 ε·κ²(κ = 1e9 で崩壊)、Jordan ブロックの固有値が
  √ε で動く(κ(V) で報告)。numerics_tour に「同じ QR でも作り方で崩れ方が違う」の図。
- ★**Chebyshev 補間の N 次元版 2 op**: `chebyshev_coeffs_nd`(テンソル積の Lobatto 格子 → DCT-I で係数)・`chebyshev_eval_nd`
  (散在点か格子で評価)。門: 多項式の厳密再現、係数の減衰が Bernstein の楕円 ρ と 6 桁一致、3-D のスペクトル収束。
  numerics_tour に「2 次元の Runge 現象」(等間隔 25×25 は誤差 8e5、Chebyshev は 8e-3)。
- ★**`hankel_image`**: 軸対称な画像の 2-D フーリエ変換を動径の分布 1 本の Hankel 変換で(中心は明るさの重心、軸対称からの崩れを
  `asymmetry` で報告)。門: 円板 → Airy、ガウスの自己双対、2-D FFT の断面と一致、楕円で単調に増える非対称度。transforms_tour に
  「円い穴の写真から回折像」。★下書きの docstring に「周波数を細かく取れる」と書いたが、刻みは FFT と同じ 1/(2·半径) —— 削った。
- ★**Studio: ドラッグ・アンド・ドロップと画像ビューア**(ユーザー要望): 画像 1 枚 = 入力に、複数枚やフォルダ = 新しい
  **Image Viewer**(File ▸ Image Viewer…、Ctrl+Shift+O: 一覧・ホイールで拡大・画素の値・情報・ヒストグラム・「入力にする」)、
  `.py` = Python エディタのタブ(エディタに落としても開く。以前はパスが文字で貼られた)、`.json` = パイプライン、
  点群・メッシュ・3DGS・医用ボリューム = 3-D ビューア、動画・アニメーション GIF・HDF = Video cube、`.npy` は形で振り分け。
  以前は 1 本目しか見ず `.py` は「未対応」だった。**ASCII とバイナリの両方**を門で固定: PLY(ASCII / LE / BE)・STL・PCD。
- ★**運転の世界を歩くヒューマノイド**(新モジュール `drivehumanoid`、台帳 `humanoid` 4 op + facade `humanoid_walk_clip`):
  著者の発案「人の代わりにヒューマノイドも何種類か擬似的に歩かせる」「計算コストを下げられるなら手段は問わない」「当たり判定は
  そこまで精密でなくていい」「物体ごとの描画をマスク付きで作っておく」「正確な物理が要るのは車、他はそこまで要らない」。
  実測: Menagerie の人型 1 は見た目のメッシュ 39 万三角形で、3 体置くと 1 コマ 0.066 → 1.5 s。3DGS(物体ごとの上限 1,000〜30,000)は
  0.74〜3.2 s でメッシュより遅かった(時間は「ガウシアン × 覆う画素」で決まる)。採った手: 関節の役割を**名前でなく体の形**から
  決める手続き的な歩行 1 周期(人型 7 機種、名前は left_hip_pitch / LL_HFE / leg_left_3 とばらばら)、
  格子で間引いたメッシュ(LiDAR・深度用、ずれ ≤ √3·格子幅、消えた geom の数も返す)、向き 16 × 位相 12 のマスク付き事前描画
  (カメラ用)。10 体の 1 コマ: 事前描画 0.96〜1.10 倍・間引き 1.23〜1.44 倍・精細 4.5〜6.7 倍(地面だけ比)。当たり判定は外形の箱。
  - ★**門が 1 件捕まえた**: 最初の版は周期内の前進を形の側でも差し引き、置く側と 2 重に引いていた(支持脚の滑り = 歩幅そのもの)。
    直すと事前描画と直接の描画のマスクの一致度も 0.81 → 0.98〜1.00 に上がった(像がずれていた)。
  - 正直に: 歩き方は周期の式で重心もバランスも解いていない(擬似)。ほかの 2 機種は向きの判定が合わない・足元に箱が残るので外した。
    Menagerie は repo に入れない(`FULLSEYE_MENAGERIE_DIR`、無ければ PoC のその部分は [skip]、事前描画の門は箱の歩行者で回る)。
  - 例 `examples/poc_driving_humanoids.py`、門 `tests/test_drivehumanoid.py` 10 本。
- ★**Studio のヘルプに「開けるファイル」を機能として書いた**(ユーザー指摘「ヘルプにも機能として書いておいたほうがいい」):
  Help ▸ Files you can open (drag & drop)… が全形式の表(開く先・ASCII / バイナリ・要るパッケージ)を出す。表は Studio が
  実際に使う拡張子の定数から組み立てる(`studio._drop_format_rows`)ので、形式を足せば表にも出る。門は 2 本: 定数の拡張子が
  1 つでも表から漏れたら落ちる / 表の「開く先」と実際の振り分け(`_classify_dropped_paths`)が 1 拡張子でも食い違えば落ちる。
  6 言語の訳(i18n.json)、Quick guide(Shift+F2)に 1 項目、`docs/STUDIO_GUIDE*.md` 6 言語に節を追加。
- ★**Studio: ロボットのモデル + qpos 軌跡を一緒に落とすと再生**(MJCF / URDF + (T, nq) の .npy): 3-D ビューア + コマの
  スライダ + 再生。各コマで mj_forward して組み立て直す(OpenGL 不要)。`sim_source.MuJoCo.scene_mesh(qpos)` を新設(局所
  メッシュを持ち回す)。門: ヒンジ 90° で (1, 0, 0) の球が (0, 1, 0) へ。列の数が nq と違えば名指しで断る。
- ★**Studio の D&D 第 3 陣: 音声**: WAV(stdlib)/ mp3・flac・ogg …(soundfile があれば)を落とすと**音声の窓**: 波形の包絡・
  スペクトログラム(dB、時間と周波数の目盛り)・情報・再生(QtMultimedia)・「スペクトログラムを入力にする」。読み手は既存の
  `dsp.read_audio`(全プロジェクトの棚卸しでは「無い」とされたが Fullseye に在った)。soundfile が無ければ入れ方を名指しして断る。
- ★**Studio の D&D 第 2 陣 + `motionio`(新)**: `read_bvh`(モーションキャプチャ、順運動学まで。門 = 手で計算できる骨格)、
  `read_events` / `events_to_frames`(イベントカメラの x y t p。列の順は見出しか中身で決め、極性の和を保存)。Studio は BVH を
  関節の軌跡(時間の色)、SWC を神経の骨格(種類の色)として 3-D ビューアへ、イベントを Video cube へ、Markdown / SVG を
  新しい文書ビューア(Qt 標準の描画器、依存なし)へ。全 プロジェクトの棚卸しから、依存の少ないものを先に取り込んだ。
- ★**`gs_read_file`**(gsplatnp): 3DGS の INRIA 形式 PLY(ASCII / バイナリ両エンディアン)と `.splat` を読み、中心・色(SH DC)・
  不透明度(sigmoid)・大きさ(exp)・向きを返す。**以前の Studio は 3DGS の PLY を色無しの点群として開いていた**。
- Studio Inspector: dict を返す op が中身に関係なく「輪郭 0 本」と出ていた → 表(欄ごとの形と値域)・組・列で出す。
  Figures タブの GIF が 1 コマ目しか出なかった → QMovie で再生。
- **非推奨(0.5.0 で削除)**: `gen_contour_nurbs_xld`・`gen_nurbs_interp`(`contours_xld2`)—— 名前に反して NURBS ではなく、
  重みなしで全制御点を通る**補間 B スプライン**だった。呼ぶと `DeprecationWarning`、docstring に正体と移行先
  (`nurbs_curve`)を書いた。動作は変えていない。
- ★**離散幾何と位相 6 op(math 台帳 `geometry`、陣 4、最初から 2-D/3-D)**: オイラー標数と種数・角欠損(離散 Gauss–Bonnet)・
  Delaunay(2-D 三角形 / 3-D 四面体)・熱法の測地距離(メッシュ / 画像とボリュームの格子)・トーラスのメッシュ
  (`mathgeometry.py`、門 `tests/test_mathgeometry.py`)。「次元を上げられるなら上げて、画像や 3-D ではそちらが主役」の指示で
  格子版(障害物を避ける歩く距離)と 3-D Delaunay を同じ陣に入れた。
  - ★**自分の実装の欠陥 2 件を門で捕まえた**: 格子の熱法で発散(中心差分)と Laplacian(5 点)を別々に作り、互いの随伴でなかったため
    隅で距離が真値の 0.52 倍に縮んだ → 同じ差分行列 G から作る(誤差が細かくするたびに半分: 0.027 → 0.014 → 0.007)。
    速さのため熱の段を共役勾配法にしたら 3-D の誤差が 0.045 → 0.279 —— 熱は遠くで 1e-30 まで落ち、反復法の絶対誤差が勾配の向きを
    壊した → 熱の段は直接法、定数のずれが無害な Poisson の段だけ CG(10.4 → 5.2 秒、精度は元のまま)。
  - 例 `examples/geometry_tour.py`(八角形に歪む Dijkstra と円になる熱法・球面の収束・トーラスの角欠損の展開図・Delaunay の空円)。
- **図(examplefig.save_plot)**: `aspect="equal"`(MATLAB の axis equal)。縮尺が違うと外接円が楕円に見えた。
- ★**推定と統計の古典 12 op(math 台帳 `estimation`、陣 3)**: Hungarian 割当・ヒストグラムの距離(KL/JS/Bhattacharyya/
  Hellinger/χ²)・仮説検定(対応のある t・Welch・KS・χ² 適合度)・Cramér–Rao 下界・Kalman フィルタ + RTS 平滑化・
  行列の exp/log と SE(3) の exp/log(`mathestimation.py`、門 `tests/test_mathestimation.py` 8 本)。
  - ★**KL ≥ 0 の門で欠陥を捕まえた**: 床(eps)を q 全体に掛けていて、1e-49 の q が 1e-12 に持ち上がり KL(p‖p) = −3e-10。
    床は q がちょうど 0 の所だけに直した。
  - 例 `examples/estimation_tour.py`(貪欲 vs Hungarian・途切れた観測の Kalman・下界に乗る精度・平らな p 値・縮む行列補間)。
- **図(examplefig)**: `save_plot(colors=)` で系列ごとの色(MATLAB の 'Color')、ラベルが空の系列は凡例に載せない
  ('HandleVisibility','off')。線分ごとに凡例と色が並んで読めなかった割当の図で踏んだ。
- ★**FFT では足りないスペクトル推定 5 op(math 台帳 `spectral`、陣 1b)**: Lomb–Scargle(不等間隔の周期図)、
  MUSIC / ESPRIT(部分空間法の到来方向推定)、MDL による波源の数の推定、答えの決まるアレイ入力(`mathspectral.py`、
  門 `tests/test_mathspectral.py` 6 本)。rangedoppler.py が「別の契約」と明記して入れていなかったもの。
  8 素子・ビーム幅 12.7° で 6° 離れた 2 波を、遅延和は 1 つに融かし、MUSIC/ESPRIT は割る。相関した 2 波では割れない(前提の門)。
  - ★**図を見て失敗例の嘘に気づいた**: 最初は「格子の上の欠測を 0 で埋めた FFT」を Lomb–Scargle の対照にしたが、それも正しい周波数に
    峰を立てていた(格子が残れば周期は残る)。本当の失敗の型「時刻を無視して並び順のまま FFT」(峰が 6% ずれる)に差し替えた。
  - 例 `examples/spectral_tour.py`。
- ★**数値計算の古典 8 op(math 台帳 `numerics`、陣 2)**: Gauss 求積・低食い違い列(Halton/Sobol)・Chebyshev 点と
  重心補間・ハミルトン系の時間積分(Verlet/Euler/RK4)・erf/erfc・Bessel(`mathnumerics.py`、門 `tests/test_mathnumerics.py` 19 本)。
  - ★**「良すぎる」結果を疑って 2 件見つけた**: スクランブル無しの Sobol の積分誤差の傾きが −2.2 と出たのは、被積分関数
    sin(πx) と点列がどちらも 0.5 に対称で打ち消し合っていたため(非対称な関数では −1.0)。RK4 のエネルギー誤差が Verlet より
    小さいのは短時間だけで、時間に比例して増え dt=0.2 では t≈2300 で抜かれる(dt=0.1 では約 18 万歩目で、最初の門の時間に入らなかった)。
  - 例 `examples/numerics_tour.py`: Runge 現象・位相空間の渦巻きと輪・エネルギー誤差の包絡・乱数と Sobol の点と傾き・ぼけた縁。
- **図の表現力(MATLAB に近づける第一歩)**: `examplefig.save_grid(vrange=)` で色の範囲を固定(`clim`。既定の 1 枚ごとの
  正規化は誤差 0.002 の差の図も真っ赤に見せていた)、`save_plot(styles=)` で破線・点線(真値・参照線は破線に)、
  凡例を**データの線の画素を最も隠さない隅**へ置き、どの隅でも隠すなら軸の外(右)に出す(`legend('best')` / `'eastoutside'`)、軸名の帯が x 軸の目盛りの数字を隠していたのを直した。

## 0.3.0 — 2026-10-03

### 破壊的変更(Breaking)

**op は 1 本も消えていない**(OP_INDEX 2,187 → 2,590、消失 0)。変わったのは返り値の
**数値と型**で、ほとんどが「HALCON と同じ量を返していなかった」ことの訂正である。
移行の要点: **領域の形状特徴は正規化値でなく画素・HALCON の定義で返る**ようになった。
0.2.x の値でしきい値を決めていた呼び出し元は、しきい値を測り直すこと。

返り値の数値・尺度:

- `area_center` / `area_center_xld` — 画布で割った [0,1] → **画素**(30×70 の矩形で面積 0.0525 → 2100)。
- `contlength` / `get_region_thickness` — 正規化値 → 画素。
- `diameter_region` / `diameter_xld` — 等面積円の直径(正規化) → **輪郭上 2 点の最大距離**(画素)。
- `compactness` / `compactness_xld` — `min(1, C/10)` → `max(1, C)`(約 10 倍)。
- `circularity` / `circularity_xld` — 等周比 → HALCON 式 `min(1, F/(π·max²))`(形の順位も変わる)。
- `roundness` — `4A/(π·長軸²)` → `1 − σ/μ`。
- `rectangularity` / `rectangularity_xld` — 外接矩形比 → 等モーメント矩形との差(30° 回した長方形で 0.359 → 0.998)。
- `height_width_ratio`、`moments_region_2nd` ほか 2 次・3 次モーメント 8 本 — **1.0 の頭打ちを外した**。
- `xsitk_huang_thresh` / `xsitk_maxentropy_thresh` / `xsitk_moments_thresh` — 前景の向きを訂正(暗い側 → 明るい側)。
- 大津法(`ops` / GPU 版 / `detect.segment_objects` / FScript `binary_threshold`)— しきい値の取り方を
  ビン上端の `>=` に統一。平らな板が全面前景になる欠陥の訂正で、実写画像でも最大 0.485 % の画素が変わる。
- `pipeline3d.measure_plane` — 平面度 PV を符号つき残差で(無符号距離では厚みのある物で桁違いに小さく出ていた)。
- `final_genuine2.train_class_mlp` / `train_class_svm` — 特徴を標準化して学習(尺度で精度が 0.33〜0.75 に振れていた)。
  同じ学習データでも予測が変わる。0.2.x で保存したモデルはそのまま動く。

型(typed registry の sort): `eccentricity` / `eccentricity_xld` / `elliptic_axis` /
`elliptic_axis_xld` / `area_center_xld` の 5 本が `feature`(スカラー)→ `match`(3 成分)。

その他:

- wheel の `studio_assets/op_help/*.html` は helpstore の書庫に移り、初回にキャッシュへ展開する
  (パッケージ内のファイルを直接読んでいた場合だけ影響)。
- `sp_local_max_sub_pix` が HALCON 名 `local_max_sub_pix` を名乗るようになった(HALCON 名で引く先が変わる)。

### 非推奨

- **非推奨(0.4.0 で削除)**: 呼び出し元が 0 本の公開名 3 つ —— `ops.op_slot`
  (→ `ops.SLOTS[name]`)、`transforms.hom_mat3d_transpose_`(→ `hom_mat3d_transpose`)、
  `unified.build_registry`(→ `fullseye.vision` の共有索引)。今は `DeprecationWarning`
  を出すだけで答えは変わらない(門 = `tests/test_hidden_function_defects_2026_10_02.py`)。

### 追加・修正

- ★★**どの門も「その特徴が何の次元を持つか」を知らなかった。** 領域を受けて数を
  返す **35 op すべて**に、成分ごとの**尺度指数**(k 倍に拡大したら k^p 倍)を
  宣言させる門を足した = `tests/test_scale_law_2026_09_26.py`。
  - これは **metamorphic relation**(変成関係)である —— 真値が 1 つも要らず、
    「入力をこう変えたら出力はこう変わるはず」だけで採点する。真値の無い
    プログラムを検算する古典的な手口で、`Pseudo-oracles for non-testable
    programs`(Weyuker 1981)、`Metamorphic Testing and Its Applications`
    (Chen 2004)に名前がある。
  - ★**2026-09-26 に直した 8 op のうち 5 本は、この 1 枚で HALCON の数値を一つも
    使わずに出ていた** —— `area_center`(面積を画布で割っていたので p=0、
    あるべきは 2)、`contlength` / `get_region_thickness` / `diameter_region`
    (p=0、あるべきは 1)、`elliptic_axis`(Anisometry/10 を返していたので p=0、
    あるべきは 1)。
  - ★**一律の変成関係は使えない**ことを先に測った。「平行移動で変わらない」を
    全 op に当てると 35 本中 30 本が違反し、そのほとんどは**違反して当然**だった
    (重心は動くのが正しく、個数は尺度不変が正しい)。免除が 30 本になる門は
    門ではない。効くのは「その量が何の次元を持つか」の宣言である。
  - **完全性の門**: 表に載っていない op があれば落ちる。新しい op を足した人に
    「その量は長さか、面積か、無次元か」を宣言させる。
  - 拡大は `np.kron`(整数倍・補間なし)。二値マスクを任意角で回すと周囲長が
    3.8 倍荒れるが、整数倍の拡大は補間を伴わないので**期待値を厳密に書ける**。
    2 倍と 3 倍の両方で測り、**同じ指数になること**も見る(冪則でない量を弾く)。
  - **門を壊して確かめた**: `contlength` に「画布で割る」種を植え直すと、
    落ちるのは当該 op の 1 本だけで、自己検算は通る(自己検算が被検 op を
    経由していると、op が壊れたとき二重に正規化して紛らわしい落ち方をする。
    最初はそうなっていたので、周囲長を自前で数える形に切り離した)。
- ★**`docs/KNOWN_ISSUES.md` §52 を、免除でなく `strict xfail` で開いたまま持つ。**
  `moments_region_2nd` の実測は p=0.001 だが、HALCON の同名演算子は正規化しない
  中心モーメントなので **p=4** でなければならない(3rd は 5、central は 8)。
  直った瞬間に「予期せぬ成功」で落ち、宣言表の更新を要求する —— 免除台帳に
  畳み込むと**直ったことに誰も気づけない**。
- 記録 = `docs/hardening/no-gate-knew-what-dimension-a-feature-has.md`。
  来歴は 2026-09-26 に作った RAD コーパス `test_oracle_corpus_v2`(1,598 件)。
- ★★**寸法を持つ特徴を、HALCON と同じ**画素値**で返すようにした**(8 op、ユーザー判断)。
  30x70 の矩形(画像 200x200)での倍率: `diameter_region` 290x / 
  `get_region_thickness` 200x / `contlength` 800x / `area_center` の面積 **40,000x**。
  - ★倍率は**画像の大きさで変わる** —— 同じ物体でも画像を広げるだけで数が
    変わっていた。「解像度に依らない」という当初の意図とは逆の性質である。
  - ★**量そのものが違うものも 2 本**: `diameter_region` は等面積円の直径を返して
    おり、HALCON の Diameter(輪郭 2 点間の最大距離)ではなかった —— 輪郭版は
    最大弦を返していたので**双子どうしで 5.6 倍食い違っていた**。`elliptic_axis` は
    **別の演算子 `eccentricity` の出力**である Anisometry を 10 で割った値だった。
  - ★**正規化は「規約」として明文化されていた**(`area_center` の註)。門は規約どおりかを
    見ており、**規約そのものが HALCON と食い違っていることは誰も見ていなかった**。
  - `area_center` / `area_center_xld` / `elliptic_axis` / `elliptic_axis_xld` は
    `match` ソートで複数成分を返す。★``cv2.fitEllipse`` の角は**最初に返る軸**
    (短軸のことが多い)の向きなので、長軸でなければ 90 度回す —— 忘れると
    領域版と 90 度ずれる(実測: region 0 度 / xld -89.9 度)。
  - 門 = `tests/test_pixel_units_2026_09_26.py`。**閉形式で採点**し(30x70 なら面積
    2100、厚み 30、輪郭長 196)、さらに「**画像を広げても数が変わらない**」ことを
    門にした(正規化に戻ると落ちる)。
  - `docs/KNOWN_ISSUES.md` §51 はこれで解決。残るは §52(moments 族)だけ。
- ★★**特徴が 1.0 で頭打ちしていた op が、他に 9 本あった。** `compactness` を直した
  あと「単調に形を変える列を渡して、出力が止まる op」を機械的に数えた結果:
  - `height_width_ratio` —— `min(1, 高さ/幅)` で **縦長の対象が全部 1.0**
    (60x20 で 1.0、真値 3.0 / 160x4 で 1.0、真値 40.0)。**横長は正しく出るので、
    対象の向きが変わった瞬間に情報が消える**。
  - `moments_region_2nd` ほか 7 本 —— 幅 4・長さ 80 以上の形が全部 1.0。
  - ★**`height_width_ratio` は飽和を「仕様」として説明文に書いていた** ——
    開示はされていたが、**開示されたまま直されずに残っていた**。
  - 直したので `height_width_ratio` は HALCON の Ratio と同じ量になった。
- **門を足した**: `tests/test_features_do_not_saturate_2026_09_26.py`。**6 つの族**
  (横長・縦長・三角・L 字・穴・個数)を渡し、**どれか 1 つの族で動けば合格**とする。
  - ★最初は「全族で動くこと」を求めて 31 本落としたが、その大半は**探針が対称
    すぎた**だけだった(対称な矩形では奇数次モーメントが厳密に 0 になるのは正しい)。
    非対称な族と穴・個数の族を足したら免除は 5 本まで減った ——
    **免除で逃げる前に、探針を疑う。**
- **記録のみ(判断待ち)**: `docs/KNOWN_ISSUES.md` §52。`moments_region_2nd` と
  `moments_region_2nd_invar` は **常に同じ数**を返す(``ν20+ν02`` は定義上 Hu の
  第 1 不変モーメントそのもの)。HALCON では 5 値と 3 値の別演算子で、1 スカラーへ
  合成した結果**別々の演算子が同じ 1 つの数に潰れた**。
- ★★**機能ゲートが `match` ソートを知らず、正しい op を「実装されていない」と
  数えていた。** `eccentricity` を HALCON の 3 値に直したら、HALCON 対応の見出しが
  **979 から 977 に減った** —— 正しくしたのに数が減る。`verify_auto._check_sort` は
  `feature` と `contour` だけを特別扱いし、**残りを無条件に「image / region = 2 次元」**
  として検査していたので、1 次元ベクトルを返す `match` が `ndim=1` で弾かれていた。
  - ★**`area_center` はずっと落ち続けていた。** 対応数から静かに 1 本引かれており、
    **数が減って初めて、前から減っていたことが分かった**。
  - ★**知らないものを「知らない」と言わず、既定の枝で処理していた。**
    `else: raise` が在れば、`match` を足した日に気づけた。
  - 直したあと 979 → **980**。★増えた 1 本は `area_center` で、`eccentricity` 2 本は
    元から数えられていた(スカラーを返していたので `feature` として通っていた)ため
    差し引きゼロ。**上がった理由は「実装が増えた」ではなく「門が正しく数えられる
    ようになった」** —— 数字が上がったときこそ内訳を言う。
- ★★**`eccentricity` は HALCON の 3 値のどれでもない量を返していた。** HALCON の
  `eccentricity` は `Anisometry = Ra/Rb` / `Bulkiness = π·Ra·Rb/A` /
  `StructureFactor = Anisometry·Bulkiness - 1` の **3 値**を返す演算子で、円なら
  `(1, 1, 0)`。この op が返していたのは skimage の離心率 `sqrt(1-(b/a)²)` ——
  **3 つのどれでもない**(円で 0.0 対 1.0、4x80 の棒で 0.999 対 20.65)。
  - 1 スカラーでは 3 値を表せないので、`area_center` と同じ `match` ソートに変えた。
    領域が空でも 3 成分を返す(成分数が入力で変わると受け取る側の形が壊れる)。
  - ★**輪郭版はもう一段ずれていた。** `cv2.fitEllipse` は輪郭「点」への最小二乗
    当てはめで、HALCON の定義は**囲まれた面積の幾何モーメント**から導く方。
    4x80 の棒で Anisometry 39.1 対 20.65 —— 2 倍近い。モーメント由来に直して、
    領域版と 3% 以内で一致するようになった。
  - ★**`/10` の押し潰しはこれで 3 例目**(`compactness` / `compactness_xld` /
    `elliptic_axis`)。`elliptic_axis` が返しているのは **Anisometry を 10 で割った
    もの** —— つまり**別の演算子の出力**を勝手なスケールで縮めたもの。
- **記録のみ(判断待ち)**: `docs/KNOWN_ISSUES.md` §51。`elliptic_axis` と
  `diameter_region` は**画素の長さ**を含み、この repo は寸法を持つ特徴を画像サイズで
  正規化する規約を持っている(`area_center` の註)。HALCON は画素値を返す ——
  **1 op の判断ではなく規約の選択**なので、量の誤りだけを記録して手は付けていない。
- ★★**HALCON と同じ名前の形状係数が、HALCON と別の量を返していた**(6 本)。
  規準はユーザー判断 ——「**op 名が HALCON と同じなら HALCON に合わせる**」。
  同名 6 本のうち、式が一致していたのは `convexity` だけだった。

  | op | 直す前 | HALCON(= いま) |
  |---|---|---|
  | `circularity` | `4π·面積/周囲長²`(等周比) | `min(1, F/(π·max²))`、max=重心→輪郭画素の最大距離 |
  | `roundness` | `4·面積/(π·長軸²)` | `1 - σ/μ`(重心→輪郭距離の平均と標準偏差) |
  | `rectangularity` | 面積/**軸平行**外接矩形 | 同じ 1 次・2 次モーメントを持つ矩形との差 |
  | `circularity_xld` | 等周比 | region 版と同じ |
  | `compactness_xld` | `L²/(4πF)/10` を 1 で頭打ち | `max(1, L²/(4πF))` |
  | `rectangularity_xld` | 面積/最小外接回転矩形 | region 版と同じ |

  - ★**順序まで変わっていた。** `circularity` は正方形を「かなり円い」(0.826)と
    言い、HALCON は 0.670 と言う —— HALCON のレシピを移してきて `circularity > 0.8`
    と書いた人は、ここでは正方形を通してしまう。`rectangularity` は**同じ長方形を
    30 度回しただけで 1.000 が 0.359 に落ちていた**(HALCON は 0.998 のまま)。
  - ★**説明文は正直だった。** 各 op は自分の式を書いていた。嘘は式ではなく
    「HALCON の `circularity` に**相当**」という一行の方にあり、**被覆率の表も
    それを数えていた**。門は「op が在るか」「値域に収まるか」「決定的か」を見ていて、
    **名前が約束している量かどうか**は誰も見ていなかった。
  - ★**探針が 1 枚だと出ない。** 円だけで試すと旧 `circularity` は 0.916 対 0.991 で
    「まあ近い」に見える。**正方形と回転した矩形**を混ぜて初めて、順序が変わることと
    回転で崩れることが出る。
  - ★**`compactness_xld` には、直したばかりの領域版と同じ `/10` + 頭打ちが残っていた。**
    直した op の双子を見落とすと、穴が半分残る。
  - ★**2 次モーメントで向きが決まらない形**(正方形・円)では、モーメント矩形の向きが
    任意に決まり、45 度回った状態で当たると正方形が 0.651 になる。HALCON は「矩形なら
    1 を返す」と明記しているので、等方なときは重なりが最大になる向きを選んだ
    (正方形 1.000 / 20 度回して 0.982 —— HALCON が明記する「最大 10% 過小評価」内)。
  - **寸法を持つ量は触っていない**(`diameter_region` / `contlength` /
    `get_region_thickness`)。そちらは「特徴は解像度に依らないよう正規化する」という
    この repo の既存規約に従っており、**スケールの規約**であって**別の量を計算して
    いる**のとは違う。
  - 門 = `tests/test_halcon_named_shape_factors_2026_09_26.py`。**式を試験側で独立に
    書き直して**比べ(実装を実装と比べても何も守れない)、旧式に戻すと落ちることまで
    固定した。同名の形状係数が増えたら門か免除台帳に載ることも門にしてある。
  - `eccentricity` / `eccentricity_xld` は HALCON では **3 値**(Anisometry /
    Bulkiness / StructureFactor)を返すため、スカラーの `feature` 型では表せない。
    `area_center` と同じ `match` 型への変更が要るので別の巡で直す(免除台帳に名指し)。
- 展示 `examples/shape_factors_closed_form.py` に **HALCON 照合の段**を足した
  (同名 4 本 x 4 形で最大差 0.0e+00)。上の食い違いはこの形で出た。
- ★★**`compactness` が 1.0 で頭打ちし、長い傷を区別しなくなっていた。**
  幅 2 px の傷は長さ 80 以上が全部 `1.0` —— 傷や割れという、いちばん見たい領域で
  「形が違うのに同じ数」が返っていた。`周囲長²/(4π・面積)` を 10 で割って
  `min(1.0, ...)` で潰していたため。
  - `/10` が便宜的であることは説明文に書いてあったが、**潰していることは書いて
    いなかった** —— 開示されていたのはスケールだけで、答えを失う方ではない。
  - ★**値域 `[0,1]` は feature の契約ではなかった**(`elliptic_axis` は 6.35、
    `r3_region_features` は 18.1 を返す)。潰す理由がそもそも無かった。
  - ★**同じ量を素のまま返す兄弟が既に在った** —— `r3_region_features` は同じ式を
    そのまま返し、正方形で `16/(4π)` を門にしている。同じ問いに 2 つの入口が
    あって、片方だけが潰していた。
- **展示を 1 本足した**: `examples/shape_factors_closed_form.py`。矩形と円の**厳密な
  閉形式**で region 特徴を採点する(面積と矩形度は丸め誤差 0 で一致)。上の頭打ちは
  この形で出た。
- **記録のみ(直していない)**: `docs/KNOWN_ISSUES.md` §50。
  - **周囲長の推定に、解像度を上げても消えないバイアスが在る。** しかも 2 つの推定量が
    **逆の形で外す** —— `perimeter` は曲線で +5.2%(大きくするほど悪化)、
    `perimeter_crofton` は軸平行で -5.4%。円形度の絶対値は円で 0.90 前後に系統的に
    沈む(真値 1.0)。「もっと細かく撮れば合う」は成り立たない。
  - **`circularity` は HALCON の `circularity` と別の量。** こちらは等周比
    `4πA/P²`、HALCON は `面積/(π・重心からの最大距離²)`(MVTec の文書で確認)。
    正方形で 0.855 対 0.693 と**順序まで変わる**ので、HALCON のレシピを移した人が
    `circularity > 0.8` と書くと正方形を通してしまう。どう直すかは外向きの意味が
    変わるので判断待ち。
- ★★**しきい値 op が 3 本、兄弟の「補集合」を返していた。** 明部ちょうど 400 px の
  板で `xsitk_huang_thresh` / `xsitk_maxentropy_thresh` / `xsitk_moments_thresh` が
  **3,696 px**(= 4096 - 400)を前景にしていた。`otsu` も `sk_otsu` も `cv_otsu` も
  `sk_yen` も `sk_li` も 400 を返す同じ絵で。例外も警告も無く、`area_frac` に渡すと
  面積が **9.2 倍**になる。
  - 原因は ITK の規約 —— ``insideValue`` は**しきい値以下**の側(暗い方)に付く。
    recipe が `HuangThreshold(img, 1, 0, bins)` と書いていたので、暗い側が 1 に
    なっていた。SimpleITK 自身の `OtsuThreshold` を `insideValue=1` で呼んでも
    同じ 3,696 が出る(一次情報で確認)ので、**向こうの不具合ではなくこちらの
    呼び方**。直しは `0, 1` に入れ替えるだけで、しきい値そのものは 1 つも動かない。
  - ★**両方向を通す門は向きを守らない。** 1 本には ground-truth の確認が在ったが、
    見ていたのは「二値であること」「全 0 / 全 1 でないこと」だけで、**どちらの向きでも
    通っていた**。「自明解でないこと」は要る性質だが、それだけでは逆さまの答えが
    素通りする。図も 3 枚とも反転したまま配られていた —— **見れば分かる形で出て
    いたのに、見て確かめる門が無かった**。
  - 門 = `tests/test_threshold_polarity_2026_09_26.py`。**op 名から族を拾う**ので、
    新しいしきい値の方法を足しても自動で門に入る。守るのは「region になるのは
    明るい側」「大域の自動しきい値は板で互いに一致する」「ITK の規約そのもの」の 3 つ。
  - ★見つけ方は `otsu` の直しと同じ **雑音を載せない板**。族の 83 op に当てて
    向きだけを見た —— 答えを知らなくても効く不変量(アフィン等変性・族の一致)を
    使うと、方法ごとの正解を調べずに「割れていること」が出る。
- **展示を 1 本足した**: `examples/threshold_family_agreement.py`。12 通りの自動
  しきい値に同じ板を見せ、**割れてよい数**(しきい値の位置)と**割れては困る向き**
  を分けて示し、向きが逆だと面積が 400 → 3,696 になるところまで見せる。
  上の欠陥はこの形で出た。
- ★★**名簿は読むだけのものだった —— 自分の行を足せるようにした。**
  `device.register_driver(name, factory, ...)` を足し、`comm.register` と**同じ
  語彙**(`native` / `pip` / `kind` / `probe`)で書いた。引数の綴りが層ごとに
  違うと、読む側は層の数だけ学び直すことになる(門で一致を固定した)。
  - 名簿に在るが開けない行(`dynamixel`、`ur-rtde` …)を**自分のアダプタで
    埋められる**。埋めた行は `implemented` になり、名簿の綴りでそのまま開く
    —— 自前の装置だけ別の作法、にならないのが要点。
  - ★**断り文句を「待て」で終わらせない。** 直す前は「a first-class Fullseye
    driver adapter is on the roadmap」で終わっていて、読んだ人が**今日できること**
    が 1 つも書いていなかった。今は `register_driver(<名前>, factory)` を名指しする。
- ★★**足せるのに外せなかった。** サンプルを書いていて気づいた —— 登録は過程に
  残り続け、名簿の数え上げが「配られた版が何を開けるか」を答えられなくなる。
  公開の操作を公開の操作で取り消せない台帳は、試験に private を触らせる。
  `device.unregister_driver` と `comm.unregister_protocol` を対にして足した。
  - **同梱の行は外せない**。device 側は登録分を別の辞書に持つので構造的に届かず、
    comm 側は同じ登録簿に同梱も載っているので、import 完了時に顔ぶれを凍らせて
    `KeyError` で拒否する(名簿が誤って空になる方が、外せないより重い)。
  - 差し替えを外すと**同梱の行が戻る**(消えたままにならない)ことも門にした。
  - 名前は `unregister_driver` / `unregister_protocol`。裸の `unregister` は facade に
    出したとき**何を外す口なのか名前が言わない**。既存の `comm.register` は公開済み
    なので短い名前のまま —— 揃わないことより、読んで分かる方を取った。
- ★★**差し替えは「行が増えない」ので、数える門も後片付けも素通りする。**
  試験の後片付けを「増えた名前」の差分で書いたところ、`dynamixel` の差し替えは
  名前が増えないので拾えず、**次の試験まで生き残って別のファイルを落とした**
  (しかも落ちるのは実行順次第)。後片付けは名簿の全行に外す口を当てる形に直し、
  台帳の門にも**中身**(同梱の 3 つ以外が implemented になっていないか)を足した
  —— 数だけ見る門は差し替えに構造的に盲目である。
- ★★**`otsu` が平らな板で全画素を前景にしていた**(前回の記録 `status: open` を閉じた)。
  しきい値を argmax ビンの**中点**で取っていたが、argmax が指すのは**背景の山を
  含むビン**なので、そのビンに居る背景画素自身が `>` を満たしていた。背景 0.30・
  明部 0.90 の板(20x20 = 400 px)で **4,096 px 全部が前景** —— 例外も警告も無し。
  skimage と OpenCV は同じ絵で 400 を返す。ビンの**上端**(`edges[k+1]`)で切る
  ように直し、2 つの独立実装と数が一致することを門にした。
  - ★**同じ式が 4 か所に別々に書いてあり、4 つとも中点で切っていた**:
    `ops.py`(中核 op)/ `accel.py`(GPU 逐語移植 —— **誤りも逐語だった**)/
    `detect.py`(`segment_objects` が使う `_otsu_mask`)/ `fscript.py`(FScript の
    組み込み `binary_threshold`)。3 面目がいちばん質が悪く、平らな板を
    `segment_objects` に渡すと「面積 4,096・重心は画像中心」という**もっともらしい
    記録が 1 件**返る。数を見ている人には「対象が 1 個見つかった」としか読めない。
  - ★**4 面目は綴りで探しても出てこなかった。** `mids[` を grep して 3 面を直し、
    念のため「同じ問いに答える入口」を数え直したら、FScript が同じ中点を
    `(k + 0.5) / 256` と**別の書き方で**持っていた。欠陥を綴りで数えると、綴りが
    違う面だけが静かに残る。
  - ★**分ける山が無い入力は、ビン格子に決めさせない。** 定数画像は占有ビンが 1 つで
    しきい値が定義できない。素朴に `edges[1]` を使うと `[0,1]` の中では docstring の
    約束(「0 なら背景、0 より大きければ前景」)が保たれる一方、範囲外の定数(5.0)は
    背景に落ちて**約束が入力の範囲によって変わる**。占有ビンが 1 つのときは `x > 0` と
    明示した(直す前は 5.0 が背景・0.5 が前景という一貫しない答えで、誰も書いていなかった)。
  - **効き目**: 実写系の画像では変化画素は中央値 0.000% / 最大 0.485%。壊れていたのは
    平らな絵だけで、壊れ方が全面だった —— 「たまに少し違う」ではなく「合成の板でだけ
    全部前景」。検査の分野でいちばん出やすい絵がそれである。
  - 門 = `tests/test_otsu_threshold_2026_09_26.py`。**雑音を載せない板**で 3 面とも
    400 px を要求し、アフィン等変性(`otsu(0.6v+0.3) == otsu(v)`)を主張ごとに置き、
    中点の式に戻すと落ちることまで固定した(落ちない門は「直した」の証拠にならない)。
    30 年物の試験が全部通していた理由は**入力に必ず雑音が載っていた**こと —— 
    [[feedback_random_test_data_hides_structural_defects]] の型そのもの。
  - **op の意味が変わったので、それを使う記録を書き直した**(消さずに)。`macro_edge` は
    `otsu` を最終段に持つ進化チャンピオンなので、直すと当時の数字では測り直せなくなる。
    `recorded_evolution_score`(進化した当時の測定)はそのまま残し、`score` だけを今の
    レジストリで測り直した値へ(F1 holdout 0.9475 → 0.9468 / locked 0.9062 → 0.9059)、
    `overridden_ops` に `otsu` を載せ、`score_matches_evolution` を**偽**にした ——
    この 3 つの欄は「後から op の意味が変わったこと」を隠さず書くために在る。
    手作りベースライン(0.7717)は `otsu` を使わないので動かず、
    `beats_hand_on_locked_holdout` は真のまま。
- ★★**`modbus-rtu` は「持っていないもの」ではなく「持っているのに繋いでいない
  もの」だった**。名簿に載るだけの行で、開こうとすると「pymodbus を入れて直接
  使え」と断っていた —— が、RTU は Modbus TCP と**同じ PDU** を別の框
  (装置アドレス + CRC-16)で包んだものにすぎず、その PDU の組み立てと解釈は
  **既にこの repo に在って単体試験も付いていた**。足りなかったのは框と線の口だけ。
  - `ModbusRtuChannel`(`read` / `write` は TCP 版と同じ呼び方)と
    `ModbusRtuLoopback`(**線の向こうの装置役**。`ModbusTcpServer` の双子で、
    実物の線が無くてもラインの受け渡しを組み上げて試験できる)を足した。
    実物の線を開くときだけ `pyserial` が要る(名簿の pip も `pymodbus` から
    `pyserial` に直した)。`transport=` を渡せば RS-485 over Ethernet の
    ゲートウェイでも同じ口が使える。これで comm の実装数は **5/23 → 6/23**。
  - ★**CRC は公表された検査値で裏を取った** —— CRC-16/MODBUS の
    `check=0x4b37`(ASCII `"123456789"` の CRC)。自作の往復だけで試すと、
    **反射入力と反射出力を同時に取り違えた実装が緑になる**(自分で包んで自分で
    開けるので誤りが打ち消し合う)。外の値と突き合わせて初めて、線の向こうの
    装置と話が通じると言える。
  - 框は **fail-closed**: CRC 違い・別アドレスの返事・短すぎる框は、もっともらしい
    バイト列を返さずに `CommError` で落ちる。装置役も**自分宛でない框には黙る**
    (何にでも答える模擬装置は、共有 RS-485 で実際に出る不具合を隠す)。
  - 装置側の PDU 処理は `modbus_apply_pdu` に畳んで TCP シミュレータと共有した
    (2 つ書くと FC を足したときに片方だけ増える)。
- ★**捕まえられない例外は、無いのと同じだった**。`fullseye.open_channel` は
  facade に在るのに、それが投げる `CommError` は facade に無く、利用者は内部
  モジュール名 `comm` を import しないと `except` に書けなかった。1 つずつでは
  なく**クラスごと**閉じて、`comm.__all__` / `device.__all__` の名前が 1 つ残らず
  facade から引けることを門にした。
  - ★その門を書いた拍子に**自分で踏んだ**: `comm.register`(protocol の登録)を
    facade に出したら、**既に在った `fullseye.register`(点群のレジストレーション
    op)を上書き**した。出荷していれば利用者の点群処理が静かに別物になっていた
    (既存の例の門が捕まえた)。同名は譲らず、理由つきで名指しの免除にした。
- **接続層に走るサンプルが 1 本も無かった**ので `examples/line_handshake.py` を
  足した。合成の部品を検査して ok/ng を決め、**Modbus TCP と RTU の両方**へ
  one-hot コイルで出し、2 つが一致することを assert。さらに**線が嘘をついたとき**
  (1 ビット化けた框/別の装置の返事)がそれらしい数を返さずに落ちるところまで
  見せる —— 現場で人を困らせるのは正常系ではなく、間違った数が正しい顔をして
  返ってくることだから。ハードは 1 つも要らない。
- ★**堅牢性台帳に初めて `status: open` の項が載った**:
  `otsu-threshold-at-the-bin-midpoint`。上のサンプルが合成の板を素直に平らに
  作ったところ、`otsu` が **4,096 px 全部を前景**にした(期待 400、例外も警告も
  無し)。skimage と OpenCV は同じ絵で 400 を返す。しきい値を argmax ビンの
  **中点**で取っており、そのビンは背景の山を含むので背景画素自身が `>` を
  満たす。試験の入力に必ず雑音が載っていたので 30 年物の門が全部通していた
  ([[feedback_random_test_data_hides_structural_defects]])。**直しは中核 op の
  出力が変わるため、影響を測ってから判断する**(この回では直していない)。
- ★★**名簿の `available` が、2 つの違う問いに 1 つの欄で答えていた**。
  `comm` / `device` の `capabilities()` は `available` を「SDK が import できるか」
  の意味で返すが、読む人はそれを「Fullseye から使えるか」と受け取る。実際、
  `dynamixel_sdk` を入れた機械では **`available: True` なのに
  `open_driver("dynamixel")` は「その SDK を直接使え」と断る**。同じことが
  `comm` の 18 protocol でも起きていた。
  - ★**欄の名前は自分で決めなかった。** 調べたら `acquire` は**既にこの区別を
    持っていた** —— `implemented`(opener が在る)と `available`(SDK が在る)を
    分け、docstring に「the two are different questions」とまで書いてある。
    3 層が同じ問いに別々の語で答えると読む側は毎回学び直すので、**先に
    正しかった層の語に合わせた**。いま `comm` = 5/23、`device` = 3/12、
    `acquire` = 10/10 が「Fullseye 自身が開ける」数である。
  - 名簿の `implemented` が**実際の口の振る舞いと一致する**ことを門にした
    (`implemented=False` の行は必ず断られ、断り文句は pip 名か import 名を言う)。
- ★**検査できない欄が表に 1 列あった**。`docs/CONNECTIVITY.md` の `あり` 欄は
  「その lib が import できるか」で、**機械ごとに違うので門が見られなかった**
  (中身は `kind == native` の写しで、pyserial を入れた機械では嘘になる)。
  **版で決まる**「実装」欄に替え、門に載せた。ついでに device の表は `kind` しか
  照合していなかったので、種別と pip も見るようにした。
  - `✓` / `—` 以外の印は通さない —— 読めない印を False と読むと、書き間違えた行が
    静かに緑になる。
- ★★**隣の層を直したら、直した当人の穴が見えた** —— `comm.open_channel("cclink")`
  が「**install 'None' and use the None client directly**」と答えていた。CC-Link IE
  には pure-python の master が存在せず pip 名も import 名も持たないのに、そこを
  場合分けせずに書式へ流し込んでいた。**入っていないものを名指しする口は、
  名指しできない相手で必ず崩れる**。`device.open_driver` に同じ分岐(kinova)を
  書いたその日に、元の層を読み返して見つけた。
  - いまは「pure-python の client が PyPI に無い(CC-Link IE は SLMP 経由で届く)」
    と答える —— その SLMP を Fullseye は実際にカタログしている。
  - ★もう 1 つ直した: 相手が**入っている**ときにも「install しろ」と言っていた。
    入っているのに入れろと言う案内は、読んだ人をそこで止める。
- ★**1 本だけ見る門は、1 本だけしか守らない。** `comm` の断り文句の門は
  `ethernet-ip` **1 本**だけを見ており、その陰で `cclink` が上の状態だった
  ([[feedback_one_probe_input_is_not_coverage]])。**全 protocol** を回って
  「開くか、CommError で pip 名か import 名を言って断るか」を見る門に替えた。
  `device` で先に踏んだ「**相手が居ないのは扉が無いのとは別**」もそのまま効く
  (native な protocol は本当に繋ぎに行くので `OSError` は扉が在る証拠)。
- ★**接続の 3 層が、同じ約束を守るようにした**(protocol / image source / driver)。
  (1) 名簿を出す (2) **名簿の名前でそのまま開ける** (3) 開けないときは何を
  入れればよいか名指しする —— の 3 点。`acquire` は (1)(2) は持っていたが、
  opener が SDK 名を言うかは見ていなかったので門を足した。3 層まとめて見る門
  (`test_the_three_connectivity_layers_make_the_same_promise`)も置いたので、
  次に層を足す人は 3 つそろえないと通らない。`docs/CONNECTIVITY.md` の冒頭にも
  この約束を書いた。
- ★★**名簿に 12 の driver を載せておきながら、扉が 3 つしか無かった**。
  `device.capabilities()` は I-O・サーボ・ロボット・ROS を合わせて **12 driver**
  を名乗るのに、Fullseye から開ける口が在ったのは `DigitalIO` の **3 backend**
  だけで、残る 9(dynamixel / feetech / canopen / ur-rtde / robotiq / xarm / ros /
  franka / kinova)には**入口が 1 つも無かった**。名簿を読んだ人が、そこから何かを
  始める方法が無い。
  - **同じ問いに隣の層は既に答えていた。** `comm.open_channel` は、開けない
    protocol にも「`'X'` を入れて `Y` の client を直接使え」と**名指しで**返す。
    つまりこれは機能の不在ではなく、**片側の入口だけが塞がれていた**型
    ([[feedback_a_fix_leaves_the_twin_surface_open]])。接続の 3 層のうち
    protocol には扉が在り、driver には無かった。
  - `device.open_driver(name)` / `device.drivers()` / `device.DeviceError` を足し、
    facade(`fullseye.open_driver` ほか)にも通した。開ける 3 つは `DigitalIO` を
    返し、残りは **pip 名か import 名を必ず言う** `DeviceError` で断る。
  - ★**名簿の綴りと構築子の綴りが違っていた。** 表は `io-modbus` と名乗るのに
    構築子は `DigitalIO("modbus")` を取るので、**表を読んでそのまま渡すと**
    `ValueError` になっていた。`open_driver` は名簿の綴りを受け取って訳す。
  - ★**門が 1 件出した: 「相手が居ない」は「扉が無い」ではない。** 最初の門は
    `io-modbus` の `ConnectionRefusedError` を「扉が無い」と数えたが、それは
    「PLC に届く口が在って、線の先に誰も居なかった」ということで正反対である。
    一緒くたにすると、門は CI に PLC を繋げと要求し始める。開ける driver からの
    `OSError` だけを通すようにし、その区別自体も壊して確かめている。
  - `DeviceError` は `RuntimeError` の子にしたので、既に `RuntimeError` で
    捕まえている呼び出し側は壊れない。`gpio` の失敗も同じ型に揃えた。
  - **駆動の名簿も「静かに減らない」台帳に載せた**。`comm.protocols` は数えて
    いたのに `device.drivers` は数えておらず、接続の 3 層のうち 1 つだけが
    見張られていない状態だった(`docs/COLLECTION_SIZES.json`)。
- ★★**出荷モジュールの説明文が、古い数を現在形で名乗っていた**。`fullseye/__init__.py`
  は wheel に入るのに、`capabilities()` の説明文が image sources を **9** と書いていた ——
  zed と kinect を数えていない版のままである(実測 **10**)。ほかに `_OpNamespace` が
  「2-D op 882 個」(実測 932)、`_LedgerNamespace` が「台帳 894 個」(実測 1,243)。
  - **動く数と凍った数を分ける。** op の数は版ごとに動くので説明文から落として
    数え方を指す(`op_names()` / `list_ops(include_ledger=True)`)—— 毎回の op 追加で
    docstring を直させる門は守られずに形骸化する。接続の 3 つの数は滅多に動かない
    (新しい backend は出来事である)ので、数は残して**門で留める**。
  - ★**同じファイルの日付つきの実測は直さない。** 「2026-09-06 の実測で
    `dir(fullseye)` の 1092 名前…」は**凍った証拠**であって、古い数ではない。
    一括置換の門を書くとこの区別ができず、証拠のほうを壊す。
- ★**preflight が全数テストの「落ちた理由」を捨てていた件を直した**。`check_full_suite()`
  は stdout の**最終行だけ**を verdict に添えていたが、スイートは動画を扱う PoC が
  ffmpeg の警告を吐くので、最終行が `moov atom not found` になることがある —— 36 分
  走らせた末に「FAIL、moov atom not found」しか残らず、**何が落ちたのか分からなかった**。
  同じ行は前回の **PASS** にも出ていたので、合否と無関係である。いまは `FAILED` /
  `ERROR` 行と pytest の集計行を添え、**全出力を repo の外**のファイルに残して場所を言う
  (repo 直下に置くと余計なファイルを見る門に当たり、木も汚れる)。
- ★★**公開ページからローカル絶対パスを抜いた(12 ファイル)**。`docs/` は
  `_config.yml` のとおり **そのまま https://furuse.work/ として配信**されるのに、
  その配下に手元の絶対パスが載っていた。いちばん大きかったのは棟の台帳
  `docs/articles/assets/_*_meta.json` **6 本・164 値**で、図の場所を
  `<drive>:/projects/imgevolve/docs/...` と書いていた —— 読み手の機械には無いパスで、
  作業環境も晒す。生成のときに絶対で持つのは正しいので、**残すときに相対へ落とす**
  (`tools/_relpaths.py` に規則を 1 つだけ置き、6 本の生成器が書き出す直前に呼ぶ)。
  - ★**綴りを 1 つ決め打って取りこぼした。** 最初 ドライブ名つきの 1 つの綴りだけを探して
    `D:/docs/...`(2026-07-27 の移設で**もう存在しないドライブ**)を落とし、さらに
    JSON の中で区切りが二重になる `<drive>:\\...` 形を**丸ごと**見落とした ——
    最大の漏れがそれだった。探すのは綴りでなく「ドライブ文字 + 区切り」という**形**。
  - ★**兄弟を見ずに 1 本だけ直した。** wing3d を直して満足したところ、門が
    `_wingastro_meta.json` を出し、数えたら 5 本在った。
  - ★**テストのコメント 1 行が 6 言語の公開ページになる。** `tests/test_glyphops.py` の
    ★ コメントに書いた実写の置き場が、設計判断集 6 言語にそのまま転記されていた。
  - `docs/SESSION_SUMMARY.md`(毎ターン書き換わる手元の作業メモ)を配信から外した。
    何を配信しないかの正本は `_config.yml` の `exclude` で、門はそれを読む
    (表を 2 つ持たない)。免除は**理由つきで名指し**する ——
    `C:\Program Files` は Windows 標準の場所なので、こちらの環境を指していない。
  - 門 = `tests/test_docs_no_local_paths.py`。破壊試験は**綴りごとに 1 本ずつ**置く
    (1 つの綴りだけ試す破壊試験では、上の取りこぼしは見つからない)。
- ★★**`docs/CONNECTIVITY.md` は 7 つの節で数を名乗るのに、実装と突き合わされていたのは
  1 つだけだった**。門を置いた `画像取り込み (acquire)` では、そのとき**表が 9 行のまま
  陳腐化し、4 件は「対応」と書いてあるのに開けなかった**(2026-09-24)。隣に同じ構造の
  表が 6 つ在って、誰も見ていない。実測では**今日の時点では全部合っている**
  (comm 23 / 画素 59 / SFNC 31 / UVC 49 / 8 軸 / device 12)—— 直したのは
  「ずれ」ではなく**門の不在**である。
  - `tests/test_connectivity_doc.py` が 6 節を実装と突き合わせ、**新しい節を足したら
    登録するまで落ちる**(免除は理由つきで名指し)。破壊試験 6 本すべて発火を確認。
  - ★そのうち 1 本が**こちらの期待値の誤り**を捕まえた —— 見出し「8 軸 (8/8)」には
    8 が 3 回出る。門を壊して確かめなければ、通るだけの門になっていた。
  - ★`あり` の欄は**見ない**。その lib が import できるかは機械ごとに違うので、
    そこを門にすると手元と CI で答えが変わる。
  - 説明文の穴 2 つ(「下表は  が返す」「optional =  で有効化」)と、
    **「この doc は自動生成」という嘘**(生成器は存在しない)を直した。
- ★★**`list_ops()` が台帳層の 1,238 op を 1 つも返していなかった**。「op を並べる」と名乗る
  関数が、`msa_*` / `gum_*` / `spc_*` / `stroke_*` / optics / 3-D …… を**黙って落として**
  おり、返った件数(949)を数えた人は「無い」と結論できてしまう。★**同じ欠陥は機械可読索引の
  側では 2026-09-15 に塞がれている**(`imgevolve._ledger_rows`)—— **片側だけ塞がった穴**が
  10 日残っていた形である。`include_ledger=True` で 2,187 になる
  (索引 `docs/OP_INDEX.json` と同じ数)。既定は据え置き(レジストリ +
  n-ary = 画像の語彙。パイプラインと進化はこの語彙で回る)。
  - **全滅ではない**: 台帳は `op_find`(語幹検索)・`op_assist`・`fullseye.ledger`・CLI の
    索引からは届いていた。欠けていたのは**一覧だけ**である。
  - **表は 1 つに**。`imgevolve._ledger_rows` は `api.ledger_rows()` へ委譲する —— 同じ規則の
    表を 2 つ持つと族を足したときに片方だけ増える(索引の註がそう警告していた、その逆向きの事故)。
    `docs/OP_INDEX.json` は 1 バイトも動かないことを確認した。
  - ★**並べ替えの鍵が台帳で落ちた**。台帳には**入力ゼロ**の op(カタログを返すだけ)が在り
    `in_sort` が `None` になる。レジストリと n-ary だけだった頃は `None` が現れないので、
    この鍵は壊れずに済んでいた。
  - ★**門の主張は「層に盲目でないこと」**であって「op の顔ぶれが索引と同じこと」では
    ない。最初それを名前の完全一致にして **CI を 26 op ぶん赤にした** —— 索引は
    optional 依存を全部入れた環境で作るが、CI は py3.11 にしか torch / kornia /
    opencv-contrib / mahotas を入れない。さらに登録は **op 単位**で条件付きなので、
    「モジュールの申告依存が import できなければ許す」でも足りなかった(`xcv3_*` 8 本は
    `backends_r3` 56 op の一部で、申告は CI に在る `skimage`)。いま見るのは 3 つ、
    どれも環境で変わらない: ①索引に無い op が一覧に在らない(索引が古い)
    ②**台帳層は完全一致**(依存を持たない層なので環境差で言い訳できない)
    ③索引が知っている層はどれも一覧に現れる。加えて、一覧が**この処理系が実際に
    持っている** op を 1 つも落としていないことを別に見る。
  - 索引の `color` は別の op ではなく `backends_color` の担当分に貼り直した札なので、
    層の数え上げから外す(tier で照合すると 12 件を「欠落」と読み違える)。
  - 破壊試験は、台帳をまるごと外した一覧・台帳 1 本を抜いた一覧・レジストリ 1 本を
    抜いた一覧を**本物の判定に通して**落ちることを見る。さらに **CI の環境を手元で
    作る**検査を置いた(重い extras の 32 op を落としても通ること)—— CI を待って
    赤を見るのでなく、先に確かめる。
  - ★★**CLI の一覧にも同じ穴が在った(3 面目)**。`fullseye ops --search msa` は
    **`0 ops match` と言い切って**いた —— 台帳には 4 件在るのに。`--include-ledger` を足し、
    既定では並びを変えずに**何件隠れているかを添える**(`--- 台帳層にさらに 4 件 ---`)。
    「0 件」と「0 件に見えているだけ」は別物である。★同じ欠陥は `has` では **2026-09-20**
    に塞がれていた(N131「発見面と判定面が別だった」)—— 1 つの穴に 3 つの面が在り、
    3 回別々に踏んだ。門は「台帳に当たりが在るのに黙る出力」を落とす(破壊試験つき)。
    MCP は索引を読むので初めから届いていた。
  - 出どころ: 外部 AI レポート第 58 報 N218(「`list_ops()` が 1 件しか返さない」)。**その主張は
    一次検証で再現しなかった** —— 公開 wheel 0.2.2 = 740 / 0.2.3 = 741(同じ空の環境、Python
    3.11 と 3.14 + NumPy 2.5.3 の両方)。退行は無い。だが指していた穴は本物だった。

- ★★**掴めるのに見つけられない backend を塞いだ**(`zed` / `kinect`)。`Camera._raw_grab` は
  **10 分岐**を持つのに `_enumerate` は **6 分岐**しかなく、**Stereolabs ZED と Azure Kinect は
  開けば取れるのに装置一覧に出てこなかった**。例外は出ず、`list_devices()` が静かに短い答えを
  返すだけなので、走らせても気づけない —— 0.2.3 で直した `genicam` が `[]` を返していたのと
  同じ型である。分岐を数えたのは **AST**。正規表現で数えたら比較の左辺の綴り違いで
  10 分岐中 5 しか見えなかった。
  - ★**ZED の同一性は `serial_number` ではなく `id`**。公表 API reference が
    「`serial_number` は既定 0、**Windows では取得できない**」と書いている。serial を鍵に
    すると全機が同じ鍵になるので、serial は取れたときだけ添える。
  - ★**列挙できても開けるとは限らない**。`DeviceProperties.camera_state` の既定は
    `sl.CAMERA_STATE.NOT_AVAILABLE` なので、一覧に出た装置が塞がっていることがある。
    黙って落とさず状態を添えて返す —— 「在るが使えない」は装置についての**発見**であって
    不在ではない(規格が必須と言う機能の不在を見せるのと同じ考え方)。`CAMERA_STATE` の
    全メンバーは公表文書から裏が取れなかったので**決め打ちせず**、文書が名指しする
    `NOT_AVAILABLE` とだけ突き合わせる。
  - ★**Kinect は列挙そのものが装置を開く**。`pyk4a` は台数しか返さないので、シリアルを
    読むには `PyK4A(device_id=i).open()` が要る(公式 `example/devices.py`)。だから必ず
    閉じ、開けなかった機は落とさずに「在るが開けない」として返す。
  - 門は**再発を数で止める**: `_raw_grab` の分岐がすべて `_enumerate` にも在ることを
    AST で突き合わせ、装置を持たない合成 backend は `NOT_ENUMERABLE`(`callable` / `dir`)に
    **理由つきで**名指しする。免除の側も実在を確かめる。破壊試験は 8 backend それぞれを
    1 つずつ消して、門が落ちて**その名前を名指しする**ことまで見る。
- ★**文書の表にも同じ盲点があった**。`docs/CONNECTIVITY.md` の `実装` 列は「opener が
  在るか」だけを言っていたので、**開けるが見つからない** zed / kinect も ✓ のままだった。
  列を `開く` と **`見つける`** に分け、門が AST から数えた実際の分岐と突き合わせる
  (壊して確かめた)。

## 0.2.3 — 2026-09-25

- ★★**うなり・力学系・様式化・極小曲面 23 op**(math 族に新カテゴリ `wave` 6 + `dynsys` 6 で 43 → 55 op、printpath に新カテゴリ `npr` 6 op で 17 → 23 op、3-D に新カテゴリ `surface` 5 op。合計 2,114 → 2,138)。**新しい型の語は 1 つも作っていない**(matrix / signal / mask / image2d / measurement / table / pairs / flow2d / mesh / voxel / points はすべて既存)。**新族を立てずに既存台帳の新カテゴリに入れた** —— 新族は登録面が 21 手順ぶん増え、時間の大半がそこに消えるため。
  - ★★**干渉縞と印刷のモアレは同じ数学である**。教科書では別の章に載っているが、どちらも「2 つの周期構造の周波数ベクトルの差」で式は 1 本しかない。光のほうは縞間隔 `λD/d` を**作った op とは別の op**(`wave_fringe_period`)に測り返させ(4 設定すべて比 0.998〜1.003)、印刷のほうは**描く前に**モアレの周期を言い当てて重ねた絵の FFT で測り返す(比 0.948〜0.986)。同じ線数なら周期は閉形式 `1/(2 f sin(Δ/2))` で 1e-6 未満まで一致し、同じスクリーン同士は `inf` を返さず拒む。
  - ★**矩形膜の固有値は `π²(m²/a² + n²/b²)`** —— 正方膜の 8 モードが**最大差 0.00e+00**。よく書かれる `mnπ` は**積**の式で、(1,1) と (2,2) の比だけでは区別できないが**縮退の重複**(5 が 2 回・10 が 2 回)まで見ると完全に分かれる。節線の本数 `m−1` / `n−1` は整数なので丸めの余地がない。★**クラドニ図形は「板」ではなく膜の解**である(板は重調和方程式に従う別物で、砂が節線に集まる絵は同じでも周波数比は合わない)—— 膜と明記して膜の真値だけで採点する。
  - ★**円膜の節円は `J₀` の零点 / k** にある。自由端の量子化を決めるのは `J′₀` の零点で、そちらは**腹**の位置 —— 取り違えると op が誤っているように見え、実際に一度読み違えた(op は正しく、検査が誤っていた)。門には「`J′₀` と比べると合わない」ほうも書いて固定した。
  - ★**既存 op との往復と、消える偶数次**。`wave_grating_orders` の次数を既存 `grating_wavelengths` に逆算させると **550.000000 nm** に戻る。伝播しない次数(`|sinθ| > 1`)は角度を捏造せず `propagates=False`。さらに既存 `fraunhofer_pattern` と突き合わせると、デューティ 50 % の矩形格子では**偶数次が消え**(矩形波のフーリエ係数が偶数調波でちょうど 0)、3 次 / 1 次の強度比は `sinc(m/2)²` の 1/9(実測 0.1140)。★これも最初「±1, ±2 が立つ」と期待して NG にした —— **期待のほうが誤っていた**。山の位置だけを見るより強い門になった。
  - ★★**測るときに探す範囲を切らないと別の山を拾う**。うなりは**低周波**側なので `f_max` を渡さないと**スクリーン自身の山**(どの角度でも 16.7 px = 1/f)を拾って「予言と全然合わない」と読める。逆にハッチの線は**高周波**側なので `f_min` を渡さないと**濃淡の包絡**(元の絵と同じ 24 px)を拾って向きが 90° ずれて見える。**どちらも一度読み違えた** —— 欠陥は op でなく測り方にあり、両方 PoC と門にコメントで残した。
  - ★**様式化は「絵の良さ」でなく「保った量と捨てた量」を数で返す**(既存の NPR ライブラリは絵しか返さない)。網点が捨てたのは階調で、**保ったのは局所の平均濃度**(4 周期の窓で平均すると元の濃淡に戻り、平均絶対差 0.0517)。彫版線のインク率は `w/d` の閉形式と 4 段すべて**差 0.0000**。Lloyd のエネルギーは**既存 `stipple_energy`** が測って単調減少、セル平均は L2 最適でセル 10 個を全数走査して反例 0。
  - ★★**ハッチの向きが docstring と逆だった**のを門が捕まえた。「ストロークはエッジに**沿う**」と書きながら、実装は構造テンソルの向きをそのまま周波数ベクトルにしていたので**横切って**いた(線は周波数ベクトルに直交に走る)。向きが構成で分かっている縞を渡す門で顕在化 —— 絵を見るだけではどちらも「それらしい線」に見える。90 度を足して直し、ずれは 0.0〜0.3°。
  - ★★**力学系は「見て分かる」が一切効かない**。ローレンツ・アトラクタの図は積分器が 1 次でも 4 次でも蝶に見えるので、採点を全部絵の外から取った: 厳密解 `expm(At)x₀` に対し RK4 の誤差は刻み半分で**比 16.0 / 16.0 / 16.0**(4 次)、対照群のオイラー法は 2.08 / 2.04 / 2.02(1 次)、同じ `dt = 0.01` で 2.02e-02 対 3.33e-10。
  - ★★**リアプノフ指数の和はトレース恒等式**で厳密に `−(σ+1+β) = −13.666667`、実測 −13.666664(差 **2.57e-06**)。指数を出す手続き(接流 + QR)とはまったく独立なので、片方が壊れれば一致しない。λ₁ = 0.9142(公表値 0.906)、λ₂ = −0.008(理論 0)、保存系の対照群は和 4.87e-15。
  - ★★**残差を隠さず、正体を探し当ててから書いた**。① 周期倍分岐は `r = 3` と `1+√6` が厳密値だが、**分岐点での収束は代数的**なので有限の burn-in では必ず手前に見える(δ も 4.7485 対 4.6692 と 1.7 % 偏る)。門は「誤差が小さい」ではなく**「burn-in を伸ばすと置いていった分だけ縮む」**(2,000 → 20,000 で **10.9 倍**)で置いた。② 相関次元は円 1.0061・カントール 0.6408 と合うのに平面は 1.8789(真値 2)。最初に疑った「点数が足りない」は**外れ**で(400 → 3,000 点で 1.8825 / 1.8789 / 1.8709 と**むしろ下がる**)、正体は**べき乗則を見る半径の窓** —— 既定は対距離の 1〜25 パーセンタイルで、有界な集合では上端が境界に当たり相関和が飽和して傾きが寝る。窓を小さい `r` 側に寄せると 1.887 → 1.947 → 2.050。docstring に実測ごと書き、`r_lo` / `r_hi` を明示するよう促す。
  - ★★**場を測るのは PIV 族の既存 op**。`ode_vector_field_grid` は `flow2d`((2, H, W) の (dy, dx))を返すので `piv_divergence` / `piv_vorticity` / `piv_flow_magnitude` がそのまま食う。線形系では発散が厳密に `tr(A)`・渦度が `A₁₀ − A₀₁` で 4 通りすべて 1e-6 未満、ローレンツの xy 断面は `−σ−1 = −11.000000`。★**最初 (H, W, 2) で返していて連鎖ファザーに捕まった** —— そちらのほうが自然に読めるが、`flow2d` は既存の型で既存の述語と既存の消費側があり、転置を返す行は**型の嘘**になる。読みやすさより既存の語彙に合わせた(結果として 10 本の既存 op が下流に繋がった)。
  - ★**系は族名か係数配列で受け、callable を取らない** —— 型付き台帳は入力を sort で登録し、連鎖ファザーがデータから引数を組むので callable は載らない。
  - ★★**極小曲面は定義そのものが門になる**。「平均曲率 H が至るところ 0」という定義を、**作り方を知らない既存 `vertex_curvature`** が採点する。カテノイド・ヘリコイド・エンネパー・シェルクの `|H|` 中央値は 0.00002〜0.00014 で、対照群の単位球は **1.00004**・半径 1 の円柱は **0.50000** —— 門が素通しでないことの証拠。★**ガウス曲率の一致は必要条件にすぎない**(カテノイドとヘリコイドは等長なので K が一致するが、K が一致しても極小とは限らない)—— 門にするのは H。
  - ★**ジャイロイドは節面近似であると明記する**。`level = 0` で場は体心反転に対し奇なので体積比は対称性からちょうど 1/2(48³/64³/96³ で 0.499928 / 0.499981 / 0.499991、格子に依らない)。だが Schoen のジャイロイドは `H = 0` で、**節面近似には残差が残る**(`|H|` / 主曲率スケール = **0.1250**)。★docstring に「約 1 %」と書いていたのを実測の 12 % に直した —— 見積りを実測と同じ顔で書かない。
  - ★★**引数で戻り値の型が変わる関数は台帳に載せられない**ので、ジャイロイドを **2 つの op に分けた**: `gyroid_isosurface`(mesh、scikit-image が要る)と `gyroid_solid_mask`(voxel、numpy だけで動く)。`thickness` を渡すと mesh でなく volume を返す設計は、宣言 out 型を 1 つ与えられない —— `indices_to_labels` で踏んだ「1 語が 2 つの形を指す」型の嘘と同じ型。分けた副作用として、**固体形は scikit-image の無い環境でも使える**ようになった。
  - ★**管メッシュは平行移動フレームで掃く**(フレネ枠は直線部で法線が定義できず、変曲点で従法線が反転して管がねじれる)。真値は「円を中心線にするとトーラスになり体積 `2π²Rr²`・表面積 `4π²Rr` が解析解」で、既存 `mesh_volume` / `mesh_area` が比 0.997 / 0.999。まっすぐな区間を含む曲線でも半径が 0.150000000000 で崩れない。
  - PoC 2 本: `poc_beats_fringes_and_screens`(6 章・図 13 枚・**検査 36**・6.4 秒)と `poc_what_a_picture_cannot_check`(8 章・図 11 枚・**検査 43**・14.2 秒)。能力ノート `docs/capabilities/beats-fringes-and-screens.md` と `docs/capabilities/what-a-picture-cannot-check.md`。
  - ★★**既存 PoC 3 本が「この op が無い」と書いていた穴を、今回の op が埋めた** ——
    そして**穴の記録を語で固定していたせいで 3 本とも落ちた**。`poc_moire_screen` は
    `op_find("moire")` が 0 件であることを、`poc_print_registration` は 'halftone' /
    'screen' / 'moire' で名前 0 件であることを検査していた。埋まった語は**消さずに
    「在ることの検査」へ裏返した**(消すと「昔から在った」ことになり、何が効いたのかが
    記録から落ちる)。残っている穴は語を絞って据え置き: ノッチ/destripe/mura(周期
    ノイズを**落とす**側。予言する側は埋まった)、rosette / misregist / lpi / trapping
    (印刷の**測る**側)、laser / stripe_center(光切断の輝線中心)。
    ★`poc_weld_bead_profile` は `op_find("stripe")` が `wave_fringe_period`
    (「縞模様の画像から周期を測り返す」)を拾って落ちた —— あれは画像全体の 1 本の
    支配的な周期を返す op で、列ごとの輝線中心ではない。**語で穴を固定すると、別の
    意味で同じ語を使う族が来た瞬間に偽陽性になる**(この repo で 3 度目:
    `fly_hex_lattice` → `halftone_moire_period` → `wave_fringe_period`)。穴の主張は
    語でなく「何ができないか」で書くこと。
  - ★**橋のノブが 1 本死んでいたのを実測で潰した**。`tb_dynsys_correlation_dimension`
    の `b` は既定ヒューリスティック(正の数値既定を持つ先頭 2 引数)が `max_points` を
    選ぶが、**探針では答えを 1 桁も動かさない**(点群がどの上限より小さい。実測 1,000 /
    4,000 / 8,000 で 2.637035 のまま)。動かすのは `n_radii`(6 → 42 で 2.678 → 2.632)
    と、本当に効く `r_lo` / `r_hi` だが、後者は既定が `None` =「データから決める」意味
    なので正の数値既定を要求する橋の選定には載らない。**嘘のノブを 1 本足すより a だけ
    配線して b を『未使用』と書く**ほうが正しいので `OP_TUNABLE_OVERRIDE` に入れた。
  - 3-D の例 `examples_3d/minimal_surfaces.py`(極小 4 種 + 対照群 + 曲げの族 + ジャイロイド
    + 管メッシュ)。★op 図は `--only` で 1 本だけ描き足した —— 道具の help は「登録簿を
    増減させたときは全数で回すこと」と言っているが、その注意の理由は**消えた op の行が
    manifest に残ること**で、今回は 1 本増えただけ。増減が正しく反映されたことは
    `test_op_figures` の「manifest と登録簿が一致」が確かめる(全数 50 分は回していない)。
  - ★**登録面の実測**: `printpath` は `test_printpath` が `set(OPSPRINTPATH) == set(__all__) − {定数}` を要求するので**台帳と `__all__` の両方**に書く必要がある(math は `MATHOPS` と `__all__` が別物なのでやはり両方)。3-D 側は `ops3d` の台帳だけで facade に通る(`geodesic_dome` と同じ)。橋(`backends_typed`)に新しく載ったのは `tb_dynsys_correlation_dimension` 1 本だけで、探針の 3-D 点群に対して意味のある測定を返すので免除台帳には入れない。

- ★**定理が門になる図 9 op**(math 族に新カテゴリ `construct` 8 op、3-D に新カテゴリ `polyhedron` 1 op。math 35 → 43 op、3-D 366 → 367 op)。アポロニウスの円・フォードの円・測地ドーム・葉序の螺旋・IFS のアトラクタ・空間充填曲線。★**これらの図はきれいなので、合っているかを誰も確かめない** —— 実装が少し間違っていても円は詰まるし螺旋は回る。だから**絵とは独立の真値を持つものだけ**を入れた。**新しい型の語は 1 つも作っていない**(table / pairs / signal / measurement / mesh はすべて既存)。
  - ★**デカルトの円定理** —— 生成は反射 `k' = 2(k₁+k₂+k₃) − k₄` で行うので、**接触を距離から探し直して**定理に入れる(中心の計算まで一度に効く)。depth 4 の 164 円で見つかった接触 4 円の組すべてが相対ずれ 1e-13 以下。★**整数充填**: 種 `(−1, 2, 2, 3)` の曲率はどこまで行っても整数のまま(Lagarias–Mallows–Wilks)—— 絵では絶対に見えない種類の誤りを捕まえる。定理を満たさない四つ組は fail-closed で拒否。
  - ★**整数の等式 |p·s − q·r| = 1** —— フォード円が接するのはこのときに限る。分母 12 までの 47 円・**1,081 組で不一致 0**、個数もオイラーの関数の和 `1 + Σφ(k)` と一致。★検査を最初 x の差だけで書いて落ちた —— 円は `(p/q, 1/(2q²))` に**載っている**ので接触は 2 次元の距離で見る(0/1 と 1/9 は x で 0.111、2 次元で 0.506 = 半径和)。
  - ★★**オイラーの公式** —— 測地ドームはどれだけ細分しても**次数 5 の頂点がちょうど 12 個**(f = 1, 2, 3, 4, 6 すべて。`V − E + F = 2`)。次数は**既存の別実装** `conngraph.graph_degree_table` に数えさせた —— 自分で数え直して自分と一致しても、何も確かめたことにならない。既存の `mesh_subdivide` は任意メッシュの細分で、正多面体からの構成は持っていなかった。
  - ★**フィボナッチの斜列** —— 葉序は角度をどう選んでも螺旋に見えるので、絵を見ずに近傍の**番号差**を数える。黄金角では山の **7/7** がフィボナッチ(8, 13, 21, 34, 55, 89, 144)、対照群 137.0° は 2/7、90° も 2/7。
  - ★**モランの式 vs 既存 op** —— 相似次元 `Σrᵢᵈ = 1` は**描く前に**解ける(シェルピンスキー 1.5850 = log3/log2 と 9 桁一致)。描いた点は既存 `fractal_dimension`(箱数え)が 1.6164。導出も入力も違うので一致は偶然では起きない。相似でないアフィン写像(バーンズリーのシダ)は「モランの式は使えない」と拒否する。
  - **置換であること** —— 空間充填曲線は 4ⁿ 点をちょうど 1 回ずつ通り隣は距離 1(hilbert / moore / boustrophedon)。`row_major` は行末で跳ぶので隣接が成り立たない = 対照群。閉じているのは moore だけ。局所性は主張でなく**表**: ヒルベルトは k=32 で 6.38 ≈ √32、走査線は 16.07。
  - PoC `poc_theorems_as_pictures`(6 章・図 11 枚・検査 20、**図なし 0.2 秒 / 図あり 3.6 秒**)。能力ノート `docs/capabilities/theorems-as-pictures.md`。
  - ★★**検査そのものの欠陥を 2 件見つけた**。① `pytest.raises(match="similarit")` は **op 名 `ifs_similarity_dimension` に当たって必ず通る**。しかも preset 名を間違えており(`"fern"`、正しくは `"barnsley_fern"`)、「未知 preset の拒否」を見て合格していた —— 「拒否した」だけを見て「**なぜ**拒否したか」を見ないとこうなる。`match="is not a similarity"` に直した。② 型を `points` で登録して型契約の門に捕まった —— `points` は **(N,3) の 3 次元点**で、2 次元の点列は `pairs`。名前が似ているので取り違えやすい。
  - ★**図が数値検査の盲点を暴いた**。測地ドームの図を三角形 1 枚ずつ焼いていたため、呼び出しごとに自分の外接矩形へ正規化され「各三角形が画面いっぱいに伸びた線の山」になっていた。**検査は 20 件とも通っていた**ので、図を開くまで気づけない。共通の座標系で辺をまとめて焼くよう直した。

- ★★**遅さの正体を測ってから直した(`import fullseye` 0.855 → 0.535 秒)**。スイートが 38 分かかることについて、まず「全 op を実行する門が同じ仕事を繰り返しているので統合する」「Cython にする」を考えたが、**どちらも測る前の見当違い**だった(統合対象は実測 109 秒、Cython は重い計算が既に C なので効かない)。`--durations=80` で内訳を取ったら 2,301 秒はこうなっていた: PoC 138 本を別プロセスで走らせる setup **355.8 秒** / サンプル 100 本で **226.2 秒** / `test_docs_index_reachable` **195.8 秒**(うち 1 本で 129 秒)/ `test_scale` **194.1 秒**(うち 1 本で 143 秒)/ **残り 14,038 テストは合計 465 秒(平均 0.033 秒)**。★**門の本数は時間にほぼ無関係**で、時間は「スクリプトを走らせる門」と「同じ走査を繰り返す門」にあった。直したのは 3 か所、どれも**答えを変えずに仕事を減らす**(近似も間引きもしない):
  - ★**レシピ op の登録探針を版で鍵付けしてキャッシュ**(`backends_r3`)。登録前に 56 本を 32×32 の探針で実際に走らせて動かないものを落とす門が、**`import fullseye` 861 ms のうち 316 ms (37 %)** を使っていた。判定は (レシピ本文・バックエンドの版・Python・プラットフォーム) だけで決まるので、その指紋を鍵に覚える。**版が 1 つでも変われば鍵が動く**ので、cv2 5.0.0 で `BRISK_create` が `xfeatures2d` へ移り「登録されているのに全画像で 0.0 を返し続ける op」を 2 本落とした、あの事故は次も捕まる。`FULLSEYE_BACKEND_PROBE=always` で常に実測。門は「覚えた答えと実測の登録簿が**一致**すること」「版を動かすと鍵が動くこと」「キャッシュが repo の中を指さないこと」の 3 本。**op 数は 931 のまま不変**。
  - ★**`opdocs._records()` を 1 プロセス 1 回に**。1 回 7〜11 秒のこの走査を `gen_docs_index_ops` が 6 言語 × 3 ブロックで **18 回**呼んでおり、`test_the_generated_blocks_are_current` だけで **129 秒**だった。同一プロセスでは同じ答えなので覚える(`_records_cache_clear()` が出口)。**129 秒 → 3.5 秒未満**、`regen_all` も速くなる。門は「記憶と組み直しが一致すること」。
  - ★**タイル分割の門は超えたら打ち切る**(`test_scale`)。`_NOT_TILE_SAFE` の 166 op を探針 × パラメータ 2 × タイル 2 で**全部**回していたが、判定は「1e-9 を超えるか」の**真偽**だけ。超えた時点で返せば判定は 1 件も変わらない。**143 秒 → 8.8 秒**。
- ★**触った帳簿に反応する門だけを回す前哨 `tools/preflight_op_add.py`**。`regen_all.py` は「生成物をどれを作り直すか」を記憶で選ぶのをやめた道具だが、**門の側は記憶で選んだままだった** —— complex 第 2 陣を足した回、38 分のフルスイートを 3 回まわして 1 件ずつ潰し、後半 2 回で直したのは**6 ファイルだけ**(関係する門は 2 ファイル)。門の一覧は**手で書かない**: ① `tests/` を走査して「帳簿を名指ししている門」を拾い、② `git diff` で今回触った帳簿に絞る。新しい門が `op_summary.json` を読み始めたら自動で入る。★選ぶ語は「その帳簿を読んでいる証拠」に限ること —— `__all__` / `list_ops` のような汎用語を入れると 392 本中 107 本を選んだうえ、肝心の `test_op_probe_ledger`(その語を持たない)を**取り逃す**(実測)。**これはフルスイートの代わりではない**: push 直前には凍結した木で 1 回全部を通す(3.10/3.12・Linux・wheel の中身はここでは捕まらない)。

- ★**複素平面を「面」で見る 8 op(math 族 27 → 35 op)**。既存の複素解析 op は**曲線の上**(積分・巻き数・ローラン係数・等角写像)しか扱っていなかった。ここで足すのは**領域の上** —— `cplx_plane_grid` / `cplx_rational_field`(有理関数の値の場)/ `cplx_domain_colour`(位相彩色)/ `cplx_newton_basins`(ニュートン法の吸引域)/ `cplx_escape_time`(脱出時間)/ `mandelbrot_interior`(閉形式の内部判定)/ `potential_flow_joukowski` / `joukowski_circulation`。**新しい型の語は 1 つも作っていない**(cimage / rgbimage / labels2d / mask / roots / signal はすべて既存)。
  - ★**この種の図はきれいなので、合っているかを誰も確かめない**。だから採用基準を「**定理が門になるか、既存 op が真値になるか**」に置き、使った式で答え合わせをする op は採らなかった。実測: 偏角の原理を既存 `cplx_winding_number` に数えさせて **+3 / +1 / −2**(窓の外の零点は 0 = 対照群)/ ★**絵そのものから定理が読める** —— 位相彩色の色相が回る回数が零点の位数で、**画素の RGB だけ**から 1 / 2 / 3 / −2 を数える / ★★**Cayley 1879** ——`z²−1` の吸引域は 2 つの半平面という厳密解で、512×512 = **262,144 画素すべて**が一致し未収束 0。3 次は Cayley が解けなかった側で、同じ格子の境界画素が **1,026 → 13,348**(それでも共役対称は 1 画素も外れない)/ ★**閉形式の内部判定**は反復せずに内側と言え、**反例 0 件**、ただし実際に残った画素の **90.1 %** しか覆えない(下界であることも数で出る)/ `c = 0` のジュリア集合は単位円板(半径で全数走査)/ 翼まわりの場は翼の外で正則なので既存 `cplx_cr_residual` が **2.06e-04**(乱数 1.04・共役 2.000 が対照群)/ 循環は経路に依らず(外周 −3.0263 / 内周 −3.0263、流束 1.3e-07)、後縁が有限なのは**クッタ条件のおかげ**で循環 0 なら 22.9 → 22,020 に発散する(対照群)。
  - ★**計画になかった定理が 1 つ増えた**: 揚力係数と薄翼理論の比が、迎角にも速さにもよらず**厳密に a/b**(円の半径と写像の特異点の距離の比)。実測のずれ 2.2e-16、厚みを 0 に近づけると薄翼理論に戻る。
  - ★★**既存 op が壊れて見えたが、壊れていたのは呼び方だった**。`cplx_cr_residual` が正則な場で 0.95、乱数で 1.04 を返し「判別していない」と一度結論しかけたが、docstring に「**行は虚部の増える向き**」と書いてあった。こちらの格子は画像の並びなので、op は**共役の場**を正しく測っていた。食い違いは罠にせず**門**にしてある(「そのまま渡すと 2」と「反転すると ≈ 0」の両方を同じ検査に書く)。なお「ちょうど 2」が出るのは中心差分が厳密になる 2 次以下の多項式のときだけで、一般の正則場では 2 から同じ桁の床の分だけ引かれる(実測 1.999951)。
  - PoC `poc_complex_plane_fields`(6 章・図 9 枚・検査 24、**9 秒**)。能力ノート`docs/capabilities/complex-plane-fields.md`、展示館 #138、件数 2,097 → 2,105。facade(`api.py` と `fullseye/__init__.py`)にも通した —— 台帳に載せるだけでは`test_fullseye_facade_exports_mathops` が落ちる。
- ★★**PoC が遅いと CI の全シャードが落ちる**(py3.12 で実際に落ちた)。スイートは`examples/poc_*.py` を**全部**セッション・フィクスチャで並列実行し、PoC ごとにパラメータ化されたテストが各シャードに散るので、**1 本遅いとどのシャードも同時に赤**になる。原因は 2 つとも自分の欠陥だった: 図を出さない設定(`FULLSEYE_FIGURES=off`)でも 72 コマのGIF を**組んでから捨てていた**(`examplefig.enabled()` は「重い描画を組む前の分岐に使う」とdocstring に書いてある)/ ★**重みつき Lloyd が各反復で `(画素 × 点)` の距離行列をまるごと作っていた** —— 202×300 に 9,000 点で 5.5 億要素(4.4 GB 相当)を 18 回。`cKDTree` は**厳密に同じ最近傍**を返すので、置き換えても答えは変わらない(総当たりと突き合わせて**最大差 0.000e+00**、`np.array_equal` を回帰検査に固定)。点描 **101.4 秒 → 0.4 秒(250 倍)**、`stipple_energy` 0.02 秒、PoC 全体は図なしで **322 秒 → 29.8 秒**。
- ★**写真を 1 本の線にする 9 op**(`fourierdesc` に 3・`printpath` に新カテゴリ `stroke` 6。shape2d 13 → 16 op、printpath 11 → 17 op)。濃淡を点描にして 1 回ずつ通って戻る**閉じた巡回路**にし、等弧長に打ち直して**複素フーリエ級数**に載せ、**回る円の連鎖**として描き直す(TSP art、Kaplan & Bosch 2005)。出口は既存の `contours_to_gcode` → `gcode_time_estimate` なので、**「この絵は 1 本の線で紙の上に 15.57 m、プロッタ最短 8.6 分」**まで出る。`--image` で自分の写真でも走る。
  - 様式化は必ず「それらしい絵」が出るので、**各段を数で門にした**: 点描はランプ画像で帯ごとの点数と暗さの相関 **0.9946**(対照の一様画像では等間隔、最近傍距離の変動係数 0.13 対 0.37)/ Lloyd のエネルギーは**単調減少** / 巡回路は**最小全域木より短くなれない**ので比で言う(**1.146**、素朴な座標順は **41.4**)/ 濃淡の再現は相関 **0.984**(同数のランダム線は **+0.013**)。
  - ★★**相関だけでは指数が見えない**。重みつき Lloyd が作るのは重心ボロノイで、最適な点密度は重み ρ に対し **√ρ** に比例する(Gersho 1979、2 次元で ρ^(d/(d+2)))。実測の指数は **0.61** —— 相関 0.9946 でも密度は暗さに**比例していない**。重みを二乗して初めて 0.77 まで上がる。「相関が高い」は「比例している」ではない、という門を足した。
  - ★**ペン幅は解くもの**: 線が重ならない範囲で `インク率 ≈ 線長 × ペン幅 / 面積`。解いた 0.900 px でインク率は目標の **0.890 倍** —— 不足の **11 %** が**線の重なりの量**そのもの(合併は和より小さいので実測は必ず予言以下)。**偏りで門を作ると落ちる**: この絵では既定の 1.0 px がたまたまほぼ当たっており(偏り −0.0031)、解いた幅のほうが偏りは大きい。閉形式が当てるのはインク率のほうなので、門をそちらに移した。
  - ★★**ナイキストをフーリエの前に確かめる**。等弧長の打ち直しは、標本間隔が線分より粗いと角を切って**線そのものが短くなる** —— 載せる前の段階で情報が落ちるので、「予言が当たった」の土台が崩れる。実測(線分 平均 2.08・中央 1.57・最小 0.052 px): 16,384 点(間隔 1.14 px)で長さ保持 **0.935**、32,768 点で **0.967**、65,536 点で **0.984** —— 誤差はきれいに **1/N**(6.5 → 3.3 → 1.6 %)。門は「倍にすると半分」と「95 % 以上残る」の 2 本。
  - ★★**円の本数は描く前に決まる**: パーセバルにより次数 K の打ち切り誤差は「|k| > K の係数の二乗和」に**厳密に等しい**。**K=16 → 95.9 %、K=64 → 99.0 %、K=600 → 99.97 %**、予言と実測の差は機械精度。既存の `elliptic_fourier`(Kuhl–Giardina の実係数)とは用途が違うので両方置く。
  - ★**検査が実装のバグを 4 件見つけた**(どれも例外を出さず、絵はそれらしく出ていた): 偶数点で**ナイキストの係数を二重に数えてパーセバルが破れていた**(n=8 で 1.17e-01、n=512 で 7.5e-03。正方形の輪郭ではその係数がたまたま 0 に近く、最初の検査は通っていた —— 探針 1 枚では足りない)/ 打ち切った係数列では予言が**下界**なのに「厳密」と書いていた / **弧長の打ち直しが冪等でない**(2 度かけると点が最大 3.73 px 動き、長さが 3.25 % 縮む)/ **ペン幅が階段**で濃淡を合わせられなかった(0.5 / 1.0 / 1.5 px が同じ絵)。
  - ★**PoC の成果物が主張と食い違っていたのを直した**。GIF は「回る円の連鎖が描く」と書きながら、実際には**次数 K を上げた再構成を並べていただけ**で、円も腕も一度も描いていなかった。`contour_epicycle_chain` を実際に位相で回すようにし、腕の本数を **1 → 4 → 16 → 90 → 600 → 4000** と上げて**絵が正体を現す**作りにした。図は**インク率を保って**描く(拡大時に線幅を据え置くと濃淡が消え、相関 0.984 の線画が真っ白に見えた —— 絵ではなく描き方の欠陥)。
  - ★**同梱する画像を差し替えた**。最初はアポロ 11 号が月面で撮った粉塵の実写だったが、**被写体が無く**「何の絵か分からない」うえ、大きな明暗の構造が無いので点の密度に疎密が出ない —— 様式化の PoC としては題材が成立していなかった。葛飾北斎「神奈川沖浪裏」(富嶽三十六景、1830-32 年頃)の**メトロポリタン美術館 Open Access 版**(`isPublicDomain: true` = CC0、object 45434、画像 DP130155)を輝度化して 202×300 に縮めた 49 KB を同梱する。なお**線画には向かない**ことも分かった: 重心ボロノイは必ず画面全体を埋めるので、暗い画素が数 % しかない墨の線画では点の大半が白地に配られる。
  - PoC `poc_one_stroke_epicycles`(6 章・図 9 枚・検査 24)。能力の区分に**「描く」= Draw** を足した(機械に線を引かせる層。「見せる」が人に見せる絵なのに対して出口が G-code)—— 生成器の英語名表に登録していなかったため英語版の見出しだけ日本語で残り、`test_no_silent_japanese_in_translated_docs` が拾った。
- **性能の門を 1 発計時から最小値 3 回に**(`test_sparse_is_faster_than_dense_at_scale`)。同じ木・同じ機械で通ったり落ちたりしていた(実測: 疎 1175 ms 対 密 3251 ms = 2.77 倍で失敗、直前の実行では通過)。OS のスケジューラとキャッシュの揺れがそのまま入るので、各側を 3 回測って**最小値**を採る(1 回目が暖機を兼ねる)。閾値の 3 倍は緩めていない。
- ★**測地の鎖を閉じる 6 op(dem 族 19 → 25 op)**: 能力ノート `docs/capabilities/geodetic-frames.md` が**自分で「ジオイド高・標高・局所 ENU・測地成果の変換はどれも未実装」と名指ししていた**穴。答え合わせは合成値ではなく**公開された測量成果 523 点**(NOAA/NGS、コロラド州フロントレンジ。1 点につき楕円体高 h・正標高 H・ジオイド高 N・地心直交座標が全部公開されている)で行った。
  - `dem_geoid_height` —— 公開ジオイド格子を緯度経度で双一次補間。**格子の外は端で埋めず拒否する**(外挿した undulation は測量値ではない)。実データでは 523 点のうち 15 点が格子の外に落ち、拒否が実際に働いた。0.25 度の GEOID18 格子から補間した値と、同じ点で公開されている GEOID18 の値の差は**rms 11.1 cm・最大 44.5 cm**(山地の縁を選んだので勾配が大きい)。参考に GEOID18 と旧 GEOID12B のモデル差は同じ格子上で平均 −1.0 cm・−9.8〜+6.3 cm ——**粗い格子を補間する誤りのほうが、モデルを 1 世代取り違える誤りより大きい**。
  - `dem_height_frame_convert` —— 楕円体高 ↔ 標高。どちらからどちらへ移すのかを必ず書かせる(既定値を置かない)。
  - `dem_height_frame_residual` —— `h − H − N` の残差 = **高さの取り違えを静かにさせない検出器**。楕円体高をそのまま標高として使うと残差が −N に張り付き、実データでは中央値 16.75 m ずれた。さらにこの残差は**測量の等級を言われないまま並べ替える**: 水準測量 1.6 cm < 網調整 1.9 cm < GPS 観測 3.8 cm < VERTCON3(モデルによる基準換算)8.3 cm・最大 1.02 m。op は成果の由来を 1 文字も読んでいないのに、由来の順に出る。
  - `dem_datum_shift_3param` —— 地心 3 パラメータの平行移動。**パラメータに既定値を置かない**(黙って仮定すると「例外は出ないが数百 m ずれた座標」が出る)。
  - `dem_enu_from_geodetic` + `dem_geodetic_from_enu` —— 局所 ENU の往復。基準点は厳密に原点、既存の `dem_geodetic_to_ecef` を経由した**別経路と一致**することを門にした。その既存 op 自身も、今回 NGS が公開している地心直交座標と**rms 0.5 mm・最大 0.8 mm**で一致することを実データで確かめた(これまでは自分との往復しか測っていなかった)。
  真値はどれもこちらで作れる: 1 次式のジオイドなら双一次補間は厳密、2 次なら誤差は `|∂²N|d²/8` の内側、ENU の往復は 1e-11 度 / 1e-6 m、地球の丸みは 10 km で −7.8 m・100 km で −783 m。
- ★★**測定システム解析と測定の不確かさ 9 op**(`opsspc` に新カテゴリ `msa` 4 + `uncertainty` 5 で 5 → 14 op。合計 2,138 → 2,147)。**新しい型の語はゼロ**(入力も出力もすべて既存の `table`)。新族は立てず既存台帳の新カテゴリに入れた。管理図と工程能力は「工程のばらつき」を見るが、その数字は**測定のばらつきを含んだまま**である —— ゲージ R&R は総変動を「部品差」と「測る行為の差」に分け、GUM は同じ問いを 1 回の測定について立てる。
  - ★★**外部の公表値と厳密解が、合成データの門では出ない欠陥を 5 件出した**。恒等式・閉形式・対照群で作った検査 52 件を全部緑にしてから規格の worked example と突き合わせたら、**合成の門は 1 つも落ちていないのに**次が出た: ① 交互作用を誤差へ**プールする経路が無かった**(規格は交互作用が有意でなければ畳んで再計算する。EV が 0.214435 対 0.199933 = **7.3 % ずれる**)② 有効自由度を**切り捨てずに** t を引いていた(k が 2.1132、公表 2.12。規格は「切り捨てるのは t 表を引く直前」)③ docstring の「相関を無視すると**過小**評価」が**偽**(実例では 2.8 倍の**過大**)④ モンテカルロが**線形専用**で、補遺 1 が存在する理由(非線形での食い違い)を示せなかった ⑤「最短区間は位置が不安定」を**対称分布に限定していなかった**。どれも**仕様の不在**で、自分が書いた仕様どおりに動くかしか見られない合成の門には原理的に映らない。
  - ★★**規格の worked example を再現する**(10 部品 × 3 測定者 × 3 回の 90 点): EV 0.199933 / AV 0.226838 / GRR 0.302372 / PV 1.042327 で公表値と**最大差 1.5e-06**、寄与率 3.4 / 4.4 / 7.8 / 92.2 % は完全一致、ndc 4.8605(公表 4.861)。相関つきの例(電圧・電流・位相差 → 抵抗・リアクタンス・インピーダンス)も R / X / Z = 127.732 / 219.847 / 254.260 Ω と `u_c` = 0.0702 / 0.2961 / 0.2367(公表 0.071 / 0.295 / 0.236)。端度器校正の予算は寄与 25 / 5.8 / 3.9 / 6.7 / **2.9** / **16.68** nm —— 後ろ 2 つは入力が別単位なので**感度係数の扱いまで含めて**合っている。
  - ★★**モデルの選択が答えを動かすなら、選択を返す**。`interaction_pooled` / `interaction_p` / `pool_alpha` を結果に載せた。黙って切り替えると、同じ道具が同じ工程について別の数字を返し、理由が出力のどこにも残らない。★閾値 0.25 は**規格が明記した数ではない** —— 本文が言うのは「交互作用を見落とす危険を下げるため**高い有意水準を選べ**」という定性的指示だけで、0.25 はソフトウェア慣行の多数派(別の実装は 0.05)。例題の表は脚注で α=0.05 を宣言しているので、**表の再現を名乗る検査は `pool_alpha=0.05` を明示して通す**(既定値の妥当性とは別の話)。
  - ★★**負の分散成分は稀な端ではなく多数派である**。測定者差を**厳密に 0** にした合成データを種 40 本で回すと **31 本**で再現性成分が負に出る(期待平均平方の差は推定量だから)。0 に丸めるのは妥当だが、**丸めを申告しない実装は「差は無い」と言い切る** —— 正しくは「推定できなかった」。`clamped` 列がその申告。推定の揺れも隠さない: 真値 0.4 の繰り返し性は種 40 本で平均 0.39710・標準偏差 0.00788(理論 `σ/√(2df)` は df=960 で 0.00913)、再現性は測定者 4 人=自由度 3 からの推定なので真値 0.5 に対し標準偏差 **0.159**。
  - ★★**道具が正しく失敗することを設計に入れた**。比較損失 `δY = X₁²+X₂²` を `x₁=x₂=0` で評価すると感度 `cᵢ = 2xᵢ` が両方 0 になり、伝播則は `u_c = 0` / 区間 `[0, 0]` を返す —— 実装の誤りではなく**1 次近似が極値で情報を失う**手法の限界で、モンテカルロは同じ場所で `δy = 50e-6` / `[0, 150e-6]`(公表値と一致)。`x₁=0.010` では伝播則の区間が `[-96, +296]e-6` と**負の損失**を含む。0 を返すこと自体は止めないが、`guf_valid=False` と `invalid_reasons` を**結果に同伴させる**(警告は握りつぶされ、呼んだ側は「測定が完璧だった」と読む)。★区間の検査は**境界を渡されたときだけ**行う —— 「損失だから非負」は呼ぶ側しか知らない情報で、既定で 0 を下限と仮定すると負を取れる量で誤検出する。★なお**この検出条件そのものは本実装の判断**で、規格が列挙しているのは線形 3 条件・非線形 5 条件のほう。
  - ★★**厳密解で乱数を捨てた**。各 `u=1` の一様分布 4 つの和はスケールした Irwin–Hall(4) で、`F(s)=s⁴/24`(`F(1)=0.0417 > 0.025` なのでこの枝)を反転すると `y₂.₅% = √3(2·0.6^¼ − 4) = **−3.879407**`。これで**同じ「検証に落ちた」でも原因が逆**だと証明できた: 正規の例は伝播則が真値と厳密一致するのに落ちる(最短区間の**位置**の揺れ —— 対称分布では幅が平らな谷を持ち、位置 sd / 幅 sd が 5.2〜4.1。歪んだ出力では **1.0**)、矩形の例は真の半幅 `1.939703σ` に対し正規近似の `1.959964σ` を使うので差 **0.040521** が出る(超過尖度 `−6/(5n) = −0.3` で裾が薄いから構造的に広い)= **手法そのものの誤差**。
  - ★**カッパは一致率ではない**。合格率 0.95 の工程では独立でたらめに判を押しても素の一致率は 0.920 になるのに κ は 0.101。2×2 の閉形式 `2(ad−bc)/((a+b)(b+d)+(a+c)(c+d))` と 1e-12 で一致し、全員一致なら κ=1 が厳密に出る。
  - ★**分布の形から標準不確かさへの除数は分散の定義から出る厳密値**(矩形 `a/√3`・三角 `a/√6`・U 字 `a/√2`・95 % 区間 `a/1.959964`)。**既定の分布を置かない** —— 矩形を既定にすると、形を書き忘れた成分が黙って `a/√3` になり、三角のつもりなら 1.41 倍ずれた不確かさが例外なしで下流へ流れる。★`ν_eff ≥ min νᵢ` は**定理**(`Σuᵢ⁴/νᵢ ≤ (1/ν_min)Σuᵢ⁴ ≤ (1/ν_min)(Σuᵢ²)²`)なので門にできる。
  - ★**探針が「登録されたのに一度も計算しない」状態だった**。台帳の宣言は `table` だが `table` は「列名 → 1-D 配列」という広い型なので、連鎖ファザーがプールから拾った任意の表を渡しても列が合わず必ず拒否される —— **走ったことにはなるが計算はしていない**(拒否は CONTRACT なので発見にならず、門は緑のまま)。9 op ぶんの引数ビルダを足したら 5 本が「宣言型どおりの値を返して成功」に変わり、**そこで初めて本物の発見が出た**(分散分析表の非有限)。その非有限は契約なので**出現位置を宣言する**形で登録した(丸ごと許可は二度と鳴らない門になる)。
  - PoC `poc_measurement_system_analysis`(検査 28 / 図 9 / 4.7 秒)・能力ノート 1 枚・展示館 141 → 142 展示・対訳 9 op × 5 言語。
- ★★**連鎖ファザーが repo 直下にファイルを書いていた**(9 本。うち **6 本は commit にも入っていた**)。`write_3mf` のパス引数は台帳で `text` 宣言なので、探針が作る `"ラベル 31"` が**相対パスとして成立**してしまい、op は素直に cwd(= repo 直下)へ 3MF を書く。気づきにくかった理由が 3 つ重なっていた —— `git ls-files` は非 ASCII を octal 引用するので `grep "ラベル"` が当たらず、tracked なので `git status` にも出ず、番号は種が固定なので**毎回同じ名前を上書き**して増えなかった。直しは op 名の除外表ではなく **`run_chain` の実行中だけ cwd を捨て場へ移す**こと(除外表は「パスを `text` で宣言する op」が増えるたびに伸びる)。門は事故の起きる場所に立てた: `write_3mf` を強制実行して**呼ばれたことを census で確かめ**、捨て場に**実物が落ちたことを確かめ**、その上で repo 直下が 1 つも増えていないことを見る(3 段のうち前 2 段が無いと「汚れない」は空の一致になる)。守りを外して鳴ることも確認済み。
- ★`studio_crash.log`(0 バイト)が tracked だった —— studio.py が**実行時に追記する**ログで、兄弟の `studio_ui_crash.log` は `.gitignore` に在るのにこちらだけ漏れ、backup hook の `auto:` commit で入っていた。ignore に回して index から外した(`open(path, "a")` なので在らなくても動く)。同じ型の兄弟を見る規律がそのまま効いた例。
- ★★**取り込み層(`acquire`)を、自分の表でなく規格の全数を分母にして作り直した**。
  それまでの画素形式の表は手書きで、足りているかを自分の表で数えていた —— **足りない
  ものは原理的に見えない**。EMVA が無償公開している PFNC 2.4 の公表値(285 形式)を
  分母にしたら、その場で **10-bit の Bayer 4 形式**が抜けていた。`PIXEL_BITS` は
  25 → **55 形式**、詰め形式の展開器 `unpack` と `PACKED_FORMATS` **25** を足し、
  運ばないものは理由つきで `NOT_CARRIED` **9** に名指しした(sub-8-bit・符号つき
  `Mono8s`・`Mono32`)。台帳 `examples/data/pfnc_single_plane.json` は**単板 59 形式**で、
  門は「公表された 59 がすべて表か除外理由のどちらかに在る」ことを見る。
  - ★★**画素形式の 32-bit 値は 2 つの量を持つ**。第 2 バイトが**格納**ビット数、名前と
    説明の数字が**有効**ビット数。`Mono12` は有効 12 / 格納 16 なので、16 bit 容器の
    値を 65535 で割ると **(2^16−1)/(2^12−1) = 16.0037 倍**暗くなる —— 16.0 倍ではない
    (整数比ではない)。例外は出ず、絵が暗くなるだけ。`_coerce` は uint8 の詰めバッファを
    拒み、`bit_depth_of` は格納と有効を混ぜない。
  - ★**詰め方は 2 種類ある**。`p` は PFNC §6.3.1 の lsb packed(隙間なしの LSB 先頭、
    `Mono10p` は 4 画素 5 バイトで格納 == 有効)、`Packed` は §6.4.1 の lsb grouped
    (GigE Vision 1.x の綴り)で **10-bit grouped は格納 12 > 有効 10**。展開器は
    往復だけでなく**規約の図の値そのもの**で検査する(§6.4.1 図 6-13 の `AB 3C 12`
    → `0xABC 0x123`)—— 往復は自分の逆写像としか照合しない。
- ★★**カメラの機能名も規格から取る**(GenICam SFNC v2.8、公表 438 機能)。`SFNC_FEATURES`
  **31**(必須 **22** / 任意 9)と `Camera.node_map()` / `features()` / `configure()` /
  `missing_required_features()`。機能名は**規格の名前でベンダの名前ではない**ので、
  **1 本の語彙表で GenTL を出す全ベンダを覆える** —— ベンダ SDK を 1 本足しても覆えるのは
  1 社である。
  - ★`configure()` は**装置が実際に取った値**を読み直して返す。カメラは clamp するので
    (上限 33000 us の機に 100000 を頼めば 33000 になる)、要求値を返すのは小さな嘘に
    なり、そのまま露光の取り違えになる。
  - ★**単位は推測しない**。SFNC §1.2 が `ExposureTime` = us / `AcquisitionFrameRate` = Hz /
    `PayloadSize` = B / `TimestampLatchValue` = ns を決めている。★**`Gain` に単位の規定は
    無い**(`dB` は §1.2 の一覧に載っているだけ)ので、`Frame.gain_db` を
    `gain` + `gain_unit` に直した。規格が言っていない単位を名乗らない。
  - 規格が**必須**と言う機能の不在は**装置についての発見**として見せる(任意の機能の
    不在は黙っていてよい)。実機なしで検査できるよう、模擬ノードマップで全経路を通す。
- ★★**GenTL のプロデューサを規格どおりに見つけて `genicam` を列挙する**。それまで
  `_enumerate("genicam")` は `[]` を返していた —— GenTL を出すベンダは EMVA 会員の申告で
  **39〜53 社**あり、**そこを覆える唯一の経路だけが列挙できない**という穴だった。
  GenTL 1.6 は綴りまで決めている: プロデューサのインストーラが
  **`GENICAM_GENTL{32/64}_PATH`** に自分を登録し、区切りは Windows `;` / UNIX `:`。
  だから**ベンダごとの表は要らない**。`harvesters` 自身はこの変数を読まない(実ソースで
  確認)ので、探すのは呼ぶ側の仕事になる。64-bit を先に見て、重複を除き、順序は保つ。
- ★★**SDK のバッファをそのまま返していたのを直した**(vimba)。`as_numpy_ndarray()` は
  フレームのバッファを指し、vmbpy は取得後にフレームを再キューして**バッファを使い回す**
  ので、複製しないと**次の 1 枚が前の 1 枚を書き換える** —— 例外は出ず、絵だけが静かに
  入れ替わる(連写を保存して初めて気づく)。同じ形を他の backend でも起こさないよう、
  `Camera._raw_grab` の各分岐を **AST で読んで**複製せずに返している backend を門が
  名指しする。複製が要らないもの(毎回確保する `opencv` / `dir` / `callable`)は理由つきの
  免除表に載せ、門は**免除の側も実在を確かめる**。
- ★**取り込み層を、公表 SDK を採点したのと同じ 8 軸で自己採点する**(`COVERAGE_AXES` /
  `axes()`、8/8)。違う物差しで測った数を並べると「SDK より厚い/薄い」が意味を失う。
  そのうえで自己申告にせず、各軸が**どの入口で満たされているか**を実在する名前で名指しし、
  門がその名前を引く —— 改名や削除で主張が赤くなる。
- ★★**webcam の機能名を規格から持つ**(USB Video Class 1.5)。`opencv` backend が開いて
  いるのはまさに UVC の装置なのに、この層は GenICam の語彙しか持っていなかった。
  `UVC_CONTROLS` **49**(Camera Terminal 21 / Processing Unit 19 / Video Streaming 9)、
  非圧縮 **4 形式**の GUID、台帳 `examples/data/uvc_controls.json`。
  - ★★**2 つの規格で露光の単位が違う**。UVC 1.5 の本文は `dwExposureTimeAbsolute` を
    「0: Reserved / 1: 0.0001 sec / … / 100000: 10 sec」と定める = **0.0001 秒(100 us)
    刻み**。SFNC の `ExposureTime` は **us**。同じ `5000` が 5 ms と **0.5 秒**になる ——
    **100 倍**で、例外は出ず絵の明るさだけが変わる。`Mono12` を 65535 で割った 16.0037 倍と
    同じ型の罠なので、換算は表に書き、門が**往復で**確かめる(係数を書き忘れたら落ちる)。
  - ★単位は**本文が言っているものだけ**を運ぶ(露光 0.0001 秒 / 焦点 mm / 絞り f 値×100 /
    パン・チルト秒角)。★**`Gain` は UVC も SFNC も単位を規定していない**ので、どちらの
    側でも `dB` と呼ばない —— 両方の規格が実装依存と認めている量に名前を付けるのは、
    規格に無い断定になる。対応の無い制御は**推測で対応させず拒否する**。
- ★★**公開面が本体から 7 つ遅れていた**。`acquire.__all__` は 16 名だったが、module-level の
  公開名は 23 あり、`SFNC_FEATURES` / `SFNC_REQUIRED` / `NOT_CARRIED` / `GENTL_PATH_VARS` /
  `gentl_producers` / `COVERAGE_AXES` / `axes` が漏れていた。原因は編集側で、パッチの
  `s.replace()` に assert が無く、対象の綴りが無かったため**黙って何もしていなかった**
  (アンカー側には assert があったので「当たった」ように見えていた)。`dir()` は環境で
  変わるので「何を公開したか」の一次情報は `__all__` であり、そこが遅れると**在るのに
  「無い」と言う**状態になる。門は台帳側でなく**本体側から数える** —— module-level の
  公開名を AST で読んで `__all__` と突き合わせ、出さない名前は理由つきの免除表へ。
  空を通さない検査と、1 つ抜いたら落ちる破壊試験を同じ commit に入れた(いま **29 名**)。
- ★**留める門を置けない数字を出荷コードから消した**。8 軸の註が「公表 SDK を 13 件採点した」
  と書いていたが、そのコーパスは**別の木**に在るので、こちらのソースに書いた数は誰も
  検査できない —— 実際 28 件に増えていた。件数を消して「同じ 8 軸で採点している」という
  腐らない事実だけを残し、**別の木の件数が註に書かれていないこと**自体を門にした。
## 0.2.2 — 2026-09-22

- ★**ハエの視葉の後段を 7 op(flyvision 9 → 16 op)**: 眼に届いた明るさから「自分がどう回ったか」までを、**学習を 1 回もせずに**閉じた式で繋ぐ段。`fly_lamina_filter`(順応で明るさを捨て対比にする —— 同じ景色を 10 倍明るくしても**出力は 1 ビットも変わらない**のが Weber の不変性で、機械精度で門にした)/ `fly_onoff_split`(ON = Mi1・Tm3、OFF = Tm1・Tm2。整流を**選べる**ようにしてある —— L1/L2 自体は線形だという記録があるので、ラミナで整流する実装は記録が言っていないことを主張している)/ `fly_t4t5_field`(六角格子の 6 方向すべてで方向選択。Haag ら 2016 の三腕 `(dc+k_E·LP[E])(dc+k_D·D)/(dc+k_S·LP[S])`、τ=250 ms・k=5/5/10 を逐語どおりに実装し、**増強だけ**と**抑制だけ**も同じ op のモードにした。論文の主張「2 つの仕組みは相補的」は**積の恒等式**になる —— どんな刺激でも `比(三腕) = 比(増強) × 比(抑制)` が機械精度で成り立ち、論文の 2 柱刺激では 24.96 / 0.820、4.16 × 7.32 = 30.46)/ `fly_flow_from_directions`(6 方向 → 接平面の 1 本のベクトル)/ `fly_matched_filter`(Krapp & Hengstenberg 1996 の整合フィルタ = 回転 1 rad/s が視野に書く流れ `-a × d`)/ `fly_egomotion_from_flow`(流れ場から回転を**線形最小二乗**で。収束したかと**識別できたか**を分けるため条件数を必ず返す)/ `fly_eye_merge`(複数の格子を 1 つの広い眼に束ねる)。
- ★**conngraph に回路 1 op(27 → 28 op)**: `graph_conductance_states` —— `conn_graph` を**そのまま回路として回す**段階電位ニューロン `τV̇ = −(V−E_rest) + g⁺(E_exc−V) + g⁻(E_inh−V)`(Groschner ら 2022 の「掛け算の正体はコンダクタンス比」、Lappalainen ら 2024 の全脳モデルと同じ形)。**学習も当てはめもしない** —— 重みは配線そのもの。放出を非負に限ることで**状態が必ず反転電位の間に留まる**(凸結合)ことが構造で保証され、入力で実効時定数が `τ/(1+g)` に縮む(liquid time-constant 型の力学がコネクトームから出てくる)。
- ★**PoC `poc_fly_optomotor_steering`**: ジャイロもコンパスも GPS も無い機体が、視葉だけで進路を立て直す(ハエの optomotor 反応)。**複眼が広いことが効く**のを数字で出した —— 同じ +0.5 rad/s を 12 枚の別々の景色で測ると、視野 80° の 1 つの眼は散らばり(標準偏差/平均)1.05 で **12 枚中 4 枚は回転の符号すら間違える**が、250° に束ねた 3 つの眼では 0.44 / 0 枚。縞のドラムでは相関 0.976、自然な 1/f では 0.897 で、必要な較正利得は景色の種類で 3.0 倍ちがう(相関器は速度計ではない)。閉ループ(較正は景色 A、飛ぶのは景色 B)は 舵なし 51° → 視葉 33° → 真値のジャイロ 23°: **反射は絶対方位を知らないので流れをゼロにはできない**。操舵を 6 ニューロン・8 シナプスの回路(`graph_conductance_states`、手配線・学習なし)で書いても同じ 33°。
- ★**公共カメラの向き PoC・実写編 `poc_public_camera_heading_real`**: Fintraffic 天候カメラ 807 局 × 24 h(9/20〜21)で太陽を探し、追えた日没 1 本(E18 Hamina、メタデータの向き UNKNOWN)から yaw 267.9° / pitch −4.6° / roll 0.9° / f 1439 px。独立な検算 = 車線の消失点を同じ姿勢で世界方位にして OSM の路線方位と **2.5°** 差。1 枚抜きで yaw 1.3°・roll 10°・f 2 %(弱い自由度は隠さない)。見た目の門は同じ写真で 22 回「太陽」と言い正確 3・中心ずれ 2・別の物 17。集計 `examples/data/fintraffic_sun_2026_09_20.json` だけを置き、生画像は commit しない。
- ★**geocam に実写が要求した 2 op(9 op に)**: `sun_bloom_fit`(実写の太陽は円盤でなく**ブルーム**で、画像の縁や局名の文字帯で切れる。切れていない縁に Kåsa の円を当てて中心を出す —— 重心は切れた側の反対へ 10 px 以上偏る)/ `camera_orientation_from_sun_candidates`(フレームごとに複数ある明るい塊の候補から、**時刻どおりに動く 1 本**を RANSAC で選び、道路カメラの事前知識 |roll| ≤ 12°・pitch −40〜0°・水平画角 25〜120°で非物理な仮説を捨て、焦点距離も同時に探索する。地平線下の時刻は投票しない)。見た目で太陽を決める `sun_pixel_position` は Fintraffic 天候カメラで 24/24 が誤検出(局名の白文字・標識・白い車)だった —— 固定カメラで太陽の速さで動くのは太陽だけ、という時間の制約で決める。
- ★**公共カメラの向き PoC `poc_public_camera_heading`**(geocam の使いどころ): 真値つき合成カメラで、スカイライン経路(DEM の稜線 vs 抜いた境界)0.11 / 0.06 / 0.06°、太陽経路(6 コマ、朝夕の 2 コマだけでも 0.004°)0.02 / 0.04 / 0.05°、2 経路の一致 0.09°。対照の「道路方向の事前知識」は 7.5°、平地の DEM は ambiguous。yaw を一周させて稜線が境界に噛み合う GIF。実データ(Fintraffic + NLS、Statens vegvesen + Kartverket)は次の段。
- ★**新族 geocam(7 op / 3 カテゴリ、numpy + scipy)—— 位置既知の固定カメラの向き (yaw, pitch, roll) を写真そのものから、学習なしで**(ユーザー提示の gods-eye-view が CCTV の向きを id ハッシュと手校正に頼っている穴を、rad-research の上で埋める): `sun_position`(NOAA の閉形式、屈折込み、春分・夏至の既知値で検証)/ `sun_pixel_position` / `camera_orientation_from_sun`(時刻つき太陽画素 ≥ 2 点 → Wahba 問題の SVD 解、共線・地平線下は拒否)/ `dem_skyline`(DEM の 1 点 × 全方位の地平線仰角、地球の丸みと屈折)/ `skyline_extract`(Lie ら 2005 の動的計画法)/ `render_skyline_view` / `camera_orientation_from_skyline`(格子探索 + Nelder–Mead、**yaw の残差曲線と曖昧さ margin を返す**、平地は ambiguous)。先行 = Lalonde ら IJCV 2010(太陽と空)/ Baatz ら ECCV 2012(スカイライン)。この族は 2 経路を同じカメラで併用して互いに検算できる。描いて → 抜いて → 当てるの往復が 0.1° で閉じる(`tests/test_geocam.py`)。橋は 2 本とも外す(探針は空の写真ではない)。
- ★**枝の縄張り PoC `poc_em_branch_territory`**(3D 距離変換の「向き」op の使いどころ): 真値の枝ラベルつき合成樹状突起(半径の違う 5 枝 + 分断片 + ごみ 6)を `vol_rle_components`(片ごとに持って体積で選ぶ)→ `skeletonize_vol` → `skeleton_branches3d` → `vol_nearest_label`(枝 id を空間の全 voxel へ配るボロノイ分割)で枝の縄張りにすると voxel 一致率 0.978・枝ごとの体積誤差 2.9 % 以内、半径は `vol_nearest_seed_vector` の変位長 + 0.5 で 0.24 voxel 以内(骨格上の距離変換の古典 0.23 と同精度、こちらは表面の全 voxel に付く)。値だけの古典(接合点を球で削って連結成分)は球が小さいと分かれず(0.63〜0.65)大きいと体積を捨てる(0.78、22 % 未割当)。幹は接合点で 3 本の枝 id に分かれる(多数決で対応)。
- **3D 距離変換の「向き」3 op**(外部 AI の指摘 4 件を実コードで検証して採用した 1 件 —— `edt_jfa` / `esdf` / `distance_ridge` は距離の値だけで最近傍インデックスが無かった。「3D skeleton が無い」は 9/16 に 11 op 登録済みで古い情報): `vol_nearest_seed_vector`(最近 seed への変位 (3,D,H,W) = `flow_dense`、Maurer 2003 の厳密 EDT、spacing 対応)、`vol_nearest_label`(零 voxel に最近の非零ラベルを配るボロノイ分割、非整数ラベルは拒否)、`edt_jfa_vector`(GPU JFA が運ぶ最近 seed 座標をそのまま、scipy 経路と厳密一致)。例 `examples_3d/nearest_seed_partition.py`(円柱の半径・球の分割面・異方 spacing の入れ替わり、閉形式)。骨格からの半径・膜までの肉厚・EM 分割片の縄張りに使う(コネクトーム基盤)。
- ★**文献層 `docs/literature/`(RAG を「op を有効に使う土台」に)**: 外部の文献コーパス 3 本(メカ設計 2,240 / メカトロ部品 2,400 / 製造工程 2,400、OpenAlex メタデータ、raptor の corpus2skill で 64 クラスタずつ)をクラスタごとに要約し、**各クラスタで使う op**(人が書いたテーマ → op の対応表、op 名は生成時に出荷ノートと突き合わせ)と代表論文の題名・年・DOI を付けた。抄録は写さない。語の一致(BM25)で op を引く案は一般語で無関係の op が並んだので捨てた。生成器 `tools/gen_literature_notes.py`(コーパスは repo の外なので CHAIN から除外)、門 `tests/test_literature_notes.py`、AI_RAG_GUIDE 6 言語に Tier 3、スキル 2 本に節を追加。同じ場所に**既存 OSS の地図** `docs/literature/OSS_LANDSCAPE.md`(ユーザー「既存の OSS も探って」、85 本を GitHub / GitLab API・公式サイトで検証、ライセンス・最終 push・分野ごとの Fullseye との繋ぎ方 = 形式・subprocess・optional import のみ、`tools/gen_oss_landscape.py` で JSON から描く)。空白として確認: 保守された Python の SPC、面粗さパラメータ、溶接ビード検査、層カメラ印刷検査、permissive な Python DIC / 構造化光。
- ★**MICrONS の脳の波 PoC `poc_microns_brain_wave`**(マウス視覚野 1 mm³、Ding ら 2025 の公開表 12,894 体 × 120 コマ + 1.69 M 対、生データは commit しない): 実測の応答を `points_activity_video` で 1 mm³ の波として回し、like-to-like を再現(Connected 0.071 > ADP 0.045 > Same 0.025、軸索ごとの置換帰無で 15 SD)、配線は近接以上を足す(相手の平均との相関: 結合 0.24 > 触れている 0.18 > 同領域 0.12、対で 73 %)、conngraph の reservoir に実測を流した波は次数保存シャッフル 20 本の全部より高い(0.085 vs 0.048 ± 0.002)が正直に薄い(post 1 体に入力 1.8 本、広がりは対照と同じ)。reservoir は 1 段 1 ステップなので post は 1 コマずらして比べる(族ガイドに罠として記録)。
- ★**3D プリンタのデータを扱う族 `printpath`**(11 op / 4 カテゴリ、numpy + 標準ライブラリ、新語なし): `gcode_read`(G0/G1 を線分の表に、G90/G91・M82/M83・G92・G20/G21、層は `;LAYER:` か Z の増加、円弧は拒む)/ `gcode_write` / `gcode_extrusion_volume` / `gcode_time_estimate` / `gcode_layer_image`(期待の層ラスタ)、`mesh_slice_contours`(法線で向きを付けた輪郭)/ `mesh_slice_stack`(nonzero winding の層マスク)/ `contours_to_gcode`(最小のスライサ)、`read_3mf` / `write_3mf`、`print_layer_defect_map`(観測と期待の符号つき差)。PoC `poc_print_layer_inspection`: 層の面積と押し出し量が閉形式と一致、注入した欠陥 12 か所を許容 3 px で再現率 0.96・偽陽性 0(カメラ 0.2 mm ずれで 0.90)。
- ★**動きの量子化 PoC `poc_connectome_motor_bottleneck`** + conngraph に「層を通す・次元を数える」4 op(`graph_layer_propagate`(層 0 の刺激を前向きに一段ずつ、linear / tanh / kWTA)、`graph_block_shuffle`(受け手の入力重みを保って送り手だけ混ぜる対照)、`states_participation_ratio`(PR = (Σλ)² / Σλ²)、`states_layer_dimension`(層ごとの表))。MaleCNS の 脳 → DN → 腹髄 → MN(4,022 体)で実効次元が 282 > 61 > 8.7 > 2.4 と落ち、層の大きさのせいでなく、腹髄 → 筋は配線の特異性(対照 22)、首は収束そのもの(対照と同じ)。向きだけの次元でも 25 vs 54。同じ数式で G1 の RL 歩行 2.4〜4.1・ダンス 9・格闘 12・evis の筋 6〜9。
- ★**生きている組織の 3D+t を古典手法だけで短い 3D 動画像にする族 `live4d`**(14 op / 5 カテゴリ、numpy + scipy のみ、新語は `volseq` = 体積の時系列 (T, Z, Y, X) の 1 つ): `volseq_synth_beating` / `volseq_synth_dividing`(真値つきの合成系列)、`volseq_mip_video` / `volseq_cut_video`(videocube への橋)、`vol_flow_3d`(3 次元 Lucas–Kanade、torch 版 `scene_flow_lk` の numpy 対応物)/ `volseq_speed` / `volseq_pathline_render` / `volseq_pathline_orbit`(粒子の軌跡を時刻の色で)、`video_interpolate_flow` / `volseq_interpolate_flow`(前後の流れで中間フレーム、遮蔽は往復の一致)/ `volseq_magnify_motion`(Eulerian 線形拡大の 3 次元版)、`volseq_render_orbit`(時間を進めながら回す)/ `focus_sweep_height_video` / `focus_sweep_surface_video`(焦点掃引の時系列から高さ場)。`vol_render_transfer` は RGB の色立方体と `static_color` を受けるようになった。PoC `poc_live4d`: 増幅の倍率・流れの速さ・補間の誤差・高さの誤差を全部真値と比べ、補間が線形ブレンドに勝つ領域(1 コマの動き > 約 0.8 σ)と負ける領域を正直に図にした。fuzz に `volseq` の述語と種。
- ★**動画を空間 × 時間の立方体として見る族 `videocube`**(6 op / 4 カテゴリ、numpy + scipy のみ、新語なし、Video Summagator(CHI 2012)の再実装): `video_spacetime_cube`(motion / dark / bright / intensity)、`vol_render_transfer`(任意視点の前から後ろへの α 合成、軌跡は時刻の色、背景は最長辺を貫く合計の不透明度で薄く)、`video_cube_cut`(x–t スリットスキャン / y–t / x–y)、`video_cube_orbit`(回す `rgbvideo`)、`video_summary_keyframes`、**`video_write_gif`**(全フレームを保存する GIF の出口、使い回し用)。Studio: Tools ▸ Video cube(ドラッグで回転、断面のスライダ、断面をクリックでそのフレームへ、.npy / GIF / 動画 / .hdf を開く、Save GIF)。PoC `poc_video_cube`: 合成の監視クリップで出現時刻・速度が真値と一致、ハエの脳の EM 断面(CREMI)も同じ op で立方体に。fuzz に `rgbvideo` の種。
- ★**EM 連結体校正のセカンドオピニオンの族 `emproof`**(7 op / 4 カテゴリ、numpy + scipy のみ、新語なし): 自動分割が残す融合と分断を学習なしで数える。`seg_membrane_response`(Hessian の固有値で暗い線)、`seg_membrane_chord_score`(内部を横切る膜の弦 = 融合の疑い、穴を持つ輪は除く)、`seg_boundary_membrane_gap`(膜の無い境界 = 分断の疑い)、`seg_inject_merge` / `seg_inject_split` / `seg_label_changes`(評価用の人工誤りと答え合わせ)、`holdout_threshold`(閾値は訓練側で選び評価は別の側で)。PoC `poc_em_second_opinion`(CREMI sample A、生データは commit しない): 分断 AUC 1.00、融合 0.83(面積で揃えた負例、乱数 0.53・面積だけ 0.70)。族ガイド `docs/ops/emproof/guides/emproof.md`。
- **fuzz の分類 15 件を修正**(2026-09-20 の chain_fuzz --cover-all): sort `table` の行リストを spec dict の席で受ける optscene 17 op と `from_xld` を op 名入り ValueError で止める、非有限が契約の 6 op(処方 `object_mm = inf` / 未確定画素 / 点不足 / 峰の立たない窓)を `NONFINITE_BY_CONTRACT` に理由つきで、`peak_subbin` の out を `signal`、`register_light` を `text`。堅牢性台帳 28 本目(`table-sort-mixes-rows-and-spec-dicts`)。
- ★**結合グラフ(connectome)解析の族 `conngraph`**(20 op / 4 カテゴリ、numpy のみ): 新しい型語彙 `conn_graph`(n×n の重みつき有向隣接行列、NaN 禁止)と `synapse_table`((m, 3) の pre/post/count)。シナプス表 → 隣接行列、次数保存シャッフル(帰無モデル)、次数表・クラスタ係数・媒介中心性(Brandes)・Laplacian スペクトル・スペクトル半径・弱連結成分・有向モジュラリティ・rich club・3 点モチーフ、reservoir 計算(スペクトル半径の調整・状態列・静的入力の一括符号化・リッジ読み出し)、Studio で見られる出口(スペクトル配置 → `points`、辺の線分 → `table`、隣接行列 → `image2d`)。リング・スター・完全グラフ・2 クリークの厳密な真値で門を固定(`tests/test_conngraph.py`)。ガイド `docs/ops/conngraph/guides/conngraph.md`。
- ★**conngraph に activity カテゴリ(3 op)と `reservoir_states(W_in=...)`**: 決まったノード群に刺激を入れる明示の入力行列、各ノードが初めて点いたステップ `graph_activation_latency`、刺激の重心からの活動の平均距離 / 点いた割合 / 刺激側の割合の時系列 `graph_activity_spread`、座標に活動を載せて回す色動画 `points_activity_video`(新語 `rgbvideo` = (F, H, W, 3)、既存の灰色 `video` と分ける理由は台帳)。尺度は 3 op とも全体で 1 つ。有向の鎖の真値で門。
- ★**Studio: Tools ▸ Compound eye → brain**(新モジュール `eyebrain`): 右眼の六角柱(MaleCNS の `assignedOlHex`)ごとの視葉ニューロン + 中枢のハブの部分グラフに、マウスが指す個眼の柱を刺激して応答の波を 3-D ビューア(ドラッグで視点)に流す。Studio の画像を `fly_hex_resample` で眼に通すモード、次数保存 shuffle との切替。尺度 = 刺激を除いた応答の最大、刺激ノードは黄。キャッシュが無ければ合成の代替で開く。
- **PoC `poc_eye_to_brain`**: 個眼 1 つ分の刺激を眼の一行に沿って動かすと応答が視葉の中を同じ向きに動く(柱座標と応答重心の相関: コネクトーム −0.92 / shuffle +0.01 = 網膜部位対応は配線にある)、縦縞の像を眼に通すと応答が縞を追う(背側 | 側面)。展示館の生物ウィングに登録。
- **PoC `poc_malecns_activity_wave`**: MaleCNS(手元の feather、repo には集計と図だけ)の soma 座標を持つ上位 3,000 体の部分グラフに右視葉の刺激を入れ、脳と VNC の立体の上で活動が伝わる様子を回転する GIF に(隣に次数保存 shuffle)。実測: コネクトームでは視葉 → 中枢 → 下行と順に進み平均距離 88 → 230 µm を 17 步(36 步では VNC に届かない)、shuffle は 3 步で 300 µm に散り遠い 1/4 のノードの 93 % が点く —— 読み出し精度では見えなかった「配線の空間構造」が動きで見える。データが無ければ距離依存の合成の代替で同じ経路。
- **PoC `poc_larval_connectome_reservoir`**: 幼虫コネクトーム(Winding 2023、実行時取得・手元キャッシュ、repo には集計と図だけ)を固定の reservoir にして MNIST の部分集合を ridge で読み出し、次数保存 shuffle / 同密度乱数 / ガウス乱数 / reservoir 無しと比べる。実測: 91.9 / 91.6 / 91.9 / 91.5 / 77.6 % —— 配線固有の効果は無い(先行研究に無かった対照)。展示館の医用・生物ウィングに登録。
- ★**段の正規化は 1 本**(GenSpark 第 53 報 N179 / N181、設計パターン提案 ②): 同じ段 `{"op": "otsu"}` が `run_pipeline` と `FullseyeEngine` では走るのに、`diagnose_stages` は「unknown operator {'op': 'otsu'}」、`fullseye.Pipeline` は `unhashable type: 'dict'` だった。op 名の取り出しを `engine.stage_name` の 1 本にし、4 つの入口が同じ段を同じ名前に読む(門で固定)。`diagnose_stages` は壊れた段を例外でなく error 行に、`Pipeline` は JSON 由来の list 段と `{"op": name, **kwargs}` を受ける。
- ★**MCP カタログの facade 層は関数だけ**(第 41 報 N141): 「callable なら op」でクラス 41 個(`Image` / `Pipeline` / `MissingBackendError` / `TcpChannel` …)が `fullseye_search_ops` に op として出ていた。クラスとモジュールを除く(facade 1,069 → 1,028、実関数は 1 本も減らない)。「facade 表に無い 474 件」は HALCON 対応表との比較で、残る 460 件は `import fullseye` で呼べる実関数(設計のまま)。
- **台帳の取りこぼしを数える**(第 44 報 N158): `fallback_overflow()` が環状バッファ(256 件)から捨てた件数を返し、`sum(fallback_counts().values()) == len(fallbacks()) + fallback_overflow()` が恒等式。
- **`fullseye-studio --help` / `--version`**(第 43 報 N154): Qt を起こさず答える(以前は表示の無い Linux で SIGABRT)。表示が無ければ「set QT_QPA_PLATFORM=offscreen」の 1 文で rc 2。
- **facade の名前空間**(第 50 報 N175 / N176): `fullseye.os` / `sys` / `warnings` / `annotations` を消した。
- ★**`strict_mode()` は全経路で止める**(第 55 報 N199): 入力型の門と非有限出力の門が `on_error` しか見ておらず、`with strict_mode(): apply(gray, "access_channel")` が台帳に記録して素通りしていた。strict は `on_error=None` のとき `"raise"` と同じ(明示の `on_error` は文脈より強い)。
- **`op_run` の案内**(第 55 報 N200): `op_run(img, name)` は引数順を、台帳に無い registry op は `fullseye.apply(img, name)` を言う。
- **`python -m fullseye`**(第 42・55 報 N150): CLI と同じ入口。
- **`fullseye index` の差の説明**(第 32・55 報 N115 / N198): 出力に同梱索引との差(欠けた op と要る backend、pip の行)を添え、wheel の中(site-packages)には書かない(`docs/` の無い場所では cwd)。
- `fullseye.Pipeline` の 3 要素タプルは `run_pipeline` / `FullseyeEngine` を案内(第 55 報 N201)。
- **`Image` の器を剥がす**(第 49・54 報 N171 / N188): `apply` / `run_pipeline` / `to_json` に `fullseye.Image` を渡すと「scalar Image」で止まっていた → `.array` に剥がして走る。
- **台帳 op の入力不足は 1 文**(第 34 報 N122): `op_run("blend_mode", rgb)` の生の TypeError → 「missing input(s) top (rgb) — this op takes base, top」。
- **`fullseye algo run` は `--seq` 無しを拒む**(第 53 報 N187、以前は空列をソートして `[]` で rc 0)。
- **`op_find` の `doc` をノートで埋める**(第 33・48・53 報 N119 / N162 / N178): registry の docstring が無い op(931 中 509)はノートの「使い方」の最初の散文 1 行。各ヒットに `match`(exact / name / stem / doc)を付け、「op が在るか」を問うときは doc を除けるようにした(PoC 3 本の穴の検査がそれで落ちた)。
- `FullseyeGraph.add(inputs="$in")` を既定に(第 48・53 報 N167 / N180)、`attempt_all` の docstring(N184)、`bench` の help に必要メモリの目安(N165)。非再現: N183 `blend_mode` の検証順(型 → 形 → モード、docstring どおり)、N152 の非推奨警告(0 件)。
- **文書の不備**(2026-09-20、利用者の指摘): `docs/OPERATORS.md` が 885 op / 47 分類の古い表のままだった —— 生成器 `catalog.py` が `tools/` の外にあり `tools/regen_all.py` の鎖に無かった。鎖に入れて再生成(931 op / 48 分類、OpenCV / scikit-image / MATLAB の対応表と被覆率)。INSTALL / GETTING_STARTED の 6 言語にあった「約 885 オペレータ」は数を消して「全 op が見え、optional backend の要る op は呼ぶと不足の extra を言う」に。`docs/INTEGRATION.md` の 1,942 / 1,049 を索引の実数に揃え、門 `tests/test_docs_counts_2026_09_20.py` で固定(OPERATORS.md の門は同梱索引と比べる —— 生きた registry と比べた最初の版は torch の無い CI で赤になった)。概要記事と 0.2.1 の要旨にあった「報告 29 / 36 通」は受け取った実数 54 通(指摘 N1〜N197)に訂正。

## 0.2.1 — 2026-09-20

**要旨**: 第三者 AI(GenSpark)に 0.2.0 を core / all の 2 環境で使い込ませ、54 通の報告(指摘 197 件、N1〜N197)を
**1 件ずつ master で再現**してから直した回。新しい op は無い。直したのは「黙って別物を返す」「失敗を捨てる」
「案内文が別の場所を指す」の 3 種で、全部にテスト・走る example(`examples/genspark_external_review.py`
第 1〜10 節)・堅牢性ノート(`docs/hardening/`、#9〜#22 の 14 本)が付く。設計として変えなかった点(既定の
`on_error="fallback"`、警告は op ごとに 1 度、ノブ a/b は [0,1]、整数 dtype の変換規則 …)はノートの表に
理由つきで残した。GenSpark 自身が撤回した指摘(N55 / N57 / N60 / N80 / N88 / N99 …)も同じ表にある。
型付き契約の語彙(sort 名)は変えていないので patch 版。

- ★**「無い」と「入っていない」を分ける**: optional backend が入っていない op は `MissingBackendError`
  (`KeyError` の派生)が module・不足依存・`pip install "fullseye[<extra>]"` を言う。本当に無い名前は
  `fullseye has` と `op_find` を案内。台帳 op の名前を `apply` に渡すと `op_run` を案内(索引が tier を知っている)。
  `find_op` は空・空白の名前を「無い」にし(以前は `""` が halcon 別名の空に一致して `lowpass` が走った)、
  大小文字とハイフン違いは 1 度だけ引き直す。
- ★**変換の無い入力は方針に依らず止める**: 文字列・object・複素配列、素の str / dict / スカラー
  (以前は既定の fallback で `apply("abc", "gaussian") == "abc"`)は TypeError。float16 / float32 は float64 に
  無損失昇格(以前は scipy が float16 を拒んで入力のコピーが返っていた)。0 要素の入力は入口で 1 文
  (以前は 271 op が scipy / numpy の生の文)。極小画像で op の中から出る例外には op 名と形を注記。
  非有限の出力は台帳に `non_finite_output` を記録し `raise` では止める。
- ★**画像 I/O**: `write_image` が cv2 の失敗(False)を捨てて無言だった(ppm・親ディレクトリ不在・書けない拡張子)
  → `imgio.save` に委譲し、書く前に 1 文で止める。`read_image` は無い / ディレクトリ / 読めないを別の例外で言う。
  `uint16` は 16 bit のまま書き(以前は 8 bit に潰した)、float は既定 8 bit と文書化して `depth=16` / `"float"`
  が無損失、`.pfm` の既定は float(以前は 0..255 を float 形式に書いて往復が合わなかった)、8 bit の量子化は
  四捨五入(往復誤差 1/255 → 1/510)。`colorize_labels` は float 画像を全 0 のラベルにせず ValueError。
- ★**台帳(opassist)の引き方は fail-closed**: `op_producers` / `op_consumers` は未知の型と op 名を
  ValueError(`op_sorts()` が型名の一覧)、`op_presets` は未知の op を ValueError。`op_run` は種を作れない型に
  None を渡さず「pass the input explicitly」、自動の数値サンプルが合わない引数はそう言う。`write_wav(path, x)`
  の `path` を台帳でデータ扱いしない(以前は配列をファイル名にして stdlib の `Wave_write` が「Exception ignored」を吐いた)。
- **`list_ops()` の行が増えた**: `knobs`(a / b の効き方、実測 461 op、未計測は None。正本 `docs/op_knob.json`
  を `fullseye/data/op_knob.json` として同梱)、`native_guard`(退化入力でネイティブ側が落ちる 4 op の入口の
  関門の理由)、`halcon_peers`(同じ HALCON 別名を名乗る他の op。解決規則は完全一致 → 明示表で、登録順では
  決まらないことを門で固定)。`sort` / `search` は大小とアクセントを畳み、未知の `sort` は ValueError。
  `op_names(include_nary=True)` で n-ary 17 本を含む一覧(既定は不変)。`knob_summary(name)` を公開。
- **run_pipeline / engine**: 段の書き方 5 形(`"a,b"` / 名前 / タプル / `(name, {"a": ..})` / dict)が同じ結果で、
  外した形は原因を指す TypeError。`FullseyeEngine.load` / `from_dict` / `from_ops` はインスタンスに対して呼ぶと
  そのインスタンスに読み込む(以前は新しいエンジンが返って捨てられ、空エンジンが入力をそのまま返した)。
  `from_ops` はリストも受け、`from_dict({"stages": None})` は ValueError、`upto` の範囲外は ValueError、
  `to_python` の先頭に coding 行と `--ops` 文字列。
- **CLI**: `--version`、help の例文が呼ばれ方(`fullseye` / `py -3.11 imgevolve.py`)に追従、`parity` の argv
  衝突、`samples` の action 省略、`coverage` は同梱しないデータを 1 文で案内、`apply --input2` で n-ary を
  2 入力で、`index` の内訳を registry / nary / ledger / color の順で名前つきに、`_prog()` は Windows 形の
  パスを Linux でも切る(CI が赤になった 1 件)。
- **Studio**: F5 / Ctrl+R は未適用の編集を先に適用してから実行、1 op 実行が fallback したらタイトルに FALLBACK。
- **GPU / 高速路**: GPU の無い環境の `device="cuda"` は「device='cuda' requested but CUDA is not available here」
  を台帳に残して CPU で続ける(`raise` では止まる。以前は torch の生文)。`fullseye accel` の判定語は
  `match(<0.005)` / `close(<0.05)` / `differ` と閾値つき(以前は 0.0002 の差にも "exact")。
- **pose / 3-D**: `pose_to_hom_mat3d` 系の helper が 6/7 ベクトル・3×3・4×4 を受ける(自分の出力を自分に戻せなかった)。
- **文書**: README 冒頭の op 数を索引の実数(1,996 = 931 単入力 + 17 n-ary + 1,048 台帳)に揃え、門で固定。
  `torch_lazy` の ImportError は「installed but importing it failed: …」か「not installed」を添える。
  概要記事 ja/en に 2026-09-20 の節。
- **分かっているが 0.2.1 では直していない**(`docs/KNOWN_ISSUES.md` / 堅牢性ノートの表): OP_NOTES の `dim` が
  docs の族名(次元ではない)、台帳の引数 `doc` が 83 % 空、`run_pipeline` の先頭段だけ n-ary を受ける案、
  read_* の例外の流儀統一、符号付き整数の image を方針に依らず拒否する案、`fullseye mcp` サブコマンド、
  `engine.diagnose_stages` と `Pipeline` が dict の段を op 名扱いする件(段の正規化を 1 本にする、0.2.2 の先頭)、
  MCP カタログの facade ソースに facade 表に無い名前が混ざる件、`docs/OPERATORS.md` の古い件数。

## 0.2.0 — 2026-09-15

**要旨**: (1) C ABI に汎用入口 **`fs_apply`** —— op 名 + JSON で **2-D レジストリの全 op**(単入力の
901 = 索引の 2-D 918 − n-ary 17)を呼べ、契約の 5 op は Rust ネイティブ、それ以外は埋め込み
CPython(`fullseye.abi_bridge`、wheel に同梱 = `tests/test_abi_wheel.py`)が走らせる(台帳 op
1,024 と n-ary 17 は image / region のハンドル 1 つで運べないので理由つきで拒む、次段)。
(2) **MCP サーバが wheel から動く**(索引とノートの frontmatter を package data に)。
(3) 機械可読索引 `docs/OP_INDEX.json` が型付き台帳 33 族を数え **918 → 1,942 op**。
(4) optics に**瞳形状 PSF 3 op**(124 → 127)。minor を上げたのは、機械可読索引が運ぶ型付き
契約の語彙(sort 名)が 19 → 92 語に変わったため —— `CONTRIBUTING.md` "Versioning" の
「typed registry contract(sort names …)が変わったら 0.2.0」に当たる。既存 op の既定の
振る舞い(画素)は変えていない。version DOI は Release 公開後に Zenodo が発行する
(`CITATION.cff` の `doi:` は concept DOI のまま)。

- **統合(3 本の枝を 1 本に)**: `abi/generic-apply`(汎用 `fs_apply`)・`release/0.1.12-mcp-wheel`
  (索引の台帳 33 族 + MCP の package data。枝名の 0.1.12 は出さず、この 0.2.0 に畳んだ)・
  `genshiken/cuttlefish-w-pupil`(optics の瞳形状 PSF
  3 op)を 1 本に畳んだ。生成物は `tools/regen_all.py` で作り直した実数: 機械可読索引
  `docs/OP_INDEX.json` **1,942 op**(1,939 + コウイカの 3)、optics 台帳 **127 op**(124 + 3)、
  op ノート **1,946 枚**(1,943 + 3)。公開文書の件数(README / `docs/INTEGRATION.md` /
  `docs/MCP.md` / `docs/AI_RAG_GUIDE*.md`)はこの実数に揃えた。

- ★**C ABI に汎用入口 `fs_apply` を追加**(`fullseye_abi.h` / `rust/fullseye_core`)。op 名 + JSON
  パラメータで**全 op** を呼べる。契約の 5 op は Rust のネイティブ経路、それ以外は cargo feature
  `embed`(既定 off)で埋め込んだ CPython が `fullseye/abi_bridge.py` 経由でレジストリの op を走らせる。
  どの経路で走ったかは `fs_apply_info_t.route` に必ず出る(`route_pref` で強制でき、1 と 2 の
  突き合わせが差分の門 = `tests/test_abi_apply.py`)。検証は MCP の検証器 1 か所(fail-closed)。
  状態コード 10〜13(`FS_E_NO_PYTHON` / `FS_E_UNKNOWN_OP` / `FS_E_BAD_PARAMS` / `FS_E_PY_EXCEPTION`)と
  `fs_python_init` / `fs_python_available` / `fs_catalog_json` を追加。既存の 25 関数と 0〜9 は不変。
  ついでに見つけた食い違い: Rust 側の `FS_E_UNSUPPORTED` が **4**(ヘッダでは `FS_E_RANGE` の番号)
  だった —— 番号の機械照合をテストにした。Python の同梱はまだ(python311.dll は OS の探索頼み)。

- ★**MCP サーバが wheel から動く**(`pip install fullseye` → `claude mcp add fullseye -- py -3.11 -m fullseye.mcp`)。
  0.1.11 は `fullseye/mcp/catalog.py` が索引 `docs/OP_INDEX.json`・知識層 `docs/ops/**/*.md`
  (frontmatter)・掃引図 `docs/ops/_fig/` をリポジトリ相対(`ROOT = パッケージの親`)で
  読んでいて、checkout のテスト 28 件は全部緑のまま、wheel からは `CatalogError` で止まった
  (門が事故の起きない場所にだけ立っていた)。直し:
  - `tools/gen_mcp_data.py`(`regen_all` の CHAIN に追加)が **索引の複製**
    `fullseye/data/OP_INDEX.json`(381 KB)と **ノートの frontmatter だけ**
    `fullseye/data/OP_NOTES.json`(417 KB、MCP が読む 6 項目 op / dim / category / in /
    out / halcon + 相対パス。本文 140 MB は入れない)を書き、`pyproject.toml` の package-data
    で wheel に入る(計 0.8 MB。wheel は 60 MB のまま上限 70 MB 内)。
  - 読む順は 索引 = パッケージ内(`importlib.resources`)→ リポジトリ `docs/` →
    **無ければ `CatalogError`**、ノート = リポジトリ `docs/ops`(正本、本文つき)→
    パッケージ内 frontmatter → `CatalogError`。**黙って空の層で動かない**(索引 0 件・
    ノート 0 枚も拒否)。どこから読んだかは `Catalog.index_source` / `notes_source` と
    `fullseye_catalog_coverage` の返り値に出る。
  - wheel ではノート本文の代わりに同梱の Studio help HTML(2-D は `op_help/<op>.html`、
    台帳族は `op_help/<dim>/<op>.html`)を返し、`note_body_unavailable` にそう書く。図は
    同梱の「入力 → 出力」1 枚(`op_help/fig/`)に落ち、`source` を付ける。
  - 門 `tests/test_mcp_wheel.py`(**`FULLSEYE_WHEEL_GATE=1` で opt-in**、重い): wheel を
    建てて別 venv に wheel + numpy/scipy だけ入れ、**リポジトリの外の cwd** から実 stdio で
    initialize → tools/list → 検索(2-D の `gauss` と台帳の `abcd_matrix`)→ 引き当て →
    被覆 を往復し、索引 1,939 / ノート 1,939 を checkout の正本と件数ごと突き合わせる。
    先に「venv から docs/ が見えない」ことを壊して確かめる(見えていたら checkout を測って
    いる)。CI は core-minimal ジョブが建てた wheel と `.wheelenv` を `FULLSEYE_WHEEL_PYTHON`
    で使い回す(建て直さない)。手元の実測: 3 passed / 44 s、venv の起動ログ
    `ready: 2387 names, 92 sorts`、`index_source=package:…/fullseye/data/OP_INDEX.json`。
  - checkout 側にも門を足した: 複製 = 正本(件数ごと)/ 索引もノートも無ければ拒否 /
    本文不在時の HTML 代替と在り処の明示(`tests/test_mcp_server.py`、28 → 32 件)。

- ★**機械可読索引 `docs/OP_INDEX.json` が型付き台帳 33 族を数えるようになった**
  (918 → **1,939 op**、+1,021)。0.1.11 まで索引は `ops.REGISTRY` + n-ary だけで、
  `fullseye.op_find` / `fullseye.ledger` から届く台帳 op —— optics 124 / 3d 356 /
  annotate 51 / reprconv 41 / oned 37 / gfx2d 32 / math 27 / piv 26 / imgmetrics 24 /
  acoustics 20 / dem 19 / quat 19 / photon 17 / tomography 17 / lightfield 17 /
  videostream 16 / imgforensics 16 / shapestat 16 / measure1d 14 / astrostack 14 /
  shape2d 13 / specular 13 / profile 12 / colortransport 11 / volcolor 11 / blob 10 /
  motionmag 9 / interferometry 9 / rangedoppler 8 / flyvision 8 / roughness 6 /
  cadmap 4 / spc 4 —— が **1 つも載っていなかった**。索引の鮮度の門は「レジストリと
  一致」を見ていたので、この欠落に構造的に盲目だった(登録済みを数える門は未登録に
  盲目、の再演)。生成器(`imgevolve.py index`)は族の一覧を `opassist._LEDGERS`
  (= `op_find` / `ledger` が引く集合)から取り、行に `tier: "ledger"` / `ledger`
  (台帳モジュール)/ `dim`(ノートの置き場)/ `in_sorts`(宣言入力の全部)を付ける。
  同名は 2-D レジストリ → 先に来た族の順で 1 行(`ops1d` 2 件・`ops3d` 1 件・
  `gaussians_to_voxel` の 1 件が畳まれる = 1,025 − 4)。sort の語彙は台帳の型語
  (`table` / `pairs` / `image2d` …)がそのまま 19 → 92 語に増える。
  門は**台帳の側から**数える形を足した(`test_the_machine_readable_index_counts_every_ledger_family`:
  族ごとに索引へ入っていること、`dim` のディレクトリが実在すること)。索引の全 op に
  ノートがあること(`test_every_op_in_the_machine_index_has_a_note`)は 1,939 / 1,939 で緑。
  MCP の検索は同じ索引を読むので、`fullseye_search_ops("abcd_matrix")` が索引の層から
  出るようになった。順位の同点処理は「層の数」から「索引に載る / ノートがある / 呼べる」の
  3 性質に変えた —— 台帳 op は facade にも出るので層を数えると呼べる性質が 2 重に数えられ、
  "gauss" で `gaussian_beam` が `gaussian` を追い越した(実 stdio 往復の検査で発覚)。
  公開文書の「918 op」は 1,939 に直した(README / docs/INTEGRATION.md / docs/MCP.md)。
  `docs/README*.md` の `2d | 918` は 2-D ノートの枚数で、そのまま正しい。

- **Python(`ctypes`)の呼び出し見本**を C ABI の例に追加(`rust/fullseye_core/examples/python_ctypes.py`、
  標準ライブラリだけで動く)。README は前から「C / C# / Lua / Python で同一出力」と書いていたのに
  Python の見本はテストの中にしか無かった。4 言語とも同じ 5 行を印字することを実走で確認。
- 例の README の表が MSVC の注記で途中で切れて C# / Lua の行が表の外に落ちていたのを直し、
  C / C++ と Python の建て方・走らせ方の節を足した。Lua の見本の冒頭にあった「手元に LuaJIT が
  無いため未実行」は README の「実行して確認済み」と矛盾していた(古い方が残っていた)ので、
  再実行して直した。
- **Zenodo の DOI を記録**: 0.1.11 の Release 公開で version DOI 10.5281/zenodo.22761196 と
  concept DOI 10.5281/zenodo.22761195 が発行された(公開から約 30 秒)。`CITATION.cff` に
  `doi:` と `identifiers:` を、README の「未取得」を実際の DOI に置き換えた。

## 0.1.11 — 2026-09-15

**図注の層に「置き場所」と「表」と「反転色」を足した回**(著者の要望、2026-09-08)。
op 46 -> 51。既定の振る舞いは 1 画素も変えていない(足したつまみは全部 opt-in で、
既定値のときは従来の経路をそのまま通る)。

- ★**反転色で描く 3 op**(`annotate_invert` / `annotate_invert_path` /
  `annotate_invert_visibility`)。地が明るいか暗いか分からない画像に、色を決めずに
  線と領域を重ねる古典手。`draw="fill"` / `"margin"` は HALCON の `set_draw` と同じ語。
  **弱点は 1 つだけで、しかも致命的**なので測ってから描く: 8bit グレーで補色との
  コントラスト比が 1.5 を割るのは `v ∈ [113, 142]` の 30/256 階調(全体の 11.7 %)、
  `v=128` では比 **1.014** —— 比 1.0 が「同じ色」なので実質不可視。既定は警告、
  `on_invisible="raise"` で fail-closed、逃げ道 `mode="contrast"`(画素ごとに白か黒へ
  倒す)は**どんな地でもコントラスト比 4.58 以上**(連続の下界 `1.05/√0.0525`、
  8bit 格子の実測最小は v=117 の 4.61)。
  ★見え方は「反転色」ではなく**実際に置かれた色**で測る —— `alpha` を落とすと
  答えが変わるので、理想の色で測ると黒地の `alpha=0.5` を「見えない」と誤判定する。
- ★**表を描く 2 op**(`annotate_table` / `annotate_table_layout`)。タブ区切りの
  文字列をそのまま表にする。桁幅は**指定サイズの実フォントで 1 セルずつ測った最大**
  (文字数で数えると和文 1 字と英数 1 字が同じ扱いになり、和英混在で必ず崩れる)。
  桁間の既定は行高 ×0.6 なので `font_size` を 2 倍にすると桁間も 2.00 倍。
  数に見える桁だけ自動で右そろえ、板は既定で半透明(`box_alpha=0.72`)、
  `header=True` で見出しを太字にして罫を 1 本。**行で桁数がそろっていなければ例外**
  (黙って埋めると数字が隣の見出しの下に並ぶ)。
- ★**経路に沿う文字に置き場所のつまみ**(`annotate_text_path` / `_layout`):
  `anchor="start"/"center"/"end"`、経路に垂直な `offset`、`
` による改行、
  `upright=True` の**縦書き**(経路が主に縦向きのとき送りを字幅でなく字高にする)。
  行送りは「**進行方向の右**」の 1 規則だけで決まるので、横書きは下へ、縦書きは
  左へと、どちらも組版どおりになる。縦書きで**やらないこと**(句読点の右上寄せ・
  小書き仮名・縦中横)は docstring に明記した。
  返りに `span`(最後の字の後ろの送りを含まない実占有幅)を足した。`used` は従来の
  意味(送りの合計)のまま。
- ★**合成 Bold / Italic**(`measure_text` / `text_box` / `annotate_text_path` /
  `annotate_table` の `bold` / `italic`)。**本物の書体ではない** —— 同じ字を 1 px ずつ
  ずらして重ね打ちし、せん断しているだけなので字形が違う(縁取りで太らせる方式は
  11pt の和文でふところまで埋まって黒い塊になったので採らなかった。実測 2026-09-09)(本物が要るときは `font_path` にその書体を
  渡す)。太さと傾きのぶんは `width` / `height` に入るので、板や桁はそのまま広がり、
  収まらなければ**黙って切らず例外**になる。
- 直したもの:
  - `measure_text` の docstring が非 raw で、説明に書いた `
` が**本当に改行して
    いた**(表 op の doctest が本物のタブで落ちて発覚)。同じ字面の兄弟 5 本を
    まとめて raw 文字列にした。
  - `overlay_mask` と反転色でマスクの受け口が二重に育たないよう `_mask_weights` に
    一本化。文字色の選定とコントラスト検査も `_pick_ink` に一本化して
    `text_box` と表で共有。sRGB 逆ガンマも `_srgb_linear` の 1 か所へ。
- 「できること」台帳に 2 件追加(`inverted-colour-overlays`、
  `text-and-tables-on-images`)。例 `annotate_paper_tour` に節 6(反転色の崖を
  閉形式で当てる)と節 7(桁幅・桁間)を足した。

**索引・ヘルプに残っていた穴を全部埋めた回。** 詳細は `docs/KNOWN_ISSUES.md` §41。

- ★★**この博物館に初めて実写が入った**(展示 99 -> 101)。詳細は `docs/KNOWN_ISSUES.md` §44。
  合成は「自分が知っている壊れ方」しか作れないので、追加ダウンロード無しで
  手元にある実写(`scikit-image` 同梱、ライセンスは `realdata.SAMPLE_PHOTOS` に
  1 件ずつ)を 2 本通した。1 日で 5 件出た:
  - **`depth_from_disparity` に主点オフセット `doffs` が無かった**(追加。既定
    `0.0` で従来と完全同一)。実写の rectified データは `doffs` を必ず配る。
    無視すると距離が視差ごとに 1.519〜5.243 倍とばらけ、**単一の係数では
    直らない** —— 最良の 0.3733 を掛けてなお残差 958.3 mm RMS(奥行きレンジ
    2889 mm の 33.2 %)、遠い面 +1676 mm / 近い面 -926 mm と反り返る。
  - **`hough_circle_trans` の半径レンジがコードに直書きで `b` が未使用**だった
    (`b` を半径の上限に配線。`b=0.5` は従来と完全同一)。実写のコイン
    (半径 19〜31 px)に対し半径 4〜19 しか探さず、**落ちずに意味の無い
    累算器を返していた**。★ただし引数を足しても峰は b=1.0 で 19(真値 24)止まり
    —— 刻み 3 と「全半径の最大に潰す」設計のため。docstring にそう書いた。
  - 真値の穴は配布元の注記と違って **NaN ではなく +inf**。`np.nanmedian` は
    中央視差を 44.97 px と答える(正しくは 42.55 px)。`fill_disparity` と
    `apply_cmap` は `isfinite` 判定なので正しく扱えていた。
  - 既定 `max_disp=16` は実写で bad2 95.06 %(崖は 48 と 64 の間)。
  - **答えが合っていても余裕があるとは限らない**: 実写のコインは素の大域 Otsu で
    真値 24 枚ちょうどなのに、勾配をあと 0.05 足すと 22 枚。面積の中央値が
    -0.27 % しか動かない条件で最悪のコインは -24.20 %、ずれは行位置と r=-0.90。
- ★**色分離(colour deconvolution)の入口を新設**: `stain_unmix` /
  `stain_recompose` / `stain_vectors_from_patches` + `STAIN_VECTORS`
  (H&E / H-DAB / H&E-DAB)。`spec_unmix` は 3 チャネルを**設計上拒否**する
  (色と分光キューブを取り違えないため)ので、RGB の染色分離には入口が
  無かった。実写の免疫染色 PoC(下記)がこの穴を炙り出した。
- ★実写 PoC をさらに 2 本(展示 101 -> 103)。`poc_real_sky_photometry`
  (Hubble Deep Field の本物の背景に既知の星を仕込む —— 空でも開口 1 つ
  あたり 6,677 e- 混入し、**S/N も同じ向きに膨らむ**: op の 19.2 対
  閉形式 4.2)/ `poc_real_stain_unmix`(**残差は平面内の誤りに構造的に
  盲目** —— 染色ベクトルを ±20 度回すと濃度は 2.86 倍動くのに残差の
  絶対中央値は 0.0345 のまま幅 3.3e-16)。
- ★実写 PoC 5 本目 `poc_real_deblur_honesty`(展示 104)。真値を実写にして
  劣化だけ自分で作る。**3 つの物差しに 3 人の勝者** —— PSNR は正しい PSF の
  Wiener、勾配エネルギーは `iv_motion_deblur`(真値の 1.54 倍鋭い絵)、
  `sk_blur_effect` は `iv_unsharp_deblur`。参照なし指標が選ぶ手法は PSNR で
  4.98 / 3.26 dB 損。★**ノブ(`nsr`)で動く 6.22 dB は、脱畳み込みの利得
  1.36 dB の 4.6 倍** —— 固定したノブで比べるのは比較ではない。
- ★実写 PoC 6 本目 `poc_real_texture_invariance`(展示 105)。実写テクスチャを
  既知の角度で回し、**素材間の距離を基準にして**ずれを測る。異方な brick は
  分解能の 9.64 倍動き(等方な grass / gravel は 0.17 / 0.19 倍)、補間ゼロの
  厳密 90 度でも 6.80 倍 —— 補間のせいではない。**回転不変な符号化に替えても
  1.72 倍までしか下がらない**(1 を割らない)。
- ★`sk_lbp` の `b` が未使用で `method` が `'default'` 固定だったので、
  `b` を符号化(`default` / `ror` / `uniform` / `nri_uniform`)の選択に配線
  (`b=0.5` は従来と完全に同一)。`hough_circle_trans` と同じ形が同日 2 件目。
- `fill_disparity` の docstring が実装と食い違っていた(既定マスクは
  `isfinite` だけ。「finite & positive」は誤り)。実写の +inf で発覚。
- CI で赤になった自分の門を 2 つ直した(`docs/KNOWN_ISSUES.md` §44.8):
  リポジトリ非同梱の `data/halcon_operators.json` を無条件に読んでいた /
  探針を全 sort に広げた初回に torch 必須 op へ到達し、**「壊れている」と
  「この環境に無い」を混ぜていた**。
  - 新規 `realdata.py`(実写の取り口、**fail-closed**。データが無ければ理由を
    印字して `SystemExit(1)` —— 「実データが無かったので何も検査せず PASS」に
    しない)。CI は 3 matrix すべてに `skimage` extra を入れているので必ず走る。

- ★**疑似カラーの「種類」を増やした**(ユーザー指摘「入れ方の種類が少なくないか?」)。
  数えると palette は 16 あったが、**足りないのは枚数ではなく軸**だった:
  - **写し方 `norm` が線形しか無かった**。`log` / `symlog` / `sqrt` / `power` /
    `percentile` / `rank`(分位)/ `symmetric`(0 を必ず中央)を追加。実務では
    パレットよりこちらが効く —— 外れ値 1 個で中身が潰れる例では、線形が
    相異なる色 **10 未満**に潰れるのに対し `rank` は 100 以上を保つ。
  - **範囲外が端の色に丸められ、正当な最小値と見分けがつかなかった**
    (実測: `-5` も viridis の下端 `(0.267, 0.005, 0.329)`)。`under` / `over` で
    別の色を置けるようにした(既定は従来どおり丸める)。
  - **巡回**(位相)が `hsv` だけだったので `twilight` / `phase` を、
    **等輝度**(陰影の上に色だけ重ねる)に `isolum` を追加(16 → 19 palette)。
  - **質的パレット** `QUALITATIVE`(`tab10` / Wong 2011 の色覚安全 8 色)と
    `colorize_categorical`。連続マップをラベルに使うと**番号の大小が「近さ」に
    見える**(ラベル 3 と 4 は隣ではない)。
  - `levels=n` で **n 段に量子化**(計測の等高線・干渉縞)。
  - `colorize_bivariate`(色 = 値 / 明るさ = 信頼度)と `colorize_significance`
    (有意でないセルを灰へ)を追加。**「どこがどれだけか」と「どれだけ信じてよいか」を
    1 枚に畳むと、疎な領域の外れ値が濃い色で目立つ**という決まった嘘が出る。
  - ★**`colorize_disparity` の既定を `jet` → `turbo`** に変えた。CIE L* を 256 段で
    測った明度の折返し(増減が反転した回数)は jet **3** / turbo **1** / viridis **0**
    (hsv は 5)。虹色という慣習は残しつつ、無い境目を作るのをやめる。
    `name="jet"` と明示すれば従来の色に戻る。
  - ★`colorize_depth` / `colorize_disparity` は **`name` しか受け取らず**、下の層に
    在る `vmin` / `vmax` / `invalid` を落としていた(族の中で契約が片側だけ)。
    `**kw` で素通しにした。

- ★**`gcc_delay` を追加(357 op)**。1-D の相互相関 / GCC / 到達時間差の口が
  **どの層にも無く**、2 本の PoC が 3-D の `correlation_score` を `(1,1,N)` に
  reshape して使っていた。重み none / phat / roth / scot、帯域制限、サブ標本補間。
  ★**補間の偏りも実測して門に固定**した —— 相関のピークは sinc 状なので放物線では
  近似しきれず、0〜1 標本で最大 **0.117 標本**の S 字(整数へ引く)。
  「サブ標本まで読める」だけ書くとこの偏りが黙って乗る。
- ★**正射の `normals_from_depth` が「1 画素 = 1 単位」を決め打っていた**。異方な格子
  (列 0.05 mm × 行 0.5 mm)をそのまま渡すと傾きが**黙って** 20 倍(= 1/dx 倍)ずれる。
  `spacing=(dy, dx)` を足した(既定は従来どおり)。あわせて 2 つの注意を docstring に:
  ★**`fullseye.normals_from_depth` は同名の別関数**(透視版・K が必須)で、片方の
  呼び方を覚えるともう片方で `TypeError`。★`spacing` を渡すときは
  `orient_to_camera=False` にすること(正射の「カメラ」は原点という便宜なので、
  実寸を入れると符号が反転しうる。実測で真値 x=-0.0995 に対し True では +0.0995)。

- **入口 op 12 本(`img_to_*`、category `bridge`、`backends_bridge.py`)**: 1 枚の画像から
  点群・1-D 信号・光子列・行列・動画・体積・ライトフィールド・RGB・複素場・ビート
  立方体・キーポイント・モノジェニック信号を作る。これで**型が届かなかった 161 op** に
  図と Studio の `sample:` プログラムが付いた(図あり 724 → **892 / 897**)。
  進化の候補リストには入らない(`ops._NOT_A_CANDIDATE`)ので既存ゲノムの写像は不変
  (`docs/WAVE0_STABLE_SLOTS.md` §4)。
- **図の判定に `empty`(走ったが空)と `domain`(定義域が合わない)を追加**。空配列を
  黒い板として「図あり」に数えていた(ユーザー指摘「out が真っ黒」)。sort ごとの
  見せ方(散布・折れ線・MIP・中央フレーム・中央視点・振幅)も追加。
- **使い方が 1 行だった op ノート 494 本 → 0 本**。3-D 台帳が docstring の 1 行目しか
  ノートに渡していなかった構造バグを直し、本当に 1 行だった op には実装を読んだ本文を
  足した(1 行目は不変 = 6 言語の要約訳は保たれる)。
- **例ゼロのノート 205 本 → 1 本**(`identity`)。台帳 7 族に例スクリプト 9 本(真値つき、
  `examples2d.EXAMPLES` 登録)、橋渡し `tb_*` 147 本は元 op の例を継承して明記。
- **図の第 2 波**: つまみの段階図(a / b を 0.1 / 0.5 / 0.9 に振る。効かないつまみは
  そう書く)、前置き op の段階図、量の場の疑似カラー(viridis)、動画 / ライトフィールド /
  体積の GIF、複数入力(合成 / 写真 / 硬貨 / 生成画像 4 枚 / カラー)での結果。
  生成画像は `tools/gen_ai_inputs.py`(来歴 `docs/ops/_fig/inputs/PROVENANCE.json`)。
- 手書きヘルプ 3 本に呼び出し形、`<img alt>` を英語に。
- **PoC 展示館の記事(ja / en)を生成物に**: `docs/articles/exhibits/poc_captions.json`
  + 各 PoC の図から `tools/gen_wingpoc_gallery.py` が Qiita 用記事・翼・サムネ・看板
  モンタージュを組む。使用 op は自動検出して docs サイトのノートへリンク。投稿は
  `tools/qiita_post_poc.py`(限定共有が既定、画像 200 検査つき)。
- ノブ生死の門: 探針に細い断片画像を追加(`op_probe.structured_fragments`)、docstring の
  折り返しで「未使用」を見落とす判定を修正、`tb_wetness` の `b` が台帳から外れた。
- `poc_fabric_defect` の図キャプションに `%%` が残っていたのを修正。
- **PoC 第 2 バッチ 8 本**(系外惑星トランジット / 金属結晶粒度 ASTM E112 / カメラ指紋 PRNU /
  ねじのピッチ・フランク角・有効径 / 蛍光共局在と漏れ込み / MRI バイアス場 / 河川表面流速 LSPIV / 変化検出と位置ずれ)。
  展示館は 53 → 61 展示。見つけた穴は KNOWN_ISSUES §41.9。
- **PoC 第 3 バッチ 4 本**(葉の病斑面積 / 梁のモード同定(動画) / 骨梁の厚さ・間隔 /
  溶接 X 線の気孔と等級)。展示館 61 → 65。穴は §41.10。
- **PoC 第 4 バッチ 4 本**(フレスコのひび割れ網 / 太陽電池 EL のクラック / 年輪年代学 /
  はんだフィレット AOI)。展示館 65 → 69。穴は §41.11(`otsu` の全前景バグを含む)。
- **PoC 3-D バッチ 4 本**(メッシュの健全性診断と修復 / LiDAR 斜面の土量と変化検出 /
  CAD と実測点群の差分 / 造形しやすさ(肉厚・オーバーハング・工具到達性))。展示館
  69 → **73**、新しい部屋 `wing_threed`(主題「合わせてから測ると、合わせた分だけ
  欠陥が消える」)。穴は §41.12 —— **台帳アダプタが複数戻り値を切り落とす**同型の
  バグが `gicp` / `grid_coords` / `voxel_to_mesh` の 3 か所、軸順の規約が点
  `(x,y,z)` とボリューム `(depth,row,col)` で割れている件を含む。
- **`occupancy_grid` と `query_distance` が立方格子しか受けなかったのを軸ごとに直した**。
  同じ族の `grid_coords` は最初から軸ごとの `res` を受けており、**入口と出口で契約の
  広さが違った**。鳥瞰格子(薄い z × 広い xy)では確保したボクセルの 8.1 % しか使えず
  (`poc_bev_sensor_fusion` の実測)、CT の薄い接合層 (30,180,180) では
  `query_distance` がそもそも引けなかった(`poc_ct_void_morphology` の実測)。
  スカラを渡す既存の呼び手は不変。
- **torch が要らないのに必須だった 7 op を numpy / scipy に戻した**:
  `icp_point2point_3d` / `icp_point2plane` / `register_fpfh` / `match_phase_3d` /
  `polar_unwrap` / `cylinder_unwrap` / `render_volume_projection`。中身は最近傍探索・小さい線形代数・FFT・
  双線形補間で GPU の仕事が無く、`register_fpfh` は**返り値を包むためだけ**に torch を
  掴んでいた。torch を入れない環境(CI の py3.10 / 3.12)でこれらが丸ごと
  `ImportError` になり、PoC 4 本が落ちていた。返り値の型は互換のため据え置き
  (torch があれば `torch.Tensor`、無ければ同じ値の numpy)。torch 版との差は
  R/t が 0、RMSE が 0、双線形が 6.0e-06 / 7.6e-06(float32 の丸めぶん)。
  手元で再現するには `tools/run_without_torch.py <script>`。
- ★**PoC の門が合否を計算した直後に捨てていたのを直した**。「exit 0 だが PASS を
  印字していない」を判定しておきながら 0 を返しており、`assert code == 0` を必ず
  素通りしていた。この穴に落ちていた PoC が 3 本(`poc_dic_strain` /
  `poc_photoelasticity` / `poc_thermography_ndt`。assert ゼロ・PASS 行なし)。
- **PoC の門が CI の共有ランナーで timeout していた**(84 本に増えたところで、
  session fixture の実行時間が pytest 既定の 900 秒を超えて py3.10 / 3.12 が落ちた)。
  並列数を固定 6 から **CPU 数に合わせ**、この門だけ timeout を広げた
  (既定を緩めると他のテストのハング検出まで鈍るため)。
- ★**`voxel_to_mesh` の巻き順は内向き**なので、そのまま `mesh_volume` に渡すと
  **中身のある形でも負**になる(実測: 1000 voxel の立方体で -985.67)。
  「負 = 法線が裏返っている」は正しいが、この組み合わせでは裏返っているのが既定 ——
  両方の docstring に相互参照を書いた(`poc_warehouse_flow` の指摘を実測で確認)。
- **`polar_unwrap` / `cylinder_unwrap` が「輪が視野の外」を fail-closed に**。
  半径は**画素(ボクセル)単位**なので mm のまま渡すと視野外を読み、例外なしに
  **全部 0** が返っていた(`poc_pipe_wall_loss` が真っ黒な図を 1 枚出して発覚)。
  中心から四隅までの距離より内側の半径が 1 つも無ければ拒否する。
- ★**op ノートの「呼び出し」行が公開経路を書いていなかった**(2-D 以外の 1,244 op
  すべて)。実装モジュールの直 import しか書いておらず、利用者が実際に使う
  `fullseye.ledger.<名>` が出ていない。PoC が繰り返し「`fs.<名>` に無い」と報告して
  いたのは、名前が無いことではなく**入口が書かれていないこと**の問題だった。
  公開経路を先頭に置き、実装の直呼びと台帳からの引き方を括弧に落とした(6 言語)。
- ★**「効かないつまみ」の台帳が版に依存していた**(手元 opencv 5.0 で死んでいる
  `xcv_grabcut` の b が CI の opencv-contrib 4.x では生きている)。門は 30 本を
  間引いて検証するので、op が増えて間引きの位置がずれた瞬間に露見した ——
  前から在った食い違いで、たまたま当たっていなかっただけ。第三者バックエンド由来の
  op(1058 中 118)を台帳の主張から外した。
- ★**体積・動画の GIF がコマごとに正規化されていて、「軸に沿って何が変わるか」を
  消していた**。平面の距離場のように各スライスが同じ傾斜で値だけずれる場合、
  正規化後の全コマが**画素単位で同一**になり、PIL が 1 コマに畳む
  (`tb_plane_sdf.gif` が n_frames=1 で門に掛かって発覚)。列全体で 1 つの
  スケールに直した —— コマ内の相対構造は保たれる。あわせて `plane_sdf` の探針の
  法線を軸平行から傾けた(軸平行だと距離場が 1 軸にしか変化しない)。
- ★**`distance_segment_segment` を追加(356 op)**。既存の `distance_line_line` は
  **無限直線**なので、離れた 2 線分に **0 を返す**(実測: (0,0,0)-(1,0,0) と
  (5,0,0)-(6,0,0) で 0.0、真値 4.0)。手足・ロボットのリンク・配管はどれも有限なので、
  安全距離の判定でこれを使うと**危険を過小評価する**側に外れる
  (`poc_safety_clearance` の実測で 87.6 % の過小評価)。閉形式は乱数 200 対の
  総当たりと**完全一致**。無限直線版の docstring にも警告を入れた。
- **`m3c2_distance` を追加(355 op)** —— 2 時点の点群の差を**法線方向に**測る
  (Lague 2013)。最近傍距離は面に沿ったずれまで距離に数えるので、変化検出では
  「測り返しただけで出る偽の変化」の主因になる(2 本の PoC が独立に「この口が無い」と
  報告した)。返りは `(distance, lod)` で、`lod` を超えない差は雑音と区別できない。
  台帳経由は `distance` のみ、`lod` は `.raw` で取る。★実装しながら**予想が外れた**:
  「C2C は法線方向のシフトでも過大に出る」と思っていたが、平行な面を法線方向に
  動かすだけなら C2C もほぼ真値(0.198 対 真値 0.200)。嘘が出るのは**変化ゼロで
  取り直したとき**で、そこでは C2C 0.124 に対し M3C2 は 0.004(28 倍の差)。
- **3-D op を 7 本追加(347 → 354)。すべて PoC が「無い」と報告した口**:
  - `plane_sdf` / `cylinder_sdf` / `torus_sdf` / `capsule_sdf` —— プリミティブが球と
    直方体しか無く、**機械部品の円筒穴・面取り・フィレットが CSG で組めなかった**
    (DFM と CAD 差分の PoC が面ごとの解析式を自前で書いていた)。4 つとも閉形式で
    厳密(勾配ノルムの中央値 1.000 / 0.9995 / 0.9994 / 0.9995 を実測)。
    `examples_3d/sdf_csg.py` で代表点の距離を手計算と突き合わせ、フランジ(円板 +
    ボルト穴 4 つ)の体積が閉形式と 0.36 % で一致することまで確かめている。
  - `face_areas` / `mesh_volume` / `boundary_vertices` —— `mesh_area` は総和しか
    返さず、**「下を向いた面の面積」のような重み付きの量が作れなかった**。
    `mesh_volume` は発散定理で符号付き(巻き順を裏返すと符号が反転する = 向きの
    検査になる)、`boundary_vertices` が空かどうかが水密性の判定。開いたメッシュに
    体積は意味が無いことを docstring に明記した。
- **台帳経由で戻り値が落ちる 85 op(12 族)に、その旨をノートとヘルプへ自動で出す**。
  `fs.ledger.<名>` は宣言 out 型の値だけを返し(型忠実な連鎖のための設計)、捨てられた
  側は `.raw(...)` で取れるが、**op ごとのノートには一度も書かれていなかった** ——
  3-D バッチで 3 人が別々に「台帳が値を落とすバグ」として報告してきたのが発端。
  `tools/opdocs.py:result_adapter_hints()` が `RESULT_ADAPTERS` の実測(と表に
  書かれている「本体の返り」の一言)からノート・Studio ヘルプ 6 言語に 1 行を出す。
  推測はしない —— 表にコメントが無い op には型だけの一般形を出す。
- packaging: `sample_sources_ai/` を package の外へ、wheel 側の同梱検査 + CI のサイズ上限(70 MB)。
- 修正: `imgmetrics` の int8/int16 `data_range`(255/65535 → 127/32767、PSNR 6 dB ずれ)、
  `tb_wetness` がノブの半分以上で必ず失敗していた(定義域つき引数の絶対範囲表
  `backends_typed.OP_KNOB_RANGE`)。
- 記録のみ: docstring の読み合わせで挙がった不具合の疑い約 30 件(§41 の 5)。

- ★**市場調査(外部 AI の提案)を実コードで裏取りしてから PoC 化した回**(展示 105 -> 108)。
  提案 20 分野のうち、管路の円筒展開は `poc_pipe_wall_loss` に、リユース品の 3-D 差分は
  `poc_cad_scan_deviation` に**すでに在った**。本当に空いていた 3 つだけを足した。
  (提案が挙げたモジュール 49 個のうち実在は 46 個、op 数「1,500 超」も実測 885 / 3-D 356 で
  過大。**外部の提案は一件ずつ実物に当ててから採る**という規律がそのまま効いた。)
  - `poc_rail_corrugation` —— 弦(正矢)測定の伝達関数 `|H| = |1 - cos(πL/λ)|`。
    λ = L/(2n) で厳密に 0、λ = L/(2n+1) で 2 倍。**同じ 1 本の弦で過大評価と過小評価が
    同時に起きる**ので一律の係数では直らない。★2 本の弦の共通死角は 1 点ではなく
    **λ = gcd(L_A/2, L_B/2)/k の櫛**で、相対間隔が λ そのものなので短波長ほど詰まる
    (波状摩耗帯 0.03–0.30 m だけで 30 本)。非対称弦は死角を消さず `gcd(a,b)/k` へ動かす。
    0.25 m 標本では 30 mm の波状摩耗が 0.750 m のうねりに化ける。
  - `poc_web_roll_periodicity` —— ロール to ロールの周期欠陥から犯人ロールを名指しする。
    ★素朴なスペクトル最大値は C/2 を掴み、**実在する無実のロールを名指しする**(誤差は
    見逃し 0→50 % を通して一定 —— 誤差が動かないのは頑健さの証拠ではない)。
    ★崖が 2 つあり、Rayleigh が正しく当てた分解の崖(14000 mm)より**検出の崖
    (17000 mm)のほうが長い**ので、その崖には辿り着けない。
  - `poc_datacenter_thermal_field` —— 疎な温度センサからの 3-D 熱場。閉形式
    `exp(-3d²/8σ²)`(セル中心 d√3/2)と幾何だけの実測が 1.2e-15 で一致する一方、
    **現場で測れる「復元した場のピーク」には背景の復元誤差が載るので崖は実際より浅く見える**。
    乱数配置は死角を消さず、どのラックが落ちるかを振るだけ(格子は幾何の下限を割らない)。
- 修正(この回の検証で見つけたもの):
  - `poc_web_roll_periodicity` の崖の判定が「隣へ落ちる **0 %**」だった —— 24 試行では
    成立するが 120 試行では最長記録でも 2 % 残り、**0 % は床ではなく小標本の産物**。
    床を測ってから床の 3 倍で数え直した(結論は変わらず 14000 mm)。同じ理由で
    「特定成功率 100 %」の assert も 95 % 床へ。取り違え先の説明が dict の並び順で
    決まっていた(最頻値を採るよう修正、比が整数比かどうかも実測から判定)。
  - `CHANGELOG` / `docs/KNOWN_ISSUES.md` に残っていた `realdata.CATALOGUE` を
    改名後の `SAMPLE_PHOTOS` へ。
- 記録のみ(道具の穴、次の候補): 散らばった 3-D 点から場を作る補間 op が無い
  (1-D の `interp_linear` / `interp_cubic` だけ)/ 点列(イベント位置)から直接
  スペクトルを取る口が無い / 1-D の山をサブビンで読む口が無い(`refine_peak_newton`
  は在るが torch 必須で CI では使えない)。
- ★**その穴を同じ日に埋めた**(op +3)。詳細は `docs/KNOWN_ISSUES.md` §45.6–45.8。
  - `interp_scattered`(mathops)—— 散在 N-D 点 → 任意の問い合わせ点
    (nearest / linear / rbf)。**凸包の外に出た割合を返り値に入れた**のが設計の要点で、
    PoC が測った 71.2 % は黙って `NaN` か別手法に化ける量だった。使ってみて
    `neighbors`(RBF を近傍だけで解く)も足した(全体解 O(n³) は 8000 点で 7.53 秒)。
  - `point_spectrum`(dsp)—— 点列(事象位置)の周期図。ビン幅を選ばない点過程
    (Bartlett)推定量と、histogram+FFT の 2 通り。分解能 `1/記録長` を返り値に持つ。
    ★最初 `lombscargle` で書いたが**点過程には誤り**(重み定数で平均除去がゼロ)。
  - `peak_subbin`(dsp)—— 1-D の山を副ビンで読む。`gauss` は Gauss 峰に厳密、
    `parabola` は偏る(幅 6.0/3.0/1.7/1.0 で誤差 0.0012/0.0047/0.0147/0.0434)。
    頂点は**丸めずに返す**(±0.5 超は「そこは極大でない」という情報)。
- ★**`ops1d` の 39 op(dsp 16 + funct1d 23)が `docs/ops` にノートを 1 枚も持って
  いなかった**のを解消(登録済みで `OP_CATALOG` には出るのに、op ごとのノートを持つ
  RAG コーパスから丸ごと欠けていた)。`opdocs` に次元 `oned` を足し、日本語要約 40 本を
  書いた。`opassist._LEDGERS` にも無く `op_run` / `op_assist` / `op_find` から引けな
  かったので、そちらも繋いだ。
- ★門が 4 つ鳴って直したもの: 誰も産まない型 `positions` の種(構造つき)/
  `interp_scattered` が **1-D で落ちていた**(docstring は受けると書いていた ——
  Delaunay も LinearND も NearestND も 2-D 以上しか受けない。1-D 専用経路を追加)/
  `ops1d` の到達性 / RAG ガイドのノート枚数 1,866 → 1,906。
- ★記録: 台帳と 2-D レジストリの同名が 1 → 3 に(`fill_holes` に `lowpass` /
  `highpass` が加わった)。数より挙動が重要で、**`fs.op.lowpass` に 1-D 信号を渡すと
  鳴らずに画像の契約 [0,1] へ切り詰めて返す**(負の半分が消える)。門で固定した。
- ★**PoC 追加: `poc_print_registration`**(展示 108 → 109)。印刷の版ずれ。
  **網点は格子なので相関で出るのは d ではなく d mod Λ_θ** —— 148 点中 144 点で
  予測と実測の差 ≤ 0.1096 px、残り 4 点は基本セルの境界のタイ。真値 9.64 px
  (公差の 4.8 倍)がスクリーン角の違いだけで **4 版中 2 版で「合格」に見える**。
  FM スクリーンに替えると折り返しゼロ(誤差 ≤ 0.0029 px)なので、原因は推定器では
  なく AM 網点の周期性。詳細は `docs/KNOWN_ISSUES.md` §46。
- ★**`frame_align` を直した**(その PoC が発見)。網点のような繰り返し構造では
  `inlier_ratio` が **1.00 のまま 80.85 px 外す** —— 賛成率は「答えが正しい確率」では
  ないため。docstring に測った数字つきで警告を書き、投票の**2 番手の山 / 1 番手**を
  `vote_margin` として返すようにした(網点 0.857〜1.000 / 星野 0.143)。返り値の追加
  のみで既存の値は変わらない。
- ★★**「できること」台帳と「PoC が上げた堅牢性」台帳を新設**(ユーザー要望)。
  `docs/capabilities/*.md` → `docs/CAPABILITIES.md`(14 項目、何をしたいかで引く索引)、
  `docs/hardening/*.md` → `docs/HARDENING.md`(7 件、どの PoC が見つけ・どこを直し・
  どの門で再発を止めたか)。既存の作法どおり Markdown が単一真実源で、生成物は
  コミットして drift 検査に掛ける。門(`tests/test_capabilities.py`)が op 名を 4 層に、
  例をファイル実在に、**門の名前を実在する試験関数に**照らす —— ★`status: fixed` なのに
  `gate` が空なら索引の生成そのものを拒否する(「直した」記録だけが残って再発を
  止められない状態を、台帳の側が作らないため)。トップページ(root README と
  docs/README 6 言語)の**先頭**にリンクを置き、位置も門で固定した。
  ★この台帳が最初にしたのは、私が門として書いた試験名が**実在しない**ことを
  落とすことだった —— 網点の再現を作り直して実際の門を書いた(誤り 48.00 px でも
  `inlier_ratio` は 1.00、`vote_margin` は 0.92 / 星野 0.143)。
- ★**PoC 追加 2 本**(展示 113 → 115)。**`poc_thermal_radiometry`**(放射測温):
  熱画像は温度画像ではない。★閉形式の予測を 2 つ外した(Planck 指数の
  `e^x/(e^x-1)` の欠けで最大 16.6 %、崖の向きは高温ほど急で log-log 傾き 2.717)。
  ★★「95 % 区間」が実際に真値を包む割合は 独立 RSS 88.03 % / 相関つき MC 94.44 %
  (相関 0 の床は 95.03 / 94.52 なので、落差は相関の無視そのもの)。guard band の
  誤合格は RSS が MC の 5.6 倍。**`poc_geodetic_height_frames`**(測地): 楕円体高と
  標高、datum、平面近似。★同じ 36 m が差を取る量ではほぼ消え絶対量では全部効く。
  ★静かに間違うものが 11 項目中 10 件。詳細は `docs/KNOWN_ISSUES.md` §49。
- ★★**`noise_sigma` が整数画像で 0 に潰れ、`star_detect` が黙って何も返さなくなって
  いたのを直した**(`poc_thermal_radiometry` が発見)。`method="mad"` は整数の DN で
  σ=0.5 相当のとき **0.0000**、返せる値は 1.4826 の倍数だけ。下流では 200x200 の
  整数フレームに植えた**点目標 2 個が 0 個**と返っていた。★門は**在った**が、
  コメントが「完全に平坦 = 雑音が測れない」と書いていて**前提のほうが誤り**だった
  (σ が 0 になる道はもう 1 本ある)。しかも `clip` 法の存在はコード内コメントに
  書かれていた —— **知識は在ったが読む側に無かった**。`noise_sigma` は警告、
  `star_detect` は**平坦なら空・平坦でなければ拒否**へ道を分けた。試験 3 本追加。
- ★★**`dem_ecef_to_geodetic` が緯度 180 度を返していたのを直した**
  (`poc_geodetic_height_frames` が発見)。**自分の逆関数が拒否する値を自分が
  黙って産んでいた**。楕円体の縮閉線の内側では測地緯度が一意でないので、閉形式
  `(a·r)^(2/3) + (b·|z|)^(2/3) < (a²-b²)^(2/3)` で判定して fail-closed に(境界
  42697.7 m は実測と一致)。★docstring の往復誤差も**中央値を最大値として**書いて
  いたので、標本の範囲つきで測り直した。試験 2 本追加。
- ★**PoC 追加 3 本**(展示 110 → 113)。いずれも展示館に 1 本も無かった分野。
  **`poc_multibeam_bathymetry`**(海洋測深): 音速プロファイルを取り違えると平らな
  海底が外側ビームで反り返る。判定は実在規格 IHO S-44 Order 1a。★厳密な円弧の
  閉形式 48.68 度は当たったが(差 2.0e-11 m)、★予測を外した —— 全経路の崖は
  47.95 度で 0.73 度早く、70 度でエコー長が直下の 171 倍に伸びて振幅検出の頂点が
  手前へ寄る(実機が外側で位相検出に切り替える理由)。★教科書の cos² 式は実測の
  34 %(正しい指数は 3)。**`poc_search_sweep_width`**(捜索救難): 空撮画像から
  横距離曲線を測り走査幅 W を出して Koopman 則へ渡す。★形の違う 4 曲線を同じ面積に
  揃えると検出割合が一致 = 形は消え面積だけが残る。★予測を 4 つ外した(実測 p では
  平行捜索が C=1 で 0.8464 止まり / 平らな曲線のほうが弱い / 端でも地上分解能は
  一定 / 全体背景の減算はアフィン変換で順位を変えない)。★誤検出は端でなく直下に
  集中し、閾値だけで W は 406 → 170 m 動く。**`poc_livestock_body_volume`**(畜産):
  視体積交差は上界。★平行投影では偶数 K の接線が K 本・奇数 K が 2K 本なので
  3 台と 6 台は幾何として同一、13 台が 16 台に勝つ。★カメラで買える誤差(脚の間の
  幽霊 5.2 倍減)と買えない誤差(背中のくぼみは 12 倍で 3.8 ポイント)を分けて数える。
  詳細は `docs/KNOWN_ISSUES.md` §48。
- ★★**`op_find` が和文の複数語クエリに構造的に盲目だったのを直した**(その PoC が
  発見)。語の切り出しが `[a-z0-9]+` の ASCII 限定で `_WORD_RE.findall("点 検出")`
  は空、採点する doc も docstring の**1 行目だけ**だったため、**和文の複数語クエリは
  必ず 0 件**になっていた —— docstring の大半が日本語で 6 言語を配っている製品で。
  CJK の連なりを語として取り 2-gram で按分する段を**既存の点が 0 のときだけ**足し
  (並び順は変えない)、採点対象を docstring 全文に広げ、要約への一致を重くした。
  `star_detect` にも「名前は天体だが中身は分野中立」と点状目標 / 輝点 / スポット /
  微小欠陥 / 粒子 の語を書いた。実測: 「小さい目標 検出」1 位 / 「スポット 検出」
  2 位 / 「漂流 捜索」1 位(★「点 検出」は今も出ない —— 限界も記録した)。
- ★★**op 追加: `carve_look_at`**(`ops3d` / space_carving、型 `pose`)。空間彫刻が
  要求する OpenCV 規約(+Z 前方)の姿勢ヘルパが 4 層のどこからも引けず、公開層で
  `look_at` の名を持つのは `render3d` の gluLookAt 版(−Z 前方)だけだった。
  **同じ名前で規約が逆**なので、掴み間違えると全点がカメラ後方に落ち、**例外を
  出さずに空の hull** が返っていた(カメラ 0 台は `ValueError` で fail-closed なのに
  規約違いは無言)。台帳に載せ、点が 1 つ残らず後方なら `RuntimeWarning` を出し、
  `render3d.look_at` の docstring にも「彫刻には渡すな」と書いた。テスト 2 本追加。
- ★**`refract` の片道の参照を直した**。「バッチで使うなら 1 本ずつ回すこと」とだけ
  書いてあり、**光線ごとに TIR を判定する `refract_rays` が既にある**ことに触れて
  いなかった(逆向きの参照は在った)。両方に相互参照と、音響で使うときの
  `eta = 1/c` を書いた。
- ★**PoC 追加: `poc_stockpile_volume`**(展示 109 → 110)。堆積物の在庫量。
  **在庫量は誰も測っていない面(山の下の地面)の仮定で決まる**。5 cm の仮定違いが
  1.269 % = 72.5 t(トラック 3 台)。★予測を外した —— 遮蔽部の補間は過小になると
  思っていたが **+17.20 % の過大**(弦の相手が山の上でなく山の外の地面になる)。
  ★★相殺の罠: 現場の手だと +0.51 % に「見える」が、外周も同じ補間で +0.728 m
  持ち上がって引き算で消えているだけ(見えた点だけで底面を決めると +12.05 %)。
  詳細は `docs/KNOWN_ISSUES.md` §47。
- ★★**`dem_viewshed` の実装バグを直した**(その PoC が発見)。視線の標本が
  `np.rint` で**目標セル自身**に丸まるため、**観測者の目線より高いセルが軒並み
  自己遮蔽**されていた —— 平地に立てた高さ 10 m の柱が 25 m 先・目線 2 m から
  「見えない」と返り、目線より低い 1 m の柱だけが「見える」。標本が目標セルに
  乗った回を数えないよう修正(頂点の可視 0.0 → 1.0、遮蔽率 0.8863 → 0.5900、
  閉形式 0.5710)。★それまでの門は「平地」と「壁の**向こう側**」しか見ておらず、
  **壁そのものが見えるか**を一度も確かめていなかった —— `tests/test_demops.py` に
  3 本足した。
- ★**Zenodo の書庫メタデータを積んだ**(`.zenodo.json`)。DOI は**まだ取っていない**
  ので README には「未取得」と書いた —— 解決しない DOI は書かないより悪い。
  ★門を生まれた日に立てた理由: Zenodo が読むのは**タグを打った瞬間**のこの
  ファイルで、しかも **DOI は発行後に直せない**。版が 1 つ古いまま登録されると
  引用した人には永久に違う版が伝わる(`CITATION.cff` が 5 版ぶん取り残されていた
  前科と同じ型)。`pyproject` / `CITATION.cff` と版・題・ライセンス・著者を突き合わせる
  試験を `tests/test_packaging_foundation.py` に追加。ライセンス ID は Zenodo の語彙で
  あって SPDX ではなく、**誤ると無言で CC-BY に落ちる**ので、初回登録前に
  `/api/licenses` で実在を確かめる手順を `CONTRIBUTING.md` に書いた。
  `CITATION.cff` に `repository-code` / `url` / `repository-artifact` を追加。
  ★調べて分かった一番効く事実(公式ドキュメント、2026-09-09 確認): 両方あると
  Zenodo は **`.zenodo.json` だけを読み `CITATION.cff` を完全に無視する**。つまり
  書庫の記述は `.zenodo.json` 単独で成り立っていなければならない。手順・失敗時の
  エラー文字列・DOI を事前予約できないことは `CONTRIBUTING.md` の "Zenodo" に。
  ライセンス ID `apache-2.0` の実在は `/api/licenses` で確認済み(2026-09-09)。
- ★★**成熟度台帳を「書く」のをやめて「数える」ようにした**(`docs/MATURITY.md` +
  `docs/maturity.json`、生成器 `tools/gen_maturity.py`、門 `tests/test_maturity.py`)。
  きっかけは自分の嘘 —— v0.1.10 のリリースノートに「実データで検証済み」の段を書いたが、
  **タグの中身には実写 PoC が 1 本も無かった**(公開後に自分で削除)。散文で書く成熟度は
  この種の嘘を止められないので、4 段のはしごを**事実だけ**から決める: 能力ノートが
  名指す op と例 / 例の台帳が持つ `data: synthetic|real` / **その例を実際に走らせる門が
  あるか** / op 名が `tests/` に現れるか。★`validated-hardware` は CI に実機が無い以上
  **構造的に到達不能**にしてある(段を先に書くのは順序が逆)。★1 つの数字に畳まず、
  判定を再現できる生の事実を JSON に全部残す。実測: 能力 16 件のうち実データまで
  届いているのは **1 件だけ**(`blob-and-region` ← `poc_real_coin_metrology`)。
  他の実写 PoC 6 本は、どの能力の op も使っていないか、使い方が図の描画で、
  結びつけると過大主張になるので結ばなかった。
- ★★**PoC 以外の 2-D 例 83 本を走らせる門が無かった**(`tests/test_example_scripts_run.py`)。
  2026-09-06 に「PoC を走らせる門が 1 本も無い」ことに気づいて門を作ったのに、**対象を
  数え直さなかった** —— 台帳 199 件のうち `poc_*` は 116 件で、残り 83 件は同じ日も
  外に残っていた。「登録済みを数える門は未登録に盲目」が 1 つ内側で再演した形。
  実測すると **2 本が exit 1**: `piv_flow_from_particles` / `profile_shape_inspection` が
  repo 直下のモジュール(`pivops` / `profileops`)を import するのに `sys.path` を足して
  おらず、**チェックアウトからそのまま走らせると ModuleNotFoundError**(他 81 本は
  家の作法どおり足していた)。両方直した。
- ★**門から `PYTHONPATH` を外した**(PoC 側も)。渡すと上の 2 本は通ってしまう ——
  利用者は環境変数を設定しないので、渡す門は事故の起きる場所から 1 歩ずれていた。
  PoC 116 本は外しても全数が通ることを実測してから外した。
- ★★**その門が、最初の CI で 7 本の環境依存バグを出した**(py3.11 は緑、py3.12 が赤)。
  CI は **py3.11 だけ** torch / kornia / mahotas / opencv-contrib を入れる設計で、
  テスト側には `requires_backend` という宣言の仕組みが**既にあった**のに、
  **例を走らせる新しい門にはそれが無かった** —— 仕組みがあることと、全経路が
  通っていることは別([[feedback_count_wrapper_families_not_mechanisms]] の形)。
  内訳: `gallery2d_*` 5 本は「その族の op を全部動かす」契約なので、backend が
  1 つ欠けると op 名の直書きと突き合わせて「OPS に余分」で落ちる。
  `lens_design_demo` / `representation_conversion` は torch を直に使う
  (`fit_zernike` / `match_logpolar_z`)。門に宣言を足し、足りない環境では
  走らせずに skip、完全環境(`FULLSEYE_REQUIRE_OPTIONAL=1`)では**失敗**にする ——
  宣言の付け過ぎも付け忘れも両方向で落ちる。
- ★**PoC 追加: `poc_real_defect_floor`**(展示 116 → 117、実写)。薄い欠陥の検出限界。
  実写テクスチャ 3 種に真値つきのガウシアン欠陥を仕込み、**検出器が見る残差 σ を
  揃えた**合成の地と比べる。★★雑音を揃えても実写の限界は **2.03〜3.47 倍**高い ——
  限界を決めるのは雑音ではなく**地の構造**。ノブ 18 通り全部(1.72〜4.56)、
  検出器 2 つ(整合フィルタ / `laplace_of_gauss`)で残る。
  ★**予測を 3 回外した**: (1)「欠陥が大きいほど差が開く」は**振幅の刻みが作った差**
  (34 段では別の格子点、60 段で両方 3.30 倍)、(2)「実写だから場所で変わる」は誤りで
  brick 16.8 倍に対し grass 2.4 / gravel 3.3 は合成の 3.3 と区別がつかない
  (犯人は目地という**構造**)、(3)「ゼロ点は何も見つけない」も誤りで、**当てるだけなら
  ゼロ点のほうが 0.65〜0.90 倍良い**。分かれるのは照明が 2 % ずれた瞬間で、
  ゼロ点は 1 万画素あたり 10.3 回空振り、整合フィルタは 0.0 回。
  **物差しを 1 つにすると、役に立たない検出器を勝たせられる。**
- ★★**生成物を全部作り直す 1 コマンドを足した**(`tools/regen_all.py`)。
  この repo は生成物が多く(op ノート / TOC / Studio help / カタログ / 展示ギャラリー /
  examples README / 6 言語 docs 索引 / 能力索引 / 堅牢性台帳 / 成熟度台帳)、
  それぞれに drift 検査はあるのに、**どれを回すかは人が記憶で選んでいた**。
  同じ日に 3 回踏んだ: 展示追加で `opdocs md` 回し忘れ → CI 赤 / 図を作り直して
  `annotate_legend`・`annotate_inset` を使い始めてまた回し忘れ → CI 赤 /
  しかも 2 回目は「影響しそうな門」を**自分で選んで**回しており、選んだ集合に
  `test_opdocs.py` が入っていなかった。**記憶で選ぶ手順は選び漏れる。**
  `--check` は強い不変条件を見る —— **全部作り直したあと作業ツリーがきれいなこと**。
  ★初回実行で**もう 1 件見つけた**: `docs/ops/SAMPLES.md` が 11 行ぶん古びていた。
- ★**`SAMPLES.md` に中身の drift 検査を足した**(`tools/opdocs.py` の `samples_md()` を
  書き出しから分離)。それまで見ていたのは**存在と著作権行だけ**で、中身が古びても
  素通りしていた —— すぐ下の fingerprint 検査と同じ「**主張だけあって実装が無い検査は、
  無い検査より悪い**」の形。門は壊して確かめた(1 行足すと落ち、戻すと通る)。

- ★★**RAG スキルが自分のコーパスを半分しか指していなかったのを生成に直した**。
  `skills/fullseye-ops/SKILL.md` は assistant がこの repo を知識源として使う入口。
  それが自分を「約 1000 op(2-D 731 / 3-D 265)、guides 13」と述べ、在り処として
  `docs/ops/2d` と `docs/ops/3d` の **2 つだけ**を挙げていた。実測は
  **1912 ノート / 32 ファミリ / guides 49** —— この skill に従う assistant は
  `optics`(124)`piv`(26)`tomography`(17)`interferometry`(9)`photon`(17)
  `lightfield`(17)、つまり**この library を選ぶ理由そのもの**を一度も開かず、
  **656 ノートが検索範囲の外**にあった。frontmatter の `description`
  (skill が発火するかを決める文)にも光学・PIV・トモグラフィが無く、
  その種の仕事では**skill 自体が起動しなかった**。
  テストは 7 本あったが見ていたのは設置・退避・テンプレ同期だけで、
  **自己記述の数を数え直す門が 1 つも無かった**。
  `tools/opdocs.py skill` がコーパスの走査から地図を生成し、skill と wheel 用
  テンプレの両方に書く(`opdocs all` / `regen_all` に載る)。門は 2 方向 ——
  (a) 生成物との一致 (b) **コーパス側から数え、ファミリが 1 つでも skill 本文に
  名前で出てこなければ落ちる**。両方壊して噛むことを確認した。
  ★計測ファミリ 15 個の名前は**人が書く**(大きさ順に選ぶと `annotate` や `gfx2d`
  という描画道具が差別化として並ぶ —— 何についての族かは大きさでは決まらない)。
  ただしコーパスから消えたら fail-closed で落ちる。
- `docs/ops/INDEX.md` の assistant 向け手順も `2d/guides/` だけを指していたので、
  **まずファミリを選ぶ**手順に直した(30 ファミリのガイドへ読み手を送っていなかった)。

- ★★**`regen_all` の CHAIN 自体が手選びだった**(= この道具が潰したはずの失敗)。
  `tools/` の生成器を数え直したら、CHAIN に入っていたのは 7 本で、**`gen_examples3d_doc`
  が漏れており `docs/EXAMPLES_3D.md` は `ops3d = 347 op` と書いたまま古びていた**
  (実際は 357)。`tools/` の外にある `imgevolve.py index`(`docs/OP_INDEX.json`)も、
  生成器を `tools/*.py` で探す限り**永久に見つからない**位置にあった。両方 CHAIN へ。
  そして**入れないものと理由を `EXCLUDED` に書き残した** —— 書き残さないと CHAIN は
  「人が思い出せた集合」に戻る。`--list` が除外理由も出す。
- ★★**CI が `regen_all --check` を回していなかった**。門はあったが、回すかどうかは
  人任せだった(仕組みがあることと全経路が通ることは別)。py3.11 のジョブに足した。
- ★除外の理由は実測で書いた: 記事の生成器は図と GIF を描き直すのでバイトが変わり
  (`wing1d_aliasing.gif` 1,135,171 → 1,130,583)、ベンチ実測値を書き込み
  (`seconds_per_search` 2.383 → 2.395)、**そして画像リンクを絶対 URL から相対パスに
  戻す**(42 行)。Qiita は相対パスだと画像が出ないので、生成器だけを回すと公開記事が
  壊れる。**回すなら公開手順まで通しでやること。**

### 多言語化(i18n、2026-09-10 継続)

- **入口の手書き文書 7 本を英訳**: `GETTING_STARTED` / `AI_RAG_GUIDE` / `INSTALL` /
  `STUDIO_GUIDE` / `GENERAL_ALGORITHMS` / `ENGINE` / `3DGS_USAGE`。多言語版 4 → 11 本。
  未訳は `_(ja)_` の印つきで残り、黙って日本語に落ちない(`tools/i18n_status.py` /
  `tests/test_i18n*.py` が exit 1 で止める)。指紋(`i18n-source-sha`)で日本語が
  変われば訳が stale になり CI が落ちる。
- **`DESIGN_NOTES` の ★ コメント訳を開始**(生成物 `docs/DESIGN_NOTES.<lang>.md`、
  6 言語)。訳は `docs/i18n/design_notes.json` に一元化し、生成器が引く。
  `tests/test_design_notes.py` の ratchet(`MIN_TRANSLATED`)で本数が減れば CI が落ちる。
  ★印は言語ごとに訳さず `_(ja)_` に固定(訳すと機械が数えられなくなる)。

**契約の第 2 実装(Rust)で仕様のバグを叩いた回**(著者の要望、2026-09-14)。
`fullseye_abi.h` の 5 演算子を Rust で**もう一度**実装し、同じ入力に通して
食い違いを探した。**性能のためではない** —— 測ったら 4 演算子中 1 つも
「Rust だから速い」を支持しなかった(下記)。見つかったのは**仕様のバグ 7 件**。

- ★**同じ op が backend によって違う答えを返していた 3 件**。
  (a) `connection` が numpy で 4 連結・cv2 で 8 連結 —— 8×8 の市松模様で
  **32 個 対 1 個**。(b) `gauss` の端が numpy で `mode='reflect'`・cv2 で
  `BORDER_REFLECT_101` —— **同じ「reflect」という語が半画素ずれた別物**を指し、
  内部は 4.6e-08 まで一致するのに**端だけ最大 0.13 = 値域の 13 %** ずれた。
  (c) `cv2.connectedComponentsWithStats(mask, 8, CV_32S)` は**位置引数が
  connectivity として解釈されず**、既定の 8 にたまたま一致していただけだった
  (cv2 5.0.0 実測)。いずれも**内部だけを見る検査では原理的に出ない**。
- ★**契約が決めているのに誰も観測していなかった 2 件**。物体の並び
  (契約は「最初の run の (row, col) 昇順」、実装は `ndi.label` / `cv2` の
  走査順)と、状態コードの値(逆さの区間は `FS_E_INVALID_ARG` なのに
  `FsTypeError` = `FS_E_TYPE` を投げていた)。**60,000 ケース撒いても 0 件**
  だったのは、観測していなかったから。`FsValueError` を新設して解消。
- ★**R-1 違反の兄弟再発 2 件**。`threshold` で直した「逆さの区間は失敗であって
  空ではない」が `select_shape` に残っており、例外型を増やしたら今度は
  `fscript` の受け口(`except fslib.FsTypeError`)が取り逃していた。
- **差分ファジング + 変異解析**(`tools/fs_abi_fuzz.py` / `fs_abi_fuzz_mutation.py`)。
  既知の壊れ方 10 種を故意に注入して**何ケース目で殺せるか**を測り、10/10 を
  殺せる状態にしてから「食い違い 0」を報告する。殺せない変異が**観測の穴**を
  名指しした(上の「並び」「状態コード」はこの経路で出た)。
- **速度は 4 演算子中 1 つも Rust が理由にならない**(512² f64、熱定常、中央値 ms、
  ctypes 境界 0.50 ms を別建て): threshold は numpy が 5 倍速く、gauss は cv2 が
  5 倍速い。connection と measure_all は Rust が 3.3 倍 / 3000 倍速いが、これは
  **言語差ではなく表現差** —— Rust は Region を run-length で持つので O(run 数 1,220)、
  numpy/cv2 は dense なラベル画像に O(画素数 262,144) を掛け直している。
  **この利得は Python 側でも取れる。** 再現は `tools/fs_abi_bench.py`。
- **C / C# / Lua / Python が同じ 1 本の .dll を叩いて同じ答えを出す**ことを実測
  (`rust/fullseye_core/examples/`)。cdylib が吐くのはそのまま C ABI なので、
  **言語ごとのバインディングを書かない**。C は **clang(MSVC ABI)と gcc(MinGW)の
  両方**で建てて実走 —— MinGW から MSVC ABI の DLL を直リンクしても同じ答えになる。
  ヘッダは **C(`-std=c11`)と C++(`-std=c++17`)の両方**で `-Wall -Wextra` を
  無警告で通ることも門にした(顧客が組み込む先はたいてい C ではなく C++)。
  MSVC(`cl.exe`)は Build Tools のインストールが失敗して**未確認**のまま残している。
- ★★**8 件目 —— `fs_image_create` の引数がヘッダと実装でずれていた。** ヘッダは
  **8 引数**(第 5 が `fs_dtype_t dtype`)を宣言しているのに、Rust 実装も ctypes の
  3 箇所も **7 引数**で書かれていた。**C ABI の引数ずれは実行時に何の兆候も出さず、
  黙って別の値を掴む** —— それでも差分ファジング 60,000 ケース × 3 シードも
  変異解析 10/10 も全部緑だった。
  **理由: Python / C# / Lua はどれも FFI で宣言を「書き写す」ので、全員が同じ
  写し間違いをしていれば、互いに一致していることが検証にならない。**
  2 実装の差分テストは、両方が同じ写しから出発していると無力になる。
  見つかったのは **C から `#include` して呼ぶ例を初めて書いたとき** ——
  ヘッダを読む呼び手が 1 つあれば、コンパイラがその場で止める。
  直しは (a) Rust に `dtype` と `fs_image_dtype` を実装、(b) 4 つの呼び出し口を
  すべて揃える、(c) 機械検査 `tests/test_abi_signatures_match.py` を新設
  (ヘッダ vs Rust vs ctypes 3 箇所の**引数の数**を照合。C コンパイラがある環境では
  ヘッダが C として通ることも確かめ、無ければ正直に SKIP)。

**探針の無い op を 151 → 0 本にした回**(同日)。`tests/conftest.py` の探針バンクは
6 sort しか持たず、**901 op のうち 151 本(16.8 %)が契約ゲート 3 本(例外を投げない /
非有限を出さない / 決定的)を一度も実行されていなかった** —— ラチェットで本数だけ
凍結し「本来の直しは BANKS を全 in_sort へ広げること」と**自分で書いたまま 9 日**
放置されていた。その本来の直しを入れ、`points`(56)/ `signal`(27)/ `video`(16)/
`qimage`(11)/ `cimage`(9)/ `counts`(8)/ `lightfield`(8)/ `rgbimage`(6)/
`matrix`(4)/ `beatcube`(4)/ `keypoints`(2)の 11 sort を足した。形は推測ではなく
`backends_bridge._EMPTY_OF`(12 sort すべての正準の最小値)と `problems.py` の入力
生成器から取っている。**契約ゲートは 3,776 件になり、901 op 全部が実際に走る。**

★**そこで出た 2 件の赤で、私は一度「探針を削って緑にする」という誤りを犯した。**
`tb_mat_cond` が特異行列で `inf`、`tb_geodesic_distances` が非連結点群で `inf` ——
どちらも数学的に正しい答えなので、探針からその入力を外した。**が、`ops.py` には
`NONFINITE_IS_MEANINGFUL` という台帳が既にあり、その 2 op がちょうど載っていた。**
落ちていたのは op でも探針でもなく、**有限性ゲートがその台帳を見ていない**こと
だった。しかも同じ台帳の註には 2026-09-05 の教訓 ——「自分の probe では特異行列を
作っていなかったので `tb_mat_cond` を取りこぼした」—— が書いてあり、探針を外すのは
**その取りこぼしをわざと再現する**行為だった。探針を戻し、門が台帳を単一の正本と
して引く形に直した。

- ★**9 件目 —— 契約ヘッダが MSVC で警告になっていた。** `fullseye_abi.h` は BOM 無しの
  UTF-8 で em dash(`—`)を 24 個含んでおり、**MSVC は既定でシステムコードページ
  (932)として読む**ため `warning C4819`。顧客が `/WX`(警告をエラー扱い)で建てて
  いれば**そこで止まる** —— 契約ヘッダは顧客の C++ 製品に取り込まれる前提なので実害。
  `--` に置換して **ASCII のみ**にした(BOM を足す手もあるが、ASCII が最も移植性が高い)。
  門は clang / gcc / MSVC の 3 処理系 × C(`c11`)/ C++(`c++17`)で検査する。
  ★見つけ方も残す: 最初 `cl fullseye_abi.h` と**ヘッダを直接渡して rc=0 を得て
  「通った」と読みかけた** —— MSVC は拡張子で言語を決めるので、`.h` は
  「ソースファイルの種類は認識できません(D9024)」と**警告だけ出して何もせず成功する**。
  `#include` する小さな `.c` / `.cpp` を作って初めて検査が走る
  ([[feedback_ran_is_not_meaningful_output]] の 4 度目)。

- ★**10 件目 —— `tb_project` が画素座標を `image` と名乗っていた。** 実返りは
  (N,3) の点群に対する **(N,2) の像面座標**(実測: 入力 (160,3) → 出力 (160,2)、
  値域 16.0 .. 47.9 の画素座標)。`ops3d.py` の宣言は `image2d` だった。
  例外にならないのは `_sort_ok` が image に `ndim == 2` しか求めないので、
  **(N,2) が「幅 2 の画像」として黙って通る**から。image を名乗る限り、下流の
  閾値・合成・目標画像との差分に渡ると意味を失う。`keypoints`(像面上の (N,2) 点)
  へ直した。
  ★**同じ型の嘘を同じファイルで 2026-09-02 に既に直していた** ——
  `render` 節の `project_points` に「旧宣言 'image2d' は型の嘘で、pnp3d 側の
  'image2d' 宣言と噛み合って PnP を壊していた」と書いてある。兄弟一掃が
  **この 1 行にだけ届いていなかった**([[feedback_same_bug_class_recurs_check_siblings]])。
  見つけたのは探針を 151 op ぶん広げた副産物で、**門が届く範囲を広げると、
  古い掃き出しの取りこぼしが出てくる**。

- ★**探針の知識が 1 経路に届いていなかった。** `op_probe.OP_PROBE_OVERRIDE`
  (9 op の専用探針と「なぜ sort 既定では駄目か」の理由)を、
  `test_backends_typed_liveness` と `test_op_probe_ledger` は 2026-09-08 から
  引いていたのに、**`conftest.inputs_for` だけが繋がっていなかった**。探針を
  広げた結果 `tb_normals_to_egi` に sort 既定(位置の雲)が届き、「原点が零ベクトル
  になり拒否される」という**既に書いてある理由**を踏み抜いて赤くなった。
  `inputs_for(in_sort, op_name)` にして、契約ゲートの 4 経路すべてが同じ正本を見る。

- ★**`image` が 2 つの契約を兼ねていることを台帳に出した**
  (`ops.UNIT_RANGE_IS_NOT_THE_CONTRACT`、11 op)。探針が届いて初めて分かったのは、
  419 op が名乗る `image` の中に「[0,1] の絵」と「**物理量/生の大きさを運ぶ
  2 次元配列**」が混ざっていること —— `tb_project_spherical`(slant range、メートル)、
  `tb_project_cylindrical`(水平半径、実測 0 .. 715.0)、`tb_spectrogram`
  (unnormalised |rfft|。docstring が `2/win` で割るのを**誤りと名指し**している)、
  `tb_range_doppler_map`(生の FFT 振幅、`normalize=True` が既定でない)、
  `tb_keypoints_to_image2d`(**計数**画像)、`tb_cx_real` / `tb_cx_imag`(『raw, not
  clamped』)、`tb_cx_ifft`(負が信号)、`tb_lf_depth_from_focus` / `tb_lf_epi_slope`
  (符号つき EPI 傾き)、`tb_quat_norm`(『Raw / unnormalised』)、
  `tb_monogenic_phase` / `tb_monogenic_orientation`(**ラジアン**。docstring が
  `[0, pi]` / `[0, pi)` と明記し、`display=True` で [0,1] 版を返す道を持ちながら
  **既定を生の角度にしている**理由まで書いている)。
  **これは免罪符ではなく未決の記録**で、正しい決着は物理量の 2 次元配列に別の
  sort を与えること([[feedback_split_types_when_mixing_lies_silently]])。
  台帳が腐らないよう、**載っている op が実際に [0,1] を外れること**を検査する門を
  同時に置いた —— 直って範囲に収まったら門が落ちて台帳から外させる。
  ★その門自身を**壊して確かめた**: [0,1] に収まる実在の op(`gaussian`)を偽の
  免除として入れると狙った表明で落ちる。最初 `gauss` で試して落ちたのを合格と
  読みかけたが、落ちた理由は「そんな名前の op は無い」で、検査したい経路は
  1 行も走っていなかった([[feedback_ran_is_not_meaningful_output]] の 5 度目)。

- **探針の網羅が本当に効いていること**: `PROBELESS_OPS_BUDGET = 0` のまま、
  契約ゲート `test_op_contracts.py` は **3776 passed / 2 skipped**。

- ★**MCP(Model Context Protocol)サーバの PoC**(`fullseye/mcp/`、
  `py -3.11 -m fullseye.mcp`)。stdio / JSON-RPC 2.0、protocol `2025-06-18`。器は
  llmesh の stdio サーバから借り、tool は **3 つだけ**(`fullseye_search_ops` /
  `fullseye_op_help` / `fullseye_catalog_coverage`)—— 918 op を 918 個の tool に
  しない(RAD: TheMCPCompany は 18,000 tool を生やして「retrieval 無しでは使えない」と
  実測した)。fail-closed: 未知の tool / method / op 名 / 型違い / 範囲外 / 余計なキーは
  すべて理由つきで拒否し、近い名前に黙って倒さない。`structuredContent` が 512 KB を
  超えたら落とすが、**落としたと本文と `_meta` に書く**。
  検証は **subprocess で本物の stdio を往復**させ(関数直呼びは配線バグを隠す)、
  stdout にプロトコル以外の 1 バイトも無いことまで見る(27 tests)。
  ★最初の 23 件緑は**テストのヘルパの引数名衝突で subprocess の往復が 1 度も走って
  いない**まま緑だった。走らなかった検査は無いのと同じ。
  ★「近い名前」が typo で必ず空になる欠陥(部分一致の流用)も、実往復で出た。
- ★**カタログは 5 層**(index 918 / registry 901 / ledger / note 1939 / facade 992)。
  索引だけ見る検索は **facade に実在する 541 関数を構造的に隠す**。さらに 4 層で
  「どこにも無いノート」が 480 枚残り、残骸かと思ったら **480 / 480 が
  `fullseye.ledger` で解決**した(型付き台帳。`tb_project` ↔ `project` のように
  接頭辞が違う)。「無い」と言う前に全層を引く。被覆は tool で LLM にも見せる。
- **索引 918 − レジストリ 901 = 17 は n-ary 層**(`abs_diff_image` … `union2`)。
  `fullseye.apply` はリストを受けて n-ary を走らせるので実行はできる。
- ★**MCP 段取り 2 + 3: 画像を扱う 5 tool**(`fullseye_list_samples` / `fullseye_load_image` /
  `fullseye_apply` / `fullseye_pipeline` / `fullseye_inspect`、計 8 tool)。
  画像は `fullseye://img/<sha16>` の**ハンドル**で行き来し、LLM はバイト列を見ない。
  代わりに返り値が**数値統計 + 判定 + 劣化台帳**を必ず運ぶ(TRIZ #25 セルフサービス:
  「意味のある出力か」は画像処理の問いなので fullseye 自身が数値で答える)。判定は
  `ok / constant / flat / saturated / nonfinite / out_of_range / empty` で、**必ず生の数値と
  併記**(言葉だけだと判定器が中身を見ていなくても「健全」と言える)。免除は
  `NONFINITE_IS_MEANINGFUL` と `UNIT_RANGE_IS_NOT_THE_CONTRACT` を正本として引く。
  判定が ok でないときだけ入出力対比の 96 px 小図を `resource_link` で**自動昇格**
  (時間分離 / #22 災い転じて福)。パイプラインは**走らせる前に**型連鎖を検査し、strict は
  失敗した段で止まり、小図は**最初に割れた段**の 1 枚だけ。既定は strict
  (`on_error="raise"`)、`allow_degraded=true` で fail-soft を許すと `degraded` に必ず載る。
  サンドボックス: 既定の根は同梱サンプルだけ、`FULLSEYE_MCP_ROOT` で追加、`..` と
  シンボリックリンクは `realpath` で潰してから比べる。`--demo` が Quickstart で、
  テストからも走らせる(貼る前に実行)。docs: `docs/MCP.md`、`docs/INTEGRATION.md` に
  MCP と C ABI(多言語)の節、README に 2 つの入口。
  ★作りながら拾った欠陥 3 つ: `HandleStore(thumb_dir=…)` がディレクトリを作らず小図の保存で
  落ちる / **二値の region を「飽和」と判定して小図を昇格**(0/1 は region の契約。`--demo`
  で発覚)/ 判定の順序で `ones + inf` が「定数」、`0..715` が「飽和」になる(非有限 → 定数 →
  範囲外 → 飽和 → 平坦、の順に)。テスト 66 件(実 stdio 連鎖、根の外・型不一致・strict
  拒否・昇格 4 条件・小図を開いて高さと非黒)。

- ★**CI が赤だった原因を 3 つ潰した**(2026-09-15)。
  1. **packaging 門が `pyproject.toml` を誤読していた。** `_py_modules()` は非貪欲の
     ``\[(.*?)\]`` でリストを切り出しており、リスト内コメントの
     `([[feedback_gate_must_stand_where_the_accident_happens]])` の `]]` で止まって
     **348 本のうち 50 本しか読めていなかった**。手元では「200 本超が wheel から落ちる」、
     CI(コメント追加前の pyproject)では「5 本」—— 同じ門が環境で 40 倍違う数を出す。
     wheel を実際に開いたら root .py は **347 本入っていた**。門を壊したのが「門は事故の
     起きる場所に立てる」を引用したコメントだったのは皮肉。コメントを落としてから
     切り出す形にし、tomllib(3.11+)と同じ答えになることを検算する門を足した。
  2. **`_PENDING_EXPOSURE` の 33 行が全部届くようになっていた。** 門自身が「この表から
     行を消すこと」と 33 件を挙げていたので消した(表は空で残す)。
  3. **`tests/test_packaging_subpackages.py` の `import tomllib` が 3.10 の収集を止めた。**
     `test_suite_hygiene` の `NEEDS_GUARD` に `tomllib` は**載っていた**のに、push 前に
     対象テストだけ回して全スイートを省略したため門が走らなかった(CI py3.10 が約 10 分で
     failure —— 前回の 1 時間 14 分より速すぎるのが兆候)。**門を作っても回さなければ無い。**
     import を関数内の try に移し、門は BOM 無しの偽違反ファイルで壊して確かめた
     (最初 PowerShell の `Set-Content -Encoding utf8` が BOM を付け、門が「構文エラー」で
     落ちたのを合格と読みかけた —— 同じ形の偽合格、今夜 3 度目)。
  設計判断集は ★ コメントをソースから拾うので、★ を書くたびに古くなる。commit の
  直前に `tools/gen_design_notes.py` を回すのを手順にする。

### 分かっているが直していないこと

- ★**別名を共有する op の 50 組が、探針 2 枚 × つまみ 3 点で出力がビット一致**
  (2026-09-15、MCP カタログの副産物。別名共有は 68 組、例外で測れなかった op は 0)。
  `gauss_filter` ↔ `gaussian`(別の関数オブジェクト、出力は同一)、`count_obj` は
  3 op(`blob_count` / `count_contours` / `count_obj`)、`fill_up` も 3 op。
  2026-09-02 の掃き出しは**同名** 4 組を畳んだもので、**別名・同出力**は対象外だった。
  `zoom_image_size` の「3 つとも同じ実装」を欠陥として直した前例(`ops.py:730`)は
  あるが、短い名前(`gaussian` / `median` / `invert`)が進化やサンプルの都合で**意図して
  残した別名**かは判断が要る。レジストリを触ると候補表・進化の再現性・公開記事に
  波及するので、**測って報告に留めた**。探針 2 枚での一致は強い兆候だが証明ではない。
- **MCP サーバは pip 版から起動できない。** カタログの正本 `docs/OP_INDEX.json` と
  知識層 `docs/ops/**/*.md` は wheel に入っていない(入るのは
  `studio_assets/op_help/*.html`)。wheel を一時 venv へ入れてリポジトリ外から
  `-m fullseye.mcp --coverage` を起動したら、`CatalogError: docs/OP_INDEX.json が無い`
  で**理由つきで止まった**(2026-09-15 実測。黙って空のカタログにはならない)。
  直すなら、索引と frontmatter だけを小さな JSON にして `fullseye/` の package-data へ
  同梱し、本文は html に落とす。この PoC は開発 checkout 前提。
- ★**`fullseye/mcp/` は最初 wheel から落ちていた。** `[tool.setuptools] packages` は
  明示列挙で、サブパッケージを自動では含めない。修正前に wheel を作ると
  `fullseye/mcp/*` は **0 エントリ**、`fullseye.mcp` を足すと 4 エントリ(実測)。
  `tests/test_packaging_subpackages.py` がディスク側から数えて再発を止める。

- **n-ary 層の 17 op にノートが無い**(`add_image` `sub_image` `mult_image` `div_image`
  `abs_diff_image` `min_image` `max_image` `convol_image` `bit_and` `bit_or`
  `difference` `intersection` `union2` `symm_difference` `reduce_domain`
  `overpaint_region` `paint_gray`)。`imgops_nary` の多入力 op で、`OP_INDEX.json`
  には載る(tier=`nary`)が `docs/ops/` にノートが無いため、**RAG コーパスから引けない**。
  ★見つけ方も記録しておく: `ops.REGISTRY`(899)だけを見ると「欠落ゼロ」に見え、
  一度そう結論して間違えた。層をまたいで数えて初めて出る
  (memory `feedback_search_all_tiers_before_declaring_a_gap`)。

## 0.1.10 — 2026-09-06

**PoC シリーズが道具の穴を掘り当てた回。** 真値を作れる実問題を **53 本**解いて、
誤差・ゼロ点・壊れる境界を数字で出した。その過程で出た不具合をここにまとめる。
PoC そのものは `examples/poc_*.py` にあり、**53 本すべてが `PASS` で終わる**
(門 `tests/test_poc_scripts_run.py` が毎回実際に走らせる)。

**PoC シリーズはこの版で生まれた**(0.1.9 の tree には `examples/poc_*.py` が
1 本も無い)。53 本の分野は、時系列を 3-D として測るもの
(粒子追跡・成長タイムラプス・ひずみ履歴・到達時刻面・交通量)、産業検査
(バーコード・溶接ビード・歯車・繊維配向・ひび割れ幅・織物欠陥)、生物医用
(血管網・創傷面積・核の倍数性)、環境天文(全天雲量・水位・海氷・太陽リム減光)、
撮像品質(迷光・モアレ・熱ドリフト)。

**この回の通し主題**は「**向きの逆な 2 つの失敗は打ち消し合い、まとめた 1 つの
数字はそのときいちばん良く見える**」。粒度分布・モアレ・雲量・溶接ビード・
海氷・太陽リム・タイムラプスで**独立に同じ形が出た**ので、道具の性質ではなく
測り方の性質だと分かる。どの PoC も壊れ方を別々に数え、対照群で原因を分けている。

### 索引・ヘルプ・op ごとの図(2026-09-06〜07)

* **索引 docs/README*.md(6 言語)から全文書へ辿れるようにした**。数えたら
  op ノート 1,842 本・族ガイド 48 本・記事 40 本が入口から 1 本も辿れなかった
  (31/74 → 2,040 文書すべて)。オペレータ節・PoC 節・ドキュメント地図・記事の棚を
  生成し、`tests/test_docs_index_reachable.py` が 6 言語すべてを出発点に到達性
  100 % / リンク切れ(画像・HTML の img も)/ 大文字小文字 / 中身の量を見る。
* RAG の機械可読入口 `docs/OP_INDEX.json` が **538 op(1 か月前)**のままだった →
  902 op / 19 sort に再生成し、生成物と全一致で守る。`_all_ops()` が nary 層の
  import 失敗を握り潰していたのも外した。
* **Studio ヘルプに op ごとの「入力 → 出力」の図と、その場で走るパイプライン**
  (`sample:` / `run:`)を載せた: 724 / 885 op(`tools/gen_op_figures.py` が実際に
  走らせて通ったものだけ。型が画像から届かない 161 本は理由をノートに明記)。
  ノート(RAG 側)にも同じ図と ```` ```program ```` ブロック。図中の文字は短い
  英語のみ、説明は 6 言語の対訳表。
* ヘルプ 11,854 ページを実読: **Markdown が生のまま出る 60 ページ** → 0
  (`opdocs._inline` がコードスパンをリンクより先に切っていた)。
* ★図が見つけた不具合: `smooth_contours` が `np.convolve(…, "same")` のゼロ埋めで
  輪郭の両端を原点へ最大 50 px 引きずっていた(平均 0.34 px で数値テストは素通り)。
  端の値で埋めるよう修正 + `tests/test_smooth_contours_endpoints.py`。

### 直した不具合

* ★**`write_image` が uint8 を渡すと真っ黒な絵を書いていた**。型を見ずに
  `v * 255` していたので、numpy の弱いスカラー昇格(NEP 50)で **uint8 のまま
  掛け算が回り、255 を超えた値が折り返して**いた。例外も警告も出ないので、
  書いた本人が画像を開くまで気づけない。`uint8` / `uint16` / その他の整数を
  それぞれ正しく扱うようにした。float [0,1] の従来の道は変えていない。

* ★**FBP が質量を保存していなかった**(−3.34 %)。ランプフィルタを `|f|` で
  作ると `rfftfreq` の第 0 ビンがちょうど 0 になり、**各投影の平均を丸ごと
  引いていた**。引く量は `sum(P)/n_pad` なので、誤差が検出器数ではなく
  **FFT のパッド長**の関数に見えていた(363 本と 511 本はどちらも 1024 へ
  パッドするので同じ値になる)。Ram-Lak の空間インパルス応答から作り直して
  質量誤差 **−3.304 % → +0.013 %(250 倍)**、真値との RMSE も 0.03817 →
  0.03680 と下がった。「検出器を細かくすると収束する」と書いてあったのは
  収束ではなく DC の取りこぼしで、いま 363 本と 727 本は同じ値を返す。
* ★**「回転不変」と書いてある FPFH が回転不変でなかった。** 数式ではなく
  下請けの `estimate_normals` が原因で、PCA の第 3 固有ベクトルは**符号が
  任意**。点群を 90 度回すと 42.4 % の点で裏返り、記述子が `max|diff| = 7.3e+02`
  動いていた(法線の向きの線自体は正しく、`|cos|` は全点 1.0000 なので
  法線を検算しても気づけない)。向き付き法線に切り替えて `1e-12`。
* ★**PPF も同じ穴だった。** 鍵の一致率が 0/37/90/143 度で 100 / 73.6 / 69.4 /
  67.2 % → **すべて 100 %**。加えて既定の `dist_step` が**軸平行境界箱の対角**
  由来で、同じ箱を回すと 1.2333 と 1.5735 で 28 % 動いていた。凸包の直径
  (回転不変、50000 点でも 7.1 ms)に置き換えた。
* ★**`obb` が 20000 点で 3.7 秒**かかっていた。`np.linalg.svd(P - c)` の既定
  `full_matrices=True` が `(N, N)` の U を **3.2 GB** 確保して捨てていた。
  `full_matrices=False` で **0.876 ms(4263 倍)**、Vt はビット一致。10 万点なら
  80 GB で落ちていた。**同型が兄弟に 5 つ**(`pcseg` 2 か所・`measure`・`ops`・
  `camera`・`pnp3d`)あり全部直した。一律には直せない(横長行列では `Vt[-1]` の
  意味が変わる)ので、門は「中心化した点群の形」だけを対象にしている。
* **天空率が 513x513 で 41.9 秒**だった。地平線走査を fancy index からスライスへ
  書き直して、**結果がビット一致のまま 27〜40 倍**。
* **軸受の突出度が狭帯域で順序を逆転していた**(純雑音 11375 対 本物の欠陥
  9433)。近傍中央値による `local_prominence` / `local_noise_floor` を
  `envelope_spectrum` と `order_spectrum` に追加。既存の 2 値は意味を変えず残した。
* **DEM の地心座標 op 2 つが宣言と違う型を返していた**(`dem_geodetic_to_ecef` が
  スカラ入力で `(3,)`、`dem_geocentric_grid` が `coordgrid` でなく `pointmap`)。
  追加した日にファザーを回していなかったのが原因。

* ★**大津のしきい値が入力の値域で変わっていた。** `ops._otsu` が
  `np.clip(v, 0, 1)` してから `[0,1]` 固定の 256 ビンで数えていたので、
  **0..255 の float(8 bit 相当。まったく普通の入力)を渡すと全画素が飽和し、
  「全画素が前景」を返していた** —— 正解との IoU が **1.0000 → 0.2578**、
  警告も例外も無し。大津のしきい値はアフィン変換に等変であるべきなので
  これは仕様ではない。同じ 1 行が `ops._equalize`(CDF が全部 1 になり
  平坦化が恒等に化ける)と `backends._u8`(**backends.py だけで 23 op が
  通る**)にもあり、まとめて直した。値域が `[0,1]` の中にある入力の結果は
  **1 ビットも変えていない**(範囲外のときだけ実データの範囲を使う)。
  門は `tests/test_value_range_saturation.py`。
* ★**配布しているのに公開経路のどこからも呼べないモジュールが 95 個・
  関数 804 本あった。** `fourierdesc`(楕円フーリエ記述子)・`imagemorph`
  (TPS/区分アフィンのワープ)・`measuring1d`(1-D 測定)・`scale`(大画像の
  タイル処理)は、**専用テストで 7/7・6/6・6/6・6/6 が実際に呼ばれている**のに
  `fullseye.<名前>` にも `.ledger` にも `.op` にも一つも出ていなかった。
  `docs/ops` の drift 検査も op→example のカバレッジも**すでに登録された op**
  を数える門なので、登録されなかったものは母集団にすら入らず全部緑のまま
  だった。門を `tests/test_public_reachability.py` に立て(3 通りの壊し方で
  発火を確認)、まず `fourierdesc` + `imagemorph` を台帳に載せた。

* ★**カラー画像を「3 本目の空間軸」として扱う op が 89 本**(image 78 + region 11)。
  `_NDIM_OK["image"] = (2, 3)` が 3-D をわざと通しているのに、中の実装は
  `ndimage.*` を素通しするので `(H, W, 3)` が「高さ 3 の体積」として畳み込まれ、
  **近傍演算が色を跨ぐ**。882 op を因果の形で全数計測した(R と G は両方の入力で
  0 と 1 を含むよう固定し、**B の中身だけ**を (0,1) の内側で変えて R の出力が
  動くかを見る —— 正規化が全体の最大で割るので min/max を動かさないのが要)。
  **既定の数値は 1 つも変えていない**: `on_error="raise"` のときだけ拒否し、
  既定では台帳に記録して見えるようにした。カラーに対して**正しい呼び方が
  現時点で存在しない**(まとめると混ざり、チャネルごとだと自己正規化が比を壊す)
  ので、契約の 3 択を `docs/KNOWN_ISSUES.md` §34 に置いた。
  門は `tests/test_channel_axis.py`(台帳を信じず毎回測り直す)。

### 増えたもの

* ★★**2-D の連結成分解析(blob analysis)を足した**(`blob2d.py` 7 op、台帳
  `opsblob`、`fullseye.ledger.blob_*`)。しきい値のあとの定番の連鎖 ——
  **物体に切る → 物体ごとに測る → 条件で選ぶ** —— が 3 層のどこにも無かった。
  `label_components` / `region_props` / `vol_label` / `vol_region_props` は
  **3-D 専用**で 2-D を例外で拒否し、`circularity` / `eccentricity` /
  `area_center` / `select_shape` は**進化 op**(画像 1 枚 → スカラ 1 個)。
  `ndimage.label` は op の実装の中に 20 か所以上あるが、どれも結果を画像か
  スカラに畳んでから返すので**利用者からは存在しなかった**。
  * `blob_label`(4/8 連結)/ `blob_features`(物体ごと 19 項目)/
    `blob_select` / `blob_select_largest` / `blob_region` /
    `blob_boundaries` / `blob_overlay`。
  * **周長は数え方を 3 つ測ってから選んだ。** 半径 40 px の円板(真値
    251.33 px)で、境界画素を数えると 316(+25.7 %)、Serra の重みは
    263.8(+4.95 %、大きさによらず一定)、Crofton の 4 方向は 252.8
    (+0.56 %)。円形度が 0.908 で頭打ちになるか 0.988 まで届くかがここで
    決まる。**軸に平行な多角形では逆に −6.6 % 小さく出る**ことも書いてある。
  * **`solidity` の分母は凸包を塗り直して数える。** 多角形の面積で出すと
    凸な物体でも 0.977 か 1.025 になり 1 にならない。凸包は Qhull ではなく
    monotone chain を自前で持つ(153 物体で 74.1 ms → 19.4 ms)。
  * 新しい型語彙は `labels2d` の 1 つだけ。`mask` の述語には当たるが、
    **マスクを `blob_features` に渡すと 2 個の細胞が 1 物体として測られ、
    2 つの中心のあいだに重心が出る** —— 例外にならず静かに嘘をつくので、
    bool は直し方つきで拒否する。
  * ガイド `docs/ops/blob/guides/blob_analysis.md`、門 `tests/test_blob2d.py`
    (47 件)。使った PoC = `examples/poc_particle_sizing.py`(粒度分布)。

* ★★**PoC を実際に走らせる門を足した**(`tests/test_poc_scripts_run.py`)。
  この日まで `examples/poc_*.py` を**実行するテストが 1 本も無かった** ——
  登録と実体の一致(`test_examples2d`)と、図の配線の静的検査
  (`test_example_figures`)しか無く、**看板作品が誰にも走らされないまま
  置かれていた**。結果として **4 本が exit 1 のまま気づかれずにいた**。
  4 本ともこの repo が自分で仕掛けた「記録した穴が塞がったら鳴る」assert で、
  仕掛けは正しく鳴っていたのに鳴らす人がいなかった(fpfh の回転不変 /
  `disparity_subpixel` の divide 警告 / measuring1d の到達性 / FBP の質量)。
  31 本を直列に走らせると 425 秒、6 並列なら **85 秒**。セッション用
  フィクスチャで一度に並列実行し、各 PoC はその結果を見るだけにしてある。

* ★★**例が図を出せるようになった**(`examplefig` + Studio の Figures タブ)。
  ユーザーの指摘 3 連(2026-09-06)——「Studio 上で動くような PoC になってる?」
  「表は Excel にコピーできるといいね」「図を右クリックしてクリップボードに
  コピーできるといいね」。それまで PoC 31 本は Studio の 2-D Examples に
  載っていて Run も編集もできたが、**出力がテキストの表だけ**だった。
  * `FULLSEYE_FIGURE_DIR` があるときだけ書く —— **未設定なら完全に無処理**で、
    既存の PoC の数値も速度も 1 ビットも変わらない(門つき)。
  * 図は**すべて fullseye 自身の annotate 族**で組む(`annotate_figure_grid` /
    `plot_series` + `axes_transform` / `text_box`)。外部の作図ライブラリは入れない。
  * 表は PNG に加えて **CSV(BOM つき)と TSV** を並べて置く。Studio の
    「Excel 用にコピー」はタブ区切りをクリップボードへ置くので、貼るだけで
    セルに展開される。BOM は Excel が UTF-8 を cp932 と誤読しないため。
  * Studio の Figures タブは図を並べ、**図そのものを右クリック**すると
    画像コピー / PNG 保存 / Excel 用コピー / CSV 保存 / 説明コピーが出る
    (ボタン列にも同じものを置いてある)。図を出さない例では
    「この例は図を出しません」と明示する —— 空白のまま黙らない。
  門は `tests/test_example_figures.py`(13 件。実際の PoC を**別プロセスで
  2 回**走らせて、環境変数の有無で出力が変わり、どちらも exit 0 であることまで見る)。

* ★**`mueller_apply` が画像に効くようになった**。``(..., 4, 4)`` と
  ``(..., 4)`` を broadcast で受ける(``(H,W,4,4) x (4,)`` も
  ``(4,4) x (H,W,4)`` も可)。それまでは 4x4 と 4 ベクトル 1 組しか通らず、
  **画素ごとに位相差の変わる系(光弾性がまさにそれ)を組むには
  (H,W,4,4) の掛け算を呼び手が手書きする**しかなかった
  (`examples/poc_photoelasticity.py` が実際にそうしていた)。
  4x4 そのものは正しい —— 暗視野円偏光ポラリスコープを組んで教科書の
  ``I = sin²(δ/2)`` と 125 通りで最大差 **2.2e-16** —— なので足りないのは形だけ
  だった。実現可能性の検査は**画素ごと**に行い、1 点でも破っていれば
  数と最悪値を挙げて場ごと拒否する。従来の (4,4) x (4,) の道は 1 行も変えていない。

* ★**DIC(デジタル画像相関)の 3 op**(`dic.py`、台帳は `opspiv` へ相乗り)。
  PoC `examples/poc_dic_strain.py` が「サブセット相関の op が無い」と書きかけて
  **既存の PIV 23 op を見落としていた**(検索の不具合。下の項)。測り直した結果、
  相関器も合成器も既にあり十分速く正確だったので**作らなかった**。本当に
  欠けていた 3 つだけを足す:
  * `strain_from_displacement(u, v, window, method)` —— `window` と `method` に
    **既定を置かない**。`piv_strain_rate` は剛体回転 2 度で **+1218 µε**(真値 0)
    を返す —— docstring の「剛体回転では 0」は**線形化した流体の回転**でしか
    成り立たず、DIC が測る有限回転では成り立たないため。Green-Lagrange なら
    代数的に厳密 0(実測 5.3e-14〜6.5e-13)。ただし実測では勾配の誤差を拾って
    悪化する場合があるので、**どちらかを既定にしてはいけない**。
    窓最小二乗にしたことで散らばりも 136.9 → 12.4 µε(**11 倍**)。
  * `correlation_quality(ref, cur, flow, info)` —— **相関器ではなく採点器**
    (piv でも optical flow でも demons でも使える)。`info["peak_ratio"]` は
    貼り替えた領域を分離できない(内 1.184 / 外 1.329)が、ZNCC 係数なら
    0.100 / 0.999。`>= 0.8` で切ると変位の RMS が 1.9122 → **0.0036 px**。
  * `speckle_quality(img)` —— 平均輝度勾配(MIG)・被覆率・平均斑点径。
    同じ推定器でも粒径で偏りが 20 倍変わるのに、撮影時の判定指標が無かった。
    (`speckle_filter` は SAR のデスペックルで別物。)

* ★**`op_find` が語幹と複数語で引けるようになった**(`opassist.find`)。
  それまでは**素の部分一致**だったので、`op_find("correlation")` は 5 件返すのに
  **`piv_cross_correlate` が入っていなかった** —— "correlation" は
  "cross_correlate" の部分文字列でも、その逆でもないため。実害が出ている:
  DIC の PoC を書くときこれで「相関の op は無い」と結論し、既にある
  **PIV 23 op と同じものを作りかけた**。直した内容は 3 つ:
  (1) 共通接頭辞 5 文字以上を同じ語幹とみなす。ただし**残りが屈折語尾**
  (`ion`/`e`/`ing`…)であることを要求する —— 長さだけで見ると
  "median"/"medial"(共通 "media" が 5 文字)が繋がってしまう。
  (2) 複数語のクエリを語に分けて按分する(以前は句全体が含まれないと 0 件。
  "subpixel displacement" がその例)。
  (3) 語の重みを**語幹一致した op 数**の逆対数にする。素の出現数だと
  "strain measurement" が `add_metrology_object_*_measure` を
  `piv_strain_rate` より上に置く("measurement" は op 名に 1 度も出ないが、
  語幹一致する "measure" は 60 以上に出る)。
  点は部分一致より必ず下なので**既存の並び順は変わらない**。
  当たらない問い合わせが空のままであることも門にしてある
  (`tests/test_opassist.py` の 6 件)。

* **`fullseye.op`** —— 進化する 2-D op 882 個を属性で呼ぶ入口。それまで
  `dir(fullseye)` の 1092 名前と**3 つしか重ならず**、補完でも `op_find` でも
  「erosion」に一件も当たらなかった。
* **`fullseye.ledger`** —— 型つき台帳 894 op すべてを属性で呼ぶ入口。直下に
  出ていたのは 499 個だけで、残り 395 個は `op_run` からしか届かなかった。
* **`shapestats` 族(16 op)** —— 形の**群**を比べる層。Procrustes / 一般化
  Procrustes / 平均形状 / 形態 PCA / Mahalanobis / 正中面 / 符号つき面距離。
  比較形態学(頭蓋・骨・歯)と「設計 CAD の無い部品を個体群と比べる」検査の
  両方に効く。
* **`measure1d` 族(14 op)** —— 測定線・測定モデルによるサブピクセル計測。
  `measuring1d` 6 + `metrology` 8 で、**公開経路のどこからも呼べなかった**もの。
  同じ日に埋もれていた `mosaic` が壊れていた(`bundle_adjust_mosaic` が 36 枚中
  30 枚を単位行列で返す)ので、**出す前に PoC で実地評価**した ——
  結果は **14/14 動作**、ゼロ点比 41 倍、スロット幅 50.50 px の偏り −0.5000 →
  **−0.0113 px**、合成不確かさ 0.0196 px = 0.245 µm。ファザー到達 14/14。
  出す前に分かった注意 5 件(斜め測定線に cos 補正が無い / エッジ間距離÷PSF 幅が
  3.09 を切ると必ず大きく出るのに失敗を返さない / 縁の定義で 16 px 動く /
  `measure_pairs` が極性の順序を問わない / `metrology` の矩形が往復しない)は
  族ガイドに実測つきで書いた。
* **`roughness` 族(6 op)** —— 表面粗さ。Sa/Sq/Sp/Sv/Sz/Ssk/Sku/Sdq/Sdr と
  1-D の Ra/Rq/Rz/Rt、ISO 16610-21 のガウスフィルタ、格子のままの形状除去、
  規約を引数で明示した PSD、そして**解析 Sq を一緒に返す合成器**。
  粗さ検査に真値を用意する手段がこれまで無かった(実測で `|std/analytic - 1|`
  最大 2.2e-16)。`surface_params` は帯域未処理の配列を fail-closed で拒否する
  —— 生の rms を Sq と呼ぶと 20 倍間違うため。ファザー到達 6/6。
* **`shape2d` 族(13 op)** —— 2-D の形を記述して写す層。楕円フーリエ記述子
  7 本(`elliptic_fourier` / `invariants` / `reconstruct` / `normalize` /
  `descriptor_distance` / `fourier_smooth` / `from_xld`)と、ランドマーク駆動の
  ワープ 6 本(`warp_tps_image` / `warp_piecewise_affine` / `morph` /
  `morph_sequence` / `blend` / `add_frame_corners`)。**新規実装ではなく、
  届いていなかった既存実装を公開経路に載せたもの**。ファザー到達 13/13。
* **`orientation_rank_ratio`**(`camera_calibration`)—— 視点の向きが内部
  パラメータをどれだけ拘束しているか。再投影誤差は配置の良し悪しを映さない
  (板の傾きだけで再投影 RMS 比 1.00 倍のまま fx 誤差が 281 倍)。
* **`margin`**(`detect_reflection_symmetry` / `detect_rotational_symmetry`)
  —— 候補が団子なら選択はくじ引き、を数字で言えるように。

### 書き直した約束(実装ではなく記述の誤り)

* `csi_design` の `max_z_step_um` は**拒否の境界であって運転点ではない**。
  雑音ゼロで推奨 0.075 µm の RMSE 0.26 nm に対し、上限手前の 0.14 µm で
  134.6 nm(**500 倍**)。しかも唸りなので単調ではない(0.1499 µm は 18.4 nm)。
* `drizzle_resample` の入力→出力座標規約を明記(`out = in*scale + (scale-1)/2`)。
* `motion_magnify` の `linear_regime` は**両方向に誤る**。`reference_coherence`
  を読むこと。
* `jpeg_ghost_quality` の argmin 読み出しは、合成後に 1 度保存すると定数地図に
  なる。`noise_inconsistency_map` は縁に −7.6 % の系統偏差がある。
* Zhang の退化検出は**歪みと板の横移動が揃うと発火しない**(しきい値では
  直せないので、比を返して後段の門に原因を言わせる形にした)。

**多コア機ほど遅かった回。** 「SVD 系の op が遅い」を追ったら、原因は
アルゴリズムではなく BLAS のスレッド数だった。ついでに、直したら
**機械をまたいだ再現性まで上がった**。

### 行列分解のあいだだけ BLAS のスレッド数を絞る(`fsthreads`、既定で有効)

OpenBLAS も MKL も既定でスレッド数を論理 CPU 数から決める。行列積ではそれが
正しく、24 スレッドは 768x768 で 5.8 倍速い。ところが **LAPACK の分解では
一度も勝たなかった** —— svd / eigh / qr / pinv の 4 種 x 7 サイズで、24 スレッドが
勝った升目が 1 つも無い。分解の中の行列積が小さすぎて、同期の費用が計算量を上回る。

```
np.linalg.svd(n x n)   1t 対 24t     24 論理 CPU / OpenBLAS 0.3.31
  n=48    0.165ms  対  0.651ms   (3.9 倍)
  n=96    0.650    対  2.217     (3.4 倍)
  n=1024  351.7    対  868.8     (2.5 倍)
参考: 行列積 768x768 は逆の傾き(1t 14.0ms / 8t 2.4ms)
```

実効: `dc_rpca_lowrank`(128²)が **49.8ms → 12.3ms、4.04 倍**。この op は画像を
64x64 に落としてから ALM を最大 60 回まわす作りで、スイート 1 回の分解時間
31.4 秒のうち **30.7 秒(98%)をここ 1 箇所**で使っていた。

止めたい・固定したいときは `FULLSEYE_BLAS_THREADS=off` / `=1`。
利用者が自分の numpy コードを絞るなら `with fullseye.blas_threads(1):`。

### 上限は行列の**短辺**で決める —— 平均ではなく最悪値で選んだ

(m, n) の格子 92 升(svd と lstsq、**2 の冪を外した寸法**)で、規則ごとに
「その規則だけで段を決めたときに失う時間」を測った。

```
規則                          失う時間   1.2 倍を超える升目   最悪
何もしない(24t のまま)          3975ms       79/92 升        19.91x
短辺 <512:1 <1024:4 else:8       303ms        5/92 升         1.41x   <- 採用
要素数 <512:1 <1024:4 else:8     235ms       14/92 升         2.50x
長辺 <512:1 <1024:4 else:8       241ms       ---              3.89x
```

**合計では要素数と長辺が勝つ。それでも短辺を採った。** 合計の差 68ms より、
最悪値の差のほうが重い —— 4 倍の後退は障害報告になり、1.4 倍はならない。

`16384x3` の最小二乗は「大きい行列」ではなく幅 3 の QR である、というのが
短辺で見る理屈。長辺で選ぶと `(16384,10)` で 1.6 倍損をする。

### `set_system` に載せられなかった(表の設計が拒否した)

当初の案の 1 つは `set_system` に明示ノブを足すことだったが、**`fssystem` の表が
これを受け付けない**。あの表に載せられるのは「厳しくする方向のみ」か
「数値に一切影響しない」パラメータだけで、`tests/test_fssystem.py` が機械で
強制している。スレッド数は下位ビットを動かすので条件を満たさない。
速さのための設定を意味論の表へ混ぜると、表が「検査を切る設定」の入口になる ——
それがあの表のいちばん避けたかったことなので、別モジュールに置いた。

### 副産物: 再現性が上がった(緩める変更ではなかった)

スレッド数が変わると縮約の順序が変わるので、分解の結果は下位ビットで変わる
(`svd(64x64)` の 1t 対 24t は bitwise 不一致、最大差 3.6e-16)。スレッド数は
論理 CPU 数から決まるので、**何もしない状態のほうが機械ごとに違う値を出していた**
(4 コアの CI と 24 コアの開発機)。上限を固定したことで、そこが揃う方向に動いた。

### 絞り忘れを機械で数える門

仕組みを足しただけでは、経路のほとんどが素通しのまま緑になりうる
(同型のラッパ 24 家族のうち 1 つしか通っていなかった前科がある)。
`tests/test_blas_thread_discipline.py` はレジストリを実際に流し、**上限の外で
走った大きい分解**を場所ごとに数えて台帳と両方向で突き合わせる。
壊して確かめてある —— `FULLSEYE_BLAS_THREADS=off` にすると
`backends_decomp.py:_rpca` を名指しで落ちる。「何も観測しないまま緑」を防ぐため、
観測件数の下限も併せて固定した。

### 依存に `threadpoolctl` を追加

BSD-3 / 純 Python / 依存ゼロ / 約 40 KB。読み込み済みの BLAS を見つけて上限を
掛ける、移植性のある唯一の方法。無くても fullseye は動く(この層が静かに
no-op になるだけ)が、多コア機は上の遅さを払い続ける。自前で OpenBLAS の
ハンドルを探すのは、まさにこのライブラリが解いている壊れやすい仕事なので借りた。

### 直した回帰(0.1.9 で自分が入れたもの)

`tests/test_g1_policy.py` が落ちていた。0.1.9 で配布物からローカル絶対パスを
外したとき、シーン XML の既定が空になったのに、テストが `xml=` を渡していなかった。
**CI は資産が無くて skip するので、この失敗は手元でしか見えなかった。**
サンプル `examples/g1_policy_staged.py` も、足りない資産を 3 つまとめて 1 度に
報告するように直した(2 つ直してから 3 つ目で落ちるのは案内として不親切なので)。

### 知識層とサンプル

* `docs/ops/math/guides/blas_threads_and_memory.md` —— 分解が遅いときに疑う順番。
  スレッド / 短辺 / 2 の冪のキャッシュ競合 / 行優先・列優先 / 連続軸と量子化 /
  症状→原因の診断表。数値はすべて自分の実測。
* `examples/blas_thread_budget.py` —— **自分の機械で測って印字する**サンプル。
  op 側・自前 numpy 側・行列積(絞ると遅くなる側)・短辺の判断まで。
  倍率は機械で変わるので**速さを assert しない**(結果の一致だけを assert する)。

### 測ったが採らなかったこと(記録として)

* **行優先→列優先の変換**: すでに列優先なら 3-36% 速いが、`np.asfortranarray`
  してから渡すと 5 形状中 4 つで**遅くなる**(コピーが 6-9ms、節約はそれ以下)。
  転置ビュー自体は無料(0.10µs)だが、`svd(A.T)` は LAPACK が横長行列として
  別の経路を通るため `(16384,128)` で 1.90 倍遅い。実装しない。
* **2 の冪のキャッシュ競合**: 実在する(n>=256 で 13-19% 遅い)が、
  **最速スレッド数は変わらない**ので段数表には影響しない。格子から 2 の冪を
  外したのは、升目の分布が偏る(正方 1023 のような点が無くなる)ため。
* **量子化データの計数ソート**: uint8 なら `np.sort` の 5.3 倍速いが、
  2-D レジストリ全体の並べ替え時間が 66ms しかなく、うち整数は 3.3ms。
  適用先が無い(分解の 31.4 秒とは桁が 3 つ違う)。

## 0.1.9 — 2026-09-05

**Linux で実際に動かしてみた回。** 0.1.8 を出した直後に PyPI から落として
Linux(Ubuntu 24.04 / Python 3.12 / numpy 2.5.2 / scipy 1.18.1)で回したら、
**Windows では 1 件も再現しないものが 5 件**出た。開発機が緑であることは、
配布先が無事であることの根拠にならない。

### ★配布した wheel から 224 op(26%)が消えていた

`pip install fullseye` した Linux で op を数えたら **855 → 631**。
`backends_halcon_ext`(hx_* 81 本)と `backends_typed`(tb_* 143 本)が
`pyproject.toml` の `py-modules` に無く、**wheel から丸ごと落ちていた**。
`_load_facade` が ImportError を握るので警告すら出ない。

これは 0.1.6 で 321 op を失ったのと**同じバグ族の再発**である。当時の記録は
`pyproject.toml` のコメントに残っていたのに、**検出器の作りが同じままだった** ——
`import X` を正規表現で探す静的チェックは、**動的に読み込まれるモジュールを見ない**。

仕組みを足すのではなく**測り方を変えた**。子プロセスでレジストリを実際に組み上げ、
`sys.modules` から root モジュールを数えて `py-modules` と突き合わせる。
import 文の書き方に依存しないので、動的だろうが条件付きだろうが漏れない
(この検査は、モジュールを 1 本外すと落ちることを確認済み)。

### ★退化入力でプロセスごと死ぬ op が 3 本(Linux のみ)

| op | 入力 | 症状 |
|---|---|---|
| `cv_cc_count` | 0 サイズ | SIGSEGV(OpenCV の connectedComponents) |
| `xsitk_minmax_curv_flow` | NaN / ±Inf / **一部だけ NaN** | SIGSEGV(SimpleITK) |
| `xsk3_h_minima` | 全 NaN | SIGSEGV(skimage の reconstruction) |

**Windows では同じ入力で 1 件も落ちない。** ネイティブのビルドが違えば境界の
壊れ方も違う。だから「この種類の入力なら大丈夫」という細かい線引きは信用できず、
**退化入力はまとめて拒否する**方針にした(`ops.NATIVE_CRASHES_ON_DEGENERATE`)。

3 本目が痛い —— 同じ族の `xsk2_reconstruction` / `xsk2_h_maxima` は **0.1.8 で
塞いだばかり**で、`xsk3_h_minima` という兄弟を見落としていた。
「1 件直したら同クラスを兄弟コードで一掃する」を、その日のうちにまた怠っている。
`xsitk_minmax_curv_flow` が**一部だけ NaN の画像でも落ちる**のは特に悪い ——
欠測を含む実データで普通に起こる形だから。

### ★0/0 を「無限に卓越したピーク」と報告していた

`envelope_spectrum` / 次数スペクトルの `peak_prominence` が
`(peak / med) if med > 0 else inf` で、**`peak` も 0 のとき(無音・帯域に何も無い)
まで `inf`** を返していた。この数は docstring のとおり「何も無くてもピーク周波数を
返してしまう」ことへの**正直さの指標**なのに、いちばん嘘になる向きに振れていた。

0/0 は 0.0。雑音床ゼロの上に立つ単一線(`peak > 0, med == 0`)だけが `inf` で、
そちらは本当に無限に卓越しているので潰さない。

**版差はこの不具合を作ったのではなく、露出させた。** 旧い scipy ではフィルタの
残差がわずかに残って `med > 0` になっていただけで、条件は前から間違っていた。

### ★「誤った内部パラメータを検出できる」は思い込みだった

`find_marks_and_pose` の再投影 RMS ゲートが、誤った `fy`(500 → 300)を
検出できるとテストが主張していた。測ると:

* Windows / 旧 scipy → RMS **6.39 px** → 発火する
* Linux / scipy 1.18 → RMS **0.90 px** → **発火しない**(正しい K なら 0.14 px)

**Linux 側が正しい。** 新しい `least_squares` がより良い最適解を見つけている。
平面 1 枚の homography は内部パラメータに 2 つしか拘束を与えない(Zhang 2000)ので、
`fy` の誤りは姿勢 6 自由度にほとんど吸収される —— 原理的に検出できない。

つまり **Windows の「検出できていた」は最適化が悪い解に留まっていた偶然**で、
テストはその偶然を仕様として固定していた。テストを書き直し、移植できる主張
(「正しい K のときより残差が明確に悪化する」)だけを残して、
**px の絶対しきい値で捕まえられるかは断言しない**ようにした。
`caltab` 側にも「このゲートが捕まえないもの」を書いた。

### CI が 2 分で死んでいた(0.1.8 の CI はテストを 1 件も走らせていない)

`tests/test_op_contract_property.py` が hypothesis を import するのに、
CI の install 行に hypothesis が無かった。**collection error は pytest 全体を
中断させる**ので、3 バージョンとも 0 件実行で即死していた ——
0.1.7(26 件失敗でも 10,808 件は走った)より悪化させていた。

install 行に `hypothesis` と `pytest-timeout` を足し、加えて
`pytest.importorskip` を置いて、**1 ファイルの import 失敗が全体を巻き込まない**
ようにした。

### ★呼び出しの誤りを fail-soft が吸収して「もっともらしい結果」にしていた

自分で踏んだ。`fullseye.apply(name, image)` と**引数の順を逆**にしたら、numpy の
「truth value of an array is ambiguous」が出て、原因に辿り着けなかった
(`find_op` が `o.name == name` を配列と比較していた)。測り直すと、もっと悪かった:

| 呼び出し | 0.1.8 までの挙動 |
|---|---|
| `apply(img, op, "big", 0.5)` | op 内で TypeError → guard が拾う → **利用者の入力画像がそのまま「結果」として返る**(台帳に 1 件) |
| `apply(img, op, None, 0.5)` | 同上 |
| `apply(img, op, nan, 0.5)` | 入力が素通り。**台帳記録すら無い** |
| `apply(img, op, 5.0, 0.5)` | 設計値域 0..1 の外で走る。記録なし |
| `apply(None, op, 0.5, 0.5)` | **スカラー**が返る |

fail-soft は**実行時の劣化**(壊れた入力データ、backend の不在)を吸収するための
ものであって、**呼び出し側の型誤り**まで吸収すると「例外でなく、もっともらしく
間違う」しか残らない。`_check_call_args` を入口に置き、`on_error` に関係なく:

* `name` が str でない → `TypeError`(順が逆のときはそう言う)
* `image` が None → `TypeError`
* `a` / `b` が数値でない / 非有限 → `TypeError` / `ValueError`
* `a` / `b` が 0..1 の外 → 切り詰めて台帳に記録(`on_error="raise"` なら拒否)——
  dtype 契約(`_contract_dtype`)と同じ扱い

正しい呼び出しの結果は 1 ビットも変わらない(テストで固定)。

### ★全域レビュー(Fable、8 領域並列)で出た本物 —— 全件を自分で再現してから直した

外部 AI の指摘は鵜呑みにしない、を自分の部下にも適用した。**再現できたものだけ**書く。

**配布物(いちばん重い)**
- **`tb_*` 143 op は、どの版の `pip install fullseye` にも一度も存在していなかった。**
  `backends_typed` がカタログを `tools/chain_fuzz.py`(2,800 行の開発用ファザー、
  **非同梱**)から `sys.path` 操作で読み、失敗すると `build()` が `return []` で
  黙っていた —— `FAILED_BACKENDS` にも残らない。0.1.8 で `backends_typed` を
  py-modules に足しても、依存先が無いので同じだった。しかも私の wheel 門は
  スクリプト自身のディレクトリが `sys.path[0]` に載るせいで checkout の `tools/` が
  wheel 側からも見えてしまい、**事故が起きない場所で検査していた**(手順書に書いた
  ばかりの罠を自分で踏んだ)。カタログを出荷モジュール `typed_catalog` に移し、
  握り潰しを外し、門はスクリプトの置き場所と cwd を捨ててから数えるようにした。
  **空の cwd から wheel を読んで tb_* 143 を確認**。門は「typed_catalog を外した
  wheel」で NG になることを確認(ただし `build/lib` の古いコピーを掃除しないと
  wheel に混入して門が通ってしまう —— preflight は建てる前に必ず捨てる)。
- 門の比較は **op の数ではなく、同梱のはずのモジュールの有無 + wheel 側の
  `FAILED_BACKENDS` + numpy/scipy だけで成立する族(tb_/hx_)の床**で見る。
  数で比べると optional 依存(cv2 等)の無い venv で 208 op が「消えた」と出る。

**fail-soft 契約の外に居た 5 族目**
- `backends_r3._make`(33〜56 op)が `except Exception: out = None` で例外を握り潰し、
  外側の `guard` が何も見なかった —— strict でも例外なし、台帳も空。
  2026-09-02 の「24 族中 1 族」監査の取りこぼし。例外を外へ出す形にした。

**説明と実装が逆・死んでいた op(全件、真値つきで再現)**
- `tb_three_frame_difference`: Collins の式(両項とも現フレーム基準)でなく連続ペアの
  AND だったため、**等速で動く一様な物体を一切検出しない**(実測 0 / 正 200〜440 画素)。
  テストも旧式を仕様として固定していたので書き直し、回帰テストを足した。
- `xsp_cspline_smooth`: λ 範囲 1〜41 のうち ≥12 で scipy が例外 → fallback で**恒等**。
  **既定 a=0.5 を含む 7 割が何もしない op**だった。1〜11 に狭めた(要約の指紋は不変)。
- `xsk_hessian_eig`: 「絶対値最大の固有値」と書いて代数的最大を取っていた。
  明るい稜線で**稜線上 0・両脇 1** の逆応答。`np.max(np.abs(ev), axis=0)` に。
- `xmh_selfmatch`: テンプレートが非連続ビューで mahotas が誤読、自己一致 0.57・角が 1.0。
  `ascontiguousarray` で自己一致 1.000。

**プロセス死・ハング(自分で再現)**
- `cv2.Laplacian` に **bool 配列**を渡すとヒープを壊し、後続で死ぬ(Windows、exit 127)。
  facade は dtype を揃えるが `op.fn` 直接経路は素通しだった。cv 族の入口で float64 に。
- `xsk_random_walker` は**一部の NaN**でハング(512 px、0.1% で 60 秒超)。
  `NATIVE_CRASHES_ON_DEGENERATE` に載せた。

**Studio(利用者の環境を汚していた)**
- テストの「隔離した QSettings」は効いておらず、**利用者の実レジストリ**
  `HKCU\Software\Fullseye\Studio` に pytest の一時パス・timeout・watch 式を
  書いていた(`setDefaultFormat` は引数なしコンストラクタにしか効かない)。
  20 箇所の `QSettings("Fullseye","Studio")` を `_settings()` に集約し、
  `FULLSEYE_STUDIO_SETTINGS` で ini に切替可能にした。レビューのプローブ自身が
  書き換えた値は復元済み。

**呼び出し規約の文言**: `CONTRIBUTING` の言語規約(例外メッセージは英語)に合わせた。

### 門を壊して確かめた —— 落ちない門が 3 つあった

「検査が書いてある」と「壊したら落ちる」は別物なので、既知の不良を許す
台帳(allow-list)25 個を**実際に壊して**、門が落ちるかを測った。

| 台帳 | 壊し方 | 結果 |
|---|---|---|
| `KNOWN_CROSS_SORT_PASS_THROUGH` ほか `_params()` 経由の 4 台帳 | 実在しない op 名を足す | **落ちない**。実在 op を先に列挙してから台帳と突き合わせるので、台帳側の偽名はどの parametrize ノードにも結び付かない |
| `NATIVE_CRASHES_ON_DEGENERATE` | 本物(`cv_cc_count`)を消す | **落ちない**。消えた op はループの対象からも消える。守っている SIGSEGV は Linux 専用で、Windows では偶然まともな値が返る |
| `MEANINGFUL_NONFINITE`(テスト側の鏡) | 正本から切り離して偽名を足す | **落ちない**。鏡は独自の項目を持たないので陳腐化検査の対象外 |

出荷コード側も同じだった: `backends_typed` の `_OP_BRIDGE_SKIP` /
`_OP_SORT_OVERRIDE` / `OP_TUNABLE_OVERRIDE` は、橋渡しループがカタログを
走査して台帳を**引くだけ**なので、台帳側の偽名はどの項目にも一致せず静かに
無害化される(`tests/test_backends_typed_ledgers.py` で塞いだ)。
`sample_data` の `_KNOWN_ARCHIVES` / `_KNOWN_ACCESS` と `precision_union` の
`_ALLOWED_BITS` は**許容リスト**であって鏡ではない —— まだ使われていない形式を
許しておくのは正しいので、逆方向の門は立てない(理由をここに残す)。

直し方はそれぞれ違う: (1) op 名が鍵の 5 台帳をまとめて「実在する op か」を見る
テストを 1 本足す、(2) テスト側に**対照**の集合を置いて本体との**等価**を要求する
(片方だけ変えると落ちる —— 人が意図を確認する形)、(3) 鏡を消して使うたびに
正本を読む(ずれる余地そのものを消す)。3 つとも**変異で落ち、復元で通る**ことを確認した。

**落ちない門は、無い門より悪い。** あると思い込ませるぶんだけ。

### ★CI が 0.1.6 以来はじめて全ジョブ緑になった

Linux CI の赤を「分類して次版送り」にせず、この版で**設計で消した**。

**B 群(フォント)の分類は間違っていた。** 「機械をまたぐフォント差なので直せない」
と書いていたが、実際は **CI に日本語を描けるフォントが 1 つも入っていなかった**
(`fc-list :lang=ja` が空)。`annotate` は DejaVuSans に落ち、日本語 6 文字が
1 文字あたり 121 画素で**すべて同一のインク**になっていた —— 全部 `.notdef`、
いわゆる豆腐である。**それでもテストは緑だった。**
描画前にグリフの有無を検査して例外にし(コントラスト不足で文字が消えるのを
既に例外にしているのと同じ種類の欠陥だから)、CI に `fonts-noto-cjk` を入れた。
実測: 入れる前は `test_annotate.py` が Linux で 10 失敗、入れると 124 件全部緑。

**A 群(optional backend)は注記が事実でなかった。** workflow には
「torch/kornia は入れない(**対応テストは graceful skip**)」と長らく書いてあったが、
対象テストは skip せず `ImportError` で落ちていた。注記だけがあって、それを機械で
確かめる仕組みが無かった。宣言を `conftest.requires_backend` に集約し(無ければ skip)、
**3 つの matrix のうち py3.11 に CPU torch / kornia / mahotas / opencv-contrib を
実際に入れて不変条件を走らせる**。さらに `FULLSEYE_REQUIRE_OPTIONAL=1` で
**skip を失敗に変える**ので、「入れたつもりで入っていない」も「宣言の付け間違い」も
落ちる(両方向)。

**環境でレジストリの中身が変わる問題**も同じ形だった。mahotas が無いだけで
`xmh_*` がレジストリから消え、op 名を直書きしたギャラリー(5 件)と、
レジストリから指紋を取る docs の drift 検査(4 件)が落ちる。
`requires_full_registry()` を足して、満杯でない環境では skip、満杯の py3.11 では実行。

**そして実際に走らせて初めて 2 件見つかった** —— どちらも「保証できない厳密さ」の主張:

* `tps_warp` のチャンク有無の **bit 一致**。数学は行ごとに独立でも `U @ w` は
  BLAS の GEMM なので、行数で縮約の分割が変わり丸めが変わる。CI に torch を
  入れた途端(= 別の OpenMP 実行時が載った途端)に崩れた。守るべきは
  「結果が内部定数のチャンク幅に依存しないこと」なので 1e-12 以内の一致に改めた。
* DoLP の 0 側の **厳密一致**。最小二乗フィットから出る値なので厳密 0 は保証できず、
  CI で `5.551115123125781e-17`(= 2^-54)が出た。1 の側は元から許容差を認めていた。

結果: **lint / core-minimal / 全数 py3.10・3.11・3.12 がすべて success**。
`RELEASE-OVERRIDE` は使っていない。

### ★セキュリティ監査で見つかった 3 件

* **チェックポイントを開くだけでコードが走った。** `g1_policy_bridge` の unpickler が
  `super().find_class` を先に呼ぶので、import できる任意のモジュール属性が実物として
  解決された(実測で `os.system` / `subprocess.Popen` / `builtins.eval` / `shutil.rmtree`
  が返り、`load()` 中に実際にファイルを作れた)。出荷モジュールで、公開ファサード
  `fullseye3d.g1_walk_policy()` と op 名の両方から到達する。強化学習のチェックポイントは
  他人から貰う前提の成果物なので現実的な脅威。数値系モジュールの allowlist に変更し、
  allowlist 外は黙ってスタブにせず `UnpicklingError`。
* **テストが利用者の実レジストリに書いていた。** 隔離を個々のテストファイルに置いて
  いたので、置き忘れた 1 本が素通しだった(実害を確認: `recent_files` 10 件中 8 件が
  pytest の一時パス)。セッション autouse に集約し、AST で迂回を検出する門も足した。
* **配布物にローカル絶対パスと非公開の兄弟プロジェクト名**が載っていた(出荷 7 ファイル)。
  環境変数経由に置き換え、出荷ファイル全体に掛かる門を追加した。

### ★門が「正しい場所」でも「正しい入力」でなければ見逃す

`test_no_op_falls_back_or_raises_on_the_structured_probe` は全 op を実際に呼ぶ、
まさに正しい場所の門だった。それでも `xsitk_huang_thresh` が**どのノブでも必ず失敗する**
状態を一度も報告しなかった。探針が 1 枚だったから:

| 探針の画像 | 相異なる値 | Huang(ノブ 4 点) |
|---|---:|---|
| sin/cos(元の探針) | 1,989 | 4/4 成功 |
| 勾配+円+市松 | 2,260 | **4/4 失敗** |

値の個数はほぼ同じで、違うのはヒストグラムの形だけ。乱数か構造かではなく、
**構造のある入力どうしで割れた**。構造の違う 2 枚 × ノブ 2 組に広げたら即座に捕まえ、
副作用として免除台帳が **27 → 12 件**に縮んだ(外れた 15 件は壊れていたのではなく、
1 枚しかない探針にその op のやることが無かっただけ)。
原因は Huang 固有の ITK 制約で、float32 では全ビン数で例外、uint8 なら全部成功
(兄弟の Moments / MaxEntropy は両方で成功)。recipe を uint8 に直した。

### 劣化の記録から「どの op か」が分かるようになった

fail-soft の記録名は「明示の name → ファサードが実行中の op → 関数の `__qualname__`」
の順で決まる。ギャラリーや進化ループのように**ファサードを通さず `op.fn(...)` を直に
呼ぶ**経路では最初の 2 つが無く、`build.<locals>._hog` のような工場関数のクロージャ名に
なる。同じ工場から作られた op は全部同じキーに潰れていた(退化入力で全 881 op を
直接呼ぶと、記録 167 件が **46 キー**、うち 122 件が `?`)。

`_safe` は 24 のバックエンドに重複定義された同型ラッパ族なので、呼び出し側 30 箇所は
触らない。`guard` が `__wrapped__` を残しているので**登録後に内側の関数へ本名を書き込む**
(778 関数、**実行時コストなし**)。結果: 167 件が **167 キー**、潰れ 0。

### 例(examples)の実態

* **例が 1 つも無い op が 100% カバレッジの中に隠れていた。** op → example の索引が
  `hasattr(mod, "op_name")` の**文字列**を呼び出しと誤認していた。除外したら
  3-D は 347/347 ではなく **346/347** だった。該当の例は「正面投影なら `np.sum(axis=0)`
  と一致」と書きながら一度も確かめていなかったので、実際に呼んで突き合わせた
  (最大差 1.9e-05 = op が内部で float32 を経由する分)。
* **遅い例が必ず timeout と報告されていた。** `validate()` が全 117 本に一律 240 秒を
  課しており、`render_beauty` は**実測 645.6 秒で PASS** するのに timeout 扱いだった。
  例ごとに `budget_s` を宣言できるようにし、宣言には**なぜ遅いか**を必須にした。

### 新機能: `gi_render`(optional extra `fullseye[gi]`)

大域照明つきのレンダリングと正解パス(深度・法線)を Mitsuba 3(BSD-3)で。
**依存を入れる前に測った**: 同一レンダラ・同一サンプラで光路長だけ変えると、
囲まれた場で平均輝度 +62.8 %、画素ごと相対差の中央値 49.4 %、赤い壁の近くの床は
無彩色から R が B の 1.7 倍に。検査で最もありふれた「照明ボックスの中の部品」が
まさにこの条件なので、内蔵ラスタライザの直接光だけの陰影では足りない。

座標変換は推測せず、内蔵ラスタライザと画素ごとに突き合わせて決めた
(IoU 0.951 / z 深度差の中央値 0.0036、逆向きだと 0.375 なので反転を見逃さない)。
**レンズとセンサは渡さない** —— Mitsuba のカメラは薄レンズ近似で面ごとの硝材という
概念が無い。実光線・実硝材・収差・MTF は `raytrace` / `lensimage` の方が上なので、
「放射輝度は Mitsuba、結像とセンサは fullseye」という分担にする。
Cycles は Apache-2.0 でライセンスは白だが、公式が standalone を production 非対応と
明記し Python 束縛が無く、**深度・法線・ID の正解パスが CLI から一切出ない**ため採らない。

### 既知の未修正(`docs/KNOWN_ISSUES.md` #32-17)

多コア機で BLAS のスレッド過剰割り当てにより SVD 系 op が遅い。実測(24 論理 CPU、
`np.linalg.svd(full_matrices=False)`): 48x48 で 24 スレッドは 1 スレッドの **27 倍**、
768x768 で 2.9 倍。**4 スレッドまでは無害**(768 では 1.5 倍速い)。
GitHub runner は 4 コアなので顕在化せず、**開発機とワークステーションだけが遅い**。
回避策は `OPENBLAS_NUM_THREADS=4`。ライブラリが利用者の BLAS 設定を勝手に変えるのは
筋が悪いので、明示ノブにするか小行列ループだけ絞るかは設計判断として次版へ。

## 0.1.8 — 2026-09-05

**動かしてみないと分からない不具合を、道具で捕まえる回。** 0.1.7 は「全 op が
自分を説明できるようにする」回だったが、その説明を実装と突き合わせる過程で
**テスト 11,254 件が全部緑のまま見逃していた**ものが出てきた。

### 6 言語すべてが全 op を覆った(ja / en / zh / tw / ko / de = 各 1,722 / 1,722)

0.1.7 で分母を 935 → **1,722(全 op)**に増やした結果、日本語以外は 54% まで
落ちていた。そこを埋めた。**のべ 3,763 本**の訳文を足して、
**6 言語すべてが 1,722 / 1,722**。到達率 100% の分母は、いまは全 op である。

訳は op ごとに全言語をまとめて作った(原文を 1 回読んで 5 言語出す)。
限定の言葉 ——「〜に相当する近似」「``b`` は未使用」「線状構造の連結効果は
再現されない」—— を断定に変えないことを規約にした。**近似を断定に、
未使用を「使う」に変えてしまうのが最悪の誤訳**で、訳文だけ読む人には
検証できない。

繁体字(`tw`)は簡体字(`zh`)の機械変換にしない —— 台湾の情報工学で通る語
(影像處理 / 濾波器 / 輪廓 / 閾值 / 運算子)で別に訳した。ドイツ語の
Umlaut を ASCII に潰さない(`für` を `fur` と書かない)。

### 直した不具合

- ★**0 サイズの画像でプロセスごと死んでいた**。`xpil_offset` に 0×0 を渡すと
  Pillow のネイティブ側で落ちる(exit 127)。**Python の例外にならない**ので
  `try/except` でも fail-soft のガードでも捕まえられない。全 PIL op が通る
  変換関数の入口で 0 サイズを弾いて、族ごと 1 箇所で塞いだ。
- ★**fail-soft の契約が半分にしか掛かっていなかった**。「例外は台帳に記録して
  sort に合う値へ落とす / 返り値は有限」を約束する `backend_safe.guard` を、
  **881 op のうち 395 本(45%)が一度も通っていなかった** —— ガードを使うのは
  backend の裁量で、使わない family がそのぶん契約の外にいた。
  実害として、**空入力で 14 op が NaN / Inf を返し**、`fullseye.apply()` 経由でも
  そのまま出ていた(空配列の平均・分散・比 = 0 除算)。
  **登録の側で一律に包む**ようにして、未ガードは 0、空入力での非有限も 0 になった。
  **正常な op の出力は 1 ビットも変わっていない**(`sanitize` は有限で契約内の
  値には触らない)—— 全 op を元実装と突き合わせて確認済みで、変わったのは
  「以前は例外を投げていた 2 本が fallback を返すようになった」だけ。
- ★**非有限が意味を持つ op を、もっともらしい数字に潰していた**。
  `tb_geodesic_distances` は「不達 = inf」と明記しているのに、有限化を通すと
  **inf が 1.0** になり、到達可能な点の最大距離 1.70 より**小さい**値に化けた ——
  「届かない」が「近い」に見える。例外にならず、数字を見ても気づけない。
  `NONFINITE_IS_MEANINGFUL` に理由つきで載せて、この op は返り値に触らない。
- ★**ファザーの入力生成器が二重定義で死んでいた**。`tools/chain_fuzz.py` の
  `"rgbimage"` が 2 箇所にあり、辞書は後勝ちなので、**意図をもって書かれた
  二色性反射レンダ(分離の真値が分かる種)を一様乱数が黙って上書き**していた。
  そのせいで鏡面分離 op 2 本は物理条件を満たす絵を一度も受け取れず、
  「永久に失敗する op」として台帳に登録されていた —— しかもその説明文には
  「順方向モデルの出力を供給したときだけ成功する」と**正しい診断が書いてあった**。
  重複を消したら 2 本とも生き返った。同種の重複が他に 3 組
  (`radius` は 6.0 が、`("sphere_sdf","R")` は 3.0 が死んでいた)。
- ★**全 NaN の画像でプロセスごと死んでいた(2 本目のクラッシュ)**。
  `xsk2_reconstruction` / `xsk2_h_maxima` に全 NaN を渡すと
  `skimage.morphology` のネイティブ側が **SIGSEGV**。厄介なのは
  **単独では落ちない**こと —— 300 回まわしても平気で、2 つを**交互に**呼んだ
  ところで落ちる。ヒープを壊した側と落ちる側が違う、いちばん追いにくい形で、
  最初に踏んだときは別の op(`xsk2_reconstruction`)の名前が出ていた。
  `backend_safe.require_finite()` を足して**入口で弾く** —— そうすれば `guard` が
  台帳に記録して有限な値へ落とす。NaN を 0 と読み替えて計算を続けることはしない
  (「測れなかった点」を「値 0 の点」に化けさせない)。
- ★**退避値そのものが非有限だった**。`guard` は「返り値は有限」と約束しているが、
  `image` / `volume` / `any` / `color` の退避値は「入力を [0,1] に切り詰めたもの」で、
  **`np.clip` は NaN を通す**(`np.clip(np.nan, 0, 1)` は `nan`)。
  つまり**入力そのものが非有限のときだけ**約束が破れていた —— 上の
  `require_finite` を入れて初めて経路が通り、露出した。
  `_clip01_finite()` に集約して、退避値は構造として有限になった。
  変異テスト(WSL / mutmut)でも `fallback()` は生き残りが最多の関数
  (563 変異中 89)—— **全 op を守る側の関数がいちばん手薄**、という形が
  2 つの道具から同じ場所を指していた。
- ★**全 NaN の位相でハングしていた**。`xsk_unwrap_phase` に全 NaN を渡すと
  5 分以上返らない。品質誘導のアンラップは有効画素を起点に伸びるので、
  起点が 1 つも無いと止まる合図が来ない。非有限を**マスク**して
  (skimage はマスク配列を受け取れる)アンラップの経路から外した ——
  有効画素があればその連続性は保たれ、1 つも無ければ位相 0 を返す。
  有限な入力に対する出力は**ビット単位で不変**。
- **到達不能な未定義名 5 件**。うち 1 件は走れば `NameError` で、
  **例外を記録するためのフックが例外で死ぬ**形だった(一度も走っていなかった)。

- **宣言していない依存があった**(`matplotlib`)。出荷モジュール 2 本
  (`contours_xld` / `regions_gen`)が `matplotlib.path.Path` を**関数内で遅延
  import** していて、どの extra にも載っていなかった。import は通るので
  clean install の smoke でも気づけず、**呼んだときに黙って fallback へ落ちる**
  だけだった —— fail-soft が「機能が入っていない」を隠す典型。
  extras に `polygon` として宣言した(自前の厳密述語 `point_in_polygon` への
  置き換えは境界の扱いを検証してから 0.1.9 で)。

- **テストが自分の後始末をしていなかった**。`tests/test_accel_match.py` が
  `ops.set_match_template()` を呼びっぱなしで、テンプレートがセッションの残りへ
  漏れていた。直列実行ではアルファベット順のおかげでたまたま隔離されていたが、
  **pytest-xdist(24 並列)ではワーカーの使い回しで順序が崩れ**、
  `test_op_probe_ledger.py` が落ちた(2 ファイルを特定の順で流すと直列でも
  100% 再現)。順序依存の中でもいちばん見つけにくい形 ——
  **直列の CI が緑でも並列で初めて出る**。autouse fixture で戻すようにした。

### 自分の変更を、自分の probe で確かめたつもりになっていた

全 op を `guard` で包んだとき、「非有限が意味を持つ op」を除外する必要が出た。
自分で全 op を元実装と突き合わせ、**変わったのは 1 本だけ**と結論して
`tb_geodesic_distances` を除外表に入れた —— **取りこぼしがあった**。
既存のテストが `tb_mat_cond`(特異行列の条件数 = inf が正解)を拾った。
理由は単純で、**私の probe が特異行列を作っていなかった**から。

「自分が思いついた入力で確かめた」は「確かめた」ではない。
除外表を 2 箇所に分けて持っていたのも危うかったので、
**本体とテストの表が一致することを検査**するテストを足した(片方だけ更新して
静かにずれるのを止める)。

### 入れた道具(すべて「掛けて何が出たか」で選んでいる)

| 道具 | 何を捕まえたか |
|---|---|
| `ruff`(CI に追加) | 辞書キーの重複 4 組・未定義名 5 件。**0 サイズのクラッシュや NaN 流出は 1 件も指せない** |
| 退化入力スイープ(新テスト) | 上のクラッシュ・NaN 14 件・ハング 1 件 |
| 非有限スイープ(新テスト) | **2 本目のクラッシュ(SIGSEGV)**・退避値の非有限漏れ |
| `pytest-xdist`(週次 CI) | 順序依存 1 件(直列では 100% 緑だった) |
| 変異テスト(WSL / mutmut) | テストの穴。生き残り 146 が `fallback()` と `_finite()` に集中 |
| Hypothesis(新テスト) | 契約の再発防止。落ちたら**縮約された最小反例**が出る |
| `pytest-timeout` | ハングを「遅い」でなく「どのテストで止まったか」に |
| `faulthandler` | ネイティブ側で落ちた瞬間のスタック |

`ruff` は dev 依存に宣言してあったのに**一度も実行されていなかった**。
規則は絞ってある —— 既定の全規則では 6,700 件出て信号が雑音に埋まる。
無効化した規則には**理由を書いた**(理由の無い ignore は、次の人が外して
いいのか判断できない)。

**型チェッカは入れていない。** `ty` を中核 3 ファイルに掛けて 9 診断、
**実バグは 0 件**だった(動的属性と optional import の誤検出)。
この repo のバグは「型の間違い」より「実行してみないと分からない振る舞い」に
寄っている —— 効き目の順は **実行時プロービング > 性質検査 > lint > 型**。
分野が変われば順番も変わるので、判断の根拠を残しておく。

### 「空」を通しただけでは足りなかった —— 非有限は別の穴だった

0 サイズ入力のスイープを作って 16 件直したので、退化入力は一通り見たつもりで
いた。**全 NaN / 全 ±Inf をレジストリ全体に流す検査は、まだ 1 つも無かった**。
掛けたら 816 op × 3 種 = **2,448 通り**のうちから、上の 3 件が出た。

空配列は「計算の**結果**」が非有限になる。全 NaN は「**入力そのもの**」が
非有限で、通る経路が違う —— 退避値(`fallback`)の側に抜け道があったのは
後者だけだった。**同じ「退化入力」でも、通る道が違えば別の検査がいる。**

しかもこのクラッシュは、**1 回目は再現しなかった**。同じスイープを 2 回まわして
1 回は完走し、1 回は落ちた。しかも落ちた op の名前が毎回違う(1 回目
`xsk2_reconstruction`、2 回目 `xsk2_h_maxima`)—— ヒープを壊した側と落ちる側が
違うから。「再現しないから無かったことにする」を選ばずに、
**2 つを交互に呼ぶ**という最小形まで削ったところで確実に落ちた。

### 順序依存は、専用に走らせないと永久に出ない

`pytest` の実行順ランダム化は既定で切っている(`-p no:randomly`)—— レジストリや
台帳をモジュール大域に持つ repo で毎回ランダムにすると、本題と無関係な赤が出る。
**切った分は払う**べきなので、週次 + 手動の `order-shuffle` ジョブを足した
(シャッフル直列 → シャッフル + `-n auto` 並列)。落ちても本流は止めない。
`pytest-xdist` は速さのためでなく、**ワーカーの使い回しで順序を崩すため**に入れている。

`flaky` は入れなかった。落ちたテストを黙って再試行する道具で、
**見つける道具ではなく握り潰す道具**だから。

### 数え方の教訓 —— 測り方が雑なうちは、出てきた数は不具合の数ではない

「ノブ(`a`/`b`)が効かない op」を数えたとき、**コードを 1 行も変えていない**のに
ハーネスの粗を落とすたびに候補が減った:

| 入力の作り方 | 候補数 |
|---|---:|
| 全 op に 28×28 の乱数を 1 枚 | 425 |
| 説明の主張と突き合わせ | 108 |
| 構造のある画像を足す | 98 |
| sort ごとに正しい入力を作る | 29 |
| **+ op 名で乱数の種を固定 + 1 op あたり 4 本** | **17** |

途中で落ちた偽陽性の中身: 点群を取る op に 2-D 画像を渡していた / 一様乱数では
特徴が出ない op がある(ORB は乱数で 0 個)/ **共有の乱数生成器を op の並び順に
消費していたので、op を 1 つ足すだけで以降の入力が全部ずれていた**
(効かないはずのノブ 4〜5 件が「効く」に化けた)。

- **`op_probe.py` を追加**(公開): `sample_input(sort)` / `sample_pair(sort)` /
  `sample_probes(sort, name)` —— 全 17 の `in_sort` に代表値を作る。
  op を 1 つ手に取ったとき「何を渡せばいいのか」が 1 行で解決する。
  構造版(円・矩形・斜めエッジ・勾配 / 穴つき領域 / 球+平面の点群 /
  チャープ+段差の信号)を必ず持ち、**乱数だけでは対称性の破れが隠れる**。
- **効かないノブ 19 件を台帳に固定**(`tests/test_op_knob_liveness.py`)。
  増えたら op 名で落ちる。**変異試験で検出力も確認済み**(族の 2 本目を
  わざと空にすると、族名つきで落ちることを実測)。

## 0.1.7 — 2026-09-05

### 分母を増やした —— 全 1,722 op が「何をする op か」を自分で言えるようになった

前の版まで、**登録済み 1,722 op のうち 787 本(46%)に説明が一文も無かった**。
ヘルプを開いても名前と型しか出ない op がそれだけあった、ということ。
その 787 本を 0 にした。「要約 935 本を 6 言語」と言っていたときの **935 は
「説明がある op」の数**で、全体の 54% にすぎなかった —— 分母の方を直した。

内訳を測ったら、**787 本のうち 225 本は説明が既に書いてあった**。
op を包むラッパが ``__doc__`` を転記しておらず、包んだ瞬間に消えていた:

| 握り潰していた場所 | 本数 |
|---|---:|
| `backend_safe.guard` | 82 |
| `backends_typed` の橋(カタログ側の説明を捨てていた) | 143 |
| `backends_regions3` / `segment2` / `subpix` / `measure1d` の自前ラッパ | 28(※) |

※ 28 本は下の手書き 562 本にも含まれる(手で書いた日本語の方を採る)。

ここが今回いちばんの教訓で、**「仕組みがある」は「全経路が通る」ではない**。
`guard` を直した時点では直したつもりだったが、同型のラッパ族は全部で 6 つあり、
そのうち 4 つが同じ穴を持っていた。だから個別の回帰テストに加えて、
**ラッパ族をレジストリから機械的に数える検査**を置いた
(`test_no_wrapper_family_swallows_the_description`)—— 新しい族が増えたら、
登録した瞬間にそこへ現れる。

- **562 本を手で書いた**。名前からの推測ではなく、**実装を読んでから**
  「何を計算するか」「``a``/``b`` が何を振るか」「いつ使うか」「罠」を書いた。
  近似は近似と書く(HALCON の代役 op は「同じ結果を返すとは限らない」と明記)。
- **lambda にも説明を持たせられるようにした**。backend の op 表は lambda で
  書かれている行が多く、docstring を置く場所が無い。`ops.Op` に `doc` を足し、
  backend が module-level の `DOCS`(op 名 → 説明)を出すと登録時に積む。
  `backends_auto` の op は generic な shape から組むので spec 側に `doc` を置いた。
- **`Op.doc` が docstring より強い**。`backends_r3` の 56 op は汎用ファクトリが返す
  **同一の関数オブジェクト**を共有していて、その docstring を説明に使うと
  56 本が同じ文言になる。op 名で引く明示の指定が勝つのが正しい。
- **2-D の docstring に `cleandoc` を通した**。関数 docstring の 2 行目以降には
  定義位置ぶんの字下げが付いていて、そのまま出すと Markdown が**コードブロックと
  読む**。3-D / ledger 側は最初からこれを通していた(2-D だけ抜けていた)。
- **填め物を弾く検査**も置いた。要約が 20 字未満、あるいは op 名の言い換えだけ、
  は落ちる —— 「説明を書いた」を「文字列を入れた」で満たせると、数字だけが
  100% になって読者には何も渡らない。

**挙動は 1 ビットも変わっていない**(説明を足しただけ)。0.1.6 の木と現在で、
レジストリ 881 本・登録順の指紋 `371c7143…`・全 op を同じ入力で回した出力の指紋
`e5f25752…`・`DROPPED_DUPLICATES` の 4 件、すべて一致することを実測で確認した。

### 説明を書く作業が検出器になった(0.1.8 で直す)

実装を読んだら、**名前や HALCON 対応が約束していることをしていない** op が
15 件出てきた —— `_edges_color_sub_pix` にサブピクセル補間が無い、
`min_max_gray` が最大値しか返さない、`vol_erode` の `a` が実質 2 値スイッチ、
kornia 系や `polar_trans_*` でノブが死んでいる、別名なのに実装が同一 …。
説明の側は実装に合わせて正直に書いてあるのでヘルプは嘘をつかないが、
**コードはまだ直していない**。挙動が変わる修正で、公開済みの生成画像の再現性に
触れるため、`sk_frangi`(0.1.3)と同じく「既定値でビット一致」を保証したうえで
0.1.8 に入れる。一覧は `docs/KNOWN_ISSUES.md` の #12〜#26。

### ヘルプの多言語化(ja / en / zh / tw / ko / de)

対象言語は半導体サプライチェーンの主要国を見て選んだ 6 つ —— 日本・米英・中国・
台湾・韓国・ドイツ。台湾向け繁体字のコードは、ファイル名を 2 文字にそろえるため
`tw` にしてある(標準タグ BCP 47 では `zh-TW` / `zh-Hant`、しかも `tw` は本来
ISO 639-1 で Twi 語の記号なので、外から来るロケールは `opdocs.normalize_lang()` の
対応表を必ず通す)。

- **op ヘルプの枠を 6 言語に**。見出し・ラベル・fail-closed 入力契約など 40 件を
  `docs/i18n/opdocs.json` に括り出した。**キーは原文(日本語)そのもの**で、
  studio.py の `tr()` と同じ規約 —— 翻訳者はキーを発明せずに済み、原文を書き換えれば
  その行は自動的に未訳へ落ちる(古い訳が黙って残らない)。**言語追加は各行に 1 列
  足すだけ**で生成器のコードは触らない。`tools/opdocs.py html` が
  `<op>.<lang>.html` を 5 言語 × 1,722 op ぶん書く。
  括り出しは AST で機械的に行い、**日本語の生成物が 1 バイトも変わらないこと**を
  再生成 + diff で確認した(写し違いを人手に頼らない)。
- **訳したふりをしない**。散文(op の docstring)は原文のままなので、頁自身が
  どこまで訳されているかを言う: 要約が訳されていれば「以下の詳細説明は原文の
  ままです —— 要約と見出しは訳出済み」、まだ無ければ「まだ訳がありません」。
  判定は**表を引けたか**ではなく**読み手の言語で書かれているか**で行う ——
  2-D の要約 94 本のうち 30 本ほどは**もともと英語**で、それを英語の読者に
  「未訳です」と断るのは嘘になる。ガイド(人が書いた散文)は日本語 1 枚だけを
  出し、各言語版には日本語のみである旨を冠する。
- **要約の切り出しを先頭「行」から先頭「段落」へ**。折り返した docstring では
  935 本のうち **35 本が文の途中で切れていた**(``…enclosed by a contour, from``)
  —— 断片は訳しようがない。段落で切っても総量はほぼ変わらない(51,975 → 52,577 字)。
- ★**日本語も翻訳先だった**。「原文だから ja は常に読める」と数えていたのが誤りで、
  **原文が英語の要約が 521 本**あり、日本語のヘルプを開いても英語のままだった
  (分母を 1,722 に増やしたあとの実測。増やす前は 935 本中 349 本)。
  その 521 本すべてに日本語訳を入れ、**ja は 1,722 / 1,722**。
  `docs/ops/**` のノートは docstring の写し(単一真実源)なので触らず、
  `<op>.ja.html` を兄弟ページとして生やす形にした —— 他の 5 言語とまったく同じ
  仕組みで、参照順も既にそうなっていた。
- **到達率(実測、分母は全 1,722 op)**:
  **ja 1,722 / en 1,107 / zh・tw・ko・de 各 935**。
  日本語は全 op で読める。他の 5 言語は「分母を増やす前の 935 本」までで、
  **今回増えた 787 本ぶんはまだ日本語のまま**(頁自身が「まだ訳がありません」と
  断る)。数字を 100% に見せるために分母を小さいまま据え置く、はやらない。
- **要約が読めるかを op 名で数える検査**を足した。「要約が日本語で読めない op」を
  件数ではなく**名指しで**落とすので、赤い出力がそのまま作業リストになる。
  訳したことにして原文を貼る取り違え(指紋は一致するので永久に気づけない)も、
  「日本語訳のはずが日本語を含まない」で弾く。
- **手書きヘルプを訳で覆わない**。`gaussian` / `otsu` / `sobel_mag` の 3 枚は英語で
  書かれていて `sample:` で実行可能なパイプラインまで載せている。生成訳を横に置くと
  言語を選んだ瞬間に**中身の薄いほうへ差し替わる**ので、この 3 つには言語版を作らない。
- **ヘルプ内の言語導線**。頁の冒頭に、**その頁に実在する言語だけ**を並べた切替
  リンク(現在地は太字、押せないリンクは作らない)。UI の言語を切り替えると
  ヘルプもそれに追従する。
- **op 要約の対訳表を用意**(`docs/i18n/op_summary.json`)。キーは `<dim>/<op>`、
  原文の指紋つきで、**指紋が合わない訳は出さない**(古い訳を出すより日本語へ戻す)。
  指紋だけ更新して訳を据え置く、という抜け道は塞いである(それは訳の更新ではない)。
- **Studio UI を 6 言語に**。`strings` 44 件は **`ja` しか入っておらず、中文を
  選んでもメニューは英語のまま**だった。ツールチップ 36 件とクイックガイドも
  含めて zh / tw / ko / de を埋めた。

### 直した不具合

- **`apply_language` の固定許可リスト**。`i18n.json` の `languages` に足せば
  言語が増える、という約束をコード側が破っていた —— メニューには出るのに、
  選ぶと `("en","ja","zh")` 以外は黙って英語へ戻っていた。
- **台帳ヘルプが wheel に 1 枚も入っていなかった**。`package-data` が
  `op_help/3d/*.html` しか挙げておらず、生成してコミット済みの台帳 21 族・
  494 枚は `pip install fullseye` に含まれていなかった。`op_help/*/*.html` に
  してワイルドカード化(族が増えても落ちない。翻訳頁も同じ glob に入る)。
- **台帳ヘルプ上のリンクが全部死んでいた**。台帳の頁は兄弟 op / 次の op / 族
  ガイドへのリンクを `op<dim>:` / `guide<dim>:` で持つのに、Studio 側は
  `op3d:` と `guide2d:` しか捌いていなかった。接頭辞から次元を切り出して一般化。
- **入力を取らない op 82 個のデータ種の行が壊れていた**。`thin_lens` のように
  引数だけで決まる op は入力ソートが空で、`` `` → `table` `` という中身の無い
  コードスパンになっていた(「型が抜けている」のか「入力が無い」のか読み手に
  区別できない)。`` `なし` → `table`(引数だけで決まる op)`` と名指しする。

### 測って分かったこと(まだ直していない)

- **2-D の 881 op のうち 787 op(89%)に docstring が無い**。ヘルプには型契約の
  1 行しか出ない(`型契約は image → image。挙動の言語説明は下記のガイドと実行可能
  サンプルを参照`)。1,722 op 全体で見ても **787 op = 46% に説明文が無い**。
  翻訳より前に埋めるべき穴で、要約が 935 本しかないのはこれが理由(`math` 26 /
  `imgmetrics` 24 が少ないのは単に族が小さいだけ)。

### wheel を 72 MB → 30 MB に

wheel を実際に組んで中身を数えたところ、**圧縮後 42.1 MB(全体 72.0 MB の 58%)が
`studio_assets/sample_sources_ai/` の AI 生成素材 26 枚**だった。出荷コードからは
1 箇所も読まれない(参照は `tools/fops_article/` = 記事生成の開発ツールと docs/ の
仕様書だけ)。同梱から外した —— **読まないものを配らない**。リポジトリには残るので
記事の再生成には支障しない。翻訳ヘルプ 8,595 枚(圧縮後 15.5 MB)を足しても、
wheel は 0.1.6 の 54 MB より小さい 30 MB になる。

「studio_assets の全ファイルが package-data の glob に載ること」という既存の不変条件は、
そのままだと**読まない 42 MB を配り続ける理由**になってしまうので、意図的に同梱しない
ディレクトリの明示リストを設け、「出荷コードが読まないこと」を別の検査で示す形にした。

### wheel から 321 op が黙って消えていた(0.1.6 まで)

`pip install fullseye` で入る wheel には、**HALCON facade 600 op のうち 321 op(54%)が
入っていなかった**。リポジトリを clone した環境では全部動くので、テストも手元の確認も
通ってしまう。

原因は 2 つが重なっていた:

1. facade の実体モジュールは **文字列でしか import されない** ——
   `unified._load_facade` が `data/halcon_facade_map.json` の `"<module>.<func>"` を
   解決する。だから `import X` を探す `test_every_runtime_root_module_is_in_py_modules`
   には映らず、`matrix` / `shapematch` / `geometry2d` / `image_channels` /
   `contours_xld2` / `final_genuine` / `filters_freq` / `regions_setops` … 計 25 の
   ルートモジュールが `py-modules` から抜け落ちたままだった。
2. `_load_facade` は解決できない参照を `except Exception: continue` で握る。層ごと
   落とさないための設計として正しいが、そのぶん **op が黙って減るだけ**になる ——
   例外も警告も出ないので、誰も気づけない。

修正: 25 モジュールを `py-modules` に追加し、`tests/test_unified.py` に
**facade map の全参照が実際に解決すること**と**参照先のルートモジュールが
`py-modules` に載っていること**を検査する 2 本を足した。数の閾値(`facade >= 590`)
では 1 件ずつ削れていく欠落を捕まえられないので、**参照そのもの**を見る。

★この欠落は、`color_pca.py` を「死んだモジュール」と判断して削除したときに露見した
(facade が 600 → 589 に静かに減った)。`ops.REGISTRY` に 1 つも登録されていない
ことを根拠にしたが、**別の registry(facade 層)が使っていた**。削除は取り消し、
`py-modules` に追加した —— `create_color_trans_lut` / `inpainting_ced` /
`inpainting_mcf` / `inpainting_texture` / `exhaustive_match_mg` /
`gen_principal_comp_trans` / `gen_canonical_variates_trans` ほか 11 op の実体である。
**「1 つの登録簿で使われていない」は「使われていない」ではない。**

### 直したついで

- `tests/test_colorimetry.py` を `imgmetrics` を直接見る形に付け替え、**CIE の Lab と
  op 台帳の Lab が別の尺度であること**を固定するテストを足した(一致しないのが正しい
  状態 —— 揃えようとしないための杭)。

## 0.1.6 — 2026-09-05

- **ドキュメントに「知識ガイド」層を足し、ガイドを二種に体系化**。op の使い方を書く
  **族ガイド**(ファイル名が族名と一致し、その族の全 op ノートから自動リンクされる)に加えて、
  op の**手前にある物理と規約**を書く**背景知識ガイド**を導入した。後者は frontmatter の
  `applies_to: <dim>` / `<dim>/<category>` で該当する op ノートへ配線される
  (`applies_to: none` は「繋ぐ先が無い」の明示宣言で、書き忘れと区別できる)。
  この配線が無かったあいだ、知識ガイドは dim の INDEX にしか出ず
  **op ノートから辿る経路が一本も無かった**。書き忘れ・綴り違いは生成時に報告し、
  `tests/test_opdocs.py` が不変条件として固定する。
  投入したガイド: `3d/depth_sensors`(測距 5 原理の誤差の距離依存・実機の公表値・欠測の出方) /
  `annotate/dataset_conventions`(COCO/YOLO/VOC の bbox 換算・列優先 RLE・小箱で IoU が崩れる) /
  `2d/colorimetry`(色は分光 × 光源 × 観測者・メタメリズム・カメラは観測者でない) /
  `math/measurement_uncertainty`(VIM の条番号つき定義・GUM・校正は 2 段階) /
  `optics/mv_illumination_practice`(波長選択・偏光・オーバードライブ・IEC 62471) /
  `imgmetrics/image_difference_metrics`(`data_range` の 48.13 dB・SSIM の実装差・
  リサイズ実装だけで FID が動くこと・LPIPS の入力レンジ)。
  いずれも一次情報の出典と「症状 → まず疑う → 確かめ方」の診断表を持つ。
- **測色の実装を 1 か所に統一**。`color_pca.trans_from_rgb` は `"lab"` / `"xyz"` で
  `ValueError` を投げていたが、CIE の定義どおりの実装は `imgmetrics` に既にあった
  (白色点を選べ、CIEDE2000 は Sharma らの 34 組の検証対で固定されている)。もう一組
  書かずに**委譲**へ寄せた。回帰テスト `tests/test_colorimetry.py`。
  **honest**: この `color_pca` は**どこからも import されず wheel にも入っていない
  死んだモジュール**だったので、利用者への影響はゼロだった(0.1.7 で削除)。実際に
  効くのは残る 2 経路の違いのほうで、op 台帳経由の同名 op(OpenCV 実装)は uint8 に
  量子化した 8-bit スケールを返す —— **同じ名前でも数値の尺度が違う**。ガイドに表で
  明記した。
- **3-D のガイドが Studio ヘルプに 1 枚も出ていなかったのを修正**。HTML 生成の
  次元ループから `3d` が抜けていた。全ガイドにヘルプページがあることをテストで固定。
- **ドキュメント生成が 30 分級 → 8 秒**。`tools/op_example_index.py` が
  **(op 名 × example ファイル) の全組合せ**でソースを `ast.parse` + `tokenize` し直しており、
  実測で約 14 万回に達していた。散文落としは op 名に依存しないのでソースごとに 1 回だけ行い、
  正規表現の前に部分文字列の素通し判定を置いた。**出力は 1722 枚とも byte 一致**
  (生成前スナップショットとの差分 0 行で確認)。`md` 10 分 → 3.6 秒。
- **optics の worked-example カバレッジを 100% に戻した**。光学第 2 波で入った 29 op に
  例が無かった。`examples/vision_layout_from_catalog.py`(型番から組んで「覆えるか・
  分解できるか・運べるか・写るか」を撮る前に数字で決める)と
  `examples/studio_raytrace_scene.py`(光線の量で答え合わせをする)を追加。
  検証はすべて閉じた式 —— センサー対角 `p·√(w²+h²)`、Airy `1.22λN`、実効 F 値 `N(1+m)`、
  視野 `N·p·WD/f`、伝送帯域 `規格 × links × 効率`、回折ボケの総和保存、
  反射の法則 `|d·n + r·n| < 1e-14`、ライン走査の走査画素 `速度 / ライン周波数`
  (**既定では正方画素にならない**。周波数を `速度 / 直交画素` に合わせるとアスペクトが厳密に 1)。
- `optscene` の docstring 2 か所が偶然 Markdown リンク `[x](y)` になり、
  生成ドキュメントに壊れた相対リンクを作っていたのを修正。
- **`optscene` が非 editable な wheel から丸ごと欠落していた(出荷バグ)**。root モジュール
  なのに `pyproject.toml` の `py-modules` に無く、同梱の worked example が
  `import optscene` しているのに `pip install fullseye` 後の環境では ImportError に
  なる状態だった(0.1.5 以前が該当)。`py-modules` へ追加。
- **PyPI の `classifiers` が 0 件だった**のを 13 件追加(分類・検索の導線が無かった)。
- **版の付け方がどこにも書かれていなかった**のを `CONTRIBUTING.md` に明文化。
  0.x では SemVer 上「いつ何を変えてもよい」が、PyPI から入れる人がいる以上
  **minor の桁を破壊的変更の合図として使う**と約束する(op の削除・改名、既存 op の
  型/単位/尺度の変更、`apply()` の意味論、**既定の数値が変わる変更**、型付き
  レジストリの契約、Python 下限、fail-soft → fail-closed の反転 = 0.2.0)。
  値が bit 一致のままの高速化・op 追加・ドキュメント・翻訳は 0.1.x のまま。
- **総合紹介記事(en 39 万字 / ja 24 万字)がリポジトリにありながら、どこからも
  辿れなかった**のを修正。README の冒頭とドキュメント地図から絶対 URL で辿れるように
  し(この README は PyPI の long description を兼ねるため、相対パスは使えない)、
  `docs/articles/README.md` の一覧を実態に合わせた(**英語版が載っていなかった**)。
  各記事の冒頭に言語スイッチャの 1 行を置いた。
- **`docs/I18N.md` に多言語の方針を追記**: ④ 散文ドキュメントは**兄弟ファイル**
  (`<name>.en.md` / `<name>.zh.md`)、③ **コメント・docstring の併記は ja+en まで**
  (三言語を 1 つの docstring に詰めるとコードの可読性が先に壊れる。中国語以降は ④ へ)。
  導線の表と、v1.0.0 までの計画(実測した分量つき)も記載。

- **外観 op 族の敵対的検証(ユーザー「敵対的検証をしてください。特に未実施のものを重点に」)
  —— 実バグ 4 件を摘発して修正**。`tests/test_appearance_adversarial.py`(17 件)は
  「自分が期待した振る舞い」ではなく**まだ一度も掛けていない不変量**を突く:
  相反性 / 極限での一致 / エネルギー保存 / 線形性 / 敵対入力 / 決定性 / 補助層の正直さ /
  導線の実行可能性。
  摘発した実バグ:
  1. `matappear._normal_map` が **NaN/Inf を素通し**していた。外観 op の共通入口なので
     `ward_anisotropic`/`grating_rgb`/`oren_nayar`/`finish_shade` など**全部が例外を出さずに
     NaN 画像を返す**。下流のトーンマップが NaN を黒へ丸めるので「暗いだけの絵」になり
     原因が消える → 入口で fail-closed に。
  2. `cie_xyz_from_wavelength` の宣言 `pairs`((N,2))が嘘。実返りは (…,3) の XYZ →
     `points` へ直し、スカラ波長の (3,) は adapter で (1,3) に揃える。
  3. `prism_min_deviation_deg` が**台帳規約(先頭 N 個が宣言 in 型のデータ)に違反**して
     `apex_deg` を先頭に置いていた。波長配列が頂角に入り **素の TypeError**。波長を
     第 1 引数へ(規約に揃えるのが正しい直し方)+ 頂角に配列が来たら ValueError。
  4. `spectrum_to_srgb` が 0 次元入力で **素の IndexError**(`r.shape[-1]`)→ 番人を追加。
  併せて `opassist.sample_input` が単位を無視して波長に 0..1 を渡し「サンプルが動かない op」
  を作っていたのを修正(単位から可視域 400–700 nm を選ぶ)。
  通った不変量: 相反性(Ward / Oren–Nayar とも相対 <1e-9)/ 金属 Fresnel は **k→0 で誘電体
  Fresnel と 1e-9 一致**(独立に書いた 2 式が同じ物理へ収束)/ 薄膜は膜厚 0 で界面式と斜入射まで
  一致 / 透過係数から作った T で **R+T=1**(1e-12)/ 金属は全角度・全波長で R≤1 /
  分光→sRGB はスケールと和に対して厳密に線形 / 敵対入力 5 種 × 外観 op 9 種で素の例外漏れ 0・
  NaN 出力 0 / 乱数 op 5 件が seed 固定で bit 一致 / `accepted_sorts` の "works" が
  空の成功を隠していない / `op_path` の連鎖が台帳の型で本当に繋がる。
  最終監査: 新 op 33 件すべて型整合・素の例外漏れ 0(実行 30 / 契約拒否 3 / 問題 0)。
- **op 別の入力補助 `opassist` + Studio の op help に接続**(ユーザー「Studio の周りとか、
  入力補助機能とかもっと op 別にあったらいい」): `param_specs` は 2-D の a,b ノブ 2 本の
  見せ方を説明する層で、**実引数を取る台帳 op**(3-D / optics / tomography …)には効かない。
  そこを埋める。(1) `param_spec` 引数の型・単位・既定・選択肢・説明を署名と docstring から
  (選択肢は `METALS` / `FINISHES` など**モジュール定数から引く**ので実体とずれない)
  (2) `presets` CD/DVD/BD・実硝材・仕上げ・素材などの名前つき設定(テストで「実際に呼べる」
  ことを固定)(3) `producers`/`consumers` 「この入力はどう作る/次にどこへ繋ぐ」
  (4) `sample_input` すぐ動かせる引数一式 (5) `preflight` 実行前の注意
  (回折を溝と同じ向きから照らしている / 全反射を疎→密で呼んでいる等 —— **実際に踏んだ
  失敗**から起こした。例外にはせず実行は妨げない)。テスト +18。台帳 op は増やしていない。
  ★**コンテナ型の統一**(ユーザー「色々なコンテナ型は扱えるほうが良いけど、統一感も大事」):
  最初は `kind` に "seq"/"matrix" を混ぜていた = **値の型と容器の形が 1 つの欄で競合**
  していた(「int の 3 ベクトル」が表現できず、行列だけ構造の置き場が違う)。`kind` は
  値型(number/int/bool/choice/text/data)だけにし、容器は常に `container`
  (form: scalar/vector/matrix/list/nested/data、shape は必ず tuple、elem/role/labels)へ。
  スカラも例外にしない(shape=())ので UI の分岐が 1 本で済む。
  ★ tuple は既定値からだけでは分からない: `center=None`(省略可の (row,col))、必須の
  `trans`(3 ベクトル)、`k_cam`(3x3 行列)は**既定値が tuple ではない**ため、名前から
  構造を補う(名前と実際の長さが食い違うときは**形を優先** — 名前は当てにならない)。
  ★**op の多態性を実測で出す** `accepted_sorts`(ユーザー「op は複数の型に対応してると
  いいね」): 台帳は 1 op に 1 入力型しか書けないが、実体は要素ごとの演算が多く、
  `signal` 宣言の op が image2d / voxel / rgbimage / images も通す。宣言を広げると
  台帳と champion に波及するので、まず**測って見せる**層として置いた
  (`declared` / `works` / `rejected` / `error` の 4 値)。実測: `fresnel_dielectric` は
  宣言 signal に対し image2d・voxel・rgbimage・normalmap・images が通り、
  **素の例外漏れ(error)は 0 件** = 断るときは必ず ValueError で断れている。
  数えられていない多態性は「無い」のと同じで、UI も利用者も使えないままになる。
  ★**使いやすさの入口 3 つ**(ユーザー「使いやすさを考慮して、実装しましょう」):
  `op_find("虹")` でやりたいことの言葉(日本語可)から op を引き、`op_run(op)` は
  **引数ゼロでも動く**(プリセット解決 → 前提チェック → 台帳の宣言 out 型で返すので
  素のタプルを呼び手が剥がさなくてよい。`strict=True` で警告を例外に)、
  `op_path("normalmap","rgbimage")` で**型 A から B へ繋ぐ op の列**が出る
  (型で繋ぐライブラリなので、手順を知らなくても辿れる導線)。`fullseye.op_*` で公開。
  ★ `sample_input` の必須引数を**容器の形から**埋めるよう修正: 値型だけで決めると
  `corrosion_mask(shape, ...)` の `shape` に 1.0 が入り
  「'float' object is not iterable」で落ちた(実際に踏んだ)。
  ★ 単位の suffix 照合を最長一致に修正(`sigma_per_mm` が `_mm` に当たって "mm" と
  表示されていた。単位の取り違えは UI の数字を黙って別物にする)。
- **金属・ガラス以外の素材と表面処理 `surfacelib`(新 op 11 件)**(ユーザー「他にもいろんな
  素材や表面を再現できるなら対応してほしい」): 紙・石膏・コンクリート・プラスチック・塗装・
  陶器・布・ベルベット・木・皮革・ゴム・濡れた面・錆びた面・すりガラス ―― これらの大半は
  **(1) 粗い拡散 (2) 透明な上塗り (3) 微細構造 (4) むら** の 4 つで説明できる、という整理で
  op 化した。`oren_nayar`(σ=0 で **Lambert に厳密一致 1.1e-16**、σ=30° で端が 1.35 倍明るい
  = 満月が円盤に見える効果)/ `clearcoat_shade`(上塗りで反射した分だけ下地を (1−F_in)(1−F_out)
  で減衰 ―― 掛けないと足すほど明るくなる)/ `metallic_flake_normals` / `sheen_shade`
  (**鏡面と逆に縁で最大** — Phong では出せない布の見え方)/ `weave_normals`(FFT に 2 本の
  ピーク)/ `wood_grain`(年輪の変調 + 繊維方向)/ `wetness`(濡れは拡散を暗くする:
  0.50 → 0.357)/ `corrosion_mask`(面積率が指定値に一致: 0.30 → 0.2995)/
  `subsurface_approx` / `rough_transmission`(**直進 + 拡散 = 平板の透過率**でエネルギー保存)/
  `material_catalog`(素材 11 種の既定パラメータ)。テスト +14。
  optics 台帳 47 → **80 op**(appearance 7 / interface 4 / mirror 2 / glassbody 4 /
  finish 5 / material 6 / surface 5)。
- **ガラス・鏡面の光学 `glassmirror`(新 op 10 件)**(ユーザー「光学的にガラスや鏡面を
  扱う op が沢山あると良いね」): 誘電体/金属の Fresnel(s・p・無偏光)、Brewster 角、
  臨界角、金属の複素屈折率 n+ik(Ag/Au/Al/Cu/Cr)、金属鏡の**色**(n,k → 分光 → 等色関数)、
  Beer–Lambert 吸収、平行平板の多重反射、per-ray TIR つきベクトル屈折、プリズムの最小偏角
  (実硝材の分散)。検算: 垂直入射 = ((n1−n2)/(n1+n2))²(rel 1e-12)/ Brewster で Rp = 0
  (< 1e-15)/ 臨界角超 = 1.0 厳密 / 平板 T = 2n/(n²+1) 厳密 / 金 rgb (1.00, 0.67, 0.38)・
  銅 (0.98, 0.73, 0.53)・銀はほぼ中性 / プリズム d 線 38.65°、短波長ほど大きく曲がる。
  テスト +15。★ `match3d.refract` は「1 本でも TIR ならバッチ全体が None」なので画像
  サイズでは使えない —— `refract_rays` は per-ray マスクを返す。
  ★教訓: 「銅は金より赤い」と思って書いた assert が落ちた。公開値でも Au の R(450nm)
  ≈ 0.40 < Cu ≈ 0.56 で、**青は銅の方が多い**(金の方が飽和した黄色)。データが正しかった。
- **加工された金属表面 `metalfinish`(新 op 5 件 + ヘルパ 1)**(ユーザー「いろいろ加工された
  いろんな素材の金属表面を再現できると良いね」): 仕上げ 5 種(ヘアライン / 旋盤の同心目 /
  放射ブラシ / ローレット交差目 / ビーズブラスト)の**接線場**と**異方性粗さ場**、加工痕を
  法線へ刻む `micro_normals`、無方向凹凸の `blast_normals`、材質 × 仕上げの `finish_shade`
  (金属色は `glassmirror.metal_mirror_rgb`、微小面は Ward)。テスト +9。
  ★ これに合わせて `matappear.ward_anisotropic` / `grating_rgb` の接線を**場 (H,W,3)**
  でも受けられるようにした ―― 定ベクトルのままでは同心目・交差目・無方向が原理的に作れない。
  optics 台帳 47 → **69 op**(appearance 7 / interface 4 / mirror 2 / glassbody 4 / finish 5)。
- **溜まっていた実バグの一掃**:
  - `tools/op_example_index`: docstring の散文「<op名> (」を op 呼び出しと誤判定して
    **偽リンク**を生んでいた → 走査前に docstring とコメントを除去。実装中に
    **`ast.col_offset` が UTF-8 バイト基準**である二次バグも摘発(日本語コメント混じりだと
    docstring の代わりに実コードを消し、`match_sh_descriptor` が偽の未到達になった)。
  - `photometric.photometric_stereo(lit_only=True)`: 付着影(max(N·L,0) の非線形)で
    最小二乗が偏る既知欠陥を修正。実測 **6.499° → 0.003°**。既定は従来挙動のまま。
  - **TYPEMISS 既知 3 件を全解消**: `pose_error` は宣言 `measurement` に対し実返りが
    (回転誤差, 並進誤差) の 2 つ → 宣言を `table` にし adapter で名前つき dict へ
    (**並進誤差を捨てない**)。`sphere_sdf` / `box_sdf` は座標場を取るのに `points` 宣言
    だった → `grid_coords` を台帳に登録し新語彙 `coordgrid` を入口に。保留理由だった
    「champion を黙って書き換える」は `TYPE_TO_SORT["coordgrid"] = "points"` で解消
    (2-D 橋の tb_ 版は INPUT_ADAPTER が点群から座標場を作っているので、あちらの
    `points` 宣言は嘘ではない)。`test_wave0` green = champion 不変を実測で確認。
- **構造色・異方性の材質族 `matappear`(新 op 7 件)+ `render_beauty(surface=)`**
  (ユーザー: 「鏡面やガラスは?」「CD の虹は?」「ヘアラインは?」): 光線追跡を要さない 3 つ
  ―― 回折(CD)・薄膜干渉(シャボン/陽極酸化)・異方性微小面(ヘアライン)――
  を**波長から**作る。`cie_xyz_from_wavelength`(Wyman 2013 の多ローブ Gauss 近似)/
  `spectrum_to_srgb`(D65 白色順応つき、平坦反射率 1 → sRGB 白 (1,1,1))/
  `thin_film_reflectance`(Airy)/ `grating_wavelengths`(d(sinθo−sinθi)=mλ)/
  `grating_rgb` / `thin_film_rgb` / `ward_anisotropic`。optics 台帳 47 → **54**、
  新カテゴリ `appearance`。`render_beauty(surface="brushed"|"grating"|"thinfilm",
  surface_params=...)` で物体画素の鏡面項を置き換える。テスト +17。
  検算: 膜厚 0 = 基板単体のフレネル(n=1.5 で 0.040000、rel 1e-12)/ λ/4 = 解析値 0.077113 /
  λ/2 = absentee layer / CD 1.6 µm・Δsin 0.35 の 1 次 = 560 nm / 異方性ローブの伸び比 9:1:0.11。
  ★教訓 3 件: (a) 分散は**溝に直交する向き**にしか起きない ―― 溝と同じ向きに光源を振ると
  λ が ±100 nm(不可視)にしかならず「色が出ない」。(b) 実際の格子は**両側**に回折するのに
  +m しか計算せず、解が全部負 → 正の λ だけ残すフィルタが全部落として真っ黒だった
  (本命は m=−2 の 440 nm)。(c) 手組みの球メッシュの**巻き順が逆**だと法線が内を向き、
  render_beauty は例外を出さずに真っ黒を返す。
- **記事を「画像処理の分類別」に再構成(ja/en)**(ユーザー要望): 冒頭の実演を時系列の
  積み増しから、① 合成と計測チャンネル ② 受動計測 ③ 能動計測 ④ 断層 ⑤ 材質の見え方
  ⑥ 作り込みの過程、の 6 分類に並べ直し、分類マップの表(各項目に実測値)を先頭に置いた。
- **静物の X 線 CT(記事図)**: `tools/gen_hero_ct.py` — hero の静物を SDF から**中身の詰まった
  減衰係数ボリューム**(Al 0.46 / Ti 1.20 / PMMA 0.17 [1/cm]、横幅 30 mm・体素 0.210 mm)に
  戻し、74 スライス × 180 ビューを `radon_transform` → 光子ポアソンノイズ →
  `filtered_backprojection` で再構成 → 真値と照合。**Dice 0.882(適合率 0.79 / 再現率 1.00)**、
  μ 誤差 Ti 4.3% / PMMA 6.3% / Al 16.6%(格子球の殻は局所肉厚 2.0 体素 = 部分体積効果)。
  零点は単純逆投影 0.492(その手法に最も有利なしきい値)・24 ビュー FBP 0.452 で 1.8〜2.0 倍差。
  ★教訓: 初回は μ を「/画素」で置いて線積分 p=30 に達し、exp(-p) が光子 1 個を割って
  **対数が飽和**(photon starvation)。復元 μ が 50〜84% 低く、**零点の方が Dice で勝った**
  (0.63 対 0.43)。零点が勝ったらまず自分の物理を疑う。材質別の数字は Dice ではなく
  **再現率**(ラベル内しか見ないので Dice と名乗ると必ず 1.0 に寄る)と明記した。
- **構造化光スキャナを閉ループで組めるようにした(新 op 2 件)**: `fringe.absolute_phase`
  (巻き込み位相 + 粗い絶対推定 → 画素ごとに 2π 次数を確定。空間アンラップと違い島に分かれた
  場面でも絶対、要件は「粗推定の誤差 < π」)と `fringe.triangulate_column`(投影機コラム番号 →
  カメラ視線 × コラム平面の交点 → 深度、閉形式。既知面で 1e-8 一致)。3D 台帳 344 → **346**。
  事例 `examples_3d/structured_light_scan.py`: 球+段差箱+床を描画し、相補 Gray 18 枚 + 位相
  シフト 4 枚の撮影を合成 → 復号 → 三角測量 → **レンダラの真値深度**と mm で照合。
  奥行き 287 mm を **RMSE 0.233 mm(0.081%)**、Gray 復号は 16,521 画素で誤り 0。零点は
  Gray 整数のみ 0.548 mm(2.4 倍)・位相のみ 209.8 mm(901 倍)を判別的に上回る。
  記事図 `tools/gen_hero_structured_light.py`(静物へ 24 枚投影 → RMSE 0.036 mm / 中央値
  0.017 mm / 奥行き 102 mm)。テスト +8(`tests/test_fringe.py`)。
  ★教訓: 最初の実行は **RMSE 78 mm** で、しかも零点(Gray のみ 79 mm)と見分けがつかなかった。
  原因は `look_at` の gluLookAt 規約(-Z 前方)と `render_mesh`/K の CV 規約(+Z 前方、(x,-y,-z))の
  取り違えで、深度は「もっともらしい大きさのまま全部間違う」。零点を同時に測っていなければ
  通していた。相補 Gray(Inokuchi 1984)に替えるまでは固定しきい値が暗い画素だけ誤読していた
  (RMSE 5.3 mm の外れ値の正体)。
- **hero の被写体刷新 + `render_beauty(vertex_albedo=)` + 差別化パネル**(ユーザー: 「ジャガイモにしか見えない」
  「この絵は DirectX で昔からできる、差別化を見せろ」「図で訴求」): 被写体を 4 球 smooth union から
  **SDF/CSG の静物**(ジャイロイド格子球=鋼/三葉結び目=金/歯車=黒鉄、`examples_3d/render_beauty.still_life`)へ。
  物体別の色は新設 `vertex_albedo=(n_mesh,3)`(重心補間、金属は鏡面色も追従、範囲/形状検査)。
  記事には (a) **同シーンの計測チャンネル**(depth/法線/AO/影/`sobel_mag(depth)` 境界 21x、
  `tools/gen_hero_channels.py`)(b) **フォトメトリックステレオ閉ループ**(6 灯 `render_beauty(lambert,linear)`
  → `photometric_stereo`/`_robust` → 真値法線と角度誤差、`tools/gen_hero_photometric_stereo.py`。素朴 LS は
  付着影で 9° 偏り、点灯光源のみ/RANSAC で 0.00x°)(c) **改善の過程モンタージュ**(`tools/gen_hero_making_of.py`、
  素材 `tools/_making_of/`)(d) ターンテーブル(`tools/gen_still_life_turntable.py`)(e) 「2026-09-04 の拡張」章
  (op 数 2D 877/3D 344、新層の表)を追加。テスト +3(vertex_albedo)。
  (f) **復元法線からの再照明 GIF**(`tools/gen_hero_relight.py`): 6 灯撮影 → `photometric_stereo_robust`
  で法線+アルベド復元 → `render_lambertian` で光を一周(左=復元のみ / 右=真値法線)。有限画素の
  中央値角度誤差 **0.000°**、RANSAC が inlier 不足で未定にした 3763/21461 画素は `(0,0,1)` を明示的に
  詰める(嘘の形を作らない)。`integrate_normals` で高さ場も確認。

- **実解剖骨メッシュから手骨格を組み立てる例 `examples_3d/anatomical_hand.py`(ユーザー指摘「手骨も
  今となっては粗い」)**: 記事の手骨 hero は手続きカプセル SDF で実物と並べると粗かった。「正確な骨格」
  は画像生成 AI のもっともらしさでなく**実データの幾何**で担保する方針で、MyoSuite `myo_sim`
  (Apache-2.0、同梱せず `MYO_SIM_DIR`)の OpenSim 由来骨メッシュ 27 個(手根骨 8・中手骨 5・指骨 14、
  実寸 m)を MJCF(include 構成、`<worldbody>` 複数)から **stdlib だけ**で辿って配置(body 木の
  pos/euler 累積、MuJoCo 既定 eulerseq xyz)。`mujoco` があれば forward kinematics と突き合わせ
  (重心 6e-11 m・最近傍頂点 2e-9 m で一致)、無ければスキップを明示。解剖サニティ=指長 中指 123 >
  示指 117.5 > 薬指 112 > 小指 99.5 mm。手背を手首側から見下ろす構図(掌側の豆状骨で背側を判定、
  中指末節骨で指方向を判定)、`render_beauty` 1280px。データ未取得は SKIP(exit 0)。テスト 4 件
  (27 骨・FK 一致・指長順・euler/quat 規約)。記事 ja/en の手骨 hero を差し替え(手続き版は
  ターンテーブル節に残置)。
- **hero レンダの品質修正(Qiita 記事の 1 枚目)+ `render_beauty(vertex_normals=)`**: 記事の
  SDF 彫刻 hero は 640px・marching cubes res=48・**フラット法線**で、ファセット模様と四角い
  スペキュラが見えていた(ユーザー指摘)。`smooth_normals=True` にしても、面から作る頂点法線は
  ボクセル格子の階段を引き継いで**等高線状のバンディング**が残る(1280px で拡大確認)。等値面の
  法線は定義から ∇f/|∇f| なので、`examples_3d/render_beauty.py` に `sdf_vertex_normals`(SDF 勾配
  `np.gradient` を頂点で三線形サンプル)を追加し、`render_beauty` / `render_regolith` に
  `vertex_normals=(n_mesh,3)` の注入口を追加(メッシュ行のみ上書き、地面は既定、単位正規化、
  形状/非有限は ValueError)。hero は res=128・1280px・ss=2・AO 64・shadow_res 1024 で再生成
  (AO/影が支配的で所要時間は 640px と同じ ~80 s)。記事の画像 URL は `?v=2` で imgix キャッシュを
  バスト。テスト 3 件(既定法線の明示渡しは float 丸めまで一致/解析法線は陰影だけ変えシルエット不変/
  不正入力拒否)。
- **精度ユニオン型ストレージ(`precision_union.py`、公開: `fullseye.PrecisionUnion`)** —
  配列をタイルに切り、**各タイルを局所エントロピーに応じた最小ビット深さ**(`{0,1,2,4,8,16}`
  bit/要素の union。定数=0bit、2値=1bit、平滑=4bit、繁雑=8/16bit)で保持する。
  タイルごとにアフィン(`値=offset+code*scale`)と unit-scale 整数の 2 候補を計算し
  少ビットな方を採用、sub-byte はビットパックするので 2bit タイルは実際に 1/4 バイト
  で収まる。整数(および整数値 float)は**無損失**、float は指定 `atol` 内。呼び出し側は
  タイルのビット深さで分岐せず `to_dense/threshold/mean/map_pointwise` を一元的に使える
  (定数タイルは復号せず offset だけで処理する fast path つき)。numpy+stdlib のみ。
  実測(512×512): セグメンテーションラベル **17.0x**、64 枚ラベルボリューム 17.0x、
  深度 float32(atol=0.02)**4.0x**、平滑勾配 1.3x。自然画像 uint8 は 0.98x で
  **わずかに損**(高局所エントロピーで 8bit を割れず、per-tile メタデータが overhead)—
  勝ち筋はラベル/領域マップ・平滑深度・CAD/合成・3D ボリューム(fullseye のマシンビジョン
  データ)であることを honest に記録。既知技術(ブロック適応量子化+ビットパック)の
  組合せで、新規性は「異種精度ストア上の型付き一元処理層」にある。速度化は Python
  タイルループの overhead が定数タイル近道を食っており、ベクトル化が前提(現状は
  メモリ削減が主効果)。**遅延アフィン `scale_shift(a,b)`** を追加: `値=offset+code*scale`
  の代数から `offset'=a*offset+b, scale'=a*scale` でパックコードを一切触らず O(タイル数)
  で `a*x+b` を返す(コードバッファは元と共有=コピーなし)。明るさ/コントラスト/正規化の
  連鎖はメタデータ1パス+最後に1回だけ decode に畳める。遅延代数のみなら dense の `a*x+b`
  連鎖比 ~100x、materialize 込みでも数 op 連鎖で明確に速い(実測)。`threshold` は逆に
  dense(完全ベクトル化・帯域律速)に Python ループでは勝てない旨を docstring に honest に明記。
  **昇格(PoC→機能): N-D 対応 + ディスク永続化**。タイリングを任意次元に一般化(共有
  `_blocks()` ジェネレータ、per-axis タイルサイズ可)し、**3D ボリューム・スタック・動画**を
  扱えるように(最大の勝ち筋)。実測: ラベルボリューム `(64,128,128)` uint8 で **15.9x**
  (無損失)、深度ボリューム float32(atol=0.02)**3.9x**、自然画像 uint8 は 0.98x で不変
  (honest)。`save`/`load`(`.npz`、`allow_pickle=False`、ヘッダを並列配列化+パック本体を
  連結)でメモリ勝ちがそのままファイル勝ちに(構造的ラベルボリュームで **on-disk 378x**、
  npz の gzip も乗る)。1D/2D の既存 API・挙動は不変。例 `examples/precision_union_volume.py`
  (PASS 終端、2 regime + 遅延アフィン + honest な非勝ちを実演)。
  **op パイプライン統合(遅延実行)**: `fullseye.apply` / `run_pipeline` が `PrecisionUnion`
  を入力に受ける。`precision_union.LAZY_OPS`(`identity`/`invert`/`scale_clip`)にある op は
  **materialize せずヘッダ代数+タイル単位 clip で実行しユニオンのまま返す**(O(タイル数))。
  表に無い最初の op で 1 回だけ materialize して通常経路(coerce/契約変換/台帳)へ。整数・bool
  ユニオンは `/255` 契約変換と台帳記録が通常経路の責務なので遅延せず materialize(parity 固定)。
  GPU 経路(`device!="cpu"`)は dense を要するので materialize。新 `clip(lo,hi)`: ヘッダから
  各タイルの値域を O(1) で判定し、**窓内=不変(コード共有)/窓外=定数化/跨ぎだけ decode→
  再量子化**。**精度契約**: ユニオンは `from_array` で受け入れた `atol` を保持し、`scale_shift`
  は |gain| 倍で伝播、`clip` の跨ぎ再量子化はその atol で行う(無損失ユニオン=整数ラベルの
  clip は無損失、float は符号化 atol を超えない)。この契約は開発中に「タイル自身のステップ/2」
  という誤った契約(4bit で厳密だったタイルに 0.067 の誤差を許した)をテストで摘発して修正した
  もの。**drift 防止**: `LAZY_OPS` の (a,b)→gain/offset 写像は ops.py と二重管理なので、
  `apply(pu,op).to_dense() == apply(dense,op)` の parity テストで実 op に固定(乖離は CI 失敗)。
  **整数ユニオンも遅延**: uint8/uint16(文書化されたセンサ dtype)と bool のユニオンは `/255`
  等の契約変換を `scale_shift(1/s,0)`(純 gain、無損失のまま)で遅延実行し、dense 経路の
  `_contract_dtype` と**同じ台帳記録**(`dtype_converted`, source="input")と `on_error="raise"`
  の拒否を鏡写し(`api._pu_contract`)。int64 等はデータ依存の除数(`_dtype_scale`)なので
  materialize。→ 最大の勝ち筋(uint8 ラベルボリューム)が点 op 連鎖を通じて一度も materialize
  されない。**clip の厳密化**: `_Tile.cmax`(実際に存在する最大コード)でタイル値域を厳密に
  (従来の保守的過大評価が「範囲内タイルを偽の跨ぎ」にし 16bit 再量子化で 7.5e-6 の誤差を
  出していた — テストで摘発)。跨ぎタイルの処理は 3 段階: (a) 境界がコードグリッド上なら
  **コード空間で clip**(同ビット、値の decode 不要、厳密)(b) 無損失ユニオン(atol=0)なら
  **raw float64 タイル(bits=64)**で厳密保持(精度契約を守りメモリが払う。planner は選ばない)
  (c) それ以外は atol で再量子化。※(2^b−1) 等分グリッドの性質上 k/4 のような値は厳密表現
  不可(4 は 2^b−1 でない)— 遅延アフィンは実数では厳密だが float64 の結合順で dense と ulp
  差(~1e-16)が出る。parity は atol=1e-12(16bit 半ステップ 7.6e-6 とは 6 桁差)。テスト計 60 件。
  **lazy `threshold`(`threshold_lazy` / `LAZY_OPS["threshold"]`)**: `(v > a)` を 0/1 の float64
  ユニオンとして返す。定数タイルと**片側タイル(ヘッダ値域で判定)は O(1) で定数化**、跨ぎだけ
  decode→1bit。厳密(atol=0)、≤1 bit/要素、dense op と完全一致。ラベル/深度データで最頻の op を
  通じて**メモリ勝ちが伝播**する: ラベルボリューム (64,128,128) uint8 で union 14.8x → threshold
  後 **616.8x**(238 タイル定数 + 18 タイル 1bit)。速度も **1.74 ms vs dense op 6.63 ms(3.8x)**
  — dense は /255 変換+比較を 100 万ボクセルに払うが lazy は大半をヘッダで決める(これは
  Python ループで dense に勝てなかった dense-出力 `threshold()` とは別物: 出力もユニオンなので
  decode/scatter が無い)。テスト計 64 件。
  **ユニオンで閉じる op を拡充(勝ち筋=閉包性)**: `apply` の n-ary 枝と feature 枝が
  `PrecisionUnion` を受ける。**2 入力(`LAZY_NARY`、同形・同タイリングの 2 ユニオン)**:
  `union2`/`intersection`/`difference`/`symm_difference`(`mask_binop`: 0/1 化は dense と同じ
  `> 0.5`、定数タイル代数 `x|1=1, x|0=x(コード共有), x&0=0, x&1=x, 1&~x=NOT x(ヘッダ反転)`
  で大半を O(1) 決定、両方非定数のタイルだけ decode)、`max_image`/`min_image`(`extremum_with`:
  片方定数なら他方を定数で片側 clip=ヘッダ判定、両方非定数だけ decode、atol は max で伝播)。
  タイリング不一致は materialize。**feature(`LAZY_FEATURES`、ユニオン→スカラ)**: `area_frac`
  (定数 O(1)+1bit は popcount)、`min_max_gray`(=clip 後の max、**ヘッダのみ O(タイル数)**)、
  `intensity`(=clip 後の mean、`clipped_mean` で再量子化なしに厳密)。`threshold_lazy` は
  1bit タイルを**ヘッダ書換だけ**で処理(コード共有)。実測(ラベルボリューム (64,128,128)):
  集合演算 **lazy 0.6–0.7 ms vs dense 8.3 ms(~12x)、結果 400–1300x・≤1bit**、`max_image`
  **47x**、`min_max_gray` **82x**、`area_frac` **34x**。parity テストで全 op を dense に固定。
  テスト計 88 件(test_precision_union 75)。
- `fullseye.__version__` はパッケージメタデータ(= pyproject の version)を単一
  真実源として解決するようになった。従来はハードコードで、0.1.5 でも `"0.1.0"` を
  返していた。ソース/sdist では `api.py` 隣の `pyproject.toml`、インストール時は
  `importlib.metadata` から引く。
- **exact geometric predicates(`predicates.py`、公開: `fullseye.orient2d/orient3d/incircle/insphere`)** — 向き・内接円・内接球の判定を返す。float64 の行列式は near-collinear/coplanar/cocircular で**符号を誤る**(線上補間点のスイープで naive は約 19% 誤符号)。Shewchuk 流の 2 段適応(float 高速フィルタ→`fractions.Fraction` の厳密フォールバック。float64→Fraction は lossless)で**常に正しい符号**を返す。stdlib+numpy のみ(bignum/C 拡張なし)。凸包(`_convex_hull_xy`)の turn 判定をこれに載せ替えて堅牢化。
- **robust geometry queries(`geompred.py`、公開: `fullseye.point_in_polygon/point_in_convex_polygon/is_convex_polygon/point_in_tetrahedron/point_in_convex_polytope/is_delaunay_2d/mesh_orientation_consistent`)** — 上の exact predicates を、naive float で符号が反転する**組合せ判定**に使う消費層。内外判定は 3 値(`+1` 厳密内 / `0` 境界上 / `-1` 厳密外)で境界を明示。`point_in_polygon` は winding のエッジ交差を `orient2d` の厳密符号で決めるので、辺・頂点に厳密に乗る点を境界として正しく返す(整数座標の実測: 全エッジ点を境界検出)。near-edge スイープでは**naive float winding が robust と 8.64% 食い違う**(=naive が誤る)。`is_delaunay_2d` は各三角形の外接円が空かを `incircle` で検査し違反 `(三角形, 点)` を返す(cocircular は非厳密なので誤検出しない)。`mesh_orientation_consistent` は隣接面が共有エッジを逆向きに辿るか(非多様体/向き反転)を報告。stdlib+numpy のみ。
- `scale.scale_class` のタイル可否がカテゴリ推測から**実測**に。カテゴリだけの
  分類は 141 個の非局所 op(region の skeleton/distance/形状、gray のヒストグラム、
  edges の勾配強度/コーナー/DoG、多スケール texture、TV/拡散/変換系 smoother)を
  `tile_safe=True` と偽っていた。これらを `_NOT_TILE_SAFE` に列挙し、正規化で
  スケールだけずれるものは新クラス `global_reduce`、残りは `global`/`compute_bound`
  として理由つきで返す。3 プローブ×2 パラメータのライブ計測テストが、tile_safe と
  分類した op が実際にタイルで壊れないこと(完全性)と一覧が陳腐化していないこと
  (非陳腐化)をロックする。`process_tiled` の消費者は実行時に居らず助言専用なので
  実行時挙動は不変。
- 進化ブリッジ(`backends_typed`)に per-op tunable override を追加し、
  `running_gaussian_foreground` は検出感度を支配する `var_init` を振れるように
  なった(既定ヒューリスティックは効きの薄い `alpha` を選んでいた)。公開 op の
  既定値は不変。

## 0.1.5 — 2026-09-03 (main since 2026-08-31)

**Summary (en)**: the largest release so far — 63 feature/fix commits, 2,600 files, +219k lines.
Registry now measures **870 distinct 2-D ops + 344 3-D ops + 417 ledger ops** (math 26, optics 47,
light field 17, photon counting 17, specular 13, motion magnification 9, quaternion 19, FMCW 8,
acoustics 19, interferometry 9, tomography 17, volume colour 11, representation 42, CAD 4,
annotate 46, gfx2d 32, image metrics 24, colour transport 11, forensics 16, astro stacking 14,
video streaming 16).
Full suite: **10,854 passed / 171 skipped / 3 xfailed / 0 failed**. Four things a user notices:
(1) `apply()` now warns once per op when it silently fell back, and `fullseye.fallbacks()` shows
the ledger; (2) 32 measured behaviour changes from the adversarial review (listed below, several
are corrections of wrong answers); (3) a lens-design / illumination-design / image-formation layer
(`raytrace`, `lensopt`, `illumdesign`, `lensimage`, 47 ops); (4) 39 new worked examples, every op
has one, and the op docs (`docs/ops/**`) are generated from the registry with drift CI.

### 新しい op 族(すべて numpy(+scipy)で動作、重い依存は optional)

- **光学設計・照明・結像(47 op、`opsoptics`)** — `optics`(近軸/波動/偏光 18)、`raytrace`(実光線追跡・OPD→Zernike・Seidel・公差 MC、**実硝材 Sellmeier 20 種**(refractiveindex.info ミラーで定数照合)、**非球面 `asph=(A4,A6,…)`**、`chromatic_shift`、実絞りへの主光線エイミング `chief_ray`)、`lensopt`(**減衰最小二乗の最適化** `optimize_lens` / `merit_function` / `bend_singlet` — Coddington・Descartes・A4=kc³/8 の閉形式で検証)、`illumdesign`(**照明設計** `light_source` / `irradiance_map` / `illumination_uniformity` / `defect_contrast` / `lighting_sweep` / `illumination_design` — cos⁴ 則、鏡面での最良仰角 = 90°−2×斜面、候補族の順位表)、`lensimage`(**設計レンズで撮る** `psf_from_opd` / `distortion_map` / `render_through_lens` / `defect_dataset` / **校正閉ループ** `calibration_views`)。
- **ビジョン設計・仮想 MV 環境** — `visiondesign`(要求分解能から焦点距離・F 値・被写界深度・検出限界を紙の上で)、`visionlab`(設計→限界→仮想部品→撮像→検査の一気通貫)、`defectgen`(傷/孔食/割れ/しみの合成)。
- **センサ物理** — `lightfield`(17)、`photoncount`(17、時間分解・光子計数)、`specularity`(13、鏡面/拡散分離・GGX・偏光分離・ロバスト光度ステレオ)、`motionmag`(9)、`quatimage`(19、四元数画像)、`rangedoppler`(8、FMCW)、`acoustics`(19)、`interferometry`(9、コヒーレンス走査)、`tomography`(17)。
- **表現・描画・計測・来歴** — `reprconv`(42、表現変換)、`gfx2d`(32)+`drawlist`/`drawstyle`、`annotate`(25)、`palette`(役割で配色、赤緑の対を既定から外す)、`imgmetrics`(24、差を測る op — 外部基準で 5 op 検証)、`colortransport`(11)、`imgforensics`(16)、`astrostack`(14)、`cadmap`(4)、`volcolor`(11)、`mathops`/`opsmath`(26)、`ops1d`。
- **3D 体積** — `volregion` / `volgray` / `volxform` / `volprobe` / `volfreq` / `volrestore`(体積の領域・濃度・変形・探針・周波数・復元)、3D domain/boundary 6 op、`render_regolith` / `brdf_hapke` / `brdf_lommel_seeliger` / `shadow_raycast`(太陽 0.53° の本影・半影)/ `mesh_displace_fbm` / `mesh_scatter_boulders` / `terrain_region_mask`(イトカワの光と影を実画像 AMICA と 4 指標で照合)。
- **Studio** — `param_specs`(op パラメータの型適合ウィジェット 81+66)、右クリックの全ビュー、Feature Inspection 2D/3D、対話 3D ビューア、タブエディタ / watch / 実行制御。

### 2026-09-03 追加: 解像度管理・図注・動画ストリーム・高速化(実測で着手)

- **解像度管理(`meshres`、ops3d `resolution` 15 op)** — 「点群の粗い部分と密な部分の使い分け」を測って直す。`mesh_edge_stats`(辺長 p95/p5、UV 球 5.4・イトカワ実測 2.7)、`mesh_detail_map`(粗さ・実データの細部・合成起伏の重み)、粗い所だけ細分 `mesh_split_long_edges`(頂点不変)、等方リメッシュ `mesh_isotropic_remesh`(5.4→1.7、面積誤差 <1 %、閉多様体)、`mesh_sample_points`(Poisson 表面標本)。**学術用途では間引きを安易に行わない**規律を op に焼き込む: `mesh_lod_chain` / `mesh_select_lod` は各段の幾何誤差と画面誤差 px を返し、`mesh_decimate_preserving` は細部の頂点を厳密固定(誤差 1e-16)で `max_error` 超は**拒否**、`mesh_reduction_report` / `pc_thinning_report` は失ったものを数える(孤立点の除去数、`pc_poisson_disk` は 0)。`pc_density` / `pc_fill_sparse` / `pc_density_equalize` / `pc_lod_chain`。`meshrepair.decimate_qem(protect=)` 追加。
- **図注(annotate `paper` 21 op + ops3d `annotate3d` 7 op)** — 学術図の作法を op に: 肘つき引き出し線(衝突回避)、番号マーカー+凡例、寸法線、角度、1/2/5×10^k スケールバー、方位、インセット拡大、マスク輪郭、経路文字、カラーバー、パネル記号、複数パネル組版(`*_layout` 8 op は幾何だけを table で返す)。3-D は `pose`/`K` で射影した矢印・ラベル・スケールバー(短縮を正直に)・座標軸・箱・距離、`depth=` で隠れたアンカーは破線+白抜き。族ガイド `docs/ops/annotate/guides/figure_annotation.md`。
- **動画ストリーム(`videostream` / `opsvideostream` 16 op、2 波)** — `FrameRing`(直近 N 枚をフレームの dtype のまま: uint8 1080p×5 = 10 MB、float64 一括 1 秒は 475 MB)、状態つき op。第 1 波(8): `TemporalMedianWindow` / `MovingAverageWindow` / `BackgroundSubtractionWindow` / `FrameDifference` / `ExponentialBackground` / `RunningStats` / `OpticalFlowStream`。第 2 波(8): `MotionHistoryImage` / `MotionEnergyImage`(Bobick–Davis 動き履歴/エネルギー)、`ThreeFrameDifference`(Collins・二連続差分の AND でゴースト除去)、`RunningGaussianForeground` / `RunningGaussianBackground`(Wren *Pfinder*・画素ごと単一ガウス、k-σ 前景 — 固定閾値の `ExponentialBackground` の上位)、`TemporalBilateral`(時間バイラテラル・動きをゴーストにせず静止部を雑音除去)、`Deflicker`(輝度脈動を打ち消す)、`SceneCutDetection`(ヒストグラム χ² でショット境界)。`VideoPipeline`(台帳 op・状態つき op・callable を混ぜ、失敗時は状態リセット+台帳 `source="stream"`)。台帳の一括 op は同クラスの再生なので **ストリームと一括がフレーム単位で一致**。`iter_frames(dtype="uint8")` で整数素通し(1080p 読み込み 18→約 180 fps)。videops と同名にしない(因果窓は別名)。**per-frame スループット計測 `tools/bench_ops.py --set video`**(ring メモリのみ、fps 予算判定: 720p float64 で deflicker 152 fps・frame_diff 101 fps 〜 per-画素中央値/窓の temporal_median・background_subtraction・temporal_bilateral は 10〜15 fps)。
- **CPU 高速 twin(`fast`、41 op、既定 OFF)** — `FULLSEYE_FAST=1` または `apply(..., fast=True)` で cv2/IPP の twin を使う。accel と同型の parity ゲート(5 (a,b)×6 画像、内部 <5e-3、二値 op は不一致率 0)を **通ったものだけ**登録: gaussian 8.6×、median k=5 29×、gerode 14.6×、gopen 7.6×(2048²、熱定常でない同 run 相対)。clahe(0.135)/ bilateral(0.121)/ 回転・拡縮(スプライン次数)/ equalize / otsu(二値で 0.004)は**速いが違うので載せない**(`fast.NOT_LISTED`)。uint8 整数カーネル `fast.apply_uint8`(median k=5 185×、box 27×、gopen 50×; gaussian は 1.17/255 ずれるので除外)。
- **`FULLSEYE_FAST` 既定は OFF を維持(計測で判断)** — `tools/bench_ops.py --set core --sizes 1080p` を FAST=0/1 で比較: テーブルの 10 op が 1.3〜10×(gerode 10×、gaussian 5.3〜5.8×、mean_box 4×、sobel_mag/canny/std_filter 1.5〜1.8×)、dtype 変化ゼロ、テーブル外の op は経路同一で不変。速度は大きいが cv2 twin は内部差 5e-3 を持ち込み、本ライブラリの**再現性(SHA-256 ピン留め)を全ユーザーに対し暗黙に破る**ため既定 ON にしない。速度が要る動画/リアルタイム時に `FULLSEYE_FAST=1` で明示 opt-in する設計。
- **uint8 の fail-closed** — 従来 `apply()` は uint8 を拒否せず、gaussian が uint8 を返し threshold が全 1 を返していた(`docs/design/PERF_MEMORY_VIDEO_SURVEY.md` §1.3)。`on_error="raise"` は `ValueError`、既定は `/255`(uint16 `/65535`)に変換し台帳に `source="input"` で記録。float64 入力の結果は 1 ビットも変わらない(SHA-256 で固定)。`_coerce_input` の `np.unique` を O(N) に(region op 2 倍速)、ACCEL 逆引きをキャッシュ。
- **ベンチ台(`tools/bench_ops.py` + `bench/bench_ops_baseline.json`)** — op×サイズ×dtype の ms / Mpx/s / メモリ倍率 / 出力 dtype / fallback / 入力破壊を同 run 相対で記録、`--baseline` で ±30 % 退行を検出。ノイズ画像必須(median は内容で 10 倍変わる)。初回で `cv_dist` が float32 を返していた契約違反を発見→修正。
- 調査報告 `docs/design/PERF_MEMORY_VIDEO_SURVEY.md`(65 op 実測: 遅さの正体は scipy.ndimage 単スレッド float64、1080p 30 fps に届くコア op は 56 中 25、GPU 常駐 5-op 連鎖 2.1 ms/フレーム)。

### 利用者が気づく挙動変更(要注意)

- **`apply()` / `run_pipeline()` に `on_error="fallback"|"warn"|"raise"`**(環境変数 `FULLSEYE_ON_ERROR`)。既定でも op ごとに 1 回 `FullseyeFallbackWarning` が出る(`warnings.filterwarnings("ignore", category=fullseye.FullseyeFallbackWarning)` で消せる)。`fullseye.fallbacks()` / `fallback_counts()` が台帳(直近 256 件、出所 op/gpu/input/import)。GPU は初回失敗で Circuit Breaker が開く(`fullseye.reset_gpu()`)。
- **`fscript`**: `mean_gray/min_gray/max_gray` は 0..1 の比率 / 署名済みレシピは digest 変更で再署名が必要 / `read_image` は `base_dir` 内に限定 / タプル演算・添字・数値字句が厳格化。
- **`measuring1d`**: `amplitude` = 濃度差(旧 勾配ピーク ≈0.32×)、`threshold` も濃度差基準、`row/col/dist` 追加 / `metrology` は実形状で再フィット(楕円/矩形が円扱いだった)。
- **`calib.camera_calibration` は (row, col) 入力**(fx↔fy, cx↔cy が入れ替わっていた)/ `caltab.find_marks_and_pose` は失敗で例外(旧 identity)。
- **`algo`**: 番兵 0.0→−1.0(`is_prime` / `segments_intersect` / `edit_distance` / `point_in_polygon` / `lcs_length`)、2^53 超の整数は `ValueError`、graph n ≤ 5e6。
- **`imgio.save` は uint8 を彩色しない** / 切れた JPEG は `ValueError`(旧 黙って部分画像)/ 偶数線幅が 1px 細く / `to_float01(int16)` はアフィン / RGBA 保存の ABGR 入替を修正。
- **`pnp3d`**: 完全平面入力は平面経路で解く / `bundle3d` は `scale_anchor` で尺度固定(×0.7〜213 に発散していた)/ `register(init="auto")` / PPF 投票の角度符号を修正。
- **`raytrace`**: 数値引数に bool / 文字列を渡すと `ValueError`(旧 `"50"` → 50.0)、`stop` は整数のみ、`mirror` は bool のみ、零長の方向ベクトルは拒否、屈折率公差は硝材のみ(空気層には掛けない)、`n < 1` になる摂動は `ValueError`。`optimize_lens` は `status`(converged / stalled / iterations)を返し、bounds は初期値にも適用。
- **`vol_resize`** が定数体積の隅を 0.42 にしていたのを修正 / `convol_image` は畳み込み(相関だった)〔**訂正 2026-09-05**: 実装は意図して `correlate` のまま —— HALCON の `convol_image` はマスクを反転しない相関で、scipy の `convolve` は反転する。この記述は逆だった〕/ `radon` の既定角 135°。
- 進化エンジン: NaN fitness が champion になれない / RPCA の入力縮小で欠陥が消えない / pyramid の 1px ずれ修正。

### 構造・品質

- **fail-soft 3 層の沈黙を解消**: 全 backends(31 本 + macro/typed)の `_safe` を `backend_safe.guard()` に一元化(記録・strict・sanitize)。設計根拠は `docs/design/TRIZ_DESIGN_PATTERN_MATRIX.md`。
- **CI 常設**: `tests/test_op_probe_ledger.py` + `docs/OP_PROBE_ALLOWLIST.json`(退化 op は理由付き許容、新規は fail)、typed ブリッジの sort 跨ぎ恒等/定数検査、OP_CATALOG / SENSOR_PLAYBOOK / 記事展示 / op docs / Studio help の drift 検査、`examples2d` 両方向検査、**op→example 100 %**(3D 317 / 2D 860)。
- 徹底敵対レビュー 7 領域 72 件 + 前回残 8 件 + 死んだ op 12 件 + 同名 4 組 + ブートストラップ 34 本を修正(`docs/KNOWN_ISSUES.md` に再現手順)。Codex 読取レビュー 3 巡(13 + 10 件)を実コード検証のうえ反映。
- **op ドキュメント体系**: `docs/ops/**`(per-op ノート 1,500+、24 ファミリガイド、全 snippet 実行検証)を `tools/opdocs.py` が生成し Studio help に変換、`docs/OP_CATALOG.md` は登録簿から生成。

### 記事・その他

- Qiita 総合紹介記事 ja/en を 860 / 317 / HALCON 981(42.4 %)へ更新、展示 141 点、イトカワの新静止画(Hapke + レイキャスト影)を追加。`tools/qiita_patch_overview.py`(GET 退避 → 画像 HEAD 全数 → 縮小ガード → PATCH → 検証)。
- サンプルデータは非同梱(`fullseye samples list/open/download`、fail-closed)。

## 0.1.4 — 2026-08-31

`em_skeleton`(EM93 で検証)、骨格グラフ 2D/3D、3D morphology の scipy 経路 + ball SE + open/close。733 + 271 op、6,301 テスト。

## 0.1.3 — 2026-08-30

バグ一掃リリース: KNOWN_ISSUES 5 件(`count_obj` 8 連結 / `sk_frangi` ノブ配線 / XLD トレース順 / CLAHE 双線形補間 / DStretch RGB 受理)。Studio に Feature Inspection 2D/3D・対話 3D ビューア・`disp` 系ディレクティブ。`pyproject.toml` の BOM/cp932 化け(PowerShell 書込み事故)を復元。

## 0.1.2 — 2026-08

セキュリティと i18n: GitHub Actions を commit SHA に固定、`fullseye-rag` の英語ヘルプ。

## 0.1.1 — 2026-08

bare-install 修正: 3D レジストリ(`ops3d`)が numpy + scipy のみでも import できる。

## 0.1.0 — 2026-08-01

初回公開: 約 1,000 の型付き画像処理 / 幾何ビジョン op(numpy ネイティブ、HALCON 語彙)、進化エンジン、Studio、C/Python codegen。
