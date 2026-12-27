//! Shape of regions: what `blob2d.blob_features` measures, from a label image or from runs.
//!
//! A run is a row of touching pixels, `start..end` in one row, of one region. The numbers that
//! count pixels are exact; the moments are summed in the order of numpy.

use crate::Error;
use std::f64::consts::{FRAC_1_SQRT_2, PI};

const PIXELS_PER_CHECK: usize = 1 << 22;

/// Regions as runs: sorted by region, row and start; runs of one row do not touch.
#[derive(Clone, Copy, Debug)]
pub struct Runs<'a, T> {
    /// Region of each run, from 0.
    pub region: &'a [i64],
    /// Row of each run.
    pub row: &'a [T],
    /// First column.
    pub start: &'a [T],
    /// Column behind the last.
    pub end: &'a [T],
}

/// What is measured of one region.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Shape {
    /// Number of the region: the label, or the place in the runs from 0.
    pub region: i64,
    /// Number of pixels.
    pub area: i64,
    /// First row, first column, and the row and column behind the last.
    pub bounds: [i64; 4],
    /// Holes, with the background joined by edges.
    pub holes: i64,
    /// Parts of the region, joined by edges or corners.
    pub parts: i64,
    /// Pixels whose centre lies in the convex hull of the pixel centres; for points on one line the grid points between its ends.
    pub hull_pixels: i64,
    /// Mean row and column.
    pub centre: [f64; 2],
    /// Second central moments per pixel of the pixel squares: columns, rows, mixed.
    pub moments: [f64; 3],
    /// Perimeter by the formula of Crofton in four directions.
    pub perimeter: f64,
    /// Axes of the ellipse with the same moments, long and short.
    pub axes: [f64; 2],
    /// Direction of the long axis, from the columns towards the rows.
    pub angle: f64,
    /// Eccentricity of the ellipse.
    pub eccentricity: f64,
}

/// Values that [`Shape::integers`] gives.
pub const INTEGERS: usize = 9;
/// Values that [`Shape::reals`] gives.
pub const REALS: usize = 10;

impl Shape {
    /// Number, first row and column, end row and column, area, holes, parts, hull pixels.
    pub fn integers(&self) -> [i64; INTEGERS] {
        let [top, left, bottom, right] = self.bounds;
        [
            self.region,
            top,
            left,
            bottom,
            right,
            self.area,
            self.holes,
            self.parts,
            self.hull_pixels,
        ]
    }

    /// Row, column, moments of columns, rows, mixed, perimeter, long and short axis, angle, eccentricity.
    pub fn reals(&self) -> [f64; REALS] {
        let ([row, column], [m20, m02, m11], [long, short]) =
            (self.centre, self.moments, self.axes);
        [
            row,
            column,
            m20,
            m02,
            m11,
            self.perimeter,
            long,
            short,
            self.angle,
            self.eccentricity,
        ]
    }
}

/// Length for each pattern of two by two pixels: 1 = here, 4 = left, 2 = above, 8 = above left.
fn perimeter_weights() -> [f64; 16] {
    let diagonal = PI / 4.0 * (1.0 + FRAC_1_SQRT_2);
    let short = PI / 4.0 * FRAC_1_SQRT_2;
    let quarter = PI / 4.0;
    let half = PI / 2.0;
    let root = PI / 2.0 * FRAC_1_SQRT_2;
    [
        0.0, diagonal, short, root, 0.0, diagonal, 0.0, short, quarter, half, short, short,
        quarter, half, 0.0, 0.0,
    ]
}

/// Sum in the order of numpy: halves down to 128 values, and there eight sums side by side.
pub(crate) fn pairwise_sum(a: &[f64]) -> f64 {
    let n = a.len();
    if n < 8 {
        return a.iter().fold(0.0, |s, x| s + x);
    }
    if n > 128 {
        let half = n / 2 - (n / 2) % 8;
        return pairwise_sum(&a[..half]) + pairwise_sum(&a[half..]);
    }
    let mut s = [0.0; 8];
    s.copy_from_slice(&a[..8]);
    let mut blocks = a[8..].chunks_exact(8);
    for block in &mut blocks {
        for (s, x) in s.iter_mut().zip(block) {
            *s += x;
        }
    }
    let whole = ((s[0] + s[1]) + (s[2] + s[3])) + ((s[4] + s[5]) + (s[6] + s[7]));
    blocks.remainder().iter().fold(whole, |s, x| s + x)
}

