//! `symrender._coverage`: the dark part of each pixel of a symbol that is seen through a homography.

/// The symbol, read at a place (u, v) of its plane.
pub(super) enum Symbol<'a> {
    /// Bars from `starts` to `ends`; margin, height, growth and half of its size.
    Bars {
        starts: &'a [f64],
        ends: &'a [f64],
        numbers: [f64; 4],
    },
    /// Cells with a border of two empty ones; margin, growth, half of its size, diameter of the dots (negative: squares).
    Cells {
        cells: &'a [f64],
        width: usize,
        numbers: [f64; 4],
    },
}

impl Symbol<'_> {
    fn is_dark(&self, u: f64, v: f64) -> bool {
        match *self {
            Symbol::Bars {
                starts,
                ends,
                numbers: [q, bar, g, r],
            } => {
                if !(v >= q && v <= q + bar) {
                    return false;
                }
                let place = if g >= 0.0 { u + r } else { u - r };
                match starts.partition_point(|&s| s <= place) {
                    0 => false,
                    k if g >= 0.0 => ends[k - 1] >= u - r,
                    k => ends[k - 1] >= u + r,
                }
            }
            Symbol::Cells {
                cells,
                width,
                numbers: [q, g, r, dot],
            } => {
                let height = cells.len() / width;
                let index = |i: f64, n: usize| (i + 2.0).clamp(0.0, (n - 1) as f64) as usize;
                let at = |i: f64, j: f64| cells[index(i, height) * width + index(j, width)] != 0.0;
                let (x, y) = (u - q, v - q);
                if dot >= 0.0 {
                    let radius = 0.5 * dot + 0.5 * g;
                    let (i0, j0) = (y.floor(), x.floor());
                    let near = [-1.0, 0.0, 1.0];
                    return near.iter().any(|di| {
                        near.iter().any(|dj| {
                            let (i, j) = (i0 + di, j0 + dj);
                            let (dx, dy) = (x - (j + 0.5), y - (i + 0.5));
                            at(i, j) && dx * dx + dy * dy <= radius * radius
                        })
                    });
                }
                if r == 0.0 {
                    return at(y.floor(), x.floor());
                }
                let (ia, ib) = ((y - r).floor(), (y + r - 1e-12).floor());
                let (ja, jb) = ((x - r).floor(), (x + r - 1e-12).floor());
                let corners = [(ia, ja), (ia, jb), (ib, ja), (ib, jb)];
                if g > 0.0 {
                    corners.iter().any(|&(i, j)| at(i, j))
                } else {
                    corners.iter().all(|&(i, j)| at(i, j))
                }
            }
        }
    }
}

/// `h`: from the picture to the plane, row by row. False when a place has no finite image.
pub(super) fn kernel(symbol: &Symbol, h: &[f64], width: usize, ss: usize, out: &mut [f64]) -> bool {
    let sub: Vec<f64> = (0..ss)
        .map(|k| (k as f64 + 0.5) / ss as f64 - 0.5)
        .collect();
    let whole = (ss * ss) as f64;
    for (row, line) in out.chunks_mut(width).enumerate() {
        for (col, value) in line.iter_mut().enumerate() {
            let mut count = 0u32;
            for y in sub.iter().map(|s| row as f64 + s) {
                for x in sub.iter().map(|s| col as f64 + s) {
                    let w = h[6] * x + h[7] * y + h[8];
                    let u = (h[0] * x + h[1] * y + h[2]) / w;
                    let v = (h[3] * x + h[4] * y + h[5]) / w;
                    if !(u.is_finite() && v.is_finite()) {
                        return false;
                    }
                    count += u32::from(symbol.is_dark(u, v));
                }
            }
            *value = f64::from(count) / whole;
        }
    }
    true
}
