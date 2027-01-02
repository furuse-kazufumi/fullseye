//! C interface of `fullseye_kernels`. No Python is involved.
//!
//! `include/fullseye_kernels.h` is generated from this file by `tools/gen_kernels_header.py`:
//! the constants `FSK_*`, and every `extern "C"` function with its comment.
//!
//! This crate is the only place of the kernels with `unsafe`. It turns pointers and sizes
//! into slices; no panic leaves it.

use std::ffi::{c_char, CStr};
use std::panic::{catch_unwind, AssertUnwindSafe};

use fullseye_kernels::{
    camera, cloud, edges, flight, lists, pictures, raster, regions, shown, Error,
};

/// The function did its work.
pub const FSK_OK: i32 = 0;
/// A pointer that is needed is null. Nothing was written.
pub const FSK_E_NULL: i32 = -1;
/// A size is negative or too large. Nothing was written.
pub const FSK_E_SIZE: i32 = -2;
/// An index is out of range. Nothing was written.
pub const FSK_E_INDEX: i32 = -3;
/// A division by zero, or a result that is not finite. The output is unspecified.
pub const FSK_E_NUMBER: i32 = -4;
/// An error inside the library. The output is unspecified.
pub const FSK_E_PANIC: i32 = -8;

fn finish(work: impl FnOnce() -> Result<(), i32>) -> i32 {
    match catch_unwind(AssertUnwindSafe(work)) {
        Ok(Ok(())) => FSK_OK,
        Ok(Err(code)) => code,
        Err(payload) => {
            std::mem::forget(payload); // dropping it could panic again
            FSK_E_PANIC
        }
    }
}

fn code(error: Error) -> i32 {
    match error {
        Error::Length => FSK_E_SIZE,
        Error::Index => FSK_E_INDEX,
        Error::Number => FSK_E_NUMBER,
        Error::Stopped => FSK_E_PANIC, // no function here asks to stop
    }
}

/// Elements of a buffer from its sides, if the bytes fit into the address space.
fn size(sides: &[i64]) -> Result<usize, i32> {
    let mut n = 1usize;
    for &side in sides {
        n = usize::try_from(side)
            .ok()
            .and_then(|s| n.checked_mul(s))
            .ok_or(FSK_E_SIZE)?;
    }
    if n > isize::MAX as usize / 8 {
        return Err(FSK_E_SIZE);
    }
    Ok(n)
}

/// # Safety
/// `p` is null or valid for reading `n` values that nobody changes meanwhile.
unsafe fn input<'a, T>(p: *const T, n: usize) -> Result<&'a [T], i32> {
    if n == 0 {
        return Ok(&[]);
    }
    if p.is_null() {
        return Err(FSK_E_NULL);
    }
    Ok(unsafe { std::slice::from_raw_parts(p, n) })
}

/// # Safety
/// `p` is null or valid for reading and writing `n` values that nobody else uses meanwhile.
unsafe fn output<'a, T>(p: *mut T, n: usize) -> Result<&'a mut [T], i32> {
    if n == 0 {
        return Ok(&mut []);
    }
    if p.is_null() {
        return Err(FSK_E_NULL);
    }
    Ok(unsafe { std::slice::from_raw_parts_mut(p, n) })
}

/// Draws triangles into a depth picture, the nearest one wins; on equal depth the first one stays.
///
/// `faces`: 3 vertex indices per triangle. `u`, `v`: column and row of every vertex in pixels,
/// pixel centres at whole numbers. `depth`: distance in front of the camera. `face_normals`: 3 values
/// per triangle. The pictures are row by row, `width * height` pixels: `zbuf` (start it with the
/// largest depth or infinity), `silhouette` (set to 1 where drawn), `normals` (3 values per pixel).
/// `face` (index of the triangle) and `bary` (3 vertex weights per pixel) go together or are both NULL.
/// Providing just one of these outputs returns `FSK_E_NULL`. / 片方だけ指定すると `FSK_E_NULL`。
///
/// # Safety
/// Every pointer is null or valid for the stated number of values, and the outputs overlap nothing.
#[no_mangle]
pub unsafe extern "C" fn fsk_raster_mesh(
    faces: *const i64,
    n_faces: i64,
    u: *const f64,
    v: *const f64,
    depth: *const f64,
    n_vertices: i64,
    face_normals: *const f64,
    width: i64,
    height: i64,
    zbuf: *mut f64,
    silhouette: *mut f64,
    normals: *mut f64,
    face: *mut i64,
    bary: *mut f64,
) -> i32 {
    finish(|| {
        let (corners, vertices) = (size(&[n_faces, 3])?, size(&[n_vertices])?);
        let (pixels, values) = (size(&[width, height])?, size(&[width, height, 3])?);
        if face.is_null() != bary.is_null() {
            return Err(FSK_E_NULL);
        }
        // SAFETY: the sizes are those that the caller promises.
        unsafe {
            let mesh = raster::Mesh {
                faces: input(faces, corners)?,
                u: input(u, vertices)?,
                v: input(v, vertices)?,
                depth: input(depth, vertices)?,
                normals: input(face_normals, corners)?,
            };
            let attributes = if face.is_null() {
                None
            } else {
                Some((output(face, pixels)?, output(bary, values)?))
            };
            let mut target = raster::Target {
                width: width as usize,
                height: height as usize,
                depth: output(zbuf, pixels)?,
                silhouette: output(silhouette, pixels)?,
                normals: output(normals, values)?,
                attributes,
            };
            raster::rasterise(&mesh, &mut target, &mut || true).map_err(code)
        }
    })
}

