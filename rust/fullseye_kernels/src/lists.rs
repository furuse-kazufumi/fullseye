//! Kernels that take lists of numbers and settings and fill one list: one file each, and one entry in `KERNELS`.
// The kernels keep the shape of the Python loops that they are compared with.
#![allow(
    clippy::eq_op,
    clippy::manual_clamp,
    clippy::manual_memcpy,
    clippy::needless_range_loop,
    clippy::too_many_arguments
)]

mod along_axis;
mod best_matches;
mod capsules;
mod census;
mod co_occurrence;
mod code_penalty;
mod convex_region;
mod curve_dilate;
mod curve_erode;
mod directed_lines;
mod dither;
mod ellipse_feet;
mod equal_parts;
mod fill_hole;
mod finder_marks;
mod flood_down;
mod full_rectangle;
mod gradient_descriptor;
mod gradient_peaks;
mod graph_edges;
mod grey_classes;
mod grid_query;
mod group_marks;
mod histogram;
mod hull;
mod lbp_riu2;
mod level_set_area;
mod line_filter;
mod line_profile;
mod map_median;
mod mask_borders;
mod mirror_blur;
mod near_points;
mod nurbs_basis;
mod otsu;
mod patches;
mod path_costs;
mod piv_outliers;
mod point_features;
mod points_inside;
mod polyline;
mod polyline_crosses;
mod polyline_distance;
mod polyline_thin;
mod profile_edges;
mod profile_minima;
mod rebuild_peaks;
mod shock;
mod simplify_line;
mod solid_cells;
mod splat;
mod spline_basis;
mod symbol;
mod text_rows;
mod thin_plate;
mod turned_sums;
mod unwrap_phase;
mod upwind_slope;
mod vertex_normals;
mod window_scores;

use crate::Error;

/// What a kernel works on.
struct Work<'a> {
    lists: &'a [&'a [f64]],
    settings: &'a [f64],
}

impl Work<'_> {
    /// Setting `i` as a whole number.
    fn count(&self, i: usize) -> Result<usize, Error> {
        let x = self.settings[i];
        if x.fract() == 0.0 && (0.0..=1e9).contains(&x) {
            Ok(x as usize)
        } else {
            Err(Error::Number)
        }
    }

    /// Height and width, the first two settings, of a picture in list `i` that has `values` values.
    fn picture(&self, i: usize, values: usize) -> Result<(usize, usize), Error> {
        let (height, width) = (self.count(0)?, self.count(1)?);
        need(values > 0 && self.lists[i].len() == values)?;
        need(product(&[height, width])? == values)?;
        Ok((height, width))
    }
}

type Kernel = fn(&Work, &mut [f64]) -> Result<(), Error>;

struct Entry {
    name: &'static str,
    /// Numbers of lists and of settings.
    takes: (usize, usize),
    /// Values that are not finite are refused: Python decides about them.
    finite: bool,
    kernel: Kernel,
}

fn need(fits: bool) -> Result<(), Error> {
    if fits {
        Ok(())
    } else {
        Err(Error::Length)
    }
}

fn product(sizes: &[usize]) -> Result<usize, Error> {
    sizes
        .iter()
        .try_fold(1usize, |n, &s| n.checked_mul(s))
        .ok_or(Error::Length)
}

