//! `segcontour._godunov`.

/// Godunov upwind kernel: for every pixel the one-sided differences in x and y are
/// taken with a replicated (edge) border, and the positive/negative Godunov flux
/// magnitude is picked according to the sign field `sgn`.
pub(super) fn kernel(phi: &[f64], sgn: &[f64], height: usize, width: usize, out: &mut [f64]) {
    let last_row = height - 1;
    let last_col = width - 1;
    for r in 0..height {
        // np.pad(..., 1, mode="edge"): rows/columns outside the picture repeat the edge.
        let up = r.saturating_sub(1) * width;
        let here = r * width;
        let down = (r + 1).min(last_row) * width;
        for c in 0..width {
            let left = c.saturating_sub(1);
            let right = (c + 1).min(last_col);
            let x = phi[here + c];
            // D-x, D+x, D-y, D+y
            let a = x - phi[here + left];
            let b = phi[here + right] - x;
            let e = x - phi[up + c];
            let d = phi[down + c] - x;
            // pos = sqrt(max(max(a,0)**2, min(b,0)**2) + max(max(e,0)**2, min(d,0)**2))
            let pos =
                (sq(a.max(0.0)).max(sq(b.min(0.0))) + sq(e.max(0.0)).max(sq(d.min(0.0)))).sqrt();
            // neg = sqrt(max(min(a,0)**2, max(b,0)**2) + max(min(e,0)**2, max(d,0)**2))
            let neg =
                (sq(a.min(0.0)).max(sq(b.max(0.0))) + sq(e.min(0.0)).max(sq(d.max(0.0)))).sqrt();
            let s = sgn[here + c];
            out[here + c] = if s > 0.0 {
                pos
            } else if s < 0.0 {
                neg
            } else {
                0.0
            };
        }
    }
}

/// `x ** 2`
fn sq(x: f64) -> f64 {
    x * x
}