/// Flight of a ball with gravity, drag and the force of its spin, in steps of `h` seconds.
///
/// `ball`: ten numbers: radius (m), mass (kg), cross-section (m^2), density of the air (kg/m^3), gravity
/// (m/s^2, along -z), drag coefficient (negative: the curve of a smooth sphere), lift coefficient
/// (negative: from the ratio of spin to speed), and a constant acceleration in x, y, z.
/// `spin_decay`: the spin falls as exp(-spin_decay * t). `state`: position, velocity and spin, nine numbers;
/// it holds the last state afterwards. `p`, `v`, `w`: the start and every step, 3 * (steps + 1) values each;
/// all three may be NULL when only the last state is wanted, `w` alone too.
/// Providing just one of `p` and `v`, or providing only `w`, returns `FSK_E_NULL`.
/// `p` と `v` の片方だけ、または `w` だけを指定すると `FSK_E_NULL`。
///
/// # Safety
/// Every pointer is null or valid for the stated number of values, and the outputs overlap nothing.
#[no_mangle]
pub unsafe extern "C" fn fsk_ball_flight(
    ball: *const f64,
    spin_decay: f64,
    h: f64,
    steps: i64,
    state: *mut f64,
    p: *mut f64,
    v: *mut f64,
    w: *mut f64,
) -> i32 {
    finish(|| {
        let count = usize::try_from(steps).map_err(|_| FSK_E_SIZE)?;
        let values = size(&[steps.checked_add(1).ok_or(FSK_E_SIZE)?, 3])?;
        if p.is_null() != v.is_null() || (p.is_null() && !w.is_null()) {
            return Err(FSK_E_NULL);
        }
        // SAFETY: the sizes are those that the caller promises.
        let (b, state, path) = unsafe {
            let path = if p.is_null() {
                None
            } else {
                let w = if w.is_null() {
                    None
                } else {
                    Some(output(w, values)?)
                };
                Some(flight::Path {
                    p: output(p, values)?,
                    v: output(v, values)?,
                    w,
                })
            };
            (input(ball, 10)?, output(state, 9)?, path)
        };
        let thrust = [b[7], b[8], b[9]];
        let ball = flight::Ball {
            radius: b[0],
            mass: b[1],
            area: b[2],
            rho: b[3],
            g: b[4],
            drag: (b[5] >= 0.0).then_some(b[5]),
            lift: (b[6] >= 0.0).then_some(b[6]),
            lift_scale: None,
            spin_keep: (spin_decay > 0.0).then(|| (-spin_decay * h).exp()),
            thrust: (thrust != [0.0; 3]).then_some(thrust),
        };
        let mut end = [0.0; 9];
        end.copy_from_slice(state);
        flight::fly(&ball, &mut end, h, count, path, &mut || true).map_err(code)?;
        state.copy_from_slice(&end);
        Ok(())
    })
}