const KERNELS: &[Entry] = &[
    // values; out: their number, then the places (1 + n / 2 values)
    Entry {
        name: "profile_minima",
        takes: (1, 0),
        finite: true,
        kernel: |w, out| {
            need(out.len() == 1 + w.lists[0].len() / 2)?;
            profile_minima::kernel(w.lists[0], out);
            Ok(())
        },
    },
    // points as pairs; out: 1 when two segments that are not neighbours touch
    Entry {
        name: "polyline_crosses",
        takes: (1, 0),
        finite: true,
        kernel: |w, out| {
            need(out.len() == 1 && w.lists[0].len().is_multiple_of(2))?;
            polyline_crosses::kernel(w.lists[0], out);
            Ok(())
        },
    },
    // places, knots; degree; out: one row of basis values for each place
    Entry {
        name: "spline_basis",
        takes: (2, 1),
        finite: true,
        kernel: |w, out| {
            let (u, knots, degree) = (w.lists[0], w.lists[1], w.count(0)?);
            need(knots.len() >= degree + 2)?;
            need(out.len() == product(&[u.len(), knots.len() - 1 - degree])?)?;
            if !knots.windows(2).any(|k| k[0] < k[1]) {
                return Err(Error::Number);
            }
            spline_basis::kernel(u, knots, degree, out);
            Ok(())
        },
    },
    // grey values, row offsets, column offsets; height, width, levels, symmetric, normed
    Entry {
        name: "co_occurrence",
        takes: (3, 5),
        finite: true,
        kernel: |w, out| {
            let (height, width, levels) = (w.count(0)?, w.count(1)?, w.count(2)?);
            need(w.lists[0].len() == product(&[height, width])?)?;
            need(out.len() == product(&[levels, levels, w.lists[1].len()])?)?;
            need(w.lists[1].len() == w.lists[2].len())?;
            if !w
                .lists
                .iter()
                .all(|list| list.iter().all(|x| x.abs() < 9e15))
            {
                return Err(Error::Number);
            }
            let offsets = w.lists[1].iter().zip(w.lists[2]);
            let offsets: Vec<(i64, i64)> = offsets.map(|(r, c)| (*r as i64, *c as i64)).collect();
            let grey: Vec<i64> = w.lists[0].iter().map(|&v| v as i64).collect();
            let (symmetric, normed) = (w.count(3)? != 0, w.count(4)? != 0);
            co_occurrence::kernel(
                &grey, height, width, &offsets, levels, symmetric, normed, out,
            );
            Ok(())
        },
    },
    // rows, columns, weights (one, or one for each point); height, width
    Entry {
        name: "splat",
        takes: (3, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = (w.count(0)?, w.count(1)?);
            let (ys, xs, weight) = (w.lists[0], w.lists[1], w.lists[2]);
            need(ys.len() == xs.len() && (weight.len() == 1 || weight.len() == ys.len()))?;
            need(out.len() == product(&[height, width])?)?;
            splat::kernel(height, width, ys, xs, weight, out);
            Ok(())
        },
    },
    // two pictures of the flow (not finite is allowed); height, width, threshold, epsilon
    Entry {
        name: "piv_outliers",
        takes: (1, 4),
        finite: false,
        kernel: |w, out| {
            let (height, width) = (w.count(0)?, w.count(1)?);
            need(out.len() == product(&[height, width])? && w.lists[0].len() == 2 * out.len())?;
            piv_outliers::kernel(w.lists[0], height, width, w.settings[2], w.settings[3], out);
            Ok(())
        },
    },
    // grid, bounds (low and high of each axis), points; the sizes of the grid, 1 for the nearest cell
    Entry {
        name: "grid_query",
        takes: (3, 4),
        finite: false,
        kernel: |w, out| {
            let sizes = [w.count(0)?, w.count(1)?, w.count(2)?];
            let cells = product(&sizes)?;
            need(cells > 0 && w.lists[0].len() == cells && w.lists[1].len() == 6)?;
            need(w.lists[2].len() == product(&[3, out.len()])?)?;
            let sizes = sizes.map(|s| s as i64);
            let nearest = w.count(3)? != 0;
            grid_query::kernel(w.lists[0], w.lists[1], &sizes, w.lists[2], nearest, out)
        },
    },
    // map of scores; width, least score, distance; out has 1 + 3 * the largest number of matches
    Entry {
        name: "best_matches",
        takes: (1, 3),
        finite: true,
        kernel: |w, out| {
            let (width, distance) = (w.count(0)?, w.count(2)?);
            need(width > 0 && !w.lists[0].is_empty() && w.lists[0].len().is_multiple_of(width))?;
            need(out.len() % 3 == 1)?;
            best_matches::kernel(w.lists[0], width, w.settings[1], distance, out);
            Ok(())
        },
    },
    // picture, weights (an odd number); height, width, axis
    Entry {
        name: "line_filter",
        takes: (2, 3),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, out.len())?;
            need(!w.lists[1].len().is_multiple_of(2))?;
            line_filter::kernel(w.lists[0], height, width, w.lists[1], w.count(2)?, out);
            Ok(())
        },
    },
    // ellipse (5 values), points as pairs; out: a, b, then all u, v, t, fu, fv
    Entry {
        name: "ellipse_feet",
        takes: (2, 0),
        finite: true,
        kernel: |w, out| {
            let n = w.lists[1].len() / 2;
            need(w.lists[0].len() == 5 && w.lists[1].len() == 2 * n && out.len() == 2 + 5 * n)?;
            ellipse_feet::kernel(w.lists[0], w.lists[1], out);
            Ok(())
        },
    },
    // points as pairs; tolerance; out: their number, then the points that stay
    Entry {
        name: "polyline_thin",
        takes: (1, 1),
        finite: true,
        kernel: |w, out| {
            let n = w.lists[0].len();
            need(n > 0 && n.is_multiple_of(2) && out.len() == 1 + n)?;
            polyline_thin::kernel(w.lists[0], w.settings[0], out);
            Ok(())
        },
    },
    // map (not finite is skipped), points as pairs x, y; height, width, the answer without enough values
    Entry {
        name: "map_median",
        takes: (2, 3),
        finite: false,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(w.lists[1].len().is_multiple_of(2) && out.len() == 1)?;
            if !w.lists[1].iter().all(|x| x.is_finite()) {
                return Err(Error::Number);
            }
            map_median::kernel(w.lists[0], height, width, w.lists[1], w.settings[2], out);
            Ok(())
        },
    },
    // picture; height, width, direction, offset, half width of the band; out: 1 or 0 for no line, the number of
    // values, a point and the direction of the line, start, step, then the values
    Entry {
        name: "line_profile",
        takes: (1, 5),
        finite: false,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(out.len() == 10 + height.saturating_add(width))?;
            let s = w.settings;
            line_profile::kernel(w.lists[0], height, width, s[2], s[3], s[4], out);
            // Python has a rule for values that are not finite
            if !out.iter().all(|x| x.is_finite()) {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
    // ink, boxes (first row, first column, last row + 1, last column + 1); height, width; out: top, bottom
    Entry {
        name: "text_rows",
        takes: (2, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(!w.lists[1].is_empty() && w.lists[1].len().is_multiple_of(4) && out.len() == 2)?;
            let boxes: Vec<i64> = w.lists[1].iter().map(|&x| x as i64).collect();
            let (h, wide) = (height as i64, width as i64);
            let inside = |b: &[i64]| {
                b[0] >= 0 && b[0] < b[2] && b[2] <= h && b[1] >= 0 && b[1] < b[3] && b[3] <= wide
            };
            if !boxes.chunks_exact(4).all(inside) {
                return Err(Error::Number);
            }
            text_rows::kernel(w.lists[0], height, width, &boxes, out);
            Ok(())
        },
    },
    // x0, y0, x1, y1, radius of each; samples for each side of a pixel; out: rows, columns, first row, first column,
    // then the covered part of each pixel
    Entry {
        name: "capsules",
        takes: (1, 1),
        finite: true,
        kernel: |w, out| {
            let samples = w.count(0)?;
            need(!w.lists[0].is_empty() && w.lists[0].len().is_multiple_of(5))?;
            if !(1..=64).contains(&samples) || !w.lists[0].iter().all(|x| x.abs() < 1e6) {
                return Err(Error::Number);
            }
            capsules::kernel(w.lists[0], samples, out)
        },
    },
    // values; number of bins
    Entry {
        name: "otsu",
        takes: (1, 1),
        finite: true,
        kernel: |w, out| {
            let bins = w.count(0)?;
            need(!w.lists[0].is_empty() && bins > 0 && out.len() == 1)?;
            otsu::kernel(w.lists[0], bins, out);
            Ok(())
        },
    },
    // picture; height, width, radius
    Entry {
        name: "lbp_riu2",
        takes: (1, 3),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, out.len())?;
            need(height.min(width) >= 2)?;
            lbp_riu2::kernel(w.lists[0], height, width, w.count(2)?, out);
            Ok(())
        },
    },
    // level set function; height, width
    Entry {
        name: "level_set_area",
        takes: (1, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(height.min(width) >= 2 && out.len() == 1)?;
            level_set_area::kernel(w.lists[0], height, width, out);
            Ok(())
        },
    },
    // r, u, px, py; height, width, mu, steps; out: u, px, py
    Entry {
        name: "convex_region",
        takes: (4, 4),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, out.len() / 3)?;
            let l = w.lists;
            need(l.iter().all(|x| x.len() == height * width) && out.len().is_multiple_of(3))?;
            convex_region::kernel(
                l[0],
                w.settings[2],
                l[1],
                l[2],
                l[3],
                height,
                width,
                w.count(3)?,
                out,
            );
            Ok(())
        },
    },
    // picture; height, width, sigma
    Entry {
        name: "mirror_blur",
        takes: (1, 3),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, out.len())?;
            if !(1e-3..=1e4).contains(&w.settings[2]) {
                return Err(Error::Number);
            }
            mirror_blur::kernel(w.lists[0], height, width, w.settings[2], out);
            Ok(())
        },
    },
    // picture; height, width, window 3, 5 or 7
    Entry {
        name: "census",
        takes: (1, 3),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, out.len())?;
            let window = w.count(2)?;
            if ![3, 5, 7].contains(&window) {
                return Err(Error::Number);
            }
            census::kernel(w.lists[0], height, width, window, out);
            Ok(())
        },
    },
    // costs (height, width, depth); height, width, depth, paths (2 or 4), two penalties
    Entry {
        name: "path_costs",
        takes: (1, 6),
        finite: true,
        kernel: |w, out| {
            let (height, width, depth) = (w.count(0)?, w.count(1)?, w.count(2)?);
            let n = product(&[height, width, depth])?;
            need(n > 0 && out.len() == n && w.lists[0].len() == n)?;
            let four = w.count(3)? == 4;
            if !four && w.settings[3] != 2.0 {
                return Err(Error::Number);
            }
            let (p1, p2) = (w.settings[4], w.settings[5]);
            path_costs::kernel(w.lists[0], height, width, depth, four, p1, p2, out);
            Ok(())
        },
    },
    // picture; height, width, row, column, scale; out: the number of peaks, then their angles
    Entry {
        name: "gradient_peaks",
        takes: (1, 5),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            let (y, x) = (w.count(2)?, w.count(3)?);
            need(out.len() == 37 && y < height && x < width)?;
            if !(1e-3..=1e6).contains(&w.settings[4]) {
                return Err(Error::Number);
            }
            gradient_peaks::kernel(w.lists[0], height, width, y, x, w.settings[4], out);
            Ok(())
        },
    },
    // picture of 0 and 1; height, width; out: the number of marks (it can be more than there is room for), then
    // row, column, width and height of each
    Entry {
        name: "finder_marks",
        takes: (1, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(out.len() % 4 == 1)?;
            let bits: Vec<i64> = w.lists[0].iter().map(|&x| x as i64).collect();
            finder_marks::kernel(&bits, height, width, out);
            Ok(())
        },
    },
    // row, column, width and height of each mark; out: the number of groups, then their means and sizes
    Entry {
        name: "group_marks",
        takes: (1, 0),
        finite: true,
        kernel: |w, out| {
            let n = w.lists[0].len() / 4;
            need(w.lists[0].len() == 4 * n && out.len() == 1 + 5 * n)?;
            group_marks::kernel(w.lists[0], out);
            Ok(())
        },
    },
    // mask; height, width; out: the number of loops, then of each its number of points and the points
    Entry {
        name: "mask_borders",
        takes: (1, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(!out.is_empty())?;
            mask_borders::kernel(w.lists[0], height, width, out);
            Ok(())
        },
    },
    // points of all contours, number of points of each; row, column; out: 1 for each contour with the point inside
    Entry {
        name: "points_inside",
        takes: (2, 2),
        finite: true,
        kernel: |w, out| {
            let mut sizes = Vec::with_capacity(w.lists[1].len());
            let mut left = w.lists[0].len();
            for &n in w.lists[1] {
                need(n >= 0.0 && n.fract() == 0.0 && 2.0 * n <= left as f64)?;
                left -= 2 * n as usize;
                sizes.push(n as i64);
            }
            need(left == 0 && out.len() == sizes.len())?;
            points_inside::kernel(w.lists[0], &sizes, w.settings[0], w.settings[1], out);
            Ok(())
        },
    },
    // points; out: the number of corners, then the corners
    Entry {
        name: "hull",
        takes: (1, 0),
        finite: true,
        kernel: |w, out| {
            need(w.lists[0].len() % 2 == 0 && out.len() == 1 + 2 * w.lists[0].len())?;
            hull::kernel(w.lists[0], out);
            Ok(())
        },
    },
    // points (x, y, z); k; out: k distances of each point, then (or not) k numbers of each point
    Entry {
        name: "near_points",
        takes: (1, 1),
        finite: true,
        kernel: |w, out| {
            let (n, k) = (w.lists[0].len() / 3, w.count(0)?);
            need(w.lists[0].len() == 3 * n && k > 0 && k <= n && u32::try_from(n).is_ok())?;
            let one = product(&[n, k, 2])? / 2;
            need(out.len() == one || out.len() == 2 * one)?;
            if !near_points::kernel(w.lists[0], k, out) || !out.iter().all(|x| x.is_finite()) {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
    // points, corners of a line; out: the distance of each point
    Entry {
        name: "polyline_distance",
        takes: (2, 0),
        finite: true,
        kernel: |w, out| {
            let (n, m) = (w.lists[0].len() / 2, w.lists[1].len() / 2);
            need(
                w.lists[0].len() == 2 * n && w.lists[1].len() == 2 * m && m >= 2 && out.len() == n,
            )?;
            polyline_distance::kernel(w.lists[0], w.lists[1], out);
            Ok(())
        },
    },
    // picture, template, corners (row, column) of windows; height, width of both; out: the score of each window
    Entry {
        name: "window_scores",
        takes: (3, 4),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            let (h, wide, n) = (w.count(2)?, w.count(3)?, out.len());
            need(h > 0 && wide > 0 && h <= height && wide <= width)?;
            need(
                w.lists[1].len() == product(&[h, wide])? && w.lists[2].len() == product(&[2, n])?,
            )?;
            let places: Vec<i64> = w.lists[2].iter().map(|&x| x as i64).collect();
            let inside = |p: &[i64]| {
                p[0] >= 0
                    && p[1] >= 0
                    && p[0] as usize <= height - h
                    && p[1] as usize <= width - wide
            };
            need(places.chunks_exact(2).all(inside))?;
            if !window_scores::kernel(w.lists[0], height, width, w.lists[1], h, wide, &places, out)
            {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
    // profile; out: the number of edges, then place, height and sign of each
    Entry {
        name: "profile_edges",
        takes: (1, 0),
        finite: true,
        kernel: |w, out| {
            let n = w.lists[0].len();
            need(n >= 2 && out.len() == 1 + 3 * n)?;
            if !profile_edges::kernel(w.lists[0], out) {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
    // mask; height, width
    Entry {
        name: "curve_erode",
        takes: (1, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(out.len() == w.lists[0].len())?;
            curve_erode::kernel(w.lists[0], height, width, out);
            Ok(())
        },
    },
    // mask; height, width
    Entry {
        name: "curve_dilate",
        takes: (1, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(out.len() == w.lists[0].len())?;
            curve_dilate::kernel(w.lists[0], height, width, out);
            Ok(())
        },
    },
    // picture; height, width, row, column, angle, scale; out: 128 values, all 0 without any gradient
    Entry {
        name: "gradient_descriptor",
        takes: (1, 6),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            let (y, x) = (w.count(2)?, w.count(3)?);
            need(out.len() == 128 && y < height && x < width)?;
            if !(1e-3..=1e4).contains(&w.settings[5]) {
                return Err(Error::Number);
            }
            gradient_descriptor::kernel(
                w.lists[0],
                height,
                width,
                y,
                x,
                w.settings[4],
                w.settings[5],
                out,
            );
            Ok(())
        },
    },
    // points, normals, numbers of the neighbours; neighbours of each point, bins; out: 3 * bins values of each point
    Entry {
        name: "point_features",
        takes: (3, 2),
        finite: true,
        kernel: |w, out| {
            let (n, k, bins) = (w.lists[0].len() / 3, w.count(0)?, w.count(1)?);
            need(n > 0 && w.lists[0].len() == 3 * n && w.lists[1].len() == 3 * n && bins > 0)?;
            need(w.lists[2].len() == product(&[n, k])? && out.len() == product(&[n, 3, bins])?)?;
            need(w.lists[2].iter().all(|&i| (0.0..n as f64).contains(&i)))?;
            let names: Vec<i64> = w.lists[2].iter().map(|&i| i as i64).collect();
            if !point_features::kernel(w.lists[0], w.lists[1], &names, k, bins, out) {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
    // picture, points (row, column); height, width, side; out: the number of patches, then their values
    Entry {
        name: "patches",
        takes: (2, 3),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            let (side, n) = (w.count(2)? / 2 * 2 + 1, w.lists[1].len() / 2);
            need(w.lists[1].len() == 2 * n && out.len() == 1 + product(&[n, side, side])?)?;
            let points: Vec<i64> = w.lists[1].iter().map(|&x| x as i64).collect();
            if !patches::kernel(w.lists[0], height, width, &points, side, out) {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
    // points; tolerance; out: the number of kept points, then the points
    Entry {
        name: "simplify_line",
        takes: (1, 1),
        finite: true,
        kernel: |w, out| {
            need(w.lists[0].len() % 2 == 0 && out.len() == 1 + w.lists[0].len())?;
            if !simplify_line::kernel(w.lists[0], w.settings[0], out) {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
    // rows, columns, angles of edge pixels; height, width, angles, distances; out: distances x angles counts, then 1 for each pixel that is left to the caller
    Entry {
        name: "directed_lines",
        takes: (3, 4),
        finite: true,
        kernel: |w, out| {
            let (l, n, m) = (w.lists, w.count(2)?, w.count(3)?);
            need(l[0].len() == l[1].len() && l[0].len() == l[2].len() && n > 0 && m > 0)?;
            need(out.len() == product(&[n, m])? + l[0].len() && w.count(0)?.max(w.count(1)?) > 0)?;
            if !directed_lines::kernel(l[0], l[1], l[2], w.count(0)?, w.count(1)?, n, m, out) {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
    // corners, corner numbers of the triangles; out: the unit normal of each corner
    Entry {
        name: "vertex_normals",
        takes: (2, 0),
        finite: true,
        kernel: |w, out| {
            let n = w.lists[0].len() / 3;
            need(w.lists[0].len() == 3 * n && out.len() == 3 * n && w.lists[1].len() % 3 == 0)?;
            need(w.lists[1].iter().all(|&i| (0.0..n as f64).contains(&i)))?;
            let faces: Vec<i64> = w.lists[1].iter().map(|&i| i as i64).collect();
            vertex_normals::kernel(w.lists[0], &faces, out);
            Ok(())
        },
    },
    // level set, signs; height, width
    Entry {
        name: "upwind_slope",
        takes: (2, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(w.lists[1].len() == out.len() && out.len() == w.lists[0].len())?;
            upwind_slope::kernel(w.lists[0], w.lists[1], height, width, out);
            Ok(())
        },
    },
    // knots, places; degree, control points; out: the column numbers, then the values
    Entry {
        name: "nurbs_basis",
        takes: (2, 2),
        finite: true,
        kernel: |w, out| {
            let (p, n) = (w.count(0)?, w.count(1)?);
            need(p < 64 && n > p && w.lists[0].len() == n + p + 1)?;
            need(out.len() == product(&[w.lists[1].len(), p + 1, 2])?)?;
            nurbs_basis::kernel(w.lists[0], p, n, w.lists[1], out);
            Ok(())
        },
    },
    // labels, allowed pixels, heights; height, width
    Entry {
        name: "flood_down",
        takes: (3, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            let whole = |l: &[f64]| -> Vec<i64> { l.iter().map(|&x| x as i64).collect() };
            need(w.lists.iter().all(|l| l.len() == out.len()))?;
            flood_down::kernel(
                &whole(w.lists[0]),
                &whole(w.lists[1]),
                w.lists[2],
                height,
                width,
                out,
            );
            Ok(())
        },
    },
    // modules 0 and 1; size
    Entry {
        name: "code_penalty",
        takes: (1, 1),
        finite: true,
        kernel: |w, out| {
            let whole = |l: &[f64]| -> Vec<i64> { l.iter().map(|&x| x as i64).collect() };
            let n = w.count(0)?;
            need(n > 0 && w.lists[0].len() == product(&[n, n])? && out.len() == 1)?;
            code_penalty::kernel(&whole(w.lists[0]), n, out);
            Ok(())
        },
    },
    // labels, mask; height, width
    Entry {
        name: "equal_parts",
        takes: (2, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            let whole = |l: &[f64]| -> Vec<i64> { l.iter().map(|&x| x as i64).collect() };
            need(w.lists.iter().all(|l| l.len() == out.len()))?;
            equal_parts::kernel(&whole(w.lists[0]), &whole(w.lists[1]), height, width, out);
            Ok(())
        },
    },
    // three corners of each triangle, origin; cells along three axes, side, axis; out: 1 inside
    Entry {
        name: "solid_cells",
        takes: (4, 5),
        finite: true,
        kernel: |w, out| {
            let dims = [w.count(0)?, w.count(1)?, w.count(2)?];
            let (l, axis) = (w.lists, w.count(4)?);
            need(l[0].len() % 3 == 0 && l[1].len() == l[0].len() && l[2].len() == l[0].len())?;
            need(l[3].len() == 3 && axis < 3 && out.len() == product(&dims)?)?;
            let dims = dims.map(|n| n as i64);
            if !solid_cells::kernel(l[0], l[1], l[2], l[3], &dims, w.settings[3], axis, out) {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
    // picture; height, width, a
    Entry {
        name: "shock",
        takes: (1, 3),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(w.lists.iter().all(|l| l.len() == height * width))?;
            need(out.len() == height * width)?;
            shock::kernel(w.lists[0], height, width, w.settings[2], 0.0, out);
            Ok(())
        },
    },
    // picture; height, width, a
    Entry {
        name: "dither",
        takes: (1, 3),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(w.lists.iter().all(|l| l.len() == height * width))?;
            need(out.len() == height * width)?;
            dither::kernel(w.lists[0], height, width, w.settings[2], 0.0, out);
            Ok(())
        },
    },
    // mask of 0 and 1; height, width; out: first row, first column, last row, last column, or -1
    Entry {
        name: "full_rectangle",
        takes: (1, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(w.lists.iter().all(|l| l.len() == height * width))?;
            need(out.len() == 4)?;
            let whole: Vec<i64> = w.lists[0].iter().map(|&x| x as i64).collect();
            full_rectangle::kernel(&whole, height, width, out);
            Ok(())
        },
    },
    // start, limit; height, width
    Entry {
        name: "rebuild_peaks",
        takes: (2, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(w.lists.iter().all(|l| l.len() == height * width))?;
            need(out.len() == height * width)?;
            rebuild_peaks::kernel(w.lists[0], w.lists[1], height, width, out);
            Ok(())
        },
    },
    // picture; height, width, a
    Entry {
        name: "grey_classes",
        takes: (1, 3),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(w.lists.iter().all(|l| l.len() == height * width))?;
            need(out.len() == height * width)?;
            grey_classes::kernel(w.lists[0], height, width, w.settings[2], 0.0, out);
            Ok(())
        },
    },
    // sources, two weights each, affine part (3 x 2), places; out: two values for each place
    Entry {
        name: "thin_plate",
        takes: (4, 0),
        finite: true,
        kernel: |w, out| {
            let l = w.lists;
            need(l[0].len() % 2 == 0 && l[1].len() == l[0].len() && l[2].len() == 6)?;
            need(l[3].len() % 2 == 0 && out.len() == l[3].len())?;
            thin_plate::kernel(l[0], l[1], l[2], l[3], out);
            Ok(())
        },
    },
    // wrapped phase; height, width
    Entry {
        name: "unwrap_phase",
        takes: (1, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(w.lists.iter().all(|l| l.len() == height * width))?;
            need(out.len() == height * width)?;
            // whole turns are counted in 64 bits: Python has its own answer for larger values
            need(w.lists[0].iter().all(|x| x.abs() < 1e15))?;
            unwrap_phase::kernel(w.lists[0], height, width, out);
            Ok(())
        },
    },
    // starts and ends of bars, or cells and one value; homography (3 x 3); four numbers of the symbol; height, width, places in
    // a pixel along one side, width of the cells (0: bars)
    Entry {
        name: "symbol",
        takes: (4, 4),
        finite: true,
        kernel: |w, out| {
            let (l, width, ss, across) = (w.lists, w.count(1)?, w.count(2)?, w.count(3)?);
            need(l[2].len() == 9 && l[3].len() == 4 && width > 0 && (1..=64).contains(&ss))?;
            need(out.len() == product(&[w.count(0)?, width])? && !l[0].is_empty())?;
            let numbers = [l[3][0], l[3][1], l[3][2], l[3][3]];
            let symbol = if across == 0 {
                need(l[0].len() == l[1].len())?;
                symbol::Symbol::Bars {
                    starts: l[0],
                    ends: l[1],
                    numbers,
                }
            } else {
                need(l[0].len() % across == 0)?;
                symbol::Symbol::Cells {
                    cells: l[0],
                    width: across,
                    numbers,
                }
            };
            if !symbol::kernel(&symbol, l[2], width, ss, out) {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
    // x and y of each point; height, width
    Entry {
        name: "polyline",
        takes: (1, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = (w.count(0)?, w.count(1)?);
            need(w.lists[0].len() % 2 == 0 && out.len() == product(&[height, width])?)?;
            if !polyline::kernel(w.lists[0], height, width, out) {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
    // picture, six numbers for each angle; height, width; out: one row for each angle
    Entry {
        name: "turned_sums",
        takes: (2, 2),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            need(height > 0 && width > 0 && w.lists[1].len() % 6 == 0)?;
            need(out.len() == product(&[w.lists[1].len() / 6, width])?)?;
            turned_sums::kernel(w.lists[0], height, width, w.lists[1], out);
            Ok(())
        },
    },
    // picture; height, width, first row and column of the hole, its rows and columns, rounds
    Entry {
        name: "fill_hole",
        takes: (1, 7),
        finite: true,
        kernel: |w, out| {
            let (height, width) = w.picture(0, w.lists[0].len())?;
            let hole = [w.count(2)?, w.count(3)?, w.count(4)?, w.count(5)?];
            let [top, left, rows, cols] = hole;
            need(
                top > 0
                    && left > 0
                    && top < height
                    && left < width
                    && out.len() == w.lists[0].len(),
            )?;
            need(rows < height - top && cols < width - left)?;
            fill_hole::kernel(w.lists[0], width, hole, w.count(6)?, out);
            Ok(())
        },
    },
    // six numbers of each pose; first and second pose of each edge; its six measured numbers; its two weights; out: six for each edge
    Entry {
        name: "graph_edges",
        takes: (5, 0),
        finite: true,
        kernel: |w, out| {
            let (l, n) = (w.lists, w.lists[1].len());
            need(l[0].len() % 6 == 0 && l[2].len() == n && l[3].len() == 6 * n)?;
            need(l[4].len() == 2 * n && out.len() == 6 * n && l[4].iter().all(|&x| x >= 0.0))?;
            let poses = 0.0..(l[0].len() / 6) as f64;
            need(l[1].iter().chain(l[2]).all(|i| poses.contains(i)))?;
            let whole = |l: &[f64]| -> Vec<i64> { l.iter().map(|&x| x as i64).collect() };
            if !graph_edges::kernel(l[0], &whole(l[1]), &whole(l[2]), l[3], l[4], out) {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
    // x, y, z of each point; a point on the axis; its unit direction; out: places along the axis, then distances from it
    Entry {
        name: "along_axis",
        takes: (3, 0),
        finite: true,
        kernel: |w, out| {
            let l = w.lists;
            need(l[0].len() % 3 == 0 && l[1].len() == 3 && l[2].len() == 3)?;
            need(out.len() == l[0].len() / 3 * 2)?;
            along_axis::kernel(l[0], l[1], l[2], out);
            Ok(())
        },
    },
    // values (not finite is allowed), borders of the bars; out: how many values are in each bar
    Entry {
        name: "histogram",
        takes: (2, 0),
        finite: false,
        kernel: |w, out| {
            let l = w.lists;
            need(!out.is_empty() && l[1].len() == out.len() + 1)?;
            if !histogram::kernel(l[0], l[1], out) {
                return Err(Error::Number);
            }
            Ok(())
        },
    },
];

/// The names of the kernels.
pub fn names() -> impl Iterator<Item = &'static str> {
    KERNELS.iter().map(|k| k.name)
}

/// Fill `out` with the result of the kernel `name`.
pub fn run(name: &str, lists: &[&[f64]], settings: &[f64], out: &mut [f64]) -> Result<(), Error> {
    let k = KERNELS
        .iter()
        .find(|k| k.name == name)
        .ok_or(Error::Index)?;
    need(k.takes == (lists.len(), settings.len()))?;
    let finite = |list: &[f64]| list.iter().all(|x| x.is_finite());
    if !finite(settings) || (k.finite && !lists.iter().all(|list| finite(list))) {
        return Err(Error::Number);
    }
    (k.kernel)(&Work { lists, settings }, out)
}