/// Working space that is used again for every region.
#[derive(Default)]
struct Scratch {
    values: Vec<f64>,
    parent: Vec<usize>,
    low: Vec<(i64, i64)>,
    high: Vec<(i64, i64)>,
}

/// The first member of the set of `i`; shortens the way for the next search.
pub(crate) fn root(parent: &mut [usize], mut i: usize) -> usize {
    while parent[i] != i {
        parent[i] = parent[parent[i]];
        i = parent[i];
    }
    i
}

/// Counts the two by two patterns between the runs of a row and those of the row above.
fn patterns(above: &[(i64, i64)], here: &[(i64, i64)], count: &mut [i64; 16]) {
    let edge = |runs: &[(i64, i64)], i: usize| {
        runs.get(i / 2)
            .map_or(i64::MAX, |r| if i % 2 == 1 { r.1 } else { r.0 })
    };
    let (mut i, mut j, mut last) = (0, 0, 0);
    loop {
        let x = edge(above, i).min(edge(here, j));
        if x == i64::MAX {
            return;
        }
        // Between two changes, a pixel equals its left neighbour.
        let (a, b) = (i % 2, j % 2);
        count[5 * b + 10 * a] += x - last - 1;
        i += usize::from(edge(above, i) == x);
        j += usize::from(edge(here, j) == x);
        count[j % 2 + 4 * b + 2 * (i % 2) + 8 * a] += 1;
        last = x;
    }
}

/// Adds a point to a chain that bends to one side; `side` is 1 for the lower and -1 for the upper one.
fn extend(chain: &mut Vec<(i64, i64)>, q: (i64, i64), side: i64) {
    while let [.., o, t] = chain[..] {
        if side * ((t.0 - o.0) * (q.1 - o.1) - (t.1 - o.1) * (q.0 - o.0)) > 0 {
            break;
        }
        chain.pop();
    }
    chain.push(q);
}

/// Sum over all rows of the first (`up`) or last whole column on the chain.
fn along(chain: &[(i64, i64)], up: bool) -> i64 {
    let mut sum = chain[0].1;
    for w in chain.windows(2) {
        let ((r0, c0), (r1, c1)) = (w[0], w[1]);
        let (rows, columns) = (r1 - r0, c1 - c0);
        for k in 1..=rows {
            let way = columns * k;
            sum += c0
                + if up {
                    -(-way).div_euclid(rows)
                } else {
                    way.div_euclid(rows)
                };
        }
    }
    sum
}