/// Pixels `uv` (2 * n) of n points (x, y, z each) in the camera frame.
///
/// `intrinsics`: fx, fy, cx, cy, skew. `distortion`: k1, k2, p1, p2, k3. The derivatives, row u before
/// row v for every point, may all three be NULL: `by_intrinsics` (10 * n), `by_distortion` (10 * n) and
/// `by_point` (6 * n).
/// When `n` is positive, a partial set of derivative outputs returns `FSK_E_NULL`.
/// `n` が正のとき、微分出力を一部だけ指定すると `FSK_E_NULL`。
///
/// # Safety
/// Every pointer is null or valid for the stated number of values, and the outputs overlap nothing.
#[no_mangle]
pub unsafe extern "C" fn fsk_project_points(
    intrinsics: *const f64,
    distortion: *const f64,
    n: i64,
    points: *const f64,
    uv: *mut f64,
    by_intrinsics: *mut f64,
    by_distortion: *mut f64,
    by_point: *mut f64,
) -> i32 {
    finish(|| {
        let without = by_intrinsics.is_null() && by_distortion.is_null() && by_point.is_null();
        // SAFETY: the sizes are those that the caller promises.
        let (camera, points, uv, jacobians) = unsafe {
            let jacobians = if without {
                None
            } else {
                Some(camera::Jacobians {
                    intrinsics: output(by_intrinsics, size(&[n, 10])?)?,
                    distortion: output(by_distortion, size(&[n, 10])?)?,
                    point: output(by_point, size(&[n, 6])?)?,
                    intrinsic_count: 5,
                })
            };
            let camera = camera_from(intrinsics, distortion)?;
            (
                camera,
                input(points, size(&[n, 3])?)?,
                output(uv, size(&[n, 2])?)?,
                jacobians,
            )
        };
        camera::project(&camera, points, uv, jacobians).map_err(code)
    })
}

/// # Safety
/// Both pointers are null or valid for five values.
unsafe fn camera_from(
    intrinsics: *const f64,
    distortion: *const f64,
) -> Result<camera::Camera, i32> {
    let (mut i, mut d) = ([0.0; 5], [0.0; 5]);
    // SAFETY: the caller promises five values.
    unsafe {
        i.copy_from_slice(input(intrinsics, 5)?);
        d.copy_from_slice(input(distortion, 5)?);
    }
    Ok(camera::Camera {
        intrinsics: i,
        distortion: d,
    })
}

/// Removes the lens distortion (k1, k2, p1, p2, k3) from n normalised positions by fixed-point steps.
///
/// # Safety
/// Every pointer is null or valid for n values (`distortion`: 5), and the outputs overlap nothing.
#[no_mangle]
pub unsafe extern "C" fn fsk_undistort_points(
    distortion: *const f64,
    iterations: i64,
    n: i64,
    xd: *const f64,
    yd: *const f64,
    x: *mut f64,
    y: *mut f64,
) -> i32 {
    finish(|| {
        let count = size(&[n])?;
        let steps = usize::try_from(iterations).map_err(|_| FSK_E_SIZE)?;
        // SAFETY: the sizes are those that the caller promises.
        let (d, from, to) = unsafe {
            let from = (input(xd, count)?, input(yd, count)?);
            (
                input(distortion, 5)?,
                from,
                (output(x, count)?, output(y, count)?),
            )
        };
        let mut lens = [0.0; 5];
        lens.copy_from_slice(d);
        camera::undistort(&lens, steps, from, to, &mut || true).map_err(code)
    })
}

/// Writes the rows of the regions, if there is room, and always their number.
///
/// # Safety
/// `integers` and `reals` are null or valid for `capacity` rows of 9 and 10 values, `found` for one value.
unsafe fn give(
    shapes: &[regions::Shape],
    capacity: i64,
    integers: *mut i64,
    reals: *mut f64,
    found: *mut i64,
) -> Result<(), i32> {
    // SAFETY: the sizes are those that the caller promises.
    let (count, integers, reals) = unsafe {
        let whole = output(integers, size(&[capacity, regions::INTEGERS as i64])?)?;
        (
            output(found, 1)?,
            whole,
            output(reals, size(&[capacity, regions::REALS as i64])?)?,
        )
    };
    count[0] = shapes.len() as i64;
    if integers.len() / regions::INTEGERS < shapes.len() {
        return Err(FSK_E_SIZE);
    }
    for (shape, row) in shapes
        .iter()
        .zip(integers.chunks_exact_mut(regions::INTEGERS))
    {
        row.copy_from_slice(&shape.integers());
    }
    for (shape, row) in shapes.iter().zip(reals.chunks_exact_mut(regions::REALS)) {
        row.copy_from_slice(&shape.reals());
    }
    Ok(())
}

