//! `ph_heat_flow`: linear diffusion.

/// `steps` steps of heat flow; neighbours outside the picture are the nearest pixel inside.
pub(super) fn kernel(im: &[f64], height: usize, width: usize, steps: usize, out: &mut [f64]) {
    let mut old = im.to_vec();
    let mut new = vec![0.0; im.len()];
    for _ in 0..steps {
        for r in 0..height {
            let up = r.saturating_sub(1) * width;
            let here = r * width;
            let down = (r + 1).min(height - 1) * width;
            for c in 0..width {
                let (left, right) = (c.saturating_sub(1), (c + 1).min(width - 1));
                let x = old[here + c];
                // _shift(x, -1, 0) is the row above, _shift(x, 0, 1) the column to the right.
                let laplacian =
                    old[up + c] + old[down + c] + old[here + left] + old[here + right] - 4.0 * x;
                new[here + c] = x + 0.2 * laplacian;
            }
        }
        std::mem::swap(&mut old, &mut new);
    }
    for (o, x) in out.iter_mut().zip(&old) {
        *o = x.clamp(0.0, 1.0);
    }
}
