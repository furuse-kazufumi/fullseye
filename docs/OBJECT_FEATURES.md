# Features of regions: what is measured, how well, and how fast

`fullseye.object_table(regions, image=..., features=...)` measures every region of a label image, a label volume or a list of
regions that may overlap. `object_select(regions, "area > 200 and circularity > 0.8")` keeps those that satisfy a condition on any
of the items. `object_items()` lists the items with unit, range and meaning in seven languages; `object_suggest(regions, good, bad)`
proposes a condition from samples. On the command line:

    fullseye objects labels.png --where "area > 200 and circularity > 0.8" --sort=-area --table kept.csv
    fullseye objects labels.png --at 120,80
    fullseye objects mask.png --image photo.png --features "basic gray"
    fullseye objects labels.png --good 1,2,3 --bad 7,8 --turned

Conditions know ranges (`area in [100, 500]`, `not in`), `and`, `or`, `not`, parentheses, steps (`area > 50 then top(circularity, 3)`: the
three best among those left; `area > 50 and top(circularity, 3)`: those of the three best of all that are also large), samples
(`nearest(7, 5, area, major)`, `like(7, 10%, area)` with the number of a region) and outliers (`not outlier(area, 5)`).

## Next to the features of HALCON

The names and formulas were read in the public reference of HALCON 25.05 (the page is linked at each feature). Fullseye was not run against
HALCON, so this table compares definitions, not numbers or speed. Every feature of `select_shape`, `select_gray`,
`select_shape_proto` and `select_shape_std` has a counterpart. "same" means: the same formula on pixel centres.

### [`select_shape`](https://www.mvtec.com/doc/halcon/2505/en/select_shape.html)