/// Measures the regions of a label image (height * width, 0 = background, no label above 4 * height * width).
///
/// One row for each label that is there, in rising order. `integers`, 9 a row: label, first row, first column, end row,
/// end column (behind the last), area, holes, parts, pixels of the convex hull. `reals`, 10 a row: mean row, mean column,
/// second moments per pixel of the columns, of the rows and mixed, perimeter (Crofton), long axis, short axis, angle of the
/// long axis (radians, from the columns towards the rows), eccentricity. `capacity`: rows that both have room for.
/// `found`: number of regions; when it is above `capacity` the result is FSK_E_SIZE and nothing else is written.
///
/// # Safety
/// Every pointer is null or valid for the stated number of values, and the outputs overlap nothing.
#[no_mangle]
pub unsafe extern "C" fn fsk_label_shapes(
    labels: *const i32,
    height: i64,
    width: i64,
    capacity: i64,
    integers: *mut i64,
    reals: *mut f64,
    found: *mut i64,
) -> i32 {
    finish(|| {
        // SAFETY: the sizes are those that the caller promises.
        let labels = unsafe { input(labels, size(&[height, width])?)? };
        let highest = labels.iter().copied().max().unwrap_or(0).max(0) as usize;
        let sides = (height as usize, width as usize);
        let shapes = regions::measure_labels(labels, sides.0, sides.1, highest, None, &mut || true)
            .map_err(code)?;
        // SAFETY: as above.
        unsafe { give(&shapes, capacity, integers, reals, found) }
    })
}

/// As fsk_label_shapes for `count` runs: run i covers the columns `start[i]` to `end[i] - 1` of row `row[i]` and belongs to
/// region `region[i]`. Sorted by region, row and start; runs of a row do not touch. Regions may overlap each other.
///
/// # Safety
/// Every pointer is null or valid for the stated number of values, and the outputs overlap nothing.
#[no_mangle]
pub unsafe extern "C" fn fsk_run_shapes(
    count: i64,
    region: *const i64,
    row: *const i64,
    start: *const i64,
    end: *const i64,
    height: i64,
    width: i64,
    capacity: i64,
    integers: *mut i64,
    reals: *mut f64,
    found: *mut i64,
) -> i32 {
    finish(|| {
        let n = size(&[count])?;
        let sides = (size(&[height])?, size(&[width])?);
        // SAFETY: the sizes are those that the caller promises.
        let runs = unsafe {
            regions::Runs {
                region: input(region, n)?,
                row: input(row, n)?,
                start: input(start, n)?,
                end: input(end, n)?,
            }
        };
        let shapes = regions::measure_runs(&runs, sides.0, sides.1, &mut || true).map_err(code)?;
        // SAFETY: as above.
        unsafe { give(&shapes, capacity, integers, reals, found) }
    })
}

/// The strongest edge on each of `count` lines across a contour in a picture of height * width values.
///
/// `lines`, 4 a line: row and column of its centre, and its direction (row, column; length 1). Samples lie at -half..half
/// pixels. `weights`: smoothing along the line, symmetric, an odd number of them; `weight_count` 0 for none.
/// `out`, 3 a line: row, column and grey difference of the edge; not-a-number where there is none.
///
/// # Safety
/// Every pointer is null or valid for the stated number of values, and the output overlaps nothing.
#[no_mangle]
pub unsafe extern "C" fn fsk_line_edges(
    image: *const f64,
    height: i64,
    width: i64,
    count: i64,
    lines: *const f64,
    half: i64,
    weight_count: i64,
    weights: *const f64,
    out: *mut f64,
) -> i32 {
    finish(|| {
        // SAFETY: the sizes are those that the caller promises.
        let (image, lines, weights, out) = unsafe {
            let image = input(image, size(&[height, width])?)?;
            let weights = input(weights, size(&[weight_count])?)?;
            (
                image,
                input(lines, size(&[count, 4])?)?,
                weights,
                output(out, size(&[count, 3])?)?,
            )
        };
        let search = edges::Search {
            half: size(&[half])?,
            weights,
        };
        let sides = (size(&[height])?, size(&[width])?);
        edges::find(image, sides, lines, &search, out, &mut || true).map_err(code)
    })
}

/// Stretches the values low..high to the bytes 0..255 (half to even); not-a-number and infinite give 0.
///
/// # Safety
/// Both pointers are null or valid for n values, and do not overlap.
#[no_mangle]
pub unsafe extern "C" fn fsk_stretch_f32(
    values: *const f32,
    n: i64,
    low: f64,
    high: f64,
    out: *mut u8,
) -> i32 {
    finish(|| {
        // SAFETY: the sizes are those that the caller promises.
        let (values, out) = unsafe { (input(values, size(&[n])?)?, output(out, size(&[n])?)?) };
        shown::stretch(values, low, high, out).map_err(code)
    })
}

