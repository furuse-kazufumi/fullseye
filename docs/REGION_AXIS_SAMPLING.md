# Region axes and pixel sampling

`orientation_region` and `elliptic_axis` measure the largest connected component. They give the undefined-angle values
`0.5` and `π/2` when its sampled second moments are isotropic or when a disc or a regular polygon with four to twelve sides reproduces its
pixel centres. The same values also represent vertical axes. The radii are still the radii measured from the pixels.

最大連結成分について、二次モーメントが等方、または円や対象の正多角形で同じ画素が得られる場合、向きには既定値を返す。
楕円の半径は画素から測る。角度の既定値は、縦向きの主軸の値と同じ。

## Bound

Let the continuous convex outline have perimeter $P$, farthest distance $R$ from its centroid, and equal
principal second moments. Sample by membership at the centre of each unit pixel. Let $U$ be the union of sampled
foreground cells and $A=|U|$. Adding the cell interiors adds $A/12$ to each diagonal second moment, so the
unnormalised eigenvalue gap of $U$ is also the gap of the point samples.

The symmetric difference lies in a band of half-width $d=\sqrt{1/2}$, the centre-to-corner distance in one cell.
For a convex outline, its outer parallel band has area $dP+\pi d^2$, and its inner band has area at most $dP$
by integrating the perimeters of the inner parallel sets. Write $E=2dP+\pi d^2$. In coordinates centred on the
continuous centroid, the complex quadrupole $\int_U (x+iy)^2\,dx\,dy$ has magnitude at most $E(R+d)^2$.
Changing the reference to the sampled centroid subtracts $A(\Delta x+i\Delta y)^2$. Since
$\|\Delta\|\le E(R+d)/A$, the gap satisfies

$$
\sqrt{(M_{20}-M_{02})^2+4M_{11}^2}\ \le\ E(R+d)^2(1+E/A).
$$

The code bounds $R$ by the shorter observed span using the inscribed disc and the maximum radius-to-inradius
ratio of the supported outlines. It then uses $P\le 2\pi R$. This rejects gaps too large to come from these
outlines, but a smaller gap alone is insufficient evidence for suppressing an angle. A disc is accepted only if
one quadratic inequality separates the foreground from the background samples. For regular polygons the code
intersects the angles that can separate each outside sample from the foreground hull, then solves for a set
of equally spaced sides. It checks the resulting outline against the pixel centres. In particular, a resolved
ellipse can keep the original angle even inside the conservative bound.

Run `PYTHONPATH=.` with `python bench/region_axis_sampling.py` for the deterministic sweep. The ellipse columns
include the RMS error to the drawn orientation, the RMS scatter over translations after centring the errors at
each angle, and bit-for-bit equality with the previous CPU result. A single mask can be compatible with both an
elongated outline and a symmetric one at small sizes.

All 6,000 sampled isotropic shapes returned the fallback. The previous CPU implementation returned a different
angle on 5,950 of them. The largest measured gap was 6.25% of its bound. The ellipse sweep measured 4,480
ellipses. Each table entry is the smallest tested major radius at which every angle and displacement kept
its bits, including at all larger tested radii.

| Major/minor ratio | Radius (px) | Previous angular RMS error at that radius |
| --- | ---: | ---: |
| 1.01 | 20 | 11.64° |
| 1.02 | 16 | 8.85° |
| 1.03 | 16 | 4.82° |
| 1.05 | 12 | 4.35° |
| 1.10 | 8 | 4.56° |
| 1.20 | 5 | 5.15° |
| 1.30 | 8 | 1.94° |

At radius 5 and ratio 1.30, one ellipse generated the same pixels as a regular octagon. Its drawn angle was
0.1 rad and its previous angle was 0.1012 rad. The digitised mask alone could not distinguish those outlines.

The previous CPU and Torch evaluation orders already differed on 65 of 192 clear-axis test ellipses by up
to 3.33 × 10⁻¹⁶ in the normalised angle. The shared evaluation uses the previous CPU order. The Torch probe
ran on its CPU device.

## Path and operator audit

The reference disc uses radius 21.2 pixels and centre (row 47.3, column 88.6). XLD rows use the binary
marching-squares contour of that disc unless otherwise stated. Point-cloud rows use either that contour embedded
in a plane or a uniformly sampled planar disc. The judgement refers to the operator's own contract.