/// Measures one region from its runs (start, end), given row by row in `rows` as (row, range of runs).
fn measure(
    region: i64,
    runs: &[(i64, i64)],
    rows: &[(i64, usize, usize)],
    weights: &[f64; 16],
    s: &mut Scratch,
) -> Shape {
    let (top, bottom) = (rows[0].0, rows[rows.len() - 1].0 + 1);
    let (mut left, mut right, mut area) = (i64::MAX, i64::MIN, 0i64);
    let (mut row_sum, mut column_sum) = (0i64, 0i64);
    let mut count = [0i64; 16];
    s.parent.clear();
    s.parent.extend(0..runs.len());
    let mut parts = runs.len() as i64;
    s.low.clear();
    s.high.clear();
    let mut before: Option<(i64, usize, usize)> = None;
    for &(r, from, to) in rows {
        let here = &runs[from..to];
        let (first, last) = (here[0].0, here[here.len() - 1].1);
        left = left.min(first);
        right = right.max(last);
        for &(a, b) in here {
            area += b - a;
            row_sum += r * (b - a);
            column_sum += (a + b - 1) * (b - a) / 2;
        }
        extend(&mut s.low, (r, first), 1);
        extend(&mut s.high, (r, last - 1), -1);
        match before {
            Some((above, i0, i1)) if above + 1 == r => {
                patterns(&runs[i0..i1], here, &mut count);
                let (mut i, mut j) = (i0, from);
                while i < i1 && j < to {
                    // Joined also over a corner.
                    if runs[i].0 <= runs[j].1 && runs[j].0 <= runs[i].1 {
                        let (a, b) = (root(&mut s.parent, i), root(&mut s.parent, j));
                        if a != b {
                            s.parent[a.max(b)] = a.min(b);
                            parts -= 1;
                        }
                    }
                    if runs[i].1 < runs[j].1 {
                        i += 1
                    } else {
                        j += 1
                    }
                }
            }
            Some((_, i0, i1)) => {
                patterns(&runs[i0..i1], &[], &mut count);
                patterns(&[], here, &mut count);
            }
            None => patterns(&[], here, &mut count),
        }
        before = Some((r, from, to));
    }
    if let Some((_, i0, i1)) = before {
        patterns(&runs[i0..i1], &[], &mut count);
    }
    // Euler number for pixels joined over corners, from the patterns with one, three and two diagonal pixels.
    let one = count[1] + count[2] + count[4] + count[8];
    let three = count[7] + count[11] + count[13] + count[14];
    let euler = (one - three - 2 * (count[6] + count[9])) / 4;

    let line = rows.len() == 1 || (s.low.len() == 2 && s.low == s.high);
    let hull_pixels = if line {
        // Grid points between the two ends: more than the area when the line has gaps.
        let (mut a, mut b) = (bottom - 1 - top, right - 1 - left);
        while b != 0 {
            (a, b) = (b, a % b);
        }
        a + 1
    } else {
        along(&s.high, false) - along(&s.low, true) + bottom - top
    };

    let n = area as f64;
    let (row, column) = (row_sum as f64 / n, column_sum as f64 / n);
    let mut mean = |value: &dyn Fn(f64, f64) -> f64| {
        s.values.clear();
        for &(r, from, to) in rows {
            let dr = r as f64 - row;
            for &(a, b) in &runs[from..to] {
                s.values
                    .extend((a..b).map(|c| value(dr, c as f64 - column)));
            }
        }
        pairwise_sum(&s.values) / n
    };
    let columns = mean(&|_, dc| dc * dc) + 1.0 / 12.0;
    let row_moment = mean(&|dr, _| dr * dr) + 1.0 / 12.0;
    let mixed = mean(&|dr, dc| dc * dr);
    let apart = columns - row_moment;
    let common = (apart * apart + 4.0 * mixed * mixed).max(0.0).sqrt();
    let long = 0.5 * (columns + row_moment + common);
    let short = (0.5 * (columns + row_moment - common)).max(0.0);
    Shape {
        region,
        area,
        bounds: [top, left, bottom, right],
        holes: parts - euler,
        parts,
        hull_pixels,
        centre: [row, column],
        moments: [columns, row_moment, mixed],
        perimeter: weights.iter().zip(&count).map(|(w, &c)| w * c as f64).sum(),
        axes: [4.0 * long.sqrt(), 4.0 * short.sqrt()],
        angle: 0.5 * (2.0 * mixed).atan2(apart),
        eccentricity: if long > 0.0 {
            (1.0 - short / long).max(0.0).sqrt()
        } else {
            0.0
        },
    }
}