/// As fsk_stretch_f32 for double values.
///
/// # Safety
/// Both pointers are null or valid for n values, and do not overlap.
#[no_mangle]
pub unsafe extern "C" fn fsk_stretch_f64(
    values: *const f64,
    n: i64,
    low: f64,
    high: f64,
    out: *mut u8,
) -> i32 {
    finish(|| {
        // SAFETY: the sizes are those that the caller promises.
        let (values, out) = unsafe { (input(values, size(&[n])?)?, output(out, size(&[n])?)?) };
        shown::stretch(values, low, high, out).map_err(code)
    })
}

/// Red, green and blue (3 * n bytes) for n labels: 0 and below take the first of the `colours` (3 bytes each), the
/// others go round the rest.
///
/// # Safety
/// Every pointer is null or valid for the stated number of values, and the output overlaps nothing.
#[no_mangle]
pub unsafe extern "C" fn fsk_paint_labels(
    labels: *const i32,
    n: i64,
    colours: *const u8,
    colour_count: i64,
    out: *mut u8,
) -> i32 {
    finish(|| {
        // SAFETY: the sizes are those that the caller promises.
        let (labels, colours, out) = unsafe {
            let colours = input(colours, size(&[colour_count, 3])?)?;
            (
                input(labels, size(&[n])?)?,
                colours,
                output(out, size(&[n, 3])?)?,
            )
        };
        let table: Vec<[u8; 3]> = colours
            .chunks_exact(3)
            .map(|c| [c[0], c[1], c[2]])
            .collect();
        shown::paint_labels(labels, &table, out).map_err(code)
    })
}

/// The picture kernel `name`: heat_flow (settings: steps), tv_structure (weight, steps), mean_curvature (steps),
/// tv_flow (steps, fidelity), reaction_diffusion (feed, kill), gray_scott (feed, kill, steps), curvature_flow
/// (steps, time step), perona_malik (steps, edge sensitivity), persistence (threshold, 1 for eight neighbours; the
/// second picture lists the pixels from bright to dark), merge_moments (window, axis; four pictures in and out),
/// gauss_blur (parity, then the weights). FSK_E_INDEX for an unknown name.
///
/// # Safety
/// `name` is null or ends with a zero byte. The other pointers are null or valid for the height * width values of each
/// picture and for `setting_count` settings; `out` does not overlap the others.
#[no_mangle]
pub unsafe extern "C" fn fsk_picture(
    name: *const c_char,
    values: *const f64,
    height: i64,
    width: i64,
    settings: *const f64,
    setting_count: i64,
    out: *mut f64,
) -> i32 {
    finish(|| {
        if name.is_null() {
            return Err(FSK_E_INDEX);
        }
        // SAFETY: not null, and the caller promises the zero byte at the end.
        let name = unsafe { CStr::from_ptr(name) }
            .to_str()
            .map_err(|_| FSK_E_INDEX)?;
        let (planes_in, planes_out) = pictures::planes(name).ok_or(FSK_E_INDEX)?;
        // SAFETY: the sizes are those that the caller promises.
        let (values, settings, out) = unsafe {
            (
                input(values, size(&[planes_in as i64, height, width])?)?,
                input(settings, size(&[setting_count])?)?,
                output(out, size(&[planes_out as i64, height, width])?)?,
            )
        };
        pictures::run(
            name,
            values,
            (height as usize, width as usize),
            settings,
            out,
        )
        .map_err(code)
    })
}

/// The mean of the n points (x, y, z) of every occupied cell of a grid that starts at `origin` (3 values) with cells
/// of `side`, in the order of the cell numbers. `out` has room for n points; `count` gets the number of cells.
///
/// # Safety
/// The pointers are null or valid for the sizes above, and `out` and `count` do not overlap the others.
#[no_mangle]
pub unsafe extern "C" fn fsk_thin_points(
    points: *const f64,
    n: i64,
    origin: *const f64,
    side: f64,
    out: *mut f64,
    count: *mut i64,
) -> i32 {
    finish(|| {
        // SAFETY: the sizes are those that the caller promises.
        let (points, origin, out, count) = unsafe {
            (
                input(points, size(&[n, 3])?)?,
                input(origin, 3)?,
                output(out, size(&[n, 3])?)?,
                output(count, 1)?,
            )
        };
        let origin = [origin[0], origin[1], origin[2]];
        count[0] = cloud::thin(points, origin, side, out).map_err(code)? as i64;
        Ok(())
    })
}

