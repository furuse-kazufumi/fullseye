# レシピの GPU 経路(生成物)

`tools/gen_gpu_routes.py` が `fullseye.explain_pipeline(stages, (2048, 2048), device="auto", assume_cuda=True)` を既存のレシピ全部(`fullseye/data/RECIPE_INDEX.json`)に当てた表。手で直さない。
**前** = 領域の解析の族(`accel_label.ADOPTED`、34 op)を経路から外した場合、**後** = 今の経路。
`assume_cuda=True` は CUDA・CuPy・空き VRAM のある機械として経路表だけで決める(GPU の無い CI でも同じ表)。

| 2 段以上のレシピ 230 本・605 段 | GPU の段 | 全段 GPU | 切り替わり | 往復の見込み |
|---|---:|---:|---:|---:|
| 前 | 0 | 0 | 0 | 0 |
| 後 | 0 | 0 | 0 | 0 |

| レシピ | 前: 切替 / 往復 | 後: 切替 / 往復 | 後の段(CPU の段は理由つき) |
|---|---:|---:|---|
| Denoise — bilateral + unsharp | 0 / 0 | 0 / 0 | bilateral[CPU:env_cpu] → unsharp[CPU:env_cpu] |
| Denoise — total variation | 0 / 0 | 0 / 0 | sk_tv[CPU:env_cpu] |
| Denoise — median | 0 / 0 | 0 / 0 | median[CPU:env_cpu] |
| Edge — Sobel + Otsu | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → sobel_amp[CPU:env_cpu] → otsu[CPU:env_cpu] |
| Edge — Canny | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → canny[CPU:env_cpu] |
| Segment — blob / coin | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → otsu[CPU:env_cpu] → fill_up[CPU:env_cpu] → remove_small[CPU:env_cpu] |
| Count — blobs | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → otsu[CPU:env_cpu] → fill_up[CPU:env_cpu] → count_obj[CPU:env_cpu] |
| Binarize — document (adaptive) | 0 / 0 | 0 / 0 | adaptive_gauss_thresh[CPU:env_cpu] |
| Enhance — CLAHE contrast | 0 / 0 | 0 / 0 | clahe[CPU:env_cpu] |
| Enhance — histogram equalize | 0 / 0 | 0 / 0 | equalize[CPU:env_cpu] |
| Enhance — gamma | 0 / 0 | 0 / 0 | gamma[CPU:env_cpu] |
| Sharpen — unsharp mask | 0 / 0 | 0 / 0 | unsharp[CPU:env_cpu] |
| Sharpen — highpass | 0 / 0 | 0 / 0 | highpass[CPU:env_cpu] |
| Texture — Gabor | 0 / 0 | 0 / 0 | gabor[CPU:env_cpu] |
| Texture — local std | 0 / 0 | 0 / 0 | std_filter[CPU:env_cpu] |
| Keypoints — Harris corners | 0 / 0 | 0 / 0 | sk_corner_harris[CPU:env_cpu] |
| Blobs — Difference of Gaussians | 0 / 0 | 0 / 0 | sk_dog[CPU:env_cpu] |
| Morphology — gradient | 0 / 0 | 0 / 0 | morph_grad[CPU:env_cpu] |
| Shape — distance transform | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → otsu[CPU:env_cpu] → distance_transform[CPU:env_cpu] |
| Spots — local maxima | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → local_max[CPU:env_cpu] |
| FA — scratch on hairline metal | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → sk_rolling_ball[CPU:env_cpu] → threshold[CPU:env_cpu] → select_shape[CPU:env_cpu] |
| FA — dent and foreign fibre on resin | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → hx_plane_deviation[CPU:env_cpu] → threshold[CPU:env_cpu] → select_shape[CPU:env_cpu] |
| FA — engraved lot code (binarize for OCR) | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → otsu[CPU:env_cpu] → select_shape[CPU:env_cpu] |
| FA — count holes in a back-lit plate | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → sk_clear_border[CPU:env_cpu] → count_obj[CPU:env_cpu] |
| FA — weld porosity (X-ray) | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → local_threshold[CPU:env_cpu] → select_shape[CPU:env_cpu] |
| Measure — diameter of a bright round part | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → otsu[CPU:env_cpu] → fill_up[CPU:env_cpu] → diameter_region[CPU:env_cpu] |
| Inspect — roundness of a punched disk (circularity) | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → fill_up[CPU:env_cpu] → circularity[CPU:env_cpu] |
| Preprocess — remove salt-and-pepper impulses before measuring part area | 0 / 0 | 0 / 0 | median[CPU:env_cpu] → otsu[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Preprocess — denoise a flat field and verify the residual noise level | 0 / 0 | 0 / 0 | median[CPU:env_cpu] → estimate_noise[CPU:env_cpu] |
| Inspect — count parts under strongly uneven illumination (local threshold) | 0 / 0 | 0 / 0 | local_threshold[CPU:env_cpu] → opening_circle[CPU:env_cpu] → count_obj[CPU:env_cpu] |
| Preprocess — flatten an illumination gradient with a plane fit, then count parts | 0 / 0 | 0 / 0 | hx_plane_deviation[CPU:env_cpu] → otsu[CPU:env_cpu] → count_obj[CPU:env_cpu] |
| Inspect — split touching round parts and count them (distance-transform peaks) | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → dist_transform[CPU:env_cpu] → xsk2_h_maxima[CPU:env_cpu] → count_obj[CPU:env_cpu] |
| Measure — part area with a k-means intensity segmentation | 0 / 0 | 0 / 0 | sg_kmeans_intensity[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Measure — part area with hysteresis thresholding | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → hysteresis_threshold[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Measure — hole area fraction of a washer | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → area_holes[CPU:env_cpu] |
| Inspect — count punched holes in a plate (Euler number) | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → euler_number[CPU:env_cpu] |
| Measure — orientation angle of an elongated part | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → orientation_region[CPU:env_cpu] |
| Measure — equivalent-ellipse semi-axes of an oval part | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → elliptic_axis[CPU:env_cpu] |
| Measure — equivalent-ellipse angle Phi of a turned bar (elliptic_axis) | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → elliptic_axis[CPU:env_cpu] |
| Measure — anisometry (aspect ratio) of an oval part | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → otsu[CPU:env_cpu] → eccentricity[CPU:env_cpu] |
| Measure — area and position of the largest part in a cluttered scene | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → select_largest[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Measure — convex-hull area of a C-shaped part | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → get_region_convex[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Inspect — convexity of a C-shaped clip (gap detection) | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → convexity[CPU:env_cpu] |
| Measure — length of a thin wire or scratch | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → diameter_region[CPU:env_cpu] |
| Measure — wall thickness of a bar-shaped part | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → get_region_thickness[CPU:env_cpu] |
| Inspect — count the arms of a branched part (skeleton end points) | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → opening_circle[CPU:env_cpu] → skeleton[CPU:env_cpu] → r2_endpoints_skeleton[CPU:env_cpu] → count_obj[CPU:env_cpu] |
| Preprocess — remove dust specks, then count the real parts | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → remove_small[CPU:env_cpu] → count_obj[CPU:env_cpu] |
| Inspect — dark pits on a bright surface (black top-hat) | 0 / 0 | 0 / 0 | bothat[CPU:env_cpu] → threshold[CPU:env_cpu] → count_obj[CPU:env_cpu] |
| Inspect — bright spots on a vignetted background (white top-hat) | 0 / 0 | 0 / 0 | gray_tophat[CPU:env_cpu] → otsu[CPU:env_cpu] → count_obj[CPU:env_cpu] |
| Inspect — count bright round blobs (Laplacian-of-Gaussian detector) | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → xsk_blob_log[CPU:env_cpu] |
| Inspect — count circular holes with the Hough circle transform | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → cv_hough_circles[CPU:env_cpu] |
| Inspect — count corners of rectangular parts | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → cv_good_features[CPU:env_cpu] |
| Measure — edge column from the gradient projection profile | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → sobel_amp[CPU:env_cpu] → img_to_projection_profile[CPU:env_cpu] |
| Measure — edge position on a 1-D grey profile (derivative peak) | 0 / 0 | 0 / 0 | img_to_signal[CPU:env_cpu] → tb_smooth_funct_1d_gauss[CPU:env_cpu] → tb_derivate_funct_1d[CPU:env_cpu] |
| Measure — sub-pixel edge position along a caliper line | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → m1_measure_pos[CPU:env_cpu] |
| Inspect — count bright bars crossed by a caliper (edge pairs) | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → m1_measure_pairs[CPU:env_cpu] |
| Measure — count all edges along a caliper line | 0 / 0 | 0 / 0 | m1_measure_pos[CPU:env_cpu] → count_contours[CPU:env_cpu] |
| Measure — sub-pixel area of a round part from its iso-contour | 0 / 0 | 0 / 0 | threshold_sub_pix[CPU:env_cpu] → area_center_xld[CPU:env_cpu] |
| Measure — maximal diameter of a part from its sub-pixel contour | 0 / 0 | 0 / 0 | threshold_sub_pix[CPU:env_cpu] → diameter_xld[CPU:env_cpu] |
| Measure — radius of a round part by an ellipse fit to its sub-pixel edge | 0 / 0 | 0 / 0 | threshold_sub_pix[CPU:env_cpu] → elliptic_axis_xld[CPU:env_cpu] |
| Measure — angle of a straight edge by a sub-pixel line fit | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → edges_sub_pix[CPU:env_cpu] → fit_line_contours[CPU:env_cpu] → xg_orientation[CPU:env_cpu] |
| Measure — orientation of a bar from its sub-pixel outline | 0 / 0 | 0 / 0 | threshold_sub_pix[CPU:env_cpu] → xg_orientation[CPU:env_cpu] |
| Measure — orientation of a bar from its sub-pixel outline (orientation_xld) | 0 / 0 | 0 / 0 | threshold_sub_pix[CPU:env_cpu] → orientation_xld[CPU:env_cpu] |
| Measure — equivalent-ellipse angle Phi of a bar from its sub-pixel outline (elliptic_axis_xld) | 0 / 0 | 0 / 0 | threshold_sub_pix[CPU:env_cpu] → elliptic_axis_xld[CPU:env_cpu] |
| Measure — perimeter of a round part from sub-pixel edges | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → edges_sub_pix[CPU:env_cpu] → length_xld[CPU:env_cpu] |
| Inspect — length of a scratch from its centre line (lines_gauss) | 0 / 0 | 0 / 0 | lines_gauss[CPU:env_cpu] → length_xld[CPU:env_cpu] |
| Measure — sub-pixel centre of a laser spot / fiducial dot | 0 / 0 | 0 / 0 | xsp_savgol[CPU:env_cpu] → sp_local_max_sub_pix[CPU:env_cpu] |
| Locate — find a fiducial mark by normalized cross-correlation | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → ncc_locate[CPU:env_cpu] |
| Locate — find a rotated part and its angle (shape-based matching) | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → shape_locate[CPU:env_cpu] |
| Inspect — segment a coloured part by saturation (HSV) | 0 / 0 | 0 / 0 | trans_from_rgb[CPU:env_cpu] → access_channel[CPU:env_cpu] → threshold[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Inspect — pick a blue part by its colour channel | 0 / 0 | 0 / 0 | access_channel[CPU:env_cpu] → threshold[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Preprocess — rotate an image by a known angle and check the part angle | 0 / 0 | 0 / 0 | rotate_img[CPU:env_cpu] → otsu[CPU:env_cpu] → orientation_region[CPU:env_cpu] |
| Preprocess — zoom about the centre and verify the area scale | 0 / 0 | 0 / 0 | zoom_image_factor[CPU:env_cpu] → otsu[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Preprocess — mirror an image upside down (row flip) | 0 / 0 | 0 / 0 | mirror_image[CPU:env_cpu] → otsu[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Measure — ring radius by polar unwrapping | 0 / 0 | 0 / 0 | polar_trans_image[CPU:env_cpu] → img_to_projection_profile[CPU:env_cpu] |
| Preprocess — inpaint scratch lines before measuring part area | 0 / 0 | 0 / 0 | xcv_inpaint[CPU:env_cpu] → otsu[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Preprocess — Richardson-Lucy deblur of a defocused part, then measure | 0 / 0 | 0 / 0 | iv_richardson_lucy[CPU:env_cpu] → otsu[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Preprocess — suppress periodic interference stripes with an FFT low-pass | 0 / 0 | 0 / 0 | lowpass[CPU:env_cpu] → otsu[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Measure — period of a stripe texture by zero crossings | 0 / 0 | 0 / 0 | img_to_projection_profile[CPU:env_cpu] → tb_stat_zscore[CPU:env_cpu] → tb_zero_crossings_funct_1d[CPU:env_cpu] → tb_num_points_funct_1d[CPU:env_cpu] |
| Measure — direction of a grating or brushed texture (structure tensor) | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → structure_tensor_orientation[CPU:env_cpu] |
| Inspect — length of a dark scratch on brushed metal | 0 / 0 | 0 / 0 | bothat[CPU:env_cpu] → threshold[CPU:env_cpu] → select_largest[CPU:env_cpu] → diameter_region[CPU:env_cpu] |
| Inspect — dark contamination spots on a woven fabric | 0 / 0 | 0 / 0 | lowpass[CPU:env_cpu] → bothat[CPU:env_cpu] → threshold[CPU:env_cpu] → count_obj[CPU:env_cpu] |
| Identify — count the bars of a 1-D barcode | 0 / 0 | 0 / 0 | bilateral[CPU:env_cpu] → decode_barcode[CPU:env_cpu] |
| Preprocess — segment dark characters on shaded paper for OCR | 0 / 0 | 0 / 0 | hx_char_threshold[CPU:env_cpu] → count_obj[CPU:env_cpu] |
| Inspect — defects by golden-template difference against a good part | 0 / 0 | 0 / 0 | abs_diff_image[CPU:env_cpu] → threshold[CPU:env_cpu] → opening_circle[CPU:env_cpu] → count_obj[CPU:env_cpu] |
| Preprocess — flat-field correction by dividing by a white reference | 0 / 0 | 0 / 0 | div_image[CPU:env_cpu] → otsu[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Preprocess — subtract a background frame, then measure the part area | 0 / 0 | 0 / 0 | sub_image[CPU:env_cpu] → threshold[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Inspect — missing material against the nominal shape (region difference) | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → difference[CPU:env_cpu] → area_center[CPU:env_cpu] |
| Inspect — count bright particles and their total area | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → blob_label[CPU:env_cpu] → blob_features[CPU:env_cpu] |
| Inspect — split touching particles with distance-transform seeds | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → blob_label[CPU:env_cpu] → blob_distance[CPU:env_cpu] → blob_seeds[CPU:env_cpu] → blob_split[CPU:env_cpu] |
| Inspect — particle count with an honest lower/upper interval | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → blob_count_interval[CPU:env_cpu] |
| Inspect — score a segmentation against the ground-truth mask (Dice / Jaccard) | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → blob_label[CPU:env_cpu] → seg_dice_jaccard[CPU:env_cpu] |
| Inspect — separate touching parts with marker-controlled watershed | 0 / 0 | 0 / 0 | otsu[CPU:env_cpu] → blob_distance[CPU:env_cpu] → invert[CPU:env_cpu] → blob_seeds[CPU:env_cpu] → watersheds_marker[CPU:env_cpu] |
| Preprocess — automatic gray threshold between two intensity classes (ISODATA) | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → threshold_isodata[CPU:env_cpu] |
| Measure — subpixel edge position along a caliper line | 0 / 0 | 0 / 0 | gen_measure_rectangle2[CPU:env_cpu] → measure_pos[CPU:env_cpu] |
| Measure — width of a bright bar in millimetres (edge pair + scale) | 0 / 0 | 0 / 0 | gen_measure_rectangle2[CPU:env_cpu] → measure_pairs[CPU:env_cpu] → table_px_to_mm[CPU:env_cpu] |
| Measure — hole radius and centre by circle metrology | 0 / 0 | 0 / 0 | create_metrology_model[CPU:env_cpu] → add_metrology_object_circle_measure[CPU:env_cpu] → apply_metrology_model[CPU:env_cpu] → table_px_to_mm[CPU:env_cpu] |
| Preprocess — OpenVX affine warp, then gauge where the edge moved | 0 / 0 | 0 / 0 | vx_warp_affine[CPU:env_cpu] → gen_measure_rectangle2[CPU:env_cpu] → measure_pos[CPU:env_cpu] |
| Preprocess — OpenVX look-up table, then 16-bin histogram | 0 / 0 | 0 / 0 | vx_table_lookup[CPU:env_cpu] → vx_histogram[CPU:env_cpu] |
| Preprocess — raw Bayer ISP: black level, demosaic, gray-world white balance | 0 / 0 | 0 / 0 | raw_black_level[CPU:env_cpu] → raw_demosaic_bilinear[CPU:env_cpu] → awb_gains[CPU:env_cpu] |
| Preprocess — lens-shading (vignetting) correction from a flat-field frame | 0 / 0 | 0 / 0 | lens_shading_gain[CPU:env_cpu] → lens_shading_correct[CPU:env_cpu] |
| Simulate — rule-90 cellular automaton (Sierpinski) stepped and rendered | 0 / 0 | 0 / 0 | perpetual_state[CPU:env_cpu] → perpetual_step[CPU:env_cpu] → perpetual_render[CPU:env_cpu] |
| Simulate — SEM secondary-electron image of a sloped facet | 0 / 0 | 0 / 0 | sem_render[CPU:env_cpu] |
| Simulate — photoluminescence carrier-diffusion PSF | 0 / 0 | 0 / 0 | pl_diffusion_psf[CPU:env_cpu] |
| Visualize — plot a measured series on data axes (data -> pixel mapping) | 0 / 0 | 0 / 0 | axes_transform[CPU:env_cpu] → data_to_pixel[CPU:env_cpu] → plot_series[CPU:env_cpu] |
| Visualize — draw a filled ellipse marker and verify its pixel area | 0 / 0 | 0 / 0 | ellipse[CPU:env_cpu] → otsu[CPU:env_cpu] → blob_label[CPU:env_cpu] → blob_features[CPU:env_cpu] |
| Inspect — image fidelity report of a noisy capture (PSNR / RMSE with conditions) | 0 / 0 | 0 / 0 | compare_images[CPU:env_cpu] → metrics_table[CPU:env_cpu] |
| Inspect — perceptual colour difference ΔE*ab against a reference colour | 0 / 0 | 0 / 0 | rgb_to_lab[CPU:env_cpu] → rgb_to_lab[CPU:env_cpu] → delta_e_76[CPU:env_cpu] |
| Inspect — mutual information of a multimodal pair (inverted contrast) | 0 / 0 | 0 / 0 | invert[CPU:env_cpu] → mutual_information[CPU:env_cpu] |
| Inspect — embed and blindly recover an integrity watermark | 0 / 0 | 0 / 0 | watermark_embed[CPU:env_cpu] → watermark_extract[CPU:env_cpu] |
| Inspect — detect a copy-move forgery and its displacement | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → copy_move_regions[CPU:env_cpu] |
| Inspect — locate a spliced patch with different sensor noise | 0 / 0 | 0 / 0 | noise_inconsistency_map[CPU:env_cpu] → otsu[CPU:env_cpu] → blob_label[CPU:env_cpu] → blob_features[CPU:env_cpu] |
| Preprocess — colour transfer of a product photo to a reference look | 0 / 0 | 0 / 0 | color_transfer[CPU:env_cpu] |
| Measure — 1-D optimal transport plan between two sample sets | 0 / 0 | 0 / 0 | transport_plan_1d[CPU:env_cpu] → apply_transport[CPU:env_cpu] |
| Measure — radius of a round part from its contour (elliptic Fourier) | 0 / 0 | 0 / 0 | fourier_smooth[CPU:env_cpu] → elliptic_fourier[CPU:env_cpu] → invariants[CPU:env_cpu] |
| Preprocess — thin-plate-spline warp from control points, check the part moved | 0 / 0 | 0 / 0 | warp_tps_image[CPU:env_cpu] → otsu[CPU:env_cpu] → blob_label[CPU:env_cpu] → blob_features[CPU:env_cpu] |
| Analyze — statistical shape model: variance explained by the first mode | 0 / 0 | 0 / 0 | shape_synth_family[CPU:env_cpu] → shape_pca[CPU:env_cpu] → shape_explained_variance[CPU:env_cpu] |
| Inspect — form error after best-fit similarity alignment of landmarks | 0 / 0 | 0 / 0 | procrustes_align[CPU:env_cpu] → procrustes_distance[CPU:env_cpu] |
| Inspect — airfoil blade profile deviation from the nominal NACA section | 0 / 0 | 0 / 0 | profile_synth_naca4[CPU:env_cpu] → profile_perturb[CPU:env_cpu] → profile_deviation[CPU:env_cpu] |
| Measure — airfoil leading-edge radius | 0 / 0 | 0 / 0 | profile_synth_naca4[CPU:env_cpu] → profile_normalise[CPU:env_cpu] → profile_leading_edge_radius[CPU:env_cpu] |
| Measure — profile roughness Ra / Rq after a robust Gaussian filter (scratched, curved part) | 0 / 0 | 0 / 0 | robust_gaussian_profile[CPU:env_cpu] → profile_params[CPU:env_cpu] |
| Measure — profile roughness Ra / Rq after a robust spline filter | 0 / 0 | 0 / 0 | robust_spline_profile[CPU:env_cpu] → profile_params[CPU:env_cpu] |
| Measure — areal roughness Sq: form removal, Gaussian L-filter, ISO 25178 parameters | 0 / 0 | 0 / 0 | surface_form_remove[CPU:env_cpu] → surface_filter[CPU:env_cpu] → surface_params[CPU:env_cpu] |
| Measure — Sq of a synthetic self-affine surface (PSD synthesis + form removal) | 0 / 0 | 0 / 0 | surface_synth_psd[CPU:env_cpu] → surface_form_remove[CPU:env_cpu] → surface_params[CPU:env_cpu] |
| Preprocess — rotate colours about the grey axis (quaternion colour rotation) | 0 / 0 | 0 / 0 | rgb_to_quaternion[CPU:env_cpu] → quat_color_rotate[CPU:env_cpu] → quaternion_to_rgb[CPU:env_cpu] |
| Measure — local orientation of a grating with the monogenic signal | 0 / 0 | 0 / 0 | monogenic_signal[CPU:env_cpu] → monogenic_orientation[CPU:env_cpu] |
| Inspect — locate a part template under an illumination change (orientation codes) | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → ocm_match[CPU:env_cpu] |
| Measure — large displacement from multi-wavelength phases (CRT unwrapping) | 0 / 0 | 0 / 0 | crt_displacement[CPU:env_cpu] |
| Inspect — flat-field correct, then register the frame to the golden image | 0 / 0 | 0 / 0 | flat_field_correct[CPU:env_cpu] → register_image[CPU:env_cpu] |
| Inspect — stroke width of printed characters (SWT) | 0 / 0 | 0 / 0 | swt_map[CPU:env_cpu] |
| Inspect — character candidates from a stroke-width field | 0 / 0 | 0 / 0 | text_candidates[CPU:env_cpu] |
| Inspect — group character candidates into text lines | 0 / 0 | 0 / 0 | text_candidates[CPU:env_cpu] → text_lines[CPU:env_cpu] |
| 3D — radius of a ball from a noisy scan with stray points | 0 / 0 | 0 / 0 | voxel_grid_downsample[CPU:env_cpu] → ransac_sphere[CPU:env_cpu] |
| 3D — ball radius by least squares after statistical outlier removal | 0 / 0 | 0 / 0 | statistical_outlier_removal[CPU:env_cpu] → fit_sphere_3d[CPU:env_cpu] |
| 3D — tilt of a flat face (RANSAC plane) despite clutter | 0 / 0 | 0 / 0 | ransac_plane[CPU:env_cpu] |
| 3D — pipe radius from a cylinder scan (normals + RANSAC cylinder) | 0 / 0 | 0 / 0 | estimate_point_normals[CPU:env_cpu] → ransac_cylinder[CPU:env_cpu] |
| 3D — mean curvature of a ball surface as a summary table | 0 / 0 | 0 / 0 | principal_curvatures[CPU:env_cpu] → curvature_to_table[CPU:env_cpu] |
| 3D — centre of a scanned part (centroid position) | 0 / 0 | 0 / 0 | voxel_grid_downsample[CPU:env_cpu] → points_to_position[CPU:env_cpu] |
| 3D — enclosed volume of a scanned ball (convex hull mesh) | 0 / 0 | 0 / 0 | convex_hull[CPU:env_cpu] → mesh_volume[CPU:env_cpu] |
| 3D — surface area of a scanned ball (convex hull mesh) | 0 / 0 | 0 / 0 | convex_hull[CPU:env_cpu] → mesh_area[CPU:env_cpu] |
| 3D — align a scan to its reference (ICP rigid transform) | 0 / 0 | 0 / 0 | voxel_grid_downsample[CPU:env_cpu] → icp_point2point_3d[CPU:env_cpu] |
| 3D — align a scan to its reference with point-to-plane ICP | 0 / 0 | 0 / 0 | estimate_point_normals[CPU:env_cpu] → icp_point2plane[CPU:env_cpu] |
| 3D — register two scans with generalized ICP (plane-to-plane) | 0 / 0 | 0 / 0 | voxel_grid_downsample[CPU:env_cpu] → gicp[CPU:env_cpu] |
| 3D — object pose from known 3-D points and their image (PnP) | 0 / 0 | 0 / 0 | dlt_pose[CPU:env_cpu] |
| 3D — how far a part sits from its nominal pose (point-to-plane ICP -> pose error) | 0 / 0 | 0 / 0 | estimate_point_normals[CPU:env_cpu] → icp_point2plane[CPU:env_cpu] → pose_error[CPU:env_cpu] |
| 3D — camera pose deviation from its nominal mounting (PnP -> RRE / RTE) | 0 / 0 | 0 / 0 | dlt_pose[CPU:env_cpu] → rotation_translation_error[CPU:env_cpu] |
| 3D — plane tilt from a depth camera image | 0 / 0 | 0 / 0 | depth_to_points[CPU:env_cpu] → ransac_plane[CPU:env_cpu] |
| 3D — height of a bump by phase-shift structured light | 0 / 0 | 0 / 0 | synthesize_fringes[CPU:env_cpu] → decode_fringe[CPU:env_cpu] |
| 3D — fuse a depth image into a TSDF volume and read occupancy | 0 / 0 | 0 / 0 | tsdf_from_depth[CPU:env_cpu] → sdf_to_occupancy[CPU:env_cpu] |
| 3D — depth of a surface from a calibrated stereo pair (plane sweep) | 0 / 0 | 0 / 0 | plane_sweep_depth[CPU:env_cpu] |
| 3D — voxel count of an inclusion after removing speckle | 0 / 0 | 0 / 0 | filter_by_volume[CPU:env_cpu] → region_props[CPU:env_cpu] |
| 3D — volume of a CT inclusion from its marching-cubes surface | 0 / 0 | 0 / 0 | voxel_to_mesh[CPU:env_cpu] → mesh_volume[CPU:env_cpu] |
| 3D — surface area of a CT inclusion (marching cubes + Taubin smoothing) | 0 / 0 | 0 / 0 | voxel_to_mesh[CPU:env_cpu] → taubin_smooth[CPU:env_cpu] → mesh_area[CPU:env_cpu] |
| 3D — label the objects in a CT volume and read their voxel counts | 0 / 0 | 0 / 0 | vol_label[CPU:env_cpu] → vol_region_props[CPU:env_cpu] |
| Inspect — diameter of a dense inclusion along a probe line (CT volume) | 0 / 0 | 0 / 0 | vol_window_level[CPU:env_cpu] → vol_wall_thickness[CPU:env_cpu] |
| DEM — slope of a hillside after filling sinks | 0 / 0 | 0 / 0 | dem_fill_sinks[CPU:env_cpu] → dem_slope[CPU:env_cpu] |
| DEM — hillshade of a tilted terrain | 0 / 0 | 0 / 0 | dem_hillshade[CPU:env_cpu] |
| CT — reconstruct a disk phantom and measure its area | 0 / 0 | 0 / 0 | radon_transform[CPU:env_cpu] → filtered_backprojection[CPU:env_cpu] → otsu[CPU:env_cpu] |
| CT — find the rotation-axis offset of a scanner | 0 / 0 | 0 / 0 | sinogram_center_of_rotation[CPU:env_cpu] |
| CT — correct an off-centre axis, reconstruct and measure | 0 / 0 | 0 / 0 | sinogram_center_shift[CPU:env_cpu] → filtered_backprojection[CPU:env_cpu] → otsu[CPU:env_cpu] |
| CT — suppress ring artefacts from a bad detector, then measure | 0 / 0 | 0 / 0 | ring_artifact_apply[CPU:env_cpu] → ring_artifact_remove[CPU:env_cpu] → filtered_backprojection[CPU:env_cpu] → otsu[CPU:env_cpu] |
| Calibrate — camera focal length from views of a planar target | 0 / 0 | 0 / 0 | caltab_points[CPU:env_cpu] → camera_calibration[CPU:env_cpu] |
| Measure — circle on a plane in millimetres from pixels (homography) | 0 / 0 | 0 / 0 | image_to_world_plane[CPU:env_cpu] → fit_circle_geometric[CPU:env_cpu] |
| Measure — image radius of a 3-D ring seen by a camera | 0 / 0 | 0 / 0 | project_3d_point[CPU:env_cpu] → fit_circle_geometric[CPU:env_cpu] |
| Measure — sub-pixel shift between two images (phase correlation) | 0 / 0 | 0 / 0 | phase_correlation_shift[CPU:env_cpu] |
| 3D — save a scan as XYZ text, reload it and re-measure the ball | 0 / 0 | 0 / 0 | points_write_xyz[CPU:env_cpu] → points_read_xyz[CPU:env_cpu] → ransac_sphere[CPU:env_cpu] |
| 3D — export a part mesh as OBJ, re-import it and check its volume | 0 / 0 | 0 / 0 | convex_hull[CPU:env_cpu] → mesh_write_obj[CPU:env_cpu] → mesh_read_obj[CPU:env_cpu] → mesh_volume[CPU:env_cpu] |
| Print — filament volume for the equator layer of a scanned ball | 0 / 0 | 0 / 0 | convex_hull[CPU:env_cpu] → mesh_slice_contours[CPU:env_cpu] → contours_to_gcode[CPU:env_cpu] → gcode_extrusion_volume[CPU:env_cpu] |
| Inspect — map a camera pixel onto the CAD surface (depth of the hit) | 0 / 0 | 0 / 0 | convex_hull[CPU:env_cpu] → cad_pixel_to_surface[CPU:env_cpu] |
| Sense — horizon line a camera sees from a DEM | 0 / 0 | 0 / 0 | dem_skyline[CPU:env_cpu] → render_skyline_view[CPU:env_cpu] → skyline_extract[CPU:env_cpu] |
| 3D — per-object volume table of a labelled scan | 0 / 0 | 0 / 0 | vol_label_shape_stats[CPU:env_cpu] |
| 3D — volume table of the objects found in a grey scan | 0 / 0 | 0 / 0 | vol_label[CPU:env_cpu] → vol_label_shape_stats[CPU:env_cpu] |
| 3D — colour a labelled volume and cut an RGB slice | 0 / 0 | 0 / 0 | vol_colorize_labels[CPU:env_cpu] → vol_label_slice_rgb[CPU:env_cpu] |
| Sense — slit-scan (x-t) image of a moving spot | 0 / 0 | 0 / 0 | video_cube_cut[CPU:env_cpu] |
| Sense — beating shell: maximum-intensity projection video | 0 / 0 | 0 / 0 | volseq_synth_beating[CPU:env_cpu] → volseq_mip_video[CPU:env_cpu] |
| Sense — sun elevation at a site over a day | 0 / 0 | 0 / 0 | sun_position[CPU:env_cpu] |
| Optics — focal length of a biconvex singlet lens (paraxial EFL / BFL) | 0 / 0 | 0 / 0 | lens_system[CPU:env_cpu] → paraxial_trace[CPU:env_cpu] |
| Optics — optimize a singlet to a target focal length (merit function, damped least squares) | 0 / 0 | 0 / 0 | lens_system[CPU:env_cpu] → merit_default[CPU:env_cpu] → optimize_lens_operands[CPU:env_cpu] |
| Optics — tolerance sensitivity of a singlet (which radius drives the RMS spot) | 0 / 0 | 0 / 0 | lens_system[CPU:env_cpu] → tolerance_table[CPU:env_cpu] → tolerance_criteria[CPU:env_cpu] → tolerance_sensitivity[CPU:env_cpu] |
| Optics — diffraction-limited MTF50 of an f-number (Airy PSF to MTF) | 0 / 0 | 0 / 0 | airy_pattern[CPU:env_cpu] → psf_to_mtf[CPU:env_cpu] → mtf50[CPU:env_cpu] |
| Sense — indirect ToF depth with dual-frequency phase unwrapping | 0 / 0 | 0 / 0 | itof_capture[CPU:env_cpu] → itof_phase_amplitude[CPU:env_cpu] → itof_unwrap_multifreq[CPU:env_cpu] |
| Measure — coating thickness by spectral-domain OCT | 0 / 0 | 0 / 0 | oct_interferogram[CPU:env_cpu] → oct_ascan[CPU:env_cpu] → oct_layer_thickness[CPU:env_cpu] |
| Optics — Malus's law through a linear polarizer (Mueller calculus) | 0 / 0 | 0 / 0 | mueller_element[CPU:env_cpu] → mueller_apply[CPU:env_cpu] → stokes_analyze[CPU:env_cpu] |
| 3D — shape from polarization of a glossy dome (curvature from polarization images) | 0 / 0 | 0 / 0 | sfp_render[CPU:env_cpu] → sfp_normals[CPU:env_cpu] → sfp_disambiguate[CPU:env_cpu] → slope_to_curvature[CPU:env_cpu] |
| Optics — object-side telecentric lens: magnification and telecentricity error | 0 / 0 | 0 / 0 | telecentric_lens[CPU:env_cpu] → telecentricity_error[CPU:env_cpu] |
| Optics — irradiance and uniformity of a point LED over the field (illumination design) | 0 / 0 | 0 / 0 | light_source[CPU:env_cpu] → irradiance_map[CPU:env_cpu] → illumination_uniformity[CPU:env_cpu] |
| Optics — peak wavelength of a blackbody source (Wien's law, spectral radiometry) | 0 / 0 | 0 / 0 | blackbody_spectrum[CPU:env_cpu] → spectral_stats[CPU:env_cpu] |
| Measure — overlay alignment from a moire mark (nm-scale shift) | 0 / 0 | 0 / 0 | moire_overlay_image[CPU:env_cpu] → moire_mark_read[CPU:env_cpu] |
| Measure — photoelastic retardance and principal-stress direction (polarization camera) | 0 / 0 | 0 / 0 | photoelastic_polarization_images[CPU:env_cpu] → photoelastic_phase_estimate[CPU:env_cpu] |
| Measure — height with a chromatic confocal probe (designed lens, calibration table) | 0 / 0 | 0 / 0 | chromatic_confocal_probe[CPU:env_cpu] → chromatic_confocal_spectrum[CPU:env_cpu] → chromatic_confocal_peaks[CPU:env_cpu] → chromatic_confocal_readout[CPU:env_cpu] |
| Sense — FMCW radar range and velocity of a target (range-Doppler map) | 0 / 0 | 0 / 0 | fmcw_beat_simulate[CPU:env_cpu] → fmcw_window_apply[CPU:env_cpu] → range_doppler_map[CPU:env_cpu] → range_doppler_peaks[CPU:env_cpu] |
| Sense — radar direction of arrival with a uniform linear array (beamforming) | 0 / 0 | 0 / 0 | fmcw_beat_simulate[CPU:env_cpu] → beamform_doa[CPU:env_cpu] |
| Sense — direct ToF distance from a TCSPC histogram (SPAD lidar pixel) | 0 / 0 | 0 / 0 | tcspc_simulate[CPU:env_cpu] → tcspc_background_subtract[CPU:env_cpu] → dtof_depth[CPU:env_cpu] |
| 3D — flash lidar depth map from a SPAD histogram cube | 0 / 0 | 0 / 0 | dtof_cube_simulate[CPU:env_cpu] → dtof_cube_depth[CPU:env_cpu] |
| Preprocess — variance-stabilize a photon-limited image (Anscombe transform) | 0 / 0 | 0 / 0 | photon_sample[CPU:env_cpu] → anscombe_transform[CPU:env_cpu] |
| Measure — surface height at a pixel by white-light interferometry (CSI peak) | 0 / 0 | 0 / 0 | csi_signal_simulate[CPU:env_cpu] → csi_peak_position[CPU:env_cpu] |
| Measure — tilt of a flat measured by a coherence-scanning interferometer | 0 / 0 | 0 / 0 | csi_stack_simulate[CPU:env_cpu] → csi_height_map[CPU:env_cpu] → dem_slope[CPU:env_cpu] |
| Measure — distance by chromatic confocal sensor (spectral peak to height) | 0 / 0 | 0 / 0 | chromatic_confocal_simulate[CPU:env_cpu] → chromatic_confocal_height[CPU:env_cpu] |
| Sense — detect and photometer stars in a frame (aperture photometry) | 0 / 0 | 0 / 0 | synth_starfield[CPU:env_cpu] → star_detect[CPU:env_cpu] → aperture_photometry[CPU:env_cpu] |
| Measure — seeing / PSF FWHM of point sources (Gaussian PSF fit) | 0 / 0 | 0 / 0 | synth_starfield[CPU:env_cpu] → star_detect[CPU:env_cpu] → psf_fit[CPU:env_cpu] |
| Preprocess — stack N frames with sigma clipping (noise drops as 1/sqrt N) | 0 / 0 | 0 / 0 | sigma_clip_stack[CPU:env_cpu] → noise_sigma[CPU:env_cpu] |
| Preprocess — reveal faint stars: cosmic-ray reject, register and stack dithered frames | 0 / 0 | 0 / 0 | synth_frame_series[CPU:env_cpu] → cosmic_ray_reject_stack[CPU:env_cpu] → align_frames[CPU:env_cpu] → sigma_clip_stack[CPU:env_cpu] → star_detect[CPU:env_cpu] |
| 3D — depth of a plane from a plenoptic camera raw image (refocus stack, depth from focus) | 0 / 0 | 0 / 0 | lf_from_mla[CPU:env_cpu] → lf_focal_stack[CPU:env_cpu] → depth_from_focus[CPU:env_cpu] |
| 3D — metric depth from a light field (refocus depth from focus, camera-array model) | 0 / 0 | 0 / 0 | lf_synthesize[CPU:env_cpu] → lf_depth_from_focus[CPU:env_cpu] → lf_disparity_to_depth[CPU:env_cpu] |
| 3D — metric depth from a light field (EPI structure-tensor slope, camera-array model) | 0 / 0 | 0 / 0 | lf_synthesize[CPU:env_cpu] → lf_epi_slope[CPU:env_cpu] → lf_disparity_to_depth[CPU:env_cpu] |
| Measure — flow velocity from a PIV image pair (multipass cross-correlation) | 0 / 0 | 0 / 0 | piv_multipass[CPU:env_cpu] → piv_to_velocity[CPU:env_cpu] → piv_flow_magnitude[CPU:env_cpu] |
| Measure — mean flow from a PIV image sequence (ensemble correlation) | 0 / 0 | 0 / 0 | piv_synth_sequence[CPU:env_cpu] → piv_ensemble_correlate[CPU:env_cpu] → piv_flow_magnitude[CPU:env_cpu] |
| Measure — vorticity of a PIV vector field after outlier replacement | 0 / 0 | 0 / 0 | piv_outlier_mask[CPU:env_cpu] → piv_replace_outliers[CPU:env_cpu] → piv_vorticity[CPU:env_cpu] |
| Measure — flow speed in m/s from PIV displacement (pixel size, frame interval) | 0 / 0 | 0 / 0 | piv_to_velocity[CPU:env_cpu] → piv_flow_magnitude[CPU:env_cpu] |
| Inspect — bearing outer-race defect frequency by envelope spectrum | 0 / 0 | 0 / 0 | synthesize_bearing_signal[CPU:env_cpu] → envelope_spectrum[CPU:env_cpu] |
| Measure — frequency response (gain) of a device from input / output noise (H1) | 0 / 0 | 0 / 0 | transfer_function[CPU:env_cpu] |
| Sense — time difference of arrival between two microphones (GCC-PHAT) | 0 / 0 | 0 / 0 | gcc_delay[CPU:env_cpu] |
| Measure — A-weighted equivalent sound level of a tone | 0 / 0 | 0 / 0 | apply_weighting[CPU:env_cpu] → equivalent_level[CPU:env_cpu] |
| Sense — self-rotation of a compound eye from optic flow (fly motion vision) | 0 / 0 | 0 / 0 | fly_lamina_filter[CPU:env_cpu] → fly_t4t5_field[CPU:env_cpu] → fly_flow_from_directions[CPU:env_cpu] → fly_egomotion_from_flow[CPU:env_cpu] |
| Sense — motion direction from two photoreceptors (Reichardt correlator) | 0 / 0 | 0 / 0 | fly_emd_response[CPU:env_cpu] |
| Sense — time to collision from the looming angle (tau) | 0 / 0 | 0 / 0 | fly_tau_from_expansion[CPU:env_cpu] |
| Inspect — specular highlight strength of a glossy part (dichromatic model) | 0 / 0 | 0 / 0 | dichromatic_render[CPU:env_cpu] → specular_coefficient_map[CPU:env_cpu] |
| Sense — degree of linear polarization of specular reflection (Fresnel) | 0 / 0 | 0 / 0 | sfp_render[CPU:env_cpu] → polarization_dolp_map[CPU:env_cpu] |
| 3D — curvature of a matte part by robust photometric stereo | 0 / 0 | 0 / 0 | photometric_stereo_robust[CPU:env_cpu] → slope_to_curvature[CPU:env_cpu] |
| Inspect — remove specular glare to read the body colour (dichromatic separation) | 0 / 0 | 0 / 0 | dichromatic_render[CPU:env_cpu] → specular_diffuse_split[CPU:env_cpu] |
| Measure — sub-pixel vibration amplitude from video (phase-based) | 0 / 0 | 0 / 0 | synthesize_translation[CPU:env_cpu] → displacement_series[CPU:env_cpu] |
| Inspect — magnify a small vibration in video (motion magnification) | 0 / 0 | 0 / 0 | motion_magnify[CPU:env_cpu] |
| Measure — vibration SNR in a frequency band of a video | 0 / 0 | 0 / 0 | band_snr[CPU:env_cpu] |
| Sense — time to collision with a wall from depth and ego motion | 0 / 0 | 0 / 0 | relative_motion[CPU:env_cpu] → ttc_truth[CPU:env_cpu] |
| Sense — focus of expansion of the ego motion (heading point in the image) | 0 / 0 | 0 / 0 | relative_motion[CPU:env_cpu] → foe_from_motion[CPU:env_cpu] |
| Measure — RSS minimum safe following distance (responsibility-sensitive safety) | 0 / 0 | 0 / 0 | rss_params[CPU:env_cpu] → rss_longitudinal_check[CPU:env_cpu] |
| Measure — RSS minimum safe gap behind a braking lead car (rss_params -> rss_longitudinal_same) | 0 / 0 | 0 / 0 | rss_params[CPU:env_cpu] → rss_longitudinal_same[CPU:env_cpu] |
| Analyze — driver lateral wobble (Ornstein-Uhlenbeck mean reversion and noise) | 0 / 0 | 0 / 0 | lateral_wobble[CPU:env_cpu] → ou_estimate[CPU:env_cpu] |
| Inspect — peg-in-hole clearance ratio and jamming-free tilt (robot assembly) | 0 / 0 | 0 / 0 | peg_params[CPU:env_cpu] → whitney_clearance[CPU:env_cpu] |
| Sense — direction of arrival of two sources with an antenna array (MUSIC) | 0 / 0 | 0 / 0 | ula_snapshots[CPU:env_cpu] → music_doa[CPU:env_cpu] |
| Analyze — count polynomial roots inside a circle (argument principle) | 0 / 0 | 0 / 0 | cplx_contour_circle[CPU:env_cpu] → cplx_poly_eval[CPU:env_cpu] → cplx_argument_principle[CPU:env_cpu] |
| Measure — condition number of a measured covariance (anisotropy / ill-conditioning) | 0 / 0 | 0 / 0 | stat_covariance[CPU:env_cpu] → mat_cond[CPU:env_cpu] |
| Measure — principal axes of a scatter (covariance eigen-decomposition) | 0 / 0 | 0 / 0 | stat_covariance[CPU:env_cpu] → mat_eigh[CPU:env_cpu] |
| Sense — dominant vibration frequency after band-pass filtering | 0 / 0 | 0 / 0 | bandpass[CPU:env_cpu] → signal_features[CPU:env_cpu] |
| Measure — count zero crossings of a smoothed profile (1-D function) | 0 / 0 | 0 / 0 | smooth_funct_1d_gauss[CPU:env_cpu] → zero_crossings_funct_1d[CPU:env_cpu] |
| Measure — amplitude of a vibration via its Hilbert envelope | 0 / 0 | 0 / 0 | envelope[CPU:env_cpu] → rms[CPU:env_cpu] |
| Inspect — process capability Cp / Cpk against spec limits | 0 / 0 | 0 / 0 | spc_capability[CPU:env_cpu] |
| Inspect — X-bar / R control chart of subgrouped parts | 0 / 0 | 0 / 0 | spc_xbar_r[CPU:env_cpu] |
| Inspect — variation-model defect detection against good samples | 0 / 0 | 0 / 0 | varmodel_fit[CPU:env_cpu] → varmodel_score[CPU:env_cpu] |
| Inspect — probability of detection a50 of an NDT method (â vs a) | 0 / 0 | 0 / 0 | pod_ahat_fit[CPU:env_cpu] → pod_from_ahat[CPU:env_cpu] |
| Analyze — algebraic connectivity of a neuron ring (Laplacian spectrum) | 0 / 0 | 0 / 0 | graph_from_synapses[CPU:env_cpu] → graph_laplacian_spectrum[CPU:env_cpu] |
| Analyze — clusters of a connectome after pruning weak synapses | 0 / 0 | 0 / 0 | graph_from_synapses[CPU:env_cpu] → graph_binarize[CPU:env_cpu] → graph_components[CPU:env_cpu] |
| Measure — shortest route on a weighted network (slime-mould transport) | 0 / 0 | 0 / 0 | graph_physarum_path[CPU:env_cpu] |
| Analyze — count directed feedback triangles in a network | 0 / 0 | 0 / 0 | graph_cycle3[CPU:env_cpu] |
| Analyze — response-surface optimum of a central composite experiment | 0 / 0 | 0 / 0 | doe_central_composite[CPU:env_cpu] → rsm_fit[CPU:env_cpu] |
| Analyze — global sensitivity (Sobol' indices) of a model | 0 / 0 | 0 / 0 | doe_saltelli[CPU:env_cpu] → sens_sobol[CPU:env_cpu] |
| Analyze — principal components and explained variance of multivariate data | 0 / 0 | 0 / 0 | mv_pca[CPU:env_cpu] |
| Inspect — score a segmentation split error (variation of information) | 0 / 0 | 0 / 0 | seg_inject_split[CPU:env_cpu] → seg_variation_of_information[CPU:env_cpu] |
| Inspect — detect a scene cut in a noisy video stream | 0 / 0 | 0 / 0 | temporal_bilateral[CPU:env_cpu] → scene_cut_detection[CPU:env_cpu] |
| Inspect — moving object mask in a flickering video (deflicker + background model) | 0 / 0 | 0 / 0 | deflicker[CPU:env_cpu] → running_gaussian_foreground[CPU:env_cpu] |
| Inspect — track moving matter after a pharmaceutical vial spin-stop | 0 / 0 | 0 / 0 | vial_spin_stop_sequence[CPU:env_cpu] → track_moving_particles[CPU:env_cpu] |
| Calibrate — camera gain from a captured test chart (simulation calibration) | 0 / 0 | 0 / 0 | simcal_model[CPU:env_cpu] → simcal_observe[CPU:env_cpu] → simcal_fit[CPU:env_cpu] → simcal_report[CPU:env_cpu] |
| Analyze — attention as a key-value lookup (RMSNorm → scores → softmax → mix) | 0 / 0 | 0 / 0 | rms_norm[CPU:env_cpu] → attention_scores[CPU:env_cpu] → attention_weights[CPU:env_cpu] → attention_apply[CPU:env_cpu] |
| Measure — observed order of convergence of a grid study (GCI) | 0 / 0 | 0 / 0 | conv_observed_order[CPU:env_cpu] |
| Measure — fixed point of an iteration with convergence proof (Anderson) | 0 / 0 | 0 / 0 | iterate_fixed_point[CPU:env_cpu] |
| Robot — where the camera on the hand is, seen from the robot base (tree of frames) | 0 / 0 | 0 / 0 | frame_pose[CPU:env_cpu] → frame_pose[CPU:env_cpu] → frame_tree[CPU:env_cpu] → frame_lookup[CPU:env_cpu] |
| Measure — volume of a flat part from its picture (region, outline with holes, solid) | 0 / 0 | 0 / 0 | plane_region_to_polygon[CPU:env_cpu] → mesh_extrude_polygon[CPU:env_cpu] → mesh_volume[CPU:env_cpu] |
| Measure — volume of a turned part from the picture of its half section | 0 / 0 | 0 / 0 | plane_region_to_polygon[CPU:env_cpu] → mesh_revolve_polygon[CPU:env_cpu] → mesh_volume[CPU:env_cpu] |
| Locate — world position of marks seen by a calibrated camera (pixel and depth) | 0 / 0 | 0 / 0 | camera_model[CPU:env_cpu] → view_pixels_to_points[CPU:env_cpu] |
| Detect — build a lane corridor, then measure both the stop line and Japanese crosswalk | 0 / 0 | 0 / 0 | lane_center_path[CPU:env_cpu] → stop_line_detect[CPU:env_cpu] |
| Simulate — a depth camera over a height map, then the plane back from its point cloud | 0 / 0 | 0 / 0 | heightmap_depth_camera[CPU:env_cpu] → depth_to_points[CPU:env_cpu] → fit_plane_3d[CPU:env_cpu] |
| Simulate — a crowned road lane from its alignment, then its slope as a DEM | 0 / 0 | 0 / 0 | road_surface_heightmap[CPU:env_cpu] → dem_slope[CPU:env_cpu] |
| Measure — clearance between two scanned parts (drop flying points, then the hull gap) | 0 / 0 | 0 / 0 | radius_outlier_removal[CPU:env_cpu] → convex_hull_gap[CPU:env_cpu] |
| Measure — bore centre and radius from a sub-pixel contour (circle fit per XLD contour) | 0 / 0 | 0 / 0 | threshold_sub_pix[CPU:env_cpu] → fit_circle_xld[CPU:env_cpu] |
| Show — see the smoothed picture in a window, then measure the bore in it | 0 / 0 | 0 / 0 | gaussian[CPU:env_cpu] → show_image[CPU:env_cpu] → threshold_sub_pix[CPU:env_cpu] → fit_circle_xld[CPU:env_cpu] |
| Inspect — count touching parts as watershed basins (one label per object) | 0 / 0 | 0 / 0 | threshold[CPU:env_cpu] → distance_transform[CPU:env_cpu] → invert_image[CPU:env_cpu] → hierarchical_watershed[CPU:env_cpu] |
| Segment — marker-controlled watershed inside a mask (two touching parts, background kept out) | 0 / 0 | 0 / 0 | threshold[CPU:env_cpu] → blob_label[CPU:env_cpu] → sobel_amp[CPU:env_cpu] → invert_image[CPU:env_cpu] → blob_split[CPU:env_cpu] |
| Measure — unwrap an off-centre ring about its centre and read its radius | 0 / 0 | 0 / 0 | polar_unwrap[CPU:env_cpu] → img_to_projection_profile[CPU:env_cpu] |
| Inspect — count bright and dim inclusions in a grey volume (threshold, then count) | 0 / 0 | 0 / 0 | vol_threshold[CPU:env_cpu] → vol_count[CPU:env_cpu] |
| Sense — bearing of a sound source from a microphone pair (time difference of arrival) | 0 / 0 | 0 / 0 | tdoa_bearing[CPU:env_cpu] |
| Measure — feed-mark wavelength of a machined surface from its areal PSD peak | 0 / 0 | 0 / 0 | surface_psd[CPU:env_cpu] → spectral_stats[CPU:env_cpu] |
| Measure — period and direction of a stripe / grating texture (strongest 2-D FFT peak) | 0 / 0 | 0 / 0 | wave_dominant_frequency[CPU:env_cpu] |
| 3D — find a known part's 6-DoF pose in a scene cloud (PPF surface matching) | 0 / 0 | 0 / 0 | find_surface_pose[CPU:env_cpu] |
| Accept — probing error of a 3-D sensor on a calibrated sphere (VDI/VDE 2634-2 idea: PF and PS) | 0 / 0 | 0 / 0 | sphere_probing_error[CPU:env_cpu] |
| Register — sub-pixel shift between two images by ECC (enhanced correlation coefficient) | 0 / 0 | 0 / 0 | register_ecc[CPU:env_cpu] |
| Read — an EAN-13 (JAN) barcode label, including a tilted and noisy one | 0 / 0 | 0 / 0 | read_barcode1d[CPU:env_cpu] |
| Stereo — disparity of a rectified pair by multi-scale semi-global matching | 0 / 0 | 0 / 0 | binocular_disparity_ms[CPU:env_cpu] |
| Sense — degree of linear polarization map from four analyzer angles (0/45/90/135) | 0 / 0 | 0 / 0 | polarization_dolp_map[CPU:env_cpu] |
| Inspect — glossy (specular) area from polarization: DoLP map, threshold, area fraction | 0 / 0 | 0 / 0 | polarization_dolp_map[CPU:env_cpu] → threshold[CPU:env_cpu] → area_frac[CPU:env_cpu] |
| Measure — wrapped phase from 4-step phase-shifted fringes | 0 / 0 | 0 / 0 | wrapped_phase[CPU:env_cpu] |
| 3D — height map from 4-step phase-shift fringes (decode, unwrap, scale) | 0 / 0 | 0 / 0 | decode_fringe[CPU:env_cpu] |

理由の語: `not_listed` = GPU 経路が無い / `chain_only` = 鎖の枠だけの経路で隣が GPU でない / `crossover` = 損益分岐。往復 = GPU の区間ごとに送り 1 回・戻し 1 回。