/// Measures the regions given as runs; a region without a run is left out.
///
/// [`Error::Index`]: the runs are not sorted, are empty or touch, or lie outside `height` x `width`.
pub fn measure_runs<T: Copy + Into<i64>>(
    runs: &Runs<T>,
    height: usize,
    width: usize,
    go_on: &mut dyn FnMut() -> bool,
) -> Result<Vec<Shape>, Error> {
    let n = runs.region.len();
    if runs.row.len() != n || runs.start.len() != n || runs.end.len() != n {
        return Err(Error::Length);
    }
    let (height, width) = (limit(height)?, limit(width)?);
    let at = |i: usize| {
        (
            runs.region[i],
            runs.row[i].into(),
            runs.start[i].into(),
            runs.end[i].into(),
        )
    };
    for i in 0..n {
        let (region, row, start, end) = at(i);
        let inside =
            region >= 0 && 0 <= row && row < height && 0 <= start && start < end && end <= width;
        let sorted = i == 0 || {
            let (q, r, _, e) = at(i - 1);
            (q, r) < (region, row) || ((q, r) == (region, row) && e < start)
        };
        if !(inside && sorted) {
            return Err(Error::Index);
        }
    }
    let mut out = Vec::new();
    let (weights, mut scratch) = (perimeter_weights(), Scratch::default());
    let (mut rows, mut pairs) = (Vec::new(), Vec::new()); // of one region
    let (mut i, mut done) = (0, 0);
    while i < n {
        let region = runs.region[i];
        let from = i;
        rows.clear();
        pairs.clear();
        while i < n && runs.region[i] == region {
            let (row, first): (i64, _) = (runs.row[i].into(), i);
            while i < n && runs.region[i] == region && runs.row[i].into() == row {
                pairs.push((runs.start[i].into(), runs.end[i].into()));
                i += 1;
            }
            rows.push((row, first - from, i - from));
        }
        let shape = measure(region, &pairs, &rows, &weights, &mut scratch);
        done += shape.area as usize + 64;
        out.push(shape);
        if done > PIXELS_PER_CHECK {
            done = 0;
            if !go_on() {
                return Err(Error::Stopped);
            }
        }
    }
    Ok(out)
}

/// Sides small enough for exact sums.
fn limit(side: usize) -> Result<i64, Error> {
    i64::try_from(side)
        .ok()
        .filter(|&s| s <= 1 << 31)
        .ok_or(Error::Length)
}

/// Measures the regions of a label image (0 = background, labels up to `highest`), in the order of the labels.
///
/// [`Error::Index`]: a negative label, one above `highest`, or `highest` above four times the number of pixels.
/// `wanted`, if given, has `highest + 1` entries; labels with `false` are left out.
pub fn measure_labels(
    labels: &[i32],
    height: usize,
    width: usize,
    highest: usize,
    wanted: Option<&[bool]>,
    go_on: &mut dyn FnMut() -> bool,
) -> Result<Vec<Shape>, Error> {
    if height.checked_mul(width) != Some(labels.len())
        || wanted.is_some_and(|w| w.len() != highest + 1)
    {
        return Err(Error::Length);
    }
    if labels.is_empty() {
        return Ok(Vec::new());
    }
    if highest / 4 > labels.len() {
        return Err(Error::Index); // a table of the labels would be far larger than the picture
    }
    // Runs in the order of the picture, and how many each label has.
    let mut found: Vec<(i32, u32, u32, u32)> = Vec::new();
    let mut place = vec![0usize; highest + 2];
    for (r, line) in labels.chunks_exact(width).enumerate() {
        let mut c = 0;
        while c < width {
            let label = line[c];
            let start = c;
            while c < width && line[c] == label {
                c += 1;
            }
            if label != 0 {
                let k = usize::try_from(label)
                    .ok()
                    .filter(|&k| k <= highest)
                    .ok_or(Error::Index)?;
                if wanted.is_none_or(|w| w[k]) {
                    place[k + 1] += 1;
                    let small = |x: usize| u32::try_from(x).map_err(|_| Error::Length);
                    found.push((label, small(r)?, small(start)?, small(c)?));
                }
            }
        }
    }
    if !go_on() {
        return Err(Error::Stopped);
    }
    for k in 1..place.len() {
        place[k] += place[k - 1];
    }
    let n = found.len();
    let mut region = vec![0i64; n];
    let (mut row, mut start, mut end) = (vec![0u32; n], vec![0u32; n], vec![0u32; n]);
    for (label, r, a, b) in found {
        let i = &mut place[label as usize];
        (region[*i], row[*i], start[*i], end[*i]) = (i64::from(label), r, a, b);
        *i += 1;
    }
    measure_runs(
        &Runs {
            region: &region,
            row: &row,
            start: &start,
            end: &end,
        },
        height,
        width,
        go_on,
    )
}
