# MATH operator help — 119 ops in 12 categories

自動生成(`tools/opdocs.py toc`)。フォルダ階層 `docs/ops/math/<category>/<op>.md` を走査。

## ファミリ使い方ガイド(用途→op の教材)

- [math_metrology](guides/math_metrology.md) — 数学(計測を支える数値計算) — 使い方ガイド

## 背景知識ガイド(op の手前にある物理・規約)

- [blas_threads_and_memory](guides/blas_threads_and_memory.md) — 行列分解が遅い理由の知識 — BLAS スレッド・キャッシュ・メモリ配置 · [English](guides/blas_threads_and_memory.en.md) · [简体中文](guides/blas_threads_and_memory.zh.md)
- [measurement_uncertainty](guides/measurement_uncertainty.md) — 計測の不確かさと校正の知識 — 「測れている」を主張するために · [English](guides/measurement_uncertainty.en.md) · [简体中文](guides/measurement_uncertainty.zh.md)

## カテゴリ

### complex (18)

[cplx_argument_principle](complex/cplx_argument_principle.md) · [cplx_cauchy_value](complex/cplx_cauchy_value.md) · [cplx_contour_circle](complex/cplx_contour_circle.md) · [cplx_contour_integral](complex/cplx_contour_integral.md) · [cplx_cr_residual](complex/cplx_cr_residual.md) · [cplx_domain_colour](complex/cplx_domain_colour.md) · [cplx_escape_time](complex/cplx_escape_time.md) · [cplx_joukowski](complex/cplx_joukowski.md) · [cplx_laurent_coeffs](complex/cplx_laurent_coeffs.md) · [cplx_mobius](complex/cplx_mobius.md) · [cplx_newton_basins](complex/cplx_newton_basins.md) · [cplx_plane_grid](complex/cplx_plane_grid.md) · [cplx_poly_eval](complex/cplx_poly_eval.md) · [cplx_rational_field](complex/cplx_rational_field.md) · [cplx_winding_number](complex/cplx_winding_number.md) · [joukowski_circulation](complex/joukowski_circulation.md) · [mandelbrot_interior](complex/mandelbrot_interior.md) · [potential_flow_joukowski](complex/potential_flow_joukowski.md)

### construct (8)

[circle_packing_apollonian](construct/circle_packing_apollonian.md) · [curve_locality](construct/curve_locality.md) · [ford_circles](construct/ford_circles.md) · [ifs_fractal](construct/ifs_fractal.md) · [ifs_similarity_dimension](construct/ifs_similarity_dimension.md) · [neighbour_index_gaps](construct/neighbour_index_gaps.md) · [phyllotaxis_pattern](construct/phyllotaxis_pattern.md) · [space_filling_curve](construct/space_filling_curve.md)

### dynsys (6)

[dynsys_bifurcation_map](dynsys/dynsys_bifurcation_map.md) · [dynsys_correlation_dimension](dynsys/dynsys_correlation_dimension.md) · [dynsys_lyapunov_spectrum](dynsys/dynsys_lyapunov_spectrum.md) · [dynsys_poincare_section](dynsys/dynsys_poincare_section.md) · [ode_flow_states](dynsys/ode_flow_states.md) · [ode_vector_field_grid](dynsys/ode_vector_field_grid.md)

### estimation (12)

[assign_hungarian](estimation/assign_hungarian.md) · [crlb_gaussian](estimation/crlb_gaussian.md) · [hist_distance](estimation/hist_distance.md) · [kalman_smooth](estimation/kalman_smooth.md) · [mat_expm](estimation/mat_expm.md) · [mat_logm](estimation/mat_logm.md) · [se3_exp](estimation/se3_exp.md) · [se3_log](estimation/se3_log.md) · [stat_chi2_gof](estimation/stat_chi2_gof.md) · [stat_ks_test](estimation/stat_ks_test.md) · [stat_ttest_paired](estimation/stat_ttest_paired.md) · [stat_ttest_welch](estimation/stat_ttest_welch.md)

### geometry (14)