| HALCON | here | |
|---|---|---|
| `area` | `area` | same |
| `row` | `row` | same |
| `column` | `col` | same |
| `width` | `width` | same |
| `height` | `height` | same |
| [`ratio`](https://www.mvtec.com/doc/halcon/2505/en/height_width_ratio.html) | `ratio` | same |
| `row1` | `row_min` | same |
| `column1` | `col_min` | same |
| `row2` | `row_max` | same |
| `column2` | `col_max` | same |
| [`circularity`](https://www.mvtec.com/doc/halcon/2505/en/circularity.html) | `circularity_farthest` | our `circularity` is 4 pi area / perimeter^2 |
| [`compactness`](https://www.mvtec.com/doc/halcon/2505/en/compactness.html) | `compactness` | same |
| [`contlength`](https://www.mvtec.com/doc/halcon/2505/en/contlength.html) | `contlength` | same |
| [`convexity`](https://www.mvtec.com/doc/halcon/2505/en/convexity.html) | `solidity` | the hull is counted in pixels |
| [`rectangularity`](https://www.mvtec.com/doc/halcon/2505/en/rectangularity.html) | `rectangularity` | same quantity, own search for the best rectangle; values may differ a little |
| [`ra`](https://www.mvtec.com/doc/halcon/2505/en/elliptic_axis.html) | `ra` | same |
| [`rb`](https://www.mvtec.com/doc/halcon/2505/en/elliptic_axis.html) | `rb` | same |
| [`phi`](https://www.mvtec.com/doc/halcon/2505/en/elliptic_axis.html) | `phi` | `orientation_deg` is the same in degrees; not defined for a region that is equally wide in every direction |
| [`anisometry`](https://www.mvtec.com/doc/halcon/2505/en/eccentricity.html) | `anisometry` | same |
| [`bulkiness`](https://www.mvtec.com/doc/halcon/2505/en/eccentricity.html) | `bulkiness` | same |
| [`struct_factor`](https://www.mvtec.com/doc/halcon/2505/en/eccentricity.html) | `struct_factor` | same |
| [`outer_radius`](https://www.mvtec.com/doc/halcon/2505/en/smallest_circle.html) | `outer_radius` | same |
| [`inner_radius`](https://www.mvtec.com/doc/halcon/2505/en/inner_circle.html) | `inner_radius` | to the edge of the pixels outside, not to their centres |
| [`inner_width`](https://www.mvtec.com/doc/halcon/2505/en/inner_rectangle1.html) | `inner_width` | same |
| [`inner_height`](https://www.mvtec.com/doc/halcon/2505/en/inner_rectangle1.html) | `inner_height` | same |
| [`dist_mean`](https://www.mvtec.com/doc/halcon/2505/en/roundness.html) | `dist_mean` | same |
| [`dist_deviation`](https://www.mvtec.com/doc/halcon/2505/en/roundness.html) | `dist_deviation` | same |
| [`roundness`](https://www.mvtec.com/doc/halcon/2505/en/roundness.html) | `roundness` | same |
| [`num_sides`](https://www.mvtec.com/doc/halcon/2505/en/roundness.html) | `num_sides` | same |
| [`connect_num`](https://www.mvtec.com/doc/halcon/2505/en/connect_and_holes.html) | `connect_num` | same |
| [`holes_num`](https://www.mvtec.com/doc/halcon/2505/en/connect_and_holes.html) | `holes` | same |
| [`area_holes`](https://www.mvtec.com/doc/halcon/2505/en/area_holes.html) | `area_holes` | same |
| [`max_diameter`](https://www.mvtec.com/doc/halcon/2505/en/diameter_region.html) | `max_diameter` | same |
| [`orientation`](https://www.mvtec.com/doc/halcon/2505/en/orientation_region.html) | `orientation` | `direction_deg` is the same in degrees |
| [`euler_number`](https://www.mvtec.com/doc/halcon/2505/en/euler_number.html) | `euler_number` | same |
| [`rect2_phi`](https://www.mvtec.com/doc/halcon/2505/en/smallest_rectangle2.html) | `rect2_phi` | same |
| [`rect2_len1`](https://www.mvtec.com/doc/halcon/2505/en/smallest_rectangle2.html) | `rect2_len1` | same |
| [`rect2_len2`](https://www.mvtec.com/doc/halcon/2505/en/smallest_rectangle2.html) | `rect2_len2` | same |
| [`moments_m11`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_2nd.html) | `moments_m11` | same |
| [`moments_m20`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_2nd.html) | `moments_m20` | same |
| [`moments_m02`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_2nd.html) | `moments_m02` | same |
| [`moments_ia`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_2nd.html) | `moments_ia` | same |
| [`moments_ib`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_2nd.html) | `moments_ib` | same |
| [`moments_m11_invar`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_2nd_invar.html) | `moments_m11_invar` | same |
| [`moments_m20_invar`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_2nd_invar.html) | `moments_m20_invar` | same |
| [`moments_m02_invar`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_2nd_invar.html) | `moments_m02_invar` | same |
| [`moments_phi1`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_2nd_rel_invar.html) | `moments_phi1` | same |
| [`moments_phi2`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_2nd_rel_invar.html) | `moments_phi2` | same |
| [`moments_m21`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_3rd.html) | `moments_m21` | same |
| [`moments_m12`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_3rd.html) | `moments_m12` | same |
| [`moments_m03`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_3rd.html) | `moments_m03` | same |
| [`moments_m30`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_3rd.html) | `moments_m30` | same |
| [`moments_m21_invar`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_3rd_invar.html) | `moments_m21_invar` | same; divided by area^3 as printed there, so it still changes with the size; `realrun.moments_3rd_invar` does not |
| [`moments_m12_invar`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_3rd_invar.html) | `moments_m12_invar` | same; divided by area^3 as printed there, so it still changes with the size; `realrun.moments_3rd_invar` does not |
| [`moments_m03_invar`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_3rd_invar.html) | `moments_m03_invar` | same; divided by area^3 as printed there, so it still changes with the size; `realrun.moments_3rd_invar` does not |
| [`moments_m30_invar`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_3rd_invar.html) | `moments_m30_invar` | same; divided by area^3 as printed there, so it still changes with the size; `realrun.moments_3rd_invar` does not |
| [`moments_i1`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_central.html) | `moments_i1` | same |
| [`moments_i2`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_central.html) | `moments_i2` | same |
| [`moments_i3`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_central.html) | `moments_i3` | same |
| [`moments_i4`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_central.html) | `moments_i4` | same |
| [`moments_psi1`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_central_invar.html) | `moments_psi1` | same |
| [`moments_psi2`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_central_invar.html) | `moments_psi2` | same |
| [`moments_psi3`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_central_invar.html) | `moments_psi3` | same |
| [`moments_psi4`](https://www.mvtec.com/doc/halcon/2505/en/moments_region_central_invar.html) | `moments_psi4` | same |

### [`select_gray`](https://www.mvtec.com/doc/halcon/2505/en/select_gray.html)

| HALCON | here | |
|---|---|---|
| `min` | `min_gray` | same |
| `max` | `max_gray` | same |
| [`area`](https://www.mvtec.com/doc/halcon/2505/en/area_center_gray.html) | `sum_gray` | same |
| [`row`](https://www.mvtec.com/doc/halcon/2505/en/area_center_gray.html) | `row_gray` | same |
| [`column`](https://www.mvtec.com/doc/halcon/2505/en/area_center_gray.html) | `col_gray` | same |
| [`ra`](https://www.mvtec.com/doc/halcon/2505/en/elliptic_axis_gray.html) | `ra_gray` | same |
| [`rb`](https://www.mvtec.com/doc/halcon/2505/en/elliptic_axis_gray.html) | `rb_gray` | same |
| [`phi`](https://www.mvtec.com/doc/halcon/2505/en/elliptic_axis_gray.html) | `phi_gray` | same |
| `median` | `median_gray` | same |
| [`mean`](https://www.mvtec.com/doc/halcon/2505/en/intensity.html) | `mean_gray` | same |
| [`deviation`](https://www.mvtec.com/doc/halcon/2505/en/intensity.html) | `deviation_gray` | same |
| [`plane_deviation`](https://www.mvtec.com/doc/halcon/2505/en/plane_deviation.html) | `plane_deviation` | same |
| [`anisotropy`](https://www.mvtec.com/doc/halcon/2505/en/entropy_gray.html) | `anisotropy_gray` | without the minus sign |
| [`entropy`](https://www.mvtec.com/doc/halcon/2505/en/entropy_gray.html) | `entropy_gray` | same |
| [`fuzzy_entropy`](https://www.mvtec.com/doc/halcon/2505/en/fuzzy_entropy.html) | `fuzzy_entropy` | same |
| [`fuzzy_perimeter`](https://www.mvtec.com/doc/halcon/2505/en/fuzzy_perimeter.html) | `fuzzy_perimeter` | same |
| `moments_row` | `moments_row_gray` | same |
| `moments_column` | `moments_col_gray` | same |
| [`alpha`](https://www.mvtec.com/doc/halcon/2505/en/moments_gray_plane.html) | `alpha_gray` | same |
| [`beta`](https://www.mvtec.com/doc/halcon/2505/en/moments_gray_plane.html) | `beta_gray` | same |

### [`select_shape_proto`](https://www.mvtec.com/doc/halcon/2505/en/select_shape_proto.html)

| HALCON | here | |
|---|---|---|
| `distance_dilate` | `pattern_distance_max` | same |
| `distance_contour` | `pattern_distance` | same |
| `distance_center` | `pattern_distance_center` | same |
| `covers` | `pattern_covers` | a share, not percent |
| `fits` | `pattern_fits` | same |
| `overlaps_abs` | `pattern_overlap` | same |
| `overlaps_rel` | `pattern_overlap_share` | a share, not percent |

### [`select_shape_std`](https://www.mvtec.com/doc/halcon/2505/en/select_shape_std.html)

| HALCON | here | |
|---|---|---|
| `max_area` | `area` | `top(area, 1)` |
| `rectangle1` | `extent` | `extent > 0.7` |
| `rectangle2` | `rect_fill` | `rect_fill > 0.7` |
| [`rectangularity`](https://www.mvtec.com/doc/halcon/2505/en/rectangularity.html) | `rectangularity` | same quantity, own search for the best rectangle; values may differ a little |

What is only here: the condition language above, regions that overlap and volumes in the same call, the reason for every dropped region, a missing
value where a region is too small, colour and texture items, percentiles, and units.

## All items

"from" is the number of pixels from which a value is given at all. Below it the column holds `nan` and `missing` says why.

| item | group | dimensions | unit | from | meaning |
|---|---|---|---|---|---|
| `area` | basic | 2 | {L}^2 | 1 | number of pixels times the area of one |
| `row` | basic | 2 | px | 1 | mean row of the pixels |
| `col` | basic | 2 | px | 1 | mean column of the pixels |
| `row_min` | basic | 2 | px | 1 | first row |
| `col_min` | basic | 2 | px | 1 | first column |
| `row_max` | basic | 2 | px | 1 | last row |
| `col_max` | basic | 2 | px | 1 | last column |
| `width` | basic | 2 | {L} | 1 | columns from the first to the last |
| `height` | basic | 2 | {L} | 1 | rows from the first to the last |
| `touches_border` | basic | 2, 3 | yes/no | 1 | touches the edge of the picture, so it may be cut off |
| `voxel_count` | basic | 3 | count | 1 | number of voxels |
| `volume` | basic | 3 | {L}^3 | 1 | number of voxels times the volume of one |
| `z` | basic | 3 | voxel | 1 | mean slice (first index) |
| `y` | basic | 3 | voxel | 1 | mean row (second index) |
| `x` | basic | 3 | voxel | 1 | mean column (third index) |
| `z_min` | basic | 3 | voxel | 1 | first slice |
| `z_max` | basic | 3 | voxel | 1 | last slice |
| `y_min` | basic | 3 | voxel | 1 | first row |
| `y_max` | basic | 3 | voxel | 1 | last row |
| `x_min` | basic | 3 | voxel | 1 | first column |
| `x_max` | basic | 3 | voxel | 1 | last column |
| `size_z` | basic | 3 | {L} | 1 | size of the box across the slices |
| `size_y` | basic | 3 | {L} | 1 | size of the box along the rows' index |
| `size_x` | basic | 3 | {L} | 1 | size of the box along the columns' index |
| `perimeter` | shape | 2 | {L} | 3 | length of the outline with holes, Crofton formula in 4 directions |
| `circularity` | shape | 2 | - | 9 | 4 pi area / perimeter^2, at most 1: 1 for a disc, pi/4 for a square. About 10 % higher than circularity of the outline of the same region (contour_select), whose length is measured from point to point: do not use one limit for both |
| `circularity_farthest` | shape | 2 | - | 9 | area / (pi max^2), max = distance from the centre to the farthest pixel; at most 1 (HALCON circularity) |
| `contlength` | shape | 2 | {L} | 3 | outer outline through the centres of the border pixels, steps of 1 and sqrt(2); no holes |
| `compactness` | shape | 2 | - | 9 | contlength^2 / (4 pi area), at least 1: 1 for a disc |
| `solidity` | shape | 2 | - | 3 | area / area of the convex hull: 1 without dents and holes |
| `convexity` | shape | 2 | - | 3 | area / area of the convex hull of the pixel squares; solidity counts the hull in pixels instead |
| `extent` | shape | 2 | - | 3 | area / area of the upright box |
| `ratio` | shape | 2 | - | 3 | height / width of the upright box |
| `rectangularity` | shape | 2 | - | 9 | 1 - difference to the rectangle of equal moments / its area; along the axes or along the smallest rectangle, the better one |
| `roundness` | shape | 2 | - | 9 | 1 - dist_deviation / dist_mean: 1 when all border pixels are equally far from the centre |
| `dist_mean` | shape | 2 | {L} | 3 | mean distance of the border pixels from the centre |
| `dist_deviation` | shape | 2 | {L} | 3 | standard deviation of these distances |
| `num_sides` | shape | 2 | - | 9 | number of sides if it is a regular polygon: 1.4111 (dist_mean / dist_deviation)^0.4724 |
| `equiv_diameter` | shape | 2 | {L} | 1 | diameter of the disc of equal area |
| `major` | shape | 2 | {L} | 3 | long axis (whole length) of the ellipse of equal moments, pixels as squares |
| `minor` | shape | 2 | {L} | 3 | short axis (whole length) of the ellipse of equal moments, pixels as squares |
| `elongation` | shape | 2, 3 | - | 3 | how much longer than wide: 2-D major / minor; 3-D ratio of the spreads along the first two axes |
| `eccentricity` | shape | 2 | - | 3 | sqrt(1 - (minor / major)^2): 0 for a disc, near 1 for a line |
| `orientation_deg` | shape | 2 | deg | 3 | direction of the long axis, counter-clockwise on the screen, 0 to the right; repeats after 180 |
| `direction_deg` | shape | 2 | deg | 3 | orientation_deg turned towards the end that is farther from the centre, so that head and tail differ; repeats after 360 |
| `ra` | shape | 2 | {L} | 3 | half the long axis of the ellipse of equal moments, pixels as points |
| `rb` | shape | 2 | {L} | 3 | half the short axis of the ellipse of equal moments, pixels as points |
| `phi` | shape | 2 | rad | 3 | HALCON name of orientation_deg, in radians: direction of the long axis, counter-clockwise on the screen; repeats after pi |
| `orientation` | shape | 2 | rad | 3 | HALCON name of direction_deg, in radians: phi turned towards the end that is farther from the centre, so that head and tail differ |
| `anisometry` | shape | 2 | - | 3 | ra / rb |
| `bulkiness` | shape | 2 | - | 3 | pi ra rb / area: 1 for an ellipse, larger with dents and holes |
| `struct_factor` | shape | 2 | - | 3 | anisometry * bulkiness - 1 |
| `feret_max` | shape | 2 | {L} | 3 | largest distance between two parallel lines that hold the region, pixels as squares |
| `feret_min` | shape | 2 | {L} | 3 | smallest distance between two parallel lines that hold the region: the slot it passes through |
| `max_diameter` | shape | 2 | {L} | 1 | largest distance between the centres of two pixels |
| `rect_length` | shape | 2 | {L} | 3 | long side of the smallest rectangle at any angle |
| `rect_width` | shape | 2 | {L} | 3 | short side of the smallest rectangle at any angle |
| `rect_angle_deg` | shape | 2 | deg | 3 | direction of its long side, counter-clockwise on the screen, 0 to the right; repeats after 180 |
| `rect_row` | shape | 2 | px | 1 | row of the centre of the smallest rectangle |
| `rect_col` | shape | 2 | px | 1 | column of the centre of the smallest rectangle |
| `rect_fill` | shape | 2 | - | 3 | area / area of the smallest rectangle at any angle |
| `rect2_len1` | shape | 2 | {L} | 1 | half the long side of the smallest rectangle round the pixel centres |
| `rect2_len2` | shape | 2 | {L} | 1 | half the short side of the smallest rectangle round the pixel centres |
| `rect2_phi` | shape | 2 | rad | 3 | direction of its long side, counter-clockwise on the screen; repeats after pi |
| `outer_radius` | shape | 2 | {L} | 1 | radius of the smallest circle round the pixel centres, plus half a pixel |
| `outer_row` | shape | 2 | px | 1 | row of the centre of this circle |
| `outer_col` | shape | 2 | px | 1 | column of the centre of this circle |
| `inner_radius` | shape | 2 | {L} | 1 | distance from the deepest pixel to the nearest pixel outside, minus half a pixel: the largest circle inside |
| `inner_row` | shape | 2 | px | 1 | row of the centre of this circle |
| `inner_col` | shape | 2 | px | 1 | column of the centre of this circle |
| `inner_width` | shape | 2 | {L} | 1 | width of the largest upright rectangle inside |
| `inner_height` | shape | 2 | {L} | 1 | height of the largest upright rectangle inside |
| `thickness_mean` | shape | 2 | {L} | 3 | mean thickness across the long axis |
| `thickness_max` | shape | 2 | {L} | 3 | largest thickness across the long axis |
| `holes` | shape | 2 | count | 1 | number of holes |
| `area_holes` | shape | 2 | {L}^2 | 1 | area of the holes |
| `connect_num` | shape | 2, 3 | count | 1 | number of separate pieces, corners connect |
| `euler_number` | shape | 2, 3 | count | 1 | pieces minus holes; in 3-D pieces minus tunnels plus cavities |
| `box_fill` | shape | 3 | - | 8 | voxels / voxels of the upright box |
| `equivalent_diameter` | shape | 3 | {L} | 1 | diameter of the ball of equal volume |
| `surface_area_crofton` | shape | 3 | {L}^2 | 8 | surface with cavities, Crofton formula in 13 directions |
| `sphericity_crofton` | shape | 3 | - | 27 | surface of the ball of equal volume / surface: 1 for a ball; a small body can pass 1, because its surface is estimated too small |
| `axis1` | shape | 3 | {L} | 4 | longest axis (whole length) of the ellipsoid of equal moments |
| `axis2` | shape | 3 | {L} | 4 | middle axis of this ellipsoid |
| `axis3` | shape | 3 | {L} | 4 | shortest axis of this ellipsoid |
| `axis1_z` | shape | 3 | - | 4 | z part of the unit vector along the longest axis (its largest part is positive) |
| `axis1_y` | shape | 3 | - | 4 | y part of this vector |
| `axis1_x` | shape | 3 | - | 4 | x part of this vector |
| `axis3_z` | shape | 3 | - | 4 | z part of the unit vector along the shortest axis (the normal of a plate) |
| `axis3_y` | shape | 3 | - | 4 | y part of this vector |
| `axis3_x` | shape | 3 | - | 4 | x part of this vector |
| `linearity` | shape | 3 | - | 4 | (l1 - l2) / l1 of the variances along the axes: near 1 for a rod |
| `planarity` | shape | 3 | - | 4 | (l2 - l3) / l1: near 1 for a plate |
| `isotropy` | shape | 3 | - | 4 | l3 / l1: 1 for a ball or a cube |
| `form` | shape | 3 | text | 8 | round, long, flat or blade, after Zingg: axis2 / axis1 and axis3 / axis2 against 2/3 |
| `cavities` | shape | 3 | count | 1 | number of closed cavities inside |
| `tunnels` | shape | 3 | count | 1 | number of holes that go through (a ring has 1) |
| `moments_m11` | moments | 2 | px^2 | 3 | sum over the pixel centres of (row - row_c) (col - col_c) |
| `moments_m20` | moments | 2 | px^2 | 3 | sum over the pixel centres of (row - row_c)^2 |
| `moments_m02` | moments | 2 | px^2 | 3 | sum over the pixel centres of (col - col_c)^2 |
| `moments_ia` | moments | 2 | px^2 | 3 | larger eigenvalue of the matrix of moments_m20, m11, m02 |
| `moments_ib` | moments | 2 | px^2 | 3 | smaller eigenvalue of the matrix of moments_m20, m11, m02 |
| `moments_m21` | moments | 2 | px^3 | 3 | sum over the pixel centres of (row - row_c)^2 (col - col_c) |
| `moments_m12` | moments | 2 | px^3 | 3 | sum over the pixel centres of (row - row_c) (col - col_c)^2 |
| `moments_m03` | moments | 2 | px^3 | 3 | sum over the pixel centres of (col - col_c)^3 |
| `moments_m30` | moments | 2 | px^3 | 3 | sum over the pixel centres of (row - row_c)^3 |
| `moments_m11_invar` | moments | 2 | - | 3 | moments_m11 / area^2 (area in pixels); the same at any size, but changes when the region is turned |
| `moments_m20_invar` | moments | 2 | - | 3 | moments_m20 / area^2 (area in pixels); the same at any size, but changes when the region is turned |
| `moments_m02_invar` | moments | 2 | - | 3 | moments_m02 / area^2 (area in pixels); the same at any size, but changes when the region is turned |
| `moments_m21_invar` | moments | 2 | - | 3 | moments_m21 / area^3 (area in pixels); still changes with the size (1 / length), and when the region is turned |
| `moments_m12_invar` | moments | 2 | - | 3 | moments_m12 / area^3 (area in pixels); still changes with the size (1 / length), and when the region is turned |
| `moments_m03_invar` | moments | 2 | - | 3 | moments_m03 / area^3 (area in pixels); still changes with the size (1 / length), and when the region is turned |
| `moments_m30_invar` | moments | 2 | - | 3 | moments_m30 / area^3 (area in pixels); still changes with the size (1 / length), and when the region is turned |
| `moments_phi1` | moments | 2 | - | 3 | (m20 + m02) / area^2 |
| `moments_phi2` | moments | 2 | - | 3 | ((m20 - m02)^2 + 4 m11^2) / area^4 |
| `moments_i1` | moments | 2 | px^4 | 3 | affine moment invariant I1 of Flusser and Suk, not scaled |
| `moments_i2` | moments | 2 | px^12 | 3 | affine moment invariant I2 of Flusser and Suk, not scaled |
| `moments_i3` | moments | 2 | px^8 | 3 | affine moment invariant I3 of Flusser and Suk, not scaled |
| `moments_i4` | moments | 2 | px^12 | 3 | affine moment invariant I4 of Flusser and Suk, not scaled |
| `moments_psi1` | moments | 2 | - | 3 | moments_i1 / area^4: the same for any stretched, sheared or turned copy |
| `moments_psi2` | moments | 2 | - | 3 | moments_i2 / area^10: the same for any stretched, sheared or turned copy |
| `moments_psi3` | moments | 2 | - | 3 | moments_i3 / area^7: the same for any stretched, sheared or turned copy |
| `moments_psi4` | moments | 2 | - | 3 | moments_i4 / area^11: the same for any stretched, sheared or turned copy |
| `hu1` | moments | 2 | - | 3 | invariant number 1 of Hu: the same when moved, turned or scaled; from the pixel centres |
| `hu2` | moments | 2 | - | 3 | invariant number 2 of Hu: the same when moved, turned or scaled; from the pixel centres |
| `hu3` | moments | 2 | - | 3 | invariant number 3 of Hu: the same when moved, turned or scaled; from the pixel centres |
| `hu4` | moments | 2 | - | 3 | invariant number 4 of Hu: the same when moved, turned or scaled; from the pixel centres |
| `hu5` | moments | 2 | - | 3 | invariant number 5 of Hu: the same when moved, turned or scaled; from the pixel centres |
| `hu6` | moments | 2 | - | 3 | invariant number 6 of Hu: the same when moved, turned or scaled; from the pixel centres |
| `hu7` | moments | 2 | - | 3 | invariant number 7 of Hu: the same when moved, turned or scaled; from the pixel centres |
| `mean_gray` | gray | 2, 3 | grey value | 1 | mean grey value |
| `deviation_gray` | gray | 2, 3 | grey value | 2 | standard deviation of the grey values |
| `min_gray` | gray | 2, 3 | grey value | 1 | smallest grey value |
| `max_gray` | gray | 2, 3 | grey value | 1 | largest grey value |
| `sum_gray` | gray | 2, 3 | grey value | 1 | sum of the grey values |
| `contrast_gray` | gray | 2, 3 | grey value | 1 | mean grey value minus that of the background up to 3 pixels around; other regions are left out |
| `p05_gray` | gray | 2, 3 | grey value | 20 | 5 % of the pixels are darker |
| `p25_gray` | gray | 2, 3 | grey value | 4 | 25 % of the pixels are darker |
| `median_gray` | gray | 2, 3 | grey value | 1 | half of the pixels are darker |
| `p75_gray` | gray | 2, 3 | grey value | 4 | 75 % of the pixels are darker |
| `p95_gray` | gray | 2, 3 | grey value | 20 | 95 % of the pixels are darker |
| `entropy_gray` | gray | 2, 3 | bit | 2 | entropy of the histogram with 256 levels: 0 when all are equal |
| `anisotropy_gray` | gray | 2, 3 | - | 2 | share of the entropy that comes from the darker half of the pixels (HALCON prints it with a minus sign) |
| `fuzzy_entropy` | gray | 2 | - | 1 | how undecided the pixels are between black and white: 0 for black or white, 1 for mid grey |
| `fuzzy_perimeter` | gray | 2 | - | 2 | sum of the steps between neighbouring pixels on the same black to white scale |
| `row_gray` | gray | 2 | px | 1 | row of the centre of gravity with the grey values as weights |
| `col_gray` | gray | 2 | px | 1 | column of the centre of gravity with the grey values as weights |
| `ra_gray` | gray | 2 | {L} | 3 | ra with the grey values as weights |
| `rb_gray` | gray | 2 | {L} | 3 | rb with the grey values as weights |
| `phi_gray` | gray | 2 | rad | 3 | phi with the grey values as weights |
| `alpha_gray` | gray | 2 | grey value/px | 4 | slope of the fitted grey plane down the rows, per pixel |
| `beta_gray` | gray | 2 | grey value/px | 4 | slope of the fitted grey plane along the columns to the right, per pixel |
| `plane_deviation` | gray | 2 | grey value | 4 | standard deviation from the fitted grey plane: a slow shading does not count |
| `moments_row_gray` | gray | 2 | grey value/px | 3 | sum of (row - centre)(value - mean) / area^2 |
| `moments_col_gray` | gray | 2 | grey value/px | 3 | sum of (column - centre)(value - mean) / area^2 |
| `mean_r` | color | 2, 3 | colour value | 1 | mean of red |
| `mean_g` | color | 2, 3 | colour value | 1 | mean of green |
| `mean_b` | color | 2, 3 | colour value | 1 | mean of blue |
| `deviation_r` | color | 2, 3 | colour value | 2 | standard deviation of red |
| `deviation_g` | color | 2, 3 | colour value | 2 | standard deviation of green |
| `deviation_b` | color | 2, 3 | colour value | 2 | standard deviation of blue |
| `hue` | color | 2, 3 | deg | 1 | hue of the summed colour: 0 red, 120 green, 240 blue; repeats after 360 |
| `hue_spread` | color | 2, 3 | - | 2 | 0 when all pixels have one hue, 1 when the hues cancel out |
| `saturation` | color | 2, 3 | - | 1 | mean of (largest - smallest colour) / largest: 0 for grey |
| `texture_energy` | texture | 2 | - | 9 | sum of the squared shares of the pairs of neighbouring grey levels (8 levels, 4 directions): 1 for one flat grey |
| `texture_contrast` | texture | 2 | - | 9 | mean squared difference of neighbouring grey levels |
| `texture_correlation` | texture | 2 | - | 9 | correlation of neighbouring grey levels |
| `texture_homogeneity` | texture | 2 | - | 9 | mean of 1 / (1 + difference) of neighbouring grey levels: 1 when neighbours are equal |
| `pattern_distance_center` | pattern | 2 | {L} | 1 | distance between the centres of the region and of the sample |
| `pattern_distance` | pattern | 2 | {L} | 1 | smallest distance between the border pixels of the two |
| `pattern_distance_max` | pattern | 2 | {L} | 1 | the same with a diagonal step counted as 1 (maximum norm) |
| `pattern_overlap` | pattern | 2 | {L}^2 | 1 | area common to the region and the sample |
| `pattern_overlap_share` | pattern | 2 | - | 1 | this area / area of the region (HALCON gives percent) |
| `pattern_fits` | pattern | 2 | yes/no | 1 | the sample can be moved, without turning, so that it lies inside |
| `pattern_covers` | pattern | 2 | - | 1 | share of the region that the moved sample can reach (opening; HALCON gives percent) |

Angles: 0 to the right, counter-clockwise on the screen, in degrees; the names end in `_deg`. `orientation_deg` and `rect_angle_deg` describe an axis,
lie in (-90, 90] and repeat after 180; `direction_deg` tells head from tail, lies in (-180, 180] and repeats after 360.
`angle_wrap(t["orientation_deg"], ref=90, period=180)` brings them around another reference. HALCON's `phi`, `orientation` and `rect2_phi` give the same
angles in radians; they are shown when named, not by default. The older `blob_features` turns its `angle` clockwise, in radians.

Places: `row_min`, `row_max`, `col_min`, `col_max` are the first and the last pixel of the region (`x_min` and so on in a volume). A condition also
understands HALCON's `row1`, `row2`, `column1`, `column2` and `column`.

## When the parts lie in different directions

`object_items()` says for every item what happens when the same part is turned (column `turning`; on the command line
`fullseye objects --items`):

- `same`: the value stays. Only the pixels make it swing a little; the columns `wobble_10`, `wobble_30`, `wobble_100`, `wobble_300` say how far.
- `turns`: the part gets another value. The column `instead` names items that say nearly the same and do not turn.
- `follows`: a place or an angle. It moves with the part, as it should; it does not say what kind of part it is.

If the parts lie in any direction, choose by items that are `same`:

| changes when turned | instead |
|---|---|
| `width` `height` `pattern_fits` `pattern_covers` | `rect_length` `rect_width` |
| `size_z` `size_y` `size_x` | `axis1` `axis2` `axis3` |
| `extent` | `rect_fill` `rectangularity` |
| `ratio` | `elongation` |
| `inner_width` `inner_height` | `inner_radius` `thickness_max` |
| `box_fill` | `planarity` `linearity` |
| `moments_m11` `moments_m20` `moments_m02` | `moments_ia` `moments_ib` |
| `moments_m21` `moments_m12` `moments_m03` `moments_m30` `moments_m21_invar` `moments_m12_invar` `moments_m03_invar` `moments_m30_invar` | `hu3` `hu4` |
| `moments_m11_invar` `moments_m20_invar` `moments_m02_invar` | `moments_phi1` `moments_phi2` |
| `fuzzy_perimeter` | `deviation_gray` |
| `alpha_gray` `beta_gray` `moments_row_gray` `moments_col_gray` | `plane_deviation` `deviation_gray` |
| `texture_energy` `texture_contrast` `texture_correlation` `texture_homogeneity` | `entropy_gray` `deviation_gray` |

The names of HALCON's `moments_*_invar` mean that the size does not matter. Turning does: `moments_m20_invar` of a bar that lies is not that of the
same bar when it stands. `moments_phi1`, `moments_phi2`, `moments_psi*` and `hu*` do not turn.

How far turning and shifting alone moves the items of the kind `same` (largest minus smallest value, as a share of it; the largest of seven parts:
rectangle, ellipse, L, triangle, bracket with a hole, pear, star; 57 pictures each, drawn from the formula, so nothing is resampled):

| item | 10 px long | 30 px | 100 px | 300 px |
|---|---|---|---|---|
| `area` | 34 % | 13 % | 3.5 % | 1.3 % |
| `perimeter` | 21 % | 9.2 % | 8.1 % | 7.9 % |
| `circularity` | 45 % | 22 % | 17 % | 17 % |
| `solidity` | 27 % | 6.2 % | 2.4 % | 0.6 % |
| `roundness` | 19 % | 4.4 % | 2.4 % | 2.1 % |
| `rect_length` | 28 % | 10 % | 10 % | 3.7 % |
| `rect_width` | 52 % | 14 % | 10 % | 3.9 % |
| `rect_fill` | 46 % | 17 % | 5.4 % | 1.9 % |
| `elongation` | 31 % | 11 % | 2.7 % | 0.91 % |
| `outer_radius` | 24 % | 6.9 % | 1.6 % | 0.6 % |
| `inner_radius` | 49 % | 23 % | 5.8 % | 2 % |
| `moments_phi1` | 30 % | 8.8 % | 2.6 % | 1.1 % |
| `hu3` | 170 % | 38 % | 12 % | 5.8 % |
| `mean_gray` | 5.9 % | 2 % | 0.62 % | 0.14 % |
| `deviation_gray` | 26 % | 6 % | 1.7 % | 0.6 % |
| `entropy_gray` | 22 % | 5.9 % | 0.58 % | 0.25 % |
| `hue` | 7.7 % | 2.3 % | 0.99 % | 0.24 % |

`python tools/object_item_turning.py` measures all items again. What to keep in mind:

- Set a limit farther from the good parts than this swing. `perimeter` and `circularity` do not get better on larger parts.
- `rect_length` and `rect_width` jump by 22 % on a triangle or a star, however large: the smallest rectangle fits them in several ways that are
  equally small. The table leaves these two parts out for these items; take `feret_max` and `feret_min` there.
- Texture items compare a pixel with its neighbour in steps of one pixel along rows, columns and diagonals. A texture with a direction (brushed
  metal, print) gets another value when turned, and the diagonal step is longer than the straight one.
- Turning a finished picture is worse than turning the part: the interpolation smooths it. On parts of 100 pixels it moved `deviation_gray` by 8 %
  instead of 0.5 %, `plane_deviation` by 30 % instead of 1.4 %, `texture_contrast` by 94 % instead of 13 % (`--resample`).
- In a mirrored copy everything of the kind `same` stays, except `hu7`, which changes its sign (column `mirrored`). `scaling` is the power of the
  size in the value.

`object_suggest(..., turned=True)` (`--turned` on the command line) leaves out what turns or follows. Without it all items are considered as before;
when the good samples lie more than 10 degrees apart and the proposal uses such an item, `notes` says so. `turn_risk` names the items of the proposal
that change, and those whose limit is closer to a sample than the swing above.

## Limits from samples

| | takes | drops good samples | sees combinations | good for |
|---|---|---|---|---|
| `object_suggest` | regions | never | no | a few samples that one to three limits tell apart |
| `mt_ranges` | table | when that is cheaper (`miss_cost`) | no | many samples that overlap, plain limits wanted |
| `mt_space`, `mt_distance`: `md_sq < limit` | table | as `mt_limit` is told | yes | features that belong together (long *and* light); at least 3 good parts per feature |

`mt_optimize` does the last two and compares them:

    t = fs.object_table(labels, features="area width height solidity mean_gray", image=photo)
    o = fs.mt_optimize(t, good=[1, 2, ...], bad=[40, 41, ...], miss_cost=5)
    o["advice"]                              # "box" or "md"
    fs.object_select(labels, o["where"])     # the box
    fs.select_rows(o["table"], o["where_md"])   # the distance

Read `o["compare"]["held_back"]`, not `["samples"]`: the first counts parts that were not used for the limits. Tried on ten features, each pair correlated
0.5, two of them shifted by 2 standard deviations in opposite directions, with 60 good and 30 bad samples (mean of 20 trials; 40,000 new parts each):

| | dropped good / missed bad on the samples | held back | new parts |
|---|---|---|---|
| distance | 3 % / 8 % | 6 % / 13 % | 4 % / 11 % |
| ranges | 4 % / 7 % | 7 % / 18 % | 9 % / 15 % |

The best possible there is 2.3 % / 2.3 %.

Real parts do worse. Half of the parts gave the limits, the other half was judged, five times over; a missed bad part cost as much more as there were
fewer of them. Dropped good / missed bad, in percent:

| | steel plates, one fault against the others (mean of 6) | VisA, 6 products, 30 features of `object_table` (mean) |
|---|---|---|
| distance, `mt_optimize` | 15 / 13 | 18 / 18 |
| ranges, `mt_optimize` | 19 / 9 | 17 / 21 |
| `object_suggest` | 6 / 37 | 1 / 63 |
| distance from good parts only, `allowed=0.05` | 6 / 39 | 5 / 45 |
| ranges from good parts only | 7 / 38 | 4 / 61 |

- The numbers held back were near the truth: 15 / 13 and 17 / 19 were told for the distance. That holds only when all choices are made inside: on SECOM
  (590 sensor values, 104 bad of 1567) 30 features picked beforehand with the same samples told 38 / 41, and new parts gave 53 / 35.
  Choosing with half of those samples and checking with the other half (`f = mt_items(t, good[::2], bad[::2])`, `mt_optimize(t, good[1::2], bad[1::2],
  items=f)`) told 38 / 61, and new parts gave 35 / 54. `notes` says when the samples are the same. More than 200 items are refused before the work begins.
- SECOM as a whole: no way was of use. One missing value leaves a part without a distance: it is unknown (`unknown_good`, `unknown_bad`) and does not pass.
  Items that more than 5 % of the good parts lack are left out (`most_missing`); that left 11 % of the good parts without a distance, instead of 38 %.
- Features of a whole part often do not see a fine scratch, and no method can bring back what they do not hold: 59 to 89 % of the scratched parts were
  missed by distance and ranges on two of the products (8 to 33 % on three others). Cut such a fault out as a region first (`dyn_threshold` or
  `lines_gauss`, then `object_table` of these regions), and measure that.
- A kind of fault that was not among the samples (each kind left out once; mean of the missed parts of that kind, with it / without it): distance
  15 % / 14 % (steel), 18 % / 22 % (VisA); ranges 10 % / 15 % and 23 % / 26 %; `object_suggest` 39 % / 46 % and 61 % / 66 %. The mean hides single
  kinds: gum with a piece missing went from 10 % to 31 %. The distance from good parts only does not depend on it, but misses more from the start.

Steel Plates Faults (Buscema, Terzi, Tastle) and SECOM (McCann, Johnston): UCI Machine Learning Repository, CC BY 4.0. VisA (Zou et al. 2022): CC BY 4.0.
The steel table has no faultless plates; one kind of fault took the place of the good parts.

Limits of the method:

- A bad part among the good samples widens the limit: 1 of 60 moved it from 4.4 to 117, and all parts like it passed. `suspects` names such samples
  when they are far off; nothing is removed, look at them and call again without the bad ones. **An empty list does not mean that all are good.** Bad parts 5 standard
  deviations off in one of three items were mostly not noticed (15 trials each):

  | good + bad among them | bad parts like them that pass | trials in which none was named |
  |---|---|---|
  | 60 + 3 | 58 % | 8 of 15 |
  | 60 + 6 | 85 % | 14 of 15 |
  | 60 + 12 | 97 % | 15 of 15 |
  | 200 + 20 | 87 % | 13 of 15 |

  Bad samples given as `bad`, and a look at the parts themselves, are the only cure. When more than 5 % are named, do not leave them all out: look at the first 10. Real good parts vary with long tails: 7 of 72 to 47 of 1004 were named.
- Items that are not used have no say. A value far from all good samples (6 standard deviations) makes the part unknown in `mt_distance`; with ranges ask for
  `where_known and where`. A fault that moves an unused item less than that still passes; `notes` names these items.
- Good parts of two kinds: one unit space spans both, and a part between them passes. `notes` says so when hardly any good part lies between. On the real tables it
  spoke for 7 of 15 mixtures of two steel faults, and for 3 of 13 sets of one kind: two faults whose values lie in two heaps, and boards from different picture series.
  One unit space for each kind was not better there (each had half the samples), so compare.
- The gains are about the bad samples given. A fault that is not among them has no say, and a feature it needs may be dropped.
- A feature that is constant among the good parts (no holes) cannot be in the distance; `mt_ranges` can use it when there are bad samples, or when it is
  counted in whole steps (holes). Otherwise no range is made up: another value is unknown.
- Some useless features get a gain: about 1 of the 8 in the trial above, more with more than about 30 features. The two that matter were always found.
- With good samples only, the share of good parts dropped can be set. Which features matter and what passes cannot be known.

## Learning from good and bad samples

| samples at hand | take |
|---|---|
| good parts only | `mt_space`, `mt_limit`; several kinds of good parts: `group_mixture` finds them |
| good and bad, limits a person can read and move | `mt_ranges`, `object_suggest` |
| good and bad (10 or more of each), fewest errors | `object_learn`, `object_judge` |

    m = fs.object_learn(t, good=[1, 2, ...], bad=[40, 41, ...], miss_cost=5)
    m["held_back"]["dropped"], m["held_back"]["missed_at_most"], m["order"]["item"][:5], m["notes"]
    fs.select_rows(fs.object_judge(m, new_table), "bad_score < 0")      # unknown parts do not pass

The Mahalanobis-Taguchi distance knows how far a part is from the good ones, not in which direction the bad ones lie. `method="normal"` (discriminant
analysis, computed directly) uses both; `method="few"` (logistic regression on the items and their squares) leaves items out and says how exactly it
converged. Dropped good / missed bad on parts held back from every choice, in percent, a missed part weighing as much more as there were fewer bad ones:

| | steel plates (mean of 6) | VisA, 6 products (mean) | SECOM |
|---|---|---|---|
| distance (MT) | 11 / 14 | 17 / 19 | 43 / 47 |
| `object_learn`, `"normal"` | 12 / 10 | 9 / 10 | 41 / 26, and 12 / 5 unknown |
| `object_learn`, `"few"` | 11 / 11 | 9 / 10 | not tried |
| `train_class_svm` | 20 / 11 | 10 / 20 | 23 / 57 |
| `train_class_mlp` | 12 / 9 | 9 / 13 | 38 / 58 |

- One trial moves by about ± 4 points (`width`). In a trial with the same division of the samples, discriminant analysis was better than the distance beyond that
  width on 3 of the 6 steel tables and 5 of the 6 products, and never worse; on SECOM the difference was within the width.
- Starting from the items that the MT method chose instead of all: no difference on steel (-0.1 points), 1.0 point worse on VisA. The shrinking already deals
  with useless items, so all items are taken. On SECOM (590 items) the errors were the same too (36 %).
- `"normal"` takes about 1 s for 1000 parts and 30 items, `"few"` 20 to 60 s.
- Two normal distributions whose best limit is known (2.3 / 2.3): with 60 good and 30 bad samples both ways told 4.0 / 4.5, and new parts gave 3.6 / 3.4.

- **Unknown** (`why` says it): a value is missing; the part is unlike all samples; an item that the model does not use or that never varied is far off; or the
  part lies farther from the bad samples than any good one did. A shift of 4 standard deviations to that other side is no longer mostly `good`.
- **Several pictures of one part**: pass its number as `part`. Otherwise the same part is learned and tried, and the errors told are
  far too good. Only near copies are noticed without it. The columns given as `part` and `taken` are not used as items; `notes` says when another column goes along with
  them, or when neither was given.
- **A later table that is shifted as a whole** (light, scale, batch): `notes` of `object_judge` says so from 10 parts called good on, when they lie more than half
  a standard deviation to one side. A smaller shift is not told, and can still let more bad parts pass; with fewer than 10 nothing
  is looked at. `notes` says both.
- **An item that `"few"` does not use**: 16 % of the good parts moved by 5 standard deviations in it were still called `good`; a smaller fault there passes.

**The light instead of the fault.** In VisA the first half of the good pictures can be told from the second half with an AUC of 0.71 to 0.94, where 0.5 would be
right: the features also hold how the pictures were taken. Good and bad parts were not pictured in turn, so some of the 9 / 10 above may be the light. Without
grey and colour items the error doubles, from 9 to 19 %; how much of that is fault and how much is light, these pictures cannot tell. `object_learn` makes both
trials each time (`series`, `without_tone`) and warns. It warned on all 12 tables of the trial. The steel table does not say in which order its plates stand, so there the reason is not known; among 30 drawn
sets without any change at most 2 were accused. Picture good and bad parts in turn, and pass the times as `taken`.

## Very small regions

For sampled discs, squares and regular polygons within the axis check's range, `object_table` gives `nan` if the pixels also match
an outline with no principal direction. This applies to the moment angles and to `phi_gray` when the grey weight is constant
throughout the region. The smallest-rectangle angles are missing when sampling can account for which side was longer.
For other grey weights, angle stability depends on the separation between the two sampled weighted moments. In a volume, a
missing axis indicates equal or nearly equal sampled principal lengths.

A region of one pixel has an area, a place and a box, but no roundness, no direction and no hull worth the name. `object_table` gives `nan` with the
reason. The older functions keep their answers, which look like measurements and are none:

| region | function | answer |
|---|---|---|
| 1 pixel | `blob_features` | perimeter 2.68, major = minor 1.15, angle 0, eccentricity 0, circularity 1, extent 1, solidity 1 |
| 2 pixels | `blob_features` | perimeter 4.58, major 2.31, minor 1.15, circularity 1, solidity 1 |
| 1 voxel | `vol_region_props` | surface area 1.73, sphericity 2.79 |

## How far from the truth

Shapes drawn on the pixel grid at 40 random places and turns for each size; the table shows the **largest** error of the 40 against the formula.
`python tools/object_item_errors.py` repeats it. How to read it:

- Below about 8 pixels across, shape items are off by 5 to 30 %, some by more. Compare such regions with each other, not with a formula.
- `perimeter` of straight-edged shapes at an unlucky angle stays 5 % off however large they are (four directions are counted), and `circularity` of
  a turned rectangle therefore 11 to 14 %.
- `contlength` and `compactness` count steps along the pixels; on round shapes they end up to 5 % and 10 % too long, also at large sizes. The 0 %
  of `compactness` on small discs only comes from its lower limit of 1.
- `inner_radius`, `feret_*`, `rect_*` are off by up to half a pixel on either side: divide 1 by the width to know what to expect.

### Disc, diameter d

| item | d = 3 | d = 5 | d = 8 | d = 12 | d = 20 | d = 40 | d = 100 |
|---|---|---|---|---|---|---|---|
| `area` | 43.4 % | 8.3 % | 6.5 % | 2.7 % | 1.6 % | 0.7 % | 0.2 % |
| `perimeter` | 31.3 % | 5.5 % | 4.5 % | 1.4 % | 1.8 % | 0.5 % | 0.2 % |
| `circularity` | no value | 2.3 % | 4.4 % | 2.9 % | 3.5 % | 1.2 % | 0.4 % |
| `circularity_farthest` | no value | 0.0 % | 3.7 % | 2.2 % | 1.9 % | 1.0 % | 0.3 % |
| `compactness` | no value | 0.0 % | 0.0 % | 0.0 % | 5.7 % | 7.9 % | 9.8 % |
| `solidity` | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % |
| `roundness` | no value | 15.1 % | 9.0 % | 5.8 % | 3.4 % | 1.6 % | 0.6 % |
| `major` | 23.0 % | 7.9 % | 5.8 % | 2.4 % | 1.2 % | 0.5 % | 0.1 % |
| `minor` | 23.0 % | 11.6 % | 7.0 % | 3.4 % | 2.3 % | 0.5 % | 0.1 % |
| `elongation` | 50.0 % | 21.8 % | 12.2 % | 6.0 % | 3.6 % | 0.8 % | 0.2 % |
| `anisometry` | 63.3 % | 23.2 % | 12.5 % | 6.1 % | 3.6 % | 0.8 % | 0.2 % |
| `bulkiness` | 21.5 % | 3.1 % | 1.0 % | 0.3 % | 0.1 % | 0.0 % | 0.0 % |
| `outer_radius` | 27.6 % | 16.2 % | 12.1 % | 8.2 % | 4.9 % | 2.5 % | 1.0 % |
| `inner_radius` | 66.7 % | 40.0 % | 22.4 % | 14.1 % | 10.7 % | 5.4 % | 2.2 % |
| `feret_max` | 41.4 % | 16.6 % | 15.2 % | 8.7 % | 6.3 % | 3.4 % | 1.4 % |
| `feret_min` | 33.3 % | 20.0 % | 12.5 % | 0.0 % | 5.0 % | 0.0 % | 0.0 % |
| `max_diameter` | 52.9 % | 10.6 % | 9.0 % | 2.8 % | 1.4 % | 0.4 % | 0.1 % |
| `equiv_diameter` | 24.8 % | 4.3 % | 3.3 % | 1.4 % | 0.8 % | 0.3 % | 0.1 % |
| `dist_mean` | 52.9 % | 22.7 % | 14.8 % | 9.0 % | 5.4 % | 2.6 % | 1.0 % |
| `contlength` | 57.6 % | 18.3 % | 10.5 % | 3.5 % | 2.3 % | 3.6 % | 4.8 % |
| `ra` | 33.3 % | 5.4 % | 4.8 % | 2.0 % | 1.1 % | 0.4 % | 0.1 % |
| `rb` | 33.3 % | 14.6 % | 8.1 % | 3.8 % | 2.5 % | 0.5 % | 0.1 % |
| `inner_width` | 41.4 % | 41.4 % | 23.7 % | 17.9 % | 6.1 % | 2.5 % | 1.8 % |
| `moments_phi1` | 21.5 % | 3.1 % | 1.0 % | 0.3 % | 0.1 % | 0.0 % | 0.0 % |
| `moments_psi1` | 38.3 % | 6.1 % | 2.0 % | 0.5 % | 0.2 % | 0.0 % | 0.0 % |

### Ellipse d x d/2

| item | d = 4 | d = 6 | d = 10 | d = 16 | d = 30 | d = 60 | d = 120 |
|---|---|---|---|---|---|---|---|
| `area` | 27.3 % | 15.1 % | 7.0 % | 3.5 % | 1.9 % | 0.7 % | 0.2 % |
| `perimeter` | 19.3 % | 10.9 % | 5.6 % | 4.1 % | 1.6 % | 0.8 % | 0.5 % |
| `circularity` | no value | 11.9 % | 6.3 % | 5.2 % | 2.3 % | 1.1 % | 0.9 % |
| `circularity_farthest` | no value | 74.7 % | 28.1 % | 17.8 % | 5.5 % | 2.9 % | 1.0 % |
| `solidity` | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % |
| `major` | 24.6 % | 11.4 % | 7.1 % | 3.0 % | 1.1 % | 0.4 % | 0.2 % |
| `minor` | 22.1 % | 14.2 % | 8.0 % | 3.4 % | 1.5 % | 0.5 % | 0.2 % |
| `elongation` | 40.5 % | 21.6 % | 8.2 % | 5.4 % | 2.5 % | 0.6 % | 0.3 % |
| `eccentricity` | 13.9 % | 7.3 % | 3.2 % | 2.0 % | 0.9 % | 0.2 % | 0.1 % |
| `ra` | 22.5 % | 11.8 % | 6.5 % | 3.3 % | 1.1 % | 0.4 % | 0.2 % |
| `rb` | 32.7 % | 16.8 % | 6.5 % | 3.8 % | 1.2 % | 0.5 % | 0.1 % |
| `anisometry` | 80.0 % | 31.9 % | 9.2 % | 5.4 % | 2.3 % | 0.6 % | 0.2 % |
| `bulkiness` | 14.5 % | 4.9 % | 1.5 % | 0.4 % | 0.1 % | 0.0 % | 0.0 % |
| `struct_factor` | 107.9 % | 62.1 % | 17.1 % | 11.1 % | 4.7 % | 1.1 % | 0.5 % |
| `outer_radius` | 19.1 % | 14.6 % | 4.9 % | 4.1 % | 2.8 % | 1.4 % | 0.8 % |
| `inner_radius` | 50.0 % | 39.1 % | 30.6 % | 12.5 % | 5.1 % | 4.2 % | 1.8 % |
| `feret_max` | 25.0 % | 17.9 % | 8.2 % | 6.4 % | 4.1 % | 2.0 % | 1.1 % |
| `feret_min` | 41.4 % | 34.2 % | 22.0 % | 14.9 % | 8.4 % | 4.0 % | 2.1 % |
| `max_diameter` | 44.1 % | 31.3 % | 14.6 % | 9.0 % | 3.1 % | 1.6 % | 0.7 % |
| `orientation_deg` | 26.5 deg | 10.8 deg | 5.4 deg | 2.1 deg | 1.0 deg | 0.2 deg | 0.1 deg |
| `moments_phi1` | 32.6 % | 19.9 % | 5.5 % | 3.4 % | 1.4 % | 0.3 % | 0.1 % |
| `moments_psi1` | 26.9 % | 9.6 % | 2.9 % | 0.8 % | 0.2 % | 0.0 % | 0.0 % |

### Rectangle d x d/2, turned

| item | d = 4 | d = 6 | d = 10 | d = 16 | d = 30 | d = 60 | d = 120 |
|---|---|---|---|---|---|---|---|
| `area` | 25.0 % | 27.8 % | 6.0 % | 7.8 % | 1.8 % | 0.8 % | 0.1 % |
| `perimeter` | 23.7 % | 16.3 % | 10.0 % | 7.5 % | 6.4 % | 5.4 % | 5.3 % |
| `circularity` | no value | 29.9 % | 20.9 % | 16.9 % | 14.2 % | 11.7 % | 11.5 % |
| `solidity` | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % |
| `rectangularity` | no value | 12.4 % | 6.4 % | 4.1 % | 1.6 % | 0.8 % | 0.1 % |
| `rect_fill` | 47.5 % | 37.6 % | 28.8 % | 20.5 % | 12.2 % | 6.6 % | 3.4 % |
| `circularity_farthest` | no value | 60.7 % | 28.9 % | 16.8 % | 8.6 % | 4.6 % | 2.4 % |
| `rect_length` | 26.5 % | 20.2 % | 13.7 % | 8.3 % | 4.6 % | 2.4 % | 1.2 % |
| `rect_width` | 56.5 % | 66.7 % | 27.3 % | 17.5 % | 9.2 % | 4.7 % | 2.3 % |
| `rect_angle_deg` | no value | 35.1 deg | 10.3 deg | 5.3 deg | 3.4 deg | 0.6 deg | 0.5 deg |
| `orientation_deg` | 20.2 deg | 15.2 deg | 4.3 deg | 4.9 deg | 1.4 deg | 0.7 deg | 0.2 deg |
| `feret_max` | 14.0 % | 16.4 % | 9.2 % | 4.4 % | 3.3 % | 1.4 % | 0.8 % |
| `feret_min` | 56.5 % | 41.4 % | 26.5 % | 17.3 % | 9.2 % | 4.6 % | 2.3 % |
| `outer_radius` | 14.4 % | 10.4 % | 7.7 % | 3.2 % | 2.1 % | 1.0 % | 0.7 % |
| `inner_radius` | 50.0 % | 39.1 % | 6.9 % | 12.5 % | 5.1 % | 4.2 % | 1.7 % |
| `elongation` | 40.5 % | 21.0 % | 5.2 % | 5.1 % | 1.0 % | 1.0 % | 0.3 % |
| `anisometry` | 80.0 % | 19.1 % | 3.9 % | 4.5 % | 0.8 % | 1.1 % | 0.3 % |
| `bulkiness` | 18.4 % | 7.0 % | 2.6 % | 1.5 % | 0.5 % | 0.1 % | 0.0 % |
| `thickness_max` | 51.2 % | 41.4 % | 19.3 % | 12.8 % | 7.5 % | 3.9 % | 1.7 % |
| `moments_psi1` | 33.3 % | 13.6 % | 5.3 % | 3.0 % | 1.0 % | 0.3 % | 0.1 % |

### Ring d, hole d/2

| item | d = 6 | d = 10 | d = 16 | d = 30 | d = 60 | d = 120 |
|---|---|---|---|---|---|---|
| `area` | 32.0 % | 8.3 % | 3.5 % | 1.3 % | 0.4 % | 0.2 % |
| `perimeter` | 8.4 % | 2.2 % | 3.5 % | 0.5 % | 1.1 % | 0.1 % |
| `contlength` | 16.9 % | 6.7 % | 3.3 % | 3.2 % | 4.1 % | 4.8 % |
| `solidity` | 16.7 % | 4.0 % | 2.0 % | 0.8 % | 0.2 % | 0.1 % |
| `circularity_farthest` | 33.3 % | 7.9 % | 5.9 % | 2.2 % | 0.5 % | 0.2 % |
| `holes` | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| `area_holes` | 43.4 % | 8.3 % | 6.5 % | 2.1 % | 0.8 % | 0.4 % |
| `euler_number` | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| `inner_radius` | 33.3 % | 26.9 % | 13.2 % | 3.4 % | 0.0 % | 1.8 % |
| `outer_radius` | 14.3 % | 9.3 % | 6.1 % | 3.3 % | 1.7 % | 0.8 % |
| `bulkiness` | 24.0 % | 7.0 % | 3.1 % | 1.2 % | 0.4 % | 0.1 % |

### L-shape d

| item | d = 4 | d = 6 | d = 10 | d = 16 | d = 30 | d = 60 | d = 120 |
|---|---|---|---|---|---|---|---|
| `area` | 16.7 % | 18.5 % | 4.0 % | 3.1 % | 0.7 % | 0.3 % | 0.1 % |
| `perimeter` | 21.1 % | 14.5 % | 9.6 % | 7.8 % | 6.6 % | 5.6 % | 5.2 % |
| `solidity` | 16.7 % | 13.1 % | 10.8 % | 5.6 % | 2.8 % | 1.5 % | 0.8 % |
| `holes` | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| `feret_max` | 13.2 % | 10.2 % | 5.7 % | 6.3 % | 2.0 % | 1.3 % | 0.6 % |

### Ball, diameter d

| item | d = 3 | d = 5 | d = 8 | d = 12 | d = 20 | d = 40 |
|---|---|---|---|---|---|---|
| `volume` | 43.4 % | 10.0 % | 5.3 % | 1.8 % | 0.8 % | 0.1 % |
| `surface_area_crofton` | 41.7 % | 6.7 % | 5.6 % | 1.7 % | 0.9 % | 0.3 % |
| `sphericity_crofton` | no value | 3.9 % | 2.2 % | 0.9 % | 0.8 % | 0.2 % |
| `axis1` | 29.1 % | 10.1 % | 4.4 % | 2.2 % | 1.2 % | 0.2 % |
| `axis2` | 17.6 % | 8.0 % | 3.5 % | 1.3 % | 0.4 % | 0.1 % |
| `axis3` | 20.7 % | 8.3 % | 2.4 % | 2.1 % | 0.4 % | 0.2 % |
| `equivalent_diameter` | 17.3 % | 3.2 % | 1.8 % | 0.6 % | 0.3 % | 0.0 % |
| `isotropy` | 66.7 % | 32.3 % | 12.4 % | 8.4 % | 3.1 % | 0.6 % |

### Ellipsoid d x 2d/3 x d/2

| item | d = 5 | d = 8 | d = 12 | d = 20 | d = 40 |
|---|---|---|---|---|---|
| `volume` | 14.6 % | 7.1 % | 2.8 % | 1.2 % | 0.3 % |
| `surface_area_crofton` | 15.3 % | 9.2 % | 3.4 % | 1.5 % | 0.5 % |
| `sphericity_crofton` | no value | 6.1 % | 2.3 % | 1.1 % | 0.4 % |
| `axis1` | 11.1 % | 6.2 % | 2.2 % | 1.5 % | 0.2 % |
| `axis2` | 18.0 % | 7.8 % | 3.7 % | 1.4 % | 0.2 % |
| `axis3` | 23.7 % | 11.0 % | 5.3 % | 1.5 % | 0.4 % |
| `elongation` | 13.6 % | 8.5 % | 3.8 % | 1.4 % | 0.2 % |
| `linearity` | 25.3 % | 15.5 % | 6.5 % | 2.1 % | 0.3 % |
| `planarity` | 88.1 % | 29.2 % | 18.8 % | 5.6 % | 1.6 % |
| `isotropy` | 51.3 % | 28.1 % | 10.1 % | 4.2 % | 0.8 % |

### Box d x d/2 x d/2, turned

| item | d = 5 | d = 8 | d = 12 | d = 20 | d = 40 |
|---|---|---|---|---|---|
| `volume` | 13.6 % | 7.8 % | 2.8 % | 0.5 % | 0.8 % |
| `surface_area_crofton` | 27.7 % | 19.3 % | 10.9 % | 9.2 % | 5.0 % |
| `sphericity_crofton` | 27.5 % | 20.2 % | 11.4 % | 9.9 % | 5.3 % |
| `elongation` | 12.9 % | 5.6 % | 3.1 % | 1.6 % | 1.1 % |
| `axis1` | 9.5 % | 6.2 % | 2.6 % | 0.4 % | 0.2 % |
| `axis2` | 18.8 % | 7.3 % | 4.1 % | 2.0 % | 1.2 % |
| `axis3` | 10.8 % | 4.3 % | 2.0 % | 1.0 % | 0.3 % |

## How fast

One run on one Windows PC (`python tools/bench_object_table.py` repeats it; expect other numbers elsewhere). scikit-image's column asks `regionprops_table` for ten
properties and ours for the same ten; OpenCV's `connectedComponentsWithStats` also finds the regions in that time and is faster for area, box and centre.

| regions | picture | OpenCV: area, box, centre (labels it too) | ours: the same | scikit-image: 10 properties | ours: the same |
|---|---|---|---|---|---|
| 101 | 130 x 130 | 0.0001 s | 0.0018 s | 0.09 s | 0.004 s |
| 10226 | 1300 x 1300 | 0.0094 s | 0.0203 s | 7.63 s | 0.100 s |
| 102105 | 4110 x 4110 | 0.0985 s | 0.2860 s | 94.69 s | 0.969 s |

| items | 10226 grains | 1,000,000 single pixels |
|---|---|---|
| `area` `row` `col` `row_min` `row_max` `col_min` `col_max` `width` `height` `ratio` `extent` `touches_border` `equiv_diameter` | 0.019 s | 0.29 s |
| `perimeter` `circularity` | 0.030 s | 0.28 s |
| `contlength` `compactness` | 0.050 s | 0.30 s |
| `holes` `area_holes` `connect_num` `euler_number` | 0.038 s | 0.25 s |
| `major` `minor` `elongation` `orientation_deg` `eccentricity` `ra` `rb` `phi` `anisometry` `bulkiness` `struct_factor` | 0.025 s | 0.35 s |
| `solidity` `convexity` `circularity_farthest` `max_diameter` `feret_max` `orientation` `direction_deg` | 0.067 s | 0.45 s |
| `feret_min` `rect_length` `rect_width` `rect_angle_deg` `rect_row` `rect_col` `rect_fill` `rect2_len1` `rect2_len2` `rect2_phi` | 0.069 s | 0.46 s |
| `outer_radius` `outer_row` `outer_col` | 0.056 s | 0.23 s |
| `dist_mean` `dist_deviation` `roundness` `num_sides` | 0.052 s | 0.28 s |
| `inner_radius` `inner_row` `inner_col` | 0.074 s | 0.56 s |
| `rectangularity` | 0.094 s | 0.61 s |
| `inner_width` `inner_height` | 1.718 s | 0.19 s |
| `thickness_mean` `thickness_max` | 3.004 s | 2.05 s |
| `moments_m11` `moments_m20` `moments_m02` `moments_ia` `moments_ib` `moments_m21` `moments_m12` `moments_m03` `moments_m30` `moments_m11_invar` `moments_m20_invar` `moments_m02_invar` `moments_m21_invar` `moments_m12_invar` `moments_m03_invar` `moments_m30_invar` `moments_phi1` `moments_phi2` `moments_i1` `moments_i2` `moments_i3` `moments_i4` `moments_psi1` `moments_psi2` `moments_psi3` `moments_psi4` `hu1` `hu2` `hu3` `hu4` `hu5` `hu6` `hu7` | 0.028 s | 0.51 s |
| `mean_gray` `deviation_gray` `min_gray` `max_gray` `sum_gray` | 0.025 s | 0.20 s |
| `contrast_gray` | 0.310 s | 2.80 s |
| `p05_gray` `p25_gray` `median_gray` `p75_gray` `p95_gray` | 0.076 s | 0.35 s |
| `entropy_gray` `anisotropy_gray` | 0.049 s | 0.26 s |
| `fuzzy_entropy` `fuzzy_perimeter` | 0.061 s | 0.25 s |
| `row_gray` `col_gray` `ra_gray` `rb_gray` `phi_gray` `alpha_gray` `beta_gray` `plane_deviation` `moments_row_gray` `moments_col_gray` | 0.045 s | 0.33 s |
| `texture_energy` `texture_contrast` `texture_correlation` `texture_homogeneity` | 0.112 s | 0.40 s |
| `mean_r` `mean_g` `mean_b` `deviation_r` `deviation_g` `deviation_b` | 0.037 s | 0.23 s |
| `hue` `saturation` `hue_spread` | 0.051 s | 0.24 s |
| `pattern_distance_center` `pattern_overlap` `pattern_overlap_share` | 0.032 s | 0.41 s |
| `pattern_distance` `pattern_distance_max` | 0.122 s | 0.68 s |
| `pattern_fits` `pattern_covers` | 0.427 s | 2.27 s |

- 1,000,000 single pixels, basic: 0.22 s, extra memory 7.1 x the label image
- 1,000,000 single pixels, basic and shape: 1.80 s, extra memory 27.7 x the label image
- 1,000,000 single pixels, basic, sorted by row: 0.25 s, extra memory 8.1 x the label image
- 1,000,000 single pixels, select area and place: 0.45 s, extra memory 9.2 x the label image
- 1,000,000 single pixels, select by roundness (no value in any): 0.24 s, extra memory 5.9 x the label image

The extra memory contains the answer. For basic and shape the 49 columns alone are 24.6 times this picture (four pixels per region, eight bytes per value);
the work itself adds about three. Ask for fewer items, or use `object_select`, when memory is short.

`inner_width`, `inner_height`, `thickness_*`, `pattern_fits` and `pattern_covers` go region by region and are only computed when named; when that will take
more than ten seconds a warning says so.
