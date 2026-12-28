//! `segcontour._area_from_phi`.

/// Area from phi: sum over pixels of clip(0.5 - phi / max(|grad phi|, 1e-12), 0, 1).
///
/// `np.gradient` is (x[i+1]-x[i-1])/2 inside and a one-sided difference at the two
/// ends. The row gradient of a row is the same for every column, and the column
/// gradient of a column is the same for every row, so those coefficients are built
/// once and reused.
pub(super) fn kernel(phi: &[f64], height: usize, width: usize, out: &mut [f64]) {
    if height == 0 || width == 0 {
        if let Some(o) = out.get_mut(0) {
            *o = 0.0;
        }
        return;
    }

    // np.gradient along axis 0 (rows): interior (x[r+1]-x[r-1])/2, one-sided at ends.
    let mut row_prev = vec![0.0; height];
    let mut row_center = vec![0.0; height];
    let mut row_next = vec![0.0; height];
    if height >= 2 {
        row_center[0] = -1.0;
        row_next[0] = 1.0;
        row_prev[height - 1] = -1.0;
        row_center[height - 1] = 1.0;
        for r in 1..height - 1 {
            row_prev[r] = -0.5;
            row_next[r] = 0.5;
        }
    }

    // np.gradient along axis 1 (columns).
    let mut col_prev = vec![0.0; width];
    let mut col_center = vec![0.0; width];
    let mut col_next = vec![0.0; width];
    if width >= 2 {
        col_center[0] = -1.0;
        col_next[0] = 1.0;
        col_prev[width - 1] = -1.0;
        col_center[width - 1] = 1.0;
        for c in 1..width - 1 {
            col_prev[c] = -0.5;
            col_next[c] = 0.5;
        }
    }

    let mut sum = 0.0;
    for r in 0..height {
        let rp = row_prev[r];
        let rc = row_center[r];
        let rn = row_next[r];
        let rprev = r.saturating_sub(1) * width;
        let rcur = r * width;
        let rnext = (r + 1).min(height - 1) * width;
        for c in 0..width {
            let cp = col_prev[c];
            let cc = col_center[c];
            let cn = col_next[c];
            let cprev = if c == 0 { 0 } else { c - 1 };
            let cnext = (c + 1).min(width - 1);
            let here = rcur + c;
            let x = phi[here];
            let gy = rp * phi[rprev + c] + rc * x + rn * phi[rnext + c];
            let gx = cp * phi[rcur + cprev] + cc * x + cn * phi[rcur + cnext];
            let s = gx.hypot(gy).max(1e-12);
            sum += (0.5 - x / s).clamp(0.0, 1.0);
        }
    }

    if let Some(o) = out.get_mut(0) {
        *o = sum;
    }
}