[angle_defect](geometry/angle_defect.md) · [angle_wrap](geometry/angle_wrap.md) · [delaunay_triangulate](geometry/delaunay_triangulate.md) · [geodesic_heat](geometry/geodesic_heat.md) · [geodesic_heat_grid](geometry/geodesic_heat_grid.md) · [mesh_euler_characteristic](geometry/mesh_euler_characteristic.md) · [mesh_torus](geometry/mesh_torus.md) · [nurbs_circle](geometry/nurbs_circle.md) · [nurbs_curve](geometry/nurbs_curve.md) · [nurbs_revolve](geometry/nurbs_revolve.md) · [nurbs_surface](geometry/nurbs_surface.md) · [points_in_polygon](geometry/points_in_polygon.md) · [polygon_select_at](geometry/polygon_select_at.md) · [polygon_select_in](geometry/polygon_select_in.md)

### interp_poly (6)

[interp_cubic](interp_poly/interp_cubic.md) · [interp_linear](interp_poly/interp_linear.md) · [interp_scattered](interp_poly/interp_scattered.md) · [poly_eval](interp_poly/poly_eval.md) · [poly_fit](interp_poly/poly_fit.md) · [poly_roots](interp_poly/poly_roots.md)

### linalg (10)

[mat_cholesky](linalg/mat_cholesky.md) · [mat_cond](linalg/mat_cond.md) · [mat_eig](linalg/mat_eig.md) · [mat_eigh](linalg/mat_eigh.md) · [mat_lstsq](linalg/mat_lstsq.md) · [mat_lu](linalg/mat_lu.md) · [mat_pinv](linalg/mat_pinv.md) · [mat_qr](linalg/mat_qr.md) · [mat_solve](linalg/mat_solve.md) · [mat_svd](linalg/mat_svd.md)

### numerics (11)

[bessel](numerics/bessel.md) · [chebyshev_coeffs_nd](numerics/chebyshev_coeffs_nd.md) · [chebyshev_eval_nd](numerics/chebyshev_eval_nd.md) · [chebyshev_nodes](numerics/chebyshev_nodes.md) · [erf](numerics/erf.md) · [erfc](numerics/erfc.md) · [gauss_cubature](numerics/gauss_cubature.md) · [gauss_quadrature](numerics/gauss_quadrature.md) · [integrate_hamiltonian](numerics/integrate_hamiltonian.md) · [interp_barycentric](numerics/interp_barycentric.md) · [low_discrepancy](numerics/low_discrepancy.md)

### spectral (6)

[esprit_doa](spectral/esprit_doa.md) · [hilbert_analytic](spectral/hilbert_analytic.md) · [lomb_scargle](spectral/lomb_scargle.md) · [music_doa](spectral/music_doa.md) · [n_sources_mdl](spectral/n_sources_mdl.md) · [ula_snapshots](spectral/ula_snapshots.md)

### stats (5)

[stat_correlation](stats/stat_correlation.md) · [stat_covariance](stats/stat_covariance.md) · [stat_describe](stats/stat_describe.md) · [stat_histogram](stats/stat_histogram.md) · [stat_zscore](stats/stat_zscore.md)

### transform (16)

[abel_inverse](transform/abel_inverse.md) · [abel_inverse_image](transform/abel_inverse_image.md) · [abel_revolve](transform/abel_revolve.md) · [abel_transform](transform/abel_transform.md) · [dct_transform](transform/dct_transform.md) · [dwt_inverse](transform/dwt_inverse.md) · [dwt_transform](transform/dwt_transform.md) · [hankel_image](transform/hankel_image.md) · [hankel_transform](transform/hankel_transform.md) · [laplace_inverse_talbot](transform/laplace_inverse_talbot.md) · [tf_bilinear](transform/tf_bilinear.md) · [tf_freq_response](transform/tf_freq_response.md) · [tf_impulse_response](transform/tf_impulse_response.md) · [tf_poles_zeros](transform/tf_poles_zeros.md) · [tf_step_response](transform/tf_step_response.md) · [wavelet_filters](transform/wavelet_filters.md)

### wave (7)

[wave_dominant_frequency](wave/wave_dominant_frequency.md) · [wave_fringe_period](wave/wave_fringe_period.md) · [wave_grating_orders](wave/wave_grating_orders.md) · [wave_membrane_mode](wave/wave_membrane_mode.md) · [wave_mode_frequencies](wave/wave_mode_frequencies.md) · [wave_nodal_lines](wave/wave_nodal_lines.md) · [wave_two_slit](wave/wave_two_slit.md)

---
© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
