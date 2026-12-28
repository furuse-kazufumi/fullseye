//! `segcontour._is`.

/// Value of `u` at (r, c); outside the picture `binary_dilation` sees 0.0.
fn tap(u: &[f64], row: Option<usize>, col: Option<usize>) -> f64 {
    match (row, col) {
        (Some(base), Some(c)) => u[base + c],
        _ => 0.0,
    }
}

/// `_is(u)`: the four 3x3 patterns of `_P2` dilated by `u` and intersected.
///
/// Every pattern contains its centre, so a set centre pixel is set in all four
/// dilations and therefore in the result; otherwise all four dilations must be
/// set, i.e. each pattern needs at least one set tap.
pub(super) fn kernel(u: &[f64], height: usize, width: usize, out: &mut [f64]) {
    for r in 0..height {
        let here = r * width;
        // Row bases of the taps above and below; `None` means "outside".
        let up = if r == 0 { None } else { Some(here - width) };
        let down = if r + 1 == height {
            None
        } else {
            Some(here + width)
        };
        for c in 0..width {
            let left = if c == 0 { None } else { Some(c - 1) };
            let right = if c + 1 == width { None } else { Some(c + 1) };
            let mut val = 1.0;
            if u[here + c] == 0.0 {
                // _P2[0]: main diagonal, _P2[1]: middle column,
                // _P2[2]: anti-diagonal, _P2[3]: middle row.
                let diag = tap(u, up, left) != 0.0 || tap(u, down, right) != 0.0;
                let column = tap(u, up, Some(c)) != 0.0 || tap(u, down, Some(c)) != 0.0;
                let anti = tap(u, up, right) != 0.0 || tap(u, down, left) != 0.0;
                let row_taps = tap(u, Some(here), left) != 0.0 || tap(u, Some(here), right) != 0.0;
                val = if diag && column && anti && row_taps {
                    1.0
                } else {
                    0.0
                };
            }
            out[here + c] = val;
        }
    }
}