/// The list kernel `name`; `lists` points to `list_count` lists of `sizes` values. profile_minima (values),
/// polyline_crosses (points), spline_basis (places, knots; degree), co_occurrence (grey values, row offsets, column offsets;
/// height, width, levels, symmetric, normed), splat (rows, columns, weights; height, width), piv_outliers (flow;
/// height, width, threshold, epsilon), grid_query (grid, bounds, points; three sizes, 1 for the nearest cell),
/// best_matches (map; width, least score, distance), line_filter (picture, weights; height, width, axis), ellipse_feet
/// (ellipse, points), polyline_thin (points; tolerance), map_median (map, points; height, width, default),
/// line_profile (picture; height, width, direction, offset, band), text_rows (ink, boxes; height, width), capsules
/// (capsules; samples), otsu (values; bins), lbp_riu2 (picture; height, width, radius), level_set_area (level set;
/// height, width), convex_region (r, u, px, py; height, width, mu, steps), mirror_blur (picture; height, width,
/// sigma), census (picture; height, width, window), path_costs (costs; height, width, depth, paths, two
/// penalties), gradient_peaks (picture; height, width, row, column, scale), finder_marks (picture; height, width),
/// group_marks (marks), mask_borders (mask; height, width), points_inside (points, sizes; row, column), hull (points),
/// near_points (points; k), polyline_distance (points, line), window_scores (picture, template, corners; height, width
/// of both), profile_edges (profile), curve_erode, curve_dilate (mask; height, width), gradient_descriptor (picture;
/// height, width, row, column, angle, scale), point_features (points, normals, numbers; neighbours, bins), patches (picture, points; height, width, side),
/// simplify_line (points; tolerance), directed_lines (rows, columns, angles; height, width, angles, distances),
/// vertex_normals (corners, triangles), upwind_slope (level set, signs; height, width), nurbs_basis (knots, places; degree, control
/// points), flood_down (labels, allowed, heights; height, width), code_penalty (modules; size), equal_parts (labels, mask; height,
/// width), solid_cells (three corners of each triangle, origin; cells along three axes, side, axis),
/// dither (picture; height, width, a), full_rectangle (mask; height, width), rebuild_peaks (start, limit; height, width),
/// grey_classes (picture; height, width, a), thin_plate (sources, weights, affine part, places), unwrap_phase (phase; height, width),
/// shock (picture; height, width, a),
/// symbol (starts and ends of bars or cells and one value, homography, four numbers; height, width, places, width of the cells),
/// polyline (points; height, width), turned_sums (picture, six numbers for each angle; height, width),
/// fill_hole (picture; height, width, row, column, rows, columns, rounds),
/// graph_edges (poses, first, second, measured, weights), along_axis (points, point, direction),
/// histogram (values, borders).
/// What `out` holds is written in `src/lists.rs` of the kernels. FSK_E_INDEX for an unknown name, FSK_E_SIZE when the sizes do
/// not fit together.
///
/// # Safety
/// `name` is null or ends with a zero byte. The other pointers are null or valid for the sizes given; `out` does not
/// overlap the others.
#[no_mangle]
pub unsafe extern "C" fn fsk_lists(
    name: *const c_char,
    lists: *const *const f64,
    sizes: *const i64,
    list_count: i64,
    settings: *const f64,
    setting_count: i64,
    out: *mut f64,
    out_size: i64,
) -> i32 {
    finish(|| {
        if name.is_null() {
            return Err(FSK_E_INDEX);
        }
        // SAFETY: not null, and the caller promises the zero byte at the end; the sizes are those that it promises.
        let (name, pointers, sizes, settings, out) = unsafe {
            (
                CStr::from_ptr(name).to_str().map_err(|_| FSK_E_INDEX)?,
                input(lists, size(&[list_count])?)?,
                input(sizes, size(&[list_count])?)?,
                input(settings, size(&[setting_count])?)?,
                output(out, size(&[out_size])?)?,
            )
        };
        let mut values = Vec::with_capacity(pointers.len());
        for (p, n) in pointers.iter().zip(sizes) {
            // SAFETY: as above.
            values.push(unsafe { input(*p, size(&[*n])?)? });
        }
        lists::run(name, &values, settings, out).map_err(code)
    })
}