| Entry point | Old result on the reference disc | Help and judgement |
| --- | --- | --- |
| `orientation_region`, `lbl_orientation_region` | 0.262149 | Wrong. The help promises 0.5 for shapes with no main axis. CPU and GPU now share the decision and angle calculation. |
| `elliptic_axis`, `lbl_elliptic_axis` | Radii 21.2385 and 21.1455 px, phi 0.823564 rad | Wrong for the promised agreement with the region angle. Returns π/2 with the measured radii. |
| `fs_apply`, Python pipeline generation and standalone C generation | The Python-backed C ABI and generated Python call the registry. Standalone C has no implementation. | The registry call gets the same fix. A forced native route or standalone C cannot produce this angle. The ABI transports the scalar orientation as a tuple and has no match handle for the ellipse triple. |
| `object_table`, `object_select` | `orientation_deg` and `direction_deg` 47.1868°, `phi`, `orientation` and uniform-weight `phi_gray` 0.823564 rad | Wrong. The table promises a missing value when the axis is undefined. Now NaN with a reason. |
| `object_table` rectangle angles, `object_select` | `rect_angle_deg` and `rect2_phi` were already NaN on this disc because the box was exactly square | Right for this case. The table now also handles sampling that makes an otherwise square bound unequal. |
| `contour_features`, `contour_select` | Area angle 47.1862°, line angle 45.7761°, rectangle angle already NaN | The two finite directions contradicted the circle limit in the help. Binary marching-squares contours now use the recovered mask for the direction checks. Other contours use their stored point coordinates. |
| `orientation_xld`, `elliptic_axis_xld` | 0.292117, phi 0.917712 rad | Right under the fitted-ellipse contract. The help now notes that near-equal fitted axes can leave the angle sampling-dependent. |
| `xg_orientation`, `xg_elliptic_axis`, `hx_fit_ellipse_contour` | 0.745688, ratio 1.002425, inverse ratio 0.994389 | Right for point covariance. The orientation help now describes the effect of point spacing. The two axis ratios measure the supplied points. |
| `hx_fit_rectangle2_contour`, `hx_smallest_rect2_xld`, `r2_smallest_rectangle2` | Aspect 1, area fraction 0.126, drawn box of 2,016 foreground pixels | Right for a minimum box of the points or pixels. Several near-equivalent directions are possible. The mask operator help notes the choice when there is a tie. |
| `rectangularity`, `rectangularity_xld` | 0.814952 and 0.810942 | Right on the sample. The overlap score evaluates a moment rectangle. The region path now also considers orientations when a confirmed symmetric outline exceeds the previous sampling allowance. |
| `blob_features`, `segment_objects`, `principal_axis`, `pose_descriptor` | −0.823564 rad, −0.747232 rad, and 2.318028 rad in the two pose entries | Right under their sampled moment or PCA definitions. Each help entry now describes the angle limit for near-isotropic samples. |
| `elliptic_axis_gray` | Phi 2.318028 rad under constant positive disc weights | Right for the weighted covariance eigenvector. The help now describes instability near equal eigenvalues. |
| `realrun.moments`, `realrun.smallest_rectangle2`, `realrun.region_thickness` | Angle 0.823564 rad, box angle π/2 with equal half-lengths, maximum thickness 42.6715 px | Right for run moments and a selected hull box. Their help now describes sensitivity of the angle or thickness profile. |
| Studio region measurements | Moment angle from the sampled run covariance and rectangle angle from the chosen caliper result | The moment-angle column help now describes the sampling limit. A tie in the computed side lengths already suppresses the rectangle angle. |
| `fit_ellipse`, `fit_rectangle2`, `fit_rectangle2_lsq`, `fit_line`, `fit_line_contours` | −49.1346°, 90°, −89.8805°, −45.7761° and a fitted near-vertical line contour | Right for the specified fits. Fit help now describes equal eigenvalues or tied rectangles. The contour line is an orthogonal fit to vertices. Related ellipse and rectangle metrology reads these fitted parameters. |
| `fit_curve_principal_axis`, `fit_surface_principal_axes`, `fit_plane3` | Both principal curve/surface fits reject near isotropy. The plane fit returns the normal `[1, 0, 0]`. | Right. The former have stated isotropy gates, and the disc has a unique plane normal. |
| `moment_axes`, `pcseg.principal_axes`, `fit_line3`, `region_props` | Both point PCA calls give in-plane major vector approximately `[0, −0.717, 0.697]`. The line has the opposite sign. The voxel PCA gives `[0, −0.734, 0.680]`. | Right for the discrete covariance. The moment help already notes the tie. The other help entries now identify the repeat or near-repeat limit. |
| `cloud_groups`, `cloud_select_groups`, 3-D `object_table` | Cloud major axis NaN and normal `[1, 0, 0]` on the uniform planar disc. Sampled voxel table has a finite in-plane major direction and the same normal. | Right for their sampled-eigenvalue tie limits. Near-equal voxel axes can depend on sampling as described in the table guide. |
| `pcseg.obb`, `find_box_3d`, `fit_box3`, `smallest_box3`, `fit_ellipsoid` | The first two give a flat box with sampling-dependent in-plane axes. The other three raise on this planar input. | Right. The fitted 3-D primitives require nondegenerate 3-D data. A PCA box follows the sampled covariance. The box and ellipsoid help describes axis ambiguity. |
| `pca_align`, `register(init="pca")`, `register(init="auto")`, `match_pca` | On two samplings of the same disc, the initial `pca_align` rotates the plane about 68.8°, while `match_pca` gives the identity | Right for an ambiguous PCA start. The help already warns that the result requires distinct principal spreads, with refinement or another start available in registration. |
| `reflection_axis`, `detect_reflection_symmetry`, `detect_rotational_symmetry` | 2-D near 0° with margin 0.00450. In 3-D both choose the plane normal with a near-zero margin. | Right for the reported candidate and margin. Their help describes ambiguity and sampling. |
| `get_circle_pose` | Fitted normal depth component about −0.9957 on the binary disc contour. It is −1 for the ideal circle on the optical axis. | Right for solving the fitted cone. The two normals converge on the ideal front-facing circle. The help now describes the sensitivity to sampled vertices. |

The axis-independent size and ratio outputs remain valid for isotropic data. Local plane normals, plane
projection for triangulation, and the shape matchers' explicit angle sweeps do not require an object's unique
major direction. The image structure tensor and gradient keypoint directions are local measurements with
separate confidence rules. They do not use the region's moment gap.
